"""The tutor: one agent that listens to a recording and decides what the learner does next.

    result = run_tutor_turn("chinmay", "take.wav")          # or a .mid
    result["decision"], result["feedback"], result["next_assignment"]

Every learner has a current *assignment*: a scope (the whole excerpt, or one 2-bar chunk)
and a level (beginner / intermediate / full). A recording is compared with that assignment.
The agent transcribes it, checks the transcription, aligns it, scores it with the rubric,
reads the learner's history, can preview easier or harder versions, and then calls
`finish_turn` with its feedback and the next assignment. Progress and mistakes are saved
per learner, so the next recording (or the next session) continues where this one left off.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from tutor import drills
from tutor import mastery as M
from tutor import rubric
from tutor.agent import tool_loop
from tutor.lesson import RUNGS, Chunk, Piece, Target, chunks, describe_error, rondo_piece, target
from tutor.notes import Note, pitch_name
from tutor.tools import memory
from tutor.tools.align import find_errors
from tutor.tools.score_text import notes_to_text
from tutor.tools.simplify import difficulty
from tutor.tools.transcribe import transcribe

LEVELS = {"beginner": 0, "intermediate": 1, "full": 2}
LEVEL_TEXT = {
    "beginner": "beginner version: quick runs thinned to their main notes, no grace notes, 60 bpm",
    "intermediate": "intermediate version: all the notes, slowly (60 bpm)",
    "full": "full version: all the notes at full tempo (90 bpm)",
}
DECISIONS = ["polish", "easier_version", "beginner_lesson", "refresher", "repeat", "easier", "harder", "next_chunk",
             "drill", "resume", "piece_learned"]
DRILL_ARGS = {
    "drill_type": {"type": "string", "enum": list(drills.DRILLS)},
    "drill_at_mistake_id": {"type": "integer", "description": "spot / pause_before: the trouble note, as a mistake id "
                                                              "from compare_to_assignment (or leave out to keep the "
                                                              "current drill's spot)"},
    "drill_notes": {"type": "integer", "description": "back_chain: how many notes from the end (4, 8, or 0 = all)"},
}
FIRST_ASSIGNMENT = {"scope": "whole", "level": "full"}
TRANSCRIPTS = Path(__file__).resolve().parent.parent / "runs" / "tutor_sessions"


def level_text(piece: Piece, level: str) -> str:
    return (LEVEL_TEXT[level].replace("60 bpm", f"{round(piece.slow_bpm)} bpm")
            .replace("90 bpm", f"{round(piece.bpm)} bpm"))


def save_transcript(learner: str, turn: dict, root: Path | None = None) -> Path:
    """One JSON file per turn: runs/tutor_sessions/<learner>/<timestamp>.json (see load_transcripts)."""
    import time
    folder = (root or TRANSCRIPTS) / "".join(c for c in learner if c.isalnum() or c in "-_")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{turn.get('started', time.strftime('%Y%m%d-%H%M%S'))}.json"
    conv = lambda x: x.item() if hasattr(x, "item") else (x.__dict__ if hasattr(x, "__dict__") else str(x))
    path.write_text(json.dumps(turn, indent=1, default=conv))
    return path


def load_transcripts(learner: str, root: Path | None = None) -> list[dict]:
    folder = (root or TRANSCRIPTS) / "".join(c for c in learner if c.isalnum() or c in "-_")
    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json"))]


def scope_chunk(piece: Piece, scope) -> Chunk:
    if scope in (None, "whole"):
        return Chunk(-1, f"the whole excerpt ({piece.span_text.replace('-', '–')})", piece.melody, 0.0)
    cs = chunks(piece)
    i = int(scope)
    if not 0 <= i < len(cs):
        raise ValueError(f"chunk must be 0..{len(cs) - 1} or 'whole'")
    return cs[i]


def assignment_target(piece: Piece, a: dict) -> Target:
    if a["level"] not in LEVELS:
        raise ValueError(f"level must be one of {list(LEVELS)}")
    t = target(piece, scope_chunk(piece, a["scope"]), LEVELS[a["level"]])
    return drills.build(piece, t, a["drill"]) if a.get("drill") else t


def describe_assignment(piece: Piece, a: dict) -> str:
    c = scope_chunk(piece, a["scope"])
    where = c.label if a["scope"] == "whole" else f"chunk {int(a['scope']) + 1} of {len(chunks(piece))} ({c.label})"
    text = f"{where}, {level_text(piece, a['level'])}"
    if a.get("drill"):
        return f"Drill: {drills.describe(piece, a['drill'], assignment_target(piece, a))}. From {text}"
    return text


SYSTEM = f"""You are a piano tutor. A self-taught learner is learning the opening of Mozart's Rondo alla Turca,
right hand only, one note at a time. They have an assignment (a passage at a level), they played it, and you have
their recording. Decide what they do next, the way a good teacher would.

How to work:
1. get_assignment and get_learner_history: what they were asked to play and how earlier attempts went. The history
   has a mastery table (a chunk is mastered once passed at full level), a summary of every attempt so far, and any
   refresher in progress.
2. transcribe_recording. For audio, run self_check. Automatic transcription misses very short grace notes, and it can
   add spurious notes at the very start or end, or one octave up or down. Don't blame the learner for those.
   A MIDI recording is exact.
3. compare_to_assignment for the candidate mistakes (located by bar and beat, tagged with their chunk and whether
   that chunk is mastered). Decide which ones are real.
4. score_performance with the mistakes you believe. The rubric gives 0-100 and a band:
   polish >= {rubric.POLISH_AT}, simplify {rubric.CHUNK_BELOW}-{rubric.POLISH_AT - 1}, chunk < {rubric.CHUNK_BELOW}.
5. Decide, then call finish_turn exactly once, with tip_kind.

Assignments: scope is "whole" (the whole excerpt) or a chunk number 0-3 (2-bar chunks), and the level is one of:
  beginner = fewer notes (quick runs thinned to their main notes, no grace notes), slowly at 60 bpm
  intermediate = all the notes, slowly at 60 bpm
  full = all the notes at full tempo, 90 bpm The goal is the whole excerpt at full level. Use preview_version to look at a version
before you assign it.

Guidance (use judgement; say why when you deviate):
- Use the memory. Never send the learner back through a lesson they already finished: a mastered chunk is not
  relearned from beginner level just because it slipped once.
- Whole excerpt at full level:
  - polish band: decision "polish". Give precise feedback on each mistake and keep the same assignment.
    If the score is 100 or close, use "piece_learned".
  - Otherwise, look at where the real mistakes are (each one's chunk, and the mastery table):
    - Mostly in mastered chunks: decision "refresher". Assign the mastered chunk with the most mistakes at full
      level. Tell the learner they learned it before and this is a quick refresher.
    - Mostly in chunks not yet mastered, simplify band: "easier_version" (whole excerpt at intermediate or beginner).
    - Mostly in chunks not yet mastered, chunk band: "beginner_lesson" at the first chunk that is not mastered, at
      the level above its best passed level (beginner if it was never passed). Start at chunk 0 only when nothing
      is mastered.
- Refresher in progress (pending_refresher in the history):
  - The refresher chunk passes (>= {rubric.POLISH_AT}): decision "next_chunk" and assign pending_refresher's
    return_to (usually the whole excerpt at full level).
  - It doesn't: "repeat" once; if it is far off (< {rubric.CHUNK_BELOW}) or still failing, "easier" (one level down)
    and climb back up. Once that chunk passes at full level again, assign return_to.
- Inside a chunk lesson:
  - pass (>= {rubric.POLISH_AT}): "harder" (next level), or "next_chunk" at full level. "next_chunk" goes to the next
    chunk that is not mastered, at beginner level (skip mastered chunks). When every chunk is mastered, assign the
    whole excerpt at full level.
  - not yet: "repeat". If stuck below {rubric.CHUNK_BELOW} twice at this level: "easier".
- Whole excerpt at a lower level: pass -> one level up; far off -> beginner_lesson as above.
- Stuck learner (the history's "stuck" is set: failing the same assignment again, or the same wrong note coming
  back). Don't send another plain "repeat" with the same kind of correction. Bring something new, and say in the
  feedback what is different this time ("Let's try it another way: ..."):
  - a drill (decision "drill"), choosing from the stuck block's untried drills, or one in worked_before;
  - and/or a tip of a kind you haven't used at this spot (tip_kinds in the stuck block). Call get_spot_notes first
    for a pattern, interval or fingering tip. Fingering marked unverified is only "one common fingering is ...",
    never stated as fact.
  Never pick a drill that was tried at this spot and didn't work.
  Which drill fits:
    a wrong note at one spot -> "spot" (that note and its neighbours), or "pause_before" if it comes after a leap
    uneven or dropped notes in a fast run -> "dotted" or "reverse_dotted"
    starts fine but falls apart later in the passage -> "back_chain" (drill_notes 4, then 8, then 0 = all)
    wrong pitches all over, or doesn't know how it goes -> "listen_first"
  For spot and pause_before, give drill_at_mistake_id (the trouble note's id from compare_to_assignment).
  A drill keeps the passage's scope; its level sets the tempo (dotted is always slow).
- Inside a drill (pending_drill in the history):
  - pass: the next back_chain step, or decision "resume" with the passage in pending_drill.return_to.
  - not yet: "repeat" once (it repeats the same drill), then a different drill, or "easier" (the same drill at a
    lower level). After 3 drill attempts without a pass, "resume" anyway, with a new kind of tip.
- tip_kind in finish_turn says how your feedback explains the fix. When nobody is stuck it is usually note_names.
- Look at the history. If the same mistake keeps coming back, say so and focus on it.
Feedback goes to the learner: 2-4 short sentences, warm and concrete, naming the bar, beat and notes. Refer to a
chunk by its bars ("bars 3-4"), never by its number. Being slower than the target is fine while learning, so don't
scold slow playing
(for example "Bar 3, beat 1: you played D5, it's B5"). Say what to do next and why."""

TOOLS = [
    ("get_assignment", "What the learner was asked to play: scope, level, tempo, notes.", {}),
    ("get_learner_history", "Memory of this learner on this piece: mastery per chunk, a summary of every attempt, the "
                            "last 3 attempts, recurring mistakes, any refresher or drill in progress, and whether "
                            "they're stuck (with the trouble spot, what was tried there, and what wasn't).", {}),
    ("get_spot_notes", "Facts about a trouble spot for a technique tip: the notes around it, intervals, the figure's "
                       "shape (turns, steps, leaps), fast run or grace note, and the bar's remark and fingering "
                       "(fingering may be unverified). Give a mistake id, or a bar and beat.",
     {"mistake_id": {"type": "integer"}, "bar": {"type": "integer"}, "beat": {"type": "integer"}}),
    ("transcribe_recording", "Transcribe the recording into notes. MIDI recordings are read exactly.",
     {"onset_threshold": {"type": "number", "description": "0-1, lower = more notes (default 0.5)"},
      "frame_threshold": {"type": "number", "description": "0-1 (default 0.3)"}}),
    ("self_check", "Resynthesize the transcription and compare with the recording per 2 s segment (audio only). "
                   "chroma_distance > ~0.15 means the transcription is unreliable there.", {}),
    ("compare_to_assignment", "Align the transcription to the assignment; candidate mistakes by bar and beat.",
     {"timing_tol_ms": {"type": "number", "description": "default 40"}}),
    ("score_performance", "Rubric score (0-100, parts, band) for the mistakes you believe are real. Give their ids "
                          "from compare_to_assignment; leave out to score all candidates.",
     {"mistake_ids": {"type": "array", "items": {"type": "integer"}}}),
    ("preview_version", "Look at a version (or a drill on it) before assigning it: notes, tempo, difficulty.",
     {"scope": {"type": "string", "description": "'whole' or a chunk number '0'-'3'"},
      "level": {"type": "string", "enum": list(LEVELS)}, **DRILL_ARGS}),
    ("finish_turn", "Your decision, feedback for the learner, and the next assignment. Call exactly once, last.",
     {"decision": {"type": "string", "enum": DECISIONS},
      "feedback": {"type": "string"},
      "mistake_ids": {"type": "array", "items": {"type": "integer"}, "description": "the real mistakes"},
      "next_scope": {"type": "string", "description": "'whole' or a chunk number '0'-'3'"},
      "next_level": {"type": "string", "enum": list(LEVELS)},
      "tip_kind": {"type": "string", "enum": drills.TIP_KINDS,
                   "description": "how your feedback explains the fix: note_names (a plain correction), pattern, "
                                  "interval, fingering, counting, listening, or body"},
      **DRILL_ARGS,
      "reason": {"type": "string", "description": "one sentence: why this next step"}}),
]
REQUIRED = {"preview_version": ["scope", "level"],
            "finish_turn": ["decision", "feedback", "next_scope", "next_level", "tip_kind", "reason"]}
OAI_TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {
    "type": "object", "properties": props, "required": REQUIRED.get(n, [])}}} for n, d, props in TOOLS]


def system_for(piece: Piece) -> str:
    """SYSTEM with the piece's name, chunk count and tempi filled in (identical to SYSTEM for the Rondo)."""
    n = len(chunks(piece))
    out = SYSTEM
    for old, new in [("the opening of Mozart's Rondo alla Turca", piece.intro),
                     ("chunk number 0-3", f"chunk number 0-{n - 1}"),
                     ("slowly at 60 bpm", f"slowly at {round(piece.slow_bpm)} bpm"),
                     ("full tempo, 90 bpm", f"full tempo, {round(piece.bpm)} bpm")]:
        assert old in out, old
        out = out.replace(old, new)
    return out


def oai_tools(piece: Piece) -> list[dict]:
    n = len(chunks(piece))
    return json.loads(json.dumps(OAI_TOOLS).replace("'0'-'3'", f"'0'-'{n - 1}'"))


def _scope(v):
    return "whole" if str(v).strip().lower() in ("whole", "none", "") else int(v)


@dataclass
class TutorSession:
    learner: str
    recording: str
    piece: Piece
    assignment: dict
    progress: dict
    perf: list[Note] | None = None
    candidates: list[dict] = field(default_factory=list)
    rubric: rubric.Rubric | None = None
    result: dict | None = None
    trace: list[dict] = field(default_factory=list)
    memory_root: Path | None = None
    memory_window: int | None = None      # evals: the agent sees only the last k attempts (None = all)

    @property
    def visible_history(self) -> list[dict]:
        """The attempts the agent may see. Saving always keeps the full history; only what the agent reads is
        windowed (eval/sim memory ablation). In-progress refresher/drill bookkeeping stays visible."""
        hist = self.progress.get("history", [])
        if self.memory_window is None:
            return hist
        return hist[-self.memory_window:] if self.memory_window > 0 else []

    def _recurring(self) -> list[dict]:
        if self.memory_window is None:
            return memory.read(self.learner, self.piece.name, root=self.memory_root)
        counts: dict[tuple, dict] = {}
        for h in self.visible_history:
            for m in h.get("mistakes") or []:
                key = (m["type"], m.get("pitch"), round(float(m["time"]), 1))
                e = counts.setdefault(key, {"type": m["type"], "pitch": m.get("pitch"),
                                            "note": self.piece.where(float(m["time"])), "count": 0})
                e["count"] += 1
        return list(counts.values())

    @property
    def is_audio(self) -> bool:
        return Path(self.recording).suffix.lower() not in {".mid", ".midi"}

    @property
    def tgt(self) -> Target:
        return assignment_target(self.piece, self.assignment)

    # ---- tools --------------------------------------------------------------
    def get_assignment(self):
        t = self.tgt
        return {"assignment": self.assignment, "description": describe_assignment(self.piece, self.assignment),
                "bpm": round(self.piece.bpm / t.factor), "n_notes": len(t.notes),
                "notes": notes_to_text(t.notes), "recording_kind": "audio" if self.is_audio else "MIDI (exact)"}

    def _mastery(self) -> list[dict]:
        return M.mastery(self.visible_history, self.piece)

    def get_learner_history(self):
        hist = self.visible_history
        recurring = sorted(self._recurring(), key=lambda e: -e["count"])[:6]
        rt = self.progress.get("return_to")
        dr = self.progress.get("drill_return")
        st = self.stuck
        tried = M.strategies_tried(hist, self.piece, st["spot"]) if st else []
        return {"attempts_so_far": len(hist),
                "mastery": [{k: r[k] for k in ("chunk", "bars", "best_level_passed", "mastered", "relearn_count")}
                            for r in self._mastery()],
                "history_summary": M.summarize(hist, self.piece),
                "last_attempts": [{k: h.get(k) for k in ("assignment", "score", "band", "decision")} for h in hist[-3:]],
                "recurring_mistakes": [{"type": e["type"], "note": pitch_name(e["pitch"]) if e.get("pitch") else None,
                                        "where": e.get("note", ""), "times": e["count"]} for e in recurring],
                "pending_refresher": None if rt is None else {
                    "return_to": rt, "description": describe_assignment(self.piece, rt)},
                "pending_drill": None if dr is None else {
                    "return_to": dr, "description": describe_assignment(self.piece, dr),
                    "drill_attempts_so_far": sum(1 for _ in self._drill_run())},
                "stuck": st and {"reason": st["reason"], "spot": st["spot"]["where"],
                                 "spot_note": pitch_name(st["spot"]["pitch"]) if st["spot"].get("pitch") else None,
                                 "failed_attempts_in_a_row": st["attempts"],
                                 "strategies_tried": tried, **M.untried(tried)}}

    @property
    def stuck(self):
        return M.stuck(self.visible_history, self.piece)

    def _drill_run(self):
        for h in reversed(self.progress.get("history", [])):
            if not h["assignment"].get("drill"):
                return
            yield h

    def get_spot_notes(self, mistake_id=None, bar=None, beat=None):
        from tutor.knowledge import spot_notes
        if mistake_id is not None:
            c = next((c for c in self.candidates if c["id"] == mistake_id), None)
            if c is None:
                raise ValueError("unknown mistake id; call compare_to_assignment first")
            at = self.tgt.to_piece_time(float(c["time"]))
        elif bar is not None:
            p = self.piece
            at = 0.0 if bar == 0 else (p.pickup_beats + (bar - 1) * p.beats_per_bar + ((beat or 1) - 1)) * p.sec_per_beat
        else:
            raise ValueError("give a mistake_id, or a bar and beat")
        return spot_notes(self.piece, at)

    def transcribe_recording(self, onset_threshold=0.5, frame_threshold=0.3):
        self.perf = transcribe(self.recording, backend="basic_pitch" if self.is_audio else "oracle",
                               onset_threshold=onset_threshold, frame_threshold=frame_threshold)
        return {"n_notes": len(self.perf), "text": notes_to_text(self.perf)}

    def self_check(self):
        if not self.is_audio:
            return {"info": "MIDI recording; nothing to check"}
        self._need_perf()
        from tutor.tools.self_check import self_check
        return {"segments": self_check(self.recording, self.perf)}

    def compare_to_assignment(self, timing_tol_ms=40):
        self._need_perf()
        t = self.tgt
        errs = find_errors(t.notes, self.perf, timing_tol=timing_tol_ms / 1000)
        grace = {round(n.onset, 3) for n in t.notes if n.offset - n.onset < 0.1}
        table = self._mastery()
        self.candidates = []
        for i, e in enumerate(errs):
            c = M.chunk_of(self.piece, t.to_piece_time(float(e["time"])))
            self.candidates.append(dict(e, id=i, description=describe_error(e, t.where),
                                        grace_note=e["type"] == "missed" and round(float(e["time"]), 3) in grace,
                                        chunk=c, in_mastered_chunk=table[c]["mastered"]))
        span = lambda ns: (max(n.onset for n in ns) - min(n.onset for n in ns)) if len(ns) > 1 else 0
        ratio = span(self.perf) / span(t.notes) if span(t.notes) and span(self.perf) else None
        tempo = None if ratio is None else ("about the right tempo" if abs(ratio - 1) < 0.07 else
                                            f"about {abs(ratio - 1):.0%} {'slower' if ratio > 1 else 'faster'} "
                                            "than the target tempo")
        return {"n_target_notes": len(t.notes), "n_played_notes": len(self.perf), "tempo": tempo,
                "candidates": [{k: c[k] for k in ("id", "type", "description", "grace_note", "chunk",
                                                  "in_mastered_chunk")} for c in self.candidates],
                "mistakes_by_chunk": [{"chunk": r["chunk"], "bars": r["bars"], "mastered": r["mastered"],
                                       "candidates": sum(c["chunk"] == r["chunk"] for c in self.candidates)}
                                      for r in table if r["chunk"] in M.scope_chunks(self.piece, self.assignment["scope"])]}

    def _pick(self, ids):
        if ids is None:
            return [c for c in self.candidates]
        ids = set(ids)
        return [c for c in self.candidates if c["id"] in ids]

    def score_performance(self, mistake_ids=None):
        t = self.tgt
        self.rubric = rubric.score(t.notes, self._pick(mistake_ids), self.perf, t.bar_beat)
        return self.rubric.to_dict()

    def _drill(self, drill_type, drill_at_mistake_id=None, drill_notes=None) -> dict:
        d = {"type": drill_type}
        if drill_type in drills.NEEDS_AT:
            if drill_at_mistake_id is not None:
                c = next((c for c in self.candidates if c["id"] == drill_at_mistake_id), None)
                if c is None:
                    raise ValueError("unknown drill_at_mistake_id; use an id from compare_to_assignment")
                d["at"] = round(self.tgt.to_piece_time(float(c["time"])), 3)
            elif (self.assignment.get("drill") or {}).get("at") is not None:
                d["at"] = self.assignment["drill"]["at"]
            elif self.stuck and self.stuck["spot"].get("time") is not None:
                d["at"] = self.stuck["spot"]["time"]
            else:
                raise ValueError(f"a {drill_type} drill needs drill_at_mistake_id")
        if drill_type == "back_chain":
            d["notes"] = int(drill_notes or 0)
        return d

    def preview_version(self, scope, level, drill_type=None, drill_at_mistake_id=None, drill_notes=None):
        a = {"scope": _scope(scope), "level": level}
        if drill_type:
            a["drill"] = self._drill(drill_type, drill_at_mistake_id, drill_notes)
        t = assignment_target(self.piece, a)
        return {"description": describe_assignment(self.piece, a), "n_notes": len(t.notes),
                "bpm": round(self.piece.bpm / t.factor), "notes_per_sec": difficulty(t.notes)["notes_per_sec"],
                "notes": notes_to_text(t.notes)}

    def finish_turn(self, decision, feedback, next_scope, next_level, reason, mistake_ids=None, tip_kind=None,
                    drill_type=None, drill_at_mistake_id=None, drill_notes=None):
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {DECISIONS}")
        if tip_kind not in drills.TIP_KINDS:
            raise ValueError(f"tip_kind is required: one of {drills.TIP_KINDS}")
        nxt = {"scope": _scope(next_scope), "level": next_level}
        if decision == "drill" and not drill_type:
            raise ValueError("a drill decision needs drill_type")
        if drill_type and decision != "resume":
            nxt["drill"] = self._drill(drill_type, drill_at_mistake_id, drill_notes)
        elif (decision in ("repeat", "easier") and self.assignment.get("drill")
              and nxt["scope"] == self.assignment["scope"]):
            nxt["drill"] = dict(self.assignment["drill"])   # repeating a drill (or easing it) keeps the drill
        assignment_target(self.piece, nxt)  # validates
        if decision == "resume":
            dr = self.progress.get("drill_return")
            if dr is None:
                raise ValueError("resume returns from a drill, but no drill is in progress")
            if nxt != dr:
                raise ValueError(f"resume must assign the passage the drill came from: scope {dr['scope']}, "
                                 f"level {dr['level']}")
        if decision == "refresher":
            if nxt["scope"] == "whole" or nxt["level"] != "full" or not self._mastery()[nxt["scope"]]["mastered"]:
                raise ValueError("a refresher assigns one mastered chunk at full level; see the mastery table")
        mistakes = self._pick(mistake_ids) if self.candidates else []
        if self.rubric is None or mistake_ids is not None:
            t = self.tgt
            self.rubric = rubric.score(t.notes, mistakes, self.perf, t.bar_beat)
        self.result = {"decision": decision, "feedback": feedback, "reason": reason, "mistakes": mistakes,
                       "next_assignment": nxt, "tip_kind": tip_kind}
        return {"ok": True}

    def _need_perf(self):
        if self.perf is None:
            raise RuntimeError("no transcription yet; call transcribe_recording first")


def current_assignment(learner: str, piece: Piece | None = None, memory_root: Path | None = None) -> dict:
    piece = piece or rondo_piece()
    return memory.read_progress(learner, piece.name, root=memory_root).get("assignment") or dict(FIRST_ASSIGNMENT)


def run_tutor_turn(learner: str, recording: str, piece: Piece | None = None, on_event=None,
                   max_turns: int = 16, save: bool = True, memory_root: Path | None = None,
                   memory_window: int | None = None, intro_note: str = "", system_prompt: str | None = None) -> dict:
    """memory_root: keep this learner's progress, mistakes and transcripts in that folder (default memory_store/
    and runs/tutor_sessions/). The scenario harness gives every tree node its own folder."""
    import time
    started = time.strftime("%Y%m%d-%H%M%S")
    piece = piece or rondo_piece()
    progress = memory.read_progress(learner, piece.name, root=memory_root)
    tx_root = Path(memory_root) / "sessions" if memory_root is not None else None
    assignment = progress.get("assignment") or dict(FIRST_ASSIGNMENT)
    s = TutorSession(learner, recording, piece, assignment, progress, memory_root=memory_root,
                     memory_window=memory_window)
    messages = [{"role": "system", "content": system_prompt or system_for(piece)},
                {"role": "user", "content": (f"{intro_note} " if intro_note else "") + f"Learner: {learner}. "
                                            "Their assignment: "
                                            f"{describe_assignment(piece, assignment)}. "
                                            f"They just sent a {'recording' if s.is_audio else 'MIDI take'}. "
                                            "Listen, decide, and call finish_turn."}]
    usage, stop = tool_loop(messages, oai_tools(piece), s, done=lambda: s.result is not None,
                            nudge="Please call finish_turn with your decision.", tag="tutor",
                            max_turns=max_turns, emit=on_event)
    out = {"assignment": assignment, "assignment_text": describe_assignment(piece, assignment),
           "trace": s.trace, "usage": usage, "perf": s.perf, "target": s.tgt.notes if s.perf is not None else None}
    if s.result is None:
        out.update(error=stop or "the tutor did not finish its turn", decision=None, next_assignment=assignment)
        if save:
            out["transcript"] = str(save_transcript(learner, {
                "learner": learner, "piece": piece.name, "started": started, "recording": str(recording),
                "assignment": assignment, "error": out["error"], "usage": usage, "messages": messages,
                "trace": s.trace}, root=tx_root))
        return out
    out.update(s.result, rubric=s.rubric.to_dict() if s.rubric else None,
               next_assignment_text=describe_assignment(piece, s.result["next_assignment"]))
    if save:
        mistakes = [{**m, "note": m["description"]} for m in s.result["mistakes"]]
        if mistakes:  # mistake log keyed on piece time so chunks and whole-piece attempts line up
            t = s.tgt
            memory.write(learner, piece.name, [dict(m, time=round(t.to_piece_time(float(m["time"])), 3))
                                               for m in mistakes], root=memory_root)
        stuck_now = s.stuck
        t_cur = s.tgt
        progress.setdefault("history", []).append({
            "assignment": assignment, "score": out["rubric"]["total"] if out["rubric"] else None,
            "band": out["rubric"]["band"] if out["rubric"] else None, "decision": s.result["decision"],
            "feedback": s.result["feedback"], "reason": s.result["reason"],
            "next_assignment": s.result["next_assignment"], "recording": str(recording),
            "tip_kind": s.result["tip_kind"], "stuck_spot": stuck_now["spot"] if stuck_now else None,
            "mistakes": [{"type": m["type"], "time": round(t_cur.to_piece_time(float(m["time"])), 3),
                          "pitch": m.get("pitch")} for m in s.result["mistakes"]]})
        progress["assignment"] = s.result["next_assignment"]
        if s.result["decision"] == "refresher" and progress.get("return_to") is None:
            progress["return_to"] = assignment            # come back here once the refresher is done
        elif progress.get("return_to") == s.result["next_assignment"]:
            progress.pop("return_to")                     # back where the refresher started
        if s.result["decision"] == "drill" and progress.get("drill_return") is None:
            progress["drill_return"] = M.passage(assignment)   # the passage they were stuck on
        elif progress.get("drill_return") == s.result["next_assignment"]:
            progress.pop("drill_return")                  # back to the passage
        memory.write_progress(learner, piece.name, progress, root=memory_root)
    if save:
        out["transcript"] = str(save_transcript(learner, {
            "learner": learner, "piece": piece.name, "started": started, "recording": str(recording),
            "attempt": len(progress.get("history", [])), "assignment": assignment,
            "decision": out.get("decision"), "rubric": out.get("rubric"), "feedback": out.get("feedback"),
            "reason": out.get("reason"), "next_assignment": out.get("next_assignment"),
            "mistakes": out.get("mistakes"), "error": out.get("error"), "usage": usage,
            "transcription": [[n.pitch, round(n.onset, 3), round(n.offset, 3)] for n in (s.perf or [])],
            "messages": messages, "trace": s.trace}, root=tx_root))
    return out

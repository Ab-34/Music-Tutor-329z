"""The studio agent: reads the learner's words, the take and memory, previews actions, and proposes one.

    p = propose(learner, piece, data, text="too fast in bar 3", analysis=a)   # data = store.load(...)
    p["action"], p["params"], p["message"], p["predicted_pick"]

It runs on tutor.agent.tool_loop (cost caps, cache, traces). If the LLM is unavailable, the rule-based fallback
(tutor/studio/fallback.py) proposes instead and the result has "fallback": True.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from tutor import mastery as M
from tutor.agent import tool_loop
from tutor.lesson import Piece, chunks
from tutor.notes import pitch_name
from tutor.studio import actions as A
from tutor.studio import fallback, store
from tutor.studio.fingering import suggest
from tutor.studio.state import bpm_range, describe_state, normalize, studio_target
from tutor.tools import memory
from tutor.tools.simplify import difficulty

SYSTEM = """You are a warm, sharp piano teacher working with a self-taught learner. They play {intro} one note at a
time on a laptop keyboard. After each take, or whenever they type something, you choose the ONE next step from 8
practice actions and propose it. They will accept it or pick another, so propose what you really think is best.

The 8 actions (params in brackets):
  chunk      practise one 2-bar section [chunk: 0-{last}, "next", or "whole" to join the sections back]
  speed_up   faster [percent 5-25]            slow_down  slower [percent 5-40]
             (tempo range {lo}-{hi} bpm; the song's full tempo is {full} bpm)
  fingers    show finger numbers on the keys and light up the next key [on: true/false]
  backing    strummed guitar chords and/or a guide voice singing the melody [guitar, voice: true/false]
  tips       1-3 tips and techniques for a trouble spot [tips: list of {{where, kind, text}}]; call get_spot_notes first
  restart    start the song from scratch (whole part, slow, fewer notes; memory is kept)
  simplify   change how many notes [level: 0 = all notes, 1 = fewer notes, 2 = melody skeleton]

How to work:
1. get_state, get_take_analysis (there may be no take: then the learner only typed) and get_learner_history.
2. Reason about what the learner SAID first. An explicit request ("slow it down", "add the guitar", "I want to
   start over") is honoured unless it can't be done; then say why and propose the closest action. Read between the
   lines: "I keep losing my place" -> chunk; "I don't know which finger" -> fingers; "it sounds empty / boring" ->
   backing; "too many notes" -> simplify; "this is too easy" / "I've got this" -> speed_up, the next section, or
   all the notes.
3. Use the take and memory for the details: which section (the one with the most real mistakes, or the recurring
   mistake's bar), how many percent, which spot the tips are about. If the words and the take disagree ("I've got
   it" at a score of 55), be honest about the take, but respect the learner's wish unless it would clearly
   frustrate them; they can always override.
4. Memory: don't propose again an action the learner overrode in the same situation. Name a mistake that keeps
   coming back. Notice what helped before (a score jump after an action).
5. preview_action before proposing anything that changes the notes, to check the result.
6. Call propose_action exactly once, last. predicted_pick = the action you think the learner would choose
   themselves if they had to pick (it may differ from your proposal).

The message goes to the learner: 2-4 short sentences, warm and concrete. Start by showing you heard them (in their
words), name bars, beats and notes, and say what changes and why. Never scold slow playing."""

TOOLS = [
    ("get_state", "The current practice state: section, tempo, how many notes, finger numbers, backing, tips.", {}),
    ("get_take_analysis", "The last take (if any): score 0-100, band, mistakes by bar and beat (ids), tempo, worst "
                          "section. {\"take\": null} if the learner only typed.", {}),
    ("get_learner_history", "Memory of this learner on this song: mastery per section, recurring mistakes, the last "
                            "turns (what they said, score, what you proposed, what they chose, overrides), and "
                            "override counts per action.", {}),
    ("get_spot_notes", "Facts about a trouble spot for tips: neighbouring notes, intervals, shape, fast run, grace "
                       "note, and the suggested fingering. Give a mistake id, or a bar and beat.",
     {"mistake_id": {"type": "integer"}, "bar": {"type": "integer"}, "beat": {"type": "integer"}}),
    ("preview_action", "What an action would produce: the new state, number of notes, tempo, notes per second, and "
                       "the keys to press.",
     {"action": {"type": "string", "enum": list(A.ACTIONS)}, "params": {"type": "object"}}),
    ("propose_action", "Your proposal. Call exactly once, last.",
     {"action": {"type": "string", "enum": list(A.ACTIONS)},
      "params": {"type": "object", "description": "the action's params (see the system prompt)"},
      "message": {"type": "string", "description": "2-4 sentences to the learner"},
      "reason": {"type": "string", "description": "one sentence: why this action over the others"},
      "predicted_pick": {"type": "string", "enum": list(A.ACTIONS),
                         "description": "the action you think the learner would pick themselves"}}),
]
REQUIRED = {"preview_action": ["action"], "propose_action": ["action", "message", "reason", "predicted_pick"]}
OAI_TOOLS = [{"type": "function", "function": {"name": n, "description": d, "parameters": {
    "type": "object", "properties": props, "required": REQUIRED.get(n, [])}}} for n, d, props in TOOLS]


def system_for(piece: Piece) -> str:
    lo, hi = bpm_range(piece)
    return SYSTEM.format(intro=piece.intro, last=len(chunks(piece)) - 1, lo=round(lo), hi=round(hi),
                         full=round(piece.bpm))


def key_text(piece: Piece, state: dict) -> str:
    from gui.keyboard import KEY_OF
    tgt = studio_target(piece, state)
    fs = suggest(tgt.notes)
    bars: dict[int, list[str]] = {}
    for n, f in zip(tgt.notes, fs):
        bars.setdefault(tgt.bar_beat(n.onset)[0], []).append(f"{pitch_name(n.pitch)}({KEY_OF.get(n.pitch, '?')},f{f})")
    return " | ".join(("Pickup" if b == 0 else f"Bar {b}") + ": " + " ".join(v) for b, v in sorted(bars.items()))


@dataclass
class StudioSession:
    learner: str
    piece: Piece
    data: dict
    text: str = ""
    analysis: dict | None = None
    memory_root: Path | None = None
    result: dict | None = None
    trace: list[dict] = field(default_factory=list)

    @property
    def state(self) -> dict:
        return normalize(self.piece, self.data["state"])

    def get_state(self):
        s = self.state
        return {"state": s, "description": describe_state(self.piece, s), "sections": [
            {"chunk": c.index, "bars": c.label} for c in chunks(self.piece)],
            "tempo_range_bpm": bpm_range(self.piece), "full_tempo_bpm": round(self.piece.bpm),
            "keys": key_text(self.piece, s)}

    def get_take_analysis(self):
        a = self.analysis
        if not a:
            return {"take": None, "learner_said": self.text}
        return {"learner_said": self.text, "score": a["score"], "band": a["band"], "parts": a["parts"],
                "tempo": a["tempo"], "n_target_notes": a["n_target"], "n_played_notes": a["n_played"],
                "worst_section": a["worst_chunk"], "played_state": describe_state(self.piece, a["state"]),
                "mistakes": [{k: m[k] for k in ("id", "type", "description", "bar", "beat", "chunk")}
                             for m in a["mistakes"][:20]]}

    def get_learner_history(self):
        turns = self.data.get("turns", [])
        hist = store.history_for_mastery(self.piece, turns)
        rec = sorted(memory.read(self.learner, self.piece.name, root=self.memory_root), key=lambda e: -e["count"])[:6]
        overrides: dict[str, dict] = {}
        for t in turns:
            p = (t.get("proposal") or {}).get("action")
            if p:
                o = overrides.setdefault(p, {"proposed": 0, "overridden": 0})
                o["proposed"] += 1
                o["overridden"] += bool(t.get("override"))
        return {"turns_so_far": len(turns),
                "mastery": [{k: r[k] for k in ("chunk", "bars", "best_level_passed", "mastered")}
                            for r in M.mastery(hist, self.piece)],
                "recurring_mistakes": [{"type": e["type"], "note": pitch_name(e["pitch"]) if e.get("pitch") else None,
                                        "where": self.piece.where(float(e["time"])), "times": e["count"]} for e in rec],
                "last_turns": [{"said": t.get("text"), "score": (t.get("take") or {}).get("score"),
                                "proposed": (t.get("proposal") or {}).get("action"),
                                "chose": (t.get("choice") or {}).get("action"), "override": t.get("override"),
                                "state_after": describe_state(self.piece, t["state_after"])
                                if t.get("state_after") else None} for t in turns[-8:]],
                "overrides_by_action": overrides}

    def get_spot_notes(self, mistake_id=None, bar=None, beat=None):
        from tutor.knowledge import spot_notes
        from tutor.studio.chords import bar_start
        if mistake_id is not None:
            m = next((m for m in (self.analysis or {}).get("mistakes", []) if m["id"] == mistake_id), None)
            if m is None:
                raise ValueError("unknown mistake id")
            at = m["piece_time"]
        elif bar is not None:
            at = 0.0 if bar == 0 else bar_start(self.piece, bar) + ((beat or 1) - 1) * self.piece.sec_per_beat
        else:
            raise ValueError("give a mistake_id, or a bar and beat")
        out = spot_notes(self.piece, at)
        mel = self.piece.melody
        i = min(range(len(mel)), key=lambda k: abs(mel[k].onset - at))
        fs = suggest(mel)
        out["suggested_fingering_around_spot"] = [f"{pitch_name(mel[k].pitch)}: finger {fs[k]}"
                                                  for k in range(max(0, i - 3), min(len(mel), i + 4))]
        return out

    def preview_action(self, action, params=None):
        new = A.apply(self.piece, self.state, action, params or {})
        t = studio_target(self.piece, new)
        return {"new_state": describe_state(self.piece, new), "n_notes": len(t.notes), "bpm": new["bpm"],
                "notes_per_sec": difficulty(t.notes)["notes_per_sec"], "keys": key_text(self.piece, new)}

    def propose_action(self, action, message, reason, predicted_pick, params=None):
        params = dict(params or {})
        if action == "tips" and not params.get("tips"):
            raise ValueError("a tips proposal needs params.tips: 1-3 tips ({where, kind, text})")
        new = A.apply(self.piece, self.state, action, params)      # validates
        if predicted_pick not in A.ACTIONS:
            raise ValueError(f"predicted_pick must be one of {list(A.ACTIONS)}")
        self.result = {"action": action, "params": params, "message": message, "reason": reason,
                       "predicted_pick": predicted_pick, "tips": new.get("tips") if action == "tips" else None,
                       "fallback": False}
        return {"ok": True, "new_state": describe_state(self.piece, new)}


def propose(learner: str, piece: Piece, data: dict, text: str = "", analysis: dict | None = None,
            memory_root: Path | None = None, use_llm: bool = True, emit=None) -> dict:
    if use_llm:
        s = StudioSession(learner, piece, data, text, analysis, memory_root)
        intro = (f"The learner says: “{text.strip()}”. " if text.strip() else "The learner didn't type anything. ")
        intro += "They just played a take." if analysis else "There is no new take."
        messages = [{"role": "system", "content": system_for(piece)},
                    {"role": "user", "content": f"Learner: {learner}. {intro} Decide and call propose_action."}]
        try:
            usage, stop = tool_loop(messages, OAI_TOOLS, s, done=lambda: s.result is not None,
                                    nudge="Please call propose_action with your proposal.", tag="studio",
                                    max_turns=12, emit=emit)
            if s.result is not None:
                return {**s.result, "usage": usage, "trace": s.trace}
            note = stop or "the tutor did not finish"
        except Exception as e:   # no key, budget reached, network: fall back to the rules
            note = f"{type(e).__name__}: {e}"
        out = fallback.propose(piece, data["state"], text, analysis)
        out["fallback_reason"] = note
        return out
    return fallback.propose(piece, data["state"], text, analysis)

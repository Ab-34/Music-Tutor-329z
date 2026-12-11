"""The tutor systems compared in the simulated lessons (spec C2). Each one: decide(ctx) -> Action.

    rules         README band table over the agent's assignment space; flags every aligned mistake; no drills
    workflow      rules decisions; one LLM call writes the feedback and picks the tip kind
    single_llm    one LLM call on raw target + played notes, then a cheap parser call to structured fields
    agent_m*      the real tutor agent (tutor/tutor_agent.py) with memory_window 0 / 5 / all
    oracle        reads the learner's true state; the upper bound
    repeat_whole  calibration only: always the whole piece at full tempo, no feedback
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from tutor import rubric
from tutor.drills import TIP_KINDS
from tutor.lesson import Piece, Target, chunks, describe_error
from tutor.notes import Note
from tutor.tools.align import find_errors

from eval.sim.actions import LEVEL_ORDER, Action

WHOLE_FULL = {"scope": "whole", "level": "full"}
DONE_AT = 97              # rules: whole excerpt at full tempo this high -> piece learned
MAX_ON_PASSAGE = 8        # rules: attempts on one chunk before moving on anyway (tutor/lesson.py guard)


@dataclass
class Ctx:
    piece: Piece
    assignment: dict
    target: Target
    take: list[Note]
    take_path: Path
    session: int
    new_session: bool
    attempt: int                     # 0-based over the lesson
    learner: object = None           # FeedbackLearner, for the oracle only
    true_errors: list[dict] = field(default_factory=list)   # oracle only
    history: list[dict] = field(default_factory=list)       # this system's own rows (assignment, score, ...)


def aligned(ctx: Ctx) -> tuple[list[dict], rubric.Rubric]:
    t = ctx.target
    errs = find_errors(t.notes, ctx.take)
    return errs, rubric.score(t.notes, errs, ctx.take, t.bar_beat)


def piece_times(ctx: Ctx, errs: list[dict]) -> list[float]:
    return [round(ctx.target.to_piece_time(float(e["time"])), 3) for e in errs]


def template_feedback(ctx: Ctx, errs: list[dict], r: rubric.Rubric) -> str:
    descs = [describe_error(e, ctx.target.where) for e in errs]
    if not descs:
        return f"Clean take ({r.total}/100): every note right and on time."
    return f"{r.total}/100. Fix these: " + "; ".join(descs[:4]) + ("; …" if len(descs) > 4 else "") + "."


# ---- rules ------------------------------------------------------------------

def rules_next(a: dict, score: int, same_scores: list[int], n_chunks: int, on_passage: int) -> tuple[str, dict, str]:
    """(raw decision, next assignment, reason). same_scores: earlier scores on this exact assignment, newest last."""
    lv = LEVEL_ORDER.index(a["level"])
    up = lambda: {"scope": a["scope"], "level": LEVEL_ORDER[lv + 1]}
    down = lambda: {"scope": a["scope"], "level": LEVEL_ORDER[max(lv - 1, 0)]}
    fail_twice = len(same_scores) >= 1 and same_scores[-1] < rubric.CHUNK_BELOW and score < rubric.CHUNK_BELOW
    if a["scope"] == "whole":
        if a["level"] == "full":
            if score >= DONE_AT:
                return "piece_learned", dict(a), f"scored {score} on the whole piece at full tempo"
            if score >= rubric.POLISH_AT:
                return "polish", dict(a), f"polish band ({score})"
            if score >= rubric.CHUNK_BELOW:
                return "easier_version", {"scope": "whole", "level": "intermediate"}, f"simplify band ({score})"
            return "beginner_lesson", {"scope": 0, "level": "beginner"}, f"chunk band ({score})"
        if score >= rubric.POLISH_AT:
            return "harder", up(), f"passed at {a['level']} ({score})"
        if score < rubric.CHUNK_BELOW:
            return "beginner_lesson", {"scope": 0, "level": "beginner"}, f"chunk band ({score})"
        return "repeat", dict(a), f"not yet ({score})"
    c = int(a["scope"])
    if score >= rubric.POLISH_AT or on_passage >= MAX_ON_PASSAGE:
        why = f"passed ({score})" if score >= rubric.POLISH_AT else f"attempt cap ({MAX_ON_PASSAGE}) on this chunk"
        if a["level"] != "full" and score >= rubric.POLISH_AT:
            return "harder", up(), why
        if c + 1 < n_chunks:
            return "next_chunk", {"scope": c + 1, "level": "beginner"}, why
        return "next_chunk", dict(WHOLE_FULL), why + "; every chunk done, back to the whole piece"
    if fail_twice and lv > 0:
        return "easier", down(), f"below {rubric.CHUNK_BELOW} twice in a row"
    return "repeat", dict(a), f"not yet ({score})"


class RulesTutor:
    name = "rules"

    def _decide(self, ctx: Ctx):
        errs, r = aligned(ctx)
        a = {k: v for k, v in ctx.assignment.items() if k != "drill"}
        same = [h["score"] for h in ctx.history if h["assignment"] == a]
        on_passage = 0
        for h in reversed(ctx.history):            # attempts in a row on this passage (any level)
            if str(h["assignment"]["scope"]) != str(a["scope"]):
                break
            on_passage += 1
        raw, nxt, why = rules_next(a, r.total, same, len(chunks(ctx.piece)), on_passage + 1)
        return errs, r, raw, nxt, why

    def decide(self, ctx: Ctx) -> Action:
        errs, r, raw, nxt, why = self._decide(ctx)
        return Action(nxt, piece_times(ctx, errs), "note_names", template_feedback(ctx, errs, r),
                      raw == "piece_learned", raw, why, extra={"score": r.total})


# ---- oracle -----------------------------------------------------------------

DRILL_FOR = {"wrong_pitch": "spot", "missed": "dotted", "timing": "dotted"}


class OracleTutor:
    """Knows the learner's true per-note reliability and this take's true mistakes."""
    name = "oracle"
    DONE_AT = 90
    SLOW_BELOW = 0.6
    DRILL_BELOW = 0.5
    CHUNK_OK = 0.93
    NOTE_OK = 0.8

    def decide(self, ctx: Ctx) -> Action:
        L = ctx.learner
        truth = L.true_score()
        flagged = [e["time"] for e in ctx.true_errors]
        tip = TIP_KINDS[ctx.attempt % len(TIP_KINDS)]      # vary the explanation, so repeats don't wear out
        if truth >= self.DONE_AT:
            return Action(dict(WHOLE_FULL), flagged, tip, "", True, "piece_learned", f"true score {truth}")
        mel = ctx.piece.melody
        rows = []
        for c in chunks(ctx.piece):
            idx = [i for i, n in enumerate(mel) if any(n is m for m in c.notes)]
            rows.append((sum(L.r_full[i] for i in idx) / len(idx), c.index, idx))
        mean, c, idx = min(rows, key=lambda r: (min(L.r_full[i] for i in r[2]) >= self.NOTE_OK, r[0]))
        if mean >= self.CHUNK_OK and min(L.r_full) >= self.NOTE_OK:
            return Action(dict(WHOLE_FULL), flagged, tip, "", False, "whole", f"every chunk >= {self.CHUNK_OK}")
        nxt = {"scope": c, "level": "intermediate" if mean < self.SLOW_BELOW else "full"}
        worst = min(idx, key=lambda i: L.r_full[i])
        if L.r_full[worst] < self.DRILL_BELOW:
            kind = DRILL_FOR[L.kind[worst]]
            nxt["drill"] = {"type": kind, "at": round(mel[worst].onset, 3)} if kind == "spot" else {"type": kind}
        return Action(nxt, flagged, tip, "", False, "drill" if "drill" in nxt else "chunk",
                      f"weakest chunk {c} (mean {mean:.2f})")


class RepeatWholeTutor:
    """Calibration only: the whole piece at full tempo every time, no feedback at all."""
    name = "repeat_whole"

    def decide(self, ctx: Ctx) -> Action:
        return Action(dict(WHOLE_FULL), [], "note_names", "", False, "repeat", "calibration baseline")


# ---- LLM systems --------------------------------------------------------------

import json as _json
import os as _os
import re as _re

PARSER_MODEL = _os.environ.get("TUTOR_PARSER_MODEL", "anthropic/claude-haiku-5.5")


def _json_of(text: str) -> dict:
    m = _re.search(r"\{.*\}", text or "", _re.S)
    if not m:
        raise ValueError(f"no JSON object in reply: {text[:200]!r}")
    return _json.loads(m.group(0))


def piece_time_of(piece: Piece, bar: int, beat: int | float) -> float:
    """Bar 0 = pickup (tutor_agent.get_spot_notes uses the same map)."""
    if bar <= 0:
        return 0.0
    return (piece.pickup_beats + (bar - 1) * piece.beats_per_bar + (max(beat, 1) - 1)) * piece.sec_per_beat


def score_text(ctx: Ctx) -> str:
    """The assignment's notes with bar and beat (what a teacher reads off the score)."""
    from tutor.notes import pitch_name
    p, out = ctx.piece, []
    for n in ctx.target.notes:
        t = ctx.target.to_piece_time(n.onset)
        b = t / p.sec_per_beat - p.pickup_beats
        where = "pickup" if b < -1e-3 else f"bar {int(b // p.beats_per_bar) + 1} beat {b % p.beats_per_bar + 1:.2f}"
        out.append(f"{pitch_name(n.pitch)} ({where}, {n.onset:.2f}s)")
    return ", ".join(out)


def take_text(ctx: Ctx) -> str:
    from tutor.notes import pitch_name
    return ", ".join(f"{pitch_name(n.pitch)}@{n.onset:.2f}s" for n in ctx.take) or "(nothing)"


class WorkflowTutor(RulesTutor):
    """Rules decide; one LLM call writes the feedback and picks the tip kind."""
    name = "workflow"

    def decide(self, ctx: Ctx) -> Action:
        from tutor import llm
        from tutor.tutor_agent import describe_assignment
        from eval.sim.prompts import BREAK_NOTE, WORKFLOW_SYSTEM
        errs, r, raw, nxt, why = self._decide(ctx)
        descs = [describe_error(e, ctx.target.where) for e in errs]
        user = ((BREAK_NOTE + "\n" if ctx.new_session and ctx.session else "") +
                f"Assignment they played: {describe_assignment(ctx.piece, ctx.assignment)}.\n"
                f"Score: {r.summary()}.\nMistakes found: {'; '.join(descs) or 'none'}.\n"
                f"Decision: {raw} ({why}). Next assignment: {describe_assignment(ctx.piece, nxt)}.")
        resp = llm.chat([{"role": "system", "content": WORKFLOW_SYSTEM}, {"role": "user", "content": user}],
                        tag="sim_workflow", max_tokens=4000)
        cost = resp["cost_usd"]
        try:
            out = _json_of(llm.text_of(resp))
            fb, tip = str(out.get("feedback", "")), out.get("tip_kind")
        except Exception:
            fb, tip = llm.text_of(resp), None
        tip = tip if tip in TIP_KINDS else "note_names"
        return Action(nxt, piece_times(ctx, errs), tip, fb, raw == "piece_learned", raw, why, cost,
                      extra={"score": r.total})


class SingleLLMTutor:
    """One call on the raw notes (no tools, no alignment, no history); a cheap parser turns prose into fields."""
    name = "single_llm"

    def decide(self, ctx: Ctx) -> Action:
        from tutor import llm
        from tutor.tutor_agent import describe_assignment
        from eval.sim.prompts import BREAK_NOTE, PARSER_SCHEMA, parser_system, single_system
        user = ((BREAK_NOTE + "\n" if ctx.new_session and ctx.session else "") +
                f"Their assignment: {describe_assignment(ctx.piece, ctx.assignment)}.\n"
                f"Assignment notes: {score_text(ctx)}\nWhat they played: {take_text(ctx)}")
        resp = llm.chat([{"role": "system", "content": single_system(ctx.piece)}, {"role": "user", "content": user}],
                        tag="sim_single", max_tokens=8000)
        feedback, cost = llm.text_of(resp), resp["cost_usd"]
        presp = llm.chat([{"role": "system", "content": parser_system(ctx.piece).replace("{current_level}",
                                                                              ctx.assignment["level"])},
                          {"role": "user", "content": f"Current assignment: "
                                                      f"{describe_assignment(ctx.piece, ctx.assignment)}\n"
                                                      f"Tutor feedback:\n{feedback}"}],
                         model=PARSER_MODEL, tag="sim_parser", max_tokens=4000,
                         response_format={"type": "json_schema",
                                          "json_schema": {"name": "tutor_action", "schema": PARSER_SCHEMA}})
        cost += presp["cost_usd"]
        parsed = _json_of(llm.text_of(presp))
        act = parse_action(ctx, parsed)
        act.feedback, act.cost_usd, act.extra = feedback, cost, {"parsed": parsed}
        return act


def parse_action(ctx: Ctx, d: dict) -> Action:
    """Parser JSON -> Action. Anything unusable falls back to repeating the current assignment (error noted)."""
    from tutor.tutor_agent import assignment_target
    p, problems = ctx.piece, []
    flagged = []
    for m in d.get("mistakes") or []:
        try:
            flagged.append(round(piece_time_of(p, int(m["bar"]), int(m["beat"])), 3))
        except Exception:
            problems.append(f"bad mistake {m}")
    scope = str(d.get("next_scope", "")).strip().lower()
    nxt = {"scope": "whole" if scope in ("whole", "", "none") else scope, "level": d.get("next_level")}
    try:
        if nxt["scope"] != "whole":
            nxt["scope"] = int(nxt["scope"])
        dt = d.get("drill_type")
        if dt:
            if dt not in DRILL_TYPES:
                raise ValueError(f"unknown drill {dt}")
            drill = {"type": dt}
            if dt in ("spot", "pause_before"):
                if d.get("drill_bar") is None:
                    raise ValueError("spot drill without a bar")
                drill["at"] = round(piece_time_of(p, int(d["drill_bar"]), int(d.get("drill_beat") or 1)), 3)
            if dt == "back_chain":
                drill["notes"] = 0
            nxt["drill"] = drill
        assignment_target(p, nxt)
    except Exception as e:
        problems.append(f"invalid next assignment {nxt}: {e}")
        nxt = dict(ctx.assignment)
    tip = d.get("tip_kind") if d.get("tip_kind") in TIP_KINDS else "note_names"
    done = bool(d.get("done"))
    raw = "piece_learned" if done else ("drill" if nxt.get("drill") else "single_llm")
    return Action(nxt, flagged, tip, "", done, raw, "", error="; ".join(problems) or None)


from tutor.drills import DRILLS as _DRILLS  # noqa: E402

DRILL_TYPES = set(_DRILLS)


class AgentTutor:
    """The real tutor agent (tutor/tutor_agent.run_tutor_turn) with its memory windowed to the last k attempts."""

    def __init__(self, memory_window: int | None, root: Path | None = None, prompt: str = "v1"):
        self.memory_window = memory_window
        self.prompt = prompt
        self.name = "agent_v2" if prompt == "v2" else f"agent_m{'all' if memory_window is None else memory_window}"
        self.root = root

    def start(self, lesson_id: str) -> None:
        import shutil
        from eval.sim.run import OUT
        self.learner = lesson_id
        self.mem = (self.root or OUT / "agent_memory") / lesson_id
        shutil.rmtree(self.mem, ignore_errors=True)       # a fresh learner every lesson
        self.mem.mkdir(parents=True)

    def decide(self, ctx: Ctx) -> Action:
        from eval.sim.prompts import BREAK_NOTE
        from tutor.tutor_agent import run_tutor_turn
        system_prompt = None
        if self.prompt == "v2":
            from eval.sim.prompt_v2 import SYSTEM_V2 as system_prompt
        res = run_tutor_turn(self.learner, str(ctx.take_path), ctx.piece, save=True, memory_root=self.mem,
                             memory_window=self.memory_window, system_prompt=system_prompt,
                             intro_note=BREAK_NOTE if ctx.new_session and ctx.session else "")
        cost = res["usage"]["cost_usd"]
        if res.get("error") or not res.get("decision"):
            return Action(dict(ctx.assignment), [], "note_names", "", False, "repeat", "agent did not finish",
                          cost, error=res.get("error") or "no decision")
        flagged = [round(ctx.target.to_piece_time(float(m["time"])), 3) for m in res.get("mistakes") or []]
        return Action(res["next_assignment"], flagged, res.get("tip_kind") or "note_names", res.get("feedback", ""),
                      res["decision"] == "piece_learned", res["decision"], res.get("reason", ""), cost,
                      extra={"score": (res.get("rubric") or {}).get("total"), "transcript": res.get("transcript"),
                             "tools": [t.get("tool") for t in res.get("trace", []) if t.get("tool")]})


class LLMPlanTutor:
    """Open loop: ONE LLM call per lesson, on the first take, writes the whole plan; afterwards the plan is followed
    blindly and per-attempt corrections come from the rules' alignment with template feedback."""
    name = "llm_plan"

    def start(self, lesson_id: str) -> None:
        self.plan, self.problems = None, []

    def _make_plan(self, ctx: Ctx) -> tuple[list[dict], str, float]:
        from tutor import llm
        from eval.sim.prompts import PLAN_SYSTEM
        user = f"Assignment notes: {score_text(ctx)}\nWhat they played: {take_text(ctx)}"
        resp = llm.chat([{"role": "system", "content": PLAN_SYSTEM}, {"role": "user", "content": user}],
                        tag="sim_plan", max_tokens=12000, response_format={"type": "json_object"})
        d = _json_of(llm.text_of(resp))
        return validate_plan(ctx, d.get("plan") or [], self.problems), str(d.get("feedback", "")), resp["cost_usd"]

    def decide(self, ctx: Ctx) -> Action:
        errs, r = aligned(ctx)
        cost, fb = 0.0, template_feedback(ctx, errs, r)
        if getattr(self, "plan", None) is None:
            self.problems = []
            self.plan, fb_llm, cost = self._make_plan(ctx)
            fb = fb_llm or fb
        k = ctx.attempt                     # plan[k] is the assignment after attempt k (0-based)
        if k >= len(self.plan):
            return Action(dict(ctx.assignment), piece_times(ctx, errs), "note_names", fb, True, "plan_done",
                          "end of plan", cost, extra={"score": r.total})
        nxt = self.plan[k]
        return Action(nxt, piece_times(ctx, errs), "note_names", fb, False, "drill" if nxt.get("drill") else "plan",
                      f"plan step {k + 1}/{len(self.plan)}", cost,
                      error="; ".join(self.problems) if k == 0 and self.problems else None,
                      extra={"score": r.total, **({"plan_len": len(self.plan)} if k == 0 else {})})


def validate_plan(ctx: Ctx, steps: list, problems: list) -> list[dict]:
    """Each step -> a valid assignment; an invalid step repeats the previous valid one (noted in problems)."""
    out, prev = [], {"scope": "whole", "level": "full"}
    for i, st in enumerate(steps[:31]):
        try:
            a = parse_action(ctx, {"next_scope": str(st.get("scope", "")), "next_level": st.get("level"),
                                   "drill_type": st.get("drill_type"), "drill_bar": st.get("drill_bar"),
                                   "drill_beat": st.get("drill_beat"), "mistakes": [], "tip_kind": "note_names",
                                   "done": False})
            if a.error:
                raise ValueError(a.error)
            prev = a.next_assignment
        except Exception as e:
            problems.append(f"step {i + 2}: {e}")
        out.append(dict(prev))
    return out

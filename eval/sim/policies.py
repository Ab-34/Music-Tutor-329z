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

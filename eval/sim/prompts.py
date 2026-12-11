"""Prompts for the LLM baselines (workflow, single LLM) and the single-LLM parser."""
from tutor.drills import DRILLS, TIP_KINDS

BREAK_NOTE = "This is the start of a new practice session, after a break of a few days."

WORKFLOW_SYSTEM = f"""You are a piano tutor writing feedback for a self-taught learner of the opening of Mozart's
Rondo alla Turca (right hand). The decision about what they practise next has already been made; don't change it.
Write the feedback for this take: 2-4 short sentences, warm and concrete, naming the bar, beat and notes of the
mistakes that matter, and say what to practise next and why. Being slower than the target is fine while learning.
Also choose tip_kind, how your feedback explains the fix: one of {TIP_KINDS}.
Reply with JSON only: {{"feedback": "...", "tip_kind": "..."}}"""

SINGLE_SYSTEM = f"""You are a piano tutor. A self-taught learner is learning the opening of Mozart's Rondo alla Turca,
right hand only (pickup + bars 1-8, 2/4 time, 90 bpm at full tempo). They were given an assignment and played it.
You get the notes of the assignment (with bar and beat) and the notes they played (seconds from the start of their
take; they may be slower than the target). Compare them, decide which mistakes are real, and decide what they
should practise next, the way a good teacher would.

What you can assign next:
- scope: the whole excerpt, or one 2-bar chunk: "pickup + bars 1-2", "bars 3-4", "bars 5-6", "bars 7-8"
- level: beginner (fewer notes: quick runs thinned, no grace notes, 60 bpm), intermediate (all notes, 60 bpm),
  full (all notes at 90 bpm). The goal is the whole excerpt at full level.
- optionally a practice drill on that passage: {", ".join(f"{k} ({v})" for k, v in DRILLS.items())}
- or say the piece is learned.

Write your reply to the learner: 2-4 short sentences naming the bar, beat and notes of the real mistakes, then say
exactly what to practise next (passage, level, any drill) and why."""

PARSER_SYSTEM = f"""Convert a piano tutor's feedback into JSON. Use only what the feedback says.
Fields:
  next_scope: "whole", or the chunk the tutor assigns: 0 = pickup + bars 1-2, 1 = bars 3-4, 2 = bars 5-6, 3 = bars 7-8
  next_level: "beginner" | "intermediate" | "full"  (slowly with all notes = intermediate; fewer/simplified notes =
              beginner; at full speed = full). If the tutor doesn't say, keep the current level: {{current_level}}.
  drill_type: one of {list(DRILLS)} or null; drill_bar, drill_beat: the spot for spot / pause_before drills, else null
  mistakes: list of {{"bar": int, "beat": int}} for every mistake the tutor names (bar 0 = the pickup)
  tip_kind: how the feedback explains the fix, one of {TIP_KINDS}
  done: true only if the tutor says the piece is learned
Reply with the JSON object only."""

PARSER_SCHEMA = {
    "type": "object",
    "properties": {
        "next_scope": {"type": "string"},
        "next_level": {"type": "string", "enum": ["beginner", "intermediate", "full"]},
        "drill_type": {"type": ["string", "null"]},
        "drill_bar": {"type": ["integer", "null"]},
        "drill_beat": {"type": ["integer", "null"]},
        "mistakes": {"type": "array", "items": {"type": "object", "properties": {
            "bar": {"type": "integer"}, "beat": {"type": "integer"}}, "required": ["bar", "beat"]}},
        "tip_kind": {"type": "string"},
        "done": {"type": "boolean"},
    },
    "required": ["next_scope", "next_level", "drill_type", "drill_bar", "drill_beat", "mistakes", "tip_kind", "done"],
}

PLAN_SYSTEM = f"""You are a piano tutor planning a whole course of practice in advance. A self-taught learner is learning
the opening of Mozart's Rondo alla Turca, right hand only (pickup + bars 1-8, 2/4 time, 90 bpm at full tempo). You
hear their first attempt at the whole excerpt (notes below), and then you will NOT hear them again: write the
full plan now. The course is 4 practice sessions of 8 attempts (32 attempts in all, with a break of a few days
between sessions); this first attempt is attempt 1, so plan attempts 2-32.

Each step assigns:
- scope: "whole", or a 2-bar chunk: 0 = pickup + bars 1-2, 1 = bars 3-4, 2 = bars 5-6, 3 = bars 7-8
- level: "beginner" (fewer notes, 60 bpm), "intermediate" (all notes, 60 bpm), "full" (all notes, 90 bpm)
- optionally drill_type, one of {list(DRILLS)} (for spot / pause_before also give drill_bar and drill_beat)
The goal is the whole excerpt at full level by the end. You may end the plan early if you think 31 steps aren't
needed.
Reply with JSON only: {{"plan": [{{"scope": "...", "level": "...", "drill_type": null, "drill_bar": null,
"drill_beat": null}}, ...], "feedback": "2-4 sentences to the learner about this first attempt"}}"""


def _chunk_names(piece) -> list[str]:
    from tutor.lesson import chunks
    return [c.label[0].lower() + c.label[1:].replace("–", "-") for c in chunks(piece)]


def _fill(text: str, pairs: list[tuple[str, str]]) -> str:
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new)
    return text


def single_system(piece) -> str:
    """SINGLE_SYSTEM for any piece (identical for the Rondo)."""
    names = _chunk_names(piece)
    return _fill(SINGLE_SYSTEM, [
        ("the opening of Mozart's Rondo alla Turca,\nright hand only (pickup + bars 1-8, 2/4 time, 90 bpm at full tempo)",
         f"{piece.intro},\nright hand only ({piece.span_text}, {piece.meter} time, {round(piece.bpm)} bpm at full tempo)"),
        ('one 2-bar chunk: "pickup + bars 1-2", "bars 3-4", "bars 5-6", "bars 7-8"',
         "one 2-bar chunk: " + ", ".join(f'"{n}"' for n in names)),
        ("60 bpm", f"{round(piece.slow_bpm)} bpm"),
        ("full (all notes at 90 bpm)", f"full (all notes at {round(piece.bpm)} bpm)"),
    ])


def parser_system(piece) -> str:
    names = _chunk_names(piece)
    return _fill(PARSER_SYSTEM, [
        ("0 = pickup + bars 1-2, 1 = bars 3-4, 2 = bars 5-6, 3 = bars 7-8",
         ", ".join(f"{i} = {n}" for i, n in enumerate(names))),
    ])

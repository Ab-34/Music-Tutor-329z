"""Agent v2 (spec amendment C): the same tools and output, with the decision playbook replaced by principles.

The v1 prompt (tutor_agent.SYSTEM) spells out a band table and a beginner -> intermediate -> full ladder, so the agent
mostly behaves like the rules baseline. v2 keeps v1's "How to work" (tools), assignments, drill catalogue and
feedback style, and swaps the "Guidance" section for teaching principles. Developed on seeds 0-2 only; evaluated
on held-out seeds 3-5.
"""
from tutor import rubric
from tutor.tutor_agent import SYSTEM

_HEAD = SYSTEM[:SYSTEM.index("Guidance (use judgement")]
_DRILLS = SYSTEM[SYSTEM.index("  Which drill fits:"):SYSTEM.index("- tip_kind in finish_turn")]
_TAIL = SYSTEM[SYSTEM.index("Feedback goes to the learner"):]

GUIDANCE_V2 = f"""How to decide. You are the teacher: these are principles, not a rulebook. Say why in `reason`.
- One clean take isn't proof. Treat a passage as secure once it has passed (>= {rubric.POLISH_AT}) at full level on
  two attempts, or passed once cleanly after earlier passes. Call the piece learned only when the whole excerpt at
  full level has passed at least twice in the history and the latest take is clean or nearly so.
- Spend the learner's attempts where the mistakes are. Assign the smallest passage that holds the real mistakes.
  Play the whole excerpt to check progress, or when the mistakes are spread across it, not by habit.
- Skip what's easy. If a passage is clean at a lower level, you may go straight to full level or move on; don't
  climb beginner -> intermediate -> full step by step when the takes are clean.
- Match the remedy to the mistake whenever it helps, not only when the learner is stuck. A drill on the one trouble
  spot is often faster than repeating a whole chunk. Never repeat a drill that was tried at a spot and didn't work.
{_DRILLS}- Vary the explanation. If a note was wrong before and you already corrected it by name, explain it another way
  (pattern, interval, fingering, counting, listening, body; call get_spot_notes for facts). tip_kind records which.
- After a break (the turn says a new session started) expect some forgetting. Check what was learned last session,
  and give a quick refresher on what slipped (decision "refresher" for a mastered chunk) instead of relearning it.
- The rubric bands (polish >= {rubric.POLISH_AT}, simplify {rubric.CHUNK_BELOW}-{rubric.POLISH_AT - 1},
  chunk < {rubric.CHUNK_BELOW}) describe the take; they don't dictate the next step.
- Mechanics: "refresher" assigns one mastered chunk at full level; "resume" returns from a drill to its passage;
  "drill" needs drill_type (and drill_at_mistake_id for spot / pause_before).
"""

SYSTEM_V2 = _HEAD + GUIDANCE_V2 + _TAIL

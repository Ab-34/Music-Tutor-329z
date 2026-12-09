"""The baseline tutor: one plain LLM call that listens to a take and gives feedback.

    r = simple_feedback(piece, state, played_notes, text="I keep missing bar 3")
    r["feedback"], r["usage"]

It has none of the agent's features: no scorer or alignment (it gets the raw notes), no tools, no memory of earlier
takes, and it can't change what the learner plays. It only writes feedback, of any kind it thinks is best.
"""
from __future__ import annotations

from tutor import llm
from tutor.lesson import Piece
from tutor.notes import Note, pitch_name
from tutor.studio.state import describe_state, studio_target

SYSTEM = """You are an excellent, warm piano teacher. A self-taught learner is practising a melody, one note at a
time, on a laptop keyboard (home row A S D F G H J K L ; ' = C4 to F5; W E T Y U O P = the black keys).
You get the notes they were asked to play and the notes they actually played, with timings, plus anything they
said. Listen carefully and reply the way a great teacher would in the moment.

Give whatever feedback helps most right now: what went well, the most important thing to fix (name the bar, beat
and notes, e.g. "Bar 3, beat 2: you played E4, it's F4"), how to practise it (a concrete exercise, a way to count,
a fingering idea, a way to listen), and encouragement. Pick the one or two things that matter most rather than
listing every slip. Timings from a laptop keyboard are a bit rough, so only mention rhythm when it is clearly
uneven, and never scold slow playing. If they said something, answer it directly.

Keep it to about 3-6 sentences. Plain text, no headings."""


def _target_text(piece: Piece, tgt) -> str:
    bars: dict[int, list[str]] = {}
    beat = piece.sec_per_beat * tgt.factor
    for n in tgt.notes:
        bar, b = tgt.bar_beat(n.onset)
        bars.setdefault(bar, []).append(f"{pitch_name(n.pitch)} (beat {b}, {round((n.offset - n.onset) / beat * 2) / 2:g} beats)")
    return "\n".join(("Pickup" if k == 0 else f"Bar {k}") + ": " + ", ".join(v) for k, v in sorted(bars.items()))


def _played_text(notes: list[Note]) -> str:
    if not notes:
        return "(nothing)"
    return ", ".join(f"{pitch_name(n.pitch)} at {n.onset:.2f}s ({n.offset - n.onset:.2f}s)" for n in notes)


def build_messages(piece: Piece, state: dict, notes: list[Note], text: str = "") -> list[dict]:
    tgt = studio_target(piece, state)
    user = (f"Piece: {piece.intro}, {piece.meter}. They were asked to play: {describe_state(piece, state)}, "
            f"which is {round(piece.bpm / tgt.factor)} beats per minute.\n\nThe notes, bar by bar:\n"
            f"{_target_text(piece, tgt)}\n\nWhat they played ({len(notes)} notes, times from their first note):\n"
            f"{_played_text(notes)}\n\n"
            + (f"They said: “{text.strip()}”" if text.strip() else "They didn't say anything."))
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def simple_feedback(piece: Piece, state: dict, notes: list[Note], text: str = "", use_llm: bool = True) -> dict:
    if use_llm:
        try:
            resp = llm.chat(build_messages(piece, state, notes, text), tag="studio_simple")
            msg = (llm.message_of(resp).get("content") or "").strip()
            if msg:
                return {"feedback": msg, "usage": {"cost_usd": resp.get("cost_usd", 0.0)}, "fallback": False}
            note = "empty reply"
        except Exception as e:
            note = f"{type(e).__name__}: {e}"
    else:
        note = "no LLM"
    return {"feedback": f"Played {len(notes)} notes. (The tutor couldn't be reached, so there's no feedback this "
                        "time: just play it again.)", "usage": {"cost_usd": 0.0}, "fallback": True,
            "fallback_reason": note}

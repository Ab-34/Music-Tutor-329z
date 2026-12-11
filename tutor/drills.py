"""Practice drills for a stuck learner: each one builds real notes from the passage they're stuck on.

An assignment may carry a drill: {"scope": 3, "level": "full", "drill": {"type": "spot", "at": 9.333}}.
`build` turns the assignment's normal target (that scope, at that level) into the drill's target. Every drill keeps
each note's piece time (Target.piece_times), so mistakes still map to the right bar and chunk.

    spot            the trouble note and up to 2 notes either side
    dotted          every note, slowly, pairs in long-short rhythm (3:1)
    reverse_dotted  the same in short-long rhythm (1:3)
    back_chain      the last N notes (4, then 8, then 0 = all)
    pause_before    every note, with one extra beat of rest before the trouble note
    listen_first    the same notes; the tutor gives the audio to listen to (and hum) first
"""
from __future__ import annotations

from tutor.lesson import SLOW_BPM, Piece, Target
from tutor.notes import Note, pitch_name

DRILLS = {
    "spot": "just the notes around the trouble spot",
    "dotted": "the passage slowly in dotted rhythm (long-short)",
    "reverse_dotted": "the passage slowly in reverse dotted rhythm (short-long)",
    "back_chain": "build it from the end: the last few notes, then more",
    "pause_before": "the passage with a pause before the trouble note",
    "listen_first": "listen to the passage (hum along) before playing it",
}
NEEDS_AT = {"spot", "pause_before"}
TIP_KINDS = ["note_names", "pattern", "interval", "fingering", "counting", "listening", "body"]
SPOT_RADIUS = 2


def _times(base: Target) -> list[float]:
    return list(base.piece_times) if base.piece_times else [base.to_piece_time(n.onset) for n in base.notes]


def _copy(n: Note, shift: float = 0.0) -> Note:
    return Note(n.pitch, n.onset + shift, n.offset + shift, n.velocity)


def _nearest(times: list[float], at: float) -> int:
    return min(range(len(times)), key=lambda i: abs(times[i] - at))


def validate(base: Target, drill: dict) -> None:
    kind = drill.get("type")
    if kind not in DRILLS:
        raise ValueError(f"drill type must be one of {list(DRILLS)}")
    if kind in NEEDS_AT:
        if drill.get("at") is None:
            raise ValueError(f"a {kind} drill needs the trouble spot (a mistake id from compare_to_assignment)")
        times = _times(base)
        if not times[0] - 0.5 <= float(drill["at"]) <= times[-1] + 0.5:
            raise ValueError("the drill's trouble spot is outside the passage")
    if kind == "back_chain" and int(drill.get("notes") or 0) < 0:
        raise ValueError("back_chain notes must be 4, 8, ... or 0 for all")


def _rebased(base: Target, idx: list[int], notes: list[Note] | None = None) -> Target:
    times = _times(base)
    src = notes if notes is not None else [base.notes[i] for i in idx]
    t0 = min(n.onset for n in src)
    return Target(base.chunk, base.rung, [_copy(n, -t0) for n in src], base.factor, base.piece,
                  [times[i] for i in idx])


def build(piece: Piece, base: Target, drill: dict) -> Target:
    validate(base, drill)
    kind, times, notes = drill["type"], _times(base), base.notes
    if kind == "spot":
        i = _nearest(times, float(drill["at"]))
        idx = list(range(max(0, i - SPOT_RADIUS), min(len(notes), i + SPOT_RADIUS + 1)))
        return _rebased(base, idx)
    if kind == "back_chain":
        k = int(drill.get("notes") or 0)
        idx = list(range(len(notes)))[-k:] if k else list(range(len(notes)))
        return _rebased(base, idx)
    if kind == "pause_before":
        i = _nearest(times, float(drill["at"]))
        beat = piece.sec_per_beat * base.factor
        out = [_copy(n, beat if j >= i else 0.0) for j, n in enumerate(notes)]
        return Target(base.chunk, base.rung, out, base.factor, piece, times)
    if kind in ("dotted", "reverse_dotted"):
        slow = max(1.0, (piece.bpm / SLOW_BPM) / base.factor)       # at least as slow as 60 bpm
        src = [Note(n.pitch, n.onset * slow, n.offset * slow, n.velocity) for n in notes]
        frac = 0.75 if kind == "dotted" else 0.25
        out = [_copy(n) for n in src]
        for a in range(0, len(src) - 1, 2):
            b = a + 1
            end = src[b + 1].onset if b + 1 < len(src) else src[b].offset
            span = end - src[a].onset
            out[b].onset = src[a].onset + frac * span
            out[a].offset = out[b].onset - 0.02
            out[b].offset = end - 0.02
        return Target(base.chunk, base.rung, out, base.factor * slow, piece, times)
    return Target(base.chunk, base.rung, [_copy(n) for n in notes], base.factor, piece, times)  # listen_first


def describe(piece: Piece, drill: dict, tgt: Target) -> str:
    """Learner-facing text for a drill target, e.g. 'just the 5 notes around bar 7, beat 2'."""
    kind = drill["type"]
    if kind == "spot":
        at = piece.where(float(drill["at"]))
        return f"just the {len(tgt.notes)} notes around {at[0].lower() + at[1:]} ({pitch_name(_spot_pitch(tgt, drill))})"
    if kind == "back_chain":
        return "the whole passage, built up from the end" if not drill.get("notes") else \
            f"just the last {len(tgt.notes)} notes (building it up from the end)"
    if kind == "pause_before":
        at = piece.where(float(drill["at"]))
        return f"the passage with a one-beat pause before {at[0].lower() + at[1:]}, to prepare that note"
    return DRILLS[kind]


def _spot_pitch(tgt: Target, drill: dict) -> int:
    return tgt.notes[_nearest(tgt.piece_times, float(drill["at"]))].pitch

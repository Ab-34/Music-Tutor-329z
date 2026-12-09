"""The practice state of the studio and the notes it asks the learner to play.

    state = default_state(piece)
    tgt = studio_target(piece, state)          # a tutor.lesson.Target at the state's tempo
    describe_state(piece, state)               # "Bars 3–4 (part 2 of 4) · 72 bpm · fewer notes · finger numbers"
"""
from __future__ import annotations

import copy

from tutor.lesson import Chunk, Piece, Target, chunks
from tutor.notes import Note
from tutor.tools.simplify import drop_ornaments, slow_down, thin_to_grid

MIN_SPEED, MAX_SPEED = 0.4, 1.25          # x the piece's full tempo
SIMPLIFY_TEXT = {0: "all the notes", 1: "fewer notes (quick notes thinned, no grace notes)",
                 2: "melody skeleton (one note per beat)"}
SIMPLIFY_SHORT = {0: "all notes", 1: "fewer notes", 2: "skeleton"}


def default_state(piece: Piece) -> dict:
    return {"scope": "whole", "bpm": float(round(piece.slow_bpm)), "simplify": 1, "fingers": False,
            "backing": {"guitar": False, "voice": False}, "tips": None}


def normalize(piece: Piece, state: dict | None) -> dict:
    s = copy.deepcopy(state) if state else default_state(piece)
    base = default_state(piece)
    for k, v in base.items():
        s.setdefault(k, v)
    s["backing"] = {**base["backing"], **(s.get("backing") or {})}
    s["scope"] = "whole" if s["scope"] in (None, "whole") else int(s["scope"])
    return s


def bpm_range(piece: Piece) -> tuple[float, float]:
    return round(piece.bpm * MIN_SPEED, 1), round(piece.bpm * MAX_SPEED, 1)


def scope_chunk(piece: Piece, scope) -> Chunk:
    if scope in (None, "whole"):
        return Chunk(-1, f"the whole part ({piece.span_text.replace('-', '–')})", piece.melody, 0.0)
    cs = chunks(piece)
    i = int(scope)
    if not 0 <= i < len(cs):
        raise ValueError(f"chunk must be 0..{len(cs) - 1} or 'whole'")
    return cs[i]


def simplify_notes(piece: Piece, notes: list[Note], level: int) -> list[Note]:
    if level <= 0:
        return [Note(n.pitch, n.onset, n.offset, n.velocity) for n in notes]
    if level == 1:
        return thin_to_grid(drop_ornaments(notes), grid=piece.sec_per_beat / 2)
    return thin_to_grid(drop_ornaments(notes), grid=piece.sec_per_beat)


def studio_target(piece: Piece, state: dict) -> Target:
    state = normalize(piece, state)
    c = scope_chunk(piece, state["scope"])
    notes = [Note(n.pitch, max(0.0, n.onset - c.start), n.offset - c.start, n.velocity) for n in c.notes]
    notes = simplify_notes(piece, notes, int(state["simplify"]))
    factor = piece.bpm / float(state["bpm"])
    notes = slow_down(notes, factor)
    return Target(c, 2 if state["simplify"] == 0 else 0, notes, factor, piece)


def scope_text(piece: Piece, scope) -> str:
    if scope in (None, "whole"):
        return f"Whole part ({piece.span_text.replace('-', '–')})"
    c = scope_chunk(piece, scope)
    return f"{c.label} (section {int(scope) + 1} of {len(chunks(piece))})"


def chips(piece: Piece, state: dict) -> list[str]:
    s = normalize(piece, state)
    out = [scope_text(piece, s["scope"]), f"{round(s['bpm'])} bpm (full tempo {round(piece.bpm)})",
           SIMPLIFY_SHORT[int(s["simplify"])]]
    if s["fingers"]:
        out.append("🖐 finger numbers")
    if s["backing"]["guitar"]:
        out.append("🎸 guitar")
    if s["backing"]["voice"]:
        out.append("🎤 guide voice")
    if s["tips"]:
        out.append(f"💡 {len(s['tips'])} tip{'s' * (len(s['tips']) > 1)}")
    return out


def describe_state(piece: Piece, state: dict) -> str:
    return " · ".join(chips(piece, state))


def studio_level(piece: Piece, state: dict) -> str:
    """Map a state to the tutor's levels, for the shared mastery table."""
    s = normalize(piece, state)
    if s["simplify"] == 0:
        return "full" if s["bpm"] >= piece.bpm - 0.5 else "intermediate"
    return "beginner"

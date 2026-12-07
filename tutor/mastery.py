"""What a learner has mastered, worked out from their saved history (see the mastery-memory spec).

Chunks are the 2-bar sections from tutor.lesson.chunks. Piece time is seconds at full tempo from the
start of the excerpt, the same clock the mistake log uses.
"""
from __future__ import annotations

from tutor.lesson import Piece, chunks


def chunk_of(piece: Piece, piece_time: float) -> int:
    """Index of the chunk that contains this piece time (times before the first chunk go to chunk 0)."""
    idx = 0
    for c in chunks(piece):
        if piece_time + 1e-6 >= c.start:
            idx = c.index
    return idx


def scope_chunks(piece: Piece, scope) -> list[int]:
    """The chunk indices an assignment scope covers."""
    return [c.index for c in chunks(piece)] if scope in (None, "whole") else [int(scope)]

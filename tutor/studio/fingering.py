"""Suggested right-hand fingering for a one-note line, from a five-finger hand-position heuristic.

    fingers = suggest(notes)          # one finger (1 = thumb .. 5 = little finger) per note

The hand covers 5 neighbouring white keys, thumb on the lowest. While notes stay inside that window, finger =
position in the window. When a note falls outside it, the hand moves to the window (containing that note) that
fits the most upcoming notes, preferring the smallest move. Black keys count as the white key below them.
This is a heuristic, shown to the learner as "suggested", never as the correct fingering.
"""
from __future__ import annotations

from tutor.notes import Note

WHITE_OF = {0: 0, 1: 0, 2: 1, 3: 1, 4: 2, 5: 3, 6: 3, 7: 4, 8: 4, 9: 5, 10: 5, 11: 6}
LOOKAHEAD = 8


def white_index(pitch: int) -> int:
    return (pitch // 12) * 7 + WHITE_OF[pitch % 12]


def _fits(ws: list[int], base: int) -> int:
    k = 0
    for w in ws:
        if base <= w <= base + 4:
            k += 1
        else:
            break
    return k


def suggest(notes: list[Note]) -> list[int]:
    ws = [white_index(n.pitch) for n in sorted(notes, key=lambda n: n.onset)]
    if not ws:
        return []
    out, base = [], None
    for i, w in enumerate(ws):
        if base is None or not base <= w <= base + 4:
            ahead = ws[i:i + LOOKAHEAD]
            old = base if base is not None else w
            base = max(range(w - 4, w + 1), key=lambda b: (_fits(ahead, b), -abs(b - old)))
        out.append(w - base + 1)
    return out

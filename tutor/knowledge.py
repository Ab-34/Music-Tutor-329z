"""Facts about a trouble spot, for technique tips: computed from the notes, plus curated per-bar remarks.

    spot_notes(piece, at=9.333)  ->  notes around the spot, intervals, figure shape, fast run?, grace note?, remark

Everything except the curated remark and fingering is computed from the notes, so it is right by construction.
Fingering comes back with "verified": false unless tutor/knowledge/rondo.json marks it checked.
"""
from __future__ import annotations

import json
from pathlib import Path

from tutor.lesson import Piece
from tutor.notes import pitch_name

CURATED = Path(__file__).resolve().parent / "knowledge" / "rondo.json"
INTERVALS = ["unison (same note)", "minor 2nd", "major 2nd", "minor 3rd", "major 3rd", "perfect 4th", "tritone",
             "perfect 5th", "minor 6th", "major 6th", "minor 7th", "major 7th", "octave"]
FAST = 0.2      # seconds between onsets at full tempo
GRACE = 0.1     # shorter than this is a grace note
RADIUS = 3


def interval_name(a: int, b: int) -> str:
    d = b - a
    size = abs(d)
    name = INTERVALS[size] if size <= 12 else f"octave + {INTERVALS[size - 12]}"
    return name if d == 0 else f"{name} {'up' if d > 0 else 'down'}"


def shape(pitches: list[int]) -> list[str]:
    """Named figures in a run of pitches: turns, stepwise runs, leaps."""
    out = []
    for i in range(len(pitches) - 3):
        x, y, z, w = pitches[i:i + 4]
        if w == y and 1 <= x - y <= 2 and 1 <= y - z <= 2:
            out.append(f"turn around {pitch_name(y)}: {' '.join(pitch_name(p) for p in (x, y, z, w))}")
    i = 0
    while i < len(pitches) - 1:
        j = i
        sign = 1 if pitches[i + 1] > pitches[i] else -1
        while j + 1 < len(pitches) and 1 <= (pitches[j + 1] - pitches[j]) * sign <= 2:
            j += 1
        if j - i >= 3:
            out.append(f"steps {'up' if sign > 0 else 'down'}: {' '.join(pitch_name(p) for p in pitches[i:j + 1])}")
            i = j
        else:
            i += 1
    for a, b in zip(pitches, pitches[1:]):
        if abs(b - a) >= 5:
            out.append(f"leap: {pitch_name(a)} to {pitch_name(b)} ({interval_name(a, b)})")
    return out


def curated(bar: int) -> dict:
    try:
        bars = json.loads(CURATED.read_text())["bars"]
    except (OSError, ValueError, KeyError):
        return {}
    e = bars.get(str(bar), {})
    return {"remark": e.get("remark", ""), "fingering": e.get("fingering") or None,
            "verified": bool(e.get("verified")) and bool(e.get("fingering"))}


def spot_notes(piece: Piece, at: float) -> dict:
    mel = piece.melody
    i = min(range(len(mel)), key=lambda k: abs(mel[k].onset - at))
    window = mel[max(0, i - RADIUS):i + RADIUS + 1]
    n = mel[i]
    gaps = [b.onset - a.onset for a, b in zip(mel[max(0, i - 2):i + 3], mel[max(0, i - 2) + 1:i + 3])]
    bar = piece.bar_beat(n.onset)[0]
    return {"where": piece.where(n.onset), "note": pitch_name(n.pitch),
            "neighbours": [{"note": pitch_name(m.pitch), "where": piece.where(m.onset), "is_the_spot": m is n}
                           for m in window],
            "intervals": [f"{pitch_name(a.pitch)} → {pitch_name(b.pitch)}: {interval_name(a.pitch, b.pitch)}"
                          for a, b in zip(window, window[1:])],
            "shape": shape([m.pitch for m in window]),
            "fast_run": bool(gaps and min(gaps) < FAST),
            "grace_note": bool(n.offset - n.onset < GRACE),
            "bar_notes": curated(bar) if piece.name == "Rondo alla Turca" else {}}   # remarks exist for the Rondo only

"""Chords for the backing guitar, and the backing tracks (guitar strums + guide voice) for a studio target.

    chords_for(piece)                    # [(piece_time_start, piece_time_end, "Am"), ...]
    backing_tracks(piece, state, tgt)    # {"guitar": [[pitches, onset, dur], ...], "voice": [[p, on, off], ...]}

Chords are hand-entered per bar (a bar may list two chords, which split it in half) in the key the melody is written
in, in tutor/songs.py, and transposed with the same shift as the melody. Pieces without hand-entered chords (the
Rondo) are harmonized automatically: per bar, the major or minor triad that covers the most of the melody, weighted
by duration, with a bonus on the downbeat and for keeping the previous chord.
"""
from __future__ import annotations

from tutor.lesson import Piece
from tutor.notes import Note

ROOTS = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
         "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

# song key -> one list per half: per bar (1..n), a list of 1 or 2 chord symbols, in the written key
HAND = {
    "twinkle": [[["C"], ["F", "C"], ["F", "C"], ["G", "C"]],
                [["C", "Dm"], ["C", "G"], ["C", "Dm"], ["C", "G"]]],
    "ode": [[["C"], ["G"], ["C"], ["C", "G"]],
            [["G", "C"], ["G", "C"], ["G", "C"], ["C", "G"]]],
    "minuet": [[["G"], ["G"], ["C"], ["G"], ["C"], ["G"], ["D"], ["D"]],
               [["G"], ["D"], ["G"], ["A"], ["A"], ["Em"], ["D"], ["D"]]],
    "elise": [[["Am"], ["Am"], ["E"], ["Am"]],
              [["C"], ["G"], ["Am"], ["E"]]],
}
# song key -> the chords of its key (written key) that the automatic harmonizer may choose from
AUTO_KEY = {"rondo": ["Am", "Dm", "E", "C", "G", "F"]}


def parse_chord(sym: str) -> tuple[int, bool]:
    """'F#m' -> (6, True)."""
    minor = sym.endswith("m")
    return ROOTS[sym[:-1] if minor else sym], minor


def chord_name(root: int, minor: bool) -> str:
    return NAMES[root % 12] + ("m" if minor else "")


def tones(root: int, minor: bool) -> set[int]:
    return {root % 12, (root + (3 if minor else 4)) % 12, (root + 7) % 12}


def transpose(sym: str, t: int) -> str:
    r, m = parse_chord(sym)
    return chord_name(r + t, m)


def _song_and_half(piece: Piece):
    from tutor.songs import SONGS
    for s in SONGS:
        for k, p in enumerate(s.halves):
            if p.name == piece.name:
                return s, k
    return None, None


def bar_start(piece: Piece, bar: int) -> float:
    return (piece.pickup_beats + (bar - 1) * (piece.beats_per_bar or 4)) * piece.sec_per_beat


def _auto(piece: Piece, allowed: list[str] | None = None) -> list[list[str]]:
    bars: dict[int, list[Note]] = {}
    for n in piece.melody:
        bars.setdefault(piece.bar_beat(n.onset)[0], []).append(n)
    out, prev = [], None
    for b in range(1, piece.n_bars + 1):
        ns = bars.get(b, [])
        t0 = bar_start(piece, b)

        def score(rm):
            ts = tones(*rm)
            s = sum((n.offset - n.onset) * (1.5 if abs(n.onset - t0) < 0.02 else 1.0) for n in ns if n.pitch % 12 in ts)
            return s + (0.05 if rm == prev else 0)
        cands = [parse_chord(c) for c in allowed] if allowed else [(r, m) for r in range(12) for m in (False, True)]
        best = max(cands, key=score) if ns else (prev or cands[0])
        out.append([chord_name(*best)])
        prev = best
    return out


def chords_for(piece: Piece) -> list[tuple[float, float, str]]:
    song, k = _song_and_half(piece)
    if song is not None and song.key in HAND:
        bars = [[transpose(c, song.shifts[k]) for c in cs] for cs in HAND[song.key][k]]
    elif song is not None and song.key in AUTO_KEY:
        bars = _auto(piece, [transpose(c, song.shifts[k]) for c in AUTO_KEY[song.key]])
    else:
        bars = _auto(piece)
    bar_s = (piece.beats_per_bar or 4) * piece.sec_per_beat
    out = []
    for b, cs in enumerate(bars, 1):
        t0 = bar_start(piece, b)
        step = bar_s / len(cs)
        for i, c in enumerate(cs):
            out.append((round(t0 + i * step, 4), round(t0 + (i + 1) * step, 4), c))
    return out


def voicing(sym: str) -> list[int]:
    """A guitar-like voicing: the root around E2-D#3, then fifth, octave and third above it."""
    r, m = parse_chord(sym)
    root = 40 + (r - 4) % 12
    return [root, root + 7, root + 12, root + 12 + (3 if m else 4), root + 19]


def backing_tracks(piece: Piece, state: dict, tgt) -> dict:
    """Backing on the target's clock (target time = (piece time - chunk start) * factor)."""
    from tutor.studio.state import normalize
    s = normalize(piece, state)
    out = {"guitar": None, "voice": None}
    if not tgt.notes:
        return out
    end = max(n.offset for n in tgt.notes)
    if s["backing"]["guitar"]:
        beat = piece.sec_per_beat
        strum_every = beat * (piece.beats_per_bar or 4) if piece.meter.endswith("/8") else beat
        g = []
        for a, b, c in chords_for(piece):
            t = a
            while t < b - 1e-6:
                on = (t - tgt.chunk.start) * tgt.factor
                if -1e-6 <= on < end:
                    g.append([voicing(c), round(on, 4), round(min(strum_every, b - t) * tgt.factor, 4), c])
                t += strum_every
        out["guitar"] = g
    if s["backing"]["voice"]:
        out["voice"] = [[n.pitch, round(n.onset, 4), round(n.offset, 4)] for n in tgt.notes]
    return out

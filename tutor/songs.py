"""The five songs of the human study, each split into two halves (one `Piece` per half).

    for song in SONGS: song.halves[0], song.halves[1]      # Pieces, ready for the tutor
    piece_by_name("Ode to Joy (part 2)")

Melodies are public domain. Twinkle, Ode to Joy, Minuet in G and Für Elise are entered by hand below (checked by
ear in the study's song-check step); the Rondo halves come from the existing excerpt. Each half is transposed on
its own to the keyboard's range (C4-F5), choosing the shift with the fewest black keys, and its bars are numbered
from 1. Notation: "PITCH/BEATS" (beats in the meter's beat unit), "r/BEATS" for a rest, "|" between bars.
"""
from __future__ import annotations

from dataclasses import dataclass

from tutor.lesson import Piece
from tutor.notes import Note

LOW, HIGH = 60, 77                       # C4 .. F5: the keyboard's range
BLACK = {1, 3, 6, 8, 10}
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi(name: str) -> int:
    """'F#4' -> 66."""
    step, rest = name[0], name[1:]
    acc = 1 if rest.startswith("#") else -1 if rest.startswith("b") else 0
    octave = int(rest.lstrip("#b"))
    return 12 * (octave + 1) + NAMES[step] + acc


def parse(text: str, sec_per_beat: float) -> list[Note]:
    out, t = [], 0.0
    for tok in text.replace("|", " ").split():
        name, beats = tok.split("/")
        dur = float(beats) * sec_per_beat
        if name != "r":
            out.append(Note(midi(name), round(t, 4), round(t + dur * 0.9, 4), 80))
        t += dur
    return out


def best_shift(pitches: list[int]) -> int:
    """The transposition (semitones) that fits the keyboard with the fewest black keys, then the smallest shift."""
    ok = [t for t in range(-24, 25) if LOW <= min(pitches) + t and max(pitches) + t <= HIGH]
    if not ok:
        raise ValueError(f"range {min(pitches)}-{max(pitches)} doesn't fit the keyboard")
    return min(ok, key=lambda t: (sum((p + t) % 12 in BLACK for p in pitches), abs(t)))


@dataclass
class Song:
    key: str
    title: str
    composer: str
    meter: str
    beats_per_bar: int
    bpm: float                    # full tempo in the meter's beat unit, set for a laptop keyboard
    halves: list[Piece]
    shifts: list[int]
    source: str


def _half(title, composer, meter, bpb, bpm, k, notes: list[Note], pickup: float) -> tuple[Piece, int]:
    t = best_shift([n.pitch for n in notes])
    notes = [Note(n.pitch + t, n.onset, n.offset, n.velocity) for n in notes]
    return Piece(f"{title} (part {k})", notes, 60 / bpm, pickup, bpb, slow_bpm=round(0.65 * bpm),
                 intro=f"part {k} of {title} ({composer})", meter=meter), t


def _song(key, title, composer, meter, bpb, bpm, parts: list[tuple[str, float]], source) -> Song:
    halves, shifts = [], []
    for k, (text, pickup) in enumerate(parts, 1):
        p, t = _half(title, composer, meter, bpb, bpm, k, parse(text, 60 / bpm), pickup)
        halves.append(p)
        shifts.append(t)
    return Song(key, title, composer, meter, bpb, bpm, halves, shifts, source)


def _rondo() -> Song:
    """Pickup + bars 1-4 and bars 5-8 of the existing excerpt, slowed to 70 bpm for a laptop keyboard."""
    from tutor.lesson import rondo_piece
    src, bpm = rondo_piece(), 70.0
    k = src.bpm / bpm
    cut = (src.pickup_beats + 4 * src.beats_per_bar) * src.sec_per_beat
    first = [n for n in src.melody if n.onset < cut - 1e-6]
    second = [Note(n.pitch, n.onset - cut, n.offset - cut, n.velocity) for n in src.melody if n.onset >= cut - 1e-6]
    halves, shifts = [], []
    for i, (ns, pickup) in enumerate([(first, src.pickup_beats), (second, 0.0)], 1):
        ns = [Note(n.pitch, round(n.onset * k, 4), round(n.offset * k, 4), n.velocity) for n in ns]
        p, t = _half("Rondo alla Turca", "Mozart, K. 331", "2/4", 2, bpm, i, ns, pickup)
        halves.append(p)
        shifts.append(t)
    return Song("rondo", "Rondo alla Turca", "Mozart, K. 331", "2/4", 2, bpm, halves, shifts,
                "examples/rondo (Mutopia Project score MIDI)")


SONGS: list[Song] = [
    _song("twinkle", "Twinkle Twinkle Little Star", "traditional", "4/4", 4, 100, [
        ("C4/1 C4/1 G4/1 G4/1 | A4/1 A4/1 G4/2 | F4/1 F4/1 E4/1 E4/1 | D4/1 D4/1 C4/2", 0),
        ("G4/1 G4/1 F4/1 F4/1 | E4/1 E4/1 D4/2 | G4/1 G4/1 F4/1 F4/1 | E4/1 E4/1 D4/2", 0),
    ], "traditional melody, entered by hand"),
    _song("ode", "Ode to Joy", "Beethoven, Symphony No. 9", "4/4", 4, 100, [
        ("E4/1 E4/1 F4/1 G4/1 | G4/1 F4/1 E4/1 D4/1 | C4/1 C4/1 D4/1 E4/1 | E4/1.5 D4/0.5 D4/2", 0),
        ("D4/1 D4/1 E4/1 C4/1 | D4/1 E4/0.5 F4/0.5 E4/1 C4/1 | D4/1 E4/0.5 F4/0.5 E4/1 D4/1 | C4/1 D4/1 G3/2", 0),
    ], "bars 1-4 and 9-12 of the theme, entered by hand"),
    _song("minuet", "Minuet in G", "Petzold (BWV Anh. 114)", "3/4", 3, 100, [
        ("D5/1 G4/0.5 A4/0.5 B4/0.5 C5/0.5 | D5/1 G4/1 G4/1 | E5/1 C5/0.5 D5/0.5 E5/0.5 F#5/0.5 | G5/1 G4/1 G4/1 | "
         "C5/1 D5/0.5 C5/0.5 B4/0.5 A4/0.5 | B4/1 C5/0.5 B4/0.5 A4/0.5 G4/0.5 | F#4/1 G4/0.5 A4/0.5 B4/0.5 G4/0.5 | "
         "A4/3", 0),
        ("B5/1 G5/0.5 A5/0.5 B5/0.5 G5/0.5 | A5/1 D5/0.5 E5/0.5 F#5/0.5 D5/0.5 | G5/1 E5/0.5 F#5/0.5 G5/0.5 D5/0.5 | "
         "C#5/1 B4/0.5 C#5/0.5 A4/1 | A4/0.5 B4/0.5 C#5/0.5 D5/0.5 E5/0.5 F#5/0.5 | G5/1 F#5/1 E5/1 | "
         "F#5/1 A4/1 C#5/1 | D5/3", 0),
    ], "bars 1-8 and 17-24, entered by hand"),
    _song("elise", "Für Elise", "Beethoven, WoO 59", "3/8", 3, 110, [
        ("E5/0.5 D#5/0.5 | E5/0.5 D#5/0.5 E5/0.5 B4/0.5 D5/0.5 C5/0.5 | A4/1 r/0.5 C4/0.5 E4/0.5 A4/0.5 | "
         "B4/1 r/0.5 E4/0.5 G#4/0.5 B4/0.5 | C5/3", 1),
        ("B4/0.5 C5/0.5 D5/0.5 | E5/1.5 G4/0.5 F5/0.5 E5/0.5 | D5/1.5 F4/0.5 E5/0.5 D5/0.5 | "
         "C5/1.5 E4/0.5 D5/0.5 C5/0.5 | B4/3", 1.5),
    ], "opening theme and the start of its second section, entered by hand"),
    _rondo(),
]

PIECES: dict[str, Piece] = {p.name: p for s in SONGS for p in s.halves}


def piece_by_name(name: str) -> Piece:
    return PIECES[name]


def summary() -> str:
    from tutor.lesson import chunks
    from tutor.notes import pitch_name
    lines = []
    for s in SONGS:
        for k, (p, t) in enumerate(zip(s.halves, s.shifts), 1):
            ps = [n.pitch for n in p.melody]
            lines.append(f"{p.name:<36} {s.meter:<4} {p.n_bars} bars, {len(chunks(p))} chunks, {len(ps):>2} notes, "
                         f"{pitch_name(min(ps))}-{pitch_name(max(ps))}, shift {t:+d}, {round(p.bpm)}/{round(p.slow_bpm)} bpm")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary())

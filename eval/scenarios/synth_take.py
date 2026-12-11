"""Synthetic MIDI takes that score about a given number on the real rubric, with mistakes in chosen chunks.

    path, reached = make_take(piece, {"scope": "whole", "level": "full"}, score=60, errors_in=[3], seed=0,
                              out_dir=Path("takes"))

The tutor agent then runs unchanged on the .mid (read exactly), so every tool it calls agrees with the score.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import random
from pathlib import Path

from tutor import rubric
from tutor.lesson import Piece
from tutor.mastery import chunk_of, scope_chunks
from tutor.notes import Note, save_midi
from tutor.tools.align import find_errors
from tutor.tutor_agent import assignment_target

TOLERANCE = 5
TYPES = ("wrong_pitch", "missed", "extra")


def _plan(n_notes: int, room: int, want: int) -> list[dict]:
    """Mistake-count combinations ordered by how close the rubric total gets to `want` (timing stays perfect)."""
    allowed = max(rubric.TOLERANCE * n_notes, rubric.MIN_TOLERANCE)
    cap = math.ceil(allowed)
    combos = []
    for w, m, x in itertools.product(range(cap + 1), repeat=3):
        if w + m > room:  # wrong and missed each need their own note
            continue
        fake = [{"type": t} for t, k in zip(TYPES, (w, m, x)) for _ in range(k)]
        total = rubric.score([None] * n_notes, fake).total
        combos.append((abs(total - want), w + m + x, {"wrong_pitch": w, "missed": m, "extra": x}))
    combos.sort(key=lambda c: (c[0], c[1]))
    return [c[2] for c in combos]


def _apply(notes: list[Note], idx: list[int], counts: dict, rng: random.Random, forced: list[int] = ()) -> list[Note]:
    """forced: note indices that always get a wrong pitch (one semitone down), counted in counts['wrong_pitch']."""
    perf = [Note(n.pitch, n.onset, n.offset, n.velocity) for n in notes]
    forced = list(forced)[:counts["wrong_pitch"]]
    pool = [i for i in idx if i not in forced]
    pick = rng.sample(pool, counts["wrong_pitch"] - len(forced) + counts["missed"])
    wrong, missed = pick[:counts["wrong_pitch"] - len(forced)], set(pick[counts["wrong_pitch"] - len(forced):])
    for i in forced:
        perf[i].pitch -= 1
    for i in wrong:
        perf[i].pitch += rng.choice([-2, -1, 1, 2])
    extras = []
    gaps = [i for i in idx if i + 1 < len(notes) and i not in missed and i + 1 not in missed]
    for i in rng.sample(gaps, min(counts["extra"], len(gaps))):
        a, b = notes[i], notes[i + 1]
        t = (a.onset + b.onset) / 2
        extras.append(Note(a.pitch + rng.choice([-5, 5, 7]), t, t + min(0.1, (b.onset - a.onset) / 2), 70))
    out = [n for i, n in enumerate(perf) if i not in missed] + extras
    return sorted(out, key=lambda n: (n.onset, n.pitch))


def realized_score(target: list[Note], perf: list[Note]) -> int:
    """The rubric total with every candidate mistake counted (what a fully trusting agent would score)."""
    return rubric.score(target, find_errors(target, perf), perf).total


def make_take(piece: Piece, assignment: dict, score: int, errors_in: list[int] | None, seed: int,
              out_dir: Path, wrong_at: list[float] | None = None) -> tuple[Path, int] | None:
    """A .mid take for `assignment` scoring about `score`; None if errors_in lies outside the assignment.
    wrong_at: piece times of notes that must be played wrong (one semitone low) when they're in the assignment,
    so the same mistake can recur across attempts."""
    tgt = assignment_target(piece, assignment)
    covered = scope_chunks(piece, assignment["scope"])
    where = covered if errors_in is None else [c for c in errors_in if c in covered]
    if not where:
        return None
    key = json.dumps([piece.name, assignment, score, sorted(where), seed] + ([sorted(wrong_at)] if wrong_at else []),
                     sort_keys=True, default=str)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"take_{hashlib.sha256(key.encode()).hexdigest()[:12]}.mid"

    notes = tgt.notes
    idx = [i for i, n in enumerate(notes) if chunk_of(piece, tgt.to_piece_time(n.onset)) in where]
    forced = [i for i, n in enumerate(notes) for t in (wrong_at or [])
              if abs(tgt.to_piece_time(n.onset) - t) < 0.05]
    best = (notes, 100)
    if score < 100:
        rng = random.Random(key)
        best = (notes, 10**9)
        plans = _plan(len(notes), len(idx), score)
        plans = [c for c in plans if c["wrong_pitch"] >= len(forced)] or plans
        for counts in plans[:10]:
            for _ in range(5):
                perf = _apply(notes, idx, counts, rng, forced)
                got = realized_score(notes, perf)
                if abs(got - score) < abs(best[1] - score):
                    best = (perf, got)
                if abs(got - score) <= TOLERANCE:
                    break
            if abs(best[1] - score) <= TOLERANCE:
                break
    save_midi(best[0], path)
    return path, best[1]

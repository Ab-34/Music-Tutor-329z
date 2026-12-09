"""Scoring for takes played on the Mac keyboard: pitch by sequence alignment, timing against the local tempo.

    errors, info = find_errors_keys(target_notes, played_notes, beat_s=0.6)
    info["tempo_ratio"]       # played span / target span (> 1 = slower)

`tutor.tools.align.find_errors` uses one global time map and a 40 ms tolerance, so a human whose tempo drifts gets
correct notes reported as missed + extra. Here:
1. pitches are matched by a global sequence alignment (Needleman-Wunsch), independent of timing:
   substitution = wrong_pitch, deletion = missed, insertion = extra;
2. each matched note's expected onset comes from a straight line fitted to the matched neighbours within
   +-NEIGHBOURS notes (the local tempo). It is a timing error only when it is off by more than `timing_beats` beats.
Errors have the same schema as `find_errors` (times on the target's clock).
"""
from __future__ import annotations

import numpy as np

from tutor.notes import Note

MATCH, SUB, GAP = 2, -1, -1
NEIGHBOURS = 3
TIMING_BEATS = 0.3


def _nw(a: list[int], b: list[int]) -> list[tuple[int | None, int | None]]:
    n, m = len(a), len(b)
    S = np.zeros((n + 1, m + 1))
    S[:, 0] = GAP * np.arange(n + 1)
    S[0, :] = GAP * np.arange(m + 1)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            S[i, j] = max(S[i - 1, j - 1] + (MATCH if a[i - 1] == b[j - 1] else SUB),
                          S[i - 1, j] + GAP, S[i, j - 1] + GAP)
    ops, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and S[i, j] == S[i - 1, j - 1] + (MATCH if a[i - 1] == b[j - 1] else SUB):
            ops.append((i - 1, j - 1)); i -= 1; j -= 1
        elif i > 0 and S[i, j] == S[i - 1, j] + GAP:
            ops.append((i - 1, None)); i -= 1
        else:
            ops.append((None, j - 1)); j -= 1
    return ops[::-1]


def _fit(xs, ys):
    """ys ~ a * xs + b (least squares); a fallback of a=1 when there is nothing to fit."""
    if len(xs) >= 2 and np.ptp(xs) > 1e-6:
        a, b = np.polyfit(xs, ys, 1)
        if a > 0.05:
            return float(a), float(b)
    if len(xs) >= 1:
        return 1.0, float(np.mean(np.asarray(ys) - np.asarray(xs)))
    return 1.0, 0.0


def find_errors_keys(ref: list[Note], perf: list[Note], beat_s: float,
                     timing_beats: float = TIMING_BEATS) -> tuple[list[dict], dict]:
    ref = sorted(ref, key=lambda n: (n.onset, n.pitch))
    perf = sorted(perf, key=lambda n: (n.onset, n.pitch))
    ops = _nw([n.pitch for n in ref], [n.pitch for n in perf])
    pairs = [(i, j) for i, j in ops if i is not None and j is not None]
    same = [(i, j) for i, j in pairs if ref[i].pitch == perf[j].pitch]
    ga, gb = _fit([ref[i].onset for i, _ in same], [perf[j].onset for _, j in same])   # perf = ga * ref + gb
    to_ref = lambda t: (t - gb) / ga
    errors: list[dict] = []
    for i, j in ops:
        if i is not None and j is None:
            errors.append({"type": "missed", "time": round(ref[i].onset, 3), "pitch": ref[i].pitch})
        elif i is None and j is not None:
            errors.append({"type": "extra", "time": round(max(0.0, to_ref(perf[j].onset)), 3), "pitch": perf[j].pitch})
        elif ref[i].pitch != perf[j].pitch:
            errors.append({"type": "wrong_pitch", "time": round(ref[i].onset, 3), "pitch": ref[i].pitch,
                           "played_pitch": perf[j].pitch})
    tol = timing_beats * beat_s
    for k, (i, j) in enumerate(pairs):
        nb = [pairs[q] for q in range(max(0, k - NEIGHBOURS), min(len(pairs), k + NEIGHBOURS + 1)) if q != k]
        a, b = _fit([ref[x].onset for x, _ in nb], [perf[y].onset for _, y in nb]) if len(nb) >= 2 else (ga, gb)
        dt = (perf[j].onset - (a * ref[i].onset + b)) / a
        if abs(dt) > tol:
            errors.append({"type": "timing", "time": round(ref[i].onset, 3), "pitch": ref[i].pitch,
                           "offset_ms": round(dt * 1000)})
    errors.sort(key=lambda e: e["time"])
    span = lambda ns: (ns[-1].onset - ns[0].onset) if len(ns) > 1 else 0.0
    ratio = round(span(perf) / span(ref), 2) if span(ref) and span(perf) else None
    return errors, {"tempo_ratio": ratio, "n_target": len(ref), "n_played": len(perf)}

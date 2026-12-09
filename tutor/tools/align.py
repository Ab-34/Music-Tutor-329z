"""Note-level alignment of a performance against a reference, and error candidates.

v0 algorithm (good enough for synthetic perturbations; improve for real playing):
  1. Fit a global linear time map perf_t = a * ref_t + b: start from the ratio of the
     two spans, then refit from a coarse and a fine same-pitch match, so a constant
     offset or a steadily slower/faster player is absorbed.
  2. Greedily match same-pitch notes whose warped onsets are within `match_tol`.
  3. Unmatched ref notes -> "missed"; unmatched perf notes -> "extra".
  4. A missed + extra pair close in time -> "wrong_pitch".
  5. Matched notes whose residual onset error > `timing_tol` -> "timing".
Real performances have local tempo variation; replacing step 1 with DTW
(e.g. over chroma or onset sequences) is the obvious next step.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tutor.notes import Note


@dataclass
class Alignment:
    pairs: list[tuple[int, int]]      # (ref_idx, perf_idx)
    missed: list[int]                 # ref indices
    extra: list[int]                  # perf indices
    a: float                          # time-map scale
    b: float                          # time-map offset


def _greedy_match(ref, perf, a, b, tol):
    cands = []
    for i, r in enumerate(ref):
        t = a * r.onset + b
        for j, p in enumerate(perf):
            d = abs(p.onset - t) / a  # residual on the reference clock, like timing_tol
            if p.pitch == r.pitch and d <= tol:
                cands.append((d, i, j))
    cands.sort()
    used_r, used_p, pairs = set(), set(), []
    for _, i, j in cands:
        if i not in used_r and j not in used_p:
            used_r.add(i); used_p.add(j); pairs.append((i, j))
    return pairs


def _initial_map(ref: list[Note], perf: list[Note]) -> tuple[float, float]:
    """First guess at the time map from the overall spans, so a uniformly slower or
    faster player doesn't drift out of the coarse matching window."""
    if len(ref) < 2 or len(perf) < 2:
        return 1.0, 0.0
    r0, r1 = min(n.onset for n in ref), max(n.onset for n in ref)
    p0, p1 = min(n.onset for n in perf), max(n.onset for n in perf)
    a = (p1 - p0) / (r1 - r0) if r1 > r0 else 1.0
    if not 0.5 < a < 2.0:
        return 1.0, 0.0
    return a, p0 - a * r0


def _fit(ref, perf, pairs, fallback):
    if len(pairs) < 4:
        return fallback
    x = np.array([ref[i].onset for i, _ in pairs])
    y = np.array([perf[j].onset for _, j in pairs])
    a, b = np.polyfit(x, y, 1)
    if not 0.5 < a < 2.0:  # implausible fit; keep the fallback scale
        a = fallback[0]
        b = float(np.median(y - a * x))
    return float(a), float(b)


def _robust_fit(ref, perf, pairs, fallback):
    """Least-squares fit, then refit without pairs whose residual is > 3x the median residual (wrong same-pitch
    matches in repetitive passages would otherwise skew the map)."""
    a, b = _fit(ref, perf, pairs, fallback)
    if len(pairs) < 6:
        return a, b
    res = np.array([abs(perf[j].onset - (a * ref[i].onset + b)) for i, j in pairs])
    keep = [p for p, r in zip(pairs, res) if r <= max(3 * float(np.median(res)), 0.02)]
    return _fit(ref, perf, keep, (a, b)) if len(keep) >= 4 else (a, b)


def _refine(ref, perf, a, b, match_tol):
    for tol in (match_tol * 2, match_tol, match_tol / 2):  # coarse match -> fit, then refine
        a, b = _robust_fit(ref, perf, _greedy_match(ref, perf, a, b, tol), (a, b))
    pairs = _greedy_match(ref, perf, a, b, match_tol)
    resid = float(np.median([abs(perf[j].onset - (a * ref[i].onset + b)) for i, j in pairs])) if pairs else 9.0
    return a, b, pairs, resid


def _align_v0(ref: list[Note], perf: list[Note], match_tol: float = 0.3) -> Alignment:
    """The original single-start alignment (before 2026-12-09). Kept so the MIDI eval runs started with it stay
    comparable: select with TUTOR_ALIGN=v0."""
    a, b = _initial_map(ref, perf)
    for tol in (match_tol * 2, match_tol):  # coarse match -> fit, then refine
        a, b = _fit(ref, perf, _greedy_match(ref, perf, a, b, tol), (a, b))
    pairs = _greedy_match(ref, perf, a, b, match_tol)
    mr = {i for i, _ in pairs}
    mp = {j for _, j in pairs}
    return Alignment(sorted(pairs), [i for i in range(len(ref)) if i not in mr],
                     [j for j in range(len(perf)) if j not in mp], float(a), float(b))


def align(ref: list[Note], perf: list[Note], match_tol: float = 0.3) -> Alignment:
    """Best of several starting maps (overall spans, identity, first onsets): a stray note at the start or end of a
    transcription stretches the span-based guess, so the others guard against it. Ties keep the span-based one."""
    import os
    if os.environ.get("TUTOR_ALIGN", "v1") == "v0":
        return _align_v0(ref, perf, match_tol)
    starts = [_initial_map(ref, perf), (1.0, 0.0)]
    if ref and perf:
        starts.append((1.0, min(n.onset for n in perf) - min(n.onset for n in ref)))
    ro, po = sorted(n.onset for n in ref), sorted(n.onset for n in perf)
    if len(ro) >= 6 and len(po) >= 6:      # speed from the middle of the take, so stray notes at the ends don't count
        for lo, hi in ((0.1, 0.9), (0.2, 0.8)):
            r0, r1 = np.quantile(ro, [lo, hi])
            p0, p1 = np.quantile(po, [lo, hi])
            if r1 > r0 and 0.5 < (p1 - p0) / (r1 - r0) < 2.0:
                a = float((p1 - p0) / (r1 - r0))
                starts.append((a, float(np.median(po) - a * np.median(ro))))
        a = (po[-3] - po[2]) / (ro[-3] - ro[2]) if ro[-3] > ro[2] else 1.0
        if 0.5 < a < 2.0:
            starts.append((float(a), float(po[2] - a * ro[2])))
    if len(ro) >= 6 and len(po) >= 6:      # grid over playing speed; keep the 3 that already match the most notes
        grid = []
        for a in np.arange(0.6, 1.81, 0.02):
            for b in (po[0] - a * ro[0], float(np.median(po) - a * np.median(ro))):
                grid.append((len(_greedy_match(ref, perf, float(a), float(b), match_tol / 2)), float(a), float(b)))
        starts += [(a, b) for _, a, b in sorted(grid, reverse=True)[:3]]
    best = None
    for a0, b0 in starts:
        a, b, pairs, resid = _refine(ref, perf, a0, b0, match_tol)
        key = (len(pairs), -round(resid, 3))
        if best is None or key > best[0]:
            best = (key, a, b, pairs)
    _, a, b, pairs = best
    mr = {i for i, _ in pairs}
    mp = {j for _, j in pairs}
    return Alignment(
        pairs=sorted(pairs),
        missed=[i for i in range(len(ref)) if i not in mr],
        extra=[j for j in range(len(perf)) if j not in mp],
        a=float(a), b=float(b),
    )


def find_errors(
    ref: list[Note],
    perf: list[Note],
    match_tol: float = 0.3,
    timing_tol: float = 0.04,
    pair_tol: float = 0.08,
) -> list[dict]:
    """Return error candidates in a common schema (times are on the REFERENCE clock)."""
    al = align(ref, perf, match_tol)
    to_ref = lambda t: (t - al.b) / al.a
    errors: list[dict] = []

    extra = list(al.extra)
    for i in al.missed:
        r = ref[i]
        # A missed note with an extra note at about the same time = wrong pitch.
        best = None
        for j in extra:
            dt = abs(to_ref(perf[j].onset) - r.onset)
            if dt <= pair_tol and (best is None or dt < best[0]):
                best = (dt, j)
        if best:
            extra.remove(best[1])
            errors.append({"type": "wrong_pitch", "time": round(r.onset, 3), "pitch": r.pitch,
                           "played_pitch": perf[best[1]].pitch})
        else:
            errors.append({"type": "missed", "time": round(r.onset, 3), "pitch": r.pitch})
    for j in extra:
        p = perf[j]
        errors.append({"type": "extra", "time": round(to_ref(p.onset), 3), "pitch": p.pitch})
    for i, j in al.pairs:
        dt = to_ref(perf[j].onset) - ref[i].onset
        if abs(dt) > timing_tol:
            errors.append({"type": "timing", "time": round(ref[i].onset, 3), "pitch": ref[i].pitch,
                           "offset_ms": round(dt * 1000)})
    errors.sort(key=lambda e: e["time"])
    return errors

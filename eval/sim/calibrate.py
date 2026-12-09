"""Calibrate the learner's PARAMS once, before any LLM system runs (spec C1), then freeze them.

    python -m eval.sim.calibrate              # checks for the current PARAMS
    python -m eval.sim.calibrate --search     # small grid search; prints the best settings

Checks (intermediate learner unless noted, mean over seeds 0-2):
  chunk_gain    one correctly-flagged attempt at a 2-bar chunk at full tempo raises that chunk's score by ~30
  whole_gain    one correctly-flagged attempt at the whole piece raises the whole-piece score by only 3-8
  plateau       repeating the whole piece at full tempo with no feedback ends at 60-70 after 32 attempts
  oracle        the oracle reaches a true score >= 85 within the cap, at every level
  start         starting true scores: nearly_there ~80, intermediate ~40, struggling ~15
"""
from __future__ import annotations

import argparse
import itertools
import json
import statistics

from tutor.lesson import chunks, rondo_piece

from eval.sim import learner as LM
from eval.sim.learner import Feedback, FeedbackLearner
from eval.sim.run import run_lesson

TARGETS = {"chunk_gain": (22, 38), "whole_gain": (3, 8), "plateau": (60, 70), "oracle_min": (85, 101),
           "start_nearly_there": (72, 86), "start_intermediate": (32, 48), "start_struggling": (8, 22)}
SEEDS = (0, 1, 2)


def _one_attempt_gain(params: dict, a_of, level="intermediate") -> float:
    piece, gains = rondo_piece(), []
    for seed in SEEDS:
        for a in a_of(piece):
            L = FeedbackLearner(level, seed, piece, params=dict(params))
            before = L.true_score(assignment=a)
            _, errs = L.play(a)
            L.update(a, errs, Feedback([e["time"] for e in errs]))
            gains.append(L.true_score(assignment=a) - before)
    return statistics.mean(gains)


def checks(params: dict) -> dict:
    out = {
        "chunk_gain": _one_attempt_gain(params, lambda p: [{"scope": c.index, "level": "full"} for c in chunks(p)]),
        "whole_gain": _one_attempt_gain(params, lambda p: [{"scope": "whole", "level": "full"}]),
        "plateau": statistics.mean(run_lesson("repeat_whole", "intermediate", s, params=dict(params),
                                              write=False)["summary"]["final_true"] for s in SEEDS),
    }
    oracle = {lv: statistics.mean(run_lesson("oracle", lv, s, params=dict(params), write=False)["summary"]["final_true"]
                                  for s in SEEDS) for lv in LM.LEVELS}
    out["oracle_min"] = min(oracle.values())
    out["oracle"] = oracle
    for lv in LM.LEVELS:
        out[f"start_{lv}"] = statistics.mean(FeedbackLearner(lv, s, params=dict(params)).true_score() for s in SEEDS)
    out["pass"] = {k: lo <= out[k] < hi for k, (lo, hi) in TARGETS.items()}
    return out


def miss(c: dict) -> float:
    """How far outside its target range each check is, summed (0 = all pass)."""
    tot = 0.0
    for k, (lo, hi) in TARGETS.items():
        v, w = c[k], (hi - lo)
        tot += max(0, lo - v) / w + max(0, v - hi) / w
    return tot


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", action="store_true")
    args = ap.parse_args()
    if not args.search:
        c = checks(LM.PARAMS)
        print(json.dumps({"params": LM.PARAMS, "levels": LM.LEVELS, "checks": c}, indent=1, default=float))
        return
    grid = {"BUDGET": [12, 16, 20, 24], "CAPACITY_SCALE": [0.8, 1.0], "NO_FEEDBACK_REACH": [0.4, 0.6]}
    combos = [dict(LM.PARAMS, **dict(zip(grid, vals))) for vals in itertools.product(*grid.values())]
    from multiprocessing import Pool
    with Pool(min(8, len(combos))) as pool:
        results = pool.map(checks, combos)
    best = []
    for p, c in zip(combos, results):
        vals = {k: p[k] for k in grid}
        best.append((miss(c), vals, {k: round(v, 1) for k, v in c.items() if isinstance(v, float)}))
        print(f"{miss(c):.2f} {vals} {best[-1][2]}", flush=True)
    best.sort(key=lambda x: x[0])
    print("best:", best[:3])


if __name__ == "__main__":
    main()

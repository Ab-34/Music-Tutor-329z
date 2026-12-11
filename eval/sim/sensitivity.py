"""Sensitivity of the system ranking to the learner's frozen PARAMS (spec C5).

    python -m eval.sim.sensitivity          # -> runs/sim/report/7_sensitivity.png, sensitivity.json, sensitivity.md

Each PARAM is set to x0.5 and x1.5, one at a time. rules and oracle are re-run in full (free). LLM systems'
recorded actions are replayed in order against the changed learner without new LLM calls. That is an
approximation (their takes, and so possibly their later decisions, would differ) and is labelled as such.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path

from eval.sim import analyze as A
from eval.sim.learner import PARAMS
from eval.sim.run import LEVELS, OUT, run_lesson

RERUN = {"rules", "oracle"}
FACTORS = (0.5, 1.5)


def variants() -> list[tuple[str, dict]]:
    out = [("base", dict(PARAMS))]
    for k, v in PARAMS.items():
        for f in FACTORS:
            p = dict(PARAMS)
            p[k] = min(v * f, 1.0) if k in ("NO_FEEDBACK_REACH", "TEMPO_TRANSFER", "SLOW_EASE") else v * f
            out.append((f"{k} x{f}", p))
    return out


def sweep(data: dict) -> dict:
    """{variant: {level: {system: mean final true score}}}"""
    res = {}
    for name, params in variants():
        for (s, lv, seed), v in data.items():
            if name == "base":
                final = v["summary"]["final_true"]
            elif s in RERUN:
                final = run_lesson(s, lv, seed, params=params, write=False)["summary"]["final_true"]
            else:
                final = run_lesson(s, lv, seed, params=params, write=False, replay=v["rows"])["summary"]["final_true"]
            res.setdefault(name, {}).setdefault(lv, {}).setdefault(s, []).append(final)
        print(name, flush=True)
    return {n: {lv: {s: round(statistics.mean(x), 2) for s, x in d.items()} for lv, d in lvs.items()}
            for n, lvs in res.items()}


def ranking(scores: dict[str, float]) -> list[str]:
    return [s for s, _ in sorted(scores.items(), key=lambda kv: -kv[1])]


def plot(res: dict, out: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    names = list(res)
    fig, axes = plt.subplots(1, len(LEVELS), figsize=(13, 0.28 * len(names) + 1.8), sharey=True)
    for ax, lv in zip(axes, LEVELS):
        for y, n in enumerate(names):
            for s, v in (res[n].get(lv) or {}).items():
                ax.plot(v, y, "o", color=A.COLOR[s], markersize=6, markeredgecolor="white", markeredgewidth=1.5,
                        label=A.LABEL[s] if y == 0 else None)
        ax.set_yticks(range(len(names)), names, fontsize=7)
        ax.invert_yaxis()
        ax.set_title(lv.replace("_", " "), color=A.TEXT, fontsize=10, loc="left")
        A._style(ax, "final true score (mean over seeds)")
        ax.grid(axis="x", color=A.GRID, linewidth=0.8)
        ax.grid(axis="y", visible=False)
    seen = {}
    for ax in axes:
        for h, l in zip(*ax.get_legend_handles_labels()):
            seen.setdefault(l, h)
    fig.legend(list(seen.values()), list(seen), loc="lower center", ncol=len(seen), frameon=False, fontsize=8)
    fig.suptitle("Sensitivity: each learner parameter at x0.5 / x1.5 (LLM systems: recorded actions replayed, "
                 "approximate)", color=A.TEXT, fontsize=10, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.06, 1, 0.96))
    p = out / "7_sensitivity.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def main() -> None:
    data = A.load()
    out = OUT / "report"
    out.mkdir(parents=True, exist_ok=True)
    res = sweep(data)
    (out / "sensitivity.json").write_text(json.dumps(res, indent=1))
    lines = ["# Sensitivity of the ranking", "",
             "Final true score, mean over seeds. LLM systems are replayed from their recorded actions (approximate).",
             ""]
    for lv in LEVELS:
        base = ranking(res["base"].get(lv, {}))
        if not base:
            continue
        lines += [f"## {lv.replace('_', ' ')}", "", f"Base ranking: {' > '.join(A.LABEL[s] for s in base)}", "",
                  "| variant | ranking | same top system | agent (full) rank |", "|---|---|---|---|"]
        for n, d in res.items():
            r = ranking(d.get(lv, {}))
            lines.append(f"| {n} | {' > '.join(A.LABEL[s] for s in r)} | {'yes' if r[:1] == base[:1] else 'NO'} | "
                         f"{r.index('agent_mall') + 1 if 'agent_mall' in r else '–'} |")
        lines.append("")
    (out / "sensitivity.md").write_text("\n".join(lines))
    print("wrote", plot(res, out), out / "sensitivity.md")


if __name__ == "__main__":
    main()

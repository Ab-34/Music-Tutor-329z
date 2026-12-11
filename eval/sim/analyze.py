"""Metrics, CIs, the fixed success criterion, and plots for the simulated lessons (spec C4).

    python -m eval.sim.analyze                      # reads runs/sim/<system>/*.jsonl -> runs/sim/report/

Everything is per learner level: mean +- 95% CI over seeds (t-distribution), plus seed-paired differences between
the agent (agent_mall) and each baseline. "Agent beats X at level L" iff final quality AND area under the curve are
higher with the seed-paired difference > 0 in every seed (fixed before any runs; see the spec).
"""
from __future__ import annotations

import csv
import json
import math
import statistics
from pathlib import Path

from eval.sim.run import LEVELS, OUT, PER_SESSION, SESSIONS

CAP = SESSIONS * PER_SESSION
MASTERY = 85
BEAT = 2 / 3                 # seconds of piece time per beat (90 bpm)
T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}
SYSTEMS = ["agent_v2", "agent_mall", "agent_m5", "agent_m0", "single_llm", "llm_plan", "workflow", "rules", "oracle"]
BASELINES = ["single_llm", "llm_plan", "workflow", "rules"]
LABEL = {"agent_v2": "Agent v2", "agent_mall": "Agent (full memory)", "agent_m5": "Agent (last 5)", "agent_m0": "Agent (no memory)",
         "single_llm": "Single LLM", "llm_plan": "LLM plan (open loop)", "workflow": "LLM workflow", "rules": "Rules", "oracle": "Oracle"}
# fixed entity -> colour (dataviz reference palette, categorical slots in order; oracle is a neutral reference)
COLOR = {"agent_mall": "#257de0", "rules": "#f47230", "single_llm": "#00b894", "workflow": "#f2a600",
         "agent_m5": "#ee7fac", "agent_m0": "#008a17", "agent_v2": "#6a4ce2", "llm_plan": "#ec4647",
         "oracle": "#8a8a8a"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


# ---- loading ------------------------------------------------------------------

def load(root: Path = OUT) -> dict[tuple[str, str, int], dict]:
    """(system, level, seed) -> {"rows": [...], "summary": {...}} for finished lessons."""
    out = {}
    for sysdir in sorted(p for p in root.iterdir() if p.is_dir() and p.name in SYSTEMS):
        for f in sorted(sysdir.glob("*_s*.jsonl")):
            lines = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
            if not lines or "summary" not in lines[-1]:
                continue
            level, seed = f.stem.rsplit("_s", 1)
            out[(sysdir.name, level, int(seed))] = {"rows": lines[:-1], "summary": lines[-1]["summary"]}
    return out


# ---- per-lesson metrics ---------------------------------------------------------

def curve(rows: list[dict], cap: int = CAP) -> list[float]:
    """True score after attempts 0..cap (index 0 = before the first attempt), last value carried forward."""
    if not rows:
        return []
    c = [rows[0]["true_before"]] + [r["true_after"] for r in rows]
    return (c + [c[-1]] * (cap + 1 - len(c)))[:cap + 1]


def at_time(rows: list[dict], seconds: float) -> float:
    v = rows[0]["true_before"]
    for r in rows:
        if r["practice_s"] > seconds:
            break
        v = r["true_after"]
    return v


def diagnosis(rows: list[dict]) -> tuple[int, int, int]:
    """(true positives, flagged, true mistakes) with flags matched to true mistakes within 1 beat, one-to-one."""
    tp = fl = tr = 0
    for r in rows:
        truth = [e["time"] for e in r["true_errors"]]
        flags = r["action"]["flagged"]
        fl, tr = fl + len(flags), tr + len(truth)
        used = set()
        for f in flags:
            c = [i for i, t in enumerate(truth) if i not in used and abs(t - f) <= BEAT + 1e-6]
            if c:
                used.add(min(c, key=lambda i: abs(truth[i] - f)))
        tp += len(used)
    return tp, fl, tr


def recovery(rows: list[dict]) -> list[int]:
    """For each session break: attempts into the new session until the true score is back to its pre-break value
    (PER_SESSION + 1 = never recovered in that session)."""
    out = []
    for i, r in enumerate(rows):
        if r["new_session"] and r["session"] > 0 and i > 0:
            pre = rows[i - 1]["true_after"]
            k = next((j + 1 for j, x in enumerate(rows[i:i + PER_SESSION]) if x["session"] == r["session"]
                      and x["true_after"] >= pre - 0.5), PER_SESSION + 1)
            out.append(k)
    return out


def lesson_metrics(rows: list[dict], summary: dict, fixed_time: float | None = None) -> dict:
    c = curve(rows)
    steps = next((i for i, v in enumerate(c) if i > 0 and v >= MASTERY), None)
    t_m = next((r["practice_s"] for r in rows if r["true_after"] >= MASTERY), None)
    tp, fl, tr = diagnosis(rows)
    rec = recovery(rows)
    gained = (c[-1] - c[0]) if c else 0
    return {
        "final": c[-1] if c else None,
        "at16": c[16] if len(c) > 16 else None,
        "at_time": at_time(rows, fixed_time) if fixed_time and rows else None,
        "steps_to_mastery": steps, "time_to_mastery_min": None if t_m is None else round(t_m / 60, 2),
        "auc": statistics.mean(c[1:]) if len(c) > 1 else None,
        "premature": sum(1 for r in rows if r["action"]["declared_done"] and r["true_after"] < MASTERY),
        "precision": tp / fl if fl else None, "recall": tp / tr if tr else None,
        "wrong_corrections": fl - tp,                          # notes the learner was told were wrong but weren't
        "wrong_per_attempt": (fl - tp) / len(rows) if rows else None,
        "wasted": sum(1 for r in rows if r["true_after"] <= r["true_before"] + 0.5),
        "recovery": statistics.mean(rec) if rec else None,
        "attempts": len(rows), "fallbacks": summary.get("fallbacks", 0),
        "cost": summary.get("cost_usd", 0.0),
        "cost_per_point": (summary.get("cost_usd", 0.0) / gained) if gained > 0 else None,
    }


# ---- aggregation ------------------------------------------------------------------

def mean_ci(xs: list[float | None]) -> dict:
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"mean": None, "ci": None, "n": 0}
    m = statistics.mean(xs)
    ci = T95.get(len(xs) - 1, 1.96) * statistics.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else None
    return {"mean": round(m, 2), "ci": None if ci is None else round(ci, 2), "n": len(xs)}


def fixed_times(data: dict) -> dict[str, float]:
    """Per level: the median total practice time of the rules lessons (the fixed time budget)."""
    out = {}
    for lv in LEVELS:
        ts = [v["rows"][-1]["practice_s"] for (s, l, _), v in data.items() if s == "rules" and l == lv and v["rows"]]
        if ts:
            out[lv] = statistics.median(ts)
    return out


def table(data: dict) -> dict:
    ft = fixed_times(data)
    per = {k: lesson_metrics(v["rows"], v["summary"], ft.get(k[1])) for k, v in data.items()}
    out = {}
    for lv in LEVELS:
        for s in SYSTEMS:
            keys = sorted(k for k in per if k[0] == s and k[1] == lv)
            if not keys:
                continue
            ms = [per[k] for k in keys]
            row = {m: mean_ci([x[m] for x in ms]) for m in ms[0] if m not in ("attempts",)}
            row["mastered"] = f"{sum(x['steps_to_mastery'] is not None for x in ms)}/{len(ms)}"
            row["seeds"] = [k[2] for k in keys]
            out.setdefault(lv, {})[s] = row
    return {"by_level": out, "per_lesson": {f"{k[0]}|{k[1]}|{k[2]}": v for k, v in per.items()},
            "fixed_time_s": ft}


def verdicts(per_lesson: dict, agent: str = "agent_mall", seeds=range(10)) -> dict:
    """Seed-paired comparison of `agent` vs each baseline, per level, with the fixed success criterion."""
    out = {}
    for lv in LEVELS:
        for b in BASELINES + ["agent_mall", "agent_m5", "agent_m0", "oracle"]:
            if b == agent:
                continue
            pairs = []
            for seed in seeds:
                a, x = per_lesson.get(f"{agent}|{lv}|{seed}"), per_lesson.get(f"{b}|{lv}|{seed}")
                if a and x:
                    pairs.append((a["final"] - x["final"], a["auc"] - x["auc"]))
            if not pairs:
                continue
            df, da = [p[0] for p in pairs], [p[1] for p in pairs]
            win = all(d > 0 for d in df) and all(d > 0 for d in da)
            lose = all(d < 0 for d in df) and all(d < 0 for d in da)
            out.setdefault(lv, {})[b] = {"final_diff": mean_ci(df), "auc_diff": mean_ci(da), "n_seeds": len(pairs),
                                         "verdict": "agent wins" if win else "agent loses" if lose else "mixed/tie"}
    return out


# ---- plots ----------------------------------------------------------------------------

def _style(ax, xlabel: str, ylabel: str | None = None):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel(xlabel, color=TEXT2, fontsize=9)
    if ylabel:
        ax.set_ylabel(ylabel, color=TEXT2, fontsize=9)


def _curves(data, s, lv, x="attempt"):
    keys = sorted(k for k in data if k[0] == s and k[1] == lv)
    if x == "attempt":
        cs = [curve(data[k]["rows"]) for k in keys]
        return list(range(CAP + 1)), cs
    grid = [i * 15 for i in range(0, 61)]            # every 15 s up to 15 min
    cs = [[at_time(data[k]["rows"], g) if g else data[k]["rows"][0]["true_before"] for g in grid] for k in keys]
    return [g / 60 for g in grid], cs


def plot_learning(data: dict, out: Path, systems: list[str], name: str, x: str = "attempt", title: str = "") -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(LEVELS), figsize=(12, 3.8), sharey=True)
    for ax, lv in zip(axes, LEVELS):
        ends = []
        for s in systems:
            xs, cs = _curves(data, s, lv, x)
            if not cs:
                continue
            m = [statistics.mean(c[i] for c in cs) for i in range(len(xs))]
            sd = [statistics.stdev(c[i] for c in cs) if len(cs) > 1 else 0 for i in range(len(xs))]
            h = [T95.get(len(cs) - 1, 1.96) * v / math.sqrt(len(cs)) for v in sd]
            dashed = s == "oracle"
            ax.plot(xs, m, color=COLOR[s], linewidth=2, linestyle="--" if dashed else "-", label=LABEL[s])
            ax.fill_between(xs, [a - b for a, b in zip(m, h)], [a + b for a, b in zip(m, h)], color=COLOR[s],
                            alpha=0.12, linewidth=0)
            ends.append((m[-1], s))
        if x == "attempt":
            for b in range(1, SESSIONS):
                ax.axvline(b * PER_SESSION + 0.5, color=TEXT2, linewidth=0.8, linestyle=":")
        ax.axhline(MASTERY, color=GRID, linewidth=1)
        ax.set_title(lv.replace("_", " "), color=TEXT, fontsize=10, loc="left")
        ax.set_ylim(0, 102)
        _style(ax, "attempt" if x == "attempt" else "simulated practice (minutes)",
               "true whole-piece score" if lv == LEVELS[0] else None)
    seen = {}
    for ax in axes:
        for h, l in zip(*ax.get_legend_handles_labels()):
            seen.setdefault(l, h)
    if seen:
        fig.legend(list(seen.values()), list(seen), loc="lower center", ncol=len(seen), frameon=False, fontsize=8,
                   labelcolor=TEXT)
    if title:
        fig.suptitle(title, color=TEXT, fontsize=11, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.08, 1, 0.95 if title else 1))
    p = out / f"{name}.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def plot_dots(tab: dict, out: Path, metric: str, name: str, xlabel: str, systems: list[str]) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, len(LEVELS), figsize=(12, 3.2), sharey=True)
    for ax, lv in zip(axes, LEVELS):
        rows = [(s, tab["by_level"].get(lv, {}).get(s)) for s in systems]
        rows = [(s, r) for s, r in rows if r and r[metric]["mean"] is not None]
        for y, (s, r) in enumerate(rows):
            m, ci = r[metric]["mean"], r[metric]["ci"] or 0
            ax.errorbar(m, y, xerr=ci, fmt="o", color=COLOR[s], markersize=7, elinewidth=2, capsize=0)
            ax.annotate(f"{m:.1f}" + (f"  ({r['mastered']} mastered)" if metric.endswith("mastery") else ""),
                        (m, y), xytext=(6, 5), textcoords="offset points", fontsize=7, color=TEXT2)
        ax.set_yticks(range(len(rows)), [LABEL[s] for s, _ in rows])
        ax.set_title(lv.replace("_", " "), color=TEXT, fontsize=10, loc="left")
        _style(ax, xlabel)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
    p = out / f"{name}.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def plot_gap_closed(tab: dict, out: Path) -> Path | None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    systems = ["agent_mall", "agent_m5", "agent_m0", "single_llm", "workflow"]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    w = 0.15
    any_ = False
    for j, s in enumerate(systems):
        xs, ys = [], []
        for i, lv in enumerate(LEVELS):
            b = tab["by_level"].get(lv, {})
            if s in b and "rules" in b and "oracle" in b:
                r, o, v = b["rules"]["auc"]["mean"], b["oracle"]["auc"]["mean"], b[s]["auc"]["mean"]
                if o is not None and r is not None and v is not None and abs(o - r) > 1e-6:
                    xs.append(i + (j - 2) * w)
                    ys.append(100 * (v - r) / (o - r))
        if xs:
            any_ = True
            ax.bar(xs, ys, width=w - 0.02, color=COLOR[s], label=LABEL[s])
    if not any_:
        plt.close(fig)
        return None
    ax.axhline(0, color=TEXT2, linewidth=0.8)
    ax.axhline(100, color=COLOR["oracle"], linewidth=0.8, linestyle="--")
    ax.set_xticks(range(len(LEVELS)), [lv.replace("_", " ") for lv in LEVELS])
    _style(ax, "", "% of rules→oracle gap closed (AUC)")
    ax.legend(frameon=False, fontsize=8, ncol=3, labelcolor=TEXT)
    fig.tight_layout()
    p = out / "4_gap_closed.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def plot_decision_mix(data: dict, out: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from eval.sim.actions import SHARED
    act_color = dict(zip(SHARED, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2",
                                  "#ec4647", "#8a8a8a"]))
    systems = [s for s in SYSTEMS if any(k[0] == s for k in data)]
    fig, ax = plt.subplots(figsize=(9, 0.5 * len(systems) + 1.6))
    for y, s in enumerate(systems):
        acts = [r["shared_action"] for k, v in data.items() if k[0] == s for r in v["rows"]]
        left = 0.0
        for a in SHARED:
            f = acts.count(a) / len(acts) if acts else 0
            if f:
                ax.barh(y, f, left=left, color=act_color[a], edgecolor="white", linewidth=2,
                        label=a if y == 0 or a not in ax.get_legend_handles_labels()[1] else None)
                if f > 0.07:
                    ax.text(left + f / 2, y, f"{f:.0%}", ha="center", va="center", fontsize=7, color="white")
                left += f
    ax.set_yticks(range(len(systems)), [LABEL[s] for s in systems])
    ax.set_xlim(0, 1)
    _style(ax, "share of decisions (all levels)")
    h, l = ax.get_legend_handles_labels()
    uniq = dict(zip(l, h))
    ax.legend(uniq.values(), [k.replace("_", " ") for k in uniq], frameon=False, fontsize=7, ncol=5,
              loc="upper center", bbox_to_anchor=(0.5, -0.25), labelcolor=TEXT)
    fig.tight_layout()
    p = out / "6_decision_mix.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def write_csv(tab: dict, out: Path) -> Path:
    p = out / "metrics.csv"
    metrics = ["final", "at16", "at_time", "auc", "steps_to_mastery", "time_to_mastery_min", "premature",
               "precision", "recall", "wrong_corrections", "wrong_per_attempt", "wasted", "recovery", "fallbacks", "cost", "cost_per_point"]
    with p.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["level", "system", "mastered"] + [f"{m}_{x}" for m in metrics for x in ("mean", "ci")])
        for lv, d in tab["by_level"].items():
            for s, r in d.items():
                w.writerow([lv, s, r["mastered"]] + [r[m][x] for m in metrics for x in ("mean", "ci")])
    return p


def write_md(tab: dict, ver: dict, out: Path) -> Path:
    def f(c, d=1):
        if c["mean"] is None:
            return "–"
        return f"{c['mean']:.{d}f}" + (f" ± {c['ci']:.{d}f}" if c["ci"] is not None else "")
    lines = ["# Simulated lessons: results", "",
             f"Mean ± 95% CI over seeds. Mastery = true whole-piece score ≥ {MASTERY}. Cap {CAP} attempts "
             f"({SESSIONS} sessions × {PER_SESSION}). Fixed time budget = median rules practice time per level.", ""]
    for lv, d in tab["by_level"].items():
        lines += [f"## {lv.replace('_', ' ')}", "",
                  "| system | final | AUC | @16 | @time | steps to mastery | mastered | min to mastery | precision | "
                  "recall | wrong corrections | premature | recovery | $ |", "|" + "---|" * 14]
        for s, r in d.items():
            lines.append(f"| {LABEL[s]} | {f(r['final'])} | {f(r['auc'])} | {f(r['at16'])} | {f(r['at_time'])} | "
                         f"{f(r['steps_to_mastery'])} | {r['mastered']} | {f(r['time_to_mastery_min'])} | "
                         f"{f(r['precision'], 2)} | {f(r['recall'], 2)} | {f(r['wrong_corrections'])} | "
                         f"{f(r['premature'])} | {f(r['recovery'])} | "
                         f"{f(r['cost'], 2)} |")
        lines.append("")
        if lv in ver:
            lines += ["| agent (full memory) vs | Δ final | Δ AUC | seeds | verdict |", "|---|---|---|---|---|"]
            for b, v in ver[lv].items():
                lines.append(f"| {LABEL[b]} | {f(v['final_diff'])} | {f(v['auc_diff'])} | {v['n_seeds']} | "
                             f"{v['verdict']} |")
            lines.append("")
    p = out / "report.md"
    p.write_text("\n".join(lines))
    return p


# ---- scorecard (B): every metric, agent vs each baseline, win / tie / loss -------------------------------------------

HIGHER_BETTER = {"final": True, "auc": True, "at16": True, "at_time": True, "precision": True,
                 "steps_to_mastery": False, "time_to_mastery_min": False, "premature": False, "wasted": False,
                 "wrong_corrections": False,
                 "recovery": False}


def scorecard(tab: dict, agent: str = "agent_mall") -> dict:
    """{level: {metric: {baseline: "win"|"tie"|"loss" (+ "k/n")}}}, seed-paired like the success criterion: win if the
    agent is better on every paired seed, loss if worse on every one. Mastery not reached counts as the cap."""
    per, out = tab["per_lesson"], {}
    caps = {"steps_to_mastery": CAP + 1, "time_to_mastery_min": 10 ** 6}
    for lv in LEVELS:
        for m, hb in HIGHER_BETTER.items():
            for b in BASELINES + (["agent_mall"] if agent != "agent_mall" else []):
                diffs = []
                for seed in range(100):
                    x, y = per.get(f"{agent}|{lv}|{seed}"), per.get(f"{b}|{lv}|{seed}")
                    if not x or not y or m not in x or m not in y:
                        continue
                    va, vb = (caps.get(m) if v[m] is None else v[m] for v in (x, y))
                    if va is None or vb is None:
                        continue
                    diffs.append((va - vb) if hb else (vb - va))          # > 0 means the agent is better
                if not diffs:
                    continue
                k = sum(d > 0 for d in diffs)
                v = "win" if k == len(diffs) else "loss" if all(d < 0 for d in diffs) else "tie"
                out.setdefault(lv, {}).setdefault(m, {})[b] = f"{v} ({k}/{len(diffs)})"
    return out


def write_scorecard(cards: dict[str, dict], out: Path) -> Path:
    lines = ["# Scorecard: agent vs baselines", "",
             "Seed-paired: win = agent better on every paired seed, loss = worse on every one; (k/n) = seeds where "
             "the agent is better. Mastery not reached counts as the cap.", ""]
    for name, card in cards.items():
        lines += [f"## {name}", ""]
        for lv, ms in card.items():
            bases = sorted({b for v in ms.values() for b in v}, key=lambda b: SYSTEMS.index(b))
            lines += [f"### {lv.replace('_', ' ')}", "", "| metric | " + " | ".join(LABEL[b] for b in bases) + " |",
                      "|---" * (len(bases) + 1) + "|"]
            for m, v in ms.items():
                lines.append(f"| {m} | " + " | ".join(v.get(b, "–") for b in bases) + " |")
            lines.append("")
    p = out / "scorecard.md"
    p.write_text("\n".join(lines))
    return p


def main() -> None:
    import argparse
    from eval.sim.run import ROOTS
    ap = argparse.ArgumentParser()
    ap.add_argument("--condition", choices=list(ROOTS), default="midi")
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--seeds", type=int, default=3)
    args = ap.parse_args()
    seeds = set(range(args.seed_start, args.seed_start + args.seeds))
    data = {k: v for k, v in load(ROOTS[args.condition]).items() if k[2] in seeds}
    out = OUT / "report" / f"{args.condition}_seeds{min(seeds)}-{max(seeds)}"
    out.mkdir(parents=True, exist_ok=True)
    tab = table(data)
    ver = verdicts(tab["per_lesson"], seeds=seeds)
    ver2 = verdicts(tab["per_lesson"], agent="agent_v2", seeds=seeds)
    cards = {"Agent (full memory)": scorecard(tab), "Agent v2": scorecard(tab, "agent_v2")}
    (out / "summary.json").write_text(json.dumps({"table": tab, "verdicts": ver, "verdicts_v2": ver2,
                                                  "scorecard": cards}, indent=1))
    write_scorecard({k: v for k, v in cards.items() if v}, out)
    present = [s for s in SYSTEMS if any(k[0] == s for k in data)]
    main_sys = [s for s in ["agent_v2", "agent_mall", "single_llm", "llm_plan", "workflow", "rules", "oracle"]
                if s in present]
    mem_sys = [s for s in ["agent_mall", "agent_m5", "agent_m0", "rules"] if s in present]
    made = [plot_learning(data, out, main_sys, "1_learning_curves_steps"),
            plot_learning(data, out, main_sys, "2_learning_curves_time", x="time"),
            plot_dots(tab, out, "steps_to_mastery", "3a_steps_to_mastery", "attempts to mastery (if reached)",
                      present),
            plot_dots(tab, out, "time_to_mastery_min", "3b_time_to_mastery", "minutes to mastery (if reached)",
                      present),
            plot_gap_closed(tab, out),
            plot_learning(data, out, mem_sys, "5a_memory_ablation_curves"),
            plot_dots(tab, out, "recovery", "5b_recovery_after_break", "attempts to recover after a session break",
                      mem_sys),
            plot_decision_mix(data, out),
            write_csv(tab, out), write_md(tab, ver, out)]
    for p in made:
        if p:
            print("wrote", p)


if __name__ == "__main__":
    main()

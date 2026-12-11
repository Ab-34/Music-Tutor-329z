"""Results of the human study (spec C5): per tutor, paired over the 5 songs.

    python -m eval.human.analyze --study chinmay       # -> runs/human_study/<name>/report/{report.md, *.png, sessions.csv}

One participant, so this is a case study: paired differences over 5 songs with their range and a sign count, no
p-values.
"""
from __future__ import annotations

import argparse
import csv
import statistics
from collections import defaultdict
from pathlib import Path

from eval.human.study import ROOT, Study

COLOR = {"agent": "#257de0", "single_llm": "#00b894"}          # dataviz reference palette, slots 1 and 3
LABEL = {"agent": "Agent tutor", "single_llm": "Single LLM"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"


def sessions_table(study: Study) -> list[dict]:
    ev = study.events()
    m = study.state["mapping"]
    out = []
    for s in study.state["sessions"]:
        sid = s["id"]
        takes = [e for e in ev if e["kind"] == "take" and e["session"] == sid]
        by = {e["take_kind"]: e for e in takes if e["take_kind"] in ("first", "final", "retention")}
        replies = [e for e in ev if e["kind"] == "reply" and e["session"] == sid]
        ratings = [e["rating"] for e in ev if e["kind"] == "rating" and e["session"] == sid]
        q = next((e for e in ev if e["kind"] == "session_done" and e["session"] == sid), {})
        system = m[s["tutor"]]
        guess = {"the agent": "agent", "the single LLM": "single_llm"}.get(q.get("guess"))
        first, final, ret = (by.get(k, {}).get("score") for k in ("first", "final", "retention"))
        out.append({"session": sid, "song": s["song"], "title": s["title"], "half": s["half"], "tutor": s["tutor"],
                    "system": system, "first": first, "final": final, "retention": ret,
                    "improvement": None if first is None or final is None else final - first,
                    "retention_loss": None if final is None or ret is None else final - ret,
                    "practice_takes": sum(e["take_kind"] == "practice" for e in takes),
                    "practice_min": round(max((e["practice_s"] for e in takes), default=0) / 60, 2),
                    "turns": len(replies), "mean_rating": round(statistics.mean(ratings), 2) if ratings else None,
                    "overall": q.get("overall"), "guess": q.get("guess"),
                    "guess_right": None if guess is None else guess == system,
                    "cost_usd": round(sum(e.get("cost_usd") or 0 for e in replies), 4),
                    "mean_reply_s": round(statistics.mean(e["seconds"] for e in replies), 1) if replies else None,
                    "failed_turns": sum(1 for e in replies if e.get("error"))})
    return out


def paired(rows: list[dict], metric: str) -> dict:
    """Agent minus single LLM per song, where both halves have the metric."""
    by = defaultdict(dict)
    for r in rows:
        if r[metric] is not None:
            by[r["song"]][r["system"]] = r[metric]
    d = [v["agent"] - v["single_llm"] for v in by.values() if "agent" in v and "single_llm" in v]
    if not d:
        return {"n": 0}
    return {"n": len(d), "mean_diff": round(statistics.mean(d), 2), "min": min(d), "max": max(d),
            "agent_better": sum(x > 0 for x in d), "ties": sum(x == 0 for x in d), "diffs": d}


def per_system(rows: list[dict], metric: str) -> dict:
    out = {}
    for s in COLOR:
        xs = [r[metric] for r in rows if r["system"] == s and r[metric] is not None]
        out[s] = round(statistics.mean(xs), 2) if xs else None
    return out


def _style(ax, xlabel="", ylabel=""):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT2, labelsize=8, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel(xlabel, color=TEXT2, fontsize=9)
    ax.set_ylabel(ylabel, color=TEXT2, fontsize=9)


def plot_slopes(rows: list[dict], out: Path) -> Path:
    """Per song: first -> final -> retention for each tutor (small multiples, one panel per song)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    songs = list(dict.fromkeys(r["song"] for r in rows))
    fig, axes = plt.subplots(1, len(songs), figsize=(2.6 * len(songs), 3.2), sharey=True)
    axes = axes if len(songs) > 1 else [axes]
    for ax, song in zip(axes, songs):
        for r in [x for x in rows if x["song"] == song]:
            pts = [(i, v) for i, v in enumerate([r["first"], r["final"], r["retention"]]) if v is not None]
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], "-o", color=COLOR[r["system"]], linewidth=2,
                        markersize=6, markeredgecolor="white", markeredgewidth=1.5,
                        label=f"{LABEL[r['system']]} (part {r['half']})")
        ax.set_xticks([0, 1, 2], ["first", "final", "retention"])
        ax.set_ylim(0, 105)
        ax.set_title(next(r["title"] for r in rows if r["song"] == song), color=TEXT, fontsize=9, loc="left")
        _style(ax, "", "take score" if ax is axes[0] else "")
        ax.legend(frameon=False, fontsize=6.5, loc="lower right", labelcolor=TEXT)
    fig.tight_layout()
    p = out / "1_first_final_retention.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def plot_timeline(study: Study, rows: list[dict], out: Path) -> Path:
    """Every take's score against practice time, one panel per session (whole-part takes filled, chunks hollow)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ev = [e for e in study.events() if e["kind"] == "take" and e["take_kind"] != "retention"]
    fig, axes = plt.subplots(2, 5, figsize=(14, 5), sharey=True)
    for ax, r in zip(axes.flat, rows):
        ts = [e for e in ev if e["session"] == r["session"]]
        for e in ts:
            whole = e["assignment"].get("scope") == "whole" and e["assignment"].get("level") == "full"
            ax.plot(e["practice_s"] / 60, e["score"], "o", markersize=6,
                    color=COLOR[r["system"]] if whole else "white", markeredgecolor=COLOR[r["system"]],
                    markeredgewidth=1.5)
        ax.set_title(f"{r['title'][:18]} p{r['half']} · {LABEL[r['system']]}", color=TEXT, fontsize=8, loc="left")
        ax.set_ylim(0, 105)
        _style(ax, "practice (min)")
    fig.tight_layout()
    p = out / "2_takes_over_practice.png"
    fig.savefig(p, dpi=160, facecolor="white")
    plt.close(fig)
    return p


def report(study: Study) -> Path:
    out = study.dir / "report"
    out.mkdir(exist_ok=True)
    rows = sessions_table(study)
    with (out / "sessions.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    metrics = ["first", "final", "improvement", "retention", "retention_loss", "mean_rating", "overall",
               "practice_takes", "turns", "cost_usd", "mean_reply_s"]
    lines = [f"# Human study: {study.state['name']}", "",
             "One participant, 5 songs; for each song one part was tutored by the agent and the other by the single "
             "LLM (blind). Paired difference = agent − single LLM per song.", "",
             "| metric | agent (mean) | single LLM (mean) | paired diff (mean, range) | songs where agent is higher |",
             "|---|---|---|---|---|"]
    for m in metrics:
        ps, pd = per_system(rows, m), paired(rows, m)
        rng = f"{pd['mean_diff']} ({pd['min']} to {pd['max']})" if pd["n"] else "–"
        lines.append(f"| {m} | {ps['agent']} | {ps['single_llm']} | {rng} | "
                     f"{str(pd['agent_better']) + '/' + str(pd['n']) if pd['n'] else '–'} |")
    g = [r["guess_right"] for r in rows if r["guess_right"] is not None]
    lines += ["", f"Blind check: guessed the tutor right in {sum(g)}/{len(g)} sessions "
                  f"({sum(1 for r in rows if r['guess'] == 'no idea')} 'no idea').", "",
              "## Sessions", "", "| session | song | part | tutor | first | final | retention | turns | rating |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['session']} | {r['title']} | {r['half']} | {LABEL[r['system']]} | {r['first']} | "
                     f"{r['final']} | {r['retention']} | {r['turns']} | {r['mean_rating']} |")
    ins = study.dir / "insights.md"
    if ins.exists():
        lines += ["", "## Participant's insights", "", ins.read_text()]
    plot_slopes(rows, out)
    plot_timeline(study, rows, out)
    p = out / "report.md"
    p.write_text("\n".join(lines) + "\n")
    return p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--study", required=True)
    args = ap.parse_args()
    print("wrote", report(Study.load(args.study, root=ROOT)))


if __name__ == "__main__":
    main()

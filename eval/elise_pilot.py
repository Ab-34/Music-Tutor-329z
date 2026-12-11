"""Analysis of the Für Elise pilot (agent vs. single LLM, one learner, 2026-12-09). Free: reads the archived logs.

    python -m eval.elise_pilot                     # prints the numbers used in the report
    python -m eval.elise_pilot --fig out.pdf       # also draws the pilot figure

Data: experiments/2026-12-09_elise_pilot/{agent,single_llm}.json (copied from memory_store/me*.studio.json) and
agent_tool_calls.jsonl (the agent's tool calls, rebuilt from the cached LLM responses; tool results are not cached).
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "experiments" / "2026-12-09_elise_pilot"
NOTE_CHANGING = {"chunk", "speed_up", "slow_down", "simplify", "restart"}


def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2
        i = j + 1
    return r


def spearman(x, y) -> float:
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx) ** 0.5
    vy = sum((b - my) ** 2 for b in ry) ** 0.5
    return cov / (vx * vy) if vx and vy else float("nan")


def minutes(takes) -> float:
    t = [datetime.fromisoformat(k["t"]) for k in takes]
    return (t[-1] - t[0]).total_seconds() / 60


def analyse() -> dict:
    ag = json.loads((EXP / "agent.json").read_text())
    sl = json.loads((EXP / "single_llm.json").read_text())
    calls = [json.loads(l) for l in (EXP / "agent_tool_calls.jsonl").read_text().splitlines()]
    out = {}
    for name, d in (("agent", ag), ("single_llm", sl)):
        tk = d["takes"]
        words = [len((k.get("feedback") or "").split()) for k in tk]
        whole = [k["score"] for k in tk if k["state"]["scope"] == "whole"]
        out[name] = {"takes": len(tk), "minutes_first_to_last_take": round(minutes(tk), 1),
                     "scores": [k["score"] for k in tk], "ratings": [k["rating"] for k in tk],
                     "whole_part_scores": whole,
                     "words_per_reply_mean": round(sum(words) / len(words), 1),
                     "spearman_score_vs_rating": round(spearman([k["score"] for k in tk], [k["rating"] for k in tk]), 2),
                     "states_changed": sum(1 for a, b in zip(tk, tk[1:]) if a["state"] != b["state"])}
    turns = ag["turns"]
    prop = [t["proposal"]["action"] for t in turns]
    pred = [t["predicted_pick"] for t in turns]
    chose = [t["choice"]["action"] for t in turns]
    out["agent"]["proposals"] = dict(Counter(prop))
    out["agent"]["overrides"] = sum(bool(t["override"]) for t in turns)
    out["agent"]["fallbacks"] = sum(bool(t["proposal"].get("fallback")) for t in turns)
    out["agent"]["prediction_correct"] = sum(p == c for p, c in zip(pred, chose))
    out["agent"]["predicted"] = dict(Counter(pred))
    # proposals as the LLM made them (tool calls), including any that did not reach a recorded turn
    proposals, previews = [], []
    for c in calls:
        for tc in c["tool_calls"]:
            if tc["name"] == "propose_action":
                proposals.append(tc["arguments"]["action"])
            if tc["name"] == "preview_action":
                previews.append(tc["arguments"]["action"])
    out["agent"]["llm_calls"] = len(calls)
    out["agent"]["propose_calls"] = len(proposals)
    out["agent"]["note_changing_proposals"] = sum(a in NOTE_CHANGING for a in proposals)
    out["agent"]["previewed"] = len(previews)
    out["agent"]["spot_notes_calls"] = sum(tc["name"] == "get_spot_notes" for c in calls for tc in c["tool_calls"])
    return out


def draw(path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.size": 8, "font.family": "serif", "axes.spines.top": False,
                         "axes.spines.right": False})
    ag = json.loads((EXP / "agent.json").read_text())
    sl = json.loads((EXP / "single_llm.json").read_text())
    fig, (a1, a2, a3) = plt.subplots(1, 3, figsize=(6.9, 2.35), gridspec_kw={"width_ratios": [2.4, 1.3, 1.0]})
    for d, c, lab in ((sl, "#999999", "single LLM"), (ag, "#2e86c1", "agent")):
        tk = d["takes"]
        x = range(1, len(tk) + 1)
        a1.plot(x, [k["score"] for k in tk], "-o", color=c, ms=3, lw=1, label=lab)
        a2.plot(x, [k["rating"] for k in tk], "-o", color=c, ms=3, lw=1, label=lab)
    short = {"chunk": "chk", "fingers": "fng", "backing": "bk", "tips": "tip", "slow_down": "slow",
             "speed_up": "fast", "simplify": "simp", "restart": "rst"}
    for i, t in enumerate(ag["turns"]):
        a1.annotate(short[t["proposal"]["action"]], (i + 1, ag["takes"][i]["score"]), textcoords="offset points",
                    xytext=(0, 5 if i % 2 else -9), ha="center", fontsize=5.5, color="#1b4f72")
    from matplotlib.ticker import MaxNLocator
    for a in (a1, a2):
        a.xaxis.set_major_locator(MaxNLocator(integer=True))
    a1.set_ylim(30, 108)
    a1.set_xlabel("take")
    a1.set_ylabel("rubric score (current exercise)")
    a1.set_title("(a) score, with the agent's next action", fontsize=8)
    a1.legend(fontsize=6.5, frameon=False, loc="lower right")
    a2.set_ylim(0, 10.5)
    a2.set_xlabel("take")
    a2.set_ylabel("felt improvement (1-10)")
    a2.set_title("(b) self-rating", fontsize=8)
    w = [[len((k.get("feedback") or "").split()) for k in d["takes"]] for d in (sl, ag)]
    a3.boxplot(w, widths=0.5, tick_labels=["single\nLLM", "agent"], medianprops={"color": "#2e86c1"})
    a3.set_ylabel("words per reply")
    a3.set_title("(c) reply length", fontsize=8)
    fig.tight_layout()
    fig.savefig(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fig", type=Path, default=None)
    args = ap.parse_args()
    print(json.dumps(analyse(), indent=1))
    if args.fig:
        draw(args.fig)
        print(f"figure written to {args.fig}")


if __name__ == "__main__":
    main()

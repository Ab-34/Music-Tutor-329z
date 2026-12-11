"""Q5: how often each system's decision matches the human labeler (spec C8).

    python -m eval.sim.agreement            # -> runs/sim/report/q5_agreement.{md,json}, q5_confusion.png

Exact match with the labeler's own action (per system and per situation), acceptable rate, Cohen's kappa, the
labeler's self-consistency on the repeated items, and how often the LLM judge's pairwise choice agrees with the
labeler's on the same pairs. One labeler: the report says so.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict

from eval.sim import analyze as A
from eval.sim import label_items as LI
from eval.sim.actions import SHARED
from eval.sim.scenarios import DIR

SYSTEMS = ["agent_mall", "agent_m5", "agent_m0", "single_llm", "workflow", "rules", "oracle"]


def kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two raters over the same items."""
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / (n * n)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def compute(scen: dict, resp: dict, labels: list[dict], judge_rows: list[dict] | None = None) -> dict:
    first = {l["scenario"]: l for l in labels if l["kind"] == "scenario" and not l.get("repeat_of")}
    repeats = [l for l in labels if l["kind"] == "scenario" and l.get("repeat_of")]
    out = {"n_scenarios": len(first), "systems": {}, "by_situation": defaultdict(dict)}
    for s in SYSTEMS:
        own, sysa, ok = [], [], []
        per_sit = defaultdict(list)
        for sid, l in first.items():
            r = resp.get(sid, {}).get(s)
            if not r:
                continue
            own.append(l["own_action"])
            sysa.append(r["shared_action"])
            acc = next((a["ok"] for a in l["acceptable"] if s in a["systems"]), None)
            if acc is not None:
                ok.append(acc)
            per_sit[scen[sid]["situation"]].append(l["own_action"] == r["shared_action"])
        if not own:
            continue
        out["systems"][s] = {"n": len(own), "exact_match": round(sum(x == y for x, y in zip(own, sysa)) / len(own), 3),
                             "acceptable": round(sum(ok) / len(ok), 3) if ok else None, "kappa": kappa(own, sysa)}
        for sit, v in per_sit.items():
            out["by_situation"][sit][s] = round(sum(v) / len(v), 2)
    out["self_consistency"] = {"n": len(repeats), "agree": sum(
        1 for l in repeats if first.get(l["scenario"], {}).get("own_action") == l["own_action"])}
    # confusion: agent vs human
    conf = defaultdict(Counter)
    for sid, l in first.items():
        r = resp.get(sid, {}).get("agent_mall")
        if r:
            conf[l["own_action"]][r["shared_action"]] += 1
    out["confusion_agent"] = {h: dict(c) for h, c in conf.items()}
    # judge vs human on the pairs
    if judge_rows:
        verdict = {}
        by = defaultdict(dict)
        for r in judge_rows:
            if r["kind"] == "pair" and "better" in r["out"]:
                side = "A" if r["order"] == "AB" else "B"
                by[(r["scenario"], r["baseline"])][r["order"]] = ("agent" if r["out"]["better"] == side else
                                                                  "tie" if r["out"]["better"] == "tie" else "baseline")
        for k, d in by.items():
            if len(d) == 2:
                verdict[k] = d["AB"] if d["AB"] == d["BA"] else "tie"
        agree = n = 0
        for l in labels:
            if l["kind"] != "pair":
                continue
            base = l["B"] if l["A"] == "agent_mall" else l["A"]
            human = "tie" if l["better"] == "tie" else ("agent" if l[l["better"]] == "agent_mall" else "baseline")
            if (l["scenario"], base) in verdict:
                n += 1
                agree += verdict[(l["scenario"], base)] == human
        out["judge_vs_human"] = {"n": n, "agree": agree}
    out["by_situation"] = dict(out["by_situation"])
    return out


def plot_confusion(conf: dict, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    acts = [a for a in SHARED if a in conf or any(a in c for c in conf.values())]
    m = [[conf.get(h, {}).get(s, 0) for s in acts] for h in acts]
    seq = ["#ffffff", "#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]    # sequential blue, light -> dark
    top = max((v for row in m for v in row), default=1) or 1
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    for i, row in enumerate(m):
        for j, v in enumerate(row):
            c = seq[min(len(seq) - 1, round(v / top * (len(seq) - 1)))]
            ax.add_patch(plt.Rectangle((j, i), 0.96, 0.96, color=c))
            if v:
                ax.text(j + 0.48, i + 0.5, str(v), ha="center", va="center", fontsize=8,
                        color="white" if v / top > 0.5 else A.TEXT)
    ax.set_xlim(0, len(acts))
    ax.set_ylim(len(acts), 0)
    ax.set_xticks([k + 0.48 for k in range(len(acts))], [a.replace("_", " ") for a in acts], rotation=40, ha="right",
                  fontsize=7)
    ax.set_yticks([k + 0.48 for k in range(len(acts))], [a.replace("_", " ") for a in acts], fontsize=7)
    ax.set_xlabel("agent (full memory) chose", color=A.TEXT2, fontsize=9)
    ax.set_ylabel("human chose", color=A.TEXT2, fontsize=9)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0, colors=A.TEXT2)
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


def main() -> None:
    scen = {s["id"]: s for s in json.loads((DIR / "scenarios.json").read_text())}
    resp = defaultdict(dict)
    for line in (DIR / "responses.jsonl").read_text().splitlines():
        r = json.loads(line)
        resp[r["scenario"]][r["system"]] = r
    labels = LI.load_labels()
    jp = DIR / "judge.jsonl"
    judge_rows = [json.loads(x) for x in jp.read_text().splitlines()] if jp.exists() else None
    res = compute(scen, resp, labels, judge_rows)
    out = A.OUT / "report"
    out.mkdir(parents=True, exist_ok=True)
    (out / "q5_agreement.json").write_text(json.dumps(res, indent=1))
    plot_confusion(res["confusion_agent"], out / "q5_confusion.png")
    sc = res["self_consistency"]
    lines = ["# Q5: agreement with a human teacher's choice", "",
             f"One labeler, {res['n_scenarios']} scenarios. Self-consistency on repeated items: "
             f"{sc['agree']}/{sc['n']}.", "",
             "| system | exact match | acceptable | Cohen's κ | n |", "|---|---|---|---|---|"]
    for s, d in res["systems"].items():
        acc = "–" if d["acceptable"] is None else f"{d['acceptable']:.2f}"
        lines.append(f"| {A.LABEL[s]} | {d['exact_match']:.2f} | {acc} | {d['kappa']} | {d['n']} |")
    sits = sorted(res["by_situation"])
    lines += ["", "## Exact match by situation", "", "| situation | " + " | ".join(A.LABEL[s] for s in res["systems"])
              + " |", "|---" * (len(res["systems"]) + 1) + "|"]
    for sit in sits:
        lines.append(f"| {sit.replace('_', ' ')} | " + " | ".join(
            f"{res['by_situation'][sit].get(s, '–')}" for s in res["systems"]) + " |")
    if "judge_vs_human" in res:
        j = res["judge_vs_human"]
        lines += ["", f"LLM judge agrees with the labeler on {j['agree']}/{j['n']} feedback pairs."]
    (out / "q5_agreement.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

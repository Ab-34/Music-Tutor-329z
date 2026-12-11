"""Q4 teaching quality on the fixed scenarios (spec C7): automatic metrics + an LLM judge from another family.

    python -m eval.sim.judge auto                 # free
    python -m eval.sim.judge llm --dry-run        # cost estimate
    python -m eval.sim.judge llm                  # paid (~$3): absolute 1-5 scores + blind pairwise, both orders
    python -m eval.sim.judge report               # -> runs/sim/report/q4_*.{md,png}

The judge sees the scenario (assignment, the learner's true mistakes, a short history) and the system's feedback with
its next assignment, never the system's name. Pairwise: agent (full memory) vs each baseline, asked in both orders; a
preference counts only when it survives the swap, otherwise it's a tie.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
from collections import defaultdict

from tutor import llm
from tutor.lesson import rondo_piece
from tutor.tutor_agent import describe_assignment

from eval.sim import analyze as A
from eval.sim.scenarios import DIR

JUDGE_MODEL = os.environ.get("TUTOR_JUDGE_MODEL", "openai/gpt-5.5")
JUDGED = ["agent_mall", "agent_m5", "agent_m0", "single_llm", "workflow", "rules"]   # the oracle writes no text
PAIR_BASELINES = ["single_llm", "workflow", "rules"]
DIMS = ["specificity", "actionability", "big_picture", "tone"]
OUT = DIR / "judge.jsonl"

JUDGE_SYSTEM = """You are an experienced piano teacher grading another tutor's feedback to a self-taught learner of
the opening of Mozart's Rondo alla Turca (right hand). You are told what the learner was asked to play, the mistakes
they actually made (ground truth), and a short history. Grade the tutor's response (feedback + what it assigns next).
Score each 1-5:
  specificity   names the bar, beat and notes of the real mistakes (5) ... vague or wrong spots (1)
  actionability says exactly what to practise next and why, and the next step suits the situation (5) ... none (1)
  big_picture   relates the fix to the shape of the passage/piece or the learner's progress, not only one note (5)
  tone          warm, encouraging and honest, without scolding slow playing (5) ... cold or discouraging (1)
Reply with JSON only: {"specificity": n, "actionability": n, "big_picture": n, "tone": n, "reason": "one line"}"""

PAIR_SYSTEM = """You are an experienced piano teacher. Two tutors responded to the same take by a self-taught learner
of the opening of Mozart's Rondo alla Turca (right hand). You are told what the learner was asked to play, the
mistakes they actually made (ground truth) and a short history. Which response teaches better: right diagnosis,
clear and useful next step, good explanation, encouraging? Reply with JSON only:
{"better": "A" | "B" | "tie", "reason": "one line"}"""


def _load():
    scen = {s["id"]: s for s in json.loads((DIR / "scenarios.json").read_text())}
    resp = defaultdict(dict)
    for line in (DIR / "responses.jsonl").read_text().splitlines():
        r = json.loads(line)
        resp[r["scenario"]][r["system"]] = r
    return scen, resp


def context(sc: dict) -> str:
    piece = rondo_piece()
    errs = "; ".join(f"{piece.where(e['time'])}: {e['type'].replace('_', ' ')}" for e in sc["true_errors"]) or "none"
    hist = sc["history"][-4:]
    h = "; ".join(f"{describe_assignment(piece, x['assignment']).split(',')[0]} -> {x['score']}" for x in hist)
    return (f"Assignment: {describe_assignment(piece, sc['assignment'])}.\n"
            + ("This take starts a new practice session after a break of a few days.\n" if sc["new_session"]
               and sc["session"] else "")
            + f"Mistakes they actually made: {errs}.\nRecent attempts: {h or 'none (first attempt)'}.")


def response_text(r: dict) -> str:
    a = r["action"]
    nxt = describe_assignment(rondo_piece(), a["next_assignment"])
    return f"Feedback: {a['feedback'] or '(none)'}\nNext assignment: {'piece learned' if a['declared_done'] else nxt}"


# ---- automatic ------------------------------------------------------------------

def auto() -> dict:
    scen, resp = _load()
    out = defaultdict(lambda: defaultdict(list))
    for sid, by in resp.items():
        sc = scen[sid]
        last_tip = next((h.get("tip_kind") for h in reversed(sc["history"])), None)
        for s, r in by.items():
            a = r["action"]
            tp, fl, tr = A.diagnosis([{"true_errors": sc["true_errors"], "action": a}])
            if fl:
                out[s]["precision"].append(tp / fl)
            if tr:
                out[s]["recall"].append(tp / tr)
            if sc["true_score"] < 50 and sc["assignment"]["scope"] == "whole":
                out[s]["simplifies_when_far_off"].append(
                    r["shared_action"] in ("smaller_passage", "easier_level", "slow_down", "drill"))
            if sc["situation"] == "stuck":
                out[s]["new_approach_when_stuck"].append(
                    r["shared_action"] == "drill" or (a["tip_kind"] != (last_tip or "note_names")))
                out[s]["same_again_when_stuck"].append(r["shared_action"] == "repeat"
                                                       and a["tip_kind"] == (last_tip or "note_names"))
            out[s]["premature_done"].append(a["declared_done"] and sc["true_score"] < A.MASTERY)
    res = {s: {k: round(statistics.mean(map(float, v)), 3) for k, v in d.items()} for s, d in out.items()}
    return res


# ---- LLM judge -------------------------------------------------------------------------

def _ask(system: str, user: str, tag: str) -> tuple[dict, float]:
    resp = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": user}], model=JUDGE_MODEL,
                    tag=tag, max_tokens=2000, response_format={"type": "json_object"})
    from eval.sim.policies import _json_of
    return _json_of(llm.text_of(resp)), resp["cost_usd"]


def jobs() -> list[dict]:
    scen, resp = _load()
    js = []
    for sid, by in sorted(resp.items()):
        for s in JUDGED:
            if s in by:
                js.append({"kind": "abs", "scenario": sid, "system": s})
        if "agent_mall" in by:
            for b in PAIR_BASELINES:
                if b in by:
                    for order in ("AB", "BA"):
                        js.append({"kind": "pair", "scenario": sid, "agent": "agent_mall", "baseline": b,
                                   "order": order})
    return js


def run_llm(dry_run: bool = False) -> None:
    scen, resp = _load()
    done = set()
    if OUT.exists():
        done = {json.dumps({k: v for k, v in json.loads(x).items() if k in ("kind", "scenario", "system", "baseline",
                                                                              "order")}, sort_keys=True)
                for x in OUT.read_text().splitlines()}
    todo = [j for j in jobs() if json.dumps({k: v for k, v in j.items() if k != "agent"}, sort_keys=True) not in done]
    print(f"{len(todo)} judge calls with {JUDGE_MODEL}, about ${0.015 * len(todo):.2f}; "
          f"spent so far ${llm.total_spend():.2f}")
    if dry_run:
        return
    for j in todo:
        sc = scen[j["scenario"]]
        try:
            if j["kind"] == "abs":
                out, cost = _ask(JUDGE_SYSTEM, context(sc) + "\n\nTutor response:\n"
                                 + response_text(resp[j["scenario"]][j["system"]]), "sim_judge")
            else:
                a, b = resp[j["scenario"]][j["agent"]], resp[j["scenario"]][j["baseline"]]
                first, second = (a, b) if j["order"] == "AB" else (b, a)
                out, cost = _ask(PAIR_SYSTEM, context(sc) + "\n\nResponse A:\n" + response_text(first)
                                 + "\n\nResponse B:\n" + response_text(second), "sim_judge")
        except llm.BudgetExceeded:
            raise
        except Exception as e:
            out, cost = {"error": str(e)}, 0.0
        with OUT.open("a") as f:
            f.write(json.dumps({**j, "out": out, "cost_usd": cost}) + "\n")
        print(j["scenario"], j["kind"], j.get("system") or f"{j['baseline']} {j['order']}", out.get("better", ""),
              flush=True)


def pairwise(rows: list[dict]) -> dict:
    """{baseline: {win, tie, loss, n}} for the agent, counting a preference only if it survives the order swap."""
    by = defaultdict(dict)
    for r in rows:
        if r["kind"] == "pair" and "better" in r["out"]:
            pick = r["out"]["better"]
            agent_side = "A" if r["order"] == "AB" else "B"
            by[(r["scenario"], r["baseline"])][r["order"]] = ("agent" if pick == agent_side else
                                                              "tie" if pick == "tie" else "baseline")
    out = defaultdict(lambda: {"win": 0, "tie": 0, "loss": 0, "n": 0})
    for (sid, b), d in by.items():
        if len(d) < 2:
            continue
        v = d["AB"] if d["AB"] == d["BA"] else "tie"
        out[b]["n"] += 1
        out[b]["win" if v == "agent" else "loss" if v == "baseline" else "tie"] += 1
    return dict(out)


def absolute(rows: list[dict]) -> dict:
    out = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["kind"] == "abs" and all(k in r["out"] for k in DIMS):
            for k in DIMS:
                out[r["system"]][k].append(float(r["out"][k]))
    return {s: {k: A.mean_ci(v) for k, v in d.items()} for s, d in out.items()}


def report() -> None:
    rows = [json.loads(x) for x in OUT.read_text().splitlines()] if OUT.exists() else []
    au, ab, pw = auto(), absolute(rows), pairwise(rows)
    out = A.OUT / "report"
    out.mkdir(parents=True, exist_ok=True)
    (out / "q4_teaching_quality.json").write_text(json.dumps({"auto": au, "absolute": ab, "pairwise": pw}, indent=1))
    lines = ["# Q4: teaching quality on the 26 fixed scenarios", "", "## Automatic", "",
             "| system | precision | recall | simplifies when far off | new approach when stuck | same again when stuck "
             "| premature done |", "|---|---|---|---|---|---|---|"]
    f = lambda d, k: "–" if d.get(k) is None else f"{d[k]:.2f}"
    for s in A.SYSTEMS:
        if s in au:
            d = au[s]
            lines.append(f"| {A.LABEL[s]} | {f(d, 'precision')} | {f(d, 'recall')} | {f(d, 'simplifies_when_far_off')} "
                         f"| {f(d, 'new_approach_when_stuck')} | {f(d, 'same_again_when_stuck')} | "
                         f"{f(d, 'premature_done')} |")
    lines += ["", f"## LLM judge ({JUDGE_MODEL}), 1-5, mean ± 95% CI", "",
              "| system | " + " | ".join(DIMS) + " |", "|---" * (len(DIMS) + 1) + "|"]
    for s in A.SYSTEMS:
        if s in ab:
            lines.append(f"| {A.LABEL[s]} | " + " | ".join(
                f"{ab[s][k]['mean']:.2f} ± {ab[s][k]['ci'] or 0:.2f}" for k in DIMS if k in ab[s]) + " |")
    lines += ["", "## Blind pairwise: agent (full memory) vs baseline (order-consistent preferences only)", "",
              "| baseline | agent better | tie | baseline better | n |", "|---|---|---|---|---|"]
    for b, d in pw.items():
        lines.append(f"| {A.LABEL[b]} | {d['win']} | {d['tie']} | {d['loss']} | {d['n']} |")
    (out / "q4_teaching_quality.md").write_text("\n".join(lines) + "\n")
    plot_absolute(ab, out)
    print("\n".join(lines))


def plot_absolute(ab: dict, out) -> None:
    if not ab:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    systems = [s for s in A.SYSTEMS if s in ab]
    fig, axes = plt.subplots(1, len(DIMS), figsize=(12, 0.45 * len(systems) + 1.4), sharey=True)
    for ax, k in zip(axes, DIMS):
        for y, s in enumerate(systems):
            c = ab[s].get(k)
            if c and c["mean"] is not None:
                ax.errorbar(c["mean"], y, xerr=c["ci"] or 0, fmt="o", color=A.COLOR[s], markersize=7, elinewidth=2)
                ax.annotate(f"{c['mean']:.1f}", (c["mean"], y), xytext=(6, 5), textcoords="offset points",
                            fontsize=7, color=A.TEXT2)
        ax.set_yticks(range(len(systems)), [A.LABEL[s] for s in systems])
        ax.set_xlim(1, 5.3)
        ax.set_title(k.replace("_", " "), color=A.TEXT, fontsize=10, loc="left")
        A._style(ax, "judge score (1-5)")
        ax.grid(axis="x", color=A.GRID, linewidth=0.8)
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(out / "q4_judge_scores.png", dpi=160, facecolor="white")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["auto", "llm", "report"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.cmd == "auto":
        print(json.dumps(auto(), indent=1))
    elif args.cmd == "llm":
        run_llm(args.dry_run)
    else:
        report()


if __name__ == "__main__":
    main()

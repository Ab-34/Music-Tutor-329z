"""Explore a tree of assumed attempt outcomes with the real tutor agent.

    python -m eval.scenarios eval/scenarios/regression_after_mastery.json --label baseline [--depth 2] [--yes]

Every node is one real `run_tutor_turn` on a synthetic MIDI take, with its own copy of the learner's memory, so
branches never share state. Output: runs/scenarios/<name>/<timestamp>-<label>/{tree.json, summary.md, nodes/, takes/}.
tree.json is rewritten after every node, so a partial run can be viewed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

from eval.scenarios import presets
from eval.scenarios.flags import before, flags, path_row, reflag
from eval.scenarios.synth_take import make_take
from tutor import llm
from tutor import mastery as M
from tutor.lesson import rondo_piece
from tutor.tools import memory

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "runs" / "scenarios"
LEARNER = "sim"
FALLBACK_TURN_COST = 0.04
CALLS_PER_TURN = 3.6     # 58 calls over 16 turns in the 2026-11-06 session


def load(path: str | Path) -> dict:
    sc = json.loads(Path(path).read_text())
    for k in ("name", "start", "depth", "outcomes"):
        if k not in sc:
            raise ValueError(f"scenario {path} is missing {k!r}")
    sc.setdefault("max_nodes", 40)
    sc.setdefault("seed", 0)
    return sc


def upper_bound(n_outcomes: int, depth: int, max_nodes: int) -> int:
    return min(sum(n_outcomes ** d for d in range(1, depth + 1)), max_nodes)


def turn_cost() -> float:
    rows = [r for r in llm.read_ledger() if r.get("tag") == "tutor" and r.get("cost_usd")]
    return sum(r["cost_usd"] for r in rows) / len(rows) * CALLS_PER_TURN if rows else FALLBACK_TURN_COST


def _memory_hash(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.glob("*.json")):  # progress + mistake log, not transcripts
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def _copy_memory(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    for p in src.glob("*.json"):
        shutil.copy(p, dst / p.name)


def _rel(path, base: Path):
    """Transcript paths are saved relative to the run folder, so a copied run still finds them."""
    if not path:
        return None
    try:
        return str(Path(path).resolve().relative_to(Path(base).resolve()))
    except ValueError:
        return str(path)


def _jsonable(x):
    return x.item() if hasattr(x, "item") else (x.__dict__ if hasattr(x, "__dict__") else str(x))


def run(sc: dict, out_dir: Path, turn=None, piece=None, log=print) -> dict:
    """Run the scenario into out_dir. `turn` defaults to tutor.tutor_agent.run_tutor_turn (tests pass a stub)."""
    if turn is None:
        from tutor.tutor_agent import run_tutor_turn as turn
    piece = piece or rondo_piece()
    out_dir = Path(out_dir)
    root_mem = out_dir / "nodes" / "root" / "memory"
    presets.build(sc["start"], root_mem, LEARNER, piece)
    root_history = memory.read_progress(LEARNER, piece.name, root=root_mem).get("history", [])
    tree = {"scenario": sc, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "nodes": [], "stopped": None}
    write = lambda: (out_dir / "tree.json").write_text(json.dumps(tree, indent=1, default=_jsonable))
    done: dict[tuple[str, str], dict] = {}   # (memory hash, outcome) -> node, for dedup
    queue = [("root", root_mem, [], [])]     # (parent id, parent memory, outcome path, earlier attempts as rows)
    n = 0
    while queue and tree["stopped"] is None:
        parent, pmem, path, rows = queue.pop(0)
        if len(path) >= sc["depth"]:
            continue
        progress = memory.read_progress(LEARNER, piece.name, root=pmem)
        attempt = progress.get("assignment") or {"scope": "whole", "level": "full"}
        table = M.mastery(progress.get("history", []), piece)
        return_to = progress.get("return_to")
        st, tried = before(piece, root_history, rows)
        for name, spec in sc["outcomes"].items():
            if n >= sc["max_nodes"]:
                tree["stopped"] = f"max_nodes ({sc['max_nodes']}) reached"
                break
            made = make_take(piece, attempt, spec["score"], spec.get("errors_in"), sc["seed"], out_dir / "takes",
                             wrong_at=spec.get("wrong_at"))
            if made is None:
                continue
            take, reached = made
            n += 1
            nid = f"n{n:03d}"
            mem = out_dir / "nodes" / nid / "memory"
            key = (_memory_hash(pmem), name)
            node = {"id": nid, "parent": parent, "path": path + [name], "outcome": name, "assignment": attempt,
                    "assignment_text": M.describe(piece, attempt), "take": str(take.relative_to(out_dir)),
                    "take_score": reached, "mastery_before": table, "return_to_before": return_to,
                    "stuck_before": st, "tried_before": tried}
            if key in done:
                src = done[key]
                _copy_memory(out_dir / "nodes" / src["id"] / "memory", mem)
                node.update({k: src.get(k) for k in ("decision", "next_assignment", "next_assignment_text", "reason",
                                                     "feedback", "rubric", "mistakes", "flags", "error", "tip_kind",
                                                     "drill")},
                            dedup_of=src["id"], cost=0.0, transcript=src.get("transcript"))
            else:
                _copy_memory(pmem, mem)
                log(f"[{nid}] {' → '.join(node['path'])}: {node['assignment_text']} (take {reached}) ...")
                try:
                    res = turn(LEARNER, str(take), piece, memory_root=mem)
                except llm.BudgetExceeded as e:
                    tree["stopped"] = f"budget: {e}"
                    n -= 1
                    break
                except Exception as e:  # record and don't expand
                    res = {"error": f"{type(e).__name__}: {e}", "decision": None, "next_assignment": None}
                nxt = res.get("next_assignment")
                node.update(decision=res.get("decision"), next_assignment=nxt,
                            next_assignment_text=M.describe(piece, nxt) if nxt else None,
                            reason=res.get("reason"), feedback=res.get("feedback"), rubric=res.get("rubric"),
                            mistakes=[{k: m.get(k) for k in ("type", "time", "pitch", "description")}
                                      for m in res.get("mistakes") or []],
                            tip_kind=res.get("tip_kind"), drill=(nxt or {}).get("drill"),
                            error=res.get("error"), cost=(res.get("usage") or {}).get("cost_usd", 0.0),
                            transcript=_rel(res.get("transcript"), out_dir))
                node["flags"] = flags(piece, table, return_to, attempt, res, rows, st, tried)
                done[key] = node
                log(f"        → {node['decision']} → {node['next_assignment_text']}  {node['flags'] or ''}")
            tree["nodes"].append(node)
            write()
            if not node.get("error"):
                queue.append((nid, mem, node["path"], rows + [path_row(piece, node, st["spot"] if st else None)]))
    tree["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    tree["cost_usd"] = round(sum(x.get("cost") or 0 for x in tree["nodes"]), 4)
    write()
    (out_dir / "summary.md").write_text(summary(tree))
    return tree


def path_line(tree: dict, node: dict) -> str:
    by_id = {x["id"]: x for x in tree["nodes"]}
    chain, x = [], node
    while x:
        chain.append(x)
        x = by_id.get(x["parent"])
    steps = [f"{c['outcome']}({c['take_score']}): {c['decision']}"
             + (f" [{c['tip_kind']} tip]" if c.get("tip_kind") not in (None, "note_names") else "")
             + f" → {c.get('next_assignment_text')}"
             for c in reversed(chain)]
    return " | ".join(steps) + f"  [{', '.join(node['flags'])}]"


FLAGS = ("relearn_mastered", "regressed_to_start", "loop", "same_again", "retried_failed_drill",
         "drill_never_resumes", "ignored_rule", "error")


def summary(tree: dict) -> str:
    sc, nodes = tree["scenario"], tree["nodes"]
    counts: dict[str, int] = {}
    for x in nodes:
        for f in x.get("flags") or []:
            counts[f] = counts.get(f, 0) + 1
    lines = [f"# Scenario {sc['name']}", "",
             f"Start `{sc['start']}`, depth {sc['depth']}, outcomes {', '.join(sc['outcomes'])}. "
             f"{len(nodes)} nodes, ${tree.get('cost_usd', 0):.2f}." + (f" Stopped: {tree['stopped']}." if tree["stopped"] else ""),
             "", "| Flag | Nodes |", "|---|---|"]
    lines += [f"| `{f}` | {counts.get(f, 0)} |" for f in FLAGS]
    sf = [x for x in nodes if x.get("stuck_before") and (x.get("rubric") or {}).get("total", 100) < 85]
    if sf:
        same = sum(x.get("next_assignment") == x["assignment"] for x in sf)
        mix = ", ".join(f"{d} {c}" for d, c in sorted(Counter(x.get("decision") for x in sf).items(), key=str))
        lines += ["", f"Stuck and failed again: {len(sf)} nodes. Given exactly the same exercise again: {same}. "
                      f"Decisions: {mix}."]
    flagged = [x for x in nodes if x.get("flags")]
    if flagged:
        lines += ["", "## Flagged nodes (path from the start)", ""]
        lines += [f"- `{x['id']}` {path_line(tree, x)}" for x in flagged]
    return "\n".join(lines) + "\n"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m eval.scenarios", description=__doc__.split("\n\n")[0])
    ap.add_argument("scenario", help="a scenario .json file, or a name under eval/scenarios/")
    ap.add_argument("--depth", type=int)
    ap.add_argument("--max-nodes", type=int)
    ap.add_argument("--label", default="run")
    ap.add_argument("--yes", action="store_true", help="skip the cost confirmation")
    ap.add_argument("--reflag", action="store_true", help="scenario is a run folder: recompute its flags, no LLM")
    a = ap.parse_args(argv)
    if a.reflag:
        f = Path(a.scenario) / "tree.json"
        piece = rondo_piece()
        root_history = memory.read_progress(LEARNER, piece.name, root=f.parent / "nodes" / "root" / "memory").get("history", [])
        tree = reflag(json.loads(f.read_text()), piece, root_history)
        f.write_text(json.dumps(tree, indent=1, default=_jsonable))
        (f.parent / "summary.md").write_text(summary(tree))
        print(summary(tree))
        return
    path = Path(a.scenario)
    if not path.exists():
        path = Path(__file__).parent / f"{a.scenario}.json"
    sc = load(path)
    if a.depth:
        sc["depth"] = a.depth
    if a.max_nodes:
        sc["max_nodes"] = a.max_nodes
    bound = upper_bound(len(sc["outcomes"]), sc["depth"], sc["max_nodes"])
    per = turn_cost()
    cap, spent = llm.budget(), llm.total_spend()
    print(f"{sc['name']}: up to {bound} agent turns, about ${bound * per:.2f} (${per:.3f}/turn; cached turns are free)."
          + (f" Budget: ${spent:.2f} of ${cap:.2f} spent." if cap else ""))
    if not a.yes and input("Run it? [y/N] ").strip().lower() != "y":
        sys.exit("cancelled")
    out = OUT / sc["name"] / f"{time.strftime('%Y%m%d-%H%M%S')}-{a.label}"
    tree = run(sc, out)
    print(f"\n{len(tree['nodes'])} nodes, ${tree['cost_usd']:.2f} → {out}\n")
    print(summary(tree))

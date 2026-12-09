"""26 fixed scenarios for Q4 (teaching quality) and Q5 (human alignment), and every system's response (spec C6).

    python -m eval.sim.scenarios build            # free: picks snapshots from the rules lessons
    python -m eval.sim.scenarios respond --dry-run
    python -m eval.sim.scenarios respond          # paid (~$4): every system answers every scenario

A scenario is a snapshot of a simulated lesson (from runs/sim/rules): the learner's state, the history so far, the
assignment, and the take it plays next with its true mistakes. Every system then answers the same snapshot:
rules/workflow with the history, the agents with a memory built from the history, the single LLM with the take only,
the oracle with the learner's true state. Files: runs/sim/scenarios/scenarios.json, responses.jsonl.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from tutor import llm, rubric
from tutor.lesson import chunks, rondo_piece
from tutor.mastery import chunk_of
from tutor.notes import Note, save_midi
from tutor.tools import memory
from tutor.tools.align import find_errors
from tutor.tutor_agent import assignment_target

from eval.sim.actions import to_shared
from eval.sim.analyze import load
from eval.sim.run import LEVELS, OUT, make_system, run_lesson

DIR = OUT / "scenarios"
QUOTA = {"far_off": 4, "partway": 4, "close": 4, "stuck": 4, "slipped": 4, "chunk_lesson": 3, "after_break": 3}
SYSTEMS = ["rules", "workflow", "single_llm", "agent_mall", "agent_m5", "agent_m0", "oracle"]
WHOLE = {"scope": "whole", "level": "full"}


def _passage(a):
    return {k: v for k, v in a.items() if k != "drill"}


def classify(rows: list[dict], k: int) -> str | None:
    """The situation of attempt k (0-based) given the attempts before it; None if it fits none."""
    piece = rondo_piece()
    r, prev = rows[k], rows[:k]
    a, s = _passage(r["assignment"]), r["take_score"]
    if r["new_session"] and r["session"] > 0:
        return "after_break"
    same = [p for p in prev[-3:] if _passage(p["assignment"]) == a]
    if len(prev) >= 2 and len(same) >= 2 and all(_passage(p["assignment"]) == a and p["take_score"] < 85
                                                  for p in prev[-2:]) and s < 85:
        return "stuck"
    if a == WHOLE:
        mastered = {int(p["assignment"]["scope"]) for p in prev if p["assignment"]["scope"] != "whole"
                    and p["assignment"]["level"] == "full" and p["take_score"] >= 85}
        bad = [chunk_of(piece, e["time"]) for e in r["true_errors"]]
        if mastered and s < 85 and any(bad.count(c) >= 2 for c in mastered):
            return "slipped"
        if s < 50:
            return "far_off"
        if s < 85:
            return "partway"
        return "close"                    # close or clean: is it learned yet?
    return "chunk_lesson" if a["scope"] != "whole" else None


def history_rows(rows: list[dict]) -> list[dict]:
    """Lesson rows -> the agent's progress-history format (tutor_agent.run_tutor_turn)."""
    out = []
    for r in rows:
        act, sc = r["action"], r["take_score"]
        out.append({"assignment": r["assignment"], "score": sc, "band": rubric.band(sc),
                    "decision": act["raw_decision"], "feedback": act["feedback"], "reason": act["reason"],
                    "next_assignment": act["next_assignment"], "recording": "(simulated)", "tip_kind": act["tip_kind"],
                    "stuck_spot": None,
                    "mistakes": [{"type": e["type"], "time": e["time"], "pitch": e["pitch"]} for e in r["true_errors"]]})
    return out


def snapshot(level: str, seed: int, rows: list[dict], k: int):
    """The learner right before attempt k (0-based) of a recorded rules lesson, session breaks included."""
    L = run_lesson("rules", level, seed, write=False, replay=rows[:k])["learner"]
    while L.session < rows[k]["session"]:        # replay stops before the break that opens attempt k's session
        L.session_break()
    return L


def build() -> list[dict]:
    data = {k: v for k, v in load().items() if k[0] == "rules"}
    if not data:
        raise SystemExit("run the rules lessons first: python -m eval.sim.run --systems rules")
    cands: dict[str, list[tuple]] = {q: [] for q in QUOTA}
    for (s, lv, seed), v in sorted(data.items()):
        for k in range(len(v["rows"])):
            c = classify(v["rows"], k)
            if c:
                cands[c].append((lv, seed, k))
    picked = []
    for sit, n in QUOTA.items():
        pool, chosen, used = cands[sit], [], set()
        for want_new in (True, False):                     # spread over levels and lessons first
            for lv in LEVELS * 4:
                for c in pool:
                    if len(chosen) >= n:
                        break
                    if c[0] == lv and c not in chosen and (not want_new or (c[0], c[1]) not in used):
                        chosen.append(c)
                        used.add((c[0], c[1]))
                        break
        picked += [(sit, *c) for c in chosen[:n]]
    piece = rondo_piece()
    scen = []
    for i, (sit, lv, seed, k) in enumerate(picked):
        rows = data[("rules", lv, seed)]["rows"]
        L = snapshot(lv, seed, rows, k)
        a = rows[k]["assignment"]
        tgt = assignment_target(piece, a)
        take, true_errs = L.play(a, tgt)
        assert true_errs == rows[k]["true_errors"], "replay did not reproduce the take"
        scen.append({"id": f"S{i + 1:02d}", "situation": sit, "level": lv, "seed": seed, "attempt": k + 1,
                     "session": rows[k]["session"], "new_session": rows[k]["new_session"], "assignment": a,
                     "take_score": rows[k]["take_score"], "true_score": L.true_score(),
                     "true_errors": true_errs, "target": [[n.pitch, n.onset, n.offset] for n in tgt.notes],
                     "take": [[n.pitch, round(n.onset, 4), round(n.offset, 4)] for n in take],
                     "history": history_rows(rows[:k])})
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "scenarios.json").write_text(json.dumps(scen, indent=1, default=float))
    from collections import Counter
    print(Counter(s["situation"] for s in scen), f"{len(scen)} scenarios -> {DIR / 'scenarios.json'}")
    return scen


def respond_one(sc: dict, system: str) -> dict:
    from eval.sim.policies import AgentTutor, Ctx
    piece = rondo_piece()
    rows = load()[("rules", sc["level"], sc["seed"])]["rows"]
    L = snapshot(sc["level"], sc["seed"], rows, sc["attempt"] - 1)
    a = sc["assignment"]
    tgt = assignment_target(piece, a)
    take = [Note(p, on, off) for p, on, off in sc["take"]]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "take.mid"
        save_midi(take, path)
        hist = [{"assignment": _passage(h["assignment"]), "score": h["score"], "decision": h["decision"]}
                for h in sc["history"]]
        ctx = Ctx(piece, a, tgt, take, path, sc["session"], sc["new_session"], sc["attempt"] - 1, L,
                  sc["true_errors"], hist)
        sysobj = make_system(system)
        if isinstance(sysobj, AgentTutor):
            mem = DIR / "agent_memory" / system / sc["id"]
            shutil.rmtree(mem, ignore_errors=True)
            mem.mkdir(parents=True)
            sysobj.mem, sysobj.learner = mem, f"scen_{sc['id']}"
            memory.write_progress(sysobj.learner, piece.name, {"assignment": a, "history": sc["history"]}, root=mem)
            for h in sc["history"]:
                if h["mistakes"]:
                    memory.write(sysobj.learner, piece.name,
                                 [dict(m, note=piece.where(m["time"])) for m in h["mistakes"]], root=mem)
        try:
            act = sysobj.decide(ctx)
        except llm.BudgetExceeded:
            raise
        except Exception as e:      # a failed turn counts as repeating the assignment, as in the lesson runner
            from eval.sim.actions import Action
            act = Action(dict(a), [], "note_names", "", False, "repeat", "fallback", error=f"{type(e).__name__}: {e}")
    return {"scenario": sc["id"], "system": system, "action": act.to_dict(),
            "shared_action": to_shared(act.raw_decision, a, act.next_assignment, act.declared_done)}


def respond(systems: list[str], dry_run: bool = False) -> None:
    scen = json.loads((DIR / "scenarios.json").read_text())
    path = DIR / "responses.jsonl"
    done = set()
    if path.exists():
        done = {(r["scenario"], r["system"]) for r in map(json.loads, path.read_text().splitlines())}
    todo = [(sc, s) for s in systems for sc in scen if (sc["id"], s) not in done]
    per = {"rules": 0, "oracle": 0, "workflow": 0.005, "single_llm": 0.015}
    est = sum(per.get(s, 0.05) for _, s in todo)
    print(f"{len(todo)} responses to collect, at most about ${est:.2f}; spent so far ${llm.total_spend():.2f}")
    if dry_run:
        return
    for sc, s in todo:
        r = respond_one(sc, s)
        with path.open("a") as f:
            f.write(json.dumps(r, default=str) + "\n")
        print(f"{sc['id']} {sc['situation']:<12} {s:<11} {r['shared_action']:<15} ${r['action']['cost_usd']:.3f}",
              flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "respond"])
    ap.add_argument("--systems", nargs="+", default=SYSTEMS)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.cmd == "build":
        build()
    else:
        respond(args.systems, args.dry_run)


if __name__ == "__main__":
    main()

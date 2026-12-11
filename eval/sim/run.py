"""Run simulated lessons: a FeedbackLearner and one tutor system, sessions x attempts (spec C3).

    python -m eval.sim.run --systems rules oracle --levels intermediate --seeds 3
    python -m eval.sim.run --systems agent_mall --seeds 3 --dry-run        # cost estimate only

One file per (system, level, seed): runs/sim/<system>/<level>_s<seed>.jsonl, one row per attempt and a final
{"summary": ...} row. Finished files are skipped, so a stopped run can be resumed.
"""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path

from tutor import llm, rubric
from tutor.lesson import rondo_piece
from tutor.notes import save_midi
from tutor.tools.align import find_errors
from tutor.tutor_agent import assignment_target

from eval.sim.actions import Action, to_shared
from eval.sim.learner import TEMPO, Feedback, FeedbackLearner

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs" / "sim"
LEVELS = ["nearly_there", "intermediate", "struggling"]
SESSIONS, PER_SESSION = 4, 8
RESET_S = 3.0          # seconds to get ready between attempts
FREE = {"rules", "oracle", "repeat_whole"}
COST_TAGS = {"workflow": ["sim_workflow"], "single_llm": ["sim_single", "sim_parser"],
             "agent_mall": ["tutor"], "agent_m5": ["tutor"], "agent_m0": ["tutor"], "agent_v2": ["tutor"],
             "llm_plan": ["sim_plan"]}
ROOTS = {"midi": OUT, "audio": OUT / "audio"}


def hear(take, d: Path, k: int) -> tuple[Path, list]:
    """Audio condition: render the take to a WAV (FluidSynth piano when SOUNDFONT is set) and transcribe it with
    Basic Pitch at default thresholds: what a system without its own transcription tools hears."""
    from tutor.tools.synth import synthesize, write_wav
    from tutor.tools.transcribe import transcribe
    wav = d / f"take{k}.wav"
    write_wav(synthesize(take), wav)
    return wav, transcribe(wav, backend="basic_pitch")


def make_system(name: str, **kw):
    from eval.sim import policies as P
    if name == "rules":
        return P.RulesTutor()
    if name == "oracle":
        return P.OracleTutor()
    if name == "repeat_whole":
        return P.RepeatWholeTutor()
    if name == "workflow":
        return P.WorkflowTutor()
    if name == "single_llm":
        return P.SingleLLMTutor()
    if name == "llm_plan":
        return P.LLMPlanTutor()
    if name == "agent_v2":
        return P.AgentTutor(None, prompt="v2", **kw)
    if name.startswith("agent_m"):
        k = name.removeprefix("agent_m")
        return P.AgentTutor(None if k == "all" else int(k), **kw)
    raise ValueError(f"unknown system {name}")


def out_path(system: str, level: str, seed: int, root: Path = OUT) -> Path:
    return root / system / f"{level}_s{seed}.jsonl"


def finished(path: Path) -> bool:
    if not path.exists():
        return False
    lines = path.read_text().strip().splitlines()
    return bool(lines) and '"summary"' in lines[-1]


def run_lesson(system_name: str, level: str, seed: int, root: Path = OUT, sessions: int = SESSIONS,
               per_session: int = PER_SESSION, params: dict | None = None, system=None,
               replay: list[dict] | None = None, write: bool = True, condition: str = "midi") -> dict:
    """One lesson. `replay`: recorded rows whose actions are reused instead of asking the system (sensitivity)."""
    piece = rondo_piece()
    learner = FeedbackLearner(level, seed, piece, **({"params": params} if params else {}))
    system = system or (None if replay is not None else make_system(system_name))
    path = out_path(system_name, level, seed, root)
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)
    rows, hist = [], []
    a = {"scope": "whole", "level": "full"}
    stopped, k, t_practice = None, 0, 0.0
    if hasattr(system, "start"):
        system.start(f"sim_{system_name}_{level}_s{seed}" + ("" if condition == "midi" else f"_{condition}"))
    with tempfile.TemporaryDirectory() as d:
        for s in range(sessions):
            if s > 0:
                learner.session_break()
            for j in range(per_session):
                tgt = assignment_target(piece, a)
                take, true_errs = learner.play(a, tgt)
                if condition == "audio" and replay is None:
                    p, heard = hear(take, Path(d), k)            # systems see the transcription, not the MIDI
                else:
                    p, heard = Path(d) / f"take{k}.mid", take
                    save_midi(take, p)
                errs = find_errors(tgt.notes, heard)
                take_score = rubric.score(tgt.notes, errs, heard, tgt.bar_beat).total
                before = learner.true_score()
                if replay is not None:
                    if k >= len(replay):
                        break
                    act = Action(**{f: replay[k]["action"][f] for f in ("next_assignment", "flagged", "tip_kind",
                                                                         "declared_done", "raw_decision")})
                else:
                    from eval.sim.policies import Ctx
                    ctx = Ctx(piece, a, tgt, heard, p, s, j == 0, k, learner, true_errs, hist)
                    try:
                        act = system.decide(ctx)
                    except llm.BudgetExceeded as e:
                        stopped = str(e)
                        break
                    except Exception as e:      # a failed turn repeats the assignment, as run_lessons does
                        act = Action(dict(a), [], "note_names", "", False, "repeat", "fallback",
                                     error=f"{type(e).__name__}: {e}")
                try:
                    assignment_target(piece, act.next_assignment)
                except Exception as e:
                    act.error = (act.error or "") + f" invalid next assignment {act.next_assignment}: {e}"
                    act.next_assignment, act.declared_done = dict(a), False
                trace = learner.update(a, true_errs, Feedback(act.flagged, act.tip_kind), tgt)
                after = learner.true_score()
                secs = (max(n.offset for n in tgt.notes) if tgt.notes else 0) * TEMPO[level] + RESET_S
                t_practice += secs
                row = {"attempt": k + 1, "session": s, "new_session": j == 0, "assignment": a, "take_score": take_score,
                       "true_before": before, "true_after": after, "practice_s": round(t_practice, 2),
                       "true_errors": true_errs, "aligned_errors": len(errs), "learner_trace": trace,
                       "shared_action": to_shared(act.raw_decision, a, act.next_assignment, act.declared_done),
                       "action": act.to_dict()}
                rows.append(row)
                hist.append({"assignment": {kk: vv for kk, vv in a.items() if kk != "drill"},
                             "score": take_score, "decision": act.raw_decision})
                if write:
                    with path.open("a") as f:
                        f.write(json.dumps(row, default=str) + "\n")
                k += 1
                a = act.next_assignment
                if act.declared_done:
                    break
            if stopped or (rows and rows[-1]["action"]["declared_done"]) or (replay is not None and k >= len(replay)):
                break
    if hasattr(system, "finish"):
        system.finish()
    summary = {"system": system_name, "level": level, "seed": seed, "condition": condition, "attempts": len(rows),
               "stopped": stopped,
               "declared_done": bool(rows) and rows[-1]["action"]["declared_done"],
               "final_true": rows[-1]["true_after"] if rows else learner.true_score(),
               "start_true": rows[0]["true_before"] if rows else None,
               "fallbacks": sum(1 for r in rows if r["action"]["error"]),
               "cost_usd": round(sum(r["action"]["cost_usd"] for r in rows), 4)}
    if write and not stopped:
        with path.open("a") as f:
            f.write(json.dumps({"summary": summary}) + "\n")
    return {"summary": summary, "rows": rows, "path": str(path), "learner": learner, "next_assignment": a}


def estimate(system: str, n_lessons: int) -> float:
    """Upper bound: mean ledger cost per call for the system's tags x calls per attempt x the attempt cap."""
    if system in FREE:
        return 0.0
    calls_per_attempt = {"workflow": 1, "single_llm": 2, "llm_plan": 1 / 32}.get(system, 8)
    rows = [r for r in llm.read_ledger() if r.get("tag") in COST_TAGS[system] and r.get("cost_usd")]
    per_call = sum(r["cost_usd"] for r in rows) / len(rows) if rows else 0.013
    return round(per_call * calls_per_attempt * SESSIONS * PER_SESSION * n_lessons, 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--systems", nargs="+", required=True)
    ap.add_argument("--levels", nargs="+", default=LEVELS)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--seed-start", type=int, default=0, help="first seed (held-out seeds for agent v2: 3)")
    ap.add_argument("--condition", choices=list(ROOTS), default="midi")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="re-run finished lessons")
    args = ap.parse_args()
    root = ROOTS[args.condition]
    seeds = range(args.seed_start, args.seed_start + args.seeds)
    todo = [(s, lv, sd) for s in args.systems for lv in args.levels for sd in seeds
            if args.force or not finished(out_path(s, lv, sd, root))]
    for s in args.systems:
        n = sum(1 for t in todo if t[0] == s)
        print(f"{s:<13} {n} lessons to run, at most ${estimate(s, n):.2f}")
    print(f"spent so far: ${llm.total_spend():.2f} of ${llm.budget()}")
    if args.dry_run:
        return
    for s, lv, sd in todo:
        t0 = time.time()
        res = run_lesson(s, lv, sd, root=root, condition=args.condition)
        sm = res["summary"]
        print(f"{s:<13} {lv:<13} s{sd}: {sm['attempts']:>2} attempts, true {sm['start_true']} -> {sm['final_true']}, "
              f"done={sm['declared_done']}, ${sm['cost_usd']:.3f}, {time.time() - t0:.0f}s"
              + (f"  STOPPED: {sm['stopped']}" if sm["stopped"] else ""), flush=True)
        if sm["stopped"]:
            break
    print(f"spent so far: ${llm.total_spend():.2f}")


if __name__ == "__main__":
    main()

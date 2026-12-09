"""Metrics, CIs and the success criterion on synthetic trajectories (no network)."""
import json

from eval.sim import analyze as A


def row(k, before, after, session=0, new=False, flagged=(), truth=(), done=False, t=10.0):
    return {"attempt": k, "session": session, "new_session": new, "true_before": before, "true_after": after,
            "practice_s": t * k, "true_errors": [{"time": x} for x in truth],
            "action": {"flagged": list(flagged), "declared_done": done, "cost_usd": 0.0}}


def test_curve_carries_forward_and_auc():
    rows = [row(1, 10, 50), row(2, 50, 90, done=True)]
    c = A.curve(rows, cap=4)
    assert c == [10, 50, 90, 90, 90]
    m = A.lesson_metrics(rows, {"fallbacks": 0, "cost_usd": 0.0})
    assert m["steps_to_mastery"] == 2 and m["premature"] == 0 and m["final"] == 90


def test_censoring_and_premature():
    rows = [row(1, 10, 20), row(2, 20, 30, done=True)]
    m = A.lesson_metrics(rows, {})
    assert m["steps_to_mastery"] is None and m["time_to_mastery_min"] is None and m["premature"] == 1


def test_diagnosis_one_to_one_within_a_beat():
    rows = [row(1, 0, 0, flagged=[1.0, 1.1, 5.0], truth=[1.05, 3.0])]
    assert A.diagnosis(rows) == (1, 3, 2)


def test_recovery_after_break():
    rows = [row(1, 0, 60), row(2, 60, 70), row(3, 50, 55, session=1, new=True), row(4, 55, 71, session=1)]
    assert A.recovery(rows) == [2]


def test_mean_ci_t_distribution():
    r = A.mean_ci([1.0, 2.0, 3.0])
    assert r["mean"] == 2.0 and abs(r["ci"] - 4.303 * 1.0 / 3 ** 0.5) < 0.01


def test_verdict_requires_every_seed():
    per = {}
    for seed, (a, b) in enumerate([(80, 70), (85, 60), (75, 74)]):
        per[f"agent_mall|intermediate|{seed}"] = {"final": a, "auc": a}
        per[f"rules|intermediate|{seed}"] = {"final": b, "auc": b}
    assert A.verdicts(per)["intermediate"]["rules"]["verdict"] == "agent wins"
    per["rules|intermediate|2"] = {"final": 76, "auc": 76}
    assert A.verdicts(per)["intermediate"]["rules"]["verdict"] == "mixed/tie"


def test_end_to_end_on_free_runs(tmp_path, monkeypatch):
    from eval.sim.run import run_lesson
    for s in ("rules", "oracle"):
        for seed in (0, 1):
            run_lesson(s, "intermediate", seed, root=tmp_path, sessions=2, per_session=3)
    data = A.load(tmp_path)
    assert len(data) == 4
    tab = A.table(data)
    assert tab["by_level"]["intermediate"]["oracle"]["final"]["n"] == 2
    out = tmp_path / "report"
    out.mkdir()
    assert A.plot_learning(data, out, ["rules", "oracle"], "t").exists()
    assert A.write_md(tab, A.verdicts(tab["per_lesson"]), out).read_text().startswith("# Simulated")


def test_replay_reproduces_a_rerun_at_base_params(tmp_path):
    from eval.sim.run import run_lesson
    from eval.sim.sensitivity import variants
    live = run_lesson("rules", "struggling", 0, root=tmp_path, sessions=2, per_session=4)
    rep = run_lesson("rules", "struggling", 0, write=False, sessions=2, per_session=4, replay=live["rows"])
    assert [r["true_after"] for r in rep["rows"]] == [r["true_after"] for r in live["rows"]]
    names = [n for n, _ in variants()]
    assert names[0] == "base" and len(names) == 1 + 2 * (len(names) - 1) // 2


def test_scorecard_is_seed_paired_and_direction_aware():
    per = {}
    for seed, (a, b) in enumerate([(80, 70), (85, 60), (75, 74)]):
        per[f"agent_mall|intermediate|{seed}"] = {"final": a, "auc": a, "steps_to_mastery": None, "premature": 0}
        per[f"rules|intermediate|{seed}"] = {"final": b, "auc": b, "steps_to_mastery": 10, "premature": 1}
    card = A.scorecard({"per_lesson": per})["intermediate"]
    assert card["final"]["rules"] == "win (3/3)"
    assert card["steps_to_mastery"]["rules"] == "loss (0/3)"        # never mastered = the cap, worse than 10
    assert card["premature"]["rules"] == "win (3/3)"                # fewer premature finishes is better


def test_wrong_corrections_count_flags_without_a_real_mistake():
    rows = [row(1, 0, 0, flagged=[1.0, 5.0, 7.0], truth=[1.05]), row(2, 0, 0, flagged=[2.0], truth=[2.0])]
    m = A.lesson_metrics(rows, {})
    assert m["wrong_corrections"] == 2 and m["wrong_per_attempt"] == 1.0

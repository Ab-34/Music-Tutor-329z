"""Scenario classification and history conversion (no network)."""
from eval.sim.scenarios import classify, history_rows

W = {"scope": "whole", "level": "full"}


def r(a, score, session=0, new=False, errs=()):
    return {"assignment": a, "take_score": score, "session": session, "new_session": new,
            "true_errors": [{"type": "missed", "time": t, "pitch": 70} for t in errs],
            "action": {"raw_decision": "repeat", "feedback": "", "reason": "", "next_assignment": a,
                       "tip_kind": "note_names"}}


def test_whole_piece_bands():
    assert classify([r(W, 30)], 0) == "far_off"
    assert classify([r(W, 60)], 0) == "partway"
    assert classify([r(W, 90)], 0) == "close"
    assert classify([r(W, 100)], 0) == "close"
    assert classify([r({"scope": "whole", "level": "intermediate"}, 70)], 0) is None


def test_stuck_needs_two_earlier_fails_on_the_same_passage():
    c = {"scope": 2, "level": "full"}
    assert classify([r(c, 70), r(c, 72), r(c, 71)], 2) == "stuck"
    assert classify([r(c, 70), r(c, 90), r(c, 71)], 2) == "chunk_lesson"


def test_after_break_wins():
    assert classify([r(W, 60), r(W, 50, session=1, new=True)], 1) == "after_break"


def test_slipped_mastered_chunk():
    c0 = {"scope": 0, "level": "full"}
    rows = [r(c0, 95), r(W, 60, errs=[0.5, 1.5])]          # chunk 0 is pickup + bars 1-2 (0 - 3.33 s)
    assert classify(rows, 1) == "slipped"


def test_history_rows_have_the_agent_fields():
    h = history_rows([r(W, 60, errs=[1.0])])[0]
    for k in ("assignment", "score", "band", "decision", "next_assignment", "mistakes", "tip_kind"):
        assert k in h
    assert h["band"] == "simplify" and h["mistakes"][0]["time"] == 1.0


def test_snapshot_reproduces_takes_across_a_session_break(tmp_path):
    from eval.sim import scenarios as S
    from eval.sim.run import run_lesson
    rows = run_lesson("rules", "struggling", 0, root=tmp_path)["rows"]       # 4 sessions x 8, as recorded
    assert rows[8]["new_session"]
    for k in (0, 7, 8, 9, 16):
        L = S.snapshot("struggling", 0, rows, k)
        assert L.play(rows[k]["assignment"])[1] == rows[k]["true_errors"]

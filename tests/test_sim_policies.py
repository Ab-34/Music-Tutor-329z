"""Shared action mapping, the rules and oracle tutors, and the lesson runner (no network)."""
import pytest

from eval.sim.actions import SHARED, to_shared
from eval.sim.policies import OracleTutor, rules_next
from eval.sim.run import run_lesson

W = {"scope": "whole", "level": "full"}


@pytest.mark.parametrize("raw,prev,nxt,want", [
    ("polish", W, W, "keep_polish"),
    ("piece_learned", W, W, "done"),
    ("refresher", W, {"scope": 2, "level": "full"}, "refresher"),
    ("beginner_lesson", W, {"scope": 0, "level": "beginner"}, "smaller_passage"),
    ("easier_version", W, {"scope": "whole", "level": "intermediate"}, "slow_down"),
    ("easier", {"scope": 1, "level": "full"}, {"scope": 1, "level": "beginner"}, "easier_level"),
    ("repeat", {"scope": 1, "level": "full"}, {"scope": 1, "level": "full"}, "repeat"),
    ("harder", {"scope": 1, "level": "beginner"}, {"scope": 1, "level": "intermediate"}, "move_on_harder"),
    ("next_chunk", {"scope": 1, "level": "full"}, {"scope": 2, "level": "beginner"}, "move_on_harder"),
    ("next_chunk", {"scope": 3, "level": "full"}, W, "move_on_harder"),
    ("drill", {"scope": 1, "level": "full"}, {"scope": 1, "level": "full", "drill": {"type": "dotted"}}, "drill"),
    ("repeat", {"scope": 1, "level": "full", "drill": {"type": "dotted"}},
     {"scope": 1, "level": "full", "drill": {"type": "dotted"}}, "repeat"),
    ("resume", {"scope": 1, "level": "full", "drill": {"type": "dotted"}}, {"scope": 1, "level": "full"}, "repeat"),
])
def test_shared_mapping(raw, prev, nxt, want):
    assert to_shared(raw, prev, nxt) == want and want in SHARED


def test_rules_bands():
    assert rules_next(W, 30, [], 4, 1)[1] == {"scope": 0, "level": "beginner"}
    assert rules_next(W, 65, [], 4, 1)[1] == {"scope": "whole", "level": "intermediate"}
    assert rules_next(W, 90, [], 4, 1)[0] == "polish"
    assert rules_next(W, 98, [], 4, 1)[0] == "piece_learned"
    c = {"scope": 1, "level": "intermediate"}
    assert rules_next(c, 90, [], 4, 1)[1] == {"scope": 1, "level": "full"}
    assert rules_next({"scope": 1, "level": "full"}, 90, [], 4, 1)[1] == {"scope": 2, "level": "beginner"}
    assert rules_next({"scope": 3, "level": "full"}, 90, [], 4, 1)[1] == W
    assert rules_next(c, 40, [45], 4, 2)[0] == "easier"
    assert rules_next(c, 60, [45], 4, 2)[0] == "repeat"
    assert rules_next(c, 60, [], 4, 8)[0] == "next_chunk"          # attempt cap


def test_oracle_targets_the_weakest_chunk():
    from eval.sim.learner import FeedbackLearner
    from eval.sim.policies import Ctx
    L = FeedbackLearner("intermediate", 0)
    for i in range(len(L.r_full)):
        L.r_full[i] = 0.99
    L.r_full[30] = 0.3                                     # one weak note in chunk 2 (bars 5-6)
    from tutor.lesson import chunks
    c2 = [i for i, n in enumerate(L.piece.melody) if any(n is m for m in chunks(L.piece)[2].notes)]
    assert 30 in c2
    act = OracleTutor().decide(Ctx(L.piece, W, None, [], None, 0, True, 0, L, [], []))
    assert act.next_assignment["scope"] == 2 and act.next_assignment.get("drill")


def test_run_lesson_rows(tmp_path):
    res = run_lesson("rules", "intermediate", 0, root=tmp_path, sessions=1, per_session=2)
    rows = res["rows"]
    assert len(rows) == 2 and rows[0]["assignment"] == W
    for k in ("true_before", "true_after", "practice_s", "shared_action", "take_score", "true_errors"):
        assert k in rows[0]
    lines = (tmp_path / "rules" / "intermediate_s0.jsonl").read_text().splitlines()
    assert len(lines) == 3 and '"summary"' in lines[-1]
    o = run_lesson("oracle", "intermediate", 0, root=tmp_path, sessions=2, per_session=2)
    assert o["rows"][2]["new_session"] and o["rows"][2]["session"] == 1

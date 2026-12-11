"""Judge aggregation logic with recorded outputs (no network)."""
from eval.sim.judge import absolute, pairwise


def pr(sid, b, order, better):
    return {"kind": "pair", "scenario": sid, "agent": "agent_mall", "baseline": b, "order": order,
            "out": {"better": better}}


def test_pairwise_counts_only_order_consistent_preferences():
    rows = [pr("S1", "rules", "AB", "A"), pr("S1", "rules", "BA", "B"),      # agent both times -> win
            pr("S2", "rules", "AB", "A"), pr("S2", "rules", "BA", "A"),      # position bias -> tie
            pr("S3", "rules", "AB", "B"), pr("S3", "rules", "BA", "A"),      # baseline both times -> loss
            pr("S4", "rules", "AB", "A")]                                    # only one order -> ignored
    assert pairwise(rows)["rules"] == {"win": 1, "tie": 1, "loss": 1, "n": 3}


def test_absolute_means():
    rows = [{"kind": "abs", "system": "rules", "out": {"specificity": 2, "actionability": 3, "big_picture": 1,
                                                       "tone": 4}},
            {"kind": "abs", "system": "rules", "out": {"specificity": 4, "actionability": 3, "big_picture": 1,
                                                       "tone": 4}},
            {"kind": "abs", "system": "rules", "out": {"error": "x"}}]
    a = absolute(rows)["rules"]
    assert a["specificity"]["mean"] == 3 and a["specificity"]["n"] == 2

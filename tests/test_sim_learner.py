"""The feedback-responsive simulated learner (eval/sim/learner.py); no network."""
import copy

from eval.sim.learner import PARAMS, Feedback, FeedbackLearner

CHUNK = {"scope": 1, "level": "full"}
WHOLE = {"scope": "whole", "level": "full"}


def L(level="intermediate", seed=0, **params):
    params.setdefault("BUDGET", 3.0)     # mechanism tests: a small budget keeps every effect visible
    return FeedbackLearner(level, seed, params=dict(PARAMS, **params))


def test_play_is_deterministic():
    a, b = L(), L()
    na, ea = a.play(CHUNK)
    nb, eb = b.play(CHUNK)
    assert [(n.pitch, n.onset) for n in na] == [(n.pitch, n.onset) for n in nb] and ea == eb


def test_perfect_reliability_plays_clean_and_scores_100():
    x = L()
    x.r_full = [1.0] * len(x.r_full)
    x.r_slow = [1.0] * len(x.r_slow)
    _, errs = x.play(WHOLE)
    assert errs == [] and x.true_score() == 100


def test_slow_level_uses_slow_reliability():
    x = L()
    x.r_full = [0.0] * len(x.r_full)        # hopeless at full tempo, perfect slowly
    x.r_slow = [1.0] * len(x.r_slow)
    assert x.play({"scope": 1, "level": "intermediate"})[1] == []
    assert x.play(CHUNK)[1] != []


def _gain(x, a, flag=True, probe=None):
    before = x.true_score(assignment=probe or a)
    _, errs = x.play(a)
    x.update(a, errs, Feedback([e["time"] for e in errs] if flag else []))
    return x.true_score(assignment=probe or a) - before


def test_chunk_practice_gains_more_per_attempt_than_whole():
    chunk_gain = _gain(L(), CHUNK, probe=CHUNK)
    whole_gain = _gain(L(), WHOLE, probe=CHUNK)          # same chunk, measured the same way
    assert chunk_gain > whole_gain


def test_targeted_beats_untargeted():
    assert _gain(L(), CHUNK, flag=True) > _gain(L(), CHUNK, flag=False)


def test_false_flag_takes_budget_and_gives_nothing():
    x, y = L(), L()
    _, errs = x.play(CHUNK)
    y.play(CHUNK)
    real = [e["time"] for e in errs]
    x.update(CHUNK, errs, Feedback(real))
    tr = y.update(CHUNK, errs, Feedback(real + [5.9, 6.4, 7.0]))   # flags with no mistake near them
    assert tr["false_flags"] >= 1
    assert sum(y.r_full) < sum(x.r_full)


def test_slow_practice_transfers_partly_to_full_tempo():
    x = L()
    x.r_full = [0.5] * len(x.r_full)
    x.r_slow = [0.5] * len(x.r_slow)
    a = {"scope": 1, "level": "intermediate"}
    _, errs = x.play(a)
    assert errs
    x.update(a, errs, Feedback([e["time"] for e in errs]))
    i = errs[0]["melody_idx"]
    assert 0.5 < x.r_full[i] < x.r_slow[i]


def test_unflagged_notes_stop_part_way():
    x = L()
    for _ in range(60):
        x.update(CHUNK, [], Feedback())
    reach = PARAMS["NO_FEEDBACK_REACH"]
    for r, r0 in zip(x.r_full, x.r0_full):
        assert r <= r0 + reach * (1 - r0) + 1e-9


def test_repeating_the_same_tip_wears_out():
    x, y = L(), L()
    _, errs = x.play(CHUNK)
    y.play(CHUNK)
    fl = [e["time"] for e in errs]
    for _ in range(3):
        x.update(CHUNK, errs, Feedback(fl, "note_names"))
    for k in ("note_names", "pattern", "interval"):
        y.update(CHUNK, errs, Feedback(fl, k))
    assert sum(y.r_full) > sum(x.r_full)


def test_forgetting_lowers_reliability_less_after_spaced_practice():
    x = L()
    for _ in range(3):
        _gain(x, CHUNK)
    before = x.true_score(assignment=CHUNK)
    x.session_break()
    assert before - x.true_score(assignment=CHUNK) > 0
    # second session on the same chunk: each (non-weak) practised note keeps 1 - FORGET/3 of that session's gain
    for _ in range(3):
        _gain(x, CHUNK)
    s1, now = list(x._session_start[0]), list(x.r_full)
    x.session_break()
    idx = [i for i in x._practised_ids() if i not in x.weak and now[i] - s1[i] > 1e-6]
    assert idx
    for i in idx:
        kept = (x.r_full[i] - s1[i]) / (now[i] - s1[i])
        assert abs(kept - (1 - PARAMS["FORGET"] / (1 + x.practised_sessions[i]))) < 1e-6
        assert x.practised_sessions[i] == 2


def test_overload_cuts_the_budget():
    tr_s = L("struggling").update(WHOLE, [], Feedback())
    tr_n = L("nearly_there").update(WHOLE, [], Feedback())
    assert tr_s["load"] > 1 and tr_s["budget"] < tr_n["budget"]


def test_a_note_once_pointed_out_keeps_improving_without_new_flags():
    x, y = L(), L()
    _, errs = x.play(CHUNK)
    y.play(CHUNK)
    assert errs
    i = errs[0]["melody_idx"]
    x.update(CHUNK, errs, Feedback([errs[0]["time"]]))     # told once
    y.update(CHUNK, errs, Feedback())                      # never told
    assert i in x.known and i not in y.known
    for _ in range(40):
        x.update(CHUNK, [], Feedback())
        y.update(CHUNK, [], Feedback())
    reach = PARAMS["NO_FEEDBACK_REACH"]
    assert x.r_full[i] > y.r0_full[i] + reach * (1 - y.r0_full[i]) >= y.r_full[i] - 1e-9


def test_drilled_notes_count_as_known():
    x = L()
    a = {"scope": 1, "level": "full", "drill": {"type": "dotted"}}
    x.update(a, [], Feedback())
    assert x.known


def test_params_are_frozen_at_the_recorded_calibration():
    import json
    from pathlib import Path
    from eval.sim import learner as LM
    rec = json.loads((Path(LM.__file__).parent / "calibration.json").read_text())
    assert LM.FROZEN and LM.PARAMS == rec["params"] and LM.LEVELS == rec["levels"]

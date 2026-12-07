"""Mastery derived from saved history, presets for scenario trees, and the scenario flags."""
import json

from eval.scenarios import presets
from eval.scenarios.flags import expected, flags
from tutor import mastery as M
from tutor.lesson import rondo_piece
from tutor.tools import memory
from tutor.tutor_agent import assignment_target

PIECE = rondo_piece()
WHOLE = {"scope": "whole", "level": "full"}


def row(scope, level, score, decision="x"):
    return {"assignment": {"scope": scope, "level": level}, "score": score, "decision": decision}


def chinmay_history():
    d = json.loads((presets.CHINMAY / "state" / "Chinmay.progress.json").read_text())
    return d[PIECE.name]["history"]


def test_chinmay_session_masters_chunks_0_2_3_but_not_bars_3_4():
    t = M.mastery(chinmay_history(), PIECE)
    assert [r["mastered"] for r in t] == [True, False, True, True]
    assert t[1]["best_level_passed"] == "beginner"     # attempt 6 skipped from bars 3-4 beginner to bars 5-6
    assert t[3]["last_attempt"] == 15 and M.first_unmastered(t) == 1


def test_whole_excerpt_pass_at_full_masters_everything():
    t = M.mastery([row("whole", "full", 92)], PIECE)
    assert all(r["mastered"] and r["best_level_passed"] == "full" for r in t)


def test_mastered_stays_mastered_and_relearning_is_counted():
    h = [row(2, "full", 100), row(2, "beginner", 70), row(2, "intermediate", 100),   # relearn 1 (climbing back)
         row(2, "full", 100), row(2, "beginner", 100)]                                   # relearn 2
    r = M.mastery(h, PIECE)[2]
    assert r["mastered"] and r["relearn_count"] == 2 and r["passes"] == 4


def test_summarize_merges_runs_of_the_same_assignment():
    lines = M.summarize(chinmay_history(), PIECE)
    assert "attempts 12–15: bars 7–8, full: 80, 80, 78, 100 → repeat, repeat, repeat, next_chunk" in lines
    lines = M.summarize([row(3, "full", 80, "repeat")] * 3, PIECE)
    assert lines == ["attempts 1–3: bars 7–8, full: 80, 80, 80 → repeat ×3"]


def test_locate_maps_whole_excerpt_mistakes_to_chunks():
    t16 = json.loads((presets.CHINMAY / "turns" / "turn_16.json").read_text())
    assert M.locate(t16["mistakes"], PIECE, assignment_target(PIECE, WHOLE)) == {0: 9, 1: 3}
    table = M.mastery(chinmay_history()[:15], PIECE)
    assert M.regressions(table, {0: 9, 1: 3}) == [0]


def test_presets_build_readable_states(tmp_path):
    for name in presets.PRESETS:
        presets.build(name, tmp_path / name)
        p = memory.read_progress("sim", PIECE.name, root=tmp_path / name)
        assert p["assignment"]
    t = M.mastery(memory.read_progress("sim", PIECE.name, root=tmp_path / "all_chunks_mastered")["history"], PIECE)
    assert all(r["mastered"] for r in t)
    assert memory.read("sim", PIECE.name, root=tmp_path / "chinmay_before_attempt_16")   # mistake log rebuilt


def test_preset_from_a_state_folder(tmp_path):
    presets.build(str(presets.CHINMAY / "state"), tmp_path)
    assert len(memory.read_progress("sim", PIECE.name, root=tmp_path)["history"]) == 16


# ---- flags -------------------------------------------------------------------
ALL = M.mastery([row("whole", "full", 92)], PIECE)
NONE = M.mastery([], PIECE)


def res(decision, nxt, score, mistakes=()):
    return {"decision": decision, "next_assignment": nxt, "rubric": {"total": score}, "mistakes": list(mistakes)}


def test_relearn_mastered_and_regressed_to_start():
    f = flags(PIECE, ALL, None, WHOLE, res("beginner_lesson", {"scope": 0, "level": "beginner"}, 35), [])
    assert {"relearn_mastered", "regressed_to_start"} <= set(f)


def test_no_relearn_flag_inside_a_refresher():
    f = flags(PIECE, ALL, WHOLE, {"scope": 2, "level": "full"},
              res("easier", {"scope": 2, "level": "intermediate"}, 40), [])
    assert "relearn_mastered" not in f and "ignored_rule" not in f


def test_loop_flag():
    a = {"scope": 3, "level": "full"}
    path = [{"assignment": a, "score": 80}, {"assignment": a, "score": 80}]
    assert "loop" in flags(PIECE, NONE, None, a, res("repeat", a, 78), path)
    assert "loop" not in flags(PIECE, NONE, None, a, res("repeat", a, 84), path)   # improving


def test_refresher_is_expected_for_regressions_in_mastered_chunks():
    tgt = assignment_target(PIECE, WHOLE)
    late = [n for n in tgt.notes if n.onset > 7.0][:3]
    mistakes = [{"type": "missed", "time": n.onset, "pitch": n.pitch} for n in late]
    by = M.locate(mistakes, PIECE, tgt)
    assert expected(PIECE, ALL, None, WHOLE, 60, by) == {"refresher"}
    assert expected(PIECE, NONE, None, WHOLE, 60, by) == {"easier_version"}
    clean = flags(PIECE, ALL, None, WHOLE, res("refresher", {"scope": 3, "level": "full"}, 60, mistakes), [])
    assert clean == []


def test_flags_mark_only_the_decision_that_starts_a_relearn():
    b0 = {"scope": 0, "level": "beginner"}
    f = flags(PIECE, ALL, None, b0, res("repeat", b0, 40), [])
    assert "relearn_mastered" not in f and "regressed_to_start" not in f      # already in that lesson
    f = flags(PIECE, ALL, None, b0, res("harder", {"scope": 0, "level": "intermediate"}, 100), [])
    assert "relearn_mastered" not in f


def test_finished_learner_is_not_a_loop():
    path = [{"assignment": WHOLE, "score": 100}] * 2
    assert "loop" not in flags(PIECE, ALL, None, WHOLE, res("piece_learned", WHOLE, 100), path)


def test_recurring_mistake_preset_repeats_one_wrong_note(tmp_path):
    presets.build("recurring_mistake", tmp_path)
    p = memory.read_progress("sim", PIECE.name, root=tmp_path)
    last = p["history"][-3:]
    assert all(h["assignment"] == {"scope": 3, "level": "full"} and h["score"] < 85 for h in last)
    assert all(h["mistakes"] == [last[0]["mistakes"][0]] for h in last)
    assert PIECE.where(last[0]["mistakes"][0]["time"]) == "Bar 7, beat 2"
    [entry] = memory.read("sim", PIECE.name, root=tmp_path)
    assert entry["count"] == 3


# ---- stuck -------------------------------------------------------------------
B78 = {"scope": 3, "level": "full"}
G5 = {"type": "wrong_pitch", "time": 9.333, "pitch": 79}


def attempt(score, mistakes=None, a=B78, **kw):
    return dict({"assignment": a, "score": score, "decision": "repeat", "next_assignment": a}, mistakes=mistakes, **kw)


def test_not_stuck_after_one_fail_or_a_pass():
    assert M.stuck([attempt(80)], PIECE) is None
    assert M.stuck([attempt(80), attempt(90)], PIECE) is None
    assert M.stuck([], PIECE) is None


def test_repeated_fail_without_saved_mistakes():
    s = M.stuck([attempt(80), attempt(78)], PIECE)          # old rows: no mistakes field
    assert s["reason"] == ["repeated_fail"] and s["attempts"] == 2
    assert s["spot"]["time"] is None and s["spot"]["passage"] == B78


def test_recurring_mistake_finds_the_spot():
    other = {"type": "missed", "time": 10.0, "pitch": 76}
    s = M.stuck([attempt(80, [G5]), attempt(90, [G5, other])], PIECE)     # passed, but the G5 recurs
    assert s["reason"] == ["recurring_mistake"]
    assert s["spot"]["where"] == "Bar 7, beat 2" and s["spot"]["pitch"] == 79
    s = M.stuck([attempt(80, [G5]), attempt(78, [dict(G5, time=9.4)])], PIECE)
    assert s["reason"] == ["repeated_fail", "recurring_mistake"]


def test_strategies_tried_and_whether_they_worked():
    spot = {"time": 9.333, "passage": B78}
    drill = dict(B78, drill={"type": "spot", "at": 9.333})
    h = [attempt(80, [G5]), attempt(78, [G5], stuck_spot=spot, tip_kind="interval", next_assignment=drill),
         attempt(100, a=drill, next_assignment=B78, decision="resume"),
         attempt(79, [G5]), attempt(80, [G5], stuck_spot=spot, tip_kind="pattern",
                                    next_assignment=dict(B78, drill={"type": "dotted"}))]
    tried = M.strategies_tried(h, PIECE, spot)
    assert [(t["drill"], t["tip_kind"], t["worked"]) for t in tried] == [
        ("spot", "interval", False),    # next attempt on the passage: 79, not +10
        (None, None, False),            # the drill attempt itself (no new drill after it)
        ("dotted", "pattern", None)]    # no attempt on the passage yet
    u = M.untried(tried)
    assert "spot" not in u["drills"] and "dotted" not in u["drills"] and "back_chain" in u["drills"]
    assert "interval" not in u["tip_kinds"] and "note_names" not in u["tip_kinds"] and "body" in u["tip_kinds"]


# ---- drill flags -------------------------------------------------------------
from eval.scenarios.flags import before  # noqa: E402

STUCK_ROWS = [attempt(80, [G5]), attempt(78, [G5])]


def drill_res(decision, nxt, score=80, tip_kind="note_names"):
    return dict(res(decision, nxt, score), tip_kind=tip_kind)


def test_same_again_when_stuck_and_nothing_new():
    st, tried = before(PIECE, STUCK_ROWS, [])
    assert st is not None
    T3 = M.mastery([], PIECE)
    f = flags(PIECE, T3, None, B78, drill_res("repeat", B78), [], st, tried)
    assert "same_again" in f
    assert "same_again" not in flags(PIECE, T3, None, B78, drill_res("repeat", B78, tip_kind="counting"), [], st, tried)
    d = dict(B78, drill={"type": "spot", "at": 9.333})
    assert "same_again" not in flags(PIECE, T3, None, B78, drill_res("drill", d), [], st, tried)
    assert "same_again" not in flags(PIECE, T3, None, B78, drill_res("repeat", B78), [], None, [])   # not stuck
    assert "same_again" not in flags(PIECE, T3, None, B78, drill_res("harder", B78, 90), [], st, tried)  # passed


def test_retried_failed_drill():
    spot = {"time": 9.333, "passage": B78}
    d = dict(B78, drill={"type": "spot", "at": 9.333})
    rows = STUCK_ROWS + [attempt(78, [G5], stuck_spot=spot, next_assignment=d, decision="drill"),
                         attempt(90, a=d, next_assignment=B78, decision="resume"), attempt(79, [G5])]
    st, tried = before(PIECE, rows, [])
    assert any(t["drill"] == "spot" and t["worked"] is False for t in tried)
    T3 = M.mastery([], PIECE)
    assert "retried_failed_drill" in flags(PIECE, T3, None, B78, drill_res("drill", d), [], st, tried)
    dotted = dict(B78, drill={"type": "dotted"})
    assert "retried_failed_drill" not in flags(PIECE, T3, None, B78, drill_res("drill", dotted), [], st, tried)


def test_drill_never_resumes():
    d = dict(B78, drill={"type": "dotted"})
    path = [{"assignment": d, "score": 60}, {"assignment": d, "score": 62}]
    T3 = M.mastery([], PIECE)
    assert "drill_never_resumes" in flags(PIECE, T3, None, d, drill_res("drill", dict(B78, drill={"type": "back_chain", "notes": 4})), path)
    assert "drill_never_resumes" not in flags(PIECE, T3, None, d, drill_res("resume", B78, 100), path)


def test_failing_the_passage_again_after_a_drill_is_still_stuck():
    d = dict(B78, drill={"type": "spot", "at": 9.333})
    s = M.stuck([attempt(80), attempt(78), attempt(70, a=d), attempt(79)], PIECE)
    assert s and s["reason"] == ["repeated_fail"] and s["attempts"] == 3
    assert M.stuck([attempt(80), attempt(70, a=d), attempt(65, a=d)], PIECE)["attempts"] == 2   # stuck in the drill

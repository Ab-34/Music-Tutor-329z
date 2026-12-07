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

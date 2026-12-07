"""Synthetic takes for the scenario harness hit their score and keep mistakes in the requested chunks."""
import pytest

from eval.scenarios.synth_take import make_take
from tutor.lesson import rondo_piece
from tutor.mastery import chunk_of
from tutor.notes import load_midi
from tutor.tools.align import find_errors
from tutor.tutor_agent import assignment_target

PIECE = rondo_piece()
ASSIGNMENTS = [{"scope": "whole", "level": "full"}, {"scope": 0, "level": "beginner"},
               {"scope": 3, "level": "intermediate"}, {"scope": 3, "level": "full"}]


@pytest.mark.parametrize("a", ASSIGNMENTS)
@pytest.mark.parametrize("score", [35, 65, 88, 100])
def test_take_scores_about_the_requested_number(tmp_path, a, score):
    path, reached = make_take(PIECE, a, score, None, 0, tmp_path)
    assert abs(reached - score) <= 5
    assert path.exists()


def test_perfect_take_is_exactly_the_target(tmp_path):
    a = {"scope": 3, "level": "full"}
    path, reached = make_take(PIECE, a, 100, None, 0, tmp_path)
    tgt = assignment_target(PIECE, a).notes
    assert reached == 100 and [n.pitch for n in load_midi(path)] == [n.pitch for n in tgt]


def test_mistakes_stay_in_the_requested_chunk(tmp_path):
    a = {"scope": "whole", "level": "full"}
    path, reached = make_take(PIECE, a, 60, [3], 1, tmp_path)
    tgt = assignment_target(PIECE, a)
    errs = find_errors(tgt.notes, load_midi(path))
    assert errs and abs(reached - 60) <= 5
    assert {chunk_of(PIECE, tgt.to_piece_time(float(e["time"]))) for e in errs} == {3}


def test_takes_are_deterministic(tmp_path):
    a = {"scope": "whole", "level": "full"}
    p1, s1 = make_take(PIECE, a, 65, [1, 2], 7, tmp_path / "x")
    p2, s2 = make_take(PIECE, a, 65, [1, 2], 7, tmp_path / "y")
    assert p1.name == p2.name and s1 == s2 and p1.read_bytes() == p2.read_bytes()


def test_errors_outside_the_assignment_do_not_apply(tmp_path):
    assert make_take(PIECE, {"scope": 0, "level": "full"}, 60, [3], 0, tmp_path) is None


def test_wrong_at_forces_the_same_mistake(tmp_path):
    a = {"scope": 3, "level": "full"}
    for score in (80, 60):
        path, reached = make_take(PIECE, a, score, None, 0, tmp_path, wrong_at=[9.333])
        tgt = assignment_target(PIECE, a)
        errs = find_errors(tgt.notes, load_midi(path))
        assert abs(reached - score) <= 5
        assert any(e["type"] == "wrong_pitch" and e["pitch"] == 79
                   and abs(tgt.to_piece_time(e["time"]) - 9.333) < 0.05 for e in errs)

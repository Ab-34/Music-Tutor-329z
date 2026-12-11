"""Drill targets: the right notes, rhythm and piece-time mapping, and synthetic takes still work on them."""
import pytest

from eval.scenarios.synth_take import make_take
from tutor import mastery as M
from tutor.lesson import rondo_piece
from tutor.notes import load_midi
from tutor.tools.align import find_errors
from tutor.tutor_agent import assignment_target, describe_assignment

PIECE = rondo_piece()
B78 = {"scope": 3, "level": "full"}
WHOLE = {"scope": "whole", "level": "full"}
G5 = 9.333   # bar 7, beat 2


def drill(a, **d):
    return dict(a, drill=d)


def test_spot_is_the_trouble_note_and_two_either_side():
    t = assignment_target(PIECE, drill(B78, type="spot", at=G5))
    assert len(t.notes) == 5 and t.notes[0].onset == 0
    assert [round(x, 3) for x in t.piece_times] == [8.667, 9.0, 9.333, 9.667, 10.0]
    assert "bar 7, beat 2" in describe_assignment(PIECE, drill(B78, type="spot", at=G5))


def test_spot_on_the_whole_excerpt_stays_local():
    t = assignment_target(PIECE, drill(WHOLE, type="spot", at=G5))
    assert len(t.notes) == 5 and abs(t.to_piece_time(t.notes[2].onset) - G5) < 1e-3


@pytest.mark.parametrize("k,n", [(4, 4), (0, 7)])
def test_back_chain_takes_the_last_notes(k, n):
    t = assignment_target(PIECE, drill(B78, type="back_chain", notes=k))
    assert len(t.notes) == n and round(t.piece_times[-1], 3) == 11.0


def test_dotted_is_slow_and_long_short():
    base = assignment_target(PIECE, B78)
    for kind, frac in (("dotted", 0.75), ("reverse_dotted", 0.25)):
        t = assignment_target(PIECE, drill(B78, type=kind))
        assert len(t.notes) == len(base.notes) and round(PIECE.bpm / t.factor) == 60
        a, b, c = t.notes[0], t.notes[1], t.notes[2]
        assert (b.onset - a.onset) / (c.onset - a.onset) == pytest.approx(frac, abs=0.01)
        assert [t.to_piece_time(x.onset) for x in t.notes] == pytest.approx(
            [base.to_piece_time(x.onset) for x in base.notes], abs=1e-3)


def test_pause_before_adds_one_beat():
    base = assignment_target(PIECE, B78)
    t = assignment_target(PIECE, drill(B78, type="pause_before", at=G5))
    gap = lambda tg: tg.notes[2].onset - tg.notes[1].onset
    assert gap(t) - gap(base) == pytest.approx(PIECE.sec_per_beat)
    assert t.notes[1].onset == base.notes[1].onset


def test_invalid_drills():
    with pytest.raises(ValueError, match="drill type"):
        assignment_target(PIECE, drill(B78, type="juggle"))
    with pytest.raises(ValueError, match="trouble spot"):
        assignment_target(PIECE, drill(B78, type="spot"))
    with pytest.raises(ValueError, match="outside"):
        assignment_target(PIECE, drill({"scope": 0, "level": "full"}, type="spot", at=G5))


@pytest.mark.parametrize("d", [{"type": "dotted"}, {"type": "spot", "at": G5}, {"type": "back_chain", "notes": 4}])
def test_synthetic_takes_work_on_drills(tmp_path, d):
    a = drill(B78, **d)
    path, reached = make_take(PIECE, a, 60, None, 0, tmp_path)
    assert abs(reached - 60) <= 5 or len(assignment_target(PIECE, a).notes) <= 5   # tiny drills are coarse
    tgt = assignment_target(PIECE, a)
    errs = find_errors(tgt.notes, load_midi(path))
    assert {M.chunk_of(PIECE, tgt.to_piece_time(float(e["time"]))) for e in errs} <= {3}


def test_passing_a_drill_is_not_mastering_the_chunk():
    h = [{"assignment": drill(B78, type="spot", at=G5), "score": 100, "decision": "resume"}]
    assert not M.mastery(h, PIECE)[3]["mastered"]

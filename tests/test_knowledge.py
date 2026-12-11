"""Spot notes for technique tips: computed intervals and shapes, curated remarks, unverified fingering."""
from tutor.knowledge import interval_name, shape, spot_notes
from tutor.lesson import rondo_piece

PIECE = rondo_piece()


def test_interval_names():
    assert interval_name(64, 76) == "octave up"
    assert interval_name(79, 78) == "minor 2nd down"
    assert interval_name(60, 60).startswith("unison")


def test_turns_runs_and_leaps():
    assert shape([71, 69, 68, 69]) == ["turn around A4: B4 A4 G#4 A4"]
    assert "steps down: B5 A5 G5 F#5" in shape([83, 81, 79, 78])
    assert any(s.startswith("leap: E5 to B5") for s in shape([76, 83]))


def test_spot_notes_for_bar_1_and_bar_7():
    t = next(n.onset for n in PIECE.melody if PIECE.where(n.onset) == "Bar 1, beat 2")
    s1 = spot_notes(PIECE, t)
    assert any("turn around C5" in x for x in s1["shape"]) and s1["fast_run"]
    s7 = spot_notes(PIECE, 9.333)
    assert s7["where"] == "Bar 7, beat 2" and s7["note"] == "G5"
    assert "G5 → F#5: minor 2nd down" in s7["intervals"]
    assert s7["bar_notes"]["remark"] and s7["bar_notes"]["verified"] is False and s7["bar_notes"]["fingering"] is None

"""Turning browser key events into notes (no browser needed)."""
from gui.keyboard import MIN_LEN, to_notes


def test_sorted_rebased_and_min_length():
    n = to_notes([[64, 1.5, 1.9], [60, 1.0, 1.0], [62, 1.2, 1.4]])
    assert [x.pitch for x in n] == [60, 62, 64]
    assert n[0].onset == 0 and abs(n[1].onset - 0.2) < 1e-9
    assert abs((n[0].offset - n[0].onset) - MIN_LEN) < 1e-9          # zero-length tap stretched


def test_overlapping_notes_kept_and_junk_dropped():
    n = to_notes([[60, 0.0, 0.5], [64, 0.1, 0.4], [200, 0.2, 0.3], [62, -1, 0.1]])
    assert [x.pitch for x in n] == [60, 64]


def test_empty():
    assert to_notes([]) == [] and to_notes(None) == []

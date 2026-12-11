"""Keyboard-take scoring: pitch by sequence alignment, timing against the local tempo."""
import json
from pathlib import Path

from gui.keyboard import to_notes
from tutor import rubric
from tutor.notes import Note
from tutor.songs import piece_by_name
from tutor.tools.align_keys import find_errors_keys
from tutor.tutor_agent import assignment_target

REF = [Note(60 + (i % 5), i * 0.5, i * 0.5 + 0.4) for i in range(16)]


def drifted(notes, wander=0.2):
    """Tempo that wanders smoothly by +-wander (speeds up, then slows down), as human playing does."""
    import math
    out, t = [], 0.0
    for i, n in enumerate(notes):
        out.append(Note(n.pitch, t, t + 0.3))
        t += 0.5 * (1 + wander * math.sin(i / 3))
    return out


def test_drifting_tempo_with_right_pitches_has_no_errors():
    errs, info = find_errors_keys(REF, drifted(REF), beat_s=0.5)
    assert errs == []
    assert info["tempo_ratio"] is not None


def test_wrong_missed_and_extra_are_found():
    perf = drifted(REF)
    perf[3] = Note(70, perf[3].onset, perf[3].offset)        # wrong
    del perf[8]                                              # missed
    perf.insert(12, Note(75, perf[11].onset + 0.1, perf[11].onset + 0.2))   # extra
    errs, _ = find_errors_keys(REF, perf, beat_s=0.5)
    kinds = sorted(e["type"] for e in errs if e["type"] != "timing")
    assert kinds == ["extra", "missed", "wrong_pitch"]
    assert next(e for e in errs if e["type"] == "wrong_pitch")["time"] == REF[3].onset
    assert next(e for e in errs if e["type"] == "missed")["time"] == REF[8].onset


def test_one_late_note_is_a_timing_error():
    perf = [Note(n.pitch, n.onset, n.offset) for n in REF]
    perf[6] = Note(perf[6].pitch, perf[6].onset + 0.3, perf[6].offset + 0.3)
    errs, _ = find_errors_keys(REF, perf, beat_s=0.5)
    assert [(e["type"], e["time"]) for e in errs] == [("timing", REF[6].onset)]


def test_empty_takes():
    assert [e["type"] for e in find_errors_keys(REF[:2], [], 0.5)[0]] == ["missed", "missed"]
    assert [e["type"] for e in find_errors_keys([], REF[:1], 0.5)[0]] == ["extra"]


def test_human_study_takes_are_no_longer_missed_plus_extra():
    """The study's keyboard takes (all pitches right) scored 35 with the old aligner; drift made notes 'missed'."""
    takes = json.loads((Path(__file__).parent / "data" / "keyboard_takes.json").read_text())
    for k, t in enumerate(takes):
        p = piece_by_name(t["piece"])
        tgt = assignment_target(p, t["assignment"])
        notes = to_notes(t["notes"])
        errs, _ = find_errors_keys(tgt.notes, notes, p.sec_per_beat * tgt.factor)
        assert not [e for e in errs if e["type"] in ("missed", "wrong_pitch")], k
        assert sum(e["type"] == "extra" for e in errs) <= 1          # take 0 really has a doubled key
        if k > 0:
            assert rubric.score(tgt.notes, errs, notes).total >= 80, k

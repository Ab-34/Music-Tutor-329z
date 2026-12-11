"""Songs for the human study, and the Rondo prompts staying byte-identical while the tutor is generalized."""
import json
from pathlib import Path

from tutor import tutor_agent as T
from tutor.lesson import rondo_piece

SNAP = json.loads((Path(__file__).parent / "data" / "rondo_prompts.json").read_text())


def test_rondo_prompts_unchanged():
    from eval.sim import prompts as SP
    from eval.sim.prompt_v2 import SYSTEM_V2
    p = rondo_piece()
    assert T.system_for(p) == SNAP["SYSTEM"] == T.SYSTEM
    assert json.loads(json.dumps(T.oai_tools(p))) == SNAP["OAI_TOOLS"]
    assert SYSTEM_V2 == SNAP["SYSTEM_V2"]
    assert SP.single_system(p) == SNAP["SINGLE_SYSTEM"] == SP.SINGLE_SYSTEM
    assert SP.parser_system(p) == SNAP["PARSER_SYSTEM"] == SP.PARSER_SYSTEM
    assert SP.WORKFLOW_SYSTEM == SNAP["WORKFLOW_SYSTEM"] and SP.PLAN_SYSTEM == SNAP["PLAN_SYSTEM"]
    for k, v in SNAP["describe"].items():
        assert T.describe_assignment(p, json.loads(k)) == v


def test_rondo_targets_unchanged():
    p = rondo_piece()
    for k, v in SNAP["targets"].items():
        s, lv = k.split("|")
        a = {"scope": "whole" if s == "whole" else int(s), "level": lv}
        assert [[n.pitch, round(n.onset, 6), round(n.offset, 6)] for n in T.assignment_target(p, a).notes] == v
    d = T.assignment_target(p, {"scope": 1, "level": "full", "drill": {"type": "dotted"}}).notes
    assert [[n.pitch, round(n.onset, 6), round(n.offset, 6)] for n in d] == SNAP["dotted"]


import pytest

from tutor import songs as S


@pytest.mark.parametrize("piece", list(S.PIECES.values()), ids=list(S.PIECES))
def test_each_half_is_playable_and_tutorable(piece):
    from eval.sim import prompts as SP
    from tutor import rubric
    from tutor.lesson import chunks
    from tutor.tools.align import find_errors
    assert all(S.LOW <= n.pitch <= S.HIGH for n in piece.melody)
    assert 4 <= piece.n_bars <= 8 and len(chunks(piece)) >= 2
    for scope in ["whole"] + list(range(len(chunks(piece)))):
        for lv in T.LEVELS:
            t = T.assignment_target(piece, {"scope": scope, "level": lv})
            assert t.notes and rubric.score(t.notes, find_errors(t.notes, t.notes)).total == 100
    assert piece.intro in T.system_for(piece) and f"0-{len(chunks(piece)) - 1}" in T.system_for(piece)
    assert piece.intro in SP.single_system(piece) and "{current_level}" in SP.parser_system(piece)
    assert "Rondo" not in T.describe_assignment(piece, {"scope": "whole", "level": "full"}) or "Rondo" in piece.name


def test_midi_names_and_shift():
    assert S.midi("C4") == 60 and S.midi("F#4") == 66 and S.midi("Bb3") == 58
    assert S.best_shift([67, 79]) in range(-7, -1)                   # G4-G5 must come down to fit C4-F5
    with pytest.raises(ValueError):
        S.best_shift([60, 90])


def test_curated_remarks_only_for_the_rondo():
    from tutor.knowledge import spot_notes
    assert spot_notes(S.piece_by_name("Ode to Joy (part 1)"), 1.0)["bar_notes"] == {}

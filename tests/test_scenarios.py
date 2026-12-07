"""The scenario tree runner, driven by a stub agent (no LLM)."""
import json

import pytest

from eval.scenarios import run as R
from eval.scenarios.synth_take import realized_score
from tutor.lesson import rondo_piece
from tutor.notes import load_midi
from tutor.tools import memory
from tutor.tutor_agent import assignment_target

PIECE = rondo_piece()


def stub_turn(calls):
    """A deterministic fake tutor: pass -> next chunk (or whole), fail -> chunk 0 beginner, else repeat."""
    def turn(learner, take, piece, memory_root):
        calls.append(take)
        prog = memory.read_progress(learner, piece.name, root=memory_root)
        a = prog.get("assignment") or {"scope": "whole", "level": "full"}
        score = realized_score(assignment_target(piece, a).notes, load_midi(take))
        if score >= 85:
            dec, nxt = "next_chunk", ({"scope": "whole", "level": "full"} if a["scope"] in ("whole", 3)
                                      else {"scope": int(a["scope"]) + 1, "level": "full"})
        elif score < 50:
            dec, nxt = "beginner_lesson", {"scope": 0, "level": "beginner"}
        else:
            dec, nxt = "repeat", a
        prog.setdefault("history", []).append({"assignment": a, "score": score, "decision": dec,
                                               "next_assignment": nxt})
        prog["assignment"] = nxt
        memory.write_progress(learner, piece.name, prog, root=memory_root)
        return {"decision": dec, "next_assignment": nxt, "rubric": {"total": score}, "mistakes": [],
                "reason": "stub", "feedback": "stub", "usage": {"cost_usd": 0.01}}
    return turn


def scenario(**kw):
    sc = {"name": "t", "start": "all_chunks_mastered", "depth": 2, "max_nodes": 50, "seed": 0,
          "outcomes": {"pass": {"score": 100}, "shaky": {"score": 65}, "fail": {"score": 35}}}
    sc.update(kw)
    return sc


def test_tree_has_every_outcome_sequence(tmp_path):
    calls = []
    tree = R.run(scenario(), tmp_path, turn=stub_turn(calls), piece=PIECE, log=lambda *a: None)
    assert len(tree["nodes"]) == 3 + 9
    assert {tuple(x["path"]) for x in tree["nodes"] if len(x["path"]) == 2} == \
        {(a, b) for a in ("pass", "shaky", "fail") for b in ("pass", "shaky", "fail")}
    saved = json.loads((tmp_path / "tree.json").read_text())
    assert len(saved["nodes"]) == 12 and (tmp_path / "summary.md").exists()
    node = saved["nodes"][0]
    for k in ("id", "parent", "path", "outcome", "assignment", "take_score", "decision", "next_assignment",
              "reason", "feedback", "rubric", "mastery_before", "flags", "cost"):
        assert k in node


def test_branches_do_not_share_memory(tmp_path):
    tree = R.run(scenario(depth=1), tmp_path, turn=stub_turn([]), piece=PIECE, log=lambda *a: None)
    nxt = {x["outcome"]: memory.read_progress("sim", PIECE.name, root=tmp_path / "nodes" / x["id"] / "memory")["assignment"]
           for x in tree["nodes"]}
    assert nxt["fail"] == {"scope": 0, "level": "beginner"} and nxt["shaky"] == {"scope": "whole", "level": "full"}
    root = memory.read_progress("sim", PIECE.name, root=tmp_path / "nodes" / "root" / "memory")
    assert len(root["history"]) == 13           # the preset, untouched by any branch


def test_flags_mark_the_stub_restarting_from_chunk_0(tmp_path):
    tree = R.run(scenario(depth=1), tmp_path, turn=stub_turn([]), piece=PIECE, log=lambda *a: None)
    fail = next(x for x in tree["nodes"] if x["outcome"] == "fail")
    assert {"relearn_mastered", "regressed_to_start"} <= set(fail["flags"])
    assert "regressed_to_start" in (tmp_path / "summary.md").read_text()


def test_max_nodes_and_inapplicable_outcomes(tmp_path):
    sc = scenario(start="stuck_on_chunk_3", depth=1,
                  outcomes={"slip_1_2": {"score": 60, "errors_in": [0]}, "pass": {"score": 100}})
    tree = R.run(sc, tmp_path / "a", turn=stub_turn([]), piece=PIECE, log=lambda *a: None)
    assert [x["outcome"] for x in tree["nodes"]] == ["pass"]     # bars 1-2 aren't in a chunk 3 assignment
    tree = R.run(scenario(max_nodes=4), tmp_path / "b", turn=stub_turn([]), piece=PIECE, log=lambda *a: None)
    assert len(tree["nodes"]) == 4 and "max_nodes" in tree["stopped"]


def test_dedup_reuses_a_node(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(R, "_memory_hash", lambda folder: "same")   # every parent looks identical
    tree = R.run(scenario(depth=2), tmp_path, turn=stub_turn(calls), piece=PIECE, log=lambda *a: None)
    assert len(calls) == 3 and sum(1 for x in tree["nodes"] if x.get("dedup_of")) == 9


def test_cli_cancels_without_confirmation(tmp_path, monkeypatch, capsys):
    f = tmp_path / "s.json"
    f.write_text(json.dumps(scenario()))
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    monkeypatch.setattr(R, "run", lambda *a, **k: pytest.fail("should not run"))
    with pytest.raises(SystemExit):
        R.main([str(f)])
    assert "up to 12 agent turns" in capsys.readouterr().out

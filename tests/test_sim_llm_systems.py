"""Workflow, single-LLM and agent systems with stubbed LLM calls (no network)."""
import json

import pytest

from eval.sim import policies as P
from eval.sim.learner import FeedbackLearner
from eval.sim.run import run_lesson
from tutor.lesson import rondo_piece
from tutor.tutor_agent import assignment_target

PIECE = rondo_piece()
W = {"scope": "whole", "level": "full"}


def ctx(a=W, new_session=False, session=0):
    L = FeedbackLearner("intermediate", 0)
    tgt = assignment_target(PIECE, a)
    take, errs = L.play(a, tgt)
    return P.Ctx(PIECE, a, tgt, take, None, session, new_session, 0, L, errs, [])


def fake_chat(replies):
    calls = []

    def chat(messages, **kw):
        calls.append({"messages": messages, **kw})
        return {"choices": [{"message": {"content": replies[len(calls) - 1]}}], "cost_usd": 0.01, "cached": False}
    return chat, calls


def test_piece_time_of_matches_bar_beat():
    for bar, beat in [(1, 1), (3, 2), (7, 2)]:
        assert PIECE.bar_beat(P.piece_time_of(PIECE, bar, beat) + 1e-3) == (bar, beat)


def test_parse_action_good():
    a = P.parse_action(ctx(), {"next_scope": "1", "next_level": "intermediate", "drill_type": "spot",
                               "drill_bar": 3, "drill_beat": 1, "mistakes": [{"bar": 3, "beat": 1}],
                               "tip_kind": "pattern", "done": False})
    assert a.next_assignment["scope"] == 1 and a.next_assignment["drill"]["type"] == "spot"
    assert a.flagged == [round(P.piece_time_of(PIECE, 3, 1), 3)] and a.tip_kind == "pattern" and a.error is None


@pytest.mark.parametrize("bad", [
    {"next_scope": "9", "next_level": "full"},                      # no such chunk
    {"next_scope": "whole", "next_level": "presto"},                # no such level
    {"next_scope": "1", "next_level": "full", "drill_type": "spot", "drill_bar": None},   # spot without a spot
    {"next_scope": "1", "next_level": "full", "drill_type": "juggle"},
])
def test_parse_action_bad_falls_back_to_repeat(bad):
    c = ctx()
    a = P.parse_action(c, dict({"mistakes": [], "tip_kind": "x", "done": False}, **bad))
    assert a.next_assignment == c.assignment and a.error and a.tip_kind == "note_names"


def test_single_llm_two_calls_and_raw_notes(monkeypatch):
    parsed = {"next_scope": "0", "next_level": "beginner", "drill_type": None, "drill_bar": None, "drill_beat": None,
              "mistakes": [{"bar": 1, "beat": 2}], "tip_kind": "note_names", "done": False}
    chat, calls = fake_chat(["Bar 1, beat 2: you played C6, it's A5. Let's take bars 1-2 slowly.", json.dumps(parsed)])
    monkeypatch.setattr("tutor.llm.chat", chat)
    a = P.SingleLLMTutor().decide(ctx(new_session=True, session=1))
    assert len(calls) == 2 and calls[1]["model"] == P.PARSER_MODEL
    user = calls[0]["messages"][1]["content"]
    assert "new practice session" in user and "bar 1 beat" in user and "@" in user   # score with bars, raw take
    assert "candidates" not in user and "mistake" not in user.lower()                # no alignment given
    assert a.next_assignment == {"scope": 0, "level": "beginner"} and a.cost_usd == 0.02


def test_workflow_keeps_rules_decision(monkeypatch):
    chat, calls = fake_chat(['{"feedback": "Nice try. Bar 3, beat 1 ...", "tip_kind": "interval"}'])
    monkeypatch.setattr("tutor.llm.chat", chat)
    c = ctx()
    a = P.WorkflowTutor().decide(c)
    r = P.RulesTutor().decide(c)
    assert a.next_assignment == r.next_assignment and a.flagged == r.flagged
    assert a.tip_kind == "interval" and a.feedback.startswith("Nice try")


def test_agent_tutor_maps_result(monkeypatch, tmp_path):
    seen = {}

    def fake_turn(learner, rec, piece, **kw):
        seen.update(kw)
        return {"decision": "beginner_lesson", "next_assignment": {"scope": 0, "level": "beginner"},
                "mistakes": [{"time": 1.0, "type": "missed"}], "tip_kind": "note_names", "feedback": "f",
                "reason": "r", "usage": {"cost_usd": 0.05}, "rubric": {"total": 30}, "trace": []}
    monkeypatch.setattr("tutor.tutor_agent.run_tutor_turn", fake_turn)
    t = P.AgentTutor(5, root=tmp_path)
    t.start("x")
    c = ctx(new_session=True, session=2)
    a = t.decide(c)
    assert seen["memory_window"] == 5 and "new practice session" in seen["intro_note"]
    assert a.flagged == [round(c.target.to_piece_time(1.0), 3)] and a.cost_usd == 0.05
    assert a.next_assignment == {"scope": 0, "level": "beginner"}


def test_agent_failure_repeats(monkeypatch, tmp_path):
    monkeypatch.setattr("tutor.tutor_agent.run_tutor_turn",
                        lambda *a, **k: {"error": "did not finish", "decision": None, "usage": {"cost_usd": 0.1}})
    t = P.AgentTutor(None, root=tmp_path)
    t.start("y")
    c = ctx()
    a = t.decide(c)
    assert a.next_assignment == c.assignment and a.error


def test_runner_survives_a_crashing_system(tmp_path):
    class Boom:
        def decide(self, ctx):
            raise RuntimeError("boom")
    res = run_lesson("boom", "intermediate", 0, root=tmp_path, sessions=1, per_session=2, system=Boom())
    assert all(r["action"]["error"] for r in res["rows"]) and res["summary"]["fallbacks"] == 2


def test_llm_plan_calls_once_and_follows_the_plan(monkeypatch, tmp_path):
    plan = {"plan": [{"scope": "0", "level": "beginner"}, {"scope": "9", "level": "full"},       # bad chunk
                     {"scope": "1", "level": "full", "drill_type": "dotted"}], "feedback": "hi"}
    chat, calls = fake_chat([json.dumps(plan)])
    monkeypatch.setattr("tutor.llm.chat", chat)
    res = run_lesson("llm_plan", "intermediate", 0, root=tmp_path, sessions=2, per_session=4)
    rows = res["rows"]
    assert len(calls) == 1
    nxt = [r["action"]["next_assignment"] for r in rows]
    assert nxt[0] == {"scope": 0, "level": "beginner"}
    assert nxt[1] == {"scope": 0, "level": "beginner"}                     # invalid step repeats the last valid
    assert nxt[2] == {"scope": 1, "level": "full", "drill": {"type": "dotted"}}
    assert len(rows) == 4 and rows[-1]["action"]["declared_done"]          # plan of 3 steps, then it ends
    assert rows[0]["action"]["error"] and "step 3" in rows[0]["action"]["error"]

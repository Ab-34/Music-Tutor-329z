"""The studio agent with a scripted fake LLM, the fallback rules, and memory."""
import json

import pytest

from tutor import llm
from tutor.songs import piece_by_name
from tutor.studio import fallback, store
from tutor.studio.agent import propose
from tutor.studio.state import studio_target
from tutor.tools import memory

P = piece_by_name("Twinkle Twinkle Little Star (part 1)")


@pytest.fixture(autouse=True)
def tmp_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "ROOT", tmp_path / "memory")


def scripted(steps):
    seen = []

    def chat(messages, **kw):
        assert kw["tag"] == "studio"
        seen.append(messages)
        calls = [{"id": f"c{len(seen)}_{j}", "type": "function",
                  "function": {"name": n, "arguments": json.dumps(a)}} for j, (n, a) in enumerate(steps[len(seen) - 1])]
        return {"choices": [{"message": {"content": "", "tool_calls": calls}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "cost_usd": 0.001, "cached": False}
    return chat, seen


def take_with_mistake():
    data = store.load("me", P)
    tgt = studio_target(P, data["state"])
    notes = list(tgt.notes)
    del notes[5]
    return data, store.analyze_take(P, data["state"], notes)


def test_agent_reads_tools_and_proposes(monkeypatch):
    data, a = take_with_mistake()
    assert a["score"] < 100 and any(m["type"] == "missed" for m in a["mistakes"])
    chat, seen = scripted([
        [("get_state", {}), ("get_take_analysis", {}), ("get_learner_history", {})],
        [("preview_action", {"action": "slow_down", "params": {"percent": 15}})],
        [("propose_action", {"action": "slow_down", "params": {"percent": 15}, "message": "You said too fast.",
                             "reason": "they asked", "predicted_pick": "slow_down"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    p = propose("me", P, data, text="too fast", analysis=a)
    assert p["action"] == "slow_down" and not p["fallback"] and p["predicted_pick"] == "slow_down"
    tool_out = [m for m in seen[1] if m["role"] == "tool"]
    assert "too fast" in tool_out[1]["content"]


def test_bad_params_are_reported_back_and_can_be_fixed(monkeypatch):
    data, a = take_with_mistake()
    chat, seen = scripted([
        [("propose_action", {"action": "tips", "params": {}, "message": "m", "reason": "r", "predicted_pick": "tips"})],
        [("propose_action", {"action": "tips", "params": {"tips": [{"where": "Bar 2", "text": "look ahead"}]},
                             "message": "m", "reason": "r", "predicted_pick": "tips"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    p = propose("me", P, data, text="any tips?", analysis=a)
    assert "ERROR" in [m for m in seen[1] if m["role"] == "tool"][0]["content"]
    assert p["action"] == "tips" and p["tips"][0]["text"] == "look ahead"


def test_llm_failure_falls_back_to_rules(monkeypatch):
    def boom(*a, **k):
        raise llm.BudgetExceeded("cap")
    monkeypatch.setattr(llm, "chat", boom)
    data = store.load("me", P)
    p = propose("me", P, data, text="this is too fast")
    assert p["fallback"] and p["action"] == "slow_down" and "BudgetExceeded" in p["fallback_reason"]


@pytest.mark.parametrize("text,action", [
    ("too fast", "slow_down"), ("which finger do I use?", "fingers"), ("sounds boring", "backing"),
    ("any tips?", "tips"), ("too many notes", "simplify"), ("I keep getting lost", "chunk"),
    ("I've got this", "speed_up")])
def test_fallback_keywords(text, action):
    assert fallback.propose(P, store.load("x", P)["state"], text)["action"] == action


def test_fallback_uses_the_score_without_text():
    data, a = take_with_mistake()
    p = fallback.propose(P, data["state"], "", a)
    assert p["action"] in ("chunk", "slow_down")


def test_decide_logs_override_and_saves_state():
    data, a = take_with_mistake()
    p = fallback.propose(P, data["state"], "too fast", a)
    data["pending"] = {"text": "too fast", "take": store.take_summary(a), "analysis": a, "proposal": p}
    from tutor.studio import actions as A
    new = A.apply(P, data["state"], "fingers", {"on": True})
    turn = store.decide("me", P, data, {"action": "fingers", "params": {"on": True}}, new)
    assert turn["override"] and turn["predicted_pick"] == "slow_down"
    again = store.load("me", P)
    assert again["state"]["fingers"] and len(again["turns"]) == 1 and again["pending"] is None
    assert store.history_for_mastery(P, again["turns"])[0]["score"] == a["score"]

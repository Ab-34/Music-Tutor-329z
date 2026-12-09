"""Q5 labeling items and the labeling page (no network)."""
import json

from eval.sim import label_items as LI


def fake(n=26):
    scen = [{"id": f"S{i:02d}", "situation": "partway", "level": "intermediate", "seed": 0, "attempt": 3,
             "session": 0, "new_session": False, "assignment": {"scope": "whole", "level": "full"}, "take_score": 60,
             "true_score": 55.0, "true_errors": [{"type": "missed", "time": 1.0, "pitch": 72, "melody_idx": 3}],
             "target": [[72, 0.0, 0.3], [74, 0.3, 0.6]], "take": [[74, 0.3, 0.6]], "history": []}
            for i in range(1, n + 1)]
    act = lambda nxt, fb: {"next_assignment": nxt, "feedback": fb, "declared_done": False, "flagged": [1.0],
                           "tip_kind": "note_names"}
    resp = {s["id"]: {
        "agent_mall": {"shared_action": "smaller_passage", "action": act({"scope": 0, "level": "beginner"}, "a")},
        "rules": {"shared_action": "slow_down", "action": act({"scope": "whole", "level": "intermediate"}, "r")},
        "workflow": {"shared_action": "slow_down", "action": act({"scope": "whole", "level": "intermediate"}, "w")},
        "single_llm": {"shared_action": "repeat", "action": act({"scope": "whole", "level": "full"}, "s")},
    } for s in scen}
    return scen, resp


def test_items_counts_and_repeat_spacing():
    scen, resp = fake()
    items = LI.build_items(scen, resp)
    kinds = [it["item"].split(":")[0] for it in items]
    assert kinds.count("scen") == 26 and kinds.count("repeat") == 4 and kinds.count("pair") == 5
    for i, it in enumerate(items):
        if it["item"].startswith("repeat:"):
            first = next(j for j, x in enumerate(items) if x["item"] == it["repeat_of"])
            assert i - first >= 8
    assert items == LI.build_items(scen, resp)                       # fixed order


def test_decisions_group_identical_choices():
    _, resp = fake()
    d = LI.decisions(resp["S01"])
    assert len(d) == 3
    assert sorted(next(x for x in d if x["shared_action"] == "slow_down")["systems"]) == ["rules", "workflow"]


def test_remaining_resumes(tmp_path):
    scen, resp = fake()
    items = LI.build_items(scen, resp)
    p = tmp_path / "l.jsonl"
    LI.save_label({"item": items[0]["item"]}, p)
    assert LI.remaining(items, LI.load_labels(p))[0] == items[1]


def test_label_page_saves_and_resumes(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from gui import sources
    scen, resp = fake()
    d = tmp_path / "scen"
    d.mkdir()
    (d / "scenarios.json").write_text(json.dumps(scen))
    (d / "responses.jsonl").write_text("\n".join(json.dumps({"scenario": sid, "system": s, **r})
                                                 for sid, by in resp.items() for s, r in by.items()))
    labels = tmp_path / "labels.jsonl"
    monkeypatch.setenv("TUTOR_SCENARIOS_DIR", str(d))
    monkeypatch.setenv("TUTOR_LABELS", str(labels))
    at = AppTest.from_file(str(sources.ROOT / "gui/views/label.py"), default_timeout=30).run()
    assert not at.exception, at.exception
    first = LI.build_items(scen, resp)[0]["item"]
    at.radio(key=f"own:{first}").set_value("smaller_passage").run()
    at.checkbox(key=f"ok:{first}:0").check().run()
    at.button(key=f"save:{first}").click().run()
    assert not at.exception, at.exception
    rows = LI.load_labels(labels)
    assert rows[0]["item"] == first and rows[0]["own_action"] == "smaller_passage"
    assert any(a["ok"] for a in rows[0]["acceptable"])
    at2 = AppTest.from_file(str(sources.ROOT / "gui/views/label.py"), default_timeout=30).run()
    second = LI.build_items(scen, resp)[1]["item"]
    assert at2.radio(key=f"own:{second}") is not None

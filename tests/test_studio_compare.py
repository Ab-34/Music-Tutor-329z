"""Simple-LLM tutor, the two tracks, self-ratings and the compare page."""
import pytest

from tutor import llm
from tutor.songs import piece_by_name
from tutor.studio import store
from tutor.studio.simple import build_messages, simple_feedback
from tutor.studio.state import default_state, studio_target

P = piece_by_name("Ode to Joy (part 1)")


def test_simple_prompt_has_target_played_and_text_but_no_scores():
    s = default_state(P)
    notes = studio_target(P, s).notes[:5]
    msgs = build_messages(P, s, notes, "bar 2 is hard")
    u = msgs[1]["content"]
    assert "Bar 1:" in u and "E4 at 0.00s" in u and "bar 2 is hard" in u
    assert "score" not in u.lower() and "mistake" not in u.lower()


def test_simple_feedback_one_call_no_tools(monkeypatch):
    seen = []

    def chat(messages, **kw):
        seen.append(kw)
        return {"choices": [{"message": {"content": "Nice! Bar 2: F4 not E4."}}], "cost_usd": 0.001, "cached": False}
    monkeypatch.setattr(llm, "chat", chat)
    r = simple_feedback(P, default_state(P), studio_target(P, default_state(P)).notes)
    assert r["feedback"].startswith("Nice") and not r["fallback"]
    assert len(seen) == 1 and not seen[0].get("tools") and seen[0]["tag"] == "studio_simple"


def test_simple_feedback_falls_back(monkeypatch):
    monkeypatch.setattr(llm, "chat", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down")))
    assert simple_feedback(P, default_state(P), [])["fallback"]


def test_tracks_are_separate_and_ratings_logged(tmp_path):
    for mode, score_notes in (("agent", 15), ("simple", 10)):
        name = store.track_name("me", mode)
        d = store.load(name, P, tmp_path)
        t = studio_target(P, store.test_state(P))
        a = store.analyze_take(P, store.test_state(P), t.notes[:score_notes])
        i = store.log_take(name, P, d, "test", a, mode, root=tmp_path)
        assert store.unrated(d) == i
        store.rate_take(name, P, d, i, 7, tmp_path)
        assert store.unrated(d) is None
    tr = {t["mode"]: t for t in store.tracks("me", tmp_path)}
    assert set(tr) == {"agent", "simple"}
    assert tr["agent"]["takes"][0]["score"] > tr["simple"]["takes"][0]["score"]
    assert tr["simple"]["takes"][0]["rating"] == 7


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("TUTOR_STUDIO_ROOT", str(tmp_path))
    monkeypatch.setenv("TUTOR_STUDIO_FAKE", "1")
    return tmp_path


def _app(page):
    from streamlit.testing.v1 import AppTest
    from gui import sources
    return AppTest.from_file(str(sources.ROOT / f"gui/views/{page}.py"), default_timeout=60)


def _md(at):
    return " ".join(str(e.value) for e in at.markdown)


def _take(at, state):
    p = piece_by_name(at.selectbox(key="studio_piece").value)
    t = studio_target(p, state(p))
    at.session_state["_inject_take"] = {"notes": [[n.pitch, n.onset, n.offset] for n in t.notes[:-2]],
                                        "duration_s": 5, "nonce": 1}


def test_simple_mode_rate_first_then_feedback(env):
    at = _app("studio").run()
    at.radio(key="studio_mode").set_value("simple")
    at = at.run()
    _take(at, default_state)
    at = at.run()
    assert not at.exception
    assert "How much do you feel your understanding" in _md(at) and "Tutor" not in [e.value for e in at.markdown][-1:]
    at.radio(key=[r.key for r in at.radio if r.key.startswith("studio_rate:")][0]).set_value(6)
    at.button(key="studio_rate_save").click()
    at = at.run()
    assert not at.exception
    assert "🧑‍🏫 Tutor" in _md(at) and "couldn't be reached" in _md(at)
    assert not [b for b in at.button if b.key and b.key.startswith("studio_ov:")]      # no actions


def test_test_take_and_compare_page(env):
    at = _app("studio").run()
    at.radio(key="studio_kind").set_value("test")
    at = at.run()
    _take(at, store.test_state)
    at = at.run()
    at.radio(key=[r.key for r in at.radio if r.key.startswith("studio_rate:")][0]).set_value(8)
    at.button(key="studio_rate_save").click()
    at = at.run()
    assert not at.exception and "Last test take" in _md(at)
    cmp = _app("compare").run()
    assert not cmp.exception
    assert cmp.dataframe and cmp.dataframe[0].value["test takes"].tolist() == [1]

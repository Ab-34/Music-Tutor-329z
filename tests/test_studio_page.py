"""The practice studio page through Streamlit's AppTest, with the rule-based tutor."""
import pytest


@pytest.fixture
def app(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from gui import sources
    monkeypatch.setenv("TUTOR_STUDIO_ROOT", str(tmp_path))
    monkeypatch.setenv("TUTOR_STUDIO_FAKE", "1")
    return AppTest.from_file(str(sources.ROOT / "gui/views/studio.py"), default_timeout=60)


def _md(at):
    return " ".join(str(e.value) for e in at.markdown)


def test_take_gets_a_proposal_and_accept_changes_the_state(app):
    from tutor.songs import piece_by_name
    from tutor.studio.state import default_state, studio_target
    at = app.run()
    assert not at.exception
    p = piece_by_name(at.selectbox(key="studio_piece").value)
    t = studio_target(p, default_state(p))
    at.session_state["_inject_take"] = {"notes": [[n.pitch, n.onset, n.offset] for n in t.notes[:-3]],
                                        "duration_s": 5, "nonce": 1}
    at.text_area(key="studio_fb").input("too fast for me")
    at = at.run()
    assert not at.exception
    assert "How much do you feel your understanding" in _md(at) and "Your take" not in _md(at)   # rate before results
    at.radio(key=[r.key for r in at.radio if r.key.startswith("studio_rate:")][0]).set_value(5)
    at.button(key="studio_rate_save").click()
    at = at.run()
    assert "Your take" in _md(at) and "Slow down" in _md(at)
    at.button(key="studio_accept").click()
    at = at.run()
    assert not at.exception
    assert "History (1 decisions)" in [e.label for e in at.expander]


def test_override_and_text_only(app):
    at = app.run()
    at.text_area(key="studio_fb").input("which finger?")
    at.button(key="studio_ask").click()
    at = at.run()
    assert "Show fingers" in _md(at)
    at.button(key="studio_ov:backing").click()
    at = at.run()
    assert not at.exception
    assert "guitar" in _md(at)

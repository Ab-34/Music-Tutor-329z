"""Human-study state, schedule, blinding, takes and tutors (no network)."""
import pytest

from eval.human import study as H
from eval.human import tutors as TU
from tutor.songs import SONGS, piece_by_name
from tutor.tutor_agent import assignment_target


def test_schedule_alternates_and_balances():
    for seed in range(20):
        mapping, ss = H.schedule(seed)
        assert sorted(mapping.values()) == ["agent", "single_llm"] and len(ss) == 10
        firsts = [s["tutor"] for s in ss if s["half"] == 1]
        assert all(a != b for a, b in zip(firsts, firsts[1:]))             # alternates song to song
        for song in SONGS:
            pair = [s["tutor"] for s in ss if s["song"] == song.key]
            assert sorted(pair) == ["A", "B"]                               # each song: one half each


def test_create_load_and_takes(tmp_path):
    st = H.Study.create("Tester", seed=1, root=tmp_path)
    with pytest.raises(FileExistsError):
        H.Study.create("Tester", root=tmp_path)
    s = st.current()
    assert s["id"] == "S01" and st.progress("S01")["phase"] == "listen"
    tgt = assignment_target(piece_by_name(s["piece"]), H.WHOLE)
    ev = st.record_take("S01", "first", tgt.notes, H.WHOLE, 9.0)
    assert ev["score"] == 100 and st.progress("S01")["practice_s"] == 0
    st.record_take("S01", "practice", tgt.notes[:-2], H.WHOLE, 30.0)
    assert st.progress("S01")["practice_s"] == 30.0 and st.time_left("S01") == H.PRACTICE_S - 30
    again = H.Study.load("Tester", root=tmp_path)
    assert again.progress("S01")["practice_s"] == 30.0 and len([e for e in again.events() if e["kind"] == "take"]) == 2
    assert (tmp_path / "tester" / "takes").exists()


def test_retention_unlocks_after_12h(tmp_path):
    st = H.Study.create("R", seed=2, root=tmp_path)
    for s in st.state["sessions"]:
        st.set_phase(s["id"], "done")
    t = st.state["last_done"]
    assert not st.retention_open(now=t + 3600) and st.retention_open(now=t + 13 * 3600)


def test_padding_and_fallback(monkeypatch):
    slept = []

    class Boom(TU._Padded):
        def __init__(self):
            self.piece = piece_by_name("Ode to Joy (part 1)")
            self.sleep = slept.append

        def _respond(self, *a):
            raise RuntimeError("no network")
    r = Boom().respond("x.mid", [], H.WHOLE, 0)
    assert r.error and r.next_assignment == H.WHOLE and slept and 19 < slept[0] <= 20


def test_make_tutor_follows_the_hidden_mapping(tmp_path):
    st = H.Study.create("M", seed=3, root=tmp_path)
    for s in st.state["sessions"]:
        t = TU.make_tutor(st, s["id"])
        assert isinstance(t, TU.AgentHumanTutor if st.system_of(s["id"]) == "agent" else TU.SingleHumanTutor)


def test_single_tutor_uses_the_song(monkeypatch):
    import json
    seen = []

    def chat(messages, **kw):
        seen.append(messages[0]["content"])
        reply = ("Bar 1: nice. Next play the first chunk slowly." if len(seen) == 1 else
                 json.dumps({"next_scope": "0", "next_level": "intermediate", "drill_type": None, "drill_bar": None,
                             "drill_beat": None, "mistakes": [], "tip_kind": "note_names", "done": False}))
        return {"choices": [{"message": {"content": reply}}], "cost_usd": 0.01, "cached": False}
    monkeypatch.setattr("tutor.llm.chat", chat)
    t = TU.SingleHumanTutor("Ode to Joy (part 1)")
    t.min_wait = 0
    tgt = assignment_target(t.piece, H.WHOLE)
    r = t.respond("x.mid", tgt.notes, H.WHOLE, 0)
    assert "Ode to Joy" in seen[0] and "Rondo" not in seen[0]
    assert r.next_assignment == {"scope": 0, "level": "intermediate"} and "chunk 1" in r.assignment_text


def _page(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from gui import sources
    monkeypatch.setenv("TUTOR_STUDY_ROOT", str(tmp_path))
    monkeypatch.setenv("TUTOR_STUDY_FAKE", "1")
    return AppTest.from_file(str(sources.ROOT / "gui/views/study.py"), default_timeout=60)


def _text(at) -> str:
    return " ".join(str(getattr(e, "value", "")) for e in at.markdown) + " ".join(
        str(e.value) for e in at.subheader) + " ".join(str(e.label) for e in at.radio)


def test_full_session_in_the_page_stays_blind(tmp_path, monkeypatch):
    st_ = H.Study.create("Page", seed=4, root=tmp_path)
    from tutor.songs import PIECES
    st_.state["song_check"] = {n: {"ok": True, "note": ""} for n in PIECES}
    st_.save()
    at = _page(tmp_path, monkeypatch)
    at.session_state["study"] = "Page"
    at.run()
    assert not at.exception, at.exception
    s = st_.current()
    tgt = assignment_target(piece_by_name(s["piece"]), H.WHOLE)
    take = {"notes": [[n.pitch, n.onset, n.offset] for n in tgt.notes], "duration_s": 10.0, "nonce": 1}
    at.button(key=f"ready:{s['id']}").click().run()
    at.session_state["_inject_take"] = take
    at.run()                                                     # first take -> fake tutor reply -> tutoring
    assert not at.exception, at.exception
    blob = _text(at)
    assert "Fake feedback 0" in blob and "agent" not in blob.split("Which do you think")[0].lower()
    assert "single_llm" not in blob
    at.radio(key=f"rate:{s['id']}:0").set_value(4).run()
    at.button(key=f"rsave:{s['id']}:0").click().run()
    at.session_state["_inject_take"] = dict(take, duration_s=H.PRACTICE_S + 1)   # uses up the practice time
    at.run()
    assert H.Study.load("Page", root=tmp_path).progress(s["id"])["phase"] == "final"
    at.session_state["_inject_take"] = take
    at.run()
    at.radio(key=f"q1:{s['id']}").set_value(4).run()
    at.radio(key=f"q2:{s['id']}").set_value("no idea").run()
    at.button(key=f"qsave:{s['id']}").click().run()
    assert not at.exception, at.exception
    st2 = H.Study.load("Page", root=tmp_path)
    assert st2.progress(s["id"])["phase"] == "done" and st2.current()["id"] == "S02"
    kinds = [e["kind"] for e in st2.events()]
    for k in ("take", "reply", "rating", "session_done"):
        assert k in kinds
    at2 = _page(tmp_path, monkeypatch)                         # a fresh page resumes at session 2
    at2.session_state["study"] = "Page"
    at2.run()
    assert "Session 02" in _text(at2)


def test_reveal_only_after_sessions_and_shows_mapping(tmp_path, monkeypatch):
    st_ = H.Study.create("Rev", seed=5, root=tmp_path)
    from tutor.songs import PIECES
    st_.state["song_check"] = {n: {"ok": True, "note": ""} for n in PIECES}
    st_.save()
    for s in st_.state["sessions"]:
        st_.set_phase(s["id"], "done")
    at = _page(tmp_path, monkeypatch)
    at.session_state["study"] = "Rev"
    at.run()
    assert not at.exception, at.exception
    assert "single_llm" not in _text(at) and "retention" in " ".join(str(e.value) for e in at.success).lower()
    at.checkbox(key="skipret").check().run()
    at.button(key="reveal").click().run()
    assert not at.exception, at.exception
    m = H.Study.load("Rev", root=tmp_path).state["mapping"]
    assert f"Tutor A** was the **{m['A']}" in _text(at)

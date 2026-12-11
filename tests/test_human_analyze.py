"""Human-study analysis on a synthetic study (no network)."""
from eval.human import analyze as A
from eval.human import study as H
from tutor.songs import piece_by_name
from tutor.tutor_agent import assignment_target


def _fill(tmp_path):
    st = H.Study.create("Syn", seed=7, root=tmp_path)
    for i, s in enumerate(st.state["sessions"]):
        notes = assignment_target(piece_by_name(s["piece"]), H.WHOLE).notes
        sysn = st.system_of(s["id"])
        drop = 6 if sysn == "agent" else 1                       # the agent's parts start worse ...
        st.record_take(s["id"], "first", notes[:-drop], H.WHOLE, 10)
        st.record_take(s["id"], "practice", notes, {"scope": 0, "level": "intermediate"}, 60)
        st.log("reply", session=s["id"], turn=0, cost_usd=0.04, seconds=8.0, error=None)
        st.log("rating", session=s["id"], turn=0, rating=4 if sysn == "agent" else 3)
        st.record_take(s["id"], "final", notes, H.WHOLE, 10)    # ... and both end clean
        st.log("session_done", session=s["id"], overall=4, guess="the agent" if sysn == "agent" else "no idea")
        st.set_phase(s["id"], "done")
    return st


def test_tables_pairs_and_report(tmp_path):
    st = _fill(tmp_path)
    rows = A.sessions_table(st)
    assert len(rows) == 10 and all(r["final"] == 100 for r in rows)
    imp = A.paired(rows, "improvement")
    assert imp["n"] == 5 and imp["agent_better"] == 5 and imp["mean_diff"] > 0
    assert A.paired(rows, "mean_rating")["mean_diff"] == 1
    g = [r["guess_right"] for r in rows if r["guess_right"] is not None]
    assert g and all(g)
    p = A.report(st)
    txt = p.read_text()
    assert "improvement" in txt and "5/5" in txt and (p.parent / "1_first_final_retention.png").exists()

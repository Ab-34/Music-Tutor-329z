import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import os  # noqa: E402
import time  # noqa: E402

import streamlit as st  # noqa: E402

from eval.human import study as H  # noqa: E402
from eval.human.tutors import make_tutor  # noqa: E402
from gui import common  # noqa: E402
from gui import components as C  # noqa: E402
from gui.keyboard import key_sequence, keyboard, to_notes  # noqa: E402
from tutor.songs import PIECES, piece_by_name  # noqa: E402
from tutor.tutor_agent import assignment_target, describe_assignment  # noqa: E402

common.page("Human study", "🧪")
ROOT = Path(os.environ.get("TUTOR_STUDY_ROOT", H.ROOT))
ss = st.session_state


def get_take(key: str, bpm: float, beats: int) -> dict | None:
    """The keyboard's submitted take, once per submit. Tests inject takes through session_state["_inject_take"]."""
    if "_inject_take" in ss:
        return ss.pop("_inject_take")
    take = keyboard(key=key, bpm=bpm, beats=beats)
    if take and ss.get(f"seen:{key}") != take.get("nonce"):
        ss[f"seen:{key}"] = take.get("nonce")
        return take
    return None


def show_assignment(piece, a: dict, label: str = ""):
    tgt = assignment_target(piece, a)
    st.markdown(f"**{label}{describe_assignment(piece, a)}**")
    st.code(key_sequence(piece, tgt), language=None)
    st.audio(C.wav_bytes(tgt.notes), format="audio/wav")
    return tgt


def tutor_reply(study: H.Study, sid: str, take_ev: dict, notes, turn: int) -> None:
    s = study.session(sid)
    with st.spinner(f"Tutor {s['tutor']} is listening…"):
        r = make_tutor(study, sid).respond(Path(take_ev["midi"]), notes, take_ev["assignment"], turn)
    pr = study.progress(sid)
    pr.update(assignment=r.next_assignment, turns=turn + 1,
              last_reply={"feedback": r.feedback, "assignment_text": r.assignment_text, "turn": turn,
                          "rated": False})
    study.save()
    study.log("reply", session=sid, tutor=s["tutor"], system=study.system_of(sid), turn=turn,
              feedback=r.feedback, next_assignment=r.next_assignment, raw_decision=r.raw_decision, reason=r.reason,
              cost_usd=r.cost_usd, seconds=r.seconds, error=r.error, extra=r.extra)


# ---- choose / create a study ---------------------------------------------------------------
st.title("🧪 Human study: learn 5 songs on your Mac keyboard")
names = H.Study.names(ROOT)
if "study" not in ss:
    st.caption("Each session you learn one half of a song with Tutor A or Tutor B: a first take, 7 minutes of "
               "tutored practice, then a final take. You won't be told which tutor is which until the end.")
    c1, c2 = st.columns(2)
    with c1:
        new = st.text_input("New study: your name", key="new_name")
        if st.button("Create study", key="create", disabled=not new):
            H.Study.create(new, root=ROOT)
            ss["study"] = new
            st.rerun()
    with c2:
        if names:
            pick = st.selectbox("Or continue a study", names, key="pick")
            if st.button("Continue", key="continue"):
                ss["study"] = pick
                st.rerun()
    st.stop()

study = H.Study.load(ss["study"], root=ROOT)
state = study.state
done_n = sum(study.progress(s["id"])["phase"] == "done" for s in state["sessions"])
st.progress(done_n / len(state["sessions"]), text=f"{state['name']}: {done_n} of {len(state['sessions'])} sessions done")

# ---- song check (once) -------------------------------------------------------------------------
if len(state["song_check"]) < len(PIECES):
    st.subheader("First: check the songs")
    st.caption("Listen to each part. If a note sounds wrong (these melodies were typed in by hand), say where.")
    for name in PIECES:
        if name in state["song_check"]:
            continue
        p = piece_by_name(name)
        st.markdown(f"**{name}** · {p.meter} · {round(p.bpm)} bpm")
        st.audio(C.wav_bytes(p.melody), format="audio/wav")
        ok = st.radio("Sounds right?", ["yes", "something's wrong"], index=None, horizontal=True, key=f"chk:{name}")
        note = st.text_input("Where?", key=f"chknote:{name}") if ok == "something's wrong" else ""
        if ok and st.button("Save", key=f"chksave:{name}"):
            state["song_check"][name] = {"ok": ok == "yes", "note": note}
            study.save()
            study.log("song_check", piece=name, ok=ok == "yes", note=note)
            st.rerun()
        st.stop()

# ---- sessions --------------------------------------------------------------------------------------
cur = study.current()
if cur is not None:
    sid, piece = cur["id"], piece_by_name(cur["piece"])
    pr = study.progress(sid)
    phase = pr["phase"]
    st.subheader(f"Session {sid[1:]}: {cur['title']}, part {cur['half']} · Tutor {cur['tutor']}")
    beats = piece.beats_per_bar or 4

    if phase == "listen":
        show_assignment(piece, H.WHOLE, "Today's part: ")
        st.caption("Listen a few times and try the keys. When you're ready, play the whole part once: that's your "
                   "starting point, and it's what the tutor hears first.")
        if st.button("I'm ready for the first take", key=f"ready:{sid}", type="primary"):
            study.set_phase(sid, "first")
            st.rerun()

    elif phase == "first":
        tgt = show_assignment(piece, H.WHOLE, "First take: ")
        take = get_take(f"{sid}:first", piece.bpm, beats)
        if take:
            notes = to_notes(take["notes"])
            ev = study.record_take(sid, "first", notes, H.WHOLE, take["duration_s"])
            tutor_reply(study, sid, ev, notes, 0)
            study.set_phase(sid, "tutoring")
            st.rerun()

    elif phase == "tutoring":
        left = study.time_left(sid)
        st.info(f"Practice time left: **{int(left // 60)}:{int(left % 60):02d}** (only time spent playing counts)")
        lr = pr.get("last_reply") or {}
        st.markdown(f"**Tutor {cur['tutor']} says:** {lr.get('feedback', '')}")
        if not lr.get("rated"):
            rate = st.radio("How helpful was this feedback?", [1, 2, 3, 4, 5], index=None, horizontal=True,
                            key=f"rate:{sid}:{lr.get('turn')}", format_func=lambda x: {1: "1 not at all", 3: "3",
                                                                                         5: "5 very"}.get(x, str(x)))
            note = st.text_input("Anything about it? (optional)", key=f"rnote:{sid}:{lr.get('turn')}")
            if st.button("Save rating", key=f"rsave:{sid}:{lr.get('turn')}", disabled=rate is None):
                lr["rated"] = True
                study.save()
                study.log("rating", session=sid, tutor=cur["tutor"], turn=lr.get("turn"), rating=rate, note=note)
                st.rerun()
            st.stop()
        show_assignment(piece, pr["assignment"], "Next: ")
        take = get_take(f"{sid}:p{pr['turns']}", piece.bpm, beats)
        if take:
            notes = to_notes(take["notes"])
            ev = study.record_take(sid, "practice", notes, pr["assignment"], take["duration_s"])
            if study.time_left(sid) <= 0:
                study.set_phase(sid, "final")
            else:
                tutor_reply(study, sid, ev, notes, pr["turns"])
            st.rerun()

    elif phase == "final":
        st.success("Practice time is up. Play the whole part once more: no feedback this time.")
        show_assignment(piece, H.WHOLE, "Final take: ")
        take = get_take(f"{sid}:final", piece.bpm, beats)
        if take:
            study.record_take(sid, "final", to_notes(take["notes"]), H.WHOLE, take["duration_s"])
            study.set_phase(sid, "questions")
            st.rerun()

    elif phase == "questions":
        overall = st.radio(f"Overall, how much did Tutor {cur['tutor']} help this session?", [1, 2, 3, 4, 5],
                           index=None, horizontal=True, key=f"q1:{sid}")
        guess = st.radio(f"Which do you think Tutor {cur['tutor']} is?", ["the agent", "the single LLM", "no idea"],
                         index=None, horizontal=True, key=f"q2:{sid}")
        notes_txt = st.text_area("What worked, what didn't? (optional)", key=f"q3:{sid}")
        if st.button("Finish session", key=f"qsave:{sid}", type="primary", disabled=overall is None or guess is None):
            study.log("session_done", session=sid, tutor=cur["tutor"], overall=overall, guess=guess, notes=notes_txt)
            study.set_phase(sid, "done")
            st.rerun()
    st.stop()

# ---- retention -------------------------------------------------------------------------------------
todo = study.retention_todo()
if todo:
    if not study.retention_open():
        wait = H.RETENTION_AFTER_S - (time.time() - (state["last_done"] or time.time()))
        st.success("All 10 sessions done. Come back for the retention check: one take of each part, no feedback "
                   f"(opens in about {max(0, wait) / 3600:.1f} h).")
        if st.checkbox("Skip the retention check and reveal now", key="skipret"):
            ss["skip_retention"] = True
        if not ss.get("skip_retention"):
            st.stop()
    else:
        s = todo[0]
        piece = piece_by_name(s["piece"])
        st.subheader(f"Retention check {len(state['retention']) + 1} of {len(state['sessions'])}: {s['title']}, "
                     f"part {s['half']}")
        show_assignment(piece, H.WHOLE, "Play from memory if you can: ")
        take = get_take(f"ret:{s['id']}", piece.bpm, piece.beats_per_bar or 4)
        if take:
            ev = study.record_take(s["id"], "retention", to_notes(take["notes"]), H.WHOLE, take["duration_s"])
            state["retention"][s["id"]] = ev["score"]
            study.save()
            st.rerun()
        st.stop()

# ---- reveal and insights ------------------------------------------------------------------------------
st.subheader("Reveal")
if not state["revealed"]:
    if st.button("Reveal which tutor was which", key="reveal", type="primary"):
        state["revealed"] = True
        study.save()
        study.log("revealed")
        st.rerun()
    st.stop()
m = state["mapping"]
st.markdown(f"**Tutor A** was the **{m['A']}**, **Tutor B** was the **{m['B']}**.")
ev = study.events()
rows = []
for s in state["sessions"]:
    takes = {e["take_kind"]: e["score"] for e in ev if e["kind"] == "take" and e["session"] == s["id"]
             and e["take_kind"] in ("first", "final", "retention")}
    q = next((e for e in ev if e["kind"] == "session_done" and e["session"] == s["id"]), {})
    rows.append({"session": s["id"], "song": s["title"], "part": s["half"], "tutor": f"{s['tutor']} ({m[s['tutor']]})",
                 "first": takes.get("first"), "final": takes.get("final"), "retention": takes.get("retention"),
                 "overall": q.get("overall"), "guess": q.get("guess")})
st.dataframe(rows, hide_index=True)
ins_path = study.dir / "insights.md"
txt = st.text_area("Your insights: why one tutor helped more, tips that worked, moments that stood out",
                   value=ins_path.read_text() if ins_path.exists() else "", height=260, key="insights")
if st.button("Save insights", key="saveins"):
    ins_path.write_text(txt)
    study.log("insights", chars=len(txt))
    st.success(f"Saved to {ins_path}")

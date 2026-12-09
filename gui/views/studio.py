"""Practice studio: play on the Mac keyboard, tell the tutor how it went, and decide on its proposal."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import os  # noqa: E402

import streamlit as st  # noqa: E402

from gui import common  # noqa: E402
from gui import components as C  # noqa: E402
from gui.keyboard import keyboard, key_sequence, to_notes  # noqa: E402
from tutor.songs import PIECES, piece_by_name  # noqa: E402
from tutor.studio import actions as A  # noqa: E402
from tutor.studio import store  # noqa: E402
from tutor.studio.agent import propose  # noqa: E402
from tutor.studio.chords import backing_tracks  # noqa: E402
from tutor.studio.fingering import suggest  # noqa: E402
from tutor.studio.state import chips, describe_state, studio_target  # noqa: E402

common.page("Practice studio", "🎹")
ss = st.session_state
ROOT = Path(os.environ["TUTOR_STUDIO_ROOT"]) if os.environ.get("TUTOR_STUDIO_ROOT") else None
USE_LLM = not os.environ.get("TUTOR_STUDIO_FAKE") and C.has_key()

st.title("🎹 Practice studio")
st.caption("Play on your Mac keyboard, tell the tutor how it felt, and it proposes the next step. "
           "You always have the last word.")

c1, c2 = st.columns([1, 2])
ss.setdefault("studio_learner", "me")
learner = c1.text_input("Your name", key="studio_learner").strip() or "me"
piece_name = c2.selectbox("Song", list(PIECES), key="studio_piece")
piece = piece_by_name(piece_name)
data = store.load(learner, piece, ROOT)
state = data["state"]


def chip_row(st_, s):
    st_.markdown(" ".join(f"`{c}`" for c in chips(piece, s)))


def ask_tutor(text: str, analysis: dict | None):
    with st.spinner("The tutor is thinking…"):
        p = propose(learner, piece, data, text=text, analysis=analysis, memory_root=ROOT, use_llm=USE_LLM)
    data["pending"] = {"text": text, "take": store.take_summary(analysis), "analysis": analysis, "proposal": p}
    store.save(learner, piece, data, ROOT)


def choose(action: str, params: dict):
    try:
        new = A.apply(piece, state, action, params)
    except ValueError as e:
        ss["studio_error"] = str(e)
        return
    store.decide(learner, piece, data, {"action": action, "params": params}, new, ROOT)
    ss.pop("studio_fb", None)


# ---- current piece -------------------------------------------------------------------------------
tgt = studio_target(piece, state)
fingers = suggest(tgt.notes)
st.subheader("What to play")
chip_row(st, state)
st.code(key_sequence(piece, tgt), language=None)
if state.get("tips"):
    with st.container(border=True):
        st.markdown("**💡 Tips**")
        for t in state["tips"]:
            where = f"**{t['where']}:** " if t.get("where") else ""
            st.markdown(f"- {where}{t.get('text', '')}")

target_arg = [[n.pitch, round(n.onset, 4), round(n.offset, 4), f] for n, f in zip(tgt.notes, fingers)]
bt = backing_tracks(piece, state, tgt)
kb_key = f"studio_kb:{learner}:{piece.name}:{len(data['turns'])}"
take = ss.pop("_inject_take", None)
if take is None:
    raw = keyboard(key=kb_key, bpm=state["bpm"], beats=piece.beats_per_bar or 4, target=target_arg,
                   fingers=bool(state["fingers"]), backing=bt if (bt["guitar"] or bt["voice"]) else None)
    if raw and ss.get(f"seen:{kb_key}") != raw.get("nonce"):
        ss[f"seen:{kb_key}"] = raw.get("nonce")
        take = raw
if take:
    notes = to_notes(take["notes"])
    if notes:
        analysis = store.analyze_take(piece, state, notes)
        store.record_take(learner, piece, analysis, ROOT)
        ask_tutor(ss.get("studio_fb", ""), analysis)
        st.rerun()
    else:
        st.warning("That take had no notes. Click the keyboard, press Start take, and play.")

# ---- feedback -----------------------------------------------------------------------------------
st.subheader("Tell the tutor")
fb = st.text_area("How did it go? What do you want? (optional: a take alone also works)", key="studio_fb",
                  placeholder="e.g. “too fast, I keep missing bar 3”, “I don't know which finger to use”, "
                            "“this sounds empty”, “I've got this”", height=80)
if st.button("Ask the tutor", key="studio_ask"):
    if not fb.strip() and not data.get("pending"):
        ss["studio_error"] = "Type something first, or play a take."
    else:
        ask_tutor(fb, (data.get("pending") or {}).get("analysis"))
    st.rerun()

if ss.get("studio_error"):
    st.error(ss.pop("studio_error"))

# ---- proposal -------------------------------------------------------------------------------------
pend = data.get("pending")
if pend:
    a = pend.get("analysis")
    if a:
        with st.container(border=True):
            st.markdown(f"**Your take: {a['score']}/100** ({a['band']}) · {a['n_played']} of {a['n_target']} notes"
                        + (f" · {a['tempo']}" if a.get("tempo") else ""))
            real = [m for m in a["mistakes"] if m["type"] != "timing"]
            timing = [m for m in a["mistakes"] if m["type"] == "timing"]
            for m in real[:4]:
                st.markdown(f"- {m['description']}")
            if timing:
                st.caption(f"{len(timing)} note(s) noticeably off the beat: " +
                           "; ".join(m["description"].split(":")[0] for m in timing[:4]))
            if not a["mistakes"]:
                st.markdown("Every note right and in time. 🎉")
    p = pend["proposal"]
    with st.container(border=True):
        st.markdown(f"### 🧑‍🏫 {A.LABELS[p['action']]}")
        st.markdown(p["message"])
        if p.get("fallback"):
            st.caption("Offline suggestion (rule-based: " + (p.get("fallback_reason") or "no LLM") + ")")
        else:
            st.caption(f"Why: {p.get('reason', '')} · cost ${p.get('usage', {}).get('cost_usd', 0):.3f}")
        try:
            new = A.apply(piece, state, p["action"], p.get("params") or {})
        except ValueError as e:
            new = None
            st.warning(f"This proposal can't be applied any more: {e}")
        if new is not None:
            st.markdown("**Next:** " + describe_state(piece, new))
            nt = studio_target(piece, new)
            if new.get("tips") and p["action"] == "tips":
                for t in new["tips"]:
                    st.markdown(f"- 💡 {t.get('text', '')}")
            with st.expander("Preview the keys"):
                st.code(key_sequence(piece, nt), language=None)
                st.audio(C.wav_bytes(nt.notes), format="audio/wav")
            if st.button("✅ Accept", key="studio_accept", type="primary"):
                choose(p["action"], p.get("params") or {})
                st.rerun()
    st.caption("Or choose something else:")
    cols = st.columns(4)
    for i, act in enumerate(A.ACTIONS):
        if cols[i % 4].button(A.LABELS[act], key=f"studio_ov:{act}", help=A.ACTIONS[act], use_container_width=True):
            choose(act, A.default_params(piece, state, act, pend.get("analysis")))
            st.rerun()
else:
    st.caption("Play a take or type something, and the tutor proposes what to do next. Or pick an action yourself:")
    cols = st.columns(4)
    for i, act in enumerate(A.ACTIONS):
        if cols[i % 4].button(A.LABELS[act], key=f"studio_dir:{act}", help=A.ACTIONS[act], use_container_width=True):
            choose(act, A.default_params(piece, state, act, None))
            st.rerun()

# ---- history ------------------------------------------------------------------------------------
if data["turns"]:
    with st.expander(f"History ({len(data['turns'])} decisions)"):
        rows = [{"you said": t.get("text") or "", "score": (t.get("take") or {}).get("score"),
                 "tutor proposed": (t.get("proposal") or {}).get("action"),
                 "you chose": (t.get("choice") or {}).get("action"), "override": t.get("override"),
                 "tutor predicted": t.get("predicted_pick")} for t in data["turns"]]
        st.dataframe(rows[::-1], hide_index=True)
        props = [t for t in data["turns"] if t.get("predicted_pick")]
        if props:
            acc = sum(t["predicted_pick"] == (t.get("choice") or {}).get("action") for t in props) / len(props)
            ovr = sum(bool(t.get("override")) for t in props) / len(props)
            st.caption(f"Override rate {ovr:.0%} · the tutor predicted your choice {acc:.0%} of the time")
    if st.button("Forget my studio history for this song", key="studio_forget"):
        store.save(learner, piece, {"state": store.normalize(piece, None), "turns": [], "pending": None}, ROOT)
        st.rerun()

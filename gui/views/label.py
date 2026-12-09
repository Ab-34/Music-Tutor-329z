import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import json  # noqa: E402
import os  # noqa: E402
import time  # noqa: E402
from collections import defaultdict  # noqa: E402

import streamlit as st  # noqa: E402

from eval.sim import label_items as LI  # noqa: E402
from eval.sim.scenarios import DIR  # noqa: E402
from gui import common  # noqa: E402
from gui import components as C  # noqa: E402
from tutor.lesson import rondo_piece  # noqa: E402
from tutor.notes import Note, pitch_name  # noqa: E402
from tutor.tutor_agent import describe_assignment  # noqa: E402

common.page("Label", "🏷️")
st.title("🏷️ Label: what should the teacher do next?")
st.caption("Q5 of the evals. For each situation, first pick what *you* would have the learner do next, then mark each "
           "system's decision acceptable or not (they're unlabelled and shuffled). About 20 minutes; you can stop any "
           "time and come back.")

PIECE = rondo_piece()
SEC_PER_ITEM = 40
labels_path = Path(os.environ.get("TUTOR_LABELS", LI.LABELS))
DIR = Path(os.environ.get("TUTOR_SCENARIOS_DIR", DIR))

if not (DIR / "scenarios.json").exists() or not (DIR / "responses.jsonl").exists():
    st.info("No scenarios yet. Run `python -m eval.sim.scenarios build` and `... respond` first.")
    st.stop()

scen = {s["id"]: s for s in json.loads((DIR / "scenarios.json").read_text())}
resp = defaultdict(dict)
for line in (DIR / "responses.jsonl").read_text().splitlines():
    r = json.loads(line)
    resp[r["scenario"]][r["system"]] = r
items = LI.build_items(list(scen.values()), resp)
labels = LI.load_labels(labels_path)
todo = LI.remaining(items, labels)
done = len(items) - len(todo)
st.progress(done / len(items), text=f"{done} of {len(items)} done, about {len(todo) * SEC_PER_ITEM // 60} min left")
if not todo:
    st.success("All done, thank you! Results: `python -m eval.sim.agreement`.")
    st.stop()

it = todo[0]
sc = scen[it["scenario"]]


def show_context(sc: dict) -> None:
    a = sc["assignment"]
    if sc["new_session"] and sc["session"]:
        st.warning("This take starts a **new practice session**, after a break of a few days.")
    st.markdown(f"**Assignment:** {describe_assignment(PIECE, a)}")
    hist = sc["history"][-3:]
    if hist:
        st.markdown("**Recent attempts:** " + " · ".join(
            f"{describe_assignment(PIECE, h['assignment']).split(',')[0]} → {h['score']}" for h in hist)
            + f"  ({len(sc['history'])} attempts so far)")
    else:
        st.markdown("**Recent attempts:** none, this is the first attempt.")
    errs = sc["true_errors"]
    st.markdown(f"**This take:** scored {sc['take_score']}/100 with {len(errs)} mistake(s)")
    if errs:
        st.markdown("\n".join(f"- {PIECE.where(e['time'])}: {e['type'].replace('_', ' ')} "
                              f"(should be {pitch_name(e['pitch'])})"
                              for e in errs[:8]) + ("\n- …" if len(errs) > 8 else ""))
    c1, c2 = st.columns(2)
    with c1:
        st.caption("What they were asked to play")
        st.audio(C.wav_bytes([Note(p, on, off) for p, on, off in sc["target"]]), format="audio/wav")
    with c2:
        st.caption("What they played")
        st.audio(C.wav_bytes([Note(p, on, off) for p, on, off in sc["take"]]), format="audio/wav")


st.subheader(f"Item {done + 1}")
show_context(sc)
t0 = st.session_state.setdefault(f"t0:{it['item']}", time.time())

if it["kind"] == "scenario":
    own = st.radio("**1. What would you have them do next?**", list(LI.ACTION_TEXT),
                   format_func=lambda k: LI.ACTION_TEXT[k], index=None, key=f"own:{it['item']}")
    note = st.text_input("Note (optional)", key=f"note:{it['item']}")
    if own:
        st.markdown("**2. Which of these decisions would be acceptable?**")
        opts = LI.decisions(resp[sc["id"]])
        ok = {}
        for k, d in enumerate(opts):
            nxt = "the piece is learned" if d["shared_action"] == "done" else describe_assignment(PIECE, d["next_assignment"])
            ok[d["key"]] = st.checkbox(f"**{LI.ACTION_TEXT[d['shared_action']]}** — next: {nxt}",
                                       key=f"ok:{it['item']}:{k}")
        if st.button("Save and next", type="primary", key=f"save:{it['item']}"):
            LI.save_label({"item": it["item"], "kind": "scenario", "scenario": sc["id"],
                           "repeat_of": it.get("repeat_of"), "own_action": own, "note": note,
                           "acceptable": [{"systems": d["systems"], "shared_action": d["shared_action"],
                                           "ok": ok[d["key"]]} for d in opts],
                           "seconds": round(time.time() - t0, 1)}, labels_path)
            st.rerun()
else:
    st.markdown("**Which response teaches better?**")
    c1, c2 = st.columns(2)
    for col, side in ((c1, "A"), (c2, "B")):
        a = resp[sc["id"]][it[side]]["action"]
        with col:
            st.markdown(f"**Response {side}**")
            st.write(a["feedback"] or "(no feedback text)")
            st.caption("Next: " + ("piece learned" if a["declared_done"] else describe_assignment(PIECE, a["next_assignment"])))
    pick = st.radio("Better:", ["A", "B", "tie"], index=None, horizontal=True, key=f"pick:{it['item']}")
    if pick and st.button("Save and next", type="primary", key=f"save:{it['item']}"):
        LI.save_label({"item": it["item"], "kind": "pair", "scenario": sc["id"], "A": it["A"], "B": it["B"],
                       "better": pick, "seconds": round(time.time() - t0, 1)}, labels_path)
        st.rerun()

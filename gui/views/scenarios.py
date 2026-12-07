import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import json  # noqa: E402
import subprocess  # noqa: E402

import streamlit as st  # noqa: E402

from eval.scenarios import run as R  # noqa: E402
from gui import common  # noqa: E402
from gui.sources import ROOT  # noqa: E402

common.page("Scenarios", "🌳")
st.title("🌳 Scenario trees")
st.caption("What the tutor decides along every sequence of assumed outcomes. Each node is one real agent turn on a "
           "synthetic take; flags mark relearning mastered chunks, restarting from bars 1–2, loops, and departures "
           "from the reference policy.")

BADGE = {"relearn_mastered": "🔁 relearn mastered", "regressed_to_start": "⏮️ back to start", "loop": "➰ loop",
         "same_again": "🔂 same again", "retried_failed_drill": "♻️ failed drill again",
         "drill_never_resumes": "🕳️ drills never end", "ignored_rule": "❔ off-policy", "error": "❌ error"}


def runs() -> list[Path]:
    found = list((ROOT / "runs" / "scenarios").glob("*/*/tree.json")) + list((ROOT / "experiments").glob("**/tree.json"))
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def label(p: Path) -> str:
    return str(p.parent.relative_to(ROOT))


def badges(node: dict) -> str:
    return " ".join(f"`{BADGE.get(f, f)}`" for f in node.get("flags") or [])


# ---- launch ------------------------------------------------------------------
with st.expander("Start a new run"):
    files = sorted((ROOT / "eval" / "scenarios").glob("*.json"))
    f = st.selectbox("Scenario", files, format_func=lambda p: p.stem)
    sc = R.load(f)
    st.caption(sc.get("description", ""))
    c1, c2, c3 = st.columns(3)
    depth = c1.number_input("Depth", 1, 6, sc["depth"])
    max_nodes = c2.number_input("Max nodes", 1, 500, sc["max_nodes"])
    lab = c3.text_input("Label", "run")
    bound = R.upper_bound(len(sc["outcomes"]), depth, max_nodes)
    per = R.turn_cost()
    st.info(f"Up to **{bound}** agent turns, about **${bound * per:.2f}** (${per:.3f}/turn; cached turns are free).")
    if st.button("Run it", type="primary"):
        log = ROOT / "runs" / "scenarios" / "launch.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        subprocess.Popen([sys.executable, "-m", "eval.scenarios", str(f), "--depth", str(depth), "--max-nodes",
                          str(max_nodes), "--label", lab, "--yes"], cwd=ROOT, stdout=log.open("w"),
                         stderr=subprocess.STDOUT)
        st.success(f"Started. Progress goes to `{log.relative_to(ROOT)}`; the run appears below as it fills in.")

# ---- view --------------------------------------------------------------------
all_runs = runs()
if not all_runs:
    st.info("No scenario runs yet. Start one above or with `python -m eval.scenarios <scenario>`.")
    st.stop()
pick = st.selectbox("Run", all_runs, format_func=label)
tree = json.loads(pick.read_text())
nodes = tree["nodes"]
by_id = {n["id"]: n for n in nodes}
sc = tree["scenario"]

counts = {f: sum(f in (n.get("flags") or []) for n in nodes) for f in BADGE}
cols = st.columns(len(BADGE) + 1)
cols[0].metric("Nodes", len(nodes))
for col, (f, b) in zip(cols[1:], BADGE.items()):
    col.metric(b, counts[f])
st.caption(f"Start `{sc['start']}`, depth {sc['depth']}, ${tree.get('cost_usd', 0):.2f}"
           + (f". Stopped: {tree['stopped']}" if tree.get("stopped") else "")
           + ("" if tree.get("finished") else ". **Still running or interrupted.**"))

others = [p for p in all_runs if p != pick and json.loads(p.read_text())["scenario"]["name"] == sc["name"]]
cmp = st.selectbox("Compare with", [None] + others, format_func=lambda p: "(none)" if p is None else label(p))
other = {tuple(n["path"]): n for n in json.loads(cmp.read_text())["nodes"]} if cmp else {}
only_flagged = st.toggle("Flagged paths only")


def flagged_below(nid: str) -> bool:
    n = by_id[nid]
    return bool(n.get("flags")) or any(flagged_below(c["id"]) for c in nodes if c["parent"] == nid)


st.markdown(f"**Start:** {nodes[0]['assignment_text'] if nodes else ''}")
lines = []


def walk(parent: str, depth: int) -> None:
    for n in [x for x in nodes if x["parent"] == parent]:
        if only_flagged and not flagged_below(n["id"]):
            continue
        diff = ""
        o = other.get(tuple(n["path"]))
        if cmp:
            if o is None:
                diff = " · _not in the other run_"
            elif (o.get("decision"), o.get("next_assignment")) != (n.get("decision"), n.get("next_assignment")):
                diff = f" · **other run:** {o.get('decision')} → {o.get('next_assignment_text')} {badges(o)}"
        tip = f" · {n['tip_kind']} tip" if n.get("tip_kind") not in (None, "note_names") else ""
        stuck = " 🧱" if n.get("stuck_before") else ""
        lines.append(f"{'&nbsp;' * 6 * depth}`{n['id']}`{stuck} **{n['outcome']}** ({n['take_score']}) → "
                     f"*{n.get('decision')}*{tip} → {n.get('next_assignment_text')} {badges(n)}{diff}")
        walk(n["id"], depth + 1)


walk("root", 0)
st.markdown("  \n".join(lines) or "_nothing to show_")

st.divider()
nid = st.selectbox("Node details", [n["id"] for n in nodes],
                   format_func=lambda i: f"{i}: {' → '.join(by_id[i]['path'])}")
n = by_id[nid]
st.markdown(f"**Played:** {n['assignment_text']} · take score {n['take_score']} · decision **{n.get('decision')}** → "
            f"{n.get('next_assignment_text')} {badges(n)}")
if n.get("error"):
    st.error(n["error"])
st.markdown(f"**Reason:** {n.get('reason')}")
st.markdown(f"**Feedback to the learner:** {n.get('feedback')}")
if n.get("return_to_before"):
    st.caption(f"Refresher in progress; return to {n['return_to_before']}")
if n.get("stuck_before"):
    sb = n["stuck_before"]
    st.markdown(f"**Stuck before this attempt** ({', '.join(sb['reason'])}) at {sb['spot']['where']}. "
                f"Tip kind used: `{n.get('tip_kind') or 'note_names (not tagged)'}`.")
    if n.get("tried_before"):
        st.dataframe(n["tried_before"], hide_index=True)
st.markdown("**Mastery before this attempt**")
st.dataframe(n["mastery_before"], hide_index=True)
if n.get("mistakes"):
    st.markdown("**Mistakes the agent kept:** " + "; ".join(m.get("description") or "" for m in n["mistakes"]))
tx = (pick.parent / n["transcript"]) if n.get("transcript") else None
if tx and tx.exists():
    with st.expander("What the tutor did"):
        t = json.loads(tx.read_text())
        for i, step in enumerate([s for s in t.get("trace", []) if "tool" in s], 1):
            st.markdown(f"{i}. {'✅' if step['ok'] else '❌'} `{step['tool']}`"
                        + (f"  `{json.dumps(step['input'])[:140]}`" if step.get("input") else ""))
if n.get("dedup_of"):
    st.caption(f"Same memory and outcome as `{n['dedup_of']}`, so its result was reused.")

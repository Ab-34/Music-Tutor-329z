"""Compare tutors: your test-take scores and self-ratings over time, agent vs simple LLM."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import os  # noqa: E402

import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from gui import common  # noqa: E402
from tutor.studio import store  # noqa: E402

common.page("Compare tutors", "⚖️")
ROOT = Path(os.environ["TUTOR_STUDIO_ROOT"]) if os.environ.get("TUTOR_STUDIO_ROOT") else None
# dataviz reference palette, categorical slots 1 and 3 (validated; the green is < 3:1 on white, so every chart
# also has markers of different shapes, a legend, and a table view)
COLOR = {"agent": "#257de0", "simple": "#00b894"}
SYMBOL = {"agent": "circle", "simple": "square"}
NAME = {"agent": "Agent", "simple": "Simple LLM"}

st.title("⚖️ Compare tutors")
st.caption("Practise one song with the agent and one with the simple LLM (or the same song in two halves). "
           "📏 Test takes are the fair comparison: the same version for both tutors, no feedback. Practice-take "
           "scores aren't comparable, because the agent changes what you play (sections, tempo, fewer notes).")
st.session_state.setdefault("studio_learner", "me")
name = st.text_input("Your name", key="studio_learner").strip() or "me"
tracks = store.tracks(name, ROOT)
if not tracks:
    st.info("No takes yet. Play some in the Practice studio with each tutor.")
    st.stop()

pieces = sorted({t["piece"] for t in tracks})
pick = st.multiselect("Songs", pieces, default=pieces)
tracks = [t for t in tracks if t["piece"] in pick]


def series(kind: str | None, field: str):
    """Per mode: (x = take number within that mode's track(s), y = field) for takes of `kind`."""
    out = {}
    for mode in store.MODES:
        takes = [tk for t in tracks if t["mode"] == mode for tk in t["takes"]]
        takes.sort(key=lambda tk: tk["t"])
        pts = [(i + 1, tk[field], tk) for i, tk in enumerate(tk for tk in takes if kind is None or tk["kind"] == kind)
               if tk.get(field) is not None]
        if pts:
            out[mode] = pts
    return out


def chart(data: dict, title: str, ytitle: str, yrange, xtitle: str):
    fig = go.Figure()
    for mode, pts in data.items():
        fig.add_trace(go.Scatter(
            x=[p[0] for p in pts], y=[p[1] for p in pts], mode="lines+markers", name=NAME[mode],
            line=dict(color=COLOR[mode], width=2), marker=dict(size=9, symbol=SYMBOL[mode], color=COLOR[mode],
                                                              line=dict(color="#ffffff", width=2)),
            customdata=[[p[2]["kind"], p[2]["score"], p[2].get("rating")] for p in pts],
            hovertemplate=NAME[mode] + " · take %{x} (%{customdata[0]})<br>score %{customdata[1]} · "
                                       "felt improvement %{customdata[2]}<extra></extra>"))
    fig.update_layout(title=dict(text=title, font=dict(size=15)), height=320, margin=dict(l=10, r=10, t=40, b=10),
                      plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", hovermode="closest",
                      legend=dict(orientation="h", y=1.12, x=1, xanchor="right"), font=dict(color="#191919"))
    fig.update_xaxes(title=xtitle, showgrid=False, dtick=1, linecolor="#cccccc")
    fig.update_yaxes(title=ytitle, range=yrange, gridcolor="#eeeeee", zeroline=False)
    return fig


test = series("test", "score")
c1, c2 = st.columns(2)
with c1:
    if test:
        st.plotly_chart(chart(test, "📏 Test-take score", "score (0–100)", [0, 105], "test take #"),
                        use_container_width=True)
    else:
        st.info("No test takes yet: switch the studio to 📏 Test now and then (e.g. every 5 takes).")
with c2:
    rated = series(None, "rating")
    if rated:
        st.plotly_chart(chart(rated, "How much you feel your understanding improved", "felt improvement (1–10)", [0, 10.5],
                              "take # (practice and test)"), use_container_width=True)

st.subheader("Summary")
rows = []
for mode in store.MODES:
    takes = sorted((tk for t in tracks if t["mode"] == mode for tk in t["takes"]), key=lambda tk: tk["t"])
    if not takes:
        continue
    tests = [tk["score"] for tk in takes if tk["kind"] == "test"]
    ratings = [tk["rating"] for tk in takes if tk.get("rating") is not None]
    rows.append({"tutor": NAME[mode], "takes": len(takes), "test takes": len(tests),
                 "first test": tests[0] if tests else None, "last test": tests[-1] if tests else None,
                 "test change": (tests[-1] - tests[0]) if len(tests) > 1 else None,
                 "mean felt improvement": round(sum(ratings) / len(ratings), 1) if ratings else None,
                 "felt improvement, last 5": round(sum(ratings[-5:]) / len(ratings[-5:]), 1) if ratings else None,
                 "total felt improvement": sum(ratings) if ratings else None})
st.dataframe(rows, hide_index=True)

with st.expander("Every take (table view)"):
    st.dataframe([{"tutor": NAME[t["mode"]], "song": t["piece"], "time": tk["t"], "kind": tk["kind"],
                   "score": tk["score"], "real mistakes": tk.get("n_real_mistakes"), "felt improvement": tk.get("rating"),
                   "feedback": tk.get("feedback")} for t in tracks for tk in t["takes"]], hide_index=True)

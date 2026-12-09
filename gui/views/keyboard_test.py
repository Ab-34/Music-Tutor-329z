import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from gui import common  # noqa: E402
from gui import components as C  # noqa: E402
from gui.keyboard import keyboard, to_notes  # noqa: E402
from tutor import rubric  # noqa: E402
from tutor.notes import Note, pitch_name  # noqa: E402
from tutor.tools.align import find_errors  # noqa: E402

common.page("Keyboard check", "⌨️")
st.title("⌨️ Keyboard check")
st.caption("Click the keyboard, press **Start take**, play the C major scale up: **A S D F G H J K** (C4 to C5), "
           "then press **Submit take**. You should hear each note, and the table below should show 8 notes.")
take = keyboard(key="kbcheck", bpm=100, beats=4)
if take:
    notes = to_notes(take["notes"])
    st.write(f"{len(notes)} notes in {take['duration_s']} s")
    st.dataframe([{"note": pitch_name(n.pitch), "onset (s)": round(n.onset, 3), "length (s)": round(n.offset - n.onset, 3)}
                  for n in notes], hide_index=True)
    scale = [Note(p, i * 0.6, i * 0.6 + 0.5) for i, p in enumerate([60, 62, 64, 65, 67, 69, 71, 72])]
    r = rubric.score(scale, find_errors(scale, notes), notes)
    st.write(f"Against the scale: **{r.total}/100** ({r.summary()})")
    if notes:
        st.caption("Playback of what was recorded:")
        st.audio(C.wav_bytes(notes), format="audio/wav")

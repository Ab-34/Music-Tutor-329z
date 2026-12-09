"""Music Tutor. Run from the repo root:  streamlit run gui/app.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

nav = st.navigation({
    "Tutor": [st.Page("views/studio.py", title="Practice studio", icon="🎹", default=True),
              st.Page("views/compare.py", title="Compare tutors", icon="⚖️"),
              st.Page("views/tutor.py", title="Learn the Rondo", icon="🎼"),
              st.Page("views/study.py", title="Human study", icon="🧪")],
    "Developer": [
        st.Page("views/assess.py", title="Assess (one system)", icon="🔎"),
        st.Page("views/eval.py", title="Eval runs", icon="📊"),
        st.Page("views/scenarios.py", title="Scenario trees", icon="🌳"),
        st.Page("views/label.py", title="Label (Q5)", icon="🏷️"),
        st.Page("views/keyboard_test.py", title="Keyboard check", icon="⌨️"),
        st.Page("views/spending.py", title="Spending", icon="💸"),
    ],
})
nav.run()

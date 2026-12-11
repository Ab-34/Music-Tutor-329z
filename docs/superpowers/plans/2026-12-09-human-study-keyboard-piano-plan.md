# Human study (keyboard piano): Implementation Plan (2026-12-09)

Implements `docs/superpowers/specs/2026-12-09-human-study-keyboard-piano-design.md` on branch `improvements`.
Each step is test-first and ends with `pytest -q` (run with `pipefail`) green and a commit. Nothing here spends
money: paid LLM calls happen only when the participant plays.

## Phase 1: Pieces and songs

1. **`Piece.slow_bpm`** (default 60). `tutor.lesson.target` uses it instead of `SLOW_BPM`, and `LEVEL_TEXT` /
   level descriptions are computed from the piece. Test: the Rondo targets are identical to before.
2. **Prompt templating.**
   - `tutor_agent.system_prompt(piece)` and `describe_assignment` labels come from the piece. `SYSTEM` stays as
     `system_prompt(rondo_piece())`.
   - `run_tutor_turn` uses `system_prompt(piece)`.
   - Single-LLM prompts are made the same way.
   - Test: the Rondo strings are byte-identical to the committed ones (snapshot in the test).
3. **`tutor/songs.py`.** The five songs, two halves each, with transpositions and tempos. Tests per the spec.
   Print a summary table (range, bars, chunks, tempo).

## Phase 2: Keyboard component

4. **`gui/keyboard/index.html`** (HTML/JS, Streamlit component protocol through `window.parent.postMessage`,
   with `setComponentReady`, `setFrameHeight` and `setComponentValue`) and **`gui/keyboard/__init__.py`**
   (`declare_component(path=...)`, `keyboard()`, `to_notes()`). Unit tests for `to_notes`.
5. **Manual check by the participant** (about 2 minutes): play a scale on a test page (`gui/views/keyboard_test.py`)
   and confirm sound, timing and key mapping. Hand-off point.

## Phase 3: Study logic and page

6. **`eval/human/study.py`.** `Study` (create, load, save), `schedule(seed)` (balanced alternation), blind mapping,
   event log append, practice-time accounting, retention unlock. Tests.
7. **`eval/human/tutors.py`.** Agent and single-LLM adapters with the same `Reply`, the `MIN_WAIT_S` padding (the
   wait is injectable for tests), and per-half memory roots. Tests with stubs.
8. **`gui/views/study.py`** and the navigation entry: setup → song check → session list → session flow → retention
   → reveal and insights. AppTest for a full stubbed session, resume, and the blind (no system names in the page
   before the reveal).

## Phase 4: Analysis

9. **`eval/human/analyze.py`.** Metrics, paired stats and plots (dataviz palette). Tests on a synthetic events log.
10. **Hand-off to the participant:** how to run it (`streamlit run gui/app.py` → Developer → Human study), what one
    session looks like, the expected cost (agent about $0.04 per turn × about 12 turns per session × 5 sessions,
    plus single LLM about $0.01 × 60: about $3–5 in total).

## Risks

- **Streamlit component protocol without a build step.** Kept minimal (`postMessage` messages); verified in step 5.
- **Agent latency of 20–40 s per turn.** Practice time excludes waiting, so it doesn't eat into the 7 minutes;
  sessions take longer in wall-clock time (about 10–12 minutes).

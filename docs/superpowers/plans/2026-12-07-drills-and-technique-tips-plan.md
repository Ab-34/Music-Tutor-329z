# Drills and Technique Tips: Implementation Plan (2026-12-07)

Implements `docs/superpowers/specs/2026-12-07-drills-and-technique-tips-design.md` on branch `improvements`. Each
step is test-first and ends with `pytest -q` green and a commit.

**Ordering constraint (as before).** The baseline trees must run before anything changes the LLM request: `SYSTEM`,
the tool definitions, or any tool output the agent sees (`get_learner_history`, `get_assignment`,
`compare_to_assignment`). Steps 1–2 change none of these. New flags are computed later from the saved `tree.json`
with `--reflag`, so the baseline doesn't need them yet.

## Phase 1: Baseline on the current agent

1. **Preset and scenario:**
   - `recurring_mistake` in `eval/scenarios/presets.py`:
     - bars 1–6 mastered (the existing ladder rows)
     - bars 7–8 climbed to full
     - 3 attempts at bars 7–8 full scoring 80, 78 and 82, each row carrying `mistakes` with the same wrong note at
       bar 7, beat 2 (piece time from `piece.bar_beat` inverse; pitch from the melody)
     - the mistake log written with count 3
   - `eval/scenarios/recurring_mistake.json`: outcomes `stuck` 80, `improves` 88 and `worse` 60; depth 3;
     max_nodes 39.
   - Change `stuck_on_chunk_3.json` outcomes to the same three, as in the spec (it currently has pass / stuck /
     fail).
   - Test: the preset loads, and its last 3 rows share an assignment and a mistake.
   - Commit.
2. **Baseline runs (ask the user first, about $2):**
   - `python -m eval.scenarios stuck_on_chunk_3 --label baseline` and `recurring_mistake --label baseline`.
   - Leave them in `runs/` for now. They're archived after the flags exist (step 7).

## Phase 2: Building blocks (no request change yet)

3. **`Target.piece_times`** (`tutor/lesson.py`):
   - Add an optional `piece_times: list[float] | None = None`.
   - `to_piece_time(t)` interpolates linearly between `(notes[i].onset, piece_times[i])` pairs when it's set,
     clamped at the ends. The existing linear map is unchanged otherwise.
   - Test: identical results without the field, and exact note times with it.
4. **Drills** (`tutor/drills.py`):
   - `DRILLS` dict, plus `build(piece, base: Target, drill: dict) -> Target` and
     `describe(piece, assignment) -> str`.
   - Each builder works on `base.notes` and `base.to_piece_time(onset)`:
     - `spot`: the nearest note to `at` ± 2 within the scope, re-based to 0.
     - `dotted` / `reverse_dotted`: slow (60 bpm) base notes; within each consecutive pair, keep the pair's span and
       place the second onset at 3/4 (or 1/4) of it; durations trimmed to fit.
     - `back_chain`: the last N notes (0 = all), re-based.
     - `pause_before`: notes from the trouble note onward are shifted by 1 beat at the target's tempo.
     - `listen_first`: a copy.
   - Every result sets `piece_times` from the source notes.
   - In `tutor_agent.py`: `assignment_target` applies `drills.build` when `a.get("drill")`, and
     `describe_assignment` appends `drills.describe`. Validation errors are `ValueError`.
   - Tests (`tests/test_drills.py`): as listed in the spec. Also check that `make_take` on a drill assignment hits
     its score and keeps mistakes in the requested chunk.
5. **Spot notes** (`tutor/knowledge.py`, `tutor/knowledge/rondo.json`):
   - `spot_notes(piece, at)` returns:
     - the notes around the spot (±3), with names and bar/beat
     - intervals between neighbours (semitones plus names: minor/major 2nd, 3rds, 4th, tritone, 5th, 6ths, 7ths,
       octave, with up/down)
     - a shape description: "turn around X" when the pattern is upper neighbour, note, lower neighbour, note;
       "scale up/down" for runs of 2nd steps; "leap of an octave" and so on
     - `fast_run` (spacing < 0.2 s at full tempo) and `grace_note`
     - the curated bar entry `{remark, fingering, verified}`
   - `rondo.json` ships with short remarks for bars 1–8 that can be checked against the notes (e.g. where the turns
     and octave leaps are), with `fingering` left empty.
   - Tests: bar 1's turn is detected; the octave leap is named; unverified fingering comes back `verified: false`.
6. **Stuck detection** (`tutor/mastery.py`):
   - `stuck(history, piece)`, `strategies_tried(history, piece, spot)` and `untried(...)`, as in spec D2.
   - The spot's bar and beat via `piece.where`. Worst-bar fallback: from the last row's mistakes, the bar with the
     most, and its first note.
   - Tests: repeated_fail; recurring_mistake; both; neither; old rows without mistakes; worked, not worked and
     unknown.
7. **Flags plus re-flag the baseline** (`eval/scenarios/flags.py`, `run.py`):
   - Write `same_again`, `retried_failed_drill` and `drill_never_resumes`.
   - Stuck before each node comes from the path's tree rows: build history-like rows from ancestor nodes'
     `assignment`, rubric total, kept mistakes (converted to piece time with `assignment_target`), `drill` and
     `tip_kind`, then call `mastery.stuck`.
   - A missing `tip_kind` counts as `note_names`.
   - Extend the reference policy with D3.
   - `run.py` records `tip_kind`, `drill` and `stuck_before` on nodes. `summary.md` lists the new flags.
   - Tests: each flag on a hand-built case.
   - Then `--reflag` both baseline runs. Archive them with `eval.scenarios.archive` to
     `experiments/2026-12-07_drills_baseline/` with a short README (flag table plus findings). Commit.

## Phase 3: The agent

8. **History rows and tools** (`tutor/tutor_agent.py`):
   - History rows save `tip_kind`, `drill`, `stuck_spot` and `mistakes` (piece time).
   - `get_learner_history` adds `stuck`, `strategies_tried` and `untried`.
   - New tool `get_spot_notes` (`mistake_id` or `bar` + `beat`).
   - `get_assignment` and `preview_version` accept and describe drills. `preview_version` gets optional
     `drill_type`, `drill_at_mistake_id` and `drill_notes`.
   - Tests with a stubbed LLM.
9. **Decisions** (`drill`, `resume`) **and `finish_turn`:**
   - Required `tip_kind`, plus the drill arguments, converted to `{"type", "at", "notes"}`.
   - Validation as in spec D1.
   - In `run_tutor_turn`: the `drill_return` lifecycle.
   - Tests:
     - drill → pass → resume
     - switching drills keeps `drill_return`
     - back_chain 4 → 8 → all → resume
     - a drill inside a refresher returns to the refresher chunk, then the refresher returns to the whole excerpt
     - a missing `tip_kind` is reported back
     - `resume` without a pending drill is rejected
10. **Prompt** (`SYSTEM`): add the D3 rules and describe the drills, tip kinds and `get_spot_notes`. Leave the
    mastery and refresher rules as they are. Run the full suite.
11. **GUI:**
    - Tutor page: headlines, drill description, practice sheet, and an `st.audio` player for `listen_first`
      (`C.wav_bytes(tgt.notes)`).
    - Scenario page: drill and tip kind on node lines; `stuck_before` and `strategies_tried` in details.
    - Tests: an AppTest for the tutor page with a drill assignment in memory (audio element present for
      `listen_first`), and the scenario page with drill nodes.

## Phase 4: After-change comparison

12. **Re-run** `stuck_on_chunk_3` and `recurring_mistake` with `--label drills` (about $2), plus
    `regression_after_mastery --depth 2 --label drills-check` (about $0.30). **Ask first.**
    - Success:
      - `same_again` = 0, `retried_failed_drill` = 0 and `drill_never_resumes` = 0 on the stuck scenarios
      - `relearn_mastered` = 0 and `regressed_to_start` = 0 on the check
    - If not, read the flagged transcripts, adjust the prompt, re-run the affected scenario, and report the change
      honestly.
13. **Write up:**
    - Archive to `experiments/2026-12-07_drills/` with a README: a before/after table and 2–3 example paths quoting
      the drill choice and feedback.
    - Add a README section on drills and tips, and note `rondo.json` fingering as something for the user to fill in.
    - Commit and push `improvements`.

## Risks

- **Prompt length.** The prompt grows by about 40%, so cost per turn goes up a little. The ledger shows it.
- **Dotted rhythm and alignment.** `find_errors` fits a global time map, and dotted onsets are deliberate, so the
  target already has them: no problem. Covered by the `make_take`-on-drill test in step 4.
- **Agent overuses drills when not stuck.** `ignored_rule` catches this on the `improves` branches, and the
  regression check covers the mastery scenarios.
- **Single LLM sample per tree,** as before. Noted in the write-up.

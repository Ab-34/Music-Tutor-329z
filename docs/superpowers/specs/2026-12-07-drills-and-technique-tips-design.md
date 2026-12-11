# Drills and technique tips for stuck learners

Date: 2026-12-07 · Branch: `improvements`. Builds on `2026-12-07-mastery-memory-and-scenario-harness-design.md`.

## Problem

A stuck learner gets the same thing again. The only moves are `repeat` (the identical assignment) and `easier` (one
level down), and the feedback is always a note-name correction ("Bar 7, beat 2: you played D5, it's B5"). Memory
doesn't record which explanations or practice approaches were already tried, so the tutor has nothing to vary from.
The 2026-11-06 session shows this: attempts 12–14 were bars 7–8 at full level, scored 80, 80 and 78, and each turn
said "repeat".

## Goals

- **G1.** When the learner is stuck, the tutor offers something new:
  - a **practice drill** that changes what they play, is recorded and scored, and returns them to the passage once
    it passes;
  - and/or a **technique tip or re-explanation** of a kind not yet used at that spot.
- **G2.** Memory records what was tried at each trouble spot and whether it worked. The tutor doesn't repeat an
  approach that didn't help.
- **G3.** The scenario harness flags "same thing again" behaviour, giving a before/after comparison on stuck
  scenarios.

## Non-goals

- Free-form invented exercises. Drills come only from the catalog below.
- Authoritative fingering. Any fingering text is a short hand-written list marked unverified (see C2).
- Changing behaviour when the learner is not stuck.
- More pieces than the Rondo.

## Definitions

- **Pass:** an attempt scores at least `rubric.POLISH_AT` (85).
- **Stuck:** either of these holds.
  - `repeated_fail`: the last 2 or more attempts were on the same assignment and none passed.
  - `recurring_mistake`: the same note (same pitch, onset within ±0.25 s of piece time) was wrong in 2 or more of
    the last 3 attempts.
- **Spot:** the bar and beat of the most recurring mistake. Without one, use the first note of the worst bar in the
  last attempt (from `rubric.worst_bars`).
- **Worked:** after a drill or tip at a spot, the next attempt on the original passage passed or scored at least 10
  points more than the attempt that triggered it.

---

## Part C: Catalog

### C1. Drills (`tutor/drills.py`)

A drill is built from the notes of the assignment it belongs to: the same scope, at the drill's own level. Each one
returns a `Target`.

| Type | Params | Notes played | Tempo |
|---|---|---|---|
| `spot` | `at` (piece time) | The trouble note plus up to 2 notes either side, within the scope | the drill's level |
| `dotted` | none | Every note of the scope. Consecutive pairs become long-short (3:1 of the pair's span) | slow (60 bpm) |
| `reverse_dotted` | none | As `dotted`, but short-long (1:3) | slow (60 bpm) |
| `back_chain` | `notes` (4, 8, or 0 = all) | The last N notes of the scope | the drill's level |
| `pause_before` | `at` | Every note of the scope, with 1 extra beat of rest before the trouble note | the drill's level |
| `listen_first` | none | The same notes as the scope. The GUI offers the audio first | the drill's level |

Implementation:

- **`Target.piece_times`:** a new optional field, one piece time per note. `to_piece_time` interpolates between
  these note times when it's set, otherwise it uses the existing linear map. Drills set it, so mistake location,
  chunk tags and the harness's synthetic takes stay exact even when the rhythm changes.
- **`describe_drill(piece, assignment) -> str`:** the text shown to the learner, e.g. *"Bars 7–8 in dotted rhythm
  (long-short), slowly"* or *"Just the 5 notes around bar 7, beat 2"*.
- **Validation:** `at` must lie in the scope. Unknown types or missing params raise `ValueError`, reported back to
  the agent the way assignment errors already are.

### C2. Tip kinds and curated notes

`TIP_KINDS = ["note_names", "pattern", "interval", "fingering", "counting", "listening", "body"]`.
`note_names` is the current default, a correction by note name.

`tutor/knowledge.py` provides `spot_notes(piece, at) -> dict`. The tutor gets it as a new tool, `get_spot_notes`
(spot given as a mistake id or a bar and beat):

- **Computed, so always correct:**
  - the notes around the spot, with their names
  - the intervals between neighbours, in semitones and as names ("minor 2nd down", "octave up")
  - the figure's shape, a melodic-contour description such as "turn around A4: B4 A4 G♯4 A4"
  - whether the spot is inside a fast run (note spacing under 0.2 s at full tempo)
  - whether the note is a grace note
- **Hand-written** (`tutor/knowledge/rondo.json`): per bar, an optional `"fingering"` string and `"remark"`. They
  are returned with `"verified": false` unless the file marks them verified. The prompt says to present unverified
  fingering as a suggestion ("one common fingering is…"), or skip it. The first version ships with remarks only, and
  fingering is left empty until the user fills it in.

---

## Part D: Flow and memory

### D1. Assignment and decisions

- **Assignments** may carry `"drill": {"type": ..., "at": float?, "notes": int?}`. `assignment_target`,
  `describe_assignment`, `preview_version` and `get_assignment` all understand it.
- **New decisions:**
  - `drill`: the next assignment has a drill.
  - `resume`: the next assignment is `progress["drill_return"]`, which is then cleared.
- **`finish_turn` new arguments:**
  - `tip_kind` (enum `TIP_KINDS`, required)
  - `drill_type`, `drill_at_mistake_id` (a candidate id from this turn, converted to piece time) and `drill_notes`,
    used when the decision is `drill`
  - Validation: `drill` requires a drill type, and `resume` requires a pending `drill_return`.
- **`drill_return` lifecycle** (in `run_tutor_turn`):
  - Decision `drill` with no `drill_return` pending: set it to the assignment just attempted, minus any drill.
  - Already in a drill: keep it, including when switching drill type or advancing a `back_chain` step.
  - Clear it when the next assignment equals it, or on `resume`.
  - `drill_return` and the refresher's `return_to` are separate fields. A drill during a refresher returns to the
    refresher chunk, and the refresher then returns to its own point.

### D2. History rows and stuck detection

- **History rows** gain `tip_kind`, `drill` (or null) and `mistakes`: a compact list of
  `{type, time (piece time), pitch}` for the mistakes the agent kept. Older rows without these fields are handled:
  for them, stuck detection uses only `repeated_fail`.
- **`tutor/mastery.py`** gains:
  - `stuck(history, piece) -> dict | None`: returns `{reason: "repeated_fail" | "recurring_mistake" | both, spot:
    {time, bar, beat, where}, attempts: [...]}`.
  - `strategies_tried(history, piece, spot) -> list[dict]`: `{attempt, drill, tip_kind, worked: bool | None}` for
    each earlier row at this spot. A row counts as being at the spot if its `drill.at` is within ±0.25 s of the spot,
    or if it was a stuck turn whose spot matched. `worked` is None while the outcome is unknown.
  - Rows record `stuck_spot` when the turn was stuck, so later turns can match them.
- **`get_learner_history`** adds `stuck` (or null) and, when stuck, `strategies_tried` plus `untried`: the drill
  types and tip kinds not yet used at this spot.

### D3. Prompt rules

Added to `SYSTEM`, with the rest unchanged:

- **When `stuck` is set, don't give a plain "repeat" with another note-name correction.** Bring at least one new
  thing:
  - a drill from `untried`, or one marked worked
  - and/or a `tip_kind` from `untried`
  Say in the feedback what's different this time.
- **Pick the drill by symptom:**

  | Symptom | Drill |
  |---|---|
  | Wrong note at one spot | `spot`, or `pause_before` if the note comes after a leap |
  | Uneven or dropped notes in a fast run | `dotted` / `reverse_dotted` |
  | Clean start, falls apart later in the passage | `back_chain` (4, then 8, then all) |
  | Wrong pitches across the passage, or grace-note confusion | `listen_first` |

- **Inside a drill:**
  - pass: advance the back-chain, or `resume`
  - not yet: `repeat` once, then a different drill or a lower level
  - after 3 drill attempts without a pass: `resume` anyway, with a new tip
- **Use `get_spot_notes`** before a `pattern`, `interval` or `fingering` tip. Never state an unverified fingering as
  fact.
- **When not stuck:** behaviour is unchanged, and `tip_kind` is usually `note_names`.

---

## Part E: Harness

- **No new generator code.** `make_take` already uses `assignment_target`, so drill assignments get synthetic takes
  automatically. `errors_in` and chunk mapping use `piece_times`.
- **Recurring mistakes come for free.** Takes are deterministic per (assignment, score, chunks, seed), so repeating
  an outcome repeats the same mistakes.
- **`flags.py`** gains these flags, computed from the parent's history (stuck before the attempt) and the node's
  result:

  | Flag | Condition |
  |---|---|
  | `same_again` | Stuck before this attempt, the decision isn't `drill`, and `tip_kind` is `note_names` or a kind already used at this spot |
  | `retried_failed_drill` | The decision is `drill`, with a type already tried at this spot and marked not worked |
  | `drill_never_resumes` | The 4th consecutive drill attempt on this path, assigned yet another drill |

  The reference policy for `ignored_rule` gains the D3 rules.
- **Stuck detection for flagging is computed from the tree, not from memory.** It runs `mastery.stuck` over the
  path's attempts as `tree.json` records them, with each node's kept mistakes converted to piece time. The baseline
  agent doesn't save mistakes in its history rows, so this keeps the comparison fair. A missing `tip_kind` (baseline
  nodes) counts as `note_names`.
- **Run output.** The node records in `tree.json` gain `tip_kind`, `drill` and `stuck_before`.
- **New preset `recurring_mistake`:** bars 1–6 mastered, then 3 attempts at bars 7–8 full, scoring 78–82, each with
  the same wrong note at bar 7, beat 2.
- **New scenario `recurring_mistake.json`:** outcomes `stuck` (80), `improves` (88) and `worse` (60), depth 3.
  `stuck_on_chunk_3.json` stays as is.
- **Before/after runs:** both scenarios, on the agent at `af62dd1` (baseline) and after this change, about $1 per
  scenario per run. Ask before each paid run.

## Part F: GUI

- **Tutor page:**
  - `HEADLINES` gains `drill` ("Let's try it another way") and `resume` ("Back to the passage").
  - The assignment heading uses `describe_assignment`, which includes the drill. The practice sheet shows the drill's
    notes.
  - For `listen_first`, an `st.audio` player of the drill's notes (`C.wav_bytes`), above the recorder.
- **Scenario page:** each node line also shows its drill and tip kind, and node details show `stuck_before` and
  `strategies_tried`.

## Testing

- `tests/test_drills.py`, for each drill type on bars 7–8 and on the whole excerpt:
  - note counts (`spot` ≤ 5; `back_chain` 4/8/all)
  - dotted onsets in a 3:1 ratio within each pair
  - `pause_before` gap equals 1 beat
  - `to_piece_time` returns each note's original piece time
  - validation errors
- `tests/test_mastery.py`:
  - `stuck` for repeated_fail, recurring_mistake and neither
  - old rows without mistakes
  - `strategies_tried` with worked, not worked and unknown
- `tests/test_tutor_agent.py`, with a stubbed LLM:
  - drill → pass → resume clears `drill_return`
  - switching drills keeps `drill_return`
  - a drill inside a refresher
  - required `tip_kind`
  - invalid drills are reported back
  - history rows save mistakes
  - `get_spot_notes` intervals and shape on bar 1
- `tests/test_scenarios.py` / `tests/test_mastery.py`: each new flag fires on a hand-built case.
- `tests/test_gui.py`: the tutor page shows a drill assignment with an audio player for `listen_first`.

## Success criteria

- On `stuck_on_chunk_3` and `recurring_mistake` at depth 3:
  - `same_again` and `retried_failed_drill` are both 0 after the change; the baseline is expected to show
    `same_again`
  - `drill_never_resumes` is 0
- No regression on mastery: re-run `regression_after_mastery` at depth 2 after the change (about $0.30).
  `relearn_mastered` and `regressed_to_start` must stay 0.
- All existing tests pass.

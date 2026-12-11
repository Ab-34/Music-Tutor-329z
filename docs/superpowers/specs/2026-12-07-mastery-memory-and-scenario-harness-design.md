# Mastery memory and scenario harness

Date: 2026-12-07 · Branch: `improvements`

## Problem

In the 2026-11-06 session (`experiments/2026-11-06_chinmay_rondo/`) the learner mastered all four chunks at full
level over attempts 2–15. On attempt 16 they played the whole excerpt, scored 35, and the tutor sent them back to
**chunk 0 at beginner level**, restarting the whole lesson ladder for sections they had already learned.

Causes, from the code:

1. `TutorSession.get_learner_history` shows only the last 8 attempts, so by attempt 16 the agent cannot see that
   chunks 0–2 were mastered.
2. Memory has no notion of a mastered section: a flat mistake log plus raw attempt history.
3. The system prompt maps "whole excerpt, chunk band" to "`beginner_lesson`, chunk 0 at beginner" regardless of
   history.

There is also no cheap way to see what the agent does in a given situation without recording real takes.

## Goals

- **G1 (memory).** When a learner regresses in a section they already mastered, the tutor gives a targeted
  refresher (that chunk at full level, once), then returns to where they were. It drops to lower levels only if the
  refresher also fails. When the learner fails the whole excerpt, the lesson restarts at the first *unmastered*
  chunk, not chunk 0.
- **G2 (harness).** Given a starting learner state and a menu of attempt outcomes (score plus where the errors are),
  explore the tree of outcome sequences with the real LLM agent and show the decision at every node, with automatic
  flags for bad behaviour.
- **G3 (evidence).** Run the same scenario trees before and after the memory change, for a before/after comparison.

## Non-goals

- Agent-written free-text memory notes (possible later, on top of this).
- A deterministic policy replacing the LLM's decision.
- Multiple pieces. Rondo only, but nothing assumes four chunks beyond `tutor.lesson.chunks`.
- Changing the on-disk memory format. Mastery is derived from the existing `history`.

## Order of work

1. Harness (part B), then run baseline trees on the current agent (commit `716548d` behaviour).
2. Memory (part A).
3. Re-run the same trees. Save both under `experiments/` with a short README comparing the flags.

---

## Part A: Mastery memory

### A1. `tutor/mastery.py` (new, pure functions)

```python
def chunk_of(piece: Piece, piece_time: float) -> int          # chunk index containing this time
def mastery(history: list[dict], piece: Piece) -> list[dict]  # one row per chunk
def locate(mistakes: list[dict], piece: Piece, tgt: Target) -> dict[int, int]  # chunk -> mistake count
def regressions(table: list[dict], by_chunk: dict[int, int]) -> list[int]      # mastered chunks with mistakes now
def summarize(history: list[dict], piece: Piece) -> list[str]  # compact whole-history lines
```

Mastery row per chunk:

```json
{"chunk": 3, "bars": "bars 7–8", "best_level_passed": "full", "mastered": true,
 "passes": 4, "relearn_count": 1, "last_attempt": 15}
```

Definitions:

- An attempt **passes** if its score is at least `rubric.POLISH_AT` (85).
- `best_level_passed` is the highest level passed on that chunk as its own assignment.
- A chunk is **mastered** once it passes at `full` level. It stays mastered: a later regression doesn't un-master
  it. `relearn_count` counts how many times the learner was sent back below full level on it after mastering it.
- A pass on the **whole excerpt at full level** marks every chunk mastered.
- `summarize` merges runs of identical consecutive attempts, e.g. `"attempts 12–14: bars 7–8, full: 80, 80, 78 →
  repeat ×3"`, so the whole history fits in a few lines.

### A2. Agent tools (`tutor/tutor_agent.py`)

- `get_learner_history` returns, in place of the last 8 raw attempts:
  - `attempts_so_far`
  - `mastery`: the table from A1
  - `history_summary`: `summarize` over the **full** history
  - `last_attempts`: the 3 most recent raw attempts
  - `recurring_mistakes`: as now
  - `pending_refresher`: the `return_to` assignment if a refresher is in progress, else null
- `compare_to_assignment` adds two fields to each candidate mistake: `chunk` (index, via piece time) and
  `in_mastered_chunk` (bool). It also adds a top-level `mistakes_by_chunk` summary with mastered/unmastered marked.

### A3. Refresher decision and state

- Add `"refresher"` to `DECISIONS`. It means "assign mastered chunk N at full level, then resume".
- When the agent picks `refresher`, `run_tutor_turn` stores `progress["return_to"] = <the assignment just
  attempted>`. Usually that's the whole excerpt at full level.
- On the next turn, if `return_to` is set:
  - **Refresher passes:** the prompt tells the agent to assign `return_to` with decision `next_chunk`, and
    `return_to` is cleared.
  - **Refresher fails:** the normal ladder applies (`easier` to intermediate, and so on), and `return_to` stays set.
    Once that chunk is back at full level, the agent assigns `return_to` instead of the next chunk.
- `return_to` is cleared whenever the agent assigns it.

### A4. Prompt changes (`SYSTEM`)

Replace the "Whole excerpt at full level, chunk band" rule with:

- Look at `mistakes_by_chunk` together with the mastery table.
- If most real mistakes are in **mastered** chunks: decision `refresher` on the chunk with the most mistakes.
  Feedback names that it was learned before and this is a quick refresher.
- If mistakes are in **unmastered** chunks: `beginner_lesson` at the **first unmastered chunk**. The level is
  `beginner` unless that chunk's `best_level_passed` is higher, in which case start one level above it.
- `beginner_lesson` at chunk 0 only when no chunk is mastered.
- After a chunk lesson's `next_chunk` at full level, skip chunks that are already mastered. If all are mastered,
  assign the whole excerpt at full level.
- Existing rule kept: if the same mistake keeps coming back, say so and focus on it.

### A5. Memory location parameter

`tutor/tools/memory.py` uses the module global `ROOT = Path("memory_store")`. Add an optional `root: Path | None`
argument to `read`, `write`, `read_progress`, `write_progress` and `reset`, and a `memory_root` argument to
`run_tutor_turn`, which threads it through and also uses it for transcripts. Defaults are unchanged. This lets the
harness isolate each tree node.

---

## Part B: Scenario harness

### B1. Faked attempts: synthetic MIDI takes (`eval/scenarios/synth_take.py`)

```python
def make_take(piece, assignment, score: int, errors_in: list[int] | None, seed: int) -> tuple[Path, float]
```

- Start from `assignment_target(piece, assignment).notes`. Add mistakes (wrong pitch, missed note, extra note,
  reusing `data/make_perturbations.perturb` where it fits) only at notes whose piece time falls in the `errors_in`
  chunks. `errors_in` defaults to every chunk the assignment covers.
- Score the take with the real pipeline (oracle transcription → `find_errors` → `rubric.score`, all mistakes
  counted). Add or remove mistakes until the score is within ±5 of the requested one, at most 50 tries.
  Return the MIDI path and the score it actually reached.
- `score: 100` means the exact target notes.
- Deterministic for a given `(assignment, score, errors_in, seed)`, so identical nodes produce identical files and
  hit the LLM cache.
- If `errors_in` chunks lie outside the assignment, the outcome **does not apply** at that node and is skipped.

The agent then runs unchanged on the `.mid`. MIDI is read exactly, so every tool output stays consistent.

### B2. Scenario file (`eval/scenarios/*.json`)

```json
{
  "name": "regression_after_mastery",
  "start": "all_chunks_mastered",
  "depth": 3,
  "max_nodes": 40,
  "outcomes": {
    "pass":     {"score": 100},
    "close":    {"score": 88},
    "shaky":    {"score": 65},
    "fail":     {"score": 35},
    "slip_7_8": {"score": 60, "errors_in": [3]}
  },
  "seed": 0
}
```

`start` is a preset name or a path to a state folder. JSON, not YAML, so no new dependency is needed.

**Presets** (`eval/scenarios/presets.py`) build a synthetic `progress` history with plausible scores, so mastery is
derived the same way as for real learners:

- `fresh`: no history.
- `all_chunks_mastered`: each chunk passed beginner → intermediate → full; assignment is the whole excerpt at full.
- `stuck_on_chunk_3`: chunks 0–2 mastered; chunk 3 at full with three repeats at around 80.
- `chinmay_2026_11_06`: copied from `experiments/2026-11-06_chinmay_rondo/state/`.

A `start` path loads `<learner>.progress.json` and `<learner>.json` from that folder.

### B3. Tree exploration (`eval/scenarios/run.py`)

- A node holds: its path of outcome names from the root, a memory folder (a copy of its parent's), the assignment
  it was given, the synthetic take, and the agent's result (`run_tutor_turn` output with `memory_root` set to the
  node's folder).
- Breadth-first up to `depth`, stopping at `max_nodes`. Children are created for each outcome that applies to the
  node's next assignment.
- Before running: print the node count (upper bound), an estimated cost (count × $0.04, or the mean cost per turn
  from the ledger), and the remaining budget, then ask for confirmation. `--yes` skips the prompt.
- **Dedup:** nodes with the same (memory content hash, outcome) reuse one result.
- Nodes run sequentially in v1. Node folders are independent, so running them in parallel later is safe.
- A node where the agent errors or doesn't finish is recorded with the error and not expanded.
- CLI: `python -m eval.scenarios.run eval/scenarios/regression_after_mastery.json [--depth N] [--yes]`. Arguments
  override the file.

### B4. Flags (`eval/scenarios/flags.py`)

Computed per node from the parent's mastery table and the node's decision:

| Flag | Condition |
|---|---|
| `relearn_mastered` | The next assignment is a mastered chunk below `full`, and no refresher is in progress (`return_to` is unset in the node's memory before the attempt). Inside a refresher that failed, stepping back up the levels is allowed |
| `regressed_to_start` | The next assignment is chunk 0 at beginner while at least one chunk is mastered |
| `loop` | The same assignment for the 3rd consecutive time on this path with no score improvement |
| `ignored_rule` | The decision differs from the rule-based expectation for this band and state (informational; deviations are allowed if explained) |

`ignored_rule` uses a small reference policy in `flags.py` that encodes A4. It is used only for flagging, never to
decide.

### B5. Output

`runs/scenarios/<name>/<timestamp>/`:

- `tree.json`: nodes `{id, parent, path, outcome, assignment, take_score, decision, next_assignment, reason,
  feedback, rubric, mastery_before, flags, cost, transcript}`
- `nodes/<id>/`: memory folder and transcript JSON (existing transcript format)
- `summary.md`: counts of each flag, plus every flagged path written out as one line

### B6. GUI page (`gui/views/scenarios.py`)

New **Scenarios** page under the existing eval section in `gui/app.py`:

- Pick a run folder (and optionally start a new run from a scenario file, with the cost confirmation).
- A collapsible tree: each node shows `outcome → decision → next assignment`, the take score, and flag badges.
  Expanding a node shows the reason, feedback, the mastery table before the attempt, and the tool trace.
- A **flagged only** filter keeps only paths that contain a flag.
- **Compare two runs** of the same scenario (before and after the memory change), matching nodes by path and showing
  where the decisions differ.

---

## Testing

- `tests/test_mastery.py`:
  - Chinmay's real history gives chunks 0, 2 and 3 mastered; bars 3–4 were passed only at beginner, because on attempt 6 the agent skipped from bars 3–4 beginner to bars 5–6.
  - `relearn_count` increments correctly.
  - A whole-excerpt pass masters everything.
  - `summarize` merges repeats.
  - `locate` maps whole-excerpt mistakes to chunks.
- `tests/test_synth_take.py`: for several (assignment, score, errors_in) pairs, the reached score is within ±5, the
  mistakes lie only in the requested chunks, and the take is deterministic.
- `tests/test_scenarios.py`, with a stubbed `run_tutor_turn` (no LLM):
  - tree shape, depth and `max_nodes`
  - outcomes that don't apply are skipped
  - memory isolation: a child's writes don't affect its sibling
  - dedup
  - each flag fires on a hand-built case
- `tests/test_tutor_agent.py`: extended for the new history fields, candidate `chunk` tags, the `refresher`
  decision and the `return_to` lifecycle.

## Success criteria

- On `regression_after_mastery` and `chinmay_2026_11_06` trees at depth 3, the post-change agent has **zero**
  `relearn_mastered` and `regressed_to_start` flags. The baseline run is expected to show them, reproducing
  attempt 16.
- `loop` flags don't increase compared with the baseline.
- All existing tests pass.

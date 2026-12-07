# Mastery Memory and Scenario Harness: Implementation Plan (2026-12-07)

Implements `docs/superpowers/specs/2026-12-07-mastery-memory-and-scenario-harness-design.md` on branch
`improvements`. Each step is test-first, and ends with `pytest -q` green and a commit.

**Ordering constraint:** the baseline trees (Phase 2) must run **before** any change to `SYSTEM`, the tool
definitions or `get_learner_history` output. Those are part of the LLM request, so the baseline must run on the
current agent, exactly as it behaved at `716548d`. Phase 1 only adds the `memory_root` plumbing, which doesn't change
any request.

## Phase 1: Harness, against the current agent

1. **Memory root parameter** (`tutor/tools/memory.py`, `tutor/tutor_agent.py`):
   - Add `root: Path | None = None` to `read`, `write`, `read_progress`, `write_progress` and `reset`. When it's
     `None`, use the module `ROOT` at call time, so existing `monkeypatch.setattr(memory, "ROOT", ...)` tests keep
     working.
   - Add `memory_root: Path | None = None` to `run_tutor_turn` and `current_assignment`. Thread it to every memory
     call and to `TutorSession`, since `get_learner_history` reads memory. When it's set, transcripts go to
     `memory_root / "sessions"`.
   - Test: two turns with different roots don't see each other's progress. Test: a stubbed-LLM turn builds a
     request byte-identical to before. Snapshot `messages[0]` and the tools, and compare them with the values at
     `HEAD`.
2. **Synthetic takes** (`eval/scenarios/__init__.py`, `eval/scenarios/synth_take.py`):
   - Write `make_take(piece, assignment, score, errors_in, seed, out_dir) -> (Path, float)`.
   - Mistake types are wrong pitch, missed and extra only. Timing errors are left out because the rubric's timing
     tolerance makes them noisy to tune. Mistakes go only at notes whose piece time
     (`tgt.to_piece_time`) is in an `errors_in` chunk; extra notes go inside the span of those chunks.
   - Search: start with k = round((100 − score)/100 × n_notes) mistakes, score with
     `find_errors` + `rubric.score`, and adjust k by ±1 until within ±5. If adjusting k can't get there, reseed.
     Give up after 50 tries and return the closest take.
   - Save with `notes.save_midi`. The filename includes a hash of the arguments, so the same arguments always give
     the same file.
   - Return `None` when `errors_in` doesn't overlap the assignment's chunks.
   - Tests (`tests/test_synth_take.py`), on the whole excerpt and on chunk 0 and 3 at each level, for scores 35, 65,
     88 and 100: the score is within ±5, mistakes are only in the requested chunks, and output is deterministic.
     `score=100` gives exactly the target notes. A non-overlapping `errors_in` gives `None`.
3. **Presets** (`eval/scenarios/presets.py`):
   - `build(name, root, learner="sim") -> None` writes `<learner>.progress.json` (and an empty mistake log) under
     `root`.
   - Presets: `fresh`, `all_chunks_mastered`, `stuck_on_chunk_3`, and `chinmay_2026_11_06` (which copies
     `experiments/2026-11-06_chinmay_rondo/state/` and renames the learner key). History rows use the existing
     format `{assignment, score, band, decision, feedback, reason, next_assignment, recording}`.
   - A `start` value that's an existing path is copied as is.
   - Test: each preset loads through `memory.read_progress(..., root=...)` with the expected final assignment.
4. **Flags** (`eval/scenarios/flags.py`):
   - Write `flags(mastery_before, return_to_before, attempt, result, path_history) -> list[str]` for
     `relearn_mastered`, `regressed_to_start`, `loop` and `ignored_rule`.
   - It needs a mastery table, so write **`tutor/mastery.py` now**:
     - `chunk_of`, `mastery`, `locate`, `regressions` and `summarize`, as in spec A1, with tests
       (`tests/test_mastery.py`).
     - Chinmay's history gives chunks 0, 2 and 3 mastered (bars 3–4 only at beginner).
     - `relearn_count` counts drops below full after mastery.
     - A whole-excerpt pass masters everything.
     - `summarize` merges repeated attempts.
     - `locate` maps whole-excerpt mistakes to chunks.

     It's pure and not wired into the agent yet, so the baseline is unaffected.
   - The reference policy for `ignored_rule` encodes spec A4.
   - Tests: one hand-built case per flag fires, and one clean case has no flags.
5. **Tree runner** (`eval/scenarios/run.py`, `eval/scenarios/__main__.py`):
   - Load the scenario JSON and apply CLI overrides (`--depth`, `--max-nodes`, `--yes`, `--label`).
   - Output goes to `runs/scenarios/<name>/<timestamp>-<label>/`. Build the start state into `nodes/root/memory`.
   - Breadth-first queue of `(node_id, parent_memory_dir, path)`. For each node:
     - copy the parent's memory into `nodes/<id>/memory`
     - read the current assignment
     - work out `mastery_before` and `return_to_before`
     - for each outcome, call `make_take` (skip it if `None`)
     - call `run_tutor_turn(learner, take, memory_root=…)`
     - compute flags and append the node to `tree.json` (written after every node, so a partial run is still
       viewable)
   - Children: one per applicable outcome, until `depth` or `max_nodes`. A node with an error isn't expanded.
   - Dedup on (sha256 of the memory folder contents, outcome name): reuse the cached result and copy the memory
     folder.
   - Confirmation before running: an upper-bound node count × mean `cost_usd` per tutor turn from
     `llm.read_ledger()` (fallback $0.04), plus the remaining budget. Abort on a non-`y` answer unless `--yes`.
     `BudgetExceeded` stops the run cleanly.
   - Write `summary.md`: a count of each flag, and each flagged path as
     `pass → fail → slip_7_8: refresher(bars 7–8, full) → ...`.
   - Tests (`tests/test_scenarios.py`), with `run_tutor_turn` monkeypatched to a deterministic stub that follows the
     reference policy and writes progress through the real memory functions:
     - tree size for depth 2 with 3 outcomes is 3 + 9 nodes
     - `max_nodes` cap
     - outcomes that don't apply are skipped
     - sibling memory isolation
     - a dedup hit
     - `tree.json` schema
     - the confirmation prompt is skipped with `--yes`
6. **Scenario files** (`eval/scenarios/regression_after_mastery.json`, `chinmay_replay.json`, `fresh_learner.json`,
   `stuck_on_chunk_3.json`):
   - Outcomes: `pass`, `close`, `shaky`, `fail`, plus `slip_7_8` and `slip_1_2` where relevant.
   - Depth 3, with `max_nodes` set so each file costs about $2 or less.
7. **GUI page** (`gui/views/scenarios.py`, registered in `gui/app.py` next to "Eval runs"):
   - Pick a run, then show a nested `st.expander` tree. Each node's header is
     `outcome (take score) → decision → next assignment`, with flag badges.
   - The body shows the reason, the feedback, the mastery table (`st.dataframe`) and the tool trace (reusing the
     existing trace component from `gui/components.py` if it fits).
   - A "flagged paths only" toggle.
   - A "compare with" run selector: match nodes by `path` and highlight differences in decision or next
     assignment.
   - A "new run" form: pick a scenario file and depth, show the cost estimate, then launch through `gui/jobs.py` if
     its interface fits, otherwise a subprocess.
   - Test: AppTest smoke test on a fixture run folder (in `tests/test_gui.py`).

## Phase 2: Baseline

8. **Run the baselines** on the current agent: `python -m eval.scenarios regression_after_mastery --label baseline`
   and `chinmay_replay --label baseline` (about $4 total). **Ask the user before spending.**
   - Check that `chinmay_replay` reproduces the attempt-16 behaviour (`regressed_to_start` or `relearn_mastered`
     flagged).
   - Copy the runs to `experiments/2026-12-07_scenarios_baseline/`, plus a short README. Commit.

## Phase 3: Mastery memory in the agent

9. **History tool** (`tutor/tutor_agent.py`): `get_learner_history` returns `attempts_so_far`, `mastery`,
   `history_summary` (full history), `last_attempts` (3), `recurring_mistakes` and `pending_refresher`. Update the
   tool description. Tests: the new fields on a seeded history, and Chinmay's state shows chunks 0, 2 and 3 mastered.
10. **Chunk tags on mistakes:** `compare_to_assignment` adds `chunk` and `in_mastered_chunk` to each candidate, and a
    top-level `mistakes_by_chunk`. Test on a whole-excerpt take with mistakes only in bars 7–8.
11. **Refresher decision and `return_to`:**
    - Add `refresher` to `DECISIONS`.
    - In `run_tutor_turn`: on `refresher`, set `progress["return_to"]` to the attempted assignment. Clear it when
      the next assignment equals `return_to`.
    - In `finish_turn`: reject `refresher` when the next assignment isn't a mastered chunk at full level, with an
      error message the agent can correct (the existing pattern for invalid assignments).
    - Tests, with a stubbed LLM:
      - refresher, then pass, returns to the whole excerpt and clears `return_to`
      - refresher, then fail, keeps `return_to` set
      - an invalid refresher is reported back
12. **Prompt** (`SYSTEM`): replace the whole-excerpt chunk-band rule with the rules in spec A4, and describe
    `refresher`, `pending_refresher` and `mistakes_by_chunk`. Mention that chunks that are already mastered are
    skipped on `next_chunk`. Keep the rest of the prompt unchanged.
13. **Prompt check without cost:** the stubbed-LLM tests from step 11 pass. Run the full suite.

## Phase 4: After-change comparison

14. **Re-run** the same two scenarios with `--label mastery` (about $4, **ask first**).
    - Compare with the baseline on the GUI compare view.
    - Success: zero `relearn_mastered` and `regressed_to_start` flags, and no more `loop` flags than the baseline.
    - If any remain, read those nodes' transcripts, adjust the prompt (step 12), and re-run only the affected
      scenario. Report what changed.
15. **Write up:** add `experiments/2026-12-07_scenarios_mastery/` with a README that has a before/after flag table
    and two or three example paths, including the attempt-16 replay. Add a README section on the harness (how to
    write a scenario, run it and view it).
16. **Final:** run `pytest -q`, then commit. Push `improvements` and open a PR only if the user asks.

## Risks

- **Score tuning:** a score of 88 on a 7-note chunk can't be hit exactly, because each mistake is worth about 14
  points. Tolerance is ±5, or one mistake's worth when that's bigger. The node records the score actually reached,
  and flags use that.
- **Tree size:** 5 outcomes at depth 3 is 155 nodes. The `max_nodes` cap and confirmation keep cost bounded. Use 3
  or 4 outcomes per scenario.
- **LLM non-determinism:** the cache makes re-runs identical, but a fresh run can branch differently. Baseline and
  after-change runs are each a single sample. Note this in the write-up.

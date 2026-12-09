# Evals, Trajectories and Ablations: Implementation Plan (2026-12-09)

Implements `docs/superpowers/specs/2026-12-09-evals-trajectories-and-ablations-design.md` on branch `improvements`.
Each step is test-first and ends with `pytest -q` green and a commit.

**Ordering constraints.**
- **`PARAMS` are frozen before any paid run.** Phases 1–2 are free. Step 6 calibrates the parameters and commits
  them with a `FROZEN = True` marker. After that, any change to `PARAMS` means re-running every system.
- **`memory_window=None` must produce byte-identical tool output.** Existing `.llm_cache` entries and the demo then
  stay valid. A test checks this.
- **Every paid step asks the user first,** with the `--dry-run` estimate.

## Phase 0: Setup

1. **Budget.** Set `TUTOR_BUDGET_USD=120` in `.env`. It isn't committed; tell the user. Add
   `TUTOR_PARSER_MODEL=anthropic/claude-haiku-5.5` and `TUTOR_JUDGE_MODEL=openai/gpt-5.5` to `.env.example`.

## Phase 1: The learner (free)

2. **Shared mistake generator.** Move the per-note mistake code out of `SimLearner.play` (`examples/rondo_learner.py`)
   into `apply_mistakes(notes, wrong_idx, rng, tgt)` and `apply_tempo(notes, level_profile, reps, rng)`. `SimLearner`
   calls them. Test: `SimLearner.play` gives the same output as before, for a fixed set of (level, seed, chunk, rung,
   reps).
3. **`eval/sim/learner.py`: state and playing.**
   - `PARAMS` dict, `FeedbackLearner(level, seed)` with `r_slow` and `r_full` arrays over `piece.melody`, and initial
     values from the level skill and `difficulty()`.
   - `play(assignment, session, attempt) -> list[Note]` through `assignment_target`. Notes in the target are mapped
     to melody indices with `to_piece_time`. Notes thinned at beginner level don't exist in the target.
   - Tests:
     - deterministic;
     - a perfect learner plays the target exactly;
     - a slow level uses `r_slow`.
4. **Updates.** `update(assignment, true_errors, action)` implements budget, weights, false flags, overload,
   diminishing returns and tempo transfer, exactly as in spec C1. `session_break()` implements forgetting and weak
   relapse. Tests, one per rule in the spec's testing list.
5. **`true_score()`.** The expected rubric total for the whole excerpt at full tempo: each part's expected error
   count is `Σ(1 − r_full)` split by `MISTAKE_TYPES` weights, then `rubric` part formula. Tests:
   - a perfect learner scores 100;
   - the score rises monotonically with `r_full`;
   - it agrees (±5) with the mean rubric score of 200 sampled takes.

## Phase 2: Systems and runner without LLM calls (free)

6. **`eval/sim/actions.py`.** `Action` dataclass, the 9 shared actions, `to_shared(raw_decision, prev_assignment,
   next_assignment)`, and the mapping table. Table test over every agent decision and every rules action.
7. **`policies.py`: `RulesTutor`, `OracleTutor` and a calibration-only `RepeatWholeTutor`.**
   - Every system aligns with `find_errors` where the spec says so.
   - Flagged mistakes are converted to piece time with `tgt.to_piece_time`.
   - Tests on hand-built states:
     - rules under 50 → chunk 0 beginner;
     - 50–84 → whole intermediate;
     - 85 or above at whole full → polish;
     - the oracle picks the weakest chunk and the matching drill.
8. **`eval/sim/run.py`.**
   - `run_lesson(system, level, seed) -> path`, with sessions and attempts, rows as in spec C3, resumable, and
     `--dry-run` cost estimate. The estimate uses the mean cost per turn from the ledger for each tag, times the cap.
   - Ground truth for "true errors" is the learner's own record of which notes it got wrong in this take. Alignment
     isn't used, so a system's diagnosis is compared with the truth, not with another algorithm.
   - Test: a 2-attempt lesson with rules and oracle writes the expected rows.
9. **Calibration (`python -m eval.sim.calibrate`).**
   - Prints the four calibration checks from spec C1 using `RepeatWholeTutor`, chunk-only practice and `OracleTutor`.
   - Adjust `PARAMS` until the checks pass, then set `FROZEN = True`.
   - Commit the script output to `runs/sim/calibration.txt`.
   - Show the user the calibration table before moving on.
10. **Free runs.** `rules` and `oracle` for 3 levels × 3 seeds. Sanity check: the oracle beats rules on area under
    the curve at every level. If not, the learner model is wrong: stop and report.

## Phase 3: LLM systems (recorded-response tests; smoke run is paid)

11. **`memory_window`** in `tutor/tutor_agent.py`, as in spec C2. Tests (`tests/test_memory_window.py`):
    - `None` gives byte-identical `get_learner_history` and `compare_to_assignment` output on the existing presets;
    - `k = 0` and `k = 5` hide older mastery, stuck state and recurring mistakes;
    - `return_to` and `drill_return` survive at `k = 0`;
    - existing tests stay green.
12. **`AgentTutor(memory_window)`.** Wraps `run_tutor_turn` with a temporary `memory_root` per lesson and the
    session-break line in the first user message. When the window is set, `run_tutor_turn` gets an extra
    `intro_note` argument; the default is empty, so the request is unchanged. Test with a stubbed `tool_loop`.
13. **`WorkflowTutor` and `SingleLLMTutor` + parser.**
    - Prompts live in `eval/sim/prompts.py`.
    - The parser uses `response_format` JSON schema through `llm.chat(model=PARSER_MODEL, tag="sim_parser")`.
    - Tags: `sim_workflow`, `sim_single`.
    - Tests use recorded responses, including malformed JSON and bars that don't exist; both fall back to repeat.
14. **Smoke run (ask first, about $1.50).** One intermediate seed-0 lesson, capped at 8 attempts, for `workflow`,
    `single_llm` and `agent_mall`. Read the trajectories by hand: sensible decisions, flags mapped to the right
    notes, session-break line present. Fix wiring bugs only; no prompt or `PARAMS` changes.

## Phase 4: Main runs (paid; ask first, about $40)

15. `python -m eval.sim.run --systems workflow single_llm agent_mall agent_m5 agent_m0 --levels nearly_there
    intermediate struggling --seeds 3`.
    - Run in the background, resumable.
    - Report spend after each system.
    - If `BudgetExceeded` fires, stop and ask; don't drop seeds silently.

## Phase 5: Analysis and sensitivity (free)

16. **`eval/sim/analyze.py`.**
    - Metrics, CIs and seed-paired differences from spec C4, and the success-criterion verdict per (baseline, level).
    - Plots 1–6, styled with the dataviz skill's palette guidance, as PNG + CSV in `runs/sim/report/`.
    - `summary.json` and a `report.md` with the tables.
    - Tests on a synthetic set of trajectories: CI math, carry-forward of the last value for area under the curve,
      censoring.
17. **`eval/sim/sensitivity.py`.** Spec C5, plus plot 7. Replaying recorded actions uses the recorded
    `next_assignment`, flags and tip types in order. Tests: replay of the rules system reproduces the rules
    re-run exactly at the base `PARAMS`.

## Phase 6: Scenarios and judge (paid; ask first, about $7)

18. **`eval/sim/scenarios.py`.**
    - Build the 26 scenarios with `make_take` and the presets. Presets for "slipped" and "after a break" are new,
      built from `FeedbackLearner` states.
    - Render audio for each take with the existing synth (`C.wav_bytes`).
    - Collect every system's response.
    - Test: the counts per situation and each realized score within ±5 of its target.
19. **`eval/sim/judge.py`.** Automatic metrics plus the judge (absolute scores, and blind side-by-side choices asked
    in both orders), as in spec C7. Tests with recorded judge output: order-consistency logic, tie handling.

## Phase 7: Labeling and agreement

20. **`gui/label_view.py`.**
    - Developer-section page: resumable, with a progress bar and the item order from spec C8.
    - AppTest: the page loads, a label saves, and reloading resumes at the next item.
21. **Chinmay labels** (about 20 minutes). Hand off with the exact command:
    `streamlit run gui/app.py` → Developer → Label.
22. **`eval/sim/agreement.py`.** The statistics in spec C8 and the confusion-matrix plot. Tests on synthetic labels:
    κ, self-consistency.

## Phase 8: Write-up

23. Archive to `experiments/2026-12-09_evals/` with a README:
    - headline table and figures;
    - the per-situation Q5 table;
    - 2–3 trajectory excerpts that show *why* the agent wins or loses, quoting its decisions;
    - limitations: simulator assumptions, a single labeler, sensitivity replay being approximate.

    Update the README's evaluation section and commit. Pushing `improvements` waits for the user's go-ahead.

## Risks

- **Calibration can't meet all four checks at once.** Report which one fails and why, and ask before relaxing it.
- **The agent loses at some level.** It's reported as is (the success criterion is fixed). No prompt tuning against
  the eval.
- **Agent cost is higher than estimated** (struggling learners hit the 32-attempt cap). The dry-run estimate before
  Phase 4 bounds it, and the `agent_m0` runs go last so the headline `agent_mall` is done first.
- **The teammate spends on the same key at the same time.** Check `limit_remaining` on the key before Phase 4 and
  Phase 6.

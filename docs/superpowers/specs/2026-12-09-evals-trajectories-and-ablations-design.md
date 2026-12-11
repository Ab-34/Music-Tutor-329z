# Evals: simulated trajectories, baselines, memory ablations, human alignment

Date: 2026-12-09 · Branch: `improvements`. Builds on `2026-11-05-rubric-and-lesson-loop-design.md`,
`2026-12-07-mastery-memory-and-scenario-harness-design.md` and `2026-12-07-drills-and-technique-tips-design.md`.

## Problem

Reviewers and TAs found the evaluation too weak. The lesson-loop comparison (`eval/run_lessons.py`) uses a
simulated learner (`examples/rondo_learner.py`) that improves only with repetition: its mistake rate is
`base · difficulty · exp(-rate · reps_on_chunk)`. It ignores *what* the tutor said, so a perfect scheduler is the best
possible tutor and fixed rules can match the agent. The 2026-11-05 run had rules at 84.9 and the LLM coach at 77.7
on struggling learners. There is no single-LLM baseline, no memory ablation, no measure of teaching quality and no
check against human judgement.

## Questions this answers

- **Q1.** Does the agent beat a single LLM call, an LLM workflow whose decisions come from fixed rules, and pure rules?
- **Q2.** Does it reach a given quality in fewer steps and less practice time, and is it better after a fixed budget?
- **Q3.** How does the size of the agent's memory window (none / last 5 / full trajectory) change results?
- **Q4.** Is the teaching better on several dimensions, not just the final score?
- **Q5.** How often do the agent's decisions match what a human teacher would choose, and in which situations?

## Non-goals

- More pieces than the Rondo excerpt.
- An LLM playing the learner (rejected: costly, noisy, hard to defend as human-like).
- Restructuring `tutor_agent.py` into a gym environment.
- Changing the agent's prompt or behaviour. The only agent change is a `memory_window` setting that defaults to
  the current behaviour.
- More than one human labeler.

## Decisions taken

| Decision | Choice |
|---|---|
| Seeds | 3 per (system, level) |
| Learner levels | nearly_there, intermediate, struggling |
| Memory settings | agent with memory window 0 / 5 / all |
| Learner model | rules from learning research, frozen parameters, sensitivity sweep |
| Free text | turned into structured fields only for the single-LLM baseline (cheap parser call) |
| Sessions | up to 4 sessions × up to 8 attempts, with forgetting between them |
| Single-LLM input | raw target notes and played notes as text; no alignment, tools or history |
| Oracle | included, as the upper bound |
| Labeler | Chinmay only, about 20 minutes |
| Model | `anthropic/claude-sonnet-5.5` for every tutor system; parser `anthropic/claude-haiku-5.5`; judge from another family (`openai/gpt-5.5`) |
| Budget | OpenRouter key has $150.97 left; set `TUTOR_BUDGET_USD=120`; main runs about $40, Q4/Q5 about $7 |

## Layout

```
eval/sim/
  learner.py     FeedbackLearner: per-note reliability, attention budget, sessions, forgetting, PARAMS (frozen)
  actions.py     Action dataclass, shared 9-way action set, mapping from each system's decisions
  policies.py    RulesTutor, WorkflowTutor, SingleLLMTutor (+ parser), AgentTutor(memory_window), OracleTutor
  run.py         runs one lesson (sessions × attempts) → runs/sim/<system>/<level>_s<seed>.jsonl
  analyze.py     metrics, CIs, plots → runs/sim/report/*.png + *.csv + summary.json
  sensitivity.py ±50% sweeps of PARAMS
  scenarios.py   builds the 26 fixed Q4/Q5 scenarios and every system's response to them
  judge.py       Q4 automatic metrics + LLM-as-judge (absolute scores and blind side-by-side choices)
gui/label_view.py  Q5 labeling page (Developer section) → runs/labels/chinmay.jsonl
eval/sim/agreement.py  Q5 agreement statistics
tests/test_sim_*.py
```

`examples/rondo_learner.py` and `eval/run_lessons.py` stay as they are.

## C1. The simulated learner (`eval/sim/learner.py`)

**State.** For every note *i* of the excerpt melody: reliability at slow tempo `r_slow[i]` and at full tempo
`r_full[i]`, both in [0, 1]. The starting value comes from the level's base mistake rate and the local difficulty
(`difficulty()` from `rondo_learner.py`). The level's fixed weak spots (`weak_times`) start at a low reliability.

**Playing.** For an assignment (scope, level, optional drill), the notes of the target come from
`tutor_agent.assignment_target`. Note *i* is wrong with probability `1 − r`. At beginner or intermediate level
(60 bpm), `r = r_slow`, otherwise `r_full`. Thinned notes at beginner level aren't played. The mistake kind, its
size and tempo jitter reuse the generator in `rondo_learner.py`, which becomes a shared helper. Takes are
deterministic given (level, seed, session, attempt).

**Improvement after an attempt.** It uses a fixed attention budget `B` (a PARAM):

1. Every note *i* in the assigned passage gets weight `w_i = 1`, with these changes:
   - × `TARGET_BOOST` (3) if the tutor flagged a mistake within ±1 beat of *i* and that mistake is real.
   - A flagged spot with no real mistake within ±1 beat is a **false flag**. It gets weight `TARGET_BOOST` but
     yields no gain, so it uses up budget for nothing.
   - × `DRILL_FIT` (1.5) for notes in the drill window when the drill type matches the mistake type at its spot.
     A mismatched drill gets `DRILL_MISFIT` (0.5). The matching table is the one in `tutor_agent.SYSTEM`'s
     "Which drill fits" list.
   - × `REPEAT_DECAY ** k` (0.7^k), where *k* is how many times in a row the same tip type was given at this spot.
     A different tip type resets *k*.
2. **Overload.** If the passage's load (notes per second × number of notes ÷ the level's capacity) is above 1,
   the budget is multiplied by `1 / load²`.
3. **Share and gain.** Each note's share is `s_i = B · w_i / Σw`. Its gain is `g_i = s_i · (1 − r_i)`.
4. **Applying the gain.** A slow-tempo attempt adds `g_i` to `r_slow[i]` and `TEMPO_TRANSFER · g_i` (0.5) to
   `r_full[i]`. A full-tempo attempt adds `g_i` to `r_full[i]` and to `r_slow[i]`.

**Sessions and forgetting.** At each session break, for every note,
`r ← r_start_of_session + (r − r_start_of_session) · retention`, with
`retention = 1 − FORGET / (1 + sessions_practised[i])`. Weak spots additionally lose `WEAK_RELAPSE` of their gain.

**Calibration (done once, before any LLM system runs).** `PARAMS` is set so that:
- one attempt at a 2-bar chunk raises the rubric score on that chunk by about 30 for an intermediate learner;
- one whole-piece attempt raises the whole-piece score by only 3–8 points;
- an intermediate learner repeating the whole piece at full tempo with no feedback plateaus at about 60–70 within
  32 attempts;
- the oracle (C2) reaches a true score of 85 or above for all three levels within the cap.

The calibration script and its output are committed. After the first LLM run, `PARAMS` is frozen; any change after
that means re-running every system.

**Ground-truth probe.** `true_score()` is the expected rubric score of the whole excerpt at full tempo, computed
from `r_full`. It uses the same rubric weights and thresholds, with expected mistake counts in place of sampled
ones. It's free, has no noise, the tutor never sees it, and it doesn't change the learner.

## C2. Systems (`eval/sim/policies.py`)

Interface: `decide(ctx) -> Action`. `ctx` carries the current assignment, the take (as notes and as a temporary
MIDI file), the session number and whether this attempt starts a session. `Action` carries:
- `next_assignment` (scope, level, optional drill);
- `flagged` (piece-time positions of the mistakes it calls real);
- `tip_kind`;
- `feedback` (text);
- `declared_done`;
- `raw_decision`;
- `cost_usd`.

| System | Decision | Flagged | Memory |
|---|---|---|---|
| `rules` | README band table: 85 or above polish (done at ≥ 97 on the whole piece at full tempo), 50–84 easier version of the whole piece, under 50 chunk lessons; inside a chunk, pass → harder or next chunk, two fails under 50 → easier; no drills. `tip_kind = note_names`, template feedback | all aligned mistakes (`find_errors`) | current lesson position only |
| `workflow` | same as `rules` | same as `rules` | same |
| `single_llm` | one Sonnet call with the assignment text, the target notes (`notes_to_text`) and the played notes, answering in prose; then one Haiku parser call fills a JSON schema with next scope, level, drill, flagged spots as bar and beat, `tip_kind` and done. Unparseable or invalid output → repeat the same assignment, with the failure logged | its bar and beat spots, mapped to piece time | none |
| `agent_m0/m5/mall` | `run_tutor_turn(..., memory_window=k)` with a temporary `memory_root` per lesson | `mistake_ids` → piece time | window *k* |
| `oracle` | assigns the passage with the lowest mean `r_full`; slow level if that mean is under 0.6, otherwise full; drill matching the weakest note's mistake type when its reliability is under 0.5; flags notes with `r` under 0.8; done when `true_score ≥ 90` | the truly weak notes | complete |

The only difference in `workflow` is one Sonnet call that, given the aligned mistakes and the rules decision,
writes the feedback and picks `tip_kind`.

**Agent change: `memory_window`.** `TutorSession` gets `memory_window: int | None = None` and a `visible_history`
property (`history[-k:]`, `[]` for k = 0, all of it for None). The following read `visible_history` instead of
the full history:
- `_mastery`, `get_learner_history` (summary, last attempts, attempt count);
- `stuck`, `strategies_tried`;
- the mastered tag in `compare_to_assignment`;
- the refresher check in `finish_turn`.

Recurring mistakes are rebuilt from the mistakes in `visible_history`, not from the cumulative log. `return_to`,
`drill_return` and the drill attempts in the current drill run stay visible at every *k*, so `resume` and the
refresher checks stay valid. `run_tutor_turn` passes the setting through. Saving is unchanged: full history is
still written, and only what the agent sees is windowed.

**Session breaks for every system.** The first user message (or the prompt input, for the single LLM) adds:
"This is the start of a new practice session, after a break of a few days."

## C3. Running lessons (`eval/sim/run.py`)

```
python -m eval.sim.run --systems rules workflow single_llm oracle agent_m0 agent_m5 agent_mall \
                       --levels nearly_there intermediate struggling --seeds 3
```

- Up to 4 sessions × 8 attempts. The lesson ends early when `declared_done`.
- After every attempt it records the attempt index, session, assignment, the take's rubric score on the assigned
  passage, `true_score()` before and after, the action, simulated practice seconds (the assigned passage's length
  at its tempo, plus a 3 s reset), true mistakes vs. flagged, and cost.
- Runs can resume: finished (system, level, seed) files are skipped. `BudgetExceeded` stops cleanly. A `--dry-run`
  flag prints the estimated cost.
- Free systems first, then `single_llm`, then the agents.

## C4. Metrics and plots (`eval/sim/analyze.py`)

Per level: mean ± 95% CI (t-distribution, n = 3), plus seed-paired differences between the agent and each baseline.

| Metric | Definition |
|---|---|
| final quality | `true_score` at the end of the lesson |
| score at a fixed budget | `true_score` after 16 attempts; after the median rules practice time |
| steps to mastery | first attempt with `true_score ≥ 85` (censored at the cap, shown as ">32") |
| time to mastery | the same, in simulated practice seconds |
| area under the curve | mean `true_score` over attempts 1–32 (carry the last value forward after the lesson ends) |
| premature finishes | `declared_done` with `true_score < 85` |
| diagnosis precision and recall | flagged vs. true mistakes, matched within ±1 beat |
| wasted attempts | attempts with no rise in `true_score` |
| recovery after a break | attempts after a session break until `true_score` is back to its value before the break |
| cost | $ per lesson; $ per point of `true_score` gained |

Plots, each saved as PNG plus a CSV of the data:
1. learning curves, true score vs. attempt (one line per system with a shaded CI, one panel per level, dashed lines
   at session breaks);
2. the same vs. simulated practice minutes;
3. steps and time to mastery, a dot plot with CIs;
4. gap closed: `(system − rules) / (oracle − rules)` per level;
5. memory ablation: final score and recovery after a break for `agent_m0/m5/mall`;
6. decision mix per system per situation, as stacked bars over the 9 shared actions;
7. sensitivity: system ranking by final score at ±50% of each PARAM.

**What counts as winning, fixed now.** "The agent beats baseline X at level L" means both final quality and area
under the curve are higher, with the seed-paired difference above 0 in 3 of 3 seeds. The report states every
result, including ties and losses.

## C5. Sensitivity (`eval/sim/sensitivity.py`)

Each PARAM is set to ×0.5 and ×1.5, one at a time:
- `rules`, `workflow` decisions and `oracle` are re-run in full, since they are free.
- The LLM systems' **recorded actions** are replayed against the changed learner without calling the LLM again.
  This is an approximation: the takes would differ, so later decisions might too. It's labeled as such in the plot.

The output is a ranking table and plot 7.

## C6. Fixed scenarios (`eval/sim/scenarios.py`)

There are 26 scenarios in 7 situations, built with `eval/scenarios/synth_take.py` and its presets:

| Situation | Count |
|---|---|
| far off, whole piece (about 35) | 4 |
| partway, whole piece (about 65) | 4 |
| close (about 90, one slip) | 4 |
| stuck (3rd fail at the same spot) | 4 |
| a mastered chunk slipped | 4 |
| inside a chunk lesson, pass or fail | 3 |
| just after a session break | 3 |

Each scenario stores the learner's progress and history, the assignment, the MIDI take, and the rendered audio for
the labeling page. Every system responds once. Agents run with a separate copy of memory per scenario. The oracle
uses the scenario's known mistakes as its truth. Output: `runs/sim/scenarios/responses.jsonl`. Cost: about $4.

**The shared 9 actions** (`actions.py`): `keep_polish`, `repeat`, `easier_level`, `smaller_passage`, `slow_down`,
`drill`, `refresher`, `move_on_harder`, `done`.
- `slow_down` is the same notes at 60 bpm (intermediate level). `easier_level` is fewer notes (beginner level).
- `smaller_passage` is whole piece → chunk.
- Each system's raw decision plus how the assignment changed maps to exactly one action. The mapping is a tested
  table.

## C7. Q4: teaching quality (`eval/sim/judge.py`)

**Automatic metrics** come from both the trajectories and the scenarios:
- diagnosis precision and recall;
- simplifying when it should (true score under 50 on the whole piece → `smaller_passage`, `easier_level` or
  `slow_down`);
- tip timing: in stuck states, a tip type not yet used at that spot; outside them, `note_names`;
- repeated advice: the same tip type at the same spot twice in a row.

**The LLM judge** (`openai/gpt-5.5`), on the 26 scenario responses:
- **Absolute scores, 1–5,** each with a one-line reason: specificity (bar, beat, notes), actionability (what to do
  and why), big picture (relates the fix to the shape of the piece), and tone.
- **Blind side-by-side choices** between the agent (`agent_mall`) and each baseline on every scenario, asked in
  both orders. A choice counts only if it agrees in both orders; otherwise it's a tie. The result is a win, tie or
  loss rate per baseline.
- The judge sees the scenario, the true mistakes and the feedback, but not the system's name.

Cost: about $3.

## C8. Q5: the labeling page (`gui/label_view.py`)

Items are shown in a fixed shuffled order and saved to `runs/labels/chinmay.jsonl` after each one, so a session can
stop and resume.

- **26 scenarios.** Each shows the assignment, a 3-line history, the mistake list and a play button for the take.
  1. Chinmay picks his own action from the 9 shared actions, plus an optional note.
  2. Then the distinct decisions from all systems appear, unlabeled and shuffled. He marks each one acceptable or
     not.
- **4 of the scenarios repeat** later in the order, to check his self-consistency.
- **5 pairs of feedback texts** (agent vs. a baseline): he picks the better one. These check the judge against a
  human.

The target is about 20 minutes. A progress bar shows the time remaining.

**Statistics (`eval/sim/agreement.py`):**
- exact match with Chinmay's action, per system and per situation;
- acceptable rate;
- Cohen's κ for each system against Chinmay;
- Chinmay's self-consistency on the 4 repeats;
- how often the judge's side-by-side choices agree with his;
- a confusion matrix of agent vs. Chinmay.

The report names the single-labeler limitation.

## Testing

- `test_sim_learner.py`:
  - plays are deterministic;
  - chunk practice beats whole-piece practice per attempt;
  - targeted practice beats untargeted;
  - a false flag gives no gain;
  - slow practice carries over partly;
  - forgetting lowers reliability, less for spaced practice;
  - `true_score` is 100 for a perfect learner.
- `test_sim_policies.py`:
  - rules and oracle decisions on hand-built states;
  - the single-LLM parser on recorded outputs, including malformed ones;
  - the action mapping table.
- `test_memory_window.py`: windowing hides older attempts from mastery, stuck and recurring mistakes, keeps
  `return_to` and `drill_return` visible, and `memory_window=None` matches the current behaviour (existing tests
  still pass).
- `test_sim_run.py`: a 2-attempt lesson with `rules` and `oracle` writes the expected rows.
- No test calls a paid LLM. LLM systems are tested with recorded responses.

## Run order and budget

1. Raise `TUTOR_BUDGET_USD` to 120.
2. Calibrate `PARAMS` and freeze them, then run `rules`, `workflow` (decisions only), `oracle`, and the sensitivity
   sweep. Cost: $0.
3. Run `workflow` feedback and `single_llm` (about $5), then `agent_mall`, `agent_m5`, `agent_m0` (up to about $35).
4. Build the scenarios, collect every system's responses, run the judge (about $7).
5. Chinmay labels (about 20 minutes), then compute agreement and run the analysis.
6. Write the eval section of the report from `runs/sim/report/`.

## Risks

- **The simulator favours whoever gets diagnosis right.** That is intended, since diagnosis is what a tutor is for,
  but the report says so. The sensitivity sweep bounds how much the results depend on `TARGET_BOOST`.
- **Agent failures** (tool loop not finishing): the lesson repeats the same assignment and logs a fallback, as
  `run_lessons.py` does. The fallback rate is reported.
- **The key is shared with a teammate.** `TUTOR_BUDGET_USD=120` leaves about $30 on the key.

## Amendments after calibration (2026-12-09, approved before any paid run)

Calibration exposed four places where the C1/C2 rules as written would have given unrealistic or self-defeating
behaviour. Each change applies identically to every system. `PARAMS` were frozen afterwards (`FROZEN = True`,
recorded in `eval/sim/calibration.json`, guarded by a test).

1. **No-feedback reach (`NO_FEEDBACK_REACH = 0.6`).** A note the tutor has never correctly flagged can close only
   60% of its starting gap to perfect. Without this, repeating the whole piece with no feedback at all reached
   95+, contradicting knowledge-of-results findings (Salmoni et al. 1984).
2. **Known trouble spots.** Once a note has been correctly flagged, or practised inside a drill, the learner knows
   it is a trouble spot: later practice on it isn't capped by (1), even in takes where it isn't flagged again.
   Without this, slow drills, which produce clean takes, taught almost nothing, so the model penalized good
   pedagogy.
3. **Smooth saturation.** A note's gain is `(1 − e^(−share)) · (ceiling − reliability)` instead of
   `min(1, share) · (1 − reliability)`. At the calibrated budget, the hard cap made `REPEAT_DECAY`, `DRILL_FIT`
   and `DRILL_MISFIT` have no effect on chunk practice.
4. **The oracle flags this take's true mistakes,** not every note under 0.8 reliability. Weak notes played
   correctly in a take would otherwise count as false flags against the upper bound.

**Calibrated values:** `BUDGET = 24`, `CAPACITY_SCALE = 1.0`, `NO_FEEDBACK_REACH = 0.6`; the other parameters are
as in C1. Level bases: 0.01 / 0.05 / 0.25, weak-note reliability 0.8 / 0.45 / 0.15.

| Check | Target | Result |
|---|---|---|
| Starting score: nearly there / intermediate / struggling | ~80 / ~40 / ~15 | 78.6 / 39.9 / 18.4 |
| One whole-piece attempt | +3 to +8 | +4.2 |
| Repeating the whole piece with no feedback, intermediate, 32 attempts | 60–70 | 69.9 |
| Oracle at the lowest level | ≥ 85 | 92.0 |
| One flagged chunk attempt | +22 to +38 | **+13.7 (missed; reported as is)** |

The chunk check misses because one attempt can only fully fix the mistakes visible in that take. Raising it would
mean weakening (1), which the plateau check depends on.

**Step 2 of the plan** (refactoring `rondo_learner.py`'s mistake generator into a shared helper) was dropped. The
new learner has its own sampler, so the old learner and its tests are untouched.

## Amendment: alignment versions (2026-12-09)

Testing the audio path showed the alignment's time map came from the overall note spans, so a single stray note
skewed it. On a perfect piano take transcribed by Basic Pitch, that produced 36 fake "timing" mistakes; on MIDI takes
it inflated mistake counts by about 0.4 per take. `align()` now tries several starting maps and refits without
outliers. Its mean |found − true| mistakes per take drops from 0.395 to 0.050 over 645 recorded MIDI attempts. This
is the product default (`TUTOR_ALIGN=v1`).

Decision (user, option 2): runs already started stay on the old alignment, kept as `TUTOR_ALIGN=v0`, which
reproduces all 677 recorded attempts exactly:
- **v0:** the MIDI main runs on seeds 0–2 (all seven systems) and the 26 scenarios with their responses and the
  judge (Q4/Q5).
- **v1:** the audio condition, and agent v2's development and held-out runs (seeds 3–5, every system re-run there).

The report states which alignment each result uses. MIDI seeds 0–2 vs held-out seeds 3–5 differ in alignment as
well as in seeds, so they are not pooled.

## Amendment: agent v2 outcome (2026-12-09)

Agent v2 (a principles-based prompt in place of v1's band table, same tools) was developed on seed 0 only: MIDI,
new alignment, one intermediate and one struggling lesson. Rule agreed in advance: run held-out seeds 3–5 only if
the last revision beats rules on the development seed.

| System | Intermediate final | Struggling final |
|---|---|---|
| Rules | 88.0 | 63.6 |
| v2 round 1 | 76.1 (said "learned" at 76) | 51.0 |
| v2 round 2: record every real mistake, drill only recurring spots, stricter "learned" | 83.6 (said "learned" at 83.6) | 61.3 |
| Oracle | 92.0 | 91.6 |

Round 2 doesn't beat rules, so the held-out runs were skipped. It is reported as a negative development result:
giving the LLM more freedom over scheduling made learning outcomes worse in this simulator. Diagnosis:
- it under-recorded mistakes;
- it spent attempts on drills, which are cheap in time but count as a full attempt;
- it declared the piece learned on take scores that ran ahead of true skill.

Data: `runs/sim/v2_dev/rev1`, `rev2`; prompt in `eval/sim/prompt_v2.py`.

# Stuck scenarios: after drills and technique tips

Same scenarios and depth as `experiments/2026-12-07_drills_baseline/`. The agent at `3fd12cd` has drills, tip
kinds, stuck detection and `get_spot_notes`. Model `anthropic/claude-sonnet-5.5`. All runs are flagged with the same
rules (`python -m eval.scenarios <run> --reflag`).

| Scenario | Run | Stuck and failed again | Same exercise again | `same_again` | `retried_failed_drill` | `drill_never_resumes` | `loop` | `ignored_rule` |
|---|---|---|---|---|---|---|---|---|
| `stuck_on_chunk_3` | baseline | 14 | 10 | 14 | 0 | 0 | 1 | 0 |
| | **fixed** | 14 | 6¹ | **0** | 0 | 0 | 0 | 5 |
| `recurring_mistake` | baseline | 24 | 17 | 24 | 0 | 0 | 0 | 0 |
| | **fixed** | 21 | **0** | **0** | 0 | 0 | 0 | **0** |

¹ All 6 are a spot drill repeated once, which the rules allow.

- Three of the six repeats switch to a new tip kind (pattern → interval).
- The other three (`n006`, `n010`, `n012`) keep "pattern" while the reason says "a new pattern-based tip".
  `same_again` misses these because the trouble spot moved between attempts, so the earlier tip didn't count as being
  at the same spot.

Decisions on stuck-and-failed nodes:

| Scenario | Baseline | Fixed |
|---|---|---|
| `stuck_on_chunk_3` | `repeat` 10, `easier` 4 | `drill` 6, `repeat` (of a drill) 8 |
| `recurring_mistake` | `repeat` 17, `easier` 3, `refresher` 4 | `drill` 15, `repeat` 4, `refresher` 2 |

**No mastery regression** (`mastery_check/`, `regression_after_mastery` at depth 2, $0.42): 0 for every flag.

**Cost:** fixed run $3.51, first run $3.58, mastery check $0.42. Each turn costs about 25% more than the baseline,
because the prompt and history are longer.

## Example: the recurring G5 slip (`fixed/recurring_mistake`)

The learner has played the G5 at bar 7, beat 2 as F#5 three times.

- **Baseline `n001`:** `repeat`, bars 7–8 full, the same exercise again.
- **`n001`:** `drill` (spot, at intermediate), with a **pattern** tip. *"Let's try it another way. … The line is a
  plain scale walking down one step at a time: B, A, G, F#, E. Slow down and drill just A, G, F#, saying the names
  out loud…"*
- **`n004`:** the slip is still there. It repeats the drill once, with a **new kind of tip (interval)**. *"Think in
  steps: B→A is a whole step down, and A→G is another whole step down. Only after G do you go down a half step to
  F#. Say 'whole, whole, half, whole' out loud…"*
- **`n013`:** three drill attempts haven't fixed it. It `resume`s the passage with a third kind of tip
  (**listening**). *"Sing or hum the line B-A-G-F#-E and listen for the step down from A to G…"*
- **`n014`:** the drill passes, and it `resume`s bars 7–8 at full tempo.

## What the first run found (`first_run_with_bug/`)

The first after-change run showed a bug in the code, not in the agent. The agent said "repeat the spot drill once",
but `finish_turn` attached a drill only when the decision was `drill`. So the learner silently got the plain
passage at the drill's level. A second gap: a failed drill between two failed passage attempts reset the "failed
twice in a row" count.

Both are fixed in `3fd12cd`:

- `repeat` and `easier` inside a drill keep the drill.
- Drill attempts don't break a run of failures on the passage.

Both runs are kept. The first one is only valid as evidence for the bug.

## Caveats

- **Single samples.** Each tree is one sample of the LLM.
- **Synthetic takes.** Takes are generated MIDI, so audio transcription noise isn't exercised.
- **Remaining `ignored_rule` flags** (5, all in `stuck_on_chunk_3`):
  - Four are the agent repeating a spot drill that scored exactly 85 (the pass line) rather than resuming. That's a
    cautious choice.
  - One is a `back_chain` drill right after a resumed passage failed. The flag's stuck rule doesn't count that
    learner as stuck yet, because the drill before it passed.
- **Fingering.** `tutor/knowledge/rondo.json` fingering is still empty, so no fingering tips were given.

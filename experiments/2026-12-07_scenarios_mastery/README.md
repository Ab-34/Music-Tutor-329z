# Scenario trees: after mastery memory

The same two scenarios as `experiments/2026-12-07_scenarios_baseline/`, re-run on the agent with mastery memory
(commit `2991243`): per-chunk mastery in the history, chunk tags on mistakes, the `refresher` decision and the new
prompt rules. Model `anthropic/claude-sonnet-5.5`. Cost $2.05 for 66 agent turns. Flags use the same rules as the
re-flagged baseline.

| Scenario | Run | Nodes | `relearn_mastered` | `regressed_to_start` | `loop` | `ignored_rule` |
|---|---|---|---|---|---|---|
| `chinmay_replay` | baseline | 39 | 7 | 7 | 0 | 8 |
| | **mastery** | 33 | **0** | **1** | 0 | **0** |
| `regression_after_mastery` | baseline | 31 | 6 | 6 | 0 | 9 |
| | **mastery** | 33 | **0** | **0** | 0 | **0** |

Node counts differ because the decisions differ. For example, `like_16` (mistakes in bars 1–4) doesn't apply while
the learner is doing a refresher on bars 5–6.

## Example paths

**Attempt 16, replayed (`chinmay_replay/n001`).** The take scores 35 on the whole excerpt; 9 of its 12 mistakes are
in bars 1–2, which were mastered.

- Baseline: `beginner_lesson`, bars 1–2 beginner. This restarts the whole ladder, as in the real session.
- Mastery: `refresher`, bars 1–2 full. Reason: *"Most mistakes fall in the already-mastered opening chunk, so it
  gets a full-level refresher before the learner returns to the whole excerpt."* A pass then returns to the whole
  excerpt (`n006`).

**A slip in mastered bars 7–8 (`regression_after_mastery/n002`).**

- Baseline: `easier_version`, the whole excerpt at intermediate.
- Mastery: `refresher`, bars 7–8 full. Feedback: *"…The slips were all in the last two bars, which you learned
  before, so this is a quick refresher…"* Passing returns to the whole excerpt (`n007`). Failing badly steps down one
  level (`n009`: easier, bars 7–8 intermediate).

## The one remaining flag

`chinmay_replay/n012`: like_16 → like_16 → like_16. The learner fails the bars 1–2 refresher at 35 three times
running (full, then intermediate), and the agent steps down to beginner. That's the agreed rule: drop levels only
when the refresher also fails. It's flagged because `regressed_to_start`, unlike `relearn_mastered`, doesn't exempt
a refresher in progress. The flag rules were left as they were for this comparison.

## Caveats

- Each tree is a single sample of the LLM. A fresh run can branch differently; cached re-runs are identical.
- Takes are synthetic MIDI (exact transcription). Audio transcription noise isn't exercised here.
- `ignored_rule` compares with a reference policy that encodes the new rules. Its baseline count measures how far the
  old agent was from the new policy, not a mistake by the old agent against its own prompt.

# Scenario trees: baseline (agent before mastery memory)

Run on 2026-12-07 with the agent as of `716548d`, before mastery memory. The prompt, tools and history output were
unchanged; only the `memory_root` plumbing had been added. Model `anthropic/claude-sonnet-5.5`. Cost $1.67 for 70
agent turns.

| Scenario | Start | Nodes | `relearn_mastered` | `regressed_to_start` | `loop` | `ignored_rule` |
|---|---|---|---|---|---|---|
| `chinmay_replay` | real session after attempt 15 | 39 | 7 | 7 | 0 | 8 |
| `regression_after_mastery` | every chunk mastered | 31 | 6 | 6 | 0 | 9 |

`regression_after_mastery` has 31 nodes, not 39, because `slip_7_8` doesn't apply once the learner is on bars 1–2.

**Findings**

- **Attempt 16 reproduces.** Node `chinmay_replay/n001` scores 35 on the whole excerpt with mistakes in bars 1–4, and
  the agent sends the learner to bars 1–2 at beginner, as in the real session.
- **Every whole-excerpt failure restarts the lesson from bars 1–2 beginner**, in both trees, however much is
  mastered. That's all 7 and all 6 `regressed_to_start` nodes.
- **A slip confined to mastered bars 7–8** gives `easier_version` (the whole excerpt at intermediate) rather than
  practice on those bars (`ignored_rule`).

**Flag definitions.** Flags were recomputed with `python -m eval.scenarios <run> --reflag` after two fixes to the
flag rules, made before the after-change run:

- `relearn_mastered` and `regressed_to_start` count only the decision that starts the move, not every step after it.
- A learner passing the whole piece repeatedly isn't a `loop`.

Browse the trees on the GUI's **Scenario trees** page. Each `tree.json` node has the decision, reason, feedback,
mastery table and a transcript path relative to the run folder.

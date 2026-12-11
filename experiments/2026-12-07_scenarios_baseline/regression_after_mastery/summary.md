# Scenario regression_after_mastery

Start `all_chunks_mastered`, depth 3, outcomes pass, slip_7_8, fail. 31 nodes, $0.75.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 6 |
| `regressed_to_start` | 6 |
| `loop` | 0 |
| `ignored_rule` | 9 |
| `error` | 0 |

## Flagged nodes (path from the start)

- `n002` slip_7_8(59): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n003` fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n005` pass(100): piece_learned → whole excerpt, full | slip_7_8(59): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n006` pass(100): piece_learned → whole excerpt, full | fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n009` slip_7_8(59): easier_version → whole excerpt, intermediate | fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]
- `n013` pass(100): piece_learned → whole excerpt, full | pass(100): piece_learned → whole excerpt, full | slip_7_8(59): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n014` pass(100): piece_learned → whole excerpt, full | pass(100): piece_learned → whole excerpt, full | fail(35): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n017` pass(100): piece_learned → whole excerpt, full | slip_7_8(59): easier_version → whole excerpt, intermediate | fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]
- `n021` slip_7_8(59): easier_version → whole excerpt, intermediate | pass(100): harder → whole excerpt, full | slip_7_8(59): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n022` slip_7_8(59): easier_version → whole excerpt, intermediate | pass(100): harder → whole excerpt, full | fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n024` slip_7_8(59): easier_version → whole excerpt, intermediate | slip_7_8(59): repeat → whole excerpt, intermediate | slip_7_8(59): easier_version → whole excerpt, beginner  [ignored_rule]
- `n025` slip_7_8(59): easier_version → whole excerpt, intermediate | slip_7_8(59): repeat → whole excerpt, intermediate | fail(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]

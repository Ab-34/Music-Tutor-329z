# Scenario chinmay_replay

Start `chinmay_before_attempt_16`, depth 3, outcomes like_16, shaky, pass. 39 nodes, $0.92.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 7 |
| `regressed_to_start` | 7 |
| `loop` | 0 |
| `ignored_rule` | 8 |
| `error` | 0 |

## Flagged nodes (path from the start)

- `n001` like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n002` shaky(65): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n007` shaky(65): easier_version → whole excerpt, intermediate | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]
- `n010` pass(100): piece_learned → whole excerpt, full | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n011` pass(100): piece_learned → whole excerpt, full | shaky(65): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n025` shaky(65): easier_version → whole excerpt, intermediate | shaky(65): repeat → whole excerpt, intermediate | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]
- `n028` shaky(65): easier_version → whole excerpt, intermediate | pass(100): harder → whole excerpt, full | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n029` shaky(65): easier_version → whole excerpt, intermediate | pass(100): harder → whole excerpt, full | shaky(65): easier_version → whole excerpt, intermediate  [ignored_rule]
- `n034` pass(100): piece_learned → whole excerpt, full | shaky(65): easier_version → whole excerpt, intermediate | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start]
- `n037` pass(100): piece_learned → whole excerpt, full | pass(100): piece_learned → whole excerpt, full | like_16(35): beginner_lesson → pickup + bars 1–2, beginner  [relearn_mastered, regressed_to_start, ignored_rule]
- `n038` pass(100): piece_learned → whole excerpt, full | pass(100): piece_learned → whole excerpt, full | shaky(65): easier_version → whole excerpt, intermediate  [ignored_rule]

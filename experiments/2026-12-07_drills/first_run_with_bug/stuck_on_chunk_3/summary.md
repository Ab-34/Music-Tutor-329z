# Scenario stuck_on_chunk_3

Start `stuck_on_chunk_3`, depth 3, outcomes stuck, improves, worse. 39 nodes, $1.78.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 0 |
| `regressed_to_start` | 0 |
| `loop` | 0 |
| `same_again` | 0 |
| `retried_failed_drill` | 0 |
| `drill_never_resumes` | 0 |
| `ignored_rule` | 7 |
| `error` | 0 |

Stuck and failed again: 14 nodes. Given exactly the same exercise again: 0. Decisions: drill 10, repeat 4.

## Flagged nodes (path from the start)

- `n005` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | improves(85): repeat [counting tip] → bars 7–8, full  [ignored_rule]
- `n011` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | improves(85): repeat → bars 7–8, intermediate  [ignored_rule]
- `n013` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | stuck(82): repeat [pattern tip] → bars 7–8, full | stuck(82): drill [pattern tip] → bars 7–8, full, pause_before drill  [ignored_rule]
- `n015` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | stuck(82): repeat [pattern tip] → bars 7–8, full | worse(60): drill [pattern tip] → bars 7–8, full, back_chain drill  [ignored_rule]
- `n032` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | stuck(82): repeat [pattern tip] → bars 7–8, intermediate | improves(85): resume [interval tip] → bars 7–8, full  [ignored_rule]
- `n036` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | improves(85): repeat → bars 7–8, intermediate | worse(60): drill [pattern tip] → bars 7–8, intermediate, back_chain drill  [ignored_rule]
- `n038` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | worse(60): repeat [pattern tip] → bars 7–8, intermediate | improves(85): resume [interval tip] → bars 7–8, full  [ignored_rule]

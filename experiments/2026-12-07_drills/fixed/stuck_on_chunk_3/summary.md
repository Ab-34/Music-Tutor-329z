# Scenario stuck_on_chunk_3

Start `stuck_on_chunk_3`, depth 3, outcomes stuck, improves, worse. 39 nodes, $1.81.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 0 |
| `regressed_to_start` | 0 |
| `loop` | 0 |
| `same_again` | 0 |
| `retried_failed_drill` | 0 |
| `drill_never_resumes` | 0 |
| `ignored_rule` | 5 |
| `error` | 0 |

Stuck and failed again: 14 nodes. Given exactly the same exercise again: 6. Decisions: drill 6, repeat 8.

## Flagged nodes (path from the start)

- `n005` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | improves(85): repeat [counting tip] → bars 7–8, full, spot drill  [ignored_rule]
- `n017` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | improves(85): repeat [counting tip] → bars 7–8, full, spot drill | improves(85): repeat [pattern tip] → bars 7–8, full, spot drill  [ignored_rule]
- `n020` stuck(82): drill [pattern tip] → bars 7–8, full, spot drill | worse(60): repeat [pattern tip] → bars 7–8, full, spot drill | improves(85): repeat [counting tip] → bars 7–8, full, spot drill  [ignored_rule]
- `n036` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | improves(85): resume [pattern tip] → bars 7–8, full | worse(60): drill → bars 7–8, intermediate, back_chain drill  [ignored_rule]
- `n038` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | worse(60): repeat [pattern tip] → bars 7–8, intermediate, spot drill | improves(85): repeat [counting tip] → bars 7–8, intermediate, spot drill  [ignored_rule]

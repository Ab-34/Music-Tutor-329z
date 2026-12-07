# Scenario recurring_mistake

Start `recurring_mistake`, depth 3, outcomes stuck, improves, worse. 39 nodes, $1.80.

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

Stuck and failed again: 23 nodes. Given exactly the same exercise again: 1. Decisions: drill 17, refresher 2, repeat 4.

## Flagged nodes (path from the start)

- `n004` stuck(82): drill [pattern tip] → bars 7–8, intermediate, spot drill | stuck(82): repeat [interval tip] → bars 7–8, intermediate  [ignored_rule]
- `n014` stuck(82): drill [pattern tip] → bars 7–8, intermediate, spot drill | stuck(82): repeat [interval tip] → bars 7–8, intermediate | improves(85): resume [counting tip] → bars 7–8, full  [ignored_rule]
- `n020` stuck(82): drill [pattern tip] → bars 7–8, intermediate, spot drill | worse(60): repeat [interval tip] → bars 7–8, intermediate | improves(85): resume [counting tip] → bars 7–8, full  [ignored_rule]
- `n032` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | stuck(82): repeat [interval tip] → bars 7–8, intermediate | improves(85): resume → bars 7–8, full  [ignored_rule]
- `n038` worse(60): drill [pattern tip] → bars 7–8, intermediate, spot drill | worse(60): repeat [interval tip] → bars 7–8, intermediate | improves(85): resume [pattern tip] → bars 7–8, full  [ignored_rule]

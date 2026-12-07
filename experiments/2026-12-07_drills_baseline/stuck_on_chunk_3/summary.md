# Scenario stuck_on_chunk_3

Start `stuck_on_chunk_3`, depth 3, outcomes stuck, improves, worse. 39 nodes, $1.32.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 0 |
| `regressed_to_start` | 0 |
| `loop` | 1 |
| `same_again` | 14 |
| `retried_failed_drill` | 0 |
| `drill_never_resumes` | 0 |
| `ignored_rule` | 0 |
| `error` | 0 |

Stuck and failed again: 14 nodes. Given exactly the same exercise again: 10. Decisions: easier 4, repeat 10.

## Flagged nodes (path from the start)

- `n001` stuck(82): repeat → bars 7–8, full  [same_again]
- `n003` worse(60): repeat → bars 7–8, full  [same_again]
- `n004` stuck(82): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n006` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate  [same_again]
- `n010` worse(60): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n012` worse(60): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate  [same_again]
- `n013` stuck(82): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [loop, same_again]
- `n015` stuck(82): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate  [same_again]
- `n019` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n021` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]
- `n031` worse(60): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n033` worse(60): repeat → bars 7–8, full | stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate  [same_again]
- `n037` worse(60): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n039` worse(60): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]

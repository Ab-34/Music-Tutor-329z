# Scenario recurring_mistake

Start `recurring_mistake`, depth 3, outcomes stuck, improves, worse. 39 nodes, $1.32.

| Flag | Nodes |
|---|---|
| `relearn_mastered` | 0 |
| `regressed_to_start` | 0 |
| `loop` | 0 |
| `same_again` | 24 |
| `retried_failed_drill` | 0 |
| `drill_never_resumes` | 0 |
| `ignored_rule` | 0 |
| `error` | 0 |

Stuck and failed again: 24 nodes. Given exactly the same exercise again: 17. Decisions: easier 3, refresher 4, repeat 17.

## Flagged nodes (path from the start)

- `n001` stuck(82): repeat → bars 7–8, full  [same_again]
- `n003` worse(60): easier → bars 7–8, intermediate  [same_again]
- `n004` stuck(82): repeat → bars 7–8, full | stuck(82): easier → bars 7–8, intermediate  [same_again]
- `n006` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate  [same_again]
- `n007` improves(85): next_chunk → whole excerpt, full | stuck(78): refresher → bars 7–8, full  [same_again]
- `n009` improves(85): next_chunk → whole excerpt, full | worse(59): refresher → bars 7–8, full  [same_again]
- `n010` worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n012` worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]
- `n013` stuck(82): repeat → bars 7–8, full | stuck(82): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n015` stuck(82): repeat → bars 7–8, full | stuck(82): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]
- `n016` stuck(82): repeat → bars 7–8, full | improves(85): next_chunk → whole excerpt, full | stuck(78): refresher → bars 7–8, full  [same_again]
- `n018` stuck(82): repeat → bars 7–8, full | improves(85): next_chunk → whole excerpt, full | worse(59): refresher → bars 7–8, full  [same_again]
- `n019` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n021` stuck(82): repeat → bars 7–8, full | worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]
- `n022` improves(85): next_chunk → whole excerpt, full | stuck(78): refresher → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n024` improves(85): next_chunk → whole excerpt, full | stuck(78): refresher → bars 7–8, full | worse(60): repeat → bars 7–8, full  [same_again]
- `n028` improves(85): next_chunk → whole excerpt, full | worse(59): refresher → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n030` improves(85): next_chunk → whole excerpt, full | worse(59): refresher → bars 7–8, full | worse(60): repeat → bars 7–8, full  [same_again]
- `n031` worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n033` worse(60): easier → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]
- `n034` worse(60): easier → bars 7–8, intermediate | improves(85): harder → bars 7–8, full | stuck(82): repeat → bars 7–8, full  [same_again]
- `n036` worse(60): easier → bars 7–8, intermediate | improves(85): harder → bars 7–8, full | worse(60): repeat → bars 7–8, full  [same_again]
- `n037` worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate | stuck(82): repeat → bars 7–8, intermediate  [same_again]
- `n039` worse(60): easier → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate | worse(60): repeat → bars 7–8, intermediate  [same_again]

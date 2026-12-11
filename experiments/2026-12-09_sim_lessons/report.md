# Simulated lessons: results

Mean ± 95% CI over seeds. Mastery = true whole-piece score ≥ 85. Cap 32 attempts (4 sessions × 8). Fixed time budget = median rules practice time per level.

## nearly there

| system | final | AUC | @16 | @time | steps to mastery | mastered | min to mastery | precision | recall | premature | recovery | $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Agent (full memory) | 91.5 ± 5.9 | 91.0 ± 5.5 | 91.5 ± 5.9 | 91.1 ± 5.1 | 1.7 ± 1.4 | 3/3 | 0.4 ± 0.4 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.0 ± 0.0 | – | 0.18 ± 0.14 |
| Single LLM | 96.5 | 92.1 | 93.7 | 92.4 | 1.0 | 1/1 | 0.2 | 0.42 | 0.71 | 0.0 | 3.7 | 0.20 |
| Rules | 91.5 ± 5.9 | 91.0 ± 5.5 | 91.5 ± 5.9 | 91.1 ± 5.1 | 1.7 ± 1.4 | 3/3 | 0.4 ± 0.4 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.0 ± 0.0 | – | 0.00 ± 0.00 |
| Oracle | 92.8 ± 2.3 | 92.3 ± 2.6 | 92.8 ± 2.3 | 92.1 ± 5.0 | 1.7 ± 1.4 | 3/3 | 0.4 ± 0.3 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.0 ± 0.0 | – | 0.00 ± 0.00 |

| agent (full memory) vs | Δ final | Δ AUC | seeds | verdict |
|---|---|---|---|---|
| Single LLM | -4.1 | -0.1 | 1 | agent loses |
| Rules | 0.0 ± 0.0 | 0.0 ± 0.0 | 3 | mixed/tie |
| Oracle | -1.4 ± 4.1 | -1.3 ± 3.3 | 3 | agent loses |

## intermediate

| system | final | AUC | @16 | @time | steps to mastery | mastered | min to mastery | precision | recall | premature | recovery | $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Agent (full memory) | 81.5 ± 15.5 | 67.0 ± 7.4 | 72.4 ± 6.1 | 79.0 ± 8.8 | 30.0 | 1/3 | 4.7 | 1.00 ± 0.00 | 0.90 ± 0.26 | 0.7 ± 1.4 | 4.1 ± 3.5 | 1.07 ± 0.10 |
| Rules | 86.6 ± 4.6 | 67.8 ± 6.4 | 74.9 ± 5.8 | 82.4 ± 14.0 | 30.5 ± 6.3 | 2/3 | 4.9 ± 10.6 | 0.83 ± 0.25 | 1.00 ± 0.00 | 0.3 ± 1.4 | 4.1 ± 2.4 | 0.00 ± 0.00 |
| Oracle | 92.0 ± 1.5 | 82.4 ± 3.9 | 92.0 ± 1.5 | 92.0 ± 1.5 | 11.7 ± 8.0 | 3/3 | 1.4 ± 0.8 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.0 ± 0.0 | 5.0 ± 4.3 | 0.00 ± 0.00 |

| agent (full memory) vs | Δ final | Δ AUC | seeds | verdict |
|---|---|---|---|---|
| Rules | -5.1 ± 18.6 | -0.8 ± 1.3 | 3 | mixed/tie |
| Oracle | -10.5 ± 16.3 | -15.3 ± 6.3 | 3 | agent loses |

## struggling

| system | final | AUC | @16 | @time | steps to mastery | mastered | min to mastery | precision | recall | premature | recovery | $ |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Agent (full memory) | 50.1 ± 26.5 | 29.6 ± 6.5 | 25.6 ± 7.4 | 50.1 ± 26.5 | – | 0/3 | – | 0.86 ± 0.30 | 0.65 ± 0.07 | 0.0 ± 0.0 | 3.1 ± 3.7 | 1.38 ± 0.29 |
| Rules | 54.9 ± 23.8 | 34.0 ± 8.6 | 35.0 ± 10.0 | 51.5 ± 27.2 | – | 0/3 | – | 0.76 ± 0.10 | 1.00 ± 0.00 | 0.0 ± 0.0 | 3.6 ± 2.7 | 0.00 ± 0.00 |
| Oracle | 94.8 ± 7.0 | 54.1 ± 23.4 | 52.5 ± 57.3 | 94.8 ± 7.0 | 25.7 ± 11.7 | 3/3 | 3.1 ± 0.5 | 1.00 ± 0.00 | 1.00 ± 0.00 | 0.0 ± 0.0 | 4.9 ± 0.5 | 0.00 ± 0.00 |

| agent (full memory) vs | Δ final | Δ AUC | seeds | verdict |
|---|---|---|---|---|
| Rules | -4.8 ± 4.8 | -4.5 ± 2.2 | 3 | agent loses |
| Oracle | -44.8 ± 32.4 | -24.6 ± 17.0 | 3 | agent loses |

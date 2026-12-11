# Q4: teaching quality on 26 fixed Rondo scenarios (2026-12-09)

26 snapshots of simulated Rondo lessons in 7 situations (far off, partway, close, stuck, mastered chunk slipped,
inside a chunk lesson, after a session break). Every system answered each once: rules, LLM workflow, single LLM,
the Rondo agent with full / last-5 / no memory, and an oracle. Automatic metrics plus an LLM judge
(`openai/gpt-5.5`): absolute 1–5 scores and blind pairwise choices asked in both orders (a choice counts only when
both orders agree). Spec: `docs/superpowers/specs/2026-12-09-evals-trajectories-and-ablations-design.md` (C6, C7).

Files: `scenarios.json`, `responses.jsonl`, `judge.jsonl` (copied from `runs/sim/scenarios/`), and
`judge_report.md` (the run log with the result tables).
Commands: `python -m eval.sim.scenarios build`, `python -m eval.sim.scenarios respond`, `python -m eval.sim.judge`.

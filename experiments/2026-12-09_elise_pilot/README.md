# Für Elise pilot: studio agent vs. single LLM (2026-12-09)

One learner (author C.P.) practised *Für Elise* (part 1: pickup + bars 1–4, 17 notes, 3/8, hand-entered in
`tutor/songs.py`) on the Mac-keyboard practice studio. The single-LLM session came first (20:42–20:47, 6 takes),
then the agent session (20:48–21:04, 16 takes). After every take the learner rated felt improvement in their
understanding (1–10). Both tutors used `anthropic/claude-sonnet-5.5` (medium effort). Cost: agent $0.39 (39 calls),
single LLM $0.04 (6 calls).

- `agent.json`, `single_llm.json`: the studio memory for each track (copied from `memory_store/me.studio.json` and
  `memory_store/me-simple.studio.json`): every take (score, band, mistakes, exercise state, rating, the tutor's reply)
  and, for the agent, every turn (learner text, proposal, predicted pick, choice, override).
- `agent_tool_calls.jsonl`: the agent's tool calls per LLM call, rebuilt from the cached LLM responses
  (`.llm_cache/`); tool results were not cached.

Analysis and figure: `python -m eval.elise_pilot --fig elise_pilot.pdf`.

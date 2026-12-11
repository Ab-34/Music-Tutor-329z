# Stuck scenarios: baseline (before drills and tips)

Run on 2026-12-07 with the agent at `af62dd1` (mastery memory and refresher, no drills or tip kinds). Model
`anthropic/claude-sonnet-5.5`. Cost $2.64 for 78 agent turns.

| Scenario | Nodes | Stuck and failed again | Same exercise again | `same_again` | `loop` |
|---|---|---|---|---|---|
| `stuck_on_chunk_3` (three attempts at about 80, no saved mistakes) | 39 | 14 | 10 | 14 | 1 |
| `recurring_mistake` (G5 at bar 7, beat 2 played as F#5, three times) | 39 | 24 | 17 | 24 | 0 |

- "Stuck and failed again" counts nodes where the learner was stuck before the attempt (repeated failures or a
  recurring wrong note) and the attempt still scored under 85.
- "Same exercise again" counts the subset where the next assignment was identical. Both measures work for any agent
  version.
- The decisions on those nodes were `repeat` (27), `easier` (7) and `refresher` (4). The baseline has no other way to
  change what the learner plays.

**About `same_again` on this baseline.** This agent has no `tip_kind`, so every turn counts as `note_names`, and
every stuck-and-failed node is flagged by construction. Its feedback does sometimes improvise a different approach in
prose, for example *"Play just those first four notes slowly… saying the names out loud"* (`recurring_mistake/n001`).
But it then repeats that same improvised advice on later turns ("say the notes aloud" in `n003` and again in
`n004`), and the exercise itself only repeats or slows down. Read `same_again` here as "no drill and no new tip kind",
and use "same exercise again" for the like-for-like comparison.

**Flag rule changes made before the after-change run.** Both runs use the same rules:

- `same_again` fires only when the attempt still failed. At first it also fired on passes (12 and 7 nodes), where
  moving on is correct.
- Stuck state for flagging is computed from the starting history plus each node's recorded mistakes, so it doesn't
  depend on what the agent saved.

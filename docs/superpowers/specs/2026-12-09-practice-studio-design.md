# Practice studio: natural-language feedback and 8 practice actions

Date: 2026-12-09. Status: design approved in chat, awaiting spec review.

## Goal

Make the tutor an app whose agent is clearly better than a single model call, because it has real tools that change
what the learner plays next. The learner plays on the Mac keyboard (`gui/keyboard/`), can type natural-language
feedback at any time, and the agent reasons over that text, the take and memory, then **proposes** one of 8 actions.
The learner accepts or overrides it. Memory (mastery, recurring mistakes, history) carries across turns and sessions.

Out of scope: more simulator evals; changes to `tutor/tutor_agent.py`, its prompt, or the human-study page (the
existing evidence depends on them staying as they are).

## Decisions (from the brainstorm)

- Approach A: a new studio agent with 8 deterministic action tools over one practice state.
- Propose + confirm: the agent proposes one action with a reason and a preview; the learner clicks Accept or picks any
  of the 8 instead. Overrides are logged.
- Trigger anytime: a take with text, a take without text, or text without a take.
- Backing: guitar strums the chords on the beat, plus a soft synthesized "ooh" voice singing the melody as a guide;
  each can be toggled on its own.
- Speed-up limit: up to 1.25× the song's full tempo. Slowest: 40% of full tempo.
- Restart resets the practice state, never the memory.
- Fingering is computed by a heuristic and shown as "suggested".

## 1. Practice state

```python
{"scope": "whole" | int,         # chunk index (2-bar chunks from tutor.lesson.chunks)
 "bpm": float,                   # absolute tempo, clamped to [0.4, 1.25] × piece.bpm
 "simplify": 0 | 1 | 2,          # 0 = all notes, 1 = fewer notes (drop_ornaments + thin_to_grid), 2 = skeleton (one note per beat)
 "fingers": bool,
 "backing": {"guitar": bool, "voice": bool},
 "tips": list[dict] | None}       # tips currently shown: [{"bar", "beat", "text", "kind"}]
```

The default (and the restart state) is `{"scope": "whole", "bpm": piece.slow_bpm, "simplify": 1, "fingers": False,
"backing": {"guitar": False, "voice": False}, "tips": None}`.

`studio_target(piece, state) -> Target` builds the notes to play from the state. It reuses `lesson.target` and
`Target` (so `bar_beat`, `to_piece_time` and memory times keep working) with a tempo factor of `piece.bpm / state.bpm`.

## 2. The 8 actions (`tutor/studio/actions.py`)

Each is a pure function `(piece, state, params) -> new state`. It raises `ValueError` on bad params, and the agent
sees that message.

| action | params | effect |
|---|---|---|
| `chunk` | `chunk` (int; the agent picks it, e.g. the worst bar) or `"whole"` to rejoin | sets `scope` |
| `speed_up` | `percent` 5–25 (default 10) | `bpm *= 1 + p/100`, clamped |
| `slow_down` | `percent` 5–40 (default 15) | `bpm *= 1 - p/100`, clamped |
| `fingers` | `on` (default true) | sets `fingers` |
| `backing` | `guitar`, `voice` (bools; default both on) | sets `backing` |
| `tips` | `bar`, `beat` (optional; default the worst mistake or the stuck spot) | the agent writes 1–3 tips from `get_spot_notes`; they are stored in `tips` |
| `restart` | none | resets to the default state |
| `simplify` | `level` (optional; default one step simpler) | sets `simplify` |

An action that changes nothing (speeding up at the cap, simplifying at level 2) raises a `ValueError` that says so.

### Supporting data

- **Chords** (`tutor/studio/chords.py`): hand-entered chord symbols per bar (or per half bar) for the 10 song halves
  in `tutor/songs.py`, written in the original key and transposed with the same `shifts`. Voicing: a guitar-like
  strum, root plus a triad around C3–C4, on every beat with a slight strum spread.
- **Fingering** (`tutor/studio/fingering.py`): a five-finger hand position heuristic. Keep the thumb on the lowest
  note of the current window; shift position only when a note falls outside a 5-note span, preferring thumb-under
  or cross-over on steps and a new position on leaps. Output: one finger (1–5) per target note.
- **Tips** come from the LLM, grounded in `tutor.knowledge.spot_notes` (intervals, shape, leaps, fast runs). They are
  never invented fingering facts: fingering text cites the suggested fingering.

## 3. Keyboard scoring fix (`tutor/tools/align_keys.py`)

The human study showed that `find_errors` (40 ms tolerance, one global linear time map) turns correct keyboard notes
into missed + extra when the tempo drifts. The studio uses a new scorer instead. `find_errors` stays as it is for
audio and evals.

1. **Pitch:** a global sequence alignment (Needleman–Wunsch) of the target and played pitch sequences, which gives
   matches, wrong_pitch (substitution), missed (deletion) and extra (insertion), independent of timing.
2. **Timing:** for each matched note, the expected onset comes from a local tempo fitted (least squares) to the
   matched neighbours within ±3 notes. It is a timing error only if it is off by more than 0.25 beats at the
   state's tempo.
3. The output has the same dict shape as `find_errors` (`type, time, pitch, played_pitch, offset_ms`), so
   `rubric.score` and `describe_error` work unchanged. It also returns `tempo_ratio` (played/target).

The regression test replays the human-study keyboard takes (all pitches right), copied from the git-ignored
`runs/human_study/chinmay/takes/` into `tests/data/keyboard_takes/` together with each take's assignment: each
should score ≥ 95 with no missed or extra notes.

## 4. The studio agent (`tutor/studio/agent.py`)

It runs on `tutor.agent.tool_loop` (tag `"studio"`), so cost caps, caching, traces and `emit` events carry over.

Tools:
- `get_state()`: the state and a plain description ("Bars 3–4, 72 bpm, fewer notes, finger numbers on").
- `get_take_analysis()`: score, band, mistakes with bar/beat and ids, tempo ratio. Returns `{"take": null}` when
  the learner only typed.
- `get_learner_history()`: mastery per chunk, recurring mistakes, the last 8 studio turns (text, score, proposal,
  choice, override yes/no), and override counts per action.
- `get_spot_notes(bar, beat | mistake_id)`.
- `preview_action(action, params)`: the resulting state, its description, n_notes, bpm, notes/sec and key sequence.
- `propose_action(action, params, message, reason, predicted_pick, tips?)`: called exactly once, last. `message`
  goes to the learner (2–4 sentences, says what it heard in their words). `predicted_pick` is the action the
  agent thinks the learner would choose themselves. `tips` is required when the action is `tips`.

Prompt rules (key points):
- The learner's words come first. An explicit request ("slow it down", "add the guitar") is honoured unless it
  can't be done; then it says why and proposes the closest action.
- The take and memory decide the details: which chunk, how many percent, which spot the tips are about.
- When the words and the take disagree ("I've got it" at a score of 55), it is honest about the take but proposes
  what the learner asked for, or explains why not. The learner can always override.
- It uses memory: it doesn't re-propose an action the learner overrode for the same situation, and it names
  recurring mistakes.
- It previews before proposing anything that changes the notes.

The return value: `{"action", "params", "message", "reason", "predicted_pick", "tips", "preview_state",
"usage", "trace", "fallback": bool}`.

**Fallback** (`tutor/studio/fallback.py`): when the LLM call errors, the budget is reached, or there is no API key,
rules propose the action. Keywords in the text first (fast/slow/lost/hard/bored/fingers/guitar/start over/tip),
then the score (< 60 → chunk at the worst bar; 60–84 → slow down 15%; ≥ 85 at full simplify → speed up 10%).
The UI labels it "offline suggestion".

## 5. Memory (`memory_store/<learner>.studio.json`)

```json
{"<piece name>": {"state": {...},
                  "turns": [{"t": "...", "text": "...", "take": {"score": 78, "n_mistakes": 3} | null,
                             "proposal": {"action": "...", "params": {...}, "fallback": false},
                             "predicted_pick": "...", "choice": {"action": "...", "params": {...}},
                             "override": false}]}}
```

Take mistakes also go into the existing mistake log (`tutor.tools.memory.write`, in piece time), so recurring
mistakes and mastery stay shared with the rest of the system. The studio's mastery is computed by the existing
`tutor.mastery` from studio turns mapped to `{"scope", "level"}`: simplify 0 at ≥ the full bpm counts as "full";
simplify 0 slower counts as "intermediate"; anything simpler counts as "beginner".

## 6. The keyboard component (extend `gui/keyboard/index.html`)

New args, all optional (the human-study page keeps working unchanged):
- `target`: `[[pitch, onset_s, offset_s, finger|null], ...]` at the state's tempo.
- `fingers`: show the finger number on each key of the target, and make the **next** key glow before it is pressed
  (follow mode: it advances on each correct press).
- `backing`: `{"guitar": [[pitches, onset_s, dur_s], ...] | null, "voice": [[pitch, onset_s, offset_s], ...] | null}`.
  When it is on, Start take plays a one-bar count-in, then the backing at the state's tempo. The take's clock is the
  backing's clock (t = 0 at the downbeat after the count-in).
- A **Listen** button plays the target (and the backing, if on).
- Synthesis: guitar = plucked string (a short noise burst through a resonant filter, Karplus–Strong); voice =
  sawtooth through two formant band-pass filters ("oo") with a slow attack. Separate volume for the backing.

## 7. The page (`gui/views/studio.py`, "Practice studio", the new default)

From top to bottom:
1. Learner name and song picker (the 10 halves in `tutor/songs.py`).
2. Chips showing the state: scope · bpm · simplify level · 🖐 fingers · 🎸 guitar · 🎤 voice.
3. The keyboard (as in section 6) and the key sequence text.
4. The last take result: score, band, up to 4 mistakes in words.
5. A feedback text box with an **Ask the tutor** button. Submitting a take also asks the tutor, with the text if any
   was typed.
6. The proposal card: the agent's message, the action and its params, a preview (state chips, key sequence,
   listen), **Accept**, and 8 override buttons (each applies that action with default params).
7. The tips panel, when `tips` is set.

Accept or override applies the action, saves the state, appends the turn to memory and reruns. `TUTOR_STUDIO_FAKE=1`
swaps in the fallback tutor for page tests.

## 8. Tests

- `test_studio_actions.py`: each action's effect, clamps, no-op errors, restart keeps memory.
- `test_align_keys.py`: synthetic drift (±20% tempo wander) with all pitches right → no errors; one wrong, missed
  and extra note each → found at the right bar; the regression on the study takes.
- `test_chords.py`: each song half has chords covering every bar; each bar's chord contains the melody's downbeat
  pitch class or a documented exception (a passing tone).
- `test_fingering.py`: fingers 1–5; no move between consecutive notes that needs a stretch over 5 white keys within
  one position.
- `test_studio_agent.py`: a scripted fake LLM (tool calls in order) → a valid proposal; bad params → an error is fed
  back and the retry succeeds; LLM failure → fallback.
- `test_studio_fallback.py`: keyword and score rules.
- `test_studio_page.py`: Streamlit AppTest with the fake tutor: an injected take → proposal → Accept changes state;
  override is logged.

## 9. Measures this enables (later, not built now)

- Override rate per action, and `predicted_pick` accuracy: how well the agent models the learner.
- The single-call text classifier (approach C) as a baseline over the same logged turns.

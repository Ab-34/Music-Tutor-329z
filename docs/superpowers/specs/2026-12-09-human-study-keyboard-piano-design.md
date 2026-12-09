# Human study: a Mac-keyboard piano, 5 songs, agent vs single-LLM tutor

Date: 2026-12-09 · Branch: `improvements`. Replaces the simulated learner as the evidence for learning outcomes. The
response-level evidence from `2026-12-09-evals-trajectories-and-ablations-design.md` (Q4 judge, memory ablation,
diagnosis precision, Q5 labels) stays.

## Problem

Every learning-outcome claim from the simulated lessons depended on how the learner model was written. Changing the
model reordered the systems, and a one-call open-loop plan beat every adaptive tutor because the model rewards
interleaved practice. The ranking was a property of the simulator, not of the tutors. A real person has to do the
learning.

## Goal and claim

One participant (the user) learns 5 songs on a Mac keyboard. For each song, one half is tutored by the agent and the
other by the single-LLM tutor, blind. The claim is a single-participant case study: paired over 5 songs, which tutor
gave more improvement in a fixed practice time, better retention a day or more later, and better-rated feedback,
plus the participant's own explanation, written after the reveal.

## Non-goals

- Statistical generality (n = 1). The write-up says so.
- Audio input. Keyboard takes are exact MIDI; transcription is not tested here.
- Other systems (rules, workflow, open-loop plan) in the human study. Two tutors keep it inside 80 minutes.
- Changing either tutor's behaviour.

## Decisions taken

| Decision | Choice |
|---|---|
| Pairing | Each song split into two halves; each half gets one tutor; which tutor gets the first half alternates by song (randomized, balanced 3/2 with the remaining song decided by a coin) |
| Blinding | Shown only as "Tutor A" / "Tutor B" (a random fixed mapping); replies padded to the same minimum wait; reveal after all sessions |
| Session | Listen → first take (whole half, full tempo) → 7 minutes of tutoring (practice time only) → final take → session questions |
| Retention | A day or more later, one take of each half, no tutoring |
| Songs | Twinkle Twinkle, Ode to Joy, Minuet in G (Petzold), Für Elise opening, Rondo alla Turca excerpt |
| Tutors | `single_llm` (eval/sim/policies.SingleLLMTutor: one call per take on raw notes, plus the parser) and the agent (tutor_agent.run_tutor_turn v1, full memory) |
| Participant time | About 80 minutes over as many days as wanted |

## C1. Songs (`tutor/songs.py`)

`Song(key, title, composer, meter, bpm, slow_bpm, transpose, halves: [Piece, Piece], source)`.
- Each half is a `Piece` of 4–8 bars, so `chunks()` gives 2–4 two-bar chunks, as for the Rondo. Halves are chosen
  to share as little material as possible.
- Notes: Twinkle, Ode to Joy, Minuet in G and Für Elise are entered by hand from the public-domain melodies, and the
  participant checks them by ear in the app before the study starts. The Rondo excerpt comes from the existing
  `examples/rondo_practice.full_melody()`.
- Each song is transposed (a whole number of semitones) so that every note lies in the keyboard range C4–F5.
- Full tempo is set for a laptop keyboard (Rondo about 70 bpm). `Piece` gets `slow_bpm`, defaulting to the old
  `SLOW_BPM = 60`; for the songs it is about 65% of full. `tutor.lesson.target` uses `piece.slow_bpm`.

**Generalizing the tutor.** The Rondo text in `tutor_agent.SYSTEM`, `scope_chunk`'s "pickup + bars 1–8" label and
the single-LLM prompts become templates filled from the piece: title, composer, meter, bars, full and slow tempo,
and chunk labels. For the Rondo the filled text is byte-identical to today's (a test checks this), so the demo and
`.llm_cache` keep working. `knowledge.spot_notes` returns no curated remark for pieces without a knowledge file.

## C2. Keyboard piano component (`gui/keyboard/`)

A bidirectional Streamlit component written in plain HTML/JS, with no npm build:
- Home row `A S D F G H J K L ; '` = C4 D4 E4 F4 G4 A4 B4 C5 D5 E5 F5; row above `W E T Y U O P` = C#4 D#4 F#4
  G#4 A#4 C#5 D#5.
- An on-screen keyboard lights up the pressed keys; mouse clicks work too.
- Sound: WebAudio, a simple piano-like envelope with a few harmonics.
- Timing: `keydown` / `keyup` with `performance.now()`. Repeat events are ignored. Time zero is the first note.
- Optional count-in metronome at the assignment's tempo.
- Buttons: "Start take" (arms the keyboard), "Clear", "Submit take". Submit sends
  `{notes: [[pitch, onset_s, offset_s], ...], started_at, duration_s}` to Python.
- Python side `gui/keyboard/__init__.py: keyboard(key, target_notes, bpm) -> dict | None`, plus
  `to_notes(events) -> list[Note]` (pure, tested).

## C3. Study flow (`gui/views/study.py`, Developer → "Human study")

The page is a state machine over `runs/human_study/<name>/state.json`; reloading resumes.

1. **Setup:** enter a study name. The app creates the blind mapping (Tutor A/B ↔ agent/single_llm) and the
   schedule (10 sessions: for each song, half 1 then half 2, with tutors per the pairing rule). Song order goes from
   easiest to hardest.
2. **Song check (once):** listen to each half, and mark it "sounds right" or "wrong note at …". This is the check
   for the hand-entered melodies.
3. **Session:**
   - **Listen:** the target, as tiles and audio.
   - **First take:** the whole half at full level, scored by the rubric. Nothing from it is shown to the tutor's
     memory except as its first attempt.
   - **Tutoring loop:** the tutor gets the take (a `.mid` written from the keyboard notes) and returns feedback
     plus the next assignment. A "Tutor is listening…" message stays up for at least `MIN_WAIT_S = 20` seconds for
     both tutors. You play the assignment, submit, and rate the reply (1–5 helpfulness, optional note).
   - **Timer:** practice time is the time from "Start take" to "Submit" summed over takes. Once it reaches 7
     minutes, the next step is the final take.
   - **Final take:** the whole half at full level, no tutor reply.
   - **Session questions:** an overall 1–5 rating, "Which tutor was this?" (A/B is already shown, so the question
     is "agent or single LLM?"), and free text.
4. **Retention (unlocks 12 hours after the last session):** one take of each half, no feedback, in the original
   session order.
5. **Reveal and insights:** shows the mapping, your guess accuracy and the plots. An insights box per session and
   one overall, saved to `insights.md`.

**Tutor adapters** (`eval/human/tutors.py`): `HumanTutor.respond(take_path, take_notes, session) -> Reply(feedback,
next_assignment, assignment_text, raw, cost, seconds)`.
- Agent: `run_tutor_turn(learner=f"{name}_{song}_{half}", memory_root=runs/human_study/<name>/memory/...)`.
- Single LLM: `SingleLLMTutor` with a `Ctx` built from the half's `Piece`. Its next assignment is applied the same
  way; it has no memory beyond the current assignment.
- Both get the same assignment space (whole half or chunk × beginner / intermediate / full, drills).

## C4. Data (`runs/human_study/<name>/`)

- `state.json`: mapping (hidden in the UI until the reveal), schedule, current position.
- `events.jsonl`: one row per event (`take`, `reply`, `rating`, `session_done`, `retention`), each with
  timestamps, session id, tutor label and system, assignment, notes, rubric (total, parts, mistakes), practice time
  so far, the tutor's raw output, cost and latency.
- `takes/*.mid`, the tutor memory folders, and `insights.md`.

## C5. Analysis (`eval/human/analyze.py`)

Per tutor, paired over the 5 songs:
- first, final and retention scores; improvement (final − first); retention loss (final − retention);
- the score of every take on the whole half (first and final takes; chunk takes are reported separately) against
  practice time;
- per-turn helpfulness ratings and session ratings; blind-guess accuracy;
- cost and latency per turn.

Statistics: mean paired difference with its range, and a sign count (k of 5 songs). Plots follow the dataviz rules
(fixed entity colours, no dual axis): paired slope chart of first → final → retention per song; score vs practice
time per song (small multiples); ratings.

## Testing

- `tests/test_songs.py`: every half is in keyboard range, has 4–8 bars, produces chunks, and scores 100 against
  itself; Rondo prompt text unchanged; `slow_bpm` default unchanged for the Rondo.
- `tests/test_keyboard.py`: `to_notes` (overlaps, key repeat, zero-length presses, sorting).
- `tests/test_study.py`: schedule balance and blinding (the page never shows system names before the reveal);
  state resume; a full session flow in AppTest with stubbed tutors and injected takes; retention lock.
- No test calls a paid LLM.

## Risks

- **Hand-entered melodies could have errors.** Caught by the song check (step 2) before any session.
- **The blind may leak through writing style.** Measured by the guess question and reported.
- **Laptop-keyboard playing is not piano playing.** The study measures learning a melody's notes and rhythm, which
  is what the tutor grades. Stated as a limitation.
- **Practice effects across halves of the same song.** The tutor order is alternated across songs and the halves
  share little material. Stated as a limitation.

# Agentic Music Tutor

CS329Z course project (Abhijnya Bhat, Chinmay Pimpalkhare).

An LLM agent that runs a music teacher's loop: it **listens** to a take (deterministic transcription, alignment and a
rubric), **remembers** the learner (recurring mistakes, mastery per section, what was tried and whether it helped),
and **adapts** the next exercise. The final system is the **practice studio** (`tutor/studio/`, `gui/views/studio.py`):
the learner plays on the Mac keyboard, can type how it went, and the agent proposes one of 8 actions (chunk,
simplify, speed up, slow down, finger numbers, guitar/voice backing, tips, restart), which the learner accepts or
overrides. The earlier **Rondo tutor** (`tutor/tutor_agent.py`) is the system behind most of the paper's numbers
(detection, scenario trees, the live Rondo session, simulated lessons).

The final report is in the course submission. Every number in it maps to a command and an archived log; see
[Reproducing the paper](#reproducing-the-paper).

## Quick start (about 2 minutes, no dataset download)

Requires Python 3.10 or 3.11 and [uv](https://docs.astral.sh/uv/) (or plain `pip`).

```bash
git clone <this repo> music-tutor && cd music-tutor
uv venv --python 3.11 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
```

**0. One Für Elise turn of the final system (no API key needed):**

```bash
python -m examples.quickstart --no-llm                 # free: rule-based "offline suggestion"
python -m examples.quickstart                          # studio agent + single-LLM baseline, about $0.03
python -m examples.quickstart --piece rondo --text "bar 3 is too fast for me"
```

It scores a synthetic keyboard take (one wrong note, one missed note, slight tempo drift) with the keyboard scorer,
asks the studio agent for its proposal and the single-LLM baseline for its feedback, and keeps memory in a temporary
folder. To play it yourself, run the GUI (`streamlit run gui/app.py`, see [GUI](#gui)).

**1. Offline check (no API key needed).** This runs the algorithmic baseline on the bundled example,
which has 3 known mistakes listed in `examples/perf_errors.json`:

```bash
python -m tutor.cli assess --ref examples/ref.mid --perf examples/perf.mid --no-llm
```

**2. Run the agent** (needs an [OpenRouter](https://openrouter.ai) API key):

```bash
cp .env.example .env        # then put your key in OPENROUTER_API_KEY
python -m tutor.cli assess --ref examples/ref.mid --perf examples/perf.mid --learner demo
python -m tutor.cli memory --learner demo      # the mistakes the agent logged
```

Run the `assess` command a second time and the feedback should mention the recurring mistakes.

**3. Simplification ladder:**

```bash
python -m tutor.cli simplify --ref examples/ref.mid --out runs/simplified
```

**4. Tests:** `pytest -q`

## Models and budget

All LLM calls go through `tutor/llm.py` to OpenRouter's OpenAI-compatible API. `TUTOR_MODEL` takes any
OpenRouter model id. The default is `anthropic/claude-sonnet-5.5`.

- **Total cap:** every paid call is logged to `llm_ledger.jsonl`. Once the total reaches `TUTOR_BUDGET_USD`,
  new calls raise `BudgetExceeded` and `eval.run_eval` stops and grades the cases it finished.
- **Cap per agent run:** `TUTOR_RUN_BUDGET_USD` (default $0.50) stops a single assessment that loops for too long.
- **Cache:** identical requests are answered from `.llm_cache/` for free. Set `TUTOR_CACHE=0` to turn it off.
- **Report:** `python -m tutor.llm` shows spending by tag and model.

For a hard limit on the provider side as well, set a credit limit on the key in the OpenRouter dashboard.

## GUI

```bash
uv pip install -e ".[gui,audio]"     # audio = Basic Pitch transcription, for recordings
streamlit run gui/app.py             # opens http://localhost:8501
```

**Practice studio** is the default page. You play one of the 10 song parts on the Mac keyboard (home row A–' = C4–F5,
W E T Y U O P = black keys). You can also type how it went at any time ("too fast", "I keep losing my place in bar 3",
"which finger?", "this sounds empty"). The studio agent (`tutor/studio/agent.py`) reads your words, the take's
analysis and your memory, previews options, and **proposes one of 8 actions**: chunk, speed up, slow down,
finger numbers (with the next key lit up), backing (strummed guitar chords and a guide voice), tips, restart and
simplify. You accept it or pick another. Every proposal, the action the agent predicted you would pick, and your
choice are saved in `memory_store/<name>.studio.json`. Keyboard takes are scored by `tutor/tools/align_keys.py`:
pitches by sequence alignment, and timing against your local tempo, so tempo drift no longer turns right notes into
mistakes. Without an API key, a rule-based tutor proposes the action, marked "offline suggestion".

**Learn the Rondo** is the earlier single-piece app: one page where the tutor agent does everything. You see your current assignment as
piano-key tiles you can listen to. You play it, then **record it in the browser** or upload a `.wav` or `.mid`, and
send it to the tutor. The agent (`tutor/tutor_agent.py`):
1. transcribes the recording and checks the transcription
2. aligns it to the assignment and scores it with the rubric
3. reads your history: earlier attempts and mistakes that keep coming back
4. previews easier or harder versions if it wants to
5. decides what you do next: precise feedback if you're close, an easier version of the whole piece if you're partway
   there, or a beginner lesson in 2-bar chunks if you're far off

Inside a lesson it repeats a chunk, makes it easier or harder, or moves to the next chunk. Progress and mistakes are
saved per learner name (`memory_store/`), so the next recording, or the next session, carries on where you left off.
There's also a "simulate a take" option for trying it without an instrument.

The **Developer** section of the sidebar has: Assess (run one system on a take and compare it with the known
mistakes), Eval runs, and Spending.

## Demo learners: Rondo alla Turca

`examples/rondo/` holds the pickup and the first 8 bars of Mozart's *Rondo alla Turca* (K. 331), taken from the
public-domain [Mutopia Project](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=108) score MIDI (see
`examples/rondo/source/SOURCE.md`) and played at 90 bpm. There are 10 takes by learners at four levels, each mistake
labelled in plain English (for example "Bar 3, beat 1: played D5 instead of B5"):

| Level | Mistakes per take | Notes |
|---|---|---|
| Perfect | 0 | Checks that the system doesn't invent errors |
| Nearly there | 1 | One clear slip |
| Intermediate | 5–6 | Wrong and skipped notes, a hesitation, plays 10% slower |
| Struggling | 12–14 | Plays 30% slower, with many wrong and skipped notes, hesitations and stray notes |

Each level has fixed *weak spots* that repeat in every take, so the agent's memory has something to notice. The takes
are the GUI's default input, and you can listen before revealing what's wrong. They also form an eval set
(`examples/rondo/manifest.jsonl`). To regenerate them: `python -m examples.rondo_demo`.

## Rubric and practice lessons

The tutor scores every attempt with a rubric (`tutor/rubric.py`). It has four parts: right notes 35%, complete 30%,
rhythm 20%, clean 15%. Each part drops to 0 once 5% of the notes (at least 2) have that kind of mistake. The bands
guide the agent's decision:

| Score | Band | What the tutor usually does |
|---|---|---|
| ≥ 85 | polish | Precise note-by-note feedback |
| 50–84 | simplify | An easier version of the same passage |
| < 50 | chunk | A beginner lesson: 2-bar chunks, starting simplified |

Levels per passage (`tutor/lesson.py`):

| Level | Notes | Tempo |
|---|---|---|
| beginner | runs thinned, no grace notes | 60 bpm |
| intermediate | all notes | 60 bpm |
| full | all notes | 90 bpm |

To compare the agent with a fixed-rules baseline on simulated learners who improve with practice
(`examples/rondo_learner.py`):

```bash
python -m eval.run_lessons --policy rules --seeds 5                       # free
python -m eval.run_lessons --policy agent --levels struggling --seeds 1   # one agent turn per attempt, ~$0.04 each
```

## Memory and scenario trees

The tutor remembers what each learner has **mastered**: a chunk counts as mastered once it's passed at full level
(`tutor/mastery.py`, worked out from the saved history). If a mastered chunk slips during a whole-excerpt attempt,
the tutor gives a **refresher**: that chunk once at full level, then straight back to the whole excerpt. It drops
to easier levels only if the refresher also fails. When a lesson is needed, it starts at the first chunk that isn't
mastered, not bars 1–2.

To see what the agent decides in different situations without playing, run a **scenario tree**:

```bash
python -m eval.scenarios regression_after_mastery --label try   # asks before spending; ~$0.04 per node
```

Each scenario (`eval/scenarios/*.json`) names a starting state, a menu of outcomes and a depth. The harness explores
every sequence of outcomes, so a depth of 3 with 3 outcomes is 39 nodes. Each node is one real agent turn on a
synthetic MIDI take, tuned to score about the requested number with mistakes only in the named chunks. Each node
has its own copy of the learner's memory.

```json
{"name": "regression_after_mastery", "start": "all_chunks_mastered", "depth": 3, "max_nodes": 39,
 "outcomes": {"pass": {"score": 100}, "slip_7_8": {"score": 60, "errors_in": [3]}, "fail": {"score": 35}}}
```

- **Starting states:** `fresh`, `all_chunks_mastered`, `stuck_on_chunk_3`, `chinmay_before_attempt_16` (the real
  2026-11-06 session), or a folder that holds a `<learner>.progress.json`.
- **Chunks:** in `errors_in`, chunk numbers are 0 for the pickup and bars 1–2, 1 for bars 3–4, and so on.
- **Flags:** each node is flagged for:
  - relearning a mastered chunk
  - going back to bars 1–2 beginner
  - looping on the same assignment
  - departing from the reference policy
- **Output:** results go to `runs/scenarios/<name>/<time>-<label>/`: `tree.json` and `summary.md`.
- **Viewing:** open the **Scenario trees** page in the GUI to browse a run or compare two runs.

## Drills and tips for a stuck learner

A learner counts as **stuck** when they fail the same assignment twice in a row, or when the same wrong note comes
back in 2 of their last 3 attempts (`tutor/mastery.py: stuck`). When that happens, the tutor doesn't just say
"again". It brings something new:

- **A drill** (`tutor/drills.py`). Drills are recorded and scored like any assignment. Once one passes, the tutor
  returns the learner to the passage.

  | Drill | What it does |
  |---|---|
  | `spot` | The trouble note and its neighbours |
  | `dotted` / `reverse_dotted` | The passage slowly, in long-short or short-long rhythm |
  | `back_chain` | The last 4 notes, then 8, then all |
  | `pause_before` | A beat of rest before the trouble note |
  | `listen_first` | The tutor page plays the passage to hum along with first |

- **A tip of a different kind.** The kinds are pattern, interval, fingering, counting, listening and body, as
  opposed to a plain note-name correction. `get_spot_notes` (`tutor/knowledge.py`) gives the agent computed facts
  about the spot: the notes, the intervals, the figure's shape (turns, steps, leaps), and whether it's a fast run.

Memory records each turn's tip kind and drill, and whether the next attempt on the passage improved. The tutor
picks from what it hasn't tried at that spot, and never retries a drill that didn't work.

**Fingering.** `tutor/knowledge/rondo.json` has a remark per bar, but the fingering fields are empty on purpose.
Fill them in and set `"verified": true` only after checking them at the piano. Until then, the tutor offers
fingering only as "one common fingering is…".

## Audio path (transcription, synthesis, self-check)

```bash
brew install fluid-synth                      # macOS; apt install fluidsynth on Linux
uv pip install -e ".[audio]"
mkdir -p data/soundfonts                      # put a General MIDI .sf2 here, e.g. FluidR3_GM.sf2
```

Set `SOUNDFONT=` in `.env`. Without a soundfont, synthesis falls back to sine waves.
Then pass a `.wav` as `--perf` and the agent will transcribe it with Basic Pitch.

## Reproducing the paper

All runs use `anthropic/claude-sonnet-5.5` at medium reasoning effort through OpenRouter (`TUTOR_MODEL`,
`TUTOR_EFFORT`), including the single-LLM baselines; the Q4 judge is `openai/gpt-5.5` and the simulated-lesson
parser is `anthropic/claude-haiku-5.5`. `python -m tutor.llm` prints the spend by tag and model.

| Paper item | Data (archived) | Command |
|---|---|---|
| Detection, exact MIDI (Table 1) | `examples/rondo/manifest.jsonl` | `python -m eval.run_eval --system {text_llm,agent} --input midi --manifest examples/rondo/manifest.jsonl` |
| Detection, synthesized audio, B0 (Table 1) | `examples/rondo/audio/` | `python -m eval.make_rondo_audio`, then `python -m eval.run_eval --system algorithmic --input audio --manifest examples/rondo/manifest_audio.jsonl --out runs/rondo_b0_audio` (free) |
| Basic Pitch transcription F1 | same | `python -m eval.grade_transcription --manifest examples/rondo/manifest_audio.jsonl --limit 10` (free) |
| Live Rondo session (Fig. 2) | `experiments/2026-11-06_chinmay_rondo/` | `python -m eval.rebuild_transcripts` |
| Scenario trees (Fig. 3) | `experiments/2026-12-07_*` | `python -m eval.scenarios <name>` |
| Q4: 26 fixed scenarios, judge (Table 2) | `experiments/2026-12-09_q4_scenarios/` | `python -m eval.sim.scenarios respond`, `python -m eval.sim.judge` |
| Simulated lessons (negative result) | `experiments/2026-12-09_sim_lessons/` | `python -m eval.sim.run`, `python -m eval.sim.analyze` |
| Für Elise pilot (Fig. 4) | `experiments/2026-12-09_elise_pilot/` | `python -m eval.elise_pilot --fig elise_pilot.pdf` (free) |

## Reproducing the MAESTRO evaluation

**Data.** Download the MAESTRO v3 **MIDI-only** package (small, unlike the full audio set) from
<https://magenta.withgoogle.com/datasets/maestro> and unzip it into `data/raw/maestro/`.

```bash
# 30 excerpts x 20 s; severity 0 (clean), 1, 3, 6 errors; 3 variants each -> 300 cases
python -m data.make_perturbations --midi-dir data/raw/maestro --n-excerpts 30 \
    --severities 0 1 3 6 --per-severity 3 --audio
```

**Systems** (`--input midi` uses exact transcription and is the upper bound; `--input audio` is the realistic setting):

| System | Command |
|---|---|
| B0 algorithmic (no LLM) | `python -m eval.run_eval --system algorithmic --input audio` |
| B1 one-shot audio LLM | not implemented (`tutor/baselines/audio_llm.py` documents why) |
| B2 single LLM call on text | `python -m eval.run_eval --system text_llm --input audio` |
| Agent | `python -m eval.run_eval --system agent --input audio` |

Add `--limit N` for a quick run. Each run writes `runs/<system>_<input>[_<backend>]/` with
`predictions.jsonl` (including agent tool traces and token usage) and `scores.json`.

**Metrics** (`eval/grade_detection.py`):

- Precision, recall and F1 per error type and per severity. A prediction counts when the
  type and pitch match and the time is within 100 ms.
- Localization accuracy: a prediction lands within 500 ms of the true error.
- False positives per clean case: the noise floor.

Transcription quality on its own: `python -m eval.grade_transcription --manifest data/cases/manifest.jsonl`
(mir_eval note F1).

## Layout

```
tutor/notes.py            Note type, MIDI I/O
tutor/tools/              transcribe, synth, self_check, align (+error candidates), score_text, memory, simplify
tutor/agent.py            orchestrator: tool-use loop (OpenRouter), logs a trace per run
tutor/baselines/          algorithmic (B0), audio_llm (B1, stub), text_llm (B2)
gui/                      Streamlit app (app.py + views/: tutor, assess, eval, scenarios, spending)
tutor/llm.py              OpenRouter client, budget ledger, cache (TUTOR_MODEL, TUTOR_BUDGET_USD)
data/make_perturbations.py  eval set builder
eval/                     run_eval, grade_detection, grade_transcription
eval/scenarios/           scenario trees: synthetic takes, presets, flags, runner (python -m eval.scenarios)
tutor/mastery.py          per-chunk mastery, stuck detection, strategies tried
tutor/drills.py           practice drills (spot, dotted, back_chain, ...) and tip kinds
tutor/knowledge.py        spot notes for tips (+ knowledge/rondo.json bar remarks)
examples/                 bundled quick-start example (+ make_example.py to regenerate it)
```

## Notes and known limitations

- MAESTRO is *performance* MIDI with no reliable bar lines, so we locate errors in seconds,
  not measures.
- Alignment is v0: a global linear time map (started from the ratio of the two durations, so a uniformly slower player is handled) plus greedy same-pitch matching. Real players vary
  their tempo locally; DTW-based alignment is the planned upgrade.
- With `--input midi`, the algorithmic baseline is already near-perfect on synthetic
  perturbations. The agent should add value on audio, where transcription errors look like
  player errors.
- Synthesized audio is cleaner than real recordings. We also evaluate on a small set of real
  recordings we made ourselves.

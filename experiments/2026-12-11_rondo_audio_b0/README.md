# Rondo detection on synthesized audio, B0 (2026-12-11)

The 10 Rondo perturbation takes rendered with FluidSynth (FluidR3_GM) and transcribed with Basic Pitch, then
aligned without an LLM (B0). No LLM was called, so this run was free. The agent and B2 were not run on audio.

    python -m eval.make_rondo_audio
    python -m eval.run_eval --system algorithmic --input audio --manifest examples/rondo/manifest_audio.jsonl \
        --out runs/rondo_b0_audio
    python -m eval.grade_transcription --manifest examples/rondo/manifest_audio.jsonl --limit 10

Result: 504 candidates for 58 true mistakes; P 0.10, R 0.84, F1 0.17; 45 false positives on the clean take
(mostly "extra" notes: 342 of 455 false positives). Basic Pitch note F1 against the exact MIDI: 0.77 (P 0.68, R 0.90).

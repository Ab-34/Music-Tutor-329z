"""Synthesize the 10 Rondo perturbation takes to audio, for the audio detection condition.

    python -m eval.make_rondo_audio            # writes examples/rondo/audio/*.wav and manifest_audio.jsonl
    python -m eval.run_eval --system algorithmic --input audio \
        --manifest examples/rondo/manifest_audio.jsonl --out runs/rondo_b0_audio
    python -m eval.grade_transcription --manifest examples/rondo/manifest_audio.jsonl --limit 10

Uses FluidSynth with $SOUNDFONT (see .env.example) when it is available, otherwise pretty_midi's sine synthesis.
The rendering is free; no LLM is called.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

from tutor.notes import load_midi
from tutor.tools.synth import synthesize, write_wav

ROOT = Path(__file__).resolve().parents[1]
RONDO = ROOT / "examples" / "rondo"


def main() -> None:
    load_dotenv(ROOT / ".env")
    sf2 = os.environ.get("SOUNDFONT")
    print(f"soundfont: {sf2 if sf2 and Path(sf2).exists() else 'none (sine synthesis)'}")
    out_dir = RONDO / "audio"
    rows = [json.loads(l) for l in (RONDO / "manifest.jsonl").read_text().splitlines()]
    for r in rows:
        wav = out_dir / f"{r['case_id']}.wav"
        write_wav(synthesize(load_midi(ROOT / r["perf_midi"])), wav)
        r["perf_audio"] = str(wav.relative_to(ROOT))
    (RONDO / "manifest_audio.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} takes to {out_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

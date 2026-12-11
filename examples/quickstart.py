"""Quick start: one practice-studio turn on Für Elise (or the Rondo), without a keyboard or a microphone.

    python -m examples.quickstart --no-llm              # free: rule-based "offline suggestion", no API key
    python -m examples.quickstart                       # the studio agent and the single-LLM baseline (~$0.03)
    python -m examples.quickstart --piece rondo --text "bar 3 is too fast for me"

It builds a synthetic keyboard take of the current exercise (one wrong note, one missed note and a slight tempo drift,
like a real laptop-keyboard take), scores it with the keyboard scorer, then asks the studio agent to propose one of
its 8 actions, and the single-LLM baseline for its feedback. Memory goes to a temporary folder, so nothing in
memory_store/ is touched.
"""
from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from tutor.notes import Note
from tutor.songs import piece_by_name
from tutor.studio import store
from tutor.studio.agent import propose
from tutor.studio.simple import simple_feedback
from tutor.studio.state import describe_state, normalize, studio_target

PIECES = {"elise": "Für Elise (part 1)", "rondo": None}


def synthetic_take(target_notes: list[Note]) -> list[Note]:
    """The target, 4% slower and drifting, with note 5 a semitone low and note 9 left out."""
    out, t0 = [], target_notes[0].onset
    for i, n in enumerate(target_notes):
        if i == 9:
            continue
        stretch = 1.04 + 0.002 * i
        on = (n.onset - t0) * stretch
        out.append(Note(n.pitch - (1 if i == 5 else 0), on, on + (n.offset - n.onset) * stretch, n.velocity))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--piece", choices=list(PIECES), default="elise")
    ap.add_argument("--text", default="I think I got most of it, but bar 1 felt shaky. Was my speed ok?")
    ap.add_argument("--no-llm", action="store_true", help="use the rule-based fallback; no API key or spend")
    args = ap.parse_args()

    from tutor.songs import PIECES as ALL
    name = PIECES[args.piece] or next(n for n in ALL if "Rondo" in n)
    piece = piece_by_name(name)
    root = Path(tempfile.mkdtemp(prefix="quickstart_"))
    learner = "quickstart"
    data = store.load(learner, piece, root)
    state = normalize(piece, data["state"])
    notes = synthetic_take(studio_target(piece, state).notes)

    print(f"Piece: {piece.name}\nExercise: {describe_state(piece, state)}\nLearner says: {args.text!r}\n")
    a = store.analyze_take(piece, state, notes)
    print(f"Score {a['score']} ({a['band']}), {len(a['mistakes'])} mistakes:")
    for m in a["mistakes"]:
        print(f"  - {m['description']}")

    p = propose(learner, piece, data, text=args.text, analysis=a, memory_root=root, use_llm=not args.no_llm)
    label = "offline suggestion (rules)" if p.get("fallback") else "studio agent"
    print(f"\n[{label}] proposes: {p['action']} {json.dumps(p.get('params') or {})}")
    print(f"  message: {p['message']}")
    if p.get("predicted_pick"):
        print(f"  predicted learner pick: {p['predicted_pick']}")
    if p.get("usage"):
        print(f"  cost: ${p['usage'].get('cost_usd', 0):.4f}")

    r = simple_feedback(piece, state, notes, args.text, use_llm=not args.no_llm)
    print(f"\n[single-LLM baseline] {r['feedback']}")
    print(f"\n(memory for this run: {root})")


if __name__ == "__main__":
    main()

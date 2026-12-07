"""Starting learner states for scenario trees, written as ordinary memory files under a folder.

    build("all_chunks_mastered", root)        # root/<learner>.progress.json (+ mistake log)

Histories use the same row format run_tutor_turn saves, so mastery is derived exactly as for a real learner.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from tutor.lesson import Piece, chunks, rondo_piece
from tutor.tools import memory
from tutor.tutor_agent import FIRST_ASSIGNMENT, assignment_target

REPO = Path(__file__).resolve().parents[2]
CHINMAY = REPO / "experiments" / "2026-11-06_chinmay_rondo"
WHOLE = {"scope": "whole", "level": "full"}


def _row(a, score, decision, nxt):
    band = "polish" if score >= 85 else "simplify" if score >= 50 else "chunk"
    return {"assignment": a, "score": score, "band": band, "decision": decision, "feedback": "(preset)",
            "reason": "(preset)", "next_assignment": nxt, "recording": "(preset)"}


def _ladder(c: int, last: bool) -> list[dict]:
    """Chunk c passed at beginner, intermediate and full, then moving on."""
    after = WHOLE if last else {"scope": c + 1, "level": "beginner"}
    return [_row({"scope": c, "level": "beginner"}, 100, "harder", {"scope": c, "level": "intermediate"}),
            _row({"scope": c, "level": "intermediate"}, 100, "harder", {"scope": c, "level": "full"}),
            _row({"scope": c, "level": "full"}, 100, "next_chunk", after)]


# Bar 7, beat 2 of the Rondo: G5 (piece time 9.333 s), played a semitone low (F#5) three times running.
RECURRING = {"type": "wrong_pitch", "time": 9.333, "pitch": 79, "note": "Bar 7, beat 2: played F#5, it's G5"}


def _history(name: str, piece: Piece) -> tuple[list[dict], dict]:
    n = len(chunks(piece))
    if name == "fresh":
        return [], dict(FIRST_ASSIGNMENT)
    if name == "all_chunks_mastered":
        first = [_row(WHOLE, 40, "beginner_lesson", {"scope": 0, "level": "beginner"})]
        return first + [r for c in range(n) for r in _ladder(c, c == n - 1)], dict(WHOLE)
    if name == "stuck_on_chunk_3":
        first = [_row(WHOLE, 40, "beginner_lesson", {"scope": 0, "level": "beginner"})]
        rows = first + [r for c in range(n - 1) for r in _ladder(c, False)]
        last = n - 1
        rows += [_row({"scope": last, "level": "beginner"}, 100, "harder", {"scope": last, "level": "intermediate"}),
                 _row({"scope": last, "level": "intermediate"}, 100, "harder", {"scope": last, "level": "full"})]
        rows += [_row({"scope": last, "level": "full"}, s, "repeat", {"scope": last, "level": "full"}) for s in (80, 78, 80)]
        return rows, {"scope": last, "level": "full"}
    if name == "recurring_mistake":
        first = [_row(WHOLE, 40, "beginner_lesson", {"scope": 0, "level": "beginner"})]
        rows = first + [r for c in range(n - 1) for r in _ladder(c, False)]
        last = n - 1
        a = {"scope": last, "level": "full"}
        rows += [_row({"scope": last, "level": "beginner"}, 100, "harder", {"scope": last, "level": "intermediate"}),
                 _row({"scope": last, "level": "intermediate"}, 100, "harder", a)]
        for s in (80, 78, 82):
            r = _row(a, s, "repeat", a)
            r["mistakes"] = [dict(RECURRING)]
            rows.append(r)
        return rows, dict(a)
    raise KeyError(name)


def _chinmay_before_16(root: Path, learner: str, piece: Piece) -> None:
    """The real 2026-11-06 session after attempt 15: the next take is the whole excerpt (attempt 16)."""
    hist = json.loads((CHINMAY / "state" / "Chinmay.progress.json").read_text())[piece.name]["history"][:15]
    memory.write_progress(learner, piece.name, {"assignment": dict(WHOLE), "history": hist}, root=root)
    for i in range(1, 16):  # rebuild the mistake log from the turns, as run_tutor_turn wrote it
        t = json.loads((CHINMAY / "turns" / f"turn_{i:02d}.json").read_text())
        if t.get("mistakes"):
            tgt = assignment_target(piece, t["assignment"])
            memory.write(learner, piece.name, [dict(m, note=m["description"], time=round(tgt.to_piece_time(float(m["time"])), 3))
                                               for m in t["mistakes"]], root=root)


PRESETS = ["fresh", "all_chunks_mastered", "stuck_on_chunk_3", "recurring_mistake", "chinmay_before_attempt_16"]


def build(start: str, root: Path, learner: str = "sim", piece: Piece | None = None) -> None:
    """Write a starting state into root: a preset name, or a folder holding <learner>.progress.json files."""
    piece = piece or rondo_piece()
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    if start == "chinmay_before_attempt_16":
        return _chinmay_before_16(root, learner, piece)
    if start in PRESETS:
        hist, a = _history(start, piece)
        memory.write_progress(learner, piece.name, {"assignment": a, "history": hist}, root=root)
        for h in hist:  # mistake log, as run_tutor_turn would have written it
            if h.get("mistakes"):
                memory.write(learner, piece.name, h["mistakes"], root=root)
        return
    src = Path(start)
    if not src.is_dir():
        raise ValueError(f"start must be one of {PRESETS} or a folder, got {start!r}")
    progress = sorted(src.glob("*.progress.json"))
    if len(progress) != 1:
        raise ValueError(f"{src} must hold exactly one <learner>.progress.json")
    name = progress[0].name[:-len(".progress.json")]
    shutil.copy(progress[0], memory._progress_path(learner, root))
    if (src / f"{name}.json").exists():
        shutil.copy(src / f"{name}.json", memory._path(learner, root))

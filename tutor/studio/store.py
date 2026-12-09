"""Take analysis and the studio's memory.

    a = analyze_take(piece, state, notes)          # score, band, mistakes (bar/beat, piece time), worst section
    data = load(learner, piece)                     # {"state", "turns", "pending"}
    record_take(learner, piece, a)                  # mistakes into the shared mistake log
    log_turn(learner, piece, turn); save(learner, piece, data)

memory_store/<learner>.studio.json = {piece name: {"state": {...}, "turns": [...], "pending": {...} | null}}.
Take mistakes also go into the shared mistake log (tutor.tools.memory), in piece time.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from tutor import mastery as M
from tutor import rubric
from tutor.lesson import Piece, describe_error
from tutor.notes import Note
from tutor.studio.state import normalize, studio_level, studio_target
from tutor.tools import memory
from tutor.tools.align_keys import find_errors_keys


def analyze_take(piece: Piece, state: dict, notes: list[Note]) -> dict:
    tgt = studio_target(piece, state)
    errs, info = find_errors_keys(tgt.notes, notes, piece.sec_per_beat * tgt.factor)
    r = rubric.score(tgt.notes, errs, notes, tgt.bar_beat)
    mistakes = []
    for i, e in enumerate(errs):
        pt = tgt.to_piece_time(float(e["time"]))
        bar, beat = piece.bar_beat(pt)
        mistakes.append({"id": i, "type": e["type"], "pitch": e.get("pitch"), "played_pitch": e.get("played_pitch"),
                         "offset_ms": e.get("offset_ms"), "time": e["time"], "piece_time": round(pt, 3),
                         "bar": bar, "beat": beat, "chunk": M.chunk_of(piece, pt),
                         "description": describe_error(e, tgt.where)})
    by_chunk: dict[int, int] = {}
    for m in mistakes:
        if m["type"] != "timing":
            by_chunk[m["chunk"]] = by_chunk.get(m["chunk"], 0) + 1
    worst = max(by_chunk, key=lambda c: (by_chunk[c], -c)) if by_chunk else None
    tr = info["tempo_ratio"]
    tempo = None if tr is None else ("about the asked tempo" if abs(tr - 1) < 0.1 else
                                     f"{abs(tr - 1):.0%} {'slower' if tr > 1 else 'faster'} than asked")
    return {"score": r.total, "band": r.band, "parts": r.parts, "n_target": len(tgt.notes), "n_played": len(notes),
            "mistakes": mistakes, "worst_chunk": worst, "worst_bars": r.worst_bars, "tempo": tempo,
            "tempo_ratio": tr, "state": normalize(piece, state)}


# ---- memory ------------------------------------------------------------------------------------------

def _path(learner: str, root: Path | None = None) -> Path:
    return memory._path(learner, root).with_suffix(".studio.json")


def load(learner: str, piece: Piece, root: Path | None = None) -> dict:
    p = _path(learner, root)
    data = json.loads(p.read_text()) if p.exists() else {}
    d = data.get(piece.name) or {}
    return {"state": normalize(piece, d.get("state")), "turns": d.get("turns", []), "pending": d.get("pending")}


def save(learner: str, piece: Piece, d: dict, root: Path | None = None) -> None:
    p = _path(learner, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(p.read_text()) if p.exists() else {}
    data[piece.name] = d
    p.write_text(json.dumps(data, indent=1, default=lambda x: x.item() if hasattr(x, "item") else str(x)))


def record_take(learner: str, piece: Piece, analysis: dict, root: Path | None = None) -> None:
    ms = [{"type": m["type"], "time": m["piece_time"], "pitch": m["pitch"], "note": m["description"]}
          for m in analysis["mistakes"]]
    if ms:
        memory.write(learner, piece.name, ms, root=root)


def take_summary(a: dict | None) -> dict | None:
    if not a:
        return None
    return {"score": a["score"], "band": a["band"], "n_mistakes": len(a["mistakes"]),
            "mistakes": [{"type": m["type"], "time": m["piece_time"], "pitch": m["pitch"]} for m in a["mistakes"]],
            "worst_chunk": a.get("worst_chunk"), "state": a["state"]}


def decide(learner: str, piece: Piece, d: dict, choice: dict, new_state: dict, root: Path | None = None) -> dict:
    """Close the pending proposal with the learner's choice; returns the logged turn."""
    pend = d.get("pending") or {}
    prop = pend.get("proposal") or {}
    turn = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "text": pend.get("text", ""), "take": pend.get("take"),
            "state_before": d["state"], "proposal": prop or None, "predicted_pick": prop.get("predicted_pick"),
            "choice": choice, "override": bool(prop) and choice.get("action") != prop.get("action"),
            "state_after": new_state}
    d["turns"].append(turn)
    d["state"], d["pending"] = new_state, None
    save(learner, piece, d, root)
    return turn


def history_for_mastery(piece: Piece, turns: list[dict]) -> list[dict]:
    """Studio turns with a take, in the tutor's history shape, so tutor.mastery works on them."""
    out = []
    for t in turns:
        tk = t.get("take")
        if tk and tk.get("state"):
            st = tk["state"]
            out.append({"assignment": {"scope": st["scope"], "level": studio_level(piece, st)}, "score": tk["score"],
                        "mistakes": tk.get("mistakes", [])})
    return out

"""What a learner has mastered, worked out from their saved history (see the mastery-memory spec).

Chunks are the 2-bar sections from tutor.lesson.chunks. Piece time is seconds at full tempo from the
start of the excerpt, the same clock the mistake log uses.
"""
from __future__ import annotations

from tutor.lesson import Piece, chunks


def chunk_of(piece: Piece, piece_time: float) -> int:
    """Index of the chunk that contains this piece time (times before the first chunk go to chunk 0)."""
    idx = 0
    for c in chunks(piece):
        if piece_time + 1e-6 >= c.start:
            idx = c.index
    return idx


def scope_chunks(piece: Piece, scope) -> list[int]:
    """The chunk indices an assignment scope covers."""
    return [c.index for c in chunks(piece)] if scope in (None, "whole") else [int(scope)]

LEVEL_ORDER = ["beginner", "intermediate", "full"]
PASS_AT = 85  # rubric.POLISH_AT; duplicated to keep this module free of the rubric import cycle


def _passed(h: dict) -> bool:
    return h.get("score") is not None and h["score"] >= PASS_AT


def mastery(history: list[dict], piece: Piece) -> list[dict]:
    """One row per chunk: best level passed, mastered (passed at full), passes, relearn_count, last_attempt.

    A pass of the whole excerpt at a level counts as a pass of every chunk at that level. A chunk stays mastered
    once mastered; relearn_count counts the times the learner was later sent back below full on it."""
    rows = [{"chunk": c.index, "bars": c.label, "best_level_passed": None, "mastered": False, "passes": 0,
             "relearn_count": 0, "last_attempt": None} for c in chunks(piece)]
    prev = None
    for i, h in enumerate(history, 1):
        a = h["assignment"]
        level = a["level"]
        for c in scope_chunks(piece, a["scope"]):
            r = rows[c]
            if a["scope"] != "whole":
                r["last_attempt"] = i
                # a relearn starts when they drop below full on this chunk (climbing back up is the same relearn)
                starting = prev is None or prev.get("scope") != a["scope"] or prev.get("level") == "full"
                if r["mastered"] and level != "full" and starting:
                    r["relearn_count"] += 1
            if _passed(h) and not a.get("drill"):   # passing a drill isn't passing the passage
                r["passes"] += 1
                if r["best_level_passed"] is None or LEVEL_ORDER.index(level) > LEVEL_ORDER.index(r["best_level_passed"]):
                    r["best_level_passed"] = level
                if level == "full":
                    r["mastered"] = True
        prev = a
    return rows


def locate(mistakes: list[dict], piece: Piece, tgt) -> dict[int, int]:
    """Mistake count per chunk. Mistake times are on the assignment's clock (tgt), as from find_errors."""
    out: dict[int, int] = {}
    for m in mistakes:
        c = chunk_of(piece, tgt.to_piece_time(float(m["time"])))
        out[c] = out.get(c, 0) + 1
    return out


def regressions(table: list[dict], by_chunk: dict[int, int]) -> list[int]:
    """Mastered chunks that have mistakes now, most mistakes first."""
    return sorted((c for c, n in by_chunk.items() if n and table[c]["mastered"]), key=lambda c: -by_chunk[c])


def first_unmastered(table: list[dict]) -> int | None:
    return next((r["chunk"] for r in table if not r["mastered"]), None)


def describe(piece: Piece, a: dict) -> str:
    where = "whole excerpt" if a["scope"] in (None, "whole") else chunks(piece)[int(a["scope"])].label.lower()
    drill = a.get("drill")
    return f"{where}, {a['level']}" + (f", {drill['type']} drill" if drill else "")


def summarize(history: list[dict], piece: Piece) -> list[str]:
    """The whole history in a few lines: runs of the same assignment merged.
    e.g. 'attempts 12–14: bars 7–8, full: 80, 80, 78 → repeat ×3'"""
    lines, i = [], 0
    while i < len(history):
        j = i
        while j + 1 < len(history) and history[j + 1]["assignment"] == history[i]["assignment"]:
            j += 1
        run = history[i:j + 1]
        nums = f"attempt {i + 1}" if i == j else f"attempts {i + 1}–{j + 1}"
        scores = ", ".join("?" if h.get("score") is None else str(h["score"]) for h in run)
        decs = [h.get("decision") or "?" for h in run]
        dtext = f"{decs[0]} ×{len(decs)}" if len(set(decs)) == 1 and len(decs) > 1 else ", ".join(decs)
        lines.append(f"{nums}: {describe(piece, run[0]['assignment'])}: {scores} → {dtext}")
        i = j + 1
    return lines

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


# ---- stuck: same thing failing again ---------------------------------------
NEAR = 0.25   # seconds of piece time: the "same" note


def passage(a: dict) -> dict:
    """The passage an assignment practises (a drill's passage is its assignment without the drill)."""
    return {k: v for k, v in a.items() if k != "drill"}


def _same_spot(a: dict | None, b: dict | None) -> bool:
    if not a or not b:
        return False
    if a.get("time") is not None and b.get("time") is not None:
        return abs(a["time"] - b["time"]) < NEAR
    return a.get("time") is None and b.get("time") is None and a.get("passage") == b.get("passage")


def stuck(history: list[dict], piece: Piece) -> dict | None:
    """{reason: [...], spot: {time, where, pitch, passage}, attempts} if the learner is stuck, else None.

    repeated_fail: the last 2+ attempts were the same assignment and none passed (drill attempts in between are
    skipped, so failing the passage again after a drill still counts).
    recurring_mistake: the same note was wrong in 2+ of the last 3 attempts (rows that saved their mistakes)."""
    if not history:
        return None
    last = history[-1]
    k = 0
    in_drill = bool(last["assignment"].get("drill"))
    for h in reversed(history):
        if not in_drill and h["assignment"].get("drill"):
            continue          # a drill in between doesn't end a run of failures on the passage
        if h["assignment"] != last["assignment"] or _passed(h):
            break
        k += 1
    reasons = ["repeated_fail"] if k >= 2 else []
    recent = [h for h in history[-3:] if h.get("mistakes")]
    seen: list[tuple[dict, int]] = []
    for h in recent:
        for m in {(x["type"], round(float(x["time"]), 2), x.get("pitch")): x for x in h["mistakes"]}.values():
            hit = next((i for i, (e, _) in enumerate(seen) if e.get("pitch") == m.get("pitch")
                        and abs(float(e["time"]) - float(m["time"])) < NEAR), None)
            if hit is None:
                seen.append((m, 1))
            else:
                seen[hit] = (seen[hit][0], seen[hit][1] + 1)
    recurring = sorted([s for s in seen if s[1] >= 2], key=lambda s: (-s[1], float(s[0]["time"])))
    if recurring:
        reasons.append("recurring_mistake")
    if not reasons:
        return None
    where = passage(last["assignment"])
    if recurring:
        m = recurring[0][0]
    elif last.get("mistakes"):
        by_bar: dict[int, list[dict]] = {}
        for x in last["mistakes"]:
            by_bar.setdefault(piece.bar_beat(float(x["time"]))[0], []).append(x)
        m = min(max(by_bar.values(), key=len), key=lambda x: float(x["time"]))
    else:
        m = None
    spot = ({"time": round(float(m["time"]), 3), "where": piece.where(float(m["time"])), "pitch": m.get("pitch"),
             "passage": where} if m else {"time": None, "where": describe(piece, where), "pitch": None, "passage": where})
    return {"reason": reasons, "spot": spot, "attempts": k}


def strategies_tried(history: list[dict], piece: Piece, spot: dict) -> list[dict]:
    """Drills and tip kinds used at this spot, and whether they worked: the next attempt on the passage passed or
    scored 10+ more than the attempt that triggered them (None while there is no such attempt yet)."""
    out = []
    for i, h in enumerate(history):
        d = h["assignment"].get("drill")
        at_spot = _same_spot(h.get("stuck_spot"), spot) or (
            d and d.get("at") is not None and spot.get("time") is not None and abs(d["at"] - spot["time"]) < NEAR)
        if not at_spot:
            continue
        nxt_drill = (h.get("next_assignment") or {}).get("drill")
        p = passage(h["assignment"])
        before = next((x["score"] for x in reversed(history[:i + 1])
                       if x["assignment"] == p and x.get("score") is not None), None)
        after = next((x for x in history[i + 1:] if x["assignment"] == p), None)
        worked = None
        if after is not None and after.get("score") is not None:
            worked = _passed(after) or (before is not None and after["score"] >= before + 10)
        out.append({"attempt": i + 1, "drill": (nxt_drill or {}).get("type"), "tip_kind": h.get("tip_kind"),
                    "worked": worked})
    return out


def untried(tried: list[dict]) -> dict:
    from tutor.drills import DRILLS, TIP_KINDS
    used_d = {t["drill"] for t in tried if t["drill"]}
    used_k = {t["tip_kind"] or "note_names" for t in tried} | {"note_names"}
    return {"drills": [d for d in DRILLS if d not in used_d], "tip_kinds": [k for k in TIP_KINDS if k not in used_k],
            "worked_before": sorted({x for t in tried if t["worked"] for x in (t["drill"], t["tip_kind"]) if x})}

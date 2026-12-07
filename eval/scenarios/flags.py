"""Automatic flags on scenario-tree nodes, and the reference policy (spec A4) used only to flag.

Flags:
  relearn_mastered    sends the learner to a mastered chunk below full (from anywhere else), no refresher in progress
  regressed_to_start  sends the learner to chunk 0 at beginner (from anywhere else) although some chunk is mastered
  loop                3rd failed attempt in a row on the same assignment, no score improvement, and assigned again

relearn_mastered and regressed_to_start mark the decision that starts the move, not every step after it.
  ignored_rule        decision outside what the reference policy expects (informational)
  same_again          stuck, the attempt failed again, and the tutor gave no drill and no new kind of tip
  retried_failed_drill  a drill type already tried at this spot that didn't work
  drill_never_resumes   after 3 drill attempts in a row, yet another drill
"""
from __future__ import annotations

from tutor import mastery as M
from tutor.lesson import Piece
from tutor.tutor_agent import assignment_target

POLISH_AT, CHUNK_BELOW = 85, 50


def mostly_mastered(table: list[dict], by_chunk: dict[int, int]) -> bool:
    total = sum(by_chunk.values())
    return total > 0 and sum(n for c, n in by_chunk.items() if table[c]["mastered"]) * 2 > total


def expected(piece: Piece, table: list[dict], return_to: dict | None, attempt: dict, score: int,
             by_chunk: dict[int, int]) -> set[str]:
    """Decisions the reference policy accepts for this attempt."""
    passed = score >= POLISH_AT
    if attempt.get("drill"):
        return {"harder", "resume", "drill"} if passed else {"repeat", "drill", "easier", "resume"}
    if attempt["scope"] == "whole":
        if attempt["level"] == "full":
            if passed:
                return {"polish", "piece_learned"}
            if mostly_mastered(table, by_chunk):
                return {"refresher"}
            return {"easier_version"} if score >= CHUNK_BELOW else {"beginner_lesson"}
        if passed:
            return {"harder"}
        return {"beginner_lesson"} if score < CHUNK_BELOW else {"repeat", "polish"}
    if return_to is not None and attempt["level"] == "full" and passed:
        return {"next_chunk"}  # refresher done: back to return_to
    if passed:
        return {"harder", "next_chunk"}
    return {"repeat", "easier"}


def path_row(piece: Piece, node: dict, stuck_spot: dict | None) -> dict:
    """A history-like row for a tree node, built from what tree.json records (works for any agent version)."""
    tgt = assignment_target(piece, node["assignment"])
    mistakes = [{"type": m["type"], "time": round(tgt.to_piece_time(float(m["time"])), 3), "pitch": m.get("pitch")}
                for m in node.get("mistakes") or [] if m.get("time") is not None]
    return {"assignment": node["assignment"], "score": (node.get("rubric") or {}).get("total", node.get("take_score")),
            "decision": node.get("decision"), "next_assignment": node.get("next_assignment"),
            "tip_kind": node.get("tip_kind") or "note_names", "mistakes": mistakes, "stuck_spot": stuck_spot}


def before(piece: Piece, root_history: list[dict], path: list[dict]) -> tuple[dict | None, list[dict]]:
    """Stuck state and strategies tried at its spot, before the next attempt."""
    rows = list(root_history) + list(path)
    st = M.stuck(rows, piece)
    return st, (M.strategies_tried(rows, piece, st["spot"]) if st else [])


def reflag(tree: dict, piece: Piece, root_history: list[dict] | None = None) -> dict:
    """Recompute every node's flags (and stuck_before) from what tree.json saved (no LLM calls)."""
    root_history = root_history or []
    by_id = {n["id"]: n for n in tree["nodes"]}
    rows_of: dict[str, list[dict]] = {"root": []}
    for n in tree["nodes"]:  # parents come before children
        path = rows_of[n["parent"]]
        st, tried = before(piece, root_history, path)
        n["stuck_before"], n["tried_before"] = st, tried
        n["flags"] = flags(piece, n["mastery_before"], n.get("return_to_before"), n["assignment"], n,
                           [{"assignment": r["assignment"], "score": r["score"], "drill": r["assignment"].get("drill")}
                            for r in path], st, tried)
        rows_of[n["id"]] = path + [path_row(piece, n, st["spot"] if st else None)]
    return tree


def flags(piece: Piece, table: list[dict], return_to: dict | None, attempt: dict, result: dict,
          path: list[dict], stuck_before: dict | None = None, tried: list[dict] | None = None) -> list[str]:
    """table / return_to: memory before the attempt. result: run_tutor_turn output (or a tree node).
    path: earlier nodes on this path, oldest first, each {"assignment", "score"}.
    stuck_before / tried: mastery.stuck and strategies_tried before the attempt (see `before`)."""
    out = []
    nxt = result.get("next_assignment")
    score = (result.get("rubric") or {}).get("total")
    if result.get("decision") is None or nxt is None or score is None:
        return ["error"]
    if nxt["scope"] != "whole" and not nxt.get("drill"):
        c = int(nxt["scope"])
        already = attempt["scope"] == nxt["scope"] and attempt["level"] != "full"   # already relearning it
        if table[c]["mastered"] and nxt["level"] != "full" and return_to is None and not already:
            out.append("relearn_mastered")
    if (nxt == {"scope": 0, "level": "beginner"} and attempt != nxt and any(r["mastered"] for r in table)):
        out.append("regressed_to_start")
    recent = path[-2:] + [{"assignment": attempt, "score": score}]
    if (len(recent) == 3 and all(r["assignment"] == attempt for r in recent) and nxt == attempt
            and all(r["score"] < POLISH_AT for r in recent) and recent[-1]["score"] <= recent[0]["score"]):
        out.append("loop")
    by_chunk = M.locate(result.get("mistakes") or [], piece, assignment_target(piece, attempt))
    ok = expected(piece, table, return_to, attempt, score, by_chunk) | ({"drill"} if stuck_before else set())
    if result["decision"] not in ok:
        out.append("ignored_rule")
    tried = tried or []
    kind = result.get("tip_kind") or "note_names"
    if stuck_before and score < POLISH_AT and result["decision"] != "drill":   # still failing: something new?
        used = {t["tip_kind"] or "note_names" for t in tried} | {"note_names"}
        if kind in used:
            out.append("same_again")
    if result["decision"] == "drill" and (nxt.get("drill") or {}).get("type") in {
            t["drill"] for t in tried if t["drill"] and t["worked"] is False}:
        out.append("retried_failed_drill")
    drills_in_row = [r for r in (path[-2:] + [{"assignment": attempt}])]
    if (len(drills_in_row) == 3 and all(r["assignment"].get("drill") for r in drills_in_row)
            and nxt.get("drill")):
        out.append("drill_never_resumes")
    return out

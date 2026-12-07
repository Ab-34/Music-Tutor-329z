"""Automatic flags on scenario-tree nodes, and the reference policy (spec A4) used only to flag.

Flags:
  relearn_mastered    next assignment is a mastered chunk below full, with no refresher in progress
  regressed_to_start  next assignment is chunk 0 at beginner although some chunk is mastered
  loop                3rd attempt in a row on the same assignment, no score improvement, and assigned again
  ignored_rule        decision outside what the reference policy expects (informational)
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


def flags(piece: Piece, table: list[dict], return_to: dict | None, attempt: dict, result: dict,
          path: list[dict]) -> list[str]:
    """table / return_to: memory before the attempt. result: run_tutor_turn output.
    path: earlier nodes on this path, oldest first, each {"assignment", "score"}."""
    out = []
    nxt = result.get("next_assignment")
    score = (result.get("rubric") or {}).get("total")
    if result.get("decision") is None or nxt is None or score is None:
        return ["error"]
    if nxt["scope"] != "whole":
        c = int(nxt["scope"])
        if table[c]["mastered"] and nxt["level"] != "full" and return_to is None:
            out.append("relearn_mastered")
    if nxt == {"scope": 0, "level": "beginner"} and any(r["mastered"] for r in table):
        out.append("regressed_to_start")
    recent = path[-2:] + [{"assignment": attempt, "score": score}]
    if (len(recent) == 3 and all(r["assignment"] == attempt for r in recent) and nxt == attempt
            and recent[-1]["score"] <= recent[0]["score"]):
        out.append("loop")
    by_chunk = M.locate(result.get("mistakes") or [], piece, assignment_target(piece, attempt))
    if result["decision"] not in expected(piece, table, return_to, attempt, score, by_chunk):
        out.append("ignored_rule")
    return out

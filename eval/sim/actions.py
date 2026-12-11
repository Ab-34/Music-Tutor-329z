"""What a tutor system returns after a take, and the shared 9-way action set every system maps onto.

    a = Action(next_assignment={"scope": 1, "level": "full"}, flagged=[3.5], tip_kind="note_names", ...)
    to_shared("repeat", prev={"scope": 1, "level": "full"}, nxt=a.next_assignment)   # -> "repeat"
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

SHARED = ["keep_polish", "repeat", "easier_level", "smaller_passage", "slow_down", "drill", "refresher",
          "move_on_harder", "done"]
LEVEL_ORDER = ["beginner", "intermediate", "full"]


@dataclass
class Action:
    next_assignment: dict
    flagged: list[float] = field(default_factory=list)   # piece times of the mistakes the system calls real
    tip_kind: str = "note_names"
    feedback: str = ""
    declared_done: bool = False
    raw_decision: str = ""
    reason: str = ""
    cost_usd: float = 0.0
    error: str | None = None          # the system failed this turn (fell back to repeating the assignment)
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _lv(a: dict) -> int:
    return LEVEL_ORDER.index(a["level"])


def to_shared(raw: str, prev: dict, nxt: dict, done: bool = False) -> str:
    """Map one system's decision (its raw label plus how the assignment changed) onto SHARED."""
    if done or raw in ("piece_learned", "done", "finish"):
        return "done"
    if raw == "refresher":
        return "refresher"
    if nxt.get("drill") and (raw == "drill" or nxt.get("drill") != prev.get("drill")):
        return "drill"
    ps, ns = str(prev["scope"]), str(nxt["scope"])
    if ps == ns:
        if _lv(nxt) == _lv(prev):
            return "keep_polish" if ps == "whole" and prev["level"] == "full" else "repeat"
        if _lv(nxt) > _lv(prev):
            return "move_on_harder"
        return "slow_down" if nxt["level"] == "intermediate" else "easier_level"
    if ps == "whole":
        return "smaller_passage"
    if ns == "whole":
        return "move_on_harder"
    # chunk -> another chunk: forward is moving on, back to an earlier chunk is revisiting it
    return "move_on_harder" if int(ns) > int(ps) else "refresher"

"""Rule-based proposals: used when the LLM is unavailable (no key, budget reached, an error), and in page tests.

    propose(piece, state, text, analysis) -> proposal dict (same shape as the agent's, with "fallback": True)

First keywords in the learner's text, then the take's score.
"""
from __future__ import annotations

import re

from tutor.lesson import Piece
from tutor.studio import actions as A
from tutor.studio.state import bpm_range, describe_state, normalize

KEYWORDS = [   # (pattern, action, params); the first that matches and can be applied wins
    (r"start over|restart|from scratch|from the start|reset|begin again", "restart", {}),
    (r"too fast|slow (it )?down|slower|can'?t keep up|rushing", "slow_down", {"percent": 15}),
    (r"finger|which hand|hand position|thumb", "fingers", {"on": True}),
    (r"guitar|backing|accompan|vocal|sing|voice|bored|boring|empty|music behind|band", "backing",
     {"guitar": True, "voice": True}),
    (r"\btips?\b|technique|advice|how (do|should) i|any help", "tips", {}),
    (r"too many notes|simpl|easier|too hard|difficult|overwhelm", "simplify", {}),
    (r"lost|confus|too long|section|one part|break it|piece by piece|bar \d|bars \d", "chunk", {}),
    (r"too slow|faster|speed up|too easy|got (it|this)|move on|next|harder|nailed", "speed_up", {"percent": 10}),
]


def _try(piece, s, action, params):
    try:
        return A.apply(piece, s, action, params)
    except ValueError:
        return None


def _bar_from_text(piece: Piece, text: str):
    m = re.search(r"bars? (\d+)", text)
    if not m:
        return None
    from tutor import mastery as M
    from tutor.studio.chords import bar_start
    return M.chunk_of(piece, bar_start(piece, int(m.group(1))))


def propose(piece: Piece, state: dict, text: str = "", analysis: dict | None = None) -> dict:
    s = normalize(piece, state)
    t = (text or "").lower()
    pick = None
    for pat, action, params in KEYWORDS:
        if re.search(pat, t):
            params = dict(params)
            if action == "chunk":
                c = _bar_from_text(piece, t)
                params = {"chunk": c} if c is not None and c != s["scope"] else A.default_params(piece, s, "chunk", analysis)
            if action == "speed_up" and re.search(r"got (it|this)|move on|next|nailed", t) and s["scope"] != "whole":
                action, params = "chunk", {"chunk": "next"}
            if action == "speed_up" and s["bpm"] >= bpm_range(piece)[1] - 0.5 and s["simplify"] > 0:
                action, params = "simplify", {"level": s["simplify"] - 1}
            if action == "simplify" and s["simplify"] >= 2:
                action, params = "slow_down", {"percent": 15}
            if _try(piece, s, action, params) is not None:
                pick = (action, params, f"You said “{text.strip()[:80]}”.")
                break
    if pick is None and analysis:
        sc = analysis["score"]
        if sc < 60 and s["scope"] == "whole" and analysis.get("worst_chunk") is not None:
            pick = ("chunk", {"chunk": analysis["worst_chunk"]}, f"The take scored {sc}; most slips were in one section.")
        elif sc < 60:
            pick = ("slow_down", {"percent": 20}, f"The take scored {sc}; slower gives you time to find each key.")
        elif sc < 85:
            pick = ("slow_down", {"percent": 10}, f"The take scored {sc}: close. A bit slower to clean it up.")
        elif s["simplify"] > 0:
            pick = ("simplify", {"level": s["simplify"] - 1}, f"The take scored {sc}: time to add the missing notes.")
        elif s["scope"] != "whole":
            pick = ("chunk", {"chunk": "next"}, f"The take scored {sc}: on to the next section.")
        else:
            pick = ("speed_up", {"percent": 10}, f"The take scored {sc}: let's push the tempo.")
        if _try(piece, s, *pick[:2]) is None:
            pick = None
    if pick is None:
        pick = ("tips", {}, "Here are a few things to try on this part.")
    action, params, why = pick
    new = A.apply(piece, s, action, params)
    msg = f"{why} I suggest: {A.ACTIONS[action]}. Next: {describe_state(piece, new)}."
    return {"action": action, "params": params, "message": msg, "reason": why, "predicted_pick": action,
            "tips": new.get("tips") if action == "tips" else None, "fallback": True, "usage": {"cost_usd": 0.0},
            "trace": []}

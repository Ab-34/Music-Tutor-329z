"""The 8 practice actions. Each is a pure function of (piece, state, params) -> new state.

    new = apply(piece, state, "slow_down", {"percent": 15})
    params = default_params(piece, state, "chunk", analysis)      # what an override button uses

A bad or pointless action raises ValueError with a message the agent (or the page) can show.
"""
from __future__ import annotations

import copy

from tutor.lesson import Piece, chunks
from tutor.studio.state import bpm_range, default_state, normalize, scope_chunk

ACTIONS = {
    "chunk": "practise one section (2 bars) at a time, or join the sections back into the whole part",
    "speed_up": "play it faster",
    "slow_down": "play it slower",
    "fingers": "show which finger plays each key, and light up the next key",
    "backing": "add a backing part: strummed guitar chords and/or a guide voice singing the melody",
    "tips": "show tips and techniques for a trouble spot",
    "restart": "start the song again from scratch (whole part, slow, fewer notes; memory is kept)",
    "simplify": "play fewer notes",
}
LABELS = {"chunk": "✂️ Chunk it", "speed_up": "⏩ Speed up", "slow_down": "🐢 Slow down", "fingers": "🖐 Show fingers",
          "backing": "🎸 Add backing", "tips": "💡 Tips", "restart": "🔄 Restart", "simplify": "🪶 Simplify"}


def apply(piece: Piece, state: dict, action: str, params: dict | None = None) -> dict:
    if action not in ACTIONS:
        raise ValueError(f"action must be one of {list(ACTIONS)}")
    p = dict(params or {})
    s = normalize(piece, state)
    new = copy.deepcopy(s)
    lo, hi = bpm_range(piece)
    if action == "chunk":
        target = p.get("chunk", "next")
        if target in ("next", None):
            target = _next_scope(piece, s["scope"])
        target = "whole" if str(target).lower() == "whole" else int(target)
        scope_chunk(piece, target)       # validates
        if target == s["scope"]:
            raise ValueError(f"already practising {'the whole part' if target == 'whole' else f'section {target}'}")
        new["scope"] = target
        new["tips"] = None
    elif action in ("speed_up", "slow_down"):
        pct = float(p.get("percent") or (10 if action == "speed_up" else 15))
        top = 25 if action == "speed_up" else 40
        if not 5 <= pct <= top:
            raise ValueError(f"{action} percent must be 5-{top}")
        bpm = s["bpm"] * (1 + pct / 100 if action == "speed_up" else 1 - pct / 100)
        bpm = round(min(max(bpm, lo), hi), 1)
        if abs(bpm - s["bpm"]) < 0.5:
            raise ValueError(f"already at the {'fastest' if action == 'speed_up' else 'slowest'} tempo ({s['bpm']} bpm)")
        new["bpm"] = bpm
    elif action == "fingers":
        on = bool(p.get("on", True))
        if on == s["fingers"]:
            raise ValueError(f"finger numbers are already {'on' if on else 'off'}")
        new["fingers"] = on
    elif action == "backing":
        g, v = bool(p.get("guitar", True)), bool(p.get("voice", True))
        if {"guitar": g, "voice": v} == s["backing"]:
            raise ValueError("the backing is already set that way")
        new["backing"] = {"guitar": g, "voice": v}
    elif action == "tips":
        tips = p.get("tips")
        if not tips:
            tips = rule_tips(piece, s, p.get("at"))
        new["tips"] = [t if isinstance(t, dict) else {"text": str(t)} for t in tips][:4]
    elif action == "restart":
        new = default_state(piece)
        if new == s:
            raise ValueError("already at the starting point")
    elif action == "simplify":
        level = p.get("level")
        level = s["simplify"] + 1 if level is None else int(level)
        if not 0 <= level <= 2:
            raise ValueError("simplify level must be 0 (all notes), 1 (fewer notes) or 2 (skeleton)")
        if level == s["simplify"]:
            raise ValueError("already at that level" if level < 2 else "already at the simplest level (skeleton)")
        new["simplify"] = level
    return new


def _next_scope(piece: Piece, scope):
    n = len(chunks(piece))
    if scope == "whole":
        return 0
    return "whole" if int(scope) + 1 >= n else int(scope) + 1


def default_params(piece: Piece, state: dict, action: str, analysis: dict | None = None) -> dict:
    """The params an override button uses: chunk -> the worst section of the last take (else the next one)."""
    s = normalize(piece, state)
    if action == "chunk":
        if s["scope"] == "whole" and analysis and analysis.get("worst_chunk") is not None:
            return {"chunk": analysis["worst_chunk"]}
        return {"chunk": "next"}
    if action == "fingers":
        return {"on": not s["fingers"]}
    if action == "backing":
        on = s["backing"]["guitar"] or s["backing"]["voice"]
        return {"guitar": not on, "voice": not on}
    if action == "tips" and analysis and analysis.get("mistakes"):
        return {"at": analysis["mistakes"][0]["piece_time"]}
    if action == "simplify" and s["simplify"] >= 2:
        return {"level": 0}            # the button cycles back to all the notes
    return {}


def rule_tips(piece: Piece, state: dict, at: float | None = None) -> list[dict]:
    """Tips from the computed spot facts, for when no LLM wrote them."""
    from tutor.knowledge import spot_notes
    c = scope_chunk(piece, normalize(piece, state)["scope"])
    at = c.notes[0].onset if at is None and c.notes else (at or 0.0)
    f = spot_notes(piece, float(at))
    tips = []
    for sh in f["shape"][:2]:
        tips.append({"where": f["where"], "kind": "pattern", "text": f"Spot the pattern: {sh}."})
    leaps = [i for i in f["intervals"] if any(w in i for w in ("4th", "5th", "6th", "7th", "octave"))]
    if leaps:
        tips.append({"where": f["where"], "kind": "interval",
                     "text": f"Watch the jump {leaps[0]}: look at the target key before you move."})
    if f["fast_run"]:
        tips.append({"where": f["where"], "kind": "counting",
                     "text": "This part is quick: say the note names in rhythm, then play it slowly with even taps."})
    tips.append({"where": f["where"], "kind": "listening",
                 "text": "Listen to it once and hum along, then play it with your eyes on the key sequence."})
    return tips[:3]

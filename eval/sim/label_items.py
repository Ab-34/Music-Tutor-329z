"""Items for the Q5 labeling page (spec C8): 26 scenarios, 4 of them shown again later, and 5 feedback pairs.

    items = build_items(scenarios, responses)      # fixed order (seeded), so a session can stop and resume
    todo = remaining(items, labels)

Scenario item: the labeler picks their own action, then marks each distinct system decision acceptable or not.
Pair item: two feedback texts (agent vs a baseline, sides shuffled); the labeler picks the better one.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from eval.sim.actions import SHARED

ROOT = Path(__file__).resolve().parents[2]
LABELS = ROOT / "runs" / "labels" / "chinmay.jsonl"
N_REPEATS, N_PAIRS, SEED = 4, 5, 329
ACTION_TEXT = {
    "keep_polish": "Keep the same assignment and polish the mistakes",
    "repeat": "Repeat the same passage at the same level",
    "easier_level": "Easier version: fewer notes (thinned, no grace notes), slowly",
    "smaller_passage": "Break it down: practise a smaller passage (2-bar chunk)",
    "slow_down": "Slow down: same notes at 60 bpm",
    "drill": "A targeted practice drill at the trouble spot",
    "refresher": "Go back to a passage learned before (refresher)",
    "move_on_harder": "Move on: harder level, next chunk, or back to the whole piece",
    "done": "The piece is learned",
}
assert set(ACTION_TEXT) == set(SHARED)


def decisions(by_system: dict[str, dict]) -> list[dict]:
    """Distinct decisions across systems: [{key, shared_action, next_assignment, systems: [...]}], shuffled."""
    groups: dict[str, dict] = {}
    for s, r in sorted(by_system.items()):
        a = r["action"]
        key = json.dumps([r["shared_action"], a["next_assignment"], a["declared_done"]], sort_keys=True)
        g = groups.setdefault(key, {"key": key, "shared_action": r["shared_action"],
                                    "next_assignment": a["next_assignment"], "systems": []})
        g["systems"].append(s)
    out = list(groups.values())
    random.Random(SEED).shuffle(out)
    return out


def build_items(scenarios: list[dict], responses: dict[str, dict[str, dict]]) -> list[dict]:
    rng = random.Random(SEED)
    order = [s["id"] for s in scenarios]
    rng.shuffle(order)
    items = [{"item": f"scen:{sid}", "kind": "scenario", "scenario": sid} for sid in order]
    # repeats: 4 scenarios again, each placed at least 8 items after its first showing
    for k, sid in enumerate(rng.sample(order[:len(order) - 8], min(N_REPEATS, max(0, len(order) - 8)))):
        first = next(i for i, it in enumerate(items) if it.get("scenario") == sid and it["kind"] == "scenario")
        pos = min(len(items), first + 8 + rng.randint(0, 6))
        items.insert(pos, {"item": f"repeat:{sid}", "kind": "scenario", "scenario": sid, "repeat_of": f"scen:{sid}"})
    # pairs: agent (full memory) vs a baseline, on scenarios where both wrote feedback
    cands = [sid for sid in order if {"agent_mall"} <= set(responses.get(sid, {}))
             and any(b in responses[sid] for b in ("single_llm", "workflow", "rules"))]
    for k, sid in enumerate(cands[:N_PAIRS]):
        bases = [b for b in ("single_llm", "workflow", "rules") if b in responses[sid]]
        base = bases[k % len(bases)]                       # rotate through the baselines
        agent_first = rng.random() < 0.5
        items.append({"item": f"pair:{sid}:{base}", "kind": "pair", "scenario": sid,
                      "A": "agent_mall" if agent_first else base, "B": base if agent_first else "agent_mall"})
    return items


def load_labels(path: Path = LABELS) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def remaining(items: list[dict], labels: list[dict]) -> list[dict]:
    done = {l["item"] for l in labels}
    return [it for it in items if it["item"] not in done]


def save_label(row: dict, path: Path = LABELS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(row) + "\n")

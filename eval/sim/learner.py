"""A simulated learner that improves from *what the tutor says*, not only from repetition.

    L = FeedbackLearner("intermediate", seed=0)
    notes, errors = L.play(assignment)           # a take, and the learner's own record of its mistakes
    L.update(assignment, errors, feedback)       # practice + feedback -> per-note reliability goes up
    L.session_break()                            # a few days pass: part of this session's gain is forgotten
    L.true_score()                               # expected rubric score, whole excerpt at full tempo (hidden)

State: for each note of the excerpt melody, reliability at slow tempo (60 bpm) and at full tempo. Each attempt
hands out a fixed *attention budget* (spec C1):
  - shared across the notes of the assigned passage (a chunk gets ~4x more per note than the whole piece);
  - notes the tutor correctly flagged get TARGET_BOOST x their share; a flag on a note that wasn't wrong takes
    budget and gives nothing back;
  - a drill that fits the mistake type at a note multiplies what its share yields by DRILL_FIT (DRILL_MISFIT if
    it doesn't); the same kind of tip at the same note again yields REPEAT_DECAY**k (attention spent, less learnt);
  - a passage too dense for the learner's level (load > 1) cuts the budget by 1/load^2;
  - gain = (1 - exp(-share)) * (ceiling - reliability) (diminishing returns); the ceiling is 1 for a note the tutor has ever correctly flagged
    or drilled ('known'); otherwise it closes only NO_FEEDBACK_REACH of its starting gap (knowledge of results); slow practice carries TEMPO_TRANSFER over to full tempo.
PARAMS are calibrated once by eval/sim/calibrate.py and then frozen (FROZEN = True).
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from tutor.lesson import Piece, Target, rondo_piece
from tutor.notes import Note

PARAMS = {
    "BUDGET": 24.0,            # reliability units handed out per attempt
    "TARGET_BOOST": 3.0,       # weight of a correctly flagged note
    "DRILL_FIT": 1.5,          # drill matches the note's mistake type
    "DRILL_MISFIT": 0.5,       # drill doesn't
    "REPEAT_DECAY": 0.7,       # same tip kind at the same note again
    "TEMPO_TRANSFER": 0.5,     # share of slow-practice gain that reaches full tempo
    "SLOW_EASE": 0.5,          # mistake chance at 60 bpm, relative to full tempo, before any practice
    "FORGET": 0.6,             # share of a session's gain lost at a break (for a note practised in 1 session)
    "WEAK_RELAPSE": 0.3,       # extra loss at a break for the learner's fixed weak notes
    "CAPACITY_SCALE": 1.0,     # multiplies every level's capacity (notes/s x notes) for overload
    "NO_FEEDBACK_REACH": 0.6,  # without a flag, a note closes at most this share of its starting gap to perfect
}
FROZEN = True   # calibrated 2026-12-09 (eval/sim/calibration.json); changing PARAMS means re-running every system

# per level: base mistake chance per note (scaled by local difficulty), capacity, weak notes per chunk,
# starting reliability of a weak note
LEVELS = {
    "nearly_there": {"base": 0.01, "capacity": 250.0, "weak": 1, "weak_r": 0.8},
    "intermediate": {"base": 0.05, "capacity": 110.0, "weak": 1, "weak_r": 0.45},
    "struggling": {"base": 0.25, "capacity": 55.0, "weak": 2, "weak_r": 0.15},
}
TEMPO = {"nearly_there": 1.0, "intermediate": 1.1, "struggling": 1.3}   # slower than the target while learning
JITTER_MS = {"nearly_there": 12, "intermediate": 15, "struggling": 15}
MISTAKE_TYPES = {"wrong_pitch": 0.45, "missed": 0.35, "timing": 0.20}
# which drills fix which mistake type (tutor_agent.SYSTEM's "Which drill fits" list)
DRILL_FITS = {"wrong_pitch": {"spot", "pause_before", "listen_first"},
              "missed": {"dotted", "reverse_dotted", "back_chain"},
              "timing": {"dotted", "reverse_dotted"}}
SPACING = 0.3          # s between two mistakes on the target clock, so alignment sees each one clearly
MAX_ERR = 0.9
PROBE_SAMPLES = 100


def _grace(n: Note) -> bool:
    return n.offset - n.onset < 0.1


def local_difficulty(notes: list[Note]) -> float:
    """examples/rondo_learner.difficulty: notes per second / 2.5, clamped, x1.4 with grace notes."""
    if len(notes) < 2:
        return 0.5
    span = max(n.onset for n in notes) - min(n.onset for n in notes) or 1.0
    graces = any(_grace(n) for n in notes)
    return min(max(len(notes) / span / 2.5, 0.4), 2.5) * (1.4 if graces else 1.0)


def load(tgt: Target) -> float:
    """Notes per second x number of notes: how much the passage asks at once."""
    ns = tgt.notes
    if len(ns) < 2:
        return 0.0
    span = max(n.offset for n in ns) - min(n.onset for n in ns) or 1.0
    return len(ns) / span * len(ns)


def melody_index(piece: Piece, tgt: Target) -> list[int]:
    """For each target note, the index of the melody note it plays (nearest piece time, same pitch preferred)."""
    mel = piece.melody
    out = []
    for n in tgt.notes:
        t = tgt.to_piece_time(n.onset)
        out.append(min(range(len(mel)), key=lambda i: (abs(mel[i].onset - t) + (0 if mel[i].pitch == n.pitch else 0.2))))
    return out


@dataclass
class Feedback:
    """What the learner takes from the tutor's response to this take (structured fields only)."""
    flagged: list[float] = field(default_factory=list)   # piece times of the mistakes the tutor called real
    tip_kind: str | None = None


@dataclass
class FeedbackLearner:
    level: str
    seed: int = 0
    piece: Piece = field(default_factory=rondo_piece)
    params: dict = field(default_factory=lambda: dict(PARAMS))

    def __post_init__(self):
        from tutor.lesson import chunks
        lv, mel = LEVELS[self.level], self.piece.melody
        rng = random.Random(f"init:{self.level}:{self.seed}")
        self.r_full = [0.0] * len(mel)
        self.r_slow = [0.0] * len(mel)
        self.kind = [""] * len(mel)
        self.weak: set[int] = set()
        for c in chunks(self.piece):
            d = local_difficulty(c.notes)
            idx = [i for i, n in enumerate(mel) if any(n is m for m in c.notes)]
            for i in idx:
                p = min(MAX_ERR, lv["base"] * d * (1.5 if _grace(mel[i]) else 1.0))
                self.r_full[i] = 1 - p
                self.r_slow[i] = 1 - p * self.params["SLOW_EASE"]
                self.kind[i] = "missed" if _grace(mel[i]) else rng.choices(list(MISTAKE_TYPES),
                                                                           list(MISTAKE_TYPES.values()))[0]
            # weak notes: fixed per (level, chunk), like rondo_learner.weak_times; never grace notes
            cand = [i for i in idx if not _grace(mel[i])]
            for i in random.Random(f"weak:{self.level}:{c.index}").sample(cand, min(lv["weak"], len(cand))):
                self.weak.add(i)
                self.r_full[i] = min(self.r_full[i], lv["weak_r"])
                self.r_slow[i] = min(self.r_slow[i], 1 - (1 - lv["weak_r"]) * self.params["SLOW_EASE"])
        self.r0_full, self.r0_slow = list(self.r_full), list(self.r_slow)   # starting point (feedback-free reach)
        self.known: set[int] = set()       # notes the tutor has correctly flagged (or drilled) at some point
        self.session = 0
        self.attempt = 0
        self.reps: dict[str, int] = {}
        self.last_tip: dict[int, tuple[str, int]] = {}    # note -> (tip kind, times in a row)
        self.practised_sessions = [0] * len(mel)
        self._practised_now: set[int] = set()
        self._session_start = (list(self.r_full), list(self.r_slow))

    # ---- playing --------------------------------------------------------------
    def _rel(self, tgt: Target) -> list[float]:
        r = self.r_slow if tgt.factor > 1.01 else self.r_full
        return [r[i] for i in melody_index(self.piece, tgt)]

    def _sample_errors(self, tgt: Target, rel: list[float], rng: random.Random) -> list[tuple[int, str]]:
        """(target note index, mistake type) for one take; at most one mistake per SPACING on the target clock."""
        idx = melody_index(self.piece, tgt)
        out, taken = [], []
        for j, n in enumerate(tgt.notes):
            if rng.random() >= 1 - rel[j]:
                continue
            if any(abs(n.onset - t) < SPACING for t in taken):
                continue
            kind = self.kind[idx[j]]
            if kind == "timing" and any(m.pitch == n.pitch and 0 < abs(m.onset - n.onset) < 0.6 for m in tgt.notes):
                kind = "wrong_pitch"     # a same-pitch neighbour would make "late" ambiguous
            if kind == "wrong_pitch":
                near = {m.pitch for m in tgt.notes if abs(m.onset - n.onset) < 0.6}
                if not [n.pitch + d for d in (-5, -3, -2, 2, 3, 5) if n.pitch + d not in near]:
                    continue
            out.append((j, kind))
            taken.append(n.onset)
        return out

    def play(self, assignment: dict, tgt: Target | None = None) -> tuple[list[Note], list[dict]]:
        """A take of the assignment, and its true mistakes [{type, time (piece), melody_idx, pitch}]."""
        from tutor.tutor_agent import assignment_target
        tgt = tgt or assignment_target(self.piece, assignment)
        key = f"{self.seed}:{self.session}:{self.attempt}"
        rng = random.Random(f"play:{self.level}:{key}")
        errs = self._sample_errors(tgt, self._rel(tgt), rng)
        idx = melody_index(self.piece, tgt)
        notes = [Note(n.pitch, n.onset, n.offset, n.velocity) for n in tgt.notes]
        drop, record = set(), []
        for j, kind in errs:
            n = notes[j]
            if kind == "wrong_pitch":
                near = {m.pitch for m in tgt.notes if abs(m.onset - n.onset) < 0.6}
                n.pitch = rng.choice([n.pitch + d for d in (-5, -3, -2, 2, 3, 5) if n.pitch + d not in near])
            elif kind == "missed":
                drop.add(j)
            else:
                n.onset += 0.25
                n.offset += 0.25
            record.append({"type": kind, "time": round(tgt.to_piece_time(tgt.notes[j].onset), 3),
                           "melody_idx": idx[j], "pitch": tgt.notes[j].pitch})
        out = [n for j, n in enumerate(notes) if j not in drop]
        scope = str(assignment.get("scope"))
        reps = self.reps.get(scope, 0)
        tempo = TEMPO[self.level] * (1 + 0.15 * math.exp(-0.5 * reps))
        jit = random.Random(f"jitter:{self.level}:{key}")
        for n in out:
            dj = jit.uniform(-JITTER_MS[self.level], JITTER_MS[self.level]) / 1000
            n.onset = max(0.0, (n.onset + dj) * tempo)
            n.offset = (n.offset + dj) * tempo
        return sorted(out, key=lambda n: n.onset), record

    # ---- learning -------------------------------------------------------------
    def update(self, assignment: dict, errors: list[dict], fb: Feedback, tgt: Target | None = None) -> dict:
        """Practice on this take plus the tutor's feedback on it. Returns a small trace for the logs."""
        from tutor.tutor_agent import assignment_target
        P = self.params
        tgt = tgt or assignment_target(self.piece, assignment)
        scope_idx = sorted(set(melody_index(self.piece, tgt)))
        mel = self.piece.melody
        # match flags to true mistakes (greedy, nearest within 1 beat of piece time)
        wrong = {e["melody_idx"]: e for e in errors}
        matched, false_flags = set(), 0
        for f in fb.flagged:
            cands = [i for i in wrong if i not in matched and abs(mel[i].onset - f) <= self.piece.sec_per_beat + 1e-6]
            if cands:
                matched.add(min(cands, key=lambda i: abs(mel[i].onset - f)))
            else:
                false_flags += 1
        drill = assignment.get("drill")
        drill_idx = set(scope_idx) if drill else set()
        # once a tutor has correctly pointed a note out (or drilled it), the learner knows it's a trouble spot
        self.known |= matched | drill_idx
        # w: how the budget is shared (attention); eff: how much of a note's share turns into learning
        w, eff = {}, {}
        for i in scope_idx:
            w[i], eff[i] = 1.0, 1.0
            if i in matched:
                w[i] = P["TARGET_BOOST"]
                tip = fb.tip_kind or "note_names"
                prev, k = self.last_tip.get(i, (None, -1))
                k = k + 1 if prev == tip else 0
                self.last_tip[i] = (tip, k)
                eff[i] *= P["REPEAT_DECAY"] ** k
            if i in drill_idx:
                eff[i] *= P["DRILL_FIT"] if drill["type"] in DRILL_FITS[self.kind[i]] else P["DRILL_MISFIT"]
        total_w = sum(w.values()) + false_flags * P["TARGET_BOOST"]
        cap = LEVELS[self.level]["capacity"] * P["CAPACITY_SCALE"]
        ld = load(tgt) / cap
        budget = P["BUDGET"] / max(1.0, ld) ** 2
        slow = tgt.factor > 1.01
        for i, wi in w.items():
            share = budget * wi * eff[i] / total_w if total_w else 0.0
            # knowledge of results (Salmoni et al. 1984): without a flag a note only gets part of the way
            reach = 1.0 if i in self.known else P["NO_FEEDBACK_REACH"]
            top_f = self.r0_full[i] + reach * (1 - self.r0_full[i])
            top_s = self.r0_slow[i] + reach * (1 - self.r0_slow[i])
            gain = lambda r, sh, top: (1 - math.exp(-sh)) * max(0.0, top - r)    # smooth saturation
            if slow:
                self.r_slow[i] += gain(self.r_slow[i], share, top_s)
                self.r_full[i] += gain(self.r_full[i], share * P["TEMPO_TRANSFER"], top_f)
            else:
                self.r_full[i] += gain(self.r_full[i], share, top_f)
                self.r_slow[i] += gain(self.r_slow[i], share, top_s)
        self._practised_now.update(scope_idx)
        scope = str(assignment.get("scope"))
        self.reps[scope] = self.reps.get(scope, 0) + 1
        self.attempt += 1
        return {"matched_flags": len(matched), "false_flags": false_flags, "missed_mistakes": len(wrong) - len(matched),
                "load": round(ld, 2), "budget": round(budget, 3)}

    def _practised_ids(self) -> set[int]:
        return {i for i, n in enumerate(self.practised_sessions) if n}

    def session_break(self) -> None:
        P = self.params
        f0, s0 = self._session_start
        for i in range(len(self.r_full)):
            if i in self._practised_now:
                self.practised_sessions[i] += 1
            retention = 1 - P["FORGET"] / (1 + self.practised_sessions[i])
            if i in self.weak:
                retention = max(0.0, retention - P["WEAK_RELAPSE"])
            self.r_full[i] = f0[i] + (self.r_full[i] - f0[i]) * retention
            self.r_slow[i] = s0[i] + (self.r_slow[i] - s0[i]) * retention
        self._practised_now = set()
        self._session_start = (list(self.r_full), list(self.r_slow))
        self.session += 1
        self.attempt = 0
        self.reps = {}

    # ---- the hidden probe ---------------------------------------------------------
    def true_score(self, samples: int = PROBE_SAMPLES, assignment: dict | None = None) -> float:
        """Expected rubric total for the whole excerpt at full tempo (or another assignment), by sampling takes
        with fixed seeds (common random numbers, so curves are smooth and every system is probed the same way)."""
        from tutor import rubric
        from tutor.tutor_agent import assignment_target
        tgt = assignment_target(self.piece, assignment or {"scope": "whole", "level": "full"})
        rel = self._rel(tgt)
        n = len(tgt.notes)
        allowed = max(rubric.TOLERANCE * n, rubric.MIN_TOLERANCE)
        tot = 0.0
        for k in range(samples):
            errs = self._sample_errors(tgt, rel, random.Random(f"probe:{k}"))
            counts = {t: 0 for t in MISTAKE_TYPES}
            for _, t in errs:
                counts[t] += 1
            parts = {name: 100 * max(0.0, 1 - counts.get(etype, 0) / allowed)
                     for name, (etype, _) in rubric.PARTS.items()}
            tot += sum(rubric.PARTS[name][1] * v for name, v in parts.items())
        return round(tot / samples, 2)

    def state(self) -> dict:
        return {"r_full": [round(x, 4) for x in self.r_full], "r_slow": [round(x, 4) for x in self.r_slow]}

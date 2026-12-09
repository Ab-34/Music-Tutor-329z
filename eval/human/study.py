"""State and event log of the human study (spec C3/C4): schedule, blind mapping, takes, practice time, retention.

    st = Study.create("chinmay")            # or Study.load("chinmay")
    s = st.current()                         # the next session to do (dict), None when all 10 are done
    st.record_take(s["id"], "first", notes, assignment, duration_s)

Files in runs/human_study/<name>/: state.json, events.jsonl, takes/*.mid, memory/ (tutor memory per half).
"""
from __future__ import annotations

import json
import random
import time
from pathlib import Path

from tutor import rubric
from tutor.notes import Note, save_midi
from tutor.songs import SONGS, piece_by_name
from tutor.tools.align import find_errors

ROOT = Path(__file__).resolve().parents[2] / "runs" / "human_study"
SYSTEMS = ("agent", "single_llm")
PRACTICE_S = 7 * 60            # tutoring time per session (practice takes only)
RETENTION_AFTER_S = 12 * 3600
WHOLE = {"scope": "whole", "level": "full"}
PHASES = ["listen", "first", "tutoring", "final", "questions", "done"]


def slug(text: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_")


def schedule(seed: int) -> tuple[dict, list[dict]]:
    """Blind mapping {"A": system, "B": system} and the 10 sessions. Songs go easiest to hardest; for each song
    half 1 then half 2; the tutor on half 1 alternates from song to song, starting with a random one."""
    rng = random.Random(seed)
    systems = list(SYSTEMS)
    rng.shuffle(systems)
    mapping = {"A": systems[0], "B": systems[1]}
    first = rng.choice(["A", "B"])
    sessions = []
    for i, song in enumerate(SONGS):
        t1 = first if i % 2 == 0 else ("B" if first == "A" else "A")
        t2 = "B" if t1 == "A" else "A"
        for half, tutor in ((1, t1), (2, t2)):
            p = song.halves[half - 1]
            sessions.append({"id": f"S{len(sessions) + 1:02d}", "song": song.key, "title": song.title, "half": half,
                             "piece": p.name, "tutor": tutor})
    return mapping, sessions


class Study:
    def __init__(self, path: Path, state: dict):
        self.dir, self.state = Path(path), state

    # ---- persistence --------------------------------------------------------------
    @classmethod
    def create(cls, name: str, seed: int | None = None, root: Path = ROOT) -> "Study":
        d = Path(root) / slug(name)
        if (d / "state.json").exists():
            raise FileExistsError(f"a study called {name!r} already exists")
        seed = random.randrange(10 ** 6) if seed is None else seed
        mapping, sessions = schedule(seed)
        st = cls(d, {"name": name, "created": time.time(), "seed": seed, "mapping": mapping, "sessions": sessions,
                     "progress": {s["id"]: {"phase": "listen", "assignment": dict(WHOLE), "practice_s": 0.0,
                                            "turns": 0} for s in sessions},
                     "song_check": {}, "retention": {}, "revealed": False, "last_done": None})
        st.save()
        st.log("created", seed=seed)
        return st

    @classmethod
    def load(cls, name: str, root: Path = ROOT) -> "Study":
        d = Path(root) / slug(name)
        return cls(d, json.loads((d / "state.json").read_text()))

    @staticmethod
    def names(root: Path = ROOT) -> list[str]:
        return sorted(json.loads(p.read_text())["name"] for p in Path(root).glob("*/state.json"))

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "state.json.tmp"
        tmp.write_text(json.dumps(self.state, indent=1))
        tmp.replace(self.dir / "state.json")

    def log(self, kind: str, **row) -> dict:
        row = {"t": round(time.time(), 3), "kind": kind, **row}
        with (self.dir / "events.jsonl").open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")
        return row

    def events(self) -> list[dict]:
        p = self.dir / "events.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []

    # ---- sessions --------------------------------------------------------------------
    def session(self, sid: str) -> dict:
        return next(s for s in self.state["sessions"] if s["id"] == sid)

    def progress(self, sid: str) -> dict:
        return self.state["progress"][sid]

    def current(self) -> dict | None:
        return next((s for s in self.state["sessions"] if self.progress(s["id"])["phase"] != "done"), None)

    def system_of(self, sid: str) -> str:
        """The real system behind a session's tutor label (only for the tutors and the analysis, never the UI)."""
        return self.state["mapping"][self.session(sid)["tutor"]]

    def set_phase(self, sid: str, phase: str) -> None:
        assert phase in PHASES
        self.progress(sid)["phase"] = phase
        if phase == "done":
            self.state["last_done"] = time.time()
        self.save()
        self.log("phase", session=sid, phase=phase)

    def memory_dir(self, sid: str) -> Path:
        s = self.session(sid)
        return self.dir / "memory" / self.system_of(sid) / slug(s["piece"])

    # ---- takes -----------------------------------------------------------------------
    def record_take(self, sid: str, kind: str, notes: list[Note], assignment: dict, duration_s: float) -> dict:
        """Score the take against its assignment, save it as .mid, log it. kind: first | practice | final | retention.
        Practice takes add their duration to the session's practice time."""
        from tutor.tutor_agent import assignment_target
        s = self.session(sid)
        piece = piece_by_name(s["piece"])
        tgt = assignment_target(piece, assignment)
        errs = find_errors(tgt.notes, notes)
        r = rubric.score(tgt.notes, errs, notes, tgt.bar_beat)
        pr = self.progress(sid)
        n = sum(1 for e in self.events() if e["kind"] == "take")
        path = self.dir / "takes" / f"{n + 1:04d}_{sid}_{kind}.mid"
        path.parent.mkdir(parents=True, exist_ok=True)
        save_midi(notes, path)
        if kind == "practice":
            pr["practice_s"] = round(pr["practice_s"] + float(duration_s), 2)
        self.save()
        return self.log("take", session=sid, take_kind=kind, tutor=s["tutor"], piece=s["piece"], half=s["half"],
                        assignment=assignment, score=r.total, parts=r.parts, n_mistakes=len(errs),
                        mistakes=[{k: e.get(k) for k in ("type", "time", "pitch")} for e in errs],
                        n_notes=len(notes), duration_s=duration_s, practice_s=pr["practice_s"], midi=str(path),
                        notes=[[x.pitch, round(x.onset, 4), round(x.offset, 4)] for x in notes])

    def time_left(self, sid: str) -> float:
        return max(0.0, PRACTICE_S - self.progress(sid)["practice_s"])

    # ---- retention / reveal --------------------------------------------------------------
    def retention_open(self, now: float | None = None) -> bool:
        last = self.state["last_done"]
        return self.current() is None and last is not None and (now or time.time()) - last >= RETENTION_AFTER_S

    def retention_todo(self) -> list[dict]:
        return [s for s in self.state["sessions"] if s["id"] not in self.state["retention"]]

"""The two tutors of the human study behind one interface (spec C3).

    tutor = make_tutor(study, session_id)
    reply = tutor.respond(take_path, take_notes, assignment, turn)      # feedback + next assignment

Both answer in at least MIN_WAIT_S seconds, so reply time doesn't give away which tutor is which.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from tutor.notes import Note
from tutor.songs import piece_by_name

MIN_WAIT_S = 20.0


@dataclass
class Reply:
    feedback: str
    next_assignment: dict
    assignment_text: str
    raw_decision: str = ""
    reason: str = ""
    cost_usd: float = 0.0
    seconds: float = 0.0
    error: str | None = None
    extra: dict = field(default_factory=dict)


class _Padded:
    sleep = staticmethod(time.sleep)
    min_wait = MIN_WAIT_S

    def respond(self, take_path: Path, notes: list[Note], assignment: dict, turn: int) -> Reply:
        from tutor.tutor_agent import describe_assignment
        t0 = time.time()
        try:
            r = self._respond(Path(take_path), notes, assignment, turn)
        except Exception as e:          # a failed turn keeps the assignment, like the eval runners
            r = Reply("Sorry, I couldn't process that take. Please play the same passage again.", dict(assignment),
                      "", "repeat", "fallback", error=f"{type(e).__name__}: {e}")
        r.seconds = round(time.time() - t0, 2)
        r.assignment_text = describe_assignment(self.piece, r.next_assignment)
        wait = self.min_wait - (time.time() - t0)
        if wait > 0:
            self.sleep(wait)
        return r


class AgentHumanTutor(_Padded):
    def __init__(self, piece_name: str, memory_dir: Path, learner: str):
        self.piece, self.mem, self.learner = piece_by_name(piece_name), Path(memory_dir), learner
        self.mem.mkdir(parents=True, exist_ok=True)

    def _respond(self, take_path, notes, assignment, turn) -> Reply:
        from tutor.tools import memory
        from tutor.tutor_agent import run_tutor_turn
        prog = memory.read_progress(self.learner, self.piece.name, root=self.mem)
        if prog.get("assignment", {"scope": "whole", "level": "full"}) != assignment:   # keep the agent in step
            prog["assignment"] = dict(assignment)
            memory.write_progress(self.learner, self.piece.name, prog, root=self.mem)
        res = run_tutor_turn(self.learner, str(take_path), self.piece, save=True, memory_root=self.mem)
        if res.get("error") or not res.get("decision"):
            raise RuntimeError(res.get("error") or "the tutor did not finish its turn")
        return Reply(res.get("feedback", ""), res["next_assignment"], "", res["decision"], res.get("reason", ""),
                     res["usage"]["cost_usd"],
                     extra={"score": (res.get("rubric") or {}).get("total"), "transcript": res.get("transcript"),
                            "tools": [t.get("tool") for t in res.get("trace", []) if t.get("tool")]})


class SingleHumanTutor(_Padded):
    def __init__(self, piece_name: str):
        self.piece = piece_by_name(piece_name)

    def _respond(self, take_path, notes, assignment, turn) -> Reply:
        from eval.sim.policies import Ctx, SingleLLMTutor
        from tutor.tutor_agent import assignment_target
        tgt = assignment_target(self.piece, assignment)
        act = SingleLLMTutor().decide(Ctx(self.piece, assignment, tgt, notes, take_path, 0, False, turn))
        return Reply(act.feedback, act.next_assignment, "", act.raw_decision, act.reason, act.cost_usd,
                     error=act.error, extra={"parsed": act.extra.get("parsed")})


class FakeTutor(_Padded):
    """For page tests (TUTOR_STUDY_FAKE=1): no LLM, no wait; walks whole -> chunk 0 -> whole."""
    min_wait = 0.0

    def __init__(self, piece_name: str):
        self.piece = piece_by_name(piece_name)

    def _respond(self, take_path, notes, assignment, turn) -> Reply:
        nxt = {"scope": 0, "level": "intermediate"} if turn % 2 == 0 else {"scope": "whole", "level": "full"}
        return Reply(f"Fake feedback {turn}.", nxt, "", "repeat", "fake")


def make_tutor(study, sid: str):
    import os
    s = study.session(sid)
    if os.environ.get("TUTOR_STUDY_FAKE"):
        return FakeTutor(s["piece"])
    if study.system_of(sid) == "agent":
        return AgentHumanTutor(s["piece"], study.memory_dir(sid), f"{study.dir.name}_{sid}")
    return SingleHumanTutor(s["piece"])

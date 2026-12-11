"""memory_window on the tutor agent: what the agent sees is windowed; the default is unchanged (no network)."""
import json

import pytest

from eval.scenarios import presets
from tutor import mastery as M
from tutor import tutor_agent as T
from tutor.lesson import rondo_piece
from tutor.tools import memory

PIECE = rondo_piece()


def session(tmp_path, start, window):
    presets.build(start, tmp_path, "sim", PIECE)
    prog = memory.read_progress("sim", PIECE.name, root=tmp_path)
    return T.TutorSession("sim", "x.mid", PIECE, prog["assignment"], prog, memory_root=tmp_path,
                          memory_window=window)


@pytest.mark.parametrize("start", ["all_chunks_mastered", "stuck_on_chunk_3", "recurring_mistake"])
def test_default_window_is_the_old_behaviour(tmp_path, start):
    s = session(tmp_path, start, None)
    hist = s.progress["history"]
    assert s.visible_history is hist
    assert s._mastery() == M.mastery(hist, PIECE)
    assert s.stuck == M.stuck(hist, PIECE)
    assert s._recurring() == memory.read("sim", PIECE.name, root=tmp_path)
    out = s.get_learner_history()
    assert out["attempts_so_far"] == len(hist)


def test_window_zero_hides_everything_but_in_progress_bookkeeping(tmp_path):
    s = session(tmp_path, "stuck_on_chunk_3", 0)
    s.progress["return_to"] = {"scope": "whole", "level": "full"}
    out = s.get_learner_history()
    assert out["attempts_so_far"] == 0 and out["history_summary"] == [] and out["last_attempts"] == []
    assert not any(r["mastered"] for r in out["mastery"])
    assert out["stuck"] is None and out["recurring_mistakes"] == []
    assert out["pending_refresher"]["return_to"] == {"scope": "whole", "level": "full"}


def test_window_five_sees_only_recent_attempts(tmp_path):
    s_all = session(tmp_path / "a", "all_chunks_mastered", None)
    s5 = session(tmp_path / "b", "all_chunks_mastered", 5)
    assert len(s_all.progress["history"]) > 5
    assert s5.get_learner_history()["attempts_so_far"] == 5
    assert sum(r["mastered"] for r in s5._mastery()) < sum(r["mastered"] for r in s_all._mastery())


def test_recurring_rebuilt_from_window(tmp_path):
    s = session(tmp_path, "recurring_mistake", 3)
    rec = s._recurring()
    assert rec and max(e["count"] for e in rec) == 3        # the same wrong note in the last 3 attempts

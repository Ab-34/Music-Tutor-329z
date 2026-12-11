"""The tutor agent, driven by a scripted fake LLM (no network): tools, decisions, saved progress."""
import json

import pytest

from examples.rondo_learner import SimLearner
from tutor import llm
from tutor.lesson import rondo_piece
from tutor.notes import save_midi
from tutor.tools import memory
from tutor import tutor_agent as T

PIECE = rondo_piece()


@pytest.fixture(autouse=True)
def tmp_memory(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "ROOT", tmp_path / "memory")


def _call(name, args, i):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def scripted(steps):
    """A fake llm.chat that replays one list of tool calls per model turn."""
    seen = []

    def chat(messages, **kw):
        assert kw["tag"] == "tutor"
        seen.append(messages)
        calls = [_call(n, a, f"{len(seen)}_{j}") for j, (n, a) in enumerate(steps[len(seen) - 1])]
        return {"choices": [{"message": {"content": "", "tool_calls": calls}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20}, "cost_usd": 0.002, "cached": False}
    return chat, seen


def take(tmp_path, level, assignment, reps=0, seed=0):
    path = tmp_path / f"{level}_{reps}.mid"
    save_midi(SimLearner(level, seed).play(T.assignment_target(PIECE, assignment), reps), path)
    return str(path)


def test_first_assignment_is_the_whole_piece_at_full_level():
    assert T.current_assignment("new_learner", PIECE) == {"scope": "whole", "level": "full"}


def test_far_off_take_starts_a_beginner_lesson_and_progress_is_saved(tmp_path, monkeypatch):
    chat, seen = scripted([
        [("get_assignment", {}), ("get_learner_history", {})],
        [("transcribe_recording", {})],
        [("compare_to_assignment", {})],
        [("score_performance", {})],
        [("preview_version", {"scope": "0", "level": "beginner"})],
        [("finish_turn", {"tip_kind": "note_names", "decision": "beginner_lesson", "feedback": "Let's start with bars 1-2.",
                          "next_scope": "0", "next_level": "beginner", "reason": "score in the chunk band"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    rec = take(tmp_path, "struggling", T.FIRST_ASSIGNMENT)
    res = T.run_tutor_turn("ana", rec, PIECE)
    assert res["decision"] == "beginner_lesson" and res["rubric"]["band"] == "chunk"
    assert [t["tool"] for t in res["trace"]] == ["get_assignment", "get_learner_history", "transcribe_recording",
                                                  "compare_to_assignment", "score_performance", "preview_version",
                                                  "finish_turn"]
    assert all(t["ok"] for t in res["trace"])
    assert T.current_assignment("ana", PIECE) == {"scope": 0, "level": "beginner"}
    assert memory.read_progress("ana", PIECE.name)["history"][0]["score"] == res["rubric"]["total"]
    assert memory.read("ana", PIECE.name)  # mistakes logged
    # the mistakes the tool reported are located by bar and beat
    tool_out = json.loads(next(m["content"] for m in seen[3] if m.get("role") == "tool" and "candidates" in m["content"]))
    assert all(c["description"].startswith(("Bar", "Pickup")) for c in tool_out["candidates"])


def test_agent_can_keep_only_the_mistakes_it_believes(tmp_path, monkeypatch):
    chat, _ = scripted([
        [("transcribe_recording", {})], [("compare_to_assignment", {})],
        [("finish_turn", {"tip_kind": "note_names", "decision": "polish", "feedback": "Only bar 3.", "mistake_ids": [0],
                          "next_scope": "whole", "next_level": "full", "reason": "close"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    res = T.run_tutor_turn("ben", take(tmp_path, "intermediate", T.FIRST_ASSIGNMENT), PIECE)
    assert len(res["mistakes"]) == 1
    assert sum(res["rubric"]["counts"].values()) == 1      # scored on the one mistake it kept


def test_invalid_next_assignment_is_reported_back_and_can_be_fixed(tmp_path, monkeypatch):
    chat, seen = scripted([
        [("transcribe_recording", {})],
        [("finish_turn", {"tip_kind": "note_names", "decision": "next_chunk", "feedback": "x", "next_scope": "9", "next_level": "full",
                          "reason": "r"})],
        [("finish_turn", {"tip_kind": "note_names", "decision": "next_chunk", "feedback": "x", "next_scope": "1", "next_level": "beginner",
                          "reason": "r"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    res = T.run_tutor_turn("cy", take(tmp_path, "nearly_there", {"scope": 0, "level": "full"}), PIECE)
    assert [t["ok"] for t in res["trace"]] == [True, False, True]
    assert "chunk must be" in res["trace"][1]["error"]
    assert res["next_assignment"] == {"scope": 1, "level": "beginner"}


def test_turn_without_finish_keeps_the_assignment(tmp_path, monkeypatch):
    chat, _ = scripted([[("transcribe_recording", {})]] * 3)
    monkeypatch.setattr(llm, "chat", chat)
    res = T.run_tutor_turn("dee", take(tmp_path, "nearly_there", T.FIRST_ASSIGNMENT), PIECE, max_turns=3)
    assert res["error"] and res["next_assignment"] == T.FIRST_ASSIGNMENT
    assert T.current_assignment("dee", PIECE) == T.FIRST_ASSIGNMENT


def test_every_turn_saves_a_full_transcript(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "TRANSCRIPTS", tmp_path / "sessions")
    chat, _ = scripted([
        [("transcribe_recording", {})], [("compare_to_assignment", {})],
        [("finish_turn", {"tip_kind": "note_names", "decision": "polish", "feedback": "Nice.", "next_scope": "whole", "next_level": "full",
                          "reason": "close"})],
    ])
    monkeypatch.setattr(llm, "chat", chat)
    res = T.run_tutor_turn("eve", take(tmp_path, "nearly_there", T.FIRST_ASSIGNMENT), PIECE)
    [tr] = T.load_transcripts("eve", tmp_path / "sessions")
    assert tr["decision"] == "polish" and tr["attempt"] == 1 and res["transcript"]
    roles = [m["role"] for m in tr["messages"]]
    assert roles[:2] == ["system", "user"] and roles.count("tool") == 3       # every tool result is kept
    assert tr["transcription"] and tr["trace"][-1]["tool"] == "finish_turn"


def test_memory_root_keeps_learners_in_separate_folders(tmp_path, monkeypatch):
    steps = [[("transcribe_recording", {})], [("compare_to_assignment", {})],
             [("finish_turn", {"tip_kind": "note_names", "decision": "beginner_lesson", "feedback": "Bars 1-2.", "next_scope": "0",
                               "next_level": "beginner", "reason": "far off"})]]
    a, b = tmp_path / "a", tmp_path / "b"
    chat, _ = scripted(steps)
    monkeypatch.setattr(llm, "chat", chat)
    T.run_tutor_turn("sim", take(tmp_path, "struggling", T.FIRST_ASSIGNMENT), PIECE, memory_root=a)
    assert T.current_assignment("sim", PIECE, memory_root=a) == {"scope": 0, "level": "beginner"}
    assert T.current_assignment("sim", PIECE, memory_root=b) == T.FIRST_ASSIGNMENT     # untouched
    assert T.current_assignment("sim", PIECE) == T.FIRST_ASSIGNMENT                    # default store untouched
    assert memory.read("sim", PIECE.name, root=a) and not memory.read("sim", PIECE.name)
    assert T.load_transcripts("sim", a / "sessions")                                   # transcripts in the root


# ---- mastery memory ------------------------------------------------------------
import eval.scenarios.presets as presets  # noqa: E402
from eval.scenarios.synth_take import make_take  # noqa: E402

WHOLE = {"scope": "whole", "level": "full"}


def seed(name):
    presets.build(name, memory.ROOT)   # the autouse fixture points ROOT at a temp folder


def finish(decision, scope, level):
    return [("finish_turn", {"tip_kind": "note_names", "decision": decision, "feedback": "f", "next_scope": str(scope),
                             "next_level": level, "reason": "r"})]


def test_history_shows_mastery_summary_and_pending_refresher(monkeypatch):
    presets.build("chinmay_before_attempt_16", memory.ROOT)
    s = T.TutorSession("sim", "x.mid", PIECE, WHOLE, memory.read_progress("sim", PIECE.name))
    h = s.get_learner_history()
    assert [r["mastered"] for r in h["mastery"]] == [True, False, True, True]
    assert h["attempts_so_far"] == 15 and len(h["last_attempts"]) == 3 and h["pending_refresher"] is None
    assert any("attempts 12–15" in line for line in h["history_summary"])


def test_candidates_are_tagged_with_their_chunk(tmp_path):
    seed("all_chunks_mastered")
    path, _ = make_take(PIECE, WHOLE, 60, [3], 0, tmp_path)
    s = T.TutorSession("sim", str(path), PIECE, WHOLE, memory.read_progress("sim", PIECE.name))
    s.transcribe_recording()
    out = s.compare_to_assignment()
    assert out["candidates"] and all(c["chunk"] == 3 and c["in_mastered_chunk"] for c in out["candidates"])
    by = {r["chunk"]: r["candidates"] for r in out["mistakes_by_chunk"]}
    assert by[3] == len(out["candidates"]) and by[0] == 0


def test_refresher_then_pass_returns_to_the_whole_excerpt(tmp_path, monkeypatch):
    seed("all_chunks_mastered")
    chat, _ = scripted([[("transcribe_recording", {})], [("compare_to_assignment", {})], finish("refresher", 3, "full")])
    monkeypatch.setattr(llm, "chat", chat)
    T.run_tutor_turn("sim", str(make_take(PIECE, WHOLE, 60, [3], 0, tmp_path)[0]), PIECE)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"] == {"scope": 3, "level": "full"} and p["return_to"] == WHOLE

    chat, seen = scripted([[("get_learner_history", {})], [("transcribe_recording", {})], finish("next_chunk", "whole", "full")])
    monkeypatch.setattr(llm, "chat", chat)
    T.run_tutor_turn("sim", str(make_take(PIECE, {"scope": 3, "level": "full"}, 100, None, 0, tmp_path)[0]), PIECE)
    hist = json.loads(next(m["content"] for m in seen[1] if m.get("role") == "tool"))
    assert hist["pending_refresher"]["return_to"] == WHOLE            # the agent saw the refresher in progress
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"] == WHOLE and "return_to" not in p


def test_failed_refresher_keeps_the_return_point(tmp_path, monkeypatch):
    seed("all_chunks_mastered")
    chat, _ = scripted([[("transcribe_recording", {})], finish("refresher", 3, "full")])
    monkeypatch.setattr(llm, "chat", chat)
    T.run_tutor_turn("sim", str(make_take(PIECE, WHOLE, 60, [3], 0, tmp_path)[0]), PIECE)
    chat, _ = scripted([[("transcribe_recording", {})], finish("easier", 3, "intermediate")])
    monkeypatch.setattr(llm, "chat", chat)
    T.run_tutor_turn("sim", str(make_take(PIECE, {"scope": 3, "level": "full"}, 35, None, 0, tmp_path)[0]), PIECE)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"] == {"scope": 3, "level": "intermediate"} and p["return_to"] == WHOLE


def test_refresher_must_be_a_mastered_chunk_at_full_level(tmp_path, monkeypatch):
    seed("stuck_on_chunk_3")       # chunks 0-2 mastered, 3 not
    chat, _ = scripted([[("transcribe_recording", {})], finish("refresher", 3, "full"), finish("refresher", 1, "beginner"),
                        finish("refresher", 1, "full")])
    monkeypatch.setattr(llm, "chat", chat)
    res = T.run_tutor_turn("sim", str(make_take(PIECE, {"scope": 3, "level": "full"}, 60, None, 0, tmp_path)[0]), PIECE)
    assert [t["ok"] for t in res["trace"]] == [True, False, False, True]
    assert "mastered chunk at full level" in res["trace"][1]["error"]
    assert res["next_assignment"] == {"scope": 1, "level": "full"}


# ---- drills and tips -----------------------------------------------------------
B78 = {"scope": 3, "level": "full"}


def drill_finish(drill_type, scope=3, level="full", tip="interval", **extra):
    return [("finish_turn", {"tip_kind": tip, "decision": "drill", "feedback": "f", "next_scope": str(scope),
                             "next_level": level, "reason": "r", "drill_type": drill_type, **extra})]


def turn(monkeypatch, steps, a, score, tmp_path, wrong_at=None):
    chat, seen = scripted(steps)
    monkeypatch.setattr(llm, "chat", chat)
    path, _ = make_take(PIECE, a, score, None, 0, tmp_path, wrong_at=wrong_at)
    return T.run_tutor_turn("sim", str(path), PIECE), seen


def test_stuck_learner_history_and_spot_notes(tmp_path, monkeypatch):
    seed("recurring_mistake")
    res, seen = turn(monkeypatch, [[("get_learner_history", {})], [("transcribe_recording", {})],
                                   [("compare_to_assignment", {})], [("get_spot_notes", {"bar": 7, "beat": 2})],
                                   finish("repeat", 3, "full")], B78, 80, tmp_path, wrong_at=[9.333])
    tool = [json.loads(m["content"]) for m in seen[-1] if m.get("role") == "tool"]
    h, spot = tool[0], tool[3]
    assert h["stuck"]["spot"] == "Bar 7, beat 2" and "recurring_mistake" in h["stuck"]["reason"]
    assert "spot" in h["stuck"]["drills"] and "interval" in h["stuck"]["tip_kinds"]
    assert spot["note"] == "G5" and spot["bar_notes"]["verified"] is False
    row = memory.read_progress("sim", PIECE.name)["history"][-1]
    assert row["tip_kind"] == "note_names" and row["stuck_spot"]["where"] == "Bar 7, beat 2"
    assert any(m["pitch"] == 79 and abs(m["time"] - 9.333) < 0.05 for m in row["mistakes"])


def test_drill_then_pass_resumes_the_passage(tmp_path, monkeypatch):
    seed("recurring_mistake")
    res, _ = turn(monkeypatch, [[("transcribe_recording", {})], [("compare_to_assignment", {})],
                                drill_finish("spot", drill_at_mistake_id=0)], B78, 80, tmp_path, wrong_at=[9.333])
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"]["drill"]["type"] == "spot" and abs(p["assignment"]["drill"]["at"] - 9.333) < 0.05
    assert p["drill_return"] == B78 and res["tip_kind"] == "interval"
    d1 = p["assignment"]
    # the spot drill fails: switch to pause_before at the same spot (no mistake id needed), drill_return kept
    res, _ = turn(monkeypatch, [[("transcribe_recording", {})], drill_finish("pause_before", tip="counting")],
                  d1, 50, tmp_path)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"]["drill"] == {"type": "pause_before", "at": d1["drill"]["at"]} and p["drill_return"] == B78
    res, _ = turn(monkeypatch, [[("transcribe_recording", {})],
                                [("finish_turn", {"tip_kind": "note_names", "decision": "resume", "feedback": "f",
                                                  "next_scope": "3", "next_level": "full", "reason": "r"})]],
                  p["assignment"], 100, tmp_path)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"] == B78 and "drill_return" not in p
    from tutor import mastery
    assert not mastery.mastery(p["history"], PIECE)[3]["mastered"]   # passing drills didn't master bars 7-8


def test_back_chain_steps_keep_the_return_point(tmp_path, monkeypatch):
    seed("stuck_on_chunk_3")
    turn(monkeypatch, [[("transcribe_recording", {})], drill_finish("back_chain", drill_notes=4)], B78, 80, tmp_path)
    for k in (8, 0):
        a = memory.read_progress("sim", PIECE.name)["assignment"]
        turn(monkeypatch, [[("transcribe_recording", {})], drill_finish("back_chain", drill_notes=k)], a, 100, tmp_path)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"]["drill"] == {"type": "back_chain", "notes": 0} and p["drill_return"] == B78
    assert len(T.assignment_target(PIECE, p["assignment"]).notes) == 7


def test_drill_inside_a_refresher_returns_twice(tmp_path, monkeypatch):
    seed("all_chunks_mastered")
    turn(monkeypatch, [[("transcribe_recording", {})], [("compare_to_assignment", {})], finish("refresher", 3, "full")],
         WHOLE, 60, tmp_path)
    turn(monkeypatch, [[("transcribe_recording", {})], drill_finish("dotted")], B78, 60, tmp_path)
    p = memory.read_progress("sim", PIECE.name)
    assert p["return_to"] == WHOLE and p["drill_return"] == B78
    turn(monkeypatch, [[("transcribe_recording", {})],
                       [("finish_turn", {"tip_kind": "note_names", "decision": "resume", "feedback": "f",
                                         "next_scope": "3", "next_level": "full", "reason": "r"})]],
         p["assignment"], 100, tmp_path)
    turn(monkeypatch, [[("transcribe_recording", {})], finish("next_chunk", "whole", "full")], B78, 100, tmp_path)
    p = memory.read_progress("sim", PIECE.name)
    assert p["assignment"] == WHOLE and "return_to" not in p and "drill_return" not in p


def test_drill_and_tip_validation(tmp_path, monkeypatch):
    seed("stuck_on_chunk_3")
    res, _ = turn(monkeypatch, [
        [("transcribe_recording", {})],
        [("finish_turn", {"decision": "repeat", "feedback": "f", "next_scope": "3", "next_level": "full",
                          "reason": "r"})],                                              # no tip_kind
        [("finish_turn", {"tip_kind": "note_names", "decision": "resume", "feedback": "f", "next_scope": "3",
                          "next_level": "full", "reason": "r"})],                        # no drill to resume
        drill_finish("spot"),                                                            # stuck_on_chunk_3 has no spot
        drill_finish("juggle"),
        drill_finish("dotted")], B78, 80, tmp_path)
    errs = [t.get("error", "") for t in res["trace"]]
    assert "tip_kind is required" in errs[1] and "no drill is in progress" in errs[2]
    assert "needs drill_at_mistake_id" in errs[3] and "drill type" in errs[4]
    assert res["next_assignment"] == dict(B78, drill={"type": "dotted"})


def test_repeat_inside_a_drill_keeps_the_drill(tmp_path, monkeypatch):
    seed("recurring_mistake")
    turn(monkeypatch, [[("transcribe_recording", {})], [("compare_to_assignment", {})],
                       drill_finish("spot", level="intermediate", drill_at_mistake_id=0)], B78, 80, tmp_path,
         wrong_at=[9.333])
    d = memory.read_progress("sim", PIECE.name)["assignment"]
    res, _ = turn(monkeypatch, [[("transcribe_recording", {})], finish("repeat", 3, "intermediate")], d, 60, tmp_path)
    assert res["next_assignment"] == d                                     # same drill again
    res, _ = turn(monkeypatch, [[("transcribe_recording", {})], finish("easier", 3, "beginner")], d, 40, tmp_path)
    assert res["next_assignment"] == dict(d, level="beginner")             # same drill, lower level
    assert memory.read_progress("sim", PIECE.name)["drill_return"] == B78

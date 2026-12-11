"""The 8 practice actions, the state, chords and fingering."""
import pytest

from tutor.lesson import chunks
from tutor.notes import Note
from tutor.songs import PIECES, piece_by_name
from tutor.studio import actions as A
from tutor.studio.chords import backing_tracks, chords_for, parse_chord, tones
from tutor.studio.fingering import suggest, white_index
from tutor.studio.state import bpm_range, default_state, studio_target

P = piece_by_name("Ode to Joy (part 1)")


def test_every_action_changes_the_state_from_the_start():
    s = default_state(P)
    for act in A.ACTIONS:
        if act == "restart":
            with pytest.raises(ValueError):
                A.apply(P, s, act)
            continue
        new = A.apply(P, s, act, A.default_params(P, s, act))
        assert new != s, act


def test_tempo_is_clamped_and_noop_errors():
    lo, hi = bpm_range(P)
    s = default_state(P)
    for _ in range(10):
        try:
            s = A.apply(P, s, "speed_up", {"percent": 25})
        except ValueError:
            break
    assert s["bpm"] == hi
    with pytest.raises(ValueError, match="fastest"):
        A.apply(P, s, "speed_up", {"percent": 10})
    with pytest.raises(ValueError):
        A.apply(P, s, "slow_down", {"percent": 80})


def test_chunk_next_walks_sections_then_whole():
    s = default_state(P)
    n = len(chunks(P))
    seen = []
    for _ in range(n + 1):
        s = A.apply(P, s, "chunk", {"chunk": "next"})
        seen.append(s["scope"])
    assert seen == list(range(n)) + ["whole"]


def test_target_follows_tempo_and_simplify():
    s = default_state(P)
    t1 = studio_target(P, {**s, "simplify": 0, "bpm": P.bpm})
    t2 = studio_target(P, {**s, "simplify": 0, "bpm": P.bpm / 2})
    assert len(t1.notes) == len(t2.notes) == len(P.melody)
    assert abs(t2.notes[-1].onset - 2 * t1.notes[-1].onset) < 1e-6
    sk = studio_target(P, {**s, "simplify": 2})
    assert len(sk.notes) <= len(t1.notes)


def test_restart_resets_state():
    s = A.apply(P, default_state(P), "fingers", {"on": True})
    assert A.apply(P, s, "restart") == default_state(P)


def test_tips_come_from_the_agent_or_the_rules():
    s = default_state(P)
    assert A.apply(P, s, "tips", {"tips": [{"text": "hi"}]})["tips"] == [{"text": "hi"}]
    assert A.apply(P, s, "tips")["tips"]


@pytest.mark.parametrize("name", list(PIECES))
def test_chords_cover_every_bar_and_mostly_fit_the_downbeat(name):
    p = PIECES[name]
    ch = chords_for(p)
    assert ch and ch[-1][1] >= max(n.onset for n in p.melody) - 1e-6
    bad = 0
    for a, b, c in ch:
        ns = [n for n in p.melody if a - 1e-3 <= n.onset < b - 1e-3]
        bad += bool(ns) and ns[0].pitch % 12 not in tones(*parse_chord(c))
    assert bad <= len(ch) // 4


def test_backing_tracks_on_the_target_clock():
    s = {**default_state(P), "backing": {"guitar": True, "voice": True}}
    t = studio_target(P, s)
    bt = backing_tracks(P, s, t)
    assert bt["guitar"] and bt["voice"]
    assert len(bt["voice"]) == len(t.notes)
    assert all(0 <= g[1] < t.notes[-1].offset for g in bt["guitar"])


@pytest.mark.parametrize("name", list(PIECES))
def test_fingering_is_one_to_five_and_consistent_inside_a_position(name):
    mel = PIECES[name].melody
    fs = suggest(mel)
    assert len(fs) == len(mel) and all(1 <= f <= 5 for f in fs)
    for (a, fa), (b, fb) in zip(zip(mel, fs), zip(mel[1:], fs[1:])):
        base_a = white_index(a.pitch) - fa
        if base_a == white_index(b.pitch) - fb:            # same hand position
            assert (white_index(b.pitch) - white_index(a.pitch)) == fb - fa

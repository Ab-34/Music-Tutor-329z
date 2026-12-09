"""A piano you play with the Mac keyboard, as a Streamlit component (plain HTML/JS in index.html, no build step).

    take = keyboard(key="take_3", bpm=100, beats=4)      # None until the player presses "Submit take"
    if take: notes = to_notes(take["notes"])

Home row A S D F G H J K L ; ' = C4 .. F5 (white keys); W E T Y U O P = C#4 D#4 F#4 G#4 A#4 C#5 D#5.
Timing uses the browser's performance.now(); a take starts at its first note.
"""
from __future__ import annotations

from pathlib import Path

from tutor.notes import Note

MIN_LEN = 0.03      # s: shorter presses (a tap that registered key-up immediately) are stretched to this
KEY_OF = {60: "A", 61: "W", 62: "S", 63: "E", 64: "D", 65: "F", 66: "T", 67: "G", 68: "Y", 69: "H", 70: "U", 71: "J",
          72: "K", 73: "O", 74: "L", 75: "P", 76: ";", 77: "'"}

_component = None


def _comp():
    global _component
    if _component is None:
        import streamlit.components.v1 as components
        _component = components.declare_component("mac_keyboard", path=str(Path(__file__).parent))
    return _component


def keyboard(key: str, bpm: float = 90, beats: int = 4, target: list | None = None, fingers: bool = False,
             backing: dict | None = None) -> dict | None:
    """Render the keyboard. Returns {"notes": [[pitch, onset, offset], ...], "duration_s", "nonce"} after a submit.

    Optional (the practice studio): target = [[pitch, onset_s, offset_s, finger], ...] shows the upcoming keys and a
    Listen button; fingers=True lights up the next key with its finger number; backing = {"guitar": [[pitches,
    onset_s, dur_s, chord], ...] | None, "voice": [[pitch, onset_s, offset_s], ...] | None} plays under the take
    (after a count-in) and under Listen."""
    return _comp()(bpm=bpm, beats=beats, target=target, fingers=fingers, backing=backing, key=key, default=None)


def to_notes(events: list) -> list[Note]:
    """[[pitch, onset_s, offset_s], ...] from the browser -> Notes sorted by onset, times relative to the first note."""
    out = []
    for e in events or []:
        p, on, off = int(e[0]), float(e[1]), float(e[2])
        if not 0 <= p <= 127 or on < 0:
            continue
        out.append(Note(p, on, max(off, on + MIN_LEN), 80))
    out.sort(key=lambda n: (n.onset, n.pitch))
    if out and out[0].onset > 0:
        t0 = out[0].onset
        out = [Note(n.pitch, n.onset - t0, n.offset - t0, n.velocity) for n in out]
    return out


def key_sequence(piece, target) -> str:
    """The keys to press, bar by bar: 'Bar 1: A A G G  |  Bar 2: H H G–' (– marks a long note)."""
    bars: dict[int, list[str]] = {}
    beat = piece.sec_per_beat * target.factor
    for n in target.notes:
        bar = target.bar_beat(n.onset)[0]
        k = KEY_OF.get(n.pitch, "?")
        bars.setdefault(bar, []).append(k + ("–" if n.offset - n.onset >= 1.5 * beat else ""))
    return "  |  ".join(("Pickup" if b == 0 else f"Bar {b}") + ": " + " ".join(ks) for b, ks in sorted(bars.items()))

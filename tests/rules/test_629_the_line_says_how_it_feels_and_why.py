"""Brief 629 (3): what it is told -- the self block's mood line.

Decision 231: the mood should be "more noticable". The line the self block
prints (`mind.mood.mood_line`, rule 70) came from a 3 by 3 grid of words with
wide bands, so a shift rarely changed a word. Now:

* the felt mood in FINER words: a valence word per tenth of the valence scale
  (`V_FLOOR` to `V_CEIL`, 1.5 wide) and an energy word per tenth of the
  arousal scale, so a shift of a tenth of either changes the wording;
* the TREND while the fast layer is moving ("getting irritated", "cheering
  up") and "settling" while it decays back;
* the CAUSE from 627's trace, "<who>:<what>" in words ("Ryan cut it off"),
  "again and again" once the trace holds more than one push.

Every `now` is handed in; no date literal (the instant is the wall clock's,
and only differences of it are used).
"""

from __future__ import annotations

import time
from typing import Any

from mind import mood

CAUSE = "ryan:cut it off"
GAP_S = 180.0


def _state(now: float, valence: float, arousal: float) -> dict[str, Any]:
    state = mood.fresh_state(now, alone=False)
    state["valence"] = state["slow_valence"] = valence
    state["arousal"] = state["slow_arousal"] = arousal
    mood.derive(state, now)
    return state


def test_a_tenth_of_the_valence_scale_changes_the_words() -> None:
    now = time.time()
    tenth = (mood.V_CEIL - mood.V_FLOOR) / 10.0
    v = mood.V_FLOOR
    lines = []
    while v <= mood.V_CEIL - tenth + 1e-9:
        lines.append((v, _state(now, v, 0.45)["mood_line"]))
        v += tenth
    for (v0, a), (v1, b) in zip(lines, lines[1:], strict=False):
        assert a != b, f"valence {v0:.2f} -> {v1:.2f} said the same thing: {a!r}"
    # the resting mood and one tenth above it read differently
    assert _state(now, mood.BASE_V, 0.45)["mood_line"] != \
        _state(now, mood.BASE_V + tenth, 0.45)["mood_line"]


def test_a_tenth_of_the_arousal_scale_changes_the_words() -> None:
    now = time.time()
    for a in (0.25, 0.35, 0.45, 0.55, 0.65, 0.75):
        lo = _state(now, mood.BASE_V, a)["mood_line"]
        hi = _state(now, mood.BASE_V, a + 0.1)["mood_line"]
        assert lo != hi, f"arousal {a:.2f} -> {a + 0.1:.2f}: {lo!r}"


def test_a_rising_sour_trend_is_named_with_its_cause() -> None:
    now = time.time()
    state = _state(now, mood.BASE_V, 0.45)
    calm = state["mood_line"]
    for i in range(3):
        mood.push(state, *mood.DISLIKE, cause=CAUSE, now=now + i * GAP_S)
    line = state["mood_line"]
    assert line != calm
    assert "getting irritated" in line, line
    assert "Ryan cut it off" in line, line
    assert "again and again" in line, line


def test_once_is_named_without_again() -> None:
    now = time.time()
    state = _state(now, mood.BASE_V, 0.45)
    mood.push(state, *mood.DISLIKE, cause=CAUSE, now=now)
    assert "Ryan cut it off" in state["mood_line"]
    assert "again" not in state["mood_line"]


def test_a_bright_trend_is_cheering_up() -> None:
    now = time.time()
    state = _state(now, mood.BASE_V, 0.45)
    mood.push(state, *mood.LIKE, cause="ryan:thanked it", now=now)
    mood.push(state, *mood.LIKE, cause="ryan:thanked it", now=now + GAP_S)
    assert "cheering up" in state["mood_line"]
    assert "Ryan thanked it" in state["mood_line"]


def test_once_the_pushes_stop_it_is_settling_and_then_says_nothing() -> None:
    now = time.time()
    state = _state(now, mood.BASE_V, 0.45)
    for i in range(3):
        mood.push(state, *mood.DISLIKE, cause=CAUSE, now=now + i * GAP_S)
    later = now + 2 * GAP_S + 20 * 60.0
    mood.decay_fast(state, later)
    mood.derive(state, later)
    assert "settling" in state["mood_line"], state["mood_line"]
    assert "getting irritated" not in state["mood_line"]
    much_later = later + 4 * 3600.0
    mood.decay_fast(state, much_later)
    mood.derive(state, much_later)
    assert "settling" not in state["mood_line"]
    assert "Ryan" not in state["mood_line"]

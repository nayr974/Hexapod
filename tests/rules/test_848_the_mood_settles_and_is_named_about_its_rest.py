"""Brief 848: the mood is named about its rest, its slow layer settles, and
what it already records pulls it down.

Ryan: "lets do both". 846's read: the grid's warm band began under the rest
(84.6% of ticks warm-named, no tick ever irritable, sullen or angry); the slow
layer averaged 0.58 against a rest of 0.28; liked to disliked was 23 to 1 by
push. Decision 231 stands under all of it.

  (1) one naming (`mood.name_mood`), its bands about `BASE_V`;
  (2) the slow layer drawn back by pressure growing with its distance, the
      strength the console setting `mood.slow_return`;
  (3) its own unanswered line, a dismissal and a failed tool call, each a
      push for a cause of its own, on its row; and a stretch awake with
      nobody as a slope of flatness on the arousal baseline.

No date literal: a store test's instants are local times on the day of a row
the store stamped.
"""

from __future__ import annotations

import datetime as _dt
import time
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, iso, read_state, write_state

from mind import mood

EXACT = 1e-9


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-848.db") as handle:
        yield handle


def _day(store: Any) -> _dt.date:
    """The local day of a row the store stamped: no date literal."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.848"}},
                 writer="test.848")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()


def _at(day: _dt.date, hour: int, minute: int = 0) -> float:
    return _dt.datetime.combine(day, _dt.time(hour, minute), ZoneInfo(DEFAULT_TZ)).timestamp()


def _start(store: Any, hour: int = 14) -> float:
    t0 = _at(_day(store), hour)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=("ryan",)))
    return t0


def _moves(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == mood.MOVE_EVENT]


def _history(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == "mood_history"]


# ---------------------------------------------------------------- (1) names


@pytest.mark.parametrize("arousal", [0.3, 0.45, 0.7])
def test_AT_REST_THE_WORD_IS_THE_NEUTRAL_ONE(arousal):
    """At rest the line, the grid and the voice name the mood neither warm
    nor cold: the grid's own neutral word for its energy. On main the warm
    band began at 0.15, under the rest, and the rest read warm ("content",
    "mellow" or "bright"; the line's "content"; the voice's happy or
    affectionate).

    MUTATION IT REDS ON: a band edge under `BASE_V`."""
    named = mood.name_mood(mood.BASE_V, arousal)
    neutral = mood.LABEL_GRID[mood._energy(arousal)]["neutral"][0]
    assert named["side"] == "neutral"
    assert mood.label_grid(mood.BASE_V, arousal)["label"] == neutral
    assert mood.feel_words(mood.BASE_V, arousal).split(",")[0] == neutral
    assert mood.core_tag(mood.BASE_V, arousal) in ("curious", "thinking")


def test_A_WARM_NAME_IS_EARNED_ABOVE_REST_AND_A_COLD_ONE_BELOW_IT():
    """Above the band a warm name, below it a cold one; and the cold cells
    are reachable from what a bad stretch produced (846: the days before 627
    sat at 0.14 to 0.29).

    MUTATION IT REDS ON: the negative band edge left at -0.10."""
    up, down = mood.BASE_V + 2 * mood.NEUTRAL_HALF, mood.BASE_V - 2 * mood.NEUTRAL_HALF
    assert mood.label_grid(up, 0.45)["label"] == "content"
    assert {mood.label_grid(down, a)["label"] for a in (0.3, 0.45, 0.7)} == {
        "sullen", "irritable", "angry"}
    assert mood.core_tag(down, 0.3) == "sad" and mood.core_tag(down, 0.7) == "angry"


def test_EVERY_NAMER_READS_THE_ONE_NAMING():
    """The grid, the line's word and the voice's tag are `name_mood`'s, over
    the whole scale."""
    for v10 in range(-5, 11):
        for a10 in range(0, 11):
            v, a = v10 / 10.0, a10 / 10.0
            named = mood.name_mood(v, a)
            assert mood.label_grid(v, a)["label"] == named["label"]
            assert mood.feel_words(v, a) == f"{named['word']}, {named['energy_word']}"
            assert mood.core_tag(v, a) == named["tag"]


def test_THE_HISTORY_ROWS_WORD_IS_THE_LINES(store):
    """`mood_history.word` is the line's leading word, from the one naming."""
    _start(store)
    row = _history(store)[-1]
    state = read_state(store, mood.STATE) or {}
    assert row["word"] == mood.line_word(state)
    assert state["mood_line"].startswith(f"Mood: {row['word']}")


# ------------------------------------------------------- (2) the return


def test_A_SLOW_LAYER_HELD_ABOVE_REST_RETURNS_MOST_OF_THE_WAY_AND_A_NUDGE_STILL_LIFTS(store):
    """A slow layer 0.3 above rest with no input returns most of the way in
    one half-life at the fitted setting -- under a third of the distance
    left, where rule 13 alone (main) leaves half -- and a nudge still lifts
    it.

    MUTATION IT REDS ON: a tick that does not hand `decay_state` the live
    setting; or a return that ignores the distance. At 21:00, so the four
    hours are night (rule 36: no boredom moves the baseline under it)."""
    t0 = _start(store, hour=21)
    state = read_state(store, mood.STATE) or {}
    vb = state["valence_baseline"]
    state["slow_valence"] = state["valence"] = vb + 0.3
    state["fast_valence"] = 0.0
    write_state(store, mood.STATE, state, writer=mood.WRITER)
    later = t0 + mood.HL_VALENCE_MIN * 60.0
    after = mood.tick(store, later, inputs=mood.MoodInputs(present=("ryan",)))
    left = after["slow_valence"] - vb
    assert 0.0 < left < 0.3 / 3.0, left
    assert left == pytest.approx(mood.slow_return_decay(0.3, 0.0, mood.HL_VALENCE_MIN,
                                                        mood.SLOW_RETURN), abs=1e-6)
    before = after["slow_valence"]
    assert mood.nudge_row(store, later + 60.0, 0.15, 0.05, reason="resolved", source="curiosity")
    assert (read_state(store, mood.STATE) or {})["slow_valence"] > before


def test_THE_RETURN_IS_READ_LIVE_FROM_ITS_SETTING(store):
    """`mood.slow_return` is read at each tick: 0 is rule 13 exactly."""
    from brain.console import knobs as knobmod

    assert mood.SLOW_RETURN_KNOB in knobmod.CATALOGUE_BY_NAME
    assert mood.SLOW_RETURN_KNOB in knobmod.READ_BY_THE_MIND
    assert knobmod.CATALOGUE_BY_NAME[mood.SLOW_RETURN_KNOB].value == mood.SLOW_RETURN
    store.set("knobs", mood.SLOW_RETURN_KNOB, {"value": 0.0}, writer="test")
    assert mood.slow_return(store) == 0.0
    t0 = _start(store, hour=21)
    state = read_state(store, mood.STATE) or {}
    vb = state["valence_baseline"]
    state["slow_valence"] = state["valence"] = vb + 0.3
    write_state(store, mood.STATE, state, writer=mood.WRITER)
    after = mood.tick(store, t0 + mood.HL_VALENCE_MIN * 60.0,
                      inputs=mood.MoodInputs(present=("ryan",)))
    assert after["slow_valence"] - vb == pytest.approx(0.15, abs=1e-6)


# --------------------------------------------------- (3) what pulls it down


def test_FIVE_UNANSWERED_LINES_MOVE_VALENCE_DOWN_AND_THE_FIFTH_MORE_THAN_THE_FIRST(store):
    """Its own line he left unanswered, five times in a row: each moves the
    felt valence down, and the fifth more than the first (231's momentum,
    one cause). On main nothing read an unanswered line into the mood."""
    t0 = _start(store)
    moved = []
    for k in range(5):
        at = t0 + 60.0 + k * 120.0
        before = read_state(store, mood.STATE) or {}
        decayed = before["fast_valence"] * mood.half_life_factor(
            at - before["fast_at"], mood.HL_FAST_VALENCE_MIN)
        got = mood.felt_row(store, at, *mood.UNANSWERED, source="social.own_line.unanswered",
                            cause="ryan:left it unanswered")
        assert got is not None
        after = read_state(store, mood.STATE) or {}
        moved.append(decayed - after["fast_valence"])
    assert all(m > 0.0 for m in moved), moved
    assert moved[4] > moved[0], moved


def test_AN_UNANSWERED_LINE_IS_ON_ITS_MOVE_ROW(store):
    """The own-line read's unanswered outcome pushes the mood: one
    `mood.move` row, its source the outcome's event, its sign negative."""
    from brain.social import own_line

    t0 = _start(store)
    row = {"said": "Did you sleep well?", "turn_id": 1, "agenda_ref": "", "who": "ryan"}
    first = {"ts": iso(t0 + 300.0), "id": 2, "text": "", "speaker": "ryan"}
    own_line._not_taken_up(store, row, first, outcome=own_line.OUTCOME_UNANSWERED,
                           run_id="r1", by="window")
    (move,) = _moves(store)
    assert (move["kind"], move["source"], move["sign"]) == (
        mood.MOVE_PUSH, own_line.EVENT_UNANSWERED, -1)
    assert move["dv"] == pytest.approx(mood.UNANSWERED[0])
    assert move["reason"] == "ryan:left it unanswered"


def test_A_DISMISSAL_THAT_WITHDREW_IS_ON_ITS_MOVE_ROW(store):
    """A dismissal that withdrew it pushes the mood; one that did not, no."""
    from brain.social import rows as social_rows
    from brain.turn import gates
    from brain.turn.turns import Turn

    t0 = _start(store)
    fake = SimpleNamespace(store=store, writer="test.848")
    for consumed in (False, True):
        gates.GateStack._dismissal_row(fake, index=0, turn=Turn(text="go away", speaker="ryan"),
                                       wall=t0 + 60.0, chosen="dismissal", p=0.9, ms=5,
                                       fallback=None, consumed=consumed, branch="engine")
    (move,) = _moves(store)
    assert (move["source"], move["sign"]) == (social_rows.DISMISSAL_EVENT, -1)
    assert move["dv"] == pytest.approx(mood.DISMISSED[0])


def test_A_FAILED_TOOL_CALL_IS_ON_ITS_MOVE_ROW(store):
    """A tool call that failed pushes the mood; a read-only refusal is not a
    failure and pushes nothing."""
    from brain.tools import registry
    from brain.turn import engine

    _start(store)
    fake = SimpleNamespace(store=store, writer="test.848")
    run, call = SimpleNamespace(run_id="r1"), SimpleNamespace(name="camera")
    engine.RunEngine._record_tool_call(fake, run, call, registry.error_result(
        "camera", "refused", refused_read_only=True))
    engine.RunEngine._record_tool_call(fake, run, call, registry.error_result("camera", "boom"))
    (move,) = _moves(store)
    assert (move["source"], move["sign"], move["reason"]) == (
        "tool_calls", -1, "self:camera failed")
    assert move["dv"] == pytest.approx(mood.TOOL_FAILED[0])


def test_A_STRETCH_AWAKE_WITH_NOBODY_IS_A_SLOPE_OF_FLATNESS():
    """Time alone lowers the arousal baseline as a slope, not a step: lower
    after 20 minutes than after 5, higher than after 90, and no jump at any
    minute of four hours. On the step tree (one push at the hour) 5 and 20
    minutes read the same.

    MUTATION IT REDS ON: a threshold minute; or flatness that does not grow
    with the time alone."""
    def base(minutes: float) -> float:
        return mood.arousal_baseline(14.0, alone_min=minutes)

    assert base(5) < base(0)
    assert base(90) < base(20) < base(5)
    steps = [base(m) - base(m + 1) for m in range(240)]
    assert all(0.0 <= d < 0.005 for d in steps), max(steps)
    assert mood.alone_flat(10_000) == pytest.approx(mood.ALONE_FLAT_MAX, abs=1e-6)
    assert mood.alone_flat(0.0) == 0.0


def test_THE_TICK_FEELS_THE_TIME_ALONE_AND_AN_ARRIVAL_ENDS_IT(store):
    """The tick reads the waking minutes alone onto its row, and someone
    arriving ends the flatness at once (the arrival's own push lifts the
    arousal; nothing is left pulling it down)."""
    t0 = _start(store, hour=13)
    empty = mood.MoodInputs(present=())
    for k in range(1, 7):
        mood.tick(store, t0 + k * 900.0, inputs=empty)
    flats = [row["alone_flat"] for row in _history(store)]
    assert flats[0] == 0.0
    assert all(b > a for a, b in zip(flats[1:], flats[2:], strict=False)), flats
    back = mood.tick(store, t0 + 7 * 900.0, inputs=mood.MoodInputs(present=("ryan",)))
    assert back["alone_flat"] == 0.0
    assert _history(store)[-1]["alone_flat"] == 0.0


def test_THE_MOVES_NEVER_STAY_ON_THE_STATE_ROW(store):
    t0 = _start(store)
    mood.felt_row(store, t0 + 60.0, *mood.DISMISSED, source="social.dismissal",
                  cause="ryan:sent it away")
    assert mood.MOVES_KEY not in (read_state(store, mood.STATE) or {})
    assert time.time() > 0  # the wall clock is only used through the store's stamp

"""Brief 847: the mood's arithmetic saturates the state, it does not bank.

846's read: the momentum traces kept growing when valence had no room left
and multiplied the next push, so likes landed at 5.2 times their asked size,
`day_felt` sat at 1.0 every day, and four of the last five negative episodes
left the felt valence at 1.0 at the next tick. Decision 231 stands ("if I keep
doing something it doesn't like it's mood shift should accellerate"): a
repeated cause's trace still multiplies its next push. The fault was the
banking:

  (a) a trace grows only by what LANDED, so a push the ceiling or the floor
      absorbed adds nothing to it;
  (b) at the ceiling a negative push moves the felt value down by its size
      (times its own cause's trace if it is a repeat), never spent on a
      standing positive trace of its cause;
  (c) the same at the floor.

And what 846 could not read is on the record: each nudge and episode is a
`mood.move` ledger row (between ticks) or rides the tick's `mood_history` row,
which also carries the line's word.

No date literal: a store test's instants are local times on the day of a row
the store stamped; a pure-state test uses offsets from that same anchor.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, read_state, write_state

from mind import mood

GAP_S = 60.0
LIKED = "ryan:shared something it cares about"
EXACT = 1e-9


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-847.db") as handle:
        yield handle


def _day(store: Any) -> _dt.date:
    """The local day of a row the store stamped: no date literal."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.847"}},
                 writer="test.847")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()


def _at(day: _dt.date, hour: int, minute: int = 0) -> float:
    return _dt.datetime.combine(day, _dt.time(hour, minute), ZoneInfo(DEFAULT_TZ)).timestamp()


def _state_at(store: Any, slow_valence: float, *,
              fast_valence: float = 0.0) -> tuple[dict, float]:
    """A row in hand with its slow layer at `slow_valence` (arousal mid-scale,
    so only valence meets a cap), at 14:00 on the store's day."""
    now = _at(_day(store), 14)
    state = mood.fresh_state(now, alone=False)
    state["slow_valence"] = state["valence"] = slow_valence
    state["slow_arousal"] = state["arousal"] = 0.45
    state["fast_valence"] = fast_valence
    state["fast_at"] = now
    return state, now


def _row(store: Any) -> dict[str, Any]:
    return dict(read_state(store, mood.STATE) or {})


# ------------------------------------------------------- 231 still holds


def test_ONE_DISLIKE_MOVES_LITTLE_AND_THE_FIFTH_OF_A_CAUSE_MOVES_MORE(store):
    """Decision 231, kept: one dislike from rest is "more or less no change"
    (under a tenth of the scale), and the fifth of the same cause in a row
    moves the fast layer more than the first did. NEVER RED: this is green on
    main and must stay green through 847's fix.

    MUTATION IT REDS ON: dropping the trace's multiplier."""
    state, now = _state_at(store, mood.BASE_V)
    moved = []
    for k in range(5):
        before = state["fast_valence"] * mood.half_life_factor(
            now + k * GAP_S - state["fast_at"], mood.HL_FAST_VALENCE_MIN)
        mood.push(state, *mood.DISLIKE, cause="ryan:teased it", now=now + k * GAP_S)
        moved.append(before - state["fast_valence"])
    assert 0.0 < moved[0] < 0.1
    assert moved[4] > moved[0], moved


# ------------------------------------------------------- (b) the ceiling


def test_TEN_LIKES_AT_THE_CEILING_DO_NOT_GROW_THE_TRACE_AND_A_DISLIKE_LANDS(store):
    """Likes for one cause until the felt valence reaches the ceiling, then
    ten more: the cause's trace is no larger than when the ceiling was
    reached. Then one dislike of size d for the same cause (not a repeat of
    its own sign): the next tick's `mood_history` row reads the ceiling
    minus d. On main the ten absorbed likes each banked their strength, and
    the dislike was spent on them: the tick read the ceiling.

    MUTATION IT REDS ON: a trace that grows by the asked strength when the
    ceiling absorbed the push; or a push spent on its cause's trace."""
    t1 = _at(_day(store), 14)
    state = mood.fresh_state(t1, alone=False)
    state["slow_valence"] = state["valence"] = 0.9
    state["slow_arousal"] = state["arousal"] = 0.45
    write_state(store, mood.STATE, state, writer=mood.WRITER)
    for _ in range(5):
        assert mood.push_row(store, t1, *mood.LIKE, cause=LIKED)
        if _row(store)["valence"] >= mood.V_CEIL - EXACT:
            break
    at_ceiling = _row(store)
    assert at_ceiling["valence"] == pytest.approx(mood.V_CEIL, abs=EXACT)
    reached = mood.trace_now(at_ceiling, LIKED, t1)
    for _ in range(10):
        assert mood.push_row(store, t1, *mood.LIKE, cause=LIKED)
    assert mood.trace_now(_row(store), LIKED, t1) <= reached + EXACT
    assert mood.push_row(store, t1, *mood.DISLIKE, cause=LIKED)
    mood.tick(store, t1, inputs=mood.MoodInputs(present=()))
    assert _history(store)[-1]["v"] == pytest.approx(mood.V_CEIL + mood.DISLIKE[0], abs=1e-4)


def test_A_DISLIKE_AT_THE_CEILING_LANDS_ITS_SIZE_WHATEVER_ITS_CAUSES_TRACE(store):
    """A dislike of size d at the ceiling, with a standing positive trace of
    the same cause (likes that landed before the ceiling), lands d. On main
    the trace spent it and the valence stayed at the ceiling.

    MUTATION IT REDS ON: a push the other way spent on its cause's trace."""
    state, now = _state_at(store, mood.V_CEIL)
    state["traces"] = {LIKED: {"t": 5.0, "at": now}}
    got = mood.push(state, *mood.DISLIKE, cause=LIKED, now=now)
    assert state["valence"] == pytest.approx(mood.V_CEIL + mood.DISLIKE[0], abs=EXACT)
    assert got["dv"] == pytest.approx(mood.DISLIKE[0], abs=EXACT)
    #: The trace carries the direction: it unwound by what the dislike applied.
    assert got["trace"] == pytest.approx(5.0 - mood.strength(*mood.DISLIKE), abs=EXACT)


def test_PRESSURE_BEHIND_THE_CEILING_IS_NOT_KEPT(store):
    """A row whose fast layer was left past the room (the slow layer rose
    after it filled) holds no pressure behind the ceiling: a dislike moves
    the felt value down by its own size. On main the excess hid it.

    MUTATION IT REDS ON: `publish_felt` that clamps the felt sum but leaves
    the fast layer past the room."""
    state, now = _state_at(store, 0.8, fast_valence=0.4)
    mood.push(state, *mood.DISLIKE, cause="ryan:teased it", now=now)
    assert state["valence"] == pytest.approx(mood.V_CEIL + mood.DISLIKE[0], abs=EXACT)
    assert state["slow_valence"] + state["fast_valence"] == pytest.approx(
        state["valence"], abs=EXACT)


# ------------------------------------------------------- (c) the floor


def test_TEN_DISLIKES_AT_THE_FLOOR_DO_NOT_GROW_THE_TRACE_AND_A_LIKE_LANDS(store):
    """The mirror at the floor: dislikes the floor absorbed bank nothing on
    their cause's trace, and a like for that cause lands at its size.

    MUTATION IT REDS ON: a trace that grows by the asked strength when the
    floor absorbed the push."""
    cause = "ryan:teased it"
    state, now = _state_at(store, mood.V_FLOOR)
    for _ in range(10):
        mood.push(state, *mood.DISLIKE, cause=cause, now=now)
    assert state["valence"] == pytest.approx(mood.V_FLOOR, abs=EXACT)
    assert mood.trace_now(state, cause, now) == pytest.approx(0.0, abs=EXACT)
    mood.push(state, *mood.LIKE, cause=cause, now=now)
    assert state["valence"] == pytest.approx(mood.V_FLOOR + mood.LIKE[0], abs=EXACT)


def test_PRESSURE_UNDER_THE_FLOOR_IS_NOT_KEPT(store):
    """The mirror of the ceiling's banked row at the floor."""
    state, now = _state_at(store, -0.3, fast_valence=-0.4)
    mood.push(state, *mood.LIKE, cause=LIKED, now=now)
    assert state["valence"] == pytest.approx(mood.V_FLOOR + mood.LIKE[0], abs=EXACT)


# ------------------------------------------------- (a) what the trace holds


def test_A_LIKE_FROM_REST_LANDS_ITS_SIZE_TIMES_THE_TRACE_LANDED_PUSHES_BUILT(store):
    """One like lands from rest; three more meet the ceiling and are
    absorbed; back at rest the next like of that cause lands at its asked
    size times `1 + trace`, the trace being the one landed like's strength.
    On main the absorbed likes had banked theirs too: the like landed at
    about 4.8 times its size.

    MUTATION IT REDS ON: a trace that grows by the asked strength."""
    state, now = _state_at(store, mood.BASE_V)
    mood.push(state, *mood.LIKE, cause=LIKED, now=now)
    #: BRIEF 948: one like's strength, by the saturating shape
    built = mood.renew_trace(0.0, mood.strength(*mood.LIKE), 1.0)
    assert mood.trace_now(state, LIKED, now) == pytest.approx(built, abs=EXACT)
    state["slow_valence"] = mood.V_CEIL
    for _ in range(3):
        mood.push(state, *mood.LIKE, cause=LIKED, now=now)
    assert mood.trace_now(state, LIKED, now) == pytest.approx(built, abs=EXACT)
    state["slow_valence"] = mood.BASE_V
    got = mood.push(state, *mood.LIKE, cause=LIKED, now=now)
    assert got["mult"] == pytest.approx(mood.trace_mult(built), abs=EXACT)  # 948
    assert got["dv"] == pytest.approx(mood.LIKE[0] * mood.trace_mult(built), abs=EXACT)


def test_THE_DAY_FELT_TAKES_WHAT_THE_SLOW_LAYER_TOOK(store):
    """`day_felt` adds what the saturating add applied, not what was asked:
    near the ceiling a +0.2 nudge that moves the slow layer a little banks a
    little. On main it banked 0.2, and the day sat at 1.0.

    MUTATION IT REDS ON: `day_felt` fed the asked `dv`."""
    state, now = _state_at(store, 0.95)
    day = mood.local_date(now, DEFAULT_TZ)
    before = state["slow_valence"]
    mood.nudge(state, 0.2, 0.0, now=now, vb=mood.BASE_V, ab=0.45, source="curiosity")
    took = state["slow_valence"] - before
    assert 0.0 < took < 0.05
    assert state["day_felt"][day] == pytest.approx(took, abs=EXACT)


# ------------------------------------------------------- the record


def _moves(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == mood.MOVE_EVENT]


def _history(store: Any) -> list[dict[str, Any]]:
    return [r["json"] for r in store.query("ledger", where={"source": mood.LEDGER_SOURCE},
                                           order="id")
            if r["json"].get("event") == "mood_history"]


def test_A_CURIOSITY_AND_A_GOALS_NUDGE_AND_EMOTE_ARE_ON_THEIR_ROWS(store):
    """Between ticks (626's hooks): each nudge and each episode is one
    `mood.move` row with its source, sign and size; the state row never
    keeps them.

    MUTATION IT REDS ON: a hook that writes the mood row and no move."""
    t0 = _at(_day(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    assert mood.nudge_hook(store, now=t0 + 60.0, source="curiosity")(0.15, 0.05, "resolved: x")
    assert mood.emote_hook(store, now=t0 + 60.0, source="curiosity")("happy", 0.2)
    assert mood.nudge_hook(store, now=t0 + 120.0, source="goals")(-0.1, 0.0, "stalled")
    got = _moves(store)
    assert [(m["kind"], m["source"], m["sign"]) for m in got] == [
        (mood.MOVE_NUDGE, "curiosity", 1), (mood.MOVE_EPISODE, "curiosity", 1),
        (mood.MOVE_NUDGE, "goals", -1)]
    assert got[0]["size"] == pytest.approx(abs(complex(0.15, 0.05)), abs=1e-4)
    assert got[0]["applied_dv"] > 0.0
    assert got[1]["tag"] == "happy" and got[1]["intensity"] == pytest.approx(0.2)
    assert got[1]["mult"] == pytest.approx(1.0)  # a first time: no trace to meet
    assert got[1]["applied_dv"] == pytest.approx(
        mood.FAST_EPISODE_GAIN * 0.2 * mood.EPISODE_DIRECTION["happy"][0], abs=1e-4)
    assert mood.MOVES_KEY not in (read_state(store, mood.STATE) or {})


def test_AN_ARRIVAL_AND_A_STANDING_APPRAISAL_RIDE_THE_TICKS_ROW(store):
    """In the tick: the arrival's nudge and its episode are on that tick's
    `mood_history` row, with the line's word and felt words beside them.

    MUTATION IT REDS ON: `history_row` without the tick's moves; or the
    moves left on the saved state row."""
    t0 = _at(_day(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    mood.tick(store, t0 + 900.0, inputs=mood.MoodInputs(present=("ryan",)))
    row = _history(store)[-1]
    kinds = {(m["kind"], m["source"]) for m in row["moves"]}
    assert (mood.MOVE_NUDGE, "presence") in kinds
    assert (mood.MOVE_EPISODE, "presence") in kinds
    state = read_state(store, mood.STATE) or {}
    assert mood.MOVES_KEY not in state
    assert row["word"] == mood.line_word(state)
    assert row["word"] and state["mood_line"].startswith(f"Mood: {row['word']}")
    assert row["feel"] == mood.feel_words(state["valence"], state["arousal"])


def test_A_FEELING_FROM_THE_BRAIN_IS_ON_ITS_ROW(store):
    """The brain's feelings (subconscious, inner life) raise through
    `route_effects.apply_emotion`; each is one `mood.move` row too."""
    from brain.mind_loop import route_effects

    t0 = _at(_day(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    assert route_effects.apply_emotion(store, "sad", 0.4, now=t0 + 60.0, nuance="a thought",
                                       source="subconscious")
    (move,) = _moves(store)
    assert (move["kind"], move["source"], move["tag"], move["sign"]) == (
        mood.MOVE_EPISODE, "subconscious", "sad", -1)
    assert move["applied_dv"] < 0.0
    assert mood.MOVES_KEY not in (read_state(store, mood.STATE) or {})

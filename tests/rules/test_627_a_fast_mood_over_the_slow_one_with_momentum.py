"""Brief 627: a fast mood over the slow one, with momentum.

Decision 231, his words: "if I do something it dislikes once, more or less no
change, but if I keep doing something it doesn't like it's mood shift should
accellerate like a person's might", and "a second tier of more elastic mood
... [that] reverts somewhat quickly to the baseline".

Two layers. The SLOW layer is what existed (the circadian baseline, the day
offsets, rule 13's half-lives, rules 15-18's saturating nudge). Over it a FAST
offset in valence and arousal with its own short half-lives, moved at events
(a push for a cause, an episode raised), never at the tick. The FELT mood is
slow plus fast, clamped, and is what the row's `valence`/`arousal` carry, so
every reader gets it. Momentum is pressure and decay only: a trace per cause
that fades on its own half-life and multiplies the next push the same way.

No date literal: every instant is a local time on the day of a row this test's
store stamped. Every `now` is handed in (the fake clock); the mood tick's
15-minute schedule is walked, never replaced.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, read_state

from mind import mood

TICK_S = 900.0  # the mood tick's schedule (`jobs.yaml:35`), walked here
GAP_S = 180.0  # "four times three minutes apart"
CAUSE = "ryan:cut it off"
EXACT = 1e-9


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-627.db") as handle:
        yield handle


def _day(store: Any) -> _dt.date:
    """The local day of a row the store stamped: no date literal."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.627"}},
                 writer="test.627")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()


def _at(day: _dt.date, hour: int, minute: int = 0) -> float:
    zone = ZoneInfo(DEFAULT_TZ)
    return _dt.datetime.combine(day, _dt.time(hour, minute), zone).timestamp()


def _row(store: Any) -> dict[str, Any]:
    return dict(read_state(store, mood.STATE) or {})


def _start(store: Any) -> float:
    """One tick at 14:00 with someone in the room (no boredom, no appraisal
    episode): the row exists and its fast layer is at rest."""
    t0 = _at(_day(store), 14)
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    return t0


def _dislikes(store: Any, t0: float, n: int, *, cause: str = CAUSE) -> float:
    """`n` dislikes for `cause`, `GAP_S` apart from a minute after `t0`.
    Returns the instant of the last."""
    at = t0
    for k in range(n):
        at = t0 + 60.0 + k * GAP_S
        assert mood.push_row(store, at, *mood.DISLIKE, cause=cause)
    return at


# ------------------------------------------------------------ one and four


def test_ONE_DISLIKE_MOVES_THE_FELT_VALENCE_UNDER_A_TENTH(store):
    """"if I do something it dislikes once, more or less no change": one
    dislike moves the felt valence down, by under a tenth of the scale.

    MUTATION IT REDS ON: a dislike as large as a slow nudge cap; or the push
    written to the fast layer but the row's `valence` left the slow one."""
    t0 = _start(store)
    before = _row(store)["valence"]
    _dislikes(store, t0, 1)
    after = _row(store)
    assert 0.0 < before - after["valence"] < 0.1
    assert after["valence"] == pytest.approx(
        mood.clamp(after["slow_valence"] + after["fast_valence"], mood.V_FLOOR, mood.V_CEIL),
        abs=EXACT)


def test_FOUR_DISLIKES_THREE_MINUTES_APART_MOVE_IT_MORE_THAN_FOUR_TIMES_ONE(tmp_path):
    """"if I keep doing something it doesn't like it's mood shift should
    accellerate": the same dislike four times, three minutes apart, moves the
    felt valence more than four times what one alone does.

    MUTATION IT REDS ON: drop the trace's multiplier (four is under four
    times one, the fast layer decaying between); or key the trace by the
    instant rather than the cause."""
    moved: dict[int, float] = {}
    for n in (1, 4):
        with Store.open(tmp_path / f"n{n}.db") as handle:
            t0 = _start(handle)
            before = _row(handle)["valence"]
            _dislikes(handle, t0, n)
            moved[n] = before - _row(handle)["valence"]
    assert moved[1] > 0.0
    assert moved[4] > 4.0 * moved[1], moved


def test_SCATTERED_ANNOYANCES_BUILD_SLOWER_THAN_ONE_THING_REPEATED(tmp_path):
    """Traces for different causes add weakly: four dislikes of four causes
    move the mood less than four of one cause, and more than four pushes with
    no trace at all would (each its lone size, fading between).

    MUTATION IT REDS ON: weigh another cause's trace like the cause's own; or
    weigh it at zero (scattered is only the four lone pushes, decayed)."""
    moved: dict[str, float] = {}
    for arm in ("same", "scattered"):
        with Store.open(tmp_path / f"{arm}.db") as handle:
            t0 = _start(handle)
            before = _row(handle)["fast_valence"]
            assert before == 0.0
            for k in range(4):
                cause = CAUSE if arm == "same" else f"ryan:thing {k}"
                assert mood.push_row(handle, t0 + 60.0 + k * GAP_S, *mood.DISLIKE,
                                     cause=cause)
            moved[arm] = -_row(handle)["fast_valence"]
    step = mood.half_life_factor(GAP_S, mood.HL_FAST_VALENCE_MIN)
    no_trace = -mood.DISLIKE[0] * sum(step ** k for k in range(4))
    assert moved["same"] > moved["scattered"] > no_trace + 1e-6, (moved, no_trace)


# --------------------------------------------------------------- the hour


def test_AN_HOUR_LATER_THE_FAST_LAYER_IS_AT_REST_AND_THE_SLOW_ONE_UNMOVED(tmp_path):
    """"it reverts somewhat quickly to the baseline": an hour after the four
    dislikes, walked on the tick's own schedule, the fast layer is back within
    a hundredth in both channels, and the slow layer is exactly where a twin
    store's is, where nothing was pushed.

    MUTATION IT REDS ON: a fast half-life of the slow layer's length; or the
    push written into the slow layer (`soft_add` on it)."""
    rows: dict[str, dict[str, Any]] = {}
    for arm in ("pushed", "twin"):
        with Store.open(tmp_path / f"{arm}.db") as handle:
            t0 = _start(handle)
            last = t0 + 60.0 + 3 * GAP_S
            if arm == "pushed":
                assert _dislikes(handle, t0, 4) == last
            peak = _row(handle)
            now = t0
            while now + TICK_S <= last + 3600.0:
                now += TICK_S
                mood.tick(handle, now, inputs=mood.MoodInputs(present=()))
            rows[arm] = mood.tick(handle, last + 3600.0, inputs=mood.MoodInputs(present=()))
            rows[f"{arm}.peak"] = peak
    assert rows["pushed.peak"]["fast_valence"] < -0.1  # it did move, and far
    assert abs(rows["pushed"]["fast_valence"]) < 0.01
    assert abs(rows["pushed"]["fast_arousal"]) < 0.01
    assert rows["pushed"]["slow_valence"] == pytest.approx(rows["twin"]["slow_valence"],
                                                           abs=EXACT)
    assert rows["pushed"]["slow_arousal"] == pytest.approx(rows["twin"]["slow_arousal"],
                                                           abs=EXACT)


def test_THE_TICK_ALONE_NEVER_MOVES_THE_FAST_LAYER(store):
    """The fast layer is moved at events, not at the tick: a morning of ticks
    that raise the frustration's `angry` and the standing appraisal's episode
    every fifteen minutes leaves it at rest.

    MUTATION IT REDS ON: feed the tick's own appraisal episodes to the fast
    layer."""
    t0 = _at(_day(store), 9)
    #: last engaged the evening before: six waking hours idle by 09:00
    mood.tick(store, t0 - 15 * 3600.0, inputs=mood.MoodInputs(present=()))
    now = t0
    for _ in range(8):
        row = mood.tick(store, now, inputs=mood.MoodInputs(present=()))
        now += TICK_S
    assert row["episodes"]["angry"]["source"] == "appraise:frustrated"
    assert row["fast_valence"] == 0.0
    assert row["fast_arousal"] == 0.0
    assert row["traces"] == {}


# ------------------------------------------------------------ the unwinding


def test_A_LIKE_FOR_THE_SAME_CAUSE_UNWINDS_THE_TRACE(tmp_path):
    """"a push the other way for that cause spends the trace before it moves
    the mood": after three dislikes a like for the same cause takes its own
    strength off the trace and does not raise the mood; the next dislike then
    moves less than in a twin where no like came.

    MUTATION IT REDS ON: a like that moves the mood before spending the trace;
    or a like that leaves the trace (the next dislike is as steep)."""
    nxt: dict[str, float] = {}
    for arm in ("liked", "twin"):
        with Store.open(tmp_path / f"{arm}.db") as handle:
            t0 = _start(handle)
            last = _dislikes(handle, t0, 3)
            before = _row(handle)
            trace = mood.trace_now(before, CAUSE, last)
            assert trace < -1.0  # a dislike trace, more than one push deep
            at = last + 60.0
            if arm == "liked":
                assert mood.push_row(handle, at, *mood.LIKE, cause=CAUSE)
                liked = _row(handle)
                spent = mood.trace_now(before, CAUSE, at) - mood.trace_now(liked, CAUSE, at)
                assert spent == pytest.approx(-mood.strength(*mood.LIKE), abs=EXACT)
                #: the mood was not raised: only its own decay moved it
                assert liked["fast_valence"] == pytest.approx(
                    before["fast_valence"] * mood.half_life_factor(
                        at - before["fast_at"], mood.HL_FAST_VALENCE_MIN), abs=EXACT)
            pre = _row(handle)
            assert mood.push_row(handle, at + 60.0, *mood.DISLIKE, cause=CAUSE)
            post = _row(handle)
            decayed = pre["fast_valence"] * mood.half_life_factor(
                at + 60.0 - pre["fast_at"], mood.HL_FAST_VALENCE_MIN)
            nxt[arm] = decayed - post["fast_valence"]
    assert 0.0 < nxt["liked"] < nxt["twin"], nxt


def test_TIME_ALONE_LETS_THE_TRACE_GO(store):
    """No counter: an hour and a half after three dislikes the trace has
    faded, and the next dislike moves the mood almost as one alone does."""
    t0 = _start(store)
    last = _dislikes(store, t0, 3)
    late = last + 3 * mood.HL_TRACE_MIN * 60.0
    assert abs(mood.trace_now(_row(store), CAUSE, late)) < 0.5
    state = mood.fresh_state(late, alone=False)
    mood.push(state, *mood.DISLIKE, cause=CAUSE, now=late)
    alone = -state["fast_valence"]
    pre = _row(store)
    assert mood.push_row(store, late, *mood.DISLIKE, cause=CAUSE)
    post = _row(store)
    moved = pre["fast_valence"] * mood.half_life_factor(
        late - pre["fast_at"], mood.HL_FAST_VALENCE_MIN) - post["fast_valence"]
    assert alone <= moved < 1.5 * alone


# ------------------------------------------------------------- the episode


@pytest.mark.parametrize(("tag", "v_sign", "a_sign"), [
    ("angry", -1, 1), ("sad", -1, -1), ("happy", 1, 1), ("sleepy", 0, -1)])
def test_AN_EPISODE_RAISED_SHIFTS_THE_FAST_LAYER_IN_ITS_DIRECTION(store, tag, v_sign, a_sign):
    """"an episode raised moves it in that emotion's direction by its
    intensity, so the eleven tags and the two numbers tell one story". Raised
    through the inner life's own FEEL path (`route_effects.apply_emotion`).

    MUTATION IT REDS ON: drop the episode's push; or flip a tag's direction."""
    from brain.mind_loop import route_effects

    t0 = _start(store)
    assert route_effects.apply_emotion(store, tag, 0.5, now=t0 + 60.0, nuance="a thought",
                                       source="inner_life")
    row = _row(store)
    assert row["episodes"][tag]["intensity"] == pytest.approx(0.5)
    for got, sign in ((row["fast_valence"], v_sign), (row["fast_arousal"], a_sign)):
        assert (got > 0) - (got < 0) == sign, (tag, got)
    direction = mood.EPISODE_DIRECTION[tag]
    assert row["fast_arousal"] == pytest.approx(
        mood.FAST_EPISODE_GAIN * 0.5 * direction[1], abs=EXACT)
    assert row["traces"]["inner_life:" + tag]["t"] != 0.0


def test_THE_HOOKS_OF_626_FEED_THE_FAST_LAYER_BY_THEIR_EMOTE(store):
    """626's inputs reach the fast layer at the event: the emote a resolved
    curiosity or a goal raises (`mood.emote_hook`) pushes the fast layer in
    its tag's direction, and its nudge stays on the slow layer."""
    t0 = _start(store)
    assert mood.emote_hook(store, now=t0 + 60.0, source="curiosity")("happy", 0.2)
    row = _row(store)
    assert row["fast_valence"] == pytest.approx(
        mood.FAST_EPISODE_GAIN * 0.2 * mood.EPISODE_DIRECTION["happy"][0], abs=EXACT)


def test_THE_FAST_LAYER_DOES_NOT_SATURATE(tmp_path):
    """`soft_add`'s saturation stays on the slow layer only: the same dislike
    moves the fast layer by the same amount whether the slow layer sits at
    its baseline or far below it."""
    got = []
    for slow in (mood.BASE_V, mood.V_FLOOR + 0.1):
        state = mood.fresh_state(0.0, alone=False)
        state["slow_valence"] = slow
        mood.push(state, *mood.DISLIKE, cause=CAUSE, now=0.0)
        got.append(state["fast_valence"])
    assert got[0] == pytest.approx(got[1], abs=EXACT)


# ------------------------------------------------------------- the restart


def test_THE_STATE_ROUND_TRIPS_A_RESTART(tmp_path):
    """The row carries both layers and the traces: a brain restarted between
    two dislikes meets the trace the first left, exactly as one that never
    stopped.

    MUTATION IT REDS ON: leave the traces off the saved row; or rebuild the
    fast layer from zero on read."""
    path = tmp_path / "restart.db"
    with Store.open(path) as handle:
        t0 = _start(handle)
        _dislikes(handle, t0, 2)
        saved = _row(handle)
    for key in ("slow_valence", "slow_arousal", "fast_valence", "fast_arousal",
                "fast_at", "traces"):
        assert key in saved, key
    with Store.open(path) as handle:
        back = _row(handle)
        assert back == saved
        assert mood.push_row(handle, t0 + 60.0 + 2 * GAP_S, *mood.DISLIKE, cause=CAUSE)
        restarted = _row(handle)
    with Store.open(tmp_path / "steady.db") as handle:
        t0 = _start(handle)
        _dislikes(handle, t0, 3)
        steady = _row(handle)
    for key in ("valence", "fast_valence", "fast_arousal", "slow_valence"):
        assert restarted[key] == pytest.approx(steady[key], abs=EXACT), key


# ---------------------------------------------------------- the console


def test_THE_MOOD_SERIES_SHOWS_SLOW_FAST_AND_FELT(store):
    """The history row the console's series read carries all three, and the
    series are registered by the keys the writer writes."""
    from brain.console import series_views

    t0 = _start(store)
    _dislikes(store, t0, 2)
    row = mood.history_row(_row(store), t0 + 600.0)
    for name, key in (("mood.valence", "v"), ("mood.valence_slow", "v_slow"),
                      ("mood.valence_fast", "v_fast"), ("mood.arousal", "a"),
                      ("mood.arousal_slow", "a_slow"), ("mood.arousal_fast", "a_fast")):
        assert name in series_views.SERIES, name
        assert key in row, key
    assert row["v_fast"] < 0.0
    assert row["v"] == pytest.approx(row["v_slow"] + row["v_fast"], abs=1e-3)

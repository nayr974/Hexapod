"""BRIEF 919: the needs are relieved by a share sized by what the act yielded.

personality.md 5.2, 4.4, 6.1; decisions 86, 143, 144, 170, 219, 385. Each test
is red on its own assertion on the pre-919 code:

- a living subconscious episode, refreshed each tick, re-stamped the
  engagement anchor (`mood.decay_episodes` / `refresh_episode` set `at=now`,
  `engaged_recently` read it as fresh), so boredom never built by day;
- a pass, a reading, a goal step and a project step each zeroed or near
  zeroed a need; now each eases it by its share (`mood.RELIEF_SHARES`);
- solo work eased connection not at all; now by a small share, and only his
  exchange clears it;
- a finding kept while connection is high carries a weight on its telling.

Every instant is derived from a row the store stamped (no literal date).
"""

from __future__ import annotations

import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.store import Store
from mind.common import DEFAULT_TZ, epoch, read_state, write_state

from mind import agenda, drives, goals, mood


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 never has a brain store."""
    with Store.open(tmp_path / "bench-919.db") as handle:
        yield handle


def _at_hour(store: Any, hour: int) -> float:
    """Today's `hour` local, on the day of a row the store stamped."""
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.919"}},
                 writer="test.919")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    day = _dt.datetime.fromtimestamp(stamp, ZoneInfo(DEFAULT_TZ)).date()
    return _dt.datetime.combine(day, _dt.time(hour), ZoneInfo(DEFAULT_TZ)).timestamp()


def _seed(store: Any, now: float, *, idle_min: float = 240.0,
          growth_days: float = 2.0) -> None:
    """A mood row with the stimulation and growth needs both full."""
    state = mood.fresh_state(now, alone=True)
    state["last_engaged_at"] = now - idle_min * 60.0
    state[mood.GROWTH_AT_FIELD] = now - growth_days * 86400.0
    write_state(store, mood.STATE, state, writer="test.919")


def _stim(store: Any, now: float) -> float:
    held = read_state(store, mood.STATE) or {}
    return drives.restless_level(epoch(held.get("last_engaged_at")), now)


def _growth(store: Any, now: float) -> float:
    return drives.competence_level(drives.read_growth(store).timestamps, now)


def test_a_living_subconscious_episode_no_longer_resets_the_anchor(store):
    t0 = _at_hour(store, 10)
    state = mood.fresh_state(t0, alone=True)
    mood.raise_episode(state, "curious", 0.6, now=t0, source="subconscious")
    write_state(store, mood.STATE, state, writer="test.919")
    mood.tick(store, t0, inputs=mood.MoodInputs(present=()))
    bored = []
    for k in range(1, 11):
        at = t0 + k * 15 * 60.0
        held = read_state(store, mood.STATE)
        #: a thought the subconscious filed as a repeat keeps its feeling alive
        mood.refresh_episode(held, "curious", 0.6, now=at, source="subconscious")
        write_state(store, mood.STATE, held, writer="test.919")
        bored.append(mood.tick(store, at, inputs=mood.MoodInputs(present=()))["bored"])
    held = read_state(store, mood.STATE)
    assert "curious" in held["episodes"], "the episode is still living"
    #: the raise itself counts while it is fresh; its decay never does
    assert epoch(held["last_engaged_at"]) < t0 + mood.ENGAGE_FRESH_S, \
        "a decaying, re-stamped episode is not an engagement"
    assert bored[-1] > bored[0] and bored[-1] > 0.0, bored


def test_a_productive_project_step_eases_more_than_a_dry_one_and_neither_zeroes(tmp_path):
    out = {}
    for yielded in (mood.YIELD_WROTE, mood.YIELD_DRY):
        with Store.open(tmp_path / f"bench-919-{yielded}.db") as handle:
            now = _at_hour(handle, 14)
            _seed(handle, now)
            assert _stim(handle, now) == 1.0 and _growth(handle, now) == 1.0
            mood.relieve(handle, now, mood.ACT_PROJECT_STEP, yielded)
            out[yielded] = (_stim(handle, now), _growth(handle, now))
    (s_w, g_w), (s_d, g_d) = out[mood.YIELD_WROTE], out[mood.YIELD_DRY]
    assert s_w < s_d and g_w < g_d, out
    assert min(s_w, g_w, s_d, g_d) > 0.0, out


def test_no_act_zeroes_a_need_and_every_share_has_its_reason(store):
    now = _at_hour(store, 14)
    for act, by_yield in mood.RELIEF_SHARES.items():
        for yielded, share in by_yield.items():
            assert share.reason.strip(), (act, yielded)
            assert 0.0 <= share.stimulation < 1.0 and 0.0 <= share.growth < 1.0
            assert 0.0 <= share.connection < mood.CONNECTION_EASE_CAP <= 1.0
            _seed(store, now)
            mood.relieve(store, now, act, yielded)
            assert _stim(store, now) > 0.0 and _growth(store, now) > 0.0, (act, yielded)


def test_a_second_step_follows_while_the_need_is_high_and_none_once_it_is_met(store):
    now = _at_hour(store, 14)
    _seed(store, now)
    mood.relieve(store, now, mood.ACT_PROJECT_STEP, mood.YIELD_WROTE)
    assert _stim(store, now) * drives.VALUE_PER_RESTLESS > 0.0, \
        "one step leaves a want for the next"
    steps = 1
    while _stim(store, now) > 0.0 and steps < 50:
        mood.relieve(store, now, mood.ACT_PROJECT_STEP, mood.YIELD_WROTE)
        steps += 1
    assert steps > 1 and _stim(store, now) == 0.0, steps


def _absent_samples(now: float, hours: float) -> list[drives.PresenceSample]:
    n = int(hours * 6)
    return [drives.PresenceSample(ts=now - (n - i) * 600.0, present=False)
            for i in range(n + 1)]


def test_solo_work_eases_connection_by_its_share_and_an_exchange_clears_it(store):
    now = _at_hour(store, 15)
    _seed(store, now)
    samples = _absent_samples(now, 6.0)
    before = drives.tick(store, now, samples=samples)["social"]
    assert before > 0.0
    mood.relieve(store, now, mood.ACT_PROJECT_STEP, mood.YIELD_WROTE)
    after = drives.tick(store, now, samples=samples)["social"]
    assert 0.0 < after < before, (before, after)
    store.append("turns", {"role": "user", "source": "voice", "text": "I'm back",
                           "session_id": "test.919"}, writer="test.919")
    later = epoch(store.query("turns", order="id desc", limit=1)[0]["ts"])
    assert drives.tick(store, later, samples=_absent_samples(later, 6.0))["social"] == 0.0


def test_a_finding_kept_while_connection_is_high_weighs_on_its_telling(store):
    now = _at_hour(store, 15)
    write_state(store, "mind.drives", {"ts": now, "levels": {"social": 0.9}},
                writer="test.919")
    mark = goals.lonely_mark(store)
    assert mark.get(goals.LONELY_FIELD) == pytest.approx(0.9)
    goal = {"id": "g1", "title": "kettles", "origin": "pass"}
    plain = {"n": 1, "at": now, "text": "a kettle sings at 100 C"}
    lonely = {**plain, **mark}
    price = agenda.VALUE_BY_ORIGIN.get(goals.ORIGIN, agenda.DEFAULT_VALUE)
    assert (goals.finding_want(goal, lonely, now=now) or price) \
        > (goals.finding_want(goal, plain, now=now) or price)
    write_state(store, "mind.drives", {"ts": now, "levels": {"social": 0.1}},
                writer="test.919")
    assert goals.lonely_mark(store) == {}, "no weight while connection is low"

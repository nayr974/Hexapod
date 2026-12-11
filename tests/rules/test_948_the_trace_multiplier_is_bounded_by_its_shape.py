"""Brief 948: the trace multiplier cannot run away; nothing is purely additive.

12-06 03:32Z a strength-1 like for `speaker_1:talking with me` moved fast
valence by +3.65: its cause's trace stood at 58 (most of it engagement's
lively-talk pushes under the same key, each adding its full strength), and
the multiplier was `1 + |trace| + 0.25 * others`, with no bound. Now:

  * a renewal the same way moves a trace by `T - (T - |t|) exp(-s / T)`,
    `T` = 4 units: it approaches 4 and cannot pass it; it fades on its
    30-minute half-life as the design (5.1) says;
  * the multiplier is `1 + 2 (1 - exp(-x / 2))`: about `1 + x` while small,
    approaching 3 and never reaching it;
  * so ONE EXCHANGE MOVES FAST VALENCE BY UNDER 0.36 (strength 2, 0.12 x 3).

The 12-06 rows are the live ledger's `mood.exchange` rows of that day, as
stored (`fixtures/948_mood_exchange_12_06.jsonl`, the pushed ones). No date
literal: instants are offsets from a row the store stamped.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from brain.store import Store
from mind.common import epoch

from mind import mood

FIXTURE = Path(__file__).parent / "fixtures" / "948_mood_exchange_12_06.jsonl"
#: The stated bounds, as numbers: a test of the shape, not of its constants.
ONE_EXCHANGE_MAX_DV = 0.36
TRACE_LIMIT = 4.0
MULT_LIMIT = 3.0
YEAR_S = 365.0 * 86400.0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-948.db") as handle:
        yield handle


def _anchor(store: Any) -> float:
    store.append("ledger", {"source": "mood", "json": {"event": "anchor.948"}},
                 writer="test.948")
    stamp = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    assert stamp is not None
    return float(stamp)


def _at_rest(now: float) -> dict[str, Any]:
    """A row with the slow layer at its rest and the fast layer empty, so
    every push has room both ways (the worst case for a trace)."""
    state = mood.fresh_state(now, alone=False)
    state["slow_valence"] = state["valence"] = mood.BASE_V
    state["slow_arousal"] = state["arousal"] = 0.45
    state["fast_valence"] = state["fast_arousal"] = 0.0
    state["fast_at"] = now
    return state


def _rows() -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in FIXTURE.read_text().splitlines() if line.strip()]
    assert len(rows) == 29 and all(r["pushed"] for r in rows)
    return rows


def test_THE_12_06_ROWS_AS_STORED_EACH_MOVE_UNDER_ONE_STRONG_EXCHANGE(store):
    """Each 12-06 row pushed again from rest with its cause's trace where the
    row says it stood (58.03 and 59.44 for the runaway): the move is under
    0.36, what one strength-2 exchange can do at most, and a trace past the
    bound is drawn toward it, never grown. On main the runaway row moves
    +0.72 (the whole room to the ceiling; it asked 3.6).

    MUTATION IT REDS ON: `1 + own + 0.25 * others` unbounded."""
    now = _anchor(store)
    moved: dict[str, dict[str, Any]] = {}
    for row in _rows():
        asked = mood.exchange_push(row["landed"], row["strength"])
        assert asked is not None
        state = _at_rest(now)
        state["traces"] = {row["cause"]: {"t": float(row["trace"]), "at": now}}
        moved[row["_ts"]] = mood.push(state, *asked, cause=row["cause"], now=now)
        moved[row["_ts"]]["stored"] = float(row["trace"])
    worst = max(moved, key=lambda ts: abs(moved[ts]["dv"]))
    assert abs(moved[worst]["dv"]) < ONE_EXCHANGE_MAX_DV, (worst, moved[worst])
    assert all(got["mult"] < MULT_LIMIT for got in moved.values())
    assert all(abs(got["trace"]) <= max(TRACE_LIMIT, abs(got["stored"]))
               for got in moved.values())
    assert abs(moved[worst]["dv"]) > 0.0
    assert mood.EXCHANGE_MOVE_MAX == pytest.approx(ONE_EXCHANGE_MAX_DV)


def test_TEN_THOUSAND_RENEWALS_IN_A_YEAR_STAY_UNDER_THE_LIMITS(store):
    """10,000 renewals of one cause in a simulated year -- a hundred bursts of
    a hundred, two seconds apart, faster than any fade -- each from rest:
    the trace never passes 4 and the multiplier never 3. On main a burst
    builds the trace to about 44.

    MUTATION IT REDS ON: a trace renewed by `t + s`."""
    t0 = _anchor(store)
    state = _at_rest(t0)
    cause = "ryan:talking with me"
    top_trace = top_mult = 0.0
    for burst in range(100):
        start = t0 + burst * (YEAR_S / 100.0)
        for k in range(100):
            now = start + 2.0 * k
            state["fast_valence"] = state["fast_arousal"] = 0.0
            state["fast_at"] = now
            got = mood.push(state, *mood.LIKE, cause=cause, now=now)
            top_trace = max(top_trace, abs(got["trace"]))
            top_mult = max(top_mult, got["mult"])
    assert top_trace <= TRACE_LIMIT, top_trace
    assert top_mult <= MULT_LIMIT, top_mult
    assert top_trace > 3.0, "the renewals never built"


def test_MANY_CAUSES_AT_THEIR_LIMIT_STILL_MEET_A_BOUNDED_MULTIPLIER(store):
    """Fifty other causes, each at its limit, add weakly: the next push meets
    under 3. On main it met 1 + 0.25 x 200 = 51."""
    now = _anchor(store)
    state = _at_rest(now)
    state["traces"] = {f"ryan:thing {i}": {"t": TRACE_LIMIT, "at": now} for i in range(50)}
    got = mood.push(state, *mood.LIKE, cause="ryan:a new one", now=now)
    assert 2.9 < got["mult"] < MULT_LIMIT
    assert abs(got["dv"]) < ONE_EXCHANGE_MAX_DV / 2  # strength 1


def test_A_YEAR_WITH_NO_RENEWAL_LEAVES_UNDER_FIVE_PERCENT(store):
    """A trace at its limit, then a year with none: under 5% of it is left,
    and the multiplier's excess is under 5% of where it started. (Green on
    main too: the fade was always there; this holds it.)"""
    now = _anchor(store)
    cause = "ryan:teased it"
    state = _at_rest(now)
    state["traces"] = {cause: {"t": -TRACE_LIMIT, "at": now}}
    excess0 = mood.trace_mult(TRACE_LIMIT) - 1.0
    later = now + YEAR_S
    assert abs(mood.trace_now(state, cause, later)) < 0.05 * TRACE_LIMIT
    mood.decay_fast(state, later)
    got = mood.push(state, *mood.DISLIKE, cause=cause, now=later)
    assert got["mult"] - 1.0 < 0.05 * excess0


def test_THE_SHAPE_IS_SMOOTH_DIMINISHING_AND_UNWINDS_FASTER():
    """Each repeat adds less than the one before, the multiplier is about
    `1 + x` while small (decision 231's momentum kept), and a push the other
    way takes away its whole strength, more than agreement adds."""
    rng = random.Random(948)
    t, adds = 0.0, []
    for _ in range(20):
        nxt = mood.renew_trace(t, 1.0, 1.0)
        adds.append(nxt - t)
        t = nxt
    assert all(b < a for a, b in zip(adds, adds[1:], strict=False))
    assert t < TRACE_LIMIT
    assert mood.trace_mult(0.05) == pytest.approx(1.05, abs=1e-3)
    for _ in range(200):
        x = rng.uniform(0.0, 1e6)
        #: past x ~ 70 the gap to 3 is under a float's step: at, never over
        assert 1.0 <= mood.trace_mult(x) <= MULT_LIMIT
        assert mood.trace_mult(min(x, 30.0)) < MULT_LIMIT
    near = 3.5
    assert near - mood.renew_trace(near, 1.0, -1.0) > mood.renew_trace(near, 1.0, 1.0) - near
    assert mood.renew_trace(near, 1.0, -1.0) == pytest.approx(2.5)
    assert abs(mood.renew_trace(0.5, 100.0, -1.0)) < TRACE_LIMIT

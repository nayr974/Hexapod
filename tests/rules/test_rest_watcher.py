"""Task 43 Part A: the brain's rest watcher -- wakefulness on a clock.

WHAT COULD BE WRONG HERE AND WOULD BE SILENT, WHICH IS WHY EACH TEST EXISTS

  * **Nothing ticks.** This is the live fault the part closes:
    `RestScalar.tick` had exactly ONE call site, `turn/gates.py:1201`, inside
    `GateStack._decide`. `W` therefore relaxed only when a turn ARRIVED, so
    the robot could only get sleepy while being spoken to. A test that drives
    the scalar directly would pass against that brain; these drive the
    WATCHER, which is the only thing that can fail the way the brain did.
  * **The night multiplier silently doing nothing.** `tau_s()` reads the hour
    from `localtime`, not from the injected clock, so a decay test that never
    pins the hour proves nothing about quiet hours at all.
  * **A frame carrying 0.0 while the scalar holds 0.6.** The frame is built
    from arguments, and a watcher that passed a constant, or read a stale
    store row, would push a body straight back to fully awake eyes. This is
    the fault the whole task exists for, so it is asserted on its own.
  * **A blind frame every tick.** The contract (`body-protocol-v1.md:411-416`)
    is change-gated with a ~60 s keepalive while down, and SILENT while fully
    awake -- because the body's staleness rule fails AWAKE at 300 s, so
    silence already means awake. A 20 s heartbeat would pass any "did it
    send" test and put 4,300 needless frames a day on the robot's socket.
"""

from __future__ import annotations

import dataclasses
import math
import time as _time
from typing import Any

import pytest
from brain.body.rest_watch import (
    ROW_CADENCE,
    ROW_RESTING,
    W_ROW_PERIOD_S,
    RestWatcher,
)
from brain.row_keys import BODY_REST_EVENT, EVENT
from brain.turn import ManualClock
from brain.turn.gates import (
    FRAME_DEPTH_STEP,
    HYST_BAND,
    MODE_ENFORCE,
    GateConfig,
    RestScalar,
)

TAU_MIN = 60.0


# --------------------------------------------------------------------------
# harness
# --------------------------------------------------------------------------


def day() -> _time.struct_time:
    """Noon. Outside `quiet_start`..`quiet_end` (23:00-08:00)."""
    return _time.struct_time((2026, 9, 18, 12, 0, 0, 4, 261, 0))


def night() -> _time.struct_time:
    """02:00. Inside the quiet window, which wraps midnight."""
    return _time.struct_time((2026, 9, 18, 2, 0, 0, 4, 261, 0))


class FakeStore:
    """Just enough store for `RestScalar.save`: one `state.rest` row."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], Any] = {}
        self.writes = 0

    def set(self, table: str, key: str, value: Any, *, writer: str) -> None:
        self.rows[(table, key)] = value
        self.writes += 1

    def get(self, table: str, key: str) -> Any:
        return self.rows.get((table, key))


def build(clock, *, localtime=day, store=None, ledger=None, **knobs):
    """A watcher over a real `RestScalar`, pushing into a list."""
    knobs.setdefault("rest_mode", MODE_ENFORCE)
    knobs.setdefault("rest_tau_min", TAU_MIN)
    scalar = RestScalar(
        dataclasses.replace(GateConfig(), **knobs), clock, localtime=localtime
    )
    sent: list[dict[str, Any]] = []

    def push(frame, session=None):
        sent.append(frame)
        return 1

    watcher = RestWatcher(
        scalar, push=push, store=store, session_id="s1", ledger=ledger, clock=clock
    )
    return watcher, scalar, sent


def run_for(watcher, clock, seconds: float, *, period: float | None = None) -> None:
    """Tick the watcher across `seconds` of its own 20 s period."""
    step = watcher.period_s if period is None else period
    for _ in range(int(seconds // step)):
        clock.advance(step)
        watcher.tick()


# --------------------------------------------------------------------------
# (a) W decays with nobody there, and twice as fast at night
# --------------------------------------------------------------------------


def test_w_decays_untouched_and_twice_as_fast_in_quiet_hours():
    """No turn, no interaction: the watcher alone must move `W`.

    Against the brain this part fixes -- `tick` reachable only from
    `GateStack._decide` -- `W` is still 1.0 after an hour of silence.
    """
    day_clock = ManualClock(1_000.0)
    day_watch, day_scalar, _ = build(day_clock, localtime=day)
    day_watch.tick()  # the first tick establishes the base, decays nothing
    assert day_scalar.w == 1.0

    run_for(day_watch, day_clock, 3_600.0)
    # One tau of daytime decay, with nobody in the room.
    assert day_scalar.w == pytest.approx(math.exp(-1.0), abs=0.01)
    assert day_scalar.w < 1.0, "the watcher ticked nothing: W never moved"

    night_clock = ManualClock(1_000.0)
    night_watch, night_scalar, _ = build(night_clock, localtime=night)
    night_watch.tick()
    run_for(night_watch, night_clock, 3_600.0)

    # `rest_night_mult` halves tau, so the same hour is TWO taus.
    assert night_scalar.w == pytest.approx(math.exp(-2.0), abs=0.01)
    assert night_watch._tau_s() == pytest.approx(day_watch._tau_s() / 2.0)
    # Stated as the ratio the knob names, so a night that quietly stopped
    # being quiet fails here and not only in the absolute above.
    assert math.log(day_scalar.w) / math.log(night_scalar.w) == pytest.approx(0.5, abs=0.02)


# --------------------------------------------------------------------------
# (b) the depth ramp, and the hysteresis that stops a stir flapping `resting`
# --------------------------------------------------------------------------


def test_depth_ramps_between_the_thresholds_and_resting_has_hysteresis():
    clock = ManualClock(1_000.0)
    watcher, scalar, _ = build(clock)
    watcher.tick()
    cfg = scalar.config

    # Above `rest_drowsy_at`: awake, depth pinned at 0.
    scalar.w = cfg.rest_drowsy_at + 0.05
    scalar._recompute(clock.now())
    assert scalar.depth == 0.0
    assert scalar.resting is False

    # Halfway down the band: halfway up the ramp.
    scalar.w = (cfg.rest_drowsy_at + cfg.rest_rest_at) / 2.0
    scalar._recompute(clock.now())
    assert scalar.depth == pytest.approx(0.5, abs=1e-6)
    assert scalar.resting is False, "depth is not the boolean; only W < rest_at rests"

    # Below `rest_rest_at`: full depth, and now resting.
    scalar.w = 0.05
    scalar._recompute(clock.now())
    assert scalar.depth == pytest.approx(1.0, abs=1e-6)
    assert scalar.resting is True

    # THE HYSTERESIS. `rest_stir` is 0.15 and the band is 0.06, so a stir out
    # of REAL rest (W 0.05 -> 0.20) lands above `rest_at` and below
    # `rest_at + HYST_BAND`: the entry test says awake, the exit test says
    # still resting, and the exit test is the one that must win. Without the
    # band a passing noise flaps the name-gate and the eyes on every stir.
    scalar.stir("overheard", now=clock.now())
    assert scalar.w == pytest.approx(0.05 + cfg.rest_stir)
    assert scalar.w > cfg.rest_rest_at, "not the case under test: W must clear rest_at"
    assert scalar.w < cfg.rest_rest_at + HYST_BAND
    assert scalar.resting is True, "a stir flapped `resting`: the band is not held"
    # And the stir DID lighten the sleep, which is its whole job.
    assert scalar.depth == pytest.approx(0.75, abs=1e-6)

    # It exits only above `rest_at + HYST_BAND`.
    scalar.w = cfg.rest_rest_at + HYST_BAND + 0.001
    scalar._recompute(clock.now())
    assert scalar.resting is False


# --------------------------------------------------------------------------
# (c) THE FAULT: the frame carries the depth the scalar holds
# --------------------------------------------------------------------------


def test_the_frame_carries_the_scalars_depth_not_zero():
    """The whole reason Part A exists, asserted on its own.

    A body that reconnects converges on the LAST rest frame it was told. A
    watcher that pushed a constant 0.0 -- or built its frame before ticking --
    would tell a robot two thirds asleep that it is wide awake, and nothing
    else in this file would notice.
    """
    clock = ManualClock(1_000.0)
    store = FakeStore()
    watcher, scalar, sent = build(clock, store=store)
    watcher.tick()

    scalar.w = 0.25  # inside the band: drowsy 0.35 -> rest_at 0.15
    expected = scalar.depth
    assert 0.0 < expected < 1.0

    clock.advance(watcher.period_s)
    frame = watcher.tick()

    assert frame is not None, "the scalar moved two thirds down the band and nothing was sent"
    assert sent and sent[-1] is frame
    assert frame["type"] == "rest"
    assert frame["depth"] != 0.0
    assert frame["depth"] == pytest.approx(round(scalar.depth, 2), abs=0.01)
    assert frame["depth"] == pytest.approx(0.5, abs=0.06)
    # v1 s4.9 / v2 s4.8 -- the five fields the brain builds (`ts` is added on
    # the v2 wire, `body/v2.py:build_rest`), and BRIEF 637's `sleep` (how far
    # under the resting line; 0 here, drowsy and not resting).
    assert set(frame) == {"type", "depth", "resting", "event", "reason", "sleep"}
    assert frame["sleep"] == 0.0
    # And the STORE row moved with it, because the connect-time push reads the
    # row and not this object (`body/server.py:181-190`).
    assert store.rows[("state", "rest")]["json"]["depth"] == pytest.approx(
        scalar.depth, abs=0.001
    )


# --------------------------------------------------------------------------
# (d) the emit rule: change-gated, keepalive while down, silent while awake
# --------------------------------------------------------------------------


def test_emit_rule_is_change_gated_keepalive_while_down_silent_while_awake():
    clock = ManualClock(1_000.0)
    rows: list[dict[str, Any]] = []
    watcher, scalar, sent = build(clock, store=FakeStore(), ledger=rows.append)

    # SILENCE WHILE FULLY AWAKE. `W` starts at 1.0 and tau is an hour, so ten
    # minutes of ticking leaves depth 0 and `resting` False throughout.
    watcher.tick()
    run_for(watcher, clock, 600.0)
    assert watcher.ticks == 31
    assert scalar.depth == 0.0 and scalar.resting is False
    assert sent == [], f"a fully awake watcher sent {len(sent)} frame(s); it must send none"

    # A CHANGE. Depth crosses the 0.05 step, so the next tick emits.
    scalar.w = 0.30
    clock.advance(watcher.period_s)
    assert watcher.tick() is not None
    assert len(sent) == 1

    # UNCHANGED, AND INSIDE THE KEEPALIVE. Two more ticks at 20 s: still
    # nothing, because neither is 60 s past the last emit.
    for _ in range(2):
        clock.advance(watcher.period_s)
        assert watcher.tick() is None
    assert len(sent) == 1

    # THE KEEPALIVE. 60 s after the last emit, an unchanged state is re-sent,
    # because `depth > 0`.
    clock.advance(watcher.period_s)
    keepalive = watcher.tick()
    assert keepalive is not None, "no keepalive 60 s into a depth > 0 state"
    assert keepalive["event"] is None
    # It is a KEEPALIVE and not a change: the decay in those 60 s moved depth
    # by less than the 0.05 step that would have emitted on its own.
    assert abs(keepalive["depth"] - sent[0]["depth"]) < FRAME_DEPTH_STEP
    assert keepalive["depth"] > 0.0

    # AND THE KEEPALIVE DOES NOT APPLY WHILE AWAKE. Back to W = 1.0; five
    # minutes of ticks, and the keepalive must not fire once.
    before = len(sent)
    scalar.wake("test", now=clock.now())
    scalar._event = None  # the wake's own event is not what is under test
    clock.advance(watcher.period_s)
    watcher.tick()
    awake_at = len(sent)
    run_for(watcher, clock, 300.0)
    assert len(sent) == awake_at, (
        "the keepalive fired while fully awake; silence is what means awake"
    )
    assert awake_at >= before

    # The `W` cadence row is INDEPENDENT of all of that: `depth` was 0 for the
    # first ten minutes and the ledger must still carry `W` across them.
    cadence = [r for r in rows if r["reason"] == ROW_CADENCE]
    assert all(r[EVENT] == BODY_REST_EVENT for r in rows)
    assert W_ROW_PERIOD_S == 300.0
    assert len(cadence) >= 3, f"only {len(cadence)} cadence rows across ~20 min of decay"
    early = [r for r in cadence if r["depth"] == 0.0]
    assert early, "no row was written during the stretch where depth is pinned at 0"
    assert all(0.0 <= r["w"] <= 1.0 for r in rows)


# --------------------------------------------------------------------------
# (e) a wake that happens OUTSIDE the watcher, which is every real wake
# --------------------------------------------------------------------------


def test_a_wake_between_ticks_is_recorded_as_a_resting_row():
    """The flip the four tests above cannot see, and the brain's only kind.

    `RestScalar.wake` has its live call sites in the TURN path --
    `GateStack._decide` and `GateStack.on_terminal` (`turn/gates.py`) -- so a
    real wake lands BETWEEN two watcher ticks, from a caller the watcher knows
    nothing about. Every other test in this file moves the scalar through the
    watcher's own `tick`, which is why all four passed while the robot woke on
    2026-09-18 at ~15:16Z and no `body.rest` row with `reason: resting` was
    ever written: the watcher compared `resting` against a value it had read
    one line before its own tick, so it could only ever see a flip it caused
    itself. The comparison is against `_row_resting` -- the last state actually
    WRITTEN TO A ROW -- and this test drives the flip from outside.
    """
    clock = ManualClock(1_000.0)
    rows: list[dict[str, Any]] = []
    watcher, scalar, sent = build(clock, store=FakeStore(), ledger=rows.append)

    watcher.tick()  # the opening tick: primes the gate, writes the first row

    # ASLEEP, by the watcher's own tick. This is the one flip the old
    # comparison could see, and it is asserted so the fix is not a swap of one
    # blindness for another.
    scalar.w = 0.10
    clock.advance(watcher.period_s)
    watcher.tick()
    assert scalar.resting is True
    assert rows[-1]["reason"] == ROW_RESTING, (
        "the watcher's own flip into rest stopped being recorded"
    )
    assert rows[-1]["resting"] is True

    # THE WAKE, IN THE TURN PATH, BETWEEN TICKS. Nothing about this call goes
    # through the watcher; the next tick is the first the watcher hears of it.
    before = len(rows)
    clock.advance(5.0)
    scalar.wake("spoke", now=clock.now())
    assert scalar.resting is False and scalar.w == 1.0

    clock.advance(watcher.period_s - 5.0)
    watcher.tick()

    woke = [r for r in rows[before:] if r["reason"] == ROW_RESTING]
    assert woke, (
        "the robot woke and the instrument built to record it wrote no "
        f"`reason: resting` row; it wrote {[r['reason'] for r in rows[before:]]!r}"
    )
    assert woke[0]["resting"] is False
    # The wake reset `W` to 1.0; the tick that noticed it decayed 15 s of an
    # hour's tau off that, which is the whole of the difference.
    assert woke[0]["w"] > 0.99

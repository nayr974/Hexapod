"""Brief 637: a rest ends by itself (decision 238).

His words: "when the robot goes into a resting state, what should wake it up?
We have some bio-rhythms going on so it feels unnatural for it to sleep during
the day forever", and of the five offered, "Let's do 1 and 2 and 5": a sleep
need that gets used up, lighter sleep by day, and how it wakes shows.

Before 637 wakefulness W only fell; nothing of the robot's own ended a rest,
so a daytime doze with him silent lasted until he spoke. Each test here is red
on that code.

THE HARNESS. The production ticker (`RestWatcher`, every 20 s) over the real
`RestScalar` with the curve on, as the live child runs it
(`BRAIN_REST_CIRCADIAN=1`, read from its environ for this brief). The local
hour advances with the scalar's own fake monotonic clock, from an hour of
TODAY in the curve's zone: no date literal, no sleep, no race.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from brain.body.rest_watch import RestWatcher
from brain.social import moment as moment_mod
from brain.social import rows
from brain.store import Store
from brain.turn import ManualClock, gates
from brain.turn.gates import MODE_ENFORCE, GateConfig, RestScalar
from mind.common import epoch
from mind.gate import resting_depth

from mind import residents

ZONE = ZoneInfo(gates.REST_CIRCADIAN_TZ)
TICK_S = 20.0


def _today_at(hour: float) -> dt.datetime:
    today = dt.datetime.now(ZONE).date()
    base = dt.datetime(today.year, today.month, today.day, tzinfo=ZONE)
    return base + dt.timedelta(seconds=hour * 3600.0)


class Robot:
    """A real scalar, its watcher, a clock and the local hour riding it."""

    def __init__(self, hour: float, *, store=None) -> None:
        self.clock = ManualClock(1000.0)
        self.start = _today_at(hour)
        t0 = self.clock.now()
        self.local = lambda: self.start + dt.timedelta(seconds=self.clock.now() - t0)
        config = dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE,
                                     rest_circadian=True)
        self.rest = RestScalar(config, self.clock, localtime=lambda: self.local().timetuple(),
                               wall_clock=lambda: self.local().timestamp())
        self.frames: list[dict] = []
        self.woke: list[tuple[str, str, str | None]] = []
        self.rest.on_woke = lambda how, reason, who: self.woke.append((how, reason, who))
        self.watch = RestWatcher(
            self.rest, push=lambda frame, session=None: self.frames.append(frame) or 1,
            store=store, session_id="bench-637", clock=self.clock)
        self.watch.tick()

    def hour(self) -> float:
        t = self.local()
        return t.hour + t.minute / 60.0

    def run(self, seconds: float) -> None:
        end = self.clock.now() + seconds
        while self.clock.now() < end:
            self.clock.advance(TICK_S)
            self.watch.tick()

    def until(self, pred, *, limit_s: float) -> float:
        """Tick until `pred()`; seconds taken. Fails at `limit_s`."""
        t0 = self.clock.now()
        while not pred():
            self.clock.advance(TICK_S)
            self.watch.tick()
            assert self.clock.now() - t0 <= limit_s, "the condition never came"
        return self.clock.now() - t0


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "bench-637.db") as handle:
        yield handle


# ---------------------------------------------------------------- (1) the need


def test_with_no_trigger_a_daytime_rest_ends_by_itself_and_its_cause_is_rested(store):
    """Awake at 10:00 with a full need and nobody speaking: it decays into rest
    and, the need spent, surfaces by itself. The rest beat names `rested`."""
    robot = Robot(10.0, store=store)
    residents.rest_beats(store, robot.local().timestamp())  # first sight
    robot.until(lambda: robot.rest.resting, limit_s=4 * 3600)
    asleep_at = robot.clock.now()
    residents.rest_beats(store, robot.local().timestamp())
    dozed = robot.until(lambda: not robot.rest.resting, limit_s=3 * 3600)
    assert 20 * 60 <= dozed <= 40 * 60, f"a full need dozed {dozed / 60:.1f} min"
    assert robot.rest.flip_cause == gates.REST_CAUSE_RESTED == "rested"
    assert robot.rest.snapshot()["cause"] == "rested"
    assert robot.rest.last_wake_reason == "rested"
    assert robot.frames[-1]["event"] == "wake" and robot.frames[-1]["reason"] == "rested"
    beat = residents.rest_beats(store, robot.local().timestamp())
    assert beat["beat"] is not None
    moments = [str(r) for r in store.query("ledger", order="id") if "came back up" in str(r)]
    assert moments and "(rested)" in moments[-1]
    assert robot.clock.now() - asleep_at == dozed


def test_the_need_builds_awake_and_falls_resting():
    robot = Robot(9.0)
    robot.rest.need = 0.2
    robot.run(30 * 60)
    assert not robot.rest.resting
    assert robot.rest.need == pytest.approx(0.2 + 30 / gates.REST_NEED_BUILD_MIN, abs=1e-6)
    robot.rest.need = 1.0
    robot.until(lambda: robot.rest.resting, limit_s=4 * 3600)
    at_rest = robot.rest.need
    robot.run(10 * 60)
    assert robot.rest.resting
    spent = at_rest - robot.rest.need
    assert spent == pytest.approx(10 / gates.REST_NEED_SPEND_MIN, abs=0.02)
    assert robot.rest.snapshot()["need"] == pytest.approx(robot.rest.need, abs=1e-4)


def test_the_need_survives_a_restart():
    robot = Robot(11.0)
    robot.rest.need = 0.37
    row = robot.rest.snapshot()

    class _Row:
        def get(self, kind, key):
            return {"json": row}

    fresh = RestScalar(robot.rest.config, robot.clock, localtime=robot.rest.localtime,
                       wall_clock=lambda: epoch(row["ts"]))
    fresh.load(_Row())
    assert fresh.need == pytest.approx(0.37)


def test_a_night_rest_does_not_end_before_the_curve_lifts():
    """Asleep at 22:30 with a full need: still asleep at 07:00 (the curve at
    2.0, nothing spent since 23:00), and up by itself once it lifts."""
    robot = Robot(22.5)
    robot.rest.w = gates.REST_REST_AT * 0.9
    robot.run(TICK_S)
    assert robot.rest.resting
    surfaced: list[float] = []
    while robot.hour() < 12.0 or robot.hour() > 20.0:
        robot.run(TICK_S)
        if not robot.rest.resting:
            surfaced.append(robot.hour())
            break
    assert surfaced, "it never surfaced"
    assert 7.0 <= surfaced[0] < 8.5, f"surfaced at {surfaced[0]:.2f} local"
    assert robot.rest.flip_cause == "rested"
    assert robot.woke and robot.woke[-1][0] == gates.WOKE_RESTED


def test_the_night_spends_nothing_while_the_curve_holds_it():
    robot = Robot(23.5)
    for hour in (23.5, 0.0, 3.0, 6.9):
        robot.start = _today_at(hour) - dt.timedelta(seconds=robot.clock.now() - 1000.0)
        assert robot.rest.need_spend_factor() == 0.0, hour
    robot.start = _today_at(13.0) - dt.timedelta(seconds=robot.clock.now() - 1000.0)
    assert robot.rest.need_spend_factor() == 1.0


# ---------------------------------------------------------------- (2) depth


def test_daytime_depth_stays_above_the_nights():
    """By day W stops at the doze floor (a sleep depth of a third at most);
    at night it sinks past `REST_DEEP_AT` -- and the frame says so."""
    day = Robot(13.0)
    day.rest.need = 1.0
    day.until(lambda: day.rest.resting, limit_s=4 * 3600)
    lowest, deepest = 1.0, 0.0
    while day.rest.resting:
        day.run(TICK_S)
        lowest = min(lowest, day.rest.w)
        deepest = max(deepest, day.rest.sleep_depth)
    assert lowest >= gates.REST_DOZE_FLOOR_W - 1e-9
    assert deepest < gates.REST_DEEP_AT

    night = Robot(1.5)
    night.rest.w = gates.REST_REST_AT * 0.95
    night.run(30 * 60)
    assert night.rest.resting
    assert night.rest.w < lowest
    assert night.rest.sleep_depth >= gates.REST_DEEP_AT
    assert night.frames[-1]["sleep"] >= gates.REST_DEEP_AT


# ---------------------------------------------------------------- (5) how it woke


def _deep_robot() -> Robot:
    robot = Robot(2.0)
    robot.rest.w = gates.REST_REST_AT * 0.95
    robot.run(30 * 60)
    assert robot.rest.deep
    return robot


def _doze_robot() -> Robot:
    robot = Robot(14.0)
    robot.rest.need = 1.0
    robot.until(lambda: robot.rest.resting, limit_s=4 * 3600)
    robot.run(10 * 60)
    assert robot.rest.resting and not robot.rest.deep
    return robot


def test_a_trigger_in_deep_sleep_yields_the_groggy_event_and_one_in_a_doze_does_not():
    deep = _deep_robot()
    deep.rest.wake("voice", who="Ryan")
    assert deep.woke == [(gates.WOKE_GROGGY, "voice", "Ryan")]
    assert not deep.rest.resting

    doze = _doze_robot()
    doze.rest.wake("voice", who="Ryan")
    assert doze.woke == []
    assert not doze.rest.resting


def test_the_turn_gate_passes_who_to_the_groggy_wake(store, monkeypatch):
    stack = gates.GateStack(config=dataclasses.replace(GateConfig(), rest_mode=MODE_ENFORCE),
                            store=store, clock=ManualClock(1000.0))
    got: list = []
    monkeypatch.setattr(stack.rest, "wake", lambda reason, now=None, *, who=None:
                        got.append((reason, who)))
    stack.wake_now("voice", who="Ryan")
    assert got == [("voice", "Ryan")]


def test_a_self_wake_yields_the_lift():
    robot = _doze_robot()
    robot.until(lambda: not robot.rest.resting, limit_s=3600)
    assert robot.woke == [(gates.WOKE_RESTED, "rested", None)]
    assert robot.rest.self_wakes == 1


# ---------------------------------------------------- the inner life after it


class _Candidate(SimpleNamespace):
    pass


def test_inner_life_passes_run_again_after_a_self_wake(store):
    """Resting, the social gate refuses every pass as `resting` (depth > 0)
    and the mind loop's door (`quiet`) is shut; after the self-wake both are
    open, and the row the mind reads says depth 0."""
    robot = _doze_robot()
    moment = moment_mod.Moment(store, rest=robot.rest, clock=robot.clock.now,
                               wall=lambda: robot.local().timestamp())
    gate = moment_mod.Gate(store, moment, clock=robot.clock.now,
                           wall=lambda: robot.local().timestamp())
    pass_ = _Candidate(target=None, lowest_rung=rows.RUNG_MULL, value=50.0,
                       drive="stimulation", kind="mull", source="inner_life", subject="")

    def refusal() -> str | None:
        decision = gate.price(pass_, episode="637", present=[])
        return None if decision["act"] else decision["why"]

    assert refusal() == "resting"
    assert robot.rest.quiet
    robot.until(lambda: not robot.rest.resting, limit_s=3600)
    assert robot.rest.depth == 0.0
    assert not robot.rest.quiet and not robot.rest.asleep
    assert refusal() != "resting"
    row = dict(robot.rest.snapshot())
    assert resting_depth(row, epoch(row["ts"])) == 0.0


def test_the_app_binds_the_wake_hook_to_the_one_scalar():
    import ast
    from pathlib import Path

    from brain import app as app_mod

    src = Path(app_mod.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    binds = [n for n in ast.walk(tree) if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Attribute) and t.attr == "on_woke" for t in n.targets)]
    assert len(binds) == 1
    assert ast.unparse(binds[0]) == "self.gates.rest.on_woke = self._rest_woke"

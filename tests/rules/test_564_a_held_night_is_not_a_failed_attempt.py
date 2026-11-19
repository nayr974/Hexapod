"""BRIEF 564: a night ended by holds is not a failed attempt at its date.

`nightly.py` gives a date `RETRY_MAX_ATTEMPTS` (3) and then abandons it. A
leg the window's end overtook while it waited on a hold (561, 562) was
stamped `deferred` and counted one of the three, so a date he talked through
on three nights was dropped though nothing failed. Now a held night leaves
the count as it was and the date due the next night (past the retry
lookback too); the count advances only on a date's own failure.

Driven through the brain's real window (`NightlyWindow.run_window`, which
runs tonight's date and then `_run_owed`: the abandon walk and the owed
offers, oldest first) over a real store, with a leg that makes its model
call through `becoming.call_json` (and so `through_holds`) and an integrator
after it. The gateway is a script: a hold raises `GatewayHeld` and its
`wait_free` says the window ended first. Every day comes from the clock.
Nothing reaches an engine, a live store or a service.
"""

from __future__ import annotations

import datetime as _dt
import logging
import time
from dataclasses import replace
from typing import Any

import pytest
from brain.scheduler.nightly import NightlyConfig, NightlyWindow
from brain.store import Store

from mind import becoming
from mind import nightly as n


class GatewayHeld(Exception):
    """The gateway's hold, by the name `through_holds` reads."""


class Gate:
    """One night's gateway: `asks` answers each call in turn ("held" raises
    the hold, "boom" a model error, else the reply); `frees` answers each
    wait for the hold (False: the window's end came first)."""

    def __init__(self, asks: list[Any], frees: list[bool]) -> None:
        self.asks, self.frees = list(asks), list(frees)

    def complete_json(self, *_a: Any, **_k: Any) -> dict:
        step = self.asks.pop(0) if self.asks else "held"
        if step == "held":
            raise GatewayHeld("tier a: the robot is speaking")
        if step == "boom":
            raise ValueError("schema mismatch")
        return {"note": "a day"}

    def wait_free(self) -> bool:
        return self.frees.pop(0) if self.frees else False


def leg(store, digest, target_date) -> dict:
    """A single-call leg, the shape of `becoming.comprehend`."""
    if getattr(digest.gateway, "raises", False):
        raise RuntimeError("the leg's own work failed")
    payload, why = becoming.call_json(digest, [], {}, consumer="leg", wait_held=True)
    if payload is None:
        return {"ok": False, "error": why}
    return {"ok": True}


def after(store, digest, target_date) -> dict:
    """An integrator that reads the leg's work."""
    return {"ok": True}


class Night:
    """The window: tonight's gateway is `gate`, set per night."""

    def __init__(self, store) -> None:
        self.gate: Any = None
        pool = n.NightlyPool(size=1, faculties=[
            n.Faculty(name="leg", run=leg, timeout_s=60.0, deps=(), order=30),
            n.Faculty(name="after", run=after, timeout_s=60.0, deps=("leg",), order=40),
        ])
        pool._runner = self.runner
        self.window = NightlyWindow(store=store, pool=pool,
                                    config=NightlyConfig(gateway=False))

    def runner(self, f, store, digest, day):
        ctx = replace(digest, gateway=self.gate, data=dict(digest.data))
        return (n.DONE, dict(f.run(store, ctx, day)), None, 0)

    def run(self, day: _dt.date, gate: Any) -> dict:
        """The window that targets `day` (02:00 the next morning), then its
        owed pass."""
        import asyncio

        self.gate = gate
        at = _dt.datetime.combine(day + _dt.timedelta(days=1), _dt.time(2, 0),
                                  tzinfo=_dt.UTC)
        return asyncio.run(self.window.run_window(at=at))


class Raises(Gate):
    raises = True


@pytest.fixture()
def store(tmp_path):
    with Store.open(tmp_path / "hexapod-564.db") as handle:
        yield handle


def first_day() -> _dt.date:
    """The held date, from the clock (never a literal)."""
    return _dt.date.fromtimestamp(time.time()) - _dt.timedelta(days=10)


def row(store, day: _dt.date, faculty: str = "leg") -> dict:
    return n.stamp_row(store, faculty, day) or {}


# ------------------- 1. held four nights running: still due, done on the fifth


def test_a_date_held_four_nights_running_stays_due_and_is_done_on_the_fifth(
        store, caplog) -> None:
    night = Night(store)
    day = first_day()
    for k in range(4):
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="brain.scheduler.nightly"):
            night.run(day + _dt.timedelta(days=k), Gate(["held"] * 8, [False] * 8))
        held = row(store, day)
        assert held["last_status"] == "deferred", (k, held)
        assert n.attempts_of(held) == 0, f"night {k}: a hold spent an attempt"
        carried = [r.getMessage() for r in caplog.records
                   if "carried over by a hold" in r.getMessage()]
        assert len(carried) == 1, carried
        assert day.isoformat() in carried[0], carried
        assert all((day + _dt.timedelta(days=j)).isoformat() in carried[0]
                   for j in range(k + 1)), carried
    #: Four days back now, past `RETRY_LOOKBACK_DAYS`: still owed.
    assert day.isoformat() in n.owed_dates(
        store, day + _dt.timedelta(days=4), faculties=night.window.pool.faculties())

    out = night.run(day + _dt.timedelta(days=4), Gate(["ok"] * 8, []))

    assert n.stamped(store, "leg", day), row(store, day)
    assert n.stamped(store, "after", day), "the integrator ran for the held date"
    assert n.attempts_of(row(store, day)) == 1
    assert list(out["owed"]["retried"])[0] == day.isoformat(), "oldest first"
    assert all(n.stamped(store, "leg", day + _dt.timedelta(days=j)) for j in range(5))


# ----------------------------- 2. a leg that raises three nights: abandoned


def test_a_date_whose_leg_raises_three_nights_running_is_abandoned(store) -> None:
    night = Night(store)
    day = first_day()
    for k in range(3):
        night.run(day + _dt.timedelta(days=k), Raises([], []))
        assert row(store, day)["last_status"] == "error"
        assert n.attempts_of(row(store, day)) == k + 1

    out = night.run(day + _dt.timedelta(days=3), Raises([], []))

    assert row(store, day)["last_status"] == "abandoned"
    assert out["owed"]["abandoned"][day.isoformat()] == ["leg"]
    assert day.isoformat() not in out["owed"].get("retried", {})


# ------------------- 3. one held night, then a hold and a real failure: one


def test_a_held_night_then_a_real_failure_advances_the_count_by_one(store) -> None:
    night = Night(store)
    day = first_day()
    night.run(day, Gate(["held"], [False]))

    #: The next night: the owed pass offers `day` after tonight's own date.
    #: Tonight's leg is held and released and answers; `day`'s is held,
    #: released, and fails on its own work.
    night.run(day + _dt.timedelta(days=1),
              Gate(["held", "ok", "held", "boom"], [True, True]))

    failed = row(store, day)
    assert failed["last_status"] == "error", failed
    assert n.attempts_of(failed) == 1, "one real failure, one attempt"
    assert n.retryable(store, "leg", day)

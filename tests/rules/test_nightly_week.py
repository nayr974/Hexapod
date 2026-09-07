"""The nightly window over a fake week. Task 18 Part A's acceptance test.

"Tests: the window with a fake clock over a week, including a night where the
brain is down at 02:00 and one where a faculty times out, checking the target
dates every faculty saw" (the brief, Part A).

Nothing sleeps: `brain.scheduler.FakeTime` is the scheduler's wall clock, its
elapsed-time source and the sleep its loop waits on, so seven nights pass in
milliseconds and in a fixed order. The store is a real SQLite file, so the
per-(faculty, target date) stamps are asserted against the real `jobs` schema.

The table this file prints into `docs/results/18-mind-slice-2.md` is
`test_the_week`'s `WEEK`: one row per night, the target date every faculty
saw, and the outcome of each.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import time as _time
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.scheduler import FakeTime, build_scheduler
from brain.scheduler.nightly import (
    WINDOW_JOB,
    NightlyConfig,
    NightlyWindow,
)
from brain.store import Store
from mind.nightly import (
    DONE,
    FAILED,
    SKIPPED,
    TIMEOUT,
    Digest,
    Faculty,
    NightlyPool,
    inline_runner,
    stamp_row,
    stamped,
)

pytestmark = pytest.mark.asyncio

TZ = ZoneInfo("America/Vancouver")


def at(text: str) -> _dt.datetime:
    return _dt.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


def day(text: str) -> _dt.date:
    return _dt.date.fromisoformat(text)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


class Rewarm:
    async def __call__(self):
        return None


class Faculties:
    """Four faculties in the rules' shape, each recording its target date."""

    def __init__(self) -> None:
        self.seen: dict[str, list[_dt.date]] = {}
        self.fail: set[str] = set()

    def make(self, name: str, order: int, deps: tuple[str, ...] = (), **kw) -> Faculty:
        def run(store: Any, digest: Digest, target_date: _dt.date) -> dict:
            self.seen.setdefault(name, []).append(target_date)
            if name in self.fail:
                raise RuntimeError(f"{name} failed on purpose")
            if name == "becoming":
                digest.data.update({"day_summary": f"the day of {target_date}"})
            return {"name": name, "date": target_date.isoformat(),
                    "saw": digest.get("day_summary")}

        return Faculty(name=name, run=run, timeout_s=5.0, order=order, deps=deps, **kw)

    def all(self) -> list[Faculty]:
        return [
            self.make("opinions", 10),
            self.make("becoming", 30, deps=("opinions",)),
            self.make("people", 50, deps=("becoming",)),
            self.make("predict", 80, tier="b", priority=1),
        ]


async def wait_for(predicate, *, timeout_s: float = 10.0) -> bool:
    """Wait, in real time, for work the fake clock started to finish.

    `FakeTime` moves the scheduler's wall clock; it does not move the CPU. The
    window handler runs the pool on a worker thread (`asyncio.to_thread`, so
    the brain's loop keeps answering the robot through the night), and a
    thread finishes when it finishes. This is the only real waiting in the
    file, it is bounded, and it waits on the outcome rather than on a duration.
    """
    deadline = _time.monotonic() + timeout_s
    while _time.monotonic() < deadline:
        if predicate():
            return True
        await asyncio.sleep(0.005)
    return False


async def night(time, window, scheduler, *, seconds: float = 120.0,
                expect: bool = True) -> None:
    """Advance past the window's start and wait for that run to land.

    The clock stops moving while a job is in flight. It has to: the window's
    handler runs the pool on a worker thread in REAL time, and its wall-clock
    cap is a `FakeTime.sleep(11400)` -- so a fake clock that walks a whole day
    forward while the thread is still starting cancels the run as a timeout
    that never happened. A real night does not have that problem, and neither
    does this one once the two clocks are made to wait for each other.
    """
    before = window.last.get("started")
    left = float(seconds)
    while left > 0:
        step = min(60.0, left)
        await time.advance(step)
        await time.settle(8)
        left -= step
        if scheduler.running:
            await wait_for(lambda: not scheduler.running)
            await time.settle(8)
    landed = await wait_for(lambda: window.last.get("started") not in (None, before))
    assert landed is expect, f"window run landed={landed}, expected {expect}"


def build(store, time, *, runner=None, config: NightlyConfig | None = None):
    """A scheduler with the shipped registry plus the window job."""
    scheduler = build_scheduler(store=store, rewarm=Rewarm(), time=time)
    engines = Faculties()
    pool = NightlyPool(
        faculties=engines.all(),
        size=1,
        runner=runner or inline_runner(),
        window=(config or NightlyConfig()).window,
    )
    window = NightlyWindow(store=store, gateway=None,
                           config=config or NightlyConfig(), pool=pool)
    return scheduler, window, engines


# ------------------------------------------------------------- the week


async def test_the_week(store):
    """Seven nights. Every night runs; every faculty sees the day that ended.

    `catch_up=False`: the boot catch-up is the *next* test's subject, and on a
    brand-new store it would run an eighth window for the night before the
    week began. The table this produces is in `docs/results/18-mind-slice-2.md`.
    """
    time = FakeTime(at("2026-09-07 01:00"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    table: list[tuple[str, str, dict[str, str]]] = []
    try:
        for _ in range(7):
            await night(time, window, scheduler, seconds=24 * 3600)
            table.append((
                time.now().date().isoformat(),
                window.last["target_date"],
                {f["name"]: f["state"] for f in window.last["faculties"]},
            ))
    finally:
        await scheduler.stop()

    nights = [day(f"2026-09-{n:02d}") for n in range(7, 14)]
    targets = [n - _dt.timedelta(days=1) for n in nights]
    for name in ("opinions", "becoming", "people", "predict"):
        assert engines.seen[name] == targets, name
    # Every faculty of every night is stamped `success` on its own date.
    for target in targets:
        for name in ("opinions", "becoming", "people", "predict"):
            assert stamped(store, name, target), (name, target)
    # One row per night: the night, the target date, four `done` faculties.
    assert [row[1] for row in table] == [t.isoformat() for t in targets]
    assert all(set(row[2].values()) == {DONE} for row in table)
    # And the digest reached the dependents with the right day on it.
    row = stamp_row(store, "people", targets[-1])
    assert row["after_guards"]["outcome"]["saw"] == f"the day of {targets[-1]}"


async def test_the_window_fires_at_0145_and_targets_yesterday(store):
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        assert scheduler.next_fire(WINDOW_JOB) == at("2026-09-08 01:45")
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()
    assert engines.seen["becoming"] == [day("2026-09-07")]


# -------------------------------------------- the night the brain was down


async def test_a_brain_down_at_0200_catches_up_on_the_missed_target_date(store):
    """Task 11 D9's re-derivation: `misfire: coalesce`, one catch-up at boot.

    The catch-up runs at 09:12, seven hours late -- and still summarises the
    7th, because the target date comes from the window's own scheduled fire
    (01:45 on the 8th) and not from the clock at handler time. That is D2's
    bug ("a coalesce catch-up that fires after noon of the following day ...
    summarizes the wrong day") closed.
    """
    time = FakeTime(at("2026-09-08 09:12"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    assert scheduler.should_catch_up(scheduler.spec(WINDOW_JOB), time.now())[0] is True
    await scheduler.start()
    try:
        await night(time, window, scheduler, seconds=5)
    finally:
        await scheduler.stop()
    assert engines.seen["becoming"] == [day("2026-09-07")]
    assert stamped(store, "becoming", day("2026-09-07"))
    row = store.get("jobs", WINDOW_JOB)
    assert row["last_status"] == "success"


# ----------------------------------------------- the night a faculty timed out


def timing_out(name: str, inner):
    """A runner that reports one faculty as killed at its timeout.

    The kill itself is a real SIGTERM to a real child, tested in
    `test_nightly.py::test_a_timeout_kills_that_faculty_alone...`; what this
    one holds is the window's behaviour around it -- the others still run, the
    gap is recorded, and the next arming of the same date resumes only the one
    that did not finish.
    """

    def run(f, store, digest, target_date):
        if f.name == name:
            return (TIMEOUT, {"error": f"timed out after {f.timeout_s:g}s"}, None, 124)
        return inner(f, store, digest, target_date)

    return run


async def test_a_faculty_times_out_the_others_run_and_the_gap_is_recorded(store):
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(
        store, time, runner=timing_out("becoming", inline_runner()))
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()

    target = day("2026-09-07")
    states = {f["name"]: f for f in window.last["faculties"]}
    assert states["becoming"]["state"] == TIMEOUT
    assert states["opinions"]["state"] == DONE
    assert states["people"]["state"] == DONE     # ran with what exists
    assert states["predict"]["state"] == DONE
    assert states["people"]["outcome"]["gaps"]["becoming"].startswith("timeout")
    assert stamp_row(store, "becoming", target)["last_status"] == "timeout"
    assert stamped(store, "becoming", target) is False

    # The same target date, armed again: only the one that did not finish runs.
    engines.seen.clear()
    out = window.pool.run(store, target_date=target)
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert states["becoming"] == TIMEOUT          # still timing out, still tried
    assert states["opinions"] == SKIPPED
    assert states["people"] == SKIPPED
    assert states["predict"] == SKIPPED
    # Nothing re-ran: the three that finished are stamped for this date, and
    # the one that did not is the only one the pool started (this runner never
    # reaches the faculty it is killing, which is what a kill looks like).
    assert engines.seen == {}


# ------------------------------------------------- the restart mid-window


async def test_a_restart_mid_window_resumes_the_missing_faculties(store):
    """The killed-mid-run guard refuses a catch-up; the stamp resumes the night.

    The two are different mechanisms on purpose: "fan-out is non-atomic, do
    not wholesale re-run" (ops-6) keeps the boot catch-up out of a half-run
    window, and the per-(faculty, date) stamp is what lets the resume finish
    only what is missing.
    """
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(
        store, time, runner=timing_out("people", inline_runner()))
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()
    target = day("2026-09-07")
    assert stamped(store, "opinions", target) and stamped(store, "becoming", target)
    assert not stamped(store, "people", target)

    # The brain comes back at 03:10, still inside the window.
    time2 = FakeTime(at("2026-09-08 03:10"))
    scheduler2, window2, engines2 = build(store, time2)
    window2.attach(scheduler2)
    # The boot catch-up must NOT re-run the window: the row is a job that ran.
    assert scheduler2.should_catch_up(scheduler2.spec(WINDOW_JOB), time2.now())[0] is False
    # The resume is armed instead, and it is what finishes the night.
    assert window2.armed is not None
    await scheduler2.start(catch_up=False)
    try:
        await night(time2, window2, scheduler2, seconds=200)
    finally:
        await scheduler2.stop()

    assert engines2.seen == {"people": [target]}
    assert stamped(store, "people", target) is True


async def test_no_resume_is_armed_when_the_night_is_already_complete(store):
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()

    time2 = FakeTime(at("2026-09-08 03:10"))
    scheduler2, window2, _ = build(store, time2)
    window2.attach(scheduler2)
    assert window2.armed is None


async def test_outside_the_window_nothing_is_armed(store):
    time = FakeTime(at("2026-09-08 13:00"))
    scheduler, window, _ = build(store, time)
    window.attach(scheduler)
    assert window.armed is None


# ------------------------------------------------------ dependency failure


async def test_a_dependency_that_failed_does_not_skip_the_night(store):
    """D1: the `after:` guard writes `skipped` and becoming does not run at all
    today. In the pool the dependent runs with what exists and records the gap."""
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(store, time)
    engines.fail.add("becoming")
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()
    states = {f["name"]: f for f in window.last["faculties"]}
    assert states["becoming"]["state"] == FAILED
    assert states["people"]["state"] == DONE
    assert "failed" in states["people"]["outcome"]["gaps"]["becoming"]
    assert engines.seen["people"] == [day("2026-09-07")]


# ------------------------------------------------------------ the one-shot


async def test_once_at_arms_exactly_one_window(store):
    """`BRAIN_NIGHTLY_ONCE_AT`: Part F's "run once tonight", no console needed."""
    time = FakeTime(at("2026-09-08 21:00"))
    config = NightlyConfig(once_at="22:30")
    scheduler, window, engines = build(store, time, config=config)
    registered = window.attach(scheduler)
    assert "nightly_once" in registered
    assert window.armed == at("2026-09-08 22:30").isoformat()
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler, seconds=2 * 3600)
    finally:
        await scheduler.stop()
    # It ran once, for the service day that is ending, and did not re-arm.
    assert engines.seen["becoming"] == [day("2026-09-08")]
    assert scheduler.next_fire("nightly_once") is None


# ------------------------------------------------------------- the health


async def test_health_reports_the_window_the_date_and_every_faculty(store):
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, _ = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
        health = window.health()
    finally:
        await scheduler.stop()

    assert health["window"] == "01:45-04:45"
    assert health["target_date"] == "2026-09-07"
    assert health["next_window"] == at("2026-09-09 01:45").isoformat()
    names = [f["name"] for f in health["faculties"]]
    assert names == ["opinions", "becoming", "people", "predict"]
    for entry in health["faculties"]:
        assert entry["state"] == DONE
        assert entry["ended"] >= entry["started"]
        assert entry["outcome"]["name"] == entry["name"]


async def test_health_reads_the_stamps_after_a_restart(store):
    """A brain restarted after the window still reports the night it ran."""
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, _ = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()

    time2 = FakeTime(at("2026-09-08 03:30"))
    scheduler2, window2, _ = build(store, time2)
    window2.attach(scheduler2)
    health = window2.health()          # nothing ran in THIS process
    assert health["target_date"] == "2026-09-07"
    assert [f["state"] for f in health["faculties"]] == [DONE] * 4
    assert all(f["outcome"] for f in health["faculties"])


# --------------------------------- F2: the night a faculty said `ok: false`


def refusing(name: str, inner, *, error: str = "GatewayFailed: DeadlineExceeded"):
    """A runner whose one faculty *runs* and reports that it did not work.

    This is the night of 2026-09-06 in one line: becoming's comprehension hit
    its deadline, becoming caught it and returned an outcome rather than
    raising, and the pool called that a terminal success
    (`docs/results/18-mind-slice-2.md` F.3, finding F2).
    """

    def run(f, store, digest, target_date):
        if f.name == name:
            return (DONE, {"ok": False, "action": "comprehend", "error": error}, None, 0)
        return inner(f, store, digest, target_date)

    return run


async def test_a_faculty_that_returns_ok_false_is_a_gap_and_the_next_arming_re_runs_it(store):
    """Finding F2 and the ruling of 2026-09-07: "`ok: false` is a gap, not a
    success ... and the resume guard retries it on the next window for that
    target date"."""
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, engines = build(
        store, time, runner=refusing("becoming", inline_runner()))
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
    finally:
        await scheduler.stop()

    target = day("2026-09-07")
    states = {f["name"]: f for f in window.last["faculties"]}
    # It ran, it failed at its job, and the other three still finished.
    assert states["becoming"]["state"] == FAILED
    assert states["becoming"]["outcome"]["ok"] is False
    assert [states[n]["state"] for n in ("opinions", "people", "predict")] == [DONE] * 3
    # Its dependant ran with what exists and was told what was missing (D1) --
    # which on the night it was not, because the stamp said success.
    assert states["people"]["outcome"]["gaps"]["becoming"].startswith("failed")
    assert "DeadlineExceeded" in states["people"]["outcome"]["gaps"]["becoming"]
    assert stamp_row(store, "becoming", target)["last_status"] == "error"
    assert stamped(store, "becoming", target) is False

    # The same target date, armed again: only becoming runs, and this time the
    # call comes back.
    engines.seen.clear()
    # The same four faculties, over a runner whose gateway is back.
    out = NightlyPool(faculties=engines.all(), size=1,
                      runner=inline_runner()).run(store, target_date=target)
    states = {f["name"]: f["state"] for f in out["faculties"]}
    assert states == {"opinions": SKIPPED, "becoming": DONE,
                      "people": SKIPPED, "predict": SKIPPED}
    assert engines.seen == {"becoming": [target]}
    assert stamped(store, "becoming", target) is True


# ------------------------- F1: health does not show another date's faculties


async def test_health_does_not_read_a_run_of_another_target_date(store):
    """Task 18 Part F, finding F1.

    `self.last` is written when a window *returns*, so for the 93 s the night
    of 2026-09-06 was running, `/health.nightly` reported the new target date
    beside the previous night's eighteen faculties, every outcome stamped
    `"date": "2026-09-05"`. A.6 says the block "reads the live run when there
    is one and the stamps otherwise"; the run has to be a run of the date the
    block is reporting.
    """
    time = FakeTime(at("2026-09-08 01:44"))
    scheduler, window, _ = build(store, time)
    window.attach(scheduler)
    await scheduler.start(catch_up=False)
    try:
        await night(time, window, scheduler)
        assert window.health()["target_date"] == "2026-09-07"
        assert [f["state"] for f in window.health()["faculties"]] == [DONE] * 4
        # A day on: the next window's date, with `last` still holding the 7th.
        await time.advance(24 * 3600)
        health = window.health()
    finally:
        await scheduler.stop()

    assert window.last["target_date"] == "2026-09-07"
    assert health["target_date"] == "2026-09-08"
    assert [f["state"] for f in health["faculties"]] == ["pending"] * 4
    assert all(f["outcome"] == {} for f in health["faculties"])
    # The finished night is still reported, under the key that is about it.
    assert health["last"]["target_date"] == "2026-09-07"

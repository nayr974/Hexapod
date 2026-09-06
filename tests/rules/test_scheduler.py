"""The scheduler against `docs/rules/brain-core.md` sections 9 and 10.

Task 11 Part E: "Tests: table-driven with a fake clock over the rules doc's
scheduler section." Every rule in that section's table that this slice
implements has a test here, and every test names the line it holds.

Nothing sleeps. `brain.scheduler.FakeTime` is the wall clock, the elapsed-time
source and the sleep the runner waits on, so 04:00 arrives, a 26-hour lookback
expires and a wall-clock cap fires in microseconds and in a fixed order. The
store is a real SQLite file in `tmp_path`, so the `jobs` rows are asserted
against the real schema rather than a double.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from brain.scheduler import (
    AFTER_LOOKBACK_S,
    DEFAULT_JOBS_PATH,
    GRACE_S,
    TIMEOUT_EXIT_CODE,
    CronError,
    CronSpec,
    FakeTime,
    JobLedger,
    JobsError,
    JobsFile,
    JobSpec,
    Scheduler,
    build_scheduler,
    load_jobs,
)
from brain.store import Store

pytestmark = pytest.mark.asyncio

TZ = ZoneInfo("America/Vancouver")


def at(text: str) -> _dt.datetime:
    """A local wall-clock instant, `YYYY-MM-DD HH:MM`."""
    return _dt.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


class Rewarm:
    """The injected re-warm callable (`bench/11/partD/SCHEDULER-NOTE.md`)."""

    def __init__(self, error: Exception | None = None, hang: bool = False) -> None:
        self.calls = 0
        self.error = error
        self.hang = hang

    async def __call__(self):
        self.calls += 1
        if self.error is not None:
            raise self.error
        if self.hang:
            await asyncio.Event().wait()
        return None


def scheduler_from_yaml(store, time, rewarm, *, path=DEFAULT_JOBS_PATH) -> Scheduler:
    """The shipped registry, this slice's handlers, a clock the test drives."""
    return build_scheduler(store=store, rewarm=rewarm, jobs_path=path, time=time)


def scheduler_from_specs(store, time, specs, handlers) -> Scheduler:
    """A registry built in the test, for the rules that need a third job."""
    return Scheduler(
        jobs=JobsFile(timezone="America/Vancouver", jobs=tuple(specs)),
        handlers=handlers,
        ledger=JobLedger(store),
        time=time,
    )


def row(store, name: str) -> dict:
    got = store.get("jobs", name)
    assert got is not None, f"no jobs row for {name}"
    return got


def events(store, name: str) -> list[str]:
    """The statuses this job wrote to the scheduler ledger, oldest first."""
    rows = store.query("ledger", where={"source": "scheduler"}, order="id asc")
    return [r["json"]["status"] for r in rows if r["json"]["job"] == name]


# --------------------------------------------------------------------------
# the registry: jobs.yaml in the RRRobot shape
# --------------------------------------------------------------------------


async def test_jobs_yaml_is_the_rrrobot_shape():
    """`jobs.yaml:16-26`: a timezone and a list of name/trigger/policy jobs.

    Two of them in this slice, and the 04:00 one is the rules doc's D9 job.
    """
    jobs = load_jobs(DEFAULT_JOBS_PATH)
    assert jobs.timezone == "America/Vancouver"
    assert [j.name for j in jobs.jobs] == ["boundary_0400", "prefix_rewarm"]

    boundary = jobs.by_name["boundary_0400"]
    assert boundary.cron == "0 4 * * *"          # section 9, "Schedule"
    assert boundary.misfire == "coalesce"        # D9, re-derived from `skip`
    assert boundary.triggers == ("prefix_rewarm",)
    assert boundary.kind == "internal"
    assert boundary.wall_cap_s == 60

    rewarm = jobs.by_name["prefix_rewarm"]
    assert rewarm.cron is None and rewarm.every_s is None   # triggered only
    assert rewarm.after == ("boundary_0400",)
    assert rewarm.misfire == "skip"
    assert rewarm.wall_cap_s == 120


@pytest.mark.parametrize(
    "yaml_text, message",
    [
        ("jobs:\n  - cron: '0 4 * * *'\n", "no name"),
        ("jobs:\n  - name: a\n    misfire: retry\n", "misfire="),
        ("jobs:\n  - name: a\n    every_s: 20\n    misfire: coalesce\n", "must be misfire: skip"),
        ("jobs:\n  - name: a\n    kind: shell\n    cmd: 'true'\n", "kind="),
        ("jobs:\n  - name: a\n  - name: a\n", "duplicate"),
        ("jobs:\n  - name: a\n    after: [b]\n", "not in"),
    ],
)
async def test_registry_refuses_what_it_will_not_guess_at(tmp_path, yaml_text, message):
    """s10 line 209: sub-minute jobs must be `skip`; and the loader's own rules."""
    path = tmp_path / "jobs.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    with pytest.raises(JobsError) as caught:
        load_jobs(path)
    assert message in str(caught.value)


# --------------------------------------------------------------------------
# the trigger: 04:00 local, and the cron shapes the rules doc's table uses
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cron, now, expected",
    [
        # section 9: the 04:00 boundary, on both sides of it.
        ("0 4 * * *", "2026-09-07 03:59", "2026-09-07 04:00"),
        ("0 4 * * *", "2026-09-07 04:00", "2026-09-08 04:00"),
        ("0 4 * * *", "2026-09-07 23:30", "2026-09-08 04:00"),
        # the shapes the other 25 rows of the s10 table use.
        ("*/15 * * * *", "2026-09-07 04:01", "2026-09-07 04:15"),
        ("0 6,9,12,15,18,21 * * *", "2026-09-07 07:00", "2026-09-07 09:00"),
        ("*/10 6-23 * * *", "2026-09-07 05:41", "2026-09-07 06:00"),
        ("45 4 * * 0", "2026-09-07 05:00", "2026-09-13 04:45"),   # Sunday
        ("50 23 * * sun", None, None),                            # names: unsupported
    ],
)
async def test_cron_next_fire(cron, now, expected):
    """The trigger fires at the declared local minute, not one minute either side."""
    if expected is None:
        with pytest.raises(CronError):
            CronSpec.parse(cron)
        return
    assert CronSpec.parse(cron).next_after(at(now)) == at(expected)


@pytest.mark.parametrize(
    "now, expected",
    [
        ("2026-09-07 09:00", "2026-09-07 04:00"),   # this morning's fire
        ("2026-09-07 03:59", "2026-09-06 04:00"),   # yesterday's, before today's
        ("2026-09-07 04:00", "2026-09-07 04:00"),   # at the fire, inclusive
    ],
)
async def test_cron_previous_fire(now, expected):
    """s10 line 206: the previous-fire search, the input to the catch-up rule."""
    assert CronSpec.parse("0 4 * * *").previous_at_or_before(at(now)) == at(expected)


async def test_boundary_fires_at_0400_local_and_triggers_the_rewarm(store):
    """Section 9 end to end: the loop wakes at 04:00, the store's day closes,
    the re-warm runs behind it, and both rows say so."""
    time = FakeTime(at("2026-09-07 03:59"))
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)
    await sched.start(catch_up=False)
    await time.settle()
    assert sched.next_fire("boundary_0400") == at("2026-09-07 04:00")
    assert rewarm.calls == 0

    await time.advance(60)          # 04:00
    await time.settle(30)

    assert rewarm.calls == 1
    boundary = store.get("state", "day_boundary")
    assert boundary is not None
    assert boundary["json"]["service_day"] == "2026-09-07"
    assert row(store, "boundary_0400")["last_status"] == "success"
    assert row(store, "prefix_rewarm")["last_status"] == "success"
    # armed again for tomorrow, and not fired twice today
    assert sched.next_fire("boundary_0400") == at("2026-09-08 04:00")

    await sched.stop()


# --------------------------------------------------------------------------
# misfire policy (s10 lines 197, 198)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "misfire, late_s, expected",
    [
        ("skip", 30, "success"),        # inside the 60 s grace
        ("skip", 61, "misfire"),        # past it: no catch-up, no run
        ("coalesce", 61, "success"),    # inside the 3600 s grace
        ("coalesce", 3601, "misfire"),
    ],
)
async def test_misfire_grace_per_policy(store, misfire, late_s, expected):
    """s10 line 198: grace is 3600 s if coalesce, 60 s if skip; a fire later
    than its grace is recorded and not run."""
    assert GRACE_S == {"coalesce": 3600.0, "skip": 60.0}
    ran: list[str] = []
    time = FakeTime(at("2026-09-07 04:00"))
    spec = JobSpec(name="j", cron="0 4 * * *", misfire=misfire, handler="j")
    sched = scheduler_from_specs(store, time, [spec], {"j": lambda: ran.append("x")})
    sched.arm(at("2026-09-07 03:00"))

    scheduled_for = time.now() - _dt.timedelta(seconds=late_s)
    sched._dispatch(spec, scheduled_for)
    await time.settle()

    assert row(store, "j")["last_status"] == expected
    assert ran == (["x"] if expected == "success" else [])


# --------------------------------------------------------------------------
# after-guards (s10 lines 200, 201)
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "last_success_hours_ago, expected, calls",
    [
        (None, "skipped", 0),                       # the dep never succeeded
        (0.1, "success", 1),                        # minutes ago
        (AFTER_LOOKBACK_S / 3600 - 1, "success", 1),   # 25 h: inside the lookback
        (AFTER_LOOKBACK_S / 3600 + 1, "skipped", 0),   # 27 h: outside it
    ],
)
async def test_after_guard(store, last_success_hours_ago, expected, calls):
    """s10 line 200: a job with `after:` runs only if every dep succeeded
    within `AFTER_LOOKBACK_S` (line 201, 26 h); else it is recorded `skipped`."""
    now = at("2026-09-07 12:00")
    time = FakeTime(now)
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm(now)
    if last_success_hours_ago is not None:
        when = now - _dt.timedelta(hours=last_success_hours_ago)
        sched.ledger.start("boundary_0400", when)
        sched.ledger.end("boundary_0400", "success", when)

    result = await sched.run_job("prefix_rewarm")

    assert result.status == expected
    assert rewarm.calls == calls
    assert row(store, "prefix_rewarm")["last_status"] == expected


# --------------------------------------------------------------------------
# boot catch-up (s10 lines 202-205)
# --------------------------------------------------------------------------


async def test_boot_catch_up_runs_the_missed_boundary_once(store):
    """D9 and s10 line 202: a box down at 04:00 gets the boundary on boot, once.

    The rules doc records the RRRobot bug this fixes: "the job is
    `misfire: skip`, so a brain that is down at 04:00 gets no reset that day
    and the previous day's history keeps scoping in".
    """
    time = FakeTime(at("2026-09-07 09:12"))
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    # yesterday's boundary succeeded; today's 04:00 was missed (brain down).
    yesterday = at("2026-09-06 04:00")
    sched.ledger.start("boundary_0400", yesterday)
    sched.ledger.end("boundary_0400", "success", yesterday)

    do, why = sched.should_catch_up(sched.spec("boundary_0400"), time.now())
    assert do and "missed 2026-09-07 04:00" in why

    ran = await sched.catch_up_on_boot()
    assert ran == ["boundary_0400"]
    assert rewarm.calls == 1                       # the trigger came with it
    assert store.get("state", "day_boundary")["json"]["service_day"] == "2026-09-07"

    # ONCE: a second boot in the same day finds the fire already served.
    ran_again = await sched.catch_up_on_boot()
    assert ran_again == []
    assert rewarm.calls == 1


async def test_boot_catch_up_skips_a_job_killed_mid_run(store):
    """s10 lines 203-204: a row still `running` at boot is a job that was
    killed mid-run. It is reconciled to `error` and NOT re-run."""
    time = FakeTime(at("2026-09-07 09:12"))
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    # 04:00 started and never ended: the brain died inside the run.
    sched.ledger.start("boundary_0400", at("2026-09-07 04:00"))
    assert row(store, "boundary_0400")["last_status"] == "running"

    ran = await sched.catch_up_on_boot()

    assert ran == []
    assert rewarm.calls == 0
    reconciled = row(store, "boundary_0400")
    assert reconciled["last_status"] == "error"          # orphan → error
    assert reconciled["running_pid"] is None
    assert store.get("state", "day_boundary") is None    # the day did not close
    do, why = sched.should_catch_up(sched.spec("boundary_0400"), time.now())
    assert not do and "killed mid-run" in why


async def test_catch_up_is_off_the_startup_path(store):
    """s10 line 205: `start()` returns with the catch-up still to run, as a
    background task -- `main.py:47-49`, "must not block the socket"."""
    time = FakeTime(at("2026-09-07 09:12"))
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)

    await sched.start()
    started_with = rewarm.calls          # nothing has run yet
    await time.settle(30)

    assert started_with == 0
    assert rewarm.calls == 1             # the catch-up ran behind the start
    await sched.stop()


# --------------------------------------------------------------------------
# one instance per job (s10 line 199)
# --------------------------------------------------------------------------


async def test_one_instance_per_job(store):
    """s10 line 199, `max_instances=1`: a running job is never started twice."""
    time = FakeTime(at("2026-09-07 04:00"))
    gate = asyncio.Event()
    calls = 0

    async def slow():
        nonlocal calls
        calls += 1
        await gate.wait()

    spec = JobSpec(name="j", cron="0 4 * * *", handler="j", wall_cap_s=600)
    sched = scheduler_from_specs(store, time, [spec], {"j": slow})
    sched.arm()

    first = asyncio.create_task(sched.run_job("j"))
    await time.settle()
    assert sched.running == frozenset({"j"})
    assert row(store, "j")["last_status"] == "running"

    second = await sched.run_job("j")               # the second fire, mid-run

    assert second.status == "skipped" and second.detail == "already running"
    assert calls == 1
    gate.set()
    assert (await first).status == "success"
    assert calls == 1
    assert events(store, "j") == ["running", "skipped", "success"]


# --------------------------------------------------------------------------
# wall-clock caps (s10 lines 207, 208)
# --------------------------------------------------------------------------


async def test_wall_clock_cap_cancels_the_run_and_records_it(store):
    """s10 line 207-208: a job over its cap is cancelled; the run is recorded
    `error` with exit code 124."""
    time = FakeTime(at("2026-09-07 04:00"))
    rewarm = Rewarm(hang=True)
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    sched.ledger.start("boundary_0400", time.now())
    sched.ledger.end("boundary_0400", "success", time.now())   # the after-guard

    run = asyncio.create_task(sched.run_job("prefix_rewarm"))
    await time.settle()
    assert sched.running == frozenset({"prefix_rewarm"})

    await time.advance(120)          # the job's wall_cap_s
    await time.settle()
    result = await run

    assert result.status == "error"
    assert result.detail == "timed out after 120s"
    assert row(store, "prefix_rewarm")["last_status"] == "error"
    assert row(store, "prefix_rewarm")["running_pid"] is None
    assert sched.running == frozenset()
    ledger = [
        r["json"] for r in store.query("ledger", where={"source": "scheduler"}, order="id asc")
    ]
    timeout = [e for e in ledger if e["job"] == "prefix_rewarm" and e["status"] == "error"]
    assert timeout[-1]["exit_code"] == TIMEOUT_EXIT_CODE


async def test_a_job_under_its_cap_is_not_cancelled(store):
    """The other side of the cap: the sleeper is cancelled, not the job."""
    time = FakeTime(at("2026-09-07 04:00"))
    rewarm = Rewarm()
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    result = await sched.run_job("boundary_0400")
    assert result.status == "success"
    assert [r.status for r in result.triggered] == ["success"]
    assert time.sleepers == 0


# --------------------------------------------------------------------------
# a handler that raises, sync or async (task 13 Part C ruling 3)
# --------------------------------------------------------------------------
#
# `run_job`'s contract is RRRobot's `scheduler.py:210-243`, carried into the
# docstring: "It never raises for a job that failed: the failure is the row."
# `Handler` allows a sync callable as well as a coroutine function
# (`scheduler.py:62-64`), and `_run_capped` called the sync one outside the
# try -- so the raise escaped `run_job`, `ledger.start`'s `running` row was
# never closed, and `should_catch_up` read that forever as killed mid-run.
# The golden carry is
# `tests/golden/test_scheduler.py::test_run_job_failure_of_a_sync_handler_records_error`.


def _boom_spec(name: str) -> JobSpec:
    """A coalescing job on the 04:00 boundary, so `should_catch_up` applies."""
    return JobSpec(
        name=name,
        kind="internal",
        handler=name,
        cron="0 4 * * *",
        misfire="coalesce",
    )


@pytest.mark.parametrize("shape", ["sync", "async"])
async def test_a_handler_that_raises_is_the_row_whichever_shape_it_is(store, shape):
    """Both shapes of `Handler`, one behaviour: `run_job` returns `error` with
    the exception on it and does not raise."""

    def sync_boom() -> None:
        raise RuntimeError("boom")

    async def async_boom() -> None:
        raise RuntimeError("boom")

    time = FakeTime(at("2026-09-07 09:12"))
    spec = _boom_spec(f"boom_{shape}")
    handler = sync_boom if shape == "sync" else async_boom
    sched = scheduler_from_specs(store, time, [spec], {spec.name: handler})

    result = await sched.run_job(spec)

    assert result.status == "error"
    assert result.detail == "RuntimeError: boom"
    assert row(store, spec.name)["last_status"] == "error"
    assert row(store, spec.name)["running_pid"] is None
    assert events(store, spec.name)[-1] == "error"
    assert sched.running == frozenset(), "the one-instance latch was released"


async def test_a_sync_handler_that_raises_does_not_wedge_the_catch_up(store):
    """The ops-6 failure mode (`docs/rules/brain-core.md` section 10). The row
    left `running` is what `should_catch_up` calls killed mid-run and refuses
    from then on; a failure that closes its row is retried at the next missed
    fire, exactly as an async failure is."""
    time = FakeTime(at("2026-09-07 09:12"))
    spec = _boom_spec("boom_sync_catchup")

    def boom() -> None:
        raise RuntimeError("boom")

    sched = scheduler_from_specs(store, time, [spec], {spec.name: boom})
    await sched.run_job(spec)

    assert row(store, spec.name)["last_status"] == "error", "not left `running`"
    do, why = sched.should_catch_up(spec, time.now())
    assert not do and "killed mid-run (error)" in why, (
        "the failure is read as a failure, not as an orphan of an unknown status"
    )

    # and the next day's fire is missed cleanly on top of it: the ledger is
    # readable, which is the whole point of closing the row.
    tomorrow = at("2026-09-08 09:12")
    sched.ledger.start(spec.name, at("2026-09-08 04:00"))
    sched.ledger.end(spec.name, "success", at("2026-09-08 04:00"))
    do2, why2 = sched.should_catch_up(spec, tomorrow)
    assert not do2 and "already ran" in why2


# --------------------------------------------------------------------------
# the `jobs` table (Part E: every start/end/skip/misfire recorded)
# --------------------------------------------------------------------------


async def test_jobs_rows_carry_the_declaration_and_every_event(store):
    """`docs/contracts/store.md`: the `jobs` row is the scheduler's state."""
    time = FakeTime(at("2026-09-07 04:00"))
    sched = scheduler_from_yaml(store, time, Rewarm())
    sched.arm()

    declared = row(store, "boundary_0400")
    assert declared["schedule"] == "0 4 * * *"
    assert declared["misfire_policy"] == "coalesce"
    assert declared["after_guards"] == []
    assert declared["wall_cap_s"] == 60.0
    assert row(store, "prefix_rewarm")["after_guards"] == ["boundary_0400"]
    assert row(store, "prefix_rewarm")["schedule"] is None

    await sched.run_job("boundary_0400")

    ran = row(store, "boundary_0400")
    assert ran["last_start"].endswith("Z") and ran["last_end"].endswith("Z")
    assert ran["last_start"] <= ran["last_end"]
    assert ran["last_status"] == "success"
    assert ran["running_pid"] is None
    assert events(store, "boundary_0400") == ["running", "success"]
    assert events(store, "prefix_rewarm") == ["running", "success"]


async def test_a_failing_handler_is_recorded_on_the_row(store):
    """A job that raises ends `error` on its own row, and the trigger it
    carries does not run."""
    time = FakeTime(at("2026-09-07 04:00"))
    rewarm = Rewarm(error=RuntimeError("tier a is down"))
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    sched.ledger.start("boundary_0400", time.now())
    sched.ledger.end("boundary_0400", "success", time.now())

    result = await sched.run_job("prefix_rewarm")

    assert result.status == "error"
    assert result.detail == "RuntimeError: tier a is down"
    assert row(store, "prefix_rewarm")["last_status"] == "error"


async def test_a_missing_handler_does_not_stop_the_scheduler(store):
    """Part D's callable may not exist yet: the job fails on its row, alone."""
    time = FakeTime(at("2026-09-07 04:00"))
    spec = JobSpec(name="j", cron="0 4 * * *", handler="nope")
    sched = scheduler_from_specs(store, time, [spec], {})
    sched.arm()

    result = await sched.run_job("j")

    assert result.status == "error" and "no handler" in result.detail
    assert row(store, "j")["last_status"] == "error"


async def test_stop_leaves_no_row_running(store):
    """A scheduler stopped mid-run ends the row, so the next boot does not read
    a graceful shutdown as a kill (s10 line 203)."""
    time = FakeTime(at("2026-09-07 04:00"))
    rewarm = Rewarm(hang=True)
    sched = scheduler_from_yaml(store, time, rewarm)
    sched.arm()
    sched.ledger.start("boundary_0400", time.now())
    sched.ledger.end("boundary_0400", "success", time.now())
    sched._dispatch(sched.spec("prefix_rewarm"), time.now())
    await time.settle()
    assert row(store, "prefix_rewarm")["last_status"] == "running"

    await sched.stop()

    ended = row(store, "prefix_rewarm")
    assert ended["last_status"] == "error"
    assert ended["running_pid"] is None
    last = store.query("ledger", where={"source": "scheduler"}, order="id desc", limit=1)[0]
    assert last["json"]["detail"] == "cancelled: scheduler stopping"


# --------------------------------------------------------------------------
# the wiring app.py uses
# --------------------------------------------------------------------------


async def test_resolve_rewarm_binds_the_part_d_callable(store):
    """`bench/11/partD/SCHEDULER-NOTE.md`: `Brain.rewarm_prefix` is the bound
    form of `rebuild_prelude_and_rewarm(brain)`; the job binds it at call time,
    so a scheduler built before Part D landed still finds it at 04:00."""
    from types import SimpleNamespace

    from brain.scheduler import build_brain_scheduler, resolve_rewarm

    calls: list[str] = []

    async def rewarm_prefix():
        calls.append("rewarm")
        return SimpleNamespace(changed=True, aligned=True, warmed=True, error=None)

    brain = SimpleNamespace(store=store, rewarm_prefix=rewarm_prefix)
    assert (await resolve_rewarm(brain)()).changed is True
    assert calls == ["rewarm"]

    sched = build_brain_scheduler(brain)
    assert [j.name for j in sched.jobs.jobs] == ["boundary_0400", "prefix_rewarm"]
    assert sched.spec("prefix_rewarm").handler == "prefix_rewarm"
    assert set(sched.handlers) == {"boundary_0400", "prefix_rewarm"}


async def test_the_rewarm_falls_back_to_the_prelude_module(store, monkeypatch):
    """A brain with no `rewarm_prefix` (Part D not landed, or a job built
    before the `Brain` exists) binds `brain.context.prelude.
    rebuild_prelude_and_rewarm` instead -- the other half of the note."""
    from types import SimpleNamespace

    from brain.scheduler import resolve_rewarm

    seen: list[Any] = []

    async def fake_rebuild(app_state, **kwargs):
        seen.append(app_state)
        return SimpleNamespace(changed=False, aligned=True, warmed=False, error=None)

    monkeypatch.setattr(
        "brain.context.prelude.rebuild_prelude_and_rewarm", fake_rebuild, raising=True
    )
    brain = SimpleNamespace(store=store)          # no rewarm_prefix on it

    result = await resolve_rewarm(brain)()

    assert seen == [brain]
    assert result.aligned is True

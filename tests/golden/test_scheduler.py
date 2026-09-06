"""Golden: the scheduler.

Ported from RRRobot `brain/tests/golden/test_scheduler.py` at commit
`fae7481`.

Disposition of the source file: 15 tests -- 10 carried, 1 carried-failing,
3 re-derived, 1 dropped. Full mapping in `bench/13/golden/dispositions.tsv`.

Two things moved, and both are named in the plan rather than invented here.

*The registry.* `REWRITE-PLAN.md` 6.4 puts the engine scripts in the mind
package, which does not exist yet, and `brain/scheduler/jobs.yaml`'s own
header says so: "that file's 26 entries are the engine scripts of a system
this slice does not have. Two jobs live here." So the four tests that assert
on RRRobot's 26-job registry (`test_load_jobs_real_registry`,
`test_all_cron_exprs_are_valid`, `test_scheduler_builds_all_triggers`,
`test_jobs_view_shape`) have no registry to assert against and are dropped or
re-derived onto the two jobs that do exist.

*The ledger.* RRRobot's `JobLedger` is its own SQLite file with a run table;
`docs/contracts/store.md` makes it one keyed `jobs` row plus `ledger` history,
so `record_start`/`record_end`/`snapshot` become `start`/`end`/`row`. The
rules -- the after-guard, the 26 h lookback, the catch-up policy, the
killed-mid-run guard -- are the assertions and they are unchanged.

*The shell path.* `JobSpec.kind` may only be `internal`
(`brain/scheduler/jobs.py:126-131`): "This slice runs internal handlers only
(task 11 Part E); the shell path arrives with the first engine job." The two
`cmd=` tests are re-derived onto handlers.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import pytest
from brain.scheduler import (
    AFTER_LOOKBACK_S,
    ERROR,
    RUNNING,
    SKIPPED,
    SUCCESS,
    CronSpec,
    FakeTime,
    JobLedger,
    JobsFile,
    JobSpec,
    Scheduler,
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
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


def make_sched(store, specs, handlers=None, *, now="2026-06-08 10:00") -> Scheduler:
    """RRRobot's `_sched(tmp_path, handlers)`, on the contract's store."""
    return Scheduler(
        jobs=JobsFile(timezone="America/Vancouver", jobs=tuple(specs)),
        handlers=handlers or {},
        ledger=JobLedger(store),
        time=FakeTime(at(now)),
    )


# ==========================================================================
# the registry
# ==========================================================================


async def test_load_jobs_declares_what_it_schedules():
    """RE-DERIVED from `test_scheduler.py::test_load_jobs_real_registry`.

    Decision: `REWRITE-PLAN.md` 6.4 moves the engine jobs into the mind
    package (Phase 3), and `brain/scheduler/jobs.yaml`'s header records the
    consequence -- "that file's 26 entries are the engine scripts of a system
    this slice does not have. Two jobs live here, and every other one arrives
    with the subsystem that needs it." So the name list is re-derived to the
    two that exist; the SHAPE the original asserted -- a timezone, a per-job
    misfire policy, an `after` list, an internal handler -- is carried.
    """
    jobs = load_jobs()
    names = {j.name for j in jobs.jobs}
    assert jobs.timezone == "America/Vancouver"
    assert names == {"boundary_0400", "prefix_rewarm"}

    boundary = jobs.by_name["boundary_0400"]
    assert boundary.kind == "internal" and boundary.handler == "boundary_0400"
    assert boundary.cron == "0 4 * * *"
    rewarm = jobs.by_name["prefix_rewarm"]
    assert rewarm.after == ("boundary_0400",)

    # And RRRobot's decommissioned entries are not here either.
    assert "rituals" not in names and "patch-dreaming" not in names
    assert "inner-voice" not in names


async def test_all_cron_exprs_are_valid():
    """CARRIED from `test_scheduler.py::test_all_cron_exprs_are_valid`.

    RE-TARGETED parser: APScheduler's `CronTrigger.from_crontab` became
    `brain.scheduler.CronSpec.parse` (`brain/scheduler/__init__.py`: "the
    runner keeps its rules and drops APScheduler"). It raises the same way.
    """
    jobs = load_jobs()
    for spec in jobs.jobs:
        if spec.cron:
            CronSpec.parse(spec.cron)  # raises if malformed


# ==========================================================================
# the ledger
# ==========================================================================


async def test_ledger_roundtrip_and_orphans(store):
    """CARRIED from `test_scheduler.py::test_ledger_roundtrip_and_orphans`.

    A started run has a start and no success; an ended one has both; and an
    orphan (killed mid-run) becomes `error` on boot
    (`docs/rules/brain-core.md` section 10, "Orphan runs at boot", verbatim).
    """
    led = JobLedger(store)
    t0 = at("2026-06-08 03:15")
    led.start("becoming", t0)
    assert led.row("becoming").last_start == t0
    assert led.last_success_at("becoming") is None  # not ended yet

    led.end("becoming", SUCCESS, t0 + _dt.timedelta(seconds=30))
    assert led.last_success_at("becoming") is not None

    led.start("opinions", t0)
    assert led.mark_orphans(["opinions", "becoming"], t0) == ["opinions"]
    assert led.row("opinions").last_status == ERROR
    assert led.row("becoming").last_status == SUCCESS  # untouched
    assert led.mark_orphans(["opinions", "becoming"], t0) == []  # idempotent


# ==========================================================================
# the after-guard
# ==========================================================================


async def test_after_satisfied_requires_recent_dep_success(store):
    """CARRIED from `test_scheduler.py::test_after_satisfied_requires_recent_dep_success`.

    `docs/rules/brain-core.md` section 10, "After-guards" and
    `AFTER_LOOKBACK_S` 26 h, both verbatim.
    """
    spec = JobSpec(name="becoming", after=("opinions", "daily-digest"))
    sched = make_sched(store, [spec])
    now = at("2026-06-08 03:15")

    assert sched.after_satisfied(spec, now)[0] is False  # no deps run
    sched.ledger.end("opinions", SUCCESS, now - _dt.timedelta(hours=1))
    assert sched.after_satisfied(spec, now)[0] is False  # daily-digest still missing
    sched.ledger.end("daily-digest", SUCCESS, now - _dt.timedelta(hours=1))
    assert sched.after_satisfied(spec, now)[0] is True

    # a stale dep success (> 26 h ago) does not satisfy
    far = now + _dt.timedelta(seconds=AFTER_LOOKBACK_S + 60)
    assert sched.after_satisfied(spec, far)[0] is False


# ==========================================================================
# boot catch-up
# ==========================================================================


async def test_should_catch_up_coalesce_missed(store):
    """CARRIED from `test_scheduler.py::test_should_catch_up_coalesce_missed`."""
    spec = JobSpec(name="becoming", cron="15 3 * * *", misfire="coalesce")
    sched = make_sched(store, [spec])
    assert sched.should_catch_up(spec, at("2026-06-08 10:00"))[0] is True


async def test_should_catch_up_skip_job_never_catches_up(store):
    """CARRIED from `test_scheduler.py::test_should_catch_up_skip_job_never_catches_up`.

    `docs/rules/brain-core.md` section 10, "Boot catch-up": coalesce cron jobs
    only. Verbatim.
    """
    spec = JobSpec(name="mood-tick", cron="*/15 * * * *", misfire="skip")
    sched = make_sched(store, [spec])
    assert sched.should_catch_up(spec, at("2026-06-08 10:00")) == (False, "misfire: skip")


async def test_should_catch_up_already_ran(store):
    """CARRIED from `test_scheduler.py::test_should_catch_up_already_ran`."""
    spec = JobSpec(name="becoming", cron="15 3 * * *", misfire="coalesce")
    sched = make_sched(store, [spec])
    now = at("2026-06-08 10:00")
    sched.ledger.start("becoming", at("2026-06-08 03:15"))
    sched.ledger.end("becoming", SUCCESS, at("2026-06-08 03:16"))  # success AFTER the fire
    assert sched.should_catch_up(spec, now)[0] is False


async def test_should_catch_up_killed_mid_run_is_skipped(store):
    """CARRIED from `test_scheduler.py::test_should_catch_up_killed_mid_run_is_skipped`.

    ops-6 (`scheduler.py:13-14`, verbatim): "fan-out is non-atomic ... DO NOT
    wholesale re-run it on boot" -- a run STARTED after the last success was
    killed mid-run.
    """
    spec = JobSpec(name="becoming", cron="15 3 * * *", misfire="coalesce")
    sched = make_sched(store, [spec])
    sched.ledger.start("becoming", at("2026-06-08 03:15"))  # started, never ended
    assert sched.ledger.row("becoming").last_status == RUNNING
    ok, why = sched.should_catch_up(spec, at("2026-06-08 10:00"))
    assert ok is False and "killed mid-run" in why


async def test_previous_fire_daily(store):
    """CARRIED from `test_scheduler.py::test_previous_fire_daily`."""
    spec = JobSpec(name="becoming", cron="15 3 * * *", misfire="coalesce")
    sched = make_sched(store, [spec])

    pf = sched.previous_fire(spec, at("2026-06-08 10:00"))
    assert pf is not None and pf.hour == 3 and pf.minute == 15 and pf.day == 8
    # before today's fire -> yesterday's
    assert sched.previous_fire(spec, at("2026-06-08 02:00")).day == 7


# ==========================================================================
# run_job
# ==========================================================================


async def test_run_job_success(store):
    """RE-DERIVED from `test_scheduler.py::test_run_job_shell_success`.

    Decision: `brain/scheduler/jobs.py:126-131` refuses any `kind` but
    `internal` -- "This slice runs internal handlers only (task 11 Part E);
    the shell path arrives with the first engine job." The assertion (state
    `success`, and the ledger's `last_success_at` set) is the original's.
    """
    calls: list[str] = []

    async def ran() -> None:
        calls.append("ran")

    spec = JobSpec(name="echo", kind="internal", handler="echo", misfire="skip")
    sched = make_sched(store, [spec], {"echo": ran})
    result = await sched.run_job(spec)

    assert result.status == SUCCESS and calls == ["ran"]
    assert sched.ledger.last_success_at("echo") is not None


async def test_run_job_failure_records_error(store):
    """RE-DERIVED from `test_scheduler.py::test_run_job_shell_failure_records_error`.

    Same decision as above; a failing handler stands in for `false`. The rule
    -- "It never raises for a job that failed: the failure is the row" -- is
    RRRobot's.
    """

    async def boom() -> None:
        raise RuntimeError("boom")

    spec = JobSpec(name="boom", kind="internal", handler="boom", misfire="skip")
    sched = make_sched(store, [spec], {"boom": boom})
    result = await sched.run_job(spec)

    assert result.status == ERROR
    assert sched.ledger.row("boom").last_status == ERROR


@pytest.mark.xfail(
    strict=True,
    reason=(
        "CARRIED-FAILING (found by the port). `Scheduler.run_job`'s own docstring, "
        "`brain/scheduler/scheduler.py:239-240`, carries RRRobot `scheduler.py:210-243` "
        "verbatim: 'It never raises for a job that failed: the failure is the row.' "
        "`_run_capped` (`brain/scheduler/scheduler.py:310`) calls `result = handler()` "
        "OUTSIDE any try, so a SYNCHRONOUS handler that raises propagates out of `run_job`. "
        "`Handler` is declared to allow exactly that -- `brain/scheduler/scheduler.py:62-64`, "
        "'may be sync or async' -- and `ledger.start` has already written "
        "`last_status='running'`, which `should_catch_up` then reads as killed-mid-run and "
        "refuses the job's catch-up forever (the ops-6 failure mode of "
        "`docs/rules/brain-core.md` section 10). An async handler is unaffected."
    ),
)
async def test_run_job_failure_of_a_sync_handler_records_error(store):
    """CARRIED from `test_scheduler.py::test_run_job_shell_failure_records_error`,
    with the handler synchronous -- the second shape `Handler` allows."""

    def boom() -> None:
        raise RuntimeError("boom")

    spec = JobSpec(name="boom-sync", kind="internal", handler="boom", misfire="skip")
    sched = make_sched(store, [spec], {"boom": boom})
    result = await sched.run_job(spec)

    assert result.status == ERROR
    assert sched.ledger.row("boom-sync").last_status == ERROR


async def test_run_job_after_guard_skips(store):
    """CARRIED from `test_scheduler.py::test_run_job_after_guard_skips`.

    `docs/rules/brain-core.md` section 10, "After-guards": "else recorded
    `skipped`". Verbatim.
    """
    calls: list[str] = []
    spec = JobSpec(
        name="becoming",
        kind="internal",
        handler="becoming",
        after=("opinions",),
        misfire="coalesce",
    )
    sched = make_sched(store, [spec], {"becoming": lambda: calls.append("ran")})
    result = await sched.run_job(spec)

    assert result.status == SKIPPED  # opinions never succeeded
    assert calls == []
    assert sched.ledger.row("becoming").last_status == SKIPPED


async def test_run_job_internal_handler(store):
    """CARRIED from `test_scheduler.py::test_run_job_internal_handler`."""
    calls: list[str] = []

    async def reset() -> None:
        calls.append("reset")

    spec = JobSpec(
        name="session-reset", kind="internal", handler="session_reset", misfire="skip"
    )
    sched = make_sched(store, [spec], {"session_reset": reset})
    result = await sched.run_job(spec)
    assert result.status == SUCCESS and calls == ["reset"]


async def test_jobs_view_shape(store):
    """RE-DERIVED from `test_scheduler.py::test_jobs_view_shape`.

    Decision: the console's Jobs payload is `GET /api/jobs` in
    `docs/contracts/console-api.md`, not `Scheduler.jobs_view()`, and the
    per-job facts live on the store's `jobs` row rather than in the
    scheduler's memory (`docs/contracts/store.md`). `Scheduler.health()` is
    the surviving assembler and this asserts the same four things the original
    did: every declared spec present, its schedule, its last state folded in,
    and a future `next_fire` for a cron job.
    """
    specs = [
        JobSpec(name="becoming", cron="15 3 * * *", kind="internal", handler="b",
                misfire="coalesce"),
        JobSpec(name="reflect", cron="50 23 * * 0", kind="internal", handler="r",
                misfire="coalesce"),
        JobSpec(name="never", cron="0 4 * * *", kind="internal", handler="n", misfire="skip"),
    ]
    sched = make_sched(store, specs, {"b": lambda: None, "r": lambda: None, "n": lambda: None})
    now = at("2026-06-08 10:00")
    for spec in specs:
        sched.ledger.register(spec)
    sched.arm(now)
    sched.ledger.end("becoming", SUCCESS, now, detail="ok\n", exit_code=0)
    sched.ledger.end("reflect", ERROR, now, detail="boom", exit_code=1)

    view = sched.health()
    assert view["timezone"] == "America/Vancouver"
    by = {j["name"]: j for j in view["jobs"]}
    assert set(by) == {"becoming", "reflect", "never"}
    assert by["becoming"]["last_status"] == SUCCESS
    assert by["reflect"]["last_status"] == ERROR
    assert by["never"]["last_status"] is None
    assert by["becoming"]["next_fire"] is not None  # cron job -> a future fire exists
    assert _dt.datetime.fromisoformat(by["becoming"]["next_fire"]) > now
    assert by["becoming"]["misfire"] == "coalesce"

    # the run feed the original read off `jobs_view()["recent"]` is the
    # `ledger` table now (`docs/contracts/store.md`, `source='scheduler'`).
    history = [r["json"] for r in sched.ledger.history_rows(limit=10)]
    assert [r["job"] for r in history][:2] == ["reflect", "becoming"]
    assert history[0]["detail"] == "boom" and history[0]["exit_code"] == 1
    assert history[1]["exit_code"] == 0

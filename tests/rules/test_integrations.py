"""The integration shape: probe, backoff, family, status row, Self line.

Task 12 Part D. `REWRITE-PLAN.md:494-498` is the specification and
`docs/rules/archive/tools-rrrobot-2026-09-06.md` T9 is the failure it exists to prevent:

> RRRobot has no withdraw path: `ToolRegistry` only adds, and unreachability
> shows up per call as `{"ok": false, "error": "unavailable: …"}` after the
> model has already spent an iteration on it. Commit `0171643` (2026-06-21) is
> the recorded cost of that: a clean-failing `briefing` tool cost "~a dozen
> tool calls" of improvisation.

Nothing here sleeps and nothing here opens a socket. The clock is the
scheduler's `FakeTime`, Home Assistant and the briefing sources are
`httpx.MockTransport` stubs answering the shapes their APIs document, and Roon
is a stand-in for `asyncio.open_connection`. The store is a real SQLite file in
`tmp_path`, so the `state` rows are asserted against the real schema.
"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from brain.context.blocks import INTEGRATION_LINES, SELF_LINES, render_self
from brain.context.views import RenderedViews
from brain.integrations import (
    FIRST_PROBE_S,
    HEALTHY_INTERVAL_S,
    MAX_INTERVAL_S,
    MIN_INTERVAL_S,
    STATE_PREFIX,
    WRITER,
    Backoff,
    Integration,
    IntegrationRunner,
    IntegrationSupervisor,
    ProbeOutcome,
    build_integrations,
    job_name,
    load_integration_env,
    sanitize_error,
)
from brain.integrations import briefing as briefing_module
from brain.integrations import home_assistant as ha
from brain.integrations import roon as roon_module
from brain.integrations.secrets import IntegrationEnv
from brain.scheduler import FakeTime, build_scheduler
from brain.store import Store
from brain.tools import Tool, ToolRegistry

pytestmark = pytest.mark.asyncio

TZ = ZoneInfo("America/Vancouver")


def at(text: str) -> _dt.datetime:
    return _dt.datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def env(**values: str) -> IntegrationEnv:
    """An `integrations.env` that never touched a disk."""
    return IntegrationEnv(dict(values), path="(test)", exists=bool(values), mode=0o600)


async def noop() -> None:
    return None


def a_tool(name: str = "stub_tool", family: str = "stub") -> Tool:
    async def run(args, ctx):
        return {"ok": True}

    return Tool(
        name=name,
        description="A tool that exists only while its integration is up.",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        executor=run,
        family=family,
        read_only=True,
    )


class Flapping:
    """A probe whose answer the test sets. The brief's flapping stub."""

    def __init__(self, ok: bool = True) -> None:
        self.ok = ok
        self.calls = 0
        self.detail = "stub"

    async def __call__(self) -> ProbeOutcome:
        self.calls += 1
        if self.ok:
            return ProbeOutcome.reachable(self.detail)
        return ProbeOutcome.down("the stub is down", detail=self.detail)


def runner_for(probe, *, store=None, registry=None, clock=None,
               families=None, line="Stub is unavailable.") -> IntegrationRunner:
    integration = Integration(
        name="stub",
        probe=probe,
        families={"stub": (lambda: [a_tool()])} if families is None else families,
        unavailable_line=line,
    )
    return IntegrationRunner(
        integration,
        registry=registry if registry is not None else ToolRegistry(),
        store=store,
        clock=clock,
    )


# ==========================================================================
# 1. the backoff state machine (the brief: 10 -> 20 -> 40 ... 600, reset)
# ==========================================================================


async def test_backoff_doubles_from_ten_to_six_hundred_and_stays():
    """"exponential backoff between 10 s and 10 min". The floor is the delay
    after the FIRST failure, so the doubling starts behind it."""
    backoff = Backoff()
    assert (backoff.minimum, backoff.maximum) == (MIN_INTERVAL_S, MAX_INTERVAL_S)
    walked = [backoff.failure() for _ in range(9)]
    assert walked == [10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 600.0, 600.0, 600.0]
    assert backoff.consecutive_failures == 9


async def test_a_success_resets_the_LADDER_and_waits_the_HEALTHY_interval():
    """CARRIED, not relaxed (task 172's window): this asserted
    `success() == 10.0` and that was the defect, not the contract.

    "Reset to 10 s on success" is about the retry LADDER -- so the next
    failure recovers fast -- and was implemented as re-arming the next PROBE
    at 10 s, which made a working integration a 10-second poll: about 8,400
    GETs a day to cbc.ca for the briefing, while a broken integration waited
    600 s (gx10-1, read live 2026-10-14). The two numbers are now two numbers.
    """
    backoff = Backoff()
    for _ in range(5):
        backoff.failure()
    assert backoff.delay == 320.0
    #: THE PROBE waits the healthy interval ...
    assert backoff.success() == HEALTHY_INTERVAL_S == 600.0
    assert backoff.consecutive_failures == 0
    #: ... and THE LADDER is back at its floor, which is the half of "reset on
    #: success" that was always right.
    assert backoff.delay == 10.0
    assert backoff.failure() == 10.0          # and the ladder starts again
    assert backoff.failure() == 20.0


async def test_the_healthy_interval_is_a_knob_and_is_validated():
    """A caller may ask for a faster healthy poll than the ceiling; it is
    still validated, because a zero would re-arm the probe immediately and a
    negative would be whatever the scheduler does with one."""
    assert Backoff(minimum=1.0, maximum=4.0).success() == 4.0
    assert Backoff(minimum=1.0, maximum=4.0, healthy=2.0).success() == 2.0
    with pytest.raises(ValueError):
        Backoff(minimum=1.0, maximum=4.0, healthy=0.0)


async def test_backoff_bounds_are_knobs():
    backoff = Backoff(minimum=1.0, maximum=4.0)
    assert [backoff.failure() for _ in range(4)] == [1.0, 2.0, 4.0, 4.0]


async def test_a_flapping_probe_walks_the_ladder_and_comes_back(store):
    """The brief's own test: a flapping stub, a fake clock, the whole ladder."""
    probe = Flapping(ok=False)
    runner = runner_for(probe, store=store)
    delays = []
    for _ in range(4):
        await runner.probe_once()
        delays.append(runner.next_probe_s)
    assert delays == [10.0, 20.0, 40.0, 80.0]
    probe.ok = True
    await runner.probe_once()
    #: CARRIED with the same change: a probe that WORKED comes back in 600 s,
    #: not 10. This is the line that would have caught the inverted ladder,
    #: and it asserted it instead.
    assert runner.next_probe_s == HEALTHY_INTERVAL_S == 600.0
    probe.ok = False
    await runner.probe_once()
    assert runner.next_probe_s == 10.0        # the ladder from its floor again
    await runner.probe_once()
    assert runner.next_probe_s == 20.0


# ==========================================================================
# 2. registration and withdrawal
# ==========================================================================


async def test_the_family_is_registered_on_the_first_success(store):
    registry = ToolRegistry()
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store, registry=registry)

    assert registry.families() == ()
    await runner.probe_once()
    assert registry.families() == ("stub",)
    assert "stub_tool" in registry
    assert runner.status.reachable is True


async def test_the_family_is_withdrawn_on_the_first_failure(store):
    """`REWRITE-PLAN.md:494-496`, "registered only while reachable", and
    `docs/rules/archive/tools-rrrobot-2026-09-06.md` T9: the withdraw is safe mid-turn, so it
    happens on the failure and not at the end of some turn."""
    registry = ToolRegistry()
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store, registry=registry)
    await runner.probe_once()
    assert "stub_tool" in registry

    probe.ok = False
    await runner.probe_once()

    assert registry.families() == ()
    assert "stub_tool" not in registry
    assert registry.specs() is None          # and the turn carries no `tools`
    # The model can still ask for it; the answer is a result, not an exception.
    result = await registry.execute("stub_tool", "{}")
    assert result.error == "unknown tool: stub_tool"

    probe.ok = True
    await runner.probe_once()
    assert "stub_tool" in registry            # and it comes back


async def test_a_family_is_not_re_registered_on_every_success(store):
    """Register on the transition, not the probe: `register_family` replaces a
    family wholesale, and doing that six times a minute for no reason would
    swap the tools the model is mid-call on."""
    registered: list[str] = []

    class Counting(ToolRegistry):
        def register_family(self, family, tools):
            registered.append(family)
            super().register_family(family, tools)

    runner = runner_for(Flapping(ok=True), store=store, registry=Counting())
    for _ in range(4):
        await runner.probe_once()
    assert registered == ["stub"]


async def test_a_probe_that_raises_is_a_failure_not_an_exception(store):
    async def explode() -> ProbeOutcome:
        raise RuntimeError("the house burned down")

    runner = runner_for(explode, store=store)
    status = await runner.probe_once()
    assert status.reachable is False
    assert status.last_error == "RuntimeError: the house burned down"


async def test_a_cancelled_probe_is_re_raised_and_still_backs_off(store):
    """The scheduler's wall cap cancels the handler. That is not a tool result
    and not a swallowed error: the backoff advances so the retry is not
    immediate, and the `CancelledError` goes on up."""

    async def hang() -> ProbeOutcome:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    runner = runner_for(hang, store=store)
    task = asyncio.create_task(runner.probe_once())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert runner.next_probe_s == 10.0
    assert runner.backoff.delay == 20.0


# ==========================================================================
# 3. the `state.integration.<name>` row
# ==========================================================================


async def test_the_state_row_has_exactly_the_contract_shape(store):
    clock = lambda: _dt.datetime(2026, 9, 6, 15, 4, 5, tzinfo=_dt.UTC)  # noqa: E731
    runner = runner_for(Flapping(ok=True), store=store, clock=clock)
    await runner.probe_once()

    row = store.get("state", "integration.stub")
    assert row is not None
    assert row["writer"] == WRITER
    assert set(row["json"]) == {
        "name", "reachable", "since", "last_error", "detail", "line", "family"
    }
    assert row["json"] == {
        "name": "stub",
        "reachable": True,
        "since": "2026-09-06T15:04:05.000Z",
        "last_error": None,
        "detail": "stub",
        "line": "Stub is unavailable.",
        "family": "stub",
    }


async def test_the_row_is_written_only_when_it_changes(store):
    """A reachable integration probes every 10 s. A `state` write per probe
    would re-render `SELF.md` and `ROOM.md` six times a minute for nothing, and
    would make `since` mean "the last probe" instead of "since when"."""
    ticks = iter(
        [_dt.datetime(2026, 9, 6, 12, 0, s, tzinfo=_dt.UTC) for s in range(1, 20)]
    )
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store, clock=lambda: next(ticks))
    await runner.probe_once()
    first = store.get("state", "integration.stub")["json"]["since"]
    for _ in range(3):
        await runner.probe_once()
    assert store.get("state", "integration.stub")["json"]["since"] == first

    probe.ok = False
    await runner.probe_once()
    row = store.get("state", "integration.stub")
    assert row["json"]["reachable"] is False
    assert row["json"]["since"] == "2026-09-06T12:00:05.000Z" != first


async def test_since_moves_only_on_a_transition(store):
    ticks = iter(
        [
            _dt.datetime(2026, 9, 6, 12, 0, s, tzinfo=_dt.UTC)
            for s in (1, 2, 3, 4, 5, 6)
        ]
    )
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store, clock=lambda: next(ticks))
    await runner.probe_once()
    await runner.probe_once()
    assert runner.status.since == "2026-09-06T12:00:01.000Z"
    probe.ok = False
    await runner.probe_once()
    assert runner.status.since == "2026-09-06T12:00:03.000Z"


async def test_one_ledger_row_per_transition_and_not_per_probe(store):
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store)
    for _ in range(3):
        await runner.probe_once()
    probe.ok = False
    for _ in range(3):
        await runner.probe_once()

    rows = store.query("ledger", where={"source": "integration"}, order="id asc")
    assert [r["json"]["reachable"] for r in rows] == [True, False]
    assert rows[0]["json"]["integration"] == "stub"
    assert rows[1]["json"]["was"] is True


async def test_a_store_that_refuses_the_row_does_not_cost_the_probe():
    class Broken:
        def set(self, *a, **k):
            raise RuntimeError("disk is gone")

        def append(self, *a, **k):
            raise RuntimeError("disk is gone")

    registry = ToolRegistry()
    runner = runner_for(Flapping(ok=True), store=Broken(), registry=registry)
    status = await runner.probe_once()
    assert status.reachable is True
    assert "stub_tool" in registry


# ==========================================================================
# 4. no secret ever reaches a row, a log line or the model
# ==========================================================================


@pytest.mark.parametrize(
    "raw, forbidden",
    [
        ("ConnectError: https://ha.lan/api/?api_key=sk-abc123", "sk-abc123"),
        ("GET https://feed.example/rss?token=deadbeef failed", "deadbeef"),
        ("Authorization: Bearer eyJhbGciOi.JIUzI1NiJ9", "eyJhbGciOi.JIUzI1NiJ9"),
        ("HA_TOKEN=llat_0123456789 was refused", "llat_0123456789"),
        ("https://user:hunter2@core.lan:9330 refused", "hunter2"),
    ],
)
async def test_sanitize_error_never_carries_a_token_or_a_query(raw, forbidden):
    """The brief: "`last_error` must never contain a token or URL query"."""
    clean = sanitize_error(raw)
    assert forbidden not in clean
    assert "<masked>" in clean


async def test_sanitize_error_is_capped():
    assert len(sanitize_error("x" * 5000)) <= 200


async def test_the_sanitizer_runs_on_the_way_into_the_store(store):
    async def leaky() -> ProbeOutcome:
        raise RuntimeError("GET https://ha.lan/api/?token=sekrit failed")

    runner = runner_for(leaky, store=store)
    await runner.probe_once()
    row = store.get("state", "integration.stub")
    assert "sekrit" not in json.dumps(row["json"])
    assert "<masked>" in row["json"]["last_error"]


# ==========================================================================
# 5. the credentials-absent path (the live path on gx10-1)
# ==========================================================================


async def test_home_assistant_without_credentials_never_registers_a_family(store):
    """Task 12 Part D.1 and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 9:
    `~/.config/hexapod/integrations.env` does not exist on gx10-1, so this is
    the path the box takes. The brief names it a tested path, not a gap."""
    registry = ToolRegistry()
    integration = ha.build(env())
    assert integration.families == {}
    runner = IntegrationRunner(integration, registry=registry, store=store)

    status = await runner.probe_once()

    assert status.reachable is False
    assert status.last_error == "credentials absent"
    assert "HA_URL, HA_TOKEN missing" in status.detail
    assert registry.families() == ()
    assert registry.specs() is None
    row = store.get("state", "integration.home_assistant")
    assert row["json"]["reachable"] is False
    assert row["json"]["last_error"] == "credentials absent"
    assert row["json"]["line"] == ha.UNAVAILABLE_LINE


async def test_roon_without_a_core_address_is_the_same_path(store):
    runner = IntegrationRunner(roon_module.build(env()), registry=ToolRegistry(), store=store)
    status = await runner.probe_once()
    assert status.reachable is False
    assert status.last_error == "core address absent"
    assert status.line == roon_module.UNAVAILABLE_LINE


async def test_briefing_with_no_sources_is_an_absence_and_not_an_error(store):
    """The brief: "none configured → 'no sources configured', **not an
    error**". So `last_error` stays null and only `detail` says so -- the
    2026-06-21 lesson (`docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6): a failure that
    is really an absence should read as an absence."""
    runner = IntegrationRunner(
        briefing_module.build(env()), registry=ToolRegistry(), store=store
    )
    status = await runner.probe_once()
    assert status.reachable is False
    assert status.last_error is None
    assert status.detail == "no sources configured"
    assert store.get("state", "integration.briefing")["json"]["last_error"] is None


async def test_the_credentials_file_is_not_on_this_box_and_that_is_not_fatal():
    """`stat` only, never a read. `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 9
    recorded the same fact with the same method."""
    loaded = load_integration_env("/nonexistent/integrations.env", environ={})
    assert loaded.exists is False
    assert "HA_URL" not in loaded
    #: TASK 215 added `ROON_TOKEN_FILE` and `ROON_VOLUME_CAP` to `KEYS`. The
    #: equality is kept rather than loosened to a subset: a key ARRIVING in
    #: this line is exactly what a reader of `describe()` needs to see, and a
    #: `in`-style assertion would let the next one land unannounced.
    assert loaded.describe() == (
        "HA_URL=absent HA_TOKEN=absent ROON_CORE=absent ROON_TOKEN_FILE=absent "
        "ROON_VOLUME_CAP=absent BRIEFING_SOURCES=absent"
    )


async def test_the_environment_wins_over_the_file():
    loaded = load_integration_env(
        "/nonexistent/integrations.env", environ={"ROON_CORE": "core.lan:9330"}
    )
    assert loaded.get("ROON_CORE") == "core.lan:9330"


async def test_nothing_can_iterate_the_values():
    """A stray `log.info("%s", env)` must not be able to print a token."""
    loaded = env(HA_TOKEN="llat_secret")
    assert "llat_secret" not in loaded.describe()
    assert not hasattr(loaded, "items")
    assert not hasattr(loaded, "values")


# ==========================================================================
# 6. the Self block
# ==========================================================================


NOW = 1_757_000_000.0


def self_rows(**rows: Any) -> dict[str, Any]:
    base: dict[str, Any] = {key: None for key, _ in SELF_LINES}
    base.update(rows)
    return base


async def test_an_unreachable_integration_is_one_line_in_the_self_block():
    """`REWRITE-PLAN.md:497-498`: "The model sees 'music control unavailable'
    as a fact, not an error." The wording comes off the row, which the
    integration wrote from its own module."""
    text = render_self(
        self_rows(**{
            "integration.roon": {
                "name": "roon", "reachable": False, "since": "2026-09-06T15:00:00.000Z",
                "last_error": "core address absent", "detail": "ROON_CORE missing",
                "line": roon_module.UNAVAILABLE_LINE, "family": "roon",
            }
        }),
        now=NOW,
    )
    assert roon_module.UNAVAILABLE_LINE in text
    assert text.splitlines()[0] == "## Self (live)"


async def test_a_reachable_integration_says_nothing():
    text = render_self(
        self_rows(**{
            "integration.roon": {
                "name": "roon", "reachable": True, "since": None, "last_error": None,
                "detail": "core.lan:9330 answered", "line": roon_module.UNAVAILABLE_LINE,
                "family": "roon",
            }
        }),
        now=NOW,
    )
    assert "unavailable" not in text.lower()


async def test_an_unprobed_integration_says_nothing():
    """Between the brain starting and the first probe landing there is no row
    at all, and the robot does not claim the music is down before it looked."""
    assert "unavailable" not in render_self(self_rows(), now=NOW).lower()


async def test_one_line_per_unreachable_integration_in_a_fixed_order():
    rows = self_rows()
    for key, _ in INTEGRATION_LINES:
        name = key.split(".", 1)[1]
        rows[key] = {"name": name, "reachable": False, "since": None,
                     "last_error": None, "detail": "", "line": f"{name} is down.",
                     "family": None}
    lines = render_self(rows, now=NOW).splitlines()[1:]
    assert lines == ["home_assistant is down.", "roon is down.", "briefing is down."]


async def test_a_row_the_block_does_not_name_still_gets_its_line():
    """`SELF_LINES` names the three of this slice; a fourth integration whose
    key reaches the renderer is rendered too, so the block cannot silently
    swallow one."""
    rows = self_rows()
    rows["integration.thermostat"] = {
        "name": "thermostat", "reachable": False, "since": None, "last_error": None,
        "detail": "", "line": "The thermostat is unavailable.", "family": None,
    }
    assert "The thermostat is unavailable." in render_self(rows, now=NOW)


async def test_the_registry_and_the_self_block_agree_through_one_probe(store):
    """Registration and withdrawal "reflected in the registry and in the Self
    block text", end to end and in that order."""
    registry = ToolRegistry()
    probe = Flapping(ok=True)
    runner = runner_for(probe, store=store, registry=registry)

    def block() -> str:
        row = store.get("state", "integration.stub")
        return render_self(
            self_rows(**{"integration.stub": row["json"] if row else None}), now=NOW
        )

    await runner.probe_once()
    assert "stub_tool" in registry and "Stub is unavailable." not in block()

    probe.ok = False
    await runner.probe_once()
    assert "stub_tool" not in registry and "Stub is unavailable." in block()

    probe.ok = True
    await runner.probe_once()
    assert "stub_tool" in registry and "Stub is unavailable." not in block()


async def test_self_md_carries_the_whole_row_not_just_the_sentence(tmp_path, store):
    """`SELF.md` is for the person debugging why the lights did not come on:
    it lists `last_error`, which the prompt block deliberately does not."""
    runner = IntegrationRunner(ha.build(env()), registry=ToolRegistry(), store=store)
    await runner.probe_once()
    views = RenderedViews(store=store, directory=tmp_path)
    views.render_all()
    text = views.self_path.read_text()
    assert "state.integration.home_assistant" in text
    assert "credentials absent" in text
    assert ha.UNAVAILABLE_LINE in text


# ==========================================================================
# 7. the scheduler jobs
# ==========================================================================


def scheduler_for(store, time):
    return build_scheduler(store=store, rewarm=noop, time=time)


async def test_attach_registers_one_probe_job_per_integration(store):
    """"the scheduler job registration". One job per integration, plus the
    briefing fetch, all visible on `Scheduler.health()` and the `jobs` table."""
    time = FakeTime(at("2026-09-07 09:00"))
    sched = scheduler_for(store, time)
    supervisor = build_integrations(
        registry=ToolRegistry(), store=store, env=env(), clock=time.now
    )
    armed = supervisor.attach(sched)

    assert armed == [
        job_name("home_assistant"),
        job_name("roon"),
        job_name("briefing"),
        "briefing_fetch",
        # TASK 170 STEP 1: armed with NO cron. It fires on `briefing_fetch`'s
        # own `triggers` and is guarded by `after`, both resolved through the
        # scheduler's ledger by name.
        "briefing_summarize",
    ]
    names = {job["name"] for job in sched.health()["jobs"]}
    assert names >= set(armed) | {"boundary_0400", "prefix_rewarm"}
    # every probe job is armed, staggered, and quiet
    assert sched.next_fire("integration_home_assistant") == at(
        "2026-09-07 09:00"
    ) + _dt.timedelta(seconds=FIRST_PROBE_S)
    assert sched.next_fire("integration_roon") > sched.next_fire("integration_home_assistant")
    assert sched.spec("integration_roon").quiet is True
    assert store.get("jobs", "integration_roon")["misfire_policy"] == "skip"
    assert store.get("jobs", "briefing_fetch")["schedule"] == briefing_module.FETCH_CRON


async def test_the_first_probe_is_on_the_scheduler_and_not_at_start(store):
    """"Integrations must not block startup: the first probe runs shortly after
    start on the scheduler, not inline"."""
    time = FakeTime(at("2026-09-07 09:00"))
    probe = Flapping(ok=True)
    registry = ToolRegistry()
    supervisor = IntegrationSupervisor(
        [Integration(name="stub", probe=probe, families={"stub": lambda: [a_tool()]})],
        registry=registry, store=store, clock=time.now,
    )
    sched = scheduler_for(store, time)
    supervisor.attach(sched)

    await sched.start(catch_up=False)
    await time.settle(30)
    assert probe.calls == 0                     # nothing has probed yet
    assert registry.families() == ()

    await time.advance(FIRST_PROBE_S)
    await time.settle(30)
    assert probe.calls == 1
    assert registry.families() == ("stub",)
    await sched.stop()


async def test_the_probe_job_re_arms_itself_at_the_backoff_delay(store):
    """The backoff is the interval: a failing integration walks 10, 20, 40 on
    the scheduler, and a healthy one comes back at the floor."""
    time = FakeTime(at("2026-09-07 09:00"))
    probe = Flapping(ok=False)
    supervisor = IntegrationSupervisor(
        [Integration(name="stub", probe=probe, families={})],
        registry=ToolRegistry(), store=store, clock=time.now,
    )
    sched = scheduler_for(store, time)
    supervisor.attach(sched)
    await sched.start(catch_up=False)
    await time.advance(FIRST_PROBE_S)
    await time.settle(30)
    assert probe.calls == 1

    for expected in (10, 20, 40):
        await time.advance(expected - 1)
        await time.settle(30)
        before = probe.calls
        await time.advance(1)
        await time.settle(30)
        assert probe.calls == before + 1, f"no probe after {expected} s"

    probe.ok = True
    await time.advance(80)
    await time.settle(30)
    calls = probe.calls
    #: CARRIED (task 172's window): this advanced 10 s and asserted a probe,
    #: which is the inverted ladder -- a WORKING integration re-armed at the
    #: retry floor. Both directions are driven now, and the first assertion is
    #: the one that would have gone red on the old code.
    await time.advance(10)
    await time.settle(30)
    assert probe.calls == calls, "a healthy integration must not re-probe at the retry floor"
    await time.advance(HEALTHY_INTERVAL_S - 10)
    await time.settle(30)
    assert probe.calls == calls + 1, "a healthy integration re-probes at the healthy interval"
    await sched.stop()


async def test_the_probe_job_writes_its_row_but_no_ledger_history(store):
    """`JobSpec.quiet`: a reachable integration probes on a timer and `ledger`
    is never pruned (`docs/contracts/store.md` rule 2). The `jobs` row is the
    current truth; the transitions are the history.

    The docstring said "every 10 s" and that was the defect task 172's window
    fixed; the rule it is about -- a quiet job writes no ledger history -- is
    unchanged, and matters MORE now that the healthy poll is 600 s, because a
    reader counting ledger rows to tell how often the probe runs would get a
    different wrong answer.
    """
    time = FakeTime(at("2026-09-07 09:00"))
    supervisor = IntegrationSupervisor(
        [Integration(name="stub", probe=Flapping(ok=True), families={})],
        registry=ToolRegistry(), store=store, clock=time.now,
    )
    sched = scheduler_for(store, time)
    supervisor.attach(sched)
    await sched.start(catch_up=False)
    await time.advance(FIRST_PROBE_S + 30)
    await time.settle(60)
    await sched.stop()

    assert store.get("jobs", "integration_stub")["last_status"] == "success"
    history = store.query("ledger", where={"source": "scheduler"})
    assert [r["json"]["job"] for r in history if r["json"]["job"] == "integration_stub"] == []
    # the transition, though, is recorded once
    assert len(store.query("ledger", where={"source": "integration"})) == 1


async def test_a_probe_cancelled_at_its_cap_still_comes_back(store):
    """The re-arm is in a `finally`: one hung socket must not end the
    integration for the life of the process."""
    time = FakeTime(at("2026-09-07 09:00"))
    calls = 0

    async def slow() -> ProbeOutcome:
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.Event().wait()
        return ProbeOutcome.reachable("back")

    supervisor = IntegrationSupervisor(
        [Integration(name="stub", probe=slow, families={})],
        registry=ToolRegistry(), store=store, clock=time.now,
    )
    sched = scheduler_for(store, time)
    supervisor.attach(sched)
    await sched.start(catch_up=False)
    await time.advance(FIRST_PROBE_S)
    await time.settle(30)
    assert calls == 1

    await time.advance(30)            # past PROBE_WALL_CAP_S
    await time.settle(60)
    assert store.get("jobs", "integration_stub")["last_status"] == "error"
    await time.advance(20)
    await time.settle(60)
    assert calls == 2
    await sched.stop()


async def test_the_briefing_fetch_job_consults_reachability_first(store):
    """`REWRITE-PLAN.md:705-707`: "scheduler jobs that consult the
    integration's reachability first and record 'skipped, unreachable' in the
    ledger instead of failing"."""
    integration = briefing_module.build(env(BRIEFING_SOURCES="https://feed.example/rss"))
    probe = integration.probe
    handler = briefing_module.fetch_handler(integration, probe, store=store)

    integration.status.reachable = False
    integration.status.detail = "feed.example is unreachable"
    result = await handler()

    assert result["status"] == "skipped" and result["reason"] == "unreachable"
    row = store.query("ledger", where={"source": "integration"}, order="id desc")[0]
    assert row["json"]["job"] == "briefing_fetch"
    assert row["json"]["status"] == "skipped"


async def test_the_briefing_fetch_job_with_no_sources_is_skipped_not_failed(store):
    integration = briefing_module.build(env())
    handler = briefing_module.fetch_handler(integration, integration.probe, store=store)
    result = await handler()
    assert result == {"job": "briefing_fetch", "status": "skipped",
                      "reason": "no sources configured"}
    assert store.get("state", briefing_module.CACHE_KEY) is None


async def test_the_briefing_fetch_job_fills_the_cache_when_it_can(store):
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<rss>today</rss>")

    transport = httpx.MockTransport(handle)
    integration = briefing_module.build(
        env(BRIEFING_SOURCES="https://feed.example/rss, https://other.example/rss"),
        transport=transport,
    )
    runner = IntegrationRunner(integration, registry=ToolRegistry(), store=store)
    status = await runner.probe_once()
    assert status.reachable is True
    #: TASK 170: the row names ITS OWN SCOPE. The probe GETs `sources[0]`
    #: alone, so a reachable briefing is not a claim that the second source
    #: resolves -- that is the fetch's `ok` below, which reads both.
    assert "1 of 2 source(s) probed" in status.detail

    handler = briefing_module.fetch_handler(integration, integration.probe, store=store)
    result = await handler()
    assert result["ok"] == 2
    cached = store.get("state", briefing_module.CACHE_KEY)["json"]
    assert [s["source"] for s in cached["sources"]] == [
        "https://feed.example", "https://other.example"
    ]
    await integration.aclose()


# ==========================================================================
# 8. home_assistant against a stub HA server
# ==========================================================================


STATES = [
    {"entity_id": "light.kitchen", "state": "off",
     "attributes": {"friendly_name": "Kitchen", "supported_color_modes": ["brightness"]},
     "last_changed": "2026-09-06T14:00:00+00:00"},
    {"entity_id": "sensor.kitchen_temperature", "state": "21.4",
     "attributes": {"friendly_name": "Kitchen temperature", "unit_of_measurement": "°C"},
     "last_changed": "2026-09-06T14:30:00+00:00"},
    {"entity_id": "lock.front_door", "state": "locked", "attributes": {}},
    {"entity_id": "automation.wake_up", "state": "on", "attributes": {}},
]

AREAS = [
    {"area_id": "kitchen", "name": "Kitchen", "entities": 4},
    {"area_id": "living_room", "name": "Living room", "entities": 7},
]


class StubHA:
    """A Home Assistant that answers the shapes its REST API documents."""

    def __init__(self, *, token: str = "llat_secret", api: bool = True) -> None:
        self.token = token
        self.api = api
        self.calls: list[tuple[str, str, Any]] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body))
        if request.headers.get("Authorization") != f"Bearer {self.token}":
            return httpx.Response(401, json={"message": "Unauthorized"})
        path = request.url.path
        if path == "/api/":
            if not self.api:
                return httpx.Response(500, json={"message": "nope"})
            return httpx.Response(200, json={"message": "API running."})
        if path == "/api/states":
            return httpx.Response(200, json=STATES)
        if path.startswith("/api/states/"):
            wanted = path.rsplit("/", 1)[1]
            for row in STATES:
                if row["entity_id"] == wanted:
                    return httpx.Response(200, json=row)
            return httpx.Response(404, json={"message": "Entity not found."})
        if path == "/api/template":
            return httpx.Response(200, text=json.dumps(AREAS))
        if path.startswith("/api/services/"):
            return httpx.Response(200, json=[{"entity_id": "light.kitchen", "state": "on",
                                              "attributes": {"friendly_name": "Kitchen"}}])
        return httpx.Response(404, json={"message": "Not found"})


def ha_integration(stub: StubHA, **kw) -> Integration:
    return ha.build(
        env(HA_URL="https://ha.lan", HA_TOKEN=stub.token), transport=stub.transport(), **kw
    )


async def test_home_assistant_probes_slash_api_and_registers_four_tools(store):
    """Task 12 Part D.1: "Probe `GET /api/` with the bearer token"."""
    stub = StubHA()
    registry = ToolRegistry()
    integration = ha_integration(stub)
    runner = IntegrationRunner(integration, registry=registry, store=store)

    status = await runner.probe_once()

    assert status.reachable is True
    assert stub.calls[0][:2] == ("GET", "/api/")
    assert "API running." in status.detail
    assert registry.families() == ("home_assistant",)
    assert registry.names() == (
        "ha_call_service", "ha_get_state", "ha_list_areas", "ha_list_entities"
    )
    # exactly one of them writes anything
    assert [t.name for t in registry if not t.read_only] == ["ha_call_service"]
    await integration.aclose()


async def test_a_refused_token_is_unreachable_and_never_quotes_the_token(store):
    stub = StubHA(token="llat_secret")
    integration = ha.build(
        env(HA_URL="https://ha.lan", HA_TOKEN="llat_wrong"), transport=stub.transport()
    )
    runner = IntegrationRunner(integration, registry=ToolRegistry(), store=store)
    status = await runner.probe_once()
    assert status.reachable is False
    assert "401" in status.last_error
    assert "llat_wrong" not in json.dumps(store.get("state", "integration.home_assistant"))
    await integration.aclose()


async def test_home_assistant_goes_away_mid_flight_and_the_family_goes_with_it(store):
    stub = StubHA()
    registry = ToolRegistry()
    integration = ha_integration(stub)
    runner = IntegrationRunner(integration, registry=registry, store=store)
    await runner.probe_once()
    assert "ha_call_service" in registry

    stub.api = False
    await runner.probe_once()
    assert registry.specs() is None
    result = await registry.execute("ha_call_service", '{"domain": "light"}')
    assert result.error == "unknown tool: ha_call_service"
    await integration.aclose()


@pytest_asyncio.fixture
async def ha_tools(store):
    stub = StubHA()
    registry = ToolRegistry()
    integration = ha_integration(stub)
    runner = IntegrationRunner(integration, registry=registry, store=store)
    await runner.probe_once()
    try:
        yield registry, stub
    finally:
        await integration.aclose()


async def call(registry: ToolRegistry, name: str, **args: Any) -> Any:
    result = await registry.execute(name, json.dumps(args))
    assert result.error is None, result.error
    return result.result


async def test_ha_list_areas(ha_tools):
    registry, stub = ha_tools
    out = await call(registry, "ha_list_areas")
    assert out == {"ok": True, "count": 2, "areas": AREAS}
    method, path, body = stub.calls[-1]
    assert (method, path) == ("POST", "/api/template")
    # the template is this module's constant; the model supplied nothing
    assert body == {"template": ha.AREAS_TEMPLATE}
    assert registry.get("ha_list_areas").parameters["properties"] == {}


async def test_ha_list_entities_filters_to_the_allowlist(ha_tools):
    registry, _ = ha_tools
    out = await call(registry, "ha_list_entities")
    ids = [e["entity_id"] for e in out["entities"]]
    assert ids == ["light.kitchen", "sensor.kitchen_temperature", "lock.front_door"]
    assert "automation.wake_up" not in ids     # not in DOMAINS: invisible

    out = await call(registry, "ha_list_entities", domain="light")
    assert [e["entity_id"] for e in out["entities"]] == ["light.kitchen"]
    out = await call(registry, "ha_list_entities", search="temperature")
    assert out["count"] == 1 and out["entities"][0]["unit"] == "°C"
    assert (await call(registry, "ha_list_entities", domain="fan"))["count"] == 0


async def test_ha_list_entities_refuses_a_domain_outside_the_enum(ha_tools):
    registry, _ = ha_tools
    out = await call(registry, "ha_list_entities", domain="shell_command")
    assert out["ok"] is False and "domain must be one of" in out["error"]


async def test_ha_get_state(ha_tools):
    registry, _ = ha_tools
    out = await call(registry, "ha_get_state", entity_id="sensor.kitchen_temperature")
    assert out["state"] == "21.4" and out["unit"] == "°C"
    assert out["name"] == "Kitchen temperature"


@pytest.mark.parametrize(
    "entity_id, message",
    [
        ("kitchen", "entity_id must look like"),
        ("light.kitchen; rm -rf /", "entity_id must look like"),
        ("../../api/config", "entity_id must look like"),
        ("shell_command.reboot", "is not one this robot may touch"),
    ],
)
async def test_ha_get_state_refuses_anything_that_is_not_an_entity_id(
    ha_tools, entity_id, message
):
    """T6: "A model-authored argv reaching `bash` is the thing this slice
    removes." Nothing the model writes reaches a URL path unvalidated."""
    registry, stub = ha_tools
    before = len(stub.calls)
    out = await call(registry, "ha_get_state", entity_id=entity_id)
    assert out["ok"] is False and message in out["error"]
    assert len(stub.calls) == before           # and nothing was sent


async def test_ha_call_service(ha_tools):
    registry, stub = ha_tools
    out = await call(
        registry, "ha_call_service", domain="light", service="turn_on",
        entity_id="light.kitchen", brightness_pct=40,
    )
    assert out["ok"] is True and out["called"] == "light.turn_on"
    method, path, body = stub.calls[-1]
    assert (method, path) == ("POST", "/api/services/light/turn_on")
    assert body == {"entity_id": "light.kitchen", "brightness_pct": 40}


@pytest.mark.parametrize(
    "args, message",
    [
        ({"domain": "shell_command", "service": "turn_on", "entity_id": "a.b"},
         "domain must be one of"),
        ({"domain": "lock", "service": "turn_on", "entity_id": "lock.front_door"},
         "lock accepts"),
        ({"domain": "light", "service": "turn_on", "entity_id": "switch.kettle"},
         "is not in the domain"),
        ({"domain": "sensor", "service": "turn_on", "entity_id": "sensor.x"},
         "domain must be one of"),
        ({"domain": "switch", "service": "turn_on", "entity_id": "switch.kettle",
          "brightness_pct": 50}, "only accepted by light.turn_on"),
        ({"domain": "light", "service": "turn_on", "entity_id": "light.kitchen",
          "brightness_pct": 400}, "must be from 1 to 100"),
    ],
)
async def test_ha_call_service_is_a_closed_allowlist(ha_tools, args, message):
    """Task 12 Part D.1: "no free-form service calls". The domain, the service,
    the *pair* and the entity's domain are all checked before anything is sent."""
    registry, stub = ha_tools
    before = len(stub.calls)
    out = await call(registry, "ha_call_service", **args)
    assert out["ok"] is False and message in out["error"]
    assert len(stub.calls) == before


async def test_the_call_service_schema_enumerates_everything(ha_tools):
    registry, _ = ha_tools
    schema = registry.get("ha_call_service").parameters
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == {
        "domain", "service", "entity_id", "brightness_pct"
    }
    assert "shell_command" not in schema["properties"]["domain"]["enum"]
    assert schema["properties"]["entity_id"]["pattern"] == ha.ENTITY_ID.pattern
    # a read-only domain has no services at all
    assert "sensor" not in schema["properties"]["domain"]["enum"]


async def test_a_transport_error_is_a_result_not_an_exception(store):
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    integration = ha.build(
        env(HA_URL="https://ha.lan", HA_TOKEN="t"), transport=httpx.MockTransport(refuse)
    )
    runner = IntegrationRunner(integration, registry=ToolRegistry(), store=store)
    status = await runner.probe_once()
    assert status.reachable is False
    assert status.detail == "https://ha.lan is unreachable"
    await integration.aclose()


# ==========================================================================
# 9. roon
# ==========================================================================


@pytest.mark.parametrize(
    "value, expected",
    [
        ("core.lan", ("core.lan", 9330)),
        ("core.lan:9100", ("core.lan", 9100)),
        ("10.0.0.9:9330", ("10.0.0.9", 9330)),
        ("roon://core.lan:9330/", ("core.lan", 9330)),
        ("[fd00::1]:9330", ("fd00::1", 9330)),
    ],
)
async def test_roon_core_address_parsing(value, expected):
    assert roon_module.split_core(value) == expected


async def test_roon_probe_is_a_tcp_connect_and_the_family_is_status_only(store):
    dialled: list[tuple[str, int]] = []

    async def connect(host, port):
        dialled.append((host, port))

        class Writer:
            def close(self): ...
            async def wait_closed(self): ...

        return object(), Writer()

    registry = ToolRegistry()
    integration = roon_module.build(env(ROON_CORE="core.lan"), connect=connect)
    runner = IntegrationRunner(integration, registry=registry, store=store)
    status = await runner.probe_once()

    assert dialled == [("core.lan", 9330)]
    assert status.reachable is True
    #: TASK 215: still `roon_status` ALONE, because this fixture is an
    #: UNPAIRED core -- the transport exists now and is gated on the token.
    #: The note changed with it and the change is the point: "transport is
    #: not built yet" was true and is now false, and a status tool that went
    #: on saying it would be the stale-claim fault in the robot's own mouth.
    assert registry.names() == ("roon_status",)
    result = await registry.execute("roon_status", "{}")
    assert result.result["core"] == "core.lan:9330"
    assert result.result["reachable"] is True
    assert "not built yet" not in result.result["note"]
    assert "not enabled" in result.result["note"]


async def test_roon_refused_is_unreachable_and_withdraws(store):
    async def refuse(host, port):
        raise ConnectionRefusedError("Connect call failed")

    registry = ToolRegistry()
    integration = roon_module.build(env(ROON_CORE="core.lan:9100"), connect=refuse)
    runner = IntegrationRunner(integration, registry=registry, store=store)
    status = await runner.probe_once()
    assert status.reachable is False
    assert status.detail == "core.lan:9100 is unreachable"
    assert registry.families() == ()


# ==========================================================================
# 10. what the process reports
# ==========================================================================


async def test_health_reports_every_integration_and_no_secret(store):
    stub = StubHA()
    supervisor = build_integrations(
        registry=ToolRegistry(),
        store=store,
        env=env(HA_URL="https://ha.lan", HA_TOKEN=stub.token),
        transport=stub.transport(),
    )
    await supervisor.runner("home_assistant").probe_once()
    health = supervisor.health()

    assert [i["name"] for i in health["integrations"]] == [
        "home_assistant", "roon", "briefing"
    ]
    ha_health = health["integrations"][0]
    assert ha_health["reachable"] is True and ha_health["registered"] is True
    assert health["credentials"]["keys"] == {
        "HA_URL": True, "HA_TOKEN": True, "ROON_CORE": False,
        "ROON_TOKEN_FILE": False, "ROON_VOLUME_CAP": False,
        "BRIEFING_SOURCES": False
    }
    assert stub.token not in json.dumps(health)
    await supervisor.aclose()


async def test_unreachable_lines_are_what_the_block_would_print(store):
    supervisor = build_integrations(registry=ToolRegistry(), store=store, env=env())
    for runner in supervisor:
        await runner.probe_once()
    assert supervisor.unreachable_lines() == [
        ha.UNAVAILABLE_LINE, roon_module.UNAVAILABLE_LINE, briefing_module.UNAVAILABLE_LINE
    ]
    keys = {row["key"] for row in store.query("state")}
    assert keys >= {STATE_PREFIX + n for n in ("home_assistant", "roon", "briefing")}

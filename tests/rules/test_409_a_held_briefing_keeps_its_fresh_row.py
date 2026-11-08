"""409: a held briefing keeps its fresh row.

Brief 407's read, gx10-2, 2026-11-08: at 07:20:05Z `briefing_summarize` was
held by the gateway's speech hold (`AmbientHeld`, the robot speaking) and
wrote `state.briefing.summary` as `no_news`, `reason: held`, OVER A FRESH
SUMMARY. `apply_family` reads only that row, so it withdrew `briefing_read`;
a realign followed (23 tools to 22) and the 07:37 boot found no fresh row --
about three hours in which the robot could not be asked for the news, over a
run that never asked the model anything. A hold is not a result.

The arms, each seen red on the tree before this brief:

1. a held summarise leaves the fresh row and the family exactly as they
   were, writes ONE ledger row with its reason, and re-arms itself;
2. a fetch with no items is the one honest `no_news`;
3. a timeout keeps the old row with `last_run.reason` `timeout`;
4. the family count is unchanged across a hold, through the real scheduler
   and the real supervisor wiring (the DONE's 23 before, 23 after, in small).
"""

from __future__ import annotations

import datetime as _dt
import json

import pytest
from brain.gateway import AmbientAborted, AmbientHeld, DeadlineExceeded
from brain.integrations import briefing as briefing_module
from brain.integrations import build_integrations
from brain.integrations.secrets import IntegrationEnv
from brain.scheduler import FakeTime, build_scheduler
from brain.store import Store
from brain.tools import ToolRegistry
from brain.tools.registry import Tool

pytestmark = pytest.mark.asyncio

#: The summary was written an hour before the held run, well inside FRESH_S.
SUMMARISED_AT = _dt.datetime(2026, 11, 8, 6, 17, 30, tzinfo=_dt.UTC)
HELD_AT = _dt.datetime(2026, 11, 8, 7, 20, 5, tzinfo=_dt.UTC)

SUMMARY_TEXT = (
    "A wet morning on the island.\n\n"
    "## Highlights\n\n"
    "A storm crossed the island overnight.\n\n"
    "Transit talks resumed and stalled again."
)


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


class StubGateway:
    def __init__(self, text: str = "", raises: BaseException | None = None) -> None:
        self.text, self.raises, self.requests = text, raises, []

    async def complete(self, request):
        self.requests.append(request)
        if self.raises is not None:
            raise self.raises
        return type("R", (), {"text": self.text})()


def iso(when: _dt.datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def seed_cache(store, *, fetched_at: _dt.datetime, items: int = 4) -> None:
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": iso(fetched_at),
        "sources": [{"source": "https://feed.example", "ok": True, "items": items}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(items)],
        "ok": 1,
    }}, writer="test")


def other_tool(name: str, family: str) -> Tool:
    async def _run(arguments, ctx):
        return {"ok": True}
    return Tool(name=name, description=name, parameters={"type": "object", "properties": {}},
                executor=_run, family=family, expected_s=0.0, read_only=True)


async def fresh_summary(store, registry) -> dict:
    """A REAL summary row, by the job's own writer, an hour before the hold."""
    seed_cache(store, fetched_at=SUMMARISED_AT)
    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT),
        clock=lambda: SUMMARISED_AT, registry=registry)()
    assert payload["stories"], "the fixture must be a summarised row"
    #: the next fetch's cache, the one the held run reads
    seed_cache(store, fetched_at=HELD_AT - _dt.timedelta(seconds=5))
    return store.get("state", briefing_module.SUMMARY_KEY)["json"]


def ledger_rows(store) -> list[dict]:
    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", where={"source": "integration"}, order="id")]
    return [r for r in rows if r.get("job") == "briefing_summarize"]


def summary_row(store):
    return store.get("state", briefing_module.SUMMARY_KEY)["json"]


# ==========================================================================
# 1. A HELD RUN WRITES NOTHING
# ==========================================================================


async def test_409_A_A_HELD_SUMMARISE_LEAVES_THE_FRESH_ROW_AND_THE_FAMILY(store):
    registry = ToolRegistry()
    before = await fresh_summary(store, registry)
    assert briefing_module.TOOL_NAME in registry.names()
    held_rows_before = len(ledger_rows(store))

    payload = await briefing_module.summarize_handler(
        store=store,
        gateway=StubGateway(raises=AmbientHeld(
            "speech onset or voice run", tier="a", priority=1)),
        clock=lambda: HELD_AT, registry=registry)()

    #: THE ROW IS BYTE-FOR-BYTE WHAT IT WAS, and still fresh.
    assert summary_row(store) == before
    state = briefing_module.summary_state(store, now=lambda: HELD_AT)
    assert state["fresh"] is True and state["no_news"] is False
    #: THE FAMILY IS WHERE IT WAS.
    assert briefing_module.TOOL_NAME in registry.names()
    #: ONE ledger row for the hold, with its reason, and the row it kept.
    new = ledger_rows(store)[held_rows_before:]
    assert len(new) == 1
    assert new[0]["status"] == "held" and new[0]["reason"] == "held"
    assert new[0]["kept_row_at"] == before["at"] and new[0]["kept_row_fresh"] is True
    #: last_run says what happened; the job asks the scheduler for `held`.
    last = briefing_module.last_run_state(store)
    assert last["outcome"] == "held" and last["kept"] is True
    assert last["row_at"] == before["at"]
    assert payload["job_status"] == "held"


async def test_409_B_AN_ABORT_FOR_HIS_VOICE_IS_A_HOLD_TOO(store):
    registry = ToolRegistry()
    before = await fresh_summary(store, registry)
    await briefing_module.summarize_handler(
        store=store,
        gateway=StubGateway(raises=AmbientAborted("voice", tier="a", priority=1)),
        clock=lambda: HELD_AT, registry=registry)()
    assert summary_row(store) == before
    assert briefing_module.TOOL_NAME in registry.names()
    assert briefing_module.last_run_state(store)["outcome"] == "held"
    assert briefing_module.last_run_state(store)["reason"] == "aborted_for_voice"


async def test_409_C_A_HOLD_IS_RETRIED_AFTER_THE_HOLD_AND_THE_RETRIES_ARE_BOUNDED(store):
    """Retried at `HELD_RETRY_S`, not at the next fetch three hours on; a
    timeout is not a hold and re-arms nothing; a result resets the count."""
    registry = ToolRegistry()
    await fresh_summary(store, registry)
    rearmed: list[float] = []
    gateway = StubGateway(raises=AmbientHeld("speaking", tier="a", priority=1))
    job = briefing_module.summarize_handler(
        store=store, gateway=gateway, clock=lambda: HELD_AT,
        registry=registry, rearm=rearmed.append)
    await job()
    assert rearmed == [briefing_module.HELD_RETRY_S]
    assert briefing_module.last_run_state(store)["retry_in_s"] == briefing_module.HELD_RETRY_S

    gateway.raises = TimeoutError("read timed out")
    await job()
    assert rearmed == [briefing_module.HELD_RETRY_S], "a timeout is not a hold"

    rearmed.clear()
    gateway.raises = AmbientHeld("speaking", tier="a", priority=1)
    for _ in range(briefing_module.MAX_HELD_RETRIES + 3):
        await job()
    assert len(rearmed) == briefing_module.MAX_HELD_RETRIES
    assert briefing_module.last_run_state(store)["retry_in_s"] is None

    gateway.raises, gateway.text = None, SUMMARY_TEXT
    await job()
    gateway.raises = AmbientHeld("speaking", tier="a", priority=1)
    await job()
    assert len(rearmed) == briefing_module.MAX_HELD_RETRIES + 1


# ==========================================================================
# 2. `no_news` MEANS NO NEWS
# ==========================================================================


async def test_409_D_A_FETCH_WITH_NO_ITEMS_WRITES_NO_NEWS(store):
    registry = ToolRegistry()
    await fresh_summary(store, registry)
    seed_cache(store, fetched_at=HELD_AT, items=0)

    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT),
        clock=lambda: HELD_AT, registry=registry)()

    row = summary_row(store)
    assert row["no_news"] is True and row["reason"] == "no items"
    assert payload["no_news"] is True
    last = briefing_module.last_run_state(store)
    assert last["outcome"] == "no_news" and last["kept"] is False
    #: a row that SAYS there is no briefing withdraws the tool: that is the
    #: family following the row, correctly.
    assert briefing_module.TOOL_NAME not in registry.names()


@pytest.mark.parametrize("raised, reason", [
    (DeadlineExceeded("tier a: deadline 60s exceeded", tier="a", deadline_s=60.0), "timeout"),
    (TimeoutError("read timed out"), "timeout"),
])
async def test_409_E_A_TIMEOUT_KEEPS_THE_OLD_ROW_WITH_LAST_RUN_TIMEOUT(store, raised, reason):
    registry = ToolRegistry()
    before = await fresh_summary(store, registry)

    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(raises=raised),
        clock=lambda: HELD_AT, registry=registry)()

    assert summary_row(store) == before
    last = briefing_module.last_run_state(store)
    assert last["outcome"] == "timeout" and last["reason"] == reason
    assert payload["job_status"] == "unavailable"
    assert briefing_module.TOOL_NAME in registry.names()


async def test_409_F_A_REFUSED_CALL_AND_AN_EMPTY_REPLY_KEEP_THE_ROW(store):
    registry = ToolRegistry()
    before = await fresh_summary(store, registry)
    for gateway, reason in (
        (StubGateway(raises=RuntimeError("tier a is not answering")),
         "RuntimeError: tier a is not answering"),
        (StubGateway(""), "empty reply"),
        (None, "no gateway"),
    ):
        await briefing_module.summarize_handler(
            store=store, gateway=gateway, clock=lambda: HELD_AT, registry=registry)()
        assert summary_row(store) == before, reason
        last = briefing_module.last_run_state(store)
        assert last["outcome"] == "unavailable" and last["reason"] == reason
        assert briefing_module.TOOL_NAME in registry.names()


async def test_409_G_THE_WALL_CAP_CANCEL_KEEPS_THE_ROW_AND_RECORDS_TIMEOUT(store):
    import asyncio

    registry = ToolRegistry()
    before = await fresh_summary(store, registry)

    with pytest.raises(asyncio.CancelledError):
        await briefing_module.summarize_handler(
            store=store, gateway=StubGateway(raises=asyncio.CancelledError()),
            clock=lambda: HELD_AT, registry=registry)()
    assert summary_row(store) == before
    assert briefing_module.last_run_state(store)["reason"] == "timeout"
    assert briefing_module.TOOL_NAME in registry.names()


# ==========================================================================
# 3. THE FAMILY FOLLOWS THE ROW -- through the real scheduler and wiring
# ==========================================================================


async def test_409_H_THE_FAMILY_COUNT_IS_UNCHANGED_ACROSS_A_HOLD(store):
    """The DONE's `/health.tools` 23 before, 23 after, in small: the real
    `build_integrations` wiring, the real scheduler's `run_job`, and a
    registry watcher that would see a withdrawal the moment one happened."""
    from brain.scheduler.ledger import SUCCESS

    time = FakeTime(HELD_AT)
    sched = build_scheduler(store=store, rewarm=lambda: None, time=time)
    registry = ToolRegistry()
    registry.register_family("memory", [other_tool("recall", "memory"),
                                        other_tool("remember", "memory")])
    await fresh_summary(store, registry)
    supervisor = build_integrations(
        registry=registry, store=store,
        env=IntegrationEnv({}, path="(test)", exists=False, mode=0o600),
        clock=time.now,
        gateway=StubGateway(raises=AmbientHeld("speaking", tier="a", priority=1)))
    supervisor.attach(sched)
    #: the `after` guard: the fetch that triggered this run succeeded
    sched.ledger.start("briefing_fetch", HELD_AT - _dt.timedelta(seconds=30))
    sched.ledger.end("briefing_fetch", SUCCESS, HELD_AT - _dt.timedelta(seconds=5))

    names_before = sorted(registry.names())
    seen: list[tuple[str, ...]] = []
    registry.subscribe(lambda family: seen.append(tuple(sorted(registry.names()))))

    result = await sched.run_job("briefing_summarize", reason="triggered by briefing_fetch")

    assert sorted(registry.names()) == names_before
    assert len(names_before) == 3
    #: no moment at which the tool was missing, so nothing for a realign
    assert all(briefing_module.TOOL_NAME in names for names in seen)
    assert result.status == "held"
    assert store.get("jobs", "briefing_summarize")["last_status"] == "held"
    #: re-armed on the scheduler's own table, HELD_RETRY_S on
    assert sched.next_fire("briefing_summarize") == HELD_AT + _dt.timedelta(
        seconds=briefing_module.HELD_RETRY_S)
    #: and `/health.integrations.briefing` reads the row fresh beside the hold
    health = supervisor.health()["briefing"]
    assert health["summary"]["fresh"] is True
    assert health["last_run"]["outcome"] == "held"

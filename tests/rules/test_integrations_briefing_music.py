"""The two jobs that consult reachability first: the fetch and the scrobble.

`REWRITE-PLAN.md` 6.4, and discrepancy D11 (`docs/rules/mind-faculties.md`
s25):

> **"Music scrobbling and the briefing fetch consult reachability first and
> record skipped."** Neither does. The scrobbler swallows every error and exits
> 0 silently (`music-scrobble.py:30-45`); the fetch records per-source errors in
> `last_updated.txt` and exits 0 unless weather failed.

Task 12 Part D built the briefing fetch's consult; task 18 Part D widened its
cache into the headlines the nightly summary reads, and added the scrobble's.
Both are here, in one file, because they are one sentence of the plan.

**The stubs are the tested path**, exactly as task 12 Part D tested Home
Assistant: the briefing's sources are an `httpx.MockTransport` answering RSS,
and Roon's core is a coroutine standing in for a transport this port does not
have (`brain/integrations/roon.py`, `stub_now_playing`). Nothing here opens a
socket, and the clock is the scheduler's `FakeTime` or a plain number.
"""

from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

import httpx
import pytest
from brain.integrations import IntegrationRunner, build_integrations, job_name
from brain.integrations import briefing as briefing_module
from brain.integrations import roon as roon_module
from brain.integrations.secrets import IntegrationEnv
from brain.mind_loop import briefing_music
from brain.scheduler import FakeTime, build_scheduler
from brain.store import Store
from brain.tools import ToolRegistry
from mind.common import read_state

from mind import music as music_engine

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
    return IntegrationEnv(dict(values), path="(test)", exists=bool(values), mode=0o600)


async def noop() -> None:
    return None


RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <title>The feed itself, not a story</title>
  <item><title><![CDATA[Storm crosses the island]]></title><link>x</link></item>
  <item><title>Transit talks resume &amp; stall</title></item>
  <item><description>no title here</description></item>
</channel></rss>"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Feed name</title>
  <entry><title type="html">A &lt;b&gt;bold&lt;/b&gt; headline</title></entry>
</feed>"""


# ==========================================================================
# 1. The headlines a feed body yields
# ==========================================================================


async def test_rss_items_become_headlines_and_the_channel_title_does_not():
    """The feed's own name is not a story. Only `<item>`/`<entry>` titles are."""
    rows = briefing_module.parse_items(RSS, "https://feed.example")
    assert [r["title"] for r in rows] == [
        "Storm crosses the island", "Transit talks resume & stall"
    ]
    assert {r["source"] for r in rows} == {"https://feed.example"}


async def test_atom_entries_and_markup_inside_a_title():
    rows = briefing_module.parse_items(ATOM, "https://atom.example")
    assert [r["title"] for r in rows] == ["A bold headline"]


async def test_a_body_that_is_not_a_feed_yields_nothing_and_does_not_raise():
    """A source that stopped being a feed is the "no news today" path (D10),
    not an error -- s21's `exit 1 with no write` is what handled it badly."""
    assert briefing_module.parse_items(b"<html><body>404</body></html>", "x") == []
    assert briefing_module.parse_items(b"", "x") == []


async def test_headlines_are_capped_per_source_and_truncated():
    body = "<rss>" + "".join(
        f"<item><title>{'t' * 400} {i}</title></item>" for i in range(50)
    ) + "</rss>"
    rows = briefing_module.parse_items(body, "x")
    assert len(rows) == briefing_module.ITEMS_PER_SOURCE == 20
    assert len(rows[0]["title"]) == briefing_module.TITLE_CHARS


# ==========================================================================
# 2. The briefing fetch job [task 12 Part D, widened here]
# ==========================================================================


def briefing_with(body: str, *, status: int = 200, sources: str = "https://feed.example/rss"):
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, text=body)

    return briefing_module.build(
        env(BRIEFING_SOURCES=sources), transport=httpx.MockTransport(handle)
    )


async def test_the_fetch_fills_the_cache_with_headlines(store):
    """The brief: "make it write the cache `state.briefing.cache`
    {fetched_at, sources, items...} on success"."""
    integration = briefing_with(RSS)
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    handler = briefing_module.fetch_handler(integration, integration.probe, store=store)

    record = await handler()

    assert record["ok"] == 1
    cached = store.get("state", briefing_module.CACHE_KEY)["json"]
    assert set(cached) == {"fetched_at", "sources", "items", "ok"}
    assert [i["title"] for i in cached["items"]] == [
        "Storm crosses the island", "Transit talks resume & stall"
    ]
    assert cached["sources"][0]["items"] == 2
    await integration.aclose()


async def test_the_fetch_ledger_row_carries_counts_and_not_headlines(store):
    """`ledger` is never pruned (`docs/contracts/store.md` rule 2). Eight
    fetches a day of a hundred titles each would be the news cycle, twice."""
    integration = briefing_with(RSS)
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    await briefing_module.fetch_handler(integration, integration.probe, store=store)()

    row = store.query("ledger", where={"source": "integration"}, order="id desc")[0]["json"]
    assert row["status"] == "fetched" and row["items"] == 2
    assert "Storm crosses the island" not in str(row)
    await integration.aclose()


async def test_an_unreachable_fetch_is_skipped_and_leaves_the_cache_alone(store):
    """D11 and the plan: "record 'skipped, unreachable' in the ledger instead
    of failing". The cache keeps yesterday's stamp, which is what lets the
    nightly summary call it stale rather than absent."""
    integration = briefing_with(RSS)
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    handler = briefing_module.fetch_handler(integration, integration.probe, store=store)
    await handler()
    before = store.get("state", briefing_module.CACHE_KEY)["json"]

    integration.status.reachable = False
    integration.status.detail = "feed.example is unreachable"
    outcome = await handler()

    assert outcome["status"] == "skipped" and outcome["reason"] == "unreachable"
    assert store.get("state", briefing_module.CACHE_KEY)["json"] == before
    await integration.aclose()


async def test_a_source_that_answers_an_error_contributes_no_headlines(store):
    integration = briefing_with("nope", status=503)
    integration.status.reachable = True
    record = await briefing_module.fetch_handler(
        integration, integration.probe, store=store
    )()
    assert record["ok"] == 0 and record["items"] == []
    await integration.aclose()


async def test_EVERY_REQUEST_THE_INTEGRATION_MAKES_CARRIES_OUR_OWN_USER_AGENT(store):
    """THE HEADER IS LOAD-BEARING, AND THE FIRST PORT DROPPED IT.

    `cbc.ca` stalls the read for httpx's OWN default agent specifically, and
    for no other value tried: measured on both boxes, same URL, same process,
    same stack -- no header set, `ReadTimeout` at 2 s, 5 s and 10 s alike
    (gx10-1) and 10.107 s here; `Reachy/1.0 (briefing cache)` HTTP 200 in
    0.094 s, 23,215 bytes; `curl/8.5.0` and an EMPTY agent both 200. So it is
    not a timeout that is too short and not a missing header -- it is that
    string. Live, the ported probe read `probes 2, failures 2, last_error
    "ReadTimeout:"` against seventeen feeds that answer (gx10-1 root-caused
    it; reproduced here before the fix).

    The arm asserts the agent on the PROBE and on EVERY fetch request, through
    the production handler, because the client is shared and a header set on
    one call site is not set on the other. On the pre-fix tree both sides read
    `python-httpx/<version>` and this test is red.
    """
    seen: list[str | None] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("user-agent"))
        return httpx.Response(200, text=RSS)

    integration = briefing_module.build(
        env(BRIEFING_SOURCES="https://a.example/rss,https://b.example/rss"),
        transport=httpx.MockTransport(handle),
    )
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    await briefing_module.fetch_handler(integration, integration.probe, store=store)()
    await integration.aclose()

    assert len(seen) == 3, seen  # the probe's one, then both sources
    assert set(seen) == {briefing_module.USER_AGENT}
    assert not any((a or "").startswith("python-httpx") for a in seen)


# ==========================================================================
# 3. The scrobble job: consult, then read [D11]
# ==========================================================================


class Mind:
    """The `MindLoop` surface `MusicJobs` uses: a store and a clock."""

    def __init__(self, store, now: float) -> None:
        self.store = store
        self._now = now

    def now(self) -> float:
        return self._now


class Core:
    """A stub Roon core: a queue of readings, one per call."""

    def __init__(self, *readings) -> None:
        self.readings = list(readings)
        self.zones: list[str] = []

    async def __call__(self, zone: str):
        self.zones.append(zone)
        return self.readings.pop(0) if self.readings else None


def playing(title: str, artist: str = "Someone", **extra):
    return {"state": "playing", "title": title, "artist": artist, "zone": "Office", **extra}


def roon_row(store, *, reachable: bool, detail: str = "") -> None:
    store.set("state", briefing_music.ROON_STATE, {"json": {
        "name": "roon", "reachable": reachable, "since": None, "last_error": None,
        "detail": detail, "line": roon_module.UNAVAILABLE_LINE, "family": "roon",
    }}, writer="brain.integrations")


def jobs_for(store, *, now: float = 1_757_000_000.0, source=None, **config):
    return briefing_music.MusicJobs(
        Mind(store, now), briefing_music.MusicConfig(**config) if config else None,
        source=source,
    )


def skips(store) -> list[dict]:
    rows = store.query("ledger", where={"source": briefing_music.LEDGER_SOURCE},
                       order="id asc")
    return [r["json"] for r in rows if r["json"].get("event") == "scrobble_skipped"]


async def test_an_unreachable_core_is_skipped_and_nothing_is_read(store):
    """The consult is first, and it is the whole point: no socket is opened,
    no reading is taken, and the refusal is a written fact."""
    core = Core(playing("Never asked for"))
    roon_row(store, reachable=False, detail="core.lan:9330 is unreachable")
    jobs = jobs_for(store, source=core)

    outcome = await jobs.tick_scrobble()

    assert outcome["status"] == "skipped" and outcome["reason"] == "unreachable"
    assert core.zones == [], "the reader was not called at all"
    row = read_state(store, music_engine.MUSIC_STATE)
    assert row["last_skip"]["detail"] == "core.lan:9330 is unreachable"
    assert skips(store)[0]["reason"] == "unreachable"


async def test_a_core_never_probed_is_unreachable_not_an_error(store):
    outcome = await jobs_for(store).tick_scrobble()
    assert outcome["status"] == "skipped"
    assert outcome["detail"] == "roon has not been probed"


async def test_the_skip_reaches_the_ledger_once_and_the_state_row_every_time(store):
    """`ledger` is never pruned and the job fires 103 times a day. One row per
    *transition*, which is the shape task 12 chose for the status row itself."""
    roon_row(store, reachable=False, detail="down")
    jobs = jobs_for(store, now=1_757_000_000.0)
    for _ in range(4):
        await jobs.tick_scrobble()

    assert len(skips(store)) == 1
    assert read_state(store, music_engine.MUSIC_STATE)["last_check"]["status"] == "skipped"
    assert jobs.counters["skipped:unreachable"] == 4


async def test_a_reachable_core_with_no_transport_says_so(store):
    """The shipped reader. There is no Roon transport in this port, so a
    reachable core still yields "skipped, no transport" -- never silence, and
    never a pretence that nothing was playing."""
    roon_row(store, reachable=True, detail="core.lan:9330 answered")
    jobs = jobs_for(store)
    assert jobs.reader.stubbed is True

    outcome = await jobs.tick_scrobble()

    assert outcome["status"] == "skipped" and outcome["reason"] == "no transport"
    assert roon_module.NOT_BUILT in outcome["detail"]


async def test_a_reachable_core_that_is_playing_is_scrobbled(store):
    roon_row(store, reachable=True)
    core = Core(playing("Blue in Green", "Miles Davis"))
    jobs = jobs_for(store, source=core)

    outcome = await jobs.tick_scrobble()

    assert outcome["status"] == "scrobbled"
    assert roon_module.ZONE_DEFAULT == "Office"  # s22
    assert core.zones == ["Office"]
    rows = store.query("ledger", where={"source": briefing_music.LEDGER_SOURCE},
                       order="id asc")
    logged = [r["json"] for r in rows if r["json"]["event"] == "scrobble"]
    assert logged[0]["title"] == "Blue in Green" and "at" in logged[0]


async def test_the_same_track_on_the_next_fire_writes_nothing(store):
    """s22's "log on change only", through the job."""
    roon_row(store, reachable=True)
    core = Core(playing("A"), playing("A"), playing("B"))
    jobs = jobs_for(store, source=core)

    states = [(await jobs.tick_scrobble())["status"] for _ in range(3)]

    assert states == ["scrobbled", "no change", "scrobbled"]
    assert jobs.counters == {"scrobbled": 2, "no change": 1}


async def test_a_reader_that_raises_is_a_skip_and_not_a_failed_job(store):
    """s22: "any error -> None -> nothing logged, exit 0", with the error now
    recorded instead of swallowed (D11)."""

    async def broken(zone):
        raise OSError("connection reset")

    roon_row(store, reachable=True)
    outcome = await jobs_for(store, source=broken).tick_scrobble()
    assert outcome["status"] == "skipped" and outcome["reason"] == "no transport"
    assert "connection reset" in outcome["detail"]


async def test_the_zone_knob_is_s22s_music_zone(store):
    roon_row(store, reachable=True)
    core = Core(playing("A"))
    jobs = briefing_music.MusicJobs(
        Mind(store, 1_757_000_000.0),
        briefing_music.MusicConfig.from_env({"MUSIC_ZONE": "Kitchen"}),
        source=core,
    )
    await jobs.tick_scrobble()
    assert core.zones == ["Kitchen"]


async def test_the_knob_can_turn_the_scrobbler_off(store):
    roon_row(store, reachable=True)
    core = Core(playing("A"))
    jobs = jobs_for(store, source=core, scrobble=False)
    assert (await jobs.tick_scrobble())["status"] == "off"
    assert core.zones == []
    assert briefing_music.MusicConfig.from_env({"BRAIN_MIND_SCROBBLE": "0"}).scrobble is False
    assert briefing_music.MusicConfig.from_env({}).scrobble is True


# ==========================================================================
# 4. The job on a real scheduler
# ==========================================================================


async def test_the_scrobble_job_registers_with_s22s_cadence(store):
    """s1.1 / `jobs.yaml:46-50`: `music-scrobble`, `*/10 6-23`, misfire skip."""
    time = FakeTime(at("2026-09-07 09:00"))
    sched = build_scheduler(store=store, rewarm=noop, time=time)
    mind = Mind(store, 1_757_000_000.0)

    registered = briefing_music.register_jobs(sched, mind)

    assert registered == [briefing_music.SCROBBLE_JOB]
    spec = sched.spec(briefing_music.SCROBBLE_JOB)
    assert spec.cron == "*/10 6-23 * * *" and spec.misfire == "skip"
    assert spec.quiet is True
    assert spec.wall_cap_s == briefing_music.SCROBBLE_WALL_CAP_S
    assert sched.next_fire(briefing_music.SCROBBLE_JOB) == at("2026-09-07 09:10")
    assert store.get("jobs", briefing_music.SCROBBLE_JOB)["schedule"] == spec.cron
    # Not ambient: the scrobble makes no model call, so 6.1's yield rule has
    # nothing to protect and holding it would only lose readings.
    assert briefing_music.SCROBBLE_JOB not in sched.ambient


async def test_the_job_fires_through_the_scheduler_and_records(store):
    time = FakeTime(at("2026-09-07 09:00"))
    sched = build_scheduler(store=store, rewarm=noop, time=time)
    roon_row(store, reachable=True)
    mind = Mind(store, 1_757_000_000.0)
    mind.music = briefing_music.MusicJobs(mind, source=Core(playing("A", "X")))
    briefing_music.register_jobs(sched, mind)

    await sched.run_job(briefing_music.SCROBBLE_JOB)

    assert store.get("jobs", briefing_music.SCROBBLE_JOB)["last_status"] == "success"
    assert read_state(store, music_engine.MUSIC_STATE)["last"]["title"] == "A"


async def test_the_scrobble_job_is_not_in_the_integration_supervisors_list(store):
    """The division of labour: the briefing fetch is the integration's job, the
    scrobble is the mind loop's. Neither registers the other's."""
    time = FakeTime(at("2026-09-07 09:00"))
    sched = build_scheduler(store=store, rewarm=noop, time=time)
    supervisor = build_integrations(
        registry=ToolRegistry(), store=store, env=env(), clock=time.now
    )
    armed = supervisor.attach(sched)
    assert armed == [job_name("home_assistant"), job_name("roon"),
                     job_name("briefing"), "briefing_fetch", "briefing_summarize"]
    assert briefing_music.SCROBBLE_JOB not in armed


# ==========================================================================
# 5. Fetch to summary, end to end, against the stubs
# ==========================================================================


async def test_a_stub_feed_becomes_the_nights_summary(store):
    """The whole Part D path with no network and no model: the fetch writes
    the cache from a stubbed feed, and the nightly faculty summarises it on a
    stubbed gateway with the headlines in the prompt."""
    from datetime import date

    from mind.nightly import Digest as Context

    from mind import briefing as briefing_engine

    integration = briefing_with(RSS)
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    await briefing_module.fetch_handler(integration, integration.probe, store=store)()
    await integration.aclose()

    class Gateway:
        def __init__(self):
            self.messages = None

        def complete(self, messages, **kw):
            self.messages = messages
            return "It was a stormy day.\n\n## Highlights\n\nThe storm crossed."

    gateway = Gateway()
    day = date(2026, 9, 6)
    outcome = briefing_engine.nightly(
        store, Context(target_date=day, gateway=gateway), day
    )

    assert outcome["status"] == "summarised" and outcome["items"] == 2
    assert "Storm crosses the island" in gateway.messages[1]["content"]
    assert read_state(store, briefing_engine.BRIEFING_STATE)["today"].startswith("It was")


async def test_an_unreachable_night_is_no_news_today(store):
    """This box, today: no `BRIEFING_SOURCES`, so the fetch skips and the night
    writes the honest line. The live status of Part D on `gx10-1`."""
    from datetime import date

    from mind.nightly import Digest as Context

    from mind import briefing as briefing_engine

    integration = briefing_module.build(env())
    outcome = await briefing_module.fetch_handler(
        integration, integration.probe, store=store
    )()
    assert outcome == {"job": "briefing_fetch", "status": "skipped",
                       "reason": "no sources configured"}

    day = date(2026, 9, 6)
    night = briefing_engine.nightly(store, Context(target_date=day), day)
    assert night["status"] == "no news"
    assert read_state(store, briefing_engine.BRIEFING_STATE)["today"] == "no news today"

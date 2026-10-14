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
    #: RULED BY RYAN 2026-10-14T17:14Z, DECISION 72: "the top 5 from each
    #: source would be fine. Keep reddit feeds." This read 20 until then, and
    #: the figure is pinned to HIS number rather than to the constant alone --
    #: `== ITEMS_PER_SOURCE` on its own would follow any future edit silently,
    #: which is what a pin exists not to do.
    assert len(rows) == briefing_module.ITEMS_PER_SOURCE == 5
    assert len(rows[0]["title"]) == briefing_module.TITLE_CHARS
    #: AND THE CONSEQUENCE HIS RULING BUYS, asserted here because it is the
    #: whole reason the number moved: eighteen sources at five apiece cannot
    #: reach `MAX_ITEMS`, so the fetch-order truncation can no longer decide
    #: which sources appear. At twenty it was 360 against 100 and eight
    #: sources contributed nothing (results 175 section 3).
    assert 18 * briefing_module.ITEMS_PER_SOURCE <= briefing_module.MAX_ITEMS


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
# ==========================================================================
# TASK 175: the briefing's own request rate [step 2, 2b and 4]
#
# MEASURED FIRST (results 175 section 2, gx10-2 2026-10-14T17:02-17:04Z, with
# this module's own client): `www.reddit.com` allows ONE request per 60-second
# window per HOST -- `x-ratelimit-remaining` reads 0.0 after a single request,
# a second request 0.7 s later to a DIFFERENT PATH is 429, and `Retry-After`
# is ABSENT on every reading including the 429. The brief's first remedy was
# keyed on `Retry-After` alone and could never have fired here.
#
# NO TEST BELOW SLEEPS. The handler takes `monotonic` and `sleep` separately
# from `clock` (a wall clock aged against a monotonic gate is silently inert,
# 139.3), so these drive a fake clock the handler's own waits advance.
# ==========================================================================


class FakeDurations:
    """A monotonic clock and a sleep that only this test advances.

    `sleep` ADVANCES the clock rather than waiting, so a wait the handler
    believes it took is observable as elapsed time without a real second
    passing -- and the handler's own `elapsed()` reads it back, which is what
    makes the wall-cap branch reachable in a test at all.
    """

    def __init__(self) -> None:
        self.t = 1000.0
        self.slept: list[float] = []

    def monotonic(self) -> float:
        return self.t

    async def sleep(self, seconds: float) -> None:
        self.slept.append(round(seconds, 3))
        self.t += seconds


def paced_briefing(handle, *, sources: str):
    return briefing_module.build(
        env(BRIEFING_SOURCES=sources), transport=httpx.MockTransport(handle)
    )


async def drive_paced(integration, store, clock, *, seen: list[str] | None = None):
    """Probe, then fetch -- the production order, and the reason it matters.

    `fetch_handler` CONSULTS reachability before fetching (its own docstring:
    a job that fetches anyway and fails says `error` every three hours for a
    house with no feed configured), so an unprobed integration returns the
    "skipped, unreachable" record and none of the pacing runs. Without this
    the fixtures below assert against a record with no `sources` key at all --
    which is how they first failed, and it was the right failure.

    The probe GETs the FIRST source, so `seen` is cleared afterwards: that
    request is the consult's, not the loop's.
    """
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    if seen is not None:
        seen.clear()
    return await briefing_module.fetch_handler(
        integration, integration.probe, store=store,
        monotonic=clock.monotonic, sleep=clock.sleep)()


ONE_ITEM = "<rss><item><title>A headline</title></item></rss>"


async def test_a_200_SAYING_THE_ALLOWANCE_IS_SPENT_PACES_THE_NEXT_REQUEST(store):
    """THE FIX, AND IT NEEDS NO 429 AT ALL.

    On the live row position 7 answered **200** carrying `remaining 0.0` and
    `reset 43`; positions 8-10 then failed. So the successful response already
    said the next request must wait, and waiting only on a 429 would spend a
    failed request to learn it. This asserts the loop reads the 200.
    """
    clock = FakeDurations()
    _seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        _seen.append(str(request.url))
        return httpx.Response(200, text=ONE_ITEM, headers={
            "x-ratelimit-remaining": "0.0", "x-ratelimit-reset": "43"})

    integration = paced_briefing(handle, sources=(
        "https://one.example/a.rss, https://one.example/b.rss"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert len(_seen) == 2, "both sources were still fetched"
    #: 43 s stated + HOST_GAP_MARGIN_S, because the reset counts down in whole
    #: seconds to a boundary and waking exactly on it races the boundary.
    assert clock.slept == [43.0 + briefing_module.HOST_GAP_MARGIN_S]
    rows = record["sources"]
    assert rows[0].get("waited_s") is None, "the FIRST request waits for nothing"
    assert rows[1]["waited_s"] == 46.0
    #: the headers are on the row now, which they were not before 175
    assert rows[0]["ratelimit_remaining"] == "0.0"
    assert rows[0]["ratelimit_reset"] == "43"
    assert "retry_after" not in rows[0], "absent, so not recorded as a blank"
    await integration.aclose()


async def test_a_429_IS_RETRIED_ONCE_and_the_row_says_so(store):
    """A 429 on the second request to a host, 200 on the retry.

    The brief's fixture, with its remedy corrected: the wait comes from
    `x-ratelimit-reset`, because this host never sends `Retry-After`.
    """
    clock = FakeDurations()
    _seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        _seen.append(str(request.url))
        #: 429 the first time b.rss is asked, 200 on the retry
        if str(request.url).endswith("b.rss") and _seen.count(str(request.url)) == 1:
            return httpx.Response(429, text="", headers={"x-ratelimit-reset": "17"})
        return httpx.Response(200, text=ONE_ITEM)

    integration = paced_briefing(handle, sources=(
        "https://one.example/a.rss, https://one.example/b.rss"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert len(_seen) == 3, "a.rss once, b.rss twice"
    assert clock.slept == [17.0 + briefing_module.HOST_GAP_MARGIN_S]
    row = record["sources"][1]
    assert row["status"] == 200 and row["ok"] is True
    assert row["retried"] is True
    assert row["waited_s"] == 20.0
    await integration.aclose()


async def test_a_host_that_429s_FOR_EVER_is_retried_once_and_then_recorded(store):
    """The other half of the brief's fixture: one retry, not a loop.

    `MAX_RETRIES_PER_SOURCE` is 1 because a second cannot help a per-window
    allowance -- and a test that only drove the recovering case could not tell
    one retry from five.
    """
    clock = FakeDurations()
    _seen: list[str] = []
    _probed: list[bool] = []

    def handle(request: httpx.Request) -> httpx.Response:
        #: THE PROBE MUST SUCCEED OR NOTHING IS FETCHED AT ALL. `fetch_handler`
        #: consults reachability first, so a host that 429s from the very
        #: first byte is recorded "skipped, unreachable" and the retry branch
        #: this test is about never runs -- which is how it first failed, and
        #: is itself the consult working. The probe's call is the one before
        #: `_seen` is cleared, so it is `_seen`-invisible by construction.
        if not _seen and not _probed:
            _probed.append(True)
            return httpx.Response(200, text=ONE_ITEM)
        _seen.append(str(request.url))
        return httpx.Response(429, text="", headers={"x-ratelimit-reset": "11"})

    integration = paced_briefing(handle, sources="https://one.example/a.rss")
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert len(_seen) == 2, "the first request and exactly ONE retry"
    row = record["sources"][0]
    assert row["ok"] is False and row["status"] == 429
    assert row["retried"] is True
    assert record["ok"] == 0
    await integration.aclose()


async def test_a_WAIT_THAT_WOULD_CROSS_THE_WALL_CAP_IS_A_RECORDED_SKIP(store):
    """THE BRANCH THAT KEEPS THE FIX FROM BEING WORSE THAN THE FAULT.

    `scheduler.py:389` CANCELS this handler at `FETCH_WALL_CAP_S`
    (`supervisor.py:301` passes it), so a loop that waits past the cap does not
    get a truncated row -- the job is cancelled and NOTHING is written, leaving
    the previous fetch in `state.briefing.cache`. Pacing four reddit feeds at
    60 s is 180 s, so at the old 120 s cap a naive implementation would have
    lost the whole briefing every three hours.

    Driven by a host that asks for a wait longer than the whole budget, so the
    branch is reached deterministically rather than by arranging eighteen
    sources. The row says `skipped: wall_cap` -- a recorded skip, never a
    silent absence.
    """
    clock = FakeDurations()
    _seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        _seen.append(str(request.url))
        return httpx.Response(200, text=ONE_ITEM, headers={
            #: capped by RETRY_WAIT_CAP_S, and still larger than what is left
            "x-ratelimit-remaining": "0", "x-ratelimit-reset": "100000"})

    #: SIX sources on ONE host, because the branch is about the budget
    #: ACCUMULATING, not about one enormous wait: `RETRY_WAIT_CAP_S` caps any
    #: single wait at 70 s, which on its own always fits inside the 280 s
    #: deadline. (That is how this test first failed, and the failure was the
    #: honest one -- it proved the hostile-header cap works before it proved
    #: the budget does.) Five waits of 70 s reach exactly 280; the sixth
    #: would cross it.
    integration = paced_briefing(handle, sources=", ".join(
        f"https://one.example/{n}.rss" for n in "abcdef"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert len(_seen) >= 1
    rows = record["sources"]
    skipped = [r for r in rows if r.get("skipped") == "wall_cap"]
    assert skipped, f"no wall_cap skip recorded in {rows}"
    assert skipped[0]["ok"] is False and skipped[0]["items"] == 0
    assert skipped[0]["would_wait_s"] > 0
    #: AND THE ROW STILL LANDED, which is the whole point of skipping
    assert store.get("state", briefing_module.CACHE_KEY) is not None
    await integration.aclose()


async def test_FIVE_PER_SOURCE_MEANS_EVERY_SOURCE_REACHES_THE_SUMMARY(store):
    """DECISION 72's consequence, asserted end to end through the handler.

    Ryan, 2026-10-14T17:14Z: "the top 5 from each source would be fine. Keep
    reddit feeds." Before it, `ITEMS_PER_SOURCE` was 20 and `MAX_ITEMS` 100
    truncated in FETCH ORDER, so on the 16:17:03.736Z fire eight of eighteen
    sources contributed 0. This drives three sources of twenty items each and
    asserts all three are present with five apiece -- the reverse-apply in
    results 175 shows the third contributing nothing at the old constant.
    """
    clock = FakeDurations()
    _seen: list[str] = []
    body = "<rss>" + "".join(
        f"<item><title>headline {i}</title></item>" for i in range(20)) + "</rss>"

    def handle(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        return httpx.Response(200, text=body.replace("headline", f"{host} headline"))

    integration = paced_briefing(handle, sources=(
        "https://a.example/rss, https://b.example/rss, https://c.example/rss"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    titles = [i["title"] for i in record["items"]]
    assert len(titles) == 3 * briefing_module.ITEMS_PER_SOURCE == 15
    for host in ("a.example", "b.example", "c.example"):
        share = [t for t in titles if t.startswith(host)]
        assert len(share) == briefing_module.ITEMS_PER_SOURCE, (
            f"{host} contributed {len(share)}, not five -- at the old 20 the "
            "third source was truncated away entirely")
    #: and the per-source share differs by at most one, by construction
    shares = [len([t for t in titles if t.startswith(h)])
              for h in ("a.example", "b.example", "c.example")]
    assert max(shares) - min(shares) <= 1
    await integration.aclose()


async def test_an_UNPACED_HOST_IS_NEVER_WAITED_FOR(store):
    """NO BLANKET GAP, and this is the test that would catch one.

    Seventeen of eighteen sources never throttle us. A fixed per-host gap
    would cost minutes for nothing, so the loop waits only for a host that has
    SAID it is out of allowance. A host that says nothing is fetched at once.
    """
    clock = FakeDurations()
    _seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=ONE_ITEM)   # no rate headers at all

    integration = paced_briefing(handle, sources=(
        "https://a.example/rss, https://a.example/two.rss, https://b.example/rss"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert clock.slept == [], "a silent host must not be paced"
    assert all(r.get("waited_s") is None for r in record["sources"])
    assert record["ok"] == 3
    await integration.aclose()


async def test_an_HTTP_DATE_RETRY_AFTER_IS_TREATED_AS_ABSENT(store):
    """The seconds form only, by the brief's rule -- and for a reason.

    Parsing an HTTP-date here would age the host's clock against ours, and a
    quantity aged across two clock domains is silently inert (139.3). With the
    date form unparseable the loop falls through to `x-ratelimit-reset`, which
    is what this asserts: 9 s, not the date.
    """
    clock = FakeDurations()
    _seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=ONE_ITEM, headers={
            "retry-after": "Wed, 14 Oct 2026 18:00:00 GMT",
            "x-ratelimit-remaining": "0", "x-ratelimit-reset": "9"})

    integration = paced_briefing(handle, sources=(
        "https://one.example/a.rss, https://one.example/b.rss"))
    record = await drive_paced(integration, store, clock, seen=_seen)

    assert clock.slept == [9.0 + briefing_module.HOST_GAP_MARGIN_S]
    #: recorded verbatim on the row even though it was not acted on, so a
    #: reader can tell "sent a date" from "sent nothing"
    assert record["sources"][0]["retry_after"].endswith("GMT")
    await integration.aclose()


async def test_the_SECONDS_PARSERS_refuse_what_they_cannot_use():
    """Driven directly, including the inputs that must return None.

    A parser is shown an input it must reject before it is trusted.
    """
    date = httpx.Headers({"retry-after": "Wed, 14 Oct 2026 18:00:00 GMT"})
    assert briefing_module._retry_after_s(date) is None
    assert briefing_module._retry_after_s(httpx.Headers({})) is None
    assert briefing_module._retry_after_s(httpx.Headers({"retry-after": "12"})) == 12.0
    assert briefing_module._retry_after_s(httpx.Headers({"retry-after": "-5"})) is None

    assert briefing_module._ratelimit_reset_s(httpx.Headers({})) is None
    assert briefing_module._ratelimit_reset_s(
        httpx.Headers({"x-ratelimit-reset": "43"})) == 43.0

    #: `_out_of_allowance` has TWO signals and both are driven, including the
    #: 200-that-says-zero which is the one the production fix turns on
    assert briefing_module._out_of_allowance(httpx.Headers({}), 429) is True
    assert briefing_module._out_of_allowance(
        httpx.Headers({"x-ratelimit-remaining": "0.0"}), 200) is True
    assert briefing_module._out_of_allowance(
        httpx.Headers({"x-ratelimit-remaining": "7"}), 200) is False
    assert briefing_module._out_of_allowance(httpx.Headers({}), 200) is False

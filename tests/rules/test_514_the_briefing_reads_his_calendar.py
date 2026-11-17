"""Brief 514: the briefing reads his calendar (decision 192).

RRRobot read iCal URLs and needed no API key; the new briefing had weather and
RSS only. This is the third source kind, `ical`, in `BRIEFING_SOURCES`' own
entry form: `ical:<name>=<url>` for one of his own calendars and
`ical:public:<name>=<url>` for a public listing.

**A CALENDAR URL IS A SECRET.** Every URL here is under `calendar.invalid` (a
reserved name that never resolves) and every feed is an in-repo fixture served
by `httpx.MockTransport`; no test touches a network or a real calendar. The
leak arm asserts the path and the query of each calendar URL appear in no log
line (httpx's own request line included), no ledger or state row and no
`/health` body.
"""

from __future__ import annotations

import datetime as _dt
import json
import logging
import pathlib

import httpx
import pytest
from brain.integrations import briefing as briefing_module
from brain.integrations import build_integrations, ical
from brain.integrations.base import IntegrationRunner
from brain.integrations.secrets import IntegrationEnv
from brain.store import Store
from brain.store.boundary import robot_zone, service_day
from brain.tools import ToolRegistry

pytestmark = pytest.mark.asyncio

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures" / "ical"
OWN_ICS = (FIXTURES / "own.ics").read_text()
#: Served with CRLF line ends, the RFC 5545 form, so folding is unfolded off
#: the wire shape and not only off the checked-out LF file.
PUBLIC_ICS = (FIXTURES / "public.ics").read_text().replace("\n", "\r\n")

#: 08:00 in Victoria on the robot's day the fixtures are written around.
NOW = _dt.datetime(2026, 11, 17, 16, 0, tzinfo=_dt.UTC)
TZ = robot_zone()
DAY0 = service_day(NOW, TZ)
DAY1 = DAY0 + _dt.timedelta(days=1)

#: Obviously fake, and each carries a path and a query that must never be seen.
OWN_URL = "https://calendar.invalid/private-0wnsecretpath/basic.ics?key=ownquerytoken"
PUBLIC_URL = "https://calendar.invalid/pub-listingsecretpath/x.ics?k=pubquerytoken"
DENIED_URL = "https://calendar.invalid/den1edsecretpath/x.ics?k=deniedquerytoken"
DOWN_URL = "https://calendar.invalid/d0wnsecretpath/x.ics?k=downquerytoken"
FEED_URL = "https://feed.invalid/rss"
SECRETS = ("private-0wnsecretpath", "ownquerytoken", "pub-listingsecretpath",
           "pubquerytoken", "den1edsecretpath", "deniedquerytoken",
           "d0wnsecretpath", "downquerytoken", "basic.ics", "x.ics")

RSS = ("<rss><channel><item><title>Storm crosses the island</title></item>"
       "</channel></rss>")


def at(when: _dt.datetime = NOW):
    return lambda: when


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def env(sources: str) -> IntegrationEnv:
    return IntegrationEnv({"BRIEFING_SOURCES": sources}, path="(test)", exists=True,
                          mode=0o600)


def handler(request: httpx.Request) -> httpx.Response:
    url = str(request.url)
    if url == OWN_URL:
        return httpx.Response(200, text=OWN_ICS)
    if url == PUBLIC_URL:
        return httpx.Response(200, content=PUBLIC_ICS.encode("utf-8"))
    if url == DENIED_URL:
        return httpx.Response(403, text=f"forbidden: {url}")
    if url == DOWN_URL:
        raise httpx.ConnectError(f"cannot reach {url}", request=request)
    if url == FEED_URL:
        return httpx.Response(200, text=RSS)
    return httpx.Response(404)


def window():
    return ical.window(NOW, TZ)


def events_of(text: str, name: str = "household", public: bool = False):
    start, end = window()
    return ical.parse_events(text, calendar=name, public=public, start=start, end=end,
                             tz=TZ)


def by_title(events):
    return {e["title"]: e for e in events}


# ==========================================================================
# 1. The parser: the robot's day, recurrences, all-day, his timezone
# ==========================================================================


async def test_a_timed_event_lands_on_its_robot_day_at_his_local_time():
    ev = by_title(events_of(OWN_ICS))["Dentist"]
    assert ev["day"] == DAY0.isoformat()
    assert ev["all_day"] is False
    assert ev["time"] == "9:30 AM"
    assert ev["location"] == "Fort St"


async def test_an_all_day_event_lands_on_its_own_date():
    ev = by_title(events_of(OWN_ICS))["Recycling day"]
    assert ev["day"] == DAY1.isoformat()
    assert ev["all_day"] is True and ev["time"] is None


async def test_a_weekly_recurrence_lands_on_the_right_day_at_its_own_wall_clock():
    """DTSTART is a Wednesday in October; the occurrence on the robot's next
    day keeps its 6:30 PM wall clock in the event's zone, whatever offset the
    zone database gives November (expanded in local time, never by adding
    7 x 24 h to an instant)."""
    ev = by_title(events_of(OWN_ICS))["Band practice"]
    assert ev["day"] == DAY1.isoformat()
    assert ev["time"] == "6:30 PM"
    expected = _dt.datetime.combine(DAY1, _dt.time(18, 30), tzinfo=TZ)
    assert ev["start"] == expected.astimezone(_dt.UTC).isoformat().replace("+00:00", "Z")


async def test_an_exdate_removes_and_a_recurrence_id_overrides_one_occurrence():
    found = events_of(OWN_ICS)
    titles = [e["title"] for e in found]
    #: the Tuesday occurrence is moved to 8 PM and renamed; the Wednesday one
    #: is an EXDATE and is gone.
    assert titles.count("Climbing") == 0
    late = by_title(found)["Climbing (late start)"]
    assert late["day"] == DAY0.isoformat() and late["time"] == "8:00 PM"


async def test_count_monthly_byday_and_until_are_honoured():
    found = events_of(OWN_ICS)
    pills = [e for e in found if e["title"] == "Antibiotics"]
    #: COUNT=3 from the 15th: the 15th, 16th and 17th; only the 17th is in the
    #: window, and there is no 18th.
    assert [e["day"] for e in pills] == [DAY0.isoformat()]
    assert by_title(found)["Book club"]["day"] == DAY0.isoformat()  # 3rd Tuesday
    assert "Ended class" not in by_title(found)
    assert "Cancelled call" not in by_title(found)
    assert "Far away" not in by_title(found)


async def test_an_event_after_midnight_belongs_to_the_robots_day_before():
    """The robot's day runs 04:00 to 04:00 (`store/boundary.py`); a UTC
    DTSTART of 09:30Z on the 18th is the small hours of the 18th in Victoria
    (the offset is the zone database's, read here, not typed)."""
    ev = by_title(events_of(OWN_ICS))["Late show"]
    local = _dt.datetime(2026, 11, 18, 9, 30, tzinfo=_dt.UTC).astimezone(TZ)
    assert local.hour < 4, "the fixture is meant to sit before the 04:00 boundary"
    assert ev["day"] == DAY0.isoformat()
    assert ev["time"] == local.strftime("%I:%M %p").lstrip("0")


async def test_folding_windows_zone_names_and_fetched_text_are_data():
    found = by_title(events_of(PUBLIC_ICS, "sidney-bia", True))
    assert "Sidney farmers market" in found
    lunch = found["Lunch & learn, downtown"]
    assert lunch["time"] == "12:00 PM" and lunch["day"] == DAY1.isoformat()
    for title in found:
        assert "`" not in title and not title.startswith(("#", ">", "-", "*"))
        assert "<" not in title


# ==========================================================================
# 2. The configuration: an entry of its own, the URL never on a repr
# ==========================================================================


async def test_the_entry_form_name_and_url_and_the_url_is_never_on_a_repr():
    entries = briefing_module.split_sources(
        f"{FEED_URL},weather:s0000775,ical:household={OWN_URL},"
        "ical:public:sidney-bia=webcal://calendar.invalid/w3bcalsecret/y.ics,"
        "ical:bad name=https://calendar.invalid/a.ics,ical:nourl=ftp://calendar.invalid/b")
    cals = briefing_module.calendar_sources(entries)
    assert [(c.name, c.public) for c in cals] == [("household", False), ("sidney-bia", True)]
    assert cals[1].url.startswith("https://")  # webcal is fetched over https
    for cal in cals:
        assert "secret" not in repr(cal) and "invalid" not in repr(cal)
    urls, weather = briefing_module.partition_sources(entries)
    assert urls == (FEED_URL,) and weather == ("s0000775",)
    #: a malformed calendar entry is counted by scheme only, never echoed
    assert briefing_module.unknown_sources(entries) == ("ical:", "ical:")


# ==========================================================================
# 3. The fetch: two groups, a 403 leaves the briefing whole, nothing leaks
# ==========================================================================


def sources_line(*cal_entries: str, feed: bool = True) -> str:
    return ",".join(([FEED_URL] if feed else []) + list(cal_entries))


async def run_fetch(store, sources: str, registry=None):
    integration = briefing_module.build(env(sources),
                                        transport=httpx.MockTransport(handler))
    await IntegrationRunner(integration, registry=ToolRegistry(), store=store).probe_once()
    record = await briefing_module.fetch_handler(
        integration, integration.probe, store=store, clock=at(), registry=registry)()
    await integration.aclose()
    return record


def seed_summary(store) -> None:
    store.set("state", briefing_module.SUMMARY_KEY,
              {"json": {"for_date": DAY0.isoformat(),
                        "at": NOW.isoformat().replace("+00:00", "Z"),
                        "no_news": False, "stories": ["A storm crosses the island."],
                        "text": "A storm."}},
              writer="brain.integrations")


async def read_tool(store) -> dict:
    tool = briefing_module.build_tools(store, clock=at())[0]
    return await tool.executor({}, None)


async def test_two_calendars_render_in_two_groups_his_own_first(store):
    await run_fetch(store, sources_line(f"ical:public:sidney-bia={PUBLIC_URL}",
                                        f"ical:household={OWN_URL}"))
    seed_summary(store)
    answer = await read_tool(store)
    text = answer["calendar"]
    own_at = text.index("household (his own calendar)")
    public_at = text.index("sidney-bia (a public listing, not his plans)")
    assert own_at < public_at, "his own calendar comes first"
    own_block, public_block = text[own_at:public_at], text[public_at:]
    assert "today 9:30 AM: Dentist (Fort St)" in own_block
    assert "tomorrow (all day): Recycling day" in own_block
    assert "tomorrow 6:30 PM: Band practice" in own_block
    assert "Sidney farmers market" not in own_block
    assert "today (all day): Sidney farmers market" in public_block
    assert "Dentist" not in public_block
    #: fenced as data: one guard sentence and one fence, no forged heading
    assert text.count("```") == 2
    body = text.split("```")[1]
    assert not any(line.lstrip().startswith("#") for line in body.splitlines())
    assert answer["stories"] == ["A storm crosses the island."]


async def test_A_403_LEAVES_THE_BRIEFING_WHOLE_AND_SAYS_SO_IN_ITS_ROW(store):
    record = await run_fetch(store, sources_line(f"ical:work={DENIED_URL}",
                                                 f"ical:household={OWN_URL}"))
    rows = {r["source"]: r for r in record["sources"]}
    assert rows["ical:work"]["ok"] is False and rows["ical:work"]["status"] == 403
    assert rows["ical:household"]["ok"] is True
    assert [i["title"] for i in record["items"]] == ["Storm crosses the island"]
    assert any(e["title"] == "Dentist" for e in record["events"])
    ledger = store.query("ledger", where={"source": "integration"}, order="id desc")[0]["json"]
    assert ledger["status"] == "fetched"
    per = {e["host"]: e for e in ledger["per_source"]}
    assert per["ical:work"]["kind"] == "ical" and per["ical:work"]["ok"] is False
    seed_summary(store)
    text = (await read_tool(store))["calendar"]
    assert "work (his own calendar)" in text and "could not be read" in text
    assert "Dentist" in text


async def test_a_calendar_only_configuration_is_fetched_not_skipped(store):
    record = await run_fetch(store, f"ical:household={OWN_URL}")
    assert record.get("status") != "skipped"
    assert any(e["title"] == "Dentist" for e in record["events"])


async def test_NO_ROW_LOG_LINE_OR_HEALTH_BODY_CARRIES_A_CALENDAR_PATH_OR_QUERY(
        store, caplog):
    registry = ToolRegistry()
    sources = sources_line(f"ical:household={OWN_URL}",
                           f"ical:public:sidney-bia={PUBLIC_URL}",
                           f"ical:work={DENIED_URL}", f"ical:away={DOWN_URL}")
    with caplog.at_level(logging.DEBUG):
        supervisor = build_integrations(
            registry=registry, store=store, env=env(sources),
            transport=httpx.MockTransport(handler), clock=at(), only=("briefing",))
        integration = supervisor.runner("briefing").integration
        await supervisor.runner("briefing").probe_once()
        record = await briefing_module.fetch_handler(
            integration, integration.probe, store=store, clock=at(),
            registry=registry)()
        health = json.dumps(supervisor.health(), default=str)
        await integration.aclose()

    #: the fetch really asked every calendar (so the silence is not vacuous)
    rows = {r["source"]: r for r in record["sources"]}
    assert rows["ical:away"]["ok"] is False and rows["ical:away"]["error"] == "ConnectError"
    assert any("HTTP Request" in r.getMessage() for r in caplog.records), \
        "httpx's own request line was logged and must be the redacted one"

    logged = caplog.text
    ledger = json.dumps([r["json"] for r in store.query("ledger")], default=str)
    cache = json.dumps(store.get("state", briefing_module.CACHE_KEY)["json"])
    for secret in SECRETS:
        assert secret not in logged, f"a log line carries {secret!r}"
        assert secret not in ledger, f"a ledger row carries {secret!r}"
        assert secret not in cache, f"the cache row carries {secret!r}"
        assert secret not in health, f"/health carries {secret!r}"

    #: /health shows the calendars by count, never an event's name
    cal = json.loads(health)["briefing"]["calendars"]
    assert cal["configured"] == 4 and cal["ok"] == 2
    assert cal["events"] > 0 and cal["fetched_at"]
    assert "Dentist" not in health


# ==========================================================================
# 4. BRIEF 517: the calendar answers on its own freshness, whatever the news
# ==========================================================================


def seed_summary_at(store, when: _dt.datetime) -> None:
    store.set("state", briefing_module.SUMMARY_KEY,
              {"json": {"for_date": service_day(when, TZ).isoformat(),
                        "at": when.isoformat().replace("+00:00", "Z"),
                        "no_news": False, "stories": ["A storm crosses the island."],
                        "text": "A storm."}},
              writer="brain.integrations")


async def test_517_WITH_THE_NEWS_STALE_AND_THE_CALENDAR_FRESH_THE_CALENDAR_IS_READ(store):
    """514 put the calendar inside `briefing_read`, registered only while the
    news summary is fresh: a stale news day withdrew the only way to ask what
    is on his calendar. One stale source never withholds another."""
    await run_fetch(store, sources_line(f"ical:household={OWN_URL}"))
    seed_summary_at(store, NOW - _dt.timedelta(hours=9))  # the news is stale
    assert briefing_module.summary_state(store, now=at())["fresh"] is False

    registry = ToolRegistry()
    assert briefing_module.apply_family(registry, store, clock=at()) is True
    assert briefing_module.TOOL_NAME in registry.names()
    result = await registry.execute(briefing_module.TOOL_NAME, "{}")
    payload = result.result if isinstance(result.result, dict) else json.loads(result.result)
    assert "today 9:30 AM: Dentist (Fort St)" in payload["calendar"]
    assert payload["calendar_stale"] is False
    assert payload["stale"] is True, "the news still says it is old"


async def test_517_with_no_news_row_at_all_the_calendar_is_still_read(store):
    await run_fetch(store, f"ical:household={OWN_URL}")
    registry = ToolRegistry()
    assert briefing_module.apply_family(registry, store, clock=at()) is True
    payload = await read_tool(store)
    assert "Dentist" in payload["calendar"] and payload["calendar_stale"] is False


async def test_517_WITH_THE_CALENDAR_STALE_IT_SAYS_SO_AND_THE_NEWS_IS_STILL_READ(store):
    await run_fetch(store, sources_line(f"ical:household={OWN_URL}"))
    later = NOW + _dt.timedelta(hours=8)
    seed_summary_at(store, later)  # the news is fresh at `later`
    registry = ToolRegistry()
    assert briefing_module.apply_family(registry, store, clock=at(later)) is True
    tool = briefing_module.build_tools(store, clock=at(later))[0]
    payload = await tool.executor({}, None)
    assert payload["ok"] is True and payload["stale"] is False
    assert payload["stories"] == ["A storm crosses the island."]
    assert payload["calendar_stale"] is True
    assert payload["calendar_age_hours"] == 8.0
    assert "8.0 h old" in payload["calendar"], payload["calendar"]


async def test_517_no_calendar_configured_and_the_news_stale_is_still_withdrawn(store):
    await run_fetch(store, sources_line())
    seed_summary_at(store, NOW - _dt.timedelta(hours=9))
    registry = ToolRegistry()
    assert briefing_module.apply_family(registry, store, clock=at()) is False
    assert briefing_module.TOOL_NAME not in registry.names()

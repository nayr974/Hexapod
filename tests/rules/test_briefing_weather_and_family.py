"""Task 170: the weather, the summarise job, and the family that comes and goes.

Ryan, 2026-10-14 05:0xZ: "can we also queue a fix or the implementation of the
daily briefing? the robot complains that it doesn't exist". It did not exist
because `BRIEFING_SOURCES` was empty, and because the two halves the old robot
had -- a fetch that includes the WEATHER, and a summarise job that turns the
cache into something the model can be asked for -- were a stub and a nightly
faculty that had never had a cache to read.

**THE THREE ARMS THAT COULD FAIL FOR A REASON NOBODY GUESSED, first:**

* the ported `windChill or humidex` truthiness bug (`parse_weather`), driven
  on the element shape that triggers it rather than asserted in prose;
* the User-Agent, which is why the first live probe of the ported fetch read
  `ReadTimeout` against seventeen feeds that answer (that arm lives beside
  the fetch job, in `test_integrations_briefing_music.py`);
* the family's registration, which keys on the SUMMARY and not on the probe,
  so a reachable `cbc.ca` with no summary registers nothing.

No network: every arm is an `httpx.MockTransport`, a stub gateway, or a pure
function over bytes. `tests/rules/test_no_outbound_sockets.py` is the gate
that keeps it so.
"""

from __future__ import annotations

import datetime as _dt
import json
from zoneinfo import ZoneInfo

import httpx
import pytest
from brain.context.self_block import compose
from brain.integrations import briefing as briefing_module
from brain.integrations.base import IntegrationRunner
from brain.integrations.secrets import IntegrationEnv
from brain.store import Store
from brain.tools import ToolRegistry

from tests.rules.live_state import no_live_state_dir  # noqa: F401

pytestmark = pytest.mark.asyncio

TZ = ZoneInfo("America/Vancouver")
NOW = _dt.datetime(2026, 10, 14, 23, 30, tzinfo=_dt.UTC)


def at(when: _dt.datetime = NOW):
    return lambda: when


@pytest.fixture
def store(tmp_path):
    s = Store.open(tmp_path / "hexapod.db")
    try:
        yield s
    finally:
        s.close()


def env(**values: str) -> IntegrationEnv:
    return IntegrationEnv(dict(values), path="(test)", exists=bool(values), mode=0o600)


# ==========================================================================
# 1. The weather, ported [step 3]
# ==========================================================================

#: An EC citypage shape with the EXACT element that breaks the original:
#: `<windChill>` carrying a value and NO CHILD ELEMENTS, on a cold windy day.
#: `Element.__bool__` is its child count, so `cc.find("windChill") or
#: cc.find("humidex")` takes the humidex -- and reports 31 on an 8.3 degree
#: day. The humidex is in here precisely because a real summer-shaped file
#: would carry one and the original would then look right.
EC_XML = b"""<?xml version="1.0" encoding="ISO-8859-1"?>
<siteData>
  <currentConditions>
    <condition>Mostly Cloudy</condition>
    <temperature unitType="metric" units="C">8.3</temperature>
    <windChill unitType="metric">2</windChill>
    <humidex unitType="metric">31</humidex>
    <relativeHumidity units="%">71</relativeHumidity>
    <wind><speed units="km/h">32</speed><direction>NW</direction></wind>
    <dateTime zone="UTC" name="observation"><timeStamp>20261014230000</timeStamp></dateTime>
  </currentConditions>
  <forecastGroup>
    <forecast>
      <period textForecastName="Tonight">Tonight</period>
      <textSummary>Cloudy with 60 percent chance of showers.</textSummary>
      <abbreviatedForecast><pop units="%">60</pop></abbreviatedForecast>
      <temperatures><temperature class="low">5</temperature></temperatures>
    </forecast>
    <forecast>
      <period textForecastName="Wednesday">Wednesday</period>
      <textSummary>Sunny.</textSummary>
      <temperatures><temperature class="high">12</temperature></temperatures>
    </forecast>
    <forecast><period textForecastName="3">3</period><textSummary>a</textSummary></forecast>
    <forecast><period textForecastName="4">4</period><textSummary>b</textSummary></forecast>
    <forecast><period textForecastName="5">5</period><textSummary>c</textSummary></forecast>
    <forecast><period textForecastName="6">6</period><textSummary>d</textSummary></forecast>
    <forecast><period textForecastName="7">7</period><textSummary>e</textSummary></forecast>
  </forecastGroup>
</siteData>"""


async def test_THE_PORTED_TRUTHINESS_BUG_REPORTS_THE_HUMIDEX_ON_A_COLD_DAY():
    """`cc.find("windChill") or cc.find("humidex")` is a real error, not style.

    The original line is run here against the same bytes, so the number this
    fix is worth is in the record rather than in a sentence: the original says
    "feels like 31C" on an 8.3C windy evening, because a childless `Element`
    is falsey. Python also now raises a DeprecationWarning for that truth
    test, so a future version flips it to always-windChill -- a DIFFERENT
    wrong answer, which is why this could not be left as a comment.
    """
    import xml.etree.ElementTree as ET  # noqa: N817

    cc = ET.fromstring(EC_XML).find("currentConditions")
    assert cc is not None
    with pytest.deprecated_call():
        original = cc.find("windChill") or cc.find("humidex")
    assert original is not None and original.tag == "humidex"
    assert float(original.text) == 31.0  # on an 8.3 degree day

    item = briefing_module.parse_weather(EC_XML, "s0000775")
    assert item["current"]["temperature_c"] == 8.3
    assert item["current"]["feels_like_c"] == 2.0
    #: The row says WHICH quantity it is, so a reader never has to infer it
    #: from the sign of the difference.
    assert item["current"]["feels_like_kind"] == "windChill"


async def test_the_weather_item_carries_the_current_conditions_and_six_periods():
    item = briefing_module.parse_weather(EC_XML, "s0000775")
    assert item["kind"] == "weather" and item["site_code"] == "s0000775"
    assert item["current"]["condition"] == "Mostly Cloudy"
    assert item["current"]["humidity_pct"] == 71
    assert item["current"]["wind"] == "32 km/h NW"
    #: SIX, not seven: `WEATHER_FORECASTS`, the old script's own `[:6]`. The
    #: file carries seven so the slice is driven rather than assumed.
    assert len(item["forecast"]) == briefing_module.WEATHER_FORECASTS == 6
    assert item["forecast"][0]["pop_pct"] == 60
    assert item["forecast"][0]["temp_low_c"] == 5.0
    assert item["forecast"][1]["temp_high_c"] == 12.0
    assert item["title"] == (
        "Victoria: Mostly Cloudy, 8C, feels 2C, "
        "Cloudy with 60 percent chance of showers."
    )


async def test_a_file_that_is_not_the_shape_yields_a_partial_item_and_does_not_raise():
    """"a briefing that cannot read the forecast should still carry the
    temperature"."""
    item = briefing_module.parse_weather(
        b"<siteData><currentConditions><temperature>4</temperature>"
        b"</currentConditions></siteData>", "s0000775")
    assert item["current"]["temperature_c"] == 4.0
    assert item["current"]["feels_like_c"] is None
    assert item["forecast"] == []
    assert item["title"] == "Victoria: 4C"


async def test_THE_FILENAME_IS_DISCOVERED_FROM_THE_LISTING_AND_FALLS_BACK_AN_HOUR():
    """The EC path carries a TIMESTAMP, so the name cannot be constructed.

    The part of the port a reader is most likely to simplify away, so it is
    driven: the current hour's directory is empty, the previous hour's holds
    two files, and the NEWEST is taken.
    """
    seen: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path.endswith("/23/"):
            return httpx.Response(200, text="<html>nothing here</html>")
        if request.url.path.endswith("/22/"):
            return httpx.Response(200, text=(
                '<a href="20261014T220000Z_MSC_CitypageWeather_s0000775_en.xml">x</a>'
                '<a href="20261014T224500Z_MSC_CitypageWeather_s0000775_en.xml">y</a>'
                '<a href="20261014T224500Z_MSC_CitypageWeather_s0000141_en.xml">other</a>'
            ))
        return httpx.Response(200, content=EC_XML)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        item = await briefing_module.fetch_weather(client, "s0000775", now=at())

    assert item["current"]["temperature_c"] == 8.3
    assert seen[-1].endswith("/22/20261014T224500Z_MSC_CitypageWeather_s0000775_en.xml")
    assert [p for p in seen if p.endswith("/")] == [
        "/today/citypage_weather/BC/23/", "/today/citypage_weather/BC/22/"
    ]


async def test_a_quiet_datamart_is_a_LookupError_for_the_caller_not_an_exit():
    """The old script's ONE hard failure, deliberately not carried."""
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html></html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(LookupError):
            await briefing_module.fetch_weather(client, "s0000775", now=at())


# ==========================================================================
# 2. The source list: a scheme the probe must never see [step 3]
# ==========================================================================


async def test_the_weather_entry_is_partitioned_out_before_the_probe_sees_it():
    entries = briefing_module.split_sources(
        "https://a.example/rss, weather:s0000775, https://b.example/rss")
    urls, weather = briefing_module.partition_sources(entries)
    assert urls == ("https://a.example/rss", "https://b.example/rss")
    assert weather == ("s0000775",)

    integration = briefing_module.build(env(BRIEFING_SOURCES=", ".join(entries)))
    #: THE WHOLE POINT: a probe handed `weather:s0000775` would GET it, fail,
    #: and report the briefing unreachable while two feeds worked.
    assert integration.probe.sources == urls
    assert integration.probe.weather == ("s0000775",)
    await integration.aclose()


async def test_an_unrecognised_entry_is_counted_by_SCHEME_and_never_echoed():
    """A misconfigured line could carry a private calendar URL, and this
    number goes into a ledger row."""
    entries = briefing_module.split_sources(
        "https://a.example/rss, webcal://private.example/secret-token/cal.ics, nonsense")
    urls, weather = briefing_module.partition_sources(entries)
    assert urls == ("https://a.example/rss",) and weather == ()
    unknown = briefing_module.unknown_sources(entries)
    assert unknown == ("webcal:", "(no scheme)")
    assert not any("secret-token" in u or "private.example" in u for u in unknown)


# ==========================================================================
# 3. One reader for "is there a briefing" [step 2]
# ==========================================================================


def write_summary(store, **fields) -> None:
    row = {"at": "2026-10-14T23:17:00Z", "for_date": "2026-10-14",
           "stories": ["one", "two", "three"], "text": "body", "no_news": False}
    row.update(fields)
    store.set("state", briefing_module.SUMMARY_KEY, {"json": row}, writer="test")


async def test_the_summary_predicate_is_one_reader_with_three_consumers(store):
    assert briefing_module.summary_state(store, now=at())["present"] is False

    write_summary(store)
    fresh = briefing_module.summary_state(store, now=at())
    assert fresh["fresh"] is True and fresh["age_s"] == 13 * 60.0

    #: A `no_news` row is a row that SAYS there is no briefing. Registering a
    #: tool over it is the 2026-06-21 failure with a new name.
    write_summary(store, no_news=True, reason="no items", stories=[])
    assert briefing_module.summary_state(store, now=at())["fresh"] is False

    #: Past `FRESH_S`, with stories, is still not fresh.
    write_summary(store, at="2026-10-14T10:00:00Z")
    stale = briefing_module.summary_state(store, now=at())
    assert stale["fresh"] is False and stale["present"] is True


# ==========================================================================
# 4. The family comes and goes on the SUMMARY, never on the probe [step 2]
# ==========================================================================


def briefing_with(body: str, *, sources: str = "https://feed.example/rss"):
    def handle(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=body)

    return briefing_module.build(
        env(BRIEFING_SOURCES=sources), transport=httpx.MockTransport(handle)
    )


RSS = ("<rss><channel>"
       "<item><title>Storm crosses the island</title></item>"
       "<item><title>Transit talks resume</title></item>"
       "</channel></rss>")


async def test_A_REACHABLE_BRIEFING_WITH_NO_SUMMARY_REGISTERS_NOTHING(store):
    """The ruling, 2026-10-14: the family keys on the summary's freshness,
    never on the probe. `IntegrationRunner` registers a family on the probe
    transition, so the briefing's `families` dict is empty ON PURPOSE -- and
    this arm is what would go red if somebody "fixed" that emptiness."""
    registry = ToolRegistry()
    integration = briefing_with(RSS)
    status = await IntegrationRunner(
        integration, registry=registry, store=store).probe_once()

    assert status.reachable is True
    assert integration.families == {}
    assert briefing_module.TOOL_NAME not in registry.names()
    await integration.aclose()


async def test_the_family_arrives_with_the_summary_and_leaves_when_it_goes_stale(store):
    registry = ToolRegistry()
    integration = briefing_with(RSS)
    await IntegrationRunner(integration, registry=registry, store=store).probe_once()
    integration.status.reachable = True
    fetch = briefing_module.fetch_handler(
        integration, integration.probe, store=store, clock=at(), registry=registry)

    await fetch()
    assert briefing_module.TOOL_NAME not in registry.names()  # cache, no summary

    write_summary(store)
    briefing_module.apply_family(registry, store, clock=at())
    assert briefing_module.TOOL_NAME in registry.names()

    #: THE LEAVING EDGE IS THE FETCH'S, because the fetch has a cron of its
    #: own and the summarise job does not -- it is armed by the fetch. A
    #: summary that went stale is withdrawn at the next fetch.
    write_summary(store, at="2026-10-13T10:00:00Z")
    await fetch()
    assert briefing_module.TOOL_NAME not in registry.names()
    await integration.aclose()


async def test_a_fetch_that_raises_still_re_evaluates_the_family(store):
    """`finally`: a stale summary must not keep its tool because the feeds
    went down."""
    registry = ToolRegistry()
    integration = briefing_with(RSS)
    integration.status.reachable = True
    write_summary(store)
    briefing_module.apply_family(registry, store, clock=at())
    assert briefing_module.TOOL_NAME in registry.names()

    write_summary(store, no_news=True, reason="no items", stories=[])

    class Boom:
        sources = ("https://feed.example/rss",)
        weather = ()
        unknown = ()

        def _open(self):
            raise RuntimeError("the client is gone")

    with pytest.raises(RuntimeError):
        await briefing_module.fetch_handler(
            integration, Boom(), store=store, clock=at(), registry=registry)()
    assert briefing_module.TOOL_NAME not in registry.names()
    await integration.aclose()


async def test_the_tool_answers_through_the_registrys_own_execute(store):
    registry = ToolRegistry()
    write_summary(store)
    assert briefing_module.apply_family(registry, store, clock=at()) is True

    result = await registry.execute(briefing_module.TOOL_NAME, "{}")
    assert result.ok, result
    payload = result.result if isinstance(result.result, dict) else json.loads(result.result)
    assert payload["ok"] is True
    assert payload["stories"] == ["one", "two", "three"]
    assert payload["for_date"] == "2026-10-14"
    assert payload["stale"] is False and payload["age_hours"] == 0.2

    tool = registry.get(briefing_module.TOOL_NAME)
    #: READ-ONLY: it reads one `state` row and changes nothing, so the inner
    #: voice may call it.
    assert tool.read_only is True and tool.family == briefing_module.FAMILY


async def test_THE_TOOL_SAYS_IT_IS_STALE_RATHER_THAN_READING_YESTERDAY_AS_TODAY(store):
    """The family is withdrawn at the next FETCH, so between the stale edge
    and that fetch the tool can still be called. It answers with the age."""
    registry = ToolRegistry()
    write_summary(store)
    briefing_module.apply_family(registry, store, clock=at())
    write_summary(store, at="2026-10-14T10:00:00Z")  # 13.5 h old, still registered

    result = await registry.execute(briefing_module.TOOL_NAME, "{}")
    payload = result.result if isinstance(result.result, dict) else json.loads(result.result)
    assert payload["ok"] is True and payload["stale"] is True
    assert payload["age_hours"] == 13.5


# ==========================================================================
# 5. The Self block's sentence per state [step 2]
# ==========================================================================


def self_lines(row) -> list[str]:
    state = {} if row is None else {"briefing.summary": row}
    return [line for line in compose(state, now=NOW.timestamp(), tz="America/Vancouver")
            if line.startswith("Briefing:")]


async def test_the_self_block_has_three_states_and_none_of_them_is_an_apology():
    #: NO ROW: nothing. Today's "no sources configured" is the INTEGRATION's
    #: line (`integration_lines`, rendered only when `reachable` is False);
    #: a second sentence would say the same absence twice.
    assert self_lines(None) == []

    fresh = {"at": "2026-10-14T23:17:00Z", "for_date": "2026-10-14",
             "stories": ["a", "b", "c"], "text": "x"}
    #: 23:17Z is 16:17 in the robot's own zone, which is the one the model is
    #: told the time in.
    assert self_lines(fresh) == [
        "Briefing: the news briefing was fetched at 16:17: 3 stories, "
        "ask me for them."
    ]

    assert self_lines({"at": "2026-10-14T23:17:00Z", "no_news": True,
                       "reason": "no items", "stories": []}) == [
        "Briefing: no news today: no items."
    ]
    assert self_lines({"at": "2026-10-13T01:00:00Z", "stories": ["a"]}) == [
        "Briefing: no news today: stale."
    ]


async def test_one_story_is_not_pluralised():
    assert "1 story," in self_lines(
        {"at": "2026-10-14T23:17:00Z", "stories": ["only one"]})[0]


# ==========================================================================
# 6. The summarise job [step 1]
# ==========================================================================


class StubGateway:
    """Tier A, recorded. The real `ModelGateway.complete` is async and takes a
    `CompletionRequest`; `mind/briefing.py`'s `call_text` is SYNCHRONOUS and
    expects `mind/nightly.py`'s RPC stub instead, which is why this job does
    the call itself (invariant 16, task 166's subject)."""

    def __init__(self, text: str = "", raises: Exception | None = None) -> None:
        self.text, self.raises = text, raises
        self.requests: list = []

    async def complete(self, request):
        self.requests.append(request)
        if self.raises is not None:
            raise self.raises
        return type("R", (), {"text": self.text})()


SUMMARY_TEXT = (
    "A wet evening on the island with transit talks still unresolved.\n\n"
    "## Highlights\n\n"
    "A storm crossed the island overnight.\n\n"
    "Transit talks resumed and stalled again.\n\n"
    "The weather turns sunny on Wednesday."
)


def seed_cache(store, *, fetched_at: str = "2026-10-14T23:17:00Z", items: int = 4):
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": fetched_at,
        "sources": [{"source": "https://feed.example", "ok": True, "items": items}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(items)],
        "ok": 1,
    }}, writer="test")


async def test_a_fresh_cache_becomes_the_summary_row_and_the_family(store):
    registry = ToolRegistry()
    seed_cache(store)
    gateway = StubGateway(SUMMARY_TEXT)

    payload = await briefing_module.summarize_handler(
        store=store, gateway=gateway, clock=at(), registry=registry)()

    assert payload["for_date"] == "2026-10-14"
    assert payload["stories"] == [
        "A storm crossed the island overnight.",
        "Transit talks resumed and stalled again.",
        "The weather turns sunny on Wednesday.",
    ]
    assert payload["text_chars"] == len(SUMMARY_TEXT) and len(payload["sha"]) == 16
    #: The headlines are IN the prompt and the summary is a Tier A call at the
    #: AMBIENT priority, so the gateway's speech hold can refuse it while the
    #: robot talks (REWRITE-PLAN 6.4's "priority 2" re-read; the contract's
    #: own numbering is "0 interactive, 1 ambient, 2 nightly").
    request = gateway.requests[0]
    assert request.tier == "a" and request.priority == 1
    assert request.tags == {"consumer": "briefing_summarize"}
    assert "headline 0" in json.dumps([m for m in request.messages], default=str)
    #: AND THE FAMILY IS THERE FOR THE NEXT TURN, not at the next probe.
    assert briefing_module.TOOL_NAME in registry.names()


async def test_IT_DOES_NOT_WRITE_THE_NIGHTLYS_OWN_ROW(store):
    """`state.mind.briefing` is the nightly faculty's: s20's block and the
    digest's News row read it, and a job firing after every fetch would move
    when those are written."""
    seed_cache(store)
    await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT), clock=at())()

    assert store.get("state", briefing_module.SUMMARY_KEY) is not None
    assert store.get("state", "mind.briefing") is None


async def test_a_stale_cache_keeps_the_row_and_records_its_reason(store):
    """BRIEF 409 (2): a stale cache is not "a fetch ran and found nothing",
    so it writes no `no_news` row; its reason is `state.briefing.last_run`'s."""
    registry = ToolRegistry()
    seed_cache(store, fetched_at="2026-10-13T10:00:00Z")
    gateway = StubGateway(SUMMARY_TEXT)

    payload = await briefing_module.summarize_handler(
        store=store, gateway=gateway, clock=at(), registry=registry)()

    assert payload["kept"] is True and payload["reason"] == "stale"
    assert store.get("state", briefing_module.SUMMARY_KEY) is None
    assert briefing_module.last_run_state(store)["reason"] == "stale"
    #: NO CALL AT ALL: the robot does not spend a Tier A slot summarising a
    #: cache it has already decided is too old.
    assert gateway.requests == []
    assert briefing_module.TOOL_NAME not in registry.names()


async def test_an_empty_cache_and_a_missing_gateway_are_each_a_recorded_reason(store):
    no_cache = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT), clock=at())()
    assert no_cache["kept"] is True and no_cache["reason"] == "no cache"
    assert store.get("state", briefing_module.SUMMARY_KEY) is None

    #: THE ONE HONEST `no_news`: the fetch ran and found nothing.
    seed_cache(store, items=0)
    no_items = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT), clock=at())()
    assert no_items["no_news"] is True and no_items["reason"] == "no items"

    seed_cache(store)
    no_gateway = await briefing_module.summarize_handler(
        store=store, gateway=None, clock=at())()
    assert no_gateway["reason"] == "no gateway"
    assert no_gateway["outcome"] == briefing_module.OUTCOME_UNAVAILABLE
    #: and the no-items row it found is left as it was
    row = briefing_module.summary_state(store, now=at())
    assert row["reason"] == "no items"


async def test_a_held_call_is_a_recorded_outcome_and_not_a_failed_job(store):
    """`_check_ambient_hold` refuses tier A at priority >= 1 while the robot
    speaks. That is the design working, so it is a row and not a traceback --
    and, since brief 409, a `held` job and a `last_run`, never a summary row."""
    seed_cache(store)
    held = type("AmbientHeld", (Exception,), {})

    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(raises=held("speaking")), clock=at())()

    assert payload["outcome"] == "held" and payload["reason"] == "held"
    assert payload["job_status"] == "held"
    assert store.get("state", briefing_module.SUMMARY_KEY) is None


async def test_the_ledger_rows_carry_counts_and_never_the_text(store):
    seed_cache(store)
    await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT), clock=at())()

    rows = [json.loads(r["json"]) if isinstance(r["json"], str) else r["json"]
            for r in store.query("ledger", where={"source": "integration"}, order="id")]
    summarised = [r for r in rows if r.get("job") == "briefing_summarize"]
    assert len(summarised) == 1
    row = summarised[0]
    assert row["status"] == "summarised" and row["stories"] == 3 and row["items"] == 4
    assert row["text_chars"] == len(SUMMARY_TEXT)
    #: `ledger` is never pruned. Eight summaries a day would put the news
    #: cycle in it twice over.
    blob = json.dumps(row)
    assert "storm" not in blob.lower() and "Highlights" not in blob


async def test_a_reply_without_the_marker_records_zero_stories_rather_than_inventing_a_split(store):
    seed_cache(store)
    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway("just some prose, no marker"), clock=at())()
    assert payload["stories"] == []
    assert payload["text_chars"] == len("just some prose, no marker") == 26


# ==========================================================================
# TASK 218 STEP 1b: the family is applied at BOOT, INSIDE THE STARTUP SEAL
# ==========================================================================
#
# **MEASURED LIVE BEFORE THIS WAS WRITTEN** (gx10-1, 2026-10-17). After a
# 16:39:07Z restart `/health.tools` read 13 tools in 7 families with no
# `briefing` family, while `summary_state` read `fresh=True`, `age_s 1611.6`,
# 7 stories against `FRESH_S` 21600. A fresh briefing the robot could not be
# asked for, because `apply_family` had exactly two callers -- the `finally` of
# `briefing_fetch` and the `finally` of `briefing_summarize` -- so the tool
# arrived at the first fetch after a restart and not at the restart. The family
# is keyed on the SUMMARY and not on the probe, which is precisely why
# `IntegrationRunner`'s probe transition (the thing that registers every other
# integration's family) leaves the briefing's `families` dict empty and could
# never have covered this.
#
# **AND "REGISTERED" IS NOT "CALLABLE", WHICH IS WHY THE POSITION IS TESTED
# AND NOT ONLY THE CALL.** The model is served the SEAL -- `aligned_tool_specs`
# -- not `self.tools`. A family registered after `app.py:2283`'s `_align()`
# shows up on `/health.tools` and is absent from the prompt, and reaching the
# prompt then depends on `_on_tools_changed`: gated by `BRAIN_TOOL_REALIGN`
# (default True, so `BRAIN_TOOL_REALIGN=0` loses it entirely), floored by
# `BRAIN_TOOL_REALIGN_MIN_S` at 300 s, and paid for with a warm turn. The
# mirror arm below DRIVES that state so the distinction is a reading and not a
# claim.


def boot_stamp(when: _dt.datetime) -> str:
    """`mind.briefing.epoch`'s shape, which is what `fetched_at` is read as."""
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


async def written_by_the_summarise_job(store, *, when: _dt.datetime) -> dict:
    """A summary row built by `briefing_summarize`'s OWN writer, at `when`.

    **NOT A HAND-WRITTEN DICT.** `write_summary` above is three fields and a
    literal, which is fine for the predicate's own arms and wrong here: the
    thing under test is what a REAL boot finds in the store, and a fixture
    whose shape drifted from the writer's would pass while production failed.
    So the cache is seeded and `summarize_handler` is called, and the row is
    whatever its `_write` put there.

    `registry=None` on purpose: `summarize_handler`'s `finally` calls
    `apply_family` itself, and a fixture that registered the family would be
    the arm answering its own question.
    """
    store.set("state", briefing_module.CACHE_KEY, {"json": {
        "fetched_at": boot_stamp(when),
        "sources": [{"source": "https://feed.example", "ok": True, "items": 4}],
        "items": [{"title": f"headline {i}", "source": "https://feed.example"}
                  for i in range(4)],
        "ok": 1,
    }}, writer="test")
    payload = await briefing_module.summarize_handler(
        store=store, gateway=StubGateway(SUMMARY_TEXT),
        clock=lambda: when, registry=None)()
    assert payload["stories"], "the fixture must be a SUMMARISED row, not no_news"
    assert "no_news" not in payload
    return payload


def sealed_tool_names(brain) -> tuple[str, ...]:
    """The names in `aligned_tool_specs` -- the seal the model is served.

    **`aligned_tool_specs is None` IS AMBIGUOUS AND IS NOT THE DISCRIMINATOR,
    which this helper exists to get right.** It is `None` both when nothing was
    ever sealed AND when the seal was computed over an empty registry, because
    `warm_tool_specs` returns `None` and never `[]` for a registry with nothing
    to offer -- its own docstring says so, and `ToolRegistry.specs` is where
    that comes from. Measured here while writing this arm: a brain with an
    empty registry logs `prefix aligned ... 0 tool(s) counted` and leaves
    `aligned_tool_specs` None, so an arm that read None as "not sealed" would
    have refused a perfectly good reading, and one that read it as "the tool is
    absent" would have passed on a brain that never aligned at all.

    The exact discriminator is `brain.aligned`, which `_align_now` sets on the
    line above `aligned_tool_specs` and which `app.py:4308` itself uses for
    "nothing sealed yet". So: assert the seal HAPPENED on `aligned`, then read
    the names, where no tools is an empty tuple.
    """
    assert brain.aligned is not None, (
        "nothing was sealed: `_align` returned early (align off, or the token "
        "counter raised), so this arm has no subject -- NOT evidence that the "
        "tool is missing")
    return tuple((spec.get("function") or {}).get("name")
                 for spec in (brain.aligned_tool_specs or ()))


def a_sealing_brain(store, monkeypatch):
    """A brain that can compute `start()`'s real seal with no Tier A.

    `_align` -> `_align_now` -> `self.prefix_token_counter(specs)` is the ONE
    thing on that path that POSTs to Tier A `/tokenize`, so it is replaced with
    `tests/rules/test_history.py`'s `stub_tokens` -- the substitution
    `test_swallowed_exception.py`'s own `a_brain` makes, for the same reason.
    Everything else is real: a real `ToolRegistry`, a real assembler over a
    real store, the real `warm_tool_specs()` -> `ToolRegistry.specs()` render,
    and the real `_align`.
    """
    from brain.app import Brain, Config

    from tests.conftest import OFFLINE_TIER_A
    from tests.rules.test_history import PROMPTS, SESSION, assembler, stub_tokens

    monkeypatch.setattr(Brain, "prefix_token_counter",
                        lambda self, specs=None: stub_tokens)
    brain = Brain(Config(prompts_root=str(PROMPTS), tier_a_url=OFFLINE_TIER_A,
                         session_id=SESSION, history_layout="spend_down"))
    brain.store = store
    brain.tools = ToolRegistry()
    brain.assembler = assembler(store)
    assert brain.config.align is True, "the seal must be on for this arm to have a subject"
    assert brain.aligned is None, "nothing is sealed before `_align`"
    return brain


async def test_A_FRESH_SUMMARY_IS_IN_THE_STARTUP_SEAL_AND_NOT_ONLY_THE_REGISTRY(
        store, monkeypatch):
    """**THE DEFECT, DRIVEN: a restart lost `briefing_read` until the next fetch
    -- and the weaker repair would have left it registered but uncallable.**

    Two surfaces, both named, because they are two different facts:
      * `brain.tools.names()` -- what `/health.tools` reports;
      * `aligned_tool_specs` -- **what the model is actually served.**

    What makes this arm FAIL, written down before it was made to pass:
      * no `apply_family` at boot at all -- the pre-fix tree, where BOTH
        surfaces come back empty;
      * the call below `_align()` -- the registry assertion still passes and
        the SEAL assertion fails, which is the mirror driven in the second half
        of this arm and the red recorded in the results file;
      * a call placed where `self.tools` or `self.store` is not built -- it
        raises, or `apply_family(None, ...)` returns False and registers
        nothing;
      * the family keyed on the probe again instead of the summary, which on
        this fixture (no integrations at all) registers nothing.
    """
    payload = await written_by_the_summarise_job(
        store, when=_dt.datetime.now(_dt.UTC))
    state = briefing_module.summary_state(store)
    assert state["fresh"] is True, f"the fixture is not fresh: {state}"
    assert state["stories"] == payload["stories"]

    brain = a_sealing_brain(store, monkeypatch)
    assert briefing_module.TOOL_NAME not in brain.tools.names(), (
        "the registry starts empty, so the arm cannot pass by inheritance")

    #: `start()`'s order: the family is applied, THEN the prefix is sealed.
    assert briefing_module.apply_family(brain.tools, brain.store, clock=None) is True
    brain._align()

    assert briefing_module.TOOL_NAME in brain.tools.names()
    assert briefing_module.FAMILY in brain.tools.families()
    #: **AND IT IS IN THE SEAL, which is the half that makes it callable.**
    assert briefing_module.TOOL_NAME in sealed_tool_names(brain), (
        f"the tool is registered but NOT in the prefix the model is served; "
        f"the seal held {sealed_tool_names(brain)}")

    #: ---- THE MIRROR, in the same arm: the weaker placement, driven. ----
    #: Seal first, apply after -- which is what the call would do below
    #: `app.py:2283`. The registry says yes and the model is served no, and
    #: getting it into the prompt then costs a realign behind a knob and a
    #: 300 s floor. This half is why the position is load-bearing and not a
    #: preference.
    late = a_sealing_brain(store, monkeypatch)
    late._align()
    assert briefing_module.apply_family(late.tools, late.store, clock=None) is True
    assert briefing_module.TOOL_NAME in late.tools.names(), (
        "the mirror must differ from the subject ONLY in the order")
    assert briefing_module.TOOL_NAME not in sealed_tool_names(late), (
        "if a family registered after the seal were already in the seal, the "
        "arm above would be asserting nothing")


async def test_A_STALE_SUMMARY_REGISTERS_NOTHING_AT_BOOT(store, monkeypatch):
    """**THE OTHER HALF, AND IT IS NOT A SUBSET OF THE ARM ABOVE.** A boot that
    registered the tool over a seven-hour-old summary would be the 2026-06-21
    failure with a new name: the robot answers from yesterday's news and
    nothing says so.

    The row is written by the same writer at the same call, seven hours back,
    so the ONLY difference from the arm above is the stamp -- which is what
    makes this a test of the freshness predicate on the boot path rather than
    of a different fixture.

    What makes this FAIL: a boot call that registers unconditionally (driven
    red against exactly that mutation), or a boot that reads the PROBE -- a
    reachable `cbc.ca` says the box can reach the news, not that there is a
    briefing to read.
    """
    when = _dt.datetime.now(_dt.UTC) - _dt.timedelta(hours=7)
    await written_by_the_summarise_job(store, when=when)
    state = briefing_module.summary_state(store)
    assert state["present"] is True and state["stories"], (
        "the row must exist with stories -- an ABSENT row would pass this arm "
        "for the wrong reason")
    assert state["fresh"] is False and state["age_s"] > 6 * 3600.0

    brain = a_sealing_brain(store, monkeypatch)
    assert briefing_module.apply_family(brain.tools, brain.store, clock=None) is False
    brain._align()

    assert briefing_module.TOOL_NAME not in brain.tools.names()
    assert briefing_module.TOOL_NAME not in sealed_tool_names(brain)


async def test_THE_BOOT_CALL_IS_IN_START_ABOVE_THE_SEAL_AND_NOT_IN_THE_LIFESPAN():
    """**WHERE THE CALL IS, asserted on the tree and named as the weaker arm.**

    `Brain.start()` is not driven by any test in this tree -- it opens the
    store, builds the gateway and the engine and spends `/tokenize` POSTs on
    the live Tier A; `tests/rules/test_brain_started_row.py:577` records that
    ruling for the same file. So the arm above drives the real `_align` and the
    real registry in `start()`'s ORDER, and this one checks that `start()` is
    the thing that has that order. Neither is the other, and both are needed:
    the arm above would pass with the call sitting in a function nobody calls.

    By AST over `Brain.start`'s own body, never by a grep: `_align` and
    `subscribe` appear elsewhere in a 6000-line file, and the question is what
    order THESE three statements are in, which only the tree can answer.
    """
    import ast
    import pathlib

    src = (pathlib.Path(__file__).resolve().parents[2]
           / "brain" / "src" / "brain" / "app.py")
    tree = ast.parse(src.read_text(encoding="utf-8"))

    funcs = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.setdefault(node.name, node)
    assert "start" in funcs and "_lifespan" in funcs, (
        f"the method names moved: {sorted(funcs)[:8]}")

    def line_of(fn, predicate) -> int | None:
        hits = [n.lineno for n in ast.walk(fn)
                if isinstance(n, ast.Call) and predicate(n.func)]
        assert len(hits) <= 1, f"more than one match in {fn.name}: {hits}"
        return hits[0] if hits else None

    def is_apply(f) -> bool:
        #: The import is aliased, so the Name is what the call site spells.
        return isinstance(f, ast.Name) and f.id == "apply_briefing_family"

    def is_align(f) -> bool:
        #: 488 (3): the seal is `await self._align_at_boot()`, off the loop.
        return (isinstance(f, ast.Attribute) and f.attr == "_align_at_boot"
                and isinstance(f.value, ast.Name) and f.value.id == "self")

    def is_subscribe(f) -> bool:
        return (isinstance(f, ast.Attribute) and f.attr == "subscribe"
                and getattr(f.value, "attr", "") == "tools")

    apply_at = line_of(funcs["start"], is_apply)
    align_at = line_of(funcs["start"], is_align)
    subscribe_at = line_of(funcs["start"], is_subscribe)

    #: THE DENOMINATOR: all three really were found, so an `assert a < b` over
    #: two `None`s cannot be what passes here.
    assert apply_at is not None, (
        "`apply_briefing_family` is not called in `Brain.start` at all; a boot "
        "then leaves `briefing_read` to the next `briefing_fetch`")
    assert align_at is not None and subscribe_at is not None, (
        f"the seal or the subscribe moved out of `start`: "
        f"align={align_at} subscribe={subscribe_at}")

    #: INSIDE THE SEAL: applied before `_align()` renders the specs, and
    #: therefore before `subscribe` arms `_on_tools_changed` -- so this family
    #: costs no realign, no 300 s throttle and no warm turn, and it survives
    #: `BRAIN_TOOL_REALIGN=0`.
    assert apply_at < align_at, (
        f"the briefing family is applied at line {apply_at}, AFTER the startup "
        f"seal at {align_at}: it would be on `/health.tools` and absent from "
        f"the prompt the model is served")
    assert align_at < subscribe_at, (
        "the subscribe moved above the seal; the premise of the line above is "
        "that nothing is subscribed while the core families register")

    #: AND NOT IN THE LIFESPAN TOO. Two calls would re-apply the family after
    #: the seal on every boot, which is the state this step exists to remove.
    assert line_of(funcs["_lifespan"], is_apply) is None, (
        "the family is applied in `_lifespan` as well; the second call lands "
        "after the seal and is exactly the weaker placement")

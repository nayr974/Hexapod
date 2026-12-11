"""The briefing: an empty source list, a probe that is not an error, a job.

Task 12 Part D.3: "the fetch-job shape from `REWRITE-PLAN.md` 6.4 with the
source list empty; probe is network reachability of the first configured
source (none configured → 'no sources configured', not an error); family
stubbed."

`REWRITE-PLAN.md:705-709` is the job shape:

> Music scrobbling and the briefing fetch are scheduler jobs that consult the
> integration's reachability first and record "skipped, unreachable" in the
> ledger instead of failing. The briefing summarize job runs on Tier A at
> priority 2 when there is a fresh cache and writes "no news today" otherwise.

So `briefing_fetch` is here, registered on the scheduler alongside the probe,
and it is the *consult-first* half. The summarize half is not: it is a Tier A
call at priority 2 and it belongs with the mind's engines. What this slice
freezes is the shape -- a job that asks the status row before it asks the
network, and records the skip as a fact rather than failing.

**Why "no sources configured" is not an error.** The brief says so, and the
reason is `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 6's record of commit `0171643`
(2026-06-21): RRRobot's `briefing` tool clean-failed with
`unavailable: ... not found` because the script it ran did not exist, and the
resident spent "~a dozen tool calls" hunting cache files by hand. A failure
that is really an absence should read as an absence. So the row carries
`reachable: false` with `last_error: null` and a `detail` that says exactly
what is missing, the Self block prints one plain sentence, and the family is
not registered -- which is what stops the model improvising in the first place.

The family is stubbed to nothing at all this slice: with no sources there is
nothing to read, and a `briefing_read` tool over an empty cache would be the
2026-06-21 failure with a new name. When `BRIEFING_SOURCES` is set the fetch
job fills `state.briefing`, and the tool arrives with the summarize job.
"""

from __future__ import annotations

import hashlib
import html
import json
import logging
import math
import re
import urllib.parse
from collections.abc import Mapping
from typing import Any

import httpx

from .. import row_keys as rk
from ..scheduler.ledger import HANDLER_STATUS_KEY, UNAVAILABLE
from . import ical
from .base import PROBE_TIMEOUT_S, Integration, ProbeOutcome, sanitize_error, utc_iso
from .secrets import IntegrationEnv

log = logging.getLogger("brain.integrations.briefing")

NAME = "briefing"
FAMILY = "briefing"

UNAVAILABLE_LINE = "The news briefing is unavailable."

#: `BRIEFING_SOURCES` is a comma-separated list of ENTRIES, each either a
#: `http(s)://` feed URL or `weather:<site_code>` (task 170 step 3,
#: `partition_sources` and `WEATHER_PREFIX`). An entry that is neither is
#: dropped from both lists and COUNTED, by scheme only. BRIEF 514 adds the
#: third kind, `ical:<name>=<url>` / `ical:public:<name>=<url>` (`ical.py`,
#: `calendar_sources`); a comma inside a calendar URL is written `%2C`.
#:
#: **THIS LINE SAID "a comma-separated list of URLs. Empty this slice." UNTIL
#: 170, AND BOTH HALVES OUTLIVED THEIR TRUTH.** It stopped being empty at
#: 2026-10-14T05:36:56Z, when gx10-1 wrote seventeen feed URLs into
#: `~/.config/hexapod/integrations.env`, and it stopped being URLs-only when
#: the parser above landed. gx10-1 named this exact line as its reason for NOT
#: appending `weather:s0000775` yet -- the documented shape was URLs, so an
#: entry nothing could parse would have been a source that silently fetched
#: nothing -- which is the stale-claim rule working from the reader's side: the
#: comment was load-bearing for somebody else's decision, and it was wrong.
SOURCES_KEY = "BRIEFING_SOURCES"

#: The `state` row the fetch job writes: `{fetched_at, sources, items, ok}`.
#: Read by the nightly `briefing` faculty (task 18 Part D,
#: `mind/briefing.py`, `CACHE_STATE`) and by the console; never by a tool.
#: `docs/contracts/store.md`, "`state.briefing.cache`".
CACHE_KEY = "briefing.cache"

#: How many headlines are kept per source, and in the row as a whole.
#: CORRECTED 2026-10-17 (task 216, Ryan's RYAN-DECISIONS 91): this said "the
#: summary takes the top 30 (`mind/briefing.py`, `ITEM_LIMIT`, s21's own 'top
#: 30')". There was no top and there is now no 30. The port carries no score
#: (`NOT_CARRIED`), so `ITEM_LIMIT` was a cap over an UNRANKED list in source
#: order -- the first six feeds of eighteen, the news ones -- and Ryan removed
#: it outright: *"We decided on top 5 from each source, no 30 story cap was
#: mentioned. Remove the cap."* The summary now takes EVERY cached headline.
#: The row keeps more than one reader needs so that a second reader is not
#: re-fetching, and it is capped at all because a `state` row is rewritten
#: whole on every fetch and fires the rendered-view hook when it lands.
#: RULED BY RYAN 2026-10-14T17:14Z, DECISION 72, verbatim: **"the top 5 from
#: each source would be fine. Keep reddit feeds."**
#:
#: It was 20, and that was the LARGER of task 175's two faults. `MAX_ITEMS`
#: (100) truncates the collected list in FETCH ORDER, so on the
#: 2026-10-14T16:17:03.736Z fire 259 items were fetched, 100 kept, and the cap
#: fell inside position 7: eight sources contributed **0**, the reddit feed
#: that answered 200 among them, and both local Victoria papers, the BBC and
#: Ars Technica were fetched and discarded in full. The briefing was
#: cbc + dailyhive + pitchfork + weather by the accident of env-var order
#: (gx10-1's table, results 170 section 12's own correction).
#:
#: At five, eighteen sources yield at most **90**, under `MAX_ITEMS`, so every
#: source that answers reaches the summary and the fetch-order truncation can
#: no longer decide content. It becomes a safety bound rather than a ranking
#: -- and it would become a ranking again past twenty sources, which is the
#: condition to watch rather than a reason to remove it.
ITEMS_PER_SOURCE = 5
MAX_ITEMS = 100

#: The longest headline kept. A feed title is a stranger's string on its way
#: into a `state` row and then into a model call.
TITLE_CHARS = 300

#: A source is fetched with a cap on both time and size: a briefing feed that
#: has become a video stream must not be able to fill the store.
FETCH_TIMEOUT_S = 15.0
MAX_SOURCE_BYTES = 512_000

#: How often the fetch job runs. Three-hourly is the plan's "it refreshes
#: every few hours" (`wrappers.py:91-95`, the message RRRobot returns when
#: there is no digest yet), re-derived as a cron line rather than a claim.
FETCH_CRON = "17 */3 * * *"
#: RAISED FROM 120.0 UNDER DECISION 72 ("Keep reddit feeds"), because all
#: four reddit feeds staying means the per-host pacing below must fit inside
#: this, and `scheduler.py:389` **CANCELS** the handler at this value
#: (`supervisor.py:301` passes it), so a wait that crosses it loses the WHOLE
#: row -- not a partial one -- and leaves the previous fetch in
#: `state.briefing.cache`. At 120.0 the paced path would have been cancelled
#: every three hours, which is strictly worse than the 429s it fixes.
#:
#: THE ARITHMETIC, from the measured numbers (results 175 section 2):
#:
#:     18 requests at ~0.7 s each (measured)          12.6 s
#:     3 paced same-host gaps, 60 s window + 3 margin 189.0 s
#:                                           expected 201.6 s
#:     this cap 300.0 less WALL_CAP_MARGIN_S 20.0  -> 280.0 s deadline
#:                                               spare 78.4 s
#:
#: Four UNEXPECTED retries would add 252 s and cross the deadline; that path
#: ends in a recorded `skipped: "wall_cap"` row, never a cancellation, which
#: is why the recorded skip is load-bearing and not decoration. 300 s is
#: 2.78 percent of the three-hour `FETCH_CRON` interval.
FETCH_WALL_CAP_S = 300.0

#: TASK 175. THE PACING CONSTANTS, AND THE ARM EACH COMES FROM.
#:
#: Measured on gx10-2 2026-10-14T17:02-17:04Z with this module's own client
#: (`bench/175/gx10-2/arm0_single.py`, `arm0b_mechanism.py`, results 175
#: section 2): `www.reddit.com` allows **one request per 60-second window per
#: HOST** -- `x-ratelimit-remaining` reads `0.0` after a SINGLE request -- and
#: the window is boundary-aligned, derived to 0.279 s from two readings
#: counting down in real time. A second request 0.7 s later to a DIFFERENT
#: PATH on the same host is 429, so the limiter has no per-endpoint component.
#:
#: **THERE IS NO BLANKET GAP, DELIBERATELY.** A fixed per-host gap applied to
#: all eighteen sources would cost minutes for the seventeen hosts that never
#: throttle us. The loop paces only a host that has SAID it is out of
#: allowance, by that host's own number.
#:
#: **AND `Retry-After` IS NEVER SENT BY THIS HOST** -- `ABSENT` on all four
#: readings including the 429. A retry keyed on it alone, which is what task
#: 175's brief first asked for, could never have fired here: green, inert and
#: indistinguishable from a working retry. So `Retry-After` is honoured FIRST
#: where it exists (it is the standard) and `x-ratelimit-reset` is the
#: fallback that actually fires on reddit.

#: Added to a host's stated reset: it counts down in whole seconds to a
#: boundary, and waking exactly on it races the boundary.
HOST_GAP_MARGIN_S = 3.0

#: A hostile or mistaken header cannot hold the job: no single wait exceeds
#: this, whatever a host asks for.
RETRY_WAIT_CAP_S = 70.0

#: One, per source. A second cannot help a per-window allowance and doubles
#: the wall cost of a host that is simply saturated.
MAX_RETRIES_PER_SOURCE = 1

#: Reserved out of `FETCH_WALL_CAP_S` so the record always lands: it covers
#: the eighteen requests' own time and the row write, and the loop stops
#: WAITING (never mid-request) once a wait would cross the difference.
WALL_CAP_MARGIN_S = 20.0

#: TASK 170 STEP 3: THE WEATHER IS NOT AN RSS FEED and is declared by a scheme
#: inside `BRIEFING_SOURCES` rather than a second env key, so one line in
#: `integrations.env` still says everything the briefing reads.
#: `weather:s0000775` is Environment Canada's citypage code for Victoria, which
#: is the payload the old robot hard-coded (`VICTORIA_SITE_CODE`).
WEATHER_PREFIX = "weather:"

#: Ported from the old robot's `update-caches.py` (`~/Repos/RRRobot
#: workspace-engines/scripts/update-cache.py:33-36, :50-112`, read-only clone
#: on gx10-1, relayed as text). **THE BRIEF CITED `:50-75` AND THE FUNCTION IS
#: `:50-112`** -- the forecast loop and the `return` sit below the cited range,
#: so a port that trusted the citation would have shipped the current
#: conditions and no forecast (gx10-1's correction).
#: No key, token or secret anywhere in that file: it is an open XML directory
#: listing, which is why the function could travel in a message at all.
EC_BASE = "https://dd.weather.gc.ca/today/citypage_weather/BC"
#: THE USER-AGENT IS LOAD-BEARING, NOT POLITENESS. `cbc.ca` stalls the read
#: for httpx's OWN default agent specifically: measured on both boxes, same
#: URL, same process, same stack -- no header set, `ReadTimeout` at 2 s, 5 s
#: and 10 s alike (gx10-1), 10.107 s here; this value, HTTP 200 in 0.094 s,
#: 23,215 bytes; `curl/8.5.0` and an EMPTY agent both 200 as well. So it is
#: the httpx default string that is refused, not a missing header and not a
#: timeout that is too short, and the port of the old `fetch()` helper
#: dropped exactly this line (gx10-1 root-caused it from the live probe's
#: `ReadTimeout:` at 20 s intervals; reproduced here before the fix landed).
#: It rides on the CLIENT, so the probe and every feed fetch carry it; the
#: weather calls pass it per-request on their own client too.
USER_AGENT = "Reachy/1.0 (briefing cache)"
WEATHER_TIMEOUT_S = 20.0
#: The old script took six forecast periods (`findall("forecast")[:6]`).
WEATHER_FORECASTS = 6
#: How many bytes of the hour LISTING to read before giving up. The listing is
#: an HTML index of one directory; the cap is the feed cap's reason in a
#: smaller form (a directory that has become something else must not fill the
#: store), and the XML itself is read under `MAX_SOURCE_BYTES`.
WEATHER_LISTING_BYTES = 256_000

#: TASK 170 STEP 1: the summarise job. NO CRON. It is armed by `triggers` on
#: `briefing_fetch`'s own spec and guarded by `after`, both resolved through
#: the scheduler's LEDGER by name -- see `supervisor.py`'s registration for why
#: a cron here would have been a number to get wrong, and why a declared
#: `after` in `jobs.yaml` would refuse to load the registry at boot.
SUMMARIZE_WALL_CAP_S = 180.0

#: The `state` row the summarise job writes. SEPARATE from the nightly's
#: `state.mind.briefing`: that row is the nightly faculty's, read by s20's
#: block and the digest, and a three-hourly job rewriting it would move when
#: the News row is written. This row is the TOOL FAMILY's and the Self block's.
SUMMARY_KEY = "briefing.summary"

#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
#: **REWRITE-PLAN 6.4 SAYS "priority 2", WHICH IS TODAY'S NIGHTLY PRIORITY**;
#: brief 170 re-reads it as AMBIENT deliberately, so the summary runs sooner
#: than a nightly faculty would while staying behind the gateway's speech hold
#: (`_check_ambient_hold` refuses tier A at priority >= 1 while the robot
#: speaks) and abortable for his voice. Recorded because a reader comparing
#: this to REWRITE-PLAN will see "2" and think nothing changed.
SUMMARY_PRIORITY = 1
SUMMARY_DEADLINE_S = 60.0

#: BRIEF 409: THE SUMMARISE JOB'S OWN LAST OUTCOME, SEPARATE FROM THE ROW.
#: At 2026-11-08 07:20:05Z `briefing_summarize` was held by the gateway's
#: speech hold (`AmbientHeld`) and wrote `state.briefing.summary` as
#: `no_news`, `reason: held` OVER A FRESH SUMMARY; `apply_family` read that
#: row, withdrew `briefing_read`, a realign followed (23 tools to 22), and the
#: 07:37 boot found no fresh row -- about three hours with no way to ask the
#: robot for the news, over a run that never asked the model anything. A hold
#: is not a result. So the summary row is written by exactly two outcomes --
#: a SUMMARY, and a fetch that ran and FOUND NOTHING (`no items`) -- and every
#: other outcome (held, aborted for his voice, timeout, a refused or failed
#: call, an empty reply, no gateway, no or stale cache) leaves the row exactly
#: as it was and records itself HERE instead, so the row's freshness stays
#: the row's own window and the family follows it.
LAST_RUN_KEY = "briefing.last_run"

#: The `outcome` words `state.briefing.last_run` and the job's ledger row use.
OUTCOME_SUMMARISED = "summarised"
OUTCOME_NO_NEWS = "no_news"
OUTCOME_HELD = "held"
OUTCOME_TIMEOUT = "timeout"
OUTCOME_UNAVAILABLE = "unavailable"
OUTCOME_KEPT = "kept"

#: BRIEF 563: A HELD RUN WAITS OUT THE HOLD INSIDE THE RUN AND ASKS AGAIN.
#: 409 answered a hold by re-arming the job 60 s on, up to thirty times, a
#: loop of calls ended by a counter: a long conversation spent all thirty and
#: lost the briefing. Now a hold is ONE sleeping wait on the gateway's own
#: signal (`ModelGateway.ambient_hold`, the scheduler's `SpeechHold`, its
#: `on_release`; `scheduler.hold.until_released`), then the call again, for
#: as long as this briefing is of use. No counter caps it; THE BOUND DOES.
#:
#: THE BOUND: this job has no schedule of its own (it is armed by
#: `briefing_fetch`'s trigger), so the bound is the NEXT SCHEDULED BRIEFING,
#: the next `FETCH_CRON` fire of `briefing_fetch` on the scheduler
#: (`next_briefing`, wired by the supervisor; `FETCH_CRON.next_after(now)` in
#: the clock's zone when there is no scheduler). That fetch writes a newer
#: cache and triggers a summary of its own, so a summary of this cache asked
#: after it is of no use. The bound ends the wait before that fetch's trigger
#: can find this run still in flight ("already running").
#:
#: The job's wall cap therefore covers the longest gap between two fetch
#: fires plus the call's own budget (`SUMMARIZE_HELD_CAP_S`), or the scheduler
#: would cancel a wait the bound still allows.


def _cron_max_gap_s(line: str) -> float:
    """The longest gap between two consecutive fires of `line`, over a week of
    wall minutes (naive, so a zone's shift is not in it)."""
    import datetime as _dt

    from ..scheduler.cron import CronSpec

    spec = CronSpec.parse(line)
    at = spec.next_after(_dt.datetime(2001, 1, 1))
    end = at + _dt.timedelta(days=8)
    gap = 0.0
    while at < end:
        nxt = spec.next_after(at)
        gap = max(gap, (nxt - at).total_seconds())
        at = nxt
    return gap


#: The longest a held run can be of use: the longest gap between two
#: `FETCH_CRON` fires (three hours for `17 */3`).
FETCH_GAP_S = _cron_max_gap_s(FETCH_CRON)
#: The summarise job's wall cap on the scheduler: a whole held wait to the
#: bound, then one call under `SUMMARIZE_WALL_CAP_S`. `SUMMARIZE_WALL_CAP_S`
#: stays the un-held run's span, which is what `tools/job_grid.py` counts.
SUMMARIZE_HELD_CAP_S = FETCH_GAP_S + SUMMARIZE_WALL_CAP_S


def split_sources(value: str | None) -> tuple[str, ...]:
    """`a, b ,c` to `("a", "b", "c")`. Empty and whitespace give ``()``."""
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


def partition_sources(entries: tuple[str, ...]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """`(urls, weather_site_codes)`. TASK 170 STEP 3.

    The weather entries are separated BEFORE the probe sees them, because the
    probe GETs its first source and `weather:s0000775` is not a URL -- a probe
    handed it would report the briefing unreachable while seventeen feeds
    worked. The scheme is recognised here and nowhere else.

    An entry that is neither a URL nor a known scheme is dropped from both
    lists AND counted by the caller, never silently: the brief's own warning is
    that "an unknown entry would silently contribute nothing beside seventeen
    that work".
    """
    urls: list[str] = []
    codes: list[str] = []
    for entry in entries:
        if entry.lower().startswith(WEATHER_PREFIX):
            code = entry[len(WEATHER_PREFIX):].strip()
            if code:
                codes.append(code)
        elif entry.lower().startswith(("http://", "https://")):
            urls.append(entry)
    return tuple(urls), tuple(codes)


def calendar_sources(entries: tuple[str, ...]) -> tuple[ical.CalendarSource, ...]:
    """BRIEF 514: the `ical:[public:]<name>=<url>` entries, in configured order.

    A duplicate name keeps its first entry: the name is the calendar's only
    identity in every row and log line, so two calendars may not share one.
    """
    out: list[ical.CalendarSource] = []
    seen: set[str] = set()
    for entry in entries:
        cal = ical.parse_entry(entry)
        if cal is not None and cal.name not in seen:
            seen.add(cal.name)
            out.append(cal)
    return tuple(out)


def unknown_sources(entries: tuple[str, ...]) -> tuple[str, ...]:
    """Entries `partition_sources` recognises as NEITHER. Counted, not dropped.

    Returned as the SCHEME only (up to the first `:`), never the whole entry: a
    misconfigured line could carry a private calendar URL, and this number goes
    into a ledger row.
    """
    urls, codes = partition_sources(entries)
    known = set(urls) | {f"{WEATHER_PREFIX}{c}" for c in codes}
    out: list[str] = []
    for entry in entries:
        if (entry in known or entry.lower().startswith(WEATHER_PREFIX)
                or ical.parse_entry(entry) is not None):
            continue
        scheme, sep, _ = entry.partition(":")
        out.append(f"{scheme}:" if sep else "(no scheme)")
    return tuple(out)


class BriefingProbe:
    """`GET` the *first* configured source, and report what it did.

    The first and not all of them: the probe answers "can this box reach the
    news at all", which is one request. A source that is individually down is
    the fetch job's problem and lands in `state.briefing`, not in the
    reachability of the integration.
    """

    def __init__(
        self,
        sources: tuple[str, ...],
        *,
        timeout_s: float = PROBE_TIMEOUT_S,
        transport: Any = None,
    ) -> None:
        self.sources = sources
        self.timeout_s = timeout_s
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    def _open(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=self.timeout_s, transport=self._transport, follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            client, self._client = self._client, None
            await client.aclose()

    async def __call__(self) -> ProbeOutcome:
        if not self.sources:
            # Not an error. There is nothing configured to be unreachable.
            return ProbeOutcome.absent("no sources configured")
        #: ONE URL DECIDES THIS ROW, AND THE ROW SAYS SO (gx10-1's design point
        #: on the 170 port, ruled here as the owner): the probe GETs
        #: `sources[0]` and nothing else, which is a cheap liveness answer to
        #: "can this box reach the news at all" and is NOT a check that the
        #: other sixteen resolve. That check is the FETCH's, which reads every
        #: source and records `ok` and `failed` per run. Both messages carry
        #: `1 of N` so a reader of `/health` cannot take either for the other:
        #: a green row over sixteen dead feeds and a red row over sixteen live
        #: ones are both reachable states of this design.
        first = self.sources[0]
        of_n = f"1 of {len(self.sources)} source(s) probed; the fetch reads them all"
        try:
            response = await self._open().get(first, timeout=self.timeout_s)
        except (httpx.HTTPError, OSError) as exc:
            return ProbeOutcome.down(
                f"{type(exc).__name__}: {exc}",
                detail=f"{sanitize_error(_host(first))} is unreachable ({of_n})",
            )
        if response.status_code >= 400:
            return ProbeOutcome.down(
                f"HTTP {response.status_code} from {sanitize_error(_host(first))}"
                f" ({of_n})"
            )
        return ProbeOutcome.reachable(
            f"{sanitize_error(_host(first))} answered HTTP {response.status_code}"
            f" ({of_n})"
        )


def _retry_after_s(headers: Any) -> float | None:
    """`Retry-After` in SECONDS form, or None.

    TASK 175. The HTTP-date form is treated as ABSENT by the brief's rule, and
    that is right for a reason beyond brevity: parsing a date here would mix
    the host's clock with ours, and a quantity aged across two clock domains
    is silently inert (139.3's told_silent damper).
    """
    raw = headers.get("retry-after")
    if raw is None:
        return None
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError):
        return None          # an HTTP-date, or junk: absent by rule
    return seconds if seconds >= 0.0 else None


def _ratelimit_reset_s(headers: Any) -> float | None:
    """Seconds until this host's rate window ends, per its own header.

    Derived in results 175 section 2: `x-ratelimit-reset` counts down in whole
    seconds to a boundary, two readings 0.721 s apart implying the same
    boundary to 0.279 s, and the next window 60.110 s later.
    """
    raw = headers.get("x-ratelimit-reset")
    if raw is None:
        return None
    try:
        seconds = float(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0.0 else None


def _out_of_allowance(headers: Any, status: int) -> bool:
    """Has this host told us we have nothing left?

    TWO INDEPENDENT SIGNALS, and the first is why the fix works at all: on the
    production row position 7 answered **200** carrying `remaining 0.0` and
    `reset 43`, so the loop can know positions 8-10 must wait BEFORE it sends
    them. Waiting only on a 429 would spend a failed request to learn what the
    successful one already said.
    """
    if status == 429:
        return True
    raw = headers.get("x-ratelimit-remaining")
    if raw is None:
        return False
    try:
        return float(str(raw).strip()) <= 0.0
    except (TypeError, ValueError):
        return False


def _header_notes(headers: Any) -> dict[str, Any]:
    """The rate headers onto the row, when PRESENT.

    TASK 175's writer-side item. `Retry-After` and the `X-Ratelimit-*` family
    were captured nowhere before this, so the quantity every pacing decision
    turns on could not be bounded to an instant by any reader -- the same
    shape as `rest_factor`'s missing column and 153 B's missing row. Recorded
    only when present, so an absent header and an unrecorded one are not the
    same blank; headers and statuses only, never bodies.
    """
    notes: dict[str, Any] = {}
    for key, name in (("retry-after", "retry_after"),
                      ("x-ratelimit-remaining", "ratelimit_remaining"),
                      ("x-ratelimit-reset", "ratelimit_reset")):
        raw = headers.get(key)
        if raw is not None:
            notes[name] = str(raw)
    return notes


def _robot_zone() -> Any:
    """His timezone: the robot's own (`store/boundary.py`), never the box's."""
    from ..store.boundary import robot_zone

    return robot_zone()


def _host(url: str) -> str:
    """The scheme and host of a URL, with the path, query and userinfo gone."""
    try:
        parsed = httpx.URL(url)
    except Exception:  # noqa: BLE001 - a junk source is still a string
        return sanitize_error(url)
    return f"{parsed.scheme}://{parsed.host}"


# ------------------------------------------------------------ the headlines

#: `<item>...</item>` (RSS) or `<entry>...</entry>` (Atom), and the `<title>`
#: inside one. Two small regexes rather than a parser: the port has no feed
#: dependency, the body is capped at `MAX_SOURCE_BYTES` before it is looked at,
#: and what the summary needs from a feed is its headlines. Anything that does
#: not match yields no items, which is the "no news today" path (D10) and not
#: an error -- a source that stopped being a feed is exactly the case s21's
#: `exit 1 with no write` handled badly.
_ENTRY_RE = re.compile(r"<(item|entry)\b.*?</\1>", re.IGNORECASE | re.DOTALL)
_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_CDATA_RE = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.DOTALL)
#: BRIEF 730 (2): THE ITEM'S LINK, so a story can be read before it is told.
#: RSS `<link>url</link>`; Atom `<link href="url"/>`, its `rel="alternate"` (or
#: no `rel`) the page, never `self`, `enclosure` or `replies`.
_RSS_LINK_RE = re.compile(r"<link\b[^>]*>(.*?)</link>", re.IGNORECASE | re.DOTALL)
_ATOM_LINK_RE = re.compile(r"<link\b([^>]*)/?>", re.IGNORECASE)
_HREF_RE = re.compile(r"""\bhref\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
_REL_RE = re.compile(r"""\brel\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
LINK_CHARS = 500
_TAG_RE = re.compile(r"<[^>]+>")


def parse_items(body: bytes | str, source: str, *,
                limit: int = ITEMS_PER_SOURCE,
                url: str | None = None) -> list[dict[str, str]]:
    """The headlines in one feed body, in feed order, at most `limit`.

    Titles, and (BRIEF 730 (2)) each item's page link when the feed gives one,
    so a story can be read before it is told (`mind.feed`). The port's cache
    is what the nightly summary reads, and s21's prompt is over headlines
    ("5-7 stories" from "top 30"); a body and a date are still not kept.

    **TASK 216: EACH ITEM CARRIES WHAT ITS FEED IS ABOUT, AND IT HAS TO BE
    STAMPED HERE.** `source` is `scheme://host` (`_host`), so by the time an
    item reaches `mind/briefing.items` the PATH is gone -- and the path is the
    only thing that tells `/r/canucks/` from `/r/Music/`, four feeds that
    share the host `www.reddit.com` and carry four different kinds. Keyed on
    the host downstream, Ryan's hockey feed is indistinguishable from his
    music one, which is one of the two kinds he said he never sees. So the
    topic is derived from the FULL URL at the one place that still has it.

    `url` falls back to `source` so a caller that has only the host still gets
    a host-keyed answer rather than an exception; the live call passes the
    URL. The topic vocabulary has ONE owner, `mind.briefing`, imported inside
    the function as every other `mind` import in `brain` is.

    The field is `topic` and NOT `kind`: `kind` is already taken on the
    per-source RESULT row for the fetch's own transport kind
    (`rk.BRIEFING_KIND_RSS`), and a second meaning under one name is a counter
    changing meaning under a fixed name.
    """
    from mind.briefing import feed_topic

    topic = feed_topic(url if url is not None else source)
    if isinstance(body, bytes):
        text = body.decode("utf-8", "replace")
    else:
        text = str(body or "")
    out: list[dict[str, str]] = []
    for match in _ENTRY_RE.finditer(text):
        found = _TITLE_RE.search(match.group(0))
        if not found:
            continue
        title = _clean(found.group(1))
        if not title:
            continue
        link = item_link(match.group(0))
        out.append({"title": title[:TITLE_CHARS], "source": source,
                    "topic": topic, **({"link": link} if link else {})})
        if len(out) >= limit:
            break
    return out


def item_link(entry: str) -> str:
    """BRIEF 730 (2): one `<item>`'s or `<entry>`'s page link, or "". An http(s)
    URL only; anything else is no link."""
    for found in _RSS_LINK_RE.finditer(entry):
        url = _clean(found.group(1))
        if url.startswith(("http://", "https://")):
            return url[:LINK_CHARS]
    for found in _ATOM_LINK_RE.finditer(entry):
        attrs = found.group(1)
        rel = _REL_RE.search(attrs)
        if rel and rel.group(1).strip().lower() != "alternate":
            continue
        href = _HREF_RE.search(attrs)
        url = html.unescape(href.group(1)).strip() if href else ""
        if url.startswith(("http://", "https://")):
            return url[:LINK_CHARS]
    return ""


def _clean(raw: str) -> str:
    """CDATA out, tags out, entities decoded, tags out again, space collapsed.

    Twice, because a feed may carry markup either way -- a real `<b>` inside a
    CDATA block, or an escaped `&lt;b&gt;` in an Atom `type="html"` title -- and
    a headline is a stranger's string on its way into a `state` row and then
    into a model call. Neither form should arrive as tags.
    """
    text = _TAG_RE.sub(" ", _CDATA_RE.sub(r"\1", raw))
    return " ".join(_TAG_RE.sub(" ", html.unescape(text)).split())


def build(
    env: IntegrationEnv,
    *,
    timeout_s: float = PROBE_TIMEOUT_S,
    transport: Any = None,
) -> Integration:
    """The integration. **`families` STAYS EMPTY, and that is step 2's point.**

    `IntegrationRunner` registers every family in this dict on the probe's
    first success and withdraws it on the first failure, which is the right
    rule for Home Assistant and Roon and the WRONG one here: `cbc.ca`
    answering says the box can reach the news, not that there is a briefing to
    read. The `briefing` family is applied by `apply_family` from the two jobs
    instead, keyed on `state.briefing.summary`'s freshness (the ruling,
    2026-10-14). An empty dict here is therefore load-bearing, not a stub.
    """
    entries = split_sources(env.get(SOURCES_KEY))
    #: TASK 170 STEP 3: the probe gets the URLs ONLY. It GETs its first source
    #: to answer "can this box reach the news at all", and `weather:s0000775`
    #: is not a URL -- a probe handed it would report the briefing unreachable
    #: while seventeen feeds worked.
    sources, weather = partition_sources(entries)
    probe = BriefingProbe(sources, timeout_s=timeout_s, transport=transport)
    #: Carried on the probe because `fetch_handler` already takes it, and a
    #: second parameter threaded through `build` -> supervisor -> handler would
    #: be a third place to keep them in step.
    probe.weather = weather
    probe.unknown = unknown_sources(entries)
    #: BRIEF 514: the calendars. Their URLs never reach the probe, a row or a
    #: log line; `CalendarSource`'s repr leaves the URL out.
    probe.calendars = calendar_sources(entries)
    integration = Integration(
        name=NAME,
        probe=probe,
        families={},
        unavailable_line=UNAVAILABLE_LINE,
        aclose=probe.aclose,
    )
    integration.status.family = None
    log.info("integrations: briefing with %d feed(s), %d weather source(s), "
             "%d calendar(s)%s",
             len(sources), len(weather), len(probe.calendars),
             f", {len(probe.unknown)} unrecognised ({', '.join(probe.unknown)})"
             if probe.unknown else "")
    return integration


# --------------------------------------------------------------- the weather

#: The old script's own regex, with the site code substituted in. The EC path
#: carries a TIMESTAMP, so the filename cannot be constructed -- it is
#: discovered by listing the hour directory. That is the part of the port a
#: reader is most likely to simplify away.
def _weather_name_re(site_code: str) -> re.Pattern[str]:
    return re.compile(
        rf'"([0-9]+T[0-9.]+Z_MSC_CitypageWeather_{re.escape(site_code)}_en\.xml)"'
    )


def _float_or_none(text: str | None) -> float | None:
    try:
        return float(text) if text not in (None, "") else None
    except (TypeError, ValueError):
        return None


def parse_weather(xml_bytes: bytes, site_code: str) -> dict[str, Any]:
    """Environment Canada citypage XML to the cache's weather item. PURE.

    Ported from the old robot's `fetch_weather` (`update-cache.py:50-112`) with
    ONE deliberate change, and it is a bug fix rather than a port decision:

        feels = cc.find("windChill") or cc.find("humidex")     # the original

    **AN `Element` WITH NO CHILDREN IS FALSEY**, so a childless `<windChill>`
    -- which is what EC publishes when there is a wind chill value and no
    nested elements -- falls through to `humidex` and reports the wrong
    quantity under the right name. It gives the answer you want most of the
    year in Victoria, which is why it survived; it is not doing what it reads
    as. `is not None` here, and a test drives exactly that element shape.

    Never raises on a shape it does not recognise: a missing block yields a
    missing key, because a briefing that cannot read the forecast should still
    carry the temperature.
    """
    import xml.etree.ElementTree as ET  # noqa: N817 - the stdlib's own alias

    root = ET.fromstring(xml_bytes)  # noqa: S314 - EC's own XML, byte-capped
    out: dict[str, Any] = {
        "kind": "weather",
        "source": "environment-canada",
        "site_code": site_code,
    }

    cc = root.find("currentConditions")
    if cc is not None:
        temp_el = cc.find("temperature")
        #: `is not None`, NOT `or` -- see the docstring.
        feels_el = cc.find("windChill")
        if feels_el is None:
            feels_el = cc.find("humidex")
        wind = cc.find("wind")
        humidity = cc.findtext("relativeHumidity")
        out["current"] = {
            "condition": cc.findtext("condition"),
            "temperature_c": _float_or_none(temp_el.text if temp_el is not None else None),
            "feels_like_c": _float_or_none(feels_el.text if feels_el is not None else None),
            "feels_like_kind": (feels_el.tag if feels_el is not None else None),
            "humidity_pct": int(humidity) if (humidity or "").strip().isdigit() else None,
            "wind": (
                f"{wind.findtext('speed') or '?'} km/h "
                f"{wind.findtext('direction') or ''}"
            ).strip() if wind is not None else None,
            "observed_at": cc.findtext("dateTime[@zone='UTC']/timeStamp"),
        }

    forecasts: list[dict[str, Any]] = []
    group = root.find("forecastGroup")
    if group is not None:
        for forecast in group.findall("forecast")[:WEATHER_FORECASTS]:
            period = forecast.find("period")
            temps = forecast.find("temperatures")
            high = temps.findtext("temperature[@class='high']") if temps is not None else None
            low = temps.findtext("temperature[@class='low']") if temps is not None else None
            pop = forecast.findtext("abbreviatedForecast/pop")
            forecasts.append({
                "period": period.get("textForecastName") if period is not None else None,
                "summary": _clean(forecast.findtext("textSummary") or "")[:TITLE_CHARS],
                "temp_high_c": _float_or_none(high),
                "temp_low_c": _float_or_none(low),
                "pop_pct": int(pop) if (pop or "").strip().isdigit() else None,
            })
    out["forecast"] = forecasts
    #: The headline the briefing reads first, built here so the tool and the
    #: Self block do not each render their own sentence from the same fields.
    out["title"] = weather_title(out)
    return out


def weather_title(item: Mapping[str, Any]) -> str:
    """One line: the condition, the temperature and what it feels like."""
    current = item.get("current") or {}
    bits: list[str] = []
    condition = current.get("condition")
    if condition:
        bits.append(str(condition))
    temp = current.get("temperature_c")
    if temp is not None:
        bits.append(f"{temp:.0f}C")
    feels = current.get("feels_like_c")
    if feels is not None and temp is not None and abs(float(feels) - float(temp)) >= 1.0:
        bits.append(f"feels {float(feels):.0f}C")
    forecast = (item.get("forecast") or [{}])[0]
    if forecast.get("summary"):
        bits.append(str(forecast["summary"]))
    return "Victoria: " + ", ".join(bits) if bits else "Victoria: weather unavailable"


async def fetch_weather(client: Any, site_code: str, *, now: Any) -> dict[str, Any]:
    """The EC fetch, ported. Discovers the filename; falls back one hour.

    **The old script raised `RuntimeError` when no file matched and that was its
    ONE hard failure** (it exited non-zero and the whole cache update died).
    Brief 170 step 3 says deliberately not to carry that: the exception is
    raised here and the CALLER records a skip, so a briefing with seventeen
    working feeds and a quiet datamart still has a briefing.
    """
    pattern = _weather_name_re(site_code)
    hour = ""
    matches: list[str] = []
    for delta in (0, -1):
        hour = f"{(now().hour + delta) % 24:02d}"
        try:
            response = await client.get(
                f"{EC_BASE}/{hour}/", timeout=WEATHER_TIMEOUT_S,
                headers={"User-Agent": USER_AGENT})
        except (httpx.HTTPError, OSError):
            continue
        if response.status_code >= 400:
            continue
        listing = response.content[:WEATHER_LISTING_BYTES].decode("utf-8", errors="replace")
        matches = pattern.findall(listing)
        if matches:
            break
    if not matches:
        raise LookupError(
            f"no {site_code} citypage XML in hour {now().hour:02d} or the one before")
    name = sorted(matches)[-1]
    response = await client.get(f"{EC_BASE}/{hour}/{name}",
                                timeout=WEATHER_TIMEOUT_S,
                                headers={"User-Agent": USER_AGENT})
    response.raise_for_status()
    return parse_weather(response.content[:MAX_SOURCE_BYTES], site_code)


# ------------------------------------------- the per-source record [task 182]

#: TASK 182 STEP 2. WHAT THE ROW COULD NOT SAY.
#:
#: Measured on the live store 2026-10-14 (step 1 of brief 182): 263
#: `briefing_fetch` ledger rows, 2026-09-06T16:17Z..2026-10-14T22:20Z, every
#: one carrying aggregates only --
#:
#:     {'job': 'briefing_fetch', 'status': 'fetched', 'ok': 18, 'sources': 18,
#:      'items': 86, 'weather_sources': 1, 'weather_ok': 1, ...}
#:
#: -- and `$.sources` is a COUNT (18), not a list: **zero** of the 263 rows
#: have it as a JSON array. So `ok 15 of 18` was recoverable and "WHICH three
#: feeds failed, and how" was not. The only place that answer ever existed was
#: `state.briefing.cache`, which the next fetch three hours later overwrites.
#: This list is the per-source half of the same row.
#:
#: **THE SIZE BOUND IS THE SOURCE COUNT, AND NOTHING ELSE.** One entry per
#: `results` row, at most eight small scalars per entry, nothing nested and no
#: string that comes from a feed's body -- so the list is O(sources) and
#: cannot grow with what the feeds publish. The only variable-length field is
#: `host`, a hostname.
#:
#: MEASURED, not estimated, on the eighteen-source shape the live box runs
#: (17 rss + 1 weather; `tests/rules/test_integrations_briefing_music.py`
#: asserts these figures so they cannot go stale), compact JSON:
#:
#:     18 entries, longest entry            105 B  (17-character hostname)
#:     the per_source list                1,888 B
#:     the whole ledger row               2,077 B
#:     the row it replaces                  175 B
#:
#: So the bound at eighteen sources is about **2.1 kB per fetch**, eight
#: fetches a day, ~16.6 kB/day on a table that is never pruned
#: (`docs/contracts/store.md` rule 2) and 3.2 percent of the store socket's
#: real 64 KiB line limit (`tests/rules/test_store_line_limit.py`). That
#: comparison is why the entry carries no `bytes`, no rate headers, and above
#: all no `error` MESSAGE.
#:
#: **ABSENT IS A KEY THAT IS NOT THERE. NEVER `null`.** Chosen, and stated
#: here because a reader must be able to tell "did not apply" from "measured
#: zero": a weather entry has no HTTP status at all, a source that was never
#: asked has no `elapsed_s`, and a first request waits for nothing. Writing
#: `null` would destroy the distinction from BOTH sides -- `dict.get(k, 0)`
#: cannot tell a null from a zero, and `json_extract` returns NULL for a
#: missing path and for a JSON null alike. Omission at least leaves
#: `k in entry` decidable in Python, which is where the test asserts it. It is
#: also the convention this module already keeps: `_header_notes` records a
#: header "only when PRESENT, so an absent header and an unrecorded one are
#: not the same blank", and `waited_s` is already absent on an unpaced
#: request. One module, one rule.

#: What `host` says when a source string has no hostname. A LITERAL, because
#: the alternative is the string itself: `_host`'s own fallback is
#: `sanitize_error(url)`, which keeps the PATH, and a path is the one thing
#: this field may never contain.
UNPARSABLE_HOST = "(unparsable)"


def per_source_host(url: str) -> str:
    """A source URL's HOSTNAME and nothing else.

    `urlsplit(...).hostname` and deliberately not `_host`, which returns
    `scheme://host`, and emphatically not the URL: a briefing source is a feed
    URL that may carry a key in its query string -- which is why
    `sanitize_error` exists at all -- and this value goes into a never-pruned
    row and onto a printed table.
    """
    try:
        host = urllib.parse.urlsplit(url).hostname
    except ValueError:
        return UNPARSABLE_HOST
    return host or UNPARSABLE_HOST


def per_source_entry(row: Mapping[str, Any]) -> dict[str, Any]:
    """One `results` row as its declared ledger entry.

    BUILT KEY BY KEY, never copied-then-pruned. The `results` rows also carry
    `source` (a `scheme://host`), `bytes`, `truncated`, the three rate
    headers, `would_wait_s`, `retry_skipped` and `error` -- a sanitized
    exception MESSAGE -- and the cache row's sibling `items` is a list of
    headlines. A list built by copying a row and deleting what it must not
    hold is one forgotten `del` away from putting a feed's text in `ledger`;
    building the entry forward means a field added to `results` tomorrow
    reaches the row only if somebody adds it HERE.

    `status` IS A CLASS OR A STATUS, NEVER A MESSAGE. Both writers build their
    error field as `sanitize_error(f"{type(exc).__name__}: {exc}")`, so the
    head before the first colon is the exception class and the tail is the
    body; only the head travels.
    """
    entry: dict[str, Any] = {
        #: `host` and `kind` are written by the loop for every row, so these
        #: read the key rather than defaulting -- a `.get(k, "rss")` here
        #: would report a shape it had not measured.
        rk.BRIEFING_SOURCE_HOST: (
            row[rk.BRIEFING_SOURCE_HOST] if rk.BRIEFING_SOURCE_HOST in row
            else UNPARSABLE_HOST),
        rk.BRIEFING_SOURCE_KIND: (
            row[rk.BRIEFING_SOURCE_KIND] if rk.BRIEFING_SOURCE_KIND in row
            else rk.BRIEFING_KIND_RSS),
        rk.BRIEFING_SOURCE_OK: bool(row.get("ok")),
        rk.BRIEFING_SOURCE_ITEMS: int(row.get("items") or 0),
        #: A COUNT, bounded by `MAX_RETRIES_PER_SOURCE` (1 today), and not the
        #: `True` the `results` row carries: a flag cannot say whether one
        #: second attempt happened or five did, and the count's 0 is a
        #: measurement rather than a blank -- every source is asked once, so
        #: "retried zero times" always applies and the key is always present.
        rk.BRIEFING_SOURCE_RETRIED: 1 if row.get("retried") else 0,
    }
    #: PRESENCE, not a default -- see the omit-not-null note above.
    if rk.BRIEFING_SOURCE_STATUS in row:
        entry[rk.BRIEFING_SOURCE_STATUS] = row[rk.BRIEFING_SOURCE_STATUS]
    elif "error" in row:
        entry[rk.BRIEFING_SOURCE_STATUS] = str(row["error"]).split(":", 1)[0].strip()
    elif "skipped" in row:
        #: NEVER ASKED, so there is no status and no error. The reason is this
        #: module's own literal (`wall_cap`), not a stranger's string, and it
        #: is marked as a skip so it cannot be read as an HTTP outcome.
        entry[rk.BRIEFING_SOURCE_STATUS] = f"skipped:{row['skipped']}"
    for key in (rk.BRIEFING_SOURCE_WAITED_S, rk.BRIEFING_SOURCE_ELAPSED_S):
        if key in row:
            entry[key] = row[key]
    return entry


def per_source_list(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The declared per-source list for one fill, in fetch order.

    Asserted against `rk.BRIEFING_PER_SOURCE_KEYS` here and not only in a
    test: a key outside the set is a leak, and the cheapest place to stop one
    is before the row is written.
    """
    out = [per_source_entry(r) for r in results]
    for entry in out:
        extra = set(entry) - set(rk.BRIEFING_PER_SOURCE_KEYS)
        assert not extra, f"per-source entry carries undeclared keys: {sorted(extra)}"
    return out


# ------------------------------------------------------------- the fetch job


def fetch_handler(
    integration: Integration,
    probe: BriefingProbe,
    *,
    store: Any = None,
    writer: str = "brain.integrations",
    clock: Any = None,
    #: TASK 175: the DURATION clock and the sleep, injected SEPARATELY from
    #: `clock`. `clock` is a WALL clock returning datetimes and is where the
    #: record's stamps come from; pacing measures ELAPSED, and a quantity aged
    #: across two clock domains is silently inert. So the wait has its own
    #: monotonic source and its own sleep, and a test injects both rather than
    #: sleeping -- no test here waits on a real second.
    monotonic: Any = None,
    sleep: Any = None,
    #: TASK 170 STEP 2: the LEAVING edge. This job has a cron of its own and
    #: runs whether or not a summary did, so it is the only thing that
    #: reliably fires after a summary has gone stale; `apply_family` withdraws
    #: the family there. `None` in a test that is not about the registry.
    registry: Any = None,
):
    """`briefing_fetch`: consult reachability, then fetch, then record.

    Plan 705-707. The consult is first and it is the whole point: a job that
    fetches anyway and fails is a job whose `jobs` row says `error` every three
    hours for a house that simply has no news feed configured. This one records
    "skipped, unreachable" (or "skipped, no sources configured") as a `ledger`
    row with `source = "integration"` and returns, so the row stays `success`
    and the reason is in the record.
    """
    import asyncio as _asyncio
    import datetime as _dt
    import time as _time

    now = clock or (lambda: _dt.datetime.now(_dt.UTC))
    #: TASK 175, `time.monotonic` and not the wall clock on purpose: an NTP
    #: step or a DST edge must not turn a 43-second wait into an hour.
    elapsed = monotonic or _time.monotonic
    pause = sleep if sleep is not None else _asyncio.sleep

    def _record(payload: dict[str, Any]) -> None:
        if store is None:
            return
        try:
            store.append("ledger", {"source": "integration", "json": payload}, writer=writer)
        except Exception:  # noqa: BLE001 - the job is worth more than the row
            log.warning("briefing: ledger append failed", exc_info=True)

    async def run() -> dict[str, Any]:
        try:
            return await _run()
        finally:
            #: `finally`, so a fetch that raises still re-evaluates: a stale
            #: summary must not keep its tool because the feeds went down.
            apply_family(registry, store, clock=clock)

    async def _run() -> dict[str, Any]:
        status = integration.status
        assert status is not None
        calendars = tuple(getattr(probe, "calendars", ()) or ())
        if not (probe.sources or calendars):
            outcome = {"job": "briefing_fetch", "status": "skipped",
                       "reason": "no sources configured"}
            _record(outcome)
            log.info("briefing fetch: skipped, no sources configured")
            return outcome
        #: BRIEF 514: the probe GETs the first FEED; with calendars and no feed
        #: there is nothing for it to have answered, and the calendars are
        #: fetched on their own discipline below.
        if probe.sources and not status.reachable:
            outcome = {
                "job": "briefing_fetch",
                "status": "skipped",
                "reason": "unreachable",
                "detail": status.detail,
            }
            _record(outcome)
            log.info("briefing fetch: skipped, unreachable (%s)", status.detail)
            return outcome

        results: list[dict[str, Any]] = []
        collected: list[dict[str, Any]] = []
        #: TASK 175: the wall budget. `scheduler.py:389` CANCELS this handler
        #: at `FETCH_WALL_CAP_S`, so a wait that crosses the cap costs the
        #: whole row and not a partial one. The loop stops waiting instead.
        wall_deadline = elapsed() + max(0.0, FETCH_WALL_CAP_S - WALL_CAP_MARGIN_S)
        #: host -> the monotonic instant that host said we may ask again.
        host_ready_at: dict[str, float] = {}
        client = probe._open()  # noqa: SLF001 - one client per integration, on purpose

        #: TASK 170 STEP 3: THE WEATHER FIRST, and a failure here is a recorded
        #: skip rather than an exit. The old script's `RuntimeError` was its one
        #: hard failure and took the whole cache update with it; brief 170 says
        #: deliberately not to carry that, so seventeen working feeds still
        #: produce a briefing when the datamart is quiet.
        for code in getattr(probe, "weather", ()):
            #: TASK 182: `host` IS THE `source` VALUE VERBATIM --
            #: `weather:s0000775`, the station identifier this module has
            #: written since 170 -- and not a hostname. `dd.weather.gc.ca` is
            #: the same string for every station on earth and would name the
            #: datamart rather than the source, so the existing convention is
            #: PRESERVED rather than re-chosen.
            row: dict[str, Any] = {"source": f"{WEATHER_PREFIX}{code}",
                                   "kind": rk.BRIEFING_KIND_WEATHER}
            row[rk.BRIEFING_SOURCE_HOST] = row["source"]
            began = elapsed()
            try:
                item = await fetch_weather(client, code, now=now)
                collected.append(item)
                row.update(ok=True, items=1)
            except (LookupError, httpx.HTTPError, OSError, ValueError) as exc:
                #: `ValueError` covers `ElementTree.ParseError`, which is a
                #: subclass of it -- a datamart file that is not XML is a skip,
                #: not a traceback.
                row.update(ok=False, items=0,
                           error=sanitize_error(f"{type(exc).__name__}: {exc}"))
                log.info("briefing fetch: weather %s skipped (%s)", code,
                         type(exc).__name__)
            #: Both branches ASKED, so both have an elapsed. `fetch_weather`
            #: makes up to three requests (the listing, one hour back, the
            #: file), so this is the whole source and not one GET.
            row[rk.BRIEFING_SOURCE_ELAPSED_S] = round(elapsed() - began, 3)
            results.append(row)

        #: BRIEF 514: THE CALENDARS, after the weather and before the feeds, each
        #: a per-source row under its LABEL (`ical:<name>`) and never its URL.
        #: A calendar that fails is a row that says so and the briefing goes on.
        events: list[dict[str, Any]] = []
        calendar_status: list[dict[str, Any]] = []
        win_start, win_end = ical.window(now(), _robot_zone())
        for cal in calendars:
            row = {"source": cal.label, rk.BRIEFING_SOURCE_HOST: cal.label,
                   "kind": rk.BRIEFING_KIND_ICAL}
            found: list[dict[str, Any]] = []
            for attempt in range(1 + MAX_RETRIES_PER_SOURCE):
                if attempt and elapsed() > wall_deadline:
                    row["retry_skipped"] = "wall_cap"
                    break
                began = elapsed()
                try:
                    with ical.fetching(cal.label):
                        response = await client.get(cal.url, timeout=FETCH_TIMEOUT_S)
                    body = response.content[:MAX_SOURCE_BYTES]
                    row.update(ok=response.status_code < 400,
                               status=response.status_code, bytes=len(body),
                               truncated=len(response.content) > len(body))
                    if row["ok"]:
                        found = ical.parse_events(
                            body.decode("utf-8", "replace"), calendar=cal.name,
                            public=cal.public, start=win_start, end=win_end,
                            tz=_robot_zone())
                except Exception as exc:  # noqa: BLE001 - one calendar never costs the briefing
                    #: THE CLASS NAME ALONE: an httpx message carries the URL.
                    row.pop("status", None)
                    row.update(ok=False, error=type(exc).__name__)
                row[rk.BRIEFING_SOURCE_ELAPSED_S] = round(elapsed() - began, 3)
                if attempt:
                    row["retried"] = True
                retryable = (not row.get("ok")
                             and (row.get("status") in (429, 500, 502, 503, 504)
                                  or "error" in row))
                if not retryable:
                    break
            row["items"] = len(found)
            if not row.get("ok"):
                log.info("briefing fetch: calendar %s not read (%s)", cal.label,
                         row.get("status", row.get("error")))
            events.extend(found)
            calendar_status.append({"name": cal.name, "public": cal.public,
                                    "ok": bool(row.get("ok")), "events": len(found)})
            results.append(row)

        async def _fetch_once(url: str, host: str, row: dict[str, Any]
                              ) -> list[dict[str, Any]] | None:
            """One request. Fills `row`, returns its items, or None on error.

            TASK 175: it also records the rate headers and updates this host's
            `host_ready_at` from whatever the host said about its allowance --
            on a 200 as readily as on a 429, which is the half that fixes the
            production case: position 7 answered 200 carrying
            `remaining 0.0, reset 43`, so positions 8-10 are paced BEFORE they
            are sent rather than after they fail.
            """
            started = elapsed()
            try:
                response = await client.get(url, timeout=FETCH_TIMEOUT_S)
            except (httpx.HTTPError, OSError) as exc:
                #: TASK 182: an elapsed even on the failure, because "it
                #: refused in 2 ms" and "it hung for 15 s" are the same
                #: `ok: False` otherwise.
                row.update(ok=False, elapsed_s=round(elapsed() - started, 3),
                           error=sanitize_error(f"{type(exc).__name__}: {exc}"))
                return None
            body = response.content[:MAX_SOURCE_BYTES]
            items = (parse_items(body, host, url=url)
                     if response.status_code < 400 else [])
            row.update(
                ok=response.status_code < 400,
                status=response.status_code,
                bytes=len(body),
                truncated=len(response.content) > len(body),
                items=len(items),
                #: TASK 182: SET HERE AND ONLY HERE, so the key is present
                #: exactly when a request was ATTEMPTED. A `wall_cap` skip
                #: therefore has no `elapsed_s` at all rather than a 0.0 that
                #: reads as an instant reply.
                elapsed_s=round(elapsed() - started, 3),
                **_header_notes(response.headers),
            )
            if _out_of_allowance(response.headers, response.status_code):
                wait = _retry_after_s(response.headers)
                if wait is None:
                    wait = _ratelimit_reset_s(response.headers)
                if wait is not None:
                    host_ready_at[host] = elapsed() + min(
                        wait + HOST_GAP_MARGIN_S, RETRY_WAIT_CAP_S)
            return items

        for url in probe.sources:
            host = _host(url)
            #: TASK 182: `host` is the HOSTNAME alone (`per_source_host`),
            #: separate from `source`'s `scheme://host`, because the ledger
            #: entry may carry neither a scheme nor anything else from the URL.
            row: dict[str, Any] = {"source": host,
                                   rk.BRIEFING_SOURCE_HOST: per_source_host(url),
                                   "kind": rk.BRIEFING_KIND_RSS}

            #: PACE FIRST, on this host's own stated window. Only a host that
            #: has said it is out of allowance is ever waited for: there is no
            #: blanket gap, because seventeen of eighteen sources never
            #: throttle us and a fixed gap would cost minutes for nothing.
            due = host_ready_at.get(host)
            if due is not None and due > elapsed():
                wait = due - elapsed()
                if elapsed() + wait > wall_deadline:
                    #: A RECORDED SKIP, NEVER A SILENT ABSENCE. The
                    #: alternative is waiting past the cap, which gets the
                    #: handler cancelled and loses every row.
                    row.update(ok=False, items=0, skipped="wall_cap",
                               would_wait_s=round(wait, 1))
                    results.append(row)
                    continue
                await pause(wait)
                row["waited_s"] = round(wait, 1)

            items = await _fetch_once(url, host, row)

            #: ONE retry, and only where a wait is both STATED and AFFORDABLE.
            if (items is not None and not row.get("ok")
                    and row.get("status") in (429, 503)
                    and MAX_RETRIES_PER_SOURCE >= 1):
                again = host_ready_at.get(host)
                if again is not None and again > elapsed():
                    wait = again - elapsed()
                    if elapsed() + wait <= wall_deadline:
                        await pause(wait)
                        waited_before = row.get("waited_s", 0.0)
                        #: TASK 182: the retry builds a FRESH row (the first
                        #: attempt's status and headers are the wrong ones to
                        #: keep), so `host` and `kind` are carried over
                        #: explicitly or the entry would lose both.
                        retried: dict[str, Any] = {
                            "source": host,
                            rk.BRIEFING_SOURCE_HOST: row[rk.BRIEFING_SOURCE_HOST],
                            "kind": row["kind"]}
                        items = await _fetch_once(url, host, retried)
                        retried["retried"] = True
                        retried["waited_s"] = round(waited_before + wait, 1)
                        row = retried
                    else:
                        row["retry_skipped"] = "wall_cap"
                        row["would_wait_s"] = round(wait, 1)

            if items:
                collected.extend(items)
            results.append(row)
        record = {
            "fetched_at": utc_iso(now()),
            "sources": results,
            # Task 18 Part D: the headlines themselves. The nightly `briefing`
            # faculty summarises these when the row is fresh and writes "no
            # news today" when it is not (D10), so a fetch that reached every
            # source and found nothing to say is a *written* fact here.
            #: Under decision 72 this cannot bind: 18 sources x
            #: ITEMS_PER_SOURCE 5 is at most 90 against MAX_ITEMS 100. It
            #: stays as a safety bound, and becomes a content decision again
            #: only past twenty sources.
            "items": collected[:MAX_ITEMS],
            "ok": sum(1 for r in results if r.get("ok")),
        }
        if calendars:
            #: BRIEF 514: present only when a calendar is configured, so a
            #: briefing without one keeps its row shape exactly.
            record["events"] = events
            record["calendars"] = calendar_status
        if store is not None:
            try:
                store.set("state", CACHE_KEY, {"json": record}, writer=writer)
            except Exception:  # noqa: BLE001
                log.warning("briefing: state.%s could not be written", CACHE_KEY, exc_info=True)
            #: BRIEF 730 (2): ONE `feed_item` ROW PER NEW TITLE (hash, title,
            #: source, topic, link, first seen), none for a repeat, off the loop.
            from mind import feed as mind_feed

            new_rows = len(await _asyncio.to_thread(
                mind_feed.record_fetch, store, record["items"],
                now=_dt.datetime.fromisoformat(
                    record["fetched_at"].replace("Z", "+00:00")).timestamp()))
            log.info("briefing fetch: %d new title(s) kept as feed rows", new_rows)
        # The ledger row carries the counts, never the headlines: `ledger` is
        # never pruned (`docs/contracts/store.md` rule 2) and eight fetches a
        # day of a hundred titles each would be the whole news cycle, twice.
        _record({"job": "briefing_fetch", "status": "fetched",
                 "fetched_at": record["fetched_at"], "ok": record["ok"],
                 "sources": len(results), "items": len(record["items"]),
                 #: TASK 170: so a reader can tell "the weather failed" from
                 #: "no weather is configured", which are the same zero in
                 #: `items` otherwise.
                 "weather_sources": len(getattr(probe, "weather", ()) or ()),
                 "weather_ok": sum(1 for r in results
                                   if r.get("kind") == rk.BRIEFING_KIND_WEATHER
                                   and r.get("ok")),
                 "unrecognised_sources": len(getattr(probe, "unknown", ()) or ()),
                 #: BRIEF 514: counts only, never a title.
                 "calendar_sources": len(calendars),
                 "calendar_ok": sum(1 for c in calendar_status if c["ok"]),
                 "calendar_events": len(events),
                 #: TASK 182 STEP 2: THE PER-SOURCE HALF. The closed key set,
                 #: the omit-not-null rule and the size bound are all stated
                 #: at `per_source_list` above; this is the one call site.
                 rk.BRIEFING_PER_SOURCE: per_source_list(results)})
        log.info("briefing fetch: %d of %d source(s) answered, %d headline(s)",
                 record["ok"], len(results), len(record["items"]))
        return record

    return run


# ------------------------------------------------- the family, on freshness

#: The one tool. `briefing_read` and not `briefing`, because the family is
#: `briefing` and a tool may not share a family's name in the console's own
#: grouping; and `_read` says it takes nothing and changes nothing.
TOOL_NAME = "briefing_read"

TOOL_DESCRIPTION = (
    "Read today's news briefing: the stories from the last fetch of the "
    "configured feeds (and the weather first, when a weather source is "
    "configured). Takes no arguments. Only call it when asked about the news, "
    "the headlines or the weather -- the summary's own age is in the answer, "
    "so say how old it is if it is not from today. When his calendars are "
    "configured the answer also carries `calendar`: today's and tomorrow's "
    "entries grouped by calendar, his own apart from public listings; call it "
    "too when he asks what is on his calendar, even when the news is old. The "
    "calendar has its own age (`calendar_stale`, `calendar_age_hours`): say so "
    "when it is stale."
)


#: BRIEF 517: THE CALENDAR'S OWN FRESHNESS, apart from the news summary's.
#: Two `FETCH_CRON` periods, the same span as `mind.briefing.FRESH_S`, but its
#: own constant and read off the cache row's own `fetched_at`: a stale or
#: failed news summary never withholds the calendar, and a stale calendar is
#: still read, saying how old it is.
CALENDAR_FRESH_S = 6 * 3600.0


def _age_s(stamp: Any, when: Any) -> float | None:
    import datetime as _dt

    try:
        then = _dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        return max(0.0, (when - then).total_seconds())
    except Exception:  # noqa: BLE001 - an unparseable stamp is an old one
        return None


def calendar_state(store: Any, *, now: Any = None) -> dict[str, Any]:
    """BRIEF 514: the cache row's calendar half, `{}` when none is configured.

    ONE READER for the tool, the family's registration and `/health`:
    `{block, configured, ok, events, fetched_at, age_s, fresh}` -- `block` the
    rendered, fenced text for the tool (with a line saying how old it is when
    it is past `CALENDAR_FRESH_S`, brief 517), the rest counts for `/health`,
    which never carries an event's name.
    """
    import datetime as _dt

    if store is None:
        return {}
    try:
        row = store.get("state", CACHE_KEY)
    except Exception:  # noqa: BLE001 - an unreadable cache is no calendar
        return {}
    payload = (row or {}).get("json")
    if not isinstance(payload, Mapping) or "calendars" not in payload:
        return {}
    calendars = [c for c in payload.get("calendars") or [] if isinstance(c, Mapping)]
    events = [e for e in payload.get("events") or [] if isinstance(e, Mapping)]
    when = now() if callable(now) else (now or _dt.datetime.now(_dt.UTC))
    age = _age_s(payload.get("fetched_at"), when)
    fresh = age is not None and age <= CALENDAR_FRESH_S
    block = ical.render(events, calendars, now=when, tz=_robot_zone())
    if not fresh:
        old = "of unknown age" if age is None else f"{age / 3600.0:.1f} h old"
        block = (f"These calendar entries are from the last fetch, now {old}: "
                 f"say so, they may have changed.\n{block}")
    return {
        "block": block,
        "configured": len(calendars),
        "ok": sum(1 for c in calendars if c.get("ok")),
        "events": len(events),
        "fetched_at": payload.get("fetched_at"),
        "age_s": None if age is None else round(age, 1),
        "fresh": fresh,
    }

TOOL_PARAMETERS: dict[str, Any] = {"type": "object", "properties": {},
                                   "additionalProperties": False}


def summary_state(store: Any, *, now: Any = None) -> dict[str, Any]:
    """ONE READER for the summary row, used by all three consumers.

    The tool, the family's registration and the Self block's sentence must
    agree about "is there a briefing right now", and the surest way to make
    three readers disagree is to write three of them -- which is the fault
    brief 171 exists for, in `rest_factor` (`bid.py:316` reads resting as
    `<= 0.0`, `submit.py:139-140` as `< 1.0`). So the predicate is here, once.

    Returns `{present, fresh, age_s, at, for_date, no_news, reason, stories,
    text}` with `present` False and everything else empty when the row has
    never been written. `fresh` is `present and not no_news and stories and
    age <= FRESH_S`: a `no_news` row is a row that SAYS there is no briefing,
    and registering a tool over it is the 2026-06-21 failure with a new name.
    """
    import datetime as _dt

    from mind.briefing import FRESH_S

    blank = {"present": False, "fresh": False, "age_s": None, "at": "",
             "for_date": "", "no_news": False, "reason": "", "stories": [],
             "text": ""}
    if store is None:
        return blank
    try:
        row = store.get("state", SUMMARY_KEY)
    except Exception:  # noqa: BLE001 - a store that cannot be read is no briefing
        log.warning("briefing: state.%s could not be read", SUMMARY_KEY, exc_info=True)
        return blank
    payload = (row or {}).get("json")
    if not isinstance(payload, Mapping):
        return blank

    at_text = str(payload.get("at") or "")
    age_s: float | None = None
    if at_text:
        try:
            stamp = _dt.datetime.fromisoformat(at_text.replace("Z", "+00:00"))
            when = now() if callable(now) else (now or _dt.datetime.now(_dt.UTC))
            age_s = max(0.0, (when - stamp).total_seconds())
        except Exception:  # noqa: BLE001 - an unparseable stamp is an old one
            age_s = None

    stories = [str(x) for x in (payload.get("stories") or []) if str(x).strip()]
    no_news = bool(payload.get("no_news"))
    fresh = bool(
        stories and not no_news and age_s is not None and age_s <= FRESH_S
    )
    return {
        "present": True,
        "fresh": fresh,
        "age_s": age_s,
        "at": at_text,
        "for_date": str(payload.get("for_date") or ""),
        "no_news": no_news,
        "reason": str(payload.get("reason") or ""),
        "stories": stories,
        "text": str(payload.get("text") or ""),
    }


def _epoch_now(clock: Any) -> float:
    """The tool's wall clock (`clock`, a datetime callable) as epoch seconds."""
    import datetime as _dt

    when = clock() if callable(clock) else _dt.datetime.now(_dt.UTC)
    return float(when.timestamp())


#: BRIEF 960: a story counts as TOLD when the spoken reply carries this share
#: of its content words (at least `TOLD_MIN_WORDS` of them): the robot tells a
#: story in its own words, so a few of the story's own are the evidence.
TOLD_SHARE = 0.3
TOLD_MIN_WORDS = 2
_WORD_RE = re.compile(r"[a-z0-9]+")
_TOLD_STOP = frozenset((
    "about", "after", "again", "also", "and", "are", "been", "but", "for", "from",
    "has", "have", "into", "its", "more", "over", "said", "says", "than", "that",
    "the", "their", "them", "then", "there", "they", "this", "today", "was", "were",
    "what", "when", "which", "while", "will", "with", "would", "your"))


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(str(text or "").lower())
            if len(w) >= 3 and w not in _TOLD_STOP}


def stories_told(stories: list[str], spoken: str) -> list[int]:
    """BRIEF 960: which of `stories` the `spoken` reply gave him. PURE."""
    heard = _content_words(spoken)
    out = []
    for i, story in enumerate(stories):
        words = _content_words(story)
        if not words:
            continue
        shared = len(words & heard)
        if shared >= max(TOLD_MIN_WORDS, math.ceil(TOLD_SHARE * len(words))):
            out.append(i)
    return out


def _heard_text(text: Any, outcome: str, spoken_chars: int | None) -> str:
    from ..context.emotion_tags import strip_tags

    said = strip_tags(str(text or ""))
    if outcome == "cut" and spoken_chars is not None:
        said = said[: max(0, int(spoken_chars))]
    return said


#: BRIEF 960b: THE SUMMARIES OF THE DAY, newest last, so a reply is read
#: against the summary that was current when it was said. On 12-11 the 16:20Z
#: re-summary replaced the 13:20Z one the robot had read out, and the settle
#: matched both deliveries against the wrong five stories. Stories only, the
#: last `HISTORY_KEEP`; written beside `SUMMARY_KEY` by the summarise job.
SUMMARY_HISTORY_KEY = "briefing.summary_history"
HISTORY_KEEP = 16


def _iso_utc(epoch_s: float) -> str:
    """The store's own ISO form (milliseconds, Z), for a `ts` comparison."""
    return _dt_utc(epoch_s).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _json_of(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def ok_reads(store: Any, *, since: float | None = None,
             run_id: str | None = None) -> list[dict[str, Any]]:
    """BRIEF 960b (1): the ok `briefing_read` calls, from the `tool_calls`
    TABLE (one row per call, written by the engine right after it): name
    `briefing_read`, error null, the answer's `ok` not false; since `since`
    and/or on `run_id`. Unbounded by count -- a bounded ledger scan found one
    of 12-11's three. `{run_id, at, stories}`, oldest first."""
    from mind.common import epoch

    where: dict[str, Any] = {"name": TOOL_NAME}
    if run_id:
        where["run_id"] = str(run_id)
    if since is not None:
        where["ts"] = {">=": _iso_utc(since)}
    out = []
    for row in store.query("tool_calls", where=where, order="id"):
        if row.get("error") not in (None, ""):
            continue
        result = _json_of(row.get("result"))
        if isinstance(result, Mapping) and result.get("ok") is False:
            continue
        stories = [str(s) for s in ((result or {}).get("stories") or ())] \
            if isinstance(result, Mapping) else []
        out.append({"run_id": str(row.get("run_id") or ""), "at": epoch(row.get("ts")),
                    "summary_at": epoch((result or {}).get("at"))
                    if isinstance(result, Mapping) else None, "stories": stories})
    return out


def summary_at(store: Any, when: float) -> list[str]:
    """BRIEF 960b (2): the stories of the summary CURRENT at `when`: the newest
    at or before it among the summary history (`SUMMARY_HISTORY_KEY`), the
    current row, and the summaries the tool answered with that day (their
    `tool_calls` results). [] when none was."""
    from mind.common import epoch

    found: list[tuple[float, list[str]]] = []
    hist = (store.get("state", SUMMARY_HISTORY_KEY) or {}).get("json")
    for item in (hist or {}).get("summaries") or () if isinstance(hist, Mapping) else ():
        if isinstance(item, Mapping):
            found.append((epoch(item.get("at")) or 0.0, list(item.get("stories") or ())))
    current = summary_state(store, now=lambda: _dt_utc(when))
    if current["present"]:
        found.append((epoch(current["at"]) or 0.0, list(current["stories"])))
    for read in ok_reads(store, since=float(when) - 86400.0):
        if read["summary_at"] and read["stories"]:
            found.append((float(read["summary_at"]), read["stories"]))
    before = [f for f in found if f[0] and f[0] <= float(when) and f[1]]
    return max(before, key=lambda f: f[0])[1] if before else []


def _keep_history(store: Any, payload: Mapping[str, Any], *, writer: str) -> None:
    """BRIEF 960b: this summary appended to the history. Never raises."""
    try:
        hist = (store.get("state", SUMMARY_HISTORY_KEY) or {}).get("json")
        items = list((hist or {}).get("summaries") or ()) if isinstance(hist, Mapping) else []
        items.append({"at": payload.get("at"), "sha": payload.get("sha"),
                      "stories": list(payload.get("stories") or ())})
        store.set("state", SUMMARY_HISTORY_KEY,
                  {"json": {"summaries": items[-HISTORY_KEEP:]}}, writer=writer)
    except Exception:  # noqa: BLE001 - the summary is worth more than its history
        log.warning("briefing: the summary history was not written", exc_info=True)


def _delivery(store: Any, turn: Mapping[str, Any], outcome: str,
              spoken_chars: int | None) -> dict[str, Any] | None:
    """BRIEF 960b: what one reply that reached him gave. A run with an ok
    `briefing_read` whose reply was SPOKEN is a delivery by that fact alone
    (all of the read's stories); one he CUT gave what he heard of it. A reply
    with no read is matched by its text against the summary current at its
    time, and is a delivery only when it told a story. None otherwise."""
    from mind.common import epoch

    at = epoch(turn.get("ts"))
    if at is None:
        return None
    run_id = str(turn.get("run_id") or "")
    reads = ok_reads(store, run_id=run_id) if run_id else []
    cite = {"at": float(at), "turn_id": int(turn["id"]), "run_id": run_id}
    if reads:
        stories = reads[-1]["stories"] or summary_at(store, at)
        if outcome == "spoken":
            return {**cite, "stories": stories, "told": list(range(len(stories))),
                    "by": "briefing_read"}
        heard = _heard_text(turn.get("text"), outcome, spoken_chars)
        return {**cite, "stories": stories, "told": stories_told(stories, heard),
                "by": "briefing_read"}
    stories = summary_at(store, at)
    told = stories_told(stories, _heard_text(turn.get("text"), outcome, spoken_chars))
    return {**cite, "stories": stories, "told": told, "by": "spoken"} if told else None


def _give(store: Any, got: Mapping[str, Any], *, outcome: str) -> dict[str, Any] | None:
    from mind import intentions

    return intentions.briefing_given(store, now=got["at"], stories=got["stories"],
                                     told=got["told"], run_id=got["run_id"],
                                     turn_id=got["turn_id"], outcome=outcome, by=got["by"])


def _due_today(store: Any, now: float) -> bool:
    from mind import intentions

    return bool(intentions.briefing_due(intentions.load(store), now=now)["due"])


def heard_listener(store: Any, *, clock: Any = None) -> Any:
    """BRIEF 960 (A): A REPLY THAT TELLS THE BRIEFING IS A DELIVERY, WITH OR
    WITHOUT THE TOOL. On 12-11 (16:02:45Z) a voice reply read the briefing out
    of its context ("here it is now: partly cloudy, high of 7. Vancouver's
    benchmark home price ...") with no `briefing_read` call, and nothing that
    waited on the tool saw it. This listener hears EVERY reply that reached
    him (`speech_outcome.HEARD_LISTENERS`) and, while today's briefing is due,
    matches what was spoken against the summary's stories (`stories_told`,
    the same stories the tool answers with): one story told or more is a
    delivery, marked by `intentions.briefing_given`. A reply that tells none
    marks nothing (only a tool read counts a story-less reply as a part).
    Two row reads per heard reply while it is due, none after. Never raises."""

    def listen(turn_id: int, run_id: str, outcome: str, spoken_chars: int | None) -> None:
        try:
            now = _epoch_now(clock)
            if not _due_today(store, now):
                return
            rows = store.query("turns", where={"id": int(turn_id)}, limit=1)
            if not rows:
                return
            #: BRIEF 960b: given at its last spoken token -- now, not the
            #: row's own `ts` (written when the run ended).
            turn = {**rows[0], "ts": _iso_utc(now)}
            got = _delivery(store, turn, outcome, spoken_chars)
            if got is not None:
                _give(store, got, outcome=outcome)
        except Exception:  # noqa: BLE001 - a lost mark never costs the reply
            log.warning("briefing: a heard reply was not read for the briefing",
                        exc_info=True)

    return listen


def spoken_record(store: Any, *, now: float) -> list[dict[str, Any]]:
    """BRIEF 960 (C), (B) -> 960b: TODAY'S DELIVERIES, while today's is due:
    every assistant turn since it came due whose `speech_outcome` is `spoken`
    and that `_delivery` counts -- a run with an ok `briefing_read` (the
    `tool_calls` table) by that fact, else its text against the summary
    current at its time. Oldest first; [] when nothing of it was spoken. A cut
    turn is not counted here (its cut point is the live path's)."""
    from mind import intentions

    due = intentions.briefing_due(intentions.load(store), now=now)
    if not due["due"]:
        return []
    since = _iso_utc(float(due["since"] or 0.0))
    turns = store.query("turns", where={"role": "assistant", "speech_outcome": "spoken",
                                        "ts": {">=": since}}, order="id")
    return [got for turn in turns
            if (got := _delivery(store, turn, "spoken", None)) is not None]


def _dt_utc(epoch_s: float) -> Any:
    import datetime as _dt

    return _dt.datetime.fromtimestamp(float(epoch_s), _dt.UTC)


def bind_delivery(store: Any, *, clock: Any = None) -> dict[str, Any] | None:
    """BRIEF 960 (A), (C): `brain.app`'s one call at start, after the speech
    recorder is bound: this store's heard listener (replacing any earlier
    one of ours), then today's speech record settled. Returns the settle's
    row (None when nothing was settled). Never raises."""
    from ..mind_loop import speech_outcome

    try:
        speech_outcome.HEARD_LISTENERS[:] = [
            f for f in speech_outcome.HEARD_LISTENERS
            if getattr(f, "__qualname__", "") != heard_listener.__qualname__ + ".<locals>.listen"]
        speech_outcome.HEARD_LISTENERS.append(heard_listener(store, clock=clock))
    except Exception:  # noqa: BLE001 - a start never fails on this
        log.warning("briefing: the heard listener was not bound", exc_info=True)
    return settle_from_record(store, now=_epoch_now(clock))


def settle_from_record(store: Any, *, now: float) -> dict[str, Any] | None:
    """BRIEF 960 (C): AT START-UP, today's briefing already spoken (the speech
    record, `spoken_record`) is marked given, at the time it was spoken, so an
    open task does not survive a restart. None when nothing was spoken or
    nothing is due. Never raises."""
    try:
        row = None
        for got in spoken_record(store, now=now):
            #: In order, as they were said: two parts add up (`briefing_given`),
            #: a whole closes it and the later ones find nothing due.
            row = _give(store, {**got, "by": f"speech_record:{got['by']}"},
                        outcome="spoken") or row
            if row is not None:
                log.info("briefing: today's briefing was spoken on run %s (turn %s): "
                         "marked given at start", got["run_id"], got["turn_id"])
        return row
    except Exception:  # noqa: BLE001 - a start never fails on this
        log.warning("briefing: settling today's briefing from the record failed",
                    exc_info=True)
        return None


#: BRIEF 678b (1): THE SUMMARISE JOB IS THE TASK'S ONE WRITER, at its first
#: summary of a robot-day AFTER THE NIGHTLY WINDOW (`mind.nightly.WINDOW_END`,
#: local): a run inside the window or before it (00:17, 03:17) belongs to the
#: night and makes nothing; the first one after (06:17 on a running brain, or
#: whenever the brain first summarises that day) makes the day's task, due
#: from then. Later runs that day find it made.
def after_the_nightly(epoch: float, *, tz: str | None = None,
                      window_end: str | None = None) -> bool:
    """Is `epoch` past this morning's nightly window, on the same local day?"""
    import datetime as _dt
    from zoneinfo import ZoneInfo

    from mind.common import DEFAULT_TZ
    from mind.nightly import WINDOW_END

    local = _dt.datetime.fromtimestamp(float(epoch), ZoneInfo(tz or DEFAULT_TZ))
    hour, minute = (int(p) for p in str(window_end or WINDOW_END).split(":"))
    return (local.hour, local.minute) >= (hour, minute)


def _make_task(store: Any, epoch: float, summary_at: str) -> dict[str, Any] | None:
    """BRIEF 678b (1): the day's task, after a summary this run wrote. Never raises."""
    if store is None or not after_the_nightly(epoch):
        return None
    try:
        from mind import intentions

        got = intentions.make_briefing_task(store, now=float(epoch), summary_at=summary_at)
    except Exception:  # noqa: BLE001 - the summary is worth more than the task
        log.warning("briefing: today's briefing task was not made", exc_info=True)
        return None
    if got.get("made"):
        log.info("briefing summarize: today's briefing task is made for %s%s", got["day"],
                 f" (missed: {', '.join(got['missed'])})" if got.get("missed") else "")
    return got


def build_tools(store: Any, *, clock: Any = None) -> list:
    """The `briefing` family: one read-only tool over the summary row."""
    from ..tools.registry import Tool

    async def _read(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        target = getattr(ctx, "store", None) or store
        answer = await _answer(target)
        #: BRIEF 514: the calendar rides on every branch, so a quiet news day
        #: still answers "what is on my calendar". BRIEF 517: on its own
        #: freshness, which the answer states beside the news's.
        cal = calendar_state(target, now=clock)
        if cal.get("block"):
            answer["calendar"] = cal["block"]
            answer["calendar_stale"] = not cal["fresh"]
            age = cal.get("age_s")
            answer["calendar_age_hours"] = None if age is None else round(age / 3600.0, 1)
        #: BRIEF 678b (2) -> 960 -> 960b: READ TO HIM IS DONE, and READ TO
        #: HIM is the reply SPOKEN, on any turn: the heard listener
        #: (`heard_listener`, bound at start) finds this call's `tool_calls`
        #: row by the run when its reply reaches him. Nothing is marked here.
        return answer

    async def _answer(target: Any) -> dict[str, Any]:
        state = summary_state(target, now=clock)
        #: THE TOOL CHECKS FRESHNESS TOO, and does not trust its own
        #: registration to have been re-evaluated. The family is withdrawn at
        #: the next fetch after a summary goes stale, so between the stale
        #: edge and that fetch (at most one `FETCH_CRON` period) the tool can
        #: still be called; it answers with the age rather than yesterday's
        #: news read as today's. An affordance that lingers is a smaller
        #: fault than a stale answer that does not say it is stale.
        if not state["present"]:
            return {"ok": False, "no_news": True, "reason": "no briefing yet"}
        if state["no_news"] or not state["stories"]:
            return {"ok": False, "no_news": True,
                    "reason": state["reason"] or "no news today",
                    "for_date": state["for_date"], "at": state["at"]}
        age = state["age_s"]
        return {
            "ok": True,
            "for_date": state["for_date"],
            "at": state["at"],
            "age_hours": None if age is None else round(age / 3600.0, 1),
            "stale": not state["fresh"],
            "stories": state["stories"],
            "text": state["text"],
        }

    return [
        Tool(
            name=TOOL_NAME,
            description=TOOL_DESCRIPTION,
            parameters=TOOL_PARAMETERS,
            executor=_read,
            family=FAMILY,
            #: One `state` row read. Nothing is fetched here: the network is
            #: the fetch job's, which is the whole point of the cache.
            expected_s=0.0,
            read_only=True,
        )
    ]


def apply_family(registry: Any, store: Any, *, clock: Any = None) -> bool:
    """Register `briefing` iff the summary is fresh OR a calendar is
    configured (brief 517); withdraw it otherwise.

    **BRIEF 517: ONE STALE SOURCE NEVER WITHHOLDS ANOTHER.** 514 put the
    calendar inside this tool, and this tool was registered only while the
    news summary was fresh, so a held or failed summary took "what is on my
    calendar" away with the news. A configured calendar (the cache row carries
    `calendars`) keeps the tool; the answer says which half is stale. With no
    calendar the news-only rule below stands exactly.

    **KEYED ON THE SUMMARY, NEVER ON THE PROBE** (the ruling, 2026-10-14): a
    reachable `cbc.ca` says the box can reach the news, not that there is a
    briefing to read, and `IntegrationRunner` registers a family on the probe
    transition -- which is why the briefing's `families` dict stays EMPTY and
    this function is called from the two jobs instead.

    Called at the end of `briefing_summarize` (the arriving edge, immediately
    after the row is written) and at the end of `briefing_fetch` (the leaving
    edge: the fetch has a cron of its own and runs whether or not the summary
    did, so a summary that went stale is withdrawn within one `FETCH_CRON`
    period of going stale -- 3 h here, against the 6 h window). Returns
    whether the family is registered after the call.
    """
    if registry is None:
        return False
    state = summary_state(store, now=clock)
    try:
        if state["fresh"] or calendar_state(store, now=clock):
            registry.register_family(FAMILY, build_tools(store, clock=clock))
            return True
        registry.withdraw_family(FAMILY)
    except Exception:  # noqa: BLE001 - a registry mutation is never worth a job
        log.warning("briefing: the %s family could not be applied", FAMILY, exc_info=True)
    return False


# --------------------------------------------------------- the summarise job


def summary_stories(text: str) -> list[str]:
    """The paragraphs after `## Highlights`. One per story.

    `mind/briefing.py`'s prompt asks for "one or two plain sentences saying
    what the day's news is about, then a line reading exactly '## Highlights',
    then one short paragraph per story", so the stories are PARSED from the
    agreed shape rather than counted by a second model call. A reply that never
    produced the marker yields `[]` and the caller records the text with zero
    stories rather than inventing a split -- the count is then visibly wrong in
    the row, which is what a reader needs.
    """
    from mind.briefing import HIGHLIGHTS

    head, sep, tail = text.partition(HIGHLIGHTS)
    if not sep:
        return []
    return [block.strip() for block in tail.split("\n\n") if block.strip()]


def _unavailable(payload: dict[str, Any], reason: str) -> dict[str, Any]:
    """**250: ASK THE SCHEDULER FOR THE STATUS THIS LEG ALREADY WROTE.**

    The handler has recorded `status: unavailable` on its OWN ledger row
    since it was written. What it could not do was stop the scheduler
    writing `success` over the JOB row 2.2 ms later, because
    `_run_capped` discarded the handler's return value. Inside the gates241
    outage that produced a morning with no briefing and a green `jobs`
    table, the only trace being a row whose status is a word that is not an
    error.

    **A COPY, NOT A MUTATION.** `payload` has already been handed to
    `_write` and is the dict the `state` row holds; adding a key to it here
    would put a scheduler-facing flag into the briefing's stored payload.
    The copy carries `job_status` out to the scheduler and nothing else
    sees it.

    Scoped to the two sites that already say `unavailable`. The `NO_NEWS`
    path above is deliberately NOT one: its reasons are `no cache`,
    `no items` and `stale`, which are facts about the fetch leg's output
    rather than a call that failed, and the brief asks for the leg whose
    MODEL CALL failed. `stale` is arguably the same family and is left
    alone rather than swept in -- recorded in results 250 as considered and
    excluded, not as unnoticed.
    """
    out = dict(payload)
    out[HANDLER_STATUS_KEY] = UNAVAILABLE
    out.setdefault("reason", reason)
    return out


def classify_failure(exc: BaseException) -> tuple[str, str]:
    """BRIEF 409 (2): `(outcome, reason)` for a summarise call that raised.

    `AmbientHeld` (the speech hold refused it before it was sent) and
    `AmbientAborted` (his voice took the slot back mid-call) are both HELD:
    the design working, not a fault, and each is retried after the reply.
    A deadline or a timeout of any layer is TIMEOUT. Anything else is
    UNAVAILABLE with its sanitised class and message. Keyed on the class
    NAME, as the handler always was, so a gateway stub in a test and the real
    `brain.gateway` classes classify alike.
    """
    import asyncio as _asyncio

    name = type(exc).__name__
    if "Held" in name:
        return OUTCOME_HELD, "held"
    if "Aborted" in name:
        return OUTCOME_HELD, "aborted_for_voice"
    if (isinstance(exc, (TimeoutError, _asyncio.TimeoutError, _asyncio.CancelledError))
            or "Timeout" in name or "Deadline" in name):
        return OUTCOME_TIMEOUT, "timeout"
    return OUTCOME_UNAVAILABLE, sanitize_error(f"{name}: {exc}")


def last_run_state(store: Any) -> dict[str, Any]:
    """`state.briefing.last_run`'s payload, `{}` when never written."""
    if store is None:
        return {}
    try:
        row = store.get("state", LAST_RUN_KEY)
    except Exception:  # noqa: BLE001 - an unreadable row is no row
        return {}
    payload = (row or {}).get("json")
    return dict(payload) if isinstance(payload, Mapping) else {}


def summarize_handler(
    *,
    store: Any = None,
    gateway: Any = None,
    writer: str = "brain.integrations",
    clock: Any = None,
    #: TASK 170 STEP 2: the ARRIVING edge. The family is applied the moment
    #: the row is written, not at the next probe, so the tool exists for the
    #: turn after the summary lands.
    registry: Any = None,
    #: BRIEF 563: `next_briefing() -> datetime | None`, the next scheduled
    #: briefing (the supervisor passes the scheduler's next `briefing_fetch`
    #: fire). It is the bound a held run waits to; None, or no callable, is
    #: `FETCH_CRON`'s next fire after the run's own clock.
    next_briefing: Any = None,
):
    """`briefing_summarize`: the cache to `state.briefing.summary`. TASK 170.

    **ASYNC, AND IT CALLS THE GATEWAY DIRECTLY.** `mind/briefing.py`'s
    `call_text` is SYNCHRONOUS and expects `ctx.gateway.complete(messages,
    deadline_s=, consumer=)` -- the shape of `mind/nightly.py`'s
    `GatewayProxy`, which is an RPC stub for a faculty running in a SPAWNED
    CHILD. The brain's real `ModelGateway.complete` is `async` and takes a
    `CompletionRequest`. So reusing `call_text` here would have meant either
    the wrong object or a synchronous HTTP call on the event loop, which is
    invariant 16 and task 166's whole subject. The PURE halves of
    `mind/briefing.py` are reused unchanged -- `cache`, `items`, `fresh`,
    `prompt`, `FRESH_S`, `NO_NEWS` -- and only the call is ours.

    **IT DOES NOT WRITE `state.mind.briefing`.** That row is the nightly
    faculty's: s20's block and the digest's News row read it, and a job running
    after every fetch would move when those are written. This writes
    `state.briefing.summary`, which the tool family and the Self block read.
    The nightly keeps working unchanged, which is step 1's own requirement.

    **BRIEF 409: THE ROW IS WRITTEN BY A RESULT, NEVER BY A NON-RESULT.**
    Two outcomes write `state.briefing.summary`: a summary, and a fresh cache
    with no items (a fetch that ran and found nothing -- the one honest
    `no_news`). Every other outcome -- held, aborted, timeout, a refused or
    failed call, an empty reply, no gateway, no or stale cache -- leaves the
    row byte-for-byte as it was and writes `state.briefing.last_run` with its
    own reason, so a fresh summary stays fresh until its own `FRESH_S` window
    expires and `apply_family` (which reads only the row) leaves
    `briefing_read` where it was: no withdrawal, no realign.
    """
    import asyncio as _asyncio
    import datetime as _dt

    from mind.briefing import FRESH_S, NO_NEWS, age_s, cache, items, prompt

    from ..scheduler.cron import CronSpec
    from ..scheduler.hold import until_clear
    from ..scheduler.ledger import HELD

    now = clock or (lambda: _dt.datetime.now(_dt.UTC))

    def _bound(at: _dt.datetime) -> _dt.datetime:
        """BRIEF 563: the time after which this run's briefing is of no use,
        the next scheduled briefing (`FETCH_CRON`'s next fire)."""
        nxt = None
        if callable(next_briefing):
            try:
                nxt = next_briefing()
            except Exception:  # noqa: BLE001 - the cron below is the same schedule
                nxt = None
        if isinstance(nxt, _dt.datetime) and (nxt.tzinfo is None) == (at.tzinfo is None):
            return nxt
        return CronSpec.parse(FETCH_CRON).next_after(at)

    #: This run's holds: how many, the seconds waited, and the bound.
    holds: dict[str, Any] = {"n": 0, "waited_s": 0.0, "bound": None}

    def _record(payload: dict[str, Any]) -> None:
        if store is None:
            return
        try:
            store.append("ledger", {"source": "integration", "json": payload}, writer=writer)
        except Exception:  # noqa: BLE001 - the job is worth more than the row
            log.warning("briefing: ledger append failed", exc_info=True)

    def _write(payload: dict[str, Any]) -> None:
        if store is None:
            return
        try:
            store.set("state", SUMMARY_KEY, {"json": payload}, writer=writer)
        except Exception:  # noqa: BLE001
            log.warning("briefing: state.%s could not be written", SUMMARY_KEY,
                        exc_info=True)
        #: BRIEF 960b: the day's summaries kept, so a reply is read against
        #: the one current when it was said.
        if payload.get("stories"):
            _keep_history(store, payload, writer=writer)

    def _last_run(payload: dict[str, Any]) -> None:
        if store is None:
            return
        try:
            store.set("state", LAST_RUN_KEY, {"json": payload}, writer=writer)
        except Exception:  # noqa: BLE001
            log.warning("briefing: state.%s could not be written", LAST_RUN_KEY,
                        exc_info=True)

    def _kept(stamp: str, outcome: str, reason: str, *, n_items: int,
              n_sources: int, status: str) -> dict[str, Any]:
        """A non-result: the row is KEPT, the reason goes to `last_run` and to
        one ledger row, and nothing is written to `state.briefing.summary`."""
        row = summary_state(store, now=now)
        state = {
            "at": stamp,
            "job": "briefing_summarize",
            "outcome": outcome,
            "reason": reason,
            "kept": True,
            "row_at": row["at"],
            "row_fresh": row["fresh"],
            "items": n_items,
            "sources": n_sources,
        }
        if holds["n"]:
            state["holds"] = holds["n"]
            state["waited_s"] = holds["waited_s"]
            state["bound"] = holds["bound"]
        _last_run(state)
        ledger_row = {"job": "briefing_summarize", "status": status,
                      "reason": reason, "items": n_items, "stories": 0,
                      "kept_row_at": row["at"], "kept_row_fresh": row["fresh"]}
        if holds["n"]:
            ledger_row["holds"] = holds["n"]
            ledger_row["waited_s"] = holds["waited_s"]
        _record(ledger_row)
        if outcome == OUTCOME_HELD:
            #: THE RUN'S ONE LINE FOR ITS HOLDS (563), at INFO, with the count.
            log.info("briefing summarize: held %d time(s) (%s), waited %.1f s to "
                     "the bound %s; the summary row is kept (at %s, fresh %s), "
                     "the next briefing takes it", holds["n"], reason,
                     holds["waited_s"], holds["bound"], row["at"] or "none",
                     row["fresh"])
        else:
            log.info("briefing summarize: %s (%s); the summary row is kept "
                     "(at %s, fresh %s)", outcome, reason, row["at"] or "none",
                     row["fresh"])
        return state

    async def run() -> dict[str, Any]:
        try:
            return await _run()
        finally:
            apply_family(registry, store, clock=clock)

    async def _run() -> dict[str, Any]:
        holds.update(n=0, waited_s=0.0, bound=None)
        at = now()
        stamp = utc_iso(at)
        for_date = at.date().isoformat()
        record = cache(store) if store is not None else {}
        rows = items(record)
        n_sources = len(record.get("sources") or ())
        #: `fresh` takes EPOCH seconds, not a datetime: `mind/briefing.py`
        #: reads `fetched_at` and compares against `now` as a float.
        epoch = at.timestamp()

        if not record:
            #: BRIEF 409 (2): no cache is not "a fetch ran and found nothing"
            #: (every fetch that runs writes one). The row is kept and its own
            #: window decides; the job's status is unchanged (a success): no
            #: call was made and nothing failed.
            return _kept(stamp, OUTCOME_KEPT, "no cache", n_items=len(rows),
                         n_sources=n_sources, status=OUTCOME_KEPT)
        cache_age = age_s(record, epoch)
        if cache_age is None or cache_age > FRESH_S:
            #: A cache that is not this fetch's is not this fetch's verdict.
            return _kept(stamp, OUTCOME_KEPT, "stale", n_items=len(rows),
                         n_sources=n_sources, status=OUTCOME_KEPT)
        if not rows:
            why = "no items"
            #: THE ONE HONEST `no_news`: the fetch ran, its cache is fresh,
            #: and it found nothing.
            payload = {"at": stamp, "for_date": for_date, "no_news": True,
                       "reason": why, "items": len(rows), "sources": n_sources}
            _write(payload)
            _last_run({"at": stamp, "job": "briefing_summarize",
                       "outcome": OUTCOME_NO_NEWS, "reason": why, "kept": False,
                       "row_at": stamp, "items": len(rows), "sources": n_sources})
            _record({"job": "briefing_summarize", "status": NO_NEWS,
                     "reason": why, "items": len(rows),
                     "sources": n_sources, "stories": 0})
            log.info("briefing summarize: %s (%s)", NO_NEWS, why)
            return payload

        if gateway is None:
            state = _kept(stamp, OUTCOME_UNAVAILABLE, "no gateway", n_items=len(rows),
                          n_sources=n_sources, status=UNAVAILABLE)
            return _unavailable(state, "no gateway")

        from ..gateway.types import CompletionRequest
        from ..turn import sampling as _sampling

        messages = prompt(rows, at.date())
        bound = _bound(at)
        holds["bound"] = utc_iso(bound)
        loop = _asyncio.get_running_loop()
        until = loop.time() + max(0.0, (bound - at).total_seconds())
        while True:
            outcome, why = OUTCOME_SUMMARISED, ""
            try:
                #: BRIEF 599 (decision 216): the summary does not start while a
                #: reply is coming (598's reply hold: a hold like 563's, waited
                #: out below), and one in flight when a reply becomes certain
                #: (or his voice is admitted) is aborted, which is a hold too
                #: (`classify_failure`): it is asked again after the reply.
                from ..gateway import AmbientHeld, deferrable

                hold = getattr(gateway, "ambient_hold", None)
                coming = getattr(hold, "reply_held", None)
                if not deferrable.in_reply() and callable(coming) and coming():
                    raise AmbientHeld("tier a: briefing_summarize waits, a reply is coming",
                                      tier="a", priority=SUMMARY_PRIORITY,
                                      consumer="briefing_summarize",
                                      reason="a reply is coming")
                with deferrable.deferrable("briefing_summarize", nested=True):
                    completion = await gateway.complete(CompletionRequest(
                        tier="a",
                        priority=SUMMARY_PRIORITY,
                        deadline_s=SUMMARY_DEADLINE_S,
                        tags={"consumer": "briefing_summarize"},
                        messages=list(messages),
                        **_sampling.request_kwargs(_sampling.JUDGING),
                    ))
                text = str(getattr(completion, "text", "") or "").strip()
                if not text:
                    outcome, why = OUTCOME_UNAVAILABLE, "empty reply"
            except BaseException as exc:  # noqa: BLE001 - a failed call is an outcome
                text = ""
                outcome, why = classify_failure(exc)
                if not isinstance(exc, Exception):
                    #: The job's wall cap cancelled it (`_run_capped`). The row
                    #: is kept and the timeout recorded, and the cancel goes on up.
                    _kept(stamp, outcome, why, n_items=len(rows), n_sources=n_sources,
                          status=UNAVAILABLE)
                    raise
                if outcome != OUTCOME_HELD:
                    log.info("briefing summarize: the call did not complete (%s)", why)
            if outcome != OUTCOME_HELD:
                break
            #: BRIEF 563: THE ONE WAIT. A hold is his turn having the model:
            #: one sleeping wait on the gateway's own release signal, bounded
            #: by the next scheduled briefing, then the call again. No counter.
            holds["n"] += 1
            t0 = loop.time()
            #: BRIEF 599: on the release of EITHER hold (598's `on_clear`).
            free = await until_clear(getattr(gateway, "ambient_hold", None),
                                     until - loop.time())
            holds["waited_s"] = round(holds["waited_s"] + (loop.time() - t0), 3)
            if not free or loop.time() >= until:
                break

        if not text:
            status = HELD if outcome == OUTCOME_HELD else UNAVAILABLE
            state = _kept(stamp, outcome, why, n_items=len(rows),
                          n_sources=n_sources, status=status)
            if outcome == OUTCOME_HELD:
                out = dict(state)
                out[HANDLER_STATUS_KEY] = HELD
                return out
            return _unavailable(state, why)

        stories = summary_stories(text)
        payload = {
            "at": stamp,
            "for_date": for_date,
            #: The TEXT whole. Brief 170: "the TEXT of the summary is the
            #: robot's, not his, and may be stored whole", and the tool answers
            #: from it rather than re-rendering a second version of it.
            "text": text,
            "stories": stories,
            "text_chars": len(text),
            "sha": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
            "items": len(rows),
            "sources": n_sources,
            "fetched_at": record.get("fetched_at"),
        }
        _write(payload)
        _last_run({"at": stamp, "job": "briefing_summarize",
                   "outcome": OUTCOME_SUMMARISED, "reason": "", "kept": False,
                   "row_at": stamp, "items": len(rows), "sources": n_sources,
                   "stories": len(stories)})
        #: COUNTS, NEVER THE TEXT: `ledger` is never pruned, and eight
        #: summaries a day would put the news cycle in it twice over -- the
        #: fetch job's own reasoning, applied to the summary.
        done = {"job": "briefing_summarize", "status": "summarised",
                "for_date": for_date, "stories": len(stories),
                "items": len(rows), "text_chars": len(text),
                "sources": n_sources,
                "sha": payload["sha"]}
        if holds["n"]:
            done.update(holds=holds["n"], waited_s=holds["waited_s"])
        _record(done)
        #: BRIEF 678b (1): the day's task, at the first summary after the nightly.
        if stories:
            _make_task(store, epoch, stamp)
        #: One line, and with a hold the run's one line for its holds (563).
        held_note = (f", after {holds['n']} hold(s) and {holds['waited_s']:.1f} s waited"
                     if holds["n"] else "")
        log.info("briefing summarize: %d story(ies) for %s from %d headline(s)%s",
                 len(stories), for_date, len(rows), held_note)
        return payload

    return run


__all__ = [
    "CACHE_KEY",
    "CALENDAR_FRESH_S",
    "FETCH_GAP_S",
    "LAST_RUN_KEY",
    "SUMMARIZE_HELD_CAP_S",
    "classify_failure",
    "last_run_state",
    "EC_BASE",
    "SUMMARY_KEY",
    "SUMMARY_PRIORITY",
    "SUMMARIZE_WALL_CAP_S",
    "WEATHER_PREFIX",
    "fetch_weather",
    "parse_weather",
    "partition_sources",
    "summarize_handler",
    "summary_stories",
    "unknown_sources",
    "weather_title",
    "ITEMS_PER_SOURCE",
    "MAX_ITEMS",
    "TITLE_CHARS",
    "FETCH_CRON",
    "FETCH_TIMEOUT_S",
    "FETCH_WALL_CAP_S",
    "HOST_GAP_MARGIN_S",
    "MAX_RETRIES_PER_SOURCE",
    "RETRY_WAIT_CAP_S",
    "WALL_CAP_MARGIN_S",
    "FAMILY",
    "MAX_SOURCE_BYTES",
    "NAME",
    "SOURCES_KEY",
    "TOOL_DESCRIPTION",
    "TOOL_NAME",
    "TOOL_PARAMETERS",
    "after_the_nightly",
    "apply_family",
    "build_tools",
    "calendar_sources",
    "calendar_state",
    "summary_state",
    "USER_AGENT",
    "UNAVAILABLE_LINE",
    "BriefingProbe",
    "build",
    "fetch_handler",
    "parse_items",
    "split_sources",
]

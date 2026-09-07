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
reason is `docs/rules/tools.md` section 6's record of commit `0171643`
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

import html
import logging
import re
from typing import Any

import httpx

from .base import PROBE_TIMEOUT_S, Integration, ProbeOutcome, sanitize_error, utc_iso
from .secrets import IntegrationEnv

log = logging.getLogger("brain.integrations.briefing")

NAME = "briefing"
FAMILY = "briefing"

UNAVAILABLE_LINE = "The news briefing is unavailable."

#: `BRIEFING_SOURCES` is a comma-separated list of URLs. Empty this slice.
SOURCES_KEY = "BRIEFING_SOURCES"

#: The `state` row the fetch job writes: `{fetched_at, sources, items, ok}`.
#: Read by the nightly `briefing` faculty (task 18 Part D,
#: `mind/briefing.py`, `CACHE_STATE`) and by the console; never by a tool.
#: `docs/contracts/store.md`, "`state.briefing.cache`".
CACHE_KEY = "briefing.cache"

#: How many headlines are kept per source, and in the row as a whole. The
#: summary takes the top 30 (`mind/briefing.py`, `ITEM_LIMIT`, s21's own "top
#: 30"); the row keeps more so that a second reader is not re-fetching, and it
#: is capped at all because a `state` row is rewritten whole on every fetch and
#: fires the rendered-view hook when it lands.
ITEMS_PER_SOURCE = 20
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
FETCH_WALL_CAP_S = 120.0


def split_sources(value: str | None) -> tuple[str, ...]:
    """`a, b ,c` to `("a", "b", "c")`. Empty and whitespace give ``()``."""
    if not value:
        return ()
    return tuple(part.strip() for part in value.split(",") if part.strip())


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
                timeout=self.timeout_s, transport=self._transport, follow_redirects=True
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
        first = self.sources[0]
        try:
            response = await self._open().get(first, timeout=self.timeout_s)
        except (httpx.HTTPError, OSError) as exc:
            return ProbeOutcome.down(
                f"{type(exc).__name__}: {exc}",
                detail=f"{sanitize_error(_host(first))} is unreachable",
            )
        if response.status_code >= 400:
            return ProbeOutcome.down(
                f"HTTP {response.status_code} from {sanitize_error(_host(first))}"
            )
        return ProbeOutcome.reachable(
            f"{sanitize_error(_host(first))} answered HTTP {response.status_code}"
            f" ({len(self.sources)} source(s) configured)"
        )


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
_TAG_RE = re.compile(r"<[^>]+>")


def parse_items(body: bytes | str, source: str, *,
                limit: int = ITEMS_PER_SOURCE) -> list[dict[str, str]]:
    """The headlines in one feed body, in feed order, at most `limit`.

    Titles only. The port's cache is what the nightly summary reads, and s21's
    prompt is over headlines ("5-7 stories" from "top 30"); a body, a link and
    a date would triple the row for nothing this slice reads.
    """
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
        out.append({"title": title[:TITLE_CHARS], "source": source})
        if len(out) >= limit:
            break
    return out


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
    """The integration. The family is empty this slice, by the brief."""
    sources = split_sources(env.get(SOURCES_KEY))
    probe = BriefingProbe(sources, timeout_s=timeout_s, transport=transport)
    integration = Integration(
        name=NAME,
        probe=probe,
        families={},
        unavailable_line=UNAVAILABLE_LINE,
        aclose=probe.aclose,
    )
    integration.status.family = None
    log.info("integrations: briefing with %d source(s)", len(sources))
    return integration


# ------------------------------------------------------------- the fetch job


def fetch_handler(
    integration: Integration,
    probe: BriefingProbe,
    *,
    store: Any = None,
    writer: str = "brain.integrations",
    clock: Any = None,
):
    """`briefing_fetch`: consult reachability, then fetch, then record.

    Plan 705-707. The consult is first and it is the whole point: a job that
    fetches anyway and fails is a job whose `jobs` row says `error` every three
    hours for a house that simply has no news feed configured. This one records
    "skipped, unreachable" (or "skipped, no sources configured") as a `ledger`
    row with `source = "integration"` and returns, so the row stays `success`
    and the reason is in the record.
    """
    import datetime as _dt

    now = clock or (lambda: _dt.datetime.now(_dt.UTC))

    def _record(payload: dict[str, Any]) -> None:
        if store is None:
            return
        try:
            store.append("ledger", {"source": "integration", "json": payload}, writer=writer)
        except Exception:  # noqa: BLE001 - the job is worth more than the row
            log.warning("briefing: ledger append failed", exc_info=True)

    async def run() -> dict[str, Any]:
        status = integration.status
        assert status is not None
        if not probe.sources:
            outcome = {"job": "briefing_fetch", "status": "skipped",
                       "reason": "no sources configured"}
            _record(outcome)
            log.info("briefing fetch: skipped, no sources configured")
            return outcome
        if not status.reachable:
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
        collected: list[dict[str, str]] = []
        client = probe._open()  # noqa: SLF001 - one client per integration, on purpose
        for url in probe.sources:
            host = _host(url)
            row: dict[str, Any] = {"source": host}
            try:
                response = await client.get(url, timeout=FETCH_TIMEOUT_S)
                body = response.content[:MAX_SOURCE_BYTES]
                items = parse_items(body, host) if response.status_code < 400 else []
                collected.extend(items)
                row.update(
                    ok=response.status_code < 400,
                    status=response.status_code,
                    bytes=len(body),
                    truncated=len(response.content) > len(body),
                    items=len(items),
                )
            except (httpx.HTTPError, OSError) as exc:
                row.update(ok=False, error=sanitize_error(f"{type(exc).__name__}: {exc}"))
            results.append(row)
        record = {
            "fetched_at": utc_iso(now()),
            "sources": results,
            # Task 18 Part D: the headlines themselves. The nightly `briefing`
            # faculty summarises these when the row is fresh and writes "no
            # news today" when it is not (D10), so a fetch that reached every
            # source and found nothing to say is a *written* fact here.
            "items": collected[:MAX_ITEMS],
            "ok": sum(1 for r in results if r.get("ok")),
        }
        if store is not None:
            try:
                store.set("state", CACHE_KEY, {"json": record}, writer=writer)
            except Exception:  # noqa: BLE001
                log.warning("briefing: state.%s could not be written", CACHE_KEY, exc_info=True)
        # The ledger row carries the counts, never the headlines: `ledger` is
        # never pruned (`docs/contracts/store.md` rule 2) and eight fetches a
        # day of a hundred titles each would be the whole news cycle, twice.
        _record({"job": "briefing_fetch", "status": "fetched",
                 "fetched_at": record["fetched_at"], "ok": record["ok"],
                 "sources": len(results), "items": len(record["items"])})
        log.info("briefing fetch: %d of %d source(s) answered, %d headline(s)",
                 record["ok"], len(results), len(record["items"]))
        return record

    return run


__all__ = [
    "CACHE_KEY",
    "ITEMS_PER_SOURCE",
    "MAX_ITEMS",
    "TITLE_CHARS",
    "FETCH_CRON",
    "FETCH_TIMEOUT_S",
    "FETCH_WALL_CAP_S",
    "FAMILY",
    "MAX_SOURCE_BYTES",
    "NAME",
    "SOURCES_KEY",
    "UNAVAILABLE_LINE",
    "BriefingProbe",
    "build",
    "fetch_handler",
    "parse_items",
    "split_sources",
]

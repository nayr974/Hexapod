"""web: `web_search` and `web_fetch`. No key, both read-only.

Task 12 Part C.4 and `docs/rules/archive/tools-rrrobot-2026-09-06.md` section 7 (port note:
**carry**, both, with the caps re-derived).

**The key question, settled.** Part A: "Task 12 Part C.4 asks whether `web.py`
needs a key: **it does not**. `ddgs` is a declared dependency ... and neither
tool reads a key from anywhere. What they need is outbound internet, not a
secret, so neither needs the integration probe." Confirmed here: `ddgs`
9.16.0 installs from PyPI with `uv sync` and no credential
(`bench/12/partC/03-web-live.txt`), and the only environment variable it reads
is `DDGS_PROXY`. So the family registers unconditionally; a search that fails
because the box is offline is a result string, exactly as an unreachable
camera is.

Three things Part A asks to re-derive, and what each became:

1. **A timeout for `web_search`.** RRRobot has none
   (`docs/rules/archive/tools-rrrobot-2026-09-06.md` T3): "a hung DuckDuckGo call
   is bounded only by the run watchdog". Two bounds here -- `ddgs.DDGS(timeout=...)` inside, from
   `BRAIN_WEB_SEARCH_TIMEOUT_S`, and the `Tool.timeout_s` outside, a little
   larger so a merely-slow search returns ddgs's own message rather than the
   registry's.
2. **The caps.** `MAX_TEXT` was 12,000 characters, which Part A flags as
   "large against a 500-token volatile tail" (`REWRITE-PLAN.md:417-425`) --
   and a tool result rides that tail on every later request of the turn. It is
   4,000 here (`BRAIN_WEB_MAX_TEXT`), and the fetch cap is 2 MB rather than
   3 MB. The streaming abort past the cap is carried verbatim in behaviour
   (`web.py:45`: "stream + cap so a large/redirecting URL can't OOM the
   in-process daemon").
3. **`web_search`'s description.** RRRobot's still says the tool is
   "unavailable on local/OpenRouter backends until a provider is configured",
   which stopped being true when `d974a34` wired `ddgs` --
   `docs/rules/archive/tools-rrrobot-2026-09-06.md` T8, "a stale description is a lie to the model".
   Rewritten below.

One thing that is new rather than re-derived: **a content-type check**.
RRRobot fetches anything and runs two regexes over it, so a PDF or a JPEG
comes back as mojibake the model then reasons about. Here a response whose
content type is not text-ish is a clean refusal naming the type.

**A caveat on the search timeout.** `ddgs` is synchronous and runs on a worker
thread (`web.py:74`: "sync -> run off the loop"). Cancelling the awaiting
coroutine -- which is what `Tool.timeout_s` does -- does not stop that thread;
it finishes on its own and its result is dropped. That is why the inner
engine timeout matters: it, not the registry, is what actually ends the
work. BRIEF 608: the search asks its routes one at a time
(`SEARCH_ROUTES`), each on its own thread under what is left of the one
budget, so a cancel (the registry's timeout, or a reply coming) ends the
walk at once and leaves at most one route's thread to finish alone.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any
from urllib.parse import urlsplit

import httpx

from .config import ToolsConfig
from .registry import Tool

log = logging.getLogger(__name__)

FAMILY = "web"

#: `web.py:24`, carried. RRRobot sends `reachyd/0.1`.
USER_AGENT = "hexapod-brain/0.1"

#: `web.py:26`, carried.
MAX_REDIRECTS = 5

#: New (see the module docstring). Anything else is refused before the body is
#: read, so a 200 MB video is a sentence rather than a 2 MB prefix of one.
TEXT_CONTENT_TYPES = (
    "text/",
    "application/json",
    "application/xml",
    "application/xhtml+xml",
    "application/rss+xml",
    "application/atom+xml",
    "application/ld+json",
)

_SCRIPT_OR_STYLE = re.compile(r"(?is)<(script|style|noscript|template)\b.*?</\1\s*>")
_COMMENT = re.compile(r"(?s)<!--.*?-->")
_BLOCK_END = re.compile(r"(?i)</(p|div|li|tr|h[1-6]|section|article|br)\s*>|<br\s*/?>")
_TAG = re.compile(r"(?s)<[^>]+>")
_BLANK_LINES = re.compile(r"\n{3,}")
_SPACES = re.compile(r"[ \t\r\f\v]+")

#: Task 12, closing addition 3: the announce rule's `expected_s`, and the
#: line each tool falls back to when the turn gave no lead of its own. Neither
#: web tool has a measured wall time on this box -- nothing on the LAN has
#: reached DuckDuckGo from a test -- so these are the honest shape of the call
#: rather than a measurement: one round trip over the internet, which is over
#: `SLOW_TOOL_S` by any reading and is what `prompts/TOOLS.md` already says
#: ("**ALWAYS emit one short line** ... `web_search`, `web_fetch`"). The two
#: lines are the rules' own examples, one each, so the robot does not say the
#: same words for a search and a fetch.
FETCH_EXPECTED_S = 2.0
SEARCH_EXPECTED_S = 2.0
FETCH_PLACEHOLDER = "Give me a sec."
SEARCH_PLACEHOLDER = "One moment, checking."

FETCH_DESCRIPTION = (
    "Fetch a web page and return its text. Give a full http(s) URL. Large "
    "pages are truncated and non-text URLs are refused. Say one short line "
    "before you call it."
)

FETCH_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "url": {"type": "string", "description": "The full http:// or https:// URL."}
    },
    "required": ["url"],
    "additionalProperties": False,
}

#: `docs/rules/archive/tools-rrrobot-2026-09-06.md` T8: the honest description of a tool that works.
SEARCH_DESCRIPTION = (
    "Search the web and get back the top results, each a title, a short "
    "summary and a link. Use it for anything current, anything you cannot "
    "confirm from what you already know, and anything you would otherwise "
    "guess at. Follow up with web_fetch when a result needs reading in full. "
    "Say one short line before you call it."
)

SEARCH_PARAMETERS: Mapping[str, Any] = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "What to search for, as you would type it."},
        "max_results": {
            "type": "integer",
            "description": "How many results to return. Defaults to 5.",
            "minimum": 1,
            "maximum": 20,
        },
    },
    "required": ["query"],
    "additionalProperties": False,
}


#: **BRIEF 608: THE ROUTES `web_search` HAS.** Each is one of ddgs's text
#: engines, asked on its own and in this order (ddgs's "auto" shuffled them,
#: asked two at a time and answered with the LAST error it saw, so one dead
#: engine could end a search the others would have answered, and a refusal --
#: an engine's non-200, which ddgs reads as an empty page -- was invisible).
#: Since 11-17 on gx10-1, 9 of 300 searches failed outright, every one on the
#: last engine's error (grokipedia's TLS alert 6, google's 2, a mojeek timeout
#: 1), and 129 came back empty with no way to tell an empty index from a
#: refused one. A route that refuses (a non-200, a TLS alert, a timeout, any
#: error) is left for the next; one that answers empty is not a refusal, and
#: the next route is asked too.
SEARCH_ROUTES = ("google", "duckduckgo", "brave", "mojeek", "yahoo", "startpage",
                 "wikipedia", "grokipedia")
#: **A REFUSED ROUTE IS ASKED AGAIN BY ITS OWN PRESSURE**, never on every call
#: and never by a timer or a count: its refusal is stamped on the route
#: (`SearchRoutes.refused`) and leaves `ROUTE_REFUSED_W` on it, halving every
#: `ROUTE_REFUSED_HL_S`; the route is asked in its turn again once that has
#: fallen to `ROUTE_WANT` (one half-life), and a route that answers clears it.
#: WORKING VALUES (608): a refusal measured on gx10-1 is a stretch of hours
#: (google's on 11-23 at 04:03Z and again at 15:55Z), not of seconds.
ROUTE_REFUSED_W = 2.0
ROUTE_WANT = 1.0
ROUTE_REFUSED_HL_S = 1800.0

#: BRIEF 608: the key a failed read carries the page (or the search) it lost,
#: in words. A reading pass that found nothing and carries one LOST ITS SOURCE
#: (`mind.goals.lost_sources`): its step is not an attempt made.
UNREAD = "unread"
#: BRIEF 611: the key an EMPTY search carries its query in, in words ("the
#: search for '<query>' found nothing"). A reading pass whose every search came
#: back empty and that read nothing else brought nothing back to read
#: (`inner_life.unread_of`): its step is not an attempt made with a source.
FOUND_NOTHING = "found_nothing"
#: BRIEF 608 (decision 216): what a read a reply took returns. The pass that
#: made it is aborted with it and runs again after the reply (598's scope).
ABORTED_FOR_REPLY = "stopped: a reply is coming"


class RouteRefused(Exception):
    """BRIEF 608: a search route answered with something other than a page
    of results (its HTTP status, in words)."""


class SearchRoutes:
    """BRIEF 608: the routes, and each refused one's stamp. Process memory
    (a restart asks every route again); nothing here waits or keeps time."""

    def __init__(self, routes: Sequence[str] = SEARCH_ROUTES, *,
                 clock: Callable[[], float] = time.time) -> None:
        self.routes = tuple(routes)
        self.clock = clock
        #: route -> (when it refused, what it said)
        self.refused: dict[str, tuple[float, str]] = {}

    def pressure(self, route: str, now: float) -> float:
        from mind.common import pressure

        held = self.refused.get(route)
        return pressure(None if held is None else held[0], now=now,
                        weight=ROUTE_REFUSED_W, half_life=ROUTE_REFUSED_HL_S)

    def order(self, now: float) -> list[str]:
        """The routes to ask now, in order: every route whose refusal has
        fallen to the want; with none, the least-pressed refused one."""
        open_ = [r for r in self.routes if self.pressure(r, now) <= ROUTE_WANT]
        if open_:
            return open_
        return sorted(self.routes, key=lambda r: self.pressure(r, now))[:1]

    def refuse(self, route: str, why: str, now: float) -> None:
        self.refused[route] = (float(now), why)

    def answered(self, route: str) -> None:
        self.refused.pop(route, None)


def _route_search(query: str, *, max_results: int, timeout_s: float,
                  route: str) -> list[dict[str, Any]]:
    """BRIEF 608: ONE route, synchronous, on a worker thread; may raise.

    The route's ddgs engine asked alone, its request wrapped so a non-200 is
    a `RouteRefused` naming the status rather than ddgs's silent empty page.
    `DDGS_PROXY` reaches it as ddgs's own `DDGS()` would hand it on."""
    from ddgs.engines import ENGINES

    engine_class = ENGINES.get("text", {}).get(route)
    if engine_class is None:
        raise RouteRefused(f"{route} is not a route this ddgs has")
    engine = engine_class(proxy=os.environ.get("DDGS_PROXY"),
                          timeout=max(1, int(round(timeout_s))))

    def request(*args: Any, **kwargs: Any) -> str:
        response = engine.http_client.request(*args, **kwargs)
        if response.status_code != 200:
            raise RouteRefused(f"HTTP {response.status_code}")
        return str(response.text)

    engine.request = request  # type: ignore[method-assign]
    found = engine.search(query) or []
    return [dict(vars(hit)) for hit in found][:max_results]


class _WebRead:
    """BRIEF 608 (decision 216): one web read under way for deferrable work,
    tracked on its `deferrable` scope as a Tier B call is
    (`DeferrableScope.track`), so a reply that becomes certain
    (`ModelGateway.abort_deferrable`) cancels it."""

    __slots__ = ("aborted_by", "consumer", "task")

    def __init__(self, consumer: str, task: asyncio.Future[Any]) -> None:
        self.consumer = consumer
        self.task = task
        self.aborted_by: str | None = None

    def abort(self, reason: str, *, force: bool = False) -> bool:
        del force
        if self.aborted_by is not None or self.task.done():
            return False
        self.aborted_by = reason or "a reply is coming"
        self.task.cancel()
        return True


def _reply_coming(ctx: Any) -> bool:
    """Is the reply hold up (598's `SpeechHold.reply_held`)? Unreadable: no."""
    hold = getattr(getattr(ctx, "gateway", None), "ambient_hold", None)
    held = getattr(hold, "reply_held", None)
    if not callable(held):
        return False
    try:
        return bool(held())
    except Exception:  # noqa: BLE001 - an unreadable hold holds nothing
        return False


async def deferrable_read(consumer: str, ctx: Any,
                          work: Callable[[], Awaitable[dict[str, Any]]],
                          what: Mapping[str, Any]) -> dict[str, Any]:
    """BRIEF 608 (decision 216): a web read is the reply's own when the reply
    called it (`deferrable.in_reply()`, or no scope: never cancelled here);
    under an inner-life or research step's scope it is deferrable work: not
    started while a reply is coming, and cancelled under way when one becomes
    certain. Either loss is the scope's (`lost`), so its owner runs again after
    the reply; the read returns `ABORTED_FOR_REPLY`, never a failed page."""
    from ..gateway import deferrable

    scope = deferrable.current()
    if scope is None or deferrable.in_reply():
        return await work()
    stopped = {"ok": False, **dict(what), "aborted": ABORTED_FOR_REPLY,
               "error": f"{consumer} was {ABORTED_FOR_REPLY}; nothing was read"}
    if _reply_coming(ctx):
        scope.lost.append(consumer)
        return stopped
    task = asyncio.ensure_future(work())
    read = _WebRead(consumer, task)
    scope.track(read)
    try:
        return await task
    except asyncio.CancelledError:
        current = asyncio.current_task()
        if read.aborted_by is not None and task.cancelled() and not (
                current is not None and current.cancelling()):
            log.info("%s: stopped under way for a reply coming (%s)", consumer,
                     read.aborted_by)
            return stopped
        task.cancel()
        raise
    finally:
        scope.untrack(read)


def _why_unread(status: int | None = None, *, content_type: str = "",
                exc: BaseException | None = None, timeout_s: float = 0.0) -> str:
    """BRIEF 608: why a page could not be read, in plain words."""
    if status is not None:
        if status in (401, 403):
            return f"the site refused to serve it (HTTP {status})"
        if status in (404, 410):
            return f"the page is not there (HTTP {status})"
        if status == 429:
            return f"the site is turning requests away for now (HTTP {status})"
        if status >= 500:
            return f"the site failed to serve it (HTTP {status})"
        return f"the site answered HTTP {status}"
    if content_type:
        return f"it is not a text page ({content_type})"
    if isinstance(exc, httpx.TimeoutException):
        return f"the site did not answer within {timeout_s:g} s"
    words = str(exc or "")
    if "Name or service not known" in words or "nodename nor servname" in words \
            or "getaddrinfo" in words:
        return "the site's name does not resolve, so the site may be gone"
    return f"the connection failed ({type(exc).__name__}: {words})"


def unread_page(url: str, error: str, why: str, **extra: Any) -> dict[str, Any]:
    """BRIEF 608: a fetch that failed, as a plain result the model can act on:
    which page, and why, and that nothing from it is known."""
    sentence = f"{url}: {why}"
    return {"ok": False, **extra, "url": url, "error": error, UNREAD: sentence,
            "text": (f"Could not read {url}: {why}. Nothing from that page is known; "
                     "use another result, or say it could not be read.")}


def is_text(content_type: str) -> bool:
    """True when the body is worth running the extractor over."""
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    if not kind:
        # `Content-Type` absent: RRRobot would have squeezed it anyway, and a
        # server that omits it usually serves text. Extract and let the caps
        # bound the damage.
        return True
    return any(kind.startswith(prefix) for prefix in TEXT_CONTENT_TYPES)


def extract_text(body: str, content_type: str) -> str:
    """HTML to something a model can read; anything else through unchanged.

    RRRobot squeezes HTML with two regexes (`web.py:30-34`). This keeps that
    shape -- no parser, no dependency -- and adds three things the two regexes
    lose: comments, a newline where a block element ends (so a list does not
    become one run-on line), and HTML entities decoded.
    """
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    if kind and not (kind.startswith("text/html") or kind.endswith("xhtml+xml")):
        return body.strip()
    text = _SCRIPT_OR_STYLE.sub(" ", body)
    text = _COMMENT.sub(" ", text)
    text = _BLOCK_END.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = html.unescape(text)
    text = _SPACES.sub(" ", text)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return _BLANK_LINES.sub("\n\n", text).strip()


def _decoded_text(raw: bytes, encoding: str, content_type: str) -> str:
    """`fetch`'s CPU half: the body decoded and its text extracted."""
    return extract_text(raw.decode(encoding, errors="replace"), content_type)


async def fetch(
    url: str,
    config: ToolsConfig,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, Any]:
    """One GET, streamed and capped. Returns the result body, never raises."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        # `web.py:39-40`, verbatim.
        return {"ok": False, "error": "url must be http(s)"}
    if not parts.netloc:
        return {"ok": False, "error": "url has no host"}
    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,text/plain,*/*;q=0.5"}
    try:
        async with httpx.AsyncClient(
            timeout=config.web_fetch_timeout_s,
            follow_redirects=True,
            max_redirects=MAX_REDIRECTS,
            transport=transport,
        ) as client:
            async with client.stream("GET", url, headers=headers) as response:
                content_type = response.headers.get("content-type", "")
                if response.status_code >= 400:
                    #: BRIEF 608: which page, and why, in plain words.
                    return unread_page(
                        url, f"fetch returned HTTP {response.status_code}",
                        _why_unread(response.status_code), status=response.status_code)
                if not is_text(content_type):
                    kind = content_type.split(';')[0].strip()
                    return unread_page(url, f"not text ({kind})",
                                       _why_unread(content_type=kind),
                                       status=response.status_code,
                                       content_type=content_type)
                chunks: list[bytes] = []
                size = 0
                truncated = False
                async for chunk in response.aiter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= config.web_max_bytes:
                        # `web.py:45`: abort the stream, do not buffer the rest.
                        truncated = True
                        break
                raw = b"".join(chunks)[: config.web_max_bytes]
                encoding = response.encoding or "utf-8"
    except (httpx.HTTPError, OSError) as exc:
        log.warning("web_fetch failed for %s: %s", url, exc)
        return unread_page(url, f"fetch failed: {type(exc).__name__}: {exc}",
                           _why_unread(exc=exc, timeout_s=config.web_fetch_timeout_s))

    #: BRIEF 599 (decision 216): the decode and the regex pass over up to
    #: `web_max_bytes` of HTML run on a worker thread, never on the brain's
    #: loop, which a voice turn of his shares with every web read.
    text = await asyncio.to_thread(_decoded_text, raw, encoding, content_type)
    if len(text) > config.web_max_text:
        text = text[: config.web_max_text]
        truncated = True
    return {
        "ok": True,
        "status": 200,
        "content_type": content_type,
        "text": text,
        "truncated": truncated,
    }


def format_results(hits: Sequence[Mapping[str, Any]]) -> str:
    """`- title: body [href]` per line -- `web.py:80-83`, carried."""
    lines = []
    for hit in hits:
        title = str(hit.get("title") or "").strip()
        body = str(hit.get("body") or "").strip()
        href = str(hit.get("href") or hit.get("url") or "").strip()
        lines.append(f"- {title}: {body} [{href}]".strip())
    return "\n".join(lines)


def empty_search(query: str) -> dict[str, Any]:
    """BRIEF 611: a search every route answered empty, as a plain result the
    model can act on: the query, that it found nothing, and to search again
    with fewer, plainer words, so the next try differs. `FOUND_NOTHING`
    carries it in words for the pass's accounting (`inner_life.unread_of`)."""
    return {"ok": True, "count": 0, "query": query,
            FOUND_NOTHING: f"the search for {query!r} found nothing",
            "text": (f"The search for {query!r} found nothing. Search again with fewer, "
                     "plainer words (a few key words, no quotes, not a whole sentence), "
                     "or say nothing was found.")}


def _no_results(text: str) -> bool:
    """ddgs 9.x raises "No results found." where 8.x returned []: an empty
    answer, not a refusal (`web.py:84`, carried)."""
    return "no results" in text.lower()


def build(
    config: ToolsConfig,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    search: Callable[..., list[dict[str, Any]]] | None = None,
    routes: SearchRoutes | None = None,
) -> list[Tool]:
    """The web family: `web_fetch` and `web_search`, both read-only.

    `transport`, `search` (ONE route: `search(query, max_results=,
    timeout_s=, route=)`) and `routes` are the tests' seams; production
    passes none of them.
    """
    searcher = search or _route_search
    table = routes if routes is not None else SearchRoutes()

    async def web_fetch(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        url = arguments.get("url")
        if not isinstance(url, str) or not url.strip():
            return {"ok": False, "error": "url is required"}
        page = url.strip()
        return await deferrable_read(
            "web_fetch", ctx, lambda: fetch(page, config, transport=transport),
            {"url": page})

    async def walk(query: str, limit: int) -> dict[str, Any]:
        """BRIEF 608: the routes in their order, under the one search budget.
        The first that answers with results is the answer; a refusal is
        stamped on its route and the next is asked; an empty answer asks the
        next too. All empty: no results. Nothing but refusals: unavailable.

        BRIEF 611: an empty answer is NOT stamped on its route. The 129 empty
        searches re-run from gx10-2 (`bench/611/`) found the routes, not the
        queries, at fault -- mojeek and startpage empty even for one plain
        word, yahoo empty on a query it answered two minutes later -- and an
        empty answer cannot be told from an honest one, so it only asks the
        next route; all empty is `empty_search`, which names the query."""
        budget = float(config.web_search_timeout_s)
        started = time.monotonic()
        refused: list[str] = []
        empty = False
        for route in table.order(table.clock()):
            left = budget - (time.monotonic() - started)
            if left <= 0:
                refused.append(f"no time left for {route}")
                break
            try:
                hits = await asyncio.to_thread(searcher, query, max_results=limit,
                                               timeout_s=left, route=route)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - `web.py:78`: an engine
                # raises on a refusal, a rate limit, the network, a timeout.
                message = str(exc)
                if _no_results(message):
                    table.answered(route)
                    empty = True
                    continue
                why = f"{type(exc).__name__}: {message}"
                table.refuse(route, why, table.clock())
                refused.append(f"{route}: {why}")
                log.info("web_search: route %s refused (%s); asking the next", route,
                         why[:200])
                continue
            table.answered(route)
            if hits:
                return {"ok": True, "count": len(hits), "text": format_results(hits),
                        "route": route}
            empty = True
        if empty or not refused:
            return empty_search(query)
        log.warning("web_search failed for %r on every route: %s", query,
                    "; ".join(refused)[:600])
        why = "; ".join(refused)
        return {"ok": False, "query": query, "error": f"search unavailable: {why}",
                UNREAD: f"the search for {query!r}: every route refused",
                "text": (f"The search for {query!r} could not be made: every search "
                         "route refused it. Nothing was found or ruled out; say it "
                         "could not be looked up.")}

    async def web_search(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            # `web.py:70-71`, verbatim.
            return {"ok": False, "error": "empty query"}
        requested = arguments.get("max_results", config.web_max_results)
        if isinstance(requested, bool) or not isinstance(requested, int):
            return {"ok": False, "error": "max_results must be a whole number"}
        limit = max(1, min(20, requested))
        asked = query.strip()
        return await deferrable_read("web_search", ctx, lambda: walk(asked, limit),
                                     {"query": asked})

    return [
        Tool(
            name="web_fetch",
            description=FETCH_DESCRIPTION,
            parameters=FETCH_PARAMETERS,
            executor=web_fetch,
            timeout_s=config.web_fetch_timeout_s + 2.0,
            family=FAMILY,
            read_only=True,
            # Task 12, closing addition 3. `prompts/TOOLS.md` names
            # `web_fetch` in the list of calls "likely to take more than about
            # a second", and one HTTP GET of an arbitrary page under a 10 s
            # timeout is exactly that: over the line, well under the camera.
            expected_s=FETCH_EXPECTED_S,
            placeholder=FETCH_PLACEHOLDER,
        ),
        Tool(
            name="web_search",
            description=SEARCH_DESCRIPTION,
            parameters=SEARCH_PARAMETERS,
            executor=web_search,
            timeout_s=config.web_search_timeout_s + 4.0,
            family=FAMILY,
            read_only=True,
            # As above. ddgs is a round trip to DuckDuckGo on a thread under
            # an 8 s timeout.
            expected_s=SEARCH_EXPECTED_S,
            placeholder=SEARCH_PLACEHOLDER,
        ),
    ]

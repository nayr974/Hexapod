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
`DDGS(timeout=...)` matters: it, not the registry, is what actually ends the
work.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
from collections.abc import Callable, Mapping, Sequence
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
                    return {
                        "ok": False,
                        "status": response.status_code,
                        "error": f"fetch returned HTTP {response.status_code}",
                    }
                if not is_text(content_type):
                    return {
                        "ok": False,
                        "status": response.status_code,
                        "content_type": content_type,
                        "error": f"not text ({content_type.split(';')[0].strip()})",
                    }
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
        return {"ok": False, "error": f"fetch failed: {type(exc).__name__}: {exc}"}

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


def _ddgs_search(query: str, *, max_results: int, timeout_s: float) -> list[dict[str, Any]]:
    """The synchronous ddgs call. Runs on a worker thread; may raise."""
    from ddgs import DDGS

    # ddgs takes whole seconds and applies it per engine wait.
    return DDGS(timeout=max(1, int(round(timeout_s)))).text(query, max_results=max_results)


def format_results(hits: Sequence[Mapping[str, Any]]) -> str:
    """`- title: body [href]` per line -- `web.py:80-83`, carried."""
    lines = []
    for hit in hits:
        title = str(hit.get("title") or "").strip()
        body = str(hit.get("body") or "").strip()
        href = str(hit.get("href") or hit.get("url") or "").strip()
        lines.append(f"- {title}: {body} [{href}]".strip())
    return "\n".join(lines)


def build(
    config: ToolsConfig,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    search: Callable[..., list[dict[str, Any]]] | None = None,
) -> list[Tool]:
    """The web family: `web_fetch` and `web_search`, both read-only.

    `transport` and `search` are the tests' seams; production passes neither.
    """
    searcher = search or _ddgs_search

    async def web_fetch(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        url = arguments.get("url")
        if not isinstance(url, str) or not url.strip():
            return {"ok": False, "error": "url is required"}
        return await fetch(url.strip(), config, transport=transport)

    async def web_search(arguments: Mapping[str, Any], ctx: Any) -> dict[str, Any]:
        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip():
            # `web.py:70-71`, verbatim.
            return {"ok": False, "error": "empty query"}
        requested = arguments.get("max_results", config.web_max_results)
        if isinstance(requested, bool) or not isinstance(requested, int):
            return {"ok": False, "error": "max_results must be a whole number"}
        limit = max(1, min(20, requested))
        try:
            hits = await asyncio.to_thread(
                searcher,
                query.strip(),
                max_results=limit,
                timeout_s=config.web_search_timeout_s,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - `web.py:78`, ddgs raises on
            # rate-limit, network, import -- and, since 9.x, on "no results".
            message = str(exc)
            if "no results" in message.lower():
                # `web.py:84`, carried: an empty search is a fact, not an error.
                return {"ok": True, "count": 0, "text": "no results found"}
            log.warning("web_search failed for %r", query, exc_info=True)
            return {"ok": False, "error": f"search unavailable: {type(exc).__name__}: {message}"}
        if not hits:
            return {"ok": True, "count": 0, "text": "no results found"}
        return {"ok": True, "count": len(hits), "text": format_results(hits)}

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

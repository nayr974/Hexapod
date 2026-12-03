"""BRIEF 730 (2): the feed's preparation, off the voice path (`mind.feed`).

Run by the mind loop's agenda tick BEFORE its collect, inside `PREP_BUDGET_S`
of the tick's sixty seconds. No model call but the embedder (bge-small, the
gateway's `embed`, `scheduler.hold.embed_deferrable`: not started while a
reply is coming). Once per summarise run (its `sha`):

1. the summariser's stories (`state.briefing.summary`) embedded, and each
   given its headline: the fetch's feed row nearest it in meaning (its source
   and its link), each feed row's title embedded once and kept in process;
2. the stories of the briefing he was given, embedded, so a story it carried
   weighs little;
3. the stories taken, each kept as a `feed_story` row, and the one that
   stands chosen among the day's (`mind.feed.take_summary`, a worker thread);
4. that story's article read when it has a link, by the existing deferrable
   web read (`tools.web.deferrable_read` over `web.fetch`, a guarded page).

Every store read and write is on a worker thread; nothing here runs on a
reply's path. Never raises.
"""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace
from typing import Any

log = logging.getLogger("brain.mind_loop.feed")

#: Of the agenda tick's 60 s wall cap, what the preparation may take.
PREP_BUDGET_S = 40.0
CONSUMER_EMBED = "feed.title"
CONSUMER_READ = "feed.read"
#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
PRIORITY_EMBED = 1
EMBED_DEADLINE_S = 30.0

#: Each feed row's vector, by its title's hash, so a title is embedded once.
#: BRIEF 763 (5): pruned at each take to the titles still on the shelf (the
#: rows `new_rows` reads) and those of the stories told or standing.
_STORIES: dict[str, list[float]] = {}
#: BRIEF 763 (3): the titles are embedded in chunks of this many, each kept
#: as it lands, so a restart's 400 titles are not one batch and a cancel (the
#: tick's budget) keeps what was made.
TITLE_CHUNK = 32


async def embed_texts(gateway: Any, texts: list[str], consumer: str) -> list[list[float]] | None:
    """One batch through the gateway's embedder, as deferrable work; None when
    there is no embedder or it failed (the stories then score by nothing of
    meaning, at the his-feed floor)."""
    if getattr(gateway, "embed", None) is None:
        return None
    if not texts:
        return []
    from ..scheduler.hold import embed_deferrable

    try:
        got = await embed_deferrable(gateway, texts, f"embed:{consumer}",
                                     deadline_s=EMBED_DEADLINE_S, priority=PRIORITY_EMBED,
                                     tags={"consumer": consumer})
    except Exception as exc:  # noqa: BLE001
        log.warning("feed: %s not embedded (%s: %s)", consumer, type(exc).__name__, exc)
        return None
    return [[float(x) for x in v] for v in got]


async def refused_host(url: str) -> str:
    """Why `url`'s host is not fetched ("" when it may be): no host, or a
    name or address that is or resolves to anything not globally routable
    (loopback, private, link-local, reserved). Resolved off the loop. Never
    raises. Every redirect hop is checked again by `GuardedTransport`."""
    import ipaddress
    import socket
    from urllib.parse import urlsplit

    try:
        host = (urlsplit(str(url)).hostname or "").strip().rstrip(".").lower()
    except ValueError:
        return "the link is not a url"
    if not host:
        return "the link has no host"
    if host == "localhost" or host.endswith(".localhost"):
        return f"{host} is this machine"
    try:
        addrs = [ipaddress.ip_address(host)]
    except ValueError:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                host, None, type=socket.SOCK_STREAM)
        except OSError as exc:
            return f"{host} did not resolve ({type(exc).__name__})"
        addrs = []
        for info in infos:
            try:
                addrs.append(ipaddress.ip_address(str(info[4][0]).split("%", 1)[0]))
            except ValueError:
                continue
        if not addrs:
            return f"{host} did not resolve"
    for addr in addrs:
        mapped = getattr(addr, "ipv4_mapped", None)
        if not (mapped or addr).is_global:
            return f"{host} is not a public address ({addr})"
    return ""


def _guarded_transport_class() -> type:
    import httpx

    class GuardedTransport(httpx.AsyncBaseTransport):
        """BRIEF 763 (7), planning's follow-up: EVERY request the fetch makes,
        the first and each redirect it follows, has its host checked by
        `refused_host` before it is sent; a refused hop is a connect error,
        which `web.fetch` returns as an unread page. `inner` is the network
        (an `httpx.AsyncHTTPTransport`, made at the first request)."""

        def __init__(self, inner: Any = None) -> None:
            self.inner = inner

        async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
            why = await refused_host(str(request.url))
            if why:
                raise httpx.ConnectError(f"refused: {why}", request=request)
            if self.inner is None:
                self.inner = httpx.AsyncHTTPTransport()
            return await self.inner.handle_async_request(request)

        async def aclose(self) -> None:
            if self.inner is not None:
                await self.inner.aclose()

    return GuardedTransport


def guarded_transport(inner: Any = None) -> Any:
    """A transport that refuses a non-public host on every hop."""
    return _guarded_transport_class()(inner)


async def read_article(gateway: Any, url: str, config: Any = None) -> dict[str, Any]:
    """One article, as deferrable work: not started while a reply is coming,
    cancelled under way when one becomes certain, and asked again after it."""
    if not url:
        return {"ok": False, "error": "the item has no link"}
    #: BRIEF 763 (7): a feed's link is anyone's text; no loopback or private
    #: address is fetched (the brain's own ports, the robot's network).
    why = await refused_host(url)
    if why:
        log.info("feed: an article link was refused (%s)", why)
        return {"ok": False, "error": why}
    from ..gateway import deferrable
    from ..scheduler.hold import wait_to_start
    from ..tools import web
    from ..tools.config import ToolsConfig

    cfg = config if config is not None else ToolsConfig()
    ctx = SimpleNamespace(gateway=gateway)
    while True:
        with deferrable.deferrable(CONSUMER_READ, nested=True) as scope:
            page = await web.deferrable_read(CONSUMER_READ, ctx,
                                             lambda: web.fetch(url, cfg,
                                                               transport=guarded_transport()),
                                             {"url": url})
        if not scope.lost:
            return page
        if not await wait_to_start(getattr(gateway, "ambient_hold", None)):
            return {"ok": False, "aborted": True, "error": "a reply is coming"}


async def prep(store: Any, gateway: Any, *, now: float, config: Any = None,
               read: Any = None) -> dict[str, Any]:
    """Take the newest summary's stories (once per summarise run), each its
    headline by meaning among the fetch's feed rows and the briefing he was
    given; keep them as rows; choose the story that stands; read its
    article. `read` is the article reader (`read_article` in production; a
    test's stand-in). Returns counts. No model call but the embedder. Never
    raises."""
    from mind import feed

    out = {"stories": 0, "headlines": 0, "standing": None, "read": 0}
    try:
        state = await asyncio.to_thread(feed.load, store)
        row = await asyncio.to_thread(feed.summary, store)
        sha = str(row.get("sha") or row.get("at") or "")
        paragraphs = feed.stories_of(row)
        if paragraphs and sha and state.get("summary") != sha:
            #: BRIEF 763 (2): an embedder that FAILED (None, where one exists)
            #: is not "no vectors": the run is left untaken and tried again at
            #: the next tick, rather than stamped with its stories' source,
            #: link and carried weight lost for good. No embedder at all is
            #: the scoring by nothing of meaning, as before.
            has_embed = getattr(gateway, "embed", None) is not None
            pvecs = await embed_texts(gateway, paragraphs, CONSUMER_EMBED)
            if pvecs is None and has_embed:
                out["retry"] = "stories"
                return out
            vectors = {str(i): v for i, v in enumerate(pvecs or [])}
            rows = await asyncio.to_thread(feed.new_rows, store, None, now=now)
            need = [r for r in rows if str(r.get("hash")) not in _STORIES]
            for at in range(0, len(need), TITLE_CHUNK):
                chunk = need[at:at + TITLE_CHUNK]
                got = await embed_texts(gateway, [feed.embed_text(r) for r in chunk],
                                        CONSUMER_EMBED)
                if got is None and has_embed:
                    out["retry"] = "titles"
                    return out
                _STORIES.update({str(r.get("hash")): v
                                 for r, v in zip(chunk, got or [], strict=False)})
            headlines = [(r, _STORIES[str(r.get("hash"))]) for r in rows
                         if str(r.get("hash")) in _STORIES]
            out["headlines"] = len(headlines)
            given_text = await asyncio.to_thread(feed.given_stories, store)
            given = await embed_texts(gateway, given_text, CONSUMER_EMBED)
            if given is None and has_embed:
                out["retry"] = "given"
                return out
            given = given or []
            #: Round 6 (2): the titles of the stories told or standing.
            told = [_STORIES[h] for h in feed.told_titles(state) if h in _STORIES]
            state = await asyncio.to_thread(feed.take_summary, store, now=now,
                                            vectors=vectors, headlines=headlines,
                                            given=given, told=told)
            #: BRIEF 763 (5): the cache keeps the shelf's titles and the told.
            keep = {str(r.get("hash")) for r in rows} | set(feed.told_titles(state))
            for h in [h for h in _STORIES if h not in keep]:
                del _STORIES[h]
            out["stories"] = len(paragraphs)
        out["standing"] = state.get("standing")
        reader = read or (lambda url: read_article(gateway, url, config))
        for entry in feed.to_read(state, now=now):
            page = await reader(str(entry.get("link") or ""))
            if await asyncio.to_thread(feed.note_read, store, str(entry["hash"]), page,
                                       now=now):
                out["read"] += 1
    except Exception:  # noqa: BLE001 - the agenda's collect still runs
        log.warning("feed: the preparation did not finish", exc_info=True)
    return out


__all__ = ["PREP_BUDGET_S", "embed_texts", "guarded_transport", "prep", "read_article",
           "refused_host"]

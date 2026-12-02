"""BRIEF 730 (2): the feed's preparation, off the voice path (`mind.feed`).

Run by the mind loop's agenda tick BEFORE its collect, inside `PREP_BUDGET_S`
of the tick's sixty seconds. No model call but the embedder (bge-small, the
gateway's `embed`, `scheduler.hold.embed_deferrable`: not started while a
reply is coming). Once per summarise run (its `sha`):

1. the summariser's stories (`state.briefing.summary`) embedded, and each
   given its headline: the fetch's feed row nearest it in meaning (its source
   and its link), each feed row's title embedded once and kept in process;
2. his unprompted turns of 30 days (`mind.feed.his_subjects`), each embedded
   once and kept in process (`_TABLE`), for a match at the same-subject bar;
3. the stories of the briefing he was given, embedded, so a story it carried
   weighs little;
4. the stories taken and the one that stands chosen (`mind.feed.take_summary`,
   a worker thread);
5. that story's article read when it has a link, by the existing deferrable
   web read (`tools.web.deferrable_read` over `web.fetch`, a guarded page).

Every store read and write is on a worker thread; nothing here runs on a
reply's path. Never raises.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from types import SimpleNamespace
from typing import Any

log = logging.getLogger("brain.mind_loop.feed")

#: Of the agenda tick's 60 s wall cap, what the preparation may take.
PREP_BUDGET_S = 40.0
CONSUMER_EMBED = "feed.title"
CONSUMER_TABLE = "feed.his_subjects"
CONSUMER_READ = "feed.read"
#: `docs/contracts/model-gateway.md`: "0 interactive, 1 ambient, 2 nightly".
PRIORITY_EMBED = 1
EMBED_DEADLINE_S = 30.0

#: His subjects' vectors, by `kind:ref:text-hash`, and each story's, by hash:
#: kept for the life of this process, so a text is embedded once.
_TABLE: dict[str, list[float]] = {}
_STORIES: dict[str, list[float]] = {}


def _key(row: dict[str, Any]) -> str:
    text = str(row.get("text") or "")
    return f"{row.get('ref')}:{hashlib.sha1(text.encode()).hexdigest()[:12]}"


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


async def his_table(store: Any, gateway: Any, *, now: float) -> list[dict[str, Any]]:
    """His subjects with their vectors; the new texts embedded (`_TABLE`)."""
    from mind import feed

    rows = await asyncio.to_thread(feed.his_subjects, store, now=now)
    need = [r for r in rows if r.get("vector") is None and _key(r) not in _TABLE]
    if need:
        got = await embed_texts(gateway, [str(r["text"]) for r in need], CONSUMER_TABLE)
        for r, v in zip(need, got or [], strict=False):
            _TABLE[_key(r)] = v
    out = []
    for r in rows:
        vec = r.get("vector") if r.get("vector") is not None else _TABLE.get(_key(r))
        if vec:
            out.append({**r, "vector": vec})
    return out


async def read_article(gateway: Any, url: str, config: Any = None) -> dict[str, Any]:
    """One article, as deferrable work: not started while a reply is coming,
    cancelled under way when one becomes certain, and asked again after it."""
    if not url:
        return {"ok": False, "error": "the item has no link"}
    from ..gateway import deferrable
    from ..scheduler.hold import wait_to_start
    from ..tools import web
    from ..tools.config import ToolsConfig

    cfg = config if config is not None else ToolsConfig()
    ctx = SimpleNamespace(gateway=gateway)
    while True:
        with deferrable.deferrable(CONSUMER_READ, nested=True) as scope:
            page = await web.deferrable_read(CONSUMER_READ, ctx,
                                             lambda: web.fetch(url, cfg), {"url": url})
        if not scope.lost:
            return page
        if not await wait_to_start(getattr(gateway, "ambient_hold", None)):
            return {"ok": False, "aborted": True, "error": "a reply is coming"}


async def prep(store: Any, gateway: Any, *, now: float, config: Any = None,
               read: Any = None) -> dict[str, Any]:
    """Take the newest summary's stories (once per summarise run), each its
    headline by meaning among the fetch's feed rows, his turns at the bar and
    the briefing he was given; choose the story that stands; read its
    article. `read` is the article reader (`read_article` in production; a
    test's stand-in). Returns counts. No model call but the embedder. Never
    raises."""
    from mind import feed

    out = {"stories": 0, "headlines": 0, "his": 0, "standing": None, "read": 0}
    try:
        state = await asyncio.to_thread(feed.load, store)
        row = await asyncio.to_thread(feed.summary, store)
        sha = str(row.get("sha") or row.get("at") or "")
        paragraphs = feed.stories_of(row)
        if paragraphs and sha and state.get("summary") != sha:
            pvecs = await embed_texts(gateway, paragraphs, CONSUMER_EMBED) or []
            vectors = {str(i): v for i, v in enumerate(pvecs)}
            rows = await asyncio.to_thread(feed.new_rows, store, None, now=now)
            need = [r for r in rows if str(r.get("hash")) not in _STORIES]
            if need:
                got = await embed_texts(gateway, [feed.embed_text(r) for r in need],
                                        CONSUMER_EMBED) or []
                _STORIES.update({str(r.get("hash")): v
                                 for r, v in zip(need, got, strict=False)})
            headlines = [(r, _STORIES[str(r.get("hash"))]) for r in rows
                         if str(r.get("hash")) in _STORIES]
            out["headlines"] = len(headlines)
            table = await his_table(store, gateway, now=now) if vectors else []
            out["his"] = len(table)
            given_text = await asyncio.to_thread(feed.given_stories, store)
            given = await embed_texts(gateway, given_text, CONSUMER_EMBED) or []
            state = await asyncio.to_thread(feed.take_summary, store, now=now,
                                            vectors=vectors, headlines=headlines,
                                            his=table, given=given)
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


__all__ = ["PREP_BUDGET_S", "embed_texts", "his_table", "prep", "read_article"]

"""BRIEF 799 (decision 352, "recall that is in the reply, at once").

The memory legs -- topic pages, facts and marked moments -- kept WARM in this
process and searched with no Tier B call in front of them, so what they find
is in hand when his reply's first request is built (`turn.late_context`, the
`WARM` origin). On 12-04 the late_context memory legs were in 0 of 45 first
requests: they landed about 1.2 s after his commit behind a 528 ms Tier B
judge, while the request left at a median 246 ms (794 section 6, routes D-E).

WHAT IS WARM (`WarmMemory`), decoded once and held:

* the VECTOR MATRIX: one unit row per item that has a vector -- every live
  page's own vector (`mind.page_vector.<id>`, 548's), and the facts' and the
  newest moments' vectors, made here by the gateway's embedder at ambient
  priority (`keep`), since neither has a vector of its own in the store;
* the FACTS: every `fact.*` row (by key range, 795's `key_range`), in force
  checked at each search (`fact_in_force`, the robot's day);
* the NEWEST MOMENTS: the newest `MOMENTS_WARM` `mark_moment` rows of the
  memory source (by event, on `ledger_source_event_id`, newest first).
  The whole 4.2k is 1.76 MB of JSON and 9.9 ms of decode per call (795);
  here it is read once and then only what is new.

REFRESHED ON WRITE: a `state` view hook (the key) and a ledger append hook
(the source) only MARK what changed -- a hook runs on whoever wrote, the loop
included (invariant 22), so it reads nothing -- and wake `keep`, which
re-reads exactly those keys and the moments after the last id held, on a
worker thread, then embeds what has no vector. Every search also applies the
marks first, on its own worker thread, so a fact told on the turn before is
found on this one.

THE SEARCH (`search`, a worker thread; numpy): the query's vector against the
matrix, every hit at or over quick recall's own floor (`recall.MIN_SCORE`,
0.35); an item with no vector yet is matched by its words, the share of the
query's content words it holds at the same floor. At most `PAGE_LINES` pages,
`FACT_LINES` facts and `MOMENT_LINES` moments, best first.

THE QUERY (`MemoryLegs`): his words; a turn under `recall.MIN_QUERY_CHARS`
(24) is searched by the thread it continues -- the thread note's subject
(`social.thread_note.subject`, in memory) with his words -- since "Did you
remove it?" carries its subject in the thread. No subject, no search.

Nothing here reads the store on the event loop (490, 793, 798).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

log = logging.getLogger("brain.context.warm_memory")

#: The consumer tag of the query's embed and of the items' embeds.
CONSUMER = "memory_legs"
CONSUMER_ITEMS = "memory_legs.warm"
#: The query's embed is on his turn's path: priority 0, quick recall's bound.
QUERY_DEADLINE_S = 0.4
#: The items' embeds are ambient (`docs/contracts/model-gateway.md`: "0
#: interactive, 1 ambient, 2 nightly"), in batches, deferring to a reply.
ITEM_PRIORITY = 2
EMBED_BATCH = 32
ITEM_EMBED_DEADLINE_S = 30.0
#: The newest moments held warm (795: 4,191 marked on 12-04; the tool's own
#: `recall_memory` still reaches every one).
MOMENTS_WARM = 1000
#: What one search returns, at most.
PAGE_LINES = 1
FACT_LINES = 2
MOMENT_LINES = 2
#: The vector width (bge-small, `embeddings` FLOAT[384]).
DIMENSIONS = 384

PAGE, FACT, MOMENT = "page", "fact", "moment"
FACT_PREFIX = "fact."
PAGE_PREFIX = "mind.page."
VECTOR_PREFIX = "mind.page_vector."
MOMENT_EVENT = "mark_moment"
HOOK = "warm-memory"


@dataclass
class WarmItem:
    """One warm thing: its line as the reply reads it, the words its vector
    is made of, and the vector once made (a unit row, or None)."""

    kind: str
    ident: str
    line: str
    words: str
    vector: Any = None
    payload: Any = None


def _unit(vector: Sequence[float] | None) -> Any:
    import numpy as np

    if vector is None:
        return None
    arr = np.asarray(vector, dtype=np.float32)
    if arr.shape != (DIMENSIONS,):
        return None
    norm = float(np.linalg.norm(arr))
    return arr / norm if norm else None


def _terms(text: str) -> set[str]:
    from ..tools.memory import _terms as terms

    return terms(text)


def _page_item(pid: str, page: Mapping[str, Any], held: Mapping[str, Any] | None
               ) -> WarmItem | None:
    from mind import page_cards, page_links

    from .page_vectors import vector_text

    if not page_links.live(page):
        return None
    gist = page_cards.gist_of(page)
    summary = page_cards.summary_of(page)
    line = " · ".join(p for p in (gist, summary if summary and summary != gist else "") if p)
    if not line:
        return None
    item = WarmItem(PAGE, pid, line, vector_text(page) or line)
    item.vector = _unit((held or {}).get("vector"))
    return item


def _fact_item(key: str, payload: Mapping[str, Any]) -> WarmItem | None:
    from ..tools.memory import standing_mark

    text = str(payload.get("fact") or "").strip()
    if not text:
        return None
    who = str(payload.get("who") or "")
    when = str(payload.get("at") or "")[:10]
    line = " · ".join(p for p in (when, who, standing_mark(payload), text) if p)
    return WarmItem(FACT, key, line, f"{who} {text}".strip(), payload=dict(payload))


def _moment_item(row: Mapping[str, Any]) -> WarmItem | None:
    payload = row.get("json") if isinstance(row.get("json"), Mapping) else {}
    text = str(payload.get("moment") or "").strip()
    if not text:
        return None
    when = str(payload.get("at") or "")[:16]
    return WarmItem(MOMENT, str(row.get("id")), " · ".join(p for p in (when, text) if p), text)


class WarmMemory:
    """The pages' vectors, the facts and the newest moments, in memory."""

    def __init__(self, store: Any, *, moments_source: str = "memory",
                 newest: int = MOMENTS_WARM,
                 today: Callable[[], Any] | None = None) -> None:
        self.store = store
        self.moments_source = str(moments_source or "memory")
        self.newest = int(newest)
        self._today = today
        self._lock = threading.Lock()
        self._items: dict[tuple[str, str], WarmItem] = {}
        self._loaded = False
        self._dirty: set[str] = set()
        self._moments_dirty = False
        self._last_moment = 0
        #: The matrix over the items with a vector, rebuilt when one changes.
        self._matrix: Any = None
        self._rows: list[WarmItem] = []
        self._stale_matrix = True
        #: `keep`'s wake, set from a hook on any thread.
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.Event | None = None
        self.counters: dict[str, int] = {"loads": 0, "refreshes": 0, "searches": 0,
                                         "embedded": 0, "embed_failed": 0}

    # -- refreshed on write: the hooks mark, they never read -----------------

    def attach(self) -> None:
        """The store's two hooks. Never raises."""
        try:
            self.store.register_view_hook(HOOK, self._on_state, tables=("state",))
            self.store.register_append_hook(HOOK, self._on_append)
        except Exception:  # noqa: BLE001 - unwarmed is the tool's own legs
            log.warning("warm memory: the store's hooks were not registered", exc_info=True)

    def _on_state(self, table: str, key: str | None) -> None:
        if table != "state" or not key or not key.startswith(
                (FACT_PREFIX, PAGE_PREFIX, VECTOR_PREFIX)):
            return
        with self._lock:
            self._dirty.add(key)
        self._notify()

    def _on_append(self, table: str, source: Any) -> None:
        if table != "ledger" or source != self.moments_source:
            return
        with self._lock:
            self._moments_dirty = True
        self._notify()

    def _notify(self) -> None:
        loop, wake = self._loop, self._wake
        if loop is None or wake is None or loop.is_closed():
            return
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(wake.set)

    # -- the reads: a worker thread only --------------------------------------

    def load(self) -> int:
        """Everything, read once (a worker thread). The number of items."""
        from mind import pages as mind_pages

        from ..tools.memory import key_range

        items: dict[tuple[str, str], WarmItem] = {}
        vectors = {str(r.get("key") or "")[len(VECTOR_PREFIX):]: r.get("json")
                   for r in self.store.query("state", key_range(VECTOR_PREFIX))}
        for row in self.store.query("state", key_range(PAGE_PREFIX)):
            key = str(row.get("key") or "")
            payload = row.get("json")
            if not key.startswith(PAGE_PREFIX) or not isinstance(payload, Mapping):
                continue
            pid = key[len(PAGE_PREFIX):]
            page = mind_pages.empty_page(pid)
            page.update(payload)
            held = vectors.get(pid)
            item = _page_item(pid, page, held if isinstance(held, Mapping) else None)
            if item is not None:
                items[(PAGE, pid)] = item
        for row in self.store.query("state", key_range(FACT_PREFIX)):
            payload = row.get("json")
            if isinstance(payload, Mapping):
                item = _fact_item(str(row.get("key") or ""), payload)
                if item is not None:
                    items[(FACT, item.ident)] = item
        last = 0
        for row in self.store.query("ledger", {"source": self.moments_source,
                                               "event": MOMENT_EVENT},
                                    order="id desc", limit=self.newest):
            last = max(last, int(row.get("id") or 0))
            item = _moment_item(row)
            if item is not None:
                items[(MOMENT, item.ident)] = item
        with self._lock:
            #: A vector already made for the same words is kept.
            for k, item in items.items():
                old = self._items.get(k)
                if old is not None and item.vector is None and old.words == item.words:
                    item.vector = old.vector
            self._items = items
            self._last_moment = max(self._last_moment, last)
            self._moments_dirty = False
            self._dirty.clear()
            self._loaded = True
            self._stale_matrix = True
            self.counters["loads"] += 1
        return len(items)

    def refresh(self) -> int:
        """What the hooks marked, re-read (a worker thread). The number of
        keys and moments taken."""
        if not self._loaded:
            return self.load()
        with self._lock:
            keys, self._dirty = self._dirty, set()
            moments, self._moments_dirty = self._moments_dirty, False
            after = self._last_moment
        if not keys and not moments:
            return 0
        from mind import pages as mind_pages

        changed: dict[tuple[str, str], WarmItem | None] = {}
        pids = set()
        for key in keys:
            if key.startswith(FACT_PREFIX):
                row = self.store.get("state", key)
                payload = (row or {}).get("json")
                changed[(FACT, key)] = (_fact_item(key, payload)
                                        if isinstance(payload, Mapping) else None)
            elif key.startswith(VECTOR_PREFIX):
                pids.add(key[len(VECTOR_PREFIX):])
            elif key.startswith(PAGE_PREFIX):
                pids.add(key[len(PAGE_PREFIX):])
        for pid in pids:
            row = self.store.get("state", PAGE_PREFIX + pid)
            payload = (row or {}).get("json")
            held = (self.store.get("state", VECTOR_PREFIX + pid) or {}).get("json")
            if isinstance(payload, Mapping):
                page = mind_pages.empty_page(pid)
                page.update(payload)
                changed[(PAGE, pid)] = _page_item(
                    pid, page, held if isinstance(held, Mapping) else None)
            else:
                changed[(PAGE, pid)] = None
        last = after
        if moments:
            for row in self.store.query("ledger", {"source": self.moments_source,
                                                   "event": MOMENT_EVENT,
                                                   "id": {">": int(after)}},
                                        order="id desc", limit=self.newest):
                last = max(last, int(row.get("id") or 0))
                changed[(MOMENT, str(row.get("id")))] = _moment_item(row)
        with self._lock:
            for k, item in changed.items():
                old = self._items.get(k)
                if item is None:
                    self._items.pop(k, None)
                    continue
                if (old is not None and item.vector is None and item.kind != PAGE
                        and old.words == item.words):
                    item.vector = old.vector
                self._items[k] = item
            self._last_moment = max(self._last_moment, last)
            held = sorted((k for k in self._items if k[0] == MOMENT),
                          key=lambda k: int(k[1]))
            for k in held[:max(0, len(held) - self.newest)]:
                self._items.pop(k, None)
            self._stale_matrix = True
            self.counters["refreshes"] += 1
        return len(changed)

    # -- the items' vectors ----------------------------------------------------

    def unembedded(self, limit: int = EMBED_BATCH) -> list[tuple[tuple[str, str], str]]:
        """Facts and moments with no vector yet, newest moments first. Pure
        memory (no read)."""
        with self._lock:
            out = [(k, it.words) for k, it in self._items.items()
                   if it.vector is None and it.kind != PAGE and it.words]
        out.sort(key=lambda x: (x[0][0] != FACT, -int(x[0][1]) if x[0][1].isdigit() else 0))
        return out[:limit]

    def put_vectors(self, keys: Sequence[tuple[str, str]], words: Sequence[str],
                    vectors: Sequence[Sequence[float]]) -> int:
        put = 0
        with self._lock:
            for k, text, vector in zip(keys, words, vectors, strict=False):
                item = self._items.get(k)
                unit = _unit(vector)
                if item is None or unit is None or item.words != text:
                    continue
                item.vector = unit
                put += 1
            if put:
                self._stale_matrix = True
                self.counters["embedded"] += put
        return put

    async def keep(self, gateway: Any) -> None:
        """The keeper, on the loop: the load and every refresh on a worker
        thread, the items' embeds through the gateway (deferring to a reply).
        Runs until cancelled; never raises otherwise."""
        self._loop = asyncio.get_running_loop()
        self._wake = asyncio.Event()
        try:
            await asyncio.to_thread(self.load)
        except Exception:  # noqa: BLE001 - a search loads it then
            log.warning("warm memory: the first load failed", exc_info=True)
        while True:
            try:
                await self._embed_missing(gateway)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - the words answer meanwhile
                self.counters["embed_failed"] += 1
                log.info("warm memory: the items were not embedded", exc_info=True)
            await self._wake.wait()
            self._wake.clear()
            try:
                await asyncio.to_thread(self.refresh)
            except Exception:  # noqa: BLE001 - the next write tries again
                log.warning("warm memory: the refresh failed", exc_info=True)

    async def _embed_missing(self, gateway: Any) -> None:
        if gateway is None or not callable(getattr(gateway, "embed", None)):
            return
        from ..scheduler.hold import embed_deferrable

        while True:
            batch = self.unembedded(EMBED_BATCH)
            if not batch:
                return
            keys = [k for k, _ in batch]
            words = [w for _, w in batch]
            made = await embed_deferrable(gateway, words, f"embed:{CONSUMER_ITEMS}",
                                          deadline_s=ITEM_EMBED_DEADLINE_S,
                                          priority=ITEM_PRIORITY,
                                          tags={"consumer": CONSUMER_ITEMS})
            if not self.put_vectors(keys, words, list(made)):
                return

    # -- the search: a worker thread -------------------------------------------

    def _matrix_now(self) -> tuple[Any, list[WarmItem]]:
        import numpy as np

        if self._stale_matrix:
            rows = [it for it in self._items.values() if it.vector is not None]
            self._rows = rows
            self._matrix = (np.vstack([it.vector for it in rows]) if rows
                            else np.zeros((0, DIMENSIONS), dtype=np.float32))
            self._stale_matrix = False
        return self._matrix, self._rows

    def search(self, text: str, vector: Sequence[float] | None = None) -> list[str]:
        """The lines for `text` (a worker thread): pages, facts, moments, each
        at or over quick recall's floor, best first, bounded per kind."""
        from ..tools.memory import fact_in_force
        from .recall import MIN_SCORE

        self.refresh()
        query = _unit(vector)
        want = _terms(text)
        today = self._today() if self._today is not None else None
        scored: list[tuple[float, WarmItem]] = []
        with self._lock:
            self.counters["searches"] += 1
            if query is not None:
                matrix, rows = self._matrix_now()
                if len(rows):
                    for i in (matrix @ query >= MIN_SCORE).nonzero()[0]:
                        scored.append((float(matrix[i] @ query), rows[i]))
            if want:
                for item in self._items.values():
                    if item.vector is not None and query is not None:
                        continue
                    share = len(want & _terms(item.words)) / len(want)
                    if share >= MIN_SCORE:
                        scored.append((share, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        bound = {PAGE: PAGE_LINES, FACT: FACT_LINES, MOMENT: MOMENT_LINES}
        taken: dict[str, list[str]] = {PAGE: [], FACT: [], MOMENT: []}
        for _score, item in scored:
            if len(taken[item.kind]) >= bound[item.kind] or item.line in taken[item.kind]:
                continue
            if item.kind == FACT and not fact_in_force(item.payload or {}, today):
                continue
            taken[item.kind].append(item.line)
        return [*taken[PAGE], *taken[FACT], *taken[MOMENT]]

    def health(self) -> dict[str, Any]:
        with self._lock:
            kinds = {k: sum(1 for x in self._items if x[0] == k) for k in (PAGE, FACT, MOMENT)}
            vectors = sum(1 for it in self._items.values() if it.vector is not None)
        return {"loaded": self._loaded, **kinds, "vectors": vectors, **self.counters}


def short(text: str) -> bool:
    """Under quick recall's trigger (`recall.MIN_QUERY_CHARS`)."""
    from .recall import MIN_QUERY_CHARS

    return len(" ".join(str(text or "").split())) < MIN_QUERY_CHARS


class MemoryLegs:
    """`LateContext.memory_legs`: `await legs(session_id, his words)` -> the
    warm lines. The query's embed on the gateway's worker thread, the search
    on another; the thread note's subject from memory. Never raises."""

    def __init__(self, warm: WarmMemory, gateway: Any, *, store: Any = None) -> None:
        self.warm = warm
        self.gateway = gateway
        self.store = store if store is not None else warm.store

    async def query_for(self, session_id: str, text: str) -> str:
        words = " ".join(str(text or "").split())
        if not words or not short(words):
            return words
        from ..social import thread_note

        known, on = thread_note.subject(session_id)
        if not known and self.store is not None:
            note = await asyncio.to_thread(thread_note.read, self.store)
            if note and str(note.get("session_id") or "") == str(session_id or ""):
                on = " ".join(str(note.get("on") or "").split())
        return f"{on} {words}" if on else ""

    async def __call__(self, session_id: str, text: str) -> list[str]:
        try:
            query = await self.query_for(session_id, text)
            if not query:
                return []
            vector = None
            embed = getattr(self.gateway, "embed", None)
            if callable(embed):
                try:
                    got = await asyncio.wait_for(
                        embed([query], query=True, priority=0, deadline_s=QUERY_DEADLINE_S,
                              tags={"consumer": CONSUMER}), QUERY_DEADLINE_S)
                    vector = got[0] if got else None
                except TimeoutError:
                    log.info("memory legs: the query's embed passed %.1f s; by words",
                             QUERY_DEADLINE_S)
                except Exception:  # noqa: BLE001 - the words answer alone
                    log.debug("memory legs: no vector for the query", exc_info=True)
            return list(await asyncio.to_thread(self.warm.search, query, vector))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a leg never costs his turn
            log.warning("memory legs: the search failed", exc_info=True)
            return []


__all__ = ["CONSUMER", "FACT", "MOMENTS_WARM", "MOMENT", "MemoryLegs", "PAGE",
           "WarmMemory", "short"]

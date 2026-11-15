"""BRIEF 490 (3): a synchronous tick's store reads, taken off the loop first.

A periodic task that runs one synchronous tick on the brain's loop (the social
moment's `MomentTask.tick` is the one this was built for) reads the store
from a dozen places deep inside that tick -- the moment, the gate, the
answerer and the decisions between them. Moving each read to a worker thread
would mean making the whole call chain async; this keeps the tick as it is
and takes its reads AHEAD of it instead:

1. `prefetch()`, on a worker thread (`asyncio.to_thread`), makes again every
   `get` and `query` the previous tick made, with the same arguments, and
   keeps each answer beside the write generations of what it read.
2. `serving()`, on the loop around the tick, answers a read from that store
   when the same call was taken ahead AND no write to what it reads has been
   seen since before it was taken -- so the answer is the one a read at that
   instant would have given. Anything else (a call not taken ahead, a table
   written since, the tick's own writes included) is read live, exactly as
   before, and recorded for the next prefetch.

A write is seen through the store's own view hook, which every `set`,
`append` and `set_speech_outcome` fires: a `get` depends on its key and on
the table's unkeyed writes, a `query` on any write to its table -- except the
tick's OWN appends through this front, whose `source` is known: a query
filtered to other sources is still answered after them (the moment writes
its `social` rows mid-tick and then reads the scrobbles). The one
window left is the hook's own (it fires after the write's commit, outside
the store's lock): a read served in those microseconds answers as a read
taken just before the write would have, which no tick can tell from its own
scheduling.

A read that is not a `get` or a `query` (raw SQL, `store.read_sql`) goes through
`read_via(store, fn, *args, tables=...)`: recorded and taken ahead the same
way, as `fn(store, *args)`, and answered only while no write to `tables`
has been seen since.

Outside `serving()`, and on any other thread, this is the store: every
attribute passes through untouched.
"""

from __future__ import annotations

import contextlib
import copy
import json
import logging
import threading
from collections.abc import Iterator
from typing import Any

log = logging.getLogger(__name__)

HOOK_NAME = "read-ahead"
#: The most distinct calls one tick's record keeps; a tick that makes more
#: reads the rest live, as before.
MAX_CALLS = 256

_MISSING = object()


def _call_key(method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    return json.dumps([method, list(args), kwargs], sort_keys=True, default=repr)


class ReadAhead:
    """The store, with one tick's reads taken ahead of it. See the module."""

    def __init__(self, store: Any, *, name: str = HOOK_NAME) -> None:
        self._store = store
        self._lock = threading.Lock()
        #: Write generations: `table` counts every write to the table,
        #: `(table, key)` the writes to one key (`key` None for an unkeyed one).
        self._gen: dict[Any, int] = {}
        #: The calls the last served tick made, in order: key -> (method, args, kwargs).
        self._calls: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]] = {}
        self._recording: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]] = {}
        #: key -> (generations it depends on, as taken BEFORE the read; the answer).
        self._ahead: dict[str, tuple[tuple[int, ...], Any]] = {}
        self._serving: int | None = None
        #: The serving tick's own appends: `table` and `(table, source)` counts.
        self._own: dict[Any, int] = {}
        self.served = 0
        self.live = 0
        self.prefetched = 0
        store.register_view_hook(name, self._written)

    # -- the write generations ------------------------------------------------
    def _written(self, table: str, key: str | None) -> None:
        with self._lock:
            self._gen[table] = self._gen.get(table, 0) + 1
            self._gen[(table, key)] = self._gen.get((table, key), 0) + 1

    @staticmethod
    def _sources(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[Any, ...] | None:
        """The `source` values a query is filtered to, or None for any other filter."""
        where = args[1] if len(args) > 1 else kwargs.get("where")
        if not isinstance(where, dict) or "source" not in where:
            return None
        src = where["source"]
        if isinstance(src, str):
            return (src,)
        if isinstance(src, (list, tuple)) and all(isinstance(x, str) for x in src):
            return tuple(src)
        return None

    def _still(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any],
               deps: tuple[int, ...]) -> bool:
        """Is an answer taken at `deps` still the one a read now would give?"""
        now = self._depends(method, args, kwargs)
        if now == deps:
            return True
        if method != "query" or now is None:
            return False
        sources = self._sources(args, kwargs)
        if sources is None:
            return False
        table = args[0] if args else kwargs.get("table")
        with self._lock:
            own = self._own.get(table, 0)
            mine = any(self._own.get((table, s), 0) for s in sources)
        #: Every write since was this tick's own append, and none to these sources.
        return now[0] - deps[0] == own and not mine

    def _depends(self, method: str, args: tuple[Any, ...],
                 kwargs: dict[str, Any]) -> tuple[int, ...] | None:
        if method == "read":
            with self._lock:
                return tuple(self._gen.get(t, 0) for t in kwargs["tables"])
        table = args[0] if args else kwargs.get("table")
        if not isinstance(table, str):
            return None
        with self._lock:
            if method == "get":
                key = args[1] if len(args) > 1 else kwargs.get("key")
                return (self._gen.get((table, key), 0), self._gen.get((table, None), 0))
            return (self._gen.get(table, 0),)

    # -- the two halves -------------------------------------------------------
    def prefetch(self) -> int:
        """Take the last tick's reads again. On a worker thread. Never raises:
        a read that fails here is read live in the tick, and fails there."""
        ahead: dict[str, tuple[tuple[int, ...], Any]] = {}
        for key, (method, args, kwargs) in list(self._calls.items()):
            deps = self._depends(method, args, kwargs)
            if deps is None:
                continue
            try:
                ahead[key] = (deps, self._call(method, args, kwargs))
            except Exception:  # noqa: BLE001 - the tick's own read will say
                continue
        self._ahead = ahead
        self.prefetched += len(ahead)
        return len(ahead)

    @contextlib.contextmanager
    def serving(self) -> Iterator[None]:
        """Answer this thread's reads from the prefetch until the block ends."""
        self._serving = threading.get_ident()
        self._recording = {}
        with self._lock:
            self._own = {}
        try:
            yield
        finally:
            self._serving = None
            self._calls = self._recording
            self._recording = {}
            self._ahead = {}

    def _call(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        if method == "read":
            return args[0](self._store, *args[1:])
        return getattr(self._store, method)(*args, **kwargs)

    def _read(self, method: str, *args: Any, **kwargs: Any) -> Any:
        if self._serving != threading.get_ident():
            return self._call(method, args, kwargs)
        key = _call_key(method, args, kwargs)
        if len(self._recording) < MAX_CALLS:
            if key not in self._recording:
                #: Copied: the caller owns its `where` and may change it after.
                self._recording[key] = (method, copy.deepcopy(args), copy.deepcopy(kwargs))
        taken = self._ahead.get(key, _MISSING)
        if taken is not _MISSING:
            deps, answer = taken
            if self._still(method, args, kwargs, deps):
                self.served += 1
                #: A copy each time: a live read hands back fresh rows, and a
                #: caller that edits one must not edit the next caller's.
                return copy.deepcopy(answer)
            self._ahead.pop(key, None)
        self.live += 1
        return self._call(method, args, kwargs)

    def get(self, *args: Any, **kwargs: Any) -> Any:
        return self._read("get", *args, **kwargs)

    def query(self, *args: Any, **kwargs: Any) -> Any:
        return self._read("query", *args, **kwargs)

    def read(self, fn: Any, *args: Any, tables: tuple[str, ...]) -> Any:
        """`fn(store, *args)`, a read of `tables` the store has no method for."""
        return self._read("read", fn, *args, tables=tuple(tables))

    def append(self, table: str, value: Any, *, writer: str) -> Any:
        """The store's `append`; on the serving thread it is counted first, by
        source, so `_still` can tell the tick's own rows from anyone else's.
        Counted BEFORE the write: one that then fails over-counts, and an
        over-count never matches, so it can only make a read live."""
        if self._serving == threading.get_ident():
            src = value.get("source") if isinstance(value, dict) else None
            with self._lock:
                self._own[table] = self._own.get(table, 0) + 1
                self._own[(table, src)] = self._own.get((table, src), 0) + 1
        return self._store.append(table, value, writer=writer)

    def describe(self) -> dict[str, int]:
        return {"served": self.served, "live": self.live, "prefetched": self.prefetched}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)


def read_via(store: Any, fn: Any, *args: Any, tables: tuple[str, ...]) -> Any:
    """`fn(store, *args)`, through `store`'s read-ahead when it has one."""
    if isinstance(store, ReadAhead):
        return store.read(fn, *args, tables=tables)
    return fn(store, *args)

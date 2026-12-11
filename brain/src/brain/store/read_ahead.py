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

BRIEF 496: A LEDGER READ IS UNSEATED ONLY BY ITS OWN SOURCES. Perception
writes the ledger many times a second, so "any write to its table" unseated
every ledger answer the prefetch took, and the moment's `_recent_act_term`
(the last 40 `social` rows) was read live on the loop, 243-422 ms four times
with him awake. Where the store says which source each append wrote
(`Store.register_append_hook`), a query of `ledger` filtered by `source`
depends on writes to those sources only -- a row of another source cannot be
in its answer, whatever else it filters or orders by. And when the only
writes to them since were the tick's OWN appends, an `order="id desc"` read
with a `limit` and no other filter is answered from the prefetch plus those
rows, read back by id (a primary-key read of a handful of rows): the newest
`limit` of both, which is what a live read returns. Anything else is live.

BRIEF 498: THE LOOP ONLY EVER READS AN ANSWER ALREADY FETCHED. After 496 the
moment's `_recent_act_term` was still read live on the loop, 214-653 ms
fourteen times in an hour, for two reasons: a call the last tick did not make
(a decide that did not reach the rung) was not taken ahead at all, and an
answer someone else's write had unseated was read again on the loop. Now:

* every call a tick made is KEPT (`KEEP_TICKS` ticks after the last one that
  made it, at most `MAX_CALLS`) and taken again at every prefetch, so a call
  made only now and then is still answered from the worker thread;
* an answer a write has made stale since it was fetched is SERVED ANYWAY and
  refreshed behind, at the next prefetch (which runs before every tick):
  never waited for on the loop. It is at most one prefetch old, which is what
  a read on a worker thread just before the tick would have been;
* the one exception is the tick's OWN writes (its `append`s through this
  front, its `set`s and `set_speech_outcome`s): a read of what the tick
  itself wrote is read live (or, for 496's id-descending ledger read, the
  answer plus the tick's own rows), so a tick always reads its own writes.

A call never made before has no answer to serve and is read live once; it is
taken ahead from then on.

BRIEF 503: NO ANSWER IS A ROW OBJECT, AND A FAILURE IS SAID ONCE. Live from
2026-11-15 23:34:54Z the moment's key-migration drain handed this front a list
of `sqlite3.Row` (`store.read_sql`'s rows), the serving `deepcopy` raised
"cannot pickle 'sqlite3.Row' object" about once a second until the next
restart, and no migration applied. Now:

* every answer is made plain at THIS boundary (`_plain`): a row object --
  anything that is not a `dict` but has `keys()` and is indexed by them, as
  `sqlite3.Row` is -- becomes a `dict`, inside a list or tuple too, so no
  caller can hand the copy an object it cannot take;
* a call that cannot be taken ahead or served (its read raises on the worker
  thread, or its answer cannot be copied) is logged ONCE, with its cause, and
  never fails its caller: a read that raised on the worker is read live as
  before; an answer that cannot be copied is read DIRECTLY on the prefetch's
  worker thread from then on and handed over uncopied, once, to the one
  caller it was read for (a second ask in the same tick is read live).

Outside `serving()`, and on any other thread, this is the store: every
attribute passes through untouched.

BRIEF 521: NO READ RUNS ON THE LOOP OUTSIDE `serving()`. A `get`, `query` or
`read` through this front from the loop thread outside the tick (the moment's
`perform` runs after it; live 2026-11-17 an 801 ms hold in `store.query` by
`perform.address_listener` -> `bid.address`, 516's second stack by the same
door) is the store read on the loop that 490 (3) exists to prevent. Under
test (`STRICT`, pytest detected) it raises `ReadOnTheLoop` and is recorded
in `LOOP_READS`, which `tests/conftest.py` fails any test on, so a caller
that swallows the raise is still caught. Live it never raises: it is said
once per call site with its stack, and the read is taken on a worker thread
(the loop still waits for a synchronous caller's answer; the line is what
gets that caller moved).

BRIEF 557: NOTHING IS READ ON THE LOOP INSIDE `serving()` EITHER. Live
2026-11-18 the loop watch held the moment's tick 201 ms in `read_sql` (his
turn, under the gate's `_his_turn_damper`) and 1545 ms in a live `query` (the
gate's `_recent_act_term`). Three ways a tick still read on the loop, each
closed here:

* a raw read (`read_sql`, `reading`, `pragma`, ...) on the serving thread
  went straight to the store, recorded nowhere: the moment's raw readers go
  through `read_via` (a `read`, taken ahead like any other), and a raw read
  that still reaches `__getattr__` inside `serving()` on the loop is a MISS;
* a call no recent tick had made (the first tick after boot; the price's
  reads, made only at an opening, after `KEEP_TICKS` ticks without one) was
  read live: `hold(slot, ...)` names a call the tick will make, taken at
  every prefetch from the first and never dropped (a slot re-held replaces
  its call, for a read whose argument is a cursor);
* the tick's own rows, patched into 496's answer, were read back by id: the
  row an append wrote is kept from the write (`Store.last_append`), so the
  patch reads nothing.

A MISS -- a read on the loop thread inside `serving()` that is not answered
from the prefetch, for any reason -- passes 521's door (`_missed`): under
test it raises `ReadOnTheLoop` and is recorded in `LOOP_READS`, so a new
on-loop read from the tick fails a test; live it is said once per call site
and read where it stands, as before. `read_via(..., sources=)` scopes a raw
ledger read to its sources as 496 scoped a `query`: neither someone else's
row nor the tick's own row of another source makes it the tick's own write.

BRIEF 557c: A READ WHOSE ARGUMENT IS FIRST KNOWN MID-TICK IS HELD AHEAD TOO.
After 557 the guard still named three reads made on the loop, once per site
per boot: calls no earlier tick had made, the first time their argument came
up (a curiosity's row under the key a candidate carries, `mind.people` when a
priced person is named, his turns when a spoken act's window closes). 498's
keep answers a call only from its second making, so every such call met the
loop once. The price and the score decide in the tick that reads, so none of
them can wait for a worker; each is HELD AHEAD instead: a fixed call by
`hold` (at construction), and a call keyed by one member of a keyed table by
`hold_scan` -- a held read of every row of the table under a filter, from
whose answer a member read is served exactly (`_from_scan`):

* `get(table, key)` where the scan is `key LIKE 'P%'` and `key` starts with
  `P` (LIKE is a superset of a case-sensitive prefix, and the key is the
  table's primary key, so the scan holds the one row a `get` returns, or
  shows there is none);
* `query(table, where={"key": k, **rest}, limit=n)`, no `order`, where the
  scan's `where` is exactly `rest`: the scan's row under `k`, if any;
* BRIEF 648: a get under a NARROWED scan -- `key LIKE 'P%'` AND more (the
  live curiosity rows, not the ledger's whole history) -- is served the
  scan's row when the scan holds it; a member it does not hold may still be
  in the table, so that one is not answered from the scan.

A member is not served from a scan the tick's own write reached (`_touched`
on the member's own call), nor is it recorded for 498's keep (the scan
already takes it). A stale scan is served as 498 serves a stale answer.

BRIEF 579: NOTHING HELD IS COPIED ON THE LOOP. Since 573 the loop watch on
gx10-1 named `_serve`'s `copy.deepcopy` 106 times, worst about 300 ms: the
read was off the loop and the copy of its answer, made for every caller so
that no caller's edit reached the next, was on it -- with 557c's scans, every
person and curiosity row. Now the worker thread that reads also makes the
value the loop serves (`_frozen`, in `prefetch`): an IMMUTABLE SNAPSHOT,
`FrozenRow` (a `dict`) and `FrozenRows` (a `list`) all the way down, handed
to every caller by reference. They are subclasses, not `MappingProxyType`
and tuples, on purpose: every reader keeps its `isinstance(x, dict)`, its
`json.dumps`, its `rows == [...]` and its `{**row}`; only a write differs,
so a tick cannot change what the next caller or tick reads: under test it
raises `TypeError`; live it FAILS SOFT (`_written_into`): said once per call
site, made on the object that caller holds (its own from then on), and the
dirtied snapshot is never served again -- the next caller reads live
(BRIEF 805: there is no spare; 579 froze each answer twice for one).
A caller that must edit what it read takes its own plain copy, `thawed()`,
off the loop (or copies the one small row it edits). The 557 guard is
widened to the copy (`_copied_on_the_loop`): a `copy.deepcopy` or
`thawed` of a served SET of rows (`FrozenRows`, more than one row) on the
loop thread raises `ReadOnTheLoop` under test and is said once per site
live, then made. A single row may still be copied on the loop (the tick's own
written row, 557's patch rows, a caller's one edited row): one row is under
the watch's threshold, measured in `tests/rules/test_579_...`.

BRIEF 805: A TICK STEPS FEW ROWS. Live 12-05 every prefetch stepped about
5,190 rows and 4.6 MB (the object entities, every person, the live, settled,
stamped and merged curiosities, the knobs, the openings) and froze every
answer twice, each tick and again at his partial's react; sqlite3 hands the
GIL back on every row it steps, so beside busy threads each row cost
milliseconds. Now the prefetch is a KEEPER (799's form), on a store that
reads a set as one row (`Store.query_one_row`):

* a `get` or `query` of a keyed or append table whose write generations are
  unchanged since its last take is KEPT: no read, no freeze;
* a keyed set whose table was written is narrowed by the hook's MARKS (the
  view hook names the key; it reads nothing): keys outside its `LIKE`
  prefix leave it kept; the rest (at most `DELTA_MAX`) are read under the
  set's own `where` as one row and merged in, in its order and limit, each
  new row frozen once (`_merged`; a set cut at its limit that might now need
  a row it never held is read whole);
* anything else is read whole, a `query` as ONE row (799c's aggregate), and
  frozen ONCE;
* a commit by ANOTHER connection (another process's: the nightly
  faculties) moves `PRAGMA data_version` on the store's writing connection
  (`Store.data_version`, read under its writer lock on the prefetch's worker
  thread; the brain's own commits never move it): every kept call is read
  whole at that prefetch (`foreign`);
* any write no hook nor `data_version` shows still reaches a kept answer
  within `FULL_EVERY_S`: each prefetch reads whole the one kept call
  longest unread past it.

A write through the store is visible to the next tick, and the tick is
served the same values a read would give. The rows stepped and bytes read
per prefetch are `describe()`'s (`/health.social.read_ahead`).

BRIEF 811: A MISS IS SAID BY ITS STACK. 557 said a miss once per boot per
TOP frame, so a second path under the same frame was never said (the taste's
record read under `topics.follow`'s `_raw`). The key is now the whole
stack's frames inside our code (`_missed_stack`), said once per boot and
counted (`missed`, `missed_stacks`; at most `MISSED_STACKS_MAX` stacks, a new
one past it counted in `missed_past_cap` and said once per its top frame).
And a value a tick's worker loaded ahead (the agenda, `keep_ahead`) is what
every reader of it inside the next `serving()` block on the loop is handed
(`kept_ahead`), unless that block wrote it.
"""

from __future__ import annotations

import asyncio
import bisect
import concurrent.futures
import contextlib
import copy
import functools
import json
import logging
import os
import sys
import threading
import time
import traceback
from collections.abc import Iterator
from typing import Any

from .read_clock import READS as _READS

log = logging.getLogger(__name__)

HOOK_NAME = "read-ahead"
#: The most distinct calls one tick's record keeps; a tick that makes more
#: reads the rest live, as before. BRIEF 498: also the most calls kept across
#: ticks; past it the least recently made goes first.
MAX_CALLS = 256
#: BRIEF 498: a call is taken ahead for this many ticks after the last tick
#: that made it (the moment ticks on its queue, a few times a second at most).
KEEP_TICKS = 2000

#: BRIEF 805: a keyed set whose hook-marked keys since its last read number
#: more than this is read whole (one row) instead of by those keys.
DELTA_MAX = 256
#: BRIEF 805: the marks kept per table (a call older than the oldest is read
#: whole); a prefetch runs before every tick, so its marks are seconds old.
MARKS_MAX = 8192
#: BRIEF 805: THE BACKSTOP. A write no hook sees (another process's: the
#: nightly faculties open their own connection) reaches a kept answer within
#: this long: each prefetch re-reads, whole, at most ONE kept call whose last
#: whole read is older -- the oldest -- so no prefetch re-reads every set.
FULL_EVERY_S = 30.0

#: BRIEF 496: the append-only tables whose `query` answers are kept per
#: `source`: written only by `append`, so the append hook sees every write.
SOURCE_SCOPED = frozenset({"ledger"})

_MISSING = object()

#: BRIEF 521: raise on a loop read outside `serving()`. None: under test
#: (pytest detected), as `camera_heal.under_test` reads it; a test of the live
#: behaviour sets it False.
STRICT: bool | None = None
#: BRIEF 521: every such read under test, by its stack (`tests/conftest.py`).
LOOP_READS: list[str] = []
#: BRIEF 521: the call sites already said, live (once per site, ever).
#: BRIEF 811: since 811 a MISS (`_missed`) is said once per STACK; a site is
#: its key only for 521's door (`_door`) and for a miss past `MISSED_STACKS_MAX`.
_SAID_SITES: set[str] = set()
#: BRIEF 811: the miss stacks already said, live (once per stack per boot),
#: at most `MISSED_STACKS_MAX` of them.
_SAID_STACKS: set[str] = set()
#: BRIEF 811: the most distinct miss stacks said by their stack and counted
#: one by one (`ReadAhead.describe()["missed_stacks"]`). A NEW stack past it is
#: counted in `missed_past_cap` only, and said once per its TOP frame (521's
#: site, as before 811), so neither the said set nor the count grows past it.
MISSED_STACKS_MAX = 64
#: BRIEF 811: our packages, for a frame installed under site-packages.
_OURS = frozenset({"brain", "mind", "body", "perception"})
#: BRIEF 522: the store's reads that reach it through `__getattr__`, guarded
#: there as `get`, `query` and `read` are; a property is read on access.
GUARDED_READS = frozenset({"read_sql", "reading", "pragma", "current_session_id",
                           "schema_version"})
_PROPERTY_READS = frozenset({"schema_version"})
_SAID_LOCK = threading.Lock()
_DOOR: concurrent.futures.ThreadPoolExecutor | None = None
_DOOR_LOCK = threading.Lock()


class ReadOnTheLoop(RuntimeError):
    """BRIEF 521: a store read through the read-ahead, on the loop thread,
    outside `serving()`. Raised under test only."""


def _strict() -> bool:
    if STRICT is not None:
        return bool(STRICT)
    return bool(os.environ.get("PYTEST_CURRENT_TEST")) or "pytest" in sys.modules


def _on_loop() -> bool:
    """Is this thread running an event loop (a coroutine's own thread)?"""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


#: BRIEF 573: the public name, for a site that chooses its path by it.
on_the_loop = _on_loop


def _frames() -> list[tuple[str, str]]:
    """The caller's frames, newest first, without this module's, each
    `(path, "file:line name")`; up to the event loop's own, at most 12."""
    here = os.path.abspath(__file__)
    #: BRIEF 579: and without `copy`'s, so a copy's site is its caller.
    skipped = {here, os.path.abspath(copy.__file__)}
    loop_dir = os.path.dirname(os.path.abspath(asyncio.__file__))
    out: list[tuple[str, str]] = []
    for f in reversed(traceback.extract_stack()[:-1]):
        path = os.path.abspath(f.filename)
        if path in skipped:
            continue
        if os.path.dirname(path) == loop_dir or len(out) == 12:
            break
        out.append((path, f"{os.path.basename(path)}:{f.lineno} {f.name}"))
    return out


def _stack() -> str:
    """The caller's stack, newest first, without this module's frames, in the
    loop watch's own `file:line name <- ...` shape."""
    return " <- ".join(name for _path, name in _frames())


@functools.lru_cache(maxsize=1)
def _not_ours_dirs() -> tuple[str, ...]:
    """The standard library's directories (a frame there is not our code)."""
    import sysconfig

    got = {os.path.abspath(sysconfig.get_paths()[k]) for k in ("stdlib", "platstdlib")}
    return tuple(sorted(got))


@functools.lru_cache(maxsize=1024)
def _ours(path: str) -> bool:
    """BRIEF 811: is a frame at `path` OUR code? Not the standard library's,
    and not a third party's: under `site-packages` (or `dist-packages`) only
    one of our packages is (`_OURS`, a deploy installs them there)."""
    parts = path.split(os.sep)
    for marker in ("site-packages", "dist-packages"):
        if marker in parts:
            at = len(parts) - 1 - parts[::-1].index(marker)
            top = parts[at + 1] if at + 1 < len(parts) else ""
            return top.removesuffix(".py") in _OURS
    return not any(path.startswith(d + os.sep) for d in _not_ours_dirs())


def _missed_stack() -> tuple[str, str]:
    """BRIEF 811: a miss's `(key, stack)`: its KEY is the whole stack's frames
    inside our code (`_ours`), newest first, so two paths under one top frame
    are two keys; its stack is every frame, as 557 said it."""
    frames = _frames()
    key = " <- ".join(name for path, name in frames if _ours(path))
    return key, " <- ".join(name for _path, name in frames)


def _door_pool() -> concurrent.futures.ThreadPoolExecutor:
    global _DOOR
    with _DOOR_LOCK:
        if _DOOR is None:
            _DOOR = concurrent.futures.ThreadPoolExecutor(
                max_workers=2, thread_name_prefix="read-ahead-door")
    return _DOOR


def _on_a_thread(fn: Any, *args: Any, what: str = "door", table: Any = None) -> Any:
    """`fn(*args)` on the door's pool, the caller waiting. BRIEF 793 (3): the
    wait is the loop's hold, so it is timed as a read there (`read_clock`)."""
    with _READS.timing(what, table if isinstance(table, str) else None):
        return _door_pool().submit(fn, *args).result()


def off_the_loop(fn: Any, *args: Any) -> Any:
    """BRIEF 525, 526: `fn(*args)` on the caller's own thread, for a caller
    that is NOT the loop. Called ON the loop it refuses (526): a synchronous
    wait on a pool thread holds the loop exactly as long as the read would,
    so it is the same fault as the read and is caught as one -- raised under
    test (`ReadOnTheLoop`, recorded in `LOOP_READS`), said once per call site
    live and then run as before. A coroutine awaits `awaited_off_the_loop`."""
    if _on_loop():
        what = f"off_the_loop {getattr(fn, '__qualname__', fn)}"
        stack = _stack()
        if _strict():
            LOOP_READS.append(f"{what}: {stack}")
            raise ReadOnTheLoop(f"read-ahead: {what} waited on from the loop: {stack}")
        site = stack.split(" <- ", 1)[0]
        if site not in _SAID_SITES:
            _SAID_SITES.add(site)
            log.warning("read-ahead: %s waited on from the loop; stack: %s", what, stack)
        return _on_a_thread(fn, *args, what=what)
    return fn(*args)


async def awaited_off_the_loop(fn: Any, *args: Any) -> Any:
    """BRIEF 526: `fn(*args)` on the door's pool, AWAITED: the loop runs
    other coroutines while the read is in progress."""
    return await asyncio.get_running_loop().run_in_executor(_door_pool(), fn, *args)


#: BRIEF 573: one worker thread per named off-the-loop path (`own_thread`).
_OWN: dict[str, concurrent.futures.ThreadPoolExecutor] = {}


def own_thread(name: str) -> concurrent.futures.ThreadPoolExecutor:
    """BRIEF 573: the ONE worker thread a named path's calls run on, in order.

    For a site that reads or writes on every beat of something (the gaze
    relay's document at 8 Hz, the store socket's calls, the body's pose row):
    on the door's two shared workers a slow store read would queue the gaze
    read behind it, and two workers would reorder one path's writes. One
    thread per name keeps each path's calls in their order and apart from
    every other path's. Made on first use, kept for the process."""
    with _DOOR_LOCK:
        pool = _OWN.get(name)
        if pool is None:
            pool = _OWN[name] = concurrent.futures.ThreadPoolExecutor(
                max_workers=1, thread_name_prefix=f"off-loop-{name}")
    return pool


def submit_off_the_loop(name: str, fn: Any, *args: Any) -> concurrent.futures.Future[Any]:
    """BRIEF 573: `fn(*args)` on `own_thread(name)`, not waited for. `fn` is
    run through `off_the_loop`, so it is 557's guard that runs it: on the
    worker it is a plain call."""
    return own_thread(name).submit(off_the_loop, fn, *args)


async def awaited_on_own_thread(name: str, fn: Any, *args: Any) -> Any:
    """BRIEF 573: `fn(*args)` on `own_thread(name)`, AWAITED: the loop runs
    other coroutines while it is in progress."""
    return await asyncio.wrap_future(submit_off_the_loop(name, fn, *args))


#: BRIEF 798b (3): THE STORE'S WRITER. One worker thread every write moved
#: off the loop goes through, so the writes of one path -- and of every path
#: -- land in the order they were made.
STORE_WRITER = "store-writer"


#: BRIEF 878: the writer's stop (`stop_store_writer`): writes queued before it
#: land; one arriving after it is refused HERE, its key said at WARNING once,
#: and never attempted on a closed database. A new `Store` opens it again.
_WRITER_CLOSED = False
_WRITER_SAID: set[str] = set()
_KEYISH = ("key", "source", "event", "name", "kind")


def write_key(fn: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    """BRIEF 878: a refused write named by its row: `table:key` when the call
    carries a table, else the call's name and a key-ish field of its row."""
    from .holders import call_name

    values = list(args)
    table = next((a for a in values if isinstance(a, str)), None)
    key: Any = None
    if table is not None:
        rest = values[values.index(table) + 1:]
        key = next((a for a in rest if isinstance(a, str)), None)
    if key is None:
        rows = values + [kwargs.get("value"), kwargs.get("row")]
        row = next((a for a in rows if isinstance(a, dict)), None) or {}
        key = next((row[k] for k in _KEYISH if row.get(k) not in (None, "")), None)
    head = str(table) if table is not None else call_name(fn)
    return f"{head}:{key}" if key is not None else head


def store_writer_opened() -> None:
    """BRIEF 878: the writer takes writes again (a `Store` was opened)."""
    global _WRITER_CLOSED
    _WRITER_CLOSED = False
    _WRITER_SAID.clear()


def store_writer_closed() -> bool:
    return _WRITER_CLOSED


async def stop_store_writer() -> None:
    """BRIEF 878, `stop.store_writer`: refuse every write from now on, THEN
    drain: what was queued before the stop is made (never dropped); a write
    made while the drain is awaited -- 12-07 17:54:53Z's lost row, queued
    behind the old drain and run after `close` -- is refused and named.
    No timer of its own: `Brain.shutdown`'s budget bounds it."""
    global _WRITER_CLOSED
    _WRITER_CLOSED = True
    await drain_store_writer()


def _refused(fn: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str | None:
    """The refused write's key, said once; None while the writer is open."""
    if not _WRITER_CLOSED:
        return None
    key = write_key(fn, args, kwargs)
    if key not in _WRITER_SAID:
        _WRITER_SAID.add(key)
        log.warning("store writer: stopped; refused the write of %s (it was never "
                    "attempted on the store)", key)
    return key


def _write_failed(done: concurrent.futures.Future[Any]) -> None:
    exc = None if done.cancelled() else done.exception()
    if exc is not None:
        log.warning("store writer: a write failed", exc_info=exc)


def write_off_the_loop(fn: Any, *args: Any,
                       **kwargs: Any) -> concurrent.futures.Future[Any] | None:
    """BRIEF 798b (3): a write nobody waits for, on the store's writer in
    its order; its future, for an owner that drains its own (`RunEngine.
    drain`). Off the loop (a worker, a script, a test's sync call) it is
    made here, now, and None is returned. A failure is said, never raised
    into the caller."""
    if _refused(fn, args, kwargs) is not None:
        return None
    call = functools.partial(fn, *args, **kwargs)
    if not _on_loop():
        try:
            call()
        except Exception:  # noqa: BLE001 - a write never costs the caller
            log.warning("store writer: a write failed", exc_info=True)
        return None
    done = submit_off_the_loop(STORE_WRITER, call)
    done.add_done_callback(_write_failed)
    return done


async def written_off_the_loop(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """BRIEF 798b (3): a write whose caller needs it made (its result, or
    the row before the next read), AWAITED on the store's writer in its
    order: the loop runs other coroutines meanwhile. Raises what it raises."""
    key = _refused(fn, args, kwargs)
    if key is not None:
        from .holders import HolderStopped

        raise HolderStopped(f"store writer: stopped; {key} refused")
    call = functools.partial(fn, *args, **kwargs)
    if not _on_loop():
        return call()
    return await awaited_on_own_thread(STORE_WRITER, call)


async def drain_store_writer() -> None:
    """BRIEF 798b (3): wait until every write queued on the store's writer
    so far is made (before the store is closed, or a reader that must see
    them). One no-op through the same FIFO thread."""
    await awaited_on_own_thread(STORE_WRITER, lambda: None)


def drain_store_writer_now(timeout_s: float = 10.0) -> None:
    """`drain_store_writer` for a synchronous caller OFF the loop (a close)."""
    with contextlib.suppress(Exception):
        own_thread(STORE_WRITER).submit(lambda: None).result(timeout=timeout_s)


def _bind(args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
    """`Store.query`'s arguments by name: table, where, order, limit."""
    bound = dict(zip(("table", "where", "order", "limit"), args, strict=False))
    bound.update(kwargs)
    return bound


def _is_row(value: Any) -> bool:
    """A row object that is not a dict: `sqlite3.Row`, or anything shaped so."""
    return (not isinstance(value, (dict, str, bytes)) and callable(getattr(value, "keys", None))
            and hasattr(value, "__getitem__"))


def _plain(answer: Any) -> Any:
    """BRIEF 503: an answer with every row object made a `dict` (one level of
    list or tuple deep, which is every shape a read here returns)."""
    if _is_row(answer):
        return {k: answer[k] for k in answer.keys()}
    if isinstance(answer, (list, tuple)) and any(_is_row(r) for r in answer):
        plain = [{k: r[k] for k in r.keys()} if _is_row(r) else r for r in answer]
        return plain if isinstance(answer, list) else tuple(plain)
    return answer


class _Snapshot:
    """BRIEF 579 (follow-up): one served answer's mark. Every container
    frozen from that answer carries it; a live write into any of them sets
    `dirty`, and the read-ahead stops serving that answer (`_current`)."""

    __slots__ = ("dirty",)

    def __init__(self) -> None:
        self.dirty = False


#: BRIEF 579 (follow-up): the call sites whose live write into a snapshot
#: has been said (once per site, ever).
_SAID_WRITES: set[str] = set()


def _written_into(frozen: Any, how: str) -> None:
    """BRIEF 579 (follow-up): a write into a served snapshot. Under test it
    raises `TypeError` (a caller that edits what it is served is found and
    given its own copy). LIVE IT FAILS SOFT: the first write per call site
    is said once, with its stack; the snapshot is marked dirty, so the
    read-ahead never serves it again (BRIEF 805: the next caller reads
    live; the next prefetch reads it whole), and the write proceeds on
    the object this caller holds, which from then on is that caller's own.
    Nothing in a live tick breaks for it."""
    if _strict():
        raise TypeError(f"read-ahead: {how} into a served snapshot, which is shared and "
                        "cannot be changed; take thawed() for a copy of your own "
                        "(BRIEF 579)")
    snap = getattr(frozen, "_snap", None)
    if snap is not None:
        snap.dirty = True
    caller = sys._getframe(2)
    site = f"{os.path.basename(caller.f_code.co_filename)}:{caller.f_lineno}"
    if site in _SAID_WRITES:
        return
    _SAID_WRITES.add(site)
    log.warning("read-ahead: %s into a served snapshot at %s; made on this caller's "
                "copy, the snapshot is not served again; stack: %s", how, site, _stack())


def _soft_write(base: type, name: str) -> Any:
    """A `base.name` that passes `_written_into` first."""
    write = getattr(base, name)

    def written(self: Any, *args: Any, **kwargs: Any) -> Any:
        _written_into(self, f"{type(self).__name__}.{name}")
        return write(self, *args, **kwargs)

    written.__name__ = name
    return written


class FrozenRow(dict):
    """BRIEF 579: a row of a served snapshot: a `dict` to every reader, made
    on the worker thread (`_frozen`), shared by reference. A write is
    `_written_into`'s: raised under test, soft live. `dict(row)` / `{**row}`
    is a plain top-level copy (its nested values are still frozen);
    `thawed(row)` is a plain deep one."""

    __slots__ = ("_snap",)

    def __copy__(self) -> dict[str, Any]:
        return dict(self)

    def __deepcopy__(self, memo: dict[int, Any]) -> dict[str, Any]:
        #: One row: under the watch's threshold anywhere (BRIEF 579's arm 3).
        return _thaw(self)

    def __reduce__(self) -> Any:
        return (dict, (_thaw(self),))


class FrozenRows(list):
    """BRIEF 579: a served set of rows: a `list` to every reader; a write is
    `_written_into`'s. A copy of it on the loop thread is 557's guard's
    (`_copied_on_the_loop`)."""

    __slots__ = ("_snap",)

    def __copy__(self) -> list[Any]:
        #: A list of the same frozen rows: references, no row copied.
        return list(self)

    def __deepcopy__(self, memo: dict[int, Any]) -> list[Any]:
        _copied_on_the_loop(self, "copy.deepcopy")
        return _thaw(self)

    def __reduce__(self) -> Any:
        return (list, (_thaw(self),))


for _name in ("__setitem__", "__delitem__", "__ior__", "clear", "pop", "popitem",
              "setdefault", "update"):
    setattr(FrozenRow, _name, _soft_write(dict, _name))
for _name in ("__setitem__", "__delitem__", "__iadd__", "__imul__", "append", "extend",
              "insert", "pop", "remove", "clear", "sort", "reverse"):
    setattr(FrozenRows, _name, _soft_write(list, _name))
del _name


def _frozen(value: Any, snap: _Snapshot | None = None) -> Any:
    """BRIEF 579: `value` as an immutable snapshot, on the thread that read
    it: every `dict` a `FrozenRow`, every `list` a `FrozenRows` (each marked
    with `snap`), every tuple's members frozen, a set a `frozenset`; anything
    else (str, numbers, None, bytes) is already immutable and is kept.
    Already frozen: itself."""
    if isinstance(value, (FrozenRow, FrozenRows)):
        return value
    if isinstance(value, dict):
        row = FrozenRow({k: _frozen(v, snap) for k, v in value.items()})
        row._snap = snap
        return row
    if isinstance(value, list):
        rows = FrozenRows(_frozen(v, snap) for v in value)
        rows._snap = snap
        return rows
    if isinstance(value, tuple):
        return tuple(_frozen(v, snap) for v in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(value)
    if value is None or isinstance(value, (str, bytes, int, float, complex)):
        return value
    #: Not a type a store read returns (a `read_via` reader's own object):
    #: the snapshot's own copy, made here on the worker. One that cannot be
    #: copied raises, and is BRIEF 503's (`prefetch`: read directly).
    return copy.deepcopy(value)


def _fresh_rows(rows: list[Any]) -> FrozenRows:
    """A new served list of already-frozen rows (one caller's, by its own
    call): its own list, the rows by reference."""
    out = FrozenRows(rows)
    out._snap = None
    return out


def _thaw(value: Any) -> Any:
    """A plain, mutable deep copy of a frozen snapshot (or of plain data)."""
    if isinstance(value, dict):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_thaw(v) for v in value]
    if isinstance(value, tuple):
        return tuple(_thaw(v) for v in value)
    if isinstance(value, frozenset):
        return set(value)
    return value


def thawed(value: Any) -> Any:
    """BRIEF 579: a caller's own plain, mutable deep copy of what it was
    served, for a caller that edits it. Made OFF the loop: on the loop a set
    of rows passes 557's guard (`_copied_on_the_loop`); one row is copied."""
    if isinstance(value, FrozenRows):
        _copied_on_the_loop(value, "thawed")
    return _thaw(value)


def _copied_on_the_loop(rows: list[Any], how: str) -> None:
    """BRIEF 579: 557's guard, widened to the copy. A copy of a served set of
    rows (more than one) on the loop thread is the hold `_serve` was: under
    test it is recorded in `LOOP_READS` and raises `ReadOnTheLoop`; live it
    is said once per call site with its stack, and made."""
    if len(rows) <= 1 or not _on_loop():
        return
    stack = _stack()
    what = f"{how}: a copy of a held set of {len(rows)} rows on the loop"
    if _strict():
        LOOP_READS.append(f"{what}: {stack}")
        raise ReadOnTheLoop(f"read-ahead: {what}: {stack}")
    site = stack.split(" <- ", 1)[0]
    if site not in _SAID_SITES:
        _SAID_SITES.add(site)
        log.warning("read-ahead: %s, made there; stack: %s", what, stack)


def _order_terms(order: Any) -> list[tuple[str, bool]] | None:
    """BRIEF 805: a `query` order as `(column, descending)` terms; no order
    is `id` ascending (the rowid order a plain scan returns). None for one
    this cannot sort as SQLite does."""
    if not order:
        return [("id", False)]
    if not isinstance(order, str):
        return None
    terms: list[tuple[str, bool]] = []
    for raw in order.split(","):
        parts = raw.split()
        if not parts or len(parts) > 2 or (len(parts) == 2
                                           and parts[1].lower() not in ("asc", "desc")):
            return None
        terms.append((parts[0], len(parts) == 2 and parts[1].lower() == "desc"))
    return terms


def _sql_rank(value: Any) -> tuple[int, Any]:
    """BRIEF 805: SQLite's order of values: NULL, numbers, text (BINARY:
    UTF-8 bytes, which is code point order), blobs."""
    if value is None:
        return (0, 0)
    if isinstance(value, (int, float)):
        return (1, value)
    if isinstance(value, str):
        return (2, value)
    if isinstance(value, (bytes, bytearray)):
        return (3, bytes(value))
    raise TypeError(f"not a column value: {type(value).__name__}")


def _after(a: Any, b: Any, terms: list[tuple[str, bool]]) -> bool:
    """BRIEF 805: does row `a` come strictly after row `b` in `terms`' order?"""
    for column, desc in terms:
        ka, kb = _sql_rank(a.get(column)), _sql_rank(b.get(column))
        if ka != kb:
            return ka < kb if desc else ka > kb
    return False


def _merged(old: list[Any], fresh: list[dict[str, Any]], changed: set[str],
            terms: list[tuple[str, bool]], limit: int | None) -> Any:
    """BRIEF 805: a held set brought up to now: its rows under no changed key,
    plus the changed keys' rows that still match (`fresh`, read under the
    set's own `where`), in its order, to its limit. `old` itself when nothing
    in it moved; `_MISSING` when a held set cut at its limit may now need a
    row it never held (fewer than the limit left, or the last kept row after
    the old last): that set is read whole."""
    kept = [r for r in old if not (isinstance(r, dict) and r.get("key") in changed)]
    if len(kept) == len(old) and not fresh:
        return old
    rows = list(kept) + list(fresh)
    for column, desc in reversed(terms):
        rows.sort(key=lambda r, c=column: _sql_rank(r.get(c)), reverse=desc)
    if limit is not None:
        if len(old) >= limit and old:
            if len(rows) < limit or _after(rows[limit - 1], old[-1], terms):
                return _MISSING
        rows = rows[:limit]
    return rows


def _row_count(answer: Any) -> int:
    """BRIEF 805: the rows a plain read stepped: a list's length, one row, or
    none."""
    if answer is None:
        return 0
    if isinstance(answer, (list, tuple)):
        return len(answer)
    return 1


def _size(value: Any) -> int:
    """BRIEF 805: about the bytes a plain read's answer carries (text and
    blobs by length, a number 8)."""
    if isinstance(value, (str, bytes, bytearray)):
        return len(value)
    if isinstance(value, dict):
        return sum(len(str(k)) + _size(v) for k, v in value.items())
    if isinstance(value, (list, tuple, set, frozenset)):
        return sum(_size(v) for v in value)
    if _is_row(value):
        return sum(len(str(k)) + _size(value[k]) for k in value.keys())
    return 8


def _call_key(method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
    return json.dumps([method, list(args), kwargs], sort_keys=True, default=repr)


class ReadAhead:
    """The store, with one tick's reads taken ahead of it. See the module."""

    #: BRIEF 557: `mind.common.read_via`'s duck test (mind imports no brain).
    TAKES_READS_AHEAD = True

    def __init__(self, store: Any, *, name: str = HOOK_NAME) -> None:
        self._store = store
        self._lock = threading.Lock()
        #: BRIEF 798 (3): one prefetch at a time (the tick's and the react
        #: pass's run on two worker threads); the second takes the reads again.
        self._prefetching = threading.Lock()
        #: Write generations: `table` counts every write to the table,
        #: `(table, key)` the writes to one key (`key` None for an unkeyed one).
        self._gen: dict[Any, int] = {}
        #: The calls the recent served ticks made: key -> (method, args, kwargs).
        #: BRIEF 498: kept across ticks (`KEEP_TICKS`, `MAX_CALLS`).
        self._calls: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]] = {}
        #: BRIEF 498: key -> the tick that last made the call.
        self._made: dict[str, int] = {}
        self._ticks = 0
        self._recording: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]] = {}
        #: key -> (generations it depends on, as taken BEFORE the read; the answer).
        self._ahead: dict[str, tuple[tuple[int, ...], Any]] = {}
        self._serving: int | None = None
        #: The serving tick's own appends: `table` and `(table, source)` counts.
        self._own: dict[Any, int] = {}
        #: BRIEF 496: the ids of those appends, by `(table, source)`.
        self._own_ids: dict[Any, list[int]] = {}
        #: BRIEF 557: and the rows themselves, as the store wrote them
        #: (`Store.last_append`), so the patch reads nothing.
        self._own_rows: dict[Any, list[dict[str, Any]]] = {}
        #: BRIEF 557: the rows the tick's own `set`s left (`Store.last_set`),
        #: by `(table, key)`; None where the store could not say.
        self._own_sets: dict[tuple[str, str], dict[str, Any] | None] = {}
        #: BRIEF 557: slot -> the key of the call held in it (`hold`).
        self._held: dict[str, str] = {}
        #: BRIEF 557c: the held scans (`hold_scan`): call key -> (table, where).
        self._scans: dict[str, tuple[str, dict[str, Any]]] = {}
        #: BRIEF 557c: member reads answered from a held scan.
        self.scanned = 0
        self.served = 0
        self.live = 0
        self.prefetched = 0
        #: BRIEF 496: answers served from the prefetch plus the tick's own rows.
        self.patched = 0
        #: BRIEF 498: stale answers served, refreshed at the next prefetch.
        self.stale = 0
        #: BRIEF 503: the calls whose answer could not be copied, read directly
        #: on the worker thread instead; key -> that answer, for one caller.
        self._direct: set[str] = set()
        self._handed: dict[str, Any] = {}
        #: BRIEF 579 (follow-up): each taken answer's mark. BRIEF 805: no
        #: spare -- an answer is frozen ONCE (a dirtied one is read again).
        self._snaps: dict[str, _Snapshot] = {}
        #: BRIEF 579 (follow-up): answers a live write dirtied, not served again.
        self.dirtied = 0
        #: BRIEF 503: the readers whose failure has been logged (once each).
        self._said: set[str] = set()
        #: BRIEF 503: failures seen, logged or not.
        self.failed = 0
        #: BRIEF 805: THE KEEPER. A store that reads a set as one row
        #: (`Store.query_one_row`) and says each table's kind keeps a `get` or
        #: `query` answer across prefetches while no hook marks it changed.
        self._keeper = (callable(getattr(store, "query_one_row", None))
                        and callable(getattr(store, "kind", None)))
        self._kinds: dict[str, str | None] = {}
        #: BRIEF 805: every keyed write's mark, `(seq, key)` per table, in order
        #: (`_written`); `_floor` is the newest mark dropped (`MARKS_MAX`).
        self._seq = 0
        self._marks: dict[str, list[tuple[int, str | None]]] = {}
        self._floor: dict[str, int] = {}
        #: BRIEF 805: key -> (the deps and the mark seq its answer was taken
        #: at, the monotonic time of its last whole read).
        self._basis: dict[str, tuple[tuple[Any, ...], int, float]] = {}
        #: BRIEF 805: the rows stepped and the bytes read, per prefetch (the
        #: last one's, and the totals over `prefetches`), and how each kept
        #: call was answered: `reused` (no read), `delta` (its marked keys,
        #: one row), `whole` (read whole), `backstop` (`FULL_EVERY_S`).
        self.prefetches = 0
        self.rows_last = 0
        self.bytes_last = 0
        self.rows_total = 0
        self.bytes_total = 0
        self.reused = 0
        self.delta = 0
        self.whole = 0
        self.backstop = 0
        #: BRIEF 805 (b): the writing connection's `data_version` at the last
        #: prefetch (`Store.data_version`), and the prefetches it had moved at
        #: (another connection committed: every kept call read whole).
        self._data_version: int | None = None
        self.foreign = 0
        #: BRIEF 811: the misses (`_missed`) since boot, and by their stack's
        #: key (at most `MISSED_STACKS_MAX` keys; a new one past it counts in
        #: `missed_past_cap` only).
        self.missed = 0
        self._missed_stacks: dict[str, int] = {}
        self.missed_past_cap = 0
        #: BRIEF 814: calls `taken_ahead` could not answer on the loop inside
        #: `serving()`: answered as absent there, taken at the next prefetch.
        self.deferred = 0
        #: BRIEF 811: values loaded ahead of a tick on its worker thread
        #: (`keep_ahead`), by name -> (the served blocks ended when kept,
        #: the value); each serves the next `serving()` block only.
        self._loaded: dict[str, tuple[int, Any]] = {}
        store.register_view_hook(name, self._written)
        register = getattr(store, "register_append_hook", None)
        #: A store that cannot say which source an append wrote (a double)
        #: keeps every query on its table's generation, as before 496.
        self._scoped = callable(register)
        if self._scoped:
            register(name, self._appended)

    # -- the write generations ------------------------------------------------
    def _written(self, table: str, key: str | None) -> None:
        #: BRIEF 805: an append table's writes are not marked (its sets are
        #: read whole when written); the kind is the store's own map, no read.
        marked = self._keeper and self._kind(table) != "append"
        with self._lock:
            self._gen[table] = self._gen.get(table, 0) + 1
            self._gen[(table, key)] = self._gen.get((table, key), 0) + 1
            if not marked:
                return
            #: BRIEF 805: and the key's mark, for the keeper (a hook reads
            #: nothing: invariant 22).
            self._seq += 1
            marks = self._marks.setdefault(table, [])
            marks.append((self._seq, key))
            if len(marks) > MARKS_MAX:
                cut = len(marks) // 2
                self._floor[table] = marks[cut - 1][0]
                del marks[:cut]

    def _changed(self, table: str, since: int) -> set[str] | None:
        """BRIEF 805: the keys of `table` marked written after mark `since`,
        or None when that cannot be said (a write with no key, or marks
        dropped past it): the set is then read whole."""
        with self._lock:
            if since < self._floor.get(table, 0):
                return None
            marks = self._marks.get(table) or []
            start = bisect.bisect_right(marks, since, key=lambda m: m[0])
            keys = [k for _seq, k in marks[start:]]
        if any(k is None for k in keys):
            return None
        return set(keys)  # type: ignore[arg-type]

    def _kind(self, table: Any) -> str | None:
        """BRIEF 805: the store's kind of `table` (`keyed`, `append`), cached;
        None for a view or anything the store cannot name (never kept: no
        hook marks a view's rows)."""
        if not isinstance(table, str):
            return None
        if table not in self._kinds:
            try:
                self._kinds[table] = str(self._store.kind(table))
            except Exception:  # noqa: BLE001 - an unknown table is never kept
                self._kinds[table] = None
        return self._kinds[table]

    def _appended(self, table: str, source: Any) -> None:
        with self._lock:
            key = (table, "source", source)
            self._gen[key] = self._gen.get(key, 0) + 1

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
        if method != "query" or now is None or now[:1] == ("source",):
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
            sources = kwargs.get("sources")
            with self._lock:
                if sources and self._scoped:
                    #: BRIEF 557: a raw ledger read scoped to its sources.
                    return ("source", *(self._gen.get((t, "source", s), 0)
                                        for t in kwargs["tables"] for s in sources))
                return tuple(self._gen.get(t, 0) for t in kwargs["tables"])
        table = args[0] if args else kwargs.get("table")
        if not isinstance(table, str):
            return None
        if method == "query" and self._scoped and table in SOURCE_SCOPED:
            sources = self._sources(args, kwargs)
            if sources is not None:
                with self._lock:
                    return ("source", *(self._gen.get((table, "source", s), 0)
                                        for s in sources))
        with self._lock:
            if method == "get":
                key = args[1] if len(args) > 1 else kwargs.get("key")
                return (self._gen.get((table, key), 0), self._gen.get((table, None), 0))
            return (self._gen.get(table, 0),)

    def _touched(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> bool:
        """BRIEF 498: did the serving tick's OWN writes reach what this reads?
        Then it is read live (read your own writes); anything else stale is
        served and refreshed behind."""
        call = _bind(args, kwargs) if method == "query" else {}
        with self._lock:
            own = dict(self._own)
        if method == "read":
            sources = kwargs.get("sources")
            if sources:
                #: BRIEF 557: only the tick's own rows of those sources.
                return any(own.get((t, s), 0) for t in kwargs["tables"] for s in sources)
            return any(own.get(t, 0) or own.get(("set", t), 0) for t in kwargs["tables"])
        table = args[0] if args else kwargs.get("table")
        if method == "get":
            key = args[1] if len(args) > 1 else kwargs.get("key")
            return bool(own.get(("set", table, key), 0) or own.get(table, 0))
        if own.get(("set", table), 0):
            #: BRIEF 648: a narrowed read under a prefix holds only rows under it.
            prefix = (self._key_prefix(call.get("where"))
                      or self._narrowed_prefix(call.get("where")))
            if prefix is None:
                return True
            #: BRIEF 557: a `key LIKE 'prefix%'` read is the tick's own only
            #: when the tick set a key under that prefix.
            if any(k[0] == "set" and len(k) == 3 and k[1] == table
                   and str(k[2]).startswith(prefix) for k in own):
                return True
        if not own.get(table, 0):
            return False
        sources = self._sources(args, kwargs) if call else None
        if sources is None:
            return True
        return any(own.get((table, s), 0) for s in sources)

    @staticmethod
    def _key_prefix(where: Any) -> str | None:
        """BRIEF 557: `P` of a `where` that is exactly `{"key": {"like": "P%"}}`
        with no other wildcard, else None."""
        if not isinstance(where, dict) or set(where) != {"key"}:
            return None
        cond = where["key"]
        if not isinstance(cond, dict) or set(cond) != {"like"}:
            return None
        pattern = cond["like"]
        if (not isinstance(pattern, str) or not pattern.endswith("%")
                or any(c in pattern[:-1] for c in "%_")):
            return None
        return pattern[:-1]

    @classmethod
    def _narrowed_prefix(cls, where: Any) -> str | None:
        """BRIEF 648: `P` of a `where` that is `{"key": {"like": "P%"}}` AND
        at least one more filter (a scan of some of the rows under `P`)."""
        if not isinstance(where, dict) or "key" not in where or len(where) < 2:
            return None
        return cls._key_prefix({"key": where["key"]})

    def _own_set_row(self, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        """BRIEF 557: a `get` of a key the tick itself set: the row its own
        write left (`Store.last_set`, returned by the upsert itself), or
        `_MISSING` (the store could not say, a `set_if` did not land, or the
        tick also appended to the table)."""
        table = args[0] if args else kwargs.get("table")
        key = args[1] if len(args) > 1 else kwargs.get("key")
        with self._lock:
            written = self._own_sets.get((table, key))
            appended = self._own.get(table, 0)
        if not isinstance(written, dict) or appended:
            return _MISSING
        #: BRIEF 579: one row, the tick's own, frozen here on the loop (a
        #: single row is under the watch's threshold).
        return _frozen(written)

    def _patched(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any],
                 deps: tuple[Any, ...], answer: Any) -> Any:
        """BRIEF 496: an answer taken at `deps`, brought up to now with the
        tick's own rows, or `_MISSING` when that cannot be done exactly."""
        if method != "query" or deps[:1] != ("source",):
            return _MISSING
        call = _bind(args, kwargs)
        where, limit = call.get("where"), call.get("limit")
        order = str(call.get("order") or "").lower().split()
        if (not isinstance(where, dict) or set(where) != {"source"}
                or not isinstance(limit, int) or order != ["id", "desc"]):
            return _MISSING
        sources = self._sources(args, kwargs) or ()
        now = self._depends(method, args, kwargs)
        table = call["table"]
        with self._lock:
            counts = [self._own.get((table, s), 0) for s in sources]
            ids = [i for s in sources for i in self._own_ids.get((table, s), ())]
            kept = [dict(r) for s in sources for r in self._own_rows.get((table, s), ())]
        if now is None or len(now) != len(deps):
            return _MISSING
        #: Every one of the tick's own rows has its id (a failed append
        #: over-counts, and an over-count never matches). BRIEF 498: a row of
        #: someone else's since the prefetch no longer sends the read live:
        #: the answer is the prefetch's, stale by that row and refreshed at
        #: the next prefetch, with the tick's own rows on top.
        if not sum(counts) or len(ids) != sum(counts):
            return _MISSING
        #: BRIEF 579: the snapshot's rows by reference; the tick's own few
        #: rows frozen here (each one row).
        merged = {int(r["id"]): r for r in answer}
        if len(kept) == len(ids):
            #: BRIEF 557: the rows as written, kept from the append: no read.
            mine = [_frozen(r) for r in kept]
        else:
            #: A store that cannot say what it wrote (a double): read back,
            #: through the door on the loop.
            if _on_loop():
                self._missed("query", (table,))
            mine = [_frozen(r) for r in self._store.query(table, where={"id": ids})]
        for row in mine:
            merged[int(row["id"])] = row
        return _fresh_rows([merged[i] for i in sorted(merged, reverse=True)][:limit])

    # -- the two halves -------------------------------------------------------
    def prefetch(self) -> int:
        """Take the recent ticks' reads again (BRIEF 498: every call kept, not
        only the last tick's). On a worker thread. Never raises: a read that
        fails here is read live in the tick, and fails there."""
        with self._prefetching:
            return self._prefetch()

    def _prefetch(self) -> int:
        """BRIEF 805: each call's answer KEPT while nothing it reads was
        written (no read, no freeze), a keyed set's marked keys read and
        merged into it (one row), anything else read whole -- a `query` as
        one row (`Store.query_one_row`) -- and frozen ONCE."""
        ahead: dict[str, tuple[tuple[int, ...], Any]] = {}
        handed: dict[str, Any] = {}
        snaps: dict[str, _Snapshot] = {}
        rows = nbytes = 0
        now = time.monotonic()
        due = self._due(now) if self._keeper else None
        #: BRIEF 805 (b): read BEFORE the reads, so a commit after it moves it
        #: for the next prefetch.
        foreign = self._foreign_commit()
        for key, (method, args, kwargs) in list(self._calls.items()):
            #: The mark seq BEFORE the deps (a write between them is looked
            #: at again), both before the read.
            seq = self._seq
            deps = self._depends(method, args, kwargs)
            if deps is None:
                continue
            kept = (self._kept(key, method, args, kwargs, deps, due == key or foreign)
                    if self._keeper else _MISSING)
            if kept is not _MISSING:
                answer, snaps[key], stepped, read = kept
                rows += stepped
                nbytes += read
                ahead[key] = (deps, answer)
                self._basis[key] = (deps, seq, self._basis[key][2])
                continue
            if due == key:
                self.backstop += 1
            try:
                answer, stepped, read = self._whole(method, args, kwargs)
            except Exception as exc:  # noqa: BLE001 - the tick's own read will say
                #: BRIEF 503: said once; the tick reads it live, as before.
                self._failed(method, args, "could not be taken ahead", exc)
                continue
            rows += stepped
            nbytes += read
            if key not in self._direct:
                try:
                    #: BRIEF 579: the value the loop serves, made HERE, on
                    #: the worker that read it: an immutable snapshot every
                    #: caller is handed by reference (`_serve`). BRIEF 805:
                    #: made once -- no spare -- and kept while unchanged.
                    snaps[key] = _Snapshot()
                    answer = _frozen(answer, snaps[key])
                except Exception as exc:  # noqa: BLE001 - BRIEF 503: said once
                    self._failed(method, args, "could not be served", exc)
                    self._direct.add(key)
                    snaps.pop(key, None)
            if key in self._direct:
                #: BRIEF 503: a direct read on this worker thread, for one caller.
                handed[key] = (deps, answer)
                self._basis.pop(key, None)
            else:
                ahead[key] = (deps, answer)
                self._basis[key] = (deps, seq, now)
        for gone in [k for k in self._basis if k not in ahead]:
            self._basis.pop(gone, None)
        self._ahead = ahead
        self._snaps = snaps
        self._handed = handed
        self.prefetched += len(ahead)
        self.prefetches += 1
        self.rows_last, self.bytes_last = rows, nbytes
        self.rows_total += rows
        self.bytes_total += nbytes
        return len(ahead)

    def _foreign_commit(self) -> bool:
        """BRIEF 805 (b): has ANOTHER connection committed to the file since
        the last prefetch? Read as `PRAGMA data_version` on the store's
        writing connection, under the store's writer lock (`Store.
        data_version`), here on the prefetch's worker thread -- never on the
        loop. The brain's own writes do not move it (they are that
        connection's commits, seen by the hooks); another process's do, and
        no hook names their rows or tables, so every kept call is read whole
        at this prefetch. False on a store that cannot say, and at the
        first prefetch (everything is read whole then)."""
        read = getattr(self._store, "data_version", None)
        if not self._keeper or not callable(read):
            return False
        try:
            now = int(read())
        except Exception:  # noqa: BLE001 - the backstop still covers it
            log.warning("read-ahead: data_version could not be read", exc_info=True)
            return False
        last, self._data_version = self._data_version, now
        if last is None or now == last:
            return False
        self.foreign += 1
        return True

    def _due(self, now: float) -> str | None:
        """BRIEF 805: the ONE kept call whose last whole read is the oldest
        and older than `FULL_EVERY_S`, read whole at this prefetch (a write
        no hook saw reaches it), or None."""
        oldest = None
        for key, (_deps, _seq, full_at) in self._basis.items():
            if now - full_at >= FULL_EVERY_S and (oldest is None or full_at < oldest[1]):
                oldest = (key, full_at)
        return None if oldest is None else oldest[0]

    def _kept(self, key: str, method: str, args: tuple[Any, ...], kwargs: dict[str, Any],
              deps: tuple[Any, ...], due: bool) -> Any:
        """BRIEF 805: `(answer, snapshot, rows, bytes)` from the last take, or
        `_MISSING` (read it whole). Kept as it is when nothing it depends on
        was written since (no row read); a keyed set whose writes since were
        to keys outside its prefix kept too; else its marked keys are read
        (one row, under the set's own `where`) and merged in, in its order
        and limit, each new row frozen once."""
        if due or method not in ("get", "query") or key in self._direct:
            return _MISSING
        table = args[0] if args else kwargs.get("table")
        kind = self._kind(table)
        basis, taken, snap = self._basis.get(key), self._ahead.get(key), self._snaps.get(key)
        if (kind not in ("keyed", "append") or basis is None or taken is None
                or snap is None or snap.dirty):
            return _MISSING
        if basis[0] == deps:
            self.reused += 1
            return taken[1], snap, 0, 0
        if method != "query" or kind != "keyed" or not isinstance(taken[1], list):
            return _MISSING
        changed = self._changed(table, basis[1])
        if changed is None:
            return _MISSING
        call = _bind(args, kwargs)
        where = call.get("where") or {}
        prefix = self._key_prefix(where) or self._narrowed_prefix(where)
        if prefix is not None:
            #: LIKE folds ASCII case; lower() folds at least that much.
            low = prefix.lower()
            changed = {k for k in changed if str(k).lower().startswith(low)}
        if not changed:
            self.reused += 1
            return taken[1], snap, 0, 0
        terms = _order_terms(call.get("order"))
        limit = call.get("limit")
        if (len(changed) > DELTA_MAX or terms is None or not isinstance(where, dict)
                or (limit is not None and (not isinstance(limit, int)
                                           or isinstance(limit, bool) or limit <= 0))):
            return _MISSING
        try:
            fresh, read = self._store.query_one_row(table, where, keys=sorted(changed))
            merged = _merged(taken[1], fresh, changed, terms, limit)
        except Exception:  # noqa: BLE001 - read whole instead, which will say
            return _MISSING
        if merged is _MISSING:
            return _MISSING
        self.delta += 1
        if merged is taken[1]:
            return taken[1], snap, 1, read
        rows = FrozenRows(r if isinstance(r, FrozenRow) else _frozen(r, snap) for r in merged)
        rows._snap = snap
        return rows, snap, 1, read

    def _whole(self, method: str, args: tuple[Any, ...],
               kwargs: dict[str, Any]) -> tuple[Any, int, int]:
        """BRIEF 805: a call read whole: `(answer, rows stepped, bytes)`. A
        `query` of a table the store reads as one row is one row."""
        if method == "query" and self._keeper and self._kind(
                args[0] if args else kwargs.get("table")) in ("keyed", "append"):
            call = _bind(args, kwargs)
            try:
                found, read = self._store.query_one_row(
                    call["table"], call.get("where"), call.get("order"), call.get("limit"))
            except Exception:  # noqa: BLE001 - a shape it does not read: as before
                pass
            else:
                self.whole += 1
                return found, 1, read
        answer = self._call(method, args, kwargs)
        self.whole += 1
        return answer, _row_count(answer), _size(answer)

    @contextlib.contextmanager
    def serving(self) -> Iterator[None]:
        """Answer this thread's reads from the prefetch until the block ends."""
        self._serving = threading.get_ident()
        self._recording = {}
        with self._lock:
            self._own = {}
            self._own_ids = {}
            self._own_rows = {}
            self._own_sets = {}
        try:
            yield
        finally:
            self._serving = None
            self._keep(self._recording)
            self._recording = {}

    def serving_on_the_loop(self) -> bool:
        """BRIEF 557: is this thread the loop, inside `serving()`? Where a
        read the prefetch did not take would be read on the loop."""
        return self._serving == threading.get_ident() and _on_loop()

    def tick_wrote(self, table: str, key: str) -> bool:
        """BRIEF 809: has the serving tick ITSELF written `table`'s `key` (a
        read of it would be the tick's own write, 498)? False outside
        `serving()` and on any other thread."""
        if self._serving != threading.get_ident():
            return False
        return self._touched("get", (table, key), {})

    def keep_ahead(self, name: str, value: Any) -> None:
        """BRIEF 811: on a worker thread, before a tick: `value`, loaded there
        (the agenda, `MomentTask._load_agenda_ahead`), is what a reader of
        `name` inside the NEXT `serving()` block on the loop is handed
        (`kept_ahead`), so no reader there loads it -- or first-touches it -- on
        the loop. None withdraws it."""
        with self._lock:
            if value is None:
                self._loaded.pop(name, None)
            else:
                self._loaded[name] = (self._ticks, value)

    def kept_ahead(self, name: str, table: str, key: str) -> Any:
        """BRIEF 811: the value kept for `name` (`keep_ahead`) when this
        thread is the loop inside `serving()`, the value was kept before this
        block began (no `serving()` block has ended since), and the block has
        not itself written `table`'s `key` (498: a tick reads its own
        writes); else None, and the caller loads it as before."""
        if not self.serving_on_the_loop():
            return None
        with self._lock:
            kept = self._loaded.get(name)
        if kept is None or kept[0] != self._ticks:
            return None
        if self.tick_wrote(table, key):
            return None
        return kept[1]

    def _keep(self, made: dict[str, tuple[str, tuple[Any, ...], dict[str, Any]]]) -> None:
        """BRIEF 498: fold one tick's calls into the kept set, dropping those
        no tick has made for `KEEP_TICKS`, then the least recently made past
        `MAX_CALLS`. The answers stay until the next prefetch replaces them."""
        self._ticks += 1
        for key, call in made.items():
            self._calls[key] = call
            self._made[key] = self._ticks
        gone = [k for k, t in self._made.items() if self._ticks - t >= KEEP_TICKS]
        over = len(self._made) - len(gone) - MAX_CALLS
        if over > 0:
            kept = sorted((k for k in self._made if k not in set(gone)),
                          key=self._made.__getitem__)
            gone.extend(kept[:over])
        held = set(self._held.values())
        for key in gone:
            self._made.pop(key, None)
            if key not in held:
                #: BRIEF 557: a held call is never dropped.
                self._calls.pop(key, None)

    def hold(self, slot: str, method: str, *args: Any, **kwargs: Any) -> None:
        """BRIEF 557: hold the call `method(*args, **kwargs)` in `slot`: taken
        at every prefetch from the next one (so the first tick after boot is
        served it) and never dropped by `KEEP_TICKS` or `MAX_CALLS`. Holding
        another call in the same slot replaces the first (a read whose
        argument is a cursor is re-held as the cursor moves). The call is
        spelled as its caller makes it: `hold(slot, "read", fn, *args,
        tables=...)` for a `read_via`."""
        if method == "read":
            kwargs = {**kwargs, "tables": tuple(kwargs["tables"])}
            if kwargs.get("sources") is not None:
                kwargs["sources"] = tuple(kwargs["sources"])
        key = _call_key(method, args, kwargs)
        old = self._held.get(slot)
        if old == key:
            return
        self._held[slot] = key
        if old is not None and old not in self._made and old not in self._held.values():
            self._calls.pop(old, None)
        self._calls[key] = (method, copy.deepcopy(args), copy.deepcopy(kwargs))

    def release(self, slot: str) -> None:
        """BRIEF 650: stop holding `slot` (a call held for a key that is no
        longer asked, as the moment's offers come and go). The call is dropped
        unless a recent tick made it or another slot holds it; 498's keep
        still takes it while ticks make it. Nothing for a slot not held."""
        old = self._held.pop(slot, None)
        if old is not None and old not in self._made and old not in self._held.values():
            self._calls.pop(old, None)

    def hold_scan(self, slot: str, table: str, *, where: dict[str, Any],
                  order: str | None = None) -> None:
        """BRIEF 557c: hold `query(table, where=where, order=order,
        limit=None)` in `slot`, as `hold` does, and answer from it every
        member read it contains (`_from_scan`; see the module). `where` is
        either `{"key": {"like": "P%"}}` or plain equalities."""
        kwargs: dict[str, Any] = {"where": copy.deepcopy(where), "order": order, "limit": None}
        self.hold(slot, "query", table, **kwargs)
        key = self._held[slot]
        for old in [k for k in self._scans if k not in self._held.values()]:
            self._scans.pop(old, None)
        self._scans[key] = (table, kwargs["where"])

    def _from_scan(self, method: str, args: tuple[Any, ...],
                   kwargs: dict[str, Any]) -> Any:
        """BRIEF 557c: a member read answered from a held scan's taken answer,
        or `_MISSING`. Exact: the scan holds every row the read could return."""
        if not self._scans or method not in ("get", "query"):
            return _MISSING
        if method == "get":
            call = dict(zip(("table", "key"), args, strict=False)) | kwargs
            table, member, rest, limit = call.get("table"), call.get("key"), None, None
            if set(call) != {"table", "key"}:
                return _MISSING
        else:
            call = _bind(args, kwargs)
            table, where = call.get("table"), call.get("where")
            if (set(call) - {"table", "where", "limit"} or not isinstance(where, dict)
                    or "key" not in where):
                return _MISSING
            limit = call.get("limit")
            if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool)
                                      or limit < 0):
                return _MISSING
            member = where["key"]
            rest = {k: v for k, v in where.items() if k != "key"}
        if not isinstance(table, str) or not isinstance(member, str):
            return _MISSING
        for scan_key, (scan_table, scan_where) in self._scans.items():
            prefix = self._key_prefix(scan_where)
            #: BRIEF 648: a narrowed scan holds SOME of the rows under its
            #: prefix: a member it holds is served, one it lacks is not known.
            narrowed = self._narrowed_prefix(scan_where)
            if scan_table != table or not (
                    (not rest and prefix is not None and member.startswith(prefix))
                    or (rest and prefix is None and scan_where == rest)
                    or (method == "get" and narrowed is not None
                        and member.startswith(narrowed))):
                continue
            if scan_key not in self._ahead or self._touched(method, args, kwargs):
                #: Not taken yet, or the tick's own write reached this member
                #: (read as 557 reads it: the row its write left, or live).
                return _MISSING
            taken = self._current(scan_key)
            if taken is _MISSING:
                return _MISSING
            found = [r for r in taken[1] if isinstance(r, dict) and r.get("key") == member]
            if narrowed is not None and not found:
                continue
            #: BRIEF 579: the scan's own frozen row, by reference.
            if method == "get":
                return found[0] if found else None
            return _fresh_rows(found[:1] if limit is None else found[:min(1, limit)])
        return _MISSING

    def _current(self, key: str) -> Any:
        """BRIEF 579 (follow-up): `(deps, answer)` taken for `key`, or
        `_MISSING`. An answer a live write dirtied (`_written_into`) is never
        served again: it is dropped and the call is read as one not taken
        ahead."""
        taken = self._ahead.get(key, _MISSING)
        snap = self._snaps.get(key)
        if taken is _MISSING or snap is None or not snap.dirty:
            return taken
        #: BRIEF 805: no spare (an answer is frozen once): a dirtied answer
        #: is dropped, read as one not taken ahead, and read whole at the
        #: next prefetch.
        self.dirtied += 1
        self._ahead.pop(key, None)
        self._snaps.pop(key, None)
        return _MISSING

    def _call(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        if method == "read":
            return _plain(args[0](self._store, *args[1:]))
        return _plain(getattr(self._store, method)(*args, **kwargs))

    def _failed(self, method: str, args: tuple[Any, ...], what: str,
                exc: BaseException) -> None:
        """BRIEF 503: one line per READER (the function a `read` calls, or the
        method and table), ever, with its cause; then quiet. Per reader and
        not per call: a call's key carries its arguments, and a cursor moved
        on is a new key for the same failure."""
        self.failed += 1
        name = getattr(args[0], "__qualname__", repr(args[0])) if method == "read" and args \
            else f"{method} {args[0] if args else ''}"
        if name in self._said:
            return
        self._said.add(name)
        log.warning("read-ahead: %s %s (%s: %s); it is read directly from now on",
                    name, what, type(exc).__name__, exc, exc_info=exc)

    def _serve(self, key: str, method: str, args: tuple[Any, ...], answer: Any) -> Any:
        """A taken answer, BY REFERENCE. BRIEF 579: until 579 a deep copy was
        made here, on the loop, for every caller (so that no caller's edit
        reached the next) -- the loop watch's `_serve (read_ahead.py:748)`.
        The answer is now the immutable snapshot `prefetch` made on the
        worker thread, so the next caller cannot be handed anyone's edit; an
        answer that could not be made one is BRIEF 503's, handed directly."""
        return answer

    def _read(self, method: str, *args: Any, **kwargs: Any) -> Any:
        if self._serving != threading.get_ident():
            if _on_loop():
                return self._outside(method, args, kwargs)
            return self._call(method, args, kwargs)
        answer = self._answer(method, args, kwargs)
        if answer is not _MISSING:
            return answer
        self.live += 1
        if _on_loop():
            #: BRIEF 557: not taken ahead, and this is the loop.
            self._missed(method, args)
        return self._call(method, args, kwargs)

    def taken_ahead(self, method: str, *args: Any, **kwargs: Any) -> tuple[bool, Any]:
        """BRIEF 814: `(True, answer)` for a call this serving block can answer
        without a read on the loop -- taken ahead, a held scan's member, the
        tick's own write -- and `(False, None)` for one it cannot, which is
        NOT read here: it is recorded as made, so the next prefetch takes it
        on its worker thread (498's keep), and counted in `deferred`. Off the
        loop or outside `serving()` it is the read it always was."""
        if not self.serving_on_the_loop():
            return True, self._read(method, *args, **kwargs)
        answer = self._answer(method, args, kwargs)
        if answer is _MISSING:
            with self._lock:
                self.deferred += 1
            return False, None
        return True, answer

    def _answer(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        """The serving thread's answer to a call without reading it: from a
        held scan, the prefetch or the tick's own write; else `_MISSING`
        (the call is recorded either way, for the next prefetch)."""
        key = _call_key(method, args, kwargs)
        if key not in self._ahead and key not in self._handed:
            #: BRIEF 557c: a member of a held scan, served from it, unrecorded.
            member = self._from_scan(method, args, kwargs)
            if member is not _MISSING:
                self.served += 1
                self.scanned += 1
                return member
        if len(self._recording) < MAX_CALLS:
            if key not in self._recording:
                #: Copied: the caller owns its `where` and may change it after.
                self._recording[key] = (method, copy.deepcopy(args), copy.deepcopy(kwargs))
        handed = self._handed.pop(key, _MISSING)
        if handed is not _MISSING:
            #: BRIEF 503: read directly on the worker for this one caller,
            #: uncopied; stale by someone else's write is served as 498 serves.
            deps, answer = handed
            if self._still(method, args, kwargs, deps) or not self._touched(
                    method, args, kwargs):
                self.served += 1
                return answer
        if method == "get" and self._touched(method, args, kwargs):
            #: BRIEF 557: a key the tick itself set: the row its write left.
            own = self._own_set_row(args, kwargs)
            if own is not _MISSING:
                self.served += 1
                self.patched += 1
                return own
        taken = self._current(key)
        if taken is not _MISSING:
            deps, answer = taken
            try:
                if self._still(method, args, kwargs, deps):
                    served = self._serve(key, method, args, answer)
                    if served is not _MISSING:
                        self.served += 1
                        return served
                else:
                    patched = self._patched(method, args, kwargs, deps, answer)
                    if patched is not _MISSING:
                        self.served += 1
                        self.patched += 1
                        return patched
                    if not self._touched(method, args, kwargs):
                        #: BRIEF 498: stale by someone else's write: served,
                        #: never waited for on the loop; the next prefetch
                        #: takes it again.
                        served = self._serve(key, method, args, answer)
                        if served is not _MISSING:
                            self.served += 1
                            self.stale += 1
                            return served
            except Exception as exc:  # noqa: BLE001 - BRIEF 503: read live
                self._failed(method, args, "could not be served", exc)
            self._ahead.pop(key, None)
        return _MISSING

    def _missed(self, method: str, args: tuple[Any, ...]) -> None:
        """BRIEF 557: a read on the loop thread INSIDE `serving()` that the
        prefetch did not answer. Under test: recorded and raised (521's
        door). Live: said once per STACK per boot (BRIEF 811: until 811 once
        per top frame, so a second path under the same frame -- the taste's
        record read under `topics.follow`'s `_raw` -- was never said); the
        caller reads it here. Each is counted by its stack (`describe()`)."""
        key, stack = _missed_stack()
        what = f"{method} {getattr(args[0], '__qualname__', args[0]) if args else ''}"
        held = self._count_missed(key)
        if _strict():
            LOOP_READS.append(f"{what}: {stack}")
            raise ReadOnTheLoop(f"read-ahead: {what} on the loop inside serving(), "
                                f"not taken ahead: {stack}")
        with _SAID_LOCK:
            if key in _SAID_STACKS:
                return
            if held and len(_SAID_STACKS) < MISSED_STACKS_MAX:
                _SAID_STACKS.add(key)
            else:
                #: Past the cap: said once per top frame, as before 811.
                site = stack.split(" <- ", 1)[0]
                if site in _SAID_SITES:
                    return
                _SAID_SITES.add(site)
        log.warning("read-ahead: %s on the loop inside serving(), not taken ahead; "
                    "read here; stack: %s", what, stack)

    def _count_missed(self, key: str) -> bool:
        """BRIEF 811: count one miss under its stack's key. False when the key
        is new past `MISSED_STACKS_MAX` (counted in `missed_past_cap` only)."""
        with self._lock:
            self.missed += 1
            if key in self._missed_stacks:
                self._missed_stacks[key] += 1
                return True
            if len(self._missed_stacks) < MISSED_STACKS_MAX:
                self._missed_stacks[key] = 1
                return True
            self.missed_past_cap += 1
            return False

    def _outside(self, method: str, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        """BRIEF 521: a read on the loop thread outside `serving()`. Under
        test: recorded and raised. Live: said once per call site, then read
        on a worker thread; never raised for the door's sake."""
        self._door(method, args, _stack())
        return _on_a_thread(self._call, method, args, kwargs, what=method,
                            table=args[0] if args else None)

    def _outside_call(self, method: str, args: tuple[Any, ...], fn: Any,
                      *call: Any, **kwargs: Any) -> Any:
        """BRIEF 522: `_outside` for a read `__getattr__` hands out."""
        self._door(method, args, _stack())
        return _on_a_thread(lambda: fn(*call, **kwargs), what=method,
                            table=args[0] if args else None)

    @staticmethod
    def _door(method: str, args: tuple[Any, ...], stack: str) -> None:
        """BRIEF 521: under test, record and raise; live, say once per site."""
        what = f"{method} {getattr(args[0], '__qualname__', args[0]) if args else ''}"
        if _strict():
            LOOP_READS.append(f"{what}: {stack}")
            raise ReadOnTheLoop(f"read-ahead: {what} on the loop outside serving(): {stack}")
        site = stack.split(" <- ", 1)[0]
        if site not in _SAID_SITES:
            _SAID_SITES.add(site)
            log.warning("read-ahead: %s on the loop outside serving(), read on a "
                        "thread; stack: %s", what, stack)

    def get(self, *args: Any, **kwargs: Any) -> Any:
        return self._read("get", *args, **kwargs)

    def query(self, *args: Any, **kwargs: Any) -> Any:
        return self._read("query", *args, **kwargs)

    def read(self, fn: Any, *args: Any, tables: tuple[str, ...],
             sources: tuple[str, ...] | None = None) -> Any:
        """`fn(store, *args)`, a read of `tables` the store has no method for.
        BRIEF 557: `sources`, for a read of `ledger` rows of those sources only."""
        if sources is None:
            return self._read("read", fn, *args, tables=tuple(tables))
        return self._read("read", fn, *args, tables=tuple(tables), sources=tuple(sources))

    def append(self, table: str, value: Any, *, writer: str) -> Any:
        """The store's `append`; on the serving thread it is counted first, by
        source, so `_still` can tell the tick's own rows from anyone else's.
        Counted BEFORE the write: one that then fails over-counts, and an
        over-count never matches, so it can only make a read live."""
        mine = self._serving == threading.get_ident()
        src = value.get("source") if isinstance(value, dict) else None
        if mine:
            with self._lock:
                self._own[table] = self._own.get(table, 0) + 1
                self._own[(table, src)] = self._own.get((table, src), 0) + 1
        rowid = self._store.append(table, value, writer=writer)
        if mine:
            last = getattr(self._store, "last_append", None)
            row = last(table) if callable(last) else None
            with self._lock:
                self._own_ids.setdefault((table, src), []).append(int(rowid))
                if isinstance(row, dict) and row.get("id") == int(rowid):
                    #: BRIEF 557: the row as written, for the patch.
                    self._own_rows.setdefault((table, src), []).append(row)
        return rowid

    def set(self, table: str, key: str, value: Any, *, writer: str) -> Any:
        """BRIEF 498: the store's `set`; on the serving thread it is counted
        first as the tick's own, so a read of it is the tick's (`_touched`).
        BRIEF 557: and what it wrote is kept, for that read."""
        self._mine(("set", table), ("set", table, key))
        done = self._store.set(table, key, value, writer=writer)
        self._wrote(table, key)
        return done

    def set_if(self, table: str, key: str, value: Any, *, expect: Any, writer: str) -> Any:
        """BRIEF 551: the store's compare-and-set, counted as `set` is."""
        self._mine(("set", table), ("set", table, key))
        landed = self._store.set_if(table, key, value, expect=expect, writer=writer)
        self._wrote(table, key, landed=bool(landed))
        return landed

    def set_if_many(self, table: str, writes: Any, *, writer: str) -> Any:
        """BRIEF 938: the store's chunked compare-and-set, counted as `set_if`."""
        for key in writes:
            self._mine(("set", table), ("set", table, key))
        landed = self._store.set_if_many(table, writes, writer=writer)
        for key in writes:
            self._wrote(table, key, landed=key in landed)
        return landed

    def _wrote(self, table: str, key: str, *, landed: bool = True) -> None:
        """BRIEF 557: on the serving thread, keep what a `set` wrote. A
        `set_if` that did not land keeps nothing: the row moved under it, and
        its writer's re-read must be a read."""
        if self._serving != threading.get_ident():
            return
        last = getattr(self._store, "last_set", None)
        written = last(table, key) if landed and callable(last) else None
        with self._lock:
            self._own_sets[(table, key)] = written if isinstance(written, dict) else None

    def set_speech_outcome(self, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 498: as `set`, for the `turns` row it writes."""
        self._mine(("set", "turns"))
        return self._store.set_speech_outcome(*args, **kwargs)

    def mark_superseded(self, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 687: as `set_speech_outcome`, for the `turns` rows it marks."""
        self._mine(("set", "turns"))
        return self._store.mark_superseded(*args, **kwargs)

    def stand_turn_vector(self, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 942 (b2): the standing turn's vector, beside its `embeddings`
        row. It fires no hook, so nothing is counted."""
        return self._store.stand_turn_vector(*args, **kwargs)

    def mark_overheard(self, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 904 (a): as `mark_superseded`, for the `turns` row it marks."""
        self._mine(("set", "turns"))
        return self._store.mark_overheard(*args, **kwargs)

    def set_turn_marks_became(self, *args: Any, **kwargs: Any) -> Any:
        """BRIEF 884: as `set_speech_outcome`, for the `turn_marks` row it
        annotates."""
        self._mine(("set", "ledger"))
        return self._store.set_turn_marks_became(*args, **kwargs)

    def _mine(self, *keys: Any) -> None:
        if self._serving != threading.get_ident():
            return
        with self._lock:
            for k in keys:
                self._own[k] = self._own.get(k, 0) + 1

    def describe(self) -> dict[str, Any]:
        """The counters. BRIEF 805: `rows_last`/`bytes_last` are the last
        prefetch's rows stepped and bytes read, `rows_per_prefetch`/
        `bytes_per_prefetch` the mean since boot (`/health.social.read_ahead`).
        BRIEF 811: `missed` the reads not taken ahead on the loop inside
        `serving()` since boot, `missed_stacks` each by its stack's key (our
        code's frames, newest first; at most `MISSED_STACKS_MAX`), and
        `missed_past_cap` those under a new stack past the cap."""
        per = max(self.prefetches, 1)
        with self._lock:
            stacks = dict(self._missed_stacks)
        return {"served": self.served, "live": self.live, "prefetched": self.prefetched,
                "patched": self.patched, "stale": self.stale, "failed": self.failed,
                "scanned": self.scanned, "dirtied": self.dirtied,
                "prefetches": self.prefetches, "rows_last": self.rows_last,
                "bytes_last": self.bytes_last,
                "rows_per_prefetch": round(self.rows_total / per),
                "bytes_per_prefetch": round(self.bytes_total / per),
                "reused": self.reused, "delta": self.delta, "whole": self.whole,
                "backstop": self.backstop, "foreign": self.foreign,
                "missed": self.missed, "missed_stacks": stacks,
                "missed_past_cap": self.missed_past_cap, "deferred": self.deferred}

    def __getattr__(self, name: str) -> Any:
        """The store's attribute. BRIEF 522: a READ the front has no method
        for (`GUARDED_READS`: `read_sql`, `reading`, `pragma`,
        `current_session_id`, `schema_version`) passes 521's door too, so on
        the loop thread outside `serving()` it raises under test and is said
        and read on a thread live, as `get`, `query` and `read` are."""
        if name not in GUARDED_READS:
            return getattr(self._store, name)
        if name in _PROPERTY_READS:
            if self._serving != threading.get_ident() and _on_loop():
                return self._outside_call(name, (), getattr, self._store, name)
            if _on_loop():
                #: BRIEF 557: inside `serving()` too: never taken ahead.
                self._missed(name, ())
            return getattr(self._store, name)
        fn = getattr(self._store, name)

        def guarded(*args: Any, **kwargs: Any) -> Any:
            if self._serving == threading.get_ident() and _on_loop():
                #: BRIEF 557: a raw read inside `serving()` is never taken
                #: ahead (`read_via` is); the door says so, then it is read.
                self._missed(name, args)
                return fn(*args, **kwargs)
            if self._serving != threading.get_ident() and _on_loop():
                if name == "reading":
                    #: A connection for a block run here: the block's
                    #: statements run on this thread whatever is done, so it
                    #: is said (or raised) and never moved.
                    self._door(name, args, _stack())
                    return fn(*args, **kwargs)
                return self._outside_call(name, args, fn, *args, **kwargs)
            return fn(*args, **kwargs)

        return guarded


def read_via(store: Any, fn: Any, *args: Any, tables: tuple[str, ...],
             sources: tuple[str, ...] | None = None) -> Any:
    """`fn(store, *args)`, through `store`'s read-ahead when it has one.
    BRIEF 557: `sources` scopes a `ledger` read to those sources."""
    if isinstance(store, ReadAhead):
        return store.read(fn, *args, tables=tables, sources=sources)
    return fn(store, *args)


def hold(store: Any, slot: str, method: str, *args: Any, **kwargs: Any) -> None:
    """BRIEF 557: `ReadAhead.hold` when `store` is one; nothing otherwise."""
    if isinstance(store, ReadAhead):
        store.hold(slot, method, *args, **kwargs)


def hold_scan(store: Any, slot: str, table: str, *, where: dict[str, Any],
              order: str | None = None) -> None:
    """BRIEF 557c: `ReadAhead.hold_scan` when `store` is one; nothing otherwise."""
    if isinstance(store, ReadAhead):
        store.hold_scan(slot, table, where=where, order=order)

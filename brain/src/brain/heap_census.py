"""BRIEF 885 (3a): what the brain's heap holds, and what grew since last asked.

WHY. 885 (1) found the event loop's holds GROW WITH UPTIME -- 0 to 60 an hour
in the first hour, 210 to 560 an hour at 2 to 3.4 h -- and a generation-2
collection inside at least half of most holds. A collection that costs more
the longer the process lives is walking a heap that keeps objects it should
let go. This names them: the top types by count, and the types that grew since
the PREVIOUS census, each with the container holding a few of its objects.

WHEN. Only when asked (`GET /api/debug/heap`, keyed by the console token); no
timer, no periodic run. The caller runs `HeapCensus.take` on a worker thread,
never on the loop.

WHAT IT COSTS, AND WHAT IT SAYS ABOUT IT. The walk is one pass in C over the
collector's three generations (`gc.get_objects` per generation, the type of
each object, a count of the types): each step is a C call that holds the GIL
for its whole length, so the loop cannot run while it lasts, and only between
the steps can the interpreter hand the GIL over. `gil_ms.walk` is that pass's
wall. Naming owners takes at most two more C walks of the heap
(`gc.get_referrers` over ALL the sampled objects at once, then over their
containers at once); `gil_ms.referrers` is their sum and `gil_ms.longest` the
longest single hold of the census. Nothing is sampled when nothing grew.

WHAT IT COUNTS. The collector's objects only: containers and instances that
`gc` tracks. An `int`, a `str` or a `float` is not tracked, so it is not in
the counts; a list that keeps a million strings is, and names them.

The previous call's counts (type name to count) and its time are kept on the
instance between calls, so a diff is a dict subtraction; nothing else is kept.
"""

from __future__ import annotations

import gc
import itertools
import os
import sys
import threading
import time
import types
from collections import Counter
from typing import Any

#: The types by count the census returns.
TOP_TYPES = 40
#: The growers (since the previous census) it names owners for.
TOP_GROWERS = 10
#: Objects sampled per grower; their owners are what is named.
SAMPLES_PER_GROWER = 5
#: How many holders up a sample climbs looking for a name (one heap walk each).
OWNER_LEVELS = 3
#: How `name_in` says a dict is an instance's attributes.
DICT_OF = ".__dict__"


class CensusBusy(RuntimeError):
    """A census is already running; a second waits for nothing and sheds."""


def type_name(kind: type) -> str:
    return f"{getattr(kind, '__module__', '?')}.{getattr(kind, '__qualname__', kind.__name__)}"


def rss_bytes() -> int:
    """The process's resident set, from `/proc/self/statm`."""
    with open("/proc/self/statm", encoding="ascii") as handle:
        resident_pages = int(handle.read().split()[1])
    return resident_pages * os.sysconf("SC_PAGE_SIZE")


def _module_dicts() -> dict[int, str]:
    """id(module.__dict__) -> the module's name, for every loaded module."""
    out: dict[int, str] = {}
    for name, module in list(sys.modules.items()):
        space = getattr(module, "__dict__", None)
        if isinstance(space, dict):
            out[id(space)] = name
    return out


def _key_of(space: dict, target: Any) -> Any:
    for key, value in list(space.items()):
        if value is target:
            return key
    return None


def _attrs(holder: Any) -> dict[str, Any]:
    """An instance's attributes: its `__dict__` and its slots."""
    found: dict[str, Any] = {}
    space = getattr(holder, "__dict__", None)
    if isinstance(space, dict):
        found.update(space)
    for klass in type(holder).__mro__:
        for slot in getattr(klass, "__slots__", ()) or ():
            if isinstance(slot, str) and slot not in found:
                try:
                    found[slot] = object.__getattribute__(holder, slot)
                except AttributeError:
                    continue
    return found


def name_in(holder: Any, target: Any, modules: dict[int, str]) -> str | None:
    """The module-level or attribute name `holder` keeps `target` under."""
    if isinstance(holder, dict):
        key = _key_of(holder, target)
        if key is None:
            return None
        if id(holder) in modules:
            return f"{modules[id(holder)]}.{key}"
        return f"[{key!r}]"
    if isinstance(holder, (types.FrameType, types.ModuleType)):
        return None
    if isinstance(holder, type):
        key = _key_of(dict(vars(holder)), target)
        return f"{type_name(holder)}.{key}" if key is not None else None
    for attr, value in _attrs(holder).items():
        if value is target:
            return f"{type_name(type(holder))}.{attr}"
    if isinstance(getattr(holder, "__dict__", None), dict) and holder.__dict__ is target:
        return f"{type_name(type(holder))}{DICT_OF}"
    return None


class HeapCensus:
    """One census per call; the previous call's counts kept for the diff."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._previous: dict[str, int] | None = None
        self._previous_at: float | None = None

    def take(self) -> dict[str, Any]:
        if not self._lock.acquire(blocking=False):
            raise CensusBusy("a heap census is already running")
        try:
            return self._take()
        finally:
            self._lock.release()

    def _take(self) -> dict[str, Any]:
        cpu0 = time.thread_time()
        started = time.time()
        count = gc.get_count()
        stats = gc.get_stats()
        # THE ONE PASS: each line is a single C call under the GIL.
        t0 = time.perf_counter()
        gens = list(map(gc.get_objects, range(3)))
        every = list(itertools.chain.from_iterable(gens))
        kinds = list(map(type, every))
        by_type = Counter(kinds)
        walk_ms = (time.perf_counter() - t0) * 1000.0
        per_generation = [len(g) for g in gens]
        # A generation's list holds the outer list it was made into (both are
        # young objects): emptied, so the cycle keeps nothing alive and is no
        # owner the referrer walk below would name.
        for generation in gens:
            generation.clear()
        del gens

        counts: dict[str, int] = {}
        for kind, n in by_type.items():
            label = type_name(kind)
            counts[label] = counts.get(label, 0) + n
        top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_TYPES]

        previous, previous_at = self._previous, self._previous_at
        growers: list[dict[str, Any]] = []
        holds: list[float] = []
        if previous is not None:
            grew = sorted(((label, n - previous.get(label, 0)) for label, n in counts.items()
                           if n > previous.get(label, 0)), key=lambda kv: (-kv[1], kv[0]))
            growers = [{"type": label, "objects": counts[label],
                        "before": previous.get(label, 0), "grew": delta, "owners": []}
                       for label, delta in grew[:TOP_GROWERS]]
            if growers:
                holds = self._owners(growers, every, kinds, by_type)
        every.clear()
        del every, kinds, by_type

        self._previous, self._previous_at = counts, started
        return {
            "at": started,
            "since": previous_at,
            "since_s": None if previous_at is None else round(started - previous_at, 3),
            "gc": {"get_count": list(count), "get_stats": stats,
                   "objects_per_generation": per_generation,
                   "frozen": gc.get_freeze_count(), "enabled": gc.isenabled()},
            "rss_bytes": rss_bytes(),
            "types": [{"type": label, "objects": n} for label, n in top],
            "types_seen": len(counts),
            "growers": growers,
            "gil_ms": {"walk": round(walk_ms, 3), "referrers": round(sum(holds), 3),
                       "longest": round(max([walk_ms, *holds]), 3)},
            "cpu_ms": round((time.thread_time() - cpu0) * 1000.0, 3),
        }

    def _owners(self, growers: list[dict[str, Any]], every: list, kinds: list,
                by_type: Counter) -> list[float]:
        """Name the holder of up to SAMPLES_PER_GROWER objects of each grower.

        At most OWNER_LEVELS walks of the heap, each over every pending object
        at once."""
        wanted = {g["type"]: g for g in growers}
        sampled: list[tuple[dict[str, Any], Any]] = []
        for kind in by_type:
            grower = wanted.get(type_name(kind))
            if grower is None:
                continue
            at = -1
            for _ in range(SAMPLES_PER_GROWER):
                try:
                    at = kinds.index(kind, at + 1)  # a C scan, identity first
                except ValueError:
                    break
                sampled.append((grower, every[at]))
        if not sampled:
            return []
        modules = _module_dicts()
        holds: list[float] = []
        ours = {id(every), id(kinds), id(sampled), id(by_type)}
        ours.update(id(pair) for pair in sampled)
        frame = sys._getframe()
        while frame is not None:
            ours.add(id(frame))
            frame = frame.f_back

        # Each sample climbs its holders until one is NAMED (a module global,
        # a class or instance attribute): a list or a set names nothing, so
        # its own holder is asked next; a dict that is no module's names a
        # key, and its holder (the instance it is the `__dict__` of, the
        # attribute or global keeping it) finishes the name. One walk of the
        # heap per level, over every pending object at once.
        owners: list[dict[str, Any]] = [{"referrer": None, "name": None} for _ in sampled]
        pending: list[tuple[int, Any, str]] = [
            (i, obj, "") for i, (_g, obj) in enumerate(sampled)]
        for _level in range(OWNER_LEVELS):
            if not pending:
                break
            targets = tuple({id(obj): obj for _i, obj, _s in pending}.values())
            ours.update({id(pending), id(targets)})
            ours.update(id(entry) for entry in pending)
            holders = self._first_holders(targets, ours, holds)
            ours.add(id(holders))
            climbing: list[tuple[int, Any, str]] = []
            for i, obj, suffix in pending:
                holder = holders.get(id(obj))
                if holder is None:
                    continue
                if owners[i]["referrer"] is None:
                    owners[i]["referrer"] = type_name(type(holder))
                label = name_in(holder, obj, modules)
                if label is not None and label.endswith(DICT_OF) and suffix.startswith("['"):
                    owners[i]["name"] = label[:-len(DICT_OF)] + "." + suffix[2:-2]
                elif label is not None and not label.startswith("["):
                    owners[i]["name"] = label + suffix
                else:
                    kept_as = (label or "") + suffix
                    owners[i]["name"] = kept_as or None
                    climbing.append((i, holder, kept_as))
            ours.add(id(climbing))
            pending = climbing
            del holders, targets
        for (grower, _obj), owner in zip(sampled, owners, strict=True):
            grower["owners"].append(owner)
        return holds

    @staticmethod
    def _first_holders(targets: tuple, ours: set[int], holds: list[float]) -> dict[int, Any]:
        """id(target) -> the first object outside this census that refers to it."""
        t0 = time.perf_counter()
        referrers = gc.get_referrers(*targets)
        holds.append((time.perf_counter() - t0) * 1000.0)
        ours.add(id(referrers))
        wanted = {id(t) for t in targets}
        found: dict[int, Any] = {}
        for holder in referrers:
            if id(holder) in ours or isinstance(holder, types.FrameType):
                continue
            for referent in gc.get_referents(holder):
                key = id(referent)
                if key in wanted and key not in found:
                    found[key] = holder
            if len(found) == len(wanted):
                break
        del referrers
        return found

"""`GET /api/ledger` by event and by kind, with a count per day.

BRIEF 649 SLICE 3, the plan's gap 7.2
(`docs/tasks/drafts/console-organism-refinement.md`). The route filtered by
`source` and time only, so a card had to take the newest rows of a whole
source and pick through them. Gate decisions share `gateway` with all the
body's telemetry (one `body.pose` edge row per head movement, a `body.doa` row
as often as once a second), so Live's gate trace, the newest 40 gateway rows,
could come back nearly empty.

**WHAT WAS ALREADY THERE, AND IS USED.** The store has taken `event` in a
`where` since task 112 B.6 (`store._EXPR_COLUMNS`, the literal
`json_extract(json, '$.event')` that migration 0016 indexes as
`ledger_source_event_id (source, <event>, id DESC)`), so the general table
route already answers `GET /api/state/ledger?where={"source": ..., "event":
...}`. This module adds what that route lacks and a card needs:

* `event` as a plain parameter of `/api/ledger`, up to `EVENTS_MAX` names, each
  read by the store's own `event` key and so by that index;
* `kind`, for the rows that carry NO event. A gate decision is written as
  `{"kind": "gate", ...}` (`turn/gates.py:_record`) with no `event` key at all,
  so the event filter cannot find one. The same index holds those rows under
  a NULL event, newest first, and `kind` is tested over the newest `KIND_SCAN`
  of them;
* `days`, a count per UTC day of each named event, walked back from its newest
  row until the walk leaves the window or reaches `COUNT_SCAN` rows;
* the boundary: an unknown source, a name that is not an event's shape, too
  many names, a bad day count or an order the filtered read cannot keep is a
  **400** before the store is touched.

**NO INDEX AND NO MIGRATION.** Every query below is bounded by the existing
index and a row cap. The one thing it cannot do without a new index is count
or filter a `kind` inside one EVENT's rows, and that is refused (400) rather
than scanned.

**AN EVENT NAME IS CHECKED BY SHAPE, NOT AGAINST A LIST.** No registry of
event names exists to check against: `row_keys.py` names some dozens of the
hundreds the writers spell. So a name of the right shape that nothing writes
answers an empty page and a zero count, which is the truth about the store;
the response echoes the `filter` it applied so a caller can see what was asked.

Read-only. No text of Ryan's is added by anything here: the rows are the
ledger's own, as `/api/ledger` has always served them.
"""

from __future__ import annotations

import datetime as _dt
import json as _json
import logging
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .domain_views import scan_cap
from .errors import ConsoleError
from .series_views import EVENT_KEY

log = logging.getLogger(__name__)

#: `ledger.source`'s CHECK list (`store/schema.sql`), transcribed.
#: `tests/contract/test_console_ledger.py` holds it equal to the schema's own
#: text, so a source a migration adds fails there and not as a 400 on a real
#: source. A name outside it can match no row, and is refused rather than
#: answered with an empty page that reads as "nothing happened".
SOURCES: tuple[str, ...] = (
    "model_gateway", "scheduler", "perception", "gateway", "integration",
    "memory", "mood", "soma", "appraiser", "becoming", "console",
    "taste", "rhythm", "intent", "route",
    "rituals", "episodic", "people", "intentions", "predict",
    "loom", "reverie", "replay", "preoccupation", "belief",
    "social",
)

#: The shape of an event or kind name: every one the writers spell is lower
#: case words joined by `.` or `_` (`body.doa`, `turn_dropped`,
#: `mind.inner_life.mull`), and a kind may carry a colon (`arrival:<who>`).
NAME = re.compile(r"[a-z0-9][a-z0-9_.:-]*")
#: The longest name taken. The longest written today is under 40 characters.
NAME_MAX = 64
#: How many events one request may name. Each is its own bounded query.
EVENTS_MAX = 8
#: The widest `days` window: a month of days is the most a card draws.
DAYS_MAX = 31
#: How many of a source's NEWEST no-event rows a `kind` is looked for among.
#: On `gateway` those rows are the gate's own (one per gated voice turn, and
#: its refusals while asleep), so this is some days of them.
KIND_SCAN = 4000
#: The most rows of ONE event a count walks, and the page it walks them in. A
#: day past the cap is a floor and the answer says so (`capped`, `floor_day`).
COUNT_SCAN = 5000
COUNT_PAGE = 500
#: The one order a filtered read keeps: newest first, the index's own.
ORDER = "id desc"

#: The newest no-event rows of a source, then the kind among them. The inner
#: LIMIT is the bound: SQLite does not flatten a LIMITed subquery into an outer
#: query that has a WHERE, so the kind is tested on at most `KIND_SCAN` rows.
#: The event expression is the index's own literal, as `store._EXPR_COLUMNS`
#: spells it; a bound path would lose the index.
_KIND_SQL = (
    "SELECT id, ts, writer, source, json FROM ("
    "SELECT id, ts, writer, source, json FROM ledger "
    "WHERE source = ? AND json_extract(json, '$.event') IS NULL "
    "ORDER BY id DESC LIMIT ?) "
    "WHERE json_extract(json, '$.kind') = ? ORDER BY id DESC LIMIT ?")
#: How many no-event rows the source holds, up to the scan: whether the scan
#: above reached all of them. Answered from the index alone.
_KIND_SCANNED_SQL = (
    "SELECT COUNT(*) FROM (SELECT 1 FROM ledger "
    "WHERE source = ? AND json_extract(json, '$.event') IS NULL LIMIT ?)")
#: One page of one event's stamps, newest first, from below a cursor.
_STAMPS_SQL = (
    "SELECT id, ts FROM ledger WHERE source = ? "
    "AND json_extract(json, '$.event') = ? AND id < ? "
    "ORDER BY id DESC LIMIT ?")
#: Above every id the store will mint: SQLite's largest rowid.
_NO_CURSOR = 2**63 - 1


@dataclass(frozen=True)
class Ask:
    """One validated request. `filtered` is whether any of slice 3's three
    parameters was given; without one the route reads as it always has."""

    sources: tuple[str, ...] = ()
    events: tuple[str, ...] = ()
    kind: str | None = None
    days: int | None = None
    since: str | None = None

    @property
    def filtered(self) -> bool:
        return bool(self.events or self.kind or self.days is not None)


def _refuse(message: str, detail: dict[str, Any]) -> ConsoleError:
    """400, the status CLAUDE.md gives a new input refused at the boundary.
    (`limit` on this route is `_limit`'s 422, as it was before this slice.)"""
    return ConsoleError(400, message, detail)


def _names(raw: str | None, what: str, most: int) -> tuple[str, ...]:
    """A comma-separated list of names, each of the shape `NAME`, none twice."""
    if raw is None or not str(raw).strip():
        return ()
    out: list[str] = []
    for name in (part.strip() for part in str(raw).split(",")):
        if not name:
            continue
        if len(name) > NAME_MAX:
            raise _refuse(f"{what} is longer than {NAME_MAX} characters",
                          {what: name[:NAME_MAX], "max_chars": NAME_MAX})
        if NAME.fullmatch(name) is None:
            raise _refuse(
                f"{what} is not the shape of a name the ledger's writers use "
                "(lower case letters, digits, `.`, `_`, `:` and `-`)",
                {what: name})
        if name not in out:
            out.append(name)
    if len(out) > most:
        raise _refuse(f"at most {most} {what} name(s) in one request",
                      {what: out[:most], "asked": len(out), "max": most})
    return tuple(out)


def parse(params: Mapping[str, Any]) -> Ask:
    """The request's `source`, `event`, `kind`, `days`, `since` and `order`,
    validated. Raises `ConsoleError(400)`; reads nothing."""
    sources: list[str] = []
    for name in (part.strip() for part in str(params.get("source") or "").split(",")):
        if not name or name in sources:
            continue
        if name not in SOURCES:
            raise _refuse("not a ledger source",
                          {"source": name[:NAME_MAX], "sources": list(SOURCES)})
        sources.append(name)
    events = _names(params.get("event"), "event", EVENTS_MAX)
    kinds = _names(params.get("kind"), "kind", 1)
    kind = kinds[0] if kinds else None
    days: int | None = None
    raw_days = params.get("days")
    if raw_days is not None and str(raw_days).strip():
        try:
            days = int(str(raw_days).strip())
        except ValueError:
            raise _refuse("days must be a whole number of days",
                          {"days": str(raw_days)[:NAME_MAX], "min": 1,
                           "max": DAYS_MAX}) from None
        if not 1 <= days <= DAYS_MAX:
            raise _refuse("days is out of range",
                          {"days": days, "min": 1, "max": DAYS_MAX})
    ask = Ask(sources=tuple(sources), events=events, kind=kind, days=days,
              since=(str(params.get("since")).strip() or None)
              if params.get("since") is not None else None)
    if not ask.filtered:
        return ask
    #: The index leads with the source, so a filtered read names exactly one:
    #: none would be a scan of the table, and several would be a sort of every
    #: matching row before the LIMIT could cut it.
    if len(ask.sources) != 1:
        raise _refuse(
            "event, kind and days read one source: name exactly one (the "
            "event index leads with it)",
            {"source": list(ask.sources)})
    if kind is not None and events:
        raise _refuse(
            "a row is found by its event or, when it carries none, by its "
            "kind; a kind inside one event's rows has no index and is not read",
            {"event": list(events), "kind": kind})
    if days is not None and not events:
        raise _refuse("days counts a named event: give `event` with it",
                      {"days": days, "kind": kind})
    order = str(params.get("order") or "").strip().lower()
    if order and " ".join(order.split()) != ORDER:
        raise _refuse("a read by event or kind is newest first; it takes no other order",
                      {"order": order[:NAME_MAX], "allowed": [ORDER]})
    return ask


def _since(rows: list[dict[str, Any]], since: str | None) -> list[dict[str, Any]]:
    """`since`, applied to rows already read newest first.

    In Python and not in the query on purpose: `ts >= ?` beside `ORDER BY id
    DESC LIMIT` makes SQLite walk past the window through every older row of
    the event looking for one more match. The rows are newest first and a
    row's stamp is the store's own clock at the append, so the cut is the
    same rows.
    """
    if not since:
        return rows
    return [row for row in rows if str(row.get("ts") or "") >= since]


def event_rows(store: Any, source: str, events: Sequence[str], limit: int) -> list[dict[str, Any]]:
    """The newest `limit` rows of `source` whose event is one of `events`.

    One query per event, each `source = ? AND <event> = ? ORDER BY id DESC
    LIMIT ?` through the store's own `event` key, so each is the index and
    nothing else. The newest `limit` across several events are among the
    newest `limit` of each, so the merge is exact.
    """
    found: list[dict[str, Any]] = []
    for event in events:
        found.extend(store.query(
            "ledger", where={"source": source, EVENT_KEY: event},
            order=ORDER, limit=limit))
    if len(events) > 1:
        found.sort(key=lambda row: int(row.get("id") or 0), reverse=True)
    return found[:limit]


def kind_rows(store: Any, source: str, kind: str, limit: int
              ) -> tuple[list[dict[str, Any]], dict[str, object]]:
    """`(rows, scan)`: the newest `limit` rows of `source` that carry no event
    and whose `kind` is `kind`, and the bound they were found under.

    `scan` is `scan_cap`'s shape: `capped` true means the source holds more
    no-event rows than were searched, so an older row of this kind may exist.
    """
    rows = []
    for row in store.read_sql(_KIND_SQL, (source, KIND_SCAN, kind, int(limit))):
        payload = row["json"]
        if isinstance(payload, str):
            try:
                payload = _json.loads(payload)
            except ValueError:
                pass  # written by hand or by an older build; handed back raw
        rows.append({"id": row["id"], "ts": row["ts"], "writer": row["writer"],
                     "source": row["source"], "json": payload})
    scanned = store.read_sql(_KIND_SCANNED_SQL, (source, KIND_SCAN))
    return rows, scan_cap("KIND_SCAN", KIND_SCAN, int(scanned[0][0]) if scanned else 0)


def _epoch(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _utc_day(stamp: str) -> str:
    """A stamp's UTC day: the store's stamps are UTC, so its first ten."""
    return stamp[:10]


def _count_event(store: Any, source: str, event: str, window: list[str],
                 now: float, day_of: Any = _utc_day) -> dict[str, Any]:
    """One event's rows per day of `window` (oldest day first), newest back."""
    by_day = dict.fromkeys(window, 0)
    first = window[0]
    newest: str | None = None
    oldest: str | None = None
    scanned = 0
    cursor = _NO_CURSOR
    left = False
    while scanned < COUNT_SCAN and not left:
        want = min(COUNT_PAGE, COUNT_SCAN - scanned)
        page = store.read_sql(_STAMPS_SQL, (source, event, cursor, want))
        for row in page:
            stamp = str(row["ts"] or "")
            newest = newest or stamp
            day = day_of(stamp) if stamp else ""
            if day < first:
                left = True
                break
            scanned += 1
            oldest = stamp
            #: A stamp past today (a clock that stepped back since) is in no
            #: day of the window and is counted in none.
            if day in by_day:
                by_day[day] += 1
        if len(page) < want:
            break
        cursor = int(page[-1]["id"])
    #: The walk stopped at the cap with the window's start still behind it: the
    #: day it stopped in is a floor, and the days before that were not reached
    #: and are left out. A zero there would say nothing happened.
    capped = scanned >= COUNT_SCAN and not left
    floor_day = day_of(oldest) if capped and oldest else None
    if floor_day is not None:
        by_day = {day: n for day, n in by_day.items() if day >= floor_day}
    at = _epoch(newest)
    age = None if at is None else round(max(0.0, now - at), 1)
    return {
        "total": sum(by_day.values()),
        "today": by_day.get(window[-1]),
        "by_day": by_day,
        #: The newest row of this event at ANY age, so "when did it last
        #: happen" is answered for an event with nothing in the window.
        "newest_ts": newest,
        "newest_age_s": age,
        "scanned": scanned,
        "capped": capped,
        "floor_day": floor_day,
    }


def robot_day_of(stamp: str) -> str:
    """A stamp's ROBOT day (`mind.reach_out.robot_day`: 04:00 to 04:00 in the
    robot's zone), the day `state.social.declines` is counted on."""
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    at = _epoch(stamp)
    return "" if at is None else robot_day(at, DEFAULT_TZ)


def counts(store: Any, source: str, events: Sequence[str], days: int, *,
           now: float | None = None, robot_day: bool = False) -> dict[str, Any]:
    """Rows per UTC day for each event, over the last `days` days, today last.

    UTC's day, the one `/api/overview`'s `runs_today` has always meant; the
    answer says so (`day`). `robot_day` counts on the robot's own day instead
    (`robot_day_of`), for a card whose other figure is a writer's robot-day
    count, so one card says one day. An event whose read failed is `null`
    under `events` with its reason under `unread`, never a zero.
    """
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    day_of = robot_day_of if robot_day else _utc_day
    today = _dt.date.fromisoformat(day_of(_dt.datetime.fromtimestamp(
        now, _dt.UTC).isoformat().replace("+00:00", "Z")))
    window = [(today - _dt.timedelta(days=back)).isoformat()
              for back in range(days - 1, -1, -1)]
    out: dict[str, Any] = {}
    unread: dict[str, str] = {}
    for event in events:
        try:
            out[event] = _count_event(store, source, event, window, now, day_of)
        except Exception as exc:  # noqa: BLE001 - a card shows what it can and says the rest
            log.warning("console: %s/%s could not be counted", source, event, exc_info=True)
            out[event] = None
            unread[event] = f"the count could not be read: {type(exc).__name__}"
    return {
        "day": "robot" if robot_day else "utc",
        "days": days,
        "from": window[0],
        "to": window[-1],
        "cap": {"name": "COUNT_SCAN", "value": COUNT_SCAN},
        "events": out,
        "unread": unread,
    }


def read(store: Any, ask: Ask, *, limit: int, now: float | None = None) -> dict[str, Any]:
    """A filtered read: the page, the filter it applied, and what it found
    under which bound. The route's own envelope goes round `rows`."""
    source = ask.sources[0]
    extra: dict[str, Any] = {
        "filter": {"source": source, "event": list(ask.events), "kind": ask.kind,
                   "since": ask.since},
    }
    if ask.kind is not None:
        rows, extra["scan"] = kind_rows(store, source, ask.kind, limit)
    else:
        rows = event_rows(store, source, ask.events, limit)
    if ask.days is not None:
        extra["counts"] = counts(store, source, ask.events, ask.days, now=now)
    return {"rows": _since(rows, ask.since), **extra}


__all__ = [
    "COUNT_PAGE", "COUNT_SCAN", "DAYS_MAX", "EVENTS_MAX", "KIND_SCAN", "NAME_MAX",
    "ORDER", "SOURCES", "Ask", "counts", "event_rows", "kind_rows", "parse", "read",
]

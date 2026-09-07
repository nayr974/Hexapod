"""The mind's history views: the half of the Phase 3 gate that is not a week of
clean nights.

`REWRITE-PLAN.md` section 7: "mood and route behaviour is judged by Ryan from
the console's history views". Task 13 built the console and marked these
"Not yet"; task 23 builds them.

FOUR READ-ONLY READERS, one per page, and they hold the whole of the reading and
the aggregation so that `api.py` stays a route table and the browser stays a
renderer. Nothing here writes, nothing here calls an engine, and nothing needs a
migration: every number comes from `state`, `ledger`, `turns` or `jobs` as they
already are.

WHY THE AGGREGATION IS HERE AND NOT IN THE BROWSER. The affect page's second
half is thirty days at one point per day. Doing that client-side means shipping
thirty days of mood ledger to draw thirty points. The same argument covers the
night page, which reads a whole window's stamps to render one table.

EVERY READ IS FAIL-SOFT. A view that cannot read one of its sections shows the
others and says which is missing; a console page is not worth a 500, and the
gate it serves is Ryan looking at a screen. `missing` on each payload names what
could not be read, so a blank section is never mistaken for a quiet day.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping
from typing import Any

log = logging.getLogger("brain.console.mind")

#: The engines whose `ledger` rows the affect page draws.
AFFECT_SOURCES = ("mood", "soma", "appraiser")
#: `state` rows the affect page reads for "where it stands now".
AFFECT_STATE = ("mind.mood", "mind.soma", "mind.drives", "mind.taste")
#: The route page's ledger sources: the decision, and the intents it minted.
ROUTE_SOURCES = ("route", "intent")
ROUTE_STATE = ("mind.route", "mind.route_intents_durable")

#: How far back the 24-hour half of the affect page looks, and how many rows it
#: will pull to fill it. The cap is a guard, not a window: a busy day writes a
#: mood row every tick and this page is not a log viewer.
RECENT_HOURS = 24
RECENT_CAP = 2000
#: The daily half. One point per service day, from the last row of each day.
DAILY_CAP = 20000

#: `jobs.key` prefixes the night page reads (task 20 Part C added the weekly).
NIGHTLY_PREFIX = "nightly:"
WEEKLY_PREFIX = "weekly:"

#: Migration 0009's vocabulary, so the speech page counts an outcome it knows
#: and ignores anything a later migration adds without being told.
_OUTCOMES = ("spoken", "cut", "cancelled", "silent")


def _rows(store: Any, table: str, **kw: Any) -> list[dict[str, Any]]:
    try:
        return list(store.query(table, **kw))
    except Exception:  # noqa: BLE001 - a page shows what it can and says the rest
        log.warning("console: %s could not be read for a mind view", table, exc_info=True)
        return []


def _state(store: Any, key: str) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        return None
    payload = (row or {}).get("json")
    return payload if isinstance(payload, dict) else None


def _epoch(value: Any) -> float | None:
    """Seconds from an ISO string or a number. None when it is neither."""
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _day_of(value: Any) -> str:
    ts = _epoch(value)
    if ts is None:
        return ""
    return _dt.datetime.fromtimestamp(ts, _dt.UTC).date().isoformat()


# --------------------------------------------------------------- 1. affect


def affect(store: Any, *, days: int = 30) -> dict[str, Any]:
    """Mood, soma and drives over time, with what moved them marked.

    Two resolutions, because they answer different questions: the last 24 hours
    at the engines' own cadence says what today felt like, and the last `days`
    at one point per service day says whether that is a trend or a Tuesday.
    """
    missing: list[str] = []
    now = _dt.datetime.now(_dt.UTC).timestamp()

    rows = _rows(store, "ledger", where={"source": list(AFFECT_SOURCES)},
                 order="id desc", limit=DAILY_CAP)
    if not rows:
        missing.append("ledger")

    recent: list[dict[str, Any]] = []
    per_day: dict[str, dict[str, Any]] = {}
    marks: list[dict[str, Any]] = []
    cutoff = now - RECENT_HOURS * 3600
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        ts = _epoch(payload.get("ts") or row.get("ts"))
        if ts is None:
            continue
        point = {
            "ts": ts,
            "at": row.get("ts"),
            "source": row.get("source"),
            "v": payload.get("v"),
            "a": payload.get("a"),
            "label": payload.get("label"),
            "bored": payload.get("bored"),
            "drives": payload.get("drives"),
        }
        if ts >= cutoff and len(recent) < RECENT_CAP:
            recent.append(point)
        day = _day_of(payload.get("ts") or row.get("ts"))
        # rows arrive newest first, so the first one seen for a day is its last
        if day and day not in per_day:
            per_day[day] = point
        # what MOVED it: the events worth a mark on the line
        event = payload.get("event")
        if event in ("day_offset", "nudge", "rest_beat", "doze", "wake"):
            marks.append({"ts": ts, "at": row.get("ts"), "event": event,
                          "reason": payload.get("reason") or payload.get("why"),
                          "source": row.get("source")})

    horizon = (_dt.datetime.fromtimestamp(now, _dt.UTC).date()
               - _dt.timedelta(days=days)).isoformat()
    daily = [per_day[d] for d in sorted(per_day) if d >= horizon]
    recent.reverse()
    marks = sorted(marks, key=lambda m: m["ts"])[-200:]

    state = {key: _state(store, key) for key in AFFECT_STATE}
    for key, value in state.items():
        if value is None:
            missing.append(key)

    return {
        "view": "affect",
        "days": days,
        "recent_hours": RECENT_HOURS,
        "recent": recent,
        "daily": daily,
        "marks": marks,
        "now": state,
        "missing": missing,
    }


# ------------------------------------------------------- 2. route and intents


def route(store: Any, *, since: str | None = None, limit: int = 200) -> dict[str, Any]:
    """What the robot decided to do and why, each row linked to its turn.

    `docs/rules/mind-inner-voice.md` names the fields a route decision records:
    the floor score, the route pressure and the identity gates. They are carried
    through verbatim rather than renamed, so a reader can match a row here to a
    line in the rules.
    """
    missing: list[str] = []
    where: dict[str, Any] = {"source": list(ROUTE_SOURCES)}
    if since:
        where["ts"] = {">=": since}
    rows = _rows(store, "ledger", where=where, order="id desc", limit=limit)
    if not rows:
        missing.append("ledger")

    decisions: list[dict[str, Any]] = []
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        decisions.append({
            "id": row.get("id"),
            "at": row.get("ts"),
            "source": row.get("source"),
            "event": payload.get("event"),
            "decision": payload.get("decision") or payload.get("channel"),
            "why": payload.get("why") or payload.get("reason") or payload.get("impulse"),
            "drive": payload.get("drive"),
            "salience": payload.get("salience"),
            # the three the rules name, carried under their own names
            "floor": payload.get("floor") or payload.get("floor_score"),
            "pressure": payload.get("pressure") or payload.get("route_pressure"),
            "gates": payload.get("gates") or payload.get("identity_gates"),
            # the link to the turn, when the row carries one
            "run_id": payload.get("run_id"),
            "session_id": payload.get("session_id"),
            "speaker": payload.get("speaker"),
            "intent": payload.get("intent"),
        })

    state = {key: _state(store, key) for key in ROUTE_STATE}
    for key, value in state.items():
        if value is None:
            missing.append(key)

    durable = (state.get("mind.route_intents_durable") or {}).get("rows") or []
    intents = {
        "open": [r for r in durable if isinstance(r, Mapping) and r.get("status") == "open"],
        "resolved": [r for r in durable if isinstance(r, Mapping)
                     and r.get("status") == "resolved"],
        "expired": [r for r in durable if isinstance(r, Mapping)
                    and r.get("status") == "expired"],
    }
    return {
        "view": "route",
        "count": len(decisions),
        "limit": limit,
        "decisions": decisions,
        "intents": intents,
        "now": state,
        "missing": missing,
    }


# ---------------------------------------------------------------- 3. nights


def night(store: Any, *, date: str | None = None) -> dict[str, Any]:
    """One target date: the window, the digest, and the day it describes.

    The window table is task 18 F.2's: faculty, start, end, ms, calls, tokens,
    outcome, gaps. It is read from the `jobs` stamps rather than from a log,
    because the stamps are what actually decides whether a faculty runs again.
    """
    day = date or _dt.datetime.now(_dt.UTC).date().isoformat()
    missing: list[str] = []

    stamps = _rows(store, "jobs", order="key asc", limit=2000)
    faculties: list[dict[str, Any]] = []
    weekly: list[dict[str, Any]] = []
    for row in stamps:
        key = str(row.get("key") or "")
        detail = (row.get("after_guards") if isinstance(row.get("after_guards"), Mapping)
                  else {}) or {}
        entry = {
            "faculty": detail.get("faculty") or key.split(":", 1)[-1].split("@", 1)[0],
            "key": key,
            "status": row.get("last_status"),
            "start": row.get("last_start"),
            "end": row.get("last_end"),
            "ms": detail.get("ms"),
            "calls": detail.get("calls"),
            "tokens": detail.get("tokens"),
            "outcome": detail.get("outcome"),
            "gaps": detail.get("gaps"),
            "deps": detail.get("deps"),
        }
        if key.startswith(NIGHTLY_PREFIX) and key.endswith(f"@{day}"):
            faculties.append(entry)
        elif key.startswith(WEEKLY_PREFIX):
            # a weekly stamp belongs on the page of every date in its week
            sunday = key.rsplit("@", 1)[-1]
            entry["week_ending"] = sunday
            if _in_week(day, sunday):
                weekly.append(entry)
    if not faculties:
        missing.append("nightly stamps")

    digest = _state(store, "mind.becoming") or {}
    if not digest:
        missing.append("mind.becoming")
    daily = _state(store, "mind.daily_digest") or {}
    if not daily:
        missing.append("mind.daily_digest")

    return {
        "view": "night",
        "date": day,
        "faculties": sorted(faculties, key=lambda f: str(f.get("start") or "")),
        "weekly": weekly,
        # the digest's eight fields verbatim -- not renamed, not reordered
        "digest": digest.get("digest") if isinstance(digest.get("digest"), Mapping) else digest,
        "daily_digest": daily,
        "speech": (daily.get("rows") or {}).get("speech") or [],
        "missing": missing,
    }


def _in_week(day: str, sunday: str) -> bool:
    """Is `day` inside the week ending on `sunday`? Monday..Sunday inclusive."""
    try:
        d = _dt.date.fromisoformat(day)
        s = _dt.date.fromisoformat(sunday)
    except ValueError:
        return False
    return 0 <= (s - d).days <= 6


# ------------------------------------------------------------ 4. a day's speech


def speech(store: Any, *, date: str | None = None) -> dict[str, Any]:
    """Every assistant turn of one day with what became of its audio.

    Migration 0009's three columns beside the text, grouped by session, so Ryan
    can see what the robot said and what was actually heard. The marks are
    becoming's: a cancelled reply marked as such, a cut one with how much was
    heard, a spoken one unmarked.
    """
    day = date or _dt.datetime.now(_dt.UTC).date().isoformat()
    missing: list[str] = []

    rows = _rows(store, "turns", order="id desc", limit=4000)
    if not rows:
        missing.append("turns")

    sessions: dict[str, dict[str, Any]] = {}
    for row in reversed(rows):
        if _day_of(row.get("ts")) != day:
            continue
        session = str(row.get("session_id") or "?")
        bucket = sessions.setdefault(session, {
            "session_id": session, "turns": [],
            "attempted": 0, "heard": 0,
            "spoken": 0, "cut": 0, "cancelled": 0, "silent": 0,
        })
        outcome = row.get("speech_outcome")
        entry = {
            "id": row.get("id"),
            "at": row.get("ts"),
            "role": row.get("role"),
            "speaker": row.get("speaker"),
            "text": row.get("text"),
            "speech_outcome": outcome,
            "spoken_ms": row.get("spoken_ms"),
            "chunks": row.get("chunks"),
            "mark": _mark(row),
        }
        bucket["turns"].append(entry)
        if row.get("role") == "assistant" and outcome in _OUTCOMES:
            # `heard` is derived and `spoken` is an outcome name: keeping them
            # separate keys is the whole point, since a page that adds a spoken
            # reply into both reports more heard than were ever attempted.
            if outcome != "silent":
                bucket["attempted"] += 1
            if outcome in ("spoken", "cut"):
                bucket["heard"] += 1
            bucket[outcome] += 1

    ordered = [sessions[k] for k in sorted(sessions)]
    return {
        "view": "speech",
        "date": day,
        "sessions": ordered,
        "totals": {
            "attempted": sum(s["attempted"] for s in ordered),
            "heard": sum(s["heard"] for s in ordered),
            "spoken": sum(s["spoken"] for s in ordered),
            "cut": sum(s["cut"] for s in ordered),
            "cancelled": sum(s["cancelled"] for s in ordered),
            "silent": sum(s["silent"] for s in ordered),
        },
        "missing": missing,
    }


def _mark(row: Mapping[str, Any]) -> str:
    """becoming's corpus mark, so the console and the digest agree.

    Imported rather than re-implemented where the mind package is importable;
    the fallback keeps the console working on a box that has only the brain.
    """
    try:
        from mind.becoming import speech_mark

        return speech_mark(row)
    except Exception:  # noqa: BLE001 - the console must not need the mind package
        outcome = row.get("speech_outcome")
        if outcome in (None, "", "spoken"):
            return ""
        return f" [{outcome}]"


__all__ = ["affect", "night", "route", "speech"]

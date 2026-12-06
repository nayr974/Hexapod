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
import json as _json
import logging
from collections.abc import Mapping
from typing import Any

from mind.relief import EVENT_MADE
from mind.route import DURABLE_MEMBER
from mind.route import DURABLE_STATE as DURABLE_INTENT_STATE

from mind import mood as _mood

from ..mind_loop.presence import WAKE_EVENT
from ..row_keys import (
    BODY_SPEAKER_EVENT,
    BODY_SPEAKER_PLAYED_S,
    PLAYED_MS_PI,
    SOMA_TICK_EVENT,
    SPEECH_CHUNKS,
    SPEECH_OUTCOME,
    SPEECH_SPOKEN_MS,
    TURN_SUPERSEDED_BY,
)
from ..social.rows import SOURCE as MADE_SOURCE
from ..turn import why as _why
from ..turn.played import played_ms as _played_ms

log = logging.getLogger("brain.console.mind")

#: The engines whose `ledger` rows the affect page draws.
AFFECT_SOURCES = ("mood", "soma", "appraiser")
#: `state` rows the affect page reads for "where it stands now".
AFFECT_STATE = ("mind.mood", "mind.soma", "mind.drives", "mind.taste")
#: The route page's ledger sources: the decision, and the intents it minted.
ROUTE_SOURCES = ("route", "intent")
#: 318: `mind.activity` joins them -- what the robot is DOING when nobody is
#: talking to it is the same question this page answers for what it decided,
#: and the row is the picker's own (`mind_loop/activities.py:STATE`). It
#: arrives under `now`, like the other two, so the page gains a reading and no
#: new route. Absent until the first activity starts, which this view reports
#: as `missing` rather than as an empty activity.
ROUTE_STATE = ("mind.route", DURABLE_INTENT_STATE, "mind.activity")
#: 354: what the robot MADE when it was restless (`mind.made`, one ledger row
#: per piece, written by `activities.Activities._make` under the social
#: source). Shown on the same page as what it is doing, newest first, read
#: through the ledger's `(source, event)` expression index and bounded.
MADE_LIMIT = 20
#: The keys the page serves from a `mind.made` row -- every one the writer's
#: (`mind.relief.made_row`), held so by `test_console_mind_views.py`.
MADE_FIELDS = ("text", "topic", "why")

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

#: Task 30 Part B.2: where a turn that produced no run is recorded. The names
#: are imported rather than re-spelled, so the page and the writer cannot drift
#: (`brain/turn/why.py`).
NULL_RUN_SOURCE = _why.LEDGER_SOURCE
NULL_RUN_EVENT = _why.NULL_RUN_EVENT
#: TASK 135 PART B, RE-SEAMED 2026-10-03. Which events of `source='gateway'`
#: carry a playback figure this page can use.
#:
#: **`body.speaker` IS THE SOURCE NOW, NOT `turn_marks`.** The field was on
#: the per-reply `turn_marks` row and that row is written when the gateway
#: stops sending -- 1.5 to 2.0 s BEFORE the Pi's `speaker_report` lands, since
#: the body reports once the device has drained. It was non-null on 0 of 12
#: rows since the 04:42:22Z restart, and this page's column was blank for
#: every reply. `body.speaker` is written FROM that report, after the drain,
#: and carries `run_id`: 12 of 12 complete over the same window.
#:
#: `run_aborted` stays in the pair because it is the one row that still
#: carries `played_ms_pi` and the one case `body.speaker` can miss -- the
#: store write that raises while the registry holds the figure. It has never
#: carried the key live (0 rows, all-time), so in practice every figure on
#: this page comes from the first event.
#:
#: Both names imported and never re-spelled, for `NULL_RUN_EVENT`'s reason.
PLAYED_EVENTS = (BODY_SPEAKER_EVENT, _why.ABORTED_EVENT)
#: How many of that day's `source='gateway'` rows the speech page reads. The
#: source also carries `turn_marks`, `decode_pacing`, `tool_loop`, `recall`,
#: `run_aborted` and every `body.*` telemetry row (the body's sink wears the
#: same source), and the day is narrowed in SQL (`ts LIKE '<day>%'`, the
#: store's ISO-8601 stamp) rather than in Python, so this is a guard against a
#: page becoming a log viewer and not a window.
#:
#: **IT IS A GUARD AND NOT A WINDOW, AND THIS CAP IS SHARED (2026-10-03).**
#: `body.pose` alone wrote 518 rows in one present hour, so a busy day can
#: reach 8,000 before the day is spent and the oldest rows of it would fall
#: off the read -- the same risk the cap always carried, now shared by the
#: playback join as well as the null-run entries. If a day's column ever goes
#: blank for its earliest replies, this number is the first thing to read.
NULL_RUN_LIMIT = 8000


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
        #: BRIEF 745: soma's per-tick row is a record of the vitals, not a
        #: point on the felt line; it would blank a day's last point.
        if row.get("source") == "soma" and payload.get("event") == SOMA_TICK_EVENT:
            continue
        #: BRIEF 847: a mood move is a record of what pushed, not a point on
        #: the felt line (it carries no `v`); the same reason as 745's.
        if row.get("source") == "mood" and payload.get("event") == _mood.MOVE_EVENT:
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
            #: BRIEF 627: `v`/`a` are the felt mood; its slow and fast layers.
            "v_slow": payload.get("v_slow"),
            "v_fast": payload.get("v_fast"),
            "a_slow": payload.get("a_slow"),
            "a_fast": payload.get("a_fast"),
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
        #: TASK 112 B.5: FOUR OF THE FIVE NAMES HERE HAVE NO WRITER. Censused
        #: against every writer in brain/, mind/ and perception/: only `wake`
        #: exists (`mind_loop/presence.py:96`, `WAKE_EVENT`). `day_offset`,
        #: `nudge`, `rest_beat` and `doze` are names nothing emits, so this list
        #: could only ever have held wakes while looking like it held five kinds
        #: of thing. The rest beats DO exist -- `mind/residents.py:511` admits
        #: them as MOMENTS with `source="rest"`, which is a different row on a
        #: different source and is a card's question, not a rename.
        if event == WAKE_EVENT:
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
    #: BRIEF 629 (4): the mood's three layers, its trend and its live causes,
    #: read off the row AT THIS READ (the fast layer and the traces decayed to
    #: now by the mind's own `decay_fast`; the row is not written).
    mood_now = state.get(AFFECT_STATE[0])
    mood_view = _mood.summary(mood_now, now) if mood_now is not None else None

    return {
        "view": "affect",
        "mood": mood_view,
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
        #: TASK 112 B.5. Censused field by field against the TWO writers this
        #: view reads, in their source and not in a row count:
        #:
        #:   `route`  -> `mind_loop/route_effects.py:475-499`, event `decision`
        #:   `intent` -> `mind/route.py:817-825`, event `bind`
        #:
        #: Four fields had no writer on either and were permanently null, the
        #: headline `decision` among them; the dead alternates (`channel`,
        #: `reason`, `floor_score`, `route_pressure`, `identity_gates`) went with
        #: them, since an `or` chain of names nobody writes reads as thoroughness
        #: and is the opposite.
        decisions.append({
            "id": row.get("id"),
            "at": row.get("ts"),
            "source": row.get("source"),
            "event": payload.get("event"),
            #: WAS `decision` or `channel`, neither of which any writer emits.
            #: The decision's substance is the lane it acted on, with the tier
            #: it chose and what the appraiser had suggested -- all three are the
            #: writer's own keys.
            "lane": payload.get("lane"),
            "tier": payload.get("tier"),
            "suggest": payload.get("suggest"),
            "why": payload.get("why") or payload.get("impulse"),
            "drive": payload.get("drive"),
            "salience": payload.get("salience"),
            "pressure": payload.get("pressure"),
            "gates": payload.get("gates"),
            #: The `intent` source's two, which DO have a writer (`bind`).
            "speaker": payload.get("speaker"),
            "intent": payload.get("intent"),
            #: What the decision actually did. The nearest thing to a turn link
            #: this row has: `run_id` and `session_id` were read here and are
            #: written by neither source.
            "effects": payload.get("effects"),
        })

    state = {key: _state(store, key) for key in ROUTE_STATE}
    for key, value in state.items():
        if value is None:
            missing.append(key)

    #: BRIEF 269 STEP 1: `DURABLE_MEMBER`, not a literal. This read asked for
    #: `rows`; `mind/route.py` and `mind/intentions.py` both write `intents`,
    #: so all three tables below rendered empty against a row holding ten.
    #: 354: the pieces it made. An empty list is a robot that has made
    #: nothing yet, not a section that could not be read.
    made = []
    for row in _rows(store, "ledger", where={"source": MADE_SOURCE, "event": EVENT_MADE},
                     order="id desc", limit=MADE_LIMIT):
        payload = row.get("json")
        if isinstance(payload, Mapping):
            made.append({"at": row.get("ts"),
                         **{k: payload.get(k) for k in MADE_FIELDS}})

    durable = (state.get(DURABLE_INTENT_STATE) or {}).get(DURABLE_MEMBER) or []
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
        #: 269 STEP 4: a bounded ledger read; `limit` is the bound and
        #: the store has no COUNT, so the population is unknown.
        "returned": len(decisions),
        "total": None,
        "limit": limit,
        "decisions": decisions,
        "intents": intents,
        "made": made,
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


def reply_counts(outcome: Any) -> tuple[bool, bool]:
    """`(attempted, heard)` for one assistant turn's `speech_outcome`.

    BRIEF 649 SLICE 2: the rule `speech` below has always applied, as ONE
    expression, because `/api/overview` now serves the day's replies heard
    out of attempted to the map and a second spelling of "heard" would let the
    map and the Speech page disagree. A reply was ATTEMPTED unless it was
    `silent`; it was HEARD when its audio reached the room at all (`spoken`,
    or `cut` part-way). Anything outside migration 0009's vocabulary -- a
    turn that never reached the voice gateway is NULL -- is neither.
    """
    if outcome not in _OUTCOMES:
        return False, False
    return outcome != "silent", outcome in ("spoken", "cut")


def speech(store: Any, *, date: str | None = None,
           session: str | None = None) -> dict[str, Any]:
    """Every assistant turn of one day with what became of its audio, and
    every turn of it that never became a run, with the gate that said so.

    Migration 0009's three columns beside the text, grouped by session, so Ryan
    can see what the robot said and what was actually heard. The marks are
    becoming's: a cancelled reply marked as such, a cut one with how much was
    heard, a spoken one unmarked.

    Task 30 Part B.2 adds the other half of a day's speech: the turns that
    produced no run at all. They have no `turns` row to read -- a gate drop is
    "no run, nothing persisted" (`engine.py:239`) -- so they come from the
    `turn_null_run` ledger rows of `brain/turn/why.py`, and every row on the
    page now carries `gate` and `reason`: null on a turn that ran, and the
    deciding gate's own name and reason string on one that did not. Results 28
    found 91 such turns in a day and no way to see any of them; a view of a
    day's speech that shows only the turns that made it is a view of the day
    the robot had, not the day Ryan had.

    The transcript itself is not shown for those turns, because it was never
    stored: the `turn_null_run` row carries its characters and words, which is
    what the drop left behind.

    TASK 135 PART B adds a PLAYED column BESIDE `speech_outcome`, which is the
    one reader of the Pi's playback figure in the tree. The column answers the
    question the outcome cannot: `cut` says the audio stopped and says nothing
    about how much of it the room heard, and `spoken_ms` is the gateway's own
    count. This is the Pi's. A **blank** cell is "the body reported no playback
    for that run", which is not the same as a zero and is rendered differently
    for that reason -- results 118 8.5 is the whole argument.

    TASK 188: `session` SCOPES THE PAGE. `None` is every session -- the
    console's explicit `?session=all` -- and a session id is only that one.
    The route's default is the conversational session, because this view
    carries the turns' own text and a day's grouping put the inner life's
    replies on the page beside Ryan's by default.

    THE FIGURE COMES OFF `body.speaker`, JOINED BY `run_id` (2026-10-03). Part
    B read it off the turn's own `turn_marks` row, which is written 1.5 to
    2.0 s before the `speaker_report` the figure is made of, so the column was
    blank on every reply (non-null on 0 of 12 rows). `_played_by_run` carries
    the measurement and the re-seam; the page entry keeps the key it always
    had, so the browser's cell is unchanged.
    """
    day = date or _dt.datetime.now(_dt.UTC).date().isoformat()
    missing: list[str] = []

    #: Scoped at the QUERY and not after it, so the 4,000-row window is
    #: 4,000 turns OF THE SESSION ASKED FOR rather than 4,000 of any session
    #: of which a handful might be this one.
    rows = _rows(store, "turns", where=None if session is None else {"session_id": session},
                 order="id desc", limit=4000)
    if not rows:
        missing.append("turns")

    # ONE read of the day's `source='gateway'` rows for both consumers below.
    # The limit is a guard against a log viewer, not a window (NULL_RUN_LIMIT),
    # and reading it twice would halve the day this page can show.
    gateway = _gateway_rows(store, day)
    played = _played_by_run(gateway)

    sessions: dict[str, dict[str, Any]] = {}

    def bucket_for(sid: str) -> dict[str, Any]:
        return sessions.setdefault(sid, {
            "session_id": sid, "turns": [],
            "attempted": 0, "heard": 0,
            "spoken": 0, "cut": 0, "cancelled": 0, "silent": 0,
            "no_run": 0,
        })

    for row in reversed(rows):
        if _day_of(row.get("ts")) != day:
            continue
        sid = str(row.get("session_id") or "?")
        bucket = bucket_for(sid)
        outcome = row.get(SPEECH_OUTCOME)
        entry = {
            "id": row.get("id"),
            "at": row.get("ts"),
            "role": row.get("role"),
            "speaker": row.get("speaker"),
            "text": row.get("text"),
            "speech_outcome": outcome,
            "spoken_ms": row.get(SPEECH_SPOKEN_MS),
            "chunks": row.get(SPEECH_CHUNKS),
            # TASK 135 PART B. `None` when no row of this day carries a
            # playback figure for this turn's run -- an older body, a run that
            # never spoke, or no `speaker_report` at all. Present and null on
            # every entry, so the page never branches on a row's vintage. The
            # join is by `run_id` against `body.speaker` and has been since
            # 2026-10-03; the KEY on the entry is unchanged, which is why the
            # browser's cell needed no edit.
            PLAYED_MS_PI: played.get(str(row.get("run_id") or "")),
            "mark": _mark(row),
            #: BRIEF 687: the row that replaced a line he talked past, or None.
            "superseded_by": row.get(TURN_SUPERSEDED_BY),
            # A turn with a `turns` row is a turn that ran; the two fields are
            # present and null, so the page never has to ask whether a row is
            # the old shape or the new one.
            "gate": None,
            "reason": None,
        }
        bucket["turns"].append(entry)
        if row.get("role") == "assistant" and outcome in _OUTCOMES:
            # `heard` is derived and `spoken` is an outcome name: keeping them
            # separate keys is the whole point, since a page that adds a spoken
            # reply into both reports more heard than were ever attempted.
            attempted, heard = reply_counts(outcome)
            bucket["attempted"] += attempted
            bucket["heard"] += heard
            bucket[outcome] += 1

    for entry, sid in _null_run_entries(gateway, day):
        if session is not None and sid != session:
            continue
        bucket = bucket_for(sid)
        bucket["turns"].append(entry)
        bucket["no_run"] += 1

    ordered = [sessions[k] for k in sorted(sessions)]
    for bucket in ordered:
        # The two sources are each in order; merged they are not.
        bucket["turns"].sort(key=lambda t: (_epoch(t.get("at")) or 0.0, t.get("id") or 0))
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
            "no_run": sum(s["no_run"] for s in ordered),
        },
        "missing": missing,
    }


def _gateway_rows(store: Any, day: str) -> list[dict[str, Any]]:
    """One day's `source='gateway'` ledger rows, newest first.

    TASK 135 PART B split this out of `_null_run_entries`: two consumers now
    read the same rows (the null-run entries and the playback figure) and a
    page that ran the query twice would be reading 8,000 rows to serve 4,000
    of the day each time, which is the cap becoming a window.

    Read under `source='gateway'`, which also carries `turn_marks`,
    `decode_pacing`, `run_aborted` and the `body.*` telemetry rows -- the
    body's sink wears the same source (`brain/body/telemetry.py:LEDGER_SOURCE`),
    which is why `_played_by_run` could move to `body.speaker` without a
    second query. The event is filtered by the CALLER rather than in the query
    -- `Store.query` matches columns and the discriminator lives inside `json`
    (`docs/contracts/store.md`).
    """
    return _rows(store, "ledger",
                 where={"source": NULL_RUN_SOURCE, "ts": {"like": f"{day}%"}},
                 order="id desc", limit=NULL_RUN_LIMIT)


def _played_by_run(rows: list[dict[str, Any]]) -> dict[str, float]:
    """run id -> the Pi's playback figure in ms, from the day's gateway rows.

    TASK 135 PART B BUILT THIS OFF `turn_marks` AND IT WAS ALWAYS BLANK. That
    row is written when the gateway stops sending; the `speaker_report` the
    figure comes from lands **1.5 to 2.0 s later**, once the Pi's device has
    drained (`r97fd202e8351`: row 11:10:07.288Z, frame 11:10:08.821Z). So
    `played_ms_pi` was non-null on 0 of 12 `turn_marks` rows since the
    04:42:22Z restart, and this page's column was a dash for every reply.
    It now reads **`body.speaker`**, which is written FROM that report, after
    the drain, and carries `run_id`: 12 rows, 12 with `played_s`, 12 with
    `run_id` over the same window. Joining by `run_id` is the whole change --
    the map was already keyed that way and `speech` already held the day's
    `source='gateway'` rows, which is where `body.speaker` lives too
    (`brain/body/telemetry.py:LEDGER_SOURCE`).

    TWO AXES, ONE CONVERSION. `body.speaker` carries SECONDS (`played_s`, the
    body's own spelling) and `run_aborted` carries MILLISECONDS
    (`played_ms_pi`). Both go through `turn/played.py:played_ms`, which is the
    one place the x1000 lives, so this page cannot round differently from the
    abort row -- and `played_ms` is also the guard: a bool, a string, a NaN, an
    infinity or a negative reads as an absence rather than as a duration.

    WHY `run_aborted` IS STILL READ. It is the only row that still carries
    `played_ms_pi`, and it is the one case `body.speaker` can miss: the
    registry is written before the row (`telemetry.py`, deliberately), so a
    store write that raised would lose the row and not the figure. It has
    never carried the key live -- **0 rows, all-time** -- so every figure this
    page shows today comes from `body.speaker`; the arm is a backstop and is
    not evidence that the abort ordering works.

    A run can have both rows; the LARGER wins, because they are written at
    different instants and the later report is the one with more of the
    playback in it. `max` and not "the newest row" for the same reason the
    registry keeps the larger: a row written before the body's report landed
    carries `None` and must not overwrite a figure that exists.

    **A `None` ON THE ROW IS NOT RECORDED.** The dict holds only runs that
    were measured, so `played.get(run_id)` answers `None` for "no report"
    whether the row said so explicitly or no row exists -- one absence, not
    two. `0.0` IS recorded, because a report of zero samples is a measurement
    that nothing reached the room and is exactly the reading this field was
    built to tell apart from silence.

    **SELECTED BY KEY NAME.** `run_aborted` carries `heard_text`, Ryan's own
    speech; this reads the event, the run id and one numeric key off the
    payload by name and never the row. CLAUDE.md's rule, and `run_aborted` is
    named in it.
    """
    #: Which key holds the figure on each event, and the factor that puts it
    #: on `played_ms`'s own axis (SECONDS). Keyed by event, so a third carrier
    #: cannot be added by editing one branch and forgetting the other.
    sources = {BODY_SPEAKER_EVENT: (BODY_SPEAKER_PLAYED_S, 1.0),
               _why.ABORTED_EVENT: (PLAYED_MS_PI, 0.001)}
    out: dict[str, float] = {}
    for row in rows:
        payload = row.get("json")
        if not isinstance(payload, Mapping):
            continue
        event = payload.get("event")
        if event not in PLAYED_EVENTS:
            continue
        key_name, to_seconds = sources[event]
        raw = payload.get(key_name)
        #: THE TYPE CHECK IS HERE AND NOT ONLY IN `played_ms`, because the
        #: scale has to be applied BEFORE the validator and arithmetic on
        #: `True` would turn a bool into 1 ms of audio -- a bool is an `int`
        #: in Python and is not a duration. `played_ms` then rejects a NaN, an
        #: infinity and a negative, which survive the multiplication.
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            continue
        value = _played_ms(raw * to_seconds)
        run_id = payload.get("run_id")
        if not run_id or value is None:
            continue
        key = str(run_id)
        known = out.get(key)
        out[key] = value if known is None else max(known, value)
    return out


def _null_run_entries(rows: list[dict[str, Any]],
                      day: str) -> list[tuple[dict[str, Any], str]]:
    """One page row per `turn_null_run` ledger row of `day`, with its session.

    `rows` comes from `_gateway_rows`, newest first, and the event is filtered
    here: the source carries several and the discriminator lives inside `json`.
    """
    out: list[tuple[dict[str, Any], str]] = []
    for row in reversed(rows):
        payload = row.get("json")
        if not isinstance(payload, Mapping) or payload.get("event") != NULL_RUN_EVENT:
            continue
        if _day_of(row.get("ts")) != day:
            continue  # a `ts` the LIKE matched but the day parser reads otherwise
        chars = payload.get("transcript_chars")
        words = payload.get("transcript_words")
        out.append((
            {
                "id": row.get("id"),
                "at": row.get("ts"),
                "role": "user",
                "speaker": payload.get("speaker"),
                # Never stored: a dropped turn persists no `turns` row, so the
                # words themselves are gone and only their count is left.
                "text": None,
                "speech_outcome": None,
                "spoken_ms": None,
                "chunks": None,
                # TASK 135 PART B: structurally absent. A turn that produced
                # no run produced no audio, so there is nothing the body could
                # have played -- and the key is still present and null, so the
                # page has one shape for every row.
                PLAYED_MS_PI: None,
                "superseded_by": None,
                "mark": f" [no run: {payload.get('gate') or '?'}]",
                "gate": payload.get("gate"),
                "reason": payload.get("reason"),
                "transcript_chars": chars,
                "transcript_words": words,
                "n_present": payload.get("n_present"),
                "n_present_fresh": payload.get("n_present_fresh"),
                "turn_marks_id": payload.get("turn_marks_id"),
            },
            str(payload.get("session_id") or "?"),
        ))
    return out


def _mark(row: Mapping[str, Any]) -> str:
    """becoming's corpus mark, so the console and the digest agree.

    Imported rather than re-implemented where the mind package is importable;
    the fallback keeps the console working on a box that has only the brain.
    """
    try:
        from mind.becoming import speech_mark

        return speech_mark(row)
    except Exception:  # noqa: BLE001 - the console must not need the mind package
        outcome = row.get(SPEECH_OUTCOME)
        if outcome in (None, "", "spoken"):
            return ""
        return f" [{outcome}]"



# -------------------------------------------- task 191: the inner life's passes
#
# RYAN-DECISIONS 75, verbatim: "the inner voice should be visible elsewhere in
# the console for review, or maybe in the chat but a minimized by default that
# could be expanded." He chose the chat, so this view is what the conversation
# view merges into his transcript: one entry per PASS, collapsed, carrying the
# pass's own two turns for the expansion and the `mind.inner_life` row's counts
# for the line.
#
# WHY THE PAIRING IS HERE AND NOT IN THE BROWSER, which is this file's standing
# argument and it holds twice over here. The page would otherwise need a second
# fetch of a `route`-source ledger -- gx10-1's `ledger` is 1.6 million rows and
# `source='route'` is the mind loop's whole lane -- and it would have to
# re-derive which rows are passes. That derivation is the part this view exists
# to get right, and it is where I got it wrong first (below).

#: THE EFFECT COUNTS LIVE INSIDE `$.effects`, NOT AT THE TOP LEVEL.
#: `inner_life.py:1099-1101` collapses the whole `counts` dict into that one
#: key, so a reader asking for `$.NOTE` gets a CLEAN ZERO on a row that has
#: one. I made exactly that mistake building this view, and the shape of the
#: mistake is why the vocabulary below is IMPORTED from the writer's own module
#: rather than typed here: `deliver.INNER_LIFE_KINDS` is the set
#: `apply_effects` keys its counts with, and a second copy of it would go stale
#: silently the first time a kind is added.
#:
#: `drops` is NOT in it and must never be read as a count: it is a
#: `dict[reason, n]` (`inner_life.py:862`, `counts["drops"] = drops`), so
#: `sum(effects.values())` over the raw dict would raise or lie. It is carried
#: beside the counts, as a breakdown.
#: BRIEF 443: `wonder_rearmed`, the questions that touched an open row.
EFFECT_COUNT_EXTRAS = ("dropped", "idea_default_moment", "wonder_rearmed")
#: The breakdown key, by name, so the split above is one constant and not a
#: literal in three branches.
EFFECT_DROPS = "drops"

#: Each kind in Ryan's own words, as `personality.md` 4.1 names them: "a
#: feeling (an emotion episode), a note (a moment worth keeping), a reflection
#: or a memory, a question (a curiosity), an idea to bring up later ..., a step
#: on a goal". Singular and plural, because "1 feelings" in a line he reads
#: every day is the kind of small wrongness that makes a view feel like a
#: debug dump. A kind with no entry here renders under its own name, lowered,
#: so a new one appears as ITSELF and is never silently dropped from the line.
EFFECT_WORDS = {
    "NOTE": ("note", "notes"),
    "FEEL": ("feeling", "feelings"),
    "WONDER": ("question", "questions"),
    "IDEA": ("idea", "ideas"),
    "REFLECT": ("reflection", "reflections"),
    "REMEMBER": ("memory", "memories"),
    "GOAL": ("goal step", "goal steps"),
    "RESOLVE": ("answer", "answers"),
    #: BRIEF 380: a scene pass's one thing to say about what he just did.
    "REACT": ("reaction", "reactions"),
    "dropped": ("dropped line", "dropped lines"),
    "idea_default_moment": ("idea with no moment", "ideas with no moment"),
    "wonder_rearmed": ("question re-armed", "questions re-armed"),
}

#: The trigger kinds in words. Keyed on the writer's OWN constants, imported,
#: so a RENAMED trigger is an ImportError here and not a label that quietly
#: falls back to its raw spelling.
#:
#: **WHAT THE IMPORT DOES NOT COVER IS AN ADDED ONE**, and this comment used to
#: claim otherwise. A new `TRIGGER_*` constant in `inner_life.py` is not a name
#: this dict dereferences, so nothing here fails: the spelling simply arrives at
#: `_trigger_phrase` and takes the fallback in silence. The import protects the
#: names this dict ALREADY SPELLS; it cannot protect the ones it does not, and
#: 197 added one that way (below). The closed enumeration is in
#: `test_every_trigger_constant_is_covered_or_deliberately_excluded_task_191`,
#: which reads the constants off the writer rather than from a list anyone
#: types here, and fails on a constant that is neither given a word nor
#: deliberately excluded. **The rendered phrase cannot be that test's
#: instrument and MEMBERSHIP is**: for `conversation_ended` the word and the
#: fallback are the same string either way (measured 2026-10-16), so a missing
#: entry for the busiest trigger of all would be invisible in the output.
#:
#: **`$.trigger` IS NOT A SAFE LABEL ON ITS OWN**, which is why
#: `_is_pass` below is a positive predicate and not a trigger test. Measured
#: on gx10-1's store, 2026-10-16: all 33 rows carrying
#: `trigger='quiet_pressure'` are `_cap_cleared` bookkeeping, which UNTIL 197
#: (2026-10-16) filed its row as a hardcoded
#: `Trigger(TRIGGER_QUIET, "the cap cleared", "")` -- and 0 of the 76 passes
#: carry it. A view that labelled by trigger alone would print "quiet stretch"
#: for a cap clearing. It cannot happen here because a cap row is not a pass,
#: and `test_a_capped_row_is_not_rendered_as_a_pass_task_191` is that
#: guarantee.
#:
#: 197 gave the cap clear its OWN name (`TRIGGER_CAP_CLEARED`,
#: `inner_life.py:1028-1029`), and the cut date is 2026-10-16 -- so a series
#: spanning it is SPLIT there: rows written before carry `quiet_pressure` and
#: are still what this view will be asked to render, rows after carry
#: `cap_cleared`. The refusal is structural, no `run_id`, so it holds for both
#: spellings. `cap_cleared` is DELIBERATELY absent from the dict below: a word
#: for it would be a label for a line that cannot be drawn, which is 197's own
#: fault -- the cap wearing a trigger's name -- one layer up. That is the rule
#: for this whole family: a spelling that is EPISODE BOOKKEEPING -- the record
#: of something ending rather than something that can fire -- is excluded and
#: not worded, and the exclusions live in that test as a set of SPELLINGS with
#: a reason each, so one can be named before its constant lands here.
def _trigger_words() -> dict[str, str]:
    """Built at import from `inner_life`'s own constants, never typed."""
    try:
        from ..mind_loop import inner_life as _iv
    except Exception:  # noqa: BLE001 - the console must not need the mind loop
        return {}
    return {
        _iv.TRIGGER_ENDED: "conversation ended",
        _iv.TRIGGER_BRIEFING: "the briefing filled",
        _iv.TRIGGER_QUIET: "a quiet stretch",
        #: TASK 311. One word for both readings behind the trigger, because
        #: the trigger is one: a ripened rhythm deviation and a fresh
        #: prediction surprise are the same event to this faculty -- the day
        #: not going the way it expected. The pass's own frame says WHICH; a
        #: console line that guessed between them from the trigger spelling
        #: alone would be naming a distinction the row does not carry.
        _iv.TRIGGER_EXPECTATION: "the day went differently than expected",
        #: BRIEF 352: perception's arrival wake; the row's `why` says who.
        _iv.TRIGGER_ARRIVAL: "somebody arrived",
        #: BRIEF 457: a `mull` the subconscious handed over.
        _iv.TRIGGER_SUBCONSCIOUS: "something it noticed",
        #: DISABLED since RYAN-DECISIONS 75 and kept because the HISTORY
        #: carries it: 50 of the 76 passes on gx10-1 (2026-10-16) were armed
        #: by it, and they are the ones his conversation view will show most
        #: of. A label that fell back to `scene change` for them would read
        #: like a live trigger rather than a thing that used to happen.
        _iv.TRIGGER_SCENE: "something new in the room",
    }


TRIGGER_WORDS: dict[str, str] = _trigger_words()

#: How many of the session's turns one call reads, and the ceiling on it. The
#: unit is a TURN and not a pass because the turns are what the conversation
#: view is merging; a pass is two of them.
INNER_LIFE_LIMIT = 40
INNER_LIFE_MAX = 400


def _effect_counts(effects: Any) -> tuple[dict[str, int], dict[str, int]]:
    """`($.effects`'s integer counts, its `drops` breakdown)`.

    Everything that is not an integer is refused rather than coerced: a count
    is the one thing this line asserts, and `int("3")` on a payload that
    changed shape would turn a defect into a plausible number.
    """
    counts: dict[str, int] = {}
    drops: dict[str, int] = {}
    if not isinstance(effects, Mapping):
        return counts, drops
    for key, value in effects.items():
        if key == EFFECT_DROPS:
            if isinstance(value, Mapping):
                drops = {str(k): v for k, v in value.items() if isinstance(v, int)}
            continue
        if isinstance(value, bool) or not isinstance(value, int):
            continue
        if value:
            counts[str(key)] = value
    return counts, drops


def _effect_order() -> tuple[str, ...]:
    """The kinds in the order the line reads them, from the WRITER's tuple."""
    try:
        from ..mind_loop import deliver

        kinds = tuple(deliver.INNER_LIFE_KINDS)
    except Exception:  # noqa: BLE001 - the console must not need the mind loop
        kinds = ("NOTE", "FEEL", "WONDER", "IDEA", "REFLECT", "REMEMBER",
                 "GOAL", "RESOLVE")
    return (*kinds, *EFFECT_COUNT_EXTRAS)


def _effect_phrase(counts: Mapping[str, int]) -> str:
    """"1 note, 1 feeling, 1 question", or "no effects".

    The ORDER is the writer's tuple and then the two extras, so the same pass
    reads the same way every time; an unknown key goes last, under its own
    name, because a count nobody has a word for is still a count.
    """
    order = _effect_order()
    keys = [k for k in order if counts.get(k)]
    keys += sorted(k for k in counts if k not in order)
    if not keys:
        #: NOT A BUG AND THE LINE MUST NOT IMPLY ONE. `$.effects` is present on
        #: 225 of 225 rows and non-empty on 30 (gx10-1, 2026-10-16), so most
        #: passes correctly read "no effects": the robot thought and wrote
        #: nothing down. A pass whose row is MISSING is a different fact and
        #: says "not recorded" (`_pass_line`).
        return "no effects"
    parts = []
    for key in keys:
        n = counts[key]
        singular, plural = EFFECT_WORDS.get(key, (key.lower(), key.lower() + "s"))
        parts.append(f"{n} {singular if n == 1 else plural}")
    return ", ".join(parts)


def _trigger_phrase(trigger: Any) -> str:
    """The trigger kind in words; its own spelling, readable, when unknown."""
    key = str(trigger or "").strip()
    if not key:
        return ""
    return TRIGGER_WORDS.get(key, key.replace("_", " "))


def _pass_line(row: Mapping[str, Any] | None, counts: Mapping[str, int]) -> str:
    """The collapsed entry's ONE line.

    "inner life, conversation ended: 1 note, 1 feeling, 1 question" (the
    brief's own example). With no `mind.inner_life` row it says so and names
    nothing: 129 of the 205 `reachy-iv` turn pairs on gx10-1 predate the row
    (2026-10-16 reading: 205 pairs, 76 pass rows), and a view that guessed a
    trigger for those would be inventing the record it is supposed to show.
    """
    if row is None:
        return "inner life · not recorded"
    phrase = _trigger_phrase(row.get("trigger"))
    head = f"inner life, {phrase}" if phrase else "inner life"
    return f"{head}: {_effect_phrase(counts)}"


def _is_pass(row: Mapping[str, Any]) -> bool:
    """Whether a `mind.inner_life` row is a PASS.

    **POSITIVE, and `run_id` is the property.** A row with a `run_id` reached
    the model; `passes_this_hour` uses the same predicate for the same reason
    ("a negative predicate would admit every future row shape that is not a
    cap by default, and default-admit is how this went wrong once already").
    The `capped` clause is a BELT on top of it and not the test: on gx10-1
    149 of 225 rows carry `$.capped` (116 `passes`, 33 `cleared`) and none of
    them carries a `run_id`, so the two agree today -- and if a future row
    ever carried both, this refuses it rather than rendering a refusal as a
    thought.
    """
    return bool(row.get("run_id")) and row.get("capped") is None


def _inner_life_rows_sql(count: int) -> str:
    """The statement, built so a test can read and PLAN it.

    `source` plus `json_extract(json,'$.event')` is migration 0016's
    expression index exactly (`inner_life.py:80`), which is what makes this
    affordable against a 1.6-million-row `ledger`; the `run_id IN (...)` that
    follows is matched against the ~225 rows that narrowing leaves. The run
    ids come from the turns this view has already read, so the set is bounded
    by the turn limit and never by a guessed window -- the fault
    `_rows_since_sql` was fixed for in 189.
    """
    holes = ",".join("?" * count)
    return (
        "SELECT ts, json FROM ledger "
        "WHERE source = ? AND json_extract(json, '$.event') = ? "
        f"AND json_extract(json, '$.run_id') IN ({holes}) "
        "ORDER BY id DESC"
    )


def _inner_life_rows(store: Any, run_ids: list[str]) -> dict[str, dict[str, Any]]:
    """`{run_id: payload}` for those runs' `mind.inner_life` rows.

    Fail-soft like every read in this file: an unreadable ledger means the
    entries say "not recorded", which is the truth about the record rather
    than a 500 on his conversation view.
    """
    if not run_ids:
        return {}
    from ..mind_loop.inner_life import LEDGER_EVENT, LEDGER_SOURCE

    out: dict[str, dict[str, Any]] = {}
    try:
        found = store.read_sql(
            _inner_life_rows_sql(len(run_ids)),
            (LEDGER_SOURCE, LEDGER_EVENT, *run_ids),
        )
    except Exception:  # noqa: BLE001
        log.warning("console: the inner life's ledger rows could not be read",
                    exc_info=True)
        return {}
    for ts, raw in found:
        payload = raw
        if isinstance(payload, str):
            try:
                payload = _json.loads(payload)
            except ValueError:
                continue
        if not isinstance(payload, Mapping) or not _is_pass(payload):
            continue
        run_id = str(payload.get("run_id"))
        #: Newest first out of the query, so the FIRST row for a run wins and
        #: a re-written row cannot be shadowed by its own older version.
        out.setdefault(run_id, {**payload, "row_ts": ts})
    return out


def _shown_since(store: Any, conversation: str | None, limit: int) -> str | None:
    """BRIEF 593: the `ts` of the oldest of the conversation's newest `limit`
    turns -- where the log the page draws beside these chips begins."""
    if not conversation:
        return None
    turns = _rows(store, "turns", where={"session_id": conversation},
                  order="id desc", limit=limit)
    return turns[-1].get("ts") if turns else None


def inner_life(
    store: Any, *, session: str, limit: int = INNER_LIFE_LIMIT,
    conversation: str | None = None,
) -> dict[str, Any]:
    """The inner life's passes for the conversation view, COLLAPSED.

    Task 191 steps 1 and 2. One entry per pass, newest first (`/api/turns`'s
    order, so the page reverses both streams the same way and merges by `ts`),
    each carrying:

    * `line` -- the collapsed form, built from the `mind.inner_life` row's
      counts and never from the turns;
    * `collapsed: true` -- **the default state, decided HERE.** It is a server
      fact so that it can be tested by calling this function, and so that
      "collapsed by default" is not a property of one branch of JavaScript. A
      viewer's own expansions are a `localStorage` convenience in the page and
      are never shared state;
    * `turns` -- the pass's two rows as they are stored, for the expansion.

    `missing` names what could not be read, as every view in this file does.
    `without_row` is the denominator that keeps the view honest: it says how
    many entries have no `mind.inner_life` row behind them, so "no effects"
    (the row says none) is never read as "not recorded" (there is no row).
    """
    capped = max(1, min(int(limit or INNER_LIFE_LIMIT), INNER_LIFE_MAX))
    missing: list[str] = []
    turns = _rows(store, "turns", where={"session_id": session},
                  order="id desc", limit=capped)
    if not turns:
        missing.append("turns")

    #: Grouped by `run_id`, in the order the turns arrive (newest first), so
    #: the pass's place in the merge is its newest turn's. A turn with no
    #: `run_id` cannot be paired and becomes its own one-turn entry rather
    #: than being dropped: on gx10-1 every one of the 205 `reachy-iv` turns
    #: has one, and an entry that silently vanished would be the worse failure
    #: if that ever stopped being true.
    groups: list[tuple[str | None, list[dict[str, Any]]]] = []
    index: dict[str, int] = {}
    for row in turns:
        run_id = row.get("run_id")
        key = str(run_id) if run_id else None
        if key is None:
            groups.append((None, [row]))
            continue
        if key not in index:
            index[key] = len(groups)
            groups.append((key, []))
        groups[index[key]][1].append(row)

    rows = _inner_life_rows(store, list(index))
    since = _shown_since(store, conversation, capped)
    passes: list[dict[str, Any]] = []
    for key, members in groups:
        #: Oldest first INSIDE a pass: the frame line is the `user` row and the
        #: output is the `assistant` row, and the expansion reads them in that
        #: order because that is the order they happened in.
        ordered = sorted(members, key=lambda r: (r.get("id") or 0))
        row = rows.get(key) if key else None
        counts, drops = _effect_counts((row or {}).get("effects"))
        first = ordered[0]
        passes.append({
            "run_id": key,
            #: The entry's place in the merge: the pass's FIRST turn. Its
            #: `mind.inner_life` row is written when the pass ENDS, so
            #: ordering by the row would put a slow pass after turns that
            #: happened while it ran.
            "ts": first.get("ts") or (row or {}).get("row_ts"),
            "state": (row or {}).get("state"),
            "trigger": (row or {}).get("trigger"),
            "why": (row or {}).get("why"),
            "ms": (row or {}).get("ms"),
            "malformed": (row or {}).get("malformed"),
            #: ABSENT, not zero, when there is no row. `{}` would read as "a
            #: pass that produced nothing", which is a different fact and one
            #: this view would have no evidence for.
            "effects": counts if row is not None else None,
            "drops": drops if row is not None else None,
            "line": _pass_line(row, counts),
            #: THE DEFAULT, and the only place it is decided.
            "collapsed": True,
            "turns": ordered,
        })

    return {
        "session": session,
        "count": len(passes),
        #: 269 STEP 4: as the route page above -- a bounded read.
        "returned": len(passes),
        "total": None,
        "limit": capped,
        "turns_read": len(turns),
        "with_row": sum(1 for p in passes if p["effects"] is not None),
        "without_row": sum(1 for p in passes if p["effects"] is None),
        #: The page reads this rather than carrying a second copy of the
        #: vocabulary: 188's rule about the session's name, applied to the
        #: words. A kind added to `INNER_LIFE_KINDS` reaches his line without
        #: a change to the bundle.
        "collapsed": True,
        "passes": passes,
        #: BRIEF 457 (7): the subconscious's stream, oldest first -- what it
        #: noticed (kind, strength, touches, thought). Its own row, read here
        #: so the inner-life panel shows both minds' thinking.
        "subconscious": _subconscious_stream(store, since),
        #: BRIEF 691: the chat log's quiet lines of the same period, the
        #: conversation's only, each naming the turn it is drawn under: the
        #: entries the live tap pushes, built by the same functions.
        "asides": _asides(store, conversation, since),
        "missing": missing,
    }


#: BRIEF 593: the cap on one load's chips. gx10-1 wrote 20-90 entries an hour
#: present, about two thirds of them `nothing`, so this covers a long visit.
NOTICED_MAX = 400
#: The faculty's ledger row (`subconscious.py`'s `LEDGER_SOURCE`,
#: `LEDGER_EVENT`), spelt here so the console needs no mind loop to read it;
#: `test_593` holds them equal.
NOTICED_SOURCE = "appraiser"
NOTICED_EVENT = "subconscious.thought"
NOTICED_NOTHING = "nothing"
#: BRIEF 635: the robot's own spoken line as 622 drew it (`said`). No row
#: carries it and none is drawn; named so the refusal reads as one.
NOTICED_SAID = "said"


def noticed_entry(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """BRIEF 593: one ledger row as the entry the console draws, or None when
    the row is not a drawn entry (another event, or kind `nothing`). The ONE
    shape for the live push (`events.noticed_tap`) and the load. PURE.
    BRIEF 635 (decision 235) withdrew 622's `nothing`: the row is kept, and
    not drawn. Nor is an entry with no thought or no drawn kind (a `said`, a
    blank): its line would read "noticed · said ? · (nothing)", the line he
    saw on a page open from before 622 that the 622 and 634 server fed
    `said` entries. Refused here, no page of any age can draw one."""
    payload = row.get("json")
    if not isinstance(payload, Mapping) or payload.get("event") != NOTICED_EVENT:
        return None
    kind = payload.get("kind")
    if not isinstance(kind, str) or kind in ("", NOTICED_NOTHING, NOTICED_SAID):
        return None
    if not str(payload.get("thought") or "").strip():
        return None
    entry = {"id": row.get("id"), "ts": row.get("ts"), "at": payload.get("at"),
             "kind": payload.get("kind"), "strength": payload.get("strength"),
             "touches": payload.get("touches"), "thought": payload.get("thought"),
             "filed": payload.get("filed")}
    entry["fold"] = fold_key(entry)
    return entry


def fold_key(entry: Mapping[str, Any]) -> str | None:
    """BRIEF 634: what makes two consecutive entries THE SAME THING, so the
    log draws a run of them as one counted line (`onNoticed`, the page's one
    drawing function for the live push and the load). The same kind, and for
    a kind whose line carries its text, the same text with whitespace and
    case normalised: EXACT, no similarity figure (the rows: 2 of 237 adjacent
    same-kind text pairs differ by a word or two, 1 is exact). An entry with
    no kind never folds (None). PURE; drawing only, no row changes."""
    kind = entry.get("kind")
    if not isinstance(kind, str) or not kind:
        return None
    text = " ".join(str(entry.get("thought") or "").split()).casefold()
    return kind + "\x1f" + text


def _asides(store: Any, conversation: str | None, since: str | None) -> list[dict[str, Any]]:
    """BRIEF 691: `asides.asides`, never raising into the view."""
    try:
        from .asides import asides

        return asides(store, conversation=conversation, since=since)
    except Exception:  # noqa: BLE001 - a page shows what it can
        log.warning("console: the chat log's asides could not be read", exc_info=True)
        return []


def _subconscious_stream(store: Any, since: str | None = None) -> list[dict[str, Any]]:
    """BRIEF 593: the chips of the period the log shows, oldest first, read
    from the faculty's own `ledger` rows (one per entry, `Subconscious.apply`)
    and never from `state`'s stream, which `reset_stream` empties. `since` is
    the oldest shown turn's `ts`; with none, the newest 40. BRIEF 635: no
    `said` entry and no `nothing` (`noticed_entry`), as before 622."""
    where: dict[str, Any] = {"source": NOTICED_SOURCE, "event": NOTICED_EVENT}
    if since:
        where["ts"] = {">=": since}
    rows = _rows(store, "ledger", where=where, order="id desc",
                 limit=NOTICED_MAX if since else 40)
    out = [e for e in (noticed_entry(r) for r in rows) if e is not None]
    return out[::-1]


__all__ = ["affect", "inner_life", "night", "route", "speech"]

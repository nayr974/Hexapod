"""The scene, faces, comings and goings, music, and what its tools were used for.

BRIEF 649 SLICE 5, the plan's gaps 7.6 and 7.8
(`docs/tasks/drafts/console-organism-refinement.md`). Five things the console
showed on a deep page, as raw rows, or not at all. One view function per card,
each over `state` rows read by exact key and ledger events read through
`ledger_views`' bounded reads (the existing event index), with one bounded
aggregate over `tool_calls`. No index and no migration here.

**EVERY NAME BELOW IS ITS WRITER'S, READ AT THE WRITER** (the room's and the
events' from `brain/row_keys.py`, the brain's copy of perception's, which
`tools/row_keys_lint.py` holds this file to). What the plan's leads missed:

* **A SCENE EVENT ROW CARRIES THE WORDS; A DESCRIBE'S ROW DOES NOT.**
  `sev_event` is one row per surviving event with its `text`; `sev_call` and
  `gist_call` are one row per engine call and carry lengths and timings only.
  The description itself is on `state.room_now.gist`, which perception
  WITHHOLDS once it is older than its own bound: a missing gist is "none
  fresh enough", not "never described".
* **WHO WAS IN VIEW WHEN IS ON THE LEAVE ROW.** A person's key migrates while
  they are in view (`tr:` to `anon:` to `id:`), so an enter and its leave do
  not share a key and cannot be paired by one. `person.leave` carries
  `present_s`, how long the person it names had been in the room model, so a
  stretch is the leave's stamp less that; who is in view NOW is the roster on
  `state.room_now`, each with its own `present_s`.
* **NO EVENT RECORDS TWO IDS BECOMING ONE.** `person.key_migrated` is one
  key moving along that ladder (its `direction` says which way), and
  `person.identity_resolved` is a face given a name. A merge is a pointer on
  the `entities` row (`merged_into`) with no row of its own.
* **MUSIC'S DAY IS THE ROBOT'S DAY.** `mind/music.py:played` selects a day's
  scrobbles by `daynotes.note_day_bounds` (04:00 to 04:00 local), and this
  module asks it rather than keep a second selection. `state.mind.music`'s
  `day` is the last NIGHT's summary, of the day before.
* **`tool_calls` HAS NO INDEX ON ITS STAMP OR ITS NAME** (one on `run_id`).
  The count per tool and day is a GROUP BY over the newest `TOOL_SCAN` rows by
  id, the table's own order, so the read is bounded by a row cap whatever the
  table holds; a window that runs past the cap is a floor and says so. No
  argument or result is read.

Read-only. A SUMMARY CARD draws counts, labels and ages from these answers.
The pages may show the words (the description, a scene event, a track's
title); a `sentence` here is built from a row's closed words and numbers only.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from ..row_keys import (
    GIST_ACTIVITY,
    GIST_INTERRUPTIBLE,
    GIST_PEOPLE_IN_FRAME,
    GIST_TEXT,
    GIST_TIER,
    MATCH_SCORE,
    PERSON_ENTER,
    PERSON_IDENTITY_RESOLVED,
    PERSON_KEY_MIGRATED,
    PERSON_LEAVE,
    PERSON_MIGRATION_DIRECTION,
    PERSON_MIGRATION_TO_KEY,
    PERSON_MINTED,
    PERSON_REAPPEAR,
    ROOM_DOING,
    ROOM_GIST,
    ROOM_N_PRESENT,
    ROOM_ROSTER,
    ROOM_STATE_KEY,
    ROOM_UNKNOWNS,
    ROSTER_ATTENTIVE,
    ROSTER_IDENTITY,
    ROSTER_IN_VIEW,
    ROSTER_PRESENT_S,
    SEV_ACTOR,
    SEV_CALL,
    SEV_CONFIRMED,
    SEV_DOING,
    SEV_EMITTED,
    SEV_EVENT,
    SEV_INTERVAL,
    SEV_SALIENCE,
    SEV_TEXT,
    SEV_TRIGGER,
    STANDING_STATE_KEY,
    VOCAB_CHANGES_LAST_HOUR,
    VOCAB_SIZE,
    VOCAB_STATE_KEY,
    VOCAB_TIERS,
)
from . import ledger_views
from .domain_views import _epoch, _payload, scan_cap
from .social_views import (
    DAYS_DEFAULT,
    ROWS_DEFAULT,
    _age,
    _events,
    _label,
    _newest_age,
    _now,
    _num,
    _stamp,
    _states,
    _today,
)

log = logging.getLogger(__name__)

# ---- the names, each held equal to its writer's by test ---------------------
#: `tests/contract/test_console_world.py` holds every string below equal to
#: the constant of the module that writes it.

#: `perception/row_keys.py`'s source for every room event and describe row
#: (`perception_views.PERCEPTION_SOURCE`).
PERCEPTION = "perception"
#: `perception/gist.py:ROW_CALL`: one row per scene description call.
GIST_CALL = "gist_call"
SCENE_COUNTED = (SEV_EVENT, SEV_CALL, GIST_CALL)
#: The three rows about an id (`perception/people.py`).
ID_EVENTS = (PERSON_MINTED, PERSON_IDENTITY_RESOLVED, PERSON_KEY_MIGRATED)
#: An arrival, a departure, and a return inside the refractory window.
COMING_EVENTS = (PERSON_ENTER, PERSON_LEAVE, PERSON_REAPPEAR)
#: A leave's own detail (`people.py`: `detail={"present_s": ...}`) and a
#: reappearance's. The leave's shares its spelling with the roster's key and
#: is a different row's field.
LEAVE_PRESENT_S = "present_s"
REAPPEAR_AWAY_S = "away_s"
WAS_KEY = "was_key"

#: `mind/music.py:MUSIC_STATE`, `LEDGER_SOURCE`, and its scrobble row's event.
MUSIC_STATE = "mind.music"
MUSIC_SOURCE = "integration"
SCROBBLE_EVENT = "scrobble"
#: `brain/integrations/base.py:STATE_PREFIX`, and the three integrations'
#: own names (`home_assistant.NAME`, `roon.NAME`, `briefing.NAME`).
INTEGRATION_PREFIX = "integration."
INTEGRATIONS = ("home_assistant", "roon", "briefing")
MUSIC_SERVICE = "roon"

# ---- the bounds --------------------------------------------------------------

#: The per-person strip's width, as the rest ribbon's.
STRIP_HOURS = 24
#: The newest `person.leave` rows read for it. About a hundred a day were
#: written on gx10-1; past this many in a day the strip starts late and says so.
STRIP_ROWS = 600
#: The most people one strip lists, the named first and then the newest.
STRIP_PEOPLE = 24
#: The newest `tool_calls` rows the count per tool and day is taken over.
TOOL_SCAN = 5000

#: One GROUP BY over the newest rows by id. The inner LIMIT is the bound:
#: SQLite does not flatten a LIMITed subquery into an outer query that has a
#: WHERE, so the day and the tool are grouped over at most `TOOL_SCAN` rows.
#: `arguments` and `result` are not selected.
_TOOLS_SQL = (
    "SELECT substr(ts, 1, 10) AS day, name, COUNT(*) AS n, "
    "SUM(CASE WHEN error IS NOT NULL AND error <> '' THEN 1 ELSE 0 END) AS failed, "
    "SUM(ms) AS ms_total, MAX(ms) AS ms_max, MAX(ts) AS newest "
    "FROM (SELECT ts, name, ms, error FROM tool_calls ORDER BY id DESC LIMIT ?) "
    "WHERE ts >= ? GROUP BY day, name ORDER BY day DESC, n DESC, name")
#: How many rows the scan reached and the oldest stamp among them: whether
#: the window's start is still behind the scan.
_TOOLS_SCANNED_SQL = (
    "SELECT COUNT(*), MIN(ts) FROM (SELECT ts FROM tool_calls ORDER BY id DESC LIMIT ?)")


def _room(store: Any, absent: dict[str, str]) -> tuple[dict[str, Any] | None, float | None]:
    """`(state.room_now's payload, its age in seconds)`, or `(None, None)`."""
    row = _states(store, (ROOM_STATE_KEY,), absent).get(ROOM_STATE_KEY)
    if not row:
        absent["room_now"] = absent.get("_table.state", (
            "state room_now has no row yet: perception has not written the room "
            "in this store"))
        return None, None
    body = _payload(row)
    return body, _epoch(body.get("ts"))


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _who(body: Mapping[str, Any]) -> str:
    """The person a room event names, as the page says it: the name perception
    gave, or the roster key (a stranger's `anon:` or a track's `tr:`)."""
    name = body.get("identity")
    if isinstance(name, str) and name.strip():
        return name.strip()
    key = body.get("key")
    return key if isinstance(key, str) and key else "someone"


def _word(value: Any) -> str | None:
    """One of the code's closed phrases as a label: its spaces joined (`no
    change` is `no_change`), or None for anything longer than a phrase."""
    if not isinstance(value, str) or not value.strip():
        return None
    return _label("_".join(value.split()))


def _span(seconds: float) -> str:
    if seconds < 90:
        return f"{seconds:.0f} s"
    if seconds < 5400:
        return f"{seconds / 60:.0f} min"
    return f"{seconds / 3600:.1f} h"


# ---- Perceive: the scene -----------------------------------------------------


def scene(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
          now: float | None = None) -> dict[str, Any]:
    """The scene description and what it is seen doing, the scene events, and
    a count per day of events and describes. The plan's 7.6."""
    now = _now(now)
    absent: dict[str, str] = {}
    room, room_at = _room(store, absent)
    gist = _mapping((room or {}).get(ROOM_GIST))
    doing = _mapping((room or {}).get(ROOM_DOING))
    if room is not None and not gist:
        absent["gist"] = (
            "the room row carries no description: none has been made yet, or the "
            "last is older than perception's own bound and was withheld")
    if room is not None and not doing:
        absent["doing"] = (
            "the room row carries no `doing`: the scene-event detector is not "
            "attached, has not described, or its last reading is past its bound")
    rows = _events(store, (SEV_EVENT,), limit, absent, "events", source=PERCEPTION)
    events = None
    if rows is not None:
        events = []
        for row in rows:
            body = _payload(row)
            actor = _mapping(body.get(SEV_ACTOR))
            clip = _mapping(body.get(SEV_INTERVAL)).get("clip_s")
            events.append({
                "id": row.get("id"), "ts": row.get("ts"),
                "text": str(body.get(SEV_TEXT) or ""),
                "doing": str(body.get(SEV_DOING) or "") or None,
                "actor": actor.get("name") if isinstance(actor.get("name"), str) else None,
                "trigger": _label(body.get(SEV_TRIGGER)),
                #: `emitted` is a field and not a filter: a row is written
                #: for an event that did not pass the floor too.
                "emitted": body.get(SEV_EMITTED) is True,
                "confirmed": body.get(SEV_CONFIRMED) is True,
                "salience": _num(body.get(SEV_SALIENCE)),
                "clip_s": _num(clip),
            })
    counts = ledger_views.counts(store, PERCEPTION, SCENE_COUNTED, days, now=now)
    text = str(gist.get(GIST_TEXT) or "")
    people = gist.get(GIST_PEOPLE_IN_FRAME)
    return {
        "ts": _stamp(now),
        "room_age_s": None if room_at is None else round(max(0.0, now - room_at), 1),
        "gist": None if not gist else {
            "text": text, "chars": len(text),
            #: When the frame it describes was taken, against now.
            "age_s": _age(gist.get("ts"), now),
            "activity": _label(gist.get(GIST_ACTIVITY)),
            "interruptible": _num(gist.get(GIST_INTERRUPTIBLE)),
            "people_in_frame": (people if isinstance(people, int)
                                and not isinstance(people, bool) else None),
            "tier": _label(gist.get(GIST_TIER)),
        },
        "doing": None if not doing else {
            "text": str(doing.get("text") or ""),
            "age_s": _age(doing.get("ts"), now),
            "actor": doing.get("actor") if isinstance(doing.get("actor"), str) else None,
            "confirmed": doing.get("confirmed") is True,
            "class": _label(doing.get("class")),
        },
        "summary": {
            "gist_age_s": _age(gist.get("ts"), now) if gist else None,
            "activity": _label(gist.get(GIST_ACTIVITY)) if gist else None,
            "doing_class": _label(doing.get("class")) if doing else None,
            "events_today": _today(counts, SEV_EVENT),
            "describes_today": _today(counts, SEV_CALL),
            "descriptions_today": _today(counts, GIST_CALL),
            "last_event_age_s": _newest_age(counts, SEV_EVENT),
        },
        "events": events,
        "counts": counts,
        "limit": limit,
        "absent": absent,
    }


# ---- World: what the detector looks for (BRIEF 702b (5)) ---------------------

#: Perception's three tiers, in the order the list is spent
#: (`perception/vocabulary.py:TIERS`).
VOCAB_TIER_NAMES = ("standing", "recent", "trial")


def vocabulary(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
               now: float | None = None) -> dict[str, Any]:
    """`state.perception.objects.vocabulary`: each tier's names with each
    name's evidence and source, the aliases, the list's size and its changes
    in the last hour; and the nightly's `state.mind.objects.standing`.
    `limit` bounds the names shown a tier; `days` is accepted and unused (one
    row, no history)."""
    now = _now(now)
    absent: dict[str, str] = {}
    rows = _states(store, (VOCAB_STATE_KEY, STANDING_STATE_KEY), absent)
    body = _payload(rows[VOCAB_STATE_KEY]) if VOCAB_STATE_KEY in rows else {}
    nightly = _payload(rows[STANDING_STATE_KEY]) if STANDING_STATE_KEY in rows else {}
    if not body:
        absent["vocabulary"] = absent.get("_table.state", (
            "no vocabulary row: perception has not written its tiers (the detector "
            "is the baked YOLO-World graph, or the YOLOE switch has not landed)"))
    tiers = _mapping(body.get(VOCAB_TIERS))
    out_tiers: dict[str, list[dict[str, Any]]] = {}
    for tier in VOCAB_TIER_NAMES:
        names = _mapping(tiers.get(tier))
        listed = []
        for name, raw in sorted(names.items(),
                                key=lambda kv: -(_num(_mapping(kv[1]).get("confirmations")) or 0)):
            ev = _mapping(raw)
            listed.append({"name": str(name), "source": _label(ev.get("source")),
                           "confirmations": _num(ev.get("confirmations")),
                           "named": _num(ev.get("named")),
                           "last_confirmed_age_s": _age(ev.get("last_confirmed"), now),
                           "trial": ev.get("trial") if isinstance(ev.get("trial"), list) else None,
                           "tried": _num(ev.get("tried")), "cost": _num(ev.get("cost")),
                           "aliases": [str(a) for a in ev.get("aliases") or ()]})
        out_tiers[tier] = listed[:limit]
    return {
        "ts": _stamp(now),
        "age_s": _age(body.get("at"), now) if body else None,
        "summary": {
            "size": _num(body.get(VOCAB_SIZE)),
            "changes_last_hour": _num(body.get(VOCAB_CHANGES_LAST_HOUR)),
            **{tier: len(_mapping(tiers.get(tier))) for tier in VOCAB_TIER_NAMES},
        },
        "shares": dict(_mapping(body.get("shares"))),
        "tiers": out_tiers,
        "aliases": {str(k): str(v) for k, v in _mapping(body.get("aliases")).items()},
        "pending_joins": list(body.get("pending_joins") or ()),
        "changes": list(body.get("changes") or ())[-limit:],
        "standing": None if not nightly else {
            "at": nightly.get("at"), "built_for": nightly.get("built_for"),
            "names": len(nightly.get("names") or ()),
            "entered": list(nightly.get("entered") or ()),  # row-keys-lint: ignore
            "left": list(nightly.get("left") or ())},
        "limit": limit,
        "absent": absent,
    }


# ---- Perceive: faces -----------------------------------------------------------

#: Which way a key moved along `tr:` < `anon:` < `id:`
#: (`row_keys.MIGRATION_DIRECTIONS`), as the page says it.
DIRECTION_WORDS = {
    "up": "a step up", "down": "a step DOWN", "lateral": "the same rung",
    "unknown": "a pair it cannot order",
}


def id_sentence(body: Mapping[str, Any]) -> str:
    """One row about an id as a sentence: keys, names, counts and scores."""
    event = body.get("event")
    if event == PERSON_MINTED:
        best = _num(body.get("best_cos"))
        theta = _num(body.get("theta"))
        if best is None:
            why = "it knew no face to compare with"
        else:
            why = f"the closest face it knew scored {best:.2f}" + (
                f" against a bar of {theta:.2f}" if theta is not None else "") + (
                ", and that face was in view at the time"
                if body.get("best_was_live") is True else "")
        return f"A new id was created ({_label(body.get('key'), 64) or '?'}): {why}"
    if event == PERSON_IDENTITY_RESOLVED:
        votes, total = body.get("vote_n"), body.get("vote_total")
        score = _num(body.get(MATCH_SCORE))
        text = (f"{_label(body.get(WAS_KEY), 64) or 'An id'} was recognised as "
                f"{_who(body)}")
        if isinstance(votes, int) and isinstance(total, int) and total:
            text += f" ({votes} of {total} looks agreed"
            text += f", match {score:.2f})" if score is not None else ")"
        return text
    if event == PERSON_KEY_MIGRATED:
        direction = _label(body.get(PERSON_MIGRATION_DIRECTION))
        to_key = _label(body.get(PERSON_MIGRATION_TO_KEY), 64) or _label(body.get("key"), 64)
        return (f"{_label(body.get(WAS_KEY), 64) or 'A key'} became {to_key or '?'}"
                + (f": {DIRECTION_WORDS.get(direction, direction)}" if direction else ""))
    return str(event or "?")


def identities(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
               now: float | None = None) -> dict[str, Any]:
    """Faces in view, and the ids created, recognised and re-keyed, each in a
    sentence and counted per day. The plan's 7.6."""
    now = _now(now)
    absent: dict[str, str] = {}
    room, room_at = _room(store, absent)
    roster = [r for r in ((room or {}).get(ROOM_ROSTER) or ()) if isinstance(r, Mapping)]
    rows = _events(store, ID_EVENTS, limit, absent, "events", source=PERCEPTION)
    events = None
    if rows is not None:
        events = []
        for row in rows:
            body = _payload(row)
            events.append({
                "id": row.get("id"), "ts": row.get("ts"), "event": body.get("event"),
                #: The key the row is about NOW (a retired key is redirected to
                #: its survivor by the writer), which is the person page's.
                "key": body.get("key") if isinstance(body.get("key"), str) else None,
                "direction": _label(body.get(PERSON_MIGRATION_DIRECTION)),
                "sentence": id_sentence(body),
            })
    counts = ledger_views.counts(store, PERCEPTION, ID_EVENTS, days, now=now)
    down = None
    if events is not None:
        today = _dt.datetime.fromtimestamp(now, _dt.UTC).date().isoformat()
        down = sum(1 for e in events if e["direction"] == "down"
                   and str(e["ts"] or "")[:10] == today)
    present = (room or {}).get(ROOM_N_PRESENT)
    unknowns = (room or {}).get(ROOM_UNKNOWNS)
    return {
        "ts": _stamp(now),
        "room_age_s": None if room_at is None else round(max(0.0, now - room_at), 1),
        "summary": {
            "in_view": None if room is None else sum(
                1 for r in roster if r.get(ROSTER_IN_VIEW) is True),
            "present": present if isinstance(present, int) else None,
            "unnamed": unknowns if isinstance(unknowns, int) else None,
            "created_today": _today(counts, PERSON_MINTED),
            "recognised_today": _today(counts, PERSON_IDENTITY_RESOLVED),
            "rekeyed_today": _today(counts, PERSON_KEY_MIGRATED),
            #: Among the rows read: a step DOWN the ladder is the alarm.
            "down_today": down,
            "last_created_age_s": _newest_age(counts, PERSON_MINTED),
        },
        "events": events,
        "counts": counts,
        "limit": limit,
        "absent": absent,
    }


# ---- World: comings and goings -----------------------------------------------


def coming_sentence(body: Mapping[str, Any]) -> str:
    """One arrival, departure or return as a sentence."""
    event = body.get("event")
    who = _who(body)
    if event == PERSON_ENTER:
        return f"{who} arrived"
    if event == PERSON_LEAVE:
        stayed = _num(body.get(LEAVE_PRESENT_S))
        return f"{who} left" + (f" after {_span(stayed)}" if stayed is not None else "")
    if event == PERSON_REAPPEAR:
        away = _num(body.get(REAPPEAR_AWAY_S))
        return f"{who} came back" + (f" after {_span(away)} out of view"
                                     if away is not None else "")
    return str(event or "?")


def _person_of(body: Mapping[str, Any]) -> tuple[str, str, bool]:
    """`(the strip's row for this person, what to call them, named or not)`.
    A name gathers every key the person was seen under; an unnamed key is a
    row of its own."""
    name = body.get(ROSTER_IDENTITY)
    if isinstance(name, str) and name.strip():
        return "name:" + name.strip().lower(), name.strip(), True
    key = body.get("key")
    key = key if isinstance(key, str) and key else "?"
    return "key:" + key, key, False


def strip(leaves: Sequence[Mapping[str, Any]], roster: Sequence[Mapping[str, Any]], *,
          start: float, now: float, room_at: float | None) -> list[dict[str, Any]]:
    """Who was in view when over `[start, now]`, a row a person.

    A closed stretch is one `person.leave` row: it ends at the row's stamp and
    began `present_s` before it. An open stretch is a roster entry of the room
    row (`room_at` its stamp, None when the row is too old to call now): it
    began `present_s` before the room was written and runs to it.
    """
    people: dict[str, dict[str, Any]] = {}

    def put(body: Mapping[str, Any], frm: float, to: float, is_open: bool, key: Any) -> None:
        frm = max(start, frm)
        if to <= frm:
            return
        group, label, named = _person_of(body)
        person = people.setdefault(group, {"who": label, "named": named, "key": None,
                                           "stretches": []})
        person["key"] = key if isinstance(key, str) else person["key"]
        person["stretches"].append({"from": frm, "to": to, "open": is_open})

    for row in leaves:
        at = _epoch(row.get("ts"))
        body = _payload(row)
        stayed = _num(body.get(LEAVE_PRESENT_S))
        if at is None or stayed is None or at < start or at > now:
            continue
        put(body, at - stayed, at, False, body.get("key"))
    if room_at is not None:
        for entry in roster:
            stayed = _num(entry.get(ROSTER_PRESENT_S))
            if stayed is None:
                continue
            put(entry, room_at - stayed, room_at, True, entry.get("key"))
    out = []
    for person in people.values():
        spans = sorted(person["stretches"], key=lambda s: s["from"])
        out.append({
            "who": person["who"], "named": person["named"], "key": person["key"],
            "in_view": any(s["open"] for s in spans),
            "seen_s": round(sum(s["to"] - s["from"] for s in spans), 1),
            "last_ts": _stamp(max(s["to"] for s in spans)),
            "stretches": [{"from_ts": _stamp(s["from"]), "to_ts": _stamp(s["to"]),
                           "s": round(s["to"] - s["from"], 1), "open": s["open"]}
                          for s in spans],
        })
    #: The named first, then whoever was seen last (stamps order as text).
    out.sort(key=lambda p: p["last_ts"], reverse=True)
    return [p for p in out if p["named"]] + [p for p in out if not p["named"]]


def comings(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
            now: float | None = None) -> dict[str, Any]:
    """Arrivals and departures in sentences, a count per day, and who was in
    view when over the last day, a row a person. The plan's 7.6."""
    from ..turn.gates import room_age

    now = _now(now)
    start = now - STRIP_HOURS * 3600.0
    absent: dict[str, str] = {}
    room, room_at = _room(store, absent)
    roster = [r for r in ((room or {}).get(ROOM_ROSTER) or ()) if isinstance(r, Mapping)]
    #: The room row is "now" only inside the gates' own bound on its age.
    fresh = room is not None and room_age(room, now).fresh
    if room is not None and not fresh:
        absent["strip.now"] = (
            "the room row is older than the brain's own bound on it, so nobody is "
            "drawn as in view now")
    rows = _events(store, COMING_EVENTS, limit, absent, "events", source=PERCEPTION)
    events = None
    if rows is not None:
        events = []
        for row in rows:
            body = _payload(row)
            events.append({"id": row.get("id"), "ts": row.get("ts"),
                           "event": body.get("event"),
                           "key": body.get("key") if isinstance(body.get("key"), str) else None,
                           "named": bool(body.get(ROSTER_IDENTITY)),
                           "sentence": coming_sentence(body)})
    leaves = _events(store, (PERSON_LEAVE,), STRIP_ROWS, absent, "strip", source=PERCEPTION)
    scan = scan_cap("STRIP_ROWS", STRIP_ROWS, len(leaves or ()))
    if leaves and scan["capped"]:
        oldest = _epoch(leaves[-1].get("ts"))
        scan["capped"] = oldest is not None and oldest > start
        if scan["capped"]:
            absent["strip.scan"] = (
                f"more than {STRIP_ROWS} departures were written in the last "
                f"{STRIP_HOURS} hours: the strip starts at the oldest of those read")
    people = strip(leaves or (), roster if fresh else (), start=start, now=now,
                   room_at=room_at if fresh else None)
    counts = ledger_views.counts(store, PERCEPTION, COMING_EVENTS, days, now=now)
    present = (room or {}).get(ROOM_N_PRESENT)
    return {
        "ts": _stamp(now),
        "room_age_s": None if room_at is None else round(max(0.0, now - room_at), 1),
        "summary": {
            "present": present if isinstance(present, int) else None,
            "attentive": None if room is None else sum(
                1 for r in roster if r.get(ROSTER_ATTENTIVE) is True),
            "arrivals_today": _today(counts, PERSON_ENTER),
            "departures_today": _today(counts, PERSON_LEAVE),
            "returns_today": _today(counts, PERSON_REAPPEAR),
            "last_arrival_age_s": _newest_age(counts, PERSON_ENTER),
            "last_departure_age_s": _newest_age(counts, PERSON_LEAVE),
            "people_seen": None if leaves is None else len(people),
            "named_seen": None if leaves is None else sum(1 for p in people if p["named"]),
        },
        "events": events,
        "strip": {
            "hours": STRIP_HOURS, "from_ts": _stamp(start), "to_ts": _stamp(now),
            "people": people[:STRIP_PEOPLE], "people_n": len(people), "scan": scan,
        },
        "counts": counts,
        "limit": limit,
        "absent": absent,
    }


# ---- the outside services ------------------------------------------------------


def _services(store: Any, names: Sequence[str], now: float,
              absent: dict[str, str]) -> list[dict[str, Any]]:
    """`state.integration.<name>` for each name, in ONE query: reachable or
    not, since when, and the last error's label (`IntegrationStatus.row`). A
    name with no row has not been probed in this store, which is not "down"."""
    rows = _states(store, [INTEGRATION_PREFIX + name for name in names], absent)
    out = []
    for name in names:
        row = rows.get(INTEGRATION_PREFIX + name)
        if not row:
            absent[INTEGRATION_PREFIX + name] = absent.get("_table.state", (
                f"state {INTEGRATION_PREFIX}{name} has no row yet: this integration "
                "has not been probed in this store (it is not configured, or the "
                "brain has not looked)"))
            out.append({"name": name, "reachable": None, "since_ts": None,
                        "since_age_s": None, "last_error": None, "family": None,
                        "row_age_s": None})
            continue
        body = _payload(row)
        out.append({
            "name": name,
            "reachable": body.get("reachable") if isinstance(body.get("reachable"), bool)
            else None,
            "since_ts": body.get("since") if isinstance(body.get("since"), str) else None,
            "since_age_s": _age(body.get("since"), now),
            #: The writer records an error by its class name alone
            #: (`base.sanitize_error`); cut here all the same.
            "last_error": _label(body.get("last_error"), 80),
            "family": _label(body.get("family")),
            "row_age_s": _age(row.get("updated_at") or row.get("ts"), now),
        })
    return out


# ---- World: music --------------------------------------------------------------


def music(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
          now: float | None = None) -> dict[str, Any]:
    """Playing or not, the last track and when, the day's listening, the last
    night's summary and whether the music service is reachable. The plan's
    7.8."""
    from mind.common import DEFAULT_TZ
    from mind.reach_out import robot_day

    from mind import music as music_mod

    from .overview_views import _Held

    now = _now(now)
    absent: dict[str, str] = {}
    row = _states(store, (MUSIC_STATE,), absent).get(MUSIC_STATE)
    body = _payload(row) if row else {}
    if not row:
        absent[MUSIC_STATE] = absent.get("_table.state", (
            "state mind.music has no row yet: the scrobbler has not read the music "
            "service in this store"))
    #: THE SCROBBLER'S OWN READER on the row already read (`music.playing`):
    #: the newest check read `playing` and names a track.
    playing = music_mod.playing(_Held([row])) if row else None
    last = _mapping(body.get("last"))
    check = _mapping(body.get("last_check"))
    skip = _mapping(body.get("last_skip"))
    night = _mapping(body.get("day"))

    day = robot_day(now, DEFAULT_TZ)
    tracks: list[dict[str, Any]] | None
    try:
        tracks = music_mod.played(store, _dt.date.fromisoformat(day), tz=DEFAULT_TZ,
                                  limit=music_mod.LOG_KEEP)
    except Exception:  # noqa: BLE001 - a list failing leaves the rest
        log.warning("console: the day's scrobbles could not be read", exc_info=True)
        tracks = None
        absent["today"] = "the day's scrobbles could not be read"
    artists = sorted({t["artist"] for t in tracks or () if t.get("artist")})
    services = _services(store, (MUSIC_SERVICE,), now, absent)
    counts = ledger_views.counts(store, MUSIC_SOURCE, (SCROBBLE_EVENT,), days, now=now)

    def track(entry: Mapping[str, Any]) -> dict[str, Any]:
        return {"title": str(entry.get("title") or ""), "artist": str(entry.get("artist") or ""),
                "album": str(entry.get("album") or ""), "at": entry.get("at"),
                "age_s": _age(entry.get("at"), now)}

    def checked(entry: Mapping[str, Any]) -> dict[str, Any] | None:
        """One of the scrobbler's checks: its closed words (`scrobbled`, `no
        change`, `skipped`; `same track`, `unreachable`, ...) as labels."""
        if not entry:
            return None
        return {"state": _label(entry.get("state")), "status": _word(entry.get("status")),
                "reason": _word(entry.get("reason")),
                "zone": str(entry.get("zone") or "") or None,
                "age_s": _age(entry.get("at"), now)}

    return {
        "ts": _stamp(now),
        "playing": None if not row else playing is not None,
        "now": track(last) if playing is not None else None,
        "last": track(last) if last else None,
        "last_check": checked(check),
        "last_skip": checked(skip),
        "today": None if tracks is None else {
            #: The robot's day, 04:00 to 04:00 in the mind's default zone.
            "day": day, "tz": DEFAULT_TZ, "n": len(tracks),
            "capped": len(tracks) >= music_mod.LOG_KEEP,
            "artists": artists,
            #: The newest `limit` of them, newest first.
            "tracks": [track(t) for t in reversed(tracks[-limit:])],
        },
        "night": None if not night else {
            "date": _label(night.get("date")),
            "tracks": night.get("tracks") if isinstance(night.get("tracks"), int) else None,
            "artists": [str(a) for a in (night.get("artists") or ()) if isinstance(a, str)],
        },
        "service": services[0],
        "summary": {
            "playing": None if not row else playing is not None,
            "last_age_s": _age(last.get("at"), now) if last else None,
            "checked_age_s": _age(check.get("at"), now) if check else None,
            "check_status": _word(check.get("status")) if check else None,
            "check_reason": _word(check.get("reason")) if check else None,
            "tracks_today": None if tracks is None else len(tracks),
            "artists_today": None if tracks is None else len(artists),
            "service_reachable": services[0]["reachable"],
        },
        "counts": counts,
        "limit": limit,
        "absent": absent,
    }


# ---- Act: tools ----------------------------------------------------------------


def tools(store: Any, *, limit: int = ROWS_DEFAULT, days: int = DAYS_DEFAULT,
          now: float | None = None) -> dict[str, Any]:
    """Calls and failures per tool and UTC day over the last `days` days, and
    each outside service's state. The plan's 7.8. `limit` bounds the rows of
    the table by tool."""
    now = _now(now)
    absent: dict[str, str] = {}
    today = _dt.datetime.fromtimestamp(now, _dt.UTC).date()
    window = [(today - _dt.timedelta(days=back)).isoformat()
              for back in range(days - 1, -1, -1)]
    by_day: list[dict[str, Any]] | None = None
    scan: dict[str, Any] = scan_cap("TOOL_SCAN", TOOL_SCAN, 0)
    try:
        found = store.read_sql(_TOOLS_SQL, (TOOL_SCAN, window[0]))
        reached = store.read_sql(_TOOLS_SCANNED_SQL, (TOOL_SCAN,))
    except Exception:  # noqa: BLE001 - the counts failing leaves the services
        log.warning("console: tool_calls could not be counted", exc_info=True)
        absent["tools"] = "the `tool_calls` table could not be read"
    else:
        scanned = int(reached[0][0]) if reached else 0
        oldest = str(reached[0][1] or "") if reached else ""
        scan = scan_cap("TOOL_SCAN", TOOL_SCAN, scanned)
        #: The scan was full and its oldest row is still inside the window:
        #: the day it stopped in is a floor and the days before were not
        #: reached. A zero there would say nothing was called.
        scan["capped"] = scanned >= TOOL_SCAN and oldest[:10] >= window[0]
        scan["floor_day"] = oldest[:10] if scan["capped"] else None
        by_day = [{"day": row["day"], "tool": row["name"], "n": int(row["n"]),
                   "failed": int(row["failed"] or 0),
                   "ms_mean": (round(float(row["ms_total"]) / int(row["n"]), 1)
                               if row["ms_total"] is not None else None),
                   "ms_max": row["ms_max"], "newest_ts": row["newest"]}
                  for row in found
                  if not scan["capped"] or str(row["day"]) >= str(scan["floor_day"])]
    per: dict[str, dict[str, Any]] = {}
    for row in by_day or ():
        tool = per.setdefault(row["tool"], {"tool": row["tool"], "n": 0, "failed": 0,
                                           "today": 0, "failed_today": 0, "newest_ts": None,
                                           "by_day": {}})
        tool["n"] += row["n"]
        tool["failed"] += row["failed"]
        tool["by_day"][row["day"]] = row["n"]
        if row["day"] == window[-1]:
            tool["today"], tool["failed_today"] = row["n"], row["failed"]
        tool["newest_ts"] = max(filter(None, (tool["newest_ts"], row["newest_ts"])),
                                default=None)
    table = sorted(per.values(), key=lambda t: (-t["n"], t["tool"]))
    for tool in table:
        tool["newest_age_s"] = _age(tool["newest_ts"], now)
    mine = [row for row in by_day or () if row["day"] == window[-1]]
    services = _services(store, INTEGRATIONS, now, absent)
    probed = [s for s in services if s["reachable"] is not None]
    newest = max((t["newest_ts"] for t in table if t["newest_ts"]), default=None)
    return {
        "ts": _stamp(now),
        "day": "utc", "days": days, "from": window[0], "to": window[-1],
        "summary": {
            "calls_today": None if by_day is None else sum(r["n"] for r in mine),
            "failed_today": None if by_day is None else sum(r["failed"] for r in mine),
            "tools_today": None if by_day is None else len(mine),
            "calls": None if by_day is None else sum(t["n"] for t in table),
            "failed": None if by_day is None else sum(t["failed"] for t in table),
            "last_call_age_s": _age(newest, now),
            "services_up": sum(1 for s in probed if s["reachable"]),
            "services_probed": len(probed),
            "services": len(services),
        },
        "tools": table[:limit],
        "tools_n": len(table),
        "by_day": by_day,
        "scan": scan,
        "services": services,
        "limit": limit,
        "absent": absent,
    }


__all__ = [
    "COMING_EVENTS", "DIRECTION_WORDS", "GIST_CALL", "ID_EVENTS", "INTEGRATIONS",
    "INTEGRATION_PREFIX", "LEAVE_PRESENT_S", "MUSIC_SERVICE", "MUSIC_SOURCE", "MUSIC_STATE",
    "PERCEPTION", "REAPPEAR_AWAY_S", "SCENE_COUNTED", "SCROBBLE_EVENT", "STRIP_HOURS",
    "STRIP_PEOPLE", "STRIP_ROWS", "TOOL_SCAN", "WAS_KEY", "coming_sentence", "comings",
    "id_sentence", "identities", "music", "scene", "strip", "tools",
]

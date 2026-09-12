"""The console's perception views: the room, a person, the fault line.

Task 33 Part C. `REWRITE-PLAN.md` section 7 lists "the console's perception
views" in Phase 4's own list, beside ingest, faces, tracker, persons, the room
model, objects, gaze, render and wakes. Tasks 31 and 32 built everything that
writes; this is what reads it back.

THREE READ-ONLY READERS, ONE PER PAGE, and they hold the whole of the reading
and the aggregation so that `api.py` stays a route table and the browser stays
a renderer. This is `mind_views.py`'s shape, deliberately -- task 23 is the
precedent the brief names -- down to the `missing` list on every payload:

  * `room(store)`    -- the room now: people with names or "not yet
                        introduced", attention, last seen, bearing; objects
                        with bearings; camera health with the dark and frozen
                        counts and the last self-heal.
  * `person(store, key)` -- one person: prototypes banked, enrolled by, first
                        and last seen, wakes delivered.
  * `faults(store)`  -- the perception fault line -- dark, frozen, transport --
                        over the last day.

NOTHING HERE WRITES, nothing calls an engine, nothing needs a migration, and
nothing touches perception: the brain and perception are two processes on two
venvs and the store is the only thing between them (`faces_feed.py`, "WHERE THE
DOCUMENT GOES"). Every number below comes from `state`, `entities`,
`face_prototypes` and `ledger` exactly as tasks 31 and 32 left them.

--------------------------------------------------------------------------
THE THREE THINGS THIS MODULE REFUSES TO DO
--------------------------------------------------------------------------

1. **It never renders an embedding.** `face_prototypes.embedding` is 2048 bytes
   of float32 and migration 0011 is explicit that it is a vector and not a
   picture. The person page carries the bank's *shape* -- twelve slots, which
   are filled, each slot's bucket, quality and seen stamps -- and never the
   bytes. `_prototype_row` is the only place that reads the table and it
   selects by name, so a column added later cannot leak into a response by
   default.

2. **It never promotes a provisional name to a label.** `state.enrolment.
   provisional` holds unconfirmed names heard in conversation; task 32 Part B
   renders one as **"probably Ryan"** and `brain/tools/enrolment.py` owns both
   the prefix and the expiry rule. This module imports `read_provisional` and
   `provisional_label` rather than re-deriving either, so a page cannot show a
   guess as a fact, and an expired guess is not shown at all.

3. **It never infers presence from a row's existence.** `entities` is durable:
   the 121 person rows on this box are every stranger the tracker has ever
   minted, not a room full of people. Who is *here* is `state.room_now.roster`
   and nothing else (`brain/turn/gates.py` reads `n_present` from the same
   row). A person row with no roster entry renders with `in_view: false` and
   its own last-seen stamp, which is the truthful answer to "when did you last
   see them" and not an answer to "who is here".

--------------------------------------------------------------------------
THE VOCABULARY DIFFERENCE, WRITTEN DOWN BECAUSE IT IS A TRAP
--------------------------------------------------------------------------

The brief asks for the fault line "dark, frozen, transport". The store's word
for the third is **`error`**: `ingest_head.CAMERA_ERROR` is `"error"` and that
is what `camera_fault.state` carries on the wire (21 `dark` and 4 `error` rows
on gx10-1 at the time of writing; no `frozen` row has ever been written). This
module reports the count under `transport` **and** names the state that
produced it, so a reader who greps the ledger for the word on the page finds
the rows. `FAULT_STATES` is the map and `api.py` does not carry a second copy.
"""

from __future__ import annotations

import datetime as _dt
import logging
import math
from collections.abc import Mapping
from typing import Any

from ..tools.enrolment import (
    ANON_KEY_PREFIX,
    PROVISIONAL_STATE_KEY,
    provisional_label,
    read_provisional,
)

log = logging.getLogger("brain.console.perception")

#: `state.room_now`, written by `perception.room` (`docs/contracts/store.md`).
ROOM_STATE_KEY = "room_now"

#: `ledger.source` for everything the tick writes. `enrolment_wake` is NOT one
#: of these -- see `WAKE_SOURCES`.
PERCEPTION_SOURCE = "perception"

#: Where the wake rows the person page counts actually live, and why there are
#: two sources rather than one. `wake` and `wake_delivered` are perception's
#: (`perception/tick.py` and `room.py`); **`enrolment_wake` is the BRAIN's**,
#: written by `brain/turn/engine.py:_enrolment_wake_ledger` under
#: `source: gateway`, because `acl.py` settled that "the enrolment row belongs
#: to the brain's own accounting". The brief lists all four together as
#: "perception's rows"; three of them are, one is not, and a reader filtering
#: `source=perception` would find three quarters of the story.
WAKE_SOURCES = ("perception", "gateway")

#: What the fault line counts, under the brief's names. The value is the
#: `camera_fault.state` the store actually carries (`ingest_head`'s four-state
#: vocabulary minus `ok`); the key is what the page calls it.
FAULT_STATES = {"dark": "dark", "frozen": "frozen", "transport": "error"}

#: The self-heal: the one request the tick makes that changes the robot
#: (`perception/tick.py:_publish` step 3, `PERCEPTION_ALLOW_APP_RESTART`).
#: `camera_recovered` is the camera coming back, which may or may not be the
#: restart's doing; both are reported and neither is called the other.
SELF_HEAL_EVENTS = ("app_restart_requested", "app_restart_suppressed")
RECOVERY_EVENT = "camera_recovered"
FAULT_EVENT = "camera_fault"

#: The room events `room.py` puts on the ledger and the room page shows.
ROOM_EVENTS = ("person.enter", "person.leave", "person.reappear",
               "person.identity_resolved", "object.enter", "scene.lighting_change")

#: What a person with no label is called on the page. The brief's words.
UNINTRODUCED = "not yet introduced"

#: The fault line's window. "over the last day" (the brief); bounded so a page
#: is a window and not a log viewer, the same guard `mind_views.RECENT_CAP` is.
DEFAULT_HOURS = 24
MAX_HOURS = 24 * 14
FAULT_CAP = 4000

#: How many rows each page will pull. `entities` holds one row per stranger
#: ever minted (121 on gx10-1 after two days), so the room page orders by
#: `last_seen desc` and takes the top of it rather than the table.
PEOPLE_CAP = 200
OBJECT_CAP = 200
PROTOTYPE_CAP = 5000
WAKE_SCAN = 4000

#: The bank's size. `docs/rules/perception.md` section 5 and migration 0011's
#: `CHECK (prototype_index BETWEEN 0 AND 11)`.
BANK_SLOTS = 12

#: `face_prototypes` columns the person page may render. **`embedding` is not
#: here and must never be**: 2048 bytes of float32 is a vector, not a picture.
PROTOTYPE_FIELDS = ("prototype_index", "bucket", "quality", "first_seen",
                    "last_seen", "ts", "updated_at", "writer")


# ----------------------------------------------------------------- plumbing


def _now() -> float:
    return _dt.datetime.now(_dt.UTC).timestamp()


def _iso(ts: float) -> str:
    return (_dt.datetime.fromtimestamp(ts, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


def _epoch(value: Any) -> float | None:
    """Seconds from an ISO string or a number. None when it is neither."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age_s(value: Any, now: float) -> float | None:
    ts = _epoch(value)
    return None if ts is None else round(max(0.0, now - ts), 3)


def _rows(store: Any, table: str, missing: list[str], **kw: Any) -> list[dict[str, Any]]:
    """`mind_views._rows`: a page shows what it can and names what it cannot."""
    try:
        return [dict(r) for r in store.query(table, **kw)]
    except Exception:  # noqa: BLE001
        log.warning("console: %s could not be read for a perception view",
                    table, exc_info=True)
        if table not in missing:
            missing.append(table)
        return []


def _state(store: Any, key: str, missing: list[str]) -> dict[str, Any] | None:
    try:
        row = store.get("state", key)
    except Exception:  # noqa: BLE001
        missing.append(f"state.{key}")
        return None
    payload = (row or {}).get("json") if isinstance(row, Mapping) else None
    if not isinstance(payload, Mapping):
        missing.append(f"state.{key}")
        return None
    return dict(payload)


def _provisional(store: Any, now: float, missing: list[str]) -> dict[str, dict[str, Any]]:
    """The live unconfirmed names, by pid. Never a label; see the header."""
    try:
        return read_provisional(store, now=now)
    except Exception:  # noqa: BLE001
        missing.append(f"state.{PROVISIONAL_STATE_KEY}")
        return {}


def _pid_of(key: Any, row: Mapping[str, Any] | None = None) -> str | None:
    """The perception pid a row is about.

    `entities.face_person_id` when it is set, else the `anon:<pid>` key's tail
    (rules 5's key grammar, and `tools/enrolment.entity_key`'s inverse). An
    `id:<name>` row with no `face_person_id` has no pid, which is exactly the
    state `id:Ryan` is in on gx10-1 and is reported as None rather than guessed.
    """
    if isinstance(row, Mapping):
        pid = row.get("face_person_id")
        if isinstance(pid, str) and pid:
            return pid
    if isinstance(key, str) and key.startswith(ANON_KEY_PREFIX):
        return key[len(ANON_KEY_PREFIX):] or None
    return None


def _deg(rad: Any) -> float | None:
    if isinstance(rad, bool) or not isinstance(rad, (int, float)):
        return None
    return round(math.degrees(float(rad)), 2)


def _hours(hours: int) -> int:
    return max(1, min(int(hours), MAX_HOURS))


def _since_iso(now: float, hours: int) -> str:
    return _iso(now - hours * 3600.0)


def _ledger(store: Any, missing: list[str], *, sources, since: str | None,
            limit: int) -> list[dict[str, Any]]:
    where: dict[str, Any] = {"source": list(sources) if len(sources) > 1 else sources[0]}
    if since:
        where["ts"] = {">=": since}
    out = []
    for row in _rows(store, "ledger", missing, where=where, order="id desc", limit=limit):
        payload = row.get("json")
        if isinstance(payload, Mapping):
            out.append({"id": row.get("id"), "at": row.get("ts"),
                        "source": row.get("source"), **dict(payload)})
    return out


# ------------------------------------------------------------- 1. the room


def _display(label: Any, pending: Mapping[str, Any] | None) -> tuple[str, bool, str | None]:
    """What the page calls this person: the name, the guess, or the brief's words.

    Returns `(display, introduced, provisional)`. A confirmed label wins over a
    pending guess -- a provisional is by definition about somebody who has no
    label yet -- and the guess is returned under its own key as well as in the
    display string, so a renderer can style it differently without parsing
    English out of a sentence.
    """
    if isinstance(label, str) and label.strip():
        return label.strip(), True, None
    if isinstance(pending, Mapping):
        name = pending.get("name")
        if isinstance(name, str) and name.strip():
            return provisional_label(name.strip()), False, name.strip()
    return UNINTRODUCED, False, None


def _camera(room: Mapping[str, Any] | None, rows: list[dict[str, Any]], *,
            now: float, hours: int) -> dict[str, Any]:
    """Camera health, with the counts and the last self-heal.

    The instantaneous half (`camera_ok`, `camera`, the two fault clocks, the
    frame age) is `state.room_now`'s, straight through: `slot.dark_s` and
    `slot.frozen_s` are **seconds of the current fault**, not counts, and are
    reported under their own names so neither is mistaken for the other. The
    counts are the `camera_fault` ledger rows over the window -- and a fault
    row is written once per `PERCEPTION_FAULT_REPORT_EVERY_S` while the fault
    stands, so `episodes` (a fault whose `since` differs from the last one's)
    is given beside `rows` and is the number a human means by "how many times".
    """
    room = room or {}
    counts = {name: 0 for name in FAULT_STATES}
    episodes = {name: 0 for name in FAULT_STATES}
    seen: dict[str, set] = {name: set() for name in FAULT_STATES}
    last: dict[str, dict[str, Any] | None] = {name: None for name in FAULT_STATES}
    by_state = {state: name for name, state in FAULT_STATES.items()}

    heal: dict[str, Any] | None = None
    recovery: dict[str, Any] | None = None
    for row in rows:  # newest first
        event = row.get("event")
        if event == FAULT_EVENT:
            name = by_state.get(row.get("state"))
            if name is None:
                continue
            counts[name] += 1
            seen[name].add(row.get("since"))
            if last[name] is None:
                last[name] = row
        elif event in SELF_HEAL_EVENTS and heal is None:
            heal = row
        elif event == RECOVERY_EVENT and recovery is None:
            recovery = row
    for name in FAULT_STATES:
        episodes[name] = len(seen[name])

    return {
        "camera_ok": room.get("camera_ok"),
        "camera": room.get("camera"),
        "camera_dark_s": room.get("camera_dark_s"),
        "camera_frozen_s": room.get("camera_frozen_s"),
        "frame_age_s": room.get("frame_age_s"),
        "last_frame_ts": room.get("last_frame_ts"),
        "last_frame_age_s": _age_s(room.get("last_frame_ts"), now),
        "lighting": room.get("lighting"),
        "window_hours": hours,
        "fault_counts": counts,
        "fault_episodes": episodes,
        "fault_states": dict(FAULT_STATES),
        "last_fault": {name: last[name] for name in FAULT_STATES},
        "last_self_heal": heal,
        "last_recovery": recovery,
    }


def room(store: Any, *, now: float | None = None, hours: int = DEFAULT_HOURS,
         people_limit: int = PEOPLE_CAP,
         object_limit: int = OBJECT_CAP) -> dict[str, Any]:
    """The room now: who is here, what is here, and whether the eye is open.

    The live half is `state.room_now` -- one row, written by `perception.room`
    at most every 5 s -- and the durable half is `entities`. They are joined on
    the entity key here rather than in the browser for `mind_views`' reason: a
    join done client-side means shipping two tables to draw one table.
    """
    at = _now() if now is None else float(now)
    hours = _hours(hours)
    missing: list[str] = []

    snapshot = _state(store, ROOM_STATE_KEY, missing)
    pending = _provisional(store, at, missing)

    entity_rows = _rows(store, "entities", missing, where={"kind": "person"},
                        order="last_seen desc", limit=people_limit)
    entities = {r.get("key"): r for r in entity_rows if isinstance(r.get("key"), str)}

    banked: dict[str, int] = {}
    for proto in _rows(store, "face_prototypes", missing, order="person_key asc",
                       limit=PROTOTYPE_CAP):
        person_key = proto.get("person_key")
        if isinstance(person_key, str):
            banked[person_key] = banked.get(person_key, 0) + 1

    roster = list((snapshot or {}).get("roster") or [])
    live = {r.get("key"): r for r in roster if isinstance(r, Mapping)}

    people: list[dict[str, Any]] = []
    for key in list(live) + [k for k in entities if k not in live]:
        entry = live.get(key) or {}
        row = entities.get(key) or {}
        pid = _pid_of(key, row) or entry.get("pid")
        display, introduced, guess = _display(
            row.get("label") or entry.get("identity"),
            pending.get(str(pid)) if pid else None,
        )
        last_seen = row.get("last_seen") or entry.get("last_seen")
        bearing = entry.get("bearing_rad")
        if bearing is None:
            bearing = row.get("yaw")
        people.append({
            "key": key,
            "pid": pid,
            "name": row.get("label") or entry.get("identity"),
            "display": display,
            "introduced": introduced,
            "provisional": guess,
            "enrolled_by": row.get("enrolled_by"),
            "in_view": bool(entry.get("in_view")) if entry else False,
            "on_roster": key in live,
            "status": entry.get("status"),
            "attentive": bool(entry.get("attentive")) if entry else None,
            "last_seen": last_seen,
            "last_seen_age_s": (entry.get("last_seen_age_s")
                                if entry.get("last_seen_age_s") is not None
                                else _age_s(last_seen, at)),
            "present_s": entry.get("present_s"),
            "bearing_rad": bearing,
            "bearing_deg": _deg(bearing),
            "confidence": (entry.get("confidence") if entry
                           else row.get("confidence")),
            "prototypes": banked.get(key, 0),
            "first_seen": row.get("ts"),
            "frame": row.get("frame") or entry.get("frame"),
        })
    people.sort(key=lambda p: (not p["on_roster"], p["last_seen_age_s"] is None,
                               p["last_seen_age_s"] or 0.0))

    # Objects: the durable rows, marked with what the live snapshot still
    # admits. `room_now.objects` carries the persistence the model decided on
    # this tick; `entities` carries every object ever admitted, with its yaw.
    admitted = {o.get("key"): o for o in ((snapshot or {}).get("objects") or [])
                if isinstance(o, Mapping)}
    object_rows = _rows(store, "entities", missing, where={"kind": "object"},
                        order="last_seen desc", limit=object_limit)
    objects: list[dict[str, Any]] = []
    for row in object_rows:
        key = row.get("key")
        live_obj = admitted.get(key) or {}
        bearing = live_obj.get("bearing_rad")
        if bearing is None:
            bearing = row.get("yaw")
        objects.append({
            "key": key,
            "label": row.get("label") or live_obj.get("label"),
            "bearing_rad": bearing,
            "bearing_deg": _deg(bearing),
            "confidence": (live_obj.get("confidence")
                           if live_obj else row.get("confidence")),
            "last_seen": row.get("last_seen"),
            "last_seen_age_s": _age_s(row.get("last_seen"), at),
            "admitted": key in admitted,
            "frame": row.get("frame"),
        })
    for key, live_obj in admitted.items():  # admitted but no row written yet
        if key not in {o["key"] for o in objects}:
            objects.append({
                "key": key, "label": live_obj.get("label"),
                "bearing_rad": live_obj.get("bearing_rad"),
                "bearing_deg": _deg(live_obj.get("bearing_rad")),
                "confidence": live_obj.get("confidence"), "last_seen": None,
                "last_seen_age_s": None, "admitted": True, "frame": None,
            })
    objects.sort(key=lambda o: (not o["admitted"], -(o["confidence"] or 0.0)))

    ledger_rows = _ledger(store, missing, sources=(PERCEPTION_SOURCE,),
                          since=_since_iso(at, hours), limit=FAULT_CAP)
    events = [r for r in ledger_rows if r.get("event") in ROOM_EVENTS][:50]

    return {
        "view": "room",
        "at": _iso(at),
        "room_now": {
            "ts": (snapshot or {}).get("ts"),
            "age_s": _age_s((snapshot or {}).get("ts"), at),
            "n_present": (snapshot or {}).get("n_present"),
            "people": (snapshot or {}).get("people"),
            "unknowns": (snapshot or {}).get("unknowns"),
            "names": list((snapshot or {}).get("names") or []),
            "last_present_ts": (snapshot or {}).get("last_present_ts"),
            "identity_states": (snapshot or {}).get("identity_states") or {},
            "roster_frame": (snapshot or {}).get("roster_frame"),
            "gist": (snapshot or {}).get("gist"),
        },
        "camera": _camera(snapshot, ledger_rows, now=at, hours=hours),
        "people": people,
        "objects": objects,
        "events": events,
        "provisional": {
            pid: {"name": entry.get("name"), "display": provisional_label(
                      str(entry.get("name") or "")),
                  "session_id": entry.get("session_id"),
                  "expires_at": entry.get("expires_at")}
            for pid, entry in pending.items()
        },
        "unintroduced_label": UNINTRODUCED,
        "missing": missing,
    }


# ----------------------------------------------------------- 2. one person


def _prototype_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """One bank slot, **by name**, so `embedding` cannot arrive by accident."""
    out = {field: row.get(field) for field in PROTOTYPE_FIELDS}
    out["bytes"] = 2048  # the CHECK in migration 0011; the vector never travels
    return out


def _wake_pid(row: Mapping[str, Any]) -> str | None:
    """Which person a wake row is about.

    `wake` carries `pid` outright. `wake_delivered` does not: it carries
    `kind`, which `people.py` builds as `"<identity|unknown>:<pid>:<reason>"`,
    so the pid is the middle field. An empty `kind` (the room events that do
    not wake -- `person.leave`, `scene.lighting_change`) is about nobody.
    `enrolment_wake` carries `pid` like `wake` does.
    """
    pid = row.get("pid")
    if isinstance(pid, str) and pid:
        return pid
    kind = row.get("kind")
    if isinstance(kind, str) and kind.count(":") >= 2:
        middle = kind.split(":")[1]
        return middle or None
    return None


def person(store: Any, key: str, *, now: float | None = None,
           hours: int | None = None) -> dict[str, Any]:
    """One person: the bank, who named them, first and last seen, their wakes.

    `key` is the entity key -- `id:<name>` once named, `anon:<pid>` while a
    stranger (rules 5). Both are accepted and neither is rewritten: enrolment
    *rekeys* a person and leaves the old row standing (migration 0011, "No
    UNIQUE on `entities.face_person_id`"), so the two rows are two pages and
    `also_keyed` on each names the other rather than silently merging them.

    A key with no row is **not** a 404 here: it is a page that says the store
    holds nothing about this person, which is the honest answer on an empty
    store and the one the brief's "renders on an empty store" asks for. The
    route decides the status code; this decides the content.
    """
    at = _now() if now is None else float(now)
    missing: list[str] = []

    rows = _rows(store, "entities", missing, where={"key": key}, limit=1)
    row = rows[0] if rows else None
    if row is None:
        missing.append(f"entities.{key}")
    pid = _pid_of(key, row)

    protos = sorted(
        _rows(store, "face_prototypes", missing, where={"person_key": key},
              order="prototype_index asc", limit=BANK_SLOTS * 4),
        key=lambda r: (r.get("prototype_index") is None, r.get("prototype_index") or 0),
    )
    slots = [_prototype_row(p) for p in protos]
    proto_first = min((_epoch(p.get("first_seen")) for p in protos
                       if _epoch(p.get("first_seen")) is not None), default=None)
    proto_last = max((_epoch(p.get("last_seen")) for p in protos
                      if _epoch(p.get("last_seen")) is not None), default=None)

    pending = _provisional(store, at, missing)
    guess_entry = pending.get(str(pid)) if pid else None
    display, introduced, guess = _display((row or {}).get("label"), guess_entry)

    # The wakes. Perception's two plus the brain's enrolment row, over the
    # whole ledger rather than a window: "wakes delivered" for one person is a
    # count of a handful of rows in two days, and a window would make the
    # number depend on when the page was opened.
    since = None if hours is None else _since_iso(at, _hours(hours))
    wake_rows = _ledger(store, missing, sources=WAKE_SOURCES, since=since,
                        limit=WAKE_SCAN)
    mine = [r for r in wake_rows
            if r.get("event") in ("wake", "wake_delivered", "enrolment_wake")
            and (_wake_pid(r) == pid and pid is not None)]
    delivered = [r for r in mine if r.get("event") == "wake_delivered"]
    wakes = {
        "raised": [r for r in mine if r.get("event") == "wake"],
        "delivered": delivered,
        "enrolment": [r for r in mine if r.get("event") == "enrolment_wake"],
        "delivered_count": len(delivered),
        "spoke_count": sum(1 for r in delivered if r.get("spoke")),
    }

    # The room-model rows that name this key: when they entered, left, and the
    # moment enrolment rekeyed them.
    story = [r for r in _ledger(store, missing, sources=(PERCEPTION_SOURCE,),
                                since=since, limit=WAKE_SCAN)
             if r.get("event") in ROOM_EVENTS
             and (r.get("key") == key or r.get("was_key") == key
                  or (pid is not None and r.get("pid") == pid))][:100]

    snapshot = _state(store, ROOM_STATE_KEY, missing) or {}
    live = next((e for e in (snapshot.get("roster") or [])
                 if isinstance(e, Mapping) and e.get("key") == key), None)

    # THE OTHER ROW FOR THE SAME PERSON. Enrolment *rekeys*: rules 5 keys a
    # person `anon:<pid>` while a stranger and `id:<name>` once named, and
    # migration 0011 says outright that the old row is not deleted and both
    # legitimately carry the pid until the consolidate pass reaps one. On
    # gx10-1 tonight that is `anon:450ed9` (12 prototypes, `enrolled_by:
    # conversation`) and `id:Ryan` (no pid, no bank) -- two rows, one person,
    # and a page that showed neither the other would be two half-answers.
    #
    # They are found two ways because the pid alone does not find them: the
    # `id:` row's `face_person_id` is NULL here, so the pid join misses it and
    # the label join is what links them. Each candidate carries WHY it is
    # listed, so a same-name coincidence is visible as a name match and is
    # never presented as the same face.
    also: list[dict[str, Any]] = []
    seen_also: set[str] = set()
    label = (row or {}).get("label")
    candidates: list[tuple[dict[str, Any], str]] = []
    if pid:
        candidates += [(r, "pid") for r in _rows(store, "entities", missing,
                                                 where={"face_person_id": pid},
                                                 limit=10)]
    if isinstance(label, str) and label.strip():
        candidates += [(r, "label") for r in _rows(store, "entities", missing,
                                                   where={"kind": "person",
                                                          "label": label},
                                                   limit=10)]
    for other, why in candidates:
        other_key = other.get("key")
        if not isinstance(other_key, str) or other_key == key or other_key in seen_also:
            continue
        seen_also.add(other_key)
        also.append({"key": other_key, "matched_on": why,
                     "label": other.get("label"),
                     "enrolled_by": other.get("enrolled_by"),
                     "last_seen": other.get("last_seen")})

    first_seen = (row or {}).get("ts")
    if proto_first is not None and (_epoch(first_seen) is None
                                    or proto_first < _epoch(first_seen)):
        first_seen = _iso(proto_first)
    last_seen = (row or {}).get("last_seen")
    if proto_last is not None and (_epoch(last_seen) is None
                                   or proto_last > _epoch(last_seen)):
        last_seen = _iso(proto_last)

    return {
        "view": "person",
        "at": _iso(at),
        "key": key,
        "exists": row is not None,
        "pid": pid,
        "name": (row or {}).get("label"),
        "display": display,
        "introduced": introduced,
        "provisional": guess,
        "enrolled_by": (row or {}).get("enrolled_by"),
        "confidence": (row or {}).get("confidence"),
        "bearing_rad": (row or {}).get("yaw"),
        "bearing_deg": _deg((row or {}).get("yaw")),
        "frame": (row or {}).get("frame"),
        "source": (row or {}).get("source"),
        "first_seen": first_seen,
        "last_seen": last_seen,
        "last_seen_age_s": _age_s(last_seen, at),
        "in_view": bool(live.get("in_view")) if live else False,
        "on_roster": live is not None,
        "attentive": bool(live.get("attentive")) if live else None,
        "also_keyed": also,
        "bank": {
            "slots": BANK_SLOTS,
            "banked": len(slots),
            "free": max(0, BANK_SLOTS - len(slots)),
            "buckets": sorted({str(s.get("bucket")) for s in slots
                               if s.get("bucket") is not None}),
            "prototypes": slots,
            "embedding_bytes": 2048,
            "note": "the embedding is a 2048-byte float32 vector and is never "
                    "rendered (migration 0011)",
        },
        "wakes": wakes,
        "events": story,
        "missing": missing,
    }


def people(store: Any, *, now: float | None = None,
           limit: int = PEOPLE_CAP) -> list[dict[str, Any]]:
    """The index the person page is reached from: one line per person row."""
    at = _now() if now is None else float(now)
    missing: list[str] = []
    banked: dict[str, int] = {}
    for proto in _rows(store, "face_prototypes", missing, order="person_key asc",
                       limit=PROTOTYPE_CAP):
        person_key = proto.get("person_key")
        if isinstance(person_key, str):
            banked[person_key] = banked.get(person_key, 0) + 1
    out = []
    for row in _rows(store, "entities", missing, where={"kind": "person"},
                     order="last_seen desc", limit=limit):
        key = row.get("key")
        out.append({
            "key": key,
            "name": row.get("label"),
            "display": _display(row.get("label"), None)[0],
            "enrolled_by": row.get("enrolled_by"),
            "pid": _pid_of(key, row),
            "prototypes": banked.get(key, 0),
            "first_seen": row.get("ts"),
            "last_seen": row.get("last_seen"),
            "last_seen_age_s": _age_s(row.get("last_seen"), at),
        })
    return out


# ------------------------------------------------------- 3. the fault line


def faults(store: Any, *, now: float | None = None,
           hours: int = DEFAULT_HOURS) -> dict[str, Any]:
    """Dark, frozen and transport over the last day, with the self-heals.

    One bucket per hour, so the page draws a bar per hour rather than shipping
    a day of ten-second fault reports to the browser, and the episodes beside
    the rows so "how many times was the camera dark" is answerable without
    dividing by the report cadence.
    """
    at = _now() if now is None else float(now)
    hours = _hours(hours)
    missing: list[str] = []
    since = _since_iso(at, hours)
    rows = _ledger(store, missing, sources=(PERCEPTION_SOURCE,), since=since,
                   limit=FAULT_CAP)

    # ONE BUCKET PER CALENDAR HOUR THE WINDOW TOUCHES, AND THAT IS `hours + 1`
    # OF THEM, NOT `hours`. A 24-hour window that starts at 21:38 covers part
    # of yesterday's 21:00 hour and part of today's -- 25 hour-labels, two of
    # them partial. Emitting `hours` buckets from the window's start drops the
    # CURRENT hour, which is where every row of a fault happening right now
    # lands: the first version of this function counted a live dark camera as
    # zero. The buckets are anchored on the hour so their labels are calendar
    # hours a reader can line up against a log.
    buckets: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}
    start = (at - hours * 3600.0) // 3600.0 * 3600.0
    for i in range(hours + 1):
        stamp = _iso(start + i * 3600.0)[:13]  # "YYYY-MM-DDTHH"
        bucket = {"hour": stamp, **{name: 0 for name in FAULT_STATES},
                  "recovered": 0, "self_heal": 0}
        buckets.append(bucket)
        index[stamp] = bucket

    by_state = {state: name for name, state in FAULT_STATES.items()}
    episodes: dict[str, list[dict[str, Any]]] = {name: [] for name in FAULT_STATES}
    seen: dict[str, dict[Any, dict[str, Any]]] = {name: {} for name in FAULT_STATES}
    fault_rows: list[dict[str, Any]] = []
    heals: list[dict[str, Any]] = []
    recoveries: list[dict[str, Any]] = []

    for row in rows:  # newest first
        event = row.get("event")
        bucket = index.get(str(row.get("at") or "")[:13])
        if event == FAULT_EVENT:
            name = by_state.get(row.get("state"))
            if name is None:
                continue
            fault_rows.append(row)
            if bucket is not None:
                bucket[name] += 1
            run = seen[name].get(row.get("since"))
            if run is None:
                run = {"state": row.get("state"), "fault": name,
                       "since": row.get("since"), "reports": 0,
                       "seconds": row.get("seconds"), "last_at": row.get("at"),
                       "http_status": row.get("http_status"),
                       "error": row.get("error"),
                       "camera_url": row.get("camera_url")}
                seen[name][row.get("since")] = run
                episodes[name].append(run)
            run["reports"] += 1
            # rows arrive newest first, so the first row seen for an episode
            # carries its greatest `seconds`
        elif event == RECOVERY_EVENT:
            recoveries.append(row)
            if bucket is not None:
                bucket["recovered"] += 1
        elif event in SELF_HEAL_EVENTS:
            heals.append(row)
            if bucket is not None:
                bucket["self_heal"] += 1

    # Counted from the rows and not from the buckets. They agree -- every row
    # inside `since` has a bucket now -- and that is exactly why the two are
    # not the same arithmetic: a row that fell outside every bucket would be
    # invisible in both numbers if the total were a sum over the buckets.
    totals = {name: sum(1 for r in fault_rows
                        if by_state.get(r.get("state")) == name)
              for name in FAULT_STATES}
    return {
        "view": "faults",
        "at": _iso(at),
        "hours": hours,
        "since": since,
        "fault_states": dict(FAULT_STATES),
        "totals": {
            "reports": totals,
            "episodes": {name: len(episodes[name]) for name in FAULT_STATES},
            "recovered": len(recoveries),
            "self_heal": len(heals),
            "rows_read": len(rows),
            "capped": len(rows) >= FAULT_CAP,
        },
        "buckets": buckets,
        "episodes": {name: episodes[name][:100] for name in FAULT_STATES},
        "rows": fault_rows[:200],
        "recoveries": recoveries[:100],
        "self_heals": heals[:100],
        "missing": missing,
    }


__all__ = [
    "BANK_SLOTS",
    "DEFAULT_HOURS",
    "FAULT_STATES",
    "MAX_HOURS",
    "PROTOTYPE_FIELDS",
    "UNINTRODUCED",
    "WAKE_SOURCES",
    "faults",
    "people",
    "person",
    "room",
]

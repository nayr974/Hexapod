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
import os
import re
from collections.abc import Mapping
from typing import Any

from ..row_keys import (
    APP_RESTART_REQUESTED,
    APP_RESTART_SUPPRESSED,
    BODY_POSE_STATE_KEY,
    CAMERA_FAULT,
    CAMERA_RECOVERED,
    OBJECT_BEARING_RAD,
    OBJECT_ENTER,
    OBJECT_KEY,
    PERSON_ENTER,
    PERSON_IDENTITY_RESOLVED,
    PERSON_KEY_MIGRATED,
    PERSON_LEAVE,
    PERSON_MINTED,
    PERSON_REAPPEAR,
    POSE_MEASURED_PITCH_DEG,
    POSE_MEASURED_YAW_DEG,
    POSE_MOVING,
    POSE_PITCH_DEG,
    POSE_RECEIVED_AT,
    POSE_YAW_DEG,
    ROOM_CAMERA_DARK_S,
    ROOM_CAMERA_FROZEN_S,
    ROOM_CAMERA_OK,
    ROOM_FRAME_AGE_S,
    ROOM_IDENTITY_STATES,
    ROOM_LAST_FRAME_TS,
    ROOM_LAST_PRESENT_TS,
    ROOM_N_PRESENT,
    ROOM_OBJECT_ALIASES,
    ROOM_OBJECTS,
    ROOM_ROSTER,
    ROOM_ROSTER_FRAME,
    ROOM_STATE_KEY,
    ROOM_UNKNOWNS,
    ROSTER_ATTENTIVE,
    ROSTER_BEARING_RAD,
    ROSTER_HEAD_YAW_DEG,
    ROSTER_IN_VIEW,
    ROSTER_LAST_SEEN_AGE_S,
    ROSTER_PERSISTENCE,
    ROSTER_POSE_AGE_S,
    ROSTER_PRESENT_S,
    ROSTER_YAW_DEG,
    ROSTER_YAW_FRAME,
    SCENE_LIGHTING_CHANGE,
)
from ..tools.enrolment import (
    ANON_KEY_PREFIX,
    PROVISIONAL_STATE_KEY,
    provisional_label,
    read_provisional,
)

log = logging.getLogger("brain.console.perception")

# `ROOM_STATE_KEY` -- `state.room_now`, written by `perception.room`
# (`docs/contracts/store.md`) -- is imported from `brain/row_keys.py` above
# (task 36 Part J). It was one of three copies of the string.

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
SELF_HEAL_EVENTS = (APP_RESTART_REQUESTED, APP_RESTART_SUPPRESSED)
RECOVERY_EVENT = CAMERA_RECOVERED
FAULT_EVENT = CAMERA_FAULT

# ===================================================================
# BRIEF 272 STEP 2: IS THE CAMERA BLIND RIGHT NOW, AND FOR HOW LONG
# ===================================================================
#
# On 2026-10-23 the Pi's camera pipeline stalled at 22:57:25.524Z and nothing
# said so until Ryan opened the console six hours later and asked why the
# camera was dark. The ledger knew the whole time: 2,160 `camera_fault` rows
# went in during the outage. The console showed the fault COUNTS over a window
# and the instantaneous `camera_ok` off `state.room_now`, and neither of those
# is the sentence a human wants, which is "the camera has been faulted since
# 22:57 and still is".
#
# THE OUTAGE IS A PAIR, AND THE PAIR JOINS ON `since`. `camera_fault` is
# written once per fault-report cadence while the fault stands and carries the
# outage's start in `$.since`; `camera_recovered` is written once on the way
# back and carries the SAME `$.since`. `since` is therefore the writer's own
# grouping key for an outage, and it is what this join uses -- not a timestamp
# ordering, and not a gap threshold.
#
# WHAT WAS TRIED AND IS WRONG, recorded because it is the obvious rule and it
# fails on real data:
#
#   * "OPEN when the newest fault row is newer than the newest recovered row".
#     8 of the 47 distinct `$.since` values all-time have NO `camera_recovered`
#     row at all, and five of those eight run consecutively on 2026-10-19 from
#     00:52 to 12:05Z. Under that rule the console would have read OPEN for
#     15.4 hours across five real recoveries. Measured on the live store
#     2026-10-24: 26,554 fault rows, 0 with a NULL `$.since` (`typeof` says
#     `text` for all 26,554), 47 distinct values, 39 with their own
#     `camera_recovered` row, 8 with none, 39 + 8 = 47 exactly.
#     WHY THOSE 8 ARE UNCLOSED, read 2026-10-25 for brief 274 step 2: 7 of
#     them have a `tick_stopped` row within 300 s of their last fault row --
#     the outage's start lives in the tick's memory, so stopping the child
#     while a fault stands abandons it and the next child opens its own
#     `since`. The 8th (2026-10-19T09:17:01.645Z) lost its closing row to a
#     degraded store sink (`store_upgraded` 09:21:36.507Z, `degraded_s`
#     170.016, `logged_rows` 22, `replayed` 0). Since 274 the abandoning
#     `tick_stopped` row carries `camera` and `camera_since`, so a census can
#     tell an abandoned outage from one still open.
#   * "segment the fault rows into episodes on a 60 s gap". That gives 34
#     episodes against the writer's own 47 and is the wrong instrument: it
#     infers the grouping the writer already recorded.
#
# THE RULE READS THE NEWEST FAULT ROW WHATEVER ITS `state` IS, AND THAT IS
# DELIBERATE, because the state that matters is neither the common one nor the
# one anything automatic acts on. Measured on the live store 2026-10-24, one
# row per outage keyed on `$.since`: of 47 outages, `error` 39, `frozen` 4,
# `dark` 4; and across the 39 `camera_recovered` rows, `$.was` is `error` 31,
# `frozen` 4, `dark` 4.
#
# ALL 2,160 FAULT ROWS OF THE 2026-10-23/24 STALL CARRY `state='frozen'` with
# `dark_s` exactly 0.0 (min equals max) -- the RARE state, 4 of 47 -- and
# perception's self-heal is gated `if health.state != CAMERA_DARK: return None`
# (`perception/src/perception/ingest_head.py`'s
# `AppRestarter.consider`, re-read in this worktree 2026-10-24), so NOTHING
# AUTOMATIC COULD HAVE FIRED for six hours. A console
# rule that filtered to one state, or that spoke of a dark camera, would have
# been silent for the whole outage this brief exists for.
#
# SO THE RULE HAS TWO TERMS, and the second is why the first is safe:
#   OPEN iff  the newest fault row's `$.since` has no `camera_recovered` row
#             carrying the same `$.since`
#        AND  the newest fault row is RECENT.
#
# Without the recency term those 8 unclosed outages read OPEN forever. With it,
# an unclosed outage whose fault rows stopped arriving is neither OPEN nor
# RECOVERED but STALE, which is a third answer and not a false all-clear:
# nothing is writing fault rows and nothing wrote a closing row, so the honest
# reading is "the instrument stopped" rather than "the camera is well". A
# camera that is actually well produces a `camera_recovered` row.

#: THE MEASURED CADENCE OF `camera_fault`, which is what the staleness bound
#: below is a multiple OF. **10.058 s/row**, measured on gx10-1's live store
#: for the 2026-10-23/24 outage, 2026-10-24.
#:
#: THE DENOMINATOR IS INTERVALS, NOT ROWS. 2,160 rows carrying
#: `$.since = '2026-10-23T22:57:25.524Z'` span 21,715.561 s from the first
#: (22:57:40.751Z) to the last (04:59:36.312Z), and n rows have n-1 gaps
#: between them, so the cadence is over 2,159 intervals. Dividing by 2,160 --
#: or worse, dividing the outage's whole 21,736.913 s by the row count, which
#: mixes a span the rows do not cover with a count of the rows -- gives
#: 10.0634 and 10.062, each off by an interval's worth.
#:
#:   SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger
#:    WHERE json_extract(json,'$.event')='camera_fault'
#:      AND json_extract(json,'$.since')='2026-10-23T22:57:25.524Z';
#:   -- 2160 | 2026-10-23T22:57:40.751Z | 2026-10-24T04:59:36.312Z
#:   -- 21715.561 / 2159 = 10.058
#:
#: It is written here as the MEASUREMENT and not as perception's configured
#: `FAULT_REPORT_EVERY_S`, which is 10.0
#: (`perception/src/perception/ingest_head.py`'s `FAULT_REPORT_EVERY_S`,
#: overridable by `PERCEPTION_FAULT_REPORT_EVERY_S`). The two agreeing to
#: 0.6% is the corroboration that the knob is live and the cadence is real;
#: the brain must not import perception, so the configured value cannot be
#: read from here anyway, and a bound built on a number measured from the rows
#: this reader actually reads is the one that survives the knob moving.
CAMERA_FAULT_CADENCE_S = 10.058

#: HOW MANY REPORTS' WORTH OF SILENCE MAKES THE NEWEST FAULT ROW STALE.
#:
#: Six, and the reasoning is a bound and not a taste. While a fault stands the
#: writer emits a row every cadence, so one missed report is ordinary jitter (a
#: slow tick, a store write that queued) and the console must not flicker out
#: of OPEN on it. Six consecutive missed reports is not jitter: it is a minute
#: in which the only process that writes these rows wrote none, which means the
#: tick is dead, the store socket is gone, or perception was restarted -- and
#: in all three the right answer is "this reading is stale", not OPEN and not
#: well. It is also comfortably longer than the console's own poll interval, so
#: a page open through one missed report never sees the state change under it.
#:
#: The number is a MULTIPLE of the line above and is never written as a bare
#: 60: if the cadence is re-measured, the bound follows it.
CAMERA_OUTAGE_STALE_MULTIPLE = 6
CAMERA_OUTAGE_STALE_AFTER_S = round(
    CAMERA_FAULT_CADENCE_S * CAMERA_OUTAGE_STALE_MULTIPLE, 3)

#: `camera_recovered` rows to scan when looking for the one that closes the
#: newest outage. 39 rows ALL-TIME on gx10-1 (2026-10-24), against 26,554
#: fault rows, so this cap is three orders of magnitude above the whole
#: population and is a guard against a runaway writer rather than a window.
#: `capped` is reported on the block when it bites, because a `since` not
#: found in a capped scan is "not found HERE", not "no closing row exists".
RECOVERY_SCAN = 500

#: The four answers `camera_outage` gives, as the page spells them.
OUTAGE_OPEN = "open"
OUTAGE_RECOVERED = "recovered"
OUTAGE_STALE = "stale"
OUTAGE_NONE = "none"

#: The room events `room.py` puts on the ledger and the room page shows.
#: `PERSON_KEY_MIGRATED` is task 111's `tr:` -> `anon:` edge. It is here and
#: NOT in `people.ROOM_EVENT_TYPES`: the person page's story joins on
#: `was_key` and needs to see across that rung, while ROOM.md does not need a
#: line saying a stranger's track id became a stranger's pid.
ROOM_EVENTS = (PERSON_ENTER, PERSON_LEAVE, PERSON_REAPPEAR,
               PERSON_IDENTITY_RESOLVED, PERSON_KEY_MIGRATED,
               OBJECT_ENTER, SCENE_LIGHTING_CHANGE)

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


def _merged_into(row: Mapping[str, Any] | None) -> str | None:
    """The entity key this row was folded into, or None (migration 0012).

    A row with a value here is a person's retired `anon:<pid>` key: the label
    has moved to `id:<name>` and this is the forwarding address. Every view
    that LISTS people skips it, and the person page FOLLOWS it, so one person
    is one line and one page whichever key you arrive holding.
    """
    if not isinstance(row, Mapping):
        return None
    target = str(row.get("merged_into") or "").strip()
    return target or None


def _retired_reason(row: Mapping[str, Any] | None) -> str | None:
    """Why this row was retired, when there is nobody to forward to.

    Migration 0015, task 35 Part C. `merged_into` answers "this row is the
    same person as that row"; an anonymous bank whose pid NEVER resolved to a
    person -- one of the eleven phantoms of results 34 -- has no survivor to
    point at and still must not read as live. The repair writes
    `phantom_bank_2026-09-13` here on the banks it clears.
    """
    if not isinstance(row, Mapping):
        return None
    reason = str(row.get("retired_reason") or "").strip()
    return reason or None


def _retired(row: Mapping[str, Any] | None) -> bool:
    """Either retirement. Task 35 Part C.3."""
    return _merged_into(row) is not None or _retired_reason(row) is not None


def _bank_key(row: Mapping[str, Any] | None, key: Any) -> str:
    """Where this person's prototype bank is keyed (task 34 Part C).

    `anon:<pid>`, always, because `persons_store.save` writes every slot under
    `person_entity_key(pid)` and never learns the name. A row with no pid
    falls back to its own key, which is the shape a person named before
    migration 0012 has and the shape every hand-written fixture has.
    """
    pid = _pid_of(key, row)
    return f"{ANON_KEY_PREFIX}{pid}" if pid else str(key)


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


def _event_rows(store: Any, missing: list[str], *, event: str,
                limit: int) -> list[dict[str, Any]]:
    """The newest `limit` perception rows of one event, newest first.

    `_ledger` above takes a time window and every event; this takes one event
    and no window, which is what the outage pair needs -- an outage that began
    before the page's window still has to be findable, and the two events it
    joins are 26,554 rows and 39.

    **THE PREDICATE IS `event`, SPELLED AS A COLUMN, AND THAT IS THE QUERY
    PLAN AND NOT A STYLE.** Migration 0016 built
    `ledger_source_event_id ON ledger (source, json_extract(json,'$.event'),
    id DESC)` and `store.py:_EXPR_COLUMNS` maps the `event` key onto that same
    expression, so this is a three-column index seek. Written as a `LIKE` over
    the `json` text it would return the same rows off a full scan of every
    perception row in the store -- the fault measured at `health.py`'s object
    counters, 3838.61 ms against 0.24 ms, same answer, growing with a table
    that never prunes.

    **`row_ts` AND NOT `at`.** `_ledger` merges the payload over
    `{"at": row.get("ts")}`, so a payload with its own `at` silently wins --
    and both of these payloads have one: `camera_recovered.at` is the moment
    frames returned, and the fault fixtures in
    `tests/contract/test_console_perception_views.py` carry an `at` too. The
    staleness term needs the `ts` COLUMN, which is when the row was WRITTEN,
    so it is carried under a name no payload uses. Reading the outage's age
    off a key the payload can overwrite is the fault family where a field
    answers the adjacent question.
    """
    out: list[dict[str, Any]] = []
    for row in _rows(store, "ledger", missing,
                     where={"source": PERCEPTION_SOURCE, "event": event},
                     order="id desc", limit=limit):
        payload = row.get("json")
        if isinstance(payload, Mapping):
            out.append({"id": row.get("id"), "row_ts": row.get("ts"),
                        **dict(payload)})
    return out


def _fault_since(row: Mapping[str, Any]) -> tuple[Any, str | None]:
    """The outage's start off a `camera_fault` row, and WHICH KEY said so.

    `$.since` is the writer's grouping key and the answer in every real row:
    read off the live store 2026-10-24, all 26,554 `camera_fault` rows carry it
    and `typeof(json_extract(json,'$.since'))` is `text` for all 26,554 -- not
    one NULL. So this is not a guess between two keys, it is a primary with a
    named fallback.

    `$.last_fresh_ts` is that fallback, for the case brief 272 asks to be
    handled: a build whose fault rows carry no `since`. It is NOT the same
    quantity and must never be reported as if it were -- `since` is when the
    fault began, `last_fresh_ts` is the stamp of the last frame that arrived,
    and the two differ by however long the health model waits before it calls
    a quiet camera faulted (`dark_after_s`, 15 s). The returned provenance
    string is what the page prints, so a reader is never shown a derived start
    as a recorded one.
    """
    since = row.get("since")
    if isinstance(since, str) and since:
        return since, "camera_fault.$.since"
    fresh = row.get("last_fresh_ts")
    if isinstance(fresh, str) and fresh:
        return fresh, "camera_fault.$.last_fresh_ts (no $.since on the row)"
    return None, None


def camera_outage(store: Any, *, now: float | None = None,
                  missing: list[str] | None = None) -> dict[str, Any]:
    """Is the camera faulted, since when, and the recorded span. BRIEF 272 STEP 2.

    The rule, its two terms and everything that was tried and rejected are
    argued at `CAMERA_FAULT_CADENCE_S` above. This is the implementation, and
    it is the ONE implementation: `/api/perception/room` carries it under
    `camera.outage` and `GET /api/health` carries it under
    `perception.camera`, both by calling this. Two renderings of one outage
    computed two ways is how two surfaces disagree about whether the robot can
    see.

    Four answers, each naming itself:

      `none`       no `camera_fault` row in this store at all. An EMPTY STORE
                   lands here, and so does a box that has never run a tick.
                   It is not `recovered`: nothing has been measured.
      `open`       the newest fault row's `since` has no closing row and the
                   fault row is recent. `open_for_s` is the duration SO FAR,
                   `now - since`, computed here because there is no closing row
                   to carry it and `at` does not exist yet.
      `recovered`  a `camera_recovered` row carries the same `since`. THE NAME
                   IS THE EVENT'S, NOT A CLAIM THAT FRAMES RETURNED: that row
                   fires when the fault STATE clears, which for a `frozen`
                   outage is the app stop. `row_span_s` is `at` minus `since`
                   off that row, and is labelled THE ROW'S SPAN everywhere it
                   appears, never the time the camera was out.
      `stale`      no closing row, and the newest fault row is older than
                   `CAMERA_OUTAGE_STALE_AFTER_S`. Nothing is writing fault rows
                   and nothing wrote a recovery: the reading is stale and the
                   block says so rather than reading as well.

    **THE TWO DURATIONS ARE TWO KEYS, NOT ONE KEY MEANING TWO THINGS.**
    `open_for_s` is `now - since` and exists only while the outage is open;
    `row_span_s` is `at - since` off the closing row and exists only once it
    has closed. They are bounded by different instants and measured against
    different clocks, so one name carrying whichever applies would be a
    counter whose meaning changes with the row it came from. Each carries a
    `*_from` string naming its own arithmetic.

    **AND `row_span_s` IS ONE FORMULA WITH TWO PROVENANCES, NOT A THIRD KEY.**
    Brief 274 step 3 put the subtraction on the row: `camera_recovered` now
    carries `blind_for_s`, `$.at` minus `$.since` computed by its writer
    (`perception/tick.py:_publish`). It is the SAME arithmetic this reader was
    doing, so it goes into the SAME key -- a `blind_for_s` beside a
    `row_span_s` would be two names for one quantity, which is the fault
    `open_for_s` and `row_span_s` were split to avoid in the other direction.
    `row_span_from` says which of the two took the subtraction, and that is
    the whole difference a reader needs.

    **WHAT CHANGED UNDER IT, AND WHY A ROW WITHOUT THE FIELD STILL CARRIES THE
    CAVEAT.** Before 274 `camera_recovered` fired on `health.state ==
    CAMERA_OK`, which `CameraHealth._recompute` could reach by FALLING THROUGH
    its three fault branches rather than by seeing a frame: a transition
    between two failure kinds starts the new kind's 15 s window at `now` and
    clears the old kind's, so all three were unavailable and the initialiser
    won. For the 2026-10-23/24 stall the row landed 04:59:42.437Z carrying the
    STALE frame seq 5542031 while the first successful fetch was
    04:59:50.380Z: `at - since` 21,736.913 s against a true 21,744.856 s.
    Trivial in size, wrong in KIND -- and not only on `frozen`: re-derived
    2026-10-25 06:59Z over all 39 closed outages, 26 were closed by that
    fall-through -- `error` 18, `frozen` 4, `dark` 4, against 13 real and 0
    undetermined, 39 of 39 joined. 274 step 1 holds a fault
    until a FRESH frame is observed, so on every row written since, `at` IS
    the first fresh frame's receipt and `blind_for_s` is a duration of
    blindness.

    A row carrying no NUMBER in `blind_for_s` keeps the old caveat verbatim and
    the console keeps subtracting, because that is every row written before the
    fix. The writer always writes the key, `None` included, so its absence does
    mean "an older build"; the branch below tests for a number rather than for
    presence because a post-fix row with `None` there had no readable `since`
    either, and the console's own subtraction of that row produces `None` too
    -- the two routes agree on the one case where they differ in spelling. The
    caveat on the block is REPLACED, never dropped: a figure's caveat is as
    citable as the figure, and the post-fix sentence says what the number now
    bounds.
    """
    at = _now() if now is None else float(now)
    miss: list[str] = [] if missing is None else missing

    out: dict[str, Any] = {
        "state": OUTAGE_NONE,
        "since": None,
        "since_from": None,
        "open_for_s": None,
        "open_for_from": None,
        "row_span_s": None,
        "row_span_from": None,
        "was": None,
        "fault_row_ts": None,
        "fault_row_age_s": None,
        "stale_after_s": CAMERA_OUTAGE_STALE_AFTER_S,
        "stale_basis": (f"{CAMERA_OUTAGE_STALE_MULTIPLE} x the measured "
                        f"{CAMERA_FAULT_CADENCE_S} s camera_fault cadence "
                        f"(2,160 rows over 21,736.913 s, the 2026-10-23/24 "
                        f"outage)"),
        "recovered_at": None,
        #: BRIEF 282: did the closing row come from the camera's return, or
        #: from the store coming back afterwards and the state machine saying
        #: where the camera stood? It changes what `row_span_s` IS, so it is a
        #: key and not a sentence only: a consumer that charts the number has
        #: to be able to select on it without parsing English.
        "late_close": False,
        #: WHAT `row_span_s` BOUNDS, ON THE BLOCK ITSELF, so no consumer of
        #: this API can read the number without the caveat -- a figure's caveat
        #: is as citable as the figure, and this one is a difference in KIND
        #: and not in size. THIS IS THE PRE-274 WORDING AND IT IS THE DEFAULT,
        #: because it is true of every `camera_recovered` row written before
        #: brief 274 landed and those are the rows a store already holds. The
        #: closing branch replaces it when the row carries `blind_for_s`.
        #: Re-derived 2026-10-25 06:59Z over the 39 closed outages by the
        #: identity the row's `$.etag` carries against its outage's last fault
        #: row's `$.last_etag` (a frozen identity, or both ABSENT with
        #: `$.last_fresh_ts` ABSENT too, means no FRESH observation between
        #: `since` and `at`): 26 false, 13 real, 0 undetermined -- error 18/13,
        #: frozen 4/0, dark 4/0, 39 of 39 joined.
        "row_span_caveat": (
            "camera_recovered.$.at minus $.since, subtracted by this reader. "
            "This row carries no $.blind_for_s, so it predates brief 274 and "
            "`at` is when the fault STATE cleared, NOT when frames returned: "
            "for the 2026-10-23/24 stall the row landed 04:59:42.437Z carrying "
            "the stale frame seq while the first successful fetch was "
            "04:59:50.380Z. Of the 39 closed outages all-time, 26 were closed "
            "without a fresh frame. Not a duration of blindness on such a "
            "row; head_fetch_recovered is the row that knows when fetches "
            "came back."),
        "recoveries_capped": False,
        "line": "camera: no camera_fault row in this store",
        "reason": ("no camera_fault row has ever been written to this store, "
                   "which is not evidence the camera is well"),
    }

    faults = _event_rows(store, miss, event=FAULT_EVENT, limit=1)
    if not faults:
        return out

    newest = faults[0]
    since, since_from = _fault_since(newest)
    out["since"], out["since_from"] = since, since_from
    out["fault_row_ts"] = newest.get("row_ts")
    out["fault_row_age_s"] = _age_s(newest.get("row_ts"), at)

    if since is None:
        #: A fault row carrying NEITHER key. Not seen on this box (all 26,554
        #: rows carry `$.since`); reported as a reading that could not be
        #: taken rather than as a recovered camera.
        out["state"] = OUTAGE_STALE
        out["line"] = "camera: a fault row with no start stamp"
        out["reason"] = ("the newest camera_fault row carries neither $.since "
                         "nor $.last_fresh_ts, so the outage has no start")
        return out

    recoveries = _event_rows(store, miss, event=RECOVERY_EVENT,
                             limit=RECOVERY_SCAN)
    out["recoveries_capped"] = len(recoveries) >= RECOVERY_SCAN
    closing = next((r for r in recoveries if r.get("since") == since), None)

    if closing is not None:
        out["state"] = OUTAGE_RECOVERED
        out["recovered_at"] = closing.get("at")
        out["was"] = closing.get("was")
        #: `at` MINUS `since`, SUBTRACTED HERE, because brief 272 ships no
        #: stored field for it (planning withdrew it 2026-10-24 once the
        #: boundary was measured; `bench/272/` holds the withdrawn work). The
        #: subtraction is this reader's and says so in `row_span_from`, which
        #: is the whole discipline available without a field: a derived number
        #: that NAMES ITSELF AS DERIVED cannot be mistaken for a record.
        #: NOT `_age_s`, WHICH CLAMPS AT ZERO. A closing row whose `at`
        #: precedes its `since` is two stamps disagreeing about the order of
        #: the outage's own ends -- a defect to SEE, and `max(0.0, ...)` would
        #: turn it into a 0.0 that reads as an instantaneous outage. Both ends
        #: are parsed, and a span is produced only when both parsed.
        #: BRIEF 274 STEP 3: THE WRITER'S OWN SUBTRACTION, WHEN THE ROW HAS
        #: ONE. `blind_for_s` is `$.at` minus `$.since` taken in
        #: `perception/tick.py:_publish`, and since step 1 `at` is the first
        #: FRESH frame's receipt -- so on these rows the quantity is a
        #: duration of blindness and may be called one. It lands in
        #: `row_span_s` and NOT in a key of its own: one quantity, one key,
        #: `row_span_from` naming who subtracted. `bool` is excluded before
        #: the number test because `isinstance(True, int)` is true and a
        #: flag in this field would otherwise publish as a 1.0 s outage.
        #: BRIEF 282: A CLOSE THE STORE NEVER SAW, AND THEREFORE A BOUND.
        #:
        #: `perception/tick.py:PerceptionTick.camera_state_after_store_upgrade`
        #: writes this row when the store sink upgrades and the camera is well:
        #: the real closing row went to a DEGRADED sink and was dropped (219:
        #: nothing buffered is replayed, `store_upgraded.replayed` is 0 on both
        #: rows the live store holds), so the state machine re-states the close
        #: from its own live state, stamped at the upgrade and NEVER
        #: back-dated. `$.at` is therefore the store's return, not the
        #: camera's.
        #:
        #: THE JOIN IS UNAFFECTED and that is the point of the row: this reader
        #: matches on `$.since` equality and never on `ts`, so the outage
        #: closes correctly and stops reading as open for ever (8 of the 47
        #: distinct `$.since` on gx10-1 are open today; 282's fixture is the
        #: one of the eight whose close was written and lost).
        #:
        #: WHAT IT COSTS IS THE DURATION, AND THIS BRANCH IS AHEAD OF BOTH
        #: OTHERS FOR THAT REASON. `at - since` is inflated by the whole gap
        #: from the camera's return to the upgrade -- on the fixture, 274.862 s
        #: published against at most 107.283 s of real blindness -- so the
        #: figure is an UPPER BOUND. It is published in the same key as ever
        #: (one quantity, one key) with its provenance and caveat saying what
        #: it bounds, and the degraded window is quoted FROM THE ROW because
        #: `store_upgraded` carries no window start to read it from. This
        #: branch runs BEFORE the `blind_for_s` branch deliberately: a writer's
        #: number on a late close would otherwise be published as exact, and
        #: today's writer writes `None` there precisely because it does not
        #: know.
        if closing.get("late_close") is True:
            out["late_close"] = True
            t0, t1 = _epoch(since), _epoch(closing.get("at"))
            span = None if t0 is None or t1 is None else round(t1 - t0, 3)
            out["row_span_s"] = span
            out["row_span_from"] = (
                "camera_recovered.$.at minus $.since, subtracted by the "
                "console -- AN UPPER BOUND, not the span: the row carries "
                "$.late_close, so $.at is when the STORE came back and not "
                "when the camera did")
            out["row_span_caveat"] = (
                f"camera_recovered.$.at minus $.since, AN UPPER BOUND ON THE "
                f"TIME THE CAMERA WAS OUT AND NOT THAT TIME. This row carries "
                f"$.late_close: the camera's return was never written to the "
                f"store, because perception's store sink was degraded when it "
                f"happened and rows written while degraded are not replayed "
                f"(task 219; `store_upgraded.$.replayed` is 0). The state "
                f"machine re-stated the close when the store came back, so "
                f"$.at is the upgrade's instant and the figure is longer than "
                f"the outage by however long the store stayed down after the "
                f"camera returned. The degraded window is on the row: "
                f"{closing.get('degraded_since')} to "
                f"{closing.get('degraded_until')}, "
                f"{closing.get('degraded_s')} s. Nothing in the store says "
                f"where inside that window the camera came back, which is why "
                f"this is a bound.")
            out["line"] = (
                f"camera: fault cleared, late close {closing.get('at')} when "
                f"the store came back"
                + ("" if span is None else f", row span at most {span} s")
                + f" from {since}")
            out["reason"] = (
                f"a camera_recovered row carries the same $.since ({since}) as "
                f"the newest camera_fault row and carries $.late_close: it was "
                f"written at the store's upgrade from the camera's live state, "
                f"not at the camera's return; `was` is {closing.get('was')!r}")
            return out

        stored = closing.get("blind_for_s")
        if isinstance(stored, (int, float)) and not isinstance(stored, bool):
            out["row_span_s"] = round(float(stored), 3)
            out["row_span_from"] = (
                "camera_recovered.$.blind_for_s, $.at minus $.since "
                "subtracted by the WRITER (brief 274 step 3)")
            out["row_span_caveat"] = (
                "camera_recovered.$.blind_for_s, computed by the writer. "
                "Since brief 274 step 1 a recovery is written only on a FRESH "
                "frame, so $.at is that frame's receipt and this IS the span "
                "no frame arrived in. $.since is the fault clock's own start, "
                "NOT the moment the state flipped 15 s later: the last fresh "
                "frame on a frozen outage, the first 503 or failed fetch on "
                "the others -- so on those two it understates the gap since "
                "the last frame by up to one tick period.")
            #: AND HERE THE LABEL MAY SAY BLINDNESS, which is the sentence the
            #: pre-274 branch below is forbidden from writing.
            out["line"] = (f"camera: frames returned {closing.get('at')}, "
                           f"blind for {out['row_span_s']} s since {since}")
            out["reason"] = (f"a camera_recovered row carries the same $.since "
                             f"({since}) as the newest camera_fault row; `was` "
                             f"is {closing.get('was')!r}")
            return out

        t0, t1 = _epoch(since), _epoch(closing.get("at"))
        span = None if t0 is None or t1 is None else round(t1 - t0, 3)
        if span is not None:
            out["row_span_s"] = span
            out["row_span_from"] = (
                "camera_recovered.$.at minus $.since, subtracted by the "
                "console (the row carries no $.blind_for_s; see "
                "row_span_caveat)")
            #: "fault cleared" AND "row span", NEVER "recovered after N s" or
            #: "blind for N s". The wording carries more weight than the
            #: arithmetic: on a frozen outage `at` is the app stop, so a label
            #: claiming blindness would be false on the rows where it is most
            #: visible.
            out["line"] = (f"camera: fault cleared {closing.get('at')}, "
                           f"row span {span} s from {since}")
        else:
            out["line"] = (f"camera: fault cleared, stall since {since} "
                           f"(the closing row carries no readable `at`)")
        out["reason"] = (f"a camera_recovered row carries the same $.since "
                         f"({since}) as the newest camera_fault row; `was` is "
                         f"{closing.get('was')!r}")
        return out

    age = out["fault_row_age_s"]
    if age is None or age > CAMERA_OUTAGE_STALE_AFTER_S:
        out["state"] = OUTAGE_STALE
        out["line"] = f"camera: stall since {since}, last report {newest.get('row_ts')}"
        out["reason"] = (
            f"no camera_recovered row carries $.since {since}, and the newest "
            f"camera_fault row is "
            + ("undateable" if age is None else f"{age} s old")
            + f", past the {CAMERA_OUTAGE_STALE_AFTER_S} s staleness bound: "
              f"nothing is writing fault rows and nothing wrote a recovery, "
              f"so this is a stale reading and not a well camera")
        return out

    out["state"] = OUTAGE_OPEN
    so_far = _age_s(since, at)
    out["open_for_s"] = so_far
    out["open_for_from"] = ("now minus camera_fault.$.since; the outage is "
                            "open, so there is no closing row and no `at`")
    out["line"] = f"camera: stalled since {since}"
    if so_far is not None:
        out["line"] += f" ({so_far} s so far)"
    out["reason"] = (f"no camera_recovered row carries $.since {since}, and "
                     f"the newest camera_fault row is {age} s old, inside the "
                     f"{CAMERA_OUTAGE_STALE_AFTER_S} s staleness bound")
    return out


def _camera(room: Mapping[str, Any] | None, rows: list[dict[str, Any]], *,
            store: Any, missing: list[str], now: float,
            hours: int) -> dict[str, Any]:
    """Camera health, with the counts, the last self-heal and the OUTAGE.

    The instantaneous half (`camera_ok`, `camera`, the two fault clocks, the
    frame age) is `state.room_now`'s, straight through: `slot.dark_s` and
    `slot.frozen_s` are **seconds of the current fault**, not counts, and are
    reported under their own names so neither is mistaken for the other. The
    counts are the `camera_fault` ledger rows over the window -- and a fault
    row is written once per `PERCEPTION_FAULT_REPORT_EVERY_S` while the fault
    stands, so `episodes` (a fault whose `since` differs from the last one's)
    is given beside `rows` and is the number a human means by "how many times".

    `outage` IS THE ONE SENTENCE THE OTHER KEYS COULD NOT SAY (brief 272 step
    2). Everything above is either an instantaneous flag or a count over a
    window; neither answers "the camera has been faulted since 22:57 and still
    is", which is the question that went unanswered for six hours on
    2026-10-23. It is read through `camera_outage`, which takes the store
    rather than this window's `rows`: an outage that began before the window
    still has to be findable, and `FAULT_CAP` could cut the pair apart (2,160
    fault rows went in during that one outage against a 4,000-row cap).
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
        "camera_ok": room.get(ROOM_CAMERA_OK),
        "camera": room.get("camera"),
        "camera_dark_s": room.get(ROOM_CAMERA_DARK_S),
        "camera_frozen_s": room.get(ROOM_CAMERA_FROZEN_S),
        "frame_age_s": room.get(ROOM_FRAME_AGE_S),
        "last_frame_ts": room.get(ROOM_LAST_FRAME_TS),
        "last_frame_age_s": _age_s(room.get(ROOM_LAST_FRAME_TS), now),
        "lighting": room.get("lighting"),
        "window_hours": hours,
        "fault_counts": counts,
        "fault_episodes": episodes,
        "fault_states": dict(FAULT_STATES),
        "last_fault": {name: last[name] for name in FAULT_STATES},
        "last_self_heal": heal,
        "last_recovery": recovery,
        "outage": camera_outage(store, now=now, missing=missing),
    }


#: TASK 114 PART D: the head camera's horizontal field of view, for the
#: console's radar cone. The brain never imports perception, so the number is
#: repeated here with its sources: `perception/pixel_scale.py:30` (IMX708 wide,
#: sensor mode `R2304x1296at30fps`, "HFOV 98") and the bearing formula built on
#: it, `theta = atan((cx - W/2) / f_x), f_x = (W/2) / tan(HFOV/2)`, which lives
#: in `perception/room.py:311` (`bearing_rad`) and is PUBLISHED with both
#: constants on `ObjectsStage.describe()`'s `"bearing"` block
#: (`perception/objects.py:1346-1353`: `hfov_deg: 98.0`,
#: `focal_px_at_1920: 834.52`, "reused, not re-derived"). A constant, served
#: beside the pose so the page never carries a second copy of it.
#:
#: BRIEF 274: THE OLD CITATION HERE WAS `perception/objects.py:913`, "whose
#: bearing formula is built on it". That line is `self._wall = wall`, and
#: `objects.py` does not derive the bearing at all -- it imports `bearing_rad`
#: and says so in its own header ("THE BEARING IS RE-USED, NOT RE-DERIVED").
#: Both ends re-resolved in this worktree 2026-10-25. Found by the citation
#: audit run for brief 274 step 6.
HEAD_CAMERA_HFOV_DEG = 98.0

#: How old the head pose may be and still aim the radar's cone. The body sends
#: `pose` at its own rate; a cone drawn from a pose a minute old is a claim
#: about where the head was, not where it is, so past this the cone is not
#: drawn and the answer says why.
HEAD_POSE_FRESH_S = 5.0


def _body_bearing(live: Mapping[str, Any] | None, live_yaw_key: str,
                  row: Mapping[str, Any] | None) -> dict[str, Any]:
    """The bearing THROUGH the head pose, as one source recorded it.

    TASK 114 PART D, for the radar. The live tick (the roster entry or the
    admitted object) is asked first and the durable row second, and ALL FOUR
    fields come from whichever answered: a body yaw from the tick beside a
    frame from the row would be two readings of one thing in two frames, the
    exact shape task 111 D.6's defect had. Read off the source and never
    recomputed: the brain has today's head yaw at best, and a remembered
    bearing may have been taken during another pan. Nothing answered is a
    camera-frame reading (`IDENTITY_TF`), never a body frame by default.
    """
    if live and _num_or_none(live.get(live_yaw_key)) is not None:
        src, yaw = live, _num_or_none(live.get(live_yaw_key))
    elif row and _num_or_none(row.get("body_yaw_deg")) is not None:
        src, yaw = row, _num_or_none(row.get("body_yaw_deg"))
    else:
        return {"body_yaw_deg": None, ROSTER_YAW_FRAME: IDENTITY_TF,
                ROSTER_HEAD_YAW_DEG: None, ROSTER_POSE_AGE_S: None}
    return {
        "body_yaw_deg": yaw,
        ROSTER_YAW_FRAME: src.get(ROSTER_YAW_FRAME) or IDENTITY_TF,
        ROSTER_HEAD_YAW_DEG: _num_or_none(src.get(ROSTER_HEAD_YAW_DEG)),
        ROSTER_POSE_AGE_S: _num_or_none(src.get(ROSTER_POSE_AGE_S)),
    }


def _head(store: Any, at: float) -> dict[str, Any]:
    """Where the head is pointing now, for the radar's cone (task 114 Part D).

    `state.body_pose` is written by the brain from the body's `pose` frame
    (row_keys, "`state.body_pose`"). Its age is taken from `received_at`, the
    BRAIN's clock, and never from `ts`, the body's, which is not proved to
    agree. An absent or stale pose is answered with `absent`, so the page draws
    no cone rather than a cone pointing wherever the head last was.
    """
    out: dict[str, Any] = {"yaw_deg": None, "pitch_deg": None, "moving": None,
                           "age_s": None, "hfov_deg": HEAD_CAMERA_HFOV_DEG,
                           "fresh_s": HEAD_POSE_FRESH_S, "absent": None,
                           "source": None}
    pose = _state(store, BODY_POSE_STATE_KEY, [])
    if pose is None:
        out["absent"] = "state.body_pose has no row: the body has sent no pose"
        return out
    received = _num_or_none(pose.get(POSE_RECEIVED_AT))
    out["age_s"] = None if received is None else round(max(0.0, at - received), 3)
    # BRIEF 639c: where the head IS -- the measured pose on the row -- and the
    # SENT pose only when the row carries none, marked in `source`. The cone
    # and the look (`head_yaw_now`) are bearings; composed with the sent pose
    # they are wrong by every degree the head failed to follow.
    measured_yaw = _num_or_none(pose.get(POSE_MEASURED_YAW_DEG))
    measured_pitch = _num_or_none(pose.get(POSE_MEASURED_PITCH_DEG))
    if measured_yaw is not None and measured_pitch is not None:
        out["yaw_deg"], out["pitch_deg"] = measured_yaw, measured_pitch
        out["source"] = "measured"
    else:
        out["yaw_deg"] = _num_or_none(pose.get(POSE_YAW_DEG))
        out["pitch_deg"] = _num_or_none(pose.get(POSE_PITCH_DEG))
        out["source"] = "sent"
    moving = pose.get(POSE_MOVING)
    out["moving"] = moving if isinstance(moving, bool) else None
    if out["yaw_deg"] is None:
        out["absent"] = "state.body_pose carries no yaw"
    elif out["age_s"] is None:
        out["absent"] = "state.body_pose carries no received_at, so its age is unknown"
    elif out["age_s"] > HEAD_POSE_FRESH_S:
        out["absent"] = (f"the head pose is {out['age_s']:.0f} s old, past "
                         f"{HEAD_POSE_FRESH_S:.0f} s")
    return out


def head_camera_to_body_deg(yaw_deg: float, head_yaw_deg: float) -> float:
    """BRIEF 378: a `head_camera` command yaw, through a head pose, in the body frame.

    The same geometry as `perception/room.py`'s `head.yaw_deg - bearing`
    (`bearing_rad` is positive RIGHT, the command yaw positive LEFT, so the
    command yaw is minus the bearing at `COMMANDED_YAW_SIGN` -1), written here
    ONCE beside `_command_yaw_deg` so the look's call site does no geometry
    of its own: the body frame is the head's yaw plus the camera-relative
    command yaw. A head at 34.7 deg seeing him 4.3 deg left of centre aims
    39.0 deg.
    """
    return float(head_yaw_deg) + float(yaw_deg)


def head_yaw_now(store: Any, at: float) -> float | None:
    """BRIEF 378: the head's yaw from `state.body_pose`, or None when stale.

    `_head`'s reading and its `HEAD_POSE_FRESH_S` bound, so the radar's cone and
    the look agree about whether the brain knows where the head is.
    """
    head = _head(store, at)
    if head.get("absent") is not None:
        return None
    return _num_or_none(head.get("yaw_deg"))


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
    # Task 34 Part C: one line per person. A retired row (migration 0012) is
    # the same human as the row it points at -- perception keeps writing it
    # for the seconds before a face locks, so it is fresh, not stale, and only
    # the pointer tells them apart.
    #: BRIEF 826: and a row retired with no survivor (an unnamed stranger
    #: the nightly expired) is nobody here: either retirement, `_retired`.
    entities = {r.get("key"): r for r in entity_rows
                if isinstance(r.get("key"), str) and not _retired(r)}

    banked: dict[str, int] = {}
    for proto in _rows(store, "face_prototypes", missing, order="person_key asc",
                       limit=PROTOTYPE_CAP):
        person_key = proto.get("person_key")
        if isinstance(person_key, str):
            banked[person_key] = banked.get(person_key, 0) + 1

    roster = list((snapshot or {}).get(ROOM_ROSTER) or [])
    live = {r.get("key"): r for r in roster if isinstance(r, Mapping)}
    # The live roster is perception's, keyed the way perception keys a track
    # RIGHT NOW -- which is `anon:<pid>` for the seconds before a face locks,
    # including for somebody already named. Task 34 Part C: if the store says
    # that key is retired, the durable row it points at is the person's line
    # and this one is dropped rather than shown beside it.
    retired = {r.get("key") for r in entity_rows if _merged_into(r) is not None}
    live = {k: v for k, v in live.items() if k not in retired}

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
        bearing = entry.get(ROSTER_BEARING_RAD)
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
            "in_view": bool(entry.get(ROSTER_IN_VIEW)) if entry else False,
            "on_roster": key in live,
            "status": entry.get("status"),
            "attentive": bool(entry.get(ROSTER_ATTENTIVE)) if entry else None,
            "last_seen": last_seen,
            "last_seen_age_s": (entry.get(ROSTER_LAST_SEEN_AGE_S)
                                if entry.get(ROSTER_LAST_SEEN_AGE_S) is not None
                                else _age_s(last_seen, at)),
            "present_s": entry.get(ROSTER_PRESENT_S),
            "bearing_rad": bearing,
            "bearing_deg": _deg(bearing),
            "confidence": (entry.get("confidence") if entry
                           else row.get("confidence")),
            # The bank is keyed on the pid (task 34 Part C); `key` is kept as
            # the fallback for a person named before migration 0012.
            "prototypes": max(banked.get(_bank_key(row, key), 0),
                              banked.get(key, 0)),
            "first_seen": row.get("ts"),
            "frame": row.get("frame") or entry.get("frame"),
            # TASK 114 PART D: the body-frame bearing for the radar, the live
            # tick's when this person is on the roster, else the row's.
            **_body_bearing(entry, ROSTER_YAW_DEG, row),
        })
    # `p` here is THIS FUNCTION'S OWN output row, not a `roster[]` entry -- it
    # mirrors the roster's spelling on purpose and is not that row, so the
    # constant would be the wrong claim (task 36 Part J).
    people.sort(key=lambda p: (not p["on_roster"],
                               p["last_seen_age_s"] is None,  # row-keys-lint: ignore
                               p["last_seen_age_s"] or 0.0))  # row-keys-lint: ignore

    # Objects: the durable rows, marked with what the live snapshot still
    # admits. `room_now.objects` carries the persistence the model decided on
    # this tick; `entities` carries every object ever admitted, with its yaw.
    admitted = {o.get(OBJECT_KEY): o for o in ((snapshot or {}).get(ROOM_OBJECTS) or [])
                if isinstance(o, Mapping)}
    object_rows = _rows(store, "entities", missing, where={"kind": "object"},
                        order="last_seen desc", limit=object_limit)
    objects: list[dict[str, Any]] = []
    for row in object_rows:
        key = row.get("key")
        live_obj = admitted.get(key) or {}
        bearing = live_obj.get(OBJECT_BEARING_RAD)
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
            **_body_bearing(live_obj, ROSTER_YAW_DEG, row),
        })
    for key, live_obj in admitted.items():  # admitted but no row written yet
        if key not in {o["key"] for o in objects}:
            objects.append({
                "key": key, "label": live_obj.get("label"),
                "bearing_rad": live_obj.get(OBJECT_BEARING_RAD),
                "bearing_deg": _deg(live_obj.get(OBJECT_BEARING_RAD)),
                "confidence": live_obj.get("confidence"), "last_seen": None,
                "last_seen_age_s": None, "admitted": True, "frame": None,
                **_body_bearing(live_obj, ROSTER_YAW_DEG, None),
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
            "n_present": (snapshot or {}).get(ROOM_N_PRESENT),
            "people": (snapshot or {}).get("people"),
            "unknowns": (snapshot or {}).get(ROOM_UNKNOWNS),
            "names": list((snapshot or {}).get("names") or []),
            "last_present_ts": (snapshot or {}).get(ROOM_LAST_PRESENT_TS),
            "identity_states": (snapshot or {}).get(ROOM_IDENTITY_STATES) or {},
            "roster_frame": (snapshot or {}).get(ROOM_ROSTER_FRAME),
            "gist": (snapshot or {}).get("gist"),
        },
        "camera": _camera(snapshot, ledger_rows, store=store, missing=missing,
                          now=at, hours=hours),
        "head": _head(store, at),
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
    stranger (rules 5). Both are accepted. **Task 34 Part C changed what
    happens next**: enrolment now folds the two rows into one, so an
    `anon:<pid>` key that has been merged FORWARDS to the surviving
    `id:<name>` page rather than rendering a second half-answer beside it
    (migration 0012). `requested_key` and `merged_from` say the forward
    happened; `also_keyed` still lists any other row carrying the same pid or
    the same label, now marked `retired` when it is this person's own old key
    and not when it is a same-name coincidence.

    Before 0012 the two rows were deliberately two pages, on the argument that
    silently merging them would hide the seam. The seam is now recorded in the
    row itself, so the page can follow it and stay honest.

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
    # TASK 34 PART C: THE PAGE FOLLOWS THE POINTER. Migration 0012 retires the
    # `anon:<pid>` row of a named person and leaves `merged_into` on it. A
    # reader who arrives holding the old key -- a ledger row, a bookmark, a
    # `faces.json` pid -- gets the person, not a half-answer, and `merged_from`
    # below says which key they came in on. One person, one page, either door.
    merged_into = _merged_into(row)
    requested = key
    if merged_into:
        forward = _rows(store, "entities", missing, where={"key": merged_into}, limit=1)
        if forward:
            key, row = merged_into, forward[0]
    pid = _pid_of(key, row)

    # The bank is keyed on the pid and never moves (task 34 Part C); the
    # entity key is asked for too, because a person named before 0012 carries
    # their bank under their own key and so does every fixture.
    bank_keys = sorted({_bank_key(row, key), str(key)})
    protos = sorted(
        _rows(store, "face_prototypes", missing, where={"person_key": bank_keys},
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
    rows = _ledger(store, missing, sources=(PERCEPTION_SOURCE,),
                   since=since, limit=WAKE_SCAN)
    story = [r for r in rows
             if r.get("event") in ROOM_EVENTS
             and (r.get("key") == key or r.get("was_key") == key
                  or (pid is not None and r.get("pid") == pid))][:100]

    #: TASK 113 C.2: THE MINT'S OWN ROW, and it is NOT in `story`.
    #:
    #: `person.minted` is an instrument, not a room event -- it is deliberately
    #: out of `people.ROOM_EVENT_TYPES` and out of `ROOM_EVENTS` above, because
    #: ROOM.md does not need a line saying a stranger was minted and the story
    #: is about presence. It is served under its own key so a reader asking
    #: "why is this a new pid" gets the answer in one place: **the cosine the
    #: match was refused at**, which before B.0.2 existed nowhere at all.
    #:
    #: The newest one wins. A pid is minted once, but a re-mint after a drift
    #: writes another row under the same pid, and the newest is the one that
    #: explains the pid the page is showing.
    minted = None
    #: `mint_row`, NOT `row`. `row` is this function's own subject -- the
    #: person's `entities` row -- and every field of the answer below reads it.
    #: A loop variable of that name rebinds it to the last LEDGER row, and the
    #: page then serves a person whose name, bearing and source come from an
    #: event. It did, and `test_the_person_page_on_the_fixture_store` is what
    #: said so.
    for mint_row in rows:
        if mint_row.get("event") != PERSON_MINTED:
            continue
        if not (mint_row.get("key") == key
                or (pid is not None and mint_row.get("pid") == pid)):
            continue
        mint_at = mint_row.get("at") or mint_row.get("ts")
        if minted is None or (mint_at or "") > (minted.get("at") or ""):
            live_pids = _num_or_none(mint_row.get("live_pids"))
            minted = {
                "at": mint_at,
                "age_s": _age_s(mint_at, at),
                "best_cos": _num_or_none(mint_row.get("best_cos")),
                "best_pid": mint_row.get("best_pid"),
                "best_was_live": mint_row.get("best_was_live"),
                "live_pids": None if live_pids is None else int(live_pids),
                "reason": mint_row.get("reason"),
                "theta": _num_or_none(mint_row.get("theta")),
                "status": mint_row.get("status"),
                "motion_validated": mint_row.get("motion_validated"),
            }
    if minted is None:
        #: `missing` in this view is a list of STRINGS (`_rows` and `_state`
        #: append table and state keys), so this says its piece in the same
        #: shape rather than putting one dict in a list of names.
        missing.append(
            "ledger.person.minted (no row for this pid in the window; the "
            "instrument landed in task 113 B.0.2, so a pid minted before it "
            "has none and never will)")

    snapshot = _state(store, ROOM_STATE_KEY, missing) or {}
    live = next((e for e in (snapshot.get(ROOM_ROSTER) or [])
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
                     # Migration 0012: says outright whether this other row is
                     # the retired half of this person or a separate one.
                     "merged_into": other.get("merged_into"),
                     "retired_reason": _retired_reason(other),
                     "retired": _merged_into(other) == key or _retired(other),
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
        #: The key the caller asked for, and where it went. Equal to `key` on
        #: every live row; different only when the pointer was followed.
        "requested_key": requested,
        "merged_from": requested if requested != key else None,
        #: Set when this row is ITSELF retired and the survivor could not be
        #: read -- the pointer is shown rather than silently dropped.
        "merged_into": (row or {}).get("merged_into"),
        #: Task 35 Part C.3, migration 0015. Shown for an anonymous row whose
        #: bank was cleared because its pid never resolved to anybody -- the
        #: page then says WHY the bank below it is empty instead of leaving a
        #: person who looks forgotten.
        "retired_reason": _retired_reason(row),
        "retired": _retired(row),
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
        # TASK 113 B.2: the compensated angle, read off the person ROW the same
        # way the object page reads it off an object row. Falls back to the
        # roster entry, which has carried these four since task 38 E.2 -- so a
        # person in frame right now is answered from the live tick and one who
        # is not is answered from their row. `yaw_frame` says WHICH angle the
        # reader has, and it defaults to the CAMERA rather than to nothing: a
        # missing frame is not a body frame.
        "body_yaw_deg": _num_or_none(
            (row or {}).get("body_yaw_deg")
            if (row or {}).get("body_yaw_deg") is not None
            else (live or {}).get(ROSTER_YAW_DEG)),
        ROSTER_YAW_FRAME: ((row or {}).get(ROSTER_YAW_FRAME)
                           or (live or {}).get(ROSTER_YAW_FRAME)
                           or IDENTITY_TF),
        ROSTER_HEAD_YAW_DEG: _num_or_none(
            (row or {}).get(ROSTER_HEAD_YAW_DEG)
            if (row or {}).get(ROSTER_HEAD_YAW_DEG) is not None
            else (live or {}).get(ROSTER_HEAD_YAW_DEG)),
        ROSTER_POSE_AGE_S: _num_or_none(
            (row or {}).get(ROSTER_POSE_AGE_S)
            if (row or {}).get(ROSTER_POSE_AGE_S) is not None
            else (live or {}).get(ROSTER_POSE_AGE_S)),
        "source": (row or {}).get("source"),
        "first_seen": first_seen,
        "last_seen": last_seen,
        "last_seen_age_s": _age_s(last_seen, at),
        "in_view": bool(live.get(ROSTER_IN_VIEW)) if live else False,
        "on_roster": live is not None,
        "attentive": bool(live.get(ROSTER_ATTENTIVE)) if live else None,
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
        # TASK 113 C.2: why this pid exists, in one place. `None` when the pid
        # predates the instrument, with the reason in `missing`.
        "minted": minted,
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
        # One line per person: the retired half of a merge is not a person.
        # BRIEF 826: nor is a row retired with no survivor -- an unnamed
        # stranger the nightly expired (`expired_unnamed_<day>`) or task 35's
        # phantom bank -- so the page neither lists nor counts it. Its own
        # page (`person`, by key) still reads it, reason and all.
        if _retired(row):
            continue
        out.append({
            "key": key,
            "name": row.get("label"),
            "display": _display(row.get("label"), None)[0],
            "enrolled_by": row.get("enrolled_by"),
            # Task 35 Part C.3: an anonymous row whose bank was cleared is
            # still listed -- it is left to the 14-day rule, not deleted --
            # and says so, so a reader is not left wondering why a person with
            # a pid has no prototypes.
            "retired_reason": _retired_reason(row),
            "pid": _pid_of(key, row),
            "prototypes": max(banked.get(_bank_key(row, key), 0),
                              banked.get(key, 0)),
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


# ==========================================================================
# 4. The reverse channel (task 34 Part A)
# ==========================================================================
#
# THE TWO ROUTES THE PI DERIVES FROM THE FACES URL, AND WHY THEY ARE NOT
# SYMMETRICAL.
#
# The robot builds both addresses by stripping a trailing `/faces.json` from
# `FACE_WIDE_SERVICE_URL` and appending a literal:
#
#   core_tools.py:269-274        base + "/object_bearing"          ?ref=
#   audio_coordinator.py:622-628 base + "/attention/refresh_target" ?long=1
#
# **Only the second carries the `/attention` prefix.** `docs/rules/perception.md`
# section 12's "Reverse channel" row writes `GET /attention/object_bearing?ref=`
# for both, and the debug server it cites dispatches `elif path ==
# "/object_bearing"` at `debug_http.py:170`. The rules file is a transcription
# and it is wrong here; the two literals above were read off the deployed Pi
# (`/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/`, read-only over
# ssh) and off `~/Repos/RRRobot`, which agree line for line. Serving
# `/attention/object_bearing` would have answered 404 on every `[LOOK:<object>]`
# the robot ever makes, into `logger.debug` on a box that writes no log.
#
# Both hang off the faces document's own parent, which for us is
# `/api/perception/`, so the deployed pair of URLs is:
#
#   GET /api/perception/object_bearing?ref=<label|key>
#   GET /api/perception/attention/refresh_target?long=<0|1>
#
# --------------------------------------------------------------------------
# WHAT THE PI ACTUALLY READS, WHICH IS LESS THAN WHAT IS SERVED
# --------------------------------------------------------------------------
#
# `_try_object_look` (core_tools.py:292-315) reads `found`, `bearing_conf`,
# `yaw_deg`, `n_matches`, `ambiguous`, `azimuth_deg` -- and refuses the turn
# when `yaw_deg is None or bearing_conf < 0.25` (`_OBJECT_LOOK_MIN_CONF`).
# `_idle_refresh_loop` (audio_coordinator.py:674-684) reads `found`, `yaw_deg`,
# `presence_confident`, `mode`, `ref`. Everything else in either document is
# diagnostic. The full shapes are served anyway, for `faces.json`'s reason: a
# field the document has always carried is not ours to retire inside a
# compatibility shim.
#
# --------------------------------------------------------------------------
# THE THREE QUANTITIES THE OLD SERVICE HAD AND THIS STORE DOES NOT
# --------------------------------------------------------------------------
#
# 1. **`bearing_conf` is persistence here, not the detection score.** RRRobot's
#    `ObjectEntity.bearing_conf` was the YOLO score at the tick the bearing was
#    stored. `brain/store/acl.py`'s `PERCEPTION` grant admits no score column,
#    so `perception/objects.py:433` writes `confidence = persistence` (rules 13)
#    and the score reaches neither `entities` nor the `object.enter` ledger row
#    (`objects.py:278-282` carries `persistence` too). Both are 0..1 and both
#    mean "how much do I trust this row", so the Pi's 0.25 floor still does its
#    job -- but it is now a floor on *how recently and steadily this was seen*
#    rather than on *how sure the detector was*. Live persistence is preferred
#    over the stored column when `room_now` still admits the object, which is
#    what `room()` already does for the same field.
# 2. **`elevation_rad` is always null.** `objects.py:435` writes `yaw` and
#    nothing else; `x`/`y`/`z` are never written (`IDENTITY_TF`). There is no
#    pitch anywhere in the store to serve.
# 3. **`description` is always null.** RRRobot filled it from a VLM
#    characterisation pass that this stack does not run.
#
# --------------------------------------------------------------------------
# THE EXPLORE SWEEP, WHICH HAD NO SOURCE AND NOW HAS ONE
# --------------------------------------------------------------------------
#
# RRRobot stamped `_explore_swept[bucket] = now` from `set_camera_pose`
# (`room_model.py:1248-1251`) -- the head's own commanded yaw. **We do not have
# that.** Body protocol v1 carries no gaze or head-pose frame (rules 12; and
# `room.py:617-637` on why `room_now.gaze` is empty), so the brain never learns
# where the head is pointing. The stand-in is the only sweep evidence the store
# holds: a bucket was last covered when perception last *saw* something whose
# bearing falls inside it. A bucket nothing has ever been seen in is "never
# swept", which is exactly the state RRRobot's `0.0` stamp put an unswept
# bucket in, and it wins `min()` the same way.
#
# The consequence is real and is not hidden: every bearing in this store is
# measured off the optical axis of a camera with a 98 deg HFOV
# (`detect_objects`/`pixel_scale`), so nothing is ever seen outside +-49 deg,
# so the buckets beyond that are permanently cold and explore will keep
# choosing the outermost reachable one. Under `long=0` the +-60 deg envelope
# leaves buckets 2..9 reachable and 2 and 9 (centres -70/+70 deg... see
# `_explore_bucket_centre`) are filtered out; under `long=1` the whole +-120 deg
# fan is reachable and the two end buckets will win until a head-pose frame
# exists. Phase 5's pushed gaze frame is what closes this.

#: RRRobot `room_model.py:95`: the fast-return glance envelope in degrees.
#: `debug_http.py:470` applies it as `yaw_max_rad` only when `long` is falsy;
#: `long=1` passes `None` and widens the clamp to `EXPLORE_RANGE_DEG`.
REFRESH_YAW_MAX_DEG = 60.0

#: RRRobot `room_model.py:98-99`: twelve buckets across +-120 deg of reach.
N_EXPLORE_BUCKETS = 12
EXPLORE_RANGE_DEG = 120.0
EXPLORE_RANGE_RAD = math.radians(EXPLORE_RANGE_DEG)

#: RRRobot `room_model.py:90-91`. Staleness is normalised by these, which is
#: what makes a person outrank an object long before a tie is reached: a person
#: is overdue at 30 s, an object at 120 s.
REVERIFY_HORIZON_OBJECT_S = 120.0
REVERIFY_HORIZON_PERSON_S = 30.0

#: RRRobot `room_model.py:93`: `presence_confident` is "any tracked person at
#: or above this persistence", the Phase-D voice gate's input.
PRESENCE_CONFIDENT_TH = 0.67

#: RRRobot `room_model.resolve_object_bearing`'s default (`room_model.py:1412`),
#: ~25 deg: another instance of the class pointing further away than this makes
#: the answer `ambiguous`. Informational -- the Pi still turns to `best`.
AMBIGUITY_TOL_RAD = 0.44

#: `perception/persistence.py:164`. RRRobot's `_in_view_grace_s`: an entity seen
#: this recently is still on camera and is not a glance target.
IN_VIEW_GRACE_S = 4.0

#: **The forget rule, on the READ side (task 36 Part C.2).**
#: `perception/persistence.py`'s `OBJECT_FORGET_TH` and `OBJECT_TTL_S`,
#: re-implemented here for the reason `OBJECT_CLASS_ALIASES` is: the brain
#: imports no perception module. `tests/contract/test_console_perception_views.py`
#: holds the two copies together.
#:
#: WHY THE ROUTE HAS TO APPLY IT AT ALL. RRRobot's `resolve_object_bearing`
#: filtered on `o.admitted` (`room_model.py:1429`) -- the LIVE model's word for
#: an entity it still held, and it held one only until the forget threshold.
#: Our `entities` table cannot delete (the store has four methods and none of
#: them is one), so `admitted` here is "was admitted once, ever", which is not
#: the same question. `perception/objects.py` writes `confidence = persistence`
#: and stops writing once it has recorded the row falling below the threshold,
#: so the answer is on the row: decay the stored confidence by the row's own
#: age and ask the same question the model would have asked.
#:
#: WHAT IT CHANGES FOR THE ROBOT, SAID PLAINLY. A `[LOOK:shelf]` for a shelf
#: last seen eleven hours ago used to be answered `found: true` with that
#: shelf's eleven-hour-old bearing. Every bearing in this store is measured off
#: the optical axis of a head the Pi pans closed-loop and the brain cannot
#: observe (rules 12), so an old bearing is not a stale direction, it is not a
#: direction: `perception/persistence.py`'s own words for the same premise are
#: "five minutes of confidently wrong directions". It is now `found: false`,
#: and the Pi falls through to the selector it already falls through to on
#: every `found: false` today (`core_tools._handle_look`).
OBJECT_FORGET_TH = 0.10
OBJECT_TTL_S = 60.0

#: TASK 113: **THE LOOK HORIZON, AS ONE CONSTANT.** How old a bearing may be and
#: still be offered as an answer, for every consumer of this route.
#:
#: Before this, the horizon was the EMERGENT PROPERTY OF TWO NUMBERS IN TWO
#: FILES: `look.py`'s age cap (an hour) and `OBJECT_CAP` below (a count of rows,
#: which becomes a time only when divided by the detector's row-churn rate).
#: gx10-1 measured that rate on the live table at 2026-09-28T06:07:04Z, on
#: pre-B.3 code: the newest 200 object rows spanned **82.8 minutes** across 18
#: distinct labels, ~2.4 new rows a minute, in a table of 30,619 object rows
#: against 881 person rows. So the row cap's horizon was ~4,970 s against this
#: 3,600 s -- the age cap decided, but by 38 %, and the row cap is not a
#: constant: at 3.3 rows a minute they cross, and past that the ROW COUNT
#: silently becomes the look horizon, under the stated hour, with no constant
#: recording it. That is `OBJECT_CAP` standing in for a time it never named.
#:
#: 3,600 s is task 34's own number, not a chosen one: its decision, asserted by
#: `test_when_every_instance_has_decayed_the_durable_row_still_answers`, is
#: "what a `[LOOK:desk]` an hour later has to work from". That bounds this cap
#: FROM BELOW -- a shorter one reverses a decision a green test holds.
#:
#: **NOT MEASURED against Ryan's room.** Nothing here has read how long his
#: furniture stays put. It is a floor with a reason, and his to move.
OBJECT_MAX_AGE_S = 3600.0

#: The row bound on the CANDIDATE query, once `OBJECT_MAX_AGE_S` above bounds it
#: by time. This is a SAFETY BOUND and no longer a horizon: at the 2.4 rows a
#: minute gx10-1 measured, an hour holds about 144 object rows, so 2,000 is
#: roughly fourteen hours of headroom and the row count cannot bind unless the
#: detector's churn passes ~33 rows a minute -- twelve times today's. If it ever
#: does, the age bound still decides and this number only costs rows scanned.
#:
#: Separate from `OBJECT_CAP`, deliberately: that one is the DISPLAY cap the room
#: and roster pages take off the top of `last_seen desc`, and raising it would
#: change what those pages show to fix what the look aims at.
OBJECT_BEARING_ROW_CAP = 2000

#: RRRobot `spatial.py:60`, `COMMANDED_YAW_SIGN = _sign_env(
#: "PRESENCE_COMMANDED_YAW_SIGN", -1.0)`. `command_yaw_deg` (`spatial.py:150`)
#: is `COMMANDED_YAW_SIGN * degrees(wrap_pi(azimuth))`, and the Pi feeds the
#: result straight into `look_yaw_with_hold` / `enter_refresh` without touching
#: the sign. **Nothing in `~/Repos/RRRobot` sets that variable**, so -1.0 is the
#: value the deployed service used. It is a calibration constant, not a
#: derivation -- if the head turns the wrong way, this is the one number to
#: flip, and `PERCEPTION_COMMANDED_YAW_SIGN` flips it without a code change.
COMMANDED_YAW_SIGN = -1.0 if str(
    os.environ.get("PERCEPTION_COMMANDED_YAW_SIGN", "-1")).strip().startswith("-") else 1.0

#: RRRobot's `_normalize_class` (`room_model.py:343`) and our carry of it
#: (`perception/detect_objects.py:105`, `ALIASES`). Reimplemented rather than
#: imported: the brain does not import `perception` anywhere and this module is
#: not the place to start. RRRobot's regex form is used because the query comes
#: from the robot's `[LOOK:(\w+)]` capture, which may carry underscores.
OBJECT_CLASS_ALIASES = {"laptop": "screen", "monitor": "screen",
                        "water_bottle": "bottle"}
_NORMALISE_RE = re.compile(r"[^a-z0-9]+")

#: `perception/room.py:172`. "the bearing in the identity TF" -- the brief's
#: words for the frame every bearing in this store is measured in.
IDENTITY_TF = "head_camera"

#: `PERCEPTION_OBJECT_BEARING_PERSONS`, task 35 Part H. **Off in code, and it
#: is meant to be** -- `BRAIN_MIND_PRESENCE_WAKES`' shape (`mind_loop/loop.py`):
#: the mechanism is built, tested and proved against the Pi's own parser, and
#: then armed deliberately by somebody who means it.
#:
#: WHY IT SHIPS OFF, WHICH IS THE PART A READER NEEDS. The robot's
#: `[LOOK:<x>]` handler tries this route FIRST and falls through to the
#: wide-attention selector on `found: false` (`core_tools._handle_look:344-365`
#: -> `selector.request_label` / `request_track_id`). That selector is live --
#: `/api/health.pulls` counted 142262 `faces.json` fetches, 141343 of them
#: found, between 06:00:36.941Z and 21:16Z on 2026-09-13 -- so `[LOOK:ryan]`
#: TODAY arms a tracker that holds his face off the faces feed. An answer from
#: us stops that fall-through: `_try_object_look` returns a result, and the
#: whole of the turn is one open-loop `look_yaw_with_hold(yaw_deg, 0.5, 2.5)`
#: -- 3 s, no lock, no re-acquire (proved, with the Pi's own module, in
#: `bench/35/gx10-1/part-h-pi-parser.json`). Answering for a person is
#: therefore a TRADE, not an improvement, until the Pi arms the selector on a
#: `kind: "person"` answer instead of turning open-loop (Pi-side item 14,
#: Phase 5's motion slice). That is what has to be true before this is flipped.
#:
#: WITH IT OFF the document is byte-identical to what task 34 served: a person
#: ref is `found: false` and `kind` is absent on every answer, so there is
#: nothing new for the Pi's parser to meet. WITH IT ON the roster answers, in
#: the object shape, and every answer carries `kind`.
#:
#: WHERE IT GOES. The BRAIN reads it, so it belongs in
#: `~/.config/hexapod/brain.env` -- the file `deploy/brain.service`'s
#: `EnvironmentFile=` points at -- and NOT in `perception.env`, which the
#: prefix invites and which the brain never reads. The prefix is this package's
#: convention for a perception-domain setting (`PERCEPTION_COMMANDED_YAW_SIGN`
#: four lines up, `PERCEPTION_MINT_CROPS_DIR` in `console/api.py`), and the
#: wrong-file mistake is the silent one, so it is written down here.
#:
#: The vocabulary is `mind_loop/loop.py`'s `flag()`: `1`, `true`, `yes`, `on`.
OBJECT_BEARING_PERSONS = str(
    os.environ.get("PERCEPTION_OBJECT_BEARING_PERSONS", "")
).strip().lower() in ("1", "true", "yes", "on")


def _normalise_token(value: Any) -> str:
    """Case and punctuation folded, WITHOUT the object alias table.

    The fold half of `_normalise_ref`. Task 35 Part H matches a person on it
    because the alias table is about detector classes: a person called Laptop
    is not a screen, and `[LOOK:Water Bottle]` must not reach somebody called
    Bottle. "Case-normalised the same way the object class is" is this much
    of the object rule and no more.
    """
    return _NORMALISE_RE.sub("_", str(value or "").strip().lower()).strip("_")


def _normalise_ref(ref: str, aliases: Any = None) -> str:
    """The fold, then the alias table, followed to the confirmed name.

    BRIEF 702c: THE LIVE TABLE FIRST. `aliases` is `room_now.object_aliases`
    (the fixed entries and the detector list's joins), laid over
    `OBJECT_CLASS_ALIASES`, which stands alone only when the room carries no
    table. Before 702c the fixed table was applied first and the live one
    after, so a join that re-routes a fixed alias (`monitor` -> `display`)
    was never reached. A chain is followed; a cycle stops."""
    table = dict(OBJECT_CLASS_ALIASES)
    if isinstance(aliases, Mapping):
        for alias, name in aliases.items():
            key, to = _normalise_token(alias), _normalise_token(name)
            if key and to:
                table[key] = to
    name, seen = _normalise_token(ref), set()
    while name in table and name not in seen:
        seen.add(name)
        name = table[name]
    return name


def _command_yaw_deg(azimuth_rad: float) -> float:
    """RRRobot `spatial.command_yaw_deg`, with its `wrap_pi`."""
    wrapped = (float(azimuth_rad) + math.pi) % (2.0 * math.pi) - math.pi
    if wrapped <= -math.pi:
        wrapped += 2.0 * math.pi
    return COMMANDED_YAW_SIGN * math.degrees(wrapped)


def _explore_bucket_for(azimuth_rad: float) -> int | None:
    """RRRobot `room_model._explore_bucket_for`, verbatim."""
    if abs(azimuth_rad) > EXPLORE_RANGE_RAD:
        return None
    frac = (azimuth_rad + EXPLORE_RANGE_RAD) / (2.0 * EXPLORE_RANGE_RAD)
    return min(N_EXPLORE_BUCKETS - 1, max(0, int(frac * N_EXPLORE_BUCKETS)))


def _explore_bucket_centre(index: int) -> float:
    """RRRobot `room_model._explore_bucket_center`, verbatim."""
    return -EXPLORE_RANGE_RAD + (index + 0.5) * (2.0 * EXPLORE_RANGE_RAD
                                                 / N_EXPLORE_BUCKETS)


def _bearing_of(row: Mapping[str, Any], live: Mapping[str, Any]) -> float | None:
    """The live bearing when the snapshot still carries one, else the column.

    `room()`'s rule, unchanged: `room_now` holds what the model decided this
    tick and `entities.yaw` holds what was last durable.

    `live` is a `roster[]` entry at one call site and an `objects[]` entry at
    the other; both spell the bearing the same and `row_keys` declares both,
    so the constant named here is the person one and the round-trip test
    pins the object one to the same string.
    """
    for value in (live.get(ROSTER_BEARING_RAD), row.get("yaw")):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        return float(value)
    return None


def _instance_of(key: Any) -> str | None:
    """`obj:<label>:<n>` -> `<n>` (`perception/objects.py:229`, `_mint`)."""
    if not isinstance(key, str):
        return None
    tail = key.rsplit(":", 1)[-1]
    return tail if tail and tail != key else None


def _persistence_now(row: Mapping[str, Any], live: Mapping[str, Any],
                     *, now: float) -> float:
    """What persistence would this object have, now?

    The live tick's number when the snapshot still carries the key, and
    otherwise the stored `confidence` decayed by the row's own age at
    `OBJECT_TTL_S` -- the writer's own rule (`perception/persistence.decay`),
    re-applied by the reader to a row whose writer has stopped updating it.
    A row with no `last_seen` cannot be decayed and keeps what it says, which
    is the same benefit of the doubt `_roster_admits` gives an unstamped row.
    """
    value = live.get("confidence") if live else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        value = row.get("confidence")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0
    if live:
        return max(0.0, min(1.0, float(value)))
    age = _age_s(row.get("last_seen"), now)
    if age is None:
        return max(0.0, min(1.0, float(value)))
    return max(0.0, min(1.0, float(value)) - (age / OBJECT_TTL_S))


def _located_objects(store: Any, snapshot: Mapping[str, Any] | None,
                     missing: list[str], *, now: float,
                     limit: int = OBJECT_CAP,
                     max_age_s: float | None = None,
                     forget_th: float | None = None) -> list[dict[str, Any]]:
    """Every object row that carries a bearing, with the live half folded in.

    RRRobot filtered on `o.admitted and o.azimuth_rad is not None`, where
    `admitted` was the live model's word. Here `entities` IS the admitted set --
    `ObjectsStage.entity_rows` writes "one row per ADMITTED object" and never
    deletes -- so the durable table is the candidate list and `admitted` becomes
    a per-row flag saying whether the current tick still holds it, exactly as
    `room()` reports it.
    """
    live = {o.get(OBJECT_KEY): o for o in ((snapshot or {}).get(ROOM_OBJECTS) or [])
            if isinstance(o, Mapping)}
    #: BRIEF 702b (d): a row's class is the name its label resolves to.
    aliases = (snapshot or {}).get(ROOM_OBJECT_ALIASES)
    out: list[dict[str, Any]] = []
    # TASK 113: THE AGE BOUND GOES IN THE STATEMENT, BEFORE `LIMIT`.
    # `store.query`'s `where` takes a one-entry operator dict (`store.py:361`),
    # so this is a SQL predicate and not a filter over the result. That is the
    # whole of why it works: an age filter applied in Python AFTER the row limit
    # would fix nothing at all, because the truncation is what loses the row.
    # Whoever simplifies this into a comprehension re-opens the defect.
    #
    # An object row with no `last_seen` is excluded by `>=`, where before it was
    # kept on the benefit of the doubt `_persistence_now` gives an unstamped row.
    # Named as a consequence: every writer of an object row stamps it
    # (`perception/objects.py`), so this should be the empty set, and a row that
    # cannot be aged cannot be held to an age.
    where: dict[str, Any] = {"kind": "object"}
    if max_age_s is not None:
        where["last_seen"] = {">=": _iso(now - float(max_age_s))}
    for row in _rows(store, "entities", missing, where=where,
                     order="last_seen desc", limit=limit):
        key = row.get("key")
        entry = live.get(key) or {}
        bearing = _bearing_of(row, entry)
        if bearing is None:
            continue
        # Task 36 C.3 retires a consolidated duplicate by pointing it at the
        # row that survived, the way migration 0012 retires a person's. A
        # retired row is not an instance, here or on the roster
        # (`context/blocks.py:_roster_admits`), or the consolidation would be
        # undone by the first reader that counted it.
        if str(row.get("merged_into") or "").strip():
            continue
        # TWO numbers, deliberately. `confidence` is what task 34 published as
        # `bearing_conf` and what the Pi's 0.25 floor is read against -- the
        # live tick's persistence when the snapshot has the key, else the
        # column as last written. `persistence_now` is the same number with
        # the row's own age decayed out of it, which is what says whether the
        # room model would still HOLD this object. Publishing the decayed one
        # as `bearing_conf` would have refused every memory answer at the Pi's
        # floor instead of answering it, which is a behaviour change task 34
        # decided against and C.2 is not reopening.
        confidence = entry.get("confidence") if entry else row.get("confidence")
        persistence_now = _persistence_now(row, entry, now=now)
        if forget_th is not None and persistence_now < forget_th:
            continue
        label = row.get("label") or entry.get("label")
        out.append({
            "key": key,
            "label": label,
            "class": (_normalise_ref(label, aliases)
                      if isinstance(label, str) else None),
            "instance": _instance_of(key),
            "azimuth_rad": bearing,
            "confidence": (float(confidence)
                           if isinstance(confidence, (int, float))
                           and not isinstance(confidence, bool) else 0.0),
            "persistence_now": persistence_now,
            "last_seen": row.get("last_seen"),
            "age_s": _age_s(row.get("last_seen"), now),
            "admitted": key in live,
            # TASK 111 D.1, migration 0017: the bearing through the head pose,
            # as the ROW recorded it, with the pose it used. Read off the row
            # and never recomputed here -- the brain has today's head yaw at
            # best, and this bearing may have been taken during another pan.
            #: The roster spells these three exactly so, and `row_keys`
            #: declares them: one geometry, one spelling, in both places.
            #: `body_yaw_deg` is NOT `ROSTER_YAW_DEG` -- this answer already
            #: has a `yaw_deg`, the camera-relative command angle the Pi's
            #: envelope is read against, so the compensated one needs a name
            #: of its own here and it says which frame it is in.
            "body_yaw_deg": _num_or_none(row.get("body_yaw_deg")),
            ROSTER_YAW_FRAME: row.get(ROSTER_YAW_FRAME) or IDENTITY_TF,
            ROSTER_HEAD_YAW_DEG: _num_or_none(row.get(ROSTER_HEAD_YAW_DEG)),
            ROSTER_POSE_AGE_S: _num_or_none(row.get(ROSTER_POSE_AGE_S)),
        })
    return out


def _num_or_none(value: Any) -> float | None:
    """A number, or None. `False` is not 0.0 here, as everywhere else."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


#: Task 35 Part H. `[LOOK:<x>]` is overwhelmingly a person: over the store's
#: life `SELECT COUNT(*) FROM turns WHERE role='assistant' AND text LIKE
#: '%[LOOK:%'` is 491 and the tags are nearly all `[LOOK:ryan]`, while 829
#: `pull_counters` rows on 2026-09-13 carry `last_ref "ryan"` and every one of
#: them was answered "no located object of that class" (results 35, "The
#: reverse channel's object look"). The roster is where a person's bearing is.
def _located_people(snapshot: Mapping[str, Any] | None, *,
                    now: float) -> list[dict[str, Any]]:
    """Every `room_now.roster[]` row that carries a bearing, in
    `_located_objects`' shape, so one ranking and one answer serve both.

    **The roster only.** `perception/room.py:_person` writes `bearing_rad` from
    the bbox it saw THIS tick and leaves it null when it saw none, so a row
    without one is a person the camera cannot place right now. `entities.yaw`
    is deliberately not a fallback here, where `room()` does fall back to it:
    a stale yaw would turn the head to where somebody used to be, and -- worse
    -- answering `found: true` at all is what stops the Pi falling through to
    its own person-look path (`core_tools._handle_look`), which tracks a person
    closed-loop off `faces.json` instead of turning open-loop once. No bearing
    means no answer means the robot keeps the behaviour it has today.

    `confidence` is the roster's `persistence`, not its face-match
    `confidence`: the object path's `bearing_conf` is persistence too
    (`perception/objects.py:433`), the Pi's 0.25 floor is read against that
    meaning, and a face-recognition score is a detection floor that belongs to
    the instrument that produced it.
    """
    out: list[dict[str, Any]] = []
    for entry in ((snapshot or {}).get(ROOM_ROSTER) or []):
        if not isinstance(entry, Mapping):
            continue
        bearing = entry.get(ROSTER_BEARING_RAD)
        if isinstance(bearing, bool) or not isinstance(bearing, (int, float)):
            continue
        key = entry.get("key")
        identity = entry.get("identity")
        pid = entry.get("pid") or _pid_of(key)
        confidence = entry.get(ROSTER_PERSISTENCE)
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            confidence = entry.get("confidence")
        age = entry.get(ROSTER_LAST_SEEN_AGE_S)
        if isinstance(age, bool) or not isinstance(age, (int, float)):
            age = _age_s(entry.get("last_seen"), now)
        out.append({
            "key": key,
            "identity": identity if isinstance(identity, str) and identity.strip()
                        else None,
            "pid": pid if isinstance(pid, str) and pid else None,
            # What `[LOOK:<x>]` may say to reach this row: the identity or the
            # pid, folded. The dwell wake asks for the pid by name -- rules 7's
            # `unknown:<pid>:dwell` and `mind_loop/presence.py`'s `DWELL_RE`,
            # `\[LOOK:([A-Za-z0-9_\-]{1,24})\]` -- so an unknown person is
            # reachable by the only token the robot has been given for them.
            "refs": {t for t in (_normalise_token(identity), _normalise_token(pid))
                     if t},
            "azimuth_rad": float(bearing),
            "confidence": (float(confidence)
                           if isinstance(confidence, (int, float))
                           and not isinstance(confidence, bool) else 0.0),
            "last_seen": entry.get("last_seen"),
            "age_s": age,
            #: TASK 111 D.1. The roster has carried these four since task 38
            #: E.2 (`room.py:864-867`); they are read here so that `look.py`
            #: reads ONE shape for a person and for an object. A second shape
            #: for the same question is how one of them ends up compensated and
            #: the other not.
            "body_yaw_deg": _num_or_none(entry.get(ROSTER_YAW_DEG)),
            ROSTER_YAW_FRAME: entry.get(ROSTER_YAW_FRAME) or IDENTITY_TF,
            ROSTER_HEAD_YAW_DEG: _num_or_none(entry.get(ROSTER_HEAD_YAW_DEG)),
            ROSTER_POSE_AGE_S: _num_or_none(entry.get(ROSTER_POSE_AGE_S)),
        })
    return out


def _most_salient(matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """RRRobot's `(bearing_conf, last_bearing_ts)` descending, both branches."""
    return sorted(matches,
                  key=lambda m: (m["confidence"], _epoch(m["last_seen"]) or 0.0),
                  reverse=True)


def _ambiguous(matches: list[dict[str, Any]], best: dict[str, Any],
               tol_rad: float) -> bool:
    """Another match pointing further than `tol_rad` from `best`
    (`room_model.py:1412`). Informational: the Pi turns to `best` regardless."""
    return any(
        abs((m["azimuth_rad"] - best["azimuth_rad"] + math.pi) % (2.0 * math.pi)
            - math.pi) > tol_rad
        for m in matches[1:])


# ------------------------------------------------- 4.1 [LOOK:<object>]


def object_bearing(store: Any, ref: str, *, now: float | None = None,
                   ambiguity_tol_rad: float = AMBIGUITY_TOL_RAD,
                   object_limit: int = OBJECT_BEARING_ROW_CAP,
                   max_age_s: float | None = OBJECT_MAX_AGE_S,
                   persons: bool | None = None) -> dict[str, Any]:
    r"""One egocentric bearing for `[LOOK:<ref>]`, in RRRobot's shape.

    `room_model.resolve_object_bearing` (`room_model.py:1411-1452`) plus the two
    fields `debug_http._send_object_bearing` (`debug_http.py:446-462`) adds on
    the way out, `yaw_deg` and `azimuth_deg`. Ranked `(confidence, last_seen)`
    descending -- RRRobot's `(bearing_conf, last_bearing_ts)` -- so several
    instances of one class resolve to the most salient rather than to a refusal.

    **TASK 36 PART C.2: `n_matches` COUNTS INSTANCES, NOT SIGHTINGS.**
    Three changes, and between them the `ambiguous: true` of results 35:

      * `perception/objects.py` now associates a re-sighting to the row it
        belongs to (C.1), so a row IS an instance rather than a sighting;
      * a row retired into another by C.3's consolidation is not a second
        instance -- `merged_into` is honoured here as it is on the roster;
      * a row the room model would have forgotten does not make a live answer
        ambiguous. When ANY instance of the class is still located, only the
        located ones are ranked and counted; when none is, the durable rows
        answer exactly as they did in task 34, and `located: false` says so.

    On the live table at 2026-09-13 `ref=shelf` answered `found: true,
    ambiguous: true, n_matches 23` for a room with one shelf
    (`SELECT COUNT(*) FROM entities WHERE kind='object' AND label='shelf'`:
    64 rows).

    `ambiguous` is informational and never a refusal: the Pi turns to `best`
    regardless and gates only on `bearing_conf` (`core_tools.py:302-306`).

    The brief asks for "by label or id" where RRRobot matched the class alone.
    The entity key is accepted as well as the class, which is additive -- the
    robot's `[LOOK:(\w+)]` capture can only ever send a class token, and an
    `obj:shelf:156` key cannot collide with one.

    **Task 35 Part H: a person answers too, in this same shape.** `class` is
    the identity (the pid when there is no name), `object_id`/`instance_id`
    are the roster row's key and pid, `last_bearing_age_s` is the roster's
    `last_seen_age_s`, and the bearing is the roster's `bearing_rad`. The Pi's
    parser reads `found`, `bearing_conf`, `yaw_deg`, `n_matches`, `ambiguous`
    and `azimuth_deg` (`core_tools._try_object_look`) and needs no change; its
    60 deg envelope applies unaltered because `yaw_deg` is derived here the
    one way it has always been derived.

    **Precedence: an object first, the roster second.** The two namespaces are
    the detector's class labels and the room's identities plus 6-hex pids, so
    a collision needs a person named after a COCO class; object-first is the
    strictly additive rule -- every ref that resolves today keeps exactly the
    answer it gives today, and Part H can only turn a `found: false` into a
    `found: true`. It cannot regress a `[LOOK:<object>]` the head already
    follows, which a person-first rule could the first time somebody is called
    Bear. The cost is the mirror case, a person whose name IS a class: they
    resolve to the furniture, `kind` says which branch answered, and that is
    recorded in `docs/contracts/console-api.md` rather than guessed at.

    `found: false` still says "no located object of that class" -- the old
    service's words (`debug_http.py`), kept because the Pi falls through on
    `found` and never reads `reason`, and changing it would say the roster was
    not searched when it was.

    **The person branch is off unless `OBJECT_BEARING_PERSONS` says otherwise**
    (`PERCEPTION_OBJECT_BEARING_PERSONS`; see the constant for why, which is
    that a `found: true` costs the robot the tracker it has today). `persons`
    overrides it for one call, which is how a test or a harness holds both
    states without an environment. **Off is byte-identical to task 34**: the
    roster is not consulted and `kind` is not served at all -- a field that
    appeared only in one of the two states would be the parser surprise the
    flag exists to avoid.
    """
    at = _now() if now is None else float(now)
    missing: list[str] = []
    token = str(ref or "").strip()
    people_enabled = OBJECT_BEARING_PERSONS if persons is None else bool(persons)

    snapshot = _state(store, ROOM_STATE_KEY, missing)
    #: BRIEF 702b (d): THE LOOK-AT TOOL RESOLVES ALIASES. `[LOOK:monitor]`
    #: and `[LOOK:model_rocket]` reach the thing under its confirmed name,
    #: and `class` on the answer IS that name.
    #: BRIEF 702c: through the live table first, the fixed one beneath it.
    normalised = _normalise_ref(token, (snapshot or {}).get(ROOM_OBJECT_ALIASES))
    located = _located_objects(store, snapshot, missing, now=at,
                               limit=object_limit, max_age_s=max_age_s)
    matches = [o for o in located
               if (normalised and o["class"] == normalised) or o["key"] == token]
    # Task 36 C.2, and it is TWO layers on purpose. The instances the room
    # model still holds are the answer when there are any -- that is RRRobot's
    # `o.admitted` filter, asked of a table that cannot delete -- and the
    # durable rows are still the answer when there are none, which is task 34's
    # decision ("what a `[LOOK:desk]` an hour later has to work from") and not
    # this slice's to reverse. What changes is that a row the model would have
    # forgotten can no longer make a live answer `ambiguous`.
    fresh = [o for o in matches if o["persistence_now"] >= OBJECT_FORGET_TH]
    matches = fresh or matches

    if not matches and people_enabled:
        # Part H: the roster, in the same shape. Reached only when no object
        # of that class is located, which is the precedence the docstring
        # argues for and the reason nothing task 34 answers can change here.
        folded = _normalise_token(token)
        people = [p for p in _located_people(snapshot, now=at)
                  if (folded and folded in p["refs"]) or p["key"] == token]
        if people:
            people = _most_salient(people)
            best = people[0]
            return {
                "found": True,
                "ambiguous": _ambiguous(people, best, ambiguity_tol_rad),
                "ref": token,
                "kind": "person",
                # The identity, as the person is called, not folded: the fold
                # is how the ref REACHES the row, not what the row is named.
                "class": best["identity"] or best["pid"],
                "azimuth_rad": best["azimuth_rad"],
                "elevation_rad": None,
                "bearing_conf": round(best["confidence"], 3),
                "n_matches": len(people),
                "description": None,
                "object_id": best["key"],
                "instance_id": best["pid"],
                "last_bearing_age_s": best["age_s"],
                "yaw_deg": round(_command_yaw_deg(best["azimuth_rad"]), 1),
                "azimuth_deg": round(math.degrees(best["azimuth_rad"]), 1),
                # A roster row IS the live tick's admission, by construction.
                "admitted": True,
                "frame": IDENTITY_TF,
                # TASK 111 D.1, and the same four keys the object answer
                # carries: `look.py` reads one shape for both.
                "body_yaw_deg": best["body_yaw_deg"],
                ROSTER_YAW_FRAME: best[ROSTER_YAW_FRAME],
                ROSTER_HEAD_YAW_DEG: best[ROSTER_HEAD_YAW_DEG],
                ROSTER_POSE_AGE_S: best[ROSTER_POSE_AGE_S],
                "missing": missing,
            }
    if not matches:
        return {"found": False, "ref": token, "class": normalised,
                "reason": "no located object of that class",
                "frame": IDENTITY_TF, "missing": missing}

    matches = _most_salient(matches)
    best = matches[0]
    ambiguous = _ambiguous(matches, best, ambiguity_tol_rad)

    answer = {
        "found": True,
        "ambiguous": ambiguous,
        "ref": token,
        "class": normalised,
        "azimuth_rad": best["azimuth_rad"],
        "elevation_rad": None,
        "bearing_conf": round(best["confidence"], 3),
        "n_matches": len(matches),
        "description": None,
        "object_id": best["key"],
        "instance_id": best["instance"],
        "last_bearing_age_s": best["age_s"],
        "yaw_deg": round(_command_yaw_deg(best["azimuth_rad"]), 1),
        "azimuth_deg": round(math.degrees(best["azimuth_rad"]), 1),
        "admitted": best["admitted"],
        # Task 36 C.2. `admitted` says the LIVE tick has this key in
        # `room_now.objects`; `located` says the room model would still hold
        # it -- above `OBJECT_FORGET_TH` once the stored confidence is decayed
        # by the row's own age. False is an answer from memory: the class is
        # known and every instance of it has decayed, so the bearing is the
        # last one recorded and not a fresh one. Served on every object
        # answer, in both states of `OBJECT_BEARING_PERSONS`, so no parser
        # ever meets a field that comes and goes.
        "located": bool(fresh),
        "frame": IDENTITY_TF,
        # TASK 111 D.1. `yaw_deg` above is CAMERA-relative and stays so for
        # ever: the Pi's parser is a second consumer whose 60-degree envelope
        # is read against it (`:1432-1435`), and changing it would move that
        # envelope under a reader this repo does not own.
        #
        # These four are the compensated angle beside it, as the ROW recorded
        # it at the tick the bearing was taken. `yaw_frame` is what a consumer
        # reads to know which one it has: `body` when the row carries a pose,
        # `head_camera` when it does not. **A consumer that reads
        # `body_yaw_deg` without checking `yaw_frame` is task 111 D.6's defect
        # written a second time** -- and a consumer that adds the CURRENT head
        # yaw to `yaw_deg` is it written a third time, because this bearing may
        # have been recorded during a different pan and `located: false` says
        # the answer came from memory.
        "body_yaw_deg": best["body_yaw_deg"],
        ROSTER_YAW_FRAME: best[ROSTER_YAW_FRAME],
        ROSTER_HEAD_YAW_DEG: best[ROSTER_HEAD_YAW_DEG],
        ROSTER_POSE_AGE_S: best[ROSTER_POSE_AGE_S],
        "missing": missing,
    }
    if people_enabled:
        # Only ever served in the state that can also answer `kind: "person"`;
        # see the docstring on why "off" has to mean task 34's exact bytes.
        answer["kind"] = "object"
    return answer


# --------------------------------------------------- 4.2 the idle glance


def person_last_bearing(store: Any, who: str, *,
                        now: float | None = None) -> dict[str, Any] | None:
    """BRIEF 473: where `who` (a roster key, `id:<name>`) was LAST SEEN, or None.

    Decision 182 (Ryan: "It should always attempt to look in the direction the
    person it is addressing was last seen if speaking up"), under decision 83:
    NO FRESHNESS WINDOW. The live roster's bearing when the room places him this
    tick, else the newest durable `entities` row for that identity (his own
    row, or a retired row forwarding to it, newest `last_seen` first) that
    carries a yaw, WHATEVER ITS AGE -- the fallback `_located_people`
    deliberately refuses, because this caller asks for exactly the place he
    used to be.

    The yaw is read the way `body.look.look_at_for` reads one: the body frame
    when the source says `body` and carries `body_yaw_deg` (no arithmetic, the
    D.6 rule), else the camera-relative bearing as a command yaw, through
    today's head pose only for a live roster bearing (a remembered one may have
    been taken during another pan). None when no bearing for him was ever
    stored: the head is never turned toward an absence.
    """
    key = str(who or "").strip()
    if not key:
        return None
    at = _now() if now is None else float(now)
    missing: list[str] = []
    snapshot = _state(store, ROOM_STATE_KEY, missing)
    for entry in ((snapshot or {}).get(ROOM_ROSTER) or []):
        if not isinstance(entry, Mapping) or entry.get("key") != key:
            continue
        bearing = _num_or_none(entry.get(ROSTER_BEARING_RAD))
        if bearing is None:
            continue
        if (entry.get(ROSTER_YAW_FRAME) == "body"
                and _num_or_none(entry.get(ROSTER_YAW_DEG)) is not None):
            yaw, frame = float(entry[ROSTER_YAW_DEG]), "body"
        else:
            yaw, frame = _command_yaw_deg(bearing), IDENTITY_TF
            head = head_yaw_now(store, at)
            if head is not None:
                yaw, frame = head_camera_to_body_deg(yaw, head), "body"
        age = _num_or_none(entry.get(ROSTER_LAST_SEEN_AGE_S))
        return {"yaw_deg": round(yaw, 1), "pitch_deg": 0.0, "frame": frame,
                "source": "roster", "key": key,
                "age_s": age if age is not None else _age_s(entry.get("last_seen"), at)}
    rows = (_rows(store, "entities", missing, where={"key": key}, limit=1)
            + _rows(store, "entities", missing, where={"merged_into": key},
                    order="last_seen desc", limit=8))
    rows = [r for r in rows if r.get("kind") in (None, "person")]
    rows.sort(key=lambda r: str(r.get("last_seen") or ""), reverse=True)
    for row in rows:
        body = _num_or_none(row.get("body_yaw_deg"))
        if row.get(ROSTER_YAW_FRAME) == "body" and body is not None:
            yaw, frame = body, "body"
        else:
            raw = _num_or_none(row.get("yaw"))
            if raw is None:
                continue
            yaw, frame = _command_yaw_deg(raw), IDENTITY_TF
        return {"yaw_deg": round(yaw, 1), "pitch_deg": 0.0, "frame": frame,
                "source": "entities", "key": str(row.get("key") or key),
                "age_s": _age_s(row.get("last_seen"), at)}
    return None


def refresh_target(store: Any, *, long_: bool = False, now: float | None = None,
                   people_limit: int = PEOPLE_CAP,
                   object_limit: int = OBJECT_CAP) -> dict[str, Any]:
    """What to glance at to keep the world model fresh, in RRRobot's shape.

    `room_model.refresh_target` (`room_model.py:1461-1517`) plus
    `debug_http._send_refresh_target`'s (`debug_http.py:464-481`) `yaw_deg`
    clamp and `azimuth_deg`.

    **The order is not the one the brief describes.** The brief (task 34 Part A,
    and the parent's restatement) says "preferring an attentive person, then the
    freshest object, then an explore bucket". The service does none of those
    three things:

    * the pick is the **most overdue** entity, by `age / horizon`, not the
      freshest -- a *fresh* object is the one that least needs re-looking at;
    * `attentive` is never read by `refresh_target`, on either side of it.
      A person outranks an object because `REVERIFY_HORIZON_PERSON_S` is 30 s
      against 120 s, so a person goes overdue four times sooner; `kind_rank`
      breaks an exact staleness tie in a person's favour and that is the whole
      of the preference;
    * an entity still inside `IN_VIEW_GRACE_S` is skipped entirely -- the target
      is an **off-camera** thing to go and re-verify, not the thing in frame.

    `attentive` is carried on a person candidate anyway (the store has it, on
    `room_now.roster[]`) so a future consumer can see it, but nothing here
    orders on it. Changing the order to the brief's would change where the head
    goes; recording the difference is the smaller error.
    """
    at = _now() if now is None else float(now)
    missing: list[str] = []
    long_ = bool(long_)
    yaw_max_rad = None if long_ else math.radians(REFRESH_YAW_MAX_DEG)
    cap_deg = EXPLORE_RANGE_DEG if long_ else REFRESH_YAW_MAX_DEG

    snapshot = _state(store, ROOM_STATE_KEY, missing)
    roster = {r.get("key"): r for r in ((snapshot or {}).get(ROOM_ROSTER) or [])
              if isinstance(r, Mapping)}

    # (staleness, kind_rank, candidate) -- RRRobot's tuple, object 0, person 1.
    cands: list[tuple[float, int, dict[str, Any]]] = []
    swept: list[float] = [0.0] * N_EXPLORE_BUCKETS

    def _sweep(azimuth_rad: float, seen_at: float | None) -> None:
        """No head pose exists (see the section header): a bucket counts as
        swept when perception last saw something inside it."""
        if seen_at is None:
            return
        bucket = _explore_bucket_for(azimuth_rad)
        if bucket is not None and seen_at > swept[bucket]:
            swept[bucket] = seen_at

    for obj in _located_objects(store, snapshot, missing, now=at, limit=object_limit):
        age = obj["age_s"]
        _sweep(obj["azimuth_rad"], _epoch(obj["last_seen"]))
        if age is None or age <= IN_VIEW_GRACE_S:
            continue
        if yaw_max_rad is not None and abs(obj["azimuth_rad"]) > yaw_max_rad:
            continue
        cands.append((age / REVERIFY_HORIZON_OBJECT_S, 0, {
            "kind": "object", "ref": obj["label"], "azimuth_rad": obj["azimuth_rad"],
            "elevation_rad": None, "last_seen_age_s": age,
            "horizon_s": REVERIFY_HORIZON_OBJECT_S, "object_id": obj["key"],
            "instance_id": _instance_of(obj["key"]), "description": None,
            "admitted": obj["admitted"]}))

    # RRRobot's `_presence_confident_locked` (`room_model.py:1454-1459`) scans
    # the LIVE people model, so this scans the roster and not the durable
    # table: a person with no `entities` row yet still counts, and a row for
    # somebody who left does not.
    confident = any(
        isinstance(r.get(ROSTER_PERSISTENCE), (int, float))
        and not isinstance(r.get(ROSTER_PERSISTENCE), bool)
        and float(r[ROSTER_PERSISTENCE]) >= PRESENCE_CONFIDENT_TH
        for r in roster.values())

    person_rows = [r for r in _rows(store, "entities", missing,
                                    where={"kind": "person"},
                                    order="last_seen desc", limit=people_limit)
                   # Task 34 Part C: a retired row is the same person as the
                   # row it points at, so it must not be a second glance
                   # target at the same bearing. BRIEF 826: nor is a row
                   # retired with no survivor a glance target at all.
                   if not _retired(r)]
    seen_keys = {r.get("key") for r in person_rows}
    for row in person_rows + [dict(r) for k, r in roster.items() if k not in seen_keys]:
        key = row.get("key")
        entry = roster.get(key) or {}
        azimuth = _bearing_of(row, entry)
        if azimuth is None:
            continue
        last_seen = entry.get("last_seen") or row.get("last_seen")
        age = (entry.get(ROSTER_LAST_SEEN_AGE_S) if isinstance(entry.get(ROSTER_LAST_SEEN_AGE_S),
                                                          (int, float))
               else _age_s(last_seen, at))
        _sweep(azimuth, _epoch(last_seen))
        if age is None or age <= IN_VIEW_GRACE_S:
            continue
        if yaw_max_rad is not None and abs(azimuth) > yaw_max_rad:
            continue
        cands.append((float(age) / REVERIFY_HORIZON_PERSON_S, 1, {
            "kind": "person", "ref": row.get("label") or entry.get("identity") or key,
            "azimuth_rad": azimuth, "elevation_rad": None,
            "last_seen_age_s": round(float(age), 3),
            "horizon_s": REVERIFY_HORIZON_PERSON_S,
            "identity": row.get("label") or entry.get("identity"),
            "key": key, "pid": _pid_of(key, row) or entry.get("pid"),
            "attentive": (bool(entry[ROSTER_ATTENTIVE])
                          if ROSTER_ATTENTIVE in entry else None)}))

    overdue = max(cands, key=lambda c: (c[0], c[1])) if cands else None
    if overdue is not None and overdue[0] >= 1.0:
        answer = {"found": True, "mode": "reverify", "staleness": round(overdue[0], 2),
                  "presence_confident": confident, **overdue[2]}
    else:
        reachable = [i for i in range(N_EXPLORE_BUCKETS)
                     if yaw_max_rad is None
                     or abs(_explore_bucket_centre(i)) <= yaw_max_rad]
        index = min(reachable, key=lambda i: swept[i]) if reachable else 0
        answer = {"found": True, "mode": "explore", "kind": "sector",
                  "ref": f"sector{index}", "azimuth_rad": _explore_bucket_centre(index),
                  "presence_confident": confident,
                  "last_swept_age_s": (round(at - swept[index], 1)
                                       if swept[index] else None)}

    yaw = _command_yaw_deg(answer["azimuth_rad"])
    answer["yaw_deg"] = round(max(-cap_deg, min(cap_deg, yaw)), 1)
    answer["azimuth_deg"] = round(math.degrees(answer["azimuth_rad"]), 1)
    answer["long"] = long_
    answer["yaw_envelope_deg"] = cap_deg
    answer["frame"] = IDENTITY_TF
    answer["missing"] = missing
    return answer


__all__ = [
    "AMBIGUITY_TOL_RAD",
    "BANK_SLOTS",
    "COMMANDED_YAW_SIGN",
    "DEFAULT_HOURS",
    "EXPLORE_RANGE_DEG",
    "EXPLORE_RANGE_RAD",
    "FAULT_STATES",
    "IDENTITY_TF",
    "IN_VIEW_GRACE_S",
    "MAX_HOURS",
    "N_EXPLORE_BUCKETS",
    "OBJECT_BEARING_PERSONS",
    "PRESENCE_CONFIDENT_TH",
    "PROTOTYPE_FIELDS",
    "REFRESH_YAW_MAX_DEG",
    "REVERIFY_HORIZON_OBJECT_S",
    "REVERIFY_HORIZON_PERSON_S",
    "UNINTRODUCED",
    "WAKE_SOURCES",
    "faults",
    "head_camera_to_body_deg",
    "head_yaw_now",
    "object_bearing",
    "people",
    "person",
    "refresh_target",
    "room",
]

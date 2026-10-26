"""`GET /api/overview`: one composite poll for the Organism View's badges.

TASK 112 B.1. The console's map wants one number per domain at a glance, and
today that costs a page seven or eight separate calls. This is the one call.

**THE RULES THIS ROUTE IS BUILT UNDER, and each of them is load-bearing:**

* **Every field comes from a table or state key that EXISTS TODAY.** Nothing
  here asks a writer to start writing. A field whose writer does not exist is
  `null` and says why in `absent` -- never a zero, never an empty string, never
  a plausible-looking stand-in. A badge showing 0 because nobody writes the
  number is worse than a badge showing nothing, because 0 is a reading.
* **One query per table at most.** The `state` table's many keys arrive in a
  single `IN` read, not one read per key; `entities`, `runs` and `ledger` are
  one each. Four queries answer seven domains.
* **Read-only, and it never blocks the turn path.** No write, not even a
  `source: console` row on the way out, and the caller holds a `Semaphore` that
  sheds with 503 rather than queueing behind the robot's own work.
* **No text of Ryan's, in any field.** Counts, stamps, labels, lengths and
  enumerated states only. `objects_n` is a count; the objects' names are not
  here. That is the task's hazard and it is why several obvious-looking fields
  below carry a length instead of a value.

**Ages, not timestamps, for the things a badge shows.** `room_age_s` rather
than `room_ts`: the page wants "how stale is this" and computing it client-side
would put the browser's clock in the answer. The raw stamp is on the domain's
own route for anyone who needs it.
"""

from __future__ import annotations

import datetime as _dt
import logging
from collections.abc import Mapping
from typing import Any

log = logging.getLogger(__name__)

#: The `state` keys this route reads, in ONE query. Adding a key here costs
#: nothing; adding a query does.
STATE_KEYS = (
    "room_now", "mute", "rest", "body_pose",
    #: TASK 228: THE ADDRESSING STATE, AND THIS LINE IS WHY IT IS READABLE AT
    #: ALL. This read is a key WHITELIST, so a row the brain writes is
    #: invisible to the whole console until its key is named here -- the fault
    #: this repo has recorded twice from the other side (a reader's whitelist
    #: dropping the field that answers the question). The state machine
    #: persists `social.addressing` on every gated voice turn; without this
    #: line the badge below would publish `null` with a reason that was false.
    "social.addressing",
    "mind.mood", "mind.drives", "mind.route", "mind.intent",
    "mind.preoccupation", "mind.rhythm_now", "mind.becoming",
    "mind.episodic", "mind.people", "mind.rest_beats",
    #: `mind.engagement` was here and is gone: nothing writes it, so it only
    #: ever widened this query's `where` for a row that cannot exist.
)

#: The ledger SOURCE whose rows carry these events. `ledger`'s columns are
#: `id, ts, writer, source, json` -- there is NO `event` column, the event name
#: lives inside the json payload (`store.md:103`). So the one read filters on
#: `source`, which is a real column and therefore indexed, and the events are
#: picked out of the payload in Python. Filtering on a column that does not
#: exist raises `ColumnError`, which is how this was caught rather than
#: silently returning nothing.
LEDGER_SOURCE = "perception"
#: The event names inside that source's payloads that a badge reads.
#: TASK 112 B.5: `"describe"` IS NOT AN EVENT NAME. The only `describe` in the
#: perception tree is a METHOD on its stages -- 32 of them, in 21 files
#: (`grep -c '^    def describe(self)' perception/src/perception/*.py`,
#: measured 2026-10-26); `perception/src/perception/room.py`'s `RoomStage` and
#: `perception/src/perception/gaze.py`'s stages are three of them -- and
#: nothing writes a ledger row under that event -- so `describes_per_min` counted
#: a name that cannot occur and published 0.0 as a rate. SEV's describe writes
#: `sev_call` (results 106's per-describe row), which is already in this list, so
#: the rate reads THAT.
LEDGER_EVENTS = ("gist_call", "sev_call", "sev_event", "camera_fault")

#: How far back the rate fields look. A minute is too short to be stable and a
#: day is not "now"; five minutes is what the map's badge means by "lately".
RATE_WINDOW_S = 300.0

#: The ledger read's row cap. The window above at a generous 10 rows/s would be
#: 3,000; 4,000 leaves headroom and still bounds the read.
LEDGER_CAP = 4000
#: `entities` and `runs` caps. Both are counted, not listed.
ENTITY_CAP = 5000
RUN_CAP = 2000


def _rows(store: Any, table: str, failed: set[str], **kw: Any) -> list[dict[str, Any]]:
    """Rows, and `table` added to `failed` when the read did not happen.

    **THE FAILURE HAS TO BE DISTINGUISHABLE FROM AN EMPTY TABLE**, and the
    first version of this file got that wrong: it returned `[]` either way, so
    a count over an unreadable table published `0` -- a reading -- for
    "unknown". That is the exact failure `absent` exists to prevent, committed
    by the module that defines it. A store missing the table entirely (an old
    migration, a partial fixture) is not a robot with no objects in the room.
    """
    try:
        return list(store.query(table, **kw))
    except Exception:  # noqa: BLE001 - a badge shows what it can and says the rest
        failed.add(table)
        log.warning("console: %s could not be read for the overview", table,
                    exc_info=True)
        return []


def _epoch(value: Any) -> float | None:
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _age(ts: Any, now: float) -> float | None:
    """Seconds since `ts`, or None. Never negative: a stamp from the future is
    a clock fault, and 0 would hide it."""
    at = _epoch(ts)
    if at is None:
        return None
    return round(max(0.0, now - at), 1)


def _payload(row: Any) -> dict[str, Any]:
    """The row's json when it is a MAPPING, else `{}`.

    **AND `{}` IS A LIE FOR A SCALAR-VALUED KEY, WHICH IS HOW B.5's LIVE DEFECT
    WORKED.** `state.mute`'s json is the bare boolean (`body/mute.py`), so this
    returned `{}`, the reader asked it for `muted`, got None, and published
    `False` -- unmuted, while the microphone was muted -- with no `absent` reason
    either, because False is not None.

    So the coercion stays -- every other consumer here wants a mapping, and of
    the fifteen `STATE_KEYS` only `mute` is scalar (checked against the writers:
    `beeps`, `volume` and `session_id` are the store's other scalar keys and none
    is read here). A scalar key is read through its OWN writer's reader instead;
    `_muted_of` is that, and the next such key gets the same treatment rather
    than a `.get` on this `{}`.
    """
    body = (row or {}).get("json")
    return body if isinstance(body, dict) else {}



def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _preoccupation_badge(row: Any, now: float) -> dict[str, Any]:
    """How many concerns and how recently one moved. Never a length, never text.

    TASK 112 B.5 / D6. `mind/preoccupation.py` writes `concerns[]` of
    `{id, concern, beat_ids, strength, born, last}`; `concern` is Ryan's words.
    `last` is the newest touch on each, so the badge's age is the freshest of
    them -- which is the question "is there something on its mind right now".
    """
    concerns = row.get("concerns") if isinstance(row, dict) else None
    if not isinstance(concerns, list) or not concerns:
        return {"present": False, "n": 0, "age_s": None}
    stamps = [_epoch_of(c.get("last")) for c in concerns if isinstance(c, dict)]
    freshest = max((t for t in stamps if t is not None), default=None)
    return {
        "present": True,
        "n": len(concerns),
        "age_s": None if freshest is None else round(max(0.0, now - freshest), 3),
    }


def _epoch_of(value: Any) -> float | None:
    """A `last` stamp as an epoch. The writer stores a float; an ISO string is
    accepted because `_age` has always taken both and a badge is not the place
    to be strict about which the writer chose."""
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        try:
            return _dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    return None


def _muted_of(state_rows: Any) -> bool | None:
    """The mute, through `body/mute.py`'s own reader. See `act.muted`."""
    from ..body.mute import MUTE_STATE_KEY, muted_from_row

    for row in state_rows or ():
        if row.get("key") == MUTE_STATE_KEY:
            return muted_from_row(row)
    return None


def overview(store: Any, *, now: float | None = None) -> dict[str, Any]:
    """One key per domain, every field sourced or `null` with its reason."""
    now = float(now if now is not None else _dt.datetime.now(_dt.UTC).timestamp())
    absent: dict[str, str] = {}
    #: Tables whose read did not happen, so a count over them is `null` and
    #: never 0.
    failed: set[str] = set()

    # ---- the four reads -------------------------------------------------
    state_rows = _rows(store, "state", failed, where={"key": list(STATE_KEYS)})
    state = {r.get("key"): _payload(r) for r in state_rows}
    entities = _rows(store, "entities", failed, limit=ENTITY_CAP)
    runs = _rows(store, "runs", failed, order="id desc", limit=RUN_CAP)
    ledger = _rows(store, "ledger", failed, where={"source": LEDGER_SOURCE},
                   order="id desc", limit=LEDGER_CAP)
    for table in sorted(failed):
        absent[f"_table.{table}"] = (
            f"the `{table}` table could not be read, so every field derived "
            f"from it is null rather than zero")

    def _event(row: Mapping[str, Any]) -> str:
        body = row.get("json")
        return str(body.get("event") or "") if isinstance(body, Mapping) else ""

    def newest(event: str) -> dict[str, Any] | None:
        for row in ledger:                       # already newest-first
            if _event(row) == event:
                return row
        return None

    def rate_per_min(event: str) -> float | None:
        cutoff = now - RATE_WINDOW_S
        n = 0
        for row in ledger:
            at = _epoch(row.get("ts"))
            if at is None or at < cutoff:
                continue
            if _event(row) == event:
                n += 1
        return round(n / (RATE_WINDOW_S / 60.0), 2)

    def kind_n(kind: str) -> int | None:
        """How many entities of `kind` -- **a LOWER BOUND when the scan capped**.

        TASK 112 B.5. `entities` is read with `limit=ENTITY_CAP` and no `where`
        and no `order`, so on a table past that cap this counts an arbitrary
        5,000 rows and serves the answer as a count. `entities_capped` below
        says when that happened; without it the number is indistinguishable
        from a true one, and the live table has passed 5,000 before (results 36:
        64 `shelf` rows alone).

        `None`, not 0, when the table did not read. See `_rows`.
        """
        if "entities" in failed:
            return None
        return sum(1 for e in entities if (e.get("kind") or "") == kind)

    #: True when the entity scan hit its cap, so every `kind_n` is a floor.
    entities_capped = "entities" not in failed and len(entities) >= ENTITY_CAP

    # ---- world ----------------------------------------------------------
    room = state.get("room_now") or {}
    fault = newest("camera_fault")
    #: TASK 112 B.5: `camera_ok` IS WRITTEN, and the comment below said it was
    #: not. `perception/room.py:670` puts `"camera_ok": bool(slot.camera_ok)`
    #: into `room_now` on every tick, about every five seconds. So the
    #: derivation was a proxy for a value already on the row, and it could
    #: disagree with it: with no ledger rows at all it said "unknown", and a
    #: camera that failed without a `camera_fault` row read as well.
    #:
    #: The written field wins; the derivation stays ONLY as the answer when
    #: `room_now` has no row yet, and says which of the two it used.
    camera_ok = None
    camera_ok_from = None
    written = room.get("camera_ok")
    if isinstance(written, bool):
        camera_ok, camera_ok_from = written, "room_now"
    elif fault is not None:
        camera_ok = (_age(fault.get("ts"), now) or 0.0) > RATE_WINDOW_S
        camera_ok_from = "camera_fault age"
    elif ledger:
        camera_ok, camera_ok_from = True, "no camera_fault among the ledger rows"
    else:
        absent["world.camera_ok"] = (
            "state.room_now has no camera_ok and there are no ledger rows at "
            "all, so the absence of a camera_fault is not evidence the camera "
            "is well")

    gist = newest("gist_call")
    if gist is None:
        absent["world.gist_age_s"] = "no gist_call row in the ledger window"

    world = {
        "camera_ok": camera_ok,
        #: WHICH of the two answered, because they can disagree and a reader of
        #: the card needs to know it is looking at a written flag rather than an
        #: inference from the ledger's silence.
        "camera_ok_from": camera_ok_from,
        "room_age_s": _age(room.get("ts"), now),
        #: TASK 112 B.5, two faults in one expression. The `or` NULLED A
        #: LEGITIMATE ZERO -- an empty room is the commonest state there is, and
        #: `0 or None` is None, so "nobody is here" was served as "no writer
        #: tells me" with a reason that was false. And the fallback key was dead:
        #: `room.py:671` writes `people`, never `people_n`. Read the field, and
        #: let 0 be 0.
        "n_present": _num(room.get("n_present")),
        "objects_n": kind_n("object"),
        #: True when the entity scan hit `ENTITY_CAP`, in which case EVERY
        #: entity-derived count on this page is a floor and not a count --
        #: `world.objects_n` here and `remember.people_n` below. One flag in
        #: one place, because two copies of it could disagree.
        "entities_capped": None if "entities" in failed else entities_capped,
        "gist_age_s": _age((gist or {}).get("ts"), now),
    }
    if world["room_age_s"] is None:
        absent["world.room_age_s"] = "state.room_now has no ts (or no row yet)"
    if world["n_present"] is None:
        absent["world.n_present"] = "state.room_now carries no n_present"
    if world["entities_capped"] is None:
        absent["world.entities_capped"] = absent["_table.entities"]
    if world["camera_ok_from"] is None:
        absent["world.camera_ok_from"] = absent.get(
            "world.camera_ok", "no source answered")
    if world["objects_n"] is None:
        absent["world.objects_n"] = absent["_table.entities"]

    # ---- perceive -------------------------------------------------------
    sev = newest("sev_event") or newest("sev_call")
    if sev is None:
        absent["perceive.sev_last_s"] = "no sev_event or sev_call row in the window"
    perceive = {
        "faults": None if "ledger" in failed
        else sum(1 for r in ledger if _event(r) == "camera_fault"),
        "sev_last_s": _age((sev or {}).get("ts"), now),
        #: `sev_call` and not `describe`: see `LEDGER_EVENTS`. Named
        #: `describes_per_min` still, because that is what a describe IS to a
        #: reader of the card, and the event name is an implementation detail
        #: this comment pins.
        "describes_per_min": None if "ledger" in failed else rate_per_min("sev_call"),
    }

    # ---- feel -----------------------------------------------------------
    mood = state.get("mind.mood") or {}
    drives = state.get("mind.drives") or {}
    rest = state.get("rest") or {}
    feel = {
        "valence": _num(mood.get("valence")),
        "arousal": _num(mood.get("arousal")),
        #: A label, not prose. TASK 112 B.5: `mood.get("emotion")` is a key no
        #: writer emits -- `mind/mood.py:587,1227` writes `suggested_emotion`
        #: (rule 35), so this was null for ever.
        "emotion": (mood.get("suggested_emotion")
                    if isinstance(mood.get("suggested_emotion"), str) and
                    mood.get("suggested_emotion") else None),
        #: The drive NAMES and their levels; no free text.
        #: TASK 112 B.5. **THIS PUBLISHED `{"ts": <epoch>}`** and nothing else.
        #: The row is `{"ts": now, "levels": {...}, "chronic": {...}}`
        #: (`mind_loop/residents.py:583`), so a comprehension over the TOP level
        #: keeps the only scalar there -- the timestamp -- and served it as the
        #: robot's drives. `residents.need_lane` reads `.get("levels")` at :555,
        #: which is the writer's own sibling reader and was the check.
        "drives": {k: _num(v) for k, v in (drives.get("levels") or {}).items()
                   if isinstance(v, int | float)}
        or None,
        #: TASK 112 B.5: `rest.get("state")` is a key no writer emits. The rest
        #: gate is "the sole writer of state.rest" and its snapshot is
        #: `{"resting": bool, "depth": float, ...}` (`turn/gates.py:811-812`), so
        #: this asked a bool-and-float row for a string.
        "resting": rest.get("resting") if isinstance(rest.get("resting"), bool) else None,
        "rest_depth": _num(rest.get("depth")),
    }
    for name in ("valence", "arousal", "emotion", "resting", "rest_depth"):
        if feel[name] is None:
            absent[f"feel.{name}"] = (
                "state rest has no row yet" if name.startswith("rest")
                else "state mind.mood has no such field yet")
    if feel["drives"] is None:
        absent["feel.drives"] = "state mind.drives carries no `levels`"

    # ---- think ----------------------------------------------------------
    #: TASK 112 B.5. `mind.route` HAS a row and NOT a `route` field: its keys are
    #: `last_act_at`, `acts`, `last_feel_at`, `feels`, `notes`, `pressure`,
    #: `last_tick_at` and `intents` (`mind/route.py:582-591,685`). And
    #: `state.mind.intent` HAS NO WRITER AT ALL -- the only `mind.intent` in the
    #: tree is a gateway TAG (`mind_loop/residents.py:432`), which is a consumer
    #: label on a model call and not a row. Both fields are dropped; the route's
    #: last decision is served by `/api/mind/route` off the `route` LEDGER, which
    #: is where route 4 put `lane`, `tier` and `suggest`.
    preocc_route_note = (
        "no writer: state mind.route carries pressure and counters, not a "
        "`route` label, and state mind.intent is a gateway tag and not a row; "
        "the route's last decision is /api/mind/route's `lane`")
    preocc = state.get("mind.preoccupation") or {}
    rhythm = state.get("mind.rhythm_now") or {}
    think = {
        #: TASK 112 B.5 / D6. **THE SECOND READER OF ONE ROW, AND I FIXED ONLY
        #: THE FIRST.** Route 11 re-pointed the domain page at the writer's
        #: `concerns[]` and this call site went on reading `preocc["text"]` and
        #: `preocc.get("ts")`, neither of which `mind/preoccupation.py` writes --
        #: the row is `concerns[]` of `{id, concern, beat_ids, strength, born,
        #: last}`. So a live preoccupation read `present: False` here while the
        #: domain page listed it. One row, two readers, one fixed; found by
        #: gx10-1's tally and not by my own grep, which is the lesson.
        #:
        #: NO LENGTH AT ALL, and that is a tightening on the old comment. The
        #: badge used to carry the text blob's `chars`; a per-concern character
        #: count is CLOSER to content than that was, because `concern` is Ryan's
        #: words and a count of one of them is a fingerprint of a single
        #: sentence. The badge carries HOW MANY and HOW OLD, which is all it
        #: needs to say there is something to look at.
        "preoccupation": _preoccupation_badge(preocc, now),
        "rhythm_cell": rhythm.get("cell") if isinstance(rhythm.get("cell"), str) else None,
    }
    #: TASK 112 B.5: `route_last` and `intent_last` are GONE -- see the note
    #: above -- and the reason is served once rather than as two fields that can
    #: never fill.
    absent["think.route_last"] = preocc_route_note
    if think["rhythm_cell"] is None:
        absent["think.rhythm_cell"] = "state mind.rhythm_now has no `cell` yet"

    # ---- act ------------------------------------------------------------
    today = _dt.datetime.fromtimestamp(now, _dt.UTC).date().isoformat()
    act = {
        "runs_today": None if "runs" in failed
        else sum(1 for r in runs if str(r.get("ts") or "")[:10] == today),
        "last_run_state": (runs[0].get("state") if runs else None),
        #: TASK 112 B.5, AND THIS ONE WAS LIVE: it read
        #: `bool((state.get("mute") or {}).get("muted"))`, a key no writer has
        #: ever written, on a `_payload` that had already turned the bare
        #: boolean into `{}` -- so it published False while the microphone was
        #: muted, and published it confidently, since False is not None and no
        #: `absent` reason was recorded. `muted_from_row` is now the ONE
        #: spelling of this read, shared with `MuteSwitch.read`, which always
        #: had it right.
        "muted": _muted_of(state_rows),
        #: No writer: nothing in the store records whether the robot app is
        #: attached. `/api/health` knows the engines, not the app.
        "robot_app": None,
    }
    for name in ("faults", "describes_per_min"):
        if perceive[name] is None and "ledger" in failed:
            absent[f"perceive.{name}"] = absent["_table.ledger"]
    if act["runs_today"] is None:
        absent["act.runs_today"] = absent["_table.runs"]
    if act["last_run_state"] is None:
        absent["act.last_run_state"] = "no runs rows yet"
    if act["muted"] is None:
        #: Only ever "no row". A written `False` is now a value and not an
        #: absence, which is the distinction the old reader could not make.
        absent["act.muted"] = "state mute has no row yet"
    absent["act.robot_app"] = (
        "no writer: nothing in the store records the robot app's attachment; "
        "/api/health covers the engines, not the app")

    # ---- remember -------------------------------------------------------
    becoming = state.get("mind.becoming") or {}
    episodic = state.get("mind.episodic") or {}
    people = state.get("mind.people") or {}
    remember = {
        "becoming_date": becoming.get("date")
        if isinstance(becoming.get("date"), str) else None,
        "episodes_n": _num(episodic.get("n"))
        or (len(episodic["episodes"]) if isinstance(episodic.get("episodes"), list) else None),
        #: `or kind_n("person")` is kept deliberately: `mind.people`'s own `n`
        #: is the gallery's count and the entity scan is the fallback, which is
        #: a different measurement of the same thing rather than a dead key.
        #: A legitimate 0 falling through to the scan's 0 is still 0.
        "people_n": _num(people.get("n")) or kind_n("person"),
        #: TASK 112 B.5: `things_n` IS GONE. It read
        #: `kind_n("thing") or kind_n("object")` and **there is no `thing`
        #: kind** -- the entities writer uses `object` and `person` -- so it
        #: published the object count under a second name, already served as
        #: `world.objects_n`. Two names for one number on one page is worse
        #: than one, because a reader who sees them differ learns nothing and a
        #: reader who sees them agree learns nothing either.
    }
    if remember["becoming_date"] is None:
        absent["remember.becoming_date"] = "state mind.becoming has no date yet"
    if remember["episodes_n"] is None:
        absent["remember.episodes_n"] = "state mind.episodic carries no count"
    for name in ("people_n",):
        if remember[name] is None:
            absent[f"remember.{name}"] = absent["_table.entities"]

    # ---- quiet ----------------------------------------------------------
    #: TASK 112 B.5. Both fields here were wrong, in the two different ways this
    #: surface gets things wrong, and only one of them was fixable.
    #:
    #: `engagement` HAS NO WRITER AT ALL -- checked against the writer's source
    #: and not a row census, since a young field reads 0 the same way. What
    #: exists is `FloorGate.engagement(ident, now)` (`turn/gates.py:943`), a live
    #: FLOAT per identity computed inside the floor gate and never persisted. So
    #: there is no row to re-point at and no `state` string anywhere: the field
    #: was wrong in key AND in shape. Kept as a permanent `None` with the reason
    #: naming what exists instead, which is `act.robot_app`'s precedent below --
    #: a card slot that says why it is empty beats a slot that quietly is.
    #:
    #: `rest_beats` HAS a writer and this read had the wrong key:
    #: `mind/residents.py:514` writes `{"resting", "ts", "at"}` under
    #: `mind.rest_beats` and no `beats` count exists. The honest field is
    #: whether he is resting, which is what the row is about.
    beats = state.get("mind.rest_beats") or {}
    resting = beats.get("resting")
    #: TASK 228: IS THE ROBOT BEING SPOKEN TO, AND WHAT DID IT MISS. The
    #: badge brief 228 step 1 asks for: the state, its person, and the
    #: overheard count since the last open. `addressing` is `null` only when
    #: the row has no writer yet (a brain that has not gated a voice turn
    #: since it started), which is a different silence from `closed` and gets
    #: its own `absent` reason below rather than reading as a state.
    addressing_row = state.get("social.addressing") or {}
    quiet = {
        "engagement": None,
        "resting": bool(resting) if isinstance(resting, bool) else None,
        "resting_at": beats.get("at") if isinstance(beats.get("at"), str) else None,
        "muted": act["muted"],
        "addressing": (addressing_row.get("state")
                       if isinstance(addressing_row.get("state"), str) else None),
        "addressed_by": (addressing_row.get("who")
                         if isinstance(addressing_row.get("who"), str) else None),
        #: `_num` and not `or`, because 0 overheard is the commonest reading
        #: there is and `0 or None` is None -- the fault B.5 found in
        #: `world.n_present`, which published "no writer tells me" over an
        #: empty room.
        "overheard_since_open": _num(addressing_row.get("overheard")),
    }
    absent["quiet.engagement"] = (
        "no writer: engagement is a live float inside the floor gate's "
        "`FloorTracker.engagement` and is never written to a state row"
    )
    if quiet["addressing"] is None:
        #: ONE CAUSE, NAMED ON ALL THREE FIELDS, because the page's rule is
        #: that every null carries its reason and these three go null
        #: together: no row means no state, no person and no count, and a 0
        #: count here would be a reading nobody wrote.
        no_row = (
            "state social.addressing has no row yet: this brain has not gated "
            "a voice turn since it started, which is not the same as `closed`"
        )
        for field in ("addressing", "addressed_by", "overheard_since_open"):
            absent[f"quiet.{field}"] = no_row
    else:
        if quiet["addressed_by"] is None:
            absent["quiet.addressed_by"] = (
                "the conversation is closed, so there is no person it is with"
                if quiet["addressing"] == "closed"
                else "the state carries no person, which an open conversation should"
            )
        if quiet["overheard_since_open"] is None:
            absent["quiet.overheard_since_open"] = (
                "the row carries no readable `overheard` count"
            )
    if quiet["resting"] is None:
        absent["quiet.resting"] = "state mind.rest_beats has no row yet"
    if quiet["resting_at"] is None:
        absent["quiet.resting_at"] = (
            "state mind.rest_beats has no row yet"
            if quiet["resting"] is None
            else "state mind.rest_beats carries no `at` stamp"
        )
    if quiet["muted"] is None:
        #: The same value as `act.muted` and the same cause, named under BOTH
        #: keys: the rule is that every null says why where it appears, and a
        #: reader looking at `quiet` must not have to know it is a mirror.
        absent["quiet.muted"] = absent.get(
            "act.muted", "state mute has no row yet")

    return {
        "ts": _dt.datetime.fromtimestamp(now, _dt.UTC)
        .isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "world": world,
        "perceive": perceive,
        "feel": feel,
        "think": think,
        "act": act,
        "remember": remember,
        "quiet": quiet,
        #: Every `null` above appears here with the reason it is null. A reader
        #: never has to guess whether a field is 0, unwritten, or broken.
        "absent": absent,
        "window_s": RATE_WINDOW_S,
    }

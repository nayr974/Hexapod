"""Task 33 Part C: the console's perception views.

`REWRITE-PLAN.md` section 7 puts "the console's perception views" in Phase 4's
own list. What is tested here is the brief's two sentences:

  * each page renders **on an empty store** and on a **fixture store** carrying
    task 32's enrolment (a labelled person, twelve banked prototypes,
    `enrolled_by: conversation`) and task 31's objects, and every route needs
    the token;
  * the thumbnail is **size-bounded and bearer-gated**, with the bound checked
    by the reader against the faces feed's own `frame{w,h}` and not merely
    promised by the writer.

A page that 500s on an empty store is worse than useless, for task 23's reason
repeated one phase later: the first thing anyone does is open it on a box that
has not run a tick yet.

Nothing here starts a brain, a perception tick or a camera, and **nothing here
touches the live store**: the fixture chain is `conftest.py`'s, which is
`test_console_api.py`'s `tmp_path` store. The one real JPEG is three bytes of
header written by this file.
"""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

import pytest
from brain.console import perception_views as pv
from brain.console.api import FRAME_BOUND_FALLBACK, FRAME_MAX_BYTES, jpeg_size
from brain.store import Store

from . import test_console_api as _console_api

# The fixture chain (`store`, `seeded`, `hub`, `app`, `client`, `systemctl`)
# comes from `conftest.py`, which re-exports `test_console_api.py`'s.
from .test_console_api import auth

#: 838: THIS MODULE OWNS THE CONSOLE FIXTURES IT USES. A module-level fixture is
#: bound to its module; `tests/contract/conftest.py`'s re-exports were bound to a
#: Dir node that a root-level `tests/` path in the same run replaces, and then
#: they were "not found" (tests/test_838_collection_order_owns_its_fixtures.py).
store = _console_api.store
seeded = _console_api.seeded
hub = _console_api.hub
systemctl = _console_api.systemctl
app = _console_api.app
client = _console_api.client

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "docs" / "contracts" / "console-api.md"

ROUTES = (
    "/api/perception/room",
    "/api/perception/person",
    "/api/perception/faults",
)

#: The four the contract's table still lists as 503, plus the two this slice
#: built. `frame` and `room` are the same paths task 13 declared.
ALL_PERCEPTION_ROUTES = (*ROUTES, "/api/perception/frame",
                         "/api/perception/gallery", "/api/perception/faces.json",
                         "/api/perception/object_bearing",
                         "/api/perception/attention/refresh_target")

#: Task 34 Part A. The addresses the deployed Pi really builds, by stripping
#: `/faces.json` off `FACE_WIDE_SERVICE_URL` and appending a literal:
#: `core_tools.py:269-274` and `audio_coordinator.py:622-628`, read read-only
#: off `/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/` on 2026-09-12.
#: **Only the second is under `/attention`.**
OBJECT_BEARING = "/api/perception/object_bearing"

#: The object answer's field set as task 34 froze it. Task 36 C.2 adds exactly
#: one name to it, `located`, in both states of the persons flag.
TASK_34_OBJECT_FIELDS = frozenset({
    "found", "ambiguous", "ref", "class", "azimuth_rad", "elevation_rad",
    "bearing_conf", "n_matches", "description", "object_id", "instance_id",
    "last_bearing_age_s", "yaw_deg", "azimuth_deg", "admitted", "frame",
    "missing",
})
#: Task 111 D.1 / migration 0017: the compensated bearing and the pose it was
#: taken at. Added to the frozen set the way task 36 C.2 added `located` --
#: served in BOTH states of the flag and on a person answer as well as an
#: object one, because the rule this set enforces is that no field comes and
#: goes, and `look.py` reads one shape for both kinds.
D1_POSE_FIELDS = frozenset({
    "body_yaw_deg", "yaw_frame", "head_yaw_deg", "pose_age_s",
})
REFRESH_TARGET = "/api/perception/attention/refresh_target"

#: Task 32's enrolment, as it really is on gx10-1: the LABEL is on the
#: `anon:<pid>` row, because that is the row that owns the prototypes
#: (`brain/tools/enrolment.py`: "a label written anywhere else is a named
#: person with an empty bank"), and the rekeyed `id:<name>` row exists beside
#: it with no pid and no bank. Both are seeded, because a fixture with only one
#: of them would not exercise `also_keyed` -- which is the join that makes the
#: two rows one person on the page.
#: TASK 113: **THE FIXTURE'S ANCHOR IS DERIVED, NOT WRITTEN DOWN** (task 112
#: C.10's rule, and the OBJECT_CAP age bound is the reader that armed it).
#:
#: Every stamp below was the literal `2026-09-12T21:22:48.784Z` and its
#: siblings -- the stamps these rows really carried when they were transcribed
#: off a read-only copy. That was harmless for sixteen days because nothing in
#: this file read an AGE. The moment `object_bearing` bounded its candidates by
#: age, seven tests that have nothing to do with ages went red at once, because
#: the routes they drive over HTTP take the REAL clock and the rows were sixteen
#: days old.
#:
#: **The transcription is preserved where it carries meaning.** The field shapes
#: and the OFFSETS between the stamps are exactly as read; only the anchor moves,
#: so the rows are now "the same visit, ending a few minutes ago" instead of "the
#: same visit, in September". `_OFFSETS` names each one against the anchor.
SEED_EPOCH = time.time() - 600.0
_OFFSETS = {"id_row": 7.510, "second_anon": 143.012,
            "bank_first_seen": -45209.451,
            "camera_dark_since": -10380.962, "camera_error_since": -10162.340}


def _stamp(offset: float = 0.0) -> str:
    """The fixture's anchor plus `offset` seconds, in the store's spelling."""
    import datetime as _d
    return (_d.datetime.fromtimestamp(SEED_EPOCH + offset, _d.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


PID = "450ed9"
ANON_KEY = f"anon:{PID}"
ID_KEY = "id:Ryan"


# --------------------------------------------------------------- the fixture


def _seed(store: Store) -> None:
    """Task 32's enrolment and task 31's objects, in the shapes they really are.

    Every field below was read off the live store on 2026-09-12 before it was
    written here (read-only, on a `?mode=ro` copy), so this is a transcription
    and not an invention: the bucket strings are `"<bri>,<yaw>,<roll>"`, the
    embedding is 2048 bytes because migration 0011's CHECK requires exactly
    that, `camera_fault.state` is `dark`/`error` and never `transport`, and
    `wake_delivered.kind` is `"<identity|unknown>:<pid>:<reason>"` with no
    `pid` field of its own.
    """
    now = _stamp()
    store.set("entities", ANON_KEY, {
        "kind": "person", "label": "Ryan", "enrolled_by": "conversation",
        "face_person_id": PID, "yaw": -0.3493, "frame": "head_camera",
        "last_seen": now, "confidence": 1.0, "source": "head",
    }, writer="perception.persons")
    store.set("entities", ID_KEY, {
        "kind": "person", "label": "Ryan", "yaw": -0.0447, "frame": "head_camera",
        "last_seen": _stamp(_OFFSETS["id_row"]), "confidence": 1.0,
        "source": "head",
    }, writer="perception.room")
    store.set("entities", "anon:b8d2a2", {
        "kind": "person", "yaw": -0.8443, "frame": "head_camera",
        "last_seen": _stamp(_OFFSETS["second_anon"]), "confidence": 0.0,
        "source": "head",
    }, writer="perception.persons")

    # The bank: twelve filled slots, one per (brightness, yaw, roll) bucket.
    for i in range(pv.BANK_SLOTS):
        store.set("face_prototypes", f"{ANON_KEY}#{i}", {
            "person_key": ANON_KEY, "prototype_index": i,
            "embedding": b"\x00" * 2048,
            "bucket": f"{i % 3},{i % 3},{i % 3}", "quality": 100.0 + i,
            "first_seen": _stamp(_OFFSETS["bank_first_seen"]), "last_seen": now,
        }, writer="perception.persons")

    # Task 31's objects: bearings only, no position (rules 9).
    for key, label, yaw, conf in (
        ("obj:shelf:156", "shelf", -0.6596, 0.9896),
        ("obj:desk:9", "desk", -0.5710, 0.7749),
        ("obj:bottle:6", "bottle", -0.7566, 0.5689),
    ):
        store.set("entities", key, {
            "kind": "object", "label": label, "yaw": yaw, "frame": "head_camera",
            "last_seen": now, "confidence": conf, "source": "head",
        }, writer="perception.objects")

    store.set("state", "room_now", {"json": {
        "ts": now, "camera_ok": True, "camera": "ok", "people": 1, "unknowns": 0,
        "names": ["Ryan"], "n_present": 1, "last_present_ts": now,
        "camera_dark_s": 0.0, "camera_frozen_s": 0.0, "frame_age_s": 0.0,
        "last_frame_ts": now, "gaze": {}, "identity_states": {},
        "roster_frame": "head_camera", "lighting": {"class": "normal", "mean": 0.39},
        "roster": [{
            "key": ID_KEY, "identity": "Ryan", "pid": PID, "status": "known",
            "attentive": True, "last_seen": now, "last_seen_age_s": 0.4,
            "present_s": 597.5, "in_view": True, "entered": True,
            "confidence": 0.7046, "persistence": 1.0, "bearing_rad": -0.1026,
            "bearing_deg": -5.88, "frame": "head_camera",
        }],
        "objects": [{"key": "obj:shelf:156", "label": "shelf", "confidence": 0.9896,
                     "bearing_rad": -0.6596, "bearing_deg": -37.79}],
        "events": [], "gist": None, "writer": "perception.room",
    }}, writer="perception.room")

    # The fault line: one dark episode reported three times, one transport
    # episode, the suppressed self-heal and the recovery. `state: "error"` is
    # the ledger's word for what the page calls `transport`.
    at = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - 600))
    for i in range(3):
        store.append("ledger", {"source": "perception", "json": {
            "event": "camera_fault", "state": "dark",
            "since": _stamp(_OFFSETS["camera_dark_since"]),
            "seconds": 15.0 + i * 10,
            "camera_url": "http://192.168.88.2:8765/camera/latest.jpg",
            "pull_hz": 8.0, "dark_s": 15.0 + i * 10, "frozen_s": 0.0,
            "consecutive": 122 + i, "http_status": 503, "error": None, "at": at,
        }}, writer="perception.tick")
    store.append("ledger", {"source": "perception", "json": {
        "event": "camera_fault", "state": "error",
        "since": _stamp(_OFFSETS["camera_error_since"]), "seconds": 45.273,
        "camera_url": "http://192.168.88.2:8765/camera/latest.jpg",
        "pull_hz": 8.0, "dark_s": 0.0, "frozen_s": 0.0, "http_status": None,
        "error": "ConnectionRefusedError: [Errno 111] Connection refused",
    }}, writer="perception.tick")
    store.append("ledger", {"source": "perception", "json": {
        "event": "app_restart_suppressed",
        "url": "http://192.168.88.2:8000/api/apps/restart-current-app",
        "dark_s": 120.003, "requested": False,
        "why": "robot not idle: a run is in flight (r591c451ab2e6)",
    }}, writer="perception.tick")
    store.append("ledger", {"source": "perception", "json": {
        "event": "camera_recovered", "was": "dark",
        "since": _stamp(_OFFSETS["camera_dark_since"]), "at": at,
        "etag": '"6aa59b27-j171"',
        "seq": 171,
    }}, writer="perception.tick")

    # The wakes: perception's two, and the brain's `enrolment_wake` under
    # `source: gateway`. The pid on a delivered wake is inside `kind`.
    store.append("ledger", {"source": "perception", "json": {
        "event": "wake", "delivered": False, "kind": f"unknown:{PID}:dwell",
        "why_not": "no wake transport for a second process", "pid": PID,
        "dwell_s": 20.115, "source": "perception",
    }}, writer="perception.room")
    store.append("ledger", {"source": "perception", "json": {
        "event": "wake_delivered", "wake_id": 33791, "wake_event": "person.enter",
        "kind": f"unknown:{PID}:dwell", "spoke": True, "why": "submitted",
        "run_id": "r988f3d267961", "admission": "run_now",
    }}, writer="perception.room")
    store.append("ledger", {"source": "gateway", "json": {
        "event": "enrolment_wake", "outcome": "confirmed",
        "run_id": "r6f5aa2f30b4f", "session_id": "reachy", "pid": PID,
        "name": "Ryan", "refused": False, "extraction_ms": 1084.9,
        "tool_ok": True, "tool_status": "enrolled",
    }}, writer="brain.turn.enrolment_wake")
    store.append("ledger", {"source": "perception", "json": {
        "event": "person.identity_resolved", "key": ID_KEY, "identity": "Ryan",
        "pid": PID, "was_key": ANON_KEY,
    }}, writer="perception.room")


@pytest.fixture
def fixture_store(seeded: Store) -> Store:
    _seed(seeded)
    return seeded


# ------------------------------------------------------------ the token rule


@pytest.mark.parametrize("path", ALL_PERCEPTION_ROUTES)
def test_every_perception_route_requires_the_token(client, path: str) -> None:
    """"bearer gated like everything else" -- the thumbnail included."""
    response = client.get(path)
    assert response.status_code == 401, (path, response.status_code)
    assert set(response.json()) == {"error"}


def test_the_thumbnail_is_not_reachable_with_a_query_token_alone_by_the_spa(
    client, app,
) -> None:
    """The `?token=` carrier works -- it is the contract's, for every route --
    but the SPA must not use it for the image, because that would put the token
    in a URL for a subresource that is not the SSE stream. The bundle's own
    test owns that assertion; this one pins the half that lives here: the
    route authorises before it touches the file, so a bad token is 401 and not
    a 503 leaking whether perception is running."""
    api = app.state.console
    api.frame_path = Path("/nonexistent/frame.jpg")
    assert client.get("/api/perception/frame?token=nope").status_code == 401


# ------------------------------------------- brief 272: the outage as a PAIR
#
# The console showed the camera's fault COUNTS over a window and the
# instantaneous `camera_ok` off `state.room_now`. On 2026-10-23 the Pi's
# pipeline stalled at 22:57:25.524Z and nothing on any page said "the camera
# has been blind since 22:57 and still is"; Ryan found it six hours later by
# asking. These arms are that sentence, and the rule behind it.
#
# EVERY STAMP BELOW IS TRANSCRIBED FROM THE LIVE STORE, read read-only on
# 2026-10-24, not invented: the fault row's key list, the recovered row's five
# keys and the outage's own two ends.

#: The real outage, off the live `camera_recovered` row's own two fields.
#:
#: **`STALL_SPAN_S` IS NOT THE OUTAGE'S TRUE LENGTH AND NO ARM BELOW SAYS IT
#: IS.** It is `at` minus `since`, and `at` is when the fault STATE cleared:
#: brief 272 step 4 measured the true span at 21,744.856 s, because the row
#: fired at the app stop 7.943 s before the first successful fetch, carrying
#: the FROZEN frame seq that proves it. Brief 272 therefore ships NO stored
#: field for this -- planning withdrew it 2026-10-24 and `bench/272/` holds
#: the withdrawn work -- and the arms here assert that the console subtracts
#: the two stamps, LABELS the result as the row's span, and carries the
#: caveat beside it.
STALL_SINCE = "2026-10-23T22:57:25.524Z"
STALL_AT = "2026-10-24T04:59:42.437Z"
STALL_SPAN_S = 21736.913


def _fault_row(since: str) -> dict:
    """A `camera_fault` row in the shape the live store carries.

    Every key here is one the live rows really have, read off the newest fault
    row of the 2026-10-23 outage: `state`, `since`, `seconds`, `camera_url`,
    `pull_hz`, `dark_s`, `frozen_s`, `last_fresh_ts`, `last_etag`, `last_seq`,
    `consecutive`, `http_status`, `error`. `since` IS PRESENT ON EVERY ONE of
    the 26,554 fault rows in the store (`typeof(json_extract(json,'$.since'))`
    is `text` for all 26,554, 0 NULL), which is why the reader's primary key is
    `$.since` and `last_fresh_ts` is only its named fallback.
    """
    return {"event": "camera_fault", "state": "frozen", "since": since,
            "seconds": 21730.789,
            "camera_url": "http://192.168.88.2:8765/camera/latest.jpg",
            "pull_hz": 14.0, "dark_s": 0.0, "frozen_s": 21730.789,
            "last_fresh_ts": "2026-10-23T22:57:25.521Z",
            "last_etag": '"beb54217-j5542031"', "last_seq": 5542031,
            "consecutive": 0, "http_status": None, "error": None}


def _recovered_row(since: str, at: str, was: str = "frozen") -> dict:
    """A `camera_recovered` row, in the shape the live store carries.

    Six keys and no duration: that is what all 39 rows in the store really
    have, and brief 272 adds none. `seq` is the FROZEN counter the live row
    carried, which is the evidence that its `at` was the app stop and not a
    frame arriving. `was` defaults to this stall's `frozen` -- the RARE state,
    4 of 47 outages, against `error`'s 39.
    """
    return {"event": "camera_recovered", "was": was, "since": since,
            "at": at, "etag": '"beb54217-j5542031"', "seq": 5542031}


def _put(store: Store, *rows: dict) -> None:
    for row in rows:
        store.append("ledger", {"source": "perception", "json": row},
                     writer="perception.tick")


def test_an_open_stall_says_since_when_and_for_how_long(store: Store) -> None:
    """BRIEF 272 STEP 2, the sentence that was missing for six hours.

    A fault row whose `since` no `camera_recovered` row carries, written just
    now, is an OPEN outage: the page says since when and how long so far.
    """
    _put(store, _fault_row(STALL_SINCE))
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_OPEN, out
    assert out["since"] == STALL_SINCE
    #: WHICH KEY ANSWERED, on the block, so a derived start is never shown as a
    #: recorded one. Fault rows DO carry `$.since`; this asserts the reader
    #: took the primary and not the fallback.
    assert out["since_from"] == "camera_fault.$.since"
    assert out["line"].startswith(f"camera: stalled since {STALL_SINCE}")
    #: THE DURATION SO FAR IS `now - since` AND THE BLOCK SAYS SO. It is its
    #: own key: `open_for_s` and `row_span_s` are bounded by different instants
    #: against different clocks, so one name carrying whichever applied would
    #: be a counter whose meaning changed with the row it came from.
    assert out["open_for_s"] is not None
    assert "now minus camera_fault.$.since" in out["open_for_from"]
    assert out["row_span_s"] is None, "an open outage has no closing row"


def test_a_closed_outage_shows_the_rows_span_labelled_as_the_rows_span(
    store: Store,
) -> None:
    """The pair, closed, from the closing row's own two stamps.

    THIS ROW CARRIES NO `blind_for_s`, which is every `camera_recovered` row
    written before brief 274 landed, so the console subtracts `at` from
    `since` itself -- and the whole discipline available without a field is
    that the derivation NAMES ITSELF. `row_span_from` says who subtracted
    what, and the rendered line says "fault cleared" and "row span", never
    "recovered after N s" and never "blind for N s": `at` is the fault state
    clearing, which on this very row (a `frozen` outage carrying the stale
    frame seq) was the app stop.
    """
    _put(store, _fault_row(STALL_SINCE), _recovered_row(STALL_SINCE, STALL_AT))
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["row_span_s"] == STALL_SPAN_S
    assert "subtracted by the console" in out["row_span_from"]
    assert "no $.blind_for_s" in out["row_span_from"]
    assert out["recovered_at"] == STALL_AT
    assert out["was"] == "frozen"
    assert out["open_for_s"] is None, "a closed outage is not open for anything"

    #: THE CAVEAT TRAVELS WITH THE FIGURE, on the block, because a figure's
    #: caveat is as citable as the figure and this number is one word away
    #: from being read as a duration of blindness.
    caveat = out["row_span_caveat"]
    assert "not a duration of blindness" in caveat.lower()
    assert "head_fetch_recovered" in caveat
    assert "26 were closed without a fresh frame" in caveat

    #: AND THE LINE ITSELF CLAIMS NOTHING ABOUT FRAMES RETURNING.
    low = out["line"].lower()
    assert "fault cleared" in low and "row span" in low
    assert "blind" not in low and "recovered after" not in low


def test_a_row_carrying_blind_for_s_is_the_writers_span_in_the_same_key(
    store: Store,
) -> None:
    """BRIEF 274 STEP 3: ONE QUANTITY, ONE KEY, THE PROVENANCE NAMING ITS OWNER.

    `camera_recovered` now carries `blind_for_s` -- `$.at` minus `$.since`
    computed by `perception/tick.py:_publish` -- and since 274 step 1 that
    `at` is the first FRESH frame's receipt. So this reader takes the writer's
    number INTO `row_span_s` rather than publishing a third key beside it:
    `blind_for_s` and `row_span_s` would be two names for one quantity, which
    is exactly the fault `open_for_s` and `row_span_s` were split to avoid in
    the other direction.

    AND THE TWO ROUTES ARE THE SAME FORMULA, asserted here rather than
    assumed: the writer's field equals the console's own subtraction of the
    same two stamps on the same row. That equality is what makes the key safe
    to share; without it the console would be publishing one arithmetic under
    the other's name.
    """
    row = _recovered_row(STALL_SINCE, STALL_AT, was="error")
    row["blind_for_s"] = STALL_SPAN_S
    _put(store, _fault_row(STALL_SINCE), row)
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["row_span_s"] == STALL_SPAN_S
    #: THE SAME NUMBER THE CONSOLE'S OWN SUBTRACTION GIVES.
    assert out["row_span_s"] == round(
        pv._epoch(STALL_AT) - pv._epoch(STALL_SINCE), 3)
    assert "blind_for_s" in out["row_span_from"]
    assert "by the WRITER" in out["row_span_from"]
    assert "blind_for_s" not in out, "one quantity, one key"

    #: THE CAVEAT IS REPLACED AND NOT DROPPED. The number is now a duration of
    #: blindness, and what it still is NOT -- the span from the last frame, as
    #: against the span from `since`, which is `dark_after_s` later -- is the
    #: sentence that takes the old one's place.
    caveat = out["row_span_caveat"]
    assert "computed by the writer" in caveat
    assert "only on a FRESH frame" in caveat
    assert "the fault clock's own start" in caveat
    assert "not a duration of blindness" not in caveat.lower()

    #: AND HERE THE LINE MAY SAY IT.
    low = out["line"].lower()
    assert "frames returned" in low and "blind for" in low


# ----------------------------------------------------------------------
# BRIEF 282: A CLOSE THE DEGRADED STORE SINK NEVER SAW
# ----------------------------------------------------------------------
#
# THE ROW AND THE NUMBERS ARE THE 8th OUTAGE's OWN, off gx10-1's live store
# (282 step 0's census, 2026-10-25, read `mode=ro`): outage
# `$.since 2026-10-19T09:17:01.645Z`, kind `error`, 9 fault rows (ledger ids
# 2200498..2200510, last at 09:18:38.203Z), closed by nothing -- its
# `camera_recovered` row went to a DEGRADED sink inside `store_upgraded` id
# 2200514's window [09:18:46.491Z, 09:21:36.507Z] (`degraded_s 170.016`,
# `attempts 28`, `replayed 0`). 219 stands, so the row is not replayed: 282
# step 1 writes the CURRENT state at the upgrade instead, `late_close: true`,
# stamped NOW and carrying the window.
#
# WHAT THAT COSTS THIS READER. `camera_outage` matches a close to a fault by
# `since` EQUALITY and never looks at `ts`, so a late close closes the outage
# correctly -- and then publishes `at - since` as the row's span, which on
# this row is 274.862 s against a true blindness of at most 107.283 s (the
# successor outage's own `since`, 09:18:48.928Z, bounds the real return from
# above). The number is not wrong, it is a DIFFERENT QUANTITY: an upper bound.
# A reader that prints it as the span is out by the whole gap from the return
# to the upgrade, and nothing on the pre-282 block says so.
LATE_SINCE = "2026-10-19T09:17:01.645Z"
LATE_WINDOW_FROM = "2026-10-19T09:18:46.491Z"
LATE_AT = "2026-10-19T09:21:36.507Z"
LATE_DEGRADED_S = 170.016
#: `at - since`, the one arithmetic both the console and 274's census do.
LATE_BOUND_S = 274.862
#: THE TIGHTEST TRUE BOUND the store can support: the successor outage's
#: `since`. The real return is somewhere in [09:18:46.491Z, 09:18:48.928Z] and
#: no row in the store says where, which is why 282 publishes a BOUND.
LATE_TRUE_BLIND_AT_MOST_S = 107.283


def _late_close_row(since: str = LATE_SINCE, at: str = LATE_AT,
                    was: str = "error") -> dict:
    """The row 282 step 1 writes at the upgrade, in the writer's own shape.

    `blind_for_s` is PRESENT AND None -- the writer always writes the key, and
    the duration is not known on this row: the camera returned somewhere
    inside the window and `at` is the upgrade. No `etag` and no `seq`, because
    the frame in hand at the upgrade is not the frame that ended the outage.
    """
    return {"event": "camera_recovered", "was": was, "since": since, "at": at,
            "blind_for_s": None, "late_close": True,
            "degraded_since": LATE_WINDOW_FROM, "degraded_until": at,
            "degraded_s": LATE_DEGRADED_S}


def test_a_late_close_publishes_an_upper_bound_and_the_caveat_says_so(
    store: Store,
) -> None:
    """BRIEF 282: the span off a late close is a BOUND, through the existing channel.

    `console/index.html:sectionPage` renders `o.line` and `o.row_span_caveat`
    and rebuilds no sentence of its own, so the honesty goes where the page
    already looks: the line, `row_span_from` and the caveat. No new rendering
    path, no second subtraction in JavaScript.

    THE MUTATION: drop the `late_close` branch and the caveat reverts to the
    pre-274 wording ("predates brief 274"), which is false of this row -- it
    was written by today's writer -- and the line claims a span it does not
    have.
    """
    _put(store, dict(_fault_row(LATE_SINCE), state="error"), _late_close_row())
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["since"] == LATE_SINCE
    assert out["late_close"] is True, "the block does not say the close was late"
    assert out["recovered_at"] == LATE_AT
    assert out["row_span_s"] == LATE_BOUND_S

    #: THE QUANTITY NAMES ITSELF A BOUND in both channels a consumer reads.
    assert "upper bound" in out["row_span_from"].lower(), out["row_span_from"]
    caveat = out["row_span_caveat"].lower()
    assert "upper bound" in caveat, caveat
    #: AND THE WINDOW IS ON THE BLOCK, because the figure's own inflation is
    #: the window plus the gap to the upgrade and a reader cannot recover
    #: either from `store_upgraded` (seven keys, no start).
    assert LATE_WINDOW_FROM in out["row_span_caveat"]
    assert str(LATE_DEGRADED_S) in out["row_span_caveat"]
    #: NEVER THE POST-274 SENTENCE, which claims the number IS the span no
    #: frame arrived in. That sentence is true of a row whose `at` is a fresh
    #: frame's receipt and false of every late close.
    assert "this is the span" not in caveat
    assert "blind for" not in out["line"].lower()
    assert "at most" in out["line"].lower(), out["line"]

    #: AND THE DELEGATING SURFACE CARRIES IT UNCHANGED. `GET /api/health`'s
    #: `perception.camera` is this same function called once more (health.py:
    #: "ONE IMPLEMENTATION, CALLED TWICE"), so the bound and its caveat reach
    #: it without a second branch -- asserted, not assumed.
    from brain.console.health import HealthMonitor

    block = HealthMonitor(store=store, units=(), engines=())._camera_outage()
    assert block["late_close"] is True
    assert block["row_span_s"] == LATE_BOUND_S
    assert block["row_span_caveat"] == out["row_span_caveat"]


def test_the_same_row_without_the_field_keeps_the_old_wording(store: Store) -> None:
    """THE CONTROL for the arm above: the branch is the FIELD's doing.

    Identical stamps, no `late_close`, no window. This is every
    `camera_recovered` row the store already holds, and the pre-282 reading of
    it is unchanged -- a caveat that moved for every row alike would prove
    nothing about the new one.
    """
    row = _late_close_row()
    del row["late_close"], row["degraded_since"], row["degraded_until"], row["degraded_s"]
    _put(store, dict(_fault_row(LATE_SINCE), state="error"), row)
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["late_close"] is False
    assert out["row_span_s"] == LATE_BOUND_S          # the same arithmetic
    assert "upper bound" not in out["row_span_from"].lower()
    assert "predates brief 274" in out["row_span_caveat"]
    assert "at most" not in out["line"].lower()


def test_the_blind_census_reads_a_late_close_as_a_bound_and_closes_the_outage(
    store: Store,
) -> None:
    """BRIEF 282 STEP 2(c): 274's CENSUS SEMANTICS, PINNED HERE BECAUSE IT IS NOT IN THE TREE.

    274's blind census is ABSENT from the repository: it ran from a throwaway
    script and survives only as figures in `docs/results/274-...md` §5.1-5.4.
    It is the ONLY reader that joins ALL `camera_recovered` rows to ALL
    `camera_fault` `$.since` values rather than reading the newest fault row,
    so it is the only one that sees a late close close an OLD outage and move
    the unclosed count 8 -> 7. Nothing was built for it (building it as
    production code would be a second census with no caller); its two
    semantics are asserted here instead, over the same join it did.

    ITS FORMULA IS `at - since`, and on a late close that is a STRICT UPPER
    BOUND: 274.862 s published against a true blindness of at most 107.283 s,
    inflated by the degraded window plus the gap to the upgrade.
    """
    fault = dict(_fault_row(LATE_SINCE), state="error")
    _put(store, fault)
    rows = store.query("ledger", where={"source": "perception"}, order="id asc")

    def census(rows: list[dict]) -> tuple[set[str], list[float]]:
        """274 §5's join: every fault `$.since` against every close's."""
        faults = {r["json"]["since"] for r in rows
                  if r["json"]["event"] == "camera_fault"}
        closes = [r["json"] for r in rows
                  if r["json"]["event"] == "camera_recovered"]
        unclosed = faults - {c["since"] for c in closes}
        spans = [round(pv._epoch(c["at"]) - pv._epoch(c["since"]), 3) for c in closes]
        return unclosed, spans

    #: BEFORE: the outage is one of the eight the census found open.
    unclosed, spans = census(rows)
    assert unclosed == {LATE_SINCE} and spans == []

    #: AFTER: the late close closes it -- 8 -> 7 on the live store.
    _put(store, _late_close_row())
    rows = store.query("ledger", where={"source": "perception"}, order="id asc")
    unclosed, spans = census(rows)
    assert unclosed == set(), "the late close did not close the outage it names"
    assert spans == [LATE_BOUND_S]

    #: AND THE FIGURE IS A BOUND, NOT THE BLIND TIME. This is the assertion
    #: the census itself has to carry: `at - since` on a `late_close` row is
    #: strictly greater than the longest blindness the store can support.
    assert spans[0] > LATE_TRUE_BLIND_AT_MOST_S
    late = [r["json"] for r in rows
            if r["json"]["event"] == "camera_recovered"][0]
    assert late["late_close"] is True, (
        "a census cannot tell the bound from a reading without the field")
    #: THE WINDOW IS ON THE ROW, so the census can say how much of the
    #: inflation it can account for without reading `store_upgraded` (whose
    #: seven keys carry no window start at all).
    assert late["degraded_since"] == LATE_WINDOW_FROM
    assert late["degraded_until"] == LATE_AT
    assert late["degraded_s"] == LATE_DEGRADED_S
    assert late["blind_for_s"] is None, (
        "a late close must not carry a writer's exact span: the writer does "
        "not know when the camera came back either")

    #: AND THE FIXTURE IS THE WRITER's ROW, not a shape this file invented:
    #: the same key set is asserted against the row the state machine really
    #: writes in `tests/rules/test_perception_ingest.py::test_the_store_
    #: coming_back_closes_the_outage_the_degraded_sink_swallowed`, so a writer
    #: that drops or renames one of these keys reds there and this comment is
    #: the pointer between the two halves.
    assert set(late) == {"event", "was", "since", "at", "blind_for_s", "late_close",
            "degraded_since", "degraded_until", "degraded_s"}


def test_a_blind_for_s_that_is_not_a_number_falls_back_to_the_subtraction(
    store: Store,
) -> None:
    """A BOOLEAN IS NOT A SPAN, and `isinstance(True, int)` is true.

    The branch tests for a number and excludes `bool` explicitly, because a
    flag arriving in this field would otherwise publish as a 1.0 s outage --
    a value that parses, charts and thresholds like a measurement. Anything
    that is not a number falls to the console's own subtraction, which is the
    pre-274 route and carries the pre-274 caveat.
    """
    #: ONE PAIR PER CASE, each with its own `since`, because the reader joins
    #: the NEWEST fault row to the recovered row carrying the same `since` --
    #: so three pairs in one store are three independent readings and not
    #: three reads of the first.
    for n, bad in enumerate((True, "21736.913", None)):
        since = f"2026-10-23T22:57:2{n}.524Z"
        row = _recovered_row(since, STALL_AT)
        row["blind_for_s"] = bad
        _put(store, _fault_row(since), row)
        out = pv.camera_outage(store)

        assert out["row_span_s"] == round(
            pv._epoch(STALL_AT) - pv._epoch(since), 3), bad
        assert "subtracted by the console" in out["row_span_from"], bad
        assert "not a duration of blindness" in out["row_span_caveat"].lower()


def test_a_closing_row_with_no_readable_at_is_absent_and_never_zero(
    store: Store,
) -> None:
    """THE SPAN IS ABSENT, NOT 0.0, WHEN EITHER END WILL NOT PARSE.

    A `0.0` parses, averages, charts and thresholds exactly like a
    measurement, and it would read as an instantaneous outage -- the
    false-ZERO fault. The outage is still RECOVERED (the pair joined on
    `since`, which is the state), and only the span is missing.

    THE CLAMP IS THE TRAP THIS ARM ALSO GUARDS. `_age_s` clamps at zero, so
    computing the span through it would turn an out-of-order pair into a 0.0
    as well; the branch parses both ends and subtracts directly.
    """
    row = _recovered_row(STALL_SINCE, STALL_AT)
    row["at"] = "not a stamp"
    _put(store, _fault_row(STALL_SINCE), row)
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["row_span_s"] is None, "absent, and never 0.0"
    assert out["row_span_from"] is None
    assert "no readable `at`" in out["line"]


def test_an_out_of_order_pair_is_a_negative_span_and_not_a_clamped_zero(
    store: Store,
) -> None:
    """Two stamps disagreeing about the order of the outage's own ends is a
    DEFECT TO SEE, not a number to tidy. `max(0.0, ...)` would hide it behind
    a value indistinguishable from an instantaneous outage."""
    _put(store, _fault_row(STALL_AT), _recovered_row(STALL_AT, STALL_SINCE))
    out = pv.camera_outage(store)

    assert out["state"] == pv.OUTAGE_RECOVERED, out
    assert out["row_span_s"] == -STALL_SPAN_S, "the negative survives"


def test_an_unclosed_outage_whose_reports_stopped_is_stale_not_open_forever(
    store: Store,
) -> None:
    """THE RECENCY TERM, AND WHY THE OBVIOUS RULE IS WRONG.

    8 of the 47 distinct `camera_fault.$.since` values all-time have NO
    `camera_recovered` row, and five of those eight run consecutively on
    2026-10-19 from 00:52 to 12:05Z. "OPEN when the newest fault is newer than
    the newest recovered" would have read OPEN for 15.4 hours straight across
    five real recoveries. The cure is the second term: past
    `CAMERA_OUTAGE_STALE_AFTER_S` of silence the reading is STALE.

    STALE IS NOT "WELL", which is the other way to get this wrong. Nothing is
    writing fault rows and nothing wrote a recovery, so the honest answer is
    that the instrument stopped -- a camera that really came back writes a
    `camera_recovered` row.

    DRIVEN ON BOTH SIDES OF THE BOUND, from the ROW'S OWN `ts`: the store
    stamps `ts` at the append, so the bound is crossed by moving `now` and not
    by back-dating a row the fixture cannot back-date.
    """
    _put(store, _fault_row("2026-10-19T00:52:59.551Z"))
    row_ts = [r["ts"] for r in store.query("ledger", order="id desc", limit=1)][0]
    base = pv._epoch(row_ts)
    bound = pv.CAMERA_OUTAGE_STALE_AFTER_S

    inside = pv.camera_outage(store, now=base + bound - 0.5)
    assert inside["state"] == pv.OUTAGE_OPEN, inside

    outside = pv.camera_outage(store, now=base + bound + 0.5)
    assert outside["state"] == pv.OUTAGE_STALE, outside
    assert "staleness bound" in outside["reason"]

    #: and days later, which is the 2026-10-19 cluster's real shape
    days = pv.camera_outage(store, now=base + 5 * 86400)
    assert days["state"] == pv.OUTAGE_STALE, days


def test_the_staleness_bound_is_a_stated_multiple_of_the_measured_cadence(
) -> None:
    """Brief 272's amendment: "a stated multiple of the measured cadence".

    Not a bare 60. The bound is the product, so re-measuring the cadence moves
    it, and the block carries the basis so a reader of the API sees where the
    number came from without reading this file.
    """
    #: the product, rounded to the millisecond the store's stamps carry --
    #: `round(..., 3)` and not `approx`, so this asserts the constant IS the
    #: expression and not merely near it
    assert pv.CAMERA_OUTAGE_STALE_AFTER_S == round(
        pv.CAMERA_FAULT_CADENCE_S * pv.CAMERA_OUTAGE_STALE_MULTIPLE, 3)
    assert pv.CAMERA_OUTAGE_STALE_AFTER_S == 60.348, "6 x 10.058"

    #: AND THE CADENCE IS OVER INTERVALS, NOT ROWS. 2,160 fault rows span
    #: 21,715.561 s from the first (22:57:40.751Z) to the last
    #: (04:59:36.312Z), and n rows have n-1 gaps. Dividing by 2,160 gives
    #: 10.054 and dividing the outage's whole 21,736.913 s by 2,160 gives
    #: 10.0634 -- each off by about an interval's worth, and the second mixes
    #: a span the rows do not cover with a count of the rows.
    assert pv.CAMERA_FAULT_CADENCE_S == pytest.approx(
        21715.561 / 2159.0, abs=0.001)
    assert pv.CAMERA_FAULT_CADENCE_S != pytest.approx(
        STALL_SPAN_S / 2160.0, abs=0.001), "that is the row-count divisor"


def test_the_outage_on_an_empty_store_is_none_and_not_recovered(
    store: Store,
) -> None:
    """An empty store must not read as "the camera is well".

    `none` is its own answer: nothing has been measured. Reading it as
    `recovered` is the false all-clear -- the absence of a `camera_fault` row
    is not evidence about the camera, which is the sentence
    `overview_views.py` already carries for `camera_ok`.
    """
    out = pv.camera_outage(store)
    assert out["state"] == pv.OUTAGE_NONE, out
    assert out["since"] is None
    assert out["open_for_s"] is None and out["row_span_s"] is None
    assert "not evidence the camera is well" in out["reason"]


def test_the_room_page_carries_the_outage_on_an_empty_store(client) -> None:
    """Through the ROUTE and the client, not the function: a field picker is
    checked against the route's answer. The empty store is the console
    fixture's own, which is a box that has never run a tick."""
    body = client.get("/api/perception/room", headers=auth()).json()
    assert body["camera"]["outage"]["state"] == pv.OUTAGE_NONE
    assert body["camera"]["outage"]["line"]


def test_api_health_carries_the_same_outage_block_as_the_room_page(
    client,
) -> None:
    """ONE IMPLEMENTATION, TWO SURFACES. `/api/health` and
    `/api/perception/room` must not compute this two ways.

    The block hangs under `perception`, beside `objects`, because it is this
    endpoint's own reading off perception's rows and not a key of
    `Brain.health()` -- so `HEALTH_WRITES`, which is an equality over the
    BRAIN's `/health` route, is untouched.
    """
    health = client.get("/api/health", headers=auth()).json()
    room = client.get("/api/perception/room", headers=auth()).json()

    block = health["perception"]["camera"]
    assert block["state"] == room["camera"]["outage"]["state"]
    assert block["line"] == room["camera"]["outage"]["line"]
    assert "stale_after_s" in block and "stale_basis" in block
    assert "row_span_caveat" in block


# ------------------------------------------------------- the empty store


@pytest.mark.parametrize("path", ROUTES)
def test_every_perception_view_renders_on_an_empty_store(client, path: str) -> None:
    """The brief's first sentence. "Empty" is the console fixture's own store:
    task 13's rows for the other views and not one perception row, which is
    exactly the state of a box that has never run a tick."""
    r = client.get(path, headers=auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert "missing" in body or body.get("view") == "people", \
        "a page that cannot read a section must say which"


def test_the_room_page_on_an_empty_store_says_nothing_rather_than_nobody(
    client,
) -> None:
    """An empty room page must not read as "the camera is fine and nobody is
    here". `state.room_now` is in `missing`, the counts are null rather than 0,
    and the lists are empty."""
    body = client.get("/api/perception/room", headers=auth()).json()
    assert "state.room_now" in body["missing"]
    assert body["room_now"]["n_present"] is None, \
        "no row is not zero people; a null says the store was not asked a question"
    assert body["camera"]["camera_ok"] is None
    assert body["people"] == [] and body["objects"] == []
    assert body["camera"]["fault_counts"] == {"dark": 0, "frozen": 0, "transport": 0}


def test_a_person_page_for_a_key_nobody_has_seen_is_200(client) -> None:
    """Contract difference 4: "I have never seen this person" is an answer."""
    r = client.get("/api/perception/person?key=anon:nobody", headers=auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["exists"] is False
    assert body["display"] == pv.UNINTRODUCED
    assert body["bank"]["banked"] == 0 and body["bank"]["free"] == pv.BANK_SLOTS
    assert body["wakes"]["delivered_count"] == 0
    assert "entities.anon:nobody" in body["missing"]


def test_the_person_route_with_no_key_is_the_index(client) -> None:
    body = client.get("/api/perception/person", headers=auth()).json()
    assert body["view"] == "people" and body["people"] == []


# ----------------------------------------------------- the fixture store


def test_the_room_page_on_the_fixture_store(client, fixture_store: Store) -> None:
    """Task 32's enrolment and task 31's objects, rendered."""
    body = client.get("/api/perception/room", headers=auth()).json()
    assert body["missing"] == [], body["missing"]
    assert body["room_now"]["n_present"] == 1
    assert body["room_now"]["names"] == ["Ryan"]

    people = {p["key"]: p for p in body["people"]}
    assert set(people) == {ID_KEY, ANON_KEY, "anon:b8d2a2"}

    here = people[ID_KEY]
    assert here["on_roster"] and here["in_view"] and here["attentive"] is True
    assert here["display"] == "Ryan" and here["introduced"] is True
    assert here["bearing_deg"] == pytest.approx(-5.88, abs=0.01), \
        "the bearing is the roster's, in degrees beside the radians"
    assert here["last_seen_age_s"] == 0.4

    banked = people[ANON_KEY]
    assert banked["prototypes"] == pv.BANK_SLOTS, "the bank is on the anon row"
    assert banked["enrolled_by"] == "conversation", "task 32 Part B's path"
    assert banked["on_roster"] is False and banked["in_view"] is False, \
        "a durable row is not a claim that the person is in the room"

    stranger = people["anon:b8d2a2"]
    assert stranger["display"] == "not yet introduced", "the brief's words"
    assert stranger["name"] is None and stranger["introduced"] is False

    objects = {o["key"]: o for o in body["objects"]}
    assert len(objects) == 3
    assert objects["obj:shelf:156"]["admitted"] is True
    assert objects["obj:desk:9"]["admitted"] is False, \
        "an object the live snapshot no longer admits still has a row and a bearing"
    for obj in objects.values():
        assert obj["bearing_rad"] is not None and obj["bearing_deg"] is not None

    cam = body["camera"]
    assert cam["camera_ok"] is True and cam["camera"] == "ok"
    assert cam["camera_dark_s"] == 0.0 and cam["camera_frozen_s"] == 0.0
    assert cam["fault_counts"] == {"dark": 3, "frozen": 0, "transport": 1}, \
        "three reports of one dark fault, and one transport report"
    assert cam["fault_episodes"] == {"dark": 1, "frozen": 0, "transport": 1}, \
        "a fault re-reported every 10 s is still one fault"
    assert cam["last_self_heal"]["event"] == "app_restart_suppressed"
    assert cam["last_recovery"]["was"] == "dark"


def test_the_room_page_renders_a_live_provisional_as_probably_ryan(
    client, fixture_store: Store,
) -> None:
    """Task 32 Part B: 'Provisional labels render as "probably Ryan"'.

    Written through `brain.tools.enrolment`'s own writer rather than by hand,
    so the page is read against the row the tool really produces -- including
    its expiry, which is what makes the second half of this test possible.
    """
    from brain.tools.enrolment import PROVISIONAL_STATE_KEY

    unnamed = "anon:b8d2a2"
    now = time.time()
    fixture_store.set("state", PROVISIONAL_STATE_KEY, {"json": {
        "version": 1, "pending": {
            "b8d2a2": {"name": "Sam", "session_id": "reachy",
                       "expires_at": now + 600.0},
            "deadbe": {"name": "Nobody", "session_id": "reachy",
                       "expires_at": now - 1.0},
        }}}, writer="brain.tools.enrolment")

    body = client.get("/api/perception/room", headers=auth()).json()
    people = {p["key"]: p for p in body["people"]}
    assert people[unnamed]["display"] == "probably Sam"
    assert people[unnamed]["provisional"] == "Sam"
    assert people[unnamed]["name"] is None, \
        "a guess is never promoted to the label; `name` stays null"
    assert people[unnamed]["introduced"] is False
    assert "deadbe" not in body["provisional"], "an expired guess is not shown"

    # A confirmed label wins over a pending guess about the same person.
    assert people[ANON_KEY]["display"] == "Ryan"


def test_the_person_page_on_the_fixture_store(client, fixture_store: Store) -> None:
    """The brief's four: prototypes banked, enrolled by, first and last seen,
    wakes delivered."""
    body = client.get(f"/api/perception/person?key={ANON_KEY}", headers=auth()).json()
    assert body["exists"] is True
    assert body["name"] == "Ryan" and body["enrolled_by"] == "conversation"
    assert body["pid"] == PID

    bank = body["bank"]
    assert bank["banked"] == pv.BANK_SLOTS and bank["free"] == 0
    assert bank["slots"] == pv.BANK_SLOTS
    assert [s["prototype_index"] for s in bank["prototypes"]] == list(range(12))
    assert len(bank["buckets"]) == 3, "three distinct (bri,yaw,roll) buckets seeded"

    assert body["first_seen"] and body["last_seen"]
    assert body["first_seen"] <= body["last_seen"]

    wakes = body["wakes"]
    assert wakes["delivered_count"] == 1 and wakes["spoke_count"] == 1
    assert len(wakes["raised"]) == 1
    assert len(wakes["enrolment"]) == 1, \
        "enrolment_wake is source=gateway, not source=perception, and is still this person's"
    assert wakes["enrolment"][0]["outcome"] == "confirmed"

    assert [a["key"] for a in body["also_keyed"]] == [ID_KEY], \
        "enrolment rekeys and does not delete; the page names the other row"
    assert any(e["event"] == "person.identity_resolved" for e in body["events"])


def test_the_person_page_never_renders_an_embedding(
    client, fixture_store: Store,
) -> None:
    """Migration 0011: the embedding is a 2048-byte float32 vector, not a
    picture. The whole payload is walked -- a key named `embedding` anywhere,
    or any `bytes` value, fails -- because an allow-list that is only asserted
    at the top level is not an allow-list."""
    r = client.get(f"/api/perception/person?key={ANON_KEY}", headers=auth())
    body = r.json()

    def walk(node, path="$"):
        if isinstance(node, dict):
            for k, v in node.items():
                assert k != "embedding", f"an embedding key reached {path}"
                walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, f"{path}[{i}]")
        else:
            assert not isinstance(node, (bytes, bytearray)), f"bytes at {path}"

    walk(body)
    # The JSON *key* form, which is what a leak would look like on the wire.
    # The word itself is in the payload twice on purpose -- `embedding_bytes`
    # and the note that says the vector is never rendered -- so the bare word
    # is not the thing to assert on.
    assert '"embedding"' not in r.text
    assert "embedding" not in pv.PROTOTYPE_FIELDS
    # And the row really did have one, so this is not vacuous.
    row = fixture_store.get("face_prototypes", f"{ANON_KEY}#0")
    assert len(row["embedding"]) == 2048


def test_the_fault_line_over_the_last_day(client, fixture_store: Store) -> None:
    """"the perception fault line (dark, frozen, transport) over the last day"."""
    body = client.get("/api/perception/faults", headers=auth()).json()
    assert body["hours"] == 24
    assert body["totals"]["reports"] == {"dark": 3, "frozen": 0, "transport": 1}
    assert body["totals"]["episodes"] == {"dark": 1, "frozen": 0, "transport": 1}
    assert body["totals"]["recovered"] == 1
    assert body["totals"]["self_heal"] == 1
    assert len(body["buckets"]) == 25, \
        "one bucket per calendar hour the window touches: a 24 h window that " \
        "starts mid-hour touches 25 of them, and the last is the current hour"
    assert sum(b["dark"] for b in body["buckets"]) == 3, \
        "every row inside the window lands in a bucket, the current hour included"

    dark = body["episodes"]["dark"][0]
    assert dark["reports"] == 3 and dark["state"] == "dark"
    assert dark["http_status"] == 503

    transport = body["episodes"]["transport"][0]
    assert transport["state"] == "error", "the ledger's word"
    assert transport["fault"] == "transport", "the page's word"
    assert body["fault_states"]["transport"] == "error", \
        "the map between them travels with the response"
    assert "Connection refused" in transport["error"]


def test_the_fault_window_is_bounded_and_out_of_range_is_422(client) -> None:
    """`GET /api/mind/affect?days=`'s rule, applied here."""
    assert client.get("/api/perception/faults?hours=1", headers=auth()).status_code == 200
    assert client.get("/api/perception/faults?hours=336",
                      headers=auth()).status_code == 200
    for bad in ("0", "337", "-1", "lots"):
        r = client.get(f"/api/perception/faults?hours={bad}", headers=auth())
        assert r.status_code == 422, (bad, r.status_code)
    assert client.get("/api/perception/room?hours=999",
                      headers=auth()).status_code == 422


# ------------------------------------------------------------- the thumbnail


def _jpeg(width: int, height: int) -> bytes:
    """A minimal baseline JPEG header claiming `width` x `height`.

    Not a real image and it does not need to be: what is under test is the
    route's bound check, which reads the SOF segment and never decodes. The
    bytes are SOI, an SOF0 whose length is 11, and EOI.
    """
    sof = b"\xff\xc0\x00\x0b\x08" + height.to_bytes(2, "big") + \
        width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + sof + b"\xff\xd9"


def test_jpeg_size_reads_the_sof_and_refuses_anything_else() -> None:
    assert jpeg_size(_jpeg(640, 360)) == (640, 360)
    assert jpeg_size(_jpeg(1920, 1080)) == (1920, 1080)
    assert jpeg_size(b"") is None
    assert jpeg_size(b"not a jpeg at all") is None
    assert jpeg_size(b"\xff\xd8\xff\xd9") is None, "SOI then EOI: no SOF"
    assert jpeg_size(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32) is None
    # A JPEG whose SOF sits behind an APP0 segment, which is the ordinary case.
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    assert jpeg_size(b"\xff\xd8" + app0 + _jpeg(320, 240)[2:]) == (320, 240)


def test_the_thumbnail_is_served_with_its_size_and_age(
    client, app, tmp_path: Path,
) -> None:
    api = app.state.console
    api.frame_path = tmp_path / "frame.jpg"
    api.frame_path.write_bytes(_jpeg(640, 360))

    r = client.get("/api/perception/frame", headers=auth())
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["X-Frame-Size"] == "640x360"
    assert float(r.headers["X-Frame-Age-S"]) < 5.0
    assert r.content == _jpeg(640, 360), "the bytes as written, unmodified"


def test_the_thumbnail_is_refused_when_it_is_larger_than_the_faces_frame(
    client, app, tmp_path: Path,
) -> None:
    """The brief's bound, checked by the READER.

    The faces document says the decoded frame is 1920x1080, so 1920x1080 is
    served and 1921x1080 is not. A bound only the writer checks is a bound
    nobody checks: this end would serve whatever was dropped in the file.
    """
    api = app.state.console
    api.frame_path = tmp_path / "frame.jpg"
    api.faces_path = tmp_path / "faces.json"
    api.faces_path.write_text(json.dumps({
        "ts": time.time(), "camera": "new", "frame": {"w": 1920, "h": 1080},
        "faces": [],
    }), encoding="utf-8")

    api.frame_path.write_bytes(_jpeg(1920, 1080))
    ok = client.get("/api/perception/frame", headers=auth())
    assert ok.status_code == 200, ok.text
    assert ok.headers["X-Frame-Bound"] == "1920x1080 (faces.json)", \
        "the bound is read from the faces feed itself, not from a constant"

    api.frame_path.write_bytes(_jpeg(1921, 1080))
    too_wide = client.get("/api/perception/frame", headers=auth())
    assert too_wide.status_code == 503, too_wide.text
    detail = too_wide.json()["error"]["detail"]
    assert (detail["w"], detail["bound_w"]) == (1921, 1920)

    api.frame_path.write_bytes(_jpeg(640, 1081))
    too_tall = client.get("/api/perception/frame", headers=auth())
    assert too_tall.status_code == 503
    assert too_tall.json()["error"]["detail"]["h"] == 1081


def test_the_bound_falls_back_and_says_so_when_the_faces_feed_is_gone(
    client, app, tmp_path: Path,
) -> None:
    """A missing faces document must NARROW the check, never disable it."""
    api = app.state.console
    api.frame_path = tmp_path / "frame.jpg"
    api.faces_path = tmp_path / "nothing-here.json"

    api.frame_path.write_bytes(_jpeg(640, 360))
    r = client.get("/api/perception/frame", headers=auth())
    #: `, r.text` AND NOT A BARE COMPARE (280 step 7). This test is one of the
    #: five declared clock-shift ARTEFACTS, exempt because it reads the age of a
    #: file IT CREATED -- and under `--tb=line` its failure printed
    #: `assert 503 == 200` and nothing else, so the property that earns the
    #: exemption was invisible to the gate that grants it. The body carries
    #: `age_s`, which is that property; an exemption whose evidence is in
    #: nobody's output is an allowlist entry nobody can re-derive.
    assert r.status_code == 200, r.text
    assert r.headers["X-Frame-Bound"] == "1920x1080 (fallback)"
    assert FRAME_BOUND_FALLBACK == (1920, 1080)

    api.frame_path.write_bytes(_jpeg(2560, 1440))
    assert client.get("/api/perception/frame", headers=auth()).status_code == 503


def test_the_thumbnail_is_refused_when_it_is_stale_missing_or_not_a_jpeg(
    client, app, tmp_path: Path,
) -> None:
    api = app.state.console
    api.frame_path = tmp_path / "frame.jpg"

    missing = client.get("/api/perception/frame", headers=auth())
    assert missing.status_code == 503
    assert "PERCEPTION_FRAME_SNAPSHOT" in missing.json()["error"]["detail"]["enable"], \
        "the 503 names the switch, because that is the answer nine times in ten"

    api.frame_path.write_bytes(b"this is not a jpeg")
    assert client.get("/api/perception/frame", headers=auth()).status_code == 503

    api.frame_path.write_bytes(_jpeg(640, 360))
    import os

    old = time.time() - (api.frame_stale_s + 60.0)
    os.utime(api.frame_path, (old, old))
    stale = client.get("/api/perception/frame", headers=auth())
    assert stale.status_code == 503
    assert stale.json()["error"]["detail"]["age_s"] > api.frame_stale_s

    api.frame_path.write_bytes(b"\xff\xd8" + b"\x00" * (FRAME_MAX_BYTES + 1))
    oversize = client.get("/api/perception/frame", headers=auth())
    assert oversize.status_code == 503
    assert oversize.json()["error"]["detail"]["max_bytes"] == FRAME_MAX_BYTES


def test_the_body_camera_is_still_unavailable(client) -> None:
    """Contract difference 2: one camera, on the head link."""
    r = client.get("/api/perception/frame?source=body", headers=auth())
    assert r.status_code == 503
    assert r.json()["error"]["detail"]["available"] is False
    assert client.get("/api/perception/frame?source=nose",
                      headers=auth()).status_code == 422


# ------------------------------------------------------------- the two stubs
#
# `gallery` and `enroll` were stubs here from task 33 Part C. Task 116 built
# both; their tests are `tests/contract/test_console_people.py`.


# -------------------------------------------------------------- the contract


def test_the_contract_names_the_two_vocabulary_differences() -> None:
    """The two places the brief's words and the store's words differ, both of
    which cost a reader an hour if they are only in a docstring."""
    text = CONTRACT.read_text(encoding="utf-8")
    assert "`transport` is the page's word for `error`" in text
    assert "`enrolment_wake` is not a perception ledger row" in text
    assert "never the `embedding`" in text
    assert pv.FAULT_STATES["transport"] == "error"
    assert pv.WAKE_SOURCES == ("perception", "gateway")


# =======================================================================
# Task 34 Part A: the reverse channel
# =======================================================================
#
# The shapes below were read off `~/Repos/RRRobot/service/app/debug_http.py`
# and `room_model.py` (read-only; Ryan's repo), and the two PATHS off the
# deployed Pi's own venv over ssh, not off `docs/rules/perception.md` section
# 12 -- which writes `/attention/object_bearing` for a route the service
# dispatches as `/object_bearing`.

#: The object fixture's own stamp (`_seed`). Every assertion about ordering
#: pins `now` to a fixed offset from it, because the fixture's timestamps are
#: fixed and a wall-clock `now` would make each age a function of the year.
SEED_TS = _stamp()


def _at(seconds: float) -> float:
    """`seconds` after the fixture's stamp, as an epoch float."""
    return pv._epoch(SEED_TS) + seconds


def _iso(epoch: float) -> str:
    """An epoch back to the store's spelling, for a row stamped mid-test."""
    import datetime as _dt
    return (_dt.datetime.fromtimestamp(epoch, _dt.UTC)
            .isoformat(timespec="milliseconds").replace("+00:00", "Z"))


# --------------------------------------------------- the paths themselves


def test_the_two_reverse_channel_paths_are_the_ones_the_pi_actually_builds() -> None:
    """The compatibility claim, executed rather than asserted in prose.

    `rrrobot/tools/core_tools.py:269-274` and
    `rrrobot/audio_coordinator.py:622-628` both derive their address by
    stripping a trailing `/faces.json` off `FACE_WIDE_SERVICE_URL` and
    appending a literal. This reproduces that derivation over OUR faces route
    and requires the results to be the two routes this slice serves. **Only
    the second literal carries `/attention`.**
    """
    faces = "/api/perception/faces.json"
    base = faces[:-len("/faces.json")] if faces.endswith("/faces.json") else faces.rstrip("/")
    assert base + "/object_bearing" == OBJECT_BEARING
    assert base + "/attention/refresh_target" == REFRESH_TARGET


def test_the_rules_files_transcribed_path_is_not_served(client) -> None:
    """`docs/rules/perception.md` section 12 writes
    `GET /attention/object_bearing?ref=`. Serving that INSTEAD would have been
    invisible: the Pi's caller is `except Exception -> None` with one
    `logger.debug`. Serving it AS WELL would make the wrong path look right to
    the next reader, so it 404s and the difference stays visible."""
    r = client.get("/api/perception/attention/object_bearing?ref=shelf", headers=auth())
    assert r.status_code == 404, r.status_code


def test_a_missing_ref_is_the_old_services_400_and_its_words(client) -> None:
    """`debug_http.py:453-456`: `{"error": "missing ?ref=<object>"}`, status
    400. Not this API's 422 -- the reader is a robot."""
    r = client.get(OBJECT_BEARING, headers=auth())
    assert r.status_code == 400, r.status_code
    assert "missing ?ref=<object>" in json.dumps(r.json())


# ----------------------------------------------------- on an empty store


def test_object_bearing_on_an_empty_store_is_found_false_not_404(client) -> None:
    """`resolve_object_bearing`'s no-candidate branch (`room_model.py:1429`).
    `_try_object_look` reads `found` and falls through to the person-look path
    on a false, so a 404 would turn `[LOOK:gavin]` into a transport error."""
    r = client.get(f"{OBJECT_BEARING}?ref=shelf", headers=auth())
    assert r.status_code == 200, r.status_code
    body = r.json()
    assert body["found"] is False
    assert body["ref"] == "shelf"
    assert body["class"] == "shelf"
    assert body["reason"] == "no located object of that class"


@pytest.mark.parametrize("long_, index, centre_deg", [(0, 3, -50.0), (1, 0, -110.0)])
def test_refresh_target_on_an_empty_store_explores_the_coldest_reachable_bucket(
    client, long_: int, index: int, centre_deg: float,
) -> None:
    """Nothing overdue and nothing ever swept: every bucket is at RRRobot's
    `0.0` stamp, `min()` takes the first REACHABLE one, and the envelope is
    what "reachable" means. `long=0` keeps `|centre| <= 60`, which starts at
    bucket 3 (-50 deg); `long=1` drops the filter and starts at bucket 0."""
    body = client.get(f"{REFRESH_TARGET}?long={long_}", headers=auth()).json()
    assert body["found"] is True
    assert body["mode"] == "explore"
    assert body["kind"] == "sector"
    assert body["ref"] == f"sector{index}"
    assert body["azimuth_deg"] == pytest.approx(centre_deg, abs=0.05)
    assert body["last_swept_age_s"] is None
    assert body["presence_confident"] is False
    assert body["yaw_envelope_deg"] == (120.0 if long_ else 60.0)


def test_the_envelope_and_the_buckets_are_rrrobots_numbers() -> None:
    """`room_model.py:95` `REFRESH_YAW_MAX_DEG = 60`, `:98` `N_EXPLORE_BUCKETS
    = 12`, `:99` `EXPLORE_RANGE_RAD = radians(120)`, `:90-91` the two re-verify
    horizons, `:93` the presence threshold."""
    assert pv.REFRESH_YAW_MAX_DEG == 60.0
    assert pv.N_EXPLORE_BUCKETS == 12
    assert pv.EXPLORE_RANGE_DEG == 120.0
    assert pv.REVERIFY_HORIZON_OBJECT_S == 120.0
    assert pv.REVERIFY_HORIZON_PERSON_S == 30.0
    assert pv.PRESENCE_CONFIDENT_TH == 0.67
    centres = [round(math.degrees(pv._explore_bucket_centre(i)), 1) for i in range(12)]
    assert centres == [-110.0, -90.0, -70.0, -50.0, -30.0, -10.0,
                       10.0, 30.0, 50.0, 70.0, 90.0, 110.0]


# ------------------------------------------------ on task 31's object fixture


def test_object_bearing_on_the_fixture_store(client, fixture_store: Store) -> None:
    """The shelf: the one object `room_now` still admits, so its `bearing_conf`
    is the LIVE persistence and not the column's. Every field
    `resolve_object_bearing` returns, plus the two `debug_http` adds."""
    body = client.get(f"{OBJECT_BEARING}?ref=shelf", headers=auth()).json()
    assert body["found"] is True
    assert body["ambiguous"] is False
    assert body["ref"] == "shelf"
    assert body["class"] == "shelf"
    assert body["azimuth_rad"] == pytest.approx(-0.6596)
    assert body["azimuth_deg"] == pytest.approx(-37.8, abs=0.05)
    # `command_yaw_deg` is `COMMANDED_YAW_SIGN * degrees(azimuth)`, sign -1.
    assert body["yaw_deg"] == pytest.approx(37.8, abs=0.05)
    assert body["bearing_conf"] == pytest.approx(0.99, abs=0.001)
    assert body["n_matches"] == 1
    assert body["object_id"] == "obj:shelf:156"
    assert body["instance_id"] == "156"
    assert body["admitted"] is True
    assert body["frame"] == "head_camera"
    assert body["last_bearing_age_s"] is not None
    # The two RRRobot fields this store cannot fill, served and null.
    assert body["elevation_rad"] is None
    assert body["description"] is None


def test_an_unadmitted_object_still_answers_from_the_durable_row(
    client, fixture_store: Store,
) -> None:
    """`room_now.objects` holds only the shelf. The desk is still in
    `entities` with its bearing and its last persistence, which is what a
    `[LOOK:desk]` an hour later has to work from."""
    body = client.get(f"{OBJECT_BEARING}?ref=desk", headers=auth()).json()
    assert body["found"] is True
    assert body["admitted"] is False
    assert body["bearing_conf"] == pytest.approx(0.775, abs=0.001)
    assert body["azimuth_rad"] == pytest.approx(-0.5710)


def test_the_class_alias_table_is_carried_into_the_ref(
    client, fixture_store: Store,
) -> None:
    """`_normalize_class` (`room_model.py:343`) lowercases, collapses
    non-alphanumerics to `_`, then applies the alias table -- so the robot
    saying `water bottle` reaches the `bottle` row. Our carry of the table is
    `perception/detect_objects.py:84`."""
    body = client.get(f"{OBJECT_BEARING}?ref=Water%20Bottle", headers=auth()).json()
    assert body["found"] is True
    assert body["ref"] == "Water Bottle"
    assert body["class"] == "bottle"
    assert body["object_id"] == "obj:bottle:6"


def test_the_entity_key_resolves_as_well_as_the_class(
    client, fixture_store: Store,
) -> None:
    """The brief's "by label or id". Additive to RRRobot, which matched the
    class alone; the robot's `[LOOK:(\\w+)]` capture cannot send a key."""
    body = client.get(f"{OBJECT_BEARING}?ref=obj:desk:9", headers=auth()).json()
    assert body["found"] is True
    assert body["object_id"] == "obj:desk:9"
    assert body["n_matches"] == 1


def test_two_instances_of_one_class_pick_the_most_salient_and_flag_ambiguous(
    fixture_store: Store,
) -> None:
    """`ambiguous` is INFORMATIONAL: RRRobot's own comment says the caller
    still turns to `best`, and `_try_object_look` does -- it gates on
    `bearing_conf` alone. `best` is `(confidence, last_seen)` descending.

    **Task 36 C.2 narrowed what counts as a second instance**, and the second
    shelf here is stamped `SEED_TS` and read ten minutes later, so it is one
    the room model would have forgotten. It is given a fresh stamp, because
    the thing this test is for is the case of two shelves the robot can see.
    `test_a_forgotten_second_instance_does_not_make_the_answer_ambiguous` is
    the other half."""
    fixture_store.set("entities", "obj:shelf:900", {
        "kind": "object", "label": "shelf", "yaw": 0.9, "frame": "head_camera",
        "last_seen": _iso(_at(599.0)), "confidence": 0.4, "source": "head",
    }, writer="perception.objects")
    body = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert body["n_matches"] == 2
    assert body["ambiguous"] is True
    assert body["located"] is True
    assert body["object_id"] == "obj:shelf:156"          # the higher confidence
    assert body["bearing_conf"] == pytest.approx(0.99, abs=0.001)


def test_the_forget_rule_is_perceptions_own_numbers_and_not_a_second_pair() -> None:
    """The route re-implements `perception/persistence.py`'s forget rule
    because the brain imports no perception module (the same reason its alias
    table is re-implemented). Two copies of a number are two numbers unless
    something holds them together; this is that something."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                           / "perception" / "src"))
    from perception import persistence as pp

    assert pv.OBJECT_FORGET_TH == pp.OBJECT_FORGET_TH
    assert pv.OBJECT_TTL_S == pp.OBJECT_TTL_S
    # and the rule itself agrees at the boundary, from both sides
    assert pp.object_is_located(pv.OBJECT_FORGET_TH)
    assert not pp.object_is_located(pv.OBJECT_FORGET_TH - 1e-9)


def test_a_forgotten_second_instance_does_not_make_the_answer_ambiguous(
    fixture_store: Store,
) -> None:
    """TASK 36 PART C.2, and the fault it comes from: on gx10-1
    `object_bearing` answered `ambiguous: true` with `n_matches` 23 for
    `shelf`, in a room with one shelf, because `entities` holds every sighting
    ever admitted and nothing deletes. A row whose persistence has decayed
    below `OBJECT_FORGET_TH` is not a second shelf; it is a memory of this
    one."""
    fixture_store.set("entities", "obj:shelf:901", {
        "kind": "object", "label": "shelf", "yaw": 0.9, "frame": "head_camera",
        "last_seen": SEED_TS, "confidence": 1.0, "source": "head",
    }, writer="perception.objects")
    body = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert body["n_matches"] == 1
    assert body["ambiguous"] is False
    assert body["located"] is True
    assert body["object_id"] == "obj:shelf:156"


def test_a_row_retired_into_another_is_not_a_second_instance(
    fixture_store: Store,
) -> None:
    """Task 36 C.3 writes `merged_into` on the duplicates it consolidates, the
    way migration 0012 does for a person. A reader that counted them would
    undo the consolidation on the first `[LOOK:shelf]` after it."""
    fixture_store.set("entities", "obj:shelf:902", {
        "kind": "object", "label": "shelf", "yaw": 0.9, "frame": "head_camera",
        "last_seen": _iso(_at(599.0)), "confidence": 0.9, "source": "head",
    }, writer="perception.objects")
    loud = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert loud["n_matches"] == 2 and loud["ambiguous"] is True
    fixture_store.set("entities", "obj:shelf:902",
                      {"kind": "object", "merged_into": "obj:shelf:156"},
                      writer="enrolment")
    body = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert body["n_matches"] == 1
    assert body["ambiguous"] is False


def test_when_every_instance_has_decayed_the_durable_row_still_answers(
    fixture_store: Store,
) -> None:
    """The layer under C.2: task 34's decision is kept. A class whose every
    instance the model would have forgotten still answers from the table --
    "what a `[LOOK:desk]` an hour later has to work from" -- with `located`
    false saying, in the document, that this is memory and not sight."""
    body = pv.object_bearing(fixture_store, "desk", now=_at(600.0))
    assert body["found"] is True
    assert body["located"] is False
    assert body["admitted"] is False
    # and `bearing_conf` is still the stored number, so the Pi's 0.25 floor
    # sees what task 34 published rather than a decayed zero
    assert body["bearing_conf"] == pytest.approx(0.775, abs=0.001)


def test_refresh_target_on_the_fixture_picks_the_most_overdue_person(
    fixture_store: Store,
) -> None:
    """Ten minutes on from the fixture's stamp.

    Not "the attentive person" and not "the freshest object", which is what the
    brief says: the pick is the most OVERDUE by `age / horizon`, and a person
    wins because the horizon is 30 s against an object's 120 s. `id:Ryan` is
    the attentive one and is skipped -- the roster puts it 0.4 s old, inside
    the 4 s in-view grace, so it is on camera and not a glance target.
    """
    body = pv.refresh_target(fixture_store, now=_at(600.0))
    assert body["found"] is True
    assert body["mode"] == "reverify"
    assert body["kind"] == "person"
    assert body["key"] == ANON_KEY
    assert body["ref"] == "Ryan"
    assert body["identity"] == "Ryan"
    assert body["pid"] == PID
    assert body["horizon_s"] == 30.0
    assert body["staleness"] == pytest.approx(600.0 / 30.0, abs=0.05)
    assert body["azimuth_rad"] == pytest.approx(-0.3493)
    assert body["yaw_deg"] == pytest.approx(20.0, abs=0.05)
    assert body["presence_confident"] is True           # roster persistence 1.0
    assert body["attentive"] is None                    # ANON is not on the roster


def test_the_attentive_person_on_camera_is_skipped_not_preferred(
    fixture_store: Store,
) -> None:
    """The same run, stated as the negative. `id:Ryan` carries
    `attentive: True` and `last_seen_age_s: 0.4` on the roster; it is never the
    answer, at any `long`."""
    for long_ in (False, True):
        body = pv.refresh_target(fixture_store, long_=long_, now=_at(600.0))
        assert body.get("key") != ID_KEY, (long_, body)


def test_everything_inside_the_in_view_grace_falls_through_to_explore(
    fixture_store: Store,
) -> None:
    """One second after the fixture's stamp nothing is off camera, so there is
    nothing to re-verify and the answer is a sector. Buckets 3, 4 and 5 hold
    the fixture's bearings, so the coldest reachable one is 6."""
    body = pv.refresh_target(fixture_store, now=_at(1.0))
    assert body["mode"] == "explore"
    assert body["ref"] == "sector6"
    assert body["azimuth_deg"] == pytest.approx(10.0, abs=0.05)
    assert body["yaw_deg"] == pytest.approx(-10.0, abs=0.05)
    assert body["last_swept_age_s"] is None


def test_a_bucket_a_sighting_falls_in_is_swept_and_is_not_the_explore_pick(
    fixture_store: Store,
) -> None:
    """The stand-in for RRRobot's `set_camera_pose` stamp, which needs a head
    pose the brain does not have. A bucket holding a sighting is warm; one
    holding none is at `0.0`, the state RRRobot's unswept bucket was in."""
    body = pv.refresh_target(fixture_store, now=_at(1.0))
    picked = int(body["ref"].removeprefix("sector"))
    warm = {pv._explore_bucket_for(y) for y in (-0.6596, -0.5710, -0.7566, -0.3493)}
    assert picked not in warm, (picked, sorted(warm))


def test_the_long_flag_widens_the_envelope_and_the_clamp(
    fixture_store: Store,
) -> None:
    """`debug_http.py:469-478`: `long` swaps `yaw_max_rad` for `None` and the
    clamp from 60 to 120. Bucket 0's centre is -110 deg, which only a long
    glance can reach or command."""
    body = pv.refresh_target(fixture_store, long_=True, now=_at(1.0))
    assert body["mode"] == "explore"
    assert body["ref"] == "sector0"
    assert body["yaw_envelope_deg"] == 120.0
    assert body["yaw_deg"] == pytest.approx(110.0, abs=0.05)


@pytest.mark.parametrize("raw", ["1", "true", "TRUE", "yes"])
def test_long_is_parsed_the_lenient_way_the_old_service_parsed_it(
    client, fixture_store: Store, raw: str,
) -> None:
    """`debug_http.py:469`: `in ("1", "true", "yes")` after `.lower()`. This
    API's own `_flag` would answer 422 to three of these four."""
    body = client.get(f"{REFRESH_TARGET}?long={raw}", headers=auth()).json()
    assert body["long"] is True
    assert body["yaw_envelope_deg"] == 120.0


def test_an_absent_long_means_short_because_the_pi_omits_it(
    client, fixture_store: Store,
) -> None:
    """`audio_coordinator.py:628`: `params=({"long": "1"} if long_ else None)`.
    The short case sends no parameter at all, so absent must not mean long."""
    body = client.get(REFRESH_TARGET, headers=auth()).json()
    assert body["long"] is False
    assert body["yaw_envelope_deg"] == 60.0


def test_the_yaw_command_sign_is_rrrobots_and_is_applied_once() -> None:
    """`spatial.py:60` `COMMANDED_YAW_SIGN` defaults to -1.0 and nothing in
    `~/Repos/RRRobot` sets `PRESENCE_COMMANDED_YAW_SIGN`, so -1.0 is what the
    deployed service used. `spatial.py:150` applies it once, and the Pi feeds
    `yaw_deg` straight to `look_yaw_with_hold` without touching the sign."""
    assert pv.COMMANDED_YAW_SIGN == -1.0
    assert pv._command_yaw_deg(math.radians(30.0)) == pytest.approx(-30.0)
    assert pv._command_yaw_deg(math.radians(-30.0)) == pytest.approx(30.0)


# ==========================================================================
# Task 35 Part H: `[LOOK:<person>]`
# ==========================================================================
#
# The finding this fixes (results 35, "The reverse channel's object look"):
# `SELECT COUNT(*) FROM turns WHERE role='assistant' AND text LIKE '%[LOOK:%'`
# is 491 over the store's life, the tags are overwhelmingly `[LOOK:ryan]`, and
# 829 `pull_counters` rows on 2026-09-13 carry `last_ref "ryan"` -- every one
# answered "no located object of that class". The head has never once turned
# toward a person because it was asked to.
#
# The roster rows below are the fixture's own, which were transcribed off the
# live store; the live row on 2026-09-13T21:06:15Z is the same shape
# (`key id:Ryan`, `pid 450ed9`, `bearing_rad -0.0045`, `persistence 1.0`).


def _reroster(store: Store, *rows: dict) -> None:
    """Replace `state.room_now.roster` and leave the rest of the tick alone."""
    payload = dict(store.get("state", "room_now")["json"])
    payload["roster"] = [dict(r) for r in rows]
    store.set("state", "room_now", {"json": payload}, writer="perception.room")


@pytest.fixture
def persons_on(monkeypatch) -> None:
    """Part H's person branch, armed for one test.

    `PERCEPTION_OBJECT_BEARING_PERSONS` is read once at import, the way
    `PERCEPTION_COMMANDED_YAW_SIGN` is, so a test arms the constant rather than
    an environment the app has already read. **It is off in the shipped code
    and every test below that does not take this fixture is asserting the off
    state**, which is the state tonight's brain restart publishes.
    """
    monkeypatch.setattr(pv, "OBJECT_BEARING_PERSONS", True)


def _roster_row(**over: object) -> dict:
    """The fixture's roster row, with overrides. `perception/room.py:_person`
    is where these keys come from, in this order."""
    row = {
        "key": ID_KEY, "identity": "Ryan", "pid": PID, "status": "known",
        "attentive": True, "last_seen": SEED_TS, "last_seen_age_s": 0.4,
        "present_s": 597.5, "in_view": True, "entered": True,
        "confidence": 0.7046, "persistence": 1.0, "bearing_rad": -0.1026,
        "bearing_deg": -5.88, "frame": "head_camera",
    }
    row.update(over)
    return row


def test_a_person_ref_on_an_empty_store_is_found_false_not_404(persons_on, client) -> None:
    """No roster, no objects, and the answer is still an answer. A 404 would
    reach `_try_object_look`'s `except Exception -> None` as a transport error
    rather than as "not a located object", which is the same behaviour by
    accident on this path and not on the counters."""
    r = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth())
    assert r.status_code == 200, r.status_code
    body = r.json()
    assert body["found"] is False
    assert body["ref"] == "ryan"
    assert body["reason"] == "no located object of that class"


def test_the_roster_of_one_answers_a_person_in_the_objects_shape(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The whole of Part H in one response: `[LOOK:ryan]` resolves, and it
    resolves in the shape `core_tools._try_object_look` already parses.

    `class` is the identity, `object_id`/`instance_id` are the roster row's key
    and pid, `last_bearing_age_s` is the roster's `last_seen_age_s`, and the
    bearing is the roster's `bearing_rad` put through the one derivation this
    module has: `yaw_deg = COMMANDED_YAW_SIGN * degrees(azimuth)`, sign -1.
    """
    body = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth()).json()
    assert body["found"] is True
    assert body["kind"] == "person"
    assert body["ambiguous"] is False
    assert body["ref"] == "ryan"
    assert body["class"] == "Ryan"
    assert body["azimuth_rad"] == pytest.approx(-0.1026)
    assert body["azimuth_deg"] == pytest.approx(-5.9, abs=0.05)
    assert body["yaw_deg"] == pytest.approx(5.9, abs=0.05)
    # The roster's PERSISTENCE, not its face-match `confidence` of 0.7046.
    assert body["bearing_conf"] == pytest.approx(1.0, abs=0.001)
    assert body["n_matches"] == 1
    assert body["object_id"] == ID_KEY
    assert body["instance_id"] == PID
    assert body["last_bearing_age_s"] == pytest.approx(0.4)
    assert body["admitted"] is True
    assert body["frame"] == "head_camera"
    assert body["elevation_rad"] is None
    assert body["description"] is None


def test_the_person_answer_carries_every_field_the_pi_reads(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`_try_object_look` (`core_tools.py:292-315`) reads exactly `found`,
    `bearing_conf`, `yaw_deg`, `n_matches`, `ambiguous` and `azimuth_deg`, and
    refuses the turn when `yaw_deg is None or bearing_conf < 0.25`. The claim
    "the Pi's parser needs no change" is that set being present and turnable,
    so it is asserted rather than said.
    """
    body = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth()).json()
    for field in ("found", "bearing_conf", "yaw_deg", "n_matches",
                  "ambiguous", "azimuth_deg"):
        assert field in body, field
    assert body["yaw_deg"] is not None
    assert float(body["bearing_conf"]) >= 0.25
    # The Pi's own fast-return envelope is 60 deg (`room_model.py:95`); a
    # bearing off a 98 deg HFOV camera is always inside it.
    assert abs(float(body["yaw_deg"])) <= pv.REFRESH_YAW_MAX_DEG


def test_a_pid_ref_resolves_the_person_the_dwell_wake_asked_for(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`docs/rules/perception.md` section 7: the `unknown:<pid>:dwell` wake's
    own text asks the model to `[LOOK:<pid>]`, and `mind_loop/presence.py`'s
    `DWELL_RE` reads that tag back with `\\[LOOK:([A-Za-z0-9_\\-]{1,24})\\]`.
    A pid is the only token the robot has for somebody with no name, so the
    ref grammar has to accept one.
    """
    assert re.fullmatch(r"[A-Za-z0-9_\-]{1,24}", PID)   # DWELL_RE's capture
    body = client.get(f"{OBJECT_BEARING}?ref={PID}", headers=auth()).json()
    assert body["found"] is True
    assert body["kind"] == "person"
    assert body["ref"] == PID
    assert body["object_id"] == ID_KEY
    assert body["instance_id"] == PID


def test_an_unnamed_person_is_reachable_by_pid_and_is_classed_by_it(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The dwell wake's real case: the person has no identity yet, so `class`
    falls back to the pid rather than being null -- `[LOOK:b8d2a2]` has to come
    back saying who it resolved."""
    _reroster(fixture_store,
              _roster_row(),
              _roster_row(key="anon:b8d2a2", identity=None, pid="b8d2a2",
                          status="unknown", bearing_rad=-0.8443,
                          bearing_deg=-48.37, persistence=0.5))
    body = client.get(f"{OBJECT_BEARING}?ref=b8d2a2", headers=auth()).json()
    assert body["found"] is True
    assert body["class"] == "b8d2a2"
    assert body["object_id"] == "anon:b8d2a2"
    assert body["instance_id"] == "b8d2a2"
    assert body["n_matches"] == 1                       # not the other person


def test_a_name_ref_resolves_whatever_its_case(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`[LOOK:RYAN]`, `[LOOK:ryan]` and `[LOOK:Ryan]` are one person. The fold
    is `_normalise_ref`'s, minus the object alias table; `class` comes back as
    the person is really called, because the fold is how a ref REACHES the row
    and not what the row is named."""
    for raw in ("RYAN", "ryan", "Ryan"):
        body = client.get(f"{OBJECT_BEARING}?ref={raw}", headers=auth()).json()
        assert body["found"] is True, raw
        assert body["ref"] == raw
        assert body["class"] == "Ryan", raw
        assert body["object_id"] == ID_KEY


def test_two_roster_rows_for_one_person_pick_the_most_salient_and_flag_ambiguous(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The object branch's rule, on people: rank `(bearing_conf, last_seen)`
    descending and turn to `best` rather than refusing. Two rows for one human
    is the state the person table was in before task 35's repair, and a roster
    that still carries it must not make the head refuse to turn."""
    _reroster(fixture_store,
              _roster_row(),
              _roster_row(key="anon:450ed9", bearing_rad=0.9, bearing_deg=51.57,
                          persistence=0.4, confidence=0.4))
    body = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth()).json()
    assert body["found"] is True
    assert body["n_matches"] == 2
    assert body["ambiguous"] is True                    # 0.9 vs -0.1026 rad
    assert body["object_id"] == ID_KEY                  # persistence 1.0 wins
    assert body["bearing_conf"] == pytest.approx(1.0, abs=0.001)


def test_two_people_close_together_are_matches_but_not_ambiguous(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`AMBIGUITY_TOL_RAD` is 0.44 (`room_model.py:1412`), and it is about the
    ANSWER being uncertain, not about the count. Two rows 0.05 rad apart point
    at the same place, so the flag stays false while `n_matches` is 2."""
    _reroster(fixture_store,
              _roster_row(),
              _roster_row(key="anon:450ed9", bearing_rad=-0.15, bearing_deg=-8.59,
                          persistence=0.9))
    body = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth()).json()
    assert body["n_matches"] == 2
    assert body["ambiguous"] is False


def test_a_ref_matching_neither_an_object_nor_a_person_is_200_and_found_false(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The contract is explicit on both halves and they are different codes:
    no match is 200 with `found: false`, and a missing `?ref=` is 400."""
    r = client.get(f"{OBJECT_BEARING}?ref=gavin", headers=auth())
    assert r.status_code == 200, r.status_code
    assert r.json()["found"] is False
    assert client.get(OBJECT_BEARING, headers=auth()).status_code == 400


def test_an_object_wins_a_collision_with_a_persons_name(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The precedence, executed. The roster is consulted only when no object of
    that class is located, which is what makes Part H additive: `[LOOK:shelf]`
    answers exactly what it answered before this part even with somebody called
    Shelf standing in the room."""
    _reroster(fixture_store, _roster_row(identity="Shelf"))
    body = client.get(f"{OBJECT_BEARING}?ref=shelf", headers=auth()).json()
    assert body["found"] is True
    assert body["kind"] == "object"
    assert body["object_id"] == "obj:shelf:156"
    assert body["azimuth_rad"] == pytest.approx(-0.6596)


def test_the_object_alias_table_is_not_applied_to_a_persons_name(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`water_bottle -> bottle` and `laptop -> screen` are the DETECTOR's
    aliases (`perception/detect_objects.py:105`). A person called Laptop is not
    a screen, so the person fold is case and punctuation only: `[LOOK:laptop]`
    reaches her and `[LOOK:screen]` does not."""
    _reroster(fixture_store, _roster_row(identity="Laptop", pid="c0ffee"))
    hit = client.get(f"{OBJECT_BEARING}?ref=laptop", headers=auth()).json()
    assert hit["found"] is True
    assert hit["kind"] == "person"
    assert hit["class"] == "Laptop"
    miss = client.get(f"{OBJECT_BEARING}?ref=screen", headers=auth()).json()
    assert miss["found"] is False


def test_a_person_with_no_bearing_this_tick_is_found_false_on_purpose(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`perception/room.py:_person` leaves `bearing_rad` null when it saw no
    bbox this tick, and `entities.yaw` is NOT a fallback here: a stale yaw
    turns the head to where somebody used to be, and any `found: true` stops
    the Pi falling through to its own closed-loop person look
    (`core_tools._handle_look`). The refusal is the behaviour the robot has
    today, kept."""
    _reroster(fixture_store, _roster_row(bearing_rad=None, bearing_deg=None))
    body = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth()).json()
    assert body["found"] is False


def test_the_roster_key_resolves_as_well_as_the_name(persons_on, 
    client, fixture_store: Store,
) -> None:
    """The object branch's "by label or id", on people: `id:Ryan` is the row's
    own key and is matched verbatim, the way `obj:desk:9` is."""
    body = client.get(f"{OBJECT_BEARING}?ref={ID_KEY}", headers=auth()).json()
    assert body["found"] is True
    assert body["object_id"] == ID_KEY


def test_the_person_branch_is_counted_as_a_found_pull_on_health(persons_on, 
    client, fixture_store: Store,
) -> None:
    """`pulls.record(OBJECT_BEARING, found=...)` is what said 829 not-founds.
    A person answer has to move the `found` column, or the next reader asking
    "is the reverse channel working" gets the same false negative."""
    client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth())
    routes = client.get("/api/health", headers=auth()).json()["pulls"]["routes"]
    assert routes["object_bearing"]["found"] == 1
    assert routes["object_bearing"]["not_found"] == 0
    assert routes["object_bearing"]["last_ref"] == "ryan"


# ------------------------------------------- the flag, and what OFF must mean


def test_the_person_branch_ships_off(client, fixture_store: Store) -> None:
    """The shipped default, asserted as a value and as the served document.

    `BRAIN_MIND_PRESENCE_WAKES`' shape: the mechanism is built, tested, proved
    against the Pi's own parser, and then armed by somebody who means it. Here
    the reason to wait is specific -- the robot's `[LOOK:<x>]` handler falls
    through to the wide-attention selector on `found: false` and arms a
    closed-loop lock off `faces.json`, and any `found: true` from us replaces
    that with one open-loop `look_yaw_with_hold(yaw, 0.5, 2.5)`. Until the Pi
    arms the selector on a `kind: "person"` answer instead, OFF is the state
    that keeps the tracker.
    """
    assert pv.OBJECT_BEARING_PERSONS is False
    r = client.get(f"{OBJECT_BEARING}?ref=ryan", headers=auth())
    assert r.status_code == 200, r.status_code
    # The whole document, not a field of it: this is the guarantee that the
    # restart landing Part H changes nothing about `[LOOK:ryan]`.
    assert r.json() == {
        "found": False, "ref": "ryan", "class": "ryan",
        "reason": "no located object of that class",
        "frame": "head_camera", "missing": [],
    }


def test_with_the_flag_off_an_object_answer_is_task_34s_document_exactly(
    client, fixture_store: Store,
) -> None:
    """`kind` is Part H's field and is served only in Part H's state. A field
    that appeared in one state and not the other is the parser surprise the
    flag exists to avoid, so OFF means task 34's key set to the key."""
    body = client.get(f"{OBJECT_BEARING}?ref=shelf", headers=auth()).json()
    assert body["found"] is True
    assert "kind" not in body
    # `located` is task 36 C.2's and is served in BOTH states, which is what
    # the rule under this test actually says: no field may come and go with
    # the flag. The frozen set is task 34's plus that one, and
    # `docs/contracts/console-api.md` carries it.
    assert set(body) == TASK_34_OBJECT_FIELDS | {"located"} | D1_POSE_FIELDS


def test_with_the_flag_on_the_object_answer_gains_kind_and_nothing_else(
    persons_on, client, fixture_store: Store,
) -> None:
    """The other half of the same sentence: arming the branch adds exactly one
    field to an OBJECT answer, and it is the diagnostic one."""
    body = client.get(f"{OBJECT_BEARING}?ref=shelf", headers=auth()).json()
    assert body["kind"] == "object"
    assert set(body) - {"kind"} == TASK_34_OBJECT_FIELDS | {"located"} | D1_POSE_FIELDS


def test_the_call_can_override_the_flag_without_an_environment(
    fixture_store: Store,
) -> None:
    """`persons=` is how a harness holds both states in one process. The
    default is the module constant, which is the shipped false."""
    assert pv.object_bearing(fixture_store, "ryan", now=_at(1.0))["found"] is False
    armed = pv.object_bearing(fixture_store, "ryan", now=_at(1.0), persons=True)
    assert armed["found"] is True
    assert armed["kind"] == "person"


@pytest.mark.parametrize(("raw", "expected"), [
    ("1", True), ("true", True), ("TRUE", True), ("yes", True), ("on", True),
    ("0", False), ("", False), ("maybe", False),
])
def test_the_flag_is_read_the_way_the_mind_loops_flags_are_read(
    monkeypatch, raw: str, expected: bool,
) -> None:
    """`mind_loop/loop.py`'s `flag()` vocabulary -- `1`, `true`, `yes`, `on`,
    case-insensitive -- so the one env line that arms this looks like every
    other one in `brain.env`. Read at import, like `COMMANDED_YAW_SIGN`."""
    import importlib

    monkeypatch.setenv("PERCEPTION_OBJECT_BEARING_PERSONS", raw)
    try:
        assert importlib.reload(pv).OBJECT_BEARING_PERSONS is expected
    finally:
        monkeypatch.delenv("PERCEPTION_OBJECT_BEARING_PERSONS", raising=False)
        importlib.reload(pv)
    assert pv.OBJECT_BEARING_PERSONS is False


def test_the_contract_carries_the_flag_its_default_and_the_reason() -> None:
    """The row has to say what has to be true before anyone flips it, not just
    that the setting exists -- the reader of a flag is the person about to
    change it."""
    text = CONTRACT.read_text(encoding="utf-8")
    assert "PERCEPTION_OBJECT_BEARING_PERSONS" in text
    assert "The person branch ships OFF" in text
    assert "brain.env" in text
    assert "What has to be true before anyone flips it" in text


def test_the_contract_carries_the_field_task_36_adds_and_the_rule_behind_it() -> None:
    """`located` is a field the Pi's document now carries in both states, and
    a field nobody wrote down is a field the next reader meets by surprise."""
    text = CONTRACT.read_text(encoding="utf-8")
    assert "`located`" in text
    assert "OBJECT_FORGET_TH" in text and "0.10" in text
    assert "counts INSTANCES" in text


# ------------------------------------ task 111 D.1: the compensated bearing


def test_a_pre_0017_object_row_answers_with_the_camera_frame_and_says_so(
    fixture_store,
):
    """Every one of the store's 29,861 object rows predates migration 0017.

    They carry no pose, so the answer must say `head_camera` and offer no
    compensated angle -- and `yaw_deg`, which the Pi's 60-degree envelope is
    read against, must be exactly what it was before D.1 existed.
    """
    body = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert body["found"] is True
    assert body["frame"] == "head_camera"
    assert body["yaw_frame"] == "head_camera"
    assert body["body_yaw_deg"] is None
    assert body["head_yaw_deg"] is None
    assert body["pose_age_s"] is None
    # unchanged, and asserted against the row rather than a remembered number
    row = fixture_store.get("entities", "obj:shelf:156")
    assert body["yaw_deg"] == pytest.approx(
        round(pv._command_yaw_deg(row["yaw"]), 1))


def test_the_compensated_angle_is_READ_off_the_row_and_never_recomputed(
    fixture_store,
):
    """The whole point of D.1 being write-side: the four fields are CARRIED from
    the row, not derived here.

    **AND THE CLAIM THIS DOCSTRING USED TO MAKE WAS FALSE** (task 112 C.9, found
    by re-running task 111 D.1's mutation audit). It said the row's
    `body_yaw_deg` "is NOT what today's head yaw would give", and 79.79 is
    EXACTLY `42.0 - degrees(-0.6596)`. It could not be otherwise: perception
    writes all three fields from one tick (`room.py`'s `body_yaw =
    round(head.yaw_deg - math.degrees(bearing), 2)`), so a row is
    self-consistent by construction and a recomputation FROM THE ROW'S OWN
    FIELDS is arithmetically identical to the stored number. A mutant that
    recomputes that way survives this test, and no legitimate fixture can kill
    it -- only a row no writer produces could, which is the invented-shape fault
    from the other direction.

    So what this test pins is the CARRY: all four fields arrive from the row and
    the camera-frame answer is untouched by them. The dangerous recomputation is
    a consumer using the CURRENT pose, which this route never fetches -- the
    hazard `object_bearing` names in its own comment ("a consumer that adds the
    CURRENT head yaw to `yaw_deg` is it written a third time") -- and the test
    that would discriminate THAT belongs where the answer is consumed, not here.
    """
    fixture_store.set("entities", "obj:shelf:156", {
        "kind": "object", "label": "shelf", "yaw": -0.6596, "frame": "head_camera",
        "last_seen": _iso(_at(600.0)), "confidence": 0.9896, "source": "head",
        # taken when the head was at +42, which today's pose would not give
        "body_yaw_deg": 79.79, "yaw_frame": "body",
        "head_yaw_deg": 42.0, "pose_age_s": 0.05,
    }, writer="perception.objects")
    body = pv.object_bearing(fixture_store, "shelf", now=_at(600.0))
    assert body["yaw_frame"] == "body"
    assert body["body_yaw_deg"] == pytest.approx(79.79)
    assert body["head_yaw_deg"] == pytest.approx(42.0)
    assert body["pose_age_s"] == pytest.approx(0.05)
    # and the camera-frame answer is untouched by any of it
    assert body["yaw_deg"] == pytest.approx(
        round(pv._command_yaw_deg(-0.6596), 1))


def test_the_person_story_joins_across_the_tr_to_anon_rung(fixture_store):
    """TASK 111. The payoff of the `was_key` this task added.

    The person page's story is "the room-model rows that name this key", and it
    joins on `key` OR `was_key`. Before the edge was recorded, a person's `tr:`
    episode was invisible from their `anon:` page: 86 episodes on gx10-1, none
    of them joined. With `person.key_migrated` on the ledger and in the story's
    event list, the row that says where the key came from is reachable from the
    key it became -- which is the whole point of writing it down.
    """
    fixture_store.append("ledger", {"source": "perception", "json": {
        "event": "person.key_migrated", "at": _iso(_at(100.0)),
        "key": f"anon:{PID}", "pid": PID, "was_key": "tr:41",
    }}, writer="perception.room")
    story = pv.person(fixture_store, f"anon:{PID}", now=_at(600.0))["events"]
    edges = [r for r in story if r.get("event") == "person.key_migrated"]
    assert len(edges) == 1, [r.get("event") for r in story]
    assert edges[0]["was_key"] == "tr:41"
    # and it is reachable from the OLD key too, which is what an audit of a
    # `tr:` episode actually starts from
    from_old = pv.person(fixture_store, "tr:41", now=_at(600.0))["events"]
    assert any(r.get("event") == "person.key_migrated" for r in from_old)


def test_the_person_page_serves_the_compensated_angle(fixture_store):
    """TASK 113 B.2. The person page reads the four off the person ROW, as the
    object page reads them off an object row. `yaw_frame` defaults to the
    CAMERA and never to nothing: a missing frame is not a body frame."""
    fixture_store.set("entities", ANON_KEY, {
        "kind": "person", "label": "Ryan", "face_person_id": PID,
        "yaw": -0.3493, "frame": "head_camera", "last_seen": _iso(_at(600.0)),
        "confidence": 1.0, "source": "head",
        "body_yaw_deg": 22.0, "yaw_frame": "body",
        "head_yaw_deg": 2.0, "pose_age_s": 0.06,
    }, writer="perception.room")
    body = pv.person(fixture_store, ANON_KEY, now=_at(600.0))
    assert body["yaw_frame"] == "body"
    assert body["body_yaw_deg"] == pytest.approx(22.0)
    assert body["head_yaw_deg"] == pytest.approx(2.0)
    assert body["pose_age_s"] == pytest.approx(0.06)


def test_a_person_with_no_pose_answers_the_camera_frame(fixture_store):
    """The common case, and the default that matters: a row with none of the
    four reads `head_camera`, not null."""
    body = pv.person(fixture_store, ID_KEY, now=_at(600.0))
    assert body["yaw_frame"] == "head_camera"
    assert body["body_yaw_deg"] is None


def _minted_row(at, **over):
    body = {"event": "person.minted", "at": at, "key": ANON_KEY, "pid": PID,
            "best_cos": 0.31, "best_pid": "def456", "best_was_live": True,
            "live_pids": 1, "reason": "theta", "theta": 0.48,
            "status": "identifying", "motion_validated": False}
    body.update(over)
    return {"source": "perception", "json": body}


def test_the_person_page_says_why_this_pid_exists(fixture_store):
    """TASK 113 C.2. The one question a reader of a stranger's page has, and
    the answer is the number that before B.0.2 existed nowhere at all."""
    fixture_store.append("ledger", _minted_row(_iso(_at(100.0))),
                         writer="perception.room")
    body = pv.person(fixture_store, ANON_KEY, now=_at(600.0))
    m = body["minted"]
    assert m is not None
    assert m["best_cos"] == pytest.approx(0.31)
    assert m["theta"] == pytest.approx(0.48)
    assert m["best_pid"] == "def456" and m["best_was_live"] is True
    assert m["live_pids"] == 1 and isinstance(m["live_pids"], int)
    assert m["reason"] == "theta"
    assert m["status"] == "identifying" and m["motion_validated"] is False
    assert m["age_s"] == pytest.approx(500.0, abs=1.0)


def test_the_newest_mint_row_is_the_one_that_explains_the_pid(fixture_store):
    """A pid is minted once, but a re-mint after a drift writes another row
    under the same pid; the newest is the one that explains what is on screen."""
    fixture_store.append("ledger", _minted_row(_iso(_at(100.0)), best_cos=0.10),
                         writer="perception.room")
    fixture_store.append("ledger", _minted_row(_iso(_at(400.0)), best_cos=0.44),
                         writer="perception.room")
    m = pv.person(fixture_store, ANON_KEY, now=_at(600.0))["minted"]
    assert m["best_cos"] == pytest.approx(0.44)


def test_a_pid_minted_before_the_instrument_says_so(fixture_store):
    """No row is not a mint that scored nothing. The page says the instrument
    landed later, which is the honest answer and not a blank."""
    body = pv.person(fixture_store, ANON_KEY, now=_at(600.0))
    assert body["minted"] is None
    assert any("person.minted" in str(m) for m in body["missing"]), body["missing"]


def test_the_mint_row_is_not_folded_into_the_story(fixture_store):
    """`person.minted` is an instrument, not a room event: it is out of
    `ROOM_EVENT_TYPES` and out of the story, which is about presence."""
    fixture_store.append("ledger", _minted_row(_iso(_at(100.0))),
                         writer="perception.room")
    body = pv.person(fixture_store, ANON_KEY, now=_at(600.0))
    assert all(r.get("event") != "person.minted" for r in body["events"])


# -------------------------------------------- task 114 Part D: the radar's fields


def _radar_store(store: Store, *, pose_age_s: float | None) -> float:
    """A room whose two sources DISAGREE, which is where a reader that picks
    per field and one that picks per source give different answers.

    The pose row is written by its writer, `BodyTelemetry.pose`. The roster has
    no writer small enough to call from here, so it is seeded by hand as
    `fixture_store` seeds it -- every key spelled through `row_keys`, the
    constants the reader itself imports.
    """
    from brain.body.telemetry import BodyTelemetry
    from brain.row_keys import (
        ROOM_OBJECTS,
        ROOM_ROSTER,
        ROOM_STATE_KEY,
        ROSTER_HEAD_YAW_DEG,
        ROSTER_POSE_AGE_S,
        ROSTER_YAW_DEG,
        ROSTER_YAW_FRAME,
    )

    now = time.time()
    if pose_age_s is not None:
        BodyTelemetry(store, clock=lambda: now - pose_age_s).pose(
            {"yaw_deg": 20.0, "pitch_deg": -5.0, "moving": False})
    live = {"key": "anon:aa11", "pid": "aa11", "in_view": True,
            ROSTER_YAW_DEG: 12.5, ROSTER_YAW_FRAME: "body",
            ROSTER_HEAD_YAW_DEG: 20.0, ROSTER_POSE_AGE_S: 0.1}
    obj = {"key": "obj:mug:1", "label": "mug", "confidence": 0.9, "bearing_rad": 0.1,
           ROSTER_YAW_DEG: 14.27, ROSTER_YAW_FRAME: "body",
           ROSTER_HEAD_YAW_DEG: 20.0, ROSTER_POSE_AGE_S: 0.2}
    store.set("state", ROOM_STATE_KEY, {"json": {
        "ts": _stamp(), "n_present": 1, ROOM_ROSTER: [live], ROOM_OBJECTS: [obj]}},
        writer="test")
    # The person's row recorded ANOTHER reading in ANOTHER frame, earlier.
    store.set("entities", "anon:aa11", {"kind": "person", "label": None, "yaw": 0.3,
              "body_yaw_deg": -40.0, "yaw_frame": "head_camera", "head_yaw_deg": 5.0,
              "pose_age_s": 9.0}, writer="test")
    # A remembered object off the roster: only its row can answer.
    store.set("entities", "obj:desk:2", {"kind": "object", "label": "desk", "yaw": -0.5,
              "body_yaw_deg": 61.0, "yaw_frame": "body", "head_yaw_deg": 32.4,
              "pose_age_s": 0.4}, writer="test")
    # And one with no body-frame reading at all.
    store.set("entities", "obj:lamp:3", {"kind": "object", "label": "lamp", "yaw": 0.2},
              writer="test")
    return now


def test_the_radar_reads_each_bearing_whole_from_one_source(store: Store) -> None:
    now = _radar_store(store, pose_age_s=1.0)
    body = pv.room(store, now=now)
    person = next(p for p in body["people"] if p["key"] == "anon:aa11")
    # The live tick answers, and ALL FOUR come from it: the row's -40 in the
    # camera frame must not be paired with the tick's frame, nor the reverse.
    assert (person["body_yaw_deg"], person["yaw_frame"], person["head_yaw_deg"],
            person["pose_age_s"]) == (12.5, "body", 20.0, 0.1)
    objects = {o["key"]: o for o in body["objects"]}
    assert objects["obj:mug:1"]["body_yaw_deg"] == 14.27, "the admitted object's tick"
    desk = objects["obj:desk:2"]
    assert (desk["body_yaw_deg"], desk["yaw_frame"], desk["head_yaw_deg"],
            desk["pose_age_s"]) == (61.0, "body", 32.4, 0.4), "off the roster: its row"
    lamp = objects["obj:lamp:3"]
    assert lamp["body_yaw_deg"] is None and lamp["yaw_frame"] == "head_camera", \
        "no body-frame reading is a camera-frame one, never a body frame by default"
    assert lamp["head_yaw_deg"] is None and lamp["pose_age_s"] is None


def test_the_radar_cone_comes_from_a_fresh_pose_by_the_brains_clock(store: Store) -> None:
    now = _radar_store(store, pose_age_s=1.0)
    head = pv.room(store, now=now)["head"]
    assert head["yaw_deg"] == 20.0 and head["pitch_deg"] == -5.0 and head["moving"] is False
    assert head["age_s"] == pytest.approx(1.0, abs=0.01)
    assert head["hfov_deg"] == 98.0 and head["absent"] is None


def test_a_stale_or_missing_pose_draws_no_cone_and_says_why(tmp_path: Path) -> None:
    with Store.open(tmp_path / "stale.db") as stale:
        stale.day_boundary(writer="test", session_id="reachy")
        now = _radar_store(stale, pose_age_s=30.0)
        head = pv.room(stale, now=now)["head"]
        assert head["yaw_deg"] == 20.0, "the reading is served; the cone is refused"
        assert "30 s old" in head["absent"]
    with Store.open(tmp_path / "none.db") as none:
        none.day_boundary(writer="test", session_id="reachy")
        now = _radar_store(none, pose_age_s=None)
        body = pv.room(none, now=now)
        assert body["head"]["yaw_deg"] is None and "no row" in body["head"]["absent"]
        assert "state.body_pose" not in body["missing"], \
            "a pose the body never sent is not a read that failed"

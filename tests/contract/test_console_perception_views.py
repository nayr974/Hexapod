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
import time
from pathlib import Path

import pytest
from brain.console import perception_views as pv
from brain.console.api import FRAME_BOUND_FALLBACK, FRAME_MAX_BYTES, jpeg_size
from brain.store import Store

# The fixture chain (`store`, `seeded`, `hub`, `app`, `client`, `systemctl`)
# comes from `conftest.py`, which re-exports `test_console_api.py`'s.
from .test_console_api import auth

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
                         "/api/perception/gallery", "/api/perception/faces.json")

#: Task 32's enrolment, as it really is on gx10-1: the LABEL is on the
#: `anon:<pid>` row, because that is the row that owns the prototypes
#: (`brain/tools/enrolment.py`: "a label written anywhere else is a named
#: person with an empty bank"), and the rekeyed `id:<name>` row exists beside
#: it with no pid and no bank. Both are seeded, because a fixture with only one
#: of them would not exercise `also_keyed` -- which is the join that makes the
#: two rows one person on the page.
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
    now = "2026-09-12T21:22:48.784Z"
    store.set("entities", ANON_KEY, {
        "kind": "person", "label": "Ryan", "enrolled_by": "conversation",
        "face_person_id": PID, "yaw": -0.3493, "frame": "head_camera",
        "last_seen": now, "confidence": 1.0, "source": "head",
    }, writer="perception.persons")
    store.set("entities", ID_KEY, {
        "kind": "person", "label": "Ryan", "yaw": -0.0447, "frame": "head_camera",
        "last_seen": "2026-09-12T21:22:56.294Z", "confidence": 1.0, "source": "head",
    }, writer="perception.room")
    store.set("entities", "anon:b8d2a2", {
        "kind": "person", "yaw": -0.8443, "frame": "head_camera",
        "last_seen": "2026-09-12T21:25:11.796Z", "confidence": 0.0, "source": "head",
    }, writer="perception.persons")

    # The bank: twelve filled slots, one per (brightness, yaw, roll) bucket.
    for i in range(pv.BANK_SLOTS):
        store.set("face_prototypes", f"{ANON_KEY}#{i}", {
            "person_key": ANON_KEY, "prototype_index": i,
            "embedding": b"\x00" * 2048,
            "bucket": f"{i % 3},{i % 3},{i % 3}", "quality": 100.0 + i,
            "first_seen": "2026-09-12T08:49:19.333Z", "last_seen": now,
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
            "since": "2026-09-12T18:29:47.822Z", "seconds": 15.0 + i * 10,
            "camera_url": "http://192.168.88.2:8765/camera/latest.jpg",
            "pull_hz": 8.0, "dark_s": 15.0 + i * 10, "frozen_s": 0.0,
            "consecutive": 122 + i, "http_status": 503, "error": None, "at": at,
        }}, writer="perception.tick")
    store.append("ledger", {"source": "perception", "json": {
        "event": "camera_fault", "state": "error",
        "since": "2026-09-12T18:33:26.444Z", "seconds": 45.273,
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
        "since": "2026-09-12T18:29:47.822Z", "at": at, "etag": '"6aa59b27-j171"',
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
    assert r.status_code == 200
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


def test_the_gallery_and_enroll_stubs_say_why_they_are_still_stubs(client) -> None:
    """Task 33 Part C left both, and the refusal names the working path.

    A 503 that says only "not available" sends a reader to the wrong end. The
    gallery's says no face crop is stored anywhere; enrol's says the read-only
    slice and the conversation path that does work.
    """
    gallery = client.get("/api/perception/gallery", headers=auth())
    assert gallery.status_code == 503
    detail = gallery.json()["error"]["detail"]
    assert detail["available"] is False
    assert "vector" in detail["why"]
    assert detail["instead"].startswith("GET /api/perception/person")

    enroll = client.post("/api/perception/enroll", headers=auth(), json={})
    assert enroll.status_code == 503
    assert "read-only" in enroll.json()["error"]["detail"]["why"]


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

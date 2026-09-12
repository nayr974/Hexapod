"""Task 31 Part B.5: the faces feed, against `docs/rules/perception.md`
section 12 and caveats 8, 11, 12 and 15.

OFFLINE AND MODEL-FREE, like B.1's, B.2's and B.3's: no ONNX, no GPU, no
camera, and nothing here contacts the robot. The one thing these tests DO run
is the brain's own console router, over a `tmp_path` store, because "served
from the console API under the token rule" is a claim about that router and
not about a helper function.

THE FIVE THINGS THEY EXIST TO PIN:

  1. **The document is the same document.** Four keys, seven per face, and a
     numeric `ts` -- the deployed client does `float(payload["ts"])` inside the
     parse, so an ISO string there does not degrade the feed, it kills it.
     `_deployed_parse` below is that client's parser, transcribed from the file
     on the robot, and every compatibility claim is asserted through it.
  2. **Nothing the gaze proposal adds is added here.** `frame_ts` and the
     normalised `image` belong to the pushed frame (`gaze-frame-v2.md`);
     mixing them in would make "a URL change and nothing else" untestable.
  3. **`misses == 0`** is the source (rules 12, "Feed"), and a stale tick
     neither rebuilds the list nor advances `ts` -- caveat 8 in the gaze path,
     where its consequence is the robot's head held on a face that has left.
  4. **Caveat 12 is closed.** The route requires the console token. Nothing
     answers without it.
  5. **A stale document is refused, not served.** The Pi's client advances its
     `received_at` only on a successful poll, so a 503 lets its snapshot age
     and its callers fall back to on-robot detection; a stale 200 would not.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from perception.align import Pose
from perception.detect_faces import Detection
from perception.faces_feed import (
    BODY_POLL_HZ,
    CAMERA_FEED_ERROR,
    CAMERA_NEW,
    CAMERA_UNCHANGED,
    DOCUMENT_FIELDS,
    FACE_FIELDS,
    PATH_ENV,
    STALE_S,
    FacesFeed,
    camera_word,
    default_faces_path,
    face_row,
    faces_document,
    faces_path_from_env,
)
from perception.faces_stage import Face, FrameFaces
from perception.ingest_head import FrameSlot
from perception.people import PersonsStage
from perception.track import TRACK_TTL_S

TICK = 0.125  # 8 Hz, Part A's pull rate
W, H = 1920, 1080


# ------------------------------------------------------------------ helpers


def unit(*values: float) -> np.ndarray:
    v = np.asarray(values, dtype=np.float32)
    return v / float(np.linalg.norm(v))


A = unit(1, 0, 0, 0, 0, 0, 0, 0)
B = unit(0, 1, 0, 0, 0, 0, 0, 0)


def face(x: float = 860.0, y: float = 440.0, s: float = 200.0, *,
         emb=None, yaw: float = 0.1) -> Face:
    lms = np.asarray([[x + 60, y + 70], [x + 140, y + 70], [x + 100, y + 110],
                      [x + 70, y + 150], [x + 130, y + 150]], dtype=np.float32)
    det = Detection(bbox=(x, y, x + s, y + s), score=0.9, landmarks=lms,
                    pose=Pose(yaw_ratio=yaw, eye_roll_deg=0.0),
                    admitted=True, identifiable=True)
    return Face(detection=det, embedding=emb)


class _StubFaces:
    def __init__(self) -> None:
        self.last = FrameFaces(fresh=False, camera="ok", age_s=float("inf"))
        self.frame = None

    def see(self, faces) -> None:
        self.last = FrameFaces(fresh=True, camera="ok", age_s=0.0,
                               faces=list(faces), frame_wh=(W, H))

    def blind(self, camera: str, age: float) -> None:
        self.last = FrameFaces(fresh=False, camera=camera, age_s=age)
        self.frame = None


def slot(camera: str = "ok", *, age: float = 0.0) -> FrameSlot:
    return FrameSlot(frame=None, fresh=(camera == "ok"), age_s=age, camera=camera,
                     camera_ok=(camera == "ok"), dark_s=0.0, frozen_s=0.0)


class Rig:
    """B.2's stages plus the feed, with both clocks under the test's hand."""

    def __init__(self, path: Path | None = None, *, write: bool | None = None) -> None:
        self.mono = [1000.0]
        self.wall = [1_800_000_000.0]
        self.faces = _StubFaces()
        self.persons = PersonsStage(self.faces, clock=lambda: self.mono[0])
        self.feed = FacesFeed(self.persons, self.faces,
                              path=path or "/dev/null/never",
                              wall=lambda: self.wall[0],
                              write=(path is not None) if write is None else write)

    def tick(self, faces=(), *, camera: str = "ok", dt: float = TICK,
             age: float = 0.0) -> None:
        if camera == "ok":
            self.faces.see(faces)
        else:
            self.faces.blind(camera, age)
        self.persons.assign_stage(None)
        self.persons.update_stage(None)
        self.feed(slot(camera, age=age))
        self.mono[0] += dt
        self.wall[0] += dt

    def run(self, seconds: float, faces=(), **kw) -> None:
        end = self.mono[0] + seconds
        while self.mono[0] < end:
            self.tick(faces, **kw)

    @property
    def document(self) -> dict[str, Any]:
        return self.feed.document


# ---------------------------------------------------------------------------
# THE DEPLOYED PARSER, transcribed.
#
# `/venvs/apps_venv/lib/python3.12/site-packages/rrrobot/wide_face_client.py`
# on the robot (`pollen@10.0.0.43`), read read-only 2026-09-12. This is
# `parse_faces_json` with its control flow intact and its dataclass replaced by
# a tuple; it is here rather than imported because the robot's source is not in
# this repository and copying a whole module into `bench/` to import it would
# make the test depend on a file nobody reviews. The live run in
# `bench/31/gx10-1/faces_feed_probe.py --client <path>` imports the REAL file
# off a copy of the robot's, which is the other half of this proof.
# ---------------------------------------------------------------------------


def _deployed_parse(payload: dict) -> tuple[tuple, float]:
    frame = payload.get("frame") or {}
    fw = float(frame.get("w") or 0.0)
    fh = float(frame.get("h") or 0.0)
    if fw <= 0.0 or fh <= 0.0:
        return (), float(payload.get("ts") or 0.0)
    service_ts = float(payload.get("ts") or 0.0)
    faces: list[tuple] = []
    for entry in payload.get("faces") or []:
        if not isinstance(entry, dict):
            continue
        bbox = entry.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        try:
            x, y, w, h = (float(v) for v in bbox)
        except (TypeError, ValueError):
            continue
        bbox_norm = (x / fw, y / fh, w / fw, h / fh)
        landmarks_norm = None
        raw_lms = entry.get("landmarks")
        if raw_lms:
            try:
                landmarks_norm = tuple(
                    (float(px) / fw, float(py) / fh) for px, py in raw_lms)
            except (TypeError, ValueError):
                landmarks_norm = None
        raw_pid = entry.get("pid")
        pid = str(raw_pid) if raw_pid not in (None, "") else None
        faces.append((str(entry.get("track_id") or ""), entry.get("label"),
                      str(entry.get("status") or "unknown"), bbox_norm,
                      landmarks_norm, pid))
    return tuple(faces), service_ts


# =====================================================================
# 1. THE SAME DOCUMENT, THE SAME FIELDS
# =====================================================================


def test_the_document_is_exactly_the_four_keys_and_each_face_exactly_seven():
    """rules 12, "Fields". The compatibility claim is "the same fields", and a
    claim nothing checks is a hope."""
    rig = Rig()
    rig.tick([face(emb=A)])
    doc = rig.document
    assert tuple(doc) == DOCUMENT_FIELDS
    assert set(doc["frame"]) == {"w", "h"} and (doc["frame"]["w"], doc["frame"]["h"]) == (W, H)
    assert len(doc["faces"]) == 1
    assert tuple(doc["faces"][0]) == FACE_FIELDS


def test_the_ts_is_a_number_because_the_deployed_client_calls_float_on_it():
    """The single most load-bearing type in this slice.

    `parse_faces_json`'s first statement on the happy path is
    `service_ts = float(payload.get("ts") or 0.0)`, and `_poll_once` wraps the
    parse in `except Exception -> ok=False`. An ISO `ts` therefore does not
    make the feed *worse*, it makes every poll fail forever while the HTTP
    request keeps succeeding -- the quietest failure available. `room_now.ts`
    is ISO because `store.md` says so; this is a different document.
    """
    rig = Rig()
    rig.tick([face(emb=A)])
    ts = rig.document["ts"]
    assert isinstance(ts, (int, float)) and not isinstance(ts, bool)
    assert float(ts) == pytest.approx(rig.wall[0] - TICK, abs=1e-3)

    _faces, parsed = _deployed_parse(rig.document)
    assert parsed == pytest.approx(float(ts))
    with pytest.raises(ValueError):  # what an ISO ts would have done, on purpose
        _deployed_parse({**rig.document, "ts": "2026-09-12T01:37:00.639Z"})


def test_the_deployed_parser_reads_our_document_and_gets_the_face_back():
    """Every field the robot actually consumes, through the robot's own parse.

    The bbox arrives as `[x, y, w, h]` in decoded-frame pixels and comes back
    normalised; the landmarks likewise; `track_id`, `status` and `pid` survive
    as strings. `Track.bbox` is `(x1, y1, x2, y2)` and the conversion lives in
    `faces_feed.face_row` -- if it ever drifts, the normalised width here is
    the number that goes wrong.
    """
    rig = Rig()
    rig.run(1.0, [face(x=860.0, y=440.0, s=200.0, emb=A)])
    faces, _ts = _deployed_parse(rig.document)
    assert len(faces) == 1
    track_id, label, status, bbox_norm, lms_norm, pid = faces[0]
    assert track_id and len(track_id) == 6          # the tracker's 6-hex id
    assert label is None                            # no gallery on this slice
    assert status in ("identifying", "unknown_stable", "known")
    assert bbox_norm == pytest.approx((860 / W, 440 / H, 200 / W, 200 / H), abs=1e-6)
    assert lms_norm is not None and len(lms_norm) == 5
    assert all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in lms_norm)
    assert pid is None or isinstance(pid, str)


def test_the_gaze_proposals_two_fields_are_not_in_this_document():
    """`docs/contracts/proposals/gaze-frame-v2.md` adds `frame_ts` and a
    normalised `image` to the **pushed** frame. Putting them here would make
    "pointing the deployed Pi at us is a URL change and nothing else"
    untestable, because the document would no longer be the one the deployed
    parser was written against."""
    rig = Rig()
    rig.tick([face(emb=A)])
    doc = rig.document
    assert "frame_ts" not in doc and "image" not in doc
    assert "image" not in doc["faces"][0] and "frame_ts" not in doc["faces"][0]
    assert "ttl_ms" not in doc and "target" not in doc


def test_faces_document_is_pure():
    """No clock, no tracker, no disk: the same arguments give the same bytes,
    which is what lets a replay render a document a live tick would have."""
    rows = [face_row(_t) for _t in ()]
    first = faces_document(rows, frame_wh=(W, H), camera=CAMERA_NEW, ts=17.5)
    assert first == faces_document(rows, frame_wh=(W, H), camera=CAMERA_NEW, ts=17.5)
    assert first["frame"] == {"w": W, "h": H} and first["ts"] == 17.5


# =====================================================================
# 2. `misses == 0`, AND CAVEAT 8 IN THE GAZE PATH
# =====================================================================


def test_the_feed_is_built_from_live_tracks_only():
    """rules 12, "Feed": "rebuilt per tick from live tracks (`misses == 0`)".

    Two people, then one of them leaves the frame. The one still detected is in
    the document from the tick it goes missing; the other is gone at once, and
    stays gone while its track is still alive in the tracker (it lives for
    `TRACK_TTL_S`). A feed built from `tracker.live()` would point the robot's
    head at an empty chair for four seconds.
    """
    rig = Rig()
    left, right = face(x=300.0, emb=A), face(x=1300.0, emb=B)
    rig.run(2.0, [left, right])
    assert len(rig.document["faces"]) == 2

    rig.tick([left])
    assert len(rig.document["faces"]) == 1
    assert len(rig.persons.tracker.live()) == 2, "the other track is alive, just not detected"

    rig.run(TRACK_TTL_S - 1.0, [left])
    assert len(rig.document["faces"]) == 1


def test_a_stale_tick_holds_the_faces_and_never_advances_the_timestamp():
    """Caveat 8, in the path that moves the robot's head.

    Two separate rules, and each fails differently if broken:

      * **hold the list.** A stale tick runs `assign([])`, so `detected()` is
        empty on the FIRST 304 -- and at 8 Hz against a 5.5 Hz fresh rate that
        is a third of ticks. Rebuilding every tick would flap the document
        between one face and an empty room at about 3 Hz and the Pi's selector
        would drop its lock over and over.
      * **freeze `ts`.** Advancing it on a stale tick is the fourteen-hour
        fault transplanted into the gaze path: a camera frozen on one frame
        would serve a fresh-looking face forever. Frozen `ts` is what lets the
        serving route refuse the document, with no change on the robot.
    """
    rig = Rig()
    rig.run(1.0, [face(emb=A)])
    fresh_ts = rig.document["ts"]
    assert rig.document["camera"] == CAMERA_NEW

    for _ in range(24):  # 3 s of 304s on a healthy socket
        rig.tick(camera="frozen", age=3.0)
    doc = rig.document
    assert doc["camera"] == CAMERA_UNCHANGED
    assert doc["ts"] == fresh_ts, "a frozen camera must not look fresh"
    assert len(doc["faces"]) == 1, "the document describes the last frame looked at"
    assert rig.feed.age_s() >= 3.0 - TICK


def test_a_dark_or_errored_camera_empties_the_faces_and_still_does_not_advance_ts():
    """The old service's error branch aged the tracks and published. There is
    nothing to point a head at, and `ts` stays put so the document ages out
    rather than asserting an empty room as a fresh fact."""
    rig = Rig()
    rig.run(1.0, [face(emb=A)])
    fresh_ts = rig.document["ts"]
    for _ in range(8):
        rig.tick(camera="dark", age=5.0)
    doc = rig.document
    assert doc["camera"] == CAMERA_FEED_ERROR
    assert doc["faces"] == []
    assert doc["ts"] == fresh_ts


@pytest.mark.parametrize(("camera", "fresh", "word"), [
    ("ok", True, CAMERA_NEW),
    ("ok", False, CAMERA_UNCHANGED),
    ("frozen", False, CAMERA_UNCHANGED),
    ("dark", False, CAMERA_FEED_ERROR),
    ("error", False, CAMERA_FEED_ERROR),
])
def test_the_four_camera_states_map_onto_the_three_words(camera, fresh, word):
    """`ingest_head`'s vocabulary is `ok | frozen | dark | error`; this
    document's has always been `new | unchanged | error`. A frozen camera reads
    as `unchanged`, which is exactly what it looks like on the wire -- what
    makes it detectable is `ts` standing still, not a fourth word the deployed
    client has never seen."""
    s = FrameSlot(frame=None, fresh=fresh, age_s=0.0, camera=camera,
                  camera_ok=(camera == "ok"), dark_s=0.0, frozen_s=0.0)
    assert camera_word(s) == word


# =====================================================================
# 3. THE FILE
# =====================================================================


def test_the_document_is_written_atomically_and_reads_back_identical(tmp_path):
    path = tmp_path / "sub" / "faces.json"
    rig = Rig(path)
    rig.run(1.0, [face(emb=A)])
    assert json.loads(path.read_bytes()) == rig.document
    assert rig.feed.counters.writes == rig.feed.counters.ticks
    # tmp-then-rename: no temp file survives a completed write.
    assert [p.name for p in path.parent.iterdir()] == ["faces.json"]


def test_a_write_failure_costs_a_frame_and_never_the_tick(tmp_path):
    """Part A's rule at this stage: "a broken stage costs its own stage and not
    the loop". Here it is one level finer -- the stage itself must not raise."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    rig = Rig(blocker / "faces.json")
    rig.tick([face(emb=A)])
    assert rig.feed.counters.write_failures == 1
    assert rig.document["faces"], "the document is still built"


def test_the_path_default_is_the_runtime_directory_both_sides_agree_on(monkeypatch):
    """One env name, read by perception and by the brain, and the same default
    under it. `brain.console.api.default_faces_path` duplicates the six lines
    rather than importing `perception` -- the brain's venv must never grow a
    perception dependency (CLAUDE.md) -- so the two are asserted equal here."""
    from brain.console.api import default_faces_path as brain_default

    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/4242")
    assert default_faces_path() == "/run/user/4242/hexapod/faces.json"
    assert str(brain_default()) == default_faces_path()

    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    assert default_faces_path().endswith("/.local/state/hexapod/faces.json")
    assert str(brain_default()) == default_faces_path()

    monkeypatch.setenv(PATH_ENV, "/tmp/elsewhere/faces.json")
    assert faces_path_from_env() == "/tmp/elsewhere/faces.json"


# =====================================================================
# 4. THE ROUTE: THE TOKEN RULE, AND CAVEAT 12 CLOSED
# =====================================================================


TOKEN = "console-token-for-tests"


@pytest.fixture
def served(tmp_path):
    """The brain's own console router over a `tmp_path` store, with the faces
    path pointed at a file this test writes. Not a helper function: "served
    from the console API under the token rule" is a claim about the router."""
    from brain.console import mount_console
    from brain.store.store import Store
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    path = tmp_path / "faces.json"
    with Store.open(tmp_path / "hexapod.db") as store:
        store.day_boundary(writer="test", session_id="reachy")
        app = FastAPI()
        mount_console(app, store=store, token=TOKEN, serve_static=False,
                      faces_path=path)
        with TestClient(app) as client:
            yield client, path


def _publish(path: Path, *, ts: float | None = None, faces: int = 1) -> dict:
    """Run a second of ticks into `path`, then stamp `ts` if the test named one.

    The stamp is applied after the run rather than by winding the rig's clock
    back, because the run advances that clock and an "old" document would come
    out only 1.125 s old -- inside the window the test means to be outside.
    """
    rig = Rig(path)
    rig.wall[0] = time.time()
    rig.run(1.0, [face(emb=A)] if faces else [])
    document = rig.document
    if ts is not None:
        document = {**document, "ts": round(float(ts), 3)}
        path.write_text(json.dumps(document, separators=(",", ":")))
    return document


def test_the_faces_route_requires_the_token(served):
    """Caveat 12, decided and implemented: `wide-face-integration.md:33` said
    unauthenticated, `debug_http.py:3-8` said bearer-gated with `faces.json` on
    a grace list "until its next deploy". **This is the next deploy**, and the
    deployed client already carries `FACE_WIDE_SERVICE_TOKEN` whose own comment
    says the service closes the grace path once it ships. Closed."""
    client, path = served
    _publish(path)
    assert client.get("/api/perception/faces.json").status_code == 401
    assert client.get("/api/perception/faces.json",
                      headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get(f"/api/perception/faces.json?token={TOKEN}").status_code == 200
    ok = client.get("/api/perception/faces.json",
                    headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok.status_code == 200 and TOKEN not in ok.text


def test_the_route_serves_the_document_verbatim(served):
    """Verbatim: no envelope, no added keys, no renames. What the file holds is
    what the robot's `resp.json()` gets, and the deployed parser reads it."""
    client, path = served
    written = _publish(path)
    response = client.get("/api/perception/faces.json",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.json() == written
    assert response.headers["cache-control"] == "no-store"
    faces, ts = _deployed_parse(response.json())
    assert len(faces) == 1 and ts == written["ts"]
    assert float(response.headers["x-faces-age-s"]) < STALE_S


def test_a_stale_document_is_refused_rather_than_served(served):
    """The last place caveat 8 could have come back.

    `WideFaceClient` advances `received_at` only on a **successful** poll, so a
    503 lets its snapshot age past its own 1.5 s window and its callers fall
    back to on-robot detection -- a broken wide-face service behaving as one.
    A 200 carrying a stale face list would instead hold the robot's head on
    somebody who left, and would keep doing it at 4 Hz forever.
    """
    client, path = served
    _publish(path, ts=time.time() - (STALE_S + 0.5))
    response = client.get("/api/perception/faces.json",
                          headers={"Authorization": f"Bearer {TOKEN}"})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["message"] == "the faces feed is stale"
    assert error["detail"]["age_s"] > STALE_S
    assert error["detail"]["stale_s"] == STALE_S == 1.5   # the Pi's own window, rules 12


def test_no_feed_at_all_is_a_503_and_not_an_empty_room(served):
    """"perception is not running" and "the room is empty" are two facts. An
    empty `faces` list with a fresh `ts` is the second; a missing file is the
    first, and answering it with the second would stop the robot ever falling
    back to its own detector."""
    client, path = served
    missing = client.get("/api/perception/faces.json",
                         headers={"Authorization": f"Bearer {TOKEN}"})
    assert missing.status_code == 503
    assert missing.json()["error"]["message"] == "the faces feed has not been written"

    path.write_bytes(b"{not json")
    bad = client.get("/api/perception/faces.json", headers={"Authorization": f"Bearer {TOKEN}"})
    assert bad.status_code == 503 and "not JSON" in bad.json()["error"]["message"]

    path.write_text(json.dumps({"ts": "2026-09-12T01:37:00.639Z", "faces": []}))
    iso = client.get("/api/perception/faces.json", headers={"Authorization": f"Bearer {TOKEN}"})
    assert iso.status_code == 503 and "numeric ts" in iso.json()["error"]["message"]

    # ... and a genuinely empty room, freshly observed, is a 200.
    _publish(path, faces=0)
    empty = client.get("/api/perception/faces.json", headers={"Authorization": f"Bearer {TOKEN}"})
    assert empty.status_code == 200 and empty.json()["faces"] == []


def test_the_body_poll_rate_and_stale_window_are_the_robots_own_numbers():
    """Both read off the deployed robot on 2026-09-12, not chosen here:
    `FACE_WIDE_POLL_HZ = 4.0` (`rrrobot/config.py:188`) and the 1.5 s snapshot
    window (rules 12, "Body poll"). Serving something the Pi would itself have
    thrown away is the only way this feed could mislead it."""
    assert BODY_POLL_HZ == 4.0
    assert STALE_S == 1.5

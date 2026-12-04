"""BRIEF 780 (revised on 781): the vision yardstick, frozen once and labelled.

The material is 781's scene items (a scene event's frames, or one gist frame,
with the reading returned on its sidecar line). Before his button the page is
told what is held; the button freezes once (set_if, never rebuilt) and
HARD-LINKS the sample's files into the yardstick's own tree, which the frames
are served from. A label is one `yardstick.label` row; every bad field is a 400
naming it; "the description" is asked of a scene-event item only. The page's
Home link and census are held in `test_console_spa.py` (WALL, VIEW_IDS).

Every time is derived from the clock the store stamps in (no date literal).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import stat
import time
from typing import Any

import pytest
from brain.console import mount_console
from brain.console import yardstick as ys
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-tests"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
#: A JPEG's SOI, one baseline SOF (16 x 16, three components) and EOI: what
#: `api.jpeg_size` reads; no decoder is involved.
JPEG = (b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x10\x00\x10\x03"
        b"\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9")


def _iso(at: float) -> str:
    return dt.datetime.fromtimestamp(at, dt.UTC).isoformat(
        timespec="milliseconds").replace("+00:00", "Z")


def _write_item(root: pathlib.Path, at: float, seq: int, kind: str, *, frames: int = 3,
                event_id: str | None = None, trigger: str | None = None,
                reading: dict[str, Any] | None = None, drop_file: bool = False) -> str:
    """One item as 781's `ScenesKept.write` leaves it: its files and one line."""
    stamp = dt.datetime.fromtimestamp(at, dt.UTC)
    day = root / stamp.strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    item_id = f"{kind}-{stamp.strftime('%Y%m%dT%H%M%S')}-{seq}"
    files = ([f"{item_id}-{n:02d}.jpg" for n in range(frames)] if kind == "clip"
             else [f"{item_id}.jpg"])
    for n, name in enumerate(files):
        if not (drop_file and n == len(files) - 1):
            (day / name).write_bytes(JPEG + name.encode())
    meta: dict[str, Any] = {"id": item_id, "kind": kind, "ts": _iso(at), "head": [],
                            "names": ["Ryan"], "frame_ts": [_iso(at)] * len(files),
                            "files": files, "bytes": [len(JPEG)] * len(files),
                            "reading": reading or {}}
    if kind == "clip":
        meta.update({"event_id": event_id, "trigger": trigger})
    with open(day / ys.SIDECAR, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(meta, sort_keys=True) + "\n")
    return item_id


class Room:
    """A store and 781's tree seeded as perception and the collector write them."""

    def __init__(self, tmp: pathlib.Path, *, hours: float) -> None:
        self.store = Store.open(tmp / "brain.db")
        self.root = tmp / "scenes"
        self.linked = tmp / "yardstick"
        self.now = time.time()
        self.start = self.now - hours * 3600.0
        self.store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan"}, writer="test")
        self.store.append("ledger", {"source": "perception", "json": {
            "event": "person.enter", "at": _iso(self.start - 1800.0), "key": "id:Ryan",
            "identity": "Ryan"}}, writer="perception.people")
        self.clips: list[str] = []
        self.gists: list[str] = []
        seq, at = 0, self.start
        while at < self.now - 600.0:
            seq += 1
            self.gists.append(_write_item(self.root, at, seq, "gist", reading={
                "count": seq % 3, "activity": "desk" if seq % 2 else "eating",
                "interruptible": 0.4, "text": "A man at a desk."}))
            seq += 1
            self.clips.append(_write_item(self.root, at + 300.0, seq, "clip",
                                          event_id=f"ev{seq}", trigger="motion",
                                          reading={"description": f"He moves {seq}.",
                                                   "speech_stopped": False}))
            at += 1800.0
        #: one clip whose last frame is not on disk: left out
        self.broken = _write_item(self.root, self.start + 60.0, 999, "clip", event_id="evX",
                                  trigger="motion", drop_file=True)
        #: the first clip's event confirmed; the third's closed by his correction (720)
        self.confirmed_clip, self.corrected_clip = self.clips[0], self.clips[2]
        for clip, confirmed in ((self.confirmed_clip, True), (self.corrected_clip, False)):
            event_id = clip.rsplit("-", 1)[1]
            rid = self.store.append("ledger", {"source": "perception", "json": {
                "event": "sev_event", "id": f"ev{event_id}", "at": _iso(self.now - 7200.0),
                "kind": "event", "text": "x", "confirmed": confirmed}}, writer="perception.sev")
        self.store.append("ledger", {"source": "gateway", "json": {
            "event": "turn_request", "run_id": "r1", "request_index": 1,
            "sightings": {"happening_ids": [rid],
                          "closed": {"ids": [rid], "stems": ["moves"], "by": [1]}}}},
            writer="brain.gateway")


@pytest.fixture
def room(tmp_path: pathlib.Path):
    seeded = Room(tmp_path, hours=6.0)
    yield seeded
    seeded.store.close()


def _client(room: Room) -> TestClient:
    app = FastAPI()
    api = mount_console(app, store=room.store, token=TOKEN, session_id="reachy",
                        serve_static=False, seed_knobs=False)
    api.scenes_dir = room.root
    api.yardstick_dir = room.linked
    return TestClient(app)


def _freeze(client: TestClient) -> dict[str, Any]:
    r = client.post("/api/yardstick/freeze", headers=AUTH, json={})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_activity_list_is_the_gists() -> None:
    from perception import gist

    assert ys.GIST_ACTIVITIES == gist.ACTIVITIES


def test_the_page_is_told_what_is_held_and_nothing_freezes_without_the_button(room: Room) -> None:
    with _client(room) as client:
        body = client.get("/api/yardstick", headers=AUTH).json()
    assert body["frozen"] is False
    assert body["items"] == len(room.clips) + len(room.gists)
    assert body["missing_files"] == 1
    assert 5.0 * 3600 < body["present_s"] < 6.5 * 3600
    #: every value of every stratum is a cell, an empty one at 0
    assert body["strata"]["activity"]["talking"]["held"] == 0
    assert body["strata"]["trigger"]["lowmotion"]["held"] == 0
    assert body["strata"]["kind"]["gist"]["held"] == len(room.gists)
    assert room.store.get("state", ys.SAMPLE_KEY) is None
    assert not room.linked.exists(), "nothing is linked before the button"


def test_the_button_freezes_once_and_hard_links_the_files(room: Room) -> None:
    with _client(room) as client:
        first = _freeze(client)
        assert first["made"] is True
        sample = first["sample"]
        assert sample == room.store.get("state", ys.SAMPLE_KEY)["json"]
        assert room.broken not in sample["clips"]
        assert room.corrected_clip in sample["clip_ids"], "every corrected sighting's item"
        assert sample["clips"][room.corrected_clip]["strata"]["corrected"] == "true"
        assert sample["clips"][room.confirmed_clip]["strata"]["confirmed"] == "true"
        #: the first candidate is the item's own sidecar reading
        gist = next(i for i in sample["clip_ids"] if sample["clips"][i]["kind"] == "gist")
        assert sample["clips"][gist]["candidate"]["activity"] in ("desk", "eating")
        said = sample["clips"][room.corrected_clip]["candidate"]["description"]
        assert said.startswith("He moves")
        #: THE HARD LINK: the yardstick's file is the collector's file
        assert stat.S_IMODE(os.stat(room.linked).st_mode) == 0o700
        for clip in sample["clip_ids"]:
            held = sample["clips"][clip]
            for f in held["files"]:
                src, dst = room.root / held["day"] / f, room.linked / held["day"] / f
                assert os.path.samefile(src, dst)
                assert os.stat(src).st_nlink == 2
        linked_before = sorted(p for p in room.linked.rglob("*.jpg"))
        # The collector moves on; a second press changes nothing.
        _write_item(room.root, room.now - 30.0, 5000, "gist", reading={"count": 1})
        second = _freeze(client)
        assert second["made"] is False and second["sample"] == sample
        assert sorted(p for p in room.linked.rglob("*.jpg")) == linked_before
        assert client.get("/api/yardstick", headers=AUTH).json()["sample"] == sample
    rows = room.store.query("ledger", where={"source": "console", "event": "yardstick.freeze"})
    assert len(rows) == 1, "one freeze, one row"


def test_a_frozen_row_is_the_sample_and_no_other(room: Room) -> None:
    with _client(room) as client:
        sample = _freeze(client)["sample"]
        keep = sample["clip_ids"][0]
        other = {**sample, "clip_ids": [keep], "clips": {keep: sample["clips"][keep]}}
        room.store.set("state", ys.SAMPLE_KEY, {"json": other}, writer="test")
        assert client.get("/api/yardstick", headers=AUTH).json()["sample"] == other
        assert _freeze(client)["sample"] == other
        assert client.post("/api/yardstick/label", headers=AUTH, json={
            "clip": sample["clip_ids"][1], "skip": True}).status_code == 400


def test_the_frames_are_served_from_the_yardstick_links(room: Room) -> None:
    with _client(room) as client:
        sample = _freeze(client)["sample"]
        clip = room.corrected_clip
        held = sample["clips"][clip]
        assert client.get("/api/yardstick/frame", params={"clip": clip, "n": "0"}
                          ).status_code == 401
        ok = client.get("/api/yardstick/frame", params={"clip": clip, "n": "1"}, headers=AUTH)
        assert ok.status_code == 200 and ok.content == JPEG + held["files"][1].encode()
        assert ok.headers["content-type"] == "image/jpeg"
        # The collector's ring removes its own copy; the link still serves.
        (room.root / held["day"] / held["files"][1]).unlink()
        assert client.get("/api/yardstick/frame", params={"clip": clip, "n": "1"},
                          headers=AUTH).status_code == 200
        for params, field in (({"clip": "nope", "n": "0"}, "clip"),
                              ({"clip": clip, "n": "9"}, "n"),
                              ({"clip": clip, "n": "-1"}, "n"),
                              ({"clip": clip, "n": "../x"}, "n"),
                              ({"clip": clip}, "n")):
            bad = client.get("/api/yardstick/frame", params=params, headers=AUTH)
            assert bad.status_code == 400 and bad.json()["error"]["detail"]["field"] == field


GOOD = {"people": "1", "who": ["Ryan"], "doing": "desk", "interruptible": "partly",
        "note": "he was brushing nothing"}


def _ids(client: TestClient) -> tuple[str, str]:
    sample = _freeze(client)["sample"]
    clip = next(i for i in sample["clip_ids"] if sample["clips"][i]["kind"] == "clip")
    gist = next(i for i in sample["clip_ids"] if sample["clips"][i]["kind"] == "gist")
    return clip, gist


def test_a_label_row_has_its_shape_and_a_relabel_is_a_new_row(room: Room) -> None:
    with _client(room) as client:
        clip, gist = _ids(client)
        r = client.post("/api/yardstick/label", headers=AUTH,
                        json={"clip": clip, **GOOD, "description": "wrong"})
        assert r.status_code == 200, r.text
        assert r.json()["progress"]["done"] == 1
        assert client.post("/api/yardstick/label", headers=AUTH, json={
            "clip": clip, **GOOD, "doing": "eating", "description": "right",
            "note": None}).status_code == 200
        assert client.post("/api/yardstick/label", headers=AUTH,
                           json={"clip": gist, **GOOD}).status_code == 200
    rows = room.store.query("ledger", where={"source": "console", "event": ys.LABEL_EVENT},
                            order="id")
    assert len(rows) == 3, "a relabel is a new row; none is deleted"
    assert {r["writer"] for r in rows} == {"brain.console"}
    assert rows[0]["json"] == {"event": ys.LABEL_EVENT, "clip": clip, "skip": False,
                               "people": "1", "who": ["Ryan"], "doing": "desk",
                               "interruptible": "partly", "description": "wrong",
                               "note": "he was brushing nothing"}
    assert rows[2]["json"]["description"] is None, "a gist item is not asked it"
    assert ys.labels(room.store)[clip]["doing"] == "eating", "the newest row is the label"


def test_the_description_is_asked_of_a_scene_event_only(room: Room) -> None:
    with _client(room) as client:
        clip, gist = _ids(client)
        on_gist = client.post("/api/yardstick/label", headers=AUTH,
                              json={"clip": gist, **GOOD, "description": "right"})
        missing = client.post("/api/yardstick/label", headers=AUTH, json={"clip": clip, **GOOD})
    for r in (on_gist, missing):
        assert r.status_code == 400 and r.json()["error"]["detail"]["field"] == "description"


BAD = [
    ({"colour": "red"}, "colour"),
    ({"clip": None}, "clip"),
    ({"clip": "not-a-clip"}, "clip"),
    ({"clip": "x" * 200}, "clip"),
    ({"skip": "yes"}, "skip"),
    ({"people": "3"}, "people"),
    ({"people": 1}, "people"),
    ({"who": "Ryan"}, "who"),
    ({"who": ["Bob"]}, "who"),
    ({"who": ["Ryan", "Ryan"]}, "who"),
    ({"who": [7]}, "who"),
    ({"people": "0", "who": ["Ryan"]}, "who"),
    ({"doing": "dancing"}, "doing"),
    ({"doing": None}, "doing"),
    ({"interruptible": 0.5}, "interruptible"),
    ({"interruptible": "busy"}, "interruptible"),
    ({"description": "maybe"}, "description"),
    ({"note": 12}, "note"),
    ({"note": "x" * 281}, "note"),
    ({"skip": True}, "description"),
]


@pytest.mark.parametrize(("change", "field"), BAD, ids=[f"{f}-{i}" for i, (_, f) in enumerate(BAD)])
def test_every_bad_field_is_a_400_that_names_it(room: Room, change: dict[str, Any],
                                                field: str) -> None:
    with _client(room) as client:
        clip, _ = _ids(client)
        body = {"clip": clip, **GOOD, "description": "right", **change}
        r = client.post("/api/yardstick/label", headers=AUTH, json=body)
    assert r.status_code == 400, (body, r.status_code, r.text)
    assert r.json()["error"]["detail"]["field"] == field
    assert not room.store.query("ledger", where={"source": "console", "event": ys.LABEL_EVENT})


def test_a_body_that_is_not_an_object_and_a_freeze_with_a_field_are_400s(room: Room) -> None:
    with _client(room) as client:
        assert client.post("/api/yardstick/freeze", headers=AUTH,
                           json={"n": 5}).status_code == 400
        assert room.store.get("state", ys.SAMPLE_KEY) is None
        _freeze(client)
        assert client.post("/api/yardstick/label", headers=AUTH,
                           json=["clip"]).status_code == 400


def test_the_choice_covers_every_stratum_value_held() -> None:
    items = []
    for n in range(300):
        items.append({"clip": f"c{n}", "strata": {
            "kind": "clip" if n % 2 else "gist",
            "people": ("0", "1", "2+")[n % 3], "activity": ys.GIST_ACTIVITIES[n % 7],
            "light": "lamp" if n % 5 else "daylight",
            "trigger": ("motion", "lowmotion", "quiet")[n % 3],
            "corrected": "true" if n == 299 else "false",
            "confirmed": "true" if n % 50 == 0 else "false"}})
    chosen = ys.choose(items)
    assert len(chosen) == ys.SAMPLE_N and len(set(chosen)) == ys.SAMPLE_N
    assert "c299" in chosen
    table = ys.strata_table(items, chosen)
    for dim in ("kind", "people", "activity", "light", "trigger"):
        for value, cell in table[dim].items():
            assert cell["chosen"] >= 1, (dim, value)
    assert ys.choose(items) == chosen, "the same items choose the same sample"

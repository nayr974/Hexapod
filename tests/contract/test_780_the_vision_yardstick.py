"""BRIEF 780: the vision yardstick -- a frozen sample of his room's clips that he labels.

The sample is the frozen row's and no other; a label is one `yardstick.label`
ledger row of a fixed shape; every bad field is a 400 that names it; the frames
are served from the collector's own directory behind the token. The page's
Home link and census are held in `test_console_spa.py` (WALL, VIEW_IDS).

Every time is derived from the clock the store stamps in (no date literal):
the clips sit in the hours before now, the store's `ts` is now.
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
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


def _write_clip(root: pathlib.Path, at: float, seq: int, *, names=("cup", "lamp"),
                drop_file: bool = False) -> str:
    stamp = dt.datetime.fromtimestamp(at, dt.UTC)
    day = root / stamp.strftime("%Y-%m-%d")
    day.mkdir(parents=True, exist_ok=True)
    frame_id = f"{stamp.strftime('%Y%m%dT%H%M%S')}-{seq}"
    lines = []
    for n, name in enumerate(names):
        crop_id = f"{frame_id}-{n}"
        if not (drop_file and n == 1):
            (day / f"{crop_id}.jpg").write_bytes(JPEG)
        lines.append(json.dumps({"crop_id": crop_id, "frame_id": frame_id, "name": name,
                                 "role": "fixture" if n == 0 else "other", "file": f"{crop_id}.jpg",
                                 "ts": _iso(at), "light": None}))
    with open(day / ys.SIDECAR, "a", encoding="utf-8") as fh:
        fh.write("".join(line + "\n" for line in lines))
    return frame_id


class Room:
    """A store and a crops tree seeded as the collector and perception write them."""

    def __init__(self, tmp: pathlib.Path, *, hours: float) -> None:
        self.store = Store.open(tmp / "brain.db")
        self.root = tmp / "things"
        self.now = time.time()
        self.start = self.now - hours * 3600.0
        self.store.set("entities", "id:Ryan", {"kind": "person", "label": "Ryan"}, writer="test")
        self.store.append("ledger", {"source": "perception", "json": {
            "event": "person.enter", "at": _iso(self.start - 1800.0), "key": "id:Ryan",
            "identity": "Ryan"}}, writer="perception.people")
        self.clips: list[str] = []
        seq = 0
        at = self.start
        while at < self.now - 60.0:
            seq += 1
            self.clips.append(_write_clip(self.root, at, seq))
            self.store.append("ledger", {"source": "perception", "json": {
                "event": "gist_call", "ok": True, "at": _iso(at + 5.0),
                "activity": "desk" if seq % 2 else "eating", "interruptible": 0.4,
                "people_in_frame": seq % 3}}, writer="perception.gist")
            at += 1800.0
        #: one clip whose second crop is not on disk: left out
        self.broken = _write_clip(self.root, self.start + 900.0, 999, drop_file=True)
        #: a confirmed scene event at the third clip, a corrected one at the fifth
        self.confirmed_clip, self.corrected_clip = self.clips[2], self.clips[4]
        self.store.append("ledger", {"source": "perception", "json": {
            "event": "sev_event", "at": _iso(self.start + 2 * 1800.0 + 10.0), "kind": "event",
            "text": "He picks up a mug.", "trigger": "motion", "confirmed": True}},
            writer="perception.sev")
        sev_id = self.store.append("ledger", {"source": "perception", "json": {
            "event": "sev_event", "at": _iso(self.start + 4 * 1800.0 + 10.0), "kind": "event",
            "text": "He brushes his teeth.", "trigger": "lowmotion", "confirmed": False}},
            writer="perception.sev")
        self.store.append("ledger", {"source": "gateway", "json": {
            "event": "turn_request", "run_id": "r1", "request_index": 1,
            "sightings": {"happening_ids": [sev_id],
                          "closed": {"ids": [sev_id], "stems": ["teeth"], "by": [1]}}}},
            writer="brain.gateway")


@pytest.fixture
def room(tmp_path: pathlib.Path):
    seeded = Room(tmp_path, hours=13.0)
    yield seeded
    seeded.store.close()


def _client(room: Room) -> TestClient:
    app = FastAPI()
    api = mount_console(app, store=room.store, token=TOKEN, session_id="reachy",
                        serve_static=False, seed_knobs=False)
    api.thing_crops_dir = room.root
    return TestClient(app)


def test_the_activity_list_is_the_gists() -> None:
    from perception import gist

    assert ys.GIST_ACTIVITIES == gist.ACTIVITIES


def test_the_sample_waits_for_twelve_hours_with_him_present(tmp_path: pathlib.Path) -> None:
    short = Room(tmp_path, hours=3.0)
    with _client(short) as client:
        body = client.get("/api/yardstick", headers=AUTH).json()
    assert body["frozen"] is False and body["need_s"] == ys.PRESENT_MIN_S
    assert 0 < body["present_s"] < ys.PRESENT_MIN_S
    assert short.store.get("state", ys.SAMPLE_KEY) is None
    short.store.close()


def test_the_sample_is_the_frozen_rows_and_no_other(room: Room) -> None:
    with _client(room) as client:
        first = client.get("/api/yardstick", headers=AUTH).json()
        assert first["frozen"] is True
        sample = first["sample"]
        stored = room.store.get("state", ys.SAMPLE_KEY)["json"]
        assert sample == stored
        assert set(sample["clip_ids"]) <= set(room.clips)
        assert room.broken not in sample["clips"] and sample["missing_frames"] == 1
        assert room.corrected_clip in sample["clip_ids"], "every corrected sighting's clip"
        held = sample["clips"][room.corrected_clip]
        assert held["strata"]["corrected"] is True
        assert held["readings"]["description"] == "He brushes his teeth."
        assert held["readings"]["names"] == ["Ryan"]
        assert sample["clips"][room.confirmed_clip]["strata"]["confirmed"] is True
        assert sample["strata"]["people"]["2+"]["held"] >= 1
        # The collector moves on; the sample does not.
        for seq in range(5):
            _write_clip(room.root, room.now - 30.0 - seq, 500 + seq)
        again = client.get("/api/yardstick", headers=AUTH).json()
        assert again["sample"] == sample
        # A different frozen row is the sample, whatever the collector holds.
        other = {**sample, "clip_ids": sample["clip_ids"][:1],
                 "clips": {sample["clip_ids"][0]: sample["clips"][sample["clip_ids"][0]]}}
        room.store.set("state", ys.SAMPLE_KEY, {"json": other}, writer="test")
        assert client.get("/api/yardstick", headers=AUTH).json()["sample"] == other
        assert client.post("/api/yardstick/label", headers=AUTH, json={
            "clip": sample["clip_ids"][1], "skip": True}).status_code == 400


GOOD = {"people": "1", "who": ["Ryan"], "doing": "desk", "interruptible": "partly",
        "description": "wrong", "note": "he was brushing nothing"}


def test_a_label_row_has_its_shape_and_a_relabel_is_a_new_row(room: Room) -> None:
    with _client(room) as client:
        clip = client.get("/api/yardstick", headers=AUTH).json()["sample"]["clip_ids"][0]
        r = client.post("/api/yardstick/label", headers=AUTH, json={"clip": clip, **GOOD})
        assert r.status_code == 200, r.text
        assert r.json()["progress"]["done"] == 1
        r2 = client.post("/api/yardstick/label", headers=AUTH,
                         json={"clip": clip, **GOOD, "doing": "eating", "note": None})
        assert r2.status_code == 200
        skip = client.post("/api/yardstick/label", headers=AUTH, json={
            "clip": client.get("/api/yardstick", headers=AUTH).json()["sample"]["clip_ids"][1],
            "skip": True})
        assert skip.status_code == 200
    rows = room.store.query("ledger", where={"source": "console", "event": ys.LABEL_EVENT},
                            order="id")
    assert len(rows) == 3, "a relabel is a new row; none is deleted"
    assert {r["writer"] for r in rows} == {"brain.console"}
    assert rows[0]["json"] == {"event": ys.LABEL_EVENT, "clip": clip, "skip": False,
                               "people": "1", "who": ["Ryan"], "doing": "desk",
                               "interruptible": "partly", "description": "wrong",
                               "note": "he was brushing nothing"}
    assert rows[1]["json"]["doing"] == "eating" and rows[1]["json"]["note"] is None
    assert set(rows[2]["json"]) == {"event", "clip", "skip"}
    assert ys.labels(room.store)[clip]["doing"] == "eating", "the newest row is the label"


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
        clip = client.get("/api/yardstick", headers=AUTH).json()["sample"]["clip_ids"][0]
        body = {"clip": clip, **GOOD, **change}
        r = client.post("/api/yardstick/label", headers=AUTH, json=body)
    assert r.status_code == 400, (body, r.status_code, r.text)
    assert r.json()["error"]["detail"]["field"] == field
    assert not room.store.query("ledger", where={"source": "console", "event": ys.LABEL_EVENT})


def test_a_body_that_is_not_an_object_is_a_400(room: Room) -> None:
    with _client(room) as client:
        client.get("/api/yardstick", headers=AUTH)
        r = client.post("/api/yardstick/label", headers=AUTH, json=["clip"])
    assert r.status_code == 400


def test_the_frames_are_served_from_the_collector_behind_the_token(room: Room) -> None:
    with _client(room) as client:
        sample = client.get("/api/yardstick", headers=AUTH).json()["sample"]
        clip = sample["clip_ids"][0]
        crop = sample["clips"][clip]["crops"][0]["crop"]
        assert client.get("/api/yardstick/frame", params={"clip": clip, "crop": crop}
                          ).status_code == 401
        ok = client.get("/api/yardstick/frame", params={"clip": clip, "crop": crop}, headers=AUTH)
        assert ok.status_code == 200 and ok.content == JPEG
        assert ok.headers["content-type"] == "image/jpeg"
        assert client.get("/api/yardstick/frame", params={"clip": "nope", "crop": crop},
                          headers=AUTH).json()["error"]["detail"]["field"] == "clip"
        bad = client.get("/api/yardstick/frame", params={"clip": clip, "crop": "../x"},
                         headers=AUTH)
        assert bad.status_code == 400 and bad.json()["error"]["detail"]["field"] == "crop"
        day = sample["clips"][clip]["day"]
        (room.root / day / sample["clips"][clip]["crops"][0]["file"]).unlink()
        assert client.get("/api/yardstick/frame", params={"clip": clip, "crop": crop},
                          headers=AUTH).status_code == 404


def test_the_choice_covers_every_stratum_value_held() -> None:
    clips = []
    for n in range(300):
        clips.append({"clip": f"c{n}", "strata": {
            "people": ("0", "1", "2+")[n % 3], "activity": ys.GIST_ACTIVITIES[n % 7],
            "light": "lamp" if n % 5 else "daylight",
            "trigger": "motion" if n % 11 == 0 else "quiet",
            "corrected": n == 299, "confirmed": n % 50 == 0}})
    chosen = ys.choose(clips)
    assert len(chosen) == ys.SAMPLE_N and len(set(chosen)) == ys.SAMPLE_N
    assert "c299" in chosen
    table = ys.strata_table(clips, chosen)
    for dim in ("people", "activity", "light", "trigger"):
        for value, cell in table[dim].items():
            assert cell["chosen"] >= 1, (dim, value)
    assert ys.choose(clips) == chosen, "the same clips choose the same sample"

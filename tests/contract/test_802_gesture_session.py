"""Brief 802 Part A: the guided gesture session on the console's Yardstick page.

`POST /api/yardstick/gestures/start` (his button) writes the one control row
`state.yardstick.gestures` perception's capture reads; `.../mark` writes one
`yardstick.gesture` ledger row per prompt (session, gesture, distance,
t_start, t_end, redo of), a redo a new row that supersedes and deletes
nothing; `.../stop` ends it, and the bound it was started with ends it with
no stop. Every bad body is a 400. `GET /api/yardstick/gestures` lists the
sessions with their frames, seconds and bytes, read from what perception
wrote (driven here through the real `perception.gestures_kept` writer).

Every time is derived from the clock the test reads (no date literal).
"""

from __future__ import annotations

import pathlib
import time
from typing import Any

import pytest
from brain.console import mount_console
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

TOKEN = "console-token-for-the-tests"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Clock:
    def __init__(self) -> None:
        self.at = float(int(time.time()))

    def __call__(self) -> float:
        return self.at


@pytest.fixture
def rig(tmp_path: pathlib.Path, monkeypatch):
    from brain.console import gestures as gs

    clock = Clock()
    monkeypatch.setattr(gs, "clock", clock)
    store = Store.open(tmp_path / "brain.db")
    app = FastAPI()
    api = mount_console(app, store=store, token=TOKEN, session_id="reachy",
                        serve_static=False, seed_knobs=False)
    api.gestures_dir = tmp_path / "gestures"
    with TestClient(app) as client:
        yield client, store, clock, tmp_path / "gestures"
    store.close()


def _start(client: TestClient, **body: Any) -> dict[str, Any]:
    r = client.post("/api/yardstick/gestures/start", headers=AUTH, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _mark(client: TestClient, **body: Any):
    return client.post("/api/yardstick/gestures/mark", headers=AUTH, json=body)


def _rows(store: Store, event: str) -> list[dict[str, Any]]:
    rows = store.query("ledger", where={"source": "console", "event": event}, order="id")
    return [r for r in rows]


def test_a_start_opens_a_session_with_its_bound_and_the_script(rig) -> None:
    from brain.console import gestures as gs

    client, store, clock, _ = rig
    got = _start(client)
    row = store.get("state", gs.CONTROL_KEY)["json"]
    assert row == got["current"]["row"]
    assert row["started_at"] == pytest.approx(clock.at)
    assert row["bound_s"] == gs.BOUND_DEFAULT_S == 300
    assert row["stopped_at"] is None and row["ended_by"] is None
    assert got["current"]["open"] is True
    #: the script: each prompt once NEAR and once FAR, the lookalikes labelled none
    script = got["script"]
    assert [s["distance"] for s in script[:len(gs.PROMPTS)]] == ["near"] * len(gs.PROMPTS)
    assert [s["distance"] for s in script[len(gs.PROMPTS):]] == ["far"] * len(gs.PROMPTS)
    labels = {p["id"]: p["gesture"] for p in gs.PROMPTS}
    assert labels["scratch_head"] == "none" and labels["stop"] == "stop"
    assert sum(1 for g in labels.values() if g == "none") == 6
    assert len(labels) == 22
    assert "fill the disk" in got["bound_why"]
    #: a second start while one is open is refused
    r = client.post("/api/yardstick/gestures/start", headers=AUTH, json={})
    assert r.status_code == 409


def test_a_mark_writes_its_row_and_a_redo_supersedes_deleting_nothing(rig) -> None:
    from brain.console import gestures as gs

    client, store, clock, _ = rig
    sid = _start(client)["current"]["row"]["session"]
    t0 = clock.at
    clock.at += 10.0
    r = _mark(client, session=sid, prompt="thumbs_up", distance="near",
              t_start=t0 + 3.0, t_end=t0 + 7.0)
    assert r.status_code == 200, r.text
    first = r.json()["row"]
    rows = _rows(store, gs.GESTURE_EVENT)
    assert len(rows) == 1
    body = rows[0]["json"]
    assert {k: body[k] for k in ("session", "prompt", "gesture", "distance", "t_start",
                                 "t_end", "redo_of")} == {
        "session": sid, "prompt": "thumbs_up", "gesture": "thumbs_up", "distance": "near",
        "t_start": t0 + 3.0, "t_end": t0 + 7.0, "redo_of": None}
    clock.at += 10.0
    r = _mark(client, session=sid, prompt="thumbs_up", distance="near",
              t_start=t0 + 12.0, t_end=t0 + 16.0, redo_of=first)
    assert r.status_code == 200, r.text
    second = r.json()["row"]
    rows = _rows(store, gs.GESTURE_EVENT)
    assert [int(x["id"]) for x in rows] == [first, second], "the first row stands"
    assert rows[1]["json"]["redo_of"] == first
    view = client.get("/api/yardstick/gestures", headers=AUTH).json()
    marks = {m["row"]: m for m in view["marks"]}
    assert marks[first]["superseded_by"] == second
    assert marks[second]["superseded_by"] is None
    #: a lookalike's row is labelled none
    r = _mark(client, session=sid, prompt="drink_mug", distance="near",
              t_start=t0 + 1.0, t_end=t0 + 2.0)
    assert r.json()["mark"]["gesture"] == "none"


def _good_mark(sid: str, t0: float) -> dict[str, Any]:
    return {"session": sid, "prompt": "wave", "distance": "far",
            "t_start": t0 + 1.0, "t_end": t0 + 4.0}


@pytest.mark.parametrize(("change", "field"), [
    ({"prompt": "juggle"}, "prompt"),
    ({"prompt": 3}, "prompt"),
    ({"distance": "middle"}, "distance"),
    ({"session": "g-19990101T000000Z"}, "session"),
    ({"session": None}, "session"),
    ({"t_start": "soon"}, "t_start"),
    ({"t_start": True}, "t_start"),
    ({"t_end": None}, "t_end"),
    ({"t_end": "t0"}, "t_end"),
    ({"redo_of": "x"}, "redo_of"),
    ({"redo_of": 987654}, "redo_of"),
    ({"colour": "red"}, "colour"),
])
def test_a_bad_mark_body_is_a_400_that_names_its_field(rig, change, field) -> None:
    client, _, clock, _ = rig
    sid = _start(client)["current"]["row"]["session"]
    t0 = clock.at
    clock.at += 10.0
    body = _good_mark(sid, t0)
    if change.get("t_end") == "t0":
        change = {"t_end": t0 + 0.5}   # before its start
    body.update(change)
    r = _mark(client, **body)
    assert r.status_code == 400, r.text
    assert r.json()["error"]["detail"]["field"] == field


@pytest.mark.parametrize(("route", "body"), [
    ("start", {"bound_s": "300"}),
    ("start", {"bound_s": 5}),
    ("start", {"bound_s": 100_000}),
    ("start", {"bound_s": True}),
    ("start", {"passes": ["near", "near"]}),
    ("start", {"passes": ["sideways"]}),
    ("start", {"passes": []}),
    ("start", {"camera": "on"}),
    ("stop", {}),
    ("stop", {"session": 12}),
    ("stop", {"session": "g-19990101T000000Z"}),
    ("stop", {"session": "x", "why": "bored"}),
])
def test_a_bad_start_or_stop_body_is_a_400(rig, route, body) -> None:
    client, *_ = rig
    if route == "stop":
        _start(client)
    r = client.post(f"/api/yardstick/gestures/{route}", headers=AUTH, json=body)
    assert r.status_code == 400, r.text


def test_a_body_that_is_not_an_object_is_a_400(rig) -> None:
    client, *_ = rig
    for route in ("start", "mark", "stop"):
        r = client.post(f"/api/yardstick/gestures/{route}", headers=AUTH,
                        content=b"[1, 2]", )
        assert r.status_code == 400, (route, r.text)


def test_the_bound_ends_a_session(rig) -> None:
    from brain.console import gestures as gs

    client, store, clock, _ = rig
    got = _start(client, bound_s=60)
    sid, t0 = got["current"]["row"]["session"], clock.at
    clock.at = t0 + 61.0
    view = client.get("/api/yardstick/gestures", headers=AUTH).json()
    row = store.get("state", gs.CONTROL_KEY)["json"]
    assert row["ended_by"] == "bound" and row["stopped_at"] == pytest.approx(t0 + 60.0)
    assert view["current"]["open"] is False
    ends = [r["json"] for r in _rows(store, gs.SESSION_EVENT) if r["json"]["action"] == "end"]
    assert [(e["session"], e["ended_by"]) for e in ends] == [(sid, "bound")]
    #: and a new session may start
    assert _start(client)["current"]["open"] is True


def test_a_stop_ends_it_and_the_page_lists_frames_seconds_and_bytes(rig) -> None:
    """End to end over the real capture: the console's row, perception's writer."""
    from brain.console import gestures as gs
    from perception.gestures_kept import GestureCapture
    from perception.ingest_head import Frame

    client, store, clock, root = rig
    cap = GestureCapture(root, get=store.get, wall=clock, start_threads=False)
    got = _start(client)
    sid, t0 = got["current"]["row"]["session"], clock.at
    cap.poll()
    sizes = []
    for n in range(20):
        clock.at = t0 + 0.1 + n * 0.1
        payload = b"\xff\xd8" + bytes([n]) * (100 + n) + b"\xff\xd9"
        sizes.append(len(payload))
        cap.offer(Frame(etag=f'"e{n}"', seq=n, salt=None, recv_ts="", recv_monotonic=0.0,
                        fetch_ms=1.0, decode_ms=1.0, bytes_len=len(payload),
                        payload=payload, frame_age_ms=None, arrived_at=clock.at))
    clock.at = t0 + 2.5
    r = client.post("/api/yardstick/gestures/stop", headers=AUTH, json={"session": sid})
    assert r.status_code == 200, r.text
    assert store.get("state", gs.CONTROL_KEY)["json"]["ended_by"] == "stop"
    clock.at = t0 + 4.0
    cap.poll()
    cap.drain()
    view = client.get("/api/yardstick/gestures", headers=AUTH).json()
    assert view["returned"] == view["total"] == 1
    s = view["sessions"][0]
    assert s["session"] == sid and s["ended_by"] == "stop"
    assert s["frames"] == 20 and s["bytes"] == sum(sizes)
    assert s["seconds"] == pytest.approx(1.9, abs=0.01)
    assert s["dropped"] == 0 and s["captured"] is True
    #: a stop of a session already ended is the same answer, not a second row
    r = client.post("/api/yardstick/gestures/stop", headers=AUTH, json={"session": sid})
    assert r.status_code == 200
    ends = [x for x in _rows(store, gs.SESSION_EVENT) if x["json"]["action"] == "end"]
    assert len(ends) == 1

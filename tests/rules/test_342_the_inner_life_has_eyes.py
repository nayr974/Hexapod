"""BRIEF 342: the inner life has eyes (the Glance). `personality.md` 4.5.

Ryan, decision 131: "approve the camera frame. Non-speech hearing mark as out
of scope." The pass may carry ONE Tier B description of the current frame,
gated by events and a cap, and habituated.

**WHAT IS REAL HERE AND WHAT IS A SOCKET** (brief 332's pattern; brief 320
found a hand-written double beside a client let a real defect through). The
describe is the camera tool's OWN executor (`camera.build`), reached through
`inner_life.camera_describe`; the model behind it is a REAL `ModelGateway`
whose `transport=` is an `httpx.MockTransport`, and the frame fetch goes
through `camera.build`'s own `transport=` seam to a second mock. So the fetch,
the 640 px downscale, `describe_messages`, the `CompletionRequest` and the
gateway's `_body` are all production code; only the two sockets are faked.
The pass's own model (the RunEngine's `stream_turn`) is scripted, as in 330,
because it is not the subject.

**WHERE THE REQUEST SHAPE IS PINNED: BOTH PLACES.** `tier="b"` and `detail`
false are fields of the `CompletionRequest` (the `detail` flag reaches the
wire only as the tool's choice of tier), so they are read at the gateway's
`complete` -- the REAL method, wrapped to record its argument and then called.
The one image part and the Tier B endpoint are read at the transport, off the
body the gateway actually sent.

**WHAT THESE FIXTURES LEAVE UNPROVEN.** A real frame from the Pi's
`/camera/latest.jpg` (the fixture is a synthetic JPEG) and the live model's
description of it (the fixture's text is ours). Only the first live pass after
gx10-1's restart settles those two.

Times are DERIVED from a row this file seeds and the Vancouver day from the
code's own zone; no date literal (`make test-clock` shifts the clock).
"""

from __future__ import annotations

import datetime as _dt
import io
import json
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from brain.gateway import GatewayConfig, ModelGateway, TextDelta, TierConfig
from brain.mind_loop import inner_life as il
from brain.mind_loop.loop import MindConfig, MindLoop
from brain.store import Store
from brain.tools import ToolsConfig
from brain.turn import ManualClock, RunEngine
from mind.common import append_ledger, epoch, iso, read_state, write_state

FIRST = "A man sits at a wooden desk, holding a blue mug, under a lamp."
SAME_ROOM = "A man sits at a wooden desk, now with the mug set down."
CHANGED = "An empty chair faces the window, and the desk lamp is off."
PASS_OUTPUT = "NOTE the room\nTHOUGHT I looked around the room."


@pytest.fixture()
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 must never have one."""
    with Store.open(tmp_path / "bench-342.db") as handle:
        yield handle


def _jpeg() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (1280, 720), (90, 120, 150)).save(buffer, format="JPEG")
    return buffer.getvalue()


class Pi:
    """The frame endpoint, as a socket. Counts its calls."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.calls = 0
        self.frame = _jpeg()

    def transport(self) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            self.calls += 1
            assert request.method == "GET"
            if self.status != 200:
                return httpx.Response(self.status)
            return httpx.Response(200, content=self.frame,
                                  headers={"Content-Type": "image/jpeg"})

        return httpx.MockTransport(handle)


class TierB:
    """The model endpoint, as a socket, under the REAL `ModelGateway`."""

    def __init__(self, *descriptions: str, status: int = 200) -> None:
        self.queue = list(descriptions)
        self.status = status
        self.sent: list[dict[str, Any]] = []
        self.urls: list[str] = []

    def transport(self) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            self.sent.append(json.loads(request.content))
            self.urls.append(str(request.url))
            if self.status != 200:
                return httpx.Response(self.status, json={"error": "fixture"})
            text = self.queue.pop(0) if self.queue else FIRST
            return httpx.Response(200, json={
                "id": "chatcmpl-342", "object": "chat.completion",
                "model": "tier-b",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1,
                          "total_tokens": 2},
            })

        return httpx.MockTransport(handle)


class ScriptedPassGateway:
    """The pass's own `stream_turn` (not the subject): records each request."""

    def __init__(self) -> None:
        self.requests: list[Any] = []

    def stream_turn(self, req):
        self.requests.append(req)
        return self._run()

    async def _run(self):
        yield TextDelta(text=PASS_OUTPUT)

    async def aclose(self) -> None:
        pass


class Bench:
    def __init__(self, store, *, descriptions=(FIRST,), pi_status=200,
                 model_status=200, camera_tier="b", wired=True, **config) -> None:
        self.store = store
        self.pi = Pi(pi_status)
        self.tier_b = TierB(*descriptions, status=model_status)
        self.gateway = ModelGateway(
            GatewayConfig(
                a=TierConfig(base_url="http://tier-a.invalid/v1",
                             served_model_name="tier-a"),
                b=TierConfig(base_url="http://tier-b.invalid/v1",
                             served_model_name="tier-b"),
            ),
            transport=self.tier_b.transport(),
        )
        #: The REAL `complete`, wrapped to record its argument and then called:
        #: the request object is read here, the body at the transport.
        self.requests: list[Any] = []
        real = self.gateway.complete

        async def complete(req):
            self.requests.append(req)
            return await real(req)

        self.gateway.complete = complete  # type: ignore[method-assign]
        self.pass_gateway = ScriptedPassGateway()
        engine = RunEngine(store=store, gateway=self.pass_gateway,
                           broadcast=lambda s, f: None,
                           clock=ManualClock(1000.0), merge_window_s=0.0)
        self.now = seeded_now(store)
        self.loop = MindLoop(
            store=store, gateway=self.gateway, engine=engine,
            config=MindConfig(enabled=True, inner_life=True, **config),
            clock=lambda: self.now,
            camera_config=(ToolsConfig(camera_url="http://pi.invalid/camera/latest.jpg",
                                       camera_tier=camera_tier)
                           if wired else None),
            camera_transport=self.pi.transport(),
        )
        self.faculty = il.InnerLife(self.loop)
        self.loop.inner_life = self.faculty

    async def run(self, trigger: il.Trigger) -> dict[str, Any]:
        return await self.faculty._pass(trigger, now=self.now)

    def frame(self, index: int = -1) -> str:
        """The system context the pass's model was handed."""
        return json.dumps(self.pass_gateway.requests[index].messages, default=str)

    def rows(self) -> list[dict[str, Any]]:
        out = []
        for row in self.store.query("ledger", order="id asc"):
            body = row["json"]
            body = json.loads(body) if isinstance(body, str) else body
            if body.get("event") == il.LEDGER_EVENT:
                out.append(body)
        return out

    def eyes(self) -> dict[str, Any]:
        return read_state(self.store, il.EYES_STATE) or {}


def seeded_now(store) -> float:
    """The instant this file works from: the stamp of a row it seeded."""
    append_ledger(store, il.LEDGER_SOURCE, {"event": "bench.342.seed"},
                  writer="test")
    rows = store.query("ledger", order="id desc", limit=1)
    ts = epoch(rows[0].get("ts"))
    assert ts is not None
    return float(ts)


def scene() -> il.Trigger:
    return il.Trigger(il.TRIGGER_SCENE, "something new", "the room changed")


def local_midnight(at: float) -> float:
    """The start of `at`'s day in the CODE'S OWN zone (MindConfig's tz)."""
    zone = ZoneInfo(MindConfig().tz)
    local = _dt.datetime.fromtimestamp(at, zone)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


# ------------------------------------------------------------------ the look


@pytest.mark.asyncio
async def test_a_scene_change_pass_looks_renders_the_block_and_counts_it(store):
    bench = Bench(store)
    got = await bench.run(scene())

    frame = bench.frame()
    assert il.EYES_HEADER in frame and FIRST in frame
    assert bench.pi.calls == 1 and len(bench.tier_b.sent) == 1
    state = bench.eyes()
    assert state["looks_today"] == 1
    assert epoch(state["last_look_at"]) == pytest.approx(bench.now)
    assert state["last_gist"] == il.eyes_gist(FIRST)
    (row,) = bench.rows()
    assert row["eyes"] == {"looked": True, "habituated": False, "blind": False,
                           "gist": il.eyes_gist(FIRST)}
    assert got["eyes"]["looked"] is True


@pytest.mark.asyncio
async def test_the_request_is_tier_b_one_image_part_and_not_detail(store):
    """Pinned at BOTH boundaries. The camera's conversation knob set to Tier A
    (task 88's live setting) must not move the inner life's look."""
    bench = Bench(store, camera_tier="a")
    await bench.run(scene())

    (req,) = bench.requests
    assert req.tier == "b"
    assert req.tags["detail"] == "0" and req.tags["tool"] == "camera"
    (body,) = bench.tier_b.sent
    assert bench.tier_b.urls[0].startswith("http://tier-b.invalid/")
    assert body["model"] == "tier-b"
    parts = [part for message in body["messages"]
             if isinstance(message.get("content"), list)
             for part in message["content"]]
    images = [part for part in parts if part.get("type") == "image_url"]
    assert len(images) == 1
    assert images[0]["image_url"]["url"].startswith("data:image/jpeg;base64,")


@pytest.mark.asyncio
async def test_the_look_is_the_camera_tools_own_executor():
    """One implementation: the describe is `camera.build`'s tool executor."""
    import inspect

    source = inspect.getsource(il.camera_describe)
    assert "camera.build(" in source and "tool.executor(" in source
    whole = inspect.getsource(il)
    assert "CompletionRequest(" not in whole and "describe_messages(" not in whole


# --------------------------------------------------------- the gate and cap


@pytest.mark.asyncio
async def test_a_quiet_pass_inside_the_gap_does_not_look_at_all(store):
    bench = Bench(store)
    write_state(store, il.EYES_STATE,
                {"looks_today": 1, "last_look_at": iso(bench.now - 60.0),
                 "last_gist": "x"}, writer="test")
    before = bench.eyes()
    await bench.run(il.quiet_trigger(0.9))

    assert bench.pi.calls == 0 and bench.tier_b.sent == []
    frame = bench.frame()
    assert il.EYES_HEADER not in frame and "no picture" not in frame
    (row,) = bench.rows()
    assert row["eyes"]["looked"] is False and row["eyes"]["skipped"] == il.EYES_SKIP_PRESSURE
    assert row["eyes"]["blind"] is False
    assert bench.eyes() == before


@pytest.mark.asyncio
async def test_a_quiet_pass_past_the_gap_looks(store):
    bench = Bench(store)
    write_state(store, il.EYES_STATE,
                {"looks_today": 0, "last_look_at": iso(bench.now - 1801.0),
                 "last_gist": None}, writer="test")
    await bench.run(il.quiet_trigger(0.9))
    assert bench.pi.calls == 1
    assert bench.rows()[-1]["eyes"]["looked"] is True


@pytest.mark.asyncio
async def test_a_scene_after_two_fresh_looks_is_held_by_their_pressure_and_counted(store):
    """BRIEF 484 (7): no cap of 12; two looks a second ago weigh more than a
    scene's want, so it is held, named, and counted as `held`."""
    bench = Bench(store)
    seeded = {"looks_today": 12, "last_look_at": iso(bench.now - 1.0), "last_gist": "x",
              il.EYES_LOOKS: [{"at": bench.now - 2.0}, {"at": bench.now - 1.0}]}
    write_state(store, il.EYES_STATE, seeded, writer="test")
    await bench.run(scene())

    assert bench.pi.calls == 0 and bench.tier_b.sent == []
    assert il.EYES_HEADER not in bench.frame()
    (row,) = bench.rows()
    eyes = row["eyes"]
    assert eyes["looked"] is False and eyes["skipped"] == il.EYES_SKIP_PRESSURE
    assert eyes["pressure"] > il.EYES_EVENT_WANT
    assert bench.faculty.eyes_counts["held"] == 1
    assert bench.faculty.eyes_counts["blind"] == 0
    assert bench.eyes() == seeded


@pytest.mark.asyncio
async def test_the_cap_is_a_vancouver_day_and_the_next_day_looks_again(store):
    bench = Bench(store)
    yesterday = local_midnight(bench.now) - 1.0
    write_state(store, il.EYES_STATE,
                {"looks_today": 12, "last_look_at": iso(yesterday),
                 "last_gist": "x"}, writer="test")
    await bench.run(scene())
    assert bench.pi.calls == 1
    assert bench.eyes()["looks_today"] == 1


# ------------------------------------------------------------- habituation


@pytest.mark.asyncio
async def test_the_same_scene_twice_is_habituated_the_second_time(store):
    bench = Bench(store, descriptions=(FIRST, SAME_ROOM))
    first_at = bench.now
    await bench.run(scene())
    bench.now = first_at + 2000.0
    await bench.run(scene())

    second = bench.frame(-1)
    when = _dt.datetime.fromtimestamp(first_at, ZoneInfo(MindConfig().tz))
    assert f"The room looks as it did at {when:%H:%M}." in second
    assert SAME_ROOM not in second and FIRST not in second
    rows = bench.rows()
    assert rows[-1]["eyes"] == {"looked": True, "habituated": True,
                                "blind": False, "gist": il.eyes_gist(FIRST)}
    assert bench.faculty.eyes_counts == {"looks": 2, "habituated": 1,
                                         "blind": 0, "held": 0}
    same_day = local_midnight(bench.now) == local_midnight(first_at)
    assert bench.eyes()["looks_today"] == (2 if same_day else 1)


@pytest.mark.asyncio
async def test_a_changed_scene_renders_in_full_and_replaces_the_gist(store):
    bench = Bench(store, descriptions=(FIRST, CHANGED))
    await bench.run(scene())
    bench.now += 5.0
    await bench.run(scene())

    assert CHANGED in bench.frame(-1)
    assert bench.eyes()["last_gist"] == il.eyes_gist(CHANGED) != il.eyes_gist(FIRST)
    assert bench.rows()[-1]["eyes"]["habituated"] is False


# ------------------------------------------------------------------- blind


@pytest.mark.parametrize("where", ["frame", "model"])
@pytest.mark.asyncio
async def test_a_failed_look_is_blind_and_not_nothing_changed(store, where):
    kwargs = {"pi_status": 503} if where == "frame" else {"model_status": 500}
    bench = Bench(store, **kwargs)
    write_state(store, il.EYES_STATE,
                {"looks_today": 1, "last_look_at": iso(bench.now - 5.0),
                 "last_gist": il.eyes_gist(FIRST)}, writer="test")
    await bench.run(scene())

    frame = bench.frame()
    assert il.EYES_HEADER in frame and "no picture" in frame
    assert "looks as it did" not in frame
    (row,) = bench.rows()
    assert row["eyes"] == {"looked": True, "habituated": False, "blind": True,
                           "gist": None}
    assert bench.faculty.eyes_counts["blind"] == 1
    state = bench.eyes()
    assert state["looks_today"] == 2
    assert state["last_gist"] == il.eyes_gist(FIRST), "blind keeps the old gist"


# --------------------------------------------------------------- the knob


@pytest.mark.asyncio
async def test_the_knob_off_renders_nothing_and_calls_nothing(store):
    bench = Bench(store, eyes=False)
    await bench.run(scene())

    assert bench.pi.calls == 0 and bench.tier_b.sent == [] and bench.requests == []
    assert il.EYES_HEADER not in bench.frame()
    (row,) = bench.rows()
    assert row["eyes"]["looked"] is False and row["eyes"]["skipped"] == il.EYES_SKIP_OFF
    assert read_state(store, il.EYES_STATE) is None
    assert bench.faculty.eyes_counts == {"looks": 0, "habituated": 0,
                                         "blind": 0, "held": 0}


def test_the_knob_is_on_by_default_and_reads_the_allowlist():
    assert MindConfig.from_env({}).eyes is True
    assert MindConfig.from_env({"BRAIN_MIND_EYES": "0"}).eyes is False
    assert MindConfig.from_env({"BRAIN_MIND_EYES": "off"}).eyes is False
    assert MindConfig.from_env({"BRAIN_MIND_EYES": "nope"}).eyes is False
    cfg = MindConfig.from_env({})
    #: BRIEF 484 (7): the gap's knob is the pressure's half-life; no cap.
    assert cfg.eyes_min_gap_s == 1800.0 == il.EYES_HL_S
    cfg = MindConfig.from_env({"BRAIN_MIND_EYES_MIN_GAP_S": "600"})
    assert cfg.eyes_min_gap_s == 600.0
    assert not hasattr(cfg, "eyes_cap_per_day")


@pytest.mark.asyncio
async def test_health_carries_the_knob_the_state_and_the_counters(store):
    bench = Bench(store)
    await bench.run(scene())
    eyes = bench.loop.health()["inner_life"]["eyes"]
    assert eyes["enabled"] is True
    assert eyes["looks_today"] == 1
    assert epoch(eyes["last_look_at"]) == pytest.approx(bench.now)
    assert eyes["last_gist"] == il.eyes_gist(FIRST)
    assert (eyes["looks"], eyes["habituated"], eyes["blind"], eyes["held"]) \
        == (1, 0, 0, 0)
    #: BRIEF 484 (7): the half-life and the pressure where the gap and cap were.
    assert eyes["half_life_s"] == il.EYES_HL_S and eyes["pressure"] > 0.0
    assert "cap_per_day" not in eyes and "min_gap_s" not in eyes


def test_the_brain_wires_its_tools_config_into_the_loop():
    """`_build_mind` hands the loop `camera_config`; without it every pass row
    reads `unwired` and the faculty is in the tree but blind by construction."""
    import inspect

    from brain import app

    assert "camera_config=self.config.tools" in inspect.getsource(app.Brain._build_mind)


# ------------------------------------------------- nothing of it is stored


@pytest.mark.asyncio
async def test_the_description_is_never_stored_and_no_turn_row_is_his(store):
    bench = Bench(store, descriptions=(FIRST,))
    await bench.run(scene())
    assert FIRST in bench.frame(), "the description did reach the pass"

    for table in ("turns", "ledger"):
        for row in store.query(table, order="id asc"):
            assert FIRST not in json.dumps(row, default=str), (table, row)
    assert FIRST not in json.dumps(bench.eyes())
    assert FIRST not in json.dumps(read_state(store, il.STATE) or {})
    assert [r for r in store.query("turns", order="id asc")
            if str(r["session_id"]) == "reachy"] == []


@pytest.mark.asyncio
async def test_four_outcomes_are_four_on_the_row(tmp_path):
    """did-not-look, blind, habituated, new: no two share a row shape."""
    shapes = set()
    cases = [
        ({}, None, scene()),                                      # new
        ({"pi_status": 503}, "x", scene()),                       # blind
        ({}, il.eyes_gist(FIRST), scene()),                       # habituated
        ({}, "x", il.quiet_trigger(0.9)),                         # did not look
    ]
    for index, (kwargs, last_gist, trigger) in enumerate(cases):
        with Store.open(tmp_path / f"bench-342-{index}.db") as one:
            bench = Bench(one, **kwargs)
            if last_gist is not None:
                write_state(one, il.EYES_STATE,
                            {"looks_today": 1, "last_look_at": iso(bench.now - 30.0),
                             "last_gist": last_gist}, writer="test")
            await bench.run(trigger)
            eyes = bench.rows()[-1]["eyes"]
            shapes.add((eyes["looked"], eyes["habituated"], eyes["blind"],
                        eyes.get("skipped")))
    assert len(shapes) == 4, shapes

"""Golden: the body-protocol frame shapes and the hub's backpressure.

Ported from RRRobot `brain/tests/golden/test_ws.py` and the hub half of
`brain/tests/golden/test_backpressure.py` at commit `fae7481`.

Disposition: `test_ws.py` 8 tests -- 3 carried, 5 dropped;
`test_backpressure.py` 5 tests -- all 5 carried, 4 here and 1
(`test_head_hold_flushed_on_error`) in `test_run_state_machine.py`. Full mapping in
`bench/13/golden/dispositions.tsv`.

RRRobot drove these through a `TestClient` websocket against `create_app`.
This slice's socket is `brain.body.server` and its app is Part A's, which
another agent owns this task, so the port targets the two things underneath
that socket and nothing above them: `brain.body.frames`, which is the only
place a frame's shape is decided, and `brain.body.Hub`, which is
`ClientHub` under its new name. `tests/contract/test_body_protocol_v1.py`
already validates every frame against the frozen JSON schema; what is carried
here is what the RRRobot tests asserted -- the delivery rules -- not a second
copy of the schema check.
"""

from __future__ import annotations

import asyncio

import pytest
from brain.body import frames
from brain.body.hub import ROBOT_QUEUE_MAX, WEB_QUEUE_MAX, Hub
from brain.gateway import TextDelta
from brain.store import Store
from brain.turn import ManualClock, RunEngine, SilenceHold, Turn

pytestmark = pytest.mark.asyncio


class ScriptedGateway:
    """RRRobot's `WSProvider`/`Emitter`: n prose deltas, then the stream ends."""

    def __init__(self, script) -> None:
        self.script = list(script)
        self.calls = 0

    def stream_turn(self, request):
        self.calls += 1
        return self._run()

    async def _run(self):
        for delta in self.script:
            yield delta
            # RRRobot's provider was a real coroutine between events; the
            # overflow abort is a task the hub schedules from inside
            # `broadcast`, so the stream has to yield for it to run.
            await asyncio.sleep(0)

    async def aclose(self) -> None:
        pass


@pytest.fixture
def store(tmp_path):
    with Store.open(tmp_path / "hexapod.db") as store:
        yield store


@pytest.fixture
def clock():
    return ManualClock(1_000.0)


def drain(client) -> list[dict]:
    """RRRobot's `_drain(client)`."""
    out = []
    while client.queue:
        out.append(client.queue.popleft())
    return out


# ==========================================================================
# the frame shapes
# ==========================================================================


async def test_robot_ws_streams_incremental_deltas(store, clock):
    """CARRIED from `test_ws.py::test_robot_ws_streams_incremental_deltas`.

    The headline exit criterion: INCREMENTAL fragments, a monotonic `seq` from
    zero, the ack before them and the terminal after.

    RE-TARGETED transport: RRRobot asserted this off a `TestClient`
    websocket; here the engine broadcasts into a real `Hub` robot client and
    the frames are read off its queue. The connect-time converge push
    (RRRobot's frames 0-2, mute/beeps/rest) is `frames.CONVERGE_ORDER` and
    belongs to the socket, so it is asserted below as the order rather than as
    the first three frames of a run.
    """
    hub = Hub()
    gateway = ScriptedGateway([TextDelta(text="[EMOTION:happy] Hi "), TextDelta(text="Ryan")])
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=hub.broadcast, clock=clock,
        silence=SilenceHold,
    )
    robot = hub.register("reachy", kind="robot")

    run_id, _ = await engine.submit(
        Turn(text="hello there reachy", trigger="voice", client_msg_id="m1")
    )
    await engine.settle()

    got = drain(robot)
    assert got[0]["type"] == "user_message_ack" and got[0]["client_msg_id"] == "m1"
    deltas = [f for f in got if f["type"] == "assistant_delta"]
    assert [d["text"] for d in deltas] == ["[EMOTION:happy] Hi ", "Ryan"]  # INCREMENTAL
    assert [d["seq"] for d in deltas] == [0, 1]
    assert got[-1] == {"type": "run_state", "run_id": run_id, "state": "final", "reason": ""}


async def test_robot_ws_silent_turn_has_no_deltas(store, clock):
    """CARRIED from `test_ws.py::test_robot_ws_silent_turn_has_no_deltas`."""
    hub = Hub()
    gateway = ScriptedGateway([TextDelta(text="STAY_SILENT")])
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=hub.broadcast, clock=clock,
        silence=SilenceHold,
    )
    robot = hub.register("reachy", kind="robot")

    await engine.submit(Turn(text="just keep watch quietly", trigger="voice"))
    await engine.settle()

    got = drain(robot)
    assert not [f for f in got if f["type"] == "assistant_delta"]
    assert got[-1]["state"] == "silent"


async def test_dropped_turn_gets_null_run_ack(store, clock):
    """CARRIED from `test_ws.py::test_dropped_turn_gets_null_run_ack`.

    A voice turn the brain DROPS still gets a `user_message_ack` with
    `run_id: null`, so the robot resolves its send and stays quiet: no run
    means no reply, and NOTHING follows it.
    """
    from brain.turn import DropEveryTurn

    hub = Hub()
    gateway = ScriptedGateway([TextDelta(text="hi")])
    engine = RunEngine(
        store=store, gateway=gateway, broadcast=hub.broadcast, clock=clock,
        gate=DropEveryTurn(),
    )
    robot = hub.register("reachy", kind="robot")

    await engine.submit(Turn(text="anyone there?", trigger="voice", client_msg_id="m1"))
    await engine.settle()

    got = drain(robot)
    assert len(got) == 1
    assert got[0] == {"type": "user_message_ack", "client_msg_id": "m1", "run_id": None}
    assert gateway.calls == 0


async def test_the_connect_time_converge_push_is_the_contract_order():
    """RE-DERIVED from `test_ws.py::test_robot_ws_streams_incremental_deltas`, frames 0-2.

    Decision: `docs/contracts/body-protocol-v1.md` section 2.1 froze the
    converge set as four frames, not three -- `mood` joined `mute`, `beeps`
    and `rest` when the mood frame was written into the contract
    (`brain/body/frames.py:40`, `CONVERGE_ORDER`). RRRobot pushed the three it
    had. The rule, "every robot connect converges the console state before the
    first ack", is what is carried.
    """
    assert frames.CONVERGE_ORDER == ("mood", "mute", "beeps", "rest")
    assert frames.mute(False) == {"type": "mute", "muted": False}
    assert frames.beeps(True) == {"type": "beeps", "enabled": True}
    assert frames.rest(0.0, False) == {
        "type": "rest", "depth": 0.0, "resting": False, "event": None, "reason": "",
    }
    assert frames.mood("happy", 0.51234, -0.2, 0.4) == {
        "type": "mood", "dominant": "happy", "intensity": 0.512,
        "valence": -0.2, "arousal": 0.4,
    }


async def test_every_out_frame_validates_against_the_frozen_schema():
    """CARRIED invariant from `test_ws.py`'s frame assertions, made explicit.

    RRRobot compared frames to dict literals; this brain has the schema the
    contract froze, so the same check is one call. Skipped when `jsonschema`
    is absent, exactly as `brain/body/frames.py` degrades.
    """
    if not frames.schema_available():
        pytest.skip("jsonschema not installed; the validator degrades to a no-op")
    for frame in (
        frames.user_message_ack("m1", "r0123456789ab"),
        frames.user_message(run_id="r0123456789ab", text="hi", speaker="speaker_0",
                            label="Ryan", seq=3, via="voice", trigger="voice",
                            client_msg_id="m1"),
        frames.assistant_delta("r0123456789ab", 0, "hello"),
        frames.tool_call("r0123456789ab", "web_search", "q=weather"),
        frames.run_state("r0123456789ab", "final"),
        frames.mood("happy", 0.5, 0.0, 0.1),
        frames.mute(True),
        frames.beeps(False),
        frames.rest(0.5, True, "stir", "speech"),
        frames.speaker_relabel("speaker_0", "Ryan", 12),
        frames.session_reset(),
        frames.wake("proactive", "cadence"),
    ):
        frames.validate_out(frame)


# ==========================================================================
# backpressure: the hub's delivery rules
# ==========================================================================


async def test_hub_force_delivers_terminal_to_full_robot_queue():
    """CARRIED from `test_backpressure.py::test_hub_force_delivers_terminal_to_full_robot_queue`.

    H4 (`docs/rules/brain-core.md` section 1, "Terminal frame delivery to
    robot", verbatim): on a full robot queue, evict oldest until the terminal
    fits.
    """
    hub = Hub(robot_queue_max=2)
    client = hub.register("reachy", kind="robot")

    hub.broadcast("reachy", frames.assistant_delta("r1", 0, "a"))
    hub.broadcast("reachy", frames.assistant_delta("r1", 1, "b"))  # queue full
    hub.broadcast("reachy", frames.assistant_delta("r1", 2, "c"))  # dropped
    assert client.overflowed is True

    hub.broadcast("reachy", frames.run_state("r1", "aborted", "robot-overflow"))
    got = drain(client)
    assert got[-1]["type"] == "run_state"  # terminal delivered despite the full queue


async def test_hub_reset_overflow_clears_latch():
    """CARRIED from `test_backpressure.py::test_hub_reset_overflow_clears_latch`."""
    hub = Hub()
    client = hub.register("reachy", kind="robot")
    client.overflowed = True
    hub.reset_overflow("reachy")
    assert client.overflowed is False


async def test_robot_overflow_aborts_run_and_delivers_terminal(store, clock):
    """CARRIED from `test_backpressure.py::test_robot_overflow_aborts_run_and_delivers_terminal`.

    H4: overflow -> the overflow hook -> abort, and the terminal still reaches
    the robot (`docs/rules/brain-core.md` section 1, "Robot overflow aborts
    the run", verbatim).
    """
    hub = Hub(robot_queue_max=2)
    gateway = ScriptedGateway([TextDelta(text=f"chunk{i} ") for i in range(8)])
    engine = RunEngine(store=store, gateway=gateway, broadcast=hub.broadcast, clock=clock)
    hub.on_robot_overflow = lambda session_id, run_id: engine.on_robot_overflow(
        session_id, run_id
    )
    client = hub.register("reachy", kind="robot")

    run_id, _ = await engine.submit(Turn(text="tell me a long story", trigger="voice"))
    await engine.settle()

    rows = store.query("runs", where={"run_id": run_id}, order="id asc")
    assert rows[-1]["state"] == "ABORTED"  # overflow -> abort
    got = drain(client)
    assert got[-1]["type"] == "run_state" and got[-1]["state"] == "aborted"


async def test_overflow_latch_resets_across_runs(store, clock):
    """CARRIED from `test_backpressure.py::test_overflow_latch_resets_across_runs`.

    H5 (`hub.py:130-131`, verbatim): "so overflow fires exactly once PER RUN,
    not once per connection" -- a second run must re-abort, which it cannot do
    if the latch never resets.
    """
    hub = Hub(robot_queue_max=2)
    gateway = ScriptedGateway([TextDelta(text=f"chunk{i} ") for i in range(8)])
    engine = RunEngine(store=store, gateway=gateway, broadcast=hub.broadcast, clock=clock)
    hub.on_robot_overflow = lambda session_id, run_id: engine.on_robot_overflow(
        session_id, run_id
    )
    client = hub.register("reachy", kind="robot")

    run1, _ = await engine.submit(Turn(text="first long story please", trigger="voice"))
    await engine.settle()
    assert store.query("runs", where={"run_id": run1}, order="id asc")[-1]["state"] == "ABORTED"

    drain(client)  # drain so the 2nd run can stream
    gateway.script = [TextDelta(text=f"chunk{i} ") for i in range(8)]
    run2, _ = await engine.submit(Turn(text="second long story please", trigger="voice"))
    await engine.settle()
    assert (
        store.query("runs", where={"run_id": run2}, order="id asc")[-1]["state"] == "ABORTED"
    ), "would be FINAL if the latch never reset (H5)"


async def test_the_queue_bounds_are_the_recorded_ones():
    """CARRIED constants from `hub.py:20-21`
    (`docs/rules/brain-core.md`, "Found but unlisted"): robot 256, web 512."""
    assert ROBOT_QUEUE_MAX == 256
    assert WEB_QUEUE_MAX == 512


async def test_web_overflow_is_drop_and_count_not_an_abort():
    """CARRIED from `test_backpressure.py`'s hub rules (the web half of H4).

    `hub.py:21`, "drop-OK": a web client that overflows drops and counts; only
    a robot client's overflow aborts the run.
    """
    aborts: list[tuple[str, str | None]] = []
    hub = Hub(web_queue_max=2, on_robot_overflow=lambda s, r: aborts.append((s, r)))
    web = hub.register("reachy", kind="web")

    for seq in range(5):
        hub.broadcast("reachy", frames.assistant_delta("r1", seq, "x"))

    assert web.dropped == 3
    assert aborts == []
    assert len(web.queue) == 2


async def test_web_only_frames_never_reach_the_robot():
    """CARRIED rule from `hub.py:85-96` (`docs/rules/brain-core.md`, "Found but
    unlisted", "Web-only frames"): reasoning never goes to TTS."""
    hub = Hub()
    robot = hub.register("reachy", kind="robot")
    web = hub.register("reachy", kind="web")

    hub.broadcast_web("reachy", {"type": "inner_voice", "text": "thinking out loud"})

    assert drain(robot) == []
    assert [f["type"] for f in drain(web)] == ["inner_voice"]

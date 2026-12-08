"""The volume, end to end: contract 4.14, task 39 Part D.9.

RYAN, 2026-09-15: "the console doesn't change the volume of the robot."

He was right and the record already knew why. `POST /api/robot/volume`
validated a level and stored it and **sent no frame**
(`docs/contracts/console-api.md`, difference 1); body protocol v1 declared no
`volume` frame and v2, frozen from v1, kept it that way; and all three level
controls the robot actually has are dead ends (`docs/rules/body-audio.md`: the
old app's scales are read at MODULE IMPORT so changing one needs a restart, the
USB card's ALSA mixer is decorative, the daemon's PipeWire volume acts on an
empty graph). There had never been a working path.

WHAT THIS FILE IS FOR, AND WHAT IT IS NOT

  `tests/contract/test_body_protocol_v2.py` owns the frame (producer, consumer,
  seen-to-fail). `tests/body/test_shell_audio.py` owns the gain (the callback
  placement, the orthogonality assertion, the `audioop` seam). This file owns
  the JOIN: the console's real route, the brain's real `/robot` socket, the
  body's real consumer, and the real `AudioService` gain -- with nothing
  retyped between them, which is the shape `tests/rules/test_body_v2_server.py`
  established for `hello`.

  The one the brief names is `test_a_reconnecting_body_receives_the_level`. The
  rest are the conditions that make it true and the two ways it could be wrong
  quietly: a v1 body's push changing shape, and an empty store converging to
  something other than the number the console shows.
"""

from __future__ import annotations

import json
import pathlib
import threading
from typing import Any

import jsonschema
import pytest
from body.shell import audio as audiomod
from brain.body import BrainIdentity, ConvergeState, Hub, build_app, v2
from brain.console import EventBus, mount_console
from brain.row_keys import MOOD_STATE_KEY
from brain.store import Store
from fastapi import FastAPI
from fastapi.testclient import TestClient

from body import frames as body_frames

REPO = pathlib.Path(__file__).resolve().parents[2]
V2_SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
TOKEN = "console-token-for-the-tests"


class _Engine:
    async def submit(self, turn):  # pragma: no cover -- no turn is submitted here
        raise AssertionError("no turn is submitted in these tests")


def _robot_app(store: Store, hub: Hub, *, identity=None) -> FastAPI:
    return build_app(
        engine=_Engine(),
        hub=hub,
        converge=ConvergeState(store, clock=lambda: 1_000.0),
        debug_frames=True,  # every outbound frame validated against its schema
        health=lambda: {"status": "ok"},
        identity=identity,
    )


#: How long `_converge` waits for the push before calling it a failure.
CONVERGE_DEADLINE_S = 5.0


def _converge(store: Store, *, identity, expect: str = "volume") -> list[dict]:
    """Every frame the REAL socket queues at connect, in order, UNDER A CLOCK.

    NEVER A BARE BLOCKING `receive_json`. Results 34 records a contract test
    that "blocked forever rather than failing" on exactly that shape, and
    `docs/contracts/body-protocol-v2.md` section 9 forbids it -- and this
    helper had it for about an hour: the first mutation run of task 39 Part
    D.9's seen-to-fail block deleted the `volume` push, and instead of a red
    test in a second the run sat on `receive_json` until a 100 s `timeout`
    killed it. A test that hangs when the thing it checks is missing is not a
    check. So the read runs on a worker with a deadline and a missing frame is
    an assertion failure that NAMES what did arrive.
    """
    out: list[dict] = []
    done = threading.Event()

    with TestClient(_robot_app(store, Hub(), identity=identity)) as client:
        with client.websocket_connect("/robot") as ws:

            def read() -> None:
                try:
                    while True:
                        frame = ws.receive_json()
                        out.append(frame)
                        if frame["type"] == expect:
                            return
                except Exception:  # noqa: BLE001 -- the socket closing is fine
                    return
                finally:
                    done.set()

            worker = threading.Thread(target=read, name="converge-read", daemon=True)
            worker.start()
            arrived = done.wait(CONVERGE_DEADLINE_S)
    assert arrived, (
        f"no {expect!r} frame in {CONVERGE_DEADLINE_S}s; the push was "
        f"{[f['type'] for f in out]}"
    )
    return out


@pytest.fixture
def store(tmp_path) -> Store:
    """A temporary store. NEVER the live one (`~/.local/share/hexapod`)."""
    return Store.open(tmp_path / "hexapod.db")


def _console(store: Store, hub: Hub, tmp_path) -> Any:
    """The REAL console API, mounted with nothing else running.

    No engine, no systemd runner, no static bundle: the only route these tests
    call is `POST /api/robot/volume`, and mounting the real thing is the whole
    point -- a test that wrote `state.volume` by hand would be asserting its own
    copy of the route rather than the route.
    """
    app = FastAPI()
    static = tmp_path / "console"
    static.mkdir(exist_ok=True)
    (static / "index.html").write_text("<h1>not built here</h1>", encoding="utf-8")
    api = mount_console(
        app,
        store=store,
        hub=hub,
        bus=EventBus(),
        token=TOKEN,
        session_id="reachy",
        static_dir=static,
    )
    assert api is not None
    app.state.console = api
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


# ==========================================================================
# 1. THE ONE THE BRIEF NAMES: a reconnect receives the level
# ==========================================================================


def test_a_reconnecting_body_receives_the_level(store: Store, tmp_path) -> None:
    """Contract 2.1 step 5 and invariant 10, through both real halves.

    The failure this forbids: the console sets 30, the robot's Wi-Fi drops, the
    body reconnects and comes back at full scale in a quiet house -- with the
    console's slider still reading 30 and nothing to see anywhere. `volume` is
    absolute state for the same reason `mute` is.
    """
    identity = BrainIdentity(store)
    hub = Hub()
    console = _console(store, hub, tmp_path)
    assert console.post(
        "/api/robot/volume", headers=_auth(), json={"level": 30}
    ).status_code == 200

    # A NEW connection: nothing carries over from the one the console spoke to.
    push = _converge(store, identity=identity)
    assert [f["type"] for f in push] == ["hello", "mute", "beeps", "volume"]
    volume = push[-1]
    assert volume["level"] == 30
    jsonschema.Draft202012Validator(V2_SCHEMA).validate(volume)

    # ... and the body's real consumer, then the real gain, end at 30.
    state = body_frames.BodyState()
    for frame in push[1:]:
        assert body_frames.apply(state, frame) is True
    assert state.volume == 30

    service = audiomod.AudioService(
        audiomod.AudioConfig(voice_url="ws://127.0.0.1:1/v1/realtime"),
        _FrozenClock(),
        state,
        send_frame=lambda frame: True,
        backend_factory=lambda: None,
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no gateway in a test")),
    )
    assert service.gain.level == 100, "before the frame is handled, full scale"
    service.handle(volume)
    assert service.gain.level == 30
    assert service.gain.factor == pytest.approx(0.30)


class _FrozenClock:
    def mono(self) -> float:
        return 1000.0

    def uptime_s(self) -> float:
        return 1000.0


# ==========================================================================
# 2. The conditions that make it true
# ==========================================================================


def test_an_empty_store_converges_to_the_number_the_console_shows(
    store: Store,
) -> None:
    """A fresh box has no `state.volume` row, and must still push a level.

    70, because that is `robot.volume`'s catalogue default and therefore what
    the console's slider displays before anybody touches it. Not 100, which
    would be a robot louder than its own console says; not 0, which would be a
    robot that has silently lost its voice with `/status` reporting audio `ok`.
    """
    from brain.console import knobs as knobmod

    assert store.get("state", "volume") is None
    push = _converge(store, identity=BrainIdentity(store))
    assert push[-1] == {
        "type": "volume",
        "ts": push[-1]["ts"],
        "level": v2.DEFAULT_VOLUME_LEVEL,
    }
    spec = next(s for s in knobmod.CATALOGUE if s.name == "robot.volume")
    assert spec.value == v2.DEFAULT_VOLUME_LEVEL == 70


def test_a_corrupt_level_in_the_store_converges_to_the_default_not_to_silence(
    store: Store, caplog
) -> None:
    """The row is JSON a human could have edited, so it is read defensively.

    A body converging to 0 because a row said `"loud"` is a robot that cannot
    speak, with every health surface green. The fallback is the knob default
    and it says so in the journal.
    """
    converge = ConvergeState(store, clock=lambda: 1_000.0)
    # `None` is not in this list: the `state` table refuses a NULL `json`, so
    # "the row exists and holds nothing" is not a state this store can be in.
    # The ABSENT row is the other test above.
    for bad in ("loud", "40", 250, -1, {"level": 40}, 12.5, True):
        store.set("state", "volume", {"json": bad}, writer="test")
        frame = converge.volume_frame()
        assert frame["level"] == v2.DEFAULT_VOLUME_LEVEL, bad
        jsonschema.Draft202012Validator(V2_SCHEMA).validate(frame)
    store.set("state", "volume", {"json": 12}, writer="test")
    assert converge.volume_frame()["level"] == 12


def test_a_v1_connection_gets_no_volume_frame(store: Store) -> None:
    """THE WAY BACK, BYTE-IDENTICAL, and it is the reason `volume_frame` is
    not inside `ConvergeState.frames()`.

    A connection with no `hello` is a v1 connection (2.0), and v1 declares no
    `volume` frame. `tests/contract/test_body_protocol_v1.py` asserts that the
    deployed app's push is exactly `["mute", "beeps"]` on an empty store; this
    asserts the same thing here, beside the v2 push above, so the two are read
    together rather than in two files.
    """
    store.set("state", "volume", {"json": 30}, writer="test")
    with TestClient(_robot_app(store, Hub(), identity=None)) as client:
        with client.websocket_connect("/robot") as ws:
            push = [ws.receive_json() for _ in range(2)]
    assert [f["type"] for f in push] == ["mute", "beeps"]
    assert ConvergeState(store, clock=lambda: 1_000.0).frames() == [
        {"type": "mute", "muted": False},
        {"type": "beeps", "enabled": True},
    ]


def test_the_converge_order_names_volume_last(store: Store) -> None:
    """2.1's order, read off the constant the socket is written against.

    `mood` and `rest` are conditional, so the strongest available check is that
    the frames the socket really queues are a SUBSEQUENCE of the declared
    order -- with every conditional frame present, so the check is not trivially
    satisfied by an empty push.

    THE MOOD ROW. `docs/contracts/body-protocol-v2.md:274` makes step 1
    conditional on "enabled and the stored mood is younger than 35 minutes",
    so this test has to make it fire, and the row it writes is the row the
    MIND writes: key `brain.row_keys.MOOD_STATE_KEY` (`mind.mood`), stamped
    `updated_at`, tagged `suggested_emotion`, with the intensity inside the
    episode. Task 43 Part B.4 moved all four (`brain/body/server.py:230-258`);
    this fixture still held the pre-B.4 shape -- `state`/`mood`, `dominant`,
    `at`, a top-level `intensity` -- which `_mood_frame` cannot read, so the
    push had no `mood` in it and the order assertion was red. The same row,
    written the same way, is `tests/rules/test_body_mood_converge.py:36`.
    """
    store.set("state", MOOD_STATE_KEY, {"json": {
        "suggested_emotion": "curious",
        "episodes": {"curious": {"intensity": 0.6, "nuance": "", "at": 1_000.0}},
        "valence": 0.2, "arousal": 0.3,
        "updated_at": 1_000.0, "version": 1,
    }}, writer="test")
    store.set("state", "rest", {"json": {"depth": 0.4, "resting": False}}, writer="test")
    store.set("state", "volume", {"json": 55}, writer="test")
    push = _converge(store, identity=BrainIdentity(store), expect="antennas")
    assert [f["type"] for f in push] == ["hello", *v2.CONVERGE_ORDER]
    # Brief 536 put `sfx_levels` after it (2.1 step 6) and brief 894
    # `antennas` (step 7); `volume` stays step 5.
    assert v2.CONVERGE_ORDER[-3:-1] == ("volume", "sfx_levels")
    assert push[-3]["level"] == 55


# ==========================================================================
# 3. SEEN TO FAIL. Each assertion above, once, against input that breaks it.
# ==========================================================================


def test_seen_to_fail_a_converge_push_that_forgot_the_level(store: Store) -> None:
    """The bug this file exists to catch, written out and asserted to fail.

    A `ConvergeState` whose `volume_frame` was never called -- which is exactly
    what the code did before this part -- produces a push the body cannot learn
    a level from. The body then keeps `DEFAULT_VOLUME_LEVEL`, which is full
    scale, and the console's slider is decoration again.
    """
    store.set("state", "volume", {"json": 30}, writer="test")
    forgetful = ConvergeState(store, clock=lambda: 1_000.0).frames()
    assert "volume" not in {f["type"] for f in forgetful}
    state = body_frames.BodyState()
    for frame in forgetful:
        body_frames.apply(state, frame)
    assert state.volume == body_frames.DEFAULT_VOLUME_LEVEL == 100
    assert state.volume != 30, "this is the failure the real push prevents"


def test_seen_to_fail_a_level_the_body_never_applied(store: Store) -> None:
    """The other half: the frame arrives, `BodyState` records it, and the audio
    service is never told. The wire looks right and the robot is still loud.
    """
    state = body_frames.BodyState()
    body_frames.apply(state, v2.build_volume(30))
    assert state.volume == 30
    service = audiomod.AudioService(
        audiomod.AudioConfig(voice_url="ws://127.0.0.1:1/v1/realtime"),
        _FrozenClock(),
        state,
        send_frame=lambda frame: True,
        backend_factory=lambda: None,
        connect=lambda *a, **k: (_ for _ in ()).throw(OSError("no gateway in a test")),
    )
    assert service.gain.level == 100, "state alone changes no sample"
    assert service.gain.factor == 1.0
    # ... and `handle` is the line that closes the gap.
    service.handle({"type": "volume"})
    assert service.gain.level == 30

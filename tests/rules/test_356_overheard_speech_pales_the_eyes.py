"""BRIEF 356: overheard speech pales the eyes. `personality.md` 3.2, with 2.5.

Ryan, 2026-10-31: "when the robot is not in active conversation and speech
comes in as overheard, I'd like the robots eyes to be slightly paler - a half
shade between the current blue and white - and VERY SLIGHTLY dimmer".

THE FRAME THE BODY READS is `gaze` (contract 4.10): the brain's gaze relay
stamps `conversation` on every frame it pushes, from the addressing gate --
`true` OPEN or OPENING, `false` CLOSED, `null` when the gate is not enforcing.
The body holds it as ONE flag in the shell with THREE states, and only a FRESH
`false` pales the eyes; UNKNOWN fails open to `curious`.

Every eye assertion runs on the body's eyes harness with the scripted serial
(`tests/body/test_shell_eyes.py`'s `FakePort`): no serial write reaches real
hardware. Brain-side times derive from the ledger row this file seeds.
"""

from __future__ import annotations

import dataclasses
import logging
import time

import pytest
from body.shell import app as shellapp
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell import eyes as eyesmod
from body.shell.app import BodyShell
from brain.body import gaze_relay as relaymod
from brain.body import v2
from brain.body.gaze_relay import GazeRelay
from brain.body.hub import Hub
from brain.social import rows as social_rows
from brain.store import Store
from brain.turn import ManualClock, Turn
from brain.turn.gates import MODE_ENFORCE, MODE_OFF, MODE_SHADOW, GateConfig, GateStack
from mind.common import epoch

from body import frames as bframes
from tests.body.test_shell_eyes import FakePort, settle, started

#: Read off the modules rather than imported by name, so on the pre-356 tree
#: every test below COLLECTS and fails on its own assertion.
CONVERSATION_OPEN = getattr(shellapp, "CONVERSATION_OPEN", "open")
CONVERSATION_CLOSED = getattr(shellapp, "CONVERSATION_CLOSED", "closed")
CONVERSATION_UNKNOWN = getattr(shellapp, "CONVERSATION_UNKNOWN", "unknown")
CONVERSATION_STALE_S = getattr(shellapp, "CONVERSATION_STALE_S", 10.0)

SESSION = "reachy"
PALE = (128, 160, 213)
BASE_INTENSITY_LINE = "INTENSITY 0.87"
DIM_INTENSITY_LINE = "INTENSITY 0.783"


# ==========================================================================
# helpers
# ==========================================================================


class Mono:
    """A monotonic dial for the shell's clock."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


def gaze(conversation=..., *, ts: str | None = None) -> dict:
    """A legal target frame from the BRAIN's own builder, stamped or not."""
    stamp = ts or bframes.iso_ms()
    frame = v2.build_gaze_target(yaw_deg=1.0, pitch_deg=0.0, frame_ts=stamp,
                                 ttl_ms=400, ts=stamp, track_id=7)
    if conversation is not ...:
        frame["conversation"] = conversation
    return frame


def body(mono: Mono | None = None) -> BodyShell:
    cfg = configmod.Config(brain_url="", motion_enabled=False, eyes_enabled=True,
                           audio_enabled=False, tick_s=0.01)
    clock = clockmod.Clock(mono=mono or Mono())
    return BodyShell(cfg, clock=clock, install_logging=False)


def queued(app: BodyShell) -> list:
    """Drain the (unstarted) controller's queue: what the shell asked for."""
    out = []
    while not app.eyes._q.empty():  # noqa: SLF001
        out.append(app.eyes._q.get_nowait())  # noqa: SLF001
    return out


def listening_shell(mono: Mono | None = None) -> BodyShell:
    app = body(mono)
    app.eyes._accepting = True  # noqa: SLF001 -- the controller is not started
    return app


def intensity_lines(port: FakePort) -> list[str]:
    return [ln for ln in port.snapshot() if ln.startswith("INTENSITY ")]


def wait_for(predicate, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


# ==========================================================================
# 1. the shade, on the scripted serial
# ==========================================================================


def test_the_overheard_shade_is_the_midpoint_and_ninety_percent_of_base() -> None:
    assert eyesmod.overheard_rgb_default(eyesmod.IDLE_RGB) == PALE
    eyes = eyesmod.EyesController(open_port=lambda *a: None, find_port=lambda: None)
    shade = eyes.snapshot()["overheard"]
    assert shade["rgb"] == list(PALE)
    assert shade["intensity_scale"] == 0.9
    assert shade["base_intensity"] == 0.87
    assert shade["intensity"] == 0.783
    assert eyes.snapshot()["counts"]["overheard"] == 0


def test_an_overheard_start_writes_the_shade_and_the_end_restores_both() -> None:
    port = FakePort()
    eyes = started(port, wake_on_start=False, fade_in_s=0.6)
    settle(eyes)
    assert intensity_lines(port) == [BASE_INTENSITY_LINE]
    port.clear()

    eyes.overheard()
    settle(eyes)
    assert port.snapshot() == ["CFG COLOR_TAU 0.2", "RGB 128 160 213", DIM_INTENSITY_LINE]
    assert eyes.counts["overheard"] == 1
    assert eyes.snapshot()["overheard"]["showing"] is True

    port.clear()
    eyes.end_overheard()
    settle(eyes)
    assert port.last_rgb() == eyesmod.IDLE_RGB
    assert intensity_lines(port) == [BASE_INTENSITY_LINE], "the INTENSITY came back"
    assert eyes.snapshot()["overheard"]["showing"] is False
    eyes.stop()


def test_the_decay_restores_the_base_intensity_too() -> None:
    port = FakePort()
    eyes = started(port, wake_on_start=False, fade_in_s=0.0, hold_s=0.0)
    settle(eyes)
    port.clear()
    eyes.overheard()
    assert wait_for(lambda: BASE_INTENSITY_LINE in port.snapshot()), port.snapshot()
    assert port.last_rgb() == eyesmod.IDLE_RGB
    eyes.stop()


def test_any_other_eye_change_after_the_shade_runs_at_base_intensity() -> None:
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    settle(eyes)
    eyes.overheard()
    settle(eyes)
    port.clear()
    eyes.express("angry")
    settle(eyes)
    assert port.snapshot() == [BASE_INTENSITY_LINE, "RGB 255 0 0"]
    eyes.stop()


def test_neutral_alone_writes_nothing_still() -> None:
    """`express("neutral")` is what the end of listening sent before 356 and
    it still writes nothing: an unknown emotion touches neither colour nor
    INTENSITY. The restore is `end_overheard`'s."""
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    settle(eyes)
    eyes.overheard()
    settle(eyes)
    port.clear()
    eyes.express("neutral")
    settle(eyes)
    assert port.snapshot() == []
    eyes.stop()


def test_asleep_or_surfaced_there_is_no_overheard_cue() -> None:
    port = FakePort()
    eyes = started(port, wake_on_start=False)
    eyes.set_rest(1.0, True, None)
    settle(eyes)
    port.clear()
    eyes.overheard()
    settle(eyes)
    assert port.snapshot() == []
    eyes.set_rest(1.0, True, "surface")
    settle(eyes)
    port.clear()
    eyes.overheard()
    settle(eyes)
    assert port.snapshot() == []
    assert eyes.counts["overheard"] == 0
    eyes.stop()


# ==========================================================================
# 2. the env, read once, and a bad value falls back with ONE line
# ==========================================================================


def test_the_env_values_are_read_through_the_body_config() -> None:
    cfg = configmod.load({"BODY_EYES_OVERHEARD_RGB": "10,20,30",
                          "BODY_EYES_OVERHEARD_INTENSITY_SCALE": "0.5"},
                         env_file="/nonexistent")
    assert cfg.eyes_overheard_rgb == "10,20,30"
    assert cfg.eyes_overheard_intensity_scale == "0.5"
    app = BodyShell(dataclasses.replace(cfg, brain_url="", motion_enabled=False,
                                        audio_enabled=False),
                    install_logging=False)
    shade = app.eyes.snapshot()["overheard"]
    assert shade["rgb"] == [10, 20, 30]
    assert shade["intensity"] == round(0.87 * 0.5, 3)
    assert shade["faults"] == []


@pytest.mark.parametrize("rgb, scale, bad", [
    ("blue", None, 1), ("1,2", None, 1), ("0,0,300", None, 1),
    (None, "dim", 1), (None, "0", 1), (None, "1.5", 1), (None, "nan", 1),
    ("x", "y", 2),
])
def test_a_bad_value_falls_back_to_the_default_with_one_line(caplog, rgb, scale, bad):
    caplog.set_level(logging.WARNING, logger="body.shell.eyes")
    eyes = eyesmod.EyesController(open_port=lambda *a: None, find_port=lambda: None,
                                  overheard_rgb=rgb, overheard_intensity_scale=scale)
    shade = eyes.snapshot()["overheard"]
    assert shade["rgb"] == list(PALE)
    assert shade["intensity_scale"] == 0.9
    lines = [r for r in caplog.records if "overheard" in r.getMessage()]
    assert len(lines) == bad, [r.getMessage() for r in lines]
    assert len(shade["faults"]) == bad


# ==========================================================================
# 3. the body's boundary: only an exact boolean is a boolean
# ==========================================================================


@pytest.mark.parametrize("value, verdict", [
    (True, ("ok", True)), (False, ("ok", False)), (None, ("ok", None)),
    (0, ("refused", None)), (1, ("refused", None)), ("false", ("refused", None)),
    ([], ("refused", None)),
])
def test_the_conversation_field_is_validated_at_the_body_boundary(value, verdict):
    assert bframes.conversation_value(gaze(value)) == verdict


def test_absent_or_on_another_frame_changes_nothing():
    assert bframes.conversation_value(gaze()) == ("absent", None)
    assert bframes.conversation_value({"type": "rest", "conversation": False}) == (
        "absent", None)


# ==========================================================================
# 4. the shell: three states, staleness, resets, and the cue it chooses
# ==========================================================================


def test_closed_pales_open_and_unknown_light_curious() -> None:
    app = listening_shell()
    app._on_listening(True)  # noqa: SLF001 -- no stamp yet: UNKNOWN
    assert queued(app) == [("emotion", "curious")]
    app._on_listening(False)  # noqa: SLF001
    assert queued(app) == [("emotion", "neutral")], "the end is unchanged"

    app._on_brain_frame(gaze(True))  # noqa: SLF001
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("emotion", "curious")]
    app._on_listening(False)  # noqa: SLF001
    queued(app)

    app._on_brain_frame(gaze(False))  # noqa: SLF001
    assert app.conversation.read(app.clock.mono()) == CONVERSATION_CLOSED
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("overheard", None)]
    app._on_listening(False)  # noqa: SLF001
    assert queued(app) == [("overheard_end", None), ("emotion", "neutral")]


@pytest.mark.parametrize("stamp", [None, 0, "false"])
def test_null_or_a_malformed_stamp_reads_unknown(stamp) -> None:
    app = listening_shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    app._on_brain_frame(gaze(stamp))  # noqa: SLF001
    assert app.conversation.read(app.clock.mono()) == CONVERSATION_UNKNOWN
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("emotion", "curious")]


def test_a_stale_closed_reads_unknown() -> None:
    mono = Mono()
    app = listening_shell(mono)
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    mono.now += CONVERSATION_STALE_S - 0.01
    assert app.conversation.read(mono()) == CONVERSATION_CLOSED
    mono.now += 0.02
    assert app.conversation.read(mono()) == CONVERSATION_UNKNOWN
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("emotion", "curious")]


@pytest.mark.parametrize("event", ["link_up", "link_down", "hello"])
def test_a_restart_or_a_reconnect_forgets_closed(event) -> None:
    """A CLOSED from before a brain restart must not pale the eyes while he is
    talking to the new one: the socket edge and the `hello` both reset."""
    app = listening_shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    if event == "link_up":
        app._on_link_up()  # noqa: SLF001
    elif event == "link_down":
        app._on_link_down()  # noqa: SLF001
    else:
        app._on_brain_frame({"type": "hello", "protocol": bframes.PROTOCOL})  # noqa: SLF001
    assert app.conversation.read(app.clock.mono()) == CONVERSATION_UNKNOWN
    assert app.conversation.last_reset == event
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("emotion", "curious")]


def test_open_arriving_mid_utterance_eases_the_shade_to_curious() -> None:
    app = listening_shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    app._on_listening(True)  # noqa: SLF001
    assert queued(app) == [("overheard", None)]
    app._on_brain_frame(gaze(True))  # noqa: SLF001
    assert app.conversation.read(app.clock.mono()) == CONVERSATION_OPEN
    assert queued(app) == [("emotion", "curious")]
    assert app.listening_cue == "curious"
    assert app.overheard_eased == 1
    app._on_listening(False)  # noqa: SLF001
    assert queued(app) == [("emotion", "neutral")], "the curious end, unchanged"


def test_end_to_end_on_the_scripted_serial_the_intensity_comes_back() -> None:
    app = body()
    port = FakePort()
    app.eyes = started(port, wake_on_start=False)
    settle(app.eyes)
    port.clear()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    app._on_listening(True)  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == PALE
    assert intensity_lines(port) == [DIM_INTENSITY_LINE]
    app._on_listening(False)  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == eyesmod.IDLE_RGB
    assert intensity_lines(port)[-1] == BASE_INTENSITY_LINE
    app.eyes.stop()


def test_the_status_detail_carries_the_shade_the_flag_and_the_count() -> None:
    app = listening_shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    detail = app.eyes_detail()
    assert detail["overheard"]["rgb"] == list(PALE)
    assert detail["overheard"]["intensity"] == 0.783
    assert detail["counts"]["overheard"] == 0
    assert detail["conversation"]["state"] == CONVERSATION_CLOSED
    assert detail["conversation"]["stale_s"] == CONVERSATION_STALE_S
    assert "conversation" in app.snapshot()["eyes"]


# ==========================================================================
# 5. the brain: the bit, and the stamp on every gaze frame
# ==========================================================================


@pytest.mark.parametrize("read, expect", [
    (lambda: True, True), (lambda: False, False), (lambda: None, None),
    (lambda: 1, None), (lambda: "closed", None), (lambda: 1 / 0, None),
])
def test_the_stamp_carries_only_true_false_or_null(read, expect):
    frame = gaze()
    out = relaymod.stamp_conversation(frame, read)
    assert out["conversation"] is expect
    assert "conversation" not in frame, "the document's frame is not mutated"


def test_the_relay_stamps_every_frame_it_pushes_when_bound():
    hub = Hub()
    client = hub.register(SESSION, "robot")
    state = {"open": False}
    relay = GazeRelay(hub, session_id=SESSION, path="/nonexistent/gaze.json",
                      conversation=lambda: state["open"])
    relay._push(gaze(), 0.0)  # noqa: SLF001
    state["open"] = True
    relay._push(v2.build_gaze_release(), 0.0)  # noqa: SLF001
    sent = list(client.queue)
    assert [f["conversation"] for f in sent] == [False, True]
    assert relay.snapshot()["conversation"] == {"bound": True, "stamped": 2, "last": True}
    for frame in sent:
        assert bframes.conversation_value(frame)[0] == "ok"


def test_an_unbound_relay_pushes_frames_unchanged():
    hub = Hub()
    client = hub.register(SESSION, "robot")
    relay = GazeRelay(hub, session_id=SESSION, path="/nonexistent/gaze.json")
    frame = gaze()
    relay._push(frame, 0.0)  # noqa: SLF001
    assert list(client.queue) == [frame]
    assert relay.snapshot()["conversation"]["bound"] is False


@pytest.fixture
def store(tmp_path):
    """A real store, NOT named `hexapod.db`: gx10-2 must never have one."""
    with Store.open(tmp_path / "bench-356.db") as handle:
        yield handle


def stack_for(store, mode: str) -> GateStack:
    store.append("ledger", {"source": "perception", "json": {"event": "seed-356"}},
                 writer="perception.room")
    at = epoch(store.query("ledger", order="id desc", limit=1)[0]["ts"])
    store.set("state", "room_now",
              {"json": {"ts": at, "people": ["id:Ryan"], "n_present": 1}},
              writer="perception.room")
    cfg = dataclasses.replace(GateConfig(), presence_mode=MODE_OFF, rest_mode=MODE_OFF,
                              floor_mode=MODE_OFF, addressing_mode=mode)
    return GateStack(config=cfg, store=store, clock=ManualClock(at),
                     wall_clock=lambda: at)


@pytest.mark.asyncio
async def test_a_voice_open_by_name_with_a_diarizer_who_reads_open(store):
    """Measured live 2026-11-01: `closed -> open` reason `name`, `who:
    "speaker_1"`. The bit tracks the STATE, not a named person."""
    stack = stack_for(store, MODE_ENFORCE)
    assert stack.conversation_open() is False
    await stack.decide(Turn(text="here robot", trigger="voice", speaker="speaker_1"))
    assert stack.addressing.state == social_rows.ADDRESSING_OPEN
    assert stack.addressing.who == "speaker_1"
    assert stack.conversation_open() is True


def test_opening_reads_open(store):
    stack = stack_for(store, MODE_ENFORCE)
    stack.addressing = dataclasses.replace(stack.addressing,
                                           state=social_rows.ADDRESSING_OPENING)
    assert stack.conversation_open() is True


@pytest.mark.parametrize("mode", [MODE_SHADOW, MODE_OFF])
def test_a_gate_that_is_not_enforcing_cannot_say(store, mode):
    """Closed speech is ANSWERED in shadow or off, so it is not overheard:
    null, the body's UNKNOWN, `curious`."""
    assert stack_for(store, mode).conversation_open() is None


def test_the_brain_binds_the_bit_into_its_relay():
    """The relay is built in `Brain.start` with `conversation=` the brain's
    own reader, which reads the LIVE gate stack each push."""
    import ast
    import inspect
    import textwrap

    from brain.app import Brain, Config

    brain = Brain(Config())
    saved = brain.gates
    brain.gates = None
    assert brain._conversation_open() is None  # noqa: SLF001

    class Gates:
        def conversation_open(self):
            return False

    brain.gates = Gates()
    assert brain._conversation_open() is False  # noqa: SLF001
    brain.gates = saved

    tree = ast.parse(textwrap.dedent(inspect.getsource(Brain.start)))
    bound = [kw for node in ast.walk(tree) if isinstance(node, ast.Call)
             and getattr(node.func, "id", None) == "GazeRelay"
             for kw in node.keywords if kw.arg == "conversation"]
    assert len(bound) == 1
    assert ast.unparse(bound[0].value) == "self._conversation_open"

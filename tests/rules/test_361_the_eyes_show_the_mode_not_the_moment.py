"""BRIEF 361: the eyes show the mode, not the moment. `personality.md` 3.2, with 2.5.

Ryan, decision 140: "I don't want the eyes to go pale ON overheard speech, I
want the eyes to remain pale while it is in the mode that overhears speech
versus reacting to it. When it switches back to a active listening state, the
eyes become the default blue. When it stops actively listening, back to pale".

356 made the overheard shade a LISTENING CUE; 361 makes it the RESTING colour
of the CLOSED mode. The change happens on the conversation flag's EDGE (the
brain stamps the flag on every gaze frame, many a second), eased with the
decay every return to rest uses. Staleness HOLDS the mode (the stamps ride
gaze frames, which stop whenever no face is tracked); a reconnect, a `hello`
or a null stamp forgets it and rests at the idle blue, 356's fail-open.

Every eye assertion runs on the body's eyes harness with the scripted serial
(`tests/body/test_shell_eyes.py`'s `FakePort`): no write reaches hardware.
The shell's clock is a dial; no wall date appears anywhere here.
"""

from __future__ import annotations

import time

import pytest
from body.shell import app as shellapp
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell import eyes as eyesmod
from body.shell.app import BodyShell
from brain.body import v2

from body import frames as bframes
from tests.body.test_shell_eyes import FakePort, settle, started

#: Read off the modules rather than imported by name, so on the pre-361 tree
#: every test below COLLECTS and fails on its own assertion.
STALE_S = getattr(shellapp, "CONVERSATION_STALE_S", 10.0)
CONVERSATION_UNKNOWN = getattr(shellapp, "CONVERSATION_UNKNOWN", "unknown")

PALE = (128, 160, 213)
IDLE = eyesmod.IDLE_RGB
BASE_LINE = "INTENSITY 0.87"
DIM_LINE = "INTENSITY 0.783"


class Mono:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now


def gaze(conversation=...) -> dict:
    """A legal target frame from the BRAIN's own builder, stamped or not."""
    stamp = bframes.iso_ms()
    frame = v2.build_gaze_target(yaw_deg=1.0, pitch_deg=0.0, frame_ts=stamp,
                                 ttl_ms=400, ts=stamp, track_id=7)
    if conversation is not ...:
        frame["conversation"] = conversation
    return frame


def shell(mono: Mono | None = None, **eyes_kwargs) -> tuple[BodyShell, FakePort]:
    """A shell whose eyes are a STARTED controller over the scripted serial,
    settled after its configure, with the port cleared."""
    cfg = configmod.Config(brain_url="", motion_enabled=False, eyes_enabled=True,
                           audio_enabled=False, tick_s=0.01)
    app = BodyShell(cfg, clock=clockmod.Clock(mono=mono or Mono()), install_logging=False)
    port = FakePort()
    eyes_kwargs.setdefault("wake_on_start", False)
    app.eyes = started(port, **eyes_kwargs)
    settle(app.eyes)
    port.clear()
    return app, port


def decay_tau_line(eyes: eyesmod.EyesController) -> str:
    """The `COLOR_TAU` every return to rest uses (`neutral`'s decay)."""
    return f"CFG COLOR_TAU {eyes._tau_out:g}"  # noqa: SLF001


def wait_for(predicate, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


@pytest.fixture
def closed_shell():
    app, port = shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    settle(app.eyes)
    port.clear()
    yield app, port
    app.eyes.stop()


# ==========================================================================
# 1. the mode is the resting colour, with nobody speaking
# ==========================================================================


def test_closed_eases_to_the_pale_rest_and_open_eases_back_to_blue() -> None:
    app, port = shell()
    app._on_brain_frame(gaze(False))  # noqa: SLF001 -- nobody is speaking
    settle(app.eyes)
    assert port.snapshot() == [decay_tau_line(app.eyes), "RGB 128 160 213", DIM_LINE]
    port.clear()
    app._on_brain_frame(gaze(True))  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    assert [ln for ln in port.snapshot() if ln.startswith("INTENSITY")] == [BASE_LINE], (
        "the INTENSITY returns to base when the mode goes OPEN")
    assert app.listening is False
    app.eyes.stop()


def test_a_repeated_stamp_writes_nothing_edge_not_level(closed_shell) -> None:
    app, port = closed_shell
    for _ in range(50):
        app._on_brain_frame(gaze(False))  # noqa: SLF001
    assert app.eyes._q.qsize() == 0, "a repeated mode queues nothing"  # noqa: SLF001
    settle(app.eyes)
    assert port.snapshot() == [], "no serial line per frame"
    assert app.conversation.notes == 51
    for _ in range(50):
        app._on_brain_frame(gaze(True))  # noqa: SLF001
    settle(app.eyes)
    assert len(port.rgb_commands()) == 1, port.snapshot()


def test_the_counter_counts_edges_into_closed_not_frames() -> None:
    app, port = shell()
    for value in (False, False, False, True, True, False, False):
        app._on_brain_frame(gaze(value))  # noqa: SLF001
    settle(app.eyes)
    counts = app.eyes.snapshot()["counts"]
    assert counts["overhearing_entered"] == 2
    assert "overheard" not in counts, "renamed so the old meaning cannot be misread"
    app.eyes.stop()


# ==========================================================================
# 2. unknown: a restart forgets, staleness holds
# ==========================================================================


@pytest.mark.parametrize("event", ["link_down", "link_up", "hello", "null"])
def test_unknown_after_a_restart_or_a_null_stamp_rests_at_idle(closed_shell, event) -> None:
    app, port = closed_shell
    if event == "link_down":
        app._on_link_down()  # noqa: SLF001
    elif event == "link_up":
        app._on_link_up()  # noqa: SLF001
    elif event == "hello":
        app._on_brain_frame({"type": "hello", "protocol": bframes.PROTOCOL})  # noqa: SLF001
    else:
        app._on_brain_frame(gaze(None))  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    assert port.snapshot()[-1] == BASE_LINE
    assert app.eyes.snapshot()["resting"] == "unknown"


def test_a_stale_flag_holds_the_pale_rest_and_writes_nothing() -> None:
    """THE CHOICE 361 MADE: a stale flag is a reading, not a mode change. The
    eyes do not blink blue when the gaze frames pause, and the listening cue
    follows the held mode."""
    mono = Mono()
    app, port = shell(mono)
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    settle(app.eyes)
    port.clear()
    mono.now += STALE_S * 3
    assert app.conversation.read(mono()) == CONVERSATION_UNKNOWN
    app._on_listening(True)  # noqa: SLF001
    settle(app.eyes)
    assert port.snapshot() == []
    detail = app.eyes_detail()
    assert detail["resting"] == "overheard"
    assert detail["conversation"]["state"] == CONVERSATION_UNKNOWN
    assert detail["conversation"]["resting"] == "overheard"
    app.eyes.stop()


# ==========================================================================
# 3. the listening cue no longer carries the shade
# ==========================================================================


def test_listening_in_the_overhearing_mode_writes_no_colour(closed_shell) -> None:
    app, port = closed_shell
    app._on_listening(True)  # noqa: SLF001
    assert [k for k, _ in list(app.eyes._q.queue)] == []  # noqa: SLF001
    settle(app.eyes)
    app._on_listening(False)  # noqa: SLF001
    settle(app.eyes)
    assert port.snapshot() == [], "overheard speech is not reacted to"
    assert app.eyes.snapshot()["counts"]["overhearing_entered"] == 1


def test_listening_while_open_lights_curious_and_restores_to_idle() -> None:
    """From the pale rest: OPEN turns the eyes blue, THEN his speech lights
    `curious`, and its revert lands on the blue, not the shade."""
    app, port = shell(fade_in_s=0.0, hold_s=0.0)
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == PALE
    app._on_brain_frame(gaze(True))  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == IDLE
    port.clear()
    app._on_listening(True)  # noqa: SLF001
    settle(app.eyes)
    assert port.rgb_commands()[0] == "RGB 0 210 230"
    assert wait_for(lambda: port.last_rgb() == IDLE), port.snapshot()
    assert DIM_LINE not in port.snapshot()
    app.eyes.stop()


def test_a_curious_cue_over_the_pale_rest_returns_to_the_pale_rest() -> None:
    app, port = shell(fade_in_s=0.0, hold_s=0.0)
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    settle(app.eyes)
    port.clear()
    app.eyes.express("curious")
    assert wait_for(lambda: port.snapshot()[-1:] == [DIM_LINE]), port.snapshot()
    lines = port.snapshot()
    assert lines[0] == BASE_LINE, "the cue plays at the base INTENSITY"
    assert port.rgb_commands() == ["RGB 0 210 230", "RGB 128 160 213"]
    app.eyes.stop()


def test_open_arriving_mid_utterance_turns_the_eyes_blue_then_curious(closed_shell) -> None:
    app, port = closed_shell
    app._on_listening(True)  # noqa: SLF001
    app._on_brain_frame(gaze(True))  # noqa: SLF001
    settle(app.eyes)
    assert port.rgb_commands() == ["RGB 0 65 170", "RGB 0 210 230"]
    assert app.listening_cue == "curious"
    assert app.overheard_eased == 1


# ==========================================================================
# 4. the rules that outrank an eye colour return to the MODE's colour
# ==========================================================================


def test_waking_from_sleep_returns_to_the_modes_colour(closed_shell) -> None:
    app, port = closed_shell
    app.eyes.set_rest(1.0, True, None)
    settle(app.eyes)
    assert port.last_rgb() == (0, 0, 0)
    app._on_brain_frame(gaze(True))  # noqa: SLF001 -- a mode change while asleep
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    settle(app.eyes)
    assert port.last_rgb() == (0, 0, 0), "asleep shows its own state"
    port.clear()
    app.eyes.set_rest(0.0, False, "wake")
    settle(app.eyes)
    assert port.last_rgb() == PALE, "not a hard-coded blue"
    assert port.snapshot()[-1] == DIM_LINE


# ==========================================================================
# 5. what a read sees agrees with his eye
# ==========================================================================


def test_the_snapshot_and_the_health_detail_carry_resting() -> None:
    app, port = shell()
    assert app.eyes.snapshot()["resting"] == "unknown"
    app._on_brain_frame(gaze(False))  # noqa: SLF001
    assert app.eyes.snapshot()["resting"] == "overheard"
    assert app.snapshot()["eyes"]["resting"] == "overheard"
    app._on_brain_frame(gaze(True))  # noqa: SLF001
    assert app.eyes_detail()["resting"] == "idle"
    assert "showing" not in app.eyes_detail()["overheard"]
    app.eyes.stop()

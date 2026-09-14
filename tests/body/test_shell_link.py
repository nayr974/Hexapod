"""The backoff, the refusal that must not reset it, and the app that stays up.

Contract 2.4 in three claims, each with its own test:

  * 250 ms doubling to a 5 s cap, reset on success;
  * a close within `AUTH_FAIL_WINDOW_S` of the handshake, or a 4401, is a
    REFUSAL and does not reset -- `/robot` accepts the socket and then closes
    it, so a body that reset on a successful handshake would reconnect once a
    second for ever (`bench/10/partB/00-token-carriers.md` section 4b);
  * the body comes up with no brain and stays up, which is the one measured
    fault of 6.6 and is fatal rather than annoying because an app that exits
    is not restarted (results 37 B.1.5).
"""

from __future__ import annotations

import json
import pathlib
import threading

import jsonschema
import pytest
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell.link import BrainLink, StatusReporter

from body import frames

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (REPO / "docs" / "contracts" / "body-protocol-v2.schema.json").read_text("utf-8")
)
ROOT = jsonschema.Draft202012Validator(SCHEMA)
DEFS = SCHEMA["$defs"]

#: The schedule, transcribed from contract 2.4 rather than computed, so that
#: a change to `next_backoff_s` has to be made twice to go unnoticed.
SCHEDULE = [0.25, 0.5, 1.0, 2.0, 4.0, 5.0, 5.0, 5.0]


def test_the_schedule_is_250ms_doubling_to_a_5s_cap() -> None:
    delays, previous = [], None
    for _ in range(len(SCHEDULE)):
        previous = frames.next_backoff_s(previous)
        delays.append(previous)
    assert delays == SCHEDULE
    assert frames.BACKOFF_MIN_S == 0.25
    assert frames.BACKOFF_MAX_S == 5.0


def test_success_resets_it_and_a_refusal_does_not() -> None:
    assert frames.next_backoff_s(None) == 0.25          # after a success
    assert frames.next_backoff_s(4.0) == 5.0            # after a failure
    # 4401 is a refusal however long the socket lived; so is a close inside
    # the window however it was coded.
    assert frames.is_refusal(4401, 3600.0) is True
    assert frames.is_refusal(None, 0.5) is True
    assert frames.is_refusal(1012, 30.0) is False
    assert frames.is_refusal(1000, frames.AUTH_FAIL_WINDOW_S + 0.1) is False


class Recorder:
    """A sleep that records and stops the loop after `stop_after` delays."""

    def __init__(self, link_holder, stop_after: int) -> None:
        self.holder = link_holder
        self.stop_after = stop_after
        self.delays: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)
        if len(self.delays) >= self.stop_after:
            self.holder[0].stop()


def make_link(connect, *, stop_after=8, brain_id=None, hello_timeout=5.0):
    cfg = configmod.Config(
        brain_url="ws://127.0.0.1:1/robot",
        token="x" * 43,
        brain_id=brain_id,
        hello_timeout_s=hello_timeout,
        tick_s=0.01,
    )
    holder: list[BrainLink] = []
    recorder = Recorder(holder, stop_after)
    link = BrainLink(
        cfg, clockmod.Clock(), connect=connect, sleep=recorder
    )
    holder.append(link)
    return link, recorder


def test_a_brain_that_is_down_backs_off_exactly_on_the_schedule() -> None:
    def refuse(url, headers=None, timeout=None):
        raise ConnectionRefusedError("[Errno 111] Connection refused")

    link, recorder = make_link(refuse, stop_after=len(SCHEDULE))
    link.run()  # in this thread: the loop is the test
    assert recorder.delays == SCHEDULE
    assert link.stats.attempts == len(SCHEDULE)
    assert link.stats.connects == 0
    assert link.connected is False
    assert "Connection refused" in (link.stats.last_error or "")


def test_the_token_is_offered_in_the_header_the_brain_reads_first() -> None:
    seen: list[dict] = []

    def refuse(url, headers=None, timeout=None):
        seen.append(headers or {})
        raise ConnectionRefusedError("no")

    link, _ = make_link(refuse, stop_after=1)
    link.run()
    assert seen[0]["Authorization"].startswith("Bearer ")
    # And never in the url, which is the carrier the log masker has to chase.
    assert "token" not in link.cfg.brain_url


class FakeSocket:
    """A `wsclient.WebSocket` stand-in driven by a scripted list of events."""

    def __init__(self, script) -> None:
        self.script = list(script)
        self.sent: list[str] = []
        self.closed = False

    def recv(self) -> str:
        if not self.script:
            raise AssertionError("script exhausted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def send_text(self, text: str) -> None:
        self.sent.append(text)

    def close(self, code: int = 1000) -> None:
        self.closed = True


def test_a_4401_after_a_successful_handshake_does_not_reset_the_backoff() -> None:
    """The hazard contract 2.4 names by name."""
    from body.shell import wsclient

    def connect(url, headers=None, timeout=None):
        return FakeSocket([wsclient.WebSocketClosed(4401, "unauthorized")])

    link, recorder = make_link(connect, stop_after=4)
    link.run()
    assert recorder.delays == [0.25, 0.5, 1.0, 2.0]   # doubling, not 0.25 forever
    assert link.stats.connects == 4
    assert link.stats.refusals == 4


def test_a_session_that_lived_resets_the_backoff() -> None:
    """Seen to fail the other way: the same shape with a NON-refusal close.

    The two tests differ only in the close code and the session's length, and
    they must differ in the delays. If `is_refusal` were ignored, both would
    read [0.25, 0.25, ...]; if it were always true, both would double.
    """
    from body.shell import wsclient

    ticks = iter([0.0] + [10.0 * i for i in range(1, 40)])
    clock = clockmod.Clock(mono=lambda: next(ticks), wall=lambda: 1_789_298_174.0)

    def connect(url, headers=None, timeout=None):
        return FakeSocket([wsclient.WebSocketClosed(1012, "service restart")])

    cfg = configmod.Config(brain_url="ws://127.0.0.1:1/robot", tick_s=0.01)
    holder: list[BrainLink] = []
    recorder = Recorder(holder, 4)
    link = BrainLink(cfg, clock, connect=connect, sleep=recorder)
    holder.append(link)
    link.run()
    assert recorder.delays == [0.25, 0.25, 0.25, 0.25]
    assert link.stats.refusals == 0
    assert link.stats.reconnects == 3


def test_hello_is_verified_and_a_wrong_brain_id_closes_without_sending() -> None:
    """Contract 2.0 and invariant 15: the task 09 rollback's missing half."""
    from body.shell import wsclient

    sockets: list[FakeSocket] = []

    def connect(url, headers=None, timeout=None):
        sock = FakeSocket(
            [
                json.dumps(
                    {
                        "type": "hello",
                        "ts": "2026-09-14T03:12:00.004Z",
                        "protocol": "body/2",
                        "brain_id": "some-other-brain",
                        "instance_id": "b41f0c2e9a77",
                        "session_id": "reachy",
                    }
                ),
                wsclient.WebSocketClosed(1000, "never reached"),
            ]
        )
        sockets.append(sock)
        return sock

    link, recorder = make_link(connect, stop_after=2, brain_id="hexapod-gx10-1")
    link.run()
    assert link.stats.identity_refusals == 2
    assert sockets[0].sent == []               # sends no frame (2.0)
    assert sockets[0].closed is True
    assert recorder.delays == [0.25, 0.5]      # backs off as if it had failed
    assert link.brain_identity["brain_id"] == "some-other-brain"


def test_the_right_brain_id_is_accepted_and_the_body_then_speaks() -> None:
    from body.shell import wsclient

    hello = json.dumps(
        {
            "type": "hello",
            "ts": "2026-09-14T03:12:00.004Z",
            "protocol": "body/2",
            "brain_id": "hexapod-gx10-1",
            "instance_id": "b41f0c2e9a77",
            "session_id": "reachy",
        }
    )
    sockets: list[FakeSocket] = []

    def connect(url, headers=None, timeout=None):
        sock = FakeSocket([hello, wsclient.WebSocketClosed(1012, "bye")])
        sockets.append(sock)
        return sock

    link, _ = make_link(connect, stop_after=1, brain_id="hexapod-gx10-1")
    link.run()
    assert link.stats.identity_refusals == 0
    assert link.stats.hello_seen == 1
    assert link.state.brain_id == "hexapod-gx10-1"


def test_a_brain_that_sends_no_hello_is_logged_and_not_refused() -> None:
    """The deployed brain is v1 and sends no `hello` (results 37 A.6).

    A body that blocked on it would never connect to today's brain, which is
    the brain this measurement window runs against.
    """
    from body.shell import wsclient

    ticks = iter([0.0, 0.0, 9.0, 9.0, 9.0, 9.0, 9.0, 9.0, 9.0, 9.0])
    clock = clockmod.Clock(mono=lambda: next(ticks, 9.0), wall=lambda: 1_789_298_174.0)
    mute = json.dumps({"type": "mute", "ts": "2026-09-14T03:12:00.004Z", "muted": False})

    def connect(url, headers=None, timeout=None):
        return FakeSocket([mute, wsclient.WebSocketClosed(1012, "bye")])

    cfg = configmod.Config(
        brain_url="ws://127.0.0.1:1/robot", hello_timeout_s=5.0, tick_s=0.01
    )
    holder: list[BrainLink] = []
    recorder = Recorder(holder, 1)
    link = BrainLink(cfg, clock, connect=connect, sleep=recorder)
    holder.append(link)
    link.run()
    assert link.stats.hello_missing == 1
    assert link.stats.hello_seen == 0
    assert link.stats.identity_refusals == 0
    assert link.state.muted is False


def test_the_body_does_not_speak_before_the_brain_has_identified_itself() -> None:
    """Contract 2.0, invariant 15, and the reason `send` has its own gate.

    The receive loop is BLOCKED in `recv()` between frames, so the hello
    deadline cannot be checked only there: the deployed brain sends its
    converge push and then goes quiet, and a body that noticed the lapse only
    on the next inbound frame would hold a live socket and send nothing at
    all. Both halves are asserted here -- silent before the deadline, and
    speaking after it with no frame having arrived to prompt it.
    """
    from body.shell import wsclient

    now = [0.0]
    clock = clockmod.Clock(mono=lambda: now[0], wall=lambda: 1_789_298_174.0)
    opened = threading.Event()
    socks: list[FakeSocket] = []

    class Blocking(FakeSocket):
        def recv(self) -> str:
            opened.set()
            blocked.wait(5)
            raise wsclient.WebSocketClosed(1012, "bye")

    blocked = threading.Event()

    def connect(url, headers=None, timeout=None):
        sock = Blocking([])
        socks.append(sock)
        return sock

    cfg = configmod.Config(
        brain_url="ws://127.0.0.1:1/robot", hello_timeout_s=5.0, tick_s=0.01
    )
    holder: list[BrainLink] = []
    recorder = Recorder(holder, 1)
    link = BrainLink(cfg, clock, connect=connect, sleep=recorder)
    holder.append(link)
    thread = threading.Thread(target=link.run, daemon=True)
    thread.start()
    try:
        assert opened.wait(timeout=5)
        assert link.connected is True
        assert link.may_speak() is False
        assert link.send(frames.status(app_version="0.1.0", uptime_s=1.0)) is False
        assert link.stats.frames_out == 0

        now[0] = 6.0  # the hello window lapses with no frame to notice it
        assert link.may_speak() is True
        assert link.send(frames.status(app_version="0.1.0", uptime_s=1.0)) is True
        assert link.stats.frames_out == 1
        assert link.stats.hello_missing == 1
    finally:
        blocked.set()
        link.stop()
        thread.join(timeout=5)


def test_an_unparseable_frame_is_ignored_and_the_socket_stays_up() -> None:
    """Contract 6.4, the body's side of it."""
    from body.shell import wsclient

    mute = json.dumps({"type": "mute", "ts": "2026-09-14T03:12:00.004Z", "muted": True})

    def connect(url, headers=None, timeout=None):
        return FakeSocket(["{not json", mute, wsclient.WebSocketClosed(1012, "bye")])

    link, _ = make_link(connect, stop_after=1)
    link.run()
    # The bad frame did not end the session: the frame AFTER it was applied.
    assert link.stats.frames_in == 2
    assert link.state.muted is True


def test_a_session_that_raises_does_not_kill_the_loop() -> None:
    """An uncaught exception in the link thread would leave a live process
    that never reconnects again -- the same fault wearing a different hat."""

    def explode(url, headers=None, timeout=None):
        raise RuntimeError("something nobody predicted")

    link, recorder = make_link(explode, stop_after=3)
    link.run()
    assert recorder.delays == [0.25, 0.5, 1.0]


# --------------------------------------------------------------------------
# status: the frame, the schema, and "on change"
# --------------------------------------------------------------------------


def check(frame: dict) -> dict:
    ROOT.validate(frame)
    per_type = DEFS[frame["type"]]
    jsonschema.Draft202012Validator({**per_type, "$defs": DEFS}).validate(frame)
    missing = [f for f in per_type.get("x-emitter-required", ()) if f not in frame]
    assert not missing, missing
    return frame


class Health:
    def __init__(self) -> None:
        self.value = {
            "app_version": "0.1.0",
            "uptime_s": 412.6,
            "brain_reachable": False,
            "camera": "unknown",
            "audio": "unknown",
            "motion": "unknown",
            "reconnects": 0,
        }

    def __call__(self) -> dict:
        return dict(self.value)


def test_the_status_frame_validates_against_the_v2_schema() -> None:
    health = Health()
    sent: list[dict] = []
    reporter = StatusReporter(
        configmod.Config(status_period_s=5.0, tick_s=0.01), health, sent.append
    )
    frame = reporter.emit()
    check(frame)
    assert frame["type"] == "status"
    assert frame["app_version"] == "0.1.0"
    assert frame["uptime_s"] == 412.6
    assert frame["brain_reachable"] is False
    assert frame["camera"] == frame["audio"] == frame["motion"] == "unknown"
    assert frame["reconnects"] == 0
    assert frame["ts"].endswith("Z")


def test_the_builder_refuses_health_it_has_not_checked() -> None:
    """Seen to fail: a fourth fault value, and the schema agrees with the builder."""
    with pytest.raises(ValueError):
        frames.status(app_version="0.1.0", uptime_s=1.0, camera="fine")
    bad = dict(frames.status(app_version="0.1.0", uptime_s=1.0))
    bad["camera"] = "fine"
    assert list(ROOT.iter_errors(bad)), "the schema must refuse it too"


def test_it_reports_on_change_and_not_only_on_the_period() -> None:
    health = Health()
    sent: list[dict] = []
    cfg = configmod.Config(status_period_s=30.0, tick_s=0.01)
    reporter = StatusReporter(cfg, health, lambda frame: bool(sent.append(frame)) or True)
    thread = threading.Thread(target=reporter.run, daemon=True)
    thread.start()
    try:
        deadline = threading.Event()
        deadline.wait(0.1)
        assert reporter.emitted == 1          # the one at start
        health.value["camera"] = "fault"      # a change, not a period
        deadline.wait(0.3)
        assert reporter.emitted == 2
        assert reporter.last_frame["camera"] == "fault"
        deadline.wait(0.3)
        assert reporter.emitted == 2          # and it does not repeat itself
    finally:
        reporter.stop()
        thread.join(timeout=2)


def test_a_status_that_could_not_be_sent_is_not_queued() -> None:
    """Invariant 18's spirit on the body's side: the next one is 5 s away."""
    health = Health()
    reporter = StatusReporter(
        configmod.Config(status_period_s=5.0, tick_s=0.01), health, lambda frame: False
    )
    reporter.emit()
    reporter.emit()
    assert reporter.emitted == 2
    assert reporter.delivered == 0

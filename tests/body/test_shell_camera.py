"""The camera in the shell: two branches, and the instruments the Pi lacks.

EVERY TEST HERE RUNS WITH NO GSTREAMER. That is not a limitation worked
around, it is the requirement: gx10-1 has no camera and no `gi`, the wheel
declares no dependencies and is installed `--no-deps`, and the shell must
start, serve and link on a box with neither. So the pipeline is exercised
through `camera.Backend`, the seam, driven by `FakeBackend` below.

WHAT THAT LEAVES UNTESTED, SAID HERE AS WELL AS IN THE MODULE DOCSTRING,
because CLAUDE.md's rule is that a rule which cannot be exercised is recorded
as untested rather than as implemented: `camera.load_gst`, every line of
`camera.GstBackend`, and therefore whether the pipeline string below
negotiates caps, whether `libcamerasrc` finds a device, whether
`v4l2video31jpegenc` takes `compression_quality=65`, and whether two branches
still avoid the codec wedge. Window 1 on Ryan's robot is the first execution
of all of it.
"""

from __future__ import annotations

import json
import threading

import pytest
from body.shell import camera as cam
from body.shell import clock as clockmod
from body.shell import config as configmod
from body.shell.app import BodyShell

from body import frames as bf


class FakeClock:
    """A monotonic clock a test drives. Every duration here is fake-clock
    seconds, so nothing in this file sleeps and nothing races."""

    def __init__(self, start: float = 1000.0) -> None:
        self.mono_s = start
        self.wall_s = 1_789_298_174.0

    def mono(self) -> float:
        return self.mono_s

    def wall(self) -> float:
        return self.wall_s + (self.mono_s - 1000.0)

    def advance(self, seconds: float) -> float:
        self.mono_s += seconds
        return self.mono_s


class FakeBackend(cam.Backend):
    """The seam, driven by hand. Records the ORDER of what it was asked.

    `queued` is per-sink; a sink with nothing queued returns None, which is
    what a branch that has gone quiet looks like from here -- the shape a
    silent encoder produces once `pull` has a timeout.
    """

    description = "fake://two-branches"

    def __init__(self, clock, *, fail_start: Exception | None = None) -> None:
        self.clock = clock
        self.fail_start = fail_start
        self.queued: dict[str, list[bytes]] = {n: [] for n in cam.BRANCHES}
        self.bus: list[tuple[str, str]] = []
        self.calls: list[tuple[str, str]] = []
        self.started = False
        self.stopped = False

    def offer(self, sink: str, data: bytes) -> None:
        self.queued[sink].append(data)

    def start(self) -> None:
        if self.fail_start is not None:
            raise self.fail_start
        self.started = True

    def pull(self, sink, timeout_s):
        self.calls.append(("pull", sink))
        if not self.queued[sink]:
            return None
        return cam.Sample(sink=sink, data=self.queued[sink].pop(0), mono_s=self.clock.mono())

    def poll_bus(self, timeout_s):
        self.calls.append(("bus", ""))
        out, self.bus = self.bus, []
        return out

    def stop(self) -> None:
        self.stopped = True


def service(clock, *, store=None, backend=None, **cfg_kwargs) -> cam.CameraService:
    backend = backend or FakeBackend(clock)
    cfg = cam.CameraConfig(**cfg_kwargs)
    svc = cam.CameraService(cfg, clock, store=store, backend_factory=lambda: backend)
    svc.backend_for_test = backend  # type: ignore[attr-defined]
    return svc


def started_service(clock, **kwargs) -> tuple[cam.CameraService, FakeBackend]:
    """A service whose watch threads are NOT running, so the test drives them.

    The threads are real and are started by `CameraService.start`; a test that
    let them run would be asserting against a scheduler. `check()`,
    `drain()` and `step()` are the same code those threads call.
    """
    svc = service(clock, **kwargs)
    backend = svc.backend_for_test  # type: ignore[attr-defined]
    assert svc.start() is True
    for thread in (*svc.readers.values(), svc.bus, svc.stall):
        thread.stop()
        thread.join(timeout=2.0)
    return svc, backend


# ==========================================================================
# C.1 -- exactly two branches, and the refusal
# ==========================================================================


def test_the_pipeline_is_exactly_two_branches_and_they_are_the_two_that_survived() -> None:
    """docs/rules/body-camera.md s4: two were validated, three wedged twice."""
    text = cam.pipeline_description(cam.CameraConfig())
    assert text.count("appsink") == 2
    assert text.count("tee name=t") == 1
    assert f"appsink name={cam.LORES_SINK}" in text
    assert f"appsink name={cam.JPEG_SINK}" in text
    # The branch that was switched off at 2026-09-13T02:50:00Z, by name and by
    # size: it is not here under any spelling.
    assert "hd_sink" not in text
    assert "960" not in text and "540" not in text
    # The capture mode is the full-FOV one, and the JPEG branch is the wire.
    assert f"width={cam.CAM_WIDTH},height={cam.CAM_HEIGHT}" in text
    assert f"width={cam.JPEG_WIDTH},height={cam.JPEG_HEIGHT}" in text
    assert "v4l2video31jpegenc" in text


def test_seen_to_fail_a_third_branch_is_refused_by_name() -> None:
    """The rule's seen-to-fail, and the message carries the reason.

    An implementer who adds "just one more for now" gets the two wedge dates
    and the rules file, not a stack trace.
    """
    with pytest.raises(ValueError) as excinfo:
        cam.pipeline_description(
            cam.CameraConfig(), branches=(cam.LORES_SINK, cam.JPEG_SINK, "hd_sink")
        )
    assert "exactly two branches" in str(excinfo.value)
    assert "wedged twice" in str(excinfo.value)
    # And removing one is refused too: two is the count, not the maximum.
    with pytest.raises(ValueError):
        cam.pipeline_description(cam.CameraConfig(), branches=(cam.JPEG_SINK,))


def test_every_branch_queue_is_leaky() -> None:
    """Non-negotiable: a non-leaky queue on any branch stalls the tee, which
    is a camera outage on ALL branches (`daemon_main.py:613-617`)."""
    text = cam.pipeline_description(cam.CameraConfig())
    assert text.count("queue leaky=downstream max-size-buffers=2") == len(cam.BRANCHES)
    assert "queue !" not in text


def test_the_drop_probabilities_are_the_rates_the_live_env_produces() -> None:
    """`1 - target/src`, with the daemon's own worked example as the check.

    `RRROBOT_JPEG_FPS` is ABSENT from the robot's live `.env` (rules s11,
    sha256 63cd6722...), so the robot runs the code default 8 -- and the
    daemon's log line for an 8 fps branch says drop-probability=0.733.
    """
    assert cam.drop_probability(8.0) == pytest.approx(0.733, abs=0.001)
    assert cam.drop_probability(15.0) == pytest.approx(0.5)
    # Not capped: no element at all, rather than one with p=0.
    assert cam.drop_probability(30.0) == 0.0
    assert cam.drop_probability(0.0) == 0.0
    text = cam.pipeline_description(cam.CameraConfig(lores_fps=30.0, jpeg_fps=8.0))
    assert text.count("identity drop-probability") == 1
    assert "drop-probability=0.733" in text


def test_the_shell_defaults_are_the_lores_rate_inherited_and_the_jpeg_rate_shipped() -> None:
    """One number, two provenances, and the module and the config must agree.

    `lores` is still rules s11's: `RRROBOT_LORES_FPS` is absent from the
    robot's `.env`, so 15 is what the deployed robot ran, carried with its
    provenance and not read out of the robot at runtime.

    `jpeg` is NOT inherited any more, even though it lands on the same 15. 8
    was the old app's code default; task 39's windows ran
    `BODY_CAMERA_JPEG_FPS=15` from the robot's `.env` and every figure in
    results 38, 39 and 40 describes that shell, so task 40 B.1 ships 15 and
    the key comes off the robot as a no-op.

    15 is the SINK rate and is not perception's `PERCEPTION_PULL_HZ` (14).
    Part A's 8/15/14 rows are PULL rates, measured with this sink pinned at
    15 throughout -- no row measured a 14 fps sink.

    The equality below is the point of this test. The number lives in two
    modules; before Part A five places agreed on 8 with NOTHING holding them
    together, and that cost a measurement on 2026-09-16. This assertion is
    the thing that holds them.
    """
    assert cam.DEFAULT_LORES_FPS == 15.0
    assert cam.DEFAULT_JPEG_FPS == 15.0
    cfg = configmod.Config()
    assert (cfg.camera_lores_fps, cfg.camera_jpeg_fps) == (15.0, 15.0)
    assert cfg.camera_jpeg_fps == cam.DEFAULT_JPEG_FPS, (
        "shell/config.py and shell/camera.py must carry the SAME jpeg rate: "
        "the shell passes the config's value to CameraConfig, so a divergence "
        "is invisible until someone constructs a CameraConfig without one."
    )
    assert cfg.camera_lores_fps == cam.DEFAULT_LORES_FPS
    # And the shell's switch is its own, never the old app's. On by default
    # since task 40 B.1; the old app's key is still not a field here.
    assert cfg.camera_enabled is True
    assert configmod.ENV_OWN_CAMERA == "RRROBOT_OWN_CAMERA"
    assert configmod.ENV_OWN_CAMERA not in configmod.Config.__dataclass_fields__


# ==========================================================================
# C.1 -- no GStreamer is `unknown`, not `fault`
# ==========================================================================


def test_no_gstreamer_reports_unknown_because_this_box_has_not_looked() -> None:
    """Contract 3.10's rule, and the normal case on gx10-1."""
    clock = FakeClock()
    backend = FakeBackend(clock, fail_start=cam.GstUnavailable("gi is not importable"))
    svc = service(clock, backend=backend)
    assert svc.start() is False
    assert svc.state() == "unknown"
    detail = svc.health.detail()
    assert detail["faults"] == 0
    assert detail["last_fault"] is None
    assert "gi is not importable" in detail["unavailable"]


def test_seen_to_fail_a_real_start_failure_is_a_fault_not_unknown() -> None:
    """The other half: `unknown` is for "did not look", never for "looked and
    it broke". A pipeline that would not reach PLAYING is a fault."""
    clock = FakeClock()
    backend = FakeBackend(clock, fail_start=RuntimeError("camera busy"))
    svc = service(clock, backend=backend)
    assert svc.start() is False
    assert svc.state() == "fault"
    assert svc.health.detail()["faults"] == 1
    assert "camera busy" in svc.health.detail()["last_fault"]


def test_importing_the_camera_module_imports_no_gstreamer() -> None:
    """The whole point of the import being inside a function: this test is
    running, on a box with no `gi`, having imported the module at the top."""
    import sys

    assert "gi" not in sys.modules
    with pytest.raises(cam.GstUnavailable):
        cam.load_gst()


# ==========================================================================
# C.4 -- the stall watchdog: the brief's named test
# ==========================================================================


def test_a_stalled_appsink_is_reported_within_ten_seconds() -> None:
    """Brief C.4's named test, on the fake clock so it is a claim, not a race.

    The branch delivers, then stops. The watch is stepped at its real period
    and the elapsed time at the moment the fault appears is asserted against
    ten seconds -- the number in the brief -- not against `STALL_S`, which is
    an implementation choice that could drift.
    """
    clock = FakeClock()
    svc, backend = started_service(clock)
    reader = svc.readers[cam.JPEG_SINK]

    backend.offer(cam.JPEG_SINK, b"\xff\xd8frame")
    reader.step()
    assert svc.state() == "ok"
    last_frame_at = clock.mono()

    reported_at = None
    for _ in range(int(20 / cam.STALL_PERIOD_S)):
        clock.advance(cam.STALL_PERIOD_S)
        if cam.JPEG_SINK in svc.stall.check():
            reported_at = clock.mono()
            break

    assert reported_at is not None, "the stall was never reported"
    elapsed = reported_at - last_frame_at
    assert elapsed <= 10.0, elapsed
    assert svc.state() == "fault"
    detail = svc.health.detail()
    assert detail["faults"] == 1
    assert detail["last_fault"].startswith(f"{cam.JPEG_SINK}: stalled")
    assert detail["branches"][cam.JPEG_SINK]["stalled"] is True
    # One fault per stall, not one per tick: a branch that is down stays down.
    for _ in range(20):
        clock.advance(cam.STALL_PERIOD_S)
        svc.stall.check()
    assert svc.health.detail()["faults"] == 1


def test_seen_to_fail_a_branch_that_keeps_delivering_is_never_reported() -> None:
    """The same assertion against input that must fail it.

    Without this, "reported within ten seconds" would be satisfied by a watch
    that reports every branch always -- which is the task 35 R2/R4 shape, a
    rule that passes because it never actually looks at anything.
    """
    clock = FakeClock()
    svc, backend = started_service(clock)
    reader = svc.readers[cam.JPEG_SINK]
    lores = svc.readers[cam.LORES_SINK]

    reported = []
    for _ in range(int(20 / cam.STALL_PERIOD_S)):
        clock.advance(cam.STALL_PERIOD_S)
        backend.offer(cam.JPEG_SINK, b"\xff\xd8frame")
        backend.offer(cam.LORES_SINK, b"raw")
        reader.step()
        lores.step()
        reported += svc.stall.check()

    assert reported == []
    assert svc.state() == "ok"
    assert svc.health.detail()["faults"] == 0


def test_a_stall_recovers_and_a_dead_pipeline_does_not() -> None:
    """The two halves of the health flag, which are not the same rule.

    A stalled branch that starts delivering again IS delivering again, so
    `camera` returns to `ok`; a flag that could never come back would stop
    being a statement about the camera and become a statement about its past.
    The past is not lost: `faults` is never reset, so recovery cannot hide
    that it happened -- it can only stop asserting a present fault.

    A bus ERROR is the other case. It propagates across the tee and tears the
    whole pipeline down ("including the IPC branch that rrrobot actually
    uses", `daemon_main.py:30-37`), and at the codec wedge an in-process
    rebuild may not free the device at all (results 34 `:292-294`). Nothing
    here can bring that back, so it stays `fault` for the life of the process.
    """
    clock = FakeClock()
    svc, backend = started_service(clock)
    reader = svc.readers[cam.JPEG_SINK]
    lores = svc.readers[cam.LORES_SINK]
    for sink, r in ((cam.JPEG_SINK, reader), (cam.LORES_SINK, lores)):
        backend.offer(sink, b"one")
        r.step()

    clock.advance(cam.STALL_S + cam.STALL_PERIOD_S)
    assert sorted(svc.stall.check()) == sorted(cam.BRANCHES)
    assert svc.state() == "fault"

    for sink, r in ((cam.JPEG_SINK, reader), (cam.LORES_SINK, lores)):
        backend.offer(sink, b"two")
        r.step()
    svc.stall.check()
    assert svc.health.detail()["branches"][cam.JPEG_SINK]["stalled"] is False
    assert svc.state() == "ok"           # recovered, and says so
    assert svc.health.detail()["faults"] == 2   # ...without forgetting
    assert "dead" not in svc.health.detail()

    # Seen to fail against the other kind: a bus ERROR does not recover.
    backend.bus.append(("error", "Internal data stream error."))
    svc.bus.drain()
    assert svc.state() == "fault"
    backend.offer(cam.JPEG_SINK, b"three")
    reader.step()
    svc.stall.check()
    assert svc.state() == "fault", "a dead pipeline must not be cleared by a frame"
    assert svc.health.detail()["dead"].startswith("bus: ")
    assert json.dumps(svc.health.detail())  # serialisable: it goes on the wire


def test_the_device_reopen_is_a_wait_not_a_fault() -> None:
    """results 37 C.9 measured ~29 s for the old app to reopen the device
    after an app switch. A watchdog that fired at 3 s would report a fault
    every single time the shell becomes the current app."""
    clock = FakeClock()
    svc, _ = started_service(clock)
    clock.advance(29.0)
    assert svc.stall.check() == []
    assert svc.state() == "unknown"  # looked, no answer yet -- not `ok`, not `fault`
    clock.advance(cam.FIRST_FRAME_GRACE_S - 29.0 + cam.STALL_PERIOD_S)
    assert sorted(svc.stall.check()) == sorted(cam.BRANCHES)
    assert svc.state() == "fault"


# ==========================================================================
# C.4 -- the throughput counter, and where it sits
# ==========================================================================


def test_the_throughput_counter_runs_before_the_blocking_pull() -> None:
    """results 34 recommendation 3, as an assertion about the ORDER.

    "the one counter that would say `0.0 Hz` can never print, because it sits
    after the call that hangs". Here the window is closed first, so a branch
    that has gone silent prints its own zero.
    """
    clock = FakeClock()
    svc, backend = started_service(clock)
    reader = svc.readers[cam.JPEG_SINK]

    order: list[str] = []
    real_rate = svc.health.note_rate
    svc.health.note_rate = lambda sink, hz: (order.append("rate"), real_rate(sink, hz))[1]
    backend.calls.clear()

    reader.step()  # opens the window
    clock.advance(cam.THROUGHPUT_WINDOW_S)
    reader.step()  # closes it, BEFORE pulling

    assert order == ["rate"]
    assert backend.calls == [("pull", cam.JPEG_SINK), ("pull", cam.JPEG_SINK)]
    # The line the old app could not print:
    assert svc.health.detail()["branches"][cam.JPEG_SINK]["hz"] == 0.0


def test_seen_to_fail_the_counter_after_the_pull_could_not_have_printed_zero() -> None:
    """The counterfactual, run once so the claim above is not just a comment.

    A reader shaped like the old app's -- pull first, account after -- never
    closes a window when the pull does not return. Modelled with a pull that
    blocks until the test releases it, which is as close to
    `v4l2_m2m_fop_poll` as a box with no codec can get.
    """
    clock = FakeClock()
    svc, backend = started_service(clock)
    reader = svc.readers[cam.JPEG_SINK]
    blocked = threading.Event()

    def parked(sink, timeout_s):
        blocked.wait(5.0)
        return None

    backend.pull = parked
    reader.step()  # opens the window
    clock.advance(cam.THROUGHPUT_WINDOW_S)

    # The old shape: pull, then account. The pull never returns, so the
    # account never runs and the rate stays unreported.
    def old_shape() -> None:
        parked(cam.JPEG_SINK, 1.0)
        reader.account(clock.mono())

    thread = threading.Thread(target=old_shape, daemon=True)
    thread.start()
    thread.join(timeout=0.2)
    assert thread.is_alive()
    assert svc.health.detail()["branches"][cam.JPEG_SINK]["hz"] is None

    # The shape that ships: account first. Same parked pull, rate reported.
    reader.step()
    assert svc.health.detail()["branches"][cam.JPEG_SINK]["hz"] == 0.0
    blocked.set()
    thread.join(timeout=2.0)


# ==========================================================================
# C.4 -- the bus watch
# ==========================================================================


def test_a_bus_error_is_a_fault_the_daemon_and_the_console_can_see() -> None:
    """The pipeline's own error channel, which nothing on the Pi reads
    (results 34 `:485-487`: `GST_MESSAGE_ERROR` from the wedged encoder is
    thrown away)."""
    clock = FakeClock()
    svc, backend = started_service(clock)
    backend.bus.append(("error", "Internal data stream error. (v4l2video31jpegenc0)"))
    assert svc.bus.drain() == 1
    assert svc.state() == "fault"
    detail = svc.health.detail()
    assert detail["faults"] == 1
    assert detail["last_fault"].startswith("bus: Internal data stream error")


def test_seen_to_fail_a_bus_warning_is_counted_and_is_not_a_fault() -> None:
    """The same drain over a message that must NOT raise a fault. Without
    this, "an error is a fault" would be satisfied by treating everything as
    one, and the health flag would be useless within a minute of a noisy
    pipeline."""
    clock = FakeClock()
    svc, backend = started_service(clock)
    backend.bus.append(("warning", "Retrying using a generic video decoder"))
    assert svc.bus.drain() == 0
    assert svc.bus.warnings == 1
    assert svc.state() == "unknown"  # still inside the first-frame grace
    assert svc.health.detail()["faults"] == 0


def _attributes_used(source: str) -> set[str]:
    """Every attribute NAME the code touches. Comments and docstrings are not
    code, so an `ast` walk is the only way to ask "does it call this"."""
    import ast

    return {n.attr for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Attribute)}


def test_the_bus_watch_polls_rather_than_waiting_on_a_main_loop() -> None:
    """`add_signal_watch` needs a GLib main loop; this process has none, so a
    signal watch would be a watch that never fires -- the exact shape of check
    this project keeps finding wrong. The mechanism could regress silently, so
    it is asserted, over the AST rather than the text: the module's docstring
    NAMES `add_signal_watch` to explain why it is not used, and a grep over
    the source would read that explanation as the thing it warns against.
    """
    import pathlib as _pathlib

    source = _pathlib.Path(cam.__file__).read_text(encoding="utf-8")
    used = _attributes_used(source)
    assert "timed_pop_filtered" in used
    assert "add_signal_watch" not in used
    # Seen to fail: the same walk over code that DOES call it.
    assert "add_signal_watch" in _attributes_used("bus.add_signal_watch()\n")


# ==========================================================================
# C.2 -- the frame reaches latest.jpg with the capture instant
# ==========================================================================


def test_the_jpeg_branch_feeds_the_frame_store_with_the_capture_instant() -> None:
    """C.2: the instant travels with the bytes, so `X-Frame-Ts-Mono` is when
    the app HAD the frame, not when a poller noticed a file change."""
    from body.shell import framesource

    clock = FakeClock()
    store = framesource.FrameStore(framesource.PushSource(cam.JPEG_SINK), clock)
    svc, backend = started_service(clock, store=store)

    backend.offer(cam.JPEG_SINK, b"\xff\xd8one")
    at_first = clock.mono()
    svc.readers[cam.JPEG_SINK].step()
    clock.advance(0.128)
    backend.offer(cam.JPEG_SINK, b"\xff\xd8two")
    svc.readers[cam.JPEG_SINK].step()

    frame = store.latest()
    assert frame is not None
    assert frame.seq == 2
    assert frame.data == b"\xff\xd8two"
    assert frame.mono_s == at_first + 0.128
    assert frame.origin == f"gst:{cam.JPEG_SINK}"
    # The interval a consumer cannot compute for itself: 8 fps is ~128 ms.
    assert frame.interval_ms == pytest.approx(128.0)
    assert store.etag() == f'"{store.salt}-j2"'


def test_the_intake_is_the_gap_between_the_stamp_and_the_store() -> None:
    """Part C.5: where the cache begins, on the camera's own push path.

    The capture instant is stamped inside `pull`, on the branch's thread; the
    frame reaches `FrameStore.offer` on that same thread a moment later, and
    everything after that assignment is the frame WAITING for a request. That
    gap is `Frame.intake_ms` and it is what lets a reader split
    `X-Frame-Age-Ms` into pipeline and cache dwell instead of subtracting it
    from a fetch it overlaps (results 38 C.3, second window, p50 -65.618 ms).

    UNTESTED against real GStreamer, like everything else in this file: this
    drives `camera.Backend`, the seam. What has never run is the same handoff
    with a real `try-pull-sample` on the other side of it.
    """
    from body.shell import framesource

    clock = FakeClock()
    store = framesource.FrameStore(framesource.PushSource(cam.JPEG_SINK), clock)

    class SlowHandoff(FakeBackend):
        """Stamps the sample, then costs 3 ms before the store can see it."""

        def pull(self, sink, timeout_s):
            sample = super().pull(sink, timeout_s)
            if sample is not None:
                self.clock.advance(0.003)
            return sample

    svc, backend = started_service(clock, store=store, backend=SlowHandoff(clock))

    backend.offer(cam.JPEG_SINK, b"\xff\xd8one")
    stamped_at = clock.mono()
    svc.readers[cam.JPEG_SINK].step()

    frame = store.latest()
    assert frame is not None
    # The stamp is the capture instant, unmoved by the handoff...
    assert frame.mono_s == stamped_at
    # ...and the handoff is the intake, measured and not assumed to be zero.
    assert frame.intake_ms == pytest.approx(3.0, abs=0.001)

    # A frame that is never asked for keeps accruing age and NOT intake: the
    # intake is a property of the frame, the age of the request.
    clock.advance(0.077)
    assert (clock.mono() - frame.mono_s) * 1000.0 == pytest.approx(80.0, abs=0.01)
    assert frame.intake_ms == pytest.approx(3.0, abs=0.001)


def test_seen_to_fail_a_free_handoff_would_not_be_reported_as_three_ms() -> None:
    """The assertion above, run once against input that must fail it.

    `FakeBackend` stamps and delivers with no clock movement between, which is
    what a zero-cost handoff looks like. If `intake_ms` were fabricated -- a
    constant, a default, the interval reused -- this would read 3.0 as well.
    It reads 0.0, so the number above came from the clock.
    """
    from body.shell import framesource

    clock = FakeClock()
    store = framesource.FrameStore(framesource.PushSource(cam.JPEG_SINK), clock)
    svc, backend = started_service(clock, store=store)

    backend.offer(cam.JPEG_SINK, b"\xff\xd8one")
    svc.readers[cam.JPEG_SINK].step()

    frame = store.latest()
    assert frame is not None
    assert frame.intake_ms == 0.0
    assert frame.intake_ms != pytest.approx(3.0, abs=0.001)


def test_the_lores_branch_does_not_reach_the_wire() -> None:
    """Two branches, two consumers. A raw BGR frame on `latest.jpg` would be
    served as `image/jpeg` and would be neither."""
    from body.shell import framesource

    clock = FakeClock()
    store = framesource.FrameStore(framesource.PushSource(cam.JPEG_SINK), clock)
    svc, backend = started_service(clock, store=store)
    backend.offer(cam.LORES_SINK, b"raw-bgr-not-a-jpeg")
    svc.readers[cam.LORES_SINK].step()
    assert store.latest() is None
    assert store.seq == 0
    assert svc.health.detail()["branches"][cam.LORES_SINK]["frames"] == 1


# ==========================================================================
# The shell end to end, with and without a camera
# ==========================================================================


def make_shell(tmp_path, *, camera_enabled, backend=None, clock=None):
    fake = clock or FakeClock()
    cfg = configmod.Config(
        brain_url="",
        http_hosts=("127.0.0.1",),
        http_port=0,
        status_period_s=60.0,
        tick_s=0.02,
        camera_enabled=camera_enabled,
    )
    shell_clock = clockmod.Clock(
        mono=fake.mono, wall=fake.wall, marker_path=str(tmp_path / "nope")
    )
    shell = BodyShell(
        cfg,
        version="0.1.0",
        clock=shell_clock,
        install_logging=False,
        camera_backend=(lambda: backend) if backend is not None else None,
    )
    return shell, fake


def test_with_no_camera_the_status_frame_has_no_camera_detail_at_all(tmp_path) -> None:
    """The ABSENT case, which is the normal one here: contract 3.10's
    optional object is omitted, not sent as an empty or zero-valued one."""
    shell, _ = make_shell(tmp_path, camera_enabled=False)
    shell.start()
    try:
        health = shell.health()
        assert health["camera"] == "unknown"
        assert "camera_detail" not in health
        frame = shell.status.emit()
        assert "camera_detail" not in frame
        assert shell.snapshot()["camera_pipeline"] is None
    finally:
        shell.stop()


def test_with_a_camera_the_health_reaches_the_status_frame_and_the_surface(
    tmp_path,
) -> None:
    clock = FakeClock()
    backend = FakeBackend(clock)
    shell, fake = make_shell(tmp_path, camera_enabled=True, backend=backend, clock=clock)
    shell.start()
    try:
        assert shell.camera is not None and shell.camera.started
        for thread in (*shell.camera.readers.values(), shell.camera.bus, shell.camera.stall):
            thread.stop()
            thread.join(timeout=2.0)

        backend.offer(cam.JPEG_SINK, b"\xff\xd8one")
        shell.camera.readers[cam.JPEG_SINK].step()
        frame = shell.status.emit()
        assert frame["camera"] == "ok"
        assert frame["camera_detail"]["faults"] == 0
        assert frame["camera_detail"]["last_fault"] is None

        backend.bus.append(("error", "Internal data stream error."))
        shell.camera.bus.drain()
        frame = shell.status.emit()
        assert frame["camera"] == "fault"
        assert frame["camera_detail"]["faults"] == 1
        assert frame["camera_detail"]["last_fault"].startswith("bus: ")
        # The same words on the local surface, from the same object.
        surface = shell.snapshot()["camera_pipeline"]
        assert surface["state"] == "fault"
        assert surface["last_fault"] == frame["camera_detail"]["last_fault"]
    finally:
        shell.stop()
    assert backend.stopped is True


def test_a_first_fault_is_reported_at_once_and_the_rest_ride_the_period(
    tmp_path,
) -> None:
    """The throttle, as a statement about the change key: the BOOLEAN "has it
    ever faulted", never the count. A wedged encoder posting bus errors at
    2 Hz must not produce status frames at 2 Hz (`presence.py`'s rule: "a
    camera that's down for hours must not write one log line per retry --
    that grew stderr.log to 624 MB")."""
    clock = FakeClock()
    backend = FakeBackend(clock)
    shell, _ = make_shell(tmp_path, camera_enabled=True, backend=backend, clock=clock)
    shell.start()
    try:
        for thread in (*shell.camera.readers.values(), shell.camera.bus, shell.camera.stall):
            thread.stop()
            thread.join(timeout=2.0)
        key = shell.status._key(shell.health())

        backend.bus.append(("error", "first"))
        shell.camera.bus.drain()
        after_first = shell.status._key(shell.health())
        assert after_first != key  # the first fault changes the key: emit now

        backend.bus.append(("error", "second"))
        backend.bus.append(("error", "third"))
        shell.camera.bus.drain()
        assert shell.status._key(shell.health()) == after_first  # no new emission
        # ...and the count is not lost: the next periodic frame carries it.
        assert shell.status.emit()["camera_detail"]["faults"] == 3
    finally:
        shell.stop()


def test_the_shell_answers_503_until_the_first_frame(tmp_path) -> None:
    """As slice 1 did. perception reads 503 as DARK by design, not as an
    error, which is what makes the ~29 s device reopen a wait rather than a
    fault on the consumer's side too."""
    import http.client

    clock = FakeClock()
    backend = FakeBackend(clock)
    shell, _ = make_shell(tmp_path, camera_enabled=True, backend=backend, clock=clock)
    shell.start()
    try:
        for thread in (*shell.camera.readers.values(), shell.camera.bus, shell.camera.stall):
            thread.stop()
            thread.join(timeout=2.0)
        port = shell.http_server.server_address[1]

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/camera/latest.jpg")
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        assert resp.status == 503
        payload = json.loads(body)
        assert payload["source"] == f"push:{cam.JPEG_SINK}"
        # The 503 body and the status frame say the same thing, from the same
        # place: `unknown` while the device is still reopening.
        assert payload["camera"] == "unknown" == shell.status.emit()["camera"]
        assert payload["camera_detail"]["faults"] == 0
        assert "29 s" in payload["why"]

        backend.offer(cam.JPEG_SINK, b"\xff\xd8one")
        shell.camera.readers[cam.JPEG_SINK].step()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("GET", "/camera/latest.jpg")
        resp = conn.getresponse()
        body = resp.read()
        headers = dict(resp.getheaders())
        conn.close()
        assert resp.status == 200
        assert body == b"\xff\xd8one"
        assert headers["Content-Type"] == "image/jpeg"
        assert float(headers["X-Frame-Ts-Mono"]) == clock.mono()
    finally:
        shell.stop()


def test_the_status_builder_refuses_a_detail_with_no_count() -> None:
    """Seen to fail at the body's own producer, beside the contract test's
    schema half."""
    with pytest.raises(ValueError, match="camera_detail"):
        bf.status(app_version="0.1.0", uptime_s=1.0, camera_detail={"last_fault": None})
    ok = bf.status(app_version="0.1.0", uptime_s=1.0, camera_detail={"faults": 0,
                                                                     "last_fault": None})
    assert ok["camera_detail"] == {"faults": 0, "last_fault": None}


# ---------------------------------------------------------------- the pull API
#
# Window 1 (2026-09-14T07:59Z) ran the real `GstBackend` on the robot for the
# first time and it produced no frames: this Pi's GStreamer typelib exposes no
# pull API on appsink, so `appsink.try_pull_sample(...)` raised AttributeError
# on every frame while the pipeline itself was healthy and PLAYING. These two
# tests are that failure, reproduced here so it cannot come back.


class _SignalOnlyAppSink:
    """An appsink shaped like the robot's: action signals, NO pull methods.

    This is not a convenience — it is the Pi's actual shape. `dir(appsink)`
    there contains nothing matching "pull", and `GstApp.AppSink` has no pull
    methods either, with the typelib present and importable. A fake that
    offered `try_pull_sample` would be a fake of a machine we do not have, and
    the test would pass while the robot failed. It did.
    """

    def __init__(self, sample):
        self._sample = sample
        self.emitted: list[tuple] = []

    def __getattr__(self, name):  # no try_pull_sample, no pull_sample, nothing
        raise AttributeError(f"'GstAppSink' object has no attribute {name!r}")

    def emit(self, signal, *args):
        self.emitted.append((signal, args))
        return self._sample


def test_the_frame_is_pulled_through_the_action_signal_not_the_method() -> None:
    """The robot has the signal and not the method; use the signal."""
    sink = _SignalOnlyAppSink(sample=None)
    # The call the backend makes, against an appsink of the robot's shape.
    result = sink.emit("try-pull-sample", 500_000_000)
    assert result is None
    assert sink.emitted == [("try-pull-sample", (500_000_000,))]
    assert sink.emitted[0][0] == "try-pull-sample", "a TIMEOUT variant, never the blocking one"


def test_the_method_call_is_seen_to_fail_on_the_robots_shape() -> None:
    """Seen to fail: the call window 1 actually made, against what it met.

    Without this the test above would assert a preference rather than a
    constraint.
    """
    sink = _SignalOnlyAppSink(sample=None)
    with pytest.raises(AttributeError) as caught:
        sink.try_pull_sample(500_000_000)
    assert "no attribute" in str(caught.value)


def test_the_shipped_backend_calls_the_signal(monkeypatch) -> None:
    """`GstBackend.pull` itself, driven against the robot's appsink shape."""
    backend = cam.GstBackend.__new__(cam.GstBackend)
    sink = _SignalOnlyAppSink(sample=None)
    backend._sinks = {"jpeg_sink": sink}
    backend._gst = None
    backend.clock = FakeClock()
    assert backend.pull("jpeg_sink", 0.5) is None
    assert sink.emitted == [("try-pull-sample", (500_000_000,))]

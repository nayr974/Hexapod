"""The camera in the shell: two branches, and the instruments the Pi never had.

TWO BRANCHES. NEVER A THIRD. THE REASON IS EMPIRICAL, NOT MECHANISTIC.

  The Pi's `bcm2835-codec` has wedged twice, in two different processes,
  three months apart, and neither time was a root cause found:

    * ~2026-07-10, the DAEMON: a hardware-JPEG branch (`v4l2convert` +
      `v4l2video31jpegenc`) teed into the daemon's live shared pipeline
      "wedged the WHOLE shared pipeline (lores + full-res + jpeg all stopped
      delivering -- sockets bound, zero frames, stuck pre-PLAYING)"
      (`daemon_main.py:237-244`, quoted in `docs/rules/body-camera.md` s4).
    * 2026-09-06, 09-11 and 09-12, the APP: three camera deaths with three
      plain appsinks IN-PROCESS. The kernel names the thread:
      `task:queue2:src state:D ... v4l2_m2m_fop_poll+0x38/0x80` repeating to
      1208 s (results 34 `:234-245`). The fix taken at 2026-09-13T02:50:00Z
      was `ASD_BINDER_ENABLED=false` -- dropping to two branches.

  The second set REFUTES the old code's own explanation. `camera_pipeline.py:18-22`
  says the wedge "is specific to the daemon's IPC-sink topology (multiple
  `unixfdsink`/`shmsink` wait-for-connection sinks); an in-process pipeline
  with plain appsinks does not have it (verified standalone: 2304x1296 -> tee
  -> [lores + hardware-JPEG] runs clean)". The in-process pipeline with plain
  appsinks wedged the same codec three times. **That comment is the thing
  that would mislead the next implementer**: it reads as a licence to add a
  branch, and it is not one. What survives it is the empirical rule, and the
  parenthesis is the whole rule -- the "verified standalone" run was of TWO
  branches, and the deployed configuration that died ran three.

  So `pipeline_description()` builds exactly the two named in `BRANCHES` and
  raises on anything else. If TWO ever wedge, the branch count is excluded
  and the next lever is the SDK pin to 1.8.4 with the daemon venv pinned too
  -- 38 packages, and Ryan's (results 34 `:549-552`). Not a third branch
  "just for now".

WHY `gi` IS IMPORTED INSIDE A FUNCTION, AND WHY `dependencies = []` STAYS

  GStreamer reaches Python through `gi` (PyGObject), which is not on PyPI in
  a form this wheel could usefully declare, and does not need to be:

    * `gi` is ALREADY in the robot's `/venvs/apps_venv/lib/python3.12/
      site-packages` (GStreamer 1.26.2) -- the old app imports it there.
    * The shell is installed into that same venv with
      `pip install --force-reinstall --no-deps` (results 37 B.1.5: the SD card
      is 91 % full with 1.3 G free and apps_venv already holds 139
      distributions, so a second package goes in --no-deps or not at all).
      `--no-deps` means a declared dependency would not be installed anyway;
      declaring one would be a promise the install path cannot keep.
    * `gi` is NOT in gx10-1's `.venv`, and must not be: every test in this
      repo runs on a box with no camera.

  Hence: `dependencies = []` stays, and the import lives in `load_gst()` --
  inside a function, behind `try/except ImportError`, in this module and
  nowhere else. The shell starts, serves `/status` and `/healthz` and runs
  its brain link with no `gi` present at all; `camera` then reports
  `unknown`, which is the value contract 3.10 reserves for a checker that
  could not run. `tests/body/test_shell_packaging.py` polices both halves:
  every module-scope import in the package is stdlib, and `gi` is the only
  non-stdlib name anywhere in it, only here, only inside a function body.

WHAT THIS MODULE ADDS THAT THE PI HAS NEVER HAD (brief C.4, Pi-side item 11)

  The old app has no bus watch, no fault counter, no health flag and no
  watchdog (`docs/rules/body-camera.md` s6 and "Not found"). Its only camera
  signal is a 10 s throughput log line -- and that line "sits after the
  blocking `pull-sample`", so "the one counter that would say `0.0 Hz` can
  never print, because it sits after the call that hangs" (results 34 `:482`).
  Both wedges were therefore found from the kernel log, not from the app.

  Three instruments here, and the third is the one that matters:

    1. `BranchReader` accounts for the throughput window BEFORE it calls
       `pull`, and its pull has a timeout. A branch that goes quiet prints
       `0.0 Hz` on its own thread.
    2. `BusWatch` polls the GStreamer bus with `timed_pop_filtered` for
       ERROR/WARNING/EOS. Deliberately NOT `add_signal_watch`: that delivers
       messages through a GLib main loop, and this process has none, so a
       signal watch here would be a watch that never fires -- exactly the
       family of fault this project keeps finding (a check that measures
       nothing).
    3. `StallWatch` is an independent thread that reads two timestamps and
       touches the codec never. It is the only instrument that survives the
       fault it is watching for: at the wedge the reader thread is parked
       uninterruptibly in `v4l2_m2m_fop_poll` and cannot report anything at
       all, and the process could not even exit (results 34 `:292-294`).

  A fault raises the fault counter, fills `last_fault`, and turns
  `status.camera` to `fault` with the words on `status.camera_detail`
  (contract 3.10, CHANGE-LOG 2026-09-14).

WHAT IS UNTESTED HERE, AND MUST BE RECORDED AS UNTESTED (CLAUDE.md)

  gx10-1 has no camera and no `gi`, so NOTHING below that touches GStreamer
  has ever run. Exercised here with a fake backend: the pipeline string, the
  drop probabilities, the reader's accounting and its pre-pull placement, the
  bus watch's translation of a message into a fault, the stall watch's
  deadline, the health state machine, the frame handed to the FrameStore.
  Never run anywhere:

    * `load_gst()` and every line inside it (no `gi` on this box);
    * `GstBackend` in its entirety -- `Gst.parse_launch` of the string, the
      caps negotiating at all, `libcamerasrc` finding a device, the dmabuf
      import, `v4l2video31jpegenc` accepting `compression_quality=65`,
      `emit("try-pull-sample")` returning a sample, `buffer.map` giving JPEG bytes;
    * whether two branches still do not wedge after this change;
    * the ~29 s device reopen after an app switch (results 37 C.9), which is
      only the REASON for `FIRST_FRAME_GRACE_S` here, not a thing measured.

  Window 1 on Ryan's robot is the first exercise of every line above.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

log = logging.getLogger("body.camera")


# ===========================================================================
# The capture mode and the two branches. Values and reasons:
# `docs/rules/body-camera.md` sections 2 and 3, which read the installed
# wheel `body/env/wheels/rrrobot-0.2.566-py3-none-any.whl` -- the bytes the
# robot runs -- and the RRRobot checkout at 487a4db, byte-identical.
# ===========================================================================

#: 2304x1296 is the IMX708 wide's 2x2-binned full-sensor mode: full FOV, so
#: off-axis faces are visible. The FOV argument is the whole reason for the
#: mode (`camera_pipeline.py:77-83`).
CAM_WIDTH = 2304
CAM_HEIGHT = 1296
CAM_FPS = 30

#: YUY2 is the ISP's native packed format and is accepted directly by
#: `v4l2convert` and `v4l2video31jpegenc` (`camera_pipeline.py:79-80`).
CAM_FORMAT = "YUY2"

#: Branch 1: inference. Bound to the tracker's input width, not to the
#: sensor (`camera_pipeline.py:85-88`). Re-derive against whatever detector
#: the hexapod runs; 320 is what runs today.
LORES_WIDTH = 320
LORES_HEIGHT = 180
LORES_FORMAT = "BGR"

#: Branch 2: the wire. 1920 is the largest 16:9 the hardware still-JPEG
#: encoder (`/dev/video31`) accepts -- it caps at 1920 wide -- and it matches
#: the wide-face SCRFD-1920 input (`camera_pipeline.py:95-100`).
JPEG_WIDTH = 1920
JPEG_HEIGHT = 1080
JPEG_FORMAT = "I420"

#: "matches the old cv2.imencode quality of ~65" (`camera_pipeline.py:281`);
#: the software path measured the effect: ~480 KB -> ~200 KB per frame
#: (`debug_api.py:265-269`). Non-fatal if the control does not take: the
#: encoder default is 80.
JPEG_QUALITY = 65

#: The sink names. ONE constant each, read by the reader, the health surface,
#: the pipeline string and the tests -- never two strings that must agree
#: (CLAUDE.md: "a reader and a writer share the key as one constant").
LORES_SINK = "lores_sink"
JPEG_SINK = "jpeg_sink"

#: The whole rule, in one tuple. `pipeline_description` refuses anything else.
BRANCHES: tuple[str, ...] = (LORES_SINK, JPEG_SINK)

#: The lores rate is the one the deployed robot actually runs, read from its
#: live `.env` and NOT from this code's ancestors' constructor defaults.
#: `body/env/robot.env` on gx10-1 (results 37 B.1.8, pulled
#: 2026-09-14T03:02:50Z, 12,934 bytes, sha256
#: 63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31):
#: `RRROBOT_LORES_FPS` and `RRROBOT_JPEG_FPS` are ABSENT from the file, so the
#: robot ran `main.py:405-407`'s code defaults, 15 and 8. Measured out at
#: `jpeg_sink 7.8 Hz`, `lores_sink 14.6-16.7 Hz` (results 34, 2026-09-13).
#: The RULE is "each branch >= its consumer, with margin"; 15 is the number
#: that rule produced on the old app, carried unchanged.
#:
#: THE JPEG RATE IS NO LONGER THE OLD APP'S, even though it is now the same
#: number as the lores rate beside it. 8 was the old app's code default and
#: this shell's starting point; task 40 B.1 makes it 15.0 -- what task 39's
#: windows actually ran from the robot's `.env`, and therefore what every
#: figure in results 38, 39 and 40 is a description of. A default that
#: differs from the measured configuration would make three results files
#: describe a shell nobody ships.
#:
#: THIS IS THE SINK RATE. It is NOT perception's `PERCEPTION_PULL_HZ`, which
#: is 14, and the two sitting one apart in two files is deliberate: this is
#: what the producer is asked to MAKE, that is how often the consumer
#: FETCHES. Task 40 Part A's three rows (pulls at 8, 15 and 14 Hz capturing
#: 7.32, 11.11 and 10.77 frames a second for 1, 58 and 7 overruns per ten
#: minutes) were all measured with this sink pinned at 15 THROUGHOUT -- no
#: row of that table measured a 14 fps sink. The encoder under full load ran
#: 13.0 to 16.4 Hz over 10 s windows, median about 14.4 (results 38 window 4
#: had 14.70 Hz on an idle shell), so asking for 15 asks for slightly more
#: than it sustains and wastes nothing, while asking for 14 would deliver
#: ~13.5 under a consumer polling at 14.
#:
#: `shell/config.py`'s `camera_jpeg_fps` carries the same 15.0 and the whole
#: argument; `tests/body/test_shell_camera.py` asserts the two numbers are
#: equal, because five places agreed on 8 with nothing holding them together
#: and Part A paid for that once on 2026-09-16.
DEFAULT_LORES_FPS = 15.0
DEFAULT_JPEG_FPS = 15.0

#: `identity drop-probability=<p>` goes BEFORE the convert/encode so dropped
#: frames cost no ISP or encode work (`camera_pipeline.py:41-43`, `325`).
#: Probabilistic, not a clock: the branch is capped in the mean, not paced.
MAX_DROP_PROBABILITY = 0.95

#: Leaky queues absorb the tee so a slow consumer cannot stall the camera.
#: Non-negotiable: "A default (non-leaky) queue that fills -- slow client, or
#: no client -- blocks the `tee` and stalls EVERY branch"
#: (`daemon_main.py:613-617`). A non-leaky queue on any branch is a camera
#: outage on all of them.
QUEUE = "queue leaky=downstream max-size-buffers=2"

#: "the receive thread always pulls the newest frame, never a backlog"
#: (`camera_pipeline.py:322-333`).
APPSINK_PROPS = "emit-signals=false drop=true max-buffers=1 sync=false"

#: DMABUF zero-copy. Without it each branch memcpys the full 2304x1296 YUYV
#: frame (~5.9 MB) per frame -- ~200 MB/s, "the dominant camera-pipeline cost,
#: measured input-bound not color-bound" (`camera_pipeline.py:300-305`). It is
#: what makes the rate caps bound only the appsink receive copies.
DMABUF_CONVERT = "output-io-mode=dmabuf-import capture-io-mode=dmabuf"
DMABUF_ENCODE = "output-io-mode=dmabuf-import"


# ===========================================================================
# Timings of the health surface. Each one is a decision, not a default.
# ===========================================================================

#: How long a branch may go without a frame before it is a fault. Sized from
#: the slowest branch, which was `DEFAULT_JPEG_FPS` at 8 Hz when this number
#: was chosen: a frame due every 125 ms, so 3 s was ~24 frames of slack. At
#: task 40 B.1's 15 Hz a frame is due every ~67 ms and the same 3 s is ~45
#: frames, so the change only ever loosens this bound in frames and the
#: number stands unchanged -- the same shape as the old app's
#: `_JPEG_STALE_S 2.0` ("At ~6 fps a 2 s window tolerates transient hiccups",
#: `jpeg_camera.py:72-76`) with margin for the rate caps being probabilistic.
STALL_S = 3.0

#: The stall watch's period. `STALL_S + STALL_PERIOD_S` = 3.5 s is the worst
#: case from the last frame to the fault, which is what makes the brief's
#: "a stalled appsink is reported within ten seconds" true with 6.5 s to
#: spare. The margin is deliberate: the number that must not be exceeded is
#: ten seconds, and a watchdog tuned to exactly its deadline has none.
STALL_PERIOD_S = 0.5

#: How long after `start()` a branch may have delivered nothing before that
#: is a fault rather than a wait. The device reopen takes ~29 s after an app
#: switch (results 37 C.9), so anything under 30 s would report a fault every
#: time the shell becomes the current app. 45 s is that measurement plus half
#: again. Until this expires `camera` is `unknown`, not `fault`: the shell has
#: looked and has no answer yet, and `/camera/latest.jpg` answers 503, which
#: perception reads as DARK by design.
FIRST_FRAME_GRACE_S = 45.0

#: The throughput window. Same 10 s as the old app's counter, so the numbers
#: are comparable with results 34's `jpeg_sink 7.8 Hz` -- but accounted for
#: BEFORE the blocking pull, which is the whole difference (results 34 `:482`).
THROUGHPUT_WINDOW_S = 10.0

#: How long `pull` may block. The old app's `pull-sample` has no timeout at
#: all, which is why its reader thread is the thread the kernel reports
#: parked. A timeout does not prevent the wedge -- the park is in the kernel,
#: below this -- but it is what lets the reader's own counter print `0.0 Hz`
#: for every failure mode short of that one.
PULL_TIMEOUT_S = 1.0

#: How long ALL FOUR of this service's threads get to finish, together, when
#: `stop()` is called. One shared deadline, not one timeout each: see
#: `CameraService.stop`. It is `PULL_TIMEOUT_S` plus half a second, because
#: one pull timeout is what a healthy reader needs to see the stop flag.
JOIN_BUDGET_S = 1.5

#: Frames older than this make the served frame stale. Read by the HTTP
#: surface through `Config.camera_stale_s`; named here so the two agree.
DEFAULT_STALE_S = 3.0


class GstUnavailable(RuntimeError):
    """`gi`/GStreamer is not importable in this interpreter.

    Raised by `load_gst()` and caught by `CameraService.start()`, which
    records it as the reason `camera` stays `unknown`. It is NOT a fault: a
    box with no GStreamer has not looked at a camera, and contract 3.10's
    `unknown` is exactly the value for a checker that could not run. gx10-1
    is that box, and so is any developer machine.
    """


def drop_probability(target_fps: float, src_fps: float = CAM_FPS) -> float:
    """`p = clamp(1 - target/src, 0, 0.95)` -- `camera_pipeline.py:127-132`.

    The daemon's own log line is the worked example: "full-res IPC branch
    rate-limited to ~8 fps (identity drop-probability=0.733, src=30 fps)"
    (`cpu-contention-review.md:151-154`). `0` means the element is omitted
    entirely rather than inserted with a zero probability.
    """
    if target_fps <= 0 or src_fps <= 0 or target_fps >= src_fps:
        return 0.0
    return min(MAX_DROP_PROBABILITY, max(0.0, 1.0 - (target_fps / src_fps)))


@dataclass(frozen=True)
class CameraConfig:
    """What the shell asks of the camera. The shell's own, never inherited.

    `docs/rules/body-camera.md` section 11's port note is the reason this
    dataclass does not read `RRROBOT_OWN_CAMERA`: "carry the reading method,
    not the values ... the one that must not be inherited by accident is
    `RRROBOT_OWN_CAMERA` -- a shell that owns the camera while the daemon
    still does is the two-sided switch half-reverted", which section 1 names
    as "a camera nobody owns". The shell's switch is `BODY_CAMERA`.
    """

    lores_fps: float = DEFAULT_LORES_FPS
    jpeg_fps: float = DEFAULT_JPEG_FPS
    jpeg_quality: int = JPEG_QUALITY
    use_dmabuf: bool = True
    stall_s: float = STALL_S
    first_frame_grace_s: float = FIRST_FRAME_GRACE_S
    pull_timeout_s: float = PULL_TIMEOUT_S
    throughput_window_s: float = THROUGHPUT_WINDOW_S


def pipeline_description(cfg: CameraConfig, *, branches: tuple[str, ...] = BRANCHES) -> str:
    """The `Gst.parse_launch` string: one source, one tee, exactly two branches.

    `branches` is a parameter only so a test can prove the refusal; there is
    no caller that passes anything but the default, and any other value
    raises. See the module docstring for why this is a hard rule and not a
    preference.
    """
    if tuple(branches) != BRANCHES:
        raise ValueError(
            "the camera runs exactly two branches, "
            f"{BRANCHES!r} -- refusing {tuple(branches)!r}. The codec wedged "
            "twice (daemon ~2026-07-10, app 2026-09-06/11/12); three branches "
            "is the configuration that died and two is the configuration that "
            "was validated. docs/rules/body-camera.md section 4."
        )
    convert = "v4l2convert" + (f" {DMABUF_CONVERT}" if cfg.use_dmabuf else "")
    encode = "v4l2video31jpegenc" + (f" {DMABUF_ENCODE}" if cfg.use_dmabuf else "")

    def rate(target_fps: float) -> str:
        p = drop_probability(target_fps)
        return "" if p <= 0.0 else f"identity drop-probability={p:.3f} silent=true ! "

    source = (
        "libcamerasrc af-mode=continuous ! "
        f"video/x-raw,format={CAM_FORMAT},width={CAM_WIDTH},height={CAM_HEIGHT},"
        f"framerate={CAM_FPS}/1 ! tee name=t"
    )
    lores = (
        f"t. ! {QUEUE} ! {rate(cfg.lores_fps)}{convert} ! "
        f"video/x-raw,format={LORES_FORMAT},width={LORES_WIDTH},height={LORES_HEIGHT} ! "
        f"appsink name={LORES_SINK} {APPSINK_PROPS}"
    )
    jpeg = (
        f"t. ! {QUEUE} ! {rate(cfg.jpeg_fps)}{convert} ! "
        f"video/x-raw,format={JPEG_FORMAT},width={JPEG_WIDTH},height={JPEG_HEIGHT} ! "
        f"{encode} ! image/jpeg ! "
        f"appsink name={JPEG_SINK} {APPSINK_PROPS}"
    )
    return " ".join((source, lores, jpeg))


# ===========================================================================
# The seam. Everything above and below is exercised on this box; everything
# inside `GstBackend` is not, and cannot be.
# ===========================================================================


@dataclass(frozen=True)
class Sample:
    """One buffer off one appsink, already copied out of GStreamer's memory."""

    sink: str
    data: bytes
    #: `CLOCK_MONOTONIC` at the instant this process took the bytes. NOT the
    #: buffer PTS: GStreamer's running time needs the pipeline base time to
    #: become a monotonic instant, and that arithmetic has never been run on
    #: this hardware. The bound this costs is honest and small -- at most one
    #: branch interval plus the encode -- and it is recorded as the thing
    #: window 1 can measure against the PTS if it turns out to matter.
    mono_s: float


class Backend:
    """What `CameraService` needs from a pipeline. Two implementations.

    `GstBackend` is the real one and has never run. A test fake is the other,
    and it is the only reason C.4's "a stalled appsink is reported within ten
    seconds" can be a test at all on a box with no camera.
    """

    description = ""

    def start(self) -> None:
        raise NotImplementedError

    def pull(self, sink: str, timeout_s: float) -> Sample | None:
        """Block up to `timeout_s` for the newest buffer. None means nothing."""
        raise NotImplementedError

    def poll_bus(self, timeout_s: float) -> list[tuple[str, str]]:
        """`(severity, words)` for each pending bus message. `[]` is normal."""
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError


def load_gst():
    """Import GStreamer. THE ONLY `gi` IMPORT IN THIS PACKAGE.

    Inside a function and behind `try/except ImportError` so that importing
    `body.shell.camera` -- which `body.shell.app` does unconditionally -- costs
    nothing and fails nowhere on a box without it. See the module docstring
    for why the wheel still declares no dependency.

    Never run: there is no `gi` on gx10-1, so every line of this function
    below the import is untested.
    """
    try:
        import gi  # noqa: PLC0415 -- deliberate: see the module docstring
    except ImportError as exc:  # pragma: no cover -- this IS the gx10-1 path
        raise GstUnavailable(f"gi is not importable: {exc}") from exc
    try:  # pragma: no cover -- never reached on a box without gi
        gi.require_version("Gst", "1.0")
        from gi.repository import Gst  # noqa: PLC0415
    except (ImportError, ValueError) as exc:
        raise GstUnavailable(f"GStreamer 1.0 is not available through gi: {exc}") from exc
    if not Gst.is_initialized():
        # "Initialise GStreamer once per process (idempotent; first call
        # wins)" -- `camera_pipeline.py:111-124`.
        Gst.init(None)
    return Gst


class GstBackend(Backend):  # pragma: no cover -- no GStreamer on this box
    """The real pipeline. EVERY LINE OF THIS CLASS IS UNTESTED (CLAUDE.md).

    It cannot be otherwise here: gx10-1 has no camera and no `gi`. Window 1 on
    Ryan's robot is its first execution, and the report says so in those
    words. What IS tested is everything it is given and everything it feeds:
    `pipeline_description` above, and `CameraService` below through the seam.
    """

    def __init__(self, cfg: CameraConfig, clock) -> None:
        self.cfg = cfg
        self.clock = clock
        self.description = pipeline_description(cfg)
        self._gst = None
        self._pipeline = None
        self._sinks: dict[str, object] = {}
        self._bus = None

    def start(self) -> None:
        gst = self._gst = load_gst()
        self._pipeline = gst.parse_launch(self.description)
        for name in BRANCHES:
            sink = self._pipeline.get_by_name(name)
            if sink is None:
                raise GstUnavailable(f"the pipeline has no appsink named {name!r}")
            self._sinks[name] = sink
        self._set_jpeg_quality(gst)
        self._bus = self._pipeline.get_bus()
        result = self._pipeline.set_state(gst.State.PLAYING)
        if result == gst.StateChangeReturn.FAILURE:
            # `camera_pipeline.py:392-400`'s message, carried verbatim: it is
            # the one error an operator will actually hit.
            raise GstUnavailable(
                "pipeline failed to reach PLAYING: camera busy -- is the daemon "
                "still holding it? needs --no-media / release_media"
            )

    def _set_jpeg_quality(self, gst) -> None:
        """Through the string deserialiser, and non-fatal.

        A direct `set_property` is not an option: PyGObject "raises
        `TypeError: unknown type GstValueArray`" on this GstStructure-valued
        property (`daemon_main.py:925-930`), which is why the old app uses
        `Gst.util_set_object_arg` (`camera_pipeline.py:374-381`). Failing is
        non-fatal -- the encoder default is 80, which is a worse picture and
        not a broken camera.
        """
        encoder = None
        iterator = self._pipeline.iterate_elements()
        while True:
            ok, element = iterator.next()
            if ok != gst.IteratorResult.OK:
                break
            if element.get_factory() and element.get_factory().get_name() == (
                "v4l2video31jpegenc"
            ):
                encoder = element
                break
        if encoder is None:
            log.warning("no v4l2video31jpegenc in the pipeline; JPEG quality not set")
            return
        try:
            gst.util_set_object_arg(
                encoder, "extra-controls", f"controls,compression_quality={self.cfg.jpeg_quality}"
            )
        except Exception as exc:  # noqa: BLE001 -- non-fatal by design
            log.warning("JPEG quality %d not set (%s); the encoder default (80) stands",
                        self.cfg.jpeg_quality, exc)

    def pull(self, sink: str, timeout_s: float) -> Sample | None:
        """Pull the newest sample, through the ACTION SIGNAL, not the method.

        MEASURED ON THE ROBOT, window 1, 2026-09-14T07:59Z, and it is the whole
        reason that window produced no frames. This Pi's GStreamer typelib
        exposes NO pull API on appsink at all:

            Gst.ElementFactory.make("appsink", ...)
            [a for a in dir(sink) if "pull" in a]   ->   []
            GstApp.AppSink, pull methods              ->   []

        with `GstApp-1.0.typelib` present and importable. So
        `appsink.try_pull_sample(...)` raises `AttributeError` on every frame --
        130 faults in 62 seconds, the pipeline itself healthy and PLAYING.

        The action signals ARE registered, all of them:

            pull-sample, try-pull-sample, pull-preroll, try-pull-object, ...

        and `emit("try-pull-sample", timeout_ns)` is the same C entry point the
        missing method would have reached. It is what the old app does
        (`camera_pipeline.py:212`, `appsink.emit("pull-sample")`) -- which is why
        the old app has always worked on this hardware and is the reason to read
        a working implementation before writing a new one.

        `try-pull-sample` rather than `pull-sample` deliberately: the timeout is
        what lets `BranchReader` close its throughput window and report `0.0 Hz`.
        A blocking `pull-sample` is exactly the shape section C.4 exists to
        avoid -- the old app's own 10 s counter can never print 0.0 Hz because
        it sits behind one.

        `emit-signals=false` in the pipeline string does not affect this: that
        property governs the EMITTED `new-sample` callback, not action signals,
        which are always available.
        """
        gst = self._gst
        appsink = self._sinks[sink]
        sample = appsink.emit("try-pull-sample", int(timeout_s * 1_000_000_000))
        if sample is None:
            return None
        buffer = sample.get_buffer()
        ok, info = buffer.map(gst.MapFlags.READ)
        if not ok:
            return None
        try:
            data = bytes(info.data)
        finally:
            buffer.unmap(info)
        return Sample(sink=sink, data=data, mono_s=self.clock.mono())

    def poll_bus(self, timeout_s: float) -> list[tuple[str, str]]:
        """`timed_pop_filtered`, NOT `add_signal_watch`.

        `add_signal_watch` delivers through a GLib main loop. This process has
        no main loop, so a signal watch would be a watch that never fires --
        the shape of check this project keeps finding wrong. Polling reads the
        same bus with no main loop at all.
        """
        gst = self._gst
        out: list[tuple[str, str]] = []
        if self._bus is None:
            return out
        types = gst.MessageType.ERROR | gst.MessageType.WARNING | gst.MessageType.EOS
        deadline_ns = int(timeout_s * 1_000_000_000)
        while True:
            message = self._bus.timed_pop_filtered(deadline_ns, types)
            if message is None:
                return out
            deadline_ns = 0  # drain the rest without waiting again
            if message.type == gst.MessageType.ERROR:
                err, debug = message.parse_error()
                out.append(("error", f"{err.message} ({debug})"))
            elif message.type == gst.MessageType.WARNING:
                err, debug = message.parse_warning()
                out.append(("warning", f"{err.message} ({debug})"))
            else:
                out.append(("error", "end of stream: the camera stopped producing"))

    def stop(self) -> None:
        if self._pipeline is not None and self._gst is not None:
            try:
                self._pipeline.set_state(self._gst.State.NULL)
            except Exception:  # noqa: BLE001
                pass
        self._pipeline = None
        self._sinks = {}
        self._bus = None


# ===========================================================================
# The health surface
# ===========================================================================


@dataclass(frozen=True)
class Fault:
    """One thing that went wrong, with the words a human reads."""

    at_mono_s: float
    where: str
    words: str

    def line(self) -> str:
        return f"{self.where}: {self.words}"


@dataclass
class BranchHealth:
    """Per-sink counters. The reader writes, the watch and the status read."""

    name: str
    frames: int = 0
    bytes_total: int = 0
    empty_pulls: int = 0
    last_frame_mono_s: float | None = None
    #: The rate the LAST closed throughput window measured. `None` until the
    #: first window closes; `0.0` is a real, printable value -- which is the
    #: whole point of accounting before the pull.
    hz: float | None = None
    stalled: bool = False


class CameraHealth:
    """The fault counter, the flag and the words. Thread-safe.

    Contract 3.10's `camera` is the flag, unchanged and spelled once; this
    object is what that one enum cannot say, and it rides on `status` as the
    optional `camera_detail` object added to the contract on 2026-09-14.
    """

    def __init__(self, clock, *, grace_s: float = FIRST_FRAME_GRACE_S) -> None:
        self.clock = clock
        self.grace_s = grace_s
        self._lock = threading.Lock()
        self.branches: dict[str, BranchHealth] = {n: BranchHealth(n) for n in BRANCHES}
        self.faults: list[Fault] = []
        self.fault_count = 0
        self.started_mono_s: float | None = None
        #: Set when GStreamer is simply not here. Not a fault -- see
        #: `GstUnavailable`.
        self.unavailable: str | None = None
        #: A pipeline that cannot come back on its own. Sticky for the life of
        #: the process, because that is what the evidence says: a GStreamer
        #: ERROR on one tee branch "propagates the error across the `tee`, the
        #: whole pipeline tears down -- including the IPC branch that rrrobot
        #: actually uses" (`daemon_main.py:30-37`), and at the codec wedge an
        #: in-process rebuild may not be able to free the device at all
        #: (results 34 `:292-294`). A stall, by contrast, is NOT sticky: a
        #: branch that starts delivering again is delivering again, and a
        #: health flag that could never return to `ok` would stop being a
        #: statement about the camera and become a statement about its past.
        #: The past is what `camera_detail.faults` is for.
        self.dead: str | None = None

    # -- writers ------------------------------------------------------------

    def note_start(self, at_mono_s: float) -> None:
        with self._lock:
            self.started_mono_s = at_mono_s
            self.unavailable = None

    def note_unavailable(self, words: str) -> None:
        with self._lock:
            self.unavailable = words

    def note_frame(self, sink: str, size: int, at_mono_s: float) -> None:
        with self._lock:
            branch = self.branches[sink]
            branch.frames += 1
            branch.bytes_total += size
            branch.last_frame_mono_s = at_mono_s
            branch.stalled = False

    def note_empty_pull(self, sink: str) -> None:
        with self._lock:
            self.branches[sink].empty_pulls += 1

    def note_rate(self, sink: str, hz: float) -> None:
        with self._lock:
            self.branches[sink].hz = hz

    #: The two places a fault means the pipeline is gone rather than quiet.
    FATAL_WHERE: tuple[str, ...] = ("start", "bus")

    def note_fault(self, where: str, words: str, *, at_mono_s: float | None = None) -> Fault:
        """One fault. Logged once here so no caller has to remember to."""
        fault = Fault(
            at_mono_s=self.clock.mono() if at_mono_s is None else at_mono_s,
            where=where,
            words=words,
        )
        with self._lock:
            self.fault_count += 1
            self.faults.append(fault)
            # Bounded: a camera that is down for hours must not grow this
            # list without limit. The COUNT is never truncated -- that is the
            # `presence.py` throttle's rule (one line, and a count of 500,
            # `docs/rules/body-camera.md` s5) applied to memory instead of
            # stderr.
            if len(self.faults) > 32:
                del self.faults[:-32]
            if where in self.branches:
                self.branches[where].stalled = True
            elif where in self.FATAL_WHERE and self.dead is None:
                self.dead = f"{where}: {words}"
        log.error("camera fault %d -- %s", self.fault_count, fault.line())
        return fault

    def note_recovered(self, sink: str) -> None:
        with self._lock:
            self.branches[sink].stalled = False

    # -- readers ------------------------------------------------------------

    @property
    def last_fault(self) -> Fault | None:
        with self._lock:
            return self.faults[-1] if self.faults else None

    def state(self, *, now_mono_s: float | None = None) -> str:
        """Contract 3.10's three values. `unknown` when nothing has looked.

        The order of these branches is the rule, not an implementation:

          * a camera that has not been asked for, and one whose GStreamer is
            not importable, report `unknown` -- nothing has looked;
          * a camera whose device has not finished reopening reports
            `unknown` too, for the ~29 s that takes (results 37 C.9);
          * a pipeline that is DEAD -- it would not start, or the bus posted
            an ERROR, which tears down every branch -- reports `fault` for
            the life of the process;
          * a branch that is stalled reports `fault` while it is stalled, and
            `ok` again when frames return. The count of what happened stays
            on `camera_detail.faults`, which is never reset, so recovery
            cannot hide a fault -- it can only stop asserting a present one.
        """
        now = self.clock.mono() if now_mono_s is None else now_mono_s
        with self._lock:
            if self.started_mono_s is None or self.unavailable is not None:
                return "unknown"
            if self.dead is not None:
                return "fault"
            seen = [b for b in self.branches.values() if b.last_frame_mono_s is not None]
            if not seen:
                # The ~29 s device reopen (results 37 C.9) lives here.
                waited = now - self.started_mono_s
                return "unknown" if waited < self.grace_s else "fault"
            if any(b.stalled for b in self.branches.values()):
                return "fault"
            return "ok"

    def detail(self) -> dict[str, object]:
        """The `status.camera_detail` object, contract 3.10.

        `faults` and `last_fault` are the two the contract requires of the
        object when it is present; the rest is what the console and the
        results file read.
        """
        last = self.last_fault
        with self._lock:
            branches = {
                name: {
                    "frames": b.frames,
                    "hz": None if b.hz is None else round(b.hz, 2),
                    "stalled": b.stalled,
                    "empty_pulls": b.empty_pulls,
                }
                for name, b in self.branches.items()
            }
            unavailable = self.unavailable
            dead = self.dead
        out: dict[str, object] = {
            "faults": self.fault_count,
            "last_fault": None if last is None else last.line(),
            "branches": branches,
        }
        if unavailable is not None:
            out["unavailable"] = unavailable
        if dead is not None:
            out["dead"] = dead
        return out


# ===========================================================================
# The three instruments
# ===========================================================================


class BranchReader(threading.Thread):
    """One drain thread per appsink, with its counter BEFORE the pull.

    The placement is the point (results 34 recommendation 3, quoted in the
    module docstring): the old app's 10 s line sits after the blocking
    `pull-sample`, so the one line that would say `0.0 Hz` can never print.
    Here the window is closed and reported first, then the pull happens, and
    the pull has a timeout. A branch that has gone quiet therefore prints its
    own `0.0 Hz` once per window, on its own thread, with no watchdog
    involved.

    The wedge itself is still beyond this thread -- at the wedge it is parked
    in the kernel, below the timeout -- which is why `StallWatch` exists and
    why it never touches the codec.
    """

    def __init__(self, backend: Backend, sink: str, health: CameraHealth, clock,
                 cfg: CameraConfig, on_sample=None) -> None:
        super().__init__(name=f"body-camera-{sink}", daemon=True)
        self.backend = backend
        self.sink = sink
        self.health = health
        self.clock = clock
        self.cfg = cfg
        self.on_sample = on_sample
        self._stopping = threading.Event()
        self._window_start = 0.0
        self._window_frames = 0
        self.windows_closed = 0

    def account(self, now_mono_s: float) -> float | None:
        """Close the throughput window if it is due. Returns the rate, or None.

        Separated from `run` so it can be driven directly by a test with a
        fake clock -- and so the one thing that must be true about it, that it
        runs before the pull, is visible in `run` in one line.
        """
        if self._window_start == 0.0:
            self._window_start = now_mono_s
            return None
        elapsed = now_mono_s - self._window_start
        if elapsed < self.cfg.throughput_window_s:
            return None
        hz = self._window_frames / elapsed if elapsed > 0 else 0.0
        self.health.note_rate(self.sink, hz)
        self.windows_closed += 1
        log.info("%s %d frames / %.1fs = %.1f Hz", self.sink, self._window_frames, elapsed, hz)
        self._window_start = now_mono_s
        self._window_frames = 0
        return hz

    def deliver(self, sample: Sample) -> None:
        self._window_frames += 1
        self.health.note_frame(self.sink, len(sample.data), sample.mono_s)
        if self.on_sample is not None:
            try:
                self.on_sample(sample)
            except Exception as exc:  # noqa: BLE001 -- a consumer is not the camera
                log.warning("%s consumer raised: %s", self.sink, exc)

    def step(self) -> Sample | None:
        """One pass of the loop. The ORDER of these two lines is the rule.

        Split out of `run` so a test can drive it once, with a fake clock and
        a fake backend, and assert the order rather than trust the comment --
        which is what results 34's recommendation 3 is about.
        """
        self.account(self.clock.mono())  # BEFORE the pull. See the docstring.
        try:
            sample = self.backend.pull(self.sink, self.cfg.pull_timeout_s)
        except Exception as exc:  # noqa: BLE001
            self.health.note_fault(self.sink, f"pull raised: {type(exc).__name__}: {exc}")
            self._stopping.wait(self.cfg.pull_timeout_s)
            return None
        if sample is None:
            self.health.note_empty_pull(self.sink)
            return None
        self.deliver(sample)
        return sample

    def run(self) -> None:
        while not self._stopping.is_set():
            self.step()

    def stop(self) -> None:
        self._stopping.set()


class BusWatch(threading.Thread):
    """The pipeline's own error channel, which nobody on the Pi was reading.

    "`CameraPipeline` never calls `get_bus()` / `add_signal_watch()`, so
    `GST_MESSAGE_ERROR` from the wedged encoder is thrown away" (results 34
    `:485-487`). This is the cheapest instrument there is and the old app has
    none. A warning is counted and logged; an error is a fault.
    """

    def __init__(self, backend: Backend, health: CameraHealth, *, period_s: float = 0.5) -> None:
        super().__init__(name="body-camera-bus", daemon=True)
        self.backend = backend
        self.health = health
        self.period_s = period_s
        self.warnings = 0
        self._stopping = threading.Event()

    def drain(self) -> int:
        """One pass. Returns the number of FAULTS raised, not messages seen."""
        try:
            messages = self.backend.poll_bus(self.period_s)
        except Exception as exc:  # noqa: BLE001
            self.health.note_fault("bus", f"bus poll raised: {type(exc).__name__}: {exc}")
            return 1
        raised = 0
        for severity, words in messages:
            if severity == "error":
                self.health.note_fault("bus", words)
                raised += 1
            else:
                self.warnings += 1
                log.warning("camera bus warning: %s", words)
        return raised

    def run(self) -> None:
        while not self._stopping.is_set():
            self.drain()
            self._stopping.wait(self.period_s)

    def stop(self) -> None:
        self._stopping.set()


class StallWatch(threading.Thread):
    """The instrument that survives the fault it watches for.

    It reads two floats and calls nothing that can block: no pull, no bus, no
    GStreamer at all. At the wedge the reader thread is parked uninterruptibly
    in `v4l2_m2m_fop_poll` and the process cannot even exit (results 34
    `:292-294`); an instrument that had to ask the pipeline anything would be
    parked with it. This one still reports.

    One fault per stall, not one per tick: a branch that is down stays down,
    and a fault counter that counts ticks is a fault counter nobody can read.
    """

    def __init__(self, health: CameraHealth, clock, cfg: CameraConfig,
                 *, period_s: float = STALL_PERIOD_S) -> None:
        super().__init__(name="body-camera-stall", daemon=True)
        self.health = health
        self.clock = clock
        self.cfg = cfg
        self.period_s = period_s
        self._reported: set[str] = set()
        self._stopping = threading.Event()

    def check(self, now_mono_s: float | None = None) -> list[str]:
        """One pass. Returns the sinks newly reported as stalled this pass."""
        now = self.clock.mono() if now_mono_s is None else now_mono_s
        started = self.health.started_mono_s
        if started is None or self.health.unavailable is not None:
            return []
        newly: list[str] = []
        for name, branch in self.health.branches.items():
            last = branch.last_frame_mono_s
            if last is None:
                # Still inside the device-reopen grace: not a stall yet.
                if now - started < self.cfg.first_frame_grace_s:
                    continue
                quiet, since = now - started, "start"
            else:
                quiet, since = now - last, "the last frame"
            if quiet < self.cfg.stall_s:
                if name in self._reported:
                    self._reported.discard(name)
                    self.health.note_recovered(name)
                    log.warning("%s recovered after a stall", name)
                continue
            if name in self._reported:
                continue
            self._reported.add(name)
            self.health.note_fault(
                name,
                f"stalled: no frame for {quiet:.1f}s since {since} "
                f"(threshold {self.cfg.stall_s:.1f}s)",
                at_mono_s=now,
            )
            newly.append(name)
        return newly

    def run(self) -> None:
        while not self._stopping.is_set():
            try:
                self.check()
            except Exception:  # noqa: BLE001 -- a watchdog is not an app exit
                pass
            self._stopping.wait(self.period_s)

    def stop(self) -> None:
        self._stopping.set()


# ===========================================================================
# The service
# ===========================================================================


class CameraService:
    """The camera the shell owns: one pipeline, two branches, three watches.

    `backend_factory` is the seam. The default builds a `GstBackend`, which
    has never run; a test passes a fake and drives every path above it.
    """

    def __init__(self, cfg: CameraConfig, clock, *, store=None, backend_factory=None) -> None:
        self.cfg = cfg
        self.clock = clock
        self.store = store
        self.health = CameraHealth(clock, grace_s=cfg.first_frame_grace_s)
        self._backend_factory = backend_factory or (lambda: GstBackend(cfg, clock))
        self.backend: Backend | None = None
        self.readers: dict[str, BranchReader] = {}
        self.bus: BusWatch | None = None
        self.stall: StallWatch | None = None
        self.started = False

    # -- the JPEG branch's consumer ----------------------------------------

    def _on_jpeg(self, sample: Sample) -> None:
        """The wire. `FrameStore.offer` keeps the ETag shape and the sequence.

        The capture instant travels with the bytes, so `X-Frame-Ts-Mono` is
        when the app HAD the frame rather than when a poller noticed a file
        change. That is the difference between slice 1's file source and this,
        and it is what makes task 37 C.2 measurable.
        """
        if self.store is not None:
            self.store.offer(sample.data, f"gst:{sample.sink}", sample.mono_s)

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> bool:
        """True if the pipeline is running. False is reported, never raised.

        A camera that could not start must not stop the app: an app that
        exits is not restarted, and the shell's brain link, `/status` and the
        way back all matter more than the camera. `GstUnavailable` is
        `unknown` (nothing looked); anything else is a fault.
        """
        if self.started:
            return True
        backend = self._backend_factory()
        try:
            backend.start()
        except GstUnavailable as exc:
            self.health.note_unavailable(str(exc))
            log.warning(
                "camera not opened: %s. `camera` stays `unknown` -- this box has "
                "not looked at a camera, which is not the same as a fault "
                "(contract 3.10).",
                exc,
            )
            return False
        except Exception as exc:  # noqa: BLE001 -- a real failure IS a fault
            self.health.note_start(self.clock.mono())
            self.health.note_fault("start", f"{type(exc).__name__}: {exc}")
            return False
        self.backend = backend
        self.health.note_start(self.clock.mono())
        self.bus = BusWatch(backend, self.health)
        self.stall = StallWatch(self.health, self.clock, self.cfg)
        for name in BRANCHES:
            on_sample = self._on_jpeg if name == JPEG_SINK else None
            self.readers[name] = BranchReader(
                backend, name, self.health, self.clock, self.cfg, on_sample=on_sample
            )
        for thread in (*self.readers.values(), self.bus, self.stall):
            thread.start()
        self.started = True
        log.info(
            "camera started: %dx%d@%dfps -> lores %dx%d @%.1ffps, JPEG %dx%d (q%d) @%.1ffps; "
            "two branches, never a third (docs/rules/body-camera.md s4)",
            CAM_WIDTH, CAM_HEIGHT, CAM_FPS,
            LORES_WIDTH, LORES_HEIGHT, self.cfg.lores_fps,
            JPEG_WIDTH, JPEG_HEIGHT, self.cfg.jpeg_quality, self.cfg.jpeg_fps,
        )
        return True

    def stop(self) -> None:
        """Readers first, then the pipeline -- `camera_pipeline.py:413-420`.

        THE FOUR JOINS SHARE ONE DEADLINE (task 39 Part B). They used to take
        `timeout=2.0` EACH, which is up to 8 s of a 20 s daemon stop budget
        spent before `set_state(NULL)` -- the call that actually might hang --
        is even reached. The old app does not pay that: it joins its two
        readers and has no bus or stall watch (`camera_pipeline.py:413-420`,
        `:179-184`), so the four-thread join is a cost THIS shell added.

        `JOIN_BUDGET_S` is 1.5 s because `PULL_TIMEOUT_S` is 1.0: a healthy
        reader parked in `pull` notices the stop flag within one pull
        timeout, so 1.0 s is the smallest bound that does not abandon a
        working thread, and 1.5 gives it the deliver callback as well. What
        is left of the shell's 3.0 s `camera` bound is for the pipeline.

        UNTESTED ON THIS BOX: what `set_state(NULL)` costs. There is no
        GStreamer on gx10-1, so the split of the 3.0 s between these joins
        and that call has never been measured -- which is exactly why the
        shell now logs the step's duration by name. `time.monotonic` and not
        `self.clock`: this is a wall bound on a `join`, not a measurement,
        and a fake clock that does not advance must not turn it into four
        full-length joins.
        """
        started = time.monotonic()
        for thread in (*self.readers.values(), self.bus, self.stall):
            if thread is not None:
                thread.stop()
        deadline = started + JOIN_BUDGET_S
        for thread in (*self.readers.values(), self.bus, self.stall):
            if thread is not None and thread.is_alive():
                thread.join(timeout=max(0.0, deadline - time.monotonic()))
        alive = [
            t.name
            for t in (*self.readers.values(), self.bus, self.stall)
            if t is not None and t.is_alive()
        ]
        # THE TWO HALVES, SEPARATED IN THE JOURNAL. The shell's teardown log
        # names the step (`camera`); this names WHICH HALF of it, because the
        # two suspects live here and cannot be told apart from outside: the
        # threads (which this box can drive) and `set_state(NULL)` (which it
        # cannot). If the second line below is missing from a window's
        # journal, the pipeline is what hung, and that is the whole answer.
        log.info(
            "camera teardown: threads joined in %.3fs%s; calling set_state(NULL)",
            time.monotonic() - started,
            f", STILL RUNNING: {', '.join(alive)}" if alive else "",
        )
        pipeline_started = time.monotonic()
        if self.backend is not None:
            try:
                self.backend.stop()
            except Exception:  # noqa: BLE001
                pass
        log.info(
            "camera teardown: pipeline stopped in %.3fs",
            time.monotonic() - pipeline_started,
        )
        self.readers = {}
        self.bus = None
        self.stall = None
        self.backend = None
        self.started = False

    # -- what the status frame and the local surface read -------------------

    def state(self) -> str:
        return self.health.state()

    def snapshot(self) -> dict[str, object]:
        detail = self.health.detail()
        detail["state"] = self.state()
        detail["started"] = self.started
        detail["pipeline"] = self.backend.description if self.backend is not None else None
        return detail

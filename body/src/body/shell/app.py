"""The shell, assembled: five parts, one process, and nothing that exits.

    config      what the robot's `.env` and the environment say (config.py)
    journal     lines under this app's OWN identifier (journal.py)
    clock       CLOCK_MONOTONIC, and an opinion about the wall clock (clock.py)
    frames      the JPEG source and the sequence (framesource.py)
    camera      two branches, and the instruments the Pi never had (camera.py)
    link        the /robot socket, verified and backed off (link.py)
    http        latest.jpg with the new headers, and the way back (httpapi.py)
    motion      the neck: the gaze consumer, the tick, `pose` out (motion/)
    eyes        the USB LED eyes, on their own thread, fail-soft (eyes.py)

WHAT IT DOES NOT TOUCH, ON PURPOSE

  No ALSA, and no `reachy_mini` in THIS module or at any module scope in the
  package: `body/pyproject.toml` declares no dependency and
  `tests/body/test_shell_packaging.py` checks it. The SDK reaches the motion
  system as two INJECTED halves (`robot_sink` and `head_pose_factory`,
  `motion/head.py`'s seam), built by `main()` through `motion/sdk.py` -- the
  one module allowed to say the name, inside a function, behind
  `try/except ImportError`, exactly as `shell/camera.py` says `gi`. So this
  package can command a robot it cannot import, and a box with no SDK still
  starts the shell and runs everything else.

  With no sink given, `BODY_MOTION=1` starts nothing and says so, because a
  tick over no sink is the healthy-rate-over-a-frozen-robot fault
  `motion_detail` exists to make visible. `/status` carries `motion_seam`:
  whether motion was asked for, whether it started, why not if it did not,
  and WHICH pose factory is wired -- read off the running manager.

  Task 37 B.3: "running the shell instead of the old app is a measurement
  window, not a switch." The daemon takes the robot lock before it spawns any
  app, so the lock is held either way; this app uses almost nothing the lock
  protects.

  ALMOST, AND LESS SO EACH SLICE. Slice 2 adds the camera -- `BODY_CAMERA=1`,
  off by default, and off on every box that is not Ryan's robot inside an
  announced window. `import body.shell.camera` costs nothing and imports no
  GStreamer: the `gi` import is inside a function in that module, so a box
  without it (gx10-1, every developer machine) starts the shell, serves
  `/status` and `/healthz`, runs its brain link, and reports `camera:
  unknown` -- the value contract 3.10 reserves for a checker that could not
  run.

  -- and the neck, `BODY_MOTION=1`, off by default for the same reasons and
  one more: with it on this app commands the servos.

  -- and the eyes, `BODY_EYES`, which is ON by default and is the one switch
  in this shell that is. They take no lock, no camera and no motor, and on a
  box with no board the controller disables itself and the shell is
  bit-identical to one built without it. `shell/config.py` carries the whole
  argument; the short form is that window 5 asks Ryan to judge how NATURAL
  the head looks, black eyes are the confound that judgement must not carry,
  and a default of off would make that turn on a key being remembered.

  The consequence to say out loud, because it is the whole cost of the
  window: while this app is the current app, the robot does not listen and
  does not speak. From slice 2 it sees (window 2) and moves (window 3), and
  from window 5 its eyes are lit. Everything else the old app does is off,
  which is what makes the measurement clean, and it is why the slice ends
  with the old app running again.
"""

from __future__ import annotations

import logging
import os
import threading
from typing import Any

from .. import frames as protocol
from ..motion import consumer as motionframes
from ..motion import gaze as gazemod
from ..motion import head as headmod
from ..motion import idle as idlemod
from ..motion.manager import MovementManager
from ..motion.pose_out import PoseReporter
from ..motion.sdk import close_robot_sink, qualified_name
from . import camera as cameramod
from . import clock as clockmod
from . import config as configmod
from . import eyes as eyesmod
from . import framesource, httpapi, journal
from . import teardown as teardownmod
from .link import BrainLink, StatusReporter

log = logging.getLogger("body.app")

#: The app name, which is ALSO the entry point name, the distribution name
#: and the package directory. They are one string on purpose -- see
#: `body/README.md` and the report for why each of the four wants it.
APP_NAME = "body"


#: THE STOP'S BUDGET, AND WHY IT IS 10 SECONDS AND NOT 20.
#:
#: The daemon sends SIGINT and kills the process tree 20 s later
#: (`09-manager-restart.txt`, results 37 B.1). 20 s is therefore the FAILURE
#: line, not the target, and a budget set at the failure line has no margin
#: for the things this box cannot measure: a Pi already carrying the camera
#: at 15 fps and ~3.45 MB/s on the brain link (results 38 F.27), a
#: `Gst.Element.set_state(NULL)` that has never run here, and an SDK teardown
#: that this package has never watched. Half the daemon's budget leaves a
#: factor of two for all of it at once.
#:
#: The second half of the argument is the one the daemon does not state. The
#: daemon holds the robot lock across the whole stop, so every second of
#: teardown is a second in which the robot HAS NO APP -- and slice 3's
#: windows each end with a stop followed by the old app coming back. Results
#: 38 F.29 measured what that costs when it goes wrong: 3 min 44 s. A stop
#: that takes 19 "successful" seconds is still a robot that is dark for 19 s
#: on every window. 10 s is where a stop is a beat rather than an outage.
#:
#: Why not smaller: `motion.stop()` PARKS THE HEAD, which is a real physical
#: movement (`ParkVoice`), measured at ~1 s on the robot (results 38 F.29:
#: "Stopping MovementManager" and "Movement loop stopped" one second apart).
#: Cutting that short leaves the head wherever it was pointing for the next
#: app to inherit -- the same fault the eyes' known-state rule exists to stop
#: (results 38 F.28). So the floor is set by the one step that moves metal,
#: and its share is 3.5 s: three and a half times the measured cost.
TEARDOWN_BUDGET_S = 10.0

#: Each step's share of `TEARDOWN_BUDGET_S`. THEY SUM TO IT EXACTLY, and
#: `teardown.validate_plan` refuses a plan where they do not -- so a step
#: added here (Part D's audio, say) must TAKE its seconds from a step that
#: has them, in the same diff, rather than quietly raising the total.
#:
#: What each number is for:
#:
#:   status     0.25  `Event.set()`. A tenth of a second would do.
#:   link       0.50  `Event.set()` plus a websocket `close()`, the only
#:                    socket close in the list that can meet a peer that is
#:                    not answering.
#:   pose_out   0.25  `Event.set()`.
#:   motion     3.50  the park (above), then two 2 s joins. The manager's own
#:                    worst case is ParkVoice.MAX_DURATION_S + 0.5 + 2 + 2 =
#:                    9.5 s, which on its own would eat half the daemon's
#:                    budget; this is the outer bound that says no. Measured
#:                    cost ~1 s.
#:   eyes       1.50  a 0.2 s fade set, a 0.3 s settle, a serial write and a
#:                    join; the worker's own poll is 0.5 s (eyes.py POLL_S).
#:   poller     0.25  `Event.set()`, and it does NOT join -- so the suspicion
#:                    that the frame poller hangs the stop is refuted by
#:                    `framesource.FramePoller.stop` itself.
#:   camera     3.00  the only step with an unbounded call under it:
#:                    `Gst.Element.set_state(NULL)` on a live pipeline with a
#:                    hardware JPEG encoder (camera.py `GstBackend.stop`).
#:                    `CameraService.stop` now shares ONE 1.5 s deadline
#:                    across its four thread joins (it used to allow 2 s
#:                    each, i.e. 8 s), which leaves ~1.5 s inside this bound
#:                    for the pipeline itself. Neither half has ever run on
#:                    this box.
#:   http       0.50  `shutdown()` returns within one `serve_forever` poll
#:                    interval (0.5 s, CPython's default) and `server_close()`
#:                    joins nothing, because `daemon_threads = True` makes
#:                    `socketserver._Threads.append` drop every handler
#:                    thread. Bounded by construction; the number is a
#:                    backstop, not an expectation.
#:   journal    0.25  one `socket.close()`. It runs after the summary line,
#:                    because a line logged after it lands on stdout under
#:                    the daemon's identity (results 37 B.1.2).
def _nothing_to_stop() -> None:
    """The run for a step whose component is not there on this box.

    Not `None` and not a skipped step: the plan is the same nine steps
    everywhere, so the bounds sum to the budget everywhere and the journal's
    teardown table has one shape. Whether a component EXISTS is `/status`'s
    question, and it answers it while the app is still up.
    """


TEARDOWN_BOUNDS_S: dict[str, float] = {
    "status": 0.25,
    "link": 0.50,
    "pose_out": 0.25,
    "motion": 3.00,
    # The SDK's client disconnect, its own step so the hypothesis is a line with
    # a duration rather than the summary's absence. Its 0.50 s comes OUT OF
    # motion's 3.50, which stays comfortably above the ~1 s the head park was
    # measured at -- the budget sums to 10.00 exactly and `validate_plan`
    # refuses it otherwise, so a new step has to take its seconds from a step
    # that has them. This one takes them from the step it follows.
    "sdk": 0.50,
    "eyes": 1.50,
    "poller": 0.25,
    "camera": 3.00,
    "http": 0.50,
    "journal": 0.25,
}


class BodyShell:
    """One instance per process. `start()` is non-blocking, `wait()` blocks."""

    def __init__(
        self,
        cfg: configmod.Config | None = None,
        *,
        version: str = "0.0.0",
        clock=None,
        connect=None,
        spawn=None,
        camera_backend=None,
        robot_sink=None,
        head_pose_factory=None,
        motion_seam_error: str | None = None,
        install_logging: bool = True,
    ) -> None:
        self.cfg = cfg or configmod.load()
        self.name = APP_NAME
        self.version = version
        self.clock = clock or clockmod.Clock()
        self.spawn = spawn or httpapi.DEFAULT_SPAWN
        self.state = protocol.BodyState()
        self.journal_writer: journal.JournalWriter | None = None
        if install_logging:
            self.journal_writer = journal.install(
                self.cfg.syslog_identifier,
                socket_path=self.cfg.journal_socket,
                level=self.cfg.log_level,
            )
        # The camera, when it is on, IS the frame source: the frames arrive
        # on the pipeline's own drain thread, so there is nothing to poll and
        # `FramePoller` does not run. `BODY_FRAME_SOURCE` still works and is
        # what slice 1 used; the camera wins when both are set, and the log
        # line says so rather than leaving two sources looking equal.
        if self.cfg.camera_enabled:
            if self.cfg.frame_source not in ("", "none"):
                log.warning(
                    "BODY_CAMERA=1 and BODY_FRAME_SOURCE=%r are both set; the "
                    "camera is the source and %r is ignored.",
                    self.cfg.frame_source,
                    self.cfg.frame_source,
                )
            source: framesource.FrameSource = framesource.PushSource(
                cameramod.JPEG_SINK
            )
        else:
            source = framesource.build(self.cfg.frame_source)
        self.frames_store = framesource.FrameStore(source, self.clock)
        self.poller = framesource.FramePoller(self.frames_store)
        self.camera: cameramod.CameraService | None = None
        if self.cfg.camera_enabled:
            self.camera = cameramod.CameraService(
                cameramod.CameraConfig(
                    lores_fps=self.cfg.camera_lores_fps,
                    jpeg_fps=self.cfg.camera_jpeg_fps,
                    jpeg_quality=self.cfg.camera_jpeg_quality,
                    stall_s=self.cfg.camera_stall_s,
                    first_frame_grace_s=self.cfg.camera_first_frame_grace_s,
                ),
                self.clock,
                store=self.frames_store,
                backend_factory=camera_backend,
            )
        #: The motion system, when there is one. `None` on this box and on
        #: any body that has not started a `MovementManager`, which is why
        #: `status.motion` is `unknown` and `motion_detail` is ABSENT rather
        #: than zero. Task 38 D.1 lifted the motion package and its health
        #: surface; D.2 and D.3 are what set this, when the gaze consumer and
        #: `pose` out give the tick something to do. Typed loosely on purpose:
        #: anything with `.health.state()` and `.health.detail()` satisfies
        #: the only thing this module asks of it.
        self.motion: Any = None
        self.gaze: gazemod.GazeConsumer | None = None
        self.glances: idlemod.GlanceDriver | None = None
        self.motion_frames: motionframes.MotionFrames | None = None
        self.pose_out: PoseReporter | None = None
        #: Why the seam is not there, when `main()` tried to build one and
        #: could not. `None` means either "motion is off" or "it worked" --
        #: `motion_seam()` reports those two apart, this string only carries
        #: the reason.
        self._motion_seam_error = motion_seam_error
        #: The LED eyes (task 38 window 5). Built BEFORE the motion system,
        #: because `_build_motion` wires them onto the manager's emotion hook
        #: and into the frame router -- an eyes object that arrived after
        #: would be an observer nobody registered, which is the family this
        #: slice keeps finding. `None` only when `BODY_EYES` is off; with it
        #: on there is always a controller, and on a box with no board that
        #: controller disables itself and says why on `/status`.
        self.eyes: eyesmod.EyesController | None = None
        if self.cfg.eyes_enabled:
            self.eyes = eyesmod.EyesController(
                port=self.cfg.eyes_port,
                idle_rgb=self.cfg.eyes_idle_rgb,
                fade_in_s=self.cfg.eyes_fade_in_s,
                hold_s=self.cfg.eyes_hold_s,
                decay_s=self.cfg.eyes_decay_s,
            )
        if self.cfg.motion_enabled:
            self._build_motion(robot_sink, head_pose_factory)
        link_kwargs = {"state": self.state}
        if connect is not None:
            link_kwargs["connect"] = connect
        self.link = BrainLink(
            self.cfg,
            self.clock,
            on_frame=self._on_brain_frame,
            on_disconnect=self._on_link_down,
            **link_kwargs,
        )
        if self.motion is not None:
            self.pose_out = PoseReporter(
                self.motion,
                self.link.send,
                protocol.pose,
                self.clock,
                on_poll=self._tick_gaze,
                period_s=self.cfg.pose_period_s,
            )
        self.status = StatusReporter(self.cfg, self.health, self.link.send)
        self.robot_sink = getattr(self, "robot_sink", None)
        self.http_server = None
        self._http_error: str | None = None
        #: What the last `stop()` did, step by step: `None` until one runs.
        #: `main()` reads `.abandoned` off it to decide whether this process
        #: may take the normal interpreter exit -- see `main.py`.
        self.teardown_report: teardownmod.Report | None = None
        self._stopped = threading.Event()
        #: Held for the whole of `stop()`. A SECOND caller does not return
        #: until the first teardown has finished and `teardown_report` is
        #: set. On the robot the two callers are the signal handler and
        #: `main()`'s `finally`, and the handler runs on the main thread, so
        #: they are already ordered -- but `POST /app/restart-previous` and
        #: any future caller are not, and `main()` reads the report to decide
        #: whether the process may take the normal exit. A second caller that
        #: returned early would read `None` and skip that decision while the
        #: first teardown was still running.
        self._stop_lock = threading.Lock()
        self._clock_watch = threading.Thread(
            target=self._watch_clock, name="body-clock", daemon=True
        )

    # -- the neck (task 38 Part D) ------------------------------------------

    def _build_motion(self, robot_sink, head_pose_factory=None) -> None:
        """The motion stack, when `BODY_MOTION` is on. Off, none of it exists.

        The order is the wiring: a `GazeConsumer` over the SAME `BodyState`
        the link applies frames into, a `MovementManager` whose
        `camera_worker` slot IS that consumer (which is the seam
        `AttentionVoice` reads every tick, `voices.py:1297-1311`), and a
        `MotionFrames` router over both.

        BOTH HALVES OF THE SDK SEAM ARE INJECTED AND BOTH COME FROM `main()`,
        which builds them through `body.motion.sdk.build_motion_seam()` when
        `BODY_MOTION` is on -- that call is the caller this docstring used to
        name and did not have (fixed 2026-09-15, see `main.py`):

          * `robot_sink` -- `reachy_mini.ReachyMini` on the robot. No
            default: there is no `reachy_mini` here and there never will be
            (`body/pyproject.toml` declares nothing), so `BODY_MOTION=1` with
            no sink starts NOTHING and says so rather than running a tick
            over nothing.
          * `head_pose_factory` -- `reachy_mini.utils.create_head_pose` on
            the robot, and `None` everywhere else, which leaves
            `MovementManager`'s own default: the pure-stdlib stand-in in
            `motion/head.py`, whose composition is recorded UNTESTED and has
            never driven a motor. The robot gets the SDK's because the SDK's
            is the only one that ever has. Which one actually ran is on
            `/status` under `motion_seam` -- read off the manager, not off
            the argument.
        """
        if robot_sink is None:
            log.error(
                "%s is set but no robot sink was given%s: the motion system is "
                "NOT started and status.motion stays `unknown`. A tick over no "
                "sink would report a healthy send rate over a robot that does "
                "not exist, which is the exact fault motion_detail exists for.",
                "BODY_MOTION",
                f" ({self._motion_seam_error})" if self._motion_seam_error else "",
            )
            return
        #: Kept so the teardown can disconnect it explicitly. Until the `sdk`
        #: step existed this was constructed and closed nowhere, so the SDK's
        #: own `__del__` ran it at interpreter exit -- see `close_robot_sink`.
        self.robot_sink = robot_sink
        self.gaze = gazemod.GazeConsumer(self.state)
        self.glances = idlemod.GlanceDriver(None)
        manager_kwargs = {}
        if head_pose_factory is not None:
            manager_kwargs["head_pose_factory"] = head_pose_factory
        manager = MovementManager(robot_sink, camera_worker=self.gaze, **manager_kwargs)
        self.motion = manager
        if self.eyes is not None:
            # The old app's own wiring (`RRRobot main.py:253`), onto a hook
            # that until now had no writer in this package at all: fired on
            # every `queue_emotion` bump and deliberately NOT on
            # `queue_emotion_set`, so "the eyes react once per bump, not on
            # every sustain tick" (`manager.py:407-411`). The manager already
            # guards the callback, and `express` is a bounded enqueue that
            # cannot raise -- two layers, because this runs on the frame path.
            manager.set_on_emotion(self.eyes.express)
        self.motion_frames = motionframes.MotionFrames(
            manager=manager,
            gaze=self.gaze,
            glances=self.glances,
            clock=self.clock,
            eyes=self.eyes,
        )

    def _tick_gaze(self) -> None:
        """Contract 4.10's deadlines, evaluated once per pose poll (~47 Hz).

        The timestamp is wire-shaped and is this body's own wall clock,
        because every deadline in 4.10 runs from a `ts` the BRAIN wrote
        (invariant 14) and the two have to be in one domain to be compared.
        A body whose wall clock has not synced measures these against a clock
        that may step; `clock.wall_clock_synced()` is what says so, and the
        step itself is already logged with its size by `_watch_clock`.
        """
        if self.gaze is not None:
            self.gaze.tick(protocol.iso_ms())

    def _on_brain_frame(self, frame: dict) -> None:
        """Every applied inbound frame, after `frames.apply` has seen it."""
        if self.motion_frames is not None:
            self.motion_frames.handle(
                frame, beeps_enabled=self.state.beeps_enabled
            )

    def _on_link_down(self) -> None:
        """The socket died: end any `gaze.hold` at once (contract 4.10.3)."""
        if self.gaze is not None:
            self.gaze.on_link_down()

    # -- what the status frame and the local surface read -------------------

    def health(self) -> dict:
        """The seven fields of contract 3.10, and where each one comes from.

        `audio` is `unknown` and will stay `unknown` until slice 3 opens it.
        That is not a placeholder: this app opens no audio, so it has not
        looked, and "a checker that could not run reports unknown, never ok"
        is the rule the enum exists for.

        `motion` now has a real checker -- a fault counter, sends attempted
        against sends acknowledged, and a stall watch on both the tick and
        the send path (task 38 D.1, `body/motion/health.py`) -- but only once
        a `MovementManager` has been started and `self.motion` set. Until
        then it reports `unknown` and `motion_detail` is absent, for exactly
        the reason the camera's is: a body with no motion system has no fault
        count, and a zero would read as "looked, found nothing wrong".

        `camera` now has one that watches a pipeline rather than a file
        (brief C.4), and it reports `unknown` in the two cases where nothing
        has looked: the camera is off, or GStreamer is not importable here.
        `camera_detail` is the optional object contract 3.10 gained on
        2026-09-14, and it is ABSENT -- not empty -- when there is no camera.
        """
        health = {
            "app_version": self.version,
            "uptime_s": self.clock.uptime_s(),
            "brain_reachable": self.link.connected,
            "camera": (
                self.camera.state()
                if self.camera is not None
                else self.frames_store.camera_state(self.cfg.camera_stale_s)
            ),
            "audio": "unknown",
            "motion": (
                "unknown" if self.motion is None else self.motion.health.state()
            ),
            "reconnects": self.link.stats.reconnects,
        }
        if self.camera is not None:
            health["camera_detail"] = self.camera.health.detail()
        if self.motion is not None:
            health["motion_detail"] = self.motion.health.detail()
        return health

    def motion_seam(self) -> dict:
        """WHICH sink and WHICH pose factory are wired, read off the manager.

        Not off the arguments `__init__` was given: "what was passed" and
        "what is running" are different facts, and the one a measurement
        window needs is the second. A window reads this from gx10-1 with

            curl -s http://192.168.88.2:8765/status | \
                python3 -c 'import json,sys; \
                print(json.load(sys.stdin)["motion_seam"])'

        and learns, without ssh, whether the head that is (or is not) moving
        is being driven through the SDK's forward kinematics or through this
        package's stdlib stand-in.

        `head_pose_factory_is_the_stdlib_standin` is an identity check
        against the one function that fact is about, not a guess from the
        name: the stand-in in `motion/head.py` is UNTESTED against hardware
        (`head.py`, "UNITS, AND WHAT IS UNTESTED"), so "was it that one" has
        to be answerable exactly.
        """
        seam: dict[str, object] = {
            "enabled": self.cfg.motion_enabled,
            "started": self.motion is not None,
            "error": self._motion_seam_error,
            "robot_sink": None,
            "head_pose_factory": None,
            "head_pose_factory_is_the_stdlib_standin": None,
        }
        if self.motion is not None:
            factory = self.motion.head_pose_factory
            seam["robot_sink"] = qualified_name(type(self.motion.current_robot))
            seam["head_pose_factory"] = qualified_name(factory)
            seam["head_pose_factory_is_the_stdlib_standin"] = (
                factory is headmod.create_head_pose
            )
        return seam

    def eyes_detail(self) -> dict:
        """What a window reads to know whether the eyes are alive.

        ON THE LOCAL SURFACE ONLY, and deliberately not a field on the frozen
        v2 `status` frame. The `sfx` counter's reasoning applies exactly
        (`motion/consumer.py`): a frozen-contract field costs schema, prose,
        conformance in both directions and a CHANGE-LOG line, which is the
        right price for a health surface that outlives the slice and the wrong
        price for one whose job is to tell window 5 that the eyes lit. So this
        rides beside `camera_pipeline`, `motion_seam` and `pose_out`, and
        `health()` -- which IS the wire's -- is untouched.

            curl -s http://192.168.88.2:8765/status | \\
                python3 -c 'import json,sys; print(json.load(sys.stdin)["eyes"])'

        `state` is `ok` when the port is open and writes are landing, `fault`
        when it opened and writes have started failing (a device that went
        away mid-window), `disabled` when there is nothing to drive and
        `error` says which of the three reasons, and `unknown` while the
        worker is still opening -- the value a checker that has not finished
        looking reports, never `ok`.
        """
        if self.eyes is None:
            return {
                "enabled": False,
                "state": "unknown",
                "error": "BODY_EYES is off; no controller was built",
            }
        detail: dict[str, Any] = {"enabled": True}
        detail.update(self.eyes.snapshot())
        return detail

    def snapshot(self) -> dict:
        writer = self.journal_writer
        return {
            "app": self.name,
            "version": self.version,
            "pid": os.getpid(),
            "health": self.health(),
            "clock": self.clock.snapshot(),
            "link": self.link.snapshot(),
            "camera": self.frames_store.snapshot(self.cfg.camera_stale_s),
            "camera_pipeline": None if self.camera is None else self.camera.snapshot(),
            "journal": {
                "identifier": self.cfg.syslog_identifier,
                "socket": self.cfg.journal_socket,
                "degraded": writer.degraded if writer else None,
                "degraded_reason": writer.degraded_reason if writer else None,
                "sent": writer.sent if writer else None,
                "fell_back": writer.fell_back if writer else None,
            },
            "http": {
                "port": self.cfg.http_port,
                "keepalive": self.cfg.http_keepalive,
                "bound": self.http_server is not None,
                "error": self._http_error,
                "routes": list(httpapi.ROUTES),
            },
            "motion": (
                None if self.motion_frames is None else self.motion_frames.snapshot()
            ),
            "motion_seam": self.motion_seam(),
            "eyes": self.eyes_detail(),
            "pose_out": None if self.pose_out is None else self.pose_out.snapshot(),
            "status_frame": self.status.last_frame,
            "config": self.cfg.masked_summary(),
        }

    # -- the clock watcher --------------------------------------------------

    def _watch_clock(self) -> None:
        """Log every step of the wall clock, with its size.

        One line per step, and the +5 h 21 m one will appear in the journal of
        every boot that follows a power cut. That line is the evidence a
        reader needs to know which of the timestamps around it mean anything.
        """
        while not self._stopped.is_set():
            try:
                step = self.clock.poll()
                if step is not None:
                    log.warning(
                        "wall clock stepped by %+.3fs (%s -> %s); monotonic "
                        "timestamps are unaffected, wall_clock_synced=%s",
                        step.delta_s,
                        clockmod.iso_ms_from_epoch(step.from_wall_s),
                        clockmod.iso_ms_from_epoch(step.to_wall_s),
                        self.clock.wall_clock_synced(),
                    )
            except Exception:  # noqa: BLE001 -- a clock read is not an app exit
                pass
            self._stopped.wait(max(0.05, self.cfg.tick_s))

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> None:
        log.info(
            "%s %s starting: pid=%d python=%s",
            self.name,
            self.version,
            os.getpid(),
            ".".join(str(p) for p in __import__("sys").version_info[:3]),
        )
        log.info("config: %s", self.cfg.masked_summary())
        if self.journal_writer is not None and self.journal_writer.degraded:
            log.warning(
                "journald socket unavailable (%s): these lines are going to "
                "stdout, where the daemon re-emits them under ITS identity "
                "(results 37 B.1.2). journalctl -t %s will find nothing.",
                self.journal_writer.degraded_reason,
                self.cfg.syslog_identifier,
            )
        try:
            self.http_server, _ = httpapi.serve(self)
            log.info(
                "local surface on %s:%d (%s)",
                self.cfg.http_host,
                self.cfg.http_port,
                ", ".join(httpapi.ROUTES),
            )
        except OSError as exc:
            # Port 8765 taken means the old app is still up (B.1.5). Say so
            # and keep running: an app that exits is not restarted.
            self._http_error = f"{type(exc).__name__}: {exc}"
            log.error(
                "could not bind %s:%d (%s) -- is the old app still running? "
                "Carrying on with no local surface.",
                self.cfg.http_host,
                self.cfg.http_port,
                self._http_error,
            )
        if self.camera is not None:
            if self.cfg.old_app_camera.get(configmod.ENV_OWN_CAMERA):
                # Not an error: the daemon runs one app at a time, so only one
                # of the two can be holding v4l2. It is written down because
                # the day that stops being true it is "a camera nobody owns"
                # (docs/rules/body-camera.md section 1).
                log.info(
                    "the old app's %s is %r in %s; the shell owns the camera "
                    "while it is the current app, and the daemon runs one app "
                    "at a time.",
                    configmod.ENV_OWN_CAMERA,
                    self.cfg.old_app_camera[configmod.ENV_OWN_CAMERA],
                    self.cfg.env_file,
                )
            self.camera.start()
        if self.cfg.motion_enabled and self.motion is None:
            # Said again HERE, next to the start banner and after the journal
            # socket is open, because `main()`'s copy of this line is emitted
            # before `journal.install` and lands under the daemon's identity
            # instead of this app's. A window that greps `journalctl -t
            # hexapod-body` for why the head is still must find it.
            log.error(
                "BODY_MOTION is on and the motion system is NOT running%s. "
                "THE HEAD WILL NOT MOVE. Everything else (the local surface, "
                "the brain link, the way back) is up; /status carries the "
                "reason under `motion_seam`.",
                f": {self._motion_seam_error}" if self._motion_seam_error else "",
            )
        if self.motion is not None:
            log.info("motion seam: %s", self.motion_seam())
            self.motion.start()
        if self.eyes is not None:
            # Non-blocking BY CONSTRUCTION: the port is resolved, opened,
            # handshaken and configured on the eyes' own worker thread, so
            # nothing here waits on a serial device and this line cannot
            # delay `/status` or the brain link. The old app opened it inline
            # and paid ~1.05 s of firmware settle time in its start path
            # (`RRRobot main.py:899-903`). The outcome lands on `/status`
            # under `eyes`, and a failed open logs itself at WARNING.
            self.eyes.start()
        if self.pose_out is not None:
            self.pose_out.start()
        self.poller.start()
        self._clock_watch.start()
        self.link.start()
        self.status.start()

    def wait(self) -> None:
        """Block until `stop()`. The process lives here."""
        while not self._stopped.is_set():
            self._stopped.wait(1.0)

    # -- the stop, and its budget --------------------------------------------

    def _teardown_plan(self) -> list[teardownmod.Step]:
        """The nine steps, in order, each with its share of the budget.

        ALWAYS NINE, whether or not the component exists. A step whose
        component is absent runs a no-op, which costs one thread start
        (tens of microseconds) and buys two things: the bounds still sum to
        `TEARDOWN_BUDGET_S` exactly on every box and every configuration, and
        the journal's teardown table has the SAME SHAPE on the robot as it
        does here -- so a window compares two runs row by row instead of
        matching names.

        THE ORDER IS NOT ARBITRARY and is unchanged from the hand-written
        stop this replaced:

          status, link  -- stop talking to the brain before anything it
                           describes goes away.
          pose_out      -- the reader of the manager, before the manager.
          motion        -- parks the head. The only step that moves metal.
          eyes          -- AFTER the manager, so no emotion bump can arrive
                           at a stopping controller (results 38 F.28).
          poller, camera, http -- the frame path, source-ward: nothing new
                           arrives, then the pipeline goes, then the surface
                           that served it.
          journal       -- last, and after the summary line. See
                           `after_summary` in teardown.py.
        """
        bounds = TEARDOWN_BOUNDS_S

        def _http_stop() -> None:
            self.http_server.shutdown()
            self.http_server.server_close()

        def _sdk_close() -> None:
            # After `motion`, because the manager must stop sending to the sink
            # before the sink is disconnected; before interpreter exit, which is
            # the whole point. `close_robot_sink` explains why this is
            # `client.disconnect()` and not the context manager's `__exit__`.
            log.info("teardown: %s", close_robot_sink(self.robot_sink))

        def _step(name: str, owner, call, **kw) -> teardownmod.Step:
            return teardownmod.Step(
                name=name,
                bound_s=bounds[name],
                run=call if owner is not None else _nothing_to_stop,
                owner=owner,
                **kw,
            )

        return [
            _step("status", self.status, self.status.stop),
            _step("link", self.link, self.link.stop),
            _step("pose_out", self.pose_out, self.pose_out.stop if self.pose_out else None),
            _step("motion", self.motion, self.motion.stop if self.motion else None),
            _step("sdk", self.robot_sink, _sdk_close),
            _step("eyes", self.eyes, self.eyes.stop if self.eyes else None),
            _step("poller", self.poller, self.poller.stop),
            _step("camera", self.camera, self.camera.stop if self.camera else None),
            _step("http", self.http_server, _http_stop),
            _step(
                "journal",
                self.journal_writer,
                self.journal_writer.close if self.journal_writer else None,
                after_summary=True,
            ),
        ]

    def stop(self) -> None:
        """Idempotent, because it is called twice on the normal path.

        The daemon sends SIGINT (`09-manager-restart.txt`); the handler stops
        the shell, `wait()` returns, and `main()`'s `finally` stops it again.
        Without this guard the second call logs AFTER the journal socket has
        been closed, so the last line of every clean run fell back to stdout
        -- where the daemon re-emits it under its own identity, which is
        exactly the thing this app exists to stop doing. Caught by the
        installed-wheel smoke run, not by a unit test.

        WHAT CHANGED IN SLICE 3, AND WHY (results 38 F.29, task 39 Part B).
        This used to be nine calls in a row with no timing and no bound, and
        the first one that did not return took the whole process past the
        daemon's 20 s -- SIGKILL, `"Process exited with code -9"`, the daemon
        left holding the app in ERROR, and the next `start-app` silently not
        taking. The journal could not even say WHICH call, because nothing
        after `motion.stop()` logged anything at all.

        Now every step is timed, bounded and logged by name, and a step that
        overruns is abandoned on its own daemon thread rather than waited
        for. `teardown.py` carries the argument for abandoning; the bounds
        and the argument for the 10 s budget are at the top of this module.
        The report is kept on `self.teardown_report` so `main()` can decide
        whether the process may exit normally -- see `main.py`.
        """
        with self._stop_lock:
            if self._stopped.is_set():
                return
            log.info("%s stopping (uptime %.1fs)", self.name, self.clock.uptime_s())
            self._stopped.set()
            self.teardown_report = teardownmod.run_plan(
                self._teardown_plan(), budget_s=TEARDOWN_BUDGET_S, logger=log
            )

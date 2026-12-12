"""The shell, assembled: one process, and nothing that exits.

    config      what the robot's `.env` and the environment say (config.py)
    journal     lines under this app's OWN identifier (journal.py)
    clock       CLOCK_MONOTONIC, and an opinion about the wall clock (clock.py)
    frames      the JPEG source and the sequence (framesource.py)
    camera      two branches, and the instruments the Pi never had (camera.py)
    link        the /robot socket, verified and backed off (link.py)
    http        latest.jpg with the new headers, and the way back (httpapi.py)
    motion      the neck: the gaze consumer, the tick, `pose` out (motion/)
    eyes        the USB LED eyes, on their own thread, fail-soft (eyes.py)
    audio       the ears and the voice: one duplex socket, the device's own
                playback position, one mute (audio.py, sfx.py)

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

  ALMOST, AND LESS SO EACH SLICE. Slice 2 adds the camera -- `BODY_CAMERA`,
  off by default through slices 2 and 3 and ON by default since slice 4
  (task 40 B.1: the shell is the robot's app, so the switches are the
  configuration and `shell/config.py` carries the whole argument). `import
  body.shell.camera` costs nothing and imports no GStreamer: the `gi` import
  is inside a function in that module, so a box without it (gx10-1, every
  developer machine) starts the shell, serves `/status` and `/healthz`, runs
  its brain link, and reports `camera: unknown` -- the value contract 3.10
  reserves for a checker that could not run.

  -- and the neck, `BODY_MOTION`, off by default for the same reasons and one
  more (with it on this app commands the servos), and on by default since
  slice 4 for the camera's: a box with no SDK still starts, logs one ERROR
  and runs no motion system at all.

  -- and the eyes, `BODY_EYES`, ON by default, and through slices 2 and 3 the
  one switch in this shell that was. They take no lock, no camera and no
  motor, and on a box with no board the controller disables itself and the
  shell is bit-identical to one built without it. `shell/config.py` carries
  the whole argument; the short form is that window 5 asks Ryan to judge how
  NATURAL the head looks, black eyes are the confound that judgement must not
  carry, and a default of off would make that turn on a key being
  remembered.

  -- and, from slice 3, the ears and the voice: `BODY_AUDIO`, off by default
  in that slice and off by a wider margin than either of the other two,
  because with it on this app OPENS THE MICROPHONE AND STREAMS THE ROOM to
  the gateway. Slice 4 turns it on by default too, and the margin it was off
  by is what makes the microphone teardown step ONE. Its one seam is
  `sounddevice`, imported inside a function behind `try/except ImportError`
  exactly as `gi`, `reachy_mini` and `serial` are, and on a box without it
  the shell starts and reports `audio: unknown` -- the value contract 3.10
  reserves for a checker that could not run.

  The consequence to say out loud, because it was the whole cost of the
  window, and it CHANGED in slice 3. Through slice 2 the sentence was "while
  this app is the current app, the robot does not listen and does not speak";
  with `BODY_AUDIO=1` that is no longer true, and the honest version is:

    it sees (slice 2 window 2), it moves (window 3), its eyes are lit
    (window 5), and it now hears and speaks -- but it judges nothing. Every
    barge-in gate, the echo check, the hallucination cascade and the wake
    name are the gateway's (Part E). The body streams audio up, plays audio
    down, reports where the SOUND is, and submits every final it is given.

  Everything else the old app does is still off, which is what made the
  measurement clean, and it is why slice 3 ended with the old app running
  again. Slice 4 does not: task 40 B.1 makes those four the shell's defaults
  because the shell is the robot's app now, so the sentence above is what the
  robot does between windows and not only inside one, and the old app is a
  fallback that is started once to prove it still starts (task 40 B.5).
"""

from __future__ import annotations

import logging
import os
import threading
import time
from typing import Any

from .. import frames as protocol
from ..motion import consumer as motionframes
from ..motion import gaze as gazemod
from ..motion import head as headmod
from ..motion import idle as idlemod
from ..motion import motors as motorsmod
from ..motion import sdk as sdkmod
from ..motion.manager import MovementManager
from ..motion.pose_out import PoseReporter
from ..motion.sdk import close_robot_sink, qualified_name
from ..motion.touch import TouchReporter
from . import audio as audiomod
from . import camera as cameramod
from . import clock as clockmod
from . import config as configmod
from . import eyes as eyesmod
from . import framesource, httpapi, journal, wsclient
from . import mixer as mixermod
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
#: WHERE PART D'S AUDIO STEP TOOK ITS 0.75 s FROM, since that is the question
#: this comment exists to answer for the next person who adds a step.
#:
#:   NOT from any step that moves metal, opens a device or joins a thread.
#:   `motion` parks the head, `camera` has `set_state(NULL)` under it, `eyes`
#:   joins a worker at 2.0 s and then sleeps 0.3 s, `sdk` disconnects the
#:   robot, `link` closes a socket that may meet a peer that is not
#:   answering. None of those five gave up a millisecond.
#:
#:   FROM the five whose entire work is either MEASURED or a single in-process
#:   call with no I/O and no join:
#:
#:     http      0.50 -> 0.25   the only step in this plan with a measured
#:                              duration on the robot -- `ok in ~0.1s` (task
#:                              39 Part B, after `httpapi.SHUTDOWN_POLL_S`
#:                              went to 0.1 s). 0.25 s is 2.5x a measurement.
#:     status    0.25 -> 0.10   `Event.set()`
#:     pose_out  0.25 -> 0.10   `Event.set()`
#:     poller    0.25 -> 0.10   `Event.set()`, and it does not join
#:     journal   0.25 -> 0.20   one `socket.close()`; a real syscall, so it
#:                              keeps the most of the four.
#:
#:   An `Event.set()` costs well under a microsecond, so 0.10 s is five orders
#:   of magnitude of margin and the change is not a tightening in any sense a
#:   stop can feel. The principle, in one line: a step pays for a new step out
#:   of what it can prove it does not need.
#:
#: What each number is for:
#:
#:   audio      0.75  the ONLY step that sends a frame on the way out
#:                    (`chat.abort` with reason `shutdown`, contract 3.2's one
#:                    member the deployed app has no call site for), which is
#:                    why it is FIRST -- the frame needs a link that is still
#:                    up. Then two PortAudio `stop()`+`close()` calls, which
#:                    are the unbounded part and have never run on this box; a
#:                    websocket `close()`; and four thread joins sharing ONE
#:                    0.25 s deadline inside the step (`audio.JOIN_BUDGET_S`,
#:                    `CameraService.stop`'s discipline: N joins at T seconds
#:                    each is N*T of a budget that has one T). It is also
#:                    first for a reason that has nothing to do with frames:
#:                    the microphone is the most privacy-carrying thing this
#:                    app owns and a stop should close it at the first
#:                    opportunity, not the last.
#:   status     0.10  `Event.set()`.
#:   touch_out  0.05  `Event.set()`, no join. Added by task 111 B.3 out of
#:                    pose_out's 0.10, which is why pose_out now reads 0.05:
#:                    the table is TWELVE steps since 2026-09-25 and still
#:                    sums to 10.00.
#:   link       0.50  `Event.set()` plus a websocket `close()`, the only
#:                    socket close in the list that can meet a peer that is
#:                    not answering.
#:   pose_out   0.05  `Event.set()`. Was 0.10; half went to `touch_out`.
#:   motion     3.50  the park (above), then two 2 s joins. The manager's own
#:                    worst case is ParkVoice.MAX_DURATION_S + 0.5 + 2 + 2 =
#:                    9.5 s, which on its own would eat half the daemon's
#:                    budget; this is the outer bound that says no. Measured
#:                    cost ~1 s.
#:   eyes       1.50  a 0.2 s fade set, a 0.3 s settle, a serial write and a
#:                    join; the worker's own poll is 0.5 s (eyes.py POLL_S).
#:   poller     0.10  `Event.set()`, and it does NOT join -- so the suspicion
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
#:   http       0.25  `shutdown()` returns within one `serve_forever` poll
#:                    interval, which `httpapi.SHUTDOWN_POLL_S` sets to 0.1 s,
#:                    and `server_close()` joins nothing, because
#:                    `daemon_threads = True` makes
#:                    `socketserver._Threads.append` drop every handler
#:                    thread. MEASURED on the robot at ~0.1 s (task 39 Part
#:                    B), which is why this is the step that could afford to
#:                    give.
#:   journal    0.20  one `socket.close()`. It runs after the summary line,
#:                    because a line logged after it lands on stdout under
#:                    the daemon's identity (results 37 B.1.2).
#: THE START ASSERT'S TWO BOUNDS, in the teardown table's style and for its
#: reasons (task 40 Part B.2; corrected against the robot, task 39 Part G).
#:
#: These are NOT teardown steps and they take NOTHING from
#: `TEARDOWN_BUDGET_S`: the eleven bounds still sum to 10.00 exactly and
#: `validate_plan` still refuses them otherwise. They borrow the MACHINERY --
#: `teardown.Step`, which cannot be constructed without a finite positive
#: bound, and `teardown.run_step`, which joins for at most that bound and
#: ABANDONS the thread rather than waiting -- because the three properties
#: that argument buys at the end of the process are exactly the ones wanted
#: at the start.
#:
#: WHY THERE ARE TWO OF THEM. 0.5.0 shipped ONE bound of 4.00 s over both the
#: client construction and the pose, and the robot showed in one window why
#: that is not a bound on anything (gx10-1 UTC, `journalctl --utc`):
#:
#:     22:47:26  app starts (body 0.5.0)
#:     22:47:31  SDK seam built: robot_sink=...ReachyMini            <- ~4.5 s
#:     22:47:31  start assert start_pose: OVERRAN its 4.00s bound
#:     22:47:33  start pose: borrowed client released                <- ~2 s
#:
#: `ReachyMini()` alone cost ~4.5 s -- MORE THAN THE WHOLE BOUND, before a
#: single pose call was made. The verdict was therefore a stopwatch on a
#: constructor, and the motion it was written to bound had not started. The
#: numbers below take that measurement as their base.
#:
#: WHY NOT SIMPLY MOVE THE CONSTRUCTION OUTSIDE ANY BOUND. Because it can
#: hang and it is the likeliest thing here that will: `ReachyMini()` opens a
#: connection to the `reachy_mini` daemon, a network service on the same Pi,
#: and an unbounded wait on a socket in `start()` is the fault results 38
#: F.29 produced at the other end of the process. So it keeps a bound -- its
#: OWN, with its own name, its own step, its own journal line and its own
#: `/status` field, because "the client would not open" and "the head would
#: not move" are different faults and one number over both can only ever
#: report the first one it meets.
#:
#:   client   10.00  `_start_pose_seam()`: the import checks and
#:                   `ReachyMini()`, which "TAKES THE ROBOT CONNECTION"
#:                   (`motion/sdk.py`). MEASURED ONCE at ~4.5 s on the Pi
#:                   (22:47:26 -> 22:47:31 above). 10.00 is that measurement
#:                   plus a factor of two and a bit: it is a cold connection
#:                   to a daemon whose own load at app-start is not known,
#:                   one sample is not a distribution, and the cost of being
#:                   generous here is bounded -- an app that takes 10 s to
#:                   decide it has no client still starts, still serves
#:                   `/status`, still links.
#:
#:   pose      4.00  the calls that MOVE THE ROBOT, which is what a bound on
#:                   a motion is for. Term by term:
#:                     2.00  the goto. `sdk.START_POSE_GOTO_S`, carried from
#:                           the old app's `goto_target(..., duration=2.0)`,
#:                           and the settle is charged ONCE inside it (see
#:                           `assert_start_pose`), so the pair costs 2.00 and
#:                           not 4.00. MEASURED on the Pi: the whole sequence
#:                           ran in the ~2 s between 22:47:31 and 22:47:33.
#:                     1.00  `enable_motors()`, `set_automatic_body_yaw()`
#:                           and the pose build -- three daemon round trips,
#:                           still never timed individually from this box.
#:                     1.00  headroom over the one window that has been
#:                           measured, because one window is one window.
#:
#: THE TOTAL START COST is therefore bounded by 14.00 s with a borrowed
#: client and by 4.00 s with motion ON (the manager's sink already exists, so
#: the client step does not run at all). The one measured window would have
#: spent ~4.5 s + ~2.0 s = ~6.5 s of it, and both steps would have passed.
#:
#: WHAT AN OVERRUN COSTS, said plainly rather than left implicit. The step is
#: abandoned on a daemon thread and `start()` carries on, so the tick may
#: begin while a `goto_target` is still in flight -- the race rules 19.4
#: names. That is a degraded start with a `/status` field saying so, and it
#: is strictly better than the two alternatives: waiting (which is how
#: results 38 F.29 produced a SIGKILL) and not asserting at all (which is the
#: fault Ryan saw in seconds). What an abandoned step may NOT do is edit the
#: record its own verdict was computed from -- see `_assert_start_state`.
START_CLIENT_BOUND_S = 10.0
START_POSE_BOUND_S = 4.0

#: The client borrow and the pose are two steps of ONE assert, so they share
#: the label; the names are what a journal reader greps for.
START_CLIENT_STEP = "start_client"
START_POSE_STEP = "start_pose"
START_STEP_LABEL = "start assert"
#: The other half of the abandoned line, which 0.5.0 left at the teardown's
#: default and so told a reader "the stop carries on without it" about a step
#: that runs at START (robot, 22:47:31).
START_THREAD_PREFIX = "body-start-"
START_CARRY_ON = "the start carries on without it"


def route_emotion_anchor(frame, *, audio, motion_frames) -> bool:
    """Contract v2 4.12's `anchor_samples`, at the one seam it can be honoured.

    True means the AUDIO SERVICE has taken the frame and will fire
    `motion_frames.handle` on it when the device has played to the anchor.
    False means nobody took it and the caller must apply it now, which is what
    this body has always done.

    EVERY WAY OF NOT KNOWING RETURNS FALSE, and that is the design rather than
    a defence: a frame with no anchor, a null anchor, an anchor that is not a
    number, a body with no audio service, a body with no motion to express
    with, an anchor naming a run this body is not playing, or a run that has
    already ended. Contract 4.12's semantics say null-or-absent means apply
    immediately, so an old brain and this shell interoperate by taking the
    same branch a new brain takes when it does not anchor.

    A MODULE FUNCTION AND NOT A METHOD, deliberately: the decision is the
    whole of the interop story and it is worth being able to drive it with two
    collaborators and no shell.
    """
    if not isinstance(frame, dict) or frame.get("type") != "emotion":
        return False
    if frame.get("anchor_samples") is None:
        return False
    if audio is None or motion_frames is None:
        return False

    def _apply() -> None:
        # `handle`'s default, and the ONE frame kind that reaches here does
        # not read it: `MotionFrames._on_emotion` takes no beeps gate, because
        # 4.7's gate is on the sounds and an expression makes none. Passing
        # the live state would be passing a value nothing downstream reads,
        # and capturing it here would be capturing it up to three seconds
        # before the frame is applied.
        motion_frames.handle(frame)

    try:
        taken = bool(
            audio.queue_anchored(frame.get("run_id"), frame.get("anchor_samples"), _apply)
        )
    except Exception:  # noqa: BLE001
        log.exception("anchored emotion routing raised; applying immediately")
        return False
    if not taken:
        # An anchor arrived and could not be honoured -- no run, the wrong
        # run, or a run already over. Counted, because "the brain is anchoring
        # and this body is applying every one of them immediately" is exactly
        # the state that would otherwise look identical to an old brain.
        try:
            audio.emotes_immediate += 1
        except Exception:  # noqa: BLE001 -- a stub audio in a test
            pass
    return taken


#: TASK 356: how long a conversation flag is believed after the last frame
#: that carried it. The brain stamps it on every gaze frame it pushes (10 to
#: 15 Hz while it tracks a face), so a flag older than this means the stamps
#: stopped -- no face, no relay, an old brain -- and it reads UNKNOWN.
#:
#: TASK 361: staleness is a READING (`conversation.state` on `/health`), not a
#: mode change. The resting colour HOLDS the brain's last word through a stale
#: flag, with no timeout: the stamps ride gaze frames, which stop whenever no
#: face is tracked -- an empty room, the very time the overhearing mode rests
#: -- so a stale-to-blue snap would flip his eyes blue every time he walked
#: out and back to pale when he walked in. And a frameless gap carries no new
#: mode anyway: an OPEN can only arrive on a frame. What DOES forget the mode
#: is a brain restart or a reconnect (the socket edge, a `hello`) and a
#: null/refused stamp: those rest at the idle blue, 356's fail-open.
CONVERSATION_STALE_S = 10.0

CONVERSATION_OPEN = "open"
CONVERSATION_CLOSED = "closed"
CONVERSATION_UNKNOWN = "unknown"


class ConversationFlag:
    """TASK 356: is the brain's conversation open? Three states, not two.

    OPEN and CLOSED come only from a fresh brain stamp (`frames.conversation_
    value`); UNKNOWN is everything else, and UNKNOWN is the fail-open answer
    (it lights `curious`, as before 356). So the overheard shade needs the
    brain to have SAID closed within `stale_s`. A stamp goes back to UNKNOWN
    four ways: it ages past `stale_s`; the socket comes up or goes down (a
    restarted brain must say it again -- its addressing boots CLOSED and
    re-stamps within one gaze frame); a `hello` arrives; or a stamp is refused
    as malformed. Never raises; read and written from the link and audio
    threads, plain fields only.
    """

    def __init__(self, *, stale_s: float = CONVERSATION_STALE_S) -> None:
        self.stale_s = float(stale_s)
        self.value: bool | None = None
        self.at: float | None = None
        self.notes = 0
        self.refused = 0
        self.resets = 0
        self.last_reset: str | None = None

    def note(self, verdict: str, value: bool | None, now: float) -> None:
        if verdict == "absent":
            return
        if verdict != "ok":
            self.refused += 1
            value = None
        self.notes += 1
        self.value = value
        self.at = now

    def reset(self, why: str) -> None:
        self.value = None
        self.at = None
        self.resets += 1
        self.last_reset = why

    def read(self, now: float) -> str:
        if self.value is None or self.at is None:
            return CONVERSATION_UNKNOWN
        if now - self.at >= self.stale_s or now < self.at:
            return CONVERSATION_UNKNOWN
        return CONVERSATION_OPEN if self.value else CONVERSATION_CLOSED

    def resting(self) -> str:
        """TASK 361: the MODE the eyes rest in, from the last stamp held --
        staleness does NOT clear it (see `CONVERSATION_STALE_S`); a reset or a
        null/refused stamp does. `idle` OPEN, `overheard` CLOSED, else
        `unknown`."""
        if self.value is True:
            return eyesmod.RESTING_IDLE
        if self.value is False:
            return eyesmod.RESTING_OVERHEARD
        return eyesmod.RESTING_UNKNOWN

    def snapshot(self, now: float) -> dict[str, Any]:
        return {
            "state": self.read(now),
            "resting": self.resting(),
            "value": self.value,
            "age_s": None if self.at is None else round(now - self.at, 3),
            "stale_s": self.stale_s,
            "notes": self.notes,
            "refused": self.refused,
            "resets": self.resets,
            "last_reset": self.last_reset,
        }


def _nothing_to_stop() -> None:
    """The run for a step whose component is not there on this box.

    Not `None` and not a skipped step: the plan is the same eleven steps
    everywhere, so the bounds sum to the budget everywhere and the journal's
    teardown table has one shape. Whether a component EXISTS is `/status`'s
    question, and it answers it while the app is still up.
    """


TEARDOWN_BOUNDS_S: dict[str, float] = {
    "audio": 0.75,
    "status": 0.10,
    "link": 0.50,
    "pose_out": 0.05,
    # TASK 111 B.3. A twelfth step, and it pays for itself the way this table
    # requires: `TouchReporter.stop` is one `Event.set()` with no join, exactly
    # like `pose_out`'s, so the 0.05 s comes OUT of pose_out's 0.10 and the
    # total is unchanged at 10.00 -- which `validate_plan` checks to the
    # microsecond and refuses otherwise. An `Event.set()` costs well under a
    # microsecond, so 0.05 s is still five orders of magnitude of margin and
    # neither step can feel the change. It sits beside pose_out for the same
    # reason pose_out sits where it does: both READ the manager, so both stop
    # before it.
    "touch_out": 0.05,
    "motion": 3.00,
    # The SDK's client disconnect, its own step so the hypothesis is a line with
    # a duration rather than the summary's absence. Its 0.50 s comes OUT OF
    # motion's 3.50, which stays comfortably above the ~1 s the head park was
    # measured at -- the budget sums to 10.00 exactly and `validate_plan`
    # refuses it otherwise, so a new step has to take its seconds from a step
    # that has them. This one takes them from the step it follows.
    "sdk": 0.50,
    "eyes": 1.50,
    "poller": 0.10,
    "camera": 3.00,
    "http": 0.25,
    "journal": 0.20,
}


#: BRIEF 655: the `status` frame's selections, by name, off the local
#: surface's objects. Body-follow's COUNTERS (never its angles); the touch
#: reporter's counters and channel states; the eyes' state and last colour.
BODY_FOLLOW_KEYS: tuple[str, ...] = (
    "bound", "turns", "fires", "resets", "turning", "stable_for_s", "reads_failed")
TOUCH_KEYS: tuple[str, ...] = (
    "samples", "spikes", "frames_sent", "frames_dropped", "read_errors",
    "pose_only_ignored", "imu", "pose")
EYES_KEYS: tuple[str, ...] = (
    "state", "awake", "resting", "last_rgb", "last_emotion", "writes",
    "write_errors", "last_write_error")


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
        audio_backend=None,
        doa_factory=None,
        robot_sink=None,
        head_pose_factory=None,
        motion_seam_error: str | None = None,
        start_pose_seam=None,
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
        self.touch_out: TouchReporter | None = None
        #: BRIEF 655: each motor's hardware error flags, read off the
        #: daemon's own log stream (`motion/motors.py` says why that is the
        #: one place its API gives them). Built with the motion system, so
        #: None on a body with no daemon to read.
        self.motor_errors: motorsmod.MotorErrorWatch | None = None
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
                overheard_rgb=self.cfg.eyes_overheard_rgb,
                overheard_intensity_scale=self.cfg.eyes_overheard_intensity_scale,
            )
        #: TASK 356: the brain's conversation state, as its gaze frames stamp
        #: it. TASK 361: its MODE picks the eyes' resting colour, on an edge.
        self.conversation = ConversationFlag()
        #: TASK 361: the mode last handed to the eyes. Compared per frame so
        #: the eyes hear only an EDGE, never the per-frame level.
        self.resting_mode: str = eyesmod.RESTING_UNKNOWN
        #: Which cue the current listening raised: `curious`; `overheard`,
        #: which since 361 means "listening in the overhearing mode, NO cue
        #: written"; or None when not listening (or no eyes).
        self.listening_cue: str | None = None
        #: An overheard cue eased to `curious` because OPEN arrived while the
        #: user was still speaking.
        self.overheard_eased = 0
        if self.cfg.motion_enabled:
            self._build_motion(robot_sink, head_pose_factory)
        link_kwargs = {"state": self.state}
        if connect is not None:
            link_kwargs["connect"] = connect
        self.link = BrainLink(
            self.cfg,
            self.clock,
            on_frame=self._on_brain_frame,
            on_connect=self._on_link_up,
            on_disconnect=self._on_link_down,
            **link_kwargs,
        )
        #: The ears and the voice (task 39 Part D). Built AFTER the link,
        #: because every frame it produces -- `chat.send` for a final,
        #: `playback` for a position, `chat.abort` for a barge or a shutdown,
        #: `sensors` for a bearing -- goes out through `link.send`, and a
        #: service handed a sender that did not exist yet would be the
        #: reader-with-no-writer fault this slice keeps finding. `None` only
        #: when `BODY_AUDIO` is off; with it on there is always a service, and
        #: on a box with no sound card that service reports `audio: unknown`
        #: and says why on `/status`.
        self.audio: audiomod.AudioService | None = None
        if self.cfg.audio_enabled:
            self.audio = audiomod.AudioService(
                audiomod.AudioConfig(
                    voice_url=self.cfg.voice_url,
                    token=self.cfg.voice_token,
                    mic_device=self.cfg.mic_device,
                    speaker_device=self.cfg.speaker_device,
                    mic_rate=self.cfg.mic_rate,
                    speaker_rate=self.cfg.speaker_rate,
                    blocksize=self.cfg.audio_blocksize,
                    doa_enabled=self.cfg.doa_enabled,
                ),
                self.clock,
                self.state,
                send_frame=self.link.send,
                connect=link_kwargs.get("connect", wsclient.connect),
                backend_factory=audio_backend,
                doa_factory=doa_factory,
                on_listening=self._on_listening,
            )
        if self.motion is not None and self.audio is not None:
            # BRIEF 840, body 0.8.33: THE HEAD MOVES WHILE IT SPEAKS. The
            # manager's amplitude source had no caller here since the motion
            # code was lifted (task 38 D.1), so the speech wobble read 0.0 on
            # every reply; the old app made this call at `RRRobot main.py:622`.
            # Here, not in `_build_motion`: the motion is built before the
            # audio service exists.
            self.motion.set_amplitude_source(self.audio.speech_amplitude)
        if self.motion is not None:
            self.pose_out = PoseReporter(
                self.motion,
                self.link.send,
                protocol.pose,
                self.clock,
                on_poll=self._tick_gaze,
                period_s=self.cfg.pose_period_s,
            )
        if self.motion is not None and self.cfg.touch_enabled:
            #: TASK 111 B.3. `source` is the SDK object, which is the SAME
            #: object as the motion sink -- `build_motion_seam` returns the
            #: `ReachyMini` instance as `robot_sink` -- and it is where
            #: `get_current_head_pose()` and `imu` live. Off the robot it is
            #: None, and `TouchReporter` then reads neither channel and says
            #: so once on /status rather than raising at 50 Hz.
            self.touch_out = TouchReporter(
                self.motion,
                self.link.send,
                protocol.touch,
                source=self.robot_sink,
                touch_hz=self.cfg.touch_hz,
            )
        #: The sound card's own two gains (task 40 Part B3). Built whether or
        #: not `BODY_AUDIO` is on, and deliberately NOT owned by the audio
        #: service: the mixer controls are properties of the CARD, they apply
        #: in the device to whatever is already open, and on 2026-09-15 the
        #: microphone sat at -60 dB through a perfectly healthy PortAudio
        #: stream. Tying the read to the stream would have tied the instrument
        #: to the thing it exists to contradict.
        #:
        #: ALWAYS BUILT, even with `BODY_MIXER=0`, and that is deliberate
        #: where the eyes and the audio service are `None` when switched off.
        #: Those two report "nothing was built" through a detail object that
        #: says so; this one has to report something stronger -- that the
        #: card's gains are UNREAD and therefore UNKNOWN -- and a service that
        #: exists and says `disabled` with the reason is how "nobody looked"
        #: stays distinguishable from "looked and found nothing wrong". That
        #: distinction is the entire subject of this part.
        self.gains = mixermod.GainService(
            mixermod.GainConfig(
                enabled=self.cfg.mixer_enabled,
                card=self.cfg.mixer_card,
                amixer=self.cfg.mixer_amixer,
                timeout_s=self.cfg.mixer_timeout_s,
                capture_floor=self.cfg.capture_gain_floor,
                playback_floor=self.cfg.playback_gain_floor,
            )
        )
        self.status = StatusReporter(self.cfg, self.health, self.link.send)
        self.robot_sink = getattr(self, "robot_sink", None)
        #: EVERY bound server, one per address (`httpapi.serve`). A list and
        #: not one object since task 40 B3's bind change: the surface binds
        #: loopback and the head link, and the head link's absence must be a
        #: fault on the surface rather than a missing attribute in the stop.
        self.http_servers: list[httpapi.BodyHTTPServer] = []
        #: One row per configured address: `{host, bound, error}`. The record
        #: of which addresses answered, kept even for the ones that did not.
        self.http_binds: list[dict] = []
        self._http_error: str | None = None
        #: The SDK-seam builder the START ASSERT may borrow a client from when
        #: `BODY_MOTION` is off (task 40 Part B.2: the pose is asserted
        #: "whether motion is on or off"). A FACTORY and not a client, for
        #: `doa_factory`'s reason exactly: it is called inside `start()`, on
        #: the robot, in the app's own start path, where taking the robot
        #: connection is a logged line and a `/status` field rather than a
        #: surprise in a constructor -- and where it can be released again in
        #: the same bounded step. `main()` passes
        #: `body.motion.sdk.build_motion_seam`.
        self._start_pose_seam = start_pose_seam
        #: What the start assert did: `None` until `start()` runs it. Shown on
        #: `/status` under `start_pose`, and its `automatic_body_yaw` record is
        #: what `motion_seam` reports for the IK flag. The fields in it are
        #: SEALED when the step's verdict is taken (`_assert_start_state`), so
        #: what a reader sees under an `overran` outcome is what that outcome
        #: was computed from, and never a later edit by the abandoned thread.
        self.start_pose: dict[str, Any] | None = None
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
        #: Whether the gateway has told this body the user is speaking. Local
        #: surface only; it is what the mute test reads beside the byte count.
        self.listening = False
        self._clock_watch = threading.Thread(
            target=self._watch_clock, name="body-clock", daemon=True
        )

    @property
    def http_server(self):
        """The REQUIRED bind (loopback), or `None` if nothing bound.

        A derived view and not a second stored fact: the surface is a list of
        servers since task 40 B3, and one quantity spelled twice is one
        quantity that can disagree with itself. Kept because "is the local
        surface up at all" is a question with one answer, and because
        `/status`'s `http.bound` and every caller that asks for a port want
        that answer and not the list.
        """
        return self.http_servers[0] if self.http_servers else None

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
        # BRIEF 629b: the right antenna is offline unless the config says so.
        manager_kwargs: dict[str, Any] = {
            "right_antenna_online": self.cfg.right_antenna_enabled,
            # BRIEF 894: what the body starts with; the console's `antennas`
            # frame replaces it (`_note_antennas`).
            "antennas_present": self.antennas_present,
        }
        if head_pose_factory is not None:
            manager_kwargs["head_pose_factory"] = head_pose_factory
        manager = MovementManager(robot_sink, camera_worker=self.gaze, **manager_kwargs)
        self.motion = manager
        # TASK 39 PART G, AND THE LINE THAT MAKES BODY-FOLLOW EXIST. The
        # consensus watches the COMMANDED head yaw -- what `set_target` is
        # actually receiving -- which only the manager knows, and the consumer
        # was constructed before the manager because the manager takes it as
        # an argument. This is the old app's `self.camera_worker.
        # movement_manager = self.movement_manager` (`RRRobot main.py:888-891`),
        # and rules 19.4 records what forgetting it costs there: "gaze never
        # sees a camera, the head never follows a face, and nothing errors".
        # `tests/body/test_shell_motion_wiring.py` asserts this by identity AND
        # by behaviour, so the same line cannot be dropped here as redundant.
        self.gaze.bind_head_yaw(manager.get_commanded_head_yaw)
        # BRIEF 642: the pursuit measures the head's demand from the body's
        # SENT yaw -- the yaw the limiter's 65 degree bound holds the head
        # against -- so the body turns with the head before the bound binds.
        self.gaze.bind_body_yaw(manager.get_commanded_body_yaw)
        if self.eyes is not None:
            # The old app's own wiring (`RRRobot main.py:253`), onto a hook
            # that until now had no writer in this package at all: fired on
            # every `queue_emotion` bump and deliberately NOT on
            # `queue_emotion_set`, so "the eyes react once per bump, not on
            # every sustain tick" (`manager.py:407-411`). The manager already
            # guards the callback, and `express` is a bounded enqueue that
            # cannot raise -- two layers, because this runs on the frame path.
            manager.set_on_emotion(self.eyes.express)
        self.motor_errors = motorsmod.MotorErrorWatch(
            motorsmod.daemon_log_url(self.cfg.daemon_base))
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
        """Every applied inbound frame, after `frames.apply` has seen it.

        TWO consumers now, and neither is a second reader of the protocol:
        `frames.apply` stays the only writer of `BodyState` and both of these
        get a frame it has already acted on. Each is wrapped, because a
        consumer that raises must not drop the socket -- and the audio one is
        wrapped for a second reason: it is the consumer that owns a device,
        and a device fault must not take the neck down with it.
        """
        if self.motion_frames is not None:
            # Task 40 piece 2. An `emotion` carrying a non-null
            # `anchor_samples` goes to the audio service to be applied when the
            # device reaches that point in the reply; EVERYTHING ELSE,
            # including every emotion without an anchor, takes the line below
            # unchanged. `route_emotion_anchor` returning False is the
            # fallback and it is the common case.
            if not route_emotion_anchor(
                frame, audio=self.audio, motion_frames=self.motion_frames
            ):
                self.motion_frames.handle(
                    frame, beeps_enabled=self.state.beeps_enabled
                )
        if self.audio is not None:
            try:
                self.audio.handle(frame)
            except Exception:  # noqa: BLE001
                log.exception("audio frame consumer raised")
        self._note_conversation(frame)
        self._note_antennas(frame)

    @property
    def antennas_present(self) -> bool:
        """BRIEF 894: the brain's last `antennas` frame, else the config's."""
        held = self.state.antennas_present
        return self.cfg.antennas_present if held is None else bool(held)

    def _note_antennas(self, frame: Any) -> None:
        """BRIEF 894: the console's `body.antennas_present` (v2 4.17), as
        `frames.apply` recorded it, handed to the manager. Never raises."""
        if not isinstance(frame, dict) or frame.get("type") != "antennas":
            return
        if self.motion is None:
            return
        try:
            self.motion.set_antennas_present(self.antennas_present)
        except Exception:  # noqa: BLE001 -- the frame path must not drop
            log.exception("the antennas setting could not be applied")

    def _note_conversation(self, frame: Any) -> None:
        """TASK 356: take the conversation stamp off a gaze frame; a `hello`
        resets it. TASK 361: a CHANGE of mode moves the eyes' resting colour
        (`_sync_resting`); the per-frame level does nothing. And THE
        RE-EVALUATION: if the user is still speaking in the overhearing mode
        and the brain now says OPEN, light `curious` over the blue. Never
        raises."""
        try:
            if isinstance(frame, dict) and frame.get("type") == "hello":
                self.conversation.reset("hello")
                self._sync_resting()
                return
            verdict, value = protocol.conversation_value(frame)
            if verdict == "absent":
                return
            now = self.clock.mono()
            self.conversation.note(verdict, value, now)
            self._sync_resting()
            if (
                self.listening
                and self.listening_cue == "overheard"
                and self.resting_mode != eyesmod.RESTING_OVERHEARD
                and self.eyes is not None
            ):
                self.listening_cue = "curious"
                self.overheard_eased += 1
                self.eyes.express("curious")
        except Exception:  # noqa: BLE001 -- a cue must never drop the socket
            log.debug("the conversation stamp was not taken", exc_info=True)

    def _sync_resting(self) -> None:
        """TASK 361: hand the eyes the conversation's mode, on an EDGE only.
        Called per frame; a frame that repeats the mode costs one compare."""
        mode = self.conversation.resting()
        if mode == self.resting_mode:
            return
        self.resting_mode = mode
        if self.eyes is not None:
            try:
                self.eyes.set_resting(mode)
            except Exception:  # noqa: BLE001 -- the eyes never drop the socket
                log.debug("eyes did not take the resting mode", exc_info=True)

    def _on_listening(self, listening: bool) -> None:
        """The robot has heard the user start, or stop.

        Part D.5's "the beep and the pose agree with the wire": in the
        deployed app the mute DOES reach the speech-onset emit and the
        transcript door, so a muted robot stops beeping and stops taking the
        listening pose while it keeps streaming the room -- which is exactly
        why it looks muted. Here there is one flag and one send path, so the
        three agree without three checks: with the mute on nothing is sent, no
        `partial` comes back, and this is never called.

        The pose itself is the eyes for now. `look_at` owns the neck (slice 2)
        and this body has no listening pose of its own to take; lighting the
        eyes on the user's first word is the visible half, and it is the half
        Ryan can see go quiet on a mute.
        """
        self.listening = listening
        if self.eyes is not None:
            try:
                if listening:
                    # TASK 361: in the overhearing mode the eyes are ALREADY
                    # pale and overheard speech is not reacted to -- nothing
                    # is written. OPEN and UNKNOWN light `curious` as before,
                    # and its revert returns to the mode's colour.
                    if self.resting_mode == eyesmod.RESTING_OVERHEARD:
                        self.listening_cue = "overheard"
                    else:
                        self.listening_cue = "curious"
                        self.eyes.express("curious")
                else:
                    self.listening_cue = None
                    self.eyes.express("neutral")
            except Exception:  # noqa: BLE001 -- a cue must never raise at audio
                log.debug("eyes did not take the listening cue")

    def _on_link_up(self) -> None:
        """A `/robot` socket came up. Whatever the last one owed is not coming.

        TASK 39 ITEM 2, AND THE FAULT IT CLOSES. Measured twice on 2026-09-15,
        and it cost a window each time: the shell held `run: {run_id, started:
        false, ended: false, cancelled: false}` -- a run whose brain went away
        mid-flight (`r494207016e19`, in flight at 19:59:12.569Z when the brain
        restarted). `ended` is only ever set by `audio.end`, the process that
        owed that frame no longer exists, and `AudioService._on_assistant_delta`
        refuses to attach while a run is neither ended nor cancelled. So every
        later reply was `driven: false` on its `turn_marks` row and
        `speech_outcome: silent`, and THE SHELL WAS MUTE UNTIL THE APP
        RESTARTED.

        The 1012 close and the new hello are the event, and this is the hook
        the link already had and this shell was not using: `on_connect` fires
        once per accepted socket, before any frame of that session is applied,
        so the slot is free before the first `assistant_delta` of the new
        brain arrives. The first connect of a process finds no run and does
        nothing, which is why this needs no "is it a reconnect" test --
        `link.stats.connects`/`reconnects` are on `/status` for the reader,
        not for a branch here.

        This is the half with an event to hang on. The half without one -- a
        brain that dies with no clean close -- is `audio.UNSTARTED_RUN_DEADLINE_S`.
        """
        self.conversation.reset("link_up")
        self._sync_resting()
        if self.audio is not None:
            try:
                self.audio.on_brain_reconnect(
                    connects=self.link.stats.connects,
                    reconnects=self.link.stats.reconnects,
                )
            except Exception:  # noqa: BLE001 -- a hook must not drop the socket
                log.exception("the audio reconnect hook raised")

    def _on_link_down(self) -> None:
        """The socket died: end any `gaze.hold` at once (contract 4.10.3)."""
        self.conversation.reset("link_down")
        self._sync_resting()
        if self.gaze is not None:
            self.gaze.on_link_down()

    # -- what the status frame and the local surface read -------------------

    def health(self) -> dict:
        """The seven fields of contract 3.10, and where each one comes from.

        `audio` now has a real checker (task 39 Part D) and reports `unknown`
        in exactly the two cases where nothing has looked: `BODY_AUDIO` is
        off, or `sounddevice` is not importable here. It becomes `ok` once a
        device has opened and `fault` on the first counted fault. The detail
        object is LOCAL only -- `audio_detail` on `/status`, not a field on the
        frozen v2 `status` frame -- for `eyes_detail`'s reason exactly.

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
            "audio": "unknown" if self.audio is None else self.audio.state_name(),
            "motion": (
                "unknown" if self.motion is None else self.motion.health.state()
            ),
            "reconnects": self.link.stats.reconnects,
        }
        if self.camera is not None:
            health["camera_detail"] = self.camera.health.detail()
        if self.motion is not None:
            motion = self.motion.health.detail()
            # BRIEF 655: what only `/status` showed rides the frame. The
            # frozen-head watch and the send limiter's episodes per kind
            # (`motion_seam.head_follow` / `send_limiter`), and body-follow's
            # counters -- counts only, never its angles: a bearing is a
            # person's position (contract 3.10 head_speed rule 5).
            motion["head_follow"] = self.motion.head_follow_detail()
            motion["send_limiter"] = self.motion.send_limiter_detail()
            if self.gaze is not None:
                follow = self.gaze.body_follow.snapshot()
                motion["body_follow"] = {k: follow.get(k) for k in BODY_FOLLOW_KEYS}
            health["motion_detail"] = motion
        if self.audio is not None:
            # Brief 536 (body 0.8.20): the filler-sound scales the banks HOLD,
            # so the brain's console shows what is true. Absent with no audio.
            health["sfx_levels"] = self.audio.banks.scales()
            # BRIEF 655: which clip was played, bank and variant.
            health["tone_detail"] = self.audio.banks.played()
        if self.motor_errors is not None:
            health["motor_detail"] = self.motor_errors.table.detail()
        # BRIEF 655: whether head touch is switched on is a fact on every
        # body; its counters exist only when the reporter runs.
        touch: dict[str, Any] = {"enabled": bool(self.cfg.touch_enabled)}
        if self.touch_out is not None:
            snap = self.touch_out.snapshot()
            touch.update({k: snap.get(k) for k in TOUCH_KEYS})
        health["touch_detail"] = touch
        if self.motion_frames is not None:
            health["emotion_detail"] = self.motion_frames.emotion_detail()
        if self.eyes is not None:
            # BRIEF 655: no longer local only. `eyes.py`'s reason was the
            # contract's price against a reader that was one window; the
            # console's Expression card is a lasting reader, so it is paid.
            eyes = self.eyes.snapshot()
            health["eyes_detail"] = {k: eyes.get(k) for k in EYES_KEYS}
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
            #: THE VALUE THE SHELL ACTUALLY SET, not the SDK default it would
            #: otherwise have inherited (task 39 Part G item 1.3). `None`
            #: means the start assert has not run yet, found nothing to
            #: assert on, or was ABANDONED before the flag was set -- and in
            #: that last case `start_pose.step.outcome` says `overran` and
            #: `start_pose.after_abandonment` carries whatever the abandoned
            #: thread went on to do. A record with `asserted: false` and an
            #: `error` means it ran and the daemon did not take it. Those are
            #: separate readings, and a window needs them apart.
            "automatic_body_yaw": (
                None if self.start_pose is None
                else self.start_pose.get("automatic_body_yaw")
            ),
        }
        # BRIEF 629b: whether the right antenna is driven, what the start
        # assert's torque release did, and how often it was re-issued after
        # the daemon came back.
        pose = (self.start_pose or {}).get("pose") or {}
        # BRIEF 894: whether the antennas are addressed at all, and whose word.
        seam["antennas"] = {
            "present": self.antennas_present,
            "source": (
                "config BODY_ANTENNAS_PRESENT" if self.state.antennas_present is None
                else "brain body.antennas_present"
            ),
            "release_on_return": (
                None if self.motion is None else self.motion.right_antenna_on_return
            ),
        }
        seam["right_antenna"] = {
            "setting": sdkmod.RIGHT_ANTENNA_SETTING,
            "online": self.cfg.right_antenna_enabled,
            "hold_rad": (
                None if self.cfg.right_antenna_enabled
                else sdkmod.RIGHT_ANTENNA_HOLD_RAD
            ),
            "at_start": pose.get("right_antenna"),
            "reissues": (
                None if self.motion is None else self.motion.right_antenna_reissues
            ),
            "last_reissue": (
                None if self.motion is None
                else self.motion.right_antenna_last_reissue
            ),
        }
        if self.motion is not None:
            # BRIEF 629c: the last bound before the SDK, and whether the head
            # follows what is sent (counts, once-per-episode state).
            seam["send_limiter"] = self.motion.send_limiter_detail()
            seam["head_follow"] = self.motion.head_follow_detail()
            factory = self.motion.head_pose_factory
            seam["robot_sink"] = qualified_name(type(self.motion.current_robot))
            seam["head_pose_factory"] = qualified_name(factory)
            seam["head_pose_factory_is_the_stdlib_standin"] = (
                factory is headmod.create_head_pose
            )
        return seam

    def eyes_detail(self) -> dict:
        """What a window reads to know whether the eyes are alive.

        ON THE LOCAL SURFACE IN FULL; since brief 655 a selection of it is
        `status.eyes_detail` (`EYES_KEYS`; `health()` says why). Until then it
        was deliberately not a field on the frozen v2 `status` frame, for the
        `sfx` counter's reasoning (`motion/consumer.py`): a frozen-contract
        field costs schema, prose, conformance in both directions and a
        CHANGE-LOG line, the wrong price for a surface whose one reader was a
        window checking that the eyes lit. The console is a lasting reader.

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
        #: TASK 356: what the listening cue reads, beside the shade it lights.
        detail["conversation"] = self.conversation.snapshot(self.clock.mono())
        detail["listening_cue"] = self.listening_cue
        detail["overheard_eased"] = self.overheard_eased
        return detail

    def audio_detail(self) -> dict:
        """What window 1 reads to know the ears and the voice are alive.

        ON THE LOCAL SURFACE ONLY, `eyes_detail`'s argument exactly: a field on
        the frozen v2 `status` frame costs schema, prose, conformance in both
        directions and a CHANGE-LOG line, which is the right price for a
        health surface that outlives the slice and the wrong price for one
        whose job is to tell this window that the microphone opened.

        THE FIRST WINDOW'S READ, in one command from gx10-1 and no ssh:

            curl -s http://192.168.88.2:8765/status | \
                python3 -c 'import json,sys; \
                print(json.load(sys.stdin)["audio_detail"])'

        and the four things it must say, in this order:

          `state` == "ok"                   a device opened.
          `mic.bytes_sent` rising           audio is LEAVING the body. With the
                                            console mute on it must not be.
          `position_source` == "device"     the `playback` frames are the
                                            device's own position. `latency`
                                            is the stand-in; `buffer` means
                                            the body is reporting the deployed
                                            app's app-buffer depth, which runs
                                            ~256 ms ahead of the sound -- do
                                            not tune a gate against it.
          `voice.delays`                    every inter-session sleep, in
                                            order. No value below 0.25 is
                                            reachable from the loop; a run of
                                            them doubling to 5.0 is an
                                            accept-then-close being absorbed.

        and two that answer this slice's open questions: `doa.present` with
        `doa.absent_reason` (Part D.7 -- whether THIS array exposes a bearing
        could not be answered from gx10-1), and `backend.rt_priority`, which
        says whether `SCHED_RR 50` was granted or the app fell back to
        `SCHED_OTHER` for want of `CAP_SYS_NICE`.
        """
        if self.audio is None:
            return {
                "enabled": False,
                "state": "unknown",
                "error": "BODY_AUDIO is off; no audio service was built",
            }
        detail: dict[str, Any] = {"enabled": True}
        detail.update(self.audio.snapshot())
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
                #: WHICH ADDRESSES THIS SURFACE IS ON, one row per configured
                #: address, kept for the ones that did NOT bind. Since task 40
                #: B3 the surface is loopback plus the head link and never a
                #: wildcard: `POST /app/restart-previous` stops this app and
                #: `/camera/latest.jpg` is a live picture of Ryan's room, and
                #: both were on the LAN unauthenticated until this change.
                "hosts": list(self.cfg.http_hosts),
                "binds": [dict(row) for row in self.http_binds],
                #: The best-effort binds that did not take. NON-EMPTY IS A
                #: FAULT and it is almost always one fault: the head link is
                #: down, so perception and the brain are fetching frames from
                #: an address nothing is listening on. The shell is still
                #: serving -- see `httpapi.serve` for why that exchange is the
                #: right way round.
                "bind_errors": [
                    f"{row['host']}: {row['error']}"
                    for row in self.http_binds
                    if not row["bound"] and row.get("error")
                ],
                #: Why `BODY_HTTP_HOST` was ignored, when it named a wildcard.
                "config_fault": self.cfg.http_hosts_fault,
            },
            #: The sound card's two gains, their floors, and any raise that
            #: happened (task 40 Part B3). Never `null`: with `BODY_MIXER=0`
            #: it reports `disabled` with the reason, because "nobody looked"
            #: and "looked and found nothing wrong" must not be the same
            #: reading. That distinction is the whole of why this block exists.
            "gains": self.gains.snapshot(),
            "motion": (
                None if self.motion_frames is None else self.motion_frames.snapshot()
            ),
            "motion_seam": self.motion_seam(),
            "start_pose": self.start_pose,
            "eyes": self.eyes_detail(),
            "audio_detail": self.audio_detail(),
            "pose_out": None if self.pose_out is None else self.pose_out.snapshot(),
            #: None means BODY_TOUCH is off or there is no motion system, which
            #: is a different fact from a touch feature that is up and has seen
            #: nothing -- the latter reports zeros and its two channels' states.
            "touch_out": None if self.touch_out is None else self.touch_out.snapshot(),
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

    # -- the start assert (task 40 Part B.2, pulled forward) -----------------

    def _assert_start_state(self) -> None:
        """A known state on the neck at start, in TWO bounded steps.

        WHY IT IS HERE AT ALL. Ryan, seconds into F.1 on 2026-09-15: *"the
        robot did not exit its rest position when the app started."* The old
        app asserts a pose and the shell did not, so the shell's posture was a
        function of whatever had run before it -- the exact property the eyes
        had removed from themselves in Part C (results 38 F.28).

        WHY IT IS NOT A THIRD CONFIG KEY. Results 39 F.1 weighed
        `BODY_POSE_ON_START` and rejected it on results 38 F.28's argument: a
        key that must be remembered is a key that will not be. So it runs
        whenever a client can be had, with motion on or off.

        WHAT IT ASSERTS, in order, each failure a field and not an exception:

          1. `set_automatic_body_yaw(True)` -- the IK's spill flag, asserted
             rather than inherited (`motion/sdk.py AUTOMATIC_BODY_YAW`).
          2. `enable_motors()`, then (brief 629b, only with
             `BODY_RIGHT_ANTENNA=0`; unset is on since brief 966)
             `disable_motors(ids=["right_antenna"])` -- after, because the
             global enable re-enables every motor.
          3. `goto_target(neutral head, antennas [0, 0], body_yaw 0.0,
             duration 2.0)`, then the remainder of that duration as a settle.
             The right slot is `sdk.RIGHT_ANTENNA_HOLD_RAD` while offline.

        WHERE IT SITS IN `start()`: BEFORE `motion.start()`, because the
        manager's first tick always sends and "a 47 Hz stream of `set_target`
        races a 2 s `goto_target` from the first millisecond" (rules 19.4).

        TWO STEPS, NOT ONE, AND WHY (corrected against the robot, 22:47 on
        2026-09-15). Borrowing an SDK client cost ~4.5 s there, which is more
        than the whole 4.00 s bound that was supposed to be watching a
        MOTION. A bound that a constructor can exhaust before the first pose
        call is not a bound on the pose. So the borrow has its own step,
        `start_client`, with its own bound, its own line and its own
        `/status` field, and `start_pose` now times only the calls that move
        the robot. See `START_CLIENT_BOUND_S` above for the arithmetic.

        AND AN ABANDONED STEP MAY NOT EDIT ITS OWN VERDICT. This is the
        serious one. In that same window the 4.00 s bound fired at 22:47:31
        with `pose: None`, the abandoned thread carried on, finished the
        pose at 22:47:33 and wrote its result into the SAME field -- so
        `/status` at 22:47:49 showed a successful pose record underneath an
        `overran` verdict, two readings of one event that disagree with no
        way to tell which came first. That is the fault family this whole
        slice exists to find, committed by the instrument itself.

        The fix is not a lock around the whole thing, because the work cannot
        be cancelled: there is no way in CPython to interrupt a thread parked
        inside the SDK's `goto_target` (`teardown.py`, property 3, makes the
        argument at the other end of the process). What CAN be made true is
        that the record never contradicts itself. The record is SEALED the
        instant the verdict is taken. Every write the step makes goes through
        `_write`, which is atomic against the seal:

          * before the seal, it lands in the field it names, and the verdict
            that follows is computed from exactly what is there;
          * after the seal, the field is left alone FOREVER and the late fact
            is appended to `after_abandonment` as its own entry, stamped with
            the wall clock and with how long after the verdict it arrived,
            and logged at WARNING.

        So `pose: null` under `outcome: overran` stays `pose: null`, and a
        reader who wants to know what the abandoned thread went on to do
        reads it as what it is: something that happened afterwards. The
        sequence is never ambiguous, because the two facts are never in the
        same place.

        A BORROWED CLIENT THAT ARRIVES LATE IS RELEASED, NOT LEAKED. The one
        piece of this that CAN be cancelled is cancelled: if `ReachyMini()`
        returns after its bound has fired, the step does not use it -- it
        closes it through `close_robot_sink` and records that it did. An
        unheld client holds the robot connection away from whoever asks next.

        THE CLIENT, AND THE ONE WORD "RELEASED". With motion on, the assert
        uses the sink the manager will drive and leaves it open -- the
        teardown's `sdk` step closes it. With motion off there is no sink, so
        this BORROWS one and releases it immediately through the same
        `close_robot_sink` the teardown uses. So `BODY_MOTION=0` still means
        no manager, no tick, no `pose` frames and `status.motion: unknown`;
        it no longer also means an inherited posture.
        """
        record: dict[str, Any] = {
            "attempted": False,
            "borrowed_client": False,
            "skipped_reason": None,
            "automatic_body_yaw": None,
            "pose": None,
            "client_released": None,
            #: The client borrow's own verdict. `None` when the shell had a
            #: sink already, i.e. whenever motion is on.
            "client_step": None,
            "step": None,
            #: When the pose step's verdict was taken and the record stopped
            #: accepting writes into the fields above.
            "sealed_at": None,
            #: Whatever an ABANDONED step produced after its verdict. Empty
            #: on every healthy start. Never a field the verdict was computed
            #: from -- that is the whole point of it.
            "after_abandonment": [],
        }
        self.start_pose = record

        seal = threading.Lock()
        live: dict[str, Any] = {"step": None, "verdict_at": 0.0}

        def _open(name: str) -> None:
            with seal:
                live["step"] = name

        def _close(name: str) -> None:
            """Take the verdict. After this, `name` cannot write a field."""
            with seal:
                if live["step"] == name:
                    live["step"] = None
                    live["verdict_at"] = time.monotonic()
                    record["sealed_at"] = protocol.iso_ms()

        def _write(name: str, **fields: Any) -> bool:
            """Record `fields`, live if the step still owns the record.

            Returns True if they landed in the record proper. False means the
            step was abandoned first and the facts are in
            `after_abandonment`, where they cannot be mistaken for evidence
            the verdict saw.
            """
            with seal:
                if live["step"] == name:
                    record.update(fields)
                    return True
                late = {
                    "step": name,
                    "at": protocol.iso_ms(),
                    "after_verdict_s": round(
                        time.monotonic() - live["verdict_at"], 3
                    ),
                    "fields": dict(fields),
                }
                record["after_abandonment"].append(late)
            log.warning(
                "start pose: the ABANDONED %s step produced %s %.3fs AFTER its "
                "verdict; it is on /status under start_pose.after_abandonment "
                "and NOT under the field it names, so an overrun can never be "
                "read as a success",
                name,
                ", ".join(sorted(fields)),
                late["after_verdict_s"],
            )
            return False

        def _verdict(result: teardownmod.StepResult) -> dict[str, Any]:
            return {
                "bound_s": round(result.bound_s, 3),
                "elapsed_s": round(result.elapsed_s, 3),
                "outcome": result.outcome,
                "detail": result.detail,
            }

        def _run_step(name: str, bound_s: float, run: Any) -> teardownmod.StepResult:
            step = teardownmod.Step(name=name, bound_s=bound_s, run=run)
            _open(name)
            result = teardownmod.run_step(
                step,
                logger=log,
                label=START_STEP_LABEL,
                thread_prefix=START_THREAD_PREFIX,
                carry_on=START_CARRY_ON,
            )
            _close(name)
            return result

        def _borrow() -> Any:
            """The SDK client, inside `START_CLIENT_BOUND_S`. `None` if not."""
            box: dict[str, Any] = {}

            def _run() -> None:
                try:
                    built, _factory = self._start_pose_seam()
                except Exception as exc:  # noqa: BLE001 -- a reason, not a raise
                    _write(
                        START_CLIENT_STEP,
                        skipped_reason=(
                            f"could not borrow an SDK client: "
                            f"{type(exc).__name__}: {exc}"
                        ),
                    )
                    return
                if _write(START_CLIENT_STEP, borrowed_client=True):
                    box["sink"] = built
                    return
                # LATE. `ReachyMini()` returned after its bound fired, so the
                # assert has already carried on without it -- and this object
                # holds the robot connection. Release it rather than leak it:
                # this is the one part of an abandoned step that CAN be
                # cancelled, so it is.
                try:
                    detail = close_robot_sink(built)
                except Exception as exc:  # noqa: BLE001
                    detail = f"{type(exc).__name__}: {exc}"
                _write(START_CLIENT_STEP, client_released=detail)

            result = _run_step(START_CLIENT_STEP, START_CLIENT_BOUND_S, _run)
            record["client_step"] = _verdict(result)
            sink = box.get("sink")
            if sink is None and record["skipped_reason"] is None:
                record["skipped_reason"] = (
                    f"the SDK client did not arrive inside its "
                    f"{result.bound_s:.2f}s bound ({result.outcome}); no pose "
                    f"was commanded"
                )
            return sink

        sink = self.robot_sink
        borrowed = False
        if sink is None:
            if self._start_pose_seam is None:
                record["skipped_reason"] = (
                    "no robot sink and no SDK seam builder: nothing to "
                    "assert a pose on"
                )
                log.info("start pose not asserted: %s", record["skipped_reason"])
                return
            sink = _borrow()
            if sink is None:
                log.info("start pose not asserted: %s", record["skipped_reason"])
                return
            borrowed = True

        record["attempted"] = True

        def _run() -> None:
            try:
                _write(
                    START_POSE_STEP,
                    automatic_body_yaw=sdkmod.assert_automatic_body_yaw(sink),
                )
                _write(
                    START_POSE_STEP,
                    pose=sdkmod.assert_start_pose(
                        sink,
                        pose_factory=self._start_pose_factory(),
                        right_antenna_online=self.cfg.right_antenna_enabled,
                        antennas_present=self.antennas_present,
                    ),
                )
            finally:
                if borrowed:
                    # "released": the CLIENT, not the motors. A Reachy Mini
                    # with its motors released droops, which is the pose this
                    # assert exists to leave behind, not to command.
                    try:
                        detail = close_robot_sink(sink)
                    except Exception as exc:  # noqa: BLE001
                        log.exception("the borrowed SDK client did not close")
                        detail = f"{type(exc).__name__}: {exc}"
                    log.info("start pose: borrowed client released (%s)", detail)
                    _write(START_POSE_STEP, client_released=detail)

        result = _run_step(START_POSE_STEP, START_POSE_BOUND_S, _run)
        record["step"] = _verdict(result)
        log.info("start pose: %s", record)

    def _start_pose_factory(self):
        """The SDK's pose factory when the manager has one, else the stand-in.

        Read off the MANAGER for `motion_seam`'s reason -- what is running,
        not what was passed -- and `None` is fine: `sdk.assert_start_pose`
        falls back to the pure-stdlib stand-in, which is exact here because
        every argument of the neutral pose is zero.
        """
        return getattr(self.motion, "head_pose_factory", None)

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
        if self.cfg.http_hosts_fault:
            # A `.env` that still names `0.0.0.0` does not get to reopen the
            # LAN quietly. The default pair was kept and the reason is said
            # here and carried on `/status` under `http.config_fault`.
            log.error("BODY_HTTP_HOST refused: %s", self.cfg.http_hosts_fault)
        try:
            self.http_servers, self.http_binds = httpapi.serve(self)
            log.info(
                "local surface on %s:%d (%s)",
                ", ".join(row["host"] for row in self.http_binds if row["bound"]),
                self.cfg.http_port,
                ", ".join(httpapi.ROUTES),
            )
        except OSError as exc:
            # The REQUIRED address (loopback) was refused, which on a box that
            # booted can only mean the port is taken -- the old app is still
            # up (B.1.5). Say so and keep running: an app that exits is not
            # restarted. A head-link bind that fails is NOT this path; it is a
            # row in `http_binds` and the shell goes on serving on loopback.
            self._http_error = f"{type(exc).__name__}: {exc}"
            self.http_binds = [
                {
                    "host": self.cfg.http_hosts[0] if self.cfg.http_hosts else None,
                    "bound": False,
                    "error": self._http_error,
                }
            ]
            log.error(
                "could not bind %s:%d (%s) -- is the old app still running? "
                "Carrying on with no local surface.",
                self.cfg.http_hosts[0] if self.cfg.http_hosts else "?",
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
        # BEFORE the tick thread, always: rules 19.4's race. It is also
        # before the eyes light, so the head is on its way to neutral by the
        # time there is anything lit to read it against.
        self._assert_start_state()
        if self.motion is not None:
            log.info("motion seam: %s", self.motion_seam())
            self.motion.start()
        if self.motor_errors is not None:
            self.motor_errors.start()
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
        if self.touch_out is not None:
            self.touch_out.start()
        # NON-BLOCKING BY CONSTRUCTION, `eyes.start()`'s contract exactly: the
        # `amixer` calls, the parse and any raise happen on the service's own
        # worker, so a card that is slow, absent or wedged cannot delay the
        # brain link or the first `/status`. It is started BEFORE the audio
        # service so that a raise, when there is one, is in the device before
        # the microphone stream opens -- which is a convenience and not a
        # requirement: these are controls on the CARD and apply immediately to
        # whatever is already open, in both directions (results 40,
        # 2026-09-17). The outcome lands on `/status` under `gains`.
        self.gains.start()
        self.poller.start()
        self._clock_watch.start()
        self.link.start()
        self.status.start()
        if self.audio is not None:
            # AFTER the link, because the voice link's first act on a final is
            # `chat.send` through `link.send` -- and before `status`, no: the
            # order here is the one the failure modes want. A microphone that
            # opens while the brain socket is still connecting simply drops
            # its first finals at the gate (`dropped_no_socket`, counted), and
            # that is a counted, visible, one-second cost. The reverse -- a
            # brain link up and no audio -- is what the window is for.
            #
            # `start()` returns False rather than raising when there is no
            # sound card, and the shell carries on with `audio: unknown`:
            # `CameraService.start`'s contract, for its reason.
            if not self.audio.start():
                log.warning(
                    "BODY_AUDIO is on and no audio device opened. The robot is "
                    "DEAF AND MUTE for this window; everything else is up and "
                    "/status carries the reason under `audio_detail`."
                )

    def wait(self) -> None:
        """Block until `stop()`. The process lives here."""
        while not self._stopped.is_set():
            self._stopped.wait(1.0)

    # -- the stop, and its budget --------------------------------------------

    def _teardown_plan(self) -> list[teardownmod.Step]:
        """The eleven steps, in order, each with its share of the budget.

        ALWAYS ELEVEN, whether or not the component exists. A step whose
        component is absent runs a no-op, which costs one thread start
        (tens of microseconds) and buys two things: the bounds still sum to
        `TEARDOWN_BUDGET_S` exactly on every box and every configuration, and
        the journal's teardown table has the SAME SHAPE on the robot as it
        does here -- so a window compares two runs row by row instead of
        matching names.

        THE ORDER IS NOT ARBITRARY and is unchanged from the hand-written
        stop this replaced, except at the front, where slice 3 put the audio:

          audio         -- FIRST, for two reasons. It is the only step with a
                           frame to send on the way out (`chat.abort` with
                           reason `shutdown`), and that frame needs the link
                           still up. And the microphone is the most
                           privacy-carrying thing this app owns: a stop closes
                           it at the first opportunity, not the last.
          status, link  -- stop talking to the brain before anything it
                           describes goes away.
          pose_out      -- the reader of the manager, before the manager.
          touch_out     -- the other reader of the manager, for the same
                           reason, and it also reads the SDK object, so it
                           stops before the `sdk` step closes that client.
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
            # EVERY bound address, in one step and under one bound. The step
            # count stays eleven (see this method's docstring): a surface on
            # two sockets is still one surface, and splitting it would change
            # the shape of the journal's teardown table on the robot for a
            # reason that is not a component.
            for server in self.http_servers:
                server.shutdown()
                server.server_close()

        def _sdk_close() -> None:
            # After `motion`, because the manager must stop sending to the sink
            # before the sink is disconnected; before interpreter exit, which is
            # the whole point. `close_robot_sink` explains why this is
            # `client.disconnect()` and not the context manager's `__exit__`.
            # BRIEF 655: the daemon's log stream goes with the client that
            # reads the same daemon -- an `Event.set()` and a close, no join.
            if self.motor_errors is not None:
                self.motor_errors.stop()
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
            _step("audio", self.audio, self.audio.stop if self.audio else None),
            _step("status", self.status, self.status.stop),
            _step("link", self.link, self.link.stop),
            _step("pose_out", self.pose_out, self.pose_out.stop if self.pose_out else None),
            _step("touch_out", self.touch_out,
                  self.touch_out.stop if self.touch_out else None),
            _step("motion", self.motion, self.motion.stop if self.motion else None),
            _step("sdk", self.robot_sink, _sdk_close),
            _step("eyes", self.eyes, self.eyes.stop if self.eyes else None),
            _step("poller", self.poller, self.poller.stop),
            _step("camera", self.camera, self.camera.stop if self.camera else None),
            # The owner is the LIST, so an empty list (nothing bound) runs the
            # no-op and the step still exists -- which is what keeps the
            # teardown table the same eleven rows on every box.
            _step("http", self.http_servers or None, _http_stop),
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

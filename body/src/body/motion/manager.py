"""MovementManager — the new vector-summed motion system.

Drop-in replacement for the legacy `MovementManager` in
`src/rrrobot/moves.py`. The public API surface matches so callers
(audio_coordinator, core_tools, main, debug_api) don't change. See
§9 of docs/motor-control-rewrite.md for the full mapping.

Architecture (see §4 of the design doc):

  - Tick thread runs at ~47 Hz.
  - 9 spring-mass-damper channels (head xyz/rpy + body_yaw + antennas).
  - Voices contribute to a per-tick ForceBus via pull / impulse /
    gravity / modulation; the integrator turns those into per-channel
    acceleration and a final pose.
  - EmotionState is the global modulation source. Bumps come in via the
    command queue; an EmotionVoice translates current intensities into
    bus contributions every tick.

Thread model (§12 of the design doc):

  - This file's tick thread is the SOLE writer of `channels`, `voices`,
    and `emotion_state`.
  - All other threads communicate via the command queue (for discrete
    state changes) or `_speech_state_lock` (for high-frequency continuous
    updates like speech amplitude).

WHAT CHANGED ON THE LIFT INTO `body` (task 38 Part D.1, 2026-09-14)

  Everything above is carried. Six things changed, and all six are edges:

  1. `reachy_mini` is gone. `ReachyMini` becomes the `RobotSink` protocol
     and `create_head_pose` becomes an injectable `HeadPoseFactory`, both
     in `head.py` -- which also carries trap 2 (the two call shapes with
     different units) and the keyword-only, no-default-flags defence
     against it.
  2. `numpy` is gone. The send dedup was `np.max(np.abs(head - last))`
     over a 4x4; it is `head.max_abs_diff` now, sixteen floats in pure
     Python, and it works against an `ndarray` just as well -- which
     matters because on the robot the matrix comes from the SDK. The
     `np.ndarray` type hints were cosmetic and are `Any`. The package is
     therefore stdlib-only and `body/pyproject.toml`'s `dependencies = []`
     needed no widening: see the report in `docs/results/38-*.md` D.1.
  3. `rrrobot.config`'s singleton is gone. Eleven values become
     `MotionConfig` (`config.py`), built from the shell's `pick` -- process
     environment first, then the robot's `.env` -- under a `BODY_MOTION_`
     prefix, with no read at import time. Rules 19.4 records both hazards
     that shape forecloses.
  4. The swallowed `set_target` exception is COUNTED, at WARNING, with its
     words kept, and sends attempted are counted separately from sends
     acknowledged (`health.py`). The no-retry decision is carried
     unchanged; the debug level is not. This is the one addition beyond
     the lift and it exists because of rules 19.6 item 2.
  5. The real-time priority outcome is recorded on the health surface
     instead of only at debug (rules section 14: "a body running without
     RT scheduling looks identical to one that got it").
  6. Two shutdown paths learned to report rather than only to log.

  What deliberately did NOT change, because rules 19 says what breaks:
  the two-pass integrator call, `bus` reuse and its reset inside `step`,
  the channel list identity, the string suppression keys, the sender
  thread and its condition variable with the SDK call OUTSIDE it, the
  `native_id` form of the RT request, the daemon threads, the latest-wins
  commit, the first-tick-always-sends rule, and -- the one that latches --
  `step` running on EVERY tick with only the pose build gated.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from queue import Empty, Queue
from typing import Any

from .budget import HeadSpeedBudget
from .bus import ForceBus
from .channels import (
    CH_ANT_LEFT,
    CH_ANT_RIGHT,
    CH_BODY_YAW,
    CH_HEAD_PITCH,
    CH_HEAD_ROLL,
    CH_HEAD_TX,
    CH_HEAD_TY,
    CH_HEAD_TZ,
    CH_HEAD_YAW,
    N_CHANNELS,
    Channel,
    build_default_channels,
)
from .config import MotionConfig
from .emotion import MAX_INTENSITY, PRUNE_THRESHOLD, EmotionState
from .head import RobotSink, create_head_pose, max_abs_diff, snapshot_head
from .headframe import HeadFrameAngles, head_angles_from_matrix
from .health import MotionHealth, StallWatch
from .integrator import TARGET_HZ, step
from .limiter import FOLLOW_EVERY_TICKS, FollowWatch, SendLimiter
from .sdk import RIGHT_ANTENNA_HOLD_RAD, release_right_antenna
from .voices import (
    AttentionVoice,
    BreathingVoice,
    ConfusedShakeVoice,
    DirectedTurnVoice,
    EmotionVoice,
    ListeningVoice,
    LookVoice,
    MoodVoice,
    MotionReactionVoice,
    NodVoice,
    ParkVoice,
    ProcessingVoice,
    RestingVoice,
    SpeechWobbleVoice,
    SurprisedImpulseVoice,
)

logger = logging.getLogger(__name__)


# Tolerance for de-duping `set_target` calls. Matches the legacy
# manager's values in `_HEAD_ATOL` / `_ANT_ATOL` / `_YAW_ATOL` —
# ~1mm in translation, ~0.06° in rotation.
_HEAD_ATOL = 1e-3
_ANT_ATOL = 1e-3
_YAW_ATOL = 1e-4

# Per-channel tolerance for the pre-matrix-build dedup. Mirrors the
# matrix-level atols in _issue_command — same scale, but compared
# against channel.p directly so we can skip the `create_head_pose`
# matrix build entirely on idle ticks. Body_yaw uses the tighter
# _YAW_ATOL (1e-4) because body rotation is visible at small offsets
# from a non-zero target — a loose body atol leaves a visible
# settling gap when the head sustains an off-axis face track.
_CHANNEL_QUIET_ATOL = 1e-3

#: `head_pulls` probe cadence: one tick in 25 (~0.5 s at the loop's rate).
HEAD_PULLS_EVERY_TICKS = 25
#: Bound on the voices listed (there are fewer than this registered).
HEAD_PULLS_MAX_VOICES = 24


def _antennas_quiet(
    now: tuple[float, float] | None, last: tuple[float, float] | None,
) -> bool:
    """BRIEF 894: the dedup's antenna half. Absent antennas (None) are quiet
    against absent ones, so their channels alone never cause a send."""
    if now is None or last is None:
        return now is None and last is None
    return abs(now[0] - last[0]) < _ANT_ATOL and abs(now[1] - last[1]) < _ANT_ATOL


def _head_pulls_view(probe: dict) -> dict:
    """The probe as bounded JSON: `{voice: {"roll": {"w", "target"}, ...}}`,
    radians, four decimals; at most `HEAD_PULLS_MAX_VOICES` voices."""
    names = {CH_HEAD_ROLL: "roll", CH_HEAD_PITCH: "pitch"}
    out: dict = {}
    for voice in sorted(probe)[:HEAD_PULLS_MAX_VOICES]:
        out[voice] = {
            names[ch]: {"w": round(w, 4), "target": round(tg, 4)}
            for ch, (w, tg) in sorted(probe[voice].items()) if ch in names
        }
    return out


class SpeechMotionWatch:
    """BRIEF 840: one INFO line per stretch of speech motion, in the journal.

    The 5 s `vector-motion` line samples the amplitude once per five seconds,
    so a 3 s reply can fall between two samples and read as no motion at all.
    This line answers "what was the head sent while it spoke" per reply: the
    stretch's length, its peak amplitude, the peak roll and height offsets the
    wobble added to the integrator's output, and the range of the head roll and height actually
    SENT (after the send limiter) across it. A stretch opens on the first tick
    with an amplitude over the wobble's threshold or an offset applied, and
    closes on the first tick with neither (the level and the voice's eased
    amplitude both fall to exactly 0.0 at their floors). Counts only;
    never raises into the tick.
    """

    __slots__ = ("active", "since", "ticks", "peak_amp", "peak_roll", "peak_z",
                 "roll_lo", "roll_hi", "z_lo", "z_hi", "stretches")

    def __init__(self) -> None:
        self.active = False
        self.stretches = 0
        self._reset(0.0)

    def _reset(self, t: float) -> None:
        self.since = t
        self.ticks = 0
        self.peak_amp = 0.0
        self.peak_roll = 0.0
        self.peak_z = 0.0
        self.roll_lo = self.z_lo = math.inf
        self.roll_hi = self.z_hi = -math.inf

    def note(self, amp: float, offsets: tuple[float, float],
             sent_roll: float, sent_z: float, t: float) -> None:
        moving = amp >= 1e-4 or offsets[0] != 0.0 or offsets[1] != 0.0
        if moving and not self.active:
            self.active = True
            self._reset(t)
        if not self.active:
            return
        if moving:
            self.ticks += 1
            self.peak_amp = max(self.peak_amp, amp)
            self.peak_roll = max(self.peak_roll, abs(offsets[0]))
            self.peak_z = max(self.peak_z, abs(offsets[1]))
        self.roll_lo = min(self.roll_lo, sent_roll)
        self.roll_hi = max(self.roll_hi, sent_roll)
        self.z_lo = min(self.z_lo, sent_z)
        self.z_hi = max(self.z_hi, sent_z)
        if not moving:
            self.active = False
            self.stretches += 1
            logger.info(
                "speech-motion: stretch %d, %.2fs, %d ticks; peak amp %.3f; "
                "peak offset roll %.1f deg, tz %.1f mm; sent roll %.1f..%.1f deg, "
                "tz %.1f..%.1f mm",
                self.stretches, t - self.since, self.ticks, self.peak_amp,
                math.degrees(self.peak_roll), self.peak_z * 1000.0,
                math.degrees(self.roll_lo), math.degrees(self.roll_hi),
                self.z_lo * 1000.0, self.z_hi * 1000.0,
            )


_CHANNEL_QUIET_ATOLS: tuple[float, ...] = (
    _HEAD_ATOL, _HEAD_ATOL, _HEAD_ATOL,    # head.tx / ty / tz
    _HEAD_ATOL, _HEAD_ATOL, _HEAD_ATOL,    # head.roll / pitch / yaw
    _YAW_ATOL,                              # body_yaw — tighter
    _ANT_ATOL, _ANT_ATOL,                   # ant_left / right
)

# Global head-pitch offset applied right before pose is sent to the SDK.
# +pitch = head down on this hardware. Applies in every state (idle,
# tracking, emotion, speech) — purely a final offset on the commanded
# pose, not part of the spring dynamics. Lives outside channel.p so
# voices' equilibria stay consistent with their target values and
# tests don't need to know about it.
HEAD_PITCH_OFFSET_RAD = math.radians(5.0)
#: BRIEF 629c: the start assert's goto pose (`sdk.assert_start_pose`, every
#: channel 0 and the head level as SENT) in channel terms: where the send
#: limiter starts.
START_POSE_CHANNELS: tuple[float, ...] = tuple(
    -HEAD_PITCH_OFFSET_RAD if i == CH_HEAD_PITCH else 0.0 for i in range(9))

# Realtime scheduling priority for the tick thread on Linux. Soft
# real-time so the integrator's pacing isn't disturbed by other
# threads on a busy pi CM4. Silently no-op if the platform doesn't
# support it or the process lacks CAP_SYS_NICE / root.
_TICK_THREAD_RT_PRIORITY = 40

# The audio subprocess's priority, which is NOT set here -- audio is
# slice 3's. It is spelled here because the RULE is the ORDERING, not
# either number (`docs/rules/body-motion.md` section 14): "audio outranks
# motion. A dropped motion tick is absorbed by the DT_MAX clamp and shows
# as a hair of jitter; a dropped audio callback is speech that no longer
# exists." The reason is measured, not aesthetic: setting audio above 40
# "fixes ~300 ms callback gaps that lost speech samples at the ALSA layer"
# (`rrrobot/config.py:232-237`). `test_audio_outranks_motion` asserts the
# relation so slice 3 cannot pick a number that inverts it by accident.
AUDIO_RT_PRIORITY = 50

# The sender thread gets NO real-time priority, deliberately: "it may wait
# on the daemon without competing with the integrator for a core"
# (`manager.py:549-550`). Carried.

# A `set_target` WebSocket send slower than this (ms) is counted in
# the 5 s diagnostic line — surfaces robot-daemon slowness (T2.4).
_SLOW_SEND_MS = 5.0


class MovementManager:
    """Coordinate robot movements at TARGET_HZ.

    Public API matches the legacy `rrrobot.moves.MovementManager` so
    call sites in main / audio_coordinator / tool dispatch don't change.
    """

    def __init__(
        self,
        current_robot: RobotSink,
        camera_worker: Any | None = None,
        *,
        motion_config: MotionConfig | None = None,
        head_pose_factory: Any = create_head_pose,
        health: MotionHealth | None = None,
        right_antenna_online: bool = True,
        antennas_present: bool = True,
    ) -> None:
        self.current_robot = current_robot
        #: BRIEF 894: whether the antennas are fitted at all, set by the
        #: shell from `BODY_ANTENNAS_PRESENT` and then by the console's
        #: `body.antennas_present` (the v2 `antennas` frame) through
        #: `set_antennas_present`. False: every pose is sent with
        #: `antennas=None` (the SDK's "leave them"), no torque release is ever
        #: issued, and the head and body yaw are exactly what they would have
        #: been -- the voices still integrate the antenna channels, they are
        #: just not sent. True: today's behaviour, decision 236's included.
        self.antennas_present = bool(antennas_present)
        #: Set when the antennas come back with the right one offline: the
        #: release decision 236 asks for is issued after the next acknowledged
        #: send, on the sender thread, so no second thread drives the SDK.
        self._release_on_next_send = False
        #: BRIEF 966 (decision 413): the right antenna is ONLINE unless the
        #: shell's `BODY_RIGHT_ANTENNA=0` says otherwise (brief 629b,
        #: decision 236, was offline by default). Offline, every pose
        #: this manager sends carries `RIGHT_ANTENNA_HOLD_RAD` in the right
        #: slot whatever the voices did to `CH_ANT_RIGHT` (the SDK takes both
        #: antennas or neither, `sdk.RIGHT_ANTENNA_HOLD_RAD`), and the torque
        #: release is re-issued when the sends come back after failing.
        self.right_antenna_online = bool(right_antenna_online)
        #: How many times the release was re-issued, and the last record.
        self.right_antenna_reissues = 0
        self.right_antenna_last_reissue: dict | None = None
        #: BRIEF 894: the release made when the antennas came back, or None.
        self.right_antenna_on_return: dict | None = None
        #: True while `set_target` is raising: the daemon is gone. The next
        #: acknowledged send is the reconnect.
        self._sends_failing = False
        # The three injected edges. Defaults are the off-robot ones so a
        # test constructs a manager with a fake sink and nothing else, which
        # is what the 24 lifted manager tests do.
        self.motion_config = motion_config or MotionConfig()
        #: `create_head_pose`'s shape. On the Reachy this is the SDK's own
        #: `reachy_mini.utils.create_head_pose`, passed down from
        #: `body.main.main()` via `body.motion.sdk.build_motion_seam()`; the
        #: default is this package's pure-stdlib stand-in, which is what
        #: every test and every box without the SDK runs and whose rotation
        #: composition is recorded UNTESTED. Which one is wired is reported
        #: on `/status` under `motion_seam`. NEVER called positionally and
        #: never without both unit flags -- see `head.py`, trap 2.
        self.head_pose_factory = head_pose_factory
        #: The surface that makes a healthy-looking loop over a frozen robot
        #: visible. Constructed here rather than by the caller so a manager
        #: always has one; the caller passes its own to share a clock.
        self.health = health or MotionHealth()
        # Mutable, and in the OLD app it was set after construction
        # (`self.movement_manager.camera_worker = self.camera_worker` in
        # rrrobot's main). In this package `BodyShell._build_motion` passes
        # it to the constructor instead and nothing reassigns it; the slot
        # stays writable because the tick re-binds it onto the voices every
        # pass. The voice reads it each tick — None is handled gracefully.
        self.camera_worker = camera_worker

        # Integrator state.
        self.channels: list[Channel] = build_default_channels()
        self.emotion_state = EmotionState()
        # Reused across every tick — saves 7 list-of-9 allocations per
        # tick (≈330 list slots/sec at 47 Hz) and removes the only
        # meaningful GC pressure from the hot path. integrator.step
        # calls bus.reset() internally when one is passed.
        self._bus = ForceBus(N_CHANNELS)
        # `/status` pose_out.head_pulls (body 0.8.19): the last probed tick.
        self._head_pulls: dict = {}
        self._probe_countdown = 1
        # TASK 145. The head's angular-speed budget: the one velocity bound
        # no writer can reach, applied inside `step` at the only place in
        # this package that assigns `Channel.v`. Constructed here and never
        # optional on a real manager -- a cap that the robot can be built
        # without is a cap that will be. There is deliberately NO env knob:
        # the cap is derived from the two declared slews in code
        # (`budget.py`), and a knob would be a second place for the value to
        # live and a second thing to read before believing a measurement.
        self._head_budget = HeadSpeedBudget()
        #: BRIEF 629c: the last bound before the SDK (`limiter.py`). Every
        #: pose `_assemble_pose` builds is `self._sent`, the limiter's output
        #: for this tick's channel positions. It starts where the start
        #: assert's goto ends (`sdk.assert_start_pose`: the neutral pose, SENT
        #: pitch 0, so channel pitch -HEAD_PITCH_OFFSET_RAD), and the first
        #: ticks ramp from there to the channels' rest.
        self._limiter = SendLimiter(self.channels,
                                    pitch_offset_rad=HEAD_PITCH_OFFSET_RAD,
                                    caps=self._head_budget.caps)
        self._limiter.reset(START_POSE_CHANNELS)
        self._sent: list[float] = list(self._limiter.out)
        #: BRIEF 629c: whether the head follows what is sent (`FollowWatch`).
        self._follow = FollowWatch()
        self._follow_countdown = FOLLOW_EVERY_TICKS
        #: BRIEF 639: measured-head reads that failed (`get_measured_head`).
        self.measured_read_errors = 0
        self._lease_seen: dict[int, int] = {}
        self.health.attach_head_budget(self._head_budget)
        # Snapshot of channel positions at the last `set_target` call,
        # used by `_channels_quiet_since_last_send` to short-circuit
        # the `create_head_pose` matrix build (≈10–20 µs) when nothing
        # has moved enough to matter. `None` until the first send so
        # the first tick always issues a command, putting the robot in
        # a known state regardless of any pre-start drift.
        self._last_commanded_p: list[float] | None = None
        # Voices: list-of-voices is the canonical voice registry. Always-
        # alive voices stay registered for the lifetime of the manager;
        # transient voices (Look / Nod / Park / SurprisedImpulse) are
        # appended on demand and pruned when their `is_alive` returns False.
        self._breathing = BreathingVoice()
        self._emotion_voice = EmotionVoice(self.emotion_state)
        # Phase F: AttentionVoice replaces GazeStandinVoice. Same name
        # ("AttentionVoice"), so any voice that suppresses the gaze
        # target (LookVoice, ParkVoice) keeps working unchanged. The
        # difference is the input contract — AttentionVoice reads the
        # RAW look_at_image target from `camera_worker.get_attention_target()`
        # and the integrator's spring does all the smoothing.
        self._gaze_voice = AttentionVoice(
            camera_worker=self.camera_worker,
            emotion_state=self.emotion_state,
            channels=self.channels,
        )
        self._listening_voice = ListeningVoice()
        self._processing_voice = ProcessingVoice()
        self._wobble_voice = SpeechWobbleVoice(emotion_state=self.emotion_state)
        self._mood_voice = MoodVoice(self.emotion_state)
        #: Body 0.8.22, brief 629: the held mood sets the pace of breathing.
        self._breathing.pace = self._mood_voice.breath
        # Aesthetic "react to motion" reflex (default-OFF behind MOTION_REACT_ENABLED). Reads the
        # camera tick's frame-diff flick target and adds a brief decaying yaw pull. camera_worker is
        # attached late each tick (like _gaze_voice), since it's set after construction.
        self._motion_voice = MotionReactionVoice(
            camera_worker=self.camera_worker,
            weight=self.motion_config.motion_react_weight,
            release_s=self.motion_config.motion_react_release_s,
            gaze_duck=self.motion_config.motion_react_gaze_duck,
            channels=self.channels,
        )
        # The doze body (brain `rest` frame → depth-scaled pose + heaviness +
        # attention fade). Always registered; inert at depth 0 / REST_ENABLED off.
        self._resting_voice = RestingVoice(
            enabled=self.motion_config.rest_enabled,
            pitch=self.motion_config.rest_pitch_target,
            tz=self.motion_config.rest_tz_target,
            ant_droop=self.motion_config.rest_ant_droop,
            ant_full=self.motion_config.rest_ant_full,
            ant_settle_s=self.motion_config.rest_ant_settle_s,
            head_weight=self.motion_config.rest_head_weight,
            ant_weight=self.motion_config.rest_ant_weight,
        )
        # Motion self-noise reporter (commit gate) — wired via
        # set_motion_report(). NOTHING IN THIS PACKAGE CALLS THAT: the body
        # shell opens no audio, so there is no bridge to report to and this
        # stays None, which the tick handles by skipping the report. The
        # setter is kept for the slice that opens audio; it is not wiring
        # that exists today. (Audited 2026-09-15.)
        self._motion_report = None
        # Emotion-expression observer (LED eyes) — wired via
        # set_on_emotion(). Fired as callback(name, delta) on every
        # queue_emotion bump. Best-effort; must not block (expected to
        # enqueue and return). NOTHING IN THIS PACKAGE CALLS THE SETTER --
        # the shell drives no LEDs — so this stays None and the bump is
        # simply not observed. Kept for the slice that adds them.
        # (Audited 2026-09-15.)
        self._on_emotion = None
        # Identity-set used by `_prune_transients` and `_prune_dead_voices`
        # to detect "always-on" voices — these stay registered even when
        # their gated state is off.
        self._always_on: tuple = (
            self._breathing,
            self._emotion_voice,
            self._gaze_voice,
            self._listening_voice,
            self._processing_voice,
            self._wobble_voice,
            self._mood_voice,
            self._motion_voice,
            self._resting_voice,
        )
        self.voices: list = list(self._always_on)

        # State mirrors exposed to `get_status()` / `is_idle()`.
        self._is_listening = False
        self._processing = False

        # Speech amplitude — pulled from the audio subprocess's
        # shared-memory slot once per tick via `_amplitude_source`
        # (T1.2). Replaces the `EvtWobbleAmplitude` event the audio
        # coordinator used to forward. `set_amplitude_source` wires
        # the getter. BRIEF 840, body 0.8.33: `BodyShell` now calls it
        # with `AudioService.speech_amplitude`; from the lift (task 38
        # D.1) to 0.8.32 nothing did, this stayed None and the wobble
        # read 0.0 on every reply. None still means no audio service
        # (`BODY_AUDIO` off, or a test), and every tick then reads 0.0.
        # No lock: the source is a plain `RawValue.value` read, which
        # is atomic, and the tick thread is its only hot reader.
        self._amplitude_source: Any | None = None
        #: BRIEF 840: one line per spoken stretch, what the head was sent.
        self._speech_motion = SpeechMotionWatch()

        # Tick loop control.
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        # set_target sender thread (caveat 1). The blocking WebSocket
        # send to the robot daemon runs here, not on the tick thread,
        # so a slow daemon can't drag the 47 Hz integrator down. The
        # tick commits the latest pose to `_pending_pose` (latest-wins:
        # a slow sender coalesces intermediate poses and sends the
        # freshest); `_sender_loop` drains it. `_stop_event` is shared.
        self._sender_cv = threading.Condition()
        self._pending_pose: tuple | None = None
        self._sender_thread: threading.Thread | None = None
        #: The watchdog. Started by `start()`; `None` when the manager is
        #: driven tick-by-tick from a test, which is why every stall test
        #: drives `StallWatch.check()` directly against a fake clock rather
        #: than sleeping through a real two seconds.
        self._stall_watch: StallWatch | None = None
        self.target_frequency = TARGET_HZ
        self.target_period = 1.0 / TARGET_HZ
        # Idle detection — `is_idle()` reads `_last_activity_time`.
        self._last_activity_time = time.monotonic()
        self.idle_inactivity_delay = 0.3

        # Command queue. Drained at the top of each tick; the only
        # writer to `voices` / `emotion_state` / `_is_listening` etc.
        self._command_queue: Queue[tuple[str, Any]] = Queue()

        # Shared state (read across threads — body-follow's stability
        # check, `is_idle`, `get_status`). Guarded by a tiny lock; never
        # held during a tick.
        self._shared_lock = threading.Lock()
        self._shared_commanded_head_yaw = 0.0
        self._shared_commanded_body_yaw = 0.0
        self._shared_last_activity = self._last_activity_time
        self._shared_is_listening = False
        # Touch proprioception snapshot (touch.py): the last SENT head 4×4
        # (the reference for commanded-vs-present pose error) + the fastest
        # commanded channel speed (its motion gate). The matrix reference is
        # safe to hand out — `_issue_command` stores a fresh copy per send
        # and never mutates it in place.
        self._shared_commanded_head: Any = None
        self._shared_max_speed = 0.0

        # `set_target` dedup state.
        #
        # TRAP 2, AT THE EXACT LINE THAT SETS IT. The source built this
        # neutral pose as `create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)`
        # (`manager.py:276`) -- six positional zeros, `degrees=True`, no
        # `mm` -- while the TICK builds its pose all-keyword with
        # `degrees=False, mm=False` (`manager.py:808-817`). Two call shapes
        # for one function, differing in units, and the positional one is
        # harmless only because every argument is zero. Copied into the tick
        # it is 57.3x on every rotation and 1000x on every translation,
        # silent, and it reads as a tuning problem.
        #
        # So this call is written the TICK's way, to the character: all six
        # keywords, both unit flags explicit, radians and metres. The zeros
        # make it identical in value to the source's, and identical in FORM
        # to the one that must be copied. `head.create_head_pose` is
        # keyword-only with no flag defaults, so the source's form is now a
        # TypeError here rather than a wrong number.
        neutral_head = self.head_pose_factory(
            x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0,
            degrees=False, mm=False,
        )
        self._last_sent_head: Any = None
        self._last_sent_antennas: tuple[float, float] | None = None
        self._last_sent_yaw: float | None = None
        self._last_commanded_pose: tuple[Any, tuple[float, float], float] = (
            neutral_head, (0.0, 0.0), 0.0,
        )

        # Diagnostics — sampled by the 5 s logging window.
        self._sends_in_window = 0
        # set_target send-time tracking (T2.4): count of sends slower
        # than `_SLOW_SEND_MS` and the slowest, both per 5 s window.
        self._slow_sends_in_window = 0
        self._max_send_ms_in_window = 0.0

    # ------------------------------------------------------------------
    # Public API — matches legacy MovementManager so callers don't change.
    # ------------------------------------------------------------------

    def queue_emotion(
        self, emotion_name: str, delta: float = 0.8, *, facing: bool = True,
    ) -> None:
        """Bump the emotional state. Additive with decay; multiple bumps
        of the same emotion stack (capped at MAX_INTENSITY).

        `facing=False` withholds this activation's pulls on the facing
        channels (`channels.FACING_CHANNELS`), which is body 0.8.10's half of
        brief 156(b): a composed social act during an active conversation
        animates without aiming the head. The default is True, so every
        existing caller and every frame that does not say otherwise gets the
        full spec -- ABSENT MEANS TODAY'S BEHAVIOUR.
        """
        self._command_queue.put(
            ("emotion_bump", (emotion_name, delta, facing))
        )
        # Mirror the bump onto the LED-eyes observer, if wired. Best-effort:
        # the observer enqueues its own work, so this stays off the hot path
        # and a failing observer can't disrupt motion. NOT fired by
        # queue_emotion_set (the debug hold refresh) — the eyes react once
        # per bump, not on every sustain tick.
        cb = self._on_emotion
        if cb is not None:
            try:
                cb(emotion_name, delta)
            except Exception:  # noqa: BLE001
                logger.debug("on_emotion observer raised", exc_info=True)

    def set_on_emotion(self, callback) -> None:
        """Register an observer fired on every queue_emotion bump:
        ``callback(name, delta)``. Used to mirror emotion bumps onto the LED
        eyes. Best-effort — the callback must not block."""
        self._on_emotion = callback

    def queue_emotion_set(self, emotion_name: str, intensity: float) -> None:
        """Set an emotion's intensity directly. Used by the debug API's
        hold mode to pin a cartoon pose at α=1.0 without re-firing
        SurprisedImpulseVoice on every refresh — `queue_emotion` would
        kick the impulse each time. Pair: queue_emotion(name, MAX) for
        the first bump (impulse fires), queue_emotion_set thereafter
        to sustain."""
        self._command_queue.put(("emotion_set", (emotion_name, intensity)))

    def queue_emotion_clear(self) -> None:
        """Wipe all emotion intensities. Used between debug-API tests
        to start each pose from a clean slate."""
        self._command_queue.put(("emotion_clear", None))

    def queue_look(self, direction: str, duration: float = 1.0) -> None:
        """Trigger a transient directional look. `duration` is currently
        ignored — LookVoice's envelope is fixed at ~1.1 s; revisit if
        callers actually use different durations."""
        self._command_queue.put(("look", direction))

    def look_yaw_with_hold(
        self,
        yaw_deg: float,
        turn_duration: float = 0.45,
        hold_duration: float = 2.0,
        pitch_deg: float = 0.0,
    ) -> None:
        """ReSpeaker DoA turn-toward-speaker. Registers a DirectedTurnVoice
        that pulls head.yaw + body_yaw hard toward `yaw_deg` (converted
        to radians) and suppresses gaze for the turn+hold window.
        `pitch_deg` (NEGATIVE = head UP on this hardware) optionally tilts
        the head during the turn — e.g. glance ~15° up toward a standing
        person when nobody is on-camera; 0 leaves pitch to gaze.
        """
        self._command_queue.put((
            "directed_turn",
            (yaw_deg, turn_duration, hold_duration, pitch_deg),
        ))

    def nod_acknowledge(self) -> None:
        """Brief pitch-dip nod, fires immediately."""
        self._command_queue.put(("nod", None))

    def set_mood(self, tag: str | None, intensity: float = 0.0, *,
                 valence: float | None = None, arousal: float | None = None) -> None:
        """Ambient mood from the brain's `mood` frame → MoodVoice: the
        arrival on a tag change, and (body 0.8.22, brief 629) the posture
        held for the felt `valence` and `arousal`. `tag=None` clears the tag.
        Thread-safe; deliberately does NOT mark activity — ambient mood is
        idle coloration, not an interaction."""
        self._command_queue.put(("set_mood", (tag, intensity, valence, arousal)))

    def set_motion_report(self, callback) -> None:
        """Wire the motion self-noise reporter (commit gate): `callback(wall_t)`
        is invoked from the tick thread while the body is audibly moving.
        In the old app main passed `audio.bridge.set_motion_active` (a
        lock-free shared-double store); IN THIS PACKAGE NOTHING CALLS THIS,
        because the body shell opens no audio. Set before start(); not
        thread-safe to swap mid-run."""
        self._motion_report = callback

    def set_listening(self, listening: bool) -> None:
        """Toggle listening state. Phase D adds `ListeningVoice`; for
        Phase C only the state flag is updated."""
        self._command_queue.put(("set_listening", listening))

    def set_processing(self, processing: bool) -> None:
        """Toggle 'thinking' state. Phase D adds `ProcessingVoice`."""
        self._command_queue.put(("set_processing", processing))

    def set_resting(self, depth: float, resting: bool,
                    event: str | None = None, reason: str = "",
                    sleep: float | None = None) -> None:
        """Update the doze body (brain `rest` frame, or the local TTS
        auto-wake). depth 0..1 scales the whole arc; `resting` flips the
        binary bits; event 'wake'/'stir' shapes the transition. BRIEF 637:
        `sleep`, the frame's depth under the resting line, tells a doze from
        deep sleep (None: the full pose, as before)."""
        self._command_queue.put(("set_resting", (depth, resting, event, reason, sleep)))

    def set_amplitude_source(self, source: Any) -> None:
        """Wire the speech-amplitude getter (T1.2).

        `source` is a zero-arg callable returning the latest TTS RMS
        amplitude in [0, 1] — `AudioBridge.get_speech_amplitude`,
        which reads the audio subprocess's shared-memory slot. The
        tick thread samples it once per tick via `_sample_amplitude`.
        In the old app this was called once at startup before `start()`;
        here `BodyShell.__init__` calls it once the audio service exists
        (brief 840; until 0.8.33 nothing did). A plain attribute
        assignment is atomic enough either way.
        """
        self._amplitude_source = source

    def _sample_amplitude(self) -> float:
        """Latest TTS speech amplitude in [0, 1]. Pulled from the
        audio subprocess's shared-memory slot via the source callable
        wired by `set_amplitude_source`; 0.0 before the audio bridge
        is connected (or after it zeroes the slot on subprocess
        stop / crash — that is the staleness guard)."""
        src = self._amplitude_source
        return src() if src is not None else 0.0

    def queue_park(self, duration: float = 2.0) -> None:
        """Park: pull every channel to 0 with broad suppression. Used by
        `stop_moves` and shutdown."""
        self._command_queue.put(("park", duration))

    def stop_moves(self) -> None:
        """Alias for `queue_park()` to match the legacy public API."""
        self.queue_park()

    def clear_move_queue(self) -> None:
        """Clear all transient voices (Look / Nod / Park / etc.).
        The continuous voices (Breathing / Emotion / Gaze) stay alive."""
        self._command_queue.put(("clear_transients", None))

    def is_idle(self) -> bool:
        """Robot has been quiet for at least `idle_inactivity_delay`
        seconds and isn't listening / processing / emoting.

        Voice-land definition (§9 of the design doc):
          no transient voices alive
          AND not listening
          AND not processing
          AND max emotion intensity < 0.2
        """
        with self._shared_lock:
            if self._shared_is_listening:
                return False
            if time.monotonic() - self._shared_last_activity < self.idle_inactivity_delay:
                return False
        # `_processing` is a long-lived state flag set via the command
        # queue, so reading without a lock is fine — at worst we observe
        # one tick of staleness, identical to any other shared state.
        if self._processing:
            return False
        # Heavy state reads only after the cheap shared-state checks fail.
        # These touch tick-thread state — safe because we only read
        # `len(voices)` and dominant intensity, both consistent point-
        # in-time snapshots even without locking.
        for v in self.voices:
            if isinstance(v, (
                LookVoice,
                NodVoice,
                ParkVoice,
                SurprisedImpulseVoice,
                ConfusedShakeVoice,
                DirectedTurnVoice,
            )):
                return False
        _, intensity = self.emotion_state.dominant()
        if intensity >= 0.2:
            return False
        return True

    def get_status(self) -> dict:
        """Snapshot of integrator state for the debug API.

        Returned dict is JSON-serialisable. Channel positions are in
        the channel's native units (m for translations, rad for
        rotations); velocities included for tuning diagnostics.
        Emotion intensities are the raw [0, 1.5] values from
        EmotionState. Wobble amplitude is the latest from the
        cross-thread slot.
        """
        with self._shared_lock:
            commanded_head_yaw = self._shared_commanded_head_yaw
            is_listening = self._shared_is_listening
        speech_amp = self._sample_amplitude()
        # Tick-thread state reads — consistent enough for diagnostics
        # without locking.
        channels_data = {}
        for name, ch_id in (
            ("head.tx", CH_HEAD_TX),
            ("head.ty", CH_HEAD_TY),
            ("head.tz", CH_HEAD_TZ),
            ("head.roll", CH_HEAD_ROLL),
            ("head.pitch", CH_HEAD_PITCH),
            ("head.yaw", CH_HEAD_YAW),
            ("body_yaw", CH_BODY_YAW),
            ("ant_left", CH_ANT_LEFT),
            ("ant_right", CH_ANT_RIGHT),
        ):
            ch = self.channels[ch_id]
            channels_data[name] = {
                "p": ch.p,
                "v": ch.v,
            }
        return {
            "is_listening": is_listening,
            "processing": self._processing,
            "commanded_head_yaw": commanded_head_yaw,
            "speech_amplitude": speech_amp,
            "emotion": self.emotion_state.snapshot(),
            "voices": [v.name for v in self.voices],
            "channels": channels_data,
        }

    def send_limiter_detail(self) -> dict:
        """`/status` `motion_seam.send_limiter` (brief 629c)."""
        return self._limiter.detail()

    def head_follow_detail(self) -> dict:
        """`/status` `motion_seam.head_follow` (brief 629c)."""
        return self._follow.detail()

    def get_commanded_head_yaw(self) -> float:
        """Cross-thread getter for camera_worker's body-follow stability
        check (Phase F). Returns the last commanded head.yaw position."""
        with self._shared_lock:
            return self._shared_commanded_head_yaw

    def get_commanded_body_yaw(self) -> float:
        """Cross-thread getter for body-follow's pursuit (brief 642): the
        body yaw the send limiter last SENT, the yaw its head-to-body bound
        holds the head against."""
        with self._shared_lock:
            return self._shared_commanded_body_yaw

    def get_measured_head(self) -> HeadFrameAngles | None:
        """BRIEF 639: where the head IS, in contract degrees, or None.

        `current_robot.get_current_head_pose()` -- on the robot the SDK's
        cached copy of the daemon's `head_pose` message, its forward
        kinematics of the joints, published every control-loop pass (50 Hz,
        `daemon/backend/robot/backend.py`) -- decomposed by
        `headframe.head_angles_from_matrix`. Called by `PoseReporter` on its
        own thread when it builds a frame (the read is of a cached message, as
        `touch.py`'s 50 Hz read is). Never raises: a sink without the reader
        (off the robot), the SDK's assert before its first message, or a
        matrix it cannot read is None and counted, and the pose frame then
        says `measured: null` -- perception falls back to the sent pose and
        marks that it did."""
        read = getattr(self.current_robot, "get_current_head_pose", None)
        if read is None:
            return None
        try:
            return head_angles_from_matrix(read())
        except Exception:  # noqa: BLE001 -- pre-first-message, a shape we were not promised
            self.measured_read_errors += 1
            return None

    def head_pulls(self) -> dict:
        """Each voice's pull on head roll and pitch at the last probed tick.

        `/status` `pose_out.head_pulls` (body 0.8.19, brief 475's ruling): a
        held tilt is readable voice by voice, live. Replaced whole on the
        tick thread every `HEAD_PULLS_EVERY_TICKS`, so a reader holds one
        consistent dict without a lock."""
        return self._head_pulls

    def get_commanded_pose(self) -> dict:
        """Lean commanded camera pose for the perception spatial map (spatial-object-memory SPEC,
        Phase 0). Channel positions are the commanded spring targets in radians. Read without the
        lock — the same pattern movement_status() uses (a float read under the GIL is consistent
        enough for diagnostics, and the map only writes bearings on low-velocity frames anyway).
        Camera azimuth = body_yaw + head_yaw; elevation = head_pitch.

        `head_roll_rad` is here for an INSTRUMENT and not for the map (2026-09-18):
        roll is on no wire frame, so a roll that stops moving is visible only in
        the Pi's own 5 s diagnostic line. `PoseReporter` reads it from here and
        publishes it on `/status`, which is the surface the other box can see.
        A reader that does not know the key is unaffected -- this dict has only
        ever been added to."""
        return {
            "head_roll_rad": self._sent[CH_HEAD_ROLL],
            "head_yaw_rad": self._sent[CH_HEAD_YAW],
            "head_pitch_rad": self._sent[CH_HEAD_PITCH],
            "body_yaw_rad": self._sent[CH_BODY_YAW],
        }

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        """Start the tick thread."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("MovementManager already running")
            return
        self._stop_event.clear()
        self.health.note_start(self.health.clock.mono())
        # The watchdog goes up BEFORE the threads it watches, so a tick
        # thread that never reaches its first tick is a reported stall
        # rather than silence. (The sidecar's parent watchdog is started
        # before the model opens for the same reason, rules 19.5.)
        self._stall_watch = StallWatch(self.health, self.health.clock)
        self._stall_watch.start()
        self._thread = threading.Thread(
            target=self._run_loop, daemon=True, name="movement-loop",
        )
        self._thread.start()
        # R2: ask the OS to schedule the tick thread as soft real-time.
        # On a busy pi CM4 (audio subprocess + vision subprocess + asyncio
        # + MediaPipe), default scheduling lets any other thread preempt
        # the integrator, producing visible jitter. SCHED_RR at priority
        # 40 keeps the tick on-time without starving other work.
        # Silently no-ops on platforms that don't support it (Windows /
        # macOS dev) and when the process lacks CAP_SYS_NICE.
        self._try_set_realtime_priority()
        # Caveat 1: the blocking set_target WebSocket send runs on its
        # own thread so a slow robot daemon can't drag the tick.
        # Deliberately NOT real-time — it may wait on the daemon
        # without competing with the integrator for a core.
        self._sender_thread = threading.Thread(
            target=self._sender_loop, daemon=True, name="movement-sender",
        )
        self._sender_thread.start()
        logger.info(
            "MovementManager started (vector motion @ %.1f Hz)",
            self.target_frequency,
        )

    def _try_set_realtime_priority(self) -> None:
        """Best-effort: bump the tick thread to soft real-time on Linux.

        Requires `os.sched_setscheduler` (Linux only) and either root
        or `CAP_SYS_NICE` on the process. Failure modes (wrong OS,
        wrong perms, thread not yet started) are all logged at debug
        level and the manager runs normally.
        """
        sched_setscheduler = getattr(os, "sched_setscheduler", None)
        sched_param = getattr(os, "sched_param", None)
        sched_rr = getattr(os, "SCHED_RR", None)
        if sched_setscheduler is None or sched_param is None or sched_rr is None:
            self._note_rt("unavailable: no SCHED_RR on this platform")
            return
        # `native_id`, NOT 0. On Linux `sched_setscheduler(0, ...)` means the
        # CALLING thread -- which here is whoever called `start()`, not the
        # tick thread -- so the obvious form silently promotes the wrong
        # thread and leaves the integrator at default priority
        # (`docs/rules/body-motion.md` 19.4). The `None` guard below is a
        # SECOND silent skip and it is not a permissions problem at all: it
        # is a startup race where `native_id` is not yet populated.
        tid = getattr(self._thread, "native_id", None)
        if tid is None:
            self._note_rt("skipped: the tick thread has no native_id yet")
            return
        try:
            sched_setscheduler(tid, sched_rr, sched_param(_TICK_THREAD_RT_PRIORITY))
            self._note_rt(f"SCHED_RR {_TICK_THREAD_RT_PRIORITY}")
        except (OSError, PermissionError) as e:
            self._note_rt(
                f"unavailable: {type(e).__name__}: {e} "
                "(run as root or grant CAP_SYS_NICE)"
            )

    def _note_rt(self, words: str) -> None:
        """Record what the RT request did, on the status surface.

        Section 14's port note, quoted: "carry the fallback, change the log
        level. Debug-level means a body running without RT scheduling looks
        identical to one that got it. On the hexapod this belongs in the
        status frame, not in a debug log." The fallback itself is carried
        exactly -- a body with no CAP_SYS_NICE still runs, because a robot
        that refused to move without real-time scheduling would be a worse
        failure than jitter. It just no longer runs silently.
        """
        self.health.note_rt(words)
        if words.startswith("SCHED_RR"):
            logger.info("movement-loop scheduling: %s", words)
        else:
            logger.warning("movement-loop scheduling: %s", words)

    def stop(self) -> None:
        """Park to neutral and tear down the tick thread.

        Polls for ParkVoice completion rather than waiting a fixed time
        — typically completes within 1–2 s (settling time at park's
        weight=2.0). Hard cap at MAX_DURATION_S + margin so a stuck
        voice can't pin shutdown forever.
        """
        if self._thread is None or not self._thread.is_alive():
            return
        logger.info("Stopping MovementManager...")
        self.queue_park()
        deadline = time.monotonic() + ParkVoice.MAX_DURATION_S + 0.5
        while time.monotonic() < deadline:
            time.sleep(0.05)
            # Tick thread mutates `self.voices`, but `any` reads each
            # element atomically under Python's GIL — at worst we
            # observe the list mid-mutation and wait one more poll.
            if not any(isinstance(v, ParkVoice) for v in self.voices):
                break
        self._stop_event.set()
        # Wake the sender thread so it observes the stop promptly.
        with self._sender_cv:
            self._sender_cv.notify_all()
        self._thread.join(timeout=2.0)
        self._thread = None
        if self._sender_thread is not None:
            self._sender_thread.join(timeout=2.0)
            self._sender_thread = None
        if self._stall_watch is not None:
            self._stall_watch.stop()
            self._stall_watch = None
        logger.info("Movement loop stopped")

    # ------------------------------------------------------------------
    # Command queue + tick loop
    # ------------------------------------------------------------------

    def _poll_commands(self, current_time: float) -> None:
        """Drain the command queue. Called at the top of each tick.

        Commands here can register new voices, bump emotion state,
        toggle listening/processing flags, etc. They must NOT touch the
        bus or channels — that's the integrator's job."""
        while True:
            try:
                cmd, payload = self._command_queue.get_nowait()
            except Empty:
                return
            self._handle_command(cmd, payload, current_time)

    def _handle_command(self, cmd: str, payload: Any, t: float) -> None:
        if cmd == "emotion_bump":
            name, delta, facing = payload
            # Exclusive policy: bumping a NEW emotion clears every other
            # active emotion so only `name` contributes. Repeated bumps
            # to the SAME emotion still stack via EmotionState.bump (so
            # [EMOTION:sad][EMOTION:sad] from the LLM compounds to MAX).
            # Without this, multiple [EMOTION:X] tags in a conversation
            # accumulate and the head pose becomes a muddy weighted
            # average — the live behaviour drifted away from the clean
            # /emotion/X?hold API path that always clears first.
            for other in list(self.emotion_state.intensities.keys()):
                if other != name:
                    # `forget` drops the facing flag (body 0.8.10) and the
                    # activation's end (0.8.19) with the emotion, or a
                    # cleared name's would apply to its next activation.
                    self.emotion_state.forget(other)
            self.emotion_state.bump(name, delta, t=t, facing=facing)
            # Some emotions drive a one-shot transient voice alongside
            # the persistent state bump:
            #   surprised → SurprisedImpulseVoice (jolt; see §5.3)
            #   confused  → ConfusedShakeVoice (finite "no" head-shake)
            # Their specs carry no/empty rules — the motion lives in the
            # voice so it can be a finite burst rather than a half-life
            # decay.
            if name == "surprised":
                self.voices.append(SurprisedImpulseVoice(intensity=delta, t_start=t))
            elif name == "confused":
                # Drop any shake still in flight so a re-bump restarts
                # the gesture cleanly instead of stacking two shakes.
                self.voices = [
                    v for v in self.voices
                    if not isinstance(v, ConfusedShakeVoice)
                ]
                # Centred on the gaze target, and on the head's own yaw
                # when there is none (brief 377).
                self.voices.append(ConfusedShakeVoice(
                    intensity=delta, t_start=t,
                    gaze=self.camera_worker,
                    start_yaw=self.channels[CH_HEAD_YAW].p,
                ))
            self._mark_activity(t)
        elif cmd == "emotion_set":
            # Direct intensity write — bypasses bump's accumulate-with-
            # decay and does NOT fire the one-shot voices
            # (SurprisedImpulseVoice / ConfusedShakeVoice). Used by the
            # debug API's hold worker to refresh α=1.0 every 0.5s.
            name, intensity = payload
            clamped = max(0.0, min(MAX_INTENSITY, float(intensity)))
            if clamped < PRUNE_THRESHOLD:
                self.emotion_state.forget(name)
            else:
                self.emotion_state.intensities[name] = clamped
                # A hold is not an activation's decay: it decays at its
                # half-life once the hold worker stops (body 0.8.19).
                self.emotion_state.ends.pop(name, None)
                self.emotion_state.rebumped.discard(name)
                # Refresh bump_times so the per-rule lifetime_s
                # envelopes (e.g. sad's head-pitch 3 s fade) stay reset
                # for the duration of the hold — the API test sees the
                # full pose, not a fade after 3 s.
                self.emotion_state.bump_times[name] = t
            # Keep last_update fresh so the natural decay starts from
            # `now` once the hold worker stops refreshing.
            self.emotion_state.last_update = t
            self._mark_activity(t)
        elif cmd == "emotion_clear":
            self.emotion_state.intensities.clear()
            self.emotion_state.bump_times.clear()
            self.emotion_state.no_facing.clear()
            self.emotion_state.ends.clear()
            self.emotion_state.rebumped.clear()
            self.emotion_state.last_update = t
        elif cmd == "look":
            direction = payload
            self.voices.append(LookVoice(direction=direction, t_start=t))
            self._mark_activity(t)
        elif cmd == "nod":
            self.voices.append(NodVoice(t_start=t))
            self._mark_activity(t)
        elif cmd == "set_mood":
            tag, intensity, valence, arousal = payload
            self._mood_voice.set_mood(tag, intensity, t, valence=valence, arousal=arousal)
            # No _mark_activity: ambient mood must not hold is_idle false.
        elif cmd == "set_resting":
            depth, resting, event, reason, sleep = payload
            self._resting_voice.set_resting(depth, resting, event, reason, t, sleep=sleep)
            self._breathing.set_rest_depth(depth)
            self._mood_voice.set_rest_depth(depth)
            # No _mark_activity: the doze is idle by definition (same as mood).
        elif cmd == "set_listening":
            self._is_listening = bool(payload)
            self._listening_voice.set_active(self._is_listening, t)
            self._mark_activity(t)
        elif cmd == "set_processing":
            self._processing = bool(payload)
            self._processing_voice.set_active(self._processing, t)
            self._mark_activity(t)
        elif cmd == "park":
            # Drop any existing transient voices, then add ParkVoice.
            self._prune_transients()
            self.voices.append(ParkVoice(channels=self.channels, t_start=t))
            self._mark_activity(t)
        elif cmd == "clear_transients":
            self._prune_transients()
        elif cmd == "directed_turn":
            # Phase G: register a DirectedTurnVoice. yaw is the
            # incoming angle in degrees; convert to radians for the
            # head.yaw channel (which speaks radians).
            yaw_deg, turn_duration, hold_duration, pitch_deg = payload
            yaw_rad = math.radians(float(yaw_deg))
            pitch_rad = math.radians(float(pitch_deg))
            # Replace any prior turn voice in flight to avoid stacking
            # multiple DoA targets.
            self.voices = [v for v in self.voices if not isinstance(v, DirectedTurnVoice)]
            self.voices.append(DirectedTurnVoice(
                yaw=yaw_rad,
                turn_duration=turn_duration,
                hold_duration=hold_duration,
                t_start=t,
                pitch=pitch_rad,
            ))
            self._mark_activity(t)
            logger.info(
                "directed turn: yaw=%.1f° turn=%.2fs hold=%.2fs",
                yaw_deg, turn_duration, hold_duration,
            )
        else:
            logger.warning("Unknown command: %s", cmd)

    def _prune_transients(self) -> None:
        """Remove all transient voices (Look / Nod / Park / Surprised
        impulse). Keeps the always-on voices untouched."""
        self.voices = [v for v in self.voices if v in self._always_on]

    def _mark_activity(self, t: float) -> None:
        """Update `last_activity_time` — used by `is_idle()`.

        `t` is the tick's monotonic timestamp; the manager passes
        `current_time = time.monotonic()` from `_run_loop`, so the
        value is interchangeable with reading the clock again. Using
        `t` keeps the per-tick clock reads consistent (one
        `time.monotonic()` per tick, not several).
        """
        self._last_activity_time = t

    def _prune_dead_voices(self, t: float) -> None:
        """Remove voices whose `is_alive(t)` returned False. Called once
        per tick after `step()`. Always-on voices are kept regardless;
        transients filter by their own `is_alive`."""
        self.voices = [
            v for v in self.voices
            if v in self._always_on or v.is_alive(t)
        ]

    def _channels_quiet_since_last_send(self) -> bool:
        """Cheap pre-matrix check: did any channel position move
        more than its per-channel atol from the last commanded value?

        Per-channel atols mirror the matrix-level dedup tolerances in
        `_issue_command` (see `_CHANNEL_QUIET_ATOLS`) — body_yaw is
        tighter than the rest because body rotation lag is visible at
        sub-degree resolution. A loose body atol leaves the body 1–2°
        behind the integrator's steady state.

        Returning True lets `_tick` skip the `create_head_pose` matrix
        build entirely. Returning False on the very first call (when
        `_last_commanded_p` is None) ensures tick 1 always issues a
        command, putting the robot in a known state regardless of any
        pre-start drift.
        """
        last = self._last_commanded_p
        if last is None:
            return False
        for i, p in enumerate(self._sent):
            if abs(p - last[i]) >= _CHANNEL_QUIET_ATOLS[i]:
                return False
        return True

    def set_antennas_present(self, present: bool) -> bool:
        """BRIEF 894: the console's word on whether the antennas are fitted.

        Any thread; never raises. Coming back with the right antenna offline
        arms decision 236's release for after the next acknowledged send
        (the start release was skipped while they were absent). Returns the
        value now held.
        """
        present = bool(present)
        if present and not self.antennas_present and not self.right_antenna_online:
            self._release_on_next_send = True
        if not present:
            self._release_on_next_send = False
        if present != self.antennas_present:
            logger.info("antennas %s (body.antennas_present=%s)",
                     "present: antenna targets are sent" if present
                     else "absent: no antenna target or release is sent",
                     str(present).lower())
        self.antennas_present = present
        return present

    def _assemble_pose(
        self,
    ) -> tuple[Any, tuple[float, float] | None, float]:
        """Build the 4×4 head pose + antenna tuple + body yaw from the
        channel state. Single call to the pose factory per tick.

        ALL SIX KEYWORDS AND BOTH UNIT FLAGS, EVERY TICK. This is trap 2's
        call site (`docs/rules/body-motion.md` 19.4 and 19.6 item 3). The
        flags are passed explicitly even though this package's own factory
        has no defaults for them, because on the robot the factory is the
        SDK's, whose defaults are not visible from gx10-1 and must never be
        inferred from the neutral-pose call. `test_the_pose_factory_is_
        called_with_both_unit_flags_every_tick` reads the recorded call.
        """
        sent = self._sent
        head_4x4 = self.head_pose_factory(
            x=sent[CH_HEAD_TX],
            y=sent[CH_HEAD_TY],
            z=sent[CH_HEAD_TZ],
            roll=sent[CH_HEAD_ROLL],
            pitch=sent[CH_HEAD_PITCH] + HEAD_PITCH_OFFSET_RAD,
            yaw=sent[CH_HEAD_YAW],
            degrees=False,
            mm=False,
        )
        # Antenna ordering verified on hardware: the SDK's
        # `set_target(antennas=(a, b))` accepts (left, right) for the
        # physical antennas, matching the integrator's CH_ANT_LEFT /
        # CH_ANT_RIGHT naming.
        # BRIEF 894: absent antennas are left out of the target altogether.
        antennas = (
            float(sent[CH_ANT_LEFT]),
            float(sent[CH_ANT_RIGHT])
            if self.right_antenna_online else RIGHT_ANTENNA_HOLD_RAD,
        ) if self.antennas_present else None
        body_yaw = float(sent[CH_BODY_YAW])
        return head_4x4, antennas, body_yaw

    def _issue_command(
        self,
        head: Any,
        antennas: tuple[float, float] | None,
        body_yaw: float,
    ) -> None:
        """Commit the pose to the sender thread, deduped against the
        last committed pose.

        Skipping the send when the pose hasn't meaningfully changed
        saves ~30% of motor cycles during idle / breathing windows.
        The blocking WebSocket send itself runs on `_sender_loop`
        (caveat 1), so a slow robot daemon can't stall the 47 Hz tick.
        """
        if self._last_sent_head is not None:
            # Was `float(np.max(np.abs(head - self._last_sent_head)))`. The
            # quantity is the same; the numpy is gone. See `head.max_abs_diff`.
            head_diff_max = max_abs_diff(head, self._last_sent_head)
            if (
                head_diff_max < _HEAD_ATOL
                and _antennas_quiet(antennas, self._last_sent_antennas)
                and self._last_sent_yaw is not None
                and abs(body_yaw - self._last_sent_yaw) < _YAW_ATOL
            ):
                return
        # Hand the pose to the sender thread (caveat 1) — latest-wins,
        # so a slow send coalesces intermediate poses instead of
        # back-pressuring the tick. The blocking WebSocket send and its
        # slow-send timing now live in `_send_pose` / `_sender_loop`.
        with self._sender_cv:
            self._pending_pose = (head, antennas, body_yaw)
            self._sender_cv.notify()
        # Bookkeeping — the pose is committed; treat it as sent for
        # dedup and the quiet-check snapshot. A send that later fails
        # in `_sender_loop` isn't retried, but the integrator's next
        # tick produces a fresh pose anyway (and during a quiet window
        # the robot is already at the target).
        self._last_sent_head = snapshot_head(head)
        self._last_sent_antennas = antennas
        self._last_sent_yaw = body_yaw
        self._last_commanded_pose = (self._last_sent_head, antennas, body_yaw)
        # Snapshot the channel positions so the next tick's
        # `_channels_quiet_since_last_send` has a reference for the
        # pre-matrix-build short-circuit. First send allocates the list.
        self._last_commanded_p = list(self._sent)
        self._sends_in_window += 1
        # THE POSE IS COMMITTED, NOT SENT, and the health surface spells the
        # difference. The line above -- the old app's only counter -- is
        # incremented here, BEFORE any send, and the dedup state four lines
        # up was updated as though the pose landed. That pair is why a robot
        # whose every `set_target` raises reports a healthy send rate
        # (`docs/rules/body-motion.md` 19.6 item 2). `poses_committed` is
        # therefore a different number from `sends_attempted` and both are
        # different from `sends_acknowledged`.
        self.health.note_commit(self.health.clock.mono())

    def _send_pose(self, head, antennas, body_yaw) -> None:
        """Issue one blocking `set_target` to the robot daemon and
        record its latency. Called by `_sender_loop` (caveat 1) — and,
        inline, by the test harness, which doesn't run that thread.

        THE ONE PLACE THE LIFT CHANGED BEHAVIOUR RATHER THAN AN EDGE.

        The source is::

            except Exception as e:  # noqa: BLE001
                logger.debug("set_target failed: %s", e)

        and that is all: swallowed at DEBUG, never retried, nothing counted.
        `docs/rules/body-motion.md` 19.4 on those two lines: "The no-retry
        reasoning is sound and should be carried. The debug level should
        not be. A robot whose every `set_target` is failing looks, from
        every surface the app exposes, exactly like a robot that is
        working."

        So the no-retry is carried verbatim, with its reason -- the
        integrator's next tick produces a fresh pose anyway, and during a
        quiet window the robot is already at the target
        (`manager.py:863-867`). What is not carried is the silence: the
        attempt is counted before the call, the acknowledgement after it,
        and the exception becomes a counted fault at WARNING with its words
        kept for the `status` frame. `attempted` climbing while
        `acknowledged` does not is the signature of window 1 on the motion
        side, and it is readable from gx10-1 without ssh.
        """
        now = self.health.clock.mono()
        self.health.note_send_attempt(now)
        try:
            send_t0 = time.monotonic()
            self.current_robot.set_target(
                head=head, antennas=antennas, body_yaw=body_yaw,
            )
            send_ms = (time.monotonic() - send_t0) * 1000.0
            if send_ms > _SLOW_SEND_MS:
                self._slow_sends_in_window += 1
                if send_ms > self._max_send_ms_in_window:
                    self._max_send_ms_in_window = send_ms
            self.health.note_send_ack(
                self.health.clock.mono(), send_ms, slow_ms=_SLOW_SEND_MS,
            )
        except Exception as e:  # noqa: BLE001 — never break the sender thread
            # Not retried (carried). Counted, named and surfaced (new).
            self._sends_failing = True
            self.health.note_fault("set_target", f"{type(e).__name__}: {e}")
            return
        if self._sends_failing:
            self._sends_failing = False
            self._on_daemon_back()
        if self._release_on_next_send and self.antennas_present:
            # BRIEF 894: the antennas came back (decision 236's release).
            # Not a reissue: it stands in for the start release they skipped.
            self._release_on_next_send = False
            self.right_antenna_on_return = release_right_antenna(self.current_robot)

    def _on_daemon_back(self) -> None:
        """BRIEF 629b: the sends came back after failing -- a daemon that
        restarted its backend re-enables every motor (`daemon.py:527`,
        `set_motor_control_mode(Enabled)` then `wake_up()`), so the right
        antenna's release is issued again. Sender thread; never raises."""
        if self.right_antenna_online or not self.antennas_present:
            # BRIEF 894: an absent antenna is never addressed, release included.
            return
        self._release_on_next_send = False
        self.right_antenna_reissues += 1
        self.right_antenna_last_reissue = release_right_antenna(self.current_robot)

    def _sender_loop(self) -> None:
        """Blocking `set_target` sends, off the tick thread (caveat 1).

        Takes the latest pose `_issue_command` committed — latest-wins,
        so when the robot daemon is slow the sender coalesces
        intermediate poses and sends the freshest, while the tick keeps
        running at a clean 47 Hz."""
        while not self._stop_event.is_set():
            with self._sender_cv:
                while (
                    self._pending_pose is None
                    and not self._stop_event.is_set()
                ):
                    self._sender_cv.wait(timeout=0.5)
                pose = self._pending_pose
                self._pending_pose = None
            if pose is not None:
                self._send_pose(*pose)

    def _publish_shared(self) -> None:
        """Update shared state for external readers under the tiny lock."""
        with self._shared_lock:
            self._shared_commanded_head_yaw = self._sent[CH_HEAD_YAW]
            self._shared_commanded_body_yaw = self._sent[CH_BODY_YAW]
            self._shared_last_activity = self._last_activity_time
            self._shared_is_listening = self._is_listening
            self._shared_commanded_head = self._last_sent_head
            self._shared_max_speed = max(abs(ch.v) for ch in self.channels)

    def get_touch_snapshot(self) -> tuple[Any, float]:
        """Touch-sensor reference: (last sent head 4×4 or None pre-first-send,
        max |channel velocity| rad/s). Thread-safe; the matrix must not be
        mutated by the caller."""
        with self._shared_lock:
            return self._shared_commanded_head, self._shared_max_speed

    def _tick(self, current_time: float, dt: float) -> None:
        """One tick of the integrator + send. Public-ish for tests so
        we can drive the manager without spinning the thread up.

        Sequence:
          1. Drain commands (may register voices / mutate state).
          2. Decay emotion intensities so EmotionVoice reads a fresh
             state — decay BEFORE step so voices see the post-decay
             snapshot.
          3. Re-bind camera_worker pointer onto the gaze voice (main
             sets `self.camera_worker` after manager construction).
          4. Sample the latest TTS amplitude (audio subprocess
             shared-memory slot) into the wobble voice.
          5. Step the integrator (reuses self._bus via reset()).
          6. Prune dead voices.
          7. Skip matrix build + send when no channel moved measurably
             (saves ~10–20 µs on idle / dedup-equivalent ticks).
          8. Publish shared state for cross-thread readers.
        """
        self._poll_commands(current_time)
        self.emotion_state.decay(current_time)
        self._gaze_voice.camera_worker = self.camera_worker
        self._motion_voice.camera_worker = self.camera_worker
        # Sample the latest speech amplitude from the audio
        # subprocess's shared-memory slot (T1.2). Staleness is handled
        # at the source: the bridge zeroes the slot on subprocess
        # stop / crash, so a dead subprocess reads as 0.0 here.
        amp = self._sample_amplitude()
        self._wobble_voice.update_amplitude(amp, current_time)
        probe = None
        self._probe_countdown -= 1
        if self._probe_countdown <= 0:
            self._probe_countdown = HEAD_PULLS_EVERY_TICKS
            probe = {}
        step(self.channels, self.voices, current_time, dt, bus=self._bus,
             budget=self._head_budget, probe=probe,
             probe_channels=(CH_HEAD_ROLL, CH_HEAD_PITCH))
        if probe is not None:
            self._head_pulls = _head_pulls_view(probe)
        self._prune_dead_voices(current_time)
        # BRIEF 629c: the last bound before the SDK, on every tick (it is
        # stateful), over the positions every voice just produced. A channel
        # is leased this tick when the budget counted a lease on it.
        budget_rows = {} if self._head_budget is None else self._head_budget.per_channel
        leased = frozenset(i for i, row in budget_rows.items()
                           if row.leased_ticks > self._lease_seen.get(i, 0))
        self._lease_seen = {i: row.leased_ticks for i, row in budget_rows.items()}
        # BRIEF 840: the speech motion rides ON the integrator's output. The
        # wobble voice put nothing on the bus; its offsets are added here, so
        # every voice's equilibrium (the mood, an emotion, the look) is the
        # base it moves about, and the limiter below bounds the sum.
        positions = [ch.p for ch in self.channels]
        roll_off, z_off = self._wobble_voice.last_offsets
        positions[CH_HEAD_ROLL] += roll_off
        positions[CH_HEAD_TZ] += z_off
        self._sent = self._limiter.apply(positions, dt, current_time, leased)
        self._speech_motion.note(amp, self._wobble_voice.last_offsets,
                                 self._sent[CH_HEAD_ROLL], self._sent[CH_HEAD_TZ],
                                 current_time)
        self._follow_countdown -= 1
        if self._follow_countdown <= 0:
            self._follow_countdown = FOLLOW_EVERY_TICKS
            self._follow.check(self.current_robot, self._last_sent_head, current_time)
        # Motion self-noise report (commit gate): while the body is moving
        # fast enough to be audible — a recent commanded gesture, or any
        # channel above breathing's effective velocity — stamp the shared
        # wall-clock slot so the audio subprocess treats concurrent mic
        # energy as the robot's own motor whirr. The 0.8 rad/s floor sits
        # well above BreathingVoice's realized sway (weight 0.08) so calm
        # idle never reports.
        cb = self._motion_report
        if cb is not None:
            # Velocity-only on purpose (shadow data 2026-06-10): a recent-command
            # term latched self-noise on EVERY conversational utterance — the
            # robot REACTS to speech (listening splay, gaze) and that reaction
            # was counted against the speaker. 0.8 rad/s captures the actually
            # audible moves (dances, emotion bursts, fast gestures) and ignores
            # tracking micro-motion and held poses.
            if any(abs(ch.v) > 0.8 for ch in self.channels):
                try:
                    cb(time.time())
                except Exception:                  # noqa: BLE001 — never break the tick
                    pass
        # O2: skip the create_head_pose matrix build entirely on quiet
        # ticks. The matrix-level dedup inside _issue_command would
        # have rejected the send anyway, but we save the matrix build
        # cost up front.
        #
        # TRAP 3, AND IT IS THREE LINES ABOVE THIS ONE. `step` runs on
        # EVERY tick; only the pose build and the send are gated. Hoisting
        # this check above `step` is the obvious optimisation -- it saves
        # more, and the name `_channels_quiet_since_last_send` invites it --
        # and it LATCHES: with `step` skipped no phase advances, so no
        # channel moves, so the check stays true for ever. The result is a
        # 47 Hz tick loop, a diagnostic line still printing, and a robot
        # that never moves again. `docs/rules/body-motion.md` 19.6 item 1
        # names it as one of the three failures in this system with window
        # 1's exact signature, and unlike window 1 there is no fault counter
        # that would find it -- the loop is genuinely healthy.
        #
        # `test_the_integrator_steps_on_every_tick_even_when_nothing_sends`
        # and `test_a_quiet_window_does_not_latch` pin it, and the second is
        # run against a deliberately hoisted subclass, which must fail.
        if not self._channels_quiet_since_last_send():
            head, antennas, body_yaw = self._assemble_pose()
            self._issue_command(head, antennas, body_yaw)
        self._publish_shared()
        # Last, so a tick that raised anywhere above is NOT counted as a
        # tick: the stall watch's whole job is to notice that, and a
        # counter bumped at the top of the method would hide a tick that
        # died half way through behind a healthy-looking rate.
        #
        # THE CLOCK HERE IS THE HEALTH SURFACE'S, NOT THE TICK'S `t`, and
        # that is not a tidy-up. `t` is the VOICES' timebase: it is injected,
        # and every one of the 163 lifted tests drives it directly, starting
        # from 0.0. A watchdog that compared `time.monotonic()` against a `t`
        # a test chose would report a fifty-year stall on the first pass.
        # One clock domain per instrument; rules 19.3 is the same rule read
        # from the other side ("there is exactly one clock-domain crossing in
        # the motion system", and this is not it).
        self.health.note_tick(self.health.clock.mono())

    def _run_loop(self) -> None:
        """Main control loop. Runs on the dedicated tick thread.

        R3: deadline-based pacing. Maintains `next_tick` as the
        absolute monotonic time we'd like the next tick to start;
        sleeps until that deadline, then schedules the one after by
        adding `target_period` to it. Recovery from a slow tick is
        "catch up by one period" — we don't accumulate drift, but we
        also don't run back-to-back ticks to catch up multiple missed
        ones. If we ever fall further behind than one period, the next
        tick just runs immediately and the deadline resyncs.
        """
        logger.debug("Vector motion loop starting at %.1f Hz", self.target_frequency)
        diag_window_start = time.monotonic()
        prev_tick = time.monotonic()
        next_tick = prev_tick + self.target_period

        while not self._stop_event.is_set():
            loop_start = time.monotonic()
            dt = loop_start - prev_tick
            prev_tick = loop_start

            self._tick(loop_start, dt)

            # Periodic diagnostic log every 5 s.
            if loop_start - diag_window_start >= 5.0:
                # Sample amplitude (audio subprocess shared-memory slot).
                amp_now = self._sample_amplitude()
                # Channel commanded positions.
                head_roll = self.channels[CH_HEAD_ROLL].p
                head_pitch = self.channels[CH_HEAD_PITCH].p
                head_yaw = self.channels[CH_HEAD_YAW].p
                # Gaze target (what AttentionVoice is currently asking
                # for) — useful when the head appears off-target to
                # tell whether it's gaze giving a weird target or the
                # integrator failing to reach a sensible one.
                gaze_roll = gaze_pitch = gaze_yaw = 0.0
                gaze_confidence = 0.0
                if self.camera_worker is not None:
                    try:
                        tgt = self.camera_worker.get_attention_target()
                        gaze_confidence = float(getattr(tgt, "weight", 0.0))
                        if gaze_confidence > 0 and tgt.head_xyzrpy is not None:
                            # head_xyzrpy = (tx, ty, tz, roll, pitch, yaw).
                            gaze_roll = float(tgt.head_xyzrpy[3])
                            gaze_pitch = float(tgt.head_xyzrpy[4])
                            gaze_yaw = float(tgt.head_xyzrpy[5])
                    except Exception:
                        pass
                # THE LABEL WAS WRONG AND THE LABEL WAS THE BUG. This line
                # said "%d sends in last 5s" and printed `_sends_in_window`,
                # which is incremented in `_issue_command` BEFORE any send
                # happens -- so it is a count of poses COMMITTED, and it reads
                # exactly the same whether every one of them reached the robot
                # or none did (`docs/rules/body-motion.md` 19.6 item 2). The
                # count is unchanged; it is now called what it is, and the two
                # numbers that answer the question it looked like it was
                # answering are printed beside it.
                logger.info(
                    "vector-motion: %d poses committed in last 5s "
                    "(sends %d attempted / %d acknowledged, %d faults); voices=%s; "
                    "emotion=%s; wobble_amp=%.3f; "
                    "head[roll=%.1f° pitch=%.1f° yaw=%.1f°]; "
                    "gaze[roll=%.1f° pitch=%.1f° yaw=%.1f° conf=%.2f]; "
                    "set_target[slow=%d max=%.0fms]",
                    self._sends_in_window,
                    self.health.sends_attempted,
                    self.health.sends_acknowledged,
                    self.health.fault_count,
                    [v.name for v in self.voices],
                    self.emotion_state.snapshot(),
                    amp_now,
                    head_roll * 57.2958, head_pitch * 57.2958, head_yaw * 57.2958,
                    gaze_roll * 57.2958, gaze_pitch * 57.2958, gaze_yaw * 57.2958,
                    gaze_confidence,
                    self._slow_sends_in_window, self._max_send_ms_in_window,
                )
                diag_window_start = loop_start
                self._sends_in_window = 0
                self._slow_sends_in_window = 0
                self._max_send_ms_in_window = 0.0

            # Deadline-based pacing. Advance the target by exactly one
            # period each iteration; sleep until that deadline. If we
            # fell more than one period behind, snap the deadline
            # forward so we don't try to run back-to-back ticks to
            # catch up (which only makes the spike worse).
            next_tick += self.target_period
            now = time.monotonic()
            if next_tick < now:
                # Resync if we fell behind; one missed tick was
                # absorbed by the integrator's dt clamp.
                next_tick = now + self.target_period
            else:
                sleep_time = next_tick - now
                if sleep_time > 0:
                    time.sleep(sleep_time)

        logger.debug("Vector motion loop exited")

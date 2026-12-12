"""Where `reachy_mini` reaches this package: the seam's robot half, loaded.

WHY THIS MODULE EXISTS, AND WHY IT IS NOT `head.py`

  `head.py` DEFINES the seam -- the two Protocols (`RobotSink`,
  `HeadPoseFactory`) and a pure-stdlib stand-in factory -- and it must stay
  importable on a box with no SDK, which is every box but the robot. This
  module is the other side: the one place allowed to say the name
  `reachy_mini`, and the only one. `main()` calls it, once, and only when
  `BODY_MOTION` is on.

  The bug this module was written to close (found 2026-09-15, minutes before
  a measurement window): `main()` built `BodyShell` with no `robot_sink`, so
  `BodyShell._build_motion` logged an error and started nothing, while
  `app.py` and `head.py` both carried a docstring saying "on the robot main
  passes `reachy_mini.ReachyMini`". Nothing did. The head would not have
  moved and the window would have been spent on one ERROR line -- the same
  family CLAUDE.md names (a writer with no reader, a reader naming a key no
  writer writes), in its nastiest form: a docstring naming a caller that
  does not exist.

THE IMPORT IS LAZY AND GUARDED, FOR `gi`'s REASONS EXACTLY

  `shell/camera.py`'s `load_gst()` is the precedent and this is the same
  shape: the import is inside a function, behind `try/except ImportError`,
  and raises a package-local error instead of propagating. `reachy_mini` IS
  already in the robot's `/venvs/apps_venv` and is NEVER declared -- the
  wheel goes in with `pip install --no-deps` and `body/pyproject.toml`
  declares nothing, so a declared dependency would not be installed anyway.
  "Already present in apps_venv" is a reason the guarded import WORKS there,
  never a reason to declare it.

  `reachy_mini` is NOT installed on gx10-1, where every test in this repo
  runs. So the shell must start, serve `/status` and `/healthz` and run its
  brain link with no SDK present at all, which is what "inside a function"
  buys. `tests/body/test_shell_packaging.py` polices both halves.

WHAT IS MEASURED AND WHAT IS ASSUMED (apps_venv on the robot, 2026-09-15)

    reachy_mini.ReachyMini.set_target(self, head=None, antennas=None,
                                      body_yaw=None) -> None
    create_head_pose IS NOT on the `reachy_mini` package root
    create_head_pose IS in `reachy_mini.utils`
    numpy 2.5.2 and scipy 1.18.1 are present

  `set_target`'s signature matches `head.RobotSink` exactly. The import of
  `create_head_pose` is therefore from `reachy_mini.utils` and not from the
  package root -- getting that wrong is an ImportError at window time.

UNTESTED UNTIL THE ROBOT

  EVERY LINE BELOW THAT TOUCHES THE SDK. There is no `reachy_mini` on
  gx10-1, so `load_sdk()` has only ever raised here, `build_motion_seam()`
  has never returned, and no `ReachyMini` has ever been constructed by this
  code. What IS tested off-robot: the keyword checks (against stand-ins
  whose shapes are known), the failure paths, and `compare_pose_factories`
  driven through two factories that differ on purpose.
"""

from __future__ import annotations

import inspect
import logging
import time
from typing import Any

from .head import create_head_pose as stdlib_create_head_pose
from .head import max_abs_diff

log = logging.getLogger("body.motion.sdk")

#: The module path the SDK's forward kinematics actually lives at. Measured,
#: not guessed: it is NOT on the package root (see the module docstring).
SDK_POSE_MODULE = "reachy_mini.utils"

#: The eight keywords `MovementManager._assemble_pose` passes EVERY tick
#: (`motion/manager.py:958-967`), which is the shape `head.HeadPoseFactory`
#: states and the shape the old app's own live call uses
#: (`RRRobot robot/src/rrrobot/motion/manager.py:808-817`, spot-checked
#: 2026-09-15). A factory that does not take all eight either raises a
#: TypeError on every tick -- which kills the tick thread, because
#: `_run_loop` does not wrap `_tick` -- or silently ignores the unit flags,
#: which is trap 2 with no symptom. Checked before the factory is accepted.
POSE_KEYWORDS: tuple[str, ...] = (
    "x", "y", "z", "roll", "pitch", "yaw", "degrees", "mm",
)

#: `head.RobotSink.set_target`'s three keywords, checked for the same reason.
SINK_KEYWORDS: tuple[str, ...] = ("head", "antennas", "body_yaw")


class SdkUnavailable(RuntimeError):
    """The SDK is not importable, or does not have the shape asked of it.

    Raised by everything in this module and caught by `main()`, which logs
    it at ERROR and starts the shell with NO motion system. It is not an app
    exit: see `main()` for why an app that exits is worse than an app that
    serves `/status` and the way back with a dead neck.
    """


def load_sdk() -> tuple[Any, Any]:
    """`(ReachyMini, create_head_pose)`. THE ONLY `reachy_mini` IMPORT HERE.

    Imports only -- it constructs nothing and takes no robot connection, so
    it is safe to call on the robot while another app owns the robot lock.
    `build_motion_seam()` is the one that constructs.

    Never returns on gx10-1: there is no `reachy_mini`, so every line below
    the first `except` is untested until the robot.
    """
    try:
        from reachy_mini import ReachyMini  # noqa: PLC0415 -- deliberate
    except ImportError as exc:  # pragma: no cover -- this IS the gx10-1 path
        raise SdkUnavailable(
            f"reachy_mini is not importable: {exc}"
        ) from exc
    try:  # pragma: no cover -- never reached on a box without the SDK
        from reachy_mini.utils import create_head_pose  # noqa: PLC0415
    except ImportError as exc:
        raise SdkUnavailable(
            f"{SDK_POSE_MODULE}.create_head_pose is not importable: {exc} "
            "(it is NOT on the reachy_mini package root -- measured on the "
            "robot 2026-09-15)"
        ) from exc
    return ReachyMini, create_head_pose


def keyword_check(fn: Any, keywords: tuple[str, ...]) -> tuple[tuple[str, ...], str]:
    """`(missing keywords, why the check could not be made)`. One is empty.

    A callable that takes `**kwargs` accepts every name by construction, and
    a callable whose signature cannot be read (a C extension, a builtin) has
    not been checked. Both return no missing names AND a reason string, so
    "checked and fine" and "could not check" never collapse into each other
    -- which is the same distinction `unknown` vs `ok` makes in contract
    3.10, for the same reason.
    """
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError) as exc:
        return (), f"signature not readable ({type(exc).__name__}: {exc})"
    params = sig.parameters
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()):
        return (), "takes **kwargs, so keyword names cannot be checked"
    missing = tuple(
        name
        for name in keywords
        if name not in params
        or params[name].kind
        in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.VAR_POSITIONAL)
    )
    return missing, ""


def _require_keywords(fn: Any, keywords: tuple[str, ...], label: str) -> None:
    """Refuse a callable that cannot take the keywords every tick passes."""
    missing, unchecked = keyword_check(fn, keywords)
    if unchecked:
        log.warning(
            "%s: %s -- the keyword shape was NOT verified; if it is wrong the "
            "symptom is a tick thread that dies on its first pose build.",
            label, unchecked,
        )
        return
    if missing:
        raise SdkUnavailable(
            f"{label} does not accept {list(missing)} as keywords "
            f"(it must take all of {list(keywords)}); refusing to wire it "
            "rather than discover it on the first tick"
        )


def close_robot_sink(sink: Any) -> str:
    """Disconnect the SDK client, explicitly, before interpreter exit.

    WHY THIS EXISTS AT ALL. `ReachyMini` is constructed in `build_motion_seam`
    and, until this, was closed NOWHERE -- so its teardown happened whenever the
    garbage collector got to `__del__`, which is at interpreter exit. That is
    indistinguishable in the journal from a hang inside `stop()`: both produce
    the step lines and then silence (results 38 F.29, results 39 Part B). Giving
    it its own bounded step turns a hypothesis into a line with a duration.

    WHY `client.disconnect()` AND NOT `__exit__`. The SDK is a context manager
    and `__exit__` is the obvious call. Read on the robot, 2026-09-15:

        def __exit__(self, exc_type, exc_value, traceback) -> None:
            if self._media_released:
                self.acquire_media()          # <-- RE-ACQUIRES THE CAMERA
            self.media_manager.close()
            self.client.disconnect()

    Two of those three lines are wrong for this shell. It **re-acquires media**
    on the way out if media was released -- a camera grab during teardown, which
    is the last thing a stopping app should do -- and it closes a
    `media_manager` this shell never opened, because the shell owns its camera
    through GStreamer directly and never asks the SDK for media at all.

    `__del__` does the one line that matters, and its own docstring says why:

        "The client is disconnected explicitly to avoid a thread pending issue."

    A pending thread at garbage collection is exactly the shape being chased, so
    this calls the same thing `__del__` calls, at a moment we choose and inside a
    bound, rather than at interpreter exit and unbounded.

    UNTESTED UNTIL THE ROBOT: no `reachy_mini` on gx10-1, so neither the
    disconnect nor its cost has ever run here. What the next window reads is the
    step's own duration; if `sdk` overruns its bound, the SDK teardown is the
    hang and the camera is not.
    """
    client = getattr(sink, "client", None)
    if client is None:
        return "no client attribute; nothing to disconnect"
    disconnect = getattr(client, "disconnect", None)
    if disconnect is None:
        return "client has no disconnect(); nothing to do"
    disconnect()
    return "client disconnected"


# ==========================================================================
# The start assert: a known state on the sink, at start, never inherited
# (task 39 Part G items 1.3 and 3; task 40 Part B.2, pulled forward)
# ==========================================================================

#: What the shell ASKS the daemon's inverse kinematics for, spelled once.
#:
#: WHY `True`. `set_automatic_body_yaw` is body SPILL at the IK level, not
#: body follow: read on the robot 2026-09-15, the daemon routes it to
#: `head_kinematics.set_automatic_body_yaw`, one flag read in
#: `AnalyticalKinematics.ik` (`kinematics/analytical_kinematics.py:80-96`),
#: which with the flag on solves `inverse_kinematics_safe(..., max_relative_
#: yaw=65deg, max_body_yaw=160deg)` -- it turns the body only far enough to
#: keep the head REACHABLE. That is the rule this package's own body
#: pursuit carries ("a joint at its limit must not wait on a slow consensus
#: loop"; `bodyfollow.BodyFollow.pursue` since brief 642, which replaced
#: `gaze.body_spill_rad`) and the shell wants both: the pursuit turns the body
#: from 25 degrees of head-to-body yaw and the IK's backstop only engages past
#: 65, so the finer one acts first and the coarse one catches what it misses.
#: Turning the flag OFF would mean a body yaw request the IK must honour
#: exactly, including one the head cannot be reached from.
#:
#: WHY IT IS ASSERTED AND NOT INHERITED. The SDK constructor's default is
#: also `True`, so asserting it changes nothing on a fresh client -- and that
#: is the point. Recorded as UNREAD in results 39: whether automatic body yaw
#: is currently enabled on the RUNNING daemon was never checked, and a
#: constructor default is not evidence about a live instance. This is the
#: eyes' rule (task 38 Part C) pointed at the kinematics: a robot whose
#: behaviour depends on what ran before it is a robot whose behaviour depends
#: on history. The value the shell actually set is on `/status` under
#: `motion_seam.automatic_body_yaw`, read off the record of the call rather
#: than off this constant, so a window learns what HAPPENED and not what was
#: intended.
AUTOMATIC_BODY_YAW = True

#: The neutral pose's move time, carried from the old app:
#: `goto_target(..., duration=2.0)` (`RRRobot robot/src/rrrobot/main.py:824-829`).
#: It is the only duration that has ever moved this head from rest, and the
#: old app's `_run_inner` then sleeps 2 s "let the goto reach the neutral
#: pose" (`main.py:878`) -- so the wait is part of the assert, not decoration.
START_POSE_GOTO_S = 2.0

#: The antennas, level. A LIST and not a tuple, deliberately: rules 19.4
#: records that the old app's init path passes `antennas=[0.0, 0.0]` while
#: its tick passes a 2-tuple, that BOTH reach the SDK in the same process,
#: and that "a port that standardises on one and finds it works has tested
#: one of the two paths". This is the init path, so it uses the init path's
#: form.
START_POSE_ANTENNAS: list[float] = [0.0, 0.0]


#: BRIEF 629b, decision 236 (Ryan: "the right antenna is not moving at all.
#: Let's take it offline for now"; the daemon logs `Motor 'right_antenna'
#: hardware errors: ['Overheating Error']` once a second). BRIEF 966,
#: decision 413 ended that ("both antennas should run"): the setting, read by
#: `shell/config.py` as `right_antenna_enabled`, is now an OFF switch --
#: unset, the antenna is ONLINE; `BODY_RIGHT_ANTENNA=0` takes it offline.
RIGHT_ANTENNA_SETTING = "BODY_RIGHT_ANTENNA"
#: The motor's name as the SDK spells it (`ReachyMini.disable_motors` takes
#: names from `assets/config/hardware_config.yaml`: id 17 on this robot).
RIGHT_ANTENNA_MOTOR = "right_antenna"
#: The right slot of every antenna target while the antenna is offline.
#:
#: WHY A VALUE AND NOT AN ABSENCE. The SDK has no one-antenna target:
#: `ReachyMini.set_target` and `goto_target` take `antennas` as both or
#: neither (`reachy_mini.py:645` refuses any length but 2, reachy_mini 1.14.0
#: on the Pi), and the daemon's control loop writes BOTH goal positions from
#: its stored target on every tick whatever an app sends
#: (`daemon/backend/robot/backend.py:225-227`). So "the body never addresses
#: it" is "the body never gives it a new value": one constant, the level
#: value the start pose has always sent, for the life of the process. With
#: its torque released (`release_right_antenna`) a goal moves nothing.
RIGHT_ANTENNA_HOLD_RAD = 0.0


def release_right_antenna(sink: Any) -> dict:
    """Release the right antenna's torque, that motor alone. Never raises.

    `ReachyMini.disable_motors(ids=["right_antenna"])` sends `SetTorqueCmd(
    on=False, ids=[...])`, which the daemon routes to
    `set_motor_torque_ids` -> `disable_torque_on_ids([17])` for that one id
    (`daemon/backend/abstract.py:1885-1887`, `robot/backend.py:649-667`).
    A global `enable_motors()` (no ids) re-enables every motor, this one
    included, so the start assert calls this AFTER its enable, and the
    manager re-issues it whenever its sends come back after failing.

    Returns the record. A refusal is a field, logged at WARNING, never an
    ERROR and never a raise: the antenna is offline either way, because the
    body gives it no new target.

    UNTESTED UNTIL THE ROBOT: the call itself (read in the Pi's installed
    SDK, never made from gx10-1). What IS tested is the record's shapes, the
    order after the enable and the re-issue, against stand-ins.
    """
    record: dict[str, Any] = {
        "motor": RIGHT_ANTENNA_MOTOR,
        "released": False,
        "error": None,
    }
    disable = getattr(sink, "disable_motors", None)
    if disable is None:
        record["error"] = (
            "the sink has no disable_motors(); the torque is whatever the "
            "daemon left it"
        )
        log.info("right antenna offline: %s", record["error"])
        return record
    try:
        disable(ids=[RIGHT_ANTENNA_MOTOR])
    except Exception as exc:  # noqa: BLE001 -- recorded, never raised
        record["error"] = f"{type(exc).__name__}: {exc}"
        log.warning(
            "right antenna offline: the torque release was refused (%s); it "
            "is still given no new target", record["error"],
        )
        return record
    record["released"] = True
    log.info("right antenna offline: torque released (%s=0)", RIGHT_ANTENNA_SETTING)
    return record


def start_pose_antennas(right_antenna_online: bool) -> list[float]:
    """The start pose's antennas: level, the right one held when offline."""
    antennas = list(START_POSE_ANTENNAS)
    if not right_antenna_online:
        antennas[1] = RIGHT_ANTENNA_HOLD_RAD
    return antennas


def assert_automatic_body_yaw(sink: Any, enabled: bool = AUTOMATIC_BODY_YAW) -> dict:
    """Set the IK's automatic-body-yaw flag explicitly. Never raises.

    Returns the RECORD of what happened -- `requested`, `asserted`, `error` --
    because "the shell asked for True" and "the daemon took True" are
    different facts and `/status` has to be able to show the second.

    A sink with no such method is `asserted: False` with a reason, not an
    exception: the injected seam is a Protocol with one method
    (`head.RobotSink.set_target`) and everything else on the real
    `reachy_mini.ReachyMini` is reached the way `close_robot_sink` reaches
    `client.disconnect` -- by `getattr`, so a stand-in stays a stand-in.

    UNTESTED UNTIL THE ROBOT: the call itself. What IS tested here is the
    record's three shapes, driven by stand-ins.
    """
    record: dict[str, Any] = {
        "requested": bool(enabled),
        "asserted": False,
        "error": None,
    }
    setter = getattr(sink, "set_automatic_body_yaw", None)
    if setter is None:
        record["error"] = (
            "the sink has no set_automatic_body_yaw(); the IK flag is "
            "whatever the daemon was left holding"
        )
        return record
    try:
        setter(bool(enabled))
    except Exception as exc:  # noqa: BLE001 -- recorded, never raised
        record["error"] = f"{type(exc).__name__}: {exc}"
        return record
    record["asserted"] = True
    return record


def assert_start_pose(
    sink: Any,
    *,
    pose_factory: Any = None,
    goto_s: float | None = None,
    sleep: Any = None,
    monotonic: Any = None,
    right_antenna_online: bool = True,
    antennas_present: bool = True,
) -> dict:
    """Enable the motors and command the neutral pose, once, fail-soft.

    BRIEF 894: with `antennas_present` False (the antennas are out) no torque
    release is sent and the neutral `goto_target` carries no `antennas` at
    all -- the SDK's own default, "leave them" -- so nothing addresses a motor
    that is not there. True is today's behaviour, decision 236's included.

    WHAT THIS IS FOR. Ryan, during F.1 on 2026-09-15: *"the robot did not
    exit its rest position when the app started."* The shell inherits
    whatever the daemon was left holding; the old app does not, because
    `_init_robot_pose` (`RRRobot robot/src/rrrobot/main.py:814-829`) asserts a
    known pose at start. That assertion "is the entire reason the robot
    visibly wakes when it starts" (results 39 F.1 note). It is the eyes' rule
    -- known state on start, never inherited (results 38 F.28) -- pointed at
    the neck.

    IT IS NOT THE MOTION SYSTEM, and that is the whole shape. It runs whether
    `BODY_MOTION` is on or off, it is one call sequence rather than a tick, it
    takes no thread of its own here, and when the shell had to borrow an SDK
    client to make it the caller releases that client immediately afterwards
    (`close_robot_sink`). `BODY_MOTION=0` still means no manager, no tick, no
    `pose` frames and `status.motion: unknown`.

    IT MUST COMPLETE BEFORE THE TICK THREAD STARTS. Rules 19.4: the manager's
    first tick ALWAYS sends (`_channels_quiet_since_last_send` is False while
    `_last_commanded_p is None`), "so a 47 Hz stream of `set_target` races a
    2 s `goto_target` from the first millisecond". The caller orders this
    before `MovementManager.start()`; the settle wait below is the old app's
    `await asyncio.sleep(2)` in a form that does not double-charge when
    `goto_target` happens to block for its own duration.

    EVERY CALL IS INDIVIDUALLY GUARDED, INCLUDING `enable_motors()`. That is
    not belt and braces, it is the fault of the night: the daemon's own
    `stop_current_app` has `backend.enable_motors()` OUTSIDE its try/except,
    a transient "Motor communication error!" propagated out of it before
    `current_app` was cleared, and the daemon deadlocked itself into a state
    no API call could recover (results 39, "F.1, first attempt"). The motor
    bus really does glitch, and the one line without a guard is the one that
    takes the process with it.

    `pose_factory` defaults to this package's pure-stdlib stand-in and that is
    safe HERE and nowhere else: every argument is zero, so every composition
    order agrees (rules 19.4 makes the same point the other way round -- the
    old app's two `degrees=True` neutral calls "are harmless only because
    every argument is zero"). The SDK's own factory is passed when the caller
    has one.

    Returns the record. Never raises.

    UNTESTED UNTIL THE ROBOT: `enable_motors` and `goto_target` themselves --
    there is no `reachy_mini` on gx10-1, so neither has been called by this
    code. What IS tested here: the order, the one-shot, the settle arithmetic,
    and that each failure becomes a field rather than an exception.
    """
    sleep = sleep or time.sleep
    monotonic = monotonic or time.monotonic
    factory = pose_factory or stdlib_create_head_pose
    # Resolved HERE and not in the signature's default, so a test can shorten
    # the settle by setting the module constant. A default bound at `def`
    # time would be the same unmovable 2.0 s in every test in the tree, and a
    # two-second unit test is a test people stop running.
    goto_s = START_POSE_GOTO_S if goto_s is None else goto_s
    record: dict[str, Any] = {
        "attempted": True,
        "enabled_motors": False,
        "goto": False,
        "goto_s": float(goto_s),
        #: MEASURED: how long the `goto_target` CALL itself took to return.
        #: `None` until one is made. See `settle` below for why it is here.
        "goto_call_s": None,
        "settled_s": 0.0,
        #: The sentence `settled_s` on its own cannot say. Read on the robot
        #: at 22:47 on 2026-09-15: `goto_s 2.0, settled_s 0.0`, which has two
        #: readings -- "the settle was cut short" and "there was nothing left
        #: to wait" -- and a record that cannot separate them is the fault
        #: this slice keeps finding. `None` means no goto was commanded.
        "settle": None,
        "errors": [],
        #: BRIEF 629b: the right antenna's torque release, made after the
        #: enable (which re-enables every motor). `None` when it is online.
        "right_antenna": None,
    }

    def _note(where: str, exc: BaseException) -> None:
        record["errors"].append(f"{where}: {type(exc).__name__}: {exc}")

    enable = getattr(sink, "enable_motors", None)
    if enable is None:
        record["errors"].append(
            "enable_motors: the sink has no enable_motors(); the motors are "
            "in whatever state the daemon left them"
        )
    else:
        try:
            enable()
            record["enabled_motors"] = True
        except Exception as exc:  # noqa: BLE001 -- THE line the daemon left bare
            _note("enable_motors", exc)

    record["antennas_present"] = bool(antennas_present)
    if antennas_present and not right_antenna_online:
        record["right_antenna"] = release_right_antenna(sink)

    goto = getattr(sink, "goto_target", None)
    if goto is None:
        record["errors"].append(
            "goto_target: the sink has no goto_target(); no pose was commanded"
        )
        return record

    try:
        neutral = factory(
            x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0,
            degrees=True, mm=True,
        )
    except Exception as exc:  # noqa: BLE001
        _note("create_head_pose", exc)
        return record

    issued = monotonic()
    try:
        goto_kw: dict[str, Any] = {
            "head": neutral,
            "duration": float(goto_s),
            "body_yaw": 0.0,
        }
        if antennas_present:
            goto_kw["antennas"] = start_pose_antennas(right_antenna_online)
        goto(**goto_kw)
        record["goto"] = True
    except Exception as exc:  # noqa: BLE001
        _note("goto_target", exc)
        return record

    # The old app's `await asyncio.sleep(2)` -- "let the goto reach the
    # neutral pose" -- charged ONCE. Whether `goto_target` blocks for its
    # duration is not knowable from this box, so the wait is what is LEFT of
    # the duration rather than another whole one on top of it.
    #
    # AND THE RECORD SAYS WHICH HAPPENED. On the robot, 2026-09-15, this
    # produced `goto_s 2.0, settled_s 0.0` -- true, and unreadable: zero
    # because the call blocked for the whole duration and zero because the
    # settle never ran would be the same two characters. `goto_call_s` is the
    # measurement that separates them and `settle` is the sentence.
    blocked = monotonic() - issued
    record["goto_call_s"] = round(blocked, 3)
    remaining = float(goto_s) - blocked
    if remaining > 0.0:
        sleep(remaining)
        record["settled_s"] = round(remaining, 3)
        record["settle"] = (
            f"waited {record['settled_s']}s: goto_target returned after "
            f"{record['goto_call_s']}s of its {float(goto_s)}s duration"
        )
    else:
        record["settle"] = (
            f"not waited, and not skipped: the goto_target call itself blocked "
            f"{record['goto_call_s']}s, which is the whole {float(goto_s)}s "
            f"duration, so there was nothing left of it to settle"
        )
    return record


def build_motion_seam() -> tuple[Any, Any]:
    """`(robot_sink, head_pose_factory)` for `BodyShell`. Raises `SdkUnavailable`.

    In order:

      1. import `reachy_mini.ReachyMini` and `reachy_mini.utils.create_head_pose`;
      2. check both take the keywords this package passes them, and refuse
         anything that does not -- a mis-shaped factory is a dead tick thread
         on the first pose build, discovered mid-window;
      3. construct `ReachyMini()`. THIS TAKES THE ROBOT CONNECTION. Anything
         it raises becomes `SdkUnavailable` naming the type and the message,
         because "the SDK is not importable" and "the robot would not open"
         are different facts and the window needs to know which it got.

    The factory returned is the SDK's own. That is deliberate and it is the
    only one that has ever driven a motor: `head.create_head_pose` here is a
    pure-stdlib stand-in whose rotation composition is recorded UNTESTED
    (`head.py`, "UNITS, AND WHAT IS UNTESTED"). It stays as the off-robot
    default and is what every test in this repo runs; it is not what the
    robot gets. `compare_pose_factories` below is how the two get compared
    on the Pi, where both are importable.

    UNTESTED UNTIL THE ROBOT: every line of this function.
    """
    reachy_mini_cls, sdk_create_head_pose = load_sdk()
    # pragma: no cover below -- unreachable without the SDK
    _require_keywords(  # pragma: no cover
        sdk_create_head_pose, POSE_KEYWORDS, f"{SDK_POSE_MODULE}.create_head_pose"
    )
    _require_keywords(  # pragma: no cover
        reachy_mini_cls.set_target, SINK_KEYWORDS, "reachy_mini.ReachyMini.set_target"
    )
    try:  # pragma: no cover -- no SDK on this box
        robot = reachy_mini_cls()
    except Exception as exc:  # noqa: BLE001 -- whatever it is, name it
        raise SdkUnavailable(
            f"reachy_mini.ReachyMini() could not be constructed: "
            f"{type(exc).__name__}: {exc}"
        ) from exc
    log.info(  # pragma: no cover
        "SDK seam built: robot_sink=%s head_pose_factory=%s",
        qualified_name(type(robot)),
        qualified_name(sdk_create_head_pose),
    )
    return robot, sdk_create_head_pose  # pragma: no cover


def qualified_name(obj: Any) -> str:
    """`module.qualname` for a function or a class, for the status surface.

    Read off the object that is actually wired, never off what was asked
    for: the whole point of putting this on `/status` is that a window can
    tell which factory RAN.
    """
    module = getattr(obj, "__module__", None) or "?"
    name = getattr(obj, "__qualname__", None) or getattr(obj, "__name__", None)
    if name is None:
        name = type(obj).__qualname__
        module = type(obj).__module__
    return f"{module}.{name}"


# ==========================================================================
# The window's first check: are the two factories the same function or not?
# ==========================================================================

#: Inputs for `compare_pose_factories`. Chosen so a difference in
#: COMPOSITION ORDER cannot hide: single-axis rotations agree under every
#: order, so they are here as the control, and the three-axis ones are what
#: separate Rz@Ry@Rx from Rx@Ry@Rz. Both unit flags are exercised in both
#: states, because the flags are trap 2 and an agreement measured only at
#: `degrees=False, mm=False` says nothing about the other reading.
POSE_SAMPLES: tuple[dict[str, Any], ...] = (
    # The neutral pose, exactly as `MovementManager.__init__` builds it.
    {"x": 0.0, "y": 0.0, "z": 0.0, "roll": 0.0, "pitch": 0.0, "yaw": 0.0,
     "degrees": False, "mm": False},
    # One axis at a time: every composition order agrees on these.
    {"x": 0.0, "y": 0.0, "z": 0.0, "roll": 0.30, "pitch": 0.0, "yaw": 0.0,
     "degrees": False, "mm": False},
    {"x": 0.0, "y": 0.0, "z": 0.0, "roll": 0.0, "pitch": 0.30, "yaw": 0.0,
     "degrees": False, "mm": False},
    {"x": 0.0, "y": 0.0, "z": 0.0, "roll": 0.0, "pitch": 0.0, "yaw": 0.30,
     "degrees": False, "mm": False},
    # Three axes at once: this is the one that tells the orders apart.
    {"x": 0.01, "y": -0.02, "z": 0.03, "roll": 0.20, "pitch": -0.35,
     "yaw": 0.45, "degrees": False, "mm": False},
    {"x": -0.015, "y": 0.025, "z": -0.005, "roll": -0.50, "pitch": 0.15,
     "yaw": -0.25, "degrees": False, "mm": False},
    # The other unit reading, same geometry: degrees in, millimetres in.
    {"x": 10.0, "y": -20.0, "z": 30.0, "roll": 11.459, "pitch": -20.054,
     "yaw": 25.783, "degrees": True, "mm": True},
)

#: Below this, two 4x4s are the same matrix to the last few bits of a float.
#: Above it, they are two different kinematics and the difference is real.
SAME_MATRIX_TOL = 1e-9


def compare_pose_factories(
    samples: tuple[dict[str, Any], ...] = POSE_SAMPLES,
    *,
    sdk_factory: Any = None,
    stdlib_factory: Any = stdlib_create_head_pose,
    tolerance: float = SAME_MATRIX_TOL,
) -> dict[str, Any]:
    """Run identical inputs through both factories and report the difference.

    Window 1's first check, made runnable rather than improvised: on the Pi
    BOTH factories are importable, so this is what decides whether
    `head.create_head_pose`'s composition -- recorded untested, never having
    driven a motor -- is verified or dropped.

        /venvs/apps_venv/bin/python -m body.motion.sdk

    prints the report as JSON. It imports the SDK but CONSTRUCTS NO ROBOT
    and takes no robot lock, so it is safe to run while Ryan's own app is
    the current app.

    `sdk_factory` is injectable so the comparison itself is testable on a box
    with no SDK: pass a deliberately different composition and the worst
    difference must be large, pass the stdlib one and it must be zero. A
    comparison that cannot report a difference is a check that measures
    nothing, which is the third member of the family this slice is hunting.
    """
    if sdk_factory is None:
        _, sdk_factory = load_sdk()
    rows: list[dict[str, Any]] = []
    worst = 0.0
    failures = 0
    for sample in samples:
        row: dict[str, Any] = {"sample": dict(sample)}
        try:
            sdk_pose = sdk_factory(**sample)
            std_pose = stdlib_factory(**sample)
        except Exception as exc:  # noqa: BLE001 -- the report IS the output
            row["error"] = f"{type(exc).__name__}: {exc}"
            failures += 1
            rows.append(row)
            continue
        try:
            diff = max_abs_diff(sdk_pose, std_pose)
        except Exception as exc:  # noqa: BLE001 -- a shape mismatch, reported
            row["error"] = (
                f"the two poses are not comparable elementwise: "
                f"{type(exc).__name__}: {exc}"
            )
            failures += 1
            rows.append(row)
            continue
        row["max_abs_diff"] = diff
        row["same"] = diff <= tolerance
        worst = max(worst, diff)
        if diff > tolerance:
            # Only when they differ, because that is the only time the
            # numbers are worth reading at 1 a.m.
            row["sdk"] = _as_rows(sdk_pose)
            row["stdlib"] = _as_rows(std_pose)
        rows.append(row)
    return {
        "sdk_factory": qualified_name(sdk_factory),
        "stdlib_factory": qualified_name(stdlib_factory),
        "tolerance": tolerance,
        "samples": len(samples),
        "errors": failures,
        "worst_max_abs_diff": worst,
        "verdict": (
            "uncomparable" if failures
            else "identical" if worst <= tolerance
            else "different"
        ),
        "rows": rows,
    }


def _as_rows(pose: Any) -> list[list[float]]:
    """A 4x4 as plain floats, whether it is a `HeadPose` or an `ndarray`."""
    return [[float(pose[i][j]) for j in range(4)] for i in range(4)]


def _main() -> int:  # pragma: no cover -- the robot's entry point, not a test
    """`python -m body.motion.sdk` -- the comparison, as JSON, on stdout."""
    import json  # noqa: PLC0415 -- only the CLI path needs it

    try:
        report = compare_pose_factories()
    except SdkUnavailable as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 2
    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "identical" else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())


# ---------------------------------------------------------------------------
# Direction of arrival (task 39 Part D.7)
# ---------------------------------------------------------------------------

#: Where the SDK keeps the microphone array's bearing, spelled once.
SDK_DOA_MODULE = "reachy_mini.media.audio_doa"


class DoADevice:
    """One bearing read, wrapped so the audio module never says the SDK's name.

    WHY THIS LIVES IN THE MOTION PACKAGE'S SDK MODULE AND NOT IN `shell/audio.py`

      `tests/body/test_shell_packaging.py`'s `SEAMS` list allows the name
      `reachy_mini` in exactly one module, `motion/sdk.py`, and that rule is a
      CONTAINMENT rule rather than a topical one: its value is that there is
      one file to read to know everything this package asks of the SDK. The
      direction of arrival is audio's fact and the SDK's name, so the name
      stays here and the fact is handed across as a plain callable. The
      alternative -- a fourth `SEAMS` entry for a name already on the list,
      in a second module -- widens the allowance without buying anything.

    WHAT THE DEPLOYED APP DOES AND WHAT IS DIFFERENT HERE (rules section 15,
    19.5). It constructs `AudioDoA()` and then tests the PRIVATE attribute
    `self._doa._respeaker is None`, because `AudioDoA()` evidently does not
    raise when no array is present -- so `try: AudioDoA() except:` yields a
    live-looking object whose `get_DoA()` fails on every 10 Hz poll, 36,000
    debug lines an hour, with the angle always null and nothing saying why.
    19.5's own recommendation for a reimplementation is "call `get_DoA()` once
    at init and treat a failure as absence -- a public test with the same
    meaning", and `build_doa()` below is that. The private attribute is NOT
    read here.

    UNTESTED UNTIL THE ROBOT: every line that touches the SDK. `reachy_mini`
    is not installed on gx10-1, there is no ReSpeaker here, and whether THIS
    robot's array exposes a bearing at all is recorded as unknown from this
    box (`docs/rules/body-audio.md` 19.7).
    """

    def __init__(self, doa: Any) -> None:
        self._doa = doa

    def read(self) -> tuple[float, bool] | None:
        """`(angle_rad, speech_detected)`, or None when the chip said nothing.

        The blocking USB-HID call is the caller's to place: `DoAPoller` gives
        it its own thread, which is this shell's form of the deployed app's
        `await asyncio.to_thread(self._doa.get_DoA)` -- "Off-thread because
        `_respeaker.read()` is a blocking USB-HID call -- typically <5 ms but
        can spike."
        """
        reading = self._doa.get_DoA()  # pragma: no cover -- no device here
        if reading is None:  # pragma: no cover
            return None
        angle, speech = reading  # pragma: no cover
        return float(angle), bool(speech)  # pragma: no cover


def build_doa() -> DoADevice | None:
    """A `DoADevice`, or None when this body has no array. Never raises.

    None is a real answer and it is the one contract 3.9 wants: `doa_deg` is
    "null until the array is measured to expose one ... A null here is the
    honest value; a zero would be a bearing." The caller records WHY it is
    null on `/status`, so "there is no array" and "nobody looked" stay apart.

    UNTESTED UNTIL THE ROBOT below the first `except`.
    """
    try:
        from reachy_mini.media.audio_doa import AudioDoA  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover -- this IS the gx10-1 path
        log.info("no direction of arrival: %s is not importable (%s)", SDK_DOA_MODULE, exc)
        return None
    try:  # pragma: no cover -- never reached on a box without the SDK
        device = AudioDoA()
    except Exception as exc:  # noqa: BLE001
        log.info("no direction of arrival: AudioDoA() raised %s: %s", type(exc).__name__, exc)
        return None
    try:  # pragma: no cover
        # THE PUBLIC PRESENCE TEST. One real read, because construction
        # succeeding proves nothing (19.5).
        device.get_DoA()
    except Exception as exc:  # noqa: BLE001
        log.info(
            "no direction of arrival: AudioDoA().get_DoA() raised %s: %s "
            "(the array is absent or not readable; the poller is not started)",
            type(exc).__name__,
            exc,
        )
        return None
    log.info("direction of arrival available through %s", SDK_DOA_MODULE)  # pragma: no cover
    return DoADevice(device)  # pragma: no cover

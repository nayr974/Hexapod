"""The eleven values `motion/manager.py` used to read from `rrrobot.config`.

WHAT CHANGED, AND WHY IT IS NOT A `config` SINGLETON

  The lifted manager did `from rrrobot.config import config` and read eleven
  fields off a module-level singleton (`REST_*` and `MOTION_REACT_*`). Two
  facts in `docs/rules/body-motion.md` 19.4 make that shape the wrong thing
  to carry:

    * `rrrobot.config` freezes EVERY value at first import, from a `.env`
      path derived from `__file__` -- and from the installed wheel that path
      resolves outside the package, so "on the installed robot this
      `load_dotenv` almost certainly finds nothing and every config value
      comes from the process environment the unit was started with."
    * The daemon starts the app with its OWN environment. Window 1 of this
      very slice lost a window to exactly that: `BODY_CAMERA` was read from
      the process environment only, "which the daemon does not pass"
      (results 38 C.3), so the camera could not have been switched on at
      all.

  So there is no singleton and no import-time read here. `MotionConfig` is a
  plain frozen dataclass of defaults, and `from_pick()` takes the SHELL's
  `pick` callable -- the one in `body/shell/config.py` that reads the
  process environment first and then the robot's `.env` file. A motion value
  set only in the robot's `.env` is therefore seen, and one set on a
  hand-run command line still wins.

THE CONFIG PREFIX

  `REST_ENABLED` becomes `BODY_MOTION_REST_ENABLED`, and so on for all
  eleven: the shell's own keys are `BODY_*` (`body/shell/config.py`), the
  robot's live `.env` already contains the OLD app's unprefixed `REST_*`
  and `MOTION_REACT_*` keys, and the two apps share that one file. An
  unprefixed read here would inherit the old app's tuning silently the first
  time both are installed -- the same class of accident `OLD_APP_CAMERA_KEYS`
  is written down to avoid ("carry the reading method, not the values").

THE VALUES THEMSELVES

  Carried verbatim from `rrrobot/config.py:513-546` as read on 2026-09-14,
  with the original comment where it gives a reason. They are the deployed
  robot's code defaults, not what its `.env` sets: `docs/rules/body-motion.md`
  section 5 records `MOTION_REACT_ENABLED` as default-OFF and that is the
  state this package ships in.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

#: Every key this module reads, prefixed. Spelled once so the test that
#: asserts the prefix and the reader cannot disagree.
PREFIX = "BODY_MOTION_"

REST_KEYS: tuple[str, ...] = (
    "REST_ENABLED",
    "REST_PITCH_TARGET",
    "REST_TZ_TARGET",
    "REST_ANT_DROOP",
    "REST_ANT_FULL",
    "REST_ANT_SETTLE_S",
    "REST_HEAD_WEIGHT",
    "REST_ANT_WEIGHT",
)

MOTION_REACT_KEYS: tuple[str, ...] = (
    "MOTION_REACT_WEIGHT",
    "MOTION_REACT_RELEASE_S",
    "MOTION_REACT_GAZE_DUCK",
)

KEYS: tuple[str, ...] = REST_KEYS + MOTION_REACT_KEYS


def _as_bool(value: str | None, default: bool) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class MotionConfig:
    """The eleven. Frozen: the tick thread reads these and never writes."""

    # -- the doze body (RestingVoice) ---------------------------------------
    #: "REST_ENABLED=false is the off switch" -- the whole doze arc.
    rest_enabled: bool = True
    #: rad; NEGATIVE = look up. -0.55 -> ~25 deg net up-tilt after the global
    #: pitch offset. The class default in `voices.py:626` is -0.20 and is
    #: NOT the live value (rules section 17): the manager always passed the
    #: config, so the config's number is the one that runs.
    rest_pitch_target: float = -0.55
    #: m; negative = head sinks (soft limit +-0.03).
    rest_tz_target: float = -0.028
    #: rad; droop reached while nodding off (~80 % of full).
    rest_ant_droop: float = 2.3
    #: rad; the full surrender hang (100 %), the last ~20 % eased over the
    #: minutes after the resting flip (soft limit +-3.0).
    rest_ant_full: float = 2.9
    #: s; how long after the resting flip the 80 % -> 100 % ease takes.
    rest_ant_settle_s: float = 240.0
    rest_head_weight: float = 0.7
    rest_ant_weight: float = 0.6

    # -- the aesthetic motion reflex (MotionReactionVoice, default-OFF) -----
    #: sustained gaze pull toward the motion (> face-gaze 1.5 so it actually
    #: looks at it).
    motion_react_weight: float = 2.5
    #: s; how long interest LINGERS after motion stops.
    motion_react_release_s: float = 1.2
    #: how much to duck face-gaze while watching (0..1). 0 = lean only.
    motion_react_gaze_duck: float = 0.8

    @classmethod
    def from_pick(cls, pick: Callable[[str], str | None]) -> MotionConfig:
        """Build from the shell's `pick`: process environment, then `.env`.

        `pick` is passed in rather than reached for so this is testable with
        a dict and so nothing here reads `os.environ` at import time -- which
        is the bug rules 19.4 records living in the old app right now.
        """

        def get(key: str) -> str | None:
            return pick(PREFIX + key)

        return cls(
            rest_enabled=_as_bool(get("REST_ENABLED"), cls.rest_enabled),
            rest_pitch_target=_as_float(get("REST_PITCH_TARGET"), cls.rest_pitch_target),
            rest_tz_target=_as_float(get("REST_TZ_TARGET"), cls.rest_tz_target),
            rest_ant_droop=_as_float(get("REST_ANT_DROOP"), cls.rest_ant_droop),
            rest_ant_full=_as_float(get("REST_ANT_FULL"), cls.rest_ant_full),
            rest_ant_settle_s=_as_float(get("REST_ANT_SETTLE_S"), cls.rest_ant_settle_s),
            rest_head_weight=_as_float(get("REST_HEAD_WEIGHT"), cls.rest_head_weight),
            rest_ant_weight=_as_float(get("REST_ANT_WEIGHT"), cls.rest_ant_weight),
            motion_react_weight=_as_float(
                get("MOTION_REACT_WEIGHT"), cls.motion_react_weight
            ),
            motion_react_release_s=_as_float(
                get("MOTION_REACT_RELEASE_S"), cls.motion_react_release_s
            ),
            motion_react_gaze_duck=_as_float(
                get("MOTION_REACT_GAZE_DUCK"), cls.motion_react_gaze_duck
            ),
        )


__all__ = ["KEYS", "MOTION_REACT_KEYS", "PREFIX", "REST_KEYS", "MotionConfig"]

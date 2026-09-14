"""Vector-summed physically-modeled motion system.

See docs/motor-control-rewrite.md for the full design. The short version:

  - 9 independent spring-mass-damper channels (head xyz + rpy, body yaw,
    two antennas).
  - Voices contribute pulls / impulses / gravity / modulation via a
    per-tick ForceBus.
  - The integrator runs a two-pass step: voices declare suppression
    intent, then contribute, then channels integrate with adaptive
    critical damping.
  - Emotion is global state that modulates channel dynamics; the
    "feel" of every voice emerges from the integrator rather than being
    scripted per-voice.

Phase A (this file): pure-Python integrator with no SDK dependency.
Phases B onward layer voices, emotion, and the MovementManager on top.

LIFTED INTO THE HEXAPOD `body` PACKAGE, task 38 Part D.1, 2026-09-14, from
`RRRobot@487a4db robot/src/rrrobot/motion/` -- which `docs/rules/body-motion.md`
section 19.9 verified byte-identical to the wheel the robot runs. The rules
extracted from it before the lift are that file; the calls that had to be
copied in their exact form, and what breaks otherwise, are its section 19.

EVERY MODULE HERE IMPORTS THE STANDARD LIBRARY AND NOTHING ELSE, which is
`body/pyproject.toml`'s promise and is checked by
`tests/body/test_shell_packaging.py`, not asserted. `numpy` was removable
(one `deg2rad` in `voices.py`, one dedup in `manager.py`) and `scipy` was a
dead import; the SDK is behind `head.py`'s seam. The packaging rule was NOT
widened for this lift.
"""

from .attention import AttentionTarget, waiting_weight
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
    CHANNEL_NAMES,
    N_CHANNELS,
    Channel,
    build_default_channels,
)
from .config import MotionConfig
from .emotion import EmotionState
from .head import HeadPose, RobotSink, create_head_pose
from .health import MotionHealth, StallWatch
from .integrator import DT_MAX, TARGET_HZ, step
from .manager import AUDIO_RT_PRIORITY, MovementManager

__all__ = [
    "AUDIO_RT_PRIORITY",
    "AttentionTarget",
    "CH_ANT_LEFT",
    "CH_ANT_RIGHT",
    "CH_BODY_YAW",
    "CH_HEAD_PITCH",
    "CH_HEAD_ROLL",
    "CH_HEAD_TX",
    "CH_HEAD_TY",
    "CH_HEAD_TZ",
    "CH_HEAD_YAW",
    "CHANNEL_NAMES",
    "Channel",
    "DT_MAX",
    "EmotionState",
    "ForceBus",
    "HeadPose",
    "MotionConfig",
    "MotionHealth",
    "MovementManager",
    "N_CHANNELS",
    "RobotSink",
    "StallWatch",
    "TARGET_HZ",
    "build_default_channels",
    "create_head_pose",
    "step",
    "waiting_weight",
]

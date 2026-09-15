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

from .aim import AimClamps, AimSolver, clamp_aim, pixels_from_normalised
from .attention import AttentionTarget, waiting_weight
from .bodyfollow import BodyFollow
from .bodyfollow import arbitrate as arbitrate_body_yaw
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
from .consumer import MotionFrames, SfxCounts, raw_intensity
from .emotion import EmotionState
from .gaze import GazeConsumer, edge_gain, edge_gain_from_image
from .head import HeadPose, RobotSink, create_head_pose
from .headframe import from_channels, to_channels
from .health import MotionHealth, StallWatch
from .idle import REST_EXEMPT, REST_SUPPRESSED, ExploreBuckets, GlanceDriver
from .integrator import DT_MAX, TARGET_HZ, step
from .manager import AUDIO_RT_PRIORITY, MovementManager
from .pose_out import PoseReporter

__all__ = [
    "AUDIO_RT_PRIORITY",
    "AimClamps",
    "AimSolver",
    "AttentionTarget",
    "BodyFollow",
    "CHANNEL_NAMES",
    "CH_ANT_LEFT",
    "CH_ANT_RIGHT",
    "CH_BODY_YAW",
    "CH_HEAD_PITCH",
    "CH_HEAD_ROLL",
    "CH_HEAD_TX",
    "CH_HEAD_TY",
    "CH_HEAD_TZ",
    "CH_HEAD_YAW",
    "Channel",
    "DT_MAX",
    "EmotionState",
    "ExploreBuckets",
    "ForceBus",
    "GazeConsumer",
    "GlanceDriver",
    "HeadPose",
    "MotionConfig",
    "MotionFrames",
    "MotionHealth",
    "MovementManager",
    "N_CHANNELS",
    "PoseReporter",
    "REST_EXEMPT",
    "REST_SUPPRESSED",
    "RobotSink",
    "SfxCounts",
    "StallWatch",
    "TARGET_HZ",
    "arbitrate_body_yaw",
    "build_default_channels",
    "clamp_aim",
    "create_head_pose",
    "edge_gain",
    "edge_gain_from_image",
    "from_channels",
    "pixels_from_normalised",
    "raw_intensity",
    "step",
    "to_channels",
    "waiting_weight",
]

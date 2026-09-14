"""The contract's head frame against the channels', in exactly one place.

TASK 38 D.2 AND D.3. Two conventions meet here and ONE OF THE TWO AXES IS
INVERTED between them, silently, with no error at any magnitude.

  contract 3.5 / 4.10:  `yaw_deg` positive LEFT, `pitch_deg` positive UP
  the channels:         `+yaw = left`, **`+pitch = head DOWN`**

The channel convention is not folklore. `voices.py:1451` states it inline
("+yaw = left, +pitch = down"); `manager.py:141` states it again on the
global offset ("+pitch = head down on this hardware"); and
`docs/rules/body-motion.md` section 12 records how it was established:
"verified via `create_head_pose`: +pitch rotates head-forward toward -Z,
i.e. looking down" (`emotion_specs.py:271-273`), with the note "v5: pitch
sign corrected" beside it -- **this sign was wrong in the tree until v5**,
and the rules file's port note is "re-derive and then WRITE IT DOWN".

WHY IT IS A MODULE AND NOT TWO MINUS SIGNS

  A sign error here is the same class of fault as trap 2's 57.3x: silent,
  bounded, and it reads as a tuning problem. A gaze target that says "the
  face is 10 degrees UP" turns into a head that looks 10 degrees DOWN, which
  looks like a mis-tuned spring or a bad intrinsic and would be chased
  there. There is no magnitude at which it throws.

  So, the D.1 pattern: make the wrong call impossible rather than warn
  about it.

    * both functions are KEYWORD-ONLY with no defaults, so `to_channels(a,
      b)` is a `TypeError` and yaw cannot be passed where pitch is expected;
    * they return a NAMED PAIR, not a bare tuple, so unpacking in the wrong
      order is an attribute error at the call site rather than a swap;
    * `test_a_contract_pitch_of_ten_degrees_up_is_a_NEGATIVE_channel_pitch`
      is run once against an identity implementation, which must fail it;
    * `test_the_round_trip_is_exact_in_both_directions` pins the pair.

THE +5 DEGREE OFFSET, AND WHY `pose` OUT MUST INCLUDE IT

  `manager.HEAD_PITCH_OFFSET_RAD` is `radians(5.0)`, added to the channel's
  pitch inside `_assemble_pose` "right before pose is sent to the SDK ...
  purely a final offset on the commanded pose, not part of the spring
  dynamics. Lives outside channel.p so voices' equilibria stay consistent
  with their target values" (`manager.py:137-145`).

  So the head PHYSICALLY points five degrees below where `channels[
  CH_HEAD_PITCH].p` says. Contract 3.5's `pose` is what perception
  compensates every entity's bearing with (rules 4), so reporting the bare
  channel would put a fixed five-degree bias on every bearing the robot ever
  computes -- a systematic error, the worst kind to find later, and exactly
  the family rules section 9 warns about for the intrinsics. `pose_out.py`
  therefore reports the SENT pose, offset included, and
  `commanded_pitch_rad` below is the one function that adds it.

  The gaze direction does NOT subtract it, and that is deliberate rather
  than an oversight: a `gaze.target` is a pull on the channel, and the
  channel's equilibrium is what the voices are written against. Subtracting
  the offset from the target would move every voice's equilibrium by five
  degrees to make one consumer's arithmetic neater.

UNTESTED UNTIL THE ROBOT

  Everything above is a convention read out of comments and one rules-file
  row. Nothing on gx10-1 can watch a head and say which way it turned. The
  round trip is exact by construction; that it matches the physical robot is
  window 3's to confirm, and it is the first thing to check if the head
  tracks a face upside down.
"""

from __future__ import annotations

import math
from typing import NamedTuple


class ChannelAngles(NamedTuple):
    """Channel-frame radians: what a voice pulls `CH_HEAD_*` toward."""

    yaw_rad: float
    pitch_rad: float


class HeadFrameAngles(NamedTuple):
    """Contract-frame degrees: what `pose`, `gaze` and `look_at` carry."""

    yaw_deg: float
    pitch_deg: float


def to_channels(*, yaw_deg: float, pitch_deg: float) -> ChannelAngles:
    """Contract degrees to channel radians. **Pitch is inverted.**

    Keyword-only with no defaults; see the module docstring for why that is
    load-bearing and not style.
    """
    return ChannelAngles(
        yaw_rad=math.radians(float(yaw_deg)),
        pitch_rad=-math.radians(float(pitch_deg)),
    )


def from_channels(*, yaw_rad: float, pitch_rad: float) -> HeadFrameAngles:
    """Channel radians to contract degrees. **Pitch is inverted.**"""
    return HeadFrameAngles(
        yaw_deg=math.degrees(float(yaw_rad)),
        pitch_deg=-math.degrees(float(pitch_rad)),
    )


def commanded_pitch_rad(channel_pitch_rad: float, *, offset_rad: float) -> float:
    """Where the head actually points: the channel plus the global offset.

    `offset_rad` is `manager.HEAD_PITCH_OFFSET_RAD`, passed in rather than
    imported so this module does not depend on the manager and so a caller
    that has disabled the offset cannot get a silently wrong answer from a
    constant this module chose for it.
    """
    return float(channel_pitch_rad) + float(offset_rad)


__all__ = [
    "ChannelAngles",
    "HeadFrameAngles",
    "commanded_pitch_rad",
    "from_channels",
    "to_channels",
]

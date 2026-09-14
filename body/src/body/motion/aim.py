"""The aim point: pixels in, head pose out, and the edge the SDK refuses.

TASK 38 D.8. `docs/rules/body-motion.md` section 9a.

THE FAULT, MEASURED ON RYAN'S ROBOT

  `reachy_mini` 1.10.0, read on the Pi (`reachy_mini/reachy_mini.py:795-800`)::

      # TODO this is false for the raspicam for now
      assert 0 < u < self.media_manager.camera.resolution[0], (
          f"u must be in [0, {...resolution[0]}], got {u}."
      )
      assert 0 < v < self.media_manager.camera.resolution[1], (
          f"v must be in [0, {...resolution[1]}], got {v}."
      )

  Three separate things are wrong there and only the first is obvious:

    1. the check is EXCLUSIVE on both sides (`0 < v < 1296`), so the first
       and last row of the frame are rejected;
    2. the MESSAGE says `[0, 1296]`, which is inclusive, and then prints
       `got 0.0` -- a value its own message calls legal. A reader who trusts
       the message goes looking for an out-of-range number and finds one in
       range. This is the ping-pong docstring's fault family (rules section
       17) living inside a DEPENDENCY;
    3. the `TODO` above it says the bounds are wrong for the raspicam, so
       the SDK already knows.

  What it costs: `v == 0.0` is an aim point on the TOP edge of the
  2304x1296 frame -- someone close and tall, or a face the tracker has
  pushed to the edge, which is exactly where section 9's edge gain is making
  the head move fastest. `camera_worker._tick_loop` catches the
  `AssertionError` as a generic "Camera worker tick error"
  (`camera_worker.py:1472`), so **the head does not follow the face for that
  tick** and nothing anywhere reports it. Counted in the Pi's journal on
  2026-09-14: **22 occurrences in six hours**, 04:01:02Z to 06:33:19Z.
  Invisible in a chart, noticeable in a room.

WHY THE CLAMP IS HERE AND NOT IN THE DEPENDENCY

  The robot genuinely can look at its own frame edge; the SDK's refusal is
  the bug. But the SDK is a dependency and results 37's rule holds -- the
  deployed app is not ours to patch, and widening somebody else's assertion
  is a change that vanishes on their next release. So the aim point is
  clamped into the OPEN interval in the CALLER, which is this module.

THE TRAP, MADE IMPOSSIBLE RATHER THAN NAMED (the D.1 pattern)

  The trap is not "someone clamps wrongly". It is "someone calls the solver
  without clamping at all", which is what the whole old app does today. So:

    * this module exports NO function that calls the injected solver
      unclamped. `AimSolver.solve` is the only path, and it clamps first;
    * `AimSolver.__init__` takes `width` and `height` keyword-only with NO
      defaults, because a clamp against the wrong frame size is a clamp that
      silently does nothing (2304 is comfortably inside 3840);
    * `test_the_sdks_own_assertion_rejects_the_edge_its_message_allows`
      RUNS the SDK's assertion, verbatim message and all, and fails on the
      value the message calls legal. A future "correction" toward the
      message goes red.

WHAT IS UNTESTED UNTIL THE ROBOT

  That the SDK's `look_at_image` returns a sane pose for a clamped-by-one-
  pixel aim point. It cannot: the SDK is not installed on gx10-1 (rules
  19.4), so every test here runs against a fake that reproduces the
  assertion and nothing else. One pixel of 1296 is 0.077 % of the frame
  height, about 0.03 degrees at this lens -- far below the +-5-10 % lens
  tolerance the intrinsics already carry (rules section 9) -- but that is
  arithmetic, not a measurement.

  Also untested here: whether `native_w` / `native_h` on the hexapod's
  camera are ever anything but the 2304x1296 this records. They are read
  from the frame, never assumed, which is why they have no defaults.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: `docs/rules/body-motion.md` section 9, `_camera_override.py:50-72`: the
#: 2x2-binned full-sensor mode the old app runs, and the resolution the SDK
#: asserts against. Recorded, NEVER defaulted to -- see the module docstring.
NATIVE_W = 2304
NATIVE_H = 1296

#: How far inside each edge the clamp lands. One pixel, because the SDK's
#: interval is open and `0 < u` excludes exactly `0.0`. Not a tuning knob: a
#: larger margin would start refusing aim points the SDK accepts.
EDGE_MARGIN_PX = 1.0


def clamp_aim(
    u: float, v: float, *, width: int, height: int
) -> tuple[float, float, bool]:
    """`min(max(u, 1.0), W - 1.0)`, same for `v`. Returns whether it moved.

    The open interval `(0, W)` and `(0, H)`, which is what the SDK checks --
    NOT what its message says. `width` and `height` are keyword-only and
    have no defaults for the reason in the module docstring: a clamp against
    a frame size that is not the frame's is a clamp that does nothing.

    The third element is True when the aim point was actually outside. It is
    returned rather than logged here so the counting happens in one place
    (`AimSolver`) and a pure function stays pure.
    """
    cu = min(max(float(u), EDGE_MARGIN_PX), float(width) - EDGE_MARGIN_PX)
    cv = min(max(float(v), EDGE_MARGIN_PX), float(height) - EDGE_MARGIN_PX)
    return cu, cv, (cu != float(u) or cv != float(v))


def pixels_from_normalised(
    aim_x: float, aim_y: float, *, width: int, height: int
) -> tuple[float, float]:
    """`(aim + 1) / 2 * native`, the old app's conversion (rules section 9).

    "The tracker's normalized [-1, 1] output is resolution-independent so we
    use the *native* frame dims (cached at capture time) rather than the
    downsampled dims the subprocess saw -- look_at_image expects pixels in
    the camera's native resolution." (`camera_worker.py:1612-1617`).

    THE INVARIANT THAT TRAVELS WITH IT, which rules section 9 says is stated
    as a comment and checked by nothing: the inference frame the normalised
    coordinates came from must share the native frame's FOV and principal
    point. "A cropped/different-FOV inference source would systematically
    bias the aim, worst at the frame edges" (`camera_worker.py:1619-1626`).
    On the shell that invariant holds by construction -- the lores branch is
    a pure ISP rescale of the same sensor output, never a crop
    (`docs/rules/body-camera.md`) -- and `test_a_cropped_inference_source_
    is_the_one_thing_this_conversion_cannot_survive` is the test that says
    so out loud rather than leaving it in a comment.
    """
    return (aim_x + 1.0) / 2.0 * float(width), (aim_y + 1.0) / 2.0 * float(height)


@dataclass
class AimClamps:
    """What the clamp did, for the status surface.

    The count exists because the old app's version of this is a swallowed
    `AssertionError` in a generic tick handler: 22 dropped ticks in six
    hours that only the kernel-adjacent journal knew about. A clamp that
    fired silently would be the same fault with a better outcome, and this
    project's recurring fault is exactly "accepted and dropped in silence".
    """

    #: Aim points that were outside the open interval and were moved in.
    clamped: int = 0
    #: The most recent one, in the caller's own words, for `/status`.
    last: str | None = None

    def detail(self) -> dict[str, Any]:
        return {"clamped": self.clamped, "last_clamp": self.last}


class AimSolver:
    """The ONLY path from an aim point to a head pose. It always clamps.

    `solve` is `reachy_mini.ReachyMini.look_at_image`'s shape:
    `solve(u, v, duration=0.0, perform_movement=False)` returning a 4x4 head
    pose -- "a pure IK solve returning a 4x4 head pose, **never** a motion
    command" (rules section 9, `camera_worker.py:1650-1654`). It is injected
    because gx10-1 has no SDK, and because the hexapod's own forward
    kinematics will replace it.

    There is deliberately no `solve_unclamped`, no flag to skip the clamp,
    and no accessor that hands the raw callable back out. The trap this
    module exists for is a call that forgets, and a call that cannot forget
    is the whole defence.
    """

    __slots__ = ("_solve", "width", "height", "clamps")

    def __init__(self, solve: Any, *, width: int, height: int) -> None:
        self._solve = solve
        self.width = int(width)
        self.height = int(height)
        self.clamps = AimClamps()

    def solve_pixels(self, u: float, v: float) -> Any:
        """Clamp into the open interval, then solve. Never raises for an edge."""
        cu, cv, moved = clamp_aim(u, v, width=self.width, height=self.height)
        if moved:
            self.clamps.clamped += 1
            self.clamps.last = (
                f"aim ({u:.1f}, {v:.1f}) -> ({cu:.1f}, {cv:.1f}) "
                f"in {self.width}x{self.height}"
            )
        return self._solve(cu, cv, duration=0.0, perform_movement=False)

    def solve_normalised(self, aim_x: float, aim_y: float) -> Any:
        """The tracker's `[-1, 1]` aim, through the native-pixel conversion."""
        u, v = pixels_from_normalised(
            aim_x, aim_y, width=self.width, height=self.height
        )
        return self.solve_pixels(u, v)


__all__ = [
    "EDGE_MARGIN_PX",
    "NATIVE_H",
    "NATIVE_W",
    "AimClamps",
    "AimSolver",
    "clamp_aim",
    "pixels_from_normalised",
]

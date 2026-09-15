"""The head command path's boundary: the pose matrix and the sink.

WHY THIS MODULE EXISTS AT ALL

  `motion/manager.py` in the app this was lifted from calls two things the
  Hexapod `body` package cannot have: `reachy_mini.utils.create_head_pose`
  (the Reachy's forward kinematics) and `reachy_mini.ReachyMini` (the SDK
  client whose `set_target` is a blocking WebSocket send to the robot
  daemon). Neither is installable here -- `body/pyproject.toml` declares no
  dependency and the wheel is installed `--no-deps` -- and neither SHOULD be
  carried: `docs/rules/body-motion.md` section 18.3 is explicit that
  `create_head_pose` is the Reachy's kinematics and the hexapod has its own.

  So the SDK becomes a seam with two halves, both injectable:

    * `HeadPoseFactory` -- anything with `create_head_pose`'s keyword
      signature. On the Reachy the SDK's own function is passed and the
      arithmetic below never runs. Off the robot, `create_head_pose` here is
      the default, and it is pure stdlib.
    * `RobotSink` -- anything with `set_target(head=, antennas=, body_yaw=)`.

  BOTH HALVES ARE BUILT BY `body.motion.sdk.build_motion_seam()`, which
  `body.main.main()` calls when `BODY_MOTION` is on, and by nothing else.
  Named here as a path that exists rather than as "main passes it", which is
  what these two sentences said from D.1 until 2026-09-15 while NOTHING
  passed either one: `main()` built the shell with no sink at all, so
  `BODY_MOTION=1` on the robot would have started no motion system and the
  head would not have moved. A docstring naming a caller that does not exist
  is the same family as a writer with no reader, and it reads as wiring.

TRAP 2, BY NAME (docs/rules/body-motion.md 19.4 and 19.6 item 3)

  `create_head_pose` is called in TWO shapes in the source tree and they
  differ in units:

      manager.py:808-817   all six keywords, `degrees=False, mm=False`   <- the tick
      manager.py:276       six positional zeros, `degrees=True`          <- neutral

  The second is harmless ONLY because every argument is zero. Copy it into
  the tick and every rotation is out by 57.3x and every translation by
  1000x, silently, with a symptom that reads as a tuning problem and would
  be chased in the spring constants. The SDK is not installed on gx10-1, so
  this cannot be resolved by reading the SDK.

  The defence in this package is mechanical, not a comment:

    * `create_head_pose` here is KEYWORD-ONLY after the bare `*`. The
      positional six-zeros form is a `TypeError`, not a wrong answer.
    * `degrees` and `mm` have NO defaults. Omitting either is a `TypeError`.
      A unit flag that defaults is a unit flag someone will forget, and the
      forgetting is what is silent.
    * `MovementManager._assemble_pose` passes all eight every tick, and
      `test_the_pose_factory_is_called_with_both_unit_flags_every_tick`
      asserts the recorded call -- kwargs only, `degrees=False`, `mm=False`,
      no positional arguments. It is run once against a call made the
      neutral site's way, which must fail it.

  Note what is NOT claimed: nothing here asserts what the SDK's defaults,
  dtypes or tolerances are. An injected factory gets the flags passed
  explicitly precisely so this package never has to know.

UNITS, AND WHAT IS UNTESTED

  `degrees=False` means the rotations arrive in radians; `mm=False` means
  the translations arrive in metres. That is the reading the tick's own call
  site forces (channel positions are radians and metres, `channels.py`), and
  it is the only reading consistent with it. Whether the SDK agrees is NOT
  verifiable from this box.

  UNTESTED UNTIL THE ROBOT: the rotation composition below. The Euler triple
  that feeds the pose is decomposed upstream by scipy with a LOWERCASE
  "xyz", which is scipy's EXTRINSIC convention (`camera_worker.py:1663-1666`,
  cited in rules 19.4), so the matching composition is Rz @ Ry @ Rx. That is
  what this writes. It has never driven a motor, and on the Reachy it never
  will -- the SDK's own factory is injected there. It is a stand-in for the
  hexapod's forward kinematics, which does not exist yet.

  HOW IT STOPS BEING UNTESTED: on the Pi both factories are importable, so
  they can be run over the same inputs and differenced.

      /venvs/apps_venv/bin/python -m body.motion.sdk

  prints `body.motion.sdk.compare_pose_factories()` as JSON -- worst
  element-wise difference per sample, and both matrices printed whenever a
  sample disagrees. It imports the SDK and CONSTRUCTS NO ROBOT, so it takes
  no robot lock and is safe to run while another app is the current app.
  Verdict `identical` verifies this composition; `different` means it is
  wrong for the Reachy and this file's claim is what changes, not the SDK's.
"""

from __future__ import annotations

import math
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class HeadPoseFactory(Protocol):
    """`create_head_pose`'s shape. The SDK's own function satisfies it."""

    def __call__(
        self,
        *,
        x: float,
        y: float,
        z: float,
        roll: float,
        pitch: float,
        yaw: float,
        degrees: bool,
        mm: bool,
    ) -> Any: ...


@runtime_checkable
class RobotSink(Protocol):
    """What the sender thread calls. `ReachyMini` satisfies it.

    Keyword-only, and the argument SHAPES are part of it: a 4x4 for the
    head, a 2-tuple `(left, right)` for the antennas, a float for body yaw.
    The antenna ORDER is asserted by a comment on the hardware and by
    nothing else (`manager.py:818-821`, rules 19.4) -- it is carried, not
    re-derived, and it cannot be checked on this box.
    """

    def set_target(self, *, head: Any, antennas: tuple[float, float], body_yaw: float) -> None: ...


class HeadPose:
    """A 4x4 homogeneous transform that is immutable and numpy-shaped.

    Two properties earn their place, and both come out of rules 19.4:

      * IMMUTABLE. "The array handed to the SDK is freshly allocated per
        send and never reused; the retained snapshot is a separate
        `.copy()`" -- because `get_touch_snapshot`'s consumer holds the
        matrix as the commanded-vs-present reference while the SDK may also
        hold it. A value that cannot be mutated makes the whole hazard
        structural rather than a discipline someone has to keep. `copy()`
        returns `self` for that reason and says so.
      * NUMPY-SHAPED. `shape`, `__getitem__` and `__iter__` exist so a
        consumer written against the SDK's `ndarray` -- touch.py's
        reference, a diagnostic, a test -- does not have to branch on which
        factory built the pose. The seam is only useful if both sides of it
        produce something interchangeable.

    It is NOT a matrix library: no multiplication, no inverse. The one
    arithmetic operation any consumer here performs is the send dedup's
    max-abs-difference, which is `max_abs_diff` below and works elementwise
    against an `ndarray` too.
    """

    __slots__ = ("_rows",)

    def __init__(self, rows: tuple[tuple[float, float, float, float], ...]) -> None:
        self._rows = rows

    @property
    def shape(self) -> tuple[int, int]:
        return (4, 4)

    def __getitem__(self, index: int) -> tuple[float, float, float, float]:
        return self._rows[index]

    def __iter__(self):
        return iter(self._rows)

    def __len__(self) -> int:
        return 4

    def __eq__(self, other: object) -> bool:
        if isinstance(other, HeadPose):
            return self._rows == other._rows
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self._rows)

    def __repr__(self) -> str:
        return f"HeadPose({self._rows!r})"

    def copy(self) -> HeadPose:
        """Returns `self`: the rows are tuples and nothing can write them.

        Spelled as a method anyway so a caller that copies an `ndarray`
        defensively -- which is the correct thing to do with one -- does not
        have to know which it is holding.
        """
        return self

    def tolist(self) -> list[list[float]]:
        return [list(row) for row in self._rows]


def create_head_pose(
    *,
    x: float,
    y: float,
    z: float,
    roll: float,
    pitch: float,
    yaw: float,
    degrees: bool,
    mm: bool,
) -> HeadPose:
    """A 4x4 head pose from six scalars. Keyword-only; no flag defaults.

    See the module docstring for why both of those are load-bearing rather
    than style. The composition is Rz @ Ry @ Rx (extrinsic xyz, matching the
    decomposition rules 19.4 cites) with the translation in the last column.
    UNTESTED against any hardware; on the Reachy the SDK's own factory is
    injected instead.
    """
    if degrees:
        roll = math.radians(roll)
        pitch = math.radians(pitch)
        yaw = math.radians(yaw)
    if mm:
        x = x / 1000.0
        y = y / 1000.0
        z = z / 1000.0

    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)

    # Rz(yaw) @ Ry(pitch) @ Rx(roll), written out rather than multiplied so
    # there is no matrix type in a package that has no numpy.
    rows = (
        (cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr, float(x)),
        (sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr, float(y)),
        (-sp, cp * sr, cp * cr, float(z)),
        (0.0, 0.0, 0.0, 1.0),
    )
    return HeadPose(rows)


def max_abs_diff(a: Any, b: Any) -> float:
    """`max(abs(a - b))` over two 4x4s, without numpy.

    The source computed this as `float(np.max(np.abs(head - self._last_sent_head)))`
    with the comment that it "avoids the temporary array that
    `abs(head_diff).max()` creates" (`manager.py:846-848`). That reasoning is
    about numpy and does not survive the lift; the quantity does. Sixteen
    floats at 47 Hz is 752 subtractions a second, which is nothing, and it
    works against an `ndarray`, a `HeadPose` or a list of lists -- which is
    the point, because on the robot the matrix comes from the SDK and here
    it does not.
    """
    worst = 0.0
    for i in range(4):
        row_a, row_b = a[i], b[i]
        for j in range(4):
            d = abs(float(row_a[j]) - float(row_b[j]))
            if d > worst:
                worst = d
    return worst


def snapshot_head(head: Any) -> Any:
    """The retained copy, per rules 19.4's "a separate `.copy()`".

    `HeadPose.copy()` returns itself because it is immutable; an `ndarray`'s
    returns a real copy, which is what that rule is about -- retaining the
    array you handed to the SDK means `get_touch_snapshot`'s consumer aliases
    an object the SDK may hold.
    """
    copier = getattr(head, "copy", None)
    return copier() if callable(copier) else head


__all__ = [
    "HeadPose",
    "HeadPoseFactory",
    "RobotSink",
    "create_head_pose",
    "max_abs_diff",
    "snapshot_head",
]

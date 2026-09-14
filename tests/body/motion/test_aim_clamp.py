"""Task 38 D.8: the `look_at_image` clamp, and the SDK guard it works around.

`docs/rules/body-motion.md` section 9a. Measured on Ryan's robot on
2026-09-14: **22 `AssertionError`s out of `_on_face_tick` in six hours**
(04:01:02Z to 06:33:19Z), each one a tick in which the head did not follow
the face, each one swallowed by `camera_worker._tick_loop` as a generic tick
error.

EVERY ASSERTION HERE IS SEEN TO FAIL FIRST. The fake SDK below is
`reachy_mini` 1.10.0's guard copied character for character, message
included, so "the clamp is needed" is demonstrated by the dependency's own
code refusing the value rather than asserted about it.
"""

from __future__ import annotations

import pytest
from body.motion.aim import (
    EDGE_MARGIN_PX,
    NATIVE_H,
    NATIVE_W,
    AimSolver,
    clamp_aim,
    pixels_from_normalised,
)


class Sdk1_10_0:
    """`reachy_mini/reachy_mini.py:795-800`, as read on the Pi.

    Verbatim, including the message that says `[0, ...]` -- INCLUSIVE -- of a
    check that is exclusive, and including the `TODO` that says the bounds are
    wrong for this camera. Nothing here is paraphrased: a fake that "fixed"
    the message while copying the check would test the wrong dependency.
    """

    def __init__(self, resolution: tuple[int, int] = (NATIVE_W, NATIVE_H)) -> None:
        self.resolution = resolution
        self.calls: list[tuple[float, float]] = []

    def look_at_image(self, u, v, duration=0.0, perform_movement=False):
        # TODO this is false for the raspicam for now
        assert 0 < u < self.resolution[0], (
            f"u must be in [0, {self.resolution[0]}], got {u}."
        )
        assert 0 < v < self.resolution[1], (
            f"v must be in [0, {self.resolution[1]}], got {v}."
        )
        self.calls.append((u, v))
        return ("head_pose", u, v)


# ==========================================================================
# The seen-to-fail: the dependency refuses the value its own message allows
# ==========================================================================

@pytest.mark.parametrize("v", [0.0, float(NATIVE_H)])
def test_the_sdks_own_assertion_rejects_the_edge_its_message_allows(v) -> None:
    """The fault, reproduced. This is the failure the 22 journal lines are.

    Two separate things are asserted and the second is the interesting one:
    the call RAISES, and the message it raises with describes an interval
    that CONTAINS the value it just rejected. A reader who trusts the message
    goes looking for an out-of-range number and finds one in range -- the
    ping-pong docstring's fault family (rules section 17), in a dependency.
    """
    sdk = Sdk1_10_0()
    with pytest.raises(AssertionError) as excinfo:
        sdk.look_at_image(1152.0, v)
    message = str(excinfo.value)
    assert f"[0, {NATIVE_H}]" in message, (
        "the SDK's message claims an inclusive interval; if this stops being "
        "true the workaround below may no longer be needed -- check the SDK"
    )
    assert f"got {v}" in message
    assert sdk.calls == [], "nothing was solved: the head did not follow this tick"


def test_a_top_edge_face_is_exactly_the_value_the_sdk_refuses() -> None:
    """The two halves meet: the conversion PRODUCES the rejected value.

    `aim_y = -1.0` is the top edge of the tracker's normalised frame -- "a
    face whose aim point is on the top edge of the 2304x1296 sensor frame,
    someone close and tall". Through the native-pixel conversion that is
    `v = 0.0` exactly, which the assertion above refuses. The fault is not a
    rounding accident; it is the top row of the image.
    """
    u, v = pixels_from_normalised(0.0, -1.0, width=NATIVE_W, height=NATIVE_H)
    assert (u, v) == (NATIVE_W / 2.0, 0.0)
    with pytest.raises(AssertionError):
        Sdk1_10_0().look_at_image(u, v)


# ==========================================================================
# The clamp
# ==========================================================================

def test_the_clamp_is_the_open_interval_and_not_the_closed_one() -> None:
    """`min(max(u, 1.0), W - 1.0)`, both axes, both ends."""
    assert clamp_aim(0.0, 0.0, width=NATIVE_W, height=NATIVE_H) == (
        EDGE_MARGIN_PX, EDGE_MARGIN_PX, True,
    )
    assert clamp_aim(
        float(NATIVE_W), float(NATIVE_H), width=NATIVE_W, height=NATIVE_H
    ) == (NATIVE_W - EDGE_MARGIN_PX, NATIVE_H - EDGE_MARGIN_PX, True)


def test_an_interior_aim_point_is_untouched_and_not_counted() -> None:
    """A clamp that fired on every call would be a clamp nobody could read."""
    assert clamp_aim(1152.0, 648.0, width=NATIVE_W, height=NATIVE_H) == (
        1152.0, 648.0, False,
    )
    solver = AimSolver(Sdk1_10_0().look_at_image, width=NATIVE_W, height=NATIVE_H)
    solver.solve_pixels(1152.0, 648.0)
    assert solver.clamps.clamped == 0
    assert solver.clamps.last is None


@pytest.mark.parametrize("v", [0.0, float(NATIVE_H)])
def test_the_clamp_makes_the_frame_edge_solvable(v) -> None:
    """The fix: the same value, through the caller, now returns a pose."""
    sdk = Sdk1_10_0()
    solver = AimSolver(sdk.look_at_image, width=NATIVE_W, height=NATIVE_H)
    pose = solver.solve_pixels(1152.0, v)
    assert pose[0] == "head_pose"
    assert len(sdk.calls) == 1
    assert 0 < sdk.calls[0][1] < NATIVE_H
    assert solver.clamps.clamped == 1
    assert "2304x1296" in (solver.clamps.last or "")


def test_the_clamp_is_counted_because_the_old_app_dropped_it_silently() -> None:
    """22 top-edge ticks: all 22 follow the face, and all 22 are visible.

    The count is the point. The old app's version of this is a swallowed
    `AssertionError` in a generic handler -- "invisible in a chart and
    noticeable in a room". A clamp that fired silently would be the same
    fault with a better outcome.
    """
    sdk = Sdk1_10_0()
    solver = AimSolver(sdk.look_at_image, width=NATIVE_W, height=NATIVE_H)
    for _ in range(22):
        solver.solve_pixels(1152.0, 0.0)
    assert len(sdk.calls) == 22
    assert solver.clamps.clamped == 22
    assert solver.clamps.detail()["clamped"] == 22
    assert solver.clamps.detail()["last_clamp"] is not None


def test_the_normalised_route_clamps_too() -> None:
    """`solve_normalised` is the tracker's route and must not be the gap."""
    sdk = Sdk1_10_0()
    solver = AimSolver(sdk.look_at_image, width=NATIVE_W, height=NATIVE_H)
    solver.solve_normalised(0.0, -1.0)
    solver.solve_normalised(1.0, 1.0)
    assert len(sdk.calls) == 2
    assert solver.clamps.clamped == 2


# ==========================================================================
# The trap made impossible, not named
# ==========================================================================

def test_the_frame_size_cannot_be_defaulted() -> None:
    """A clamp against the wrong frame is a clamp that silently does nothing.

    2304 is comfortably inside 3840, so a default would turn this module into
    an expensive no-op on any other sensor mode. Seen to fail: both forms
    raise `TypeError` rather than guessing.
    """
    with pytest.raises(TypeError):
        AimSolver(Sdk1_10_0().look_at_image)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        clamp_aim(0.0, 0.0)  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        clamp_aim(0.0, 0.0, width=NATIVE_W)  # type: ignore[call-arg]


def test_the_solver_exposes_no_way_to_reach_the_sdk_unclamped() -> None:
    """The trap is a call that forgets. There is no such call to make.

    This is the D.1 pattern rather than a comment: every public name on the
    solver is enumerated and none of them is the raw callable, so the only
    route from this package to `look_at_image` is one that clamps.
    """
    sdk = Sdk1_10_0()
    solver = AimSolver(sdk.look_at_image, width=NATIVE_W, height=NATIVE_H)
    public = [n for n in dir(solver) if not n.startswith("_")]
    assert sorted(public) == ["clamps", "height", "solve_normalised", "solve_pixels", "width"]
    for name in public:
        assert getattr(solver, name) is not sdk.look_at_image
    # And the private slot is not a dict a caller can widen by accident.
    assert "__dict__" not in dir(solver)


def test_the_dependencys_assertion_is_not_widened_anywhere() -> None:
    """Rules 9a: "Do not 'fix' it by widening the assertion."

    The same shape D.1 used for the WAITING `0.8`: the guard may be QUOTED in
    the docstring that explains why it is wrong, and must not exist as code.
    Parsed rather than grepped, so the explanation and the executable form
    cannot be confused for each other -- there must be no `assert` statement
    and no reference to the SDK anywhere in the module's syntax tree.
    """
    import ast
    import pathlib

    from body.motion import aim as module

    tree = ast.parse(pathlib.Path(module.__file__).read_text(encoding="utf-8"))
    asserts = [n for n in ast.walk(tree) if isinstance(n, ast.Assert)]
    assert asserts == [], (
        "the clamp lives in the caller; reimplementing or relaxing the "
        "dependency's guard here is rules 9a's forbidden fix"
    )
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    names |= {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert "reachy_mini" not in names
    assert "media_manager" not in names

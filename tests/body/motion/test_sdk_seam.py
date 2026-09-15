"""`body.motion.sdk`: the one place that says `reachy_mini`, tested without it.

There is no SDK on gx10-1 and there never will be, so what can be tested here
is everything AROUND the import: that the failure is a named error and not a
traceback, that a mis-shaped callable is refused before it can become a dead
tick thread, and that `compare_pose_factories` -- the window's first check --
can actually report a difference when there is one. That last one matters
most: a comparison that always says "identical" is the third member of the
family this slice is hunting, a check that measures nothing.
"""

from __future__ import annotations

import math

import pytest
from body.motion import head as headmod
from body.motion import sdk

# ==========================================================================
# The import, and its failure
# ==========================================================================

def test_the_sdk_is_not_importable_here_and_that_is_a_named_error() -> None:
    """The gx10-1 path, which is the only path this box can run.

    `SdkUnavailable` and not `ImportError`, because `main()` catches exactly
    one type and must not swallow an ImportError raised from somewhere else.
    """
    with pytest.raises(sdk.SdkUnavailable) as caught:
        sdk.load_sdk()
    assert "reachy_mini" in str(caught.value)


def test_build_motion_seam_raises_the_same_named_error_and_builds_nothing() -> None:
    with pytest.raises(sdk.SdkUnavailable):
        sdk.build_motion_seam()


def test_the_pose_module_is_the_one_measured_on_the_robot() -> None:
    """`create_head_pose` is in `reachy_mini.utils`, NOT on the package root
    (measured in apps_venv 2026-09-15). Importing it from the root is an
    ImportError at window time, so the fact is pinned where it is used."""
    assert sdk.SDK_POSE_MODULE == "reachy_mini.utils"


# ==========================================================================
# The keyword check: seen to pass, and seen to fail
# ==========================================================================

def _good(*, x, y, z, roll, pitch, yaw, degrees, mm):
    return headmod.create_head_pose(
        x=x, y=y, z=z, roll=roll, pitch=pitch, yaw=yaw, degrees=degrees, mm=mm
    )


def _no_unit_flags(*, x, y, z, roll, pitch, yaw):
    """Trap 2's shape: the six geometry keywords and neither unit flag."""
    raise AssertionError("never called")


def test_the_keyword_check_passes_a_factory_with_all_eight() -> None:
    assert sdk.keyword_check(_good, sdk.POSE_KEYWORDS) == ((), "")


def test_the_keyword_check_is_seen_to_fail_on_a_factory_missing_the_flags() -> None:
    """Run once against input that must fail it. This is trap 2's callable:
    a factory with no `degrees`/`mm` would either raise on every tick or --
    if it took **kwargs -- silently use its own units."""
    missing, unchecked = sdk.keyword_check(_no_unit_flags, sdk.POSE_KEYWORDS)
    assert missing == ("degrees", "mm") and unchecked == ""
    with pytest.raises(sdk.SdkUnavailable) as caught:
        sdk._require_keywords(_no_unit_flags, sdk.POSE_KEYWORDS, "a factory")
    assert "degrees" in str(caught.value) and "mm" in str(caught.value)


def test_a_positional_only_parameter_does_not_count_as_a_keyword() -> None:
    """`create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)` is the neutral
    site's shape and the call this package refuses to make; a factory that
    only takes those positionally cannot serve the tick's call."""
    source = "def f(x, y, z, roll, pitch, yaw, /, *, degrees, mm): pass"
    namespace: dict = {}
    exec(source, namespace)  # noqa: S102 -- a signature fixture, nothing else
    missing, unchecked = sdk.keyword_check(namespace["f"], sdk.POSE_KEYWORDS)
    assert missing == ("x", "y", "z", "roll", "pitch", "yaw") and unchecked == ""


def test_kwargs_and_unreadable_signatures_report_unchecked_not_ok() -> None:
    """"Checked and fine" and "could not check" must not collapse into one --
    contract 3.10's `ok` vs `unknown`, at a smaller scale."""
    def takes_anything(**kwargs):
        pass

    missing, unchecked = sdk.keyword_check(takes_anything, sdk.POSE_KEYWORDS)
    assert missing == () and "kwargs" in unchecked
    # And an unchecked callable is WARNED about, never refused.
    sdk._require_keywords(takes_anything, sdk.POSE_KEYWORDS, "anything")


def test_the_sink_keywords_are_the_ones_the_sender_thread_passes() -> None:
    """Measured on the robot 2026-09-15:
    `ReachyMini.set_target(self, head=None, antennas=None, body_yaw=None)`,
    which is `head.RobotSink` exactly."""
    class Sink:
        def set_target(self, *, head, antennas, body_yaw) -> None:
            pass

    assert sdk.keyword_check(Sink.set_target, sdk.SINK_KEYWORDS) == ((), "")

    class Wrong:
        def set_target(self, *, head, antennas) -> None:
            pass

    missing, _ = sdk.keyword_check(Wrong.set_target, sdk.SINK_KEYWORDS)
    assert missing == ("body_yaw",)


# ==========================================================================
# The window's first check: it must be able to SEE a difference
# ==========================================================================

def _reversed_composition(*, x, y, z, roll, pitch, yaw, degrees, mm):
    """Rx @ Ry @ Rz instead of Rz @ Ry @ Rx: the same six numbers, the other
    order. A stand-in for "the SDK composes it the other way", which is
    exactly the possibility `head.create_head_pose` is UNTESTED against."""
    if degrees:
        roll, pitch, yaw = (math.radians(v) for v in (roll, pitch, yaw))
    if mm:
        x, y, z = x / 1000.0, y / 1000.0, z / 1000.0
    cr, sr = math.cos(roll), math.sin(roll)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cy, sy = math.cos(yaw), math.sin(yaw)
    rows = (
        (cp * cy, -cp * sy, sp, float(x)),
        (sr * sp * cy + cr * sy, -sr * sp * sy + cr * cy, -sr * cp, float(y)),
        (-cr * sp * cy + sr * sy, cr * sp * sy + sr * cy, cr * cp, float(z)),
        (0.0, 0.0, 0.0, 1.0),
    )
    return headmod.HeadPose(rows)


def test_the_comparison_says_identical_when_the_two_are_the_same_function() -> None:
    report = sdk.compare_pose_factories(sdk_factory=headmod.create_head_pose)
    assert report["verdict"] == "identical"
    assert report["worst_max_abs_diff"] == 0.0
    assert report["errors"] == 0
    assert all(row["same"] for row in report["rows"])
    assert all("sdk" not in row for row in report["rows"]), (
        "the matrices are printed only when they disagree"
    )


def test_the_comparison_is_seen_to_fail_on_the_other_composition_order() -> None:
    """The seen-to-fail run for the instrument itself.

    If this reported `identical`, `compare_pose_factories` would be a check
    that measures nothing and the window would 'verify' D.1's composition
    against anything at all.
    """
    report = sdk.compare_pose_factories(sdk_factory=_reversed_composition)
    assert report["verdict"] == "different"
    assert report["worst_max_abs_diff"] > 0.1
    disagreeing = [row for row in report["rows"] if not row["same"]]
    assert disagreeing, "at least one sample must separate the two orders"
    for row in disagreeing:
        assert len(row["sdk"]) == 4 and len(row["stdlib"]) == 4, (
            "a disagreement prints both matrices, so the window can read them"
        )


def test_the_single_axis_samples_are_the_control_and_agree_either_way() -> None:
    """Any composition order agrees on a one-axis rotation, so if ONLY those
    were in the sample set the comparison would pass against a wrong SDK.
    They are kept as the control; the three-axis ones do the work."""
    one_axis = tuple(
        s for s in sdk.POSE_SAMPLES
        if sum(1 for k in ("roll", "pitch", "yaw") if s[k]) <= 1
    )
    assert len(one_axis) == 4, one_axis
    control = sdk.compare_pose_factories(
        samples=one_axis, sdk_factory=_reversed_composition
    )
    assert control["verdict"] == "identical"
    three_axis = tuple(s for s in sdk.POSE_SAMPLES if s not in one_axis)
    assert len(three_axis) == 3, three_axis
    assert sdk.compare_pose_factories(
        samples=three_axis, sdk_factory=_reversed_composition
    )["verdict"] == "different"


def test_both_unit_readings_are_exercised_by_the_samples() -> None:
    """Trap 2 again: an agreement measured only at `degrees=False, mm=False`
    says nothing about the other reading, which is the one that is 57.3x and
    1000x out."""
    flags = {(s["degrees"], s["mm"]) for s in sdk.POSE_SAMPLES}
    assert (False, False) in flags and (True, True) in flags


def test_a_factory_that_raises_is_reported_not_propagated() -> None:
    """At 1 a.m. with the robot deaf, a traceback out of the comparison tells
    the window less than a report saying which sample broke and how."""
    def explodes(**kwargs):
        raise ValueError("no kinematics for you")

    report = sdk.compare_pose_factories(sdk_factory=explodes)
    assert report["verdict"] == "uncomparable"
    assert report["errors"] == len(sdk.POSE_SAMPLES)
    assert "no kinematics for you" in report["rows"][0]["error"]


def test_a_factory_returning_the_wrong_shape_is_reported_too() -> None:
    def too_small(**kwargs):
        return [[0.0, 0.0], [0.0, 0.0]]

    report = sdk.compare_pose_factories(sdk_factory=too_small)
    assert report["verdict"] == "uncomparable"
    assert "not comparable elementwise" in report["rows"][0]["error"]


def test_the_report_names_both_factories_so_it_can_be_read_cold() -> None:
    report = sdk.compare_pose_factories(sdk_factory=_reversed_composition)
    assert report["stdlib_factory"] == "body.motion.head.create_head_pose"
    assert report["sdk_factory"].endswith("_reversed_composition")


def test_qualified_name_reports_functions_classes_and_instances() -> None:
    """What `/status` prints under `motion_seam`, so it has to be right for
    the three shapes it will ever see."""
    class Sink:
        pass

    assert sdk.qualified_name(headmod.create_head_pose) == (
        "body.motion.head.create_head_pose"
    )
    assert sdk.qualified_name(Sink).endswith("Sink")
    assert sdk.qualified_name(type(Sink())).endswith("Sink")

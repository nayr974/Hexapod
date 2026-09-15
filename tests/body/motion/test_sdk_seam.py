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


# ===========================================================================
# The start assert (task 39 Part G item 1.3, task 40 Part B.2)
# ===========================================================================


class FakeSink:
    """A `ReachyMini` stand-in that records the calls, in order.

    Only the three methods the start assert reaches for, each by `getattr` --
    which is the point: the injected seam's Protocol has ONE method
    (`head.RobotSink.set_target`) and everything else on the real client is
    optional from this package's side, exactly as `close_robot_sink` treats
    `client.disconnect`.
    """

    def __init__(self, *, fail: str | None = None, missing: tuple = ()) -> None:
        self.calls: list[tuple] = []
        self._fail = fail
        for name in missing:
            setattr(self, name, None)

    def _maybe_fail(self, where: str) -> None:
        if self._fail == where:
            raise RuntimeError("Motor communication error! Check connections")

    def set_automatic_body_yaw(self, enabled):
        self._maybe_fail("set_automatic_body_yaw")
        self.calls.append(("set_automatic_body_yaw", enabled))

    def enable_motors(self):
        self._maybe_fail("enable_motors")
        self.calls.append(("enable_motors",))

    def goto_target(self, *, head, antennas, duration, body_yaw):
        self._maybe_fail("goto_target")
        self.calls.append(("goto_target", antennas, duration, body_yaw))

    def set_target(self, *, head, antennas, body_yaw):
        self.calls.append(("set_target",))


def _missing(name):
    sink = FakeSink()
    setattr(sink, name, None)
    return sink


def test_the_automatic_body_yaw_flag_is_ASSERTED_and_not_inherited() -> None:
    """The eyes' rule pointed at the kinematics. The SDK's constructor default
    is also True, so this changes nothing on a fresh client -- and that is
    exactly why it must be said out loud: results 39 records as UNREAD whether
    the flag is enabled on the RUNNING daemon, and a constructor default is
    not evidence about a live instance."""
    sink = FakeSink()
    record = sdk.assert_automatic_body_yaw(sink)
    assert sink.calls == [("set_automatic_body_yaw", True)]
    assert record == {"requested": True, "asserted": True, "error": None}


def test_the_flag_records_what_HAPPENED_and_not_what_was_asked() -> None:
    """Three readings, and a window needs all three apart: never asserted,
    asserted, and asked-for-but-refused."""
    absent = sdk.assert_automatic_body_yaw(object())
    assert absent["asserted"] is False and "no set_automatic_body_yaw" in absent["error"]

    raised = sdk.assert_automatic_body_yaw(FakeSink(fail="set_automatic_body_yaw"))
    assert raised["requested"] is True
    assert raised["asserted"] is False
    assert "RuntimeError" in raised["error"]


def test_the_start_pose_is_the_old_apps_sequence_in_the_old_apps_units() -> None:
    """`RRRobot robot/src/rrrobot/main.py:814-829`: enable, then a neutral
    `goto_target` with antennas LEVEL, body yaw ZERO and duration 2.0. The
    antennas go as a LIST, which is the form rules 19.4 records for the init
    path (the tick's is a 2-tuple, and both reach the SDK in one process)."""
    sink = FakeSink()
    slept: list[float] = []
    record = sdk.assert_start_pose(
        sink, sleep=slept.append, monotonic=lambda: 0.0
    )
    assert sink.calls == [("enable_motors",), ("goto_target", [0.0, 0.0], 2.0, 0.0)]
    assert record["enabled_motors"] is True and record["goto"] is True
    assert record["errors"] == []
    assert slept == [2.0], "the goto must be given its duration to arrive"


def test_the_settle_is_charged_once_even_if_goto_blocks_for_its_duration() -> None:
    """Whether `goto_target` blocks is not knowable from this box, so the wait
    is what is LEFT of the duration rather than another whole one on top."""
    sink = FakeSink()
    ticks = iter([0.0, 2.0])
    slept: list[float] = []
    record = sdk.assert_start_pose(
        sink, sleep=slept.append, monotonic=lambda: next(ticks)
    )
    assert slept == [] and record["settled_s"] == 0.0


def test_a_zero_settle_SAYS_WHICH_ZERO_IT_IS() -> None:
    """`settled_s: 0.0` has two readings and the robot produced one of them.

    Read from `/status` on 2026-09-15: `goto_s 2.0, settled_s 0.0`. True, and
    unreadable -- "the settle was cut short when the bound fired" and "there
    was nothing left of the duration to wait" are different facts about the
    robot's neck and they were the same two characters. `goto_call_s` is the
    measurement that separates them and `settle` is the sentence.
    """
    # The robot's case: the CALL itself consumed the whole duration.
    blocked = sdk.assert_start_pose(
        FakeSink(), sleep=lambda s: None, monotonic=iter([0.0, 2.0]).__next__
    )
    assert blocked["goto_call_s"] == 2.0
    assert blocked["settled_s"] == 0.0
    assert "not waited, and not skipped" in blocked["settle"]
    assert "nothing left of it to settle" in blocked["settle"]

    # The other case: the call returned at once and the settle was waited.
    slept: list[float] = []
    quick = sdk.assert_start_pose(
        FakeSink(), sleep=slept.append, monotonic=iter([0.0, 0.5]).__next__
    )
    assert slept == [1.5]
    assert quick["goto_call_s"] == 0.5 and quick["settled_s"] == 1.5
    assert quick["settle"].startswith("waited 1.5s")


def test_a_pose_that_never_reached_a_goto_has_no_settle_reading_at_all() -> None:
    """`None`, not zero: a sink with no `goto_target` commanded nothing, so
    there is no settle to report either way."""
    record = sdk.assert_start_pose(object(), sleep=lambda s: None)
    assert record["goto"] is False
    assert record["goto_call_s"] is None and record["settle"] is None


def test_a_raising_enable_motors_is_a_FIELD_and_not_an_exception() -> None:
    """THE fault of the night, and the reason every call is guarded
    separately. The daemon's own `stop_current_app` has `enable_motors()`
    outside its try/except; a transient "Motor communication error!"
    propagated out of it before `current_app` was cleared, and the daemon
    deadlocked itself into a state no API call could recover (results 39,
    "F.1, first attempt"). The motor bus really does glitch."""
    sink = FakeSink(fail="enable_motors")
    record = sdk.assert_start_pose(sink, sleep=lambda s: None, monotonic=lambda: 0.0)
    assert record["enabled_motors"] is False
    assert any("enable_motors: RuntimeError" in e for e in record["errors"])
    # AND THE POSE IS STILL COMMANDED. A body whose motors were already on
    # from the last app is the common case, and refusing to command it
    # because one status call failed is the fault this test names.
    assert record["goto"] is True
    assert ("goto_target", [0.0, 0.0], 2.0, 0.0) in sink.calls


def test_a_raising_goto_is_a_field_too_and_nothing_propagates() -> None:
    record = sdk.assert_start_pose(
        FakeSink(fail="goto_target"), sleep=lambda s: None, monotonic=lambda: 0.0
    )
    assert record["goto"] is False
    assert any("goto_target: RuntimeError" in e for e in record["errors"])


def test_a_sink_that_has_neither_method_says_so_rather_than_raising() -> None:
    """A stand-in stays a stand-in: everything past `set_target` is optional
    from this package's side and its absence is a reason, not a crash."""
    record = sdk.assert_start_pose(object(), sleep=lambda s: None)
    assert record["enabled_motors"] is False and record["goto"] is False
    assert len(record["errors"]) == 2


def test_the_neutral_pose_is_the_one_case_the_standin_factory_is_exact() -> None:
    """Every argument is zero, so every composition order agrees -- which is
    rules 19.4's point read the other way: the old app's two `degrees=True`
    neutral calls "are harmless only because every argument is zero"."""
    seen = {}

    def factory(**kwargs):
        seen.update(kwargs)
        return headmod.create_head_pose(**kwargs)

    sdk.assert_start_pose(
        FakeSink(), pose_factory=factory, sleep=lambda s: None, monotonic=lambda: 0.0
    )
    assert seen == {
        "x": 0.0, "y": 0.0, "z": 0.0,
        "roll": 0.0, "pitch": 0.0, "yaw": 0.0,
        "degrees": True, "mm": True,
    }
    stdlib = headmod.create_head_pose(**seen)
    assert math.isclose(headmod.max_abs_diff(stdlib, headmod.create_head_pose(
        x=0.0, y=0.0, z=0.0, roll=0.0, pitch=0.0, yaw=0.0, degrees=False, mm=False,
    )), 0.0, abs_tol=1e-12), "zero is zero in either unit reading"

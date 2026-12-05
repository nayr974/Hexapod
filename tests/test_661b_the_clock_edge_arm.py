"""BRIEF 661b (D): the test-clock EDGE arm, by the plugin route.

`tools/pytest_clock_shift.py` with `PYTEST_CLOCK_EDGE` set collects at +N days,
then at `pytest_collection_finish` moves "now" to one second before the next
04:00 local, so the run steps across the robot-day's turnover between a file's
import and its tests. `make test-clock-edge` runs it over the files
`--edge-select` finds, and `make test-clock` runs that after its three offsets.

THE ARM'S PROOF is the pre-fix `tests/rules/test_535_timers.py` (module-level
`T0`), vendored from git as `tests/fixtures/clock_edge/timers_535_before_71f832ad.py.txt`
(blob f947533d, the parent of 71f832ad and of cbc675f6). It is green on the real
clock and green at a plain +30 days, and RED under the edge arm; today's file is
green under it. Two of its tests fail on today's code for a later reason (677:
a cancel or change he did not ask for this turn is refused), so they are
deselected by name, which says nothing about the clock either way.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import os
import pathlib
import subprocess
import sys
from zoneinfo import ZoneInfo

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
PREFIX = REPO / "tests" / "fixtures" / "clock_edge" / "timers_535_before_71f832ad.py.txt"
PREFIX_BLOB = "f947533da6f03ce9649443b973b09995dae98cba"
#: 677 (c240b661), not the clock: each asserts a cancel/change without his ask.
LATER_REDS = ("test_a_CANCELLED_timer_never_fires_and_its_row_remains",
              "test_the_tool_VALIDATES_a_timer_and_LIST_says_how_long_is_left")


def _shift():
    spec = importlib.util.spec_from_file_location("pytest_clock_shift_661b",
                                                  TOOLS / "pytest_clock_shift.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SHIFT = _shift()


def test_the_edge_is_the_robot_days_own_turnover():
    from brain.store import BOUNDARY_HOUR
    from mind.common import DEFAULT_TZ

    assert SHIFT.EDGE_TZ == DEFAULT_TZ == "America/Vancouver"
    assert SHIFT.EDGE_HOUR == BOUNDARY_HOUR == 4
    assert SHIFT.EDGE_BEFORE_S == 1.0


@pytest.mark.parametrize("local,expect", [
    ((2027, 1, 10, 11, 21), (2027, 1, 11)),      # after 04:00: the next day's
    ((2027, 1, 10, 2, 0), (2027, 1, 10)),        # before 04:00: today's
    ((2027, 3, 13, 23, 0), (2027, 3, 14)),       # the spring-forward night
    ((2027, 11, 6, 23, 0), (2027, 11, 7)),       # the fall-back night
])
def test_the_target_is_one_second_before_the_next_0400_local(local, expect):
    zone = ZoneInfo("America/Vancouver")
    at = dt.datetime(*local, tzinfo=zone).timestamp()
    target = SHIFT.edge_target(at)
    landed = dt.datetime.fromtimestamp(target, zone)
    assert (landed.year, landed.month, landed.day) == expect
    assert (landed.hour, landed.minute, landed.second) == (3, 59, 59)
    assert target > at
    after = dt.datetime.fromtimestamp(target + 1, zone)
    assert (after.hour, after.minute, after.second) == (4, 0, 0)


def test_the_selection_is_resolved_when_the_arm_runs(tmp_path):
    root = tmp_path / "tests"
    root.mkdir()
    (root / "test_a.py").write_text("from brain.store import service_day\n")
    (root / "test_b.py").write_text("x = 1\n")
    (root / "test_c.py").write_text("def _day():\n    return timedelta(hours=4)\n")
    (root / "helper.py").write_text("service_day\n")
    assert SHIFT.edge_select(["tests/"], repo=tmp_path) == ["tests/test_a.py", "tests/test_c.py"]
    #: and the real tree's includes the file the arm was built for
    picked = SHIFT.edge_select()
    assert "tests/rules/test_535_timers.py" in picked and len(picked) >= 30, len(picked)
    assert all(p.startswith("tests/") and p.endswith(".py") for p in picked)


def test_make_test_clock_runs_the_edge_arm_after_its_offsets():
    make = (REPO / "Makefile").read_text(encoding="utf-8")
    clock = make.split("\ntest-clock:", 1)[1].split("\n\n", 1)[0]
    #: 776: the four arms run AT ONCE from `tools/clock_arms.py`, the edge arm
    #: among them unless `--only` narrows it, which the recipe never passes.
    assert "tools/clock_arms.py" in clock and "--only" not in clock, clock
    arms = (REPO / "tools" / "clock_arms.py").read_text(encoding="utf-8")
    #: 804: the default set is every arm, the night arm among them
    assert 'ARM_NAMES = (*OFFSETS, "edge", "night")' in arms
    assert "else set(ARM_NAMES)" in arms
    assert 'env["PYTEST_CLOCK_EDGE"] = "1"' in arms and 'EDGE_DAYS = "30"' in arms
    edge = make.split("\ntest-clock-edge:", 1)[1].split("\n\n", 1)[0]
    assert "--edge-select $(CLOCK_TESTS)" in edge
    assert "PYTEST_CLOCK_SHIFT_DAYS=30 PYTEST_CLOCK_EDGE=1" in edge
    assert "^clock-edge: collected" in edge


def _run(tmp_path, files, *, days=None, edge=False, deselect=()):
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTEST_CLOCK_SHIFT_DAYS", "PYTEST_CLOCK_EDGE", "PYTEST_ADDOPTS")}
    env["PYTHONPATH"] = os.pathsep.join([str(REPO), str(TOOLS), env.get("PYTHONPATH", "")])
    if days is not None:
        env["PYTEST_CLOCK_SHIFT_DAYS"] = str(days)
    if edge:
        env["PYTEST_CLOCK_EDGE"] = "1"
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:warnings",
            "-p", "pytest_clock_shift", "--rootdir", str(REPO), "-c", str(REPO / "pyproject.toml"),
            "--tb=line"]
    if deselect:
        #: by name: a file outside the rootdir has no path in its node ids
        args += ["-k", "not (" + " or ".join(deselect) + ")"]
    return subprocess.run(args + [str(f) for f in files], cwd=REPO, env=env,
                          capture_output=True, text=True, timeout=300)


@pytest.fixture
def prefix(tmp_path):
    """The pre-fix file, after a file that holds the run one and a half seconds:
    in the arm the pre-fix file is one of dozens, so its tests run well after
    the first second; here the pad stands in for the files before it."""
    got = subprocess.run(["git", "hash-object", str(PREFIX)], capture_output=True, text=True)
    if got.returncode == 0:
        assert got.stdout.strip() == PREFIX_BLOB, "the vendored pre-fix file is not f947533d"
    pad = tmp_path / "test_000_pad.py"
    pad.write_text("import time\n\n\ndef test_pad():\n    time.sleep(1.5)\n")
    target = tmp_path / "test_535_before_71f832ad.py"
    target.write_text(PREFIX.read_text(encoding="utf-8"))
    return [pad, target]


def test_the_edge_arm_is_RED_on_the_pre_fix_timers_and_nothing_else_is(tmp_path, prefix):
    real = _run(tmp_path, prefix, deselect=LATER_REDS)
    assert real.returncode == 0, "the pre-fix file is not green on the real clock:\n" + real.stdout
    plain = _run(tmp_path, prefix, days=30, deselect=LATER_REDS)
    assert plain.returncode == 0, "a plain +30 days already finds it:\n" + plain.stdout
    edge = _run(tmp_path, prefix, days=30, edge=True, deselect=LATER_REDS)
    assert "clock-edge: collected at +30 day(s)" in edge.stdout, edge.stdout
    assert edge.returncode == 1, "the edge arm did not go red on module-level T0:\n" + edge.stdout
    #: the test 71f832ad pinned: T0's day and the run's day differ by one
    assert "FAILED ::test_an_absolute_timer_takes_his_time_of_day" in edge.stdout, edge.stdout
    assert "1 failed" in edge.stdout, edge.stdout


def test_the_edge_arm_is_green_on_the_fixed_timers(tmp_path):
    pad = tmp_path / "test_000_pad.py"
    pad.write_text("import time\n\n\ndef test_pad():\n    time.sleep(1.5)\n")
    fixed = _run(tmp_path, [pad, REPO / "tests" / "rules" / "test_535_timers.py"],
                 days=30, edge=True)
    assert "clock-edge: collected at +30 day(s)" in fixed.stdout, fixed.stdout
    assert fixed.returncode == 0, fixed.stdout

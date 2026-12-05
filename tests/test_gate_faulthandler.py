"""Planning, after the three exit-139s of 12-03: every pytest the gates start
runs with PYTHONFAULTHANDLER=1, so a SIGSEGV prints the Python stack of every
thread instead of a bare 139. One owner: `tools/test_shards.py`'s `GATE_ENV`,
applied to each shard (and its collection) and to each clock arm, and the
Makefile's `export` for the recipes that call pytest themselves.

Each run below starts from an environment WITHOUT the name, so a pass means
the tool put it there, not the caller.

BRIEF 813b: each nested run is its own tiny target (two files, three tests)
and is PART of the run that started it, so it says so (`ALLOW_ENV`) instead of
waiting on the box. Before 813b it read the real process table and waited, up
to `DEFAULT_WAIT_S` (600 s), for every pytest outside its own tree to end: a
run beside the suite (the 20x loops, a land) held it past `CEILING_S` and two
of these went red as `TimeoutExpired` inside a 12-shard run."""
from __future__ import annotations

import os
import pathlib
import shlex
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SHARDS = REPO / "tools" / "test_shards.py"
ARMS = REPO / "tools" / "clock_arms.py"
PYTEST = f"{shlex.quote(sys.executable)} -m pytest"
#: a hang guard on a three-test run that never waits on the box, not an order
CEILING_S = 120
#: tools/test_shards.py's names (the 776 tests use the same literals)
ALLOW_ENV = "TEST_SHARDS_ALLOW_CONCURRENT"
PS_ENV = "TEST_SHARDS_PS"
WAIT_ENV = "TEST_SHARDS_WAIT_S"

_PROBE = ("import faulthandler, os\n\n"
          "def test_the_fault_handler_is_on():\n"
          "    assert os.environ.get('PYTHONFAULTHANDLER') == '1'\n"
          "    assert faulthandler.is_enabled()\n\n"
          "def test_x():\n    pass\n")


def _tree(root: pathlib.Path) -> pathlib.Path:
    root.mkdir(parents=True)
    (root / "pytest.ini").write_text("[pytest]\naddopts = -p no:cacheprovider\n")
    (root / "test_fh.py").write_text(_PROBE)
    (root / "test_other.py").write_text("def test_y():\n    pass\n")
    return root


def _env() -> dict:
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("PYTHONFAULTHANDLER", None)
    #: the nested run is part of the run this test is in, never a second one
    env[ALLOW_ENV] = "813b: a nested run inside tests/test_gate_faulthandler.py"
    return env


@pytest.mark.parametrize("shards", ["1", "2"])
def test_a_shard_runs_with_the_fault_handler(tmp_path, shards):
    tree = _tree(tmp_path / "tree")
    got = subprocess.run(
        [sys.executable, str(SHARDS), "--pytest", PYTEST, "--cwd", str(tree),
         "--shards", shards, "--", "-q"],
        capture_output=True, text=True, env=_env(), timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert "test-shards: OK" in out, out


@pytest.mark.parametrize("shards", ["1", "2"])
def test_a_clock_arm_runs_with_the_fault_handler(tmp_path, shards):
    tree = _tree(tmp_path / "tree")
    got = subprocess.run(
        [sys.executable, str(ARMS), "--pytest", PYTEST, "--cwd", str(tree),
         "--log", str(tmp_path / "clock"), "--shards", shards,
         "test_fh.py", "test_other.py"],
        capture_output=True, text=True, env=_env(), timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert got.returncode == 0, out + "".join(
        p.read_text() for p in tmp_path.glob("clock.*.log"))


def test_the_makefile_exports_it_to_every_recipe():
    got = subprocess.run(
        ["make", "--no-print-directory", "-s", "-C", str(REPO),
         "--eval=print-fh:;@echo \"[$$PYTHONFAULTHANDLER]\"", "print-fh"],
        capture_output=True, text=True, env=_env(), timeout=60)
    assert got.stdout.strip() == "[1]", got.stdout + got.stderr


#: BRIEF 813b: a box with another pytest on it, faked (776's table shape): this
#: process (100) under its own pytest (80), and a pytest outside that tree (500).
_PY = sys.executable
_BUSY = {"self": 100, "procs": [
    [1, 0, ["/sbin/init"]], [50, 1, ["/bin/bash"]],
    [80, 50, [_PY, "-m", "pytest", "tests/"]],
    [100, 80, ["python3", "tools/test_shards.py"]],
    [500, 1, [_PY, "/home/ryan/repos/Hexapod/.venv/bin/pytest", "tests/x.py"]]]}


@pytest.mark.parametrize("tool", ["shards", "arms"])
def test_a_nested_run_is_not_held_by_another_run_on_the_box(tmp_path, tool):
    """The two reds of 813b, made deterministic: another pytest on the box and
    NO wait allowed (`WAIT_ENV`=0, so a run that would wait is refused, exit 4,
    at once). The nested run goes on, because it is part of this run."""
    import json
    tree = _tree(tmp_path / "tree")
    table = tmp_path / "ps.json"
    table.write_text(json.dumps(_BUSY))
    env = _env() | {PS_ENV: str(table), WAIT_ENV: "0"}
    if tool == "shards":
        argv = [sys.executable, str(SHARDS), "--pytest", PYTEST, "--cwd", str(tree),
                "--shards", "2", "--", "-q"]
    else:
        argv = [sys.executable, str(ARMS), "--pytest", PYTEST, "--cwd", str(tree),
                "--log", str(tmp_path / "clock"), "--shards", "2",
                "test_fh.py", "test_other.py"]
    got = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert "REFUSED" not in out, out
    assert got.returncode == 0, out
    assert "pid 500" in out, "the other run was seen, and named, not missed: " + out

"""Planning, after the three exit-139s of 12-03: every pytest the gates start
runs with PYTHONFAULTHANDLER=1, so a SIGSEGV prints the Python stack of every
thread instead of a bare 139. One owner: `tools/test_shards.py`'s `GATE_ENV`,
applied to each shard (and its collection) and to each clock arm, and the
Makefile's `export` for the recipes that call pytest themselves.

Each run below starts from an environment WITHOUT the name, so a pass means
the tool put it there, not the caller."""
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
CEILING_S = 120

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

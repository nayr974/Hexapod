"""Brief 776: the gates run in parallel.

`tools/test_shards.py` splits the collected test FILES into N shards and runs
N pytest processes at once; `tools/clock_arms.py` runs `make test-clock`'s
three offsets and the edge arm at once. Every arm here drives the real driver
over a PLANTED test tree under `tmp_path` (its own `pytest.ini`, so the real
`tests/conftest.py` is not in it) with this interpreter's pytest, so nothing
here runs the real suite inside the suite.

The four properties the brief names, each driven to its failure:

  * a DROPPED shard fails the count (a truncated run also exits 0);
  * two shards NEVER share a basetemp (or a TMPDIR);
  * a red in ANY shard is the gate's red, with the test named;
  * a red in ANY clock arm is the gate's red, with the test named.
"""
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

#: Every planted test writes where its basetemp and its TMPDIR were, keyed by
#: its own file, so the arm can read which shard saw which room.
_RECORDER = '''
import os, pathlib, tempfile

def _record(tmp_path_factory, name):
    out = pathlib.Path(os.environ["SHARD_RECORD_DIR"])
    (out / name).write_text(
        f"{tmp_path_factory.getbasetemp()}\\n{tempfile.gettempdir()}\\n")
'''


def _plant(root: pathlib.Path, files: dict[str, str]) -> pathlib.Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "pytest.ini").write_text("[pytest]\naddopts = -p no:cacheprovider\n")
    for name, body in files.items():
        (root / name).write_text(body)
    return root


def _plain_tree(root: pathlib.Path, n_files: int = 6, red: str | None = None):
    files = {}
    for i in range(n_files):
        name = f"test_f{i}.py"
        body = _RECORDER + "".join(
            f"\ndef test_{j}(tmp_path_factory):\n"
            f"    _record(tmp_path_factory, {name!r})\n" for j in range(3))
        if name == red:
            body += "\ndef test_the_planted_red():\n    assert 1 == 2, 'planted'\n"
        files[name] = body
    return _plant(root, files)


def _shards(tree, *args, extra_env=None, opts=("-q",)):
    env = {**os.environ, **(extra_env or {})}
    env.pop("PYTEST_ADDOPTS", None)
    return subprocess.run(
        [sys.executable, str(SHARDS), "--pytest", PYTEST, "--cwd", str(tree),
         *args, "--", *opts],
        capture_output=True, text=True, env=env, timeout=CEILING_S)


def test_776_A_GREEN_SHARDED_RUN_SUMS_TO_THE_COLLECTED_COUNT(tmp_path):
    """The control for the three reds below: same tree, every shard run."""
    rec = tmp_path / "rec"
    rec.mkdir()
    tree = _plain_tree(tmp_path / "tree")
    got = _shards(tree, "--shards", "3", extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    assert "test-shards: OK" in out, out
    assert "18 collected, 18 run over 3 shard(s)" in out, out


def test_776_A_DROPPED_SHARD_FAILS_THE_COUNT(tmp_path):
    """**A TRUNCATED RUN ALSO EXITS 0.** Shard 2 is never launched (the fault
    injection), every shard that did run is green, and the gate is RED on the
    count -- the sum of what the shards ran is short of the collection."""
    rec = tmp_path / "rec"
    rec.mkdir()
    tree = _plain_tree(tmp_path / "tree")
    got = _shards(tree, "--shards", "3", "--drop-shard", "2",
                  extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout + got.stderr
    assert got.returncode != 0, out
    assert "COUNT MISMATCH" in out, out
    assert "shard 2" in out, out
    assert "test-shards: OK" not in out, out


def test_776_TWO_SHARDS_NEVER_SHARE_A_BASETEMP(tmp_path):
    """Each shard is its own pytest process with its own `--basetemp` and its
    own TMPDIR: pytest's default basetemp root is per USER, and N sessions
    rotating `pytest-of-<user>/pytest-N` at once remove each other's trees."""
    rec = tmp_path / "rec"
    rec.mkdir()
    tree = _plain_tree(tmp_path / "tree", n_files=8)
    got = _shards(tree, "--shards", "4", extra_env={"SHARD_RECORD_DIR": str(rec)})
    assert got.returncode == 0, got.stdout + got.stderr
    seen = [p.read_text().splitlines() for p in sorted(rec.iterdir())]
    assert len(seen) == 8, seen
    basetemps = {pathlib.Path(b) for b, _ in seen}
    tmpdirs = {pathlib.Path(t) for _, t in seen}
    assert len(basetemps) == 4, f"4 shards, {len(basetemps)} basetemp(s): {basetemps}"
    assert len(tmpdirs) == 4, f"4 shards, {len(tmpdirs)} TMPDIR(s): {tmpdirs}"
    #: the ROOT pytest prunes to its newest three is the basetemp's parent
    #: (`pytest-of-<user>` by default): shared roots are shared rooms.
    assert len({b.parent for b in basetemps}) == 4, basetemps
    for a in basetemps | tmpdirs:
        for b in basetemps | tmpdirs:
            assert a == b or not (a.is_relative_to(b) or b.is_relative_to(a)), (a, b)


def test_776_A_RED_IN_ANY_SHARD_IS_THE_GATES_RED_WITH_THE_TEST_NAMED(tmp_path):
    """`-rs` (what `make test` passes) prints NO `FAILED` line, so the driver
    names the red itself, anchored, once."""
    rec = tmp_path / "rec"
    rec.mkdir()
    tree = _plain_tree(tmp_path / "tree", red="test_f4.py")
    got = _shards(tree, "--shards", "3", extra_env={"SHARD_RECORD_DIR": str(rec)},
                  opts=("-q", "-rs"))
    out = got.stdout + got.stderr
    assert got.returncode != 0, out
    named = [ln for ln in out.splitlines()
             if ln.startswith("FAILED test_f4.py::test_the_planted_red")]
    assert len(named) == 1, out
    assert "test-shards: RED" in out, out


def _calendar_tree(root, red_days: str | None):
    body = ("import os\n\ndef test_fine():\n    pass\n\n"
            "def test_a_literal_the_clock_walks_past():\n"
            f"    assert os.environ.get('PYTEST_CLOCK_SHIFT_DAYS') != {red_days!r}\n")
    return _plant(root, {"test_cal.py": body, "test_other.py": "def test_x():\n    pass\n"})


def _arms(tree, log, shards="1"):
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    return subprocess.run(
        [sys.executable, str(ARMS), "--pytest", PYTEST, "--cwd", str(tree),
         "--log", str(log), "--shards", shards, "test_cal.py", "test_other.py"],
        capture_output=True, text=True, env=env, timeout=CEILING_S)


@pytest.mark.parametrize("shards", ["1", "2"])
def test_776_A_GREEN_CLOCK_SWEEP_IS_GREEN(tmp_path, shards):
    tree = _calendar_tree(tmp_path / "tree", red_days=None)
    got = _arms(tree, tmp_path / "clock", shards)
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    for arm in ("+30 days", "+180 days", "+400 days", "edge"):
        assert arm in out, out


@pytest.mark.parametrize("shards", ["1", "2"])
@pytest.mark.parametrize("days", ["30", "400"])
def test_776_A_RED_IN_ANY_CLOCK_ARM_IS_THE_GATES_RED_WITH_THE_TEST_NAMED(tmp_path, days, shards):
    tree = _calendar_tree(tmp_path / "tree", red_days=days)
    got = _arms(tree, tmp_path / "clock", shards)
    out = got.stdout + got.stderr
    assert got.returncode != 0, out
    assert "test_cal.py::test_a_literal_the_clock_walks_past" in out, out
    assert f"clock arm +{days} RED" in out, out
    assert "test-clock: read the lines above" in out, out


def test_776_A_SHARDED_ARM_HANDED_A_PATH_OUTSIDE_ITS_ROOTDIR_STILL_RUNS_IT(tmp_path):
    """Found by the first whole-tree sharded clock sweep: `test_348_...` hands
    `make test-clock` an ABSOLUTE path outside the repo; the shards were handed
    the nodeid's rootdir-relative name, collected nothing (pytest exit 4), and
    the arm read that as GREEN -- the driver's own red (exit 1) looked like the
    artefacts' expected exit 1. Both are fixed: shards get the real path, and a
    driver PROBLEM exits 3, which no clock arm reads as a test outcome."""
    tree = _calendar_tree(tmp_path / "tree", red_days="30")
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    got = subprocess.run(
        [sys.executable, str(ARMS), "--pytest", PYTEST, "--cwd", str(tmp_path),
         "--log", str(tmp_path / "clock"), "--shards", "2", "--only", "30",
         str(tree / "test_cal.py")],
        capture_output=True, text=True, env=env, timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert got.returncode != 0, out
    assert "test_a_literal_the_clock_walks_past" in out, out
    assert "clock arm +30 RED" in out, out


def test_776_A_DRIVER_PROBLEM_IS_EXIT_3_NOT_A_TEST_RED(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    tree = _plain_tree(tmp_path / "tree")
    got = _shards(tree, "--shards", "3", "--drop-shard", "1",
                  extra_env={"SHARD_RECORD_DIR": str(rec)})
    assert got.returncode == 3, got.stdout + got.stderr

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


MEMINFO_ENV = "TEST_SHARDS_MEMINFO"
GIB_KB = 1024 * 1024


def _meminfo(path: pathlib.Path, avail_gib: float) -> pathlib.Path:
    """A /proc/meminfo with the one line the drivers read, plus its neighbours."""
    path.write_text(f"MemTotal:       {int(121.6 * GIB_KB)} kB\n"
                    f"MemFree:        {int(avail_gib * GIB_KB / 2)} kB\n"
                    f"MemAvailable:   {int(avail_gib * GIB_KB)} kB\n")
    return path


@pytest.fixture(autouse=True)
def _plenty_of_memory(tmp_path, monkeypatch):
    """Every arm runs against a FAKED meminfo (64 GiB unless the arm says
    otherwise), so no arm's shard count depends on what the box is doing."""
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "meminfo-plenty", 64.0)))
    #: the 8 GiB margin these arms' figures are computed with is gx10-1's, named
    #: through the host seam so they read the same on every box.
    monkeypatch.setenv("TEST_SHARDS_HOST", "gx10-1")
    #: and a FAKED process table, a quiet box: no arm here reads the real one
    #: (776's FULL on gx10-1 went red when one did, beside the gate's own arms).
    monkeypatch.delenv("TEST_SHARDS_ALLOW_CONCURRENT", raising=False)
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "ps-quiet", [])))


#: The faked table's fixed part: a session shell, the pytest running the arm (80),
#: and "this" process (100) under it. `extra` rows are what the arm adds.
PY = "/home/ryan/repos/Hexapod/.venv/bin/python"
_BASE_ROWS = [[1, 0, ["/sbin/init"]], [50, 1, ["/bin/bash"]],
              [80, 50, [PY, "-m", "pytest", "tests/"]],
              [100, 80, ["python3", "tools/test_shards.py"]]]
FOREIGN_PID = 500
FOREIGN_ROW = [FOREIGN_PID, 1, [PY, "/home/ryan/repos/Hexapod/.venv/bin/pytest", "tests/x.py"]]


def _ps_table(path: pathlib.Path, extra, self_pid: int = 100, base=None) -> pathlib.Path:
    import json
    rows = (_BASE_ROWS if base is None else base) + list(extra)
    path.write_text(json.dumps({"self": self_pid, "procs": rows}))
    return path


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


# ====================================================== THE MEMORY CAP (776, gx10-1)
#: gx10-1 had ~18.5 GiB of 121.6 GiB available with Tier A up, and three pytest
#: SIGSEGVs came with several pytests at once at ~16 GiB free. So the shard count
#: is taken from MemAvailable at start, never a box-blind 12.

def _load_shards():
    import importlib.util
    spec = importlib.util.spec_from_file_location("test_shards_under_test", SHARDS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_776_THE_SHARD_COUNT_IS_COMPUTED_FROM_A_FAKED_MEMINFO(tmp_path, monkeypatch):
    mod = _load_shards()
    for gib, want in ((18.5, 7), (49.6, 12), (12.3, 3), (9.39, 1), (4.0, 1)):
        monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / f"m{gib}", gib)))
        assert mod.memory_cap().n == want, (gib, mod.memory_cap())
    #: and the driver, with no --shards, runs that many, saying why on its FIRST line
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "m12", 12.3)))
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"), extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    want = "shards: 3 (MemAvailable 12.3 GiB, margin 8.0 (gx10-1), per shard 1.4)"
    assert out.splitlines()[0] == want, out
    assert "3 shard(s)" in out, out


def test_776_LOW_MEMAVAILABLE_GIVES_ONE_SHARD(tmp_path, monkeypatch):
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "low", 8.5)))
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"), extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    assert out.splitlines()[0].startswith("shards: 1 (MemAvailable 8.5 GiB"), out
    assert "1 shard(s)" in out and "test-shards: OK" in out, out


def test_776_AN_EXPLICIT_SHARDS_ABOVE_THE_MEMORY_CAP_IS_LOWERED_AND_SAYS_SO(tmp_path, monkeypatch):
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "mid", 11.0)))
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"), "--shards", "8",
                  extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    first = out.splitlines()[0]
    assert first.startswith(
        "shards: 2 (MemAvailable 11.0 GiB, margin 8.0 (gx10-1), per shard 1.4)"), first
    assert "SHARDS=8 LOWERED to 2" in first, first
    assert "2 shard(s)" in out, out
    #: and one BELOW the cap is honoured as given
    got = _shards(_plain_tree(tmp_path / "tree2"), "--shards", "1",
                  extra_env={"SHARD_RECORD_DIR": str(rec)})
    assert got.stdout.splitlines()[0].startswith("shards: 1 "), got.stdout


def test_776_THE_CLOCK_ARMS_ARE_CAPPED_THE_SAME_WAY(tmp_path, monkeypatch):
    """Arms x CLOCK_SHARDS processes, capped by the same MemAvailable rule; with
    room for one process the arms run ONE AFTER ANOTHER, which each arm's own
    recorded start and end prove."""
    spans = tmp_path / "spans"
    spans.mkdir()
    body = ("import os, pathlib, time\n\ndef test_span():\n"
            "    t0 = time.monotonic_ns()\n    time.sleep(0.4)\n"
            f"    pathlib.Path({str(spans)!r}, os.environ['PYTEST_CLOCK_SHIFT_DAYS']"
            "  + os.environ.get('PYTEST_CLOCK_NIGHT', ''))"
            ".write_text(f'{t0} {time.monotonic_ns()}')\n")
    tree = _plant(tmp_path / "tree",
                  {"test_cal.py": body, "test_other.py": "def test_x():\n    pass\n"})
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "low", 9.5)))
    got = _arms(tree, tmp_path / "clock", shards="3")
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    #: 804: the line names the arms at once and each arm's shards under ONE cap
    want = ("clock arms: 1 at once, 4 shard(s) in all of a cap of 1 "
            "(MemAvailable 9.5 GiB, margin 8.0 (gx10-1), per shard 1.4): "
            "+30=1 +180=1 +400=1 night=1")
    assert want in out, out
    assert "CLOCK_SHARDS=3 LOWERED to 1" in out, out
    got_spans = sorted(tuple(map(int, p.read_text().split())) for p in spans.iterdir())
    assert len(got_spans) == 4, got_spans
    for (_, end), (start, _) in zip(got_spans, got_spans[1:], strict=False):
        assert end <= start, f"two arms ran at once with room for one: {got_spans}"
    #: and with room, all arms at once with their shards
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "high", 64.0)))
    got = _arms(tree, tmp_path / "clock2", shards="2")
    assert "clock arms: 4 at once, 8 shard(s) in all of a cap of 12 " in got.stdout, got.stdout
    assert "+30=2 +180=2 +400=2 night=2" in got.stdout, got.stdout


# ============================================ THE MARGIN IS THE BOX'S (776, gx10-2)
def test_776_GX10_2S_MARGIN_KEEPS_THE_TIER_B_WATCHDOG_FLOOR_PLUS_EIGHT(tmp_path, monkeypatch):
    """gx10-2's Tier B watchdog kills the engine below 16 GiB MemAvailable, so its
    margin is that floor plus the 8 GiB every box keeps; an unknown host gets the
    safe side."""
    mod = _load_shards()
    assert mod.MARGIN_GIB_BY_HOST["gx10-2"] >= mod.GX10_2_WATCHDOG_FLOOR_GIB + 8.0
    assert mod.GX10_2_WATCHDOG_FLOOR_GIB == 16.0
    assert mod.MARGIN_GIB_BY_HOST["gx10-1"] == 8.0
    assert mod.UNKNOWN_HOST_MARGIN_GIB >= mod.MARGIN_GIB_BY_HOST["gx10-2"]
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "m", 46.3)))
    for host, margin, n in (("gx10-2", 24.0, 12), ("gx10-1", 8.0, 12), ("elsewhere", 24.0, 12)):
        monkeypatch.setenv("TEST_SHARDS_HOST", host)
        cap = mod.memory_cap()
        assert (cap.margin, cap.n) == (margin, n), (host, cap)
    monkeypatch.setenv(MEMINFO_ENV, str(_meminfo(tmp_path / "m2", 30.0)))
    monkeypatch.setenv("TEST_SHARDS_HOST", "gx10-2")
    #: (30 - 24) / 1.4 -> 4: 5.6 GiB of shards, 24.4 GiB left
    assert mod.memory_cap().n == 4
    #: and the first line prints the margin USED
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"), extra_env={"SHARD_RECORD_DIR": str(rec)})
    assert got.stdout.splitlines()[0] == (
        "shards: 4 (MemAvailable 30.0 GiB, margin 24.0 (gx10-2), per shard 1.4)"), got.stdout


# ================================== NEVER TWO TEST RUNS AT ONCE ON A BOX (776, planning)
_SLEEPER = "import time\ntime.sleep({secs})\n"


@pytest.fixture
def foreign_pytest(tmp_path):
    """A `python .../pytest` process OUTSIDE this run's process tree: started
    by a shell that exits at once, so it is reparented away from us. Killed by
    its own PID at the end."""
    d = tmp_path / "foreign"
    d.mkdir()
    (d / "pytest").write_text(_SLEEPER.format(secs=60))
    got = subprocess.run(
        ["sh", "-c", f"{shlex.quote(sys.executable)} {shlex.quote(str(d / 'pytest'))}"
                     " >/dev/null 2>&1 & echo $!"], capture_output=True, text=True)
    pid = int(got.stdout.strip())
    yield pid
    try:
        os.kill(pid, 9)
    except ProcessLookupError:
        pass


def test_776_A_SECOND_TEST_RUN_IS_REFUSED_WITH_THE_OTHER_NAMED(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "ps", [FOREIGN_ROW])))
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"),
                  extra_env={"SHARD_RECORD_DIR": str(rec), "TEST_SHARDS_WAIT_S": "1"})
    out = got.stdout + got.stderr
    assert got.returncode == 4, out
    assert f"pid {FOREIGN_PID}" in out, out
    assert "REFUSED: another test run is on this box" in out, out
    assert not list(rec.iterdir()), "a test ran beside the other run"


def test_776_THE_CLOCK_ARMS_REFUSE_BESIDE_ANOTHER_RUN_TOO(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "ps", [FOREIGN_ROW])))
    monkeypatch.setenv("TEST_SHARDS_WAIT_S", "0")
    tree = _calendar_tree(tmp_path / "tree", red_days=None)
    got = _arms(tree, tmp_path / "clock", "1")
    assert got.returncode == 4, got.stdout + got.stderr
    assert f"pid {FOREIGN_PID}" in got.stdout, got.stdout


def test_776_THE_OVERRIDE_NAMES_ITS_REASON_AND_RUNS(tmp_path, monkeypatch):
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "ps", [FOREIGN_ROW])))
    monkeypatch.setenv("TEST_SHARDS_ALLOW_CONCURRENT", "the arm's own reason")
    rec = tmp_path / "rec"
    rec.mkdir()
    got = _shards(_plain_tree(tmp_path / "tree"), extra_env={"SHARD_RECORD_DIR": str(rec)})
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    assert "CONCURRENT RUN ALLOWED (TEST_SHARDS_ALLOW_CONCURRENT=the arm's own reason)" in out, out
    assert f"pid {FOREIGN_PID}" in out, out


def test_776_ITS_OWN_RUNS_PROCESSES_ARE_NOT_ANOTHER_RUN(tmp_path, monkeypatch):
    """A gate's clock sweep: `make` -> clock_arms (90) -> its arms' pytests (91,
    92, 93) and, inside one of them, the process under test (100). All one run's
    tree -- the root is the HIGHEST test process above "self" -- so nothing is
    foreign and nothing waits. The same table with the sweep's pytests reparented
    away (a different run) IS refused, so the arm is not green by reading nothing."""
    mod = _load_shards()
    sweep = [[1, 0, ["/sbin/init"]], [50, 1, ["/bin/bash"]], [60, 50, ["make", "test-clock"]],
             [90, 60, ["python3", "tools/clock_arms.py", "--log", "x"]],
             [91, 90, [PY, "-m", "pytest", "-p", "pytest_clock_shift"]],
             [92, 90, [PY, "-m", "pytest", "-p", "pytest_clock_shift"]],
             [93, 90, [PY, "-m", "pytest", "-p", "pytest_clock_shift"]],
             [100, 91, ["python3", "tools/clock_arms.py", "--log", "y"]],
             [101, 100, [PY, "-m", "pytest", "test_cal.py"]]]
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "own", [], base=sweep)))
    assert mod.foreign_pytests() == []
    monkeypatch.setenv("TEST_SHARDS_WAIT_S", "0")
    got = _arms(_calendar_tree(tmp_path / "tree", red_days=None), tmp_path / "clock", "2")
    assert got.returncode == 0, got.stdout + got.stderr
    #: the control: another run's sweep, not an ancestor of "self"
    other = [r if r[0] != 90 else [90, 1, r[2]] for r in sweep]
    other = [r if r[0] != 100 else [100, 50, r[2]] for r in other]
    monkeypatch.setenv("TEST_SHARDS_PS", str(_ps_table(tmp_path / "other", [], base=other)))
    assert sorted(p for p, _ in mod.foreign_pytests()) == [91, 92, 93]


GUARD_ARMS = ("test_776_A_SECOND_TEST_RUN_IS_REFUSED_WITH_THE_OTHER_NAMED",
              "test_776_THE_CLOCK_ARMS_REFUSE_BESIDE_ANOTHER_RUN_TOO",
              "test_776_THE_OVERRIDE_NAMES_ITS_REASON_AND_RUNS",
              "test_776_ITS_OWN_RUNS_PROCESSES_ARE_NOT_ANOTHER_RUN")


def test_776_THE_GUARD_ARMS_ARE_GREEN_BESIDE_AN_UNRELATED_PYTEST(tmp_path, foreign_pytest):
    """**FOUND IN 776's OWN FULL RECEIPT ON gx10-1**: the +30 clock arm went red on
    ITS_OWN_RUNS_PROCESSES... because that arm read the box's REAL process table
    and the gate's other clock arms were running beside it. No arm of the guard
    reads the real table; each hands it a faked one. So with an unrelated pytest
    alive on the box (`foreign_pytest`, outside this tree), the guard's arms, run
    in a pytest of their own, are green."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("TEST_SHARDS_")}
    env.pop("PYTEST_ADDOPTS", None)
    got = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:cacheprovider",
         str(pathlib.Path(__file__)), "-k", " or ".join(GUARD_ARMS)],
        capture_output=True, text=True, env=env, cwd=str(REPO), timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert os.path.exists(f"/proc/{foreign_pytest}"), "the unrelated pytest was not alive"
    assert got.returncode == 0, out[-4000:]
    assert "4 passed" in out, out[-2000:]

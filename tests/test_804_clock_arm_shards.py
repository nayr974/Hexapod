"""BRIEF 804: each clock arm runs in SHARDS through `make test`'s own runner.

Until 804 `make test-clock`'s arms were one pytest each (about 685 s per arm
over a 441-file span on gx10-2) while `make test`'s twelve shards finished the
whole suite in 154 s. Now every arm is `tools/test_shards.py` with its clock
offset set on each shard, and the shards of ALL the arms running at once are
sized together from MemAvailable (`clock_arms.allot`), so the arms never
overcommit the box between them.

Every arm here drives the REAL `tools/clock_arms.py` over a PLANTED tree under
`tmp_path` (its own `pytest.ini`) with this interpreter's pytest and a FAKED
meminfo and process table, so nothing here runs the real suite or reads what
the box is doing. The properties the brief names, each driven to its failure:

  * an arm's shards together run exactly the arm's one collection: no test
    twice, none dropped;
  * the arm's offset is on EVERY shard (measured inside each shard against the
    kernel's file clock, not read from an environment variable);
  * a red in one shard is the arm's red, with its test's name;
  * 800's priority (nice 19, the idle I/O class) is carried by every child.

The attribution fix (a red arm names its finding, never a declared artefact)
is driven here at the tool and in `tests/test_push_gate.py` at the land.
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
ARMS = REPO / "tools" / "clock_arms.py"
SHIFT_TOOL = REPO / "tools" / "pytest_clock_shift.py"
STUB = REPO / "tests" / "fixtures" / "stub_shard_800.py"
PYTEST = f"{shlex.quote(sys.executable)} -m pytest"
CEILING_S = 180
GIB_KB = 1024 * 1024
DAY_S = 86400.0


def _load(path: pathlib.Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _meminfo(path: pathlib.Path, avail_gib: float) -> pathlib.Path:
    path.write_text(f"MemTotal:       {int(121.6 * GIB_KB)} kB\n"
                    f"MemFree:        {int(avail_gib * GIB_KB / 2)} kB\n"
                    f"MemAvailable:   {int(avail_gib * GIB_KB)} kB\n")
    return path


def _ps_quiet(path: pathlib.Path) -> pathlib.Path:
    py = sys.executable
    rows = [[1, 0, ["/sbin/init"]], [50, 1, ["/bin/bash"]],
            [80, 50, [py, "-m", "pytest", "tests/"]],
            [100, 80, ["python3", "tools/clock_arms.py"]]]
    path.write_text(json.dumps({"self": 100, "procs": rows}))
    return path


def _env(tmp_path: pathlib.Path, avail_gib: float = 64.0, **extra: str) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("TEST_SHARDS_", "PYTEST_CLOCK_"))}
    env.pop("PYTEST_ADDOPTS", None)
    env["TEST_SHARDS_MEMINFO"] = str(_meminfo(tmp_path / f"meminfo-{avail_gib}", avail_gib))
    #: gx10-1's 8 GiB margin, named, so the figures read the same on every box:
    #: 64 GiB -> a cap of 12, 11.0 GiB -> 2.
    env["TEST_SHARDS_HOST"] = "gx10-1"
    env["TEST_SHARDS_PS"] = str(_ps_quiet(tmp_path / "ps-quiet"))
    env.update(extra)
    return env


#: Every planted test writes ONE record: which arm, which process, and the
#: offset it MEASURED -- the shifted `time.time()` against the mtime the kernel
#: stamps on a file it just wrote (the plugin moves Python's clock only).
_RECORDER = '''
import os, pathlib, tempfile, time

def _record(request):
    out = pathlib.Path(os.environ["ARM_RECORD_DIR"])
    probe = pathlib.Path(tempfile.mkstemp()[1])
    shift = time.time() - probe.stat().st_mtime
    probe.unlink()
    arm = "edge" if os.environ.get("PYTEST_CLOCK_EDGE") else os.environ.get(
        "PYTEST_CLOCK_SHIFT_DAYS", "none")
    name = f"{arm}--{os.getpid()}--" + request.node.nodeid.replace("/", "_").replace(":", "_")
    (out / name).write_text(f"{arm}\\n{os.getpid()}\\n{request.node.nodeid}\\n{shift}\\n")
'''

N_FILES = 6
PER_FILE = 3


def _tree(root: pathlib.Path, red_at: str | None = None) -> pathlib.Path:
    """`N_FILES` files of `PER_FILE` recording tests; the first two name the
    robot-day boundary (`BOUNDARY_HOUR`), so the edge arm selects them. With
    `red_at`, `test_f3.py` carries one test red at that offset only."""
    root.mkdir(parents=True)
    (root / "pytest.ini").write_text("[pytest]\naddopts = -p no:cacheprovider\n")
    for i in range(N_FILES):
        body = _RECORDER
        if i < 2:
            body += "\n# reads BOUNDARY_HOUR, so the edge arm takes this file\n"
        body += "".join(f"\ndef test_{j}(request):\n    _record(request)\n"
                        for j in range(PER_FILE))
        if i == 3 and red_at:
            body += ("\ndef test_a_literal_the_clock_walks_past():\n"
                     f"    assert os.environ.get('PYTEST_CLOCK_SHIFT_DAYS') != {red_at!r} "
                     "or os.environ.get('PYTEST_CLOCK_EDGE')\n")
        (root / f"test_f{i}.py").write_text(body)
    return root


def _files() -> list[str]:
    return [f"test_f{i}.py" for i in range(N_FILES)]


def _arms(tree: pathlib.Path, log: pathlib.Path, env: dict, *extra: str,
          pytest_cmd: str = PYTEST) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ARMS), "--pytest", pytest_cmd, "--cwd", str(tree),
         "--log", str(log), *extra, *_files()],
        capture_output=True, text=True, env=env, timeout=CEILING_S)


def _records(rec: pathlib.Path) -> list[tuple[str, int, str, float]]:
    out = []
    for p in sorted(rec.iterdir()):
        arm, pid, nodeid, shift = p.read_text().splitlines()[:4]
        out.append((arm, int(pid), nodeid, float(shift)))
    return out


def _shard_count(log: pathlib.Path) -> int:
    m = re.search(r"^  (\d+) collected, (\d+) run over (\d+) shard\(s\)$",
                  log.read_text(), re.M)
    assert m, log.read_text()
    return int(m.group(3))


def _all(out: subprocess.CompletedProcess, log: pathlib.Path) -> str:
    return out.stdout + out.stderr + "".join(
        f"\n----- {p.name}\n{p.read_text()}" for p in sorted(log.parent.glob(log.name + ".*.log")))


# ===================================================== THE SIZING, AS A FUNCTION
def test_804_THE_SHARDS_OF_ALL_ARMS_AT_ONCE_FIT_THE_ONE_MEMORY_CAP():
    """`allot(sizes, cap)`: every arm at least one shard, the arms at once times
    their shards never over the cap, the spare shards to the arm with the most
    files per shard, and never more shards than an arm has files."""
    arms = _load(ARMS, "clock_arms_804")
    #: gx10-2's 803 span: three 441-file offsets and a small edge arm, cap 12
    at_once, shards = arms.allot([441, 441, 441, 20], 12)
    assert at_once == 4 and sum(shards) <= 12, shards
    assert shards[3] == 1 and min(shards[:3]) >= 3, shards
    #: room for fewer processes than arms: the arms run fewer at once, one shard each
    assert arms.allot([441, 441, 441, 20], 3) == (3, [1, 1, 1, 1])
    assert arms.allot([441, 441, 441, 20], 1) == (1, [1, 1, 1, 1])
    #: never more shards than files, whatever the cap
    at_once, shards = arms.allot([2, 1], 12)
    assert (at_once, shards) == (2, [2, 1])
    #: an asked-for count per arm is a CEILING, never raised by the cap
    assert arms.allot([441, 441, 441], 12, asked=2) == (3, [2, 2, 2])
    for cap in range(1, 20):
        for sizes in ([441, 441, 441, 20], [5, 5, 5], [1], [30, 1, 1, 1]):
            at_once, shards = arms.allot(sizes, cap)
            worst = sum(sorted(shards, reverse=True)[:at_once])
            assert worst <= max(cap, at_once), (sizes, cap, at_once, shards)
            assert all(1 <= s <= max(1, n) for s, n in zip(shards, sizes, strict=True))


# ====================================== EXACTLY THE ARM'S COLLECTION, ONCE EACH
def test_804_AN_ARMS_SHARDS_TOGETHER_RUN_EXACTLY_ITS_COLLECTION(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    log = tmp_path / "clock"
    got = _arms(_tree(tmp_path / "tree"), log, _env(tmp_path, ARM_RECORD_DIR=str(rec)))
    out = _all(got, log)
    assert got.returncode == 0, out
    want = {f"test_f{i}.py::test_{j}" for i in range(N_FILES) for j in range(PER_FILE)}
    rows = _records(rec)
    for days in ("30", "180", "400"):
        arm_log = pathlib.Path(f"{log}.{days}.log")
        #: through the runner `make test` uses, more than one shard
        assert "test-shards: OK" in arm_log.read_text(), out
        n = _shard_count(arm_log)
        assert n >= 2, out
        ran = [nodeid for arm, _, nodeid, _ in rows if arm == days]
        assert sorted(ran) == sorted(want), f"+{days}: {sorted(ran)}"
        assert len({pid for arm, pid, _, _ in rows if arm == days}) == n, out
        #: and the arm's verdict carries the one count
        assert re.search(rf"clock arm \+{days} GREEN \(.*{len(want)} tests collected once, "
                         rf"{len(want)} run, {n} shard\(s\)", got.stdout), got.stdout


def test_804_A_DROPPED_SHARD_IS_THE_ARMS_RED_NOT_ITS_GREEN(tmp_path):
    """The fault the count exists for: a shard that never ran. The runner's
    exit 3 is the arm's red (a truncated run also exits 0)."""
    rec = tmp_path / "rec"
    rec.mkdir()
    log = tmp_path / "clock"
    got = _arms(_tree(tmp_path / "tree"), log,
                _env(tmp_path, ARM_RECORD_DIR=str(rec)),
                "--only", "30", "--drop-shard", "1")
    out = _all(got, log)
    assert got.returncode == 1, out
    assert "COUNT MISMATCH" in pathlib.Path(f"{log}.30.log").read_text(), out
    assert "clock arm +30 RED" in got.stdout, out


# ======================================================== THE SIZING, END TO END
def test_804_THE_ARMS_SHARDS_ARE_SIZED_TOGETHER_FROM_MEMAVAILABLE(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    log = tmp_path / "clock"
    got = _arms(_tree(tmp_path / "tree"), log, _env(tmp_path, ARM_RECORD_DIR=str(rec)))
    out = _all(got, log)
    assert got.returncode == 0, out
    m = re.search(r"^clock arms: (\d+) at once, (\d+) shard\(s\) in all of a cap of (\d+) "
                  r"\(MemAvailable 64\.0 GiB, margin 8\.0 \(gx10-1\), per shard 1\.4\): "
                  r"\+30=(\d+) \+180=(\d+) \+400=(\d+) edge=(\d+)$", got.stdout, re.M)
    assert m, got.stdout
    at_once, total, cap, *per = map(int, m.groups())
    assert (at_once, cap) == (4, 12) and total == sum(per) <= cap, m.group(0)
    for name, n in zip(("30", "180", "400", "edge"), per, strict=True):
        assert _shard_count(pathlib.Path(f"{log}.{name}.log")) == n, (name, out)
    #: short of memory (cap 2): two arms at once, one shard each, never four
    rec2 = tmp_path / "rec2"
    rec2.mkdir()
    got = _arms(_tree(tmp_path / "tree2"), tmp_path / "low",
                _env(tmp_path, 11.0, ARM_RECORD_DIR=str(rec2)))
    assert got.returncode == 0, got.stdout + got.stderr
    assert re.search(r"^clock arms: 2 at once, 4 shard\(s\) in all of a cap of 2 .*"
                     r"\+30=1 \+180=1 \+400=1 edge=1$", got.stdout, re.M), got.stdout


# ======================================================= THE OFFSET, PER SHARD
def test_804_EVERY_SHARD_RUNS_AT_ITS_ARMS_OFFSET(tmp_path):
    """Measured in each shard, not read from its environment: the shifted
    `time.time()` against a file the kernel just stamped. The edge arm is past
    +30 days (it moves forward to the next 04:00) and every one of ITS shards
    says it moved."""
    rec = tmp_path / "rec"
    rec.mkdir()
    log = tmp_path / "clock"
    got = _arms(_tree(tmp_path / "tree"), log, _env(tmp_path, ARM_RECORD_DIR=str(rec)))
    out = _all(got, log)
    assert got.returncode == 0, out
    rows = _records(rec)
    for days in ("30", "180", "400"):
        mine = [(pid, shift) for arm, pid, _, shift in rows if arm == days]
        assert len({pid for pid, _ in mine}) >= 2, out
        for pid, shift in mine:
            assert abs(shift - float(days) * DAY_S) < 120, (days, pid, shift)
        text = pathlib.Path(f"{log}.{days}.log").read_text()
        n = _shard_count(pathlib.Path(f"{log}.{days}.log"))
        line = rf"^  shard \d+/{n}: pid \d+, .*, env PYTEST_CLOCK_SHIFT_DAYS={days}$"
        assert len(re.findall(line, text, re.M)) == n, text
    edge = [(pid, shift) for arm, pid, _, shift in rows if arm == "edge"]
    assert edge and all(30 * DAY_S - 120 < s < 31 * DAY_S + 120 for _, s in edge), edge
    edge_log = pathlib.Path(f"{log}.edge.log").read_text()
    n = _shard_count(pathlib.Path(f"{log}.edge.log"))
    assert len(re.findall(r"^clock-edge: collected", edge_log, re.M)) == n, edge_log


# ================================================= A RED IN ONE SHARD, NAMED
def test_804_A_RED_IN_ONE_SHARD_IS_THE_ARMS_RED_WITH_ITS_TEST_NAMED(tmp_path):
    rec = tmp_path / "rec"
    rec.mkdir()
    log = tmp_path / "clock"
    got = _arms(_tree(tmp_path / "tree", red_at="180"), log,
                _env(tmp_path, ARM_RECORD_DIR=str(rec)))
    out = _all(got, log)
    assert got.returncode == 1, out
    assert _shard_count(pathlib.Path(f"{log}.180.log")) >= 2, out
    block = got.stdout.split("=== +180 days ===", 1)[1].split("===", 1)[0]
    assert "  test_f3.py::test_a_literal_the_clock_walks_past" in block, got.stdout
    assert "clock arm +180 RED" in block, got.stdout
    for other in ("+30", "+400", "edge"):
        assert f"clock arm {other} GREEN" in got.stdout, got.stdout


# ================================================== 800's PRIORITY, EVERY CHILD
@pytest.mark.skipif(shutil.which("ionice") is None, reason="no ionice on this box")
def test_804_EVERY_CHILD_OF_EVERY_ARM_CARRIES_800s_PRIORITY(tmp_path):
    """The stub stands where the test runner stands and writes its own nice and
    I/O class, for every shard AND every arm's one collection; the clock arms
    are started from THIS process, at its priority."""
    tree = tmp_path / "tree"
    tree.mkdir()
    for name in _files():
        (tree / name).write_text("")
    record = tmp_path / "record"
    record.mkdir()
    runner = f"{shlex.quote(sys.executable)} {shlex.quote(str(STUB))}"
    log = tmp_path / "clock"
    got = _arms(tree, log, _env(tmp_path, YIELD_RECORD_DIR=str(record),
                                YIELD_RECORD_COLLECT="1"), pytest_cmd=runner)
    out = _all(got, log)
    assert got.returncode == 0, out
    shards = sum(_shard_count(pathlib.Path(f"{log}.{d}.log")) for d in ("30", "180", "400"))
    seen = sorted(record.iterdir())
    collects = [p for p in seen if p.name.startswith("collect-")]
    runs = [p for p in seen if not p.name.startswith("collect-")]
    assert len(collects) == 3 and len(runs) == shards >= 6, (seen, out)
    for path in seen:
        nice, io = path.read_text().split("\n")[:2]
        assert (int(nice), io) == (19, "idle"), (path.name, nice, io)


# ========================================= THE ATTRIBUTION: THE FINDING, NOT AN ARTEFACT
ARTEFACT = ("tests/contract/test_console_perception_views.py::"
            "test_the_thumbnail_is_served_with_its_size_and_age")
FINDING = ("tests/contract/test_model_gateway.py::"
           "test_store_ledger_sink_appends_through_the_store_contract")


def test_804_A_RED_ARM_NAMES_ITS_FINDING_AND_NOT_AN_ARTEFACT(tmp_path):
    """The 06:21Z 798b gate: the arm was red on the gateway race alone and the
    first `FAILED` line in its log was a declared artefact. `findings` is the
    reds an arm is red FOR, in log order, and `--findings` prints them anchored
    for the land's first red and IMPORTED RED."""
    shift = _load(SHIFT_TOOL, "clock_shift_804")
    assert ARTEFACT in shift.ARTEFACTS
    log = (f"FAILED {ARTEFACT} - AssertionError: age_s 2592000.0\n"
           f"FAILED {FINDING} - AssertionError: race\n")
    assert shift.findings(log) == [FINDING]
    paths = []
    for days in ("30", "180"):
        p = tmp_path / f"test-clock.{days}.log"
        p.write_text(log)
        paths.append(str(p))
    got = subprocess.run([sys.executable, "-B", str(SHIFT_TOOL), "--findings", *paths],
                         capture_output=True, text=True, timeout=60,
                         env={**os.environ, "PYTHONPATH": ""})
    assert got.returncode == 0, got.stderr
    assert got.stdout.splitlines() == [f"FAILED {FINDING}"], got.stdout

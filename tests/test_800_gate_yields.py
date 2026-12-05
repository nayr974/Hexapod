"""BRIEF 800 (b): every gate and every shard yields the processor to the live
units -- nice 19 and the idle I/O class, set inside `tools/push_gate.sh` and
the shard runner themselves, so no caller can omit it.

The shard arm drives the REAL `tools/test_shards.py` with a STUB SHARD
(`tests/fixtures/stub_shard_800.py`) in the test runner's place, started at THIS
process's priority; each stub shard reads its own nice from `/proc/self/stat`
and its own I/O class by `ionice -p` (ioprio_get: /proc has no field for it)
and writes them down. The gate arm runs the real
`push_gate.sh` into an early exit and reads the line it prints from /proc.
"""
from __future__ import annotations

import json
import os
import pathlib
import shlex
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SHARDS = REPO / "tools" / "test_shards.py"
GATE = REPO / "tools" / "push_gate.sh"
STUB_PATH = REPO / "tests" / "fixtures" / "stub_shard_800.py"
RUNNER = f"{shlex.quote(sys.executable)} {shlex.quote(str(STUB_PATH))}"

pytestmark = pytest.mark.skipif(shutil.which("ionice") is None, reason="no ionice on this box")

STUB = REPO / "tests" / "fixtures" / "stub_shard_800.py"


def _plant(root: pathlib.Path) -> pathlib.Path:
    """Three files for the stub to be handed; it never imports them."""
    root.mkdir(parents=True, exist_ok=True)
    for i in range(3):
        (root / f"test_s{i}.py").write_text("")
    return root


def _ps_table(path: pathlib.Path) -> pathlib.Path:
    """A quiet box: the driver's refusal beside another test run reads this."""
    py = sys.executable
    rows = [[1, 0, ["/sbin/init"]], [50, 1, ["/bin/bash"]],
            [80, 50, [py, "-m", "pytest", "tests/"]],
            [100, 80, ["python3", "tools/test_shards.py"]]]
    path.write_text(json.dumps({"self": 100, "procs": rows}))
    return path


def _meminfo(path: pathlib.Path) -> pathlib.Path:
    gib = 1024 * 1024
    path.write_text(f"MemTotal: {int(121.6 * gib)} kB\nMemFree: {32 * gib} kB\n"
                    f"MemAvailable: {64 * gib} kB\n")
    return path


def test_800_every_shard_the_runner_starts_carries_nice_19_and_the_idle_io_class(tmp_path):
    tree = _plant(tmp_path / "tree")
    record = tmp_path / "record"
    record.mkdir()
    env = {**os.environ, "YIELD_RECORD_DIR": str(record),
           "TEST_SHARDS_MEMINFO": str(_meminfo(tmp_path / "meminfo")),
           "TEST_SHARDS_HOST": "gx10-1",
           "TEST_SHARDS_PS": str(_ps_table(tmp_path / "ps"))}
    env.pop("PYTEST_ADDOPTS", None)
    env.pop("TEST_SHARDS_ALLOW_CONCURRENT", None)
    run = subprocess.run(
        [sys.executable, str(SHARDS), "--shards", "3", "--timings", "", "--pytest", RUNNER,
         "--cwd", str(tree), *[f"test_s{i}.py" for i in range(3)]],
        capture_output=True, text=True, env=env, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    seen = sorted(record.iterdir())
    assert len(seen) == 3, (seen, run.stdout)
    assert STUB.exists()
    for path in seen:
        nice, io = path.read_text().split("\n")[:2]
        assert int(nice) == 19, (path.name, nice)
        assert io == "idle", (path.name, io)
    #: and the shards were separate processes, each its own reading
    assert len({p.name for p in seen}) == 3
    assert "test-shards: yielding to the live units: nice 19, io idle" in run.stdout


def test_800_the_push_gate_takes_nice_19_and_the_idle_io_class_before_anything_else(tmp_path):
    """Pointed at a directory that is not a repo, the gate exits 2 at once --
    after its first lines have lowered it and read the result back."""
    not_a_repo = tmp_path / "nothing"
    not_a_repo.mkdir()
    run = subprocess.run(["bash", str(GATE), "--prepare"], capture_output=True, text=True,
                         env={**os.environ, "PUSH_GATE_REPO": str(not_a_repo)}, timeout=60)
    assert run.returncode == 2, run.stdout + run.stderr
    assert "push-gate: yielding to the live units: nice 19, io idle" in run.stderr, run.stderr

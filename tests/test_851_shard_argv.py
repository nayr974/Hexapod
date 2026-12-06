"""Brief 851: a shard's command line stays short however many files it holds.

The 12-06 nightly's night clock arm died twice with exit 139 and no trace: its
two shards each carried 499 test files by absolute path on pytest's argv
(~45 KB), and onnxruntime 1.29.0's bundled telemetry collector runs a
`std::regex` over `/proc/self/cmdline` when the first session is built; the
regex recursed through the whole 8 MiB stack of the thread building
bge-small's session. Measured: 32 KB of argv builds the session, 64 KB is
SIGSEGV. `tools/test_shards.py` now hands each shard its files in an args file
(pytest's `@file`), so the argv is one short argument per option.

The end-to-end arm plants enough long-named files that the OLD command line
(every path on the argv) is past `ARGV_CEILING`, and each planted test reads
its own `/proc/self/cmdline`: red on the pre-851 runner, green now. Every
file must still run (the count is held), so the args file is proven to carry
the whole list.
"""
from __future__ import annotations

import importlib.util
import os
import pathlib
import shlex
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
SHARDS = REPO / "tools" / "test_shards.py"
PYTEST = f"{shlex.quote(sys.executable)} -m pytest"
CEILING_S = 120


def _tool():
    spec = importlib.util.spec_from_file_location("_test_shards_851", SHARDS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = _tool()


def test_851_the_args_file_holds_every_file_one_per_line(tmp_path):
    files = [f"/abs/path/tests/test_{i:04d}_{'x' * 80}.py" for i in range(2000)]
    arg = TOOL.shard_args(tmp_path / "room", files)
    assert arg == [f"@{tmp_path / 'room' / 'files.args'}"]
    assert (tmp_path / "room" / "files.args").read_text().splitlines() == files
    cmd = ["/venv/bin/python", "-m", "pytest", "-p", "pytest_shard", *arg]
    assert TOOL.argv_bytes(cmd) < TOOL.ARGV_CEILING


def test_851_the_ceiling_is_below_what_onnxruntime_survived():
    """32 KB of argv built the session on gx10-2; 64 KB was SIGSEGV."""
    assert TOOL.ARGV_CEILING <= 32 * 1024


_PROBE = '''
import pathlib

def test_my_cmdline_is_short():
    raw = pathlib.Path("/proc/self/cmdline").read_bytes()
    assert len(raw) < {ceiling}, f"argv {{len(raw)}} bytes"
'''


@pytest.mark.skipif(not pathlib.Path("/proc/self/cmdline").exists(), reason="Linux only")
def test_851_a_shard_of_many_long_named_files_runs_with_a_short_argv(tmp_path):
    tree = tmp_path / "tree"
    tree.mkdir()
    (tree / "pytest.ini").write_text("[pytest]\naddopts = -p no:cacheprovider\n")
    n = 0
    old_argv = 0
    while old_argv <= TOOL.ARGV_CEILING + 4096:
        path = tree / f"test_{n:04d}_{'a_long_descriptive_name_' * 4}.py"
        path.write_text(_PROBE.format(ceiling=TOOL.ARGV_CEILING))
        old_argv += len(os.fsencode(str(path))) + 1
        n += 1
    env = {k: v for k, v in os.environ.items() if k != "PYTEST_ADDOPTS"}
    env["TEST_SHARDS_ALLOW_CONCURRENT"] = "851: a nested run inside tests/test_851_shard_argv.py"
    got = subprocess.run(
        [sys.executable, str(SHARDS), "--pytest", PYTEST, "--cwd", str(tree),
         "--shards", "1", "--", "-q"],
        capture_output=True, text=True, env=env, timeout=CEILING_S)
    out = got.stdout + got.stderr
    assert got.returncode == 0, out[-3000:]
    assert f"{n} collected, {n} run over 1 shard(s)" in out, out[-3000:]

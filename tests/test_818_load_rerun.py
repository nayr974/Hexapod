"""Brief 818: a test-shards red on at most three ids reruns each ALONE three
times after the shards end; all green is a green step that NAMES each id
(`test-shards: LOAD_FLAKE <id>`), any red rerun or more than three ids is RED
as before. Off unless asked (`--load-rerun N` / `TEST_SHARDS_LOAD_RERUN`); the
land gate asks for 3 (its own arms are in tests/test_push_gate.py).

Each run here is a REAL `tools/test_shards.py` over a tiny target (813b: never
a real suite), part of the run it is in (`ALLOW_ENV`). A test's red or green is
decided by a COUNTER FILE, never by time: call 1 red, call 2 green, and so on,
so the rerun's verdict is a pure function of how many times it ran.
"""
from __future__ import annotations

import os
import pathlib
import shlex
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
SHARDS = REPO / "tools" / "test_shards.py"
PYTEST = f"{shlex.quote(sys.executable)} -m pytest"
#: a hang guard on a tiny run that never waits on the box, not an order
CEILING_S = 120
ALLOW_ENV = "TEST_SHARDS_ALLOW_CONCURRENT"
RERUN_ENV = "TEST_SHARDS_LOAD_RERUN"
COUNT_ENV = "LOAD818_COUNTS"

#: `calls(name)` counts this test's runs across processes, in COUNT_ENV's dir.
_HEAD = ("import os, pathlib\nimport pytest\n\n"
         "def calls(name):\n"
         f"    d = pathlib.Path(os.environ['{COUNT_ENV}'])\n"
         "    d.mkdir(parents=True, exist_ok=True)\n"
         "    f = d / name\n"
         "    n = int(f.read_text()) + 1 if f.exists() else 1\n"
         "    f.write_text(str(n))\n"
         "    return n\n\n")
#: red under the shards (call 1), green alone every time after; its id carries
#: blanks, as `test_364`'s `[out of budget]` does
FLAKY = ("@pytest.mark.parametrize('case', ['out of budget'])\n"
         "def test_flaky(case):\n    assert calls('flaky') != 1\n\n")
FLAKY_ID = "test_load.py::test_flaky[out of budget]"
#: red under the shards AND on its second rerun (call 3)
TWICE = "def test_twice():\n    assert calls('twice') not in (1, 3)\n\n"
FOUR = "".join(f"def test_red_{k}():\n    assert calls('red_{k}') != 1\n\n"
               for k in range(1, 5))


def tree(root: pathlib.Path, body: str) -> pathlib.Path:
    root.mkdir(parents=True)
    (root / "pytest.ini").write_text("[pytest]\naddopts = -p no:cacheprovider\n")
    (root / "test_load.py").write_text(_HEAD + body)
    (root / "test_other.py").write_text("def test_green():\n    pass\n")
    return root


def run(tmp_path: pathlib.Path, body: str, *extra: str,
        rerun_env: str | None = None) -> tuple[subprocess.CompletedProcess, pathlib.Path]:
    counts = tmp_path / "counts"
    env = dict(os.environ)
    env.pop("PYTEST_ADDOPTS", None)
    env.pop(RERUN_ENV, None)
    if rerun_env is not None:
        env[RERUN_ENV] = rerun_env
    env[ALLOW_ENV] = "818: a nested run inside tests/test_818_load_rerun.py"
    env[COUNT_ENV] = str(counts)
    t = tree(tmp_path / "tree", body)
    got = subprocess.run(
        [sys.executable, str(SHARDS), "--pytest", PYTEST, "--cwd", str(t),
         "--shards", "1", *extra, "--", "-q"],
        capture_output=True, text=True, env=env, timeout=CEILING_S)
    return got, counts


def count(counts: pathlib.Path, name: str) -> int:
    return int((counts / name).read_text())


def test_818_ONE_RED_THAT_PASSES_ALONE_THREE_TIMES_IS_GREEN_AND_NAMED(tmp_path):
    got, counts = run(tmp_path, FLAKY, "--load-rerun", "3")
    out = got.stdout + got.stderr
    assert got.returncode == 0, out
    lines = got.stdout.splitlines()
    assert f"test-shards: LOAD_FLAKE {FLAKY_ID}" in lines, out
    assert lines[-1].startswith("test-shards: OK -- "), out
    #: the shard's red stays in the log: the step is green, the red is not hidden
    assert any(ln.startswith("FAILED ") and FLAKY_ID in ln for ln in lines), out
    #: once under the shards, then three times alone
    assert count(counts, "flaky") == 4, out
    assert sum(ln.startswith("  load rerun ") and ": GREEN " in ln for ln in lines) == 3, out


def test_818_THE_ENVIRONMENT_ASKS_FOR_IT_AS_THE_LAND_DOES(tmp_path):
    got, counts = run(tmp_path, FLAKY, rerun_env="3")
    assert got.returncode == 0, got.stdout + got.stderr
    assert f"test-shards: LOAD_FLAKE {FLAKY_ID}" in got.stdout.splitlines()
    assert count(counts, "flaky") == 4


def test_818_ONE_THAT_FAILS_ALONE_ONCE_IS_RED_AS_IT_STANDS(tmp_path):
    got, counts = run(tmp_path, TWICE, "--load-rerun", "3")
    out = got.stdout + got.stderr
    assert got.returncode == 1, out
    lines = got.stdout.splitlines()
    assert not any(ln.startswith("test-shards: LOAD_FLAKE") for ln in lines), out
    assert ("test-shards: LOAD RERUN RED -- test_load.py::test_twice was red alone "
            "on rerun 2 of 3: RED as it stands") in lines, out
    assert lines[-1].startswith("test-shards: RED -- 1 red test(s)"), out
    #: stopped at the first red rerun: shard call 1, reruns at calls 2 and 3
    assert count(counts, "twice") == 3, out
    #: the first anchored red is still the shard's, never a rerun line
    first = next(ln for ln in lines if ln.startswith(("FAILED ", "ERROR ")))
    assert first.startswith("FAILED test_load.py::test_twice"), out


def test_818_FOUR_RED_IDS_ARE_RED_WITH_NO_RERUN(tmp_path):
    got, counts = run(tmp_path, FOUR, "--load-rerun", "3")
    out = got.stdout + got.stderr
    assert got.returncode == 1, out
    lines = got.stdout.splitlines()
    assert ("test-shards: LOAD RERUN NOT RUN -- 4 red ids, more than 3: "
            "RED as it stands") in lines, out
    assert not any(ln.startswith("  load rerun ") for ln in lines), out
    assert [count(counts, f"red_{k}") for k in range(1, 5)] == [1, 1, 1, 1], out


def test_818_UNASKED_THERE_IS_NO_RERUN(tmp_path):
    """four_gates, the nightly and a hand `make test` are unchanged."""
    got, counts = run(tmp_path, FLAKY)
    out = got.stdout + got.stderr
    assert got.returncode == 1, out
    assert "LOAD RERUN" not in out and "LOAD_FLAKE" not in out, out
    assert count(counts, "flaky") == 1, out

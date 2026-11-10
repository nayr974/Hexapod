"""`tools/window_budget.py`: the FULL window's ceiling, guard and unit ceiling.

Brief 421. 414's FULL receipt on gx10-1 (2026-11-09) ran ~107 minutes of gates
inside the engine-down window under a TYPED 90-minute guard and a TYPED 6407 s
`arm_watcher` ceiling; the guard was below the ceiling and its `docker start`
fired under the running gates. These arms drive the one derivation that now
replaces both numbers, against planted archives -- nothing here reads
`~/bench-archive` or any box state. Every arm is seen to fail on origin/main
9f78818b, where the tool does not exist.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/window_budget.py"


def _load():
    spec = importlib.util.spec_from_file_location("window_budget_421", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


wb = _load()


def _legacy(archive: Path, name: str, start: str, test_s: float, orders_s: float) -> Path:
    """A pre-421 FULL receipt (no `phase:` line), whose replay invocations sit
    at the end of test.log and test-orders.log the way the Makefile prints them."""
    d = archive / name / "gates"
    d.mkdir(parents=True)
    (d / "receipt.txt").write_text(f"mode: FULL\nreason: planted\nRECEIPT start {start}\n")
    (d / "test.log").write_text(
        "12291 passed, 15 skipped in 911.88s (0:15:11)\n"
        "--- the replay gate, alone: nothing else in the suite is live ---\n"
        f"5 passed, 2 skipped, 12317 deselected in {test_s}s (0:01:13)\n")
    (d / "test-orders.log").write_text(
        "12291 passed in 919.87s (0:15:19)\n"
        "--- the replay gate, alone, after the orders ---\n"
        f"5 passed, 2 skipped, 12317 deselected, 2 warnings in {orders_s}s\n")
    return d / "receipt.txt"


def _window(archive: Path, name: str, start: str, secs: int) -> Path:
    d = archive / name / "gates"
    d.mkdir(parents=True)
    a = dt.datetime.strptime(start, "%Y-%m-%dT%H:%M:%SZ")
    b = a + dt.timedelta(seconds=secs)
    (d / "receipt.txt").write_text(
        f"mode: FULL\nphase: window -- planted\nRECEIPT start {start}\n"
        f"GATE test-replay exit 0  {start} -> {b:%Y-%m-%dT%H:%M:%SZ}\n")
    return d / "receipt.txt"


def _load_log(archive: Path, task: str, secs: int) -> Path:
    d = archive / task
    d.mkdir(parents=True, exist_ok=True)
    log = d / f"gates{task}.log"
    log.write_text(f"2026-11-08T10:20:00.000Z   TierA 200 after ~{secs}s; serve-line read: ...\n")
    return log


def test_421_NOTHING_MEASURED_IS_A_PRINTED_FALLBACK_AND_NEVER_ZERO(tmp_path):
    d = wb.derive(tmp_path)
    assert d["gates_s"] == wb.FALLBACK_GATES_S and "FALLBACK" in d["gates_src"]
    assert d["load_s"] == wb.FALLBACK_LOAD_S and "FALLBACK" in d["load_src"]
    assert d["ceiling_s"] == 750
    assert d["guard_s"] == 750 + 558 + 600, "the guard is ceiling + load + 600 s, no floor"


def test_421_A_414_SIZED_RECEIPT_GIVES_A_GUARD_ABOVE_ITS_CEILING(tmp_path):
    """gx10-1's replay invocations measured 73.90 s and 88.74 s (results 275),
    and the engine's load 558 s (results 237 s9): ceiling 204 s, unit 1062 s,
    guard 1362 s, exactly ceiling + load + 600 s and no floor -- against 414's
    typed 6407 s ceiling over a 5400 s guard."""
    _legacy(tmp_path, "414", "2026-11-09T21:31:40Z", 73.90, 88.74)
    _load_log(tmp_path, "414", 558)
    d = wb.derive(tmp_path)
    assert d["gates_s"] == 163  # ceil(162.64)
    assert d["ceiling_s"] == 204  # ceil(162.64 * 1.25)
    assert d["unit_s"] == 204 + 558 + 300
    assert d["guard_min_s"] == 204 + 558 + 600
    assert d["guard_s"] == 1362
    assert d["guard_min"] == 23
    assert d["ceiling_s"] < d["unit_s"] < d["guard_min_s"] <= d["guard_s"]
    assert d["expected_s"] == 163 + 558


def test_421_THE_WORST_OF_THE_NEWEST_THREE_AND_NOT_THE_OLDER_ONES(tmp_path):
    _legacy(tmp_path, "a", "2026-11-01T10:00:00Z", 900.0, 900.0)   # oldest: ignored
    _legacy(tmp_path, "b", "2026-11-05T10:00:00Z", 70.0, 80.0)
    _window(tmp_path, "c", "2026-11-10T10:00:00Z", 200)
    _legacy(tmp_path, "d", "2026-11-07T10:00:00Z", 60.0, 60.0)
    d = wb.derive(tmp_path)
    assert d["gates_s"] == 200, d["gates_src"]
    assert "/a/gates" not in d["gates_src"]


def test_421_AN_ENGINE_FREE_OR_LIGHT_RECEIPT_IS_NOT_AN_IN_WINDOW_MEASUREMENT(tmp_path):
    ef = tmp_path / "ef" / "gates"
    ef.mkdir(parents=True)
    (ef / "receipt.txt").write_text(
        "mode: FULL\nphase: engine-free -- x\nRECEIPT start 2026-11-10T08:00:00Z\n"
        "GATE test exit 0  2026-11-10T08:00:00Z -> 2026-11-10T09:00:00Z\n")
    li = _legacy(tmp_path, "li", "2026-11-10T07:00:00Z", 5.0, 5.0)
    li.write_text(li.read_text().replace("mode: FULL", "mode: LIGHT"))
    assert wb.measured_gates(tmp_path) == []


def test_421_A_PRE_421_RECEIPT_WITHOUT_ITS_REPLAY_LINES_IS_UNMEASURED_NOT_ZERO(tmp_path):
    r = _legacy(tmp_path, "x", "2026-11-10T07:00:00Z", 70.0, 80.0)
    (r.parent / "test-orders.log").write_text("killed before the replay invocation\n")
    assert wb.measured_gates(tmp_path) == []


def test_421_THE_LOAD_IS_THE_WORST_OF_THE_NEWEST_THREE_LOGS(tmp_path):
    import os
    for i, (task, secs) in enumerate([("1", 900), ("2", 560), ("3", 600), ("4", 570)]):
        log = _load_log(tmp_path, task, secs)
        os.utime(log, (1_000_000 + i, 1_000_000 + i))
    d = wb.derive(tmp_path)
    assert d["load_s"] == 600, d["load_src"]


def test_421_A_TYPED_GUARD_BELOW_THE_DERIVED_MINIMUM_IS_REFUSED(tmp_path):
    d = wb.derive(tmp_path)
    ok, line = wb.apply_typed_guard(d, 20)
    assert not ok and "REFUSED" in line and "BELOW" in line
    ok, line = wb.apply_typed_guard(wb.derive(tmp_path), 40)
    assert ok, line


def test_421_A_TYPED_GUARD_AT_OR_ABOVE_THE_MINIMUM_IS_THE_GUARD(tmp_path):
    d = wb.derive(tmp_path)
    ok, _ = wb.apply_typed_guard(d, 120)
    assert ok and d["guard_s"] == 7200 and d["guard_min"] == 120


def test_421_THE_CLI_EXITS_3_ON_A_LOW_TYPED_GUARD_AND_PRINTS_ITS_INPUTS(tmp_path):
    done = subprocess.run([sys.executable, "-B", str(TOOL), "--archive", str(tmp_path),
                           "--typed-guard-min", "10"], capture_output=True, text=True)
    assert done.returncode == 3, done.stdout
    for key in ("gates_s", "load_s", "ceiling_s", "unit_s", "guard_s", "gates_src", "load_src"):
        assert any(ln.startswith(key + " ") for ln in done.stdout.splitlines()), (key, done.stdout)


# =================== 425: THE CODE TREE -- docs/ and bench/ out, nothing else
#
# The one function both phases of a FULL receipt key on. Seen to fail on
# origin/main fa4295c3, where `code_tree` does not exist.

_GIT_ENV = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null",
            "PATH": "/usr/bin:/bin"}


def _git(repo: Path, *args: str, data: str | None = None) -> str:
    got = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         input=data, env=_GIT_ENV)
    assert got.returncode == 0, (args, got.stderr)
    return got.stdout.strip()


def _repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    files = {
        "brain/src/a.py": "x = 1\n", "tools/t.sh": "echo t\n",
        "docs/tasks/1.md": "brief\n", "bench/1/raw.txt": "raw\n",
        "brain/docs/note.md": "a docs dir that is NOT top-level\n",
        "docs.md": "a FILE named like docs\n", "benchmarks/b.txt": "not bench/\n",
    }
    for rel, text in files.items():
        (r / rel).parent.mkdir(parents=True, exist_ok=True)
        (r / rel).write_text(text)
    _git(tmp_path, "init", "-q", "-b", "main", str(r))
    _commit(r)
    return r


def _commit(r: Path) -> None:
    _git(r, "add", "-A")
    _git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "c")


def _edit(r: Path, rel: str, text: str = "one more line\n") -> None:
    f = r / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text((f.read_text() if f.exists() else "") + text)
    _commit(r)


def test_425_THE_CODE_TREE_IS_THE_TREE_WITHOUT_TOP_LEVEL_DOCS_AND_BENCH(tmp_path):
    r = _repo(tmp_path)
    loose = _git(r, "count-objects")
    got = wb.code_tree(r)
    #: NOTHING IS WRITTEN to the object store of the tree under receipt.
    assert _git(r, "count-objects") == loose
    #: and it is exactly the id git itself gives that tree (mktree writes; this
    #: is the test's own repo)
    kept = [ln for ln in _git(r, "ls-tree", "HEAD").splitlines()
            if ln.split("\t")[1] not in ("docs", "bench")]
    assert len(kept) == 4, kept
    assert got == _git(r, "mktree", data="\n".join(kept) + "\n")
    assert got != _git(r, "rev-parse", "HEAD^{tree}")


@pytest.mark.parametrize("rel", ["docs/tasks/1.md", "docs/new/2.md", "bench/1/raw.txt",
                                 "bench/2/new.txt"])
def test_425_A_CHANGE_UNDER_DOCS_OR_BENCH_LEAVES_THE_CODE_TREE(tmp_path, rel):
    r = _repo(tmp_path)
    before, full = wb.code_tree(r), _git(r, "rev-parse", "HEAD^{tree}")
    _edit(r, rel)
    assert _git(r, "rev-parse", "HEAD^{tree}") != full
    assert wb.code_tree(r) == before


@pytest.mark.parametrize("rel", ["brain/src/a.py", "tools/t.sh", "brain/docs/note.md",
                                 "docs.md", "benchmarks/b.txt", "Makefile"])
def test_425_A_CHANGE_ANYWHERE_ELSE_MOVES_THE_CODE_TREE(tmp_path, rel):
    r = _repo(tmp_path)
    before = wb.code_tree(r)
    _edit(r, rel)
    assert wb.code_tree(r) != before


def test_425_THE_CLI_PRINTS_THE_SAME_ID_AND_REFUSES_WHEN_GIT_CANNOT_ANSWER(tmp_path):
    r = _repo(tmp_path)
    got = subprocess.run([sys.executable, "-B", str(TOOL), "--code-tree", str(r)],
                         capture_output=True, text=True, env=_GIT_ENV)
    assert got.returncode == 0, got.stderr
    assert got.stdout == f"code_tree {wb.code_tree(r)}\n"
    nogit = tmp_path / "not-a-repo"
    nogit.mkdir()
    got = subprocess.run([sys.executable, "-B", str(TOOL), "--code-tree", str(nogit)],
                         capture_output=True, text=True, env=_GIT_ENV)
    assert got.returncode == 1 and got.stdout == "", got
    assert "code_tree UNREAD" in got.stderr

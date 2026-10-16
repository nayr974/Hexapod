"""`tools/reconcile_collection.py`: the helper that refuses a delta it did not measure
(192 step 2).

The arms build a THROWAWAY GIT REPO in `tmp_path` with real commits and real test
files, and run the tool against it with `--repo`. Nothing touches this repo's refs,
and the collection is over three tiny files rather than 8,800 tests, so the suite
stays quick while the thing under test is the real code path.

The interpreter the tool needs (`<repo>/.venv/bin/python`) is symlinked into the
fixture repo, because the tool asserts it is there -- that assertion is part of what
is being tested and is not stubbed away.
"""
from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/reconcile_collection.py"


def venv_to_symlink() -> Path:
    """The venv this suite is running in, for the fixture repo to borrow.

    **NOT `REPO / ".venv"`.** Every receipt on this box is taken in a WORKTREE,
    which has no `.venv` at all -- the push gate refuses one under the tree being
    pushed -- so that path dangles, `python.is_file()` in the tool is False, and
    every refusal arm below fails for a reason that is not the refusal it tests.

    **`sys.prefix`, NOT `Path(sys.executable).resolve().parents[1]`.** uv's
    `.venv/bin/python` is a SYMLINK to the uv-managed CPython, so `.resolve()`
    deliberately leaves the venv and lands on `sys.base_prefix`, the BASE
    interpreter. Symlinking that as the fixture's `.venv` builds fine and then
    fails differently -- a lone interpreter with no `pyvenv.cfg` beside it reports
    "No module named pytest". `sys.prefix` is the venv; the inequality below is
    the in-a-venv discriminator.
    """
    missing = []
    if sys.prefix == sys.base_prefix:
        missing.append(f"sys.prefix == sys.base_prefix ({sys.prefix}): not in a venv")
    venv = Path(sys.prefix)
    for rel in ("pyvenv.cfg", "bin/python"):
        if not (venv / rel).is_file():
            missing.append(f"no {rel} under {venv}")
    if missing:
        pytest.skip("cannot resolve a venv to lend the fixture repo: "
                    + "; ".join(missing))
    return venv


PYPROJECT = """\
[project]
name = "fixture"
version = "0"
[tool.pytest.ini_options]
testpaths = ["tests"]
#: THE DOUBLING TRAP, REPRODUCED ON PURPOSE: the real tree carries `-q` here, so a
#: tool that adds its own runs at `-qq` and loses the summary. The fixture carries it
#: too, so the arms below are a real test of the `-o addopts=` repair.
addopts = "-q -p no:cacheprovider"
"""

T_ONE = "def test_a():\n    pass\n\n\ndef test_b():\n    pass\n"
T_TWO = "def test_c():\n    pass\n"


def git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)
    assert p.returncode == 0, f"git {' '.join(args)}: {p.stderr}"
    return p.stdout.strip()


@dataclass
class Fixture:
    """The throwaway repo and the two refs built in it."""
    repo: Path
    base: str
    head: str


@pytest.fixture
def fx(tmp_path: Path) -> Fixture:
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    #: the four src packages the tool puts on PYTHONPATH. They exist here so the
    #: tool's "where did you import from" probe has something to resolve INSIDE the
    #: extracted tree -- without them it would resolve the live venv's `.pth` files
    #: and the arm asserting the extraction won would be asserting nothing.
    for pkg in ("brain", "perception", "mind", "body"):
        d = repo / pkg / "src" / pkg
        d.mkdir(parents=True)
        (d / "__init__.py").write_text(f'"""fixture {pkg}"""\n')
    (repo / "pyproject.toml").write_text(PYPROJECT)
    (repo / "tests/test_one.py").write_text(T_ONE)
    (repo / "tests/test_two.py").write_text(T_TWO)
    #: THE WHOLE VENV, not just its interpreter: a venv python finds its prefix from
    #: the `pyvenv.cfg` BESIDE its bin/, so a lone symlinked binary resolves its
    #: prefix to the fixture and reports "No module named pytest".
    #: The SOURCE is the running venv (`sys.prefix`), not `REPO / ".venv"`, which
    #: does not exist in a worktree -- see `venv_to_symlink`.
    (repo / ".venv").symlink_to(venv_to_symlink())

    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")

    #: the head commit ADDS one test to one file and REMOVES one from another, so the
    #: net (+1-1 = 0) is the case a net-only reader would call "nothing changed".
    (repo / "tests/test_one.py").write_text(T_ONE + "\n\ndef test_new():\n    pass\n")
    (repo / "tests/test_two.py").write_text("# every test here was removed\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "head")
    head = git(repo, "rev-parse", "HEAD")
    return Fixture(repo=repo, base=base, head=head)


def run_tool(repo: Path, *args: str):
    p = subprocess.run([sys.executable, str(TOOL), "--repo", str(repo), *args],
                       capture_output=True, text=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return p.returncode, p.stdout + p.stderr


def test_THE_SAME_REF_TWICE_IS_REFUSED(fx):
    """178's fault, made unreachable: a tree against itself is 0 by construction.

    That zero is indistinguishable from a switch that did not happen, which is
    exactly what 178's `git stash || git checkout` printed as a clean 24/24.
    """
    rc, out = run_tool(fx.repo, fx.head, fx.head)
    assert rc == 3, out
    assert "SAME TREE OBJECT" in out
    #: and it refuses BEFORE doing any work, so it cannot print a number at all
    assert "collected" not in out


def test_TWO_DIFFERENT_REFS_WITH_THE_SAME_TREE_ARE_ALSO_REFUSED(fx):
    """The refusal is on the TREE, not on the ref spelling.

    An empty commit is a different commit with an identical tree; comparing by name
    would sail past it and measure one tree twice under two labels.
    """
    git(fx.repo, "commit", "-q", "--allow-empty", "-m", "empty")
    empty = git(fx.repo, "rev-parse", "HEAD")
    assert empty != fx.head
    rc, out = run_tool(fx.repo, fx.head, empty)
    assert rc == 3 and "SAME TREE OBJECT" in out, out


def test_A_SANITY_PATH_THAT_DID_NOT_MOVE_IS_REFUSED(fx):
    """The caller names what it believes changed; if it did not, the pair is wrong.

    Driven on this tool's FIRST REAL USE: reconciling 189's landing, the operator
    named `~2..~1`, which is the push-gate commit and not the one that added the
    tests, and this refusal caught it (results 192 section 3).
    """
    rc, out = run_tool(fx.repo, fx.base, fx.head,
                       "--sanity", "pyproject.toml")
    assert rc == 4, out
    assert "reads IDENTICALLY on both sides" in out
    assert "pyproject.toml" in out


def test_A_SANITY_PATH_THAT_MOVED_LETS_THE_RUN_PROCEED(fx):
    rc, out = run_tool(fx.repo, fx.base, fx.head,
                       "--sanity", "tests/test_one.py")
    assert rc == 0, out
    assert "DIFFERS" in out


def test_THE_DELTA_IS_PER_FILE_AND_A_ZERO_NET_STILL_SHOWS_THE_MOVEMENT(fx):
    """**The 183/185 fault: a net is not a reconciliation.**

    This fixture adds one test and removes one, so the NET IS ZERO while two files
    moved. A net-only reader reports "nothing changed"; the per-file read reports
    the truth. 8,748 against 8,750 was explained by one story and was really -12,
    +6 and +4 across three files.
    """
    rc, out = run_tool(fx.repo, fx.base, fx.head)
    assert rc == 0, out
    assert "+1  tests/test_one.py  (2 -> 3)" in out
    assert "-1  tests/test_two.py  (1 -> 0)" in out
    assert "NET +0" in out
    assert "sum to exactly this" in out


def test_THE_COUNT_IS_TAKEN_WITHOUT_THE_FLAG_DOUBLING_and_is_shown_non_zero(fx):
    """187's fault: the fixture's own `addopts` carries `-q`, so a tool adding one
    would run at `-qq` and collect a readable zero on both sides.

    The arm asserts a NON-ZERO total is printed for each side, which is the only
    thing that distinguishes a real reconciliation from two blind zeros that
    reconcile perfectly.
    """
    rc, out = run_tool(fx.repo, fx.base, fx.head)
    assert rc == 0, out
    assert "3 collected over 2 file(s)" in out, out   # base: 2 + 1
    assert "3 collected over 1 file(s)" in out, out   # head: 3 + 0


def test_IT_SAYS_WHERE_IT_IMPORTED_FROM_so_a_live_tree_resolution_is_visible(fx):
    """A worktree run that resolves the live tree passes for the wrong reason.

    The tool prints `brain.__file__` for each side; both must be inside that side's
    own extracted directory, never this repo.
    """
    rc, out = run_tool(fx.repo, fx.base, fx.head)
    assert rc == 0, out
    lines = [ln for ln in out.splitlines() if "imports from" in ln]
    assert len(lines) == 2, out
    for ln in lines:
        assert "/dev/shm/reconcile-" in ln, ln
        assert str(REPO) not in ln, f"resolved the LIVE tree: {ln}"


def test_AN_UNRESOLVABLE_REF_FAILS_LOUDLY(fx):
    rc, out = run_tool(fx.repo, "no-such-ref", fx.head)
    assert rc != 0 and "cannot resolve no-such-ref" in out


def test_A_TREE_THAT_COLLECTS_NOTHING_IS_AN_ERROR_not_a_zero(fx, tmp_path):
    """A zero on both sides reconciles perfectly and means the collector never ran.

    Built by committing a tree whose tests directory is empty, which is the shape a
    broken selector or a failed extraction produces.
    """
    for f in (fx.repo / "tests").glob("test_*.py"):
        f.unlink()
    git(fx.repo, "add", "-A")
    git(fx.repo, "commit", "-q", "-m", "no tests")
    empty = git(fx.repo, "rev-parse", "HEAD")
    rc, out = run_tool(fx.repo, fx.base, empty)
    assert rc != 0, out
    assert "COLLECTED NOTHING" in out

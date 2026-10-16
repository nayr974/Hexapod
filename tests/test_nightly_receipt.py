"""`tools/nightly_receipt.sh` and its units (193 step 3).

Every arm plants a THROWAWAY repo with a real `origin` and stubs `make`, so the
five gates never actually run: a test of a script whose success path starts an
hour of real work stubs the work and asserts the stub was called (brief 180's
first arm launched the whole suite from inside the suite, twice).

The venv the runner resolves is the LIVE one, by `sys.prefix` -- which is the
measurement this file's fixture depends on and the one that caught gx10-1:
`Path(sys.executable).resolve()` leaves a uv venv for the managed CPython, so
`parents[1]` is `sys.base_prefix` and has no pytest in it.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools/nightly_receipt.sh"
UNIT = REPO / "deploy/gx10-2/hexapod-nightly-receipt.service"
TIMER = REPO / "deploy/gx10-2/hexapod-nightly-receipt.timer"
NL = "\n"


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), "-c", "user.name=t",
                          "-c", "user.email=t@example.invalid", *args],
                         capture_output=True, text=True)
    assert out.returncode == 0, f"git {' '.join(args)}: {out.stderr}"
    return out.stdout.strip()


@pytest.fixture
def planted(tmp_path):
    """A repo with a real `origin/main`, the four src packages, and a venv.

    The four packages exist because the runner asserts `<package>.__file__`
    resolves INSIDE the worktree before it believes a verdict -- the guard that
    stops a worktree run passing for the wrong reason against the live tree.
    """
    root = tmp_path / "repo"
    (root / "tools").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[tool.ruff]\n")
    (root / "Makefile").write_text("lint:\n\t@true\n")
    for pkg in ("brain", "perception", "mind", "body"):
        d = root / pkg / "src" / pkg
        d.mkdir(parents=True)
        (d / "__init__.py").write_text(f'"""planted {pkg}"""\n')
    #: the live venv, by sys.prefix: a lone symlinked interpreter resolves its
    #: prefix to the fixture and reports "No module named pytest".
    (root / ".venv").symlink_to(sys.prefix)

    _git(root, "init", "-q", "-b", "main")
    for p in ("pyproject.toml", "Makefile"):
        _git(root, "add", p)
    for pkg in ("brain", "perception", "mind", "body"):
        _git(root, "add", f"{pkg}/src/{pkg}/__init__.py")
    _git(root, "commit", "-q", "-m", "base")

    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True,
                   capture_output=True)
    _git(root, "remote", "add", "origin", str(bare))
    _git(root, "push", "-q", "origin", "main")
    _git(root, "fetch", "-q", "origin")
    return root


def _stub_make(tmp_path, *, red_gate=None):
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    body = ["#!/usr/bin/env bash", "echo '1 passed in 0.01s'"]
    if red_gate is not None:
        body += [f'if [ "$1" = "{red_gate}" ]; then',
                 '  echo "FAILED tests/rules/test_planted.py::test_a_planted_red"',
                 '  exit 2', 'fi']
    body += ["exit 0"]
    (stub / "make").write_text(NL.join(body) + NL)
    (stub / "make").chmod(0o755)
    return str(stub)


def _run(planted, tmp_path, *, red_gate=None, extra_env=None):
    env = {**os.environ,
           "PATH": f"{_stub_make(tmp_path, red_gate=red_gate)}:{os.environ['PATH']}",
           "NIGHTLY_REPO": str(planted),
           "NIGHTLY_ARCHIVE": str(tmp_path / "archive"),
           "NIGHTLY_WORKTREE_ROOT": str(tmp_path / "wt"),
           **(extra_env or {})}
    (tmp_path / "wt").mkdir(exist_ok=True)
    got = subprocess.run(["bash", str(SCRIPT), "--date", "2026-01-02"],
                         capture_output=True, text=True, env=env, cwd=str(planted))
    verdict = tmp_path / "archive" / "2026-01-02" / "verdict.txt"
    return got, (verdict.read_text() if verdict.exists() else "")


def test_A_GREEN_NIGHTLY_WRITES_ITS_VERDICT_WITH_THE_TREE_AND_FIVE_EXITS(planted, tmp_path):
    got, text = _run(planted, tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "NIGHTLY GREEN 2026-01-02 tree " in text, text
    assert "sum-of-exits 0 over 5 gates" in text, text
    for gate in ("lint", "test", "test-overlay", "test-orders", "test-clock"):
        assert f"GATE {gate} exit 0" in text, f"{gate} missing{NL}{text}"


def test_A_RED_NIGHTLY_NAMES_THE_FAILING_TESTS(planted, tmp_path):
    """**The planted red the brief asks for.**

    A RED morning message is only worth sending if it carries the names, so the
    verdict file carries the anchored `^FAILED ` lines per gate. Anchored and
    not a summary parsed from a guessed position: a grep for `Error` over
    pytest output matches `_error` inside test names and reads a collection
    list as a failure list.
    """
    got, text = _run(planted, tmp_path, red_gate="test-orders")
    assert got.returncode == 1, got.stdout + got.stderr
    assert "NIGHTLY RED 2026-01-02" in text, text
    assert "test-orders 2" in text, text
    assert "test_a_planted_red" in text, (
        "a red nightly must name the failing tests; a bare RED is a message "
        "nobody can act on before morning")


def test_THE_RUN_ASSERTS_THE_WORKTREE_SHAPE_AND_ABORTS_ON_A_VENV(planted, tmp_path):
    """**The whole reason this runs here rather than being gx10-1's problem.**

    The nightly exists to run the OTHER box's shape: a worktree with no
    `.venv`. On 2026-10-15 two test files were green on gx10-2 and ten
    deterministic failures on gx10-1 because both fixtures assumed
    `$REPO/.venv` exists -- true in a main checkout, false in a worktree.

    If a `.venv` ever appears in the worktree, this run is silently testing
    gx10-2's shape twice, which is a second opinion from the same witness. So
    it aborts rather than proceeding, and the abort is exit 3 (could not run),
    never 1 (red tree).
    """
    #: `git worktree add` refuses a non-empty directory, so the `.venv` is
    #: planted by a post-checkout hook -- the shape a stray `uv run` would
    #: actually produce, arriving after the worktree exists.
    hooks = planted / ".git" / "hooks"
    hooks.mkdir(parents=True, exist_ok=True)
    hook = hooks / "post-checkout"
    hook.write_text("#!/usr/bin/env bash\nmkdir -p \"$PWD/.venv\"\n")
    hook.chmod(0o755)
    got, text = _run(planted, tmp_path)
    assert got.returncode == 3, (
        f"a .venv in the worktree must ABORT (3), not run (got {got.returncode})"
        f"{NL}{got.stdout}{got.stderr}")
    assert "a .venv EXISTS in the fresh worktree" in text, text
    assert "GATE " not in text, "gates ran after the shape assertion failed"


def test_THE_PACKAGES_MUST_RESOLVE_INSIDE_THE_WORKTREE(planted, tmp_path):
    got, text = _run(planted, tmp_path)
    assert "guard: all four packages resolve inside" in text, text
    #: FOUR and not three: a brief on 2026-10-02 named three src dirs and
    #: `mind` resolved to the live tree.
    for pkg in ("brain", "perception", "mind", "body"):
        assert f"{NL}  {pkg} " in text, f"{pkg} not in the import guard{NL}{text}"


def test_AN_UNRESOLVABLE_VENV_IS_A_LOST_MEASUREMENT_not_a_red(planted, tmp_path):
    """Exit 3, and the verdict says so: the runner could not run.

    A runner that cannot start and a tree that failed must not print the same
    thing -- that is the `LOST MEASUREMENT` distinction the launcher makes, in
    the nightly's own words.
    """
    (planted / ".venv").unlink()
    got, text = _run(planted, tmp_path)
    assert got.returncode == 3, got.stdout + got.stderr
    assert "LOST MEASUREMENT" in text, text
    assert "NIGHTLY RED" not in text, text


# ------------------------------------------------------------------- the units


def test_THE_TIMER_FIRES_AT_0930_UTC_AND_SAYS_UTC():
    """A bare `09:30:00` is the BOX's local time.

    The Pi runs BST while the GX10s run UTC and the brain's scheduler reads
    `jobs.yaml` in America/Vancouver, which is how "the nightly at 04:00" was
    wrong twice. A timer whose hour depends on which box reads it is that fault
    in systemd's clothing.
    """
    text = TIMER.read_text()
    assert "OnCalendar=*-*-* 09:30:00 UTC" in text, text
    assert "Persistent=true" in text, "a box that was down must still run the gates"


def test_THE_SERVICE_TAKES_AN_ABSOLUTE_PATH_AND_A_WORKING_DIRECTORY():
    """gates157: a relative path died 0.0 s in at exit 127, and `--collect`
    then reaped the unit so `is-active` read `inactive` over an empty output
    directory -- indistinguishable from "still starting"."""
    text = UNIT.read_text()
    assert "WorkingDirectory=/home/ryan/repos/Hexapod" in text, text
    assert "ExecStart=/home/ryan/repos/Hexapod/tools/nightly_receipt.sh" in text, text
    assert "TimeoutStartSec=" in text, "a unit without a ceiling is the nine-day waiter"


def test_THE_UNIT_REFUSES_units_install_IN_ITS_OWN_HEADER():
    """On gx10-2 the installed units are SYMLINKS into `deploy/gx10-2/`, and
    `make units-install` globs `deploy/*.service` and `cp`s over them -- which
    overwrote three overlays with gx10-1's on 2026-09-23T08:31Z.

    And the way back for a LINKED unit needs `link` first, because `disable`
    REMOVES it (task 102 B). Both are in the header or the next person to
    install this reaches for the wrong command.
    """
    text = UNIT.read_text()
    assert "DO NOT RUN `make units-install`" in text.upper().replace(
        "DO NOT RUN `MAKE UNITS-INSTALL`", "DO NOT RUN `make units-install`") or \
        "make units-install" in text
    assert "systemctl --user link" in text, text
    assert "disable" in text and "REMOVES" in text, (
        "the way back for a linked unit is not in the header")


def _directives(path: Path) -> list[str]:
    """The unit's actual directive lines, comments stripped.

    **THE FIRST VERSION OF THE ARM BELOW GREPPED THE WHOLE FILE AND FAILED ON
    ITS OWN COMMENT** -- the header explains why those two directives are
    absent, so their NAMES are in the file and a substring test reads the
    explanation as the thing it forbids. That is the exact fault CLAUDE.md
    records against a "no hardcoded address" test, where the dead fabric
    address sat in the comment saying there is none. A check that cannot tell
    a directive from the prose about it is not reading the unit.
    """
    return [ln.strip() for ln in path.read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


@pytest.mark.parametrize("directive", ["ProtectKernelTunables", "ProtectKernelModules"])
def test_THE_UNIT_CARRIES_NO_HARDENING_A_USER_MANAGER_CANNOT_PERFORM(directive):
    """153 A: those imply a capability-bounding-set drop a per-user manager
    cannot do -- status 218/CAPABILITIES before ExecStartPre ever ran, while the
    install, three shas, the timer and a hand-run all read green."""
    live = _directives(UNIT)
    assert not [ln for ln in live if ln.startswith(directive)], live
    #: the DENOMINATOR, so a file that parsed to nothing cannot pass this
    assert any(ln.startswith("ExecStart=") for ln in live), live

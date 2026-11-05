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


def _stub_make(tmp_path, *, red_gate=None, logs=None):
    """`logs`, when given, is {gate: (log text, exit)}: the stub prints that
    gate's text and exits with its code, so a red run can carry the SHAPE of
    a real night's logs rather than one planted line."""
    stub = tmp_path / "bin"
    stub.mkdir(exist_ok=True)
    body = ["#!/usr/bin/env bash"]
    if logs:
        src = tmp_path / "stub-logs"
        src.mkdir(exist_ok=True)
        for gate, (text, rc) in logs.items():
            (src / gate).write_text(text)
            body += [f'if [ "$1" = "{gate}" ]; then cat "{src / gate}"; exit {rc}; fi']
    body += ["echo '1 passed in 0.01s'"]
    if red_gate is not None:
        body += [f'if [ "$1" = "{red_gate}" ]; then',
                 '  echo "FAILED tests/rules/test_planted.py::test_a_planted_red"',
                 '  exit 2', 'fi']
    body += ["exit 0"]
    (stub / "make").write_text(NL.join(body) + NL)
    (stub / "make").chmod(0o755)
    return str(stub)


def _run(planted, tmp_path, *, red_gate=None, extra_env=None, logs=None):
    env = {**os.environ,
           "PATH": f"{_stub_make(tmp_path, red_gate=red_gate, logs=logs)}:{os.environ['PATH']}",
           "NIGHTLY_REPO": str(planted),
           "NIGHTLY_ARCHIVE": str(tmp_path / "archive"),
           "NIGHTLY_WORKTREE_ROOT": str(tmp_path / "wt"),
           #: PINNED, SET-BUT-EMPTY: without it every arm below reads whatever
           #: units THIS BOX is running, and inside a FULL receipt that is the
           #: receipt itself -- 5 of these arms went red in gates246 for no reason
           #: of their own. An arm about the nightly's verdict must not depend on
           #: the box being idle while it runs.
           "NIGHTLY_GATES_PROBE": "",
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


#: 362 (4): THE SHAPE OF 2026-11-05's LOGS, by gate. `make test` runs `-q -rs`,
#: so its log has NO `FAILED ` line, only the section header; `test-orders`
#: prints the anchored `FAILED <id>` line once per order (three); `test-clock`
#: lists each unexpected id indented two spaces under every offset.
ID_F = ("tests/test_push_gate.py::"
        "test_353_A_CEILING_CONTAINING_THE_NIGHTLYS_ELAPSE_WAITS_FOR_ITS_RUN_TO_FINISH[failed]")
ID_I = ID_F.replace("[failed]", "[inactive]")


def _night_logs(ids):
    names = [i.split("::", 1)[1] for i in ids]
    test = ("=================================== FAILURES ===================================" + NL
            + NL.join(f"_ {n} _" + NL + "E   AssertionError" for n in names) + NL
            + f"{len(ids)} failed, 9 passed in 1.00s" + NL)
    orders = (NL.join(f"FAILED {i} - AssertionError: x" for i in ids) + NL) * 3
    clock = "".join(
        f"=== +{d} days ===" + NL + "".join(f"  {i}" + NL for i in ids)
        + f"  {len(ids)} CALENDAR FINDING(S): a literal the clock has walked past" + NL
        for d in (30, 180, 400))
    return {"test": (test, 2), "test-orders": (orders, 2), "test-clock": (clock, 2)}


def _red_line(text):
    lines = [ln for ln in text.splitlines() if ln.startswith("NIGHTLY RED ")]
    assert len(lines) == 1, text
    return lines[0]


def test_362_THE_RED_SUMMARY_LINE_NAMES_EACH_FAILING_ID_ONCE(planted, tmp_path):
    """**A RED NIGHTLY SAYS WHAT IS RED WITHOUT A LOG READ.** On 2026-11-05
    the two ids were in the archive six times over and NOT in the one line a
    morning reader reads. Here the same three-gate shape: the summary line
    carries both ids, each exactly once, in the full `file::name[param]` form
    even where a gate (`test`) printed only the bare name. FAILS on the
    pre-362 runner, whose summary line names no test."""
    got, text = _run(planted, tmp_path, logs=_night_logs([ID_F, ID_I]))

    assert got.returncode == 1, got.stdout + got.stderr
    line = _red_line(text)
    assert "sum-of-exits 6 over 5 gates" in line, line
    assert "failing 2 distinct:" in line, line
    tail = line.split("failing 2 distinct:", 1)[1].split()
    assert tail == [ID_F, ID_I], line


def test_362_THE_RED_SUMMARY_LINE_STOPS_AT_FIVE_AND_SAYS_HOW_MANY_MORE(
        planted, tmp_path):
    ids = [f"tests/test_x.py::test_{k}" for k in range(7)]
    got, text = _run(planted, tmp_path, logs=_night_logs(ids))

    assert got.returncode == 1, got.stdout + got.stderr
    line = _red_line(text)
    assert "failing 7 distinct, first 5:" in line, line
    assert line.split("first 5:", 1)[1].split() == ids[:5] + ["(+2", "more)"], line


def test_362_A_RED_WITH_NO_NAMED_ID_SAYS_SO_AND_A_GREEN_NAMES_NONE(planted, tmp_path):
    got, text = _run(planted, tmp_path, logs={"lint": ("ruff: E501" + NL, 1)})
    assert got.returncode == 1, got.stdout + got.stderr
    assert "failing: no test id in the gate logs" in _red_line(text), text

    g = tmp_path / "green"
    g.mkdir()
    green, gtext = _run(planted, g)
    assert green.returncode == 0, green.stdout + green.stderr
    assert "failing" not in [ln for ln in gtext.splitlines()
                             if ln.startswith("NIGHTLY GREEN ")][0], gtext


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


# --------------------------------------------------------------------------
# 246 step 5: the nightly yields to a receipt on the same box.
# --------------------------------------------------------------------------

def _nightly_skip_run(tmp_path, probe):
    env = {**os.environ,
           "NIGHTLY_ARCHIVE": str(tmp_path / "arch"),
           "NIGHTLY_GATES_PROBE": probe}
    return subprocess.run(["bash", str(SCRIPT), "--date", "2026-01-02"],
                          capture_output=True, text=True, env=env)


def test_A_RECEIPT_ON_THIS_BOX_MAKES_THE_NIGHTLY_YIELD(tmp_path):
    """**MEASURED: gates242c, exit 97 at 4 min 48 s.**

    This box's nightly timer fires 09:30Z and `job_grid.py` enumerates the brain's
    cron only, so the grid has nothing to say about it. A receipt armed across that
    hour was voided by its own mid-gate census -- correctly, two pytest trees were
    running, and the census is the detector of LAST resort: it costs the whole
    receipt. The collision is refused at the cheap end instead, and the nightly is
    the one that yields, because a receipt is a window someone is holding origin for.
    """
    got = _nightly_skip_run(tmp_path, "gates248.service")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "NIGHTLY SKIPPED" in got.stdout, got.stdout
    assert "gates248.service" in got.stdout, got.stdout
    #: NOTHING WAS RUN: the skip is before the worktree, so no verdict line claims a
    #: tree was tested. A skip that still printed GREEN or RED would be worse than
    #: the collision.
    assert "NIGHTLY GREEN" not in got.stdout, got.stdout
    assert "NIGHTLY RED" not in got.stdout, got.stdout


def test_THE_SKIP_IS_ITS_OWN_VERDICT_WORD_AND_NOT_A_SILENT_SUCCESS(tmp_path):
    """Exit 0 with a NAMED third state. The verdict is read from this log, never from
    the unit's `Result=` (CLAUDE.md, task 112 C.8): `Result=success` is the struct
    default of a collected unit, so a skip that printed nothing would be
    indistinguishable from a green night in every reading anyone takes."""
    got = _nightly_skip_run(tmp_path, "gates282.service gates282b.service")
    assert got.returncode == 0
    #: BOTH units named: "a receipt is running" without saying which is a sentence a
    #: reader cannot act on.
    assert "gates282.service gates282b.service" in got.stdout, got.stdout
    verdicts = [ln for ln in got.stdout.splitlines() if ln.startswith("NIGHTLY ")]
    assert any(ln.startswith("NIGHTLY SKIPPED") for ln in verdicts), verdicts


def test_NO_RECEIPT_RUNNING_DOES_NOT_TAKE_THE_SKIP_BRANCH(tmp_path):
    """The negative control. An empty probe must reach the real work, or this guard
    would silently disable every nightly on the box -- the failure mode that looks
    exactly like success in the archive, because no verdict file would say otherwise.
    Driven only as far as the branch: the arm asserts the skip did NOT happen, and
    lets the run fail afterwards for its own reasons in a sandbox with no git repo.
    """
    got = _nightly_skip_run(tmp_path, "")
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "NIGHTLY start" in got.stdout, got.stdout


def _nightly_live_probe_run(tmp_path, units):
    """Run with `NIGHTLY_GATES_PROBE` UNSET and a STUB `systemctl` on `PATH`.

    The default branch -- the one every real night takes -- had no arm at all: both
    existing step-5 arms inject the probe and so never reach the `systemctl` read,
    its `--state=active` filter or the `awk` that takes column 1. A stub is the only
    hermetic way in, because the live read's answer is whatever the box is doing.
    """
    stub = tmp_path / "probebin"
    stub.mkdir()
    (stub / "systemctl").write_text(
        "#!/usr/bin/env bash\n"
        #: THE UNIT NAME IS COLUMN 1 OF A `--no-legend` LISTING, and the rest of the
        #: row is what the `awk` has to drop. A stub printing the bare name would
        #: pass over an `awk` that took the whole line.
        f"printf '%s'  {units!r}\n")
    (stub / "systemctl").chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k != "NIGHTLY_GATES_PROBE"}
    env["PATH"] = f"{stub}:{os.environ['PATH']}"
    env["NIGHTLY_ARCHIVE"] = str(tmp_path / "arch")
    return subprocess.run(["bash", str(SCRIPT), "--date", "2026-01-02"],
                          capture_output=True, text=True, env=env)


def test_THE_DEFAULT_PROBE_IS_THE_LIVE_SYSTEMCTL_READ_AND_IT_YIELDS(tmp_path):
    """Unset variable, a listing with one active unit: the nightly yields and names
    it. This is the branch the timer takes at 09:30Z; the injected-probe arms above
    prove the yielding, not the reading."""
    got = _nightly_live_probe_run(
        tmp_path, "gates291.service   loaded active running four gates\n")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "NIGHTLY SKIPPED" in got.stdout, got.stdout
    #: COLUMN 1 ONLY: the description words from the stub's row must not reach the
    #: verdict line, or the `awk` is not doing the job the probe claims it does.
    assert "gates291.service" in got.stdout, got.stdout
    assert "loaded active running" not in got.stdout, got.stdout


def test_THE_DEFAULT_PROBE_WITH_AN_EMPTY_LISTING_REACHES_THE_WORK(tmp_path):
    """The negative control for the LIVE branch, distinct from the injected one: an
    idle box prints no rows, `awk` emits nothing, and the nightly proceeds. Without
    this, a `systemctl` invocation that errored out would also look like 'idle' --
    and that is the shape that silently disables every night."""
    got = _nightly_live_probe_run(tmp_path, "")
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "NIGHTLY start" in got.stdout, got.stdout


def test_AN_EMPTY_OVERRIDE_IS_HONOURED_AND_IS_NOT_READ_AS_UNSET(tmp_path):
    """**The fault this arm is named for cost 6 reds in gates246.** The probe tested
    `-n "${NIGHTLY_GATES_PROBE-}"`, which cannot tell an empty override from no
    override, so an arm asking for 'no receipt is running' silently got the live
    read instead. Driven with a stub `systemctl` that WOULD yield if consulted: the
    empty override must win over it, which `-n` could never do."""
    stub = tmp_path / "probebin"
    stub.mkdir()
    (stub / "systemctl").write_text(
        "#!/usr/bin/env bash\nprintf '%s' 'gates999.service loaded active running x\n'\n")
    (stub / "systemctl").chmod(0o755)
    env = {**os.environ,
           "PATH": f"{stub}:{os.environ['PATH']}",
           "NIGHTLY_ARCHIVE": str(tmp_path / "arch"),
           "NIGHTLY_GATES_PROBE": ""}
    got = subprocess.run(["bash", str(SCRIPT), "--date", "2026-01-02"],
                         capture_output=True, text=True, env=env)
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "gates999.service" not in got.stdout, got.stdout

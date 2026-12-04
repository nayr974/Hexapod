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

import ast
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "tools/nightly_receipt.sh"
UNIT = REPO / "deploy/gx10-2/hexapod-nightly-receipt.service"
TIMER = REPO / "deploy/gx10-2/hexapod-nightly-receipt.timer"
NL = "\n"

#: 410: every arm's ceiling. The real five-gate nightly takes the better part of an
#: hour, so an arm that ever reaches it again FAILS here in 30 s instead of hanging
#: the suite inside a nested nightly. Every arm below finishes in well under one.
RUN_CEILING_S = 30
#: the marker `_stub_make` writes, which is how the guard tells a stub from `make`
STUB_MAKE_MARK = "# 410: a STUB make; the five gates never run"


class RealWorkRefused(AssertionError):
    """The 410 guard: this arm would run the REAL nightly work."""


def _refuse_the_real_work(env) -> None:
    """**410 (2): FAIL FAST, WITH THE REASON, BEFORE ANY ARM CAN REACH THE REAL WORK.**

    Two arms drove the probe's "no receipt" branch with no `NIGHTLY_REPO` and the
    real `make` on `PATH`, so in a worktree with its own `.venv` that branch WAS
    the nightly: fetch, a /dev/shm worktree, five real gates, each a `make test`
    that collected this file again -- nested nightlies, and the suite hung. An
    arm may reach the script only in one of two shapes:

      * the work's DOUBLE is installed (`NIGHTLY_WORK_DOUBLE`, a file), so the
        real `_nightly_work` is never called; or
      * the work runs for real against a PLANTED repo (not this one) with a
        STUB `make` first on `PATH`, so the gates are the stub's.
    """
    double = env.get("NIGHTLY_WORK_DOUBLE")
    if double is not None:
        if not Path(double).is_file():
            raise RealWorkRefused(
                f"410 GUARD: NIGHTLY_WORK_DOUBLE={double!r} is not a file, so the "
                "double is not installed")
        return
    repo = env.get("NIGHTLY_REPO")
    if not repo or Path(repo).resolve() == REPO.resolve():
        raise RealWorkRefused(
            "410 GUARD: this arm would reach the REAL nightly work (no "
            "NIGHTLY_WORK_DOUBLE, and NIGHTLY_REPO is "
            f"{'unset' if not repo else 'this repo'}): with a `.venv` in this "
            "worktree that is five real gates inside the suite. Install the "
            "double (`_routing_env`) or plant a repo and stub `make` (`_run`).")
    make = shutil.which("make", path=env.get("PATH", ""))
    if not make or STUB_MAKE_MARK not in Path(make).read_text(errors="replace"):
        raise RealWorkRefused(
            f"410 GUARD: the work would run against {repo} with `make` = {make}, "
            "which is not `_stub_make`'s stub, so the five gates would be real.")


def _nightly(env, *, cwd=None, args=("--date", "2026-01-02")):
    """THE ONE PLACE THIS FILE STARTS THE SCRIPT (410): guarded, and under a ceiling.
    `args` is the argv after the script (661's arms pass `--derive-timeout`)."""
    _refuse_the_real_work(env)
    return subprocess.run(["bash", str(SCRIPT), *args],
                          capture_output=True, text=True, env=env,
                          cwd=None if cwd is None else str(cwd),
                          timeout=RUN_CEILING_S)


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
    body = ["#!/usr/bin/env bash", STUB_MAKE_MARK,
            #: 661: where each gate's TMPDIR was, and a file written into it.
            'if [ -n "${MAKE_TMPDIR_LOG:-}" ]; then echo "${TMPDIR:-}" >> "$MAKE_TMPDIR_LOG";'
            ' : > "${TMPDIR:-/nonexistent}/written-by-$1"; fi']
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
    got = _nightly(env, cwd=planted)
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


def test_RCPT8_A_STALE_CHECKOUT_HANDS_THE_RUN_TO_ORIGIN_MAINS_RUNNER(planted, tmp_path):
    """**MEASURED: 2026-12-04's nightly ended RED at 11:20:40Z with no
    `NIGHTLY-VERDICT` line.** The unit runs the main CHECKOUT's copy of this script,
    and that checkout was 34 commits behind origin/main, before 776's verdict line.
    So the runner origin/main carries must be the one that runs: planted here as a
    stand-in that prints a marker and a verdict line, and the checkout's copy (this
    file's SCRIPT) must exec it rather than run its own body.
    """
    stand_in = (
        "#!/usr/bin/env bash\n"
        'echo "ORIGIN-MAIN RUNNER handed=${NIGHTLY_HANDED_OFF:-unset} args=$*"\n'
        'echo "NIGHTLY-VERDICT result=RED date=2026-01-02 gates=test:1 head=- tree=- failing=-"\n'
        "exit 1\n")
    (planted / "tools" / "nightly_receipt.sh").write_text(stand_in)
    _git(planted, "add", "tools/nightly_receipt.sh")
    _git(planted, "commit", "-q", "-m", "a newer runner on main")
    _git(planted, "push", "-q", "origin", "main")
    _git(planted, "reset", "-q", "--hard", "HEAD~1")  # the checkout is stale again
    got, _ = _run(planted, tmp_path)
    assert "ORIGIN-MAIN RUNNER handed=" in got.stdout, got.stdout + got.stderr
    assert "handed=unset" not in got.stdout, got.stdout
    assert "args=--date 2026-01-02" in got.stdout, got.stdout
    assert "NIGHTLY-VERDICT result=RED" in got.stdout, got.stdout
    assert got.returncode == 1, got.stdout + got.stderr
    head = _git(planted, "rev-parse", "origin/main")
    kept = tmp_path / "archive" / "2026-01-02" / f"runner-{head}" / "tools" / "nightly_receipt.sh"
    assert kept.read_text() == stand_in


def test_RCPT8_A_RUNNER_MATCHING_ORIGIN_MAIN_IS_NOT_HANDED_OFF(planted, tmp_path):
    """The hand-off happens once and only on a difference: origin/main carrying
    THIS script runs this script's own body, and the verdict names the runner."""
    #: the bytes of this checkout's runner, read by path (the 410 guard reads `SCRIPT`)
    runner = (REPO / "tools/nightly_receipt.sh").read_bytes()
    (planted / "tools" / "nightly_receipt.sh").write_bytes(runner)
    _git(planted, "add", "tools/nightly_receipt.sh")
    _git(planted, "commit", "-q", "-m", "the same runner")
    _git(planted, "push", "-q", "origin", "main")
    got, text = _run(planted, tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "handing off" not in got.stdout, got.stdout
    assert "runner: " in text and "no hand-off" in text, text
    assert "NIGHTLY-VERDICT result=GREEN" in text, text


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

#: 410: THE WORK'S DOUBLE. These arms prove the probe's ROUTING, so the work the
#: routing reaches is replaced at its own seam -- `_nightly_work`, the same name
#: and the production signature (DATE OUT) -- by a file the script sources before
#: its probe runs. The double records its arguments and exits 0; it starts no gate,
#: no model call and no store write.
DOUBLE_INSTALLED = "410 DOUBLE installed before the probe"
DOUBLE_REACHED = "410 DOUBLE reached"


def _work_double(tmp_path) -> tuple[Path, Path]:
    calls = tmp_path / "work-calls"
    double = tmp_path / "work-double.sh"
    double.write_text(
        "# sourced by tools/nightly_receipt.sh (410)\n"
        #: INSTALLED BEFORE THE PROBE: `_active_gates` is the probe's result, so
        #: if it exists the double came too late to say what the routing did.
        'if [ -n "${_active_gates+x}" ]; then\n'
        '  echo "410 DOUBLE installed AFTER the probe ran"; exit 98\n'
        "fi\n"
        f'echo "{DOUBLE_INSTALLED}"\n'
        "_nightly_work() {\n"
        f'  printf \'%s\\n\' "$#" "$@" > {shlex.quote(str(calls))}\n'
        f'  echo "{DOUBLE_REACHED}"\n'
        "  exit 0\n"
        "}\n")
    return double, calls


def _tripwire(tmp_path) -> tuple[Path, Path]:
    """A repo whose `.venv/bin/python` and whose `git` are TRIPWIRES.

    The real work's first two acts are the venv read and the fetch. Pointing
    `NIGHTLY_REPO` and `NIGHTLY_GIT` here means that if the double is ever NOT
    in place -- the pre-410 script, which ignores it -- the real work starts,
    trips the wire and aborts at exit 3 in milliseconds: the hazard SHOWN, never
    run. It is what made these arms safe to watch fail first.
    """
    wire = tmp_path / "REAL-WORK-REACHED"
    repo = tmp_path / "tripwire-repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    script = f"#!/usr/bin/env bash\necho \"$0 $*\" >> {shlex.quote(str(wire))}\nexit 1\n"
    for p in (repo / ".venv" / "bin" / "python", repo / "git"):
        p.write_text(script)
        p.chmod(0o755)
    return repo, wire


def _routing_env(tmp_path, base=None):
    """The env of an arm about the probe's routing: double installed, tripwires set."""
    double, calls = _work_double(tmp_path)
    repo, wire = _tripwire(tmp_path)
    env = {**(os.environ if base is None else base),
           "NIGHTLY_ARCHIVE": str(tmp_path / "arch"),
           "NIGHTLY_REPO": str(repo),
           "NIGHTLY_GIT": str(repo / "git"),
           "NIGHTLY_WORKTREE_ROOT": str(tmp_path / "wt"),
           "NIGHTLY_WORK_DOUBLE": str(double)}
    return env, calls, wire


def _assert_the_double_was_the_work(tmp_path, got, calls, wire):
    """The double reached with what the probe routed, and the real work never."""
    assert not wire.exists(), (
        "the REAL nightly work started (the tripwire fired): " + wire.read_text())
    assert DOUBLE_INSTALLED in got.stdout, got.stdout + got.stderr
    assert DOUBLE_REACHED in got.stdout, got.stdout + got.stderr
    assert got.returncode == 0, got.stdout + got.stderr
    #: THE PRODUCTION SIGNATURE: two arguments, the date and its archive dir.
    assert calls.read_text().splitlines() == [
        "2", "2026-01-02", str(tmp_path / "arch" / "2026-01-02")], calls.read_text()
    #: installed BEFORE the probe, and the probe ran before the work
    out = got.stdout
    assert out.index(DOUBLE_INSTALLED) < out.index(DOUBLE_REACHED), out


def _assert_the_double_was_not_reached(got, calls, wire):
    assert not wire.exists(), wire.read_text()
    assert DOUBLE_INSTALLED in got.stdout, got.stdout + got.stderr
    assert DOUBLE_REACHED not in got.stdout, got.stdout
    assert not calls.exists(), calls.read_text()


def _nightly_skip_run(tmp_path, probe):
    env, calls, wire = _routing_env(tmp_path)
    env["NIGHTLY_GATES_PROBE"] = probe
    return _nightly(env), calls, wire


def test_A_RECEIPT_ON_THIS_BOX_MAKES_THE_NIGHTLY_YIELD(tmp_path):
    """**MEASURED: gates242c, exit 97 at 4 min 48 s.**

    This box's nightly timer fires 09:30Z and `job_grid.py` enumerates the brain's
    cron only, so the grid has nothing to say about it. A receipt armed across that
    hour was voided by its own mid-gate census -- correctly, two pytest trees were
    running, and the census is the detector of LAST resort: it costs the whole
    receipt. The collision is refused at the cheap end instead, and the nightly is
    the one that yields, because a receipt is a window someone is holding origin for.
    """
    got, calls, wire = _nightly_skip_run(tmp_path, "gates248.service")
    assert got.returncode == 0, got.stdout + got.stderr
    _assert_the_double_was_not_reached(got, calls, wire)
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
    got, calls, wire = _nightly_skip_run(tmp_path, "gates282.service gates282b.service")
    assert got.returncode == 0
    _assert_the_double_was_not_reached(got, calls, wire)
    #: BOTH units named: "a receipt is running" without saying which is a sentence a
    #: reader cannot act on.
    assert "gates282.service gates282b.service" in got.stdout, got.stdout
    verdicts = [ln for ln in got.stdout.splitlines() if ln.startswith("NIGHTLY ")]
    assert any(ln.startswith("NIGHTLY SKIPPED") for ln in verdicts), verdicts


def test_NO_RECEIPT_RUNNING_DOES_NOT_TAKE_THE_SKIP_BRANCH(tmp_path):
    """The negative control. An empty probe must reach the real work, or this guard
    would silently disable every nightly on the box -- the failure mode that looks
    exactly like success in the archive, because no verdict file would say otherwise.
    Driven only as far as the branch, which is now `_nightly_work`'s DOUBLE (410):
    this arm used to let the run "fail afterwards for its own reasons", and with a
    `.venv` in the worktree there was no failure -- the real nightly ran.
    """
    got, calls, wire = _nightly_skip_run(tmp_path, "")
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "NIGHTLY start" in got.stdout, got.stdout
    _assert_the_double_was_the_work(tmp_path, got, calls, wire)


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
    env, calls, wire = _routing_env(
        tmp_path, {k: v for k, v in os.environ.items() if k != "NIGHTLY_GATES_PROBE"})
    env["PATH"] = f"{stub}:{os.environ['PATH']}"
    return _nightly(env), calls, wire


def test_THE_DEFAULT_PROBE_IS_THE_LIVE_SYSTEMCTL_READ_AND_IT_YIELDS(tmp_path):
    """Unset variable, a listing with one active unit: the nightly yields and names
    it. This is the branch the timer takes at 09:30Z; the injected-probe arms above
    prove the yielding, not the reading."""
    got, calls, wire = _nightly_live_probe_run(
        tmp_path, "gates291.service   loaded active running four gates\n")
    assert got.returncode == 0, got.stdout + got.stderr
    _assert_the_double_was_not_reached(got, calls, wire)
    assert "NIGHTLY SKIPPED" in got.stdout, got.stdout
    #: COLUMN 1 ONLY: the description words from the stub's row must not reach the
    #: verdict line, or the `awk` is not doing the job the probe claims it does.
    assert "gates291.service" in got.stdout, got.stdout
    assert "loaded active running" not in got.stdout, got.stdout


def test_THE_DEFAULT_PROBE_WITH_AN_EMPTY_LISTING_REACHES_THE_WORK(tmp_path):
    """The negative control for the LIVE branch, distinct from the injected one: an
    idle box prints no rows, `awk` emits nothing, and the nightly proceeds. Without
    this, a `systemctl` invocation that errored out would also look like 'idle' --
    and that is the shape that silently disables every night.

    **410: "reaches the work" is now ASSERTED, against the work's double.** Before,
    this arm ran the real nightly whenever the worktree had its own `.venv`, and
    the suite hung inside it. FAILS on the pre-410 script, which ignores the double:
    the tripwire repo's venv read fires and the double is never reached."""
    got, calls, wire = _nightly_live_probe_run(tmp_path, "")
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "NIGHTLY start" in got.stdout, got.stdout
    _assert_the_double_was_the_work(tmp_path, got, calls, wire)


def test_AN_EMPTY_OVERRIDE_IS_HONOURED_AND_IS_NOT_READ_AS_UNSET(tmp_path):
    """**The fault this arm is named for cost 6 reds in gates246.** The probe tested
    `-n "${NIGHTLY_GATES_PROBE-}"`, which cannot tell an empty override from no
    override, so an arm asking for 'no receipt is running' silently got the live
    read instead. Driven with a stub `systemctl` that WOULD yield if consulted: the
    empty override must win over it, which `-n` could never do.

    410: the branch the empty override takes is the work, so the work is the
    double, and the arm asserts the double was reached with the routed date."""
    stub = tmp_path / "probebin"
    stub.mkdir()
    (stub / "systemctl").write_text(
        "#!/usr/bin/env bash\nprintf '%s' 'gates999.service loaded active running x\n'\n")
    (stub / "systemctl").chmod(0o755)
    env, calls, wire = _routing_env(tmp_path)
    env["PATH"] = f"{stub}:{os.environ['PATH']}"
    env["NIGHTLY_GATES_PROBE"] = ""
    got = _nightly(env)
    assert "NIGHTLY SKIPPED" not in got.stdout, got.stdout
    assert "gates999.service" not in got.stdout, got.stdout
    _assert_the_double_was_the_work(tmp_path, got, calls, wire)


# --------------------------------------------------------------------------
# 410 (2): the guard. No arm in this file reaches the real nightly work.
# --------------------------------------------------------------------------

def _no_subprocess(monkeypatch):
    started = []
    monkeypatch.setattr(subprocess, "run",
                        lambda *a, **k: started.append(a) or pytest.fail(
                            "the guard let a subprocess start: " + repr(a)))
    return started


def test_410_THE_GUARD_REFUSES_AN_ARM_WITH_NO_DOUBLE_BEFORE_ANYTHING_STARTS(
        tmp_path, monkeypatch):
    """**The shape of the two hung arms, refused with the reason, before a process.**
    The env the pre-410 arms built: the real repo, the real `make`, no double."""
    env = {**os.environ, "NIGHTLY_ARCHIVE": str(tmp_path / "arch"),
           "NIGHTLY_GATES_PROBE": ""}
    env.pop("NIGHTLY_WORK_DOUBLE", None)
    env.pop("NIGHTLY_REPO", None)
    started = _no_subprocess(monkeypatch)
    with pytest.raises(RealWorkRefused, match="would reach the REAL nightly work"):
        _nightly(env)
    #: and NIGHTLY_REPO pointing at this repo is the same thing said explicitly
    with pytest.raises(RealWorkRefused, match="NIGHTLY_REPO is this repo"):
        _nightly({**env, "NIGHTLY_REPO": str(REPO)})
    assert started == []


def test_410_THE_GUARD_REFUSES_A_DOUBLE_THAT_IS_NOT_INSTALLED(tmp_path, monkeypatch):
    env, _calls, _wire = _routing_env(tmp_path)
    env["NIGHTLY_WORK_DOUBLE"] = str(tmp_path / "no-such-double.sh")
    started = _no_subprocess(monkeypatch)
    with pytest.raises(RealWorkRefused, match="double is not installed"):
        _nightly(env)
    assert started == []


def test_410_THE_GUARD_REFUSES_A_PLANTED_REPO_WITH_THE_REAL_MAKE(planted, tmp_path,
                                                                 monkeypatch):
    """A planted repo is not enough: the gates are `make`'s, so `make` must be the
    stub. The planted arms' own env, with the stub taken off `PATH`."""
    env = {**os.environ, "NIGHTLY_REPO": str(planted),
           "NIGHTLY_ARCHIVE": str(tmp_path / "archive")}
    env.pop("NIGHTLY_WORK_DOUBLE", None)
    started = _no_subprocess(monkeypatch)
    with pytest.raises(RealWorkRefused, match="not `_stub_make`'s stub"):
        _nightly(env)
    assert started == []


def test_410_THE_GUARD_PASSES_THE_TWO_SHAPES_IT_ALLOWS(planted, tmp_path):
    """The negative control: the guard is not a wall every arm hits."""
    env, _calls, _wire = _routing_env(tmp_path)
    _refuse_the_real_work(env)
    planted_env = {**os.environ, "NIGHTLY_REPO": str(planted),
                   "PATH": f"{_stub_make(tmp_path)}:{os.environ['PATH']}"}
    planted_env.pop("NIGHTLY_WORK_DOUBLE", None)
    _refuse_the_real_work(planted_env)


def test_410_EVERY_START_OF_THE_SCRIPT_IN_THIS_FILE_GOES_THROUGH_THE_GUARD():
    """A new arm that calls `subprocess.run([... SCRIPT ...])` itself would skip the
    guard, so the file is READ: every call that passes `SCRIPT` sits in `_nightly`,
    or in the one arm below that bypasses the guard on purpose to drive the script's
    own refusal (and sets the double, so it can never reach the work either)."""
    tree = ast.parse(Path(__file__).read_text())
    allowed = {"_nightly",
               "test_410_A_DOUBLE_THAT_IS_SET_BUT_MISSING_ABORTS_THE_SCRIPT_not_the_work"}
    found = []
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and any(
                    isinstance(n, ast.Name) and n.id == "SCRIPT"
                    for a in node.args for n in ast.walk(a)):
                found.append(fn.name)
    #: the DENOMINATOR: a walk that found nothing would pass the subset check
    assert "_nightly" in found, found
    assert set(found) <= allowed, (
        "start tools/nightly_receipt.sh only through `_nightly` (410 guard): "
        f"{sorted(set(found) - allowed)}")


def test_410_A_DOUBLE_THAT_IS_SET_BUT_MISSING_ABORTS_THE_SCRIPT_not_the_work(tmp_path):
    """The script's own half: a set-but-not-a-file double is refused at exit 2 by
    the SCRIPT too, before the probe, so a test that meant to install one cannot
    fall through to the real work even if it bypassed this file's guard."""
    env, calls, wire = _routing_env(tmp_path)
    missing = tmp_path / "no-such-double.sh"
    env["NIGHTLY_WORK_DOUBLE"] = str(missing)
    env["NIGHTLY_GATES_PROBE"] = ""
    #: called directly, past `_nightly`'s guard, which would refuse this env
    got = subprocess.run(["bash", SCRIPT.as_posix(), "--date", "2026-01-02"],
                         capture_output=True, text=True, env=env, timeout=RUN_CEILING_S)
    assert got.returncode == 2, got.stdout + got.stderr
    assert "NIGHTLY_WORK_DOUBLE is set but is not a file" in got.stdout, got.stdout
    assert not wire.exists(), wire.read_text()
    assert not calls.exists()


def test_410_A_DOUBLE_SOURCED_AFTER_THE_PROBE_REFUSES(tmp_path):
    """The double's own check, driven: if `_active_gates` already exists the double
    exits 98 instead of recording a routing it did not see."""
    double, calls = _work_double(tmp_path)
    got = subprocess.run(
        ["bash", "-c", f"_active_gates=''; . {shlex.quote(str(double))}; _nightly_work a b"],
        capture_output=True, text=True, timeout=RUN_CEILING_S)
    assert got.returncode == 98, got.stdout + got.stderr
    assert "installed AFTER the probe ran" in got.stdout, got.stdout
    assert not calls.exists()


# ------------------------------------- 661: the start timeout is DERIVED
def _plant_nightly(arch: Path, day: str, start: str, end: str | None, verdict: str) -> None:
    d = arch / day
    d.mkdir(parents=True, exist_ok=True)
    lines = [f"NIGHTLY start {start}  box gx10-2  date {day}"]
    if verdict:
        lines.append(f"NIGHTLY {verdict} {day} tree x sum-of-exits 0 over 5 gates:")
    if end:
        lines.append(f"NIGHTLY end {end}")
    (d / "verdict.txt").write_text("\n".join(lines) + "\n")


def test_661_THE_START_TIMEOUT_IS_DERIVED_FROM_THE_LAST_THREE_COMPLETED_NIGHTLIES(tmp_path):
    """11-27's nightly was killed on a typed 9000 s after three nights of 8395,
    8548 and 8711 s. The figure is 25% over the longest of the last three that
    COMPLETED (an abort, or a run killed before its end line, is not read), off a
    round ten with a trailing 7 -- `arm_watcher.sh`'s `--ceiling derive` rule."""
    arch = tmp_path / "arch"
    _plant_nightly(arch, "2026-11-22", "2026-11-22T09:30:02Z", "2026-11-22T11:49:03Z", "GREEN")
    _plant_nightly(arch, "2026-11-23", "2026-11-23T09:30:58Z", "2026-11-23T11:50:53Z", "GREEN")
    _plant_nightly(arch, "2026-11-24", "2026-11-24T09:30:02Z", "2026-11-24T11:52:30Z", "RED")
    _plant_nightly(arch, "2026-11-25", "2026-11-25T09:30:58Z", "2026-11-25T11:56:09Z", "GREEN")
    _plant_nightly(arch, "2026-11-26", "2026-11-26T09:30:58Z", None, "")
    _plant_nightly(arch, "2026-11-27", "2026-11-27T09:30:02Z", None, "")
    env, _calls, _wire = _routing_env(tmp_path)
    env["NIGHTLY_ARCHIVE"] = str(arch)
    got = _nightly(env, args=("--derive-timeout",))
    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.startswith("DERIVED 10887 longest 8711 over 3 nightlies: "), got.stdout
    assert not (arch / "2026-01-02").exists(), "--derive-timeout wrote an archive dir"
    #: AND THE UNIT CLEARS THAT FLOOR: the live archive read 10887 on 2026-11-27,
    #: the same three nights. Since 732 the unit is a bound above the derivation,
    #: not its output, so no trailing 7 is asserted.
    unit_s = int(next(ln.split("=", 1)[1] for ln in UNIT.read_text().splitlines()
                      if ln.startswith("TimeoutStartSec=")))
    assert unit_s >= 10887, unit_s


def test_732_THE_START_TIMEOUT_IS_AT_LEAST_TWICE_THE_LONGEST_NIGHTLY_ON_RECORD(tmp_path):
    """732: the unit's start timeout is a BOUND that keeps a hung run from blocking
    the next arming, not a fit to the suite's time. At 10887 s (3 h 1 min 27 s,
    661's derivation typed in) the run outgrew it within a week. From
    /home/ryan/bench-archive/nightly/<date>/verdict.txt, every run starting 09:30Z:

      11-28  09:30:01Z -> NIGHTLY end 12:06:36Z   9395 s, completed (RED, test-clock)
      11-29  09:30:14Z -> NIGHTLY end 12:14:17Z   9843 s, completed GREEN
      11-30  09:30:21Z -> NIGHTLY end 12:30:11Z  10790 s, completed GREEN, one minute
                                                  inside the timeout
      12-01  09:30:21Z -> killed about 12:31Z on the timeout, in test-clock-edge
      12-02  09:30:02Z -> killed 12:31:29Z on the timeout, in test-clock's +400
                          shift at 99%, nothing failed

    THE LONGEST IS TAKEN FROM THE SCRIPT'S OWN DERIVATION, not typed here: those
    records are planted, `--derive-timeout` reads them, and its `longest` figure
    (a killed run has no end line and is not read -- its true length is unknown,
    only that it exceeded the old bound) is what the unit must clear twice over.
    The derivation's own DERIVED figure is a floor the unit must also clear, which
    is what keeps a nightly from printing TIMEOUT BELOW DERIVED."""
    arch = tmp_path / "arch"
    for day, s, e, v in (
            ("2026-11-28", "2026-11-28T09:30:01Z", "2026-11-28T12:06:36Z", "RED"),
            ("2026-11-29", "2026-11-29T09:30:14Z", "2026-11-29T12:14:17Z", "GREEN"),
            ("2026-11-30", "2026-11-30T09:30:21Z", "2026-11-30T12:30:11Z", "GREEN"),
            ("2026-12-01", "2026-12-01T09:30:21Z", None, ""),
            ("2026-12-02", "2026-12-02T09:30:02Z", None, "")):
        _plant_nightly(arch, day, s, e, v)
    env, _calls, _wire = _routing_env(tmp_path)
    env["NIGHTLY_ARCHIVE"] = str(arch)
    got = _nightly(env, args=("--derive-timeout",))
    assert got.returncode == 0 and got.stdout.startswith("DERIVED "), got.stdout + got.stderr
    words = got.stdout.split()
    floor_s, longest_s = int(words[1]), int(words[3])
    unit_s = int(next(ln.split("=", 1)[1] for ln in UNIT.read_text().splitlines()
                      if ln.startswith("TimeoutStartSec=")))
    assert unit_s >= 2 * longest_s, (
        f"TimeoutStartSec={unit_s} is under twice the longest nightly on record "
        f"({longest_s} s): {got.stdout}")
    assert unit_s >= floor_s, f"TimeoutStartSec={unit_s} is BELOW the derived floor: {got.stdout}"


def test_661_FEWER_THAN_THREE_COMPLETED_NIGHTLIES_DERIVE_NOTHING(tmp_path):
    arch = tmp_path / "arch"
    _plant_nightly(arch, "2026-11-25", "2026-11-25T09:30:58Z", "2026-11-25T11:56:09Z", "GREEN")
    env, _calls, _wire = _routing_env(tmp_path)
    env["NIGHTLY_ARCHIVE"] = str(arch)
    got = _nightly(env, args=("--derive-timeout",))
    assert got.returncode == 1 and got.stdout.strip() == "DERIVE-UNAVAILABLE 1", got.stdout


def test_661_A_NIGHTLY_SAYS_WHEN_ITS_UNITS_TIMEOUT_IS_BELOW_THE_DERIVED(tmp_path):
    env, _calls, _wire = _routing_env(tmp_path)
    env["NIGHTLY_GATES_PROBE"] = ""
    arch = Path(env["NIGHTLY_ARCHIVE"])
    for day, s, e in (("2026-11-23", "2026-11-23T09:30:58Z", "2026-11-23T11:50:53Z"),
                      ("2026-11-24", "2026-11-24T09:30:02Z", "2026-11-24T11:52:30Z"),
                      ("2026-11-25", "2026-11-25T09:30:58Z", "2026-11-25T11:56:09Z")):
        _plant_nightly(arch, day, s, e, "GREEN")
    unit = tmp_path / "old.service"
    unit.write_text("[Service]\nTimeoutStartSec=9000\n")
    env["NIGHTLY_UNIT_FILE"] = str(unit)
    got = _nightly(env)
    assert "timeout: unit TimeoutStartSec=9000  derivation: DERIVED 10887" in got.stdout, got.stdout
    assert "TIMEOUT BELOW DERIVED" in got.stdout, got.stdout
    unit.write_text("[Service]\nTimeoutStartSec=10887\n")
    got = _nightly(env, args=("--date", "2026-01-03"))
    assert "TIMEOUT BELOW DERIVED" not in got.stdout, got.stdout


# ------------------------------------- 661: the nightly's own temp tree
@pytest.mark.parametrize("red_gate", [None, "test"])
def test_661_THE_NIGHTLYS_TEMP_TREE_IS_ITS_OWN_AND_GONE_GREEN_OR_RED(planted, tmp_path, red_gate):
    """Until 661 the nightly's gates wrote pytest's trees to /tmp, where the newest
    three sessions (about 4.3 GB each) stay for ever and a killed run left the rest.
    Now every gate gets one TMPDIR, `hg-nt-<pid>`, removed at the end green or red."""
    roots = tmp_path / "roots"
    roots.mkdir()
    log = tmp_path / "tmpdirs.log"
    got, text = _run(planted, tmp_path, red_gate=red_gate,
                     extra_env={"GATE_TMP_ROOTS": str(roots), "MAKE_TMPDIR_LOG": str(log)})
    assert got.returncode == (0 if red_gate is None else 1), got.stdout + got.stderr
    seen = set(log.read_text().split())
    assert len(seen) == 1, seen
    tree = Path(seen.pop())
    assert tree.parent == roots and tree.name.startswith("hg-nt-"), tree
    assert not tree.exists(), f"the nightly left its temp tree {tree}"
    assert list(roots.iterdir()) == []
    assert f"temp tree {tree} removed" in text, text


def test_661_A_NIGHTLY_SWEEPS_ITS_OWN_DEAD_TREES_AND_NOTHING_ELSE(planted, tmp_path):
    roots = tmp_path / "roots"
    roots.mkdir()
    dead = _dead_pid()
    stale = roots / f"hg-nt-{dead}"
    (stale / "pytest-of-x").mkdir(parents=True)
    live = roots / f"hg-nt-{os.getpid()}"
    live.mkdir()
    other = roots / f"hg-fg-{dead}"
    other.mkdir()
    stranger = roots / "pytest-of-ryan"
    stranger.mkdir()
    got, text = _run(planted, tmp_path, extra_env={"GATE_TMP_ROOTS": str(roots)})
    assert got.returncode == 0, got.stdout + got.stderr
    assert not stale.exists() and f"stale sweep: removing {stale}" in text, text
    assert live.is_dir() and other.is_dir() and stranger.is_dir()


def _dead_pid() -> int:
    """A pid that is not alive: a child that has exited and been reaped."""
    p = subprocess.Popen(["true"])
    p.wait()
    return p.pid


# ------------------------- 661b (C): the nightly's own dead worktrees in /dev/shm
def test_661b_A_NIGHTLY_SWEEPS_ITS_OWN_DEAD_WORKTREES_AND_NOTHING_ELSE(planted, tmp_path):
    """A nightly killed before its `cleanup` left `<root>/nightly-<date>-<pid>`, a
    whole worktree in RAM on the speech box. The next nightly removes its OWN
    naming whose pid is dead, each path listed first, the hg-nt sweep's rule;
    a live pid's tree, another name and a symlink are left."""
    wt_root = tmp_path / "wt"
    wt_root.mkdir()
    dead = _dead_pid()
    #: a real dead worktree, registered in the planted repo as a killed run's was
    stale = wt_root / f"nightly-2025-12-31-{dead}"
    _git(planted, "worktree", "add", "-q", "--detach", str(stale), "main")
    #: and one that is only a directory (its registration already pruned)
    bare = wt_root / f"nightly-2025-12-30-{dead}"
    (bare / "brain").mkdir(parents=True)
    live = wt_root / f"nightly-2025-12-29-{os.getpid()}"
    live.mkdir()
    other = wt_root / f"hg-nt-{dead}"
    other.mkdir()
    stranger = wt_root / "model-performance-d9d10"
    stranger.mkdir()
    target = tmp_path / "not-ours"
    target.mkdir()
    link = wt_root / f"nightly-2025-12-28-{dead}"
    link.symlink_to(target)
    (tmp_path / "roots").mkdir()
    got, text = _run(planted, tmp_path, extra_env={"GATE_TMP_ROOTS": str(tmp_path / "roots")})
    assert got.returncode == 0, got.stdout + got.stderr
    for gone in (stale, bare):
        assert not gone.exists(), f"the sweep left {gone}"
        assert f"nightly sweep: removing {gone} (pid {dead} is not alive" in text, text
    assert live.is_dir() and other.is_dir() and stranger.is_dir() and target.is_dir()
    assert link.is_symlink()
    assert f"nightly sweep: {live} KEPT (pid {os.getpid()} is alive)" in text, text
    assert "nightly sweep: 2 stale nightly-* worktree(s) removed" in text, text
    #: its registration went with it: git no longer lists the dead worktree
    assert str(stale) not in _git(planted, "worktree", "list", "--porcelain")
    #: listed BEFORE the first removal: every "removing" line precedes the count
    assert text.index("nightly sweep: removing") < text.index("stale nightly-* worktree(s)")


# ============================================== 776: THE NIGHTLY'S VERDICT LINE
#: `test-orders` and the whole-tree `test-clock` left the FULL receipt for THIS
#: nightly, the 09:30Z unit, run exactly as `deploy/gx10-2/hexapod-nightly-
#: receipt.service` invokes it (no arguments; `_run` adds only the date). Its LAST
#: verdict line is one machine line `tools/nightly_verdict.py` parses.
VERDICT_TOOL = REPO / "tools/nightly_verdict.py"
FIVE = ("lint", "test", "test-overlay", "test-orders", "test-clock")


def _verdict_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("nightly_verdict_under_test", VERDICT_TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_776_THE_UNIT_INVOKES_THE_RUNNER_WITH_NO_ARGUMENTS():
    """The arms below drive the runner as the unit does; this pins that shape."""
    exec_start = [ln for ln in UNIT.read_text().splitlines() if ln.startswith("ExecStart=")]
    assert exec_start == ["ExecStart=/home/ryan/repos/Hexapod/tools/nightly_receipt.sh"], exec_start


def test_776_THE_NIGHTLYS_RUN_ENDS_IN_A_VERDICT_LINE_THAT_PARSES(planted, tmp_path):
    got, text = _run(planted, tmp_path)
    assert got.returncode == 0, got.stdout + got.stderr
    v = _verdict_mod().parse(text)
    assert v is not None, text
    assert v["result"] == "GREEN" and v["date"] == "2026-01-02", v
    assert v["gates"] == {g: 0 for g in FIVE}, v
    assert v["head"] == _git(planted, "rev-parse", "origin/main"), v
    assert v["failing"] == [], v
    #: the verdict line is the line just before the end stamp
    lines = text.splitlines()
    end = [i for i, ln in enumerate(lines) if ln.startswith("NIGHTLY end ")]
    assert len(end) == 1 and lines[end[0] - 1].startswith("NIGHTLY-VERDICT "), lines
    cli = subprocess.run([sys.executable, str(VERDICT_TOOL),
                          str(tmp_path / "archive" / "2026-01-02" / "verdict.txt")],
                         capture_output=True, text=True)
    assert cli.returncode == 0 and "result=GREEN" in cli.stdout, cli.stdout


def test_776_A_RED_NIGHTLY_PARSES_RED_WITH_THE_TEST_NAMED(planted, tmp_path):
    got, text = _run(planted, tmp_path, red_gate="test-orders")
    assert got.returncode == 1, got.stdout + got.stderr
    v = _verdict_mod().parse(text)
    assert v["result"] == "RED", v
    assert v["gates"] == {**{g: 0 for g in FIVE}, "test-orders": 2}, v
    assert v["failing"] == ["tests/rules/test_planted.py::test_a_planted_red"], v


def test_776_A_SKIPPED_NIGHTLY_STILL_WRITES_A_VERDICT_LINE_THAT_PARSES(planted, tmp_path):
    got, text = _run(planted, tmp_path,
                     extra_env={"NIGHTLY_GATES_PROBE": "gates776.service"})
    assert got.returncode == 0, got.stdout + got.stderr
    v = _verdict_mod().parse(text)
    assert v["result"] == "SKIPPED" and v["gates"] == {}, v


def test_776_NO_VERDICT_LINE_IS_NEVER_A_GREEN(tmp_path):
    mod = _verdict_mod()
    assert mod.parse("NIGHTLY start x\nGATE test exit 0\n") is None
    f = tmp_path / "verdict.txt"
    f.write_text("NIGHTLY start x\n")
    cli = subprocess.run([sys.executable, str(VERDICT_TOOL), str(f)],
                         capture_output=True, text=True)
    assert cli.returncode == 2, cli.stdout
    with pytest.raises(mod.VerdictError):
        mod.parse_line("NIGHTLY-VERDICT result=GREEN date=2026-01-02 gates=test:1 "
                       "head=- tree=- failing=-")

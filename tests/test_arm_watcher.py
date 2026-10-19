"""`tools/arm_watcher.sh`: the launcher whose blinding forms are unreachable (192 step 1).

**EVERY ARM HERE STUBS `systemd-run`.** A test of a script whose success path starts
real work must not let the real path through: on 2026-10-14 brief 180's first
end-to-end arm pointed the real `four_gates.sh` at the real tree with a clearing
window, and the test launched `uv run pytest -m "not replay"` -- the whole suite,
from inside the suite, twice. The stub is on PATH and the assertion is that it was
CALLED, with the properties it was called with.

The two REAL drives the brief asks for (a command that completes, a command the
ceiling kills) are recorded in `docs/results/192-...` section 2 with their logs, and
are deliberately not here: arming a transient unit from inside the suite would put a
process in the box census during another box's receipt.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/arm_watcher.sh"

#: Records argv and the environment, then succeeds -- so the arms below read what the
#: launcher ASKED systemd for, which is the thing under test.
STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" >> "$ARM_WATCHER_STUB_LOG"
exit 0
"""
#: `systemctl is-active` answers "inactive" unless an arm says otherwise, so the
#: already-running refusal can be driven without a real unit.
SYSTEMCTL_STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" >> "$ARM_WATCHER_SYSTEMCTL_LOG"
printf '%s\\n' "${ARM_WATCHER_FAKE_STATE:-inactive}"
test "${ARM_WATCHER_FAKE_STATE:-inactive}" = active
"""


@pytest.fixture
def box(tmp_path: Path):
    """An archive root, the two stubs, and a runner that returns (rc, out)."""
    archive = tmp_path / "bench-archive"
    archive.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    run_stub = bindir / "systemd-run-stub"
    run_stub.write_text(STUB)
    run_stub.chmod(0o755)
    ctl_stub = bindir / "systemctl-stub"
    ctl_stub.write_text(SYSTEMCTL_STUB)
    ctl_stub.chmod(0o755)
    stub_log = tmp_path / "systemd-run.argv"
    ctl_log = tmp_path / "systemctl.argv"

    def call(*args: str, state: str = "inactive", **env_extra: str):
        env = {
            **os.environ,
            "ARM_WATCHER_ARCHIVE": str(archive),
            "ARM_WATCHER_SYSTEMD_RUN": str(run_stub),
            "ARM_WATCHER_SYSTEMCTL": str(ctl_stub),
            "ARM_WATCHER_STUB_LOG": str(stub_log),
            "ARM_WATCHER_SYSTEMCTL_LOG": str(ctl_log),
            "ARM_WATCHER_FAKE_STATE": state,
            #: the first-line wait is the slow part and every arm here stubs the
            #: thing that would write it, so it is cut to keep the suite quick.
            "ARM_WATCHER_FIRST_LINE_WAIT_S": "1",
            **env_extra,
        }
        p = subprocess.run([str(TOOL), *args], capture_output=True, text=True, env=env)
        return p.returncode, p.stdout + p.stderr

    call.archive = archive  # type: ignore[attr-defined]
    call.argv = lambda: stub_log.read_text() if stub_log.exists() else ""  # type: ignore[attr-defined]
    return call


def test_THE_SCRIPT_PARSES(box):
    assert subprocess.run(["bash", "-n", str(TOOL)]).returncode == 0


def test_BOTH_STREAMS_GO_TO_THE_SAME_LOG_AS_UNIT_PROPERTIES(box):
    """Clause 1: the streams are the UNIT's property, not the command's.

    This is the gates188 fault made unreachable -- `> /dev/null 2>&1` cannot move
    them, because they are not where the command can reach.
    """
    rc, out = box("--task", "99", "--unit", "u1", "--ceiling", "30", "--", "/bin/echo", "hi")
    assert rc == 0, out
    argv = box.argv()
    log = str(box.archive / "99/u1.log")
    assert f"--property=StandardOutput=append:{log}" in argv
    assert f"--property=StandardError=append:{log}" in argv


def test_THE_COMMAND_IS_EXECD_AND_NEVER_WRAPPED_IN_A_SHELL(box):
    """Clause 2, the load-bearing half: no `sh -c` around the CALLER's command.

    A redirection in the command is then an ordinary argv word. The arm asserts the
    negative (no shell wrapper) AND the positive (the words arrive verbatim), because
    only the pair rules out a shell that happens to be spelled differently.
    """
    rc, out = box("--task", "99", "--unit", "u2", "--ceiling", "30", "--",
                  "/bin/echo", "hello", ">", "/dev/null", "2>&1", "&")
    assert rc == 0, out
    lines = box.argv().splitlines()
    tail = lines[lines.index("--"):]
    #: the program is compared by `realpath`, because `/bin` is a symlink to
    #: `/usr/bin` on this box and the launcher resolves it -- pinning the spelling
    #: would be a test about the filesystem layout, not about the shell.
    assert os.path.realpath(tail[1]) == os.path.realpath("/bin/echo"), tail
    assert tail[2:] == ["hello", ">", "/dev/null", "2>&1", "&"], tail
    #: the only `/bin/sh` anywhere is the ExecStopPost, which is this script's own
    #: and takes no caller input: the command itself is never handed to one.
    assert not any(a in ("/bin/sh", "/bin/bash", "sh", "bash") for a in tail[1:])


def test_THE_CEILING_IS_SYSTEMDS_AND_IS_REQUIRED(box):
    """Clause 3: `RuntimeMaxSec`, not a `sleep` loop that dies with its shell.

    The nine-day waiter had no ceiling at all, so the absence is refused outright.
    """
    rc, out = box("--task", "99", "--unit", "u3", "--ceiling", "900", "--", "/bin/echo", "x")
    assert rc == 0 and "--property=RuntimeMaxSec=900" in box.argv()

    rc, out = box("--task", "99", "--unit", "u4", "--", "/bin/echo", "x")
    assert rc == 2 and "--ceiling is required" in out
    assert "nine-day waiter" in out


@pytest.mark.parametrize("ceiling", ["0", "-5", "ten", "30s", ""])
def test_A_CEILING_THAT_IS_NOT_WHOLE_SECONDS_IS_REFUSED(box, ceiling):
    rc, out = box("--task", "99", "--unit", "u5", "--ceiling", ceiling, "--", "/bin/echo", "x")
    assert rc == 2, out


def test_THE_UNIT_TAKES_AN_ABSOLUTE_PATH_AND_A_WORKING_DIRECTORY(box):
    """Clause 6, the gates157 fault: `systemd-run --user` does not inherit the cwd.

    `/bin/echo` is on PATH; the arm asserts the resolved ABSOLUTE path is what was
    handed to systemd, and that a WorkingDirectory went with it.
    """
    rc, out = box("--task", "99", "--unit", "u6", "--ceiling", "30", "--", "echo", "x")
    assert rc == 0, out
    #: `echo` is ALSO A SHELL BUILTIN, which is why this name and not another:
    #: `command -v echo` answers `echo` and the first version resolved that to
    #: `$WORKDIR/echo`, a path that does not exist. `type -P` asks for a file.
    argv = box.argv().splitlines()
    assert f"--property=WorkingDirectory={REPO}" in argv
    assert argv[argv.index("--") + 1].startswith("/"), argv


def test_A_PATH_WITH_A_SLASH_IS_RESOLVED_AGAINST_THE_WORKDIR_not_left_relative(
        box, tmp_path: Path):
    """**The bug the first version shipped, and the reason this arm exists.**

    `command -v .venv/bin/python` returns it UNCHANGED, because a name with a slash
    is already a path to the shell -- so the first version passed a relative path
    straight to systemd and it ran only because the caller's cwd happened to equal
    the unit's WorkingDirectory. Found by driving it (the ARGV line in the log read
    `.venv/bin/python`), not by reading it.

    ANY executable whose name holds a slash drives this; the claim is about
    resolution, not about python. It used to be `.venv/bin/python` under
    `--workdir REPO`, which has no `.venv` in a WORKTREE -- the push gate refuses
    one under the tree being pushed -- so the arm failed on a missing file instead
    of reading the resolution. A program built right here cannot go absent.
    """
    (tmp_path / "sub").mkdir()
    prog_file = tmp_path / "sub/prog"
    prog_file.write_text("#!/bin/sh\nexit 0\n")
    prog_file.chmod(0o755)
    rc, out = box("--task", "99", "--unit", "u7", "--ceiling", "30",
                  "--workdir", str(tmp_path), "--", "sub/prog", "-c", "pass")
    assert rc == 0, out
    argv = box.argv().splitlines()
    prog = argv[argv.index("--") + 1]
    #: `realpath` for the same reason the `/bin/echo` arm uses it: the launcher
    #: resolves the program's directory with `pwd -P`.
    assert prog == os.path.realpath(prog_file), prog


def test_A_PROGRAM_THAT_DOES_NOT_EXIST_IS_REFUSED_HERE_not_as_exit_127_inside_the_unit(box):
    rc, out = box("--task", "99", "--unit", "u8", "--ceiling", "30", "--",
                  "definitely-not-a-program-xyz")
    assert rc == 2 and "not found on PATH" in out
    assert box.argv() == "", "nothing should have been armed"


def test_THE_LOG_MUST_LIVE_UNDER_THE_ARCHIVE_ROOT(box, tmp_path):
    """Clause 5: a live writer's file does not live in the worktree (130 s4.3).

    Refused, never relocated -- and the `..` arm matters because a prefix test on the
    unresolved string would pass it.
    """
    rc, out = box("--task", "99", "--unit", "u9", "--ceiling", "30",
                  "--log", str(tmp_path / "in-the-tree.log"), "--", "/bin/echo", "x")
    assert rc == 5 and "must live under" in out

    escape = box.archive / "99" / ".." / ".." / "escaped.log"
    rc, out = box("--task", "99", "--unit", "u10", "--ceiling", "30",
                  "--log", str(escape), "--", "/bin/echo", "x")
    assert rc == 5, f"a `..` path resolved outside the archive must be refused: {out}"


def test_A_LOG_PATH_WITH_WHITESPACE_IS_REFUSED(box):
    """It is carried on systemd's `ExecStopPost=` line, which splits on spaces.

    Refused rather than quoted: a quoting scheme that must be right in both the
    shell and systemd is exactly what silently broke the first terminal line.
    """
    rc, out = box("--task", "99", "--unit", "u11", "--ceiling", "30",
                  "--log", str(box.archive / "99" / "a log.log"), "--", "/bin/echo", "x")
    assert rc == 5 and "whitespace" in out


def test_THE_TERMINAL_LINE_IS_THE_UNITS_OWN_ExecStopPost_pointing_at_this_script(box):
    """Clause 4, and the repair of the fault that made it do nothing.

    The first version passed `/bin/sh -c <bash-quoted fragment>`; systemd does not
    speak bash's `$'...'`, the unit logged `-c requires an argument`, and a
    successful run then read as LOST MEASUREMENT. The ExecStopPost is now this file
    with three plain arguments.
    """
    rc, out = box("--task", "99", "--unit", "u12", "--ceiling", "30", "--", "/bin/echo", "x")
    assert rc == 0, out
    line = next(a for a in box.argv().splitlines() if a.startswith("--property=ExecStopPost="))
    value = line[len("--property=ExecStopPost="):]
    assert value.startswith(str(TOOL)), value
    assert "--end" in value and "--unit u12" in value
    assert "/bin/sh" not in value and "$'" not in value


def test_DONE_AND_LOST_MEASUREMENT_ARE_WRITTEN_BY_end_AND_ARE_DIFFERENT_LINES(box):
    """`--end` is what systemd runs as the unit dies; it reads `$SERVICE_RESULT`.

    Driven here directly, both branches, because the whole value of the instrument
    is that a killed watcher and a quiet success do not print the same thing.
    """
    log = box.archive / "99" / "term.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    box("--end", "--unit", "u13", "--log", str(log), SERVICE_RESULT="success",
        EXIT_CODE="exited", EXIT_STATUS="0")
    box("--end", "--unit", "u13", "--log", str(log), SERVICE_RESULT="timeout",
        EXIT_CODE="killed", EXIT_STATUS="TERM")
    #: AND THE ONE THAT CAUGHT ME USING IT: an operator `systemctl stop` is
    #: SERVICE_RESULT=success to systemd, so the first version printed
    #: `ARM_WATCHER DONE ... result=success exit=killed status=TERM` for a run
    #: I had deliberately killed -- a killed run reported as a completed one by
    #: the instrument whose only job is telling those apart. Observed on
    #: gates193 at 2026-10-16T04:09:14Z. `$EXIT_CODE` is the discriminator:
    #: `exited` means the process reached its own end, `killed` means something
    #: stopped it. It is the 2026-09-25 SIGTERM lesson -- a signal is a CLEAN
    #: exit, which is why `Restart=on-failure` did not fire and the robot stayed
    #: deaf 22 s.
    box("--end", "--unit", "u13", "--log", str(log), SERVICE_RESULT="success",
        EXIT_CODE="killed", EXIT_STATUS="TERM")
    text = log.read_text()
    assert "ARM_WATCHER DONE unit=u13 result=success exit=exited" in text
    assert "ARM_WATCHER LOST MEASUREMENT unit=u13 result=timeout" in text
    assert "status=TERM" in text
    stopped = [ln for ln in text.splitlines()
               if "result=success" in ln and "exit=killed" in ln]
    assert len(stopped) == 1, stopped
    assert stopped[0].startswith("ARM_WATCHER LOST MEASUREMENT"), (
        "an operator-stopped unit reported DONE: systemd calls an explicit stop "
        f"a success, and the verdict word is what a reader skims -- {stopped[0]}")


def test_STATUS_READS_THE_LAST_VERDICT_AND_TELLS_THE_THREE_STATES_APART(box):
    """A reader's three answers, each with its own exit code.

    The LAST verdict and not the first: a unit name can be reused and the log
    appended to, and `grep -m1` would hand back the oldest.
    """
    log = box.archive / "99" / "s.log"
    log.parent.mkdir(parents=True, exist_ok=True)

    #: no log at all is not a result
    rc, out = box("--status", "--unit", "s", "--log", str(box.archive / "99/none.log"))
    assert rc == 3 and "NO LOG" in out

    #: a unit that is gone having written nothing: the reading this tool exists for
    log.write_text("some output and then the box rebooted\n")
    rc, out = box("--status", "--unit", "s", "--log", str(log), state="inactive")
    assert rc == 1 and "LOST MEASUREMENT" in out

    #: still running
    rc, out = box("--status", "--unit", "s", "--log", str(log), state="active")
    assert rc == 4 and "RUNNING" in out

    #: finished cleanly, and then the same unit name reused and killed
    log.write_text("ARM_WATCHER DONE unit=s result=success exit=exited status=0 at=T\n")
    rc, out = box("--status", "--unit", "s", "--log", str(log), state="inactive")
    assert rc == 0 and "DONE" in out

    with log.open("a") as fh:
        fh.write("ARM_WATCHER LOST MEASUREMENT unit=s result=timeout "
                 "exit=killed status=TERM at=T\n")
    rc, out = box("--status", "--unit", "s", "--log", str(log), state="inactive")
    assert rc == 1 and "LOST MEASUREMENT" in out, "the LAST verdict wins, not the first"


def test_AN_ALREADY_ACTIVE_UNIT_IS_REFUSED_rather_than_quietly_reused(box):
    rc, out = box("--task", "99", "--unit", "busy", "--ceiling", "30", "--",
                  "/bin/echo", "x", state="active")
    assert rc == 6 and "already active" in out
    assert box.argv() == "", "nothing should have been armed over a live unit"


def test_THE_COMMAND_IS_MANDATORY_AND_SO_IS_THE_DOUBLE_DASH(box):
    rc, out = box("--task", "99", "--unit", "u14", "--ceiling", "30")
    assert rc == 2 and "no command" in out

    rc, out = box("--task", "99", "--unit", "u15", "--ceiling", "30", "/bin/echo")
    assert rc == 2 and "the command goes after --" in out


def test_THE_UNIT_NAME_IS_A_BARE_NAME(box):
    """It reaches an `ExecStopPost=` line and a `--unit=` flag; a path or a space in
    it would split one of them."""
    for bad in ("../escape", "a name", "a;b", "a/b"):
        rc, out = box("--task", "99", "--unit", bad, "--ceiling", "30", "--", "/bin/echo", "x")
        assert rc == 2 and "bare unit name" in out, (bad, out)


def test_FOUR_GATES_NAMES_THE_LAUNCHER_IN_ITS_OWN_HEADER():
    """**192 step 3: the wiring is a named line, and this is what checks it.**

    `tools/box_census.sh` was ruled into every receipt on 2026-10-03 and had NO
    CALLER on either box for ten days -- `four_gates.sh` cited it in a COMMENT and
    nothing ran it, so every receipt since rested on no census and a voided receipt
    was indistinguishable from a green one. A tested instrument with no subject.

    So this arm asserts more than the string: every flag the documented launch line
    uses must be one the launcher actually parses. A wiring line that drifts from the
    tool's interface is prose again, and it fails at the moment it is needed -- which
    for a receipt launcher is a `--collect` unit that exits 2 before gate 1 and reads
    as "still starting" over an empty output directory.
    """
    gates = (REPO / "tools/four_gates.sh").read_text()
    assert "tools/arm_watcher.sh" in gates, (
        "four_gates.sh must name its launcher; this is the no-caller fault's own file")
    line = next(ln for ln in gates.splitlines() if "arm_watcher.sh --task" in ln)

    tool = TOOL.read_text()
    for flag in ("--task", "--unit", "--ceiling"):
        assert flag in line, f"{flag} missing from the documented launch line: {line}"
        assert f'{flag})' in tool, f"{flag} is documented but not parsed by the launcher"
    #: and the command still goes after `--`, which is the clause that makes a
    #: redirection in it an ordinary argv word rather than a redirection.
    assert "--" in line


def test_THE_LAUNCHER_IS_EXECUTABLE_AND_TRACKED():
    """A gate that lives only on one box's disk is not a gate (the /tmp lesson)."""
    assert os.access(TOOL, os.X_OK), f"{TOOL} is not executable"
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", "tools/arm_watcher.sh"],
                             cwd=REPO, capture_output=True, text=True)
    assert tracked.returncode == 0, "tools/arm_watcher.sh is not tracked"


# ===================== THE ENGINE OUTAGE'S TRACKED OWNER (brief 235 step 3) ====
#: `four_gates.sh` has NO executable `docker` line, so `--engine-outage tier-a`
#: handed to it is a bare DECLARATION -- it names what the window stops for the
#: job grid and stops nothing. On 2026-10-19, five of five receipts over three
#: days on gx10-1 were armed straight at the gates, four declaring that flag,
#: none through `tools/window_receipt.sh`, the file that actually stops Tier A
#: and arms the 62-hour restart guard. Four receipts announced a tier-a outage
#: over an engine with `RestartCount 0`.
#:
#: The arms below drive the refusal and the ALLOW in the same shape, because a
#: refusal nobody has watched permit the legitimate case is a refusal that will
#: be switched off at 2 a.m.

def test_ARM_WATCHER_REFUSES_THE_GATES_WITH_AN_ENGINE_OUTAGE(box):
    """The exact live shape: `bash tools/four_gates.sh ... --engine-outage tier-a`.

    `bash` first ON PURPOSE -- that is how gx10-1's wrapper and its hand-typed
    launches spell it, and a basename test on the program would read `bash` and
    pass the very shape this refuses. So the scan is over the whole command.

    The assertion is THE EFFECT: nothing was armed. An exit code alone would
    pass under a subject that refuses after arming.
    """
    rc, out = box("--task", "99", "--unit", "g1", "--ceiling", "5100", "--",
                  "bash", "tools/four_gates.sh", "--window-minutes", "70",
                  "--engine-outage", "tier-a", "/tmp/out")
    assert rc == 8, out
    assert "declares --engine-outage and runs four_gates.sh directly" in out
    assert "tools/window_receipt.sh" in out, "the refusal must name the tracked wrapper"
    assert box.argv() == "", "nothing may be armed by a refused launch"
    assert not (box.archive / "99/g1.log").exists(), (
        "the refusal must fire BEFORE the log is truncated")


def test_ARM_WATCHER_ALLOWS_THE_SAME_OUTAGE_THROUGH_THE_TRACKED_WRAPPER(box):
    """The permitted direction, driven -- otherwise the refusal is untested as a gate.

    `tools/window_receipt.sh` is resolved against the WORKDIR by clause (6), so
    this arm also asserts the wrapper is present and executable in the tree: a
    calling convention that points at a file nobody tracked is the fault brief
    235 exists to end.
    """
    rc, out = box("--task", "99", "--unit", "g2", "--ceiling", "5100", "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "70",
                  "--window-minutes", "70", "--engine-outage", "tier-a")
    assert rc == 0, out
    argv = box.argv().splitlines()
    tail = argv[argv.index("--"):]
    assert tail[1] == str(REPO / "tools/window_receipt.sh"), tail
    assert "--engine-outage" in tail and "tier-a" in tail, tail


def test_ARM_WATCHER_STILL_ALLOWS_THE_GATES_WITH_NO_OUTAGE_DECLARED(box):
    """The negative control: the refusal is about the DECLARATION, not the gates.

    A LIGHT receipt arms `four_gates.sh` directly and declares nothing, which is
    gx10-2's documented launch line. If this arm ever goes red the refusal has
    become a blanket ban on the tool it was meant to protect.
    """
    rc, out = box("--task", "99", "--unit", "g3", "--ceiling", "5100", "--",
                  "bash", "tools/four_gates.sh", "--window-minutes", "70", "/tmp/out")
    assert rc == 0, out
    assert "tools/four_gates.sh" in box.argv()


def test_THE_EQUALS_FORM_IS_LEFT_TO_THE_GATES_OWN_USAGE_REFUSAL(box):
    """`--engine-outage=tier-a` is not a form the gates' parser accepts.

    Left alone deliberately, so their own "unknown flag" refusal speaks rather
    than this filter swallowing a usage error and inventing a clean run. The
    same choice `window_receipt.sh` makes about its own argv filter.
    """
    rc, out = box("--task", "99", "--unit", "g4", "--ceiling", "5100", "--",
                  "bash", "tools/four_gates.sh", "--engine-outage=tier-a", "/tmp/out")
    assert rc == 0, out
    assert "--engine-outage=tier-a" in box.argv()


def test_THE_TRACKED_WRAPPER_IS_WHAT_THE_REFUSAL_POINTS_AT(box):
    """A deferral or a convention that points at nothing is how annotations vanish.

    This file's sibling arm asserts `four_gates.sh` names its launcher; this one
    asserts the launcher's own refusal names a wrapper that EXISTS, is TRACKED
    and is EXECUTABLE. `window_receipt.sh:78` was cited in CLAUDE.md for days
    against a file that was on origin zero times.
    """
    wrapper = REPO / "tools/window_receipt.sh"
    assert wrapper.is_file(), f"{wrapper} is missing"
    assert os.access(wrapper, os.X_OK), f"{wrapper} is not executable"
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "tools/window_receipt.sh"],
        cwd=REPO, capture_output=True, text=True)
    assert tracked.returncode == 0, "tools/window_receipt.sh is not tracked"
    assert "tools/window_receipt.sh" in TOOL.read_text(), (
        "the launcher's refusal must name the tracked wrapper by path")

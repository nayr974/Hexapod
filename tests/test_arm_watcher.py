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
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/arm_watcher.sh"

#: 273: RESOLVED AT IMPORT, which is before any fixture has put a `git` shadow
#: on PATH. The shadow below exists to stop the SUBJECT from moving a remote;
#: the harness that builds this file's throwaway repos is not the subject, and a
#: shadow it resolved through itself would be a second wrapper around the same
#: binary. Nothing the harness runs pushes, and the remote it creates is a bare
#: repo under `tmp_path`, so even a push could not reach the real origin.
REAL_GIT = shutil.which("git")

#: Records argv and the environment, then succeeds -- so the arms below read what the
#: launcher ASKED systemd for, which is the thing under test.
STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" >> "$ARM_WATCHER_STUB_LOG"
#: 273: the race in which a `--collect` unit is reaped BEFORE the arm can read
#: its start stamp leaves a terminal line in the log and no stamp to read. The
#: stub writes that line when an arm asks for it, so the branch that reads the
#: finish POSITIVELY -- rather than refusing over the empty stamp -- is drivable
#: without a real unit. Off unless an arm sets it.
if [ -n "${ARM_WATCHER_FAKE_TERMINAL_LOG:-}" ]; then
  printf 'ARM_WATCHER DONE unit=stub result=success exit=exited status=0 at=stub\\n' \\
    >> "$ARM_WATCHER_FAKE_TERMINAL_LOG"
fi
exit 0
"""
#: `systemctl is-active` answers "inactive" unless an arm says otherwise, so the
#: already-running refusal can be driven without a real unit.
#:
#: **AND IT SERVES THE TIMER GRID (2026-10-23).** The timer-collision detector
#: reads this box's real timer set, which is not a fixture anybody controls:
#: `sysstat-collect.timer` fires every ten minutes here, so an arm driven
#: against the real manager would pass or fail on the wall clock. So
#: `list-units` and `show` are served from files under
#: `$ARM_WATCHER_FAKE_TIMERS_DIR`, per manager, and the DEFAULT IS AN EMPTY
#: DIRECTORY -- which is what every pre-existing arm in this file gets: both
#: managers enumerate zero timers and the detector clears.
#:
#: `show` EXITS 1 WHEN THERE IS NO FIXTURE, deliberately. A stub that invented
#: an empty answer would hand the detector the exact reading the wrong manager
#: hands it in production (every field answered, `LoadState` the only tell) and
#: an arm written to prove the refusal would then prove the stub.
SYSTEMCTL_STUB = """#!/usr/bin/env bash
printf '%s\\n' "$@" >> "$ARM_WATCHER_SYSTEMCTL_LOG"
mgr=system
args=()
for a in "$@"; do
  if [ "$a" = --user ]; then mgr=user; else args+=("$a"); fi
done
dir=${ARM_WATCHER_FAKE_TIMERS_DIR:-}
case "${args[0]:-}" in
  list-units)
    #: STDERR, not stdout: this is systemctl's "unit file changed on disk"
    #: warning, which NAMES A UNIT. The detector must not parse it.
    if [ -n "${ARM_WATCHER_FAKE_LIST_STDERR:-}" ]; then
      printf '%s\\n' "$ARM_WATCHER_FAKE_LIST_STDERR" >&2
    fi
    if [ -n "$dir" ] && [ -f "$dir/$mgr.units" ]; then cat "$dir/$mgr.units"; fi
    exit "${ARM_WATCHER_FAKE_LIST_RC:-0}"
    ;;
  show)
    unit=${args[$(( ${#args[@]} - 1 ))]}
    if [ -n "$dir" ] && [ -f "$dir/$mgr.show.$unit" ]; then
      cat "$dir/$mgr.show.$unit"; exit 0
    fi
    #: 273: A SERVICE WITH NO FIXTURE GETS THE MEASURED QUIET CASE, and a TIMER
    #: with none still exits 1. The two are different questions. A timer's
    #: invented answer would hand the collision detector the exact reading the
    #: WRONG MANAGER hands it in production (every field answered, `LoadState`
    #: the only tell), which is why that half stays a failure. The arm's own
    #: transient, by contrast, HAS a start stamp whenever it has started -- all
    #: three stamps populated on a `--collect` `Type=simple` unit, measured on
    #: two boxes (results 240 section 10.5) and again on this box's own probe
    #: (`probe273agentf`, 2026-10-24T21:07:41Z, all three equal) -- so the quiet
    #: case for a service
    #: is populated, and the empty one is what an arm has to ask for. This is
    #: `add_timer`'s rule ("THE DEFAULTS ARE THE QUIET CASE and they are the
    #: measured quiet case") applied to the other unit type.
    case "$unit" in
      *.timer)
        printf 'no fixture for %s on the %s manager\\n' "$unit" "$mgr" >&2
        exit 1 ;;
    esac
    #: systemd's own spelling, measured on this box 2026-10-24:
    #: `ExecMainStartTimestamp=Sat 2026-10-24 18:30:09 UTC`. `date` and not a
    #: python stamp, because this is the clock domain the tool under test reads
    #: (`gate_now`'s rule) -- the clock-shift plugin moves python's, not bash's.
    now=$(date -u +'%a %Y-%m-%d %H:%M:%S UTC')
    printf 'ExecMainStartTimestamp=%s\\n' "$now"
    printf 'InactiveExitTimestamp=%s\\n' "$now"
    printf 'ActiveEnterTimestamp=%s\\nLoadState=loaded\\n' "$now"
    exit 0
    ;;
esac
printf '%s\\n' "${ARM_WATCHER_FAKE_STATE:-inactive}"
test "${ARM_WATCHER_FAKE_STATE:-inactive}" = active
"""


#: 240: records argv and prints a ref, so the arm's take is drivable without
#: touching any remote. `--release-window` just records.
PUSH_GATE_STUB = """#!/usr/bin/env bash
printf '%s\n' "$@" >> "$ARM_WATCHER_PUSH_GATE_LOG"
if [ "${1:-}" = --take-window ]; then
  if [ -n "${ARM_WATCHER_FAKE_TAKE_FAILS:-}" ]; then
    printf 'WINDOW TAKE FAILED\n'; exit 15
  fi
  printf 'refs/push-take/receipt-testbox-%s\n' "${3:-0}"
fi
exit 0
"""


#: 240: real `git` for every subcommand EXCEPT `push`, which fails loudly.
#: `exec` so the real binary replaces this shell and nothing is wrapped twice.
GIT_SHADOW = """#!/usr/bin/env bash
for a in "$@"; do
  if [ "$a" = push ]; then
    printf '%s\n' "REFUSING: this suite may not move a remote (test_arm_watcher)" >&2
    exit 97
  fi
  case "$a" in -*) ;; *) break ;; esac
done
exec {real} "$@"
"""


@pytest.fixture(autouse=True)
def _this_suite_cannot_move_a_remote_at_all(tmp_path, monkeypatch):
    """**THE CAPABILITY IS REMOVED, NOT THE ONE CALLER DIVERTED.**

    gx10-1's addition, 2026-10-23, and it is the arm we already agreed on
    pointed at a capability instead of a ref: the `ARM_WATCHER_PUSH_GATE`
    stub below proves ONE path is diverted; this proves NO path remains. The
    nine refs that reached origin were not found by a failing test -- they
    were found by looking at the remote afterwards -- so a caller nobody has
    written yet would succeed exactly as that one did.

    **AND THE DIRECTORY CANNOT BE THE ISOLATION.** `REPO` above is the real
    checkout and these subprocesses run with it as cwd; in a WORKTREE, which
    is how every receipt on both boxes runs, that repo's `origin` IS the
    shared remote. The directory is correct and the remote behind it is
    shared, so the guard has to sit on the push path itself.

    `git` is PATH-shadowed: every subcommand execs the real binary, `push`
    exits 97 with a named message. A suite that cannot move origin is then
    an assertion rather than an arrangement.
    """
    import shutil

    real = shutil.which("git")
    assert real, "no git on PATH"
    bindir = tmp_path / "shadow"
    bindir.mkdir(exist_ok=True)
    shadow = bindir / "git"
    shadow.write_text(GIT_SHADOW.format(real=real))
    shadow.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    return shadow


def test_THE_SHADOW_ITSELF_REFUSES_A_PUSH_AND_PASSES_EVERYTHING_ELSE():
    """**THE CONTROL FOR THE FIXTURE ABOVE**, because a guard nobody has seen
    work is not known to work -- the same reason the AST pin had to catch its
    own owner on its first run.

    Without this, a shadow with a typo'd branch would silently permit every
    push and the suite would look isolated for the same reason it looked
    isolated before: nothing fails.
    """
    out = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 0 and out.stdout.strip() == "true", out.stderr

    out = subprocess.run(["git", "push", "origin", "HEAD:refs/push-take/never"],
                         capture_output=True, text=True, cwd=REPO)
    assert out.returncode == 97, out.stdout + out.stderr
    assert "may not move a remote" in out.stderr, out.stderr


@pytest.fixture(autouse=True)
def _no_arm_can_reach_the_real_origin(tmp_path, monkeypatch):
    """**EVERY ARM IN THIS FILE IS CUT OFF FROM THE REAL `push_gate.sh`.**

    FOUND BY RUNNING THE SUITE AND THEN LOOKING AT ORIGIN, 2026-10-23. Brief
    240 made `arm_watcher.sh` take a ref on origin at the arm, through
    `push_gate.sh`; nothing in this file overrode that path, so the first
    run pushed **nine live `refs/push-take/receipt-gx10-2-*` to the shared
    remote**, where each would have refused the other box until its ceiling
    expired. Deleted by hand; this fixture is why it cannot recur.

    It is the sibling of `test_push_gate.py`'s hold-record fixture, in the
    direction that one does not cover: that guards a file under `$HOME`,
    this guards a REF ON A SHARED REMOTE, which no amount of `tmp_path`
    reaches. A test suite that can move origin is not isolated, and the
    isolation has to be by CONSTRUCTION -- an arm that forgets the override
    would otherwise be indistinguishable from one that has it, until
    somebody looks at a remote nobody thinks to look at.
    """
    bindir = tmp_path / "pg"
    bindir.mkdir(exist_ok=True)
    stub = bindir / "push_gate_stub.sh"
    stub.write_text(PUSH_GATE_STUB)
    stub.chmod(0o755)
    monkeypatch.setenv("ARM_WATCHER_PUSH_GATE", str(stub))
    monkeypatch.setenv("ARM_WATCHER_PUSH_GATE_LOG", str(tmp_path / "push_gate.argv"))
    return stub


def _git(*args: str, cwd: Path | None = None) -> str:
    """273: the harness's own git, with the ambient config OUT OF THE WAY.

    `GIT_CONFIG_GLOBAL=/dev/null` because a commit here must not pick up this
    box's `commit.gpgsign`, `init.defaultBranch` or hooks: a fixture that
    depends on the operator's config is a fixture that passes on one box.
    """
    assert REAL_GIT, "no git on PATH"
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        "GIT_TERMINAL_PROMPT": "0",
    }
    out = subprocess.run([REAL_GIT, *args], cwd=cwd, env=env,
                         capture_output=True, text=True)
    assert out.returncode == 0, (args, out.stdout, out.stderr)
    return out.stdout.strip()


def _repo_pair(root: Path, *, behind: int = 0) -> Path:
    """273 step 1a: a real repo whose `origin` IS A BARE REPO ON DISK.

    **A REAL FETCH AND NOT A STUBBED ONE, because the subject is a `git
    merge-base --is-ancestor` against a ref a fetch has to have written.** A
    stub would answer for the ancestry and say nothing about whether the fetch
    populated `origin/main` -- and `arm_watcher.sh` had no remote read at all,
    so there was nothing to regress against. `file://`-less local paths keep it
    offline: no network, a few milliseconds, and the suite's `git push` shadow
    is never exercised because nothing here pushes.

    `behind=n` is gates272's own shape: five commits, origin/main at the last,
    HEAD reset back n -- so `origin/main` is NOT an ancestor of HEAD and
    `rev-list --count HEAD..origin/main` is exactly n.
    """
    work = root / "work"
    work.mkdir(parents=True)
    _git("init", "-q", "-b", "main", str(work))
    shas = []
    for i in range(5):
        (work / f"f{i}.txt").write_text(f"{i}\n")
        _git("add", f"f{i}.txt", cwd=work)
        _git("commit", "-q", "-m", f"c{i}", cwd=work)
        shas.append(_git("rev-parse", "HEAD", cwd=work))
    _git("clone", "-q", "--bare", str(work), str(root / "origin.git"))
    _git("remote", "add", "origin", str(root / "origin.git"), cwd=work)
    _git("fetch", "-q", "origin", cwd=work)
    if behind:
        _git("reset", "-q", "--hard", shas[-1 - behind], cwd=work)
    return work


@pytest.fixture(scope="session")
def current_tree_repo(tmp_path_factory) -> Path:
    """273: the repo EVERY arm in this file now runs against, built once.

    **IT IS NOT THE REAL CHECKOUT ANY MORE, and that is the point.** Step 1a
    makes the arm run `git fetch origin` and refuse a tree behind it. Pointed at
    `REPO`, every arm in this file would fetch the SHARED remote over the network
    on every run and would pass or fail on what the other box pushed thirty
    seconds ago -- the `sysstat-collect.timer` problem with a remote behind it.
    So `ARM_WATCHER_REPO` is a throwaway repo whose origin is on disk and whose
    HEAD equals `origin/main`: the quiet case, offline, built once per session.
    """
    return _repo_pair(tmp_path_factory.mktemp("current-tree"))


@pytest.fixture
def box(tmp_path: Path, current_tree_repo: Path):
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
    #: EMPTY BY DEFAULT: both managers enumerate zero timers, which is the
    #: state every arm written before the timer grid existed expects.
    timers = tmp_path / "timers"
    timers.mkdir()

    def call(*args: str, state: str = "inactive", **env_extra: str):
        env = {
            **os.environ,
            #: 273 step 1a: the arm fetches and reads `origin/main`, so the repo
            #: it reads is a fixture now. See `current_tree_repo`.
            "ARM_WATCHER_REPO": str(current_tree_repo),
            "ARM_WATCHER_ARCHIVE": str(archive),
            "ARM_WATCHER_SYSTEMD_RUN": str(run_stub),
            "ARM_WATCHER_SYSTEMCTL": str(ctl_stub),
            #: 312 (d): the ref namespace's owner is the REAL tool, not a
            #: stub. It is pure name arithmetic for `classify` -- no remote
            #: read at all -- so there is nothing here to stub, and stubbing
            #: it would make every carrier assertion below a test of the
            #: stub's own idea of a window ref, which is the drift the one
            #: owner exists to end. `$ARM_WATCHER_REPO` is a throwaway repo
            #: with no `tools/` in it, so the override is REQUIRED rather
            #: than a convenience.
            "ARM_WATCHER_PUSH_TAKE": str(REPO / "tools" / "push_take.py"),
            "ARM_WATCHER_STUB_LOG": str(stub_log),
            "ARM_WATCHER_SYSTEMCTL_LOG": str(ctl_log),
            "ARM_WATCHER_FAKE_TIMERS_DIR": str(timers),
            "ARM_WATCHER_FAKE_STATE": state,
            #: the first-line wait is the slow part and every arm here stubs the
            #: thing that would write it, so it is cut to keep the suite quick.
            "ARM_WATCHER_FIRST_LINE_WAIT_S": "1",
            **env_extra,
        }
        p = subprocess.run([str(TOOL), *args], capture_output=True, text=True, env=env)
        return p.returncode, p.stdout + p.stderr

    def add_timer(unit: str, manager: str = "system", **fields: str) -> None:
        """Put one timer on a fake manager: a `list-units` row AND a `show` fixture.

        The DEFAULTS ARE THE QUIET CASE and they are the measured quiet case:
        `LoadState=loaded`, an EMPTY `NextElapseUSecRealtime` and
        `NextElapseUSecMonotonic=0`, which is what `logrotate.timer` and
        `hexapod-logrotate.timer` actually read on gx10-1 (2026-10-23T12:00Z).
        A default `FragmentPath` under `/usr/lib/systemd/` makes the timer
        VENDOR-provenance and therefore out of scope, so an arm that wants a
        timer in scope has to say so -- which is how the scope rule itself
        gets driven rather than assumed.
        """
        kind = "user" if manager == "user" else "system"
        row = {
            "Id": unit,
            "LoadState": "loaded",
            "Unit": unit.replace(".timer", ".service"),
            "FragmentPath": f"/usr/lib/systemd/{kind}/{unit}",
            "Persistent": "no",
            "NextElapseUSecRealtime": "",
            "NextElapseUSecMonotonic": "0",
        }
        row.update(fields)
        with (timers / f"{manager}.units").open("a") as fh:
            fh.write(f"{unit} loaded active waiting {unit}\n")
        (timers / f"{manager}.show.{unit}").write_text(
            "".join(f"{k}={v}\n" for k, v in row.items()))

    def add_timer_row(row: str, manager: str = "system") -> None:
        """Append a RAW `list-units` row with no `show` fixture behind it.

        Two faults need this and neither can be driven through `add_timer`,
        which always writes both halves: a row the awk cannot key (the
        enumeration's parse coverage) and a timer that is listed but whose
        `show` fails (the stub exits 1 when no fixture exists).
        """
        with (timers / f"{manager}.units").open("a") as fh:
            fh.write(row.rstrip("\n") + "\n")

    def set_unit_show(unit: str, manager: str = "user", **fields: str) -> None:
        """273: serve `systemctl show -p <...> <unit>` for a SERVICE.

        The arm reads its own transient's start stamp through `$SYSTEMCTL`, so
        the EMPTY and the UNPARSEABLE readings are drivable without arming
        anything -- which is the only way to drive them at all: on the shape
        this file arms, all three stamps are populated (results 240 section
        10.5), so the refusal is unreachable through a real launch.
        """
        (timers / f"{manager}.show.{unit}").write_text(
            "".join(f"{k}={v}\n" for k, v in fields.items()))

    call.add_timer = add_timer  # type: ignore[attr-defined]
    call.add_timer_row = add_timer_row  # type: ignore[attr-defined]
    call.set_unit_show = set_unit_show  # type: ignore[attr-defined]
    call.repo = current_tree_repo  # type: ignore[attr-defined]
    call.window_ref_file = (  # type: ignore[attr-defined]
        lambda task, unit: archive / task / f"{unit}.log.window")
    call.archive = archive  # type: ignore[attr-defined]
    call.argv = lambda: stub_log.read_text() if stub_log.exists() else ""  # type: ignore[attr-defined]
    pg_log = Path(os.environ["ARM_WATCHER_PUSH_GATE_LOG"])
    call.gate_argv = lambda: pg_log.read_text() if pg_log.exists() else ""  # type: ignore[attr-defined]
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
    #: `box.repo` AND NOT `REPO` SINCE 273: the default workdir is
    #: `$ARM_WATCHER_REPO`, which step 1a turned into a fixture (the arm fetches
    #: and reads `origin/main` from it, so it cannot be the shared checkout).
    #: The claim is unchanged -- a WorkingDirectory went with the launch and it
    #: is the repo the arm was told about.
    assert f"--property=WorkingDirectory={box.repo}" in argv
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
    #: `--workdir REPO` EXPLICITLY SINCE 273: `tools/window_receipt.sh` is
    #: resolved against the workdir, and the default workdir is now a throwaway
    #: repo with no `tools/` in it (step 1a made `$ARM_WATCHER_REPO` a fixture).
    #: The arm's subject is the outage filter and clause (6)'s resolution, both
    #: of which need the REAL tree to resolve against, so it names it.
    #: `--ceiling window` SINCE 421: a typed number on a window run is refused
    #: (see the 421 arms below), so the permitted direction is the derived one.
    rc, out = box("--task", "99", "--unit", "g2", "--ceiling", "window",
                  "--workdir", str(REPO), "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "70",
                  "--window-minutes", "70", "--engine-outage", "tier-a")
    assert rc == 0, out
    argv = box.argv().splitlines()
    tail = argv[argv.index("--"):]
    assert tail[1] == str(REPO / "tools/window_receipt.sh"), tail
    assert "--engine-outage" in tail and "tier-a" in tail, tail


def test_ARM_WATCHER_STILL_ALLOWS_THE_GATES_WITH_NO_OUTAGE_DECLARED(box, tmp_path):
    """The negative control: the refusal is about the DECLARATION, not the gates.

    A LIGHT receipt arms `four_gates.sh` directly and declares nothing, which is
    gx10-2's documented launch line. If this arm ever goes red the refusal has
    become a blanket ban on the tool it was meant to protect.
    """
    #: HOME=tmp (638t): an empty archive, so no derivation sits above the typed
    #: 5100 -- this arm's subject is the outage filter, not the ceiling rule.
    rc, out = box("--task", "99", "--unit", "g3", "--ceiling", "5100", "--",
                  "bash", "tools/four_gates.sh", "--window-minutes", "70", "/tmp/out",
                  HOME=str(tmp_path))
    assert rc == 0, out
    assert "tools/four_gates.sh" in box.argv()


def test_THE_EQUALS_FORM_IS_LEFT_TO_THE_GATES_OWN_USAGE_REFUSAL(box, tmp_path):
    """`--engine-outage=tier-a` is not a form the gates' parser accepts.

    Left alone deliberately, so their own "unknown flag" refusal speaks rather
    than this filter swallowing a usage error and inventing a clean run. The
    same choice `window_receipt.sh` makes about its own argv filter.
    """
    rc, out = box("--task", "99", "--unit", "g4", "--ceiling", "5100", "--",
                  "bash", "tools/four_gates.sh", "--engine-outage=tier-a", "/tmp/out",
                  HOME=str(tmp_path))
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


# ------------------------------------------- brief 240: the window take ref
#
# Three receipts ran on 2026-10-22 with no window take ref at all, because the
# reader was built and the writer never was. Both boxes read
# `refs/push-take/*`, got zero, and read it as "no window is open" -- which it
# could not mean. These arms drive the writer.


def test_THE_ARM_TAKES_A_WINDOW_REF_BEFORE_THE_UNIT_STARTS(box, gate_now):
    """**BEFORE, NOT AFTER.** A window open while origin is unheld is the
    whole defect; the opposite failure, a ref with no window behind it,
    expires by its own name and costs a wait."""
    rc, out = box("--task", "999", "--unit", "u999", "--ceiling", "120",
                  "--", "/bin/true")

    assert rc == 0, out
    gate = box.gate_argv()
    assert "--take-window" in gate, gate
    assert "window   refs/push-take/receipt-testbox-" in out, out

    #: THE EXPIRY IS IN THE NAME so either box reads live-from-dead with one
    #: `ls-remote` and nobody awake.
    #:
    #: **273 MOVED WHICH CEILING IT IS, so this arm now reads the FIRST take.**
    #: Before 273 there was one take and its expiry was `now + CEILING` on the
    #: ARM's clock; that number is still taken first, and it is still what this
    #: arm is about -- origin held from before the unit exists. The arm then
    #: re-stamps it to the UNIT's own deadline, so `taken[-1]` is a different
    #: quantity with a different bound and is pinned by the 273 arms at the
    #: bottom of this file. Two quantities, two assertions, neither reading the
    #: other's.
    taken = [ln for ln in gate.splitlines() if ln.isdigit()]
    assert taken, gate
    assert 0 < int(taken[0]) - gate_now() <= 121, taken


def test_THE_UNIT_CARRIES_THE_REF_TO_ITS_OWN_ExecStopPost(box):
    """The release has to know what to delete, and it is passed as a PLAIN
    ARGUMENT rather than recomputed: this process does not know when the arm
    happened, and a second derivation of the name is a second place for it
    to drift from `push_gate.sh`'s."""
    box("--task", "999", "--unit", "u999", "--ceiling", "120", "--", "/bin/true")

    argv = box.argv()
    assert "--take-ref refs/push-take/receipt-testbox-" in argv, argv
    assert "ExecStopPost=" in argv


def test_A_TAKE_THAT_FAILS_IS_SAID_OUT_LOUD_AND_THE_RUN_STILL_GOES(box):
    """A receipt whose window holds nothing is exactly the state that voided
    gates241, and an operator who is not told reads the arm as complete. The
    run proceeds -- a receipt is worth more than the hold around it -- but it
    says so, which is the difference between this and 2026-10-22."""
    rc, out = box("--task", "999", "--unit", "u999", "--ceiling", "120",
                  "--", "/bin/true", ARM_WATCHER_FAKE_TAKE_FAILS="1")

    assert rc == 0, out
    assert "NOT TAKEN" in out and "origin is NOT held" in out, out
    assert "--take-ref none" in box.argv(), box.argv()


def test_THE_END_PATH_RELEASES_AND_SYSTEMD_RUNS_IT_ON_EVERY_EXIT(box):
    """**THE RELEASE IS IN `ExecStopPost=`, WHICH IS THE ONLY PLACE IT WORKS.**

    A bash trap in the arming process cannot do it: that process exited
    minutes or hours before the unit does. systemd runs `ExecStopPost=` on
    every exit path including the ceiling and a SIGKILL, which is the same
    guarantee the terminal line already rests on -- and the case the ref
    exists for IS the ceiling kill.
    """
    ref = "refs/push-take/receipt-testbox-123"
    log = box.archive / "999" / "u999.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    rc, _ = box("--end", "--unit", "u999", "--log", str(log), "--take-ref", ref,
                SERVICE_RESULT="timeout", EXIT_CODE="killed")

    assert rc == 0
    assert "--release-window" in box.gate_argv()
    assert ref in box.gate_argv()
    #: AND THE TERMINAL LINE SURVIVED THE RELEASE. A release that cannot
    #: reach origin must not cost the only record that the run ended.
    assert "LOST MEASUREMENT" in log.read_text(), log.read_text()


def test_THE_END_PATH_RELEASES_NOTHING_WHEN_NOTHING_WAS_TAKEN(box):
    """`none` is a literal and not an empty string: an empty argument would
    be eaten by systemd's own splitting and `--take-ref` would swallow the
    next flag instead. The quoted-fragment lesson, one parser along."""
    log = box.archive / "999" / "u999.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    rc, _ = box("--end", "--unit", "u999", "--log", str(log), "--take-ref", "none",
                SERVICE_RESULT="success", EXIT_CODE="exited")

    assert rc == 0
    assert "--release-window" not in box.gate_argv()
    assert "DONE" in log.read_text()


# ====== 240 ITEM (b): A GREEN RECEIPT KEEPS ITS WINDOW PAST ITS DONE ======
#
# THE GAP, MEASURED ON THIS BOX. gates260 released its window at 20:32:46Z and
# its push ran at 20:34:09Z; gx10-1's 261 landed at 20:33:39Z, inside those 83
# seconds, and the push refused with "origin/main is not an ancestor of HEAD".
# That one was docs-only so the union route paid for it. A CODE commit in the
# same gap voids the receipt outright.
#
# So a GREEN receipt re-stamps its window to done+900 and holds origin for its
# own push; a RED or VOID one releases at once, because it is going nowhere and
# must not hold the other box for 900 s it has no use for.


def _ended(box, *, log_body, result="success", code="exited",
           ref="refs/push-take/receipt-testbox-123"):
    log = box.archive / "999" / "u999.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(log_body)
    rc, _ = box("--end", "--unit", "u999", "--log", str(log), "--take-ref", ref,
                SERVICE_RESULT=result, EXIT_CODE=code)
    return rc, log


GREEN_LOG = "######## DONE (mode=LIGHT four_gates=0 engine=0)\n"
RED_LOG = "######## DONE (mode=LIGHT four_gates=1 engine=0)\n"
VOID_LOG = "######## DONE (mode=FULL four_gates=97 engine=0)\n"


def test_240b_A_GREEN_RECEIPT_RESTAMPS_ITS_WINDOW_INSTEAD_OF_RELEASING(box):
    """The window becomes the push take at done, held by the receipt instead
    of by the pushing process.

    **THE ONE ARM OF THE SIX THAT FAILS ON THE PRE-FIX TREE**, measured by
    restoring `HEAD:tools/arm_watcher.sh` and running all six:

        assert '--restamp-window' in '--release-window\\nrefs/push-take/...'

    The other five pass before and after, and say so: pre-fix this path
    released unconditionally, which is coincidentally the right answer for a
    red, a void and an absent verdict and the wrong one only here.
    """
    rc, log = _ended(box, log_body=GREEN_LOG)

    assert rc == 0
    argv = box.gate_argv()
    assert "--restamp-window" in argv, argv
    assert "--release-window" not in argv, argv
    assert "refs/push-take/receipt-testbox-123" in argv
    assert "DONE" in log.read_text()


@pytest.mark.parametrize("body,what", [(RED_LOG, "red"), (VOID_LOG, "void")])
def test_240b_A_RED_OR_VOID_RECEIPT_RELEASES_AT_ONCE(box, body, what):
    """It is going nowhere, so it must not hold the other box for 900 s.

    Passes before and after: pre-fix this path released unconditionally. It
    is a no-regression pin, not a demonstration of the change.
    """
    rc, _log = _ended(box, log_body=body)

    assert rc == 0
    argv = box.gate_argv()
    assert "--release-window" in argv, (what, argv)
    assert "--restamp-window" not in argv, (what, argv)


def test_240b_THE_BRIEFS_OWN_DISCRIMINATOR_WOULD_HAVE_HELD_ORIGIN_AFTER_A_RED(box):
    """**THE PREMISE THIS ITEM WAS WRITTEN ON IS FALSE, AND THIS ARM IS THE
    MEASUREMENT.**

    The brief says: "`arm_watcher.sh` already holds the discriminator
    (`result=success` and `code=exited`) in the function that releases."
    That pair tells a run that reached its own end from one that was KILLED,
    which is a different question. `window_receipt.sh` exits 0 whether its
    gates were green or red, so on this box both of these produced the
    identical terminal line:

        gates255f  sum-of-exits 2 over 2 gates  ->  result=success exit=exited
        gates255g  sum-of-exits 0 over 2 gates  ->  result=success exit=exited

    Here is a RED receipt wearing exactly that pair. Re-stamping on it would
    hold origin for 900 s after every red receipt -- the opposite of the
    ruling -- so the arm pins that it does not.

    It passes on the pre-fix tree too, which does not weaken it: pre-fix
    nothing re-stamped at all. Its subject is the IMPLEMENTATION THE BRIEF
    ASKED FOR, which does not exist in either tree, and it is here so that
    writing it later goes red instead of green.
    """
    rc, _log = _ended(box, log_body=RED_LOG, result="success", code="exited")

    assert rc == 0
    assert "--restamp-window" not in box.gate_argv()


def test_240b_A_RECEIPT_THAT_PRINTED_NO_VERDICT_IS_NOT_GREEN(box):
    """**ABSENT IS NOT GREEN.** A receipt killed before it reached its own
    last line has no verdict, and no verdict releases. The alternative --
    treating a missing line as a pass -- would hold origin hardest in exactly
    the case where nothing is known about the tree.

    Passes before and after, for the reason the red and void arms do.
    """
    rc, _log = _ended(box, log_body="######## paths (235): nothing else\n",
                      result="timeout", code="killed")

    assert rc == 0
    assert "--release-window" in box.gate_argv()
    assert "--restamp-window" not in box.gate_argv()


def test_240b_THE_LAST_VERDICT_WINS_WHEN_A_UNIT_NAME_IS_REUSED(box):
    """A unit name can be reused and this log appended to, which is why
    `--status` reads the LAST terminal line. The verdict read is the same
    read and must agree: an old green above a fresh red is a red.

    Passes before and after, for the reason the red and void arms do; it
    guards the `tail -1` specifically, which a future edit could drop.
    """
    rc, _log = _ended(box, log_body=GREEN_LOG + "some later run\n" + RED_LOG)

    assert rc == 0
    assert "--release-window" in box.gate_argv()
    assert "--restamp-window" not in box.gate_argv()


# ========== THIS BOX'S OWN TIMER GRID (2026-10-23, the double void) =========
#
# The cross-box window take above holds ORIGIN against the OTHER box. It is a
# tree, a mode and a due time, with NO FIELD for what else cannot run on THIS
# box. So on 2026-10-23 `gates251f` and the system timer
# `hexapod-nightly-receipt.timer` (`OnCalendar=09:30:00 UTC`, `Persistent=yes`,
# starting its own receipt) ran concurrently on gx10-2 and BOTH VOIDed -- each
# had the other's pytest processes in its `box_census.sh` census.
#
# These arms drive the detector that refuses that arm. EVERY ONE OF THEM USES
# THE FAKE MANAGER, because the real timer set is not a fixture: gx10-1 has
# `sysstat-collect.timer` at a ten-minute cadence, so an arm against the real
# manager would pass or fail on the wall clock.


def _systemd_stamp(epoch: int) -> str:
    """systemd's own `NextElapseUSecRealtime` spelling: `Sat 2026-10-24 00:00:00 UTC`.

    **THE REALISTIC FORM AND NOT AN ISO STAMP, on purpose.** Despite the field
    name this value is a human date string, which is the thing the detector has
    to parse, and a fixture that handed it `2026-10-24T03:33:15Z` would drive a
    `date -d` the production field never reaches -- the same shape as the `\\b`
    right edge that could not match inside `2026-10-17T05:00Z` and read "the
    fix is absent" until a realistic fixture drove the branch.

    A FORMATTER over an epoch the caller passes in: it reads no clock, so it is
    not a second owner of the shell tools' clock (`gate_now` is, in
    `tests/conftest.py`). The weekday is derived from the same epoch, because
    GNU `date -d` rejects a day name that disagrees with the date.
    """
    import datetime as dt

    return dt.datetime.fromtimestamp(epoch, dt.UTC).strftime("%a %Y-%m-%d %H:%M:%S UTC")


def _systemd_span(total_s: int) -> str:
    """systemd's `format_timespan` spelling: `2d 15min 597.252ms`, `1d 8h 9min 16s`.

    Measured forms, gx10-1 2026-10-23T12:00Z: `systemd-tmpfiles-clean.timer`
    reads `2d 15min 597.252ms` and `ua-timer.timer` reads `1d 8h 9min
    16.060245s`. **`NextElapseUSecMonotonic` IS NOT MICROSECONDS** -- `systemctl
    show` runs every `USec` property through systemd's pretty-printer -- so a
    fixture that handed the detector an integer would test a fallback the box
    never emits.

    A formatter over a number the caller passes in; no clock in it.
    """
    parts = []
    for unit, size in (("d", 86400), ("h", 3600), ("min", 60)):
        if total_s >= size:
            parts.append(f"{total_s // size}{unit}")
            total_s %= size
    parts.append(f"{total_s}.000000s")
    return " ".join(parts)


def _uptime_s() -> int:
    """The clock `NextElapseUSecMonotonic` is relative to, read where the detector
    reads it: `/proc/uptime` field 1.

    A KERNEL FILE, so `tools/pytest_clock_shift` cannot move it and a monotonic
    fixture needs no `gate_now` -- unlike the realtime one, which is in bash's
    `date` domain and does.
    """
    with open("/proc/uptime", encoding="utf-8") as fh:
        return int(float(fh.read().split()[0]))


def _refused_nothing(box, unit: str, task: str = "99") -> None:
    """**THE EFFECT OF A REFUSAL, which is what an arm has to assert.**

    A guard green because it asserted the raise and not the state is the shape
    that has bitten this repo repeatedly, and brief 240 put a REMOTE on the
    far side of this particular arm: a detector that refused after taking the
    window would leave a live `refs/push-take/*` on origin refusing the other
    box for the length of its ceiling, and the exit code would look identical.

    So: no unit was started, NO TAKE REF WAS REQUESTED, and the log was not
    truncated.
    """
    assert box.argv() == "", f"nothing may be armed by a refused launch: {box.argv()}"
    assert "--take-window" not in box.gate_argv(), (
        "a refused arm must not have moved origin's refs: " + box.gate_argv())
    assert not (box.archive / task / f"{unit}.log").exists(), (
        "the refusal must fire BEFORE the log is truncated")


def test_A_COLLIDING_REALTIME_TIMER_ON_THE_SYSTEM_MANAGER_REFUSES(box, gate_now):
    """The incident's own shape: the nightly receipt's timer, 300 s away.

    FAILS IF the detector reads only the monotonic field; if it clears a timer
    whose realtime elapse is inside the ceiling; if it does not read the SYSTEM
    manager at all (this timer is only on that one, which is the point --
    `arm_watcher.sh` runs as `--user` and the colliding timer does not); or if
    it refuses after arming or after taking the window.

    `gate_now` and not `datetime.now()`: the stamp is parsed by `date -d` in
    bash, which `tools/pytest_clock_shift` cannot move, so a stamp built in
    Python's shifted clock would be a month in the future by the subject's
    clock and this arm would read the CLEAR it exists to disprove.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/etc/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 300))

    rc, out = box("--task", "99", "--unit", "t1", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 9, out

    #: **ASSERTED ON THE HIT LINE, NOT ON THE REFUSAL'S PROSE, and that is a
    #: correction the reviewer forced.** The first version asserted
    #: `"Persistent=yes" in out` and `"UNDERSTATES THE HAZARD" in out`; both
    #: strings live in the fixed paragraph the refusal prints on EVERY
    #: collision, so both were green by construction -- proven by setting the
    #: fixture's `Persistent="no"` and still passing, and by an empty
    #: `Persistent=` still printing the `Persistent=yes MEANS...` sentence.
    #: The per-collider value is printed from the unit's own field, so the
    #: claim has to be made about the line that carries it.
    hit = next((ln for ln in out.splitlines()
                if "hexapod-nightly-receipt.timer (system)" in ln), None)
    assert hit is not None, out
    assert re.fullmatch(
        r"\s*hexapod-nightly-receipt\.timer \(system\) in \d+s by realtime"
        r" -- Persistent=yes, triggers hexapod-nightly-receipt\.service",
        hit), hit
    #: and the prose caveat is still required -- just not as the proof that
    #: the field was read.
    assert "UNDERSTATES THE HAZARD" in out, out
    _refused_nothing(box, "t1")


def test_A_COLLIDING_MONOTONIC_TIMER_ON_THE_USER_MANAGER_REFUSES(box):
    """**A REALTIME-ONLY READ MISSES THIS ENTIRELY**, which is why both fields
    are read: the receipt's own restore guard is monotonic.

    FAILS IF the detector reads only `NextElapseUSecRealtime` (empty here, so
    the timer would read "no next elapse"); if it cannot parse systemd's span
    format; if it compares the span against the wall clock instead of
    `/proc/uptime`; or if it does not enumerate the USER manager.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-nightly-receipt.timer",
                  Persistent="no",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic=_systemd_span(_uptime_s() + 300))

    rc, out = box("--task", "99", "--unit", "t2", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "hexapod-nightly-receipt.timer (user)" in out, out
    assert "by monotonic" in out, out
    _refused_nothing(box, "t2")


def test_MONOTONIC_ZERO_ON_A_REALTIME_TIMER_IS_NOT_A_COLLISION(box, gate_now):
    """**THE FALSE-POSITIVE ARM. It reds the moment the `0` special case goes.**

    Measured on gx10-1 2026-10-23T12:00Z: `logrotate.timer` and
    `hexapod-logrotate.timer` are purely realtime-based and both read
    `NextElapseUSecMonotonic=0`, as do 14 of the 18 system timers. `0` does NOT
    mean "elapses now". A naive `monotonic < ceiling` test fires on every one
    of them, and the detector then refuses every receipt on the box -- which is
    worse than useless, because a refusal that refuses everything is a refusal
    somebody switches off at 2 a.m.

    FAILS IF `0` is treated as a monotonic elapse: `0 - uptime` is a large
    NEGATIVE remaining, which is inside any ceiling, so the arm gets rc 9 and
    the real figure (15 h away by realtime) is never reached.

    The realtime value is the measured one, 2026-10-24T03:33:15Z, expressed as
    a delta from the TOOL's clock so the arm does not expire.
    """
    box.add_timer("hexapod-logrotate.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-logrotate.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 55509),
                  NextElapseUSecMonotonic="0")

    rc, out = box("--task", "99", "--unit", "t3", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 0, out
    assert "timers   CLEAR: 0 of 1 in-scope" in out, out
    assert "/bin/echo" in box.argv() or "echo" in box.argv(), box.argv()


def test_LOAD_STATE_NOT_FOUND_REFUSES_INSTEAD_OF_READING_AS_NEVER_ELAPSES(box):
    """**THE SINGLE MOST IMPORTANT CORRECTNESS POINT, and this is its arm.**

    Measured 2026-10-23T11:56Z: `systemctl show -p NextElapseUSecRealtime -p
    NextElapseUSecMonotonic -p Persistent hexapod-logrotate.timer` with NO
    `--user` -- the wrong manager for that unit -- returns an EMPTY realtime
    elapse, `infinity` monotonic, `Persistent=no` and `Id=hexapod-logrotate.timer`.
    Every field answers, confidently, with "never elapses", including the `Id`
    a reader would check to be sure it got the right unit. The only tell is
    `LoadState=not-found`.

    FAILS IF the detector skips `LoadState`: the fixture below is exactly that
    reading, so a reader without the assertion CLEARS it and the arm gets rc 0.
    A clause whose subject is absent, reading as an all-clear.
    """
    box.add_timer("hexapod-logrotate.timer", manager="system",
                  LoadState="not-found",
                  FragmentPath="",
                  Persistent="no",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic="infinity")

    rc, out = box("--task", "99", "--unit", "t4", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "LoadState='not-found'" in out, out
    assert "hexapod-logrotate.timer" in out, out
    _refused_nothing(box, "t4")


def test_THE_RECEIPTS_OWN_GUARD_IS_EXEMPT_AND_THE_WHOLE_LIST_IS_PRINTED(box):
    """`hexapod-tier-a-restore.timer` is armed BY THE RECEIPT; refusing on it
    would make every FULL unarmable, so excluding it is why a FULL can arm at
    all. Excluded BY EXACT UNIT ID, never by prefix -- `hexapod-tier-a-*` would
    also exempt a future unit nobody has measured.

    AND THE WHOLE HARMLESS-LIST IS PRINTED AT THE MOMENT IT EXEMPTS ANYTHING,
    both entries with their dated reasons: an exemption read in isolation looks
    like a one-off, and the entry beside it is the one nobody re-derives.

    FAILS IF the exclusion is dropped (rc 9 on a monotonic elapse 60 s away);
    or if the exemption is silent, or prints only the entry that fired. The
    prefix half of the claim is `test_A_HARMLESS_LIST_ENTRY_IS_NOT_A_PREFIX`
    below, which is where it belongs: the reviewer showed that swapping the
    exact compare for a prefix `case` left this arm green, because no fixture
    here had an id related to a harmless entry by prefix at all. A docstring
    that names a failure mode its own arm cannot reach is prose prescribing a
    report.
    """
    box.add_timer("hexapod-tier-a-restore.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-tier-a-restore.timer",
                  Persistent="no",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic=_systemd_span(_uptime_s() + 60))

    rc, out = box("--task", "99", "--unit", "t5", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 0, out
    assert "EXEMPTED  hexapod-tier-a-restore.timer" in out, out
    #: both entries, in full, with their reasons
    assert "the receipt's own Tier A restore guard" in out, out
    assert "hexapod-contention.timer" in out, out
    assert "stdlib only" in out, out
    assert "timers   CLEAR: 0 of 0 in-scope" in out, out
    assert box.argv() != "", "an exempted timer must not block the arm"


def test_A_BOX_WITH_NO_TIMERS_PRINTS_WHAT_IT_ENUMERATED_AND_ARMS(box):
    """**A GREEN HAS TO BE A READ AND NOT A SILENCE**, so the count is printed
    per manager and the denominator is IN the verdict sentence.

    `timers CLEAR` over an enumeration that returned zero because it asked a
    manager that is not running is the same sentence as a real reading of a
    quiet box. The counts are the only difference, which is why they are not
    beside the verdict but inside it.

    FAILS IF the detector clears silently, or prints a verdict with no
    denominator, or omits either manager.
    """
    rc, out = box("--task", "99", "--unit", "t6", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 0, out
    assert "system manager: 0 timer(s) enumerated" in out, out
    assert "user manager: 0 timer(s) enumerated" in out, out
    assert "timers   CLEAR: 0 of 0 in-scope timer(s) elapse inside the 5100s ceiling" in out, out
    assert "enumerated 0" in out, out


def test_AN_ENUMERATION_THAT_CANNOT_RUN_IS_A_REFUSAL_not_an_empty_list(box):
    """**THE EMPTY INSTRUMENT THAT EXITS 0.** A census that could not run reads
    exactly like a quiet box in a count, so the enumeration's own exit code is
    checked and a non-zero is a refusal.

    FAILS IF the detector takes `list-units`'s output without its status: the
    stub prints nothing and exits 1 here, which a status-blind reader turns
    into "0 timers, clear".
    """
    rc, out = box("--task", "99", "--unit", "t7", "--ceiling", "5100",
                  "--", "/bin/echo", "x", ARM_WATCHER_FAKE_LIST_RC="1")

    assert rc == 9, out
    assert "could not enumerate" in out, out
    assert "exit 1" in out, out
    _refused_nothing(box, "t7")


def test_A_VENDOR_TIMER_INSIDE_THE_CEILING_IS_OUT_OF_SCOPE_AND_COUNTED(box, gate_now):
    """**THE SCOPING DECISION'S OWN ARM.** `sysstat-collect.timer` fires every
    TEN MINUTES on gx10-1 and `anacron.timer` hourly; a FULL receipt's ceiling
    is 5100 s. "Any timer" therefore refuses 100% of FULL receipts here.

    The predicate is narrower, and it is narrowed on a reading rather than a
    hunch: `tools/box_census.sh` matches a `pytest` at argv[0] or argv[1], `uv
    run pytest`, a python reaching `-m pytest`, and a `perception-tick`/`uv`
    carrying `--replay`, and NOTHING ELSE ENTERS THE CENSUS -- so a distro
    timer cannot put a line in one and cannot void a receipt. The readable
    discriminator is PROVENANCE: all 18 system timers and 2 of the 4 user
    timers here have vendor fragment paths; the two Hexapod ones are under
    `~/.config/systemd/user`.

    FAILS IF the predicate ever becomes "any timer" (rc 9), or if the
    out-of-scope population stops being counted -- an exclusion with no
    denominator beside it is the clause whose subject is absent.
    """
    box.add_timer("sysstat-collect.timer", manager="system",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 41))
    box.add_timer("anacron.timer", manager="system", Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 2050))

    rc, out = box("--task", "99", "--unit", "t8", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 0, out
    assert "system manager: 2 timer(s) enumerated, 0 in scope" in out, out
    assert "2 out of scope by vendor provenance" in out, out


def test_A_HEXAPOD_TIMER_UNDER_A_VENDOR_PATH_IS_STILL_IN_SCOPE_BY_NAME(box, gate_now):
    """The scope rule is a UNION of three signals, which is wider than any one.

    gx10-2's `hexapod-nightly-receipt.timer` is a system unit and this session
    could not read where its fragment lives, so provenance alone would be a
    guess about another box. The name clause reaches it wherever it is.

    FAILS IF the scope test is provenance only: the fixture below has a vendor
    fragment path, so it would be filtered out and the arm would get rc 0.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/usr/lib/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 900))

    rc, out = box("--task", "99", "--unit", "t9", "--ceiling", "5100",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    _refused_nothing(box, "t9")


def test_AN_UNPARSEABLE_NEXT_ELAPSE_IS_A_REFUSAL(box):
    """An unmeasured trigger is a refusal, not a pass -- in BOTH fields.

    FAILS IF a `date -d` that cannot place the realtime string, or a monotonic
    value in neither systemd's span form nor a bare integer, is swallowed into
    "no next elapse". `getattr`-default's shape in a shell: a wrong answer that
    is a VALID VALUE and parses.
    """
    box.add_timer("hexapod-a.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-a.timer",
                  NextElapseUSecRealtime="whenever it feels like it")
    rc, out = box("--task", "99", "--unit", "ta", "--ceiling", "60",
                  "--", "/bin/echo", "x")
    assert rc == 9, out
    assert "could not parse NextElapseUSecRealtime" in out, out
    _refused_nothing(box, "ta")


def test_AN_UNPARSEABLE_MONOTONIC_ELAPSE_IS_A_REFUSAL(box):
    """The monotonic half of the arm above; same reason, different field."""
    box.add_timer("hexapod-b.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-b.timer",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic="soon-ish")
    rc, out = box("--task", "99", "--unit", "tb", "--ceiling", "60",
                  "--", "/bin/echo", "x")
    assert rc == 9, out
    assert "could not parse NextElapseUSecMonotonic" in out, out
    _refused_nothing(box, "tb")


def test_A_LOADED_TIMER_WITH_NO_NEXT_ELAPSE_AT_ALL_IS_NOT_A_COLLISION(box):
    """`night-read-212.timer` is in exactly this state on gx10-1: loaded, empty
    realtime, `infinity` monotonic. A genuine "no next elapse".

    FAILS IF empty/`infinity` is treated as a reading rather than an absence --
    which would refuse every arm on this box, since one of its two in-scope
    timers is this one.
    """
    box.add_timer("night-read-212.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/night-read-212.timer",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic="infinity")
    rc, out = box("--task", "99", "--unit", "tc", "--ceiling", "5100",
                  "--", "/bin/echo", "x")
    assert rc == 0, out
    assert "timers   CLEAR: 0 of 1 in-scope" in out, out


def test_THE_GRID_READ_MODE_ARMS_NOTHING_AND_NEEDS_NO_UNIT(box, gate_now):
    """`--timer-grid --ceiling N` is a READ, so the detector can be run and
    disputed without arming anything.

    An instrument harder to run than the thing it guards is an instrument
    nobody re-derives -- `box_census.sh` lived outside the repo for exactly
    that reason. FAILS IF the read mode arms a unit, takes a window ref, or
    requires a `--unit`/`--task` it has no use for.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/etc/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 300))

    rc, out = box("--timer-grid", "--ceiling", "5100")
    assert rc == 9, out
    assert "hexapod-nightly-receipt.timer" in out, out
    assert box.argv() == "", box.argv()
    assert "--take-window" not in box.gate_argv(), box.gate_argv()

    rc, out = box("--timer-grid", "--ceiling", "60")
    assert rc == 0, out
    assert "timers   CLEAR: 0 of 1 in-scope" in out, out
    assert box.argv() == "", box.argv()


def test_THE_TIMER_REFUSAL_CODE_IS_DISTINCT_FROM_EVERY_OTHER_ONE(box):
    """9, and it is distinct because a caller has to tell "this box is busy"
    from "your argv is wrong" without parsing prose.

    2 is usage, 5 the log path, 6 a live unit, 7 `systemd-run`'s refusal, 8 the
    undeclared engine outage, and `--status` owns 0, 1, 3 and 4. FAILS IF a
    later edit reuses one of those for the timer grid.
    """
    tool = TOOL.read_text()
    assert "TIMER_RC=9" in tool, "the timer refusal code moved"

    #: EVERY explicit exit code a `die` caller in this file passes, read from
    #: the file rather than listed from memory: a list in a docstring is prose
    #: and drifts, and the claim here is that the timer code collides with none
    #: of them. `die` takes the code as its SECOND argument, so the pattern is
    #: the closing quote of the message followed by a bare integer.
    #: THE RIGHT EDGE HAS TO ALLOW `;;`, and that is a correction this arm made
    #: to itself on its first run: `$` alone found {6, 7, 8} and missed the two
    #: code-5 refusals, which are written `die "...: $LOG" 5 ;;` inside a
    #: `case`. A census that fails toward a SMALLER population reads as "the
    #: codes are free" -- `print what the pattern matched` before quoting any
    #: count, so the population is in the failure message below.
    passed = sorted(int(m) for m in
                    re.findall(r'"\s+(\d+)\s*(?:;;)?\s*$', tool, re.M))
    assert passed, "no `die <msg> <code>` call found at all -- the census is blind"
    assert set(passed).issuperset({5, 6, 7, 8}), (
        f"the pre-existing coded refusals moved; this census found {passed}, "
        "which is fewer than the five the file had when this arm was written "
        "(2 appears as `die <msg>` with no code and is not in this population)")
    assert 9 not in passed, (
        f"a literal `die ... 9` has appeared beside the timer grid's own code, "
        f"so 9 no longer means one thing: {passed}")
    #: and the timer refusals really do pass it, rather than a literal that
    #: this arm would then be reading past.
    assert re.search(r'"\$TIMER_RC"', tool), (
        "the timer refusals no longer pass $TIMER_RC, so the constant above is "
        "a decoration and the codes it is compared against are the wrong ones")


# ===== THE REVIEWER'S NULL MUTATIONS, EACH NOW HELD BY AN ARM (2026-10-23) ===
#
# An adversarial reviewer read the first commit from git and found SIX
# declarations with nothing behind them: deleting the `systemctl show` failure
# refusal, treating an overdue next elapse as no collision, narrowing the
# collision test to `-lt … -gt 0`, making an empty `FragmentPath` match the
# vendor arm, setting the `Persistent` fixture to "no", and replacing the
# exemption's exact compare with a prefix glob -- EACH left all 47 arms
# passing. Five of those six were claims my own comments or docstrings made in
# the present tense.
#
# Naming a fault family does not inoculate; only an assertion at the site
# does. These are the assertions.


def test_AN_OVERDUE_TIMER_REFUSES_rather_than_reading_as_already_past(box, gate_now):
    """**THE ONE-SIDED `<=` IS A DELIBERATE CHOICE AND THIS IS WHAT HOLDS IT.**

    A next elapse in the PAST is an overdue timer about to fire -- the manager
    was busy, or the box resumed -- which is more hazardous than one due in an
    hour, not less. The detector's own comment said so and nothing checked it:
    the reviewer changed the test to `-lt "$ceiling" -a "$soonest" -gt 0` and
    47 arms stayed green.

    FAILS IF the collision test gains a lower bound of any kind, or if a
    negative remaining time is read as "no next elapse".
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/etc/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() - 300))

    rc, out = box("--task", "99", "--unit", "o1", "--ceiling", "60",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    hit = next((ln for ln in out.splitlines()
                if "hexapod-nightly-receipt.timer (system)" in ln), None)
    assert hit is not None, out
    #: the remaining time is NEGATIVE and is printed as such, so a reader can
    #: tell "overdue" from "due in a moment" without re-deriving it.
    assert re.search(r"in -\d+s by realtime", hit), hit
    _refused_nothing(box, "o1")


def test_A_SHOW_THAT_FAILS_IS_A_REFUSAL_not_a_skipped_timer(box):
    """A timer that was LISTED but whose fields cannot be read cannot be cleared.

    The reviewer deleted this refusal outright and 47 arms stayed green,
    because every fixture wrote both halves (a listing row and a `show`
    answer) and nothing drove a timer with only the first.

    FAILS IF a non-zero `systemctl show` is swallowed into "no next elapse", or
    into a `continue` that drops the unit from the population it was counted
    in -- which would be the denominator fault one layer down: enumerated 1,
    measured 0, verdict CLEAR.
    """
    box.add_timer_row("hexapod-ghost.timer loaded active waiting hexapod-ghost.timer",
                      manager="user")

    rc, out = box("--task", "99", "--unit", "o2", "--ceiling", "60",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "`systemctl show` failed for hexapod-ghost.timer" in out, out
    assert "cannot be cleared" in out, out
    _refused_nothing(box, "o2")


def test_AN_EMPTY_FRAGMENT_PATH_IS_IN_SCOPE_not_filtered_as_vendor(box, gate_now):
    """**THE THIRD SCOPE SIGNAL, which was unarmed.**

    The scope rule is a union: not-vendor, OR named hexapod, OR unreadable.
    The third clause is the fail-closed half -- a timer whose provenance cannot
    be established must not be excluded on provenance -- and the reviewer
    showed it was unheld: adding `''` to the vendor `case` arm left 47 green,
    because the only fixture with an empty `FragmentPath` was the
    `LoadState=not-found` one, which hits the LoadState refusal first and
    never reaches the scope test.

    So this fixture is `loaded`, has an empty fragment path, and is named
    NOTHING like hexapod -- the two other signals are both absent, and only
    the unreadable clause can put it in scope.

    FAILS IF an empty `FragmentPath` is treated as vendor provenance.
    """
    box.add_timer("mystery-unit.timer", manager="system",
                  LoadState="loaded",
                  FragmentPath="",
                  Persistent="no",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 30))

    rc, out = box("--task", "99", "--unit", "o3", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "mystery-unit.timer (system)" in out, out
    _refused_nothing(box, "o3")


def test_THE_HEXAPOD_NAME_CLAUSE_IS_CASE_FOLDED(box, gate_now):
    """`HEXAPOD-nightly.timer` under a vendor path, elapsing in 60 s.

    Reviewer's finding: the first version compared literally, so this unit was
    OUT of scope and the arm would have gone ahead -- **taking the window ref
    on origin on the way**, which is the expensive half. No live unit is
    spelled this way, so it is a future naming choice rather than a present
    hole, and it costs one `,,` to close.

    FAILS IF the name clause goes back to a literal `*hexapod*`.
    """
    box.add_timer("HEXAPOD-nightly.timer", manager="system",
                  FragmentPath="/usr/lib/systemd/system/HEXAPOD-nightly.timer",
                  Persistent="no",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 60))

    rc, out = box("--task", "99", "--unit", "o4", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "HEXAPOD-nightly.timer (system)" in out, out
    _refused_nothing(box, "o4")


def test_A_SELF_REPORTED_Id_CANNOT_BUY_AN_EXEMPTION(box):
    """**THE EXEMPTION IS KEYED ON THE ENUMERATED ID, NOT ON `Id=`.**

    `Id=` is the field this file's own LoadState measurement proves
    untrustworthy: asked the wrong manager, `systemctl show` echoes the name
    back over a unit that is not there. An exemption is the one decision in
    the detector that makes a hazard DISAPPEAR, so it may only ever name a
    unit that was actually listed.

    The fixture below is listed as the colliding nightly receipt timer and
    REPORTS ITSELF as the harmless-listed restore guard. FAILS IF the
    exemption keys on the reported `Id`: the collision is then exempted, the
    arm goes ahead, and the exemption line names a unit the enumeration never
    saw.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="user",
                  Id="hexapod-tier-a-restore.timer",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime="",
                  NextElapseUSecMonotonic=_systemd_span(_uptime_s() + 120))

    rc, out = box("--task", "99", "--unit", "o5", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "EXEMPTED" not in out, out
    _refused_nothing(box, "o5")


def test_A_HARMLESS_LIST_ENTRY_IS_NOT_A_PREFIX(box):
    """**BOTH PREFIX DIRECTIONS, because a "lenient" match can be written either way.**

    `hexapod-tier-a-restore-v2.timer` is what a `hexapod-tier-a-*` glob would
    sweep up -- the exact mistake the detector's own comment warns about, and a
    plausible future unit name. `hexapod-contention.timer-staging.timer` is the
    other direction, an id of which a harmless entry is a PREFIX; it is
    synthetic, and it has to be, because an id that both ends in `.timer` (or
    the enumeration never keys it) and extends `hexapod-contention.timer`
    cannot also look natural.

    Both collide and both must refuse. FAILS IF the exact `=` compare in
    `_timer_harmless_reason` becomes a glob in either direction -- which the
    reviewer showed left 47 arms green, because no fixture was related to a
    harmless entry by prefix at all.
    """
    for unit in ("hexapod-tier-a-restore-v2.timer",
                 "hexapod-contention.timer-staging.timer"):
        box.add_timer(unit, manager="user",
                      FragmentPath=f"/home/ryan/.config/systemd/user/{unit}",
                      Persistent="no",
                      NextElapseUSecRealtime="",
                      NextElapseUSecMonotonic=_systemd_span(_uptime_s() + 90))

    rc, out = box("--task", "99", "--unit", "o6", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "hexapod-tier-a-restore-v2.timer (user)" in out, out
    assert "hexapod-contention.timer-staging.timer (user)" in out, out
    assert "EXEMPTED" not in out, out
    _refused_nothing(box, "o6")


def test_A_LISTING_ROW_THE_PARSE_CANNOT_KEY_IS_A_REFUSAL(box, gate_now):
    """**THE ENUMERATION'S STATUS WAS CHECKED AND ITS PARSE WAS NOT.**

    `m_total` is the post-awk count, so a row `list-units` printed that the
    awk could not key simply vanished -- and n rows that keyed 0 read as
    `0 timer(s) enumerated` with CLEAR beside it. The empty instrument's other
    half: the status answered for whether the census RAN, nothing answered for
    whether its output was understood.

    The reviewer then tried to find a live trigger and refuted every one
    (`COLUMNS=30/40`, `SYSTEMD_COLORS=1`, `SYSTEMD_URLIFY=1` all leave the
    column plain for non-tty output; all 22 real ids key), so present exposure
    is ZERO and the guard is kept for its cost.

    FAILS IF the row count and the keyed count stop being compared, or if the
    refusal does not print both numbers -- a coverage claim with no
    denominator is the clause whose subject is absent.
    """
    box.add_timer("hexapod-a.timer", manager="system",
                  FragmentPath="/home/ryan/.config/systemd/system/hexapod-a.timer",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 99999))
    box.add_timer_row("● some-mangled-row-with-no-unit-id", manager="system")

    rc, out = box("--task", "99", "--unit", "o7", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "2 non-blank row(s) but only" in out, out
    assert "1 of them carried a unit id" in out, out
    assert "some-mangled-row-with-no-unit-id" in out, (
        "the refusal must print the listing it could not key")
    _refused_nothing(box, "o7")


def test_A_WARNING_ON_STDERR_IS_NOT_A_PHANTOM_TIMER(box, gate_now):
    """**STDERR IS NOT CAPTURED INTO THE PARSED STREAM.**

    The first version captured with `2>&1`. systemctl's
    `Warning: The unit file ... of X.timer changed on disk` goes to stderr and
    NAMES A UNIT, so merging it manufactured a timer out of a warning --
    driven by the reviewer, one real timer read as `2 timer(s) enumerated,
    2 in scope`.

    FAILS IF `2>&1` comes back: the warning below names a `.timer`, so the
    enumeration would count 2 where 1 exists (or, with the row/keyed equality
    guard in place, refuse on a listing that is not a listing). Either way the
    count asserted here is wrong.

    The stream is NOT discarded: it stays on this process's stderr, where the
    operator sees it, which is why `out` here is stdout+stderr and the
    warning IS visible below.
    """
    box.add_timer("hexapod-logrotate.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-logrotate.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 99999))

    rc, out = box("--task", "99", "--unit", "o8", "--ceiling", "600",
                  "--", "/bin/echo", "x",
                  ARM_WATCHER_FAKE_LIST_STDERR=(
                      "Warning: The unit file, source configuration file or drop-ins "
                      "of ghost-unit.timer changed on disk. Run 'systemctl --user "
                      "daemon-reload' to reload units."))

    assert rc == 0, out
    assert "user manager: 1 timer(s) enumerated, 1 in scope" in out, out
    assert "timers   CLEAR: 0 of 1 in-scope" in out, out
    #: visible, not swallowed
    assert "ghost-unit.timer changed on disk" in out, (
        "the warning must still reach the operator: " + out)


def test_A_BARE_INTEGER_MONOTONIC_VALUE_IS_REFUSED_not_divided_by_a_million(box):
    """**THE µs FALLBACK WAS A FALSE-CLEAR GENERATOR AND IS GONE.**

    Reviewer's finding: `$(( v / 1000000 ))` on a 23-digit input yields about
    6,350 years -- positive, comfortably outside any ceiling, therefore
    CLEARED -- while the comment two screens up promised "anything else is a
    refusal". A leading-zero integer was read as OCTAL (`0000500000` -> 0),
    which at least failed closed, by accident, in the other direction.

    Nothing on this box emits a bare integer and nothing established that any
    systemd does, so it refuses. FAILS IF the division comes back: both
    fixtures below would then be cleared and the arm would get rc 0.
    """
    for i, raw in enumerate(("99999999999999999999999", "0000500000")):
        unit = f"hexapod-usec-{i}.timer"
        box.add_timer(unit, manager="user",
                      FragmentPath=f"/home/ryan/.config/systemd/user/{unit}",
                      NextElapseUSecRealtime="",
                      NextElapseUSecMonotonic=raw)

    rc, out = box("--task", "99", "--unit", "o9", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    assert "could not parse NextElapseUSecMonotonic" in out, out
    _refused_nothing(box, "o9")


def test_A_PERSISTENT_NO_COLLIDER_PRINTS_Persistent_no_on_its_hit_line(box, gate_now):
    """The other half of the F3 correction: the per-collider value is READ.

    The refusal's fixed paragraph says `Persistent=yes MEANS NEXT-ELAPSE
    UNDERSTATES THE HAZARD` on every collision, so an arm asserting that
    string proves nothing about the unit. This asserts the HIT LINE of a
    collider whose `Persistent` is `no`.

    FAILS IF the hit line stops interpolating the unit's own field -- it would
    then print `Persistent=` or a constant, and both arms (this and the
    `Persistent=yes` one) cannot be satisfied by the same constant.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/etc/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="no",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 120))

    rc, out = box("--task", "99", "--unit", "oa", "--ceiling", "600",
                  "--", "/bin/echo", "x")

    assert rc == 9, out
    hit = next(ln for ln in out.splitlines()
               if "hexapod-nightly-receipt.timer (system)" in ln)
    assert "Persistent=no," in hit, hit
    #: and the fixed caveat is still printed, which is why it is not the proof
    assert "Persistent=yes MEANS" in out, out


@pytest.mark.parametrize("mode", ["arm", "grid"])
def test_A_CEILING_TOO_LARGE_FOR_AN_INTEGER_COMPARISON_IS_REFUSED(box, gate_now, mode):
    """**THE ONLY WRONG VERDICT THE SHIPPED DETECTOR COULD PRINT.**

    Driven by the reviewer against `--timer-grid --ceiling
    99999999999999999999`: the grid branch validated digits-only with no range
    test, `[ "$soonest" -le "$ceiling" ]` then errored with `integer
    expression expected`, `test` returned **2**, the `if` body was skipped, and
    it printed `timers CLEAR ... inside the 99999999999999999999s ceiling`
    over a timer elapsing in 60 s, exit 0.

    The arm path escaped only by accident -- its own `test "$CEILING" -gt 0`
    errored the same way and died with the wrong message plus a raw bash error
    on stderr.

    Both branches now share `_timer_assert_ceiling`, so they CANNOT differ, and
    the length clause runs before any arithmetic comparison. FAILS IF either
    branch regains its own validation, or if the length clause moves below the
    `-gt 0` it exists to protect.
    """
    box.add_timer("hexapod-nightly-receipt.timer", manager="system",
                  FragmentPath="/etc/systemd/system/hexapod-nightly-receipt.timer",
                  Persistent="yes",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 60))

    big = "99999999999999999999"
    if mode == "arm":
        rc, out = box("--task", "99", "--unit", "ob", "--ceiling", big,
                      "--", "/bin/echo", "x")
    else:
        rc, out = box("--timer-grid", "--ceiling", big)

    #: a USAGE refusal (2), not the timer code and certainly not 0: the input
    #: is wrong before any timer has been read.
    assert rc == 2, out
    assert "20 digits" in out, out
    assert "reads as 'no collision'" in out, out
    #: NOT a clear, and no raw shell error either way.
    assert "CLEAR" not in out, out
    assert "integer expression expected" not in out, out
    assert box.argv() == "", box.argv()
    assert "--take-window" not in box.gate_argv(), box.gate_argv()


def test_THE_TWO_CEILING_BRANCHES_SHARE_ONE_VALIDATOR(box):
    """A difference between two copies of a check is what printed the false CLEAR.

    So the claim is structural: exactly one function asserts the ceiling, and
    both the arm path and the grid path call it. FAILS IF a second inline
    `case`/`-gt` validation reappears beside either call.
    """
    tool = TOOL.read_text()
    assert tool.count("_timer_assert_ceiling() {") == 1, (
        "the ceiling validator must have one owner")
    assert tool.count("\n  _timer_assert_ceiling\n") == 1, "the grid branch's call"
    assert tool.count("\n_timer_assert_ceiling\n") == 1, "the arm path's call"
    #: each clause has exactly ONE home, so a second inline copy beside either
    #: call site reds here rather than at 2 a.m. on the box that drifted.
    assert tool.count('die "--ceiling must be greater than 0"') == 1, (
        "the `-gt 0` ceiling refusal must have exactly one home")
    assert tool.count('[ "${#CEILING}" -le 18 ]') == 1, (
        "the length clause must have exactly one home")
    #: AND THE ORDER, which is the whole repair: the length clause runs before
    #: the arithmetic comparison it exists to protect. `-gt` is what breaks on
    #: an unparseable operand, so a length test below it guards nothing.
    assert tool.index('[ "${#CEILING}" -le 18 ]') < tool.index(
        'die "--ceiling must be greater than 0"'), (
        "the length clause must precede the `-gt 0` it protects")


# ============ 273: THE TAKE REF MUST OUTLIVE THE UNIT IT GUARDS =============
#
# The arm took the window for `now + CEILING` on its OWN clock while
# `RuntimeMaxSec=$CEILING` is counted by systemd from the UNIT's start, so the
# ref died before the unit by the take-to-launch latency: 11.8 s measured on
# gx10-2's gates271, 9.0 s on gx10-1's gates272c, unbounded on a loaded box.
# Reachable only when the unit runs to its ceiling -- a timeout or a wedge --
# which is the one state where a pytest is still live against the tree and a
# peer reading the ref sees origin free. Mechanism: results 240 section 10.
#
# EVERY ARM HERE STUBS THE LAUNCH, for this file's standing reason and for one
# more: the empty-stamp refusal is UNREACHABLE on the shape a real arm would
# produce (a live transient has all three stamps), so it can only be driven by
# serving the fields.


def test_273_THE_WINDOW_EXPIRY_IS_AT_OR_AFTER_THE_UNITS_OWN_DEADLINE(box, gate_now):
    """**THE ARM THAT FAILS ON THE PRE-FIX TREE**, which is the one the brief
    asks to be seen red.

    The launch's delay is 30 s -- longer than the 11.8 s measured gap -- and it
    is REPRESENTED IN THE STAMP RATHER THAN SLEPT: the quantity under test is
    `unit start + ceiling` against the ref's name, and a real `sleep 30` would
    put the suite's clock and the box's load inside the assertion while
    measuring nothing extra. The stamp is built with `gate_now` for the
    two-clock-domains reason: `arm_watcher.sh` reads bash's `date`, and the
    clock-shift plugin moves python's.

    Pre-fix the single take is `now + 120` while the unit's deadline is
    `now + 30 + 120`, so the ref expired before the unit it guards. DRIVEN on
    the pre-fix file (restored from `HEAD:tools/arm_watcher.sh`, 2026-10-24):

        AssertionError: the window take expires 30s BEFORE the unit it guards:
        ref expiry 1792875665, unit deadline 1792875695 (= start 1792875575 +
        ceiling 120) ... takes=[1792875665]
        assert 1792875665 >= 1792875695

    FOURTEEN of this section's SEVENTEEN arms are red on that file (measured
    2026-10-24: `14 failed, 3 passed, 66 deselected`); the three that are not
    say so in their own docstrings and carry the mutation that reds them.
    """
    start = gate_now() + 30
    box.set_unit_show("u273", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp=_systemd_stamp(start),
                      ActiveEnterTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out

    takes = [int(ln) for ln in box.gate_argv().splitlines() if ln.isdigit()]
    assert takes, box.gate_argv()
    deadline = start + 120
    expiry = takes[-1]
    assert expiry >= deadline, (
        f"the window take expires {deadline - expiry}s BEFORE the unit it guards: "
        f"ref expiry {expiry}, unit deadline {deadline} (= start {start} + "
        f"ceiling 120). The gap is reachable exactly when the unit runs to its "
        f"ceiling, which is when a pytest is still live against the tree. "
        f"takes={takes}")
    #: AND THE OLD, SHORT REF IS LET GO -- created first, deleted second, so
    #: origin is held twice in between and by neither at no instant.
    gate = box.gate_argv()
    assert "--release-window" in gate, gate
    assert gate.index("--take-window") < gate.index("--release-window"), gate


def test_273_THE_ANNOUNCEMENT_PRINTS_BOTH_INSTANTS_AND_NAMES_THE_DUE_TIME(box, gate_now):
    """Step 3. gates271 announced due 08:54:05Z over a ref expiring 08:53:54Z,
    because the two numbers came off different clocks; both now descend from the
    one start stamp, and the line says which one a message quotes.

    The margin means they are NOT the same instant, so the arm asserts the
    ORDER and the labels rather than equality: a ref that expires at or after
    the deadline it covers, and a deadline marked as the thing to quote.
    """
    start = gate_now() + 5
    box.set_unit_show("u273b", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273b", "--ceiling", "600",
                  "--", "/bin/true")
    assert rc == 0, out
    import datetime as dt

    def iso(epoch: int) -> str:
        return dt.datetime.fromtimestamp(epoch, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    assert f"unit deadline {iso(start + 600)}" in out, out
    assert "QUOTE THIS as the due time" in out, out
    assert f"ref expires   {iso(start + 600 + 120)}" in out, out
    assert "ExecMainStartTimestamp" in out, out
    #: the record carries it too, in the log the morning's reader opens
    log = (box.archive / "999" / "u273b.log").read_text()
    assert f"ARM_WATCHER WINDOW ref=refs/push-take/receipt-testbox-{start + 720} " in log, log
    assert (f"unit_deadline={start + 600} unit_start={start} "
            "field=ExecMainStartTimestamp") in log, log


def test_280_THE_ARM_ASKS_THE_ONE_OWNER_FOR_THE_HOLD_LINE(box, gate_now):
    """**280 step 1: THE LINE, NOT JUST THE NUMBER IN IT.**

    The deadline above has carried "QUOTE THIS" since 273 and the operator
    then wrote the sentence around it by hand -- which is why gates277's
    announcement had a due time and no release condition: the condition was in
    nobody's file. `push_gate.sh` owns the take refs, the hold record and the
    wording; this asserts the CALL, with the deadline as the due time and the
    TREE id (not the commit) as the subject, because that is the unit of
    account `--push` and `--hold-from` take.

    The call is asserted and not the text: the gate here is the file's own
    stub, so a text assertion would be about the stub (CLAUDE.md -- a test of
    a window script must not be able to start one: stub the work, assert the
    call). `tests/test_push_gate.py` drives the real wording.
    """
    start = gate_now() + 5
    box.set_unit_show("u280", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u280", "--ceiling", "600",
                  "--", "/bin/true")
    assert rc == 0, out

    import datetime as dt

    deadline = dt.datetime.fromtimestamp(start + 600, dt.UTC).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    argv = box.gate_argv().splitlines()
    assert "--hold-line" in argv, argv
    spec = argv[argv.index("--hold-line") + 1]
    #: ONE ARGUMENT, `<tree> <due ISO> <window ref>`, which is the verb's
    #: shape since 312 (b): the ref travels beside the due time so the
    #: RECORDING box can check its own record against origin instead of
    #: holding it on a due time nothing re-derives (the seventh stall of
    #: 2026-10-30).
    want = re.fullmatch(r"([0-9a-f]{40}) (\S+) (refs/push-take/\S+)", spec)
    assert want is not None, spec
    assert want.group(2) == deadline, (spec, deadline)
    assert want.group(3).startswith("refs/push-take/receipt-"), spec
    #: **THE TREE AND NOT THE COMMIT.** `--take-window` is handed `$TREE_HEAD`,
    #: a commit, because that is what a ref points at; the announcement names
    #: the TREE, because that is what `--push` and `--hold-from` take. The two
    #: are asserted DIFFERENT here rather than each being read as a sha: a
    #: 40-hex field is the same shape for both, which is how one would be
    #: handed for the other without anything noticing.
    commit = argv[argv.index("--take-window") + 1]
    assert want.group(1) != commit, (
        "the hold line was handed the COMMIT, not the receipted tree", spec)
    #: AND IT IS THE DEADLINE AND NOT THE REF'S EXPIRY: the two differ by the
    #: stop-phase margin, and 273's whole point is that only one of them is
    #: the due time a message quotes.
    ref_expiry = dt.datetime.fromtimestamp(start + 720, dt.UTC).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    assert want.group(2) != ref_expiry, spec


def test_273_AN_EMPTY_START_STAMP_REFUSES_AND_NAMES_BOTH_CAUSES(box):
    """**AN ASSERTION AND NOT A DEFAULT, because one reading covers two causes.**

    Empty by unit shape (`ActiveEnterTimestamp` on a `Type=oneshot` unit file)
    and absent by collection (a `--collect` unit already reaped, which reads
    `LoadState=not-found` with every field answered and `systemctl show`
    exiting 0) are different causes with the same reading. Arithmetic on the
    empty string would yield a confident wrong expiry -- a ref named for an
    instant nobody computed -- so the refusal is the instrument.

    AND IT IS THE ONE REFUSAL IN THE FILE THAT FIRES WITH A UNIT RUNNING, so
    the arm asserts the message says so: a refusal that implied nothing was
    armed would send an operator away from a live receipt.
    """
    box.set_unit_show("u273c", ExecMainStartTimestamp="", InactiveExitTimestamp="",
                      LoadState="not-found")

    rc, out = box("--task", "999", "--unit", "u273c", "--ceiling", "120",
                  "--", "/bin/true")

    assert rc == 10, (rc, out)
    assert "EMPTY BY UNIT SHAPE" in out, out
    assert "ABSENT BY COLLECTION" in out, out
    assert "LoadState               not-found" in out, out
    assert "CANNOT SAY 'NOTHING HAS BEEN ARMED'" in out, out
    #: the unit WAS armed and is not stopped: the refusal is about the deadline,
    #: never about the run.
    assert box.argv() != "", "the launch happened; only the deadline is unverified"
    assert "--take-window" in box.gate_argv()


def test_273_AN_UNPARSEABLE_START_STAMP_REFUSES_TOO(box):
    """A stamp `date -d` cannot place is an UNMEASURED start, not a zero.

    A separate arm from the empty one because the cures differ: an empty field
    is a shape or a collection question, an unparseable one is a format this
    file has not measured.
    """
    box.set_unit_show("u273d", ExecMainStartTimestamp="Yesterday-ish",
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273d", "--ceiling", "120",
                  "--", "/bin/true")

    assert rc == 10, (rc, out)
    assert "could not" in out and "Yesterday-ish" in out, out
    assert "WAS NOT STOPPED" in out, out


def test_273_THE_FALLBACK_FIELD_IS_READ_WHEN_ExecMainStart_IS_EMPTY(box, gate_now):
    """`InactiveExitTimestamp` is the documented fallback and
    `ActiveEnterTimestamp` is NEVER read -- the measured reason being that the
    field which is populated on the shape this file arms is EMPTY on the
    `Type=oneshot` unit file in the same repo, so a repair tested only against
    its own shape would be silently wrong on the other.

    So: `ActiveEnterTimestamp` is served with a stamp 9,999 s later, and the
    deadline must not be computed from it.
    """
    start = gate_now() + 7
    box.set_unit_show("u273e", ExecMainStartTimestamp="",
                      InactiveExitTimestamp=_systemd_stamp(start),
                      ActiveEnterTimestamp=_systemd_stamp(start + 9999),
                      LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273e", "--ceiling", "300",
                  "--", "/bin/true")
    assert rc == 0, out
    takes = [int(ln) for ln in box.gate_argv().splitlines() if ln.isdigit()]
    assert takes[-1] == start + 300 + 120, (takes, start)
    assert "InactiveExitTimestamp" in out, out


def test_273_A_UNIT_THAT_FINISHED_BEFORE_THE_READ_IS_NOT_A_REFUSAL(box):
    """**THE THIRD READING, AND IT IS READ POSITIVELY.** A `--collect` unit
    whose command took milliseconds is reaped before the stamp can be read, and
    its own `ExecStopPost` has already written the terminal line AND released
    the ref -- so nothing is running against the tree and nothing is left to
    hold. Refusing there would exit non-zero over a run that completed.

    Driven by serving an empty stamp with a terminal line already in the log,
    which is exactly the state that race leaves behind.
    """
    box.set_unit_show("u273f", ExecMainStartTimestamp="", InactiveExitTimestamp="",
                      LoadState="not-found")

    rc, out = box("--task", "999", "--unit", "u273f", "--ceiling", "120",
                  "--", "/bin/true",
                  ARM_WATCHER_FAKE_TERMINAL_LOG=str(box.archive / "999" / "u273f.log"))

    assert rc == 0, out
    assert "NOT RE-STAMPED" in out, out
    assert "ExecStopPost has released the ref" in out, out


def test_273_NO_TAKE_MEANS_NO_STAMP_REFUSAL(box):
    """The refusal is scoped to a ref that EXISTS. With origin unreachable the
    arm already says "origin is NOT held" and runs on, and an unreadable stamp
    must not turn that announced degradation into a refusal: there is no
    arithmetic to be wrong about and nothing to re-stamp.

    **GREEN ON THE PRE-FIX FILE, because pre-fix there was no refusal at all:
    it is a no-regression pin, not a demonstration.** Its own mutation, driven
    2026-10-24: replacing the `[ -n "$TAKE_REF" ]` guard on the stamp block with
    `true` reds it (rc 10 for rc 0) AND reds the 240 arm beside it,
    `test_A_TAKE_THAT_FAILS_IS_SAID_OUT_LOUD_AND_THE_RUN_STILL_GOES` -- two
    failures from one token, which is what the guard is holding.
    """
    box.set_unit_show("u273g", ExecMainStartTimestamp="", InactiveExitTimestamp="",
                      LoadState="not-found")

    rc, out = box("--task", "999", "--unit", "u273g", "--ceiling", "120",
                  "--", "/bin/true", ARM_WATCHER_FAKE_TAKE_FAILS="1")

    assert rc == 0, out
    assert "NOT TAKEN" in out, out
    assert "--take-ref none" in box.argv(), box.argv()


def test_273_THE_HOLD_IS_NEVER_SHORTENED_AT_THIS_EDGE_EITHER(box, gate_now):
    """240 (c)'s rule, at the arm: `max`, never `=`. A hold a receipt already
    has is not handed back, whatever the new reading says.

    **THE FIRST DRIVER FOR THIS ARM WAS WRONG AND IS RECORDED HERE.** It used a
    10 s ceiling, on the reasoning that a ceiling shorter than the margin leaves
    the arm's expiry already past the unit's deadline. It does not: both numbers
    carry the same ceiling, so the corrected expiry is later than the arm's by
    the margin MINUS the launch latency, which for a just-started unit is always
    later. The branch is reachable only when the START READING ITSELF is more
    than the margin OLDER than the arm's own clock read -- and that is a real
    reading rather than a hypothetical: measured on this box 2026-10-24,
    `brain.service` reads `InactiveExitTimestamp` 8m52s EARLIER than
    `ExecMainStartTimestamp`, because the second is the current main process and
    the first is when the unit left inactive. The fallback field on a restarted
    unit is exactly this shape, which is why it is a fallback and not a
    preference.

    FAILS IF the re-stamp is unconditional: a start read 300 s ago with a 120 s
    ceiling would then move the expiry 300 s EARLIER than the arm took it.
    """
    start = gate_now() - 300
    box.set_unit_show("u273h", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273h", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out
    assert "LEFT AS TAKEN" in out, out
    takes = [int(ln) for ln in box.gate_argv().splitlines() if ln.isdigit()]
    assert len(takes) == 1, ("nothing may be re-stamped shorter", takes)
    assert "--release-window" not in box.gate_argv(), box.gate_argv()


def test_273_THE_CORRECTED_REF_REACHES_THE_UNITS_OWN_ExecStopPost(box, gate_now):
    """**THE COMPLEMENT OF THE FIX, AND WITHOUT IT THE FIX IS A LEAK.**

    `ExecStopPost=` is baked at `systemd-run` time, so the name on it is the one
    taken BEFORE the unit existed. The correction happens after. Without a
    carrier the unit would delete a name no longer at origin and the corrected
    ref would be released by nobody -- holding origin to its full expiry after
    every ordinary DONE, which is worse than the gap being repaired.

    So: the arm writes the corrected name into `$LOG.window`, the ExecStopPost
    names that file, and `--end` releases what the file says. A FILE and not a
    line in the log, because the unit's own stdout appends to that log and a
    sentinel the subject can write is the forged-sentinel shape.
    """
    start = gate_now() + 20
    box.set_unit_show("u273i", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273i", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out

    carrier = box.window_ref_file("999", "u273i")
    corrected = f"refs/push-take/receipt-testbox-{start + 120 + 120}"
    assert carrier.read_text().strip() == corrected, carrier.read_text()
    argv = box.argv()
    assert f"--take-ref-file {carrier}" in argv, argv

    #: and now the unit dies: `--end` must release the CORRECTED ref, not the
    #: one baked into its own ExecStopPost.
    log = box.archive / "999" / "u273i.log"
    stale = "refs/push-take/receipt-testbox-1"
    rc2, _ = box("--end", "--unit", "u273i", "--log", str(log),
                 "--take-ref", stale, "--take-ref-file", str(carrier),
                 SERVICE_RESULT="timeout", EXIT_CODE="killed")
    assert rc2 == 0
    gate = box.gate_argv()
    assert corrected in gate.splitlines(), gate
    assert stale not in gate.splitlines(), (
        "the ExecStopPost's baked name is no longer at origin: releasing it "
        "would leave the corrected ref held by nobody")
    assert "carrier=" in log.read_text(), log.read_text()


def test_273_A_STALE_CARRIER_FROM_LAST_NIGHT_IS_REMOVED_WITH_THE_LOG(box, gate_now):
    """A unit name is reusable and this file's `--status` already reads the LAST
    terminal line for that reason. A carrier left from a previous run would be
    read by tonight's `--end` and would release a ref that expired hours ago
    while tonight's went on holding origin, so it is removed where the log is
    truncated -- the two records cannot then disagree about which run they are.
    """
    carrier = box.window_ref_file("999", "u273j")
    carrier.parent.mkdir(parents=True, exist_ok=True)
    carrier.write_text("refs/push-take/receipt-testbox-1\n")
    start = gate_now()
    box.set_unit_show("u273j", ExecMainStartTimestamp=_systemd_stamp(start),
                      InactiveExitTimestamp="", LoadState="loaded")

    rc, out = box("--task", "999", "--unit", "u273j", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out
    assert carrier.read_text().strip() == (
        f"refs/push-take/receipt-testbox-{start + 240}"), carrier.read_text()


def test_273_A_CARRIER_THAT_IS_NOT_A_WINDOW_REF_IS_NOT_BELIEVED(box):
    """It is read into a `--release-window` call, and `push_gate.sh` exits 2 on a
    name that is not a window take ref -- so a garbage carrier would mean
    nothing is released at all. Validated by shape, the handed argument stands,
    and the log says which was used.
    """
    log = box.archive / "999" / "u273k.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")
    carrier = box.window_ref_file("999", "u273k")
    carrier.write_text("/etc/passwd\n")

    rc, _ = box("--end", "--unit", "u273k", "--log", str(log),
                "--take-ref", "refs/push-take/receipt-testbox-123",
                "--take-ref-file", str(carrier),
                SERVICE_RESULT="timeout", EXIT_CODE="killed")

    assert rc == 0
    assert "refs/push-take/receipt-testbox-123" in box.gate_argv()
    assert "holds no window take ref" in log.read_text(), log.read_text()


def test_273_AN_END_WITH_NO_CARRIER_FLAG_BEHAVES_AS_BEFORE(box):
    """A unit armed by the PREVIOUS version of this file calls the new one with
    the old argv, so the flag is optional and its absence means "no correction
    happened" rather than an error. Absent is unambiguous, which is the only
    reason a file is allowed to carry this at all.

    **GREEN ON THE PRE-FIX FILE BY DEFINITION** -- it asserts the pre-fix
    behaviour -- so it is a pin on the new flag not changing the old path. Its
    mutation, driven 2026-10-24: replacing the
    `[ -n "$TAKE_REF_FILE" ] && [ -s "$TAKE_REF_FILE" ]` guard with `true` reds
    it, because the carrier note is then written over an empty path (`carrier at
    holds no window take ref ()`).
    """
    log = box.archive / "999" / "u273l.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    rc, _ = box("--end", "--unit", "u273l", "--log", str(log),
                "--take-ref", "refs/push-take/receipt-testbox-123",
                SERVICE_RESULT="timeout", EXIT_CODE="killed")

    assert rc == 0
    assert "refs/push-take/receipt-testbox-123" in box.gate_argv()
    assert "carrier" not in log.read_text()


# -------- 273 STEP 1a: THE ARM ALSO CHECKS THE TREE IS CURRENT --------------
#
# gates272 was armed 09:34:33Z on a base four docs commits behind origin, the
# last of them landed 09:32:29Z, with no fetch. `push_gate.sh` makes this exact
# check immediately before the push; `arm_watcher.sh` had no executable remote
# read at all. One check at the second of two edges -- the same single-edge
# shape as the deadline, in the same file, found the same day.


def test_273_1a_A_TREE_BEHIND_ORIGIN_IS_REFUSED_WITH_BOTH_HASHES_AND_THE_COUNT(
        box, tmp_path: Path):
    """gates272's own shape: HEAD four commits behind `origin/main`.

    The refusal prints both hashes and the COUNT, because "behind" without a
    number is a sentence a reader cannot act on -- and it fires before anything
    is armed, before the take and before the log is truncated, which
    `_refused_nothing` is what asserts.
    """
    behind = _repo_pair(tmp_path / "behind", behind=4)
    head = _git("rev-parse", "HEAD", cwd=behind)
    ref = _git("rev-parse", "origin/main", cwd=behind)

    rc, out = box("--task", "99", "--unit", "b273", "--ceiling", "5100",
                  "--", "/bin/true", ARM_WATCHER_REPO=str(behind))

    assert rc == 11, (rc, out)
    assert "origin/main is NOT an ancestor of HEAD" in out, out
    assert head in out and ref in out, (head, ref, out)
    assert "behind       4 commit(s)" in out, out
    _refused_nothing(box, "b273")


def test_273_1a_A_CURRENT_TREE_PROCEEDS_AND_SAYS_SO(box):
    """The proceed path, driven -- otherwise the refusal is a gate nobody has
    seen open. `box.repo`'s HEAD is `origin/main`, which is the quiet case.
    """
    rc, out = box("--task", "99", "--unit", "c273", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out
    head = _git("rev-parse", "HEAD", cwd=box.repo)
    assert f"tree     CURRENT: origin/main {head} is an ancestor of HEAD {head}" in out, out
    assert "0 behind" in out, out


def test_273_1a_A_FETCH_THAT_CANNOT_RUN_IS_A_REFUSAL_not_a_pass(box, tmp_path: Path):
    """The timer grid's rule, for the timer grid's reason: an unmeasured
    ancestry reads exactly like a current tree. The cost is named in the code --
    with origin unreachable this refuses every arm on the box and there is
    deliberately no operator flag.

    Driven with a remote that is a path which does not exist, which is what an
    unreachable origin looks like to `git fetch` from here.
    """
    repo = tmp_path / "noremote"
    repo.mkdir()
    _git("init", "-q", "-b", "main", str(repo))
    (repo / "a").write_text("a\n")
    _git("add", "a", cwd=repo)
    _git("commit", "-q", "-m", "a", cwd=repo)
    _git("remote", "add", "origin", str(tmp_path / "does-not-exist.git"), cwd=repo)

    rc, out = box("--task", "99", "--unit", "f273", "--ceiling", "120",
                  "--", "/bin/true", ARM_WATCHER_REPO=str(repo))

    assert rc == 11, (rc, out)
    assert "git fetch origin` failed" in out, out
    assert "UNMEASURED" in out, out
    _refused_nothing(box, "f273")


def test_273_1a_THE_TAKE_AND_THE_ANCESTRY_READ_ONE_COMMIT(box):
    """The sha the ref carries is `$TREE_HEAD`, read by the ancestry check in the
    same run, rather than a second `rev-parse HEAD`. One read, so the ref and
    the verdict cannot be about different commits.

    **GREEN ON THE PRE-FIX FILE, AND IT CARRIES AN EQUIVALENT SURVIVING MUTANT
    NAMED RATHER THAN HIDDEN.** Pre-fix the take did its own `git -C "$REPO"
    rev-parse HEAD`, which returns the same value, so this arm cannot tell one
    read from two reads of an unchanged ref -- the race it would take to
    distinguish them is one nobody can summon, and a race you cannot summon is
    not a control. What it DOES hold is that the ref carries the sha the
    ancestry verdict was about: emptying `TREE_HEAD` after the check reds it
    (driven 2026-10-24, `assert '' == '77657cc2dac4...'`).
    """
    rc, out = box("--task", "99", "--unit", "s273", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out
    head = _git("rev-parse", "HEAD", cwd=box.repo)
    gate = box.gate_argv().splitlines()
    assert gate[0] == "--take-window", gate
    assert gate[1] == head, (gate, head)


def test_273_THE_TWO_NEW_REFUSAL_CODES_ARE_DISTINCT_AND_PASSED_BY_NAME():
    """10 and 11, held the way 9 is held and for the same reason: a caller must
    tell "the window's deadline is unverified" and "this tree is behind origin"
    from "your argv is wrong" without parsing prose.

    The sibling arm above censuses every BARE integer a `die` call passes and
    asserts 9 is not among them; this one asserts the same of 10 and 11, and
    that both are passed BY NAME -- a literal `die ... 10` beside the constant
    is how a code quietly comes to mean two things. The behaviour is pinned
    separately: the refusal arms assert rc 10 and rc 11 off real runs.
    """
    tool = TOOL.read_text()
    assert "STAMP_RC=10" in tool, "the start-stamp refusal code moved"
    assert "STALE_TREE_RC=11" in tool, "the stale-tree refusal code moved"
    passed = sorted(int(m) for m in
                    re.findall(r'"\s+(\d+)\s*(?:;;)?\s*$', tool, re.M))
    assert passed, "no `die <msg> <code>` call found at all -- the census is blind"
    assert 10 not in passed and 11 not in passed, (
        f"a literal `die ... 10|11` has appeared beside the named constants, so "
        f"the code no longer means one thing: {passed}")
    assert re.search(r'"\$STAMP_RC"', tool), (
        "the start-stamp refusals no longer pass $STAMP_RC, so the constant is "
        "a decoration")
    assert re.search(r'"\$STALE_TREE_RC"', tool), (
        "the stale-tree refusals no longer pass $STALE_TREE_RC, so the constant "
        "is a decoration")


# --------------------------------------------------------------------------
# 246 step 8: the ceiling is derived from this box's own FULL receipts.
# --------------------------------------------------------------------------

def _plant_full_receipt(home, task, unit, start, end, mode="FULL"):
    d = home / "bench-archive" / task / unit / "gates"
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.txt").write_text(
        f"mode: {mode}\nreason: planted\nspan: 1 path(s)\n"
        f"RECEIPT start {start}\nRECEIPT end {end}\n")


def _derive(home, tail_s: str | None = None):
    """Drive the derivation through the tool, not by sourcing the function. The
    function alone reads no kept file, so its serial tail is UNREAD (+0) unless
    `tail_s` is handed in (776b)."""
    env = {**os.environ, "HOME": str(home)}
    if tail_s is not None:
        env["SERIAL_TAIL_S"] = tail_s
    return subprocess.run(
        ["bash", "-c",
         f'source <(sed -n "/^_derive_ceiling() {{/,/^}}$/p" {TOOL}); _derive_ceiling'],
        capture_output=True, text=True, env=env)


def _kept_tail_s() -> str:
    """The kept `serial_tail_s` the whole tool reads (776b)."""
    import json
    return str(json.loads((REPO / "tools" / "test_shard_timings.json").read_text())
               ["serial_tail_s"])


def test_THE_CEILING_COMES_FROM_THIS_BOXS_OWN_LAST_THREE_FULL_RECEIPTS(tmp_path):
    """**MEASURED: gates253's gates ran 4,300 s against a 3,600 s ceiling and were
    KILLED** inside test-clock's +400 offset, every finished gate green. The suite
    grew into a round number somebody picked once.

    246 quotes 7200 s -- which is gx10-1's derivation from ITS durations. A ceiling
    is a fact about the box that runs the gates, and copying one across boxes is the
    error this session kept finding in other places.
    """
    _plant_full_receipt(tmp_path, "a", "g1", "2026-10-01T00:00:00Z", "2026-10-01T01:00:00Z")
    _plant_full_receipt(tmp_path, "b", "g2", "2026-10-02T00:00:00Z", "2026-10-02T01:10:00Z")
    _plant_full_receipt(tmp_path, "c", "g3", "2026-10-03T00:00:00Z", "2026-10-03T00:50:00Z")
    got = _derive(tmp_path)
    assert got.stdout.startswith("DERIVED "), got.stdout + got.stderr
    derived = int(got.stdout.split()[1])
    #: 25% OVER THE LONGEST (4200 s), not the average: the ceiling has to survive the
    #: worst of the three, and an average ceiling is one the slowest receipt dies on.
    assert "longest 4200" in got.stdout, got.stdout
    assert 5250 <= derived <= 5260, got.stdout


def test_A_DERIVED_CEILING_IS_NEVER_A_ROUND_NUMBER(tmp_path):
    """A trailing 7, so a reader can tell a derived ceiling from a typed one at a
    glance. 3600 and 7200 are the two numbers that have been wrong on this box."""
    _plant_full_receipt(tmp_path, "a", "g1", "2026-10-01T00:00:00Z", "2026-10-01T01:00:00Z")
    _plant_full_receipt(tmp_path, "b", "g2", "2026-10-02T00:00:00Z", "2026-10-02T01:00:00Z")
    _plant_full_receipt(tmp_path, "c", "g3", "2026-10-03T00:00:00Z", "2026-10-03T01:00:00Z")
    derived = int(_derive(tmp_path).stdout.split()[1])
    assert derived % 100 != 0, derived
    assert derived % 60 != 0, derived


def test_A_LIGHT_RECEIPT_IS_NOT_IN_THE_DERIVATION(tmp_path):
    """LIGHT is two gates and about ten minutes on this box; FULL is five and about
    seventy. Averaging them would hand a FULL receipt a LIGHT ceiling, which is
    gates253's death with extra steps."""
    _plant_full_receipt(tmp_path, "a", "g1", "2026-10-01T00:00:00Z", "2026-10-01T01:00:00Z")
    _plant_full_receipt(tmp_path, "b", "g2", "2026-10-02T00:00:00Z", "2026-10-02T01:00:00Z")
    _plant_full_receipt(tmp_path, "L", "gL", "2026-10-04T00:00:00Z", "2026-10-04T00:10:00Z",
                        mode="LIGHT")
    got = _derive(tmp_path)
    #: TWO FULL receipts is not three: it REFUSES rather than deriving from a short set.
    assert got.stdout.startswith("DERIVE-UNAVAILABLE 2"), got.stdout


def _plant_engine_free_receipt(home, rel, start, end):
    """A 421 engine-free receipt where `window_receipt.sh` writes it:
    `<archive>/<rel>/engine-free/receipt.txt` (`421/gates421`, or `gates521`
    straight under the archive)."""
    d = home / "bench-archive" / rel / "engine-free"
    d.mkdir(parents=True, exist_ok=True)
    (d / "receipt.txt").write_text(
        "mode: FULL\nreason: planted\nspan: 1 path(s)\nphase: engine-free -- planted\n"
        f"RECEIPT start {start}\nRECEIPT end {end}\n")


def test_521_THE_ENGINE_FREE_PHASES_OWN_RECEIPTS_ARE_IN_THE_DERIVATION(tmp_path):
    """**MEASURED, 521's FULL receipt on gx10-1 (2026-11-17):** the engine-free
    unit was KILLED at its 6407 s ceiling at 08:41:29Z, inside test-clock's +180
    offset, every finished gate but one order green; the phase needed ~7700 s.
    6407 was `_derive_ceiling`'s answer from the newest three FULL receipts it
    could SEE -- 283b 5125 s, 283 5095 s and 280 5007 s, all from before 421
    (2026-10-26..29) -- because it globbed only `*/gates/receipt.txt`, and since
    421 the engine-free phase writes `<unit>/engine-free/receipt.txt`. Nine
    engine-free receipts (7116-7343 s) were never read, so the ceiling stopped
    following the pass it bounds: 476's first engine-free unit died on the same
    6407, and the later ones ran only under a typed 8037 or 8400."""
    _plant_full_receipt(tmp_path, "283", "g1", "2026-10-29T05:12:24Z", "2026-10-29T06:37:19Z")
    _plant_full_receipt(tmp_path, "283b", "g2", "2026-10-29T11:03:59Z", "2026-10-29T12:29:24Z")
    _plant_full_receipt(tmp_path, "280", "g3", "2026-10-26T03:34:28Z", "2026-10-26T04:57:55Z")
    _plant_engine_free_receipt(tmp_path, "476/gates476b", "2026-11-13T22:56:21Z",
                               "2026-11-14T00:58:44Z")
    _plant_engine_free_receipt(tmp_path, "476/gates476c", "2026-11-14T01:03:54Z",
                               "2026-11-14T03:04:39Z")
    _plant_engine_free_receipt(tmp_path, "gates476d", "2026-11-14T03:32:15Z",
                               "2026-11-14T05:33:16Z")
    #: A window phase beside them is minutes long and stays out (421); it is
    #: written where a whole receipt was, `<unit>/gates/receipt.txt`.
    w = tmp_path / "bench-archive" / "gates476d" / "gates"
    w.mkdir(parents=True)
    (w / "receipt.txt").write_text("mode: FULL\nphase: window -- planted\n"
                                   "RECEIPT start 2026-11-14T05:34:13Z\n"
                                   "RECEIPT end 2026-11-14T05:36:49Z\n")
    got = _derive(tmp_path)
    assert got.stdout.startswith("DERIVED "), got.stdout + got.stderr
    #: 476b's 7343 s is the longest of the newest three; 25% over it, off the round.
    assert "longest 7343" in got.stdout, got.stdout
    assert int(got.stdout.split()[1]) == 9177, got.stdout


def test_521_A_KILLED_RECEIPT_HAS_NO_END_AND_IS_NOT_A_MEASUREMENT(tmp_path):
    """The killed 521 receipt has a start and no `RECEIPT end`: its length is
    the ceiling that killed it, not the pass's, so it is skipped and the three
    finished ones under it decide."""
    for n, (s, e) in enumerate([("2026-11-10T05:03:36Z", "2026-11-10T06:59:32Z"),
                                ("2026-11-10T09:22:08Z", "2026-11-10T11:12:33Z"),
                                ("2026-11-11T03:33:52Z", "2026-11-11T05:30:53Z")]):
        _plant_engine_free_receipt(tmp_path, f"t/g{n}", s, e)
    d = tmp_path / "bench-archive" / "gates521" / "engine-free"
    d.mkdir(parents=True)
    (d / "receipt.txt").write_text("mode: FULL\nphase: engine-free\n"
                                   "RECEIPT start 2026-11-17T06:54:49Z\n")
    got = _derive(tmp_path)
    assert "longest 7021" in got.stdout and "over 3 " in got.stdout, got.stdout


def test_FEWER_THAN_THREE_REFUSES_RATHER_THAN_GUESSING(tmp_path):
    """An empty archive must not produce a confident number. A derivation with no
    data is the round number this step exists to remove, wearing a figure's clothes.
    """
    got = _derive(tmp_path)
    assert got.stdout.startswith("DERIVE-UNAVAILABLE 0"), got.stdout


# =====================================================================
# BRIEF 312, AMENDMENT ITEM (c): THE COMPLETION NOTICE IS ARMED FIRST
# =====================================================================
#
# **STALL 5 OF 2026-10-30.** A detached receipt went GREEN at 04:30:02Z and
# sat unpushed for an hour, because nothing was armed to report that it had
# finished. From outside the box that is indistinguishable from an abandoned
# window -- the ref is there, the ceiling has not passed, and the only thing
# that knows is a log nobody is reading. A green nobody is waiting on must
# not be constructible, so the notice is armed BEFORE the unit starts, on the
# same `ExecStopPost=` that already releases the ref: one property, baked at
# `systemd-run` time, run by systemd on every exit path.
#
# This wants a WAKEUP and not a name, so there are two halves and both are
# driven: the arm bakes the notice, and `--wait` is the single sleeping
# command that returns the moment it lands.


def test_312c_THE_COMPLETION_NOTICE_IS_ARMED_BEFORE_THE_UNIT_STARTS(box):
    """Asserted by the CALL, with the unit stubbed, which is the only way to
    see "before": after the fact a baked property and a late one look the
    same."""
    rc, out = box("--task", "312", "--unit", "n312", "--ceiling", "120",
                  "--", "/bin/true")
    assert rc == 0, out
    line = next(a for a in box.argv().splitlines()
                if a.startswith("--property=ExecStopPost="))
    value = line[len("--property=ExecStopPost="):]
    assert "--notice-file " in value, value
    assert value.rstrip().endswith(".notice"), value
    #: ONE PROPERTY, not two units: the release and the notice fire from the
    #: same `ExecStopPost=`, so there is no ordering between them to get
    #: wrong and no second unit to fail to arm.
    assert box.argv().count("--property=ExecStopPost=") == 1, box.argv()


def test_312c_end_WRITES_THE_NOTICE_ON_GREEN_AND_ON_A_KILL(box):
    """Both exit paths, because the hour that was lost was a GREEN one -- and
    a VOID nobody is told about is the same silence with a worse ending."""
    log = box.archive / "312" / "n312.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    notice = box.archive / "312" / "n312.log.notice"

    log.write_text("######## DONE (mode=LIGHT four_gates=0 engine=0)\n")
    rc, _ = box("--end", "--unit", "n312", "--log", str(log),
                "--take-ref", "none", "--notice-file", str(notice),
                SERVICE_RESULT="success", EXIT_CODE="exited")
    assert rc == 0
    text = notice.read_text()
    assert "GREEN" in text and "n312" in text, text
    #: THE NOTICE SAYS WHAT TO DO NEXT, because a wakeup that only says
    #: "finished" leaves the reader to find the next command, which is the
    #: hour this is about.
    assert "push" in text.lower(), text

    notice.unlink()
    log.write_text("######## DONE (mode=FULL four_gates=1 engine=0)\n")
    rc, _ = box("--end", "--unit", "n312", "--log", str(log),
                "--take-ref", "none", "--notice-file", str(notice),
                SERVICE_RESULT="timeout", EXIT_CODE="killed")
    assert rc == 0
    assert "LOST MEASUREMENT" in notice.read_text(), notice.read_text()


def test_312c_wait_IS_ONE_SLEEPING_COMMAND_AND_RETURNS_WHEN_THE_NOTICE_LANDS(box):
    """**A WAIT IS ONE SLEEPING COMMAND OR A DETACHED UNIT, NEVER A LOOP OF
    CALLS** (CLAUDE.md). The waiter is therefore a MODE of this tool and not
    a thing the operator reassembles each night."""
    log = box.archive / "312" / "w312.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")
    notice = box.archive / "312" / "w312.log.notice"
    notice.write_text("ARM_WATCHER NOTICE unit=w312 verdict=DONE green=GREEN\n")

    rc, out = box("--wait", "--unit", "w312", "--log", str(log), "--timeout", "5")
    assert rc == 0, out
    assert "GREEN" in out, out


def test_312c_wait_TIMING_OUT_SAYS_SO_AND_IS_NOT_A_GREEN(box):
    """A waiter that returned 0 on a timeout would manufacture exactly the
    false completion stall 5 is about, one layer up."""
    log = box.archive / "312" / "t312.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")

    rc, out = box("--wait", "--unit", "t312", "--log", str(log), "--timeout", "1")
    assert rc == 18, out
    assert "NO NOTICE" in out, out


# ===================================================================== 323
# **THE CARRIER READS THE SAME DECISION THE RECEIPT TOOK.**
#
# This file's own comment at the verdict read spells the receipt's terminal line
# as `######## DONE (mode=<m> four_gates=<N> engine=<N>)`, and from 323 the
# engine field is a WORD on a box with no engine: `skipped`. A reader that
# assumes a number there reads nothing, and the absence of a reading is exactly
# what let three failed restore units accumulate unremarked on gx10-2.
#
# `green` stays keyed on `four_gates=` alone, which this arm pins: a skipped
# engine is not a red receipt, and a receipt whose outage never happened is
# pushable.

SKIPPED_LOG = "######## DONE (mode=FULL four_gates=0 engine=skipped)\n"


def test_323_THE_END_REPORTS_THE_ENGINE_WORD_IT_READ(box):
    log = box.archive / "323" / "e323.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(SKIPPED_LOG)
    rc, _ = box("--end", "--unit", "e323", "--log", str(log), "--take-ref", "none",
                SERVICE_RESULT="success", EXIT_CODE="exited")
    assert rc == 0
    text = log.read_text()
    assert "ENGINE skipped" in text, (
        "the carrier did not report the engine decision it was handed:\n" + text)
    assert "DONE" in text, text


def test_323_A_SKIPPED_ENGINE_IS_STILL_A_GREEN_RECEIPT(box):
    """A receipt that took no outage because there is no engine here is green
    on its gates and must be pushed, not re-run. `green` is a verdict about the
    GATES; reading the engine field into it would have made every gx10-2 FULL
    receipt unpushable."""
    rc, _log = _ended(box, log_body=SKIPPED_LOG)
    assert rc == 0
    argv = box.gate_argv()
    assert "--restamp-window" in argv, argv
    assert "--release-window" not in argv, argv


def test_323_THE_NOTICE_NAMES_THE_ENGINE_DECISION(box):
    log = box.archive / "323" / "n323.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    notice = box.archive / "323" / "n323.log.notice"
    log.write_text(SKIPPED_LOG)
    rc, _ = box("--end", "--unit", "n323", "--log", str(log),
                "--take-ref", "none", "--notice-file", str(notice),
                SERVICE_RESULT="success", EXIT_CODE="exited")
    assert rc == 0
    text = notice.read_text()
    assert "GREEN" in text, text
    assert "engine" in text and "skipped" in text, (
        "the wakeup does not say which engine decision the receipt took, so a "
        "reader cannot tell a skipped outage from a confirmed one:\n" + text)


def test_323_A_NUMERIC_ENGINE_FIELD_IS_STILL_READ(box):
    """The complement: gx10-1's receipts carry `engine=0` and `engine=6`, and a
    reader built for the new word must not stop reading the old number."""
    log = box.archive / "323" / "num323.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("######## DONE (mode=FULL four_gates=0 engine=6)\n")
    rc, _ = box("--end", "--unit", "num323", "--log", str(log),
                "--take-ref", "none", SERVICE_RESULT="success", EXIT_CODE="exited")
    assert rc == 0
    assert "ENGINE 6" in log.read_text(), log.read_text()



# ===================== 421: THE WINDOW'S CEILING IS THE WRAPPER'S DERIVATION
#
# 2026-11-09: this unit's ceiling (6407 s) and the wrapper's guard (5400 s) were
# two typed numbers and the guard was the smaller, so the restore fired under
# 414's running gates. `--ceiling window` takes the unit ceiling from
# `tools/window_budget.py` -- the same derivation as the guard -- and hands it to
# the unit as WR_ARM_CEILING_S; a typed number on a window run is refused. Each
# arm is seen to fail on origin/main 9f78818b, where `window` is not a number.


def _budget_unit_s(archive: Path) -> int:
    done = subprocess.run([sys.executable, "-B", str(REPO / "tools/window_budget.py"),
                           "--archive", str(archive)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
    return int(next(ln.split()[1] for ln in done.stdout.splitlines()
                    if ln.startswith("unit_s ")))


def test_421_A_WINDOW_RUN_WITH_A_TYPED_CEILING_IS_REFUSED_AND_ARMS_NOTHING(box):
    rc, out = box("--task", "99", "--unit", "g421", "--ceiling", "6407",
                  "--workdir", str(REPO), "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "derive")
    assert rc == 8, out
    assert "armed with --ceiling window, never a typed" in " ".join(out.split()), out
    assert box.argv() == "", "systemd-run was called for a refused arm"


def test_421_CEILING_WINDOW_IS_THE_BUDGETS_UNIT_CEILING_AND_IS_HANDED_TO_THE_UNIT(
        box, tmp_path: Path):
    archive = tmp_path / "bench-archive"
    rc, out = box("--task", "99", "--unit", "g421w", "--ceiling", "window",
                  "--workdir", str(REPO), "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "derive")
    assert rc == 0, out
    unit_s = _budget_unit_s(archive)
    argv = box.argv().splitlines()
    assert f"--property=RuntimeMaxSec={unit_s}" in argv, argv
    assert f"--setenv=WR_ARM_CEILING_S={unit_s}" in argv, argv
    assert f"ceiling derivation (421, --ceiling window): unit_s {unit_s}" in out, out


def test_421_THE_ENGINE_FREE_PHASE_KEEPS_A_DERIVED_OR_TYPED_CEILING(box, tmp_path):
    #: HOME=tmp (638t): with no derivation a typed number stands; one below a
    #: derivation is refused (the 638t arms).
    rc, out = box("--task", "99", "--unit", "g421f", "--ceiling", "9000",
                  "--workdir", str(REPO), "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "derive",
                  "--phase", "engine-free", HOME=str(tmp_path))
    assert rc == 0, out
    argv = box.argv().splitlines()
    assert "--property=RuntimeMaxSec=9000" in argv, argv
    assert not [a for a in argv if a.startswith("--setenv=WR_ARM_CEILING_S")], argv


def test_421_CEILING_WINDOW_ON_A_COMMAND_THAT_IS_NOT_A_WINDOW_RUN_IS_REFUSED(box):
    rc, out = box("--task", "99", "--unit", "g421x", "--ceiling", "window",
                  "--workdir", str(REPO), "--",
                  "tools/window_receipt.sh", "/tmp/w", "/tmp/o", "derive",
                  "--phase", "engine-free")
    assert rc == 8, out
    assert box.argv() == ""


def test_421_DERIVE_SKIPS_A_WINDOW_PHASE_RECEIPT(box, tmp_path: Path):
    """A window receipt is minutes long; three of them must not shrink the
    ceiling an engine-free or whole run is armed under."""
    archive = tmp_path / "bench-archive"
    for i, (start, end, phase) in enumerate([
            #: the NEWEST whole run is the SHORTEST, so a derivation that let the
            #: two window receipts into its newest three would read 5400 s, not 6600
            ("2026-11-10T08:00:00Z", "2026-11-10T09:30:00Z", None),
            ("2026-11-09T08:00:00Z", "2026-11-09T09:40:00Z", None),
            ("2026-11-08T08:00:00Z", "2026-11-08T09:50:00Z", None),
            ("2026-11-10T10:00:00Z", "2026-11-10T10:03:00Z", "window"),
            ("2026-11-10T11:00:00Z", "2026-11-10T11:03:00Z", "window")]):
        d = archive / f"t{i}" / "gates"
        d.mkdir(parents=True)
        (d / "receipt.txt").write_text(
            "mode: FULL\n" + (f"phase: {phase} -- planted\n" if phase else "")
            + f"RECEIPT start {start}\nRECEIPT end {end} sum-of-exits 0 over 1 gates: x 0\n")
    #: `_derive_ceiling` reads `$HOME/bench-archive`, so HOME is the tmp dir.
    #: the serial tail pinned to 0 (776b): this arm is about which receipts count
    rc, out = box("--timer-grid", "--ceiling", "derive", HOME=str(tmp_path), SERIAL_TAIL_S="0")
    assert rc == 0, out
    #: longest of the three whole runs is 110 min = 6600 s; 6600 * 1.25 = 8250 -> 8257
    assert "ceiling derivation: DERIVED 8257 longest 6600 over 3 FULL receipt(s)" in out, out


def _plant_776b(home):
    """776b's FULL on gx10-1 (b36a6db8): `--ceiling derive` gave 1527 s, so the
    longest of the three was 1216 s (1216 * 1.25 = 1520 -> 1527)."""
    for i, end in enumerate(("00:20:16", "00:19:00", "00:18:30")):
        _plant_engine_free_receipt(home, f"t/g{i}", f"2026-12-0{i + 1}T00:00:00Z",
                                   f"2026-12-0{i + 1}T{end}Z")


def test_776b_THE_DERIVED_CEILING_BUDGETS_THE_SERIAL_TAILS(tmp_path):
    """**KILLED AT 1527 s**: the test phase took 537 s and the clock-span arms plus
    their serial tails were still running at the ceiling. The tails are time no
    shard overlaps and no pre-776b receipt holds, so five tail runs (one for
    `make test`, one per clock arm, four at most) at the kept measured seconds are
    added to the longest before the 25%: (1216 + 5 x 64) * 1.25 = 1920 -> 1927."""
    _plant_776b(tmp_path)
    got = subprocess.run(
        ["bash", "-c",
         f'source <(sed -n "/^_derive_ceiling() {{/,/^}}$/p" {TOOL}); _derive_ceiling'],
        capture_output=True, text=True,
        env={**os.environ, "HOME": str(tmp_path), "SERIAL_TAIL_S": "63.7"})
    assert got.stdout.startswith("DERIVED 1927 longest 1216 over 3 "), got.stdout + got.stderr
    assert "serial tail +320 s (5 runs x 63.7 s)" in got.stdout, got.stdout


def test_776b_THE_TOOL_READS_THE_KEPT_TAIL_FIGURE(box, tmp_path: Path):
    """With no seam set, the figure is the kept timings file's `serial_tail_s`, the
    one `tools/test_shards.py --write-timings` refreshes, never a literal here."""
    import json
    kept = json.loads((REPO / "tools" / "test_shard_timings.json").read_text())
    tail_s = kept["serial_tail_s"]
    assert isinstance(tail_s, (int, float)) and tail_s > 0, kept.keys()
    _plant_776b(tmp_path)
    assert "SERIAL_TAIL_S" not in os.environ
    rc, out = box("--timer-grid", "--ceiling", "derive", HOME=str(tmp_path))
    assert rc == 0, out
    import math
    add = math.ceil(tail_s) * 5
    want = ((1216 + add) * 125 // 100 // 10) * 10 + 7
    assert f"ceiling derivation: DERIVED {want} longest 1216" in out, out
    assert f"serial tail +{add} s (5 runs x {tail_s:g} s)" in out, out


# --------------------------------------------------------------------------
# 638t: a refused gate no longer reads as success.
# --------------------------------------------------------------------------

def test_638t_A_UNIT_THAT_EXITED_NON_ZERO_IS_REPORTED_FAILED_AND_NEVER_DONE(box):
    """`window_receipt.sh` now ends with the gates' status (93 over a pre-filled
    base directory), so systemd hands `--end` `SERVICE_RESULT=exit-code`,
    `EXIT_CODE=exited`, `EXIT_STATUS=93`. That run reached its own end and was
    NOT killed, so it is neither DONE nor a lost measurement: it is FAILED, and
    `--status` says so with a non-zero exit and the result systemd gave."""
    log = box.archive / "639" / "gates-x.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("######## DONE (mode=FULL phase=engine-free guard=nas ceiling=nas "
                   "four_gates=93 engine=na)\n"
                   "######## REFUSED (four_gates=93: the output directory already "
                   "holds a previous run's files) -- this unit ends exit 93\n")
    notice = log.parent / "gates-x.notice"
    rc, _ = box("--end", "--unit", "gates-x", "--log", str(log), "--take-ref", "none",
                "--notice-file", str(notice),
                SERVICE_RESULT="exit-code", EXIT_CODE="exited", EXIT_STATUS="93")
    assert rc == 0
    text = log.read_text()
    assert "ARM_WATCHER FAILED unit=gates-x result=exit-code exit=exited status=93" in text, text
    assert "ARM_WATCHER DONE" not in text, text
    assert "result=success" not in text, text
    rc, out = box("--status", "--unit", "gates-x", "--log", str(log), state="inactive")
    assert rc != 0, out
    assert "ARM_WATCHER FAILED" in out and "result=exit-code" in out and "status=93" in out, out
    assert "success" not in out, out
    n = notice.read_text()
    assert "verdict=FAILED green=NOT GREEN" in n, n
    assert "exited 93" in n, n


def _three_hour_receipts(home: Path) -> int:
    """Three FULL receipts of one hour each: the derivation is 25% over the hour plus
    the kept serial-tail budget (776b).
    The stamps are relative (only their differences are read), so no date is typed."""
    import datetime as _dt
    base = _dt.datetime.now(_dt.UTC).replace(microsecond=0)
    for i in range(3):
        start = base - _dt.timedelta(days=i + 1)
        _plant_full_receipt(home, f"t{i}", f"g{i}",
                            start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            (start + _dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    #: with the kept tail figure, as the whole tool derives it (776b)
    got = _derive(home, _kept_tail_s())
    assert got.stdout.startswith("DERIVED "), got.stdout
    return int(got.stdout.split()[1])


ENGINE_FREE = ("tools/window_receipt.sh", "/tmp/w", "/tmp/o", "derive", "--phase", "engine-free")


def test_638t_A_GATES_RUN_WITH_A_CEILING_BELOW_THE_DERIVED_ONE_IS_REFUSED(box, tmp_path):
    """The operator's dodge: the grid refused `derive` over a timer, and a typed
    number under the derivation was passed to fit in front of it; the run was
    killed short of its end. A ceiling is the derived one."""
    derived = _three_hour_receipts(tmp_path)
    rc, out = box("--task", "99", "--unit", "c638", "--ceiling", str(derived - 600),
                  "--workdir", str(REPO), "--", *ENGINE_FREE, HOME=str(tmp_path))
    assert rc == 8, out
    assert f"BELOW the derived ceiling {derived}s" in out, out
    assert "start after that timer" in " ".join(out.split()), out
    assert box.argv() == "", "a refused arm armed something"
    #: and four_gates.sh armed directly gets the same rule
    rc, out = box("--task", "99", "--unit", "c638g", "--ceiling", str(derived - 600), "--",
                  "bash", "tools/four_gates.sh", "/tmp/out", HOME=str(tmp_path))
    assert rc == 8, out


def test_638t_THE_DERIVED_CEILING_OR_LONGER_IS_TAKEN_AND_OTHER_JOBS_ARE_UNTOUCHED(box, tmp_path):
    derived = _three_hour_receipts(tmp_path)
    rc, out = box("--task", "99", "--unit", "c638d", "--ceiling", "derive",
                  "--workdir", str(REPO), "--", *ENGINE_FREE, HOME=str(tmp_path))
    assert rc == 0, out
    assert f"--property=RuntimeMaxSec={derived}" in box.argv().splitlines()
    rc, out = box("--task", "99", "--unit", "c638l", "--ceiling", str(derived + 100),
                  "--workdir", str(REPO), "--", *ENGINE_FREE, HOME=str(tmp_path))
    assert rc == 0, out
    #: a job that is not a gates run is not bounded by the gates' derivation
    rc, out = box("--task", "99", "--unit", "c638e", "--ceiling", "30", "--",
                  "/bin/echo", "x", HOME=str(tmp_path))
    assert rc == 0, out


def test_638t_THE_TIMER_REFUSAL_SAYS_START_AFTER_IT_AND_NEVER_TO_SHORTEN(box, gate_now):
    """The collision refusal used to offer "shorten the ceiling below its next
    elapse" -- the advice that produced the short kill."""
    box.add_timer("hexapod-logrotate.timer", manager="user",
                  FragmentPath="/home/ryan/.config/systemd/user/hexapod-logrotate.timer",
                  NextElapseUSecRealtime=_systemd_stamp(gate_now() + 300))
    rc, out = box("--task", "99", "--unit", "t638", "--ceiling", "5100",
                  "--", "/bin/echo", "x")
    assert rc == 9, out
    flat = " ".join(out.split())
    assert "shorten the ceiling below" not in flat, out
    assert "Start after that timer has elapsed" in flat, out
    assert "Never shorten the ceiling" in flat, out

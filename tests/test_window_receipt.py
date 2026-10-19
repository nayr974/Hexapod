"""`tools/window_receipt.sh`: the wrapper that stops Tier A, and its restart guard.

**EVERY ARM HERE STUBS `docker` AND `systemd-run` ON `PATH`, AND THE ASSERTION IS
THAT THE STUB WAS CALLED.** This is not a style choice. The subject of this file
runs `docker stop -t 30 qwen38-flash` against the robot's live inference engine
and arms a `systemd-run --user` timer to start it again; a test that lets either
reach the real binary takes the robot off the air. On 2026-10-14 brief 180's
first end-to-end arm pointed the real `four_gates.sh` at the real tree and
launched the whole pytest suite from inside the suite, twice. So:

* `PATH` is REPLACED, not prepended to: the stub directory is the ONLY directory
  on it, and every other program the script needs is symlinked into that same
  directory by name. There is therefore no `docker` on `PATH` but the stub, and
  the fixture asserts that before a single arm runs (`_assert_stubs_first`).
* The one absolute path to a real binary in the subject -- `/usr/bin/docker
  start qwen38-flash`, the armed unit's own command -- is an ARGV WORD handed to
  the STUBBED `systemd-run` and is never executed. That argv is the 62-hour
  shape's whole assertion: the caller dies between the stop and the gates, and
  what restarts the engine is the command line the stub recorded.
* Refusal arms assert THE EFFECT DID NOT HAPPEN (`docker stop` is absent from the
  recorded calls), never merely that something exited non-zero. A guard arm that
  asserts the raise and not the state is green under a subject that cannot fail.

Written for brief 235, which tracked this file after its whole life in
`~/bench-archive`: on origin zero times, 419 lines, five dated `.bak` copies,
and -- the `box_census.sh` shape -- NO CALLER, with five of five receipts over
three days going straight to `four_gates.sh` instead.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools/window_receipt.sh"

#: Programs the subject and the stubs actually need, symlinked into the stub
#: directory by name so `PATH` can be exactly one directory. A name that does
#: not resolve FAILS THE FIXTURE rather than quietly changing what the subject
#: does: a stub set with a hole in it reads as a finding about the script.
PASSTHROUGH = (
    "bash", "sh", "env", "git", "python3", "date", "sed", "awk", "grep", "cut",
    "tr", "head", "tail", "sort", "wc", "stat", "seq", "sleep", "mkdir",
    "dirname", "basename", "rm", "cat", "ls", "printf", "echo", "uname",
)

#: Every stub appends ONE ORDERED LINE per invocation to a single shared file, so
#: ORDER is readable: "the guard is armed BEFORE the stop" is an assertion about
#: two indices in this list and nothing else records it.
_REC = r'''{ printf '%s' "PROGNAME"; printf ' %s' "$@"; printf '\n'; } >> "$WR_CALLS"'''

DOCKER_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "docker") + r'''
case "${1:-}" in
  inspect)
    case "$*" in
      *State.Status*)   if [ -f "$WR_STATE/stopped" ]; then echo exited; else echo running; fi ;;
      *State.StartedAt*) printf '%s\n' "$WR_STARTED_AT" ;;
      *) printf '\n' ;;
    esac ;;
  stop)  : > "$WR_STATE/stopped" ;;
  start) rm -f "$WR_STATE/stopped" ;;
  logs)  printf '%s INFO:     Application startup complete.\n' "$WR_SERVE_AT" ;;
esac
exit 0
'''

#: `systemd-run` NEVER arms anything here. It records what it was ASKED for,
#: which is the only thing the 62-hour guard's correctness lives in.
SYSTEMD_RUN_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "systemd-run") + r'''
exit 0
'''

#: `list-timers` is how `arm_guard` VERIFIES the arm -- by reading, not by
#: trusting an exit. `WR_GUARD_ARMS=0` makes it print nothing, which is the
#: arm-failed direction and the only way to drive the refused stop.
SYSTEMCTL_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "systemctl") + r'''
case "$*" in
  *list-timers*)
    if [ "${WR_GUARD_ARMS:-1}" = 1 ]; then
      printf 'NEXT                        LEFT      LAST PASSED UNIT\n'
      printf 'Mon 2026-10-19 15:05:00 UTC 1h 5min   n/a  n/a    hexapod-tier-a-restore.timer\n'
    fi ;;
esac
exit 0
'''

CURL_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "curl") + r'''
if [ -f "$WR_STATE/stopped" ]; then printf '000'; else printf '200'; fi
'''

#: The classifier, asked exactly as the subject asks the real one. rc 0 LIGHT,
#: rc 1 FULL, anything else "could not answer" -> FULL.
MODE_STUB = r'''#!/usr/bin/env python3
import os, sys
print("mode: " + os.environ.get("WR_MODE", "FULL"))
print("reason: stubbed by tests/test_window_receipt.py")
sys.exit(int(os.environ.get("WR_MODE_RC", "1")))
'''

#: `four_gates.sh`, whose own MODE is COMPUTED SEPARATELY from the wrapper's.
#: That independence is why `WR_RECEIPT_MODE` exists: the receipt header is a
#: witness DOWNSTREAM of the gates' own decision, so the disagreement arm can
#: drive both sides rather than asserting an agreement nothing enforces.
GATES_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "four_gates.sh") + r'''
d="${!#}"
mkdir -p "$d"
{
  printf 'mode: %s\n' "${WR_RECEIPT_MODE:-${WR_MODE:-FULL}}"
  printf 'reason: stubbed gates\n'
  printf 'TREE 0000000000000000000000000000000000000000\n'
  printf 'HEAD 0000000000000000000000000000000000000000\n'
  printf 'GATE lint rc=0\nGATE test rc=0\nGATE test-orders rc=0\nGATE test-clock rc=0\n'
  printf 'sum-of-exits 0\n'
  printf 'dirty-lines 0\n'
  printf '%s\n' "padding so the 800-byte green-path floor is met: $(seq 1 120 | tr '\n' ' ')"
} > "$d/receipt.txt"
exit "${WR_GATES_RC:-0}"
'''

COST_STUB = r'''#!/usr/bin/env python3
import sys
print("stubbed window cost: 0 of his turns (all-time control: 41)")
sys.exit(0)
'''


def _assert_stubs_first(bindir: Path, path: str) -> None:
    """The guarantee, asserted rather than assumed, before any arm runs.

    `shutil.which` under the exact `PATH` the subject will get. A prepended stub
    directory would make this pass while the real binary stayed one `PATH` entry
    away; the directory is the WHOLE `PATH`, so there is no second entry.
    """
    assert path == str(bindir), f"PATH must be exactly the stub dir, got {path}"
    for prog in ("docker", "systemd-run", "systemctl", "curl"):
        found = shutil.which(prog, path=path)
        assert found == str(bindir / prog), (
            f"{prog} on the subject's PATH is {found}, not the stub at "
            f"{bindir / prog} -- REFUSING to run a test that could reach the "
            f"real engine")
    #: and the real one is NOT reachable under this PATH by name at all
    assert shutil.which("docker", path=path) != "/usr/bin/docker"


@pytest.fixture
def box(tmp_path: Path):
    """A stub `PATH`, a fake worktree, and a runner returning (rc, out)."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("docker", DOCKER_STUB), ("systemd-run", SYSTEMD_RUN_STUB),
                       ("systemctl", SYSTEMCTL_STUB), ("curl", CURL_STUB)):
        f = bindir / name
        f.write_text(body)
        f.chmod(0o755)
    for name in PASSTHROUGH:
        real = shutil.which(name)
        assert real, f"{name} is not on this box's PATH; the stub set has a hole"
        (bindir / name).symlink_to(real)

    #: A REAL (tiny) git repo, because the subject derives the main checkout from
    #: `git rev-parse --git-common-dir` and a stubbed `git` would be a test of the
    #: stub. `UV_PROJECT_ENVIRONMENT` is set explicitly in every arm, so the
    #: derivation's live-venv fallback is never even named here.
    w = tmp_path / "worktree"
    (w / "tools").mkdir(parents=True)
    gates = w / "tools/four_gates.sh"
    gates.write_text(GATES_STUB)
    gates.chmod(0o755)
    cost = w / "tools/window_cost.py"
    cost.write_text(COST_STUB)
    cost.chmod(0o755)
    env0 = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null"}
    subprocess.run(["git", "init", "-q", "-b", "main", str(w)], check=True, env=env0)
    subprocess.run(["git", "-C", str(w), "add", "-A"], check=True, env=env0)
    subprocess.run(["git", "-C", str(w), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "stub tree"], check=True, env=env0)

    mode_tool = tmp_path / "receipt_mode_stub.py"
    mode_tool.write_text(MODE_STUB)
    out = tmp_path / "out"
    calls = tmp_path / "calls.log"
    state = tmp_path / "state"
    state.mkdir()
    fake_venv = tmp_path / "fake-venv"
    (fake_venv / "bin").mkdir(parents=True)

    path = str(bindir)
    _assert_stubs_first(bindir, path)

    def call(*args: str, tool: Path | None = None,
             guard_min: str | None = "70", **env_extra: str):
        #: `guard_min=None` OMITS the argument, which is the only way an arm
        #: can reach the script's DEFAULT. Every other arm passes 70
        #: explicitly and so pins the CALLER's ceiling, not the default --
        #: which is why raising the default from 70 to 90 was invisible to
        #: all 19 of them and needed an arm of its own (results 237 s9).
        env = {
            "PATH": path,
            "HOME": str(tmp_path),
            "WR_CALLS": str(calls),
            "WR_STATE": str(state),
            "WR_STARTED_AT": "2026-10-19T12:00:00.000000000Z",
            "WR_SERVE_AT": "2026-10-19T12:00:07.000000000Z",
            "FOUR_GATES_MODE_TOOL": str(mode_tool),
            "UV_PROJECT_ENVIRONMENT": str(fake_venv),
            "HEXAPOD_STORE": str(tmp_path / "nonexistent-store.db"),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null",
            **env_extra,
        }
        argv = [str(tool or TOOL), str(w), str(out)]
        if guard_min is not None:
            argv.append(guard_min)
        p = subprocess.run([*argv, *args],
                           capture_output=True, text=True, env=env)
        return p.returncode, p.stdout + p.stderr

    call.worktree = w            # type: ignore[attr-defined]
    call.out = out               # type: ignore[attr-defined]
    call.calls_path = calls      # type: ignore[attr-defined]
    #: **THE DENOMINATOR IS PRINTED BY EVERY READER.** A `grep -c` over a file
    #: that does not exist returns 0, and a refusal arm asserting "no docker
    #: stop" would pass on a run that never started.
    call.calls = lambda: (calls.read_text().splitlines() if calls.exists() else [])  # type: ignore[attr-defined]
    return call


def _calls(lines: list[str], prefix: str) -> list[int]:
    """Indices of recorded calls whose PROGRAM AND VERB are `prefix`.

    **ANCHORED ON THE START OF THE RECORDED LINE, and this is the correction that
    cost two arms.** A substring reader looking for `docker start qwen38-flash`
    ALSO matches the `systemd-run` line, because the armed unit's command line IS
    `/usr/bin/docker start qwen38-flash` -- so the first version read the ARM as
    the restart and compared the wrong two indices. Each stub writes its own
    program name as the first word, so the prefix is the discriminator the
    substring was pretending to be.
    """
    return [i for i, ln in enumerate(lines) if ln.startswith(prefix)]


def _one(lines: list[str], prefix: str) -> int:
    hits = _calls(lines, prefix)
    assert len(hits) == 1, (
        f"expected exactly one {prefix!r} call, got {len(hits)}; the "
        f"{len(lines)} recorded calls were:\n" + "\n".join(lines))
    return hits[0]


def _guard_timer_stops(lines: list[str]) -> list[int]:
    """Every `systemctl --user stop hexapod-tier-a-restore.timer`, in order.

    There are deliberately TWO on a clean FULL path and they mean different
    things: `arm_guard` clears a stale timer BEFORE arming, and `disarm_guard`
    cancels the live one AFTER a confirmed-up finish. A reader that takes the
    first for the second concludes the guard was cancelled before the engine
    came back -- which is what this file's first draft concluded.
    """
    return [i for i, ln in enumerate(lines)
            if ln.startswith("systemctl ") and "stop hexapod-tier-a-restore.timer" in ln]


def _flat(text: str) -> str:
    """Output with newlines and runs of spaces collapsed, for WRAPPED sentences.

    The subject's refusals are printed as several `echo` lines, so a sentence it
    really does say can be absent as a contiguous substring: this file asserted
    `"NOTHING HAS BEEN ARMED, STOPPED OR CREATED"` against output that wrapped it
    after `OR`, and failed on a claim that was true. Used only where the asserted
    sentence spans a line break in the subject.
    """
    return " ".join(text.split())


def test_THE_SCRIPT_PARSES():
    assert subprocess.run(["bash", "-n", str(TOOL)]).returncode == 0


def test_THE_WRAPPER_IS_TRACKED_AND_EXECUTABLE():
    """**The whole of brief 235's fault in one arm.**

    This file was on origin ZERO times and never had been, for its whole life,
    while CLAUDE.md cited `window_receipt.sh:78` as though a reader could open
    it. A gate that lives only on one box's disk is not a gate.
    """
    assert TOOL.is_file(), f"{TOOL} is missing"
    assert os.access(TOOL, os.X_OK), f"{TOOL} is not executable"
    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "tools/window_receipt.sh"],
        cwd=REPO, capture_output=True, text=True)
    assert tracked.returncode == 0, "tools/window_receipt.sh is not tracked"


def test_NO_REPOS_SPELLING_SURVIVES_IN_ANY_EXECUTABLE_LINE():
    """The repo root is derived; the literal `~/Repos` spelling is gone.

    COMMENT lines are excluded and the exclusion is deliberate: two comments
    still quote the literal that was removed, because naming what was wrong is
    the record. The claim is about lines that RUN. The matched lines are printed
    in the failure, so a grep wider than its subject is visible rather than
    counted.
    """
    offenders = [
        f"{n}: {ln}" for n, ln in enumerate(TOOL.read_text().splitlines(), 1)
        if "Repos/Hexapod" in ln and not ln.lstrip().startswith("#")
    ]
    assert offenders == [], "executable lines still spell the repo root:\n" + "\n".join(offenders)


def test_THE_ARM_AND_THE_STOP_LIVE_IN_THE_SAME_IF():
    """**A property of the source, because it is the 62-hour outage's mechanism.**

    The guard exists only because the engine is stopped. If the arm could sit
    behind a condition of its own, a future FULL run could lose it while still
    stopping the engine -- which is a 62-hour outage, not a style complaint. So
    the arm is bound to the SAME `if` as the stop, with the arm FIRST, and this
    arm reads the text to say so: no `fi`, no `else`, and no other `if` may come
    between them.
    """
    lines = TOOL.read_text().splitlines()
    code = [(n, ln) for n, ln in enumerate(lines, 1) if not ln.lstrip().startswith("#")]
    #: **`arm_guard` IS A SUBSTRING OF `disarm_guard`.** The first version of this
    #: arm matched `"arm_guard ||"` and found TWO call sites -- line 376's real arm
    #: and line 445's `disarm_guard ||` on the recovery path -- then failed its own
    #: `len(...) == 1`. A pattern wider than its subject counted a pool and called
    #: it a population; the failure printed both line numbers, which is the only
    #: reason it was legible. Anchored on the stripped line's START.
    arm = [n for n, ln in code if ln.strip().startswith("arm_guard ")]
    stop = [n for n, ln in code if "docker stop -t 30" in ln]
    assert len(arm) == 1, f"expected exactly one arming call site, got {arm}"
    assert len(stop) == 1, f"expected exactly one engine stop, got {stop}"
    assert arm[0] < stop[0], (
        f"the guard is armed at line {arm[0]} and the engine stopped at "
        f"{stop[0]}: the arm must come FIRST")
    between = [ln.strip() for n, ln in code if arm[0] < n < stop[0]]
    for word in ("fi", "else", "elif"):
        assert not any(b == word or b.startswith(word + " ") for b in between), (
            f"{word!r} stands between the arm and the stop, so they are no longer "
            f"one condition:\n" + "\n".join(between))
    assert not any(b.startswith("if ") for b in between), (
        "a second `if` stands between the arm and the stop:\n" + "\n".join(between))


def test_FULL_ARMS_THE_GUARD_BEFORE_IT_STOPS_THE_ENGINE(box):
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    assert lines, "no stub was called at all"
    arm = _one(lines, "systemd-run ")
    assert "--on-active=70min" in lines[arm], lines[arm]
    stop = _one(lines, "docker stop ")
    assert arm < stop, (
        f"the guard was armed at call {arm} and the engine stopped at {stop}; "
        f"the arm must precede the stop:\n" + "\n".join(lines))
    assert "GUARD ARMED" in out and "TIER A OUTAGE START" in out


def test_THE_ARMED_UNITS_COMMAND_LINE_IS_THE_62_HOUR_SHAPE(box):
    """**What restarts the engine when the caller dies mid-window.**

    On 2026-10-10 the session ended between the stop and the gates and Tier A
    stayed down 62 HOURS. `restart=unless-stopped` cannot help: an explicit
    `docker stop` marks the container stopped and the policy honours that.

    The record is the ARGV THE STUB RECORDED, not a unit's state: a transient
    unit's `ExecMainStartTimestamp` stays EMPTY after a successful run and its
    `Result=success` is the DEFAULT on a unit that never executed, so
    `systemctl show` cannot witness this and an assertion built on it would be
    green over an unarmed guard.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    armed = next(ln for ln in lines if ln.startswith("systemd-run "))
    assert "--user" in armed, armed
    assert "--on-active=70min" in armed, f"the guard must fire at the caller's own ceiling: {armed}"
    assert "--unit=hexapod-tier-a-restore" in armed, armed
    assert "--timer-property=AccuracySec=1s" in armed, armed
    assert "/usr/bin/docker start qwen38-flash" in armed, (
        "the armed unit's command line IS the guard: if this is not a `docker "
        f"start`, nothing restores the engine when this script dies -- {armed}")


def test_THE_STOP_IS_REFUSED_WHEN_THE_GUARD_DID_NOT_ARM(box):
    """**The refusal asserts THE EFFECT DID NOT HAPPEN.**

    `arm_guard` verifies by READING `list-timers`, not by trusting
    `systemd-run`'s exit -- so this arm drives a `systemd-run` that exits 0 and
    a timer list that is EMPTY, which is exactly the shape where an exit-trusting
    guard would have stopped the engine with nothing to restore it.

    Asserting the exit code alone would pass under a subject that refuses for
    the wrong reason, or one that refuses AFTER stopping. The load-bearing
    assertion is the absence of `docker stop` from the recorded calls, read
    against a printed denominator.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_GUARD_ARMS="0")
    assert rc == 70, out
    assert "GUARD FAILED TO ARM -- REFUSING TO STOP THE ENGINE" in out
    lines = box.calls()
    assert lines, "no stub was called at all, so this arm measured nothing"
    stops = [ln for ln in lines if ln.startswith("docker stop")]
    assert stops == [], (
        f"THE ENGINE WAS STOPPED WITH NO GUARD ARMED. {len(lines)} calls "
        f"recorded:\n" + "\n".join(lines))
    assert not any(ln.startswith("four_gates.sh") for ln in lines), (
        "the gates ran past a refused stop")


def test_FULL_CALLS_FOUR_GATES_WITH_THE_ENGINE_OUTAGE_AND_THE_OUTPUT_DIR_LAST(box):
    """The grid flags reach the receipt HEADER, which is 180's whole landing.

    `window_receipt.sh:78` called the gates with NO grid arguments, so no
    receipt on this box carried a grid verdict from 180's landing until
    gates188 -- the grid consulted by hand beside the artefact, a record kept in
    an operator's message. The output directory must stay LAST: `four_gates.sh`
    reads it positionally after the flag loop.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    gates = next(ln for ln in box.calls() if ln.startswith("four_gates.sh "))
    argv = gates.split()[1:]
    assert "--engine-outage" in argv and argv[argv.index("--engine-outage") + 1] == "tier-a", argv
    assert "--window-minutes" in argv, (
        "an outage with no --window-minutes is refused by the gates (exit 2, "
        f"before gate 1, with the engine already down): {argv}")
    assert argv[-1] == str(box.out / "gates"), argv


def test_A_CLEAN_FINISH_STARTS_THE_ENGINE_AND_ONLY_THEN_DISARMS(box):
    """The guard is cancelled only on a CONFIRMED-up finish, and in that order."""
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    start = _one(lines, "docker start ")
    #: A CLOSED COUNT WITH ITS DENOMINATOR, not "the one that matched": two
    #: `stop ...timer` calls belong on this path and they mean opposite things.
    stops = _guard_timer_stops(lines)
    assert len(stops) == 2, (
        f"expected exactly two guard-timer stops on a clean FULL path (the "
        f"pre-arm clear and the disarm), got {len(stops)} of {len(lines)} "
        f"calls:\n" + "\n".join(lines))
    assert stops[0] < _one(lines, "systemd-run "), (
        "the first guard-timer stop is `arm_guard`'s pre-arm clear and must "
        "precede the arm:\n" + "\n".join(lines))
    assert start < stops[-1], (
        f"the guard was disarmed (call {stops[-1]}) before the engine was "
        f"started (call {start}):\n" + "\n".join(lines))
    assert "serve line is NEWER than this start -- up" in out
    assert "guard disarmed (clean finish)" in out
    assert "TIER A OUTAGE END (start_engine rc=0)" in out


def test_AN_UNCONFIRMED_FINISH_LEAVES_THE_GUARD_ARMED(box):
    """A 200 over a STALE startup line is not "up", and the timer stays.

    `docker logs` spans every start this container has ever had, so a COUNT of
    the serve line reads as up on a stale one. Driven with a serve line OLDER
    than this start, which is the shape where taking the `docker start` as the
    window's end published 15 minutes against a robot-facing 26.7.

    The assertion is again the EFFECT: no `stop ...restore.timer` call exists
    after the start. "It printed the warning" would be green over a subject that
    printed the warning and disarmed anyway.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_SERVE_AT="2026-10-19T11:00:00.000000000Z")
    assert "SERVE LINE IS STALE" in out, out
    assert "GUARD LEFT ARMED on purpose: the engine is not confirmed up" in out
    lines = box.calls()
    start = _one(lines, "docker start ")
    after = [lines[i] for i in _guard_timer_stops(lines) if i > start]
    assert after == [], (
        "the guard was disarmed on a finish that never confirmed the engine "
        f"up; {len(lines)} calls recorded:\n" + "\n".join(lines))
    assert "WINDOW COST" in out and "THIS WINDOW IS STILL OPEN" in out


def test_LIGHT_STOPS_NOTHING_AND_ARMS_NOTHING(box):
    """RYAN-DECISIONS 76: whether Tier A stops is a function of the SPAN.

    A LIGHT span runs lint and one test. There is no replay arm, so there is no
    GPU collision, so there is nothing to stop -- and ~58 minutes not paid.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    lines = box.calls()
    assert lines, "no stub was called at all"
    assert [ln for ln in lines if ln.startswith("four_gates.sh")], \
        "the gates never ran, so this arm proves nothing about LIGHT"
    assert [ln for ln in lines if ln.startswith("docker stop")] == [], "\n".join(lines)
    assert [ln for ln in lines if ln.startswith("systemd-run")] == [], "\n".join(lines)
    assert "NO TIER A OUTAGE" in out
    assert "cost: NO OUTAGE TAKEN" in out
    assert "NOT ZERO -- not" in out, "a LIGHT receipt must report an ABSENT window, not a zero one"


def test_LIGHT_DOES_NOT_DISARM_A_GUARD_LEFT_ARMED_BY_A_PREVIOUS_FULL_RUN(box):
    """**The fault the guard exists to prevent, in the other direction.**

    If a previous FULL receipt died and left its timer armed, that timer is the
    only thing standing between this box and a dead engine. A LIGHT run that
    cancelled a window it knows nothing about would be the 62-hour outage
    arriving by way of the fix. LIGHT touches the guard in NEITHER direction.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    lines = box.calls()
    assert lines, "no stub was called at all"
    touched = [ln for ln in lines if "hexapod-tier-a-restore" in ln]
    assert touched == [], (
        "a LIGHT run touched the restore guard; a previous FULL run's armed "
        "timer is not this run's to cancel:\n" + "\n".join(touched))
    assert "guard is neither disarmed nor touched" in out


def test_LIGHT_DROPS_THE_ENGINE_OUTAGE_FLAG_AND_PRINTS_THE_DROP(box):
    """`four_gates.sh` REFUSES `--engine-outage` under LIGHT, exit 2 before gate 1.

    This wrapper passed the flag UNCONDITIONALLY until 193 step 6, so the first
    LIGHT span would have armed the guard, stopped the engine, been refused at
    argv parsing and published nothing: an outage paid for zero gates. The drop
    is PRINTED, because a wrapper that quietly rewrites its caller's argv is its
    own fault family.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    gates = next(ln for ln in box.calls() if ln.startswith("four_gates.sh "))
    assert "--engine-outage" not in gates, gates
    assert "--window-minutes 70" in gates, "only the outage flag is dropped"
    assert "LIGHT: dropped --engine-outage tier-a" in out


def test_AN_EQUALS_FORM_OUTAGE_IS_LEFT_ALONE_FOR_THE_GATES_OWN_REFUSAL(box):
    """`--engine-outage=tier-a` is deliberately NOT filtered.

    It is not a form the gates' parser accepts, so their own "unknown flag"
    refusal is the right speaker. Swallowing it here would turn a usage error
    into an invented clean run.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage=tier-a",
                  WR_MODE="LIGHT", WR_MODE_RC="0")
    gates = next(ln for ln in box.calls() if ln.startswith("four_gates.sh "))
    assert "--engine-outage=tier-a" in gates, gates


def test_A_MODE_DISAGREEMENT_BETWEEN_THE_TWO_READERS_IS_PRINTED(box):
    """**Both sides are driven, because the agreement is not enforced anywhere.**

    This script and `four_gates.sh` each ask `receipt_mode.py` ONCE, from their
    own process. A tree that changes between the two calls makes them disagree,
    and the shape of that disagreement is an engine stopped for a receipt that
    then ran two gates, or a replay arm run against a live engine -- neither of
    which leaves any other trace. The receipt header is a witness because it is
    downstream of THEIR decision; printing `$MODE` twice would not be.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_RECEIPT_MODE="LIGHT")
    assert rc == 0, out
    assert "*** MODE DISAGREEMENT" in out
    assert "this wrapper decided 'FULL'" in out
    assert "the receipt header says 'LIGHT'" in out
    #: and the agreeing direction, so the arm is not green under a subject that
    #: prints the warning unconditionally
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert "MODE DISAGREEMENT" not in out
    assert "mode agrees: this wrapper and the receipt header both say FULL" in out


def test_A_CLASSIFIER_THAT_CANNOT_ANSWER_GETS_FULL_WITH_THE_REASON_NAMED(box):
    """rc 2 is "dirty" or "I could not read the span", and it fails CLOSED.

    A missing tool lands here too -- `python3` exits 2 on a file it cannot open
    -- which is why a worktree older than 193 takes FULL rather than the cheap
    mode by accident. Failing to FULL costs ~58 minutes; failing to LIGHT costs
    a green that covered less than it looked like.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="REFUSED", WR_MODE_RC="2")
    assert rc == 0, out
    assert "######## MODE FULL  (classifier rc=2" in out
    assert "the classifier exited 2 (it could not answer), so this receipt takes FULL" in out
    assert [ln for ln in box.calls() if ln.startswith("docker stop")], \
        "an unreadable span must take the EXPENSIVE mode"


def test_FORCE_WINDOW_IS_REFUSED_BEFORE_ANYTHING_IS_ARMED_OR_STOPPED(box):
    """189 removed the gates' exit-95 hold, so there is nothing left to force.

    The day the flag comes out of `four_gates.sh` altogether, a caller who still
    types it dies at argv parsing WITH THE ENGINE ALREADY DOWN, over an empty
    output directory that `is-active` reads as `inactive` -- indistinguishable
    from "still starting". So it is refused before the arm, and the assertion is
    that nothing was armed or stopped, against a printed denominator.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  "--force-window", "because", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 2, out
    assert "NOTHING HAS BEEN ARMED OR STOPPED" in out
    lines = box.calls()
    assert lines == [], (
        f"{len(lines)} stub calls were recorded by a run that must refuse "
        f"before it touches anything:\n" + "\n".join(lines))


def test_A_STRAY_COPY_OUTSIDE_ANY_CHECKOUT_REFUSES_TO_RUN(box, tmp_path: Path):
    """**The derivation's own blind spot, named and turned into the guard.**

    For this file's whole life it ran from `~/bench-archive`, OUTSIDE any
    checkout -- where `$HERE/..` is `$HOME` and a repo-root-from-own-location
    clause can NEVER resolve. A cwd fallback would have done all the work and
    would have been wrong exactly when it mattered. The arm drives a copy placed
    outside every checkout and asserts the REFUSAL, plus the effect: nothing
    armed, nothing stopped.
    """
    stray_dir = tmp_path / "bench-archive-like"
    stray_dir.mkdir()
    stray = stray_dir / "window_receipt.sh"
    shutil.copy2(TOOL, stray)
    #: the arm's own premise, asserted rather than assumed: this really is
    #: outside any work tree, or the refusal below would be about something else
    inside = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"],
                            cwd=stray_dir, capture_output=True, text=True,
                            env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
                                 "GIT_CEILING_DIRECTORIES": str(tmp_path)})
    assert inside.returncode != 0, (
        f"{stray_dir} is inside a git work tree, so this arm is not driving the "
        f"stray-copy case at all: {inside.stdout}{inside.stderr}")

    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  tool=stray, WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 91, out
    assert "is not inside a checkout that holds tools/four_gates.sh" in out
    #: `_flat` because the subject wraps this sentence after `OR`: the first
    #: version of this arm asserted a contiguous substring of a sentence the
    #: subject prints across two `echo` lines, and failed on a true claim.
    assert "NOTHING HAS BEEN ARMED, STOPPED OR CREATED" in _flat(out)
    assert box.calls() == [], "a stray copy touched something:\n" + "\n".join(box.calls())
    assert not box.out.exists(), f"a stray copy created {box.out}"


def test_THE_PATHS_BLOCK_PRINTS_ITS_DERIVATION_AND_WHAT_IT_CANNOT_RESOLVE(box):
    """Mark every figure with its provenance: the receipt says where each came from."""
    rc, out = box("--window-minutes", "70", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    assert f"this script's tree {REPO}" in out
    assert f"worktree under receipt {box.worktree}" in out
    assert "a DIFFERENT tree from this script's" in out
    assert "UV_PROJECT_ENVIRONMENT=" in out
    assert "from the caller's environment" in out
    assert "not derivable from the repo root" in out


def test_AN_OMITTED_GUARD_CEILING_REFUSES_INSTEAD_OF_EATING_A_GRID_FLAG(box):
    """Omit the third positional and the script REFUSES, arming and stopping nothing.

    **THIS IS THE DEFECT THE DEFAULT-PINNING ARM FOUND.** `GUARD_MIN="${3:-90}"`
    defaults only when there is no third argument at all, and the documented
    invocation always has grid flags after it -- so omitting the ceiling makes
    `$3` the first flag and the guard armed as
    `--on-active=--window-minutesmin`, which systemd cannot parse. The window
    would then have run with NO usable restore timer while the log said GUARD
    ARMED: the 62-hour fault wearing an armed guard's clothes.

    The assertion is on the EFFECT, not the raise: nothing armed, nothing
    stopped, read against a printed denominator.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  guard_min=None, WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 92, f"expected the guard-ceiling refusal, got {rc}: {out}"
    assert "guard minutes must be a whole number" in out, out
    lines = box.calls()
    assert _calls(lines, "systemd-run") == [], f"armed something: {lines}"
    assert _calls(lines, "docker stop") == [], f"STOPPED THE ENGINE: {lines}"
    assert len(lines) == 0, f"{len(lines)} call(s) recorded, expected 0: {lines}"


def test_THE_GUARD_CEILING_IS_THE_ONE_THE_CALLER_PASSES_AND_90_IS_THE_DEFAULT(box):
    """90 is the default, and an explicit ceiling still wins.

    70 was structurally too short (gx10-1, this script's FIRST PRODUCTION RUN,
    2026-10-19, results 237 section 9): the guard is cancelled only on a
    CONFIRMED-UP finish, confirmation polls until the engine SERVES, and that
    took **558 s**. So the guard fires inside the serve wait whenever the gates
    exceed about 61 minutes; that run's gates took 69.2 and the guard fired 46 s
    after the script's own `docker start` -- harmless by luck, not design.

    Every other arm passes 70 explicitly, so each pins the CALLER's ceiling and
    none could see the default: raising it turned no arm red. Hence this one.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  guard_min="90", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    armed = next(ln for ln in box.calls() if ln.startswith("systemd-run "))
    assert "--on-active=90min" in armed, armed
    stops = _calls(box.calls(), "docker stop")
    arms = _calls(box.calls(), "systemd-run")
    assert arms and stops and arms[0] < stops[0], f"arm {arms} before stop {stops}"


def test_WITH_NO_FURTHER_ARGUMENTS_THE_DEFAULT_CEILING_IS_90(box):
    """$3 absent => the default, and the default is 90.

    **ITS OWN ARM, WITH ITS OWN FIXTURE, BECAUSE `box.calls()` ACCUMULATES.**
    This assertion first lived as a second invocation inside the arm above, and
    the reverse-apply caught it passing on the UNFIXED script: the shared calls
    log still held the earlier explicit `--on-active=90min` line, so
    `next(... startswith "systemd-run")` read the FIRST call's arming and never
    the second's. A test that shares a harness with another invocation is not
    coverage of the second one -- it is the first one answered twice.
    """
    rc, out = box(guard_min=None, WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    armed = [ln for ln in lines if ln.startswith("systemd-run ")]
    assert len(armed) == 1, f"expected exactly one arming, got {len(armed)}: {lines}"
    assert "--on-active=90min" in armed[0], (
        f"with no third positional the default must be 90: {armed[0]}")

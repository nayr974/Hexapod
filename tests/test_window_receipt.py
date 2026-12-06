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

import ast
import datetime
import os
import re
import shutil
import subprocess
import sys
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
#: `WR_NO_CONTAINER` IS THE THIRD STATE, AND IT IS NOT "STOPPED".
#: Until 251's amendment this stub had two states, running and exited, so no
#: arm in this file could reach the case a receipt actually meets on gx10-2 --
#: `qwen38-flash` DOES NOT EXIST THERE. Real `docker` writes its "No such
#: object" to STDERR and exits 1, printing NOTHING on stdout, which is exactly
#: why the fault is a 000 that reads like a stop: the empty capture and the
#: non-zero exit are the only two tells, and the subject threw both away.
if [ -n "${WR_NO_CONTAINER:-}" ]; then
  case "${1:-}" in
    inspect) echo "Error: No such object: qwen38-flash" >&2; exit 1 ;;
    stop|start|logs) echo "Error: No such container: qwen38-flash" >&2; exit 1 ;;
  esac
fi
case "${1:-}" in
  inspect)
    case "$*" in
      *State.Status*)   if [ -f "$WR_STATE/stopped" ]; then echo exited; else echo running; fi ;;
      *State.StartedAt*) printf '%s\n' "$WR_STARTED_AT" ;;
      *) printf '\n' ;;
    esac ;;
  stop)  : > "$WR_STATE/stopped" ;;
  start) rm -f "$WR_STATE/stopped" ;;
  logs)
    #: **THE LOG READER IS A SUBJECT HERE, NOT A BACKDROP** (274 step 0a). Until
    #: this stub grew two regions it answered every `docker logs` with one serve
    #: line at `$WR_SERVE_AT`, so no arm in this file could reach the shape the
    #: engine is in on gx10-1 right now: a FORWARD read (no `--tail`) whose
    #: NEWEST entry is 2026-10-24T10:00:33Z while a `--tail` read of the same
    #: container returns entries from 2026-10-25T04:56Z. Measured here
    #: 2026-10-25 with `.State.StartedAt` = 2026-10-24T18:21:18Z, so the
    #: forward read cannot see this container's start AT ALL and the subject's
    #: timestamp compare was false by construction -- a reader fault printed as
    #: "SERVE LINE IS STALE", which is a claim about the ENGINE.
    #:
    #: `WR_LOG_FILE` is the whole log, oldest first, `<ts> <text>` per line.
    #: `WR_LOG_FWD_CUT` is where the FORWARD reader stops; a `--tail N` read
    #: ignores it and returns the last N lines, which is the measured
    #: asymmetry. Both unset keeps the one-line answer every pre-274 arm gets.
    tail_n=""; prev=""
    for a in "$@"; do
      if [ "$prev" = --tail ]; then tail_n=$a; fi
      prev=$a
    done
    if [ -n "${WR_LOG_FILE:-}" ]; then
      #: 821: `WR_LOG_TEAR_LINE=K` is a TORN entry at line K (835's shape, measured
      #: on gx10-1 2026-12-06): a `--tail` that stays inside the lines after it
      #: reads them; a deeper one COLLAPSES to the far side of the tear and hands
      #: back older lines that END before it, never the log's end.
      total=$(wc -l < "$WR_LOG_FILE")
      if [ -n "$tail_n" ] && [ -n "${WR_LOG_TEAR_LINE:-}" ] \
         && [ "$tail_n" -gt $(( total - WR_LOG_TEAR_LINE )) ]; then
        head -n $(( WR_LOG_TEAR_LINE - 1 )) "$WR_LOG_FILE" | tail -n 50
      elif [ -n "$tail_n" ]; then
        tail -n "$tail_n" "$WR_LOG_FILE"
      elif [ -n "${WR_LOG_FWD_CUT:-}" ]; then
        awk -v c="$WR_LOG_FWD_CUT" '$1 <= c' "$WR_LOG_FILE"
      else
        cat "$WR_LOG_FILE"
      fi
    else
      printf '%s INFO:     Application startup complete.\n' "$WR_SERVE_AT"
    fi
    ;;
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
  #: 323: `ActiveState` PER NAMED UNIT, which is how the engine-skipped close
  #: finds a phantom restore unit. `WR_FAILED_UNITS` is a space-separated list
  #: of unit names that read `failed`; EVERY OTHER NAME READS `inactive`,
  #: including one that does not exist -- which is what real `systemctl show`
  #: answers for an unknown unit, and the reason the sweep cannot be written
  #: against an exit code.
  *"show -p ActiveState"*)
    _u="${!#}"
    case " ${WR_FAILED_UNITS:-} " in
      *" $_u "*) printf 'failed\n' ;;
      *)         printf 'inactive\n' ;;
    esac ;;
esac
exit 0
'''

CURL_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "curl") + r'''
#: A box with no container has no engine to answer either, so the ABSENT state
#: gives 000 as well -- which is the whole of the fault: the two cases are the
#: SAME 000 and the subject printed the same words over both.
if [ -n "${WR_NO_CONTAINER:-}" ]; then printf '000'; exit 0; fi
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
''' + (
    #: 776: the window ASKS the real script for its FULL list; the stub hands the
    #: question to it, unrecorded (it is a read, not a gates run).
    'if [ "${1-}" = --full-gate-list ]; then exec bash '
    + str(Path(__file__).resolve().parents[1] / "tools" / "four_gates.sh")
    + ' --full-gate-list; fi\n') + _REC.replace("PROGNAME", "four_gates.sh") + r'''
d="${!#}"
#: **A 93 WRITES NOTHING, AND THAT IS THE WHOLE OF 274 STEP 6 ITEM 2.** The real
#: refusal for an occupied output directory (`tools/four_gates.sh:741`) runs
#: BEFORE `mkdir -p` and before any gate, so on a 93 THIS run produces no
#: receipt at all and whatever `receipt.txt` sits in the directory belongs to a
#: PREVIOUS run -- and is precisely what made the refusal fire. A stub that
#: wrote its own receipt on the way out could not reach that case, which is why
#: `WR_GATES_RC=93` short-circuits here. (Every other rc still writes: a red
#: gate does produce a receipt.)
if [ "${WR_GATES_RC:-0}" = 93 ]; then
  echo "REFUSING: the output directory $d ALREADY HOLDS entries."
  echo "  Nothing has been written, no directory created and no gate run."
  exit 93
fi
mkdir -p "$d"
{
  printf 'mode: %s\n' "${WR_RECEIPT_MODE:-${WR_MODE:-FULL}}"
  printf 'reason: stubbed gates\n'
  #: **THE TREE AS THE REAL SCRIPT WRITES IT**, `git rev-parse HEAD^{tree}` from
  #: the cwd the wrapper `cd`s into (`tools/four_gates.sh:988`), and not a
  #: literal. It was forty zeros until 274 step 6, which would have made the
  #: wrapper's new "is this receipt mine?" assertion false on every arm in this
  #: file -- a stub constant answering a question about the real subject.
  #: `WR_RECEIPT_TREE` is how an arm plants ANOTHER run's tree.
  printf 'TREE %s\n' "${WR_RECEIPT_TREE:-$(git rev-parse HEAD^{tree})}"
  printf 'HEAD %s\n' "$(git rev-parse HEAD)"
  printf 'GATE lint rc=0\nGATE test rc=0\nGATE test-orders rc=0\nGATE test-clock rc=0\n'
  printf 'sum-of-exits 0\n'
  printf 'dirty-lines 0\n'
  printf '%s\n' "padding so the 800-byte green-path floor is met: $(seq 1 120 | tr '\n' ' ')"
} > "$d/receipt.txt"
exit "${WR_GATES_RC:-0}"
'''

#: 647: `make`, which the window phase asks `uv-cache-check` of BEFORE the guard
#: and the stop. `WR_UVC_RC` non-zero plants a gap: the MISSING line the real
#: target prints, and its exit.
MAKE_STUB = r'''#!/usr/bin/env bash
''' + _REC.replace("PROGNAME", "make") + r'''
if [ "${WR_UVC_RC:-0}" != 0 ]; then
  m="tensorrt-cu13-bindings==11.3.0.99"
  echo "uv-cache: MISSING $m (the perception replay overlays) -- $m needs to be downloaded"
  exit "$WR_UVC_RC"
fi
echo "uv-cache: OK replay overlays (stubbed)"
exit 0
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


def _precheck_marker(w: Path, tree: str | None = None) -> Path:
    """Write `<w>/.precheck/<tree-id>` the way `tools/precheck.sh` writes it.

    `tree=None` certifies this tree, which is what every arm but the refusal
    ones wants. A tree id passed explicitly plants the MISMATCH case: a marker
    whose NAME says one tree and whose first line says another, which is what an
    `rsync` or a `cp -a` of a checkout produces.
    """
    own = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD^{tree}"],
                         capture_output=True, text=True, check=True,
                         env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
                              "GIT_CONFIG_SYSTEM": "/dev/null"}).stdout.strip()
    d = w / ".precheck"
    d.mkdir(exist_ok=True)
    marker = d / own
    marker.write_text(f"tree {tree if tree is not None else own}\n"
                      f"head deadbeef\nstamp 2026-10-26T00:00:00Z\n"
                      f"repo {w}\nlint 0\ntests 0 file(s) selected\n")
    return marker


@pytest.fixture
def box(tmp_path: Path):
    """A stub `PATH`, a fake worktree, and a runner returning (rc, out)."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name, body in (("docker", DOCKER_STUB), ("systemd-run", SYSTEMD_RUN_STUB),
                       ("systemctl", SYSTEMCTL_STUB), ("curl", CURL_STUB),
                       ("make", MAKE_STUB)):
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
    #: 421: THE REAL ARITHMETIC, NOT A STUB OF IT. `window_budget.py` is stdlib and
    #: reads only `$HOME/bench-archive` -- here an empty tmp dir, so every arm gets
    #: the printed FALLBACKs unless it plants receipts and logs of its own.
    shutil.copy(REPO / "tools/window_budget.py", w / "tools/window_budget.py")
    #: 247: `.precheck/` is IGNORED here as it is in the repo, because the
    #: wrapper's gate reads a marker out of that directory and an untracked one
    #: would put a line in `git status` for a tree several arms read as clean.
    (w / ".gitignore").write_text(".precheck/\n")
    env0 = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_SYSTEM": "/dev/null"}
    subprocess.run(["git", "init", "-q", "-b", "main", str(w)], check=True, env=env0)
    subprocess.run(["git", "-C", str(w), "add", "-A"], check=True, env=env0)
    subprocess.run(["git", "-C", str(w), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "stub tree"], check=True, env=env0)
    #: **AND THE PRE-CHECK MARKER FOR THAT TREE** (247 step 2). Without it the
    #: wrapper refuses at exit 98 before it arms anything, and every arm in this
    #: file becomes a test of that refusal. Written against `$W` -- the tree
    #: under receipt -- so no arm here reads the REAL repo's `.precheck/`: that
    #: coupling is results 246 part 4 fault 3, where three arms went green at
    #: 23:12Z and red at 23:27Z with nothing changed but the other box pushing.
    _precheck_marker(w)
    #: 421: AND THE ENGINE-FREE PHASE'S GREEN RECEIPT FOR THAT TREE, without which
    #: the window phase refuses at exit 99 before it arms anything -- planted by
    #: default so every pre-421 arm still reaches what it tests; the refusal arms
    #: below remove or spoil it.
    out = tmp_path / "out"
    _engine_free_receipt(out, _tree(w), code_tree=_code_tree(w), head=_head(w))

    mode_tool = tmp_path / "receipt_mode_stub.py"
    mode_tool.write_text(MODE_STUB)
    calls = tmp_path / "calls.log"
    state = tmp_path / "state"
    state.mkdir()
    fake_venv = tmp_path / "fake-venv"
    (fake_venv / "bin").mkdir(parents=True)
    #: 399: THE ENGINE'S NAME COMES FROM THE PIN, so every arm gets one. The
    #: value is the container the pre-399 arms were written against; the 399
    #: arms override `BRAIN_ENV_FILE` with a pin of their own, or none.
    pin = tmp_path / "brain.env"
    pin.write_text("BRAIN_TOKEN=decoy\nBRAIN_ENGINE_CONTAINER=qwen38-flash\n")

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
            "BRAIN_ENV_FILE": str(pin),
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
    #: 251 AMENDMENT: the stub DIRECTORY, so an arm can take `docker` OFF
    #: `PATH` entirely. `PATH` is replaced with exactly this directory, so
    #: deleting the stub is the only way to drive "this box has no docker"
    #: -- a `WR_NO_DOCKER` env read by the stub would leave `command -v`
    #: still finding it, which is the branch's actual discriminator.
    call.bindir = bindir  # type: ignore[attr-defined]
    return call


ENGINE_FREE_GATES = ["lint", "test", "test-overlay", "test-clock-span"]


def _engine_free_receipt(out: Path, tree: str, *, red: str | None = None,
                         phase: str = "engine-free", code_tree: str | None = None,
                         head: str = "deadbeef", gates: list[str] | None = None) -> Path:
    """Plant `<out>/engine-free/receipt.txt` as `four_gates.sh --phase engine-free`
    writes it: the mode and phase lines, HEAD, TREE, (425) CODE-TREE when given,
    real-format GATE lines and the RECEIPT end line. `red` names a gate to plant
    with exit 1. `code_tree=None` is a receipt from before 425, with no line."""
    d = out / "engine-free"
    d.mkdir(parents=True, exist_ok=True)
    #: 776: the engine-free phase's gates as `four_gates.sh` runs them now (its
    #: FULL list, `test-overlay` nested after `test`); `gates=` plants another set.
    gates = ENGINE_FREE_GATES if gates is None else gates
    lines = ["mode: FULL", "reason: planted", f"phase: {phase} -- planted",
             "RECEIPT start 2026-11-10T08:00:00Z", f"HEAD {head}", f"TREE {tree}"]
    if code_tree is not None:
        lines.append(f"CODE-TREE {code_tree} (TREE without docs/ and bench/; planted)")
    rcs = 0
    for i, g in enumerate(gates):
        rc = 1 if g == red else 0
        rcs += rc
        lines.append(f"GATE {g} exit {rc}  2026-11-10T08:{i:02d}:00Z -> 2026-11-10T08:{i:02d}:30Z")
    exits = " ".join(f"{g} {1 if g == red else 0}" for g in gates)
    lines.append(f"RECEIPT end 2026-11-10T09:47:00Z sum-of-exits {rcs} over {len(gates)} gates: "
                 f"{exits}")
    r = d / "receipt.txt"
    r.write_text("\n".join(lines) + "\n")
    return r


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


#: 274's own serve-line text, as the engine spells it (measured in the live
#: container's log 2026-10-25): `INFO:     Application startup complete.`
SERVE_TEXT = "(APIServer pid=1) INFO:     Application startup complete."


def _tree(w: Path) -> str:
    """The worktree's own tree id, read the way the subject reads it.

    `git rev-parse HEAD^{tree}` and not the stub's old forty zeros: the
    wrapper's "is this receipt mine?" assertion (274 step 6) compares the
    receipt's `^TREE` line against the tree IT printed at its own start, so an
    arm asserting on that comparison has to know the real value. Read here
    rather than scraped out of the subject's output, which is what it is
    being used to check.
    """
    p = subprocess.run(["git", "-C", str(w), "rev-parse", "HEAD^{tree}"],
                       capture_output=True, text=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
                            "GIT_CONFIG_SYSTEM": "/dev/null"})
    assert p.returncode == 0, p.stderr
    tree = p.stdout.strip()
    assert len(tree) == 40, tree
    return tree


def _git(w: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(w), *args], capture_output=True, text=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
                            "GIT_CONFIG_SYSTEM": "/dev/null"})
    assert p.returncode == 0, (args, p.stderr)
    return p.stdout.strip()


def _head(w: Path) -> str:
    return _git(w, "rev-parse", "HEAD")


def _code_tree(w: Path) -> str:
    """425: the code tree by the ONE function, through its CLI -- the tracked
    `tools/window_budget.py`, which `tests/test_window_budget.py` holds against
    `git mktree` independently."""
    p = subprocess.run([sys.executable, "-B", str(REPO / "tools/window_budget.py"),
                        "--code-tree", str(w)], capture_output=True, text=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null",
                            "GIT_CONFIG_SYSTEM": "/dev/null"})
    assert p.returncode == 0, p.stderr
    key, value = p.stdout.split()
    assert key == "code_tree" and len(value) == 40, p.stdout
    return value


def _commit(w: Path, rel: str, text: str, *, append: bool = False) -> None:
    """One commit in the fake worktree, then the pre-check marker for its new tree
    (247), so the arm reaches the tree check and not exit 98."""
    f = w / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text((f.read_text() if append else "") + text)
    _git(w, "add", rel)
    _git(w, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", f"edit {rel}")
    _precheck_marker(w)


def _log(tmp_path: Path, name: str, *entries: tuple[str, str]) -> str:
    """A `docker logs --timestamps` fixture: `(stamp, text)` pairs, oldest first.

    Returned as a str because it goes into the subject's environment, and the
    stub reads it with `tail`/`awk` -- the same two readers the subject itself
    uses on the real output, so a quoting fault in the fixture shows up here
    rather than as a silent empty read.
    """
    f = tmp_path / name
    f.write_text("".join(f"{ts} {txt}\n" for ts, txt in entries))
    return str(f)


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


def stop_line(out: str) -> str:
    """The one line a reader quotes about the stop, found by its own words.

    A closed count with its denominator: if the subject ever prints two of
    these the arm says so rather than silently reading the first.
    """
    hits = [ln for ln in out.splitlines() if " stop at " in ln and "TierA=" in ln]
    assert len(hits) == 1, (
        f"expected exactly one stop/state line, got {len(hits)}:\n" + out)
    return hits[0]


def test_A_000_BECAUSE_STOPPED_AND_A_000_BECAUSE_ABSENT_DO_NOT_READ_ALIKE(box):
    """**THE CLAUSE WHOSE SUBJECT IS ABSENT, in the line a receipt is read by.**

    `window_receipt.sh` stopped `qwen38-flash` unconditionally under FULL and
    then logged `state $(docker inspect ...) TierA=... (expect 000)`. On a box
    where the container DOES NOT EXIST -- gx10-2 -- `docker inspect` writes to
    stderr and exits 1, so the capture was empty and the line read
    `state  TierA=000 (expect 000)`: the verdict words were IDENTICAL and the
    only tell was a collapsed space a reader does not see.

    **323 MOVED THIS ARM'S SUBJECT AND NOT ITS PROPERTY.** 251 made the two
    cases read differently in the stop line; 323 stops there being a stop at
    all where the container is absent -- because the words "nothing was
    stopped and this receipt took NO outage" were printed by a receipt that
    had nonetheless armed a restore timer and would publish `engine=3`. So the
    discriminating line is now the engine-presence reading taken BEFORE the
    stop, and the property asserted is the one this arm was always about: a
    receipt that stopped the robot's engine and a receipt that stopped nothing
    must not publish the same sentence.
    """
    _, stopped_out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                         WR_MODE="FULL", WR_MODE_RC="1")
    _, absent_out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                        WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1")

    #: (1) THE ABSENT RUN SAYS SO, IN ITSELF, AND HAS NO STOP LINE TO MISREAD.
    absent = engine_line(absent_out)
    assert "NO SUCH CONTAINER" in absent, absent
    assert "qwen38-flash" in absent, absent
    assert [ln for ln in absent_out.splitlines()
            if " stop at " in ln and "TierA=" in ln] == [], (
        "the absent run still prints a stop/state line, so there is still a "
        "sentence about a stop that did not happen:\n" + absent_out)
    assert "(expect 000)" not in absent_out, (
        "the ABSENT run still carries the STOPPED case's verdict phrase, so a "
        "reader quoting it reads an outage that never happened:\n" + absent_out)

    #: (2) THE STOPPED RUN STILL SAYS WHAT IT ALWAYS SAID, positively: a fix
    #: that made both cases unreadable would satisfy (1) alone.
    stopped = stop_line(stopped_out)
    assert "exited" in stopped, stopped
    assert "expect 000" in stopped, stopped
    assert "NO SUCH CONTAINER" not in stopped, stopped
    assert "not on this box" not in stopped_out, stopped_out

    #: (3) and only now, the inequality -- recorded as the weakest of the three.
    assert " ".join(absent.split()) != " ".join(stopped.split()), (absent, stopped)


def test_NO_DOCKER_AND_NO_CONTAINER_ARE_TWO_READINGS_AND_NOT_ONE(box):
    """**THE ABSENT BRANCH ITSELF HAD TWO SUBJECTS**, which is the same fault
    one level down from the one 251 fixed.

    gx10-2 measured its own box rather than agreeing with the wording: `command
    -v docker` RESOLVES there and only the CONTAINER is missing. A line saying
    "no such container" where docker is gone -- or the reverse -- is a
    conflation a later reader ACTS on, by installing something that is already
    installed or by hunting a container on a box with no daemon.

    Driven by REMOVING the stub from `PATH`, because `PATH` is replaced with
    the stub directory alone: that is the only way to reach the branch's real
    discriminator rather than a flag the stub itself reads.

    **323: the discriminator moved from the stop line to the presence read**,
    for the reason the arm above gives, and the distinction had to travel with
    it rather than be collapsed on the way.
    """
    (box.bindir / "docker").unlink()
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    line = engine_line(out)
    assert "NO DOCKER ON THIS BOX" in line, line
    assert "NO SUCH CONTAINER" not in line, (
        "a box with no docker must not be reported as a box whose CONTAINER is "
        "missing: that is the conflation this arm exists for\n" + line)
    assert "(expect 000)" not in out, (
        "the satisfied-clause wording must not appear where nothing was "
        "stopped\n" + out)
    #: AND NOTHING WAS ARMED OR STOPPED, which is 323's half: the old subject
    #: printed these words with the restore timer already armed behind them.
    assert _calls(box.calls(), "systemd-run") == [], "\n".join(box.calls())
    assert _calls(box.calls(), "docker stop") == [], "\n".join(box.calls())


def test_THE_TELL_IS_NOT_A_COLLAPSED_SPACE(box):
    """**The fault's exact mechanism, pinned so a revert cannot pass quietly.**

    Strip every run of whitespace out of the line -- which is what a reader
    pasting into a message, a terminal re-wrapping, or `_flat()` all do -- and
    the ABSENT reading must STILL name its own case. Before 251 the empty
    `state` field was the entire difference in the absent direction, and it is
    the one difference that does not survive being read by a human. Since 323
    the reading lives on the presence line, which is taken before anything is
    armed or stopped.
    """
    _, absent_out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                        WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1")
    flat = _flat(engine_line(absent_out))
    assert "NO SUCH CONTAINER" in flat, flat
    #: and the line states the consequence, not only the condition: what the
    #: absence MEANS here is that no outage was taken, which is the denominator.
    assert "no outage taken" in flat, flat


# ------------------------- 251: the wrapper declares the outage it performs


def gates_argv(box) -> list[str]:
    gates = [ln for ln in box.calls() if ln.startswith("four_gates.sh ")]
    assert len(gates) == 1, (
        f"expected exactly one gates call, got {len(gates)}:\n"
        + "\n".join(box.calls()))
    return gates[0].split()[1:]


def test_FULL_DECLARES_THE_OUTAGE_IT_PERFORMS_WITH_THE_OPERATOR_TYPING_NOTHING(box):
    """**THE BRANCH THAT PERFORMS THE STOP IS THE BRANCH THAT DECLARES IT.**

    `GRID_ARGS=("$@")` is initialised from the operator's argv at `:150` and
    NEVER APPENDED TO -- nine mentions, zero appends; the LIGHT block at `:336`
    only reassigns a NARROWED copy. So `--engine-outage` reached
    `four_gates.sh` only when a human typed it, while under FULL this wrapper
    itself performs the stop at `:412-423`. gates241b's receipt therefore
    printed `declared outage: none` on a run that had just stopped an engine,
    and the grid made no claim about what the window would kill.

    The operator saying it twice is not a mechanism; a rule two sessions can
    recite and still break wants a tool (the 2026-10-15 ruling). Routed through
    its owner: the wrapper knows it stopped the engine, so the wrapper says so.

    RED BEFORE THE FIX for the fault's own reason -- the gates are called with
    no `--engine-outage` at all on a run whose engine this script stopped.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    #: the stop REALLY HAPPENED on this run -- otherwise the arm would be about
    #: a declaration with no subject.
    assert [ln for ln in box.calls() if ln.startswith("docker stop")], (
        "nothing was stopped, so this arm proves nothing about a declaration")
    argv = gates_argv(box)
    assert "--engine-outage" in argv, (
        "the wrapper stopped the engine and told the grid nothing about it: "
        f"{argv}")
    assert argv[argv.index("--engine-outage") + 1] == "tier-a", argv


def test_FULL_WITH_NO_GRID_FLAGS_AT_ALL_STILL_DECLARES_AND_NAMES_ITS_CEILING(box):
    """**The declaration cannot arrive without the ceiling it is checked against.**

    `four_gates.sh:634` REFUSES an `--engine-outage` with no `--window-minutes`
    and exits 2 BEFORE gate 1 -- and this wrapper stops the engine at `:422`,
    before it calls the gates at `:456`. So a declaration added on its own would
    turn "FULL with no grid flags" from a receipt whose grid says NOT CONSULTED
    into an engine stopped for a run that publishes nothing: an outage paid for
    zero gates, which is the exact shape 193 step 6 removed from the LIGHT path.

    The wrapper already holds the ceiling -- it is `$3`, the guard it arms the
    restore timer at, and `four_gates.sh:6` calls `--window-minutes` "the
    caller's own ceiling". Same quantity, one writer.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")   # guard ceiling $3 = 70, no flags
    assert rc == 0, out
    argv = gates_argv(box)
    assert "--engine-outage" in argv and argv[argv.index("--engine-outage") + 1] == "tier-a", argv
    assert "--window-minutes" in argv and argv[argv.index("--window-minutes") + 1] == "70", (
        "the outage was declared with no ceiling; the gates refuse that at exit "
        f"2 with the engine already down: {argv}")
    assert argv[-1] == str(box.out / "gates"), argv


def test_THE_DECLARATION_IS_NOT_DOUBLED_WHEN_THE_OPERATOR_TYPED_IT(box):
    """A REGRESSION GUARD FOR THE NEW CODE, green before the fix and named as
    such: before it there was nothing to double. `four_gates.sh:606` APPENDS to
    a comma list, so a second `--engine-outage tier-a` would publish
    `outage tier-a,tier-a` in the receipt header -- a figure too tidy to be
    wrong-looking and wrong anyway."""
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    argv = gates_argv(box)
    assert argv.count("--engine-outage") == 1, argv
    assert argv.count("--window-minutes") == 1, argv


def test_LIGHT_DOES_NOT_DECLARE_AN_OUTAGE_IT_NEVER_TAKES(box):
    """**THE COMPLEMENT, written because a narrowing whose complement goes
    unwritten leaves a hole where the behaviour used to sit** (CLAUDE.md).

    This is also green before the fix, and that is the point: the fix adds a
    branch, and the arm that matters for the OTHER branch is the one nobody
    writes. `four_gates.sh:700` refuses `--engine-outage` under LIGHT at exit 2,
    so a declaration leaking onto this path is a LIGHT receipt that publishes
    nothing -- and the wrapper stops nothing here, so it has nothing to declare.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    argv = gates_argv(box)
    assert "--engine-outage" not in argv, argv
    assert [ln for ln in box.calls() if ln.startswith("docker stop")] == [], (
        "LIGHT stopped something")


def test_THE_FORWARDED_LINE_IS_THE_ARGV_THE_GATES_ACTUALLY_GOT(box):
    """**An instrument downstream of its subject, or it is not an instrument.**

    The wrapper logs what it forwards. Once a branch can APPEND to `GRID_ARGS`,
    a line printed before that branch is a reading of a value that later
    changes -- the published-field-frozen-at-boot shape. So the FINAL line is
    printed immediately above the call it describes, and this arm reads it
    against what the stub recorded rather than against what the source says.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    final = [ln for ln in out.splitlines() if "FINAL" in ln and "four_gates.sh" in ln]
    assert len(final) == 1, (
        f"expected exactly one FINAL argv line, got {len(final)}:\n" + out)
    argv = gates_argv(box)
    for word in argv:
        assert word in final[0], (word, final[0])
    assert "--engine-outage tier-a" in final[0], final[0]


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


def test_AN_UNCONFIRMED_FINISH_LEAVES_THE_GUARD_ARMED(box, tmp_path: Path):
    """A 200 over a STALE startup line is not "up", and the timer stays.

    `docker logs` spans every start this container has ever had, so a COUNT of
    the serve line reads as up on a stale one. Driven with a serve line OLDER
    than this start, which is the shape where taking the `docker start` as the
    window's end published 15 minutes against a robot-facing 26.7.

    The assertion is again the EFFECT: no `stop ...restore.timer` call exists
    after the start. "It printed the warning" would be green over a subject that
    printed the warning and disarmed anyway.

    **274 AMENDED THE FIXTURE, AND THE OLD ONE IS THE FINDING.** This arm used
    to drive a log holding ONE entry, a serve line at 11:00:00Z against a start
    of 12:00:00Z -- a read whose NEWEST entry predates the start, which is the
    blind-reader shape and not a stale engine at all. The two were
    indistinguishable to the subject, which is the whole of 274 step 0a, so the
    arm proved rc 5 over a reading that contained nothing about the engine. The
    fixture now puts post-start entries in the read, so COVERAGE HOLDS and the
    only thing missing is a fresh serve line: that is a reading about the
    engine, and rc 5 is what it means. The reader-fault half has its own arm
    (`test_A_READER_THAT_CANNOT_SEE_THIS_START_IS_NOT_A_STALE_ENGINE`).
    """
    logs = _log(tmp_path, "unconfirmed.log",
                ("2026-10-19T11:00:00.000000000Z", SERVE_TEXT),
                ("2026-10-19T12:00:04.000000000Z", "INFO: 200 OK"),
                ("2026-10-19T12:00:36.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_LOG_FILE=logs)
    assert "SERVE LINE IS STALE" in out, out
    assert "GUARD LEFT ARMED on purpose: the engine is not confirmed up" in out
    lines = box.calls()
    start = _one(lines, "docker start ")
    after = [lines[i] for i in _guard_timer_stops(lines) if i > start]
    assert after == [], (
        "the guard was disarmed on a finish that never confirmed the engine "
        f"up; {len(lines)} calls recorded:\n" + "\n".join(lines))
    assert "WINDOW COST" in out and "THIS WINDOW IS STILL OPEN" in out


def test_THE_WRAPPERS_INFRA_READ_LABELS_ITS_BASELINE_WHENEVER_THE_FETCH_FAILED(box):
    """**Every arm in this file runs the real wrapper against the real repo under a
    `PATH` with no `ssh`, so every one of them takes the failed-fetch path** -- and
    before this arm not one of them said so. They went red at exit 94 in gates246
    and were fixed by making the failure survivable; a fix nothing asserts is a fix
    that comes back. The invariant, not the branch: the caveat and the weakened
    verdict are the same reading, so they appear together or not at all. That holds
    on a box where the fetch SUCCEEDS too, which a bare `assert "FETCH FAILED" in
    out` would not.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    clear = [ln for ln in out.splitlines() if "infra CLEAR" in ln]
    assert len(clear) == 1, out
    assert ("infra FETCH FAILED" in out) == ("STALE BASELINE" in clear[0]), out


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
    #: 421: the fixture plants `out/engine-free/receipt.txt` (the window phase's
    #: precondition), so "created nothing" is "nothing beside the planted file".
    assert sorted(str(q.relative_to(box.out)) for q in box.out.rglob("*")) == \
        ["engine-free", "engine-free/receipt.txt"], f"a stray copy created under {box.out}"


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


def test_THE_GUARD_CEILING_IS_THE_ONE_THE_CALLER_PASSES_WHEN_TYPED(box):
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
    #: 421 (planning, 2026-11-10): THE DEFAULT IS `derive` AND HAS NO FLOOR. With
    #: nothing measured under this HOME the derived guard is the FALLBACK ceiling
    #: 750 s + FALLBACK load 558 s + 600 s = 1908 s, armed as ceil(1908/60) = 32 min.
    rc, out = box(guard_min=None, WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    armed = [ln for ln in lines if ln.startswith("systemd-run ")]
    assert len(armed) == 1, f"expected exactly one arming, got {len(armed)}: {lines}"
    assert "--on-active=32min" in armed[0], (
        f"with no third positional the guard is the derived one: {armed[0]}")


#: ============================ 274 STEP 0a: THE READER IS A THIRD OUTCOME
#:
#: `start_engine` had TWO outcomes over a 200 and three causes: a fresh serve
#: line (up), and everything else printed as "SERVE LINE IS STALE", which is a
#: sentence about the ENGINE. The third cause is the READER -- measured on
#: gx10-1 2026-10-25, with `qwen38-flash` `running` since
#: 2026-10-24T18:21:18.137353984Z:
#:
#:   docker logs --timestamps              -> 508,637 stdout + 5,690 stderr,
#:                                            NEWEST 2026-10-24T10:00:33Z
#:   docker logs --timestamps --since <started>  -> 0 entries
#:   docker logs --timestamps --tail 14971 -> 14,971, oldest 18:21:24Z,
#:                                            newest 2026-10-25T04:56Z, and
#:                                            ONE serve line, at 18:30:09Z
#:
#: So the unbounded read the subject used had a newest entry EIGHT HOURS OLDER
#: than the start it was comparing against: `[[ "$last" > "$started" ]]` was
#: false by construction, and a FULL receipt would have declared the Tier A
#: outage and then refused to call the engine up for the whole of the window.
#: The arms below are a reader that cannot see the start, a serve line on each
#: side of the start, and the genuinely stale case kept at rc 5.

def test_A_READER_THAT_CANNOT_SEE_THIS_START_IS_NOT_A_STALE_ENGINE(box, tmp_path: Path):
    """THE COVERAGE ASSERTION: an UNMEASURABLE reading, and not rc 5.

    Every entry the read returns is older than `$started`, which is a fact about
    the INSTRUMENT and says nothing at all about the engine. The measured live
    shape: the reader's newest entry was 2026-10-24T10:00:33Z against a start of
    18:21:18Z. The old code printed "SERVE LINE IS STALE" over it -- a claim
    about the engine made from a reading that had no engine in it.

    **THE MESSAGE TEXT IS ASSERTED, not only the code**, so a later edit cannot
    collapse the two causes back into one sentence while keeping the number.
    """
    logs = _log(tmp_path, "blind.log",
                ("2026-10-19T09:00:00.000000000Z", SERVE_TEXT),
                ("2026-10-19T09:30:00.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs)
    assert "SERVE LINE UNMEASURABLE" in out, out
    assert "the LOG READER cannot see this container's start" in _flat(out), out
    #: THE OTHER CAUSE MUST BE ABSENT. A subject that printed both sentences
    #: would pass an arm that only asserted the new one, and the record would
    #: still carry the claim about the engine.
    assert "SERVE LINE IS STALE" not in out, (
        "a reader fault is still being printed as a claim about the engine:\n" + out)
    assert "TIER A OUTAGE END (start_engine rc=6)" in out, out
    #: THE EFFECT, not the warning: no disarm after the start.
    lines = box.calls()
    start = _one(lines, "docker start ")
    after = [lines[i] for i in _guard_timer_stops(lines) if i > start]
    assert after == [], (
        "the guard was disarmed on a reading that never saw the engine; "
        f"{len(lines)} calls recorded:\n" + "\n".join(lines))
    #: and it says WHICH it is doing and WHY -- the guard is armed because the
    #: instrument is blind, which is a different reason from a dead engine.
    assert "GUARD LEFT ARMED" in out and "LOG READER" in out, out
    #: downstream: the cost end must not claim the engine never confirmed up.
    assert "THE WINDOW'S END IS UNMEASURABLE" in out, out


def test_THE_SERVE_LINE_BEFORE_THIS_START_IS_NOT_THE_ONE_THIS_START_WROTE(box, tmp_path: Path):
    """THE RULING'S OWN TEST: a serve line each side of the start.

    `WR_LOG_FWD_CUT` sits between the two, which is the measured asymmetry on
    this box -- a forward read stops at the power cut while a `--tail` read of
    the same container returns the current region. So the PRE-274 unbounded read
    saw ONLY the serve line from the previous start and called the engine stale;
    the bounded read sees the one THIS start wrote.

    PRE-FIX RED (reverse-applied 2026-10-25): `AssertionError: ... SERVE LINE IS
    STALE -- 200 without a fresh startup line, NOT calling it up`, with
    `TIER A OUTAGE END (start_engine rc=5)` -- the engine blamed for a reader.
    """
    logs = _log(tmp_path, "twosided.log",
                ("2026-10-19T08:00:00.000000000Z", SERVE_TEXT),
                ("2026-10-19T08:00:01.000000000Z", "INFO: 200 OK"),
                ("2026-10-19T12:00:07.000000000Z", SERVE_TEXT),
                ("2026-10-19T12:00:09.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs,
                  WR_LOG_FWD_CUT="2026-10-19T10:00:00.000000000Z")
    assert rc == 0, out
    assert "serve line is NEWER than this start -- up" in out, out
    #: THE WINDOW'S END IS THE AFTER LINE, to the second. The before line is
    #: 08:00:00 and publishing it would be a four-hour window out of a
    #: seven-second one.
    assert "(window end 2026-10-19T12:00:07)" in out, out
    assert "SERVE LINE IS STALE" not in out, out
    assert "SERVE LINE UNMEASURABLE" not in out, out
    assert "TIER A OUTAGE END (start_engine rc=0)" in out, out
    assert "guard disarmed (clean finish)" in out, out


def test_THE_READS_COVERAGE_IS_PRINTED_IN_THE_VERDICT_LINE(box, tmp_path: Path):
    """The bound, the entry COUNT and the OLDEST..NEWEST range, in the line itself.

    A verdict sentence carries its denominator (CLAUDE.md): the serve-line
    verdict is only readable beside what the read actually returned, and a
    coverage figure printed on a separate line is one an abridged log loses.
    """
    logs = _log(tmp_path, "counted.log",
                ("2026-10-19T11:59:00.000000000Z", "INFO: loading"),
                ("2026-10-19T12:00:07.000000000Z", SERVE_TEXT),
                ("2026-10-19T12:00:09.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs)
    assert rc == 0, out
    verdict = [ln for ln in out.splitlines() if "serve-line read" in ln]
    assert len(verdict) == 1, f"expected one serve-line read line, got {verdict}\n{out}"
    ln = verdict[0]
    #: 821: the read is the end walk; its first rung (1,000) holds all three
    assert "end walk --tail 1000 returned 3 entries" in ln, ln
    assert "2026-10-19T11:59:00.000000000Z..2026-10-19T12:00:09.000000000Z" in ln, ln
    #: the subject of the verdict is in the same sentence as its coverage
    assert "this start 2026-10-19T12:00:00.000000000Z" in ln, ln


def test_A_COVERED_READ_WITH_NO_FRESH_LINE_IS_STILL_RC_5(box, tmp_path: Path):
    """ITEM 3: the genuinely stale case keeps its code, now soundly.

    Coverage HOLDS -- the read's newest entry is newer than `$started` -- and
    there is still no serve line after the start. That is a reading about the
    engine and it keeps rc 5 and its own sentence. Without this arm the repair
    could have turned every stale engine into an UNMEASURABLE instrument, which
    is the same conflation in the other direction.
    """
    logs = _log(tmp_path, "stale.log",
                ("2026-10-19T08:00:00.000000000Z", SERVE_TEXT),
                ("2026-10-19T12:00:05.000000000Z", "INFO: 200 OK"),
                ("2026-10-19T12:00:40.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs)
    assert "SERVE LINE IS STALE" in out, out
    assert "SERVE LINE UNMEASURABLE" not in out, out
    assert "TIER A OUTAGE END (start_engine rc=5)" in out, out
    assert "GUARD LEFT ARMED on purpose: the engine is not confirmed up" in out, out
    assert "THIS WINDOW IS STILL OPEN" in out, out


def test_THE_GUARD_IS_ARMED_BEFORE_THE_STOP_AND_DISARMED_THROUGH_THE_FIXED_WAIT(
        box, tmp_path: Path):
    """The guard's whole life driven once through the NEW wait, by index.

    Its own arm rather than an extra assertion on the two-sided arm above,
    because `box.calls()` accumulates and an arm that shares a harness with
    another invocation reads the first one twice (the lesson in
    `test_WITH_NO_FURTHER_ARGUMENTS_THE_DEFAULT_CEILING_IS_90`).

    The read is given the FORWARD CUT as well, so the disarm at the end of it is
    reached only through the bounded read: under the unbounded one the serve
    line below is invisible and this arm reds on a guard that stayed armed.
    """
    logs = _log(tmp_path, "clean.log",
                ("2026-10-19T11:00:00.000000000Z", "INFO: an older start's chatter"),
                ("2026-10-19T11:59:50.000000000Z", "INFO: loading"),
                ("2026-10-19T12:00:07.000000000Z", SERVE_TEXT))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs,
                  WR_LOG_FWD_CUT="2026-10-19T11:30:00.000000000Z")
    assert rc == 0, out
    lines = box.calls()
    arm = _one(lines, "systemd-run ")
    stop = _one(lines, "docker stop")
    start = _one(lines, "docker start ")
    stops = _guard_timer_stops(lines)
    assert len(stops) == 2, (
        f"expected the pre-arm clear and the disarm, got {len(stops)} of "
        f"{len(lines)} calls:\n" + "\n".join(lines))
    assert stops[0] < arm < stop < start < stops[1], (
        "the guard's order is wrong; it must be cleared, armed, THEN the stop, "
        "and disarmed only after the start:\n" + "\n".join(lines))
    assert "GUARD ARMED, fires" in out, out
    assert "guard disarmed (clean finish)" in out, out


#: ================= 274 STEP 6 ITEM 1: COVERAGE HAS TWO EDGES AND 0a ASSERTED ONE
#:
#: Step 0a's coverage assertion tested `newest >= started` -- that the read
#: reaches FORWARD to this container's start -- and never `oldest <= started`,
#: that it reaches BACK to it. So a `--tail` window that BEGINS after the startup
#: line satisfies the forward edge, holds no `Application startup complete` line
#: BECAUSE THE LINE IS OLDER THAN THE WINDOW, and fell straight through to rc 5:
#: a verdict about the ENGINE over a read that could not contain the line it was
#: judging. MEASURED on gx10-1 2026-10-25 05:53Z, against `.State.StartedAt`
#: 2026-10-24T18:21:18.137353984Z: `docker logs --timestamps --tail 3000
#: qwen38-flash` returned oldest 2026-10-24T22:32:38Z, newest 05:53:11Z and ZERO
#: serve lines -- forward coverage HELD and rc 5 would have been printed over a
#: four-hour hole with the start inside it.
#:
#: The two arms below are the two readings that satisfy the forward edge and
#: fail the back one, and they are kept apart because they discriminate the FIX
#: from the cheaper one the brief offered (`nlog < N`): the first fails both
#: candidate tests, the second fails only the one that landed.


def test_A_TAIL_WHOSE_WINDOW_BEGINS_AFTER_THE_START_IS_NOW_READ_TO_THE_LINE(
        box, tmp_path: Path):
    """274 step 6's measured shape, under 821's end walk: the serve line is IN
    THE LOG and 3,100 entries back, so the old fixed `--tail 3000` window began
    after it and printed UNMEASURABLE (rc 6). The walk doubles `--tail` until it
    reaches the line (or the log's first entry), so the window ends at the
    line. The back edge itself stays pinned by the short-read arm below: a
    read that cannot reach this start is still rc 6, never a verdict.
    """
    def _ts(sec: int) -> str:
        m, s = divmod(sec, 60)
        return f"2026-10-19T12:{m:02d}:{s:02d}.000000000Z"

    entries = [(_ts(1), SERVE_TEXT)]
    entries += [(_ts(i), f"INFO: chatter {i}") for i in range(2, 3101)]
    logs = _log(tmp_path, "tailwindow.log", *entries)
    assert SERVE_TEXT in Path(logs).read_text()

    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs)
    verdict = [ln for ln in out.splitlines() if "serve-line read: end walk" in ln]
    assert len(verdict) == 1, f"expected one serve-line read line, got {verdict}\n{out}"
    assert "--tail 4000 returned 3100 entries covering " in verdict[0], verdict[0]
    assert "SERVE LINE UNMEASURABLE" not in out, out
    assert "SERVE LINE IS STALE" not in out, out
    assert "(window end 2026-10-19T12:00:01)" in out, out
    assert "TIER A OUTAGE END (start_engine rc=0)" in out, out


def test_A_SHORT_READ_THAT_EXHAUSTED_THE_LOG_IS_STILL_UNMEASURABLE(
        box, tmp_path: Path):
    """WHY THE BACK EDGE IS `oldest <= started` AND NOT THE CHEAPER `nlog < N`.

    `nlog < N` reads "the read returned fewer entries than its own bound, so it
    exhausted the log and reaches as far back as THE LOG goes". True -- and as
    far back as the LOG goes is not as far back as the CONTAINER'S START. This
    fixture is two entries, both after the start, with no serve line: `nlog` is
    2 and the bound is 3000, so `nlog < N` would call coverage HELD and hand rc
    5 the exact unsound verdict the block exists to refuse, over a log whose
    earliest surviving entry postdates the start.

    It is also the conservative direction being pinned deliberately: a
    container whose first ever log line was written a moment after `StartedAt`
    reads UNMEASURABLE here too. That costs a redundant `docker start` under an
    armed guard, where the other error costs a published sentence about the
    engine, so this is the fail-closed choice and it is asserted rather than
    left to the next reader's judgement.

    MUTATION THAT REDS IT: replace the back edge with
    `[ "$nlog" -ge "$SERVE_LOG_TAIL_N" ] && [[ "$oldest" > "$started" ]]`.
    """
    logs = _log(tmp_path, "rotated.log",
                ("2026-10-19T12:05:00.000000000Z", "INFO: 200 OK"),
                ("2026-10-19T12:06:00.000000000Z", "INFO: 200 OK"))
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs)
    #: the denominator in the verdict line, so the reading is readable
    assert "returned 2 entries covering 2026-10-19T12:05:00.000000000Z.." in out, out
    assert "SERVE LINE UNMEASURABLE" in out, out
    assert "a log rotated past" in _flat(out), out
    assert "SERVE LINE IS STALE" not in out, out
    assert "TIER A OUTAGE END (start_engine rc=6)" in out, out


#: ============ 821: THE SERVE-LINE READ IS THE BRAIN'S END WALK, PAST A TORN ENTRY
#:
#: 830's window (gx10-1, 2026-12-06): the engine's log held the 00:43:39Z power
#: cut's torn entry, docker's forward reader stops at it, and the receipt's one
#: `--tail 3000` read collapsed to the far side -- "end is NOT A SERVE LINE ...
#: rc=6" at 01:19:45Z over an engine that had served. The read is now
#: `brain/src/brain/log_end.py`'s end walk, loaded by path (`tools/serve_line.py`).


def _torn_log(tmp_path: Path, start_s: int) -> tuple[str, int, str]:
    """An older file ending in a torn entry, then this start's region: 300
    loading lines, the serve line, 1,200 lines of traffic. Stamps from one
    seeded instant (`start_s` seconds after 12:00:00 on the stub's day)."""
    base = datetime.datetime(2026, 10, 19, 12, 0, 0, tzinfo=datetime.UTC)

    def z(sec: float) -> str:
        return (base + datetime.timedelta(seconds=sec)).isoformat().replace(
            "+00:00", ".000000000Z")

    lines = [f"{z(-3600 + i)} INFO: an older run {i}" for i in range(200)]
    lines.append(z(-1200)[:13] + "\ufffd torn")
    tear = len(lines)
    lines += [f"{z(start_s + i * 0.01)} INFO: loading {i}" for i in range(300)]
    serve_at = z(start_s + 4)
    lines.append(f"{serve_at} {SERVE_TEXT}")
    lines += [f"{z(start_s + 5 + i * 0.1)} INFO: 200 OK {i}" for i in range(1200)]
    f = tmp_path / "torn.log"
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(f), tear, serve_at


def test_821_A_TORN_ENTRY_DOES_NOT_BLIND_THE_SERVE_LINE_READ(box, tmp_path: Path):
    """THE SERVE LINE IS FOUND PAST A TORN ENTRY, and the window ends at it.

    The region after the tear is 1,501 lines, so every `--tail` deeper than that
    collapses to lines that end BEFORE this start. PRE-FIX RED (main 9d61671ef):
    `--tail 3000` collapsed, `SERVE LINE UNMEASURABLE -- the LOG READER cannot
    see this container's start` and `TIER A OUTAGE END (start_engine rc=6)`."""
    logs, tear, serve_at = _torn_log(tmp_path, 1)
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                  WR_LOG_FILE=logs, WR_LOG_TEAR_LINE=str(tear))
    assert "SERVE LINE UNMEASURABLE" not in out, out
    assert "TIER A OUTAGE END (start_engine rc=0)" in out, out
    assert f"(window end {serve_at[:19]})" in out, out
    verdict = [ln for ln in out.splitlines() if "serve-line read: end walk" in ln]
    assert len(verdict) == 1, verdict
    assert "torn yes" in verdict[0], verdict[0]
    #: the walk read past 1,000 and stopped short of the tear, at a doubling rung
    #: or a bisection of one -- never the old fixed 3000
    assert re.search(r"--tail (\d+) returned", verdict[0]), verdict[0]
    depth = int(re.search(r"--tail (\d+) returned", verdict[0]).group(1))
    assert 1201 <= depth <= 1501, verdict[0]
    assert "guard disarmed (clean finish)" in out, out


def test_821_THE_READER_IS_THE_BRAINS_FILE_LOADED_BY_PATH():
    """`tools/serve_line.py` loads `brain/src/brain/log_end.py` by path and
    imports nothing from the `brain` package (836's rule for a gate's reader);
    `start_engine` calls it and no `docker logs --tail` of its own."""
    src = (REPO / "tools/serve_line.py").read_text()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not any(a.name.split(".")[0] == "brain" for a in node.names), src
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "brain", node.module
    assert '"brain", "src", "brain", "log_end.py"' in src
    assert "spec_from_file_location" in src and "walk_end" in src
    body = TOOL.read_text()
    fn = body[body.index("start_engine() {"):body.index("\n}\n", body.index("start_engine() {"))]
    code = [ln for ln in fn.splitlines() if not ln.lstrip().startswith("#")]
    assert any('"$HERE/serve_line.py"' in ln for ln in code), fn
    assert not any("docker logs" in ln for ln in code), fn


#: ============ 274 STEP 6 ITEM 2: THE VERDICT BLOCK QUOTED THE PREVIOUS RUN
#:
#: gx10-2's finding on a 93, root-caused by them. `[ -f "$R" ]` established that
#: a receipt EXISTS in the output directory and NOTHING established that this run
#: wrote it. On `four_gates.sh` exit 93 -- the refusal when the directory already
#: holds artefacts -- the refusal fires before any gate writes, so this run makes
#: no receipt and the leftover `receipt.txt` is PRECISELY WHAT MADE THE REFUSAL
#: FIRE. The block then printed that run's TREE, HEAD, GATE lines and
#: sum-of-exits under this run's `######## VERDICT` heading, and read `RMODE` out
#: of the same file to compare with this run's mode -- so the mode-agreement
#: check answered about a different receipt. The root is ONE missing assertion
#: and not a list of affected reads, so one arm drives the whole block.


def test_THE_VERDICT_BLOCK_DOES_NOT_QUOTE_A_PREVIOUS_RUNS_RECEIPT(
        box, tmp_path: Path):
    """A 93 WITH A PLANTED STALE RECEIPT, AND NOT ONE FIGURE OUT OF IT.

    The planted receipt is a GREEN one from another tree, which is the shape
    that misleads: every line in it reads as a pass, and its `mode:` line is
    the one the agreement check compares against. The `test.log` beside it
    carries a FAILED line, because the RED grep reads that directory too and
    inherited the same missing assertion.

    PRE-FIX RED (reverse-applied 2026-10-25): the output carried
    `TREE dead00000000000000000000000000000000dead`, `GATE lint rc=0`,
    `sum-of-exits 0`, `RED: FAILED tests/test_a_previous_run.py::test_x` and
    `*** MODE DISAGREEMENT: this wrapper decided 'FULL' ... the receipt header
    says 'LIGHT'` -- four figures and a warning about a window that ran no gate.

    MUTATION THAT REDS IT: drop the `[ "$RTREE" != "$WTREE" ]` branch (the
    quoting block runs unconditionally again), or compare `stat -c %Y "$R"`
    against this run's clock instead of the content -- a 93 leaves the old
    file's mtime untouched, so a freshness test on it answers about the
    filesystem and this arm reds on the quoted figures returning.
    """
    stale = box.out / "gates"
    stale.mkdir(parents=True)
    (stale / "receipt.txt").write_text(
        "mode: LIGHT\n"
        "reason: a PREVIOUS run's receipt, left in the output directory\n"
        "TREE dead00000000000000000000000000000000dead\n"
        "HEAD beef00000000000000000000000000000000beef\n"
        "GATE lint rc=0\nGATE test rc=0\n"
        "sum-of-exits 0\n"
        "dirty-lines 0\n"
        + "padding so the 800-byte floor is met: " + "x" * 900 + "\n")
    (stale / "test.log").write_text(
        "FAILED tests/test_a_previous_run.py::test_x - AssertionError\n")

    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_GATES_RC="93")
    #: the subject: the gates refused and wrote nothing
    assert "four_gates.sh exited 93" in out, out
    #: 638t: A REFUSAL QUOTES NO RECEIPT AT ALL, so the 93 is answered before
    #: the TREE comparison is reached (which still guards a receipt that is
    #: present on a non-refusal exit). The mutation that reds this arm now is
    #: dropping the REFUSED branch at the head of the VERDICT block.
    assert rc == 93, out
    assert "REFUSED, NO VERDICT: four_gates.sh exit 93" in out, out
    assert "nothing of it is quoted" in _flat(out), out
    #: **AND NOT ONE FIGURE OUT OF IT.** The point is not that a warning was
    #: printed; it is that the four reads below produced nothing.
    #: UNDER THE VERDICT HEADING: since 421 the run prints its own engine-free
    #: receipt's GREEN lines (a `sum-of-exits 0` among them) before it opens the
    #: window, and that is this run's precondition, not a previous run's figure.
    verdict = out.split("######## VERDICT", 1)[1]
    for quoted in ("TREE dead00000000000000000000000000000000dead",
                   "HEAD beef00000000000000000000000000000000beef",
                   "GATE lint rc=0",
                   "sum-of-exits 0",
                   "dirty-lines 0",
                   "RED: FAILED tests/test_a_previous_run.py"):
        assert quoted not in verdict, (
            f"the previous run's {quoted!r} was quoted under this run's "
            "VERDICT heading:\n" + out)
    #: the mode-agreement check is the one whose stated justification the 93
    #: falsifies (it is a witness only while it is downstream of THIS run's
    #: gates), so it must answer in neither direction.
    assert "mode agrees" not in out, out
    assert "MODE DISAGREEMENT" not in out, out


def test_THE_RECEIPT_THIS_RUN_WROTE_IS_STILL_QUOTED_WHOLE(box):
    """THE OTHER DIRECTION, so the guard is not green over a subject that
    quotes nothing at all.

    A guard arm that only asserts the refusal passes under a block that
    refuses always -- which would lose the gates, the sum-of-exits and the
    mode agreement from every green receipt this box takes.
    """
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert "is NOT this run's" not in out, out
    assert "GATE lint rc=0" in out, out
    assert "sum-of-exits 0" in out, out
    assert f"TREE {_tree(box.worktree)}" in out, out
    assert "mode agrees: this wrapper and the receipt header both say FULL" in out, out


# ============================== BRIEF 280 STEP 5: THE INSTRUMENT'S OWN NOISE
#
# `printf '%s\n' "$logs" | grep -m1 . | awk '{print $1}'` read the OLDEST entry
# of a `--tail 3000` docker-logs capture. `grep -m1` exits on its first match
# and closes the pipe under a `printf` still writing, so the shell took EPIPE
# and wrote `printf: write error: Broken pipe` into the log that certifies the
# receipt -- a line that reads like a failure in the engine and is a property of
# the reader.
#
# **IT IS REACHABLE ONLY WHERE SIGPIPE IS IGNORED, WHICH IS WHY NOBODY
# REPRODUCED IT BY HAND.** Measured on this box 2026-10-26: with the default
# disposition the writing subshell is killed by SIGPIPE and says nothing (3.7 MB
# of input, GNU grep 3.11, silent). systemd's `IgnoreSIGPIPE=yes` is the DEFAULT
# for units, and the receipt runs under a transient `systemd-run --user` unit, so
# in the only environment that matters the write returns EPIPE and bash's
# builtin printf reports it. An interactive shell on the same box cannot see the
# defect at all.


def test_280_THE_OLDEST_ENTRY_READ_WRITES_NO_NOISE_INTO_THE_CERTIFYING_LOG(
        tmp_path: Path):
    """No log text passes through a shell pipe in `start_engine` any more.

    280 replaced a `printf | grep -m1` oldest-entry read (which took EPIPE and
    wrote `printf: write error: Broken pipe` into the certifying log) with a
    `read -r` loop. 821 moved the whole serve-line read to `tools/serve_line.py`
    (the brain's end walk), so the subject holds NO capture of the log at all:
    the property is now that the read prints one line of `key=value` words and
    the shell never pipes log text.
    """
    source = TOOL.read_text()
    fn = source[source.index("start_engine() {"):
                source.index("\n}\n", source.index("start_engine() {"))]
    fn_code = [ln for ln in fn.splitlines() if not ln.lstrip().startswith("#")]
    assert not [ln for ln in fn_code if '"$logs"' in ln], fn_code
    assert [ln for ln in fn_code if '"$HERE/serve_line.py"' in ln], fn_code
    #: AND THE PIPE IS GONE FROM THE SUBJECT, which is the property the arm
    #: above cannot see (a future rewrite could reintroduce it one line down).
    #: **EXECUTABLE LINES ONLY, AND THE DENOMINATOR IS PRINTED.** The repair's
    #: own comment quotes the pre-fix line, as every comment in this tool
    #: quotes what it replaced, and a grep wider than its subject counts a pool
    #: and calls it a population (CLAUDE.md). The two surviving `grep -m1` in
    #: this file read a FILE (`"$R"`) and not a pipe, so they cannot take EPIPE;
    #: the pattern here is the piped form's.
    code = [ln for ln in source.splitlines() if not ln.lstrip().startswith("#")]
    #: THE HAZARD IS `grep -m1` AS A PIPE'S CONSUMER, which is `| grep -m1`.
    #: The other two have a FILE as stdin and pipe their OUTPUT onward, where
    #: the downstream reader drains to EOF, so no writer can take EPIPE.
    piped = [ln for ln in code if "| grep -m1" in ln]
    assert piped == [], piped
    #: THREE since 421: the engine-free receipt's TREE read, also off a FILE.
    #: FIVE since 425: its CODE-TREE and HEAD reads, off the same FILE (`"$EF_R"`).
    assert len([ln for ln in code if "grep -m1" in ln]) == 5, (
        "the count of `grep -m1` readers moved; each one is checked for "
        "whether its input is a file or a pipe",
        [ln for ln in code if "grep -m1" in ln])


def test_280_THE_SUITE_AND_THE_REPLAY_GATE_NAME_THEIR_SKIPS(tmp_path: Path):
    """**280 step 5: `-rs` ON BOTH INVOCATIONS, and the names in the gate log.**

    The perception rule is "a receipt NAMES skipped gates and why"; gates274
    ran both pytests under `-q` with no `-rs`, so the COUNTS (16 and 2) are in
    the record and the NAMES are not -- the rule met by count only. A hand
    `--collect-only` afterwards is another process and not the gate.

    Read out of the Makefile and then DRIVEN: the recipe is what the receipt
    runs (`four_gates.sh` invokes `make test`), so a stubbed run's argv would
    be an assertion about the stub -- the same reason
    `tests/test_four_gates.py`'s selector arm reads the recipe. The drive is
    one real pytest over a file with a known skip, with the recipe's own flags.
    """
    recipes = (REPO / "Makefile").read_text()
    i = recipes.index("\ntest:")
    body = recipes[i:recipes.index("\n\n", i)]
    #: 776: the suite's SHARDED invocation is `tools/test_shards.py ... -- <the
    #: pytest flags>`, a run like the others, so it is counted with them.
    invocations = [ln for ln in body.splitlines()
                   if "pytest" in ln or "tools/test_shards.py" in ln]
    #: **283 STEP 5 ADDED A THIRD LINE THAT IS NOT A RUN.** `REPLAY_GATE=0` (the
    #: receipt's LIGHT path) replaces the replay invocation with a
    #: `--collect-only` of the same selection, so the omission can carry the
    #: set's SIZE instead of a bare "omitted". `-rs` on that line would name the
    #: skips of a run that did not happen, which is a figure about nothing; the
    #: rule is about invocations that RUN tests, so the split is explicit here
    #: rather than the count being widened to 3 and the property weakened.
    runs = [ln for ln in invocations if "--collect-only" not in ln]
    collects = [ln for ln in invocations if "--collect-only" in ln]
    assert len(runs) == 3, invocations
    assert len(collects) == 1, invocations
    for ln in runs:
        assert " -rs " in ln or ln.endswith(" -rs"), ln

    #: DRIVEN, with the recipe's own flags, over a file whose skip reason is
    #: known: the one-line entry a column-0 `importorskip` leaves is the ONLY
    #: line an uncollected file ever prints (CLAUDE.md, the 34 dead arms).
    target = "tests/rules/test_perception_sev.py"
    assert (REPO / target).is_file()
    got = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rs", "-m",
         "not replay and not live", target, "-p", "no:randomly"],
        cwd=str(REPO), capture_output=True, text=True,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert "short test summary info" in got.stdout, got.stdout[-3000:]
    skipped = [ln for ln in got.stdout.splitlines() if ln.startswith("SKIPPED")]
    assert skipped, ("`-rs` printed no SKIPPED line over a file known to skip, "
                     "so the flag does not carry the names on this pytest",
                     got.stdout[-3000:])
    #: THE REASON, not only the name: "and why" is half the rule.
    assert any("opencv-python-headless" in ln for ln in skipped), skipped


# ---------------------------------------------------------------- 247
# A PRE-CHECK RUNS BEFORE ANY RECEIPT IS ARMED.
#
# The wrapper asks the same question `four_gates.sh` asks, and asks it HERE --
# before `arm_guard` and before `docker stop -t 30 qwen38-flash`. A refusal
# that arrives at the gates has already cost the outage it exists to save:
# gates246's first receipt spent about eighty minutes of FULL window, Tier A
# down, to report 40 failures in two files its span did not name.
#
# **EVERY ARM BELOW ASSERTS THE EFFECT AND NOT ONLY THE STATUS** -- `docker
# stop` and `systemd-run` ABSENT from the recorded calls -- because a refusal
# arm that checks the exit code is green under a subject that cannot fail, which
# is this file's own opening rule.


def test_THE_WRAPPER_REFUSES_AT_98_BEFORE_IT_ARMS_OR_STOPS_ANYTHING(box):
    """The 62-hour shape's whole argument, one gate earlier: the guard and the
    stop are what this script spends, so the cheap question is asked first."""
    shutil.rmtree(box.worktree / ".precheck")
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 98, out
    assert "REFUSING (exit 98): NOT CERTIFIED" in out, out
    assert "0 marker(s)" in out, out
    #: THE EFFECT. Nothing armed, nothing stopped, and the gates never called.
    assert _calls(box.calls(), "systemd-run") == [], box.calls()
    assert _calls(box.calls(), "docker stop") == [], box.calls()
    assert _calls(box.calls(), "four_gates.sh") == [], box.calls()
    assert "NOTHING HAS BEEN ARMED, STOPPED OR CREATED" in _flat(out), out


def test_A_MARKER_NAMING_ANOTHER_TREE_IS_NOT_A_CERTIFICATION(box):
    """A NAME IS A CLAIM, THE FIRST LINE IS THE EVIDENCE. A worktree copied with
    `cp -a` carries the source's markers under the source's filenames; one of
    those filenames is this tree's id only by coincidence, and a gate that
    stat'ed the name alone would read it as work that never ran here."""
    shutil.rmtree(box.worktree / ".precheck")
    _precheck_marker(box.worktree, tree="e" * 40)
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 98, out
    assert "REFUSING (exit 98): MISMATCH" in out, out
    assert "e" * 40 in out, out
    assert _calls(box.calls(), "docker stop") == [], box.calls()


def test_AN_UNREADABLE_PRECHECK_DIRECTORY_IS_NOT_AN_ABSENT_ONE(box):
    """**THE THIRD STATE.** Every fault in gates246's red receipt was a reading
    taken without establishing its subject was observable. A `.precheck/` that
    cannot be listed says nothing about whether this tree was pre-checked, so it
    gets its own word -- and it must NOT print the "0 marker(s)" denominator,
    because a count nobody could take is the convincing zero itself."""
    if os.geteuid() == 0:
        pytest.skip("root reads a 0o000 directory, so this arm's subject cannot "
                    "exist for it; the branch is driven as the repo's own user")
    d = box.worktree / ".precheck"
    d.chmod(0o000)
    try:
        rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1")
    finally:
        d.chmod(0o755)
    assert rc == 98, out
    assert "REFUSING (exit 98): UNREADABLE" in out, out
    assert "0 marker(s)" not in out, out
    assert _calls(box.calls(), "docker stop") == [], box.calls()


def test_AN_EMPTY_WR_NO_PRECHECK_IS_REFUSED_AND_NEVER_READ_AS_ABSENT(box):
    """**AN INJECTED EMPTY VALUE MUST BE DISTINGUISHABLE FROM AN ABSENT ONE.**

    This is results 246 part 4 fault 2 by name: `_gates_probe` tested
    `-n "${NIGHTLY_GATES_PROBE-}"`, which cannot tell an EMPTY override from NO
    override, so the negative control passed `""` meaning "idle" and silently
    got the live `systemctl` read -- and inside a FULL receipt that read finds
    the receipt. Here the subject is `WR_NO_PRECHECK`, the test is `+x`
    (SET-ness, which is the question), and an empty value is its OWN refusal:
    unset means "check me", empty means somebody reached for the override with
    nothing to record, and neither is the other.
    """
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1",
                  WR_NO_PRECHECK="")
    assert rc == 2, out
    assert "SET and EMPTY" in out, out
    assert _calls(box.calls(), "systemd-run") == [], box.calls()
    assert _calls(box.calls(), "docker stop") == [], box.calls()


def test_THE_OVERRIDE_WITH_A_REASON_IS_LOGGED_AND_THE_RUN_PROCEEDS(box):
    """An override that refused anyway would be a flag that reads like an escape
    hatch and is not one. Driven POSITIVE: the marker is gone, the override is
    set, and the engine really is stopped afterwards."""
    shutil.rmtree(box.worktree / ".precheck")
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1",
                  WR_NO_PRECHECK="gates247a: pre-checked at the parent commit")
    assert rc == 0, out
    assert "precheck OVERRIDDEN in the wrapper" in out, out
    assert "gates247a: pre-checked at the parent commit" in out, out
    assert _calls(box.calls(), "docker stop") != [], box.calls()


def test_A_FORWARDED_no_precheck_IS_HONOURED_AND_LEFT_IN_THE_GATES_ARGV(box):
    """**CONSUMED HERE AND THE GATES WOULD REFUSE WITH THE ENGINE ALREADY
    DOWN.** The flag is read out of the forwarded arguments and deliberately NOT
    removed from them, which is the opposite of the `--engine-outage` filter one
    block up -- there the gates REFUSE the flag under LIGHT, here they NEED it.
    A wrapper that rewrote its caller's argv in the wrong direction is the
    62-hour shape with a different cause.
    """
    shutil.rmtree(box.worktree / ".precheck")
    rc, out = box("--window-minutes", "70", "--no-precheck", "a recorded reason",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert "a recorded reason" in out, out
    argv = gates_argv(box)
    assert "--no-precheck" in argv, argv


def test_A_FORWARDED_no_precheck_WITH_NO_REASON_REFUSES_BEFORE_THE_STOP(box):
    """The gates refuse the same spelling at exit 2 -- and they would do it with
    Tier A already down and an empty output directory that `is-active` reads as
    `inactive`, indistinguishable from "still starting". Ten seconds here."""
    rc, out = box("--window-minutes", "70", "--no-precheck",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 2, out
    assert "forwarded with no reason" in out, out
    assert _calls(box.calls(), "docker stop") == [], box.calls()


def test_LIGHT_IS_PRE_CHECKED_TOO(box):
    """**A LIGHT RECEIPT STOPS NOTHING AND IS STILL A RECEIPT.** gates207,
    gates242 and gates176 were each re-run on a red a short run would have
    caught, and nothing about that is a property of the mode. The gate is above
    the mode branch on purpose, so this arm pins that it is not quietly scoped
    to FULL."""
    shutil.rmtree(box.worktree / ".precheck")
    rc, out = box(WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 98, out
    assert "NOT CERTIFIED" in out, out
    assert _calls(box.calls(), "four_gates.sh") == [], box.calls()


# ===================================================================== 323
# **A FULL RECEIPT TAKES AN OUTAGE ONLY WHERE THE ENGINE IS.**
#
# THE FACT, measured on gx10-2 2026-10-30 (receipt gates313a and the two before
# it): a FULL receipt here declared a Tier A outage it cannot take. The log read
# `NO SUCH CONTAINER qwen38-flash on this box ... TierA=000 ... this receipt took
# NO outage`, `start_engine` returned rc=3 for the same reason, the green run
# reported `engine=3`, and `hexapod-tier-a-restore.timer` was left ARMED.
#
# **AND THE PHANTOM TIMER FIRES.** Deliberately let fire on 2026-10-30 at
# 02:04:29 PDT:
#
#   Started hexapod-tier-a-restore.service - /usr/bin/docker start qwen38-flash.
#   docker: Error response from daemon: No such container: qwen38-flash
#   Main process exited, code=exited, status=1/FAILURE
#   Failed with result 'exit-code'
#
# `ActiveState=failed`, `Result=exit-code`, `ExecMainStatus=1`, and three FULL
# receipts in one day left three of them sitting in `systemctl --user --failed`,
# where the next reader takes them for a real engine failure on this box. The
# before-state is kept at `~/bench-archive/323/before-state.txt`.
#
# **THREE STATES WHERE THERE ARE THREE, AND THIS IS THE WHOLE CAUTION.** An
# ABSENT engine, a PRESENT engine stopped and restored, and a PRESENT engine that
# failed to restore are not two cases. `engine=skipped`, `engine=0` and
# `engine=<N>` must be distinguishable from each other, and collapsing the first
# into either of the others is how this shipped. The absence is asserted FROM THE
# BOX -- `docker inspect` resolving or not -- and never from a hostname.
#
# gx10-1's FULL receipts DO take a real outage with a real engine, and the arms
# below pin the PRESENT side as hard as the ABSENT one: the asymmetry is the
# point, since the same code runs on both boxes and only one has an outage to
# take.


def engine_line(out: str) -> str:
    """The ONE line the brief names, found by its own words.

    A closed count with its denominator, like `stop_line`: two of these would
    mean the decision was printed twice and the arm says so.
    """
    hits = [ln for ln in out.splitlines()
            if "engine: not on this box, no outage taken" in ln]
    assert len(hits) == 1, (
        f"expected exactly one engine-skipped line, got {len(hits)}:\n" + out)
    return hits[0]


def done_line(out: str) -> str:
    hits = [ln for ln in out.splitlines() if "######## DONE (mode=" in ln]
    assert len(hits) == 1, (
        f"expected exactly one DONE line, got {len(hits)}:\n" + out)
    return hits[0]


def test_323_A_FULL_RECEIPT_WITHOUT_THE_ENGINE_TAKES_NO_OUTAGE_AND_ARMS_NO_TIMER(box):
    """**THE DEFECT, DRIVEN THROUGH THE ENTRY POINT.**

    The assertion that matters is on the `systemd-run` stub's CALL LIST, and it
    is that the list is EMPTY: a receipt that arms nothing cannot leave a
    phantom restore unit behind, and nothing else in this file can witness that.
    An arm checking only the printed words would be green over a subject that
    still armed the timer and merely stopped saying so.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1")
    assert rc == 0, out
    lines = box.calls()
    assert lines, "no stub was called at all -- this arm's denominator is empty"

    #: (1) NO TIMER. The effect, not the sentence.
    assert _calls(lines, "systemd-run") == [], (
        "a FULL receipt on a box with no engine ARMED THE RESTORE TIMER; that "
        "timer fires `docker start qwen38-flash` against a container that has "
        "never existed here and leaves a FAILED unit behind:\n" + "\n".join(lines))
    #: (2) NOTHING WAS STOPPED, and not even attempted: the decision is taken
    #: BEFORE the stop now, where 251 decided it after.
    assert _calls(lines, "docker stop") == [], "\n".join(lines)
    #: (3) NOTHING WAS STARTED either -- `start_engine` is the half that
    #: returned rc=3 and put `engine=3` in the green run's verdict.
    assert _calls(lines, "docker start") == [], "\n".join(lines)
    #: (4) THE ONE LINE THE BRIEF NAMES, verbatim.
    assert "engine: not on this box, no outage taken" in engine_line(out)
    #: (5) and the word, which is neither 0 nor 3.
    assert "engine=skipped" in done_line(out), done_line(out)
    #: (6) THE GATES STILL RAN: this is a receipt that skipped an outage, not a
    #: receipt that refused. A subject that exited early would satisfy 1-5.
    assert _calls(lines, "four_gates.sh") != [], "\n".join(lines)


def test_323_WITH_THE_CONTAINER_PRESENT_THE_TIMER_IS_ARMED_AND_THE_ENGINE_STOPPED(box):
    """**THE COMPLEMENT, WHICH IS gx10-1, AND IT MUST NOT WEAKEN.**

    The same receipt code runs on a box with an engine and a box without one.
    The narrowing above is the kind whose complement goes unwritten, and the
    complement here is the robot's own engine: a change that stopped arming the
    timer where the engine IS present is the 62-hour outage.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    arm = _one(lines, "systemd-run ")
    stop = _one(lines, "docker stop ")
    assert arm < stop, "\n".join(lines)
    assert "/usr/bin/docker start qwen38-flash" in lines[arm], lines[arm]
    assert "GUARD ARMED" in out and "TIER A OUTAGE START" in out
    #: AND THE SKIP WORD IS NOWHERE NEAR THIS PATH.
    assert "engine: not on this box" not in out, out
    assert "engine=0" in done_line(out), done_line(out)


def test_323_THE_THREE_ENGINE_STATES_ARE_THREE_DISTINCT_WORDS(box, tmp_path: Path):
    """**THREE STATES WHERE THERE ARE THREE** -- the caution this brief is inside.

    * ABSENT: nothing was stopped, so nothing was restored -> `engine=skipped`
    * PRESENT, stopped, confirmed up -> `engine=0`
    * PRESENT, stopped, NOT confirmed up -> `engine=<N>`, here 6 (the blind
      log reader of 274 step 0a, which is a reading about the READER)

    Driven as three runs and compared as three VALUES, because the fault was a
    collapse: `engine=3` was printed on this box for an engine that was never
    there, which is the third state wearing the second's clothes.
    """
    _, absent = box(WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1")
    _, present_ok = box(WR_MODE="FULL", WR_MODE_RC="1")
    logs = _log(tmp_path, "blind323.log",
                ("2026-10-19T09:00:00.000000000Z", SERVE_TEXT))
    _, present_bad = box(WR_MODE="FULL", WR_MODE_RC="1",
                         WR_STARTED_AT="2026-10-19T12:00:00.000000000Z",
                         WR_LOG_FILE=logs)

    def word(out: str) -> str:
        return done_line(out).split("engine=")[1].rstrip(") ")

    got = (word(absent), word(present_ok), word(present_bad))
    assert got == ("skipped", "0", "6"), got
    assert len(set(got)) == 3, got
    #: AND THE SKIP WORD IS NOT A NUMBER, so no reader can sum it, compare it
    #: against 0, or quote it as an exit status.
    assert not word(absent).isdigit(), word(absent)


def test_323_THE_ENGINE_SKIPPED_CLOSE_RESETS_THE_PHANTOM_RESTORE_UNIT(box):
    """**AMENDMENT ITEM 5: the standing false alarm is swept, NAMED and COUNTED.**

    Three FULL receipts on 2026-10-30 left three failed
    `hexapod-tier-a-restore.service` units in `systemctl --user --failed`. The
    fix above stops making new ones; this sweeps the ones already there, so the
    landing's own first FULL receipt on gx10-2 ends with none.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1",
                  WR_FAILED_UNITS="hexapod-tier-a-restore.service")
    assert rc == 0, out
    lines = box.calls()
    resets = [ln for ln in lines
              if ln.startswith("systemctl ") and "reset-failed" in ln]
    assert any("hexapod-tier-a-restore.service" in ln for ln in resets), (
        "the engine-skipped close did not reset-failed the phantom restore "
        "unit:\n" + "\n".join(lines))
    #: NAMED AND COUNTED IN THE STEP LINE, because "swept some units" is the
    #: same sentence whether one or none were found.
    flat = _flat(out)
    assert "hexapod-tier-a-restore.service" in flat, out
    assert "reset-failed 1" in flat, (
        "the step line does not carry the COUNT of what it swept:\n" + out)


def test_323_THE_SWEEP_FINDING_NOTHING_SAYS_SO_AND_IS_NOT_A_SILENT_PASS(box):
    """A zero is a reading, and an absent line is not a zero.

    With no phantom unit on the box the close must still print its step line
    with a 0, so a sweep that silently stopped looking is legible.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1")
    assert rc == 0, out
    assert "reset-failed 0" in _flat(out), out


def test_323_THE_SWEEP_TOUCHES_ONLY_THE_RESTORE_UNIT_AND_ONLY_BY_NAME(box):
    """**THE BOX HAS OTHER FAILED UNITS AND THEY ARE NOT THIS RECEIPT'S.**

    Measured on gx10-2 2026-10-30T14:09Z before a line of this was written:
    `systemctl --user --failed` listed THREE units --
    `hexapod-tier-a-restore.service`, `hexapod-nightly-receipt.service` and
    `update-notifier-crash.service`. A sweep written as a blanket
    `reset-failed` would have erased two failures that are somebody's evidence,
    which is the stop-by-pattern rule one subsystem over.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1", WR_NO_CONTAINER="1",
                  WR_FAILED_UNITS=("hexapod-tier-a-restore.service "
                                   "hexapod-nightly-receipt.service "
                                   "update-notifier-crash.service"))
    assert rc == 0, out
    resets = [ln for ln in box.calls()
              if ln.startswith("systemctl ") and "reset-failed" in ln]
    assert resets, "nothing was reset at all"
    for ln in resets:
        assert "hexapod-tier-a-restore." in ln, (
            "the sweep reset a unit that is not the receipt's restore guard:\n"
            + "\n".join(resets))
    assert "reset-failed 1" in _flat(out), out


def test_323_THE_ENGINE_PRESENT_PATH_TAKES_NO_SWEEP_AT_ITS_CLOSE(box):
    """**ITS ABSENCE ON THE ENGINE-PRESENT BRANCH, and the discriminator is
    WHERE the call sits -- not whether one exists.**

    `arm_guard` has always run `systemctl --user reset-failed <guard>.service`
    BEFORE arming, so an arm asserting "no reset-failed anywhere" would be red
    on the correct subject. The sweep is a step of the CLOSE: on the
    engine-present path every `reset-failed` recorded must precede the stop,
    and the close's own step line must be absent.
    """
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1",
                  WR_FAILED_UNITS="hexapod-tier-a-restore.service")
    assert rc == 0, out
    lines = box.calls()
    stop = _one(lines, "docker stop ")
    late = [i for i, ln in enumerate(lines)
            if i > stop and ln.startswith("systemctl ") and "reset-failed" in ln]
    assert late == [], (
        "a reset-failed ran AFTER the stop on the engine-present path, so the "
        "engine-skipped close's sweep is reachable where the engine is real:\n"
        + "\n".join(lines))
    assert "engine-skipped close" not in out, out


def test_323_THE_ENGINE_NAME_IS_THE_ONE_THE_LIVE_ARGV_TOOL_RESOLVES():
    """**THE NAME HAS THREE READERS AND ONE SOURCE (323, then 399).**

    Until 399 the three spelled one literal and this arm held them equal; after
    395's swap all three were equally wrong. Now `tools/quiet_gate.py` (the
    live-argv read), `tools/four_gates.sh` (the `tier-a` token) and this wrapper
    (the outage) each read `BRAIN_ENGINE_CONTAINER` through `tools/engine_pin.py`,
    and none of them carries a name of its own.
    """
    wrapper = TOOL.read_text()
    gates = (REPO / "tools/four_gates.sh").read_text()
    live = (REPO / "tools/quiet_gate.py").read_text()
    assert re.search(r'^ENGINE_NAME=\$\(python3 "\$HERE/engine_pin\.py"\)', wrapper, re.M)
    assert re.search(r'^ENGINE_NAME=\$\(python3 "\$HERE/engine_pin\.py"\)', gates, re.M)
    assert re.search(r'tier-a\|tiera\)\s*_name="\$ENGINE_NAME"', gates)
    assert '"engine_pin.py"' in live and "DEFAULT_CONTAINER" not in live
    for text in (wrapper, gates, live):
        assert "qwen38-flash" not in text


def test_323_THE_DECISION_IS_READ_FROM_THE_BOX_AND_NOT_FROM_A_HOSTNAME():
    """**A SOURCE ARM, because the wrong implementation is the plausible one.**

    "gx10-2 has no engine" is true today and is not the subject: the subject is
    whether `docker inspect` resolves. A receipt keyed on a hostname reads
    wrongly the day a container is created here, and reads wrongly on gx10-1 the
    day its own container is recreated under another name.
    """
    code = [ln for ln in TOOL.read_text().splitlines()
            if not ln.lstrip().startswith("#")]
    for word in ("hostname", "uname -n", "gx10-1", "gx10-2", "HOSTNAME"):
        assert not any(word in ln for ln in code), (
            f"{word!r} appears in an executable line of the wrapper; the engine's "
            "presence is a reading of the box, never of its name:\n"
            + "\n".join(ln for ln in code if word in ln))
    #: AND THE READING EXISTS, positively: an arm that only forbids a spelling
    #: is green over a subject that reads nothing at all.
    assert any("ENGINE_HERE=yes" in ln for ln in code), \
        "nothing in the wrapper ever decides the engine IS here"


# ========================= 353: TWO HEADERS SAY WHAT THE CODE DOES ==========


def _comment_text(lines: list[str]) -> str:
    """Comment lines with their `#`/`#:` prefix dropped, whitespace collapsed."""
    return " ".join(" ".join(re.sub(r"^\s*#:?\s?", "", ln) for ln in lines).split())


def test_353_FOUR_GATES_HEADER_SAYS_THIS_PARSER_REFUSES_FORCE_WINDOW(box):
    """`four_gates.sh`'s usage header said this wrapper PASSES `--force-window`.
    This wrapper's own argument check REFUSES it at exit 2 before anything is
    armed or stopped, and accepts no other flag for a forced window. Driven
    here, then the header is held to what was driven. FAILS on the pre-353
    header, which carried the false sentence."""
    rc, out = box("--window-minutes", "70", "--force-window", "because",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 2, out
    assert "REFUSING: --force-window is in the forwarded arguments" in out, out
    assert box.calls() == [], box.calls()

    head: list[str] = []
    for ln in (REPO / "tools/four_gates.sh").read_text().splitlines()[1:]:
        if not ln.startswith("#"):
            break
        head.append(ln)
    text = _comment_text(head)
    assert "window_receipt.sh passes it" not in text, text[:700]
    assert ("tools/window_receipt.sh accepts NO flag for a forced window: it "
            "REFUSES --force-window at exit 2, before anything is armed or "
            "stopped") in text, text[:700]


def test_353_THE_ROOT_DERIVATION_IS_CITED_BY_TEXT_AND_THE_TEXT_EXISTS():
    """The citation of the gates' repo-root derivation rotted twice by line
    number (`four_gates.sh:154-155` while the code sat at 177, then 199). The
    derivation is top-level code in NO function in either file, so it is cited
    by its text: that text must be a whole line of BOTH cited files, and the
    citation must carry no `file:<line>`. FAILS on the pre-353 comment."""
    src = TOOL.read_text().splitlines()
    start = next((i for i, ln in enumerate(src)
                  if "Derived the way `tools/four_gates.sh` and" in ln), None)
    assert start is not None, "the citation is gone or still carries a line number"
    para: list[str] = []
    for ln in src[start:]:
        if not ln.startswith("#:") or ln.strip() == "#:":
            break
        para.append(ln)
    text = _comment_text(para)
    assert not re.search(r"(four_gates|arm_watcher)\.sh:\d", text), text
    m = re.search(r"the line `([^`]+)`", text)
    assert m, text
    cited = m.group(1)
    for name in ("four_gates.sh", "arm_watcher.sh"):
        lines = [ln.strip() for ln in (REPO / "tools" / name).read_text().splitlines()]
        assert cited in lines, (name, cited)


# =================== 421: THE FULL RECEIPT FITS ITS WINDOW
#
# 414's receipt (2026-11-09, gx10-1): quiet gate 21:31:19Z, docker stop
# 21:31:32Z, ~107 minutes of gates in the window under a typed 90-minute guard,
# the guard's docker start at 23:01:33Z under the running gates, Tier A down 99
# minutes and two of Ryan's turns unanswered. Every arm below is seen to fail on
# origin/main 9f78818b: there the window opens without any engine-free receipt,
# at any hour, with a typed guard, and runs the four gates in it.


def _stopped(box) -> bool:
    return bool(_calls(box.calls(), "docker stop"))


def _armed(box) -> bool:
    return bool(_calls(box.calls(), "systemd-run"))


def test_421_THE_WINDOW_REFUSES_WITHOUT_A_GREEN_ENGINE_FREE_RECEIPT(box):
    (box.out / "engine-free" / "receipt.txt").unlink()
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert "were not run green FIRST" in _flat(out), out
    assert "--phase engine-free" in out, out
    assert not _stopped(box) and not _armed(box), box.calls()
    assert not _calls(box.calls(), "four_gates.sh"), box.calls()


@pytest.mark.parametrize("spoil", ["red-clock-span", "other-tree", "no-phase-line", "no-end"])
def test_421_A_SPOILED_ENGINE_FREE_RECEIPT_IS_NOT_A_GREEN_ONE(box, spoil):
    r = box.out / "engine-free" / "receipt.txt"
    if spoil == "red-clock-span":
        _engine_free_receipt(box.out, _tree(box.worktree), red="test-clock-span")
    elif spoil == "other-tree":
        _engine_free_receipt(box.out, "dead" * 10)
    elif spoil == "no-phase-line":
        r.write_text("\n".join(ln for ln in r.read_text().splitlines()
                               if not ln.startswith("phase:")) + "\n")
    else:
        r.write_text("\n".join(ln for ln in r.read_text().splitlines()
                               if not ln.startswith("RECEIPT end")) + "\n")
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert not _stopped(box) and not _armed(box), box.calls()


def test_421_THE_WINDOW_PHASE_RUNS_ONLY_THE_WINDOW_GATES_INTO_OUT_GATES(box):
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    gates = box.calls()[_one(box.calls(), "four_gates.sh")].split()
    assert gates[1:3] == ["--phase", "window"], gates
    assert gates[-1] == str(box.out / "gates"), gates
    assert "engine-free phase GREEN for tree" in out, out


def test_421_THE_GUARD_IS_DERIVED_AND_ASSERTED_ABOVE_THE_CEILING_BEFORE_THE_STOP(box):
    rc, out = box(guard_min="derive", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    armed = lines[_one(lines, "systemd-run")]
    #: nothing measured under this HOME: gates FALLBACK 600 s -> ceiling 750 s,
    #: load FALLBACK 558 s, so the guard is exactly 750 + 558 + 600 = 1908 s (no floor)
    assert "--on-active=32min" in armed, armed
    assert "guard 1908s > unit ceiling 1608s > gates ceiling 750s: asserted" in out, out
    budget = (box.out / "window-budget.txt").read_text()
    for key in ("gates_s 600", "load_s 558", "ceiling_s 750", "unit_s 1608", "guard_s 1908"):
        assert key in budget, budget
    assert out.index("asserted") < out.index("TIER A OUTAGE START"), out


def test_421_THE_GUARD_COMES_FROM_THE_MEASURED_ARCHIVE(box, tmp_path: Path):
    """A 414-sized archive: two replay invocations of 1000 s and 1100 s (an
    exaggeration, kept from when a floor could hide the arithmetic) and a 600 s load."""
    d = tmp_path / "bench-archive" / "414" / "gates414" / "gates"
    d.mkdir(parents=True)
    (d / "receipt.txt").write_text("mode: FULL\nRECEIPT start 2026-11-09T21:31:40Z\n")
    for name in ("test.log", "test-orders.log"):
        (d / name).write_text("--- the replay gate, alone ---\n"
                              f"5 passed in {1000 if name == 'test.log' else 1100}.0s\n")
    (tmp_path / "bench-archive" / "414" / "gates414.log").write_text(
        "2026-11-09T23:10:24.000Z   TierA 200 after ~600s; serve-line read\n")
    rc, out = box(guard_min="derive", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    #: ceiling ceil(2100 * 1.25) = 2625; guard 2625 + 600 + 600 = 3825, no floor
    budget = (box.out / "window-budget.txt").read_text()
    assert "ceiling_s 2625" in budget and "load_s 600" in budget, budget
    assert "unit_s 3525" in budget and "guard_s 3825" in budget, budget


def test_421_A_TYPED_GUARD_BELOW_THE_DERIVED_ONE_IS_REFUSED_BEFORE_THE_STOP(box):
    rc, out = box(guard_min="20", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 92, out
    assert "is BELOW the derived minimum" in out, out
    assert not _stopped(box) and not _armed(box), box.calls()


def test_421_A_GUARD_NOT_ABOVE_THE_HANDED_IN_ARM_CEILING_IS_REFUSED(box):
    rc, out = box(guard_min="derive", WR_MODE="FULL", WR_MODE_RC="1",
                  WR_ARM_CEILING_S="6407")
    assert rc == 92, out
    assert "is NOT above the ceiling this run was" in _flat(out), out
    assert not _stopped(box) and not _armed(box), box.calls()
    rc, out = box(guard_min="derive", WR_MODE="FULL", WR_MODE_RC="1",
                  WR_ARM_CEILING_S="1608")
    assert rc == 0, out
    assert "guard 1908s > arm_watcher's ceiling 1608s (handed in)" in out, out


def test_421_THE_ENGINE_FREE_PHASE_STOPS_NOTHING_AT_ANY_HOUR(box):
    (box.out / "engine-free" / "receipt.txt").unlink()
    (box.out / "engine-free").rmdir()
    rc, out = box("--engine-outage", "tier-a", "--phase", "engine-free",
                  guard_min="derive", WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert not _stopped(box) and not _armed(box), box.calls()
    gates = box.calls()[_one(box.calls(), "four_gates.sh")].split()
    assert gates[1:3] == ["--phase", "engine-free"], gates
    assert "--engine-outage" not in gates, gates
    assert gates[-1] == str(box.out / "engine-free"), gates
    assert (box.out / "engine-free.stdout").exists()
    assert "phase=engine-free" in out and "engine=na" in out, out


def test_421_LIGHT_REFUSES_A_PHASE(box):
    rc, out = box("--phase", "engine-free", WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 2, out
    assert not _calls(box.calls(), "four_gates.sh")


# ====================================================================== 399
#: THE ENGINE'S NAME COMES FROM THE PIN. Before 399 this file spelled the Qwen
#: container, so after a swap a FULL receipt stopped nothing and its guard
#: started the old engine beside the new one (395 phase P).


def test_399_FULL_STOPS_AND_GUARDS_THE_PINNED_ENGINE(box, tmp_path):
    pin = tmp_path / "gemma.env"
    pin.write_text("BRAIN_TOKEN=decoy\nBRAIN_ENGINE_CONTAINER=gemma4-a4b\n")
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1", BRAIN_ENV_FILE=str(pin))
    assert rc == 0, out
    lines = box.calls()
    armed = next(ln for ln in lines if ln.startswith("systemd-run "))
    assert armed.endswith("/usr/bin/docker start gemma4-a4b"), armed
    assert "docker stop -t 30 gemma4-a4b" in lines, lines
    assert not any("qwen38-flash" in ln for ln in lines), lines
    assert "engine pin: gemma4-a4b" in out, out
    assert "decoy" not in out


def test_399_NO_PIN_REFUSES_BEFORE_ANYTHING_IS_ARMED_OR_STOPPED(box, tmp_path):
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1",
                  BRAIN_ENV_FILE=str(tmp_path / "absent.env"))
    assert rc == 89, out
    assert "NOTHING HAS BEEN ARMED OR STOPPED" in out, out
    lines = box.calls()
    assert not any(ln.startswith(("docker", "systemd-run", "four_gates")) for ln in lines), lines


def test_399_AN_EMPTY_PIN_IS_A_BOX_WITH_NO_ENGINE_AND_NOTHING_IS_STOPPED(box, tmp_path):
    pin = tmp_path / "none.env"
    pin.write_text("BRAIN_ENGINE_CONTAINER=\n")
    rc, out = box("--window-minutes", "70", WR_MODE="FULL", WR_MODE_RC="1",
                  BRAIN_ENV_FILE=str(pin))
    assert "engine presence: no" in out, out
    lines = box.calls()
    assert not any(ln.startswith(("docker stop", "docker start", "systemd-run"))
                   for ln in lines), lines


# =================== 425: NO RE-PHASE ON A DOCS-ONLY COMMIT
#
# 421's window refused (exit 99) unless the engine-free receipt's TREE was this
# run's TREE, and `arm_watcher.sh` wants origin/main an ancestor of HEAD -- so a
# docs-only commit on origin between the phases forced a rebase and 105 min of
# engine-free gates again. And the engine-free unit's done ref was never
# released: 399's, 414's and 421's receipts each needed `--release-window` by
# hand. Every arm below is seen to fail on origin/main fa4295c3.


@pytest.mark.parametrize("rel", ["docs/tasks/999-a-note.md", "bench/999/raw.txt"])
def test_425_A_DOCS_ONLY_COMMIT_BETWEEN_THE_PHASES_PASSES_THE_TREE_CHECK(box, rel):
    before_tree, before_code = _tree(box.worktree), _code_tree(box.worktree)
    _commit(box.worktree, rel, "a docs-only commit landed on origin between the phases\n")
    assert _tree(box.worktree) != before_tree
    assert _code_tree(box.worktree) == before_code
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert "MATCHED on the code tree; the full trees differ only under docs/ or bench/" in out, out
    #: BOTH trees of BOTH sides are in the log.
    assert f"engine-free TREE {before_tree} CODE-TREE {before_code}" in out, out
    assert f"this run           TREE {_tree(box.worktree)} CODE-TREE {before_code}" in out, out
    assert _calls(box.calls(), "four_gates.sh"), box.calls()


def test_425_A_ONE_LINE_CODE_CHANGE_FAILS_THE_TREE_CHECK(box):
    before_code = _code_tree(box.worktree)
    _commit(box.worktree, "tools/window_cost.py", "# one line of code\n", append=True)
    after_code = _code_tree(box.worktree)
    assert after_code != before_code
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert (f"its CODE-TREE is '{before_code}', this run's is '{after_code}' -- code "
            "changed between the phases") in _flat(out), out
    assert not _stopped(box) and not _armed(box), box.calls()
    assert not _calls(box.calls(), "four_gates.sh"), box.calls()


def test_425_A_PRE_425_RECEIPT_WITH_NO_CODE_TREE_STILL_NEEDS_THE_FULL_TREE(box):
    tree = _tree(box.worktree)
    _engine_free_receipt(box.out, tree, head=_head(box.worktree))
    _commit(box.worktree, "docs/x.md", "docs\n")
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert "matching on the full TREE" in out, out


def _origin(box, tmp_path: Path) -> tuple[Path, dict[str, str]]:
    """A LOCAL bare origin for the fake worktree, holding four take refs: the
    engine-free unit's done ref (this box, on the receipt's HEAD) and three that
    must survive -- the window's own RUNNING ref (which is also how the wrapper
    learns which box it is: the box holding a window on this HEAD), the other
    box's done ref on the same commit, and this box's done ref on ANOTHER
    commit. Nothing here can reach the real origin: the worktree's only remote
    is this directory."""
    bare = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    w = box.worktree
    _git(w, "remote", "add", "origin", str(bare))
    _git(w, "push", "-q", "origin", "main")
    head = _head(w)
    other = _git(w, "-c", "user.email=t@t", "-c", "user.name=t", "commit-tree",
                 "-p", head, "-m", "another receipt's commit", "HEAD^{tree}")
    refs = {
        "ef_done": "refs/push-take/receipt-done-boxA-1900000000",
        "own_window": "refs/push-take/receipt-boxA-1900000600",
        "peer_done": "refs/push-take/receipt-done-boxB-1900000000",
        "other_done": "refs/push-take/receipt-done-boxA-1900001200",
    }
    for key, ref in refs.items():
        _git(w, "push", "-q", "origin", f"{other if key == 'other_done' else head}:{ref}")
    return bare, refs


def _remote_refs(bare: Path) -> set[str]:
    out = _git(bare, "for-each-ref", "--format=%(refname)", "refs/push-take/")
    return set(out.split())


@pytest.mark.parametrize("gates_rc", ["0", "1"], ids=["green", "red"])
def test_425_THE_WINDOW_RELEASES_THE_ENGINE_FREE_DONE_REF_GREEN_OR_RED(box, tmp_path, gates_rc):
    bare, refs = _origin(box, tmp_path)
    assert _remote_refs(bare) == set(refs.values())
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1", WR_GATES_RC=gates_rc)
    assert _calls(box.calls(), "four_gates.sh"), out
    assert f"four_gates={gates_rc}" in out, out
    #: THE CONSUMED ONE IS GONE, AND ONLY IT.
    assert _remote_refs(bare) == {refs["own_window"], refs["peer_done"], refs["other_done"]}, out
    assert f"ENGINE-FREE DONE REF RELEASED  {refs['ef_done']}" in out, out
    assert out.count("ENGINE-FREE DONE REF RELEASED") == 1, out
    #: logged before the run's DONE line, inside the run's own record
    assert out.index("ENGINE-FREE DONE REF RELEASED") < out.index("######## DONE"), out


def test_425_A_REFUSED_WINDOW_RELEASES_NOTHING(box, tmp_path):
    """The window never consumed a receipt it refused, so the ref is left."""
    bare, refs = _origin(box, tmp_path)
    _commit(box.worktree, "tools/window_cost.py", "# code\n", append=True)
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert _remote_refs(bare) == set(refs.values()), out


def test_425_WITH_NO_WINDOW_OF_ITS_OWN_ON_ORIGIN_NOTHING_IS_RELEASED(box, tmp_path):
    """The box is read from origin -- the box holding a window on this HEAD --
    never from a hostname (323's source arm). With no such window the wrapper
    cannot say which done refs are its own, so it releases none and says so."""
    bare, refs = _origin(box, tmp_path)
    _git(box.worktree, "push", "-q", "origin", "--delete", refs["own_window"])
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert _remote_refs(bare) == {refs["ef_done"], refs["peer_done"], refs["other_done"]}, out
    assert "NOT RELEASED: no window take ref at origin on this run's HEAD" in _flat(out), out


# ====================================================================== 638t
#: A REFUSED GATE READ AS A GREEN UNIT. The engine-free phase was armed a second
#: time with a base directory whose `engine-free/` already held the previous
#: run's files. `four_gates.sh` refused correctly (exit 93, "ALREADY HOLDS"),
#: and this wrapper then printed the OLD receipt's size as "a GREEN-path
#: figure", quoted its gates (same commit, so the same TREE line passed the
#: whose-receipt check), wrote its DONE line and EXITED 0 -- so the unit read
#: `result=success`. The fixture's default state is exactly that base
#: directory: `out/engine-free/receipt.txt` is a green receipt for THIS tree.


def test_638t_A_PRE_FILLED_BASE_DIRECTORY_ENDS_THE_UNIT_NON_ZERO_AND_SAYS_REFUSED(box):
    old = box.out / "engine-free" / "receipt.txt"
    assert old.is_file() and f"TREE {_tree(box.worktree)}" in old.read_text()
    rc, out = box("--phase", "engine-free", guard_min="derive",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_GATES_RC="93")
    assert "four_gates.sh exited 93" in out, out
    #: the subject: the unit's result is not success
    assert rc == 93, out
    refused = [ln for ln in out.splitlines() if "REFUSED" in ln and "93" in ln]
    assert refused, out
    assert "ALREADY HOLDS" in refused[-1] or "already holds" in refused[-1], refused
    #: and the previous run's receipt is not presented as this run's verdict
    verdict = out.split("######## VERDICT", 1)[1]
    assert "GREEN-path" not in verdict, verdict
    assert "GATE lint exit 0" not in verdict, verdict
    assert "sum-of-exits" not in verdict, verdict


@pytest.mark.parametrize("gates_rc,word", [("1", "RED"), ("94", "REFUSED"),
                                           ("98", "REFUSED"), ("97", "VOID"),
                                           #: 647: the uv-cache refusal, and NETWORK
                                           ("88", "REFUSED"), ("87", "NETWORK")])
def test_638t_EVERY_NON_ZERO_GATE_EXIT_ENDS_THE_WRAPPER_NON_ZERO(box, gates_rc, word):
    rc, out = box("--phase", "engine-free", guard_min="derive",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_GATES_RC=gates_rc)
    assert f"four_gates.sh exited {gates_rc}" in out, out
    assert rc == int(gates_rc), out
    #: the wrapper's own last heading (stderr is interleaved into `out`)
    last = [ln for ln in out.splitlines() if "########" in ln][-1]
    assert word in last and f"four_gates={gates_rc}" in last, last
    #: 647: the CLASS is the heading's first word, not a word anywhere in its reason
    assert f"######## {word} (four_gates={gates_rc}" in last, last


def test_638t_A_GREEN_GATE_STILL_ENDS_ZERO(box):
    (box.out / "engine-free" / "receipt.txt").unlink()
    (box.out / "engine-free").rmdir()
    rc, out = box("--phase", "engine-free", guard_min="derive",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert "REFUSED" not in out.split("######## VERDICT", 1)[1], out


# ====================================================================== 647
#: THE REPLAY'S OVERLAYS ARE CHECKED BEFORE THE ENGINE IS STOPPED. The window
#: phase runs `make test-replay`, whose arms resolve `deploy/perception.service`'s
#: `--with` pins offline from the uv cache; a gap found after the stop would cost
#: the outage and then end red, so the wrapper asks `make uv-cache-check` first.


def test_647_A_REPLAY_CACHE_GAP_REFUSES_88_BEFORE_THE_GUARD_AND_THE_STOP(box):
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1", WR_UVC_RC="1")
    assert rc == 88, out
    lines = box.calls()
    check = _one(lines, "make uv-cache-check")
    assert "UV_CACHE_REPLAY=1" in lines[check], lines[check]
    assert not _calls(lines, "systemd-run "), lines
    assert not _calls(lines, "docker stop "), lines
    assert not _calls(lines, "four_gates.sh"), lines
    refused = [ln for ln in out.splitlines() if "REFUSING (exit 88)" in ln]
    assert len(refused) == 1, out
    assert "tensorrt-cu13-bindings==11.3.0.99" in refused[0], refused
    assert "make uv-cache-fill" in refused[0], refused
    assert "NOTHING HAS BEEN ARMED OR STOPPED" in out


def test_647_THE_REPLAY_CACHE_CHECK_PRECEDES_THE_GUARD_ON_A_GREEN_WINDOW(box):
    rc, out = box("--window-minutes", "70", "--engine-outage", "tier-a",
                  WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    lines = box.calls()
    check = _one(lines, "make uv-cache-check")
    assert check < _one(lines, "systemd-run ") < _one(lines, "docker stop "), lines


def test_647_LIGHT_AND_THE_ENGINE_FREE_PHASE_DO_NOT_ASK_THE_REPLAY_QUESTION(box):
    rc, out = box(WR_MODE="LIGHT", WR_MODE_RC="0")
    assert rc == 0, out
    assert not _calls(box.calls(), "make "), box.calls()


# ============================================================ 776
#: THE WINDOW'S PRECONDITION READS FOUR_GATES.SH'S FULL LIST. 776's first FULL on
#: gx10-1 ran a green engine-free phase (lint, test, test-overlay, test-clock-span)
#: and the window refused it at 99 -- "GATE test-orders is not 'exit 0'" -- from a
#: list of its own that still named the two gates 776 moved to the nightly.
def test_776_THE_NEW_ENGINE_FREE_GATES_GREEN_OPEN_THE_WINDOW(box):
    _engine_free_receipt(box.out, _tree(box.worktree), code_tree=_code_tree(box.worktree),
                         head=_head(box.worktree), gates=ENGINE_FREE_GATES)
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 0, out
    assert "engine-free phase GREEN for tree" in out, out


def test_776_AN_ENGINE_FREE_RECEIPT_WITHOUT_TEST_CLOCK_SPAN_IS_REFUSED(box):
    _engine_free_receipt(box.out, _tree(box.worktree), code_tree=_code_tree(box.worktree),
                         head=_head(box.worktree), gates=["lint", "test", "test-overlay"])
    rc, out = box(WR_MODE="FULL", WR_MODE_RC="1")
    assert rc == 99, out
    assert "GATE test-clock-span is not 'exit 0'" in _flat(out), out
    assert not _stopped(box) and not _armed(box), box.calls()


def test_776_THE_LIST_IS_FOUR_GATES_OWN():
    """One owner: the window asks `four_gates.sh --full-gate-list`; the gate loop
    runs the same variable; neither script spells the list a second time."""
    got = subprocess.run(["bash", str(REPO / "tools/four_gates.sh"), "--full-gate-list"],
                         capture_output=True, text=True, timeout=30)
    assert got.returncode == 0 and got.stdout.split() == ["lint", "test", "test-clock-span"], got
    wr = TOOL.read_text()
    assert "four_gates.sh\" --full-gate-list" in wr, "the window does not ask four_gates"
    assert "test-orders test-clock" not in wr and "lint test test-orders" not in wr

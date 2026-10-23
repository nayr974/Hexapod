#!/usr/bin/env bash
# ARM A LONG-RUNNING JOB SO IT CANNOT BE BLINDED AT THE KEYBOARD.
#
# Usage:
#   tools/arm_watcher.sh --task <N> --unit <name> --ceiling <seconds> [--log <path>] \
#                        [--workdir <abs dir>] -- <command> [args...]
#       Start <command> as a transient --user unit, capture BOTH streams to the log,
#       print the unit, the log path and the FIRST LOG LINE, then return.
#
#   tools/arm_watcher.sh --status --unit <name> [--task <N>] [--log <path>]
#       Read the outcome: RUNNING, DONE, LOST MEASUREMENT, or NO LOG.
#
# **WHY THIS FILE EXISTS.** Both boxes know the rules it enforces and both broke them
# at the moment of typing, three times each in one week (task 192's brief):
#
#   * gx10-1 armed a watcher with `> /dev/null 2>&1 &` -- the third instance in its
#     own notes -- so the thing that was supposed to record the run recorded nothing,
#     and a killed watcher and a quiet night printed the same file.
#   * The nine-day waiter (2026-09-27): `until grep -q ...; do sleep 15; done` polling
#     a log that never carried the string, from 2026-09-18, because nothing bounded it
#     and nothing read its death.
#   * gates188 and the 31-hour unread DONE (2026-10-08): a watcher that was correct
#     and woke nobody.
#
# A rule did not stop any of them. So the blinding forms are made UNREACHABLE here:
#
# (1) **THE STREAMS ARE THE UNIT'S PROPERTY, NOT THE COMMAND'S.** `StandardOutput=` and
#     `StandardError=` are set on the transient unit and both point at the same file.
#     No argument can move them, because the command never reaches a shell.
#
# (2) **THE COMMAND IS EXEC'D, NEVER `sh -c`'d.** This is the load-bearing half of (1).
#     A `>` or a `2>&1` or a trailing `&` inside <command> is then an ORDINARY ARGV
#     WORD handed to the program, not a redirection -- `foo > /dev/null` runs `foo`
#     with the literal arguments `>` and `/dev/null` and its output still lands in the
#     log. The gx10-1 form cannot do what it did. It is also why `--` is mandatory.
#
# (3) **THE CEILING IS SYSTEMD'S, NOT A LOOP'S.** `RuntimeMaxSec=` on the unit, so a
#     job past its ceiling is killed by the manager and reported `timeout` even if
#     every watcher, shell and session that armed it has died. A ceiling held in a
#     `sleep` loop dies with the loop, which is the nine-day waiter's whole mechanism.
#
# (4) **THE TERMINAL LINE IS WRITTEN BY THE UNIT'S OWN `ExecStopPost`**, which systemd
#     runs on EVERY exit including SIGKILL and the ceiling. `DONE` and
#     `LOST MEASUREMENT` are therefore written by the dying unit rather than by a
#     reader who may never come -- and the two are distinguishable in the morning,
#     which is the 130 s4.2 rule ("a killed watcher and a quiet night are identical
#     otherwise, and only one is a result").
#
# (5) **THE LOG LIVES UNDER `~/bench-archive/<task>/`, ASSERTED**, never in the
#     worktree: a live writer's file in the tree gets `git add`ed mid-write, survives
#     a rebase as a replaced inode, and then blocks the next checkout (task 130 s4.3).
#     A path outside that root is REFUSED rather than relocated.
#
# (6) **AN ABSOLUTE PATH AND AN EXPLICIT `WorkingDirectory`.** `systemd-run --user`
#     does NOT inherit the caller's cwd: on 2026-10-13 gates157 died 0.0 s in, exit
#     127, `No such file or directory`, from a relative path -- and `--collect` then
#     reaped the unit, so `is-active` read `inactive` over an empty directory, which
#     is indistinguishable from "still starting".
#
# (7) **THE FIRST LOG LINE IS READ BEFORE THIS RETURNS.** A unit is not called started
#     because `systemd-run` exited 0; it is called started when its own output says so.
set -uo pipefail

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=${ARM_WATCHER_REPO:-$(cd -- "$HERE/.." && pwd -P)}
#: The archive root is overridable ONLY for the tests, which must not write into the
#: real one. It is still asserted absolute, so an override cannot smuggle a relative
#: path past clause (5).
ARCHIVE=${ARM_WATCHER_ARCHIVE:-$HOME/bench-archive}
SYSTEMD_RUN=${ARM_WATCHER_SYSTEMD_RUN:-systemd-run}
#: 240: the take/release routes' owner, overridable FOR THE TESTS and for the
#: reason the two stubs above are. **A suite that did not override this pushed
#: nine live take refs to the real origin on 2026-10-23**, where they would
#: have refused the other box for the length of their ceilings -- the same
#: hazard `test_push_gate.py`'s hold-record fixture was built to close, in the
#: one direction nothing had closed it: not a file under `$HOME`, but a ref on
#: a shared remote. Found by running the tests and then looking at origin,
#: which is the only place it is visible.
PUSH_GATE=${ARM_WATCHER_PUSH_GATE:-$REPO/tools/push_gate.sh}
SYSTEMCTL=${ARM_WATCHER_SYSTEMCTL:-systemctl}
#: How long to wait for the unit's first output line before giving up on clause (7).
FIRST_LINE_WAIT_S=${ARM_WATCHER_FIRST_LINE_WAIT_S:-20}

say() { printf '%s\n' "$*"; }
die() { printf '%s\n' "$*" >&2; exit "${2:-2}"; }

TASK="" UNIT="" CEILING="" LOG="" WORKDIR="" MODE=arm TAKE_REF=""
CMD=()
while [ $# -gt 0 ]; do
  case "$1" in
    --task)    TASK="${2-}"; shift 2 || die "--task needs a value" ;;
    --unit)    UNIT="${2-}"; shift 2 || die "--unit needs a value" ;;
    --ceiling) CEILING="${2-}"; shift 2 || die "--ceiling needs a value" ;;
    --log)     LOG="${2-}"; shift 2 || die "--log needs a value" ;;
    --workdir) WORKDIR="${2-}"; shift 2 || die "--workdir needs a value" ;;
    --status)  MODE=status; shift ;;
    --end)     MODE=end; shift ;;
    #: 240: the window take ref to release, passed by the unit's own
    #: `ExecStopPost=` as a plain argument. NOT recomputed here: the expiry
    #: is in the name, this process does not know when the arm happened, and
    #: a second derivation of the name would be a second place for it to
    #: drift from `push_gate.sh`'s.
    --take-ref) TAKE_REF=${2:-}; shift 2 ;;
    --)        shift; CMD=("$@"); break ;;
    *)         die "unknown argument: $1 (the command goes after --)" ;;
  esac
done

test -n "$UNIT" || die "--unit is required"
case "$UNIT" in
  *[!A-Za-z0-9_.-]*) die "--unit must be a bare unit name, got: $UNIT" ;;
esac

#: THE LOG PATH IS DERIVED BY DEFAULT AND ASSERTED EITHER WAY (clause 5).
if [ -z "$LOG" ]; then
  test -n "$TASK" || die "--task is required unless --log is given"
  LOG="$ARCHIVE/$TASK/$UNIT.log"
fi
case "$ARCHIVE" in /*) ;; *) die "the archive root must be absolute, got: $ARCHIVE" ;; esac
case "$LOG" in
  /*) ;;
  *) die "--log must be an absolute path, got: $LOG" ;;
esac
#: Compared after resolving `..`, so `$ARCHIVE/192/../../repos/x` cannot pass a
#: prefix test. The parent must exist for the comparison to be about a real path.
LOG_DIR=$(dirname -- "$LOG")
mkdir -p -- "$LOG_DIR" 2>/dev/null
LOG_DIR_REAL=$(cd -- "$LOG_DIR" 2>/dev/null && pwd -P) ||
  die "the log's directory does not exist and could not be made: $LOG_DIR"
LOG="$LOG_DIR_REAL/$(basename -- "$LOG")"
case "$LOG/" in
  "$ARCHIVE"/*) ;;
  *) die "REFUSING: the log must live under $ARCHIVE (a live writer's file does not
  live in the worktree -- task 130 s4.3). Got: $LOG" 5 ;;
esac
#: NO WHITESPACE IN THE LOG PATH. It is passed to systemd as part of an `ExecStopPost=`
#: line, which systemd splits on spaces with its own quoting rules and not the shell's.
#: Refused here rather than quoted, because a quoting scheme that has to be right in
#: two parsers at once is how the FIRST version of this terminal line silently did
#: nothing (see the ExecStopPost note below).
case "$LOG" in
  *[[:space:]]*) die "REFUSING: the log path contains whitespace, which systemd's
  Exec line splitting cannot carry: $LOG" 5 ;;
esac

# ------------------------------------------------------------------------ --end
#: RUN BY THE UNIT ITSELF, from `ExecStopPost=`, on every exit path including the
#: ceiling and a SIGKILL. systemd puts `$SERVICE_RESULT`, `$EXIT_CODE` and
#: `$EXIT_STATUS` in this process's environment; nothing else is read.
#:
#: **THIS MODE EXISTS BECAUSE THE FIRST VERSION WAS A QUOTED SHELL FRAGMENT AND IT
#: NEVER RAN.** `--property=ExecStopPost="/bin/sh -c ${FRAGMENT@Q}"` passes bash's
#: `$'...'` quoting to systemd, which does not speak it: the unit logged
#: `/bin/sh: 0: -c requires an argument`, no terminal line was written, and
#: `--status` then read a PERFECTLY SUCCESSFUL run as `LOST MEASUREMENT`. A
#: false negative in the one instrument whose whole job is telling a dead watcher
#: from a quiet one -- found by driving it, not by reading it. The repair is to stop
#: quoting a program into a string: systemd execs THIS FILE with three plain
#: arguments, and the only shell involved is this one.
if [ "$MODE" = end ]; then
  result="${SERVICE_RESULT:-unknown}"
  code="${EXIT_CODE:-none}"
  #: **`SERVICE_RESULT=success` IS NOT "IT FINISHED": AN OPERATOR STOP IS A
  #: SUCCESS TO systemd.** Found by using this on 2026-10-16: `systemctl --user
  #: stop gates193` on a run I was deliberately abandoning produced
  #: `ARM_WATCHER DONE ... result=success exit=killed status=TERM` -- a KILLED
  #: run reported as a completed one, by the one instrument whose entire job is
  #: telling those apart. The fields beside it were honest the whole time; the
  #: verdict word was not, and a reader skims the word.
  #:
  #: It is the 2026-09-25 lesson in another costume: `Restart=on-failure` did
  #: not fire on a SIGTERM because a signal is a CLEAN exit, and the robot
  #: stayed deaf 22 s. `$EXIT_CODE` is the discriminator -- `exited` for a
  #: process that ran to its own end, `killed` for one that was stopped,
  #: timed out or signalled.
  if [ "$result" = success ] && [ "$code" = exited ]; then
    verdict="DONE"
  else
    verdict="LOST MEASUREMENT"
  fi
  printf 'ARM_WATCHER %s unit=%s result=%s exit=%s status=%s at=%s\n' \
    "$verdict" "$UNIT" "$result" "$code" "${EXIT_STATUS:-none}" \
    "$(date -u +%FT%TZ)" >> "$LOG"
  #: **BRIEF 240: THE WINDOW TAKE IS RELEASED HERE, AND HERE IS THE ONE
  #: PLACE IT CAN BE.** systemd runs `ExecStopPost=` on EVERY exit path --
  #: the clean finish, the ceiling, a SIGKILL, an operator stop -- which is
  #: the same guarantee clause (4) already rests the terminal line on. So
  #: the release fires on DONE and on VOID with no bash trap at all, and a
  #: trap would not have worked anyway: the process that armed the unit
  #: exited minutes or hours ago, so there is nothing of it left to trap.
  #:
  #: That matters because the case the window ref exists for is a receipt
  #: that dies on its ceiling, and a receipt that dies on its ceiling never
  #: reaches its own cleanup. Measured the other way on 2026-10-23: a
  #: `--push-docs-union` killed on a timeout left a take ref live on origin
  #: with 731 s to run, because its `EXIT` trap did not survive the signal,
  #: and a dead window holding origin blocks a box that did nothing wrong.
  #:
  #: Swallowed and never fatal: a release that cannot reach origin must not
  #: cost the terminal line above it, which is the only record that the run
  #: ended at all. The ref expires by its own name regardless.
  #: `none` is what the arm passes when it could not take one -- a literal,
  #: because an EMPTY argument would be eaten by systemd's own splitting and
  #: `--take-ref` would swallow the next flag instead. Three plain arguments
  #: became five and the lesson from the quoted-fragment version still holds:
  #: nothing here may depend on quoting surviving two parsers.
  if [ -n "$TAKE_REF" ] && [ "$TAKE_REF" != none ]; then
    "$PUSH_GATE" --release-window "$TAKE_REF" >> "$LOG" 2>&1 || true
  fi
  exit 0
fi

# --------------------------------------------------------------------- --status
#: Read the OUTCOME, in the order a reader needs it: the unit first (it may still be
#: running), then the log's own terminal line. A `--collect` unit is GONE once it has
#: finished, so "no unit" is not "no result" -- the log is the record, which is the
#: 2026-09-27 rule about `systemctl show` returning defaults for a reaped unit.
if [ "$MODE" = status ]; then
  state=$("$SYSTEMCTL" --user is-active "$UNIT" 2>/dev/null)
  if [ ! -f "$LOG" ]; then
    say "NO LOG  unit=$UNIT state=${state:-gone} log=$LOG"
    say "  the unit never wrote, or the log was removed; this is not a result"
    exit 3
  fi
  #: THE LAST terminal line, not the first: a unit name can be reused and the log
  #: appended to, and the oldest verdict is the one a `-m1` would return.
  terminal=$(grep -a '^ARM_WATCHER \(DONE\|LOST MEASUREMENT\)' "$LOG" | tail -1)
  if [ -n "$terminal" ]; then
    say "$terminal"
    case "$terminal" in
      *"ARM_WATCHER DONE"*) exit 0 ;;
      *) exit 1 ;;
    esac
  fi
  if [ "$state" = active ] || [ "$state" = activating ]; then
    say "RUNNING  unit=$UNIT state=$state log=$LOG lines=$(wc -l < "$LOG")"
    exit 4
  fi
  #: The unit is gone and nothing wrote a terminal line: the manager itself went
  #: away (a reboot), or the log was truncated. This is the reading the whole file
  #: exists to make possible -- it is NOT a quiet success.
  say "LOST MEASUREMENT  unit=$UNIT state=${state:-gone} log=$LOG lines=$(wc -l < "$LOG")"
  say "  the unit is gone and wrote no terminal line: its manager died or the log was cut"
  exit 1
fi

# ------------------------------------------------------------------------ --arm
test -n "$CEILING" || die "--ceiling is required (seconds; a waiter without one is the nine-day waiter)"
case "$CEILING" in
  ''|*[!0-9]*) die "--ceiling must be whole seconds, got: $CEILING" ;;
esac
test "$CEILING" -gt 0 || die "--ceiling must be greater than 0"
test "${#CMD[@]}" -gt 0 || die "no command: everything after -- is the command, and -- is required"

#: ============== AN ENGINE OUTAGE HAS A TRACKED OWNER (brief 235 step 3) ======
#: **`four_gates.sh` DOES NOT TOUCH THE ENGINE -- stopping it is the caller's
#: business, as its own header says, and it has NO executable `docker` line
#: anywhere in it.** So `--engine-outage tier-a` handed to the gates is a bare
#: DECLARATION: it names what the window stops so the job grid can be read
#: against it, and it stops nothing.
#:
#: On 2026-10-19 that was measured on gx10-1. FIVE of five receipts over three
#: days (gates227, 227b, 227c, 225, gates232pub) were armed straight at
#: `tools/four_gates.sh`, FOUR of them declaring `--engine-outage tier-a`, and
#: none through the wrapper that actually stops Tier A and arms the restart
#: guard. Four receipts therefore announced `grid: verdict CLEAR (declared
#: outage: tier-a)` over an engine with `RestartCount 0` and a `StartedAt` from
#: the previous evening -- a declared outage that never happened, which is the
#: `box_census.sh` no-caller shape on the one file standing between that box and
#: another 62-hour Tier A outage.
#:
#: A rule in a header did not stop it: `four_gates.sh` named the wrapper in
#: prose the whole time. So the launch is REFUSED here, where the argv is, which
#: is clause (1)'s principle applied to a calling convention -- make the wrong
#: form unreachable rather than forbidden. 234 makes the gates themselves refuse
#: an outage they cannot verify; this is the brace to that belt, and it fires
#: BEFORE the log is truncated and before anything is armed.
#:
#: SCANNED OVER THE WHOLE COMMAND AND NOT JUST `CMD[0]`, because the live
#: callers run `bash tools/four_gates.sh ...` -- a basename test on the program
#: would have read `bash` and passed the exact shape this refuses.
#:
#: Only the TWO-TOKEN `--engine-outage` is matched. `--engine-outage=tier-a` is
#: left alone deliberately: it is not a form the gates' parser accepts, so their
#: own "unknown flag" refusal is the right speaker, and swallowing it here would
#: turn a usage error into an invented clean run.
_declares_outage=0 _names_gates=0 _via_wrapper=0
for _w in "${CMD[@]}"; do
  case "$_w" in
    --engine-outage)                     _declares_outage=1 ;;
    four_gates.sh|*/four_gates.sh)       _names_gates=1 ;;
    window_receipt.sh|*/window_receipt.sh) _via_wrapper=1 ;;
  esac
done
if [ "$_declares_outage" = 1 ] && [ "$_names_gates" = 1 ] && [ "$_via_wrapper" = 0 ]; then
  die "REFUSING: this command declares --engine-outage and runs four_gates.sh directly.
  four_gates.sh does not stop the engine -- it has no executable docker line at all --
  so the flag is a DECLARATION and nothing here would have taken the outage it names.
  On 2026-10-19 four of five receipts on gx10-1 did exactly this, announcing a declared
  tier-a outage over an engine with RestartCount 0: a window that was never opened, and
  no restart guard armed against the 62-hour shape.
  Arm the TRACKED wrapper instead, which stops Tier A and arms the guard first:
    tools/arm_watcher.sh --task <N> --unit <name> --ceiling <secs> \\
        -- tools/window_receipt.sh <worktree> <archive-dir> <guard-min> \\
           --window-minutes <T> --engine-outage tier-a
  NOTHING HAS BEEN ARMED and the log has not been touched. (A receipt that genuinely
  takes no outage is unaffected: drop the flag and this refusal does not fire.)" 8
fi

#: THE PROGRAM IS RESOLVED TO AN ABSOLUTE PATH HERE (clause 6), so the failure is a
#: readable message now rather than exit 127 inside a unit that --collect then reaps.
WORKDIR=${WORKDIR:-$REPO}
case "$WORKDIR" in /*) ;; *) die "--workdir must be absolute, got: $WORKDIR" ;; esac
test -d "$WORKDIR" || die "--workdir is not a directory: $WORKDIR"

#: **RESOLVED TO AN ABSOLUTE PATH, AND `command -v` IS NOT ENOUGH ON ITS OWN.** A
#: name with a slash (`.venv/bin/python`) is returned by `command -v` UNCHANGED,
#: because it is already a path as far as the shell is concerned -- so the first
#: version of this block passed a relative path straight through and the unit ran
#: only because `WorkingDirectory` happened to match the caller's cwd. That is the
#: gates157 fault surviving the check written to stop it. A slash means resolve
#: against the WORKDIR the unit will actually have; no slash means PATH.
PROG="${CMD[0]}"
case "$PROG" in
  /*) ;;
  */*) PROG="$WORKDIR/$PROG" ;;
  #: `type -P` AND NOT `command -v`: `command -v echo` answers `echo`, because it
  #: reports the shell BUILTIN, and the resolve below then turns that into
  #: `$WORKDIR/echo`, which does not exist. Every name that is also a builtin --
  #: `echo`, `test`, `true`, `kill`, `printf` -- resolves to a nonexistent path that
  #: way. `type -P` searches PATH for an executable FILE and ignores builtins,
  #: functions and aliases, which is the question actually being asked: systemd execs
  #: a file and has no shell to find a builtin in. Found by a test arm, not by reading.
  *)  PROG=$(type -P -- "$PROG" 2>/dev/null) ||
        die "not found on PATH as an executable file: $PROG (a relative path dies as exit 127 inside the unit)" ;;
esac
test -n "$PROG" ||
  die "not found on PATH as an executable file: ${CMD[0]} (a shell builtin is not a program systemd can exec)"
PROG=$(cd -- "$(dirname -- "$PROG")" 2>/dev/null && printf '%s/%s' "$(pwd -P)" "$(basename -- "$PROG")") ||
  die "cannot resolve the program's directory: ${CMD[0]}"
test -x "$PROG" || die "not executable: $PROG (resolved from ${CMD[0]} against $WORKDIR)"
CMD[0]="$PROG"

"$SYSTEMCTL" --user is-active --quiet "$UNIT" 2>/dev/null &&
  die "REFUSING: $UNIT is already active; stop it by name or pick another unit" 6

: > "$LOG" || die "cannot write the log: $LOG"
STARTED=$(date -u +%FT%TZ)
{
  printf 'ARM_WATCHER START unit=%s at=%s ceiling=%ss workdir=%s\n' \
    "$UNIT" "$STARTED" "$CEILING" "$WORKDIR"
  printf 'ARM_WATCHER ARGV'
  printf ' %q' "${CMD[@]}"
  printf '\n'
} >> "$LOG"

#: THE TERMINAL LINE, WRITTEN BY THE DYING UNIT (clause 4). systemd runs ExecStopPost
#: on every exit path, so a SIGKILL and a ceiling both leave a line. `$SERVICE_RESULT`
#: is `success` only on a clean exit; `timeout`, `signal`, `core-dump`, `oom-kill` and
#: `exit-code` all land in the other branch, and each is NAMED in the line so the
#: morning's reader knows which happened without the journal.
#:
#: THIS FILE IS ITS OWN ExecStopPost (`--end` above): three plain arguments, no
#: quoting that has to survive two parsers, and `$SERVICE_RESULT` read from the
#: environment systemd provides. See the `--end` block for what the quoted-fragment
#: version did instead, which was nothing, silently.
THIS=$HERE/$(basename -- "${BASH_SOURCE[0]}")

#: ====================================================== BRIEF 240: THE WINDOW TAKE
#: **TAKEN BEFORE THE UNIT STARTS, NOT AFTER.** A window that is open while
#: origin is unheld is the whole defect: on 2026-10-22 three receipts ran with
#: no take ref at all, both boxes read `git ls-remote refs/push-take/*`, got
#: zero, and read that as "no window is open" -- which it could not mean,
#: because nothing wrote one. A zero from an instrument with no writer is
#: ABSENT, not none.
#:
#: Taking it first means the only failure left is the opposite one, a ref with
#: no window behind it, and that is bounded: it expires by its own name, and
#: if `systemd-run` then refuses, the `die` below leaves a ref that outlives
#: nothing of consequence for at most the ceiling. Holding origin for a window
#: that did not start costs a wait; starting a window that holds nothing costs
#: a voided receipt on the other box, which is what this is for.
#:
#: **THE EXPIRY IS THE CEILING, and it is in the NAME** (209's convention), so
#: either box tells a live window from a dead one with one `ls-remote`, no
#: object fetch, and nobody awake. The vocabulary -- the prefix, the infix,
#: the name -- is `push_gate.sh`'s, because that file owns take refs and the
#: reader that refuses on them; this file owns WHEN, because it owns the
#: ceiling and it is what observes the kill.
TAKE_REF=""
if [ -x "$PUSH_GATE" ]; then
  TAKE_REF=$("$PUSH_GATE" --take-window \
    "$(git -C "$REPO" rev-parse HEAD 2>/dev/null)" \
    "$(( $(date -u +%s) + CEILING ))" 2>/dev/null) || TAKE_REF=""
fi
if [ -n "$TAKE_REF" ]; then
  say "window   $TAKE_REF  (origin held for ${CEILING}s; released at done or void)"
else
  #: **SAID OUT LOUD AND NOT SWALLOWED.** A receipt whose window holds
  #: nothing is exactly the state that voided gates241, and an operator who
  #: is not told reads the arm as complete. The run still goes: a receipt is
  #: worth more than the hold around it, and the announcement is the other
  #: carrier.
  say "window   NOT TAKEN -- origin is NOT held for this receipt"
  say "         announce it by message and expect no mechanical refusal"
fi

"$SYSTEMD_RUN" --user --unit="$UNIT" --collect \
  --property=WorkingDirectory="$WORKDIR" \
  --property=RuntimeMaxSec="$CEILING" \
  --property=StandardOutput="append:$LOG" \
  --property=StandardError="append:$LOG" \
  --property=ExecStopPost="$THIS --end --unit $UNIT --log $LOG --take-ref ${TAKE_REF:-none}" \
  -- "${CMD[@]}" >/dev/null 2>&1 ||
  die "systemd-run refused to start $UNIT (see: journalctl --user -u $UNIT)" 7

say "unit     $UNIT"
say "log      $LOG"
say "ceiling  ${CEILING}s (RuntimeMaxSec, the manager's, not a loop's)"

#: CLAUSE (7): the first log line, read before this says it started. The START line
#: above is this script's own, so the wait is for the line AFTER the ARGV line --
#: the unit's own first output. A unit that produces none within the wait is reported
#: as exactly that, never as started.
deadline=$(( $(date +%s) + FIRST_LINE_WAIT_S ))
first=""
while [ "$(date +%s)" -lt "$deadline" ]; do
  first=$(grep -a -v '^ARM_WATCHER ' "$LOG" | head -1)
  test -z "$first" || break
  terminal=$(grep -a -m1 '^ARM_WATCHER \(DONE\|LOST MEASUREMENT\)' "$LOG" || true)
  if [ -n "$terminal" ]; then
    say "first    (none: the unit finished before writing output)"
    say "$terminal"
    exit 0
  fi
  sleep 0.2
done

if [ -n "$first" ]; then
  say "first    $first"
else
  say "first    (NO OUTPUT in ${FIRST_LINE_WAIT_S}s -- armed, but nothing has been read from it yet)"
  say "         state $("$SYSTEMCTL" --user is-active "$UNIT" 2>/dev/null || echo gone)"
fi
say "read it  $0 --status --unit $UNIT --log $LOG"

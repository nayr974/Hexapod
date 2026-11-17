#!/usr/bin/env bash
# A WAIT IS ONE COMMAND. Brief 345.
#
# Usage:
#   tools/wait_on.sh ref   <take-ref-or-name>  [--max 590]
#   tools/wait_on.sh unit  <unit-or-glob>      [--max 590]
#   tools/wait_on.sh file  <path>              [--max 590]
#   tools/wait_on.sh pid   <pid>               [--max 590]
#
# **WHY IT EXISTS, from the measurement and not from the principle.** Decision
# 117 has said since 2026-10-29 that "a WAIT is one sleeping command or a
# detached unit, never a loop of calls", and `bench/usage/usage_audit.py
# 2026-10-30` says what happened anyway: 14,048 API calls and 3.72 billion
# cached-context tokens across the three sessions, up from 10,458 and 2.2
# billion the day the rule went in, with the four largest agents (1,345 /
# 1,765 / 1,616 / 583 calls) each declaring in its own DONE that the large
# majority of those calls were one-line waits on a receipt, a suite or the
# other box's window, at 300k-420k of context apiece. The rule was written and
# was not happening. So the wait becomes a tool: ONE blocking command, whose
# exit code is the answer and whose one line is the evidence.
#
# **AND THE CAUSE, MEASURED IN THE gx10-2 PARENT'S OWN TRANSCRIPT AND NOT
# GUESSED AT, because a tool fitted to a guess fits nothing.** The two large
# agents did NOT wait in small pieces because a sleeping command was
# unavailable: 22,266 Bash calls in that transcript include blocking waits of
# 20, 60, 90 and 240 seconds and `until ... do sleep 30; done` loops, all of
# which ran. What they could not do was wait ONCE: the tool call that carries
# the wait is capped at TEN MINUTES, and a FULL receipt is 58 to 95, so the
# shortest honest wait on a receipt is six to ten calls -- and an `until` loop
# written past the cap is killed by the harness and reports NOTHING, which is
# worse than a short poll. So they polled. The two most repeated commands in
# the whole transcript are exactly that: 51 calls of `git fetch origin` plus a
# `rev-parse origin/main` (waiting for the other box to land), and 29 of a
# `grep -E '^exit |passed|FAILED'` over a detached receipt's output file
# (waiting for the gates). Both are this file's `ref` and `unit` kinds, one
# call each.
#
# That is why `--max` DEFAULTS TO 590 AND EXIT 3 IS NOT A FAILURE: a wait
# longer than the ceiling is a SEQUENCE of these commands, each one blocking,
# each one reporting where it got to, which is six calls for a receipt instead
# of the hundreds this audit counted.
#
# **WHAT EVERY KIND HERE HAS IN COMMON: THE SUBJECT IS NAMED, NEVER MATCHED BY
# A STRING THAT ALSO MATCHES THE WAITER.** Three faults in one night, all the
# same shape:
#
#   * an agent's first waiter counted live `gates*` units with no
#     self-exclusion, counted ITSELF among them, and could never have
#     released;
#   * two `pgrep -f pytest` waiters are STILL stranded on this box from
#     earlier agents -- `pgrep -f` matches the searcher's own command line,
#     which contains the pattern by construction;
#   * and the same family cost 340 its receipt and `union_check.py` a verdict
#     (see `tools/precheck.sh`'s PIPESTATUS note).
#
# The cure gx10-1 measured, and the one this file implements: read
# `/proc/self/cgroup` for YOUR OWN unit and drop it BY NAME, and resolve a
# process by its ENTRY POINT out of a python read of `ps -eo pid=,args=`,
# never by a pattern over a command line. A wait whose subject cannot be
# observed is REFUSED at exit 2 rather than entered -- an unobservable subject
# is this brief's whole subject.
#
# **A CALLER WHO MUST WAIT RUNS THE THING DETACHED.** CLAUDE.md: detached means
# `systemd-run --user --unit=<name> --collect` with an absolute path and
# `WorkingDirectory=`; then ONE call:
#
#   systemd-run --user --unit=gates-345 --collect \
#     -p WorkingDirectory=/home/ryan/build/wt-269 \
#     /home/ryan/build/wt-269/tools/four_gates.sh ...
#   tools/wait_on.sh unit gates-345.service --max 590
#
# EXIT CODES, each its own event:
#   0  DONE          the thing is done (or was already done on the first read)
#   2  REFUSED       bad arguments, or a subject this process cannot observe
#   3  STILL-WAITING `--max` seconds passed and the thing still stands
#
# `--max` DEFAULTS TO 590 SECONDS, which is under the ten-minute ceiling of the
# Bash tool every caller of this file runs inside: a wait that is killed by its
# own harness reports nothing, and 3 is a report.
set -uo pipefail

#: THE TREE IS DERIVED FROM THIS FILE AND NEVER SPELLED -- the two boxes do not
#: spell `~/Repos` the same way -- and `$WAIT_ON_REPO` overrides it for a
#: worktree or a test fixture, exactly as `$PUSH_GATE_REPO` overrides
#: `tools/push_gate.sh`'s. It is used for ONE thing: which clone's `origin` the
#: `ref` kind reads.
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || {
  echo "wait_on: cannot resolve this script's own directory" >&2; exit 2; }
REPO=${WAIT_ON_REPO:-$(cd -- "$HERE/.." && pwd -P)}
test -n "$REPO" || { echo "wait_on: cannot resolve $HERE/.." >&2; exit 2; }
PUSH_TAKE=${WAIT_ON_PUSH_TAKE:-$REPO/tools/push_take.py}

#: THE POLLS, PER KIND, from the brief: one `git ls-remote` per 60 s (it is a
#: network call and the thing it watches lives for minutes), `systemctl --user
#: is-active` per 30 s, and 5 s for the two local reads, which are a `stat` and
#: a directory existence test.
#:
#: **`WAIT_ON_POLL_S` IS A TEST SEAM AND NOTHING ELSE** -- the role
#: `PUSH_LAND_POLL_S` plays in `tools/push_gate.sh`. A wait whose waiting path
#: cannot be driven is a wait nobody has seen work, and a 60-second poll in a
#: test is a test nobody runs.
POLL_REF_S=${WAIT_ON_POLL_S:-60}
POLL_UNIT_S=${WAIT_ON_POLL_S:-30}
POLL_LOCAL_S=${WAIT_ON_POLL_S:-5}

MAX_S=590
KIND=""
NAME=""

usage() {
  sed -n '2,9p' "${BASH_SOURCE[0]}" >&2
}

refuse() {
  echo "wait_on: REFUSED -- $*" >&2
  usage
  exit 2
}

#: ---------------------------------------------------------------- THE ARGV
KIND="${1:-}"
shift || true
case "$KIND" in
  ref|unit|file|pid) ;;
  --help|-h) sed -n '2,70p' "${BASH_SOURCE[0]}"; exit 0 ;;
  "") refuse "no kind given (ref, unit, file or pid)" ;;
  *) refuse "unknown kind '$KIND' (ref, unit, file or pid)" ;;
esac
NAME="${1:-}"
test -n "$NAME" || refuse "$KIND wants a name"
shift || true
while [ $# -gt 0 ]; do
  case "$1" in
    --max)
      shift
      case "${1:-}" in
        "" ) refuse "--max wants a number of seconds" ;;
        *[!0-9]*) refuse "--max wants a number of seconds, got '$1'" ;;
      esac
      MAX_S="$1"; shift ;;
    *) refuse "unknown argument '$1'" ;;
  esac
done

#: ONE LINE AT EXIT, AND IT IS THE WHOLE OUTPUT. The caller is an agent whose
#: every read costs 300k-420k of context, so the four facts the brief names
#: (which, how long, the final state, and the verdict in the exit code) are one
#: line and there is no progress chatter above it.
VERDICT=""
done_line() { VERDICT=DONE; printf 'wait_on %s %s: DONE after %ss -- %s\n' "$KIND" "$NAME" "$1" "$2"; exit 0; }
hold_line() { VERDICT=STILL; printf 'wait_on %s %s: STILL-WAITING after %ss -- %s\n' "$KIND" "$NAME" "$1" "$2"; exit 3; }

#: ------------------------------------------------- MY OWN UNIT, BY NAME
#: **`/proc/self/cgroup` IS THE ONE PLACE A PROCESS CAN LEARN ITS OWN UNIT**,
#: and the systemd cgroup path's last `*.service` or `*.scope` component is that
#: name. It is read ONCE, and used only to drop a name from a set and to refuse
#: a wait on itself -- never to kill anything (CLAUDE.md: stop by PID or unit
#: name, never by pattern).
#:
#: **`WAIT_ON_SELF_CGROUP` IS A TEST SEAM AND NOTHING ELSE (brief 362)**: a
#: path read in place of `/proc/self/cgroup`, the default. WHY: `tests/
#: test_push_gate.py`'s 353 arm waits on a fake unit that must keep the real
#: name `hexapod-nightly-receipt.service` (the name is what the lander
#: matches), and run INSIDE the real nightly unit this guard read the real
#: cgroup, found that very name and refused -- the 2026-11-02..05 nightlies
#: were red on nothing else. So a test points the read at a fixture file and
#: passes identically inside ANY unit. It cannot be used silently: when set,
#: the wait's FIRST line (stderr, so stdout stays one line) names it as a TEST
#: SEAM with its path and the unit it read.
#:
#: THREE STATES WHERE THERE ARE THREE: the file names a unit (MY_UNIT), it
#: names none (a readable cgroup outside every unit: MY_UNIT empty, the
#: self-exclusion drops nothing), or it CANNOT BE READ -- a seam naming a
#: missing file, or any file that is not a readable regular file -- which is
#: exit 2, never "not my unit": reading a broken read as "no unit" is the
#: guard switched off in silence.
SELF_CGROUP_DEFAULT=/proc/self/cgroup
SELF_CGROUP=${WAIT_ON_SELF_CGROUP-$SELF_CGROUP_DEFAULT}
if [ -n "${WAIT_ON_SELF_CGROUP+x}" ] && [ ! -e "$SELF_CGROUP" ]; then
  refuse "WAIT_ON_SELF_CGROUP=$SELF_CGROUP (the self-unit read's TEST SEAM) names a file that does not exist"
fi
if [ ! -f "$SELF_CGROUP" ] || [ ! -r "$SELF_CGROUP" ] \
   || ! SELF_CGROUP_TEXT=$(cat -- "$SELF_CGROUP" 2>/dev/null); then
  refuse "the self-unit read $SELF_CGROUP is UNREADABLE, so this process's own unit cannot be excluded or refused (an unreadable cgroup is not 'not my unit')"
fi
MY_UNIT=$(
  line=$(printf '%s\n' "$SELF_CGROUP_TEXT" | sed -n 's|^0::||p' | tail -1)
  last=""
  IFS='/' read -r -a parts <<<"$line"
  for comp in ${parts+"${parts[@]}"}; do
    case "$comp" in *.service|*.scope) last="$comp" ;; esac
  done
  printf '%s' "$last"
)
if [ "$SELF_CGROUP" != "$SELF_CGROUP_DEFAULT" ]; then
  printf 'wait_on: WAIT_ON_SELF_CGROUP=%s -- the self-unit read is a TEST SEAM, not %s; own unit read from it: %s\n' \
    "$SELF_CGROUP" "$SELF_CGROUP_DEFAULT" "${MY_UNIT:-(none)}" >&2
fi

#: ------------------------------------------------------------ THE FOUR READS
#: Each prints the subject's CURRENT state on stdout and exits 0 when the wait
#: is over, 1 when it still stands, 2 when the subject cannot be observed at
#: all. The state word is what the one line carries, so "done" and "why it is
#: done" are one read and cannot disagree.

read_ref() {
  local ref out rc due now
  case "$NAME" in
    refs/push-take/*) ref="$NAME" ;;
    refs/*) echo "a ref outside refs/push-take/: $NAME"; return 2 ;;
    *) ref="refs/push-take/$NAME" ;;
  esac
  #: THE PRESENCE READ IS ITS OWN CALL AND ITS EXIT IS READ ON THE NEXT LINE.
  #: A `ls-remote | grep` tests the grep -- the fault family this brief is
  #: about -- and `git ls-remote <remote> <pattern>` already answers with
  #: exactly the rows that match.
  out=$(git -C "$REPO" ls-remote origin "$ref" 2>/dev/null)
  rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "origin UNREADABLE (git ls-remote exit $rc)"
    return 1
  fi
  if [ -z "$out" ]; then
    echo "GONE from origin"
    return 0
  fi
  #: **THE EXPIRY IS READ BY THE NAMESPACE'S OWN PARSER AND NOT BY A SECOND
  #: IDEA OF IT HERE** (`tools/push_take.py`, brief 312 (d): "the ref set is
  #: the only shared state the two boxes have" and it has one reader). Field 4
  #: of `classify` is the due; `none` means a name nobody can date, which is
  #: reported and never treated as 1970.
  due=$(PYTHONPATH= python3 "$PUSH_TAKE" classify "$ref" --repo "$REPO" 2>/dev/null \
        | awk '{print $4}')
  now=$(date -u +%s)
  case "$due" in
    ""|none|*[!0-9]*)
      echo "at origin, expiry UNREADABLE in its name"
      return 1 ;;
  esac
  if [ "$now" -ge "$due" ]; then
    echo "at origin but LAPSED (its name expires $(date -u -d "@$due" +%FT%TZ))"
    return 0
  fi
  echo "at origin, live until $(date -u -d "@$due" +%FT%TZ)"
  return 1
}

#: `unit` TAKES A NAME OR A GLOB, AND THE GLOB IS WHERE THE SELF-EXCLUSION
#: EARNS ITS PLACE. A caller waiting on `gates*` is waiting on units it did not
#: enumerate, and the one unit certain to be in that set is the waiter's own
#: when the waiter was itself launched detached. So: this process's own unit is
#: dropped BY NAME from the set, and a wait whose ONLY subject is this process's
#: own unit is refused -- it could never release, which is not a wait.
#: **THREE STATES WHERE THERE ARE THREE (brief 349).** systemd's ActiveState
#: is `active`, `activating`, `deactivating`, `inactive` or `failed`, and 345
#: read it as two: `is-active`'s exit, 0 for `active` and non-zero for every
#: other word. A `Type=oneshot` unit -- `hexapod-nightly-receipt.service` --
#: sits in `activating` for its WHOLE run and never reaches `active`, so on
#: 2026-10-31 this tool said "DONE after 0s -- activating" while the nightly
#: ran. So the WORD is read and not the exit: `unit_running` is the one
#: classifier, used by the single name and the glob alike, and the test's own
#: control derives "running" from this same function, never from one literal.
#: `failed` and `inactive` are done (the line carries which); an empty word is
#: the bus UNREADABLE and is waited through, as the glob and the ref already
#: did -- unreadable is a third state too, and it is not "finished".
unit_running() {
  case "$1" in
    active|activating|deactivating|reloading|refreshing) return 0 ;;
    *) return 1 ;;
  esac
}

read_unit() {
  local out rc live="" u st
  case "$NAME" in
    *[*?[]*)
      out=$(systemctl --user list-units --all --plain --no-legend --no-pager "$NAME" 2>/dev/null)
      rc=$?
      if [ "$rc" -ne 0 ]; then
        echo "systemctl --user UNREADABLE (exit $rc)"
        return 1
      fi
      #: RUNNING ROWS ONLY; the unit name is field 1 of `--plain` output and
      #: its ActiveState field 3. Each kept row carries its state word.
      while read -r u _ st _; do
        test -n "$u" || continue
        unit_running "$st" || continue
        test -n "$MY_UNIT" && [ "$u" = "$MY_UNIT" ] && continue
        live="$live $u[$st]"
      done <<<"$out"
      live=${live# }
      if [ -z "$live" ]; then
        echo "no running unit matches (self $MY_UNIT excluded by name)"
        return 0
      fi
      echo "running: $live"
      return 1 ;;
  esac
  #: `is-active` prints the ActiveState word whatever its exit; the exit is
  #: not read (it is 3 for `activating`, which is the fault this replaces).
  out=$(systemctl --user is-active -- "$NAME" 2>/dev/null)
  if [ -z "$out" ]; then
    echo "systemctl --user UNREADABLE (no state word)"
    return 1
  fi
  echo "$out"
  if unit_running "$out"; then
    return 1
  fi
  return 0
}

read_file() {
  if [ -e "$NAME" ]; then
    echo "exists"
    return 0
  fi
  echo "absent"
  return 1
}

#: `pid` TAKES A PID AND NOTHING ELSE (brief 537). Until 537 anything that was
#: not a number was an ENTRY POINT -- `pytest` -- resolved across the WHOLE BOX
#: by `tools/wait_on_entry.py`, so a wait on "pytest" waited on every pytest
#: anybody ran: on 2026-11-17 three gates went red on `wait_on pid pytest:
#: STILL-WAITING after 2s -- running: 74848 .../python3 -m pytest`, another
#: worktree's suite. A name names every process on the box that has it, which
#: is a pattern by another route (CLAUDE.md, PROCESSES: by PID from the thing
#: itself, never by pattern, never by position in a listing). So a name is
#: REFUSED at exit 2, before the first sleep: the caller takes the pid from
#: the thing it started (`$!`, its pidfile, its unit's MainPID), or waits on
#: the unit it launched with `unit`. No caller in tools/, Makefile or docs
#: passed a name when this changed.
read_pid() {
  case "$NAME" in
    *[!0-9]*)
      echo "pid wants a NUMBER, got '$NAME': a name matches every process on the box that has it, not the one you started -- take the pid from the thing itself, or wait on its unit"
      return 2 ;;
  esac
  if [ "$NAME" = "$$" ]; then
    echo "that pid is THIS process ($$): a wait on yourself can never release"
    return 2
  fi
  #: EVERY ANCESTOR TOO, by walking `/proc/<pid>/stat`'s ppid field: the
  #: stranded waiters of tonight were waiting on a pid in their own process
  #: tree, which exits only after the waiter does.
  local p="$$" n=0 ppid
  while [ "$p" != 0 ] && [ "$n" -lt 64 ]; do
    ppid=$(awk '{print $4}' "/proc/$p/stat" 2>/dev/null)
    test -n "$ppid" || break
    if [ "$ppid" = "$NAME" ]; then
      echo "pid $NAME is an ANCESTOR of this process: a wait on it can never release"
      return 2
    fi
    p="$ppid"
    n=$((n + 1))
  done
  #: THREE STATES, NOT TWO (brief 350). A pid that has EXITED but not been
  #: REAPED keeps its `/proc/<pid>` directory, so `-d` alone read a zombie as
  #: `running` and the wait never returned: the process is finished and only
  #: its parent's `wait()` is outstanding. The state letter is the third field
  #: of `/proc/<pid>/stat`, read AFTER the last `)` because the comm field may
  #: itself contain spaces or parentheses. A stat that cannot be read with the
  #: directory present is a process that exited between the two reads: gone.
  local stat state
  if [ -d "/proc/$NAME" ]; then
    stat=$(cat "/proc/$NAME/stat" 2>/dev/null)
    state="${stat##*) }"
    state="${state%% *}"
    if [ -z "$stat" ]; then
      echo "gone"
      return 0
    fi
    if [ "$state" = Z ]; then
      echo "zombie"
      return 0
    fi
    echo "running"
    return 1
  fi
  echo "gone"
  return 0
}

#: ------------------------------------------------------------- THE ONE WAIT
case "$KIND" in
  ref)  POLL_S=$POLL_REF_S ;;
  unit) POLL_S=$POLL_UNIT_S
        #: THE REFUSAL THAT MAKES THIS A TOOL AND NOT A LOOP: a wait whose
        #: only subject is the waiter's own unit is refused before the first
        #: sleep, naming the cgroup read it came from -- `/proc/self/cgroup`,
        #: or the `WAIT_ON_SELF_CGROUP` TEST SEAM (brief 362, under "MY OWN
        #: UNIT, BY NAME" above), which is how a test pins this refusal.
        if [ -n "$MY_UNIT" ] && [ "$NAME" = "$MY_UNIT" ]; then
          refuse "unit $NAME is THIS process's own unit ($SELF_CGROUP), so this wait could never release"
        fi ;;
  file|pid) POLL_S=$POLL_LOCAL_S ;;
esac

WAITED=0
while :; do
  STATE=$(read_"$KIND")
  RC=$?
  case "$RC" in
    0) done_line "$WAITED" "$STATE" ;;
    2) refuse "$STATE" ;;
  esac
  if [ "$WAITED" -ge "$MAX_S" ]; then
    hold_line "$WAITED" "$STATE"
  fi
  #: THE SLEEP, AND THE LAST ONE IS SHORTENED TO LAND ON `--max` EXACTLY: a
  #: wait that reports 600 s when it was told 590 is a wait that overran its
  #: harness's ceiling, which is the one failure this tool cannot report.
  STEP=$POLL_S
  test $((WAITED + STEP)) -le "$MAX_S" || STEP=$((MAX_S - WAITED))
  test "$STEP" -gt 0 || STEP=1
  sleep "$STEP"
  WAITED=$((WAITED + STEP))
done

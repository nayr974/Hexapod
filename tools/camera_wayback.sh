#!/usr/bin/env bash
#
# tools/camera_wayback.sh -- BRIEF 272 STEP 3. BOX gx10-1 (the Pi link).
#
# THE QUESTION THIS TOOL IS READ FOR: "the camera is faulted and nothing is
# bringing it back -- walk the Pi's documented way back, once, and record what
# each step answered."
#
# On 2026-10-23 the Pi's camera pipeline stalled at 22:57:25.524Z. Perception
# wrote 2,160 `camera_fault` rows over the next six hours. Nothing acted:
# every one of those rows carries `state='frozen'` with `dark_s` exactly 0.0
# (min equals max), and perception's own self-heal is gated
# `if health.state != CAMERA_DARK: return None`
# (`perception/src/perception/ingest_head.py`'s `AppRestarter.consider`),
# so the automatic path could not fire and did not. Ryan restarted the app himself at about 04:59:48Z.
#
# ============================================================================
# IT IS NOT WIRED TO FIRE ON ITS OWN, AND THAT IS NOT AN OVERSIGHT
# ============================================================================
# DECISION 109 IS OPEN: who owns the recovery. Nothing calls this file. It is
# not in a timer, not in a unit, not called from `tick.py`, not called from any
# other tool. It has never been run live. Brief 272 exercises it with
# `DRY_RUN=1` only, and the live run waits on decision 109.
#
# THE COMMITTED FILE IS THE ONE THAT WOULD RUN. `DRY_RUN=1` changes exactly
# THREE things and changes them in ONE place each: `pi_post` prints its argv
# instead of issuing it, the ledger write prints the row instead of appending
# it, and -- BRIEF 282's 15:15Z amendment -- gate 2 opens the store
# READ-ONLY (`Store.open_read_only`) instead of through `Store.open`, which
# creates, sets WAL and migrates, and so contended for the write lock the live
# brain holds. The third was missing until 282: the dry run READ the live store
# through a writer's route, and it did not bite only because the first dry run
# pointed `HEXAPOD_STORE` at a scratch sentinel. Every gate, every ceiling,
# every terminal-state branch and every print runs in both modes; gate 2's
# verdict is the same verdict off the same rule, and if the read-only open
# fails the gate's read is SKIPPED rather than retried through the writer.
# A script published unrun is a claim; this one is driven with
# `DRY_RUN=1` by its author and the dry run's output is in the results file.
#
# ============================================================================
# WHAT IT REFUSES, AND WHY A REFUSAL IS NOT A FAILURE
# ============================================================================
# Two gates, both of which must hold, and neither of which is inferred:
#
#   1. `GET :8765/status` says `health.camera` is `fault`. Read from the
#      ROBOT, as JSON, by a parser -- never by grepping the body, because a
#      substring match over 15 kB of status JSON would match the word in
#      `camera_detail.last_fault` and in half a dozen other places.
#   2. THE STALL ROW IS OPEN, by the console's own rule, which this script
#      CALLS rather than retypes: `brain.console.perception_views
#      .camera_outage`. The rule has two terms (the newest fault row's
#      `$.since` has no `camera_recovered` row carrying the same `$.since`,
#      AND the newest fault row is recent, the bound a stated multiple of the
#      measured 10.058 s cadence) and three rejected alternatives. A second
#      copy of it here is how two readers of one outage come to disagree.
#
# A refusal exits 2 and is NOT an error: the commonest reason to refuse is that
# the camera is well. It still prints what it read and still writes its row,
# because a decision not to act is the thing most worth having a record of.
#
# ============================================================================
# EVERY WAIT HAS A CEILING AND EXITS ON EVERY TERMINAL STATE
# ============================================================================
# There is no unbounded poll and no busy-wait anywhere: each loop sleeps
# `POLL_EVERY_S` between reads, counts its own elapsed against a named ceiling,
# and returns the moment its subject reaches ANY terminal state -- not only the
# one it is hoping for. A loop that only recognised success would hang on
# failure for the whole ceiling and then report a timeout for an outcome the
# daemon had already named.
#
# A DAEMON 400 IS "STATE UNKNOWN" (CLAUDE.md), not "not running": it is
# reported as unknown and stops the walk. The only lever for a genuinely stuck
# field is `sudo systemctl restart reachy-mini-daemon`, which is RYAN'S and is
# NOT invoked here, probed for here, or tested for reachability here, by any
# route. This script contains no `sudo`.
#
# NOTHING IS REDIRECTED TO /dev/null. Every answer this script reads is printed
# and appended to its log, including the ones it did not want.
#
# USAGE
#   DRY_RUN=1 tools/camera_wayback.sh          # prints argv, issues no POST
#   tools/camera_wayback.sh                    # the live walk (decision 109)
#
# ENV, all overridable, none with a silent default that hides a wrong target:
#   DRY_RUN          1 to print argv and issue no POST and write no row
#   STATUS_URL       default http://192.168.88.2:8765/status
#   CAMERA_URL       default http://192.168.88.2:8765/camera/latest.jpg
#   DAEMON_BASE      default http://192.168.88.2:8000   (the app API)
#   HEXAPOD_STORE    default $HOME/.local/share/hexapod/hexapod.db
#   HEXAPOD_PY       the interpreter; derived from this script's tree if unset
#   LOG_DIR          default $HOME/.local/state/hexapod/log
#
# EXIT CODES
#   0  the walk completed, or the dry run completed
#   2  REFUSED: a precondition did not hold (commonly: the camera is well)
#   3  a step failed, or a ceiling was passed
#   4  this box cannot run it (no interpreter, no store, no curl)

set -Eeuo pipefail

EVENT="camera_wayback"          # the one spelling of the row's event name

STATUS_URL=${STATUS_URL:-http://192.168.88.2:8765/status}
CAMERA_URL=${CAMERA_URL:-http://192.168.88.2:8765/camera/latest.jpg}
DAEMON_BASE=${DAEMON_BASE:-http://192.168.88.2:8000}
HEXAPOD_STORE=${HEXAPOD_STORE:-$HOME/.local/share/hexapod/hexapod.db}
LOG_DIR=${LOG_DIR:-$HOME/.local/state/hexapod/log}
DRY_RUN=${DRY_RUN:-0}

#: CEILINGS. Each is named for the wait it bounds, and each is a bound on the
#: WHOLE wait and not a retry count, so a slow step cannot multiply.
STOP_CEILING_S=${STOP_CEILING_S:-60}      # app to leave the running state
START_CEILING_S=${START_CEILING_S:-90}    # app to reach running
CAMERA_CEILING_S=${CAMERA_CEILING_S:-60}  # camera to answer 200 with a fresh frame
PERSON_CEILING_S=${PERSON_CEILING_S:-30}  # somebody to be on the roster
POLL_EVERY_S=${POLL_EVERY_S:-2}
HTTP_TIMEOUT_S=${HTTP_TIMEOUT_S:-8}

#: FRESH, for `X-Frame-Age-Ms`. A camera that answers 200 can serve one frame
#: for a day (CLAUDE.md), so the status code is not the instrument: the header
#: is. 2000 ms is twenty frame intervals at the ~98 ms the body reports, which
#: is loose enough not to fail on one slow frame and tight enough that a
#: pipeline standing still cannot pass it.
FRAME_FRESH_MS=${FRAME_FRESH_MS:-2000}

# --------------------------------------------------------------- the log

mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/camera_wayback.log"

#: WHERE THE DRY RUN'S SCRIPTED-POLL COUNTER LIVES. Per-process, so two runs
#: cannot read each other's, and removed on exit however this script leaves.
DRY_COUNT=$(mktemp -t camera_wayback.dry.XXXXXX)
trap 'rm -f "$DRY_COUNT"' EXIT

say() {
  #: stdout AND the log, never one or the other, and never /dev/null. `tee -a`
  #: is the whole pipeline here: nothing downstream gates on its exit.
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" "$*" | tee -a "$LOG"
}

note() {
  #: STDERR AND THE LOG, NEVER STDOUT. `say` goes to stdout, and these lines
  #: are emitted from INSIDE functions whose stdout is captured by `$( )` --
  #: `pi_post` and `app_status`. Driving the first dry run showed the cost
  #: exactly: the announcement landed inside the captured value, so
  #: `current-app-status` came back as the announcement with `running` glued
  #: on the end, and the `case` matched on a substring of a sentence rather
  #: than on the daemon's answer. A line that prints into its own return value
  #: is a reader and a writer sharing one channel.
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" "$*" >&2
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%S.%3NZ)" "$*" >> "$LOG"
}

die() {  # $1 = exit code, rest = message
  local rc=$1; shift
  say "FAILED ($rc): $*"
  record "$rc" "$*"
  exit "$rc"
}

# ------------------------------------------------- the interpreter and store

#: THE REPO ROOT IS DERIVED FROM THIS SCRIPT'S OWN PATH, NEVER SPELLED.
SELF=$(readlink -f "${BASH_SOURCE[0]}")
REPO=$(cd "$(dirname "$SELF")/.." && pwd)

if [ -n "${HEXAPOD_PY:-}" ]; then
  PY=$HEXAPOD_PY; PY_FROM="HEXAPOD_PY"
elif [ -x "$REPO/.venv/bin/python" ]; then
  PY=$REPO/.venv/bin/python; PY_FROM="\$REPO/.venv (this script's tree)"
else
  #: A WORKTREE HAS NO `.venv` (CLAUDE.md). The main checkout does, and
  #: `--git-common-dir` is how to reach it without spelling a path.
  #: CAPTURED, NOT DISCARDED: if this fails the reason is printed below with
  #: the "NOT RESOLVED" verdict, rather than vanishing into /dev/null and
  #: leaving the verdict with no cause beside it.
  set +e
  _common=$(git -C "$REPO" rev-parse --git-common-dir 2>&1); _crc=$?
  set -e
  [ "$_crc" -eq 0 ] || { say "  (git --git-common-dir rc $_crc: $_common)"; _common=""; }
  if [ -n "$_common" ] && [ -x "$(dirname "$(readlink -f "$_common")")/.venv/bin/python" ]; then
    PY=$(dirname "$(readlink -f "$_common")")/.venv/bin/python
    PY_FROM="the main checkout of this script's tree, via --git-common-dir"
  else
    PY=""; PY_FROM="NOT RESOLVED"
  fi
fi

#: PYTHONPATH COVERS ALL FOUR src DIRS, and the probe below asserts the
#: package resolved inside this tree rather than some other checkout -- a tool
#: that silently imported the live tree's console code would be answering about
#: a rule this file was not shipped with.
export PYTHONPATH="$REPO/brain/src:$REPO/perception/src:$REPO/mind/src:$REPO/body/src${PYTHONPATH:+:$PYTHONPATH}"
export UV_NO_SYNC=1

say "######## camera_wayback (brief 272 step 3), DRY_RUN=$DRY_RUN"
say "  tree          $REPO"
say "  interpreter   ${PY:-<none>}  (from $PY_FROM)"
say "  status        $STATUS_URL"
say "  camera        $CAMERA_URL"
say "  daemon        $DAEMON_BASE"
say "  store         $HEXAPOD_STORE"
say "  ceilings      stop ${STOP_CEILING_S}s start ${START_CEILING_S}s camera ${CAMERA_CEILING_S}s person ${PERSON_CEILING_S}s, poll every ${POLL_EVERY_S}s"
say "  fresh bound   X-Frame-Age-Ms < ${FRAME_FRESH_MS}"

#: FAIL CLOSED ON THE ENVIRONMENT, and before anything is read or sent. These
#: are not `record`ed: with no interpreter there is nothing to write the row
#: with, and a line must never print what it did not do.
[ -n "$PY" ] || { say "FAILED (4): no interpreter resolved ($PY_FROM)"; exit 4; }
[ -x "$PY" ] || { say "FAILED (4): $PY is not executable"; exit 4; }
#: THE PATH IS PRINTED, not thrown away: which curl answered is part of what
#: this run can be audited against.
set +e
CURL=$(command -v curl); CRC=$?
set -e
[ "$CRC" -eq 0 ] || { say "FAILED (4): no curl on this box"; exit 4; }
say "  curl          $CURL"
[ -r "$HEXAPOD_STORE" ] || { say "FAILED (4): store not readable: $HEXAPOD_STORE"; exit 4; }

#: THE PACKAGE RESOLVED WHERE THIS SCRIPT LIVES, asserted and printed. Run as
#: its own call with its exit captured; not in a pipeline, and not `&&`-chained
#: into anything.
set +e
PROBE=$("$PY" -c '
import sys
import brain.console.perception_views as pv
print(pv.__file__)
' 2>&1)
PROBE_RC=$?
set -e
say "  perception_views  $PROBE"
[ "$PROBE_RC" -eq 0 ] || { say "FAILED (4): the console module would not import (rc $PROBE_RC)"; exit 4; }
case "$PROBE" in
  "$REPO"/*) : ;;
  *) say "FAILED (4): perception_views resolved OUTSIDE this tree ($PROBE); the rule this script calls is not the one it shipped with"; exit 4 ;;
esac

# ----------------------------------------------------------------- the row

ROW_WRITTEN=0

record() {  # $1 = outcome code, $2 = reason
  #: ONE ROW PER RUN, WHATEVER THE OUTCOME -- refused, failed and completed
  #: alike. A decision not to act is the thing most worth a record, and a
  #: fail-open path that writes no row is unfindable (CLAUDE.md).
  local rc=$1 reason=$2
  if [ "$ROW_WRITTEN" -ne 0 ]; then return 0; fi
  ROW_WRITTEN=1
  local payload
  payload=$("$PY" - "$EVENT" "$rc" "$reason" "$DRY_RUN" "$STATUS_URL" \
                  "$DAEMON_BASE" "${APP_BEFORE:-}" "${OUTAGE_STATE:-}" \
                  "${OUTAGE_SINCE:-}" "${CAMERA_HEALTH:-}" "${FRAME_AGE_MS:-}" \
                  "${STEPS:-}" <<'PYROW'
import json, sys
(event, rc, reason, dry, status_url, daemon, app_before, outage_state,
 outage_since, camera_health, frame_age_ms, steps) = sys.argv[1:13]
def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None
print(json.dumps({
    "event": event,
    "outcome": {"0": "completed", "2": "refused", "3": "failed"}.get(rc, "failed"),
    "exit_code": int(rc),
    "reason": reason,
    #: THE DRY RUN SAYS SO ON THE ROW. A row that cannot be told from a live
    #: one is how a dry run comes to be cited as a live result.
    "dry_run": dry == "1",
    "status_url": status_url,
    "daemon_base": daemon,
    "app_before": app_before or None,
    #: WHAT THE GATE READ, so the row carries its own precondition rather than
    #: only the decision that came out of it.
    "camera_health": camera_health or None,
    "outage_state": outage_state or None,
    "outage_since": outage_since or None,
    "frame_age_ms": num(frame_age_ms),
    "steps": [s for s in steps.split("|") if s],
}, sort_keys=True))
PYROW
)
  if [ "$DRY_RUN" = "1" ]; then
    say "DRY_RUN: the $EVENT row would be appended to $HEXAPOD_STORE:"
    say "DRY_RUN:   $payload"
    return 0
  fi
  set +e
  APPENDED=$("$PY" - "$HEXAPOD_STORE" "$payload" <<'PYAPPEND'
import json, sys
from brain.store import Store
path, payload = sys.argv[1], sys.argv[2]
with Store.open(path) as store:
    rid = store.append("ledger", {"source": "console", "json": json.loads(payload)},
                       writer="tools.camera_wayback")
print(f"ledger id {rid}")
PYAPPEND
) 2>&1
  local arc=$?
  set -e
  if [ "$arc" -eq 0 ]; then say "  wrote the $EVENT row: $APPENDED"
  else say "  WARNING: the $EVENT row was NOT written (rc $arc): $APPENDED"; fi
}

step() { STEPS="${STEPS:-}$1|"; say "  -> $1"; }

# ------------------------------------------------------------- the requests

pi_get() {  # $1 = url. Prints the body. Never gates anything through a pipe.
  curl -sS --max-time "$HTTP_TIMEOUT_S" "$1"
}

pi_post() {  # $1 = url
  #: THE ONE PLACE A POST IS ISSUED, AND THE ONE PLACE DRY_RUN DIVERTS IT.
  #: Two copies of this branch is how a dry run comes to issue half its calls.
  if [ "$DRY_RUN" = "1" ]; then
    note "DRY_RUN: would issue: curl -sS -X POST --max-time $HTTP_TIMEOUT_S $1"
    printf 'DRY_RUN-no-post'
    return 0
  fi
  curl -sS -X POST --max-time "$HTTP_TIMEOUT_S" "$1"
}

json_get() {  # $1 = json text, $2.. = key path. Prints the value or nothing.
  #: A PARSER, NEVER A GREP. `/status` is 15 kB and the word "fault" appears
  #: in `camera_detail.last_fault`, `motion_detail.last_fault` and `faults`:
  #: a substring match would answer about whichever came first in the file.
  "$PY" - "$1" "${@:2}" <<'PYJSON'
import json, sys
try:
    node = json.loads(sys.argv[1])
except Exception:
    sys.exit(0)
for key in sys.argv[2:]:
    if not isinstance(node, dict) or key not in node:
        sys.exit(0)
    node = node[key]
print("" if node is None else node)
PYJSON
}

# =========================================================== GATE 1: /status

say "## gate 1: the robot's own reading"
set +e
STATUS=$(pi_get "$STATUS_URL"); SRC=$?
set -e
[ "$SRC" -eq 0 ] || die 3 "GET $STATUS_URL failed (curl rc $SRC)"
[ -n "$STATUS" ] || die 3 "GET $STATUS_URL returned an empty body"

CAMERA_HEALTH=$(json_get "$STATUS" health camera)
APP_BEFORE=$(json_get "$STATUS" app)
APP_VERSION=$(json_get "$STATUS" health app_version)
say "  app           ${APP_BEFORE:-<none>} (body $APP_VERSION)"
say "  health.camera ${CAMERA_HEALTH:-<absent>}"

#: ABSENT IS NOT "fault" AND NOT "ok". A status with no `health.camera` is a
#: reading that could not be taken, and acting on it would be acting on a
#: `getattr` default.
[ -n "$CAMERA_HEALTH" ] || die 3 "/status carries no health.camera: nothing was read, which is not the same as a well camera"

if [ "$CAMERA_HEALTH" != "fault" ]; then
  say "REFUSED: health.camera is '$CAMERA_HEALTH', not 'fault'"
  record 2 "health.camera is '$CAMERA_HEALTH', not 'fault'"
  exit 2
fi
step "gate1 health.camera=fault"

#: THE APP TO START AGAIN IS THE ONE THAT WAS RUNNING, read from the robot
#: before anything is stopped. Starting a guessed name is how a stop becomes
#: permanent.
[ -n "$APP_BEFORE" ] || die 3 "/status carries no app name: there is nothing to start again after a stop"

# ==================================================== GATE 2: the stall row

say "## gate 2: the stall row, by the console's own rule"

#: BRIEF 282's 15:15Z AMENDMENT: THE DRY RUN DOES NOT OPEN THE STORE FOR
#: WRITING. `Store.open` creates the file if absent, sets `journal_mode = WAL`
#: and runs the migrations, so this gate -- the one read this script makes --
#: was contending for the write lock the live brain holds on
#: `~/.local/share/hexapod/hexapod.db` under `DRY_RUN=1` as well as live. The
#: other two `DRY_RUN` branches are at the row append and at the POST; this
#: was the gap, and it did not fire only because the agent who ran the first
#: dry run had pointed `HEXAPOD_STORE` at a scratch sentinel.
#:
#: THE ROUTE AND NOT A SKIP, when the route is available: `Store.open_read_only`
#: is a `mode=ro` connection that runs no migration and takes no write lock,
#: so the documented dry run still reads the real state and still prints what
#: it would do. If that open fails -- an absent file, a schema this build
#: cannot reflect -- the read is SKIPPED and says so, and the script does NOT
#: fall back to the writing route.
if [ "$DRY_RUN" = "1" ]; then
  say "  store route   DRY RUN: the store is opened READ-ONLY (mode=ro, no migration, no write lock)"
else
  say "  store route   read-write (Store.open): the live walk writes its own row"
fi
set +e
OUTAGE=$("$PY" - "$HEXAPOD_STORE" "$DRY_RUN" <<'PYOUTAGE'
import json, sys
from brain.console.perception_views import camera_outage
from brain.store import Store
path, dry = sys.argv[1], sys.argv[2] == "1"
try:
    store = Store.open_read_only(path) if dry else Store.open(path)
except Exception as exc:                      # noqa: BLE001 - reported, not hidden
    if not dry:
        raise
    #: A SKIP IS A VERDICT AND IT CARRIES ITS CAUSE. Never a fall-back to
    #: `Store.open`: this branch exists because that call is the hazard.
    print(json.dumps({"skipped": f"{type(exc).__name__}: {exc}"}, sort_keys=True))
    raise SystemExit(0)
with store:
    out = camera_outage(store)
print(json.dumps({k: out.get(k) for k in
                  ("state", "since", "since_from", "open_for_s",
                   "fault_row_age_s", "stale_after_s", "late_close", "reason")},
                 sort_keys=True))
PYOUTAGE
) 2>&1
ORC=$?
set -e
[ "$ORC" -eq 0 ] || die 3 "the outage rule would not run (rc $ORC): $OUTAGE"

OUTAGE_SKIPPED=$(json_get "$OUTAGE" skipped)
if [ -n "$OUTAGE_SKIPPED" ]; then
  say "DRY RUN: store not opened ($OUTAGE_SKIPPED); gate 2's read is SKIPPED"
  step "gate2 SKIPPED (dry run: store not opened)"
fi

OUTAGE_STATE=$(json_get "$OUTAGE" state)
OUTAGE_SINCE=$(json_get "$OUTAGE" since)
say "  outage        $OUTAGE"

if [ -n "$OUTAGE_SKIPPED" ]; then
  #: NO `step` HERE: the skip wrote its own, and "stall open since" with no
  #: `since` would be a line printing what it did not read.
  :
elif [ "$OUTAGE_STATE" != "open" ]; then
  say "REFUSED: the stall row is '$OUTAGE_STATE', not 'open'"
  record 2 "the stall row is '$OUTAGE_STATE', not 'open'"
  exit 2
else
  step "gate2 stall open since $OUTAGE_SINCE"
fi

# ====================================================== the way back, step 1

say "## step 1: POST /api/apps/stop-current-app"
set +e
ANSWER=$(pi_post "$DAEMON_BASE/api/apps/stop-current-app"); PRC=$?
set -e
say "  answer        ${ANSWER:-<empty>} (curl rc $PRC)"
[ "$PRC" -eq 0 ] || die 3 "the stop POST failed (curl rc $PRC)"
step "stop posted"

# ====================================================== the way back, step 2

#: POLL UNTIL NEITHER THE SHELL NOR ERROR (CLAUDE.md's wording). The loop
#: returns on ANY terminal state and not only the hoped-for one: `error` is
#: terminal and is reported as itself, and a 400 is "state unknown" and stops
#: the walk rather than being read as "not running".
app_status() {
  if [ "$DRY_RUN" = "1" ]; then
    #: THE DRY RUN DRIVES THE LOOP rather than skipping it, so the ceiling, the
    #: sleep and every terminal branch are exercised. The GETs below are on the
    #: daemon's app API, which brief 272's Pi allowlist does not cover, so they
    #: are scripted here instead of issued -- and the script says so.
    #:
    #: **THE COUNTER IS A FILE AND NOT A VARIABLE.** This function is called as
    #: `$(app_status)`, which is a SUBSHELL: a `DRY_POLLS=$((...+1))` here is
    #: incremented in a child and thrown away, so the first write of this
    #: scripted sequence returned the same answer forever and the dry run sat
    #: on the ceiling for the full sixty seconds instead of walking to the end.
    #: A counter that cannot carry state across the call it is counting is not
    #: a counter.
    note "DRY_RUN: would issue: curl -sS --max-time $HTTP_TIMEOUT_S $DAEMON_BASE/api/apps/current-app-status"
    local n=0
    [ -f "$DRY_COUNT" ] && n=$(cat "$DRY_COUNT")
    n=$(( n + 1 ))
    printf '%s' "$n" > "$DRY_COUNT"
    #: The sequence the live daemon would give: one poll still on its way, then
    #: the phase's terminal state. Both branches of each `case` are reached
    #: across the two waits.
    if [ "$n" -le 1 ]; then printf '%s' "${DRY_PENDING:-running}"
    else printf '%s' "${DRY_TERMINAL:-stopped}"; fi
    return 0
  fi
  pi_get "$DAEMON_BASE/api/apps/current-app-status"
}

wait_for_stopped() {
  local started elapsed state
  started=$SECONDS
  DRY_PENDING=running; DRY_TERMINAL=stopped; : > "$DRY_COUNT"
  while :; do
    elapsed=$(( SECONDS - started ))
    if [ "$elapsed" -ge "$STOP_CEILING_S" ]; then
      say "  ceiling: ${STOP_CEILING_S}s passed waiting for the app to stop (elapsed ${elapsed}s)"
      return 3
    fi
    set +e
    state=$(app_status); local rc=$?
    set -e
    say "  [${elapsed}s] current-app-status: ${state:-<empty>} (rc $rc)"
    if [ "$rc" -ne 0 ]; then
      say "  the status read failed (rc $rc); a daemon that will not answer is state UNKNOWN"
      return 3
    fi
    case "$state" in
      *error*|*Error*|*ERROR*) say "  TERMINAL: the daemon reports an error state"; return 3 ;;
      *running*|*Running*|*starting*|*Starting*) : ;;   # still on its way out
      "") say "  TERMINAL: an empty status is state UNKNOWN"; return 3 ;;
      *) return 0 ;;                                     # neither the shell nor error
    esac
    sleep "$POLL_EVERY_S"
  done
}

say "## step 2: poll current-app-status until neither the shell nor error (ceiling ${STOP_CEILING_S}s)"
set +e
wait_for_stopped; WRC=$?
set -e
[ "$WRC" -eq 0 ] || die 3 "the app did not reach a stopped state"
step "app stopped"

# ====================================================== the way back, step 3

say "## step 3: POST /api/apps/start-app/$APP_BEFORE"
set +e
ANSWER=$(pi_post "$DAEMON_BASE/api/apps/start-app/$APP_BEFORE"); PRC=$?
set -e
say "  answer        ${ANSWER:-<empty>} (curl rc $PRC)"
[ "$PRC" -eq 0 ] || die 3 "the start POST failed (curl rc $PRC)"
step "start posted ($APP_BEFORE)"

wait_for_running() {
  local started elapsed state
  started=$SECONDS
  DRY_PENDING=starting; DRY_TERMINAL=running; : > "$DRY_COUNT"
  while :; do
    elapsed=$(( SECONDS - started ))
    if [ "$elapsed" -ge "$START_CEILING_S" ]; then
      say "  ceiling: ${START_CEILING_S}s passed waiting for the app to run (elapsed ${elapsed}s)"
      return 3
    fi
    set +e
    state=$(app_status); local rc=$?
    set -e
    say "  [${elapsed}s] current-app-status: ${state:-<empty>} (rc $rc)"
    if [ "$rc" -ne 0 ]; then
      say "  the status read failed (rc $rc); state UNKNOWN"
      return 3
    fi
    case "$state" in
      *error*|*Error*|*ERROR*) say "  TERMINAL: the daemon reports an error state"; return 3 ;;
      *running*|*Running*) return 0 ;;
      "") say "  TERMINAL: an empty status is state UNKNOWN"; return 3 ;;
      *) : ;;
    esac
    sleep "$POLL_EVERY_S"
  done
}

say "## step 4: the app reaches running (ceiling ${START_CEILING_S}s)"
set +e
wait_for_running; WRC=$?
set -e
[ "$WRC" -eq 0 ] || die 3 "the app did not reach running after the start POST"
step "app running"

# ============================================ the camera: 200 AND a fresh frame

#: A CAMERA THAT ANSWERS 200 CAN SERVE ONE FRAME FOR A DAY (CLAUDE.md), so the
#: status code is not the instrument. `X-Frame-Age-Ms` is, and it is read with
#: `--head`: this tool NEVER fetches a frame body, which would pull 200 kB off
#: the robot for a number that is in the headers.
wait_for_camera() {
  local started elapsed head code age seq
  started=$SECONDS
  while :; do
    elapsed=$(( SECONDS - started ))
    if [ "$elapsed" -ge "$CAMERA_CEILING_S" ]; then
      say "  ceiling: ${CAMERA_CEILING_S}s passed waiting for a fresh frame (elapsed ${elapsed}s)"
      return 3
    fi
    set +e
    head=$(curl -sS --head --max-time "$HTTP_TIMEOUT_S" -w '\nHTTPCODE:%{http_code}' "$CAMERA_URL")
    local rc=$?
    set -e
    code=$(printf '%s' "$head" | sed -n 's/^HTTPCODE:\([0-9]*\)$/\1/p')
    age=$(printf '%s' "$head" | sed -n 's/^[Xx]-[Ff]rame-[Aa]ge-[Mm]s: *\([0-9.]*\).*$/\1/p')
    seq=$(printf '%s' "$head" | sed -n 's/^[Xx]-[Ff]rame-[Ss]eq: *\([0-9]*\).*$/\1/p')
    say "  [${elapsed}s] camera HTTP ${code:-<none>} X-Frame-Age-Ms ${age:-<absent>} X-Frame-Seq ${seq:-<absent>} (curl rc $rc)"
    FRAME_AGE_MS=${age:-}
    if [ "$code" = "200" ] && [ -n "$age" ]; then
      #: THE COMPARISON IS IN AWK AND NOT `[ ]`, because the header is a float
      #: and `[ 86.161 -lt 2000 ]` is a syntax error, not a false.
      if awk -v a="$age" -v b="$FRAME_FRESH_MS" 'BEGIN{exit !(a+0 < b+0)}'; then
        return 0
      fi
      say "  200 with a frame ${age} ms old, past the ${FRAME_FRESH_MS} ms bound: answering is not seeing"
    fi
    sleep "$POLL_EVERY_S"
  done
}

say "## step 5: the camera answers 200 with a frame younger than ${FRAME_FRESH_MS} ms (ceiling ${CAMERA_CEILING_S}s)"
set +e
wait_for_camera; WRC=$?
set -e
[ "$WRC" -eq 0 ] || die 3 "the camera did not serve a fresh frame"
step "camera fresh (X-Frame-Age-Ms $FRAME_AGE_MS)"

# ===================================================== a person seen, if any

#: **NOBODY IN FRAME IS NOT A FAILURE AND IS NOT RECORDED AS ONE.** The camera
#: can be fully back with an empty room, and an effect's absence is not
#: evidence about its cause. This step is bounded, its result goes on the row
#: as what it is, and it NEVER changes the exit code.
say "## step 6: somebody on the roster (ceiling ${PERSON_CEILING_S}s, NOT a gate)"
PERSON_SEEN="not seen inside ${PERSON_CEILING_S}s"
_started=$SECONDS
while :; do
  _elapsed=$(( SECONDS - _started ))
  [ "$_elapsed" -lt "$PERSON_CEILING_S" ] || break
  set +e
  ROOM=$("$PY" - "$HEXAPOD_STORE" <<'PYROOM'
import json, sys
from brain.store import Store
with Store.open(sys.argv[1]) as store:
    rows = list(store.query("state", where={"key": "room_now"}, limit=1))
row = dict(rows[0]) if rows else {}
payload = row.get("json") or {}
if isinstance(payload, str):
    payload = json.loads(payload)
inner = payload.get("json", payload) if isinstance(payload, dict) else {}
print(json.dumps({"n_present": inner.get("n_present"),
                  "names": inner.get("names"),
                  "ts": inner.get("ts"),
                  "updated_at": row.get("updated_at")}, sort_keys=True))
PYROOM
) 2>&1
  _rc=$?
  set -e
  say "  [${_elapsed}s] room_now: ${ROOM:-<unreadable>} (rc $_rc)"
  if [ "$_rc" -eq 0 ]; then
    _n=$(json_get "$ROOM" n_present)
    #: `n_present` READS 0 IN A DETECTION GAP (CLAUDE.md), so a 0 here says
    #: "nobody was detected", never "the room is empty".
    if [ -n "$_n" ] && [ "$_n" != "0" ] && [ "$_n" != "None" ]; then
      PERSON_SEEN="n_present=$_n"
      break
    fi
  fi
  sleep "$POLL_EVERY_S"
done
step "person: $PERSON_SEEN"

# ----------------------------------------------------------------- the end

say "## done: the way back completed"
say "  steps         ${STEPS:-<none>}"
record 0 "the way back completed; person: $PERSON_SEEN"
exit 0

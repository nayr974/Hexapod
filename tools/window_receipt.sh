#!/usr/bin/env bash
# A FOUR-GATES RECEIPT WITH TIER A STOPPED, WHOSE RESTART DOES NOT DEPEND ON THE
# SESSION THAT LAUNCHED IT.
#
# 2026-10-10: the previous version owned the whole window in one shell -- stop,
# gates, start, with the start in every exit path. That guarantees the restart
# against a GATES failure and guarantees NOTHING against the process itself
# being killed, which is what happened: the session ended between the stop and
# the gates and Tier A stayed down 62 HOURS. `restart=unless-stopped` cannot
# help, because an explicit `docker stop` marks the container stopped and the
# policy honours that deliberately.
#
# So the restart gets an owner that outlives this script: a transient --user
# timer, ARMED BEFORE the stop, cancelled only on a clean finish. If this
# script, its shell, or the whole session dies, the timer still fires. Driven to
# a successful no-op fire on 2026-10-12 21:28:15Z before being trusted; the
# journal line is the record, because ExecMainStartTimestamp stays EMPTY on a
# transient unit even after it runs.
#
# Run this itself under `systemd-run --user` so even the script is not a child
# of the session -- and arm it with `tools/arm_watcher.sh`, never a hand-rolled
# `systemd-run` and never `nohup ... &`:
#
#   tools/arm_watcher.sh --task <NNN> --unit gates<NNN> --ceiling 5100 \
#       -- tools/window_receipt.sh <worktree> <archive-dir> <guard-min> \
#          --window-minutes 70 --engine-outage tier-a
#
# Usage: tools/window_receipt.sh <worktree> <archive-dir> <guard-min> [grid flags]
#
# 2026-10-19, BRIEF 235: THIS FILE IS NOW TRACKED, AND THAT IS THE POINT. It
# lived in `~/bench-archive/` for its whole life -- on origin ZERO times and
# never once (`git log --all --diff-filter=ADR -- '*window_receipt*'` was empty),
# 419 lines beside five dated `.bak` copies, while CLAUDE.md cited
# `window_receipt.sh:78` as though a reader could open it. It was also the
# `box_census.sh` no-caller fault on the one file standing between this box and
# another 62-hour outage: on 2026-10-19 all FIVE of the last three days' receipts
# launched `four_gates.sh` DIRECTLY and not one came through here, four of them
# declaring `--engine-outage tier-a` -- which `four_gates.sh` treats as a bare
# DECLARATION, having no executable `docker` line anywhere in it. So four
# receipts announced an outage over an engine that never stopped (`RestartCount
# 0`, `StartedAt 2026-10-18T21:14:57Z`). `tools/arm_watcher.sh` now REFUSES that
# launch (235 step 3), which is the belt to this brace.
#
# 2026-10-16, TASK 193 STEPS 6 AND 7: THE OUTAGE IS NOW CONDITIONAL. Whether
# Tier A is stopped at all is decided by `tools/receipt_mode.py` from the SPAN
# (RYAN-DECISIONS 76), not by this command line. A LIGHT span runs `make lint`
# and one `make test`, stops nothing, and arms no guard; a FULL span behaves
# exactly as every receipt before today. And the receipt now RECORDS WHAT THE
# WINDOW COST -- his turns and the faculty passes the outage ate -- which it had
# never done: this file had no cost line at all and the rule was kept by hand.
set -uo pipefail

#: =========================== WHERE THIS FILE IS, AND WHAT THAT CANNOT RESOLVE
#: **THE REPO ROOT IS DERIVED FROM THIS FILE'S OWN LOCATION, NEVER SPELLED.** The
#: two boxes spell `~/Repos` differently, and this file carried
#: `/home/ryan/Repos/Hexapod/.venv` as a literal -- right on gx10-1 and a lie
#: anywhere else. Derived the way `tools/four_gates.sh:154-155` and
#: `tools/arm_watcher.sh:64-65` derive theirs, so three tools in one tree do not
#: hold three answers.
#:
#: **AND HERE IS WHAT THE DERIVATION CANNOT RESOLVE, SAID OUT LOUD INSTEAD OF
#: PAPERED OVER WITH A `cwd` FALLBACK.** Until today this file lived in
#: `~/bench-archive`, OUTSIDE ANY CHECKOUT: there `$HERE/..` is `$HOME`, which is
#: not a repo root, and a clause of this kind can NEVER resolve. A fallback to the
#: caller's cwd would have done all the work and would have been wrong exactly
#: when it mattered -- a stray copy taking a receipt of a tree it was never in,
#: and stopping the robot's engine to do it. **So the guard is a REFUSAL and the
#: refusal is the actual mechanism:** if this file is not inside a checkout that
#: also holds `tools/four_gates.sh`, it stops here, before anything is armed,
#: stopped, or even created. (The STORE is not derivable from a repo root at all;
#: see the paths block below, which says so rather than pretending.)
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || {
  echo "REFUSING: cannot resolve this script's own directory" >&2; exit 91; }
SELF_REPO=$(cd -- "$HERE/.." && pwd -P) || {
  echo "REFUSING: cannot resolve $HERE/.." >&2; exit 91; }
#: RUN BARE, THE STATUS CAPTURED ON ITS OWN LINE. Never `git ... | grep`: a pipe
#: hands back the last command's status, and this one gates whether an engine is
#: stopped.
git -C "$SELF_REPO" rev-parse --is-inside-work-tree >/dev/null 2>&1
IN_TREE=$?
if [ "$IN_TREE" != 0 ] || [ ! -f "$SELF_REPO/tools/four_gates.sh" ]; then
  if [ -f "$SELF_REPO/tools/four_gates.sh" ]; then _fg=yes; else _fg=no; fi
  echo "REFUSING: this script is not inside a checkout that holds tools/four_gates.sh." >&2
  echo "  derived: HERE=$HERE  SELF_REPO=$SELF_REPO" >&2
  echo "  git rev-parse --is-inside-work-tree rc=$IN_TREE; four_gates.sh present: $_fg" >&2
  echo "  This is the untracked-copy fault brief 235 exists to end: for its whole life" >&2
  echo "  this script ran from ~/bench-archive, where that derivation can NEVER resolve," >&2
  echo "  and a cwd fallback would have hidden it. NOTHING HAS BEEN ARMED, STOPPED OR" >&2
  echo "  CREATED. Run tools/window_receipt.sh from the tree you mean to take a receipt of." >&2
  exit 91
fi

#: **THE DEFAULT IS 90 MINUTES AND 70 WAS STRUCTURALLY TOO SHORT** (gx10-1,
#: measured on this script's FIRST PRODUCTION RUN, 2026-10-19, results 237
#: section 9). The guard is cancelled only on a CONFIRMED-UP finish, and
#: confirmation means polling until the engine SERVES -- which took **558 s**
#: after `docker start`, because the engine loads ~99 GiB of weights. So the
#: guard fires inside the serve wait whenever the gates exceed about 61
#: minutes; that run's gates took 69.2, so at 70 it was ALWAYS going to fire.
#: It did, 46 s after the script's own `docker start`, as a harmless no-op on
#: an already-running container -- harmless by luck, not by design, since on a
#: slower receipt it would fire mid-gates and restart the engine under the
#: replay arm the stop exists for. 90 clears the `arm_watcher` ceiling the
#: header recommends (5100 s = 85 min) plus the load.
W="${1:?worktree}"; OUT="${2:?archive dir}"; GUARD_MIN="${3:-90}"
#: **AND IT IS VALIDATED, BECAUSE AN OMITTED POSITIONAL EATS THE FIRST GRID
#: FLAG.** `${3:-90}` defaults only when there is no third argument AT ALL; in
#: the documented invocation there are always grid flags after it, so omitting
#: the ceiling makes `$3` the flag -- measured: the guard armed as
#: `--on-active=--window-minutesmin`, which systemd cannot parse, so the window
#: would have run with NO usable restore timer while the log said GUARD ARMED.
#: That is the 62-hour fault wearing an armed guard's clothes. Found by the arm
#: written to pin the default (`test_THE_DEFAULT_GUARD_CEILING_IS_90_MINUTES...`),
#: not by reading. So a non-numeric ceiling REFUSES here, before anything is
#: armed, stopped or created -- the same fail-closed shape as the repo-root
#: refusal above, and for the same reason: the failure is invisible otherwise.
case "$GUARD_MIN" in
  ''|*[!0-9]*)
    #: **`echo`, NOT `log`, BECAUSE THIS RUNS BEFORE `log()` IS DEFINED.** The
    #: first cut used `log` here and every line read `log: command not found`
    #: while the exit code was still 92 -- a refusal that refuses correctly and
    #: says nothing, which is the one shape a reader cannot act on. Found by the
    #: arm asserting the MESSAGE and not only the status.
    echo "REFUSING: guard minutes must be a whole number, got '$GUARD_MIN'." >&2
    echo "  The third positional is the guard ceiling; if you omitted it, \$3 is your" >&2
    echo "  first grid flag and the guard would arm at a ceiling systemd cannot parse." >&2
    echo "  NOTHING HAS BEEN ARMED, STOPPED OR CREATED. Re-run as:" >&2
    echo "    tools/window_receipt.sh <worktree> <archive-dir> <guard-min> [grid flags]" >&2
    exit 92 ;;
esac
shift 3 2>/dev/null || shift $#
#: 2026-10-15: EVERY REMAINING ARGUMENT IS FORWARDED TO `four_gates.sh`, which is
#: how task 180's grid flags reach the receipt HEADER. Until today this script
#: called the gates with the output dir alone, so no receipt ever carried a grid
#: verdict and the grid was consulted by hand beside it -- a record kept in an
#: operator's message instead of in the artefact. Ryan, 2026-10-15: downtime is
#: never a concern, so the grid PRINTS and never HOLDS; the verdict and the job
#: the window would kill belong in the header where a later reader finds them
#: without us.
#:
#: 2026-10-15, LATER: DO NOT PASS `--force-window`. Task 189 removed the gates'
#: exit-95 hold, so there is nothing left to force; the flag is accepted and
#: IGNORED with a printed note today and comes out of `four_gates.sh` outright in
#: whichever brief touches the gate next. It was never in this file -- it was
#: typed on the caller's command line, which is exactly why nobody could grep for
#: it, and why a flag removed upstream would have killed the next receipt at argv
#: parsing (exit 2 before gate 1, the --collect unit reaped, `is-active` reading
#: `inactive` over an empty output directory: indistinguishable from "still
#: starting", on the box that stops the robot's engine).
GRID_ARGS=("$@")
GUARD=hexapod-tier-a-restore
#: THE WINDOW'S TWO BOUNDS, EMPTY UNTIL MEASURED. Empty means ABSENT and is
#: tested for as such downstream -- never defaulted to 0, which would read as a
#: measurement (a `getattr` default cannot report ABSENT, CLAUDE.md).
STOP_TS=""
SERVE_LINE_TS=""
mkdir -p "$OUT/gates"

log() { echo "$(date -u +%FT%T.%3NZ) $*"; }

#: ========================= THE VENV AND THE STORE, DERIVED (brief 235 step 1)
#: **ABOVE THE CLASSIFIER CALL ON PURPOSE, AND THAT MOVE IS A FIX.** These two
#: exports used to sit ~180 lines below, just before `four_gates.sh` was invoked
#: -- so THIS script asked `receipt_mode.py` with `UV_PROJECT_ENVIRONMENT` UNSET
#: and `four_gates.sh` asked it with the variable EXPORTED. The classifier's
#: interpreter search honours that variable FIRST (`receipt_mode.py:196`), then
#: the tree's own `.venv` (`:199`), then the main checkout's via
#: `--git-common-dir` (`:201-205`). On this box both routes land on the same
#: interpreter, so the two readers agreed BY COINCIDENCE -- while the MODE block
#: below claims they are asked "to the letter -- same `python3`, same `--repo`,
#: same `FOUR_GATES_MODE_TOOL`", and the ENVIRONMENT was the one thing that
#: differed. A divergence there is an engine stopped for a receipt that then runs
#: two gates, or a replay arm run against a live engine, and nothing else
#: records it.
#:
#: THE MAIN CHECKOUT IS WHERE THE VENV LIVES. A worktree on this box has none:
#: the push gate refuses a `.venv` under the tree being pushed. Resolved exactly
#: as `receipt_mode.py:201-205` resolves it, from `--git-common-dir`, because two
#: spellings of one derivation is how `pcm_sec` happened.
venv_root() {
  local tree="$1" common root
  common=$(git -C "$tree" rev-parse --git-common-dir 2>/dev/null)
  [ -n "$common" ] || return 1
  case "$common" in
    /*) root=$(dirname -- "$common") ;;
    *)  root=$(cd -- "$tree/$common/.." 2>/dev/null && pwd -P) || return 1 ;;
  esac
  [ -d "$root/.venv" ] || return 1
  printf '%s\n' "$root"
}
#: **AN UNRESOLVED VENV IS LEFT UNSET AND SAID TO BE UNSET.** Pointing it at a
#: guess would make the replay trigger collect through the wrong interpreter and
#: answer confidently; leaving it ABSENT makes that trigger raise `Unmeasured`,
#: which `classify` turns into FULL WITH THE REASON NAMED
#: (`receipt_mode.py:208-211`, carried into the verdict at `:302-307`). The
#: expensive mode with a printed reason is the safe failure; a silent guess is
#: not, and an empty default that reads as a measurement is the fault family
#: this file is littered with notes about.
if [ -n "${UV_PROJECT_ENVIRONMENT:-}" ]; then
  VENV_SRC="the caller's environment (honoured first, as receipt_mode.py:196 does)"
elif _vr=$(venv_root "$W"); then
  export UV_PROJECT_ENVIRONMENT="$_vr/.venv"
  VENV_SRC="the main checkout of the worktree under test ($_vr), via --git-common-dir"
elif _vr=$(venv_root "$SELF_REPO"); then
  export UV_PROJECT_ENVIRONMENT="$_vr/.venv"
  VENV_SRC="the main checkout of THIS script's own tree ($_vr), via --git-common-dir"
else
  VENV_SRC="NOT RESOLVED: no .venv found from $W or $SELF_REPO, so it is left UNSET on purpose -- the classifier raises Unmeasured on its replay trigger and takes FULL with the reason named"
fi
export UV_NO_SYNC=1
#: **THE STORE IS NOT DERIVABLE FROM A REPO ROOT AT ALL, and naming that is half
#: the point of this block.** It is an XDG data path outside every checkout:
#: `~/.local/share/hexapod/hexapod.db`, in `share` and NOT `state` -- it has been
#: spelled both ways on this box. `$HOME` is the only derivation it has.
#: `window_cost.py:218` carries the same default, and `--db` is still passed
#: EXPLICITLY below so the receipt RECORDS which store was read instead of
#: inheriting a default silently.
STORE=${HEXAPOD_STORE:-$HOME/.local/share/hexapod/hexapod.db}
log "######## paths (235): this script's tree $SELF_REPO"
if [ "$SELF_REPO" = "$W" ]; then
  log "  worktree under receipt $W -- the same tree this script is tracked in"
else
  log "  worktree under receipt $W -- a DIFFERENT tree from this script's; the gates"
  log "  and the classifier are run against \$W, this script's location only decides"
  log "  whether it is allowed to run at all"
fi
log "  UV_PROJECT_ENVIRONMENT=${UV_PROJECT_ENVIRONMENT:-<unset>}"
log "    from $VENV_SRC"
log "  store $STORE (not derivable from the repo root; from \$HOME)"

#: ====================================================== THE MODE (193 step 6)
#: **WHETHER TIER A IS STOPPED AT ALL IS A FUNCTION OF THE SPAN, NOT OF THIS
#: COMMAND LINE.** RYAN-DECISIONS 76. `tools/receipt_mode.py` owns the
#: classification and this script does NOT re-implement its trigger list: two
#: copies of a trigger list is how `pcm_sec` happened.
#:
#: Asked the way `four_gates.sh` asks it, to the letter -- same `python3`, same
#: `--repo`, same `FOUR_GATES_MODE_TOOL` override, same rc-to-mode mapping --
#: because THE TWO READERS MUST NOT DIVERGE. Each asks the classifier once. If
#: this script read FULL where the gates read LIGHT it would stop the engine and
#: then be refused at argv parsing with Tier A already down; if it read LIGHT
#: where they read FULL it would run the replay arm against a live engine. The
#: VERDICT section below reads the mode back OUT OF THE RECEIPT and compares --
#: a witness downstream of the gates' own decision, not an echo of this one.
#:
#: **THE EXIT STATUS IS READ BARE.** A command substitution is not a pipe, so
#: `$?` on the next line is the tool's own; `python3 ... | tee` hands back tee's.
#: Read through a pipe twice on this box on 2026-10-15, once giving `sed`'s
#: status where `apparmor_parser`'s was the whole question.
MODE_TOOL=${FOUR_GATES_MODE_TOOL:-$W/tools/receipt_mode.py}
MODE_OUT=$(python3 "$MODE_TOOL" --repo "$W" 2>&1)
MODE_RC=$?
case "$MODE_RC" in
  0) MODE=LIGHT ;;
  1) MODE=FULL ;;
  *) MODE=FULL ;;
esac
#: **A CLASSIFIER THAT CANNOT ANSWER GETS THE EXPENSIVE MODE, NEVER THE CHEAP
#: ONE.** rc 2 is "the tree is DIRTY" or "I could not read the span", and a LIGHT
#: receipt over an unreadable span is the convincing-green fault with an hour of
#: gates missing behind it. Failing to FULL costs ~58 minutes; failing to LIGHT
#: costs a green that covered less than it looked like. A MISSING tool lands
#: here too -- `python3` exits 2 on a file it cannot open -- which is why a
#: worktree older than 193 takes FULL rather than the cheap mode by accident.
if [ "$MODE_RC" != 0 ] && [ "$MODE_RC" != 1 ]; then
  MODE_OUT="$MODE_OUT
reason: the classifier exited $MODE_RC (it could not answer), so this receipt takes FULL -- the expensive mode is the safe one when the span is unreadable"
fi
log "######## MODE $MODE  (classifier rc=$MODE_RC, tool $MODE_TOOL)"
#: TAKEN VERBATIM AND WHOLE, NOT RE-RENDERED, AND EVERY FIRING TRIGGER WITH IT:
#: a reader who fixes the one reason printed must not then discover a second.
#: Whole and not `head -1` for a second reason -- under `--allow-dirty` the tool
#: prints a `warning:` line ABOVE its `mode:` line, so "the first line" is not
#: reliably the mode on every path the tool has.
printf '%s\n' "$MODE_OUT" | sed 's/^/    /'
#: THE REPLAY TRIGGER IS NO LONGER BLIND, and the CAUTION block that used to
#: stand here has been DELETED rather than left to fire. It tested
#: `[ -x "$W/.venv/bin/python" ]` -- a repo-local venv the push gate REFUSES
#: (exit 11) -- so it was true on every receipt this box takes, and it claimed
#: the classifier "returns an empty set". Both halves are now wrong:
#: `receipt_mode.py:194-207` resolves `UV_PROJECT_ENVIRONMENT` FIRST (`:196`),
#: then the tree (`:199`), then the main checkout (`:201-205`), and `:208-211`
#: RAISES `Unmeasured` when none of the three exists; `:302-307` carries that
#: reason into the verdict. (RE-READ 2026-10-19 for brief 235: the citations
#: this comment used to carry -- `:147-156`, `:158-161`, `:303-306` -- were
#: right when written and two of the three had MOVED, onto `span_paths`'
#: merge-base code, which is about a different question entirely. A citation
#: right when written and moved by another commit is caught only by a re-read at
#: merge time; this was one.) A
#: blind trigger now prints itself, so this wrapper does not need to guess at
#: one -- and a warning that fires every time is not a warning.

#: `--force-window` IS REFUSED HERE, BEFORE ANYTHING IS ARMED OR STOPPED. Today
#: `four_gates.sh` accepts and IGNORES it (189 step 0b); the day it comes out
#: altogether a caller who still types it dies at argv parsing WITH THE ENGINE
#: ALREADY DOWN, over an empty output directory that `is-active` reads as
#: `inactive` -- indistinguishable from "still starting", on the box that stops
#: the robot's engine. It was never in this file: it is typed on the caller's
#: command line, which is exactly why nobody could grep for it. Refusing before
#: the stop costs a mistyped command line ten seconds and a correct one nothing.
for _a in "${GRID_ARGS[@]}"; do
  if [ "$_a" = "--force-window" ]; then
    log "REFUSING: --force-window is in the forwarded arguments. Task 189 removed the gates'"
    log "  exit-95 hold, so there is nothing left to force, and the flag is on its way out of"
    log "  four_gates.sh entirely. NOTHING HAS BEEN ARMED OR STOPPED. Re-run without it."
    exit 2
  fi
done

#: **A LIGHT RECEIPT DECLARES NO OUTAGE, SO THE FLAG MUST NOT REACH THE GATES.**
#: `four_gates.sh` REFUSES `--engine-outage` under LIGHT and exits 2 before gate
#: 1, deliberately: silently accepting it would let this wrapper keep stopping
#: Tier A for a two-gate run, which is the ~58 minutes ruling 76 exists to stop
#: paying. **This wrapper passed `--engine-outage` UNCONDITIONALLY until today**,
#: so the first LIGHT span would have armed the guard, stopped the engine, been
#: refused at argv parsing, and published nothing -- an outage paid for zero
#: gates. The flag is dropped from the forwarded arguments and the drop is
#: PRINTED, because a wrapper that quietly rewrites its caller's argv is its own
#: fault family.
#:
#: Only the two-token form is dropped: that is the only form the gates' parser
#: accepts. `--engine-outage=tier-a` is deliberately LEFT ALONE so their own
#: "unknown flag" refusal still speaks, rather than this filter swallowing a
#: usage error and inventing a clean run.
if [ "$MODE" = LIGHT ] && [ ${#GRID_ARGS[@]} -gt 0 ]; then
  _keep=(); _drop=(); _i=0
  while [ "$_i" -lt ${#GRID_ARGS[@]} ]; do
    if [ "${GRID_ARGS[$_i]}" = "--engine-outage" ]; then
      _drop+=("${GRID_ARGS[$_i]}" "${GRID_ARGS[$((_i+1))]:-<no value>}")
      _i=$((_i+2))
    else
      _keep+=("${GRID_ARGS[$_i]}"); _i=$((_i+1))
    fi
  done
  if [ ${#_drop[@]} -gt 0 ]; then
    GRID_ARGS=("${_keep[@]}")
    log "  LIGHT: dropped ${_drop[*]} from the forwarded arguments -- a LIGHT receipt runs"
    log "  lint and one test, so there is no replay arm and no reason to stop an engine."
  fi
fi
#: **AS GIVEN, AND THE LABEL SAYS SO.** This line is printed BEFORE the FULL
#: branch below can add this wrapper's own declaration, so it is a reading of a
#: value that still changes -- a published field frozen at boot beside a live
#: sibling (CLAUDE.md). The line the gates are actually called with is printed
#: immediately above the call, where nothing can come between the two.
log "  forwarded to four_gates.sh (AS GIVEN by the caller): ${GRID_ARGS[*]:-<none>}"

arm_guard() {
  systemctl --user reset-failed "$GUARD.service" 2>/dev/null
  systemctl --user stop "$GUARD.timer" 2>/dev/null
  systemd-run --user --on-active="${GUARD_MIN}min" --unit="$GUARD" \
    --timer-property=AccuracySec=1s /usr/bin/docker start qwen38-flash >/dev/null 2>&1
  local t
  t=$(systemctl --user list-timers "$GUARD.timer" --no-pager 2>/dev/null | sed -n 2p | tr -s ' ' | cut -d' ' -f1-4)
  if [ -z "$t" ]; then log "GUARD FAILED TO ARM -- REFUSING TO STOP THE ENGINE"; return 1; fi
  log "GUARD ARMED, fires $t regardless of what happens to this script"
}
disarm_guard() { systemctl --user stop "$GUARD.timer" 2>/dev/null; log "guard disarmed (clean finish)"; }

start_engine() {
  log "docker start qwen38-flash"
  docker start qwen38-flash >/dev/null 2>&1
  local started; started=$(docker inspect qwen38-flash --format '{{.State.StartedAt}}')
  for i in $(seq 1 150); do
    local st; st=$(docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null)
    [ "$st" != "running" ] && { log "  CONTAINER '$st' -- died during load"; return 3; }
    local c; c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:18300/v1/models 2>/dev/null)
    if [ "$c" = "200" ]; then
      # THE SERVE LINE BY TIMESTAMP, NOT BY COUNT: `docker logs` spans every
      # start this container has ever had, so a count reads as "up" on a stale
      # line. It must be NEWER than this start.
      local last; last=$(docker logs --timestamps qwen38-flash 2>&1 | grep 'Application startup complete' | tail -1 | awk '{print $1}')
      log "  TierA 200 after ~$((i*6))s; last serve line $last; this start $started"
      if [[ "$last" > "$started" ]]; then
        #: **THE WINDOW ENDS AT THIS LINE, AND ONLY WHEN IT IS FRESH** (193 step
        #: 7). A restart that is stopped again before it ever serves does NOT end
        #: a window: taking the `docker start` as the end reported 15 minutes on
        #: 2026-10-15 where the robot-facing figure was 26.7. So this is set on
        #: THIS branch alone -- not on the stale branch, not at the ceiling --
        #: and an empty one downstream means ABSENT, never zero.
        SERVE_LINE_TS=$(printf '%s' "$last" | cut -c1-19)
        log "  serve line is NEWER than this start -- up (window end $SERVE_LINE_TS)"
        return 0
      else log "  SERVE LINE IS STALE -- 200 without a fresh startup line, NOT calling it up"; return 5; fi
    fi
    sleep 6
  done
  log "  CEILING: /v1/models never reached 200 in 15 min"; return 4
}

log "######## pre-state: $(docker inspect qwen38-flash --format '{{.State.Status}}') TierA=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:18300/v1/models)"
log "######## tree $(git -C "$W" rev-parse HEAD^{tree}) HEAD $(git -C "$W" rev-parse HEAD) dirty $(git -C "$W" status --porcelain | wc -l)"
for o in 30 180 400; do log "  clock SOURCE before: test-clock.$o.log $(stat -c %y /tmp/test-clock.$o.log 2>/dev/null | cut -d. -f1)"; done

#: ============================================ THE OUTAGE, CONDITIONAL (193/6)
#: **THE TWO CASES ARE WRITTEN OUT SEPARATELY AND NEITHER FALLS THROUGH THE
#: OTHER.** THE GUARD'S ROLE, stated because it is the easy thing to get wrong:
#: the guard exists ONLY because the engine is stopped -- it is a transient timer
#: that runs `docker start` if this script, its shell or the whole session dies
#: mid-window (Tier A was down 62 HOURS on 2026-10-10 for want of it). If
#: nothing is stopped there is nothing to restore, so arming it on a LIGHT run
#: would schedule a `docker start` against a container that never left `running`
#: -- harmless, but it would also mean the log says "GUARD ARMED" on a run that
#: has no window, and a reader cannot then tell an armed guard from a stopped
#: engine. **The real hazard is the other direction**: a wrapper that learns to
#: skip arming is how a future FULL run loses its guard, which is a 62-hour
#: outage. So the arm is bound to the SAME condition as the stop, in the SAME
#: `if`, with the stop two lines below it -- not to a separate flag that could
#: drift apart from it -- and the LIGHT branch is a branch that STOPS NOTHING,
#: not a branch that skips a guard.
#:
#: **A LIGHT RUN ALSO DOES NOT DISARM.** If a previous FULL receipt died and left
#: its guard armed, that timer is the only thing standing between this box and a
#: dead engine; a LIGHT run cancelling a window it knows nothing about would be
#: the fault that guard was written to prevent. LIGHT touches the guard in
#: neither direction.
if [ "$MODE" = FULL ]; then
  #: ============== 251 AMENDMENT ITEM 3: THE BRANCH THAT STOPS IT DECLARES IT
  #:
  #: **`GRID_ARGS` WAS INITIALISED FROM THE OPERATOR'S ARGV AT `:150` AND NEVER
  #: APPENDED TO** -- ten mentions in the pre-251 file, zero appends (measured
  #: here against origin/main 91e1b664; the brief said nine, which was a count of
  #: an earlier revision); the LIGHT block
  #: above only reassigns a NARROWED copy. So `--engine-outage` reached
  #: `four_gates.sh` ONLY WHEN A HUMAN TYPED IT, while under FULL it is THIS
  #: SCRIPT that performs the stop, forty lines below. gates241b's receipt
  #: printed `declared outage: none` on a run that had just stopped an engine,
  #: and the grid made no claim about the jobs its own window would kill.
  #:
  #: The operator saying it twice -- once by starting a FULL run, once by typing
  #: the flag -- is not a mechanism. A rule two sessions can recite and still
  #: break wants a tool (the 2026-10-15 ruling, the same one that produced
  #: `push_gate.sh`'s hold). So the declaration is ROUTED THROUGH ITS OWNER: the
  #: wrapper knows it stopped the engine, therefore the wrapper says so.
  #:
  #: **IT IS IN THE STOP'S OWN `if`** and not in a second `[ "$MODE" = FULL ]`
  #: of its own, for the reason the arm/stop comment below gives: a condition
  #: that could drift apart from the stop is how a future FULL run loses the
  #: half that was bound to it.
  #:
  #: **AND THE CEILING TRAVELS WITH IT.** `four_gates.sh:634` refuses an outage
  #: with no `--window-minutes` and exits 2 BEFORE gate 1, while the stop
  #: happens below and the gates are called after -- so a declaration added
  #: alone would turn "FULL with no grid flags" into an engine stopped for a run
  #: that publishes nothing, which is the outage-for-zero-gates shape 193 step 6
  #: removed from the LIGHT path. The ceiling is not invented here: `$GUARD_MIN`
  #: is the caller's own third positional, the one the restore timer is armed
  #: at, and `four_gates.sh:6` calls `--window-minutes` "the caller's own
  #: ceiling". One quantity, one writer.
  #:
  #: NEITHER IS ADDED TWICE: `four_gates.sh:606` APPENDS to a comma list, so a
  #: second declaration would publish `outage tier-a,tier-a` in the header. The
  #: `=` forms count as present on purpose -- they are not a spelling this
  #: wrapper accepts either, and the gates' own "unknown flag" refusal is the
  #: right speaker for them (the same reasoning as the LIGHT filter above).
  _has_outage=0; _has_window=0
  for _a in "${GRID_ARGS[@]}"; do
    case "$_a" in
      --engine-outage|--engine-outage=*)   _has_outage=1 ;;
      --window-minutes|--window-minutes=*) _has_window=1 ;;
    esac
  done
  if [ "$_has_window" = 0 ]; then
    GRID_ARGS+=(--window-minutes "$GUARD_MIN")
    log "  FULL: added --window-minutes $GUARD_MIN to the forwarded arguments -- the"
    log "  gates refuse a declared outage with no ceiling (four_gates.sh:634), and this"
    log "  is the guard ceiling this run arms its restore timer at."
  fi
  if [ "$_has_outage" = 0 ]; then
    GRID_ARGS+=(--engine-outage tier-a)
    log "  FULL: declared --engine-outage tier-a to the grid -- THIS SCRIPT performs the"
    log "  stop below, so this script declares it; the operator typing it was never the"
    log "  mechanism, and a receipt that reads 'declared outage: none' over a stopped"
    log "  engine is what that cost (gates241b)."
  fi
  arm_guard || exit 70
  log "######## TIER A OUTAGE START"
  #: CAPTURED BEFORE THE STOP AND IN UTC EXPLICITLY. `turns.ts`/`runs.ts` are
  #: UTC ISO with milliseconds and a trailing Z; this box is UTC today, so a
  #: bare `date` would agree BY COINCIDENCE and would be seven hours wrong the
  #: day it is not (`jobs.timezone` is UTC-7 on this same machine). No trailing
  #: Z: `window_cost.py` bounds a TEXT column, where `Z` sorts above `.` and a
  #: `Z` bound drops every row in its own boundary second.
  STOP_TS=$(date -u +%FT%T)
  docker stop -t 30 qwen38-flash >/dev/null 2>&1; _stop_rc=$?
  #: ====== 251 AMENDMENT ITEM 2: A 000 BECAUSE STOPPED IS NOT A 000 BECAUSE ABSENT
  #:
  #: **THIS LINE USED TO SAY THE SAME WORDS OVER TWO OPPOSITE EVENTS.** It read
  #: `state $(docker inspect ...) TierA=... (expect 000)`, and on a box where
  #: `qwen38-flash` DOES NOT EXIST -- gx10-2 today -- `docker inspect` writes
  #: "No such object" to stderr and exits 1, so the capture came back EMPTY and
  #: the line published `state  TierA=000 (expect 000)`. A receipt that stopped
  #: the robot's engine and a receipt that stopped nothing at all printed the
  #: same sentence, and the only tell was a collapsed space -- the one
  #: difference that does not survive being read by a human or pasted into a
  #: message.
  #:
  #: This is the clause-whose-subject-is-absent family, and its cure is that
  #: **the denominator goes IN the verdict line, not beside it**: the reader
  #: quotes ONE line, so that line has to carry what it is a verdict about.
  #: `nvrm over 0 kernel lines` and `a declared outage on a box where the
  #: container does not resolve` are the same shape (CLAUDE.md).
  #:
  #: THREE READINGS ARE CAPTURED BEFORE A WORD IS PRINTED -- the stop's exit,
  #: the inspect's exit, and the status text -- because `$(...)` inside the log
  #: line threw away every exit code it produced. An empty capture is treated as
  #: absent alongside a non-zero exit: a `getattr` default cannot report ABSENT,
  #: and neither can an unchecked command substitution.
  _st=""; _st_rc=0
  _st=$(docker inspect qwen38-flash --format '{{.State.Status}}' 2>/dev/null) || _st_rc=$?
  _tier=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:18300/v1/models)
  #: **AND THE ABSENT BRANCH ITSELF HAD TWO SUBJECTS**, which gx10-2 caught by
  #: measuring its own box rather than agreeing: `command -v docker` RESOLVES
  #: there and only the CONTAINER is missing, so a line reading "no such
  #: container" where docker is gone -- or the reverse -- is the same
  #: conflation one level down, and it is the kind a later reader ACTS on by
  #: installing something. The existing `four_gates.sh` message
  #: "(no docker, or no such container: ...)" conflates exactly these two, and
  #: this branch is not allowed to inherit that. `command -v docker` is the
  #: discriminator and it is read on its own line, never through a pipe.
  _have_docker=yes; command -v docker >/dev/null 2>&1 || _have_docker=no
  if [ "$_have_docker" = no ]; then
    log "  stop at $STOP_TS; state NO DOCKER ON THIS BOX (command -v docker found nothing; docker stop rc=$_stop_rc); TierA=$_tier -- 000 HERE MEANS NO ENGINE HERE: nothing was stopped and this receipt took NO outage"
  elif [ "$_st_rc" -ne 0 ] || [ -z "$_st" ]; then
    log "  stop at $STOP_TS; state NO SUCH CONTAINER qwen38-flash on this box (docker IS present; docker stop rc=$_stop_rc, docker inspect rc=$_st_rc, status empty); TierA=$_tier -- 000 HERE MEANS ABSENT: nothing was stopped and this receipt took NO outage"
  else
    log "  stop at $STOP_TS; state $_st (qwen38-flash present on this box, stopped by this receipt: docker stop rc=$_stop_rc, docker inspect rc=0); TierA=$_tier (expect 000)"
  fi
else
  log "######## NO TIER A OUTAGE -- this span classifies $MODE"
  log "  The engine is NOT stopped, the restore guard is NOT armed, and no window opens."
  log "  There is nothing to restore because nothing is being taken away; the guard is"
  log "  armed by the same branch that does the stopping, so a FULL run cannot lose it."
  log "  pre-state above is the engine's state for the whole of this receipt."
fi

#: THE RECOVERY IS ALSO CONDITIONAL. `start_engine` here exists to undo the
#: stop above; on a $MODE run there was no stop, and calling it would print
#: "docker start" and an outage end that never happened -- and could block up
#: to 15 minutes polling an engine that never left `running`.
if ! cd "$W"; then
  log "CANNOT cd $W"
  if [ "$MODE" = FULL ]; then start_engine; else log "  (nothing was stopped, so nothing to restore)"; fi
  exit 90
fi
#: `UV_PROJECT_ENVIRONMENT` AND `UV_NO_SYNC` ARE SET AT THE TOP, above the
#: classifier call, so this script and `four_gates.sh` ask the classifier in the
#: SAME environment -- see the paths block. The literal
#: `/home/ryan/Repos/Hexapod/.venv` that stood here was the `~/Repos` spelling
#: brief 235 removed; it is derived now and the derivation is printed.
#:
#: PYTHONPATH IN ITS OWN STATEMENT, over all FOUR src dirs. A single
#: `export A=.. PYTHONPATH=x PYTHONPATH="$PYTHONPATH:y"` expands the OLD value.
PYTHONPATH="$W/brain/src:$W/body/src:$W/mind/src:$W/perception/src"
export PYTHONPATH
#: THE LABEL FOLLOWS THE FACT. "engine down" was unconditional, and on a
#: LIGHT run it would have been a line claiming an outage this receipt did
#: not take -- prose that sets a later reader's published claim.
if [ "$MODE" = FULL ]; then log "######## four gates, engine down"
else log "######## four gates, ENGINE UP (no outage taken -- $MODE receipt)"; fi
#: **THE INSTRUMENT SITS DOWNSTREAM OF ITS SUBJECT** (CLAUDE.md): the "AS
#: GIVEN" line far above is printed before the FULL branch can append this
#: wrapper's own declaration, so it is not a record of what the gates were
#: called with. This one is, and it is printed on the statement immediately
#: before the call so nothing can come between the reading and its subject.
log "  four_gates.sh argv FINAL (what the gates are called with): ${GRID_ARGS[*]:-<none>} $OUT/gates"
bash tools/four_gates.sh "${GRID_ARGS[@]}" "$OUT/gates" > "$OUT/four_gates.stdout" 2>&1
FRC=$?
#: CAPTURED ON ITS OWN STATEMENT. It used to be read as `$?` INSIDE the `log`
#: line, which printed it and kept it nowhere -- so a 97 was unreachable to any
#: branch below. Codes (brief 161): 0 green, 1 a red gate, 2 usage,
#: 97 a CENSUS VOID. 96 is NOT this script's and NOT four_gates.sh's: it is the
#: stale-pin refusal in the older receipt templates.
#:
#: The exit is now chainable (gx10-2, 9f4c279e) but it is NOT a second witness
#: to `sum-of-exits`: the line is printed from `$rcs` and the status computed
#: from it, so they are one instrument with two spellings. The line stays the
#: record because it NAMES THE GATE.
log "  four_gates.sh exited $FRC  (0 green, 1 a red gate, 97 a census VOID; the per-gate record is the sum-of-exits line)"
if [ "$FRC" -eq 97 ]; then
  log "######## RECEIPT VOID (census, exit 97)"
  log "  another pytest tree was on the box; NOTHING PUBLISHES. Re-run on a still"
  log "  box. The void log is the record of the ATTEMPT and not a defect of the"
  log "  tree -- a 97 must reach a push gate as neither a red nor a green."
fi

#: THE MIRROR OF THE BRANCH ABOVE, on the same condition. `ERC=na` and not 0 on
#: the LIGHT path: a 0 here would read as "the engine was confirmed up by
#: start_engine", which is a measurement nobody took.
if [ "$MODE" = FULL ]; then
  start_engine; ERC=$?
  log "######## TIER A OUTAGE END (start_engine rc=$ERC)"
  [ "$ERC" -eq 0 ] && disarm_guard || log "GUARD LEFT ARMED on purpose: the engine is not confirmed up"
else
  ERC=na
  log "######## NO OUTAGE TO END (nothing was stopped, so nothing is started and the"
  log "  guard is neither disarmed nor touched -- if one is armed it belongs to another run)"
fi

log "######## VERDICT"
R="$OUT/gates/receipt.txt"
if [ -f "$R" ]; then
  #: THE 800-BYTE FLOOR IS A GREEN-PATH CHECK. A census VOID stops after the
  #: first gate, so a void receipt is legitimately shorter; it is comfortably
  #: over 800 today, and if that ever stops being true a short VOID would read
  #: as "NO RECEIPT FILE", which is a void reading as an absence.
  log "  receipt $(stat -c %s "$R") bytes (floor 800, a GREEN-path figure)"
  grep -hE '^GATE |sum-of-exits|^TREE|^HEAD|dirty-lines|^VOID|^  CENSUS-PROC|^census (before|during|after) ' "$R" | sed 's/^/    /'
  grep -hE '^(FAILED|ERROR) ' "$OUT/gates"/lint.log "$OUT/gates"/test.log "$OUT/gates"/test-orders.log 2>/dev/null | sort -u | head -6 | sed 's/^/    RED: /'
  #: **THE RECEIPT'S OWN MODE, READ BACK OUT OF THE ARTEFACT** -- not a
  #: restatement of `$MODE`. This script and `four_gates.sh` each ask the
  #: classifier once, and a tree that changed between the two calls can make
  #: them disagree. The shape of that disagreement is an engine stopped for a
  #: receipt that then ran two gates, or a replay arm run against a live
  #: engine, and neither leaves any other trace. The header line is downstream
  #: of THEIR decision, so it is a witness; printing `$MODE` twice would not be.
  RMODE=$(grep -m1 '^mode: ' "$R" | awk '{print $2}')
  if [ "$RMODE" = "$MODE" ]; then
    log "  mode agrees: this wrapper and the receipt header both say $MODE"
  else
    log "  *** MODE DISAGREEMENT: this wrapper decided '$MODE' and acted on it (outage"
    log "  taken or skipped accordingly); the receipt header says '${RMODE:-<no mode line>}'."
    log "  One of the two classifications is not the one this window was paid for. ***"
  fi
else log "  NO RECEIPT FILE"; fi
for o in 30 180 400; do log "  clock SOURCE after: test-clock.$o.log $(stat -c %y /tmp/test-clock.$o.log 2>/dev/null | cut -d. -f1)"; done
log "######## WINDOW COST (193 step 7)"
#: **THIS IS NEW OUTPUT, AND ITS ABSENCE WAS THE FINDING.** A grep of this file
#: for cost|turn|voice|ledger|store|sqlite matched six lines, all of them guard
#: and serve-line code: the receipt had been SILENT about cost since it was
#: written, and the window-cost rule (2026-10-13, after eight of Ryan's turns
#: went into a dead engine while the check-in named one) was kept by hand beside
#: the artefact or not at all -- a record in an operator's message again.
#:
#: TWO POPULATIONS, BOTH THE WINDOW'S COST. On 2026-10-16 all 24 of the inner
#: life's ERROR passes sat inside four receipt windows -- six per window, the
#: faculty's whole hourly budget -- while a cost line naming only his turns read
#: "0 of his turns". TRUE, and measured the wrong population. `window_cost.py`
#: prints both, with its queries, its denominators and an all-time control
#: beside each windowed count, so a zero is a reading and not a dead query.
COST_TOOL="$W/tools/window_cost.py"
if [ "$MODE" != FULL ]; then
  #: **NO OUTAGE WAS TAKEN, SO THERE IS NO WINDOW** -- and a zero here would be
  #: exactly the false-ZERO this receipt keeps being burnt by. The window is
  #: [stop, serve line] and a LIGHT receipt has NEITHER bound: not a zero-length
  #: window, no window. "Not measured" and "measured zero" are different
  #: readings and this prints the first.
  log "  cost: NO OUTAGE TAKEN. The window is [stop, serve line]; a $MODE receipt has"
  log "  no stop and no serve line, so there is no window to cost. NOT ZERO -- not"
  log "  measured, because nothing was taken away. Tier A served throughout."
elif [ ! -f "$COST_TOOL" ]; then
  log "  cost: NOT MEASURED -- no $COST_TOOL in this worktree (it landed with 193)."
  log "  The outage WAS taken and its cost is unrecorded. This is an absence, not a zero."
elif [ -z "$STOP_TS" ]; then
  log "  cost: NOT MEASURED -- no stop timestamp was captured, so the window has no start."
else
  if [ -n "$SERVE_LINE_TS" ]; then
    COST_END="$SERVE_LINE_TS"
    COST_END_KIND="the serve line (fresh, newer than this start) -- the robot-facing end"
  else
    #: **AN OPEN WINDOW IS SAID TO BE OPEN.** No fresh serve line means the
    #: engine never confirmed up, so this window has not ended; the end below is
    #: a clock reading and is labelled as one. Reporting it as the serve line is
    #: how 15 minutes got published against a robot-facing 26.7.
    COST_END=$(date -u +%FT%T)
    COST_END_KIND="NOT A SERVE LINE: start_engine rc=$ERC, so the engine never confirmed up and THIS WINDOW IS STILL OPEN. The end below is this script's clock, provisional, and the real figure is larger."
  fi
  log "  window [$STOP_TS, $COST_END]"
  log "  end is $COST_END_KIND"
  #: `--db` NAMED EXPLICITLY. The store is in `share`, NOT `state` -- it has been
  #: spelled both ways on this box -- and the tool opens it `mode=ro` itself.
  python3 "$COST_TOOL" --db "$STORE" \
    --start "$STOP_TS" --end "$COST_END" > "$OUT/window_cost.txt" 2>&1
  CRC=$?
  #: ON ITS OWN STATEMENT AND BARE, for the reason `FRC` is: read inside a `log`
  #: line it is printed and kept nowhere, and no branch below can reach it.
  log "  window_cost.py exited $CRC -> $OUT/window_cost.txt ($(stat -c %s "$OUT/window_cost.txt" 2>/dev/null) bytes)"
  if [ "$CRC" -eq 0 ]; then
    #: **THE WHOLE OUTPUT, NOT A GREP OF IT.** The tool prints its queries, its
    #: denominators and an all-time control beside each windowed count, and those
    #: ARE the figure's provenance: a cost line lifted out of them alone is a
    #: number with nowhere to check it, which is the half of the record that kept
    #: ending up in an operator's message. A grep also silently loses any line
    #: whose wording changes upstream -- including the `***` control warnings,
    #: which are the only sign that a zero is a dead query rather than a reading.
    sed 's/^/    /' "$OUT/window_cost.txt"
  else
    log "  COST LINE UNREAD (exit $CRC): the window above is recorded, the figure is not."
    tail -3 "$OUT/window_cost.txt" | sed 's/^/    /'
  fi
fi
#: ---------------------------------------------------- WHAT "FINISHED" MEANS
#: **CHECKED FOR THE gx10-2 FAULT AND IT HAS NO PATH IN THIS FILE.** That fault
#: is a launcher printing `DONE ... result=success exit=killed status=TERM`,
#: because systemd calls an explicit stop a success (the 2026-09-25 SIGTERM
#: lesson). Nothing here determines success from a unit's `Result=`: there is no
#: ARM_WATCHER-style launcher, `arm_guard` verifies the arm by READING
#: `list-timers` rather than by trusting an exit, and the guard's disarm branches
#: on `start_engine`'s own `ERC` captured in this shell. Nothing was invented to
#: fix.
#:
#: The hazard that DOES reach here is a READER'S. This script runs under
#: `systemd-run --user --collect`, so a receipt Ryan stops by hand mid-window
#: leaves a unit whose `Result=success` -- a receipt I killed reading as one that
#: completed, and the consequence here is worse than gx10-2's because the guard's
#: clean-finish disarm sits on that path. **So `Result=success` is not the
#: instrument; the line below is**, because only a shell that reached the end can
#: print it, and it carries the mode and both exit codes. Should a future version
#: ever branch on a unit's result, it must require `EXIT_CODE=exited` and never
#: trust `result=success`.
log "######## DONE (mode=$MODE four_gates=$FRC engine=$ERC)"

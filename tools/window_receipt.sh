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
#   tools/arm_watcher.sh --task <NNN> --unit gates<NNN>w --ceiling window \
#       -- tools/window_receipt.sh <worktree> <archive-dir> derive
#
# (since 421 that is the WINDOW half; the engine-free half runs first -- see the
# BRIEF 421 block under Usage below.)
#
# **AND THE WAIT IS ONE COMMAND (345; this note 352).** A caller who must wait
# on this run never polls its log, its output directory or `is-active` in a
# loop of calls. `tools/arm_watcher.sh` above IS the detached form CLAUDE.md
# requires -- it runs `systemd-run --user --unit=<name> --collect` itself, with
# the program resolved to an absolute path and `WorkingDirectory=` set from
# `--workdir` (default: the tree arm_watcher.sh lives in) -- so after the arm
# the caller waits with ONE blocking call per ten-minute tool cap:
#
#   tools/wait_on.sh unit gates<NNN>.service --max 590
#
# Its whole output is one line, `wait_on unit <name>: DONE after <N>s --
# <state>` or `... STILL-WAITING after <N>s -- <state>`, and its exit is the
# answer: 0 DONE (the unit is `inactive` or `failed`, the line says which; a
# `--collect`ed unit reads `inactive`), 3 STILL-WAITING at `--max` (NOT a
# failure: the ceiling of one call, so call it again -- a FULL window is six to
# ten of these), 2 REFUSED (bad arguments, or the waiter's own unit). Since 349
# a oneshot's `activating` counts as running, not done. (`wait_on.sh pid <pid>`
# is the same wait for a bare process; since 350 a zombie pid counts as done.)
# Then read the outcome with `tools/arm_watcher.sh --status --unit gates<NNN>`.
# `make precheck`'s verdict line prints this arm-and-wait pair with this tree's
# unit name already in it.
#
# Usage: tools/window_receipt.sh <worktree> <archive-dir> <guard-min|derive> [flags]
#
# 2026-11-10, BRIEF 421: A FULL RECEIPT IS TWO RUNS, AND ONLY THE SECOND STOPS
# THE ENGINE. On 2026-11-09 414's window held all four gates (~107 min) with
# the engine down under a typed 90-minute guard; the guard's `docker start`
# fired under the running gates, Tier A was down 99 minutes in his evening and
# two of his turns went unanswered. So, on the same <worktree> and <archive-dir>:
#
#   1. tools/arm_watcher.sh --task <NNN> --unit gates<NNN>f --ceiling derive -- \
#        tools/window_receipt.sh <worktree> <archive-dir> derive --phase engine-free
#      lint, test, test-overlay, test-clock-span with REPLAY_GATE=0 and the
#      ENGINE LIVE, into <archive-dir>/engine-free. No guard, no stop, any hour.
#   2. (the quiet gate), then
#      tools/arm_watcher.sh --task <NNN> --unit gates<NNN>w --ceiling window -- \
#        tools/window_receipt.sh <worktree> <archive-dir> derive
#      REFUSES (exit 99) unless step 1's receipt is green for THIS tree; then the
#      replay arms alone (`make test-replay`) with the engine stopped, into
#      <archive-dir>/gates. The guard is DERIVED by `tools/window_budget.py` (the
#      in-window gates' last measured seconds x 1.25 = the ceiling; + the
#      engine's measured load + 10 min = the guard, exactly, with no floor; a
#      typed guard below ceiling + load + 10 min is REFUSED at 92), and
#      `--ceiling window` hands arm_watcher the same derivation's unit ceiling,
#      which this script asserts is below the guard. There is no hours rule: a
#      window opens whenever it is run (decision 157).
#
# 2026-10-26, BRIEF 247: THIS SCRIPT REFUSES AT EXIT 98 unless `make precheck`
# has written `.precheck/<tree-id>` in <worktree> for the tree it is about to
# certify -- read HERE, before the guard is armed and before `docker stop`,
# because a refusal that arrives after the stop has cost the outage it exists
# to save. `WR_NO_PRECHECK='<reason>'`, or a `--no-precheck '<reason>'` in the
# forwarded grid flags, is the one override and is logged with its reason.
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
# and one `make test` -- with `REPLAY_GATE=0` since 283 step 5, so the replay arm
# does not compete with the live engine for the one GPU on a receipt that stops
# nothing -- stops nothing, and arms no guard; a FULL span behaves
# exactly as every receipt before today. And the receipt now RECORDS WHAT THE
# WINDOW COST -- his turns and the faculty passes the outage ate -- which it had
# never done: this file had no cost line at all and the rule was kept by hand.
set -uo pipefail

#: =========================== WHERE THIS FILE IS, AND WHAT THAT CANNOT RESOLVE
#: **THE REPO ROOT IS DERIVED FROM THIS FILE'S OWN LOCATION, NEVER SPELLED.** The
#: two boxes spell `~/Repos` differently, and this file carried
#: `/home/ryan/Repos/Hexapod/.venv` as a literal -- right on gx10-1 and a lie
#: anywhere else. Derived the way `tools/four_gates.sh` and `tools/arm_watcher.sh`
#: derive theirs, so three tools in one tree do not hold three answers: the
#: line `HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)` and a `REPO`
#: one directory up. It is TOP-LEVEL CODE IN NO FUNCTION in both files, so it is
#: cited by that text and never by a line number (353: the old `:154-155` and
#: `:64-65` had both moved); `tests/test_window_receipt.py` holds the text
#: against both files.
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

#: ---- THE WRAPPER CHECKS THE GATES' FRESHNESS ITSELF (246 step 1, the wrapper half)
#:
#: **A STALE `four_gates.sh` CANNOT BE TRUSTED TO REPORT ITS OWN STALENESS.** The same
#: pre-flight lives in `four_gates.sh`, and that copy is the right one for a direct
#: call -- but it is also the file most likely to be the stale one: gx10-1's live copy
#: was 79 lines behind origin on 2026-10-22, missing 234's `OUTAGE_SEEN` refusal. A
#: check that only the suspect runs is not a check. So the wrapper reads the SAME
#: question independently, before it arms a guard or stops an engine, and the two
#: answers are expected to agree; a wrapper that refuses while the script would have
#: passed is exactly the case worth catching.
#:
#: **THE LIST IS THE CLASSIFIER'S, NEVER RE-SPELLED HERE** -- `receipt_mode.SHARED_INFRA`
#: gained a sixth entry in 274 and a hand-typed copy would have a hole where the newest
#: entry is. The entries are PREFIXES (`tools/pytest_clock_shift` is no file at all; it
#: matches `tools/pytest_clock_shift.py`), so each is expanded through `git ls-files`.
#:
#: BEHIND REFUSES, AHEAD DOES NOT: a span that changes shared infrastructure differs
#: from origin by definition, and refusing that would make the override routine.
WR_ALLOW_STALE_INFRA=${WR_ALLOW_STALE_INFRA:-}
_wr_infra_preflight() {
  local py; py=$(command -v python3) || {
    echo "REFUSING: no python3 to read SHARED_INFRA with" >&2; return 94; }
  local -a prefixes=()
  #: `-B` SO THE PRE-FLIGHT DOES NOT DIRTY THE TREE IT IS CHECKING. Importing
  #: `receipt_mode` writes `tools/__pycache__/`, which `git status --porcelain` then
  #: reports -- the receipt's own `dirty-lines-before` went from 1 to 2 and named the
  #: directory this check created. A receipt that modifies the tree it certifies is
  #: the fault `test_A_RECEIPT_LEAVES_THE_TREE_IT_CERTIFIES_EXACTLY_AS_IT_FOUND_IT`
  #: exists for, and the instrument must not be the thing that trips it. `-I` as well:
  #: an inherited PYTHONPATH could resolve `receipt_mode` from another tree entirely.
  mapfile -t prefixes < <("$py" -B -I - "$SELF_REPO" <<'PYWR'
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "tools"))
import receipt_mode
for entry in receipt_mode.SHARED_INFRA:
    print(entry)
PYWR
  )
  [ "${#prefixes[@]}" -gt 0 ] || {
    echo "REFUSING: SHARED_INFRA came back EMPTY; an empty list would pass over nothing" >&2
    return 94; }
  #: ---- NO ORIGIN AT ALL IS A DIFFERENT STATE FROM A FETCH THAT FAILED.
  #: The clause-whose-subject-is-absent family again (task 252, the docker three
  #: states). A repo with NO `origin` remote is not a tree anybody can push, so
  #: "behind origin" is not a question about it and there is nothing to withhold;
  #: a repo that HAS an origin and could not be reached is an applicable question
  #: with an UNREADABLE answer, and that refuses. One sentence over both would be
  #: the `UNREADABLE (no docker, or no such container)` fault one file along.
  if ! git -C "$SELF_REPO" remote get-url origin >/dev/null 2>&1; then
    echo "  infra NOT APPLICABLE: this checkout has no 'origin' remote, so there is no"
    echo "  published copy for it to be behind. Nothing was compared; nothing is claimed."
    return 0
  fi
  #: ---- A FETCH THAT FAILED IS NOT "NOTHING TO COMPARE AGAINST", and the first
  #: cut of this check conflated them. `git fetch` REFRESHES the local `origin/main`
  #: ref; it is not the only way to have one. A box with no route to the remote --
  #: or, measured, a PATH with no `ssh` on it for this repo's `git@github.com:`
  #: origin -- still holds the ref from its last fetch, and a file differing from
  #: THAT commit differs from a commit that really was published. A stale baseline
  #: weakens the CLEAR verdict, not the BEHIND one, so a failed fetch is PRINTED
  #: with the baseline's own date beside it rather than refusing a whole receipt
  #: over reachability. Refusal is kept for the state where there is genuinely
  #: nothing to compare against: an origin exists, the fetch failed, AND no
  #: origin/main ref was ever fetched. Measured: 34 `tests/test_window_receipt.py`
  #: arms went red at exit 94 inside gates246 (gates/test.log), because they run
  #: the real script against the real repo under a stub PATH with no `ssh`.
  local base_stale=""
  if ! git -C "$SELF_REPO" fetch origin --quiet 2>/dev/null; then
    if ! git -C "$SELF_REPO" rev-parse --verify -q origin/main >/dev/null 2>&1; then
      echo "  infra REFUSED: the fetch failed AND this checkout holds no origin/main"
      echo "  ref, so there is no baseline of any age to compare behind origin against."
      echo "  Nothing was compared; nothing is claimed."
      return 94
    fi
    base_stale=" -- AGAINST A STALE BASELINE, see the FETCH FAILED line above"
    echo "  infra FETCH FAILED: comparing against the last-known origin/main" \
         "$(git -C "$SELF_REPO" rev-parse --short origin/main 2>/dev/null)," \
         "committed $(git -C "$SELF_REPO" log -1 --format=%cI origin/main 2>/dev/null)."
    echo "  A BEHIND below is still a real BEHIND; a CLEAR means 'not behind THAT"
    echo "  commit', and not 'not behind origin as it stands right now'."
  fi
  local ahead_ok=0
  git -C "$SELF_REPO" merge-base --is-ancestor origin/main HEAD 2>/dev/null && ahead_ok=1
  local pre f live orig n=0 stale=0
  local -a files=()
  for pre in "${prefixes[@]}"; do
    mapfile -t files < <(git -C "$SELF_REPO" ls-files -- "${pre}*")
    [ "${#files[@]}" -gt 0 ] || { echo "  infra NO FILE MATCHES PREFIX $pre"; stale=$((stale+1)); continue; }
    for f in "${files[@]}"; do
      n=$((n+1))
      live=$(sha256sum < "$SELF_REPO/$f" | cut -d' ' -f1)
      if git -C "$SELF_REPO" rev-parse --verify -q "origin/main:$f" >/dev/null; then
        orig=$(git -C "$SELF_REPO" cat-file blob "origin/main:$f" | sha256sum | cut -d' ' -f1)
      else orig="ABSENT-AT-ORIGIN"; fi
      if [ "$live" = "$orig" ]; then echo "  infra same   $f  ${live:0:16}"
      elif [ "$ahead_ok" -eq 1 ]; then echo "  infra AHEAD  $f  ${live:0:16} -- this span changes it"
      else echo "  infra BEHIND $f  tree ${live:0:16}  origin ${orig:0:16}"; stale=$((stale+1)); fi
    done
  done
  if [ "$stale" -eq 0 ]; then
    echo "  infra CLEAR (wrapper's own read): $n file(s) over ${#prefixes[@]} prefix(es)$base_stale"
    return 0
  fi
  if [ -n "$WR_ALLOW_STALE_INFRA" ]; then
    echo "  infra OVERRIDDEN in the wrapper: $stale of $n behind origin"
    echo "  infra override reason: $WR_ALLOW_STALE_INFRA"
    return 0
  fi
  echo "REFUSING (exit 94): $stale of $n shared-infrastructure file(s) are BEHIND" >&2
  echo "  origin/main. NOTHING HAS BEEN ARMED, STOPPED OR CREATED. Pull, or set" >&2
  echo "  WR_ALLOW_STALE_INFRA='<reason>'." >&2
  return 94
}
if ! _wr_infra_preflight; then exit 94; fi

#: (421: THE 90-MINUTE DEFAULT BELOW IS HISTORY. The default is now `derive`,
#: ceiling + load + 10 min with no floor; a typed number must be at least that.
#: The paragraph is kept because its measurement -- 558 s of load after
#: `docker start` -- is still why the load is IN the guard.)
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
W="${1:?worktree}"; OUT="${2:?archive dir}"; GUARD_MIN="${3:-derive}"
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
  #: 421: `derive` (and the default) asks `tools/window_budget.py` for the guard;
  #: a number is a TYPED guard, accepted only at or above the derived minimum.
  derive) ;;
  ''|*[!0-9]*)
    #: **`echo`, NOT `log`, BECAUSE THIS RUNS BEFORE `log()` IS DEFINED.** The
    #: first cut used `log` here and every line read `log: command not found`
    #: while the exit code was still 92 -- a refusal that refuses correctly and
    #: says nothing, which is the one shape a reader cannot act on. Found by the
    #: arm asserting the MESSAGE and not only the status.
    echo "REFUSING: guard minutes must be a whole number or 'derive', got '$GUARD_MIN'." >&2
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
#: ===================== 421: THE WRAPPER'S OWN FLAGS, CONSUMED BEFORE FORWARDING
#: `--phase engine-free` asks for the engine-free half of a FULL receipt. It is
#: not a `four_gates.sh` flag in the form typed here (the gates refuse an unknown
#: flag at exit 2), so it is taken OUT of the forwarded argv, and the phase goes
#: back in, spelled by this script, on the FULL path only.
WR_PHASE=window
_keep=(); _i=0
while [ "$_i" -lt ${#GRID_ARGS[@]} ]; do
  case "${GRID_ARGS[$_i]}" in
    --phase)
      WR_PHASE="${GRID_ARGS[$((_i+1))]:-}"; _i=$((_i+2))
      case "$WR_PHASE" in
        engine-free|window) ;;
        *) echo "REFUSING: --phase must be engine-free or window, got '$WR_PHASE'. NOTHING HAS BEEN ARMED, STOPPED OR CREATED." >&2
           exit 2 ;;
      esac ;;
    *) _keep+=("${GRID_ARGS[$_i]}"); _i=$((_i+1)) ;;
  esac
done
GRID_ARGS=(${_keep[@]+"${_keep[@]}"})
#: WHERE EACH PHASE WRITES. The engine-free phase's receipt is the one the window
#: phase reads before it opens, so the two paths are fixed relative to one
#: <archive-dir> and spelled once, here.
EF_DIR="$OUT/engine-free"
if [ "$WR_PHASE" = engine-free ]; then
  GATES_DIR="$EF_DIR"; GATES_STDOUT="$OUT/engine-free.stdout"
else
  GATES_DIR="$OUT/gates"; GATES_STDOUT="$OUT/four_gates.stdout"
fi
GUARD=hexapod-tier-a-restore
#: ============= THE SERVE-LINE READ'S BOUND (274 step 0a), CHOSEN BY MEASUREMENT
#: **THE READER IS NOT MONOTONIC IN N, SO "GROW N UNTIL IT COVERS THE START" IS
#: UNSOUND.** Measured on gx10-1 2026-10-25 against the live the Qwen container
#: (`running`, `.State.StartedAt` 2026-10-24T18:21:18.137353984Z, driver
#: `json-file`, `.HostConfig.LogConfig.Config` EMPTY -- no rotation configured):
#:
#:   --tail 12000  -> 12,000 entries, 2026-10-24T19:01:56Z .. 2026-10-25T04:54Z
#:   --tail 14971  -> 14,971 entries, 2026-10-24T18:21:24Z .. 2026-10-25T04:56Z
#:                    (oldest is 6.1s AFTER this container's start: the whole of it)
#:   --tail 14972  -> ZERO entries
#:   --tail 15000  -> 29 entries, newest 2026-10-24T10:00:33Z -- an OLDER set
#:   --tail 19000  -> 4,029 entries, newest 2026-10-24T10:00:33Z
#:
#: So one entry past the readable region the reader does not return less, it
#: returns a DIFFERENT and older region, and a larger N can buy no coverage at
#: all. `.LogPath` is root-only and unreadable from here, so the CAUSE of that
#: boundary is below this box's access and is NOT stated.
#:
#: WHAT THE BOUND HAS TO COVER is the entries written between `docker start` and
#: the moment the read below runs, which is at most the 15-minute ceiling of the
#: poll loop. Measured in the current start's own region: 253 entries from the
#: start to its `Application startup complete.` line (18:21:24Z -> 18:30:09Z),
#: 810 entries in the first 15 minutes. 3000 is 3.7x the 15-minute figure and
#: 11.9x the measured need.
#:
#: AND IT IS NOT LARGER because of the cliff above: 3000 sits an order of
#: magnitude below the measured readable region (14,971 and growing, since it
#: only accumulates) while already exceeding what the serve wait can span.
#: Coverage is ASSERTED below IN BOTH DIRECTIONS -- forward to `StartedAt`, and BACK past it
#: since 274 step 6 -- so a bound too small reads as UNMEASURABLE, never as a verdict about the engine.
SERVE_LOG_TAIL_N=3000
#: THE WINDOW'S TWO BOUNDS, EMPTY UNTIL MEASURED. Empty means ABSENT and is
#: tested for as such downstream -- never defaulted to 0, which would read as a
#: measurement (a `getattr` default cannot report ABSENT, CLAUDE.md).
STOP_TS=""
SERVE_LINE_TS=""
mkdir -p "$OUT/gates"

log() { echo "$(date -u +%FT%T.%3NZ) $*"; }

#: ======================= THE ENGINE'S NAME COMES FROM THE PIN (323, then 399)
#: The name is `BRAIN_ENGINE_CONTAINER` in the brain's own env file
#: (`$BRAIN_ENV_FILE`, else `~/.config/hexapod/brain.env`), read by
#: `tools/engine_pin.py` -- a non-executing parser that reads that ONE key and
#: prints nothing else of a file full of secrets. `tools/four_gates.sh` and
#: `tools/quiet_gate.py` read it through the same tool. Until 399 all three
#: spelled the Qwen container as a literal, so after 395's swap a FULL receipt
#: on gx10-1 would have stopped nothing and its guard would have started the
#: old engine beside the new one: two engines on one box.
#:
#: **NO DEFAULT NAME.** An unreadable file, a missing key or a value that is not
#: a container name REFUSES here (exit 89), before anything is armed or stopped.
#: An EMPTY value is the brain's own "no Docker read" and means this box
#: declares no engine: the presence read below then reports none and nothing is
#: stopped.
ENGINE_NAME=$(python3 "$HERE/engine_pin.py"); _pin_rc=$?
case "$_pin_rc" in
  0) log "engine pin: $ENGINE_NAME (BRAIN_ENGINE_CONTAINER, via $HERE/engine_pin.py)" ;;
  4) ENGINE_NAME=""; log "engine pin: EMPTY -- this box declares no engine (BRAIN_ENGINE_CONTAINER=)" ;;
  *) log "REFUSING (exit 89): the engine pin is unreadable (engine_pin rc=$_pin_rc, see the line above)."
     log "  The engine's container name comes from BRAIN_ENGINE_CONTAINER in \$BRAIN_ENV_FILE"
     log "  (default ~/.config/hexapod/brain.env) and NO name is assumed (399). Set the pin, or"
     log "  point BRAIN_ENV_FILE at a file that carries it; an empty value declares no engine."
     log "  NOTHING HAS BEEN ARMED OR STOPPED."
     exit 89 ;;
esac

#: ========================= THE VENV AND THE STORE, DERIVED (brief 235 step 1)
#: **ABOVE THE CLASSIFIER CALL ON PURPOSE, AND THAT MOVE IS A FIX.** These two
#: exports used to sit ~180 lines below, just before `four_gates.sh` was invoked
#: -- so THIS script asked `receipt_mode.py` with `UV_PROJECT_ENVIRONMENT` UNSET
#: and `four_gates.sh` asked it with the variable EXPORTED. The classifier's
#: interpreter search honours that variable FIRST (`receipt_mode.py:210`), then
#: the tree's own `.venv` (`:213`), then the main checkout's via
#: `--git-common-dir` (`:215-219`). On this box both routes land on the same
#: interpreter, so the two readers agreed BY COINCIDENCE -- while the MODE block
#: below claims they are asked "to the letter -- same `python3`, same `--repo`,
#: same `FOUR_GATES_MODE_TOOL`", and the ENVIRONMENT was the one thing that
#: differed. A divergence there is an engine stopped for a receipt that then runs
#: two gates, or a replay arm run against a live engine, and nothing else
#: records it.
#:
#: THE MAIN CHECKOUT IS WHERE THE VENV LIVES. A worktree on this box has none:
#: the push gate refuses a `.venv` under the tree being pushed. Resolved exactly
#: as `receipt_mode.py:215-219` resolves it, from `--git-common-dir`, because two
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
#: (`receipt_mode.py:221-224`, carried into the verdict at `:316-322`). The
#: expensive mode with a printed reason is the safe failure; a silent guess is
#: not, and an empty default that reads as a measurement is the fault family
#: this file is littered with notes about.
if [ -n "${UV_PROJECT_ENVIRONMENT:-}" ]; then
  VENV_SRC="the caller's environment (honoured first, as receipt_mode.py:210 does)"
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
#: 421: A LIGHT SPAN HAS NO PHASES. Refused here, before anything is armed.
if [ "$MODE" = LIGHT ] && [ "$WR_PHASE" = engine-free ]; then
  log "REFUSING: --phase engine-free was given and this span classifies LIGHT. The two"
  log "  phases split a FULL receipt around the engine stop; a LIGHT receipt stops"
  log "  nothing and has nothing to split. NOTHING HAS BEEN ARMED OR STOPPED."
  exit 2
fi
log "  phase: $WR_PHASE$( [ "$MODE" = FULL ] || printf ' (not applied: a %s receipt is one run)' "$MODE")"
#: THE REPLAY TRIGGER IS NO LONGER BLIND, and the CAUTION block that used to
#: stand here has been DELETED rather than left to fire. It tested
#: `[ -x "$W/.venv/bin/python" ]` -- a repo-local venv the push gate REFUSES
#: (exit 11) -- so it was true on every receipt this box takes, and it claimed
#: the classifier "returns an empty set". Both halves are now wrong:
#: `receipt_mode.py:208-221` resolves `UV_PROJECT_ENVIRONMENT` FIRST (`:210`),
#: then the tree (`:213`), then the main checkout (`:215-219`), and `:221-224`
#: RAISES `Unmeasured` when none of the three exists; `:316-322` carries that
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

#: ======================= THE PRE-CHECK GATE, BEFORE ANYTHING IS ARMED (247)
#:
#: **THE WRAPPER READS IT ITSELF, FOR THE REASON IT READS THE INFRA QUESTION
#: ITSELF.** `four_gates.sh` has the same gate, and that copy is the right one
#: for a direct call -- but by the time the gates run, THIS script has already
#: armed a restore timer and taken the robot's engine down. A refusal that
#: arrives after the stop has cost the outage it exists to save. So the question
#: is asked here, before `arm_guard` and before `docker stop`, and again by the
#: gates; the two answers are expected to agree.
#:
#: **AND IT IS ASKED OF `$W`, NOT OF `$SELF_REPO`.** The tree under receipt is
#: the tree that must have been pre-checked; this script's own location only
#: decides whether it may run at all (the paths block above). That also keeps
#: these arms off the real repo's state -- the coupling results 246 part 4 fault
#: 3 named, where three arms went green at 23:12Z and red at 23:27Z with nothing
#: changed but the other box pushing.
#:
#: THE OVERRIDE IS `WR_NO_PRECHECK` OR a `--no-precheck <reason>` in the
#: forwarded arguments, and the forwarded one is LEFT IN PLACE so the gates see
#: it too -- a wrapper that consumed it would pass its own check and be refused
#: at exit 98 with the engine already down.
#:
#: **SET-NESS, NOT EMPTINESS.** `${WR_NO_PRECHECK:-}` cannot tell an exported
#: empty string from an unset variable, and reading an injected empty override
#: as "no override" is precisely how gates246's nightly probe fell through to
#: the live box. An EMPTY override is refused by name here: it is neither an
#: override (there is no reason to record) nor an absence (somebody set it).
WR_PRECHECK_REASON=""
if [ -n "${WR_NO_PRECHECK+x}" ]; then
  if [ -z "$WR_NO_PRECHECK" ]; then
    log "REFUSING: WR_NO_PRECHECK is SET and EMPTY. An override with no reason is not an"
    log "  override, and an empty one is not an absent one -- the two were conflated once"
    log "  already (results 246 part 4, fault 2). NOTHING HAS BEEN ARMED OR STOPPED."
    exit 2
  fi
  WR_PRECHECK_REASON="$WR_NO_PRECHECK"
fi
_i=0
while [ "$_i" -lt ${#GRID_ARGS[@]} ]; do
  if [ "${GRID_ARGS[$_i]}" = "--no-precheck" ]; then
    WR_PRECHECK_REASON="${GRID_ARGS[$((_i+1))]:-}"
    if [ -z "$WR_PRECHECK_REASON" ]; then
      log "REFUSING: --no-precheck was forwarded with no reason. The gates refuse the same"
      log "  spelling at exit 2, and they would do it with the engine already down."
      log "  NOTHING HAS BEEN ARMED OR STOPPED."
      exit 2
    fi
    break
  fi
  _i=$((_i + 1))
done
_wr_precheck_gate() {
  local tree dir marker nmark first state detail
  tree=$(git -C "$W" rev-parse "HEAD^{tree}" 2>/dev/null)
  dir="$W/.precheck"
  if [ -z "$tree" ]; then
    state=UNREADABLE
    detail="git rev-parse HEAD^{tree} gave nothing in $W: no tree id to ask about, which is not an absent marker"
  elif [ ! -e "$dir" ]; then
    state="NOT CERTIFIED"
    detail="$dir does not exist -- \`make precheck\` has never run green in that tree. 0 marker(s)"
  elif [ ! -d "$dir" ] || [ ! -r "$dir" ] || [ ! -x "$dir" ]; then
    state=UNREADABLE
    detail="$dir exists and cannot be listed: $(ls -ld -- "$dir" 2>&1 | head -1)"
  else
    nmark=$(find "$dir" -maxdepth 1 -type f -printf 'x\n' 2>/dev/null | grep -c .)
    marker="$dir/$tree"
    if [ ! -e "$marker" ]; then
      state="NOT CERTIFIED"
      detail="no $marker; the directory holds $nmark marker(s) for OTHER trees, so the pre-check ran there and not on this commit"
    elif [ ! -r "$marker" ]; then
      state=UNREADABLE
      detail="$marker exists and cannot be read: $(ls -l -- "$marker" 2>&1 | head -1)"
    else
      first=$(head -1 "$marker" 2>/dev/null)
      if [ "$first" != "tree $tree" ]; then
        state=MISMATCH
        detail="$marker's first line is '${first:-<empty>}', not 'tree $tree' -- copied from another tree, or a truncated write"
      else
        state=CERTIFIED
        detail="$marker"
      fi
    fi
  fi
  if [ "$state" = CERTIFIED ]; then
    log "  precheck CERTIFIED (wrapper's own read; lint and the SPAN's own tests, N of M --"
    log "  the marker lines below carry both numbers) tree $tree -- $detail"
    sed -n '2,8p' "$marker" 2>/dev/null | while IFS= read -r _l; do log "    marker $_l"; done
    return 0
  fi
  if [ -n "$WR_PRECHECK_REASON" ]; then
    log "  precheck OVERRIDDEN in the wrapper: the state was $state"
    log "  precheck state: $detail"
    log "  precheck override reason: $WR_PRECHECK_REASON"
    return 0
  fi
  log "REFUSING (exit 98): $state -- no pre-check certifies the tree under receipt"
  log "  (\`make precheck\`: \`make lint\` and the SPAN'S own test files, N of M, never the"
  log "  suite -- a certified tree is not a tree whose tests pass; 340)."
  log "  precheck state: $detail"
  log "  NOTHING HAS BEEN ARMED, STOPPED OR CREATED beyond this run's output directory."
  log "  gates246 spent about eighty minutes of Tier A outage discovering 40 failures in"
  log "  two files its span did not name. Run \`make precheck\` in $W, or set"
  log "  WR_NO_PRECHECK='<reason>' / forward --no-precheck '<reason>'."
  return 98
}
if ! _wr_precheck_gate; then exit 98; fi

arm_guard() {
  #: 399: a guard with no pinned name would start nothing, or the wrong engine.
  if [ -z "$ENGINE_NAME" ]; then log "GUARD FAILED TO ARM -- NO ENGINE PIN -- REFUSING TO STOP THE ENGINE"; return 1; fi
  systemctl --user reset-failed "$GUARD.service" 2>/dev/null
  systemctl --user stop "$GUARD.timer" 2>/dev/null
  systemd-run --user --on-active="${GUARD_MIN}min" --unit="$GUARD" \
    --timer-property=AccuracySec=1s /usr/bin/docker start "$ENGINE_NAME" >/dev/null 2>&1
  local t
  t=$(systemctl --user list-timers "$GUARD.timer" --no-pager 2>/dev/null | sed -n 2p | tr -s ' ' | cut -d' ' -f1-4)
  if [ -z "$t" ]; then log "GUARD FAILED TO ARM -- REFUSING TO STOP THE ENGINE"; return 1; fi
  log "GUARD ARMED, fires $t regardless of what happens to this script"
}
disarm_guard() { systemctl --user stop "$GUARD.timer" 2>/dev/null; log "guard disarmed (clean finish)"; }

#: ============ 323 AMENDMENT: THE PHANTOM RESTORE UNIT, SWEPT WHERE IT CANNOT
#: HAVE A SUBJECT
#:
#: **THE TIMER DID NOT JUST SIT THERE: IT FIRED.** Measured on gx10-2, let fire
#: deliberately so this would be behaviour and not a guess --
#: `hexapod-tier-a-restore.service` at 2026-10-30 02:04:29 PDT ran
#: `/usr/bin/docker start <engine>`, got "No such container", exited 1, and
#: sat `ActiveState=failed Result=exit-code ExecMainStatus=1`. Three FULL
#: receipts in one day left three of them in `systemctl --user --failed`, where
#: the next reader takes them for a real engine failure on this box -- exactly
#: the wrong conclusion, since nothing was ever stopped here.
#:
#: The fix above stops making new ones. This sweeps the ones already made, and
#: it runs ONLY on the engine-skipped branch: a leftover on a box WITH an engine
#: is the one thing standing between that box and a dead engine (the 62-hour
#: outage), and clearing it there is the fault the guard exists to prevent.
#:
#: **BY NAME, NEVER BY PATTERN, AND NEVER AS A BLANKET `reset-failed`.** gx10-2
#: carried THREE failed user units at 2026-10-30T14:09Z -- this one,
#: `hexapod-nightly-receipt.service` and `update-notifier-crash.service` -- and
#: the other two are somebody's evidence. Two named units are read with
#: `show -p ActiveState`, which answers `inactive` for a unit that does not
#: exist, so the sweep needs no exit code to interpret and cannot widen.
#:
#: COUNTED AND NAMED IN THE STEP LINE, including the zero: "swept the restore
#: units" is the same sentence whether one was found or none, and a sweep that
#: silently stopped looking would read as a clean box.
sweep_phantom_restore() {
  local u st swept=0 found=""
  for u in "$GUARD.service" "$GUARD.timer"; do
    st=$(systemctl --user show -p ActiveState --value "$u" 2>/dev/null)
    if [ "$st" = failed ]; then
      found="${found:+$found }$u"
      systemctl --user reset-failed "$u" 2>/dev/null
      swept=$(( swept + 1 ))
    fi
  done
  log "  engine-skipped close: reset-failed $swept phantom restore unit(s): ${found:-<none failed; $GUARD.service and $GUARD.timer both read ActiveState != failed>}"
  if [ "$swept" -gt 0 ]; then
    log "  each was an earlier receipt's \`docker start $ENGINE_NAME\` against a container that"
    log "  has never resolved on this box; left in \`systemctl --user --failed\` it reads as a"
    log "  real engine failure here. Only $GUARD.* was touched, by name."
  fi
}

start_engine() {
  log "docker start $ENGINE_NAME"
  docker start "$ENGINE_NAME" >/dev/null 2>&1
  local started; started=$(docker inspect "$ENGINE_NAME" --format '{{.State.StartedAt}}')
  for i in $(seq 1 150); do
    local st; st=$(docker inspect "$ENGINE_NAME" --format '{{.State.Status}}' 2>/dev/null)
    [ "$st" != "running" ] && { log "  CONTAINER '$st' -- died during load"; return 3; }
    local c; c=$(curl -s -o /dev/null -w '%{http_code}' --max-time 4 http://127.0.0.1:18300/v1/models 2>/dev/null)
    if [ "$c" = "200" ]; then
      # THE SERVE LINE BY TIMESTAMP, NOT BY COUNT: `docker logs` spans every
      # start this container has ever had, so a count reads as "up" on a stale
      # line. It must be NEWER than this start.
      #
      #: **AND THE READ IS BOUNDED, BECAUSE THE UNBOUNDED ONE COULD NOT SEE THIS
      #: START AT ALL** (274 step 0a). What stood here was
      #: `docker logs --timestamps <engine>` with no bound. Measured on
      #: gx10-1 2026-10-25, against the engine `running` since
      #: 2026-10-24T18:21:18.137353984Z: that read returns 508,637 stdout and
      #: 5,690 stderr entries, 120,637,893 bytes, and its NEWEST entry is
      #: 2026-10-24T10:00:33.376640517Z -- EIGHT HOURS OLDER than the start it
      #: was being compared against. So `[[ "$last" > "$started" ]]` below was
      #: false BY CONSTRUCTION on this box, and a FULL receipt would have
      #: declared the Tier A outage and then refused to call the engine up for
      #: the whole window, printing a sentence about the ENGINE over a reading
      #: that had no entry from this start in it.
      #:
      #: `--since <StartedAt>` WAS THE FIRST REPAIR PROPOSED AND IT IS REFUTED
      #: HERE: measured the same day, `--since` at that stamp returns 0 entries,
      #: and at every relative form that returns anything (`--since=20h`: 1,622,
      #: `24h`: 12,301, `36h`: 26,299) its newest entry is the same
      #: 2026-10-24T10:00:33Z. A `--since`-bounded read would make this line
      #: PERMANENTLY absent -- the same outage with a new cause.
      #:
      #: THE COVERAGE IS PRINTED IN THE VERDICT LINE, not beside it: the
      #: sentence below is only readable against the entry count and the stamp
      #: range the read actually returned, and a coverage figure on its own line
      #: is one an abridged log loses.
      local logs; logs=$(docker logs --timestamps --tail "$SERVE_LOG_TAIL_N" "$ENGINE_NAME" 2>&1)
      local nlog oldest newest last
      #: `grep .` AND NOT `wc -l`: `printf '%s\n'` over an empty capture emits
      #: one empty line, so `wc` would report 1 entry over a read that returned
      #: nothing -- a zero printed as a reading.
      nlog=$(printf '%s\n' "$logs" | grep -c .)
      #: **280 STEP 5: THE INSTRUMENT WROTE NOISE INTO THE LOG IT CERTIFIES.**
      #: This was `printf '%s\n' "$logs" | grep -m1 . | awk '{print $1}'`.
      #: `grep -m1` exits on its first match and closes the pipe under a
      #: `printf` still writing up to `$SERVE_LOG_TAIL_N` (3,000) lines, so the
      #: shell took EPIPE and wrote `printf: write error: Broken pipe` into the
      #: certifying log -- a line that reads like a failure in the thing being
      #: measured and is a property of the reader. The cure is to do the read in
      #: the shell with no pipe at all: no writer, no broken pipe, and no
      #: subprocess for a first line.
      #:
      #: `read -r` AND NOT `${line%% *}`, because `awk '{print $1}'` skips
      #: leading whitespace and splits on runs of it; a parameter expansion
      #: would answer the empty string on an indented line. The non-empty test
      #: is `-n`, matching `grep .` exactly (a line of one space IS non-empty
      #: to both).
      oldest=""
      while IFS= read -r _line; do
        test -n "$_line" || continue
        read -r oldest _rest <<<"$_line"
        break
      done <<<"$logs"
      newest=$(printf '%s\n' "$logs" | grep . | tail -1 | awk '{print $1}')
      last=$(printf '%s\n' "$logs" | grep 'Application startup complete' | tail -1 | awk '{print $1}')
      log "  TierA 200 after ~$((i*6))s; serve-line read: --tail $SERVE_LOG_TAIL_N returned $nlog entries covering ${oldest:-<none>}..${newest:-<none>}; last serve line ${last:-<none>}; this start $started"
      #: ==================== COVERAGE FIRST, AND IT IS A FACT ABOUT THE READER
      #: **A BLIND INSTRUMENT AND A STALE ENGINE READ ALIKE AND THEY ARE NOT THE
      #: SAME FINDING.** If the newest entry the read returned is older than this
      #: start, then no entry in it was written by this start: the reading is
      #: about the READER and contains nothing about the engine. That must not
      #: fall through to the stale branch below, whose sentence is a claim about
      #: the engine -- which is exactly what the unbounded read did here on
      #: 2026-10-25. rc 6, distinct from 0/3/4/5, and the guard stays armed for
      #: the reason the log gives rather than for a verdict nobody took.
      #:
      #: **AND COVERAGE HAS TWO EDGES. THE FIRST CUT ASSERTED ONE OF THEM**
      #: (274 step 6, a defect in 274 step 0a's own landing four hours old when
      #: it was found). What stood here tested `newest >= started` ONLY -- that
      #: the read reaches FORWARD to this start -- and never that it reaches BACK
      #: to it. A `--tail` window that BEGINS after the startup line satisfies the
      #: forward edge, holds no `Application startup complete` line BECAUSE THE
      #: LINE IS OLDER THAN THE WINDOW, and fell straight through to rc 5: a
      #: verdict about the ENGINE over a read that could not contain the line it
      #: was judging. MEASURED on this box 2026-10-25 05:53Z, against
      #: `.State.StartedAt` 2026-10-24T18:21:18.137353984Z:
      #: `docker logs --timestamps --tail 3000 <engine>` returned oldest
      #: 2026-10-24T22:32:38Z, newest 2026-10-25T05:53:11Z and ZERO serve lines --
      #: forward coverage HELD, the back edge never asked, and rc 5 would have
      #: been printed over a four-hour hole with the start inside it. The sentence
      #: that stood here, "a bound too small reads as UNMEASURABLE -- never as a
      #: verdict about the engine", was true forward and FALSE BACKWARD, and it is
      #: the sentence a future reader trusts; it is corrected rather than kept.
      #:
      #: **THE BACK EDGE IS `oldest <= started` AND NOT `nlog < N`, AND THE CHOICE
      #: IS THE ARGUMENT.** `nlog < N` -- a read returning fewer entries than its
      #: own bound exhausted the log -- is the cheaper test and it is NOT
      #: SUFFICIENT: it bounds the read against the LOG'S back edge, never against
      #: the CONTAINER'S start. A log ROTATED past this start, whose earliest
      #: surviving entry postdates `$started`, satisfies `nlog < N` and still
      #: cannot hold the startup line -- so it would hand rc 5 the very unsound
      #: verdict this block exists to refuse. The stamp compare asks the question
      #: the verdict is about: is the startup line's own era inside the read?
      #: And it is asked BELOW the success branch, so it only ever turns a
      #: would-be rc 5 into rc 6: see the block down there for why presence of
      #: evidence is self-certifying and absence is not. Where it does fire the
      #: cost is a redundant `docker start` under an armed guard, against the
      #: other error's cost of a published sentence about the engine that the
      #: reading cannot support -- the same fail-closed shape as the classifier
      #: taking FULL on rc 2 above.
      if [ "$nlog" -eq 0 ] || [ -z "$newest" ] || [[ "$newest" < "$started" ]]; then
        log "  SERVE LINE UNMEASURABLE -- the LOG READER cannot see this container's start (newest entry ${newest:-<the read returned nothing>}, this start $started)"
        log "  NOT 'the serve line is stale': that sentence is a claim about the ENGINE and"
        log "  this read had no entry from this start in it, so it says nothing about the"
        log "  engine either way. /v1/models answered 200, which is the only thing measured."
        log "  The window's end is UNMEASURABLE from here. If this repeats, the reader's"
        log "  boundary is the subject -- .LogPath is root-only, so its cause needs sudo and"
        log "  is NOT guessed here -- and SERVE_LOG_TAIL_N ($SERVE_LOG_TAIL_N) is where to look first."
        return 6
      fi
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
      fi
      #: ============ THE BACK EDGE, AND IT GATES THE NEGATIVE VERDICT ONLY
      #: **A READ THAT FOUND THE LINE NEEDS NO COVERAGE ARGUMENT; A READ THAT
      #: FOUND NOTHING IS ENTIRELY A COVERAGE QUESTION.** The first cut of this
      #: repair put the back edge ABOVE the branch above, and an existing arm
      #: caught it at once: a log whose single entry is the startup line written
      #: a few seconds AFTER `StartedAt` has `oldest > started` and also HAS the
      #: answer in it, so that version returned 6 over a reading that confirmed
      #: the engine up. Presence of evidence is self-certifying. Absence is not,
      #: and it is the only verdict this block defends.
      #:
      #: So the back edge converts a would-be rc 5 into rc 6 and can do nothing
      #: else -- and the conservative case the first cut created (a container
      #: whose own first log line postdates its start) cannot arise here at all,
      #: because if it served, the line is in the tail and we returned 0 above.
      #:
      #: ITS OWN SENTENCE, not folded into the forward branch's, because the two
      #: directions are two different facts about the reader and a reader quotes
      #: ONE line: "cannot see this container's start" would otherwise cover a
      #: read that saw the start's successors and not the start.
      if [ -z "$oldest" ] || [[ "$oldest" > "$started" ]]; then
        log "  SERVE LINE UNMEASURABLE -- no startup line in the read, AND the LOG READER's window BEGINS AFTER this container's start (oldest entry ${oldest:-<the read returned nothing>}, this start $started; --tail $SERVE_LOG_TAIL_N returned $nlog entries ending ${newest:-<none>})"
        log "  NOT 'the serve line is stale': the startup line this read is looking for"
        log "  is written at or just after $started, which is EARLIER than the oldest"
        log "  entry the read returned, so its absence here is a fact about the BOUND"
        log "  and not about the engine. /v1/models answered 200, which is the only"
        log "  thing measured."
        log "  The window's end is UNMEASURABLE from here. SERVE_LOG_TAIL_N"
        log "  ($SERVE_LOG_TAIL_N) is the bound to raise FIRST -- and a log rotated past"
        log "  this start cannot be read at any bound, which is the other cause and the"
        log "  reason a bigger number is not applied here automatically."
        return 6
      fi
      #: rc 5 IS SOUND ON BOTH EDGES, because coverage was asserted in both
      #: directions above: the read reaches FORWARD to this start and BACK past
      #: it, so the startup line's own era is inside the read and "no fresh
      #: startup line" is a reading about the engine. Before 274 step 0a this
      #: branch took all three causes; between 0a and step 6 it still took the
      #: backward one, which is the defect step 6 closes.
      log "  SERVE LINE IS STALE -- 200 without a fresh startup line, NOT calling it up"
      log "  (coverage HELD IN BOTH DIRECTIONS: the read spans $oldest..$newest, which"
      log "  begins at or before this start $started and ends at or after it, so a"
      log "  startup line written by this start would be INSIDE this read -- this IS a"
      log "  reading about the engine. See the two UNMEASURABLE branches above for the"
      log "  cases where it is not.)"
      return 5
    fi
    sleep 6
  done
  log "  CEILING: /v1/models never reached 200 in 15 min"; return 4
}

log "######## pre-state: $(docker inspect "$ENGINE_NAME" --format '{{.State.Status}}') TierA=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:18300/v1/models)"
#: **CAPTURED AND THEN PRINTED, NOT PRINTED AND THEN RE-READ** (274 step 6).
#: This tree id is the only thing this script knows about WHICH TREE it is taking
#: a receipt of, and the VERDICT block far below needs it to tell this run's
#: `receipt.txt` from a previous run's. Read on its own statement above the line
#: that prints it, so the printed line and the assertion downstream are ONE
#: reading rather than two `git` calls that a `git commit --amend` between them
#: could make disagree.
WTREE=$(git -C "$W" rev-parse HEAD^{tree})
WHEAD=$(git -C "$W" rev-parse HEAD)
#: 425: AND THE CODE TREE, from the one function `four_gates.sh` writes the
#: receipt's `CODE-TREE` line with (`tools/window_budget.py` `code_tree`: the
#: tree without the top-level `docs/` and `bench/`). Empty when unread, and an
#: empty one is never matched -- the window then asks for the full TREE.
WCODE=$(python3 -B "$W/tools/window_budget.py" --code-tree "$W" 2>/dev/null | awk '$1 == "code_tree" {print $2}')
log "######## tree $WTREE HEAD $WHEAD dirty $(git -C "$W" status --porcelain | wc -l)"
log "######## code tree ${WCODE:-UNREAD} (the tree without docs/ and bench/, 425)"
for o in 30 180 400; do log "  clock SOURCE before: test-clock.$o.log $(stat -c %y /tmp/test-clock.$o.log 2>/dev/null | cut -d. -f1)"; done

#: ============== THE ENGINE'S PRESENCE, READ FROM THE BOX (323) ==============
#: **A FULL RECEIPT TAKES AN OUTAGE ONLY WHERE THE ENGINE IS.** Until today the
#: outage was a function of `$MODE` ALONE, so on gx10-2 -- where
#: `docker inspect <engine>` has never resolved -- every FULL receipt
#: declared a Tier A outage it could not take: the stop line read
#: `NO SUCH CONTAINER ... TierA=000 ... this receipt took NO outage`,
#: `start_engine` returned rc=3 for the same reason, the green run published
#: `engine=3`, and the restore timer was ARMED over a stop that never happened.
#: A declared state with no subject, plus a standing false alarm that FIRES
#: (see `sweep_phantom_restore`).
#:
#: **THE SUBJECT IS `docker inspect`, NOT THE HOSTNAME.** "gx10-2 has no
#: engine" is true today and is not the question; a receipt keyed on a box's
#: NAME reads wrongly the day a container is created here, and wrongly on
#: gx10-1 the day its own is recreated under another name. So the decision is a
#: READING, taken here, once, above every branch that depends on it.
#:
#: **AND IT IS TAKEN BEFORE ANYTHING IS ARMED OR STOPPED**, for the reason the
#: pre-check gate is: the cheap question comes first, so an absent engine costs
#: nothing rather than being discovered by `start_engine` on the way out.
#:
#: TWO ABSENCES, KEPT APART (251's finding, one level along): `command -v
#: docker` RESOLVES on gx10-2 and only the CONTAINER is missing. A reader told
#: "no such container" on a box with no daemon hunts a container; one told "no
#: docker" on gx10-2 installs what is already installed. The discriminator is
#: read on its own line, never through a pipe, and THREE readings are captured
#: before a word is printed -- the `command -v`, the inspect's exit, and the
#: status text -- because an unchecked `$(...)` cannot report ABSENT.
ENGINE_HERE=no
ENGINE_WHY=""
_eng_docker=yes; command -v docker >/dev/null 2>&1 || _eng_docker=no
if [ -z "$ENGINE_NAME" ]; then
  ENGINE_WHY="the engine pin is EMPTY (BRAIN_ENGINE_CONTAINER=): this box declares no engine, so no container was read"
elif [ "$_eng_docker" = no ]; then
  ENGINE_WHY="NO DOCKER ON THIS BOX (command -v docker found nothing), so $ENGINE_NAME was never read here"
else
  _eng_st=""; _eng_rc=0
  _eng_st=$(docker inspect "$ENGINE_NAME" --format '{{.State.Status}}' 2>/dev/null) || _eng_rc=$?
  if [ "$_eng_rc" -ne 0 ] || [ -z "$_eng_st" ]; then
    ENGINE_WHY="docker IS present and there is NO SUCH CONTAINER $ENGINE_NAME here (docker inspect rc=$_eng_rc, status text empty)"
  else
    ENGINE_HERE=yes
    ENGINE_WHY="docker inspect resolves $ENGINE_NAME on this box (status $_eng_st)"
  fi
fi
log "######## engine presence: $ENGINE_HERE -- $ENGINE_WHY"
#: **ONE WRITER, EVERY READER DOWNSTREAM.** `$MODE = FULL` is no longer the
#: question any later branch asks about the outage; `$OUTAGE_TAKEN` is, and it
#: is set in the one branch that performs the stop. A second condition that
#: could drift apart from the stop is how a FULL run loses the half bound to
#: it, which is the same argument the arm/stop `if` rests on.
OUTAGE_TAKEN=no

#: ====================== 421: BEFORE THE WINDOW -- THE GREEN, THE ARITHMETIC, THE HOURS
#: All three are READ HERE, after the engine-presence read and BEFORE `arm_guard`
#: and `docker stop`, because a refusal that arrives after the stop has cost the
#: outage it exists to save. Each refuses with its own exit code and the line
#: "NOTHING HAS BEEN ARMED OR STOPPED".
WB_CEILING_S=""; WB_GUARD_S=""; WB_UNIT_S=""; WB_GUARD_MIN=""
if [ "$MODE" = FULL ] && [ "$WR_PHASE" = window ]; then
  #: ---- (1) THE ENGINE-FREE PHASE RAN GREEN FOR THIS CODE TREE, OR NO WINDOW (exit 99).
  #: A content read of its receipt, never its mtime and never its existence: the
  #: CODE-TREE line against this run's code tree, the phase line, every one of the
  #: engine-free gates by name with exit 0, and the sum-of-exits 0 on its RECEIPT
  #: end line -- which only a run that reached its end writes.
  #:
  #: 425: THE MATCH IS ON THE CODE TREE, AND BOTH TREES ARE LOGGED. A docs-only
  #: commit on origin between the phases forces a rebase (`arm_watcher.sh` wants
  #: origin/main an ancestor of HEAD, and so does the push), which moves the full
  #: tree and nothing the gates test; 421's full-tree match then re-ran 105 min of
  #: engine-free gates for a change to no code. A change anywhere outside the
  #: top-level `docs/` and `bench/` still moves the code tree and still refuses.
  #: A receipt with no readable `CODE-TREE` line (older than 425), or a run whose
  #: own code tree is unread, is matched on the full TREE exactly as before.
  EF_R="$EF_DIR/receipt.txt"
  _ef_bad=""
  _ef_head=""
  if [ ! -f "$EF_R" ]; then
    _ef_bad="no $EF_R -- the engine-free phase has not run into this archive dir"
  else
    _ef_tree=$(grep -m1 '^TREE ' "$EF_R" | awk '{print $2}')
    _ef_code=$(grep -m1 '^CODE-TREE ' "$EF_R" | awk '{print $2}')
    _ef_head=$(grep -m1 '^HEAD ' "$EF_R" | awk '{print $2}')
    case "$_ef_code" in *[!0-9a-f]*|'') _ef_code="" ;; esac
    log "######## tree match (425): engine-free TREE ${_ef_tree:-<none>} CODE-TREE ${_ef_code:-<none>}"
    log "  this run           TREE $WTREE CODE-TREE ${WCODE:-UNREAD}"
    if [ -n "$_ef_code" ] && [ -n "$WCODE" ]; then
      if [ "$_ef_code" = "$WCODE" ]; then
        if [ "$_ef_tree" = "$WTREE" ]; then log "  MATCHED on the code tree (the full trees are equal too)"
        else log "  MATCHED on the code tree; the full trees differ only under docs/ or bench/, so no re-phase"; fi
      else
        _ef_bad="its CODE-TREE is '$_ef_code', this run's is '$WCODE' -- code changed between the phases (TREE '${_ef_tree:-<none>}' vs '$WTREE')"
      fi
    else
      log "  NO CODE TREE on one side (engine-free '${_ef_code:-<none>}', this run '${WCODE:-UNREAD}'): matching on the full TREE"
      [ "$_ef_tree" = "$WTREE" ] || _ef_bad="its TREE is '${_ef_tree:-<none>}', this run's is '$WTREE'"
    fi
    if [ -z "$_ef_bad" ]; then
      grep -q '^phase: engine-free' "$EF_R" || _ef_bad="it carries no 'phase: engine-free' line"
    fi
    #: 776: THE LIST IS FOUR_GATES.SH'S, ASKED FOR, NEVER RETYPED HERE: the copy
    #: this loop carried still named `test-orders` and `test-clock` after 776 moved
    #: them to the nightly, and refused the first green engine-free phase at 99.
    _ef_gates=""
    if [ -z "$_ef_bad" ]; then
      _ef_gates=$(bash "$W/tools/four_gates.sh" --full-gate-list 2>/dev/null)
      [ -n "$_ef_gates" ] || _ef_bad="tools/four_gates.sh --full-gate-list gave no gate list, so nothing could be checked"
    fi
    if [ -z "$_ef_bad" ]; then
      for _g in $_ef_gates; do
        grep -qE "^GATE $_g exit 0 " "$EF_R" || { _ef_bad="GATE $_g is not 'exit 0' in it"; break; }
      done
    fi
    if [ -z "$_ef_bad" ]; then
      grep -qE '^RECEIPT end .* sum-of-exits 0 ' "$EF_R" || _ef_bad="its RECEIPT end line is absent or not 'sum-of-exits 0'"
    fi
  fi
  if [ -n "$_ef_bad" ]; then
    log "REFUSING (exit 99): the engine-free gates (${_ef_gates:-the FULL list of four_gates.sh}) were not run green FIRST,"
    log "  with the engine live, for this tree: $_ef_bad."
    log "  A FULL window holds only the gates that need the engine stopped (421); the rest"
    log "  run before it. Run, on this same worktree and archive dir:"
    log "    tools/window_receipt.sh $W $OUT derive --phase engine-free"
    log "  NOTHING HAS BEEN ARMED OR STOPPED."
    exit 99
  fi
  EF_CONSUMED=yes
  log "######## engine-free phase GREEN for tree $WTREE code tree ${WCODE:-UNREAD} ($EF_R):"
  grep -hE '^GATE |^RECEIPT (start|end)' "$EF_R" | sed 's/^/    /'

  #: ---- (2) THE ARITHMETIC, DERIVED AND NEVER TYPED (exit 92). One writer of it,
  #: `tools/window_budget.py`, which `arm_watcher.sh --ceiling window` asks too.
  WB_TOOL="$W/tools/window_budget.py"
  if [ "$GUARD_MIN" = derive ]; then _wb_typed=(); else _wb_typed=(--typed-guard-min "$GUARD_MIN"); fi
  WB_OUT=$(python3 -B "$WB_TOOL" --archive "${WR_BENCH_ARCHIVE:-$HOME/bench-archive}" ${_wb_typed[@]+"${_wb_typed[@]}"} 2>&1)
  WB_RC=$?
  log "######## window budget (421; $WB_TOOL rc=$WB_RC)"
  printf '%s\n' "$WB_OUT" | sed 's/^/    /'
  printf '%s\n' "$WB_OUT" > "$OUT/window-budget.txt"
  while read -r _k _v; do
    case "$_k" in
      ceiling_s) WB_CEILING_S=$_v ;; guard_s) WB_GUARD_S=$_v ;;
      unit_s) WB_UNIT_S=$_v ;; guard_min) WB_GUARD_MIN=$_v ;;
    esac
  done <<<"$WB_OUT"
  if [ "$WB_RC" -ne 0 ] || [ -z "$WB_GUARD_S" ] || [ -z "$WB_CEILING_S" ] || [ -z "$WB_UNIT_S" ]; then
    log "REFUSING (exit 92): the window's guard could not be derived, or the typed guard"
    log "  $GUARD_MIN min is below the derived minimum (see the guard_line above). A guard"
    log "  under the gates is how 414's restore fired under them on 2026-11-09."
    log "  NOTHING HAS BEEN ARMED OR STOPPED."
    exit 92
  fi
  #: GUARD > CEILING AND GUARD > THE UNIT'S CEILING, ASSERTED, NOT ASSUMED.
  #: `arm_watcher.sh --ceiling window` hands its RuntimeMaxSec in as
  #: WR_ARM_CEILING_S, so the two numbers this run lives under are compared in
  #: the run itself.
  if [ "$WB_GUARD_S" -le "$WB_CEILING_S" ] || [ "$WB_GUARD_S" -le "$WB_UNIT_S" ]; then
    log "REFUSING (exit 92): guard ${WB_GUARD_S}s is NOT above the ceiling ${WB_CEILING_S}s and"
    log "  the unit ceiling ${WB_UNIT_S}s. NOTHING HAS BEEN ARMED OR STOPPED."
    exit 92
  fi
  if [ -n "${WR_ARM_CEILING_S:-}" ]; then
    case "$WR_ARM_CEILING_S" in ''|*[!0-9]*) _arm_ok=no ;; *) _arm_ok=yes ;; esac
    if [ "$_arm_ok" = no ] || [ "$WB_GUARD_S" -le "$WR_ARM_CEILING_S" ]; then
      log "REFUSING (exit 92): the guard ${WB_GUARD_S}s is NOT above the ceiling this run was"
      log "  armed under (WR_ARM_CEILING_S=$WR_ARM_CEILING_S from arm_watcher.sh): the restore"
      log "  could fire under the measurement it protects. NOTHING HAS BEEN ARMED OR STOPPED."
      exit 92
    fi
    log "  guard ${WB_GUARD_S}s > arm_watcher's ceiling ${WR_ARM_CEILING_S}s (handed in) > gates ceiling ${WB_CEILING_S}s: asserted"
  else
    log "  guard ${WB_GUARD_S}s > unit ceiling ${WB_UNIT_S}s > gates ceiling ${WB_CEILING_S}s: asserted (no arm_watcher ceiling handed in: run directly, not by --ceiling window)"
  fi
  GUARD_MIN=$WB_GUARD_MIN

  #: ---- (4) 647: THE REPLAY'S OVERLAYS ARE IN THE uv CACHE, OR NO WINDOW (exit 88).
  #: The window phase runs `make test-replay`, whose arms resolve the perception
  #: overlays (`deploy/perception.service`'s `--with` pins) OFFLINE from the uv
  #: cache. Asked here, BEFORE the guard and the stop, by the same rehearsal the
  #: gates run (`make uv-cache-check`): a gap found after the stop would cost the
  #: outage and then end red. NOT APPLICABLE on a box with no recordings, where
  #: the arms skip before they call uv (the target says so itself).
  UVC_OUT=$(cd "$W" && make uv-cache-check UV_CACHE_WHEEL=0 UV_CACHE_OVERLAY=0 UV_CACHE_REPLAY=1 2>&1)
  UVC_RC=$?
  while IFS= read -r _l; do log "  $_l"; done <<<"$UVC_OUT"
  if [ "$UVC_RC" -ne 0 ]; then
    _uvc_missing=$(printf '%s\n' "$UVC_OUT" | sed -n 's/^uv-cache: MISSING \([^ ]*\).*/\1/p' | tr '\n' ',' | sed 's/,$//')
    log "REFUSING (exit 88): the uv cache lacks ${_uvc_missing:-a piece the replay arms need (make uv-cache-check exit $UVC_RC; its lines are above)}; fill it while online with: cd $W && UV_PROJECT_ENVIRONMENT=$UV_PROJECT_ENVIRONMENT UV_NO_SYNC=1 make uv-cache-fill"
    log "  NOTHING HAS BEEN ARMED OR STOPPED."
    exit 88
  fi
fi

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
#: **THE CONDITION IS THE MODE *AND* THE BOX** (323). Both halves are
#: necessary and neither is sufficient: a LIGHT span has no replay arm to keep
#: off the GPU, and a FULL span on a box with no container has nothing to take
#: away. Written as one `if` with the three outcomes as three branches, none
#: falling through another.
if [ "$MODE" = FULL ] && [ "$ENGINE_HERE" = yes ] && [ "$WR_PHASE" = window ]; then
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
  #: **AND THE CEILING TRAVELS WITH IT.** `four_gates.sh` refuses an outage
  #: with no `--window-minutes` ("was declared with no --window-minutes") and exits 2 BEFORE gate 1, while the stop
  #: happens below and the gates are called after -- so a declaration added
  #: alone would turn "FULL with no grid flags" into an engine stopped for a run
  #: that publishes nothing, which is the outage-for-zero-gates shape 193 step 6
  #: removed from the LIGHT path. The ceiling is not invented here: `$GUARD_MIN`
  #: is the caller's own third positional, the one the restore timer is armed
  #: at, and `four_gates.sh`'s usage header calls `--window-minutes` "the caller's own
  #: ceiling". One quantity, one writer.
  #:
  #: NEITHER IS ADDED TWICE: `four_gates.sh`'s `--engine-outage)` case
  #: (`OUTAGES="${OUTAGES:+$OUTAGES,}$1"`) APPENDS to a comma list, so a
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
    log "  gates refuse a declared outage with no ceiling (four_gates.sh: \"declared with no --window-minutes\"), and this"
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
  docker stop -t 30 "$ENGINE_NAME" >/dev/null 2>&1; _stop_rc=$?
  #: ====== 251 AMENDMENT ITEM 2: A 000 BECAUSE STOPPED IS NOT A 000 BECAUSE ABSENT
  #:
  #: **THIS LINE USED TO SAY THE SAME WORDS OVER TWO OPPOSITE EVENTS.** It read
  #: `state $(docker inspect ...) TierA=... (expect 000)`, and on a box where
  #: the Qwen container DOES NOT EXIST -- gx10-2 today -- `docker inspect` writes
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
  _st=$(docker inspect "$ENGINE_NAME" --format '{{.State.Status}}' 2>/dev/null) || _st_rc=$?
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
  #: **THESE TWO ABSENCE ARMS HAVE A NEW SUBJECT SINCE 323, AND IT IS NOT
  #: "THIS BOX HAS NO ENGINE".** The presence read above is what decides that,
  #: and this branch is only entered where it answered YES -- so an absence
  #: HERE means the container resolved minutes ago and does not now: it was
  #: removed, renamed or the daemon went away UNDER this receipt. That is a
  #: rarer and quite different reading from the one these words used to carry,
  #: and it is stated rather than deleted, because a stop whose subject
  #: vanished mid-receipt is a thing a reader must be told about by name.
  if [ "$_have_docker" = no ]; then
    log "  stop at $STOP_TS; state DOCKER WENT AWAY UNDER THIS RECEIPT (the presence read above resolved $ENGINE_NAME and command -v docker now finds nothing; docker stop rc=$_stop_rc); TierA=$_tier -- THE STOP'S SUBJECT CHANGED MID-RECEIPT: what this window took away is UNMEASURED, not zero"
  elif [ "$_st_rc" -ne 0 ] || [ -z "$_st" ]; then
    log "  stop at $STOP_TS; state CONTAINER GONE UNDER THIS RECEIPT (the presence read above resolved $ENGINE_NAME and docker, which IS still present, no longer does; docker stop rc=$_stop_rc, docker inspect rc=$_st_rc, status empty); TierA=$_tier -- THE STOP'S SUBJECT CHANGED MID-RECEIPT: removed or renamed since the read, so what this window took away is UNMEASURED, not zero"
  else
    log "  stop at $STOP_TS; state $_st ($ENGINE_NAME present on this box, stopped by this receipt: docker stop rc=$_stop_rc, docker inspect rc=0); TierA=$_tier (expect 000)"
  fi
  #: SET HERE AND NOWHERE ELSE: after the stop, in the stop's own branch.
  OUTAGE_TAKEN=yes
elif [ "$MODE" = FULL ] && [ "$WR_PHASE" = engine-free ]; then
  #: 421: THE ENGINE-FREE PHASE, AND IT STOPS NOTHING ON ANY BOX.
  log "######## NO TIER A OUTAGE -- the ENGINE-FREE phase of a FULL receipt (421)"
  log "  lint, test, test-overlay and test-clock-span with REPLAY_GATE=0 and the"
  log "  engine LIVE. NOTHING IS ARMED OR STOPPED. The replay arms run in the window"
  log "  phase, which refuses to open until this phase's receipt is green for this tree."
  #: An outage declared on this phase is a contradiction the gates refuse at
  #: exit 2; dropped here and the drop printed, as the LIGHT branch does.
  _keep=(); _drop=(); _i=0
  while [ "$_i" -lt ${#GRID_ARGS[@]} ]; do
    if [ "${GRID_ARGS[$_i]}" = "--engine-outage" ]; then
      _drop+=("${GRID_ARGS[$_i]}" "${GRID_ARGS[$((_i+1))]:-<no value>}"); _i=$((_i+2))
    else
      _keep+=("${GRID_ARGS[$_i]}"); _i=$((_i+1))
    fi
  done
  if [ ${#_drop[@]} -gt 0 ]; then
    GRID_ARGS=(${_keep[@]+"${_keep[@]}"})
    log "  engine-free: dropped ${_drop[*]} from the forwarded arguments -- this phase takes no outage."
  fi
elif [ "$MODE" = FULL ]; then
  #: ===== 323: FULL, AND THERE IS NO ENGINE HERE. THE THIRD STATE, AND A WORD.
  #: **ONE LINE, carrying its own subject.** The receipt's own rule is that the
  #: denominator goes IN the verdict line, because the reader quotes ONE line:
  #: `engine=skipped` with the `docker inspect` reading beside it cannot be
  #: read as an engine that failed, and `engine=3` could.
  log "engine: not on this box, no outage taken -- $ENGINE_WHY"
  log "  NOTHING WAS ARMED, STOPPED OR STARTED. No restore timer: the timer exists only"
  log "  to undo a stop, and an armed one with no stop behind it is the false alarm this"
  log "  item removes -- it FIRED on this box at 2026-10-30 02:04:29 PDT and left a"
  log "  FAILED unit (see sweep_phantom_restore). No outage is declared to the gates"
  log "  either: the branch that performs the stop is the branch that declares it (251),"
  log "  and this branch performs none."
  log "  THIS IS NOT A LIGHT RECEIPT: the span classifies $MODE and gets FULL's five"
  log "  gates. Only the engine step is skipped, and only because its subject is absent."
else
  log "######## NO TIER A OUTAGE -- this span classifies $MODE"
  log "  The engine is NOT stopped, the restore guard is NOT armed, and no window opens."
  log "  There is nothing to restore because nothing is being taken away; the guard is"
  log "  armed by the same branch that does the stopping, so a FULL run cannot lose it."
  log "  pre-state above is the engine's state for the whole of this receipt."
  log "  (engine presence read above: $ENGINE_HERE -- a LIGHT receipt does not depend on"
  log "  it, and touches a guard left armed by a previous FULL run in NEITHER direction.)"
fi

#: THE RECOVERY IS ALSO CONDITIONAL. `start_engine` here exists to undo the
#: stop above; on a $MODE run there was no stop, and calling it would print
#: "docker start" and an outage end that never happened -- and could block up
#: to 15 minutes polling an engine that never left `running`.
if ! cd "$W"; then
  log "CANNOT cd $W"
  #: **THE SECOND CALLER, AND ITS rc IS NOW READ** (274 step 0a). It was
  #: discarded here, so every outcome of the restore on this path -- confirmed
  #: up, container dead, ceiling, stale, and now a blind reader -- printed the
  #: same nothing, and the guard was left armed with no line saying why. The
  #: guard is deliberately NOT disarmed on this path even on rc 0: this exit is
  #: an abort, not a clean finish, and a redundant `docker start` against a
  #: running container is harmless where a cancelled timer is a 62-hour outage.
  if [ "$OUTAGE_TAKEN" = yes ]; then
    start_engine; _crc=$?
    log "  restore attempted on the way out: start_engine rc=$_crc"
    if [ "$_crc" -eq 6 ]; then
      log "  and that 6 is the LOG READER, not the engine -- the engine's state is"
      log "  UNMEASURED here, not bad. The guard is left armed on that account."
    else
      log "  the guard is left armed regardless: this is an abort, not a clean finish."
    fi
  else
    log "  (nothing was stopped, so nothing to restore -- mode=$MODE, engine here=$ENGINE_HERE)"
  fi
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
#: **AND THE LABEL HAS THREE FACTS TO FOLLOW SINCE 323**, because "ENGINE UP"
#: over a box that has no engine is the same clause-with-no-subject one layer
#: up: nothing here is up, down, or measured.
if [ "$OUTAGE_TAKEN" = yes ]; then log "######## four gates, engine down (window phase: the replay arms alone)"
elif [ "$MODE" = FULL ] && [ "$WR_PHASE" = engine-free ]; then log "######## four gates, ENGINE UP (the engine-free phase of a FULL receipt, 421)"
elif [ "$MODE" = FULL ]; then log "######## four gates, NO ENGINE ON THIS BOX (FULL gates, engine step skipped -- $ENGINE_WHY)"
else log "######## four gates, ENGINE UP (no outage taken -- $MODE receipt)"; fi
#: **THE INSTRUMENT SITS DOWNSTREAM OF ITS SUBJECT** (CLAUDE.md): the "AS
#: GIVEN" line far above is printed before the FULL branch can append this
#: wrapper's own declaration, so it is not a record of what the gates were
#: called with. This one is, and it is printed on the statement immediately
#: before the call so nothing can come between the reading and its subject.
#: 421: THE PHASE IS SPELLED BY THIS SCRIPT, on the FULL path only (a LIGHT
#: receipt is one run and `four_gates.sh` refuses a phase under LIGHT).
if [ "$MODE" = FULL ]; then GRID_ARGS=(--phase "$WR_PHASE" ${GRID_ARGS[@]+"${GRID_ARGS[@]}"}); fi
log "  four_gates.sh argv FINAL (what the gates are called with): ${GRID_ARGS[*]:-<none>} $GATES_DIR"
bash tools/four_gates.sh ${GRID_ARGS[@]+"${GRID_ARGS[@]}"} "$GATES_DIR" > "$GATES_STDOUT" 2>&1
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
log "  four_gates.sh exited $FRC  (0 green, 1 a red gate, 87 NETWORK, 88 a uv-cache refusal, 94 a stale-infra refusal, 97 a census VOID, 98 a pre-check refusal; the per-gate record is the sum-of-exits line)"
#: ============ 638t: WHAT THE GATES' EXIT MEANS, NAMED ONCE AND CARRIED TO THE END
#: **A REFUSED GATE READ AS A GREEN UNIT.** This script used to end on its DONE
#: line whatever `$FRC` was, so it exited 0 over a 93 and `arm_watcher.sh`
#: reported `result=success` for a run that ran no gate. The class decides two
#: things below: whether the VERDICT block may quote a receipt at all (never on a
#: refusal: the gates wrote nothing, and a `receipt.txt` in the directory is the
#: previous run's -- on the same commit its TREE line even matches), and this
#: script's own exit status, which is `$FRC` itself whenever it is not 0. The
#: codes are `tools/four_gates.sh`'s table (beside its exit-93 refusal).
FG_CLASS=REFUSED
case "$FRC" in
  0)  FG_CLASS=GREEN; FG_WHY="every gate green" ;;
  1)  FG_CLASS=RED;   FG_WHY="a red gate (the per-gate record is the receipt's sum-of-exits line)" ;;
  97) FG_CLASS=VOID;  FG_WHY="a census VOID (another pytest tree was on the box; neither red nor green)" ;;
  #: 647: every red gate died on name resolution or an unreachable index (read
  #: from each gate's own log). Not green and not publishable, and not the change's
  #: red either: the receipt names each such gate on a `NETWORK <gate>:` line.
  87) FG_CLASS=NETWORK; FG_WHY="every red gate died on the NETWORK (name resolution or an unreachable index), not on a test or a calendar finding; re-run with the box online" ;;
  88) FG_WHY="the uv cache lacks a piece the offline stages need (uv-cache refusal, before gate 1; the gates' line names it and the fill command, make uv-cache-fill); no gate ran" ;;
  2)  FG_WHY="a usage or precondition refusal; no gate ran" ;;
  86) FG_WHY="a filesystem the gates write to is under the gate's room floor (661, tools/gate_room.sh; the gates' line names it and its free figure); no gate ran" ;;
  93) FG_WHY="the output directory $GATES_DIR already holds a previous run's files, so nothing was written and no gate ran; arm again with a fresh <archive-dir>" ;;
  94) FG_WHY="shared infrastructure is behind origin/main (stale-infra refusal); no gate ran" ;;
  95) FG_WHY="the job grid holds this run (grid refusal); no gate ran" ;;
  98) FG_WHY="no pre-check certifies this tree (pre-check refusal); no gate ran" ;;
  90|91|92) FG_WHY="a wrapper-level refusal code ($FRC) returned by the gates; no gate verdict" ;;
  *)  FG_WHY="an exit code with no documented meaning; no gate verdict" ;;
esac
if [ "$FG_CLASS" = REFUSED ]; then
  log "  REFUSED: four_gates.sh exit $FRC -- $FG_WHY"
  awk '/REFUSING|REFUSED/ { print "    gates said: " $0; exit }' "$GATES_STDOUT" 2>/dev/null
fi
if [ "$FRC" -eq 97 ]; then
  log "######## RECEIPT VOID (census, exit 97)"
  log "  another pytest tree was on the box; NOTHING PUBLISHES. Re-run on a still"
  log "  box. The void log is the record of the ATTEMPT and not a defect of the"
  log "  tree -- a 97 must reach a push gate as neither a red nor a green."
fi

#: THE MIRROR OF THE BRANCH ABOVE, on the same condition. `ERC=na` and not 0 on
#: the LIGHT path: a 0 here would read as "the engine was confirmed up by
#: start_engine", which is a measurement nobody took.
if [ "$OUTAGE_TAKEN" = yes ]; then
  start_engine; ERC=$?
  log "######## TIER A OUTAGE END (start_engine rc=$ERC)"
  #: **THREE OUTCOMES, WRITTEN AS THREE BRANCHES** (274 step 0a). This was
  #: `[ "$ERC" -eq 0 ] && disarm_guard || log ...` -- an `&&`/`||` list whose
  #: second arm also runs if `disarm_guard` itself fails, so a failed disarm
  #: would have printed "GUARD LEFT ARMED on purpose" over a guard whose state
  #: nobody read. It is an `if` now, and rc 6 gets its own arm: the guard is
  #: still left armed, but the REASON is the instrument and the log says so.
  #: An armed guard over a blind reader is a redundant `docker start`; an
  #: unarmed one over a dead engine is the 62-hour outage.
  if [ "$ERC" -eq 0 ]; then
    disarm_guard
  elif [ "$ERC" -eq 6 ]; then
    log "GUARD LEFT ARMED, and the reason is the LOG READER and not the engine: the"
    log "  serve-line read could not see this container's start, so the engine was"
    log "  neither confirmed up nor found down. Leaving it armed costs a redundant"
    log "  \`docker start\` on a container that is probably already running; disarming"
    log "  it on an UNMEASURED engine is the 62-hour shape. So it stays."
  else
    log "GUARD LEFT ARMED on purpose: the engine is not confirmed up"
  fi
elif [ "$MODE" = FULL ] && [ "$WR_PHASE" = engine-free ]; then
  ERC=na
  log "######## NO OUTAGE TO END (the engine-free phase stopped nothing; the guard is"
  log "  neither armed, disarmed nor touched)"
elif [ "$MODE" = FULL ]; then
  #: ===== 323: THE THIRD WORD, AND IT IS NOT 0 AND NOT A NUMBER AT ALL.
  #: `start_engine` is not called, so there is no rc to report and inventing a
  #: 0 would read as "the engine was confirmed up", a measurement nobody took.
  #: `3` is what this box published before today -- `start_engine`'s
  #: died-during-load code, over a container that never existed -- and a reader
  #: of `engine=3` on gx10-1 is reading a real dead engine. One word cannot
  #: mean both, so the absent case gets its own and it is not spellable as an
  #: exit status.
  ERC=skipped
  log "######## NO OUTAGE TO END, engine=skipped (nothing was stopped because the"
  log "  engine is not on this box, so nothing is started and no timer is disarmed;"
  log "  this is NOT engine=0, which would claim a confirmed-up engine, and NOT"
  log "  engine=3, which is start_engine's died-during-load code on a real engine)"
  #: AND THE CLOSE SWEEPS WHAT EARLIER RUNS LEFT. Here and not earlier: the
  #: gates have run, so the receipt is ending, and a reset at the start would
  #: have cleared the evidence before anything read it.
  sweep_phantom_restore
else
  ERC=na
  log "######## NO OUTAGE TO END (nothing was stopped, so nothing is started and the"
  log "  guard is neither disarmed nor touched -- if one is armed it belongs to another run)"
fi

log "######## VERDICT"
R="$GATES_DIR/receipt.txt"
if [ "$FG_CLASS" = REFUSED ]; then
  #: 638t: NO RECEIPT IS QUOTED OVER A REFUSAL, not even one whose TREE matches:
  #: the gates wrote nothing this run, so any file here is another run's record.
  log "  REFUSED, NO VERDICT: four_gates.sh exit $FRC -- $FG_WHY."
  log "  Nothing in $GATES_DIR is this run's and nothing of it is quoted; this run's"
  log "  record is $GATES_STDOUT."
elif [ -f "$R" ]; then
  #: THE 800-BYTE FLOOR IS A GREEN-PATH CHECK. A census VOID stops after the
  #: first gate, so a void receipt is legitimately shorter; it is comfortably
  #: over 800 today, and if that ever stops being true a short VOID would read
  #: as "NO RECEIPT FILE", which is a void reading as an absence.
  log "  receipt $(stat -c %s "$R") bytes (floor 800, a GREEN-path figure)"
  #: ================= WHOSE RECEIPT IS THIS? ASKED BEFORE A WORD IS QUOTED
  #: **ONE MISSING ASSERTION, AND EVERY READ BELOW INHERITED IT** (274 step 6;
  #: gx10-2's finding on a 93, root-caused by them, confirmed in source here).
  #: `[ -f "$R" ]` establishes that a receipt EXISTS in the output directory, and
  #: nothing anywhere -- not here, not in the gate call, not in the argv -- ever
  #: established THAT THIS RUN WROTE IT. On `four_gates.sh` exit 93, the refusal
  #: when the output directory already holds artefacts (`tools/four_gates.sh`'s
  #: "REFUSING: the output directory ... ALREADY HOLDS"),
  #: the refusal fires BEFORE `mkdir -p` and before any gate writes, so this run
  #: produces no receipt at all -- and the leftover `receipt.txt` IS PRECISELY
  #: WHAT MADE THE REFUSAL FIRE. `[ -f "$R" ]` was then true BECAUSE OF the
  #: previous run, and this block printed that run's TREE, HEAD, GATE lines and
  #: sum-of-exits under this run's `######## VERDICT` heading: a green receipt
  #: quoted whole against a window that ran not one gate.
  #:
  #: **THE ROOT IS THE ONE ASSERTION AND NOT A LIST OF AFFECTED READS.** Each
  #: read below could be given a freshness test of its own and the next read
  #: added would not have one, so the question is asked ONCE, here, and the whole
  #: quoting block sits inside the answer.
  #:
  #: **A CONTENT ASSERTION, NEVER mtime AND NEVER MERE EXISTENCE.** An mtime is a
  #: fact about the filesystem: a 93 leaves the old file's mtime exactly as it
  #: was, so a freshness test on it answers about the wrong subject, and on a
  #: fast re-run into a directory written seconds ago it answers wrongly in the
  #: other direction too. Existence is what was already being read. The
  #: receipt's own `^TREE` line against `$WTREE` -- the tree THIS script read and
  #: printed at its own start -- is the discriminator, and it is the same line
  #: CLAUDE.md relies on for an unchanged red.
  RTREE=$(grep -m1 '^TREE ' "$R" | awk '{print $2}')
  if [ "$RTREE" != "$WTREE" ]; then
    log "  *** the receipt in the output directory is NOT this run's: it carries"
    log "  TREE '${RTREE:-<no TREE line>}' and this run's tree is '$WTREE'."
    log "  QUOTING NOTHING. Not the gates, not the sum-of-exits, not the RED lines"
    log "  and not the mode header -- a figure quoted under this heading would be a"
    log "  verdict about another window. On four_gates rc=$FRC this is the reading to"
    log "  expect when that rc is 93: the output directory already held artefacts, the"
    log "  refusal wrote nothing, and the file that MADE it refuse is the one sitting"
    log "  here. THIS run's record is $GATES_STDOUT; the receipt above"
    log "  belongs to whoever wrote tree ${RTREE:-<none>}. ***"
  else
    grep -hE '^GATE |^  NETWORK |^network: |sum-of-exits|^TREE|^HEAD|dirty-lines|^VOID|^  CENSUS-PROC|^census (before|during|after) ' "$R" | sed 's/^/    /'
    grep -hE '^(FAILED|ERROR) ' "$GATES_DIR"/lint.log "$GATES_DIR"/test.log "$GATES_DIR"/test-orders.log "$GATES_DIR"/test-replay.log 2>/dev/null | sort -u | head -6 | sed "s/^/    $([ "$FG_CLASS" = NETWORK ] && echo NETWORK || echo RED): /"
    #: **THE RECEIPT'S OWN MODE, READ BACK OUT OF THE ARTEFACT** -- not a
    #: restatement of `$MODE`. This script and `four_gates.sh` each ask the
    #: classifier once, and a tree that changed between the two calls can make
    #: them disagree. The shape of that disagreement is an engine stopped for a
    #: receipt that then ran two gates, or a replay arm run against a live
    #: engine, and neither leaves any other trace. The header line is downstream
    #: of THEIR decision, so it is a witness; printing `$MODE` twice would not be.
    #:
    #: **AND THAT JUSTIFICATION IS THE FIRST THING A 93 TAKES AWAY, WHICH IS WHY
    #: THE GUARD ABOVE IS WHAT MAKES THIS PARAGRAPH TRUE** (274 step 6). The
    #: header line is a witness BECAUSE it is downstream of THEIR decision -- of
    #: the decision `four_gates.sh` made IN THIS RUN. A `receipt.txt` written by
    #: a previous run is downstream of a DIFFERENT run's classifier, so the one
    #: property this paragraph rests on is exactly the property lost in the case
    #: the check failed in, and "mode agrees" or "*** MODE DISAGREEMENT" was
    #: printed about two classifications that were never meant to be compared.
    #: The stated reason was falsified by its own failing case; it is sound now
    #: only because `$RTREE` is asserted before this line is reached.
    RMODE=$(grep -m1 '^mode: ' "$R" | awk '{print $2}')
    if [ "$RMODE" = "$MODE" ]; then
      log "  mode agrees: this wrapper and the receipt header both say $MODE"
    else
      log "  *** MODE DISAGREEMENT: this wrapper decided '$MODE' and acted on it (outage"
      log "  taken or skipped accordingly); the receipt header says '${RMODE:-<no mode line>}'."
      log "  One of the two classifications is not the one this window was paid for. ***"
    fi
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
#: **THE CONDITION IS THE OUTAGE AND NOT THE MODE** (323). A FULL receipt on a
#: box with no engine has no stop and no serve line either, and reporting a
#: zero there is the same false-ZERO in a mode that used to guarantee a window.
if [ "$OUTAGE_TAKEN" != yes ]; then
  #: **NO OUTAGE WAS TAKEN, SO THERE IS NO WINDOW** -- and a zero here would be
  #: exactly the false-ZERO this receipt keeps being burnt by. The window is
  #: [stop, serve line] and a LIGHT receipt has NEITHER bound: not a zero-length
  #: window, no window. "Not measured" and "measured zero" are different
  #: readings and this prints the first.
  log "  cost: NO OUTAGE TAKEN. The window is [stop, serve line]; this receipt has"
  log "  no stop and no serve line, so there is no window to cost. NOT ZERO -- not"
  log "  measured, because nothing was taken away."
  if [ "$MODE" = FULL ] && [ "$WR_PHASE" = engine-free ]; then
    log "  WHY NOT: this is the ENGINE-FREE phase of a FULL receipt (421); Tier A served"
    log "  throughout. The window phase is costed when it runs."
  elif [ "$MODE" = FULL ]; then
    log "  WHY NOT: the span classifies FULL and the engine is NOT ON THIS BOX"
    log "  ($ENGINE_WHY). Tier A did not serve here either -- there is no Tier A here"
    log "  to serve, which is a different sentence from \"Tier A served throughout\"."
  else
    log "  WHY NOT: the span classifies $MODE, which stops nothing. Tier A served"
    log "  throughout (engine presence read: $ENGINE_HERE)."
  fi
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
    #: **AND WHICH ABSENCE IT IS** (274 step 0a). One sentence covered every
    #: non-zero rc, and on rc 6 "the engine never confirmed up" is a claim about
    #: the engine drawn from a reading about the READER. The window is open
    #: either way; the two causes are not the same record.
    if [ "$ERC" = 6 ]; then
      COST_END_KIND="NOT A SERVE LINE, AND THE WINDOW'S END IS UNMEASURABLE: start_engine rc=6 -- the log reader could not see this container's start, so no serve line could be read and the engine was neither confirmed up nor found down. The end below is this script's clock, provisional. The real figure may be SMALLER than this (the engine may have served long before) or larger; this is not a bound in either direction."
    else
      COST_END_KIND="NOT A SERVE LINE: start_engine rc=$ERC, so the engine never confirmed up and THIS WINDOW IS STILL OPEN. The end below is this script's clock, provisional, and the real figure is larger."
    fi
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
#: print it, and it carries the mode and both exit codes. (Since 638t this script
#: also EXITS with the gates' status, so a red, void or refused run is
#: `Result=exit-code` and never `success`.) Should a future version
#: ever branch on a unit's result, it must require `EXIT_CODE=exited` and never
#: trust `result=success`.
#: ============ 425: THE WINDOW RELEASES THE ENGINE-FREE DONE REF IT CONSUMED
#: The engine-free unit's `--end` re-stamps its window to
#: `refs/push-take/receipt-done-<box>-<due>` on a green, and nothing ever
#: released it: `push_gate.sh --push` swaps ONE done ref of this box (the
#: window's) for its lock, so the engine-free one sat on origin to its due and
#: 399's, 414's and 421's receipts each needed `--release-window` by hand. This
#: run consumed that receipt, so it releases that ref here, green or red --
#: a red window leaves nothing to push and a green one holds origin by its own
#: done ref once its `--end` re-stamps it.
#:
#: WHICH REF, read from origin and never from a name: (a) THIS BOX is the box
#: of the RUNNING window take on this run's HEAD -- the ref `arm_watcher.sh`
#: took for this very run, whose `--end` has not run yet, so it is still the
#: running form (323's source arm keeps `hostname` out of this file, and the
#: reading is the stronger key anyway); (b) the ref released is a DONE form of
#: that box whose sha is the engine-free receipt's own HEAD line -- the commit
#: that unit's arm took its window for, which a docs-only rebase leaves behind.
#: Another box's ref, a done ref on any other commit and this run's own window
#: are left alone. Read and released through `tools/push_take.py` against
#: `$W`'s origin; every failure is logged and leaves the ref to expire by its
#: own name, which is the safe direction.
release_consumed_ef_done() {
  local rows st form ref due sha r box="" n=0
  log "######## ENGINE-FREE DONE REF (425): releasing the one this window consumed (four_gates=$FRC)"
  case "$_ef_head" in
    ''|*[!0-9a-f]*) log "  NOT RELEASED: the engine-free receipt's HEAD line '${_ef_head:-<none>}' is not a commit, so no ref can be matched to it"; return 0 ;;
  esac
  #: `push_take.py read` refuses an unreachable remote with exit 93 (432 (3);
  #: it used to read it as EMPTY), so an unread origin lands in the `||` arm
  #: here and is named there.
  rows=$(PYTHONPATH= python3 -B "$WR_PUSH_TAKE" read --repo "$W" 2>/dev/null) || {
    log "  NOT RELEASED: \`push_take.py read\` against $W's origin failed; any engine-free done ref expires by its own name"
    return 0; }
  while read -r st form ref due sha; do
    [ "$form" = WINDOW ] && [ "$sha" = "$WHEAD" ] || continue
    r=${ref#refs/push-take/receipt-}; box=${r%-*}
    break
  done <<<"$rows"
  if [ -z "$box" ]; then
    log "  NOT RELEASED: no window take ref at origin on this run's HEAD $WHEAD, so"
    log "  which box's done refs are this box's is UNREAD (origin unreachable, or the"
    log "  window was not armed through arm_watcher.sh). Any engine-free done ref"
    log "  expires by its own name; \`push_gate.sh --release-window <ref>\` frees it by hand."
    return 0
  fi
  while read -r st form ref due sha; do
    [ "$form" = DONE ] && [ "$sha" = "$_ef_head" ] || continue
    case "$ref" in "refs/push-take/receipt-done-$box-"*) ;; *) continue ;; esac
    n=$((n+1))
    if PYTHONPATH= python3 -B "$WR_PUSH_TAKE" release "$ref" --repo "$W" >/dev/null 2>&1; then
      log "  ENGINE-FREE DONE REF RELEASED  $ref  (box $box, sha $sha = the engine-free receipt's HEAD; window four_gates=$FRC)"
    else
      log "  ENGINE-FREE DONE REF RELEASE FAILED  $ref -- it expires by its own name at ${ref##*-}"
    fi
  done <<<"$rows"
  [ "$n" -gt 0 ] || log "  NONE FOUND: no receipt-done-$box-* ref at origin on $_ef_head (already released, swept, or never re-stamped); nothing released"
}
WR_PUSH_TAKE=${WR_PUSH_TAKE:-$SELF_REPO/tools/push_take.py}
if [ "${EF_CONSUMED:-no}" = yes ]; then release_consumed_ef_done; fi

log "######## DONE (mode=$MODE phase=$WR_PHASE guard=${WB_GUARD_S:-na}s ceiling=${WB_CEILING_S:-na}s four_gates=$FRC engine=$ERC)"
#: 638t: THE UNIT'S RESULT IS THE GATES' RESULT. A non-zero `$FRC` ends this
#: script with that same status, so systemd records `exit-code` and
#: `arm_watcher.sh --end` writes FAILED, never DONE/success. The last line says
#: which of the three it is and why, for the reader who reads only the tail.
case "$FG_CLASS" in
  GREEN) exit 0 ;;
  RED)   log "######## RED (four_gates=$FRC: $FG_WHY) -- this unit ends exit $FRC" ;;
  VOID)  log "######## VOID (four_gates=$FRC: $FG_WHY) -- this unit ends exit $FRC" ;;
  NETWORK) log "######## NETWORK (four_gates=$FRC: $FG_WHY) -- this unit ends exit $FRC" ;;
  *)     log "######## REFUSED (four_gates=$FRC: $FG_WHY) -- this unit ends exit $FRC" ;;
esac
exit "$FRC"

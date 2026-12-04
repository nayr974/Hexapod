#!/usr/bin/env bash
# THE NIGHTLY FULL RUN on gx10-2 (task 193 step 3, RYAN-DECISIONS 76).
#
# Five gates against ORIGIN/MAIN in a throwaway tmpfs worktree, every night, on the
# box that has no engine to stop. Its job is the one a per-landing receipt cannot do
# once landings go LIGHT: notice that main is red even though nobody pushed anything
# that classified FULL.
#
# Usage:
#   tools/nightly_receipt.sh [--date YYYY-MM-DD] [--keep]
#   776: THIS NIGHTLY (the 09:30Z unit, five gates, unchanged) IS WHERE `test-orders`
#   AND THE WHOLE-TREE `test-clock` RUN since they left the FULL receipt.
#   EVERY RUN THAT REACHES A VERDICT ENDS WITH ONE MACHINE LINE (776), beside the
#   human `NIGHTLY GREEN|RED|SKIPPED` line and read by `tools/nightly_verdict.py`:
#       NIGHTLY-VERDICT result=<GREEN|RED|SKIPPED> date=<d> gates=<g>:<exit>,...
#           head=<sha|-> tree=<sha|-> failing=<id>,...|-
#   tools/nightly_receipt.sh --derive-timeout
#       READ-ONLY: the FLOOR the unit's start timeout must clear (661, a floor
#       since 732), derived from this box's last three COMPLETED nightlies the way
#       `arm_watcher.sh --ceiling derive` derives a gates ceiling: 25% over the
#       longest of the three, then off a round ten with a trailing 7. Prints `DERIVED <s> longest <s> over 3 nightlies: ...`,
#       exit 0; `DERIVE-UNAVAILABLE <n>` and exit 1 with fewer than three.
#
# **WHY IT RUNS IN A WORKTREE WITH NO `.venv`, AND WHY THAT IS ASSERTED.**
# On 2026-10-15 gx10-2 pushed two test files that were green on gx10-2 and TEN
# DETERMINISTIC FAILURES on gx10-1, because both fixtures assumed `$REPO/.venv`
# exists -- true in a main checkout, false in a worktree, and every receipt on
# gx10-1 is taken in one. CLAUDE.md already carried the sentence. The reason it
# did not help is that gx10-2 had never once run that shape: the worktree rule is
# scoped to the box whose live unit imports the package, which is gx10-1's.
#
# So this nightly runs THE OTHER BOX'S SHAPE on purpose, and asserts it rather than
# hoping for it: no `.venv` under the worktree before the gates and none after, the
# interpreter taken from the MAIN checkout, and `<package>.__file__` resolved inside
# the worktree before any verdict is believed. A nightly that quietly grew a `.venv`
# would go back to testing this box's shape twice, which is a second opinion from
# the same witness.
#
# **WHAT IT DOES NOT STAND IN FOR**, said here so a green is not over-read: this box
# has no Tier A engine, no golden replay recordings (they live in gx10-1's
# `~/bench-archive/31`, the 5 MB rule), and no robot. A green nightly says main's
# tree is green in the worktree shape on this box. It does not certify gx10-1's
# receipt and never will.
#
# **THE INTERPRETER IS THE MAIN CHECKOUT'S VENV, FOUND BY `sys.prefix`.**
# `Path(sys.executable).resolve()` is a TRAP here and it was measured on both boxes
# (gx10-1, 2026-10-16): uv's `.venv/bin/python` is a symlink to the managed CPython,
# so `.resolve()` deliberately leaves the venv and `parents[1]` is `sys.base_prefix`
# -- the base interpreter, with no pytest in it. `sys.prefix` is the venv.
set -uo pipefail

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=${NIGHTLY_REPO:-$(cd -- "$HERE/.." && pwd -P)}
ARCHIVE=${NIGHTLY_ARCHIVE:-$HOME/bench-archive/nightly}
WORKTREE_ROOT=${NIGHTLY_WORKTREE_ROOT:-/dev/shm}
GIT=${NIGHTLY_GIT:-git}

ALL_GATES="lint test test-overlay test-orders test-clock"
DATE="" KEEP=0 DERIVE_ONLY=0 GATES=$ALL_GATES
ORIG_ARGS=("$@")
while [ $# -gt 0 ]; do
  case "$1" in
    --derive-timeout) DERIVE_ONLY=1; shift ;;
    --date) DATE="${2-}"; shift 2 || { echo "--date needs a value"; exit 2; } ;;
    --keep) KEEP=1; shift ;;
    *) echo "usage: $0 [--date YYYY-MM-DD] [--keep]"; exit 2 ;;
  esac
done

#: ---- 661: THE START TIMEOUT IS DERIVED FROM THE SUITE'S MEASURED TIME
#: **MEASURED: 2026-11-27's nightly was terminated on `TimeoutStartSec=9000`** (2 h
#: 30 min, typed once when five gates ran "about 60 minutes"), after 11-23 ran 2 h
#: 19 min 55 s, 11-24 2 h 22 min 28 s and 11-25 2 h 25 min 11 s: the suite grew into
#: a round number, the shape `arm_watcher.sh`'s `_derive_ceiling` exists for
#: (gates253, killed at 3,600 s). So the figure has the same derivation: the last
#: three COMPLETED nightlies in this archive (a `NIGHTLY start` and a `NIGHTLY end`
#: line with a GREEN or RED verdict between them; an ABORT, a SKIP or a run killed
#: before its end line has no duration to read), 25% over the longest, a trailing 7.
#: A unit file cannot compute, so every nightly prints the two side by side, and
#: says TIMEOUT BELOW DERIVED when the installed one is the smaller.
#: 732: A FLOOR, NOT THE VALUE. 661 typed this function's output (10887 s) into the
#: unit, and the run grew through it within a week (11-30 one minute inside, 12-01
#: and 12-02 killed). The unit now carries a seven-hour BOUND that keeps a hung run
#: from blocking the next arming; this derivation is the floor that bound must
#: clear, and tests/test_nightly_receipt.py holds it at twice the longest completed
#: run. TIMEOUT BELOW DERIVED means the run is nearing the bound: raise it.
_derive_timeout() {
  local v s e st en secs
  local -a durs=()
  while read -r st secs; do durs+=("$secs"); done < <(
    for v in "$ARCHIVE"/*/verdict.txt; do
      [ -f "$v" ] || continue
      grep -qE '^NIGHTLY (GREEN|RED) ' "$v" || continue
      s=$(grep -m1 '^NIGHTLY start ' "$v" | awk '{print $3}')
      e=$(grep '^NIGHTLY end ' "$v" | tail -n 1 | awk '{print $3}')
      [ -n "$s" ] && [ -n "$e" ] || continue
      st=$(date -u -d "$s" +%s 2>/dev/null) && en=$(date -u -d "$e" +%s 2>/dev/null) || continue
      printf '%s %s %s\n' "$s" "$(( en - st ))" "$(basename -- "$(dirname -- "$v")")"
    done | sort -r | head -3 | awk '{print $1, $2 "=" $3}'
  )
  if [ "${#durs[@]}" -lt 3 ]; then
    echo "DERIVE-UNAVAILABLE ${#durs[@]}"
    return 1
  fi
  local longest=0 d n
  for d in "${durs[@]}"; do n=${d%%=*}; [ "$n" -gt "$longest" ] && longest=$n; done
  echo "DERIVED $(( (longest * 125 / 100 / 10) * 10 + 7 )) longest $longest over 3 nightlies: ${durs[*]}"
}
if [ "$DERIVE_ONLY" = 1 ]; then
  _derive_timeout; exit $?
fi
#: The installed unit's figure, read from the file systemd loaded it from (a linked
#: unit's FragmentPath is this repo's file). `NIGHTLY_UNIT_FILE` is a test's seam.
_unit_timeout() {
  local f=${NIGHTLY_UNIT_FILE:-}
  if [ -z "$f" ]; then
    f=$(systemctl --user show hexapod-nightly-receipt.service -p FragmentPath --value 2>/dev/null)
  fi
  [ -n "$f" ] && [ -f "$f" ] || f="$REPO/deploy/gx10-2/hexapod-nightly-receipt.service"
  awk -F= '/^TimeoutStartSec=/ { print $2; exit }' "$f" 2>/dev/null
}

#: ---- RCPT8: THE RUNNER IS ORIGIN/MAIN'S, NOT THE CHECKOUT'S
#: **MEASURED: 2026-12-04's 09:30Z nightly ended RED (exit 1, 11:20:40Z) with NO
#: `NIGHTLY-VERDICT` line.** The unit's ExecStart is the MAIN CHECKOUT's copy of
#: this file (/home/ryan/repos/Hexapod, then at cdbb5af2b, 34 behind), and that copy
#: predates 776's verdict line (8961844c8): the gates ran origin/main dbb83b6dc in
#: the worktree, the verdict was written by a stale script. A checkout is pulled by
#: hand; origin/main is fetched here every night. So the runner hands itself off:
#: when origin/main's `tools/nightly_receipt.sh` differs from the file running, its
#: copy (and `gate_room.sh`, which it sources) is extracted into this date's archive
#: directory and exec'd with `NIGHTLY_HANDED_OFF` set, once. No copy on origin/main
#: (a planted test repo) or a failed fetch keeps the running file, and says so.
#: A test's work double (410) replaces the work, so it is not handed off either.
if [ -z "${NIGHTLY_HANDED_OFF:-}" ] && [ -z "${NIGHTLY_WORK_DOUBLE+x}" ]; then
  _self="$HERE/$(basename -- "${BASH_SOURCE[0]}")"
  if "$GIT" -C "$REPO" fetch --quiet origin 2>/dev/null \
     && _main=$("$GIT" -C "$REPO" rev-parse --verify --quiet origin/main) \
     && "$GIT" -C "$REPO" cat-file -e "origin/main:tools/nightly_receipt.sh" 2>/dev/null; then
    if ! "$GIT" -C "$REPO" show "origin/main:tools/nightly_receipt.sh" | cmp -s - "$_self"; then
      _rdate=${DATE:-$(date -u +%F)}
      _runner="$ARCHIVE/$_rdate/runner-$_main"
      mkdir -p "$_runner/tools" || { echo "NIGHTLY ABORT: cannot make $_runner"; exit 2; }
      for _f in nightly_receipt.sh gate_room.sh; do
        "$GIT" -C "$REPO" show "origin/main:tools/$_f" > "$_runner/tools/$_f" 2>/dev/null \
          || rm -f -- "$_runner/tools/$_f"
      done
      echo "runner: $_self differs from origin/main $_main; handing off to $_runner/tools/nightly_receipt.sh"
      NIGHTLY_HANDED_OFF="$_main from $_self" NIGHTLY_REPO="$REPO" \
        exec bash "$_runner/tools/nightly_receipt.sh" "${ORIG_ARGS[@]}"
    fi
  fi
fi

DATE=${DATE:-$(date -u +%F)}
OUT="$ARCHIVE/$DATE"
mkdir -p "$OUT" || { echo "cannot make $OUT"; exit 2; }
VERDICT="$OUT/verdict.txt"

say() { printf '%s\n' "$*" | tee -a "$VERDICT"; }
#: 776: THE ONE MACHINE LINE. Args: result, gates field, head, tree, failing.
verdict_line() {
  say "NIGHTLY-VERDICT result=$1 date=$DATE gates=${2:--} head=${3:--} tree=${4:--} failing=${5:--}"
}

: > "$VERDICT"
say "NIGHTLY start $(date -u +%FT%TZ)  box $(hostname)  date $DATE"
say "gates: $GATES"
say "runner: ${NIGHTLY_HANDED_OFF:+handed off, origin/main }${NIGHTLY_HANDED_OFF:-$HERE (no hand-off: it matches origin/main, or origin/main has no copy)}"
_dt=$(_derive_timeout); _ut=$(_unit_timeout)
say "timeout: unit TimeoutStartSec=${_ut:-UNREAD}  derivation: $_dt"
case "$_dt" in
  DERIVED\ *)
    _dv=$(printf '%s' "$_dt" | awk '{print $2}')
    case "$_ut" in
      ''|*[!0-9]*) say "  TIMEOUT UNCOMPARED: the unit's figure is not whole seconds (${_ut:-unread})" ;;
      *) [ "$_ut" -lt "$_dv" ] && say "  TIMEOUT BELOW DERIVED: the unit's ${_ut}s is under the derived ${_dv}s -- this run may be killed short; raise the bound in deploy/gx10-2/hexapod-nightly-receipt.service well above $_dv (tools/nightly_receipt.sh --derive-timeout is its floor)" ;;
    esac ;;
esac

#: ---- A RECEIPT AND THIS NIGHTLY DO NOT SHARE A BOX (246 step 5)
#:
#: **MEASURED: gates242c, exit 97 at 4 min 48 s.** This box's own
#: `hexapod-nightly-receipt.timer` fires 09:30Z daily and `job_grid.py` enumerates the
#: BRAIN's cron only, so the grid has nothing to say about it; a receipt armed across
#: that hour is voided by its own mid-gate census, which was right -- two pytest trees
#: were running. The census is the detector of last resort and it costs the whole
#: receipt, so the collision is refused at the cheap end instead: the nightly is the
#: one that yields, because a receipt is a window someone is holding origin for.
#:
#: BOX-LOCAL: gx10-1 has no such timer, so this check is a no-op there rather than a
#: shape both boxes carry.
#:
#: THE PROBE IS INJECTABLE so a test can drive this branch without arming a real
#: transient unit -- a test of a window script must not be able to start one
#: (CLAUDE.md). Default is the live read.
#:
#: SET-BUT-EMPTY IS THE OVERRIDE FOR "NO RECEIPT IS RUNNING", and the first cut of
#: this probe could not express it: `-n "${NIGHTLY_GATES_PROBE-}"` reads an empty
#: override as UNSET and falls through to the live `systemctl`. The arm driving the
#: negative control therefore read whatever this box happened to be doing -- and
#: inside gates246 this box was running gates246, so the control asserting the skip
#: did NOT happen failed, along with the 5 arms that never set the variable at all.
#: A branch whose test passes only while the box is idle is untested on the one
#: occasion it runs: every FULL receipt. `+x` tests SET-ness, which is the question.
_gates_probe() {
  if [ -n "${NIGHTLY_GATES_PROBE+x}" ]; then printf '%s' "$NIGHTLY_GATES_PROBE"; return 0; fi
  systemctl --user list-units --no-legend --state=active 'gates*' 2>/dev/null | awk '{print $1}'
}
#: ---- THE NIGHTLY'S ENTRY, AND THE ONE SEAM A TEST REPLACES IT AT (410)
#:
#: Everything from the venv resolution to the last exit is `_nightly_work DATE OUT`,
#: called once, after the probe, with the date and archive directory the probe's
#: branch routes to. It is a FUNCTION so a test of the routing above it can replace
#: it: three arms of `tests/test_nightly_receipt.py` drove the probe's "no receipt"
#: branch against the real repo, and in a worktree with its own `.venv` that branch
#: is the real five-gate nightly -- the suite started a nightly inside itself and
#: hung there (407's finding). A test that reaches the work is proving the probe's
#: routing, not the nightly, so the work is what it stubs.
#:
#: The body is left at column 0 rather than re-indented, so `git blame` keeps
#: every line's history. `exit` inside it ends the script, as it always did.
_nightly_work() {
[ $# -eq 2 ] || { echo "usage: _nightly_work DATE OUT (got $# args)"; exit 2; }
DATE=$1 OUT=$2

#: THE VENV, FROM THE MAIN CHECKOUT, via the interpreter's OWN `sys.prefix`.
VENV=$("$REPO/.venv/bin/python" -c 'import sys; print(sys.prefix if sys.prefix != sys.base_prefix else "")' 2>/dev/null)
if [ -z "$VENV" ] || [ ! -x "$VENV/bin/python" ]; then
  say "NIGHTLY ABORT: no usable venv resolved from $REPO/.venv (sys.prefix empty or no bin/python)"
  say "  this is not a red tree: the runner could not run. Treated as LOST MEASUREMENT."
  exit 3
fi
say "venv $VENV  (sys.prefix, NOT Path(sys.executable).resolve() -- that leaves the venv)"

"$GIT" -C "$REPO" fetch --quiet origin || { say "NIGHTLY ABORT: fetch failed"; exit 3; }
TREE=$("$GIT" -C "$REPO" rev-parse origin/main^{tree})
HEADC=$("$GIT" -C "$REPO" rev-parse origin/main)
say "origin/main $HEADC  tree $TREE"

#: ---- 661b (C): A KILLED NIGHTLY'S WORKTREE IS SWEPT BY THE NEXT ONE, the hg-nt
#: rule (`gate_room.sh:gate_tmp_sweep`): OUR naming only (`nightly-<date>-<pid>`
#: under $WORKTREE_ROOT, a directory we own and not a symlink), the pid not alive
#: and not ours, each path listed BEFORE it is removed. `cleanup` removes this
#: run's own tree; a SIGKILL skips `cleanup`, and on the speech box
#: $WORKTREE_ROOT is /dev/shm, so the tree it leaves is RAM.
nightly_wt_sweep() {
  local d pid n=0
  for d in "$WORKTREE_ROOT"/nightly-*-*; do
    [ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] || continue
    pid=${d##*-}
    case "${d##*/}" in nightly-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]-"$pid") ;; *) continue ;; esac
    case "$pid" in ''|*[!0-9]*) continue ;; esac
    [ "$pid" = "$$" ] && continue
    if kill -0 "$pid" 2>/dev/null || [ -e "/proc/$pid" ]; then
      say "nightly sweep: $d KEPT (pid $pid is alive)"
      continue
    fi
    say "nightly sweep: removing $d (pid $pid is not alive; a nightly that never reached its cleanup)"
    "$GIT" -C "$REPO" worktree remove --force "$d" >/dev/null 2>&1 || {
      chmod -R u+rwX -- "$d" 2>/dev/null
      rm -rf --one-file-system -- "$d"
    }
    n=$((n + 1))
  done
  #: NO `git worktree prune`: that would also drop OTHER worktrees' registrations
  #: whose directories are missing, which are not this sweep's to touch.
  say "nightly sweep: $n stale nightly-* worktree(s) removed"
}
nightly_wt_sweep

WT="$WORKTREE_ROOT/nightly-$DATE-$$"
"$GIT" -C "$REPO" worktree add --quiet --detach "$WT" origin/main || {
  say "NIGHTLY ABORT: worktree add failed"; exit 3; }
cleanup() {
  #: 661: the run's own temp tree goes first and always, `--keep` or not: it is
  #: pytest's basetemp root and the suite's tempfiles, never evidence.
  gate_tmp_remove | tee -a "$VERDICT"
  if [ "$KEEP" = 1 ]; then
    say "worktree KEPT at $WT"
  else
    "$GIT" -C "$REPO" worktree remove --force "$WT" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

#: ---- 661: THE NIGHTLY'S OWN TEMP TREE, the gates' rule (`tools/gate_room.sh`).
#: Until 661 its five gates wrote pytest's trees into /tmp/pytest-of-<user>/, where
#: pytest keeps the newest three sessions (about 4.3 GB each, measured) for ever,
#: and a run killed on its start timeout (2026-11-27 12:00Z) left the rest too. Now
#: TMPDIR is `<root>/hg-nt-<pid>`, made here and removed by `cleanup` above, green
#: or red; and a SIGKILLed nightly's tree is swept by the next one, by pid.
# shellcheck source=tools/gate_room.sh
. "$HERE/gate_room.sh"
gate_tmp_sweep nt | tee -a "$VERDICT"
#: Redirected, never piped: a pipe would run `gate_tmp_make` in a subshell and the
#: TMPDIR it exports would never reach the gates below.
if ! gate_tmp_choose >/dev/null || ! gate_tmp_make nt >> "$VERDICT" || [ -z "$GATE_TMP" ]; then
  say "NIGHTLY ABORT: no temp tree could be made (candidates ${GATE_TMP_ROOTS:-/tmp /var/tmp})"
  exit 3
fi
tail -n 1 "$VERDICT"

#: **THE SHAPE, ASSERTED BOTH SIDES.** A `.venv` here would silently turn this
#: into a second run of the main-checkout shape.
if [ -e "$WT/.venv" ]; then
  say "NIGHTLY ABORT: a .venv EXISTS in the fresh worktree ($WT/.venv) -- the shape"
  say "  this run exists to test is gone, so its green would mean something else."
  exit 3
fi
say "shape: no .venv in the worktree (the gx10-1 receipt shape, asserted not assumed)"

export UV_PROJECT_ENVIRONMENT="$VENV" UV_NO_SYNC=1
export PYTHONPATH="$WT/brain/src:$WT/perception/src:$WT/mind/src:$WT/body/src"

#: THE `__file__` GUARD, before any verdict is believed. Four src dirs and not
#: three: a brief on 2026-10-02 named three and `mind` resolved to the live tree.
WHERE=$("$VENV/bin/python" -c '
import brain, perception, mind, body
for m in (brain, perception, mind, body):
    print(m.__name__, m.__file__)
' 2>&1)
say "imports:"
printf '%s\n' "$WHERE" | sed 's/^/  /' | tee -a "$VERDICT" >/dev/null
printf '%s\n' "$WHERE" | sed 's/^/  /'
if printf '%s\n' "$WHERE" | grep -qv "^$WT" && ! printf '%s\n' "$WHERE" | grep -q "$WT"; then
  say "NIGHTLY ABORT: packages did not resolve inside the worktree"
  exit 3
fi
for pkg in brain perception mind body; do
  line=$(printf '%s\n' "$WHERE" | grep "^$pkg ") || true
  case "$line" in
    *"$WT"*) ;;
    *) say "NIGHTLY ABORT: $pkg resolved OUTSIDE the worktree: $line"; exit 3 ;;
  esac
done
say "guard: all four packages resolve inside $WT"

#: THE FIVE GATES. `make` from the worktree, with both uv guards exported above so
#: it cannot build a 249 MB venv in the tree it is testing (162 item 5).
rcs=0
exits=""
gcsv=""
ngates=0
for g in $GATES; do
  s=$(date -u +%FT%TZ)
  (cd "$WT" && make "$g") >"$OUT/$g.log" 2>&1
  rc=$?
  rcs=$(( rcs + rc ))
  exits="$exits $g $rc"
  gcsv="${gcsv:+$gcsv,}$g:$rc"
  ngates=$(( ngates + 1 ))
  say "GATE $g exit $rc  $s -> $(date -u +%FT%TZ)"
  say "  anchored-FAILED $(grep -c '^FAILED ' "$OUT/$g.log")  anchored-ERROR $(grep -c '^ERROR ' "$OUT/$g.log")"
  grep -E 'passed,|passed in' "$OUT/$g.log" | tail -2 | sed 's/^/  /' | tee -a "$VERDICT" >/dev/null
done

#: THE FAILING NAMES, which is what a RED morning message needs. Anchored, and
#: `test-clock`'s five known artefacts are NOT reds -- its own verdict line is the
#: instrument there, and a bare anchored count on a clock log reads 5 as failures.
say "failing tests (anchored, excluding test-clock's declared artefacts):"
for g in $GATES; do
  [ "$g" = test-clock ] && continue
  grep '^FAILED ' "$OUT/$g.log" 2>/dev/null | sed "s/^/  $g /" | tee -a "$VERDICT" >/dev/null
  grep '^FAILED ' "$OUT/$g.log" 2>/dev/null | sed "s/^/  $g /"
done
#: **THE CLOCK GATE'S LABEL IS NOT ITS CAUSE, AND THIS RUN CAN SETTLE IT.**
#: `test-clock` compares each shifted run's failures against the ARTEFACTS list
#: and calls everything else "a CALENDAR FINDING: a literal the clock has walked
#: past". It only ever sees shifted runs, so a test that is simply red at +0 is
#: reported as a calendar finding at every offset -- CLAUDE.md records that
#: exact mislabel, with the instruction to check the attribution against the
#: unshifted run on the same tree.
#:
#: This runner HAS the unshifted run: the `test` gate, same tree, minutes
#: earlier. So it does the cross-check itself instead of leaving a morning
#: reader to do it, which is the difference between a RED message that names a
#: cause and one that names a suspicion. Driven on its first night, where all
#: 10 "calendar findings" were already red at +0 and none was the clock's.
if [ -s "$OUT/test-clock.log" ]; then
  say "test-clock: its expected state is 5 declared artefacts, not 0, so its own"
  say "  verdict line is the instrument and a bare anchored count reads 5 as reds."
  grep -E 'CALENDAR FINDING|OK: the|no literal in tests' "$OUT/test-clock.log" \
    | sort -u | sed 's/^/  /' | tee -a "$VERDICT" >/dev/null
  grep -E 'CALENDAR FINDING|OK: the|no literal in tests' "$OUT/test-clock.log" \
    | sort -u | sed 's/^/  /'

  #: THE ATTRIBUTION CHECK. Any name the clock gate flagged that ALSO failed at
  #: +0 is not a calendar finding, and saying so is the whole value.
  grep -oE '^  tests/[^ ]+::[A-Za-z0-9_]+' "$OUT/test-clock.log" | sed 's/^  //' \
    | sort -u > "$OUT/.clock-names" || true
  #: 776: `test-orders` runs unshifted too, and is the only +0 run the
  #: orders-and-clock nightly has.
  grep -hoE '^FAILED tests/[^ ]+::[A-Za-z0-9_]+' "$OUT/test.log" "$OUT/test-orders.log" 2>/dev/null \
    | sed 's/^FAILED //' | sort -u > "$OUT/.plain-names" || true
  BOTH=$(comm -12 "$OUT/.clock-names" "$OUT/.plain-names" | wc -l)
  CLOCKN=$(wc -l < "$OUT/.clock-names")
  if [ "$CLOCKN" -gt 0 ]; then
    say "  attribution: $BOTH of $CLOCKN name(s) the clock gate flagged were ALREADY"
    say "  RED at +0 in this run's own test gate, so they are NOT the calendar's."
    if [ "$BOTH" = "$CLOCKN" ]; then
      say "  EVERY flagged name is red unshifted: test-clock is red for the test"
      say "  gate's reason and carries no separate calendar finding tonight."
    else
      comm -13 "$OUT/.plain-names" "$OUT/.clock-names" | sed 's/^/  CALENDAR-ONLY /' \
        | tee -a "$VERDICT" >/dev/null
      comm -13 "$OUT/.plain-names" "$OUT/.clock-names" | sed 's/^/  CALENDAR-ONLY /'
    fi
  fi
fi

#: **THE RED LINE NAMES WHAT IS RED (brief 362 (4)).** 2026-11-02..05 were red
#: on the same two ids, which sat in the archive six times over and NOT in the
#: one line a morning reader reads. So the RED line carries the failing ids,
#: FIRST FIVE, EACH ONCE across all five gates, in first-seen gate order. Three
#: log shapes, each read where it is anchored:
#:   `FAILED <id>` / `ERROR <id>` at column 0 -- pytest's short summary, which
#:      `test-orders` prints once per order (three times);
#:   `  tests/<file>::<name>` alone on a line in `test-clock` -- the clock
#:      gate's unexpected-failure list (its declared artefacts are indented
#:      four, so they are not read as reds), printed once per offset;
#:   `_ <name> _` section headers in `test`, whose `-q -rs` prints NO
#:      `FAILED` line at all -- a bare name, which takes its `file::` form from
#:      any other gate that named it, since the key is the test's own name
#:      (after the last `::`, and after a class's `.` in a header).
#: A RED with no id in any log (a lint red, a collection crash) says so in the
#: line, rather than ending as if nothing was named.
failing_ids() {
  local g mode=${1:-text}
  for g in $GATES; do
    [ -f "$OUT/$g.log" ] || continue
    awk -v gate="$g" '
      /^(FAILED|ERROR) [^ ]/ { print $2; next }
      gate == "test-clock" && /^  tests\/[^ ]+::[^ ]+$/ { sub(/^  /, ""); print; next }
      gate == "test" && /^_+ [^ ]+ _+$/ && $2 !~ /^(ERROR|FAILURES|warnings)$/ { print $2; next }
    ' "$OUT/$g.log"
  done | awk -v mode="$mode" '
    { id = $0; key = id; sub(/^.*::/, "", key)
      #: a class arm is `Class.test_x` in a header and `Class::test_x` in a
      #: summary: the key is the name after the last `.` BEFORE any `[param]`.
      pre = key; post = ""; b = index(key, "[")
      if (b) { pre = substr(key, 1, b - 1); post = substr(key, b) }
      sub(/^.*[.]/, "", pre); key = pre post
      if (!(key in full)) { order[++n] = key; full[key] = id }
      else if (full[key] !~ /::/ && id ~ /::/) { full[key] = id } }
    END {
      if (mode == "csv") {
        #: 776: every id, comma-joined, no spaces (the NIGHTLY-VERDICT field)
        for (i = 1; i <= n; i++) { v = full[order[i]]; gsub(/[ ,]/, "_", v); printf "%s%s", (i > 1 ? "," : ""), v }
        if (n == 0) printf "-"
        exit
      }
      if (n == 0) { printf "failing: no test id in the gate logs"; exit }
      if (n <= 5) printf "failing %d distinct:", n
      else printf "failing %d distinct, first 5:", n
      for (i = 1; i <= n && i <= 5; i++) printf " %s", full[order[i]]
      if (n > 5) printf " (+%d more)", n - 5
    }'
}

if [ "$rcs" -eq 0 ]; then
  say "NIGHTLY GREEN $DATE tree $TREE sum-of-exits 0 over $ngates gates:$exits"
  verdict_line GREEN "$gcsv" "$HEADC" "$TREE" -
else
  say "NIGHTLY RED $DATE tree $TREE sum-of-exits $rcs over $ngates gates:$exits -- $(failing_ids)"
  verdict_line RED "$gcsv" "$HEADC" "$TREE" "$(failing_ids csv)"
fi
say "NIGHTLY end $(date -u +%FT%TZ)"

#: A `.venv` THE RUN CREATED is a finding even on a green: it means the guards
#: stopped guarding and the next nightly tests the wrong shape.
if [ -e "$WT/.venv" ]; then
  say "WARNING: a .venv was created UNDER THE WORKTREE during this run -- the uv"
  say "  guards did not hold and the next run's shape is not the one intended."
  rcs=$(( rcs + 1 ))
fi

exit $(( rcs == 0 ? 0 : 1 ))
}

#: ---- THE DOUBLE, INSTALLED BEFORE THE PROBE RUNS (410)
#:
#: `NIGHTLY_WORK_DOUBLE` names a file SOURCED here, which redefines `_nightly_work`
#: with the same name and signature. Only a test sets it; nothing on the box does.
#: Sourced BEFORE the probe, so a double can check that no probe result exists yet
#: and the routing it records is the routing this run took. Set-but-not-a-file is
#: refused: a test that meant to install a double and did not must not fall through
#: to the real work.
if [ -n "${NIGHTLY_WORK_DOUBLE+x}" ]; then
  [ -f "$NIGHTLY_WORK_DOUBLE" ] || {
    say "NIGHTLY ABORT: NIGHTLY_WORK_DOUBLE is set but is not a file: '$NIGHTLY_WORK_DOUBLE'"
    exit 2; }
  # shellcheck source=/dev/null
  . "$NIGHTLY_WORK_DOUBLE"
fi

_active_gates=$(_gates_probe | tr '\n' ' ' | sed 's/ *$//')
if [ -n "$_active_gates" ]; then
  say "NIGHTLY SKIPPED $DATE -- a receipt is running on this box: $_active_gates"
  verdict_line SKIPPED - - - -
  say "  A nightly and a receipt are two pytest trees on one box, which voids the"
  say "  receipt's mid-gate census (gates242c, exit 97 at 4m48s). The nightly yields;"
  say "  the receipt is the window someone is holding origin for. Nothing was run."
  #: EXIT 0 AND A NAMED VERDICT LINE: a deliberate skip is not a failure, and the
  #: verdict is read from THIS LOG, never from the unit's Result= (CLAUDE.md, task
  #: 112 C.8). "NIGHTLY SKIPPED" is the third state beside GREEN and RED, so a reader
  #: that finds neither of those is not left guessing which one it was.
  exit 0
fi

_nightly_work "$DATE" "$OUT"

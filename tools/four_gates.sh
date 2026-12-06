#!/usr/bin/env bash
# THE FOUR GATES on a still tree, one transient --user unit, WHOLE LOGS KEPT.
#
# Usage:
#   tools/four_gates.sh [grid flags] <output-dir>     take a receipt
#     grid flags (task 180): --window-minutes <T> the caller's own ceiling;
#     --engine-outage <name> (repeatable) what this window stops, which is what
#     names what this window stops; --force-window <reason> is ACCEPTED AND
#     IGNORED (189, RYAN-DECISIONS 77: the grid prints and never holds, so there
#     is nothing to force). tools/window_receipt.sh accepts NO flag for a forced
#     window: it REFUSES --force-window at exit 2, before anything is armed or
#     stopped, in its check of the forwarded grid flags (353, read in its parser;
#     the claim here until then was that it passes it); --grid-at <stamp> reads
#     the grid as of a caller-supplied instant (dry runs and tests), printed as
#     such.
#     --no-precheck <reason> (247) is the ONE override on the pre-check gate:
#     without it this script refuses at exit 98 unless `make precheck` has
#     written `.precheck/<tree-id>` for the tree it is about to certify.
#     --phase engine-free|window (421) splits a FULL receipt in two: `engine-free`
#     runs lint, test, test-overlay and test-clock-span with
#     REPLAY_GATE=0 and declares NO outage (the engine stays live); `window`
#     runs `make test-replay` alone -- the replay arms, the only gates that need
#     the engine stopped. Refused under LIGHT. With no --phase a FULL receipt is
#     its four gates in one run, exactly as before 421. (776: `test-orders` and
#     the WHOLE-TREE `test-clock` left the FULL receipt for the nightly on gx10-2,
#     `tools/nightly_receipt.sh`, 09:30Z; FULL's clock gate is the span's.) `tools/window_receipt.sh`
#     is the caller of both phases on gx10-1, and refuses to open a window
#     without a green engine-free receipt for the same tree.
#   tools/four_gates.sh --nvrm-window <since> [<until>] [<label>]  print one NVRM reading
#   tools/four_gates.sh --nvrm-self-test              drive the detector both ways
#   tools/four_gates.sh --precheck-self-test [reason] drive the pre-check gate alone
#
# <until> IS OPTIONAL AND POSITIONAL BEFORE <label>, AND IS TOLD FROM A LABEL BY SHAPE:
# an argument is an <until> only if it is `@<digits>` or starts `YYYY-MM-DD` (optionally
# followed by a space or `T` and a time). Anything else in that position is the LABEL.
# The rule is by shape and not by position because a label silently read as a bound
# would be a wrong window wearing a right one's face: the reading would be CLOSED at a
# time nobody chose and its zero would look exactly like a quiet box. Two guards beside
# the rule: with THREE arguments the second MUST be a stamp (exit 2 if it is not, since
# a caller passing three meant a bound), and the printed row carries `until=<bound>`
# only when a bound was taken -- so which reading happened is legible in the row itself
# rather than inferred from the argv.
#
# Verdicts are read from each gate's own log (`--collect` garbage-collects the unit, so
# `systemctl show` would return DEFAULTS for a run that exited 1), from anchored
# ^FAILED / ^ERROR lines -- EXCEPT test-clock, whose expected state is 5 artefacts and
# whose verdict is its own --check line.
#
# ============================================================================
# THE LAUNCH LINE ON gx10-2 (task 192 step 3). THIS IS THE WIRING, NOT A SUGGESTION.
# ============================================================================
# This script is ARMED by `tools/arm_watcher.sh`, never by a hand-rolled
# `systemd-run` and never by `nohup ... &`:
#
#   tools/arm_watcher.sh --task <NNN> --unit gates<NNN> --ceiling 5100 \
#       -- tools/four_gates.sh --window-minutes 70 ~/bench-archive/<NNN>/gates<NNN>
#
# gx10-1's wrapper is `tools/window_receipt.sh` and carries its own copy of this line; each
# box asserts its own wiring, because a test on one box that a script forwards its
# flags says nothing about the other box's wrapper (the `--force-window` finding).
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
# WHY A LAUNCHER AND NOT THESE TWO COMMANDS TYPED AGAIN. Everything it does was
# already a rule here, and the rules did not hold at the keyboard: `--collect` plus a
# relative path made gates157 exit 127 and read as "still starting"; a watcher armed
# with `> /dev/null 2>&1 &` recorded nothing (gates188, the third instance);
# `tools/box_census.sh` was ruled into every receipt on 2026-10-03 and had NO CALLER
# for ten days. The launcher makes the blinding forms unreachable rather than
# forbidden: the streams are unit properties no argument can move, the ceiling is
# `RuntimeMaxSec` rather than a loop that dies with its shell, and the terminal line
# (`DONE` / `LOST MEASUREMENT`) is written by the dying unit's own `ExecStopPost`.
#
# `tests/test_arm_watcher.py::test_FOUR_GATES_NAMES_THE_LAUNCHER_IN_ITS_OWN_HEADER`
# asserts this block still exists and still spells the tool's real flags -- a wiring
# line nothing checks is how the census rule lasted ten days as prose.
#
# ============================================================================
# IF YOUR CALLER STOPS TIER A FOR THE RUN, THE RESTART NEEDS AN OWNER THAT
# OUTLIVES THE CALLER. Read this before writing another window script.
# ============================================================================
# This file does not touch the engine; stopping it is the caller's business.
# But `test-orders`' replay arm has SIGSEGVed in a receipt's trailing position,
# and TASK 234 CORRECTS WHAT THIS NOTE USED TO SAY ABOUT WHY. It attributed the
# crash to the engine being in memory at the time, which our own record
# contradicts -- the retracted wording is quoted in results 234 rather than
# here, so the arm that pins its absence cannot match this paragraph. Results
# 130's
# flake tally says in its own words "engine residency is not the discriminator",
# from a within-receipt constant-engine pass/fail pair -- the same arm passing in
# `make test` and dying in `test-orders` twenty minutes later with `VLLM::Worker`
# at 89,217 MiB throughout. What it points at is accumulated process and driver
# state after further complete suites, not the engine being in memory.
#
# THE STOP STAYS, and the corrected reason is why it has to: if residency is not
# the discriminator then nobody has established what is, the per-execution base
# rate was never derived from the tally's own denominator, and four clean windows
# on 2026-10-19 are not a rate (gx10-1 measured 0 of 7 executions with stderr at
# the 826 B healthy baseline and DECLINED to put a p-value on it; gates227b's 4
# NVRM lines are recorded, not attributed). A relaxation of this stop would have
# been reasoned from the sentence this paragraph replaces, which is why 234
# fixed the reason in the same landing as the flag: verifying the declaration
# while leaving the wrong reason in place is worse than today.
# NV_ERR_NO_MEMORY kernel lines in its window), so a caller that wants that gate
# green stops Tier A for the whole run -- and then owns an outage.
#
# **ON 2026-10-10 THAT OUTAGE LASTED 62 HOURS.** The window script owned all of
# it in one shell: stop, gates, start, with the start in every exit path. That
# guarantees the restart against a GATES failure and guarantees NOTHING against
# the process itself being killed -- the session ended between the stop and the
# gates, and nothing was left to start the engine. `restart=unless-stopped` does
# not help: an explicit `docker stop` marks the container stopped and the policy
# honours that on purpose. The guard was downstream of the thing most likely to
# fail, which is the same fault this file's own verdict rules exist to avoid.
#
# THE SHAPE THAT WORKS, ruled by the planning session 2026-10-12:
#   * a transient --user one-shot timer that starts the engine UNCONDITIONALLY
#     at the window's ceiling (`systemd-run --user --on-active=<ceiling>min
#     --unit=<name> /usr/bin/docker start <container>`);
#   * ARMED BEFORE the `docker stop`, and the stop REFUSED if it did not arm;
#   * cancelled only on a clean finish -- if the engine is not confirmed up, the
#     timer is left armed on purpose;
#   * DRIVEN TO A FIRE ONCE before it is trusted. A transient unit's
#     `ExecMainStartTimestamp` stays EMPTY even after a successful run, so
#     `systemctl show` cannot tell you it worked: THE JOURNAL LINE IS THE RECORD.
#   * The hourly peer check-in is NOT a backstop. It fires only while that
#     terminal is open, and it was silent for the same 62 hours.
#
# AND CONFIRM THE RESTART ON THE SERVE LINE BY TIMESTAMP, NOT BY COUNT.
# `docker logs` spans every start the container has ever had, so
# `grep -c 'Application startup complete'` reads non-zero on a stale line from
# days ago: on 2026-10-12 it read 4 while the newest was 2026-10-10T04:03:10Z
# and the engine was still loading. The line must be NEWER than
# `.State.StartedAt`, and `/v1/models` 200 alone is not enough either.
#
# **WHY THIS FILE IS TRACKED** (ruled by the planning session 2026-10-06, after task
# 141): it lived in a session scratchpad, unversioned, and carried a blind field through
# three published receipts. Every `journalctl -k --since \"$W\"` in it passed LITERAL
# QUOTE CHARACTERS; journalctl answered `Failed to parse timestamp: "..."` on stderr,
# `2>/dev/null` swallowed it, and `grep -c NVRM` counted zero lines of nothing -- so
# `nvrm-prior-hour`, `nvrm-in-window` and the zero-check were all structurally 0 for a
# reason that had nothing to do with the window. Three layers each individually
# reasonable. CLAUDE.md's rule that a receipt's instruments are tracked and tested
# (`tools/box_census.sh`, 2026-10-03) is this file's rule too, and
# `tests/test_four_gates.py` drives the NVRM block positive and negative.
set -uo pipefail

#: 776: THE FULL RECEIPT'S WHOLE-RUN GATE LIST HAS ONE OWNER, THIS LINE. The gate
#: loop runs it (`test-overlay` nested after `test`), and `tools/window_receipt.sh`
#: asks for it (`--full-gate-list`) to check the engine-free receipt before it opens
#: a window -- until 776's first window it kept its own copy, still naming
#: `test-orders` and `test-clock`, and refused a green engine-free phase at exit 99.
FULL_GATES="lint test test-clock-span"
#: **THE REPO ROOT IS DERIVED FROM THIS FILE, NEVER TYPED.** It lives at
#: `<repo>/tools/`, so it can say where it is. `check_live.py:25` hardcodes one box's
#: spelling of the path and had therefore NEVER RUN on the other box, dying at a
#: FileNotFoundError before a fixture was built (CLAUDE.md, 2026-10-03) -- and the two
#: boxes do not spell this path the same way. Now that this file is tracked, both of
#: them can run it, which is the whole point of tracking it. Asserted, not assumed: a
#: root that is never checked is a root that is wrong somewhere.
#: **AND THE ROOT IS CONFIRMED BY GIT, not by two filenames.** Until 2026-10-13 this
#: asserted only that `pyproject.toml` and `Makefile` existed, so ANY directory holding
#: those two names passed as a repo root. gx10-1 found the mirror of this in
#: `tools/push_gate.sh`, which tested `-d "$REPO/.git"` and therefore exited 2 in a
#: WORKTREE, where `.git` is a FILE -- the one kind of tree a union receipt is ever
#: taken in. Same lesson from both ends: a root is a thing git can NAME, not a thing a
#: filename resembles. `--show-toplevel` is COMPARED against the derived root, because
#: inside a real repository every subdirectory answers `rev-parse` and only one of them
#: is the root; the comparison refuses a stray `.git` and a subdirectory alike, and a
#: worktree passes because git names its toplevel like any other.
#: **A DIRTY TREE IS NAMED, NOT COUNTED** (task 204). `dirty-lines-before 1`
#: says the tree is dirty and not WHICH FILE, which is what cost gx10-1 the
#: hand-moving in gates191d: the one line was `bench/08/live/<stamp>/`, written
#: by the receipt's own test gate, and finding that out meant running `git
#: status` by hand afterwards. The count stays -- it is what `receipt_mode.py`
#: refuses on, and a reader comparing before with after wants the number -- and
#: the paths go beside it.
#:
#: BOUNDED AT TEN, because a receipt is a published record and a tree with
#: three hundred dirty files would put three hundred paths in it; the count is
#: already there, so the list is a pointer and not an inventory. PATHS ONLY,
#: never `git status --porcelain -z` content or a diff: the tree can hold his
#: words (a results file quoting a turn), and this file is read by both boxes.
dirty_lines() {
  local when="$1" n lines
  lines=$(git status --porcelain)
  n=$(printf '%s' "$lines" | grep -c . || true)
  echo "dirty-lines-$when $n"
  if [ "$n" -gt 0 ]; then
    printf '%s\n' "$lines" | head -10 | sed 's/^/  dirty: /'
    if [ "$n" -gt 10 ]; then
      echo "  dirty: ... and $((n - 10)) more (paths only, bounded at ten)"
    fi
  fi
}

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=$(cd -- "$HERE/.." && pwd -P)
GIT_ROOT=$(cd -- "$REPO" && git rev-parse --show-toplevel 2>/dev/null) || GIT_ROOT=""
test -n "$GIT_ROOT" || { echo "not a git repo: $REPO"; exit 2; }
GIT_ROOT=$(cd -- "$GIT_ROOT" && pwd -P)
test "$GIT_ROOT" = "$REPO" || {
  echo "not a git repo root: $REPO (git names $GIT_ROOT)"; exit 2; }
test -f "$REPO/pyproject.toml" || { echo "not a repo root: $REPO"; exit 2; }
test -f "$REPO/Makefile" || { echo "no Makefile at: $REPO"; exit 2; }
cd "$REPO" || exit 2

#: THE BOOT'S START IN EPOCH SECONDS. `/proc/stat`'s `btime` is already epoch, so no
#: timezone can be misapplied to it -- `date -u -d "$(uptime -s)"` reads this box's
#: LOCAL 10:33:52 as UTC and lands seven hours before the boot (the `date -d "+1
#: minute"` family).
boot_epoch() { awk '/^btime /{print $2}' /proc/stat; }

#: NVRM lines in one window, and THE WINDOW'S OWN KERNEL-LINE TOTAL beside the count.
#: The pair is the whole instrument: a zero with a non-zero total is a quiet window, a
#: zero with a zero total is a window with nothing in it, and only one of those is a
#: reading. `--since` is passed with ORDINARY quoting; the literal-quote form is the
#: bug this file was tracked for.
#: **AND `-q -o cat`, BECAUSE WITHOUT THEM AN EMPTY WINDOW COUNTS AS ONE LINE.**
#: `journalctl` prints `-- No entries --` for a window with nothing in it, so a bare
#: `wc -l` reads 1 and the denominator can NEVER read 0 -- which is the exact
#: discrimination this line exists to provide. A SECOND blind field in the same
#: instrument, found by driving it against a window in 2030: the first fault made the
#: COUNT always 0, and this one made the DENOMINATOR never 0, so the self-check could
#: not have failed either. `-q` drops the header and `-o cat` the per-line prefixes;
#: measured on this box, an empty window reads 0 lines and the boot reads 2,678, with
#: the NVRM count 73 under both forms.
#:
#: **AND AN OPTIONAL END BOUND, BECAUSE A GATE TEST'S WINDOW IS CHOSEN FROM THE RECORD'S
#: CONTENT AND NEVER ANCHORED TO `now` AFTER THE LAST EVENT.** With `--since` alone the
#: only quiet window this file could name was "after the last NVRM line", whose end is
#: the present moment -- so on the box that RUNS the engine, where an engine start drags
#: the last NVRM line into the present, the window holds nothing at all and the
#: `kernel-lines > 0` control is unsatisfiable by construction. That is a fact about the
#: box, not about the bound, and a test cannot be made to pass by loosening the one
#: control that tells a quiet box from a broken bound. With an END the caller can name a
#: span the journal itself already closed -- the longest NVRM-free stretch of this boot
#: that holds other kernel lines -- which is deterministic given the boot's journal and
#: cannot be emptied by the box going quiet afterwards (brief 168; gx10-1 red
#: 2026-10-14 with 0 kernel lines in the 27 minutes after its last NVRM line).
#:
#: Measured here when it was written: `--until` is INCLUSIVE of its own second, so the
#: caller's arithmetic must land strictly inside the span. `--since @1791835938 --until
#: @1791932574` reads nvrm=0 over 132 kernel lines and the same window one second wider
#: (`--until @1791932575`) reads nvrm=5, which is the bound being driven both ways.
_is_stamp() {
  #: A BOUND LOOKS LIKE A TIME. `@<digits>` is the epoch form every caller here uses
  #: (epoch seconds cannot be misread as a local time, the `uptime -s` trap), and
  #: `YYYY-MM-DD[ T...]` is journalctl's own. Every label this file passes
  #: (`since-boot`, `nvrm-prior-hour`, `in-window`, `empty`, ...) matches neither.
  case "$1" in
    @*[!0-9]*) return 1 ;;
    @[0-9]*) return 0 ;;
    [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) return 0 ;;
    [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9][\ T]*) return 0 ;;
  esac
  return 1
}

nvrm_window() {
  local since="$1" wuntil="" label="window" count lines
  shift
  if [ "$#" -ge 2 ]; then
    #: THREE ARGUMENTS MEAN THE CALLER MEANT A BOUND, so a non-stamp here is a refusal
    #: and never a silently relabelled reading.
    if ! _is_stamp "$1"; then
      echo "usage: --nvrm-window <since> [<until>] [label]; <until> must be @<epoch> or YYYY-MM-DD[ T...] -- got '$1'"
      return 2
    fi
    wuntil="$1"; label="$2"
  elif [ "$#" -eq 1 ]; then
    if _is_stamp "$1"; then wuntil="$1"; else label="$1"; fi
  fi
  local -a bound=( --since "$since" )
  [ -n "$wuntil" ] && bound+=( --until "$wuntil" )
  count=$(journalctl -k -q -o cat "${bound[@]}" 2>/dev/null | grep -c NVRM)
  lines=$(journalctl -k -q -o cat "${bound[@]}" 2>/dev/null | wc -l)
  echo "$label nvrm=$count kernel-lines=$lines since=$since${wuntil:+ until=$wuntil}"
}

#: DRIVE THE DETECTOR BOTH WAYS. Exits 0 only if the mechanism is live AND agrees with
#: the unbounded boot-scoped count on a window that must contain every line.
nvrm_self_test() {
  local bt unbounded bounded lines_since_boot
  bt=$(boot_epoch)
  unbounded=$(journalctl -k -q -o cat 2>/dev/null | grep -c NVRM)
  bounded=$(journalctl -k -q -o cat --since "@$bt" 2>/dev/null | grep -c NVRM)
  lines_since_boot=$(journalctl -k -q -o cat --since "@$bt" 2>/dev/null | wc -l)
  echo "boot-epoch $bt ($(date -u -d "@$bt" +%FT%TZ))"
  echo "since-mechanism-check kernel-lines=$lines_since_boot"
  echo "nvrm unbounded=$unbounded bounded-since-boot=$bounded"
  if [ "$lines_since_boot" -eq 0 ]; then
    echo "FAIL: the --since mechanism returns nothing over the whole boot"; return 3
  fi
  if [ "$unbounded" != "$bounded" ]; then
    echo "FAIL: the bound truncates ($unbounded unbounded against $bounded)"; return 4
  fi
  echo "OK: the bound is live and agrees with the unbounded count"
  return 0
}

#: ======================================================================= THE CENSUS
#: **CLAUDE.md's RULE OF 2026-10-03 -- A CENSUS OF ZERO OTHER PYTEST TREES BEFORE EVERY
#: GATE -- WAS IMPLEMENTED BY NOTHING UNTIL THIS BLOCK** (brief 161; gx10-2 found it,
#: gx10-1 confirmed). `tools/box_census.sh` was tracked and tested that same day and the
#: CALL was never written: 33 references to it over 9,579 tracked files, of which exactly
#: ONE executes it (`tests/test_box_census.py`, through `--stdin`) and the rest are prose,
#: usage text and this file's own line 61 citing the rule it did not implement. A tested
#: instrument with no subject -- the `Gate.decide`-has-no-production-caller shape inside
#: the thing both boxes gate with.
#:
#: IT HAD CALLERS AND THE TRACKING LOST THEM. The per-task receipt scripts under
#: `~/bench-archive/` each called it (`receipt-template.sh:32`, `union-20261003:32`,
#: `checklive-20261003:39`, `confirm-20261004:29`, `budget-20261006:57` -- all
#: `CENSUS=${CENSUS:-$WT/tools/box_census.sh}` plus a `CENSUS BEFORE make <gate>` step).
#: When the receipt became THIS tracked file on 2026-10-06 the census step was not
#: carried over, so every receipt since has rested on none, and a receipt voided by an
#: overlap was indistinguishable from a green one.
#:
#: THE MATCHER IS THE CENSUS'S; THE OWN-TREE EXCLUSION IS THE CALLER'S. `box_census.sh`
#: cannot know whose receipt is running: it matches every pytest tree on the box and
#: exits 0 whatever it found, because the COUNT is its reading and an exit code there
#: would be mistaken for a gate's verdict (its own header says so). This caller is the
#: only thing that knows its own cgroup, so it is the one that subtracts its own gates'
#: pytest from the reading -- the same division of labour as the engine restart, which
#: this file leaves to its caller.
#:
#: **THE FILTER IS THE CGROUP AND NEVER A PID OR A PATTERN.** A kill and an overlap are
#: both cgroup questions (CLAUDE.md, 2026-10-02: a receipt "killed" three generations
#: deep had a fourth still running, and the check after any kill is the cgroup). Anything
#: in this receipt's cgroup IS this receipt -- its own `make test` pytest, and the
#: harness's outer pytest when `tests/test_four_gates.py` drives this path -- and
#: anything outside it is another session's. An UNREADABLE cgroup counts as FOREIGN: a
#: process that cannot be attributed is not ours, and a void costs a re-run where a false
#: green costs every receipt's meaning. The live perception unit needs no exclusion here
#: because the matcher already excludes it BY SHAPE: measured 2026-10-13 on this box, its
#: MainPID argv is `uv run --with ... perception-tick` and its child's is
#: `.../python .../perception-tick`, neither carrying `--replay`, and the census read 0
#: with the unit live.
#:
#: **THE FILTER IS ONLY AS GOOD AS THIS RECEIPT HAVING ITS OWN CGROUP, which is why
#: `tools/window_receipt.sh`'s header already says to run itself under `systemd-run --user`.**
#: Run bare from a terminal, this script's cgroup is the terminal's vte-spawn scope, and
#: an AGENT's pytest in that same scope would read as own-cgroup and be missed -- which
#: is exactly the 2026-10-02 crossing (an agent's short `tests/rules/` runs overlapping a
#: receipt's replay child), and the reason that receipt had to be stopped through its
#: UNIT, the cgroup taking the whole tree. The detachment rule and this filter are the
#: same rule from two ends: a receipt that is not in a cgroup of its own cannot tell its
#: own pytest from anybody else's, and `cgroup` is printed on the receipt's own face
#: (the `cgroup $(cat /proc/self/cgroup)` row below the NVRM block) so a reader can
#: see which it was.
#:
#: **AND IT PRINTS THREE DENOMINATORS, because a bare zero is the fault this whole file
#: exists to avoid.** `matched` is what the tracked matcher found at all, `own-cgroup` how
#: many of those were this receipt's, `ps-lines` that the process table was read at all.
#: So `foreign=0 matched=0 ps-lines=0` is a BROKEN instrument, `foreign=0 matched=2
#: own-cgroup=2` is this function running inside the harness's own pytest, and
#: `foreign=0 matched=0 ps-lines=615` is a quiet box. No state of the box leaves this
#: reading silently zero without saying which zero it is.
#:
#: ----------------------------------- THE SHARED-INFRASTRUCTURE PRE-FLIGHT (246 step 1)
#:
#: **THE BOX MORE CAREFUL ABOUT THE ROBOT'S CODE IS THE ONE WHOSE GATE CONFIGURATION
#: GOES STALE.** `THE PULL IS THE PUBLISH` holds a live checkout at its last receipted
#: commit, so on 2026-10-22 three of the five paths then in `SHARED_INFRA` were behind
#: origin in gx10-1's live tree -- `four_gates.sh` itself 79 lines behind and missing
#: 234's `OUTAGE_SEEN` refusal. A stale copy reaches tests the receipt does not name,
#: which is the FULL rule's own justification pointed the other direction in time.
#:
#: **THE LIST IS IMPORTED, NEVER RE-SPELLED.** `SHARED_INFRA` grew a sixth entry in 274
#: (`tools/window_receipt.sh`) and the brief for this step still named five. A check
#: written from the brief would have shipped a staleness gate that silently skipped the
#: wrapper -- a pre-flight with a hole exactly where the newest entry is.
#:
#: **AND THE ENTRIES ARE PREFIXES, NOT PATHS**, as `receipt_mode.py` says in its own
#: comment: `tools/pytest_clock_shift` is not a file on disk at all, it is a prefix that
#: matches `tools/pytest_clock_shift.py`. A check that stat'ed each entry would call the
#: real file missing and skip it, and skipping is the silent half of this failure. So
#: each entry is expanded through `git ls-files`, which is also what the lint gates read.
infra_preflight() {
  local allow_reason="$1"
  local py; py=$(command -v python3) || {
    echo "  infra REFUSED: no python3 to read SHARED_INFRA with"; return 94; }
  local -a prefixes=()
  #: `-B` SO THE PRE-FLIGHT DOES NOT DIRTY THE TREE IT IS CHECKING. Importing
  #: `receipt_mode` writes `tools/__pycache__/`, which `git status --porcelain` then
  #: reports -- the receipt's own `dirty-lines-before` went from 1 to 2 and named the
  #: directory this check created. A receipt that modifies the tree it certifies is
  #: the fault `test_A_RECEIPT_LEAVES_THE_TREE_IT_CERTIFIES_EXACTLY_AS_IT_FOUND_IT`
  #: exists for, and the instrument must not be the thing that trips it. `-I` as well:
  #: an inherited PYTHONPATH could resolve `receipt_mode` from another tree entirely.
  mapfile -t prefixes < <("$py" -B -I - "$REPO" <<'PYINFRA'
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(sys.argv[1]) / "tools"))
import receipt_mode
for entry in receipt_mode.SHARED_INFRA:
    print(entry)
PYINFRA
  )
  #: AN EMPTY LIST IS A REFUSAL, NOT A PASS. If the import broke, every path would
  #: silently agree with origin and this gate would print CLEAR over nothing.
  if [ "${#prefixes[@]}" -eq 0 ]; then
    echo "  infra REFUSED: SHARED_INFRA came back EMPTY -- the import failed, and an"
    echo "  empty list would make this check pass over nothing"
    return 94
  fi
  #: ---- NO ORIGIN AT ALL IS A DIFFERENT STATE FROM A FETCH THAT FAILED.
  #: The clause-whose-subject-is-absent family again (task 252, the docker three
  #: states). A repo with NO `origin` remote is not a tree anybody can push, so
  #: "behind origin" is not a question about it and there is nothing to withhold;
  #: a repo that HAS an origin and could not be reached is an applicable question
  #: with an UNREADABLE answer, and that refuses. One sentence over both would be
  #: the `UNREADABLE (no docker, or no such container)` fault one file along.
  if ! git -C "$REPO" remote get-url origin >/dev/null 2>&1; then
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
  if ! git -C "$REPO" fetch origin --quiet 2>/dev/null; then
    if ! git -C "$REPO" rev-parse --verify -q origin/main >/dev/null 2>&1; then
      echo "  infra REFUSED: the fetch failed AND this checkout holds no origin/main"
      echo "  ref, so there is no baseline of any age to compare differs from origin against."
      echo "  Nothing was compared; nothing is claimed."
      return 94
    fi
    base_stale=" -- AGAINST A STALE BASELINE, see the FETCH FAILED line above"
    echo "  infra FETCH FAILED: comparing against the last-known origin/main" \
         "$(git -C "$REPO" rev-parse --short origin/main 2>/dev/null)," \
         "committed $(git -C "$REPO" log -1 --format=%cI origin/main 2>/dev/null)."
    echo "  A BEHIND below is still a real BEHIND; a CLEAR means 'not behind THAT"
    echo "  commit', and not 'not behind origin as it stands right now'."
  fi
  #: ---- BEHIND AND AHEAD ARE OPPOSITE STATES AND ONLY ONE IS THE FAULT (246 step 1,
  #: amended by the planning session 2026-10-25 after this box objected). The measured
  #: fault is a tree BEHIND origin: gx10-1's live `four_gates.sh` 79 lines back, missing
  #: 234's `OUTAGE_SEEN` refusal. A span that CHANGES shared infrastructure differs from
  #: origin by definition -- 246 itself does -- and refusing that would make the override
  #: routine, which is how an override stops being read. So the discriminator is whether
  #: origin/main is an ANCESTOR of HEAD: if it is, a difference is this span's own work
  #: and prints AHEAD; if it is not, the tree is behind or divergent and that refuses.
  local ahead_ok=0
  git -C "$REPO" merge-base --is-ancestor origin/main HEAD 2>/dev/null && ahead_ok=1
  if [ "$ahead_ok" -eq 1 ]; then
    echo "  infra base: origin/main IS an ancestor of HEAD -- a difference below is this span's"
  else
    echo "  infra base: origin/main is NOT an ancestor of HEAD -- this tree is behind or"
    echo "  divergent, so any difference below is STALENESS and refuses"
  fi
  local pre f live orig n=0 stale=0
  local -a files=()
  for pre in "${prefixes[@]}"; do
    mapfile -t files < <(git -C "$REPO" ls-files -- "${pre}*")
    if [ "${#files[@]}" -eq 0 ]; then
      echo "  infra NO FILE MATCHES PREFIX $pre -- SHARED_INFRA names something this tree"
      echo "       does not track, so the classifier is guarding a path that cannot exist"
      stale=$((stale + 1)); continue
    fi
    for f in "${files[@]}"; do
      n=$((n + 1))
      live=$(sha256sum < "$REPO/$f" | cut -d' ' -f1)
      if git -C "$REPO" rev-parse --verify -q "origin/main:$f" >/dev/null; then
        orig=$(git -C "$REPO" cat-file blob "origin/main:$f" | sha256sum | cut -d' ' -f1)
      else
        orig="ABSENT-AT-ORIGIN"
      fi
      if [ "$live" = "$orig" ]; then
        echo "  infra same   $f  ${live:0:16}"
      elif [ "$ahead_ok" -eq 1 ]; then
        echo "  infra AHEAD  $f  tree ${live:0:16}  origin ${orig:0:16} -- this span changes it"
      else
        echo "  infra BEHIND $f  tree ${live:0:16}  origin ${orig:0:16}"
        stale=$((stale + 1))
      fi
    done
  done
  if [ "$stale" -eq 0 ]; then
    echo "  infra CLEAR: $n file(s) over ${#prefixes[@]} prefix(es) checked; none is behind origin/main$base_stale"
    return 0
  fi
  if [ -n "$allow_reason" ]; then
    #: THE OVERRIDE IS EXPLICIT AND LOGGED, on the `--cross-hold` shape: an override
    #: with no reason is a silent override, and the value of the flag is the record.
    echo "  infra OVERRIDDEN: $stale of $n are behind origin, allowed by --allow-stale-infra"
    echo "  infra override reason: $allow_reason"
    return 0
  fi
  echo "  infra REFUSED (exit 94): $stale of $n shared-infrastructure file(s) are BEHIND"
  echo "  origin/main. This receipt would certify a tree whose own gate configuration is"
  echo "  not the published one. Pull, or pass --allow-stale-infra '<reason>'."
  return 94
}

#: ============================================================ BRIEF 247
#: **A RECEIPT IS NOT ARMED ON A TREE NOBODY PRE-CHECKED.**
#:
#: CLAUDE.md has carried "a pre-check runs EVERY gate the receipt runs" since
#: gates207 and NOTHING ENFORCED IT. gates246's first receipt spent a whole FULL
#: window -- about eighty minutes, Tier A down -- to report 40 failures in two
#: files its span did not name (34 in `tests/test_window_receipt.py`, 6 in
#: `tests/test_nightly_receipt.py`), because the span changed those two TOOLS and
#: not their tests. gates207, gates242, gates176 were each re-run on a red a
#: short run would have caught; gates183 three times.
#:
#: `tools/precheck.sh` (`make precheck`) runs `make lint` and one pytest over the
#: span's own test files and, ON GREEN ONLY, writes `.precheck/<tree-id>`. This
#: reads that marker for the tree it is about to certify.
#:
#: **KEYED ON THE TREE, NOT ON HEAD.** A message amend churns the commit hash and
#: changes nothing that was tested, and the tree is what the gates certify --
#: which is why this file prints `TREE` beside `HEAD` at all (CLAUDE.md,
#: 2026-10-03).
#:
#: **FOUR STATES AND NOT TWO, because "clean", "unreadable" and "not asked" are
#: not one answer** (the shape under all five of gates246's faults: a reading
#: taken without establishing that its subject was observable):
#:
#:   CERTIFIED     a marker for THIS tree exists and its own first line agrees.
#:   NOT CERTIFIED the directory is READABLE and holds no marker for this tree.
#:                 The count of markers it DOES hold is printed, because "no
#:                 marker at all" and "markers for three other trees" are
#:                 different stories and only the second means "you pre-checked,
#:                 then committed again".
#:   UNREADABLE    the tree id, the directory or the marker could not be READ.
#:                 Not an absence. Refuses on its own line with its own sentence.
#:   MISMATCH      a marker exists at this tree's name and its contents name
#:                 ANOTHER tree -- a file copied between trees. Caught by its
#:                 contents and not only by its name, because a name is a claim
#:                 and the first line is the evidence.
#:
#: Every one of them that is not CERTIFIED refuses at **exit 98** unless
#: `--no-precheck '<reason>'` was given, which is LOGGED with its reason exactly
#: as `--allow-stale-infra` and `--cross-hold` are: an override with no reason is
#: a silent override, and the value of the flag is the record.
precheck_gate() {
  local override="$1"
  local state detail tree marker dir nmark first
  tree=$(git -C "$REPO" rev-parse "HEAD^{tree}" 2>/dev/null)
  dir="$REPO/.precheck"
  if [ -z "$tree" ]; then
    state=UNREADABLE
    detail="git rev-parse HEAD^{tree} gave nothing in $REPO, so there is no tree id to ask about. An unreadable id is not an absent marker."
  elif [ ! -e "$dir" ]; then
    state="NOT CERTIFIED"
    detail="$dir does not exist: \`make precheck\` has never run green in this tree. 0 marker(s)."
  elif [ ! -d "$dir" ] || [ ! -r "$dir" ] || [ ! -x "$dir" ]; then
    state=UNREADABLE
    detail="$dir exists and cannot be listed ($(ls -ld -- "$dir" 2>&1 | head -1)). Nothing was read; nothing is claimed."
  else
    #: THE DENOMINATOR BEFORE THE VERDICT. `find -maxdepth 1 -type f` and not
    #: `ls | wc -l`: a count read through a pipe whose first command died is the
    #: pipe's to lose, and this count is the evidence for the sentence beside it.
    nmark=$(find "$dir" -maxdepth 1 -type f -printf 'x\n' 2>/dev/null | grep -c .)
    marker="$dir/$tree"
    if [ ! -e "$marker" ]; then
      state="NOT CERTIFIED"
      detail="no $marker. The directory holds $nmark marker(s) for OTHER trees -- so the pre-check has run here, and not on this commit."
    elif [ ! -r "$marker" ]; then
      state=UNREADABLE
      detail="$marker exists and cannot be read ($(ls -l -- "$marker" 2>&1 | head -1))."
    else
      first=$(head -1 "$marker" 2>/dev/null)
      if [ "$first" != "tree $tree" ]; then
        state=MISMATCH
        detail="$marker's first line is '${first:-<empty>}' and not 'tree $tree' -- a marker copied from another tree, or a truncated write."
      else
        state=CERTIFIED
        detail="$marker"
      fi
    fi
  fi
  if [ "$state" = CERTIFIED ]; then
    echo "  precheck CERTIFIED tree $tree -- $detail"
    sed -n '2,8p' "$marker" 2>/dev/null | sed 's/^/  precheck marker /'
    return 0
  fi
  if [ -n "$override" ]; then
    echo "  precheck OVERRIDDEN: the state was $state and --no-precheck was given"
    echo "  precheck state: $detail"
    echo "  precheck override reason: $override"
    return 0
  fi
  echo "  precheck REFUSED (exit 98): $state"
  echo "  precheck state: $detail"
  echo "  This receipt would spend its whole window on a tree nobody linted or ran THE"
  echo "  SPAN'S OWN TESTS against. gates246 paid about eighty minutes for exactly that"
  echo "  and came back with 40 failures in two files its span did not name."
  #: **AND WHAT A CERTIFICATION IS, SAID HERE** (340). The refusal above is the
  #: one place a reader meets the word "certifies", and 338's receipt went red
  #: thirteen minutes after a green pre-check because that word was read as "the
  #: suite passes". It is not: a certified tree is one whose lint and whose
  #: SPAN'S test files are green -- N of M, both numbers in the marker lines this
  #: function echoes on the certified path -- and the suite below is the only
  #: thing that speaks for all M.
  echo "  AND NOTE WHAT IT WOULD CERTIFY: \`make precheck\` runs \`make lint\` and the"
  echo "  SPAN'S own test files (N of M, both printed in its verdict and in the marker),"
  echo "  never the suite. A certified tree is not a tree whose tests pass; the gates"
  echo "  below are what says that."
  echo "  DO THIS INSTEAD: run \`make precheck\` in $REPO, or pass --no-precheck '<reason>'."
  return 98
}

#: 647: A RED GATE THAT DIED ON THE NETWORK IS LABELLED NETWORK, read from the
#: gate's OWN log by `tools/network_failure.py` (per failing test, so one dns line
#: in a long log cannot relabel a real red beside it; `test-clock` by the clock
#: check's own verdict). Called after every `GATE <g> exit N` line; prints only on
#: a NETWORK reading and counts it. The gate stays red: no retry, no mirror.
network_mark() {
  local g=$1 rc=$2 log=$3 reading
  [ "$rc" -eq 0 ] && return 0
  red_gates=$(( red_gates + 1 ))
  if [ "$g" = test-clock ] || [ "$g" = test-clock-span ]; then
    reading=$(python3 -B "$HERE/network_failure.py" --clock "$log" 2>&1) || return 0
  else
    reading=$(python3 -B "$HERE/network_failure.py" "$log" 2>&1) || return 0
  fi
  net_count=$(( net_count + 1 ))
  net_gates="$net_gates $g"
  echo "  NETWORK $g: ${reading#network: NETWORK -- } -- NOT a test failure and NOT a calendar finding; the gate is still red"
}

#: EXIT CODES OF THIS SCRIPT: 0 green, 1 a red gate, 95 a GRID REFUSAL (task 180: a
#: scheduled model call falls inside the window the caller declared an outage for; a
#: refusal is neither a red nor a void -- no gate ran at all), 97 a census VOID (including a census
#: that could not be RUN -- an unrunnable instrument voids the measurement exactly as an
#: overlap does). 94 a SHARED-INFRASTRUCTURE REFUSAL (246 step 1: a path in
#: `receipt_mode.SHARED_INFRA` differs from `origin/main`, so this receipt would
#: certify a tree whose own gate configuration is not the published one -- also
#: neither a red nor a void, because no gate ran). 98 a PRE-CHECK REFUSAL (247:
#: no `.precheck/<tree-id>` for the tree being certified, or one that cannot be
#: read, or one naming another tree -- again neither a red nor a void, because
#: no gate ran). 96 is the caller's stale-pin refusal and is never emitted here (it has
#: no occurrence in this file; `~/bench-archive/receipt-template.sh:94` is where it
#: lives). **A VOID IS NOT A RED**: it says the measurement is void, not that the code
#: failed, which is why it is its own code and why `$rcs` is not involved.
#: 88 a uv-CACHE REFUSAL (647: `make uv-cache-check`, before gate 1, found the cache
#: missing a piece the offline stages need -- the body wheel's `hatchling`, or the
#: overlay's cv2; the line names it and the `make uv-cache-fill` command; no gate
#: ran). 87 NETWORK (647: every red gate died on name resolution or an unreachable
#: index, read from its own log; non-zero and not publishable, but not the change's
#: red -- one gate red on its own account makes it 1).
census() {
  local when="$1" gate="$2" tool="$REPO/tools/box_census.sh"
  local mine cg mev _line _match_ev pid ppid etimes a0 a1 a2 rest pslines
  local matched=0 own=0 foreign=0 unreadable=0 foreign_live=0
  local -a bad=() ownrows=() pairs=()
  if [ ! -x "$tool" ]; then
    echo "VOID: the tracked census is not executable at $tool (census $when $gate)"
    return 1
  fi
  mine=$(tr '\n' ' ' < /proc/self/cgroup)
  pslines=$(ps -eo pid= 2>/dev/null | wc -l)
  #: A PROCESS SUBSTITUTION, not a pipe: a `while` on the right of a pipe runs in a
  #: subshell and every counter below would be discarded at the `done`.
  #: ---- THE EVIDENCE FIELD IS OPTIONAL ON THE WIRE (246 step 4).
  #: `--with-match` is opt-in precisely so the census's row shape stays compatible;
  #: a reader that REQUIRED the new field would have thrown that away, and it was
  #: measured: 27 arms whose census doubles emit the old shape failed at exit 97,
  #: because a missing leading field shifts `pid` into `mev` and every `/proc/$pid`
  #: read then misses. So the field is detected, not assumed -- and its ABSENCE is
  #: printed as UNREAD rather than left as a blank, because a row that silently
  #: dropped its evidence reads exactly like a row that never had any.
  while IFS= read -r _line; do
    mev=""
    case "${_line%% *}" in
      [0-9]*:*) mev="${_line%% *}"; _line="${_line#* }" ;;
    esac
    read -r pid ppid etimes a0 a1 a2 rest <<<"$_line"
    [ -n "${pid:-}" ] || continue
    matched=$((matched + 1))
    cg=$(tr '\n' ' ' < "/proc/$pid/cgroup" 2>/dev/null)
    if [ -n "$cg" ] && [ "$cg" = "$mine" ]; then
      own=$((own + 1))
      #: THE OWN ROWS ARE KEPT, and only the mid-gate census prints them: they are this
      #: receipt's own processes and they are the POSITIVE CONTROL's evidence -- the
      #: three tokens say WHICH form the matcher found, so `own-cgroup=2` can be read
      #: against the shape it counted instead of being a number to trust.
      #: THE MATCHED TOKEN AND ITS INDEX, BESIDE THE THREE (246 step 4). `argv[0..2]`
      #: alone cannot be checked when the `-m` scan matched at argv[5]: the row printed
      #: the shape without the evidence for it. The repair is the token and its index,
      #: NOT a wider window -- whole command lines in a published receipt are what the
      #: three-field truncation exists to prevent in the first place.
      if [ -n "$mev" ]; then
        _match_ev="matched=argv[${mev%%:*}]=${mev#*:}"
      else
        _match_ev="matched=UNREAD (the census sent no evidence field)"
      fi
      ownrows+=("  MIDGATE-OWN pid=$pid ppid=$ppid etimes=$etimes argv[0..2]=$a0 $a1 $a2 $_match_ev")
      continue
    fi
    foreign=$((foreign + 1))
    #: **AN EMPTY CGROUP READ IS ITS OWN BUCKET, AND IT IS THE DISCRIMINATOR** (task 162
    #: item 2). A candidate that EXITS between the census tool listing it and the `tr`
    #: above reads back empty -- not as a competing tree. Between gates that is rare and
    #: `foreign` absorbing it is harmless, which is why the brackets below are unchanged;
    #: DURING a gate, inside a running pytest, process churn is the normal condition, so
    #: the mid-gate census must not void on it. Counted here, printed on every reading,
    #: and never voiding on its own. `foreign_live` is the READABLE non-matching half --
    #: a process that is there, attributable, and not ours.
    if [ -z "$cg" ]; then
      unreadable=$((unreadable + 1))
    else
      foreign_live=$((foreign_live + 1))
      #: pid AND the cgroup string, because the mid-gate void is confirmed across two
      #: readings and a pid alone can be reused between them.
      pairs+=("$pid|$cg")
    fi
    #: argv[0..2] AND NO MORE. The census's lines carry the whole command line and a
    #: receipt is a published record; three tokens name the shape without copying
    #: anyone's paths or arguments into it (brief 161's bound).
    bad+=("  CENSUS-PROC pid=$pid ppid=$ppid etimes=$etimes cgroup=${cg:-UNREADABLE} argv[0..2]=$a0 $a1 $a2")
    #: **`CENSUS_WHEN` IS FOR A TEST STUB AND CHANGES NOTHING ABOUT THE REAL MATCHER.**
    #: `tools/box_census.sh` reads argv and `/proc` and NOTHING FROM ITS ENVIRONMENT
    #: (asserted over its source in `tests/test_four_gates.py`), so this cannot alter
    #: what the tracked census finds. It exists so a planted stub can answer the
    #: mid-gate reading differently from the bracket readings, which is what makes the
    #: churn and foreign-confirmation arms deterministic instead of races against the
    #: sampler. It is NOT a knob: no path through this file consults it.
  #: `--with-match` (246 step 4) PREPENDS `<argv-index>:<token>`, so the row below can
  #: name the token that matched instead of three fields that may not contain it. The
  #: flag is opt-in in `box_census.sh` precisely so the other thirteen consumers of that
  #: tool keep the row shape they parse today.
  done < <(CENSUS_WHEN="$when" "$tool" --with-match)
  echo "census $when $gate: foreign=$foreign matched=$matched own-cgroup=$own ps-lines=$pslines unreadable=$unreadable"
  #: PUBLISHED TO THE CALLER, because the mid-gate sampler's verdict is an ASSERTION on
  #: these counts and not a reading of this function's exit status. `unreadable` is
  #: printed even at zero: otherwise "no churn" and "the bucket is not wired" are the
  #: same blank, which is the fault family this whole item is about.
  CENSUS_MATCHED=$matched; CENSUS_OWN=$own; CENSUS_FOREIGN=$foreign
  CENSUS_UNREADABLE=$unreadable; CENSUS_FOREIGN_LIVE=$foreign_live
  CENSUS_FOREIGN_PAIRS=("${pairs[@]}"); CENSUS_FOREIGN_ROWS=("${bad[@]}")
  CENSUS_OWN_ROWS=("${ownrows[@]}")
  #: THE MID-GATE READING HAS NO VERDICT OF ITS OWN HERE: one sample cannot distinguish
  #: a competing tree from a pid reused between two reads, so `midgate_sample` decides
  #: over two readings. This function's job at `during` is the counts.
  [ "$when" = during ] && return 0
  [ "$foreign" -eq 0 ] && return 0
  if [ "$when" = before ]; then
    echo "VOID: census found $foreign other pytest trees before $gate"
    printf '%s\n' "${bad[@]}"
    echo "RECEIPT void $(date -u +%FT%TZ) exit 97 (census before $gate; no gate ran after it)"
    return 1
  fi
  #: THE END-OF-GATE READING IS RECORDED AND DOES NOT VOID (brief 161 step 2). It makes
  #: the census a WINDOW rather than a point sample: the gate just run was bracketed by
  #: two readings. For every gate but the last, this instant and the next gate's own
  #: pre-gate census are the same instant, and that one enforces. THE RESIDUE IS REAL AND
  #: NOT CLOSED HERE: a tree that appears AND finishes inside a gate's run is seen by
  #: neither bracket, and nothing in this file can see it.
  printf '%s\n' "${bad[@]}"
  echo "  (recorded, NOT a void: the pre-gate census of the next gate is the one that enforces)"
  return 0
}

#: ===================== THE MID-GATE CENSUS: THE POSITIVE CONTROL (task 162 item 2)
#:
#: **WHY THE TEN BRACKET READINGS WERE NOT EVIDENCE.** `census before "$g"` and `census
#: after "$g"` both fire strictly BETWEEN gates, so THIS RECEIPT'S OWN pytest is never
#: alive at a census instant: `matched=0` and `own-cgroup=0` are structurally forced,
#: and `foreign = matched - own` is then arithmetically forced to 0. A clean box and a
#: TOTALLY BROKEN MATCHER print the same ten lines. `foreign=0 at ten boundaries` was
#: quoted as part of a receipt's green on 2026-10-13 and is not a reading of anything --
#: the same fault CLAUDE.md records from the other side ("a denominator that is
#: STRUCTURALLY zero reads like a quiet box"), and it has already failed silently once:
#: `tools/box_census.sh:35-44` records that `python -m pytest` was invisible to this
#: matcher, found by a receipt going wrong and never by the census.
#:
#: SO ONE CENSUS IS TAKEN WHILE A GATE IS RUNNING, and it ASSERTS rather than prints.
#: That instant is the ONLY one at which the instrument can be shown to work, because it
#: is the only one at which our own pytest exists.
#:
#: **THE ASSERTION IS `own-cgroup >= 1`, NOT `matched >= 1`.** `matched` counts every
#: pytest-shaped process on the BOX, so it is satisfiable by another session's tree
#: while OUR pytest stays invisible -- a denominator satisfied by the wrong population,
#: which is this very fault one level in. `own` is a subset of `matched`, so `own >= 1`
#: implies it; `matched`, `foreign` and `unreadable` are printed as READINGS beside it
#: and are never second assertions.
#:
#: **A READABLE NON-MATCHING CGROUP VOIDS; AN EMPTY READ DOES NOT.** A foreign tree
#: alive during a gate is the 2026-10-02 crossing to the letter (short `tests/rules/`
#: runs overlapping a receipt's replay child), and the brackets explicitly cannot see
#: it: `:296-302` names its own residue -- "a tree that appears AND finishes inside a
#: gate's run is seen by neither bracket". This is the first instrument that can, so it
#: enforces. An UNREADABLE cgroup is a DIFFERENT population: a candidate that exited
#: between the tool's listing and the cgroup read, which is ordinary churn mid-gate and
#: not a competing tree. It is counted and printed and never voids.
#:
#: **AND THE FOREIGN VOID IS CONFIRMED IN TWO READINGS, matched on pid AND the cgroup
#: STRING.** pids are reused -- a receipt runs 48 minutes with pytest forking throughout
#: -- so a single sample cannot tell a competing tree from a pid that was recycled
#: between the listing and the read. Two readings a second apart, voiding only on the
#: intersection, closes that without suppressing anything still running. **THE RESIDUE,
#: STATED: a foreign tree alive for under one second is missed.** No age filter is used
#: anywhere: `etimes` is AGE, not lifetime, so a floor on it would discard a competing
#: tree during its first seconds -- which is the overlap that matters most -- and that
#: residue would be "the cases we were lucky to see".
#:
#: WHICH GATE. `test` -- the only gate that reliably runs pytest for minutes (`lint` is
#: ruff and an AST pass and spawns no pytest at all). The name is a LITERAL and not an
#: environment lookup, deliberately: a receipt must not be able to run with the control
#: switched off, which is the hole `tools/box_census.sh`'s own tests left for ten days.
#: Only the sampler's PATIENCE is tunable, and both numbers are printed on the receipt.
#:
#: HOW IT SAMPLES WITHOUT RACING THE GATE'S START OR ITS END. A single shot at a fixed
#: delay IS a race, so the sampler is backgrounded before `make` and takes up to
#: $MIDGATE_TRIES readings, stopping at the FIRST that sees a candidate; it gives up
#: when the parent writes `ended` to the state file (so a gate that fails in a second
#: cannot hang the receipt for a minute) or at its own ceiling. It writes to a FILE that
#: the parent cats after the gate, so nothing interleaves with the receipt's own lines.
#:
#: IT STAYS A READ. The sampler runs the tracked census, which is `ps` plus `awk`; it
#: starts no pytest, imports nothing and touches no tracked file.
MIDGATE_GATE=test
MIDGATE_TRIES=${MIDGATE_TRIES:-20}
MIDGATE_SLEEP=${MIDGATE_SLEEP:-3}
MIDGATE_CONFIRM_SLEEP=${MIDGATE_CONFIRM_SLEEP:-1}
#: A ZERO HERE WOULD BE A CONTROL THAT NEVER RUNS, so the floor is one attempt and a
#: non-numeric reads as one rather than as "skip".
test "${MIDGATE_TRIES}" -ge 1 2>/dev/null || MIDGATE_TRIES=1

#: 0 the control PASSED, 1 VOID (our own pytest was never seen), 2 VOID (a foreign tree
#: confirmed alive during the gate). The parent turns either void into the script's 97.
midgate_sample() {
  local gate="$1" i=0 t0 pair other confirmed=""
  local -a first=()
  t0=$(date +%s)
  while :; do
    i=$((i + 1))
    census during "$gate"
    if [ "$CENSUS_FOREIGN_LIVE" -gt 0 ]; then
      first=("${CENSUS_FOREIGN_PAIRS[@]}")
      printf '%s\n' "${CENSUS_FOREIGN_ROWS[@]}"
      sleep "$MIDGATE_CONFIRM_SLEEP"
      census during "$gate"
      confirmed=""
      for pair in "${first[@]}"; do
        for other in "${CENSUS_FOREIGN_PAIRS[@]}"; do
          [ "$pair" = "$other" ] && confirmed="$confirmed $pair"
        done
      done
      if [ -n "$confirmed" ]; then
        printf '%s\n' "${CENSUS_FOREIGN_ROWS[@]}"
        echo "VOID: a FOREIGN pytest tree was alive DURING $gate, confirmed in two readings (pid|cgroup:$confirmed)"
        return 2
      fi
      echo "  (a foreign candidate in the first reading only, NOT confirmed in the second: a recycled pid or a tree that ended, NOT a void)"
    fi
    if [ "$CENSUS_OWN" -ge 1 ]; then
      printf '%s\n' "${CENSUS_OWN_ROWS[@]}"
      echo "MIDGATE PASS $gate: own-cgroup=$CENSUS_OWN on attempt $i of $MIDGATE_TRIES after $(( $(date +%s) - t0 ))s -- this receipt's own pytest was SEEN by the tracked matcher, so the ten bracket zeros are readings and not arithmetic"
      return 0
    fi
    if [ "$(cat "$MIDGATE_STATE" 2>/dev/null)" = ended ] || [ "$i" -ge "$MIDGATE_TRIES" ]; then
      echo "VOID: the mid-gate census NEVER SAW THIS RECEIPT'S OWN PYTEST (own-cgroup=0 over $i attempt(s), $(( $(date +%s) - t0 ))s, gate-state $(cat "$MIDGATE_STATE" 2>/dev/null)): the matcher is blind, or the gate ran no pytest -- either way every census in this receipt is unverified and none of its zeros can be read"
      return 1
    fi
    sleep "$MIDGATE_SLEEP"
  done
}

midgate_start() {
  #: 421: THE WINDOW PHASE HAS NO `test` GATE, so it carries no sampler and says
  #: so ONCE, in the receipt, rather than reading as a receipt whose control ran.
  #: Its censuses are the same tracked matcher this tree's ENGINE-FREE receipt
  #: proved on this box minutes earlier; that receipt is the control, and
  #: `tools/window_receipt.sh` refuses to open a window without it.
  if [ "$PHASE" = window ] && [ "$1" = "test-replay" ]; then
    echo "midgate: NOT SAMPLED in the window phase -- no \`$MIDGATE_GATE\` gate here; the mid-gate control for this tree is in its engine-free receipt (421)"
  fi
  [ "$1" = "$MIDGATE_GATE" ] || return 0
  MIDGATE_STATE="$DIR/.midgate-state"
  MIDGATE_OUT="$DIR/midgate-census.txt"
  echo running > "$MIDGATE_STATE"
  midgate_sample "$1" > "$MIDGATE_OUT" 2>&1 &
  MIDGATE_PID=$!
}

#: THE VERDICT IS READ FROM THE SAMPLER'S OWN EXIT, after `wait` -- never from the
#: presence of a line in its output file, which is the same mistake as reading a push's
#: exit through a pipe.
midgate_finish() {
  local rc
  [ "$1" = "$MIDGATE_GATE" ] || return 0
  echo ended > "$MIDGATE_STATE"
  wait "${MIDGATE_PID:-0}"
  rc=$?
  cat "$MIDGATE_OUT"
  test "$rc" -eq 0 && return 0
  echo "RECEIPT void $(date -u +%FT%TZ) exit 97 (mid-gate census during $1, sampler exit $rc; a VOID is not a red -- it says the censuses in this receipt cannot be read, not that the tree failed)"
  return 1
}

case "${1:-}" in
  --nvrm-window)
    shift; test -n "${1:-}" || { echo "usage: --nvrm-window <since> [<until>] [label]"; exit 2; }
    #: `exit $?` AND NOT `exit 0`: `nvrm_window` now has a refusal of its own (a
    #: non-stamp where an <until> was meant), and a mode that swallowed it would print a
    #: usage line and still chain as a success -- the shape 9f4c279e removed from the
    #: receipt path, in the reading path.
    nvrm_window "$@"; exit $? ;;
  --nvrm-self-test) nvrm_self_test; exit $? ;;
  #: 246 step 1: THE PRE-FLIGHT HAS ITS OWN ENTRY POINT so its test drives the gate
  #: the way the receipt does, never by calling the function directly -- a gate called
  #: around its own argument parsing is the empty-bound trap (CLAUDE.md). Takes the
  #: override reason as its optional argument, exactly as the receipt path passes it.
  --infra-self-test) shift; infra_preflight "${1:-}"; exit $? ;;
  #: ON `--infra-self-test`'s SHAPE (246 step 1): the pre-check gate is
  #: reachable on its own so an arm drives THE GATE rather than its internals.
  #: The reason is positional and optional here exactly as it is there -- an
  #: ABSENT argument is no override, and an argument that is the EMPTY STRING is
  #: no override either, which is the one case `${1:-}` cannot distinguish and
  #: `precheck_gate` therefore tests for with `-n` on its own line.
  --precheck-self-test) shift; precheck_gate "${1:-}"; exit $? ;;
  #: 776: the FULL list, for the window's precondition; nothing else is read or run.
  --full-gate-list) echo "$FULL_GATES"; exit 0 ;;
  "" ) echo "usage: $0 [--window-minutes T] [--engine-outage NAME] [--force-window REASON] [--no-precheck REASON] [--grid-at STAMP] [--phase engine-free|window] <output-dir> | --nvrm-window <since> [<until>] [label] | --nvrm-self-test | --infra-self-test [reason] | --precheck-self-test [reason]"; exit 2 ;;
esac

#: ---------------------------------------------------------------- the grid flags
#: **THE RECEIPT CONSULTS THE BRAIN'S JOB GRID BEFORE IT TAKES AN OUTAGE** (task 180).
#: Twice on 2026-10-14 a scheduled model call was nearly killed by this box's own
#: receipt -- the 13:17Z briefing summary finished 94 s before the engine stopped (luck),
#: and gx10-1 deferred 176's receipt by hand at 18:26Z to clear the 19:17Z fire, then
#: placed gates176b by hand the same evening to clear 22:17Z. Three hand calculations in
#: one day is not a mechanism; `tools/job_grid.py` is.
#:
#: WHY THE CEILING IS AN ARGUMENT AND NOT A LITERAL: the window to protect is the
#: receipt's own, so a receipt with a longer ceiling must wait longer (brief 180 step 3).
#: This file cannot derive it -- the guard lives in the CALLER, which arms the engine's
#: restart timer at it (line 46) -- so the caller passes it and the header records it.
#:
#: WHY THE OUTAGE IS DECLARED AND NOT DETECTED: this file does not stop the engine
#: (line 29), and on gx10-2 a receipt stops nothing the grid's jobs need, so a refusal
#: here would be a false refusal on every receipt this box takes -- and a gate that
#: cries wolf is a gate that gets forced, which is CLAUDE.md's "a gate that fails on the
#: clock trains the push past it". The caller names what it stops; with nothing declared
#: the grid is still READ AND PRINTED, because the record of what was scheduled is worth
#: having either way (brief 180 step 4), and the verdict says NOTED rather than CLEAR so
#: nobody reads a receipt taken during an undeclared outage as having cleared anything.
WINDOW_MIN=""
GRID_AT=""
FORCE_REASON=""
OUTAGES=""
ALLOW_STALE_INFRA=""
NO_PRECHECK=""
PHASE=""
while :; do
  case "${1:-}" in
    --window-minutes)
      shift; WINDOW_MIN="${1:-}"
      test -n "$WINDOW_MIN" || { echo "usage: --window-minutes <minutes>"; exit 2; }
      shift ;;
    --engine-outage)
      shift; test -n "${1:-}" || { echo "usage: --engine-outage <name>"; exit 2; }
      OUTAGES="${OUTAGES:+$OUTAGES,}$1"; shift ;;
    --force-window)
      #: A REASON IS REQUIRED. An override with no reason is a silent override, and
      #: the whole value of the flag is that the receipt's header says why.
      shift
      #: ACCEPTED AND IGNORED, with a line in the record (189 step 0b). The
      #: flag forced the exit-95 hold, and the hold is gone; refusing the
      #: argument outright would break a caller mid-window for no gain, and
      #: silently accepting it would let an operator believe they had overridden
      #: something. gx10-1 passed it on gates188 at 18:25Z with Ryan's standing
      #: word as the reason, which is exactly the shape that stops being needed.
      echo "note: --force-window is accepted and IGNORED since RYAN-DECISIONS 77; the grid prints and never holds, so there is nothing to force"
      FORCE_REASON="${1:-}"
      test -n "$FORCE_REASON" || {
        echo "usage: --force-window <reason>  (a forced window with no reason is a silent override)"
        exit 2; }
      shift ;;
    --allow-stale-infra)
      #: A REASON IS REQUIRED, on --force-window's shape: the whole value of an
      #: override is that the receipt's own header says who allowed it and why.
      shift; ALLOW_STALE_INFRA="${1:-}"
      test -n "$ALLOW_STALE_INFRA" || {
        echo "usage: --allow-stale-infra <reason>  (a silent override is not one)"; exit 2; }
      shift ;;
    --no-precheck)
      #: THE ONE OVERRIDE ON THE PRE-CHECK (247 step 2), AND IT TAKES A REASON on
      #: `--allow-stale-infra`'s and `--cross-hold`'s shape. An EMPTY reason is
      #: refused and not read as "no override": `${1:-}` makes the two spellings
      #: of "nothing here" look alike, so the emptiness is tested for on its own
      #: line -- the same discrimination gates246's nightly probe lost when
      #: `-n "${VAR-}"` read an injected empty string as an absent one.
      shift; NO_PRECHECK="${1:-}"
      test -n "$NO_PRECHECK" || {
        echo "usage: --no-precheck <reason>  (a silent override is not one)"; exit 2; }
      shift ;;
    --phase)
      #: 421: WHICH HALF OF A FULL RECEIPT THIS RUN IS. Two values and no third:
      #: a phase this file does not know would run some gate list nobody wrote.
      shift; PHASE="${1:-}"
      case "$PHASE" in
        engine-free|window) ;;
        *) echo "usage: --phase engine-free|window  (got '${PHASE}')"; exit 2 ;;
      esac
      shift ;;
    --grid-at)
      shift; GRID_AT="${1:-}"
      test -n "$GRID_AT" || { echo "usage: --grid-at <ISO stamp>"; exit 2; }
      shift ;;
    --) shift; break ;;
    -*) echo "unknown flag: $1"; exit 2 ;;
    *) break ;;
  esac
done
#: AN OUTAGE WITH NO CEILING CANNOT BE CHECKED, so it is refused rather than taken
#: against a window this file invented.
if [ -n "$OUTAGES" ] && [ -z "$WINDOW_MIN" ]; then
  echo "--engine-outage $OUTAGES was declared with no --window-minutes: the grid cannot be"
  echo "checked against a window nobody named. Pass the caller's own guard, in minutes."
  exit 2
fi

#: THE OUTPUT DIRECTORY, read AFTER the mode switch so a mode flag is never taken for
#: one. **This line was LOST for one run** when the header was rewritten to derive the
#: repo root: `DIR="$1"` had sat above the old hardcoded `cd`, the replacement took the
#: whole header, and `mkdir -p "$DIR"` then met an unset variable under `set -u` and
#: exited before the first line was written. `--collect` had already garbage-collected
#: the unit, so `systemctl status` could not even find it and the only symptom was a
#: missing file -- the two instruments being mutually exclusive, exactly as CLAUDE.md
#: says. `tests/test_four_gates.py` now drives the RECEIPT path with a stubbed `make`,
#: because the modes that are cheap to test were the only ones being tested.
#: `${1:-}` AND NOT `$1`: with the grid flags above, a flag that swallowed the
#: output directory as its value leaves nothing here, and under `set -u` a bare
#: `$1` is an unbound-variable crash (exit 1, no message a caller can act on)
#: where the honest answer is the usage refusal the next line already prints.
DIR="${1:-}"
test -n "$DIR" || { echo "usage: $0 [grid flags] <output-dir>  (see --help in the header)"; exit 2; }
#: ---------------------- 661: THE ROOM FIRST, THE TEMP TREE OURS, THE END A LINE
#: `tools/gate_room.sh` holds the three rules and their derivation (the floor is
#: measured, not chosen). In this script's FIRST SECONDS, before the output directory
#: is looked at or made: the temp root is chosen (the box's own filesystem with the
#: most room, RAM excluded), then every filesystem this run writes to -- the tree's,
#: the temp tree's, the archive's -- is read, and one under the floor ends the run
#: REFUSED at exit 86 naming it and its figure, having created nothing. The EXIT trap
#: removes the temp tree (asserted to be this run's) and prints the GATE_END line on
#: every ending, green, red or refused.
# shellcheck source=tools/gate_room.sh
. "$HERE/gate_room.sh"
FG_DIR_OURS=no
#: 661b-2: **GREEN IS EVIDENCE, NEVER A DEFAULT** (push_gate.sh's `_pg_land_exit`
#: has the incident). GREEN needs `FG_DONE=yes`, set only beside the last line's
#: `exit 0`; a 0 without it is VOID at 97. A TERM, INT or HUP ends VOID at 143, 130
#: or 129 (128 + the signal): a gate stopped mid-run proves nothing either way.
FG_DONE=no
FG_SIGNAL=""
_fg_signal() { FG_SIGNAL=$2; echo "STOPPED  by SIG$2: no gate after it ran"; exit "$1"; }
_fg_exit() {
  local rc=$1 class red="-" endf=""
  gate_tmp_remove
  [ "$rc" -ne 0 ] || [ "$FG_DONE" = yes ] || rc=97
  [ -z "$FG_SIGNAL" ] || rc=VOID-$rc
  case "$rc" in
    VOID-*) rc=${rc#VOID-}; class=VOID ;;
    0) class=GREEN ;;
    1) class=RED
       red=$(gate_first_red_in "$DIR/lint.log" "$DIR/test.log" "$DIR/test-overlay.log" \
             "$DIR/test-orders.log" "$DIR/test-clock.log" "$DIR/test-clock-span.log") \
         || red=$(awk '/^GATE [^ ]+ exit [1-9]/ { print $2 "(no_test_id)"; exit }' "$DIR/receipt.txt" 2>/dev/null)
       ;;
    87) class=NETWORK ;;
    97) class=VOID ;;
    *) class=REFUSED ;;
  esac
  #: The file only in a directory THIS run made or found empty: a refusal over an
  #: occupied archive (93) writes nothing into it.
  [ "$FG_DIR_OURS" = yes ] && endf="$DIR/gate-end.txt"
  gate_end_line four_gates "$rc" "$class" "${red:--}" "$endf"
  exit "$rc"
}
trap '_fg_exit $?' EXIT
trap '_fg_signal 143 TERM' TERM
trap '_fg_signal 130 INT' INT
trap '_fg_signal 129 HUP' HUP
gate_tmp_sweep fg
gate_tmp_choose || { echo "REFUSED (exit $GATE_ROOM_EXIT): no temp root on a filesystem of the box's own (${GATE_TMP_ROOTS:-\$TMPDIR /var/tmp /tmp}); nothing was run"; exit "$GATE_ROOM_EXIT"; }
gate_room_check "room:" "$REPO" "$GATE_TMP_ROOT" "$DIR" || exit "$GATE_ROOM_EXIT"
#: ---------------------- AN OUTPUT DIRECTORY THAT ALREADY HOLDS ARTEFACTS IS REFUSED
#: **THE ONLY COPY OF A PREVIOUS RUN'S EVIDENCE LIVES IN THIS DIRECTORY, and until
#: now this script wrote over it without looking.**
#: `docs/results/251-the-receipt-s-tests-do-not-read-the-live-container.md` section
#: 13.9(a): `gates251h` was armed with `OUT=/home/ryan/bench-archive/251`, where
#: every prior run of that task had passed a PER-RUN SUBDIRECTORY (`gates251c`,
#: `gates251d`, `gates251e`), and `tools/window_receipt.sh:757` appends `"$OUT/gates"`
#: unconditionally -- no mode branch, no check on the target. So the run wrote into
#: `/home/ryan/bench-archive/251/gates/` and OVERWROTE `gates251c`'s `test.log`,
#: `lint.log`, `midgate-census.txt` and `receipt.txt` IN PLACE. `receipt.txt` was
#: redundant (its content is reproduced inside `gates251c.log`); the genuine casualty
#: was gates251c's FULL `test.log`, which NO RE-RUN REPRODUCES -- a FULL costs about
#: seventy minutes of Tier A outage, and that log carried a window nobody can re-take.
#:
#: **THE PER-RUN-SUBDIRECTORY CONVENTION LIVED IN THE INVOCATION AND IN NOTHING
#: ELSE** -- a fact with no owner, carried entirely by every caller remembering it,
#: and the destruction was silent because the only thing that knew the convention was
#: the operator typing it. This is the owner. It is the repo's own rule that a repair
#: removing the chance to forget outranks a rule recording that we must not.
#:
#: **EMPTY IS NOT A HAZARD, and the three states are told apart in the output on
#: purpose.** A caller that pre-made the directory -- or a `mkdir -p` of a parent that
#: created it on the way -- has destroyed nothing, so an existing EMPTY directory
#: proceeds. ABSENT prints "created", EMPTY prints "existed, empty", OCCUPIED refuses:
#: a reader of the log can say which of the three happened without inferring it from
#: the absence of a refusal.
#:
#: **THE REFUSAL NAMES WHAT IT WOULD HAVE DESTROYED, WITH THE COUNT** (CLAUDE.md: a
#: verdict carries its denominator). A bare "directory not empty" cannot be told from
#: one stray dotfile by the operator reading it at 2 a.m., and the operator who cannot
#: tell is the one who deletes a FULL `test.log` to get past it. Dotfiles ARE counted
#: and are not noise: `.midgate-state` (written at `:539`) is this script's own hand,
#: so a directory holding only it IS a previous run of this script.
#:
#: **NO `--force` AND NO OVERRIDE FLAG, for the same reason there is no `--mode` flag
#: (the block immediately below): a flag a caller passes is a flag a caller gets wrong
#: at 2 a.m., and a wrapper that learns to pass it passes it forever.** An operator
#: who means to proceed renames or removes the old directory with their own hand --
#: a deliberate act, outside this script, that leaves its own trace in the filesystem
#: where an argv word leaves none.
#:
#: **EXIT 93, CENSUSED FREE.** Over this file and `tools/window_receipt.sh`: 0 green,
#: 1 a red gate, 2 every usage and precondition refusal (sixteen sites here), 90/91/92
#: the wrapper's own refusals, 95 the grid hold, 96 RESERVED BY NAME at
#: `tools/window_receipt.sh:762` for the older receipt templates' stale-pin refusal, 97 a
#: census VOID. NOT 2: a usage refusal says "the command was typed wrong" and this
#: says "the command is right and the TARGET holds evidence" -- a caller that cannot
#: tell those apart is precisely the caller that retries with the same argv.
#:
#: **IT RUNS BEFORE `mkdir -p`, SO THE REFUSAL PATH CREATES NOTHING.** Nothing above
#: this line writes into `$DIR`: `$DIR` is first named on the line above, the only
#: other `$DIR` references are the midgate assignments inside `midgate_start` (`:537`,
#: not called until the gate loop) and the gate loop's own writes, and the two
#: subcommands in the argument `case` exit before `$DIR` exists at all.
if [ -d "$DIR" ]; then
  #: **ENUMERATED WITH THREE GLOBS AND NOT `ls -A`**: a count read through a pipe is
  #: the pipe's to lose, and this count gates a refusal (CLAUDE.md: never pipe a
  #: command whose exit gates an action). `"$DIR"/*` takes the ordinary names,
  #: `"$DIR"/.[!.]*` the dotfiles, `"$DIR"/..?*` the names beginning `..` -- the two
  #: forms `.` and `..` themselves are the only ones no pattern here can match. An
  #: unmatched glob stays literal, so each candidate is tested for existence; `-L` is
  #: there beside `-e` because a BROKEN SYMLINK is an entry and `-e` reads false on it.
  HELD=()
  for _h in "$DIR"/* "$DIR"/.[!.]* "$DIR"/..?*; do
    { [ -e "$_h" ] || [ -L "$_h" ]; } && HELD+=("${_h##*/}")
  done
  if [ "${#HELD[@]}" -gt 0 ]; then
    echo "REFUSING: the output directory $DIR ALREADY HOLDS ${#HELD[@]} entr$([ "${#HELD[@]}" -eq 1 ] && echo y || echo ies)."
    echo "  Nothing has been written, no directory created and no gate run."
    #: BOUNDED AT TWENTY WITH THE DENOMINATOR SAID OUT LOUD, so a directory holding
    #: thousands of entries still prints a refusal a human reads rather than a flood.
    _n=0
    for _h in "${HELD[@]}"; do
      _n=$((_n + 1))
      [ "$_n" -le 20 ] && echo "    $_h"
    done
    [ "${#HELD[@]}" -gt 20 ] && echo "    ... and $(( ${#HELD[@]} - 20 )) more (20 of ${#HELD[@]} shown)"
    echo "  This run would write lint.log, test.log, test-clock-span.log,"
    echo "  test-overlay.log, midgate-census.txt, .midgate-state and receipt.txt into"
    echo "  that directory and OVERWRITE every one of those names it already holds."
    echo "  results 251 section 13.9(a) is how gates251c's FULL test.log was lost:"
    echo "  seventy minutes of Tier A outage that no re-run reproduces."
    echo "  DO THIS INSTEAD: pass a PER-RUN SUBDIRECTORY, e.g. $DIR/gates<NNN><letter>."
    echo "  There is deliberately no --force and no override flag. If you mean to"
    echo "  proceed, rename or remove that directory yourself -- a deliberate act with"
    echo "  its own trace, which a flag in an argv does not have."
    exit 93
  fi
  echo "output dir: $DIR EXISTED and is EMPTY (0 entries) -- proceeding into it"
elif [ -e "$DIR" ] || [ -L "$DIR" ]; then
  #: THE THIRD STATE OF THE SUBJECT, and it is not the same refusal: a path that
  #: exists and is not a directory destroys nothing by being named, but `mkdir -p`
  #: fails on it and -- this script not running under `set -e` -- every gate below
  #: would then write nowhere and report what it could not read. Named separately so
  #: the operator fixes the right thing. `-L` catches a dangling symlink, which `-e`
  #: reads false on and which `mkdir -p` refuses just the same.
  echo "REFUSING: the output directory $DIR EXISTS AND IS NOT A DIRECTORY."
  echo "  $(ls -ld -- "$DIR" 2>&1)"
  echo "  Nothing has been written and no gate run. mkdir -p cannot pass this, and"
  echo "  this script does not run under set -e, so the gates would write nowhere and"
  echo "  report what they could not read. Pass a directory path, or move that aside."
  exit 93
else
  echo "output dir: $DIR DID NOT EXIST -- creating it"
fi
mkdir -p "$DIR"
#: ------------------------------------------------------- THE MODE (task 193)
#: **COMPUTED FROM THE DIFF, PRINTED FIRST, AND NEVER AN ARGUMENT.** RYAN-DECISIONS
#: 76. `tools/receipt_mode.py` owns the classification and both this script and
#: `push_gate.sh` ask it, because a check a tracked tool can already answer is not
#: retyped -- two copies of a trigger list is how `pcm_sec` happened.
#:
#: There is deliberately NO `--mode` flag. A mode a caller passes is a mode a
#: caller gets wrong at 2 a.m., and the whole of 2026-10-15 is the argument: the
#: night's one red receipt was a span that would have classified LIGHT, and finding
#: its 1-in-1000 timestamp collision cost a 58-minute engine outage and two killed
#: briefing summaries.
#:
#: `$MODE_TOOL` is overridable so the TESTS can stub the classifier the way they
#: stub `make`; an operator who points it at something else is choosing to, and the
#: line below prints what answered.
#: 661: the output directory is this run's now (the end line may go in it), and
#: the temp tree is made: TMPDIR for every gate below.
FG_DIR_OURS=yes
gate_tmp_make fg || { echo "REFUSED (exit $GATE_ROOM_EXIT): could not make the temp tree under $GATE_TMP_ROOT"; exit "$GATE_ROOM_EXIT"; }
MODE_TOOL=${FOUR_GATES_MODE_TOOL:-$REPO/tools/receipt_mode.py}
MODE_OUT=$(python3 "$MODE_TOOL" --repo "$REPO" 2>&1)
MODE_RC=$?
case "$MODE_RC" in
  0) MODE=LIGHT ;;
  1) MODE=FULL ;;
  *) MODE=FULL ;;
esac
#: **A CLASSIFIER THAT CANNOT ANSWER GETS THE EXPENSIVE MODE, NEVER THE CHEAP ONE.**
#: Exit 2 is "the tree is dirty" or "I could not read the span", and a receipt that
#: took LIGHT on an unreadable span would be the convincing-zero fault with an hour
#: of gates behind it. Failing to FULL costs time; failing to LIGHT costs a green
#: that covered less than it looked like.
if [ "$MODE_RC" != 0 ] && [ "$MODE_RC" != 1 ]; then
  MODE_OUT="$MODE_OUT
reason: the classifier exited $MODE_RC (it could not answer), so this receipt takes FULL -- the expensive mode is the safe one when the span is unreadable"
fi

#: **A LIGHT RECEIPT DECLARES NO OUTAGE** (brief 193 step 2). The engine stop
#: exists for the replay arm's GPU collision with the engine -- the SIGSEGV
#: family -- and LIGHT does not run the replay arm (TRUE SINCE 283 STEP 5,
#: 2026-10-29, AND PROSE BEFORE IT: `make test` is two pytest invocations and the
#: second IS the replay arm, so for 36 days this sentence described a command that
#: ran the arm against a live engine; the gate list below now passes
#: `REPLAY_GATE=0` under LIGHT, which is what makes the clause true), so an outage
#: declared here is
#: either a caller that has not adopted the mode or a span that should have
#: classified FULL. Refused rather than ignored: silently accepting it would let
#: a wrapper keep stopping Tier A for a two-gate run, which is the 58 minutes
#: ruling 76 exists to stop paying.
#:
#: This refuses the DECLARATION. The stop itself is the caller's, as line 18
#: says, which is why the refusal names the caller's flag rather than claiming
#: this script controls the engine.
if [ "$MODE" = LIGHT ] && [ -n "$OUTAGES" ]; then
  echo "REFUSING: --engine-outage $OUTAGES was declared, and this span classifies LIGHT."
  printf '%s\n' "$MODE_OUT" | sed 's/^/  /'
  echo "  A LIGHT receipt runs lint and one test with REPLAY_GATE=0 (283 step 5): no replay"
  echo "  arm, so no reason to stop an engine."
  echo "  Either the caller has not adopted the mode, or the span is misclassified -- both are"
  echo "  worth a human reading, which is why this is a refusal and not a warning."
  exit 2
fi
#: 421: A PHASE IS HALF OF A FULL RECEIPT, so a LIGHT span has no phases -- its
#: two gates never held the replay arms (283 step 5) and never stopped anything.
if [ -n "$PHASE" ] && [ "$MODE" = LIGHT ]; then
  echo "REFUSING: --phase $PHASE was given, and this span classifies LIGHT."
  printf '%s\n' "$MODE_OUT" | sed 's/^/  /'
  echo "  The two phases split a FULL receipt around the engine stop (421). A LIGHT receipt"
  echo "  runs lint and one test with the engine up and has nothing to split. Drop --phase."
  exit 2
fi
#: AND THE ENGINE-FREE PHASE DECLARES NO OUTAGE, because taking none is its whole
#: point: it runs the ~107 minutes of gates that do not need the engine's memory
#: WITH THE ENGINE LIVE, before any window opens (421; 414's window held them
#: all and the guard fired under them, 2026-11-09).
if [ "$PHASE" = engine-free ] && [ -n "$OUTAGES" ]; then
  echo "REFUSING: --engine-outage $OUTAGES was declared on the ENGINE-FREE phase."
  echo "  That phase runs with the engine LIVE by definition (421); only --phase window"
  echo "  holds the gates that need it stopped. Nothing has been run."
  exit 2
fi

#: ============================================================ TASK 234
#:
#: **A RECEIPT DOES NOT ANNOUNCE AN OUTAGE IT CANNOT SEE.**
#:
#: `--engine-outage` was a BARE DECLARATION. This script has never contained an
#: executable `docker` line -- `grep -cE "^[^#]*docker"` returns 0 here and in
#: `arm_watcher.sh`, every match being a comment -- because the stop is the
#: caller's, which line 18 says. But nothing checked that the caller had taken
#: it. On 2026-10-19 all four of gx10-1's FULL receipts invoked this script
#: directly under `arm_watcher.sh`, with `tools/window_receipt.sh` (the wrapper that
#: runs `docker stop -t 30`) in none of their argv, and printed
#: `grid: verdict CLEAR (declared outage: tier-a)` while the Qwen container read
#: `StartedAt 2026-10-18T21:14:57Z`, `RestartCount 0`, running throughout.
#:
#: A tool printing a figure about the world that nothing verified: the same
#: shape 233 fixed one flag over, where the ANNOUNCE line counted 12 paths for
#: a span of 4.
#:
#: **A REFUSAL, NOT A CAVEAT**, and that is the lesson of 233 rather than a
#: preference. The ANNOUNCE line already carried a caveat ("the gate's own
#: figures and not a retyped span") and twelve was still read as twelve by the
#: box that wrote it. A caveat beside a wrong figure is read as reassurance.
#:
#: It refuses on RUNNING and proceeds on anything else, including a docker it
#: cannot reach: this script does not own the engine and must not refuse a
#: receipt because the daemon is absent on a box that has no container. An
#: unreadable state is NOT a verified one and the grid line says so, which is
#: the honest middle -- the same posture `tools/window_receipt.sh` takes for an
#: unresolved venv (left unset and SAID to be unset).
#: ============================================================ TASK 252
#:
#: **A CLAUSE WHOSE SUBJECT IS ABSENT IS NOT A CLAUSE THAT PASSED -- AND NOT ONE
#: THAT FAILED EITHER.**
#:
#: `tier-a` maps to the literal container the Qwen container, which DOES NOT EXIST
#: on gx10-2. Until today the inspect-failure branch wrote one sentence --
#: `UNREADABLE (no docker, or no such container: <name>)` -- over two opposite
#: boxes, and gx10-2 measured the difference on its own: `command -v docker`
#: RESOLVES there and only the CONTAINER is missing. A reader told "no docker"
#: on that box ACTS ON IT by installing something already installed. That is
#: the same conflation `tools/window_receipt.sh:684-700` fixed one level down,
#: naming this very message as the one it must not inherit; the vocabulary here
#: is now that file's, to the word, because a name two components both spell
#: will be spelled two ways (CLAUDE.md).
#:
#: THREE STATES, ONE DISCRIMINATOR, READ ON ITS OWN LINE:
#:   no docker here      -> UNREADABLE. Nothing was measured. Stays in the
#:                          denominator as an UNVERIFIED clause, because as far
#:                          as this box can tell the subject exists.
#:   docker, no container-> NOT APPLICABLE. Docker ANSWERED, and the answer was
#:                          an absence: there is no engine on this box, so there
#:                          is no outage for the clause to be about.
#:   docker, container   -> the `Running` read below, unchanged.
#:
#: **AND A FULL RECEIPT STILL PROCEEDS.** FULL on gx10-2 is for the five gates,
#: not for the outage; refusing a FULL because the box has no engine would cost
#: that box every FULL it takes. Only the READING changes. `exit 2` is untouched
#: and is about a declared outage over a RUNNING container -- a declaration with
#: no stop -- which an absent container cannot reach: the inspect fails and this
#: loop `continue`s before `$_running` is ever read.
#:
#: **THE DENOMINATOR GOES IN THE VERDICT LINE**, because a reader quotes ONE
#: line (CLAUDE.md, and `tools/window_receipt.sh:670-674` says it for the same event). An
#: inapplicable clause comes OUT of the `M` in `N of M verified` and the line
#: says that it did: `0 of 0 verified` with the exclusion named cannot be quoted
#: as either "the outage was verified" or "the outage could not be verified",
#: which is exactly what `0 of 1` and `1 of 1` would each be read as.
#:
#: STATED LIMIT: a docker whose DAEMON is unreachable also exits non-zero here
#: and reads as NOT APPLICABLE. `tools/window_receipt.sh` has the same boundary and
#: the two tools are kept identical on purpose rather than one of them growing a
#: fourth state alone; the branch prints `docker inspect rc=` so the evidence for
#: that reading is in the line a reader quotes.
#:
#: THE DISCRIMINATOR IS READ ONCE, BEFORE THE LOOP, AND NEVER THROUGH A PIPE: a
#: command whose exit gates a branch must not be piped (CLAUDE.md).
_have_docker=yes
command -v docker >/dev/null 2>&1 || _have_docker=no
#: ============ THE ENGINE'S PRESENCE ON THIS BOX, READ HERE AND NOT INFERRED (323)
#: **A GATE THAT NEEDS THE ENGINE IS SKIPPED FOR A DIFFERENT REASON ON A BOX
#: WITH NO ENGINE, AND THIS RECEIPT SAID NOTHING ABOUT IT.** The `live` set
#: SENDS REQUESTS to the serving engine, and the line below has always ended
#: "`make test-live` runs the live set on purpose with the engine up (162)" --
#: a command that can never run on gx10-2, where `docker inspect <engine>`
#: has never resolved. So a gx10-2 receipt and a gx10-1 receipt carried the
#: same sentence over two different states.
#:
#: **READ FROM THE BOX, NEVER FROM THE HOSTNAME.** `docker inspect` resolving
#: or not is the subject. The name is the one the live-argv read resolves
#: (`tools/quiet_gate.py`'s `DEFAULT_CONTAINER`) and the same one the `tier-a`
#: token maps to in the loop below; `tests/test_window_receipt.py` holds the
#: three spellers equal.
#:
#: **THIS DECISION IS THIS FILE'S OWN, taken independently of the wrapper's**,
#: exactly as each asks the classifier once: two readers, each printing what it
#: read, so a disagreement is visible rather than inherited. It is read ONCE
#: here and never through a pipe.
#: **399: THE NAME COMES FROM THE PIN**, `BRAIN_ENGINE_CONTAINER` in the brain's
#: env file, read by `tools/engine_pin.py` (one key, no execution) -- the same
#: tool the wrapper and `tools/quiet_gate.py` read it through. No name is
#: assumed: an unreadable pin REFUSES (exit 89) before any gate runs; an EMPTY
#: pin declares no engine on this box, and the presence read says so.
ENGINE_NAME=$(python3 "$HERE/engine_pin.py"); _pin_rc=$?
case "$_pin_rc" in
  0|4) [ "$_pin_rc" = 4 ] && ENGINE_NAME="" ;;
  *) echo "REFUSING (exit 89): the engine pin is unreadable (engine_pin rc=$_pin_rc, see the line above)."
     echo "  The engine's container name comes from BRAIN_ENGINE_CONTAINER in \$BRAIN_ENV_FILE"
     echo "  (default ~/.config/hexapod/brain.env) and NO name is assumed (399). Set the pin, or"
     echo "  point BRAIN_ENV_FILE at a file that carries it; an empty value declares no engine."
     echo "  No gate has run."
     exit 89 ;;
esac
ENGINE_HERE=no
ENGINE_WHY=""
if [ -z "$ENGINE_NAME" ]; then
  ENGINE_WHY="the engine pin is EMPTY (BRAIN_ENGINE_CONTAINER=): this box declares no engine, so no container was read"
elif [ "$_have_docker" = no ]; then
  ENGINE_WHY="no docker on this box (command -v docker found nothing), so $ENGINE_NAME was never read here"
else
  _eng_st=""; _eng_rc=0
  _eng_st=$(docker inspect "$ENGINE_NAME" --format '{{.State.Status}}' 2>/dev/null) || _eng_rc=$?
  if [ "$_eng_rc" -ne 0 ] || [ -z "$_eng_st" ]; then
    ENGINE_WHY="docker IS present and there is no such container $ENGINE_NAME here (docker inspect rc=$_eng_rc, status text empty)"
  else
    ENGINE_HERE=yes
    ENGINE_WHY="docker inspect resolves $ENGINE_NAME on this box (status $_eng_st)"
  fi
fi
OUTAGE_SEEN=""
OUTAGE_DECLARED=0
OUTAGE_VERIFIED=0
OUTAGE_NA=0
if [ -n "$OUTAGES" ]; then
  for _c in $(printf '%s' "$OUTAGES" | tr ',' ' '); do
    OUTAGE_DECLARED=$(( OUTAGE_DECLARED + 1 ))
    #: The container name the robot's engine runs under is the ONE the caller
    #: named; this script does not guess it (CLAUDE.md: the live engine's model
    #: is `Cmd[0]`, and a stays-list built from a flag search came back empty).
    _name="$_c"
    case "$_c" in tier-a|tiera) _name="$ENGINE_NAME" ;; esac
    if [ -z "$_name" ]; then
      OUTAGE_NA=$(( OUTAGE_NA + 1 ))
      OUTAGE_SEEN="${OUTAGE_SEEN:+$OUTAGE_SEEN; }$_c NOT APPLICABLE (none on this box: the engine pin is EMPTY, so this box declares no engine)"
      continue
    fi
    #: **BOTH STAMPS, AND EACH BRANCH NAMES THE ONE THAT MEANS SOMETHING FOR
    #: IT** (task 251, 2026-10-22). This read used to format
    #: `'{{.State.Running}} {{.State.FinishedAt}}'`, and gates241b's refusal
    #: printed `docker inspect: true 2026-10-22T10:04:45.831318538Z` beside the
    #: words IS RUNNING over a container that had STARTED at 11:15:02.833Z: the
    #: stamp was the PREVIOUS stop, so the evidence line read like a stopped
    #: container while the verdict said the opposite. The verdict keyed on
    #: `Running` and was right; the figure beside it was about another instance.
    #:
    #: **AND NOT SIMPLY RE-POINTED AT `StartedAt`**, which is what task 251's
    #: amendment asked for: ONE call feeds BOTH branches, and the `*)` branch
    #: writes `verified stopped (<name>, finished <stamp>)`, where `FinishedAt`
    #: is exactly the right stamp and `StartedAt` would name when a container
    #: that is now down last came up. So all three fields are carried and each
    #: branch names its own.
    #: NO DOCKER AT ALL: nothing was measured, and the line must not also offer
    #: a claim about a container that nothing on this box could have read.
    if [ "$_have_docker" = no ]; then
      OUTAGE_SEEN="${OUTAGE_SEEN:+$OUTAGE_SEEN; }$_c UNREADABLE (no docker on this box: command -v docker found nothing, so $_name was never read here)"
      continue
    fi
    #: THE EXIT CODE AND THE TEXT, BOTH CAPTURED BEFORE A WORD IS PRINTED, the
    #: way `tools/window_receipt.sh` does it: an empty capture is ABSENT alongside a
    #: non-zero exit, because a default cannot report ABSENT (CLAUDE.md), and a
    #: real `docker inspect` over a missing name writes a bare newline to stdout
    #: and exits 1 -- so the exit code is the reading and the empty string is
    #: the corroboration, not the other way round.
    _st_rc=0
    _state=$(docker inspect \
               -f '{{.State.Running}} {{.State.StartedAt}} {{.State.FinishedAt}}' \
               "$_name" 2>/dev/null) || _st_rc=$?
    if [ "$_st_rc" -ne 0 ] || [ -z "$_state" ]; then
      OUTAGE_NA=$(( OUTAGE_NA + 1 ))
      OUTAGE_SEEN="${OUTAGE_SEEN:+$OUTAGE_SEEN; }$_c NOT APPLICABLE (none on this box: no engine here -- docker IS present and there is no container $_name; docker inspect rc=$_st_rc, no state text)"
      continue
    fi
    #: THE FIELDS BY NAME, not by `${_state#* }`, which takes "everything after
    #: the first space" -- correct for two fields and silently wrong for three,
    #: which would have put both stamps into the stopped line as one string.
    _running=""; _started=""; _finished=""
    read -r _running _started _finished <<<"$_state"
    case "$_running" in
      true)
        echo "REFUSING: --engine-outage $_c was declared, and $_name IS RUNNING."
        echo "  docker inspect: Running=$_running StartedAt=$_started (FinishedAt=$_finished is the PREVIOUS stop, not this instance)"
        echo "  This script contains no docker line and never stops anything -- the stop is"
        echo "  the caller's. A receipt that prints a declared outage while the container"
        echo "  runs is a figure about the world that nothing verified (task 234; the same"
        echo "  shape as the ANNOUNCE line counting 12 paths for a span of 4, task 233)."
        echo "  On gx10-2 the caller is tools/window_receipt.sh; invoking four_gates.sh"
        echo "  directly under arm_watcher.sh declares the outage without taking it, which"
        echo "  is what four FULL receipts did on 2026-10-19."
        exit 2 ;;
      *)
        OUTAGE_VERIFIED=$(( OUTAGE_VERIFIED + 1 ))
        OUTAGE_SEEN="${OUTAGE_SEEN:+$OUTAGE_SEEN; }$_c verified stopped ($_name, finished ${_finished})" ;;
    esac
  done
  #: THE TALLY, APPENDED TO `$OUTAGE_SEEN` AND NOT PRINTED SEPARATELY, so all
  #: four sites that print the reading (`NOT CONSULTED`, `CLEAR`, and both
  #: `PROCEEDING` branches) carry the denominator without any of them being
  #: able to print the clauses and omit the count.
  #:
  #: `$OUTAGE_M` IS THE APPLICABLE POPULATION: declared minus inapplicable. A
  #: clause whose subject is absent is not in the population the verdict is
  #: over, and when every declared clause is inapplicable this reads `0 of 0`,
  #: which is the honest figure and is deliberately NOT collapsed into silence.
  OUTAGE_M=$(( OUTAGE_DECLARED - OUTAGE_NA ))
  if [ "$OUTAGE_NA" -gt 0 ]; then
    OUTAGE_SEEN="$OUTAGE_SEEN; outage clauses: $OUTAGE_VERIFIED of $OUTAGE_M verified -- $OUTAGE_NA of $OUTAGE_DECLARED declared is NOT APPLICABLE (none on this box: no engine here) and is EXCLUDED from that denominator"
  else
    OUTAGE_SEEN="$OUTAGE_SEEN; outage clauses: $OUTAGE_VERIFIED of $OUTAGE_M verified ($OUTAGE_DECLARED declared, none NOT APPLICABLE)"
  fi
fi

#: 647: fd 3 = this script's stdout, kept for the uv-cache refusal's one line
#: (the block below writes to receipt.txt); closed inside the block before gate 1.
exec 3>&1
{
  #: THE MODE AND ITS REASONS ARE THE HEADER'S FIRST LINES (brief 193 step 1), so a
  #: reader knows what this receipt covers before reading what it found.
  printf '%s\n' "$MODE_OUT"
  #: 421: THE PHASE, ON ITS OWN LINE AND ONLY WHEN THERE IS ONE. Its ABSENCE is a
  #: reading too: a FULL receipt with no `phase:` line ran all five gates in one
  #: run, replay arms included, and `tools/window_budget.py` reads the replay
  #: invocations' time out of such a receipt's test.log and test-orders.log.
  if [ -n "$PHASE" ]; then
    case "$PHASE" in
      engine-free) echo "phase: engine-free -- lint, test, test-overlay, test-clock-span with REPLAY_GATE=0 and the engine LIVE; the replay arms are the window phase's (421)" ;;
      window)      echo "phase: window -- make test-replay ALONE, the replay arms, the only gates that need the engine stopped; the rest ran in this tree's engine-free phase (421)" ;;
    esac
  fi
  echo "RECEIPT start $(date -u +%FT%TZ)"
  echo "HEAD $(git rev-parse HEAD)"
  #: THE TREE, not only the commit: a message amend churns the hash after the
  #: gates have run, and the tree is what was actually tested (CLAUDE.md,
  #: 2026-10-03).
  echo "TREE $(git rev-parse HEAD^{tree})"
  #: 425: THE CODE TREE BESIDE IT -- the same tree with the top-level `docs/` and
  #: `bench/` left out, from the ONE function both phases of a FULL receipt use
  #: (`tools/window_budget.py` `code_tree`). The window phase matches the
  #: engine-free receipt on this line, so a docs-only rebase between the phases
  #: is not a re-phase. Unreadable is printed as such and never as a hash; the
  #: window then falls back to the full TREE.
  _ct=$(python3 -B "$REPO/tools/window_budget.py" --code-tree . 2>/dev/null | awk '$1 == "code_tree" {print $2}')
  echo "CODE-TREE ${_ct:-UNREAD} (TREE without docs/ and bench/; tools/window_budget.py --code-tree, 425)"
  #: THE TREE THESE TOOLS CAME FROM (246 step 3). HEAD and TREE say what was
  #: certified; they do not say WHICH COPY of the gates certified it. A worktree's
  #: `tools/` and the live tree's can differ by 79 lines (2026-10-22) and both print
  #: the same HEAD, so a reader cannot tell them apart without this. Derived from
  #: BASH_SOURCE, like the wrapper's own "this script's tree" line, so the two agree.
  echo "REPO $REPO (derived from BASH_SOURCE)"
  #: ---- THE ENGINE'S PRESENCE, IN THE HEADER BECAUSE THE SKIP SET DOWNSTREAM
  #: IS A FUNCTION OF IT (323). PRESENT/ABSENT and then the reading that
  #: produced it, so the word a reader quotes carries its own subject.
  if [ "$ENGINE_HERE" = yes ]; then
    echo "engine: PRESENT -- $ENGINE_WHY. This box has an engine, so a FULL receipt's outage has a subject and the live set is runnable by \`make test-live\` with it up."
  else
    echo "engine: ABSENT -- $ENGINE_WHY. NOT a failure and not a defect of this tree: this box serves no engine, so a FULL receipt here takes NO outage and the engine-dependent sets below are skipped for want of a subject rather than held back by a selector."
  fi
  #: ---- THE SHARED-INFRASTRUCTURE PRE-FLIGHT RUNS HERE, BEFORE ANY GATE (246 step 1)
  #: In the header, so its pairs are in the receipt a reader quotes, and before the
  #: first gate, so a refusal costs nothing. NAMED LINE: `infra_preflight` is called
  #: here and nowhere else in this file; `tests/test_four_gates.py` asserts the call
  #: site exists, on the `box_census.sh` no-caller shape.
  if ! infra_preflight "$ALLOW_STALE_INFRA"; then
    echo "RECEIPT void $(date -u +%FT%TZ) exit 94 (shared infrastructure differs from origin/main; no gate ran)"
    exit 94
  fi
  #: ---- AND THE PRE-CHECK, STILL BEFORE ANY GATE (247 step 2)
  #: In the header for the same reason the infra pre-flight is: its verdict is
  #: in the receipt a reader quotes. AFTER the infra read and before everything
  #: else, because the two refusals are about different things and the cheaper,
  #: more fundamental question -- "are these gates the published ones" -- is
  #: worth answering first. NAMED LINE: `precheck_gate` is called here and in
  #: the `--precheck-self-test` dispatch and nowhere else;
  #: `tests/test_four_gates.py` asserts the call site exists, on the
  #: `box_census.sh` no-caller shape.
  if ! precheck_gate "$NO_PRECHECK"; then
    echo "RECEIPT void $(date -u +%FT%TZ) exit 98 (no pre-check certifies this tree -- lint and the SPAN's own tests; no gate ran)"
    exit 98
  fi
  dirty_lines before
  #: ------------------------------------------------------------- THE GRID READ
  #: Printed into the header on every path, so a later reader can see WHY a receipt
  #: ran when it did (brief 180 step 4) -- including the paths where it could not
  #: refuse. `job_grid.py` is stdlib and runs under the system interpreter: no
  #: `uv run` happens before the gates, because a `uv run` in a live tree is a small
  #: publish of its own (CLAUDE.md) and in a worktree it is a 249 MB venv.
  GRID_RC=0
  if [ -z "$WINDOW_MIN" ]; then
    echo "grid: NOT CONSULTED -- no --window-minutes given, so this receipt makes no claim about the brain's job grid (declared outage: ${OUTAGES:-none}; ${OUTAGE_SEEN:-nothing to verify})"
  else
    GRID_ARGS=(--window-minutes "$WINDOW_MIN")
    if [ -n "$GRID_AT" ]; then
      GRID_ARGS+=(--at "$GRID_AT")
      #: SAID LOUDLY, for the reason `--nvrm-window`'s `<until>` is: a reading taken
      #: as of a time nobody chose is a wrong window wearing a right one's face.
      echo "grid: read as of $GRID_AT -- A CALLER-SUPPLIED STAMP, NOT THIS BOX'S CLOCK"
    fi
    GRID_OUT=$(python3 "$REPO/tools/job_grid.py" "${GRID_ARGS[@]}" 2>&1) || GRID_RC=$?
    echo "$GRID_OUT"
    if [ "$GRID_RC" -eq 0 ]; then
      echo "grid: verdict CLEAR (declared outage: ${OUTAGES:-none}; ${OUTAGE_SEEN:-nothing to verify})"
    elif [ -z "$OUTAGES" ]; then
      #: A CLASH WITH NOTHING DECLARED IS NOT THIS RECEIPT'S CASUALTY: it stops no
      #: engine, so the fire it names will run. Recorded, never acted on.
      echo "grid: verdict NOTED (grid exit $GRID_RC, no engine outage declared -- the fire above is not this receipt's to kill)"
    else
      #: **THE GRID PRINTS AND NEVER HOLDS** (RYAN-DECISIONS 77, 2026-10-15,
      #: Ryan unprompted: "Why are we waiting for clean windows? I've said over
      #: and over again times that taking down the robot or making it offline is
      #: not a concern? unless this is timing windows between the two boxes?").
      #:
      #: Until task 189 this block exited 95 before gate 1 and `--force-window`
      #: existed to override it. Both are gone. Briefs 180 and 187 built the
      #: hold out of the planning session's caution about the fills, not out of
      #: anything Ryan asked for, and 187 had just made the refusal STRONGER by
      #: teaching it to see a span already in flight -- four hours before he
      #: closed the question. The grid read is worth more than the hold ever
      #: was: it is the only thing that can say what a window cost.
      #:
      #: The inter-box hold on CODE PUSHES during a receipt is a different
      #: thing and stays. That one prevents redone work, not downtime, which is
      #: the distinction he drew himself.
      #: ------------------------------------------------- TASK 251, 2026-10-22
      #: **THE TWO PROCEEDING LINES THREW THE VERIFICATION AWAY.** They printed
      #: `outage ${OUTAGES}` -- the ARGV TOKEN -- where `:788` and `:800` print
      #: `$OUTAGE_SEEN`, and a FULL receipt with a declared outage reaches
      #: neither of those: it reaches here, at grid exit 95. So gates241b really
      #: stopped the engine, really verified it stopped, and its `receipt.txt`
      #: contains no `verified stopped` line at all -- the words "outage tier-a"
      #: beside THE WINDOW KILLS, which a reader has every reason to take as the
      #: verified fact. An absent line invites a question; a line naming the
      #: right subject with the wrong provenance answers it wrongly.
      #:
      #: `${OUTAGE_SEEN:-NOT VERIFIED}` makes three states readable:
      #: declared-and-verified, declared-and-UNREADABLE, and declared with no
      #: reading at all. The default is unreachable through the loop above and
      #: is written anyway, because the line's job is to be unable to imply a
      #: verification that did not happen.
      #:
      #: (CHECKED AT THE LOOP, because `:788`/`:800` default to "nothing to
      #: verify" and that is only safe if the loop cannot leave `OUTAGE_SEEN`
      #: empty with `$OUTAGES` set: UNREADABLE sets it, verified-stopped sets
      #: it, and the running case exits 2, so every iteration assigns. The one
      #: input that defeats it is a degenerate `--engine-outage ,`, which word-
      #: splits to no iterations at all; not reachable from any caller here.)
      KILLED=$(printf '%s\n' "$GRID_OUT" | sed -n 's/^grid: KILLED -- //p' | tr '\n' '|' | sed 's/|$//; s/|/; /g')
      #: AN UNREADABLE GRID IS NOT AN EMPTY ONE. Both produce no `KILLED` line,
      #: and collapsing them would print "nothing the grid could name" over a
      #: grid that was never read -- the convincing zero, in the verdict line of
      #: the tool built to stop exactly that. 180 made an unreadable grid a
      #: refusal; 77 removed the refusal, so the distinction has to live in the
      #: words.
      if printf '%s\n' "$GRID_OUT" | grep -q "unreadable grid"; then
        echo "grid: verdict PROCEEDING (grid exit $GRID_RC, outage ${OUTAGES}; ${OUTAGE_SEEN:-NOT VERIFIED}) -- THE GRID COULD NOT BE READ, so this receipt makes NO claim about what its window kills"
      else
        echo "grid: verdict PROCEEDING (grid exit $GRID_RC, outage ${OUTAGES}; ${OUTAGE_SEEN:-NOT VERIFIED}) -- THE WINDOW KILLS: ${KILLED:-nothing the grid could name}"
      fi
    fi
  fi
  #: THE NVRM COUNT BOUNDED TO THIS RECEIPT'S OWN WINDOW, at both ends (gx10-1's
  #: template, adopted 2026-10-03). A burst argued from two incidents is an argument;
  #: bounded per receipt on both boxes it is a rate.
  #:
  #: **THIS LINE USED TO READ "this box serves no engine, so its count is the CONTROL
  #: for gx10-1's", AND THAT HAS BEEN FALSE SINCE TASK 102.** gx10-2 serves four:
  #: `tier-b-qwen36-a3b` (a 35B-A3B in a container), `tts-qwen3-vc` and two STT. So
  #: this box is NOT an engine-free control and a reader comparing the two counts is
  #: comparing two loaded boxes, not a box against a baseline. The count is still worth
  #: bounding -- that is what the denominator beside it is for -- but the comparison the
  #: old wording invited was never available. A comment that describes the box rather
  #: than the code goes stale silently, which is why the correction names the task that
  #: broke it instead of just deleting the sentence.
  WSTART=$(date -u +%FT%TZ)
  #: **`nvrm-before` WAS 0 BY CONSTRUCTION AND IS NOW A REAL READING.** It counted NVRM
  #: lines since $WSTART, which is the instant it was computed, so the window had zero
  #: length and the field could never be anything but 0 -- a blind field inside the very
  #: instrument built to stop a blind zero (gx10-2, found 2026-10-03 19:4xZ while checking
  #: gx10-1's `date -d "+1 minute"` trap against my own scripts). It now looks BACK an
  #: hour, by EPOCH arithmetic rather than a relative `date -d` string, which cannot be
  #: misparsed as a timezone.
  WEPOCH=$(date -u +%s)
  #: **THE `--since` MECHANISM IS DRIVEN AGAINST A SPAN THAT MUST HAVE LINES, AND THE
  #: COUNT IS PRINTED UNCONDITIONALLY**, not only when the window reads 0. The boot's
  #: start comes from `/proc/stat`'s `btime`, which is EPOCH SECONDS and so cannot be
  #: misread as a local time: `date -u -d "$(uptime -s)"` reads this box's local
  #: 10:33:52 as UTC and lands 7 h before the boot (the `date -d "+1 minute"` family).
  #: If `since-boot-lines` is 0 the whole NVRM block is a blind instrument and every
  #: zero below it means nothing.
  BTIME=$(awk '/^btime /{print $2}' /proc/stat)
  #: **IT COUNTS KERNEL LINES, NOT NVRM LINES, AND THE DISCRIMINATION IS ON KERNEL
  #: LINES.** gx10-1's brief read this figure as an NVRM count; both are non-zero so the
  #: gate was satisfied either way, but the two differ by three orders of magnitude here
  #: (1,422 against 1) and the check is "did the --since mechanism return anything at
  #: all", which only the kernel-line total can answer. The label already said so; this
  #: says why it matters.
  echo "since-mechanism-check: $(journalctl -k -q -o cat --since "@$BTIME" 2>/dev/null | wc -l) kernel lines (NOT NVRM lines) since boot (@$BTIME = $(date -u -d "@$BTIME" +%FT%TZ)) by the SAME --since form the window below uses; 0 here voids every NVRM row in this receipt"
  #: The function prints its own label, so the caller passes one rather than
  #: prefixing a second -- the first version read "nvrm-prior-hour prior-hour nvrm=0",
  #: a label duplicated because two writers each thought they owned it.
  echo "$(nvrm_window "@$((WEPOCH - 3600))" nvrm-prior-hour)"
  echo "nvrm-window-start $WSTART"
  #: THE DENOMINATOR, LABELLED FOR WHAT IT COUNTS. `journalctl -k` is BOOT-SCOPED here --
  #: `-k` and `-k -b` return identical counts -- so this is THIS BOOT, never all time, and
  #: the boot's start is printed beside it. I called it "all-time" for one message after
  #: gx10-1 caught the same mis-label in its own figure.
  #:
  #: **THE FIGURES THIS COMMENT USED TO QUOTE WERE A DATED PREMISE AND BOTH BOXES
  #: REBOOTED OUT FROM UNDER THEM** (2026-10-08T01:56Z, when Ryan moved the boxes onto the
  #: LAN switch). It read "73 in this boot (since 2026-09-24T17:33:58Z; 68 on 09-24 during
  #: the 27B stand-in wedge, 5 on 09-25, none in the 8 days since), 170 in boot -1 and 1
  #: in boot -2 ... 15 distinct burst-MINUTES this boot". **Every one of those belongs to
  #: a boot that has ended**, and a reader checking a fresh zero against "73" is checking
  #: against a dead denominator -- the instrument computes live so nothing was broken, but
  #: the prose was a claim about a world that no longer existed. gx10-1 caught it in its
  #: own copy of the reasoning and the same staleness was here.
  #:
  #: RE-READ 2026-10-08T06:14:51Z on gx10-2, boot `@1791424561` = 2026-10-08T01:56:01Z:
  #: **1 NVRM line this boot, 1 distinct burst-minute, 1,422 kernel lines**; gx10-1 reads
  #: 1 in its own new boot. The 73/170/1 figures are the previous three boots and stay
  #: here as history, dated. **A BOOT ENDS THIS NOTE**: the next reader re-reads the two
  #: counts and re-dates this paragraph rather than reasoning from the numbers above, the
  #: same discipline the n-gram page-cache note carries at each engine swap.
  #:
  #: It is here so a zero in the window is read against a detector that HAS fired on this
  #: box: a zero from an instrument with no positive is not a control. **At 1 line in this
  #: boot that control is now WEAK** -- a window reading zero is barely informative
  #: against a base rate of one -- which is a reason to read the per-receipt row as the
  #: replay arm's detector and never as evidence about the engine, exactly as the rules
  #: already say.
  #:
  #: `-q -o cat` for the same reason as `nvrm_window`: without them an empty result counts
  #: as one line. Kept identical to that function's form so the two cannot drift.
  echo "nvrm-this-boot $(journalctl -k -q -o cat 2>/dev/null | grep -c NVRM)  kernel-lines $(journalctl -k -q -o cat 2>/dev/null | wc -l)  boot-start $(date -u -d "@$(boot_epoch)" +%FT%TZ)"
  echo "cgroup $(cat /proc/self/cgroup)"
  rcs=0
  #: **EVERY GATE'S EXIT BY NAME, AND HOW MANY THERE WERE** (ruled by the planning
  #: session 2026-10-13 on gx10-1's finding). `sum-of-exits 0` was a four-term sum
  #: on both boxes until this file grew a fifth gate, and then it was five terms
  #: here and four there under one name -- two different quantities a cross-box
  #: reader would have put side by side as one series. A sum also cannot say WHICH
  #: gate failed, and a reader who wants that has to find the `GATE` lines above.
  #: So the verdict line carries the term count and the per-gate exits, and the
  #: `sum-of-exits N` token is kept verbatim so anything already reading it still
  #: reads it.
  #:
  #: The order is EXECUTION order, which puts `test-overlay` after `test` rather
  #: than last as the ruling's example wrote it: a reader reconciling this line
  #: against the `GATE <g> exit N` lines above reads them in the order they ran,
  #: and two orders for one sequence is a trap for no gain. The names are what the
  #: ruling asked for; their sequence is this file's.
  gate_exits=""
  gate_count=0
  #: 647: red gates, and how many of them died on the NETWORK (`network_reading`).
  red_gates=0
  net_gates=""
  net_count=0
  #: **THE GATE LIST IS THE MODE'S** (brief 193 step 1). LIGHT is `make lint` and
  #: ONE `make test`; FULL is the five. `test-overlay` is nested inside the loop
  #: after `test`, so it follows automatically.
  #:
  #: WHAT A LIGHT GREEN DOES NOT COVER, said here rather than left to be inferred:
  #: the three test orders, the clock sweep at +30/+180/+400 days, the replay arm,
  #: and the 34 cv2 tests `make test` cannot collect. A span that touches any of
  #: those subjects classifies FULL by construction -- that is what the classifier's
  #: four triggers are for -- so LIGHT is not a judgement that they do not matter,
  #: it is a reading that this span cannot reach them.
  #: BOTH LISTS SPELLED ON A LINE OF THEIR OWN. The first version narrowed with
  #: `test "$MODE" = FULL || GATES="lint test"`, which hides one of the two
  #: literals inside a conditional -- and `test_THE_CENSUS_CALL_SITS_INSIDE_THE_
  #: GATE_LOOP` could then read only one gate list and `test_THE_MID_GATE_SAMPLER
  #: _BRACKETS_THE_GATE` could not check that EVERY mode runs the sampled gate.
  #: A list a reader (or a test) cannot find is the gate list back under the
  #: filesystem's control, one level up.
  if [ "$MODE" = FULL ] && [ "$PHASE" = window ]; then
    #: 421: THE WINDOW HOLDS ONLY WHAT NEEDS THE ENGINE DOWN -- the two replay
    #: invocations `make test` and `make test-orders` used to end in, run alone and
    #: in that order by `make test-replay`. Read out of this file and the Makefile:
    #: the replay set is the only `-m replay` collection in any gate, `test-clock`
    #: deselects it (`-m "not replay"`) and `test-overlay` is the cv2 SEV set, which
    #: is CPU and runs in the engine-free phase.
    GATES="test-replay"
    MAKE_VARS=()
  elif [ "$MODE" = FULL ]; then
    GATES="$FULL_GATES"
    #: 776: `test-orders` and the WHOLE-TREE `test-clock` LEFT THIS LIST. They run
    #: in the 09:30Z nightly on gx10-2 against origin/main
    #: (`tools/nightly_receipt.sh`); a FULL's clock gate is the span's own files (`make test-clock-span`),
    #: as a LIGHT land's has been since 348. ~3.5 h of an engine-free phase on gx10-2
    #: was those two gates' eight whole-suite runs.
    #: 421: the engine-free phase is the same gates with the replay invocation
    #: OMITTED -- `REPLAY_GATE=0` is read by `test` and inert for `lint` and
    #: `test-clock-span` -- so it can run with the engine live.
    if [ "$PHASE" = engine-free ]; then MAKE_VARS=(REPLAY_GATE=0); else MAKE_VARS=(); fi
  else
    GATES="lint test"
    #: **283 STEP 5: A LIGHT RECEIPT RUNS NO REPLAY**, and until this landing the two
    #: paragraphs above and the refusal at the top of this file SAID SO WHILE IT DID.
    #: `make test` is TWO pytest invocations -- the suite under `-m "not replay and not
    #: live"` and then the replay set ALONE -- so "LIGHT runs lint and one test: no
    #: replay arm, so no reason to stop an engine" was prose about a command that ran
    #: the replay arm against a LIVE engine on the one GPU. gates294 is the measured
    #: cost: red on two GPU arms outside a tools-only span, one SIGSEGV 139, 20 of 20
    #: in-window NVRM `NV_ERR_NO_MEMORY` lines with Tier A up.
    #:
    #: `REPLAY_GATE=0` is the Makefile's own knob and it omits the SECOND invocation
    #: only. The replays are not skipped by this repository, they are MOVED: the
    #: classifier sends every `perception/` path and every replay-marked test to FULL,
    #: where the engine is down by design, so a span that reached LIGHT is one the
    #: replay arm has nothing to say about. The omitted set is printed BY COUNT below.
    MAKE_VARS=(REPLAY_GATE=0)
  fi
  #: ========================================================================
  #: **647: THE uv CACHE, CHECKED BEFORE GATE 1. A GATE DOES NOT NEED THE INTERNET.**
  #: gates638c2 (gx10-1) lost three stages to a dropped uplink, two
  #: hours in: `test-overlay` and the body-wheel test both asked pypi.org for an
  #: index page and died on "dns error". Both now resolve `--offline` from the
  #: box's uv cache, so what they need is checked HERE, in the receipt's first
  #: seconds, by `make uv-cache-check` rehearsing the exact two resolutions
  #: offline into a temp dir. A gap REFUSES at exit 88 naming the piece and the one
  #: command that fills it -- never a red stage hours later. No retry, no mirror,
  #: no waiting for the network. Each piece is checked only where it is used: the
  #: wheel wherever `make test` runs (not the window phase, which runs `test-replay`
  #: alone), the cv2 overlay where `test-overlay` runs (FULL, not the window), and
  #: the perception replay's overlays wherever a replay arm runs (FULL outside the
  #: engine-free phase, whose REPLAY_GATE=0 omits it). `tools/window_receipt.sh`
  #: asks the same replay question BEFORE it stops the engine; this is the gates'
  #: own copy, so a hand-run FULL is covered too.
  #: NAMED LINE: `make uv-cache-check` is called here and nowhere else in this file.
  _uvc_wheel=1; _uvc_overlay=0; _uvc_replay=0
  [ "$GATES" = test-replay ] && _uvc_wheel=0
  [ "$MODE" = FULL ] && [ "$GATES" != test-replay ] && _uvc_overlay=1
  [ "$MODE" = FULL ] && [ "$PHASE" != engine-free ] && _uvc_replay=1
  {
    UVC_OUT=$(make uv-cache-check UV_CACHE_WHEEL=$_uvc_wheel UV_CACHE_OVERLAY=$_uvc_overlay UV_CACHE_REPLAY=$_uvc_replay 2>&1)
    UVC_RC=$?
    printf '%s\n' "$UVC_OUT" | sed 's/^/  /'
    if [ "$UVC_RC" -ne 0 ]; then
      _uvc_missing=$(printf '%s\n' "$UVC_OUT" | sed -n 's/^uv-cache: MISSING \([^ ]*\).*/\1/p' | paste -sd, -)
      _uvc_fill="cd $REPO && UV_PROJECT_ENVIRONMENT=${UV_PROJECT_ENVIRONMENT:-<the live venv>} UV_NO_SYNC=1 make uv-cache-fill"
      _uvc_line="REFUSED (exit 88): the uv cache lacks ${_uvc_missing:-a piece the offline stages need (make uv-cache-check exit $UVC_RC; its lines are above)}; fill it while online with: $_uvc_fill"
      echo "$_uvc_line"
      #: AND ON THE SCRIPT'S OWN STDOUT, so the caller's log (`tools/window_receipt.sh`'s
      #: "gates said:") carries the piece and the command, not only this receipt.
      echo "$_uvc_line" >&3
      echo "RECEIPT void $(date -u +%FT%TZ) exit 88 (the uv cache lacks what the offline stages need; no gate ran)"
      exit 88
    fi
  }
  #: fd 3 is the script's own stdout, for the refusal above only; closed before any
  #: gate so no gate's children (the mid-gate sampler) hold the caller's pipe open.
  exec 3>&-
  #: ========================================================================
  #: **THE SUBJECT SPLIT, ASSERTED BEFORE GATE 1** (results 218 §6.1's owed item,
  #: offered by gx10-1 2026-10-18T00:0xZ and built here because this file is shared
  #: test infrastructure: the landing wants a FULL receipt, and a FULL receipt on
  #: gx10-1 stops Tier A for ~58 minutes while one here stops nothing of the
  #: robot's.)
  #:
  #: `make test` is `$(UV) run pytest` and sets no `PYTHONPATH`, so from a worktree
  #: the live venv's editable `.pth` ABSOLUTE paths win and the gates run THIS
  #: tree's tests against the LIVE tree's code. gx10-1's gates219 attempt 1 is the
  #: measured case: every failure an `ImportError` for a name its branches add,
  #: naming `/home/ryan/Repos/Hexapod/brain/src/brain/mind_loop/presence.py` --
  #: the live tree's path, from a worktree receipt. **"My change is broken" and "my
  #: tests never met my change" are the same red**, and only this reading tells
  #: them apart. It is the FIFTH instance of "a check whose soundness depends on
  #: where it runs and never says so" (CLAUDE.md, 2026-10-17); four of the five
  #: would have been caught by these lines.
  #:
  #: **IT ASSERTS AND DOES NOT REPAIR.** Setting `PYTHONPATH` here would change what
  #: every gate runs, which is a bigger claim than a receipt should make on its own
  #: authority; the repair belongs in the caller that chose the worktree
  #: (`tools/window_receipt.sh:744-745` already has it right -- this read `:272-273` until 2026-10-25,
  #: a line number from the UNTRACKED 423-line copy, unrelated in every tracked revision). A receipt's job is to refuse to certify a tree it is not actually testing.
  #:
  #: **AND IT PRINTS ITS DENOMINATOR**, because `grep -qv` over the printed lines
  #: passes when FEWER LINES ARE PRINTED THAN THERE ARE PACKAGES: two of four, both
  #: inside, reads clean (gx10-1, 2026-10-16, measured under the GNU grep a receipt
  #: actually gets). Four and not three: a brief on 2026-10-02 named three src dirs
  #: and `mind` resolved to the live tree.
  #:
  #: On gx10-2, where the receipt runs in the main checkout, this passes every
  #: time -- which is why it is DRIVEN RED by an arm with a stubbed interpreter
  #: (`IMPORT_SITE_PY`) rather than trusted for passing here. A guard that cannot
  #: fail succeeds loudly while measuring nothing.
  #: ========================================================================
  #: **NOT APPLICABLE IS A STATE WITH A NAME, not a silence**, and the condition is
  #: ALL FOUR src dirs, not one. A planted or sandboxed root (every arm in
  #: `tests/test_four_gates.py` is one) has no packages to resolve, so there is no
  #: subject here and the line says so with the count it found.
  #:
  #: The first cut tested `brain/src` alone and refused nine arms, because the
  #: sandbox plants `brain/src/brain/` for the grid arms and nothing else: a
  #: one-member test for a four-member precondition, which is the DENOMINATOR fault
  #: in the guard whose whole point is printing a denominator. Caught by running the
  #: suite rather than by reading the patch, 20 minutes after writing the same
  #: lesson into `tests/test_push_gate.py`.
  isp_dirs=0
  for _p in brain perception mind body; do
    test -d "$REPO/$_p/src" && isp_dirs=$(( isp_dirs + 1 ))
  done
  if [ "$isp_dirs" -ne 4 ]; then
    echo "import-site NOT APPLICABLE: $isp_dirs of 4 src dirs under $REPO --" \
         "this tree is not a checkout of this repo, so there are no packages" \
         "to resolve and the gates below are not about them."
  else
  ISP_PY=""
  for _cand in "${IMPORT_SITE_PY:-}" "$REPO/.venv/bin/python" \
               "${UV_PROJECT_ENVIRONMENT:-/nonexistent}/bin/python" \
               "$(command -v python3 2>/dev/null)"; do
    if [ -n "$_cand" ] && [ -x "$_cand" ]; then ISP_PY="$_cand"; break; fi
  done
  if [ -z "$ISP_PY" ]; then
    echo "IMPORT-SITE UNREAD: no interpreter found (tried IMPORT_SITE_PY," \
         "\$REPO/.venv/bin/python, \$UV_PROJECT_ENVIRONMENT/bin/python, python3)."
    echo "  THIS IS NOT A PASS: the gates below may be testing another tree."
    exit 95
  fi
  isp_out=$("$ISP_PY" -c 'import brain, perception, mind, body
for m in (brain, perception, mind, body):
    print(m.__name__, m.__file__)' 2>&1)
  printf '%s\n' "$isp_out" | sed 's/^/  IMPORT-SITE /'
  echo "  IMPORT-SITE interpreter $ISP_PY"
  isp_seen=$(printf '%s\n' "$isp_out" | grep -c "^[a-z]* /" || true)
  isp_inside=$(printf '%s\n' "$isp_out" | grep -c "^[a-z]* $REPO/" || true)
  echo "import-site: $isp_inside of $isp_seen resolved inside $REPO, 4 expected"
  if [ "$isp_seen" -ne 4 ] || [ "$isp_inside" -ne 4 ]; then
    echo "REFUSING BEFORE GATE 1: the gates would not be testing this tree."
    echo "  $isp_inside inside, $isp_seen examined, 4 expected, tree $REPO"
    echo "  A package resolving elsewhere means \`make test\` collects THIS tree's"
    echo "  tests and runs them against that one -- green or red, the receipt would"
    echo "  certify a tree nobody built. The caller sets PYTHONPATH over this tree's"
    echo "  four src dirs (brain, perception, mind, body) and runs again."
    exit 95
  fi
  fi

  #: 821: THE TEST STEP'S ENVIRONMENT IS BUILT BY THE ONE FUNCTION THE LAND USES
  #: (`gate_test_env`, tools/gate_room.sh), and printed. A receipt passes no
  #: guards (its caller sets them and the import-site check above asserts them);
  #: what the builder adds is that the receipt never inherits the land's rerun ask.
  gate_test_env receipt
  gate_test_env_line receipt
  for g in $GATES; do
    #: THE CENSUS BEFORE EVERY GATE (brief 161). Non-zero is a VOID and not a red, so
    #: it exits 97 here and runs no further gate; the engine restart on a 97 is the
    #: CALLER's, exactly as line 18 says of the stop.
    census before "$g" || exit 97
    s=$(date -u +%FT%TZ)
    #: THE POSITIVE CONTROL, SAMPLED INSIDE THE GATE (task 162 item 2). Backgrounded
    #: BEFORE `make` so it cannot race the gate's start; collected after it.
    midgate_start "$g"
    #: `${MAKE_VARS+...}` AND NOT A SECOND CALL SITE: a `make` line per mode is how a
    #: gate list and a gate command drift apart, and this file already keeps both mode
    #: lists on lines of their own for exactly that reason. The variable override is
    #: inert for every target that does not read it (`make lint REPLAY_GATE=0` is
    #: `make lint`), so one line carries both modes. 283 step 5.
    env "${GATE_TEST_ENV[@]}" make "$g" ${MAKE_VARS+"${MAKE_VARS[@]}"} >"$DIR/$g.log" 2>&1
    rc=$?
    rcs=$(( rcs + rc ))
    gate_exits="$gate_exits $g $rc"
    gate_count=$(( gate_count + 1 ))
    echo "GATE $g exit $rc  $s -> $(date -u +%FT%TZ)"
    network_mark "$g" "$rc" "$DIR/$g.log"
    #: A VOID HERE STOPS THE RECEIPT, as a pre-gate census void does: if our own pytest
    #: was never seen mid-gate, no census in this receipt can be read.
    midgate_finish "$g" || exit 97
    census after "$g"
    echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/$g.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/$g.log")"
    grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/$g.log" | tail -4 | sed 's/^/  /'
    if [ "$g" = "test-clock" ] || [ "$g" = "test-clock-span" ]; then
      grep -E '^=== \+|artefact|known|no literal|CALENDAR|NETWORK|clock arm|test-clock-span' "$DIR/$g.log" | sed 's/^/  CLOCK /'
      for d in 30 180 400 edge; do cp -f /tmp/test-clock.$d.log "$DIR/test-clock.$d.log" 2>/dev/null; done
    fi
    #: **WHAT THE `test` GATE DID NOT COLLECT, AND THEN THE GATE THAT COLLECTS IT.**
    #:
    #: A module-level `pytest.importorskip` raises during COLLECTION, so the file's
    #: test functions are discovered by nobody and the summary line above cannot
    #: mention them: `tests/rules/test_perception_sev.py`'s 34 were outside every
    #: total either box ever quoted -- 8,121 through 8,269 -- and the file showed up
    #: as a single entry in a `-rs` listing nobody was running (CLAUDE.md,
    #: 2026-10-13; task 160 Part A).
    #:
    #: **THE CENSUS COMES FROM THE TREE, NOT FROM THIS LOG, and that corrects the
    #: brief's own mechanism.** 160 A.2 said to count the skips by their
    #: `SKIPPED [1] <file>:NN` form in the gate log. That form is NOT THERE: the
    #: suite runs under `-q` with no `-rs` (`pyproject.toml`'s addopts), and
    #: `grep -c '^SKIPPED' test.log` is 0 on every receipt this box has taken --
    #: a parser for it would have read 0 for ever and reported "no module skipped"
    #: on a run that collected none of the 34, which is the fault the line exists
    #: to end, rebuilt one layer up. `tools/module_level_skips.py` walks the AST
    #: instead, and the question it answers is a property of the tree plus the
    #: interpreter rather than of the log's verbosity.
    #:
    #: **RUN WITH THE VENV'S PYTHON, because the answer depends on the venv.** A
    #: declared file stops collection only where its module is MISSING: under
    #: `.venv/bin/python` this box reads 34 uncollected (cv2) and 17 collected
    #: (numpy, websockets); a bare `python3` reads 51 uncollected, also correctly,
    #: about a different interpreter. The tool prints `sys.executable` beside its
    #: numbers so the two readings can never be quoted as one.
    #:
    #: `MODULE_SKIP_ROOT` is the test's handle for the NEGATIVE arm (a tree with no
    #: such file), the real `tests/` being the default: a check only ever shown a
    #: tree containing the thing it looks for has never had its zero read.
    if [ "$g" = "test" ]; then
      #: **THE INTERPRETER IS RESOLVED, NOT ASSUMED, AND NOT FINDING ONE IS LOUD.**
      #: This read `"$REPO/.venv/bin/python"` unconditionally. That path exists in
      #: the MAIN CHECKOUT and NOT IN A WORKTREE -- and every receipt on gx10-1 is
      #: taken from a worktree, so on this box the line produced NOTHING and its
      #: absence was a MISSING LINE rather than an error (found on gx10-1's rebase
      #: of 161 onto 160, 2026-10-13: two of 160's own arms red, the receipt
      #: otherwise green). `2>&1 | sed` also hands the exit status to `sed`, so a
      #: failure here can never reach `$rcs`; that is deliberate for a reading,
      #: and it is exactly why the reading must announce its own absence.
      #:
      #: A fallback is SAFE here only because the tool prints its own
      #: `sys.executable` beside its numbers: `.venv/bin/python` reads 34
      #: uncollected on this box and a bare `python3` reads 51, both correctly and
      #: about different environments, and the printed interpreter is what stops
      #: the two being quoted as one. `MODULE_SKIP_PY` is the test's handle, the
      #: same role `MODULE_SKIP_ROOT` plays for the tree, so an arm can pin the
      #: interpreter instead of inheriting whichever the box happens to resolve.
      MLS_PY=""
      for _cand in "${MODULE_SKIP_PY:-}" "$REPO/.venv/bin/python" \
                   "${UV_PROJECT_ENVIRONMENT:-/nonexistent}/bin/python" \
                   "$(command -v python3 2>/dev/null)"; do
        if [ -n "$_cand" ] && [ -x "$_cand" ]; then MLS_PY="$_cand"; break; fi
      done
      if [ -n "$MLS_PY" ]; then
        "$MLS_PY" "$REPO/tools/module_level_skips.py" --receipt \
          --root "${MODULE_SKIP_ROOT:-$REPO/tests}" 2>&1 | sed 's/^/  /'
      else
        echo "  module-skips UNREAD: no interpreter found (tried MODULE_SKIP_PY," \
             "\$REPO/.venv/bin/python, \$UV_PROJECT_ENVIRONMENT/bin/python," \
             "python3). THIS IS NOT A ZERO AND NOT A CLEAN TREE: the collection" \
             "census did not run."
      fi
      #: **THE LIVE SET, NAMED OUT OF SCOPE BY COUNT** (task 204; 162 ruled
      #: it). The 11 `live` tests are DESELECTED BY NAME in every mode now
      #: (`Makefile`'s `-m "not replay and not live"`), so LIGHT and FULL
      #: certify the same set. Before 204 nothing deselected them: they
      #: skipped themselves when the tier was down, and a FULL receipt stops
      #: Tier A before its gates -- so they had never run inside one, and
      #: LIGHT, which stops nothing, ran them against the robot's serving
      #: engine and wrote their output into the tracked tree.
      #:
      #: The COUNT is printed rather than the fact, because "deselected" with
      #: no number is the same sentence whether 11 or 0 were held back, and a
      #: marker that silently stopped matching would read as a clean receipt.
      #: Taken from pytest's own summary line, and UNREAD is said out loud
      #: when the line is not there -- an absent count is not a zero.
      #:
      #: **THE FIRST SUMMARY, NOT THE LAST, AND THE REST NAMED** (corrected
      #: 2026-10-16, gates204c, by the line's own author). `make test` runs
      #: TWO pytest invocations -- the main suite under `-m "not replay and
      #: not live"`, then the replay set ALONE under `-m replay` -- so this
      #: log carries two summary lines and the second deselects everything
      #: that is not a replay (9,016 on that run against the 13 wanted). A
      #: `tail -1` read the replay invocation's figure and printed it as the
      #: live set's. It went unseen on the first run because gates204b was
      #: RED: `make` stopped at the failing main suite and never reached the
      #: replay invocation, so the only reading anyone had checked was the
      #: one a red tree produces, and the number was right for the wrong
      #: reason. An instrument whose correct output depends on an EARLIER
      #: gate failing is the shape this receipt exists to refuse.
      #:
      #: So: the gate's FIRST pytest is the one this line is about, and
      #: every later invocation's figure is printed beside it rather than
      #: dropped, because a number silently chosen from a set of two is how
      #: this happened.
      _desel_all=$(grep -oE '[0-9]+ deselected' "$DIR/$g.log" 2>/dev/null)
      _desel=$(printf '%s\n' "$_desel_all" | grep -E '^[0-9]' | head -1)
      _desel_n=$(printf '%s\n' "$_desel_all" | grep -cE '^[0-9]' || true)
      _desel_rest=$(printf '%s\n' "$_desel_all" | grep -E '^[0-9]' | tail -n +2 \
                    | tr '\n' ';' | sed 's/;$//; s/;/; /g')
      if [ -n "${_desel:-}" ]; then
        #: **BOTH NUMBERS, because the deselected total is NOT the live set's
        #: size** and the first reader of this line subtracted the wrong way
        #: (gx10-1, 2026-10-16, within the hour, about to assert 11 against a
        #: line that prints 13). The expression deselects two terms -- `live`
        #: AND `replay` -- so the total is their sum, and a reader who wants
        #: the live set has to be told which part is which rather than left
        #: to infer it from a name. `tests/test_four_gates.py` ties the total
        #: to the two collections, so the NUMBER fails on a renamed marker
        #: rather than printing a plausible figure.
        echo "  live-set OUT OF SCOPE: $_desel by \`-m \"not replay and not live\"\`" \
             "on this gate's FIRST pytest -- that total is the LIVE set PLUS the" \
             "replay-marked tests, not the live set alone; so LIGHT and FULL" \
             "certify the same set, and \`make test-live\` runs the live set on" \
             "purpose with the engine up (162)"
        if [ "${_desel_n:-0}" -gt 1 ]; then
          echo "  live-set: this gate ran $_desel_n pytest invocations that" \
               "deselected something. The count above is the FIRST one's; the" \
               "later ones deselect by their OWN expressions ($_desel_rest) and" \
               "are not the live set -- \`make test\` runs the replay set alone" \
               "after the main suite, which deselects everything that is not a" \
               "replay. Printed because a figure silently chosen from several is" \
               "how this line was wrong at gates204b and 204c."
        fi
      else
        echo "  live-set UNREAD: no 'N deselected' in $g.log. THIS IS NOT A ZERO:" \
             "the selector may have stopped matching, which would put the live" \
             "tests back inside the receipt against the serving engine."
      fi
      #: ---- **THE ENGINE-DEPENDENT SET, NAMED SKIPPED WHERE ITS SUBJECT IS ABSENT** (323)
      #:
      #: The two lines above say the live set is OUT OF SCOPE for this receipt and
      #: runnable on purpose by `make test-live` with the engine up. On a box where
      #: `docker inspect` does not resolve the container, that second half names a
      #: command with nothing to send to: the set is held back for a SECOND reason,
      #: and a receipt silent about it reads exactly like gx10-1's, where the only
      #: reason is the selector.
      #:
      #: It is a SEPARATE LINE and the OUT OF SCOPE wording above is untouched: that
      #: line's count is what 162, 204 and 204c pinned, and widening it would put two
      #: readings in one sentence -- which is the whole family of fault this receipt
      #: exists to refuse.
      #:
      #: BOX-DEPENDENT BY DESIGN. This line differs between gx10-1 and gx10-2 because
      #: the boxes differ; it is a reading, not a constant, and the evidence that
      #: produced it travels with it.
      if [ "$ENGINE_HERE" = yes ]; then
        echo "  live-set engine: PRESENT on this box ($ENGINE_WHY), so the set above is" \
             "held back by the SELECTOR alone and \`make test-live\` can run it for real" \
             "with the engine up (162)."
      else
        echo "  live-set SKIPPED: no engine on this box -- $ENGINE_WHY. The \`live\` tests" \
             "SEND REQUESTS to the serving engine (\`make test-live\` is" \
             "\`pytest -q -m live --live\`), so on this box they are skipped for want of" \
             "a SUBJECT and not only by the selector: there is nothing here to send to," \
             "and no run of this receipt on this box can ever cover them. THIS RECEIPT" \
             "MAKES NO CLAIM ABOUT THE LIVE SET. On a box where the container resolves" \
             "the same line reads PRESENT, and the asymmetry is the point."
      fi
      #: ---- **THE REPLAY SET, NAMED BY COUNT, IN WHICHEVER STATE IT IS IN** (283 step 5)
      #:
      #: The live-set lines above are the pattern: a set held back by a receipt is named
      #: with its SIZE, because "deselected" or "omitted" with no number is the same
      #: sentence whether six tests or none were held back. This one has two states and
      #: both are printed, since a LIGHT verdict silent about the replays reads exactly
      #: like a FULL one -- which is how the pre-283 refusal above could say "LIGHT runs
      #: no replay arm" for 36 days while LIGHT ran it.
      #:
      #: `grep -m1`, not a pipe into `head`: an exit through a pipe is the last command's
      #: (CLAUDE.md), and although nothing here gates on it, a reader cannot tell which.
      if [ "$PHASE" = engine-free ]; then
        _rep=$(grep -m1 -oE '^[0-9]+/[0-9]+ tests collected' "$DIR/$g.log" || true)
        echo "  replay-set IN THE WINDOW PHASE: ${_rep:-<no 'N/M tests collected' line: UNREAD, not zero>}," \
             "COLLECTED AND NOT RUN HERE (REPLAY_GATE=0, 421). This is the ENGINE-FREE phase:" \
             "the engine is live, so the replay arms run in this tree's window phase" \
             "(\`make test-replay\`, the engine stopped) and nowhere else."
      elif [ "$MODE" = LIGHT ]; then
        _rep=$(grep -m1 -oE '^[0-9]+/[0-9]+ tests collected' "$DIR/$g.log" || true)
        if [ -n "${_rep:-}" ]; then
          echo "  replay-set OUT OF SCOPE: $_rep, COLLECTED AND NOT RUN (REPLAY_GATE=0," \
               "283 step 5). LIGHT stops nothing, so the replay arm would compete with" \
               "the live engine for the one GPU and red on an allocation failure the" \
               "span did not cause (gates294). The classifier sends every perception/" \
               "path and every replay-marked test to FULL, where the engine is down by" \
               "design, so this span is one the replay arm has nothing to say about;" \
               "\`make test\` by hand (REPLAY_GATE=1) still runs it."
        else
          echo "  replay-set UNREAD: no 'N/M tests collected' line in $g.log. THIS IS" \
               "NOT A ZERO AND NOT A CLEAN OMISSION: the LIGHT path omits the replay" \
               "invocation and prints the set's SIZE in its place, so a missing count" \
               "means that collection did not run or the \`replay\` marker stopped" \
               "matching -- the omission is unmeasured, which is the state this line" \
               "exists to make visible."
        fi
      else
        #: **AND WHETHER IT REALLY STOPPED ONE** (323). "this receipt is FULL,
        #: which stops the engine before its gates" is FALSE on a box with no
        #: container: nothing was stopped, because there was nothing to stop. The
        #: arm RAN either way -- that part is unchanged -- but the reason it was
        #: unopposed on the GPU is different, and a receipt that states the wrong
        #: one is a published claim about an outage that never happened.
        if [ "$ENGINE_HERE" = yes ]; then
          echo "  replay-set IN SCOPE: this receipt is $MODE, which stops the engine" \
               "before its gates, so \`make test\`'s SECOND invocation ran the replay arm" \
               "for real; its own summary line is among those above and the whole log is" \
               "at $DIR/$g.log."
        else
          echo "  replay-set IN SCOPE, NO ENGINE ON THIS BOX: this receipt is $MODE, so" \
               "\`make test\`'s SECOND invocation ran the replay arm for real and its" \
               "summary line is among those above ($DIR/$g.log). It did NOT run inside an" \
               "engine outage: $ENGINE_WHY, so nothing was stopped before these gates and" \
               "the arm had no live engine to compete with for the GPU in the first place." \
               "The gates241b/gates294 hazard the outage exists for cannot arise here;" \
               "the NVRM count above remains the replay arm's own detector and never" \
               "evidence about an engine."
        fi
      fi
      #: ---- WHAT THIS GATE PROVED, PER FILE IN THE SPAN (246 step 6)
      #:
      #: **MEASURED AT gates251: a FULL receipt could not answer the question it was
      #: TAKEN for.** `pytest -q` prints no test names, so the gate above proves the
      #: suite at SUITE granularity and nothing finer; gates251 was taken to show
      #: `tests/test_four_gates.py` green with the engine down and could not give that
      #: file's own figure. A receipt that cannot answer its own motivating question is
      #: a receipt somebody re-runs.
      #:
      #: SO THE SPAN'S OWN TEST FILES GET A LINE EACH, from their own invocation, after
      #: the suite. Scoped to the span -- not the tree -- because the question is always
      #: about what this landing changed; re-running 10,478 tests per file to answer it
      #: would cost an hour to say what one line can.
      #:
      #: NO `-rs` HERE. The skip-reason half is 280 step 5's, on gx10-1, and two boxes
      #: adding the same flag to the same gate is the duplicate this box raised on
      #: 2026-10-25. This step adds the passed/failed line and nothing else.
      _span_tests=$(git -C "$REPO" diff --name-only origin/main...HEAD -- 'tests/*' 2>/dev/null)
      if [ -z "$_span_tests" ]; then
        echo "  per-file: the span changes no file under tests/, so there is nothing to"
        echo "  report per file. NOT ZERO TESTS -- no test FILE in the span."
      else
        #: THE `uv` IS THE MAKEFILE'S OWN, ASKED FOR RATHER THAN RE-SPELLED. The gate
        #: above ran `make test`, so a per-file run must use the interpreter the suite
        #: used or it is not reporting on the same thing. `command -v uv ||
        #: $HOME/.local/bin/uv` is the Makefile's rule, and copying it here would be a
        #: second speller of a one-line fact; `--eval` asks the Makefile for its own.
        _uv=$(make --no-print-directory -s -C "$REPO" --eval='print-uv:;@echo $(UV)' print-uv 2>/dev/null)
        if [ -z "$_uv" ] || [ ! -x "$_uv" ]; then
          #: AN INSTRUMENT THAT COULD NOT RUN SAYS SO AND DOES NOT PRINT A ZERO.
          echo "  per-file UNREAD: could not resolve UV from the Makefile (got" \
               "'${_uv:-}'), so no per-file figure was taken. THIS IS NOT A PASS."
        else
          echo "  per-file: $(printf '%s\n' "$_span_tests" | grep -c .) test file(s) in" \
               "the span, each in its own invocation after the suite:"
          while read -r _tf; do
            [ -n "$_tf" ] || continue
            #: A FILE THE SPAN DELETED IS STILL IN THE DIFF. Say so, rather than let
            #: pytest's "file or directory not found" read as a failing test file.
            if [ ! -f "$REPO/$_tf" ]; then
              echo "    per-file $_tf: NOT IN THIS TREE (the span deletes or renames it)"
              continue
            fi
            _pf=$(PYTHONFAULTHANDLER=1 "$_uv" run pytest -q "$_tf" 2>&1 \
                  | grep -E '[0-9]+ (passed|failed|error)' | tail -1)
            echo "    per-file $_tf: ${_pf:-UNREAD (no summary line)}"
          done <<EOF_SPAN
$_span_tests
EOF_SPAN
        fi
      fi
      #: **THE FIFTH STEP: the overlay's own invocation, its own log, its exit in
      #: the sum.** Ruled by the planning session (160 A.2) conditional on A.1
      #: being green, and A.1 was: 34 passed in 26.67 s at `e48295b8`, cv2 5.0.0
      #: out of the uv cache with no download (`uv` installed 2 packages in 9 ms).
      #:
      #: It is NOT added to `make test`, deliberately. The Makefile's comment at
      #: :43-50 is the reason: `make test` is the bare-venv mode, and an overlay
      #: applied wider than the tool that needs it hides exactly the tests that
      #: must not use it -- results 106:1576-1590 is that fault, where both sides
      #: of a whole-tree diff were run under cv2 and agreed about the wrong
      #: environment. So the bare mode stays bare and the RECEIPT takes both.
      #:
      #: **`sum-of-exits` NOW SUMS FIVE EXITS, NOT FOUR.** The name is unchanged
      #: and the meaning is not, which CLAUDE.md says to say out loud rather than
      #: leave for a reader to discover: the `GATE test-overlay exit N` line below
      #: is what makes the new term legible, and results 160 records the receipt
      #: at which the meaning turned.
      #: **THE FIFTH GATE GETS ITS OWN CENSUS (brief 161, after 160's rebase).**
      #: The loop's `census before "$g"` fired before `make test`, which is seven
      #: minutes earlier -- so without this line the fifth gate would be the one
      #: gate with no census immediately before it, which is exactly the hole 161
      #: exists to close. It is a GATE by every test this file applies: it has a
      #: `GATE ... exit` line, its status enters `$rcs`, and it increments
      #: `gate_count`. A text merge of 160 and 161 is clean here and still leaves
      #: this gap, which is why it is asserted in `test_four_gates.py` by a count
      #: over the gates rather than by a pin on one call.
      #: **AND NOT IN LIGHT**: `make test-overlay` is the fifth gate, which LIGHT
      #: does not run. A span touching the file it exists for (a column-0
      #: importorskip) classifies FULL, so this is unreachable in LIGHT by the
      #: classifier's own fourth trigger rather than only by this line.
      test "$MODE" = FULL || continue
      census before test-overlay || exit 97
      s5=$(date -u +%FT%TZ)
      make test-overlay >"$DIR/test-overlay.log" 2>&1
      rc5=$?
      rcs=$(( rcs + rc5 ))
      gate_exits="$gate_exits test-overlay $rc5"
      gate_count=$(( gate_count + 1 ))
      echo "GATE test-overlay exit $rc5  $s5 -> $(date -u +%FT%TZ)"
      network_mark test-overlay "$rc5" "$DIR/test-overlay.log"
      census after test-overlay
      echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/test-overlay.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/test-overlay.log")"
      grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/test-overlay.log" | tail -2 | sed 's/^/  /'
    fi
  done
  #: ========================================================================
  #: **821: THE LAND'S ENVIRONMENT, ONCE, WHEN THE SPAN TOUCHES THE LAND PATH.**
  #: 818's arms asserted the land's rerun ask ABSENT: green here, where the receipt
  #: does not set it, and red in every land, where `push_gate.sh --land` does. Where
  #: the two environments must differ (the rerun ask), a FULL receipt of a span that
  #: changes a land-path file (`GATE_LAND_PATH`, tools/gate_room.sh) runs
  #: `tests/test_push_gate.py` and the span's own gate test files once more under
  #: `gate_test_env land`, before the push: its own gate, `land-env`, in the sum.
  #: A span that touches none adds no gate and says so; the window phase (the
  #: engine down) runs only the replay set and never this.
  if [ "$MODE" = FULL ] && [ "$PHASE" != window ]; then
    if ! le_touched=$(gate_land_path_touched "$REPO"); then
      echo "land-env NOT APPLICABLE: no origin/main in $REPO, so the span cannot be read"
    elif [ -z "$le_touched" ]; then
      echo "land-env none -- the span changes no land-path file ($GATE_LAND_PATH), so no gate runs under the land's environment"
    else
      # shellcheck disable=SC2086
      le_tests=$(gate_land_env_tests "$REPO" $le_touched | paste -sd' ' -)
      echo "land-env: the span changes $(printf '%s\n' "$le_touched" | paste -sd' ' -); running $le_tests under the land's environment"
      gate_test_env land
      gate_test_env_line land
      census before land-env || exit 97
      s6=$(date -u +%FT%TZ)
      env "${GATE_TEST_ENV[@]}" make land-env LAND_ENV_TESTS="$le_tests" >"$DIR/land-env.log" 2>&1
      rc6=$?
      rcs=$(( rcs + rc6 ))
      gate_exits="$gate_exits land-env $rc6"
      gate_count=$(( gate_count + 1 ))
      echo "GATE land-env exit $rc6  $s6 -> $(date -u +%FT%TZ)"
      network_mark land-env "$rc6" "$DIR/land-env.log"
      census after land-env
      echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/land-env.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/land-env.log")"
      grep -E '^FAILED |^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/land-env.log" | tail -6 | sed 's/^/  /'
      gate_test_env receipt
    fi
  fi
  dirty_lines after
  NVRM_IN=$(journalctl -k -q -o cat --since "$WSTART" 2>/dev/null | grep -c NVRM)
  echo "nvrm-in-window $NVRM_IN  (window $WSTART -> now)"
  #: SELF-CHECKING ON A ZERO (gx10-1's rule, built in rather than remembered): on 0 it
  #: prints the window's TOTAL kernel lines, so a zero over an empty window -- a broken
  #: bound -- is distinguishable from a zero over a quiet one.
  echo "  $(nvrm_window "$WSTART" in-window)  (the window's own denominator; an idle box legitimately logs none)"
  if [ "$NVRM_IN" = "0" ]; then
    #: **THE ZERO-CHECK NEEDS A KNOWN-NONEMPTY BOUND, or it cannot discriminate either.**
    #: My first version printed the window's own kernel-line count and said "0 here means
    #: the BOUND is broken" -- but an idle box logs no kernel lines in 47 minutes, so 0 is
    #: ambiguous between a broken bound and a quiet kernel, which is the very ambiguity the
    #: line exists to resolve (gates1394 printed exactly that 0). So it also counts with
    #: the SAME `--since` mechanism over a span that MUST have lines (since boot): if that
    #: reads 0, the mechanism is broken; if it reads non-zero, the in-window 0 is real.
    #: **THIS LINE WAS THE LAST ONE STILL ON THE BARE FORM, and it is the line the
    #: whole block exists for** -- found 2026-10-08 by `tests/test_four_gates.py`'s new
    #: one-form pin, two days after `-q -o cat` reached `nvrm_window` and the receipt's
    #: rows. The receipt printed the proof on two adjacent lines of one run:
    #: `in-window nvrm=0 kernel-lines=0` from the fixed reader beside
    #: `nvrm-zero-check: 1 kernel lines in-window` from this one -- THE SAME WINDOW read
    #: as 0 by one form and 1 by the other, so the check that distinguishes "quiet" from
    #: "no window at all" could not have fired. The same fix a third time, in the place
    #: that mattered most.
    #:
    #: And the since-boot bound now comes from `boot_epoch` rather than
    #: `date -u -d "$(uptime -s)"`, which reads this box's LOCAL time as UTC and lands
    #: seven hours before the boot.
    echo "  nvrm-zero-check: $(journalctl -k -q -o cat --since "$WSTART" 2>/dev/null | wc -l) kernel lines in-window; $(journalctl -k -q -o cat --since "@$(boot_epoch)" 2>/dev/null | wc -l) since boot by the SAME --since mechanism (non-zero there means the bound works and the window really was quiet)"
  fi
  echo "gpu $(nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader 2>/dev/null | head -1)"
  if [ "$net_count" -gt 0 ]; then
    echo "network: NETWORK in$net_gates -- $net_count of $red_gates red gate(s) died on name resolution or an unreachable index$([ "$net_count" -eq "$red_gates" ] && echo ', so this receipt exits 87, NETWORK, not RED' || echo '; the others are red on their own account, so this receipt is RED')"
  fi
  echo "RECEIPT end $(date -u +%FT%TZ) sum-of-exits $rcs over $gate_count gates:$gate_exits"
} > "$DIR/receipt.txt" 2>&1

#: **THE SCRIPT EXITS NON-ZERO ON A RED RECEIPT, AND UNTIL 2026-10-12 IT DID NOT.**
#: The block above is the last statement in the file, so the exit status was the
#: status of its final `echo` -- 0, always, whatever the four gates did. So
#: `four_gates.sh && push` would PUBLISH A RED TREE, and the red receipt of
#: 2026-10-10 logged `sum-of-exits 2` beside a launcher reading `EXIT 0`
#: (gx10-1's find).
#:
#: **A 97 IS A VOID AND A 1 IS A RED, AND A CHAINER ON `!= 0` CANNOT TELL THEM
#: APART.** That is the same shape as the fault above with the sign reversed: the
#: number carries a distinction the chainer discards. A RED means the tree is
#: wrong; a VOID means THE MEASUREMENT IS WORTHLESS and says nothing about the
#: tree -- another pytest was on the box, so no gate's result can be attributed.
#: A void must therefore reach a push gate as neither a pass nor a failure, and
#: the discriminator is the `VOID:` line in the receipt, exactly as
#: `sum-of-exits N over K gates` is the discriminator for the sum. A reader who
#: has only the exit code cannot reconstruct which it was.
#:
#: **THE EXIT IS NOT A SECOND WITNESS, and the `sum-of-exits` line stays the
#: record.** CLAUDE.md carried "nothing chains on the exit" as an interim rule
#: until this landed, and the correction is not a swap of which number is
#: authoritative: the status is COMPUTED FROM `$rcs` and the line is PRINTED
#: FROM `$rcs`, so they are one instrument with two spellings and they go clean
#: together -- chaining on the exit guards against a chainer that forgets to
#: parse, and against a miscounted `$rcs` it guards nothing (gx10-1's reading,
#: 2026-10-13, which is the shared-input rule: agreement between two readings
#: of one quantity is not corroboration). The line is what a reader wants
#: because it NAMES THE GATE that failed; the exit is what a chainer needs
#: because it cannot be read past. Neither is a check on the other, and as of
#: 2026-10-13 no red receipt has been taken since the fix, so the new exit has
#: four green observations and zero discriminating ones.
#:
#: It is this file's own subject pointed at itself. Every other instrument here
#: was built so that no state of the box could leave it silently zero -- the
#: `-q -o cat` on each `journalctl` so an empty window cannot count as one line,
#: the since-boot denominator printed beside every NVRM row, the per-gate
#: `anchored-FAILED` counts -- and the status the whole script reports was
#: downstream of an `echo`. No state of the gates could have made it different,
#: which is the one question this repo now asks of every reading.
#:
#: **IT IS 1 ON ANY FAILURE RATHER THAN THE SUM, BECAUSE A SUM CAN WRAP TO 0.**
#: `exit` truncates to its low 8 bits (POSIX), so `exit 256` reports 0: four
#: gates exiting 64 each would sum to exactly 256 and report success. `make`
#: returns 2 here, so the arithmetic is not reachable today, and a status that
#: CAN report success on a failure is exactly what is being fixed -- it would be
#: the same bug with a narrower input range. The exact sum stays readable on the
#: `sum-of-exits` line, which is the record; this is the one-bit answer a chainer
#: needs, and the two cannot disagree because the line is printed from `$rcs` and
#: this is computed from it.
#:
#: **647: 87 WHEN EVERY RED GATE DIED ON THE NETWORK.** Still non-zero -- nothing
#: publishes -- but a reader of the unit's exit no longer reads a dropped uplink as
#: the change's fault. One red gate of its own and the receipt is 1, RED, with the
#: network gates still labelled on their `NETWORK <gate>:` lines.
if [ "$rcs" -ne 0 ] && [ "$red_gates" -gt 0 ] && [ "$net_count" -eq "$red_gates" ]; then
  exit 87
fi
test "$rcs" -eq 0 || exit 1
#: 661b-2: the one place this gate is GREEN -- every gate above returned zero.
FG_DONE=yes
exit 0

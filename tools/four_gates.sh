#!/usr/bin/env bash
# THE FOUR GATES on a still tree, one transient --user unit, WHOLE LOGS KEPT.
#
# Usage:
#   tools/four_gates.sh <output-dir>                  take a receipt
#   tools/four_gates.sh --nvrm-window <since> [<until>] [<label>]  print one NVRM reading
#   tools/four_gates.sh --nvrm-self-test              drive the detector both ways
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
# IF YOUR CALLER STOPS TIER A FOR THE RUN, THE RESTART NEEDS AN OWNER THAT
# OUTLIVES THE CALLER. Read this before writing another window script.
# ============================================================================
# This file does not touch the engine; stopping it is the caller's business.
# But `test-orders`' replay arm SIGSEGVs with the engine resident (both children
# at 139, `[nvimgcodec] Failed to retain CUDA primary context`, 32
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
#: `window_receipt.sh`'s header already says to run itself under `systemd-run --user`.**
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
#: EXIT CODES OF THIS SCRIPT: 0 green, 1 a red gate, 97 a census VOID (including a census
#: that could not be RUN -- an unrunnable instrument voids the measurement exactly as an
#: overlap does). 96 is the caller's stale-pin refusal and is never emitted here (it has
#: no occurrence in this file; `~/bench-archive/receipt-template.sh:94` is where it
#: lives). **A VOID IS NOT A RED**: it says the measurement is void, not that the code
#: failed, which is why it is its own code and why `$rcs` is not involved.
census() {
  local when="$1" gate="$2" tool="$REPO/tools/box_census.sh"
  local mine cg pid ppid etimes a0 a1 a2 rest pslines
  local matched=0 own=0 foreign=0
  local -a bad=()
  if [ ! -x "$tool" ]; then
    echo "VOID: the tracked census is not executable at $tool (census $when $gate)"
    return 1
  fi
  mine=$(tr '\n' ' ' < /proc/self/cgroup)
  pslines=$(ps -eo pid= 2>/dev/null | wc -l)
  #: A PROCESS SUBSTITUTION, not a pipe: a `while` on the right of a pipe runs in a
  #: subshell and every counter below would be discarded at the `done`.
  while read -r pid ppid etimes a0 a1 a2 rest; do
    [ -n "${pid:-}" ] || continue
    matched=$((matched + 1))
    cg=$(tr '\n' ' ' < "/proc/$pid/cgroup" 2>/dev/null)
    if [ -n "$cg" ] && [ "$cg" = "$mine" ]; then own=$((own + 1)); continue; fi
    foreign=$((foreign + 1))
    #: argv[0..2] AND NO MORE. The census's lines carry the whole command line and a
    #: receipt is a published record; three tokens name the shape without copying
    #: anyone's paths or arguments into it (brief 161's bound).
    bad+=("  CENSUS-PROC pid=$pid ppid=$ppid etimes=$etimes cgroup=${cg:-UNREADABLE} argv[0..2]=$a0 $a1 $a2")
  done < <("$tool")
  echo "census $when $gate: foreign=$foreign matched=$matched own-cgroup=$own ps-lines=$pslines"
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

case "${1:-}" in
  --nvrm-window)
    shift; test -n "${1:-}" || { echo "usage: --nvrm-window <since> [<until>] [label]"; exit 2; }
    #: `exit $?` AND NOT `exit 0`: `nvrm_window` now has a refusal of its own (a
    #: non-stamp where an <until> was meant), and a mode that swallowed it would print a
    #: usage line and still chain as a success -- the shape 9f4c279e removed from the
    #: receipt path, in the reading path.
    nvrm_window "$@"; exit $? ;;
  --nvrm-self-test) nvrm_self_test; exit $? ;;
  "" ) echo "usage: $0 <output-dir> | --nvrm-window <since> [<until>] [label] | --nvrm-self-test"; exit 2 ;;
esac

#: THE OUTPUT DIRECTORY, read AFTER the mode switch so a mode flag is never taken for
#: one. **This line was LOST for one run** when the header was rewritten to derive the
#: repo root: `DIR="$1"` had sat above the old hardcoded `cd`, the replacement took the
#: whole header, and `mkdir -p "$DIR"` then met an unset variable under `set -u` and
#: exited before the first line was written. `--collect` had already garbage-collected
#: the unit, so `systemctl status` could not even find it and the only symptom was a
#: missing file -- the two instruments being mutually exclusive, exactly as CLAUDE.md
#: says. `tests/test_four_gates.py` now drives the RECEIPT path with a stubbed `make`,
#: because the modes that are cheap to test were the only ones being tested.
DIR="$1"
test -n "$DIR" || { echo "usage: $0 <output-dir>"; exit 2; }
mkdir -p "$DIR"
{
  echo "RECEIPT start $(date -u +%FT%TZ)"
  echo "HEAD $(git rev-parse HEAD)"
  #: THE TREE, not only the commit: a message amend churns the hash after the
  #: gates have run, and the tree is what was actually tested (CLAUDE.md,
  #: 2026-10-03).
  echo "TREE $(git rev-parse HEAD^{tree})"
  echo "dirty-lines-before $(git status --porcelain | wc -l)"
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
  for g in lint test test-orders test-clock; do
    #: THE CENSUS BEFORE EVERY GATE (brief 161). Non-zero is a VOID and not a red, so
    #: it exits 97 here and runs no further gate; the engine restart on a 97 is the
    #: CALLER's, exactly as line 18 says of the stop.
    census before "$g" || exit 97
    s=$(date -u +%FT%TZ)
    make "$g" >"$DIR/$g.log" 2>&1
    rc=$?
    rcs=$(( rcs + rc ))
    gate_exits="$gate_exits $g $rc"
    gate_count=$(( gate_count + 1 ))
    echo "GATE $g exit $rc  $s -> $(date -u +%FT%TZ)"
    census after "$g"
    echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/$g.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/$g.log")"
    grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/$g.log" | tail -4 | sed 's/^/  /'
    if [ "$g" = "test-clock" ]; then
      grep -E '^=== \+|artefact|known|no literal|CALENDAR' "$DIR/$g.log" | sed 's/^/  CLOCK /'
      for d in 30 180 400; do cp -f /tmp/test-clock.$d.log "$DIR/test-clock.$d.log" 2>/dev/null; done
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
      census before test-overlay || exit 97
      s5=$(date -u +%FT%TZ)
      make test-overlay >"$DIR/test-overlay.log" 2>&1
      rc5=$?
      rcs=$(( rcs + rc5 ))
      gate_exits="$gate_exits test-overlay $rc5"
      gate_count=$(( gate_count + 1 ))
      echo "GATE test-overlay exit $rc5  $s5 -> $(date -u +%FT%TZ)"
      census after test-overlay
      echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/test-overlay.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/test-overlay.log")"
      grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/test-overlay.log" | tail -2 | sed 's/^/  /'
    fi
  done
  echo "dirty-lines-after $(git status --porcelain | wc -l)"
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
test "$rcs" -eq 0 || exit 1
exit 0

#!/usr/bin/env bash
# ARM A LONG-RUNNING JOB SO IT CANNOT BE BLINDED AT THE KEYBOARD.
#
# Usage:
#   tools/arm_watcher.sh --task <N> --unit <name> --ceiling <seconds> [--log <path>] \
#                        [--workdir <abs dir>] -- <command> [args...]
#       Start <command> as a transient --user unit, capture BOTH streams to the log,
#       print the unit, the log path and the FIRST LOG LINE, then return.
#       <seconds> may be `derive` (the last three FULL receipts + 25%) or, for a
#       `tools/window_receipt.sh` WINDOW run, MUST be `window` (421: the unit
#       ceiling from `tools/window_budget.py`, the same derivation as the
#       wrapper's guard, handed to the unit as WR_ARM_CEILING_S).
#
#   tools/arm_watcher.sh --status --unit <name> [--task <N>] [--log <path>]
#       Read the outcome: RUNNING, DONE, LOST MEASUREMENT, or NO LOG.
#
#   tools/arm_watcher.sh --timer-grid --ceiling <seconds>
#       READ-ONLY: this box's timer grid against that ceiling. Prints what it
#       enumerated per manager and exits 9 if an in-scope timer would collide.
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
#: 776b: THE SERIAL TAIL'S MEASURED WALL SECONDS, the kept timings file's
#: `serial_tail_s` (written by `tools/test_shards.py --write-timings`), read by
#: `_derive_ceiling`. `SERIAL_TAIL_S` set in the environment is the tests' seam.
if [ -z "${SERIAL_TAIL_S:-}" ]; then
  SERIAL_TAIL_S=$(sed -n 's/^"serial_tail_s": *\([0-9.]*\).*/\1/p' \
                    "$HERE/test_shard_timings.json" 2>/dev/null | head -1)
fi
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

# =============== THE BOX THE RECEIPT RUNS ON HAS A TIMER GRID (2026-10-23) ====
#: **THE CROSS-BOX WINDOW HOLD CANNOT SEE THE BOX THE RECEIPT RUNS ON.** Brief
#: 240's take ref (below) holds ORIGIN against the OTHER box. It is a tree, a
#: mode and a due time, and it has NO FIELD for what else cannot run on THIS
#: box -- CLAUDE.md's "a dependency travels with the resource, not the diff".
#: So until this block, nothing on either box looked at the local manager at
#: all, and a span check answered a BOX question confidently and wrongly.
#:
#: Measured 2026-10-23 on gx10-2: `gates251f` and the system timer
#: `hexapod-nightly-receipt.timer` (`OnCalendar=09:30:00 UTC`,
#: `Persistent=yes`), which starts its OWN receipt, ran concurrently and BOTH
#: VOIDed -- each had the other's pytest processes in its `box_census.sh`
#: census. Two receipts, two voids, one collision that one `systemctl
#: list-timers` would have predicted.
#:
#: So, BEFORE the take and BEFORE the log is truncated: enumerate this box's
#: timers and refuse if an in-scope one will elapse inside the ceiling. The
#: order matters twice -- an arm that refuses must not leave a take ref behind
#: on origin, and an operator who is refused must still have last night's log.
#:
#: **EXIT 9.** The `die` callers in this file already own 2 (usage and every
#: argv refusal), 5 (the log path), 6 (a live unit), 7 (`systemd-run` refused)
#: and 8 (the undeclared engine outage), and `--status` owns 0, 1, 3 and 4. 9 is
#: the first code no reader of this file already means something else by, so a
#: caller can tell "this box is busy" from "your argv is wrong" without
#: parsing prose.
TIMER_RC=9

#: **273 ADDS 10 AND 11, numbered here beside 9 and for the same reason:** a
#: caller must be able to tell these apart without parsing prose.
#:   10  the unit was ARMED and its own start stamp could not be read, so the
#:       window's deadline is UNVERIFIED. It is the ONE refusal in this file
#:       that fires with a unit already running, and its message says so --
#:       every other one can promise "NOTHING HAS BEEN ARMED" and this one
#:       cannot.
#:   11  `origin/main` is not an ancestor of HEAD at the arm: the tree about to
#:       be certified is not the tree that can be pushed. Nothing is armed.
STAMP_RC=10
STALE_TREE_RC=11

#: ---------------------------------------------- WHICH TIMERS ARE IN SCOPE
#: **"ANY TIMER" WOULD REFUSE EVERY RECEIPT ON THIS BOX, so it is not the
#: predicate.** Measured on gx10-1 at 2026-10-23T12:00Z: 18 system timers and
#: 4 user timers, and two of the system ones are `sysstat-collect.timer` at a
#: TEN-MINUTE cadence and `anacron.timer` hourly. A FULL receipt's ceiling is
#: 5100 s. "Any timer" therefore refuses 100% of FULL receipts here, and a
#: refusal that refuses everything is a refusal somebody switches off at 2 a.m.
#:
#: **WHAT ACTUALLY VOIDS A RECEIPT IS A CLOSED POPULATION, and it is
#: `tools/box_census.sh`'s.** Read 2026-10-23: that file matches a `pytest` at
#: argv[0] or argv[1], `uv run pytest`, a python whose option list reaches `-m`
#: with `pytest` after it, and a `perception-tick`/`uv` carrying `--replay`.
#: NOTHING ELSE ENTERS THE CENSUS. `sysstat-collect`, `anacron`, `apt-daily`,
#: `logrotate`, `man-db`, `fwupd-refresh`, `motd-news` and the other twelve run
#: none of those forms, so they cannot put a line in a census and cannot void a
#: receipt. The exclusion is a reading of the voiding instrument, not a guess
#: about what looks harmless.
#:
#: **THE DISCRIMINATOR IS PROVENANCE, AND THAT IS A CHOICE FORCED BY THE
#: DATAFLOW NOT BEING READABLE.** The honest question is "does the unit this
#: timer triggers end up running pytest", and no systemd field answers it:
#: measured here, `night-read-212.service`'s `ExecStart` is
#: `/home/ryan/bench-archive/212/arm_night_read.sh`, so the work is in a SCRIPT
#: BODY and an `ExecStart` text test would read the wrapper and learn nothing
#: -- a filter that looks like dataflow and is not. What IS readable is who
#: installed the unit. Measured, all 22 on gx10-1:
#:
#:   18/18 system timers        FragmentPath=/usr/lib/systemd/system/...  vendor
#:   launchpadlib-cache-clean   /usr/lib/systemd/user/...                 vendor
#:   snap.firmware-updater...   /etc/xdg/systemd/user/...                 vendor
#:   hexapod-logrotate.timer    /home/ryan/.config/systemd/user/...       LOCAL
#:   night-read-212.timer       /home/ryan/.config/systemd/user/...       LOCAL
#:
#: A timer is IN SCOPE if its fragment is NOT under a vendor directory, OR its
#: own id or its triggered `Unit=` contains `hexapod`, OR its fragment could
#: not be read at all. A union of three signals is wider than any one of them;
#: the name clause catches gx10-2's `hexapod-nightly-receipt.timer` wherever
#: its fragment lives (a hand-installed system unit is under
#: `/etc/systemd/system`, which is not a vendor path, so both clauses reach
#: it); and the unreadable clause is the fail-closed half.
#:
#: **FAIL CLOSED APPLIES WITHIN THE CLASS AND THE CLASS IS A MEASUREMENT.** A
#: vendor timer is excluded on the census population above; an IN-SCOPE timer
#: whose next elapse cannot be measured is a REFUSAL. An unmeasured trigger is
#: never a pass.
#:
#: THIS IS A DECISION RECORDED WHERE IT WAS MADE: the brief that asked for this
#: detector left the predicate open between a longer harmless-list and a
#: narrower class, and the census population is what supports the narrow class.
#: The cost is named rather than hidden: a VENDOR timer that one day starts
#: running pytest, or a receipt launched by a timer installed under
#: `/usr/lib/systemd`, would be invisible here.

#: ------------------------------------------------------- THE HARMLESS-LIST
#: Two entries, each with a dated measured reason, and the WHOLE list is
#: printed at the moment it exempts anything -- an exemption nobody reads is
#: how a detector quietly stops detecting. Nothing is added to this by pattern:
#: the match is an EXACT unit id, never a prefix, because `hexapod-tier-a-*`
#: would also exempt a future unit nobody has measured.
#:
#: `hexapod-contention.timer` is NOT LOADED on gx10-1 (read 2026-10-23: the
#: user manager has four timers and it is not one of them). The entry is
#: carried for gx10-2 regardless, because a harmless-list that is edited per
#: box is two lists, and the one not in front of you is the stale one.
#:
#: **`hexapod-logrotate.timer` IS DELIBERATELY *NOT* HERE, and the reason is
#: the one that overturned my own recommendation.** I proposed exempting it on
#: the census argument -- it runs `/usr/sbin/logrotate`, never pytest, so it
#: cannot put a line in `box_census.sh` and cannot VOID a receipt. The
#: orchestrator declined on evidence I did not have (2026-10-23, gx10-1):
#: `~/.config/logrotate/hexapod.conf` uses **`copytruncate`**, and its own
#: header says why -- `brain.service` and `perception.service` use
#: `StandardOutput=append:`, so systemd holds those fds for the life of the
#: process and there is no reopen signal. The rotation therefore TRUNCATES
#: `brain.log` and `perception.log` IN PLACE, and a receipt whose span crosses
#: 03:31Z loses the earlier half of any log evidence it reads.
#:
#: So my census argument was correct and INSUFFICIENT: voiding a census is not
#: the only way to spoil a receipt, and "it cannot enter the population that
#: voids" is a narrower claim than "it cannot hurt the run". The measured cost
#: of leaving it in scope is a dead zone of about 85 minutes before its
#: 03:33:15Z elapse, during which a 5100 s arm refuses. ACCEPTED, because
#: nothing arms by hand at 02:00Z. Decided by the orchestrator.
TIMER_HARMLESS=(
"hexapod-tier-a-restore.timer|the receipt's own Tier A restore guard; NOT armed by this run yet -- window_receipt.sh:382 arms it and that is the command this arm is about to launch -- so a loaded one here is a PREVIOUS receipt's leftover, which window_receipt.sh:800 leaves armed on purpose whenever the engine is not confirmed up; exempt so that leftover cannot block the next FULL (read in the code 2026-10-23, gx10-1; no live leftover was observed; both lines re-resolved 2026-10-25 against tree 274-step-6, the old :351/:593 having moved and :593 ceased to exist) -- 2026-10-23, gx10-1"
"hexapod-contention.timer|stdlib only; reads two files under ~/.local/state/hexapod; writes one .txt outside the repo; system python; sub-second -- read 2026-10-23, gx10-2"
)

#: **KEYED ON THE ENUMERATED UNIT ID, NEVER ON `Id=` FROM `systemctl show`.**
#: That field is the one the LoadState block below proves untrustworthy: asked
#: the wrong manager, `show` echoes the name back as `Id=` over a unit that is
#: not there. An exemption is the one decision here that makes a hazard
#: DISAPPEAR, so it may only ever name a unit that was actually LISTED -- and
#: `$id` came from the enumeration, while `$f_id` came from the unit's own
#: report of itself. Reviewer's finding, 2026-10-23.
_timer_harmless_reason() {
  local want=$1 entry
  for entry in "${TIMER_HARMLESS[@]}"; do
    if [ "${entry%%|*}" = "$want" ]; then
      printf '%s' "${entry#*|}"
      return 0
    fi
  done
  return 1
}

#: --------------------------------------------- THE TWO NEXT-ELAPSE FIELDS
#: **BOTH ARE READ, AND NEITHER IS MICROSECONDS.** Measured on gx10-1 at
#: 2026-10-23T12:00Z with `systemctl show -p NextElapseUSecRealtime -p
#: NextElapseUSecMonotonic -p Persistent <timer>`:
#:
#:   NextElapseUSecRealtime=Sat 2026-10-24 00:00:00 UTC     (logrotate.timer)
#:
#: a HUMAN DATE STRING despite the field name, so it is parsed with `date -d`
#: and a parse failure is a refusal.
#:
#:   NextElapseUSecMonotonic=2d 15min 597.252ms   (systemd-tmpfiles-clean)
#:   NextElapseUSecMonotonic=1d 8h 9min 16.060245s           (ua-timer)
#:
#: **a systemd TIME SPAN STRING, not microseconds either.** `systemctl show`
#: runs every `USec` property through systemd's own pretty-printer. This is a
#: CORRECTION to the brief that specified this field as a µs integer; it was
#: specified from the one timer whose value is `0`, where the two readings
#: agree. So the span is parsed token by token and truncated DOWN to whole
#: seconds, which is the fail-closed direction: a shorter remaining time makes
#: a collision easier to see, never harder.
#:
#: **THE BARE-INTEGER MICROSECOND READING IS REFUSED, NOT ACCEPTED, and that is
#: a change the reviewer forced.** An earlier pass carried it as a fallback --
#: the brief's reading, labelled unmeasured -- and the fallback was a FALSE
#: CLEAR generator: `$(( v / 1000000 ))` on a 23-digit input yields about 6,350
#: years, a positive number comfortably outside any ceiling, so a value the
#: comment promised would be refused was silently cleared instead. A leading
#: zero made it worse in the other direction (`0000500000` parses as OCTAL).
#: Nothing on this box emits a bare integer and no reading anywhere established
#: that any systemd does, so the honest handling is a refusal: if a future
#: systemd turns out to emit one, MEASURE it and add the branch, rather than
#: inheriting an arithmetic nobody checked. Anything that is not `0`,
#: `infinity` or a parseable span is a refusal.
#:
#: **`0` DOES NOT MEAN "ELAPSES NOW".** Measured over ALL 18 system timers at
#: 2026-10-23T12:44:53Z: **13 read `0`**, 3 read a span (`ua-timer`,
#: `systemd-tmpfiles-clean`, `update-notifier-download`) and 2 read `infinity`.
#: `logrotate.timer` and `hexapod-logrotate.timer` are among the 13 -- purely
#: realtime-based, and `0` is what that reads as. The figure MOVES as timers
#: fire and re-arm, which is why it is stamped; an earlier pass of this comment
#: said 14, counted off a listing rather than a census, and the reviewer's
#: re-count found 13. A naive
#: `monotonic < ceiling` test fires on every one of them and the detector then
#: refuses every receipt on the box -- the label-not-the-arithmetic fault, in
#: the direction that destroys the instrument's usefulness rather than its
#: truth. `0` and `infinity` both mean NO MONOTONIC ELAPSE.
#:
#: An EMPTY realtime field AND `0`/`infinity` monotonic, with
#: `LoadState=loaded`, is a genuine "no next elapse" and is NOT a collision:
#: `night-read-212.timer` is in exactly that state here.
#:
#: Monotonic is read because the receipt's own restore guard
#: (`hexapod-tier-a-restore.timer`) is monotonic and a realtime-only read
#: misses it entirely.
#:
#: **THE CLOCK `NextElapseUSecMonotonic` IS RELATIVE TO** is CLOCK_MONOTONIC,
#: seconds since boot, and it is read from `/proc/uptime` field 1. Strictly
#: `/proc/uptime` is CLOCK_BOOTTIME and the field is CLOCK_MONOTONIC; the two
#: differ only by time spent suspended, which is zero on a box that does not
#: suspend, and the difference makes this reading CONSERVATIVE rather than
#: blind -- a larger "now" means less remaining, which is a collision seen
#: sooner.
_timer_monotonic_now_s() {
  local up rest
  read -r up rest < /proc/uptime || return 1
  case "${up%%.*}" in
    ''|*[!0-9]*) return 1 ;;
  esac
  printf '%s' "${up%%.*}"
}

#: systemd's span format -> whole seconds, truncated DOWN. Returns 1 on
#: anything it cannot parse, and every caller turns that into a refusal.
#: Sub-second tokens are dropped by the truncation on purpose: a ceiling is
#: whole seconds and 597 ms of a two-day span is not a reading anyone needs.
_timer_span_s() {
  local v=$1 tok num unit int us_per total_us=0
  local -a toks=()
  #: `0` and `infinity` are the caller's business (they mean NO elapse); an
  #: all-digits value reaches the loop below, finds no unit on its one token,
  #: and is refused there. See the bare-integer note above for why that is a
  #: refusal and not an arithmetic.
  case "$v" in
    ''|infinity) return 1 ;;
  esac
  read -r -a toks <<<"$v"
  [ "${#toks[@]}" -gt 0 ] || return 1
  for tok in "${toks[@]}"; do
    num=${tok%%[!0-9.]*}
    unit=${tok#"$num"}
    int=${num%%.*}
    case "$int" in
      ''|*[!0-9]*) int=0 ;;
    esac
    case "$unit" in
      y|year|years)              us_per=31557600000000 ;;
      month|months)              us_per=2629800000000 ;;
      w|week|weeks)              us_per=604800000000 ;;
      d|day|days)                us_per=86400000000 ;;
      h|hour|hours)              us_per=3600000000 ;;
      min|minute|minutes)        us_per=60000000 ;;
      s|sec|secs|second|seconds) us_per=1000000 ;;
      ms|msec|msecs)             us_per=1000 ;;
      us|usec|usecs)             us_per=1 ;;
      *) return 1 ;;
    esac
    total_us=$(( total_us + int * us_per ))
  done
  printf '%s' $(( total_us / 1000000 ))
}

#: ------------------------------------------------- THE CEILING IS VALIDATED ONCE
#: **ONE VALIDATOR FOR BOTH BRANCHES, AND THE ORDER OF ITS CLAUSES IS THE
#: FINDING.** The reviewer drove `--timer-grid --ceiling 99999999999999999999`
#: against the shipped code and got a **FALSE CLEAR, exit 0**, over a timer
#: elapsing in 60 s: the grid branch validated the ceiling as digits-only with
#: no range test, `[ "$soonest" -le "$ceiling" ]` then errored with `integer
#: expression expected`, `test` returned **2**, the `if` body was skipped, and
#: the detector printed `timers CLEAR ... inside the 99999999999999999999s
#: ceiling`. That was the only wrong VERDICT the detector could print, and it
#: printed it in the mode built so the instrument could be run and disputed.
#:
#: The arm path escaped only by accident: its own `test "$CEILING" -gt 0`
#: errored the same way, returned 2, and died -- with the wrong message
#: ("must be greater than 0" about a very large number) and a raw bash error
#: on stderr beside it.
#:
#: **SO THE LENGTH CLAUSE RUNS BEFORE ANY ARITHMETIC COMPARISON.** `[ -gt ]`
#: parses with `strtoimax`, so a value that does not fit a 64-bit integer makes
#: the COMPARISON ITSELF fail, and a failed comparison inside an `if` is
#: indistinguishable from a false one. 18 digits is below `INT64_MAX`
#: (9223372036854775807, 19 digits) for every value, so nothing past this
#: function can hand `[` something it cannot parse.
#: ------------------------------------- THE CEILING IS DERIVED, NOT CHOSEN (246 step 8)
#:
#: **MEASURED: gates253's gates ran 4,300 s against a 3,600 s ceiling and were KILLED**
#: inside test-clock's +400 offset with every finished gate green. The suite grew into
#: a round number somebody picked once, and the next FULL receipt on either box would
#: have hit it. A round ceiling is a guess wearing a figure's clothes.
#:
#: SO THE NUMBER COMES FROM THIS BOX'S OWN LAST THREE FULL RECEIPTS, not from a brief:
#: 246 quotes 7200 s, which is gx10-1's derivation from ITS durations, and a ceiling is
#: a fact about the box that runs the gates. The margin is 25% over the LONGEST of the
#: three, because the ceiling must survive the worst of them and not the average.
#:
#: AND IT IS DELIBERATELY NOT ROUND: a trailing 7 is added so a reader can tell a
#: derived ceiling from a typed one at a glance. `--ceiling derive` asks for it; an
#: explicit number is still accepted and the derivation is printed BESIDE it, so an
#: operator overriding the figure sees what they are overriding.
_derive_ceiling() {
  local r m s e start secs o os
  local -a durs=()
  #: Sorted by START STAMP, not by filename: gates251g sorts before gates253b and ran
  #: after it. The last three are the three most recent FULL receipts in TIME.
  #:
  #: 521: AND THE ENGINE-FREE PHASE'S OWN RECEIPTS. Since 421 that phase writes
  #: `<unit>/engine-free/receipt.txt`, which the `gates/` globs never matched, so
  #: the newest three this saw were pre-421 whole receipts (283b 5125 s, 283 5095 s,
  #: 280 5007 s) and it kept answering 6407 while the phase it bounds grew past
  #: 7300 s: 476's first engine-free unit and 521's were killed on it (521 at
  #: 08:41:29Z, ~7700 s needed). The ceiling follows the measured pass again.
  while read -r start secs; do durs+=("$secs"); done < <(
    for r in "$HOME"/bench-archive/*/*/gates/receipt.txt "$HOME"/bench-archive/*/gates/receipt.txt \
             "$HOME"/bench-archive/*/*/engine-free/receipt.txt "$HOME"/bench-archive/*/engine-free/receipt.txt; do
      [ -f "$r" ] || continue
      m=$(grep -m1 '^mode:' "$r" 2>/dev/null | awk '{print $2}')
      [ "$m" = FULL ] || continue
      #: 421: A WINDOW-PHASE RECEIPT IS THE REPLAY ARMS ALONE, minutes long, and
      #: its length says nothing about a whole or engine-free run's; its own
      #: ceiling is `--ceiling window`. Skipped here by its header line.
      grep -q '^phase: window' "$r" 2>/dev/null && continue
      s=$(grep -m1 '^RECEIPT start' "$r" | awk '{print $3}')
      e=$(grep -m1 '^RECEIPT end' "$r" | awk '{print $3}')
      [ -n "$s" ] && [ -n "$e" ] || continue
      #: 776: `test-orders` LEFT THE FULL RECEIPT (it runs nightly now), so a
      #: pre-776 receipt's duration is read WITHOUT its `GATE test-orders` span --
      #: the gate list this ceiling bounds no longer holds it. Its whole-tree
      #: `test-clock` stays in: an upper bound on today's span-only clock gate.
      o=$(awk '$1 == "GATE" && $2 == "test-orders" && $3 == "exit" { print $5, $7; exit }' "$r")
      os=0
      if [ -n "$o" ]; then
        os=$(( $(date -u -d "${o##* }" +%s 2>/dev/null || echo 0) - $(date -u -d "${o%% *}" +%s 2>/dev/null || echo 0) ))
        [ "$os" -ge 0 ] || os=0
      fi
      printf '%s %s\n' "$s" "$(( $(date -u -d "$e" +%s) - $(date -u -d "$s" +%s) - os ))"
    done | sort -r | head -3
  )
  if [ "${#durs[@]}" -lt 3 ]; then
    echo "DERIVE-UNAVAILABLE ${#durs[@]}"
    return 1
  fi
  local longest=0 d
  for d in "${durs[@]}"; do [ "$d" -gt "$longest" ] && longest=$d; done
  #: 776b: + THE SERIAL TAILS. Since 776b the `serial_tail` tests (the 337 family)
  #: run AFTER the shards, alone, in `make test` (one run) and after the clock-span
  #: arms (one per arm, four at most): time no shard overlaps, which no receipt
  #: before 776b holds. MEASURED: 776b's FULL on gx10-1 (b36a6db8) was killed at
  #: 1527 s with the clock-span arms' tails still running. So the budget is five
  #: tail runs at the kept measured `serial_tail_s`, added to the longest before
  #: the 25%. A receipt taken since 776b already holds its tails, so for it this is
  #: margin, never a shortfall. An unread figure adds 0 and SAYS so.
  local tail_s=${SERIAL_TAIL_S:-} tail_runs=5 tail_add=0 tail_note
  if [[ "$tail_s" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
    #: whole seconds, rounded UP: a ceiling under-budgeted by a fraction is still short
    local whole=${tail_s%%.*} frac=${tail_s#*.}
    [ "$frac" != "$tail_s" ] && [ -n "${frac//0/}" ] && whole=$(( 10#$whole + 1 ))
    tail_add=$(( 10#$whole * tail_runs ))
    tail_note="serial tail +${tail_add} s (${tail_runs} runs x ${tail_s} s)"
  else
    tail_note="serial tail UNREAD (+0 s)"
  fi
  #: 25% over the longest plus the tails, then forced off a round hundred by the 7.
  local derived=$(( ((longest + tail_add) * 125 / 100 / 10) * 10 + 7 ))
  echo "DERIVED $derived longest $longest over ${#durs[@]} FULL receipt(s): ${durs[*]}; $tail_note"
}

CEILING_FROM_WINDOW=no
#: 638t: a TYPED ceiling and the derivation beside it, kept for the arm's
#: below-the-derived refusal (a gates run only; see that block).
CEILING_TYPED=no CEILING_DERIVED_S=""
_timer_assert_ceiling() {
  test -n "$CEILING" ||
    die "--ceiling is required (seconds; a waiter without one is the nine-day waiter)"
  #: 421: `window` IS THE WINDOW PHASE'S CEILING, AND IT IS THE WRAPPER'S OWN
  #: DERIVATION, NOT A SECOND ONE. On 2026-11-09 this unit's ceiling (6407 s) and
  #: the wrapper's guard (90 min = 5400 s) were two typed numbers and the guard was
  #: the SMALLER, so the restore fired under the gates. `tools/window_budget.py`
  #: is the one writer of both: this takes its `unit_s` (gates ceiling + load +
  #: 300 s) and hands it to the unit as WR_ARM_CEILING_S, and the wrapper refuses
  #: to stop the engine unless its guard is ABOVE that number.
  if [ "$CEILING" = window ]; then
    local _wb _wrc _u
    _wb=$(python3 -B "$HERE/window_budget.py" --archive "$ARCHIVE" 2>&1); _wrc=$?
    _u=$(printf '%s\n' "$_wb" | awk '$1 == "unit_s" { print $2; exit }')
    case "$_u" in
      ''|*[!0-9]*) die "--ceiling window: tools/window_budget.py (rc=$_wrc) gave no unit_s:
$_wb" ;;
    esac
    CEILING=$_u; CEILING_FROM_WINDOW=yes
    echo "ceiling derivation (421, --ceiling window): unit_s $_u from $HERE/window_budget.py --archive $ARCHIVE"
    printf '%s\n' "$_wb" | sed 's/^/  /'
  fi
  #: `derive` is resolved HERE, before the digit test, so every later check in this
  #: function applies to the derived number exactly as to a typed one.
  if [ "$CEILING" = derive ]; then
    local _d; _d=$(_derive_ceiling)
    case "$_d" in
      DERIVED\ *) CEILING=$(printf '%s' "$_d" | awk '{print $2}')
                  echo "ceiling derivation: $_d" ;;
      *) die "--ceiling derive: this box has fewer than three archived FULL receipts
  to derive from ($_d). Pass a number and say in results where it came from." ;;
    esac
  else
    local _d; _d=$(_derive_ceiling) || true
    echo "ceiling derivation (for comparison; $CEILING was given explicitly): $_d"
    if [ "$CEILING_FROM_WINDOW" = no ]; then
      CEILING_TYPED=yes
      case "$_d" in DERIVED\ *) CEILING_DERIVED_S=$(printf '%s' "$_d" | awk '{print $2}') ;; esac
    fi
  fi
  case "$CEILING" in
    ''|*[!0-9]*) die "--ceiling must be whole seconds, got: $CEILING" ;;
  esac
  #: LENGTH FIRST. Below `-gt`, because `-gt` is what breaks.
  [ "${#CEILING}" -le 18 ] ||
    die "--ceiling has ${#CEILING} digits, which no 64-bit integer comparison can
  parse, so every later \`-le\`/\`-gt\` against it would FAIL rather than answer --
  and a failed comparison inside an \`if\` reads as 'no collision'. Refused here,
  where it is still a usage error. Got: $CEILING"
  test "$CEILING" -gt 0 || die "--ceiling must be greater than 0"
}

#: ------------------------------------------------------------- THE CHECK
#: Refuses with $TIMER_RC, or prints what it enumerated and returns 0.
#:
#: **IT PRINTS WHAT IT ENUMERATED EVEN WHEN IT FOUND NOTHING, and the
#: denominator is IN the verdict line.** A clause whose subject is absent reads
#: as an all-clear: `timers CLEAR` over an enumeration that returned zero units
#: because it asked a manager that is not running is the same sentence as a
#: real reading of a quiet box. The counts are the difference.
_timer_grid_check() {
  local ceiling=$1
  local now_real now_mono
  now_real=$(date -u +%s) || now_real=""
  case "$now_real" in
    ''|*[!0-9]*) die "REFUSING: cannot read the wall clock, so no timer's next
  elapse can be placed. An unmeasured trigger is a refusal, not a pass." "$TIMER_RC" ;;
  esac
  now_mono=$(_timer_monotonic_now_s) || now_mono=""
  case "$now_mono" in
    ''|*[!0-9]*) die "REFUSING: cannot read /proc/uptime, which is the clock
  NextElapseUSecMonotonic is relative to. A monotonic timer's elapse is then
  unmeasurable, and an unmeasured trigger is a refusal, not a pass." "$TIMER_RC" ;;
  esac

  local total=0 scoped=0 exempt=0 hits=0
  local counts="" hit_lines="" exempt_lines=""
  local mgr listing rc ids_text id show rc2 line k v
  local f_id f_load f_unit f_frag f_pers f_real f_mono
  local m_total m_scoped m_exempt in_scope reason when due mdue ms soonest src
  local rows cmp_rc
  local -a sc=() ids=()

  for mgr in system user; do
    sc=()
    [ "$mgr" = user ] && sc=(--user)
    m_total=0 m_scoped=0 m_exempt=0

    #: THE ENUMERATION IS ITSELF THE MEASUREMENT. A census that cannot run
    #: reads the same, in a count, as a census that found nothing (the empty
    #: instrument that exits 0), so a non-zero exit here is a refusal and not
    #: an empty list.
    #:
    #: **STDERR IS NOT CAPTURED INTO THE PARSED STREAM, and the first version
    #: did capture it (`2>&1`).** Reviewer's finding, 2026-10-23: systemctl's
    #: `Warning: The unit file ... of <unit>.timer changed on disk` goes to
    #: stderr and NAMES A UNIT, so merging it made a PHANTOM TIMER -- driven,
    #: one real timer read as `2 timer(s) enumerated, 2 in scope`. It is not
    #: discarded either: stderr is left on this process's stderr, where the
    #: operator sees it, which is why the refusals below say "on stderr above"
    #: instead of quoting a stream they no longer hold.
    listing=$("$SYSTEMCTL" "${sc[@]}" list-units --type=timer --all \
      --no-pager --no-legend)
    rc=$?
    if [ "$rc" -ne 0 ]; then
      die "REFUSING: could not enumerate the $mgr manager's timers (exit $rc).
  The enumeration IS the measurement: an empty list from a census that could
  not run reads exactly like a quiet box, so this is a refusal.
  systemctl's own message, if it printed one, is on stderr above." "$TIMER_RC"
    fi

    #: The unit id is the field ending in `.timer`, not field 1: a not-found
    #: unit is printed with a leading bullet and field 1 is then the bullet.
    ids_text=$(printf '%s\n' "$listing" |
      awk '{for (i = 1; i <= NF; i++) if ($i ~ /\.timer$/) { print $i; break }}')
    ids=()
    if [ -n "$ids_text" ]; then
      mapfile -t ids <<<"$ids_text"
    fi

    #: **THE EXIT STATUS WAS CHECKED AND THE PARSE WAS NOT, which is the empty
    #: instrument's other half.** Reviewer's finding, 2026-10-23: `m_total`
    #: below is the POST-awk count, so any row `list-units` printed that the
    #: awk could not key vanished -- and a listing of n rows that keyed 0 read
    #: as `0 timer(s) enumerated` with the verdict CLEAR beside it. The
    #: enumeration's status said nothing about whether its OUTPUT was
    #: understood.
    #:
    #: So the two counts are asserted EQUAL and both are printed in the
    #: refusal. **The reviewer then tried to find a live trigger and
    #: REFUTED every one**: `COLUMNS=30`, `COLUMNS=40`, `SYSTEMD_COLORS=1` and
    #: `SYSTEMD_URLIFY=1` all leave the UNIT column plain for non-tty output,
    #: and all 22 real ids on this box key. Present exposure is therefore ZERO
    #: and the guard is kept anyway: the cost is one `awk` and the failure it
    #: closes is a silent clean verdict.
    rows=$(printf '%s\n' "$listing" | awk 'NF { n++ } END { print n + 0 }')
    if [ "$rows" != "${#ids[@]}" ]; then
      die "REFUSING: the $mgr manager's listing has $rows non-blank row(s) but only
  ${#ids[@]} of them carried a unit id ending in \`.timer\`. The rows this could not
  key are timers it cannot have measured, and a count taken AFTER the parse
  would have reported them as absent rather than as unread -- a census whose
  own coverage is unmeasured. The listing follows, one row per line:
$listing" "$TIMER_RC"
    fi

    for id in "${ids[@]}"; do
      m_total=$(( m_total + 1 ))
      total=$(( total + 1 ))
      #: STDERR LEFT ON STDERR here too, for the enumeration's reason: this
      #: stream is parsed as `Key=Value` and a warning line merged into it is
      #: a row the parser silently ignores -- less dangerous than a phantom
      #: timer, same fault.
      show=$("$SYSTEMCTL" "${sc[@]}" show --no-pager \
        -p Id -p LoadState -p Unit -p FragmentPath -p Persistent \
        -p NextElapseUSecRealtime -p NextElapseUSecMonotonic "$id")
      rc2=$?
      if [ "$rc2" -ne 0 ]; then
        die "REFUSING: \`systemctl show\` failed for $id on the $mgr manager
  (exit $rc2). A timer whose fields cannot be read cannot be cleared, so this
  is a refusal and not a skip. systemctl's own message is on stderr above." "$TIMER_RC"
      fi
      f_id="" f_load="" f_unit="" f_frag="" f_pers="" f_real="" f_mono=""
      while IFS= read -r line; do
        k=${line%%=*}
        v=${line#*=}
        case "$k" in
          Id)                      f_id=$v ;;
          LoadState)               f_load=$v ;;
          Unit)                    f_unit=$v ;;
          FragmentPath)            f_frag=$v ;;
          Persistent)              f_pers=$v ;;
          NextElapseUSecRealtime)  f_real=$v ;;
          NextElapseUSecMonotonic) f_mono=$v ;;
        esac
      done <<<"$show"
      [ -n "$f_id" ] || f_id=$id

      #: **`LoadState` IS ASSERTED BEFORE ANY OTHER FIELD IS BELIEVED, AND IT
      #: IS THE WHOLE CORRECTNESS OF THIS BLOCK.** Measured 2026-10-23T11:56Z
      #: on gx10-1 -- `systemctl show -p NextElapseUSecRealtime -p
      #: NextElapseUSecMonotonic -p Persistent hexapod-logrotate.timer`, with
      #: NO `--user`, i.e. against the wrong manager for that unit:
      #:
      #:   NextElapseUSecRealtime=
      #:   NextElapseUSecMonotonic=infinity
      #:   Persistent=no
      #:   Id=hexapod-logrotate.timer
      #:   LoadState=not-found
      #:
      #: EVERY FIELD ANSWERED, confidently, with "never elapses" -- including
      #: `Id=`, which echoes the name back and is the field a reader would
      #: check to be sure it got the right unit. The only tell is
      #: `LoadState=not-found`. A reader that skips it gets a clean "no
      #: collision" for every timer it asked the wrong manager about: a clause
      #: whose subject is absent, reading as an all-clear.
      #:
      #: **MASKED AND NOT-FOUND BOTH REFUSE, AND THE COST IS THE WHOLE BOX.**
      #: Named here because the reviewer drove it, 2026-10-23: ONE not-found or
      #: masked timer ANYWHERE in EITHER manager refuses EVERY arm on this box,
      #: including a vendor unit the scope rule would otherwise exclude (driven
      #: with a not-found `apt-daily.timer` and with `LoadState=masked`). The
      #: cures are fixing the unit or a code change and a push -- there is no
      #: operator flag. PRESENT EXPOSURE MEASURED ZERO: all 22 timers on
      #: gx10-1 read `loaded` at 2026-10-23T12:00Z.
      #:
      #: The ordering cannot be improved to narrow this. A not-found unit
      #: reports `FragmentPath=` (empty) and a masked one `/dev/null`, so
      #: BOTH are in scope by the provenance rule below however it is
      #: ordered -- there is no reading that would place them out of scope,
      #: because the reading itself is what is missing. The alternative is
      #: excluding a unit on evidence nobody read, which is the fault above.
      if [ "$f_load" != loaded ]; then
        die "REFUSING: $id on the $mgr manager reads LoadState='$f_load', not
  'loaded'. Its next-elapse fields answer anyway -- an unloaded unit reports
  an EMPTY realtime elapse and an 'infinity' monotonic one, which is a
  confident 'never elapses' about a unit that is not there. Measured
  2026-10-23 by asking the system manager for a user timer: every field
  answered and only LoadState said so.
  A unit that cannot be read cannot be cleared, so this is a refusal rather
  than a pass. Unmask or fix the unit, or name it in the harmless-list with a
  dated measured reason.
  NOTHING HAS BEEN ARMED and no window ref was taken." "$TIMER_RC"
      fi

      #: Scope (see the provenance block above). The fail-closed clause is
      #: last: an unreadable fragment path is IN scope, never out of it.
      #:
      #: **THE VENDOR LIST IS INCOMPLETE AND THAT IS THE SAFE DIRECTION.**
      #: Measured against `systemd-analyze unit-paths` (both managers,
      #: 2026-10-23, reviewer's finding): this misses
      #: `/usr/local/lib/systemd/{system,user}`,
      #: `/etc/xdg/xdg-ubuntu/systemd/user`,
      #: `/var/lib/snapd/desktop/systemd/user` and
      #: `/usr/local/share/systemd/user`. Every one of them lands IN scope,
      #: which is fail-closed -- but a SNAP-INSTALLED user timer on a short
      #: cadence would then refuse every FULL on the box, so this is the list
      #: to extend when that happens rather than the predicate to loosen.
      #: `/lib/systemd/*` is dead weight here (`/lib` is a symlink to
      #: `usr/lib`, read 2026-10-23) and is kept for a box where it is not.
      #: The test is an UNNORMALISED prefix glob, so a `..` inside a fragment
      #: path would evade it; unreachable in practice because systemd builds
      #: the path from its own search list, and recorded rather than guarded
      #: because a `realpath` here would be a second failure mode.
      in_scope=0
      case "$f_frag" in
        /usr/lib/systemd/*|/lib/systemd/*|/etc/xdg/systemd/*|/usr/share/*) ;;
        *) in_scope=1 ;;
      esac
      #: **CASE-FOLDED.** Reviewer's finding, 2026-10-23: the first version
      #: compared literally, so `HEXAPOD-nightly.timer` under a vendor path,
      #: elapsing in 60 s, was OUT of scope and would have armed -- taking the
      #: window ref on the way. No live unit is spelled that way, so this is a
      #: future naming choice rather than a present hole, and it costs one
      #: `,,` to close.
      case "${f_id,,}${f_unit,,}${id,,}" in
        *hexapod*) in_scope=1 ;;
      esac
      [ "$in_scope" = 1 ] || continue

      #: `$id` and NOT `$f_id`: see `_timer_harmless_reason`. The exemption
      #: line names the ENUMERATED id for the same reason.
      if reason=$(_timer_harmless_reason "$id"); then
        exempt=$(( exempt + 1 ))
        m_exempt=$(( m_exempt + 1 ))
        exempt_lines="$exempt_lines  EXEMPTED  $id ($mgr) -- $reason"$'\n'
        continue
      fi

      scoped=$(( scoped + 1 ))
      m_scoped=$(( m_scoped + 1 ))

      due="" mdue=""
      if [ -n "$f_real" ]; then
        when=$(date -d "$f_real" +%s 2>/dev/null) || when=""
        case "$when" in
          ''|*[!0-9]*)
            die "REFUSING: could not parse NextElapseUSecRealtime for $f_id on
  the $mgr manager: '$f_real'. Despite the field's name this is a human date
  string, and \`date -d\` could not place it -- so this timer's trigger is
  UNMEASURED, which is a refusal and not a pass." "$TIMER_RC" ;;
        esac
        due=$(( when - now_real ))
      fi
      case "$f_mono" in
        ''|0|infinity) ;;
        *)
          ms=$(_timer_span_s "$f_mono") || ms=""
          case "$ms" in
            ''|*[!0-9]*)
              die "REFUSING: could not parse NextElapseUSecMonotonic for $f_id
  on the $mgr manager: '$f_mono'. It is a systemd time span (e.g.
  '2d 15min 597.252ms') or a bare microsecond integer, and this is neither --
  so a monotonic trigger is UNMEASURED, which is a refusal and not a pass." \
                "$TIMER_RC" ;;
          esac
          mdue=$(( ms - now_mono )) ;;
      esac

      soonest="" src=""
      if [ -n "$due" ]; then
        soonest=$due
        src=realtime
      fi
      if [ -n "$mdue" ] && { [ -z "$soonest" ] || [ "$mdue" -lt "$soonest" ]; }; then
        soonest=$mdue
        src=monotonic
      fi
      #: No next elapse at all, on a LOADED unit, is not a collision.
      [ -n "$soonest" ] || continue
      #: `<=` and not a two-sided test ON PURPOSE: a next elapse already in the
      #: past is an OVERDUE timer about to fire, which is more hazardous than
      #: one due in an hour, not less. The reviewer found this clause declared
      #: and UNHELD -- changing it to `-lt ... -a -gt 0` left 47 arms green --
      #: so `test_AN_OVERDUE_TIMER_REFUSES...` now holds it.
      #:
      #: **THE COMPARISON'S OWN STATUS IS READ, because `[` returns 2 and not
      #: 1 when a side will not parse as an integer, and an `if` collapses 2
      #: into the else branch.** That is exactly how the false CLEAR at
      #: `--ceiling 99999999999999999999` was printed. `_timer_assert_ceiling`
      #: now makes that input unreachable and every other operand here is the
      #: result of a `$(( ))`, so this guard is DEFENCE IN DEPTH and is
      #: currently UNREACHABLE BY CONSTRUCTION -- stated rather than claimed as
      #: tested, because an arm over a branch nothing can drive is a green that
      #: means nothing. It is what catches the next person who relaxes the
      #: length clause.
      if [ "$soonest" -le "$ceiling" ]; then
        cmp_rc=0
      else
        cmp_rc=$?
      fi
      if [ "$cmp_rc" -gt 1 ]; then
        die "REFUSING: the collision comparison itself failed for $f_id on the $mgr
  manager (\`[ $soonest -le $ceiling ]\` exited $cmp_rc, which \`test\` returns when a
  side will not parse as an integer). A FAILED comparison is not 'no
  collision' -- inside an \`if\` the two are the same branch -- so it is a
  refusal. This should be unreachable: the ceiling is length-asserted and the
  elapse is the result of shell arithmetic." "$TIMER_RC"
      fi
      if [ "$cmp_rc" -eq 0 ]; then
        hits=$(( hits + 1 ))
        hit_lines="$hit_lines  $f_id ($mgr) in ${soonest}s by $src -- Persistent=$f_pers, triggers $f_unit"$'\n'
        hit_lines="$hit_lines      NextElapseUSecRealtime=$f_real"$'\n'
        hit_lines="$hit_lines      NextElapseUSecMonotonic=$f_mono"$'\n'
      fi
    done
    counts="$counts  $mgr manager: $m_total timer(s) enumerated, $m_scoped in scope, $m_exempt exempt"$'\n'
  done

  if [ -n "$exempt_lines" ]; then
    #: THE WHOLE LIST, at the moment it exempts anything: an exemption read in
    #: isolation looks like a one-off, and the entry beside it is the one
    #: nobody will re-derive.
    say "timers   harmless-list fired; the WHOLE list is:"
    for reason in "${TIMER_HARMLESS[@]}"; do
      say "           ${reason%%|*} -- ${reason#*|}"
    done
    printf '%s' "$exempt_lines"
  fi

  if [ "$hits" -gt 0 ]; then
    die "REFUSING: $hits of $scoped in-scope timer(s) on THIS box elapse inside
  the ${ceiling}s ceiling (enumerated $total: see the counts below).

$hit_lines
  **Persistent=yes MEANS NEXT-ELAPSE UNDERSTATES THE HAZARD.** After downtime
  a persistent timer fires at MANAGER START, which no next-elapse field
  predicts: the field answers 'when, if the manager keeps running', and a
  reboot inside the window is a trigger with no field at all. This detector
  does not try to detect that case. It says so, and the Persistent value of
  every collider is printed above so the reader can weigh it.

  WHY THIS IS A REFUSAL. 2026-10-23 on gx10-2: gates251f and
  hexapod-nightly-receipt.timer (OnCalendar=09:30:00 UTC, Persistent=yes,
  starting its own receipt) ran concurrently and BOTH voided -- each had the
  other's pytest processes in its box_census.sh census. The cross-box window
  take cannot see it: a hold is a tree, a mode and a due time, with no field
  for what else cannot run on this box.

$counts
  NOTHING HAS BEEN ARMED, no window take ref was taken, and the log has not
  been touched. Start after that timer has elapsed (or stop it by name). Never
  shorten the ceiling to fit in front of it: a ceiling is the derived one, and a
  shortened one kills the run short of its end." "$TIMER_RC"
  fi

  printf '%s' "$counts"
  #: THE DENOMINATOR IS IN THE VERDICT SENTENCE, not beside it.
  #:
  #: **AND `timers CLEAR` IS NOT "THE BOX IS FREE". Said out loud because a
  #: reader at 2 a.m. will read it that way.** This closes the TIMER half of
  #: the 2026-10-23 double void. The other half -- a second receipt somebody
  #: hand-armed under a different unit name -- stays undetected: the
  #: already-active refusal above tests `is-active` for THIS unit name only,
  #: and `box_census.sh`, which this file cites as the population that
  #: actually voids receipts, is not run at arm time at all. The verdict
  #: sentence is deliberately narrow ("N in-scope timer(s)"), and the sentence
  #: being narrow is not the same as the reader reading it narrowly.
  say "timers   CLEAR: 0 of $scoped in-scope timer(s) elapse inside the ${ceiling}s ceiling (enumerated $total; $(( total - scoped - exempt )) out of scope by vendor provenance; $exempt exempt by the harmless-list)"
}


# ========= 273: THE TAKE REF MUST OUTLIVE THE UNIT IT GUARDS (2026-10-24) ====
#: **TWO DEADLINES WHERE THERE IS ONE WINDOW, AND THE REF'S WAS THE EARLIER.**
#: The `--take-window` call below is handed `$(( $(date -u +%s) + CEILING ))` --
#: THIS SCRIPT'S clock read -- and `push_gate.sh:573` puts that number straight
#: into the ref's NAME, where either box reads it with one `ls-remote`. But
#: `RuntimeMaxSec="$CEILING"` on the unit is counted by systemd FROM THE UNIT'S
#: OWN START. The difference is the take-to-launch latency: **11.8 s measured on
#: gx10-2's gates271** (`ExecMainStartTimestamp` 07:54:05.8Z against a take at
#: 07:53:54Z, results 240 section 10.1) and **about 9 s on gx10-1's own
#: gates272** -- that second figure's provenance, stated exactly because the
#: unit is long collected and its `ExecMainStartTimestamp` cannot be read now:
#: `~/bench-archive/272/gates272.log` carries `ARM_WATCHER START ... at=2026-
#: 10-24T09:34:33Z` (this script's clock, BEFORE the take) and the receipt's
#: own first output line at `09:34:42.152Z`, so 9.15 s is an UPPER BOUND on
#: take-to-launch that includes the receipt's own startup, not a reading of the
#: launch alone. It is not a constant and nothing bounds it: on an IDLE box it is
#: under a second -- measured here 2026-10-24T21:07:41Z, where `systemd-run`
#: returned and `ExecMainStartTimestamp` read the same second -- and both the
#: 11.8 s and the 9.0 s readings were taken on a box already inside a receipt.
#: A number that moves by an order of magnitude with load is exactly the one no
#: constant may stand in for.
#:
#: The gap is reachable only when the unit runs to its CEILING -- a timeout or a
#: wedge -- which is the one state where a pytest is still live against the tree
#: and the hold matters most: a peer reading the ref sees origin FREE while the
#: work runs on. Mechanism and exposure: **results 240 section 10**, cited and
#: not restated here.
#:
#: **THE PROPOSITION WAS ALREADY IN THIS FILE, AT THE OTHER EDGE.** The comment
#: above the one `--restamp-window` call says "the arm's ceiling is the wrong
#: clock and the ref's old name carries it" -- written for the DONE edge by
#: whoever built 240 (b), and never carried back to the ARM edge. The defect is
#: a stated fact applied at one of its two edges, which is why the review
#: question is which OTHER single-edge applications exist.
#:
#: **WHY THIS IS NOT A `--restamp-window` CALL, which is what the brief's words
#: suggest.** `push_gate.sh:626` builds that verb's output with
#: `window_done_take_name` (defined at `:562-564`), i.e.
#: `refs/push-take/receipt-done-<box>-<expiry>`,
#: and that infix is not a spelling -- `assert_no_take` reads it as "the
#: measurement is GREEN and holds origin FOR that author's push" and LETS THIS
#: BOX'S OWN `--push` CROSS IT (`push_gate.sh:754-759`, read 2026-10-24: the
#: `"$mine_done"*` arm, `--push|--push-docs-union`, "crossing my own green
#: receipt's window ... it is held for THIS push"). Calling it at the arm
#: would mark a receipt that has not run as a green one and unlock the very push
#: the window exists to refuse. So the arm corrects its ref with its OWN verb,
#: `--take-window` at the corrected expiry, and then `--release-window` on the
#: short one: **create first, delete second**, which is 240 section 8.4's
#: discipline -- between the two calls origin is held TWICE and there is no
#: instant at which it is held by neither.

#: ------------------------------------------------- THE MARGIN IS A CHOICE
#: **AND IT IS NOT A BOUND ON THE TAKE-TO-LAUNCH LATENCY.** That quantity is
#: unbounded, which is exactly why no constant here may stand in for it: this
#: repair reads the UNIT'S OWN START, so the latency drops out of the arithmetic
#: entirely and the margin does not have to cover it. What it does cover, in the
#: order it is spent:
#:
#:   * **THE STOP PHASE, which is the load-bearing half.** At
#:     `start + RuntimeMaxSec` systemd SIGTERMs the main process; the unit's
#:     processes are still live against the tree until they are gone, and systemd
#:     waits `TimeoutStopSec` before SIGKILL. **Measured on a transient of this
#:     file's own shape rather than inherited from the manager's default**
#:     (gx10-1, 2026-10-24T21:07:41Z, `systemd-run --user --collect
#:     --property=RuntimeMaxSec=30 /bin/sleep 6`): `TimeoutStopUSec=1min 30s` on
#:     the unit itself, beside `DefaultTimeoutStopUSec=1min 30s` on the user
#:     manager at 20:45Z. Then `ExecStopPost=` runs `--end`, which is what
#:     releases the ref. A ref expiring exactly AT the unit's deadline is
#:     therefore still EARLY, by up to that 90 s plus the release's own run.
#:   * The seconds between reading the stamp and the new ref existing at origin
#:     (one `systemctl show`, one `git push` of a ref), and any skew between this
#:     script's `date -u +%s` and the manager's own stamp.
#:   * The truncation below: the stamp is read to whole seconds, so the computed
#:     deadline can be up to 1 s early.
#:
#: **120 s IS 90 + 30 AND IT IS A CHOICE, RECORDED HERE RATHER THAN DERIVED.**
#: The stop phase is the measured 90 s; the rest is slack for a push and a clock.
#: Too large costs origin held two minutes past a wedged receipt's ceiling, which
#: is the direction every failure in this block takes; too small lets the ref
#: expire over a dying pytest, which IS the defect. It is deliberately NOT read
#: from the unit's own `TimeoutStopUSec`: that would be a second field whose empty
#: reading needs its own refusal, and a margin that is sometimes measured and
#: sometimes defaulted is two margins.
#:
#: **SO THE REF'S EXPIRY AND THE UNIT'S DEADLINE ARE NOT THE SAME INSTANT, and
#: the announcement prints BOTH rather than one.** They agree by construction in
#: the sense that matters -- both descend from the one start stamp read below, and
#: the ref can no longer precede the unit -- and the line names which of the two
#: is the DUE TIME to quote.
WINDOW_DEADLINE_MARGIN_S=120

#: Epoch seconds to the ISO the announcements use. `push_gate.sh:269` has the
#: same one-liner as `take_iso`; a bash function cannot be imported across two
#: files, so this is a second SPELLING of one format and not a second OWNER of
#: the quantity -- every number it prints was computed above it.
_window_iso() { date -u -d "@$1" +%FT%TZ 2>/dev/null || printf 'epoch %s' "$1"; }

#: ------------------------------------------------ THE UNIT'S OWN START STAMP
#: **`ExecMainStartTimestamp` IS THE READING, `InactiveExitTimestamp` IS THE
#: DOCUMENTED FALLBACK, AND `ActiveEnterTimestamp` IS NEVER READ.** Four readings
#: across two shapes and two boxes (results 240 section 10.5): on a `Type=oneshot`
#: UNIT FILE `ActiveEnterTimestamp` is EMPTY while the other two carry the value;
#: on the transient `--collect` `Type=simple` unit this file actually arms, all
#: three are populated. That is the bad direction -- a repair written and tested
#: against the shape this file arms would read `ActiveEnterTimestamp` correctly
#: every time and be silently wrong on the other shape in the same repo -- so the
#: one field populated in all four readings is the one read.
#:
#: **THE FALLBACK IS EARLIER ON A UNIT THAT HAS RESTARTED, measured here rather
#: than assumed:** `brain.service` at 2026-10-24T20:45Z reads
#: `ExecMainStartTimestamp=Sat 2026-10-24 18:30:09 UTC` against
#: `InactiveExitTimestamp=Sat 2026-10-24 18:21:17 UTC` -- 8m52s apart, because the
#: first is the current main process and the second is when the unit left
#: inactive. EARLIER is the shorter-hold direction, so it is a fallback and never
#: a preference. It is safe for the units this file arms, and that is a reading
#: of THIS shape and not an inference from the other: the probe above
#: (`probe273agentf`, gx10-1 2026-10-24T21:07:41Z) reads `Type=simple`,
#: `Restart=no`, and **all three stamps populated and EQUAL** -- `Sat 2026-10-24
#: 21:07:41 UTC` three times -- which `date -u -d` placed at 1792876061. A
#: transient starts once, so the fallback cannot be earlier than the reading on
#: the units this file arms.
#:
#: **`systemctl show` EXITS 0 OVER A UNIT THAT DOES NOT EXIST.** Measured on this
#: box 2026-10-24: `systemctl --user show -p ExecMainStartTimestamp
#: no-such-unit-273.service` printed an EMPTY field, `LoadState=not-found`, and
#: **exit 0**. So the exit status is not the instrument and the EMPTINESS is --
#: the same shape as the timer grid's `LoadState` finding one screen up. This
#: returns the two stamps AND `LoadState`, tab-separated because a systemd stamp
#: CONTAINS SPACES (`Sat 2026-10-24 18:30:09 UTC`) and a space-separated triple
#: could not be split back; the caller refuses on an empty stamp rather than
#: computing with one.
_unit_start_reading() {
  local show line k v main inactive load
  show=$("$SYSTEMCTL" --user show --no-pager \
    -p ExecMainStartTimestamp -p InactiveExitTimestamp -p LoadState "$UNIT" \
    2>/dev/null) || show=""
  main="" inactive="" load=""
  while IFS= read -r line; do
    k=${line%%=*}
    v=${line#*=}
    case "$k" in
      ExecMainStartTimestamp) main=$v ;;
      InactiveExitTimestamp)  inactive=$v ;;
      LoadState)              load=$v ;;
    esac
  done <<<"$show"
  #: systemd prints an unset timestamp as the EMPTY STRING on this version
  #: (measured 2026-10-24 on `gnome-session-failed.service`, never run: all
  #: three fields empty, exit 0). `n/a` is folded in because older systemd
  #: spells some unset values that way and a literal `n/a` would otherwise
  #: reach `date -d` as a parse failure rather than as an EMPTY reading, which
  #: are different refusals.
  case "$main" in n/a) main="" ;; esac
  case "$inactive" in n/a) inactive="" ;; esac
  printf '%s\t%s\t%s' "$main" "$inactive" "${load:-(unread)}"
}

# ========== 273 STEP 1a: THE ARM CHECKS THE TREE IS CURRENT (2026-10-24) =====
#: **A RECEIPT CERTIFIES A TREE, AND NOTHING HERE CHECKED IT WAS THE TREE THAT
#: CAN BE PUSHED.** Measured on gx10-1: `gates272` was armed 09:34:33Z on a base
#: FOUR docs commits behind origin, the last of them landed 09:32:29Z, with no
#: fetch anywhere in the arm. `push_gate.sh:1137` and `:1167` already run `git
#: merge-base --is-ancestor origin/main HEAD` immediately before the push; this
#: file had **no executable remote read at all** -- every fetch / ls-remote /
#: merge-base / is-ancestor match in it was inside a `#:` comment. One check at
#: the SECOND of two edges: the same single-edge shape as the deadline above, in
#: the same file, found the same day. gx10-2 reached the same gap an hour later
#: and escaped only by fetching by hand, so it is two instances rather than one.
#:
#: **RECORDED BECAUSE THE FIRST VERSION OF THE FINDING WAS WRONG:** origin did
#: NOT move under that receipt. The tree was behind BEFORE the arm, and the
#: earlier claim that origin moved mid-window is withdrawn by its author. The
#: cure is the same; the sentence is not.
#:
#: **A FETCH THAT CANNOT RUN IS A REFUSAL, NOT A PASS** -- the timer grid's rule,
#: for the timer grid's reason: an unmeasured ancestry reads exactly like a
#: current tree. The cost is named rather than hidden: with origin unreachable
#: this refuses every arm on the box, and there is deliberately NO operator flag.
#: A receipt whose push cannot reach origin is a receipt that cannot land, so the
#: cure is the network or a rebase -- both things a person fixes rather than
#: overrides. This repo has already decided it once, in the one other place that
#: fetches before certifying: `tools/nightly_receipt.sh:73` is
#: `"$GIT" -C "$REPO" fetch --quiet origin || { say "NIGHTLY ABORT: fetch
#: failed"; exit 3; }`. (That runner is also why gx10-2's
#: `hexapod-nightly-receipt.service` is unaffected by this check: it is a user
#: unit whose `ExecStart` is that script, not an `arm_watcher.sh` arm, and it
#: already fetches and builds its worktree AT `origin/main`.)
#:
#: **IT RUNS AFTER THE TIMER GRID AND BEFORE THE TRUNCATION AND THE TAKE.** After
#: the grid because the grid is local and free and a busy box should refuse
#: without a network round trip; before the truncation and the take for the grid's
#: own two reasons -- a refused arm must not leave a ref on origin and must not
#: have destroyed last night's log to say no.
#:
#: **WHICH TREE IT IS ABOUT, SAID OUT LOUD AND THEN MEASURED.** `$REPO` is the
#: tree THIS SCRIPT lives in (`$HERE/..`, overridable by `ARM_WATCHER_REPO`),
#: and it is the same tree whose HEAD the window take publishes as the ref's sha
#: -- so the refusal and the hold are about ONE commit rather than two. It is
#: NOT `--workdir`, which is where the unit runs and which `window_receipt.sh`
#: also takes as its first argument, so an arm launched from one tree against
#: another would check the LAUNCHING tree. That is the sha the ref has carried
#: since 240 and aligning them would change what the ref MEANS, which is not
#: this brief -- but it is only a hazard if the two ever differ, so:
#:
#: Measured on this box 2026-10-24 over `~/bench-archive/*/*.log`: 24 arms, 19
#: of them with a WORKTREE as `workdir` (5 the live tree). `--workdir` defaults
#: to `$REPO` and the documented launch line in BOTH wrappers
#: (`four_gates.sh:40`, `window_receipt.sh:24`) passes no `--workdir` and names
#: the command relatively, so the operator runs it from the tree under receipt
#: and the two coincide. gates272's own log is the instance: `workdir=/home/
#: ryan/b272/wt` and `ARM_WATCHER ARGV /home/ryan/b272/wt/tools/
#: window_receipt.sh`, with window_receipt echoing "the same tree this script is
#: tracked in". An arm that passes `--workdir` to point somewhere else is the
#: case this check would answer about the wrong tree, and it says so here rather
#: than pretending the question does not exist.
#:
#: **425: THIS CHECK IS KEPT, AND IT IS WHAT FORCES A REBASE BETWEEN THE TWO
#: PHASES OF A FULL RECEIPT** when a docs-only commit lands on origin in
#: between. It is not relaxed for docs-only commits: the push makes the same
#: check, so a tree behind origin still cannot land. What changed is the
#: other end -- `window_receipt.sh` matches the window on the CODE tree (the
#: tree without the top-level `docs/` and `bench/`, `tools/window_budget.py`
#: `code_tree`), which such a rebase does not move, so the rebase no longer
#: re-runs the engine-free gates.
#:
#: **THE EXIT IS READ AS ITS OWN CALL AND NEVER THROUGH A PIPE** (CLAUDE.md: "an
#: exit through a pipe is the LAST command's"), and the refusal prints BOTH
#: hashes and the COUNT behind, because "behind" without a number is the sentence
#: a reader cannot act on.
TREE_HEAD=""
#: 280 step 1: THE TREE ID, because that is the announcement's and the push
#: gate's unit of account (`--push <TREE ID>`, `--hold-from "<tree> ..."`,
#: `window_receipt.sh`'s `######## TREE` line) while `$TREE_HEAD` is a COMMIT.
#: Read in the same call as the HEAD above so the two cannot name different
#: states, and left EMPTY rather than defaulted when it cannot be read.
TREE_ID=""
_assert_tree_is_current() {
  local head ref behind
  if ! git -C "$REPO" fetch --quiet origin; then
    die "REFUSING: \`git fetch origin\` failed in $REPO, so whether this tree is
  current is UNMEASURED -- and an unmeasured ancestry reads exactly like a
  current one. A receipt certifies a tree; a tree behind origin is not the tree
  that can be pushed (gx10-1's gates272, 2026-10-24: armed on a base four
  commits behind, and the 12 minutes were spent before anyone read it).
  git's own message is on stderr above.
  NOTHING HAS BEEN ARMED, no window take ref was taken, and the log has not been
  touched. Fix the network or fetch by hand, then arm again." "$STALE_TREE_RC"
  fi
  head=$(git -C "$REPO" rev-parse HEAD 2>/dev/null) || head=""
  test -n "$head" ||
    die "REFUSING: cannot read HEAD in $REPO, so there is no tree to certify.
  NOTHING HAS BEEN ARMED and no window take ref was taken." "$STALE_TREE_RC"
  ref=$(git -C "$REPO" rev-parse origin/main 2>/dev/null) || ref=""
  test -n "$ref" ||
    die "REFUSING: \`origin/main\` does not resolve in $REPO even after a fetch, so
  the ancestry question has no answer here. An unmeasured ancestry is a refusal
  and not a pass.
  NOTHING HAS BEEN ARMED and no window take ref was taken." "$STALE_TREE_RC"
  if ! git -C "$REPO" merge-base --is-ancestor "$ref" "$head"; then
    behind=$(git -C "$REPO" rev-list --count "$head..$ref" 2>/dev/null) || behind=""
    case "$behind" in
      ''|*[!0-9]*) behind="(uncounted)" ;;
    esac
    die "REFUSING: origin/main is NOT an ancestor of HEAD, so this tree is not the
  tree that can be pushed and a green receipt over it certifies something nobody
  will push.
    HEAD         $head
    origin/main  $ref
    behind       $behind commit(s) on origin/main that are not in HEAD
  Measured on this box 2026-10-24: gates272 was armed at 09:34:33Z on a base four
  docs commits behind, the last of them landed at 09:32:29Z, and the receipt had
  to be redone -- 12 minutes. \`push_gate.sh\` makes this exact check immediately
  before the push; this is the same check at the first of the two edges.
  NOTHING HAS BEEN ARMED, no window take ref was taken, and the log has not been
  touched. Rebase or pull onto origin/main, then arm again. (425: a rebase over
  commits that touch only docs/ or bench/ keeps the CODE tree, and the window
  phase matches its engine-free receipt on that, so it costs no re-phase.)" "$STALE_TREE_RC"
  fi
  TREE_HEAD=$head
  TREE_ID=$(git -C "$REPO" rev-parse "HEAD^{tree}" 2>/dev/null) || TREE_ID=""
  say "tree     CURRENT: origin/main $ref is an ancestor of HEAD $head (fetched in this call; 0 behind)"
}

#: 312 (d): the ref namespace's OWNER, beside `$PUSH_GATE` and overridable the
#: same way. This file used to validate the carrier with its own `case` arm
#: over `refs/push-take/receipt-*` -- a fifth parser of a set that already had
#: four, and the amendment's whole point is that there is one.
PUSH_TAKE=${ARM_WATCHER_PUSH_TAKE:-$REPO/tools/push_take.py}

#: 312 (c): WHERE THE COMPLETION NOTICE LANDS, and why there is one. A
#: detached receipt went GREEN at 04:30:02Z on 2026-10-30 and sat unpushed for
#: an hour: nothing was armed to report that it had finished, and from outside
#: the box that is indistinguishable from an abandoned window. The release has
#: been armed before the unit starts since 240; the NOTICE was not armed at
#: all, and a green nobody is waiting on must not be constructible.
#:
#: It rides on the SAME `ExecStopPost=` as the release -- one property, baked
#: at `systemd-run` time, run by systemd on every exit path including the
#: ceiling and a SIGKILL. A second unit would be a second thing to fail to
#: arm, and an ordering between two of them to get wrong.
NOTICE_FILE=""
TASK="" UNIT="" CEILING="" LOG="" WORKDIR="" MODE=arm TAKE_REF="" TAKE_REF_FILE=""
WAIT_TIMEOUT_S=${ARM_WATCHER_WAIT_TIMEOUT_S:-7200}
CMD=()
while [ $# -gt 0 ]; do
  case "$1" in
    --task)    TASK="${2-}"; shift 2 || die "--task needs a value" ;;
    --unit)    UNIT="${2-}"; shift 2 || die "--unit needs a value" ;;
    --ceiling) CEILING="${2-}"; shift 2 || die "--ceiling needs a value" ;;
    --log)     LOG="${2-}"; shift 2 || die "--log needs a value" ;;
    --workdir) WORKDIR="${2-}"; shift 2 || die "--workdir needs a value" ;;
    --status)  MODE=status; shift ;;
    #: A READ-ONLY read of this box's timer grid against a ceiling, so the
    #: detector below can be run and disputed without arming anything. It
    #: needs no unit and no task: it writes nothing and starts nothing.
    --timer-grid) MODE=timer-grid; shift ;;
    --end)     MODE=end; shift ;;
    #: 312 (c): the WAKEUP half. One sleeping command, never a loop of calls
    #: (CLAUDE.md), so the operator who armed a receipt has something to block
    #: on that returns the instant the notice lands.
    --wait)    MODE=wait; shift ;;
    --timeout) WAIT_TIMEOUT_S=${2:-}; shift 2 || die "--timeout needs a value" ;;
    --notice-file) NOTICE_FILE=${2:-}; shift 2 ;;
    #: 240: the window take ref to release, passed by the unit's own
    #: `ExecStopPost=` as a plain argument. NOT recomputed here: the expiry
    #: is in the name, this process does not know when the arm happened, and
    #: a second derivation of the name would be a second place for it to
    #: drift from `push_gate.sh`'s.
    --take-ref) TAKE_REF=${2:-}; shift 2 ;;
    #: 273: the file the ARM writes the CORRECTED ref name into, passed by the
    #: unit's own `ExecStopPost=` beside `--take-ref`. OPTIONAL on purpose: a
    #: unit armed by the previous version of this file calls the new one with
    #: the old argv, and a missing flag must mean "no correction happened"
    #: rather than an error.
    --take-ref-file) TAKE_REF_FILE=${2:-}; shift 2 ;;
    --)        shift; CMD=("$@"); break ;;
    *)         die "unknown argument: $1 (the command goes after --)" ;;
  esac
done

#: ------------------------------------------------------------ --timer-grid
#: Handled here, ahead of the unit and log assertions, because it is a READ:
#: it needs only a ceiling, it writes nothing, and requiring a `--unit` and a
#: `--task` for it would make the instrument harder to run than the thing it
#: guards.
if [ "$MODE" = timer-grid ]; then
  test -n "$CEILING" || die "--timer-grid needs --ceiling <seconds>: the question
  is whether a timer elapses inside a ceiling, so there is no answer without one"
  #: THE SAME ASSERTION THE ARM PATH MAKES, and it is a function so that it
  #: CANNOT differ between the two. The first version of this branch had a
  #: digits-only test and no range test, and that difference was the one wrong
  #: verdict the detector could print -- see `_timer_assert_ceiling`.
  _timer_assert_ceiling
  _timer_grid_check "$CEILING"
  exit 0
fi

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

# ------------------------------------------------------------------------ --wait
#: 312 (c), THE WAKEUP'S OTHER HALF. The arm bakes the notice; this is what
#: blocks on it. **ONE SLEEPING COMMAND AND NOT A LOOP OF CALLS** (CLAUDE.md):
#: the polling is inside one process, so a session waiting on a receipt spends
#: one call rather than one per minute, and the thing it is waiting for is a
#: file the unit's own `ExecStopPost=` writes rather than a log line the
#: SUBJECT could forge.
#:
#: **A TIMEOUT IS NOT A GREEN.** It exits 18 and says NO NOTICE, because a
#: waiter that returned 0 when nothing arrived would manufacture exactly the
#: false completion stall 5 is about, one layer up.
if [ "$MODE" = wait ]; then
  NOTICE_FILE=${NOTICE_FILE:-$LOG.notice}
  case "$WAIT_TIMEOUT_S" in
    ''|*[!0-9]*) die "--timeout wants whole seconds, got: $WAIT_TIMEOUT_S" ;;
  esac
  say "waiting  $NOTICE_FILE  (up to ${WAIT_TIMEOUT_S}s; one sleeping command)"
  _wait_deadline=$(( $(date -u +%s) + WAIT_TIMEOUT_S ))
  while [ "$(date -u +%s)" -lt "$_wait_deadline" ]; do
    if [ -s "$NOTICE_FILE" ]; then
      cat -- "$NOTICE_FILE"
      exit 0
    fi
    sleep 2
  done
  say "NO NOTICE in ${WAIT_TIMEOUT_S}s at $NOTICE_FILE"
  say "  that is NOT a verdict about the receipt: it is this box saying nothing"
  say "  was written. Read the unit and the log before deciding which:"
  say "  $0 --status --unit $UNIT --log $LOG"
  exit 18
fi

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
  #: 638t: AND A PROCESS THAT RAN TO ITS OWN END WITH A NON-ZERO STATUS IS
  #: NEITHER. Since `window_receipt.sh` exits with the gates' status, a refused
  #: or red receipt arrives here as `exit-code`/`exited`: nothing killed it and
  #: nothing was lost -- it said no. FAILED is its word, and it is never DONE.
  if [ "$result" = success ] && [ "$code" = exited ]; then
    verdict="DONE"
  elif [ "$result" = exit-code ] && [ "$code" = exited ]; then
    verdict="FAILED"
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
  #: **240 ITEM (b): A GREEN RECEIPT KEEPS ITS WINDOW; A RED OR VOID ONE
  #: LETS IT GO AT ONCE, because a red receipt is going nowhere and must not
  #: hold the other box for 900 s it has no use for.**
  #:
  #: **THE BRIEF SAID THIS FILE ALREADY HELD THE DISCRIMINATOR AND IT DOES
  #: NOT.** Its words: "`arm_watcher.sh` already holds the discriminator
  #: (`result=success` and `code=exited`) in the function that releases."
  #: That pair tells a run that reached its own end from one that was
  #: killed -- which is the paragraph above, and it is a different question.
  #: `window_receipt.sh` exited 0 whether its gates were green or red (until
  #: 638t, which ends it with the gates' status), so BOTH
  #: of these produced the identical terminal line on this box:
  #:
  #:   gates255f  sum-of-exits 2 over 2 gates  ->  DONE result=success exit=exited status=0
  #:   gates255g  sum-of-exits 0 over 2 gates  ->  DONE result=success exit=exited status=0
  #:
  #: Re-stamping on that pair would hold origin for 900 s after every RED
  #: receipt, which is the exact thing the ruling forbids. Measured, not
  #: reasoned: both logs are in `~/bench-archive/255/`.
  #:
  #: **THE REAL DISCRIMINATOR IS THE RECEIPT'S OWN LAST LINE**, which
  #: `window_receipt.sh:978` writes as
  #: `######## DONE (mode=<m> four_gates=<N> engine=<N|skipped|na>)` -- 0 green,
  #: 1 a red gate, 97 a census VOID. **THE ENGINE FIELD IS NOT ALWAYS A NUMBER
  #: SINCE 323**: on a box where `docker inspect` does not resolve the engine's
  #: container the receipt takes no outage and writes `engine=skipped`, and a
  #: LIGHT receipt writes `engine=na`. That file already argues it is the instrument,
  #: in its own words: "only a shell that reached the end can print it". So
  #: it is read here rather than a fourth thing being invented, and its
  #: ABSENCE is not green: a receipt killed before it printed has no verdict,
  #: and no verdict releases.
  #:
  #: Read from the LAST such line, for `--status`'s reason one block down: a
  #: unit name can be reused and this log appended to.
  green=no
  if [ "$verdict" = DONE ]; then
    case "$(grep -o 'four_gates=[0-9]*' "$LOG" 2>/dev/null | tail -1)" in
      four_gates=0) green=yes ;;
    esac
  fi
  #: ============ 323: THE SAME LINE'S ENGINE FIELD, READ AND REPORTED
  #: **THE CARRIER READS THE DECISION THE RECEIPT TOOK, rather than leaving it
  #: in a log nobody opens.** Three FULL receipts on gx10-2 on 2026-10-30 each
  #: declared a Tier A outage over a container that has never existed there,
  #: left a restore timer armed, and published `engine=3`; the timer fired,
  #: failed, and sat in `systemctl --user --failed`. Nothing downstream was
  #: reading the field, so the whole of that was invisible to the one process
  #: systemd guarantees to run at every ending.
  #:
  #: `[A-Za-z0-9]*` AND NOT `[0-9]*`, which is the fix: a numeric reader over
  #: `engine=skipped` matches `engine=` and prints an empty verdict, and an
  #: empty reading that looks like a clean one is this repo's most-repeated
  #: fault. UNREAD is said out loud -- an absent field is not a zero.
  #:
  #: **IT IS NOT FOLDED INTO `green`.** `green` is a verdict about the GATES.
  #: A receipt whose outage never happened because there is no engine here is
  #: perfectly pushable, and reading the engine field into the release decision
  #: would have made every FULL receipt on this box unpushable -- the opposite
  #: of 240 (b)'s ruling, and a far worse fault than the one being fixed.
  #:
  #: Read from the LAST such line, for the same reason `four_gates` is: a unit
  #: name can be reused and this log appended to.
  engine_word=$(grep -o 'engine=[A-Za-z0-9]*' "$LOG" 2>/dev/null | tail -1)
  engine_word=${engine_word#engine=}
  printf 'ARM_WATCHER ENGINE %s (323: the receipt'"'"'s own engine field; skipped means the engine is not on this box and NO outage was taken, na means a LIGHT span took none, 0 means a real engine was stopped and confirmed up again, and any other number is start_engine'"'"'s rc over a real engine)\n' \
    "${engine_word:-UNREAD -- no engine= field in $LOG; this is not a zero}" >> "$LOG"
  #: ============ 312 (c): THE COMPLETION NOTICE, WRITTEN HERE AND NOWHERE ELSE
  #:
  #: **A WAKEUP, NOT A NAME.** Stall 5 of 2026-10-30 was not a ref that read
  #: wrongly: it was a receipt that finished with nobody armed to say so, and
  #: no renaming of anything fixes that. This is the one place in the whole
  #: arm that systemd guarantees to run on every ending, so it is the only
  #: place the notice can be written truthfully.
  #:
  #: **IT NAMES THE NEXT COMMAND.** A wakeup that says only "finished" leaves
  #: the reader to go and find what to do, which is most of the hour that was
  #: lost. It is written with `>` and not `>>`: a unit name is reusable and
  #: last night's notice beside tonight's is the forged-sentinel shape.
  #: Swallowed on failure, like the release below -- a notice that cannot be
  #: written must not cost the terminal line, which is the only record that
  #: the run ended at all.
  if [ -n "$NOTICE_FILE" ]; then
    {
      printf 'ARM_WATCHER NOTICE unit=%s verdict=%s green=%s at=%s\n' \
        "$UNIT" "$verdict" "$([ "$green" = yes ] && echo GREEN || echo "NOT GREEN")" \
        "$(date -u +%FT%TZ)"
      printf '  log   %s\n' "$LOG"
      #: 661: THE GATE'S OWN END LINE (unit, exit, class, first red), when the
      #: armed command is a gate that printed one (`tools/gate_room.sh`).
      _gate_end=$(grep '^GATE_END ' "$LOG" 2>/dev/null | tail -n 1)
      [ -n "$_gate_end" ] && printf '  %s\n' "$_gate_end"
      #: 323: THE ENGINE DECISION IN THE WAKEUP, so a reader can tell a
      #: skipped outage from a confirmed one without opening the log.
      printf '  engine %s\n' "${engine_word:-UNREAD}"
      if [ "$verdict" = DONE ] && [ "$green" = yes ]; then
        printf '  next  the receipt is GREEN: push it now.\n'
        printf '        tools/push_gate.sh --push <receipted-tree-id>\n'
      elif [ "$verdict" = DONE ]; then
        printf '  next  the receipt ran to its own end and is NOT green: read the log,\n'
        printf '        fix, re-receipt. Nothing to push.\n'
      elif [ "$verdict" = FAILED ]; then
        printf '  next  FAILED: the unit ran to its own end and exited %s (a refusal or a\n' \
          "${EXIT_STATUS:-none}"
        printf '        red; its last line says which and why). Nothing to push; read %s.\n' "$LOG"
      else
        printf '  next  LOST MEASUREMENT (%s/%s): the window did not finish. Nothing\n' \
          "$result" "$code"
        printf '        to push; re-arm after reading %s.\n' "$LOG"
      fi
    } > "$NOTICE_FILE" 2>/dev/null || true
  fi

  #: ================================================= 273: WHICH REF TO RELEASE
  #: **`ExecStopPost=` IS BAKED AT `systemd-run` TIME, so the ref name on it is
  #: the one the arm took BEFORE the unit existed -- and 273 re-stamps that ref
  #: AFTER the launch, once there is a start stamp to read.** Without a carrier
  #: the correction would be a leak rather than a fix: this process would delete
  #: a name that is no longer at origin and the corrected ref would be released
  #: by nobody, holding origin to its full expiry after every ordinary DONE.
  #: That is the narrowing-whose-complement-went-unwritten shape, so the carrier
  #: is part of the repair and not an extra.
  #:
  #: **IT IS A FILE AND NOT A LINE IN THE LOG.** The unit's own stdout appends to
  #: this log, so a sentinel line here is a sentinel the SUBJECT can write -- the
  #: forged-sentinel shape that made a killed receipt answer a verdict grep. Only
  #: the arm writes `$LOG.window`, the arm removes a stale one at truncation, and
  #: it is validated as a window take ref before it is believed.
  #:
  #: ABSENT IS UNAMBIGUOUS AND IS NOT AN ERROR: no file means no correction
  #: happened, which is exactly the pre-273 behaviour, and the handed argument
  #: stands. Every failure here holds origin LONGER than needed and none holds it
  #: shorter.
  if [ -n "$TAKE_REF_FILE" ] && [ -s "$TAKE_REF_FILE" ]; then
    carried=$(head -1 -- "$TAKE_REF_FILE" 2>/dev/null | tr -d '[:space:]')
    #: 312 (d): ASKED OF `push_take.py` AND NOT MATCHED HERE. A window is
    #: whatever that file says a window is; a fifth `case` arm in a fifth
    #: file is how the forms drifted apart in the first place.
    case "$(PYTHONPATH= python3 "$PUSH_TAKE" classify "$carried" 2>/dev/null | awk '{print $2}')" in
      WINDOW|DONE)
        if [ "$carried" != "$TAKE_REF" ]; then
          printf 'ARM_WATCHER WINDOW carrier=%s (273: the arm re-stamped the window onto the deadline of the unit itself; the ExecStopPost was baked with %s)\n' \
            "$carried" "$TAKE_REF" >> "$LOG"
        fi
        TAKE_REF=$carried ;;
      *)
        printf 'ARM_WATCHER WINDOW carrier at %s holds no window take ref (%s): using the ExecStopPost argument %s\n' \
          "$TAKE_REF_FILE" "$carried" "$TAKE_REF" >> "$LOG" ;;
    esac
  fi
  if [ -n "$TAKE_REF" ] && [ "$TAKE_REF" != none ]; then
    if [ "$green" = yes ]; then
      #: THE WINDOW BECOMES THE PUSH TAKE (gx10-1's words, adopted): held by
      #: the receipt instead of by the pushing process, and released by the
      #: push. The expiry is recomputed HERE because only this process knows
      #: when the done happened -- the arm's ceiling is the wrong clock and
      #: the ref's old name carries it.
      "$PUSH_GATE" --restamp-window "$TAKE_REF" \
        "$(( $(date -u +%s) + 900 ))" >> "$LOG" 2>&1 || true
    else
      "$PUSH_GATE" --release-window "$TAKE_REF" >> "$LOG" 2>&1 || true
    fi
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
  terminal=$(grep -a '^ARM_WATCHER \(DONE\|FAILED\|LOST MEASUREMENT\)' "$LOG" | tail -1)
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
_timer_assert_ceiling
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
#: ================= 421: THE WINDOW'S CEILING IS PASSED THROUGH, NEVER TYPED
#: A window-phase wrapper run (no `--phase engine-free` in its argv) is armed
#: with `--ceiling window` or not at all; a typed number is the 6407 s that sat
#: above a 5400 s guard on 2026-11-09. The engine-free phase stops nothing, so
#: it keeps `--ceiling derive` (or a number), and `--ceiling window` on anything
#: but a window run is refused as the wrong question.
_engine_free_phase=0; _prev=""
for _w in "${CMD[@]}"; do
  [ "$_prev" = --phase ] && [ "$_w" = engine-free ] && _engine_free_phase=1
  _prev=$_w
done
if [ "$_via_wrapper" = 1 ] && [ "$_engine_free_phase" = 0 ] && [ "$CEILING_FROM_WINDOW" = no ]; then
  die "REFUSING: a window_receipt.sh WINDOW run is armed with --ceiling window, never a typed
  number ($CEILING was given). The unit's ceiling and the wrapper's guard come from ONE
  derivation (tools/window_budget.py), so the guard is always above the ceiling; on
  2026-11-09 they were two typed numbers, 6407 s over a 5400 s guard, and the restore
  fired under the running gates. NOTHING HAS BEEN ARMED and the log has not been touched.
  (The engine-free phase, --phase engine-free, keeps --ceiling derive.)" 8
fi
if [ "$CEILING_FROM_WINDOW" = yes ] && { [ "$_via_wrapper" = 0 ] || [ "$_engine_free_phase" = 1 ]; }; then
  die "REFUSING: --ceiling window is the WINDOW phase's ceiling (the replay arms and the
  engine's load), and this command is not a window_receipt.sh window run. Use
  --ceiling derive. NOTHING HAS BEEN ARMED." 8
fi
if [ "$_declares_outage" = 1 ] && [ "$_names_gates" = 1 ] && [ "$_via_wrapper" = 0 ]; then
  die "REFUSING: this command declares --engine-outage and runs four_gates.sh directly.
  four_gates.sh does not stop the engine -- it has no executable docker line at all --
  so the flag is a DECLARATION and nothing here would have taken the outage it names.
  On 2026-10-19 four of five receipts on gx10-1 did exactly this, announcing a declared
  tier-a outage over an engine with RestartCount 0: a window that was never opened, and
  no restart guard armed against the 62-hour shape.
  Arm the TRACKED wrapper instead, which stops Tier A and arms the guard first:
    tools/arm_watcher.sh --task <N> --unit <name> --ceiling derive \\
        -- tools/window_receipt.sh <worktree> <archive-dir> derive --phase engine-free
    tools/arm_watcher.sh --task <N> --unit <name> --ceiling window \\
        -- tools/window_receipt.sh <worktree> <archive-dir> derive
  NOTHING HAS BEEN ARMED and the log has not been touched. (A receipt that genuinely
  takes no outage is unaffected: drop the flag and this refusal does not fire.)" 8
fi

#: ======== 638t: A GATES RUN'S CEILING IS NEVER SHORTER THAN THE DERIVED ONE
#: A typed number below the derivation is how a run is fitted in front of a
#: timer the grid check refused: on gx10-1 the operator passed 9200 under a
#: derived 11247 to dodge hexapod-logrotate.timer, and the engine-free unit was
#: killed a minute short after two and a half hours. A ceiling is the derived
#: one; a run that does not fit starts after the timer. A typed number AT OR
#: ABOVE it is still taken (longer only costs a later kill), and with fewer than
#: three archived FULL receipts there is no derivation and a typed number stands.
if [ "$CEILING_TYPED" = yes ] && [ -n "$CEILING_DERIVED_S" ] &&
   { [ "$_via_wrapper" = 1 ] || [ "$_names_gates" = 1 ]; } &&
   [ "$CEILING" -lt "$CEILING_DERIVED_S" ]; then
  die "REFUSING: --ceiling $CEILING is BELOW the derived ceiling ${CEILING_DERIVED_S}s for a gates
  run. A ceiling is the derived one and is never shortened -- a shortened ceiling kills
  the run short of its end. Arm with --ceiling derive; if a timer elapses inside the
  derived span, start after that timer has elapsed. NOTHING HAS BEEN ARMED and the log
  has not been touched." 8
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

#: **THE BOX'S OWN TIMER GRID, BEFORE THE TAKE AND BEFORE THE TRUNCATION.**
#: The unit being free is not the box being free. See the block beside
#: `_timer_grid_check` for the 2026-10-23 double void this closes; the
#: placement is load-bearing twice over -- a refused arm must not leave a
#: take ref on origin, and it must not have destroyed the previous log to
#: say no.
_timer_grid_check "$CEILING"

#: **273 STEP 1a: AND THE TREE IS CURRENT.** Second of the two pre-flight
#: refusals, in this order for the reason given at the function: the local one
#: first, the one that costs a network round trip second, both before anything is
#: taken or truncated.
_assert_tree_is_current

: > "$LOG" || die "cannot write the log: $LOG"
#: **273: THE CARRIER FILE IS REMOVED WITH THE LOG, NOT LEFT.** It names the ref
#: THIS run ends up holding, and a unit name is reusable: a leftover from last
#: night would be read by tonight's `--end` and would release a ref that expired
#: hours ago while tonight's went on holding origin. Removed where the log is
#: truncated, so the two records cannot disagree about which run they describe.
WINDOW_REF_FILE="$LOG.window"
rm -f -- "$WINDOW_REF_FILE"
#: 312 (c): THE NOTICE IS REMOVED WITH THE LOG, for the carrier's own reason.
#: A unit name is reusable, and last night's notice sitting beside tonight's
#: run is a waiter told GREEN by a file about a different receipt.
NOTICE_FILE="$LOG.notice"
rm -f -- "$NOTICE_FILE"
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
  #: `$TREE_HEAD` AND NOT A SECOND `rev-parse`: `_assert_tree_is_current` read
  #: HEAD in this same run, so the sha the ref carries and the sha the ancestry
  #: verdict was about are ONE commit rather than two reads that could straddle
  #: a change.
  TAKE_REF=$("$PUSH_GATE" --take-window "$TREE_HEAD" \
    "$(( $(date -u +%s) + CEILING ))" 2>/dev/null) || TAKE_REF=""
fi
if [ -n "$TAKE_REF" ]; then
  #: **273: THIS EXPIRY IS A FLOOR, NOT THE ANSWER.** It is `now + CEILING` on
  #: THIS script's clock, which is EARLIER than the unit's own deadline by the
  #: take-to-launch latency. It is taken first anyway, because a window open
  #: while origin is unheld is the defect 240 exists for, and it is re-stamped
  #: to the unit's own deadline as soon as there is a unit to read a start
  #: stamp from -- a few lines below, before any wait.
  say "window   $TAKE_REF  (origin held from before the unit exists; this expiry is the ARM's clock and is re-stamped to the unit's own deadline below)"
else
  #: **SAID OUT LOUD AND NOT SWALLOWED.** A receipt whose window holds
  #: nothing is exactly the state that voided gates241, and an operator who
  #: is not told reads the arm as complete. The run still goes: a receipt is
  #: worth more than the hold around it, and the announcement is the other
  #: carrier.
  say "window   NOT TAKEN -- origin is NOT held for this receipt"
  say "         announce it by message and expect no mechanical refusal"
fi

#: 421: the window ceiling, handed to the wrapper it bounds (see `--ceiling window`).
ARM_SETENV=()
[ "$CEILING_FROM_WINDOW" = yes ] && ARM_SETENV=(--setenv=WR_ARM_CEILING_S="$CEILING")
"$SYSTEMD_RUN" --user --unit="$UNIT" --collect \
  --property=WorkingDirectory="$WORKDIR" \
  --property=RuntimeMaxSec="$CEILING" \
  ${ARM_SETENV[@]+"${ARM_SETENV[@]}"} \
  --property=StandardOutput="append:$LOG" \
  --property=StandardError="append:$LOG" \
  --property=ExecStopPost="$THIS --end --unit $UNIT --log $LOG --take-ref ${TAKE_REF:-none} --take-ref-file $WINDOW_REF_FILE --notice-file $NOTICE_FILE" \
  -- "${CMD[@]}" >/dev/null 2>&1 ||
  die "systemd-run refused to start $UNIT (see: journalctl --user -u $UNIT)" 7

#: ===== 273: THE WINDOW'S DEADLINE IS THE UNIT'S, READ FROM THE UNIT ========
#: **THE READ IS THE FIRST STATEMENT AFTER THE LAUNCH, BEFORE ANY WAIT.**
#: Measured on gx10-1 2026-10-24: after `systemctl --user stop`, a `--collect`
#: unit reads `LoadState=not-found` -- the manager had already garbage-collected
#: it -- so the start stamp is readable ONLY WHILE THE UNIT LIVES, on every
#: shape, and a re-stamp attempted after the run reads nothing at all.
#: `systemd-run` returns with the unit active, so here it is readable; twenty
#: seconds later, past the first-line wait below, a short command's unit may
#: already be gone.
#:
#: Guarded on `$TAKE_REF`: with nothing taken there is no ref to correct and no
#: arithmetic to refuse over, and the "NOT TAKEN" announcement above has already
#: said origin is unheld.
UNIT_START_READING=""
if [ -n "$TAKE_REF" ]; then
  UNIT_START_READING=$(_unit_start_reading)
fi

say "unit     $UNIT"
say "log      $LOG"
say "ceiling  ${CEILING}s (RuntimeMaxSec, the manager's, not a loop's)"

if [ -n "$TAKE_REF" ]; then
  stamp=${UNIT_START_READING%%$'\t'*}
  rest=${UNIT_START_READING#*$'\t'}
  fallback=${rest%%$'\t'*}
  load=${rest##*$'\t'}
  field=ExecMainStartTimestamp
  if [ -z "$stamp" ]; then
    stamp=$fallback
    field=InactiveExitTimestamp
  fi

  if [ -z "$stamp" ]; then
    #: **ONE OF THE THREE CAUSES IS NOT A PROBLEM, AND IT IS READ POSITIVELY
    #: RATHER THAN ASSUMED.** A `--collect` unit whose command finished in
    #: milliseconds is gone before this read, and its own `ExecStopPost` has
    #: already written the terminal line AND released the ref -- so there is
    #: provably nothing running against the tree and nothing left to hold. That
    #: is a different reading from an empty stamp with no terminal line, not a
    #: default in place of one, which is why it is a branch and not a fallback.
    ended=$(grep -a -m1 '^ARM_WATCHER \(DONE\|FAILED\|LOST MEASUREMENT\)' "$LOG" 2>/dev/null) || ended=""
    if [ -n "$ended" ]; then
      say "window   NOT RE-STAMPED: the unit finished and was collected before its start"
      say "         stamp could be read, so nothing is running against the tree and its own"
      say "         ExecStopPost has released the ref. $ended"
    else
      die "REFUSING: $UNIT WAS ARMED AND IS PRESUMED RUNNING, but its own start stamp is
  empty, so the window's deadline could not be computed and WAS NOT.
    ExecMainStartTimestamp  (empty)
    InactiveExitTimestamp   (empty)
    LoadState               $load
  An empty reading here has three causes and ONE READING COVERS ALL THREE, which
  is why this is an assertion and not a default:
    (1) EMPTY BY UNIT SHAPE. Measured 2026-10-24 across two shapes and two boxes:
        on a \`Type=oneshot\` unit file \`ActiveEnterTimestamp\` is empty while these
        two carry the value. A shape where all of them are empty is one nobody
        here has measured.
    (2) ABSENT BY COLLECTION. A \`--collect\` unit that has already exited is
        garbage-collected and every stamp reads empty with LoadState=not-found;
        \`systemctl show\` EXITS 0 over a unit that does not exist (measured on
        this box), so the exit status is not the instrument and the emptiness is.
    (3) the unit never started at all.
  Arithmetic on an empty string yields a CONFIDENT WRONG expiry -- a ref named
  for an instant nobody computed -- which is worse than no expiry at all.
  THIS IS THE ONE REFUSAL IN THIS FILE THAT CANNOT SAY 'NOTHING HAS BEEN ARMED'.
  The unit was NOT stopped, and the window ref
    $TAKE_REF
  STANDS and expires at $(_window_iso "${TAKE_REF##*-}") -- the ARM's clock, which
  may precede the unit's own deadline by the take-to-launch latency (11.8 s
  measured on gates271, unbounded on a loaded box). Read the run with:
    $0 --status --unit $UNIT --log $LOG" "$STAMP_RC"
    fi
  else
    unit_start=$(date -u -d "$stamp" +%s 2>/dev/null) || unit_start=""
    case "$unit_start" in
      ''|*[!0-9]*)
        die "REFUSING: $UNIT WAS ARMED AND IS PRESUMED RUNNING, but \`date -d\` could not
  place its $field: '$stamp'. The field is a human date string (measured spelling:
  \`Sat 2026-10-24 18:30:09 UTC\`), and a stamp that will not parse is an
  UNMEASURED start -- so the window's deadline was not computed and the ref was
  not re-stamped.
  THE UNIT WAS NOT STOPPED and the window ref $TAKE_REF STANDS, expiring at
  $(_window_iso "${TAKE_REF##*-}") on the ARM's clock. Read the run with:
    $0 --status --unit $UNIT --log $LOG" "$STAMP_RC" ;;
    esac
    unit_deadline=$(( unit_start + CEILING ))
    ref_expiry=$(( unit_deadline + WINDOW_DEADLINE_MARGIN_S ))
    #: The old ref's own expiry, read from its NAME exactly as
    #: `push_gate.sh`'s `restamp_window` reads it (`old_expiry=${ref##*-}`), and
    #: an unreadable trailing segment is treated as 0 so the corrected expiry
    #: wins -- the direction that lengthens.
    old_expiry=${TAKE_REF##*-}
    case "$old_expiry" in
      ''|*[!0-9]*) old_expiry=0 ;;
    esac
    if [ "$ref_expiry" -gt "$old_expiry" ]; then
      new_ref=$("$PUSH_GATE" --take-window "$TREE_HEAD" "$ref_expiry" 2>/dev/null) || new_ref=""
      #: A FAILED take prints its own message on stdout and returns 15, so the
      #: capture holds prose rather than a ref: the shape is asserted, never the
      #: exit alone.
      case "$new_ref" in
        refs/push-take/receipt-*) ;;
        *) new_ref="" ;;
      esac
      if [ -n "$new_ref" ]; then
        #: **THE CARRIER IS WRITTEN BEFORE THE OLD REF IS RELEASED**, and the
        #: order is the whole correctness of the pair: the unit's
        #: `ExecStopPost=` was baked with the OLD name, so if the old ref were
        #: deleted while the carrier was missing, the corrected ref would be
        #: released by nobody and would hold origin to its full expiry after
        #: every ordinary DONE.
        printf '%s\n' "$new_ref" > "$WINDOW_REF_FILE"
        if [ -s "$WINDOW_REF_FILE" ]; then
          "$PUSH_GATE" --release-window "$TAKE_REF" >> "$LOG" 2>&1 || true
          TAKE_REF=$new_ref
        else
          say "window   WARNING: $new_ref is at origin but the carrier file"
          say "         $WINDOW_REF_FILE could not be written, so the unit will release the OLD"
          say "         ref and the new one expires by its own name at $(_window_iso "$ref_expiry")."
          say "         Two refs hold origin, which is stricter than one: nothing is unheld."
        fi
      else
        say "window   RE-STAMP FAILED -- $TAKE_REF stands and expires at $(_window_iso "$old_expiry"),"
        say "         which is the ARM's clock and may precede the unit's own deadline"
        say "         $(_window_iso "$unit_deadline"). The receipt runs on -- a receipt is worth more"
        say "         than the hold around it -- but ANNOUNCE THE DEADLINE, not the ref's name."
      fi
    else
      #: 240 (c)'s rule at this edge: THE HOLD IS NEVER SHORTENED. Reachable
      #: when a caller's ceiling is shorter than the margin plus the latency, or
      #: on a clock that moved backwards.
      say "window   LEFT AS TAKEN -- the arm's expiry $(_window_iso "$old_expiry") already outlasts"
      say "         the unit's deadline plus the ${WINDOW_DEADLINE_MARGIN_S}s margin, so it is NOT shortened"
    fi
    #: **STEP 3: BOTH INSTANTS, FROM THE ONE START STAMP, AND WHICH ONE TO
    #: QUOTE.** The announcement a box sends its peers quotes a due time; until
    #: now that number and the ref's name were computed from different clocks and
    #: disagreed by the launch latency (gates271: announced 08:54:05Z, ref
    #: 08:53:54Z). Both of these descend from `$field` below, so a reader
    #: comparing the message with `push_gate.sh --takes` -- which prints the
    #: expiry it reads as its fourth field -- can no longer find them in
    #: disagreement about the unit.
    say "window   $TAKE_REF"
    say "         ref expires   $(_window_iso "${TAKE_REF##*-}")  (the name's own trailing segment)"
    say "         unit deadline $(_window_iso "$unit_deadline")  <-- QUOTE THIS as the due time"
    #: **280 STEP 1: THE LINE ITSELF, NOT JUST THE NUMBER IN IT.** The deadline
    #: above has been printed with "QUOTE THIS" since 273, and the operator then
    #: wrote the sentence around it by hand -- which is why gx10-2's gates277
    #: announcement carried a due time and no release condition: the condition
    #: was in nobody's file. `push_gate.sh` owns the take refs, the hold record
    #: and now the wording, and this calls it rather than retyping it, because a
    #: name two components both spell will be spelled two ways (CLAUDE.md).
    #: Non-fatal: a failure here costs the operator a hand-typed line, and
    #: refusing an armed receipt over an unprintable courtesy would be the worse
    #: trade in exactly the direction this file takes everywhere else.
    #: 312 (b): THE REF TRAVELS ON THE LINE BESIDE THE DUE TIME, so the
    #: recording box's local record can be checked against origin instead of
    #: standing on a due time nothing re-derives -- the seventh stall.
    "$PUSH_GATE" --hold-line "${TREE_ID:-$TREE_HEAD} $(_window_iso "$unit_deadline") $TAKE_REF" 2>&1 \
      | sed 's/^/         /' || true
    say "                       = $field $(_window_iso "$unit_start") + ceiling ${CEILING}s"
    say "                         (+ a ${WINDOW_DEADLINE_MARGIN_S}s margin on the ref for the stop phase; LoadState=$load)"
    printf 'ARM_WATCHER WINDOW ref=%s ref_expiry=%s unit_deadline=%s unit_start=%s field=%s ceiling=%s margin=%s\n' \
      "$TAKE_REF" "${TAKE_REF##*-}" "$unit_deadline" "$unit_start" "$field" \
      "$CEILING" "$WINDOW_DEADLINE_MARGIN_S" >> "$LOG"
  fi
fi

#: CLAUSE (7): the first log line, read before this says it started. The START line
#: above is this script's own, so the wait is for the line AFTER the ARGV line --
#: the unit's own first output. A unit that produces none within the wait is reported
#: as exactly that, never as started.
deadline=$(( $(date +%s) + FIRST_LINE_WAIT_S ))
first=""
while [ "$(date +%s)" -lt "$deadline" ]; do
  first=$(grep -a -v '^ARM_WATCHER ' "$LOG" | head -1)
  test -z "$first" || break
  terminal=$(grep -a -m1 '^ARM_WATCHER \(DONE\|FAILED\|LOST MEASUREMENT\)' "$LOG" || true)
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

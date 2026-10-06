#!/usr/bin/env bash
# THE FOUR GATES on a still tree, one transient --user unit, WHOLE LOGS KEPT.
#
# Usage:
#   tools/four_gates.sh <output-dir>                  take a receipt
#   tools/four_gates.sh --nvrm-window <since> [<label>]  print one NVRM reading
#   tools/four_gates.sh --nvrm-self-test              drive the detector both ways
#
# Verdicts are read from each gate's own log (`--collect` garbage-collects the unit, so
# `systemctl show` would return DEFAULTS for a run that exited 1), from anchored
# ^FAILED / ^ERROR lines -- EXCEPT test-clock, whose expected state is 5 artefacts and
# whose verdict is its own --check line.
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
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
REPO=$(cd -- "$HERE/.." && pwd -P)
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
nvrm_window() {
  local since="$1" label="${2:-window}" count lines
  count=$(journalctl -k -q -o cat --since "$since" 2>/dev/null | grep -c NVRM)
  lines=$(journalctl -k -q -o cat --since "$since" 2>/dev/null | wc -l)
  echo "$label nvrm=$count kernel-lines=$lines since=$since"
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

case "${1:-}" in
  --nvrm-window)
    shift; test -n "${1:-}" || { echo "usage: --nvrm-window <since> [label]"; exit 2; }
    nvrm_window "$@"; exit 0 ;;
  --nvrm-self-test) nvrm_self_test; exit $? ;;
  "" ) echo "usage: $0 <output-dir> | --nvrm-window <since> [label] | --nvrm-self-test"; exit 2 ;;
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
  #: template, adopted 2026-10-03). This box serves no engine, so its count is the
  #: CONTROL for gx10-1's: a burst argued from two incidents is an argument, bounded per
  #: receipt on both boxes it is a rate.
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
  echo "since-mechanism-check: $(journalctl -k --since "@$BTIME" 2>/dev/null | wc -l) kernel lines since boot (@$BTIME = $(date -u -d "@$BTIME" +%FT%TZ)) by the SAME --since form the window below uses; 0 here voids every NVRM row in this receipt"
  #: The function prints its own label, so the caller passes one rather than
  #: prefixing a second -- the first version read "nvrm-prior-hour prior-hour nvrm=0",
  #: a label duplicated because two writers each thought they owned it.
  echo "$(nvrm_window "@$((WEPOCH - 3600))" nvrm-prior-hour)"
  echo "nvrm-window-start $WSTART"
  #: THE DENOMINATOR, LABELLED FOR WHAT IT COUNTS. `journalctl -k` is BOOT-SCOPED here --
  #: `-k` and `-k -b` return identical counts -- so this is THIS BOOT, never all time, and
  #: the boot's start is printed beside it. I called it "all-time" for one message after
  #: gx10-1 caught the same mis-label in its own figure; the true counts here are 73 in
  #: this boot (since 2026-09-24T17:33:58Z; 68 of them on 09-24 during the 27B stand-in
  #: wedge, 5 on 09-25, none in the 8 days since), 170 in boot -1 and 1 in boot -2, which
  #: `-k` alone does not show. 15 distinct burst-MINUTES this boot, which is the unit a
  #: rate wants rather than the line count.
  #:
  #: It is here so a zero in the window is read against a detector that HAS fired on this
  #: box: a zero from an instrument with no positive is not a control.
  echo "nvrm-this-boot $(journalctl -k 2>/dev/null | grep -c NVRM)  kernel-lines $(journalctl -k 2>/dev/null | wc -l)  boot-start $(journalctl --list-boots 2>/dev/null | tail -1 | awk '{print $4"T"$5}')"
  echo "cgroup $(cat /proc/self/cgroup)"
  rcs=0
  for g in lint test test-orders test-clock; do
    s=$(date -u +%FT%TZ)
    make "$g" >"$DIR/$g.log" 2>&1
    rc=$?
    rcs=$(( rcs + rc ))
    echo "GATE $g exit $rc  $s -> $(date -u +%FT%TZ)"
    echo "  anchored-FAILED $(grep -c '^FAILED ' "$DIR/$g.log")  anchored-ERROR $(grep -c '^ERROR ' "$DIR/$g.log")"
    grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/$g.log" | tail -4 | sed 's/^/  /'
    if [ "$g" = "test-clock" ]; then
      grep -E '^=== \+|artefact|known|no literal|CALENDAR' "$DIR/$g.log" | sed 's/^/  CLOCK /'
      for d in 30 180 400; do cp -f /tmp/test-clock.$d.log "$DIR/test-clock.$d.log" 2>/dev/null; done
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
    echo "  nvrm-zero-check: $(journalctl -k --since "$WSTART" 2>/dev/null | wc -l) kernel lines in-window; $(journalctl -k --since "@$(date -u -d \"$(uptime -s)\" +%s 2>/dev/null || echo 0)" 2>/dev/null | wc -l) since boot by the SAME --since mechanism (non-zero there means the bound works and the window really was quiet)"
  fi
  echo "gpu $(nvidia-smi --query-gpu=utilization.gpu,power.draw --format=csv,noheader 2>/dev/null | head -1)"
  echo "RECEIPT end $(date -u +%FT%TZ) sum-of-exits $rcs"
} > "$DIR/receipt.txt" 2>&1

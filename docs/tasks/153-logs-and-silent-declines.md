# Task 153: the logs that never rotate, and the decline that writes no row (gx10-1)

**Box:** gx10-1. **Written:** 2026-10-10 by the planning session. **Results:**
`docs/results/153-logs-and-silent-declines.md`. Two small named items that have
sat on the open list; neither needs Ryan.

## A. The logs

`~/.local/state/hexapod/log/brain.log` has never rotated: 533 MB, first stamp
2026-09-06, 32 days (results 148 section 7.4); `perception.log` 251 MB; `$HOME`
96 percent used, 37 GB free. Both units write by
`StandardOutput=append:` (perception.service:243-244 and the brain's
equivalent), so rotation is not the process's and a `logrotate` `copytruncate`
is the shape that fits an appending unit without a reopen signal.

1. Read first: both units' `StandardOutput`/`StandardError` lines as
   `systemctl --user show` reports them; whether a user `logrotate` timer
   exists; the disk's free space.
2. A user-level logrotate config under `~/.config/logrotate/` (or the repo's
   `deploy/` with an install step, your call, recorded) for both files:
   `copytruncate`, daily, keep 14, compress after the first; a user systemd
   timer that runs it. Nothing deleted that exists now: the current files are
   rotated, not removed, and the brain's privacy rule stands (the logs carry
   transcripts; a rotated file is the same file and stays on the box).
3. The first rotation driven by hand and verified: the live file truncated with
   the unit still writing (a new line lands after), the rotated copy present
   with the right size, `df` before and after, both units' ERROR counts in the
   following minute 0.
4. The readers: every tool and test that opens `brain.log` by path (grep the
   path, not the name) is checked against a truncated file; a reader that
   windows by position (the `tail` rule) is unaffected; one that assumes the
   file's first line is the boot's is not, and is named.

## B. The decline that writes no row

`sev.py:2661-2667` writes `filtered_absent` for the motion decline and
`:2673-2684` takes the same decision for the low-fire trigger and returns
without a row, so `sev_call` can stop for 36 minutes with no row saying why
(CLAUDE.md, the state.ts entry; the fail-open-below-ERROR class). Write the row
the motion decline writes, with the low-fire reason, through the same writer;
a test that drives the low-fire decline and asserts the row, red on the pre-fix
code; the census of `filtered_absent` reasons before and after the perception
restart in the results.

## Done

Results 153 with A's `systemctl show` lines, the config, the hand-driven
rotation's figures, the readers checked; B's test and the reason census. Four
gates (the replay arm with the engine stopped, as ruled, until RYAN-DECISIONS
51); gated perception restart for B. One report.

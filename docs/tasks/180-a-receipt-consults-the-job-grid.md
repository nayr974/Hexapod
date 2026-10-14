# Task 180: a receipt refuses to start inside a scheduled model call's window (gx10-2, after 179)

Box: gx10-2 (`tools/four_gates.sh` and its tests; it builds tools). Results:
`docs/results/180-a-receipt-consults-the-job-grid.md`. Author: the planning
session, 2026-10-14. **Serves: none** (receipt tooling); what it protects is
`docs/architecture/personality.md` section 9's briefing and every ambient model
call the nightly pass makes (7.3).

## Why

A four-gate receipt on gx10-1 stops Tier A for about 58 minutes. The brain's
scheduler fires model calls on a published grid (`brain/src/brain/scheduler/
jobs.yaml`, in `America/Vancouver`; the briefing's summarise at :17 every
three hours; the nightly window 01:45 to 04:45 local). A receipt consults
nothing, so twice on 2026-10-14 a fill was nearly killed by the box's own
receipt: the 13:17Z summary finished 94 s before the engine stopped (luck:
gx10-2's diagnosis delayed the launch), and at 18:26Z gx10-1 deferred 176's
receipt by hand to clear the 19:17Z fire. The argument for the tool is that
the receipt consults nothing and the fire is on a published grid; an operator
noticing is not a mechanism. This is not 179's checker, whose value is being
dull and fast inside `make lint`.

## Steps

1. **The receipt reads the grid before the stop.** `four_gates.sh` (or a
   stdlib helper it calls, `tools/job_grid.py`) parses `jobs.yaml`'s cron
   lines in the scheduler's own zone and computes the next fire of every job
   (AMENDED 2026-10-14 on gx10-2's read: `jobs.yaml` declares TWO jobs and
   says so at :22-28; the briefing is registered at runtime from
   `briefing.py:117` and the nightly's cron is computed at `nightly.py:316`,
   so a file-only parse finds one model fire and reads CLEAR through every
   briefing fire; the runtime jobs are a declared table pinned to the brain's
   constants and to an AST census of every `JobSpec(... cron=...)` site)
   whose handler can call a model (the briefing summarise, the nightly
   faculties, scene interpretation's cap window is not a schedule and is
   ignored). If any such fire falls inside `[now, now + the receipt's
   ceiling + a margin]`, the receipt REFUSES to start, prints the job, its
   next fire and the earliest clean start, and exits 95 (AMENDED: the brief
   said 97, which is already the census VOID in `four_gates.sh:256`; a
   refusal must not read as a void; 96 stays the stale-pin refusal). A `--force-window` flag overrides it with the
   reason printed into the receipt's header, for an announced outage.
2. **The helper is driven against known fires** before it is trusted: the
   briefing's `17 */3` in UTC-7 against a known `date -u`, the nightly's
   01:45 local, a DST day (the zone has no fall-back after 2026-03-08; say so
   in the test), and a cron line it cannot parse, which is a refusal
   ("unreadable grid") and never a clear.
3. **The window is the receipt's own ceiling** (the guard's T from the
   header), never a literal; a receipt with a longer ceiling waits longer.
4. **The receipt log carries the read** ("grid: next model fire
   briefing_summarize at 19:17:00Z, receipt window to 19:25Z, CLEAR" or
   "REFUSED") so a later reader sees why a receipt ran when it did.
5. Four gates on gx10-2; the receipt announced to gx10-1; gx10-1 takes the
   new script on its next receipt and records the first grid read.

## Out of scope

- Moving any job's schedule.
- The announced-outage policy (an outage Ryan has not asked to avoid is still
  taken; this tool only keeps a receipt from killing a scheduled call that was
  about to succeed).

## Acceptance

- Results 180 with the driven fires, the refusal exit, the forced override's
  header line, and gx10-1's first live grid read.
- Report once at done.

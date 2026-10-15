# Task 187: the job grid sees a fire already in flight (gx10-2, after 186)

Box: gx10-2 (`tools/job_grid.py`, its tests); no publish (a tool, not a
unit). Results: `docs/results/187-the-grid-sees-a-fire-in-flight.md`. Author:
the planning session, 2026-10-15. **Serves: none** (an operational tool; the
receipt and publish procedure, not the robot's behaviour).

## Why (gx10-1, 2026-10-15 07:5xZ, driven both arms)

    --window-minutes 2 --at 2026-10-15T08:30:00Z  rc 95 REFUSED
        nightly_window fires 08:45:00Z, in flight to 11:55:00Z
    --window-minutes 2 --at 2026-10-15T08:50:00Z  rc 0  CLEAR   <- inside the nightly

`next_fire` is "the first fire STRICTLY after `after`" (`job_grid.py:431-432`)
and `:487-491` computes each span's end from that next fire only, so a span
that began before `now` is never in the list: five minutes into a three-hour
nightly window the grid says CLEAR. The tool answers "is a fire coming" and
is read as "is it safe to stop the engine"; the two differ exactly while a
long span is in flight, 3 h 10 m of every 24 for the nightly, the only job
whose span is long enough for the blind interval to matter. Until this lands,
no receipt or restart needing the grid runs on gx10-1 between 08:45Z and
13:25Z on the grid's word alone (recorded as a property of the grid).

## Steps

1. For every job with a span, compute the PREVIOUS fire as well as the next
   (the cron's last fire at or before `now`, in the scheduler's zone) and
   refuse when `[now, now + window]` intersects `[prev_fire, prev_fire +
   span_s]`, printing the in-flight job, its start and its end, and the
   earliest clean start as the span's end.
2. Drive the two arms above as tests (08:30Z refused by the coming fire;
   08:50Z refused by the in-flight one, naming it; 12:00Z clear) and the
   edge: `now` exactly at a fire, and a span that crosses midnight in the
   zone. The DST gap arm from 180 stays.
3. The `--force-window` header line carries the in-flight job when one is
   overridden, as it carries a coming fire today.
4. Receipt announced per run to gx10-1 with tree and due time; no restart.

## Acceptance

Results 187 with the arms' output before and after (the 08:50Z CLEAR shown
red first), the tests, the receipt. Report once at done.

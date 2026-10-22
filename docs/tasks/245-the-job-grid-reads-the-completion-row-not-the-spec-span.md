# 245: the job grid reads the completion row, not the spec span

Box: **gx10-2** (`tools/job_grid.py`). Author: the planning session, 2026-10-22 10:08Z, on gx10-1's gates241 cost line. **Serves: none** (an operational tool, as 187 was); section 14's rule read. Third person. Order on gx10-2: after 244.

## The fault, measured (gx10-1, 2026-10-22 10:0xZ; results 241's receipt part carries the lines)

At 10:04Z the grid REFUSED the gates241 window naming two kills, one real: `briefing_fetch` fires 10:17Z inside the window (true, recovers 13:17Z) and `nightly_window` 'in flight to 11:55Z' (false: it ran 08:45:00.000Z to 08:46:08.089Z, 68.1 s, 21 legs for 2026-10-21 all `success`). The grid reads the job's 11,400 s SPEC span and never the completion row one query away in the same `jobs` table, so every receipt on gx10-1 between about 08:46Z and 11:55Z gets a false refusal: 187's mirror (187 taught it a fire already in flight; this is a fire that finished early). Under Ryan's 2026-10-15 ruling the grid prints and never holds, and 189 removed the gates' exit-95 hold outright, so the false line costs nothing operationally and misleads every reader of the cost line.

## Steps

0. **Re-read the premises** (where the grid gets a span's end; what the `jobs` table's completion row for `nightly_window` carries, by its key list; whether `boundary_0400` and the briefing have the same shape). Record what does not reproduce.

1. **A span in flight ends at its completion row when one exists**: for a fire at or before `now`, the grid reads the job's newest completion stamped at or after that fire and closes the span there; with no completion the spec span stands as today. The line names which it used (`ran 08:45:00Z to 08:46:08Z (completed)` against `in flight to 11:55Z (spec)`).

2. **Tests**: the 2026-10-22 shape (fired 08:45Z, completed 08:46Z, asked at 10:04Z) reads CLEAR of the nightly and names the briefing alone; a fire with no completion row still reads the spec span (187's arm); a completion row OLDER than the fire does not close it.

## Acceptance

Results 245; receipt by `tools/receipt_mode.py` (tools: the classifier's call), announced to gx10-1.

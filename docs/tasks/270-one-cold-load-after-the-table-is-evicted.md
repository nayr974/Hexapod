# 270: one engine cold load after the PLE table is evicted

**Serves `docs/architecture/personality.md` section 12** (the body plan's
boot: the brain waits for its engine); no row moves. Box: gx10-1 (the live
engine, one announced outage). Results:
`docs/results/270-one-cold-load-after-the-table-is-evicted.md`. The outage is
under Ryan's standing word (2026-10-15: downtime is not a concern; the job grid
prints and never holds); the restart is owned by the armed watcher per
`tools/four_gates.sh`'s header, armed BEFORE the stop, the stop refused if it
did not arm. Receipt not needed unless a file outside `bench/` and `docs/`
changes.

## Why

Results 265 (gx10-1): the barrier's bound of 877.2 s was set from 42 served
cold loads, worst 584.5 s, all of them with the weights never page-cache
resident; the unsampled regime is a load after the 26.82 GiB PLE table has
been evicted, which unlike the weights can be partly resident. No load in the
record follows a bulk write. One measured load in that regime says whether the
bound covers it or the next bulk write on the NVMe costs a restart cycle.

## Steps

1. Before: `mincore` over the PLE table (the file from the live container's
   argv and environ, named), resident pages and fraction; `buff/cache`; the
   live argv captured by `live_plan.py capture`; the brain's pid; the job
   grid's line naming the job the window kills; the receipt-hold announcement
   to both sessions and the take ref for the window.
2. Arm the watcher (90 min, starts the engine unconditionally), read its first
   log line, then stop the engine by its unit or `docker stop -t 30` as
   `live_plan.py` does, never `docker rm`; evict the table with
   `posix_fadvise(DONTNEED)` over the file (a tool under `bench/270/`, dry
   run printing the path and size first), `mincore` after showing the drop;
   do not touch the weights.
3. Start the engine by the same route every boot uses; a 1 Hz record of
   `buff/cache`, `MemAvailable` and the container's log tail from start to the
   serve line; the load time by the SAME definition results 265 used (serve
   line minus container start), printed beside 265's worst and the 877.2 s
   bound; `mincore` of the table at serve.
4. Up is a real completion on `qwen3.8-flash-next`; the watcher cancelled only
   on that; the brain's barrier line (`wait-engine.sh`, elapsed) read from the
   journal or `brain.log` for this boot; the window's cost per 193 step 7 (his
   turns inside [stop, serve] against ERROR runs, queries, control).
5. Results: the three `mincore` readings, the load time against the
   distribution, the verdict on the bound, the window's cost, and the one
   sentence on whether the next bulk write is safe.

Constraints: no `docker exec`; no `pkill`; the stop names its pid or unit; the
scratchpad on the NVMe is named and `du` read at close; `qwen38-flash`,
`qwen38-flash-rollback-ee687353b1c1`, `qwen38-flash-retained-654c40bdb5f6` are
never removed; `~/.cache/qwen38-mia-runtime/` never deleted; nothing plays
music or unmutes the mic; no Pi, no other box; counts by default (decision
107); report once at DONE in the fixed shape.

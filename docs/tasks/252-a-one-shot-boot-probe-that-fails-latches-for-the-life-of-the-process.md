# 252: a one-shot boot probe that fails latches for the life of the process

Box: **gx10-2** (`brain/src/brain/app.py`); **gx10-1** publishes and reads. Author: the planning session, 2026-10-22 14:15Z, on gx10-1's 243 step 0. Serves **`docs/architecture/personality.md` section 7** (one continuous character: the prompt prefix the robot thinks from is aligned and cached, or the robot pays for every turn) and section 14's rule. Third person. Order on gx10-2: after 228 and 244, before 250.

## The fault, measured (gx10-1, 2026-10-22 14:xxZ; results 243 carries the queries)

After the 08:15Z power cycle the brain started at 08:21:03Z with Tier A refusing connections. `_align()` is called ONCE (`app.py:2395`) and its failure path (`:4405-4412`) logs and returns with `self.aligned` None, so the brain served an UNALIGNED prefix for 5 h 33 m, 08:21:03Z to the 13:54:03Z restart, with no `prefix aligned` or `prefix REaligned` line between; the engine's return at about 08:27Z did not and could not fix it (recovery needs a tool-family change, the nightly rebuild, or a restart). The warm loop, by contrast, retried every two minutes and healed unaided. Two more one-shot probes latch the same way: the `models.lock` comparison on the start row, and engine boot verification, which recorded `unavailable / boot identity unavailable / lock_agrees NULL` for that boot against `verified 1 1` after the restart. The `open_ledger` shape, third instance; 243's Tier A barrier removes the BOOT race and the latch survives any LATER outage, so the two are separate fixes.

## Steps

0. **Re-read the premises** (every one-shot probe in `app.py`'s start path and what each sets on failure; what the warm loop's retry looks like, since it is the pattern that works; what a realignment costs and what already triggers one; whether `self.aligned` None degrades anything beyond the cache hit rate). Record what does not reproduce.

1. **Every boot probe that can fail on a dead engine retries until it succeeds**, on the warm loop's cadence or its own, and writes a row when it finally does (`prefix aligned` with the delay, `engine_boot_verified` with the delay); a probe that latched is a row a census can read (the fail-open rule), never a silent None. The alignment realigns on the engine's return without waiting for a tool-family change.

2. **Tests**: a fixture with the engine refusing at boot and answering N ticks later, asserting the alignment, the lock comparison and the boot verification each land after the return with their delay on the row; a reverse-apply showing the pre-fix None held for the fixture's whole life.

3. **The read** (gx10-1): the next engine outage that spans a brain boot or a receipt window, the three rows' delays read beside the serve line.

## Acceptance

Results 252; receipt LIGHT by the classifier (brain), announced to gx10-1. The 7 row annotated.

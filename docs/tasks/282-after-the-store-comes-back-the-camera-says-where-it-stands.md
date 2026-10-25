# 282: after the store comes back, the camera says where it stands

**Serves `docs/architecture/personality.md` section 2** (row 2.1, the camera's
state as the console and the mind read it). Box: gx10-1 (perception's state
machine and the store are its). Results:
`docs/results/282-after-the-store-comes-back-the-camera-says-where-it-stands.md`;
raw under `bench/282/gx10-1/`. Receipt by the classifier, mode as it falls,
the reason line quoted in results (a `perception/` path makes it FULL). After
275, before 280.

## Why

274 step 2 (gx10-1, 2026-10-25) found 8 outages never closed; it fixed the 7
that were a perception restart mid-fault and left the 8th because its closing
`camera_recovered` row went to a DEGRADED store sink and was dropped
(`store_upgraded` with `attempts: 28, degraded_s: 170.016, replayed: 0`, the
successor's `since` inside that window). `replayed: 0` is task 219's decision
and stands (`perception/src/perception/tick.py`, the sink's docstring: rows
written while degraded have no ids, their order is lost, and a replay would
write stale `room_now` over the live one). The camera's defect is different:
the camera's state is a STATE, not a stream, and the live state machine knows
it at every tick. A reader of the store must be able to tell an outage still
open from a close that was lost.

## Steps

0. **Census, counts and queries.** `store_upgraded` rows all-time; for each,
   whether a `camera_fault` with no later `camera_recovered` lies inside its
   degraded window (the lost close); the 8th outage named by id as the fixture
   where OLD and NEW readers disagree.
1. **One row from live state, not from the buffer.** When the sink upgrades,
   the camera state machine writes its CURRENT state once: `camera_recovered`
   if the camera is `ok` and the open outage's `since` is known (the close the
   store never saw, stamped NOW with a `late_close: true` field carrying the
   degraded window, never back-dated), or a fresh `camera_fault` carrying the
   standing `since` if a fault still stands. Nothing buffered is replayed; the
   row comes from `_fault_since` and the current state. The writer is the
   state machine, called from the upgrade commit after the counted row lands.
2. **Test.** The fixture degrades the sink, drives a fault and a recovery
   while degraded, upgrades, and asserts exactly one late close with the
   right `since`; the pre-fix code is seen to leave the outage open. A second
   arm upgrades mid-fault and asserts the fault row, not a close. Every reader
   of `camera_recovered` (console, `camera_recovery` row, 274's blind census)
   is checked for how it treats `late_close` (blind time is the window's upper
   bound, not exact), `HEALTH_WRITES` and `row_keys` updated in both copies.
3. Results: the census with queries, the row as written on the fixture, the
   readers' handling, row 2.1 moved. The publish is the perception restart's
   (`tools/restart_ordered.py`), step line as the rules say.

Constraints: no replay of buffered rows (219 stands); the live tree receives
the change by pull alone; `-m "not live"`; counts by default; secrets never in
argv or messages; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-25 15:15Z: ONE MORE STEP, THE HAND TOOL's DRY RUN MUST NOT OPEN THE LIVE STORE (gx10-1's finding, 2026-10-25)

`tools/camera_wayback.sh`'s gate 2 calls `Store.open` under `DRY_RUN=1` too, which on gx10-1 contends for the write lock the live brain holds; the documented dry run is therefore unsafe against the live store as written (it did not fire: the agent pointed `HEXAPOD_STORE` at a scratch sentinel). Step (gx10-1, in 282 since both are camera-store seams): under `DRY_RUN=1` the script reads the outage state by a read-only route or prints `DRY RUN: store not opened` and skips gate 2's read; the test drives `DRY_RUN=1` with `HEXAPOD_STORE` pointing at a path that must not be opened and asserts it was not.

## RULING 2026-10-25 23:26Z (sent in a message mid-task, appended at the landing): THE 7 PRE-274 UNCLOSED OUTAGES STAY OPEN

The seven outages that ended at a `tick_stopped` written before 274 landed carry no `camera`/`camera_since` keys and no closing row; 282 writes nothing for them. They stay open in the record, listed as right-censored with their cause (results 282's 1.3 part), never closed by a value chosen after the fact. 282 DONE 2026-10-25 23:26Z (code and record d83a8e42, follow-up bd9ce03d).

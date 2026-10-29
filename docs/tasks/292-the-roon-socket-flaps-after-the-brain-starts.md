# 292: the Roon socket flaps a quarter of an hour after the brain starts

**Serves `docs/architecture/personality.md` section 9 (the hands: the Roon tools).** Boxes: **gx10-1** reads the log (step 1; the brain and its log are here); **gx10-2** reads the library and fixes at our boundary (steps 2-3; 222's seam is its work); gx10-1 publishes and reads (step 4). Results: `docs/results/292-the-roon-socket-flaps-after-the-brain-starts.md` (each box appends). Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-26 06:26Z, from results 290's 1.2 part. Order: gx10-1 after 290 step 2b and 288; gx10-2 after 290 step 3 and 291 step 2. Third person.

## Why

Twice in the record the brain's `roonapi` socket has gone into a reconnect storm that only a brain restart ended: on 2026-10-2x, 383 cycles at 3.3 s from 03:31Z to 03:52Z with `brain.log.1` rotated at 186 MB (CURRENT, the 251c window), and on 2026-10-26, 364 cycles from 05:30:00Z, fifteen minutes after the 05:15:34Z restart, 18 per minute at 06:10Z, each cycle `on_error Connection to remote host was lost.` then `WARNING Socket connection lost! Will try to reconnect in 20s` (results 290's 1.2 part). Eighteen cycles a minute under a 20 s reconnect wait means more than one socket is reconnecting at once. Every Roon call inside the storm fails `Connection is not (yet) ready!`, which is what Ryan met tonight. Task 222 fixed one defect at this boundary (the keepalive shim dead on websocket-client 1.9.2, `install_keepalive_fix`); this is the next one, and a fault that recurs gets a tool, not a restart.

## Step 1 (gx10-1): the storm's shape, from the log

Bounded to the 05:15:34Z child and to the 2026-10-2x boot: the first cycle's preceding 60 s of `roonapi` lines (what dropped first), the inter-cycle interval distribution, the number of distinct reconnecting threads or sockets if the lines carry one (thread name, object id), whether the interval is 20 s per socket, the count of `_socket_watcher`/reconnect lines against `on_error` lines, and whether the storm ended before the restart on either boot. Counts and shapes by default; a line quoted where the finding needs it. Also the core's side if visible: does the core's own log or `/api` show the extension connecting repeatedly (results 286's 1.9 part says Roon exposes no extension list; say so if nothing is readable).

## Step 2 (gx10-2): the library's reconnect path, read

`roonapi` 0.1.6 (package blob from the venv's metadata): `RoonApiWebSocket`, `_socket_watcher`, the reconnect timer, what happens when `on_close` and `on_error` both fire for one drop, whether a reconnect creates a new socket while the old one's thread is still alive, and what the core's side does when two sockets register one extension id. The hypothesis to test, written before the read: each drop spawns a reconnect without reaping the previous socket, so sockets multiply and the core closes each as a duplicate registration, which is the storm. The read confirms or names the actual path with file:line and the package blob.

## Step 3 (gx10-2): the fix at our boundary, and the detector

At 222's seam (`install_keepalive_fix` installs our subclass before `RoonApi` is built): one live socket per adapter, a reconnect that reaps the old socket first, and a backoff that clamps its exponent. A storm detector in the adapter: more than N reconnects in a window (N from step 1's healthy base rate, stated) writes one countable ledger row (`roon_socket_storm`, with the count and window) and rebuilds the client ONCE through `RoonAdapter.connect`'s own path, never a brain restart; a second storm inside the hold writes the row and stops trying, the status line saying so. Tests drive the installed library's reconnect twice and assert one socket survives; the detector is seen to fire on a seeded storm and stay quiet on the base rate; `roon_search` inside a storm reports `timeout`, not `library` (290 step 3's reading).

## Step 4 (gx10-1): publish and the read

The gated restart, then the cycle count in the first 15, 30 and 60 minutes, and the storm row's count over the next day (0 expected and read as a ZERO AGAINST ITS BASE RATE: the two storms so far both began within 15 minutes of a boot, so a day with no storm is one observation, stated as such).

Constraints: the Roon token and the core's address never printed; no `docker exec`; `-m "not live"` on gx10-1; nobody plays music; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-26 07:13Z: THE CAUSE IS MEASURED (gx10-1, results 290's 1.2a part), STEP 2's HYPOTHESIS IS REPLACED

The storm is 23 cycles per minute, 21.02 s per socket, 9 reconnect loops at once; its cause is a LEAKED `RoonApi` per integration family build: the integration probe runs every 600 s (`next_probe_s 600`, read from the child), each probe builds the family again through `_family` and `RoonAdapter(host, port, token)`, and the previous client's socket thread is never closed, so clients accumulate until the core and the reconnect timers fight. Step 2 reads the build path for that, not the library's reconnect path; step 3's fix is ONE adapter per integration, built once and reused across probes, the old client closed on any rebuild, with the detector as written. The 06:44:55Z restart (ruling: the two 05:05Z runs were 280's outage edge, verified from the gate log) cleared it: 0 cycles at +15 min against the 05:15Z boot's 2.

## AMENDMENT 2026-10-29 03:18Z: THE VERDICT IS IN, AND STEP 4 GAINS A THREAD READ (gx10-1's +15/+30 reads of the 02:46:14Z boot)

The fix holds past the point where the storm always returned: 0 storm lines at +15 and +30 minutes against the old boot's 2 and 60; one socket to the core at both marks against the old peak of 116. UNMEASURED, not clean: threads 29 at +1 min, 49 at +15, 70 at +30 (about 1.4 per minute, RSS 427 to 572 MB), an order of magnitude under the old child's 379-488 but with no established steady state. Step 4 (gx10-1), on the NEXT boot (290 step 4's restart ends this specimen): thread count and RSS of the `pgrep -P` child at +1 h, +3 h and +6 h, the same instrument, into results 292; a count still climbing at +6 h is a second leak and a brief; a plateau is the steady state written down once.

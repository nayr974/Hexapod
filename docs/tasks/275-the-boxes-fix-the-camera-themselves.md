# 275: the boxes fix the camera themselves

**Serves `docs/architecture/personality.md` section 2** (row 2.1, the blind
room block; gx10-1 moves the row, the planning session re-tenses the prose).
Box: gx10-1 (`perception/`, worktree; replays per the perception rule; the
Pi link is its). Results: `docs/results/275-the-boxes-fix-the-camera-themselves.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
After 273 and 274 (274 makes `camera_recovered` fire on a fresh frame; this
brief's rungs read that writer, so it is built on top of 274's commit).

## Ryan's word (RYAN-DECISIONS 109, answered 2026-10-24, his own session)

"the camera is already fixed. I would prefer the boxes do any fix themselves"

Effect, ruled by the planning session on that word: gx10-1 owns the Pi
camera's recovery end to end. The Pi allowlist for gx10-1 widens from GET
(`/status`, the camera headers) to the app way back (`/api/apps/stop-current-app`,
`/api/apps/current-app-status`, `/api/apps/start-app/<old>`) and to ONE root
command on the Pi, `sudo -n systemctl restart reachy-mini-daemon`, from
gx10-1's own Pi login by its key. That is the whole grant: no other `sudo`, no
other Pi route, nothing on gx10-2. The 2026-10-14 GET-only allowlist and the
"only while he is reachable" clause of the daemon rule are withdrawn by this
word; CLAUDE.md's Pi line is amended in the same push as this brief.

## Why

The camera stalled 2026-10-23 22:57Z and stayed stalled until Ryan restarted
the body app himself at 04:59Z (results 272): six hours blind with the robot
telling its ledger every tick and him once, at 04:38Z. The automatic recovery
path in `ingest_head.py` returns None unless the state is `dark`, and `dark` is
4 of 47 outages all-time; the 2026-10-23 stall was `error` then `frozen` and
never `dark`. The lever was his because the rules said so; he has now said
otherwise.

## Steps

0. **The root reading.** From gx10-1's own Pi login, once: `sudo -n true;
   echo $?`, the number recorded in results with the stamp. 0 means rung 2
   below is available. Anything else means it is not: record it, build rungs
   1 and 3 only, mark rung 2 UNAVAILABLE in the row's vocabulary, and the
   planning session opens the sudoers step for Ryan (a `NOPASSWD` entry for
   that one command). This is the only `sudo` probe and it is authorised by
   the word above; results quote the word beside the reading.
1. **The bound comes from the census.** Over the 47 outages (distinct
   `$.since`, results 272's query) and 274's step 0 per-row truth: how long
   each outage ran before it closed, split by kind. The recovery fires only
   on a fault older than a bound chosen from that distribution so that the
   outages which healed on their own are not restarted (the floor rule: a
   threshold is set from the measured distribution, never by analogy); the
   bound and its derivation go in results and in the row's `bound_s`.
2. **The ladder, in perception's camera leg** (the state machine 274 fixes;
   one owner, no second watcher). On any fault kind (`error`, `frozen`,
   `dark`) past the bound: rung 1, the app way back by the four-call route
   (stop, poll until neither the shell nor error, start the old app, poll
   running), then wait a bounded time for a FRESH frame (new `seq`, fresh
   `X-Frame-Age-Ms`); rung 2, if step 0 read 0, the one root command over
   ssh, then the same wait; rung 3, give up for a cooldown. One
   `camera_recovery` row per rung attempted (`rung`, `outcome`, `since`,
   `blind_for_s` when the frame returned, `bound_s`), the key declared in
   BOTH `row_keys` modules, a counter on `tick_summary` for the rest. A
   flapping camera is not restarted in a loop: attempts per hour are bounded
   and the bound is on the row. The daemon restart is one process's wedge
   (the 2026-09-28 rule); the ssh key path comes from the environment with
   no code default, the command is a constant, nothing of the Pi's enters an
   argv but that constant.
3. **Tests, red first.** The fixture is the 2026-10-23 stall by the
   production path (an `error` fault, then `frozen`, a refused fetch); the
   pre-fix code is seen to fire nothing. The Pi calls are stubbed and the
   test asserts the CALL sequence and the wait; an arm with step 0 read
   non-zero asserts rung 2 is skipped and the row says UNAVAILABLE; a
   flapping arm asserts the per-hour bound. A test of this must not be able
   to restart the real Pi: the stub is the fixture's, asserted by
   `inspect.signature` against the production caller.
4. **Dry run then live.** The committed helper is driven with `DRY_RUN=1`
   printing argv against the live Pi's status before any live arm. The first
   live firing is OWED: nobody fakes a stall on the robot (its session is
   not a bench); results name the read that will be taken when the next
   outage comes (the row, the Pi's app status before and after, the first
   fresh frame).
5. Replays per the perception rule (`~/bench-archive/31`); the receipt
   names skipped gates; the perception restart ordered
   (`tools/restart_ordered.py`). Results: step 0's number, the bound and its
   census, which rung each of the 47 outages would have reached, the suite
   count, row 2.1 moved.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no
`docker exec`; no `pkill`; the Pi routes are exactly the ones named above and
nothing else; the ssh key is never printed, copied or put in a message; no
secret on a command line; counts by default (decision 107); `-m "not live"`;
report once at DONE in the fixed shape.

## AMENDMENT 2026-10-24 18:44Z: STEP 0 WAITS ON RYAN'S OWN WORD; RUNGS 1 AND 3 DO NOT (gx10-1's objection, upheld)

gx10-1 refused step 0 a third time and is right on the record: Ryan's sentence is about who fixes, not about `sudo`, and the written 109 assigned `sudo -n true` to him and called the worker's refusal right. The planning session read a root grant into a preference; that reading is withdrawn. Step 0 runs only on one of two things from Ryan's own session: the number `sudo -n true; echo $?` prints on the Pi, or the words that gx10-1 may invoke `sudo` on the Pi for that one command (RYAN-DECISIONS 110). Until then rung 2 is UNAVAILABLE in the row's vocabulary and the brief is built without it: rungs 1 and 3 on his word above (`tools/camera_wayback.sh` is the app route, already dry-run), the bound from the census, the row, the tests, the replays. The brief's "Effect" paragraph's root clause and CLAUDE.md's amended Pi line are read under this amendment: the root command is the boxes' own ONLY once 110 is answered. The trigger is on every fault kind: the live predicate `health.state != CAMERA_DARK` (`ingest_head.py`, "verify this" line) covers 4 of 47 outages and none of the 2026-10-23 stall.

## AMENDMENT 2026-10-24 18:46Z: RYAN ANSWERED 110; STEP 0 RUNS AS WRITTEN

His words, his own session: "no, you understood my answer. gx10-1 may use sudo if it has access". Step 0 is gx10-1's own under that word: `sudo -n true; echo $?` on the Pi, the number recorded with the stamp beside the quote. On 0, rung 2 is the one root command; on anything else rung 2 is UNAVAILABLE in the row's vocabulary, built without, and a sudoers line is put to Ryan as a new question rather than assumed from "if it has access". The previous amendment's hold is lifted; everything else in it (the trigger on every fault kind, rungs 1 and 3, the bound from the census) stands.

## AMENDMENT 2026-10-24 19:22Z: THE 2026-10-23 STALL WAS `frozen` THROUGHOUT (gx10-1's results read)

The Why's "`error` then `frozen`" is corrected: 0 of this outage's 2,160 `camera_fault` rows carry `state='error'`, all 2,160 are `frozen`; an error shorter than `dark_after_s` (15 s) writes no row, so a passage through error is unrecorded, not shown. "Never `dark`" stands. The trigger on every fault kind is unchanged.

## AMENDMENT 2026-10-25 11:02Z: STEP 2's "ONE OWNER" IS ALREADY FALSE, AND THE WAYBACK ROW IS UNDECLARED (gx10-1's readings, 2026-10-25 10:5xZ, accepted as the ruling)

(1) The live brain constructs `brain.body.camera_heal.CameraHealWatcher` polling the same camera, DISARMED (`BRAIN_CAMERA_HEAL_ARM` absent in the child's environ, names only; its boot line reads `armed=False`; two `camera heal` lines in `brain.log`, both at the 09:05:15 restart). Ruled: perception owns the ladder, the brain's watcher stays disarmed, nothing in `brain/` is armed by this brief, and the exclusion is MECHANICAL: rung 1 refuses, with an outcome in the row's vocabulary, on store evidence of a recent brain-side heal; results state that arming both actuators is a config error whose lever is Ryan's `BRAIN_CAMERA_HEAL_ARM` line in `brain.env`. The retired dark-only `AppRestarter` (`ingest_head.py`, docstring at `:1778-1786`, blob eeec9f0b; its `consider()` returns None for every non-dark state, so 43 of 47 outages recorded nothing) is not widened. (2) `camera_heal`'s constants (bound 120 s, floor 900 s, 3 per hour) are NOT adopted: 275's bound comes from the outage distribution by the floor rule; agreement near 120 is reported as agreement with the arithmetic shown. (3) `tools/camera_wayback.sh` writes a `camera_wayback` event (its line 93) declared in NEITHER `brain/src/brain/row_keys.py` nor `perception/src/perception/row_keys.py` (grep count 0 in each, planning session, 2026-10-25): rung 1 wraps that script, so this brief declares the event in both copies with the ladder's row, `tests/rules/test_row_keys.py` holding them equal.

## AMENDMENT 2026-10-25 11:04Z: RUNG 1 IS A PYTHON LEG, NOT A WRAP OF THE SHELL TOOL (gx10-1's three readings, accepted)

The previous amendment's "rung 1 wraps that script" is withdrawn. Perception spawns no process today (zero sites by every spelling; `brain/src` has 38); `tests/conftest.py`'s outbound-socket guard says in its own text (`:377-378`, blob 39c1a68a) that it does not reach a subprocess, so step 3's "a test must not be able to restart the real Pi" would have no mechanism behind a shell-out, and `inspect.signature` nothing to bind to; and `tools/camera_wayback.sh` imports `brain.console.perception_views` (`:219`, `:371`), which would make a perception fault decision depend on `brain/console` through a shell. Rung 1 therefore re-implements the four-call way back in perception over stdlib http (the layer `_post` in `ingest_head.py` already uses), the stub an object asserted against the production caller by `inspect.signature` with a default that cannot reach 192.168.88.2; the script stays the hand tool and step 4's dry-run proof; the two routes' URL paths are shared constants. Clause (3) stands: `camera_wayback` is declared in both `row_keys` copies beside the ladder's key, the script's row and rung 1's row sharing the one spelling.

## AMENDMENT 2026-10-25 15:15Z: STEP 4's DRY RUN IS THE OFFLINE ARGV, AND THE REPLAY RED IS ATTRIBUTED BEFORE "LANDED" (gx10-1's readings, 2026-10-25 15:0xZ)

(1) `DRY_RUN=1 tools/camera_wayback.sh` exits 2 at gate 1 whenever the camera is well, and `camera_recovery.py` has no dry-run path, so the brief's step 4 form is not obtainable on a healthy robot. The form accepted instead: the rung-2 argv built offline from the landed constants with `post`/`get` replaced by functions that raise, asserted equal in its last five elements to `DAEMON_RESTART_COMMAND` and carrying nothing but ssh, `-i`, the key path and the target; with the names absent it builds nothing and reports `unavailable`. No key read. Results record the deviation. (2) The replay gate at 4a331592 is RED: `test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682]`, child exit 139 (SIGSEGV), stderr `[nvimgcodec] Failed to retain CUDA primary context`; no re-run (the rule forbids it twice over). The control gx10-1 is running (same case at ee9bfeb3, GPU characterised either side) decides attribution: red at both is the machine, red at 4a331592 alone is the diff, green at both a transient said plainly. 275 is not LANDED until that reads, though its code is in force unarmed. Results 130's tally gets the event either way.

## AMENDMENT 2026-10-25 15:35Z: THE BOUND IS DERIVED ON THE LADDER's OWN SUBJECT, WITH A MARGIN (ruling on gx10-1's two findings, 2026-10-25 15:4xZ)

(1) The quantity the ladder compares is `health.fault_s`, anchored at the first fault and cleared only by a fresh frame, so a `dark` fragment and its successor are ONE episode to the ladder. The bound is therefore derived over MERGED episodes, the same subject: the three successor halves (29.416, 30.682, 46.808 s) become 205.663, 107.173 and 169.929 s. Whether each merged episode qualifies as a self-heal is measured, not assumed: a fresh close with a new salt and no evidenced intervention inside the merged span (body-app restarts, `camera_wayback` rows, Ryan's restarts by his word) qualifies; any that fails is listed with the evidence. The bound is the maximum qualifying merged duration; if all three qualify it is 205.663 s and the extra blindness on a stall (about 97 s on the 13 that reach rung 3) is stated plainly in results and to Ryan, who can move it. (2) The comparison carries a MARGIN: `BOUND_S` is the maximum plus one tick interval (the writer's cadence, read from the tick), the test is strict `<`, and an arm drives the boundary from both sides (the maximum itself is rung 0; maximum plus two ticks fires); a second arm asserts `BOUND_S > max(self_heals)` strictly, so a future re-derivation cannot set them equal. (3) The `camera_recovery.py` comment's `28/6/0/13` is corrected to the settled `29/5/0/13` in the SAME commit as (2), one FULL receipt, not slipped into 282. (4) Results carry the provenance fault: three publications of one instrument (`bound.py`) whose candidate set had no `camera_recovered` row, and a 'reproduction' byte-identical to the original expression; outage #8 is rung 0, its end of blindness in (101.745, 107.173] s.

## AMENDMENT 2026-10-25 15:37Z: THE CODE COMMENT CARRIES NO CENSUS (gx10-1 raised the collision between clauses (2) and (3))

Clause (3) is replaced: the `camera_recovery.py` comment stops restating a measurement. It names the thresholds' SHAPE (`BOUND_S`, `+210`, `+360`), says the bound is derived in results 275 and points at that file's part; no figures. A comment restating a census went stale twice in one day; the results file is where a dated figure lives, labelled by the bound and population it was projected under (`29/5/0/13` over 47 is the projection under the landed 108.604 s and is published as that). The margin in clause (2) is for a well-defined strict comparison only, one interval of the cadence at the writer that stamps `fault_s`, named beside the bound; no physical safety margin is intended, since a false rung-0/rung-1 boundary costs one way-back call on a camera about to heal. The extra-blindness figure and the rung-3 set are re-derived under the new bound over the merged population, with its own denominator.

## AMENDMENT 2026-10-25 16:12Z: THE BOUND's POPULATION IS A CAMERA STALLING UNDER WATCH (ruling on gx10-1's merged derivation)

gx10-1's derivation: the `was == CAMERA_OK` guard means `frozen`->`error` does not re-anchor either, so 47 recorded outages are 39 merged episodes (8 pairs); the landed docstring's freshness rule (`ingest_head.py`, `_recompute`'s 26/13/0) is the discriminator, not the census's D1 alone; one old self-heal (46.808 s) had an `app_restart_requested` row 0.108 s inside the predecessor's span and FAILS; 10 of 11 qualify. Ruled: (1) episode 1 (267.947 s merged) is EXCLUDED on the cold-start ground alone: its span opens 8 ms after a `tick_started` that ends a seven-hour perception outage, a cold start finding no frames, not a camera stalling under watch; the population the bound protects is the latter, and the brief says so now. It is NOT excluded on its salt reading, which would also invalidate the row that set the landed bound. (2) `BOUND_S` = 205.663 + 1/`pull_hz` = 205.734 s, thresholds 205.734 / 415.734 / 565.734, census over 39 of 25/1/0/13; the margin is the writer's declared cadence (`period_s = 1.0/pull_hz`), the measured period (0.088 s) stated beside it so nobody reads the margin as a real tick. (3) The `MIN_ATTEMPT_GAP_S` comment's "three gaps under the floor" becomes one, fixed in the same FULL commit. (4) Results state the trade in Ryan's terms: first attempt at 3 min 25.7 s instead of 1 min 48.6 s, give-up at 9 min 25.7 s instead of 7 min 48.6 s, 97.130 s longer blind on each of the 13 stalls that reach the give-up; he can move it.

## CORRECTION 2026-10-25 16:55Z: THE REPLAYS RAN GREEN INSIDE GATES275 (gx10-1's correction of its own premise)

The 15:1xZ amendment's clause (2) rested on a false premise: `make test` runs the suite and then `pytest -q -m replay` as its third command, and gates275's `test.log` carries that second summary (`5 passed, 2 skipped`, engine down, 13:38Z) thirteen lines below the first. The perception rule's condition was met by the receipt itself; the 15:01Z red was a second run of the same gate on the same tree, and the honest sentence is 'green inside the receipt, red by hand ninety minutes later, the kernel says why'. The amendment's text stays as written (a record is appended, not rewritten); the attribution work and the `journalctl -k` rule stand. Also: results 130's 'chain' is gx10-1's (`kgrctxAllocCtxBuffers`); gx10-2's 559 `NV_ERR_NO_MEMORY` lines this boot are all `_memdescAllocInternal`, one burst on 2026-10-24, so 130's row names its box; the replay selection is SIX plus one collection-time skip (`tests/rules/test_perception_sev.py`'s column-0 `cv2` importorskip, counted but mark-less, deterministic; 274 step 0b's overlay gate is its 34), so `5 passed, 2 skipped` and `1 failed, 4 passed, 2 skipped` both reconcile.

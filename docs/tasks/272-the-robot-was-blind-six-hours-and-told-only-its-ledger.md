# 272: the robot was blind for six hours and told only its ledger

**Serves `docs/architecture/personality.md` section 2** (the world coming in:
row 2.1, the blind room block; the row moves with the landing, gx10-1 moves
it) and section 12 (the body plan: the camera's way back). Box: gx10-1 (the
Pi link, the brain's camera leg, the console). Results:
`docs/results/272-the-robot-was-blind-six-hours-and-told-only-its-ledger.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
Publish at this box's next gated restart.

## Why

gx10-1's read, 2026-10-24 04:4xZ, from `GET :8765/status` and the store: the
Pi's `libcamerasrc` pipeline stalled at 22:57:15Z 2026-10-23, both tee
branches 0.0 Hz, `health.camera` "fault"; perception wrote `camera_fault` rows
continuously (2,071 by 04:44Z) and vision rows ended at 22:58Z. Nobody acted
until Ryan looked at the console six hours later and asked why the camera was
dark; he restarted the body app himself at about 04:59:48Z and frames returned
at 15 Hz. The ledger knew the whole time. Ryan, 04:5xZ: "why is the only lever
mine, the boxes have access to and control the robot" (decision 109, open: who
owns the recovery).

## Steps

1. **The stall becomes one transition, not a stream.** The brain's camera leg
   (`brain/room_sight.py` owns the three-state ordering; read it to the end)
   writes one `camera_stalled` row when `health.camera` has read `fault` past
   a bound set from the Pi's own threshold (3.0 s in `last_fault`) and the
   perception tick cadence, and one `camera_recovered` row when frames return,
   carrying `stalled_for_s`; both names declared in `brain/row_keys.py` and
   mirrored in `perception/row_keys.py`. A fixture is built by calling the
   writer; red on the pre-fix code (no such row exists all-time, zero not
   absent).
2. **The console says it where he looks.** `/api/health` and the quiet card
   carry `camera: stalled since <ts>` while the row is open, rendered against
   the empty store too (a placeholder is a `<tr>`). The brain's room block
   already says "cannot see"; this step is the console's.
3. **The way back as a tool, dry first.** `tools/camera_wayback.sh` (box
   gx10-1): reads `/status`, refuses unless `health.camera` is `fault` and
   the stall row is open, then runs the Pi's way back from CLAUDE.md
   (`POST /api/apps/stop-current-app`, poll `current-app-status` until neither
   the shell nor error, `POST /api/apps/start-app/<old>`, running, camera 200,
   `X-Frame-Age-Ms` fresh, a person seen), prints each step's answer, writes
   one `camera_wayback` row with the outcome. `DRY_RUN=1` prints argv and
   performs no POST; the committed file is the one that runs. **It is NOT
   wired to fire on its own and is NOT run live in this brief**: the live run
   and any automatic trigger wait on decision 109. Whether the root daemon
   restart is reachable is RYAN'S to read (he runs `sudo -n true` on the Pi
   himself and gives the exit code under decision 109); no worker invokes
   `sudo` by any route, a probe included, and no worker has a Pi login grant.
   The planning session asked gx10-1 for that probe twice and withdrew it here.
4. The window of the stall, read once for the record: his turns inside
   [22:57:15Z, 04:59:48Z] by source, `object.enter` before and inside,
   `camera_fault` rows per hour, the body app's `seq` before and after (fresh
   app, not a recovered pipeline, gx10-1's reading), the coincidence with the
   FULL receipt's Tier A outage (22:08:48Z to 23:31:05Z) stated with no causal
   path claimed.
5. Results: the two row shapes with their first rows, the console card
   against the empty store and the stalled store, the tool's dry run output,
   the root-reachability answer, row 2.1 moved.

Constraints: the Pi allowlist for this brief is GET on `/status` and the
camera headers; the two app POSTs run only under `DRY_RUN=1` here; no `docker
exec`; no `pkill`; the robot's live session is never a bench; `-m "not live"`
on this box's test runs; counts by default (decision 107); report once at DONE
in the fixed shape.

## AMENDMENT 2026-10-24 08:02Z: NO NEW KEY; THE PAIR EXISTS AND FIRED (gx10-1's store read, ruled)

Step 1 as written is withdrawn. `camera_fault` (26,554 rows all-time, 2,160 in this stall, per tick) and `camera_recovered` (39 all-time, one for this stall at 04:59:42.444Z carrying `since` 2026-10-23T22:57:25.524Z, `at`, `was frozen`, `seq`, `etag`) are already written by `perception.tick`; `camera_stalled` would be a third spelling of one event. Step 1 becomes: the `camera_recovered` row gains `stalled_for_s` (`at` minus `since`, computed by the WRITER, 21,736.913 s for this stall), the fixture built by calling the writer, red on the pre-fix code (the field absent); the fault row's keys are read off a live row first and, if no fault row carries `since`, the console's open-stall line derives it from `last_fresh_ts` and the results say which key it read. Step 2 renders the outage from the PAIR: open when the newest `camera_fault` is newer than the newest `camera_recovered`, `since` from the row, duration so far; closed shows the last outage's `stalled_for_s`. Step 4 adds the fault-to-recovered ratio (681:1 all-time) as the per-tick-over-edge shape `tick.py` already warns about, a reader note in results, no new row. The stall's boundaries publish as the STORE's (`since` 22:57:25.524Z, `at` 04:59:42.437Z); the Pi's 22:57:15Z and the uptime-derived 04:59:48Z are the other instruments, named as such. `perception/src/perception/row_keys.py`'s dated comment ("0 camera_recovered") is re-dated in the same landing.

## AMENDMENT 2026-10-24 08:06Z: THE OPEN RULE JOINS ON `since` AND NEEDS A RECENCY TERM (gx10-1's store read, ruled)

The previous amendment's open rule (newest fault newer than newest recovered) is withdrawn: 8 of 47 outages all-time (distinct `$.since`, 0 NULL of 26,554 fault rows; 39 with their own `camera_recovered`, 39 + 8 = 47) have no closing row, and five of them run consecutively on 2026-10-19 00:52 to 12:05Z, so that rule would have read OPEN for 15.4 h while the camera recovered and re-failed five times. Ruled: the console reads OPEN iff the newest fault row's `since` has no `camera_recovered` row carrying the same `since` AND the newest fault row is recent, the staleness bound a stated multiple of the measured cadence (one fault row per 10.06 s in this stall), with its basis in results; the join is the writer's own grouping key and `stalled_for_s` joins on it too. `stalled_for_s` is absent by construction for the unclosed 8, and results carry that denominator (39 of 47) rather than presenting the field as total coverage. The gap-threshold segmentation (60 s, 34 episodes) is recorded as the wrong instrument beside the exact one. WHY 8 OUTAGES END WITH NO RECOVERED ROW is a second defect in `perception.tick`'s state machine and is NOT chased in 272; it gets its own brief, the 2026-10-19 cluster the evidence.

## AMENDMENT 2026-10-24 08:38Z: `at` IS NOT THE CAMERA'S RETURN ON A FROZEN ROW; THE FIELD IS WITHHELD THERE (gx10-1's measurement, ruled)

`camera_recovered.$.at` on a `frozen` outage is the fetch's refusal, not the first fresh frame (this stall: the row at 04:59:42.437Z with the frozen `seq`, the first fresh frame 04:59:50.380Z); 24 of 39 recovered rows all-time are false recoveries, 4 of 4 frozen ones. Ruled: the field is `blind_for_s`, written by the writer ONLY when the row's end is the camera's return (`was='error'`, where the two instruments agree within 37 ms), ABSENT on `frozen` rows with the reason in the writer's comment; no second source enters the writer; brief 274 fixes the writer so the recovered row fires on a fresh frame and the field becomes one formula. The console's open rule stands; its duration-so-far needs no `at`. The brief's title is wrong on the facts and stays as the file's name: the robot TOLD him in words at 04:38:01.758Z ("my camera's been out for five and a half hours"), 21 m 49 s before the first fresh frame, and he acted; results say so in their first line. DECISION 109's lever as built: `ingest_head.py`'s automatic path returns None unless the state is `dark`, and `dark` is 4 of 47 outages, 0 of this stall's 2,160 ticks; results 272 carries that denominator for Ryan.

## AMENDMENT 2026-10-24 08:41Z: NO DURATION FIELD IN 272 (ruled on gx10-1's census)

The `was='error'` premise (the two instruments agree within 37 ms) was measured on ONE outage and generalised in relay; the closed census says 24 of 39 recovered rows are false and only 4 are frozen, so at least 20 `error` or `dark` rows are false too. A field named for the blindness does not ship on a boundary validated once. Ruled: 272 writes NO `blind_for_s`; step 1 is the console line only (open by the `since` join with the recency term, duration-so-far from `since` and now, the last closed outage shown by its row's two stamps labelled as the row's span, never as the blindness); the build agent's field work is dropped from the landing, kept under `bench/272/` if already written. Distributions for the record: outages error 39 / frozen 4 / dark 4 of 47; recovered error 31 / frozen 4 / dark 4 of 39; so all 8 unclosed outages are `error` ones and the frozen false recoveries are a different defect in a different state. Both go to 274.

## AMENDMENT 2026-10-24 09:32Z: THE RE-DATE MOVES TO 274; THE LINE'S HOME IS PERCEIVE (ruled)

`perception/src/perception/row_keys.py`'s comment re-date is the only `perception/` path in 272 and would make a comment-only diff a FULL receipt with a Tier A outage; it moves to 274, which touches `perception/` for real, and 272 receipts as the classifier reads it without that path. The camera line's home is Perceive > Camera and the Health page's perception row, not the Quiet card (the agent's reading, ruled right: the card is about speech). The agent's one `pgrep -c -f pytest` read is a crossing and is recorded as one in results.

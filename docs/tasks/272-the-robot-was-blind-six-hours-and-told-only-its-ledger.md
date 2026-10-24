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

# Task 37: the thin body app, slice 1 (Phase 5)

Drafted 2026-09-13 08:40Z while task 35 ran; issued 2026-09-14 02:47Z, after Phase 4
closed with task 36 (results 36; the close in REWRITE-PLAN section 7)
under Ryan's standing word to proceed without waiting. For `gx10-1`
(the box with the head link and ssh to the Pi), with physical steps
marked for Ryan. gx10-1 keeps one standing read from Phase 4: the
wake-side seen-to-work of task 35 G.2 and task 36 H.3 when an
unlabelled re-mint comes, reported with the rows into results 36.

## Why this slice, and the shape of the phase

REWRITE-PLAN.md section 7: "Phase 5, thin body app. The rewritten Pi
package against body protocol v2 and the perception gaze feed, Coral
fallback behind a flag. Gate: motion tests pass, a scripted
conversation with barge-in matches the recorded one, tracking feels no
worse than today, and the old app can still be started as a fallback.
Target 4k lines." Sections 5.1 (the v2 frames), 6.6 (what the Pi keeps,
re-derives and drops) and the gaze proposal
(`docs/contracts/proposals/gaze-frame-v2.md`) say what is built. The
Pi-side list in the handoff (consolidated 2026-09-13 01:05Z, grown to
fourteen items by 2026-09-13 22:15Z) says what Phase 4 found that only
the Pi can close. The mint crops (task 35 Part D) showed the head's
phantom minting was Ryan's own hand over his face, not the wall art,
so no picture-on-the-wall rule is asked of the Pi; what Phase 5 owes
perception from the Pi is head pose (item 7), the frame timestamp
(item 5), and the body starting on boot with a clock (items 12, 13).

The phase in four slices, each its own brief:

1. **The contract and the shell** (this task): body protocol v2 frozen
   from the proposal and 5.1; a new Pi package that starts under the
   daemon beside the old app, logs to the journal under its own name,
   reconnects with backoff, reports its status, and carries the frame
   timestamp; nothing it does yet changes what the robot does.
2. **Motion**: `gaze` with the hold, `head_pose` out, `look_at` from
   the brain (closes the object look, list item 1), the motion
   integrator and voices kept as code, the Coral tracker behind the
   flag with the measured threshold from the proposal.
3. **Audio**: one duplex voice socket, continuous microphone during
   playback, the `playback` frame, `sfx` banks; the Pi's barge-in and
   echo gates (rules voice-gateway section 4) move to the gateway as
   rules with a playback-position echo check; abort reasons and final
   dispositions reported (items 2, 3); STT reconnect backoff (item 4);
   direction of arrival if the array exposes it (item 10).
4. **Camera**: one path from the daemon's tee; the stream to the GX10
   (H.264 over RTP per 6.6, with section 9's row that a third branch
   wedged the codec and the MJPEG alternative measured against it);
   perception's ingest from the stream instead of the JPEG poll; a
   dead pipeline reported as a fault (item 11); the old debug server
   retired.

The old app stays startable through the whole phase and is the way
back from every slice.

## Part A: body protocol v2, frozen

1. `docs/contracts/body-protocol-v2.md` and its schema, from v1 plus
   5.1 and the proposal. Body to brain: `pose` (the proposal's
   `head_pose`: yaw, pitch, moving, ts, 10 Hz and on every commanded
   move's completion), `touch`, `imu_event`, `playback` (samples
   played, the text heard so far by clause), `sensors` (DoA, battery),
   `status` (brain reachable or not, camera pipeline alive or not,
   app version, uptime), and on `chat.abort` a `reason` from a closed
   vocabulary. Brain to body: `gaze` with `target`, `image`,
   `track_id`, `label`, `ttl_ms`, `frame_ts` and the `hold` shape;
   `look_at` in the head frame; `sfx`; `emotion`; `base_state`. The
   converge push carries a brain identity the body verifies (the task
   09 rollback incident, 5.1).
2. v1's twelve ambiguities (body-protocol-v1.md section 6) each get a
   v2 answer or an explicit "unchanged, because".
3. The contract test on both sides (task 23's precedent for the console
   API): every frame in the schema has a producer test and a consumer
   test, and a frame that neither side emits is not in the contract.
4. What does not change: the voice protocol's wire shapes (5.2), the
   token on `/robot`, `session_reset`, `wake`.

## Part B: the shell on the Pi

1. Read first, read-only, over ssh from gx10-1: how the daemon starts
   the current app (`/opt/reachy_overrides/daemon_launcher.sh`,
   `daemon_main.py --wireless-version`, `--no-media`, results 34), how
   `restart-current-app` selects it, what the app's `.env` carries
   (results 33 Part B's procedure), and what the SDK version is
   (1.10.0 since 09-06; the camera wedge correlate). Record the exact
   way back before anything is installed.
2. The new package (`body/`, its own `pyproject`, `uv`), installed on
   the Pi beside the old app, selectable by the daemon as the current
   app (Ryan's step: none, unless the daemon's selection needs a
   console click, which the results say). What the shell does in this
   slice: comes up with no brain and stays up (6.6's measured fault:
   the old app exits two minutes after start when the gateway is
   unreachable); connects to `/robot` with the token, verifies the brain identity,
   reconnects with exponential backoff (250 ms to 5 s); sends `status`
   every 5 s and on change; logs to the journal under its own
   identifier so `journalctl -u` and `_COMM` find it (list item 8);
   serves `latest.jpg` with a frame timestamp header and a monotonic
   sequence (item 5; the gaze proposal's `frame_ts` then fills) from
   the daemon's tee, nothing else of the old debug server; exposes the
   old app's restart route for the way back.
3. Nothing else moves yet: the old app's audio, motion and tracking are
   not replaced in this slice, so running the shell instead of the old
   app is a measurement window, not a switch. The slice ends with the
   old app running again unless Ryan says otherwise.

Corrections from Part B.1's read (results 37, a7250b0), 2026-09-14 03:05Z:
"current app" lives in the daemon's memory and nowhere else;
`restart-current-app` restarts the running name and answers 400 on a
fresh daemon; selection is `POST /api/apps/start-app/{name}` on an
unauthenticated API reachable from gx10-1 on both addresses, so there
is no console click and no Ryan step for selection. The daemon runs one
app at a time, so "installed beside the old app" is true for
installation and false for running. The unit runs
`--no-wake-up-on-start`, so a startup app fires only from the wake-up
hook or the antenna-touch watcher, both physical; B.2 leaves
`startup_app` null deliberately (a power cut fails safe to no app
rather than to the wrong one) and Pi-side item 12 is Ryan's hand on an
antenna after a boot or a sudo unit edit, his choice. Step 0 of B.2 is
`make robot-pull-env`, committed (done at b180b92): gx10-1 held no
copy of the live `.env` (12,934 bytes live against 12,919 newest in
`body/env/history/`). Item 8: `manager.py` pipes the app's stdout
through the daemon's own logger (95,537 journal entries this boot under
the daemon's identity), and neither `systemd` nor `cysystemd` imports
in `apps_venv`, so the shell logs by a hand-rolled journald datagram
writer. Disk is 91 percent full with 1.3 G free and `apps_venv` holds
139 distributions: the shell installs `--no-deps` and small by design,
and stops and reports if it cannot fit with room to spare. The Pi
steps its clock by +5 h 21 m after boot (`RTC time: n/a`), so
`frame_ts` and uptime are `CLOCK_MONOTONIC` with a separate
wall-clock-synced flag, and the brain trusts the wall stamp only when
the flag is set (items 5 and 13 in one design). There is no SDK pin in
`/venvs` and the daemon re-syncs `apps_venv`'s SDK to its own on every
boot, so a pin to 1.8.4 is not possible in `apps_venv` alone; moot
unless the camera wedges again. The unauthenticated app API is Pi-side
item 15.

Corrections before B.2's window (2026-09-14 04:28Z): there is no daemon tee. The
daemon runs `--no-media` and its launcher says the daemon does not own
the camera, mic or WebRTC; the old app owns them, and the daemon runs
one app at a time, so with the shell as the current app there is no
camera, `latest.jpg` answers 503 (which perception reads as DARK, the
conditional-GET and ETag shape preserved exactly so perception's
behaviour does not change mid-window), and Part C.2's perception/link
split cannot be taken in this slice; it moves to slice 4 (the camera)
or to a sudo revert of the unit, which is Ryan's. The window is deaf,
mute and blind (the old app owns the mic and speaker too), bounded at
fifteen minutes, stated in those words. The dark camera would have
made perception's self-heal POST `restart-current-app` at the Pi 120 s
into the window with the robot idle, the first time task 36 L's idle
gate could have fired, so the self-heal is disarmed for the window
(`PERCEPTION_ALLOW_APP_RESTART=0`, one announced perception restart
naming the commit) and re-armed after with a second, both step lines
in the results. "Verify the brain identity": v2 is not wired into the
deployed brain, which sends no hello, so the shell waits 5 s, logs the
lapse once and carries on unverified rather than refusing; a shell that
insisted would have stranded the robot against a working brain; the
brain's v2 hello is slice 2's first brain-side item. The shell: 49,227
bytes, zero `Requires-Dist`, thirteen modules importing stdlib only
(including a hand-rolled RFC 6455 client, because B.1 recorded
`apps_venv`'s package count and not its list; `pip list
--format=freeze` was the command), the journal writer proven against
real journald with its own identifier and PID; rrrobot declares
thirteen dependencies, not the one B.1's truncated grep showed.

Outcome (2026-09-14 04:50Z): the pip install on the Pi was refused by gx10-1's own
permission classifier one step short of the switch, twice (compound
and plain); gx10-1 routed it nowhere, which is the rule. The robot
never changed state (rrrobot running, startup_app null, camera 200,
the self-heal disarmed 04:40:41Z and re-armed 04:45:11Z from the rows,
the fifteen-minute bound never spent; the wheel sits in /tmp on the Pi,
installed nowhere). Decision: the on-robot window folds into slice 2
beside the brain's v2 hello, so the shell's first run on the robot
meets a brain that identifies itself and the reconnect-through-a-
restart measurement means something; C.1's shell-side half and C.3's
on-robot half are carried in those words. Slice 1 closes with results
37 as it stands. The baseline in C.1 is corrected: `ps pcpu` is a
lifetime average and three samples came back byte-identical, so the
first figure is withdrawn; by /proc utime+stime deltas over a real 20
s interval the old app is two processes, 84.65 percent of one core and
220.9 MB in total (rrrobot.main 39.20 percent, 162.8 MB; the coral
sidecar out of /home/pollen/coral-venv 45.45 percent, 58.1 MB, the
dearer half), and any "the shell is cheaper" claim in slice 4 is
against those totals. The daemon's cmdline confirms the premise
correction (`--wireless-version --no-wake-up-on-start --no-media`,
from /opt/reachy_overrides, which the sudo revert must know). C.3 is
half met: the schema half, not the shell talking to the real brain
from the robot.

## Part C: measured

1. The shell's boot time, memory and CPU on the CM4, measured in its
   own window with the old app stopped, against the old app's figures
   read before the switch (the daemon runs one app, so never
   concurrently; corrected 2026-09-14 03:05Z); its reconnect behaviour through one
   brain restart (status rows, backoff timings from the journal).
2. The frame timestamp: perception's latency and the link's split for
   the first time, 200 frames, against the proposal's gx10-1-only
   numbers (12.5 / 16.0 ms perception, 18.8 / 28.0 / 43.3 ms link).
   Moved to slice 4 (2026-09-14 04:28Z): the shell has no camera in this slice. The
   route and its header are built and tested; the measurement waits
   for the camera path.
3. The v2 contract test green on both sides with the shell as the body.

## Out of scope

Motion, audio and camera replacement (slices 2 to 4); the base; any
behaviour rule; perception changes beyond reading `frame_ts`.

## Rules

Everything in CLAUDE.md and tasks 31 to 35's rules. The Pi is changed
only with the way back written first and Ryan's standing word
(2026-09-12 22:10Z) for the app switch; every Pi step announced; the
old app restored at the end of the slice unless Ryan says otherwise;
the brain restarted by its unit only, once per landing, on a clean
tree; no file over 5 MB under `bench/37/`; results
`docs/results/37-thin-body-app-slice-1.md`.

# Task 40: thin body app, slice 4: the shell as the robot's app, and the phase's close

**Box:** gx10-1 (the brain, perception and the head link; the Pi at
10.0.0.43 through the SSH access already used in tasks 37 to 39).
**Depends on:** results 39 closed (Parts F and G; the gateway's
one-socket-many-replies change live). **Results:** `docs/results/40-thin-body-app-slice-4.md`,
raw under `bench/40/gx10-1/`. Drafted 2026-09-15 19:36Z while task 39's
F.1 fix ran; issued 2026-09-16 01:47Z on Ryan's word ("Once 39 closes, start on
40"), to begin the moment results 39's close section is pushed; the
worker reads the whole brief first and sends corrections before Part
A. Ryan's physical and sudo steps queue under "when Ryan is back" in
the results and everything else proceeds.

## Goal

Slices 1 to 3 built the shell (`body` 0.5.1 on the Pi, installed
2026-09-15 23:05:07Z, sha256 9cca2baf..., results 39 Part G; 0.4.0
and 0.5.0 are earlier wheels, 0.5.0 never ran a window; corrected
2026-09-16 01:48Z) and drove the robot from it with camera, neck, eyes and
audio, each behind a window. Ryan's word on 2026-09-15 (handoff, 19:11Z
entry): the shell stays as the running app between windows, and the
robot's functions are not maintained during the build. This slice makes
that the robot's normal state rather than a window's: the shell starts
with the robot and survives a reboot as far as the daemon allows, the
old app is a fallback and nothing else, the self-heal knows which app it
is healing, perception reads the camera at the rate the encoder
sustains, the daemon's unauthenticated app API is closed to the LAN as
far as this side can close it, and the phase's gate is written as a
table against the plan. Then Phase 5 closes.

## Inputs, each with its results section

- Results 38, window 4 (results 38 at 0e4a1bc): the encoder sustains
  15 fps at 1080p (jpeg_sink 14.70 Hz, zero faults, about 3.45 MB/s);
  at an unchanged 8 Hz pull, `fresh_hz` rose from 5.531 to 7.30, a new
  frame on about 92 percent of polls; the full shell costs 36.45 percent
  of a core and 146 MB in one process against the old app's 84.65
  percent and 216 MB in two. Perception's `MAX_PULL_HZ` is 8.0
  (`perception/src/perception/ingest_head.py:116`), so the pull cannot
  ask for the rate the encoder now serves.
- Results 37 B.1 and B.2: `startup_app` is null; the daemon's unit runs
  `--no-wake-up-on-start`, so a startup app fires only from the wake-up
  hook or the antenna-touch watcher, both physical; `PUT
  /api/apps/startup-app` and `start-app` answer unauthenticated on both
  of the Pi's addresses (Pi-side items 12 and 15).
- Results 39, the daemon wedge (c8f6bef): the old app's stop
  returned 400 "Motor communication error" after the app had stopped
  and released the lock; in the daemon's `manager.py` the
  `enable_motors` call in the return-to-zero block sits outside the
  try, the exception left `current_app` in STOPPING, `is_app_running`
  counts STOPPING as running, stop refuses a STOPPING app, and the
  daemon's in-process restart keeps the manager. No API path recovers
  it; Ryan's `sudo systemctl restart reachy-mini-daemon` did. The shell's
  own stop, the same call an hour later, returned in 1.598 s with
  eleven steps inside 0.998 s of a 10.00 s budget.
- Results 39 F.1: motion off leaves the head where the daemon left it,
  and a freshly restarted daemon starts limp (`motor_control_mode:
  disabled`); the old app asserts a neutral pose at start, fail-soft,
  with no wake-up call, and that assertion is why it visibly wakes.
  Three shapes recorded, none chosen: a bounded one-shot pose assert
  outside the motion system; motion-off meaning rest is the start
  state; a third key (results 38 F.28 argues against a key that must
  be remembered).
- Results 39 D.5: the old app's microphone streams 32,000.8 B/s under a
  held console mute for twelve minutes; the shell's `MuteGate.send`
  honours the flag; `mic_ingest` on the brain's `/health` is the
  instrument, `silent_s` the discriminator between muted and a quiet
  room.
- The perception unit's camera self-heal (`ingest_head.py`, the
  `AppRestarter`): restarts the old app by name when the camera is dark
  past its threshold; disarmed since 2026-09-15 18:07:06Z while the
  shell runs; its idle gate has never passed (results 36 Part B).
- The Pi-side list (handoff, "The Pi-side list (consolidated
  2026-09-13 01:05Z)"), sixteen items, with what slices 1 to 3 closed
  recorded in results 37 (items 8 and 12), results 38 (items 11 and 16)
  and results 39; the rest are this slice's or are carried forward
  with a home named.
- The plan's Phase 5 gate (REWRITE-PLAN section 7): motion tests pass,
  a scripted conversation with barge-in matches the recorded one,
  tracking feels no worse than today, the old app can still be started
  as a fallback; target 4k lines. Section 9's wedge row: "Adding an
  H.264 branch wedges the Reachy's camera pipeline".

## Part A: the pull rate raised deliberately, and the stream measured against it

1. Raise `MAX_PULL_HZ` and the default `PERCEPTION_PULL_HZ` to the
   encoder's sustained rate from results 38 (15), with the docstring at
   `ingest_head.py:13` corrected to say why the ceiling was 8 (the old
   app's encoder) and what it is now measured against. Perception's
   unit restarted through its own publish path (the CLAUDE.md restart
   rule applies to perception as to the brain: clean tree, commit
   named, `systemctl --user show` after).
2. Measure at 15: `fresh_hz`, the fraction of polls with a new frame,
   tick p50 and p95, the link's bytes per second, the shell's CPU and
   memory on the Pi (results 38's method), and perception's CPU on
   gx10-1, each with its command; the same at 8 in the same hour as
   the baseline, so the comparison is within one session of the shell.
3. The stream is measured only if the pull at 15 cannot reach the
   encoder's rate or costs more than the wedge row's alternative would:
   an H.264 (or MJPEG, the row's own fallback) push from the shell's
   existing GStreamer branch to a perception-side source, over the
   head link, with the branch counters read for a fault (the row's
   "wedges the pipeline" is the thing to look for, with the shell's
   camera fault reporting from task 38 as the instrument). If the pull
   at 15 serves 92 percent or more fresh polls at a tick no worse than
   results 38's, the stream is recorded as not needed with the numbers
   that say so, and the wedge row in section 9 is closed by
   measurement either way. Size runs to the effect: ten minutes per
   configuration, no longer. Corrected 2026-09-16 06:05Z from results 40 A.2 and
   A.3 step 1: the fresh fraction is the wrong quantity for the gate,
   because it rewards polling slowly (8 Hz captured 7.3 of the shell's
   14.9 frames a second at 91 percent fresh; 15 Hz captured 11.1 at 75
   percent; 11 Hz would pass 92 percent by asking for less). The gate
   is captured frames per second at overruns near zero, read beside
   the fraction; the encoder holds 14.9 Hz under full load (jpeg_sink
   13.0 to 16.4 over 10 s windows), so the third row runs at 14, one
   under the production rate, and MAX_PULL_HZ stays 15. The H.264
   push is not built in this slice: the tracking gate was met at 7.3
   captured frames a second and the hunting collapsed at proper
   sampling, so 11 to 14 exceeds what tracking has been shown to need;
   the wedge row closes by measurement with the push's 3.8 frames a
   second benefit and the row's risk written beside it as a later
   item.

## Part B: the shell as the robot's app

1. The window keys become the configuration: `BODY_CAMERA`,
   `BODY_AUDIO` and `BODY_MOTION` default on in the shell's config
   (results 38 F.28's argument, the eyes' precedent), and the robot's
   `.env` carries only what the defaults cannot (the two voice keys and
   the daemon's). Amended 2026-09-15 23:33Z: `BODY_CAMERA_JPEG_FPS` is the fourth
   key, left on the robot at task 39's windows by ruling, and its
   default moves from 8.0 to the rate Part A measures (15 if the pull
   at 15 holds), so that the key leaves the `.env` with the other
   three; until Part A's measurement it is the one value a default
   cannot express. The `.env` before and after by key count and
   sha256, against results 39 G.2's close (four `BODY_` lines, 12,999
   bytes, its sha256). Corrected 2026-09-16 16:00Z: the sink default is 15, not
   Part A's 14. Part A's rows are pull rates measured with the sink at
   15 throughout, so no row measured a 14 fps sink; `PERCEPTION_PULL_HZ`
   is how often the consumer fetches and `BODY_CAMERA_JPEG_FPS` is what
   the producer is asked to make, one apart in two files and neither a
   typo. Three reasons for 15 (gx10-1's, accepted): removing the key
   from the `.env` is then the no-op G.2's ruling assumed and the
   after-read lands byte-identical to the pristine file; a producer
   asked for 15 delivering about 14.4 wastes nothing, while one asked
   for 14 would deliver about 13.5 under a consumer polling at 14, the
   worst configuration Part A's jitter argument names; and the shipped
   shell stays the configuration every number in results 38, 39 and
   40 was measured on.
2. Moved into task 39's Part G wheel on 2026-09-15 22:06Z (gx10-1's judgement: Part
   G's window runs with motion on and a head at rest with lit eyes
   would contaminate the pivot judgement; the wheel was being rebuilt
   anyway). Results 39 records it as landed early with this pointer;
   this slice reads its status field and exercises its failure path
   only. The item as written, for the record: the start pose decided
   from results 39 F.1's three shapes, with the argument written first. The expected choice is the bounded one-shot
   assert outside the motion system (enable, neutral head, antennas
   level, body yaw zero, released, fail-soft, inside a bound the
   teardown table's style), on the SDK seam `close_robot_sink` already
   owns, run at start whether motion is on or off, because the head at
   rest with the eyes lit reads as a fault to Ryan within seconds and a
   known state on start is the rule the eyes earned. If a different
   shape is chosen the results say why. Tested: the assert runs once,
   inside its bound, and its failure is a status field, not a dead
   start.
3. `PUT /api/apps/startup-app` set to `body`, from this side, with the
   read-back and the way back (null) recorded. What that does on this
   daemon: fires only from the wake-up hook or the antenna touch while
   the unit runs `--no-wake-up-on-start`. Recorded as such, and the
   physical test is Ryan's: one antenna touch after a stop, the app
   that starts read from `current-app-status` with the clock in the
   same call.
4. The sudo unit edit that makes the robot start the shell after a
   power cycle (dropping `--no-wake-up-on-start` from the daemon's unit
   in `/opt/reachy_overrides`, or whichever line the unit actually
   carries, read first) is written out as the exact command for Ryan
   with its way back, and is not run by the worker. If Ryan runs it,
   the reboot test follows (a power cycle is his hand): boot stamp from
   the journal after the NTP step (item 13), the app running, the
   camera answering, perception seeing a person, each with the clock.
5. The old app stays installed and startable. The fallback is proved
   once in this slice as the gate's item: `start-app/rrrobot` from a
   stopped shell, running, camera 200, a person seen, then back to the
   shell the same way, each step confirmed before it is reported
   (CLAUDE.md's way back). Then the shell is the running app and the
   old app is not started again in this slice.

## Part B2: the motion findings carried from task 39 (added 2026-09-16 01:34Z from results 39 G.1 and F.3)

The decay window landed two of its four pre-committed outcomes: the
distance dependence collapsed (clean-subset reversal rates 24 / 29 /
25 / 30 percent across the four bands on n 113 / 84 / 209 / 137, where
window 4 had claimed a doubling beyond 30 degrees on n 17 and 8), and
the WAITING comparison is under-powered (touched n 37 against a floor
of 40, 41.2 against 26.3 percent, a 14.9-point gap against a 15-point
margin). So the hunting Ryan described on 2026-09-15 has no candidate
left, and the gate is met on his own word ("slightly better than the
old app"). This slice does not tune. It carries:

1. The stillness test is marginal on a still person: the body-follow
   jitter test (`JITTER_DEG` 8.0 over `HOLD_S` 5.0) is applied to the
   head demand, which carries the tracker's noise; in Ryan's cleanest
   hold the rolling 5 s wander of the demand reached 8.8 degrees while
   his own yaw span was 3.86, and only 47 percent of the session's
   windows were inside 8. Decide, with the argument written first and
   tested offline against G.2's frozen journal before any wheel: the
   test applied to a filtered demand (the completion pose, or a median
   over the hold) rather than the raw demand, or the window widened
   with the number derived from the journal's distribution of a still
   person, or left as is with the reason. If a change is made it rides
   B.1's wheel and is read in B.5's fallback window only as "the body
   still follows"; Ryan's judgement of the pivot is not asked again
   unless he raises it.
2. The body's 90-degree clamp (`MAX_DEG`) was reached on both sides
   in G.2; at a person near 100 degrees the head carries the rest and
   cannot re-centre. Record the SDK's and the daemon's own body-yaw
   limits (read, not assumed) beside the shell's 90 and say whether 90
   is the hardware's or the old app's number; change nothing unless
   the hardware allows more and the results say so.
3. The yaw soft limit at 91.673 degrees produced 36 zero-delta
   completions in the 45+ band (no verdict, correctly); the reversal
   script excludes them and says so. Any future table does the same.
4. The tracker's identity churn (the shell counted 57 acquisitions
   and 21 releases for one person in one room; the journal carries 9
   distinct track ids and 10 id switches across both windows, the 21
   releases confirmed there and the 57 not derivable from it; worse at
   the edge) and a head_gain of 1.3195 seen once on a reacquire are
   perception findings, on the Phase 4 next-slice list, not this
   slice's.

## Part B3: the microphone's capture gain (added 2026-09-16 04:08Z from Ryan's report of 2026-09-16 03:5xZ)

Ryan: the robot answers once after an absence and then does not pick
up his next speech for tens of minutes. The read (results 40): the VAD
produced no event after 21:50Z on 2026-09-15 and every turn since
ended by partial_stall; the daemon's own route read the microphone
volume at 100 at 19:24Z and 0 at 04:0xZ, ALSA's 'Headset',0 capture
at 0 of 60 (-60 dB) against a saved state of 60 (0 dB, asound.state
of 2026-09-09) and the old app's own hardware note ("ALSA capture
pinned at max"; quiet-room ambient peak 70 to 290, measured tonight
at 12). STT normalises and transcribes at any level; Silero's
absolute 0.5 threshold cannot be crossed 60 dB down, so turns close
only by stall. Nothing in brain, body or perception references the
daemon's volume routes. The fix is the daemon's route to 100 (or
`amixer -c 0 sset 'Headset',0 60`), taken on Ryan's word with the
before and after captured on the same voice. For this slice:

1. The shell reads the capture gain at start (the daemon's route or
   the mixer) and asserts the known value (the eyes' rule: a known
   state on start, never inherited), with the value and its source on
   `/status`, and a status fault when it cannot be read or set. The
   speaker's volume the same way, since the console's volume field
   acts on the shell's software gain and not on this control.
   Corrected 2026-09-17 07:53Z (gx10-1's reading, accepted): a documented FLOOR
   per gain, not a value. Ryan drives both controls himself from the
   dashboard (the speaker at 07:44Z on the 17th), and a restart is a
   frequent publish here, so a shell that sets a fixed value at every
   start would overwrite his dial each time. Below the floor the shell
   raises to the floor and reports what it found; above it his setting
   is left alone; the current values, the floors, their source and
   any raise go on `/status`, with a status fault when a control cannot
   be read. Both controls are the same kind (USB Audio Class feature
   units, 0 to 60, -60 to 0 dB, one per direction, `amixer controls`
   read 07:49Z) and apply in the card to an open stream, so no reopen
   is needed after a raise. The second instance: the speaker was found
   at 47 of 60 (-13 dB) from the same dashboard minute as the
   microphone (results 40).
2. The change is dated from the daemon's journal and the console's
   ledger if the record allows, and the actor named or recorded as
   unknown; if the daemon or the dashboard moves it on its own (a
   restart, a media call), that is a Pi-side item with its line.
3. The VAD's dependence on absolute level is recorded as a rule in
   `docs/rules/body-audio.md`: a capture gain below the documented
   baseline silences the VAD while STT keeps transcribing, and the
   symptom is turns ending only by stall; the gateway's health carries
   a VAD-events-per-turn ratio so the next drift is a number, not a
   report from Ryan.

## Part C: the self-heal and the daemon's API

1. The perception unit's `AppRestarter` names the old app. Decide and
   build one of: the restarter restarts whatever `current-app-status`
   reports, or the restarter is retired because the shell reports its
   own camera fault (task 38) and the daemon's `restart-current-app`
   route 400s on a DONE app (results 37 B.1.7) so an app-level restart
   from outside is the wrong shape. Its idle gate has never passed
   (results 36 Part B) and is fixed or removed with the decision, not
   left. The self-heal is re-armed only if it is kept and points at
   the shell, and the re-arm is confirmed from a `tick_started` row
   later than the restart (results 39 F.1 step 5's rule). Corrected
   2026-09-17 08:18Z from gx10-1's source read (2735b44): the restarter names no
   app (it POSTs an empty body to restart-current-app, which restarts
   whatever is running), and its idle gate was fixed by task 36 Part
   L four days ago (the broken query preserved in the comment with the
   measurement that convicted it), so the first two clauses are
   discharged. The one open question: whether an outside process
   should restart the shell at all, given the shell reports its own
   camera fault (task 38) and the daemon answers 400 for ever once an
   app is DONE (results 37 B.1.7), so the restarter can act only while
   the shell is alive, the case the shell already reports. A ledger
   read first: whether the fixed gate has ever returned True since,
   since a correct gate that never passes looks identical from the
   source. The planning session's leaning: the restart action retired
   for the shell, the dark-camera detection kept as a fault on
   perception's health and the console.
2. The daemon wedge, item 15's sharpest entry: the shell cannot fix
   the daemon, but it can refuse to be the app that wedges it. Read
   the daemon's return-to-zero block once more and record whether the
   shell's own stop can avoid the bus glitch (the old app's stop was
   the one that hit it; the shell's did not, one sample each). The
   recovery is a sudo restart and stays Ryan's; write the exact line
   and the symptom (`current-app-status` in `stopping` for more than
   the daemon's 20 s with the lock free) into `docs/rules/body-motion.md`
   or a new `docs/rules/pi-daemon.md`, with the source lines, so the
   next person does not spend an hour on it.
3. The daemon's app API is unauthenticated on both of the Pi's
   addresses. What this side can do without sudo: nothing that binds
   the daemon. What needs sudo and is Ryan's: an nftables rule on the
   Pi restricting the daemon's port to localhost and the head link
   (192.168.88.1), written out with its way back. Corrected 2026-09-17 09:21Z
   from results 40 C.3b: that address list would have cut Ryan off
   from his robot. The daemon's retained journal shows 35,490 requests
   from 10.0.0.32, Ryan's Reachy Mini Control desktop app over Wi-Fi
   (99.5 percent of all traffic, the only way he drives volume and
   apps, since the web dashboard at :8000 is deprecated in favour of
   that app), 149 from gx10-1 over the head link, 8 from the app on
   loopback and 6 from gx10-1 over the LAN (the redeploy path,
   ROBOT_HOST 10.0.0.43). The rule carries three accepts (loopback,
   the head link, and Ryan's machine or his LAN) in a dedicated `table
   inet hexapod` so the way back is one line; nftables 1.1.3 present,
   no iptables, nftables.service disabled; whether a ruleset is loaded
   now is unread because `nft list ruleset` needs root. What the brain can
   do now: the brain's own routes that reach the daemon (`/app/restart-previous`
   on the shell, the console's app controls if any) stay behind the
   console token, verified by a request without the token answering
   401, with the command. Recorded, the sudo half asked once.
   Corrected 2026-09-17 08:18Z (5442a9b): the shell's own server has nothing to
   answer 401; `POST /app/restart-previous`, its one state-changing
   route, is unauthenticated on every interface because config binds
   `http_host` to 0.0.0.0 (port 8765); the written defence, that it is
   a POST so nothing that merely reads can trip it, hardens against
   being tripped and not against being called. Ruled: the shell binds
   to the head link and loopback only (192.168.88.2 and 127.0.0.1, the
   addresses the brain and the Pi use), never 0.0.0.0, with the bind
   address on `/status` and a config check that fails a bind to
   0.0.0.0, seen to fail; no bearer on the shell, since the head link
   is a point-to-point cable and the brain's token is the brain's. It
   rides B3's wheel. The verification: from a LAN address the shell
   answers nothing, from the head link it answers, both with the
   command. The nftables line for the daemon's own port stays Ryan's.
4. `REACHY_CAMERA_MODE` (item 16) and any other process-environment
   read the old app had are not the shell's problem once the old app
   is the fallback; recorded as closed by retirement, with the AST
   walk from task 38 (eca8169) cited as the shell's guard.

## Part D: the Pi-side list, closed item by item

A table of the sixteen items: the item, the results section that
closed it (37, 38, 39 or this file), or "open" with the home it moves
to (Phase 7's console list, the Phase 4 next-slice list, or Ryan's
hand). No item is closed by assertion; each closed row cites the read
that shows it (the log line, the frame, the row). Items expected open:
10 (direction of arrival: results 39 D.7 says undetermined from gx10-1
and the body reports it at runtime; closed only if the window read
`doa.present` true with a bearing that moved when Ryan moved), 13 (no
RTC: the shell's `wall_clock_synced` flag from results 37 is the
mitigation; the fix is hardware and is not this rewrite's), 14 (the
selector arming: the brain's, task 35 Part H, flag off).

## Part E: the phase's close

1. The gate table: the four gate items with the results section and
   the number that meets each; the conversation gate is results 39 F.2
   and no other read stands in for it.
2. The size: the shell's lines by `wc -l` over `body/` excluding tests,
   with the command, against the plan's 4k target; the tests' lines
   separately; the count of tests. Whether it is over-build is Ryan's
   to judge from the number and the sentence beside it, as Phase 4's
   close did.
3. The untested-rules list for the shell: every rule the slices marked
   untested (the DoA path, the pose assert's failure path, the fallback
   unit path, the gain's 3.13 fallback, 0.5.1's orphan-run clearing on
   both its paths, the reconnect and the 15 s unstarted-run bound,
   which the quiet gate keeps from ever firing at a publish; and the
   rest of results 39's close list when it is handed over) with whether
   this slice exercised it. The orphan clearing is exercised only by a
   deliberate restart mid-reply in a window of its own, if at all; if
   not, it stays on the list as untested. Added 2026-09-16 02:06Z: results 39's
   close (f9ce32d) carries the full list as 22 rows in its section 2
   with what would exercise each; this slice's table is that list
   re-read row by row, not a new one. Two rows cost one gesture at the
   console and are asked of Ryan through the planning session, not
   held for a window: the shell's mute (F.1 steps 15 and 16 never ran;
   `mic.muted` true and `dropped_muted` rising with the gateway's
   ingest flat and `silent_s` climbing is the pass; the counter-case
   was measured on the old app and the case never has been) and the
   volume frame end to end (step 17 never ran; `gain.changes` has read
   0 for the life of the shell, so the slider-to-speaker path has never
   run, only the in-process levels). One row is a read, taken in this
   slice: `/etc/asound.conf` on the Pi, since the 256 ms dmix figure
   under every buffer argument in results 39 Part D is inherited and
   nobody has read the file. DoA (item 10): the array is discharged
   (present, 10,777 reads, 581 speech reads, 0 errors) and nothing
   consumes the values; this slice records it as read-and-unused with
   the consumer named (the brain's two-person speaker binding, a later
   brain slice), not wired.
4. Ryan's judgement, asked once: the robot as it runs on the shell
   against the old app, in his words, after at least one full day of
   the shell as the running app with nothing switched. The day is the
   slice's last step and the results record the day's faults from the
   shell's own status and the brain's health, with their queries.
5. The planning session then writes the plan's Phase 5 close in
   section 7, the section 9 rows this slice measured (the wedge row,
   the fallback row), the design summary's section 8 paragraph, and
   the Phase 7 list from what is open.

## Part F: the emotion frame's sender (added 2026-09-17 17:27Z from Ryan's question "where does recreating the emotes for emotion tags fit into the plan?")

The body's half is built, wired and tested (motion/emotion.py, the
specs, the voices, the eyes' express; 88 tests, one driving a wire
frame to the eyes' queue) and the eleven tag names match in the
prompt, the brain's EPISODE_TAGS, EMOTION_SPECS, EMOTION_RGB and the
wire schema. The brain's builder for the v2 `emotion` frame
(brain/body/v2.py:628, contract 4.12) has no caller, like build_sfx
before task 39 Part G; the tag parser (context/emotion_tags.py:235)
feeds the voice's EmotionSpan and the engine drops the tags from the
text, so the tag shapes how the reply sounds and never moves the
body. Since the shell became the app (Pi journal 2026-09-15
19:10:52Z): 330 assistant turns, 265 with a tag, 598 tags (thinking
232, angry 100, curious 83, focused 57, happy 54, sad 28, confused
25, affectionate 15, surprised 3, and one `amused`, which is not in
the eleven). A brain item, plumbing of a frozen frame, not behaviour:

1. An `emotion_tap` beside `look_at_tap` and `sfx_tap` (app.py:1428,
   :1444), accumulate-then-parse in look.py's shape so a tag split
   across deltas is not lost; a test seen to fail for the split.
2. Filter to the eleven before building: the prompt's own
   amused-to-happy mapping applied, any other unknown value dropped
   and counted on health, never sent (build_emotion validates nothing
   and _validate_out runs only under BRAIN_DEBUG_FRAMES).
3. Many per reply (the prompt asks for it, the manager's exclusive
   policy is built for it), the count per run on the run row.
4. Alpha from the old app's parser, the number it sent the voices
   carried with its line and the arithmetic against the body's 1.5
   multiplier.
5. A quiet-gated restart with the run field read after; the next
   tagged reply's frame reaching the body from the shell's counters;
   the eyes changing colour is Ryan's to notice.

Not in this change: contract 4.3's "plain text on the wire" is untrue
of the live wire (the engine keeps the tag in the delta text for the
deployed app's parser, `turn/engine.py` around 2668 to 3578 via
`_emit_delta`, not look.py:1425 as first cited, corrected 2026-09-17 17:47Z;
build_assistant_delta has no caller); that is a Phase 4 next-slice
item with its own change. Landed 2026-09-17 17:47Z (b782957, 31f229d; brain
restarted 17:45:23Z): alpha 0.533 on /health, verified as the old
app's own 0.8 bump over MAX_INTENSITY 1.5 through the body's
raw_intensity; the per-run count on a body.emotion ledger row rather
than the runs table (no column, migration rule, the tap outside the
engine), accepted; seen to fail on the split and the filter; 414
tests. Not yet proved live: that the wire still carries the tag was
read, not observed; the next tagged reply reads sent on the brain
against applied on the body.

## Out of scope

The base and the Teensy (Ryan, 2026-09-15); the console's remaining
views (Phase 7); the store socket's length-prefixed framing (the
readline fault itself was fixed 2026-09-15 at 6f1b0d0, MAX_LINE passed
to asyncio with an explicit LineTooLong answer and counters on health;
the raise is a bound, not a design) and the `objects` fold
(`room.py:709` folds `admitted()`, sticky and never cleared, rehydrated
1,000 at a time, so the row will re-cross any limit), both on the
Phase 4 next-slice list (corrected 2026-09-16 01:48Z); the STT and TTS engines;
any behaviour rule.

## Rules

CLAUDE.md's, all of them, and the ones task 39 added: a count with its
query in the same message; a check seen to fail; an unexercisable
rule recorded untested; the production entry point pre-flighted before
any window; the cross-host stamp converted; the way back on the Pi as
two calls with the stop confirmed between; a timestamp compared only
against an ISO literal; `tick_started` is a start-up row, not a
heartbeat. No window needs Ryan except the antenna touch, the power
cycle and his judgement; each of those is asked once through the
planning session. The shell stays the running app throughout; the old
app is started once, for B.5, and stopped again.

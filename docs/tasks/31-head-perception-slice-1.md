# Task 31: head perception, slice 1 (Phase 4 opens)

For `gx10-1` (the head link terminates there; the models run beside
Tier A for this slice and their cost is measured), with `gx10-2`
sampling and, when Ryan has run the route script, a second arm on its
box. Ryan's word on 2026-09-11 (22:45Z): "let's move on to the next
phase of the build." Phase 4 per `REWRITE-PLAN.md` section 7 and 6.3;
placement per `DESIGN-SUMMARY.md` 8.1, decided here by measurement.

## What is true at the start (results 15, 16, 30; the handoff)

- The Reachy has no video stream. Its camera pipeline is one GStreamer
  graph inside RRRobot's process on the Pi (`camera_pipeline.py:321-358`
  at 487a4db): `libcamerasrc` 2304x1296 into three appsinks, 320x180
  BGR at 20 fps for the Coral face tracker, 1920x1080 JPEG at 15 fps
  for `GET 192.168.88.2:8765/camera/latest.jpg`, 960x540 BGR at 25 fps
  for the ASD mouth crop. The WebRTC branch is fakesinked because the
  Pi's `v4l2h264enc` cannot take the sensor mode. What the GX10 can
  have today is the JPEG pull: results 15 E.2, fresh-frame rate
  saturating near 6.8 fps whatever the pull rate, RTT p50 about 21 ms
  on the link, 28 Mbps at 15 fps, and the Pi's face inference drifting
  from 57.8 to 62.8 ms per frame as the pull rate rises.
- Nobody consumes it: zero camera tool calls in the ledger, ever.
- The camera was dark for about fourteen hours on 2026-09-11 (503
  "no camera frame available" while the app reported `running,
  error: null`), the second time (2026-09-07 was the first); the
  daemon's `POST :8000/api/apps/restart-current-app` restored it in
  51 s (results 30, fc679bb), frames live again with the encoder's
  ETag sequence advancing about ten a second. The Pi writes no log,
  so the moment the frames stop is not recorded anywhere; the brain
  models `camera_ok` and told Ryan it was blind, and nothing above
  that noticed for fourteen hours.
- Body protocol v1 has no gaze frame; the Pi's Coral tracker
  (`yolov8n-face_320_edgetpu.tflite` on the 320x180 sink) runs
  closed-loop and the brain cannot steer it. The plan's fallback (6.3)
  is exactly this, so this slice does not touch gaze.
- `192.168.88.0/24` is gx10-1's private link; gx10-2's route to it
  falls to its default via the house router and times out (exit 28,
  the link; a 503 is the camera; two rows, never merged). gx10-1's
  `bench/31/gx10-1/head-link-forward.nft.sh` (written, not run, mode
  0644) adds one table `inet hexapod_headlink` on gx10-1, a forward
  chain between the fabric interface and `enP7s7` with the return
  direction `established,related` and one masquerade toward
  `192.168.88.0/24`, removable with one `nft delete table`; gx10-2's
  `bench/31/gx10-2/head-link-route.sh` adds the one route via
  192.168.200.1 on its fabric interface. Ryan runs each with sudo on
  its box when he chooses; verification is the next hop in `ip route
  get` and a ping reply, not reachability alone.
- gx10-2 while the robot speaks: GPU busy 58 % of the window at a
  median 96 % (TTS), 28.9 GiB resident, 57 GiB host free, load 0.1 on
  20 cores (results 28 G and the 22:59Z read). That is speech against
  an otherwise idle GPU; it does not predict what a detector costs
  beside it, which is the second arm's measurement.
- `perception/` is an empty package; `docs/rules/perception.md` holds
  the rules extracted from RRRobot's `service` (the constants, the
  gates, the wake vocabulary, the room-model writes) and is the
  specification this slice implements against.
- The brain's gates read `room_now` and `entities` through the store
  API (`docs/contracts/store.md`); with nothing writing them the floor
  gate's solo bypass answers every utterance (results 30: the phone
  call). The first thing this slice gives the robot is a true
  `n_present` with a fresh timestamp.

## Part A: ingest and the tick, on gx10-1

1. `perception/src/perception/ingest_head.py`: pull `latest.jpg` at a
   configured rate (start at 8 Hz; the fresh rate is what it is), one
   persistent HTTP/1.1 connection if the Pi's server allows it and a
   new one per frame if not (record which), conditional GETs with
   `If-None-Match` so a stale frame costs a 304 and is never processed
   twice (the old service did this, rules 10), decoded on the GPU (nvjpeg
   through whichever binding builds; CPU `cv2.imdecode` as the
   recorded fallback with its cost). A frame carries the Pi's ETag,
   the receive time and the decode time. A dark camera is a fault the
   tick reports every 10 s to the ledger (`source` `perception`, the
   value migration 0005 already reserves) and the console shows; it is
   not silence. Two signatures, kept apart (rules caveat 8): a 503 (no
   frame), and a 304 streak under a healthy 200 (the same frame
   forever), which in the old service kept everyone present
   indefinitely because the unchanged branch never aged tracks and
   `camera_ok` counted only fetch failures. A frozen frame ages tracks
   exactly as no frame does. After 120 s of 503 with the
   robot idle (no run in flight, nothing speaking), the tick requests
   the daemon's `restart-current-app` once, records it, and does not
   request again for an hour; the brain's `camera_ok` reads the tick's
   fault line rather than inferring it. That closes the fourteen-hour
   hole with the same command that closed it by hand.
2. The tick (`perception/src/perception/tick.py`): the 40-line loop
   6.3 names over the modules built here, with per-stage timing on
   every tick written to a ring and summarised to the ledger once a
   minute (p50 and p95 per stage, frames in, frames fresh, faults).
   Nothing else is in the loop.
3. The unit: `deploy/perception.service` on gx10-1, after the brain's
   unit, with the same env-file pattern, a `uv` venv, no system
   Python; started by hand for the measurements and `enable`d only
   in Part E.
4. The store socket (added 2026-09-11 23:55Z after Part A found it
   absent): the brain's unit does not create `/run/hexapod` and
   `/health` reports `store_socket` null, so nothing can write
   `room_now` by the designed path. This brief authorises the deploy/
   edit: `deploy/brain.service` gains `RuntimeDirectory=hexapod` and
   `BRAIN_STORE_SOCKET` as `brain.env.example` already shows, one
   restart by the unit announced before and after, `/health` showing
   the socket, the diff in results 31. Part B.3 then writes through
   the socket ledger Part A proved against a real store server.

## Part B: faces, persons and the room model

1. Faces: SCRFD (the one 6.3 keeps; the 1920 variant is dropped)
   exported to ONNX and run on TensorRT and the CUDA EP from zero,
   both timed on the 1080p frame and on a 960x540 downscale, the
   faster kept and the other recorded; ArcFace embeddings for
   identity; the enrolment set is whatever the store already holds
   (`entities` of kind person with embeddings, if any; otherwise
   identity is anonymous for this slice and enrolment is Phase 7's
   tool).
2. Tracker and persons per `docs/rules/perception.md`: the
   four-phase association (shape carried, weights re-derived for a 125
   ms tick), identity entry and hysteresis, unknown-stable, the
   motion-validated guard on unknowns, attention as median yaw ratio.
   People per rules 1 and caveat 4, corrected 2026-09-12 00:55Z: a
   seen person is present at 1.0 at once and is forgotten at 0.05
   after 60 s; the ramp to 0.35 and the forget below 0.10 across two
   viewpoints are the object rules and this brief had misapplied them
   to people. The viewpoint counter needs head pose, which v1 has no
   frame for, so this slice has one viewpoint with the seam recorded.
   Re-derives with their reasons stated: object decay 300 s (its
   reason was a stationary robot), person decay 60 s (the plan's
   departure latency), the association weights and IOU match (chosen
   for 500 ms ticks), camera-motion compensation (optical flow we do
   not have). `ANON_THETA` 0.48 carried as an untuned seed with its
   0.38 to 0.5 bracket, since there are no labelled faces to tune it
   on. Every constant from the rules file, with its row cited in the
   code comment.
3. Room model: `room_now` written through the brain's store API every
   tick that changes it and at least every 5 s regardless, with an
   ISO `ts`, `n_present`, `camera_ok` and `camera_dark_s` (the fields
   the brain's `camera_ok` model reads today, rules 13), the people
   (id or anonymous key, attention, last seen, bearing in the
   identity TF), and the writer `perception.room`;
   `entities` rows for people with `last_seen` and `confidence`; the
   anonymous ledger keyed by embedding with one wake per person at 20
   s dwell; identity linger 600 s; the wake vocabulary and the four
   event types exactly as the rules file names them, delivered
   through the same path the brain's other wakes use.
4. Render: a pure function of a snapshot to the text the brain's
   context reads (the rules file's shape), with the VLM gist folded in
   only at publish time; the gist itself is Part D.
5. The faces feed for the Pi, which is how gaze reaches the body today
   without a contract change (rules 12): the Pi pulls `faces.json` at
   4 Hz and hands its own tracker a 2 s ROI hint. Serve the same
   document, same fields (`ts`, `camera`, `frame{w,h}`, `faces[...]`
   with pixel bboxes and landmarks of the decoded frame), from the
   console API under the token rule, rebuilt per tick from live
   tracks, and record its freshness. Pointing the deployed Pi at it is
   a config change on the robot (its `FACE_WIDE_*` URL), which is
   Ryan's or the deploy path's, marked as such; until then the feed is
   verified by pulling it from gx10-1 at 4 Hz and comparing its
   staleness to the old service's 0.3 to 1 s claim. The plan's pushed
   gaze frame at 10 to 15 Hz is the contract addition drafted
   separately and is not this slice's.

6. Brain-side, authorised 2026-09-12 01:50Z after B.3 found both
   gaps, done after B.5 so the brain restarts once: (a) `Store.set`
   gains a writer ACL of (table, key prefix) by socket client kind;
   perception may write `state.room_now`, `state.perception.*` and
   `entities` of kind person and object, and nothing under
   `state.mind.*` (B.3 found that any socket client could set
   `state.mind.proposal.ritual` and the robot would speak it within
   ten seconds; deliberately not exercised); a test that a perception
   client's write there is refused and logged. (b) The wake consumer:
   no wake transport exists (every wake today is in-process
   `engine.submit`, `trigger="presence"` is declared and unused), so
   the brain's scheduler reads undelivered perception wake rows from
   the ledger each tick, marks them delivered, and submits a `Turn`
   with `trigger="presence"` at the declared priority carrying the
   wake string, through the mind's existing handling of the four event
   types, never through `chat.send` (which would inject a person
   speaking); `store.md` names the row; a test per event type. One
   announced restart for both, then the live check on reachy, which
   is the robot's behaviour and not a bench: a person enters and
   dwells, the robot speaks the arrival once, the run recorded with
   its trigger.

## Part C: the measurements that decide the slice

1. Tick latency: p50 and p95 per stage and end to end at the pull
   rate, against the gate's 97 ms (today's CoreML figure); frames in
   against fresh. On both decoders (nvJPEG and cv2), since Part A chose
   nvJPEG on decode measured alone and the detector's consumption of
   its buffer made the whole tick 10 ms slower until a 4.4 ms numpy
   colour swap became a 0.07 ms `cvtColor`; a decoder is measured with
   the stage that consumes its buffer, and the pair is what is quoted.
2. Cost beside Tier A: task 19 Part B's instrument on `bench19-speak`
   (three cells: perception off; perception on with the room empty;
   perception on with one person standing in the camera's view and
   speaking to nothing, so the detector sees a human and the speech
   path sees only the harness), three runs each, first chunk and
   real-time ratio, plus E.1's ten harness turns for TTFT and decode
   rate with perception on against results 28's 0.424 s and 24.8
   tok/s. The overlap column on every run; the driver records its own
   client socket so a live turn can be separated after the fact.
   gx10-2's deliverables (settled 2026-09-12 02:55Z): the
   clause-arrival cadence per cell from the TTS log, which is what
   attributes a stretch to the brain's box; its GPU trace as the
   negative control, since perception runs on gx10-1; label
   `c2-perception`. GPU power on both boxes. The tick's store sink is
   off for these cells (settled 2026-09-12 02:56Z): with it on, cell 3
   would write `unknowns: 1` into the live brain for the cell's length
   and any turn of Ryan's would reproduce the 02:38Z question loop; the
   write's cost is B.3's measured number (0.150 ms p50, 25.4 ms max on
   the live socket, 0.526 ms without), cited, and C.2's point is the
   detector beside Tier A, which the sink does not change.
3. Presence and wake behaviour on recorded frame sequences: record
   three sequences from the live pull (empty room; one person
   arriving, dwelling, leaving; two people) as JPEG files with their
   receive times under `~/bench-archive/31/` (over 5 MB; sha256 and
   path in the results), replay them through the tick with the clock
   from the file times, and assert the rules: admit after the ramp,
   the dwell wake once, forget after absence, `n_present` right at
   every step. These are the golden sequences Phase 4's gate names;
   they stay for every later slice.
4. The second arm, only after Ryan has run the route script: the same
   Part A and B code on gx10-2 (a second checkout, its own venv, the
   models exported there), the same three cells with TTS's first
   chunk and real-time ratio as the number that matters, and gx10-2's
   own GPU trace. The table then says where perception lives: the box
   where the timely thing it sits beside moves least.

5. The three latencies Phase 5's gaze fallback needs, recorded
   separably with their sources: perception's latency per frame (C.1),
   the link's (the frame's Pi time against arrival on gx10-1; results
   15 E.2 holds the RTT), and the Pi's local loop (rules 12: 25 Hz
   tick, inference 12 to 15 Hz on 320-wide frames, locked ROI about
   17 ms, acquiring about 53 ms), beside the served `faces.json`
   feed's staleness at 4 Hz against the old service's 0.3 to 1 s
   claim. The proposal in `docs/contracts/proposals/gaze-frame-v2.md`
   takes its threshold from these.

## Part D: objects and the gist (after C, if the tick has room)

Scene gist on Tier B from the decoded frame in memory (the brain's
existing gist call, fed a frame instead of a JPEG fetched over HTTP),
at the cadence the rules file gives; objects from the head camera
(YOLO-World or the model the rules file names) into `entities` with
bearings. Measured the same way as Part C.2, one cell. If the tick
cannot hold 97 ms with these, they run at a lower cadence and the
results say so.

## Part E: the state

A third gate, found 2026-09-12 03:12Z: the deployed entry point
(`perception.tick.main()`) had been building the tick with no stages,
so the unit would have fetched, decoded and published `n_present: 0`
for a room with people in it and looked healthy; every detector figure
before that came from bench smoke scripts assembling the pipeline by
hand. The unit is enabled only after its own `tick_started` ledger row,
from a start the deployed way, names the six stages and the runtime
that loaded (and every runtime that failed to build); C.3's recorded
sequences run through the deployed entry point, never a smoke
assembly.

Before the unit is enabled, a second gate (found 2026-09-12 02:43Z): with
perception writing `unknowns: 1` every five seconds, the model asked
Ryan his name on every voice turn after he had answered it, because the
room render told it on each turn that an unidentified person was
present. The asking belongs to the one dwell wake; the render's count
of unidentified people must not by itself instruct the model to ask,
and a name given in the session must bind to the seen person (the
speaker binder, rules 12's DoA-to-face and the `speaker_bindings`
table) so the render can say who it is. Neither is built until this
gate is met; wakes stay disarmed and the tick stays off meanwhile.

Before the unit is enabled: the anonymous ledger has no persistence
(found 2026-09-12 02:01Z), so every perception restart forgets every
person and re-greets the room after twenty seconds of dwell. Decide
and record one of: a warm-up during which no dwell wake is delivered
(the source's 3600 s absence reset suggests the scale), or persisting
the ledger as the source did (`state/persons.json`, rules 13). The
check in B.6 relies on the reset, which is why it is stated here.

If Part C's numbers hold the gate (tick p50 under 97 ms, TTS's first
chunk and real-time ratio within task 19's spread, TTFT within 100 ms
of results 28's), the unit is enabled on the chosen box and the
robot's gates start reading a real room. If not, the numbers say what
is left (a lower rate, a smaller detector, the other box, or the
H.264 branch on the Pi that results 15 E.3 specifies, which is a Pi
patch for a later slice), and the unit stays off.

## Out of scope

Gaze (the Pi's tracker stands until a gaze frame exists in the
contract, drafted separately), the H.264 branch on the Pi, depth and
the OAK 4 (Phase 6), pose, enrolment, the console's perception views
beyond the fault line and a presence readout, any change to the
brain's gates, and any behaviour rule about addressed-or-overheard
(deferred by Ryan until the complete stack).

## Rules

Everything in CLAUDE.md, plus: no model or weight over 5 MB under
`bench/`; every model's export recorded with its source repo,
revision and the export command; the pull rate never above what
results 15 measured the Pi's face inference tolerating without drift
(15 fps moved it 8.6 %), and the Pi's own tracker rate and CPU
watched during every cell (the Pi journal read-only); the camera
endpoint is Ryan's robot, so a dark camera is reported, and a restart
by hand beyond the first in a task is announced in a step line before
it happens (the automatic path in Part A.1 is the design and is gated
off in dev and test runs, proved by a test); step lines with the
clock; results `docs/results/31-head-perception-slice-1.md`, raw
under `bench/31/<box>/`.

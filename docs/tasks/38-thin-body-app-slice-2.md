# Task 38: the thin body app, slice 2: the eyes and the neck (Phase 5)

For `gx10-1`, after task 37 (results 37, cf38b2e; slice 1 complete: the
v2 contract frozen, the shell proven on the robot for 3 min 41 s, the
old app restored). Issued under Ryan's standing word to proceed. Ryan's
steps are marked; every Pi step is announced with the way back written
first; a step that depends on a permission says what to do if it is
refused (results 37: the classifier refused at 05:22Z what it allowed at
04:39Z, and Ryan ran the install himself).

## Why the order changes

The draft phase map put motion in slice 2, audio in slice 3 and the
camera in slice 4. Task 37 B.1 found there is no daemon tee: the daemon
runs `--no-media`, the old app owns the camera, microphone and speaker,
and the daemon runs one app at a time. So while the shell is the current
app perception sees nothing, and a motion slice without the camera has
no gaze to drive: nothing perception-driven can be judged. This slice
therefore takes the camera and the neck together, the loop that makes
the robot look at someone, and leaves audio to slice 3. Two windows,
each announced, bounded and restored: the first sighted and still, the
second sighted and moving; both deaf and mute, said in those words.

Inputs: `docs/contracts/body-protocol-v2.md` (frozen; 3.5 `pose`, 4.10
`gaze` in its three shapes, 4.11 `look_at` with its named room, 2.0
`hello`); REWRITE-PLAN 6.6 (what the Pi keeps as code: the motion
integrator, force bus, channels, voices and emotion specs with their
2,400 lines of tests; the velocity lead and edge gain stay in the
voices; the Coral sidecar behind a flag; one camera path) and 6.3 (the
fallback rule); `docs/rules/perception.md` sections 4 (camera-motion
compensation) and 12 (the gaze feedback path as it exists); the
Pi-side list (items 1, 5, 6, 7, 9, 10 partly, 13, 14); results 31 C.5
(the link's latencies without a frame timestamp) and 37 C.1 (the old
app's cost, two processes, 84.65 percent and 220.9 MB).

## Part A: the body's rules, extracted before anything is lifted

There is no `docs/rules/` file for the Pi's motion or camera code; the
extractions so far covered the brain, the mind, perception and the voice
gateway. Read-only, from the installed old app on the Pi (the wheel in
`body/env/wheels/`, the same bytes) and the RRRobot checkout task 31
B.5 used: `docs/rules/body-motion.md` in the rules format (rule, value,
source line, the reason quoted and dated, carry or re-derive), covering
the motion integrator and force bus, the channels and voices (spring
constants, damping, velocity lead, edge gain, rate limits), the emotion
specs, the attention loop (`wide_attention.py`'s selection order and
TTLs, `look_at_image` and its intrinsics constant, the acquire ramp,
the idle glances and explore buckets, `rest` and what it does not
suppress), the Coral sidecar's interface and its cost (results 37 C.1:
45.45 percent of a core, 58.1 MB, its own venv), the real-time priority
split between audio and motion, the touch shadow thresholds, and the
camera pipeline (the two branches that survive, the third that wedged
the codec, the JPEG route's rate, `RRROBOT_OWN_CAMERA`). Also
`docs/rules/body-camera.md` if the camera half is long enough to stand
alone. The 2,400 lines of motion tests: where they are, what they
assert, and what it takes to run them in the body package.

Added 2026-09-14 08:11Z from window 1 (results 38 C.3): the rules format answers
"what does this code decide, and why", and Part A's camera half
extracted 94 rules without the four characters that mattered: the old
app retrieves a frame with `appsink.emit("pull-sample")`
(`camera_pipeline.py:212`), because this Pi's introspection exposes no
pull method on the appsink at all, and the shell's first window pulled
no frame (130 faults in 62 s, both branches, `'GstAppSink' object has
no attribute 'try_pull_sample'`). So the rules format gains a plumbing
section beside the rules: "what this code does that a reimplementation
must copy", one line per call that touches a device, a binding or the
SDK, with the line cited. Part D lifts far more code than Part C did
and does not start until `body-motion.md` has that section for the
motion integrator, the force bus, the voices' timing loop, the head
command path and the sidecar interface.

## Part B: the brain's side of v2

1. `hello` on the converge push (contract 2.0): `brain_id` that is not a
   hostname or an address, contract 2.0, and the reason cited from
   results 09 finding 15. The shell's `identity_verified` goes true and
   its once-per-session lapse line stops appearing; that is the first
   live check, read from the shell's journal on the robot (results 37
   C.7).
2. The brain accepts and stores the body-to-brain frames slice 2
   produces: `status` (already), `pose` (to perception over the socket,
   and one ledger row per change of `moving`), `touch` and `imu_event`
   as rows. Anything perception derives from `pose` or `frame_ts` into
   `room_now` or `tick_summary` goes through the keys modules (task 36
   J's rule; results 37 A: wire frames have a schema, store rows do not).
3. `look_at` from the brain: `[LOOK:<ref>]` resolves through
   `object_bearing` (task 35 Part H's route, its person branch still
   off) into one `look_at` frame with `kind`, on the socket; the Pi-side
   parser stays as it is for the old app. This is what closes Pi-side
   item 1 (the object look) when the shell is the body.

## Part C: the camera in the shell

1. The shell owns the camera when it is the current app, the way the
   old app does (`RRROBOT_OWN_CAMERA` and the override daemon patches are
   hardware facts and carry), with exactly two branches: the JPEG route
   at today's rate and the lores tee for the Coral fallback, and never a
   third. The reason is empirical, not mechanistic (corrected 2026-09-14 05:51Z from
   `docs/rules/body-camera.md`, 02fa21e): the codec wedged twice, once
   in the daemon around 2026-07-10 when a JPEG branch was teed into the
   shared pipeline, and three times in the app on 2026-09-06, 09-11 and
   09-12 with three plain appsinks in-process (`queue2:src`, the ASD HD
   branch, in D state in `v4l2_m2m_fop_poll`), which refutes the code's
   own comment that an in-process pipeline with plain appsinks does not
   have the fault; that comment is the thing that would mislead an
   implementer. Two branches are what has been shown to work; if two
   ever wedge, the next lever is the SDK pin to 1.8.4 with the daemon
   venv pinned too, Ryan's. The device reopen takes about 29 s after a
   switch (results 37 C.9); the shell answers 503 until the first frame,
   as slice 1 did.
2. `latest.jpg` with the frame timestamp header and the monotonic
   sequence (Pi-side item 5), the conditional GET and ETag shape
   preserved exactly (results 37 B.2), `frame_ts` as `CLOCK_MONOTONIC`
   plus the wall-clock-synced flag (item 13); perception fills the gaze
   frame's `frame_ts` from it and trusts the wall stamp only when the
   flag is set.
3. Window 1, sighted and still: the shell as the current app with the
   camera and no motion, the head wherever it was; perception on the
   shell's frames (the tick's stages, fresh_hz, faults zero after the
   reopen); task 37 C.2 measured for the first time: perception's
   latency and the link's split over 200 frames from `frame_ts`, against
   results 31 C.5's gx10-1-only figures (12.5 / 16.0 ms perception, 18.8
   / 28.0 / 43.3 ms link, 31.3 ms p50 together); the self-heal disarmed
   around the switch and re-armed after, from the rows; the old app
   restored; a person seen again as the proof (results 37 C.9).
   Window 1 ran 2026-09-14 08:11Z for 1 min 57 s: the pipeline reached PLAYING with
   every hardware line executing for the first time (parse_launch, caps,
   the device, the two-branch tee, dmabuf import, the encoder at q65,
   boot to healthz 0.609 s with the camera attached) and no frame came
   out, for the reason in Part A's addendum; fixed by the old app's own
   mechanism (`emit("try-pull-sample", timeout)`, keeping the timeout so
   0.0 Hz can print) with the tests' fake appsink reshaped to the
   robot's shape (action signals, no pull methods); found before the
   window and fixed: `BODY_CAMERA` read from the process environment
   only, which the daemon does not pass, now read through `pick()`; the
   robot's `.env` restored byte for byte. A second window with "a frame
   is pulled at all" as its first check, then everything C.3 was for.
   Window 2 ran 2026-09-14 08:17Z for 2 min 37 s and succeeded: a frame within 7 s of
   the switch, both branches at their configured rates (8.17 and 15.17
   Hz), zero faults, q65 taking (Content-Length p50 234,689 bytes), the
   six v1 headers unchanged; perception could not tell the difference
   (in_hz 7.997 and fresh_hz 5.531 against the old app's 7.999 and
   5.116), the gist calling, a wake delivered; Part B's owed check paid
   (`identity_verified` true, `hello_seen` 1, the lapse line absent).
   The split as first formulated is withdrawn: `fetch - age` came out
   negative at p50 because `X-Frame-Age-Ms` is the age of a cached
   frame and includes cache dwell, which is not part of the request,
   so age and fetch overlap and neither contains the other; the
   clock-domain reasoning (durations, never instants across hosts) was
   right and is why the rest means anything, and the nesting assumption
   was a separate claim hidden in arithmetic, found only because the
   number went negative. Three assumption-free numbers stand: link
   round trip 12.871 ms p50, 14.237 p95, 29.784 max on gx10-1's clock
   alone (faster than the old app's 18.837 ms, observed and not
   explained, not to be claimed until isolated); staleness at serve
   80.226 ms p50 on the Pi's clock alone; the true capture interval
   125.21 ms mean against a 125.0 target, a quantity no consumer can
   compute (140 distinct frames across 200 requests), its spread
   consistent with the identity drop being probabilistic. Two
   window-only items stay unexercised: 0.0 Hz printing (needs a real
   stall, not forced) and the wedge differential (nothing wedged; two
   branches holding is evidence for the empirical rule, not proof).
5. Added 2026-09-14 08:17Z: one more header, capture to available, ending exactly
   where the cache begins, so pipeline, dwell and serve-plus-transport
   nest and the split C.2 promised can be taken from the headers alone;
   measured in window 3 (Part F), which this slice runs anyway.
4. The camera health surface (added 2026-09-14 05:51Z; Pi-side item 11): the Pi has
   none today, no bus watch, no fault counter, no health flag, no
   watchdog, and the app's 10 s throughput counter sits after the
   blocking pull-sample so the one line that would print 0.0 Hz cannot
   print, which is why both wedges were found from the kernel log. The
   shell has a bus watch, a fault counter and a health flag on the
   `status` frame, the throughput counter before the blocking pull, and
   a dead pipeline reported as a fault the daemon and the console can
   see; test: a stalled appsink is reported within ten seconds. Its
   justification, from window 1 (2026-09-14 08:11Z): the health surface named the
   sink, the exception, the call and the count, marked both branches
   stalled and put the last fault's words on `/status`, so a pipeline
   that played and served nothing was diagnosed in two minutes from
   gx10-1 without ssh; on the old app the same failure has no surface
   and presents as a dark camera, which is the condition the self-heal
   restarts apps for. The absence of any frame timestamp on the Pi's camera path is confirmed
   by absence (the only frame identity is an integer counter), which is
   why task 37 C.2 was never measurable. Decided 2026-09-14 06:46Z: the status frame
   is governed by the frozen v2 schema, and if it has no field that
   means camera health the contract gains one as an additive optional
   field (a `camera` object on `status` with health, fault count and
   the last fault's words, absent when the shell has no camera), the
   schema and the two-sided conformance test updated together, and one
   change-log line in the contract; the freeze forbids silent change,
   not additive fields with their test, and health goes where it means
   health. Also decided: the shell cannot own the camera and stay
   stdlib-only (GStreamer comes through `gi`, present in `apps_venv`
   and absent from gx10-1's venv where the tests run), so `gi` is
   imported lazily inside the camera module behind ImportError,
   `dependencies` stays literally empty (nothing is installed), and the
   packaging test is narrowed into a stronger pair (every module-scope
   import stdlib; the one non-stdlib name allowed only in that module,
   in a function, guarded); no camera sidecar, because the Coral
   sidecar is the precedent for the expensive shape.

The four camera values (`RRROBOT_OWN_CAMERA`, `RRROBOT_LORES_FPS`,
`RRROBOT_JPEG_FPS`, `REACHY_CAMERA_MODE`) are read from the robot's live
`.env` that gx10-1 has held since task 37 B.1.8 (b180b92), not from
code defaults, and the rules file says which it read and the file's
digest.

## Part D: the neck in the shell

1. The motion integrator, force bus, channels, voices and emotion specs
   lifted as code into the body package with their tests, run in the
   body package before anything moves; the real-time priority split
   kept; what changed to make them import (paths, config prefix) listed.
   From Part A (`docs/rules/body-motion.md`, 922f488; added 2026-09-14 06:07Z), by
   name so it is not found in Part F: (a) the WAITING attention weight
   is a linear 1.0 to 0 decay over the 5 s `face_lost_delay`, where a
   single dropped frame costs about 0.008 of weight; the docstring at
   `camera_worker.py:89` says a fixed 0.8, and that 0.8 step-down was
   the head ping-pong bug (`camera_worker.py:1791-1809`), so a port that
   implements the docstring reintroduces a bug that was found and fixed
   once, exactly where Ryan is judging the head; the decay is the rule
   and the docstring is wrong. (b) `emotion_specs.py`'s soft-limit crib
   lists the pre-raise body-yaw 60 and antenna 155 against the live 92
   and 172; thirteen comment-versus-code disagreements are in the rules
   file's section 17, and the code is the rule in every case. (c) The
   tests are 3,039 lines and 163 functions (not the plan's 2,400) and
   can come as-is: they live outside the stdlib checker's path, numpy
   and pytest are already in the shared venv, the one scipy reference
   is a dead import, and `voices.py` needs a two-line edit (a dead scipy
   import at :51, one `np.deg2rad` at :420) to be stdlib-only; five of
   seven modules already are; only `manager.py` needs real work
   (`reachy_mini` and `rrrobot.config`). The estimate of 139 of 163
   running unchanged is an estimate until run. (d) The RRRobot checkout
   at 487a4db is byte-identical to the installed wheel for all thirteen
   cited files today, so every line number in both rules files is
   verified against what runs; this stops being true the moment anyone
   deploys, and the results say on which day it was true.
2. The `gaze` consumer, all three shapes: `target` drives the voices
   with the velocity lead and edge gain as today, `ttl_ms` past `ts`
   then release to idle behaviour, `track_id` change drops the local
   lock; `null` releases at once; `hold` holds a pose and suppresses the
   local tracker even in fallback mode, ends on its deadline, on a
   `target`, on `hold: null`, or when the socket dies, and is never
   converge state (the contract's four properties, each a test).
3. `pose` out at 10 Hz and on every commanded move's completion, the
   completion being the half that matters (contract 3.5).
4. `look_at` consumed: every `kind` as `raw` is conformant; the decision
   for `kind: person` made against the real motion code and stated
   (Pi-side item 14): with the Coral fallback off, a person look drives
   the target and perception's next gaze frame takes over; with it on,
   it arms the selector. Say which and why in the results, and the
   route's person branch (task 35 H's flag) flips only if the answer
   makes it safe. Decided 2026-09-14 09:59Z (7758323): with the fallback off there is
   no selector, so the answer is forced, and the mechanism is the real
   choice: the old app's `look_yaw_with_hold` registers a
   `DirectedTurnVoice` with `GAZE_SUPPRESSION` 0.0 (`voices.py:1499` today; this brief cited `:1502` -- CORRECTION 2026-10-01),
   which silences gaze for the whole 3 s turn-and-hold, so a person
   look built that way cannot be taken over by perception's next frame
   (results 36 G.5's open loop replacing a closed one, and it would
   pass review); instead the person branch occupies the gaze slot
   through the same voice at the same weight with no suppression, and a
   real `gaze.target` supersedes it in one tick; every other kind takes
   the open-loop turn. Task 35 H's flag does not flip in slice 2; its
   precondition is a window-3 observation, not an argument: one
   `[LOOK:<person>]` followed by a `gaze.target` taking the slot within
   one gaze period (67 to 100 ms), read from the pose frames; if that
   holds, the flag flips and the body needs no change.
5. The Coral tracker behind a flag, off by default, its interface from
   Part A; a test that the flag arms the selector and that off means the
   sidecar process does not exist (results 37 C.1: it is the dearer
   half of the old app). `HEAD_TRACKER_TYPE`'s code default is
   `mediapipe`; the deployed `.env` overrides it to coral, which is why
   the sidecar was running, so off returns the code to its own default.
   The Coral rate ("about 18 FPS") is a comment with no measurement on
   this box and is not carried; if the flag decision in Part E needs the
   number it is measured in window 2, not assumed.
6. `emotion` and `sfx` consumed as frames (the emotion specs from Part
   A; `sfx` plays nothing in this slice, since audio is slice 3's, and
   says so in a status counter rather than silently).
7. The idle glances and explore buckets as today until Phase 6's
   spatial model; `rest` as today.
8. Added 2026-09-14 06:39Z from Part B's restart check: reachy_mini 1.10.0's
   `look_at_image` asserts `0 < v < 1296` (exclusive) while its message
   says the interval is inclusive, with a TODO above it saying the
   bounds are wrong for the raspicam; a face on the top edge of the
   2304x1296 frame (someone close and tall, exactly where the edge gain
   should move the head fastest) raises, `camera_worker._tick_loop`
   catches it as a tick error, and the head does not follow for that
   tick; 22 occurrences in six hours in the Pi's journal (04:01:02Z to
   06:33:19Z), invisible in a chart and noticeable in a room
   (`docs/rules/body-motion.md` section 9a). The shell clamps the aim
   point into the open interval in the caller before the SDK call
   (min(max(u, 1.0), W - 1.0), the same for v), never by widening the
   dependency's assertion; tests at v = 0.0 and v = 1296.0.
9. Added 2026-09-14 08:37Z from the plumbing section (`docs/rules/body-motion.md`
   section 19, 4952c0e, 53 items in five columns, 157 citations
   verified against the wheel): the one addition beyond the lift is the
   motion equivalent of C.4. `set_target`'s exception is swallowed at
   DEBUG and never retried (`manager.py:896-897`) while the send counter
   increments before the send (`:880`) and the dedup state updates as
   though the pose landed, so every surface reports a healthy send rate
   over a robot that does not move: window 1's shape with the health
   surface removed. The shell counts the swallowed exception, puts its
   last words on the status frame beside sends attempted against
   acknowledged, and reports a stall of the tick or the send path within
   ten seconds; the additive-field rule of C.4 applies if `status` has
   no place for it. Three traps named at the top of the port, from the
   same section: (a) the swallow above; (b) `create_head_pose` has two
   shapes in the old code (`manager.py:808-817` all-keyword with
   `degrees=False, mm=False`, against `:276` six positional zeros with
   `degrees=True`, harmless only because every value is zero); copying
   the second into the tick is 57.3x on every rotation and 1000x on
   every translation, silent, and reads as a tuning problem that would
   be "fixed" by detuning the gains; gx10-1 has no SDK installed, so a
   porter cannot resolve it by reading the SDK; (c) the quiet-tick short
   circuit (`manager.py:963` against `:989-991`) latches if hoisted
   above `step`, the obvious optimisation the method name invites:
   phases stop advancing, nothing moves, the check stays true, the
   diagnostic line keeps printing at 47 Hz. Four items in the section
   are marked INFERRED (scipy's extrinsic/intrinsic convention among
   them, scipy not installed here) and stay so until something on the
   robot verifies them; a guess copied as plumbing is the fault class.
   Two honest negatives: the force bus touches no device, binding,
   socket or thread, and `wide_attention.py` is pure selection over an
   injected snapshot, liftable verbatim.
   Landed as D.1 (63f1758, 2026-09-14 09:13Z), and the pattern replaces the wording
   above for the rest of the lift: a trap is made impossible, not
   named. `create_head_pose` is keyword-only with no defaults on
   `degrees` and `mm`, so the wrong shape is a TypeError rather than a
   silent 57.3x; the WAITING weight carries a test that runs the
   docstring's 0.8 step-down and fails, plus a grep-as-test that the
   literal appears nowhere near "waiting" except in the explanation of
   why it is wrong; the quiet-tick check has the hoisted form written
   out as a subclass in the tests, which fails and then demonstrates the
   latch (500 ticks, nothing moves, health still ok). Three of the 163
   lifted tests were red against the unlifted source (the always-on set
   holds nine voices and the test asserts six; a breathing voice sampled
   as a pure sine; an exact-zero antenna assertion against a 3e-5 sway),
   each reproduced to the last digit before anything changed, so
   `body-motion.md` 18.3's "only ever run green" is the rules file's
   error, and this brief makes no claim that the old app's motion suite
   covers anything: it has been red and unrun for some time. 160 of 163
   passed unchanged, a measurement replacing Part A's estimate of 139.
   numpy 2.5.2 and scipy 1.18.1 are in `apps_venv` (measured), and the
   packaging rule was not widened because no lifted module needed them:
   "already present in apps_venv" is never a reason to declare. The
   motion health surface rides on `status.motion_detail`, optional,
   absent without motion, four required keys because sends attempted
   against sends acknowledged is the diagnosis and either alone is the
   old app's lie, throughput windows closed by the watch's own thread so
   a dead tick prints 0.0 Hz; schema, prose, change-log line, brain
   parse and fourteen conformance tests in one change. The config
   prefix is `BODY_MOTION_`, read through `pick()` and never
   `os.environ` at import, since the robot's `.env` carries the old
   app's unprefixed keys beside it.

## Part E: perception sends gaze and reads pose

Hazards from Part D, by name (2026-09-14 09:59Z): `TARGET_GAIN` 0.95, the old
`tracking_scale` lens-tolerance margin, is applied once and on the body
side; over v2 the pixel-to-angle conversion happens in perception, and
if it applies its own margin the two compound and the head undershoots
by 9.75 percent, which reads as a tracking fault and gets "fixed" by
raising a gain somewhere else. The contract's `pitch_deg` is positive
up and the body's channels are positive down; `headframe.py` on the
body side is the one place either direction is spelled (keyword-only,
named tuples), and perception's side spells it once too, with a
two-sided test on a real frame. The wire's emotion intensity is an
alpha in [0, 1]; the body maps it against its own maximum, never
passes it raw. A citation is spot-checked before it ships (two were
off by three lines in D's docstrings and caught by re-reading).

1. Perception emits `gaze` at 10 to 15 Hz while a target exists (the
   attentive person, else the roster's rule from rules 12), the release
   when it stops, and the hold when the recorder asks for it (task 31
   C.3's asterisk: a person sequence with the head held is now
   recordable).
2. Perception consumes `pose`: the bearing of every entity through the
   head pose (rules 4's camera-motion compensation), and "absent across
   two viewpoints" (rules 1) with the fixed identity TF replaced; the
   keys rule for every derived field.
3. The fallback rule (6.3, the proposal): the round trip measured as
   gaze `ts` to the `pose` frame that reports the move's completion,
   over 200 targets, against the Pi's local loop from Part A's numbers
   (rules 12: inference 12 to 15 Hz, locked ROI about 17 ms); the
   threshold between about 20 and 50 ms from results 31 C.5 replaced by
   the measured one; the flag's default set from it and the reason
   written.
4. The relay (added 2026-09-14 10:41Z; E.1 and E.2 landed at b181f10, not live).
   `gaze` is a brain-to-body frame and perception cannot reach the
   `/robot` socket, so a frame perception emits reaches nothing until a
   brain-side relay exists; the store socket is not a transport at 5 to
   15 Hz (results 31 B.3 measured `set` at up to 25.4 ms on the live
   brain, which is why `room_now` was cut to 5 s), so perception writes
   a tmpfs document in `faces.json`'s shape and the brain reads it. The
   relay is a brain task that reads the document at or above the emit
   rate with a cursor on `seq`, validates each frame against the v2
   schema before pushing, pushes in order, counts gaps and refusals,
   refuses a document older than one gaze TTL, and is silent and
   counted when the document is absent; its counters on the brain's
   health so a relay pushing nothing is visible. Sequence: the relay
   lands first with one announced brain restart on a clean tree (a
   reader with no writer is harmless), then perception's announced
   restart with `PERCEPTION_GAZE_PATH` set (it ships unset and writes
   nothing, refusing to be a writer with no reader), then window 3.
   Three things not faked: the contract's 10 to 15 Hz is not reachable
   (fresh frames arrive at about 5.5 Hz, results 38 C.3, the pull rate
   pinned by results 15 E.2), so the stage emits one frame per new
   measurement plus edges and never from a timer, and the contract
   gains a change-log line stating the reachable rate beside the
   figure; `frame_ts` is built as arrival minus `X-Frame-Age-Ms` on
   gx10-1, a bound understating perception's latency by at most one
   fetch, never from `X-Frame-Ts` even when synced (that would be
   window 2's cross-host subtraction again), old-app frames counted
   separately; E.3's completion is the first after the commanding frame
   with its start edge inside `gaze.ts` + 400 ms (the last-completion
   choice reads 2400 ms against 1040 on the same feed, because a
   `LookVoice` emits two). Not moved: `entities.yaw` into the body
   frame, because `perception_views.py:1115` hardcodes the identity TF
   onto every `object_bearing` answer and that route is live; the
   roster carries the compensated bearing; the two-sided change is the
   next slice's.

## Part F: window 3, sighted and moving

Held at 2026-09-14 23:45Z by the pre-flight, which is now a rule
(CLAUDE.md): the shell's `main()` built the body with no robot sink,
`_build_motion(None)` logs an ERROR and starts nothing, and the
docstring's "on the robot main passes reachy_mini.ReachyMini" named a
caller that did not exist; with `BODY_MOTION=1` the window would have
been spent deaf, mute and moving nothing. Measured on the robot before
the fix: `ReachyMini.set_target(head, antennas, body_yaw)` matches
`body.motion.head.RobotSink`'s protocol exactly, and `create_head_pose`
lives in `reachy_mini.utils`, not on the package root. Decisions
(2026-09-14 23:47Z): on the robot the SDK's `create_head_pose` is passed, the only
one that has driven a motor; D.1's stdlib composition stays for
off-robot and tests, marked untested, and the window's first check
compares the two on the Pi for the same inputs so D.1's becomes
verified or is dropped; which ran is on `/status`. The SDK robot and
pose factory are constructed lazily behind ImportError as the camera
does for `gi`, loud on failure and starting no half-system. The
packaging rule is a deliberate list, one entry per allowed non-stdlib
name with its module and reason (`gi` in camera; `reachy_mini` in the
motion wiring), still failing on a new third-party import anywhere and
on a guarded import in a module not on the list. The motion path is
grepped for the same shape (a comment or docstring naming an injection
or caller that does not exist) and what it finds lands with the fix.
Window 3 opens after the rebuild, the install (Ryan runs the line if
refused) and a re-run pre-flight, announced.

Window 3 ran (2026-09-15 00:19Z): 2026-09-15T00:11:29.672Z to 00:15:13.533Z, gx10-1
UTC, 3 min 44 s. The head was driven by this system for the first
time: motion started with the SDK robot as the sink and the SDK's pose
factory, 250 ticks at 46.97 Hz, send 42.57 Hz, sends attempted 225 and
acknowledged 225 (the pair the old app cannot show), faults 0,
`SCHED_RR 40` granted on the robot (D.1's untested real-time item
settled; it cannot be granted on gx10-1), boot 4.493 s of which about
four seconds is the SDK taking the robot connection. Before the window,
not in it: `python -m body.motion.sdk` on the Pi (constructs no
ReachyMini, safe beside the old app) found D.1's stdlib pose
composition identical to the SDK's to 2.2e-16 over seven samples, so
it stays as verified. The split nests: 200 rows, sign violations 0 and
0; intake p50 0.068 ms; dwell p50 76.976 ms pooled, but split by first
delivery (n 134, p50 41.665) against repeat poll (n 66, p50 212.46):
the serve is 42 ms and the tail is our own repeat polling; fetch p50
13.524 ms against window 2's 12.871, so the header did not move the
link. Perception read 172 head poses, `targets_no_pose` fell from 1509
to 0, and the brain holds a `body.pose` row at 00:11:42Z as a
transition from unknown, no further rows because nothing made a
commanded move (D.3's measurement). What the window could not do:
nobody was in view, so no gaze target was built, none relayed, and the
round trip was not measured; Ryan's judgement was not asked for,
correctly. The finding: `BODY_CAMERA_JPEG_FPS=15` was ignored (the
shell ran at 8), the same process-environment-only read as
`BODY_CAMERA` before window 1, and every `BODY_*` key but two was the
same, nineteen keys that looked settable and were not; all 22 now read
through `pick()` and an AST walk over `load` fails on any `BODY_*`
read with `environ.get`, seen to fail (eca8169). Robot restored, the
`.env` byte-identical, the self-heal re-armed at 00:15:29Z.

Window 4, the slice's close, runs when Ryan is next at the robot and
says so: bounded as before; `BODY_CAMERA_JPEG_FPS=15` (the encoder's
sustained rate from the branch counters, `fresh_hz` at the 8 Hz pull,
bytes per second); a gaze target built, relayed and driven with the
round trip read from the completion pose (E.3); the person-look
observation that is task 35 H's precondition; the 60 s hold recording
with the head still; one `[LOOK:shelf]` to a `look_at`; and Ryan's
judgement of the head following him against the old app, asked for
once the head is following and not before.

Window 4 ran (opened 2026-09-15T02:34:45Z gx10-1 UTC) and the loop
closed end to end for the first time: targets built 220, sent 220,
dropped 0; the relay pushed 223 with 0 gaps; sends attempted 1780
equal to acknowledged; the pose edges showing commanded moves
completing around his bearing. Ryan's judgement, verbatim (2026-09-15 02:42Z): "the
movement is more responsive but also less natural than the previous
tracking. It seems to hunt more the further I move away from center,
overshooting, then wobbling back and forth for a bit. The body itself
no longer pivots after a gaze comes to a rest, and the eyes are black
and disabled. Overall working, but needs some fine tuning." The plan's
gate ("tracking feels no worse than today") is not met. Before
anything changes, three reads from this window's rows and pose frames:
(1) the hunting: overshoot amplitude and settle time against target
bearing from the pose edges, the candidates from the rules file ruled
in or out from the frames (the edge gain on a target already carrying
perception's conversion, the `TARGET_GAIN` hazard in reverse; the
velocity lead against a 5.5 Hz target where the old loop had 25 Hz;
the WAITING decay; the spring constants against a 47 Hz tick), no
tuning by feel; (2) the body pivot after a gaze rests: whether the old
app's body-follow is not lifted or not wired, and whether it is this
slice's or the base's (plan 6.6 moves body yaw to `base_state` and
`look_at`); (3) the eyes: the LED eyes are on the Pi's keep list (plan
6.6) and were not in this brief's parts, an omission of the brief and
not a fault; black is the honest state for a shell that does not
drive them; they become an item of this slice or the next, stated.
Slice 2 does not close until window 5, after the diagnosis and the
fix, with his judgement asked again.

Window 4 closed at 02:43:36Z (8 min 51 s), the old app back, the
self-heal re-armed; results 38 at 0e4a1bc. His judgement is in the
rows: over 256 completions, successive-completion yaw reversals run 38
and 33 percent with median corrections of 0.5 and 0.9 degrees inside
30 degrees of yaw, and 65 and 62 percent with corrections of 7.3 and
5.3 degrees beyond it; he described a mechanism and the instrument
agrees at the distance he named. The diagnosis from the frames, no
tuning by feel (2026-09-15 02:49Z): the tick was 46.98 Hz, the rate the spring
constants were tuned at, so the tick is ruled out; what changed is the
target rate, 5.5 to 7.3 Hz from perception against about 25 Hz from the
old local tracker, so the 47 Hz integrator chases a stale aim between
targets, and the edge gain raises omega by up to `EDGE_BOOST_MAX` 0.40
only above `R0` 0.45 of the frame radius, exactly where the reversals
double; adaptive critical damping is a continuous-time property and the
sampled loop at the edge is not critically damped. The WAITING decay
is a possible secondary and cannot be primary, since the hunting
happens while the face is tracked. Measured and good: the encoder
sustains 15 fps at 1080p (jpeg_sink 14.70 Hz, zero faults, about 3.45
MB/s), and at an unchanged 8 Hz pull `fresh_hz` rose from 5.531 to
7.30, a new frame on about 92 percent of polls instead of 69, a 32
percent faster target rate on the mechanism's side; the full shell
costs 36.45 percent of a core and 146 MB in one process against the
old app's 84.65 percent and 216 MB in two. A miss, recorded: the gaze
journal (`PERCEPTION_GAZE_JOURNAL`) was not armed, and the rolling
document holds sixteen frames, so the round trip, the fallback
threshold and task 35 H's supersession could not be paired after the
fact; the instrument existed and was not switched on, the shape of the
keys. The body pivot after a gaze rests is body-follow, not carried by
Part D's recorded decision (rules section 7, re-derive on a hexapod)
and predicted in those words, but it goes in the gate's accounting as
a visible regression against the old app, the base's to restore
through `base_state` and `look_at`. The eyes: in no part of this
slice; lifted in window 5 if `body-motion.md` shows the LED driver
trivial, else slice 3, stated.

Window 5, when Ryan is next at the robot, in this order: (1) the gaze
journal armed before the switch, verified from the row; (2) the
confirmation read first, reversal rate against `head_gain` per
completion, the window stopping at the read if the mechanism is not
confirmed; (3) one change decided from the confirmed mechanism with a
sampled-loop argument written before it is made, not a gain by feel:
the edge boost made a function of the measured target rate (no boost
when the target period exceeds the spring's time constant), or the
target extrapolated between frames from its own velocity so the
integrator aims where the face is rather than where it was; the results
say which and why; (4) at 15 fps; (5) the round trip, the fallback
threshold and task 35 H's supersession from the armed journal; (6) his
judgement asked again once the head is following.

Settled 2026-09-15 02:51Z: the eyes are in window 5. `rrrobot/eyes.py` is 455 lines
of stdlib plus `serial` imported lazily inside a function behind
ImportError, fail-soft by its own docstring (no device or no pyserial
means eyes disabled), the wire protocol in the module (RGB, CFG and
INTENSITY over CDC-ACM at 115200), the smoothing in the firmware so
there is no tick to add; pyserial is in `apps_venv`, `/dev/ttyACM0`
exists and is openable by `pollen`; one SEAMS entry, no dependency
declared. The change, if the confirmation read is clean, is the
rate-aware edge boost, with the argument written before the change:
making the boost a function of the measured target rate makes the
symptom rate-dependent in a predictable direction and so confirms the
mechanism, where extrapolating the target improves a stale aim whatever
its cause and would mask a wrong diagnosis; a rule against a patch,
with slice 3 adding a third consumer of the same loop. The free first
evidence: the reversal table at 7.30 Hz compared with window 4's,
before any change. The SDK's `set_automatic_body_yaw` and
`set_target_body_yaw` are read-not-decided and go into the base's brief
before anyone budgets for the old consensus loop; not window 5, since a
body pivoting while Ryan judges the head would confound the one
measurement. The eyes and the boost are built off the robot first, tests
seen to fail both ways, so window 5 is the switch, the reads and his
judgement.

Window 5 ran (opened 03:12:50Z gx10-1 UTC, 2026-09-15 03:21Z) on the installed 0.3.1
at 15 fps with the gaze journal armed and verified from the row; the
eyes were not built in time and the window opened without them; the
sequence became the read first on the unfixed bytes and 0.4.0 only if
confirmed, because the rate-aware boost has no off switch (the rate is
measured) and with it active `head_gain` clamps to 1.0 everywhere and
the read's independent variable vanishes. Ryan on 0.3.1 at 15 fps:
"right now it is perfectly acceptable, and slightly better than the old
app" (the eyes confound named: the LED board held the last app's state,
black in window 4 and lit in window 5 on identical bytes). The
confirmation read refuted the mechanism: 2,789 gaze frames, 296 paired
completions, every one with `head_gain` 1.0, 36 percent still
reversing, the boost never applied anywhere in the window, and the
rate-aware ceiling at 7.98 Hz (1.1530) above the highest gain seen
(1.1115), so 0.4.0 would have changed no servo command and a "better"
would have been credited to a change that did nothing. 0.4.0 is not
installed and the boost comes out rather than being tuned. What
stands: the target rate was the lever (7.30 Hz read "less natural,
hunting" and 7.98 Hz read "perfectly acceptable" on the same bytes),
and the plan's gate is met on 0.3.1 at 15 fps; the camera's frame rate
was the fix. Open and named: window 4's distance dependence has no
mechanism; window 5 sampled near centre (215 of 232 completions inside
15 degrees) so the bands are not comparable; the WAITING decay is the
one candidate left, tested in the next window against the journal with
Ryan asked to spend time at the edges. The eyes item gains the
requirement: a known state on start and on stop, and the driver's own
finding that a verbatim lift leaves them black until the first emotion
frame. The old app restored inside the bound. Slice 2 closes on results
38 with the gate met and the hunting's cause open; slice 3 (audio, with
the eyes and the decay window folded in) follows.

Announced, bounded at fifteen minutes, deaf and mute stated: the shell
with camera and motion, the brain with `hello`. Read from the rows and
the shell's journal: `identity_verified` true; the gaze round trip
(Part E.3); the hold holding through a 60 s person recording with the
head still (`34-c3` style, the asterisk gone); one `[LOOK:shelf]`
resolved by the brain into a `look_at` and the head turning to it (item
1 closed, from the rows and the pose frames); `pose` at 10 Hz and on
completion; the shell's cost by the /proc-delta method over 20 s
against 84.65 percent and 220.9 MB, with what it now does listed
beside the number; Ryan's judgement of tracking against the old app's
(the plan's gate: "tracking feels no worse than today"), which needs
him in frame and is asked for, not staged. Added 2026-09-14 06:39Z: `REACHYD_BRAIN_ID`
enforced this slice under Ryan's standing word for the Pi change,
announced: the seen-to-fail off the robot first (the shell against a
wrong id refuses and says which), then the key set in the robot's
`.env` through the deploy path with the way back, the old app
indifferent to it; the results record the id the robot now insists on
(the brain's `brain_id` at `GET /health`, minted at first start into
`state.brain_id`) and that gx10-2's brain would be refused by
construction. Window 3's check-list (added 2026-09-14 08:37Z, from C.5): the split
from the headers with sign violations counted on every row (intake
and dwell both non-negative, the count exactly zero, since one negative
dwell means the model is still wrong, which is the whole finding), and
dwell split by first delivery against repeat poll, because a repeat
poll of the same ETag legitimately spans several capture intervals and
pooling them reads polling as serving, window 2's error one level
down. Added 2026-09-14 09:59Z: the person-look observation that is task 35 H's
precondition (D.4), and D.3's second completion: a `LookVoice` produces
two completions, out and back, with a 360 ms still apex between them
that is the instant perception can trust a bearing, so the pose frames
are read for both and never coalesced. Added 2026-09-14 23:43Z from Ryan's question
on gaze rate against resolution: the rate lever is the JPEG branch's
frame-rate cap, not resolution (`RRROBOT_JPEG_FPS` default 8, the
repeat-poll probability 0.733 at 8 and 0.5 at 15, the scale nearly
free under DMABUF per `body-camera.md`). Corrected 2026-09-14 23:45Z: in window 3 the
shell is the app, so the lever is the shell's `BODY_CAMERA_JPEG_FPS`,
not the old app's key; perception's pull stays at `MAX_PULL_HZ` 8
(`Config.from_env` raises on a higher value, `ingest_head.py:208-210`,
and the ceiling's own comment makes raising it a code change with a
measurement behind it), which isolates the repeat-poll probability
(0.733 at 8 fps against 0.5 at 15) from the pull rate. Measured: the
encoder's sustained rate off the shell's own branch counters at 15
against window 2's 8.17 at 8; bytes per second as Content-Length times
the achieved rate; the link with a bench puller at 15 Hz, which is not
perception and not bound by the ceiling; perception's `fresh_hz` and
tick at its unchanged 8 Hz pull against the 15 fps source. Raising
`MAX_PULL_HZ` is a later code change with this window's numbers as its
justification, done deliberately afterwards if they support it. No
resolution change and nothing about identity in this window; if the
encoder cannot sustain 15 at 1080p, that number is what slice 4's
fast-and-slow split (gaze needs rate, identity needs resolution, two
branches only) is decided from. The BEFORE reading for the window is
the chain's silence under the old app (E.4's restart at 23:41:22Z, the
relay inert with polls 175, absent 175, pushed 0; perception's restart
at 23:42:03Z with ten stages; pose reads 481, absent 481; gaze
targets_no_pose 306, targets_built 0; the document absent), which is
what wired-and-waiting looks like and makes the after unambiguous. The old app restored at the
end unless Ryan says the shell stays; since it is deaf and mute it does
not stay in this slice.

## Out of scope

Audio (slice 3: the duplex voice socket, `playback`, `sfx` playing, the
barge-in and echo gates moved to the gateway, abort reasons and final
dispositions, the STT reconnect backoff, direction of arrival); the app
starting on boot (Pi-side item 12, Ryan's); the unauthenticated daemon
API (item 15, slice 3 or its own item); the H.264 branch (the MJPEG
route is what slice 2 ships; the stream to the GX10 over RTP is a later
measurement against the wedge row); the base.

## Rules

Everything in CLAUDE.md and tasks 31 to 37's rules. Every two-sided
check in this phase follows Part B's pattern (added 2026-09-14 06:39Z): the brain's
actual socket bytes fed to the actual shell, the paired seen-to-fail
against the other side as it was before the change, nothing retyped in
either direction; a check that types one side's frames by hand (the
hello in `tests/body/test_shell_link.py`) is the weaker form and is
named as such. Every Pi step
announced with the way back written first; the self-heal disarmed
around every switch and re-armed after, both from the rows; each window
bounded and ended with the old app running and a person seen again;
nothing moves on the robot before the motion tests pass in the body
package; the brain restarted once for Part B on a clean tree with
`make units-install` named; a step that depends on a permission says
what to do if it is refused; no file over 5 MB under `bench/38/`;
results `docs/results/38-thin-body-app-slice-2.md`. No enrolment of
anyone but Ryan; no behaviour rule. A trap is made impossible, not
named (D.1); a citation is spot-checked before it ships (D); "already
present in apps_venv" is never a reason to declare a dependency.

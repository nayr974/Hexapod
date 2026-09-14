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
   third (the codec wedge, results 34; section 9's row). The device
   reopen takes about 29 s after a switch (results 37 C.9); the shell
   answers 503 until the first frame, as slice 1 did.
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

## Part D: the neck in the shell

1. The motion integrator, force bus, channels, voices and emotion specs
   lifted as code into the body package with their tests, run in the
   body package before anything moves; the real-time priority split
   kept; what changed to make them import (paths, config prefix) listed.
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
   makes it safe.
5. The Coral tracker behind a flag, off by default, its interface from
   Part A; a test that the flag arms the selector and that off means the
   sidecar process does not exist (results 37 C.1: it is the dearer
   half of the old app).
6. `emotion` and `sfx` consumed as frames (the emotion specs from Part
   A; `sfx` plays nothing in this slice, since audio is slice 3's, and
   says so in a status counter rather than silently).
7. The idle glances and explore buckets as today until Phase 6's
   spatial model; `rest` as today.

## Part E: perception sends gaze and reads pose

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

## Part F: window 2, sighted and moving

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
him in frame and is asked for, not staged. The old app restored at the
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

Everything in CLAUDE.md and tasks 31 to 37's rules. Every Pi step
announced with the way back written first; the self-heal disarmed
around every switch and re-armed after, both from the rows; each window
bounded and ended with the old app running and a person seen again;
nothing moves on the robot before the motion tests pass in the body
package; the brain restarted once for Part B on a clean tree with
`make units-install` named; a step that depends on a permission says
what to do if it is refused; no file over 5 MB under `bench/38/`;
results `docs/results/38-thin-body-app-slice-2.md`. No enrolment of
anyone but Ryan; no behaviour rule.

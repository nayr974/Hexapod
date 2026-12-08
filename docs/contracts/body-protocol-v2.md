# Contract: body protocol v2 (brain to Reachy CM4, the `/robot` WebSocket)

Frozen 2026-09-14 for Phase 5, task 37 Part A. Schema:
`body-protocol-v2.schema.json`. Conformance test:
`tests/contract/test_body_protocol_v2.py`.

v2 is built from three sources and nothing else:

* `docs/contracts/body-protocol-v1.md`, the extraction from RRRobot
  `fae7481`, which is still the wire the deployed app speaks and the way
  back from every Phase 5 slice;
* `REWRITE-PLAN.md` section 5.1's "Version 2, for the thin body app, moves
  decisions to the brain", and section 6.6's keep/re-derive/drop list;
* `docs/contracts/proposals/gaze-frame-v2.md`, now frozen into sections 4.10
  and 3.5.

Where v1 cited a line in RRRobot, v2 keeps that citation, because the old app
is what the new one is measured against. Where v2 differs from v1 it says so
in the frame's own row, and section 8 lists every difference in one place.

**What v2 is for, in one sentence.** The Pi becomes a thin endpoint: it keeps
what has to touch hardware and reports what only it can measure, and every
decision it makes today — VAD, endpointing, hallucination filtering,
wake-name matching, barge-in arbitration, face detection for gaze, tag
parsing, and when to play a filler sound — moves to the GX10 (6.6). The frames
below are exactly that move, made explicit.

**Scope note.** This document freezes the *wire*. It does not say when the
body app is written (task 37 Part B, slices 2 to 4), and two frames are
deliberately under-specified so a later slice can decide: `look_at`'s `kind`
(section 4.11) and `sfx`'s bank names (section 4.12).

## CHANGE-LOG

The freeze forbids a SILENT change, not an additive field that arrives with
its test and its reason. Every entry here is optional on the wire, absent
from frames that predate it, and lands in one change with its prose, its
schema, its conformance test in both directions, and this line.

* **2026-11-28 — `first_in_room_ms` on `playback` (3.8) and `speaker_report`
  (3.11) (brief 662b, body 0.8.31).** Optional, a number or null: milliseconds
  from the DAC time of the reply's first speech sample to the microphone's
  first capture block 10 dB above its level in the 200 ms before it, on
  PortAudio's stream clock (input ADC time against output DAC time), 32 ms
  quantised. Null until resolved and whenever no rise is seen -- the capture
  is the array's firmware echo-cancelled signal, so null is an answer, never
  a zero. Levels only; no audio is kept or moved. An older body sends neither
  and the brain writes no `first_in_room` mark. Same release: at a reply's
  drain an anchored `emotion` at or before the reply's length fires instead
  of being dropped (4.12's `anchor_samples`, unchanged on the wire).
* **2026-11-26 — `status` carries what only the Pi's `/status` showed (brief
  655, body 0.8.30).** Six optional objects (3.10): `motor_detail` (each
  motor's hardware error flags as the daemon's log stream gives them; no
  temperature, which the daemon does not expose), `touch_detail`,
  `emotion_detail`, `eyes_detail`, `tone_detail`, and inside `motion_detail`
  `head_follow`, `send_limiter` and `body_follow`. Each is absent, never
  empty, when the body has nothing to read it from, and an older body sends
  none, which the brain reads as "no source". Same 5 s rate; no change key.

* **2026-12-07 — the `antennas` frame (brief 894, body 0.8.34).** Brain to
  body, `{"type": "antennas", "ts", "present"}`, `present` a boolean: the
  console knob `body.antennas_present` (default false). Sent on a knob write
  and as converge step 7 on every v2 connect. False: the body sends no antenna
  target (`set_target(antennas=None)`) and releases no antenna motor; the head
  is unchanged. Additive: an older body ignores it (invariant 12).

* **2026-11-17 — the `sfx_levels` frame and `status.sfx_levels` (brief 536,
  body 0.8.20).** The third additive FRAME since the freeze (4.16):
  `{"type": "sfx_levels", "ts", "beep", "chirp", "thinking"}`, each a number
  0 to 4, the console knobs `robot.beep_volume`, `robot.chirp_volume` and
  `robot.thinking_volume` on the wire. Why (decision 199, Ryan: "I'd like to
  lower the beeps relative to the volume of other sound"): the body's
  per-family balance (`SfxBanks.set_scales`, clamped 0-4) had no caller, and
  4.14 carries a level, not a balance. A NEW frame rather than a widened
  `volume`: the balance and the level have different owners, bounds and
  types, and a widened `volume` would make every level change resend the
  balance. Absolute state: sent whole on any change, re-pushed at every v2
  connect after `volume` (2.1 step 6). And `status` (3.10) gains the optional
  `sfx_levels` object, the scales the body HOLDS, so the console shows what is
  true and not what was sent; it is absent from a body with no audio and from
  one that predates it, which the brain reads as "not applied". An older body
  ignores the frame (invariant 12).

* **2026-11-05 — the `conversation` frame (task 363, body 0.8.14).** The
  second additive FRAME since the freeze (4.15): `{"type": "conversation",
  "ts", "conversation": true | false | null}`, the `gaze.conversation` value
  with no gaze. The brain's gaze relay sends it on any poll that put no
  stamped gaze frame on a robot queue -- a refused document (absent,
  unreadable, malformed, stale) or one with nothing new -- on the flag's edge
  within one poll and as a heartbeat (`BRAIN_GAZE_FLAG_HEARTBEAT_S`, 1.0 s),
  and never to a body that is not connected. Why: at 361's publish a resting
  robot's document sat 450 ms old against a 400 ms horizon, nothing was
  pushed for 4831 s, and the body read its mode as unknown. Not a target-less
  `gaze`, because `target: null` is the release (4.10.2) and a gaze with
  neither `target` nor `hold` fails the `oneOf`. An older body ignores it
  (invariant 12).

* **2026-10-31 — `gaze` gains `conversation` (task 356, body 0.8.12).**
  Optional, on any of 4.10's three shapes, `true | false | null`. The brain's
  gaze relay stamps it on every frame it pushes from the addressing gate:
  `true` OPEN or OPENING, `false` CLOSED, `null` when the gate is not
  enforcing. The body's listening cue lights the overheard shade (paler,
  slightly dimmer) only on a `false` younger than 10 s; absent, `null`,
  stale, a non-boolean, a reconnect or a `hello` all read UNKNOWN, which
  lights `curious` as before. An older body ignores the field (2.2).

* **2026-11-07 — `speaker_report` gains `refused`.** Brief 388, body 0.8.17.
  A reply whose first `assistant_delta` arrives while another reply is still
  speaking is HELD by the body and asked for (one driven `tts`) when the first
  ends or is cancelled; one that is superseded, barged, aborted, reset or
  orphaned by a reconnect while held is reported once as `end_reason:
  refused` with every count 0 and `refused_why` (`replaced`, `aborted`,
  `barge`, `session_reset`, `brain_reconnected`). Additive: an older brain
  parses the row with a null label, and an older body never sends it.

* **2026-09-24 — `speaker_report` gains `cancelled` and the underrun split.**
  Task 83 Part B, body 0.8.4. Two additive changes in one commit with their
  tests and both sides of the wire.

  `end_reason` takes a third member, **`cancelled`**. Until 0.8.4 the record
  was emitted only from the drain branch after the run had ended, so a reply
  cut off by a barge produced **no row at all** — 0 of 121 barges in the store
  had one, which is why "how much audio does a barge throw away" could not be
  answered from the record and had to be reconstructed from lifetime counters
  (task 83 Part A). On a `cancelled` row `cleared_samples` is the audio
  discarded and **`behind_ms` is not a drain measurement**, which is why it is
  a third value and not a flag beside `drained`.

  `underruns_speech` and `underruns_filler` **decompose** `underruns`, which is
  still carried whole. The total alone cannot answer "did the speaker starve on
  THIS reply", because an ambient-filler stop inside the reply's window counts
  in it — measured at about one every three minutes while the robot was idle,
  on the very first night the underrun instrument existed.

  **Both are optional and a 0.8.3 body sends neither.** The brain reads a
  missing pair as 0, which is correct only because `underruns` is still there
  beside them: the pair is a decomposition, never the total.

* **2026-09-24 — `speaker_report` added (section 3.11).** Task 80, body 0.8.3.
  The eleventh body-to-brain frame, and the first frame added since the freeze
  rather than a field. ONE record per reply at the instant the device finishes
  playing it, keyed by `run_id`, carrying the receive buffer's depth, the
  underruns, the dropped samples and how far behind the stream the speaker was
  — all as **deltas over that reply**.

  **The gap it closes.** On 2026-09-23 the question "did the Pi underrun during
  Ryan's replies" could not be answered for a single past reply. The only
  instrument was `SpeakerBuffer.detail()`'s cumulative counters on `/status`:
  650 underruns over ~119.6 h, about 5.4 an hour, with no run id and no
  timestamp on any of them, and no log line at the increment at all. A journal
  search found one false positive, and its absence proved nothing.

  **It is additive and the rollback depends on that.** body 0.8.2 is the way
  back and never sends it; a brain that receives none must behave exactly as it
  did, and a conformance test asserts that rather than the prose promising it.
  A 0.8.3 body against an older brain is safe by invariant 12 — the frame falls
  through the dispatcher and nothing breaks.

* **2026-09-18 — `emotion.anchor_samples` added (optional, section 4.12), and
  `playback.first_speech_sample`, `buffered_samples_at_start` and `device_rate`
  (optional, section 3.8).** Task 44. Ryan,
  2026-09-18: *"it's critical that the emotions play at the exact point in the
  audio where the tags appear, no matter what other pipeline mechanics are
  causing dynamic latency"* — and, separately, *"I also am seeing the emotion
  animations play several seconds before audio is even first heard at all."*

  **This RESTORES behaviour the rewrite dropped; it is not new.** The deployed
  app made `[EMOTION:x]` a positioned mark and fired it when *playback* reached
  its character offset — `RRRobot/robot/src/rrrobot/audio_subprocess.py:669-713`,
  with `:557-565` rejecting split-and-resynthesize in favour of exactly this
  offset timing — and `:911` driving it per drained chunk. The v2 emotion tap
  (`brain/src/brain/body/emotion.py`, wired `brain/src/brain/app.py:1506`) fires
  on the reply TEXT, which reaches the brain seconds before the sound reaches
  the room. `docs/rules/body-audio.md` section 22 writes the rule down, because
  an unwritten rule cannot be violated, only forgotten.

  `anchor_samples` is **samples of this `run_id`'s audio stream from
  `audio.start`** — the identical axis `playback.samples_played` reports (3.8),
  which is why no new axis, rate or clock is introduced. **Null or absent means
  apply immediately**, which is today's behaviour, so an old brain and a new
  shell interoperate in both directions; `$defs/emotion` has
  `"additionalProperties": true` (verified in the schema on this date) and the
  body passes the dict through, so an old body ignores it harmlessly. A tag at
  offset 0 fires at the first audible sample, so the early-emote symptom ends
  by construction rather than by tuning a delay.

  **The brain computes it exactly at a clause boundary and approximately
  within one.** `VoiceSession._pcm_bytes // 2` at a clause's first PCM IS that
  clause's offset from the reply's one `audio.start`, pause silence included; a
  tag standing between two words of a clause is placed by characters
  (`base + round(clause_samples × chars_before / chars_total)`) and emitted at
  clause end, because that is when the clause's sample count is final. **That
  interpolation is the one inexact part of the change and is named as such in
  the code** (`gateway_voice/session.py:_resolve_anchors_in_clause`).

  **`playback.first_speech_sample`, `buffered_samples_at_start` and
  `device_rate` ride with it** because the result cannot otherwise be seen:
  `docs/results/44-speech-latency.md` — *"turn end → first audible speech has
  no stamp anywhere"*, and the `playback` frame was read by the brain for the
  barge gate and the echo check while **no ledger row was written.** The brain
  now writes one (`turn_marks.heard`, with a `first_heard` mark so the existing
  chain carries `eos_to_first_heard_ms` and `first_audio_to_first_heard_ms` —
  the segment downstream of `send_bytes` that nobody could measure). The three
  new fields are on the **device's** rate and `samples_played` is on the
  gateway's; the contract says so in 3.8 because reading one against the other
  is wrong by 1.5× and silent. With none of them present the brain dates the
  first sample from the first frame reporting a position past zero and labels
  the reading `brain_arrival` rather than `body_stamp`, so the two halves of
  this change deploy independently in either order.

* **2026-09-17 20:31Z — a note, not a change: an Inner Voice run's ordinary frames
  reach no robot client** because none registers on the IV session; the
  reliance is written beside the web-only row in section 8's table with
  its read (results 40 Part F). No wire change.
* **2026-09-15 — the `volume` frame added (section 4.14, new outbound frame).**
  Task 39 Part D.9, and it is an addition of a FRAME rather than a field, which
  this log has not carried before — so the reason is given in full. Ryan,
  2026-09-15: *"the console doesn't change the volume of the robot."* He is
  right, and there has never been a path for it to. `POST /api/robot/volume`
  validated a level and stored it (`docs/contracts/console-api.md`, "Differences
  recorded by task 13 Part A", item 1: "sends no frame"); v1 declared no volume
  frame and v2, frozen from v1, kept it that way; and all three level controls
  the robot actually has are dead ends (`docs/rules/body-audio.md`): the old
  app's volume scales are read at MODULE IMPORT so changing one needs a
  subprocess restart, the USB card's ALSA mixer is decorative, and the daemon's
  PipeWire volume acts on an empty graph. The only control that can work is a
  software gain on the body's own playback path, and a gain needs a frame to
  carry its level. **It is absolute state** — re-pushed on every connect after
  `rest` (2.1, invariant 10), so a body that reboots comes back at the level the
  console shows rather than at full scale. **The body applies it in the output
  callback**, not at the write: the speaker buffers up to three seconds
  (`SPEAKER_HIGH_WATER_S`), so a gain at the write would leave three seconds of
  audio playing at the old level — the console's broken feel again, just
  shorter. **It changes sample values and no sample count**, which is why
  section 3.8's numbers are unaffected and why that is asserted rather than
  noted: `played_clause_prefix` estimates the heard text from a sample count and
  a clock, so a future "fade" implemented by dropping or padding samples would
  make the heard-text path lie to the brain about what Ryan actually heard, and
  the orthogonality test is what fails instead.

* **2026-09-15 — `playback.position_source` added (optional, section 3.8).**
  Task 39 Part E. The body has three ways to answer "where is the device"
  and Part D made it publish which one answered
  (`body/shell/audio.py:DevicePosition`): `device` (the DAC time,
  `outputBufferDacTime` — the real answer), `latency` (the stream's own
  reported latency subtracted from what has been handed over — a real device
  number), `buffer` (the DEPLOYED APP'S app-buffer depth, which runs about
  256 ms AHEAD of the sound), and `unread` (nobody has computed a position
  yet). Until this entry that answer was on the body's own local status
  surface only, and the two consumers of the position — the gateway's
  playback-position echo check and its barge-in gate (section 3.8's own
  rationale, "Slice 3 moves the Pi's six gates to the gateway as rules with a
  playback-position echo check") — are on the OTHER box, so they could not
  read it. A gate threshold tuned against a `buffer` number is tuned against a
  quarter-second of sound nobody has heard, and the symptoms are silent
  judgement errors: the echo check suppresses words the user has not heard
  yet, and the barge-in gate treats the robot's own tail as finished. So the
  source travels with the position. **Absent is read as `unread`, never as
  `device`** (`brain/gateway_voice/playback.py`), and only `device` and
  `latency` are compared against a threshold at all — with anything else the
  rule falls back to the vote that needs no position, and the gate row carries
  `barge_position_source` so the degradation is readable rather than inferred.

* **2026-09-14 — `status.camera_detail` added (optional, section 3.10).**
  Task 38 Part C.4, Pi-side item 11. The body gained a camera health surface
  — a GStreamer bus watch, a fault counter and a stall watchdog — and
  `status.camera`, a three-valued enum, can say *that* the camera is in
  fault but not how many times or why. The Pi has never had any of this: no
  bus watch, no fault counter, no health flag, no watchdog
  (`docs/rules/body-camera.md` section 6 and "Not found"), and the old app's
  one instrument, a 10 s throughput log line, sits after the blocking
  `pull-sample`, "so the one counter that would say `0.0 Hz` can never
  print" — which is why both codec wedges were found from the kernel log
  rather than from the app. `camera` keeps its meaning exactly and stays the
  health flag; `camera_detail` carries the count and the words, and is
  **absent entirely** on a body with no camera, because a zero fault count
  would read as "looked, found nothing wrong".

* **2026-09-14 — the reachable `gaze` rate recorded beside 4.10's "10 to 15
  Hz" (PROSE ONLY; no schema change, no new field, nothing on the wire).**
  Task 38 Parts E.1 and E.4. The producer exists now and the rate it can
  actually reach is **about 5.5 Hz fresh** (`fresh_hz 5.531`, results 38 C.3
  second window), because `PERCEPTION_PULL_HZ` is capped at `MAX_PULL_HZ = 8.0`
  by results 15 E.2 and the fresh-frame rate saturates near 6.8 fps whatever is
  asked for. The frozen range is left exactly as it is: it is a tolerance, not
  a requirement, and 4.10's own next sentence says why. What is recorded beside
  it is that the deviation is **deliberate and must not be "fixed" with a
  timer**: emitting on a 12 Hz timer would repeat the last measurement under a
  fresh `ts`, which reaches the number and corrupts the quantity — `ts -
  frame_ts` is perception's latency (4.10.4), it would grow with the repeat
  rate and read as perception getting slower, and task 38 E.3's round trip is
  measured from that same `ts`. The rule this pins: **one frame per new
  measurement, plus the edges**; the number to change if the camera path ever
  gets faster is `PERCEPTION_PULL_HZ`, and it changes with a measurement.

* **2026-10-06 — `status.motion_detail.head_speed` added (optional, section
  3.10).** Task 145, out of the 2026-10-06 head-motion incident (results
  144). The robot's head made large fast movements at random; Ryan asked
  **"why would the head movement and speed not be throttled?"** and the
  answer was that **every limiter in the head path lived in the asker**. The
  brain's `gaze_policy.slew()` is the system's only angular-velocity bound,
  it computes from the slew's own internal idea of where the head is, and a
  policy entry teleported that idea to the last face bearing — so the slew
  was not bypassed, it was lied to about its origin, and the teleport itself
  went on the wire undamped: **91.2 deg/s measured against a declared 35.0**.
  Nothing downstream caught it, because the body's only velocity bound is the
  per-channel `rate_limit` (8.0 rad/s = 458 deg/s on head.yaw) and on a step
  target the speed is the SPRING's: a critically damped step peaks at
  `A·ω/e` with ω ≈ 7.4 rad/s, so 458 deg/s is first reached at ~167° of
  amplitude while the body's own soft clamp is ±91.67° and the largest move
  ever measured was 92°. The body now carries a **head-speed budget**, a
  distinct bound beside `rate_limit` applied at the one place in the body
  package that assigns a channel's velocity — which is what makes
  "regardless of writer" true rather than hoped for. `head_speed` is what
  that budget refused: the cap in force, the headroom it was derived with,
  the counts, and the last refusal's words. **Absent entirely** on a body
  with no budget, for `camera_detail`'s reason. **Magnitudes and reasons
  only, and that is a privacy rule:** a person's bearing is their position,
  `gaze_policy.describe()` already refuses one in its own row because "a
  second copy in the ledger is a second place to wipe", and no commanded
  goal, channel position, target or origin appears in this object. `motion`
  keeps its meaning exactly and a bound cap is **not** a fault — a budget
  that is refusing is a budget that is working, and `fault` would make it
  indistinguishable from a dead tick.

* **2026-09-14 — `status.motion_detail` added (optional, section 3.10).**
  Task 38 Part D.1. The body gained the motion system — the integrator, the
  force bus, the channels, the voices and the emotion specs, lifted from the
  Pi's app — and with it the failure `docs/rules/body-motion.md` 19.6 names
  as the motion side of window 1: every `set_target` can be failing while
  every surface says the robot is fine, because the app's one counter is
  incremented **before** the send, the dedup state is updated as though the
  pose landed, and the exception is swallowed at debug level and never
  retried. `motion` keeps its meaning exactly and stays the health flag;
  `motion_detail` carries what a three-valued enum cannot say, and its
  load-bearing half is a **pair**: sends attempted against sends
  acknowledged, so a healthy send rate over a robot that does not move is
  visible without ssh. **Absent entirely** on a body with no motion system,
  for `camera_detail`'s reason: a zero fault count would read as "looked,
  found nothing wrong".

---

## 1. Purpose and endpoint

The socket carries one conversation session plus the body's continuous
telemetry between the brain (server) and the body (client). Direction of
travel versus v1: the body sends **more** (pose, touch, IMU, playback,
sensors, status), the brain sends **more decisions** (gaze, look_at, sfx,
emotion, base_state) and **fewer frames the body never read** (section 8).

| item | value | source |
|---|---|---|
| Path | `/robot` | v1 section 1, unchanged; `brain/body/server.py` `build_app` |
| Wire format | one JSON object per WebSocket text message, both directions; frame type in the `type` field | v1 section 1, unchanged |
| Session selector | query `?session=<id>`, default `"reachy"` | v1 section 1, unchanged; `brain/body/server.py` `DEFAULT_SESSION_ID` |
| Auth | **unchanged from v1 and from task 10 Part B**: `Authorization: Bearer <t>` (the carrier the Pi uses) or `?token=<t>`, compared with `hmac.compare_digest`; with no token configured every connection is accepted | `brain/body/server.py` `_authorized` |
| Unauthorized | accept the socket, then close `4401`, send no frame | v1 section 1, unchanged |
| Brain identity | **new in v2**: the first frame on every connection is `hello`, and the body verifies `brain_id` before it sends anything (section 2.0) | this document; REWRITE-PLAN 5.1 |
| How the body finds the brain | one documented env file, one prefix (6.6, "Config collapses to one prefix and one documented env file") | 6.6 |

The token is **not** changed by v2 and is not re-negotiated. Section 7 says so
again, because it is the kind of thing a reader assumes moved.

Other surfaces still share the hub and therefore still cause frames here: the
console's writes (`POST /api/robot/{action}`, `PUT /api/knobs/{name}`,
`POST /api/session/reset`) and any autonomous turn. **The body still receives
frames for runs it did not start** (invariant 11, unchanged).

---

## 2. Connection lifecycle

### 2.0 `hello`, and the identity the body verifies

**New in v2.** Before the converge push, before anything, the brain sends
exactly one `hello`:

```json
{"type": "hello", "ts": "2026-09-14T03:12:00.004Z", "protocol": "body/2",
 "brain_id": "hexapod-gx10-1", "instance_id": "b41f0c2e9a77",
 "session_id": "reachy"}
```

The body checks `protocol == "body/2"` and `brain_id` against the one value
its env file names. On a mismatch it closes the socket, sends no frame, logs
the identity it was offered beside the one it expected, and backs off as if
the connection had failed. **It does not degrade and it does not carry on.**

**Why this frame exists, and it is not a hypothetical.** On 2026-09-06 at
07:26Z a rollback restored one line of the robot's `.env`,
`REACHYD_URL=ws://10.0.0.6:18792/robot`, and 10.0.0.6 was up and serving
`/robot`. `docs/results/09-voice-gateway-and-robot-deploy.md`, "Findings",
item 15, in its own words:

> **A stale `.env` silently re-homes the robot to another brain, and one was
> listening.** […] the Pi opened the body socket to it 7 s after launch and
> logged `BrainTransport connected` / `Brain (reachyd) connected`, so for ~90 s
> the robot's body belonged to a *different* brain on this LAN — accepted
> **with no credential asked for on either end**, because `/robot` has no
> token (finding 4). The `.env` is the only thing deciding which brain owns
> this robot and there is no identity check on either side.
> `bench/09/partD/05-rollback.txt` §5f.

Task 10 Part B answered the first half of that sentence — `/robot` now
requires a token. It does not answer the second half. A token proves the
*body* may connect; it proves nothing about *which brain answered*, and the
90-second incident is exactly the case where the address changed and the
credential did not have to. `brain_id` is that missing half, and it is
deliberately **not** a hostname or an address, because the address is the one
thing the incident changed.

`instance_id` changes on every brain restart. It is how the body learns that
its per-run state — cumulative delta buffers, a pending ack, a held gaze —
belongs to a process that is gone, without inferring it from a socket close
(the mirror hazard: a reconnect is not proof the peer restarted, and a
restart is not always visible as one).

### 2.1 Converge push

After `hello`, and before the pump starts, in this order:

1. `mood` (only if enabled and the stored mood is younger than 35 minutes)
2. `mute` (always)
3. `beeps` (always)
4. `rest` (if there is rest state)
5. `volume` (always, v2 connections only — added 2026-09-15, see the CHANGE-LOG)
6. `sfx_levels` (always, v2 connections only — added by brief 536, see the
   CHANGE-LOG): the three filler-sound scales from `state.sfx_levels`, a
   missing or unreadable family as 1.0
7. `antennas` (always, v2 connections only — added by brief 894, see the
   CHANGE-LOG): `state.antennas_present`, false when never written

Steps 1 to 4 are unchanged from v1 2.1. `mute`, `beeps`, `rest` and now
`volume` are **absolute state**, re-pushed on every connect precisely so a body
that rebooted and a brain that restarted converge in both directions
(invariant 10).

`volume` is the one step of the five that a **v1** connection does not get, and
the rule is mechanical rather than a judgement: a connection with no `hello` is
a v1 connection (2.0), v1's push is exactly `mood, mute, beeps, rest`, and
`tests/contract/test_body_protocol_v1.py` asserts that push on the deployed app's
behalf. A v1 body would ignore the frame under invariant 12 anyway; not sending
it is what keeps the way back byte-identical.

**What is NOT converge state in v2, and why it matters:** `gaze` — including
a standing `hold` — is a *command with a deadline*, not state. The brain does
not replay a hold on reconnect and the body does not restore one. A hold that
outlived its socket expires on its own TTL (invariant 17). The rule exists
because the failure mode of the other choice is a head pinned on a pose for
ever after a LAN flap, which is the one thing a hold must never do.

### 2.2 Receive loop

Dispatch on `type`. Unknown `type` values fall through with no effect and no
reply. Every field is read with `.get`, so extra fields are ignored and
missing fields take the per-frame default. Unchanged from v1 2.2, and it is
what lets v2 add fields to v1 frames without a break.

### 2.3 Disconnect

Unregister the client, cancel the pump, join it. Frames broadcast while no
robot client is registered are not queued anywhere; there is no replay. A
reconnecting body gets `hello` and the section 2.1 converge push and nothing
else. A run that was streaming when the socket dropped continues on the brain,
so a reconnected body may never see that run's end — unchanged from v1 2.3,
and invariant 13 still carries the exception.

The close code is readable from the brain's own log (`brain/body/server.py`,
task 36 A.3): on a `systemctl stop`, uvicorn writes a real CLOSE frame with
code 1012 and queues the matching ASGI message beside it.

### 2.4 Reconnect (body)

**v2 changes the numbers.** The body reconnects with exponential backoff from
**250 ms to a 5 s cap** (task 37 Part B.2), where v1's Pi used 1 s doubling to
30 s (`brain_bridge.py:52-53,209-245`). Nothing is resent after reconnect.

The body **comes up with no brain and stays up**. This is the one measured
fault 6.6 names by name: the current Pi app exits two minutes after start if
the voice gateway is unreachable, "because its audio subprocess must complete
the realtime handshake before the app's own debug API and camera path even
bind; the whole robot goes dark when the brain host is down." The thin body
app does not inherit that ordering; it serves its local functions and reports
`brain_reachable: false` on its own surface, reconnecting.

One hazard is recorded rather than fixed here: `/robot` accepts the socket and
*then* closes it 4401, so a body with the wrong token sees a successful
handshake and its backoff resets — it reconnects once a second for ever
(`bench/10/partB/00-token-carriers.md` section 4b). v2 keeps the refusal shape
(section 7) and answers the hazard on the body's side instead: **a close within
`AUTH_FAIL_WINDOW_MS` of the handshake, or a close with code 4401, does not
reset the backoff.** That is a body-side rule, it is testable on the body side
alone, and it is listed in section 9's consumer tests.

### 2.5 Keepalive

Still a library default and still not a contract. See ambiguity 5 (section
6.5) for what that means in v2 and what would have to change to make it one.

### 2.6 Backpressure

Unchanged from v1 2.6 for the conversation frames: one bounded queue per
client (256), fire-and-forget broadcast, a full robot queue drops the frame,
latches once per run and aborts the active run with reason `"robot-overflow"`;
a `run_state` is the exception and evicts older frames so the terminal always
lands.

**v2 adds one rule, and it is the reason the gaze frame is safe at 15 Hz.**
`gaze`, `pose`, `playback` and `sensors` are **lossy by declaration**: they are
never `guaranteed`, they never latch the overflow flag, and they never abort a
run. A dropped `gaze` is a frame that did not arrive, which the protocol
already says is not an event ("Nothing in the body ever waits on this frame:
no frame, no change"). Without this rule a 15 Hz feed behind a 256-frame queue
would turn a 17-second stall into an aborted conversation, which is the
opposite of what gaze is for.

---

## 3. Frames, body to brain

Eleven frames. `type` is required for dispatch; every other field is optional
with the default shown; unknown fields are ignored. Ten of them are the
freeze's; `speaker_report` is the eleventh and was added 2026-09-24 (3.11,
CHANGE-LOG).

### 3.1 `chat.send`

Unchanged from v1 3.1, plus the section 5 `ts`. Fields: `text`, `speaker`,
`speaker_epoch`, `client_msg_id`, `system_context`, `supersedes_run_id`.
`system_context` is still **carried** and the brain still merges it into the
leading system message (`brain/context/assembly.py`); the field on the wire is
unchanged, so the old app needs no edit.

The three voice gates, the four admissions (`run_now`, `preempt`, `queued`,
`coalesced`) and the reply frame sequence are unchanged.

### 3.2 `chat.abort`

| field | type | required | meaning |
|---|---|---|---|
| `type` | `"chat.abort"` | yes | |
| `ts` | ISO-8601 ms UTC | yes (v2) | |
| `run_id` | string or null | no | missing or null falls back to the session's active run |
| `reason` | `abort_reason` | **yes (v2 change)** | why, from the closed set below |

**v2's one change to this frame is that `reason` is required and closed.**
The vocabulary, and the call site in the deployed app that each one names:

| `reason` | what happened | the call site it comes from |
|---|---|---|
| `barge_in` | the user spoke over audible playback | `audio_coordinator.py:1570`, `Route.SUPERSEDE` with `reply_was_audible` true |
| `superseded` | a new final replaced a reply that had not become audible | `audio_coordinator.py:1570`, `Route.SUPERSEDE` with `reply_was_audible` false |
| `superseded_merge` | same speaker continuing one utterance; the half-reply stub is not persisted | `audio_coordinator.py:1539`, `Route.MERGE`; spelled `superseded-merge` on the v1 wire |
| `stale_ack` | a late ack arrived for a turn the body had already superseded | `audio_coordinator.py:1722-1731` |
| `shutdown` | the body is going down and will not hear the reply | new in v2; the body has no such call site today |

**Why this is closed, and why it is the body's field and not the brain's.**
`brain/turn/why.py` exists because `RunEngine.abort`'s reason "reaches
nothing at all on 136" of the rows that wanted a cause. Its `WHY_BODY_ABORT`
is, verbatim, "The body sent `chat.abort` and did not say which of its reasons
it was", and its docstring names the fix: "the fix is the Pi sending a
reason." That is this row. Each member above maps to a `WHY_*` through
`why._REASON_WHY`, so a v2 body never lands on `WHY_BODY_ABORT` and the
count of those rows becomes a count of v1 bodies.

`run_state.reason`, the other direction, is **not** closed and must not be:
it carries the engine's own causes and, on `error`, the provider error text.
A reason string is a closed set on one side and free text on the other, and
only the closed side can be trusted to mean what it says (`why.is_body_barge`).

**Compatibility.** A v1 body sends `superseded-merge` or nothing at all. The
brain accepts both for as long as the old app is the way back (task 37's
rules), maps `superseded-merge` to `superseded_merge`, and keeps
`WHY_BODY_ABORT` for the bare case. Ambiguity 3 is unchanged: an abort naming
a *queued* run is still a silent no-op (section 6.3).

### 3.3 `chat.overheard`

Unchanged from v1 3.3, plus `ts`.

### 3.4 `chat.bind`

Unchanged from v1 3.4 in shape, with **one v2 change: `speaker_epoch` is
required.**

v1 made it optional because the deployed Pi does not send it, and the brain
resolves it from the newest `turns` row carrying the tag — "a vote with no
epoch and no such turn is ignored and nothing is written". v2 requires it
because the binding is keyed on the pair `<speaker_epoch>:<speaker_N>`, the
diarizer's ids are positional and session-local, the brain rotates its STT
socket every 30 minutes, and so **the tag alone names a different person
within the hour** (task 34 Part C; `docs/contracts/store.md`,
`speaker_bindings`). A v2 body is new code and has the epoch in hand; making
it required moves a silent-ignore into a schema failure the producer test
catches.

The brain's *resolution* path stays, because the v1 body is the way back.
`speaker_relabel` is no longer a robot frame (section 8), so the epoch is the
store's key and the wire carries it in one direction only.

### 3.5 `pose`

The proposal's `head_pose`, renamed: REWRITE-PLAN 5.1 and the task 37 brief
both call this frame `pose` and the brief is authoritative (section 8 note 2).

```json
{"type": "pose", "ts": "2026-09-11T23:20:14.500Z",
 "yaw_deg": -8.0, "pitch_deg": 2.5, "moving": true}
```

| field | type | meaning |
|---|---|---|
| `yaw_deg` | number | head frame, positive left: the pose SENT |
| `pitch_deg` | number | head frame, positive up: the pose SENT |
| `moving` | boolean | true while a commanded move is in flight |
| `measured` | object or null | brief 639 (body 0.8.27): the pose the head IS in |

**`measured`** is `{"yaw_deg", "pitch_deg", "ts", "age_ms"}`: the daemon's
forward kinematics of the joints (`get_current_head_pose()`, published by its
50 Hz control loop), read when the frame is built; `ts` is the read on the
body's clock and `age_ms` how old the reading already was then (half a control
period, `pose_out.MEASURED_LAG_MS`), a duration the brain subtracts from its
own receive time. Null when the body cannot read its head; absent from a body
before 0.8.27. The brain refuses a malformed one at `v2.parse_measured` (null,
counted as `measured_refused`; the sent pose on the frame still lands) and
writes the four as `measured_*` on `state.body_pose`. Perception builds a
face's direction from it, interpolated to the camera frame's instant, and falls
back to the sent pose, marked, only when no measurement is fresh: built from
the sent pose with a head that does not follow, the gaze target winds to the
limits (incident 2026-11-25).

**When:** at 10 Hz, and on every commanded move's completion. The second half
matters more than the rate: a pose sampled at 10 Hz can miss the end of a
120 ms move entirely, and the end of a move is the moment perception's
compensation needs.

**Who reads it, and what is wrong without it.** Perception, for the bearing of
every entity and for "absent across two viewpoints". Until this frame exists
perception takes the head as fixed — `perception/track.py:409-412` says so in
as many words: "There is no gaze frame in `body-protocol-v1.md` […] There is
no pose to compensate with." Phase 5 owes perception this (the Pi-side list's
item 7).

### 3.6 `touch`

```json
{"type": "touch", "ts": "…", "sensor": "head", "touched": true, "held_ms": null}
```

Edge-triggered: one frame per transition, not a poll. `sensor` is one of
`head`, `antenna_left`, `antenna_right`, `body`. `held_ms` is the contact's
duration on a release and null on a press.

The body reports the raw edge and **judges nothing**: 6.6 keeps the touch
shadow thresholds as rules implemented on the GX10. The touch gate on
`base_state.moving` (so walking vibration is not read as touch) is therefore
also the brain's, and it is the reason `base_state` exists (4.13).

### 3.7 `imu_event`

```json
{"type": "imu_event", "ts": "…", "event": "bump", "magnitude": 1.8}
```

`event` is one of `bump`, `tilt`, `upright`. `magnitude` is g for a bump,
degrees off vertical for a tilt, null when the body cannot scale it. Edge
triggered; the body does not stream IMU samples over this socket, because
nothing on the brain side reads a stream and a 100 Hz stream through a
256-frame queue is section 2.6's problem for no benefit.

### 3.8 `playback`

```json
{"type": "playback", "ts": "…", "run_id": "r3f9a1c2d4e5b", "state": "position",
 "samples_played": 91200, "sample_rate": 24000, "position_source": "device",
 "clauses_played": 2, "text_played": "Hi there. Good to see you.",
 "first_speech_sample": 0, "buffered_samples_at_start": 0, "device_rate": 16000}
```

| field | meaning |
|---|---|
| `state` | `start`, `position`, `end`, `cancelled` |
| `samples_played` | samples of **this stream** emitted by the device, at `sample_rate`; monotonic within a stream |
| `sample_rate` | 24000 for gateway TTS (voice protocol v1 2.2) |
| `position_source` | **optional, added 2026-09-15 (see CHANGE-LOG).** Which of the body's three answers produced `samples_played`: `device`, `latency`, `buffer`, or `unread` before any has. Absent is read as `unread`. A gate threshold may be computed only from `device` and `latency`; `buffer` is the deployed app's app-buffer depth and runs ~256 ms ahead of the sound |
| `clauses_played` | how many whole clauses have been emitted |
| `text_played` | the prefix the listener has actually heard, to the last completed clause |
| `first_speech_sample` | **optional, added 2026-09-18 (see CHANGE-LOG).** How much audio of ANY kind the device played between this reply's `audio.start` and its first actual SPEECH sample — the thinking filler queued ahead of the reply, in other words. `null` until speech has been handed to the device, which is itself a reading: the reply has been received and not yet heard. **On `device_rate`, NOT on `sample_rate`** |
| `buffered_samples_at_start` | **optional, added 2026-09-18.** What was already queued when `audio.start` arrived, read before the flush. On `device_rate` |
| `device_rate` | **optional, added 2026-09-18.** The rate the two fields above are in — the SPEAKER's, 16000 on this robot, and not the gateway's 24000. Reading either against `sample_rate` is wrong by 1.5× and silently so, which is why the rate is on the frame rather than assumed |

**The two axes on this frame, and the trap.** `samples_played` is the
GATEWAY's stream at `sample_rate` (24000). `first_speech_sample` and
`buffered_samples_at_start` are the DEVICE's output at `device_rate` (16000),
because they count audio the gateway never sent — filler the body queued
itself. A consumer that divides one by the other's rate is wrong by 1.5× with
no symptom. `emotion.anchor_samples` (4.12) is on the **gateway's** axis,
deliberately, so that the comparison the body actually makes —
`samples_played >= anchor_samples` — is between two numbers in one unit.

**Absent is not zero.** With none of the three the brain still writes its
turn-end → first-heard row: it takes the first frame reporting a position past
zero, walks back by that position to date the first sample, and records the
reading as `brain_arrival` rather than `body_stamp`, so a degraded measurement
is never mistaken for the body's own.

**`state: "end"` is the LISTENER's end, and the voice socket's `audio.end` is
not.** `audio.end` (voice protocol v1 5.5) means the gateway stopped sending;
task 39 Part D measured the two up to **3 s** apart on a 256 ms ALSA buffer
plus the body's own queue, and the body's `audio.end` handler now waits for the
device to drain before it reports this state. No gateway rule may key on
`audio.end` as the end of playback.

**Why both a sample count and a clause count.** The echo check needs a
position in *samples* to compare a microphone frame against; the model needs
what was *heard* in words, and the clause is the unit the serial-speech path
already works in. One field cannot be both, and deriving either from the other
needs the synthesis timing, which is the gateway's and not the body's.

**Why this frame is what makes the gateway's barge-in real.** Voice protocol
v1's extraction records that the deployed Pi "reports no playback position",
which is why the barge-in decision stayed on the Pi through Phase 2. Plan 5.2:
"Barge-in and echo accounting in the gateway become real only with body
protocol v2 in Phase 5, which mandates one duplex socket, continuous
microphone audio during playback, and the `playback` frame." Slice 3 moves the
Pi's six gates to the gateway as rules with a playback-position echo check;
this is the position.

### 3.9 `sensors`

```json
{"type": "sensors", "ts": "…", "doa_deg": null, "doa_confidence": null,
 "battery_pct": 78.0, "battery_charging": false}
```

On change, at most 1 Hz. `doa_deg` is the array's angle in degrees as the
ReSpeaker gives it, **0 to 180 with 90 straight ahead of the head** (brief
652b: never negative; his in-view voice turns put 557 of 569 within 60 of 90).
**BELOW 90 is the robot's LEFT**: the head-frame bearing, positive left, is
`90 - doa_deg` (brief 652c's proof, `tests/fixtures/doa_side_652c.json`: Ryan
~85 deg to the robot's left by the camera's settled follow pose, 2026-11-26
22:54-23:00Z; with the head toward ahead his voice read 48, 21, 25, and with
it on him 93, 94, 85, 64, 84). `brain/body/orient.py:DOA_LEFT_END` is "low". It
is **null until the array is measured to expose one** (slice 3, Pi-side item 10).
A null here is the honest value; a zero would be a bearing.

### 3.10 `status`

```json
{"type": "status", "ts": "…", "app_version": "0.1.0", "uptime_s": 412.6,
 "brain_reachable": true, "camera": "ok", "audio": "ok", "motion": "unknown",
 "reconnects": 2}
```

Every 5 s and on change (task 37 Part B.2). `camera`, `audio` and `motion` are
three-valued — `ok`, `fault`, `unknown` — and `unknown` is the shipped value
until the body has actually looked. A checker that could not run reports
`unknown`, never `ok`: that is CLAUDE.md's rule about a run that could not do
its work, on the wire.

`uptime_s` is since the **process** started, not since the socket opened;
`reconnects` counts this process's reconnections, and the two together are
what Part C reads the backoff out of without having to parse the journal.

`brain_reachable` is always `true` on a frame the brain receives. It is on the
wire anyway, because it is the field the body's own log and local surface
read, and a field spelled once cannot disagree with itself.

**`sfx_levels`, optional, added by brief 536 (body 0.8.20; see CHANGE-LOG).**
`{"beep": 1.0, "chirp": 0.5, "thinking": 1.0}`: the filler-sound scales the
body's banks HOLD now (`SfxBanks.scales()`), each 0 to 4 -- not what the brain
last sent. Absent, never defaulted, when the body has no audio service or
predates the field; the brain's parser takes all three or none. A change of
them is a status "change" and is reported at once.

**Brief 655's objects, optional, added 2026-11-26 (body 0.8.30; see
CHANGE-LOG).** What only the Pi's local `/status` showed, at this frame's rate:

```json
{"type": "status", "…": "…",
 "motor_detail": {"source": "daemon_log", "connected": true,
                  "errors": {"right_antenna": ["Overheating Error"]},
                  "reports": 412, "lines": 530, "connects": 1,
                  "stream_errors": 0, "last_stream_error": null},
 "touch_detail": {"enabled": true, "samples": 90211, "spikes": 3, "frames_sent": 6, "…": "…"},
 "emotion_detail": {"last_tag": "happy", "applied": 41, "cleared": 2, "…": "…"},
 "eyes_detail": {"state": "ok", "last_rgb": [0, 80, 255], "last_emotion": "happy", "…": "…"},
 "tone_detail": {"plays": 118, "last": {"bank": "ack", "variant": 2, "of": 4}},
 "motion_detail": {"…": "…",
                   "head_follow": {"available": true, "episodes": 2, "active": false,
                                   "last_gap_deg": 1.2, "worst_gap_deg": 31.0, "…": "…"},
                   "send_limiter": {"relative_yaw": {"episodes": 9, "active": false, "…": "…"}},
                   "body_follow": {"bound": true, "turns": 14, "fires": 3, "resets": 20,
                                   "turning": false, "stable_for_s": 4.1, "reads_failed": 0}}}
```

`motor_detail` is each motor's flags AS THE DAEMON'S API GIVES THEM. The SDK
client exposes none (`ReachyMini` has no such method; the daemon status's
`backend_status` is a loop-rate, a read-error count and a control mode); the
daemon reads every motor's Hardware Error Status once a second and only LOGS
it, and its `/logs/ws/daemon` stream serves that log. The body reads that
stream (`body/motion/motors.py`) and sends no packet of its own on the motor
bus. A motor is listed while the daemon keeps logging it (it re-reads every
second; unseen for 5 s is cleared). `connected: false` is flags UNREAD, never
"none". There is NO TEMPERATURE: the daemon exposes no per-motor reading, and
"Overheating Error" is the servo's own verdict that it passed its limit.
`touch_detail.enabled` is present on every 0.8.30 body; the counters only
while the reporter runs. `eyes_detail` was local-only for the price of a
frozen field against a one-window reader; the console is a lasting reader.
`tone_detail` is the clip `SfxBanks.pick` resolved, recorded nowhere before.
Body-follow carries its counters, never its angles. Each object is absent,
never empty, when nothing on the body reads it, and a reader never derives
`motion` health from any of them.

**`camera_detail`, optional, added 2026-09-14 (see CHANGE-LOG).**

```json
{"type": "status", "…": "…", "camera": "fault",
 "camera_detail": {"faults": 2,
                   "last_fault": "jpeg_sink: stalled: no frame for 3.2s since the last frame (threshold 3.0s)",
                   "branches": {"lores_sink": {"frames": 41207, "hz": 14.9, "stalled": false, "empty_pulls": 0},
                                "jpeg_sink":  {"frames": 21873, "hz": 0.0,  "stalled": true,  "empty_pulls": 11}}}}
```

`camera` stays the health flag and keeps its meaning unchanged: it is the
one field a reader consults to know whether the camera is well, and it is
spelled once. `camera_detail` is what a three-valued enum cannot say — how
many times something went wrong, and in what words.

Three rules, each of which is a test:

1. **It is absent, not empty, when the body has no camera.** A body whose
   camera is off, or which is running where GStreamer is not importable,
   omits the key. `"faults": 0` would read as "looked, found nothing wrong",
   which is the same mistake as reporting `ok` for a checker that could not
   run. The absent case is the normal one on a development box and is
   exercised as such.
2. **When present it carries `faults` and `last_fault`.** `faults` is a
   count of faults since the body process started, never reset by recovery;
   `last_fault` is `"<where>: <words>"`, or `null` when the count is zero
   (a camera that is running and has never faulted). Anything else in the
   object is advisory and a reader may ignore it.
3. **A reader never derives health from it.** `camera` says the state. A
   brain that decided health by comparing fault counts between frames would
   be a second opinion that can disagree with the first.

The body emits it on the same schedule as the rest of the frame — every 5 s
and on change — with one throttle: "has the camera ever faulted" enters the
change key as a **boolean**, not as the count, so the first fault is
reported at once and every fault after it rides the period. A wedged encoder
posting bus errors at 2 Hz must not produce status frames at 2 Hz; the count
itself is never throttled, since the next frame carries every fault since
the last one. That is `presence.py`'s camera-fault log throttle — "a camera
that's down for hours must not write one log line per retry (**that grew
stderr.log to 624 MB**)" — applied to the wire.

**`motion_detail`, optional, added 2026-09-14 (see CHANGE-LOG).**

```json
{"type": "status", "…": "…", "motion": "fault",
 "motion_detail": {"faults": 3,
                   "last_fault": "set_target: ConnectionResetError: [Errno 104] Connection reset by peer",
                   "sends_attempted": 1841, "sends_acknowledged": 12,
                   "poses_committed": 1841, "ticks": 9402, "tick_hz": 46.98,
                   "send_hz": 0.0, "slow_sends": 0, "max_send_ms": 0.0,
                   "stalled": {"tick": false, "send": true},
                   "rt": "unavailable: PermissionError: [Errno 1] Operation not permitted (run as root or grant CAP_SYS_NICE)"}}
```

`motion` stays the health flag and keeps its meaning unchanged, exactly as
`camera` does. `motion_detail` is what that one enum cannot say, and the
frame above is the failure it exists for, written out: a tick loop at a
clean 46.98 Hz, poses committed on every move, and **twelve acknowledged
sends out of 1,841 attempted** — a robot that is not moving, named in one
line, from a status frame, with the exception's own words.

Four rules, each of which is a test:

1. **It is absent, not empty, when the body has no motion system.** The
   shipped default: a body that has not started a `MovementManager` omits
   the key, for `camera_detail`'s reason.
2. **When present it carries `faults`, `last_fault`, `sends_attempted` and
   `sends_acknowledged`.** Four required keys where `camera_detail` has two,
   and the extra two are the point: an object that says it is motion health
   while carrying no send counts cannot be read, so it would pass for ever.
   `faults` counts since the body **process** started and is never reset by
   a recovery; `last_fault` is `"<where>: <words>"` or `null` at zero.
3. **`attempted` is counted before the call and `acknowledged` after it.**
   That is what makes a send that never returns visible as well as one that
   raises. `acknowledged` means the SDK call returned — it is not a claim
   that a servo moved, and it is spelled `acknowledged` for that reason.
4. **A reader never derives health from it.** `motion` says the state.

**`motion_detail.head_speed`, optional, added 2026-10-06 (see CHANGE-LOG).**

```json
{"type": "status", "…": "…", "motion": "ok",
 "motion_detail": {"faults": 0, "last_fault": null,
                   "sends_attempted": 1841, "sends_acknowledged": 1841,
                   "head_speed": {"cap_deg_per_s": 61.25, "headroom": 1.75,
                                  "moving_ticks": 20418, "clamped_ticks": 311,
                                  "clamped_moves": 23, "leased_ticks": 147,
                                  "peak_refused_deg_per_s": 106.7,
                                  "last_reason": "head.yaw 106.7 deg/s over the 61.25 deg/s cap"}}}
```

The frame above is the 2026-10-06 incident as this field would have reported
it: twenty-three refused episodes, the robot's head never once above 61.25
deg/s, and `peak_refused` at **106.7** rather than the 144.4 the unbounded
trajectory reaches — because the cap acts on every tick, so the velocity
never accumulates to its unbounded peak. The same event is 144.4 deg/s
(instantaneous, unbounded), 106.7 (the single-tick offer against a holding
cap) and 91.2 (the ledger's amplitude over `held_s`) in three honest
instruments.

Five rules, each of which is a test:

1. **The cap is DERIVED and the product is never typed.** It is
   `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM` in code, with the
   brain's two declared slews (17.5 and 35.0 deg/s) spelled again on the body
   side under the `MOTION_DETAIL_REQUIRED` discipline — the body does not
   import the brain, and a conformance test asserts the two spellings equal.
   Both slews moved inside four days (2026-10-02 and 2026-10-05); a cap typed
   as its own product would not have followed them.
2. **The headroom's interval has three measured bounds and all three are
   pinned.** `H ≥ 1.0`, or the cap refuses the orients the design intends
   (60° in 1.71 s inside a 3.0 s `ORIENT_TTL_S`); `H ≥ 1.574`, the fastest
   continuous-target path measured at the body (the `curious` emotion spec's
   yaw pull, 55.10 deg/s); `H < 2.606`, at or above which the cap passes the
   incident as the ledger measured it (91.2 / 35.0) and does nothing. A
   single-value pin goes green on a number nobody can re-derive.
3. **`peak_refused_deg_per_s` is an INSTANTANEOUS velocity, it is not the
   unbounded peak, and results 144's deg/s figures are AVERAGES.** The ledger's number is a move's amplitude
   over its `held_s` from the `body.pose` completion row; this one is the
   post-integration velocity on a single tick, about 1.58× larger on a
   critically damped step. The same event reads 144.4 here and 91.2 there.
   Pinning the ledger-derived ceiling (2.606) AND the instantaneous one
   (4.125) is deliberate: the ledger's is tighter and therefore binding, and
   a reader who re-derives the bound either way must not get two intervals
   and no warning.
4. **`leased_ticks` is not a hole hidden; it is a hole counted.** Two of the
   body's own one-shot gestures are faster than any legal headroom — the 40°
   glance at 125.75 deg/s and the `confused` head-shake at 335.43 deg/s, both
   measured at the real integrator — and capping them would delete them
   rather than slow them. They hold a lease for exactly the ticks they are
   alive, and the lifted ticks are counted so a reader can tell "the cap
   never bound" from "the cap was not in force". The residual that leaves is
   a cap on move STARTS, which is brief 145 item 1 and is deferred with its
   own arithmetic.
5. **Magnitudes and reasons only.** No commanded goal, no channel position,
   no target, no origin. A person's bearing is their position.

---

### 3.11 `speaker_report`

```json
{"type": "speaker_report", "ts": "…", "run_id": "r3f9a1c2d4e5b",
 "buffered_max": 8192, "buffered_end": 118, "underruns": 0,
 "filler_dropped_samples": 0, "cleared_samples": 0, "clears": 0,
 "behind_ms": 412.0, "device_rate": 16000, "end_reason": "drained"}
```

**Added 2026-09-24 (body 0.8.3; see the CHANGE-LOG).** ONE record per
reply, sent at the instant the DEVICE has finished playing it — the same
instant the `playback` `end` frame goes, from the same place in the body, with
the same `run_id` in hand.

**Why it exists.** `playback` (3.8) is lossy by declaration (2.6, invariant 18)
and arrives several times a second; its consumer is a live gate and the brain
drops it. `status.audio_detail` (3.10) carries the speaker's counters, but they
are **lifetime totals with no `run_id` and no time on them** — `underruns` read
24 on the live robot on 2026-09-24 and 650 over the preceding ~119.6 h — so
"did the speaker starve while *this* reply was playing" is unanswerable for
every reply that has already finished. This frame is the record: the brain
writes one `ledger` row per reply, keyed by `run_id`, which joins `runs` and
`tts_trace` on the column those tables already have.

**Every count is a DELTA over this reply, never a lifetime total.** The body
takes one reading of the speaker's counters at `audio.start` (after the filler
flush) and one at the end, and sends the difference. A frame carrying the
lifetime total under one reply's `run_id` would repeat the exact fault the
lifetime counters already have.

| field | meaning |
| --- | --- |
| `run_id` | the reply, and the join. `null` for a reply the body attached to without one (invariant 11) — joinable to nothing, and says so |
| `buffered_max` | the receive buffer's high-water mark during this reply, on `device_rate`. Reset after the run-start filler flush, so it is this reply's own backlog and not a restatement of `playback.buffered_samples_at_start` |
| `buffered_end` | the buffer's depth when the device finished, on `device_rate` |
| `underruns` | partial fills of the output callback during this reply. A **fully empty** fill is a silent callback — pre-first-write, post-barge, end-of-tail — and is deliberately not one |
| `filler_dropped_samples` | samples the run-start filler flush threw away, on `device_rate`. Never speech, by construction |
| `cleared_samples`, `clears` | what a buffer clear threw away and how often it fired. **This is the drop that can take speech**: a barge-in, or a write failed by a generation bump. The size and the count are both here because the count alone cannot tell a barge at the first word from one at the last |
| `behind_ms` | wall milliseconds between the gateway finishing **sending** (`audio.end`) and the device finishing **playing**: the backlog the speaker still had when the stream stopped. Both instants are the body's own monotonic clock, so the brain/robot skew (~3 s) and the Pi's BST against the brain's UTC do not enter it. Quantised by the body's 0.1 s position poll |
| `device_rate` | the rate every sample count here is in — the **speaker's** (16000), never the gateway's `sample_rate` of 24000 |
| `end_reason` | `drained` (the speaker really emptied; `behind_ms` is a measurement), `deadline` (the drain deadline fired on a device that stopped consuming; `behind_ms` is a **lower bound**), `cancelled` (body 0.8.4: a barge or a cancel cut the reply off, so `cleared_samples` is the audio thrown away and `behind_ms` is **not a drain measurement**), or `refused` (body 0.8.17: a reply the body held behind another and never spoke; every count is 0 and `refused_why` names why) |
| `underruns_speech` / `underruns_filler` | body 0.8.4. `underruns` split by what the device was playing. The total alone cannot answer "did the speaker starve on THIS reply", because an ambient-filler stop inside the reply's window counts in it -- measured at about one every three minutes while idle (task 83). The two decompose `underruns`, which is still carried whole. |

**Additive, and the rollback depends on it.** body 0.8.2 is the way back and
never sends this frame. A brain must therefore treat its absence as ordinary:
no row, no warning, and nothing it derives is missing. That is a conformance
test (section 9), not a promise.

---

## 4. Frames, brain to body

### 4.0 What is on this socket, and what is not

Eighteen frames reach a robot client:

`hello`, `user_message_ack`, `assistant_delta`, `run_state`, `mood`, `mute`,
`beeps`, `rest`, `session_reset`, `gaze`, `look_at`, `sfx`, `emotion`,
`base_state`, `volume`, `conversation`, `sfx_levels`, `antennas`.

`volume` was added 2026-09-15 (4.14), `conversation` 2026-11-05 (4.15),
`sfx_levels` 2026-11-17 (4.16) and `antennas` 2026-12-07 (4.17, all in the
CHANGE-LOG); the other fourteen are the freeze's.

Six frames exist in this protocol family and are **never delivered to a robot
client**: `user_message`, `tool_call`, `speaker_relabel`, `wake`,
`inner_voice`, `iv_proposal`. The first four are v1 robot frames that v2
drops; section 8 gives the evidence for each. The schema marks all six
`x-robot-socket: false`, and it is a conformance test that they never appear
(section 9).

They are still *broadcast*, and deliberately: the console's event bus taps the
engine's broadcast (`brain/console/events.py`, `frame_tap`) and reads
`user_message` and `tool_call` for its transcript and tool views. So the drop
is enforced at **delivery to a robot client**, not at the broadcast call. A
v2 brain that instead routed them through `broadcast_web` would take the
console's transcript out with them.

### 4.1 `hello`

Section 2.0.

### 4.2 `user_message_ack`

Unchanged from v1 4.1, plus `ts`. `run_id` is null exactly when a gate dropped
the turn, and a null-`run_id` ack is then the only frame.

### 4.3 `assistant_delta`

Unchanged from v1 4.3 in shape, plus `ts`. **One v2 change, and it is a
change to the text itself: the text is plain.**

| v1 | v2 |
|---|---|
| "The text may carry inline body tags such as `[EMOTION:happy]`; the Pi parses those." | No inline tags, no `SAY:` marker, no reasoning. The brain strips them before the frame is built and sends `emotion` (4.12) instead. |

This is 6.6's "tag parsing" moving to the GX10 and 5.1's `emotion` "(replacing
tag parsing on the Pi)". It also closes, permanently, a defect class the wire
created: the brain already strips `SAY:` at the head of a reply and carries a
partial `[EMOTION:` across a delta boundary before matching
(`brain/gateway_voice/session.py:325-331, 2002-2015`), because on run
`rc6c907da4b13` a tag split across two deltas matched neither, stayed in the
text as prose, "and the robot said 'EMOTION focused' out loud — three times in
one reply". A tag that never goes on the wire cannot be split by a delta
boundary. `bench/30/gx10-1/tag_split_prevalence.py` is the reconstruction of
how often that happened, and its own header is the reason it is a
reconstruction and not a record.

### 4.4 `run_state`

Unchanged from v1 4.5, plus `ts`. Terminals on the wire are `final`,
`silent`, `aborted`, `error`. `reason` is **not** a closed set (section 3.2).

### 4.5 `mood`

Unchanged from v1 4.6, plus `ts`. The slow ambient floor, distinct from
`emotion` (4.12), which is this clause's expression.

### 4.6 `mute`

Unchanged from v1 4.7, plus `ts`. Absolute state.

### 4.7 `beeps`

Unchanged from v1 4.8, plus `ts`. Absolute state, and in v2 it is **the gate
on `sfx`**: a body whose last `beeps` said false drops an `sfx` and reports
nothing. Putting the gate on the body rather than the brain means a body that
reconnected to a brain that forgot still cannot make a noise it was told not
to.

### 4.8 `rest`

Unchanged from v1 4.9, plus `ts`. `reason` is still free text (ambiguity 8).

**What `rest` does not do, stated because task 31 spent a session finding it
out:** it suppresses sound-seeking turns and idle glances, it does **not**
suppress face-following — nor does it pin the head against the body's local
face tracker. That pinning is `gaze.hold`'s job (4.10).

**Amended 2026-09-18 (task 43 Part A).** This section previously ended "and it
parks no pose", which **is no longer true of the v2 shell**. The frame still
commands no pose — but the body *renders* a depth-scaled rest posture from it:
`RestingVoice` asserts head pitch (`REST_PITCH_TARGET` −0.55 rad, up), a tz sink
(−0.028 m) and outward antennas, every pull scaled by `depth`
(`body/src/body/motion/voices.py:739-751`) through `ForceBus.pull`, which is an
asserted target in a weighted average and **not** a suppression
(`bus.py:94-102`). Suppression is a separate mechanism over a separate list that
**excludes gaze and face-following** (`voices.py:588-591, 690-696`), so the
face-following half of the sentence above still holds and is kept. The old app
parked the same pose with the same constants
(`RRRobot/robot/src/rrrobot/config.py:509-523`) — **parity, not drift**.

**A reader of the old sentence would have concluded the robot does not visibly
change posture at rest. It does.** The historical quotation at §4.10's note
(task 31 C.3's proposal wording) is left as written, being a record of what was
proposed then, not a claim about the shell now.

### 4.9 `session_reset`

```json
{"type": "session_reset", "ts": "…", "reason": "daily"}
```

**Two v2 changes**, both answers to ambiguity 1 (section 6.1):

1. It is sent by **both** boundary paths — the console's
   `POST /api/session/reset` and the scheduler's 04:00 job — where v1 sent it
   only from the console's.
2. It carries `reason`: `console` or `daily`.

And it has a **body consumer** in v2, which is what keeps it in the contract
at all under section 8's rule: on `session_reset` the body drops every per-run
buffer, releases a held gaze, and stops any sfx bank. A session boundary is
the one moment at which every `run_id` the body is holding is guaranteed dead.

### 4.10 `gaze`

Frozen from `docs/contracts/proposals/gaze-frame-v2.md`. Sent by perception at
10 to 15 Hz while a target exists. The body's spring voices smooth and lead
the target (6.3), so the rate and the link's jitter are tolerated.

**The reachable rate on gx10-1 is about 5.5 Hz fresh, and a timer is never
used (2026-09-14; prose only, no wire change — see CHANGE-LOG).** Perception
emits **one frame per new measurement**, plus the release and the hold, which
are edges and go at once. Measured: `fresh_hz 5.531` against `in_hz 7.997`
(results 38 C.3, second window), with the pull rate held at
`MAX_PULL_HZ = 8.0` by results 15 E.2 — 15 fps moved the Pi's own face
inference from 57.8 to 62.8 ms/frame and the fresh-frame rate saturates near
6.8 fps whatever is asked for. A 12 Hz timer would reach the range above by
repeating the last measurement under a fresh `ts`, which is a lie about the
quantity and corrupts the one thing `ts` is for: `ts - frame_ts` is
perception's latency (4.10.4) and would grow with the repeat rate, and task 38
E.3's round trip is measured from this `ts`. The sentence above already says
why the range is tolerable rather than required — the body's spring voices
smooth and lead — and `ttl_ms` is what makes the gap safe: at 5.531 Hz the mean
gap between targets is 181 ms and a 400 ms TTL covers 2.2 of them.

**Three shapes, and exactly one per frame. `target` and `hold` never appear
on the same frame.**

#### 4.10.1 The target shape

```json
{"type": "gaze",
 "ts": "2026-09-11T23:20:14.512Z",
 "frame_ts": "2026-09-11T23:20:14.480Z",
 "target": {"yaw_deg": -12.4, "pitch_deg": 3.1},
 "image": {"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11},
 "track_id": 17, "label": "ryan", "who": "id:ryan",
 "confidence": 0.87, "ttl_ms": 400}
```

* `target` is in the **head frame** (yaw positive left, pitch positive up,
  degrees), computed by perception from the image position through the camera
  intrinsics and the head pose it last received (3.5). It is what the body
  drives toward.
* `image` is the same target as a normalised bbox of the frame perception
  decoded, for the body's own tracker to lock onto — the ROI hint it uses
  today — **so a body with a local tracker and a body without one both work
  from one frame.**
* `track_id` is stable while the person is tracked; a change drops the body's
  local lock, as today. `label` is the identity or null.
* `who` is the **roster key** perception files this person under —
  `id:<name>`, `anon:<pid>` or `tr:<track_id>` — or null. It is the key
  itself, taken off the room's own entity row, not a spelling derived from
  `label`: `label` and `track_id` between them cannot say `anon:`, which is
  what every roster calls a person the robot has not recognised, so a brain
  policy aimed at one could never match a frame about them (task 224). The
  body does not read it and needs no version for it — 2.2's `.get` rule means
  an older body ignores it — and `label` and `track_id` are unchanged for the
  body's own tracker.
* `ttl_ms`: the body holds the target this long past `ts` and then releases to
  its own behaviour (idle glances).
* `frame_ts` is the Pi's frame time as perception received it. See 4.10.4.

#### 4.10.2 The release shape

```json
{"type": "gaze", "ts": "…", "target": null}
```

Sent once when the target stops existing. Releases at once, without waiting
for a TTL.

#### 4.10.3 The hold shape

```json
{"type": "gaze", "ts": "…",
 "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0}, "ttl_ms": 120000}
```

and its release:

```json
{"type": "gaze", "ts": "…", "hold": null}
```

**A hold is not a target and it is not rest.** It commands the body to hold a
head pose *and to ignore its own local tracker* until one of three things
happens:

1. `ttl_ms` lapses past `ts`;
2. a `gaze` with a `target` arrives (the hold yields to a real target);
3. a `gaze` with `hold: null` arrives.

Four properties are load-bearing and each one is the reason a naive reading
under-builds this:

* **It suppresses the body's local tracker.** Nothing else in the protocol
  does. `rest` "suppresses sound-seeking turns and idle glances but not
  face-following, and parks no pose" — the proposal's words, from task 31 C.3,
  where a person sequence could not be recorded because the Pi's own face
  tracker panned the head across the room during the take and nothing in the
  brain could stop it. Without this frame "no recorded sequence involving a
  person is reproducible, which makes this a Phase 5 requirement rather than a
  refinement."
* **It suppresses the local tracker even in fallback mode.** 6.3 keeps the
  Coral tracker behind a flag, and a body running on that fallback ignores
  `gaze` targets (4.10.4). It does **not** ignore a hold. A hold that the
  fallback could override would not solve the problem it exists for.
* **Its TTL is a deadline on a command, not a staleness horizon.** A target's
  `ttl_ms` is short (400 ms in the example) and answers "how long is this
  measurement good for". A hold's is long (120 s in the example) and answers
  "how long am I under orders". They are the same field because the release
  rule is the same; they are not the same quantity.
* **A hold expires on its own, with or without a link.** It is not converge
  state, it is not replayed, and a hold whose socket dies still ends at its
  TTL (invariant 17). A hold that could outlive its TTL is a head pinned on a
  pose after a LAN flap.

#### 4.10.4 `frame_ts`, the measurement it unlocks, and the fallback flag

`ts - frame_ts` is perception's latency. `arrival - ts` is the link's. **Both
are measurable on the body for the first time**, and the proposal's own
"Freezing it" section is why they were not:

> `frame_ts` cannot be filled from today's endpoint (task 31 C.5, 2026-09-12):
> the Pi serves no frame timestamp, its ETag is a counter and its `Date`
> header has one-second resolution, so the staleness split above needs a
> Pi-side change (a frame timestamp header on `latest.jpg`, or the timestamp
> in the H.264 branch) before it can be measured.

`docs/results/31-head-perception-slice-1.md` C.5.2 is the measurement, and it
says the same: "The Pi puts no frame timestamp on the wire. The full response
header set is `Server, Date, Content-Type, Content-Length, Cache-Control,
ETag` — **no `Last-Modified`** — and `ETag` is `"<boot salt>-j<encoder
sequence>"`, a counter, not a clock." Task 37 Part B serves the header; this
field is what carries it onward.

Until then the numbers are gx10-1's alone, from results 31 C.5:

| quantity | value | source |
|---|---|---|
| perception per frame, empty room | 12.51 ms p50 | results 31 C.5.1 |
| perception per frame, one person | 16.01 ms p50 | results 31 C.5.1 |
| the link | 18.837 / 28.023 / 43.340 ms p50/p95/max, n=600 | results 31 C.5.2 |
| the two together | 31.3 ms p50, 40.8 ms p95 | results 31 C.5.3 |
| the Pi's locked local loop | ~17 ms | results 31 C.5.3, from rules 12; not measured there |
| the Pi's cold acquisition | ~53 ms, throttled to 5 Hz | results 31 C.5.3, from rules 12; not measured there |

**The fallback rule.** 6.3 keeps the Pi's tracker behind a flag: if the
measured round trip is worse than the body's local loop, the body ignores
`gaze` targets and keeps its own ROI hint. Results 31 C.5.3 gives the
threshold: a pushed gaze frame is "**slower than the Pi's locked tracker** and
**faster than its cold acquisition** […] A Phase 5 threshold set anywhere
between about 20 ms and 50 ms reproduces today's division of labour." The
contract does not pin a number inside that band — slice 2 measures it against
the frame timestamp and pins it — but the band and its source are frozen here
so the choice is not re-derived.

Two caveats travel with those numbers and are not lost: results 31 C.5.1's
three runs used the CPU decoder, and the deployed nvJPEG overlay measured
2.148 ms p50, so the deployed perception figure is about 4.5 ms lower than the
table; and C.5.3's Pi numbers are quoted from `docs/rules/perception.md`
section 12, not measured on this box.

#### 4.10.5 What a body does when a frame does not arrive

Nothing. "Nothing in the body ever waits on this frame: no frame, no change."
A gaze feed that stops is a target that keeps its TTL and then releases; it is
never an error, never a fault, and never a reconnect.

### 4.11 `look_at`

```json
{"type": "look_at", "ts": "…", "yaw_deg": 24.0, "pitch_deg": -3.0,
 "kind": "person", "label": "ryan", "hold_ms": 2500}
```

A one-shot head-frame look the brain has **already resolved** — 5.1: "`look_at`
(head-frame, already resolved by the brain from the map)". The body does not
resolve anything and is never given a label to resolve.

**This frame is deliberately under-specified, and the reason is a live
finding.** `[LOOK:ryan]` today does not reach the brain's reverse channel at
all: the Pi's `_handle_look` tries the object route first and, on
`found: false`, **falls through** to its own wide-attention selector, which is
live and busy — `faces.json` counted 142,262 pulls, 141,343 found, between
06:00:36.941Z and 21:16Z on 2026-09-13. So `[LOOK:ryan]` already turns the
head, closed-loop off the faces feed, by that fall-through
(`docs/results/35-arrival-floors-and-the-table.md`, "Every ask this process
has seen was for a person"; restated in
`docs/results/36-phase-4-close-out.md` G.5 item 2: "The Pi falls through to
its own tracker on `found: false`, and that client is live. The true fault was
narrower, and answering would have *replaced* a closed loop with an open
one"). Task 35 Part H therefore ships **off**: an answer *stops* the
fall-through, and the whole of the turn then becomes one open-loop
`look_yaw_with_hold(yaw_deg, 0.5, 2.5)` — 3 s, no lock, no re-acquire.

So: `kind` is on the frame (`person`, `object`, `place`, `raw`) and **this
contract does not say what the body does with it.** Whether a `person` answer
arms the body's selector rather than turning open-loop is Pi-side item 14, a
slice-2 decision that has to be made against the real motion code. A body that
treats every `kind` as `raw` is conformant here. The room is left on purpose,
and it is left *named*, so slice 2 does not have to rediscover why.

### 4.12 `sfx` and `emotion`

```json
{"type": "sfx", "ts": "…", "bank": "thinking", "cue": null,
 "run_id": "r3f9a1c2d4e5b", "stop": false}
```

```json
{"type": "emotion", "ts": "…", "tag": "curious", "intensity": 0.6,
 "run_id": "r3f9a1c2d4e5b", "anchor_samples": 72000}
```

`sfx` is 5.1's "which filler bank to play and when" and 6.6's "the choice of
when to play a filler sound" moving to the GX10. `bank` is an **open** set —
it is the body's asset list, not the wire's, and a body drops a bank it does
not have. `stop: true` stops a bank instead of starting it; `run_id` lets a
terminal cancel a filler that has not started. Gated on `beeps` (4.7).

`emotion` is 5.1's "(replacing tag parsing on the Pi)". `tag` is the same
closed `mood_tag` set `mood` uses, because that is the set the body's emotion
specs are written against (6.6 keeps "voices and emotion specs" as code). A
null `tag` returns the body to the ambient mood pose.

**`anchor_samples`** (optional, integer >= 0, added 2026-09-18 — see the
CHANGE-LOG for the whole reason and the restoration it is). **WHEN in this
run's audio the tag stood**: samples of this `run_id`'s stream measured from
`audio.start`, at the stream's own rate — the **identical axis**
`playback.samples_played` reports (3.8), deliberately, so the body compares two
numbers on one axis and needs no clock, no rate conversion and no second
origin. Inter-clause pause silence is part of the stream and is therefore part
of the count.

**Null or absent means APPLY IMMEDIATELY**, which is the behaviour of every
build before this field existed. That is what makes the two halves independent:
a new body receiving no `anchor_samples` behaves exactly as it does today, and
an old body receiving one ignores it (`$defs/emotion` is
`"additionalProperties": true`). **Neither half waits for the other.**

The body applies the frame when its own played position for that `run_id`
reaches `anchor_samples`. `0` therefore fires at the first *audible* sample
rather than on arrival, which is the whole point: the brain sends these frames
ahead of the audio they mark, because the gateway synthesises faster than the
robot plays.

**A frame held against a `run_id` whose playback is cancelled is dropped, not
deferred** — on a cancel the device position stops advancing, so a held frame
would either never fire or fire against the next reply's audio. The brain drops
its own held frames on the same event and counts them.

**One field on the wire, and it is the only actionable one.** The tag's
character offset in the reply and the clause it fell in are the brain's
bookkeeping, and stay on the brain's `turn_marks` ledger row, so no fact has
two sources of truth.

### 4.13 `base_state`

```json
{"type": "base_state", "ts": "…", "moving": false, "heading_deg": null}
```

The **only** thing the head knows about the base. 6.6: "`motion_react` and
touch gate on `base_state.moving`, so walking vibration and parallax are not
read as touch or scene motion." `heading_deg` is null when there is no base,
which is every day until Phase 6.

### 4.14 `volume`

```json
{"type": "volume", "ts": "…", "level": 70}
```

**Added 2026-09-15 (task 39 Part D.9). The only additive FRAME in this
document; everything else the CHANGE-LOG carries is a field.** Absolute state,
pushed on change and re-pushed on every connect (2.1 step 5, invariant 10).
`level` is an integer 0 to 100: it is the console knob `robot.volume` on the
wire, so it has the knob's type and the knob's bounds, and a level outside them
is refused by the console route with 422 before a frame exists.

**What the body does with it, and the three things it must not do.** The body
applies the level as a software gain on its playback path —
`audioop.mul(fragment, 2, level / 100)` over the int16 block the output
callback is about to hand the device.

1. **Not the ALSA mixer, and not the daemon.** `docs/rules/body-audio.md`: the
   USB card's mixer is decorative on this robot and the daemon's PipeWire
   volume acts on an empty graph. A body that "set the volume" through either
   would report success and change nothing, which is the failure this frame
   exists to end.
2. **Not at the write.** The speaker buffer holds up to `SPEAKER_HIGH_WATER_S`
   = 3 s. Scaling audio as it is written affects only audio not yet buffered,
   so the worst case is three seconds still playing at the old level — the
   console's broken feel again, just shorter. The callback is the only place
   where "the next block the device gets" and "the level right now" are the
   same instant.
3. **Not by dropping or padding samples.** A gain multiplies sample *values*.
   `playback.samples_played`, `clauses_played` and `text_played` (3.8) are
   built from a sample count and a device clock — amplitude appears nowhere —
   so the same reply at level 100 and at level 10 must produce **identical
   `playback` frames** and differ only in what the speaker got. That is a
   conformance assertion (section 9), not a note: implementing a fade the lazy
   way would silently make the body's heard-text estimate lie to the brain
   about what the user actually heard.

**Level 0 is silence, not mute.** `mute` (4.6) is the microphone and is a
different switch with a different owner (`brain/body/mute.py`). A body at level
0 is still listening, still sends `playback` frames, and still reports the run
it cannot be heard finishing.

**The body's filler sounds are under the same level**, and under it exactly
once: `sfx` clips go through the same speaker buffer and therefore through the
same one multiplication. Their per-family scales (`beep_volume`,
`chirp_volume`, `thinking_volume` — read at module import in the old app, so
changing one needed a restart) are runtime settings in v2's body and are
**balance between the families**, never a second copy of the level.

### 4.15 `conversation`

```json
{"type": "conversation", "ts": "…", "conversation": false}
```

**Added 2026-11-05 (task 363, body 0.8.14).** The conversation flag ALONE:
the value `gaze.conversation` carries (4.10, task 356) — `true` OPEN or
OPENING, `false` CLOSED, `null` the brain cannot say — on a frame that carries
no gaze. The brain's gaze relay sends it on any poll that put no stamped gaze
frame on a robot queue (perception's document refused as absent, unreadable,
malformed or stale, or fresh with nothing new): on the flag's EDGE within one
poll, and otherwise once per `BRAIN_GAZE_FLAG_HEARTBEAT_S` (default 1.0 s). A
fresh gaze frame still carries the flag itself and is never followed by a
second frame. With no robot client connected nothing is sent, and the next
client hears it on its first poll. It writes no row and moves no gaze counter.

**What the body does with it: a conversation note and nothing else.** No head
command, no gaze target, no hold, no tracker suppression, no gaze counter and
no change to the body's own gaze staleness. It must not ride a target-less
`gaze`: `target: null` is the release (4.10.2), which starts the head's
release path. The resting colour (decision 140) moves on the flag's edge
exactly as it does off a stamped gaze frame; a stale flag holds the mode, and
a reconnect, a `hello` or a `null` rests at the idle blue. A missing or
non-boolean `conversation` is refused and reads UNKNOWN. An older body
ignores the frame (invariant 12).

### 4.16 `sfx_levels`

```json
{"type": "sfx_levels", "ts": "…", "beep": 1.0, "chirp": 0.5, "thinking": 1.0}
```

**Added 2026-11-17 (brief 536, body 0.8.20).** The three family scales of the
body's filler sounds, the console knobs `robot.beep_volume`,
`robot.chirp_volume` and `robot.thinking_volume` (floats 0 to 4, default 1.0,
today's level). `beep` multiplies every filler sound; `chirp` the one-shot
chirps (ack, tool, clobber, reject, greeting, face lock, the mute cues);
`thinking` the thinking blips, the thinking intro and the ambient loop. They
are BALANCE against speech: `volume` (4.14) still scales everything once.

Absolute state: all three are sent whenever one knob changes, and re-pushed on
every v2 connect after `volume` (2.1 step 6, invariant 10). A value outside
0-4 is refused by the console route with 400 before a frame exists, and the
builder raises on one. The body records each field that is a finite number in
range and leaves a family whose field is not where it was (`volume`'s
fail-loud rule), then hands them to `SfxBanks.set_scales`, which re-renders the
banks off the output callback's thread. It reports what it holds on
`status.sfx_levels` (3.10). An older body ignores the frame (invariant 12) and
sends no `status.sfx_levels`, and the console says the knob is not applied.

### 4.17 `antennas`

```json
{"type": "antennas", "ts": "…", "present": false}
```

Added by brief 894 (body 0.8.34). Whether the robot's antennas are fitted, as
the console knob `body.antennas_present` holds it (default false). Absolute
state: sent on a knob write and re-pushed on every v2 connect after
`sfx_levels` (2.1 step 7). A non-boolean is refused by the console route with
400 and the builder raises on one; the body changes nothing on one. False: no
antenna target is sent (`set_target(antennas=None)`, the SDK's "leave them")
and no antenna motor is released at start or at a reconnect; the head, the
body yaw and every animation's head motion are unchanged. True: today's
behaviour, decision 236's right-antenna release included (issued once when
the antennas come back, since the start release was skipped). Until the frame
arrives the body holds its own `BODY_ANTENNAS_PRESENT` (default off). An older
body ignores the frame (invariant 12).

---

## 5. Invariants

Invariants 1 to 13 are v1 section 5, carried unchanged except where a numbered
note says otherwise. 14 to 18 are new in v2.

1. **Exactly one terminal `run_state` per run.** Unchanged. The stall watchdog
   still forces an abort after 120 s (`brain/turn/engine.py` `STALL_TIMEOUT_S`,
   `_on_stall`). A gate-dropped `chat.send` has no run and no `run_state`.
2. **Terminal states on the wire are `final`, `silent`, `aborted`, `error`.**
   Unchanged.
3. **Deltas are incremental, `seq` starts at 0 and increments by one per
   run.** Unchanged.
4. **A `silent` run has zero deltas.** Unchanged.
5. **Abort is authoritative.** Unchanged.
6. **Ordering within a connection is FIFO**, and in v2 `hello` precedes the
   converge push, which precedes everything else.
7. **Single-flight per session with a depth-1 queue.** Unchanged.
8. **Priority preemption.** Unchanged.
9. **Robot overflow aborts the run** — for the conversation frames only. See
   invariant 18.
10. **`mute`, `beeps`, `rest`, `volume` and `sfx_levels` are absolute state
    and are re-pushed on every connect.** Unchanged for the first three;
    `sfx_levels` joined them 2026-11-17 (4.16, v2 connections only); `volume`
    joined them 2026-09-15 (4.14, CHANGE-LOG) and is pushed on v2 connections
    only, because v1 has no such frame. `gaze` is not (2.1).
11. **The body will see runs it did not start.** Unchanged.
12. **Unknown frame types are ignored on both sides, unknown fields on every
    frame are ignored.** Unchanged, and it is what makes v2's additions to v1
    frames additions rather than breaks.
13. **What the body may assume.** Unchanged, plus: `hello` arrives before any
    other frame, on every connection.
14. **Every v2 frame carries `ts`**, ISO-8601 UTC with millisecond resolution
    and a literal `Z`, and it is the **sender's** clock. `gaze.frame_ts` is
    the one timestamp that is neither sender's nor receiver's: it is the
    camera's, relayed. (The epoch-seconds `ts` in perception's `faces.json` is
    a different document with a different, deployed parser, which does
    `float(payload.get("ts") or 0.0)` — `perception/faces_feed.py`. The two
    types are deliberate and must not be unified.)
15. **The brain identifies itself before the body speaks.** `hello` is first;
    a body that does not recognise `brain_id` closes without sending a frame
    (2.0).
16. **`target` and `hold` are mutually exclusive on one `gaze` frame.**
17. **A `hold` always ends.** TTL lapse, a `target`, or `hold: null` — and a
    hold whose connection dies still ends at its TTL. Nothing can extend a
    hold except a new hold frame.
18. **`gaze`, `pose`, `playback` and `sensors` are lossy by declaration.**
    They are never guaranteed delivery, never latch the overflow flag, and
    never abort a run (2.6).

---

## 6. v1's twelve ambiguities, answered

Each of v1 section 6's twelve gets a v2 answer or an explicit **unchanged,
because**. The heading says which.

**All twelve were checked against `docs/results/29-*.md` through
`docs/results/36-*.md` before being called open, and none of the twelve is
settled by any of those results:** 31 to 36 are Phase 4 perception results and
touch the `/robot` socket only in passing. Where a result or a piece of
Hexapod-brain code bears on one, it is cited in that answer. Where the answer
is "unchanged", the reason is given, because an unchanged that does not say
why is not an answer.

### 6.1 `session_reset` is not sent on the 04:00 daily reset — **ANSWERED: it is now sent by both, with a `reason`**

v1: `/web/reset` broadcast it; `reset_session` (04:00) did not, and "whether
the body is meant to learn about the daily boundary is not settled by the
code."

The asymmetry did not just survive the rewrite, it got sharper. In the Hexapod
brain the two paths are now **literally the same operation**:
`brain/scheduler/handlers.py` `boundary_handler` calls
`store.day_boundary(...)` and broadcasts nothing;
`brain/console/api.py` `POST /api/session/reset` — whose own summary string is
`"the 04:00 boundary, on demand"` — calls `store.day_boundary(...)` and then
`api.broadcast(frames.session_reset())`. One operation, two callers, one of
which announces it.

v2 answer: **both broadcast**, and the frame carries `reason`: `console` or
`daily`. The body needs the boundary for a concrete reason (4.9): it is the
one moment at which every `run_id` it holds is guaranteed dead.

One v1 sentence is retired with this: the boundary is no longer a delete.
`brain/scheduler/handlers.py`: "`Store.day_boundary`: a boundary, not a delete
(contract rule 1)." v1's "the day's turns are hard-deleted" described RRRobot.

### 6.2 A queued or coalesced `chat.send` can go un-acked — **UNCHANGED, because the alternative is a worse lie**

The mechanism is intact in the Hexapod brain (`brain/turn/engine.py`:
`QUEUE_AGE_CAP_S = 30.0`, `_coalesce`, the ack emitted from the drive path at
`engine.py:1796`, and the module docstring says it outright: "age cap drops
gets a terminal `run_state` and **no** ack; a coalesced turn […]").

Not settled by 29–36: `queue-age-cap` appears once in all of them, in results
30's vocabulary list, as a name and not a behaviour.

v2 answer: **unchanged**, and the reason is stated rather than left as an
omission. Acking a queued turn would require minting a `run_id` at queue time
and promising a terminal for it — which is ambiguity 10's problem made
universal, because a coalesce then has to un-promise one of two acked ids.
The honest shape is the one that exists: **"one ack per `chat.send`" is not a
rule of this protocol and never was**, and invariant 13 says exactly which
weaker promise the body may rely on. A v2 body times a send out after 30 s and
returns to idle, as the v1 Pi does.

### 6.3 `chat.abort` cannot cancel a queued run — **UNCHANGED, because the queued turn is one turn old and about to run**

Carried forward deliberately in the Hexapod brain and documented at the call
site: `RunEngine.abort`'s docstring, "A run id that is not this session's
active, non-terminal run does nothing and sends nothing (contract 3.2,
ambiguity 3: an abort naming a *queued* run is a silent no-op and that turn
still runs)."

Not settled by 29–36: the two `chat.abort` mentions there are about barge
*classification* (results 30), not about a queued run.

v2 answer: **unchanged**. The depth-1 queue holds at most one turn, at most
30 s old, and the body's own supersede path already replaces a queued turn by
sending a new one that coalesces with it — which is a cancel that works. A
cancel-the-queue path would add a second way to reach the same state and a new
terminal-without-an-ack case. If it is ever wanted, the shape is
`chat.abort` returning a boolean ack, and that is a v3 change because it adds
a reply where v1 promised none.

### 6.4 Malformed inbound JSON closes the connection — **ANSWERED: it is ignored, like every other unparseable frame**

v1: only `WebSocketDisconnect` is caught, so `receive_json` raising on a
non-JSON text message propagates out of the handler, and the close code is
Starlette's. Still true in `brain/body/server.py`'s receive loop.

Not settled by 29–36. (Results 34 has a `receive_json` finding — a contract
test that "blocked forever rather than failing" — but that is a test's
blocking read, not server-side parse failure. It is why section 9's tests
never do a bare blocking receive.)

v2 answer: **a text message that is not a JSON object is ignored, with a
warning log, and the connection stays up.** Invariant 12 already says unknown
types and unknown fields are ignored; a body that can send a malformed frame
can send an unknown one, and dropping the socket for one while ignoring the
other is an inconsistency with a much worse failure mode — the body reconnects,
re-sends, and loops. The one thing v2 does **not** do is reply: there is no
error frame on this socket in either direction, and adding one is a v3 change.

### 6.5 Keepalive is a library default, not a contract — **UNCHANGED, because the body's own timer is the honest answer**

Still true on both sides. `brain/app.py`'s `uvicorn.Config` sets `ws="auto"`
and `timeout_graceful_shutdown` and **no** `ws_ping_interval` or
`ws_ping_timeout`, so the interval remains whatever uvicorn's default is for
the implementation `auto` selected — and `auto` can change which one that is
(the comment at that call says so: "uvicorn 0.52 deprecates the named
implementation and will repoint it at websockets-sansio").

Not settled by 29–36: every keepalive and ping finding in results 30 is about
the **STT** socket on gx10-2, a different link, and must not be cited here.

v2 answer: **unchanged, and the gap is closed on the body's side instead.**
Pinning a ping interval in this contract would pin a library setting on two
implementations we do not both own. What v2 *can* promise is that the body
does not depend on one: the body sends `status` **every 5 s** (3.10), so a
dead link is detectable in at most ~10 s from the brain's `last_recv_at`
without any ping at all, and the body's own reconnect is driven by its socket
error, not by a missed pong. The result is that the keepalive question stops
mattering to either side, which is better than answering it.

### 6.6 Session ids other than `"reachy"` are only partly supported — **UNCHANGED, because the hard-wiring is gone but the producers are not back yet**

v1: the socket honoured `?session=` but `rest`, mood, the `mute` and `beeps`
console pushes and the wake chip's default were hard-wired to `"reachy"`.

The Hexapod brain fixed half of this and says so at the seam
(`brain/body/server.py`'s module docstring): "Here the turn frames follow the
socket's session properly; the ambient pushes have no producer yet in this
slice, so the note stands unchanged." The console's writes take a session
(`api.broadcast(frame, session)`), and one does not: `POST /api/session/reset`
broadcasts on the configured session by design, with the reason on the line —
the store's new day id is not the socket's session.

Not settled by 29–36: no result discusses session scope; results 31 B.6 only
notes that a live check ran "on `reachy`, his own session".

v2 answer: **unchanged**, with the note made precise rather than dropped.
`hello.session_id` (2.0) is the v2 addition that makes it *visible*: the body
logs the session it was joined to rather than the one it asked for, so a
mis-scoped deployment is a log line instead of a silence. A v2 body still ships
with one session and the plan has no second one; when Phase 6 wants two, the
work is to give the ambient pushes a session, and `hello` will already show
whether it was done.

### 6.7 `user_message_ack.client_msg_id` may be null for the robot's own turn — **PARTLY ANSWERED by the brain's own turn sources; the null case remains and is specified**

v1: the Pi always sends one, so that path is unexercised; turns injected from
the web without a `client_msg_id` produce a null-id ack the Pi cannot
correlate and ignores.

What has changed is where autonomous turns come from. The Hexapod brain's
presence path mints a **namespaced, non-null** id:
`brain/mind_loop/presence.py:469`, `client_msg_id=f"presence:{wake.row_id}"`
— recorded in `docs/results/35-arrival-floors-and-the-table.md` F.3: "`turn_for`
builds `Turn(trigger="presence", client_msg_id="presence:46130")` at priority
30 […] There is **no** dedupe on `client_msg_id`."

v2 answer: `client_msg_id` is **required on `chat.send` from a v2 body** (the
schema's `x-emitter-required`), so the body's own turn always correlates.
A null-id ack is still possible and still means "a turn you did not send", and
the v2 rule for it is explicit where v1 left it implied: **an ack whose
`client_msg_id` is null, or is one the body has no pending send for, is
ignored — it is not an error and it does not clear any pending send.** The
namespaced form above is why a v2 body must ignore rather than match
loosely: `presence:46130` is a real id belonging to nobody on this socket.

### 6.8 `rest.reason` has no closed vocabulary — **UNCHANGED, because it is a label for a human and closing it would cost a real cause**

Still whatever string the caller passed. Not settled by 29–36 — nothing in
those results touches the rest tracker.

v2 answer: **unchanged, deliberately, and now contrasted with the one field
v2 does close.** Section 3.2 closes `chat.abort.reason` because it is the
*body's* field, it has five call sites, and an unlabelled abort was costing
`why.py` a real cause on real rows. `rest.reason` is the opposite case: its
callers are the engine's own triggers and gates, its set grows every time a
gate is added, and nothing reads it as a decision — the body passes it through
as a string. Closing it would mean either a lossy mapping or a contract change
per gate. The observed set in 4.8 stays what it is: a list from reading call
sites, not a definition.

### 6.9 `wake.kind` is not validated — **ANSWERED by deletion: there is no `wake` frame on this socket, and no producer either**

v1: `WakeReq.kind` is a free string with a comment listing four values.

Two facts, either of which settles it. First, the route does not exist:
`docs/results/31-head-perception-slice-1.md` B.3.9, "The wakes: decided by
B.2, recorded here, **delivered nowhere**" — "Rules 7's port note re-derives
RRRobot's `POST {REACHYD_URL}/v1/wake` to 'the store or socket'. There is no
such path in this brain today […] **No HTTP wake route.** […] No wake, no turn
injection." Second, nothing builds the frame: `grep -rn 'frames\.wake(' brain/src`
finds the builder's own `return` and no call site.

v2 answer: **`wake` is not a robot frame** (section 8). The question of
validating a field on a frame that nothing emits and nothing reads does not
arise. Its wire shape is frozen unchanged for the console (section 7), and its
`kind` enum is carried into the schema as the four commented values, still
unvalidated by any producer, because there is no producer.

Do not confuse this with perception's wake `kind`, which **is** closed and
does have a vocabulary — `arrival:<name>` and `unknown:<pid>:dwell`, bounded
by `NAME_RE` and `PID_RE` (`docs/results/35-arrival-floors-and-the-table.md`
F.2). Different field, different surface, not this protocol.

**And the positive form, which is what actually closes this.** It is not only
that no route exists from the body; it is that **a route exists and it is not
this one.** Since task 35 Part F the wake vocabulary reaches the model through
**the brain's own ledger consumer** — perception appends a `wake` row, the mind
loop's presence consumer reads it, and `presence.turn_for` renders it into a
turn at priority 30 (results 35 F.2, F.3). A wake therefore never crosses this
socket in either direction, and a v2 body that wanted to raise one would be
asking the wrong component. The frame's absence here is not a gap waiting to be
filled.

### 6.10 The queued-turn `run_id` is minted before any frame mentions it — **UNCHANGED, because invariant 13 already names the exception**

Still true: a `run_state` with reason `queue-age-cap` can be the first and only
frame for an id the body has never seen. Not settled by 29–36.

v2 answer: **unchanged**, because it is 6.2's mechanism seen from the other
end and has the same answer. A v2 body must not require an ack before a
terminal. This is not an unstated assumption: invariant 13 carries the
exception in its own sentence, and section 9's consumer test for `run_state`
includes a terminal for an unknown `run_id` as a case that must be handled
without error.

### 6.11 The stall watchdog produces `aborted`, not `error` — **UNCHANGED, because `aborted` is the true statement**

Still true in the Hexapod brain: `STALL_TIMEOUT_S = 120.0`, and `_on_stall`
calls `self.abort(session.session_id, run.run_id, reason="stall-timeout")`
(`brain/turn/engine.py`), so the wire state is `aborted`. Not settled by
29–36: `stall-timeout` appears once in all of them, in results 30's vocabulary
list.

v2 answer: **unchanged**, and the v1 note's framing is corrected rather than
carried. v1 called this an ambiguity because a constant's comment said
"force-ERROR" and the code aborts. The code is right and the comment is wrong:
`error` on this wire means "the provider failed and `reason` carries its
error text", and a provider that has simply said nothing for 120 s has not
failed in that sense. `why.py` already maps `stall-timeout` to
`WHY_WATCHDOG`, which is where the distinction is actually needed. The body's
behaviour is identical either way — both terminals mean nothing more will be
spoken for that run — except that on `error` with nothing yet spoken the v1 Pi
voices a canned fallback line, which is precisely the thing that should **not**
happen after a 120 s silence.

### 6.12 Whether `assistant_delta.text` may contain the `SAY:` marker or reasoning — **ANSWERED: no. In v2 the text is plain, and this is what makes it so**

v1 could not settle it from the emitter alone: the structured path strips
reasoning, direct voice turns stream verbatim after the head-hold classify,
and the head-hold flush at finalize means a run can emit its first delta only
at finalize.

Not settled by 29–36 — and results 33 says why it was always going to be
Phase 5's: "The pushed `gaze` frame at 10–15 Hz and the head hold are
**Phase 5's**" (33, Part B.3), and "C.3's person sequences still wait on
Ryan's head-hold choice" (33:583).

v2 answer, in three parts:

1. **`assistant_delta.text` is plain.** No `[EMOTION:x]`, no other inline body
   tag, no `SAY:` marker, no reasoning. 6.6 moves tag parsing to the GX10 and
   5.1 gives it a frame (`emotion`, 4.12).
2. **The stripping already exists and is not new work.** The brain's voice
   path strips `SAY:` at the head of a reply and carries a partial `[EMOTION:`
   across a delta boundary before matching
   (`brain/gateway_voice/session.py:325-331, 2002-2015`). v2 moves that strip
   to before the frame is built rather than after it is received, which is
   the only change.
3. **It closes a defect class, not just a question.** A tag split across two
   deltas matched neither and was spoken as prose — run `rc6c907da4b13`, "the
   robot said 'EMOTION focused' out loud — three times in one reply". A tag
   that never goes on the wire cannot be split by a delta boundary.
   `bench/30/gx10-1/tag_split_prevalence.py` estimates how often it happened
   and is careful to call itself a reconstruction and not a record.

The second half of v1's ambiguity 12 is **unchanged, because it is a fact
about latency and not about content**: a run can still emit its first delta
only at finalize, so **the body must not assume the first delta arrives
promptly**, and must not use delta arrival as a liveness signal. That sentence
is invariant 13's territory and stays in force.

---

## 7. What does not change

Stated here so a reader does not have to infer it from an absence.

1. **The voice protocol's wire shapes.** `docs/contracts/voice-protocol-v1.md`
   is untouched by v2: binary PCM16 16 kHz up, JSON control both ways, 24 kHz
   PCM down, `partial` / `final` / `turn_end`, `tts` / `tts_cancel` /
   `commit`, `audio.start` / `audio.end` / `audio.cancelled`, `barge_in`, and
   the `error` codes. What Phase 5 changes about voice is **topology and who
   decides**, not the wire: one duplex socket instead of one STT socket plus
   one per TTS run, continuous microphone during playback, and the barge-in
   and echo gates moving to the gateway (5.2, slice 3). The `playback` frame
   (3.8) is on *this* socket, not that one.
2. **The token on `/robot`.** Unchanged from task 10 Part B: the same carriers
   (`Authorization: Bearer`, `?token=`), the same `hmac.compare_digest`, the
   same "no token configured accepts everything", and the same refusal shape —
   accept, then close `4401`, no frame. `hello` is **in addition to** the
   token and does not replace it: the token says the body may connect, `hello`
   says which brain answered (2.0).
3. **`session_reset`'s wire shape.** Still a frame with a `type` and now a
   `reason`; the addition is a field, not a redesign, and invariant 12 makes
   it compatible in both directions. Its *coverage* changes (6.1).
4. **`wake`'s wire shape.** `{type, kind, source}` with the same four `kind`
   values, unchanged. What changes is its delivery: it is not a robot frame
   (6.9, section 8). See the note in section 8 about the tension this resolves.
5. **The hub, the queues and the overflow rule** for the conversation frames,
   and the guaranteed delivery of `run_state`.
6. **`?session=` and the `"reachy"` default.**
7. **Everything in v1 sections 3.1 and 3.3** (`chat.send`, `chat.overheard`)
   except the added `ts`.

---

## 8. What v2 drops from v1, and the evidence

The rule (task 37 Part A.3): **a frame that neither side emits is not in the
contract.** A v1 frame does not survive into v2 merely because it was there;
it survives if something produces it *and* something on the body consumes it.
Four v1 robot frames fail that test. Each is checked in both directions, with
the command.

The producer greps were run in `/home/ryan/Repos/Hexapod`; the consumer greps
in `/home/ryan/Repos/RRRobot`, read-only, which is the only body that has ever
existed. The body's whole frame dispatch is one function,
`BrainTransport._on_frame` (`robot/src/rrrobot/brain_bridge.py:247-335`); it
has a branch for eight types and a fall-through comment for the rest, and
`brain_bridge.py:335` is that fall-through.

| frame | producer | body consumer | verdict |
|---|---|---|---|
| `user_message` | `brain/turn/engine.py:1801` | none | dropped from the robot socket |
| `tool_call` | `brain/turn/engine.py:2644` | a sound cue only (`brain_bridge.py:266-275` → `on_tool_call`) | dropped from the robot socket |
| `speaker_relabel` | `brain/turn/engine.py:1086`, `brain/console/api.py:1290` | none | dropped from the robot socket |
| `wake` | **none** | none | dropped from the robot socket; fails in both directions |

The commands:

```
# producers, in /home/ryan/Repos/Hexapod
for f in user_message_ack user_message assistant_delta tool_call run_state \
         mood mute beeps rest speaker_relabel session_reset wake; do
  echo "$f -> $(grep -rn "frames\.$f(" brain/src/ | wc -l)"
done
# -> wake is the only 0; grep -rn 'frames\.wake' brain/src tests finds the
#    builder's own return and three test call sites, no production call site.

# consumers, in /home/ryan/Repos/RRRobot
grep -rn '"user_message"\|"speaker_relabel"\|"session_reset"\|"wake"' robot/src/
# -> six hits, none of them a frame handler: brain_bridge.py:92 is a docstring
#    listing rest events, and eyes.py:220/236/402, main.py:674 and
#    motion/voices.py:673 are the rest event named "wake", a different thing.
sed -n '247,335p' robot/src/rrrobot/brain_bridge.py
# -> branches for exactly: user_message_ack, assistant_delta, run_state,
#    tool_call, mood, mute, beeps, rest. Nothing else.
```

Each verdict in prose:

* **`user_message`** — the brain builds it; no body has ever read it. It is
  the console's transcript row. Dropped from the robot socket, kept in the
  family (`x-robot-socket: false`) so the console keeps working.
* **`tool_call`** — its only body consumer is `on_tool_call`, which plays the
  floppy-seek sound. 5.1 and 6.6 move "the choice of when to play a filler
  sound" to the brain, where it becomes `sfx` (4.12). So the v2 body has no
  `tool_call` consumer by design, not by accident. The proposal's own
  sentence is honoured exactly: "`tool_call` with `camera_look` stays an
  example in the contract, not a frame."
* **`speaker_relabel`** — two producers, no body consumer, ever. It is the
  console's. And v2 has less use for it on the body than v1 did, because
  `chat.bind` now carries the epoch (3.4).
* **`wake`** — the only frame that fails in **both** directions. Nothing in
  the Hexapod brain emits it, and results 31 B.3.9 says why: there is no
  `/v1/wake` route in this brain at all, "No wake, no turn injection." No body
  has ever read it. It is a console chip.

**Two notes on the brief this contract was written from, because both are
places where a reader would otherwise think this document disagreed with it.**

1. **A.4 and A.3 conflict on `wake` and `session_reset`, and the conflict is
   resolved by separating shape from delivery.** Task 37 A.4 lists
   `session_reset` and `wake` under "what does not change"; A.3's deletion
   rule would drop both, since neither has ever had a body consumer. This
   document keeps both **shapes** frozen (section 7 items 3 and 4), which is
   what A.4 protects, and applies A.3 to **delivery**: `wake` leaves the robot
   socket because nothing produces it either, and `session_reset` stays
   because v2 gives it a real body consumer and a real producer on both
   boundary paths (4.9, 6.1). The planning session should say whether it
   agrees; it is a contract decision and it is named here rather than made
   silently.
2. **The proposal names the body-to-brain frame `head_pose`; 5.1 and the task
   37 brief name it `pose`.** This document uses `pose` (3.5), the brief being
   authoritative, and records the alias so a reader of the proposal is not
   left looking for a frame that is not there.

The two v1 web-only frames, `inner_voice` and `iv_proposal`, are unchanged:
they were never on the robot socket and still are not. v2 keeps them in the
schema for the same reason v1 did — so a conformance test can assert their
absence.

---

## 9. Conformance tests

`tests/contract/test_body_protocol_v2.py`, on task 23's precedent for the
console API (`tests/contract/test_console_api.py`): the frame table is
**transcribed** into the test rather than read out of the schema, for the
reason `tests/contract/test_store.py` gives about `LEDGER_SOURCES` — a test
that reads the value it is checking asserts nothing — and a meta-test then
proves the transcription and the schema agree in both directions.

**Every frame in the schema has a producer test and a consumer test.** The
producer is the side that builds the frame; the consumer is the side that acts
on it. Both reference implementations live in the tree and are what the test
drives:

| side | module | role |
|---|---|---|
| brain | `brain/body/v2.py` | builders for the fourteen outbound frames, the parser for the eleven inbound ones, and `reaches_robot_socket()` |
| body | `body/src/body/frames.py` | builders for the eleven inbound frames and `BodyState`, the parser for the fourteen outbound ones |

Neither module is imported by anything that runs today: `brain/body/__init__.py`
does not list `v2`, and the `body` package has no entry point. Adding them
changes no running process (section 10).

The tests, by kind:

1. **Producer, per frame.** Build it with the real builder; validate against
   the schema's root `oneOf`, its per-type `$defs` entry, and its
   `x-emitter-required` list.
2. **Consumer, per frame.** Feed it to the real parser on the other side and
   assert the observable effect — not that it "did not raise". A `gaze` hold
   sets the hold and suppresses the local tracker; a `beeps(false)` makes the
   next `sfx` a no-op; a `session_reset` clears the run buffers; a `hello`
   with the wrong `brain_id` refuses.
3. **The deletion rule.** `reaches_robot_socket()` is false for all six
   `x-robot-socket: false` frames and true for the fourteen; and the schema's
   `outbound` enum and the transcribed table are equal as sets.
4. **Seen to fail, both ways.** Every assertion above is run once against an
   input that must fail it, and the failure is asserted — a `gaze` carrying
   both `target` and `hold`, a `chat.abort` with a reason outside the closed
   set, a `chat.bind` with no `speaker_epoch`, a frame missing an
   `x-emitter-required` field, a `ts` without milliseconds, a `volume` outside
   0 to 100, and a `user_message` offered to the robot socket.
5. **Orthogonality, for `volume` (4.14).** The same reply fed at level 100 and
   at level 10 produces identical `playback` frames — same `samples_played`,
   same `text_played`, same `position_source` — and differs only in the bytes
   the speaker received. It is an assertion and not a note because a gain
   implemented by dropping or padding samples would pass every other test in
   this list and quietly corrupt 3.8.

No test does a bare blocking `ws.receive_json()`: results 34 records a contract
test that "blocked forever rather than failing" on exactly that shape.

---

## 10. What v2 needs restarted

**Nothing, for Part A.** The contract, its schema and the two reference
modules are new files. `brain/body/__init__.py` does not import
`brain/body/v2.py`, so the running brain does not load it; the `body` package
has no entry point and nothing runs it. No dependency is added to any
`pyproject.toml`, so the shared workspace `.venv` the live brain serves from
is untouched.

v2 becomes live when the v2 server path is wired and the brain is restarted on
a clean tree, by its unit, once, with the commit named — which is a later
step and a publish, and is the orchestrator's.

---

## 11. Source index

| frame | direction | brain side | body side | v1 section |
|---|---|---|---|---|
| `chat.send` | body to brain | `brain/body/server.py` `dispatch` | `brain_bridge.py:144-168` | 3.1 |
| `chat.abort` | body to brain | `dispatch`; `brain/turn/why.py` | `brain_bridge.py:169-177`; `audio_coordinator.py:1539,1570,1722-1731` | 3.2 |
| `chat.overheard` | body to brain | `dispatch` | `brain_bridge.py:178-187` | 3.3 |
| `chat.bind` | body to brain | `dispatch`; `bind_speaker` | `brain_bridge.py:188-196` | 3.4 |
| `pose` | body to brain | new; read by perception | new | — (proposal, `head_pose`) |
| `touch` | body to brain | new | new | — (5.1) |
| `imu_event` | body to brain | new | new | — (5.1) |
| `playback` | body to brain | new; read by the voice gateway | new | — (5.1, 5.2) |
| `sensors` | body to brain | new | new | — (5.1) |
| `status` | body to brain | new | new | — (6.6, task 37 B.2) |
| `hello` | brain to body | new | new | — (5.1) |
| `user_message_ack` | brain to body | `brain/turn/engine.py:1796`, `:586` | `brain_bridge.py:249-253` | 4.1 |
| `assistant_delta` | brain to body | `brain/turn/engine.py` | `brain_bridge.py:254-260` | 4.3 |
| `run_state` | brain to body | `brain/turn/engine.py`; `STALL_TIMEOUT_S`, `_on_stall` | `brain_bridge.py:261-265` | 4.5 |
| `mood` | brain to body | `brain/body/server.py` `ConvergeState` | `brain_bridge.py:276-291` | 4.6 |
| `mute` | brain to body | `ConvergeState`; `brain/console/api.py` | `brain_bridge.py:292-302` | 4.7 |
| `beeps` | brain to body | `ConvergeState`; `brain/console/api.py` | `brain_bridge.py:303-316` | 4.8 |
| `rest` | brain to body | `ConvergeState` | `brain_bridge.py:317-334` | 4.9 |
| `session_reset` | brain to body | `brain/console/api.py:1331`; **new**: `brain/scheduler/handlers.py` | new consumer | 4.11 |
| `gaze` | brain to body | new; emitted by perception | new | — (proposal) |
| `look_at` | brain to body | new | new | — (5.1) |
| `sfx` | brain to body | new | new | — (5.1) |
| `emotion` | brain to body | new | new | — (5.1) |
| `base_state` | brain to body | new | new | — (5.1) |
| `user_message`, `tool_call`, `speaker_relabel`, `wake` | not on this socket | see section 8 | none | 4.2, 4.4, 4.10, 4.12 |
| `inner_voice`, `iv_proposal` | web-only | `hub.broadcast_web` | never received | 4.13 |

An Inner Voice run's ORDINARY frames (`assistant_delta`, `emotion`, `sfx`,
`look_at`) are also never received by the body, and the reason is not this
table: `Hub.broadcast` iterates the clients registered under the run's
session id, the IV proposer runs on its own session (`reachy-iv`) and no
robot client registers there, so the broadcast loops over an empty list.
That isolation is load-bearing (a robot client on that session would speak
the proposal aloud) and it rests on a registration that nothing asserts;
a brain-side counter that reads "sent" for such a run counts frames handed
to nobody (results 40 Part F, 2026-09-17: a `thinking` run on `reachy-iv`
read `sent 2` with nothing on the socket, proved by the body's sfx banks
carrying no `tool` key across three tool calls). Recorded 2026-09-17 20:31Z; the
assertion and the counter's split into sent and no-robot are the Phase 4
next-slice list's.

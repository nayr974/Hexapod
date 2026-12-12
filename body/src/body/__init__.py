"""body: the thin Reachy CM4 app.

REWRITE-PLAN.md section 4.

0.8.35 (brief 966, 2026-12-12) -- BOTH ANTENNAS RUN.

  Decision 413 (Ryan: "both antennas should run") ends decision 236: the new
  antenna servos are fitted and answer. `BODY_RIGHT_ANTENNA` unset now means
  ON: the right antenna is driven like the left, its torque is never
  released, and every target's right slot carries the voices' own right
  target, not `sdk.RIGHT_ANTENNA_HOLD_RAD`. `BODY_RIGHT_ANTENNA=0` still
  takes it offline exactly as 0.8.23 did. Antenna order in every target is
  (left, right): `CH_ANT_LEFT` then `CH_ANT_RIGHT`.

0.8.34 (brief 894, 2026-12-07) -- THE BODY RUNS WITHOUT ITS ANTENNAS.

  Ryan runs the robot with both antennas out while they are replaced. The
  console's `body.antennas_present` (default false) reaches the body as the
  v2 `antennas` frame (4.17, converge step 7); `BODY_ANTENNAS_PRESENT`
  (default off) holds until it arrives. Absent: no torque release at start
  or at a reconnect, every pose is sent with `antennas=None`, the head is
  unchanged. Present: today's behaviour, decision 236's included. And a
  motion fault is counted every time but LOGGED at a rate: the first, the
  second, then one line a minute with the count (`FAULT_LOG_EVERY_S`).

0.8.33 (brief 840, 2026-12-05) -- THE HEAD MOVES WHILE IT SPEAKS, ON ITS POSE.

  Ryan: "the robot's head no longer seems to move when it's talking". The
  speech wobble was never fed in this package: `MovementManager.
  set_amplitude_source` had no caller from the lift (task 38 D.1) to 0.8.32,
  so `SpeechWobbleVoice` read 0.0 on every reply (`wobble_amp=0.000` on the
  Pi's `vector-motion` line through every reply on 2026-12-06). `BodyShell`
  now wires `AudioService.speech_amplitude`: `SpeakerBuffer.speech_level`, the
  RMS of the speech where it is handed to the device (filler and cues never
  count), the old app's `HeadWobbler` numbers (x3, EMA 0.3, decay 3/s), zeroed
  on a clear and on close. And the wobble no longer pulls toward neutral: it
  puts nothing on the bus, and `_tick` adds its roll sway (0.15 rad x level,
  0.48 Hz) and height bob (8 mm x level, 1.27 Hz) to the integrator's output
  before the send limiter, so the mood's or an emotion's pose is the base it
  moves about and the base is what is sent once the level is 0. Roll and
  height only: pitch and yaw are what `moving` reads (brief 469). No pose, no
  weight and no wire frame changes. One journal line per stretch of speech
  motion (`speech-motion:`, what the head was sent).
  `tests/rules/test_840_the_head_moves_while_it_speaks.py`.

0.8.32 (brief 675, 2026-11-28) -- A DRY THAT ENDS ON A BLOCK BOUNDARY IS COUNTED.

  `SpeakerBuffer.pull` counted a speech underrun only off a PARTIAL fill, so
  speech that ran out exactly on a 512-sample block (a full block, then a
  block of nothing) and resumed later in the same utterance read 0. The empty
  block after a full speech block is now held as a dry like a partial fill:
  counted in `underruns` and `underruns_speech` when the same utterance's
  speech follows, dropped uncounted at the utterance's end.

0.8.31 (brief 662b, 2026-11-28) -- A TAG AT THE END OF A REPLY STILL PLAYS.

  At a reply's drain the anchored expressions it reached FIRE: an anchor at
  or before the reply's length (`received_samples`) names audio that played,
  though the drain is declared with the device position still short of the
  last sample by its latency, so a trailing `[EMOTION:x]` was dropped on
  every reply since task 40 (2f75fcfe). Only an anchor past everything
  received is dropped, counted as `past_end`; a cancel still drops. And the
  `first_in_room` instrument: `playback` and `speaker_report` carry
  `first_in_room_ms`, the mic's first block 10 dB over its level in the
  200 ms before the first speech sample's DAC time (ADC against DAC on
  PortAudio's clock), levels only, null when no rise is seen -- the capture
  is the array's firmware echo-cancelled signal.

0.8.30 (brief 655, 2026-11-26) -- THE BODY REPORTS WHAT ONLY THE PI SHOWED.

  The v2 `status` frame gains six optional objects (contract 3.10):
  `motor_detail`, each motor's hardware error flags as the daemon's API
  gives them -- its `/logs/ws/daemon` stream, read by `motion/motors.py`,
  since the SDK client exposes none and the daemon only logs them; no
  temperature, which it does not expose; no packet on the motor bus --
  and `touch_detail` (the switch and counters), `emotion_detail`,
  `eyes_detail` (no longer local only), `tone_detail` (`SfxBanks.pick` now
  records the clip it played), and in `motion_detail` the frozen-head watch,
  the send limiter's episodes and body-follow's counters. Same 5 s rate.
  Nothing moves differently.
0.8.29 (brief 652c, 2026-11-26) -- THE SIDE OF A VOICE IS NAMED IN WORDS.

  Docstring only: `AudioService.maybe_send_sensors` said `doa_deg` was "in
  the head frame, positive left"; the body sends the array's angle with no
  sign change, 0 to 180 with 90 ahead, and brief 652c proved BELOW 90 is the
  robot's left (`90 - doa_deg` positive left; contract 3.9). No behaviour
  changes; the wheel does, so the version moves.
0.8.28 (brief 642, 2026-11-26) -- THE BODY TURNS WITH THE HEAD.

  Decision 242: "I would like the body to start turning sooner so I can
  follow a person walking past." `BodyFollow.pursue`: while a target is live,
  once the head's commanded yaw is `TURN_START_DEG` (25) off the body's SENT
  yaw (`MovementManager.get_commanded_body_yaw`, bound beside the head's)
  the body is aimed at where the head is going -- the head plus the target's
  own angular speed (`GazeConsumer.target_rate_rad_s`, off the targets
  perception builds from the measured head) times `LEAD_S`, half the body
  spring's lag -- and keeps turning until that is inside the 5 deg dead
  zone. Spill and the spill-versus-follow arbitration are gone (spill read
  the demand from the body's zero, the 65 deg bound holds the head against
  where the body is, and a sticky follow target on the far side out-ranked
  it); the 5 s consensus stays for a still target 5 to 25 deg off. The
  limiter's relative-yaw line on the head opens at INFO and warns once only
  when the head stays on the bound past `bodyfollow.HOLD_S` with no body
  turn following. `tests/rules/test_642_the_body_turns_with_the_head.py`.
0.8.27 (brief 639, 2026-11-25) -- THE POSE FRAME CARRIES WHERE THE HEAD IS.

  On 11-25 perception built a face's direction from the pose the body SENT;
  with the head frozen the gap between sent and actual was added into the
  gaze target every frame and the target walked to the limits. The `pose`
  frame now carries `measured` beside the sent pose: the daemon's forward
  kinematics of the joints (`get_current_head_pose()`, published at 50 Hz
  by its control loop), read when the frame is built
  (`MovementManager.get_measured_head`, `headframe.head_angles_from_matrix`),
  in contract degrees with its `ts` and `age_ms` (`pose_out.MEASURED_LAG_MS`,
  half a control period). Null when the head cannot be read. Counts on
  `/status` `pose_out.measured`. Perception's half is
  `perception/body_pose.py` and `perception/gaze.py`.
  `tests/rules/test_639_gaze_works_from_where_the_head_is.py`.
0.8.26 (brief 637, 2026-11-25) -- A DOZE IS NOT THE NIGHT'S SLEEP.

  The brain's `rest` frame now carries `sleep`, how far under the resting
  line (`RestScalar.sleep_depth`). `RestingVoice` shows a daytime doze (under
  `DEEP_SLEEP_AT` 0.4, a deliberate duplicate of the brain's `REST_DEEP_AT`)
  at `DOZE_POSE_FRAC` 0.5 of the sleep pose with no post-sleep antenna
  surrender, and the full pose from deep sleep, eased between at 0.05/s. A
  wake trigger out of deep sleep rouses slowly (`ROUSE_GROGGY_S` 6 s) and
  does not flinch; a self-wake (`rested`) and a doze's wake as before. No new
  writer: the pose still goes through the voices and `SendLimiter`; the right
  antenna stays offline (decision 236). A frame with no `sleep` (an older
  brain, the connect push) shows the full pose as before.

0.8.25 (brief 629c, 2026-11-25) -- THE LAST BOUND BEFORE THE SDK.

  Ryan: "the robots head is jerking around quite a bit, I feel like our
  movement limit / safety is missing". 0.8.21 bounded a pose only inside the
  integrator; a writer past the springs, a head yaw far from the body and a
  pose the daemon's IK refuses all reached `set_target`. `motion/limiter.py`'s
  `SendLimiter` now runs on every tick after every voice and `_assemble_pose`
  sends only its output: per-axis position bounds (the channels' soft limits,
  head tx/ty within 10 mm), head yaw within 65 deg of the body (the IK's
  `max_relative_yaw`), head height held under the measured workspace
  (`motion/workspace.py`, from the Pi's own IK, `tools/head_workspace_table.py`),
  and per-channel speed (`rate_limit`; the head-speed budget's 61.25 deg/s on
  head yaw and the antennas unless leased) and acceleration (`rate_limit /
  DT_MAX`). The pose reported as commanded (`pose` frame, body-follow) is the
  pose sent. `FollowWatch` compares the sent head with the measured one and
  logs one WARNING per episode of a head that does not follow. Both on
  `/status` `motion_seam.send_limiter` / `head_follow`. The held mood posture
  stays out (629r). `tests/rules/test_629c_the_send_limiter.py`.

0.8.24 (brief 629r, 2026-11-25) -- THE HELD MOOD POSTURE IS REVERTED.

  Ryan, on 0.8.23: "The robot just jerked quickly to an unexpected pose and
  is now stuck looking up and right when a [EMOTION:happy] tag was used".
  Until the cause is fixed (brief 629c) `MoodVoice` holds no posture
  (`voices.HOLD_MOOD_POSTURE` is False): no `ForceBus.offset` on any channel,
  no damping modulation, no breathing pace. The arrival gesture on a tag
  change plays as on 0.8.21. Kept: the right antenna offline (629b,
  `BODY_RIGHT_ANTENNA`), the frame's valence and arousal reaching
  `set_mood`, and everything brain-side of 629.
  `tests/rules/test_629r_the_held_mood_posture_is_reverted.py`.

0.8.23 (brief 629b, 2026-11-25) -- THE RIGHT ANTENNA IS OFFLINE.

  Decision 236 ("the right antenna is not moving at all. Let's take it
  offline for now"; the daemon logs its 'Overheating Error' once a second).
  With `BODY_RIGHT_ANTENNA` unset or 0 (the default) the body releases that
  motor's torque alone (`ReachyMini.disable_motors(ids=["right_antenna"])`)
  in the start assert, after its global `enable_motors()`, and again when the
  motion sends come back after failing (a daemon reconnect); and every target
  it sends carries one held value in the right slot (`sdk.RIGHT_ANTENNA_
  HOLD_RAD`, 0.0) -- the SDK takes both antennas or neither -- so the mood
  posture, the gestures, the doze and the wake drive the left antenna and the
  head only. A refused release is a `/status` field (`motion_seam.
  right_antenna`), never an error. `BODY_RIGHT_ANTENNA=1` brings it back.

0.8.22 (brief 629, 2026-11-25) -- THE BODY HOLDS A POSTURE FOR THE FELT MOOD.

  Decision 231 ("more noticable"). The `mood` frame's valence and arousal,
  read and dropped until now, and the dominant tag's strength set a posture
  (`voices.mood_posture`): head height up to 15 mm and a lean up to 12 mm
  either way, pitch up to 2.6 deg (decision 185's 3-degree band), the pace
  of breathing (0.6x to 1.4x) and of idle motion (head damping 0.85 to 1.25),
  and a small mirrored antenna lift or droop (0.25 rad, never harder on the
  right: decision 226). `MoodVoice` holds it continuously as an equilibrium
  offset (`ForceBus.offset`) under every other voice, eased over 3 s, faded
  by the rest depth, suppressed by a park, and eased back to none after 45
  min with no frame. No roll. The arrival gesture on a tag change stays.

0.8.21 (brief 591, 2026-11-22) -- THE LAST BLOCK OF A REPLY IS NOT AN UNDERRUN.

  `SpeakerBuffer.pull` counted every partial fill at once, and a reply's last
  device block is a partial fill (its final samples, then zeros), so most
  replies read `underruns_speech: 1` with nothing dry inside them. A partial
  fill is now held and counted only when the same utterance's audio follows
  it -- a dry speaker between the reply's first and last frame. A new
  utterance (`arm_first_speech`), `clear` and `close` drop a held one. The
  journal line keeps the partial fill's own instant. `bench/591/`.

0.8.20 (brief 536, 2026-11-17) -- THE CONSOLE SETS THE LEVEL OF THE BEEPS.

  Decision 199: Ryan wants the beeps lower against the other sound, and the
  per-family balance (`SfxBanks.set_scales`) had no caller. Contract 4.16's
  `sfx_levels` frame (`beep`, `chirp`, `thinking`, each 0-4) is recorded by
  `frames.apply` (a field that is not a number in range leaves that family
  alone) and handed to `set_scales` by the audio service; the brain re-pushes
  it at every v2 connect after `volume`. `status.sfx_levels` (3.10) reports the
  scales the banks hold, absent with no audio, and a change of them is a
  status "change". An older body ignores the frame (invariant 12).

0.8.19 (brief 475, 2026-11-13) -- A MOOD ARRIVES AND FADES; THE BODY HOLDS NOTHING.

  0.8.18 took the motion out of a held mood and left its STATIC pulls held
  for good, so a mood whose spec cocks the head (curious's roll 0.15,
  thinking's 0.40) was a head tilted for as long as the mood lasted
  (decision 184: "the robot's head is now tilted right basically 100% of the
  time"). `MoodVoice` now holds nothing: a change of the dominant mood tag
  plays the spec once as a low arrival (`AMBIENT_SCALE`, still no
  `OscillatingPull`) under a reactive emotion's own decay -- a private
  `EmotionState` bumped at the change, the spec's `half_life_s`, pruned at
  `PRUNE_THRESHOLD` -- and then contributes zero until the tag changes
  again; a refresh of the same mood plays nothing. The 40-min stale fade is
  gone with the hold. 467's `mood_emotion` occasions are the reactive
  `[EMOTION:x]` path's and are unchanged.

  THE RULING (decision 185: "Any peristing pose needs to be subtle"). The
  head stayed tilted with the mood pushes "off" because the brain's converge
  push sends the mood on every connect (`REACHYD_MOODPUSH` is read by nothing
  in the brain), so the restarted body held `thinking` at 0.31 rad -- the
  17.75 deg live read, reproduced by `tests/body/motion/test_475_level_at_rest.py`.
  Two more changes: ONE DECAY PER ACTIVATION -- an emotion re-sent while live
  plays (its intensity rises, its gestures restart) but decays onto its first
  activation's end (`EmotionState.ends` / `rebumped`) instead of restarting
  the hold; a single send decays exactly as before. And `/status`
  `pose_out.head_pulls`: each voice's weight and target on head roll and
  pitch at the manager's last probed tick (one in 25), bounded JSON.

0.8.18 (brief 470, 2026-11-13) -- A MOOD IS A POSTURE, NOT A MOTION.

  `MoodVoice` evaluated the WHOLE `EMOTION_SPECS` entry for the held mood,
  oscillating pulls included, and since `BRAIN_MOOD_ON_CHANGE=1` (452) the
  mood was refreshed for good, so a mood whose spec oscillates was a wobble
  that never ended (decision 179: "it looks at it's taret and wobbles on a
  exact 3hz frequency"; the mood held was curious 0.344, a 0.2 Hz head-roll
  sway). Decision 180: "The emotions were to decay". The held mood now
  contributes NO `OscillatingPull` at any frequency (`_evaluate_spec(...,
  oscillate=False)`): only its still stance -- static pulls, gravity,
  modulation -- and the once-per-change arrival gesture, which decays by its
  own lifetime. The reactive `[EMOTION:x]` path is unchanged and still wags.

0.8.17 (brief 388, 2026-11-07) -- A SECOND REPLY IS SPOKEN OR REFUSED, NEVER KEPT.

  `_on_assistant_delta` returned without `begin_speech` while the current run
  was neither ended nor cancelled, on the comment that the gateway serialises
  replies; it does not (one driven request per reply on the one socket, a
  second ignored while the first is in progress), and the body never asked
  again, so the reply existed as text and was never heard. The reply is now
  HELD (one slot) and asked for at the first reply's `audio.end` or at this
  body's own cancel, whose `tts_cancel` the gateway reads first. A held reply
  that is superseded, barged, aborted, reset or orphaned by a reconnect is a
  `speaker_report` with `end_reason: refused` and its `refused_why`.
  `/status` `audio_detail.second_run` counts both.

0.8.16 (task 379, 2026-11-06) -- AN EMOTION NEVER TURNS THE BODY.

  Ryan, decision 147: "emotions should not turn the body". The integrator
  does not counter-rotate the head for body yaw, so a body turn takes the face
  off its target. `StaticPull`, `OscillatingPull` and `Gravity` now raise on
  `body_yaw` beside `head.yaw`. Removed: sad's -0.20 turn-away, excited's
  2.5 Hz and happy's 0.9 Hz body wiggles, curious's 0.2 Hz lean,
  affectionate's lean and sway, and the centre locks of focused and angry,
  which held nothing still and pulled the body off the tracker by up to
  20 deg. Excited and happy wiggle head ROLL at their old frequencies;
  affectionate's roll sway widens 0.22 -> 0.30 rad. Body yaw is the gaze's
  and the tracker's alone.

0.8.15 (task 377, 2026-11-06) -- AN EMOTION NEVER TURNS THE HEAD OFF WHAT IT LOOKS AT.

  Ryan, decision 146: "the animations shouldn't turn the head in my opinion,
  routations or up and down drops are font, but the face should always face
  the object being looked at". No emotion spec pulls `head.yaw`:
  `StaticPull`, `OscillatingPull` and `Gravity` raise on it at construction,
  so a spec module naming one will not import (a yaw `Modulation` stays).
  Removed: curious's 0.85 rad yaw sway, thinking's 0.30 rad off-axis hold and
  its 0.15 rad yaw drift, angry's 6 Hz yaw tremor. Curious now sways head
  ROLL 0.35 rad at 0.2 Hz in phase with its body lean; thinking drifts head
  roll 0.15 rad at 0.1 Hz on its held tilt. The confused "no" shake is
  centred on the gaze target (on the head's own yaw with none) with a yaw
  envelope symmetric about its midpoint, so its mean is the target's.

0.8.14 (task 363, 2026-11-05) -- THE MODE REACHES THE EYES WHILE THE ROBOT RESTS.

  At 361's publish the Pi read `eyes.conversation` unknown, notes 0: a resting
  robot's gaze document sat past the relay's horizon, every document was
  refused, and the stamp riding the gaze frame never left the brain. The brain
  now sends the flag ALONE as contract 4.15's `conversation` frame, and this
  body takes it: `frames.apply` acts on it with NO `BodyState` change (it is
  not a gaze frame -- a target-less gaze is 4.10.2's release), the motion
  consumer does not route it, and `conversation_value` reads its field, so the
  shell's note and 361's resting edge are unchanged. A stale flag still holds
  the mode; a reconnect, a `hello` or a null still rests blue.

0.8.13 (task 361, 2026-11-05) -- THE EYES SHOW THE MODE, NOT THE MOMENT.

  Ryan, decision 140: "I want the eyes to remain pale while it is in the mode
  that overhears speech versus reacting to it. When it switches back to a
  active listening state, the eyes become the default blue. When it stops
  actively listening, back to pale".

  356's shade becomes the RESTING colour of the CLOSED mode. The shell reads
  the mode off the `gaze.conversation` stamp and hands it to the eyes on an
  EDGE only (`EyesController.set_resting`; a repeated stamp queues and writes
  nothing). CLOSED eases to the shade at the scaled INTENSITY with the decay
  tau every return to rest uses; OPEN/OPENING and UNKNOWN (a reconnect, a
  `hello`, a null or refused stamp) ease to the idle blue at the base. A STALE
  flag HOLDS the mode: the stamps ride gaze frames, which stop whenever no
  face is tracked. Listening in the CLOSED mode writes nothing; OPEN lights
  `curious` as before. Cues play at the base INTENSITY and return to the
  mode's rest; waking returns to the mode's colour. `/status` `eyes.resting`
  is `idle|overheard|unknown`; `counts.overheard` is renamed
  `overhearing_entered` and counts edges into CLOSED.

0.8.12 (task 356, 2026-10-31) -- OVERHEARD SPEECH PALES THE EYES.

  Ryan, 2026-10-31: "when the robot is not in active conversation and speech
  comes in as overheard, I'd like the robots eyes to be slightly paler - a
  half shade between the current blue and white - and VERY SLIGHTLY dimmer".

  The body learns the conversation from the `gaze` frame it already receives:
  the brain's relay stamps `conversation` (true OPEN/OPENING, false CLOSED,
  null cannot say) on every gaze frame. `_on_listening(True)` with a FRESH
  false (10 s) lights the overheard shade -- the midpoint of the idle blue and
  white, (128, 160, 213) at the defaults, at 0.9 of the base INTENSITY -- and
  anything else lights `curious` as before. A reconnect, a `hello`, a stale
  or malformed stamp all read UNKNOWN. If OPEN arrives while he is still
  speaking the cue eases to `curious`. The end of listening eases back to the
  base colour at the base INTENSITY. `BODY_EYES_OVERHEARD_RGB` and
  `BODY_EYES_OVERHEARD_INTENSITY_SCALE` tune both, read once at start.

0.8.11 (task 319, 2026-10-30) -- THE ANTENNAS ARE UNDER THE SPEED BUDGET TOO.

  Ryan, 2026-10-30, decision 126, his own session: "when the robot does it's
  bid for attention, it's antennas move very fast and don't seem to adhere to
  the speed limit we put in".

  They did not. `motion/budget.py`'s `caps` named head.yaw alone -- that was
  the channel 2026-10-06 was about -- and the antennas' only velocity bound
  was `channels.py`'s `rate_limit` of 7.5 rad/s = 430 deg/s, which never binds
  because on a step target the speed is the SPRING's, not the limiter's. So
  every antenna writer was unbounded in effect: measured at the real
  integrator at 47 Hz, `excited` peaks at 429.72 deg/s, a 3.0 rad step at
  316.28, the `surprised` kick at 286.48, `sad` at 220.83, the `confused` wag
  at 134.87.

  `CH_ANT_LEFT` and `CH_ANT_RIGHT` now join `caps` at `ANTENNA_CAP_DEG_PER_S`,
  which is ASSIGNED from `HEAD_YAW_CAP_DEG_PER_S` and not typed -- 61.25 deg/s,
  ONE speed limit, the one he put in; a second number for the antennas is his
  to set and the constant's comment says so. Enforced at the same site
  (`integrator.step`, on the post-integration velocity, regardless of writer),
  and every counter is now kept PER CHANNEL under `head_speed.per_channel` so
  a reader can answer "are the antennas inside the limit" rather than a sum.

  TWO FINITE GESTURES HOLD A LEASE on the antennas, the same two-way test the
  head's two pass: `ConfusedShakeVoice`'s wag (134.87 deg/s, 1.11 s, phased
  off its own clock) and `SurprisedImpulseVoice`'s +-5.0 rad/s kick (286.48
  deg/s, alive for exactly ONE tick, so the kick fires whole and the settle is
  capped from the next). The `alive` sway (16.74 deg/s, never near the cap)
  and every emotion spec's static and oscillating pull are NOT leased: they
  are continuous targets and the cap is for them.

  WHAT IT COSTS, BECAUSE IT IS NOT NOTHING: at 1.069 rad/s an antenna covers
  0.178 rad in a 3 Hz half-period, so `excited`'s +-2.0 rad 3 Hz wag and
  `happy`'s 1.2 Hz one are flattened to a fraction of their commanded
  amplitude, while `sad`'s droop and `surprised`'s held pose still LAND and
  just ramp instead of snapping (a static pull keeps pulling).

  AND THE BRIEF'S CAUSE IS WRONG, which is worth having in the header. Brief
  319 names the bid's rung 1 (`emotion curious 0.2`) as the fast writer. It
  peaks at 32.55 deg/s on ant_left and rung 2 (`curious` 0.4) at 50.04 --
  both well inside 61.25 and never refused. The bid rung that WAS over the cap
  is rung 3, the valence rung: `happy` at 0.4 peaks at 71.35 deg/s and `sad`
  at 0.4 at 177.39.

0.8.10 (task 156, 2026-10-12) -- THE EMOTION ANIMATIONS GO BACK TO THEIR FULL
RANGES, AND A COMPOSED ACT GIVES UP THE FACING CHANNELS INSTEAD.

  Ryan, 2026-10-12 23:1xZ: "it's too flat, but the emotion animations were
  never an issue before the social gazes, when the robot was just tracking
  the face. The lurching was introduced by other conflicting logic. It seems
  like we didn't actually address the real bug."

  Ryan, 2026-10-12 23:2xZ: "Let's revert it back to the full ranges, the
  lurching was a recently introduced issue but the animations have been
  working prefectly previously. My comment was corrolating the animations to
  the lurching to help trace the bug, not suggesting that the emotion
  animations were the cause"

  SO 0.8.9 IS FULLY REVERTED, AND HE IS RIGHT ABOUT THE HISTORY. 0.8.9 set
  `AttentionVoice.EMOTION_SUPPRESSION` 0.5 -> 0.0 and bounded EVERY emotion's
  pulls on head.yaw and head.pitch to 3.00 deg of facing error, on a
  measurement of `curious` taking the head 55.04 deg off a tracked face. That
  measurement was the SOCIAL layer's composed act firing `curious` on an
  answer, not the reply animations, which had coexisted with face tracking
  for weeks with nothing said. The bound cured one caller by flattening
  eleven emotions, and what it broke is everything he had been happy with.
  Restored: `EMOTION_SUPPRESSION` 0.5, `BASE_WEIGHT` 1.5 spelled here again,
  the bound and `motion/gazefirst.py` gone entirely, every spec at the range
  it has always had (0.8.9 changed no spec NUMBER -- `emotion_specs.py`'s
  diff was comments; the flattening was all bound and suppression).

  Measured after the revert, at the real integrator at 47 Hz, head seeded ON
  the face, worst |head - face| over 6 s, 11 specs x 3 bearings: worst
  **55.04 deg** (`curious` at a 60/15 deg bearing), `happy` 31.60, `focused`
  30.95, `angry` 30.14, `thinking` 24.57, `confused` 3.04 -- 0.8.9's own
  BEFORE table reproduced row for row, which is how a revert proves it
  reverted. The realised peak |head.yaw v| for `curious` is back at 55.10
  deg/s, so `budget.py`'s floor two binds again at 1.574 and HEADROOM 1.75
  (cap 61.25 deg/s) still clears it by 11 percent. The cap is NOT touched.

  AND THE REVERT ALONE WOULD HAVE BEEN A REGRESSION, which is why the second
  half is in the same version. With `EMOTION_SUPPRESSION` back at 0.5 the
  tracker halves itself to 0.75 whenever any emotion is active, AND the 48.70
  deg `curious` yaw sway (amplitude 0.85 rad, weight 0.8) is back at full
  authority: two mechanisms taking the head off the person in one tick,
  strictly worse for the lurch than 0.8.9. 0.5 was right for years because no
  49 deg FACING sway ever arrived during an answer; the social layer broke
  that precondition, and the fix belongs where the precondition broke.

  So brief 156(b)'s body half: the `emotion` frame's OPTIONAL `facing`
  (4.12, `$defs/emotion` is `additionalProperties: true`), sent `false` by
  the brain on a composed act during an active conversation. This body
  answers by withholding that activation's PULLS on
  `channels.FACING_CHANNELS` (head.pitch, head.yaw) while keeping the
  antennas, the eyes, body_yaw, head.roll, the three translations and every
  mass/stiffness/damping modulation -- the act still reads as the act, and
  the head stays on the person. ABSENT, NULL OR `true` MEANS TODAY'S FULL
  BEHAVIOUR, the `anchor_samples` pattern, so neither half waits for the
  other: an old body ignores the field, and this body with no brain sending
  it is exactly the bare revert. The parse is an ALLOWLIST -- only the JSON
  `false` disables, `0` and `"no"` keep the full animation and are counted in
  `emotion.facing_bad` -- because `BRAIN_GAZE_POLICY`'s denylist reads `00`
  as ON, and here a typo must fail safe, which means failing toward the full
  ranges Ryan asked for.

0.8.8 (task 145, 2026-10-06) -- THE HEAD'S ANGULAR SPEED IS BOUNDED AT THE BODY.

  Ryan, 2026-10-06 01:3xZ: "why would the head movement and speed not be
  throttled?" It was. The throttle lived entirely in the ASKER -- the brain's
  `gaze_policy.slew()` is the system's only angular-velocity bound and it
  computes from the slew's own internal idea of where the head is, which a
  policy entry had been teleporting to the last face bearing. So the slew was
  not bypassed, it was lied to about its origin, and the teleport went on the
  wire undamped: 91.2 deg/s measured against a declared 35.0 (results 144).
  Nothing downstream caught it, because the body's `rate_limit` of 8.0 rad/s
  (458 deg/s) is never reached by a spring that peaks at `A*omega/e` on a head
  whose soft clamp is +-91.67 deg.

  `motion/budget.py` is the backstop: a cap of
  `max(SLEW_DEG_PER_S, ORIENT_SLEW_DEG_PER_S) * HEADROOM` (61.25 deg/s at
  HEADROOM 1.75), applied in `integrator.step` -- the one place in this
  package that assigns a channel's velocity, which is what makes "regardless
  of writer" a true statement. It is a DISTINCT bound beside `rate_limit`,
  which is untouched, and it does NOT replace the brain-side slew. Its
  refusals are counters on `status.motion_detail.head_speed` (contract 3.10,
  CHANGE-LOG 2026-10-06), magnitudes and reasons only -- a person's bearing
  is their position. Two finite one-shot gestures hold a counted lease,
  because both are faster than any legal headroom and capping them would
  delete them rather than slow them.

0.8.7 (task 134, 2026-10-02) -- THREE OF RYAN'S RULINGS, each measured first:

  * SILENT AND STILL AT REST. `BreathingVoice` moved from `REST_EXEMPT` to
    `RestingVoice.SUPPRESS_TARGETS`, so at full depth the robot contributes
    nothing to the bus. "I'd rather the robot be totally silent while sleeping
    and if there is any sleeping effect it should be removed"
    (RYAN-DECISIONS 34). Measured before the change: `sends_attempted` +27 in a
    90 s resting window, 0.300/s, which was this voice's `head.tz` crossing the
    1 mm send dedup. No sleep sound effect existed to remove.
  * THE TAP TONE DEFERRED, NOT DROPPED. "A double tap while speaking should play
    the tone after" (RYAN-DECISIONS 28). The toggle still happens at once; the
    cue waits for the speaker's own drain, two toggles in one reply collapse to
    one tone (the final state's), and a tap-and-untap says nothing. The counter
    `mute_cue_suppressed_speaking` is RENAMED `mute_cue_deferred` because its
    meaning changed.
  * WHAT REACHED THE ROOM. `speaker_report` gains `samples_out` and `played_s`,
    the only fields on that row that measure playback. Results 118 8.5a had
    answered "did the robot finish saying it" from `cleared_samples`, a DISCARD
    counter, and published 0.32 s for a reply that played in full.
"""

__version__ = "0.8.35"

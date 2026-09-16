# Task 39: the thin body app, slice 3: the ears and the voice (Phase 5)

For `gx10-1`, after task 38 (results 38; slice 2: the camera and the
neck in the shell, the tracking gate met on 0.3.1 at 15 fps, the
hunting's cause open). Issued under Ryan's word to complete Phase 5
("what's left for Phase 5, let's work to complete it", 2026-09-15
03:3xZ) and his word on downtime (outages during the build are facts in
the results, not incidents). Every Pi step announced with the confirmed
way back (CLAUDE.md); a step that depends on a permission says what to
do if it is refused; the production entry point pre-flighted before
every window.

## What is left of Phase 5, and where this slice sits

The plan's gate (section 7): motion tests pass (met: 163 lifted, 160
unchanged, results 38 D.1); tracking feels no worse than today (met:
Ryan on 0.3.1 at 15 fps, results 38 window 5); the old app can still be
started as a fallback (true throughout); a scripted conversation with
barge-in matches the recorded one (this slice). Target 4k lines
(measured at the close). After this slice: slice 4 (task 40) takes the
stream to the GX10, perception's ingest from it, the shell as the
startup app and the old app's retirement to fallback, and the daemon's
API; then the phase's close.

Inputs: REWRITE-PLAN 5.2 (the voice protocol carried as is; the Pi
does no VAD, endpointing, hallucination filtering or wake matching;
one duplex socket, continuous microphone during playback, the
`playback` frame) and 6.6 (audio is one module: capture to socket,
socket to speaker, playback position, filler banks on `sfx`; the
4,600-line subprocess becomes a few hundred lines; the hallucination
cascade, the echo and barge-in gates, the TTS self-mute window, the
prefix pad and the listening-hold timings become gateway rules; the raw
ALSA path through PortAudio with the real-time split kept; the firmware
AEC finding stands); `docs/rules/voice-gateway.md` sections 1 to 12
(the Pi's barge-in, echo, cushion, thinking-sound and emotion-tag rules
with their sources); `docs/contracts/voice-protocol-v1.md` and
`body-protocol-v2.md` (`playback` 3.8, `sfx` and `emotion` 4.12,
`mute`, `beeps`, `rest`, `chat.abort` with a reason); results 30 (one
voice at a time; the gate and abort reasons), 34 Part D (the speaker
tag, the reconnect storm, D.3's backoff untested), 37 and 38 (the
shell, its windows, the teardown overrun). Pi-side list items 2, 3, 4,
8 (done), 10, 12 (Ryan's), 15.

## Part A: the audio rules and plumbing, extracted before anything is lifted

`docs/rules/body-audio.md`, read-only from the installed wheel and the
RRRobot checkout (byte-identical today; say on which day): the capture
and playback path (PortAudio device selection, sample rates, buffer
sizes, the real-time priority split between audio and motion and what
it is set with), the firmware AEC and the 1.5 s self-mute window at TTS
start, the speaker prefill cushion, the thinking-sound cadence and the
filler banks (where the files live, their format, how one is chosen),
the realtime socket client (`cortex_client.py`: the one STT socket and
the per-run TTS sockets, the `error` codes fatal to the STT socket, the
reconnect on every 64 ms), the barge-in gates and the echo check as
they run today (rules section 4, the six gates), the heard-text and
playback-position estimate (17 chars per second, clause-trimmed), the
inline emotion tags (section 12), and how `chat.abort` is raised with
no reason. With the plumbing section from the start (task 38's lesson):
every call that touches a device, a binding, a socket or the SDK, the
exact form, why that form, what breaks with the obvious one. The old
app's audio tests, if any: where, what they assert, whether they run.

## Part B: the shell's teardown, first

Results 38 window 5: the shell outlasted the daemon's 20 s stop budget
and was SIGKILLed, leaving the daemon holding it in ERROR so the old
app's start did not take. Motion stopped in one second; the
unseparated candidates are the SDK's teardown, the GStreamer pipeline's
`set_state(NULL)` and the HTTP server. Separate them on the Pi
(read-only timing of each teardown step from the journal on a stop),
fix the shell so a stop completes inside a bound that is a decision
(say the number), and the shell's own stop logs each step's duration
so the next overrun names itself. Test: two stops by the daemon in a
row end cleanly with the old app started after each. This lands before
the audio, because every audio window ends with a stop.

Landed (4577962, 2026-09-15 04:14Z), with a correction to the premise: the overrun
was window 5's alone. Three identical journal endings proved less than
claimed, since nothing between `motion.stop()` and the end logged
anything, and windows 3 and 4 restored cleanly, which means those
exits were DONE inside 20 s (an ERROR app is what makes the next start
fail silently); it is load or state dependent. Two of the three
suspects are refuted on code: `FramePoller.stop()` sets an event with
no join, and the HTTP server's join is a no-op because its handler
threads are daemon threads; `camera.stop()` is the only step with an
unbounded call under it (four joins at 2 s, then `set_state(NULL)`
with no timeout). A hypothesis the journal cannot exclude: the hang
may not be in `stop()` at all, since `ReachyMini` is constructed in
`motion/sdk.py` and closed nowhere, so its teardown happens at
interpreter exit with the same journal; the SDK is therefore closed
explicitly as its own bounded step at stop, so the hypothesis is
tested by a step line with a duration. The budget is 10.0 s, two-sided:
20 s is the failure line, not a target, and steps this box cannot
measure need margin below it; and the daemon holds the robot lock
across the whole stop, so every teardown second is a second without an
app; motion keeps 3.5 s because it parks the head, which the next app
otherwise inherits. Made impossible rather than documented: a step
cannot be constructed without a finite positive bound; the bounds must
sum to the budget exactly, so Part D's audio step takes its seconds
from a step that has them, in the same diff; a test walks the shell's
own attributes so every stoppable it holds is in the plan by identity.
The instrument caught a fault on its first run (the HTTP step overran
its 0.5 s bound on CPython's `serve_forever` default). The next window
reads two lines and nothing else: "threads joined in X; calling
set_state(NULL)" then "pipeline stopped in Y"; if the second is absent,
`set_state(NULL)` is the hang; if the step lines are present and the
summary line is missing, the hang is after `stop()`.

## Part C: the eyes

Built in task 38 (the driver lifted, serial lazily behind ImportError,
fail-soft). Land it with the requirement results 38 added: a known
state on start and on stop, so no app inherits the last app's
expression (window 4 black, window 5 lit, identical bytes); the
`emotion` frame drives them as the old inline tags did (rules section
12); a test that start sets the state and stop leaves one. The first
window of this slice shows them lit from the shell's own code.

## Part D: audio in the shell

1. One module: capture to the voice socket, socket to the speaker,
   playback position reported, filler sounds on `sfx`. The raw ALSA path
   through PortAudio with the real-time split kept as code from Part A;
   the firmware AEC as today. Corrected 2026-09-15 04:11Z from Part A (f867ee6,
   cd9b42e): the 1.5 s self-mute window does not run today (it sits
   behind `if not self._cortex_stt`, which is hard-set true, about 250
   lines of `_mic_consumer` unreachable) and is not carried, since
   carrying it would re-break endpointing on the duplex socket; the
   filler sounds are not files but synthesised in numpy at boot, with
   the tool chirp embedded as zlib and base64 in the module (its stated
   reason, that the prompt file is absent from the wheel, is false: the
   wheel declares and carries it), so the shell synthesises or embeds
   them the same way and declares no asset. Eight fire-and-forget
   `create_task` calls keep no task reference in the old app and three
   fail silently and totally (the mic never starting while "ready" is
   logged; a session never leaving SPEAKING; no tts_cancel on abort),
   marked as risk, not observation; the coordinator's `_spawn_action_task`
   is the correct idiom and the shell uses it everywhere.
2. One duplex socket to the gateway (5.2): continuous microphone audio
   during playback, `partial`/`final`/`turn_end` in, PCM down, the
   `error` code discriminated so a TTS error does not drop the STT
   session; reconnect with the backoff the shell already has, so the
   64 ms reopen storm (results 34 D) cannot recur from the body's side.
3. The `playback` frame (contract 3.8): samples played and the text
   heard so far by clause, derived from the device's own position, not
   the 17 chars per second estimate; one frame per clause boundary and
   on cancel.
4. `chat.abort` with a reason from the closed vocabulary (Pi-side item
   2); the body's disposition of every final it receives reported
   (item 3), which in v2 is simple: the body submits every final and
   judges nothing, so the report is "submitted" and the gateway's gate
   rows carry the rest.
5. `mute`, `beeps`, `rest` consumed as frames; the thinking sound from
   `sfx` only, never from the body's own timer. Added 2026-09-15 04:07Z from Part A:
   the old app's mute does not stop audio leaving the robot
   (`audio_subprocess.py:3490-3504`: the live streaming branch checks
   neither the mute flag nor the send gate and ends in an unconditional
   `continue`, while the comment above it says "stream every non-muted
   chunk"; only the returning transcript is dropped, and the beep, the
   pose and the reactions honour the flag, so it looks muted from the
   room). The shell's `mute` is tested against exactly that case: with
   mute set, no audio at all leaves the body, measured at the gateway's
   ingest counters, and the beep and the pose agree with the wire. The
   old app's fix is Ryan's decision, outside this brief's scope; the
   results carry the measurement from the gateway's side and his
   decision. Decided 2026-09-15 05:57Z, his words: "I would like the robot's 'double
   tap' action to persist, but the mute action can trigger the
   console's mute it does not need a separate mute mechanism." So one
   mute, the brain's: the body reports the double tap as the raw touch
   edges of contract 3.6 and judges nothing; the brain recognises the
   gesture from the edges (Part A records where the old app recognises
   it and with what thresholds, and that rule moves to the brain with
   its reason) and toggles the same mute state the console's button
   sets; the brain sends the `mute` frame; the body honours it by
   sending no audio at all and by the beep and the pose agreeing with
   the wire; unmute the same way. The old app is left as it is (his
   first option), stated in the results with the measurement.
6. The Pi parses no text: emotion by the `emotion` frame (Part C), look
   by `look_at` (slice 2); `assistant_delta` is displayed or spoken,
   never interpreted. The old inline-tag path stays in the old app.
7. Direction of arrival (item 10): what the microphone array exposes
   (read from the device on the Pi), carried on `sensors` if it exists,
   recorded as absent if not.
9. Added 2026-09-15 07:48Z from Ryan ("the console doesn't change the volume of the
   robot"): it never has. Results 13 Part A and console-api.md line 252
   record that `POST /api/robot/volume` sends no frame, body protocol v1
   declares none and v2 kept it that way, the route validates and stores
   the knob `robot.volume` and nothing reads it; body-audio.md records
   that the old app's volume scales are read at module import (a
   restart to change) and that the USB card's ALSA mixer is decorative
   and the daemon's PipeWire volume acts on an empty graph, so only a
   software gain works on this robot. An additive v2 frame `volume`
   (brain to body, `{"level": 0..100}`, schema, change-log line and
   two-sided conformance test as `camera_detail`'s precedent); the
   shell applies it live as a software gain on its playback path before
   the speaker, never a restart and never the mixer, and the beep and
   thinking-sound scales become runtime settings under the same level;
   the console route emits the frame and persists the knob so a
   reconnecting body receives the current level in the converge push,
   and the console's slider reads the knob on load; the level must not
   touch the heard-text estimate. Tests seen to fail: a level change
   mid-playback changes the next buffer's amplitude; a reconnect
   receives the level. Brain side with Part E's restart, body side with
   the audio; no window of its own. Decided 2026-09-15 07:50Z from the built path: the
   gain is applied in the output callback (the next buffer is about 32
   ms away; a gain on write would leave up to three seconds of already
   buffered audio at the old level, the console's broken feel again)
   using `audioop.mul(fragment, 2, factor)`, stdlib at C speed on int16
   LE with no numpy and no per-sample Python on the real-time thread.
   THIS IS A DATED DEPENDENCY ON A PYTHON VERSION: `audioop` is
   deprecated and removed in Python 3.13; gx10-1 runs 3.12.3 and the
   robot's `apps_venv` 3.12.12, both carry `audioop.mul` and both warn
   on import. It is loaded behind the same one-function guard shape as
   `load_gst` and `load_sounddevice`, the 3.13 removal named in its
   docstring, and a test fails loudly if the function is absent, so the
   day the venv moves to 3.13 the failure is a red test here and not a
   mute robot. The level is orthogonal to the heard-text estimate by
   construction (`played_clause_prefix` takes a fraction built from a
   sample count and a clock; a gain changes sample values, never
   counts) and that is asserted, not noted: the same feed at level 100
   and level 10 produces identical `playback` frames (`played_samples`,
   `heard`, `position_source`) and differs only in what the speaker got,
   so a gain ever implemented by dropping or padding samples fails the
   test. `sfx.py` already takes its scales as constructor arguments, so
   the runtime half is wiring only.
8. The three likeliest first-window failures, from Part A, written down
   in advance with what each looks like (2026-09-15 04:11Z): (a) the `error` frame on
   one duplex socket: today's discrimination is which socket the error
   arrived on, and one socket deletes that by design, so a TTS-side
   error would tear down STT, renumber the diarizer and leave the robot
   deaf while the log says it reconnected; the old code has nothing to
   carry here and the shell discriminates on the frame's own code with
   a test per code; (b) the STT reconnect storm is on the close path,
   not the connect path (an accept-then-close takes the try branch with
   no delay), so lifting the connect backoff does not satisfy "the 64 ms
   storm cannot recur"; the shell's backoff covers close-after-accept
   and is tested with a server that accepts and closes; (c) the old
   app's playback position is an app-buffer depth, not a device
   position, and its 50 ms estimate of the gap is about five times low
   against a 256 ms ALSA buffer; the `playback` frame reads the device
   and the two playback-keyed gateway rules in Part E read that.
   Measured on the old app (2026-09-15 04:08Z, `ss -tni` on the voice
   socket, no Pi contact): 28.3 kB/s received over 20 s with nobody
   speaking, 88 percent of a continuous 16 kHz stream, 67 MB cumulative
   against 4.5 kB sent; the microphone streams continuously and
   speech-independently. Whether a mute changes that rate cannot be
   separated from "the Pi never applied the mute" by the rate alone; it
   needs Ryan in the room to see the robot go quiet while the rate
   holds, and a console mute is an action on his live session, his to
   take.
   Landed (25db6d4, 2026-09-15 06:05Z): each of the three prevented and seen to fail
   against the deployed shape written out verbatim; the error frame is
   read by its wire name `error` first and then `code` (a reader that
   knew only `code` would be the `pcm_sec` fault with the robot's
   hearing as the cost), the fatal set is closed at two members, and an
   unknown or absent code ends the speech run and keeps the session,
   because a wrongly dropped session costs deafness and a diarizer
   renumber while a wrongly kept one costs a stalled reply that a 10 s
   backstop ends; the storm fix is proven against a real loopback
   server that completes the handshake and closes 4502 (delays 0.25 to
   4.0 s against the deployed loop's none). A fourth failure, found
   while writing and now named here and in every playback-keyed rule of
   Part E: `audio.end` means the gateway stopped sending, not that the
   listener stopped hearing, up to 3 s apart on a 256 ms buffer plus
   the queue, so no rule keys on it as the end of playback. The four
   seam entries are measured (sounddevice 0.5.5 imports on the robot;
   numpy stays out, the raw streams hand the callback a plain buffer).
   The teardown's audio step has 0.75 s taken from steps with no I/O
   and no join, and is step 1 of 11 because it is the one step with a
   frame to send and the microphone is the most privacy-carrying thing
   the app owns. The pre-flight caught two faults the suite missed:
   `position_source` defaulting to "buffer", the alarming value, now
   "unread"; and `doa.absent_reason` null beside `present: false`. SFX
   are synthesised in stdlib as int16 LE with no asset; the old chirp's
   CC0 recordings were not copied, since the checkout carries a licence
   claim the agent could not check. The mute test's own limit is stated:
   it proves the body does not call send, not that nothing arrives at
   the gateway, which needs Part E's counter.

## Part E: the gates move to the gateway

The Pi's six barge-in gates, the echo check, the hallucination cascade,
the prefix pad and the listening-hold and idle-refresh timings
(rules voice-gateway sections 3, 4, 6, 8, 9) become gateway rules with
their reasons, keyed on the `playback` frame where the Pi keyed on
text: the echo check is a playback-position check (the plan's
re-derivation) with the text check kept as a second vote; the barge-in
trigger is Silero onset during playback plus the playback position, so
the robot's own speech is never a barge; a barge clears the queue as
results 30 Part C ruled. Each rule table-driven and tested on the
fixture day; the gate rows already written by task 30 carry the new
reasons. The gateway gains a microphone-ingest counter per session
(bytes received per second, on health and on the session's rows),
because `Session.on_binary` counts nothing today and the only ingest
measurement possible was the kernel's socket counters. The double-tap
mute gesture moves here with its values written out, not "the
detector's defaults" (added 2026-09-15 05:58Z from Part A): two spikes 0.15 to 1.4 s
apart (`TOUCH_BUMP_MIN_GAP_S`, `TOUCH_BUMP_MAX_GAP_S`), a 2.0 s cooldown
after a fire, a lone first spike expiring after the max gap
(`config.py:571-573`, `touch.py:181-208`); `DoubleBumpDetector`'s own
constructor default of 0.9 s is the value measured wrong on 2026-07-11
("natural bump-bump cadence measured about 1.0 to 1.1 s; 0.9 expired
real pairs"), so a lift on defaults makes the gesture intermittently
dead and reads as a flaky sensor; the 10 s warm-up suppression
(`TOUCH_WARMUP_S`: motor enable, the neutral goto and start-up load
spikes all read as touch) is owned by whoever owns the gesture or the
robot mutes itself on every start; the cooldown's own comment,
"debounce the mute toggle", is the proof the gesture was always the
mute, so Ryan's decision moves an existing coupling to where the state
lives; the head-pet detector removed on 2026-07-11 for an unreliable
signal is a negative result not to retry. The body holds no mute
opinion and says so in a docstring with his decision as the reason
(added 2026-09-15 04:11Z). The STT reconnect backoff (task 34 D.3) is exercised for the
first time by a deliberate STT restart on gx10-2 in a quiet window
(announced to gx10-2; its box, its unit), and the results say what the
gateway did.

## Part F: the windows

Each announced, bounded, the confirmed way back, the self-heal
disarmed around the switch, the production entry point pre-flighted;
deaf and mute no longer true once Part D is on, so say what the robot
can and cannot do in each.

1. Window 1, the ears: the shell with camera, neck, eyes and audio; one
   spoken sentence from Ryan transcribed and answered through the
   duplex socket, the `playback` rows written, the eyes lit from the
   shell; the teardown inside its bound at the end.
2. Window 2, the scripted conversation: the plan's gate. A recorded
   conversation with a barge-in (the recording from results 30 Part C's
   live barge, or a new one taken on the old app first in this slice)
   replayed against the shell: the turns match, the barge cancels the
   speaking run and clears the queue, the echo check never fires on the
   robot's own voice, the first-clause floor holds (task 29); the
   instrument is task 19 Part B's with E.4's run row and the
   contamination rule. Ryan's judgement of the voice asked for once,
   in his words.
3. The decay window, from slice 2: the WAITING decay tested against
   the armed gaze journal with Ryan asked to spend time at the edges on
   purpose so window 4's bands are populated; the reversal table by
   band at 15 fps; the one remaining candidate confirmed or refuted
   from the frames; a change only from a confirmed mechanism with its
   argument written first. Corrected 2026-09-15 23:25Z from results 39 G.2's
   writing: the WAITING decay was never the primary candidate (results
   38 F.13 says it cannot be, since the hunting happens while the face
   is tracked), so it is a secondary tested on its own; window 4's band
   table (F.12, n=254, computed without the journal) and window 5's
   head_gain correlation (F.26) are not controls for a 15 fps window
   with the journal armed, and F.27 says the two are not comparable,
   so the comparison is within this window only, the WAITING-touched
   subset against the clean subset from the same frames, with four
   landings pre-committed (confirmed, refuted, under-powered, the
   dependence collapsed) and n floors stated; the "doubles beyond 30
   degrees" sentence rests on n=17 and n=8 and is re-measured, not
   assumed. The body yaw is witnessed by /status's sent value and the
   Pi journal's fire line, the SDK present-position read deliberately
   not taken (a second client costs 3.9 s to construct beside the
   shell's). BODY_MOTION and the jpeg fps key stay in the robot's
   .env after the windows by ruling, since the shell is the robot's
   app (Ryan, 2026-09-15) and task 40 B.1 makes them defaults. Landed
   2026-09-16 01:34Z (results 39 F.3): the distance dependence collapsed at proper
   sampling and the WAITING comparison is under-powered by three
   completions and a tenth of a point, both from the pre-committed
   landings; the reversal script reproduced results 38 F.26 to the
   digit only under F.26's own definition (every completion but the
   first, taken mid-window at 03:19Z), which folds in the completions
   step 0's rule 1 forbids, so F.26 carries a dated correction from its
   author; gaze-final.jsonl is a byte-exact prefix of gaze.jsonl,
   "final" being the earlier snapshot.

## Part G: body-follow comes back to the shell (added 2026-09-15 07:08Z)

Ryan, on the Teensy question: "from my perspective the rewrite wasn't
intended to cover the development of the hexapod robot, just the Reachy
Mini brain/cortex functionality. If the teensy helps solidify some
contracts as part of this, fine, but there is no leg rig or robot
balance intended at this time." So the body pivot after a gaze rests
(results 38 F.14, his window-4 judgement) is the Reachy Mini's own
body-yaw servo, not a base's, and "restored through `base_state` and
`look_at`" is withdrawn. The SDK's `set_automatic_body_yaw` and
`set_target_body_yaw` were read on the robot (2026-09-15 07:10Z) and settle it the
unhopeful way: both are thin wrappers sending a daemon command, and the
daemon's "automatic body yaw" is body spill, not body follow: the IK
turns the body only as far as the head's reachability needs (relative
yaw within 65 degrees, body within 160), with no notion of a gaze at
rest, no timer and no re-centring; it is on by the constructor's
default, so the shell has had spill all along, which is what task 38
Part D chose to carry. The pivot Ryan misses is the old app's
five-second consensus loop (rules body-motion section 7) and the item
is that lift, with the automatic flag asserted explicitly at start
rather than inherited (the eyes' rule); whether the flag is enabled on
the running daemon is unread until the window that lands it. Tested in
its own window after the head judgement so a pivoting body never
confounds the head read; Ryan's judgement of the pivot asked once.

## Out of scope

The stream to the GX10 and perception's ingest from it, the shell as
the startup app, the old app's retirement, the daemon's API and item
12 (slice 4, task 40); the base (body-follow through the SDK's body-yaw
calls, `base_state`); behaviour rules; any change to the speaker key.

## Rules

Everything in CLAUDE.md and tasks 31 to 38's rules. Nothing is lifted
before Part A's rules and plumbing exist; nothing moves or sounds on
the robot before its tests pass in the body package and the production
entry point is pre-flighted; the brain restarted once per landing on a
clean tree with `make units-install` named; the gateway's rules changed
only with their fixture-day tests; every stamp names its clock and a Pi
line is converted; no enrolment of anyone but Ryan; no file over 5 MB
under `bench/39/`; results `docs/results/39-thin-body-app-slice-3.md`.

"""The ears and the voice: one duplex socket, two devices, one mute.

WHAT THIS MODULE IS

  Task 39 Part D.1: "One module: capture to the voice socket, socket to the
  speaker, playback position reported, filler sounds on `sfx`." The 4,610-line
  `audio_subprocess.py` it replaces owned both devices, both sockets, six
  barge-in gates, a hallucination cascade, an endpointer and a wake-name
  regex. Part E moves every gate to the gateway; what is left here is a pipe
  with a position on it.

  `sfx.py` is the one thing beside this file: pure synthesis, no device, no
  socket, no thread. The old app splits the same way (`audio/filler_sounds.py`
  beside `audio/io.py`).

WHAT IT DELIBERATELY DOES NOT CARRY (Part A, measured -- not assumed)

  * **The 1.5 s self-mute window at TTS start.** It DOES NOT RUN today:
    `_extend_tts_mute(_TTS_STARTUP_MUTE_S)` sits behind `if not
    self._cortex_stt:` (`audio_subprocess.py:2198-2205`) and `_cortex_stt` is
    hard-set `True` (`:1519`), so `mic_muted = now < self._tts_playback_until`
    (`:3133`) is always False and about 250 lines of `_mic_consumer` are
    unreachable. Its own code says why it is off: "Under cortex STT the mic
    must stream continuously: cortex owns turn-detection ... and a mute-window
    gaps the stream so turns never endpoint." Carrying it would re-break
    endpointing on the duplex socket. The pre-first-chunk gap it was written
    for is covered here by the stream epoch (`_StreamEpoch`), which is the
    mechanism the old app already uses for the same job (rules section 9).
  * **The text gates.** No wake-name regex, no echo substring check, no
    connector-word VAD ladder, no hallucination cascade. Part D.6: the Pi
    parses no text. The one text-shaped operation left is
    `played_clause_prefix`, and it decides nothing -- it fills a field on the
    `playback` frame. See `PlaybackReporter`.
  * **The keepalive silence.** Carried as a WATCH, not as a behaviour. Its
    stated trigger is the dead mute window above ("The robot streams NO mic
    audio up while it's speaking"), so on a continuously-streaming mic it can
    never fire; and while this body is MUTED, sending 20 ms of zeros would be
    audio leaving a muted robot, which is the one thing section 20.1 is about.
    The reason behind it is kept and watched instead: an idle close costs a
    `speaker_epoch` and renumbers the diarizer. Liveness rests on the
    gateway's own WebSocket ping, which `wsclient.recv_message` answers, and
    `audio_detail.idle_s` is what says whether that is holding.

THE THREE FAILURES WRITTEN DOWN IN ADVANCE (brief D.8), AND WHERE EACH IS ANSWERED

  1. **An `error` frame on ONE duplex socket.** Today the discrimination is
     which socket it arrived on -- fatal on STT (`cortex_client.py:268-272`),
     a `break` on TTS (`:571-573`) -- and one socket deletes that by design.
     Answered by `ErrorPolicy` below: a closed FATAL set read off the frame's
     own `code`, everything else scoped to the speech run, with a test per
     code. The old code has nothing to carry here.
  2. **The reconnect storm is on the CLOSE path.** The old 2 s backoff sits
     inside `except` (`audio_subprocess.py:4446-4475`), so an accept-then-
     close takes the `try` branch and returns with no delay. Answered by
     `VoiceLink.run`, which puts the delay on EVERY session end and uses
     `frames.is_refusal` -- the close-shaped predicate the brain link already
     had -- so a close inside `AUTH_FAIL_WINDOW_S` keeps doubling instead of
     resetting.
  3. **The playback position is an app-buffer depth.** `pushed - buffered`
     counts a sample played the instant PortAudio copies it out of the deque,
     while it is still in the ring and in the ALSA output buffer, and the
     app's own 50 ms estimate of that gap is low. Answered by
     `DevicePosition`, which reads the callback's `outputBufferDacTime` --
     doing on the speaker what `io.py:110-116` already argues for on the mic
     and never applied.

     THE 256 ms FIGURE WAS CORRECTED ON 2026-09-24 (body 0.8.3).
     Every version of this argument before that date said "the 256 ms ALSA
     dmix buffer", taken from `patch_asoundrc.py:54-55`'s `buffer_size 4096`
     at 16 kHz. THE RUNNING APP DOES NOT READ 256 ms. `/status` on the live
     robot reports `audio_detail.backend.output_latency_s = 0.064` (read
     2026-09-24T00:0xZ, `curl -s http://192.168.88.2:8765/status`) -- 64 ms,
     which is `4096 / 4` frames or `buffer_size 1024`, a quarter of the
     claim. **The argument is unchanged and the number is a quarter of what
     it said**: the app-buffer model still over-claims by the whole device
     depth, and 64 ms of over-claim is still a judgement error nothing logs.
     `DevicePosition.played_samples` never used the figure -- it reads the
     device -- so no behaviour moves with this correction; three docstrings
     do. See `DevicePosition`'s own note for what the reading does and does
     not settle about the asoundrc patch.

THE MUTE (Part D.5, section 20.1)

  The deployed app's `mute` does not stop audio leaving the robot: the live
  send path (`audio_subprocess.py:3490-3504`) checks neither the mute flag nor
  the send gate and ends in an unconditional `continue`, while the gated path
  below it is unreachable and three docstrings assert the opposite. Measured
  from the gateway side on 2026-09-15 04:08Z: 28.3 kB/s sustained with nobody
  speaking.

  Here there is exactly ONE call site of `wsclient.WebSocket.send_bytes` in
  this module and it is inside `MuteGate.send`, which consults the flag first
  -- and the flag is the BRAIN'S, never the body's: Ryan ruled on 2026-09-15
  that there is one mute and the console owns it, so this body holds no mute
  state, recognises no gesture, and never closes the loop between the `touch`
  edges it reports and the `mute` frame it obeys. `AudioService._is_muted`
  carries his words and the reason.
  That is checked by an AST test rather than asserted in prose
  (`tests/body/test_shell_audio.py`), because "two send paths, one of them
  unchecked" is precisely how the deployed fault happened. `MicUplink` is
  handed `gate.send` and never sees a socket at all.

THREADS, NOT TASKS

  Section 20.2 records eight fire-and-forget `asyncio.create_task` calls in
  the old app that keep no task reference, three of which fail silently and
  totally, and names `audio_coordinator._spawn_action_task` as the correct
  idiom. There is no event loop in this shell -- every part of it is threads
  -- so the weak-reference hazard the language documents does not exist here.
  The SHAPE of the fix does: every thread this module starts goes through
  `_spawn`, which keeps it in `self._threads` and discards it on completion,
  and a bare `threading.Thread(` anywhere else in this module fails the same
  AST test. An untracked thread is this file's version of a collected task.

  body 0.8.4 ADDS ONE, `body-pcm-writer`, AND THE REASON IS THE WHOLE OF TASK
  83. The voice socket is read by ONE thread (`VoiceLink._session`) and the
  brain sends audio and control frames on ONE FIFO websocket, so a `barge_in`
  is strictly behind every queued PCM byte. Until 0.8.4 that reader wrote
  straight into `SpeakerBuffer` with no `timeout`, so above the 3.0 s
  high-water mark it parked -- and a parked reader cannot read the cancel that
  would release it. The reader now appends to `_handoff` and returns within
  `PCM_HANDOFF_TIMEOUT_S`; `_pcm_writer_loop` is the only thread in this
  module allowed to block on the speaker. The rule that comes out of it: the
  thread that reads a duplex socket never waits on anything that socket's own
  traffic could release.

WHAT IS UNTESTED UNTIL THE ROBOT

  Every line inside `PortAudioBackend`, `load_sounddevice`, `build_doa`'s
  device half, `_set_realtime_priority`'s success path, and the `ImportError`
  branch of `load_audioop` (this interpreter has `audioop`; that branch is the
  Python 3.13 one and cannot be reached until a venv moves). gx10-1 has no
  sound card, no `sounddevice`, no `reachy_mini` and no ReSpeaker, and this
  session opened no audio device anywhere. The classes above them are driven
  end to end by fakes; the device classes are `# pragma: no cover` and say so.
"""

from __future__ import annotations

import array
import heapq
import json
import logging
import math
import os
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from .. import frames
from . import sfx as sfxmod
from . import wsclient

log = logging.getLogger("body.audio")

# ---------------------------------------------------------------------------
# Constants, each with the rule it comes from
# ---------------------------------------------------------------------------

#: Rules section 2, carried: 16 kHz everywhere on the up path. "Not declared
#: on the wire; the server's VAD and STT engine are both hard-wired to 16 kHz"
#: (voice protocol v1 2.1). This is not a preference, it is the gateway's.
MIC_RATE = 16000

#: Rules section 2, carried WITH ITS REASON: "512 samples at 16 kHz = 32 ms --
#: matches the Silero VAD window so the mic consumer doesn't end up
#: reassembling windows from oddly-sized chunks" (`io.py:48-51`). The
#: endpointer is the gateway's now and it is the same Silero window, so the
#: reason travels with the number.
BLOCKSIZE = 512

#: Rules section 2: "firmware exposes 2 channels but they're duplicates of the
#: same AEC-processed mic signal ... We take ch0 and drop ch1" (`io.py:58-61`).
#: NOT a mean of the two -- 19.1: averaging would, if a future firmware put a
#: playback reference on ch1, mix the robot's own voice back in at -6 dB with
#: nothing erroring.
MIC_CHANNELS = 2

#: Rules section 2: "Backpressure: mic consumer hasn't drained fast enough.
#: Single dropped chunk is acceptable" (`io.py:219-221`). 64 blocks is ~2.0 s
#: at 32 ms. Bounded rather than grown: `maxsize=0` replaces a counted drop
#: with unbounded latency, and a stalled consumer then feeds the socket audio
#: minutes old with the turn boundaries in the wrong place and no error.
MIC_QUEUE_BLOCKS = 64

#: The speaker's rate. The gateway synthesises at 24 kHz (`audio.start
#: .sample_rate`, default `TTS_SAMPLE_RATE=24000`) and the robot's ALSA sink
#: is 16 kHz, so something resamples; REWRITE-PLAN 6.6's "receive the final
#: rate" is not true yet. `_LinearResampler` below is the old app's stage,
#: carried with its tail-carrying discipline (19.3).
SPEAKER_RATE = 16000

#: Rules section 4, carried: `max_buffered_samples = sample_rate * 3`. The cap
#: "only sets how far AHEAD the drain loop may run before backpressure"; it
#: adds no reply latency. The 3.0 s figure absorbs a 1.7-2.6 s TTS delivery
#: stall, which is a property of a hop the plan changes -- so the SHAPE is
#: carried and the number is marked for re-derivation on the robot.
SPEAKER_HIGH_WATER_S = 3.0

#: Rules section 4, carried: `TTS_SPEAKER_PREFILL_MS` default 80.0, ON.
#: "holds silent until this many ms are buffered before draining, so the
#: buffer floats with a lead instead of riding the floor"; "VALIDATED LIVE
#: 2026-06-26: 80ms cleanly removed the skips."
PREFILL_MS = 80.0

#: BRIEF 840, body 0.8.33: THE SPEECH LEVEL, the head's movement while it
#: speaks. `MovementManager.set_amplitude_source` had no caller in this package
#: since the motion code was lifted (task 38 D.1, 2026-09-14), so
#: `SpeechWobbleVoice` read 0.0 on every tick of every reply. The old app's
#: `HeadWobbler` (`RRRobot robot/src/rrrobot/audio/head_wobbler.py`) is the
#: source of these numbers: RMS of the speech as a fraction of full scale,
#: times 3, saturating at 1.0; an EMA of 0.3 per update; a decay of 3/s once
#: no speech plays. Here the level is taken where a speech sample is handed to
#: the device (`SpeakerBuffer.pull`), so the head moves with what is heard,
#: not with what was received seconds ahead of it.
SPEECH_LEVEL_GAIN = 3.0
SPEECH_LEVEL_SMOOTHING = 0.3
SPEECH_LEVEL_DECAY_PER_S = 3.0
#: Every 4th sample of a block enters the RMS: 128 multiplies per 512-sample
#: block on PortAudio's thread, and a level that drives a 0.5 Hz sway does not
#: need the other three.
SPEECH_LEVEL_STRIDE = 4
#: Below this the level is 0.0 exactly (`SpeechWobbleVoice.AMP_THRESHOLD`).
SPEECH_LEVEL_FLOOR = 1e-4

#: Contract 4.14 and `docs/rules/body-audio.md`. The level this body plays at
#: before a `volume` frame arrives: FULL SCALE, and deliberately not the console
#: knob's 70. This is the value that is in force between the speaker opening and
#: the converge push landing (2.1 step 5, milliseconds later), and a body that
#: quietly attenuated its own first sound by 30 % every boot would be a fault
#: with no symptom anyone could name. `frames.DEFAULT_VOLUME_LEVEL` is the same
#: number and the same argument, one layer up.
DEFAULT_VOLUME_LEVEL = frames.DEFAULT_VOLUME_LEVEL

#: Rules section 4, carried INCLUDING ITS UNIT: "Re-armed per utterance after
#: a SUSTAINED idle (counted in fully-silent callbacks), NOT per segment -- a
#: naive per-segment prefill was the Phase-3 boundary-gap bug" (`io.py:295-301`).
#: 0.4 s of fully-silent callbacks, counted as callbacks.
REPRIME_IDLE_S = 0.4

#: TASK 80, body 0.8.3. How often the partial-fill branch of
#: `SpeakerBuffer.pull` may put a line in the journal. ONE LINE PER FIVE
#: SECONDS PER BUFFER, and the number is a disk budget, not a taste:
#:
#:   * The line fires INSIDE PortAudio's output callback, under the buffer's
#:     own condition lock. An underrun storm is a 31 Hz event (512 samples at
#:     16 kHz), so an unlimited line would be ~112,000 lines an hour, and
#:     `docs/rules/body-camera.md` s5 records what that costs on this robot:
#:     a camera that logged one line per retry "grew stderr.log to 624 MB".
#:     The SD card is ~56 % full. 5 s caps this at 720 lines an hour.
#:   * Nothing is lost by the cap. `SpeakerBuffer.underruns` is never
#:     throttled -- it is the lifetime counter `/status` publishes -- and the
#:     line carries `since_last`, how many underruns were suppressed since the
#:     previous line, so a storm's SIZE is on the line that does print. The
#:     rule is `link.py:StatusEmitter`'s: the first event arrives at once,
#:     every one after it rides the period, and the count rides on a field.
#:
#: The first underrun of a process always logs (`_underrun_logged_mono` starts
#: at -inf), which is the half of the rule that makes the period safe.
UNDERRUN_LOG_PERIOD_S = 5.0

#: TASK 83, body 0.8.4. THE BOUND ON HOW LATE A CANCEL CAN BE, and the only
#: interval in this shell for which the voice socket's reader thread can be
#: unable to read a text frame.
#:
#: WHAT IT REPLACES. Until 0.8.4 `_on_pcm` called `SpeakerBuffer.write` with
#: no `timeout`, so `deadline` was None and the loop above the high-water mark
#: waited WITHOUT BOUND -- on the one thread that reads the socket, with no
#: queue behind it (`VoiceLink._session`: one `recv_message()`, `_on_text` or
#: `_on_pcm` inline). The brain sends audio and control on ONE FIFO websocket,
#: so a `barge_in` frame is ordered behind every queued PCM byte. With the
#: reader parked in `write()` the cancel could not be READ at all: the thread
#: was released only as the device drained, at which point it read and played
#: the next PCM -- still ahead of the cancel -- and repeated, at exactly 1x
#: playback, until the audio queued ahead of the cancel was exhausted. The
#: epoch guards were and are correct and could not fire, because the run is
#: not cancelled yet when those frames are read (`bench/83/gx10-1/in-flight.md`,
#: commit 20a23d79; Ryan: "it feels more like the 3-5 seconds").
#:
#: WHY 0.25 s. The reader now hands PCM to `_pcm_writer_loop` through
#: `_handoff` and returns, so the ONLY thing that can still park it is a
#: handoff that is already at `PCM_HANDOFF_DEPTH_S`. That wait is bounded
#: here, and the value is `SpeakerBuffer.write`'s own untimed poll interval
#: (`self._cond.wait(... else 0.25)`), so a thread parked on the handoff
#: re-checks on the same cadence as a thread parked on the buffer -- one
#: number in this file, not two. It is an order of magnitude below the 0.5 s
#: decision gate that already precedes every barge (results 83 Part A) and
#: more than an order below the 3-5 s Ryan reports, so it cannot be the
#: dominant term in anything anyone can hear.
PCM_HANDOFF_TIMEOUT_S = 0.25

#: TASK 83, body 0.8.4. How much resampled speech the reader may hand off
#: before it refuses, in SECONDS at the speaker's rate.
#:
#: THE NUMBER COMES FROM THE PIPELINE IT HAS TO ABSORB. Once the reader stops
#: parking it will drain whatever the link has already delivered, and
#: `bench/83/gx10-1/in-flight.md` section 4 measured that depth: the brain's
#: asyncio write buffer (64 KiB = 1.37 s), gx10-1's socket send buffer
#: (`tb191488`, <=3.99 s) and the Pi's receive buffer (`rb131072`, <=2.73 s)
#: come to ~8.1 s below the application, and the observed peak send-ahead over
#: 450 traces was 10.86 s. 16 s clears that with ~45 % of margin and costs
#: 16 x 16000 x 2 = 512 KB of the Pi's memory in the worst case -- which it
#: only reaches when the speaker is full and the link is at its own ceiling.
#:
#: A FULL HANDOFF IS AN EVENT, NOT A DESIGN POINT. Reaching it means the link
#: delivered more than the whole pipeline can hold, and the chunk is dropped
#: and COUNTED (`pcm_handoff_drops`, on `/status`) rather than played late;
#: the alternative is parking the reader again, which is the fault this
#: constant exists to end.
PCM_HANDOFF_DEPTH_S = 16.0

#: Rules section 5, re-derived and kept as a CAP, not as a position. The old
#: app used it for both: the estimate was "the smaller of two bounds: (a)
#: proportional ... and (b) rate -- played seconds x 17.0". (a) is now a real
#: device position, so (b) has only one job left -- stopping an over-claim
#: when TEXT RACES AHEAD OF AUDIO, which in this shell it certainly does:
#: `assistant_delta` arrives on `/robot` as the model generates and the PCM
#: arrives on the voice socket after synthesis. The derivation of 17 is
#: recorded nowhere (19.7); it is kept because it is the only number anyone
#: has, and the first window's own `playback` rows are what re-derives it.
MAX_CLAIMED_CHARS_PER_S = 17.0

#: Rules section 5, carried verbatim from `audio_subprocess.py:149`.
CLAUSE_MARKS = frozenset(".!?,;:—–")

#: Contract 3.8's cadence, re-derived. TWO rules, both stated, because they
#: answer different consumers:
#:   * one frame per CLAUSE BOUNDARY -- the brief's rule, and what the model
#:     needs ("the prefix the listener has actually heard");
#:   * and a floor, because Part E's echo check and barge-in gate are keyed on
#:     the POSITION and a one-clause reply would otherwise give them two
#:     frames in eight seconds. A body that holds no reply text at all (the
#:     `assistant_delta` relay is off, or the run is someone else's) has no
#:     clause boundaries whatever, and the floor is then the only cadence.
POSITION_FLOOR_S = 0.25

#: How often the reporter looks. Below the floor, so the floor is the floor.
POSITION_POLL_S = 0.1

#: Rules section 9, carried as a SHAPE with its deadline re-derived: "poll
#: until `buffered_samples <= SAMPLE_RATE // 50` (20 ms) or 5.0 s". The port
#: note asks for the deadline to be re-derived against Part B's teardown
#: budget, because "a 5 s wait inside `end()` is 5 s the shell owes the
#: daemon's 20 s stop". Here it never touches the budget at all: the drain is
#: WATCHED by the position loop rather than WAITED FOR by anyone, and `stop()`
#: does not wait for it -- it closes the buffer and goes. So 5.0 s is the
#: outer bound on how long a stream may sit "ended but not yet heard" before
#: the `end` frame is sent anyway, and nothing blocks on it.
DRAIN_DEADLINE_S = 5.0
DRAIN_FLOOR_SAMPLES_DIVISOR = 50

#: Rules section 8, carried: `_END_IDLE_GRACE_DRIVEN_S`. "the backstop has to
#: outlast a gap in RECEPTION (a TTS-engine stall mid-reply), not just a
#: dropped end frame. 3 s is the v1 per-clause figure and is too tight for a
#: whole-reply stream." Driven mode is what this body runs, so 10 s is live.
END_IDLE_GRACE_S = 10.0

#: THE ORPHANED RUN'S BOUND (task 39 item 2, 2026-09-15).
#:
#: THE FAULT. `ended` is set by exactly one thing, `audio.end` from the
#: gateway. A run whose BRAIN went away is a run nothing will ever end:
#: `_on_assistant_delta` refuses to attach while a run is neither ended nor
#: cancelled, so one orphan makes the shell MUTE until the app restarts.
#: Measured twice on 2026-09-15 and it cost a window each time -- run
#: `r494207016e19` was in flight at 19:59:12.569Z when the brain restarted,
#: and every `turn_marks` row afterwards read `driven: false` with
#: `speech_outcome: silent`.
#:
#: `BodyShell._on_link_up` clears the run on the link's reconnect, which is
#: the cheap and exact fix -- but it needs an EVENT, and a brain that dies
#: without a clean close leaves none. This is the backstop for that case: how
#: long a run may sit ATTACHED BUT NEVER STARTED (no `audio.start`, no PCM,
#: and so `started` still false) before the body treats it as gone.
#:
#: WHY 15 s, ARGUED AGAINST WHAT A REAL RUN'S FIRST AUDIO COSTS. The window
#: being bounded runs from `begin_speech` -- the first `assistant_delta` of a
#: reply -- to the first audio of that reply, and it has two measured terms:
#:
#:   * the gateway's clause-boundary hold, capped at 4.0 s. Results 39's
#:     `decode_pacing` rows show both ends of it: `hold_s` 0.145 and 0.517 on
#:     replies that spoke, and `hold_s` 4.001 with `hold_release: "cap"` on
#:     the one that did not -- i.e. the full cap is REACHABLE, and was reached.
#:   * the TTS engine's first chunk. Four `tts_trace` rows from Part F.2
#:     (`bench/39/gx10-1/partF2/01-gateway-rows.txt`) give
#:     `t_first_chunk_ms` = 597.012, 594.146, 575.385, 599.447 -- so ~0.6 s,
#:     tightly clustered.
#:
#: The slowest path anybody has measured from attach to first audio is
#: therefore about 4.6 s, and 15 s is more than three times it. The floor is
#: also argued from this module's own table: `END_IDLE_GRACE_S` is 10 s for a
#: run that HAS started and then went quiet mid-reply, and a run that has not
#: started yet is not more urgent than one that stalled -- a bound below 10 s
#: would cut off slower first clauses than the backstop already tolerates
#: mid-stream. The cost of being generous is bounded and small: at most this
#: many seconds of silence after a brain death that had no clean close, once,
#: and only in the case the reconnect hook did not already cover.
UNSTARTED_RUN_DEADLINE_S = 15.0

#: BRIEF 388, body 0.8.17: why a HELD reply was not spoken. A reply whose first
#: `assistant_delta` arrives while another is still speaking is held (one slot)
#: and asked for when the first ends or is cancelled; these are the ways a held
#: reply ends without that, each written to the brain as a `speaker_report`
#: with `end_reason: refused`, so a reply the brain wrote and the room never
#: heard is a row and not silence:
#:
#:   replaced           a newer reply arrived while this one was held; of two
#:                      replies nobody has heard, the newer one answers what he
#:                      just said (the floor's own rule, `floor.QUEUE_MAX`).
#:   aborted            its run reached `aborted` or `error` while held.
#:   barge              a barge clears the queue (results 30 Part C, Ryan
#:                      2026-09-11 16:10Z), held replies included.
#:   session_reset      the conversation was reset under it.
#:   brain_reconnected  the brain that wrote it is gone.
REFUSED_WHYS: tuple[str, ...] = (
    "replaced", "aborted", "barge", "session_reset", "brain_reconnected",
)

#: 19.4, carried WITH THE RELATION, not the number: audio `SCHED_RR 50` against
#: the motion tick's 40, "so the PortAudio callback wins when both want a
#: core, which fixes the ~300 ms callback gaps ... that lost speech samples at
#: the ALSA layer. The user explicitly chose 'audio wins over motor'." The
#: stated COST -- EOU inference preempting the motor -- no longer applies, the
#: detector does not load under cortex; the relation should be re-argued on a
#: six-legged body where a dropped tick is not absorbed by a `DT_MAX` clamp.
AUDIO_RT_PRIORITY = 50

#: Rules section 15, carried: ~10 Hz, and the read is blocking USB-HID,
#: "typically <5 ms but can spike". It gets its own thread here for the same
#: reason the old app puts it on `to_thread`.
DOA_POLL_S = 0.10

#: Rules section 15, carried: "Doesn't clear the cache -- the same reading can
#: satisfy a late-arriving final after an early partial."
DOA_MAX_AGE_S = 3.0

#: Contract 3.9: "On change, at most 1 Hz."
SENSORS_MIN_INTERVAL_S = 1.0

#: One shared deadline across every thread this module joins at stop, inside
#: the `audio` teardown bound -- `CameraService.stop`'s discipline, for its
#: reason: N joins at T seconds each is N*T of a budget that has one T.
JOIN_BUDGET_S = 0.25


# ---------------------------------------------------------------------------
# The `error` frame: the one thing with nothing to carry (brief D.8a)
# ---------------------------------------------------------------------------

#: Voice protocol v1 section 5.8 is the whole vocabulary, and section 10.4
#: confirms it: "No new error code: the four of section 5.8 are still the
#: whole list."
ERROR_CODES: tuple[str, ...] = (
    "engine_unavailable",
    "stream_begin_failed",
    "tts_unavailable",
    "tts_backend",
)

#: The codes that end the SESSION. Closed, and short on purpose.
#:
#: `engine_unavailable` is the STT engine being unreachable; the gateway sends
#: it and then closes 4502 (`realtime.py:602-608`), so the close is coming
#: either way and this entry only makes the body's own log say why.
#: `stream_begin_failed` is the STT engine failing to open a stream
#: (`parakeet_cpp_stt.py:150-151`): the socket stays up and transcription is
#: dead on it, which is the one case where staying attached is worse than
#: reconnecting -- a robot that is deaf with a healthy socket.
FATAL_ERROR_CODES: frozenset[str] = frozenset(
    {"engine_unavailable", "stream_begin_failed"}
)


@dataclass
class ErrorDecision:
    """What one `error` frame does. Two booleans and the code that chose them."""

    code: str
    drop_session: bool
    end_speech: bool
    known: bool


def classify_error(frame: dict) -> ErrorDecision:
    """Decide on the frame's own `code`, never on which socket it arrived on.

    THE FAULT THIS EXISTS TO STOP, in the brief's words: "a TTS-side error
    would tear down STT, renumber the diarizer (`speaker_epoch`) and leave the
    robot deaf while the log says it reconnected." On two sockets the app got
    that discrimination for free -- fatal on STT, one `break` on TTS -- and
    "No code field is read; there is no allow-list, no severity, no
    retryable/fatal split" (rules section 7, the row marked the single most
    important one in the file for Part D.2). One socket deletes it.

    WHY THE DEFAULT IS NON-FATAL, which is the load-bearing half.

    An unknown code, or a missing one, ends the speech run and KEEPS the
    session. The two costs are not symmetric:

      * dropping a session that did not need dropping costs deafness for the
        reconnect, plus a diarizer renumber under a fresh `speaker_epoch` --
        the "conflation churn" the keepalive was written against
        (`cortex_client.py:174-184`) -- and every speaker binding keyed on the
        old epoch stops resolving;
      * keeping a session that should have gone costs at most a stalled
        speech run, which `END_IDLE_GRACE_S` already terminates, and the
        gateway CLOSES the socket for anything genuinely fatal to it
        (`engine_unavailable` is followed by close 4502). The close path is
        therefore the backstop under this whole table, and it is the path
        `VoiceLink` backs off on.

    So a new gateway error code arriving at an old body degrades to "that
    reply stopped", not to "the robot went deaf", and making a code fatal is a
    deliberate line in `FATAL_ERROR_CODES` rather than a default.

    `error` on the wire carries `error`, not `code` (voice protocol 5.8:
    `{"type":"error","error":"tts_unavailable","message":"..."}`). Both keys
    are read, `error` first, because the contract's spelling is the one the
    gateway uses and a body that read only `code` would classify every real
    frame as unknown -- the reader-with-no-writer fault, in the one place
    where its cost is the robot's hearing.
    """
    raw = frame.get("error")
    if raw is None:
        raw = frame.get("code")
    code = str(raw or "")
    known = code in ERROR_CODES
    return ErrorDecision(
        code=code,
        drop_session=code in FATAL_ERROR_CODES,
        end_speech=True,
        known=known,
    )


# ---------------------------------------------------------------------------
# The device seam
# ---------------------------------------------------------------------------


class AudioUnavailable(RuntimeError):
    """No `sounddevice`, no PortAudio, or the device would not open.

    `GstUnavailable`'s shape exactly (`shell/camera.py`): it means NOTHING
    LOOKED, so `status.audio` stays `unknown` rather than becoming a fault.
    """


def load_sounddevice():
    """Import PortAudio's binding. THE ONLY `sounddevice` IN THIS PACKAGE.

    Inside a function and behind `try/except ImportError`, for `gi`'s and
    `serial`'s reasons exactly: importing `body.shell.audio` -- which
    `body.shell.app` does unconditionally -- must cost nothing and fail
    nowhere on a box without it.

    UNTESTED UNTIL THE ROBOT: every line below the first `except`. There is no
    `sounddevice` on gx10-1 (checked 2026-09-15: `python -c "import
    sounddevice"` raises `ModuleNotFoundError` in both the system interpreter
    and the workspace `.venv`), so this function has only ever raised here.
    """
    try:
        import sounddevice  # noqa: PLC0415 -- deliberate: see the module docstring
    except ImportError as exc:  # pragma: no cover -- this IS the gx10-1 path
        raise AudioUnavailable(f"sounddevice is not importable: {exc}") from exc
    except OSError as exc:  # pragma: no cover -- PortAudio's own .so is missing
        raise AudioUnavailable(f"PortAudio would not load: {exc}") from exc
    return sounddevice


def load_audioop():
    """Import `audioop`. THE ONLY `audioop` IN THIS PACKAGE, and it is DATED.

    `load_sounddevice`'s and `load_gst`'s shape exactly -- inside a function,
    behind `try/except ImportError` -- but for a reason neither of those has,
    and the reason is a calendar rather than a box:

      **`audioop` is deprecated and is REMOVED IN PYTHON 3.13.** Measured
      2026-09-15: gx10-1's interpreter is 3.12.3 and the robot's
      `/venvs/apps_venv` is 3.12.12; `audioop.mul` is present in both, and
      importing it on both emits

          DeprecationWarning: 'audioop' is deprecated and slated for removal
          in Python 3.13

      verbatim. So this works today on both boxes and stops working on the day
      either venv moves to 3.13 -- which is a dependency on a PYTHON VERSION
      and not on a package anything can pin.

    WHAT HAPPENS ON THAT DAY, IN THE ORDER IT SHOULD HAPPEN. First,
    `tests/body/test_shell_audio.py` goes red here, because it asserts the
    function is importable and has `mul` -- the failure is meant to be a red
    test on a development box, before a wheel is built. If it ever reaches the
    robot anyway, this function raises `AudioUnavailable`, `Gain` records the
    reason on `/status` under `audio_detail.gain`, and the robot keeps its
    voice at full scale with the volume control dead and SAYING it is dead.
    The one outcome that is not allowed is a robot that goes mute or a slider
    that silently stops working, which is the whole of what Part D.9 exists to
    end.

    IT IS NOT A `SEAMS` ENTRY, and that is not an oversight.
    `tests/body/test_shell_packaging.py` allows any name in
    `sys.stdlib_module_names` everywhere and lists only the non-stdlib ones;
    `audioop` is in `sys.stdlib_module_names` on 3.12, so it needs no entry and
    adding one would make the list longer without making it say more. The
    packaging rule still has something to say about it on the day it is
    removed: on a 3.13 interpreter `audioop` is no longer a stdlib name, so
    `test_the_non_stdlib_imports_are_exactly_the_seams_on_the_list` would fail
    too -- a second red test, for free, from a list nobody had to edit.

    WHY THE STANDARD LIBRARY AT ALL, rather than a loop. `body` is
    `dependencies = []` and has no numpy by rule, and the gain runs inside the
    PortAudio output callback on a real-time thread at ~31 Hz. `audioop.mul` is
    C, does exactly this operation on int16 little-endian, and SATURATES on
    overflow rather than wrapping (checked here 2026-09-15: factor 2.0 over
    32767 gives 32767, not -2). A Python loop over 512 samples in the callback
    is the alternative and is roughly three orders of magnitude slower.
    """
    try:
        import audioop  # noqa: PLC0415 -- deliberate: see this docstring
    except ImportError as exc:  # pragma: no cover -- the 3.13 path, not here yet
        raise AudioUnavailable(
            "audioop is not importable, so the volume control is dead: it was "
            f"removed in Python 3.13 and this interpreter is {_python_version()} "
            f"({exc})"
        ) from exc
    return audioop


def _python_version() -> str:
    """`3.12.3`, for the one message that needs to name the interpreter."""
    return "{}.{}.{}".format(*sys.version_info[:3])


def _set_realtime_priority(priority: int = AUDIO_RT_PRIORITY, *, setter=None) -> str:
    """`SCHED_RR` on THIS thread, before PortAudio's callback thread exists.

    19.4, and the half that is easy to get backwards: the old app calls
    `sched_setscheduler(0, ...)` on the main thread of the audio SUBPROCESS,
    before `_AudioSubprocess` is constructed, "because children inherit the
    calling thread's scheduling class, so this single call covers the
    PortAudio callback, the asyncio loop, and `asyncio.to_thread` workers".
    `body-motion.md` 19.4 records the SAME call as the wrong form on the
    motion side -- and both are right, because there the target is a thread
    that already exists and here the whole point is inheritance.

    This shell has no subprocess: the motion tick already runs at `SCHED_RR`
    40 in a thread of THIS process, so raising the process would raise motion
    too and delete the relation the number exists to create. So the call is
    made on the audio device thread, whose only job after it is to open the
    streams -- and PortAudio spawns its callback thread from `Pa_StartStream`,
    on this thread, which is what makes the inheritance work.

    The failure is `logger.warning` and names the capability, which is the
    audio side's level and 19.4 records the motion side's `debug` as a fault:
    "a deploy that skipped `-SkipCap` produces a robot that sounds subtly
    worse and says so once, at warning, at boot."

    UNTESTED UNTIL THE ROBOT on its success path: gx10-1 grants this process
    no `CAP_SYS_NICE`, so only the `PermissionError` branch has ever run here.
    """
    setter = setter or getattr(os, "sched_setscheduler", None)
    if setter is None:  # pragma: no cover -- not Linux
        return "sched_setscheduler is not available on this platform"
    try:
        setter(0, os.SCHED_RR, os.sched_param(priority))
    except (OSError, PermissionError, ValueError, AttributeError) as exc:
        message = (
            f"audio RT scheduling unavailable: {exc} (need CAP_SYS_NICE or "
            f"root; falling back to SCHED_OTHER)"
        )
        log.warning("%s", message)
        return message
    return f"SCHED_RR {priority}"


class Backend:
    """What the audio service needs of a sound card. Four calls, no numpy.

    The seam is the same one `CameraService` has (`backend_factory`): the
    default builds a `PortAudioBackend` that has never run on this box, and
    every test drives a fake through this interface.

    `on_input(pcm_bytes)` -- one mono int16 LE block, already copied.
    `on_output(frames) -> bytes` -- exactly `frames * 2` bytes, always.
    """

    def start(self, *, on_input, on_output) -> None:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def output_time(self) -> float | None:
        """The output stream's own clock, in `time_info`'s domain, or None."""
        return None

    def output_latency_s(self) -> float | None:
        """What the device says its output latency is, or None."""
        return None

    def detail(self) -> dict:
        return {}


class PortAudioBackend(Backend):  # pragma: no cover -- no sound card on gx10-1
    """The real devices. EVERY LINE OF THIS CLASS IS UNTESTED (CLAUDE.md).

    RAW STREAMS, AND WHY THAT IS THE WHOLE NUMPY ARGUMENT

      `sounddevice`'s `InputStream`/`OutputStream` hand the callback a numpy
      array and therefore need numpy. `RawInputStream`/`RawOutputStream` hand
      it a plain buffer. `body` declares no dependencies and has no numpy, so
      this module uses the raw pair and speaks int16 bytes end to end -- which
      is also exactly what the wire wants (PCM16LE, voice protocol 2.1/2.2)
      and what `sfx.py` renders, so nothing converts anything. The old app
      converts twice (`pcm.astype(np.float32) / 32768.0` at
      `audio_subprocess.py:888`) because its speaker is a float32 stream.

    WHAT IS COPIED FROM 19.1, AND WHY

      * **Callback mode on both streams, never read/write mode.** "Callbacks
        fire on a private thread; we marshal data across ... No `to_thread`
        round-trips on the hot path" (`io.py:18-22`). `stream.read()` is the
        obvious API and it is blocking: on the mic that is a thread parked in
        ALSA that cannot be cancelled at teardown, and every timing property
        in rules sections 2 and 4 assumes the callback form.
      * **ch0 is COPIED before the callback returns.** "`indata` ... is reused
        by PortAudio on the next callback; we must copy ch0 before returning"
        (`io.py:201-202`). Pass the buffer through and every queued chunk
        mutates to whatever is captured next -- the VAD sees a repeated last
        32 ms and the transcript is garbage, with nothing erroring. The
        `array` slice below is that copy.
      * **The `time_info` read is bare-excepted AND sanity-bounded.**
        "`time_info` fields are not guaranteed populated by every PortAudio
        host API. Read them bare and an unsupported backend raises INSIDE the
        audio callback, on every callback" (19.1). An unpopulated
        `outputBufferDacTime` of 0.0 would otherwise pin the position for the
        life of the process, which is the speaker's version of the ADC-age
        bound at `io.py:173-180`.
      * **`stop()` then `close()`, both inside one try, the handle cleared
        OUTSIDE it.** "`close()` alone leaves the callback firing until the
        object is collected; calling them in the other order raises. Leaving
        `self._stream` set on the exception path makes `start()` a silent
        no-op for the rest of the process" (19.1).
      * **The devices stop FIRST.** "Stop the ALSA streams first so PortAudio
        callbacks stop firing before we tear down [what] they ...
        `call_soon_threadsafe` into" (`audio_subprocess.py:1691-1693`). Here
        that is the mic queue and the speaker buffer.

    The ALSA aliases are named in config, never hard-coded: `.asoundrc` is
    written by the SDK (`reachy_mini.media.audio_utils.write_asoundrc_to_home`)
    and patched out of band by `robot/tools/patch_asoundrc.py`, which is the
    file that sets the playback dmix buffer `DevicePosition` exists for.

    HOW DEEP THAT BUFFER IS, CORRECTED 2026-09-24 (body 0.8.3). This
    sentence said "the 256 ms playback dmix buffer" until that date, from
    `patch_asoundrc.py:54-55`'s `buffer_size 4096` read at 16 kHz. The app
    itself reads **0.064 s**: `/status` on the live robot reports
    `audio_detail.backend.output_latency_s = 0.064` (2026-09-24T00:0xZ),
    which is `output_latency_s()` below, which is PortAudio's own
    `stream.latency` for the stream this class opened. 64 ms, not 256 ms.

    WHAT THAT READING SETTLES, AND WHAT IT DOES NOT. 19.7's open question is
    whether `patch_asoundrc.py` is still applied on the robot, and **this
    reading does not answer it.** `output_latency_s` is what PortAudio
    reports for the stream that was opened; it is the sum of that stream's
    own period and buffer negotiation and says nothing directly about which
    `buffer_size` line is in the file. What it DOES settle is the number this
    docstring is entitled to use: the depth the running app sees is 64 ms,
    so every argument here that was sized on 256 ms was sized on a figure the
    app does not read. Three readings would close 19.7 and none of them can
    be taken from this box: `cat /etc/asound.conf` and `cat ~/.asoundrc` on
    the Pi (which `buffer_size` is actually in force), and
    `ssh pollen@10.0.0.43 'cat /proc/asound/card*/pcm*p/sub0/hw_params'`
    while the app is speaking (the period and buffer ALSA actually granted).
    All three need a shell on the robot, which this session did not have and
    did not take. **Unresolved, and that is the honest state of it.**
    """

    def __init__(
        self,
        *,
        mic_device: str,
        speaker_device: str,
        mic_rate: int = MIC_RATE,
        speaker_rate: int = SPEAKER_RATE,
        blocksize: int = BLOCKSIZE,
    ) -> None:
        self.mic_device = mic_device
        self.speaker_device = speaker_device
        self.mic_rate = mic_rate
        self.speaker_rate = speaker_rate
        self.blocksize = blocksize
        self._sd = None
        self._in = None
        self._out = None
        self._on_input = None
        self._on_output = None
        self.rt_priority = "not attempted"
        self.callback_overflow_count = 0
        self.callback_other_status_count = 0
        self.adc_age_ms_max = 0.0
        self.dac_time_faults = 0
        self._last_dac: tuple[float, int] | None = None

    # -- lifecycle ----------------------------------------------------------

    def start(self, *, on_input, on_output) -> None:
        self._on_input = on_input
        self._on_output = on_output
        self._sd = load_sounddevice()
        sd = self._sd
        # BEFORE either stream is opened, on this thread. See
        # `_set_realtime_priority`: PortAudio's callback threads are spawned
        # from `Pa_StartStream` on the calling thread and inherit its class.
        self.rt_priority = _set_realtime_priority()
        try:
            self._out = sd.RawOutputStream(
                device=self.speaker_device,
                samplerate=self.speaker_rate,
                blocksize=self.blocksize,
                channels=1,
                dtype="int16",
                callback=self._output_callback,
            )
            self._in = sd.RawInputStream(
                device=self.mic_device,
                samplerate=self.mic_rate,
                blocksize=self.blocksize,
                channels=MIC_CHANNELS,
                dtype="int16",
                callback=self._input_callback,
            )
        except Exception as exc:
            self.stop()
            raise AudioUnavailable(f"could not open the audio devices: {exc}") from exc
        # The speaker starts FIRST and the mic second -- rules section 2's
        # ordering, whose original reason (a 12 s cold EOU load starving the
        # callback) is gone with the detector, and whose surviving reason is
        # that the first sound the app makes is a sound, not a capture.
        self._out.start()
        self._in.start()

    def stop(self) -> None:
        for name in ("_in", "_out"):
            stream = getattr(self, name)
            if stream is None:
                continue
            try:
                stream.stop()
                stream.close()
            except Exception as exc:  # noqa: BLE001 -- 19.1: debug, and clear it
                log.debug("audio stream %s did not close cleanly: %s", name, exc)
            setattr(self, name, None)

    # -- the callbacks, on PortAudio's own threads --------------------------

    def _input_callback(self, indata, frames_n, time_info, status) -> None:
        if status:
            # 19.1: `input_overflow` at INFO and everything else at debug.
            # "those samples are GONE at the ALSA layer ... these are the
            # smoking gun for hardware-level audio loss". `if status:
            # logger.debug(...)` is the obvious one-liner and it is how a
            # robot loses a quarter of its audio for a week with nothing in
            # the journal.
            if getattr(status, "input_overflow", False):
                self.callback_overflow_count += 1
                log.info("mic input overflow (#%d)", self.callback_overflow_count)
            else:
                self.callback_other_status_count += 1
                log.debug("mic callback status: %s", status)
        try:
            age_ms = (time_info.currentTime - time_info.inputBufferAdcTime) * 1000.0
            if 0.0 <= age_ms < 5000.0 and age_ms > self.adc_age_ms_max:
                self.adc_age_ms_max = age_ms
        except Exception:  # noqa: BLE001 -- 19.1: never raise inside a callback
            pass
        block = array.array("h")
        block.frombytes(bytes(indata))
        mono = block[0::MIC_CHANNELS]  # THE COPY. See the class docstring.
        if _BIG_ENDIAN:
            mono.byteswap()
        # BRIEF 662b: the block's ADC time, for `first_in_room`. Bounded the
        # way the DAC time is: an unpopulated field is not a time.
        adc = None
        try:
            adc = float(time_info.inputBufferAdcTime)
            if not (0.0 <= float(time_info.currentTime) - adc < 5.0):
                adc = None
        except Exception:  # noqa: BLE001 -- 19.1: never raise inside a callback
            adc = None
        self._on_input(mono.tobytes(), adc)

    def _output_callback(self, outdata, frames_n, time_info, status) -> None:
        dac = None
        try:
            dac = float(time_info.outputBufferDacTime)
            now = float(time_info.currentTime)
            if not (0.0 <= dac - now < 5.0):
                # An unpopulated field reads as seconds-since-epoch and would
                # pin the position for ever -- `io.py:173-180`'s bound, on the
                # other stream.
                self.dac_time_faults += 1
                dac = None
        except Exception:  # noqa: BLE001
            self.dac_time_faults += 1
            dac = None
        payload = self._on_output(frames_n, dac)
        outdata[: len(payload)] = payload
        if len(payload) < len(outdata):
            outdata[len(payload) :] = b"\x00" * (len(outdata) - len(payload))

    # -- what the position asks of the device -------------------------------

    def output_time(self) -> float | None:
        stream = self._out
        if stream is None:
            return None
        try:
            return float(stream.time)
        except Exception:  # noqa: BLE001
            return None

    def output_latency_s(self) -> float | None:
        stream = self._out
        if stream is None:
            return None
        try:
            return float(stream.latency)
        except Exception:  # noqa: BLE001
            return None

    def detail(self) -> dict:
        return {
            "mic_device": self.mic_device,
            "speaker_device": self.speaker_device,
            "rt_priority": self.rt_priority,
            "input_overflows": self.callback_overflow_count,
            "other_callback_status": self.callback_other_status_count,
            "adc_age_ms_max": round(self.adc_age_ms_max, 2),
            "dac_time_faults": self.dac_time_faults,
            "output_latency_s": self.output_latency_s(),
        }


#: Pinned once, read by the two places that pack or unpack PCM for the wire.
#: 19.3: "native-endian on a big-endian host emits byte-swapped audio that
#: decodes as noise" -- with no error. Never true on the Pi or on a GX10, and
#: therefore never exercised: recorded as untested rather than as handled.
_BIG_ENDIAN = array.array("h", [1]).tobytes()[0] == 0


# ---------------------------------------------------------------------------
# The speaker buffer
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SpeakerMark:
    """One atomic reading of the speaker's counters, taken to be DIFFERENCED.

    TASK 80, body 0.8.3. Every counter on `SpeakerBuffer` is a LIFETIME
    counter -- `underruns` read 24 on the live robot's `/status` at
    2026-09-24T00:0xZ and 650 over ~119.6 h the night before -- and a lifetime
    counter cannot answer "did THIS reply underrun". The answer is a
    difference of two readings, so the readings are an object: taken once
    under the buffer's own lock, at the start of a reply and at its end, and
    subtracted. Taking the fields one at a time instead would read `underruns`
    from one callback and `samples_out` from the next, which is `DevicePosition
    ._block`'s argument about a torn set, on a set that is differenced.

    `peak_buffered` is NOT a lifetime counter and is not differenced: it is a
    running maximum that `mark(reset_peak=True)` restarts, because a maximum
    has no meaningful difference. The reply's peak is the peak since its own
    reset.
    """

    underruns: int
    #: TASK 83, body 0.8.4. The same partial fills as `underruns`, split by
    #: what the device was being handed when it ran short. They sum to
    #: `underruns` by construction -- `pull` raises exactly one of the two on
    #: the same line it raises the total -- and the split is the whole of what
    #: makes "did the speaker starve on THIS reply" answerable: the thinking
    #: loop and the sfx banks share this buffer, and a filler stop ends on a
    #: partial fill exactly as a starved reply does.
    underruns_speech: int
    underruns_filler: int
    clears: int
    cleared_samples: int
    filler_clears: int
    filler_dropped_samples: int
    samples_out: int
    samples_written: int
    buffered: int
    peak_buffered: int


class SpeakerBuffer:
    """The pending audio, the prefill cushion, and the interrupt.

    CARRIED FROM 19.2, WITH THE CONSEQUENCE OF EACH

      * **A deque of `(bytes, offset)` pairs, drained in place.**
        `self._pending[0] = chunk[take:]` is the obvious form and allocates a
        new buffer INSIDE the PortAudio callback, per callback, at 31 Hz, on a
        real-time thread. The tuple form does one integer write.
      * **`write()` appends the caller's bytes by reference.** `bytes` is
        immutable here, which is a property the old app's numpy arrays did not
        have -- it holds a `.copy()` discipline the whole way through
        (`audio_subprocess.py:2458` copies a bank clip before mixing "for
        exactly this reason; drop that `.copy()` and the bank itself is
        permanently corrupted"). Immutability makes that class of fault
        impossible here rather than documented, which is why `sfx.py` renders
        to `bytes`.
      * **The backpressure wait.** The old app builds this out of a lock and
        an `asyncio.Event` and has to clear the event UNDER the lock and await
        it OUTSIDE, "so the callback can't slip a set() between this check and
        the await" -- a lost wakeup that would hang a reply for ever.
        `threading.Condition.wait` releases the lock atomically as part of the
        wait, so the window it guards does not exist. That is the same
        hazard, made impossible rather than handled.
      * **`clear()` is callable from any thread**, and it notifies OUTSIDE
        nothing -- the condition is the lock, so the notify happens under it,
        which for a `Condition` is the correct side. The interrupt path does
        not hold a lock across an event-loop hop here because there is no
        event loop.

    UNDERRUNS are counted the old app's way and only the old app's way:
    "A fully-empty buffer (`written == 0`) is silence-by-design (pre-first-
    write, post-interrupt, or end-of-utterance tail)" (`io.py:412-418`). A
    counter whose definition was wrong once is carried with its definition.
    Brief 591 (body 0.8.21) finishes that sentence: the end-of-utterance tail
    is also the LAST block's partial fill, so a partial fill is held and
    counted only when the same utterance's audio follows it (see `pull`).
    """

    def __init__(self, rate: int = SPEAKER_RATE, *, high_water_s: float = SPEAKER_HIGH_WATER_S,
                 prefill_ms: float = PREFILL_MS, blocksize: int = BLOCKSIZE,
                 clock=None) -> None:
        self.rate = rate
        #: TASK 80. `shell/clock.py`'s `Clock`, or None in a test that does not
        #: care. It is here for ONE reason: the underrun line's timestamp. The
        #: monotonic clock is what this module measures with everywhere else,
        #: and the ISO stamp is derived from it through `Clock.iso_at`, which
        #: returns None when the wall clock is not synced -- the Pi has no RTC
        #: and is hours in the past for the first minutes of every boot
        #: (`shell/clock.py`'s module docstring). So the line carries BOTH: the
        #: ISO stamp for joining against the brain's ledger, and `mono_s`,
        #: which is true whatever the wall clock says. A body given no clock
        #: logs `wall` as `unsynced` and loses nothing else.
        self._clock = clock
        self.high_water_samples = int(rate * high_water_s)
        self.prefill_samples = int(rate * prefill_ms / 1000.0)
        self._reprime_after_cbs = max(1, int(rate * REPRIME_IDLE_S / blocksize))
        self._cond = threading.Condition()
        #: `(chunk, offset, is_speech, is_cue)`. THE THIRD FIELD IS THE WHOLE
        #: OF THE FILLER FLUSH. `docs/rules/body-audio.md` section 14 carries
        #: the old app's flush with its safety argument -- "on the
        #: running->stopped transition the speaker buffer holds only thinking
        #: ambient, never speech. Clearing it there is therefore safe" -- and
        #: its port note: "separate them and this flush eats a reply". The
        #: port could not prove that mutual exclusion on a socket the gateway
        #: drives, so the flush was dropped and the queued blips came back
        #: (`docs/rules/body-audio.md:302`). Tagging the chunk makes the proof
        #: unnecessary rather than hard: `drop_filler` cannot reach a speech
        #: chunk, so there is no exclusion left to violate.
        #:
        #: THE FOURTH FIELD IS THE ONE-SHOT CUE (2026-09-23). Filler is two
        #: different things wearing one flag: the thinking LOOP, which must be
        #: flushed or it plays under the reply, and a one-shot CUE from a bank
        #: (`tool`, and any other `sfx` frame that is not a loop), which has
        #: no reason to be deleted by the reply it was sent to precede. With
        #: one flag the cue was collateral: the model's usual ordering is to
        #: call its tool BEFORE it speaks, so the cue was queued and then
        #: deterministically dropped by the `audio.start` flush, counted as
        #: played and never heard. `speech` is not the lever -- that flag
        #: means the reply's own audio and is what the first-speech stamp is
        #: taken on, so a cue wearing it would stamp a beep as the reply -- so
        #: the cue is its own narrow third category: kept by `drop_filler`,
        #: dropped by `clear` like everything else, never speech.
        self._pending: deque[tuple[bytes, int, bool, bool]] = deque()
        self._buffered = 0
        self._priming = True
        self._silent_cbs = 0
        #: Every sample this stream has handed the device, ever. Monotonic,
        #: and the origin of every playback position.
        self.samples_out = 0
        self.samples_written = 0
        self.underruns = 0
        #: TASK 83, body 0.8.4. `underruns` UNCHANGED in meaning -- it is what
        #: `/status` has published since 0.8.0 and what the journal line's `n`
        #: is an ordinal of -- and these two beside it, summing to it. See
        #: `SpeakerMark` for why the undivided number cannot answer the
        #: question a per-reply record is for.
        self.underruns_speech = 0
        self.underruns_filler = 0
        self.clears = 0
        #: A SECOND generation counter, for filler only. `clears` fails every
        #: blocked `write()`, speech included, which is exactly what a barge
        #: wants and exactly what a filler flush must not do. This one fails
        #: only the filler writer that was parked on backpressure when the
        #: flush happened -- which is the thinking loop, and failing its write
        #: is how the loop learns to stop instead of enqueueing one more blip
        #: into the gap the flush just made.
        self.filler_clears = 0
        self.filler_dropped_samples = 0
        #: The device-axis index of the first NON-FILLER sample handed to the
        #: device since `arm_first_speech`. `None` until it happens, which is
        #: a reading and not a gap: it means the reply has been received and
        #: not yet heard.
        self.first_speech_out: int | None = None
        self._stamp_armed = False
        self._closed = False
        #: TASK 80. How many samples `clear()` has thrown away, ever. `clears`
        #: counts the EVENTS and has since Part D; this counts the AUDIO, and
        #: it is the only drop counter in this class that can have taken
        #: SPEECH with it (`drop_filler` cannot, by construction). A per-reply
        #: record that reported only `filler_dropped_samples` would report the
        #: one kind of drop the listener was never going to hear.
        self.cleared_samples = 0
        #: TASK 80. The high-water mark of `_buffered` since the last
        #: `mark(reset_peak=True)`. Raised in `write()` and nowhere else,
        #: because `write` is the only method that RAISES `_buffered` -- `pull`
        #: and the two drops only lower it -- so one comparison under a lock
        #: the writer already holds is the whole of it.
        self.peak_buffered = 0
        #: TASK 80, the underrun line's rate limit. `-inf` so the FIRST
        #: underrun of a process always logs; see `UNDERRUN_LOG_PERIOD_S`.
        self._underrun_logged_mono = float("-inf")
        #: Underruns since the last line that printed. Rides on the next one.
        self._underruns_since_log = 0
        #: BRIEF 591. The partial fill not yet known to be an underrun:
        #: `(was_speech, need, wrote, buffered, mono)`, or None. See `pull`.
        self._dry: tuple[bool, int, int, int, float] | None = None
        #: BRIEF 675, body 0.8.32. Did the LAST block the device was handed
        #: fill completely and carry speech? A dry that ends on a 512-sample
        #: boundary has no partial fill -- the last full block, then a block of
        #: nothing -- so `_dry` never saw it and `underruns_speech` read 0 on a
        #: gap the listener heard. This is what lets the empty block be held
        #: as a dry too.
        self._last_full_speech = False
        #: BRIEF 840. The level of the speech being handed to the device, 0..1
        #: (`speech_level`). Written only by `pull` (PortAudio's thread) and
        #: zeroed by `clear` and `close`; read by the motion tick as one float,
        #: which is atomic, so no lock is taken on either side for it.
        self._speech_level = 0.0

    @property
    def speech_level(self) -> float:
        """BRIEF 840: how loud the reply's speech is where the device is
        playing it, 0..1 -- the speech wobble's amplitude. 0.0 when no
        speech plays (filler and cues never count), decaying at
        `SPEECH_LEVEL_DECAY_PER_S` after the last speech block."""
        return self._speech_level

    def _note_speech_level(self, sum_sq: float, n: int, frames_n: int) -> None:
        """One block's update. Called by `pull` under its lock."""
        level = self._speech_level
        if n > 0:
            rms = math.sqrt(sum_sq / n) / 32768.0
            raw = min(1.0, rms * SPEECH_LEVEL_GAIN)
            level = SPEECH_LEVEL_SMOOTHING * raw + (1.0 - SPEECH_LEVEL_SMOOTHING) * level
        elif level > 0.0:
            level *= math.exp(-SPEECH_LEVEL_DECAY_PER_S * frames_n / float(self.rate))
        self._speech_level = level if level >= SPEECH_LEVEL_FLOOR else 0.0

    # -- the producer side --------------------------------------------------

    def write(
        self,
        pcm: bytes,
        *,
        timeout: float | None = None,
        speech: bool = False,
        cue: bool = False,
        filler_gen: int | None = None,
        gen: int | None = None,
    ) -> bool:
        """Block above the high-water mark. False if the buffer was cleared.

        `speech=True` marks the chunk as the reply's own audio: the one kind
        `drop_filler` will not touch, and the kind the first-speech stamp is
        taken on. Everything else -- the sfx banks, the thinking intro and its
        loop -- is filler, and the DEFAULT is filler because a new call site
        that forgets the flag should be flushable, not unflushable.

        `cue=True` marks a ONE-SHOT clip from a bank: still not speech, still
        no stamp, still dropped by `clear()` -- but kept by `drop_filler`,
        because the flush exists to stop the thinking LOOP playing under the
        reply and a cue is not a loop. The tool cue is the case: it is issued
        before the reply by the ordering the model usually takes, so under one
        flag it was queued and then deleted by the `audio.start` flush every
        time. It is exempt from `filler_gen` for the same reason -- that
        generation is how the loop learns to stop, and a cue has nothing to
        stop. See `_pending`'s comment for why `speech=True` is the wrong
        lever here.

        `gen` is `filler_gen`'s twin for the SPEECH path and it is what makes
        the 0.8.4 handoff safe (task 83). `_pcm_writer_loop` reads `clears`,
        then checks the run's cancel state, then calls this; if a
        `speaker.clear()` lands in the window between the read and the enqueue
        the generation has moved and the chunk is REFUSED rather than dropped
        into a buffer the cancel has just emptied. That closes the one order
        in which a cancelled reply's audio could still have reached the
        device: cancel sets the flag, drains the handoff and clears -- so a
        writer that got past the flag check must have read `clears` before the
        clear, and is refused here. Without it the writer would have to clear
        the buffer a second time on its way out, which would put a `clears`
        delta of 1 or 2 on the reply's own `speaker_report` depending on
        thread scheduling.

        `filler_gen` closes the last race in the flush. The thinking loop
        reads `filler_clears` BEFORE it decides to write; if a flush lands in
        the window between that decision and this enqueue, the generation has
        moved and the write is refused rather than dropping one more blip into
        the gap the flush just opened.

        "the device's natural rate-of-consumption provides the real-time
        pacing for free" (`io.py:234-238`) -- which is also what makes the
        thinking loop's cadence the speaker's backpressure and not a timer
        (rules section 14, and Part D.5's "never from the body's own timer").
        """
        if not pcm:
            return True
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            generation = self.clears if gen is None else gen
            filler_generation = self.filler_clears if filler_gen is None else filler_gen
            while (
                not self._closed
                and self._buffered >= self.high_water_samples
                and self.clears == generation
                and (speech or cue or self.filler_clears == filler_generation)
            ):
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    return False
                self._cond.wait(remaining if remaining is not None else 0.25)
            if self._closed or self.clears != generation:
                return False
            if not speech and not cue and self.filler_clears != filler_generation:
                return False
            self._pending.append((pcm, 0, speech, cue))
            self._buffered += len(pcm) // 2
            self.samples_written += len(pcm) // 2
            # TASK 80. The ONE place `_buffered` rises, so the one place the
            # per-reply peak can move. Under the lock the writer already holds.
            if self._buffered > self.peak_buffered:
                self.peak_buffered = self._buffered
            return True

    def clear(self) -> None:
        """Drop everything pending and re-arm the cushion.

        "Re-cushion the next utterance after a barge-in / interrupt"
        (`io.py:380`). `clears` is a generation counter, so a `write()` that
        was blocked on backpressure when the clear happened returns False
        instead of quietly enqueueing its chunk into the emptied buffer --
        which is the "audio cuts, tiny gap, fragment plays, cuts again"
        symptom `audio_subprocess.py:890-901` describes and re-checks for by
        hand after every write. Here the generation makes the re-check
        unnecessary; the caller still re-checks, because one of the two is
        cheap and the symptom reads as a gateway fault.
        """
        with self._cond:
            self._pending.clear()
            # TASK 80. Counted BEFORE the zeroing, because after it there is
            # nothing left to count. This is the drop that can take speech.
            self.cleared_samples += self._buffered
            self._buffered = 0
            self._priming = True
            self._silent_cbs = 0
            self.clears += 1
            # A clear takes the filler with it, so a filler writer parked on
            # backpressure is released by the same generation move.
            self.filler_clears += 1
            self.first_speech_out = None
            self._stamp_armed = False
            self._dry = None
            self._last_full_speech = False
            # BRIEF 840: a barge stops the head's speech movement with the audio.
            self._speech_level = 0.0
            self._cond.notify_all()

    def drop_filler(self) -> int:
        """Drop every QUEUED LOOP sample. Returns how many. Never speech.

        AND NEVER A ONE-SHOT CUE (2026-09-23). `_pending`'s fourth field says
        why: the flush's job is the thinking loop, and a `tool` cue queued
        ahead of the reply it announces is not what this is for. The cost is
        named rather than hidden -- the reply now waits behind at most one
        cue, which for the `tool` bank is 0.39 to 0.54 s -- and a barge still
        takes everything, because that is `clear()`.

        THE SEAM, AND WHY IT IS THIS ONE. Filler and speech share one FIFO
        (`_on_pcm` and the sfx writers both call `write`), so the old app's
        `speaker.clear()` is the wrong instrument here twice over: it drops
        the reply's own queued audio, and it moves `clears`, which fails a
        speech `write()` that was parked on backpressure -- the "audio cuts,
        tiny gap, fragment plays, cuts again" symptom `clear`'s own docstring
        describes. This walks the deque instead and keeps every speech chunk
        in order, including a partially-drained one at the head, so it is
        incapable of cutting a reply that is already legitimately queued.

        THE GAP IT LEAVES, AND WHY THE BARGE LOGIC DOES NOT MISREAD IT.
        `samples_out` is not touched: it counts what the CALLBACK took,
        silence included, and the callback keeps taking blocks at the same
        rate whether they hold blips or zeros. So `DevicePosition`, the
        `playback` position and the gateway's barge gate see exactly what they
        saw before -- the audio in the gap is silence rather than blips, which
        is the point. What does change is the cushion: if the drop empties the
        buffer, the prefill is re-armed (`clear`'s "re-cushion the next
        utterance"), because the 80 ms lead is what stops the first speech
        block skipping, and a buffer taken to zero has no lead left.
        """
        with self._cond:
            kept: deque[tuple[bytes, int, bool, bool]] = deque()
            dropped = 0
            for chunk, offset, is_speech, is_cue in self._pending:
                if is_speech or is_cue:
                    kept.append((chunk, offset, is_speech, is_cue))
                else:
                    dropped += (len(chunk) - offset) // 2
            if not dropped:
                return 0
            self._pending = kept
            self._buffered -= dropped
            if self._buffered <= 0:
                self._buffered = 0
                self._priming = True
                self._silent_cbs = 0
            self.filler_clears += 1
            self.filler_dropped_samples += dropped
            self._cond.notify_all()
            return dropped

    def arm_first_speech(self) -> None:
        """Start a new utterance's first-speech stamp. See `first_speech_out`."""
        with self._cond:
            self.first_speech_out = None
            self._stamp_armed = True
            # BRIEF 591: a new utterance. The last one's held partial fill was
            # its last block, never a dry speaker inside it.
            self._dry = None
            self._last_full_speech = False

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._pending.clear()
            self._buffered = 0
            self._dry = None
            self._last_full_speech = False
            # BRIEF 840: a stopped speaker leaves no level for the head to follow.
            self._speech_level = 0.0
            self._cond.notify_all()

    # -- the consumer side, on PortAudio's thread ---------------------------

    def pull(self, frames_n: int) -> bytes:
        """Exactly `frames_n` samples, padded with silence. Never raises.

        The priming gate is carried: while `_priming`, the callback plays
        silence until `prefill_samples` are buffered. "Holding silence here is
        by-design (building the lead), NOT an underrun -- so it isn't
        counted" (`io.py:423-425`).
        """
        need = frames_n * 2
        out = bytearray()
        # TASK 83, body 0.8.4. Set by the take loop below when any of what the
        # device is handed this block is the REPLY's own audio, and read once,
        # inside the partial-fill branch. A block that is all filler and runs
        # short is a filler underrun; a block with one speech sample in it is
        # a speech underrun, because the listener heard a gap in the reply.
        took_speech = False
        #: BRIEF 840: the speech samples handed over this block, for the level.
        speech_sq = 0.0
        speech_n = 0
        with self._cond:
            if self._priming:
                if self._buffered < self.prefill_samples:
                    self._note_speech_level(0.0, 0, frames_n)
                    self.samples_out += frames_n
                    return b"\x00" * need
                self._priming = False
            while self._pending and len(out) < need:
                chunk, offset, is_speech, is_cue = self._pending[0]
                take = min(need - len(out), len(chunk) - offset)
                if (
                    take
                    and is_speech
                    and self._stamp_armed
                    and self.first_speech_out is None
                ):
                    # THE FIRST-SPEECH STAMP, and it is taken HERE because
                    # here is the only place a sample stops being queued and
                    # starts being handed to the device. `samples_out` is
                    # still this block's FIRST index (it is advanced at the
                    # bottom of this method), so adding what has already been
                    # emitted into `out` gives the device-axis index of the
                    # first non-filler sample exactly -- not the block it
                    # landed in, and not the first sample of any kind.
                    self.first_speech_out = self.samples_out + len(out) // 2
                if take and is_speech:
                    took_speech = True
                    # BRIEF 840: strided, over a view -- no copy on this thread.
                    view = memoryview(chunk)[offset : offset + take].cast("h")
                    picked = view[::SPEECH_LEVEL_STRIDE]
                    speech_sq += float(sum(v * v for v in picked))
                    speech_n += len(picked)
                out += chunk[offset : offset + take]
                if offset + take >= len(chunk):
                    self._pending.popleft()
                else:
                    self._pending[0] = (chunk, offset + take, is_speech, is_cue)
                self._buffered -= take // 2
            written = len(out)
            # BRIEF 591, body 0.8.21. A partial fill is counted only when the
            # SAME utterance's audio FOLLOWS it -- the speaker ran dry between
            # the reply's first and last frame. Until then it is `_dry`, held:
            # the last block of every reply is a partial fill too (its final
            # samples, then zeros), and that is the reply ENDING, not a dry
            # speaker. Counted at once, it put `underruns_speech: 1` on every
            # reply whose length was not a whole number of blocks (the ledger
            # since 2026-11-15: 0 on 52 of 55 replies a whole number of blocks
            # long, at least 1 on 111 of 111 whose last block held more than
            # the drain floor). A held speech dry is committed by later SPEECH
            # and a held filler dry by any later audio; `arm_first_speech`,
            # `clear` and `close` end the utterance and drop it uncounted.
            if self._dry is not None and written and (took_speech or not self._dry[0]):
                was_speech, dry_need, dry_wrote, dry_left, dry_mono = self._dry
                self._dry = None
                # `io.py:445-452`: only a PARTIAL fill is an underrun.
                self.underruns += 1
                # TASK 83, body 0.8.4. On the SAME line as the total, so the
                # two can never disagree with it: a split maintained anywhere
                # else is a second writer of one quantity.
                if was_speech:
                    self.underruns_speech += 1
                else:
                    self.underruns_filler += 1
                # TASK 80, body 0.8.3, and it is INSIDE this branch on purpose:
                # the zero-fill below is a SILENT CALLBACK, not an underrun
                # (`io.py:412-418`), so a line there would make the
                # pre-first-write silence, the post-barge silence and every
                # end-of-utterance tail read as a fault. Stamped with the
                # partial fill's own instant, not this later one.
                # Rate-limited; `UNDERRUN_LOG_PERIOD_S` carries the budget.
                self._note_underrun(dry_need, dry_wrote, buffered=dry_left, mono=dry_mono)
            if written == 0 and self._dry is None and self._last_full_speech:
                # BRIEF 675, body 0.8.32: the speech ran out EXACTLY on a block
                # boundary. Held like a partial fill -- committed only if the
                # same utterance's speech follows -- so a reply that simply
                # ended on a whole block still reads 0.
                self._dry = (
                    True,
                    need // 2,
                    0,
                    self._buffered,
                    self._clock.mono() if self._clock is not None else time.monotonic(),
                )
            self._last_full_speech = written == need and took_speech
            if 0 < written < need:
                self._dry = (
                    took_speech,
                    need // 2,
                    written // 2,
                    self._buffered,
                    self._clock.mono() if self._clock is not None else time.monotonic(),
                )
            if written == 0:
                self._silent_cbs += 1
                if self._silent_cbs >= self._reprime_after_cbs:
                    # Counted in CALLBACKS, not wall clock -- `io.py:295-301`,
                    # and that unit is the whole point of the rule.
                    self._priming = True
                    self._silent_cbs = 0
            else:
                self._silent_cbs = 0
            if written < need:
                out += b"\x00" * (need - written)
            self._note_speech_level(speech_sq, speech_n, frames_n)
            if self._buffered < self.high_water_samples:
                self._cond.notify_all()
            self.samples_out += frames_n
            return bytes(out)

    def _note_underrun(
        self,
        need_samples: int,
        written_samples: int,
        *,
        buffered: int | None = None,
        mono: float | None = None,
    ) -> None:
        """One journal line for a partial fill, at most one per period.

        CALLED WITH `self._cond` HELD, from PortAudio's output callback. The
        cost of that is one `log.warning` -- at most one every
        `UNDERRUN_LOG_PERIOD_S` -- inside the window a `write()` may be
        waiting on, and it is paid deliberately: the buffer is already
        starving when this runs, so the thing being delayed is a write into a
        buffer that has nothing to play anyway.

        WHAT IS ON THE LINE, AND WHY EACH FIELD IS THERE. The question this
        exists to answer is "did the Pi underrun while it was speaking to
        Ryan, and where in the brain's ledger does that moment sit" -- which
        `SpeakerBuffer.detail()`'s cumulative counters cannot answer for any
        past reply, because they carry no time and no run.

          `wall`        the ISO-8601-with-Z stamp, DERIVED FROM THE MONOTONIC
                        clock through `Clock.iso_at` -- the same spelling
                        `body.frames.iso_ms` puts on every frame, so a reader
                        can sort this line into the ledger's rows directly.
                        `unsynced` when the Pi has not synced its clock, which
                        is a reading and not a gap.
          `mono_s`      the monotonic instant. True even when `wall` is not.
          `n`           the underrun's ORDINAL, after the increment, so a line
                        joins to `/status`'s lifetime `underruns`.
          `since_last`  how many underruns the rate limit suppressed since the
                        previous line. This is what stops the cap losing a
                        storm's size.
          `need`/`wrote` samples asked for by the device and samples there
                        were. `need - wrote` is the silence the listener got.
          `buffered`    what was left in the queue: zero means the producer is
                        behind, non-zero means a chunk boundary was hit.

        No f-string and no formatting is done unless the line will actually
        print: everything below the period check is `log.warning`'s own lazy
        `%` interpolation, which the logging module skips when the level is
        off. The one allocation on the hot path is the integer compare.
        """
        self._underruns_since_log += 1
        if mono is None:
            mono = self._clock.mono() if self._clock is not None else time.monotonic()
        if mono - self._underrun_logged_mono < UNDERRUN_LOG_PERIOD_S:
            return
        suppressed = self._underruns_since_log - 1
        self._underrun_logged_mono = mono
        self._underruns_since_log = 0
        wall = None
        if self._clock is not None:
            try:
                wall = self._clock.iso_at(mono)
            except AttributeError:  # pragma: no cover -- a clock without iso_at
                wall = None
        log.warning(
            "speaker underrun wall=%s mono_s=%.6f n=%d since_last=%d "
            "need=%d wrote=%d buffered=%d (partial fill; a zero fill is a "
            "silent callback and is not counted)",
            wall or "unsynced", mono, self.underruns, suppressed,
            need_samples, written_samples,
            self._buffered if buffered is None else buffered,
        )

    def reset_peak(self) -> int:
        """Restart the per-reply high-water mark at the CURRENT depth.

        Separate from `mark()` and called at a different instant, which is the
        whole reason it is its own method. `_on_audio_start` takes its mark
        BEFORE the run-start filler flush -- the flush is dropping filler ON
        BEHALF OF THIS REPLY and belongs in this reply's
        `filler_dropped_samples` -- and resets the peak AFTER it, because
        before the flush the depth is whatever the thinking loop had queued,
        up to the 3.0 s high-water mark. That number is already reported once,
        as `playback.buffered_samples_at_start`; letting it seed this peak
        would make every reply's maximum a restatement of the filler it was
        queued behind rather than a measurement of its own backlog.
        """
        with self._cond:
            self.peak_buffered = self._buffered
            return self.peak_buffered

    def mark(self) -> SpeakerMark:
        """One atomic reading of every counter. See `SpeakerMark`."""
        with self._cond:
            return SpeakerMark(
                underruns=self.underruns,
                underruns_speech=self.underruns_speech,
                underruns_filler=self.underruns_filler,
                clears=self.clears,
                cleared_samples=self.cleared_samples,
                filler_clears=self.filler_clears,
                filler_dropped_samples=self.filler_dropped_samples,
                samples_out=self.samples_out,
                samples_written=self.samples_written,
                buffered=self._buffered,
                peak_buffered=self.peak_buffered,
            )

    @property
    def buffered_samples(self) -> int:
        with self._cond:
            return self._buffered

    def detail(self) -> dict:
        with self._cond:
            return {
                "buffered_samples": self._buffered,
                "samples_written": self.samples_written,
                "samples_out": self.samples_out,
                "underruns": self.underruns,
                # TASK 83, body 0.8.4. BESIDE the lifetime total and not
                # instead of it: `underruns` keeps the meaning every earlier
                # reading of `/status` was taken under.
                "underruns_speech": self.underruns_speech,
                "underruns_filler": self.underruns_filler,
                "clears": self.clears,
                "filler_clears": self.filler_clears,
                "filler_dropped_samples": self.filler_dropped_samples,
                # TASK 80. Beside `clears`, which counts the events: this
                # counts the AUDIO those events threw away, speech included.
                "cleared_samples": self.cleared_samples,
                "peak_buffered": self.peak_buffered,
                "first_speech_out": self.first_speech_out,
                "priming": self._priming,
                "high_water_samples": self.high_water_samples,
                "prefill_samples": self.prefill_samples,
            }


# ---------------------------------------------------------------------------
# The volume -- contract 4.14, task 39 Part D.9
# ---------------------------------------------------------------------------


class Gain:
    """The speaker level, as ONE multiplication in the output callback.

    RYAN, 2026-09-15: "the console doesn't change the volume of the robot."
    He was right, and there had never been a path for it to. The console route
    validated a level and stored it; body protocol v1 declared no `volume`
    frame and v2 kept it that way; and all three level controls this robot
    actually has are dead ends (`docs/rules/body-audio.md`): the old app's
    volume scales are read at MODULE IMPORT so changing one needs a subprocess
    restart, the USB card's ALSA mixer is decorative, and the daemon's
    PipeWire volume acts on an empty graph. A software gain on this body's own
    playback path is the only control left, which is why this is a Part D item
    and not a console fix.

    WHY THE CALLBACK AND NOT THE WRITE, WHICH IS THE WHOLE DESIGN

      `SpeakerBuffer` holds up to `SPEAKER_HIGH_WATER_S` = 3.0 s. Scaling audio
      as it is WRITTEN only touches audio not yet buffered, so the worst case
      is three seconds still playing at the old level -- the console's broken
      feel again, just shorter. `AudioService._on_playback_need` is the only
      place where "the next block the device gets" and "the level right now"
      are the same instant, so that is where the multiplication goes, and a
      level change mid-playback changes the NEXT buffer. There is a test for
      exactly that sentence.

    WHY IT MULTIPLIES VALUES AND TOUCHES NO SAMPLE COUNT

      `played_clause_prefix(text, played_fraction)` is pure, and
      `played_fraction` comes from `DevicePosition`, built from
      `outputBufferDacTime`, `first_sample` and `frames_n` -- a sample count
      and a clock. Amplitude appears nowhere. So the heard-text estimate the
      brain reads is orthogonal to the level BY CONSTRUCTION, and the
      conformance test asserts it rather than noting it: a future gain
      implemented by dropping or padding samples (the lazy way to fade) would
      make that estimate lie to the brain about what Ryan actually heard, and
      the test is what fails instead of the transcript.

    WHY THERE IS EXACTLY ONE OF THESE, AND THE SFX BANKS ARE NOT A SECOND

      `sfx` clips are written into the same `SpeakerBuffer` and therefore pass
      through this same one multiplication. `SfxBanks`' `beep_volume`,
      `chirp_volume` and `thinking_volume` are BALANCE BETWEEN THE FAMILIES --
      runtime settings now rather than the old app's import-time reads, so a
      body can re-render them without a restart -- and they must never carry
      the level as well. A bank rendered at level 10 and then played through a
      gain of 0.10 is a beep at one percent, which is a beep nobody hears and
      nothing reports. `test_shell_audio.py` asserts, by walking this module's
      AST, that there is exactly ONE `audioop.mul` call site in the package, so
      the second multiplication cannot be added without the check failing.

    THE LEVEL IS LINEAR IN AMPLITUDE, AND THAT IS MARKED FOR RYAN'S EAR

      `factor = level / 100`, which is what `audioop.mul` does and what the
      contract says. It is not a perceptual curve: level 50 is -6 dB, not the
      "half as loud" a listener may expect (that would be about level 32). No
      curve has been measured on this speaker, so the honest choice is the one
      a reader can check, and `_factor_for` is the one line that changes if
      Ryan asks for a different feel. `sfx.py` marks its own levels the same
      way for the same reason.
    """

    def __init__(self, level: int = DEFAULT_VOLUME_LEVEL, *, loader=None) -> None:
        loader = loader or load_audioop
        self._mul = None
        #: None while the gain works; the words otherwise, for `/status`. See
        #: `load_audioop`: on Python 3.13 the import is gone, and the rule is
        #: that the robot keeps its voice at full scale and SAYS the control is
        #: dead -- never that it goes mute, and never that it stays silent
        #: about a slider that no longer does anything.
        self.unavailable_reason: str | None = None
        try:
            # Resolved ONCE, here, and not per callback: an import inside the
            # real-time callback would pay `sys.modules` lookup and the
            # DeprecationWarning machinery 31 times a second for a name that
            # cannot change.
            self._mul = loader().mul
        except AudioUnavailable as exc:
            self.unavailable_reason = str(exc)
            log.warning("volume control is not available: %s", exc)
        self.level = DEFAULT_VOLUME_LEVEL
        self._factor = 1.0
        self.changes = 0
        self.set_level(level)

    # -- the level ----------------------------------------------------------

    @staticmethod
    def _factor_for(level: int) -> float:
        """0-100 to a multiplier. The one line a perceptual curve would change."""
        return level / float(frames.VOLUME_MAX)

    def set_level(self, level: int) -> int:
        """Clamp to 0-100 and store. Returns the level actually in force.

        CLAMPED AND NOT REFUSED, and this is the one place in the volume path
        that clamps. The brain's builder refuses an out-of-range level and the
        console route refuses one with 422, so both ends are closed already;
        what this bound buys is that `_factor` can never exceed 1.0, which is
        what makes `audioop.mul`'s overflow behaviour something this code never
        has to think about. A trap made impossible rather than named.
        """
        try:
            level = int(level)
        except (TypeError, ValueError):
            return self.level
        level = min(frames.VOLUME_MAX, max(frames.VOLUME_MIN, level))
        if level != self.level:
            self.changes += 1
            log.info("speaker level %d -> %d", self.level, level)
        self.level = level
        self._factor = self._factor_for(level)
        return level

    @property
    def factor(self) -> float:
        return self._factor

    # -- the hot path, on PortAudio's own thread ----------------------------

    def apply(self, pcm: bytes) -> bytes:
        """One block, scaled. Called once per output callback, ~31 Hz.

        Measured on gx10-1 2026-09-15: 0.36 us for a 512-sample block, which is
        0.001 % of one core at the callback rate. The two early returns are not
        an optimisation -- they are what makes "the level is 100" and "there is
        no gain in the path" the same bytes, so a body at full scale is
        byte-identical to a body from before this part existed.
        """
        if not pcm or self._factor == 1.0 or self._mul is None:
            return pcm
        return self._mul(pcm, 2, self._factor)

    def detail(self) -> dict:
        return {
            "level": self.level,
            "factor": round(self._factor, 4),
            "changes": self.changes,
            "available": self._mul is not None,
            "unavailable_reason": self.unavailable_reason,
        }


# ---------------------------------------------------------------------------
# The playback position -- brief D.8c
# ---------------------------------------------------------------------------


#: BRIEF 662b, body 0.8.31: the `first_in_room` instrument. How far above its
#: level in the `FIRST_IN_ROOM_PRE_S` before the reply's first speech sample
#: reached the DAC the microphone must rise to count as the reply heard in the
#: room, and how long after that sample the rise may come.
FIRST_IN_ROOM_RISE_DB = 10.0
FIRST_IN_ROOM_PRE_S = 0.2
FIRST_IN_ROOM_WINDOW_S = 2.0
#: Mic blocks kept, as `(adc_time, level_db)` and nothing else: ~8 s at 32 ms.
MIC_LEVEL_BLOCKS = 256
#: The floor a silent block is clamped to, so `log10(0)` never happens.
MIC_LEVEL_FLOOR_DB = -120.0


def block_level_db(pcm: bytes) -> float:
    """One mono int16 block's RMS level in dBFS. No audio is kept."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if _BIG_ENDIAN:
        samples.byteswap()
    if not samples:
        return MIC_LEVEL_FLOOR_DB
    mean_sq = sum(v * v for v in samples) / len(samples)
    if mean_sq <= 0:
        return MIC_LEVEL_FLOOR_DB
    return max(MIC_LEVEL_FLOOR_DB, 10.0 * math.log10(mean_sq / (32768.0 ** 2)))


def first_rise(
    levels, t0: float | None, *, final: bool = False,
    pre_s: float = FIRST_IN_ROOM_PRE_S,
    rise_db: float = FIRST_IN_ROOM_RISE_DB,
    window_s: float = FIRST_IN_ROOM_WINDOW_S,
) -> tuple[float | None, str]:
    """BRIEF 662b. When the mic first rose `rise_db` over its own pre-speech level.

    `levels` is `(adc_time, level_db)` per capture block and `t0` is the DAC
    time of the reply's first speech sample, both on PortAudio's stream clock.
    The baseline is the mean POWER of the blocks in `[t0 - pre_s, t0)`; the
    answer is the first block at or after `t0` (within `window_s`) whose level
    is `rise_db` above it, as milliseconds after `t0` -- block-quantised, 32 ms
    at 512 samples. `(None, why)` whenever it cannot be said: `no_clock`,
    `no_baseline`, `pending` (the capture has not yet reached the window's
    end, and `final` is False), `no_rise`.
    """
    if t0 is None:
        return None, "no_clock"
    pre = [db for at, db in levels if t0 - pre_s <= at < t0]
    if not pre:
        return None, "no_baseline"
    baseline = 10.0 * math.log10(sum(10.0 ** (db / 10.0) for db in pre) / len(pre))
    for at, db in levels:
        if t0 <= at <= t0 + window_s and db >= baseline + rise_db:
            return round((at - t0) * 1000.0, 1), "rise"
    latest = max((at for at, _db in levels), default=t0)
    if not final and latest < t0 + window_s:
        return None, "pending"
    return None, "no_rise"


class MicLevels:
    """The capture's level per block, on the ADC clock. Bounded; levels only."""

    def __init__(self, blocks: int = MIC_LEVEL_BLOCKS) -> None:
        self._levels: deque[tuple[float, float]] = deque(
            maxlen=blocks
        )
        self._lock = threading.Lock()

    def note(self, adc_time: float | None, pcm: bytes) -> None:
        if adc_time is None:
            return
        level = block_level_db(pcm)
        with self._lock:
            self._levels.append((float(adc_time), level))

    def snapshot(self) -> list[tuple[float, float]]:
        with self._lock:
            return list(self._levels)


class DevicePosition:
    """Where the sound actually is, from the device's own clock.

    THE FAULT THIS REPLACES (rules section 5, 19.6 item 3)

      The deployed app's only position signal is
      `played = max(0, pushed_samples - speaker.buffered_samples)`
      (`audio_subprocess.py:688-699`), and `buffered_samples`
      (`io.py:388-391`) is the length of the APP-SIDE DEQUE. A sample is
      counted as played the instant PortAudio's callback copies it out of that
      deque -- while it is still in PortAudio's ring and in the ALSA output
      buffer `patch_asoundrc.py:54-55`'s `buffer_size` line sizes. The app's
      own estimate of that gap, `_SPEAKER_PIPELINE_LATENCY_S = 0.050`, is
      applied to a different consumer (`_audio_lag_seconds`) and never to the
      progress path, which is the fault whatever the depth turns out to be.

      THE DEPTH, CORRECTED 2026-09-24 (body 0.8.3). This paragraph
      said "the 256 ms ALSA dmix buffer" and that the 50 ms estimate was "about
      5x low". The running app reads **0.064 s** -- `/status` on the live
      robot, `audio_detail.backend.output_latency_s = 0.064`, 2026-09-24T00:0xZ
      -- so the estimate is about 1.3x low, not 5x, and the over-claim is
      ~64 ms rather than a quarter of a second. THE ARGUMENT DOES NOT CHANGE:
      a position that counts a sample played while it is still in a 64 ms
      device buffer is still an over-claim the echo check and the barge-in
      gate both read, and it still logs nothing. Only the size moves. What
      `DevicePosition` does is unaffected either way, because it reads the
      device instead of estimating it.

      Every symptom is a JUDGEMENT error, not a failure: the echo check
      suppresses words the user has not heard yet, the barge-in gate treats
      the robot's own tail as finished, and the reconciliation directive tells
      the brain the user heard something they did not. Nothing logs, nothing
      counts, and it gets chased in the gate thresholds.

    THE FIX WAS ALREADY ARGUED FOR, ON THE MIC, TWENTY LINES UP THE SAME FILE

      `MicStream` reads `time_info.inputBufferAdcTime` because "This sits
      BEFORE our queue and consumer, so it is invisible to `chunks_emitted`
      ... yet it shifts the entire VAD / transcript timeline"
      (`io.py:110-116`). The speaker callback takes `time_info` and IGNORES
      it (`io.py:404`). `outputBufferDacTime` is, per PortAudio, the time at
      which the first sample of this buffer will reach the output -- so a
      sample whose DAC time is in the future has not been heard, and that is
      the whole of `played_samples` below.

    THREE SOURCES, IN ORDER, AND THE ONE THAT IS PUBLISHED

      `device`  -- the DAC time. What this class is for.
      `latency` -- `stream.latency` subtracted from what has been handed to
                   the device. A real device number, not a constant.
      `buffer`  -- what the deployed app does, and it is here only so that a
                   body with neither of the above still reports SOMETHING and
                   says which. `audio_detail.position_source` publishes it,
                   and a window that reads `buffer` there knows the gateway's
                   two playback-keyed rules are being fed the old estimate.

    PURE, AND TESTED AS PURE. No clock of its own, no device, no thread: every
    time it needs comes in as an argument, which is what lets a test drive a
    256 ms buffer and see the old model over-claim by a quarter of a second.
    That 256 ms is the TEST'S chosen input and stays as it is -- it is a
    demonstration of the model's shape at a depth that makes the error
    unmissable, not a claim about this robot. The robot reads 0.064 s; see
    the correction above.
    """

    def __init__(self, rate: int = SPEAKER_RATE) -> None:
        self.rate = rate
        #: ONE tuple, written and read as one, because the writer is
        #: PortAudio's callback thread and the reader is the position loop.
        #: Three separate attributes would each be atomic on their own and
        #: torn as a set -- a DAC time from one callback against a first
        #: sample from the next, which is a position wrong by a block with
        #: nothing to show for it. A single rebind cannot tear.
        self._block: tuple[float, int, int] | None = None
        #: `unread` until a position has actually been computed, and NOT
        #: `buffer`. Found by the pre-flight (2026-09-15 05:48Z): a freshly
        #: built service published `position_source: buffer` on `/status`,
        #: which reads as "this body is reporting the deployed app's
        #: app-buffer depth" -- the one value a window is told not to tune a
        #: gate against. A field whose default is the alarming value is a
        #: field nobody can read; the four values are now three answers and
        #: "nobody has asked yet".
        self.source = "unread"
        self.device_reads = 0
        self.fallbacks = 0

    def note_block(self, dac_time: float | None, first_sample: int, frames_n: int) -> None:
        """One output callback: this block starts at `first_sample` and will
        reach the DAC at `dac_time`. Called from PortAudio's thread."""
        if dac_time is None:
            return
        self._block = (dac_time, first_sample, frames_n)
        self.device_reads += 1

    def played_samples(
        self,
        now: float | None,
        *,
        handed_to_device: int,
        latency_s: float | None = None,
        buffered_samples: int = 0,
    ) -> int:
        """Total samples the DEVICE has emitted, by the best source available.

        `handed_to_device` is `SpeakerBuffer.samples_out`: everything the
        callback has taken, silence included, which is the same axis
        `note_block`'s `first_sample` is on.
        """
        block = self._block
        if block is not None and now is not None:
            dac_time, first_sample, _frames = block
            # `outputBufferDacTime` is when `_dac_first_sample` REACHES the
            # output, and PortAudio calls the callback ahead of that by the
            # whole device depth -- so at a `now` EARLIER than the DAC time
            # the played position is earlier than that block by exactly the
            # difference. Signing this the other way (clamping the negative
            # case to the block's own first sample) is the mistake that makes
            # the answer look almost right: it reports the position as one
            # block behind what was handed over, when the truth is a whole
            # ALSA buffer behind it -- 512 samples where the answer is 4,096,
            # which is the deployed app's error wearing a different mask.
            played = first_sample + (now - dac_time) * self.rate
            self.source = "device"
            # Never past what the device has actually been given, and never
            # negative: the two ends the clock cannot be trusted beyond.
            return max(0, min(handed_to_device, int(played)))
        self.fallbacks += 1
        if latency_s is not None and latency_s >= 0:
            self.source = "latency"
            return max(0, handed_to_device - int(latency_s * self.rate))
        self.source = "buffer"
        return max(0, handed_to_device - buffered_samples)


def played_clause_prefix(text: str, played_fraction: float) -> str:
    """The conservative prefix of `text` estimated to have played.

    CARRIED VERBATIM from `audio_subprocess.py:152-175`, including its purity,
    because it is the one piece of the old playback path with a real test
    (`robot/tests/test_tts_progress.py`, 10 tests) and because
    "Conservative by construction -- it never over-claims, so the brain may
    repeat a little but never skips something the user actually missed"
    (`:930-934`).

    What changed is what feeds it: `played_fraction` is now derived from a
    DEVICE position, not from an app-buffer depth.
    """
    text = (text or "").strip()
    if not text or played_fraction <= 0.0:
        return ""
    if played_fraction >= 1.0:
        return text
    cut = int(played_fraction * len(text))
    if cut <= 0:
        return ""
    prefix = text[:cut]
    for i in range(len(prefix) - 1, -1, -1):
        if prefix[i] in CLAUSE_MARKS:
            return prefix[: i + 1].strip()
    space = prefix.rfind(" ")
    if space > 0:
        return prefix[:space].strip()
    return ""


def count_clauses(text: str) -> int:
    """Whole clauses in a prefix. `played_clause_prefix` ends on a mark or on
    nothing, so this is a count of marks and never a scan for a boundary."""
    return sum(1 for ch in text if ch in CLAUSE_MARKS)


# ---------------------------------------------------------------------------
# The resampler (19.3)
# ---------------------------------------------------------------------------


class LinearResampler:
    """24 kHz down to the speaker's rate, phase-continuous across chunks.

    Carried from `cortex_client.py:81-112` with the discipline that makes it
    work: it keeps the fractional read position and the unconsumed tail
    BETWEEN chunks, "so there's no per-chunk boundary discontinuity".

    19.3's two opposite mistakes, both of which look like tidying:

      * rebuild it PER CHUNK and the boundary discontinuity it exists to
        remove comes straight back;
      * reuse ONE across `audio.start` boundaries and the tail of one
        synthesis leaks into the head of the next. In driven mode there is
        exactly one `audio.start` per reply (voice protocol 10.3), so one
        resampler per reply is both rules at once.

    Bytes in, bytes out, int16 LE, no numpy.
    """

    def __init__(self, src_rate: int, dst_rate: int) -> None:
        self.src_rate = src_rate
        self.dst_rate = dst_rate
        self.ratio = src_rate / dst_rate if dst_rate else 1.0
        self._pos = 0.0
        self._tail: array.array = array.array("h")

    @property
    def passthrough(self) -> bool:
        return self.src_rate == self.dst_rate

    def feed(self, pcm: bytes) -> bytes:
        if self.passthrough:
            return pcm
        if len(pcm) & 1:
            # 19.3: `np.frombuffer` on an odd length raises INSIDE the read
            # loop, killing the run's audio mid-reply. "One byte of framing
            # slop from any intermediary is enough."
            pcm = pcm[:-1]
        incoming = array.array("h")
        incoming.frombytes(pcm)
        if _BIG_ENDIAN:  # pragma: no cover -- never true on the Pi or a GX10
            incoming.byteswap()
        samples = self._tail + incoming
        out = array.array("h")
        pos = self._pos
        limit = len(samples) - 1
        while pos < limit:
            index = int(pos)
            frac = pos - index
            value = samples[index] * (1.0 - frac) + samples[index + 1] * frac
            out.append(int(round(value)))
            pos += self.ratio
        consumed = int(pos)
        self._tail = samples[consumed:]
        self._pos = pos - consumed
        if _BIG_ENDIAN:  # pragma: no cover
            out.byteswap()
        return out.tobytes()


# ---------------------------------------------------------------------------
# The mute gate -- brief D.5, section 20.1
# ---------------------------------------------------------------------------


@dataclass
class GateStats:
    offered: int = 0
    sent: int = 0
    bytes_sent: int = 0
    dropped_muted: int = 0
    dropped_no_socket: int = 0
    send_failures: int = 0


class MuteGate:
    """The ONLY thing in this module that puts bytes on the voice socket.

    THE FAULT THIS EXISTS TO MAKE IMPOSSIBLE (rules section 20.1)

      In the deployed app `mute` does not stop audio leaving the robot. The
      live cortex send path (`audio_subprocess.py:3490-3504`) consults neither
      `_is_mic_muted()` nor `_should_send_to_scribe()`, and ends in an
      unconditional `continue` at `:3504` -- so the gated path at `:3505-3515`
      is unreachable. Three docstrings assert the opposite, including
      "Two gates, both dropping audio BEFORE it leaves the device"
      (`audio_subprocess.py:1869`). What mute actually does is suppress the
      speech-onset event (`:3399-3400`) and drop every arriving transcript at
      the door (`:3606-3613`) -- so the beep stops, the pose stops, and the
      robot LOOKS muted from the room while 28.3 kB/s of it keeps arriving at
      the gateway (measured 2026-09-15 04:08Z, `bench/39/gx10-1/partA/`).

      The fix is not a second check. It is that there is one send path and it
      is this method: `MicUplink` is constructed with `gate.send` and never
      holds a socket, and a test walks this module's AST to assert that
      `send_bytes` is referenced exactly once in the file and inside this
      function. A second call site is a failing test, not a code review.

    WHAT THIS DOES AND DOES NOT PROVE, said here because the results will
    repeat it: the assertion is at the BODY's own send seam. The gateway's
    per-session microphone-ingest counter is Part E's and does not exist yet
    (`Session.on_binary` counts nothing today, which is why the only ingest
    measurement possible was the kernel's socket counters). So this proves the
    body does not call send; it does not yet prove nothing arrives. The window
    that closes that gap is Part E's, and it is one number.
    """

    def __init__(self, is_muted, socket_getter) -> None:
        self._is_muted = is_muted
        self._socket = socket_getter
        self.stats = GateStats()

    def send(self, pcm: bytes) -> bool:
        self.stats.offered += 1
        if self._is_muted():
            self.stats.dropped_muted += 1
            return False
        ws = self._socket()
        if ws is None:
            self.stats.dropped_no_socket += 1
            return False
        try:
            ws.send_bytes(pcm)
        except (OSError, wsclient.WebSocketError, wsclient.WebSocketClosed) as exc:
            self.stats.send_failures += 1
            log.debug("mic uplink send failed: %s", exc)
            return False
        self.stats.sent += 1
        self.stats.bytes_sent += len(pcm)
        return True


class MicUplink:
    """Drain the capture queue and offer every block to the gate.

    It is handed `send` and nothing else. There is no socket in scope here, so
    "the send path that forgot the mute" cannot be written in this class.

    The queue is bounded and a full queue is a COUNTED DROP, never a grow:
    19.1's reason, which is that an unbounded queue replaces the drop with
    unbounded latency and then feeds the gateway audio minutes old, with the
    turn boundaries in the wrong place and nothing erroring.
    """

    def __init__(self, send, *, maxlen: int = MIC_QUEUE_BLOCKS) -> None:
        self._send = send
        self._cond = threading.Condition()
        self._queue: deque[bytes] = deque()
        self._maxlen = maxlen
        self._stopping = threading.Event()
        self.blocks_in = 0
        self.blocks_dropped_full = 0

    def offer(self, pcm: bytes) -> None:
        """Called from PortAudio's capture thread. Never blocks, never raises."""
        with self._cond:
            self.blocks_in += 1
            if len(self._queue) >= self._maxlen:
                self.blocks_dropped_full += 1
                self._queue.popleft()
            self._queue.append(pcm)
            self._cond.notify()

    def run(self) -> None:
        while not self._stopping.is_set():
            with self._cond:
                if not self._queue:
                    self._cond.wait(0.1)
                    continue
                block = self._queue.popleft()
            self._send(block)

    def stop(self) -> None:
        self._stopping.set()
        with self._cond:
            self._cond.notify_all()

    def detail(self) -> dict:
        return {"blocks_in": self.blocks_in, "blocks_dropped_full": self.blocks_dropped_full}


# ---------------------------------------------------------------------------
# The speech run
# ---------------------------------------------------------------------------


@dataclass
class SpeechRun:
    """One reply's audio: one `audio.start`, one `audio.end` (voice 10.3).

    `epoch` is rules section 9's interrupt epoch, carried: "one integer;
    `_run_interrupt` bumps it and every live session's `is_active()` goes
    false". It is the mechanism that replaces the dead 1.5 s self-mute window
    for the gap before the first chunk -- an abort that lands between the
    `{tts,driven}` and the first PCM invalidates the run rather than gating
    the microphone.
    """

    run_id: str | None
    epoch: int
    src_rate: int = 24000
    origin_sample: int = 0
    written_samples: int = 0
    received_samples: int = 0
    started: bool = False
    ended: bool = False
    cancelled: bool = False
    last_audio_mono: float = 0.0
    resampler: LinearResampler | None = None
    clauses_reported: int = 0
    text_reported: str = ""
    last_emit_mono: float = 0.0
    #: `ended` means the GATEWAY has finished sending. `end_reported` means
    #: the DEVICE has finished playing and the `end` frame has gone. They are
    #: up to three seconds apart -- the speaker's high-water mark -- and
    #: collapsing them is how a frame named `end` comes to carry a mid-stream
    #: position.
    ended_at: float = 0.0
    end_reported: bool = False
    #: When `begin_speech` attached this socket to the run, on the monotonic
    #: clock. The one thing `UNSTARTED_RUN_DEADLINE_S` is measured from --
    #: never a wall clock, because the deadline is about how long THIS process
    #: has waited and a wall clock that steps would make it fire, or never
    #: fire, at the step (`shell/clock.py`).
    attached_at: float = 0.0
    #: Task 40's anchored expressions: a MIN-HEAP of
    #: `(anchor_samples, seq, apply)`, in the stream's own rate, drained by
    #: the position loop. It is per-run BY CONSTRUCTION rather than by a
    #: dictionary keyed on `run_id`, which is what makes "drop the run's whole
    #: queue" a single `.clear()` at the one place the run dies, and what
    #: makes a queue surviving into the next reply impossible rather than
    #: guarded against. `seq` keeps two frames at the same anchor in arrival
    #: order and keeps the heap from ever comparing the callables.
    anchored: list[tuple[int, int, object]] = field(default_factory=list)
    #: BRIEF 662b: `first_in_room` -- ms from the first speech sample's DAC
    #: time to the mic's first 10 dB rise -- and why it is null when it is.
    first_in_room_ms: float | None = None
    first_in_room_why: str = "pending"
    #: `speaker.buffered_samples` when `audio.start` arrived, device axis.
    #: THE MEASUREMENT OF THE COMPLAINT: how much audio this reply was queued
    #: behind before the flush took it away.
    buffered_at_start: int = 0
    #: TASK 80, body 0.8.3. The speaker's counters as they stood when THIS
    #: reply's audio began, so the `speaker_report` frame at the end of it can
    #: report a DELTA. `None` until `audio.start`: a run that never started
    #: has nothing to difference against and sends no record rather than
    #: sending the process's lifetime totals under one reply's `run_id`, which
    #: is exactly the fault the lifetime counters already have.
    start_mark: SpeakerMark | None = None


# ---------------------------------------------------------------------------
# The voice socket
# ---------------------------------------------------------------------------


@dataclass
class VoiceStats:
    attempts: int = 0
    connects: int = 0
    reconnects: int = 0
    refusals: int = 0
    closes: int = 0
    frames_in: int = 0
    binary_in: int = 0
    pcm_bytes_in: int = 0
    partials: int = 0
    finals: int = 0
    finals_submitted: int = 0
    turn_ends: int = 0
    barge_ins: int = 0
    unknown_frames: int = 0
    errors_total: int = 0
    errors_by_code: dict[str, int] = field(default_factory=dict)
    errors_dropped_session: int = 0
    last_error: str | None = None
    last_close_code: int | None = None
    #: Every delay this process has slept between voice sessions, in order.
    #: A backoff is a claim about a SEQUENCE, so the sequence is recorded --
    #: `LinkStats.delays`' reason, and the thing results 34 D could only infer
    #: from timestamps on the gateway's side.
    delays: list[float] = field(default_factory=list)


class VoiceLink(threading.Thread):
    """One duplex socket to the gateway, reconnected with a bounded backoff.

    THE STORM IS ON THE CLOSE PATH (brief D.8b, 19.3, 19.6 item 2)

      The deployed reconnect is

          while not stop:
              try:
                  await self._scribe.start()
                  return          # <-- no delay, ever, on this branch
              except ...:
                  ... wait 2 s

      and its comment claims "Backoff: 2 s between attempts, capped
      indefinitely so a sustained outage doesn't restart-storm"
      (`audio_subprocess.py:4455-4456`). A gateway that ACCEPTS and then
      closes -- which is exactly what `engine_unavailable` / close 4502 does
      -- takes the `try` branch, returns with no delay, the consumer loop
      sees `_CLOSED` from the reader's `finally`, and it reconnects at the
      speed of a LAN handshake. Results 34 D measured 47 reopens 64 ms apart
      over 2.944 s and put the damper on the GATEWAY because the body had
      none. Lifting this function therefore does NOT satisfy "the 64 ms storm
      cannot recur from the body's side".

      So the delay here is on EVERY session end, not on the connect failure,
      and the doubling is decided by `frames.is_refusal` -- contract 2.4's
      close-shaped predicate, already in this package for the brain link's
      accept-then-4401 hazard, which is the same shape with a different code.
      A close within `AUTH_FAIL_WINDOW_S` of the handshake is a refusal and
      does NOT reset the backoff, so an accept-then-close settles at
      `BACKOFF_MAX_S` instead of hammering. A session that lived longer than
      the window resets, which is what makes a genuine mid-conversation blip
      cost 250 ms and not five seconds.

      The floor matters as much as the doubling: `next_backoff_s(None)` is
      250 ms, so even the happiest possible reconnect cannot come round
      faster than that. 64 ms is unreachable from this loop by construction.

    NOTHING HERE EXITS THE PROCESS. `link.py`'s rule, for `link.py`'s reason:
    an app that exits is not restarted, and a robot with no app is a robot
    Ryan has to go and fix.
    """

    def __init__(
        self,
        url: str,
        token: str,
        *,
        clock,
        on_text,
        on_pcm,
        connect=wsclient.connect,
        sleep=time.sleep,
        on_connect=None,
        on_disconnect=None,
    ) -> None:
        super().__init__(name="body-voice-link", daemon=True)
        self.url = url
        self._token = token
        self.clock = clock
        self._connect = connect
        self._sleep = sleep
        self._on_text = on_text
        self._on_pcm = on_pcm
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._stopping = threading.Event()
        self._ws: wsclient.WebSocket | None = None
        self._ws_lock = threading.Lock()
        self.connected = False
        self.backoff_s: float | None = None
        self.stats = VoiceStats()
        self.last_activity_mono = 0.0
        #: Set by the dispatcher when a FATAL error code arrives, so the read
        #: loop leaves without waiting for the server's close. Cleared per
        #: session.
        self._drop_session = threading.Event()

    # -- the surface --------------------------------------------------------

    def socket(self) -> wsclient.WebSocket | None:
        """The live socket, or None. `MuteGate` is the only caller that sends
        BINARY through it; text goes through `send_json` below."""
        with self._ws_lock:
            return self._ws if self.connected else None

    def send_json(self, payload: dict) -> bool:
        ws = self.socket()
        if ws is None:
            return False
        try:
            ws.send_text(json.dumps(payload, separators=(",", ":")))
            return True
        except (OSError, wsclient.WebSocketError, wsclient.WebSocketClosed) as exc:
            self.stats.last_error = f"send: {type(exc).__name__}: {exc}"
            self.connected = False
            return False

    def drop_session(self, why: str) -> None:
        """End this session and let the loop reconnect. The FATAL error path."""
        self.stats.errors_dropped_session += 1
        log.warning("voice session dropped: %s", why)
        self._drop_session.set()
        with self._ws_lock:
            ws = self._ws
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass

    def stop(self) -> None:
        self._stopping.set()
        with self._ws_lock:
            ws, self._ws = self._ws, None
            self.connected = False
        if ws is not None:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass

    def snapshot(self) -> dict:
        stats = self.stats
        return {
            "url": self.url or None,
            "connected": self.connected,
            "backoff_s": self.backoff_s,
            "attempts": stats.attempts,
            "connects": stats.connects,
            "reconnects": stats.reconnects,
            "refusals": stats.refusals,
            "closes": stats.closes,
            "frames_in": stats.frames_in,
            "binary_in": stats.binary_in,
            "pcm_bytes_in": stats.pcm_bytes_in,
            "partials": stats.partials,
            "finals": stats.finals,
            "finals_submitted": stats.finals_submitted,
            "turn_ends": stats.turn_ends,
            "barge_ins": stats.barge_ins,
            "unknown_frames": stats.unknown_frames,
            "errors_total": stats.errors_total,
            "errors_by_code": dict(stats.errors_by_code),
            "errors_dropped_session": stats.errors_dropped_session,
            "last_error": stats.last_error,
            "last_close_code": stats.last_close_code,
            "delays": list(stats.delays[-16:]),
        }

    # -- the loop -----------------------------------------------------------

    def run(self) -> None:
        if not self.url:
            log.warning(
                "no voice url configured: the body captures nothing and speaks "
                "nothing, and says so here rather than on a status field alone"
            )
            return
        while not self._stopping.is_set():
            refused = True
            try:
                refused = self._session()
            except Exception as exc:  # noqa: BLE001 -- link.py's reason exactly
                self.stats.last_error = f"{type(exc).__name__}: {exc}"
                log.exception("voice session raised; reconnecting anyway")
            if self._stopping.is_set():
                break
            if refused:
                self.stats.refusals += 1
            self.backoff_s = frames.next_backoff_s(
                self.backoff_s if refused else None, refused=refused
            )
            self.stats.delays.append(self.backoff_s)
            self._sleep(self.backoff_s)

    def _session(self) -> bool:
        """One connection. True when the close was a REFUSAL (contract 2.4)."""
        self.stats.attempts += 1
        self._drop_session.clear()
        headers = {}
        if self._token:
            # Voice protocol 1: the deployed client sends the token on the
            # header AND as `?token=`. The header alone is carried here: the
            # gateway accepts either (`main.py:386-390`), and a token in a URL
            # lands in logs, proxies and `ss` output. Never logged.
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            ws = self._connect(self.url, headers=headers, timeout=10.0)
        except Exception as exc:  # noqa: BLE001
            self.stats.last_error = f"connect: {type(exc).__name__}: {exc}"
            log.warning("voice gateway unreachable (%s): %s", self.url, exc)
            return True

        handshake = self.clock.mono()
        with self._ws_lock:
            self._ws = ws
            self.connected = True
        self.stats.connects += 1
        if self.stats.connects > 1:
            self.stats.reconnects += 1
        self.last_activity_mono = handshake
        log.info("voice socket up (%s)", self.url)
        if self._on_connect is not None:
            self._on_connect()

        close_code: int | None = None
        try:
            while not self._stopping.is_set() and not self._drop_session.is_set():
                is_text, payload = ws.recv_message()
                self.stats.frames_in += 1
                self.last_activity_mono = self.clock.mono()
                if is_text:
                    self._on_text(payload)
                else:
                    self.stats.binary_in += 1
                    self.stats.pcm_bytes_in += len(payload)
                    self._on_pcm(payload)
        except wsclient.WebSocketClosed as exc:
            close_code = exc.code
            self.stats.last_close_code = exc.code
        except (OSError, wsclient.WebSocketError) as exc:
            self.stats.last_error = f"recv: {type(exc).__name__}: {exc}"
        finally:
            self.stats.closes += 1
            with self._ws_lock:
                self._ws = None
                self.connected = False
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
            if self._on_disconnect is not None:
                self._on_disconnect()
        lived = self.clock.mono() - handshake
        # THE LINE THAT ANSWERS D.8b. Not `except` -- here, on the close, with
        # the session's own lifetime deciding whether the backoff resets.
        return frames.is_refusal(close_code, lived)


# ---------------------------------------------------------------------------
# Direction of arrival (Part D.7)
# ---------------------------------------------------------------------------


class DoAPoller:
    """The microphone array's bearing, if the array has one.

    WHAT THIS BOX COULD AND COULD NOT ESTABLISH

      Rules section 15 reads the deployed app's DoA path in full: a ReSpeaker
      array reached through `reachy_mini.media.audio_doa.AudioDoA` over
      USB-HID, "Independent USB-HID channel -- doesn't contend with the ALSA
      capture, so it can run alongside MicStream", polled at 10 Hz, only
      `speech_detected=True` readings cached, 3 s freshness, cache not cleared
      on read. All of that is carried below.

      What this box CANNOT establish is whether THIS robot's array exposes
      one: `reachy_mini` is not installed on gx10-1, there is no ReSpeaker
      here, and the brief forbids touching the robot. 19.7 lists it as
      inference. So the answer ships as a runtime fact rather than a claim:
      `probe()` asks the device once, `/status` carries `doa.present` with the
      reason it is false, and `sensors.doa_deg` stays null -- "A null here is
      the honest value; a zero would be a bearing" (contract 3.9).

    PRESENCE IS TESTED BY CALLING `get_DoA()`, NOT BY READING `_respeaker`

      19.5: the deployed app does `AudioDoA()` and then checks the PRIVATE
      `self._doa._respeaker is None`, because `AudioDoA()` evidently does not
      raise when no array is present -- it constructs with `_respeaker = None`,
      so `try: AudioDoA() except:` yields a live-looking object whose
      `get_DoA()` fails on every 10 Hz poll, 36,000 debug lines an hour, with
      `doa_angle_rad` always None and nothing saying why. 19.5's own
      recommendation for a reimplementation is "call `get_DoA()` once at init
      and treat a failure as absence -- a public test with the same meaning",
      and that is what `probe()` does.
    """

    def __init__(self, device, clock, *, poll_s: float = DOA_POLL_S) -> None:
        self.device = device
        self.clock = clock
        self.poll_s = poll_s
        self._stopping = threading.Event()
        self._lock = threading.Lock()
        self._angle_rad: float | None = None
        self._stamp: float = 0.0
        self.reads = 0
        self.speech_reads = 0
        self.errors = 0
        self.last_error: str | None = None

    def run(self) -> None:
        while not self._stopping.is_set():
            try:
                reading = self.device.read()
            except Exception as exc:  # noqa: BLE001 -- a poller must not exit
                self.errors += 1
                self.last_error = f"{type(exc).__name__}: {exc}"
                if self.errors == 1:
                    log.warning("DoA read failed (logged once): %s", self.last_error)
                self._stopping.wait(self.poll_s)
                continue
            self.reads += 1
            if reading is not None:
                angle, speech = reading
                # Carried, with its reason: "We deliberately don't use the
                # on-chip VAD as the speech trigger anywhere else -- Silero +
                # Scribe already gate that. The DoA's `speech_detected` flag is
                # just a quality filter on the angle reading itself (the chip
                # emits stale angles between utterances)."
                if speech:
                    self.speech_reads += 1
                    with self._lock:
                        self._angle_rad = float(angle)
                        self._stamp = self.clock.mono()
            self._stopping.wait(self.poll_s)

    def recent_angle_rad(self, max_age_s: float = DOA_MAX_AGE_S) -> float | None:
        """Carried: the cache is NOT cleared on read, "the same reading can
        satisfy a late-arriving final after an early partial"."""
        with self._lock:
            if self._angle_rad is None:
                return None
            if self.clock.mono() - self._stamp > max_age_s:
                return None
            return self._angle_rad

    def stop(self) -> None:
        self._stopping.set()

    def detail(self) -> dict:
        return {
            "reads": self.reads,
            "speech_reads": self.speech_reads,
            "errors": self.errors,
            "last_error": self.last_error,
        }


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


class AudioHealth:
    """Contract 3.10's `audio` enum, with `unknown` meaning nothing looked.

    `CameraHealth`'s shape and its rule: a body that has not opened a device
    reports `unknown`, never `ok`. A zero fault count from a checker that
    could not run is the fault CLAUDE.md names.
    """

    def __init__(self, clock) -> None:
        self.clock = clock
        self.started_mono: float | None = None
        self.unavailable: str | None = None
        self.faults = 0
        self.last_fault: str | None = None

    def note_unavailable(self, why: str) -> None:
        self.unavailable = why

    def note_start(self, mono: float) -> None:
        self.started_mono = mono
        self.unavailable = None

    def note_fault(self, where: str, what: str) -> None:
        self.faults += 1
        self.last_fault = f"{where}: {what}"
        log.warning("audio fault (%s): %s", where, what)

    def state(self) -> str:
        if self.started_mono is None:
            return "unknown"
        return "fault" if self.faults else "ok"

    def detail(self) -> dict:
        return {"faults": self.faults, "last_fault": self.last_fault}


# ---------------------------------------------------------------------------
# The service
# ---------------------------------------------------------------------------


@dataclass
class AudioConfig:
    voice_url: str = ""
    token: str = ""
    mic_device: str = "reachymini_audio_src"
    speaker_device: str = "reachymini_audio_sink"
    mic_rate: int = MIC_RATE
    speaker_rate: int = SPEAKER_RATE
    blocksize: int = BLOCKSIZE
    doa_enabled: bool = True
    #: Contract 4.14. The level before the brain says otherwise; see
    #: `DEFAULT_VOLUME_LEVEL` for why it is full scale and not the knob's 70.
    volume_level: int = DEFAULT_VOLUME_LEVEL


class AudioService:
    """Everything above, wired. The object `BodyShell` holds as `self.audio`.

    ORDER OF CONSTRUCTION MATTERS IN ONE PLACE and it is the same place it
    mattered for the camera: the backend is a FACTORY, called inside `start()`
    so that a box with no sound card constructs this object, serves `/status`,
    and reports `audio: unknown` -- rather than failing at import or at
    `__init__` and taking the app with it.
    """

    def __init__(
        self,
        cfg: AudioConfig,
        clock,
        state: frames.BodyState,
        *,
        send_frame,
        backend_factory=None,
        connect=wsclient.connect,
        sleep=time.sleep,
        banks: sfxmod.SfxBanks | None = None,
        doa_factory=None,
        on_listening=None,
    ) -> None:
        self.cfg = cfg
        self.clock = clock
        self.state = state
        self._send_frame = send_frame
        self._sleep = sleep
        self.health = AudioHealth(clock)
        self.backend: Backend | None = None
        self._backend_factory = backend_factory or (
            lambda: PortAudioBackend(
                mic_device=cfg.mic_device,
                speaker_device=cfg.speaker_device,
                mic_rate=cfg.mic_rate,
                speaker_rate=cfg.speaker_rate,
                blocksize=cfg.blocksize,
            )
        )
        self._doa_factory = doa_factory
        #: Rendered at construction, before any device exists -- rules section
        #: 13's pre-render, which is why a beep has no disk latency and no
        #: missing-file failure mode.
        self.banks = banks if banks is not None else sfxmod.SfxBanks(cfg.speaker_rate)
        self.speaker = SpeakerBuffer(cfg.speaker_rate, blocksize=cfg.blocksize,
                                     clock=clock)
        #: Contract 4.14. Built HERE and not in `start()`, unlike the backend:
        #: it owns no device, and a body with no sound card must still be able
        #: to receive a `volume` frame, record the level and report it on
        #: `/status` -- the same reason `SpeakerBuffer` is constructed here.
        self.gain = Gain(cfg.volume_level)
        self.position = DevicePosition(cfg.speaker_rate)
        self.voice = VoiceLink(
            cfg.voice_url,
            cfg.token,
            clock=clock,
            on_text=self._on_text,
            on_pcm=self._on_pcm,
            connect=connect,
            sleep=sleep,
            on_connect=self._on_voice_up,
            on_disconnect=self._on_voice_down,
        )
        self.gate = MuteGate(self._is_muted, self.voice.socket)
        self.mic = MicUplink(self.gate.send)
        #: BRIEF 662b: the capture's level per block, for `first_in_room`.
        self.mic_levels = MicLevels()
        self.doa: DoAPoller | None = None
        #: Never None while `doa` is None. Also the pre-flight's find: a
        #: `/status` that says `present: false` with no reason cannot tell
        #: "there is no array" from "nobody looked", which is the whole of
        #: Part D.7's "recorded as absent if not".
        self.doa_absent_reason: str | None = "the array has not been probed yet"
        self._on_listening = on_listening
        #: Every thread this module owns, kept by `_spawn` -- section 20.2's
        #: idiom in the shape this shell has. Never a bare `threading.Thread`.
        self._threads: set[threading.Thread] = set()
        self._threads_lock = threading.Lock()
        self._stopping = threading.Event()
        self.started = False
        #: Task 39 item 2. How many runs this process has had to release
        #: because the brain that owed their `audio.end` went away, and what
        #: the last one was. ZERO IS A REAL READING and it is the one a
        #: healthy window shows; a rising count with replies still speaking
        #: means the clearing is doing its job, and a rising count with replies
        #: still silent means something else is wrong.
        self.orphans_cleared = 0
        self.last_orphan: dict | None = None
        self._run_lock = threading.Lock()
        self._run: SpeechRun | None = None
        self._epoch = 0
        #: BRIEF 388, body 0.8.17: the one reply HELD behind the one speaking,
        #: under `_run_lock` with `_run` because the two are read and written
        #: by two threads (the brain link's `assistant_delta`, the voice
        #: link's `audio.end`) and a hold set between the other's check and
        #: its attach would sit until the next reply ended.
        self._held = False
        self._held_run_id: str | None = None
        #: Held replies later asked for, and held replies refused (by
        #: `REFUSED_WHYS`). Zero is a real reading; `/status`
        #: `audio_detail.second_run`.
        self.second_run_attached_late = 0
        self.second_run_refused = 0
        self.second_run_refused_by_why: dict[str, int] = {}
        self._sfx_stop: dict[str, threading.Event] = {}
        self._listening = False
        self.sfx_played = 0
        self.sfx_dropped_beeps = 0
        self.sfx_dropped_unknown = 0
        #: BODY 0.8.6, and the whole of the mute cue's state. `None` means this
        #: process has not been told what the mute is yet, and that is the
        #: distinction the cue turns on: THE FIRST MUTE FRAME OF A PROCESS IS
        #: AN OBSERVATION, NEVER A SOUND. A `bool` here could not say that --
        #: `state.muted` is already `False` before any frame arrives
        #: (`frames.py`'s `BodyState`), so a body that booted into a muted
        #: brain would announce a mute nobody had just performed. See
        #: `_on_mute_cue`, which is the only reader and the only writer.
        self._mute_cue_seen: bool | None = None
        self.mute_cue_played = 0
        #: TASK 134 ITEM 2, body 0.8.7. RENAMED from
        #: `mute_cue_suppressed_speaking`, because its MEANING changed: 0.8.6
        #: counted cues thrown away while speaking, 0.8.7 counts cues DEFERRED
        #: to the drain. A counter that changes meaning under the same name is
        #: the instrument-arriving fault (CLAUDE.md), and a 0 read after this
        #: version would otherwise mean "no tap landed during a reply" when it
        #: means "none was deferred".
        self.mute_cue_deferred = 0
        #: Deferred cues that ended up saying NOTHING because the state came
        #: back to what the room had already heard -- a tap and an untap inside
        #: one reply. Counted rather than silent, so "the tone never came" can
        #: be told from "there was nothing to say".
        self.mute_cue_deferred_cancelled = 0
        self.mute_cue_suppressed_beeps = 0
        #: THE STATE OWED TO THE EAR, or None. A per-toggle value that is TAKEN
        #: when it plays (the `_audio_run_id` rule: a per-turn value is swapped
        #: to None, never merely read, or it bleeds into the next one).
        self._mute_cue_pending: bool | None = None
        #: WHAT THE ROOM HAS HEARD, which is not what this body has SEEN
        #: (`_mute_cue_seen`). It moves only when a cue actually plays, so two
        #: toggles inside one reply collapse to one tone -- the final state's --
        #: and a toggle that returns to the heard state makes no sound at all.
        self._mute_cue_heard: bool | None = None
        #: Task 40. How many filler flushes this process has done and how many
        #: samples went with them -- the counter that makes the user's felt
        #: 2.5 s a number instead of a complaint.
        self.filler_flushes = 0
        self.filler_samples_flushed = 0
        #: Task 40, the anchored emotion queue. FOUR counters, because three
        #: of them can each be zero for a healthy reason and only the set of
        #: four tells them apart: `queued` zero means no brain is anchoring;
        #: `fired` zero with `queued` high means the drain is not running;
        #: `dropped` rising with barges is the trap working; `immediate` is the
        #: fallback path, and a body talking to an old brain lives there.
        self.emotes_queued = 0
        self.emotes_fired = 0
        self.emotes_dropped = 0
        self.emotes_immediate = 0
        self.last_emote_drop: dict | None = None
        self._anchor_seq = 0
        self._last_sensors: tuple[float | None, ...] | None = None
        self._last_sensors_mono = 0.0
        self.abort_sent: list[str] = []
        #: Contract 3.1's `client_msg_id`, per final, per process.
        self._final_seq = 0
        #: TASK 83, body 0.8.4. THE QUEUE BETWEEN THE SOCKET READER AND THE
        #: SPEAKER, and the whole of the barge fix. `_on_pcm` runs on the one
        #: thread that reads the voice socket, and until 0.8.4 it wrote
        #: straight into `self.speaker`, where an untimed `write()` parked it
        #: above the high-water mark for as long as the device took to drain.
        #: The `barge_in` frame is FIFO behind the PCM on that same socket, so
        #: a parked reader cannot read its own cancel. Now the reader appends
        #: here and returns; `_pcm_writer_loop` does the blocking.
        #:
        #: A `deque` under a `Condition` rather than a `queue.Queue` because
        #: the bound that matters is SAMPLES, not items: chunk sizes are the
        #: gateway's and the resampler's, and a depth in seconds is the only
        #: form in which `PCM_HANDOFF_DEPTH_S` can be reasoned about against
        #: the link's own measured depth.
        self._handoff: deque[tuple[SpeechRun, bytes]] = deque()
        self._handoff_samples = 0
        self._handoff_cond = threading.Condition()
        #: Four counters, because each is zero for a different healthy reason.
        #: `drops` rising at all means the link delivered more than the whole
        #: pipeline can hold and speech was thrown away at the reader --
        #: nothing in the measured behaviour of this robot should reach it.
        #: `discards` is the barge working: the cancelled reply's queued audio,
        #: thrown away at the cancel instead of played after it.
        self.pcm_handoff_drops = 0
        self.pcm_handoff_dropped_samples = 0
        self.pcm_handoff_discards = 0
        self.pcm_handoff_discarded_samples = 0
        #: The high-water mark of `_handoff_samples`, so a window can read how
        #: close the measured link ever came to `PCM_HANDOFF_DEPTH_S` rather
        #: than trusting the arithmetic that chose it.
        self.pcm_handoff_peak_samples = 0

    # -- the tracked-thread idiom ------------------------------------------

    def _spawn(self, name: str, target) -> threading.Thread:
        """The only `threading.Thread` construction in this module.

        Section 20.2's `_spawn_action_task`, in threads: the thread is kept in
        a set and discarded on completion, so nothing this module starts is
        untracked and `stop()` can join all of them under one deadline. A bare
        construction elsewhere in this file fails the AST test.
        """
        thread = threading.Thread(target=self._tracked(target), name=name, daemon=True)
        with self._threads_lock:
            self._threads.add(thread)
        thread.start()
        return thread

    def _tracked(self, target):
        def _run() -> None:
            try:
                target()
            except Exception:  # noqa: BLE001 -- a worker that dies must say so
                log.exception("audio worker raised")
                self.health.note_fault("worker", "unhandled exception")
            finally:
                with self._threads_lock:
                    self._threads.discard(threading.current_thread())

        return _run

    # -- lifecycle ----------------------------------------------------------

    def start(self) -> bool:
        """True when a device opened. False is reported, never raised.

        `CameraService.start`'s contract, for its reason: an app that exits is
        not restarted, and the brain link, `/status` and the way back all
        matter more than the microphone.
        """
        if self.started:
            return True
        backend = self._backend_factory()
        try:
            backend.start(on_input=self._on_capture, on_output=self._on_playback_need)
        except AudioUnavailable as exc:
            self.health.note_unavailable(str(exc))
            log.warning(
                "audio not opened: %s. `audio` stays `unknown` -- this box has "
                "not looked at a sound card, which is not a fault (contract 3.10).",
                exc,
            )
            return False
        except Exception as exc:  # noqa: BLE001 -- a real failure IS a fault
            self.health.note_start(self.clock.mono())
            self.health.note_fault("start", f"{type(exc).__name__}: {exc}")
            return False
        self.backend = backend
        self.health.note_start(self.clock.mono())
        self._start_doa()
        self._spawn("body-mic-uplink", self.mic.run)
        self._spawn("body-playback", self._position_loop)
        # TASK 83, body 0.8.4. BEFORE `self.voice.start()`, because the voice
        # link is what produces the work this thread consumes: started after
        # it, the first chunks of the first reply would sit in the handoff
        # until this thread existed. Nothing else in this shell writes speech.
        self._spawn("body-pcm-writer", self._pcm_writer_loop)
        self.voice.start()
        with self._threads_lock:
            self._threads.add(self.voice)
        self.started = True
        log.info(
            "audio started: mic %d Hz x%d blocks of %d, speaker %d Hz; "
            "sfx banks %s (%d bytes, synthesised, no asset)",
            self.cfg.mic_rate, MIC_CHANNELS, self.cfg.blocksize,
            self.cfg.speaker_rate, ",".join(self.banks.names()),
            self.banks.total_bytes(),
        )
        return True

    def _start_doa(self) -> None:
        if not self.cfg.doa_enabled or self._doa_factory is None:
            self.doa_absent_reason = (
                "no DoA factory was injected (gx10-1 has no `reachy_mini` and "
                "no ReSpeaker); the array is UNREAD, not absent"
            )
            return
        try:
            device = self._doa_factory()
        except Exception as exc:  # noqa: BLE001 -- fail-soft, carried
            self.doa_absent_reason = f"{type(exc).__name__}: {exc}"
            log.info("no direction of arrival: %s", self.doa_absent_reason)
            return
        if device is None:
            self.doa_absent_reason = "the array answered no bearing when probed"
            log.info("no direction of arrival: %s", self.doa_absent_reason)
            return
        self.doa = DoAPoller(device, self.clock)
        self._spawn("body-doa", self.doa.run)

    def stop(self) -> None:
        """Devices first, then the socket, then the threads. Bounded.

        THE ORDER IS 19.4's: "Stop the ALSA streams first so PortAudio
        callbacks stop firing before we tear down the [structures] they
        ... into." Reverse it and every in-flight callback raises into
        PortAudio's thread during shutdown, which is a traceback per callback
        for the whole of a teardown that is being timed.

        THE ABORT COMES FIRST OF ALL. If a reply is audible when the app is
        told to stop, the brain is owed `chat.abort(reason="shutdown")` --
        contract 3.2's one member with no call site in the deployed app, and
        the only one this body can raise honestly. It is sent BEFORE the link
        step runs, which is why `audio` is the FIRST step of the teardown plan
        and not a later one: the frame needs a socket that is still up.

        AND THE MICROPHONE STOPS FIRST FOR A SECOND REASON. It is the most
        privacy-carrying thing this app owns; a stop should close it at the
        first opportunity, not the last.
        """
        if self._stopping.is_set():
            return
        self._stopping.set()
        self._abort_for_shutdown()
        backend, self.backend = self.backend, None
        if backend is not None:
            try:
                backend.stop()
            except Exception as exc:  # noqa: BLE001
                log.debug("audio backend did not stop cleanly: %s", exc)
        self.speaker.close()
        # TASK 83. `speaker.close()` releases a writer parked on back-pressure
        # (it returns False on `_closed`); this releases one parked on an
        # EMPTY handoff, which is where it sits for all of a quiet robot's
        # life. Both are needed, and neither is the other.
        with self._handoff_cond:
            self._handoff_cond.notify_all()
        self.mic.stop()
        if self.doa is not None:
            self.doa.stop()
        self.voice.stop()
        deadline = time.monotonic() + JOIN_BUDGET_S
        with self._threads_lock:
            threads = list(self._threads)
        for thread in threads:
            if thread.is_alive():
                thread.join(timeout=max(0.0, deadline - time.monotonic()))
        alive = [t.name for t in threads if t.is_alive()]
        if alive:
            # Named, because an abandoned audio thread is a thread still
            # holding a socket or a device handle while the process exits.
            log.warning("audio threads still alive after %.2fs: %s",
                        JOIN_BUDGET_S, ", ".join(alive))
        self.started = False

    def _abort_for_shutdown(self) -> None:
        run = self._current_run()
        if run is None or run.ended or run.cancelled or not run.started:
            return
        self._cancel_run(run, reason="shutdown")

    # -- the device callbacks ----------------------------------------------

    def _on_capture(self, pcm: bytes, adc_time: float | None = None) -> None:
        """One mono block from PortAudio's capture thread. Never blocks."""
        self.mic.offer(pcm)
        # BRIEF 662b: its LEVEL, on the ADC clock, for `first_in_room`.
        self.mic_levels.note(adc_time, pcm)

    def _on_playback_need(self, frames_n: int, dac_time: float | None) -> bytes:
        """One output block for PortAudio's playback thread.

        The position is noted HERE, from inside the callback, because this is
        the only place `outputBufferDacTime` exists. `samples_out` is read
        before the pull so the block's first sample index is the one the DAC
        time belongs to.

        AND THE VOLUME IS APPLIED HERE, WHICH IS THE POINT OF PART D.9. This is
        the last place the audio is code and the first place the level could be
        stale: the buffer under `pull` holds up to three seconds
        (`SPEAKER_HIGH_WATER_S`), so a gain applied at the write would leave
        three seconds playing at the old level. `Gain.apply` scales sample
        VALUES and returns the same number of samples, so `note_block` above --
        which has already recorded `frames_n` and the DAC time -- is untouched
        by the level, and the `playback` frames the brain reads are identical at
        every level. That is asserted, not assumed (contract 9.5).

        Note the order: the position is noted BEFORE the gain, so even a gain
        that raised (it cannot: `Gain` clamps the factor to <= 1.0 and falls
        through to a pass-through when `audioop` is gone) could not leave the
        position unrecorded for this block.
        """
        first = self.speaker.samples_out
        self.position.note_block(dac_time, first, frames_n)
        return self.gain.apply(self.speaker.pull(frames_n))

    # -- the voice socket's frames -----------------------------------------

    def _on_voice_up(self) -> None:
        log.info("voice link up; the body is listening")

    def _on_voice_down(self) -> None:
        run = self._current_run()
        if run is not None and run.started and not run.ended:
            self._cancel_run(run, reason="barge_in", abort=False)
        self._set_listening(False)

    def _on_text(self, payload: bytes) -> None:
        try:
            frame = json.loads(payload)
        except ValueError:
            # Voice protocol 2: "both sides parse text frames with
            # `json.loads`, ignore text that is not valid JSON".
            self.voice.stats.unknown_frames += 1
            return
        if not isinstance(frame, dict):
            self.voice.stats.unknown_frames += 1
            return
        kind = frame.get("type")
        if kind == "partial":
            self._on_partial(frame)
        elif kind == "final":
            self._on_final(frame)
        elif kind == "turn_end":
            self.voice.stats.turn_ends += 1
            self._set_listening(False)
        elif kind == "barge_in":
            self._on_barge_in()
        elif kind == "audio.start":
            self._on_audio_start(frame)
        elif kind == "audio.end":
            self._on_audio_end()
        elif kind == "audio.cancelled":
            self._on_audio_cancelled()
        elif kind == "error":
            self._on_error(frame)
        else:
            # Voice protocol 5.9: unknown types are logged and ignored.
            self.voice.stats.unknown_frames += 1

    def _on_error(self, frame: dict) -> None:
        """Brief D.8a. The decision is `classify_error`'s; this is its effect."""
        decision = classify_error(frame)
        stats = self.voice.stats
        stats.errors_total += 1
        key = decision.code or "<absent>"
        stats.errors_by_code[key] = stats.errors_by_code.get(key, 0) + 1
        stats.last_error = f"gateway error {key}: {frame.get('message') or ''}".strip()
        log.warning(
            "gateway error %r (%s): %s",
            key,
            "known" if decision.known else "UNKNOWN code",
            frame.get("message") or "",
        )
        if decision.end_speech:
            run = self._current_run()
            if run is not None and not run.ended and not run.cancelled:
                self._cancel_run(run, reason=None, abort=False)
        if decision.drop_session:
            self.voice.drop_session(f"error {key} is fatal to the session")

    def _on_partial(self, frame: dict) -> None:
        self.voice.stats.partials += 1
        self._set_listening(True)

    def _on_final(self, frame: dict) -> None:
        """Part D.4: the body submits every final and judges nothing.

        WHAT IS DELIBERATELY NOT CARRIED. The deployed app decides three
        things here -- `_final_disposition` (emit / clobber / drop),
        `_overhear_disposition`, and the empty-transcript drop at
        `audio_subprocess.py:3652-3658` -- and every one of them is a
        judgement on text. Part D.4 says the disposition report "in v2 is
        simple: the body submits every final and judges nothing, so the report
        is 'submitted' and the gateway's gate rows carry the rest." So the
        disposition here is one word, and it is the same word every time:
        `finals` and `finals_submitted` are two counters that must be equal,
        and a window that finds them unequal has found a judgement that crept
        back in.

        `speaker` and `speaker_epoch` are relayed exactly as they arrive. The
        epoch is required by contract 3.4 and is what a binding is keyed on;
        the body mints neither and interprets neither.
        """
        self.voice.stats.finals += 1
        text = str(frame.get("text") or "")
        # Contract 3.1/6.7: `client_msg_id` is REQUIRED of a v2 body, because
        # "a null-id ack then means 'a turn you did not send' and is ignored
        # rather than matched loosely" -- which matters now that the brain's
        # own autonomous turns carry real namespaced ids. Namespaced here too,
        # so a row in the brain's log says which surface produced it.
        self._final_seq += 1
        msg_id = f"voice:{self._final_seq}"
        # Recorded as pending BEFORE the send, because `frames.apply` ignores
        # an ack for an id it has no pending send for -- and the ack can be
        # back before `send` returns.
        self.state.pending[msg_id] = None
        sent = self._send_frame(
            frames.chat_send(
                text,
                client_msg_id=msg_id,
                speaker=frame.get("speaker"),
                speaker_epoch=frame.get("speaker_epoch"),
            )
        )
        if sent:
            self.voice.stats.finals_submitted += 1
        self._set_listening(False)

    def _on_barge_in(self) -> None:
        """The gateway decided. Rules section 9, carried: a barge clears the
        queue, and results 30 Part C ruled that."""
        self.voice.stats.barge_ins += 1
        # BRIEF 388: the queue a barge clears includes the reply held here.
        self._refuse_held("barge")
        run = self._current_run()
        if run is not None:
            self._cancel_run(run, reason="barge_in")
        else:
            self.speaker.clear()

    # -- the speech run -----------------------------------------------------

    def begin_speech(self, run_id: str | None) -> None:
        """Attach this socket to the run: one `{tts, driven: true}`.

        Voice protocol 10.1/10.3: exactly one driven request per socket, no
        text, and the gateway cuts and synthesises the whole reply. 19.3's row
        on the deployed equivalent is a warning about layering, not about
        need: "Nothing else opens the socket in driven mode, so omitting this
        -- which looks like removing a layering violation -- means the gateway
        never learns the reply started, and the first PCM never arrives."
        """
        with self._run_lock:
            self._epoch += 1
            self._run = SpeechRun(
                run_id=run_id, epoch=self._epoch, attached_at=self.clock.mono()
            )
        self.voice.send_json({"type": "tts", "driven": True})

    def _current_run(self) -> SpeechRun | None:
        with self._run_lock:
            return self._run

    def _on_audio_start(self, frame: dict) -> None:
        run = self._current_run()
        if run is None:
            # A reply this body did not ask for. Invariant 11's shape: the
            # body will see runs it did not start. Attach anyway rather than
            # dropping audio on the floor.
            self.begin_speech(None)
            run = self._current_run()
            if run is None:  # pragma: no cover -- belt and braces
                return
        src = int(frame.get("sample_rate") or 24000)
        run.src_rate = src
        run.resampler = LinearResampler(src, self.cfg.speaker_rate)
        run.origin_sample = self.speaker.samples_out
        # Read BEFORE the flush: this is the number that says what the reply
        # would have waited behind, and the flush is about to make it zero.
        run.buffered_at_start = self.speaker.buffered_samples
        # TASK 80. BEFORE the flush two lines down, on purpose: the flush is
        # dropping filler on behalf of THIS reply, so its samples belong in
        # this reply's `filler_dropped_samples`. The PEAK is reset after it --
        # see `SpeakerBuffer.reset_peak` for why the two instants differ.
        run.start_mark = self.speaker.mark()
        run.started = True
        run.last_audio_mono = self.clock.mono()
        self.speaker.arm_first_speech()
        # THE RUN-START FLUSH. `started` is set FIRST, on purpose: it is the
        # predicate `_start_thinking_loop`'s loop breaks on, so the loop is
        # already stopping by the time the queue is emptied, and `filler_gen`
        # in `SpeakerBuffer.write` closes the window between its decision and
        # its enqueue. Placed here rather than at `begin_speech` because at
        # `begin_speech` the loop has no reason to stop yet and would refill
        # the queue within one clip.
        self._flush_filler("audio.start")
        # TASK 80. AFTER the flush, and the mark above is before it. See
        # `SpeakerBuffer.reset_peak`.
        self.speaker.reset_peak()
        self._emit_playback(run, "start")

    def _on_pcm(self, payload: bytes) -> None:
        """One PCM message, ON THE THREAD THAT READS THE SOCKET. NEVER BLOCKS
        on the speaker.

        TASK 83, body 0.8.4, AND THIS IS THE BARGE FIX. What this method did
        until 0.8.4 was `self.speaker.write(pcm, speech=True)` with no
        `timeout` -- so `SpeakerBuffer.write`'s `deadline` was None and it
        waited without bound above the high-water mark. The other three write
        call sites in this file all pass `timeout=1.0`; the socket reader was
        the one that did not, and it is the one that must not be parked at
        all, because the brain sends audio and control on ONE FIFO websocket
        and `VoiceLink._session` reads it with one thread and no queue. A
        parked reader cannot read the `barge_in` frame that would release it.
        It was released only as the device drained, read the next PCM message
        -- still ahead of the cancel -- played it, and repeated at 1x playback
        until the audio queued ahead of the cancel ran out. That is the 3-5 s
        Ryan hears, and `bench/83/gx10-1/in-flight.md` establishes it with the
        live socket's `rwnd_limited:90816ms(85.8%)` and two barges that both
        cleared 48,071 samples against a 48,000-sample cap.

        The guards below are the SAME two that were here before and they were
        never wrong -- they simply cannot fire early, because a frame ahead of
        the cancel in the stream is not "after" it. What changed is that the
        thread now returns to `recv_message()` within `PCM_HANDOFF_TIMEOUT_S`
        whatever the speaker is doing.

        THE RESAMPLER STAYS HERE, on the reader, and that is deliberate:
        `LinearResampler` is stateful and its input order is the stream's
        order. Feeding it from two threads would be a reordering bug that
        sounds like a codec fault.
        """
        run = self._current_run()
        if run is None or run.cancelled or run.epoch != self._epoch:
            return
        if run.resampler is None:
            run.resampler = LinearResampler(24000, self.cfg.speaker_rate)
            run.origin_sample = self.speaker.samples_out
            run.started = True
        run.received_samples += len(payload) // 2
        run.last_audio_mono = self.clock.mono()
        pcm = run.resampler.feed(payload)
        if not pcm:
            return
        self._offer_pcm(run, pcm)

    def _offer_pcm(self, run: SpeechRun, pcm: bytes) -> bool:
        """Hand one resampled chunk to the writer. Bounded, always.

        The wait is on `time.monotonic()` and not on `self.clock`: this is a
        thread-parking bound, not a measurement, and a test clock that does
        not advance must not be able to turn it into the unbounded wait this
        whole change exists to remove.
        """
        samples = len(pcm) // 2
        capacity = int(self.cfg.speaker_rate * PCM_HANDOFF_DEPTH_S)
        deadline = time.monotonic() + PCM_HANDOFF_TIMEOUT_S
        with self._handoff_cond:
            while (
                self._handoff
                and self._handoff_samples + samples > capacity
                and not self._stopping.is_set()
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    # COUNTED AND DROPPED, never played late. See
                    # `PCM_HANDOFF_DEPTH_S`: reaching this means the link
                    # delivered more than the measured pipeline can hold.
                    self.pcm_handoff_drops += 1
                    self.pcm_handoff_dropped_samples += samples
                    log.warning(
                        "voice PCM handoff full at %d samples (%.1fs, bound "
                        "%.1fs); dropped %d samples rather than park the "
                        "socket reader. drops=%d",
                        self._handoff_samples,
                        self._handoff_samples / max(1, self.cfg.speaker_rate),
                        PCM_HANDOFF_DEPTH_S, samples, self.pcm_handoff_drops,
                    )
                    return False
                self._handoff_cond.wait(remaining)
            if self._stopping.is_set():
                return False
            self._handoff.append((run, pcm))
            self._handoff_samples += samples
            if self._handoff_samples > self.pcm_handoff_peak_samples:
                self.pcm_handoff_peak_samples = self._handoff_samples
            self._handoff_cond.notify_all()
        return True

    def _pcm_writer_loop(self) -> None:
        """The thread that is allowed to block on the speaker. Nothing else is.

        TASK 83. One `_pump_pcm_handoff` per pass, and the pump itself returns
        within `PCM_HANDOFF_TIMEOUT_S` on an empty handoff, so this loop
        notices `stop()` inside one such interval whether or not any audio is
        moving. It is started in `start()` beside the position loop and is
        tracked by `_spawn` like every other thread in this module.
        """
        while not self._stopping.is_set():
            self._pump_pcm_handoff(block=True)

    def _pump_pcm_handoff(self, *, block: bool = False) -> int:
        """Move at most one chunk from the handoff into the speaker.

        Returns the samples the speaker ACCEPTED, which is zero when the chunk
        belonged to a cancelled run or when the write was refused.

        THE SAME METHOD THE THREAD RUNS. A test drives it directly rather than
        through a second code path, because a drain that only tests take is a
        drain the robot never exercises (CLAUDE.md: the production entry point
        is the one never run).
        """
        with self._handoff_cond:
            if not self._handoff:
                if not block or self._stopping.is_set():
                    return 0
                self._handoff_cond.wait(PCM_HANDOFF_TIMEOUT_S)
                if not self._handoff:
                    return 0
            run, pcm = self._handoff.popleft()
            self._handoff_samples -= len(pcm) // 2
            self._handoff_cond.notify_all()
        return self._write_pcm(run, pcm)

    def _write_pcm(self, run: SpeechRun, pcm: bytes) -> int:
        """The one place speech enters the speaker. May block; is not the reader.

        THE GENERATION IS READ FIRST, BEFORE THE CANCEL CHECK, and that order
        is the proof. `_cancel_run` does three things in order: sets
        `run.cancelled` and bumps `_epoch` under `_run_lock`, discards the
        handoff, then `speaker.clear()` (which bumps `clears`). So:

          * if the clear happened after `gen` was read, `clears != gen` and
            `write` refuses the chunk under the buffer's own lock;
          * if the clear happened before `gen` was read, then so did the flag,
            and the check below sees it.

        There is no third order, so no audio of a cancelled reply can reach
        the device after the cancel -- which is what the property this change
        is tested on says, and it is established by construction rather than
        by a window in which it was not observed.

        THE CHECK IMMEDIATELY BEFORE THE WRITE is the one the guards at
        `_on_pcm`'s entry and after the old write could not be. Entry is too
        early (the frame was read before the cancel) and after is too late
        (the audio is already queued); this is the instant that matters when
        the write is the thing that blocked.
        """
        gen = self.speaker.clears
        if run.cancelled or run.epoch != self._epoch:
            return 0
        ok = self.speaker.write(pcm, speech=True, gen=gen)
        if not ok:
            # False is now only `_closed` (the app is stopping; the buffer is
            # already empty) or a generation that moved (a clear already
            # emptied it and this chunk was never enqueued). 19.2's "clear
            # again on a failed write" is what `gen` replaces: a second clear
            # here would add a `clears` of 1 or 2 to this reply's own
            # `speaker_report` depending on which thread ran first.
            return 0
        run.written_samples += len(pcm) // 2
        return len(pcm) // 2

    def _discard_pcm_handoff(self, why: str) -> int:
        """Throw away every queued chunk. Returns the samples. TASK 83.

        Called from `_cancel_run` BEFORE `speaker.clear()`, because the two are
        one act: the cancel's job is that nothing of this reply is heard after
        it, and audio queued for the writer is exactly as audible as audio
        already in the buffer -- it is simply a few milliseconds behind.
        """
        with self._handoff_cond:
            samples = self._handoff_samples
            self._handoff.clear()
            self._handoff_samples = 0
            self._handoff_cond.notify_all()
        if samples:
            self.pcm_handoff_discards += 1
            self.pcm_handoff_discarded_samples += samples
            log.info(
                "discarded %d queued PCM samples (%.2fs) on %s; the cancel "
                "reaches audio that had not been written yet",
                samples, samples / max(1, self.cfg.speaker_rate), why,
            )
        return samples

    def _on_audio_end(self) -> None:
        """The gateway has finished SENDING. The listener has not finished HEARING.

        So this does not emit the `end` frame: it marks the stream ended and
        leaves the position loop to watch the speaker drain, which is rules
        section 9's shape ("Wait for speaker buffer to drain near-empty so
        audio plays out before we emit Finished") without anyone blocking on
        it. Emitting here would put a mid-stream position on a frame called
        `end` -- up to three seconds of it, which is the speaker's high-water
        mark -- and Part E's echo check reads that number.
        """
        with self._run_lock:
            run = self._run
            if run is None or run.ended:
                return
            run.ended = True
            run.ended_at = self.clock.mono()
        # BRIEF 388: the gateway has finished this reply (its terminal goes
        # out before `audio.end`), so a held reply's driven request is taken.
        self._attach_held()

    def _on_audio_cancelled(self) -> None:
        run = self._current_run()
        if run is None:
            return
        self._cancel_run(run, reason=None, abort=False)

    # -- the orphaned run (task 39 item 2) ----------------------------------

    def on_brain_reconnect(self, *, connects: int = 0, reconnects: int = 0) -> bool:
        """A new `/robot` socket. Release a run the old brain can never end.

        Returns True if a run was cleared, so a test and a caller can both
        tell "there was nothing to clear" from "there was".

        WHY CLEARING IS `_cancel_run` AND NOT `self._run = None`. Setting the
        slot to `None` would unblock the attach and leave three other things
        wrong: the epoch would not move, so PCM already in flight for the dead
        run would keep being written to the speaker; the speaker would keep
        whatever of the dead reply is queued and play it over the next one;
        and the brain would never be told the reply did not finish. Cancelling
        does all four -- `cancelled` is a state `_on_assistant_delta` already
        treats as attachable, which is why no change to that method is needed.

        `abort=False` and `reason=None`: contract 3.2's `chat.abort` names a
        reason to the brain that OWNS the run, and that brain is gone. The
        socket that just came up belongs to a process that has never heard of
        `run_id`, so an abort on it would be a frame about a stranger. The
        `playback` `cancelled` frame `_cancel_run` emits is the honest report
        and it goes to whoever is listening now.
        """
        # BRIEF 388: a reply held for the old brain will never be asked for by
        # anyone who knows it; recorded and let go before anything else.
        self._refuse_held("brain_reconnected")
        run = self._current_run()
        if run is None:
            return False
        if run.cancelled or run.ended:
            # Nothing is blocked: `_on_assistant_delta` attaches over both.
            return False
        log.warning(
            "the brain link reconnected (connects=%d reconnects=%d) while run "
            "%s was in flight (started=%s ended=%s); the process that owed its "
            "audio.end is gone, so the run is cleared rather than left to block "
            "every later reply",
            connects, reconnects, run.run_id, run.started, run.ended,
        )
        self._clear_orphan_run(run, "brain link reconnected")
        return True

    def _clear_orphan_run(self, run: SpeechRun, why: str) -> None:
        """One place both orphan paths go through, so both are counted."""
        self.orphans_cleared += 1
        self.last_orphan = {
            "run_id": run.run_id,
            "why": why,
            "started": run.started,
            "waited_s": (
                None
                if not run.attached_at
                else round(self.clock.mono() - run.attached_at, 3)
            ),
        }
        self._cancel_run(run, reason=None, abort=False)

    def _cancel_run(self, run: SpeechRun, *, reason: str | None, abort: bool = True) -> None:
        """Stop this reply. `reason` non-None sends `chat.abort` with it.

        `tts_cancel` before the socket is left, carried from
        `cortex_client.py:452-459`: "tell the server to stop synthesizing the
        rest of the queued clauses before closing (cortex keeps generating +
        discarding the remainder otherwise)."
        """
        with self._run_lock:
            if run.cancelled:
                return
            run.cancelled = True
            self._epoch += 1
        # AT the `speaker.clear()`, because they are the same act: the queued
        # audio and the expressions anchored to it go together or the second
        # outlives the first. Every cancel path arrives here -- the barge,
        # `audio.cancelled`, `run_state` aborted/error, the orphan clear and
        # `session_reset` -- so none of them needs its own drop.
        self._drop_anchored(run, "cancelled")
        # TASK 83, body 0.8.4, and it is BEFORE the clear on purpose: audio
        # sitting in the handoff is audio the writer is about to hand the
        # device, so clearing the buffer without draining the queue would let
        # the next chunk in behind the clear. See `_write_pcm` for why the
        # ORDER of these two -- flag, discard, clear -- is what makes "no PCM
        # of a cancelled run plays after it" true by construction.
        self._discard_pcm_handoff(reason or "cancelled")
        self.speaker.clear()
        self.voice.send_json({"type": "tts_cancel"})
        self._emit_playback(run, "cancelled", force=True)
        # TASK 83, body 0.8.4. THE RECORD OF THE BARGE, which until now did
        # not exist: `_emit_speaker_report` was reachable only from
        # `_tick_playback`'s end branch, which needs `run.ended`, and a
        # cancelled run returns nineteen lines before it -- so 0 of the 121
        # barges on the live robot had a `speaker_report`
        # (`bench/83/gx10-1/census.md`) and the one outcome the frame was
        # built to explain was the one it could never describe. Emitted AFTER
        # `speaker.clear()` so `cleared_samples` on the row is the audio this
        # barge actually threw away, which is the number the row is for.
        # Once per run: `_cancel_run` returns above if `run.cancelled`, and
        # `_tick_playback` returns on a cancelled run before its end branch.
        self._emit_speaker_report(run, "cancelled")
        # TASK 134 ITEM 2: and the cue the reply deferred, for the same reason
        # the drain plays it -- `speaker.clear()` has just run, so there is no
        # sentence left for a clip to be spliced into. A barge is still an end of
        # audio, and a tone owed to the ear is owed whichever way the reply
        # finished.
        self._flush_mute_cue("cancel")
        if abort and reason is not None:
            # Contract 3.2: `reason` is required and closed, and
            # `frames.chat_abort` raises on anything outside the set -- "the
            # producer test is the last place a wrong one can be caught
            # cheaply". The body has exactly two of the five call sites:
            # `barge_in` (the gateway said the user spoke over audible
            # playback) and `shutdown` (this app is going down and will not
            # hear the reply). `superseded`, `superseded_merge` and
            # `stale_ack` are the coordinator's routes and in v2 the
            # coordinator is the gateway, so this body never raises them.
            self._send_frame(frames.chat_abort(run.run_id, reason))
            self.abort_sent.append(reason)
        # BRIEF 388: the `tts_cancel` above is on the socket ahead of any
        # request this sends, so the gateway has ended the cancelled reply
        # when it reads the ask for the held one. A barge refused the held
        # reply before it got here, so this asks for nothing then.
        self._attach_held()

    # -- the filler flush (task 40 piece 1) ---------------------------------

    def _flush_filler(self, why: str) -> int:
        """Drop the queued blips. Counted, and it can never reach speech.

        See `SpeakerBuffer.drop_filler` for the seam and its argument. The two
        call sites are the two transitions the old app flushed on: the reply
        starting, and the thinking loop stopping.
        """
        dropped = self.speaker.drop_filler()
        if not dropped:
            return 0
        self.filler_flushes += 1
        self.filler_samples_flushed += dropped
        log.info(
            "flushed %d queued filler samples (%.2fs) on %s; speech no longer "
            "waits behind them",
            dropped, dropped / max(1, self.cfg.speaker_rate), why,
        )
        return dropped

    # -- the anchored emotion queue (task 40 piece 2) -----------------------

    def queue_anchored(self, run_id, anchor, apply) -> bool:
        """Hold `apply` until the device has played to `anchor`. True if held.

        Contract v2 4.12's `anchor_samples`: samples of THIS `run_id`'s audio
        stream from `audio.start`, on the identical axis `playback
        .samples_played` reports (3.8) -- the stream's own rate, not the
        device's.

        FALSE IS THE FALLBACK AND IT IS BY CONSTRUCTION. Every way of not
        knowing exactly which audio the anchor names returns False, and the
        caller then applies the frame immediately, which is today's behaviour:
        no anchor, an anchor that is not a non-negative integer, no run, a run
        whose id is not the frame's, a cancelled run, or a run that has ended
        -- because `ended` means no more audio is coming and an anchor past
        what arrived would wait for a position that will never be reached.
        An anchor ALREADY PASSED is not one of these: it is queued and fires on
        the next tick, which is late but never wrong, and never worse than
        applying on arrival.
        """
        if anchor is None:
            return False
        if isinstance(anchor, bool) or not isinstance(anchor, int):
            return False
        if anchor < 0:
            return False
        with self._run_lock:
            run = self._run
            if run is None:
                return False
            if str(run.run_id or "") != str(run_id or ""):
                return False
            if run.cancelled or run.ended or run.end_reported:
                return False
            self._anchor_seq += 1
            heapq.heappush(run.anchored, (anchor, self._anchor_seq, apply))
            self.emotes_queued += 1
        return True

    def _drain_anchored(self, run: SpeechRun) -> int:
        """Fire everything the device has played past. Called on every tick.

        `max(1, anchor)` is the whole of the anchor-zero rule. `samples_played`
        is a COUNT, so `>= 0` is true before a single sample has left the
        device -- and an expression anchored to the head of the stream that
        fires while the stream is still three seconds deep in a buffer is the
        bug this feature exists to remove. One sample out is the earliest the
        head of the stream has been heard.
        """
        if not run.anchored:
            return 0
        played = self.played_stream_samples(run)
        ready: list[tuple[int, int, object]] = []
        with self._run_lock:
            while run.anchored and played >= max(1, run.anchored[0][0]):
                ready.append(heapq.heappop(run.anchored))
        # OUTSIDE the lock: `apply` runs the brain frame's normal handler,
        # which reaches the motion manager, and holding an audio lock across
        # another subsystem is how two subsystems come to share one deadlock.
        for anchor, _seq, apply in ready:
            self.emotes_fired += 1
            try:
                apply()
            except Exception:  # noqa: BLE001
                log.exception("anchored emotion at %d samples raised", anchor)
        return len(ready)

    def _drop_anchored(self, run: SpeechRun, why: str) -> int:
        """THE TRAP, closed. Everything still queued for this run, gone.

        Two ways a queued anchor outlives the audio it names, and both are
        silent. `_cancel_run` clamps the position and it stops advancing, so
        an anchor past the cut waits for a number that can never arrive --
        for ever, on a heap that the next reply's frames pile onto. And while
        filler is unflushed the shared FIFO keeps the device position moving,
        so the anchor could instead fire against somebody else's audio. Both
        end here, at the one place the run dies.
        """
        with self._run_lock:
            pending = list(run.anchored)
            run.anchored.clear()
        if not pending:
            return 0
        self.emotes_dropped += len(pending)
        self.last_emote_drop = {
            "run_id": run.run_id,
            "why": why,
            "count": len(pending),
            "anchors": [a for a, _s, _f in pending[:8]],
        }
        log.info(
            "dropped %d anchored expression(s) for run %s (%s); their anchors "
            "are past audio nobody will hear",
            len(pending), run.run_id, why,
        )
        return len(pending)

    def _settle_anchored_at_end(self, run: SpeechRun) -> int:
        """BRIEF 662b: the reply played out; fire what it reached, drop the rest.

        Ryan, 2026-11-28: a trailing `[EMOTION:happy]` "never acted". The
        brain dates a tag after the last spoken character at the end of the
        audio it sent, and the drain was declared while the device position
        still trailed that sample by its latency, so `_drop_anchored(run,
        "end")` threw it away on every reply since task 40. An anchor within
        `received_samples` is audio this run carried in full; one past it is
        a brain fault and is dropped and counted as `past_end`. A cancel
        never comes here: `_cancel_run` keeps dropping.
        """
        with self._run_lock:
            pending = sorted(run.anchored)
            run.anchored.clear()
        length = int(run.received_samples)
        ready = [item for item in pending if item[0] <= length]
        past = [item for item in pending if item[0] > length]
        for anchor, _seq, apply in ready:
            self.emotes_fired += 1
            try:
                apply()
            except Exception:  # noqa: BLE001
                log.exception("anchored emotion at %d samples raised", anchor)
        if past:
            with self._run_lock:
                run.anchored.extend(past)
            self._drop_anchored(run, "past_end")
        return len(ready)

    # -- the playback frame -------------------------------------------------

    def _position_loop(self) -> None:
        """The playback position, and the one other thing on this cadence.

        `sensors` rides here rather than on its own thread because contract
        3.9 caps it at 1 Hz on change and this loop already runs at 10 Hz for
        the position -- a second thread to send at most one frame a second is
        a thread to join in the teardown budget for nothing.
        """
        while not self._stopping.is_set():
            try:
                self._tick_playback()
            except Exception:  # noqa: BLE001
                log.exception("playback position tick raised")
            try:
                self.maybe_send_sensors()
            except Exception:  # noqa: BLE001
                log.exception("sensors tick raised")
            self._stopping.wait(POSITION_POLL_S)

    def _tick_playback(self) -> None:
        run = self._current_run()
        if run is None:
            return
        # THE ORPHAN BACKSTOP, and it must be BEFORE the `not run.started`
        # return below -- an unstarted run is exactly the shape being caught,
        # so a check placed after that guard would never run. This is the half
        # of task 39 item 2 with no event to hang on: a brain that dies with
        # no clean 1012 leaves no reconnect for `on_brain_reconnect` to fire on.
        if (
            not run.started
            and not run.cancelled
            and not run.ended
            and run.attached_at
            and self.clock.mono() - run.attached_at >= UNSTARTED_RUN_DEADLINE_S
        ):
            log.warning(
                "run %s has been attached for %.1fs with no audio.start and no "
                "audio at all (bound %.0fs); treating it as gone so the next "
                "reply can attach. Nothing but audio.end sets `ended`, and the "
                "process that owed it is not answering.",
                run.run_id,
                self.clock.mono() - run.attached_at,
                UNSTARTED_RUN_DEADLINE_S,
            )
            self._clear_orphan_run(run, "no audio within the unstarted bound")
            return
        if not run.started or run.cancelled:
            return
        # BESIDE `_emit_playback`, and before every remaining return in this
        # method: the drain has to run on the drain-out ticks too, which is
        # where an anchor near the end of the reply is reached. A cancelled
        # run returns above with an empty queue -- `_cancel_run` dropped it.
        self._drain_anchored(run)
        if run.end_reported:
            return
        if run.ended:
            floor = self.cfg.speaker_rate // DRAIN_FLOOR_SAMPLES_DIVISOR
            # TASK 83, body 0.8.4: THE HANDOFF COUNTS AS BACKLOG. Before this
            # version every sample of the reply was in the speaker by the time
            # `_on_pcm` returned, so the buffer's depth WAS the backlog. It is
            # not any more: a chunk can sit in `_handoff` for a scheduling
            # slice, and the case where it does is exactly the tail of a reply
            # whose speaker is nearly empty -- which is the shape that would
            # make this branch fire early, emit `end` and the reply's whole
            # `speaker_report` while audio was still on its way to the device.
            # A plain int read: `_write_pcm` runs OUTSIDE `_handoff_cond`, so
            # the lock is never held across a blocking write, and taking it on
            # every position tick would buy nothing the GIL does not give.
            drained = (
                self.speaker.buffered_samples + self._handoff_samples <= floor
            )
            timed_out = self.clock.mono() - run.ended_at >= DRAIN_DEADLINE_S
            if drained or timed_out:
                run.end_reported = True
                self._emit_playback(run, "end", force=True)
                # TASK 80. HERE, and not at `audio.end`: this is the one
                # instant at which the device has finished this reply, and it
                # is the instant `run_id` is still in hand (`run.run_id`, two
                # lines up on the same object). See `_emit_speaker_report`.
                # TASK 134 ITEM 2: the deferred mute cue plays HERE, at the
                # speaker's own drain, which is what Ryan's "after" means. After
                # the report, so the row describes the reply's audio and not the
                # cue's.
                self._emit_speaker_report(
                    run, "drained" if drained else "deadline"
                )
                # The device has finished. BRIEF 662b, body 0.8.31: an anchor
                # at or before the reply's length names audio that HAS been
                # played -- the drain is declared with the last ~20 ms plus
                # the device latency still to go, so the reply's final sample
                # is never reached by the position -- and it FIRES here. Only
                # an anchor past everything received is dropped and counted.
                # Nothing outlives the reply either way.
                self._settle_anchored_at_end(run)
                self._flush_mute_cue("drain")
                return
            self._emit_playback(run, "position")
            return
        if (
            not run.ended
            and run.last_audio_mono
            and self.clock.mono() - run.last_audio_mono > END_IDLE_GRACE_S
        ):
            # Rules section 8's end backstop, driven-mode value: "the backstop
            # has to outlast a gap in RECEPTION (a TTS-engine stall mid-reply),
            # not just a dropped end frame."
            log.warning("no TTS audio for %.0fs; ending the run", END_IDLE_GRACE_S)
            self._on_audio_end()
            return
        self._emit_playback(run, "position")

    def played_stream_samples(self, run: SpeechRun) -> int:
        """Where this reply is, in the STREAM's own sample rate.

        Contract 3.8: "`samples_played` -- samples of THIS stream emitted by
        the device, at `sample_rate`", and `sample_rate` is the gateway's
        24 kHz, not the speaker's 16 kHz. So the device position is mapped
        back through the resampler's ratio. The conversion is exact by
        construction (the ratio IS `src/dst`), and it is written out rather
        than folded in because a reader of the gateway's rows comparing
        `samples_played` against the audio it sent must be able to see which
        rate each number is in.
        """
        device_played = self.position.played_samples(
            self.backend.output_time() if self.backend is not None else None,
            handed_to_device=self.speaker.samples_out,
            latency_s=self.backend.output_latency_s() if self.backend is not None else None,
            buffered_samples=self.speaker.buffered_samples,
        )
        in_stream = device_played - run.origin_sample
        if in_stream <= 0:
            return 0
        in_stream = min(in_stream, run.written_samples)
        ratio = run.src_rate / self.cfg.speaker_rate if self.cfg.speaker_rate else 1.0
        return int(in_stream * ratio)

    def _first_in_room(self, run: SpeechRun, *, final: bool = False) -> float | None:
        """BRIEF 662b: resolve this reply's `first_in_room` once, and keep it.

        `t0` is the DAC time of the first speech sample, extrapolated on the
        output stream's own clock from the last block `note_block` saw -- the
        same clock `inputBufferAdcTime` is on.
        """
        if run.first_in_room_why != "pending":
            return run.first_in_room_ms
        first = self.speaker.first_speech_out
        block = self.position._block
        t0 = None
        if first is not None and block is not None and self.cfg.speaker_rate:
            dac, first_sample, _n = block
            t0 = dac + (first - first_sample) / float(self.cfg.speaker_rate)
        elif first is None and not final:
            return None  # no speech handed over yet: still pending
        ms, why = first_rise(self.mic_levels.snapshot(), t0, final=final)
        if why != "pending":
            run.first_in_room_ms, run.first_in_room_why = ms, why
        return ms

    def _emit_playback(self, run: SpeechRun, state: str, *, force: bool = False) -> None:
        """One `playback` frame, on a clause boundary or on the floor.

        Contract 3.8's cadence, re-derived into two rules that answer two
        consumers -- see `POSITION_FLOOR_S`. `state` is one of the four the
        contract closes on, and `frames.playback` raises on anything else.
        """
        samples = self.played_stream_samples(run)
        # THE FIRST-SPEECH STAMP, made relative to `audio.start`. Absolute it
        # would be an index into a counter that only this process knows the
        # origin of; relative it is the answer on its own -- how much audio of
        # ANY kind the device played between this reply's `audio.start` and
        # its first actual word. On the DEVICE axis, which is why
        # `device_rate` goes on the frame beside it: `sample_rate` there is
        # the stream's 24 kHz and two rates on one frame with one name is the
        # class of bug this module writes its conversions out longhand to
        # avoid.
        first_speech = self.speaker.first_speech_out
        if first_speech is not None:
            first_speech = max(0, first_speech - run.origin_sample)
        text = self.state.run_text.get(str(run.run_id or ""), "")
        prefix = ""
        if text and run.written_samples:
            fraction = min(1.0, max(0.0, samples / max(1, run.received_samples)))
            played_s = samples / run.src_rate if run.src_rate else 0.0
            # The rate cap. Its only remaining job is the case the deployed
            # app's comment names -- "text was sent to the WS well ahead of
            # its audio (proportional would over-claim)" -- which in this
            # shell is the normal case, because `assistant_delta` arrives on
            # `/robot` as the model generates and the PCM arrives here after
            # synthesis. See `MAX_CLAIMED_CHARS_PER_S`.
            cap = (played_s * MAX_CLAIMED_CHARS_PER_S) / max(1, len(text))
            prefix = played_clause_prefix(text, min(fraction, cap))
        now = self.clock.mono()
        changed = prefix != run.text_reported
        if not force and not changed and (now - run.last_emit_mono) < POSITION_FLOOR_S:
            return
        run.text_reported = prefix
        run.clauses_reported = count_clauses(prefix)
        run.last_emit_mono = now
        self._send_frame(
            frames.playback(
                state,
                run_id=run.run_id,
                samples_played=samples,
                sample_rate=run.src_rate,
                # Contract 3.8, added 2026-09-15 (task 39 Part E): WHICH of the
                # three answers produced `samples_played`. It was on this
                # body's local status surface only, and the two consumers --
                # the gateway's echo check and its barge-in gate -- are on the
                # other box, so they were reading a position with no way to
                # know whether it was the device's or the deployed app's
                # device-early buffer depth (called "256 ms-early" here until
                # 2026-09-24; the robot reads 0.064 s -- see the module
                # docstring's correction). Read AFTER
                # `played_stream_samples`, because that call is what sets it.
                position_source=self.position.source,
                clauses_played=run.clauses_reported,
                text_played=prefix,
                first_speech_sample=first_speech,
                buffered_samples_at_start=run.buffered_at_start,
                device_rate=self.cfg.speaker_rate,
                first_in_room_ms=self._first_in_room(run),
            )
        )

    def _emit_speaker_report(self, run: SpeechRun, end_reason: str) -> None:
        """ONE `speaker_report` frame per reply, at the end of its audio.

        TASK 80, body 0.8.3, contract 3.11. The question it answers is the one
        `SpeakerBuffer.detail()` cannot: "did the speaker starve, or drop
        anything, or fall behind, while THIS reply was playing" -- for a reply
        that has already finished, from the brain's own tables. Everything on
        `/status` is a lifetime total with no `run_id` and no time on it.

        DOES THE SHELL KNOW THE `run_id` HERE? YES, and from the source rather
        than from timing: this method is called from `_tick_playback`'s end
        branch with the live `SpeechRun`, whose `run_id` was set by
        `begin_speech` off `assistant_delta.run_id` and has been on every
        `playback` frame of this reply already. No correlation is invented.
        A run the body attached to without one (invariant 11's shape: "a reply
        this body did not ask for") carries `run_id: null`, which is the same
        null `playback` already sends and is honest -- it is joinable to
        nothing and says so.

        EVERY COUNT IS A DELTA against `run.start_mark`, never a lifetime
        total. The lifetime `underruns` is 24 on this robot today and rising;
        a per-reply row carrying 24 would say "this reply underran 24 times"
        to every future reader of the table.

        `behind_ms` IS ONE QUANTITY AND IT IS NAMED CAREFULLY: the wall time
        between the gateway finishing SENDING this reply (`audio.end`, which
        sets `run.ended_at`) and the device finishing PLAYING it. That is how
        far behind the incoming stream the speaker was at the moment the
        stream stopped -- the backlog it still had to get through. Both
        instants are `self.clock.mono()` on THIS box, so the ~3 s skew between
        the Pi and gx10-1 cannot enter it and no timezone conversion applies.
        Two properties of the measurement, said out loud rather than left for
        a reader to discover:

          * It is quantised by `POSITION_POLL_S` (0.1 s): the drain is noticed
            on a tick, so the true value is within one tick BELOW this one.
          * `end_reason` says which branch ended the reply. `drained` means
            the speaker really emptied and `behind_ms` is a measurement;
            `deadline` means `DRAIN_DEADLINE_S` fired on a device that stopped
            consuming, and `behind_ms` is then a LOWER BOUND, not a reading.
            A row that does not carry which of the two it is cannot be read.
            `cancelled` (body 0.8.4) is the third and it is NEITHER: the audio
            was thrown away rather than played, so `behind_ms` is the wall
            time since `audio.end` if one ever came and 0.0 if it did not, and
            the quantities that mean anything on such a row are
            `cleared_samples`, `clears` and `buffered_max`.

        THE CANCEL PATH IS THE SECOND CALLER, added in body 0.8.4 (task 83).
        The first eighteen hours of this frame's life had exactly one caller,
        `_tick_playback`'s end branch, which is reached only once `run.ended`
        is set by `audio.end` -- and `_cancel_run` sets `cancelled`, at which
        point `_tick_playback` returns before it. So every barge, every
        `audio.cancelled`, every orphan clear and every shutdown abort went
        unrecorded: `bench/83/gx10-1/census.md` counted 0 rows across 121
        barges. `run.start_mark` is in hand at `_cancel_run` on the same
        object, so the delta is taken the same way and nothing is correlated.

        Never raises: `_position_loop` would log it, but a record is not worth
        a tick of the position loop, and `_send_frame` on a dead link already
        returns False rather than throwing.
        """
        start = run.start_mark
        if start is None:
            # No `audio.start` was ever seen for this run, so there is no
            # reading to difference against. Recorded as a silence rather than
            # sent as a lifetime total under this reply's name.
            log.debug("run %s ended with no start mark; no speaker report",
                      run.run_id)
            return
        end = self.speaker.mark()
        behind_ms = 0.0
        if run.ended_at:
            behind_ms = max(0.0, (self.clock.mono() - run.ended_at) * 1000.0)
        self._send_frame(
            frames.speaker_report(
                run_id=run.run_id,
                buffered_max=end.peak_buffered,
                buffered_end=end.buffered,
                underruns=end.underruns - start.underruns,
                underruns_speech=end.underruns_speech - start.underruns_speech,
                underruns_filler=end.underruns_filler - start.underruns_filler,
                filler_dropped_samples=(
                    end.filler_dropped_samples - start.filler_dropped_samples
                ),
                cleared_samples=end.cleared_samples - start.cleared_samples,
                clears=end.clears - start.clears,
                behind_ms=behind_ms,
                device_rate=self.cfg.speaker_rate,
                end_reason=end_reason,
                # TASK 134 ITEM 3: a DELTA like every other count on this frame,
                # against the same `start_mark`. The lifetime `samples_out` is
                # hundreds of millions on this robot; a row carrying it would say
                # this reply played for a day.
                samples_out=end.samples_out - start.samples_out,
                # BRIEF 662b: one number per reply, resolved by now.
                first_in_room_ms=self._first_in_room(
                    run, final=end_reason != "cancelled"
                ) if end_reason != "refused" else None,
            )
        )

    # -- the brain's frames -------------------------------------------------

    def handle(self, frame: dict) -> None:
        """One inbound `/robot` frame, AFTER `frames.apply` has seen it.

        `frames.apply` is the only writer of `BodyState`; this reads the state
        it wrote and acts. `mute`, `beeps` and `rest` are therefore already
        applied when this runs, which is why the gate below reads
        `state.beeps_enabled` rather than the frame.
        """
        kind = frame.get("type")
        if kind == "sfx":
            self._on_sfx(frame)
        elif kind == "mute":
            # Contract 4.7's other half, and body 0.8.6's only new arm. Takes
            # no argument on purpose: everything it needs is the state
            # `frames.apply` has already written.
            self._on_mute_cue()
        elif kind == "volume":
            # Contract 4.14. Read from the STATE and not from the frame, for
            # the reason this docstring gives: `frames.apply` is the only
            # reader of the wire and the only writer of `BodyState`, and it has
            # already clamped and refused. A second read of `frame["level"]`
            # here would be a second parser of the protocol.
            self.gain.set_level(self.state.volume)
        elif kind == "sfx_levels":
            # Contract 4.16, brief 536 (body 0.8.20): the console's balance of
            # the beeps against speech, read from the STATE for `volume`'s
            # reason. `set_scales` is the setter that existed with no caller;
            # a family the frame did not validly carry is passed as None and
            # stays where it was. The re-render (~30 ms) runs on the link's
            # receive thread, never the output callback's.
            levels = self.state.sfx_levels or {}
            self.banks.set_scales(
                beep=levels.get("beep"),
                chirp=levels.get("chirp"),
                thinking=levels.get("thinking"),
            )
        elif kind == "run_state":
            self._on_run_state(frame)
        elif kind == "assistant_delta":
            self._on_assistant_delta(frame)
        elif kind == "session_reset":
            self._refuse_held("session_reset")
            run = self._current_run()
            if run is not None and not run.ended:
                self._cancel_run(run, reason=None, abort=False)

    def _on_assistant_delta(self, frame: dict) -> None:
        """A reply has begun. Attach the socket at the head of it.

        Voice protocol 10.1: "a driven socket that attaches after the reply
        began still gets the words that came before it", but 19.3 records the
        cost -- "(The gateway hands a late attach the text it missed, but not
        for free.)" -- so the attach happens on the first delta of a run, not
        on the first PCM.
        """
        run_id = str(frame.get("run_id") or "")
        replaced: str | None = None
        with self._run_lock:
            current = self._run
            if current is not None and current.run_id == run_id and not current.ended:
                return
            if current is not None and not current.ended and not current.cancelled:
                # Rules section 9, "one voice at a time": a second reply does
                # not overlap the first. **AND IT IS NOT DROPPED (brief 388,
                # body 0.8.17).** Until 0.8.17 this returned here on the
                # comment "the gateway serialises replies per session, so the
                # body's job is only to not attach twice" -- which was false:
                # one duplex socket carries one driven request per reply and
                # the gateway IGNORES a second while the first is in progress
                # (`gateway_voice/session.py:attach_driven`, contract 10.1 as
                # amended), so asking now would be dropped there, and this
                # body never asked again. The second reply existed as text and
                # was never spoken ("Sorry. I'll stop.", rf6e237b73e02,
                # 2026-11-07 02:51Z). It is HELD instead and asked for at the
                # first moment the gateway will take it: `audio.end` (the
                # gateway's terminal goes before it) or this body's own cancel
                # (whose `tts_cancel` goes before the request on the same FIFO
                # socket). See `_attach_held`.
                if self._held and self._held_run_id == (run_id or None):
                    return
                if self._held:
                    replaced = self._held_run_id or ""
                self._held = True
                self._held_run_id = run_id or None
            else:
                if self._held:
                    # Asked for now, or overtaken by the reply asked for now
                    # (only reachable while stopping, when `_attach_held`
                    # declines to ask).
                    if self._held_run_id != (run_id or None):
                        replaced = self._held_run_id or ""
                    self._held = False
                    self._held_run_id = None
                current = None
        if replaced is not None:
            self._report_refused(replaced or None, "replaced")
        if current is not None:
            return
        self.begin_speech(run_id or None)

    def _attach_held(self) -> None:
        """BRIEF 388: the reply ahead has ended or been cancelled; ask for the
        held one. Called only where the gateway is known to be done with the
        reply ahead -- after `audio.end`, and at the end of `_cancel_run`
        (whose `tts_cancel` the gateway reads first). Never while stopping."""
        if self._stopping.is_set():
            return
        with self._run_lock:
            if not self._held:
                return
            current = self._run
            if current is not None and not current.ended and not current.cancelled:
                return
            run_id = self._held_run_id
            self._held = False
            self._held_run_id = None
        self.second_run_attached_late += 1
        log.info("the reply ahead is over; asking for the held reply %s", run_id)
        self.begin_speech(run_id)

    def _refuse_held(self, why: str) -> None:
        """BRIEF 388: the held reply will not be spoken. One row, never silence."""
        with self._run_lock:
            if not self._held:
                return
            run_id = self._held_run_id
            self._held = False
            self._held_run_id = None
        self._report_refused(run_id, why)

    def _report_refused(self, run_id: str | None, why: str) -> None:
        self.second_run_refused += 1
        self.second_run_refused_by_why[why] = (
            self.second_run_refused_by_why.get(why, 0) + 1)
        log.info("held reply %s refused (%s)", run_id, why)
        self._send_frame(
            frames.speaker_report(
                run_id=run_id, buffered_max=0, buffered_end=0, underruns=0,
                underruns_speech=0, underruns_filler=0,
                filler_dropped_samples=0, cleared_samples=0, clears=0,
                behind_ms=0.0, device_rate=self.cfg.speaker_rate,
                end_reason="refused", samples_out=0, refused_why=why,
            )
        )

    def _on_run_state(self, frame: dict) -> None:
        state = str(frame.get("state") or "")
        if state in ("aborted", "error"):
            # BRIEF 388: a held reply whose run ended badly is not asked for.
            with self._run_lock:
                held = self._held and str(self._held_run_id or "") == str(
                    frame.get("run_id") or "")
            if held:
                self._refuse_held("aborted")
                return
        run = self._current_run()
        if run is None:
            return
        if str(frame.get("run_id") or "") != str(run.run_id or ""):
            return
        if state in ("aborted", "error") and not run.ended:
            self._cancel_run(run, reason=None, abort=False)

    def _on_sfx(self, frame: dict) -> None:
        """Contract 4.12, gated on `beeps` (4.7), one predicate at the site.

        Rules section 13's shape, carried: "one predicate `_beeps_enabled()`
        consulted at each play site", and 4.7's reason for the gate being on
        the BODY -- "a body that reconnected to a brain that forgot still
        cannot make a noise it was told not to". `frames.apply` already
        refuses to record an `sfx` while beeps are off; this is the second
        half, at the only place a sound is actually made.
        """
        bank = str(frame.get("bank") or "")
        if frame.get("stop"):
            event = self._sfx_stop.pop(bank, None)
            if event is not None:
                event.set()
                # THE RUNNING->STOPPED TRANSITION, which is the transition the
                # old app flushed on and the one `docs/rules/body-audio.md`
                # section 14 carries. Only when there WAS a loop: a `stop` for
                # a bank nothing is looping is not a transition, and a flush
                # with nothing to flush is a counter moving for nothing. (The
                # one-shot cue this guard used to be the only protection for
                # is now safe either way: since 2026-09-23 `drop_filler` keeps
                # a `cue` chunk, so a stray `stop` cannot eat a queued `tool`
                # clip.) `_flush_filler` cannot reach speech, so the exclusion
                # argument section 14 attaches to the old `speaker.clear()` is
                # not needed here.
                self._flush_filler(f"{bank} stop")
            return
        if not self.state.beeps_enabled:
            self.sfx_dropped_beeps += 1
            return
        if not self.banks.has(bank):
            # 4.12: "a body drops a bank it does not have". Counted, so the
            # gateway's asset assumptions are visible rather than silent.
            self.sfx_dropped_unknown += 1
            log.info("sfx bank %r is not one of %s; dropped", bank, self.banks.names())
            return
        cue = frame.get("cue")
        variant = None if cue is None else _as_int(cue)
        if bank in ("thinking", "ambient"):
            self._start_thinking_loop(bank)
            return
        clip = self.banks.pick(bank, variant)
        if not clip:
            return
        self.sfx_played += 1
        # `cue=True`: a ONE-SHOT clip, not the loop. Without it this write is
        # ordinary filler, and the `audio.start` flush deletes it whenever the
        # model calls its tool before it speaks -- which is the common
        # ordering, and would leave `sfx_played` counting a sound nobody heard
        # (`SpeakerBuffer._pending`, and `write`'s `cue` argument).
        self._spawn(
            "body-sfx", lambda: self.speaker.write(clip, timeout=1.0, cue=True)
        )

    def _start_thinking_loop(self, bank: str) -> None:
        """The loop whose cadence is the speaker, never a timer (Part D.5).

        Rules section 14: "the loop is `while not stop: pick a clip; await
        speaker.write(clip)` -- `write()` blocks above the 3 s high-water and
        returns as the device drains". "Never from the body's own timer" is
        satisfied by pacing on the device, and the change from the old app is
        only that the DECISION to start comes from `sfx` instead of from a
        command the body issued itself.

        Suppressed while a reply is audible, carried with its reason: "TTS
        already started -- thinking would overlap badly". And the flush on
        stop is NOT carried here: `speaker.clear()` on the running-to-stopped
        transition is only safe in the old app BECAUSE of that mutual
        exclusion, and carrying the clear without being able to prove the
        exclusion holds on a socket the gateway drives would eat a reply.
        """
        if bank in self._sfx_stop:
            return
        stop = threading.Event()
        self._sfx_stop[bank] = stop
        intro = self.banks.pick("thinking_intro")

        def _loop() -> None:
            if intro:
                self.speaker.write(intro, timeout=1.0, filler_gen=self.speaker.filler_clears)
            while not stop.is_set() and not self._stopping.is_set():
                # Read BEFORE the decision below, and handed to `write`. A
                # flush between the two refuses the write instead of letting
                # this thread put one more blip in front of the reply that
                # just started -- the one race the `run.started` check below
                # cannot close on its own.
                generation = self.speaker.filler_clears
                run = self._current_run()
                if run is not None and run.started and not run.ended:
                    break
                clip = self.banks.pick(bank)
                if not clip:
                    break
                self.sfx_played += 1
                if not self.speaker.write(clip, timeout=1.0, filler_gen=generation):
                    break
            self._sfx_stop.pop(bank, None)

        self._spawn("body-sfx-loop", _loop)

    def _on_mute_cue(self) -> None:
        """One sound when the mute STATE CHANGES. Body 0.8.6.

        RYAN'S RULING, 2026-10-01, in his words: "the double tap action should
        make a sound". What is built is a sound on the state CHANGE and not on
        the tap, and the difference is the design rather than a detail: this
        body never sees a tap. It reports raw `touch` edges and judges nothing
        (`_is_muted`, below, carries that decision and its reasons). So a tap
        the brain detected and did not act on stays silent, and a mute from
        the console chirps too -- `frames.mute` carries neither a source nor a
        `ts`, so this body could not tell the two apart if it wanted to. One
        mechanism, one sound.

        THE STATE IS READ, NEVER THE FRAME, for `handle`'s `volume` reason:
        `frames.apply` is the only reader of the wire and the only writer of
        `BodyState`. It has already assigned by the time this runs, and it
        assigns UNCONDITIONALLY, so the old value is gone and the comparison
        has to be against a memory of this module's own. That memory is
        `_mute_cue_seen`, and it is `bool | None`:

        THE FIRST MUTE FRAME OF A PROCESS IS AN OBSERVATION, NEVER A SOUND.

        AND A RE-PUSH MUST BE SILENT, which is the requirement that shaped
        everything above. The brain re-pushes `mute` as absolute state on
        EVERY reconnect (contract 2.1, `ConvergeState.frames()`), so a cue
        triggered by a frame ARRIVING would chirp on every LAN flap, and the
        re-push is byte-identical to the frame that caused the change -- there
        is no `ts` on it and no source, so nothing but the value can tell
        them apart. The comparison is what makes one rule right in both
        directions: a re-push carries the value already held and says nothing,
        while a change the body slept through carries a different one and is
        cued once, because for this body that re-push IS the change.

        THE MEMORY MOVES ON EVERY FRAME, played or not. It records what this
        body has SEEN, not what it last played: a memory that only moved when
        the speaker did would leave a suppressed change behind it and then
        chirp on the next re-push of a value already held.
        """
        muted = bool(self.state.muted)
        previous, self._mute_cue_seen = self._mute_cue_seen, muted
        if previous is None:
            #: 0.8.7: the first frame is still an OBSERVATION and still silent,
            #: but it also sets what the room believes -- the robot is already
            #: behaving this way, audibly, whether or not a tone ever said so.
            #: Without this a tap-and-untap during the first reply of a process
            #: would compare against None and chirp for a state nothing changed.
            self._mute_cue_heard = muted
            return
        if previous == muted:
            return
        if not self.state.beeps_enabled:
            # Contract 4.7 at the play site, exactly where `_on_sfx` puts it,
            # and load-bearing here for a reason it is not there: this cue is
            # the first sound this body makes of its OWN volition -- every
            # other clip is played because a brain `sfx` frame asked for it --
            # so the `beeps` knob is the only thing between it and a robot the
            # console cannot silence.
            self.mute_cue_suppressed_beeps += 1
            return
        run = self._current_run()
        if run is not None and run.started and not run.ended:
            # The predicate `_start_thinking_loop`'s loop breaks on, for the
            # same reason: the speaker does not MIX and does not interrupt --
            # one serial FIFO (`SpeakerBuffer._pending`) -- so a clip written
            # now is spliced into the sentence at whatever buffer boundary it
            # lands on, which is an arbitrary point and most likely mid-word.
            # The brain suppresses its own ack on the same ground ("no chirp
            # piled on top of a just-cleared speaker"). THE COST IS NAMED: a
            # state change while the robot is talking makes no sound, and this
            # counter is what says how often that happens.
            #
            # DEFERRED SINCE 0.8.7, NOT DROPPED. Ryan, 2026-10-01
            # (RYAN-DECISIONS 28): "A double tap while speaking should play the
            # tone after." The toggle itself still happens at once -- the mute is
            # the brain's and this body only honours it -- and what waits is the
            # SOUND, until the speaker's own drain. The reason it cannot play now
            # is unchanged and is in the lines above: one serial FIFO, no mixing,
            # so a clip written mid-reply is spliced in at an arbitrary buffer
            # boundary, most likely mid-word.
            self._mute_cue_pending = muted
            self.mute_cue_deferred += 1
            return
        clip = self.banks.pick(
            sfxmod.MUTE_ON_BANK if muted else sfxmod.MUTE_OFF_BANK
        )
        if not clip:
            # 19.5's rule at this play site too: an absent bank is silence,
            # never a raise, and this one is called from the thread that reads
            # the brain socket.
            return
        self.mute_cue_played += 1
        self._mute_cue_heard = muted
        # `cue=True` and off this thread, both for `_on_sfx`'s reasons: the
        # one-shot category survives the run-start flush and stamps nothing as
        # the reply, and `write` blocks above the high-water mark, which must
        # never happen on the thread that reads the brain socket.
        self._spawn(
            "body-sfx", lambda: self.speaker.write(clip, timeout=1.0, cue=True)
        )

    def _flush_mute_cue(self, why: str) -> None:
        """Play the cue a reply deferred, if the ear is still owed one. 0.8.7.

        CALLED WHERE THE AUDIO ENDS, not where the brain's clauses do: the
        speaker's own drain (and the cancel path, where the audio was thrown
        away and there is nothing left to splice into). Ryan asked for the tone
        "after", and after means after the sound stopped.

        THE PENDING VALUE IS TAKEN, never read: swapped to None in one step, for
        the `_audio_run_id` rule's reason -- a per-turn value that survives its
        turn gets consulted by a turn it does not belong to, which is exactly
        how the second-pass fields appeared on wake turns 36 minutes apart
        (task 108 B.7).

        TWO TOGGLES IN ONE REPLY COLLAPSE TO ONE TONE, the final state's,
        because `_mute_cue_pending` holds a STATE and not a queue of events. And
        a tap-and-untap inside one reply says NOTHING: the pending state equals
        what the room already heard, so there is nothing to tell it. That is the
        difference between announcing state and replaying events, and it is why
        the cue is a state.
        """
        pending, self._mute_cue_pending = self._mute_cue_pending, None
        if pending is None:
            return
        if pending == self._mute_cue_heard:
            self.mute_cue_deferred_cancelled += 1
            log.info("deferred mute cue resolved to silence on %s: the state "
                     "came back to the one already heard", why)
            return
        if not self.state.beeps_enabled:
            #: Re-read at the PLAY site and not trusted from the defer: the knob
            #: can have been turned off during the reply, and contract 4.7's
            #: gate belongs where the sound is made.
            self.mute_cue_suppressed_beeps += 1
            return
        clip = self.banks.pick(
            sfxmod.MUTE_ON_BANK if pending else sfxmod.MUTE_OFF_BANK
        )
        if not clip:
            return
        self.mute_cue_played += 1
        self._mute_cue_heard = pending
        log.info("deferred mute cue played on %s (muted=%s)", why, pending)
        self._spawn(
            "body-sfx", lambda: self.speaker.write(clip, timeout=1.0, cue=True)
        )

    def _is_muted(self) -> bool:
        """The brain's mute, read. THE BODY HOLDS NO MUTE OPINION OF ITS OWN.

        RYAN'S DECISION, 2026-09-15, in his words: "I would like the robot's
        'double tap' action to persist, but the mute action can trigger the
        console's mute it does not need a separate mute mechanism."

        So there is ONE mute and the brain owns it. Concretely, and this is
        the shape to keep:

          * the body reports a double tap as RAW TOUCH EDGES (contract 3.6,
            edge-triggered) and judges nothing about them;
          * the brain recognises the gesture and toggles the same mute state
            the console's button sets;
          * the brain sends `mute`;
          * the body honours it by sending no audio at all, with the beep and
            the pose agreeing with the wire.

        The gesture's own thresholds -- 0.15 s to 1.4 s apart, a 2.0 s
        cooldown, and a 10 s startup warmup during which a double bump is
        detected and SUPPRESSED because motor enable and the neutral goto read
        as touch (`docs/rules/body-motion.md` section 15) -- are the brain's
        now. None of it is lifted here.

        WHAT THAT BUYS, and why it is written in a docstring rather than left
        to be rediscovered: there is no local mute state to disagree with the
        brain's, so "the console says muted and the robot thinks otherwise"
        cannot happen on the body's side BY CONSTRUCTION. It is not a bug that
        is fixed; it is a bug that has nowhere to live. Anyone adding a local
        toggle here as a "fix" is putting it back, and
        `test_the_body_holds_no_mute_opinion_of_its_own` is what stops them:
        `frames.apply` is the only writer of `state.muted` in the package, and
        the whole audio module only reads it.
        """
        return bool(self.state.muted)

    def _set_listening(self, listening: bool) -> None:
        """The pose and the cue that must agree with the wire.

        Section 20.1's other half: in the deployed app the mute DOES reach the
        speech-onset emit (`:3399-3400`) and the transcript door
        (`:3606-3613`), so the beep stops and the listening pose stops -- and
        that is exactly why a muted robot LOOKS muted from the room while it
        streams. Here the three agree by construction rather than by three
        checks: with the mute on, nothing is sent, so no `partial` can come
        back, so this is never called. The test asserts all three from the one
        flag, and the reason it can is that there is only one flag.
        """
        if listening == self._listening:
            return
        self._listening = listening
        if self._on_listening is not None:
            try:
                self._on_listening(listening)
            except Exception:  # noqa: BLE001 -- a consumer must not drop audio
                log.exception("listening consumer raised")

    # -- sensors ------------------------------------------------------------

    def maybe_send_sensors(self) -> bool:
        """Contract 3.9: on change, at most 1 Hz. Called from the pose poll.

        `doa_deg` is the array's angle in degrees from a reading in radians,
        no sign change: 0 to 180 with 90 straight ahead of the head and BELOW
        90 the robot's LEFT (the head-frame bearing, positive left, is
        `90 - doa_deg`; brief 652c's proof, contract 3.9). Null until the
        array is measured to expose one -- which on this body it has not
        been, from this box (see `DoAPoller`).
        """
        angle_rad = self.doa.recent_angle_rad() if self.doa is not None else None
        doa_deg = None if angle_rad is None else round(angle_rad * 180.0 / 3.141592653589793, 1)
        reading = (doa_deg,)
        now = self.clock.mono()
        if reading == self._last_sensors and (now - self._last_sensors_mono) < 60.0:
            return False
        if (now - self._last_sensors_mono) < SENSORS_MIN_INTERVAL_S:
            return False
        self._last_sensors = reading
        self._last_sensors_mono = now
        return self._send_frame(frames.sensors(doa_deg=doa_deg))

    # -- the surfaces -------------------------------------------------------

    def state_name(self) -> str:
        return self.health.state()

    def speech_amplitude(self) -> float:
        """BRIEF 840: the speech wobble's source, `SpeakerBuffer.speech_level`.
        `BodyShell` hands this to `MovementManager.set_amplitude_source`."""
        return self.speaker.speech_level

    def snapshot(self) -> dict:
        """What a window reads to know whether the ears and the voice are alive.

        ON THE LOCAL SURFACE ONLY, deliberately not a field on the frozen v2
        `status` frame -- `eyes_detail`'s argument exactly: a frozen-contract
        field costs schema, prose, conformance in both directions and a
        CHANGE-LOG line, which is the right price for a health surface that
        outlives the slice and the wrong price for one whose job is to tell
        window 1 that the microphone opened.

        `position_source` is the field to read FIRST. `device` means the
        `playback` frames are the device's own position, which is what Part E's
        two playback-keyed rules assume. `latency` means the DAC time was
        unusable and the stream's own reported latency is standing in.
        `buffer` means neither was available and the body is reporting the
        deployed app's app-buffer depth -- a number known to run AHEAD of the
        sound by the device's whole output depth, which on this robot reads
        0.064 s (`/status`, 2026-09-24T00:0xZ; this said "~256 ms" until that
        date -- see the module docstring's correction). The gateway's echo
        check and barge-in gate would then be reading it. A window that sees
        `buffer` here should not tune a gate threshold, at either size.
        """
        run = self._current_run()
        return {
            "state": self.health.state(),
            "started": self.started,
            "unavailable": self.health.unavailable,
            "faults": self.health.faults,
            "last_fault": self.health.last_fault,
            "mic": {
                "rate": self.cfg.mic_rate,
                "blocksize": self.cfg.blocksize,
                "channels": MIC_CHANNELS,
                **self.mic.detail(),
                "offered": self.gate.stats.offered,
                "sent": self.gate.stats.sent,
                "bytes_sent": self.gate.stats.bytes_sent,
                "dropped_muted": self.gate.stats.dropped_muted,
                "dropped_no_socket": self.gate.stats.dropped_no_socket,
                "send_failures": self.gate.stats.send_failures,
                "muted": self._is_muted(),
            },
            "speaker": self.speaker.detail(),
            #: Contract 4.14. The FIRST audio window reads this to know the
            #: volume works: `gain.level` is what the console last sent (70 on
            #: a fresh store), `gain.factor` is what a sample is multiplied by,
            #: `gain.changes` counts level changes this process has applied, and
            #: `gain.available` is false exactly when `audioop` is gone (Python
            #: 3.13) -- which is the one state in which the slider does nothing
            #: and the robot still talks.
            "gain": self.gain.detail(),
            "position_source": self.position.source,
            "position_device_reads": self.position.device_reads,
            "position_fallbacks": self.position.fallbacks,
            "voice": self.voice.snapshot(),
            "run": None
            if run is None
            else {
                "run_id": run.run_id,
                "src_rate": run.src_rate,
                "received_samples": run.received_samples,
                "written_samples": run.written_samples,
                "started": run.started,
                "ended": run.ended,
                "cancelled": run.cancelled,
                "clauses_played": run.clauses_reported,
                "anchored_pending": len(run.anchored),
                "buffered_at_start": run.buffered_at_start,
                "first_speech_sample": (
                    None
                    if self.speaker.first_speech_out is None
                    else max(0, self.speaker.first_speech_out - run.origin_sample)
                ),
                "attached_for_s": (
                    None
                    if not run.attached_at
                    else round(self.clock.mono() - run.attached_at, 2)
                ),
            },
            #: Task 40 piece 1. The user's felt 2.5 s, as a number: how often
            #: the queued blips were flushed and how much audio went with
            #: them. A window that sees `filler_flushes` rise with
            #: `filler_samples_flushed` near zero is watching a flush that has
            #: nothing left to do, which is the healthy end state.
            #: TASK 83, body 0.8.4. The handoff between the socket reader and
            #: the speaker writer. `peak_samples` against
            #: `PCM_HANDOFF_DEPTH_S x speaker_rate` is how a window reads how
            #: close the live link ever came to the bound, rather than
            #: trusting the arithmetic that chose it; `drops` above zero means
            #: it was reached and speech was thrown away at the reader.
            #: `discards` is a cancel reaching audio that had not been written
            #: yet -- the barge working, not a fault.
            "pcm_handoff": {
                "queued_samples": self._handoff_samples,
                "peak_samples": self.pcm_handoff_peak_samples,
                "capacity_samples": int(
                    self.cfg.speaker_rate * PCM_HANDOFF_DEPTH_S
                ),
                "timeout_s": PCM_HANDOFF_TIMEOUT_S,
                "drops": self.pcm_handoff_drops,
                "dropped_samples": self.pcm_handoff_dropped_samples,
                "discards": self.pcm_handoff_discards,
                "discarded_samples": self.pcm_handoff_discarded_samples,
            },
            "filler_flushes": self.filler_flushes,
            "filler_samples_flushed": self.filler_samples_flushed,
            "filler_flushed_s": round(
                self.filler_samples_flushed / max(1, self.cfg.speaker_rate), 2
            ),
            #: Task 40 pieces 2 and 3. See the four counters' note in
            #: `__init__` for why it takes all four to read this.
            "emotes": {
                "queued": self.emotes_queued,
                "fired": self.emotes_fired,
                "dropped": self.emotes_dropped,
                "immediate": self.emotes_immediate,
                "pending": 0 if run is None else len(run.anchored),
                "last_drop": self.last_emote_drop,
                "accuracy_bound_s": round(
                    POSITION_POLL_S + self.cfg.blocksize / max(1, self.cfg.speaker_rate),
                    3,
                ),
            },
            #: Task 39 item 2: how often an orphaned run has had to be
            #: released, and by which of the two paths.
            "orphans_cleared": self.orphans_cleared,
            "last_orphan": self.last_orphan,
            #: BRIEF 388, body 0.8.17: the reply held behind the one speaking,
            #: how many were asked for late, and how many were refused and why.
            "second_run": {
                "pending": self._held_run_id if self._held else None,
                "attached_late": self.second_run_attached_late,
                "refused": self.second_run_refused,
                "refused_by_why": dict(self.second_run_refused_by_why),
            },
            "unstarted_run_deadline_s": UNSTARTED_RUN_DEADLINE_S,
            "sfx": {
                "banks": list(self.banks.names()),
                "bytes": self.banks.total_bytes(),
                # Contract 4.14: BALANCE between the families, never the level.
                # The level reaches these clips through `gain` above, once, on
                # their way out of the same speaker buffer.
                "balance": self.banks.scales(),
                "played": self.sfx_played,
                "dropped_beeps_off": self.sfx_dropped_beeps,
                "dropped_unknown_bank": self.sfx_dropped_unknown,
                "beeps_enabled": self.state.beeps_enabled,
                # BODY 0.8.6. The ONLY evidence the mute cue happened: the
                # brain's ledger records the mute and the gesture that asked
                # for it, and nothing on the wire records the sound. The
                # suppressions are here beside the plays because a cue that
                # never fires and a cue that fires and is suppressed look the
                # same from the room.
                #
                # BODY 0.8.7 RENAMED ONE KEY AND ADDED ONE. `suppressed_speaking`
                # is GONE, not kept as an alias: it counted cues thrown away
                # while the robot talked, and 0.8.7 defers them instead, so the
                # same name over a different meaning would make a 0 read as "no
                # tap during a reply" (CLAUDE.md, the counter whose meaning turns
                # under its own name). A reader of /status across the deploy sees
                # the key disappear, which is the honest signal that the
                # behaviour changed; `deferred` and `deferred_cancelled` are what
                # it became -- the second being a tap and an untap inside one
                # reply, which correctly says nothing.
                "mute_cue": {
                    "played": self.mute_cue_played,
                    "deferred": self.mute_cue_deferred,
                    "deferred_cancelled": self.mute_cue_deferred_cancelled,
                    "pending": self._mute_cue_pending,
                    "heard": self._mute_cue_heard,
                    "suppressed_beeps": self.mute_cue_suppressed_beeps,
                },
            },
            "doa": {
                "present": self.doa is not None,
                "absent_reason": self.doa_absent_reason,
                **(self.doa.detail() if self.doa is not None else {}),
            },
            "rest": self.state.rest,
            "listening": self._listening,
            "aborts_sent": list(self.abort_sent),
            "idle_s": round(max(0.0, self.clock.mono() - self.voice.last_activity_mono), 1)
            if self.voice.last_activity_mono
            else None,
            "backend": self.backend.detail() if self.backend is not None else {},
        }


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "AudioConfig",
    "AudioHealth",
    "AudioService",
    "AudioUnavailable",
    "Backend",
    "BLOCKSIZE",
    "CLAUSE_MARKS",
    "DevicePosition",
    "DoAPoller",
    "ERROR_CODES",
    "ErrorDecision",
    "FATAL_ERROR_CODES",
    "GateStats",
    "LinearResampler",
    "MAX_CLAIMED_CHARS_PER_S",
    "MIC_RATE",
    "MicUplink",
    "MuteGate",
    "POSITION_FLOOR_S",
    "PortAudioBackend",
    "SPEAKER_RATE",
    "SpeakerBuffer",
    "SpeechRun",
    "VoiceLink",
    "VoiceStats",
    "classify_error",
    "count_clauses",
    "load_sounddevice",
    "played_clause_prefix",
]

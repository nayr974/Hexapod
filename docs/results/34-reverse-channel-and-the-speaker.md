# Results 34: the reverse channel, the Pi switch, one row per person, the speaker tag — gx10-1

Task `docs/tasks/34-reverse-channel-and-the-speaker.md`. Follows task 33, which
enabled perception under systemd and **deferred** the Pi's switch because it
would have silenced two things the Pi derives from the same URL.

## Part D.1 received from gx10-2 (`3ae1c62`), and one hazard it creates

**What the STT service exposes**, as gx10-2 read it:

* `session.update` takes **`speaker_diarization: true`** and
  **`word_timestamps: true`**, and **only before the first audio frame** — it is
  **rejected once audio starts**. So it is a per-session decision taken **at open
  and at every rotation**.
* The id arrives **per word** on the completed-transcription event. **There is no
  transcript-level speaker, and no epoch or change signal.**
* Therefore the gateway must **reduce the word tags to one turn speaker** —
  majority by word count, with the mixed case recorded as a **split turn** — and
  **keep minting `speaker_epoch` itself** at session start and every rotation, as
  rules 216 already says.

### The hazard: this box rotates its STT socket every 30 minutes, and the window is one frame wide

`BRAIN_VOICE_STT_MAX_SESSION_S=1800` is **set in the live environment**, not left
at its default of 0. Task 30 put it there and `stt.py:168-186` records why:
nothing but a new socket resets the service's byte cap, so the gateway closes and
reopens — **about 48 times a day**.

**Every one of those reopens must re-send `session.update` with
`speaker_diarization: true` before its first audio frame.** And because the
service **rejects the field once audio has started**, a rotation whose first
frame beats its `session.update` does not error in a way the turn sees: **it
simply produces untagged words for the next thirty minutes**, and the only
symptom is `turns.speaker` going NULL again — which is **exactly the state we
have been in since the store was created**, so it would look like nothing had
changed rather than like something had broken.

**This is the same shape as tonight's other quiet failures** — the room heartbeat
nulling an enrolled name, the gallery read once per process, `[LOOK:<object>]`
failing into a log that goes nowhere. **It must be built with a positive check
rather than an absence:** the gateway should record, per session, whether
diarization was accepted, and a session that did not get it should say so in the
ledger rather than be indistinguishable from today.

**D.2 waits for gx10-2's announced restart and its own cost figure**, then
measures end-to-end first-token cost through the gateway against today's.

## When Ryan is back — the list, so it does not block the rest

**Ryan, 2026-09-12 22:30Z:** *"let's continue through Phase 4. I won't be around
for any testing, so hold that until I am back without blocking work."*

Everything that is code, a measurement on **bench** sessions, or a read proceeds.
These four need **him**, and each is recorded here rather than left as a silent
gap in a results file:

| owed | what it needs from him | why it cannot be faked |
|---|---|---|
| **task 33 B.2** — does the Pi track better with the feed or without | **his judgement**, watching the head follow him | the Pi logs nothing per poll (`WideFaceClient` writes a start line, a failure line and a recovery line and nothing else; staleness is computed and discarded), and the app writes no log at all. There is no telemetry to substitute for a person watching. |
| **task 32 D.2's last step** — the greeting **by name** on a return | him leaving frame for **more than the 600 s identity linger** and coming back | `arrival:Ryan` fires from the gallery label after the linger; a shorter absence is a different event, and the linger is the thing under test |
| **task 34 C** — the arrival-by-name check after the rows are merged | the same ten-minute absence, after the merge | it is the merge's acceptance, not the merge's unit test |
| **task 31 C.3** — the person sequences | **his choice among the three options for how the head is held** | the head pans uncommanded; a sequence recorded under an uncommanded pan is not reproducible, which is why C.3 has been owed since 2026-09-12 |

**Nothing on this list blocks anything else.** The Pi switch (Part B.1) proceeds
without him once Part A's routes exist — **announced, way back first** — because
it is reversible by a recorded step and does not need a person in frame. Its
**judgement** (B.2) is what waits.

## D.2's shape, fixed before it is built

Three decisions taken now rather than left to the implementation:

1. **A positive check, not an absence.** The gateway records **per session**
   whether diarization was **accepted**, and a session that did not get it
   **writes a ledger row saying so**. A lost field is then one query, not six more
   days of NULL that look exactly like the six days before them.
2. **The end-to-end cost is measured across at least one rotation**, not inside a
   single session — measuring within one session measures the only case that
   cannot fail.
3. **The reduce rule: majority by word count; a tie or a split binds nobody and
   is recorded as a split.** Stated in advance because on short turns a tie is
   common — *"yes"* and *"no"* are one word each — and a rule chosen silently at
   implementation time is a rule nobody agreed to.

## Part D.2 and D.3 built (gx10-1, 2026-09-12, on disk only)

**Nothing was restarted.** Brain PID 3052959 is still the process that started
before this change, so **none of this is live**: it takes effect at the next
brain restart, which is Ryan's or a later slice's to do. `BRAIN_VOICE_STT_URL`
is `ws://192.168.200.2:18801/v1/realtime` — gx10-2's service, which has carried
a diarizer since D.1b — and `BRAIN_VOICE_STT_DIARIZATION` is unset, so the
default (on) applies at that restart.

### The one thing that could only be learned by asking: `session.updated` echoes

`bench/34/gx10-1/session_update_probe.py`, no audio sent, one socket, 2 s:

    # sending {"type": "session.update", "session": {"sample_rate": 16000,
    #           "automatic_punctuation": true, "speaker_diarization": true}}
    {"...","session":{"input_audio_format":"pcm16","model":"...0.6b.q8_0.gguf",
      "sample_rate":16000},"type":"session.created"}
    {"...","session":{"automatic_punctuation":true,"sample_rate":16000,
      "speaker_diarization":true},"type":"session.updated"}

**The service echoes the accepted session back**, `speaker_diarization: true`
among it. `api.md` says only that the update is "answered with
`session.updated`", so this was not readable — and it matters: the acceptance
record resolves **at open, in one round trip, before any turn**, instead of
waiting for the first final's words. The word evidence is kept anyway and can
still **downgrade** an accepted session, because an echo is the service
repeating the request back and is not proof that a diarizer is loaded.

### What was built

| where | what |
|---|---|
| `gateway_voice/diarization.py` (new) | the reduce rule and nothing else: `reduce_words` (majority by word count, keyed on `start`; a tie or a split binds nobody), `normalize_speaker_id` (the engine's **1-based integer** ids to the contract's `^speaker_[0-9]+$`), `frame_fields` (the four contract fields, together or none) |
| `gateway_voice/stt.py` | `session.update` carries `speaker_diarization: true` on **every** session; `speaker_epoch` minted per socket (`secrets.token_hex(4)`); `SttEvent` carries `words` + `speaker_epoch`; the three-state acceptance machine; `ConnectBackoff` |
| `gateway_voice/protocol.py` | `final(text, diarization)` and `turn_end(diarization)`; a partial set **raises** rather than shipping |
| `gateway_voice/session.py` | the tags carried from the engine final to the one `final` frame that follows it; the ledger row; the `drive=1` stop fixed |
| `gateway_voice/marks.py` | `build_diarization_row`, and the turn's speaker/split on the `turn_marks` row |
| `gateway_voice/config.py`, `app.py` | `BRAIN_VOICE_STT_DIARIZATION`, default on |

### The three states, and how each is read back

One `ledger` row per **STT session** (not per turn), `source='gateway'`,
`json.event='stt_diarization'`, carrying `state`, `reason`, `session_id`,
`socket_id`, `speaker_epoch`, `rotation`, `engine`, `ts`:

    select json from ledger where source='gateway'
      and json_extract(json,'$.event')='stt_diarization'

* **accepted** — `session.updated` echoed the field, or a completed event's
  words carried speakers. Reason names which.
* **refused** — an `error` answered `session.update`; or the echo said false;
  or a final came back with words and none tagged; or the socket closed
  without ever answering. In every case the reason says which, and in every
  case the fact the row asserts is the same one: *the turns on this socket got
  no speaker*.
* **not_asked** — `BRAIN_VOICE_STT_DIARIZATION=0`. A different fact from
  "refused", and it reads as one.

A rotation writes another row: ~48 a day on this box, `rotation` counting up
from 0.

### The reduce rule, and the split

`majority by word count, keyed on start; a tie or a split binds nobody and is
recorded as a split` — the rule fixed above, plus D.1c's measurement that the
boundary is exact on word `start` while a long last word's `end` runs 1.16 s
past it. A split turn still sends a **complete** four-field set with
`speaker: null` (the contract's "the diarizer ranked no speaker"), and the
`turn_marks` row carries `speaker.split`, the per-speaker word counts and the
majority — so the refinement "bind the strict majority" is one line, with its
input already on the record.

### D.3: the backoff, against the measured event

250 ms doubling to a 5 s ceiling, reset on success, **on the engine** — one
per process — because the 47 attempts of 22:17–22:19Z were 47 *different*
`VoiceSession`s and a per-session hold would be cleared by the very event it
damps. A held attempt still answers `engine_unavailable` + close 4502; what is
held is this process's dialling.

The test replays the measured cadence: 47 reopens, 64 ms apart, 2.944 s.

    47 Pi reopens  ->  4 STT dials (t = 0, 0.256, 0.768, 1.792 s), 43 suppressed

### The test command and its result

    $ pgrep -a pytest        # empty
    $ uv run pytest tests/contract/test_voice_protocol_v1.py \
        tests/rules/test_speaker_tag_and_backoff.py tests/test_turn_marks.py -q
    ........................................................................ [ 79%]
    ...................                                                      [100%]
    rc=0   (91 tests)

and the gateway's other files, unchanged by this work but reading its ledger:

    $ uv run pytest tests/rules/test_turn_end.py tests/rules/test_tts_trace.py \
        tests/rules/test_decode_pacing.py tests/rules/test_tag_split_cut.py \
        tests/golden/test_turn_end.py tests/rules/test_clause_cut_points.py \
        tests/rules/test_clause_emit_reason.py tests/rules/test_yield.py -q
    rc=0   (345 tests)

## Why the camera keeps failing — read-only investigation, 2026-09-13

Ryan, 2026-09-13: *"why does the camera keep failing? the camera didn't fail
previously"*, and then the clue that reordered the work: *"days or weeks
without issue, essentially no issue. A change since then is an updated version
of the robot SDK."*

Read-only throughout. Nothing was changed on the Pi: no restart, no
`systemctl`, no file write, no sudo. Raw captures under
`bench/34/gx10-1/camera/` (112 KB, five files).

**The short answer.** The Pi does record the death, in three places nobody had
read: the kernel ring buffer, the app's `camera_pipeline` sink counters, and
the shape of the app's shutdown. The frame source is the app's **own**
in-process GStreamer graph, and it dies by **wedging the Pi's hardware JPEG/ISP
mem2mem codec (`bcm2835-codec`)** — a thread parks uninterruptibly in
`v4l2_m2m_fop_poll` and never comes back. Nobody takes the camera away from the
app; the app still owns it, wedged, right up to the moment it is SIGKILLed.
Ryan's SDK clue survives as **the only change in the stack** in the right
window, but as a correlation, not a demonstrated mechanism.

### What the logs say, at each death time

Two instruments survive, with very different reach.

* **`journalctl` is volatile and short.** `/var/log/journal/` is **empty**; the
  journal lives in `/run/log/journal/` (tmpfs) and is capped at ~73 MB, which
  at this log rate is about **35 hours**. The machine has been up since
  2026-09-10T18:53Z but the earliest retained entry is
  **2026-09-12T14:25:08Z**. `journalctl --list-boots` lists exactly one boot.
  So events 1 and 2 are gone from it entirely, and event 3's *onset* (12:06Z)
  is 2 h 19 m before the window opens.
* **`dmesg -T` reaches back to boot.** Only 964 lines for 2¼ days, so the whole
  boot's kernel log is intact — it covers events 2, 3 and the control.
  `kernel.dmesg_restrict=0`, so no root was needed.

**Event 1 — 2026-09-06/07.** No kernel evidence: it predates this boot. What
exists is results 21's handoff and `bench/21/partB/90-incident-camera-black.txt`,
and the app-level signature there is identical to the later ones: `503 38B`
from `:8765/camera/latest.jpg` while `camera-tick` ran at 24.7–24.9 Hz, and
**no `camera_pipeline` sink lines at all** in the capture until the restart at
21:20:17Z, after which they resume (`lores_sink … 13.x Hz`, `jpeg_sink … 8.4 Hz`,
`hd_sink … 19.0 Hz`). Note the date: the fix on 09-07T21:19Z was a redeploy of
the *same* wheel to force a restart — the failure **predates** it.

**Event 2 — 2026-09-11.** The kernel names the dying thread:

    [Fri Sep 11 05:40:06 2026] vc_sm_cma_vchi_rx_ack: received response 2668687, throw away...
    [Fri Sep 11 05:42:55 2026] INFO: task queue2:src:13811 blocked for more than 120 seconds.
    [Fri Sep 11 05:42:55 2026] task:queue2:src      state:D stack:0     pid:13811 tgid:13777 ppid:13629
    [Fri Sep 11 05:42:55 2026]  __mutex_lock_slowpath+0x1c/0x30
    [Fri Sep 11 05:42:55 2026]  mutex_lock+0x50/0x70
    [Fri Sep 11 05:42:55 2026]  v4l2_m2m_fop_poll+0x38/0x80 [v4l2_mem2mem]
    [Fri Sep 11 05:42:55 2026]  v4l2_poll+0x50/0xc8 [videodev]
    [Fri Sep 11 05:42:55 2026]  __arm64_sys_ppoll+0xb4/0x148

(dmesg prints local time, BST = UTC+1.) The report repeats at 120, 241, 362,
483, 604, 724, 845, 966, 1087 and **1208 seconds**, then:

    [Fri Sep 11 06:01:02 2026] Future hung task reports are suppressed, see sysctl kernel.hung_task_warnings

`ppid 13629` is `daemon_launcher.sh`, i.e. this is the rrrobot app's own
thread. Blocked ≥1208 s at 05:01:02Z means it went into D state at about
**04:40:54Z**, which coincides with the `vc_sm_cma_vchi_rx_ack … throw away`
at 04:40:06Z — a VideoCore shared-memory reply arriving after the requester had
already given up, i.e. a VPU-side timeout.

**This is 3 h 20 m before the 08:00Z onset in the task's table.** The camera
died at 04:40Z; 08:00Z is when it was noticed.

The recovery at 23:02Z is recorded too, and it is the important half:

    [Sat Sep 12 00:03:04 2026] vc_sm_cma_import_dmabuf: imported vc_sm_cma_get_buffer failed -512
    [Sat Sep 12 00:03:04 2026] bcm2835_mmal_vchiq: vchiq_mmal_submit_buffer: vc_sm_import_dmabuf_fd failed, ret -512
    [Sat Sep 12 00:03:04 2026] bcm2835-codec bcm2835-codec: device_run: Failed submitting ip buffer
    [Sat Sep 12 00:03:04 2026] vc_sm_cma_import_dmabuf: imported vc_sm_cma_get_buffer failed -12
    [Sat Sep 12 00:03:04 2026] WARNING: CPU: 0 PID: 13858 at drivers/media/common/videobuf2/videobuf2-core.c:2215 __vb2_queue_cancel
    [Sat Sep 12 00:03:04 2026]  bcm2835_codec_release+0x64/0x110 [bcm2835_codec]
    [Sat Sep 12 00:03:04 2026]  v4l2_release+0xc4/0x100 [videodev]
    [Sat Sep 12 00:03:04 2026]  __fput+0xd0/0x2e0
    [Sat Sep 12 00:03:04 2026]  do_exit+0x2e8/0x9a8
    [Sat Sep 12 00:03:04 2026]  get_signal+0x960/0xa20
    [Sat Sep 12 00:03:04 2026] videobuf2_common: driver bug: stop_streaming operation is leaving buffer 0 in active state

Read that call chain: `get_signal → do_exit → __fput → v4l2_release →
bcm2835_codec_release`. The process is **being killed**, and only then is the
codec fd closed — and the codec still has buffers the hardware never returned.

**Event 3 — 2026-09-12.** The onset at 12:06Z is **unrecorded, and we now know
why**: `kernel.hung_task_warnings` reads **0**. The budget (default 10) was
spent on event 2 at 05:01:02Z and does not refill until reboot. Every hang
after that one is silent. The kernel's only entries between are two more
VideoCore complaints that did *not* kill the pipeline —
`vc_sm_cma_vchi_rx_ack … throw away` at 02:56:51Z and `vc_sm_vpu_event: Unknown
vpu cmd acd16dc0` at 05:34:21Z — so those warnings are necessary-but-not-
sufficient and cannot be used as a death marker on their own.

The recovery at 18:33Z is recorded, and it is the same signature as event 2
(PID 739235, `leaving buffer 1 in active state`), preceded in the app log by
the line that matters:

    18:33:26Z  reachy_mini.apps.manager.runner - INFO - Stopping app rrrobot
    18:33:31Z  [INFO] rrrobot.camera_worker: Camera worker stopped
    18:33:46Z  reachy_mini.apps.manager.runner - WARNING - App did not stop within timeout, forcing termination
    18:33:46Z  kernel: videobuf2_common: driver bug: stop_streaming operation is leaving buffer 1 in active state

The Python camera-worker thread exits cleanly in 5 s. The **process** cannot
exit, and is SIGKILLed 15 s later, because a different thread is parked in the
kernel on the codec.

**Control C — 2026-09-13T00:34:31Z.** Subtracting it is what makes the rest
readable:

    00:34:31Z  Stopping app rrrobot
    00:34:37Z  [INFO] rrrobot.camera_worker: Camera worker stopped
    00:34:38Z  Returning robot to zero position          <- no "did not stop within timeout"
    00:34:39Z  Starting app rrrobot
    00:34:43Z  kernel: dw9807 10-000c: I2C write STATUS address fail ret = -5   (x12)
    00:34:45Z  [INFO] rrrobot.camera_pipeline: CameraPipeline started: 2304x1296@30fps -> lores 320x180, JPEG 1920x1080 (q65), HD 960x540
    00:34:55Z  [INFO] rrrobot.camera_worker: Camera worker started (own-camera)
    00:34:58Z  kernel: usb 1-1.2.2: reset high-speed USB device number 8 using xhci-hcd

So the **`dw9807` autofocus-VCM I2C errors and the USB reset appear in all four
events and are ordinary restart noise — not fault markers.** The differential
between a real fault and a clean restart is exactly three things, present in
events 2 and 3 and absent in C:

1. `App did not stop within timeout, forcing termination` (the app must be SIGKILLed);
2. `bcm2835-codec … device_run: Failed submitting ip buffer` / `vc_sm_cma_import_dmabuf … failed`;
3. `videobuf2_common: driver bug: stop_streaming … leaving buffer N in active state`.

### Does the Pi record the pipeline's death?

**Yes — contradicting results 30 and 31.** Three corrections:

* **The app is not logless.** Its stdout is captured under
  `reachy-mini-daemon.service` as `daemon_launcher.sh[13629]: …`. The reason
  `journalctl _PID=<app>` is empty is that the app is a *child* whose output is
  piped to the launcher, so entries carry the launcher's PID, not the app's.
  Everything the app logs is there.
* **The pipeline has a health counter, and its silence is the record.**
  `rrrobot.camera_pipeline` emits `lores_sink / jpeg_sink / hd_sink: N frames /
  10.0s = X Hz` every 10 s per branch. Counted over event 3's dead window
  (14:25Z–18:30Z): **0 lines**. Counted over 24 minutes after the restart:
  **363 lines**. Same in the event-1 capture. It is unambiguous, and it is
  detectable by absence.
* **What the app logs *instead* is a decoy.** Through the whole 4-hour dead
  window `rrrobot.camera_worker` logged exactly two kinds of line —
  `camera-tick` (2927×) and `Scan body rotation` (162×) — and nothing else. No
  error, no warning, no state change. And the tick looks healthy:

      faulted  camera-tick: 124 ticks / 5.0s = 24.7 Hz | cacheread avg=0.0 | downsample avg=0.0 | submit avg=0.0 | state avg=0.0 | tick avg=0.1     vision=0%
      healthy  camera-tick: 123 ticks / 5.0s = 24.4 Hz | cacheread avg=0.0 | downsample avg=0.0 | submit avg=0.8 | state avg=0.8 | tick avg=3.1     vision=4%

  **All four sub-timers collapsing to 0.0 ms, with `vision=0%`, is the fault
  signature hiding inside the healthy-looking Hz.** The reason is in the code:
  with no frame, `submit` never runs; with no frame submitted, the vision
  subprocess never emits `EvtFaceLost`; with no `EvtFaceLost`, `_latest_face`
  stays pinned at the last detection ever seen, so every tick re-drives the
  same stale face, the IK memo hits, and `state` collapses too
  (`camera_worker.py:1453-1476`, `vision_subprocess.py:938-941`). The robot
  sits at 25 Hz staring at a face that left hours ago.

What the Pi does **not** record is an affirmative fault line, and the two
instruments that would have produced one are both disabled by construction:
`pull-sample` (`camera_pipeline.py:212`) blocks with **no timeout**, and the
10 s throughput log sits *after* it in the same loop — so a stalled branch
never even prints `0.0 Hz`; and `CameraPipeline` **never watches the GStreamer
bus**, so the encoder's `GST_MESSAGE_ERROR` is never read. There is no
staleness watchdog, no thread-liveness check and no restart path anywhere in
the camera code.

### The candidates

| # | candidate | verdict | evidence |
|---|---|---|---|
| 1 | libcamera / ISP errors at the death times | **excluded as the trigger** | Not one `libcamera`, `imx708`, `unicam` or `rp1-cfe` error in the whole boot's kernel log. The errors are all downstream of libcamera, in `bcm2835-codec` / `vc_sm_cma`. |
| 2 | hardware JPEG encoder (`/dev/video31`) stalling | **SUPPORTED — the primary finding** | `queue2:src` in D state ≥1208 s in `v4l2_m2m_fop_poll`; `bcm2835-codec: device_run: Failed submitting ip buffer`; `__vb2_queue_cancel` WARNING reached only via `do_exit`; `leaving buffer N in active state` at both real recoveries and at neither clean restart. `/dev/video31` confirmed as `bcm2835-codec-encode_image`. |
| 3 | thermal throttling | **excluded** (for this boot) | `vcgencmd get_throttled` = **0x0** — the sticky "has-occurred" bits are clear since boot, so no throttle or under-voltage event at any of events 2, 3 or C. 58.4 °C now; the only thermal line in the kernel log is the governor registering at boot. Untestable for event 1, which predates this boot. |
| 4 | pipeline thread dying on a swallowed exception | **excluded as the cause of the outage** | The thread did not die — it ticked at 24.7 Hz throughout. Separately, the swallow *is* real (`camera_worker.py:1475`, broad `except Exception` → log → continue forever) and it did fire on 09-12 *after* recovery: `AssertionError: u must be in [0, 2304]` at 25 Hz, from `yunet_tracker.py:230-233` emitting an unclamped `eye_center_norm` that `_velocity_lead`'s early returns never clamp. That is a genuine unguarded bug, but it is a different bug — it floods the log rather than silencing the camera. |
| 5 | memory pressure | **excluded** | Zero OOM kills in the kernel log; `MemAvailable` 2.8 GB of 3.8 GB; swap entirely unused; `CmaFree` 404 MB of 512 MB; no `cma: alloc failed` / `page allocation failure`. App RSS 192 MB. The one `-12` (ENOMEM) is `vc_sm_cma_get_buffer` inside the *teardown* of an already-wedged codec, not a cause. |
| 6 | a sensor-mode or pipeline change in the 09-07 redeploy | **excluded** | `diff` of `body/env/history/20260906T092248Z-deploy.env` against `20260907T211956Z-deploy.env` is **two lines**, both host addresses (`REACHYD_URL`, `CORTEX_WS_URL`: `10.0.0.42` → `192.168.88.1`). No camera knob changed. `RRROBOT_OWN_CAMERA=1` and `ASD_BINDER_ENABLED=true` are identical across every deploy record. In RRRobot, `git log --since=2026-09-01 -- robot/src/rrrobot/` is one voice-only commit (`487a4db`); the camera files last changed **2026-07-10**. The wheel went 0.2.565 → 0.2.566, voice work only. And event 1 *predates* the redeploy — the redeploy was the fix. |
| **7** | **the reachy_mini SDK update (Ryan's clue)** | **SUPPORTED as correlation; its proposed mechanism EXCLUDED** | see below |

### Ryan's clue, tested

The proposed mechanism — *the updated daemon or its libcamera stack takes the
camera away from the app's graph* — is **excluded**, on four independent
readings:

* The daemon runs **`--no-media`** (`/opt/reachy_overrides/daemon_launcher.sh`,
  `exec python -u /opt/reachy_overrides/daemon_main.py --wireless-version
  --no-wake-up-on-start --no-media`), whose own comment reads: *"the daemon does
  NOT own the camera/mic/WebRTC … no tee/IPC, no camera grab at boot, no
  release_media handoff."* That file is dated **2026-07-10**, two months before
  the failures — so the bypass is not the new thing either.
* **Zero** hits on any daemon media/camera/WebRTC route across the entire
  journal. The daemon served only `current-app-status`, `daemon/status`,
  `check-updates`, `volume/*` — and exactly one `POST /api/apps/restart-current-app`.
* No second process holds `/dev/video*`.
* Most decisively, the kernel evidence is the **opposite** of a device being
  taken away. A revoked device returns an error; it does not park a thread in
  uninterruptible D state for 20 minutes inside the m2m device's own mutex, and
  it does not leave the app still holding queued codec buffers at `do_exit`.
  The app never lost the camera. It was still holding it, wedged, when it was
  killed.

But the **correlation survives, and it is the only one that does.** The SDK
install history, from uv's cache:

    Apr 30  reachy_mini 1.7.0
    May  6  reachy_mini 1.7.1
    May 14  reachy_mini 1.7.3
    Jun  3  reachy_mini 1.8.0
    Jun 30  reachy_mini 1.8.4        <- ran from here ...
    Sep  6 02:41  reachy_mini 1.10.0 <- ... to here

The Pi ran **1.8.4 from 2026-06-30 to 2026-09-06** — including the eight weeks
after the own-camera bypass went live on 07-10 — with no camera failure. That
is Ryan's *"days or weeks without issue."* On **2026-09-06 at 02:41 local
(01:41Z)** the SDK jumped **1.8.4 → 1.10.0**, reinstalling **38 of the 139
packages in the app's own venv** (`reachy_mini` 1.10.0, `numpy` 2.5.2, `scipy`
1.18.1, `onnxruntime` 1.27.0, `pycairo` 1.29.1, …). The first camera-black is
**the same day** — the robot's own 2026-09-06 digest, *"I explained my camera
has been black"*, quoted in results 21.

Nothing else in the camera-adjacent stack moved. `dpkg` has had **no package
activity since 2026-07-09** (`/var/log/dpkg.log` is empty, `dpkg.log.1` ends
2026-07-09 23:52), so libcamera 0.6.0+rpt20251202-1, `gstreamer1.0-libcamera`
and `rpicam-apps` 1.11.0 are unchanged. The kernel is unchanged. The camera
code is unchanged since 07-10. The camera env is unchanged.

**So: supported as the only candidate change in the right window, not as a
demonstrated mechanism.** I could not find a path by which a Python-level SDK
upgrade wedges a kernel m2m codec, and I will not invent one. The honest
statement is that the SDK update is the sole surviving correlate and the
experiment that would settle it is Ryan's option 1 — pin the SDK back to 1.8.4
and run. **There is nothing the Pi could log that would distinguish it; only
the pin will.**

### What actually wedges, and a contradiction nobody had ruled out

The app owns the camera in-process: one `Gst.parse_launch` graph,
`libcamerasrc` at 2304x1296 YUY2 @30 → `tee` → three branches, each its own
`queue` + `v4l2convert` (a `bcm2835-codec` mem2mem instance), with the JPEG
branch adding `v4l2video31jpegenc` (`camera_pipeline.py:321-358`). GStreamer
names the plain queues `queue0/1/2`, and `<name>:src` is that queue's streaming
task — so the kernel's **`queue2:src` is the third branch**, the 960x540 ASD HD
branch, which exists only because `ASD_BINDER_ENABLED=true`. Live thread names
on the Pi confirm the topology: `queue0:src`, `queue1:src`, `queue2:src`,
`jpeg_enc:src`, `CameraManager`, `IPAProxyRPi`.

**RRRobot's own source already documents this exact wedge**, for the daemon
path, in `robot/tools/camera_override/daemon_main.py:237-244`:

> *"CURRENTLY OFF: adding this branch's v4l2convert + v4l2video31jpegenc to the
> daemon's live pipeline wedged the WHOLE shared pipeline (lores + full-res +
> jpeg all stopped delivering — sockets bound, zero frames, stuck pre-PLAYING).
> Root cause under investigation (suspected bcm2835 codec-instance interaction
> with the real ISP dmabuf source …)"*

`camera_pipeline.py:17-22` asserts the in-process version is safe because it was
"verified standalone" — but that verification was of **two** branches, and the
deployed configuration runs **three**. That is the topology the kernel is
complaining about.

**And the contradiction to flag, since nobody had ruled it out: the three
deaths may not share a cause, and the evidence only proves two of them do.**
Events 2 and 3 share the recovery signature exactly (SIGKILL + stuck codec
buffers), and the control lacks it — those two are the same failure with high
confidence. Event 1 shares the *app-level* signature (503, ticks at 24.8 Hz,
`cacheread avg=0`, no sink lines) but there is **no kernel evidence for it at
all**, because it predates this boot and the journal is volatile. Event 1 is
*consistent with* the same cause and unproven. Two further caveats on the
framing: the durations in the task's table are **noticed**-times, not death
times — event 2's real death was 04:40Z, 3 h 20 m earlier than the 08:00Z in
the table, and event 3's true onset is simply unknown; and the intervals
between a restart and the next death (≈79 h, then ≤13 h) show no periodicity,
which argues against a leak with a fixed threshold and for a stochastic
VideoCore-side timeout.

### What would make the next failure diagnosable

The Pi can be made to record this properly, and none of it is exotic. In
descending order of value:

1. **Make the journal persistent.** `/var/log/journal/` exists but is empty, so
   journald falls back to tmpfs and keeps ~35 h. `systemd-tmpfiles --create
   --prefix /var/log/journal` (root) plus a `SystemMaxUse=` would have retained
   all three onsets. This is the single change that costs nothing and would have
   answered the question outright.
2. **A frame-age watchdog in the app.** `CameraWorker` already has everything it
   needs: if `camera_pipeline.get_lores_frame()` returns `None` for more than N
   seconds, log one `ERROR` and set a health flag. Today the staleness check
   exists but is per-read and silent (`camera_pipeline.py:190`, returns `None`,
   logs nothing).
3. **Move the 10 s throughput log off the blocking path**, or give `pull-sample`
   a timeout. As written, the one counter that would say `0.0 Hz` can never
   print, because it sits after the call that hangs.
4. **Watch the GStreamer bus.** `CameraPipeline` never calls `get_bus()` /
   `add_signal_watch()`, so `GST_MESSAGE_ERROR` from the wedged encoder is
   thrown away.
5. **Restore the hung-task budget**, e.g. `kernel.hung_task_warnings=-1` (root,
   Ryan's). At 0 it is currently guaranteed to miss the next hang.

### For Phase 5's list — Ryan's options, not ours

* **Pin the SDK back to 1.8.4** (the version that ran 06-30 → 09-06 without a
  failure) and run. This is the experiment that tests his clue; nothing else
  will.
* **Have the app reclaim the camera** — a watchdog that tears the
  `CameraPipeline` down and rebuilds it when frames stop, which is what the
  manual `restart-current-app` achieves in 51 s today.
* **Or drop the third branch**: set `ASD_BINDER_ENABLED=false` to return to the
  two-branch topology that was actually validated, and see whether the wedge
  stops. Cheap, reversible, and it tests the mechanism the kernel is pointing at.

The independent bug found on the way, worth its own line: **`eye_center_norm` is
unclamped** (`yunet_tracker.py:230-233`; `_velocity_lead`'s early returns at
`camera_worker.py:1537/1543/1557` bypass the `[-1,1]` clamp), so a YuNet box
extending past the frame edge throws `AssertionError: u must be in [0, 2304]`
out of `look_at_image` — caught by the broad `except` at
`camera_worker.py:1475` and re-thrown **every tick at 25 Hz**, because the IK
memo is only written after the throwing call. It flooded the journal for
minutes at a time on 09-12. Unrelated to the outage; still real.

### One reading that needs root, and was not attempted

Confirming which process holds each `/dev/video*` fd would settle the ownership
question by direct observation rather than by inference. `fuser` returned
nothing and `lsof` is not installed; `/proc/<pid>/fd` symlinks do not resolve
for a non-descendant process under the running ptrace policy. **That reading
needs root, so it is Ryan's, and I stopped there.** The conclusion does not
depend on it: `--no-media`, the zero media-route hits, and the kernel's
`do_exit`-path codec release each independently show the app never lost the
camera.

## The two-branch experiment (2026-09-13T02:50Z)

**The cheaper of the two options, taken under Ryan's delegation of Pi config
changes (2026-09-12 22:10Z), by the B.1 procedure.**

    02:49:40Z  backup on the Pi FIRST:
               /venvs/apps_venv/lib/python3.12/.env.bak-t34asd-20260913T024940Z
               the way back: line 194, ASD_BINDER_ENABLED=true
    02:49:4xZ  ASD_BINDER_ENABLED=false   (line-for-line rewrite, 235 lines in
                                          and 235 out)
    02:49:5xZ  POST restart-current-app -> 200, read as carrying no information;
               current-app-status -> "running" is the evidence
    02:50:0xZ  camera 200, 210,212 B

**The pipeline's own line is the proof, and it names the branches:**

    BEFORE  03:49:40 BST  hd_sink: 241 frames / 10.0s = 24.1 Hz
    AFTER   03:50:00 BST  CameraPipeline started: 2304x1296@30fps
                          -> lores 320x180, JPEG 1920x1080 (q65)
            03:50:10 BST  jpeg_sink 7.8 Hz   lores_sink 16.7 Hz
            03:50:20 BST  jpeg_sink 7.8 Hz   lores_sink 14.6 Hz

**No `hd_sink` line after the restart.** The third branch — `queue2:src`, the one
the kernel named parked in `v4l2_m2m_fop_poll` — **is gone, and the two the
app's own comment says were verified are the two that remain.**

**Dated so the next death, or its absence, is attributable: from
2026-09-13T02:50:00Z the Pi runs two branches.** If the codec wedges again on
two, the branch count is excluded and **the SDK pin to 1.8.4 is the next
experiment — and that one is Ryan's**, being 38 packages.

**What is lost, stated rather than buried:** the Pi's **mouth-motion active
speaker binder**. The brain's own speaker binder is meant to replace it — **but
it has never bound**: `speaker_bindings` has **0 rows**, because `turns.speaker`
was NULL for all 2,327 voice turns until diarization went live at 23:00:51Z
tonight. **So the replacement is a few hours old and unproven**, and this trade
is a real one until a binding appears.

### The Pi logs in BST, and the conversion was done

`timedatectl` on the robot: **`Europe/London (BST, +0100)`**. Its journal and
`dmesg -T` print **local** time, one hour ahead of UTC, while every row in our
store is UTC. **The clocks themselves agree** — epoch 1789267837 against
1789267838, one second apart — so only the *printing* differs.

**The investigation converted correctly and the arithmetic confirms the
diagnosis rather than merely surviving it:** the kernel's warning is stamped
`Fri Sep 11 05:42:55` **BST** = **04:42:55Z**, and a hung-task warning fires at
**120 s**, which puts the thread's death at **04:40:55Z** — matching the
independently derived onset of **04:40Z** to within seconds. **The 120 s
threshold and the onset agree, from two different sources.**

**Recorded because the next reader will trip on it**: a BST stamp read as UTC
would move every Pi-side time an hour and would have made event 2's onset
disagree with its own kernel warning.

## Part C: one row per person, and D.2's composite key applied (2026-09-13, on disk only)

Three things in one change, because two of them cannot be half-done: the person
merge, D.2's decided-and-not-applied binding key at all six sites, and the
false alarm in the diarization record. **Nothing was restarted and no live row
was touched.** The migration below rewrites live rows the next time the brain
starts, which is the repair.

### The three merge decisions, stated

Migration 0011 rekeys and does not delete, and there is no consolidate pass to
reap the second row — nor can there be: the store's four methods are `get`,
`set`, `append`, `query`, and `acl.py` refuses a fifth, so **nothing in this
system can delete an `entities` row**. So Ryan is two rows and both truthfully
display "Ryan". Two writers make the pair and each is correct on its own:
`enrol_face._confirm` put the label on `anon:<pid>` (the row that owns the
bank), and `perception/people.py:entity_key` then keyed the same live track
`id:<name>` as soon as the gallery matched the face. Perception's own model
holds **one** entity and migrates it up rules 5's ladder; it is the store that
keeps both, because a rekey there is an insert.

**1. Which key survives: `id:<name>`.** It is the top of rules 5's ladder and
the key perception's own `PeopleModel._bind` migrates a live entity *to*; it is
what `room.py`'s linger rows, `identity_states`, the `arrival:<name>` wake and
the console person page already speak; and it does not depend on the pid, so a
person keeps their name across the anonymous ledger's 14-day drop or a rebuilt
bank. On a confirmed enrolment it gets the label, `enrolled_by` and **the pid**.

The `anon:<pid>` row is **retired, not deleted and not made inert**: `label`
cleared, `merged_into` pointing at the survivor, `face_person_id` left alone.
Not inert because perception legitimately writes that key **every time this
person is in frame before their face locks** — which is a *fresh* `last_seen`,
not a stale one, so no age gate would ever have caught it. The pointer survives
those writes for one reason: `merged_into` is in `acl.ENROLMENT`'s column
allow-list and **not** in `acl.PERCEPTION`'s, and `Store.set` writes only the
columns it is given.

**2. What happens to `face_prototypes.person_key`: nothing.** It stays
`anon:<pid>` for ever, and that is now its definition — it is *perception's*
key, minted by the embedding matcher, written by `persons_store.save` on its
60 s pass from the one process that never learns the name. Moving it would mean
twelve 2048-byte blob rewrites per enrolment, twelve orphans nothing can
delete, and a lost race with the very next consolidate pass, which writes the
old keys straight back. **So the join moved instead**: `gallery.load_gallery`
resolves a named row's bank through `entities.face_person_id`, keeping
`person_key == entity key` as the fallback for rows named before 0012 and for
fixtures. Get this wrong one way and `id:Ryan` is a named person with an empty
bank — 0011's defect exactly — and the robot stops knowing him; get it wrong
the other way and an anonymous bank reaches `Gallery.match` and the robot
greets somebody by the string `anon:450ed9`. Both directions have a test.

**3. What a consumer holding the old key sees: its row, where it was.**
`get("entities", "anon:450ed9")` still answers, with `label` NULL,
`face_person_id` unchanged and `merged_into: "id:Ryan"` — one `get` from the
name and the enrolment. Nothing 404s and nothing raises. Consumers that LIST
people skip rows carrying `merged_into` (`context/blocks.py` `_roster_admits`
and `_room_sentence`, `console/perception_views.py`'s room, people index and
glance target, `perception/gallery.py`); the console person page **follows** the
pointer and reports `requested_key` / `merged_from`. A consumer that has not
been taught the column sees a nameless stranger row rather than a second Ryan:
the failure mode is "one row too few names", never "two Ryans", which is the
direction it has to point on a robot that greets people by name.

### The repair, and how it runs

`brain/src/brain/store/migrations/0012_one_row_per_person.sql`. The column and
the repair are in **one file** because the pair exists because of 0011's seam,
so the file that closes the seam repairs it; the migrator runs it exactly once,
in one transaction, records it in `schema_migrations`, and needs no operator
step beyond the restart the orchestrator already owns. It is set-based, so it
repairs every pair 0011 left and not only Ryan's: mint the `id:<label>` row
where there is none, fold the pid, provenance and the later `last_seen` into
the survivor, then retire the `anon:` row.

**It rewrites live rows when the brain next starts. That is the repair, and it
is Ryan's to run.**

**RESTART ORDER MATTERS: perception first, then the brain.** The new
`load_gallery` reads a bank through `face_person_id` *and* through the old
`person_key == key` path, so it is correct before and after the migration. The
**old** gallery is correct only before. Restart the brain first and a perception
still on the old join would find `id:Ryan` named with an empty bank and stop
recognising him until it was restarted too.

### The composite key, at all six sites

`speaker_bindings.key` is now `"<speaker_epoch>:<speaker_N>"`. `TEXT NOT NULL
UNIQUE`, no CHECK — **no migration**, exactly as D.2 said. Built in one place,
`brain/turn/binder.py:binding_key`, which returns **None** for a tag with no
epoch, so a bare-tag key is never written by anybody.

| site | what changed |
|---|---|
| `engine.bind_speaker` | takes `speaker_epoch`; keys the row on the pair; refuses and logs when there is none |
| `engine.label_for` | takes the epoch; a turn with no epoch falls through to the tag, which is what contract 4.2 says the column holds when nothing is bound |
| `engine.bind_speaker_to_face` | builds the key from `turn.speaker_epoch`; binds nothing without one |
| `engine._binding_disagrees` | reads the pair; the previous socket's row cannot veto this socket's extraction |
| `mind/intentions.speaker_is_ryan` | builds the key from the turn row's `speaker` + `speaker_epoch` (the function is duplicated into `mind`, which declares no dependencies and cannot import the brain, and is **pinned equal by a test**) |
| `console/api.py` relabel route | `{id}` may be a whole key or a bare tag plus an `epoch`; a bare tag with no epoch anywhere is **422 and no write** |

**The wire did not change.** `user_message.speaker` and
`speaker_relabel.speaker` carry the raw tag, as `body-protocol-v1` 4.10 says
they do. The epoch is the store's key and never the wire's.

**What was done about `chat.bind` having no epoch.** Two things, and the second
is the one that matters. (a) `speaker_epoch` is added to the frame as an
**optional** field in `body-protocol-v1.md` 3.4 and its schema — the frame's
`additionalProperties` is already true, so this is an addition and not a break,
and the deployed Pi is unaffected. (b) When it is absent — which is every vote
today — `bind_speaker` resolves the epoch from **the brain's own `turns` rows**:
the newest turn of that session carrying that tag. The brain minted the epoch
itself and wrote it beside the tag on every turn, so "which socket was this tag
on" is a question this store can answer. With no such turn the vote is
**ignored and nothing is written**, with a warning naming the reason. That is
deliberate: a bare-tag key is a binding that relabels whoever speaks first on
the next socket, and writing one is worse than writing none. The Pi's mouth
binder has been off since 02:50Z and `chat.bind` has no live producer, so this
refusal costs nothing today and closes the hole for good.

**The acceptance argument, on rows that already exist.** Ryan's turns at
02:43:50, 02:45:29 and 02:52:22 all read `speaker_1`, on epochs `13046f51`,
`d28f4e14` and `f3484d44` — one person, three sockets, three meanings of the
same tag. `test_ryans_three_epochs_are_three_bindings` asserts those are three
distinct keys, and
`test_three_sockets_make_three_rows_and_not_one` drives the real face binder
over all three and asserts three rows. **The first live row is still owed**: it
needs Ryan's next voice turn with one face in view, after the restart.

### The diarization record's false alarm

`10 refused against 20 accepted` was **not** a third of sessions losing
diarization. All ten carried the same reason — "the completed event carried no
words at all, so nothing was tagged" — and an empty word list is not evidence
that diarization was refused. It is evidence that **nobody said anything**: a
silent or noise-only utterance produces a completed event with an empty
`words[]` whether or not a diarizer is loaded, so the engine's answer to "is
diarization on" is not in it either way.

**Four states now, and `empty` is both a count and a state:**

```
accepted     asked and the service gave it
refused      asked and it did not
not_asked    the knob is off
empty        a completed event carried no words at all -- nobody spoke
```

As a **count** (`empty: n` on every row) it never overwrites `accepted` or
`refused`: a session that was accepted and then heard three silences is still
`accepted`, with `empty: 3`. The closing call writes one extra row exactly when
silence arrived after the state settled, and none when it did not — the dedupe
key carries the count. As a **state** it is written in one case only: the socket
ended still pending and silence was the only thing that ever happened on it.
That session has no word evidence either way, and D.2's `refused` was the false
alarm. A socket that closed pending having heard *nothing at all* is still
`refused`, unchanged, because there were no turns and no answer.

**The three real refusals are untouched and each is tested beside the empty
case** so the two cannot be confused: an `error` answering `session.update`, an
echo saying `false`, and **a completed event that carried words with none
tagged**.

`not_asked` keeps its stored spelling and was **not** renamed to `never_asked`:
rows carrying it are already on the robot and the record's whole value is that
it is one query over all of them.

One visible consequence, recorded because a reader will meet it: in the stubbed
turn harness the STT answers with a transcript and no words, so the acceptance
record now stays pending through the turn and settles at the close — the
`stt_diarization` row lands *after* `turn_marks` rather than before. On the
robot, where the words come back tagged, it still lands first.

### Test command and result

```
$ pgrep -a pytest          # empty
$ uv run pytest tests/rules tests/contract tests/golden tests/test_turn_marks.py -p no:warnings
...
3600 passed, 11 skipped, 1 xfailed in 104.03s (0:01:44)
```

The three new files are `tests/rules/test_one_row_per_person.py` (11),
`tests/rules/test_speaker_binding_key.py` (13) and
`tests/rules/test_diarization_silence.py` (10). No `--live` gate was run.

### What the brief said that the code does not bear out

**`anon:450ed9` cannot hold 19 prototypes.** Migration 0011 puts
`CHECK (prototype_index BETWEEN 0 AND 11)` on the column and
`UNIQUE (person_key, prototype_index)` on the pair — rules 5's `K = 12` — so
twelve rows is the most any one `person_key` can have. The live count of 19 is
either the whole table or more than one pid. The repair's correctness does not
depend on the number; the fixture uses twelve and says why.

## D.1 — why a lone voice is sometimes `speaker_2` (2026-09-13T05:44Z)

**The mechanism is shown on the bench; the source in the room is open.**

**What was seen live.** Of **318** single-speaker turns between 23:00Z and
05:20Z, **305** were `speaker_1`, **13** `speaker_2` and **1** `speaker_3` —
a lone voice is **not** always numbered 1.

    sqlite3 hexapod.db "select json_extract(json,'$.speaker.majority'), count(*)
      from ledger where json like '%turn_marks%'
       and json_extract(json,'$.speaker.split')=0
       and ts>'2026-09-12T23:00' group by 1 order by 2 desc;"

**The mechanism, from gx10-2's probes** (`cec6ba8`, `bb94178`): the diarizer is
a **sortformer**, whose slots are ordered by **first arrival within the
commit**. So a lone voice in slot 2 means **something was seated in slot 1 that
produced no word and no turn**. Attenuated clean speech down to **-40 dB** still
transcribes and seats slot 1 *with* words; **white noise seats nothing**; but
**0.96 s of TTS at -35 dB (RMS 26)** prepended to a clean clip gives **one run of
27 words, all `speaker_2`, no `speaker_1`** — the exact signature.
**Speech-like audio too degraded for the recogniser still seats a diarizer
slot.**

**What it is NOT, from this box's timings.** The robot's own voice is
**excluded for 13 of 14**: the gap from each lone non-`speaker_1` turn back to
the most recent `tts_trace` runs **14.1 s** for one and **58.5 s to 2,148.8 s**
for the rest. A TTS residual cannot be in the commit window of a turn that began
half an hour after the last audio played.

**And the leading-fragment-from-the-previous-turn version explains at most half:**
**7 of 14** are within 20 s of the previous transcribed utterance (2.7–11.1 s);
**7 are 37.9 s to 240.3 s after it**, with no speech of any kind in front of
them on our side.

**So the source in the room is open**, and the honest list is: the far end of a
phone call (Ryan told us on 2026-09-11 the robot had overheard one), a person
elsewhere in the house, or a television — **riding in on whatever the Pi streams
before the VAD onset.** Head-motor noise is a candidate the probe argues
*against*, since white noise seats nothing and motors are not speech-like.

**Why the check cannot be made here: the gateway retains no inbound audio.** It
streams the microphone through to the STT without keeping it. (`pcm_bytes` and
`pcm_seconds` on `turn_marks` are the robot's **outgoing** TTS to the Pi —
`session.py:620-631`, *"what actually left through `send_bytes`"* — and are
correctly zero on a turn where it did not speak.) **The capture therefore belongs
on `bench19-speak` in a quiet window, not on the live session.**

**The fix is Pi-side** — what the Pi streams before VAD onset — **or gateway
windowing**, and is on the Pi-side list.

**What this settles for the design:** the **majority rule is the reduce that
survives a leading fragment**, where a first-tag rule would be fooled by one
every time. That is the strongest argument for it and better than the one it was
adopted on.

## Part C.2 — the binding key carries the turn, and a contested turn can bind its majority (2026-09-13, on disk only)

**Two changes that land together.** Part C's key was `<speaker_epoch>:<speaker_N>`;
it is now **`<speaker_epoch>:<turn_seq>:<speaker_N>`**. And D.2's "a split binds
nobody" becomes "a **contested** turn binds its majority when that majority holds
**≥ 0.75** of the tagged words **and ≥ 5** of them".

### What the evidence actually supports about the ids

**The claim Part C rested on was too strong, and so is its opposite.** Part C
said the ids are **session**-positional — `speaker_1` is "the first voice on this
socket" — which would make a row keyed on the pair safe for the life of one
socket. Three sets of evidence, and they disagree:

* **gx10-2's cross-commit probe**: two **different** voices in two separate
  commits of one session, same epoch, and **both came back `speaker_1`** —
  three times, including with the order reversed. The speaker cache does not
  survive a commit there, and the service's docs are silent on it.
* **This robot's own rows carried the numbering across a boundary.** Ledger ids
  38389–38391 (all `turn_marks`, session `reachy`):

      38389  04:07:28  speaker_1 alone, 2 words
      38390  04:07:38  CONTESTED  {"speaker_2": 6, "speaker_1": 2}
      38391  04:07:41  speaker_2 alone, 5 words   <- 3.2 s later, STILL speaker_2

* **A lone voice is not always number 1**: of the single-voice turns since
  23:00Z, **305 were `speaker_1`, 13 `speaker_2`, 1 `speaker_3`** (D.1 above,
  with its query).

**The honest statement is narrower than any of these: the id cannot be relied on
across an utterance boundary.** A short-gap hypothesis fits both sets and so does
D.1's slot-seating one — 38391's `speaker_2` is equally explained by something
seating slot 1 that produced no word, which D.1 measured on the bench. **Neither
is established, both go to gx10-2, and nothing here is built on either.**

**That is the argument for the per-turn key, and it is stronger than the one in
the brief.** `<epoch>:<turn_seq>:<tag>` is correct if the cache resets at every
commit, correct if it never resets, and correct if it resets sometimes — because
**a row keyed on a turn is read by that turn and by no other turn that will ever
exist**. It assumes neither behaviour.

**And `adfcd90` is the discriminator that makes it safe rather than merely
cautious:** an **A-B-A clip in one commit comes back `1, 2, 1`**. Within a commit
the id is a **stable identity handle**, not a switch counter — so
**within-utterance attribution is sound**, which is the one job the voice id
still does. **The commit boundary is the only thing that does not survive.**

**The face is the durable anchor and that rule is unchanged.** A turn's speaker
is the one face in view at that turn; the name travels on the face's gallery
label, and the binder writes a fresh row every turn the person is visible for.
**With two faces in view a single-voice turn binds nobody**, until the Pi sends
a direction of arrival.

### The live row this removes

    id 2  key dfa06817:speaker_1  ts 05:15:02.574Z  face_id 450ed9
          confidence 0.988  bound_by face  seq_floor 3632

Written from Ryan's face at 05:15:02Z, and from that moment a **standing map**:
the next lone speaker on socket `dfa06817` would have inherited it and been
addressed as Ryan. **Ryan cleared `name` to NULL on that row and on the older
bare-tag `speaker_1` row by hand at 05:24:17Z**, keeping `face_id`. Migration
**0014** does the same to any other copy, by key SHAPE and not by id:

```sql
UPDATE speaker_bindings SET name = NULL
 WHERE name IS NOT NULL AND key NOT GLOB '*:*:*';
```

Cleared, not deleted — `face_id`, `confidence`, `bound_by`, `seq_floor`, `ts`
and `updated_at` all stay, so the rows remain evidence of what the binder did.
`name` is the only column that can put somebody else's name in front of a
person. Dry-run on a `VACUUM INTO` copy of the live store: both rows matched,
a seeded `dfa06817:3633:speaker_1` was left alone, `face_id` and `seq_floor`
intact on all three.

### The key at all six sites, moved together

| site | what changed |
|---|---|
| `binder.binding_key` | takes `turn_seq` as a **required** third argument; returns None without it, and refuses a two-field Part C key handed back |
| `engine.bind_speaker` | resolves epoch **and** turn from **one** `turns` row for a `chat.bind` vote; `seq_floor` is the turn in the key |
| `engine.label_for` | takes the turn; reads the row this turn wrote and no other |
| `engine.bind_speaker_to_face` | keys on the turn `_drive` minted; **writes the row on every turn**, broadcasts `speaker_relabel` only on a change |
| `engine._binding_disagrees` | reads the triple (and is narrower for it — see below) |
| `mind.intentions.speaker_is_ryan` | reads the triple; **the bare-tag fallback is removed** |
| `console` relabel route | `{id}` may be a whole triple, or a tag plus `{"epoch", "turn_seq"}`; anything short of three is **422 and no write** |

**The wire did not change.** `user_message.speaker` and
`speaker_relabel.speaker` still carry the raw tag.

**Three consequences, said out loud rather than found later:**

1. **`_drive` mints the turn sequence before the bind** and `_persist_user_turn`
   reuses it, so the key, `seq_floor`, the `turns` row and the `user_message`
   frame are **one integer**. Before this, `bind_speaker` called
   `_next_turn_seq` and **consumed** a sequence the vote never used, which is
   why live row 2 has `seq_floor` 3632 against a bound turn of 3633. The gaps
   Part C recorded as "left alone deliberately" are gone.
2. **`_binding_disagrees` is narrower.** The row it reads is this turn's own, so
   it can only disagree when the face changed between two reads inside one turn;
   it can no longer be vetoed by a binding made earlier in the socket. That is
   the price of a key that cannot be inherited, and it is the cheaper half — a
   stale veto blocks an enrolment, a stale **binding** calls a stranger by a
   name.
3. **`seq_floor` is now the same number as the key's `turn_seq`**, so the floor
   comparison is a tautology on every row a live writer produces. It is kept: it
   is the rule as `mind-faculties.md` s8 writes it, it still refuses a row with
   no floor at all, and it is the one check that would catch a writer whose key
   and floor disagreed.

### The majority rule, and why the bars apply to the contested case only

    not split                                  -> bind the only speaker, any length
    split, majority >= 0.75 AND >= 5 words     -> bind the majority
    split, otherwise                           -> bind nobody
    the split is recorded in every case

**A uniform five-word bar was the obvious mistake and the rows refuse it.** Of
the single-speaker turns since 23:00Z, **174 of 328 are under five words —
53.0%**:

```
$ sqlite3 hexapod.db "select json_extract(json,'$.speaker.words'),
    json_extract(json,'$.speaker.split') from ledger where source='gateway'
    and json_extract(json,'$.event')='turn_marks'
    and json_extract(json,'$.speaker.words') is not null
    and ts>'2026-09-12T23:00'"
  words   1   2   3   4   5   6   7+
  turns  37  48  43  46  34  30  90        (328 single-speaker, 19 contested)
```

A five-word bar applied to every turn would refuse **53% of this robot's clean
attributions** to fix one contested turn. So the bars are for the contested case
and a lone voice binds at any length, exactly as it did before.

**Replayed over the 19 contested turns actually on the robot** (same query,
`split=1`, the shipped constants):

    would bind: 9      refused by the share alone: 6
    refused by both/tie: 4      refused by the COUNT alone: 0

**The count bar has no live case yet**, which is precisely why it is tested
synthetically: `4-vs-1` clears the share (0.8) and fails the count, `6-vs-4`
clears the count and fails the share (0.6). **Without both of those tests one
bar could be dead and every test would still pass.**

The turn that motivated the change is ledger id 39290, 05:17:03Z:
`{"speaker_2": 27, "speaker_1": 3}`, fraction **0.9** — plainly hers, bound
nobody under D.2's rule, binds `speaker_2` now. The two ties in the data
(`1/1`, `2/2`) still bind nobody, and so does `18/15` at 0.545.

**What is still untested, and why the bars are not lower.** D.1c is two voices
at the floor of a similarity scale, taking turns with silence, on a clean file.
Overlapping speech, similar voices and a live mic are unmeasured. Binding a name
to the loudest half of a genuinely two-person turn is the failure that costs a
person their name.

**The split is recorded in both cases** — `speaker`, `split`, `majority`,
`majority_fraction`, `words` and `talk_s` ride on the `turn_marks` row through
`session._speaker_block` whenever the turn was tagged at all — so the bars can
be argued with from the rows rather than from memory. That is how the nine-of-
nineteen number above was produced.

### The earlier agent's work on disk

`majority-rule-WIP.patch` (17 insertions) **applied cleanly and was reused.** Its
shape is right and better than a fresh write: it hoists `majority_fraction`
above the `return` so **the value the bind is decided on and the value recorded
are the same object**, and its `if not split: bound = order[0]` branch is
exactly the correction the planning session made. What it was missing is why it
was reverted rather than left: it referenced `MAJORITY_FRACTION_MIN` and
`MAJORITY_WORDS_MIN`, **which did not exist** — the module still *imported*, so
an import check would have passed, while **every multi-voice turn would have
raised `NameError` inside `reduce_words` before `protocol.final`**, and a
restart would have published a brain that drops the reply frame whenever two
people speak. The constants are now defined, exported, and asserted by
`test_the_bars_are_where_the_module_says_they_are`.

### The two-consecutive-speakers test, and it was seen to fail first

The test the error deserved: **two consecutive single-voice turns by two
different people, both tagged `speaker_1`, on ONE epoch** — exactly what
gx10-2's probe produced three times. Run through the real binder and the real
store, with only `binding_key` swapped between Part C's shape and C.2's:

```
$ uv run python .../two_speakers.py

--- PART C  <epoch>:<tag>
    row  key=dfa06817:speaker_1           name=Sam      face_id=77c31a seq_floor=1
    label_for(speaker_1, dfa06817, turn 1) -> Sam
    label_for(speaker_1, dfa06817, turn 2) -> Sam
    label_for(speaker_1, dfa06817, turn 3) -> Sam
--- PART C.2 <epoch>:<turn_seq>:<tag>
    row  key=dfa06817:1:speaker_1         name=Ryan     face_id=450ed9 seq_floor=1
    row  key=dfa06817:2:speaker_1         name=Sam      face_id=77c31a seq_floor=2
    label_for(speaker_1, dfa06817, turn 1) -> Ryan
    label_for(speaker_1, dfa06817, turn 2) -> Sam
    label_for(speaker_1, dfa06817, turn 3) -> speaker_1
```

**Under Part C there is ONE row and the last writer owns it**, so Ryan's own
turn renders as *Sam* — not merely "the second person inherits the first
person's name", but every turn on that socket renaming itself to whoever spoke
last. Under C.2 each turn reads its own row, and **turn 3 inherits nothing at
all**, which is the property the whole change is for.

**With two faces in view both turns bind nobody**, unchanged
(`test_the_same_two_turns_bind_nobody_when_two_faces_are_in_view`): the crowd
branch is `binder.decide`'s and C.2 did not touch it.

### Test command and result

```
$ pgrep -a pytest          # empty
$ uv run pytest -q -p no:warnings \
    tests/rules/test_turn_scoped_binding.py tests/rules/test_speaker_binding_key.py \
    tests/rules/test_speaker_binding_seq_floor.py tests/rules/test_speaker_binder.py \
    tests/rules/test_mind_intentions.py tests/rules/test_enrolment_wake_fixes.py \
    tests/rules/test_run_engine.py tests/rules/test_diarization_silence.py \
    tests/rules/test_speaker_tag_and_backoff.py tests/rules/test_store_acl.py \
    tests/contract/test_console_api.py tests/contract/test_body_protocol_v1.py \
    tests/contract/test_voice_protocol_v1.py tests/contract/test_store.py \
    tests/test_turn_marks.py tests/golden/test_run_state_machine.py \
    tests/golden/test_store_session.py
556 passed          (exit 0)
$ uv run python -c "import brain.app"    # clean
```

The new file is `tests/rules/test_turn_scoped_binding.py` (22). No `--live`
gate was run, `make test` was not run, and the whole `tests/` tree was not run.

**One of those 556 hung before it failed, and it is worth recording as the same
class of defect the earlier agent reverted for.**
`tests/contract/test_body_protocol_v1.py::test_chat_bind_persists_and_answers_speaker_relabel`
does `ws.receive_json()` for the `speaker_relabel` a vote provokes. With the
turn added to the key and **no turn in that harness's store**, `bind_speaker`
correctly refused, broadcast nothing, and the test **blocked forever** rather
than failing — 8½ minutes of futex wait on 5 s of CPU. A `chat.bind` vote is
about an utterance, so the fixture now seats one. **It is not a live failure
mode** — Part C already refused a vote it could not resolve an epoch for, and
every turn row that carries an epoch carries a `turn_seq` — but a test that
hangs instead of failing is a test that can be waited out and lost, and the
lookup was tightened at the same time: when the vote names an epoch, the turn
it is bound to must be a turn **on that epoch**, not merely the newest one
wearing the tag.

### Nothing is live

The brain was **not restarted** (PID 3465573 and `perception.service` 3465359
untouched), nothing was committed or pushed, no `systemctl`, and the live store
was opened **read-only** (`file:...?mode=ro`) for every count in this section.
**The two rows Ryan cleared by hand were not touched**; migration 0014 is a
no-op against them today because their `name` is already NULL, which was
confirmed on a `VACUUM INTO` copy and not on the live file.

## The landing (2026-09-13T06:00:35Z)

**Appended after the fact: the section above says "the brain was not restarted",
which was true of the tree at `6453cb6` and stopped being true six minutes
later.** The restart is the thing that makes the landing a result rather than a
commit, so it belongs in the file and not only in a message.

    06:00:35Z  brain restarted by its unit on 6453cb6, clean tree, no writers
               PID 3465573 -> 3559007, active, clean start
               migration 0014 applied -> schema 14 (turn_scoped_binding_key)
    06:01:xxZ  room_now: camera_ok true, n_present 1, names ["Ryan"]

**The two standing rows after it, which is what 0014 was for:**

    speaker_1           name NULL  face_id 450ed9  bound_by face  seq_floor 3514
    dfa06817:speaker_1  name NULL  face_id 450ed9  bound_by face  seq_floor 3632

**Cleared, not deleted** — `face_id`, `confidence`, `bound_by`, `seq_floor` and
the timestamps all survive, so the first live composite binding remains readable
as evidence while resolving to nobody. **0014 was already a no-op against the
live store**, because the same two names were cleared by hand at **05:24:17Z**,
when the row was still reachable and a second person was in the room.

**And the off-by-one the new key removes is visible in those very rows:**
`dfa06817:speaker_1` carries `seq_floor 3632` against a bound turn of **3633**,
because `bind_speaker` called `_next_turn_seq` and consumed a sequence the vote
never used. `_drive` now mints the sequence **before** the bind and
`_persist_user_turn` reuses it, so the key, the floor, `turns.turn_seq` and the
`user_message` frame are **one integer**.

**Still owed and deliberately not asked for:** the first three-field key,
`<epoch>:<turn_seq>:<speaker_N>`, from Ryan's next voice turn with one face in
view. **It is read from the rows when it comes.**

## The night's three live tests (2026-09-13T06:25Z–08:02Z)

### 1. The three-field binding key — PASSES

Nineteen rows, **one per turn**, nothing inheritable:

    19935c07:3645:speaker_1  Ryan  face_id 450ed9  face  seq_floor 3645
    ... twelve more on that epoch ...
    273750e3:3696:speaker_1  Ryan  face_id 7e02e9  face  seq_floor 3696

`turns` carries the tag, the epoch and `turn_seq`; the render reads
`names: ["Ryan"]`; **key, floor and `turn_seq` are one integer on every row.**

**But the `face_id` drifted mid-session, 450ed9 to 7e02e9:**

    faces.json        label "Ryan"   pid 7e02e9      <- the gallery matched him
    entities          id:Ryan        face_person_id 450ed9
                      anon:450ed9    merged_into id:Ryan
                      anon:7e02e9    NO label, NO merged_into   <- an orphan
    face_prototypes   anon:450ed9 12      anon:7e02e9 12        <- a SECOND bank

**The correction this forces: it is the GALLERY that is durable, not the pid.**
Part C merged the two rows that existed and **nothing keeps a merge merged** —
every re-mint makes a new orphan with its own bank, and `id:Ryan.face_person_id`
still points at the old one.

### 2. The person sequences — both captured, both replay

    34-c3-one-person          370 frames, 87 MB, n_present 1 throughout
      manifest f7d7b2afef23ce386d1b217388798b53d016e8abe39aaf8f7ec39eb10e84ffa0
      replay: 370 re-hashed, ALL MATCH; pass 4, fail 0, not-exercised 1,
              cannot-assert 6
    34-c3-enter-dwell-leave   682 frames, 140 MB, the arc: 0 on 51 ticks, 1 on 25,
                              2 on 8
      manifest 99b24e0cfc6db28285bfb5f182b66bf7c4d390d79a868130e9482dbb6c7f6c8c
      replay: 682 re-hashed, ALL MATCH
        [PASS] R1 people do not ramp        [PASS] R2 admission held 3.0 s
        [FAIL] R3 n_present == roster       [PASS] R4 one dwell wake at 20 s
        [PASS] R5 forget after absence, NO viewpoint condition

Both under `~/bench-archive/31/`, per-frame sha256 on every manifest row, and a
note saying the head **moves** during each because the Pi is tracking from the
brain's feed. **These are the first recorded sequences on this box containing a
face** — results 31 recorded that `31-c3-one-person` holds none.

**R5 passes only on the arc**: the seated sequence cannot exercise a departure.

**R3 FAILS ON ONE TICK IN 999, and it is reproducible on demand:**

    i 157, t = 19.626 s
      published   named 0, unknowns 1, n_present 1
      roster says named 0, unknowns 2, in view 2

**`brain/turn/gates.py:481` reads `room_now.n_present`** — that is the number the
floor gate uses to decide whether the robot is alone — and for one tick it
under-counted the roster by one person, **a third of a second before the 20 s
dwell threshold and at the instant the second face appeared.**

**`arrival:<name>` is not-exercised on both**: a replay's gallery is empty
(`queried: false`, the store socket is absent by design on a replay). **A replay
cannot test the arrival wake as recorded; the fixture must seed a gallery.**

### 3. The arrival wake — IT CAN NEVER FIRE

The enter **did** carry his identity:

    41274  07:36:59.109Z  person.identity_resolved  id:Ryan  Ryan  was_key anon:7e02e9
    41275  07:36:59.109Z  person.enter              id:Ryan  Ryan

So `_maybe_arrival_wake` **was** called (`people.py:332-333`). It returned
without appending, and the reason is an ordering inside one tick:

    people.py:240-249   for every track this tick:
                          if track.status == STATUS_KNOWN and track.label:
                              self.identity_last_seen[track.label] = now   <- STAMPED
    people.py:257-258   then, same update():  self._maybe_enter(...)
    people.py:369-371     last = self.identity_last_seen.get(entity.identity)
                          if last is not None and (now - last) < REGREET_AFTER_SECONDS:
                              return                                       <- SUPPRESSED

**`now - last == 0`, against `REGREET_AFTER_SECONDS = 300` (`people.py:93`). On
the very tick a person becomes known, the code concludes it saw them zero seconds
ago.** No absence can satisfy it — Ryan's twenty-four minutes were never going to
be enough, and neither would twenty-four hours.

**Its own docstring says why nobody caught it** (`people.py:361-368`): *"Never
fires on this slice — the gallery is empty … It is implemented because Phase 7's
enrolment tool fills the gallery and the rule must already be the rule when it
does."* **It was written knowing it could not be exercised, and tonight is the
first time the gallery has ever had anyone in it.**

**Withdrawn:** my 07:42 line, *"no arrival wake because the tracker gives the
gallery a stranger."* The tracker resolved him and the enter carried his name.
The churn is real and is a **separate** defect; **this ordering is what blocked
the greeting, and it would have blocked it on a perfectly stable tracker.**

### The eleven phantoms

Minted in a room Ryan had left, 07:17Z–07:37Z, **every one anonymous, zero
wakes, one resolution.** Lifetimes:

    68a480 42.237  9381ff 42.348  964c23 42.108  b02d69 42.122
    f11e21 42.120  268d3e 42.240  499b03 42.125  7182c2 42.116
    a60d39 79.994  cda8c2 58.724  ebcba3 150.853        (id:Ryan 122.116)

**Eight within 0.24 s of each other — a fixed lifetime, not a person walking
through.** `PERSON_TTL_S` 30 plus `PERSON_LEAVE_HOLD_S` 12.0 (`people.py:76`) to
the tenth: **detected, never re-detected, forty-two seconds to die.**

**Image bearings, `entities.yaw`, frame `head_camera`** — `room.py:784` computes
`bearing_rad((x1+x2)/2, frame_w)`, **the box centre in the image**:

    a60d39 21.4 deg   68a480 26.4   268d3e 29.6   7182c2 30.0   9381ff 32.9
    499b03 35.0       f11e21 36.0   b02d69 39.2   964c23 40.3   ebcba3 44.9
    cda8c2 45.7

**All positive, 21–46 degrees, mean about 34.**

**Two readings, and the record carries both.** *Camera-fixed*: the head was
moving throughout, so a cluster in the **image** suggests the camera — but an
artefact fixed in pixels would repeat **within a degree**, not spread over 24.
*Room-fixed*: the explore buckets are **240 degrees in twelve steps, 20 degrees
wide**, which is the spread; the one-to-three-minute cadence is the glance
returning to one bucket and the 42 s lifetime is the glance moving on. **The
second explains the cluster, the spread, the cadence and the lifetime together.**

**Ryan, asked what sits in that direction, 2026-09-13, in order:** *"no, there
isn't."* Then, a minute later: *"possibly actually, there are two small pieces of
art that have a face on the wall."* **The second restores the room-fixed
reading**, and makes `cda8c2`'s bank of ten a consistent face across one longer
glance.

**Nothing is proved until a crop shows the art.** **The arbiter is head pose,
which is Phase 5's gaze frame** — with no head pose and no retained frames, the
cause is not knowable tonight, and the brief says both rather than pretending.

### Three floors, and they do not agree

    the anon ledger   MINT_FRAMES 8 hits within MINT_WINDOW_S 5.0   persons.py:99-100
    the tracker       PERSON_ENTER_STABLE_S 3.0                     people.py:69
    banking           (none)

**That mismatch is why no dwell wake fired** and why the phantoms still reached
`entities`: a one-tick ghost never becomes an anon person, never gets a live
token, and cannot mint `unknown:<pid>:dwell` — **but three seconds admits it to
the room model.** The number to align to **already exists**.

**And banking is the loose one:** `anon:cda8c2` holds **ten prototypes** and
lived 58.7 s. **A bank is what the gallery matches against, so every phantom bank
is a chance to match a real person to a ghost.**

### The table tonight

    face_prototypes   16 distinct banks, 102 prototypes
    entities          352 anon: rows
    the banks         450ed9 12, 7e02e9 12, 831a8e 11, cda8c2 10, bc079e 9,
                      20658d 8, ...

**Ryan is two of those sixteen.** The cleanup is task 35's, **archive-first**.

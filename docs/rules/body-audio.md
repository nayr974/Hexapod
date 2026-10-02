# The body's audio: extracted rules, constants and plumbing

Source: `/home/ryan/Repos/RRRobot` at `487a4db` (2026-09-06, branch `hexapod/tts-driven`; the
tree has one unstaged file, `robot/pyproject.toml`, whose only diff is a version bump
`0.2.556` → `0.2.566` — section 1.2), read **2026-09-15** (`date -u` on gx10-1:
`2026-09-15T03:49Z`). The audio side is `robot/src/rrrobot/`: `audio/io.py` (the ALSA/PortAudio
streams), `audio/head_wobbler.py`, `audio/filler_sounds.py`, `audio_subprocess.py` (4,610 lines,
the process that owns both devices), `audio_bridge.py` (the main-process seam),
`audio_ipc.py` (the frames), `voice/cortex_client.py` (both WebSockets), `voice/vad.py`,
`audio_coordinator.py` and `brain_bridge.py` (the `mute` / `beeps` / `rest` frames and
`chat.abort`), `config.py`, plus two files outside the wheel: `robot/tools/patch_asoundrc.py`
and `robot/tools/spike_alsa_aec.py`. Paths are relative to that repo unless marked `docs/`
(this repo). Line numbers are from the files as read.

**Every line number below was checked by a script**, not by eye, in two passes.

*Pass 1* — 267 hand-written (file, line-range, anchor-string) assertions run against **both**
the checkout **and** the unzipped wheel. The first run **failed 9 of them**: off by one
throughout `audio_bridge.py`'s `mp.Value` block (`154`/`160`/`165`/`171`/`178`/`185`, drafted as
`155`…`186`), off by one at `audio_coordinator.py:1653`, off by one at
`tools/patch_asoundrc.py:54-55`, and one citation that had silently matched a *different* copy
of the same sentence 2,600 lines away. All nine are corrected here. Final line:
`260 src cites; wheel bad=0 checkout bad=0; 7 other cites bad=0`.

*Pass 2* — a second script re-reads **this finished document**, extracts every `file:line`
citation in it, bounds-checks each against the installed wheel, and, wherever a citation
directly follows a quoted string, asserts that a distinctive fragment of that quote is inside
the cited range. That pass caught **8 misquotes** (a dropped `)`, single quotes where the
source has double, a dropped "of the mic", and one log line I had quoted as "the STT stream
closed" where the code says `"scribe stream closed — reconnecting"`). All are corrected. Final
line: `330 citations bounds-checked, 0 out of bounds / 44 attributed quotes checked, 0 not
found in their cited range`.

Both scripts are under
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/`
(`verify.py`, `verify2.py`). The one citation outside this document's own files —
`motion/manager.py:980-984` in 19.4, taken from `docs/rules/body-motion.md` — was read
directly and is right (`cb(time.time())` is at `manager.py:982`).

## 1.1 The checkout is the installed app, byte for byte — re-verified today

Task 38 verified its own files on 2026-09-14 and said the fact has a short shelf life. It was
re-verified for **these** files on **2026-09-15**, not inherited. Every file cited below was
unzipped from `body/env/wheels/rrrobot-0.2.566-py3-none-any.whl` — the wheel the Pi has
installed — into a scratch dir and `diff`ed against the checkout. **All 35 are identical:**

`audio/io.py`, `audio/filler_sounds.py`, `audio/head_wobbler.py`, `audio/__init__.py`,
`voice/cortex_client.py`, `voice/vad.py`, `voice/prefix_pad.py`, `voice/turn_detector.py`,
`voice/turn_route.py`, `voice/transcript.py`, `voice/volume_gate.py`, `voice/commit_gate.py`,
`voice/tts_instructions.py`, `voice/doa_face_match.py`, `voice/clause_chunking.py`,
`voice/__init__.py`, `ambient_ring.py`, `audio_ambient.py`, `audio_bridge.py`,
`audio_coordinator.py`, `audio_ipc.py`, `audio_segments.py`, `audio_subprocess.py`,
`speech_router.py`, `main.py`, `config.py`, `binder/asd_binder.py`, `binder/aggregator.py`,
`binder/signal.py`, `binder/mouth_motion.py`, `binder/rings.py`, `binder/mouth_roi.py`,
`clock.py`, `eyes.py`, `ipc.py`.

`tools/patch_asoundrc.py` and `tools/spike_alsa_aec.py` are **not in the wheel at all** —
they are deploy-time and bench tools. Section 19.4 is where that matters.

Nothing was read over ssh. **No audio device was opened anywhere.** The robot was not touched.

## 1.2 Conventions

Port note vocabulary: **carry** (verbatim), **re-derive** (keep the rule, re-measure or
re-implement the value), **drop** (not carried). "reason not recorded" means neither the
comment nor the commit body gives a reason for the specific value. Git history starts
`8cd60b7 Initial commit` 2026-06-09.

Sections 2–18 are **rules**: a value and the reason it has that value. **Section 19 is
plumbing**: a call written in a particular form for no recorded reason, with a consequence if
you write it the obvious way. Read 19 before writing a line of Part D — that split, and this
document's five-column plumbing table, exist because task 38's extraction had nowhere to put
`appsink.emit("pull-sample")` and the camera then produced zero frames (results 38 C.3
window 1).

Where a comment and the code disagree, **section 17** lists every one I found, with which one
runs. Where I am inferring rather than knowing, the cell says so and **19.7** gathers every
inference in one place.

**Overlap with `docs/rules/voice-gateway.md`.** That file (read 2026-09-05 from a Windows
checkout at `main`) already covers the gateway side and some of the Pi side — its sections 4,
6, 8, 9 and 12. It is **not** superseded, but **its `robot/` line numbers are stale at
`487a4db`**: section 8's `io.py:295-303, 423-433, 441-448, 266-269, 375-382, 303/451-458` are
each 1–7 lines off from the file the Pi runs (correct values in section 4 below). Where both
files carry a row, **this one has the verified line number** and `voice-gateway.md` has the
gateway half.

---

## 2. The devices: what is opened, with what, and at what rate

Owner `audio/io.py`. Both streams are `sounddevice` (PortAudio → ALSA) opened **inside the
audio subprocess**, not through the SDK. `sounddevice` is imported only in `run()`'s local
import block (`audio_subprocess.py:1388-1389`), so importing `audio_subprocess` does not touch
PortAudio — which is why every test in section 18 can run headless.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Mic device | ALSA alias `reachymini_audio_src` | `audio/io.py:45` | "Default ALSA device names from the Reachy Mini's `.asoundrc`. Override via constructor args if a future hardware revision uses different aliases." (`io.py:42-44`) | **re-derive**: the alias is written by the SDK (section 19.4). Name it in config, do not hard-code |
| Speaker device | ALSA alias `reachymini_audio_sink` | `audio/io.py:46` | same | same |
| Sample rate, everywhere | `16000` Hz, "no resampling at any seam" | `audio_subprocess.py:127`; passed to `MicStream` (`1452`), `SpeakerStream` (`1455`), `CortexSttClient` (`1524`), `CortexWebSocketTTSClient` (`1545`) | `SAMPLE_RATE = 16000 # robot's native rate, no resampling at any seam` (`audio_subprocess.py:127`) | **carry the principle, re-derive the number.** It is not true today — the gateway sends 24 kHz and `_StreamResampler` converts (section 7). The plan's "receive the final rate" makes it true |
| PortAudio blocksize, both streams | `512` samples | `audio/io.py:52` | "512 samples at 16 kHz = 32 ms — matches the Silero VAD window so the mic consumer doesn't end up reassembling windows from oddly-sized chunks. The speaker uses the same value for symmetry." (`io.py:48-51`) | **carry**, and carry the reason: it is tied to `SILERO_WINDOW_SAMPLES = 512` (`voice/vad.py:29`) |
| Mic stream shape | `channels=2`, `dtype="int16"`, callback mode | `audio/io.py:122-129` | "firmware exposes 2 channels but they're duplicates of the same AEC-processed mic signal — see tools/spike_alsa_aec.py). We take ch0 and drop ch1 to keep downstream code mono." (`io.py:58-61`) | **carry**, with 19.1's warning about how ch0 is taken |
| Speaker stream shape | `channels=1`, `dtype="float32"`, callback mode | `audio/io.py:314-321` | none at the call; the class contract is "`pcm` is float32 mono samples in [-1, 1]. The caller is responsible for the int16 → float32 conversion" (`io.py:349-351`) | **carry.** Note the asymmetry: mic is int16, speaker is float32; the conversion `pcm.astype(np.float32) / 32768.0` happens in the drain loop (`audio_subprocess.py:888`) |
| Mic queue depth | `asyncio.Queue(maxsize=64)` = ~2.0 s at 32 ms | `audio_subprocess.py:1397` | reason not recorded; the overflow behaviour is "Backpressure: mic consumer (VAD) hasn't drained fast enough. Single dropped chunk is acceptable — VAD's hysteresis tolerates one missed 32 ms window." (`io.py:219-221`) | **carry the shape**; the depth is a Pi CM4 budget |
| Mic start is **deferred**; speaker starts at once | `SpeakerStream.start()` in `run()` (`1458`); `MicStream.start()` only from `_start_mic_and_signal_ready` | `audio_subprocess.py:1433-1459`, `1578-1581` | "the greeting beep plays right after subprocess ready, before the EOU detector finishes loading… the cold EOU load takes ~12 s of GIL-bound onnxruntime graph optimisation, and previously caused ~12 PortAudio input-overflow events as the callback got starved" (`1436-1448`) | **re-derive.** The EOU detector is gone under cortex (section 6), so the *reason* is gone; the *ordering* (speaker before mic) is still right because the greeting is the first sound |
| Mic software gain | `MIC_GAIN` default `1.0`, saturating multiply, applied at the single consumer | `config.py:251`; `audio_subprocess.py:3128-3131` | "This is the only working mic-level control on this robot: the USB audio card's ALSA mixer controls are decorative and the daemon's PipeWire-based volume UI acts on an empty audio graph. >1 boosts a quiet mic, <1 attenuates; keep it modest (~1.5-3) since large values just clip." (`config.py:241-250`) | **carry the SOFTWARE GAIN; the finding quoted beside it is WRONG — see section 21.2.** The card's `numid=10 'Headset Capture Volume'` is not decorative: moving it 0 → 60 moved the measured peak on Ryan's voice by 59.9 dB (results 40, 2026-09-16). This quote is why nothing in `brain/`, `body/` or `perception/` ever read that control, and why a robot went half-deaf for seven hours with every other instrument reading healthy |
| Per-callback diagnostics the mic keeps | `input_overflow` count (logged at **INFO**), other-status count, inter-callback gap histogram (<40 / 40-80 / 80-160 / 160-320 / >320 ms), max gap, and **ADC capture age** from `time_info` | `io.py:159-164`, `186-199`, `173-180` | overflow: "those samples are GONE at the ALSA layer, not just queued elsewhere… Log each overflow at INFO so they're visible in production without grep — these are the smoking gun for hardware-level audio loss" (`io.py:153-163`). ADC age: "This sits BEFORE our queue and consumer, so it is invisible to `chunks_emitted` and the callback-gap histogram — yet it shifts the entire VAD / transcript timeline" (`io.py:110-116`) | **carry all of it, and put it on the status frame.** This is the one place in the old audio path where a silent device-level loss is made visible, and it is the model for what the motion side did **not** have (`body-motion.md` 19.4, `set_target`) |

## 3. The ALSA layer under PortAudio — patched out of band

This is not in the wheel. It is applied to the robot's filesystem by a deploy script and it is
the reason the PortAudio numbers above behave as they do.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Playback dmix slave | `period_size 1024` / `buffer_size 4096` = **64 ms / 256 ms** at 16 kHz | `robot/tools/patch_asoundrc.py:54-55`; applied by `robot/apply_asoundrc_patch.bat` | "An earlier revision of this script tightened the playback dmix slave to 10 ms / 40 ms… but a 40 ms / 4-period device buffer is too shallow: a single missed period deadline plays silence and produces the audible mid-word TTS micro-skips… This script now ENLARGES the playback dmix slave to 64 ms / 256 ms… Cost: ~+200 ms output latency (speech onset a touch later; no more mid-word skips)." (`patch_asoundrc.py:4-20`) | **carry the values as the starting point and re-measure.** They are a direct latency-vs-glitch trade the plan can re-take |
| Capture `dsnoop` slave | already `1024/4096`; unpatched | `patch_asoundrc.py:12-20` ("This matches the capture-side `dsnoop` slave, which was already at 1024/4096") | quoted | note only |
| Where the file is | first of `/etc/asound.conf`, `/etc/asound.conf.d/*.conf`, `~/.asoundrc` containing a `dmix` block; `.bak` on first apply, idempotent | `patch_asoundrc.py:28-36` | quoted | **carry the search order** if the hexapod keeps this speaker |
| Who else writes that file | **the SDK**: `reachy_mini.media.audio_utils.write_asoundrc_to_home` | `patch_asoundrc.py:4-10` | "The Reachy Mini SDK writes a default `~/.asoundrc`… that uses small dmix periods." | **this is a plumbing hazard, not a rule** — 19.4 |
| The cited rationale document | `docs/build-notes/tts-gap-diagnosis-2026-07-11.md` §2 | referenced at `patch_asoundrc.py:9-10` and `16-18` | — | **the file does not exist in the checkout** (`robot/docs/` has 18 files and no `build-notes/`). The docstring above is the only surviving statement of the reason |

## 4. The speaker: buffer, prefill cushion, underruns, clear

Owner `audio/io.py` `SpeakerStream`. `voice-gateway.md` section 8 has these rows; the line
numbers there are stale and are corrected here.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| High-water cap | `max_buffered_samples = sample_rate * 3` = **3.0 s** | `io.py:267-270` | "History: 500 ms → 1.0 s (to ride out drain-loop stalls), now 1.0 s → 3.0 s to absorb the other underrun source — TTS WS *delivery* stalls mid-reply: run logs show the TTS WebSocket going 1.7–2.6 s between audio chunks, which a 1.0 s buffer cannot cover. 3.0 s spans the observed worst case… This does NOT add reply latency: the first chunk still plays as soon as it is written; the cap only sets how far AHEAD the drain loop may run before backpressure. Cost is ~192 KB of RAM." (`io.py:249-260`) | **re-derive.** The 1.7–2.6 s delivery stall is a property of the Pi→cortex LAN hop and the Fish streaming decoder, both of which the plan changes. Carry the *shape* (a cap that only bounds lead) |
| Prefill cushion | `TTS_SPEAKER_PREFILL_MS` default **`80.0`** ms, ON | `config.py:204`; consumed `audio_subprocess.py:1454-1457`; implemented `io.py:302` | "holds silent until this many ms are buffered before draining, so the buffer floats with a lead instead of riding the floor"; the value: "VALIDATED LIVE 2026-06-26: 80ms cleanly removed the skips. Flipped ON by default 2026-07-07 — the Fish s2-pro streaming-PCM path reintroduced the micro-stutters, and the ~80ms of added first-audio latency is worth a clean stream." (`config.py:194-203`) | **re-derive**: it is a jitter budget for a hop the plan removes. Carry the mechanism |
| Priming gate | while `_priming`, the callback writes silence until `pending >= prefill_samples`, then drains; held silence is **not** an underrun | `io.py:422-432` | "Holding silence here is by-design (building the lead), NOT an underrun — so it isn't counted." (`io.py:423-425`) | **carry** |
| Re-prime after sustained idle | `_reprime_after_cbs = max(1, int(sample_rate * 0.4 / blocksize))` — 0.4 s of **fully-silent callbacks**, ~12 at 512/16 k | `io.py:305`, `453-461` | "Re-armed per utterance after a SUSTAINED idle (counted in fully-silent callbacks), NOT per segment — a naive per-segment prefill was the Phase-3 boundary-gap bug." (`io.py:295-301`) | **carry, including the counter's unit.** "0.4 s" counted in callbacks, not wall clock, is the whole point |
| Re-prime on `clear()` | barge-in re-arms priming and zeroes `_silent_cbs` | `io.py:374-386` | "Re-cushion the next utterance after a barge-in / interrupt." (`io.py:380`) | **carry** |
| Underrun definition | counted only when `0 < written < frames`; `written == 0` is not counted | `io.py:445-452` | "A fully-empty buffer (`written == 0`) is silence-by-design (pre-first-write, post-interrupt, or end-of-utterance tail)… The previous count was misleading — most of it was just TTFB-delay silence at the start of each utterance." (`io.py:412-418`) | **carry.** A counter whose definition was wrong once is worth carrying with its definition attached |
| Backpressure | `write()` awaits an `asyncio.Event` above the high-water mark; the callback, `clear()` and `stop()` all wake it | `io.py:346-372`, `393-402`, `465-468` | "the device's natural rate-of-consumption provides the real-time pacing for free" (`io.py:234-238`) | **carry.** This replaces the old explicit throttle (`_SOURCE_LEAD_S`, section 17) |
| Underrun counter reset | zeroed per utterance at `_StreamingSpeakSession.start()` | `audio_subprocess.py:616-617` | "so the ws-speak summary at end-of-session reports just this utterance's underruns (not cumulative since subprocess boot)" (`610-615`) | **carry** |
| Fixed downstream latency added to the lag estimate | `_SPEAKER_PIPELINE_LATENCY_S = 0.050` s ("PortAudio's blocksize (32 ms) + ALSA hardware ring + driver kernel space ≈ 50 ms") | `audio_subprocess.py:237`, `4481-4497` | quoted at `233-236` | **re-derive**, and note it is inconsistent with section 3: a 256 ms dmix buffer is not 50 ms. See section 17 |

## 5. Playback position — what exists today, and what Part D.3 needs

Part D.3 asks for the played position "derived from the device's own position, not the 17
chars per second estimate". **The old app has neither.** What it has is a third thing, and the
distinction matters enough for its own section.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| The only position signal that exists | `played = max(0, pushed_samples − speaker.buffered_samples)` | `audio_subprocess.py:688-699` (`_played_chars`), `944-947` (`_maybe_emit_progress`) | "Conservative estimate of how many characters of the reply have PLAYED out the speaker" (`688-693`) | **this is an app-buffer depth, not a device position.** `buffered_samples` (`io.py:388-391`) is the length of the app-side deque only. Samples already copied into `outdata` are counted as *played* while they still sit in PortAudio's ring and the 256 ms dmix buffer |
| Therefore `played` runs **ahead** of the sound by the whole hardware depth | `_SPEAKER_PIPELINE_LATENCY_S = 0.050` s is the code's own estimate of that gap and it is applied **only** to `_audio_lag_seconds` — never to `_played_chars` or `_maybe_emit_progress` | `audio_subprocess.py:237`, `4496`; the omission at `688-699` and `944-947` | reason not recorded | **this is the bug Part D.3 must not inherit.** The `playback` frame's "samples played" must be a device position or an app position minus a *measured* device depth, and the two consumers must not disagree about which |
| What the device actually offers | `sounddevice`'s `OutputStream` exposes `.time` and the callback's `time_info.outputBufferDacTime`; the mic side already uses `time_info.inputBufferAdcTime` for exactly this purpose | mic precedent `io.py:173-180`; the speaker callback signature `io.py:404` takes `time_info` and **ignores it** | the mic's reason: "This delay precedes our queue, so it shifts the whole VAD timeline invisibly to other counters" (`io.py:170-172`) | **new: do on the speaker what `io.py:110-116` already argues for on the mic.** The symmetric fact is already written down, one class up the same file, and was never applied |
| The 17-chars-per-second bound | `_TTS_PROGRESS_CHARS_PER_SEC = 17.0` | `audio_subprocess.py:148` | "The estimate is the smaller of two bounds: (a) proportional — played/pushed samples × chars sent, and (b) rate — played seconds × `_TTS_PROGRESS_CHARS_PER_SEC`. (b) survives the case where text was sent to the WS well ahead of its audio (proportional would over-claim); it's set a little above a natural English pace so it only binds when text genuinely raced ahead." (`138-146`) | **drop the constant, keep the guard it implements.** With a real position the proportional bound stops over-claiming, so the rate bound has nothing left to do — but if the new app streams text ahead of audio at all, something must still cap the claim |
| Clause trimming | `_played_clause_prefix(text, frac)`: cut at the fraction, trim back to the last of `.!?,;:—–`, then to the last whole word, then to empty | `audio_subprocess.py:149`, `152-175` | "so a half-spoken clause is never claimed as heard. Falls back to the last whole word (never a partial word)… Pure + deterministic for tests" (`155-159`); and "Conservative by construction — it never over-claims, so the brain may repeat a little but never skips something the user actually missed" (`930-934`) | **carry the function verbatim**, including its purity. It is the one piece of this path with a real test (section 18) |
| Emit cadence | `_TTS_PROGRESS_INTERVAL_S = 0.25` s, and only when the trimmed text **changed** | `audio_subprocess.py:147`, `938-940`, `949-954` | reason not recorded for 0.25; the change-guard is at `949` | **re-derive** as "one frame per clause boundary and on cancel" (contract 3.8) — which is a different rule: today it is a 4 Hz poll that happens to land on clause boundaries because of the trim |

## 6. The firmware AEC, and the 1.5 s self-mute window that **does not run**

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| The AEC finding | the firmware's AEC runs **at the ALSA layer**, so bypassing the SDK's GStreamer loses nothing; both mic channels carry the same AEC-processed signal | `audio/io.py:11-16`; probe `robot/tools/spike_alsa_aec.py` | "Phase 3 spike (`tools/spike_alsa_aec.py`) confirmed that the firmware's AEC runs at the ALSA layer, so we lose nothing by bypassing GStreamer"; and "lore from the old code was wrong — both mic channels carry the same AEC-processed signal, so we just take ch0 and treat the mic as mono." (`io.py:11-16`) | **carry the finding.** REWRITE-PLAN 6.6 says "the firmware AEC finding stands" and this is it |
| How it was measured | absolute echo-to-baseline ratio, not a channel comparison: 3 s of silence vs 3 s with a 1 kHz tone playing; broadband EBR `20·log10(rms_active/rms_silent)` and in-band EBR at the tone | `spike_alsa_aec.py:25-35` | "Earlier (v1) version of this spike compared ch0 vs ch1 of the mic under the assumption — copied from old comments in `audio_coordinator.py` — that ch1 was a clean playback reference… Both the spike's direct-ALSA path AND the SDK's GStreamer path produce IDENTICAL ch0 and ch1 content, so that comparison was meaningless. The original comment was wrong." (`spike_alsa_aec.py:3-10`) | **carry the method.** If the hexapod's array differs, this is the probe to re-run — and note it requires the app **and** the daemon stopped ("otherwise the device is exclusively held", `spike_alsa_aec.py:57-60`) |
| The thresholds the probe reads against | EBR < ~6 dB = AEC working, barge-in feasible; 6–15 dB = partial; > 15 dB = half-duplex mute is the only strategy | `spike_alsa_aec.py:37-45` | quoted | **carry the ladder.** **No measured EBR number for this robot is in the tree** — the script states the interpretation, not a result (19.7) |
| `_TTS_STARTUP_MUTE_S` | `1.5` s, held at streaming-session creation | `audio_subprocess.py:280` | "Covers the WS handshake (~300 ms) + TTS time-to-first-byte (~400 ms) plus slack so that a stray VAD trigger in the gap before the first audio chunk plays doesn't fire `EvtUserSpeechStarted` -> CmdInterrupt -> epoch bump and abort the just-created session before any text is spoken. AEC handles speaker bleed once audio starts flowing, so there's no further per-chunk extension — the mic stays hot during TTS so the user can barge in." (`271-279`) | **DO NOT CARRY. It does not run today.** See the row below |
| **The self-mute window is dead code on the live path** | `_extend_tts_mute(_TTS_STARTUP_MUTE_S)` sits behind `if not self._cortex_stt:` (`2198-2205`), and `self._cortex_stt = True` is **hard-set** (`1519`). `_tts_playback_until` is initialised to `0.0` (`1054`) and the only other writer is `_on_tts_chunk` (`4524`), which has **no caller** (section 17). So `mic_muted = now < self._tts_playback_until` (`3133`) is **always False** | `audio_subprocess.py:280`, `1054`, `1519`, `2198-2205`, `2205`, `3133`, `4524`; `_extend_tts_mute` itself `3026-3035` | "Under cortex STT the mic must stream continuously: cortex owns turn-detection (Silero VAD + endpointer) and a mute-window gaps the stream so turns never endpoint. The hardware/ALSA AEC already subtracts the robot's own voice, so the startup mute (legacy cloud-TTS echo-avoidance) is unnecessary — leave the mic hot." (`2198-2203`) | **The brief's Part D.1 asks for "the 1.5 s self-mute window at TTS start as a rule carried with its reason". The reason it exists is a cloud-TTS handshake gap; the reason it is OFF is that it breaks endpointing. Carrying it would re-break turn-end on the new duplex socket.** Record it as a *removed* rule with both reasons, and if the new app needs protection in the pre-first-chunk gap, get it from the epoch guard (section 9), not from a mic mute |
| What dies with it | the whole mute-lookback path: `mute_lookback = deque(maxlen=250)` (~8 s), `_LOOKBACK_SILENCE_RMS = 300.0`, `_POST_FLUSH_DRAIN_MIN_PACED_CHUNKS = 4`, `_AUDIO_CHUNK_DURATION_S` pacing, and `_flush_prefix_pad`'s padding leg (`VAD_PREFIX_PADDING_MS` `300`) | `audio_subprocess.py:3104-3111`, `319`, `339`, `328`, `3041-3067`, `3051-3053`; `config.py:73` | prefix pad under cortex: `prefix_pad.clear() # cortex gets continuous audio — no prefix padding needed` (`3052`) | **drop all of it.** ~250 lines of `_mic_consumer` are unreachable; lifting them would be lifting a design the current app deliberately turned off |
| Motor mutes | removed 2026-05-24 | `audio_subprocess.py:1051-1053`, `3208-3210` | "motor mutes were removed 2026-05-24 (see docs/reply-latency-review.md §11)" | **drop** |

## 7. The two sockets: STT, per-run TTS, and the `error` frame

Owner `voice/cortex_client.py`. **Two independent WebSockets to the same
`ws://<cortex>/v1/realtime`** — one long-lived STT socket, one **per TTS run**. Part D.2
collapses them into one duplex socket, which is what makes the `error` row below load-bearing.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Topology | "Two independent WebSockets (one per direction)"; STT opened once in `run()`, TTS session opened per `CmdSpeakBegin` and closed on `CmdSpeakEnd` | `cortex_client.py:12-22`; `audio_subprocess.py:1521-1525`, `1542-1547`, `1548`; per-run `audio_subprocess.py:2178-2205`, `619`, `628` | "STT socket — robot streams mic PCM16 up; cortex owns turn-detection (Silero VAD + endpointer)"; "TTS socket — robot sends ``{tts,text}`` clause frames" (`cortex_client.py:12-22`) | **drop the topology** (5.2 gives one duplex socket); **carry every consequence below**, because they were all written assuming the split |
| URL and auth | token on the `Authorization: Bearer` header **and** repeated as `?token=` | `cortex_client.py:71-78` | "Token rides the Authorization header; also appended as ?token= for parity with cortex's browser fallback." (`72-73`) | **carry**; never log it |
| `max_size=None` on both connects | STT `cortex_client.py:150-157`; TTS `515-540` | — | reason not recorded | **carry** — see 19.3 |
| Mic uplink frame | raw little-endian PCM16 bytes, one WS binary message per 512-sample chunk (~31.25/s) | `cortex_client.py:170` | — | **carry the wire form** |
| `commit` is ignored on the STT socket | `send_pcm(pcm, commit=False)`'s `commit` argument does nothing | `cortex_client.py:159-171` | "`commit` is intentionally ignored — cortex owns turn-detection; sending our own commit would make two endpointers race." (`160-161`) | **carry, and delete the parameter.** A no-op argument that two call sites pass `commit=True` to (`audio_subprocess.py:3539`, `4183`) is a reader-with-no-writer fault waiting to be re-enabled |
| STT downlink: binary is discarded | `if isinstance(raw, (bytes, bytearray)): continue # STT path is text-only down` | `cortex_client.py:242-243` | quoted | **this is the line Part D.2 deletes.** On one duplex socket the binary frames **are** the TTS PCM |
| `partial` | `Transcript(text, is_final=False)` | `cortex_client.py:247-248` | — | carry |
| `final` | carries `text`, `speaker`, `speaker_epoch`, `turn:[t0,t1]`, and the Pi adds `dur = t1 − t0` and `t_commit_pi = time.monotonic()` | `cortex_client.py:250-264` | "stamp the right edge of the turn window on THIS host's monotonic clock at receipt, and carry the diarizer turn:[t0,t1] → dur=t1-t0 (absolute t0/t1 ride a resetting accumulator; only the length is sound)" (`250-253`) | **carry**, including the reason the absolute stamps are untrustworthy |
| `turn_end`, `barge_in`, `audio.start`, `audio.end`, `audio.cancelled` on the STT socket | **silently dropped** | `cortex_client.py:265-267` | "not used on the STT socket"; and "Barge-in stays robot-conducted: the caller treats a `{partial}` arriving during playback as 'user started talking'." (`14-18`) | **drop the drop.** Part E gives barge-in to the gateway; `{barge_in}` becomes the thing the body obeys. `voice-gateway.md` section 4 cites this at `261-263`; at `487a4db` it is **`265-267`** |
| **`error` is fatal to the STT socket, and is not discriminated at all** | any `{"type":"error"}` → log at ERROR, put a `RuntimeError` in the inbox, **`return`** from the read loop (which then puts `_CLOSED` in its `finally`). No `code` field is read; there is no allow-list, no severity, no retryable/fatal split | `cortex_client.py:268-272`, `281-282`; consumed `audio_subprocess.py:3592-3602` | reason not recorded | **this is the single most important row in the file for Part D.2.** Today a TTS error lands on a *different* socket and cannot reach the STT session. On one duplex socket it will. The brief's "the `error` code discriminated so a TTS error does not drop the STT session" has **nothing to carry** — it must be built, and the closed vocabulary must come from the gateway side |
| `error` on the TTS socket | `logger.warning` then **`break`** — ends that run's audio, closes that socket only | `cortex_client.py:571-573` | reason not recorded | note the asymmetry: same frame type, two different severities, decided by which socket it arrived on. That is the discrimination, and it is structural rather than in the code |
| STT keepalive | every `KEEPALIVE_POLL_S`, if idle ≥ `KEEPALIVE_IDLE_TRIGGER_S`, send `KEEPALIVE_SILENCE_MS` of int16 zeros **raw**, not via `send_pcm` | `cortex_client.py:173-204`; constants `KEEPALIVE_IDLE_TRIGGER_S 10.0` / `KEEPALIVE_POLL_S 2.0` / `KEEPALIVE_SILENCE_MS 20` at `voice/transcript.py:18-20`, imported at `cortex_client.py:43-46` | "The robot streams NO mic audio up while it's speaking (the TTS-mute window), and CortexSttClient sets no app-level ping — so a quiet stretch leaves liveness to the websockets library's ~20s ping, which a busy event loop can starve. The socket then drops, reconnects, and cortex's diarizer renumbers speakers from speaker_0 with a fresh speaker_epoch (the conflation churn)." … "Silence is below cortex's Silero VAD threshold, so it can never fabricate a turn. Sent raw over the socket (NOT via send_pcm) so it skips the ASD envelope tap — keepalive silence must not seed zero-RMS hops into the speaker-binding envelope." (`174-184`) | **re-derive.** The stated trigger ("no mic audio while speaking") is section 6's dead mute window — the mic never goes idle today, so the keepalive should never fire. Keep the *anti-renumber* reason: an idle-close costs a `speaker_epoch` |
| STT reconnect | close, then `start()` in a loop; **2 s fixed** wait, only when `start()` **raises** | `audio_subprocess.py:4446-4475`, `4464-4468`, `4469-4475` | "Backoff: 2 s between attempts, capped indefinitely so a sustained outage doesn't restart-storm. Stop event short-circuits the wait." (`4455-4456`) | **re-derive, and see 19.3 — the comment describes a storm guard the code does not provide on the path that actually storms** |
| Chunks lost during reconnect | `send_pcm` raises `RuntimeError("CortexSttClient not started")` between close and start; caught and warned per chunk | `audio_subprocess.py:4449-4453`, `3499-3502` | "those chunks are lost, but the next speech burst after reconnect will transcribe normally" (`4451-4453`) | **carry the fail-soft, count the loss.** A per-chunk `logger.warning` at 31 Hz is not a counter |

## 8. The TTS run: clause frames, driven mode, end accounting, cancel

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Frame shape | `{"type":"tts","text":…,"flush":true}`, plus `"instructions"` when non-empty | `cortex_client.py:470-472` | "empty → omit → cortex uses the default voice" (`471`) | carry the omit-on-empty |
| Cut policy | sentence-only (`weak_boundaries=False`): break at `.!?` | `cortex_client.py:365-369` | "cortex synthesizes each {tts} frame independently, so a mid-phrase comma/clause cut becomes its own synthesis with its own prosody ramp — an audible seam. Breaking only at . ! ? keeps every seam on a natural pause." (`365-367`) | **carry the reason, re-derive the policy** against whatever the new gateway does with clause boundaries |
| Forced flush | first frame past `_FIRST_FRAME_GUARD_CHARS`, or buffer past `_PENDING_FLUSH_CHARS`; then fall back to rightmost weak boundary, then any word boundary, **never mid-word** | `cortex_client.py:370-387`; constants `voice/clause_chunking.py` | "don't stall first-audio behind a long opener… Fall back to the best natural pause available… never mid-word, which would seam mid-phrase" (`370-373`) | carry |
| Style flush at a sentence boundary | when `instructions` changes and the held buffer ends on `.!?`, flush the held sentence with the **old** instructions first | `cortex_client.py:350-364` | "That held sentence belongs to the OLD style… otherwise the dramatic opener gets voiced at the next sentence's baseline. Guarding on a terminating buffer means this only ever flushes a WHOLE sentence — never mid-word (the 'naming' → 'Naaaa…ming' regression)." (`350-357`) | carry if inline instructions survive (section 12) |
| Driven mode | `TTS_DRIVEN_BY_GATEWAY` (default **false**) sends **one** `{"type":"tts","driven":true}` for the whole reply and no text at all; `send_text` / `flush_sentence` become no-ops | `config.py:44`; `cortex_client.py:319-322`, `342-344`, `390-391`, `515-540`, `539` | "the gateway cuts and synthesizes the whole reply; this client sends ONE {tts,driven:true} and no text at all" (`319-321`); "Exactly one request for the WHOLE reply, and it must be counted… One {tts,driven} + one audio.end balances `_ends_seen >= _frames_sent` at the right moment" (`532-536`) | **carry — this is the mode the new app is.** The body sends no text; note that the counting invariant is what makes `send_end()` terminate |
| Driven mode forces the socket open early | `if self._session.driven: await self._session._ensure_open()` in `start()` | `audio_subprocess.py:629-633` | "Play-only: send_text/flush_sentence are no-ops, so nothing else would ever open the socket — and the one {tts,driven:true} has to reach the gateway near the head of the reply. (The gateway hands a late attach the text it missed, but not for free.)" (`630-632`) | **carry — and note it reaches into a private method**, 19.3 |
| End accounting | the stream ends when `_end_signaled` **and** `_ends_seen >= _frames_sent` | `cortex_client.py:403-427`, `561-568` | "cortex streams a clause per {tts}, each with its own audio.start/PCM/audio.end. End the stream only once send_end() has been called AND every sent clause's end is in; otherwise clauses 2+ get cut off." (`563-565`) | carry |
| End backstop | `_END_IDLE_GRACE_S = 3.0` s (per-clause mode), `_END_IDLE_GRACE_DRIVEN_S = 10.0` s (driven), polled at `grace/2` | `cortex_client.py:63`, `67`, `429-450` | "cortex has no end-of-input frame… If cortex ever drops an audio.end… that count never balances and `audio_chunks()` would block until the server idle-closes (~20s)." (`58-62`); "Driven mode… the backstop has to outlast a gap in RECEPTION (a TTS-engine stall mid-reply), not just a dropped end frame. 3 s is the v1 per-clause figure and is too tight for a whole-reply stream." (`64-67`) | **carry both, and the distinction.** Driven mode is what the new app runs, so 10 s is the live value |
| Cancel | `{"type":"tts_cancel"}` sent before close on the abort path | `cortex_client.py:452-459`; caller `audio_subprocess.py:788-822` | "Barge-in: tell the server to stop synthesizing the rest of the queued clauses before closing (cortex keeps generating + discarding the remainder otherwise)." (`805-807`) | carry |
| Inbound PCM | odd trailing byte dropped; `<i2` → float32 `/32768` → resample → `rint`/clip → int16 | `cortex_client.py:586-599`, `587` | reason not recorded for the odd-byte drop | carry; 19.3 |
| Resampler | phase-continuous linear, carries fractional read position and unconsumed tail across chunks | `cortex_client.py:81-112`; armed on `audio.start` from the frame's `sample_rate` (`557-560`) | "Good enough for speech 24k→16k; carries the fractional read position + unconsumed tail across chunks so there's no per-chunk boundary discontinuity." (`82-84`) | **drop** if the gateway sends the speaker's rate (plan 6.6); **carry the tail-carrying discipline** if any resample stage remains |
| Audio queue overflow | `logger.warning("cortex tts audio_q full; dropping chunk")` | `cortex_client.py:596-599` | — | **the queue is unbounded** (`asyncio.Queue()` at `307`), so this branch is unreachable. Section 17 |
| Per-sequence character cap | `MAX_TTS_CHARS = 3000` | `audio_subprocess.py:136` | "Raised from 500 to 3000 because legitimate brain paragraphs were getting truncated mid-sentence… originally sized against ElevenLabs Flash's ~5000-char/request limit, REMOVED 2026-06… cortex TTS has no such limit" (`129-135`) | **drop.** The limit it was sized against is gone and driven mode sends no text |

## 9. Session lifecycle, serialization and the interrupt epoch

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| One voice at a time | a new session's drain loop blocks on the predecessor's `_done_event`, `timeout=60.0` s, once per session instance | `audio_subprocess.py:836-847`, `2209-2216`, `573-582` | "when the gateway pushes a second reply before the first finishes playing, the new session's drain loop blocks on the previous session's `_done_event` so the speaker plays them back-to-back instead of overlapping" (`573-580`) | **carry** — results 30's "one voice at a time", implemented here |
| `is_active()` | `not aborted` **and** `not stop` **and** `get_epoch() == epoch`; deliberately does **not** check `_ended` | `audio_subprocess.py:584-600`, `596-600` | "end-of-utterance is a graceful flush, not an interrupt… If we treated `_ended` as 'stop immediately,' the read loop would discard audio chunks that arrive AFTER `send_end()` but BEFORE the server's final marker — which is exactly when cortex TTS delivers the audio for the buffered text." (`586-594`) | **carry, exactly.** Three conditions, and the one that is absent is the load-bearing one |
| The interrupt epoch | one integer; `_run_interrupt` bumps it and every live session's `is_active()` goes false | `audio_subprocess.py:2785`, `596-600` | "Idempotent: a second call right after the first just bumps the epoch again" (`2762-2763`) | **carry.** This is the mechanism that replaces the dead self-mute window for the pre-first-chunk gap |
| A barge-in clears the queue | `speaker.clear()`, all sessions aborted, their seq ids added to `_killed_seq_ids`, pending actions dropped | `audio_subprocess.py:2751-2830`, `794`, `2797-2798`, `2803-2811`, `2818-2822` | "Record currently-active streaming sequence ids so any subsequent CmdSpeakSequence still queued in the cmd_q for the same run is dropped instead of silently re-creating a session and resuming audio." (`2799-2802`) | **carry** — results 30 Part C ruled this; `_MAX_KILLED_SEQ_IDS = 64` caps the set (`343`) |
| End-of-reply drain wait | poll until `buffered_samples <= SAMPLE_RATE // 50` (20 ms) or **5.0 s**, at 20 ms | `audio_subprocess.py:743-750`, `746` | "Wait for speaker buffer to drain near-empty so audio plays out before we emit Finished" (`740-742`) | **carry the shape; re-derive the deadline against Part B's teardown budget** — a 5 s wait inside `end()` is 5 s the shell owes the daemon's 20 s stop |
| Trailing-action backstop | any action whose offset never quite arrived fires in order after the drain | `audio_subprocess.py:751-755` | "its offset never quite reached under the conservative estimate" (`751-752`) | carry |
| Action points fire off the **played** estimate | recorded as a running char offset at parse time; emitted from the drain loop once `_played_chars()` reaches it; a leading action (mark 0) fires immediately | `audio_subprocess.py:557-566`, `676-677`, `701-714`, `911` | "An [EMOTION:*]/[LOOK:*]/… tag must NOT stall the text stream: the old `_drain_for_action` blocked here until the preceding audio drained, which split the sentence into two independent syntheses — and the second synthesis's prosody ramp swallowed the attack of the first word after the tag (the 'part of the audio dropped' bug)." (`557-562`, 2026-07-07) | **carry the decoupling; re-key on the `playback` frame.** The `emotion` frame (Part C) replaces the tag, but "fire it where the audio is, not where the text is" survives |

## 10. The six barge-in gates and the echo check, as they run today

Owner `_should_allow_barge_in` (`audio_subprocess.py:2625-2688`). It returns
`(allow, reason, speech_run_s)` and the reason string is a **closed vocabulary of five
rejections plus `"ok"`**. Part E moves these to the gateway keyed on `playback`.

| # | gate | rejection tag | condition | source | reason (quoted, dated) | port note |
|---|---|---|---|---|---|---|
| 1 | Short partial must wait for a final | `short_partial_await_final` | `source == "partial"` and `n_words < _BARGE_IN_TRUST_WORDS (3)` | `2645-2646`; constant `310` | "The partial fast-path trusts Scribe's first non-empty partial blindly, so a phantom short word from faint TTS echo / noise ('Yes.') could clear a real reply. A transient hallucinated partial rarely survives to a final; a real short interrupt ('Stop!') still fires from its final ~300-400 ms later." (`2637-2644`) | **carry the rule.** On the gateway it becomes "a short partial is not a barge until the playback position says the robot has actually been speaking" |
| 2 | VAD speech-run floor | `speech_run_too_short` | `n_words < 3` **and** `speech_run < MIN_BARGE_IN_SPEECH_RUN_S (0.4 s)` | `2654-2658`; `config.py:296` | "Brief ambient noise (~300 ms) can't pass this; real user barge-in (typically >700 ms by the time Scribe commits a partial) passes through." (`config.py:285-292`). The word-count exemption: "During TTS playback the robot's own audio bleeds into the mic and VAD cannot measure a clean continuous run on the user's voice — it chops a multi-second barge-in utterance into sub-400 ms fragments, so the speech-run gate wrongly suppresses a real interruption. A 3+-word transcript is not something Scribe hallucinates from noise" (`300-310`) | **carry the exemption, which is the interesting half.** The gate is skipped for exactly the case it was failing |
| 3 | Echo of the current TTS | `echo_of_current_tts` | `_is_echo_of_current_tts(text)` | `2659-2660`, `2485-2508` | see the echo rows below | **Part E replaces this with a playback-position check and keeps the text check as a second vote** |
| 4 | Multi-person name gate (partial leg only) | `partial_multiperson_name_gate` | `source == "partial"` and `_is_multi_person()` and not `_has_wake_name(text)` | `2674-2675`, `1811-1816`, `1818-1822` | "with 2+ people present, a partial may clobber ONLY with the wake-name. Deliberate trade-off: a non-name barge by the ADDRESSED person degrades to final-latency (~1-2 s slower to cut the robot off) — don't yield the floor's audio to unlabeled speech; 'Reachy, stop' stays instant. Solo semantics unchanged" (`2667-2673`). Why partials only: "Partials carry no speaker label (diarization runs at finalize), so this path is inherently speaker-blind… The FINAL leg is never cooled or name-gated: finals ARE speaker-labelled and the coordinator routes them" (`2662-2666`) | **carry the rule and the reason. It is a text parse** (`has_wake_name`, a compiled regex) and section 16 records it as such — the new app must get "was this addressed to me" from the gateway, not from a regex on the Pi |
| 5 | Clobber cooldown (partial leg only) | `barge_cooldown` | interrupt within `BARGE_IN_COOLDOWN_S (2.5 s)` and not wake-name and `speech_run < BARGE_IN_COOLDOWN_OVERRIDE_RUN_S (1.2 s)` | `2680-2687`; `config.py:304-305` | "right after an interrupt fired, a further no-name partial must show a SUSTAINED voice run to clobber again — a long run (>= the override floor) or the wake-name passes immediately. `_last_barge_in_t` is stamped by `_run_interrupt` for every source." (`2676-2679`) | **carry.** The "every source" stamping (`2765-2769`) is what makes it work |
| 6 | (implicit) raw VAD never barges | — | `SPEECH_STARTED` alone does **not** interrupt | `3419-3427` | "VAD has false-positive failure modes (coughs, ambient noise, brief breaths) and would kill an in-flight reply for any 250 ms+ sound. Real barge-in is gated on Scribe producing a final transcript… Trade-off: barge-in latency is ~300–500 ms slower (Scribe's commit time) in exchange for ignoring non-vocalised sounds." (`3419-3427`) | **Part E reverses this**: "the barge-in trigger is Silero onset during playback plus the playback position". That is a deliberate reversal of a recorded decision — the reason it was rejected (coughs) is now answered by the playback-position conjunct, and the results should say so |

The echo check itself:

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Echo test | normalised partial is a **substring** of the normalised current-TTS-text buffer | `audio_subprocess.py:2485-2508`, `2508` | "Checks substring containment of the normalized partial inside the normalized current-TTS-text buffer." (`2489-2490`) | **re-derive as a playback-position check with this as the second vote** (Part E) |
| Normalisation | lowercase, strip non-`\w\s`, collapse whitespace | `2476-2483` | "Mirrors `AudioCoordinator._normalize_for_compare` so the partial-path echo check uses the same shape as the final-path echo check on the coordinator side." (`2478-2481`) | **carry the one-shared-normaliser rule; note it is two copies today** |
| Minimum length | `_ECHO_CHECK_MIN_WORDS = 3` normalised words | `2474`, `2503` | "Below this, the text is too short to be a confident echo signal — a single common word like 'yes' appears in too many sentences to be useful for distinguishing self-bleed from real speech." (`2469-2473`) | carry |
| Freshness | `ECHO_FRESHNESS_S = 5.0` s since the last text was **added** to the buffer (not since audio stopped) | `2496-2501`; `config.py:297` | "Bounded by `config.ECHO_FRESHNESS_S` from the last text addition so the buffer can't trigger false suppression long after the robot stopped speaking." (`2491-2493`) | **carry the bound; note the anchor is wrong.** The anchor is text arrival, and text arrives before its audio plays; with a 3 s speaker buffer the window can expire while the robot is still audibly saying the words |
| The buffer | accumulated per `sequence_id` from every `TextSegment`, reset on sequence change | `2112-2131` | "Track the text the robot is about to speak so the echo-suppression gate can reject Scribe partials that are actually AEC residual being transcribed back." (`2112-2114`) | **drop the source.** In driven mode the body never sees the text (section 8), so `_current_tts_text` is **empty and the echo check is inert** — see section 17 |
| Order | the hallucination cascade runs **before** the barge-in gate | `3733-3736` (per `voice-gateway.md` section 6, whose `audio_subprocess.py` citations in that range I did not re-verify) | "so a hallucinated transcript during TTS can't needlessly cut off a reply" | carry the ordering |
| The cascade itself | fully inert under cortex | `voice-gateway.md` section 6, last row | — | **do not re-extract; `voice-gateway.md` has it with the kill-switch finding.** Part E must rebuild it on the gateway from measurements, not port it |
| Diagnostic line | every decision logs `fired`/`suppressed` with source, reason, `speech_run` ms, 40-char text and TTS previews, gated on `DIAG_TRANSCRIPT` | `2690-2710` | "so the next log can be inspected for false suppressions / false fires" (`2692-2694`) | **carry, ungated.** This is the row that makes a gate table testable on a fixture day |

## 11. Dispositions and `chat.abort`

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Final disposition | `(emit_to_coordinator, clobber_audio)`: no TTS → `(True, False)`; TTS + allowed barge → `(True, True)`; TTS + rejected → `(False, False)` | `audio_subprocess.py:2714-2730` | "drop (probable echo of our own voice / too-short fragment during the reply)" (`2722-2724`) | **re-derive to Part D.4's v2 rule: the body submits every final and judges nothing, so the report is "submitted".** This table is exactly the judging that moves to the gateway |
| Overhear disposition | forward as ambient iff TTS speech active **and** barge rejected **and** not an echo **and** `n_words >= 3` | `audio_subprocess.py:2732-2749` | "echo rejection is the correctness condition — the robot must never overhear itself… short fragments during TTS are noise / residual bleed, not someone's line. The robot keeps talking; the coordinator routes the text to the brain's overheard buffer — ambient awareness, never a turn." (`2740-2745`) | **carry the correctness condition** into whatever the gateway does with a non-turn final |
| `chat.abort` frame | `{"type":"chat.abort","run_id":…}` plus `"reason"` **only when non-empty** | `brain_bridge.py:169-177`, `472-484` | "`reason` ('superseded-merge') lets the brain skip the aborted half-reply's assistant stub when the abort is part of a same-speaker merge (else the merged turn's log grows an orphan half-reply row)." (`171-173`) | **carry the frame** |
| **The closed vocabulary today has exactly one member** | `"superseded-merge"`, from the MERGE route only | `audio_coordinator.py:1539` | as above | **this is the gap Pi-side item 2 names.** The other abort path sends none |
| The abort with **no** reason | the SUPERSEDE route — a genuine redirect or an unknown speaker — calls `_cancel_inflight(barge_in_audio=reply_was_audible)` with no `reason` | `audio_coordinator.py:1570`, `1630-1652` | reason not recorded for the omission; the route's own reasoning is at `1547-1569` and distinguishes SPEAKING (a real barge-in, "the user heard (part of) a reply and talked over it") from PENDING ("the reply never became audible… from the user's side nothing was interrupted") | **this is where the new vocabulary comes from.** The code already distinguishes the two cases in prose and in which directive it renders — it just never puts the distinction on the wire. At minimum: `barge-in`, `superseded-continuation`, `superseded-merge`, `shutdown` |
| A foreign-run clobber aborts **nothing** | `elif clobbered_tts:` renders a directive but does not abort the run | `audio_coordinator.py:1571-1579` | "a message the robot didn't send, so it played with phase IDLE (e.g. a message relayed from another channel)… DON'T abort the run — it may be serving another channel." | **carry**: "the local user interrupted" is not "cancel the run" |
| Abort is fire-and-track, failures are debug-level | `_abort_run` logs not-ok at debug and exceptions at debug | `audio_coordinator.py:1653-1671` | "the client-side `_dropped_run_ids` filter is sufficient to keep stragglers out of the user's experience, so an abort RPC failure is degraded rather than fatal" (`1656-1659`) | **carry the fail-soft, raise the level.** Same argument as `body-motion.md` 19.4's `set_target` row |

## 12. `mute`, `beeps`, `rest` and `multi_person`: frames, slots, and what they actually gate

All four are **`multiprocessing.Value` slots created in the main process before spawn, not
commands** — so they survive a subprocess crash and respawn.

> **Where the new app has diverged on `mute`, dated 2026-10-01 (body 0.8.6).** Two
> differences, both deliberate, recorded here because this section is what a porter reads
> about `mute` and the rows below are the OLD app's and stay as they are. (1) In the new app
> `mute` **does** stop audio leaving the robot: `MuteGate.send` is the one binary send path
> and it drops PCM before `send_bytes`, which is section 20.1's fix. (2) **A mute change now
> makes a sound**, which the old app never did: on Ryan's ruling "the double tap action should
> make a sound", the body plays one short cue from its own banks when the `mute` frame carries
> a value different from the one it already holds (`shell/audio.py`'s `_on_mute_cue`). It is
> keyed on the STATE CHANGE and not on the tap, so a tap the brain did not act on is silent
> and a console mute chirps too; it is gated on `beeps` like every other sound; it is
> suppressed while a reply is audible; and the first mute frame of a process is an
> observation, never a sound, because the brain re-pushes `mute` as absolute state on every
> reconnect. **This is the first sound the body makes of its own volition** — every other clip
> it plays was asked for by a brain `sfx` frame.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `mute` frame | `{"type":"mute","muted":bool}` → `on_mute` → `AudioBridge.set_mic_muted` → `_mic_muted_flag` (`"b"`, default `0`, `lock=False`) | `brain_bridge.py:292-302`; `audio_bridge.py:254-258`, `171` | "pushed on toggle + on every connect so state converges across robot/brain restarts). Side-channel — sync, guarded, never part of the speech path." (`brain_bridge.py:293-295`) | **carry the push-on-connect convergence rule** — it is what makes a frame-driven toggle safe across restarts |
| `beeps` frame | `{"type":"beeps","enabled":bool}` → `_beeps_enabled_flag` (`"b"`, default **`1`**) | `brain_bridge.py:303-316`; `audio_bridge.py:264-270`, `178` | "Fail-OPEN at the frame layer too: a malformed frame with `enabled` absent keeps beeps ON (default True) — only an explicit false silences… an UNREACHED robot never gets this frame at all, so its default-enabled subprocess flag already keeps beeps on." (`brain_bridge.py:305-310`) | **carry, including fail-open at both layers** |
| What `beeps` gates | "EVERY non-speech sound effect… (ack/fail chirp, face-lock chirp, tool tick, thinking loop, startup greeting, VAD clobber/reject cues). TTS speech is unaffected" — one predicate `_beeps_enabled()` consulted at each play site | `audio_bridge.py:264-270`; `audio_subprocess.py:1824-1831`; sites `2836`, `2852`, `2362` | quoted; "NB TTS speech never passes through here — only the beep/chirp/thinking clips do." (`1828-1829`) | **carry the one-predicate-per-site shape.** Part D.5's `sfx` frame is the same seam |
| `rest` frame | `{"type":"rest","depth":float,"resting":bool,"event":str|null,"reason":str}` → `on_rest` | `brain_bridge.py:317-332` | "Fail-AWAKE: a malformed frame reads as depth 0 / not resting — the body lifts rather than pinning asleep." (`319-321`) | **carry fail-awake.** Depth is clamped `min(1.0, max(0.0, depth))` at `326` |
| What `rest` gates on the audio side | no DoA head-turns toward sound, no idle worldview-refresh glances | `audio_coordinator.py:886` | "While resting: no DoA head-turns toward sound, no idle worldview-refresh glances" | carry |
| `multi_person` | `"b"`, default `0`, set by the coordinator's face count with a ~10 s clear-hold | `audio_bridge.py:276-282`, `185`; `audio_coordinator.py:567`, `575` | "while set, the subprocess requires the wake-name for a PARTIAL-transcript barge-in (partials are speaker-blind — diarization runs at finalize). Finals are unaffected… Lock-free scalar store, survives respawn." (`audio_bridge.py:276-280`) | **re-derive**: in the new app the gateway knows who is speaking, so this is a gateway fact |
| **What `mute` does NOT do** | it does **not** stop mic audio leaving the Pi | `audio_subprocess.py:3490-3504` (the live send path has no mute check), vs `1866-1885` and `3505-3515` (the checked path, which is dead) | `audio_bridge.py:255-256` claims "pause/resume speech transcription in the audio subprocess"; `audio_bridge.py:168-171` claims "the subprocess drops mic audio before the STT uplink… nothing leaves the device"; `_should_send_to_scribe`'s docstring claims "Two gates, both dropping audio BEFORE it leaves the device" (`1869`) | **section 17 and section 20.** What mute *does* do today: suppress `EvtUserSpeechStarted` (`3399-3400`) and drop every arriving transcript at the door (`3606-3613`) |
| `TRANSCRIBE_REQUIRE_FACE` | default `false`; when true, drop audio unless a face was seen within `TRANSCRIBE_FACE_DECAY_S` `10.0` s | `config.py:480`, `483`; `audio_subprocess.py:1866-1885` | "so the robot produces no turn while it isn't looking at anyone… Fail-open — the coordinator stamps 'now' when no camera_worker exists (dev), so a camera-less host still transcribes." (`1871-1877`) | **the flag is off and its enforcement point is on the dead branch.** If the hexapod wants it, it is a new rule, not a carried one |

## 13. The sfx banks: what they are, where they live, how one is chosen

**Correcting the brief's premise:** there are no audio files. Every sound the body makes that
is not TTS is **synthesised in numpy at subprocess start**, except the tool chirp, which is a
recording **embedded as a base64 string literal in the .py**.

> **The new app's bank list, dated 2026-10-01 (body 0.8.6).** `shell/sfx.py` renders **eleven**
> banks in stdlib `math`/`array` (no numpy on the Pi), ten synthesised and one — `tool` — the
> old app's recording ported whole in task 77. Nine until 0.8.6; `mute_on` and `mute_off` are
> the two new ones and the only pair the brain never sends (see section 12's addendum). Their
> peak is **not** the ack chirp's 0.18: at parity the ascending `mute_off` satisfied all three
> properties `tests/rules/test_body_sfx.py` uses to identify the ack bank off the PCM, so two
> banks would have been indistinguishable by the only check that tells them apart; 0.16 puts
> the pair outside that band, as `greeting` already is.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Where they live | rendered in memory at boot: eight `build_*` calls plus two single clips, all in `run()` | `audio_subprocess.py:1493-1507` | "Pure numpy — building all variants together costs <50 ms and lives entirely in this subprocess." (`1493-1494`); "The bank is precomputed once at subprocess startup as float32 mono PCM at SAMPLE_RATE." (`filler_sounds.py:22-24`) | **carry the pre-render.** It is why a beep has no disk latency and no missing-file failure mode |
| Format | float32 mono at `SAMPLE_RATE = 16000`, written straight to `SpeakerStream.write` | `filler_sounds.py:38`; e.g. `audio_subprocess.py:2847` | quoted | carry |
| How one is chosen | `filler_sounds.pick(bank, variant)`: `variant < 0` → `random.randrange(len(bank))`; `variant >= 0` → `bank[variant % len(bank)]`; empty bank → zero-length array | `filler_sounds.py:130-138` | quoted at `131-133` | **carry, including the modulo and the empty-bank return.** An `sfx` frame naming a variant out of range must wrap, not raise |
| Determinism | the *contents* are seeded per bank — thinking `0xC0DE` (12 variants), thinking-intro `0xBEEF` (6), ambient `0xA1B2` (16) — but the *choice* at play time is `random`, unseeded | `filler_sounds.py:1021`, `1077`, `1136`, `1017`, `1071`, `1133`, `137` | reason not recorded | **carry the seeded rendering** (it makes the banks reproducible across boots); **note the unseeded pick**, which is why a fixture-day replay of an `sfx` sequence cannot assert on the clip |
| Tool chirp | 5 real 3.5" floppy-drive seek bursts (freesound.org CC0), 16 kHz, ~0.25 peak, embedded as **zlib+base64** with a `<uint32 n_clips><uint32 len each><int16 samples…>` payload | `filler_sounds.py:144-152`, `155-158`, `944-958`, `961-964` | "Embedded rather than shipped as a package-data file because this wheel build declares no package_data — a string literal in a .py always travels with the module; a resource file does NOT (verified: prompts/default.txt is absent from the deployed wheel)." (`filler_sounds.py:146-150`) | **the stated reason is false today** — section 17. `robot/pyproject.toml:120` declares `rrrobot = ["prompts/*.txt", "coral/models/*.tflite"]` and `rrrobot/prompts/default.txt` **is** in wheel 0.2.566 (and in 0.2.565). The new app can ship sfx as files; if it does, it must declare them |
| Volume scales | `BEEP_VOLUME_SCALE` (global) × per-family `CHIRP_VOLUME_SCALE` / `THINKING_VOLUME_SCALE`; plus `VAD_BEEP_VOLUME_SCALE`. Read **at module import**, applied when the bank is rendered | `filler_sounds.py:44`, `50-51`, `57`; `config.py:258`, `277`, `278`, `268` | "Pulled once at module load — the audio subprocess must restart to pick up a new value." (`filler_sounds.py:40-43`); "change requires an app restart to take effect" (`config.py:255-257`) | **re-derive as a runtime setting.** A restart-to-change volume is a body-side setting the new app should make live |
| Ack chirp | two-tone ascending, total < 250 ms, peak `0.18 × _CHIRP_VOL` | `filler_sounds.py:57`, `116-128` | "Non-vocal — synthesised tones, not TTS. No network call, no voice consistency burden, no risk of the beep sounding mid-sentence… Total duration <250 ms so it never overlaps with the actual TTS reply" (`filler_sounds.py:10-20`); the level: "User-requested bump 0.10 → 0.18 — the acknowledgment chirp read as too quiet. Still below conversational TTS level (~0.3–0.5 peak) so it reads as a UI sound rather than the robot trying to talk." (`53-56`) | **carry the design constraints; re-derive the levels with Ryan on the new speaker** |
| Clobber beep | queued **after** `speaker.clear()`, only when `had_active_audio` and `source in ("partial","transcript")` | `audio_subprocess.py:2828-2830`, `2832-2847` | "We queue it AFTER speaker.clear() so it survives the buffer flush. Skipped when the interrupt was coordinator-issued (`source='cmd'`) or when nothing was actually playing — no point telling the user we cancelled silence." (`2823-2827`) | **carry.** The ordering is the rule |
| Reject beep | on `SPEECH_RETRACTED` only, and only when the burst lasted ≥ `_REJECT_BEEP_MIN_DURATION_S` `0.5` s; suppressed while a streaming session exists | `audio_subprocess.py:287`, `3454-3487`, `2849-2865` | "a 100 ms keyboard click doesn't rate any feedback, but a 500 ms+ ambient noise that the VAD considered and dismissed is worth surfacing" (`282-287`); "Don't talk over real TTS… the cue would be lost in the buffer flush and is unimportant enough that suppressing it is fine" (`2856-2858`) | carry |
| Other banks and clips | `build_bank`, `build_thinking_bank`, `build_thinking_intro_bank`, `build_ambient_bank`, `build_tool_chirp_bank`, `build_clobber_beep_bank`, `build_reject_beep_bank`, `build_greeting_clip`, `build_face_lock_clip` | `filler_sounds.py:116`, `1017`, `1071`, `1133`, `961`, `1165`, `1176`, `1295`, `1236` | — | `voice-gateway.md` section 9 has the per-clip durations and peaks with their reasons; not duplicated here |

## 14. The thinking sound — and the fact that it has no timer

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Shape | one louder intro clip, then an ambient loop until stopped | `audio_subprocess.py:2417-2467` | "Two-phase background sound for the response wait window: a single louder intro cue followed by a quieter persistent ambient loop." (`2418-2420`) | carry |
| **The cadence is the speaker's backpressure, not a clock** | the loop is `while not stop: pick a clip; await speaker.write(clip)` — `write()` blocks above the 3 s high-water and returns as the device drains | `audio_subprocess.py:2443-2463`; the blocking is `io.py:346-372` | reason not recorded at the loop | **this is already what Part D.5 asks for.** "Never from the body's own timer" is satisfied by pacing on the device; the change is that the *decision to start* comes from `sfx` instead of `CmdStartThinking` |
| Suppressed while TTS is live | both `_start_thinking_loop` and each loop iteration bail on a non-empty `_streaming_sessions` | `audio_subprocess.py:2432-2434`, `2447-2448` | "TTS already started — thinking would overlap badly" | carry |
| Flush on stop | on the running→stopped transition, `speaker.clear()` | `audio_subprocess.py:2383-2410`, `2398-2409` | "on the running→stopped transition the speaker buffer holds only thinking ambient, never speech. Clearing it there is therefore safe, and it stops up to ~1.4 s of stale blips from landing in front of the next sound" (`2387-2394`) | **carry, and carry the safety argument with it.** The clear is only safe because of the mutual exclusion above — separate them and this flush eats a reply |
| Tool tick mixes **over** the loop | summed into the clip and clipped to ±1.0; a tick longer than one clip carries its remainder | `audio_subprocess.py:2452-2462` | "the ambient keeps flowing underneath" (`2452-2453`) | carry |
| No mic mute during the loop | none | `audio_subprocess.py:2422-2425` | "AEC handles the speaker bleed and the user must remain able to barge in while the loop is playing (otherwise a slow brain response with the thinking loop active would block all interrupt attempts)" | carry |
| `_stop_thinking_loop` does not await the task | sets the event and returns | `audio_subprocess.py:2411-2415` | "`_handle_cmd` is on the hot path and the loop will exit on its own once the current `await speaker.write()` returns" | carry |

## 15. Direction of arrival

**It exists on this robot and is already wired.** Part D.7 says "read from the device on the
Pi" — that read is already written, and this is what it does.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Hardware | a **ReSpeaker** mic array, reached through the SDK's `reachy_mini.media.audio_doa.AudioDoA` over **USB-HID**, independent of the ALSA capture | `audio_subprocess.py:1476-1491`, `1331-1339` | "Independent USB-HID channel — doesn't contend with the ALSA capture, so it can run alongside MicStream." (`1476-1478`) | **carry the finding: DoA does not cost a capture stream** |
| Presence test | construct `AudioDoA()`, then check the **private** `self._doa._respeaker is None` | `audio_subprocess.py:1485` | "the device may be absent in non-robot dev environments; in that case the poller below is a no-op and EvtFinalTranscript just goes out with `doa_angle_rad=None`" (`1478-1481`) | **carry the fail-soft, not the private access** — 19.5 |
| Poll rate | `asyncio.sleep(0.10)` — ~10 Hz — on a task spawned only when `_doa is not None` | `audio_subprocess.py:1769`, `1671-1674` | quoted at `1739-1740` | carry |
| The read is blocking, so it is off-thread | `await asyncio.to_thread(self._doa.get_DoA)` | `audio_subprocess.py:1757` | "Off-thread because `_respeaker.read()` is a blocking USB-HID call — typically <5 ms but can spike." (`1755-1756`) | **carry** — 19.5 |
| What it returns | `(angle, speech_detected)`; only readings with `speech=True` are cached | `audio_subprocess.py:1763-1767` | "We deliberately don't use the on-chip VAD as the speech trigger anywhere else — Silero + Scribe already gate that. The DoA's `speech_detected` flag is just a quality filter on the angle reading itself (the chip emits stale angles between utterances; we don't want those polluting the cache)." (`1745-1749`) | **carry the quality filter and the refusal to use the on-chip VAD as a trigger** |
| Freshness | `_take_recent_doa_angle(max_age_s=3.0)`; the cache is **not** cleared on read | `audio_subprocess.py:1773-1784` | "Doesn't clear the cache — the same reading can satisfy a late-arriving final after an early partial." (`1776-1777`) | carry |
| Where it goes | `EvtUserSpeechStarted.doa_angle_rad` (`3402-3404`) and `EvtFinalTranscript` | `audio_subprocess.py:3402-3404`; `audio_ipc.py:259-271` | "The coordinator turns the head toward the speaker on this event so the motion lands *during* the utterance, not after." (`audio_ipc.py:264-268`) | **carry onto `sensors` per Part D.7; carry the timing argument — on the started event, not the final** |
| What the coordinator does with it | front/back dead band `±20°` around π/2; max yaw delta `45°`; turn duration `1.1 s`; hold `2.0 s`; suppressed for `35 s` after face tracking | `audio_coordinator.py:116`, `122`, `129`, `135`, `156`, `1004` | the cooldown: "DoA-inferred angle (which on linear arrays can be 5–10° off the [true bearing])… DoA is therefore only [used when no face is being tracked]" (`143-156`) | **drop the head-turn** (gaze is `look_at` on the new body); **carry the accuracy caveat**: a linear array's DoA is 5–10° off and front/back ambiguous, which is why there is a dead band |
| If absent | `_doa = None`, no poll task, `doa_angle_rad=None` on every event, one INFO line | `audio_subprocess.py:1485-1490` | quoted | **carry. Part D.7's "recorded as absent if not" is already the behaviour** |
| Not verified | **whether the hexapod's array is the same ReSpeaker.** This row is what the RRRobot body has | — | — | 19.7 |

## 16. "No text parsing": every place the old app parses text to decide something about audio

The new app's constraint (Part D.6) is that the Pi parses no text. These are the things being
**replaced**, listed as replacements, not as rules to carry.

| what is parsed | to decide | source | replaced by |
|---|---|---|---|
| wake-name regex over a partial | whether a partial may barge in a group (gate 4) | `audio_subprocess.py:1818-1822`; `voice/turn_route.compile_wake_names` | the gateway's speaker routing; the body obeys `{barge_in}` |
| substring containment of partial in TTS text | the echo check (gate 3) | `audio_subprocess.py:2485-2508` | a playback-position check, with a text vote kept **on the gateway** (Part E) |
| last token vs `_VAD_CONNECTOR_WORDS` (85 words), plus `_VAD_STICKY_MIN_WORDS = 3` | the local VAD's trailing-silence threshold | `audio_subprocess.py:251-268`, `4247-4294` | the gateway's endpointer; the body has no turn-end opinion |
| trailing `.!?` on a stable partial | an early local commit | `audio_subprocess.py:4145-4160` | already dead under cortex (`4160`); drop |
| word counts (`n_words`) | gates 1, 2 and the overhear disposition | `audio_subprocess.py:2636`, `2645`, `2654`, `2746-2748` | gateway rules on `playback` + speaker labels |
| clause-boundary scan over the reply text | which clause has "played" (section 5) and where to cut a `{tts}` frame | `audio_subprocess.py:152-175`; `cortex_client.py:368-387` | the `playback` frame carries the boundary; the gateway cuts |
| `[LOOK:]`/`[EMOTION:]`/`[DANCE:]`/`[FACE_TRACKING:]`/`[STOP]` regex | action points, emotion, gaze | `audio_segments.py:28-40` (see `voice-gateway.md` section 12) | the `emotion` and `look_at` frames; "the old inline-tag path stays in the old app" (Part D.6) |
| the hallucination cascade's word/density/logprob arithmetic | whether a final is real | `voice-gateway.md` section 6 | gateway rules, rebuilt from measurements |

Nothing in sections 2–5, 7–9 or 13–15 depends on parsing text. **The capture and playback path
is already text-free; every text parse is in the gating layer, which is exactly the layer
Part E moves.**

## 17. Where the code and its comment disagree, and what is dead

Every row was read in both places. "Runs" is what the interpreter does.

| where | the comment says | the code does | which runs | why it matters |
|---|---|---|---|---|
| `audio_subprocess.py:180-183` and `4503-4505` | the SpeakerStream has "its own 500ms internal buffer" / "~500 ms high-water" | `io.py:267-270`: `sample_rate * 3` = **3.0 s** | the **constant** | a porter budgeting the barge-in tail, the echo-freshness window or the teardown drain from 500 ms is out by 6×. The 3.0 s figure and its reason are at `io.py:249-260`; the two 500 ms comments were never updated |
| `audio_subprocess.py:4499-4572` (`_on_tts_chunk`) | a fully documented TTS chunk path with throttle, mute extension and phase timing | **no caller anywhere in the tree** (`grep -rn "_on_tts_chunk"` returns only comments and its own definition) | **nothing** | it is the last live writer of `_tts_playback_until` (`4524`), which is what makes section 6's dead-mute finding total. It also documents `audio_q` → main play loop → SDK pipeline, a chain removed in Phase 3 (`audio_subprocess.py:37-38`) |
| `audio_subprocess.py:3026-3031` (`_extend_tts_mute` docstring) | "Called from `_StreamingSpeakSession`'s audio drain loop each time we push a chunk to the speaker" | the drain loop explicitly does the opposite: "No per-chunk mute extension" (`877-887`); the only caller is `2205`, behind a dead `if` | the **drain loop** | a porter reading the docstring re-introduces per-chunk muting, which `881-885` records as the thing that "made mid-reply barge-in impossible" |
| `audio_subprocess.py:2233-2249` (`_prewarm_tts_ws`) | three paragraphs on saving 150–240 ms of connect | `return` at **`2263`**, before any of it; ~50 lines unreachable | the **`return`** | the prewarm log lines (`2294`, `2302`, `2351-2354`) can never appear, and `_claim_prewarmed_session` always returns `None` on the first branch. Its own comment says so ("a prewarmed session is ALWAYS discarded… Always skip it under cortex", `2259-2263`), so this one is honest — but the call site at `4105` still carries the old three-line justification |
| `audio_subprocess.py:209-230` (`_SOURCE_LEAD_S`) | 22 lines on a source-side throttle with measured overshoots | `_SOURCE_LEAD_S = 0.500  # OBSOLETE — kept as a doc anchor; not used after Phase 3.` | **nothing** | labelled, so harmless — but it is 22 lines of tuning reasoning for a mechanism that no longer exists, sitting next to `_SPEAKER_PIPELINE_LATENCY_S`, which does |
| `audio_subprocess.py:185-197` (`_SEGMENT_BRIDGE_S`) | "200 ms gives the next segment's first PCM chunk plenty of time to transit `audio_q` → main play loop → SDK pipeline" | `audio_q` was removed in Phase 3 (`37-38`); the constant is unreferenced | **nothing** | same class |
| `audio_subprocess.py:237` vs section 3 | downstream latency "≈ 50 ms" = PortAudio blocksize + ALSA ring + driver | the ALSA playback dmix buffer is patched to **256 ms** (`patch_asoundrc.py:55`) | the **dmix setting** | the 50 ms figure is the pre-patch estimate. It is the only device-depth number in the app and it is ~5× low — see section 5 |
| `audio_bridge.py:168-171` and `254-258`; `audio_subprocess.py:1869` | mute "drops mic audio before the STT uplink… nothing leaves the device"; "Two gates, both dropping audio BEFORE it leaves the device" | the live (cortex) send path at `3490-3504` consults neither gate; the checked path at `3505-3515` is behind `if self._cortex_stt: … continue` | the **unchecked path** | section 20. Three separate docstrings assert a property the running code does not have |
| `audio_subprocess.py:2113-2114` + `2485-2508` (echo check) vs `cortex_client.py:342-344` (driven mode) | the echo gate rejects partials that are "AEC residual being transcribed back", using `_current_tts_text` | in driven mode the body sends no text — but `_current_tts_text` is filled from `CmdSpeakSequence`'s `TextSegment`s (`2122-2131`), which the coordinator still sends. So it is populated **iff** the coordinator still pushes text | **depends on `TTS_DRIVEN_BY_GATEWAY`**, whose live value is in the robot's gitignored `.env` and was not read | *inferred* (19.7). If the gateway drives, the body's text buffer is whatever the coordinator happened to relay, not what was synthesised — the echo check then compares against text that may never have been spoken |
| `audio/io.py:229-231` | underruns "fill with silence so the stream never stops — matches the old GStreamer pipeline's appsrc behaviour" | true, but the *underrun counter* excludes exactly that case (`445-452`) | both; they are different things | recorded because "underruns fill with silence" and "silence is not an underrun" are one paragraph apart and read as a contradiction |
| `cortex_client.py:596-599` | "cortex tts audio_q full; dropping chunk" | `self._audio_q = asyncio.Queue()` at `307` — **unbounded** | the **unbounded queue** | the warning can never fire, so a genuinely runaway TTS stream has no backpressure and no log. Same for the three `except asyncio.QueueFull: pass` blocks at `419-421`, `444-447`, `505-507`, `582-584` |
| `audio/head_wobbler.py:58-62` | `sample_rate: int = 24000` | the subprocess constructs it with **only** `set_speech_amplitude` (`audio_subprocess.py:1427-1429`), so it keeps 24000 while the audio is 16000 | the **default** | harmless today: `self.sample_rate` is stored and never read anywhere in the file. But the "last ~200 ms" claim for `deque(maxlen=10)` (`head_wobbler.py:80-82`) is derived from a chunk size nothing enforces — at cortex's actual chunk sizes the window is whatever 10 chunks happen to be |
| `filler_sounds.py:146-150` | "this wheel build declares no package_data… verified: prompts/default.txt is absent from the deployed wheel" | `robot/pyproject.toml:120` declares `package-data`, and `rrrobot/prompts/default.txt` **is present** in both `rrrobot-0.2.566` and `rrrobot-0.2.565` (`unzip -l`) | the **pyproject** | the base64 embedding is now unnecessary, and more importantly the *stated fact* is one a porter would rely on when deciding how to ship sfx |
| `audio_subprocess.py:3099-3103` | the mute lookback is "well over-provisioned" at ~8 s because "today only the 1.5 s TTS-startup mute fires" | no mute fires at all (section 6) | **nothing fires** | the comment is one revision behind the change that killed the path it guards |
| `voice/vad.py:110-114` (`push` docstring) | "At most one transition per push given typical fastrtc frame sizes (10-30ms vs Silero's 32ms windows)" | chunks are 512 samples = exactly one 32 ms Silero window, so at most one window per push — the claim holds, but for a different reason, and the loop at `126-167` would return only the **last** event if two fired | the **loop** | recorded because the invariant is real but its stated justification ("fastrtc frame sizes") no longer describes the producer (`io.py:52`) |

## 18. The old app's audio tests: where, what they assert, whether they run

`robot/tests/`, flat, no `conftest.py`, no `pytest.ini`, no `[tool.pytest]` section in
`robot/pyproject.toml`, no CI workflow anywhere in the repo. `robot/deploy_to_robot_mac.sh`'s
pre-deploy gate is `compileall` plus pyflakes (`137-157`) — **it runs no tests**. `AGENTS.md:264`
names the project's test command as `cd brain && .venv/bin/python -m pytest`; **`robot/tests/`
is not in it.** So: they exist, they are runnable, and nothing runs them automatically.

`wc -l`, run 2026-09-15; test-function counts from `grep -c "^def test_\|^    def test_"`:

| file | lines | tests | what it asserts |
|---|---|---|---|
| `test_audio_coordinator.py` | 955 | 52 | the coordinator's phases, routes, merge/supersede/overhear, directives |
| `test_ambient.py` | 471 | 22 | the ambient SPSC ring and its gate counters |
| `test_volume_gate.py` | 227 | 24 | `volume_decision`, `face_present_within`, `transcription_allowed` |
| `test_asd_binder.py` | 176 | — | the speaker-binding envelope |
| `test_action_point_timing.py` | 180 | 7 | `_StreamingSpeakSession` action points against a fake speaker |
| `test_barge_in_gate.py` | 173 | 14 | **`_should_allow_barge_in` — all five rejection tags** |
| `test_turn_route.py` | 154 | — | wake-name matching and final routing |
| `test_tts_progress.py` | 123 | 10 | `_played_clause_prefix` and `_maybe_emit_progress` |
| `test_commit_gate.py` | 117 | 8 | the fused commit gate's evidence |
| `test_tool_chirp_defer.py` | 109 | 4 | deferring the tool tick behind the speaker |
| `test_beeps_toggle.py` | 105 | 5 | the `beeps` flag at each play site |
| `test_listening_hold_decision.py` | 94 | 14 | the listening-hold state machine |
| `test_vad_adapt.py` | 77 | 5 | `_adapt_vad_to_partial`'s ladder |
| `test_mic_mute.py` | 71 | 4 | the `mute` flag's effect |
| `test_clobber_gate.py` | 60 | 8 | `_final_disposition` / `_overhear_disposition` |
| `test_tool_chirp.py` | 59 | 5 | `filler_sounds` bank shapes |
| `test_prefix_pad.py` | 56 | 5 | `PrefixPadBuffer` |
| `test_spawn_failfast.py` | 45 | 2 | bridge spawn failure |
| `test_doa_face_match.py` | 27 | — | `frame_bearing_x` |
| `test_audio_segments.py` | 17 | 2 | the inline-tag parser |

**The shape of the whole suite, and the finding:** every test that touches `_AudioSubprocess`
builds it with `_AudioSubprocess.__new__(_AudioSubprocess)` and stubs only the attributes the
method under test reads (`test_barge_in_gate.py:24-30` states this outright). No test calls
`__init__`, no test calls `run()`, no test imports `audio/io.py` (which is why none of them
needs PortAudio), no test opens a socket.

> **Every gate, disposition and pure function is tested. Every device call, every socket call,
> every thread and every piece of shared state in section 19 has zero coverage — by
> construction.** That is the same gap window 1 fell into: the production path is the only one
> never exercised (`CLAUDE.md`'s pre-flight rule). The new app's tests should keep this shape
> for the rules and add a device-shaped pre-flight for the plumbing.

Two harness details worth carrying: `test_commit_gate.py:89-97` and `test_tool_chirp_defer.py:21-24`
inject `sys.modules` stubs for `librosa`, `fastrtc` and `dotenv` — i.e. the suite is written to
run in an environment that has none of the audio stack installed. **I did not run these tests**
(the brief forbids whole-tree pytest, and running them would write `__pycache__` into Ryan's
repo), so "runnable" is a reading of their imports, not an observation — 19.7.

---

## 19. Plumbing: what a reimplementation must copy

**Read this before writing a line of Part D.** Sections 2–18 are rules: a value and the reason
it has that value. This section is the other kind of fact — a call written in a particular form
for no reason anyone recorded, only a consequence if you write it the obvious way.
`appsink.emit("pull-sample")` is the archetype (results 38 C.3 window 1).

**Scope.** Every call in the Part D surfaces — the two device streams, the speaker buffer, the
voice socket(s), the subprocess/shared-state boundary, the sfx banks and the DoA device — that
touches a **device, a binding, the SDK, a thread, a socket, or shared state**. Plus the
boundaries those calls cross: units, clock domains, buffer ownership, call order, the sleeps
and timeouts the code *depends* on, and the places a failure is swallowed.

**What is deliberately NOT here.** Anything already a rule with a reason above. Anything about
the gateway's own internals (`docs/rules/voice-gateway.md`). Numeric tuning of any kind.

**Verification standard.** Every line number below was checked by the script described at the
top of this file, against both the checkout and the installed wheel, on 2026-09-15. Column 4 is
quoted where the code says it and marked **— no reason recorded —** where it does not. Column 5
is the consequence; where I am **inferring** rather than having seen it, the cell says so and
19.7 lists every inference in one place. **No audio device was opened. The robot was not
touched.**

### 19.1 The two device streams

| what | the exact call | file:line | why this form and not the obvious one | what breaks if you use the obvious one |
|---|---|---|---|---|
| Both streams are opened in **callback** mode, never read/write mode | `sd.InputStream(..., callback=self._on_audio)` and `sd.OutputStream(..., callback=self._on_audio)`, each followed by `.start()` | `io.py:122-130`, `314-322` | "both streams run in PortAudio's callback mode. Callbacks fire on a private thread; we marshal data across to the asyncio event loop via `loop.call_soon_threadsafe` (mic) or a thread-safe deque drained from the callback (speaker). No `to_thread` round-trips on the hot path." (`io.py:18-22`) | `sd.rec` / `stream.read()` / `stream.write()` is the obvious `sounddevice` API and it is **blocking**. On the mic it means a thread parked in ALSA that cannot be cancelled at teardown; on the speaker it means the asyncio loop blocks for the duration of every write, so VAD inference and the socket reader stall behind playback. Every timing property in sections 2 and 4 assumes the callback form |
| `indata[:, 0]` is **copied** before the callback returns | `pcm = indata[:, 0].copy()` | `io.py:201-204` | "`indata` has shape (frames, 2) and is reused by PortAudio on the next callback; we must copy ch0 before returning." (`io.py:201-202`) | Pass the slice through and the array handed to the asyncio loop is a **view into PortAudio's reused buffer**. Every queued chunk mutates to whatever is captured next; VAD sees a repeated last-32-ms and the transcript is garbage. Nothing errors. The `.copy()` is also what makes the slice contiguous for the `<i2` `tobytes()` in `cortex_client.py:170` |
| Channel 0, **not** channel 1, and not a mean of the two | `indata[:, 0]` | `io.py:201-204`, with the finding at `io.py:11-16` | "lore from the old code was wrong — both mic channels carry the same AEC-processed signal, so we just take ch0 and treat the mic as mono." (`io.py:13-16`) | Averaging the two channels — the obvious "use all the data" move — doubles nothing and, if a future firmware *does* put a playback reference on ch1, silently mixes the robot's own voice back into the mic at −6 dB. The cheap probe is `tools/spike_alsa_aec.py` |
| Cross-thread handoff is `call_soon_threadsafe`, and the `RuntimeError` it can raise is a **counted drop**, not an error | `try: self._loop.call_soon_threadsafe(self._enqueue, pcm)` / `except RuntimeError: self.chunks_dropped += 1` | `io.py:208-212` | "Loop closed during teardown — accept the drop." (`io.py:210-211`) | `loop.call_soon` from the PortAudio thread is the obvious form and is **not thread-safe**: it does not wake the loop, so chunks sit unprocessed until something else does. And letting the `RuntimeError` escape puts a traceback on every callback for the whole of teardown |
| The queue put is `put_nowait` inside a `QueueFull` guard, on the **loop** thread | `_enqueue` does `self._target_queue.put_nowait(pcm)` / `except asyncio.QueueFull: self.chunks_dropped += 1` | `io.py:214-222` | "Backpressure: mic consumer (VAD) hasn't drained fast enough. Single dropped chunk is acceptable — VAD's hysteresis tolerates one missed 32 ms window." (`io.py:219-221`) | `await queue.put(...)` cannot be used — there is no coroutine here. Growing the queue instead (`maxsize=0`) removes the drop and replaces it with unbounded latency: a stalled consumer then feeds the STT socket audio minutes old, and the turn boundaries land in the wrong place with no error |
| The mic's `status` flags are split, and **`input_overflow` is logged at INFO** while everything else is debug | `if getattr(status, "input_overflow", False): self.callback_overflow_count += 1; logger.info(...)` else `self.callback_other_status_count += 1; logger.debug(...)` | `io.py:159-167` | "those samples are GONE at the ALSA layer, not just queued elsewhere… Log each overflow at INFO so they're visible in production without grep — these are the smoking gun for hardware-level audio loss." (`io.py:152-163`) | `if status: logger.debug(...)` is the obvious one-liner and it is how you get a robot that has been losing a quarter of its audio for a week with nothing in the journal. **Carry this one up, not down**: it belongs on the status frame |
| The ADC-age read is wrapped in a bare `except` **and** sanity-bounded | `try: adc_age_ms = (time_info.currentTime - time_info.inputBufferAdcTime) * 1000.0` / `if 0.0 <= adc_age_ms < 5000.0 and ... : self.adc_age_ms_max = adc_age_ms` / `except Exception: pass` | `io.py:173-180` | — no reason recorded for the guard; the purpose of the measurement is at `io.py:110-116` | `time_info` fields are not guaranteed populated by every PortAudio host API. Read them bare and an unsupported backend raises **inside the audio callback**, on every callback. The `0 ≤ x < 5000` bound is the other half: an unpopulated `inputBufferAdcTime` of 0.0 yields an "age" of seconds-since-epoch and would pin the max for the life of the process |
| `stop()` is `stop()` **then** `close()`, both inside one try, with the failure at debug, and `self._stream = None` **outside** it | `try: self._stream.stop(); self._stream.close() except Exception as e: logger.debug(...)` then `self._stream = None` | `io.py:138-147`, `331-344` | — no reason recorded — | `close()` alone leaves the callback firing until the object is collected; calling them in the other order raises. Leaving `self._stream` set on the exception path makes `start()` a silent no-op for the rest of the process (`if self._stream is not None: return`, `io.py:120-121`, `308-309`). **This is Part B's teardown surface**: two device closes that can each block |
| Teardown stops the **devices first**, then the loop | `_teardown` stops `_mic_stream` then `_speaker_stream` before anything else | `audio_subprocess.py:1690-1703` | "Stop the ALSA streams first so PortAudio callbacks stop firing before we tear down the asyncio loop they `call_soon_threadsafe` into." (`1691-1693`) | Reverse it and every in-flight callback raises `RuntimeError` into PortAudio's thread during shutdown. Part B is timing a teardown; this ordering is part of the bound |
| The subprocess sets `slow_callback_duration` on **its own** loop | `self._loop.slow_callback_duration = 0.1` | `audio_subprocess.py:1670` | "The asyncio loop runs VAD inference (~5 ms per 32 ms window), mic queue drain, and Scribe I/O — anything past 100 ms is a candidate for the PortAudio thread starvation we've been chasing." (`1665-1669`) | Free diagnostics for the exact failure this path has. Drop it and a 300 ms loop stall — the thing that causes `input_overflow` — is invisible. Note it only warns when asyncio debug mode is on |

### 19.2 The speaker buffer and the interrupt

| what | the exact call | file:line | why this form and not the obvious one | what breaks if you use the obvious one |
|---|---|---|---|---|
| The pending buffer is a deque of **`(array, position)` pairs**, drained in place; chunks are never sliced or concatenated | `chunk, pos = self._pending[0]` … `self._pending[0] = (chunk, pos + take)` / `self._pending.popleft()` | `io.py:434-444` | — no reason recorded — | `self._pending[0] = chunk[take:]` is the obvious form and allocates a new array **inside the PortAudio callback**, per callback, at 31 Hz, on a real-time thread. The tuple form does one integer write. The same reasoning as `body-motion.md` 19.2's in-place `reset()`, on a thread where an allocation pause is audible |
| `write()` appends the caller's array **by reference** and never copies it | `self._pending.append((pcm, 0))` | `io.py:361` | — no reason recorded — | The caller must therefore never reuse its buffer. Today that holds because every producer allocates fresh (`pcm.astype(np.float32) / 32768.0` at `audio_subprocess.py:888`, `filler_sounds` clips, `np.clip(...)` mixes). Reuse one pre-allocated float32 chunk in the new drain loop — the obvious optimisation — and the callback plays whatever the loop thread has since written into it. **And the sfx banks are shared, never-copied module state**: `_thinking_loop` does `clip = clip.copy()` before mixing the tool overlay (`audio_subprocess.py:2458`) for exactly this reason; drop that `.copy()` and the bank itself is permanently corrupted |
| The backpressure event is cleared **under the lock**, and awaited **outside** it | `with self._lock: … self._drain_aevent.clear()` then, unindented, `await self._drain_aevent.wait()` | `io.py:358-372` | "Clear the event under the lock so the callback can't slip a set() between this check and the await below (T2.3)." (`io.py:365-368`) | Clear it outside and you have a lost-wakeup: the callback drains and sets between the capacity check and the clear, the clear erases the set, and `write()` waits for a drain that already happened — for ever, in the middle of a reply. Await it *inside* the lock and the PortAudio callback blocks on a lock held by a suspended coroutine, which is a deadlock with a real-time thread on one side |
| `_signal_drain` hops to the loop and **checks `is_set()` first** | `if loop is None or aevent.is_set(): return` then `loop.call_soon_threadsafe(aevent.set)` | `io.py:393-402` | "Safe to call from any thread — the PortAudio callback included — because it hops the `asyncio.Event.set` onto the loop… No-op before `start()` binds the loop." (`io.py:394-397`) | `asyncio.Event.set()` is **not thread-safe**; called from the PortAudio callback it corrupts the waiter list. The `is_set()` early-out is the other half: without it every callback schedules a loop callback at 31 Hz forever, even when nothing is waiting. And the `loop is None` guard is what makes a `write()`-before-`start()` not crash the callback |
| The loop reference is bound in `start()`, from inside a coroutine | `self._loop = asyncio.get_running_loop()` as the first statement of `SpeakerStream.start()` | `io.py:310-313` | "Bind the backpressure event to the running loop before the PortAudio callback can fire (T2.3)." (`io.py:310-311`) | Construct the `asyncio.Event` and grab the loop in `__init__` — the obvious place — and on Python ≥3.10 the object may be bound to a different loop than the one that will run it, or to none. The order inside `start()` is load-bearing too: the loop is bound **before** `sd.OutputStream(...)` is constructed, because the callback can fire the moment `.start()` returns |
| `clear()` is documented and written as **callable from any thread**, and `_run_interrupt` calls it synchronously off the loop | `with self._lock: … self._pending.clear() …` then `self._signal_drain()` **outside** the lock | `io.py:374-386`; caller `audio_subprocess.py:2797-2798` | "Drop all pending audio. Safe to call from any thread." (`io.py:375`) | The `_signal_drain()` outside the lock is what stops the interrupt path from holding the lock while touching the event loop. Move it inside — the tidier-looking form — and a barge-in contends with the PortAudio callback for the lock while doing a cross-thread hop |
| After `speaker.write()` returns, the drain loop **re-checks `is_active()` and re-clears** | `await self._speaker.write(pcm_f32)` then `if not self.is_active(): self._speaker.clear(); return` | `audio_subprocess.py:888-905` | "A barge-in interrupt can fire while `write()` is blocked on backpressure: `_run_interrupt` calls `speaker.clear()` which empties the buffer AND signals the drain event, which wakes the blocked write — which then quietly enqueues the chunk anyway because the buffer now has room. Without this second check, that one chunk (~450 ms of audio) plays after the interrupt, producing the 'audio cuts → tiny gap → fragment plays → cuts again' symptom." (`890-901`) | **Copy this verbatim.** It is a race between a blocking write and an interrupt that any reimplementation of the same two mechanisms will have, and the symptom is a barge-in that half-works — which reads as a gateway problem, not a body one. One check before the write is not enough |
| The clobber beep is queued **after** the clear, as a task, not awaited | `speaker.clear()` at `2797-2798`; `_play_clobber_beep()` at `2828-2830` → `asyncio.create_task(self._speaker_stream.write(clip))` | `audio_subprocess.py:2797-2798`, `2828-2830`, `2847` | "We queue it AFTER speaker.clear() so it survives the buffer flush." (`2823-2825`) | Play it first and the clear eats it. The `create_task` is because `_run_interrupt` is **synchronous** — but see 19.4: the task reference is dropped |

### 19.3 The sockets

| what | the exact call | file:line | why this form and not the obvious one | what breaks if you use the obvious one |
|---|---|---|---|---|
| `max_size=None` on every `websockets.connect` | `await websockets.connect(self._url, additional_headers=self._headers, max_size=None)` | `cortex_client.py:150-157`, `515-540` | — no reason recorded — | `websockets`' default `max_size` is **1 MiB** and a frame over it closes the connection with code 1009. A TTS `audio.start`→PCM burst or a long `final` payload will exceed it. The failure is a socket close, so it arrives as "scribe stream closed — reconnecting" (`audio_subprocess.py:3600`) and looks like a network problem for as long as you care to chase it |
| Uplink PCM is coerced to little-endian **and** contiguous in one call, every time | `np.ascontiguousarray(pcm, dtype="<i2").tobytes()` | `cortex_client.py:170` | — no reason recorded — | `pcm.tobytes()` is the obvious form. It is correct only because `io.py:204`'s `.copy()` happens to produce a contiguous native-endian int16 — two properties nothing asserts. A non-contiguous slice (`pcm[::2]`, a stride from any resampling step) emits the wrong bytes with no error; native-endian on a big-endian host emits byte-swapped audio that decodes as noise. **The same coercion appears in the keepalive** (`cortex_client.py:186`) and must stay in step |
| The keepalive sends **raw on the socket**, deliberately bypassing `send_pcm` | `await ws.send(silence)` where `silence` was built once outside the loop | `cortex_client.py:185-198` | "Sent raw over the socket (NOT via send_pcm) so it skips the ASD envelope tap — keepalive silence must not seed zero-RMS hops into the speaker-binding envelope." (`cortex_client.py:182-184`) | Route the keepalive through `send_pcm` — the obvious de-duplication — and every idle second injects zero-RMS hops into the speaker-attribution envelope, which is a wrong *answer* (the wrong person named), not an error |
| The keepalive captures `ws = self._ws` into a local and re-checks for `None` | `ws = self._ws` / `if ws is None: return` / … `await ws.send(silence)` | `cortex_client.py:190-197` | — no reason recorded — | `self._ws` is set to `None` by `close()` and rebound by `start()` from another task. Use `self._ws` directly across the `await asyncio.sleep(KEEPALIVE_POLL_S)` and the send lands on a socket the reconnect has already replaced, or on `None` |
| The STT read loop's `finally` **always** posts `_CLOSED` | `finally: await inbox.put(_CLOSED)` | `cortex_client.py:281-282` | — no reason recorded — | It is the only thing that unblocks `receive_transcript()`. Return early from any branch without it — and the `error` branch at `268-272` does `return` from inside the `try`, relying entirely on this `finally` — and `_scribe_consumer` waits on a queue nothing will ever fill. No error, no reconnect, no transcripts, for ever. **This is the shape of the "STT stopped working after a long paragraph" bug the reconnect was added for** (`audio_subprocess.py:3582-3589`) |
| **The STT reconnect's 2 s backoff guards only the raising path** | `while not stop: try: await self._scribe.start(); return; except: … wait 2 s` — the `return` on success is immediate | `audio_subprocess.py:4446-4475`, `4464-4468` | "Backoff: 2 s between attempts, capped indefinitely so a sustained outage doesn't restart-storm." (`4455-4456`) | If the gateway **accepts** the connection and then closes it — which is exactly what an `engine_unavailable`/close-4502 does — `start()` succeeds, `_reconnect_scribe` returns with no delay, `_scribe_consumer` loops, `receive_transcript` returns `None` from the `finally` above, and it reconnects again at the speed of a LAN handshake. **The comment's storm guard does not cover the path that storms.** Results 34 D measured 47 Pi reopens 64 ms apart over 2.944 s and put the damper on the gateway *because* the body had none; Part D.2 must put one on the body, on the **close** rather than on the **connect failure**. (*Inferred*: that those 47 reopens came from this loop rather than from per-run TTS sessions — I did not read the gateway-side capture. The code path is verified; the attribution is not. See 19.7) |
| `_ensure_open` is guarded by a **lazily created** `asyncio.Lock` with a double-check inside | `if self._open_lock is None: self._open_lock = asyncio.Lock()` / `async with self._open_lock: if self._ws is not None or self._closed: return` | `cortex_client.py:515-522` | — no reason recorded — | The lock is created lazily because `CortexTtsSession` is constructed outside a running loop (`open_session` is sync, `cortex_client.py:619-621`) and a `Lock()` built there binds to the wrong loop. The inner re-check is what stops two concurrent `send_text` calls opening two sockets for one run. Hoist the lock into `__init__` — the obvious tidy — and you get a cross-loop lock; drop the inner check and you get two sockets and duplicated audio |
| Connect failure sets `_closed` **and** posts the end sentinel, without raising | `except Exception as e: logger.warning(...); self._closed = True; self._audio_q.put_nowait(None); return` | `cortex_client.py:526-530` | — no reason recorded — | Let it raise and the exception surfaces from whichever of `send_text` / `flush_sentence` / `send_end` / `audio_chunks` happened to trigger the open — four different call sites, three of them inside `_StreamingSpeakSession` paths that swallow at debug. The sentinel is what makes `audio_chunks()` terminate so `end()` completes and `EvtTtsFinished` fires. **Without it the coordinator never leaves SPEAKING and the robot is mute until restart** |
| Driven mode reaches into the session's **private** `_ensure_open` | `await self._session._ensure_open()` | `audio_subprocess.py:629-633` | "Play-only: send_text/flush_sentence are no-ops, so nothing else would ever open the socket — and the one {tts,driven:true} has to reach the gateway near the head of the reply." (`630-632`) | Nothing else opens the socket in driven mode, so omitting this — which looks like removing a layering violation — means the gateway never learns the reply started, and the first PCM never arrives. **Give the new client a public `open()`**; do not copy the private call, and do not delete it without adding one |
| Odd trailing byte is dropped before the int16 view | `if len(raw) & 1: raw = raw[:-1]` then `np.frombuffer(raw, dtype="<i2")` | `cortex_client.py:586-589`, `587` | — no reason recorded — | `np.frombuffer` on a length that is not a multiple of 2 raises `ValueError`, inside the read loop, killing the run's audio mid-reply and leaving `end()` waiting on the watchdog. One byte of framing slop from any intermediary is enough |
| `audio.start` **re-arms** the resampler each time | `src_sr = int(msg.get("sample_rate", self._target_sr)); self._resampler = _StreamResampler(src_sr, self._target_sr)` | `cortex_client.py:557-560` | — no reason recorded — | A fresh resampler per clause is what makes the per-chunk phase continuity meaningless across clause boundaries — and that is deliberate: each clause is an independent synthesis. Reuse one resampler across clauses (the obvious "why rebuild it") and the tail from clause N leaks into the head of clause N+1. Conversely, **do not rebuild it per chunk**: `_StreamResampler` carries `_tail` and `_t` and rebuilding mid-clause reintroduces exactly the boundary discontinuity it exists to remove (`cortex_client.py:82-84`) |
| `is_active()` is checked **at the top of the TTS read loop**, before the frame is handled | `async for raw in self._ws: if not self._is_active(): break` | `cortex_client.py:545-547` | — no reason recorded — | It is how an epoch bump stops a socket the interrupt path has not reached yet. Check it only in `audio_chunks()` — the obvious single place — and a cancelled run keeps decoding, resampling and queueing PCM until the server stops sending |

### 19.4 The subprocess boundary, shared state, and the environment

| what | the exact call | file:line | why this form and not the obvious one | what breaks if you use the obvious one |
|---|---|---|---|---|
| Real-time priority is set with `sched_setscheduler(**0**, …)` on the **main thread of the child**, before anything spawns | `sched_setscheduler(0, sched_rr, sched_param(priority))`, called from `run_audio_subprocess` **before** `_AudioSubprocess` is constructed | `audio_subprocess.py:385`, `426-430`, `351-392` | "applied to the subprocess's main thread BEFORE PortAudio's callback thread is spawned — children inherit the calling thread's scheduling class, so this single call covers the PortAudio callback, the asyncio loop, and `asyncio.to_thread` workers (the EOU detector worker included)." (`354-359`) | **This is the exact opposite of the motion side, and both are right.** `body-motion.md` 19.4 records that `sched_setscheduler(0, …)` is the *wrong* form there, because there the target is a thread that already exists. Here `0` means the calling thread and the whole point is **inheritance**, which only works if the call precedes every `Thread`/`to_thread`/PortAudio start. Move it after `_AudioSubprocess()` — the natural place, beside the other setup — and PortAudio's callback thread is created first and inherits `SCHED_OTHER`. Nothing logs. The symptom is `input_overflow` events under load, which reads as a hardware problem |
| The priority relation, not the numbers | audio `SCHED_RR 50` (`RRROBOT_AUDIO_RT_PRIORITY`), motion tick `SCHED_RR 40`, movement-sender none, ambient child `nice(10)` | `config.py:238`; `audio_subprocess.py:361-369`; motion side `body-motion.md` section 14 | "The motor tick thread runs at SCHED_RR 40 in the main process. Setting the audio subprocess at priority > 40 ensures the PortAudio callback wins when both want a core, which fixes the ~300 ms callback gaps we observed in the previous run that lost speech samples at the ALSA layer. The user explicitly chose 'audio wins over motor' — the cost is that EOU detector inference (200–400 ms on Pi 4) can preempt motor for the duration of one inference" (`361-369`) | Already a rule in `body-motion.md` section 14 (**audio outranks motion**); repeated here because the *call site* is on this side and the ordering is invisible from either file alone. The stated cost — EOU inference preempting the motor — **no longer applies**: the EOU detector does not load under cortex (`audio_subprocess.py:1564-1566`). The relation should be re-argued on a six-legged body where a dropped motion tick is not absorbed by a `DT_MAX` clamp |
| The failure is `logger.warning`, not debug, and names the capability | `except (OSError, PermissionError) as e: logger.warning("audio RT scheduling unavailable: %s (need CAP_SYS_NICE or run as root; falling back to SCHED_OTHER)", e)` | `audio_subprocess.py:387-392` | "Silent no-ops on platforms that don't support it… and when the process lacks `CAP_SYS_NICE` / root." (`371-373`) | The motion side's equivalent logs at **debug** (`body-motion.md` section 14) and that is recorded there as a fault. **The audio side got it right; carry the audio side's level.** `CAP_SYS_NICE` is set by a post-install step in `deploy_to_robot_mac.sh`, so a deploy that skipped `-SkipCap` produces a robot that sounds subtly worse and says so once, at warning, at boot |
| The child's environment is **copied explicitly and applied before the config import** | `for k, v in env.items(): os.environ[k] = v` as the first statement of `run_audio_subprocess`, then `from rrrobot.config import config` twenty lines later | `audio_subprocess.py:413-415`, `429` | "Env vars FIRST so config import below sees them." (`413`); "`env` is a dict of config keys… that the subprocess needs but doesn't share via inheritance under `spawn` start method." (`405-407`) | This is the **fix** for the fault `body-motion.md` 19.4 records on the camera side (config frozen at import from an environment that had not been loaded yet) and for the one results 38 C.3 hit (`BODY_CAMERA` read from a process environment the daemon did not set). Import `rrrobot.config` at module scope in the child — which is what every other module does — and the singleton freezes before this loop runs. **Under `spawn` the module is imported before `run_audio_subprocess` is called**, which is why the wake-name patterns are compiled in `__init__` and not at module scope (`audio_subprocess.py:78-83`) |
| The `spawn` context is explicit | `self._ctx = mp.get_context("spawn")` and every queue/value is created from `self._ctx` | `audio_bridge.py:127`, `154`, `160`, `165`, `171`, `178`, `185`, `338`, `341` | — no reason recorded at the call; the consequence is documented for the queues (below) | `mp.Queue()` / `mp.Value()` use the **default** start method, which on Linux is `fork`. Forking a process that already holds a live ALSA callback, GStreamer state and a SCHED_RR thread is the hazard `audio_ambient.py:506` names ("forking a multithreaded SCHED_RR process with a live ALSA callback is a glitch"). One un-prefixed `mp.` call is enough to mix contexts |
| Queues are created **just before spawn**, not in `__init__` | `self._cmd_q = self._ctx.Queue(maxsize=128)` / `self._evt_q = self._ctx.Queue(maxsize=512)` inside `_spawn_and_wait_ready` | `audio_bridge.py:338`, `341`, `128-135` | "Creating them here instead would leave their POSIX semaphores sitting in /dev/shm for several seconds while the rest of main init runs, during which the SDK's GStreamer init or another library can disrupt mp's resource_tracker daemon and cause it to unlink the sems prematurely. The child then fails pickle.load with FileNotFoundError on SemLock._rebuild. Creating queues just-in-time shrinks the window to ~ms." (`128-135`) | **Copy this exactly.** Creating the queues in `__init__` is the obvious, tidy form, and it produces a child that dies at unpickle with a `FileNotFoundError` naming a semaphore — a failure with no obvious connection to either audio or the SDK |
| The lock-free scalars are created in `__init__` **on purpose**, next to the queues that are not | `self._ctx.Value("d", 0.0, lock=False)` ×3 and `self._ctx.Value("b", …, lock=False)` ×3, all in `__init__` | `audio_bridge.py:154`, `160`, `165`, `171`, `178`, `185` | "Unlike the queues (semaphore-backed — see above), a lock-free raw value carries no semaphore for the resource tracker to race, so it's safe to create here rather than just-before-spawn." (`audio_bridge.py:150-153`); and "Created once and reused across subprocess restarts." (`147-148`) | The two halves of the same block follow opposite rules for a stated reason. Normalise them either way and you break one: move the values late and every toggle resets on respawn; move the queues early and you get the semaphore race |
| `lock=False`, justified per type | doubles: "an aligned-double store/load is atomic on the target platforms, so no lock is needed" (`audio_bridge.py:149-153`); flags: "A Value (not a command) so the state survives a subprocess crash+respawn — the same slot is re-passed at spawn" (`167-171`) | `audio_bridge.py:154-186`; readers `audio_subprocess.py:1806-1809`, `1824-1831`, `1811-1816` | quoted | Use a locked `Value` and every per-chunk read in `_mic_consumer` and `_amb_gated` takes a semaphore on the hot path. Use a **command** instead of a slot — the obvious "it's an event, send an event" — and the mute state is lost on respawn: the robot comes back **unmuted** after a crash |
| Every flag reader uses `getattr(self, …, None)` with a fail-open default | `v = getattr(self, "_beeps_enabled_value", None); return bool(v.value) if v is not None else True` | `audio_subprocess.py:1824-1831`, `1811-1816` | "Fail-OPEN: a missing slot (test harness / __new__) or unset value keeps beeps ON so the default behaviour is unchanged." (`1827-1829`) | The `getattr` exists because **every test builds the object with `__new__`** (section 18). Replace it with `self._beeps_enabled_value` and the whole gate suite fails on `AttributeError` — which is the honest answer, and is why the new app should inject these rather than reach for them |
| **The two clock domains, and the one place they meet** | `_amb_gated` uses `now` (event-loop time) for the TTS/mute branches and `time.time()` for the motion branch, in the same function | `audio_subprocess.py:1833-1864`, `1860-1863` | "⚠️ TIME-BASE SPLIT: `now` / `_tts_playback_until` / `_amb_tts_clear_t` are LOOP time; the motion value is WALL clock (`time.time()`, matching its writer) — reusing `now` on the motion branch would silently break it." (`1844-1846`) | The writer is `manager.py:980-984`'s `cb(time.time())` — the single clock-domain crossing `body-motion.md` 19.3 flags from the other side and could not verify. **This is the consumer, and it confirms it**: the motion stamp is wall clock because the audio process compares it against its own wall clock. Normalise either side to monotonic without the other and the gate either never fires or always does, by the machine's uptime offset. The same pairing appears in `_utt_rms_accumulate` (`audio_subprocess.py:2559-2560`) |
| The mute lookback measures **evictions**, not just fill | `if len(mute_lookback) >= mute_lookback.maxlen: mute_evictions += 1` before the append | `audio_subprocess.py:3213-3218` | "Track evictions to surface lost-audio risk. Deque at capacity → append drops the oldest." (`3214-3215`) | `deque(maxlen=N).append` drops silently. Counting the drop *before* it happens is the only way to know. Dead path today (section 6) but the pattern is the one every bounded buffer in the new app needs |
| The ambient tap advances its sequence on **gated** chunks too | `self._amb_src_seq = (self._amb_src_seq + 1) & 0xFFFFFFFF` before the gate test, and `note_gated(reason)` when gated | `audio_subprocess.py:3141-3155`, `3135-3140` | "`src_seq` advances on EVERY chunk — gated ones included — so a consecutive-slot Δ≠1 tells the sidecar 'gate gap OR ring drop here' (one stamp, both causes)." (`3135-3138`) | Advance it only on written chunks — the obvious meaning of a sequence number — and a consumer cannot distinguish "we chose not to write" from "the ring dropped it". The tap is also wrapped so that any fault disables the tap and never the mic: "the mic path is sacred" (`3153`) |

### 19.5 The sfx banks and the DoA device

| what | the exact call | file:line | why this form and not the obvious one | what breaks if you use the obvious one |
|---|---|---|---|---|
| The DoA device's presence is tested on a **private SDK attribute** after construction | `self._doa = AudioDoA()` then `if self._doa._respeaker is None: … self._doa = None` | `audio_subprocess.py:1484-1487`, `1485` | — no reason recorded — | `AudioDoA()` evidently **does not raise** when no ReSpeaker is present; it constructs with `_respeaker = None`. So the obvious `try: AudioDoA() except: no DoA` silently yields a live-looking object whose `get_DoA()` will fail on every 10 Hz poll, 36,000 debug lines an hour, and `doa_angle_rad` always `None` with nothing saying why. **The private attribute is the only presence signal the code has.** For the new app: call `get_DoA()` once at init and treat a failure as absence — a public test with the same meaning (*inferred*: I did not read the SDK; `reachy_mini` is not installed on gx10-1. See 19.7) |
| The DoA read is `to_thread`, never inline | `reading = await asyncio.to_thread(self._doa.get_DoA)` | `audio_subprocess.py:1757` | "Off-thread because `_respeaker.read()` is a blocking USB-HID call — typically <5 ms but can spike." (`1755-1756`) | Call it inline in the poll loop — it is only 5 ms — and a USB-HID spike blocks the event loop that is also draining the mic queue and feeding the STT socket. At 10 Hz the exposure is ten times a second, for the life of the process |
| The DoA poll task is only created when the device exists | `if self._doa is not None: tasks.append(asyncio.create_task(self._doa_poll_loop(), …))` — and `_doa_poll_loop` **also** returns immediately on `None` | `audio_subprocess.py:1671-1674`, `1751-1752` | — no reason recorded — | Belt and braces, and both halves earn their place: the task guard keeps a no-op task out of the cancel list at teardown (Part B is timing that), the in-function guard survives a `_doa` that is cleared later by `_teardown` (`1728-1730`) |
| The sfx banks are rendered **after** the env copy and **before** the sockets | `from rrrobot.audio import filler_sounds; self._filler_bank = filler_sounds.build_bank()` … at `audio_subprocess.py:1493-1507`, with the import local to `run()` | `audio_subprocess.py:1493-1507`; `filler_sounds.py:35`, `44` | "Pure numpy — building all variants together costs <50 ms" (`1493-1494`); `_VOL` is read at module import (`filler_sounds.py:40-43`) | `filler_sounds` reads `config.BEEP_VOLUME_SCALE` **at module import** (`filler_sounds.py:44`). Import it at the top of `audio_subprocess.py` — the obvious place — and under `spawn` the module is imported before `run_audio_subprocess` applies the forwarded env, so every volume scale silently takes its code default. Same family as the `_camera_override` import-order fault in `body-motion.md` 19.4, in the same process, avoided by keeping the import inside the function |
| The tool-chirp payload is decoded with an explicit `<`-endian struct and an offset, not `np.frombuffer(raw)` | `(nclips,) = struct.unpack_from("<I", raw, 0)` / `lens = struct.unpack_from("<%dI" % nclips, raw, off)` / `np.frombuffer(raw, dtype="<i2", offset=off)` | `filler_sounds.py:944-958` | — no reason recorded — | Every width and endianness is pinned, and the sample offset is computed from the header rather than assumed. Drop the `<` — the obvious simplification, since the build host is little-endian — and the clips decode as noise on any other host, at 16-bit magnitudes, through the speaker. The `/ 32767.0` (not 32768) is also deliberate for a clip normalised to full scale |
| `pick()` never raises on an empty bank | `if not bank: return np.zeros(0, dtype=np.float32)` | `filler_sounds.py:130-138` | — no reason recorded — | Every caller then checks `if clip.size == 0: return` (`audio_subprocess.py:2842-2843`, `2863-2864`, `2450-2451`). Raise instead and a bank that failed to render takes down the interrupt path, the VAD-retract path and the thinking loop — three synchronous call sites with no handler |

### 19.6 The three most likely to produce a window-1 in Part D

Out of the 48 items above, these three have window 1's signature: **a healthy-looking system
doing nothing, or doing the wrong thing, with no error anywhere.**

**1. The `error` frame on the new single duplex socket (19.3 / section 7,
`cortex_client.py:268-272` vs `571-573`).** Today there are two sockets and the `error` handler
is written once per socket: on STT it is **fatal** — put a `RuntimeError` in the inbox and
`return`, which via the `finally` posts `_CLOSED` and triggers a full reconnect — and on TTS it
is a `break` that ends one run. **No code anywhere reads a `code` field.** The discrimination
the brief asks for does not exist as data; it exists only as "which socket did this arrive on",
and Part D.2 deletes that distinction by design. Collapse the two and the first TTS-side error
of the session — an unsynthesisable clause, a backend hiccup, a cancel race — tears down the
STT session, renumbers the diarizer's speakers with a fresh `speaker_epoch` (section 7's
keepalive reason), and the robot goes deaf mid-conversation while every surface says the socket
reconnected fine. This is the one item where the old code has **nothing to carry** and a
reimplementation that ports the handler verbatim gets the worst of both.

**2. The STT reconnect storm, on the close path rather than the connect path (19.3,
`audio_subprocess.py:4446-4475`).** The 2 s backoff is inside `except`. A gateway that accepts
and then immediately closes — precisely what `engine_unavailable` does — takes the `try`
branch, `return`s with no delay, and the consumer loop reconnects at handshake speed. Results
34 D measured 47 reopens 64 ms apart and put the damper on the gateway *because the body had
none*; the brief's requirement that "the 64 ms reopen storm cannot recur from the body's side"
is therefore **not** satisfied by lifting this function — it is satisfied by moving the delay
out of the `except` and onto the *close*, with the success-reset that D.3 already specifies.
And the symptom, from the body, is a log line that says "Scribe WS reconnected" 15 times a
second, which reads as recovery.

**3. The playback position that is an app-buffer depth (section 5,
`audio_subprocess.py:688-699` and `944-947`).** `pushed_samples − buffered_samples` counts a
sample as *played* the moment PortAudio's callback copies it out of the deque — while it is
still in PortAudio's ring and the **256 ms** ALSA dmix buffer section 3 patched in. The app's
own estimate of that gap, `_SPEAKER_PIPELINE_LATENCY_S = 0.050`, is ~5× low **and is applied to
a different consumer** (`_audio_lag_seconds`, `4481-4497`) and never to the progress path. Part
D.3's `playback` frame, Part E's "the echo check is a playback-position check" and Part E's
"the barge-in trigger is Silero onset during playback plus the playback position" all read this
number. Lift it as written and the gateway believes the robot has said roughly a quarter-second
more than it has: the echo check suppresses words the user has not heard yet, the barge-in gate
treats the robot's own tail as already finished, and the reconciliation directive tells the
brain the user heard something they did not. Every symptom is a *judgement* error, not a
failure — nothing logs, nothing counts, and it will be chased in the gate thresholds. **The fix
is already argued for, on the mic, twenty lines up the same file** (`io.py:110-116`): take the
position from the callback's `time_info`, as `MicStream` already does for capture.

Runners-up, for completeness: the post-`write()` re-check-and-re-clear in the drain loop (19.2,
`audio_subprocess.py:888-905`) — a barge-in that half-works, which reads as a gateway fault;
and the `env`-before-`config`-import ordering (19.4, `audio_subprocess.py:413-415`) — the same
fault that cost results 38 window 1, avoided here by exactly one line's placement.

### 19.7 What is inferred rather than verified

Everything above is read from the files except these. A guess presented as plumbing is worse
than an omission, because it gets copied.

| the claim | what I actually verified | what I did not |
|---|---|---|
| The 47 reopens 64 ms apart in results 34 D came from `_reconnect_scribe`'s success path (19.3, 19.6 item 2) | the code path itself: the `return` on success with no delay (`audio_subprocess.py:4464-4468`), the `finally: await inbox.put(_CLOSED)` that re-arms it (`cortex_client.py:281-282`), and the consumer loop that closes the cycle (`3592-3602`). Also that results 34 D.3 records "47 reopens, 64 ms apart, 2.944 s" and "47 *different* `VoiceSession`s" | **which Pi code path produced them.** Per-run `CortexTtsSession._ensure_open` is the other candidate. I did not read the gateway-side capture or any Pi journal. **The mechanism is verified; the attribution is inference** |
| `AudioDoA()` does not raise when no ReSpeaker is present (19.5) | that the code constructs it and *then* tests `_respeaker is None` (`audio_subprocess.py:1484-1487`), which only makes sense if construction succeeds without a device | **the SDK.** `reachy_mini` is **not installed on gx10-1** and the robot was not touched. The deduction from the code's shape is strong; the SDK's behaviour is not observed |
| The hexapod's microphone array exposes DoA at all (section 15) | that **RRRobot's** body does, via a ReSpeaker over USB-HID, and exactly how it is read | **the hexapod's hardware.** Part D.7 says "read from the device on the Pi" — that read is a Pi step, not a gx10-1 one, and this document cannot answer it |
| The echo check is inert in driven mode (section 17) | that `_current_tts_text` is filled only from `CmdSpeakSequence` `TextSegment`s (`audio_subprocess.py:2118-2131`) and that driven mode stops the *session* from sending text (`cortex_client.py:342-344`) | **whether the coordinator still emits `CmdSpeakSequence` text in driven mode, and what `TTS_DRIVEN_BY_GATEWAY` is set to on the robot.** The live `.env` is gitignored and on the Pi. The default is `false` (`config.py:44`); REWRITE-PLAN 5.2 and the `487a4db` commit subject say the driven path is the direction. **Treat "which mode the robot is in right now" as unknown** |
| The firmware AEC is effective on this robot (section 6) | that the probe exists, what it measures, and the interpretation ladder it documents (`spike_alsa_aec.py:25-45`) | **any measured EBR number.** No result is recorded in the tree. Three separate comments assert "AEC handles speaker bleed" as settled; the only supporting artefact is an unrun script with a threshold table |
| The 256 ms dmix buffer is live on the robot (sections 3, 5, 19.6 item 3) | the patch script, its values (`patch_asoundrc.py:54-55`), and that it is invoked by `apply_asoundrc_patch.bat` | **the robot's `/etc/asound.conf`.** The robot was not touched. The patch is idempotent and applied out of band, so it may have been reverted, or the SDK's `write_asoundrc_to_home` may have overwritten it since. **Read the file on the Pi before trusting the number**; and note that if it is *not* applied, the `50 ms` constant is closer to right and the rest of item 3 changes magnitude, not direction |
| `robot/tests/` is runnable (section 18) | that every test builds `_AudioSubprocess` via `__new__`, that `audio/io.py` is imported only inside `run()`, that three files stub `librosa`/`fastrtc`/`dotenv` in `sys.modules`, and that no CI config, `conftest.py`, `pytest.ini` or `[tool.pytest]` exists | **that they pass.** I did not run them: the brief forbids whole-tree pytest and running them would write `__pycache__` into Ryan's read-only repo |
| `_TTS_PROGRESS_CHARS_PER_SEC = 17.0` is "a little above a natural English pace" | the constant and the comment (`audio_subprocess.py:138-148`) | nothing — quoted as the comment says it. Listed because the *derivation* of 17 is not recorded anywhere and the value is about to be dropped |

Confirmed on the device 2026-09-19 22:03Z (gx10-1, read-only over ssh, a single
`cat`): there is no `/etc/asound.conf`; the live file is `~/.asoundrc`
and it carries `pcm.reachymini_audio_sink { type dmix; slave { pcm
"hw:0,0"; channels 2; period_size 1024; buffer_size 4096; rate 16000 } }`,
so 64 ms per period and a 256 ms ring, the patch from
`robot/tools/patch_asoundrc.py:54-55` in effect rather than overwritten
by the SDK; the shell opens that device (`body/src/body/shell/audio.py:
2070`, `speaker_device = "reachymini_audio_sink"`), while `pcm.!default`
is plain `hw:0,0` with no dmix. So the post-`samples_out` tail is
bounded 64 to 256 ms from the device's own configuration; it is still
unmeasured, since 256 ms is the ring's capacity rather than a fixed
latency and nothing observes how much sits ahead of the first speech
sample; the app's `_SPEAKER_PIPELINE_LATENCY_S = 0.050` is inconsistent
with it by 1.3x to 5x (results 50, task 50). A loopback or microphone
capture of the speaker against the brain's first_audio is the
measurement that closes it.

### 19.8 Two honest notes

**`audio/head_wobbler.py` yielded almost nothing for this section.** It is one thread, one
lock, one callback out; the only plumbing facts are that `feed()` is called from the asyncio
thread while `_run_loop` runs on its own (`head_wobbler.py:105`, called from
`audio_subprocess.py:915`), that `_last_feed_time` and `_is_speaking` are written across that
boundary **without** the lock that guards the buffer (`head_wobbler.py:153-154` vs `143-151`),
and that the whole thing can be lifted as-is because its output is one float into a lock-free
`mp.Value` whose contract `body-motion.md` 19.3 already records from the motion side. That is a
real answer, not a gap.

**`voice/vad.py`, `voice/prefix_pad.py`, `voice/clause_chunking.py`, `voice/volume_gate.py` and
`voice/turn_route.py` yielded nothing at all.** They are pure functions and injected state — no
I/O, no clock of their own, no shared state — which is why section 18's tests cover them
completely. `vad.py` has one dependency worth naming (`librosa.resample` at `voice/vad.py:117-121`,
reached only when the input rate is not 16 kHz — i.e. never, at `io.py:52`'s blocksize), and one
device-shaped fact that is a rule, not plumbing: `SILERO_WINDOW_SAMPLES = 512` is why
`DEFAULT_BLOCKSIZE` is 512.

---

## 20. Already broken on the robot today

Two findings that are live faults rather than port notes, both provable from the code alone.
Neither was observed on the robot — **the robot was not touched** — so each says exactly what
was read.

**20.1 The `mute` frame does not stop audio leaving the Pi.** Under cortex STT — which is
pinned on (`audio_subprocess.py:1519`) — the mic consumer's send path is
`audio_subprocess.py:3490-3504`, and it checks neither `_is_mic_muted()` nor
`_should_send_to_scribe()`. The gated path (`3505-3515`) sits **after** an unconditional
`continue` at `3504`. What mute does today is suppress `EvtUserSpeechStarted` (`3399-3400`) and
drop every arriving transcript at the door (`3606-3613`). So while the console mute is on, the
Pi continues to stream **31.25 chunks of 512 int16 samples per second — 32 kB/s, 1.9 MB/minute
of the room's audio** — to the gateway, which transcribes it and diarizes it; the body then
throws the text away. Three docstrings assert the opposite: "pause/resume speech transcription
in the audio subprocess" (`audio_bridge.py:255-256`), "the subprocess drops mic audio before
the STT uplink… nothing leaves the device" (`audio_bridge.py:168-171`), and "Two gates, both
dropping audio BEFORE it leaves the device" (`audio_subprocess.py:1869`). The fix is one line —
the same `if self._is_mic_muted(): continue` the dead branch already has — and it belongs in
Part D.2 regardless of what else changes, because a mute control that does not mute is the kind
of claim a person relies on.

*Caveat, stated plainly:* this is read from the code, not measured on the wire. Confirming it
needs one look at the gateway's own ingest counters while the console mute is on — a
gx10-1-side read, no Pi contact — and that is worth doing in Part D's first window.

**20.2 Eight fire-and-forget `asyncio.create_task` calls in the audio subprocess keep no
reference to the task.** `audio_subprocess.py:1568`, `1578`, `2094`, `2208`, `2310`, `2821`,
`2847`, `2865` (found with `grep -n "asyncio.create_task(" audio_subprocess.py | grep -v "= asyncio.create_task\|tasks.append\|self\._.*= asyncio"`,
run 2026-09-15; the other six sites in that file all store or append their task).
CPython's event loop holds only a **weak**
reference to a task, and the documented consequence is that a task may be garbage-collected
mid-execution; the standard-library guidance is to keep a strong reference. Three of these
matter:

- **`1578`** — `_start_mic_and_signal_ready(ok=True)`. If collected, **the microphone never
  starts** and `EvtBackgroundLoadComplete` never fires. The subprocess logs "Audio subprocess
  ready" (`1607-1609`) and every surface looks healthy. This is window 1's shape exactly.
- **`2094`** — `sess.end()`, the whole end-of-utterance flush. If collected, `EvtTtsFinished`
  never fires and the coordinator never leaves SPEAKING, so the next final is treated as a
  barge-in for ever.
- **`2208`/`2821`** — `sess.abort()`. If collected, `tts_cancel` is never sent and the gateway
  keeps synthesising a cancelled reply.

**The correct idiom is already written, one file over.**
`AudioCoordinator._spawn_action_task` (`audio_coordinator.py:1181-1187`) does exactly the right
thing — "Schedule a body-action dispatch as a tracked background task. Adds to `_action_tasks`
and auto-removes on completion so the set stays bounded": `self._action_tasks.add(task)` then
`task.add_done_callback(self._action_tasks.discard)`. The audio subprocess has no equivalent;
it stores long-lived tasks individually (`tasks = [...]` at `1637-1646`, and
`self._end_watchdog` / `self._reader_task` / `self._audio_task` / `self._prewarm_cleanup_task`)
and lets the short-lived ones go. **Lift `_spawn_action_task`'s three lines into the body's
audio module and route every fire-and-forget through it**, rather than lifting the bare
`create_task` calls.

*Marked as risk, not as observation:* I have not seen one of these collected on the robot, and
in practice a task with a scheduled callback is usually reachable from the loop's ready queue.
But this is a hazard the language documents, on nine call sites, three of which fail silently
and totally — and it is precisely the class the motion extraction found (`body-motion.md` 19.6:
"a healthy-looking system doing nothing").

---

## 21. The card's two gains: the VAD depends on an absolute level, and nothing read it

Added **2026-09-17** (task 40 Part B3) from two live faults on one card, both
provable from the record and one of them measured on Ryan's voice. This section is a
**rule**, not plumbing: it is a value, the reason it has that value, and the symptom
that appears when it does not.

### 21.1 The card, read and not assumed

`amixer` on the Pi, **2026-09-17T08:54:05+01:00 = 07:54:05Z** (the Pi runs BST; that is
one hour ahead of every GX10 stamp beside it):

    numid=5,iface=MIXER,name='PCM Playback Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60
      | dBminmax-min=-60.00dB,max=0.00dB
    numid=10,iface=MIXER,name='Headset Capture Volume'
      ; type=INTEGER,access=rw---R--,values=2,min=0,max=60,step=0
      : values=60,60
      | dBminmax-min=-60.00dB,max=0.00dB

    card 0: USB-Audio - Reachy Mini Audio (Pollen Robotics, usb-fe9c0000.xhci-1.1)

**Two controls and no others.** `~/.asoundrc` is `default = type hw`, sink `dmix`,
source `dsnoop`, and there is **no softvol and no `control` line** anywhere in it or in
`/etc/asound.conf`. dmix and dsnoop mix and split; neither scales. So the only gain
between the app and the air is the card's own USB Audio Class feature unit, one per
direction, identical in kind and range — INTEGER 0..60 mapping linearly to −60.00 dB
.. 0.00 dB, one decibel a step. It applies **in the device**, so it takes effect
immediately on a stream that is already open, in both directions, and there is no
open-time code path for a volume to be baked into.

### 21.2 Section 2's row about these controls is wrong, and this is the correction

`config.py:241-250` says of `MIC_GAIN`: *"This is the only working mic-level control on
this robot: the USB audio card's ALSA mixer controls are decorative and the daemon's
PipeWire-based volume UI acts on an empty audio graph."* Section 2 carried that forward
as *"a hardware fact about this robot, not a value"*.

**It is refuted by measurement.** Results 40, on Ryan's own voice in his own room, ten
minutes before and two minutes after moving `numid=10` from 0 to 60:

| | loudest 1 s window | peak of 32768 |
|---|---|---|
| capture at 0 (−60.00 dB) | rms 0.00024, **−72.6 dBFS** | **33** |
| capture at 60 (0.00 dB) | rms 0.19975, **−14.0 dBFS** | 32768 |

**Peak ratio 992.9× = 59.9 dB, against a control that moved sixty.** The controls are
not decorative. The belief that they were is why no component in `brain/`, `body/` or
`perception/` ever read one, and why the fault below was invisible for about seven
hours; the quote stays in section 2 because the old code really does say it, and this
row is what a reader must read next to it.

### 21.3 THE RULE: a capture gain below the baseline silences the VAD and nothing else

**Silero's threshold is absolute** (`VAD_THRESHOLD = 0.5` on the model's own
probability, `gateway_voice/turn_end.py`, rules section 3) **while STT normalises.** Of
the two consumers of one audio stream, only one degrades with level. So a capture gain
at the bottom of its range produces this and only this:

| what you see | what it means |
|---|---|
| turns end by **`partial_stall`** and never by **`silence:N`** | the VAD produced no `speech_end`; path 5 is catching the utterance from STT's partials alone |
| STT keeps working — partials, finals, sensible text | it normalises, so it is blind to the level that blinded the VAD |
| `speech_dropped` zero, every gate row `admit: 1` | nothing was heard and refused |
| the mic path healthy: bytes rising, `blocks_dropped_full 0`, `muted false` | the stream is open and carrying audio, at the wrong level |
| the person says **"it does not pick up my subsequent speech"**, intermittently | loud close speech can still cross 0.5 at −60 dB; ordinary speech across a room cannot |

**The symptom is turns ending only by stall, and it is the whole signature.** Every
other instrument on both sides reads healthy, which is why it took a person six hours
to find and not a check.

### 21.4 The two instances, dated and attributed

The daemon's access log carries both, **two seconds apart, one dashboard session at
`10.0.0.32`** — a machine on Ryan's LAN, not gx10-1, which appears in the same log as
`192.168.88.1`:

    2026-09-15T20:44:25Z  10.0.0.32  POST /api/volume/set              200   ← the speaker
    2026-09-15T20:44:27Z  10.0.0.32  POST /api/volume/microphone/set   200   ← the microphone
    2026-09-16T04:17:21Z  10.0.0.32  POST /api/volume/microphone/set   200   ← the restore
    2026-09-17T07:44:35Z / 07:44:51Z / 07:44:53Z   POST /api/volume/set  200 ← Ryan's own restore

* **Capture**, `numid=10` to 0 of 60 (−60.00 dB, the control's **floor**, not an
  attenuation). The VAD produced no event after 2026-09-15T21:50:41Z; in the six hours
  from 22:00 to 03:00 there were **0 `silence` ends and 43 `partial_stall`**. Ryan
  reported the robot "deaf for tens of minutes". First `silence:` end after the
  restore: **2026-09-16T04:23:39Z**, six and a half hours later.
* **Playback**, `numid=5` to 47 of 60 (−13.00 dB). **It sat in the same two lines of
  the same log, unread, for two days**, until Ryan said the robot sounded quieter. He
  restored it himself.

`/var/lib/alsa/asound.state` of 2026-09-09 saves **60/60, dbvalue 0** for both; the old
app's hardware audit records *"ALSA capture pinned at max… Quiet-room ambient peak RMS
≈ 70–290"* (`RRRobot/robot/docs/audio-hallucination-filtering.md:1673`, 2026-06-10),
and the ambient probe taken during the fault measured **12**.

*Two things that fit and are not shown, labelled as such.* (a) 70–290 at 0 dB and 12 at
−60 dB is not a factor of a thousand, so the bottom of this control's range is
dominated by the converter's own noise floor and **the two ambient numbers do not
define a line to interpolate on**. (b) Why the VAD went on working for the 66 minutes
between 20:44:27 and 21:50:41 is unproved: 21:49–21:50 was results 39 F.2, Ryan
speaking close and deliberately to a script, and loud close speech can cross 0.5 at −60
dB where ordinary speech across the room cannot. **Nothing measured the level in that
hour.** An earlier reading — that the gain applied only to the next stream opened — is
**refuted** by 21.1: these are controls on the card, not on the stream.

### 21.5 The baseline, and why it is a floor and not a value

The shell reads both controls at start through `amixer` and holds each at a **floor**:
below it the control is raised and the shell reports what it found, at or above it the
control is left alone (`body/src/body/shell/mixer.py`, `/status` → `gains`).

| control | floor | in dB | basis | why |
|---|---|---|---|---|
| `numid=10 'Headset Capture Volume'` | **60** of 60 | 0.00 dB | **measurement** | The only two points on the record are the endpoints: 60 works (three `silence:0.35` ends at 04:23:39–04:24:15Z on 2026-09-16), 0 is silent for seven hours. The old app ran pinned at max for its whole life and `asound.state` saves 60. Nothing between has ever been measured, so **60 is the only value proved sufficient and is not a demonstrated minimum** |
| `numid=5 'PCM Playback Volume'` | **0** of 60 | — | **judgement** | 0 is the control's own minimum, so this floor never raises anything: playback is read and reported, never asserted. A quiet robot is **audible** — Ryan noticed 13 dB himself — where a quiet microphone is silent and cost six hours; and he demonstrably drives this dial, so a floor would fight him on the one control he uses |

**Why a floor at all rather than the eyes' known-state assert.** The eyes' rule
(results 38 F.28) is *a known state on start, never inherited*, and its obvious reading
here is "set both controls to a fixed value every start". That is wrong in this
project, for a reason this project has already written down: **a restart is a publish**
(CLAUDE.md), and restarts are frequent. A hardcoded value would overwrite Ryan's dial
on every publish, and the robot's volume would become a function of how recently
something restarted. A floor keeps his intent wherever he plausibly has one and still
makes the silent-deafness fault impossible, because the fault was the control at the
**bottom of its range**, not at a value anyone chose.

Both floors are config keys — `BODY_CAPTURE_GAIN_FLOOR`, `BODY_PLAYBACK_GAIN_FLOOR` —
so changing one is an `.env` line and not a redeploy. **What the capture floor costs,
said out loud:** the dashboard's microphone slider does not survive a restart below
100; the shell raises it back.

**The measurement that would let the capture floor come down** is a sweep of `numid=10`
against VAD events on one voice in one room. It is a window on the robot and it has not
been run.

### 21.6 The instrument, so the next drift is a number

`GET /health` → `voice.vad_per_turn` on the brain carries **VAD events per turn**
(`brain/src/brain/gateway_voice/vadratio.py`). Healthy is about **2.0** — a
`speech_start` and a `speech_end` for each turn. The fault above reads **0.0** with
`turns` still climbing and `reasons.partial_stall` taking every one of them. `null`
means no turn has ended yet on this process, which is not the same as zero and is the
reading a fresh brain gives.

This exists because the only instrument that caught either instance was **a person
asking "is it hearing me now"**, once after six hours and once after two days.

---

## 22. Emotion tags fire on the AUDIO position, never on the text — 2026-09-18

**Carried from the old app, which the v2 tap regressed because this rule was never written down.**

| rule | value | source | why |
|---|---|---|---|
| an `[EMOTION:x]` tag is a **mark**, not a dispatch | the tag becomes a positioned segment and does **nothing** on arrival | `RRRobot/robot/src/rrrobot/audio_segments.py:76-79` | the text arrives seconds before the sound; dispatching on arrival plays the face against silence |
| it fires when **playback reaches its offset** | `played = max(0, pushed_samples − speaker.buffered_samples)`, checked per drained chunk | `audio_subprocess.py:669-677`, gate `:684-713`, driver `:911` | the only quantity that tracks what a person actually hears; it survives any latency upstream of the speaker |
| **do not** split the utterance and resynthesize per tag | rejected explicitly, in favour of offset timing | `audio_subprocess.py:557-565` | splitting changes the prosody and adds a synthesis boundary at every tag; the offset costs nothing |

### The regression, dated

**Ryan, 2026-09-18**: *"it's critical that the emotions play at the exact point in the audio where
the tags appear, no matter what other pipeline mechanics are causing dynamic latency"* — and
separately, *"I also am seeing the emotion animations play several seconds before audio is even
first heard at all."*

**He was describing a regression, and he identified it from the symptom alone.** The v2 emotion tap
(`brain/src/brain/body/emotion.py`, wired `brain/src/brain/app.py:1506`) fires on the **reply text**.
With the thinking-filler unflushed ahead of speech in the same FIFO, the face moves while the
speaker is still draining blips.

**Why nothing caught it**: this rule existed only in the old app's code. **An unwritten rule cannot
be violated, only forgotten** — the port carried the tag syntax, the emotion specs and the
intensity, and dropped the one thing that made them land in the right place. It is written here so
the next port cannot drop it silently.

**The restoration** is designed at `docs/results/44-speech-latency.md`: an additive
`anchor_samples` field on the `emotion` frame (contract v2 §4.12), computed by the tap from
`VoiceSession._pcm_bytes` at each clause's first PCM, and applied by the shell against the device
position it already publishes. **A tag at offset 0 then fires at the first audible sample, so the
early-emote symptom ends by construction rather than by tuning a delay.**

**The trap to carry with it**: on a barge-cancel the device position stops advancing, so queued
emotes past the cut hang for ever — **and while the filler remains unflushed the shared FIFO keeps
the position moving, so a queued emote can fire against the wrong audio.** The run's queue is
dropped in `_cancel_run` and the drops are counted.

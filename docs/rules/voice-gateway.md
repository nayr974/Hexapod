# Voice gateway: extracted rules and constants

Source: `C:\Repos\RRRobot` at `main` (read 2026-09-05). Paths are relative to that repo.
Line numbers are from the files as read. Dates come from code comments or the
introducing commit (`git log -S`). "reason not recorded" means neither the comment nor
the commit body gives a reason for the specific value. Git history starts 2026-06-09
(`8cd60b7 Initial commit`); anything already present there has no earlier trace.

Port note vocabulary: **carry** (verbatim), **re-derive** (keep the rule, re-measure or
re-implement the value), **drop** (not carried).

Cortex config values are `os.environ` reads with a code default. The production `cortex/.env`
lives on the Mac that runs Cortex and on the robot, not in the repository checkout this was
extracted from, so no live value here was read from it; the one live override that is
documented is `VAD_MIN_SILENCE_S=0.35` (`cortex/DEPLOY.md:151`). Ryan notes that dead code and
stale comments in this project can mislead; every "reason" below is what the source says, not
necessarily what runs.

---

## 1. Turn-end paths

Owner: `cortex/app/realtime.py` (`RealtimeSession`). Every path ends in `_finalize(reason)`,
which sends `{commit}` to the STT engine exactly once per turn (`committing` latch,
`realtime.py:245-260`). The engine emits `{final}` only in reply to `{commit}`
(`realtime.py:11-13`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Path 1: Silero `speech_end` asks the L2 endpointer | `speech_end` -> `_on_pause()` -> `ep.complete(turn_buf, engine_eou)`; complete -> finalize `"silence:0.60"`, else arm fallback | `realtime.py:493-494`, `235-243` | "cortex is the endpointer of record (DESIGN §5.4, §6)" (`realtime.py:3`, 2026-06-24 `99dea5d`) | carry: the gateway stays the single endpointer |
| `VAD_MIN_SILENCE_S` (Silero trailing gap that yields `speech_end`) | code default `0.60`; live `.env` `0.35` | `cortex/app/config.py:92`; `vad.py:103-107`; `DEPLOY.md:151` | "this gap is the ONLY thing keeping a mid-utterance THINKING PAUSE from being cut … The 0.60 code default is conservative; the deployment runs 0.35 via .env — a deliberate snappiness choice that accepts the miscut risk" (`config.py:84-91`, 2026-06-25 `42b8466`) | re-derive: the plan's "VAD speech end" path has no meaning without this number; measure on the new STT's EOU timing |
| `VAD_MIN_TURN_S` (min-turn guard on path 1) | `0.45` s of voiced audio | `config.py:109`; `turn_detector.py:46-55`; `realtime.py:45-46` | "a soft first word + a brief thinking-pause ("It's… off on purpose") commits as its own sub-second turn, which the offline rescorer commonly decodes to empty and drops" (`config.py:102-108`, 2026-06-28 `edf3a42`) | carry: guard is cheap and independent of engine |
| `SilenceEndpointer.complete` confidences | `<EOU>` -> `(True, 0.9)`; too short and no EOU -> `(False, 0.6)`; else `(True, 0.6)` | `turn_detector.py:50-55` | "learned <EOU> is authoritative, even on a short turn" (`turn_detector.py:52`, 2026-06-28) | carry: values are only log labels |
| `turn_buf` reset on `speech_start` | pre-onset silence dropped so the min-turn guard measures voiced span | `realtime.py:484-488` | "accumulated buffered silence … falsely cleared the guard → orphaned a short leading word … (Review 2026-06-30, finding #1.)" | carry |
| Path 2: engine `eou_hint` with grace window | on `{eou_hint}` set `engine_eou=True`; arm `EOU_GRACE_S` once per pause; on expiry `_commit_on_eou()` (no VAD: finalize `"engine_eou"`; VAD: `_on_pause(engine_hint=True)`) | `realtime.py:538-552`, `196-233` | "The engine votes <EOU> on mid-utterance syntactic completions ("I want to test." …pause… "the barge-in logic") as often as at real turn ends" (`config.py:133-145`, Phase A2 2026-07-09 `127b87b`) | carry: rule is engine-agnostic; task 04 says the only learned EOU on the box fires after end of speech, so re-test whether grace still buys anything |
| `EOU_GRACE_S` | `0.35` s; `<=0` = pre-A2 immediate commit | `config.py:145` | mechanism recorded (above); numeric value: reason not recorded | re-derive |
| Grace cancelled by word growth only | `_note_partial` cancels grace when the high-water word count rises; VAD events never touch it | `realtime.py:160-172`, `202-208` | "a new word means the user kept talking, so the continuation joins THIS turn" (`realtime.py:164-166`, 2026-07-09) | carry |
| Path 3a: 2.0 s max silence, fallback timer | incomplete pause arms `call_later(TURN_MAX_SILENCE_S)` -> finalize `"fallback_timer"`; cancelled on `speech_start` | `realtime.py:147-153`, `243`, `489` | "mid-utterance pause — keep listening, force-end on timeout" (`realtime.py:243`, 2026-06-24) | carry |
| Path 3b: 2.0 s max silence, VAD weak-run backstop | while triggered, frames with `prob < VAD_STRONG_THRESHOLD` accumulate; at `max_silence_samples` emit `turn_timeout` -> finalize `"max_silence"` | `vad.py:112-120`; `realtime.py:495-496` | "near-threshold breath/noise can't make a turn hang" (`config.py:94-97`, 2026-06-25 `256584e`) | carry both 3a and 3b: same constant, two mechanisms |
| `TURN_MAX_SILENCE_S` | `2.0` s | `config.py:115` | mechanism recorded; numeric value: reason not recorded | re-derive |
| `VAD_STRONG_THRESHOLD` | `0.70` | `config.py:97` | "Speech at/above this resets the backstop (real speech never trips it)" (`config.py:94-96`, 2026-06-25) | carry |
| Path 4: 12 s max speech | `_trigger_run >= max_turn_samples` -> `turn_timeout` -> finalize `"max_silence"` (same reason string as 3b) | `vad.py:126-131`; `realtime.py:495-496` | "audio that stays at/above [strong] (the robot's own TTS echo not removed by AEC, room music, a constant tone) would otherwise keep the VAD `_triggered` forever … the session goes permanently deaf after one turn" (`config.py:116-121`, 2026-06-25 `256584e`) | carry the rule; fix the reason label |
| `TURN_MAX_SPEECH_S` | `12.0` s; `0` = off | `config.py:122` | numeric value: reason not recorded (commit `256584e` is titled "fixes", no body) | re-derive |
| Path 5: 2.0 s partial stall | timer re-armed on each word-growth partial; expiry with non-empty `latest_text` -> finalize `"partial_stall"` directly (skips endpointer) | `realtime.py:173-194` | "Room music / AC hum flicker cortex's Silero, and every VAD-STATE backstop is defeated by the resulting speech_start churn … utterances merge into one 20s+ turn" (`03e95d4`, 2026-07-08) | carry: the only flicker-immune path |
| `TURN_MAX_PARTIAL_STALL_S` | `2.0` s; `0` = off | `config.py:132` | "Longer than VAD_MIN_SILENCE_S so the clean VAD path still wins normal turns" (`config.py:130-131`, 2026-07-08) | re-derive against the new STT's partial cadence |
| Empty-turn guard on stall | stall never commits when `latest_text` is blank | `realtime.py:190-191` | "never commit an empty turn from pure noise" (`realtime.py:184-185`, 2026-07-08) | carry |
| Path 6: client `{commit}` | finalize `"client_commit"` | `realtime.py:506-507` | none given; the Pi never sends it under cortex (`robot/src/rrrobot/voice/cortex_client.py:15-17`) | carry as protocol escape hatch |
| Degraded path: no VAD | Silero load failure -> `vad=None`; `eou_hint` drives the turn directly | `realtime.py:59-61`, `231` | "degrade to engine-EOU-driven turns" (`realtime.py:59`, 2026-06-24) | carry |
| Degraded path: engine send fails | `{commit}` send error -> `_emit_final(latest_text)` immediately | `realtime.py:254-257` | "engine gone: still close the turn" | carry |
| `_TURN_CAP` | `16000 * 16` samples (16 s) | `realtime.py:37` | "endpointer needs <=8 s" (Smart Turn window `turn_detector.py:21`) | drop unless a windowed endpointer is chosen |
| Silero state is not reset per turn | `_reset_turn` leaves VAD state alone | `realtime.py:134-135` | "Silero state is stream-continuous, not turn-scoped; zeroing it each turn would degrade onset detection" | carry |
| Duplicate or unsolicited `{final}` ignored | only honoured while `committing` | `realtime.py:553-559` | "so one turn never yields two {turn_end}s" | carry |

## 2. Commit watchdog and `turn_seq`

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Commit watchdog | armed after `{commit}`; on expiry with `committing` still set, `_emit_final(latest_text)` | `realtime.py:258`, `262-273` | "if it doesn't (engine stall/dropped frame), cortex finalizes from the latest partial so the turn still closes rather than wedging the session" (`config.py:146-148`, 2026-06-24) | carry |
| `COMMIT_TIMEOUT_S` | `3.0` s | `config.py:149` | numeric value: reason not recorded | re-derive from task 04's measured final latency (13 ms) |
| `turn_seq` | `int`, starts 0, `+= 1` in `_reset_turn` after every `_emit_final` | `realtime.py:103`, `128`, `384` | "any in-flight timer/task for the old turn is now stale" (`realtime.py:128`) | carry |
| Which timers check `seq` | fallback, partial stall, EOU grace, commit watchdog capture `seq` and bail if `seq != turn_seq` | `realtime.py:150-153`, `177-180`, `188`, `212-215`, `222`, `246-247`, `269` | same | carry |
| Which paths do not | `max_silence`, `client_commit`, `engine_eou` finalize with `seq=None`; guarded by `committing` only | `realtime.py:231`, `496`, `507` | none given | carry, but note the asymmetry when re-implementing |

## 3. Silero VAD (L1)

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Model and I/O | Silero v5 ONNX; input `[1,576]` (64 context + 512 window), state `[2,1,128]`, `sr` int64; CPU `onnxruntime`, 1 intra-op thread | `vad.py:8-10`, `40-44` | "matching silero-vad's OnnxWrapper" (`vad.py:10`) | carry model; re-test CPU vs GPU per CLAUDE.md (ONNX-on-CPU is a listed hypothesis) |
| `WINDOW` | 512 samples (32 ms at 16 kHz) | `vad.py:21` | "fixed by the model" | carry |
| `VAD_THRESHOLD` | `0.5` | `config.py:83` | reason not recorded (the Pi's own Silero ran 0.4, `robot/src/rrrobot/config.py:40`) | re-derive on the body's mic. **IT IS ABSOLUTE AND STT IS NOT** — a probability on the raw waveform, so a capture gain 60 dB down silences this vote while STT goes on transcribing the same bytes, and every turn then ends by `partial_stall` instead of `silence:N`. That happened for about seven hours on 2026-09-15/16: `docs/rules/body-audio.md` section 21 is the rule, and `GET /health` → `voice.vad_per_turn` (`gateway_voice/vadratio.py`) is the number that shows it |
| `VAD_MIN_SPEECH_S` | `0.10` s of consecutive speech before `speech_start` | `config.py:93`; `vad.py:96-100` | reason not recorded | carry as start |
| `VAD_ENABLED` | `True` | `config.py:81` | "If the model/onnxruntime is missing, VAD degrades off" | carry |
| Smart Turn v3 endpointer | `TURN_ENDPOINTER="silence"` default; `smart_turn` needs `SMART_TURN_MODEL` (absent) | `config.py:100-101`; `turn_detector.py:58-84` | "Smart Turn arbitrates the short pauses semantically" (`config.py:90-91`); "currently absent" | drop the implementation; the plan's bake-off row already lists it as a candidate |

## 4. Barge-in and echo

Two different barge-in systems exist today. The gateway's fires on Silero onset and is
ignored by the Pi. The Pi's fires on transcript text and does the echo check.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Gateway barge-in trigger | `speech_start` while `self.speaking` and `BARGE_IN_ENABLED` -> `_barge_in()` | `realtime.py:491-492` | "L3 barge-in: if Silero detects speech onset while TTS is playing, cortex emits {barge_in} and cancels the TTS engine" (`config.py:72-73`, 2026-06-24) | carry the trigger |
| Gateway barge-in actions | `speaking=False`; `_drop_tts_audio=True`; send `{barge_in}` to client; send `{tts_cancel}` to TTS engine | `realtime.py:387-397` | "discard frames already in flight from the engine" | carry |
| `speaking` flag lifecycle | set on `audio.start`; cleared on `audio.end`, `audio.cancelled`, or an `error` while speaking | `realtime.py:454-461` | "mid-utterance TTS error w/o an audio.end must not leave `speaking` stuck True" | carry |
| Gateway echo check | none | `config.py:73-74` | "Relies on the robot's firmware AEC keeping the robot's own voice out of the mic (DESIGN §5.4 L0/L3) so this triggers on the user, not on playback" | re-derive: the plan wants a playback-position check that does not exist yet |
| `BARGE_IN_ENABLED` | `True` | `config.py:75` | none | carry |
| Pi ignores gateway `{barge_in}` | `t in ("turn_end", "barge_in", "audio.start", …): pass` | `robot/src/rrrobot/voice/cortex_client.py:261-263` | "not used on the STT socket"; "Barge-in stays robot-conducted: the caller treats a {partial} arriving during playback as 'user started talking'" (`cortex_client.py:17-18`) | drop: the plan gives barge-in to the gateway |
| Pi barge-in trigger | first non-empty `{partial}` during active TTS -> `_gate_barge_in(text, "partial")`; finals go through `_final_disposition` | `robot/src/rrrobot/audio_subprocess.py:4119-4137`, `3941-3969` | "a partial with content is Scribe saying 'I recognised a word' … ~300–400 ms sooner" than the final | re-derive: the trigger moves to Silero onset plus playback frames |
| `_BARGE_IN_TRUST_WORDS` | `3`; partials shorter than this wait for the final; 3+ words skip the speech-run gate | `audio_subprocess.py:310`, `2639-2651` | "the robot's own TTS bleeding into the mic chops the user's run into sub-threshold fragments … A 3+-word transcript is not something Scribe hallucinates from noise" (`audio_subprocess.py:300-309`) | re-derive |
| `MIN_BARGE_IN_SPEECH_RUN_S` | `0.4` s of continuous VAD speech | `robot/src/rrrobot/config.py:289` | "Brief ambient noise (~300 ms) can't pass this; real user barge-in (typically >700 ms …) passes" (`config.py:278-281`) | re-derive |
| Pi echo check (text) | normalized partial is a substring of the normalized current TTS text, and last TTS text addition is under `ECHO_FRESHNESS_S` old, and partial has >= `_ECHO_CHECK_MIN_WORDS` | `audio_subprocess.py:2479-2499`, `2653-2654` | "treat as AEC residual leaking through and suppress" (`config.py:283-288`) | re-derive as a playback-position check per plan; keep the text check as a second vote |
| `ECHO_FRESHNESS_S` | `5.0` s | `robot/src/rrrobot/config.py:290` | numeric value: reason not recorded (present in initial commit) | re-derive |
| `_ECHO_CHECK_MIN_WORDS` | `3` | `audio_subprocess.py:2468` | "a single common word like 'yes' appears in too many sentences" (`audio_subprocess.py:2463-2467`) | carry |
| `BARGE_IN_COOLDOWN_S` / `BARGE_IN_COOLDOWN_OVERRIDE_RUN_S` | `2.5` s / `1.2` s, partial leg only | `config.py:297-298`; `audio_subprocess.py:2673-2681` | "stops solo partial machine-gunning re-killing each fresh reply" (A3, 2026-07-09 `127b87b`) | re-derive |
| Multi-person name gate | with 2+ faces, a partial clobbers only with the wake-name | `audio_subprocess.py:2656-2667` | "don't yield the floor's audio to unlabeled speech; 'Reachy, stop' stays instant" (A3, 2026-07-09) | re-derive with the body's `gaze` and diarizer fields |
| Final during TTS disposition | not speaking -> turn; speaking and allowed -> turn + clobber; speaking and rejected -> drop | `audio_subprocess.py:2708-2725` | "echo of our own reply / too-short fragments are dropped so they can't kill a good reply" | carry |
| Overhear-through-own-TTS (B4) | rejected, non-echo, 3+-word final during TTS -> forwarded as ambient, no clobber | `audio_subprocess.py:2727-2744`, `3945-3958` | "the robot must never overhear itself" (2026-07-09 `127b87b`) | carry |
| Playback position estimate (Pi) | `played = pushed_samples - speaker.buffered_samples`; heard-text = min(proportional, `17 chars/s`), trimmed to clause | `audio_subprocess.py:138-170`, `684-694`, `919-946` | "so a half-spoken clause is never claimed" (`audio_subprocess.py:145-146`) | re-derive: this is the only playback-position logic in RRRobot and it feeds action points and heard-text, not echo |

## 5. STT substitution table

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Mechanism | ordered JSON array `{from,to,word_boundary,case_insensitive}`; compiled to `re.escape(from)` with `\b` and `IGNORECASE` by default; applied to every partial, `eou_hint` text, final, and batch transcript | `cortex/app/substitutions.py:41-60`, `104-111`; `realtime.py:373`, `533`, `539` | "parakeet.cpp is greedy-only (no decoder biasing hook), so a surface rewrite is the only lever" (`substitutions.py:5-6`, 2026-06-28 `9e27fc9`) | carry: re-check whether the chosen STT runtime has a biasing hook |
| Hot reload | mtime-gated, stat throttled to `_STAT_THROTTLE_S = 1.0`; console `POST /v1/stt_substitutions` force-invalidates | `substitutions.py:38`, `81-101`; `main.py:229-255` | "isn't a per-partial syscall on the hot relay path (review #10)" (2026-06-30 `90ef701`) | carry the file; the console API moves per plan |
| Fail-open | bad file keeps last-good rules | `substitutions.py:63-78` | "a bad config must never break the STT path" | carry |
| Entry 1 | `Richie` -> `Reachy` | `cortex/config/stt_substitutions.json:2-7` | mishearing of the robot's name (`substitutions.py:5`); 2026-06-28 `9e27fc9` | carry |
| Entry 2 | `Ritchie` -> `Reachy` | `stt_substitutions.json:8-13` | same; 2026-06-28 | carry |
| Entry 3 | `Reachie` -> `Reachy` | `stt_substitutions.json:14-19` | same; 2026-06-28 | carry |
| Entry 4 | `Rachine` -> `Reachy` | `stt_substitutions.json:20-25` | 2026-06-28 `efb0d87` "swap the em-dash rule for Rachine→Reachy"; no body | carry |
| Entry 5 | `Ricci` -> `Reachy` | `stt_substitutions.json:26-31` | 2026-06-29 `168aaf0`; no body | carry |
| Entry 6 | `Sydney` -> `Sidney` | `stt_substitutions.json:32-37` | 2026-07-03 `eebcaa3` "Update stt_substitutions.json"; reason not recorded (a person's name, not the robot's) | carry only if the person is still in scope |
| Entry 7 | `Reggie` -> `Reachy` | `stt_substitutions.json:38-43` | 2026-07-03 `eebcaa3`; reason not recorded | carry |
| Entry 8 | `Richia` -> `Reachy` | `stt_substitutions.json:44-49` | 2026-07-07 `6c87702` "add 'Richia' -> 'Reachy' ASR fixup"; no body | carry |
| All entries | `word_boundary: true`, `case_insensitive: true` | same file | defaults | carry |

## 6. Hallucination filter cascade (Pi today, gateway per plan)

Owner: `robot/src/rrrobot/audio_subprocess.py:3640-3800`; constants in
`robot/src/rrrobot/config.py:300-378` and `608-624`. Empirical basis: captures of
2026-05-22, 2026-05-23, 2026-06-11 on the ElevenLabs Scribe STT and the Pi mic
(`robot/docs/audio-hallucination-filtering.md`, sections 10 to 19). Every threshold below
was tuned on that pipeline, not on parakeet or cortex.

Decision (`audio_subprocess.py:3790-3797`):
`floor OR overflow OR (growth == 0 AND (rms1 OR rms2 OR lp OR den3))`.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Pre-gate: non-lexical final dropped | no alphanumeric char -> drop, no turn | `audio_subprocess.py:3643-3655` | "a '...' final after a Scribe reconnect was sent to the brain and clobbered a turn" (2026-05-29) | carry |
| Shared gate: `partial_growth` | words in last partial minus words in first partial; tiers 1 to 3 need `== 0` | `audio_subprocess.py:3661-3667`, `3793-3795` | "Real speech that grew during the partial stream bypasses every tier" (`3730-3732`) | carry |
| Tier 1 (1 word), RMS leg | `words <= HALL_FILTER_MAX_WORDS` AND `avg_rms < HALL_FILTER_MIN_AVG_RMS` AND `peak_rms < HALL_FILTER_MIN_PEAK_RMS` | `audio_subprocess.py:3739-3744` | "Every observed ambient-noise hallucination was 1-word" (`config.py:323-325`, 2026-05-23) | re-derive: disabled under cortex (`not self._cortex_stt`) |
| C1 `HALL_FILTER_MAX_WORDS` | `1` | `config.py:331` | "tightened MAX_WORDS 2 → 1 after a captured false-reject ('Hey, Reachy.' at avg_rms=662)" (2026-05-23) | re-derive |
| C2 `HALL_FILTER_MIN_AVG_RMS` | `700` | `config.py:332` | "2026-05-22 initial ship: words ≤ 2 AND avg_rms < 700" | re-derive: int16 RMS on the Pi mic |
| C3 `HALL_FILTER_MIN_PEAK_RMS` | `6500` | `config.py:333` | "peak < 6500 sits in the clean gap between hall peaks (≤ 2544) and the lowest real-speech peak observed (6595)" (2026-05-23) | re-derive |
| Tier 1, logprob leg | `words <= 1` AND `min_logprob < HALL_FILTER_MAX_MIN_LOGPROB` | `audio_subprocess.py:3745-3749` | "1-word halls clustered min_logprob ≤ -1.51; the one real 1-word sample sat at -1.14" (`config.py:608-616`, Phase 1.E 2026-05-23) | re-derive: needs per-word logprob from the new STT |
| C4 `HALL_FILTER_MAX_MIN_LOGPROB` | `-1.5` | `config.py:624` | "CRITICAL: only fires inside the words ≤ HALL_FILTER_MAX_WORDS gate. Real multi-word utterances ('Bye, Reachy.' at -3.36 …) would false-reject" (`config.py:618-622`) | re-derive |
| Tier 2 (2 words) | `words == 2` AND `avg_rms < 300` AND `peak_rms < 1500` | `audio_subprocess.py:3750-3755` | "the 'I am-' / mid-word-truncation hallucination class … (avg_rms=72, peak_rms=569)" (Phase 1.F 2026-05-23, `config.py:337-347`) | re-derive: disabled under cortex |
| C5 `HALL_FILTER_2WORD_MIN_AVG_RMS` | `300` | `config.py:348` | "gap between the L487 hall (avg=72, peak=569) and the lowest real 2-word (… avg=584, peak=5346) is ~2×" | re-derive |
| C6 `HALL_FILTER_2WORD_MIN_PEAK_RMS` | `1500` | `config.py:349` | same | re-derive |
| Tier 3 (3+ words) | `words >= 3` AND `density < 0.15`, density = sum(word durations) / VAD speech run | `audio_subprocess.py:3756-3760`, `3675-3689` | "'I'm not there.' … density=0.12 — well below the lowest real 3+ word density observed (~0.42)" (Phase 1.G 2026-05-23, `config.py:351-364`) | re-derive: needs word timestamps from the new STT |
| C7 `HALL_FILTER_3WORD_MIN_DENSITY` | `0.15` | `config.py:364` | "A 0.15 floor sits 0.27 below the lowest real … and 0.03 above the captured hall" | re-derive |
| Tier 4a (any words) energy floor | `avg_rms < HALL_FILTER_FLOOR_AVG_RMS`, not gated on growth | `audio_subprocess.py:3776-3780` | "the quietest directed utterance measured avg_rms≈1201 … the loudest quiet phantom 777. 900 sits in that gap … Catches 5 of 8" (Phase 1.I 2026-06-11, `config.py:365-378`) | re-derive: disabled under cortex |
| C8 `HALL_FILTER_FLOOR_AVG_RMS` | `900`; `0` = off | `config.py:378` | same | re-derive |
| Tier 4b (any words) overflow | `density >= 1.0` AND `avg_logprob < -1.8` | `audio_subprocess.py:3781-3786` | "word-timestamps that span MORE than the voiced audio … signal invented words … Conjoined with a poor avg_logprob so the rare high-density REAL utterance is spared" (2026-06-11, `config.py:379-389`) | re-derive: needs timestamps and logprob |
| C9 `HALL_FILTER_OVERFLOW_MIN_DENSITY` | `1.0` | `config.py:390` | "Real directed speech in the capture topped out at density 0.71 … the 3 loud phantoms … all sit ≥1.0" | re-derive |
| C10 `HALL_FILTER_OVERFLOW_MAX_AVG_LOGPROB` | `-1.8` | `config.py:391` | "a mangled long monologue at density 7.05 / avg_logprob −0.15; 'What's that?' at 1.12 / −1.47" spared | re-derive |
| Cortex kill switch | `_rms_match_1word`, `_rms_match_2word`, `_energy_floor_match` all carry `not self._cortex_stt`; `_cortex_stt` is hard-set `True` | `audio_subprocess.py:3739`, `3751`, `3777`, `1514` | "The RMS-based gates were calibrated for the ElevenLabs mic level … Under cortex STT they MUST NOT fire: cortex's Silero VAD already gates speech onset, the mic runs much quieter (real short phrases land at avg_rms ~150-500), and cortex emits no logprob/density — so these floors were silently dropping real speech" (`audio_subprocess.py:3735-3740`, 2026-06-24 `3a00e4b`/`355b843`) | this is the finding: the cascade is fully inert under cortex, not merely untested |
| Reject bookkeeping | clear partials, stamp `_last_user_turn_t`, record logprob, reset VAD silence baseline | `audio_subprocess.py:3828-3840` | "so the next utterance starts from a neutral baseline" | carry the shape |
| Order | filter runs before the barge-in gate | `audio_subprocess.py:3733-3736` | "so a hallucinated transcript during TTS can't needlessly cut off a reply" | carry |

## 7. TTS down-path: 24 kHz, resample, text shaping

Owner: `cortex/engines/streaming_tts.py` (adapter between the gateway WS protocol and an
OpenAI-shaped `/v1/audio/speech` backend), `cortex/engines/_resample.py`,
`cortex/app/tts_text.py`.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `TTS_SAMPLE_RATE` | `24000` Hz PCM16 mono to the client | `streaming_tts.py:46` | reason not recorded (initial cortex commit `99dea5d` 2026-06-24, when Qwen3-TTS was native 24 kHz) | re-derive: decision 17 picks Qwen3-TTS again; pick the rate the body's speaker wants and resample once |
| `FRAME_BYTES` | 20 ms frames = `SAMPLE_RATE * 2 * 20 // 1000` (960 B) | `streaming_tts.py:47`, `232-234` | "re-frame to fixed 20 ms packets" | carry |
| Backend rate conversion | `BACKEND_RATE != SAMPLE_RATE` -> `Resampler(BACKEND_RATE, SAMPLE_RATE)`, fed whole int16 samples, flushed at end | `streaming_tts.py:54`, `218-239` | "Fish s2-pro's DAC is 44.1 kHz while cortex streams 24 kHz" (`_resample.py:4`, 2026-07-06 `60f97ac`) | drop if the new engine is native at the chosen rate |
| Polyphase resampler design | L/M rational, windowed-sinc prototype, Kaiser β=9.0, `taps_per_phase=32`, cutoff `1/max(L,M)`, DC gain L, float64 history | `_resample.py:23-36` | "Linear-phase windowed-sinc polyphase FIR; ~1 ms of added latency at 24 kHz" (`_resample.py:7`) | carry the file verbatim if any resample stage remains |
| Second resample on the Pi | 24 kHz -> 16 kHz linear interpolation, phase-continuous | `robot/src/rrrobot/voice/cortex_client.py:77-100` | "Good enough for speech 24k→16k" (`cortex_client.py:78-79`, 2026-06-24 `3a00e4b`) | drop: two stages today; the plan's body audio module should receive the final rate |
| `BACKEND_STREAM` and `BACKEND_INITIAL_CODEC_FRAMES` | stream on via settings; `initial_codec_chunk_frames = 8` | `streaming_tts.py:55`, `62`, `200-203` | "Fish's STREAMING decoder … mangles short-word onsets — 'Yeah' comes out 'ya-EE-ah' — when its first codec chunk is sized dynamically … 8 frames chosen empirically" (`streaming_tts.py:56-61`, 2026-07-07 `ade8b95`) | drop: Fish-specific |
| Word-boundary hold | `_safe_release`: never send a clause ending mid-word; hold the trailing partial word until whitespace, punctuation, or `flush` | `streaming_tts.py:265-278`, `315-318` | "the model voiced the 't' as a letter and the word split ('tee, one')" (2026-06-24 `85b607e`) | carry |
| `_END_OK` | ``" \t\n\r.!?,;:—–)]}\"'"`` | `streaming_tts.py:269` | same | carry |
| Sequential clause queue | `{tts}` clauses synthesize in order; only `tts_cancel` drains and cancels | `streaming_tts.py:281-327` | "a new {tts} must NOT preempt the clause still synthesizing (that dropped every clause but the last …)" | carry |
| Em-dash to comma-pause (gateway) | `[ \t]*[—–―][ \t]*` -> `", "` on realtime `{tts}` and batch speech | `cortex/app/tts_text.py:17-24`; `realtime.py:510` | "the Qwen3-TTS voice renders '—' as an awkward stretched sound or drops the beat" (2026-06-28 `211c376`) | carry (re-test on Qwen3-TTS build in use) |
| Em-dash to comma (adapter, second copy) | `\s*—\s*` or spaced en-dash -> `", "`; unspaced en-dash (ranges) kept | `streaming_tts.py:99`, `117-120` | "NOT numeric ranges like 1-5" | merge with the gateway rule into one pass |
| Emoji strip | `_EMOJI_RE` over emoji blocks, dingbats, arrows, VS16, ZWJ, keycap; empty result skips synthesis | `streaming_tts.py:102-129`, `182-184` | "the model reads these aloud by NAME ('rocket', 'robot face')" (2026-07-07 `ade8b95`) | carry |
| Trailing pause | `PAUSE_SENTENCE_MS=200` after `.!?…`; `PAUSE_CLAUSE_MS=0` after `,;:`; emitted as zero frames after the clause audio | `streaming_tts.py:95-101`, `132-143`, `242-244` | "sentences butt together — the robot streams one sentence per {tts}, each synthesized separately" (`streaming_tts.py:89-94`, 2026-07-07 `6a819cf`) | re-derive: measure whether the new engine needs it |
| Pause keyed on original mark | pause computed before the dash rewrite | `streaming_tts.py:185-186` | "keyed on the ORIGINAL trailing mark (before em-dash rewrite)" | carry |
| Explicit tag wins | a clause already starting with `[` gets no affect tag prepended | `streaming_tts.py:187-189` | "if the clause already opens with an inline [tag] (the LLM steering the voice for this phrase) … explicit wins" | see section 12 |
| TTS error terminates the utterance | post-`audio.start` failure sends `error` then `audio.end` | `streaming_tts.py:250-262` | "without an audio.end the relay's `speaking` flag stays stuck True (a spurious barge-in on the user's next turn)" | carry |
| Live TTS settings | `{voice:"sohee", language:"Auto", stream:true}` hot-read per utterance from `config/tts_settings.json` | `streaming_tts.py:64-87`; `cortex/app/tts_settings.py:29-39`; `cortex/config/tts_settings.json` | "'Auto' … we found renders English best" (`tts_settings.py:30-31`, 2026-07-07 `ade8b95`) | drop: voice management moves to the console API per plan |
| `TTS_LANGUAGES` | Auto, Chinese, English, Japanese, Korean, German, French, Russian, Portuguese, Spanish, Italian | `tts_settings.py:32-33` | "The languages Fish s2-pro's /v1/audio/speech accepts" | drop: Fish-specific |
| `MAX_TTS_CHARS` (Pi) | `3000` per reply sequence | `audio_subprocess.py:128-135` | "legitimate brain paragraphs were getting truncated mid-sentence"; "originally sized against ElevenLabs Flash's ~5000-char/request limit, REMOVED 2026-06" | re-derive or drop |

## 8. Speaker prefill cushion (Pi `SpeakerStream`)

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `TTS_SPEAKER_PREFILL_MS` | `80.0` ms, default on | `robot/src/rrrobot/config.py:197` | "eliminates the few-ms mid-clip underruns ('skips') that occur when cortex STREAMS TTS PCM at ~real-time (no delivery lead) … VALIDATED LIVE 2026-06-26: 80ms cleanly removed the skips. Flipped ON by default 2026-07-07 — the Fish s2-pro streaming-PCM path reintroduced the micro-stutters" (`config.py:187-196`; `3f6e0a0` 2026-06-26; `6a819cf` 2026-07-07) | re-derive: the value is a jitter budget for the Pi-to-cortex LAN hop, which the plan removes |
| Priming gate | callback outputs silence until `pending_samples >= prefill_samples`, then drains; held silence is not counted as underrun | `robot/src/rrrobot/audio/io.py:295-303`, `423-433` | "Holding silence here is by-design (building the lead), NOT an underrun" | carry the mechanism |
| Re-prime after sustained idle | `_reprime_after_cbs = 0.4 s / blocksize` fully-silent callbacks | `io.py:303`, `451-458` | "a brief empty at a segment boundary doesn't re-prime (Phase-3 gap)"; "a naive per-segment prefill was the Phase-3 boundary-gap bug" | carry |
| Re-prime on clear | `clear()` (barge-in) re-arms priming | `io.py:375-382` | "Re-cushion the next utterance after a barge-in / interrupt" | carry |
| High-water cap | `max_buffered_samples = sample_rate * 3` (3.0 s) | `io.py:266-269` | "the cap only sets how far AHEAD the drain loop may run before backpressure. Cost is ~192 KB" (`io.py:256-260`) | carry |
| Underrun definition | `0 < written < frames` counts; pure silence does not | `io.py:441-448` | "Pure silence (written==0) is not counted; that's the expected pre/post-utterance state" | carry |

## 9. Thinking-sound cadence (Pi coordinator and audio subprocess)

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Ack chirp trigger | on brain ack with a non-null `run_id`, unless a barge-in just cleared the speaker | `robot/src/rrrobot/audio_coordinator.py:1745-1762` | "This is what keeps a sleeping/ignored robot from making 'I'm processing' sounds for speech it discards" | carry: gateway `sfx` frame must carry the same gate |
| Ack chirp design | non-vocal two-tone ascending chirp, total < 250 ms, peak `0.18 * scale`, random variant | `robot/src/rrrobot/audio/filler_sounds.py:1-25`, `52-57` | "A short non-vocal 'I heard you' chirp within ~150 ms of speech-end signals the robot is processing"; "User-requested bump 0.10 → 0.18" | carry clips as pre-rendered files on the body |
| `_THINKING_DELAY_S` | `1.0` s after ack before the thinking loop starts | `audio_coordinator.py:102-107`, `1145-1168` | "The acknowledgment chirp covers the first ~250 ms; this kicks in when the LLM is noticeably slow … Cancelled on first delta (no sound at all) for the median case (~700 ms response)" | re-derive against measured Tier A TTFT (3.2 s warm, task 01): at that latency the loop will run every turn |
| Thinking intro cue | one-shot, `340` ms, peak `0.21 * scale`, 6 seeded variants | `filler_sounds.py:1035-1040`, `1071-1082` | "User-requested bumps 0.060 → 0.120 → 0.21 so it clearly cuts in" | carry |
| Ambient loop clip | `420` ms clips, peak `0.040 * scale`, mostly silence with one soft blip, looped until stop | `filler_sounds.py:1086-1088`; `audio_subprocess.py:2409-2440` | "Longer than _thinking_clip so the soundscape feels less metronomic"; "User-requested bumps 0.011 → 0.022 → 0.040" | carry |
| Legacy thinking clip (fallback bank) | `280` ms, peak `0.10 * scale`, blip 280 to 620 Hz, 40 to 75 ms, 30 ms margins, 12 variants | `filler_sounds.py:971-1022` | "worst-case tail when 'stop' fires is one clip + … ~500 ms total" | carry as fallback only |
| Loop suppressed if TTS active | `_start_thinking_loop` and each loop iteration bail when a streaming session exists | `audio_subprocess.py:2364-2367`, `2413-2415` | "TTS already started — thinking would overlap badly" | carry |
| Stop triggers | first reply delta; user speech onset (paused, re-armed if onset ends without a final); any path to idle | `audio_coordinator.py:774-776`, `971-991`, `1029-1043`, `1939` | "kill the thinking sound" on first delta; "re-armed after speech onset ended" | carry |
| Flush on stop | buffered ambient cleared from the speaker on running-to-stopped | `audio_subprocess.py:2377-2396` | "stops up to ~1.4 s of stale blips from landing in front of the next sound" (reply-latency-review L5) | carry |
| No mic mute during loop | AEC handles bleed; user must be able to barge in | `audio_subprocess.py:2403-2406` | "otherwise a slow brain response with the thinking loop active would block all interrupt attempts" | carry |
| Volume scales | `BEEP_VOLUME_SCALE`, `CHIRP_VOLUME_SCALE=1.0`, `THINKING_VOLUME_SCALE=1.0`, `VAD_BEEP_VOLUME_SCALE`; module-load time | `filler_sounds.py:40-51`; `robot/src/rrrobot/config.py:264-271` | "change needs an app restart" | carry as body-side settings |
| Beeps toggle | console "robot beeps" gates every non-speech sfx; fail-open on | `audio_subprocess.py:987-993` | none | carry |

## 10. Diarizer: 2 s frame and speaker epoch

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `_DIAR_FRAME` | `64000` bytes PCM16 (2 s at 16 kHz) per feed | `realtime.py:79-80` | "fewer/fatter passes amortize the fixed spkcache-reprocess cost (~1.7x less diar compute); IDs are bit-identical" (2026-06-27 `10f7ee6`, B2: "32000 -> 64000") | re-derive on GPU per the plan's bake-off row |
| Incremental feed | audio streamed to the diarizer during the turn in `_DIAR_FRAME` chunks; paused while `committing` | `realtime.py:307-326`; `cortex/engines/sortformer_diar.py:108-113` | "the turn's bulk is processed before it ends"; "so it can't race the parallel finalize on the same socket" | carry |
| Tail drop | if a full chunk was fed this turn, the sub-frame tail is discarded at commit; a sub-frame turn feeds its tail | `realtime.py:340-344` | "rather than paying a fresh ~600 ms forward pass for it on the path (it can't change which speaker dominated)" | carry |
| Parallel finalize | diarize task starts with `{commit}` and is awaited in `_emit_final` | `realtime.py:259-260`, `365-372` | "its cost hides behind the STT latency and the speaker is ready when {final} is" | carry |
| `speaker_epoch` | `secrets.token_hex(4)` at session start and on every diarizer reconnect; emitted on `final` and `turn_end` | `realtime.py:96`, `299`, `379-381` | "ids renumber from speaker_0 … Alison arrives as speaker_0 and inherits the old speaker_0->Ryan binding" (2026-06-27 `68fdd9a`) | carry: the protocol already has the field |
| Speaker ids are call-local | one Arrival-Order Speaker Cache per WS connection, never re-initialised; `<= 4` speakers | `sortformer_diar.py:13-20` | "speaker_0 = 'first person to speak this call' and stays that person" | carry |
| Reconnect | non-blocking, throttled `_DIAR_RECONNECT_THROTTLE_S=3.0`, 1.0 s connect timeout, fired on `speech_start` | `realtime.py:81`, `275-305`, `490` | "ONE transient outage permanently disables speaker labels for the rest of the session" | carry; numeric values: reason not recorded |
| `DIAR_TIMEOUT_S` | `2.5` s wait for `{speakers}` | `config.py:68`; `realtime.py:346` | reason not recorded | re-derive from measured GPU latency |
| `DIAR_ENABLED` | `False` default, fail-open everywhere | `config.py:67`; `realtime.py:307-352` | "an unreachable/slow diarizer never blocks or breaks the STT path" | carry |
| Sidecar model | `nvidia/diar_streaming_sortformer_4spk-v2.1`, CPU, `DIAR_MIN_TURN_S=0.2`, `DIAR_ACT_THRESHOLD=0.5`, 8 threads | `sortformer_diar.py:38-41`, `54`; `run-sortformer-diar.sh:10-11`, `21-22` | "NeMo GPU inference faults … under this host's WDDM near-capacity GPU load"; "8 intra-op threads beat 16 on this 16-core part (~122 vs ~163 ms/chunk)" | re-derive: the plan runs it on GPU |
| Self-recycle | exit when idle and `RSS >= 2800 MB` or age `>= 4 h`; wrapper relaunches | `sortformer_diar.py:173-189`; `run-sortformer-diar.sh:36-39` | "NeMo's CPU forward pass degrades ~8x over a long process lifetime (glibc arena fragmentation; RSS climbs ~2 -> ~3.4 GB)" (2026-06-27) | re-derive: only needed if the CPU path survives |
| Output fields | `turn:[t0,t1]`, `dominant`, `speakers:[{spk,talk_s}]`; the Pi derives `dur = t1 - t0` only | `sortformer_diar.py:9-11`; `realtime.py:376-378`; `cortex_client.py:248-253` | "absolute t0/t1 ride a resetting accumulator; only the length is sound" | carry |

## 11. `MALLOC_ARENA_MAX=2` for torch CPU sidecars

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `MALLOC_ARENA_MAX` | `2` | `cortex/engines/run-sortformer-diar.sh:19` | "Without it a long-running multi-thread torch process fragments the heap (RSS climbs ~2 -> ~3.4 GB) and the CPU forward pass degrades ~8x (~125 -> ~1000 ms/chunk). 2 arenas keeps RSS flat" (`run-sortformer-diar.sh:14-17`, 2026-06-27 `10f7ee6`) | carry for any torch CPU process |
| `MALLOC_TRIM_THRESHOLD_` | `131072` | `run-sortformer-diar.sh:20` | set alongside; no separate reason | carry with the above |
| `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `DIAR_NUM_THREADS` | `8` | `run-sortformer-diar.sh:21-22` | "leave cores for the STT" | re-derive on the GB10's 20 cores |
| Soak status | "the A1 arena cap's degradation-PREVENTION is not yet soak-confirmed (A2 is the guaranteed backstop regardless)" | commit `10f7ee6` body, 2026-06-27 | quoted | carry the recycle watchdog too, or soak-test on the GX10 |
| jemalloc alternative | `LD_PRELOAD` jemalloc noted as stronger, needs apt | `run-sortformer-diar.sh:16-17` | quoted | drop unless soak fails (needs sudo, see CLAUDE.md) |

## 12. Inline emotion tags

Three layers: the brain's closed tag set, the Pi's parser that strips action tags, and the
TTS adapter that turns an `instructions` key into an engine-specific inline tag.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Closed tag set (11) | `excited, happy, surprised, curious, affectionate, sad, sleepy, thinking, focused, confused, angry` | `brain/reachyd/turn/prosody.py:24-27` (`EPISODE_TAGS`); `robot/src/rrrobot/voice/tts_instructions.py:32-35` (`_TAGS`) | "the emotion-tag and mood vocabularies are the SAME set … Keep this set in sync" (`tts_instructions.py:17-20`, `30-31`) | carry |
| Action tag grammar (what the LLM emits) | `[LOOK:x]`, `[EMOTION:x]`, `[DANCE:x]`, `[FACE_TRACKING:on/off]`, `[STOP]`; regex `\[(LOOK|EMOTION|DANCE|FACE_TRACKING):(\w+)\]|\[(STOP)\]` | `robot/src/rrrobot/audio_segments.py:28-40`; prompt at `audio_coordinator.py:226-240` | "The tags will be executed and stripped before your words are spoken aloud" (prompt text) | carry the grammar; the strip moves to the gateway per plan |
| Strip and dispatch | matched tags become `ActionSegment(label, param)` and are removed from speech; `[EMOTION:x]` maps to tool `emotion {emotion_name}` and arms the `EmotionSpan` | `audio_segments.py:69-81`; `audio_coordinator.py:1910-1921` | none beyond the prompt text | carry |
| `EmotionSpan` register stepping | `_SPAN_SENTENCES = 2`: 1st sentence after the tag `dramatic`, 2nd `subtle`, then back to mood baseline; steps on `[.!?](?=\s|$)` | `tts_instructions.py:37-43`, `62-87` | "Stepping is per-sentence (not per-character) so the style is stable WITHIN a sentence and only changes right after `. ! ?` — which is exactly where cortex cuts its frames" (`tts_instructions.py:12-15`) | carry |
| Mood baseline | `emotion:<tag>:subtle` when mood intensity `>= 0.35` and tag in set; else `""` (engine default voice) | `tts_instructions.py:46-51` | "Empty (→ cortex omits the field → today's voice)" | carry |
| `instructions` key format | `emotion:<tag>:<register>`; per-run span, at most 8 runs tracked | `tts_instructions.py:1-5`; `audio_coordinator.py:803-816` | "cortex owns the tag WORDING; this module owns the emotion STATE" | carry |
| `TTS_INSTRUCTIONS_ENABLED` | `true` | `robot/src/rrrobot/config.py:37` | "Default ON. Rollout/rollback gate" (2026-07-06 `60f97ac`) | carry |
| Adapter mapping `_EMOTION_TAG` (22 entries) | excited: `[very excited]`/`[excited]`; happy: `[super happy]`/`[happy]`; surprised: `[shocked]`/`[surprised]`; curious: `[very curious]`/`[curious]`; affectionate: `[very affectionate]`/`[affectionate]`; sad: `[very sad]`/`[sad]`; sleepy: `[very sleepy]`/`[sleepy]`; thinking: `[thoughtful]`/`[thoughtful]`; focused: `[intensely focused]`/`[calm]`; confused: `[very confused]`/`[confused]`; angry: `[very angry]`/`[angry]` (dramatic/subtle) | `cortex/engines/streaming_tts.py:151-163` | "Qwen3-TTS consumed a natural-language PROMPT; Fish s2-pro instead takes inline [tags] in the text … Tune the wording freely" (`streaming_tts.py:145-150`, 2026-07-06 `60f97ac`) | re-derive: decision 17 returns to Qwen3-TTS, which took a prompt, not inline tags; the wording table is Fish-specific |
| Tag placement | prepended to the clause text: `f"{tag} {text}"` | `streaming_tts.py:189`, `196` | "converting the emotion at the TTS boundary, right before the backend call" | re-derive with the engine |
| Free-form `instructions` | any non-`emotion:` string becomes `[<string>]` | `streaming_tts.py:174` | "Fish tags are free-form" | drop unless the engine supports it |
| Open bracketed-cue channel | any `[...]` not matching the five action labels passes `parse_segments` untouched and reaches the engine as text; a clause starting with `[` suppresses the affect tag | `audio_segments.py:37-40` (regex is exhaustive); `streaming_tts.py:187-189` | "if the clause already opens with an inline [tag] (the LLM steering the voice for this phrase), don't prepend the affect tag — explicit wins" | re-derive: no brain prompt text advertises this channel (grep of `brain/` for inline or bracket cue wording found nothing), so it is an accidental passthrough that the new gateway must either close or specify |

---

## Discrepancies with REWRITE-PLAN 6.2

1. **"echo check against the playback position" does not exist.** The gateway has no echo
   check at all (`config.py:73-74`: "Relies on the robot's firmware AEC"). The Pi's echo check is
   a text-substring test of the transcript against the current TTS text inside a 5 s freshness
   window (`audio_subprocess.py:2479-2499`). The only playback-position arithmetic in RRRobot
   (`pushed_samples - buffered_samples`, `audio_subprocess.py:691`) feeds action-point timing
   and heard-text, not echo. The plan's rule is new work, not a port.
2. **The Pi ignores the gateway's `{barge_in}`** (`cortex_client.py:261-263`). Today's
   barge-in that users experience is the Pi's transcript-driven one with six gates (section 4).
   "Barge-in on Silero onset during TTS" describes code that fires but has no effect.
3. **The hallucination filter is inert under cortex, not "untested".** The three RMS gates are
   compiled out by `not self._cortex_stt` (always `True` since the ElevenLabs removal), and the
   logprob and density gates are vacuously false because cortex sends no `words`
   (`audio_subprocess.py:3735-3740`). The recorded reason: the RMS floors "were silently
   dropping real speech" because the cortex mic path is quieter (avg_rms 150 to 500 for real
   short phrases). All ten constants were tuned on ElevenLabs Scribe with the Pi mic gain.
4. **"2.0 s max silence" is two mechanisms sharing one constant**: a wall-clock fallback timer
   armed only after an incomplete pause (`realtime.py:147-153`) and a VAD weak-run counter
   against `VAD_STRONG_THRESHOLD=0.70` (`vad.py:112-120`). Porting one loses the other.
5. **The 12 s cap finalizes with reason `"max_silence"`**, since both VAD backstops emit the same
   `turn_timeout` event (`vad.py:120`, `131`; `realtime.py:495-496`). Logs cannot tell them apart.
6. **More than six paths.** The code also has: `engine_eou` direct finalize when Silero is
   unavailable (`realtime.py:231`), engine-send-failure finalize from the partial
   (`realtime.py:254-257`), and the watchdog finalize. The first is a degraded mode, not a rule.
7. **`VAD_MIN_SILENCE_S` is missing from the plan's list** and is the constant that defines the
   "VAD speech end" path. Code default 0.60, live 0.35 (CORRECTION 2026-09-24 04:17Z (planning session, docs sweep): in the
   Hexapod brain the live value was 0.35 from the source default, quantised
   to 0.352 s by the VAD's 512-sample window, and was set to 0.5 on
   2026-09-24 on Ryan's word after 9.8 percent of his turns were cut off
   mid-sentence, live 0.512 s after the restart; results 82 Part A),
   with a recorded trade-off
   (`config.py:84-91`). Task 04's finding that timer endpointers fired inside utterances bears
   directly on this value.
8. **The 24 kHz path is two resample stages today**: 44.1 to 24 kHz polyphase in the adapter, then
   24 to 16 kHz linear on the Pi (`cortex_client.py:77-100`). The polyphase stage exists only
   because of Fish's 44.1 kHz DAC. With Qwen3-TTS (decision 17) and a body speaker at a known
   rate, one stage or zero is correct. 24 kHz itself has no recorded reason.
9. **The substitution table is a console-edited file, not a fixed table.** Eight entries; one
   (`Sydney -> Sidney`) is unrelated to the robot's name and has no recorded reason
   (`eebcaa3`, no commit body).
10. **The "thinking-sound cadence" is coordinator state on the Pi**, keyed on the brain's ack
    (non-null `run_id`) and first reply delta. Moving triggers to gateway `sfx` frames requires
    the gateway to see both events. `_THINKING_DELAY_S=1.0` was sized for a ~700 ms median reply;
    task 01 measured 3.2 s warm TTFT, so the loop would run on every turn.
11. **`MALLOC_ARENA_MAX=2` alone is not the recorded fix.** The commit (`10f7ee6`) says its
    prevention was "not yet soak-confirmed" and the guaranteed backstop was the idle-gated
    self-recycle watchdog (RSS 2800 MB or 4 h). It also ships with `MALLOC_TRIM_THRESHOLD_` and an
    8-thread cap.
12. **The `_EMOTION_TAG` table is Fish-specific wording.** Qwen3-TTS (decision 17) consumed a
    natural-language prompt in RRRobot's earlier deployment (`streaming_tts.py:145-146`); the
    inline-tag mapping was introduced for Fish on 2026-07-06. The 11-name closed set carries; the
    22 strings do not.
13. **The diarizer docstrings still say "~1 s chunks"** (`realtime.py:89`, `308`, `332-334`) while
    the constant is 2 s (`realtime.py:79`). A port by reading the prose gets the wrong value.
14. **Diarizer "2 s frame" is a CPU amortization**, chosen because GPU NeMo faulted on the
    Windows/WDDM host. The plan's bake-off row runs it on GPU, where the reason may not hold.

## Not found

- Any echo check against a playback position, in the gateway or on the Pi.
- Any brain prompt or system text advertising the free-form bracketed voice-cue channel
  (grep of `brain/` for inline tag, bracketed, Fish tag, `[laugh`, `[whisper`, `[sigh`).
- Recorded reasons for the numeric values of: `TURN_MAX_SILENCE_S=2.0`, `TURN_MAX_SPEECH_S=12.0`,
  `EOU_GRACE_S=0.35`, `COMMIT_TIMEOUT_S=3.0`, `VAD_THRESHOLD=0.5`, `VAD_MIN_SPEECH_S=0.10`,
  `TTS_SAMPLE_RATE=24000`, `_DIAR_RECONNECT_THROTTLE_S=3.0`, `DIAR_TIMEOUT_S=2.5`,
  `ECHO_FRESHNESS_S=5.0`, `_THINKING_DELAY_S=1.0` (mechanisms are recorded; the numbers are not).
- Recorded reasons for substitution entries `Sydney -> Sidney` and `Reggie -> Reachy`.
- The live `cortex/.env` (gitignored). Only `VAD_MIN_SILENCE_S=0.35` is documented as a live
  override (`DEPLOY.md:151`); other live overrides, if any, are unknown.
- The Smart Turn v3 model file (`SMART_TURN_MODEL` "currently absent", `config.py:90`).
- Commit bodies for `256584e` ("fixes", 2026-06-25: `TURN_MAX_SPEECH_S`, `VAD_STRONG_THRESHOLD`),
  `355b843` ("Update audio_subprocess.py", 2026-06-24: the `not self._cortex_stt` guards),
  `6a819cf` ("fixes", 2026-07-07: `PAUSE_SENTENCE_MS`, prefill default flip),
  `eebcaa3` (2026-07-03: two substitution entries).
- A direct VAD-onset barge-in on the Pi. `_run_interrupt`'s docstring (`audio_subprocess.py:2748-2752`)
  claims `_mic_consumer` calls it on `SPEECH_STARTED`; the only callers are the command handler,
  `_gate_barge_in`, and the final clobber path (`2138`, `2706`, `3969`). The docstring is stale.

## Found but unlisted

Rules and constants in the surveyed files that the plan's "Keep as rules" list omits.

| rule or constant | value | source | note |
|---|---|---|---|
| `VAD_MIN_SILENCE_S` | 0.60 default, 0.35 live (RRRobot, 2026-09-05); Hexapod: 0.5 since 2026-09-24, live 0.512 | `config.py:92`; `DEPLOY.md:151`; Hexapod `turn_end.py:80`, `brain.env` | defines the VAD speech-end path; see discrepancy 7 and its correction |
| `VAD_MIN_TURN_S` min-turn guard | 0.45 s | `config.py:109`; `turn_detector.py:46-55` | protects the leading word |
| `VAD_THRESHOLD`, `VAD_MIN_SPEECH_S`, `VAD_STRONG_THRESHOLD` | 0.5, 0.10, 0.70 | `config.py:83`, `93`, `97` | |
| `turn_buf` reset on `speech_start` | | `realtime.py:484-488` | review 2026-06-30 finding #1 |
| Duplicate `{final}` ignore; VAD not reset per turn | | `realtime.py:553-559`, `134-135` | |
| `_TURN_CAP` | 16 s | `realtime.py:37` | Smart Turn window only |
| Substitution stat throttle | 1.0 s | `substitutions.py:38` | |
| Substitutions applied to `eou_hint` text as well as partial and final | | `realtime.py:539` | |
| Word-boundary hold, sequential clause queue | | `streaming_tts.py:265-327` | |
| Em-dash rewrite (two copies), emoji strip, sentence pause 200 ms, clause pause 0 | | `tts_text.py:17`; `streaming_tts.py:95-129` | |
| `initial_codec_chunk_frames=8` | | `streaming_tts.py:62` | Fish-specific |
| 20 ms TTS frames | 960 B at 24 kHz | `streaming_tts.py:47` | |
| TTS error must emit `audio.end` | | `streaming_tts.py:250-262` | keeps `speaking` honest |
| TTS settings file and `TTS_LANGUAGES`, `BASELINE_VOICE="sohee"` | | `tts_settings.py:29-39` | console API per plan |
| Pi barge-in gates: trust words 3, speech run 0.4 s, echo freshness 5.0 s, echo min words 3, cooldown 2.5 s, override run 1.2 s, multi-person name gate, overhear B4 | | section 4 | the barge-in that actually runs today |
| Non-lexical final drop | | `audio_subprocess.py:3643-3655` | precedes the hallucination cascade |
| Fused commit gate (Phase 5) | `COMMIT_GATE_MODE="shadow"`, commit at `+1.0`, drop below `-1.5`, gray between; weights `_W`; bands: voiced 0.55/0.35, dur 600/250 ms, SNR 10/6/3 dB, logprob -0.8/-1.5, density 0.40/0.15, in-convo 45 s, long idle 600 s, gray boost 10 s | `robot/src/rrrobot/voice/commit_gate.py:59-80`; `config.py:461-466` | "live hallucinations show NO lexical pattern (Ryan, 2026-06-10)"; runs only on the idle path; never enforced |
| Presence-modulated volume gate | `VOLUME_GATE_MODE="off"`, present peak 4000, absent peak 8000, face decay 10 s | `config.py:441-451` | dormant |
| TTS progress estimate | interval 0.25 s, 17 chars/s cap, clause-boundary trim | `audio_subprocess.py:138-170` | the only playback-position logic; see discrepancy 1 |
| `MAX_TTS_CHARS` | 3000 | `audio_subprocess.py:135` | |
| Speaker high-water 3.0 s, re-prime after 0.4 s idle | | `io.py:266-269`, `303` | |
| Ack chirp gated on non-null `run_id` | | `audio_coordinator.py:1745-1762` | |
| Thinking loop suppressed while TTS active; flushed on stop; no mic mute | | `audio_subprocess.py:2364-2406` | |
| Diarizer: parallel finalize, tail drop, feed pause on commit, reconnect throttle 3.0 s, connect timeout 1.0 s, `DIAR_TIMEOUT_S` 2.5 s, `DIAR_MIN_TURN_S` 0.2, `DIAR_ACT_THRESHOLD` 0.5, recycle 2800 MB / 4 h | | section 10 | |
| `MALLOC_TRIM_THRESHOLD_=131072`, 8 threads | | `run-sortformer-diar.sh:20-22` | ships with `MALLOC_ARENA_MAX` |
| `EmotionSpan` 2-sentence decay, mood floor 0.35, 8 spans per coordinator | | `tts_instructions.py:39`, `46`; `audio_coordinator.py:810-812` | |
| Action tag grammar beyond EMOTION: `LOOK`, `DANCE`, `FACE_TRACKING`, `STOP` | | `audio_segments.py:37-40` | the strip regex is exhaustive; everything else is passthrough |
| Explicit leading `[` suppresses the affect tag | | `streaming_tts.py:189` | the open channel |
| Client `configure` and `cancel` passed through to STT | | `realtime.py:517-518` | protocol |
| Odd trailing byte dropped from client PCM | | `realtime.py:472-473` | protocol |

# Voice protocol v1: Cortex `/v1/realtime`

Extracted from the RRRobot repository at commit `fae7481` (2026-07-10). Every
statement below is traced to a source line in the "Source index" at the end.
Paths are relative to the RRRobot repo root. Server side is `cortex/app/`,
engine side is `cortex/engines/`, client side is `robot/src/rrrobot/`. Nothing
here is measured on the GX10; it describes what the code does today, so both
sides can be reimplemented against the same wire.

Where the code is ambiguous or where the client and server disagree, the point
is listed under "Ambiguities and unknowns" rather than resolved here.

---

## 1. Purpose and endpoint

One WebSocket carries microphone audio from the body to the gateway, transcripts
and control back, synthesized speech down, and cancellation both ways. The
gateway is the endpointer of record: it decides when the user's turn has ended
and emits exactly one `final` and one `turn_end` per turn. The client never has
to decide anything about turns.

| Item | Value | Source |
|---|---|---|
| Path | `WS /v1/realtime` | `cortex/app/main.py:394` |
| Port | `PORT`, default `18800` | `cortex/app/config.py:22` |
| Scheme | `ws://` in the deployed client; the spec text says `wss://` but no TLS is configured in code | `robot/src/rrrobot/config.py:28`, `cortex/SERVICE_SPEC.md:111` |
| Auth | Bearer token compared with `hmac.compare_digest` against `AUTH_TOKEN` | `cortex/app/main.py:380-391`, `cortex/app/config.py:23` |
| Auth carrier | `Authorization: Bearer <token>` header, else `?token=<token>` query parameter | `cortex/app/main.py:386-390` |
| Auth failure | `websocket.close(code=4401)` before `accept()`; also when `AUTH_TOKEN` is unset | `cortex/app/main.py:384, 402-404` |
| STT engine unreachable | after accept: `{"type":"error","error":"engine_unavailable","message":"STT engine not reachable"}` then close code `4502` | `cortex/app/realtime.py:602-608` |
| How the Pi finds the gateway | env `CORTEX_WS_URL`, default `ws://10.0.0.26:18800/v1/realtime`; env `CORTEX_AUTH_TOKEN` | `robot/src/rrrobot/config.py:28-29` |
| What the Pi sends for auth | both the header and the `?token=` query parameter, always | `robot/src/rrrobot/voice/cortex_client.py:67-74` |

There is no session hello, no version negotiation, no session configuration
message, and no message that declares the audio format in either direction. The
first thing either side sends is payload.

## 2. Framing

Binary WebSocket frames are audio. Text WebSocket frames are JSON objects with a
`type` string. Both sides parse text frames with `json.loads`, ignore text that
is not valid JSON, and dispatch on `type` with `dict.get` (a missing `type` is
treated as unknown and ignored). No parser on either side validates any other
field; every field access is `.get()` with a default.

### 2.1 Up-path audio (client to server)

| Property | Value | Source |
|---|---|---|
| Encoding | raw PCM, signed 16-bit little-endian, mono | `cortex/app/realtime.py:477` (`dtype="<i2"`), `cortex/app/realtime.py:1-18` |
| Sample rate | 16 000 Hz. Not declared on the wire; the server's VAD and STT engine are both hard-wired to 16 kHz | `cortex/app/vad.py:36`, `cortex/engines/parakeet_cpp_stt.py:48`, `robot/src/rrrobot/audio_subprocess.py:127` |
| Chunk the Pi sends | 512 samples = 1024 bytes = 32 ms, one PortAudio block per frame | `robot/src/rrrobot/audio/io.py:52`, `robot/src/rrrobot/audio_subprocess.py:328, 3494` |
| Keepalive the Pi sends | 20 ms of zeros (320 samples, 640 bytes) once the socket has been idle 10 s, checked every 2 s | `robot/src/rrrobot/voice/transcript.py:18-20`, `robot/src/rrrobot/voice/cortex_client.py:169-200` |
| Odd-length frame | server drops the trailing byte | `cortex/app/realtime.py:472-473` |
| Empty frame | ignored | `cortex/app/realtime.py:474-475` |
| Server max frame size | none on the engine hop (`max_size=None`); the client-facing limit is the ASGI server default, not set in code | `cortex/app/realtime.py:66` |
| When the Pi does not send | only during the 1.5 s startup mute after a TTS session is created (`_TTS_STARTUP_MUTE_S`, covering the handshake and first-byte gap); the microphone stays hot for the rest of playback and the firmware AEC cancels speaker bleed. Audio captured during the 1.5 s window is buffered in a lookback deque, not forwarded. Corrected 2026-09-06 by the planning session after review with Ryan: an earlier draft read this as a full-duplex mute. | `robot/src/rrrobot/audio_subprocess.py:271-280, 872-882, 1046-1048, 2177-2184, 3127, 3190-3214` |

Every up-path byte goes to three consumers on the server in this order: the
STT engine (verbatim), the per-turn float buffer used by the endpointer's
min-turn guard, and Silero VAD; if a diarizer is connected it also gets the
bytes in 64 000-byte (2 s) chunks (`cortex/app/realtime.py:476-482`, `:79`).

### 2.2 Down-path audio (server to client)

| Property | Value | Source |
|---|---|---|
| Encoding | raw PCM16LE mono, relayed byte-for-byte from the TTS engine | `cortex/app/realtime.py:444-447` |
| Sample rate | whatever `audio.start.sample_rate` says; the engine default is `TTS_SAMPLE_RATE=24000` | `cortex/engines/streaming_tts.py:46, 214-215` |
| Frame size | `TTS_FRAME_BYTES`, default 20 ms = 960 bytes at 24 kHz; the last frame of an utterance may be shorter | `cortex/engines/streaming_tts.py:47, 232-241` |
| Trailing silence | after a clause ending in `. ! ? …` the engine appends `TTS_PAUSE_SENTENCE_MS=200` ms of zero frames before `audio.end` | `cortex/engines/streaming_tts.py:95, 132-143, 242-244` |
| Ordering | `audio.start`, zero or more binary frames, then exactly one of `audio.end` or `audio.cancelled`, per accepted `tts` message | `cortex/engines/streaming_tts.py:214-249` |
| Client handling | linear phase-continuous resample from `sample_rate` to the speaker rate (16 kHz on the Pi); if `sample_rate` is absent the client assumes the speaker rate | `robot/src/rrrobot/voice/cortex_client.py:77-108, 531-534, 560-573` |

The STT engine hop can in principle carry binary frames to the client
(`cortex/app/realtime.py:523-524`); no STT engine in the repo sends any, and
the client's STT reader discards binary (`cortex_client.py:238-239`).

### 2.3 Socket topology as deployed

The server treats one WebSocket as one session holding one STT engine
connection, one lazily opened TTS engine connection, and one optional diarizer
connection (`cortex/app/realtime.py:84-113, 599-616`). The Pi does not use it
that way: it opens one long-lived socket for STT and a separate socket for each
TTS run, so each TTS socket is its own server session with its own lazily
opened TTS engine (`cortex_client.py:12-22, 146-153, 498-514`;
`audio_subprocess.py:1514-1543`). Consequences are in sections 7 and 8.

## 3. Session lifecycle

1. Client connects with the token. Server rejects before accept on a bad token
   (section 1). On success the server opens the STT engine
   (`websockets.connect`, `open_timeout=5`, `ping_interval=20`); if that fails
   the client receives the `engine_unavailable` error and close `4502`
   (`realtime.py:64-66, 599-608`).
2. If `DIAR_ENABLED` (default off) the server also opens the diarizer; failure
   is logged and the session continues without speaker labels
   (`realtime.py:609-616`, `config.py:66-68`). A fresh 8-hex-digit
   `speaker_epoch` is minted per diarizer connection (`realtime.py:96, 299`).
3. Client streams audio. Server emits `partial` as words arrive, then one
   `final` and one `turn_end` when a turn ends (section 6), then resets its
   per-turn state and keeps listening. There is no per-turn handshake.
4. Client may send `tts` at any time. The first `tts` opens the TTS engine;
   audio comes back as in section 2.2.
5. Either side closes. The server closes its engine sockets and the client
   socket when any pump ends (`realtime.py:577-596`). Per-turn timers are
   cancelled; nothing is flushed, so a turn in progress at disconnect never
   produces a `final`.

`turn_seq` is a server-internal counter that invalidates stale timers when a
turn ends (`realtime.py:103, 128, 150, 177, 212, 246`). It is never sent on
the wire. There is no turn identifier in any message.

Reconnect: the Pi's STT client reconnects with a fixed 2 s backoff when its
read loop sees the socket close or an `error` message
(`cortex_client.py:264-268, 271-278`; `audio_subprocess.py:4440-4469`). Audio
captured while reconnecting is lost. After a reconnect the server session is
new: the diarizer renumbers speakers from `speaker_0` under a new
`speaker_epoch`, and the client is expected to detect the epoch change
(`cortex_client.py:169-176`; `audio_coordinator.py:1063-1076`).

## 4. Control messages, client to server

The server's dispatcher is `cortex/app/realtime.py:498-519`. Any `type` not
listed here is silently ignored, including `stop`, which the STT engines accept
but the relay does not forward.

### 4.1 `commit`

| | |
|---|---|
| Direction | client to server |
| When | client wants the current turn finalised now |
| Fields | `type` = `"commit"` (required). No others read. |
| Server action | `_finalize("client_commit")`: send `{"type":"commit"}` to the STT engine, arm the 3.0 s commit watchdog, then emit `final` + `turn_end` when the engine answers or the watchdog fires. Ignored if a finalize is already in flight. |
| Source | `realtime.py:506-507, 245-260` |
| Client use | the Pi never sends it; its `send_pcm(commit=True)` deliberately discards the flag (`cortex_client.py:155-157`). The call sites with `commit=True` (`audio_subprocess.py:3533, 4180`) are on the non-cortex branch or a no-op. |

Example: `{"type":"commit"}`

### 4.2 `tts`

| | |
|---|---|
| Direction | client to server, forwarded to the TTS engine |
| When | one clause or sentence of the reply is ready to speak |
| Fields | `type` = `"tts"` (required). `text`: string, default `""`; the gateway rewrites em-dash, en-dash and horizontal bar with surrounding spaces to `", "` before forwarding (`tts_text.py:17-24`, `realtime.py:510`). `flush`: boolean, engine default `false`; when false the engine holds back a trailing partial word until the next `tts` or a flush (`streaming_tts.py:272-278, 316`). `instructions`: string, optional; `"emotion:<tag>:<register>"` maps to a Fish inline tag, any other non-empty string becomes `[<string>]` prepended to the text; omitted or empty means no tag (`streaming_tts.py:166-174, 189`). Any additional fields are forwarded to the engine untouched because the relay forwards the whole object (`realtime.py:511`). |
| Server action | open the TTS engine on first use; if that fails, send `error` `tts_unavailable` once and drop this and every later `tts` for the session (section 8). Otherwise forward. |
| Engine action | strip emoji, compute trailing pause, queue for sequential synthesis; a clause that is empty after stripping produces no `audio.*` messages at all (`streaming_tts.py:179-184, 317`). |
| Source | `realtime.py:508-511, 400-415`; `streaming_tts.py:315-318` |
| Client use | one `tts` per clause, always `flush: true`, `instructions` present only when non-empty. Clause policy: cut at `. ! ?` only; force a cut at 70 chars for the first frame or 200 chars thereafter, falling back to comma, then word boundary (`cortex_client.py:330-373, 444-461`; `clause_chunking.py:14, 19, 25`). |

Example (as the Pi sends it):

```json
{"type":"tts","text":"Sure, I can do that.","flush":true,"instructions":"emotion:happy:subtle"}
```

### 4.3 `tts_cancel`

| | |
|---|---|
| Direction | client to server, forwarded verbatim to the TTS engine if one is open |
| When | client-initiated barge-in or abort |
| Fields | `type` = `"tts_cancel"` (required). No others read. |
| Server action | set the drop flag so any TTS PCM already in flight from the engine is discarded until the next `audio.start`; clear `speaking`; forward. No acknowledgement is sent by the relay. |
| Engine action | discard the held partial word, drain the queue of unsynthesised clauses, cancel the clause being synthesised. `audio.cancelled` is sent only if that clause had already emitted `audio.start`; queued clauses vanish with no message (`streaming_tts.py:246-249, 319-327`). |
| Source | `realtime.py:512-516` |
| Client use | `CortexTtsSession.cancel()` (`cortex_client.py:435-442`) |

Example: `{"type":"tts_cancel"}`

### 4.4 `configure` and `cancel` (not in the planned list)

| | |
|---|---|
| Direction | client to server, forwarded verbatim to the STT engine |
| Fields | `type` = `"configure"` or `"cancel"`; anything else passes through |
| Server action | `engine.send(text)` and nothing else |
| Engine action | none. `parakeet_cpp_stt.py:197`, `parakeet_stt.py:109` and `mock_stt.py:43` act only on `commit` and `stop`. |
| Source | `realtime.py:517-518`; `SERVICE_SPEC.md:133` |
| Client use | never sent by the Pi |

## 5. Control messages, server to client

### 5.1 `partial`

| | |
|---|---|
| Direction | server to client |
| When | the STT engine produced new text for the open turn |
| Fields | `type` = `"partial"`; `text`: string, the cumulative transcript of the turn so far (not a delta), after the substitution table. Any other fields the engine put on the message are relayed as-is. |
| Server action | apply substitutions, remember as `latest_text`, feed the word-growth detector (re-arms the 2.0 s partial-stall timer and cancels a pending EOU grace), relay |
| Source | `realtime.py:532-537, 160-180`; engine emit `parakeet_cpp_stt.py:186` (cumulative, `transcript()`) |
| Client action | queue as a non-final `Transcript` (`cortex_client.py:243-244`). The Pi uses partials for barge-in gating and diagnostics only. |

Example: `{"type":"partial","text":"can you turn the"}`

### 5.2 `final`

| | |
|---|---|
| Direction | server to client |
| When | a turn has ended (section 6). Exactly one per turn, always followed immediately by `turn_end`. |
| Fields | `type` = `"final"`; `text`: string, the engine's committed transcript after substitutions, or `latest_text` if the engine did not answer within the watchdog or its socket was gone. May be `""`. Present only when the diarizer produced a result: `speaker`: string like `"speaker_0"`..`"speaker_3"`, or `null` if the diarizer ranked no one; `speakers`: array of `{"spk": string, "talk_s": number}` dominant first; `turn`: `[t0, t1]` seconds on the diarizer's per-connection clock, rounded to 3 decimals; `speaker_epoch`: 8 lowercase hex chars. The diarizer's `n_speakers` is not forwarded. |
| Source | `realtime.py:364-383`; diarizer output `sortformer_diar.py:144-150` |
| Client action | build a final `Transcript` with `speaker`, `speaker_epoch`, `turn` and `dur = t1 - t0`, stamp local monotonic receipt time (`cortex_client.py:245-260`). The Pi ends the user turn on this message. It drops a final with no alphanumeric character (`audio_subprocess.py:3652-3658`). |

Examples:

```json
{"type":"final","text":"Can you turn the lights off?"}
```

```json
{"type":"final","text":"Can you turn the lights off?","speaker":"speaker_1",
 "speakers":[{"spk":"speaker_1","talk_s":1.9},{"spk":"speaker_0","talk_s":0.2}],
 "turn":[12.416,14.72],"speaker_epoch":"3fa9c01e"}
```

### 5.3 `turn_end`

| | |
|---|---|
| Direction | server to client |
| When | immediately after every `final`, same code path |
| Fields | `type` = `"turn_end"`; when the diarizer produced a result, `speaker` (string or null) and `speaker_epoch` (string), the same values as on the paired `final`. No `text`. |
| Source | `realtime.py:374, 380-383` |
| Client action | ignored by the Pi (`cortex_client.py:261-263`) |

Example: `{"type":"turn_end","speaker":"speaker_1","speaker_epoch":"3fa9c01e"}`

### 5.4 `audio.start`

| | |
|---|---|
| Direction | TTS engine to server, relayed verbatim |
| When | the backend accepted a clause and PCM is about to follow |
| Fields | `type` = `"audio.start"`; `sample_rate`: integer Hz (engine sends `TTS_SAMPLE_RATE`, default 24000); `format`: the string `"pcm16"`. The relay does not read `sample_rate` or `format`. |
| Server action | set `speaking = true` (arms server-side barge-in), clear the drop flag, relay |
| Source | `streaming_tts.py:214-215`; `realtime.py:454-456, 462` |
| Client action | build a new resampler from `sample_rate` to the speaker rate (`cortex_client.py:531-534`) |

Example: `{"type":"audio.start","sample_rate":24000,"format":"pcm16"}`

### 5.5 `audio.end`

| | |
|---|---|
| Direction | TTS engine to server, relayed verbatim |
| When | the clause's last PCM frame and trailing pause have been sent; also sent after a mid-clause backend failure so the utterance always terminates |
| Fields | `type` = `"audio.end"` only |
| Server action | `speaking = false`, relay |
| Source | `streaming_tts.py:245, 256-260`; `realtime.py:457-458` |
| Client action | count one end; the TTS run finishes when the client has called `send_end()` and ends seen >= `tts` frames sent, with a 3 s idle backstop for a missing end (`cortex_client.py:58-63, 387-431, 535-542`) |

Example: `{"type":"audio.end"}`

### 5.6 `audio.cancelled`

| | |
|---|---|
| Direction | TTS engine to server, relayed verbatim |
| When | a `tts_cancel` (from the client or from server barge-in) interrupted a clause after its `audio.start` |
| Fields | `type` = `"audio.cancelled"` only |
| Server action | `speaking = false`, relay |
| Source | `streaming_tts.py:246-249`; `realtime.py:457-458` |
| Client action | end the TTS run's audio stream (`cortex_client.py:543-544`) |

Example: `{"type":"audio.cancelled"}`

### 5.7 `barge_in`

| | |
|---|---|
| Direction | server to client |
| When | Silero reported `speech_start` on the up-path while `speaking` was true and `BARGE_IN_ENABLED` (default on) |
| Fields | `type` = `"barge_in"` only |
| Server action | before sending: `speaking = false`, drop flag set (in-flight PCM discarded). After sending: `{"type":"tts_cancel"}` to the TTS engine, which answers `audio.cancelled` if a clause had started. |
| Source | `realtime.py:387-397, 491-492`; `config.py:75` |
| Client action | the Pi ignores it on the STT socket (`cortex_client.py:261-263`) and has no handler on the TTS socket (`cortex_client.py:530-547`). The spec asks the client to stop playback and flush its speaker buffer (`SERVICE_SPEC.md:140-141`). |

Example: `{"type":"barge_in"}`

### 5.8 `error` (not in the planned list)

| | |
|---|---|
| Direction | server to client, or engine to server relayed verbatim |
| Fields | `type` = `"error"`; `error`: short code string; `message`: human-readable string; `status`: integer HTTP status, only on `tts_backend` errors from a non-200 backend reply |
| Codes seen in code | `engine_unavailable` (relay, followed by close 4502; `realtime.py:605-607`); `tts_unavailable` (relay, `realtime.py:411-412`); `tts_backend` (TTS engine, `streaming_tts.py:211-212, 257-258`); `stream_begin_failed` (STT engine, `parakeet_cpp_stt.py:150-151`, relayed by the catch-all at `realtime.py:560-561`) |
| Server action on a TTS `error` | if `speaking`, clear it so barge-in does not stay armed (`realtime.py:459-461`) |
| Client action | STT socket: log, push a `RuntimeError` to the consumer, stop the reader, which triggers reconnect (`cortex_client.py:264-268`). TTS socket: log and end the run's audio stream (`cortex_client.py:545-547`). |

Examples:

```json
{"type":"error","error":"tts_unavailable","message":"TTS engine not reachable"}
{"type":"error","error":"tts_backend","status":503,"message":"..."}
```

### 5.9 Anything else

The relay forwards any STT-engine JSON whose `type` is not `partial`,
`eou_hint` or `final` to the client unchanged (`realtime.py:560-561`), and any
TTS-engine JSON regardless of type (`realtime.py:462`). `eou_hint` is consumed
by the relay and never reaches the client (`realtime.py:538-552`). The client
logs and ignores unknown types (`cortex_client.py:269-270`). No such extra
message is emitted by any engine in the repo today.

## 6. Turn-end rules as the protocol exposes them

All paths converge on `_finalize(reason)` (`realtime.py:245-260`), which is a
no-op if a finalize is already in flight. `_finalize` sends `{"type":"commit"}`
to the STT engine and arms the commit watchdog. The client sees the same two
messages, `final` then `turn_end`, for every path; the reason string is logged,
not sent. There is no field telling the client which path ended the turn.

| # | Path (plan 6.2 name) | Trigger in code | Constant (code default) | Source |
|---|---|---|---|---|
| 1 | VAD speech end | Silero `speech_end` after `VAD_MIN_SILENCE_S` of sub-threshold audio, then the endpointer says complete. `SilenceEndpointer` says complete unless the voiced span since `speech_start` is under `VAD_MIN_TURN_S` and no EOU vote was seen; then it arms the fallback timer instead. | `VAD_MIN_SILENCE_S` 0.60 (comment says the deployment runs 0.35 via `.env`); `VAD_MIN_TURN_S` 0.45; `VAD_THRESHOLD` 0.5; `VAD_MIN_SPEECH_S` 0.10 | `realtime.py:493-494, 235-243`; `turn_detector.py:46-55`; `vad.py:100-107`; `config.py:83, 92-93, 109` |
| 1b | (fallback after an incomplete pause) | the endpointer said incomplete at a pause; `TURN_MAX_SILENCE_S` later with no new `speech_start`, finalize | `TURN_MAX_SILENCE_S` 2.0 | `realtime.py:147-153, 243, 489` |
| 2 | EOU hint with grace | STT engine `eou_hint`; hold `EOU_GRACE_S`; a `partial` whose word count exceeds the turn's high-water mark cancels the hold; on expiry, with VAD present the endpointer is asked with `engine_eou=True` (always complete), without VAD finalize directly. `EOU_GRACE_S <= 0` commits immediately. | `EOU_GRACE_S` 0.35 | `realtime.py:538-552, 160-172, 196-233`; `config.py:145` |
| 3 | max silence | Silero `turn_timeout`: `TURN_MAX_SILENCE_S` of audio below `VAD_STRONG_THRESHOLD` while a turn is open | `TURN_MAX_SILENCE_S` 2.0; `VAD_STRONG_THRESHOLD` 0.70 | `vad.py:112-120`; `realtime.py:495-496`; `config.py:97, 115` |
| 4 | max speech | Silero `turn_timeout`: the turn has been open `TURN_MAX_SPEECH_S` regardless of content | `TURN_MAX_SPEECH_S` 12.0 | `vad.py:126-131`; `realtime.py:495-496`; `config.py:122` |
| 5 | partial stall | no growth in the partial word count for `TURN_MAX_PARTIAL_STALL_S`, and `latest_text` is non-blank | `TURN_MAX_PARTIAL_STALL_S` 2.0 | `realtime.py:173-194`; `config.py:132` |
| 6 | client commit | `{"type":"commit"}` from the client | none | `realtime.py:506-507` |

After `_finalize`:

| Event | Result | Source |
|---|---|---|
| STT engine replies `final` while a commit is outstanding | `final`(engine text) + `turn_end` | `realtime.py:553-559` |
| STT engine replies `final` with no commit outstanding | dropped, no message | `realtime.py:553-557` |
| No engine `final` within `COMMIT_TIMEOUT_S` (3.0) | `final`(`latest_text`) + `turn_end` | `realtime.py:262-273`; `config.py:149` |
| `engine.send(commit)` raises | `final`(`latest_text`) + `turn_end` immediately | `realtime.py:254-257` |
| Diarizer enabled | diarize in parallel with the engine finalize, wait up to `DIAR_TIMEOUT_S` (2.5); on any failure emit without speaker fields and disable the diarizer for the session (reconnect attempts resume on the next `speech_start`, throttled to one per 3 s) | `realtime.py:259-260, 328-352, 275-305`; `config.py:68` |

What the client must do on each: nothing path-specific. On `final`, treat the
text as the user's turn (it may be empty, see section 8). On `turn_end`, nothing
is required; the Pi ignores it. The STT substitution table is applied
server-side to every `partial` and `final` text (`substitutions.py:104-111`);
it is configured over HTTP (`GET/POST /v1/stt_substitutions`,
`main.py:229-253`), not over this socket.

The hallucination filter cascade, the speaker prefill cushion and the
thinking-sound cadence named in plan section 6.2 do not appear on this wire.
The hallucination filter is Pi-side and most of its tiers are disabled when
cortex is the STT (`audio_subprocess.py:3736-3745, 3790-3797`). The other two
are Pi-side playback behaviours with no protocol representation.

## 7. Barge-in and playback accounting as the protocol carries them

**Server side.** The only barge-in signal on the wire is `barge_in` (section
5.7). It requires the same server session to have both seen `audio.start` from
its TTS engine (`speaking = true`) and to receive up-path audio in which Silero
detects an onset. There is no echo check on the server: the code comment
delegates echo rejection to the robot's acoustic echo cancellation
(`config.py:72-75`). There is no playback-position message in either direction;
the server does not know what the client has played.

**Client side.** The Pi opens TTS on a separate socket (section 2.3), so the
server session carrying its microphone never has `speaking = true` and can
never emit `barge_in` for it. The Pi keeps its microphone hot during
playback apart from the 1.5 s startup window (section 2.1), relying on the
firmware AEC, so the gateway hears the user throughout and keeps streaming
`partial` transcripts. The Pi's barge-in decision is its own, but it is fed
by the gateway: local Silero onset plus gates on the gateway's partials, where
the "echo check" is text containment of the
normalised transcript inside the text it has sent to TTS within the last
`ECHO_FRESHNESS_S` (5.0 s), for transcripts of at least 3 words
(`audio_subprocess.py:2479-2502, 2619-2682`; `robot config.py:289-298`). It
then sends `tts_cancel` on the TTS socket and discards local buffers.

**Playback accounting on the wire.** None. The Pi tracks
`_tts_playback_until` locally by extending a deadline per chunk pushed to the
speaker (`audio_subprocess.py:3020-3029, 4518`). Nothing is reported to the
gateway.

## 8. Ambiguities and unknowns

1. **Up-path sample rate is implicit.** Nothing on the wire says 16 kHz. The
   server's VAD and engine assume it; a client sending anything else gets
   wrong transcripts and wrong timers with no error (`vad.py:36`,
   `parakeet_cpp_stt.py:48`). `configure` is passed to the engine but no
   engine implements it (`realtime.py:517-518`; `parakeet_cpp_stt.py:197`).
2. **Pre-accept close code.** The code calls `close(code=4401)` before
   `accept()` (`main.py:403`). Under the ASGI spec a close before accept is
   delivered to the client as an HTTP 403 handshake failure, so the client
   likely never observes `4401`. The test at `tests/test_realtime.py:591`
   covers rejection but this doc did not verify which status the client sees.
3. **`final` may be empty.** A VAD `speech_end`, `turn_timeout` or client
   `commit` on audio that produced no partial yields `{"type":"final","text":""}`
   plus `turn_end`; only the partial-stall path guards on non-blank text
   (`realtime.py:190-191, 364-383`). The Pi drops non-lexical finals itself
   (`audio_subprocess.py:3652`).
4. **Watchdog finals are indistinguishable.** When the engine misses the 3.0 s
   commit window, `final.text` is the last `partial`, unrescored and possibly
   short; no field marks it (`realtime.py:268-273`).
5. **`speaker` may be `null` with `speaker_epoch` present.** `spk.get("dominant")`
   is `None` when the diarizer ranked no speaker (`realtime.py:376`,
   `sortformer_diar.py:147`).
6. **`turn` absolute times are not meaningful.** They ride the diarizer's
   per-connection accumulator; only `t1 - t0` is used by the client
   (`transcript.py:46-47`, `cortex_client.py:249-255`).
7. **Epoch change has no announcement.** A diarizer reconnect mid-session mints
   a new `speaker_epoch` silently; clients must compare epochs on every `final`
   (`realtime.py:292-301`; `audio_coordinator.py:1063-1076`).
8. **TTS failure is sticky and silent after the first error.** After one failed
   lazy connect, `_tts_failed` stays true and every later `tts` is dropped with
   no message; the flag is only cleared by the down-pump, which never runs
   because the engine never opened (`realtime.py:400-415, 417-441`).
   **RESOLVED 2026-09-15 by task 39 Part F.2 — see 10.7.** It is no longer an
   ambiguity of this gateway's: a failed synthesis ends **the reply it belongs
   to** and leaves the socket able to speak the next one. The paragraph above
   is kept because it describes the wire this document froze, and because
   sections 10.4 and 10.7 are written against it.
9. **`tts_cancel` has no reliable acknowledgement.** `audio.cancelled` arrives
   only if the interrupted clause had already sent `audio.start`. Queued
   clauses are dropped with no message. A client counting one `audio.end` per
   `tts` cannot rebalance after a cancel except by timeout
   (`streaming_tts.py:246-249, 319-327`; `cortex_client.py:58-63`).
10. **Clauses that synthesise to nothing emit nothing.** Emoji-only or
    whitespace-only text after stripping produces no `audio.start`/`audio.end`,
    so a per-`tts` end count never balances (`streaming_tts.py:179-184, 317`).
11. **Two-socket client defeats the server's `barge_in` message, not barge-in
    itself.** Section 7. The plan and the spec both describe a single duplex
    socket; the deployed client does not use one, so the server never emits
    `barge_in` for it, and would be ignored if it did. Barge-in still works,
    decided on the Pi from the gateway's partials. Corrected 2026-09-06 after
    review with Ryan; an earlier draft said the microphone was muted during
    playback, which the source at `audio_subprocess.py:872-882` contradicts.
12. **STT-socket `error` is fatal on the Pi.** Any `error` on the STT socket
    tears down and reconnects the STT client (`cortex_client.py:264-268`). On
    a single-socket client, a relayed `tts_backend` error would do the same
    unless the client discriminates on `error`.
13. **Unknown engine messages leak to the client.** Any STT-engine JSON other
    than `partial`/`eou_hint`/`final`, and any STT-engine binary frame, is
    relayed (`realtime.py:523-524, 560-561`). On a single socket the binary
    case would be indistinguishable from TTS audio. No engine does this today.
14. **Idle close is undefined server-side.** The Pi's 10 s keepalive guards
    against an idle close the cortex code never configures; the behaviour comes
    from ASGI server defaults not in the repo (`transcript.py:15-20`).
15. **`tts` extra fields are forwarded.** The relay forwards the whole client
    object to the engine after rewriting `text` (`realtime.py:510-511`), so the
    effective `tts` schema is open. The engine reads only `text`, `flush`,
    `instructions`.
16. **`instructions` semantics are backend-specific.** `SERVICE_SPEC.md:127-130`
    says the field is inert on Fish; `streaming_tts.py:166-174` now converts it
    to an inline tag. The spec text is stale relative to the engine.
17. **VAD silence gap differs between code and deployment.** `VAD_MIN_SILENCE_S`
    is 0.60 in code with a comment that the deployment `.env` sets 0.35
    (`config.py:87-92`). Which value produced past behaviour is not recorded
    in the repo.

## 9. Source index

Server = `cortex/app/realtime.py` unless noted. Client = `robot/src/rrrobot/voice/cortex_client.py` unless noted.

| Message | Direction | Server emit / parse | Engine emit / parse | Client emit / parse |
|---|---|---|---|---|
| binary PCM16 up | C to S | parse `:470-497` | `parakeet_cpp_stt.py:176-191` | emit `:155-167`, keepalive `:169-200`; chunking `audio_subprocess.py:3484-3498`, `audio/io.py:52` |
| binary PCM16 down | S to C | relay `:444-447` (TTS), `:523-524` (STT hop) | `streaming_tts.py:232-244` | parse `:522-525, 560-573`; ignored on STT socket `:238-239` |
| `commit` | C to S | parse `:506-507`; finalize `:245-260` | n/a (server sends its own to engine `:254`) | never sent; flag dropped `:155-157` |
| `tts` | C to S | parse/forward `:508-511`; TTS open `:400-415`; text fixup `tts_text.py:17-24` | parse `streaming_tts.py:315-318`; style `:166-174`; synth `:177-262` | emit `:444-461`; chunking `:330-373`, `clause_chunking.py:14,19,25` |
| `tts_cancel` | C to S | parse/forward `:512-516` | parse `streaming_tts.py:319-327` | emit `:435-442` |
| `configure`, `cancel` | C to S | forward `:517-518` | not handled (`parakeet_cpp_stt.py:197`) | never sent |
| `partial` | S to C | relay+substitute `:532-537`; stall/grace `:160-180` | emit `parakeet_cpp_stt.py:186` | parse `:243-244` |
| `eou_hint` | engine to S only | consume `:538-552` | emit `parakeet_cpp_stt.py:187-191` | never seen |
| `final` | S to C | emit `:364-383`; watchdog `:262-273` | engine `final` `parakeet_cpp_stt.py:230`; diarizer `speakers` `sortformer_diar.py:144-150` | parse `:245-260`; consume `audio_subprocess.py:3638-3658, 3941-3975` |
| `turn_end` | S to C | emit `:374, 380-383` | n/a | ignored `:261-263` |
| `audio.start` | S to C | relay `:454-456, 462` | emit `streaming_tts.py:214-215` | parse `:531-534` |
| `audio.end` | S to C | relay `:457-458, 462` | emit `streaming_tts.py:245, 260` | parse `:535-542` |
| `audio.cancelled` | S to C | relay `:457-458, 462` | emit `streaming_tts.py:246-249` | parse `:543-544` |
| `barge_in` | S to C | emit `:387-397`; trigger `:491-492` | n/a | ignored `:261-263`; no TTS handler `:530-547` |
| `error` | S to C | emit `:411-412, 605-607`; relay `:459-462, 560-561` | `streaming_tts.py:211-212, 257-258`; `parakeet_cpp_stt.py:150-151` | STT `:264-268`; TTS `:545-547` |
| auth / close codes | handshake | `main.py:380-406`; `:602-608` | n/a | `:67-74, 146-148, 507-508`; `robot config.py:28-29` |
| turn-end timers | internal | `:147-153, 160-233, 245-273`; `config.py:83-149`; `vad.py:84-131`; `turn_detector.py:46-55` | | |

---

## 10. v1.1 additions: `driven` and play-only mode

Added 2026-09-06 by task 10 Part C.2, on Ryan's direction of the same date:
"the robot does not orchestrate TTS chunking; the GX10 does". Sections 1 to 9
above describe v1 and are unchanged. This section is additive: **a `tts`
request with no `driven` field behaves exactly as section 4.2 says**, and a
client that never sends `driven` cannot tell v1.1 from v1.

Amended 2026-09-15 by task 39 Part F.1: **a driven socket speaks one reply at a
time, not one reply per socket.** See the change log at 10.7 for what moved and
why; 10.1, 10.2, 10.3 and 10.4 below carry the amendment.

Amended again the same day by task 39 Part F.2: **a TTS failure ends the reply
it belongs to and does not disable the socket**, which resolves ambiguity 8.
Same change log, same reason -- one client, one socket, for the whole session.

### 10.1 The one new field

| | |
|---|---|
| Frame | `tts` (section 4.2) |
| Field | `driven`: boolean, optional, default `false` |
| Meaning of `true` | this request is **not a clause**. It attaches this socket as the speech output for the session's current or next run -- the run the client submitted somewhere else, over `/robot` on the deployed topology. |
| Other fields | `text`, `flush` and `instructions` are ignored on a driven request. The gateway takes the text from the run and the style from the reply's own `[EMOTION:...]` cues. |
| How many | **one at a time, and one per reply** (amended 2026-09-15). A driven request that arrives while this socket's current reply is still in progress is ignored -- it would replay text the socket is already speaking. A driven request that arrives after that reply's terminal (`audio.end` or `audio.cancelled`) attaches the socket to the **next** run, and the socket speaks that reply too, and the one after it. A client that sends one request and then closes the socket is the one-reply case of this and sees no difference. |
| Which run | the session's current run if one is streaming, otherwise the next one to start. "Current" means *the text of the run that has not been spoken yet*: the gateway watches the session's runs from the moment any voice socket for that session is open, so a driven socket that attaches after the reply began still gets the words that came before it. A run that is already finished **and** already spoken is not handed over -- the socket waits for the next run rather than being ended before it said anything. |

Example, the whole request as the Pi sends it:

```json
{"type":"tts","driven":true}
```

### 10.2 Play-only mode, as the client behaves

Behind the robot's `TTS_DRIVEN_BY_GATEWAY=true`:

1. The turn still reaches the brain as `chat.send` on `/robot`. Nothing about
   the body protocol changes.
2. When the reply starts, the client sends **one** `tts` request,
   `driven: true`, no text, on the socket it wants the reply spoken down.
   Two client shapes do this and the gateway serves both from the same code:
   the Pi's relay opens a fresh TTS socket per reply (contract 2.3) and closes
   it when the reply ends, so each of its sockets carries exactly one request;
   the body app of protocol v2 keeps ONE duplex socket for its whole lifetime
   and sends one request per reply on it (`body/src/body/shell/audio.py`,
   `begin_speech`, called on the first `assistant_delta` of a run).
3. It sends **no** per-sentence `tts` requests, does no clause chunking, and
   flushes nothing.
4. It plays every binary frame until `audio.end`, and keeps its playback
   accounting, its filler cadence and its barge-in clobber exactly as they are.
5. Barge-in is still the client's decision and still `tts_cancel` on this
   socket (section 4.3).

With the flag off the client is a v1 client again, which is what makes the
rollback a flag flip.

### 10.3 The frame sequence

```
  client                                  gateway
    |  {"type":"tts","driven":true}   ->   attach to the session's run
    |                                      cut / synthesise / stream
    |  <- {"type":"audio.start","sample_rate":24000,"format":"pcm16"}
    |  <- binary PCM16LE 24 kHz, 20 ms frames        (the whole reply)
    |  <- binary ...
    |  <- {"type":"audio.end"}              after the run's terminal frame
```

**One `audio.start` and one `audio.end` per *reply*, not per clause.** This is
the load-bearing difference from v1 and it is forced by the client's own
accounting: `cortex_client.py:311-314, 387-411, 535-542` ends the TTS run when
`_ends_seen >= _frames_sent` and `send_end()` has been called, counting one
`audio.end` per `tts` request it sent. A driven client sends exactly one `tts`
request **per reply**, so:

* one pair for the whole reply balances the counters exactly, at the right
  moment, with the client's accounting **unchanged**;
* a pair per clause would satisfy `_ends_seen >= _frames_sent` at the *first*
  clause and truncate every reply to its opening phrase.

It also means the client builds its resampler once (`cortex_client.py:531-534`
rebuilds it on every `audio.start`), so the reply is phase-continuous rather
than reset at each clause boundary. The gateway still frames PCM at 20 ms and
still emits the section 2.2 trailing pause after a sentence -- as zero frames
*inside* the one utterance, where they read as the pause they are.

The cut the gateway performs, in the same one utterance:

* **first cut**: the first sentence mark (`. ! ? …`), or the first clause mark
  (`, ; :` or a dash) that falls after at least eight words; a forced cut at
  70 characters if neither has appeared. This is `REWRITE-PLAN.md` 6.1's
  "cut on the first clause boundary, not the first sentence" plus task 10's
  eight-word floor, so a short reply cuts at its sentence end rather than
  handing the engine one word.
* **after the first**: sentence marks only, forced at 200 characters, exactly
  the policy `clause_chunking.py` gave the Pi.

### 10.4 Termination and errors

| Event | Frames |
|---|---|
| The run reaches its terminal `run_state` and the queue drains | the reply's one `audio.end` |
| The run produced nothing speakable (an empty reply, or text that survives the emoji strip as nothing) | a bare `audio.end` with no `audio.start` before it. The client is owed exactly one end for its one request and counts it either way (`cortex_client.py:535-542`); without it, it waits out its 3 s idle backstop |
| `tts_cancel` from the client, or server barge-in, after audio started | one `audio.cancelled` (section 5.6) and no `audio.end`; the socket detaches from the run and speaks no more of **that** reply. It is not finished: a later driven request on it attaches it to the next run (10.1). A barge-in that silenced the socket for good would mute the robot for the rest of the conversation, which is what it did between 2026-09-08 and 2026-09-15 for a client that keeps one socket |
| A driven request while this socket's reply is still in progress | nothing; it is ignored (10.1) |
| A driven request after this socket's reply has terminated | the socket attaches to the session's current or next run, as at 10.1's "Which run". One new `audio.start`/`audio.end` pair is owed, for that reply |
| `tts_cancel` before any audio | nothing, as in v1 (ambiguity 9) |
| The run terminates `aborted` or `error` | `audio.cancelled` if audio had started |
| The TTS backend fails mid-reply | `error` `tts_backend` (with `status` on a non-200) then the reply's `audio.end`, so the client's one end is still owed and delivered. The client ends its audio stream on the `error` alone (`cortex_client.py:545-547`), so the reply stops there either way |
| The TTS backend cannot be reached at all when a reply attaches | `error` `tts_unavailable` and no audio for **that reply**. The socket is not disabled: the next driven request on it asks the engine again (amended 2026-09-15, ambiguity 8 resolved; 10.7) |
| `driven: true` on a gateway that cannot speak a run it did not submit (no run watcher, or the mode disabled) | `error` `tts_unavailable`, and every later `tts` on that socket is dropped (ambiguity 8) |
| The socket closes | nothing; the run keeps going and the client hears no more of it |

No new error code: the four of section 5.8 are still the whole list.

### 10.5 Compatibility

* Absent or `false` `driven` is v1, byte for byte. Both modes are served by
  the same route at the same time; a v1 socket and a driven socket can be open
  on one session at once.
* `additionalProperties` was already `true` on `tts`, so a v1 gateway ignores
  `driven` -- and, receiving no text, produces no audio at all. A client must
  therefore only set the flag against a gateway that advertises v1.1. The
  robot's own `TTS_DRIVEN_BY_GATEWAY` and the gateway's
  `BRAIN_VOICE_DRIVEN_SPEECH` are the two switches, and the gateway answers
  `tts_unavailable` rather than silence when it is the one that is off.
* Nothing about the up-path, the turn-end rules, `partial`, `final`,
  `turn_end`, `barge_in`, the binary framing or the sample rate changes.

### 10.6 Source index for this section

| Item | Where |
|---|---|
| `driven` accepted, socket attached | `brain/src/brain/gateway_voice/session.py`, `VoiceSession.attach_driven` |
| The per-reply state and the one reset of it | `session.py`, `DRIVEN_REPLY_STATE` and `VoiceSession._begin_reply` |
| A reply that could not be synthesised, and the socket that outlives it | `session.py`, `VoiceSession._open_tts` (`_tts_failed`, per reply) |
| "This brain cannot drive speech at all", which is NOT that | `session.py`, `VoiceSession.attach_driven` (`_driven_unavailable`, sticky) |
| "Is a reply still in flight" -- the attach guard and the floor's probe, one predicate | `session.py`, `VoiceSession._reply_in_progress` |
| The per-session run watcher and the unspoken text | `brain/src/brain/gateway_voice/driven.py` |
| One `audio.start` per reply, and why | `session.py`, `VoiceSession._begin_audio` |
| The clause cut and the eight-word floor | `brain/src/brain/gateway_voice/tts.py`, `ClauseCutter`, `FIRST_CUT_MIN_WORDS` |
| The client's accounting this is built around | `robot/src/rrrobot/voice/cortex_client.py:311-314, 387-411, 413-433, 531-542` |
| The one-socket client | `body/src/body/shell/audio.py`, `SpeechService.begin_speech` and `_on_assistant_delta` |
| Clause 0 synthesised before the driven request, held until it (no wire change) | `brain/src/brain/gateway_voice/presynth.py`; `driven.py`, `RunObserver.take_first_clause`; `session.py`, `VoiceSession._clause_stream` |
| Tests | `tests/contract/test_voice_protocol_v1.py`, section 7; `tests/rules/test_driven_socket_speaks_again.py` for the many-replies amendment; `tests/rules/test_tts_failure_is_one_reply.py` for the TTS-failure amendment |

### 10.7 Change log for this section

This file froze a wire that already existed, so it has no change log of its
own; section 10 is the only part of it that describes something this repo
writes, and this is that part's. The rule is body protocol v2's, carried:
**the freeze forbids a SILENT change, not one that arrives with its test and
its reason.** Every entry lands in one change with its prose, its schema, its
test, and this line.

* **2026-09-15 -- a driven socket speaks many replies in sequence (10.1, and
  with it 10.2, 10.3, 10.4).** Task 39 Part F.1. Before this, 10.1 said
  "exactly one per socket" and the gateway enforced it: `_driven_done` was set
  at the reply's terminal and every later run on that socket was ignored --
  silently, at `on_run_text`'s first line, with no TTS request, no `error` and
  no row. That was true to the client of the day: the Pi's relay opened a fresh
  socket per reply, and the brain log shows nine different socket ids across
  one conversation. **Body protocol v2's app is not that client.** It opens one
  duplex socket for its whole lifetime (task 39 Part D, a deliberate choice)
  and sends one driven request per reply on it, so on 2026-09-15 four user
  turns produced four assistant replies and the robot spoke the first:
  `POST /v1/audio/speech` twice at 19:13:29.024Z and 19:13:32.779Z and never
  again, `decode_pacing` releasing the run that spoke on
  `hold_release: "audio_sent"` after 0.145 s and every later run on
  `hold_release: "cap"` after 4.001 s -- each of them waiting out the cap for an
  audio-sent event that could never arrive. **The contract changed and the
  client did not**, on Ryan's authority, because one socket for the session is
  the right shape and "one reply then never again" was an assumption about the
  transport that the speech contract had no business making. What the amendment
  costs a v1 client is nothing: one request then close is the one-reply case,
  byte for byte, and `tests/rules/test_driven_socket_speaks_again.py` holds
  that half as a regression test beside the four new cases.

* **2026-09-15 -- a TTS failure ends the reply it belongs to and does not
  disable the socket (10.4, and with it ambiguity 8).** Task 39 Part F.2, and
  the same finding as the entry above seen from the other side. `_tts_failed`
  was set by the lazy connect's health check and was **sticky for the socket's
  life**; ambiguity 8 recorded that as a property of the wire this file froze.
  It was harmless for the client of the day for exactly the reason the entry
  above gives: the Pi opened a socket per reply, so a muted socket was a muted
  reply and the next reply arrived on a clean one. On the shell's one lifetime
  socket the same flag mutes **the whole session**, and only an app restart
  clears it. What makes that indefensible rather than merely unlucky is what
  the flag is set over: the TTS engine on this box is `tts-qwen3-vc.service`, a
  unit the console restarts mid-conversation (`ROBOT_ACTIONS`), and a voice
  clone does exactly that. The flag would routinely outlive the outage that set
  it. **The new rule, in planning's words on Ryan's authority: "a reply that
  failed is one row, not a mute robot."** `_tts_failed` is now declared in
  `DRIVEN_REPLY_STATE`, so `_begin_reply` clears it with every other per-reply
  flag, and the gate that used to sit at `on_tts`'s first line now sits below
  the `driven` dispatch -- clearing the flag alone would have changed nothing,
  because the line that dropped the next reply's request returned above the
  call that clears it. **Two things deliberately did NOT move.** A brain that
  has no run watcher still refuses every later `tts` on the socket, 10.4's last
  row byte for byte: that is a fact about the BUILD, true again on reply 200,
  and it now carries its own flag (`_driven_unavailable`) rather than borrowing
  this one -- sharing them is what made "the TTS unit is restarting" and "this
  brain will never speak" one state. And the clauses of a reply whose engine is
  unreachable are still dropped, one `error` per reply and not one per clause.
  **There is no consecutive-failure bound**, deliberately: a bound of N is this
  same fault at N instead of 1. Nothing retries -- one health check is made per
  reply, and a reply exists only because a person spoke -- so the rate is the
  conversation's; `_open_tts` carries the argument and `_tts_failures` carries
  the count for the log. `tests/rules/test_tts_failure_is_one_reply.py` holds
  all of it, including the two unchanged halves as regression guards, and
  `tests/contract/test_voice_protocol_v1.py` passes unmodified.

* **2026-11-27 -- NO WIRE CHANGE: the gateway may synthesise a reply's first
  clause before the driven request arrives (10.1's "Which run").** Brief 663.
  The engine's first delta reached the console 245 to 445 ms before the Pi's
  driven request on his eight turns of that morning, and the gateway did not
  cut or synthesise anything until the request came. It now cuts clause 0 and
  sends it to its voice model from the first delta, for a voice turn on a
  session whose open socket will ask for a driven reply, and HOLDS the audio
  in the brain. Nothing reaches a socket before its driven request, and that
  socket still receives exactly 10.3's sequence for it -- one `audio.start`,
  the reply's PCM, one `audio.end` -- so no client, the Pi's included, can see
  the difference except in when the sound starts. A turn aborted, cancelled
  (`tts_cancel` on any socket of the session) or superseded before the request
  is dropped unheard and is never handed to another run. No body change.
  `tests/rules/test_first_clause_before_attach.py`.

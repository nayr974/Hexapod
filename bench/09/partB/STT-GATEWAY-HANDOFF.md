# How the voice gateway talks to the STT unit

Task 09 Part B → Part C. Everything here was measured on `gx10-1` on
2026-09-06 against `deploy/stt-nemo-speech.service` as it now runs. The long
version, with the reasoning, is that unit's header; this is the part Part C
needs. The vendor reference is the tarball's own
`/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13/share/doc/nemo-speech/docs/api.md`,
section "WebSocket /v1/realtime".

## The socket

```
ws://127.0.0.1:18801/v1/realtime          (alias /v1/audio/transcriptions/realtime)
```

`GET http://127.0.0.1:18801/health` → `{"status":"ok","version":"0.1.0"}`,
`GET /ready` → `{"capabilities":["asr"],"device":"cuda:0","ready":true}`. No
API key: the socket is loopback only.

**The name collides with the gateway's own.** The Pi's `CORTEX_WS_URL` default
is `ws://<host>:18800/v1/realtime`, so the gateway serves `/v1/realtime` on
**:18800** and the STT engine serves a *different* protocol on the same path on
**:18801**. The brain's `/robot` is :18792.

## The exchange

1. **Connect.** The server sends `{"type":"session.created"}` at once.
2. **Optionally one `session.update`,** as JSON, *before the first audio frame*
   (it is rejected once audio has started). Answered with `session.updated`.

   ```json
   {"type": "session.update",
    "session": {"sample_rate": 16000, "automatic_punctuation": true,
                "word_timestamps": false}}
   ```

   Other fields: `language`, `verbatim`, `profanity_filter`,
   `speaker_diarization` (needs a diarizer; none is loaded),
   `speech_contexts` (word boosting — this is the biasing hook the STT
   substitution table's port note asks about, `docs/rules/voice-gateway.md`
   §5), `prompt`, and `endpointing_ms`. **Do not send `endpointing_ms`** — see
   *No EOU vote* below.
3. **Audio: raw binary WebSocket frames, little-endian PCM16, mono, 16 kHz.**
   The Pi's up-path is already exactly this, so frames are relayed, not
   transcoded. (`input_audio_buffer.append` with base64 also works; it is
   slower and there is no reason to use it.)
4. **`{"type":"input_audio_buffer.commit"}`** ends the turn. The final comes
   back in reply to it and only in reply to it — the same contract cortex's
   engine already had ("the engine emits `{final}` only in reply to
   `{commit}`", rules §1).
5. `{"type":"input_audio_buffer.clear"}` or `{"type":"response.cancel"}`
   discards buffered audio; answered with `input_audio_buffer.cleared`.

Server events: `session.created`, `session.updated`,
`conversation.item.input_audio_transcription.delta` (**partial**),
`conversation.item.input_audio_transcription.completed` (**final**, with
`words` when `word_timestamps` was requested), `input_audio_buffer.committed`,
`input_audio_buffer.cleared`, `error`.

## The three things that will bite

### 1. `delta` is INCREMENTAL. The contract's `partial` is CUMULATIVE.

Measured on `1089-134686-0006.wav` (10.55 s, `11-ws-probe.txt`): **122 delta
events, of which roughly 35 carry text.** They arrive as fragments that
concatenate to the transcript:

```
'The'  ''  ''  ''  ''  ''  ''  ''  ' dull'  ''  ' light'  ''  ''  ''  ' fell'
...  ' its'  ''  ' wid'  ''  'en'  ''  'ing'  ''  ''  ''  ''  ''  ' tail'
```

Note `' wid'` + `'en'` + `'ing'` — the fragments are sub-word. So the adapter
must:

* keep a per-turn accumulator string, append `delta` to it,
* emit a contract `partial` **only when the accumulated string actually grew**,
  never one per delta (most are empty),
* reset the accumulator on `.completed`.

This matters beyond tidiness: turn-end path 5 (`docs/rules/voice-gateway.md`
§1, `TURN_MAX_PARTIAL_STALL_S = 2.0`) re-arms on **word growth** in the
high-water word count, and so does the EOU grace cancel in path 2. Feeding it
122 events of which 87 are empty, or 122 events each holding one fragment,
gives it the wrong signal in both directions.

Task 04's in-process C-ABI adapter returned the **cumulative** hypothesis on
every interim, so an adapter ported from `bench/04/adapters/nemo_speech.py`
will be wrong here in exactly this way.

### 2. No EOU vote at all, by choice.

`asr.endpointing.enable` is false in the unit and stays false. Task 04 §5.5 and
Part E measured what turning it on does: the 800 ms token-silence rule fired on
99 of 200 utterances at **−5.866 s p50 / −1.231 s p95** relative to end of
speech and **never once after it** — it finds the longest internal pause, not
the end of the turn — and it took WER from 2.68 % to 5.30 % (deletions 11 → 75)
because each cut restarts the RNN-T state.

So `engine_eou` / `eou_hint` (rules §1 path 2, `EOU_GRACE_S`) has **no source
in this runtime** and stays the stub task 09 Part C.3 already calls for. The
gateway is the endpointer of record; Silero and the timers are the votes.
`nemo_speech_asr_stream_force_endpoint` (the C ABI's "latch an EOU now") has no
WebSocket equivalent and is not needed: `commit` is the gateway's way of saying
the turn is over.

### 3. One socket, many turns — so open it once per gateway session.

`12-ws-two-turns.txt`: feed 5.82 s → commit → final (0.010 s) → keep feeding
11.64 s on the **same socket** → commit → final (0.056 s). Both transcripts
clean; the second carries nothing of the first. No reconnect, no
`session.update` needed for turn 2 (and it would be rejected anyway, audio
having started).

So: one STT socket per gateway session, opened when the Pi binds and closed
when it goes — which is what task 09 Part C.2 asks for.

## Latency to budget with

Real-time feed, 80 ms chunks, the two vLLM tiers + the TTS container + the
brain all up, `--asr.batching.enabled=false` as the unit ships:

| | |
|---|---|
| partial lag behind the audio it covers | **p50 0.136 s, p95 0.138 s, max 0.141 s** (n = 122) |
| final after the last audio frame | **0.015 s** |
| final after `commit` is sent | **0.015 s** |
| model load / first turn warmup | paid at unit start, not per socket |

The 0.136 s is the encoder's own step, not the socket: the engine reports
`left=70 center=1 right=1 attention=72 step=160ms`. Task 04 §5.1 reported
partial latency ≈ 0 for the same model because the C ABI returns the interim
synchronously inside the `feed()` call and the harness stamped it there; it is
the same audio covered at the same time. Do not read it as a regression.

**`COMMIT_TIMEOUT_S = 3.0`** (rules §2) has two orders of margin over the
measured 0.015 s. Keep it anyway — it is for a wedged socket, not a slow
engine.

**Do not turn batching back on.** `13-batching-ab.txt`: the `serve` default
(`asr.batching.enabled=true`, `max_queue_delay_us 5000`) puts the final at
**0.052 s** instead of 0.015 s, same clip, same transcript. 37 ms off every
turn's end-of-speech-to-first-audio.

## What is not there

* **No TDT rescoring.** One `serve` process loads one ASR model. The TDT gguf
  is on disk and locked `opt` in `deploy/models.lock`; using it means a second
  instance of the unit on a second port and one more CUDA context.
* **No diarization.** The contract's `speaker` / `speaker_epoch` are null.
* **No VAD inside the engine.** `--vad-model` there is *feature masking*, a
  different thing from the gateway's Silero (rules §3, ONNX on CPU, 512-sample
  window). The gateway's is the one the turn-end rules vote on.
* **No substitution table.** `docs/rules/voice-gateway.md` §5's rewrite is the
  gateway's job, applied to every partial and every final. The engine does
  offer `speech_contexts` word boosting, which §5's port note asks about; it is
  not wired up and is a separate decision.

## Reproducing

```bash
systemctl --user status stt-nemo-speech
uv run bench/09/partB/ws_probe.py ~/corpora/librispeech/wav/1089-134686-0006.wav
uv run bench/09/partB/ws_two_turns.py \
    ~/corpora/librispeech/wav/1089-134686-0015.wav \
    ~/corpora/librispeech/wav/1089-134686-0012.wav
```

`ws_probe.py` paces one WAV at real time in 80 ms chunks, prints every event
with its wall time and the audio time fed so far, and reports the partial-lag
percentiles and the final latency. `ws_two_turns.py` is the multi-turn check.
Both are stdlib plus `websockets`, which the workspace already has.

## One more thing for Part C

`brain.service` now barriers on `:18801/health` as well as `:8013/health` and
its `After=` names `stt-nemo-speech.service`. The gateway lives inside
`brain.service` (REWRITE-PLAN.md 6.2), so restarting the brain to load the
gateway module is `systemctl --user restart brain` and the STT engine will
already be answering. The brain is left **running and enabled**; restarting it
is expected and costs about a second.

# Pi patch spec: play-only TTS behind `TTS_DRIVEN_BY_GATEWAY`

Task 10 Part C.2, the robot half. Written by the GX10 session on 2026-09-06
after the gateway half was built and smoke-tested, so every frame named here
is one the gateway actually emits today.

**Repository**: `~/Repos/RRRobot`, branch `hexapod/play-only`. Ryan's repo:
branch it, do not push it. Paths below are relative to the RRRobot root and
the line numbers are from the tree as of 2026-09-06.

**Budget**: 150 lines of diff. The estimate from reading the source is 45 to
75, concentrated in one file. If the patch passes 150, stop, record why, and
fall back to patching the Pi's own cutter to the gateway's clause rule
(`voice/clause_chunking.py`), which is the task brief's stated fallback.

---

## 1. What changes, in one paragraph

Today the Pi cuts the reply into sentences and sends one `{"type":"tts",...}`
per sentence on a per-reply WebSocket, then plays one `audio.start` / PCM /
`audio.end` group per sentence. Behind the flag it sends **one** frame,
`{"type":"tts","driven":true}`, and no text at all; the gateway cuts,
synthesises and streams the whole reply and answers with **one**
`audio.start`, the PCM of the whole reply, and **one** `audio.end`. Nothing
else about the Pi moves: the same session lifecycle, the same drain loop, the
same playback accounting, the same filler cadence, the same barge-in.

The counters are the reason the shape is what it is. `cortex_client.py:311-314`
holds `_frames_sent` (one per `tts` sent, `:458`) and `_ends_seen` (one per
`audio.end`, `:540`), and the run ends when `send_end()` has been called and
`_ends_seen >= _frames_sent` (`:387-411`, `:535-542`). A driven reply is
`_frames_sent == 1` and `_ends_seen == 1`: **balanced, with the accounting
untouched**. A gateway that sent one pair per clause instead would satisfy
`1 >= 1` at the first clause and truncate every reply to its opening phrase --
which is why it does not.

---

## 2. The flag

`robot/src/rrrobot/config.py`, immediately after line 37
(`TTS_INSTRUCTIONS_ENABLED`, the same cortex block, the same idiom):

```python
TTS_DRIVEN_BY_GATEWAY: bool = field(default_factory=lambda: os.getenv("TTS_DRIVEN_BY_GATEWAY", "false").lower() == "true")
```

Default **false**, so an un-flagged robot is byte-for-byte today's robot.
Add the key to `.env.sample` (the catalog `config.py:4` points at).

`audio_subprocess.py` has deliberately **no module-level `config` binding**
(see the comment at `:2246-2251`), so read it where the client is built and
thread it through as an argument. `cortex_client.py` imports no config at all
today; keep it that way.

---

## 3. The five edits

### 3.1 Thread the flag to the session (3 files, ~6 lines)

| Where | Change |
|---|---|
| `audio_subprocess.py:1536-1543` | add `driven=config.TTS_DRIVEN_BY_GATEWAY,` to the `CortexWebSocketTTSClient(...)` call (`config` is already imported in that scope) |
| `cortex_client.py:580-583` (`CortexWebSocketTTSClient.__init__`) | accept and store `driven: bool = False` |
| `cortex_client.py:591-592` (`open_session`) | pass it to `CortexTtsSession` |
| `cortex_client.py:295-314` (`CortexTtsSession.__init__`) | store `self._driven = bool(driven)` |

### 3.2 Send the one driven request, first (~8 lines)

`CortexTtsSession._ensure_open`, `cortex_client.py:498-514`. After the connect
and the reader task are up, if `self._driven` and the request has not been
sent, send it and count it:

```python
if self._driven and not self._driven_sent:
    self._driven_sent = True
    await self._ws.send(json.dumps({"type": "tts", "driven": True}))
    self._frames_sent += 1        # exactly one, for the whole reply
```

It must be the **first** frame on the socket and it must be counted, or
`send_end()` sees `_frames_sent == 0`, fires the sentinel at `:401`, and the
reply is closed before a byte of audio arrives.

`_ensure_open` is called from `send_text`, `flush_sentence` and `send_end`
(all of which become no-ops or near-no-ops below), so also call it from
`_StreamingSpeakSession.start()` (`audio_subprocess.py:602-632`, right after
`self._session = self._ws_client.open_session(...)` at `:627-628`) when
driven, or the socket never opens. Opening it there is also what keeps the
gateway from missing the head of the reply -- though the gateway covers a late
attach too (section 5).

### 3.3 Stop sending text (~14 lines)

| Where | Change |
|---|---|
| `cortex_client.py:330-373` (`send_text`) | first line: `if self._driven: return` -- no clause chunking, no `_pending_text`, no `_send_frame` |
| `cortex_client.py:375-385` (`flush_sentence`) | first line: `if self._driven: return` |
| `cortex_client.py:387-411` (`send_end`) | skip the `_pending_text` flush block (`:395-399`) when driven. **Keep everything else**: `_end_signaled = True`, the `_ends_seen >= _frames_sent` check at `:401`, and the watchdog arming at `:406-411` are all correct for `_frames_sent == 1` |
| `audio_subprocess.py:680-681` (`add_segments`) | optional: skip the `flush_sentence()` call when driven; harmless either way once `flush_sentence` is a no-op |

Do **not** touch `_send_frame` (`:444-461`) itself, and do not stop calling
`add_segments`: the text still has to reach the subprocess, because
`_current_tts_text` -- the barge-in echo gate's buffer -- is fed from the
command stream at `audio_subprocess.py:2112-2125`, not from the socket.

### 3.4 Nothing else in the reader (0 lines)

`audio.start` (`:531-534`), the PCM path (`:560-573`), `audio.end`
(`:535-542`), `audio.cancelled` (`:543-544`), `error` (`:545-547`) and
`_end_watchdog_loop` (`:413-433`) are all **correct as written** for one pair
and one sent frame. Resist editing them; every proposed edit there is a way to
break the balance.

### 3.5 The `.env` and the rollback

`TTS_DRIVEN_BY_GATEWAY=true` in the deployed `.env` (the merged one the
deploy tool writes). Rollback is the flag to `false` plus the previous wheel.

---

## 4. The frames the Pi must expect

Read `docs/contracts/voice-protocol-v1.md` section 10 for the normative text.
On the driven socket, in this order:

```
->  {"type":"tts","driven":true}                       (the only thing sent)
<-  {"type":"audio.start","sample_rate":24000,"format":"pcm16"}
<-  binary PCM16LE, 24 kHz, 20 ms frames, many
<-  {"type":"audio.end"}
```

* **Exactly one** `audio.start` and **exactly one** `audio.end` per reply. The
  one exception is a reply that synthesises to nothing (empty, or all emoji):
  the gateway then sends a **bare `audio.end` with no `audio.start` before
  it**, because the Pi is still owed exactly one end for its one request and
  `:535-542` counts it either way. Do not add a "seen audio.start" guard in
  front of the counting.
* The gap between `audio.start` and the first PCM frame is the TTS engine's
  first-chunk latency, as today.
* Inter-sentence pauses arrive as zero PCM **inside** the one stream, not as
  new `audio.start`s.
* Barge-in: the Pi sends `{"type":"tts_cancel"}` exactly as it does now
  (`cortex_client.py:435-442` via `_StreamingSpeakSession.abort`,
  `audio_subprocess.py:798-810`). The gateway answers `audio.cancelled` if
  audio had started, and **no** `audio.end` -- which `:543-544` already
  handles by ending the stream.
* On a TTS backend failure the gateway sends `{"type":"error","error":
  "tts_backend",...}` and then the one `audio.end`. `:545-547` ends the run on
  the `error` alone, which is fine and is what happens today.
* If the gateway cannot speak a run it did not submit (its
  `BRAIN_VOICE_DRIVEN_SPEECH` off, or an older brain), the answer to the
  driven request is `{"type":"error","error":"tts_unavailable",...}` and
  nothing else. The existing `error` handler ends the run; the reply is silent
  and the flag should be turned off. There is no new error code.

---

## 5. What the gateway guarantees, so the Pi does not have to

* **No lost head.** The gateway watches the session's runs from the moment any
  voice socket for that session is open (the robot's microphone socket is
  always open), so a driven socket that attaches after the first
  `assistant_delta` is handed the text that arrived before it. The Pi may open
  the socket at `CmdSpeakBegin` (first delta) as it does today; it does not
  have to open it earlier, and it does not have to race the reply.
* **No stolen tail, and no instant end.** A socket that attaches after a
  barge-in cancelled the previous one resumes from where the speaking stopped
  rather than repeating it; a socket that attaches when the last run is both
  finished *and* already spoken waits for the next run rather than being
  handed a terminal and ending before it said anything.
* **The cut.** First cut at the first sentence mark, or the first comma /
  semicolon / colon / dash after eight words, forced at 70 characters;
  sentence marks only after that, forced at 200. The Pi's own
  `clause_chunking.py` policy is not consulted and not needed.
* **The style.** `[EMOTION:...]` cues in the reply are stripped by the gateway
  and become the TTS engine's per-request `instruct`. The Pi's
  `instructions` field is ignored on a driven request; `tts_instructions.py`
  and the coordinator's `EmotionSpan` can stay exactly as they are, they just
  stop reaching the wire.

---

## 6. What must not change, and how to prove it

| Behaviour | Why it is unaffected | Check |
|---|---|---|
| Playback accounting | `_frames_sent == 1`, `_ends_seen == 1`, and the gateway sends its one end even when there was nothing to say | no `"forcing end after %.1fs idle"` warning in the journal for a normal reply (`cortex_client.py:427`) |
| Filler / thinking cadence | gated on `bool(self._streaming_sessions)` and the coordinator's 1 s timer after the ack, not on any counter (`audio_subprocess.py:2364-2367`, `audio_coordinator.py:1145-1168`, stopped on first delta at `:774-776`) | the chirp and the thinking loop still fire on a slow reply and still stop at the first delta |
| Barge-in clobber | `abort()` still sends `tts_cancel` then closes; `_run_interrupt` untouched (`audio_subprocess.py:2745-2824`) | a mid-reply barge-in still cuts the speaker and plays the clobber beep |
| Echo gate | `_current_tts_text` is fed from `CmdSpeakSequence`, not the socket (`audio_subprocess.py:2112-2125`) | partials of the robot's own speech still do not barge in |
| Speaker prefill / underrun counting | below the socket entirely (`audio/io.py:295-303`) | unchanged |

### Two risks to watch in the journal, not to pre-fix

1. **`ECHO_FRESHNESS_S` is measured from the last text delta**
   (`audio_subprocess.py:2489-2491`, `config.py:290`, 5.0 s). Driven audio can
   outlive the last delta by more than v1's did, so on a long reply the echo
   suppression can lapse while the robot is still audibly speaking. Watch for
   self-barge-ins at the tail of long replies; if they appear, the fix is to
   stamp `_current_tts_text_last_add_t` from playback rather than from text,
   and that is a separate change.
2. **The 3 s idle backstop** (`_END_IDLE_GRACE_S`, `cortex_client.py:58-63`)
   is armed by `send_end()` and refreshed by every received frame
   (`:523`, `:532`, `:536`). A gateway-side gap of more than 3 s in *reception*
   after `send_end()` would force the sentinel and cut the reply. The gateway
   streams as fast as the TTS engine produces, so this needs a 3 s engine
   stall; if the journal shows the forcing warning on long replies, raise the
   grace rather than change the counting.

---

## 7. Acceptance for the patch

1. `TTS_DRIVEN_BY_GATEWAY=false`: journal shows several `tts` frames per reply
   and several `audio.end`s -- today's behaviour, unchanged.
2. `TTS_DRIVEN_BY_GATEWAY=true`: one `tts` frame per reply, one `audio.start`,
   one `audio.end`, no forcing warning, and the reply is spoken **whole** --
   the failure mode to look for is a reply truncated after its first phrase,
   which means the pair count went wrong.
3. First audio arrives earlier than the v1 flow on the same prompt (the
   gateway cuts at a clause, the Pi cut at a sentence).
4. A barge-in mid-reply still stops the speaker within the usual latency and
   the next turn is accepted.
5. `git diff --stat` on the branch is under 150 lines.

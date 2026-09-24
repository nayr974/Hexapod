# Task 83 Part B: the cancel is ordered behind the PCM, and the Pi cannot read it

Read 2026-09-24T03:3x–04:1xZ on gx10-1. **Reads only** — nothing changed,
nothing restarted, nothing deployed, no barge produced. Brain live on pid
3485474 (child of the `uv run brain` wrapper 3485469); body 0.8.3 live on the
Pi as pid 162136.

**Ryan is right and Part A's "no speech plays after the cancel" is wrong.**
It is wrong for a reason stronger than the brief's hypothesis: it is not only
that PCM already in the socket arrives after the clear. It is that **the Pi's
socket reader is parked inside `SpeakerBuffer.write()` on back-pressure and
therefore cannot read the cancel frame at all** until it has read, written and
played every queued PCM byte ahead of it. The clear is instant; the *arrival*
of the thing that triggers it is gated at realtime playback speed.

---

## 1. Is the cancel ordered behind the PCM on one socket? — **Yes, strictly.**

One `WebSocket` object, both directions of the voice protocol:

```
brain/src/brain/gateway_voice/server.py:145   send_json=websocket.send_json,
brain/src/brain/gateway_voice/server.py:146   send_bytes=websocket.send_bytes,
```

* `VoiceSession.send()` → `self._send_json` — `session.py:1388-1394`
* `VoiceSession._send_frames()` → `self._send_bytes` — `session.py:3257`
* the barge frame — `session.py:3599  await self.send(protocol.barge_in())`
* the second cancel — `session.py:3605  await self._cancel_tts(notify=True, …)`
  → the `audio.cancelled` text frame, same socket, further behind still.

Both bound methods funnel into one place:

```
starlette/websockets.py:166  send_text  -> self.send({"type":"websocket.send","text": …})
starlette/websockets.py:169  send_bytes -> self.send({"type":"websocket.send","bytes": …})
```

and one ASGI handler, which writes each into one TCP stream:

```
uvicorn/protocols/websockets/websockets_sansio_impl.py:432  async def send(...)
                                                      :433      await self.writable.wait()
                                                      :498-506  conn.send_binary/send_text
                                                                transport.write(...)
```

`ws="auto"` (`brain/src/brain/app.py:4534`) resolves to
`WebSocketsSansIOProtocol` on this venv (uvicorn 0.52.4, websockets 17.1;
`uvicorn/protocols/websockets/auto.py`). **There is no second channel and no
priority lane.** The `barge_in` text frame is a websocket frame in the same
byte stream as the PCM, strictly FIFO behind everything already handed to
`send`.

The Pi reads that stream with one reader, in one thread, with no queue:

```
body/src/body/shell/audio.py:2174   is_text, payload = ws.recv_message()
                              :2177-2178   if is_text:  self._on_text(payload)
                              :2179-2182   else:        self._on_pcm(payload)
```

`_on_text` is where `barge_in` is dispatched (`audio.py:2694-2695`) and
`audio.cancelled` (`:2700-2701`). Both are unreachable while the reader is
inside `_on_pcm`.

## 2. Does the shell discard late frames, or play them? — **It discards them, and that is not the bug.**

Inbound PCM *is* guarded against the cancelled run, twice, exactly as the
brief asked:

```
body/src/body/shell/audio.py:2848  def _on_pcm(self, payload: bytes) -> None:
                             :2849      run = self._current_run()
                             :2850      if run is None or run.cancelled or run.epoch != self._epoch:
                             :2851          return
…
                             :2861      ok = self.speaker.write(pcm, speech=True)
…
                             :2869      if not ok or run.cancelled or run.epoch != self._epoch:
                             :2870          self.speaker.clear()
```

`_cancel_run` sets both flags under the lock before the clear
(`audio.py:2961-2962`, then `:2969 self.speaker.clear()`), so a frame that
arrives *after* the cancel has been **read** is dropped at `:2850`. That guard
is real and it works. It is also irrelevant to the lag, because **no frame
ahead of the cancel in the stream is ever "after" it**: the run is not
cancelled yet when those frames are read, so every one of them goes into the
speaker and is played.

**The load-bearing line is `:2861`, and what it does is block:**

```
body/src/body/shell/audio.py:1007  def write(self, pcm, *, timeout=None, speech=False, …)
                             :1048      deadline = None if timeout is None else …   # timeout=None -> None
                             :1050-1056 while (not self._closed
                                               and self._buffered >= self.high_water_samples
                                               and self.clears == generation
                                               and (speech or cue or …)):
                             :1061          self._cond.wait(remaining if remaining is not None else 0.25)
```

`_on_pcm` passes **no `timeout`**, so a speech write above the high-water mark
waits without bound. The three other call sites all pass `timeout=1.0`
(`audio.py:3475`, `:3503`, `:3518`); the socket reader is the one that does
not. `clears`/`filler_clears` are generation counters that release a *parked
writer* when a clear happens — they are not, and the brief is right that they
are not, a check on inbound frames. `self._epoch` **is** checked against
inbound audio, at `:2850` and again at `:2869`. It just cannot fire early.

**So the chain is:** speaker full → `write()` parks the reader → no text frame
can be read → the cancel is invisible to the Pi → the reader is released only
as the device drains the buffer → it reads and writes the next PCM message,
which plays → repeat, at exactly realtime, until the queued PCM ahead of the
`barge_in` frame is exhausted → only then `_on_text` → `_on_barge_in`
(`:2777`) → `_cancel_run` (`:2950`) → `clear()` (`:2969`).

Part A's "the Pi's clear drops its ~3 s buffer instantly" is true. "No speech
plays after the cancel" does not follow from it and is false whenever anything
was queued in the link.

### the back-pressure is not hypothetical, it is live

`ss -tmi` on the voice socket (`192.168.88.1:18800 ↔ 192.168.88.2:38882`,
matched to `BRAIN_VOICE_PORT=18800` read one name at a time from
`/proc/3485474/environ`), gx10-1 side:

```
busy:105851ms  rwnd_limited:90816ms(85.8%)   tb191488  snd_wnd:86528
```

**85.8 % of that socket's sending life has been spent blocked on the Pi's
receive window.** Pi side of the same socket: `rb131072 rcv_wnd:86528
rcv_ssthresh:86402`. The link runs full, as a rule, not as an incident.

## 3. What the Pi played after each recent barge

**Not stored, and Part A's structural reason stands.** `_emit_speaker_report`
is reachable only from `_tick_playback`'s end branch and a cancelled run
returns before it, so 0 of 121 barges has a `speaker_report`; the
`playback state=cancelled` frame reaches the brain's in-memory registry and no
ledger row.

**The field that would settle it exists and is already in the brain's hands at
the decision.** `speech_dropped` records `barge_position_source`, which is the
`position_source` off the body's last `playback` frame
(`gateway_voice/gates.py:304`, `playback.py:449-457`) — and it reads `device`
on **120 of 121 barges**:

```sql
select json_extract(json,'$.barge_position_source') s, count(*)
  from ledger where source='gateway'
   and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge' group by 1;
-- ('device', 120), (NULL, 1)
```

So `PlaybackWindow.samples_played` / `heard_through_s()` — the Pi's own
playback position, on a trusted source — is **read at every barge and the
number is thrown away; only its label is written.** Put `samples_played` (or
`heard_through_ms`) on the `speech_dropped` row beside `barge_position_source`
and `speaking_audio_ms − heard_through_ms` is the answer directly, per barge,
with no new frame and no Pi change.

### what can be derived today, and it is a lower bound

`speech_dropped` already carries `speaking_audio_ms` (PCM handed to
`send_bytes`, `session.py:1199-1211`) and `speaking_elapsed_ms` (wall since
this reply's `first_audio` mark, `session.py:1213-1234`). The Pi cannot have
played more audio than wall clock, so

> **lead = speaking_audio_ms − speaking_elapsed_ms ≤ audio ahead of the ear.**

It understates by however long the Pi's playback start lagged `first_audio`
(link + `prefill_samples=1280` = 80 ms + priming + the `audio.start` filler
flush), and by any idle. Never overstates.

```sql
select id, ts, json_extract(json,'$.run_id'),
       json_extract(json,'$.speaking_audio_ms'),
       json_extract(json,'$.speaking_elapsed_ms'),
       json_extract(json,'$.barge_position_source')
  from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge'
 order by id;                       -- 121 rows, all session_id 'reachy'
```

(`speaking_*` are null on 32 rows, where `Speaking.playing` was false — the
floor held no audible run. n = 89.)

| lead_s, n=89 | min | p25 | p50 | p75 | p90 | p95 | max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| | −15.14 | 0.47 | **0.62** | 1.26 | **2.69** | **4.13** | **6.43** |

8 of 89 (9 %) exceed the Pi's 3.0 s buffer outright; on those the excess was
**already in the link and was played.** Negative values are replies where the
socket stalled and the Pi had underrun — the bound is one-sided and says
nothing there.

### the two barges on the live body, end to end

| | `r04e361f69849` | `r9de48ce82e5c` |
| --- | --- | --- |
| `speech_dropped.ts` | 2026-09-24T01:06:47.504Z | 02:49:44.608Z |
| `speaking_audio_ms` | 24.840 s | 85.424 s |
| `speaking_elapsed_ms` | 19.596 s | 83.398 s |
| **lead at the row** | **5.244 s** | **2.026 s** |
| span C (`await send()`, from `brain.log`) | 0 ms | **1,087 ms** |
| lead at the **decision** (row + span C) | **≈5.24 s** | **≈3.11 s** |
| `cleared_samples` at the clear (`/status`, 96142 / 2 clears) | 48,071 = **3.004 s** | 48,071 = **3.004 s** |
| **in flight, ≥** | **≈2.24 s** | ≈0.11 s |

Both barges cleared **48,071 samples against `high_water_samples = 48000`**
(live `/status`, read-only `curl --max-time 8`). The buffer was at its cap at
the instant of the clear on both — which is the observable signature of
`write()` having just been parked, i.e. of the reader having been blocked. On
`r04e361f69849` at least 2.24 s of speech was in the link ahead of the cancel,
and by §1–§2 the Pi read and played all of it before it saw the frame.

The Pi's journal contributes **nothing** to this span, and the reason is not
volume: `_on_barge_in` and `_cancel_run` log no line and stamp no clock.
`journalctl -t hexapod-body --system` around both barge windows carries only
`body.motion`, `body.camera`, the filler flush and the rate-limited
`speaker underrun` line. That underrun line is the one body 0.8.3 self-converts
(`Sep 24 02:11:22+01:00 … wall=2026-09-24T01:11:22.196Z`), which is how the BST
offset was checked rather than assumed. What the journal *could* contribute and
does not: a line in `_cancel_run` carrying `wall=`, `samples_out` and
`cleared_samples`, which would put both ends of the span on one clock.

## 4. The send-ahead, and what bounds it — **nothing in the application.**

`_send_frames` (`session.py:3232-3262`) loops over 20 ms frames and awaits
`send_bytes` with **no pacing, no sleep and no reference to the Pi's playback
position.** The producer-side gates do not bind at their live values:

| bound | literal | **live value** | binds? |
| --- | --- | --- | --- |
| `clause_lookahead` (`config.py:165,223`) | 1 | **0** — `BRAIN_CLAUSE_LOOKAHEAD=0` in `/proc/3485474/environ` | no: the lookahead hold is not built at all (`session.py:2414`), the serial path is live |
| `CLAUSE_BUFFER_MAX_S` (`session.py:329`) | 2.0 s | 2.0 s | **no** — it is the *hold's* budget and there is no hold |
| `BRAIN_DECODE_PACING` | knobs table says `off` | **`first_clause_hold`** (environ) | paces the decode, not the socket |

So the only bound is the transport, and it is three buffers deep:

| stage | live value | seconds @ 48,000 B/s (24 kHz × 2 B) |
| --- | --- | --- |
| brain asyncio transport write buffer | high 65,536 B / low 16,384 B — asyncio's defaults; **uvicorn never calls `set_write_buffer_limits`** for websockets (grepped, no hit) | 1.37 s, released down to 0.34 s |
| gx10-1 socket send buffer | `tb191488` live on the voice socket (`wmem_max = 212992`) | ≤3.99 s |
| Pi socket receive buffer | `rb131072`, `rcv_wnd 86528` live | ≤2.73 s |
| **total below the application** | ~388 KB | **≈8.1 s** |
| Pi `SpeakerBuffer` | `high_water_samples = 48000` @ 16 kHz | 3.0 s |

Measured against that: per-reply **peak** send-ahead, reconstructed from
`tts_trace.chunks` (`[index, bytes, t_chunk_received_ms, t_sent_to_pi_ms]`) as
`max_i( Σbytes_i/(2·rate) − (t_sent_i − t_sent_0)/1000 )`, over every `reachy`
trace since 2026-09-17 (n=450, 0 truncated chunk lists):

| p50 | p75 | p90 | p95 | p99 | max |
| --- | --- | --- | --- | --- | --- |
| 2.79 s | 4.20 s | 6.05 s | 7.59 s | 10.01 s | **10.86 s** |

**The observed ceiling (10.9 s) and the computed pipeline depth (8.1 s socket
+ 3.0 s speaker = 11.1 s) agree to 2 %.** The send-ahead is not bounded by any
constant this repo owns; it is bounded by `net.core.wmem_max`, the Pi's
`tcp_rmem`, and asyncio's 64 KiB default.

### the 64 KiB buffer is also Part A's 1,087 ms outlier

`send()` awaits `self.writable` (`websockets_sansio_impl.py:433`) *before*
writing, and `writable` is cleared by `pause_writing` at the 65,536 B high
water and set again by `resume_writing` at the 16,384 B low water
(`:165-175`; `asyncio/transports.py _set_write_buffer_limits`, `high = 64*1024`,
`low = high // 4`). A brain that hits the high water cannot hand the socket
the barge frame until **49,152 bytes have drained = 1.024 s at 48,000 B/s.**
Part A measured that span at 1,087 ms max over 120 barges. That is the same
number, to 6 %, and it settles Part A's §5 open question: the outlier is the
rule at depth, not an accident. It is also a *second*, independent term that
lands on top of the in-flight playout — the brain is stalled for it, and the
Pi keeps playing throughout.

## 5. `turn_cut`: the end-of-turn silence — **Ryan is right here too, on ~1 turn in 10**

318 rows, **all `reachy`**, 2026-09-19T05:03:47Z .. 2026-09-24T02:49:44Z
(4.9 days — the instrument is task 47's and does not predate it). Bench
sessions were excluded by asking for them first and finding none:

```sql
select json_extract(json,'$.session_id') s, count(*) from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_cut'
 group by 1;                                  -- ('reachy', 318), one row
```

316 rows carry a post-commit window (`complete = 1` on 316, `short:["post"]`
on 2). "Cut" is read off the row's own series, never off `partial`: frames of
`prob` after `commit_index`, against the row's own `vad_threshold` (0.5,
`frame_s` 0.032).

| predicate on the post-commit window | n | **rate per measured turn** |
| --- | --- | --- |
| ≥ 32 ms voiced after the commit | 31 | **9.8 %** |
| ≥ 64 ms | 31 | **9.8 %** |
| ≥ 128 ms | 29 | 9.2 % |
| ≥ 256 ms | 22 | 7.0 % |
| **still voiced at the last frame of the window** | **26** | **8.2 %** |
| voiced across the *whole* post window | 6 | 1.9 % |

Control, the same predicate on the 0.5 s **before** the commit, a window that
must find rows: **279 of 318 = 87.7 %.**

Denominator note: 316 measured turns sit against 447 `turn_marks` rows with
`reason='final'` in the same window, so the instrument covers ~71 % of
completed turns; the rate is per *measured* turn.

**The trailing speech is censored, so 9.8 % is a floor on both axes.**
`post_s = 0.5` — the window stops 0.5 s past the commit — and on 26 of the 31
cut turns the audio was **still voiced at the last frame**. The longest run is
reported as "512 ms max" only because 512 ms is the window.

### what the endpointer recorded as the cause

Joined to the sibling row by `turn_cut.turn_marks_id`:

```sql
select json_extract(json,'$.anchor'), json_extract(json,'$.chain.eos_to_commit_ms')
  from ledger where id = <turn_cut.turn_marks_id>;
```

| | all measured turns | the 31 cut turns |
| --- | --- | --- |
| `anchor` | `speech_end` 287, `commit` 25, `first_clause` 3, `first_heard` 2, `final` 1 | **`speech_end` 28**, `commit` 2, `first_clause` 1 |
| `eos_to_commit_ms` | p50 **352.0**, p90 352.0, max 2368.3, mean 394.0 (n=312) | p10 351.9, p50 **352.0**, **max 352.0** (n=30) |

**On every cut turn the recorded cause is the same one, with no variance at
all: Silero raised `speech_end`, the gateway committed 352.0 ms later, and the
microphone was still carrying voiced audio.** 352 ms is
`VAD_MIN_SILENCE_S = 0.35` (`turn_end.py:80`) plus one 512-sample frame —
**at its literal value live**: no `BRAIN_VOICE_MIN_SILENCE_S` in
`/proc/3485474/environ` (only `BRAIN_VOICE_VAD_MODEL` is set), and the `knobs`
table carries no VAD row. `vad_threshold` on every row reads 0.5, which is
`VAD_THRESHOLD` (`turn_end.py:86`). Results 47's "91 % end on the
`silence:0.35` path" is unchanged; what is new is that **one turn in ten of
those ends while he is still talking.**

## 6. Established, refuted, or open

**Established as a mechanism, and it is stronger than the brief's version.**
Three legs, none of them a fit:

1. *Structural and deterministic.* One socket, FIFO (§1); a single-threaded
   reader; an unbounded blocking write on the PCM path (`audio.py:2861` →
   `:1050-1061`). Given a full speaker buffer, the cancel **cannot** be read
   until the queued PCM has been read and played. This is not a probability.
2. *The precondition held at both live barges.* `cleared_samples / clears =
   48,071` against a 48,000-sample cap — the buffer was at high water when
   each clear ran, which is what a just-released parked writer looks like.
3. *The magnitude is in range.* Pipeline depth 8.1 s below the app +3.0 s of
   speaker, observed peak send-ahead 10.86 s; lead at the barge p95 4.13 s,
   max 6.43 s; and ≥2.24 s demonstrably in the link on `r04e361f69849`.

**What is open is the per-barge magnitude, not the mechanism.** The lead is a
one-sided bound and the typical barge (p50 0.62 s) has little or nothing in
flight — the in-flight term is a **tail**, reaching seconds on roughly the
worst 10 % of barges, and Ryan's "3–5 seconds" is the 0.5 s decision gate plus
that tail. Part A's decision term is still there and still real; it is simply
not the whole of what he hears.

**The one measurement that closes it:** `samples_played` from the body's last
`playback` frame, written onto the `speech_dropped` row beside
`barge_position_source`. The brain reads that frame at 120 of 121 barges
already (`gates.py:240`, `playback.py:293 heard_through_s`) and records only
the label. `speaking_audio_ms − heard_through_ms` is then, per barge, the
audio ahead of the ear; subtract the 3.0 s the clear will drop and the
remainder is exactly the seconds of speech that play after the cancel is sent.
One field, no new frame, no Pi change, nothing on the audio path.

Second-choice, if a body change is acceptable: a `wall=` + `samples_out` +
`cleared_samples` line in `_cancel_run` (`audio.py:2950`), which also gives
Part A's unmeasurable span D directly.

## 7. What was wrong when checked

1. **Part A §4's "Does any speech play after the cancel was sent? **No, from the
   shell.**" is wrong.** The reasoning is sound about frames that arrive after
   the cancel is *handled*; it does not cover frames that arrive before it,
   which is all of them, because the cancel cannot be read until they are gone.
   `_epoch` and `run.cancelled` guard the inbound path correctly and cannot
   fire early.
2. **The brief's framing of the mechanism is incomplete.** It says the bytes
   "arrived at the Pi *after* the clear, and were played". They arrive
   *before* it — and they are the reason the clear is late. The correction
   matters because it changes the size: the delay is not a network transit, it
   is the queued audio's own duration at 1× playback.
3. **`CLAUSE_BUFFER_MAX_S = 2.0` is not the send-ahead bound at its live
   value.** `BRAIN_CLAUSE_LOOKAHEAD=0`, so the hold it budgets is never
   constructed (`session.py:2414`) and the serial path runs unbudgeted.
4. **The `knobs` table's `turn.decode_pacing = 'off'` is stale.** The live
   value is `BRAIN_DECODE_PACING=first_clause_hold` from the environ. The row
   is `restart_required = 1` and the environ wins; a reader who takes the knobs
   table as the live value gets the wrong one. (It does not affect §4 — it
   paces the decode, not the socket.)
5. **`turn_cut` is not "the rows where the endpointer cut him off".** The brief
   (and the memory line) reads it that way. A row is written per *turn* that
   has a commit window — 318 turns, not 318 cuts — and `turn_cut.reason` is
   `_finish_turn`'s reason (`final` 313 / `aborted` 3 / `tts_cancel` 2), not a
   cause. The cut has to be read out of the `prob` series against
   `commit_index`.
6. A smaller one: Part A's `speaker.clear()` citation `audio.py:1075-1101` and
   `_cancel_run` at `:2950` are right; the blocking write it did not look at is
   `:2861`, and that is the line the whole finding turns on.

## 8. Record

No transcript, partial, clause or turn text of any length appears in this
file. Every text-bearing field was excluded by name at the query: `partial`,
`partial_chars`/`partial_words` were read as counts only and are not
reproduced; `heard_text`, `heard_chars`, `heard_words` on `speech_dropped` were
never selected; `clauses[*].text` on `tts_trace` was never selected — the
chunk reconstruction reads `chunks` (`[index, bytes, ms, ms]`, numeric) and
`totals.*` only. `select json` was not run on any text-bearing source. Only
lengths, ids, stamps, byte counts, sample counts and probabilities appear
above. Checked by grep over this file.

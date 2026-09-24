# Results 83: the barge lag — the decision, the parked reader, and the bound

Box: **gx10-1** (DGX Spark, Ubuntu 24.04 arm64). Raw under `bench/83/gx10-1/`
(`README.md`, `census.py`/`census.md`, `spans.py`/`spans.md`, `in-flight.md`).
Code at `84c5d24f` (body 0.8.4) and `6f9c9b34` (the brain half); HEAD
`163d2c08` when this was written, working tree carrying only another agent's
untracked `bench/94/gx10-1/markers.py`. Written **2026-09-24 17:1xZ**
(`date -u`, this box), recording work done 2026-09-24 03:0xZ–07:2xZ.

Every source line number below was opened and checked twice: **at the commit
that cited it**, and **at HEAD today**. `session.py` moved by ~640 lines
between the two (task 84 removed the clause lookahead), so the A.4 citations
are stale at HEAD and both numbers are given rather than one quietly replacing
the other. §4.5 is the table.

This file is a **record and one store read**. Nothing was changed, restarted,
deployed or committed to produce it, and no engine call was made.

---

**It opens with his complaint and it closes with his verdict, and both are
quoted because both are reports to this session:**

> "I've noticed the barge lag, it would be good to fix that."

That is the whole brief. What follows is a measurement that got the answer
half right, a report from him that refuted it, a mechanism, a fix in two
halves, and two of his interruptions in the ledger.

**What this file establishes.** The barge lag had two terms, not one. The
first is the **decision**: from Ryan's first voiced frame to the brain firing
the barge is **p50 522 ms / p90 896 ms**, with a **hard 0.5 s floor** built
out of two constants. Part A measured that, found every span after the
decision to be ≤ 1 ms, and concluded that **"no speech plays after the
cancel"**. That conclusion was **wrong**, and Ryan's ear refuted it before any
instrument did. The second term is the one Part A could not see: the brain
sends audio and control frames on **one FIFO websocket**, the Pi reads it on
**one thread with no queue**, and that thread's PCM write had **no timeout**,
so it parked at the speaker's high water and **could not read the cancel at
all** — waking only as the device drained, then reading and playing the next
PCM, at realtime, until the backlog ahead of the cancel was gone. Up to
**10.861 s** of audio was routinely in that link.

**Why Part A was wrong is the lesson of the whole task, and it is not a
carelessness.** Part A read **the brain's emission** and the shell's handling
of frames arriving *after* the cancel is handled. The audio that keeps playing
arrives **before** the clear, and is exactly *why* the clear is late. **The
instrument sat inside the boundary it was meant to observe across.** It was
rigorous about everything on its own side of that boundary and silent about
the side that mattered, and nothing in its own output could have told it so.

The fix is two halves in one restart: body 0.8.4 makes the reader unparkable
(a `deque` handoff and one writer thread) and makes "no PCM of a cancelled run
plays after it" true **by construction**; the brain bounds the send-ahead at
`SEND_AHEAD_MAX_S = 2.0`, a live window of **[0, 2.020] s**. §7 is the dated
live read of his two validated interruptions, re-derived for this file with
the query beside every number.

---

## 1. The complaint, and the second report that reopened it

Part A was committed at `71d63658` (2026-09-24 03:08:50Z) with the verdict
"the barge lag is the decision, not the buffer". Ryan read it and answered:

> "the barge gate feels more like the 3-5 seconds you said before in reality,
> so I wonder if a buffer is in play? Unless there was a fix I missed"

He was right and Part A was wrong. That report is the hinge of this task: it
is the only instrument that could see across the boundary Part A's instruments
sat inside, and it cost one sentence.

---

## 2. Part A as it was written, kept as it was written

`bench/83/gx10-1/README.md`, read 2026-09-24T03:0x–03:3xZ, reads only. Brain
live on **pid 3485474** (the child of the `uv run brain` wrapper 3485469 —
`MainPID` is the wrapper and was the wrong process to read, which Part A
recorded as one of its own four wrong premises). Body **0.8.3** live on the Pi
as pid 162136.

Bench sessions were excluded by asking for them first and finding none:

```sql
select json_extract(json,'$.session_id') s, count(*) from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge' group by 1 order by 2 desc;
-- ('reachy', 121)   -- one row, no other session
```

**No bench session has ever barged.** All `reachy`, then and now (§7.2
re-reads it at 122).

### 2.1 THE LAG IS THE DECISION, AND IT HAS A HARD FLOOR

From his first voiced frame (`speech-onset.json`'s `first_voiced_wall`, the
stamp `SileroVad.feed` takes at the first voiced frame) to the brain's
`barge-in fired` line:

| onset → decision | n | p50 | p90 | max | min |
| --- | --- | --- | --- | --- | --- |
| direct, from the onset file | **8** | **522.2 ms** | **896.4 ms** | 897.0 ms | 492.6 ms |

Thin, and published as thin. It is corroborated at higher n by a second,
independent instrument — the *arm*, which the log stamps on every barge:

| arm → decision | n | p50 | p90 | max | min |
| --- | --- | --- | --- | --- | --- |
| **pure case**: the only hold is `speech_run_too_short` | **62** | **426.0 ms** | 448.0 ms | 458.0 ms | 319.0 ms |
| all barges | 138 | 453.5 ms | 2,095.1 ms | 4,479.0 ms | 319.0 ms |

Both rows are `bench/83/gx10-1/spans.md`, produced by `spans.py` from
`~/.local/state/hexapod/log/brain.log` plus the store.

**The floor is arithmetic, not a percentile:**

```
MIN_BARGE_SPEECH_RUN_S = 0.4     brain/src/brain/gateway_voice/gates.py:113
min_speech_s           = 0.10    brain/src/brain/gateway_voice/vad.py:205
                        -------
                         0.50 s  before a barge can fire at all
```

Both verified at those exact lines at HEAD `163d2c08` today. Four of the eight
direct rows sit at 492.6–532.8 ms, i.e. on the floor.

### 2.2 EVERY MEASURABLE SPAN AFTER THE DECISION IS ≤ 1 ms

| span | n | p50 | p90 | max |
| --- | --- | --- | --- | --- |
| decision → cancel frame handed to the socket | 138 | 0.0 ms | 1.0 ms | 1.0 ms |
| the `await send()` itself | 120 | 0.0 ms | 0.1 ms | **1,087.0 ms** |

The 1,087 ms was 1 of 120 and Part A could not tell it from an accident. §5.2
identifies it as the rule at depth.

The two spans no instrument can see — cancel sent → the Pi's clear, and
cleared → the device actually silent — were **bounded rather than guessed**:
`output_latency_s = 0.064` (live `/status`) plus one `BLOCKSIZE = 512` block
at 16 kHz = 0.032 s, so **≤ ~96 ms**, plus a link this repo has measured at
18.8 ms p50.

### 2.3 The Pi's `clear()` is a DROP, not a drain

`SpeakerBuffer.clear()` (`audio.py:1075-1101` at Part A's commit) does three
statements under a lock: `self._pending.clear()`, `self._buffered` added to
`cleared_samples` and zeroed, and a generation counter bumped so a writer
parked on back-pressure returns False rather than refilling. **No code path
plays those seconds.** The orienting note's alternative — "a `clear()` that
drains rather than drops" — is not what the code does.

The three seconds survive as the **cost**, not the delay: **48,071 samples per
barge = 3.004 s of speech thrown away**, twice, from the Pi's lifetime
counters against exactly two barges in that process's lifetime — so the buffer
was full at both. Stated as "3.004 s, twice", never as a percentile.

### 2.4 AND THE VERDICT, AS IT STOOD: "no speech plays after the cancel"

This is the part that was wrong, and it is recorded here in the form it was
published in, because the file's value is that the verdict stands beside its
refutation:

> **NO SPEECH PLAYS AFTER THE CANCEL.** `_cancel_run` bumps `_epoch`, drops
> anchors, clears and emits one `playback state="cancelled"`; every later
> `_tick_playback` returns at `if not run.started or run.cancelled` before it
> can emit. Only the ≤96 ms PortAudio already holds can reach the ear. So the
> "robot talks over him" failure is NOT present — the complaint is latency,
> and only latency.
>
> — `71d63658`, 2026-09-24 03:08:50Z; `bench/83/gx10-1/README.md` §4

Every clause of that paragraph is true about the code it cites. The conclusion
does not follow from it.

---

## 3. 2026-09-24 03:29:28Z — the refutation, and why it is the lesson

`20a23d79`, "task 83 A.4: the barge lag is a parked socket reader, and Part A
was wrong", written after Ryan's second report and recorded in
`bench/83/gx10-1/in-flight.md`.

**Part A measured the wrong end of the link.** Its §4 verdict was read from
the *brain's* emission and from the shell's handling of frames arriving after
the cancel is **handled**. That is not the set that matters. The audio that
keeps playing arrives **before** the clear, and is exactly why the clear is
late.

The frames are never "late". The run is not cancelled yet when they are read,
so every epoch guard on the inbound path **correctly passes them**. Part A
looked at those guards, found them sound, and took their soundness as an
answer to a question they do not address.

**The shape, said plainly, because it is the transferable part:** an
instrument that lives inside the boundary it is meant to observe across cannot
see its own bias, and its rigour about its own side is not evidence. Part A
was careful, cross-checked its clocks to the millisecond, published its thin
n, and corrected four of its own premises — and still landed a wrong verdict,
because the one thing it could not do was stand on the Pi's side of the
socket. **The refuting instrument was Ryan's ear.** That is not a decoration
on the finding; it is the finding. (CLAUDE.md took the general rule from this
night at `49b7bb78`: *an instrument sharing a clock or boundary with its
subject cannot see its own bias.*)

---

## 4. The mechanism (A.4) — deterministic, and in three lines of source

Not a fit, not a probability. Three legs, each a line.

### 4.1 One FIFO socket

Both directions of the voice protocol come off **one** starlette `WebSocket`:

```
brain/src/brain/gateway_voice/server.py:145   send_json=websocket.send_json,
brain/src/brain/gateway_voice/server.py:146   send_bytes=websocket.send_bytes,
```

Both bound methods funnel into one ASGI `send` and one `transport.write` on
one TCP stream (`starlette/websockets.py:166,169`;
`uvicorn/protocols/websockets/websockets_sansio_impl.py:432-433,498-506`;
`ws="auto"` resolves to `WebSocketsSansIOProtocol` on this venv — uvicorn
0.52.4, websockets 17.1). So the `barge_in` text frame is **ordered behind
every queued PCM byte**, and the `audio.cancelled` that follows it is behind
that. **There is no second channel and no priority lane.**

### 4.2 One reader thread, no queue

```
body/src/body/shell/audio.py:2174   is_text, payload = ws.recv_message()
                              :2177-2178   if is_text:  self._on_text(payload)
                              :2179-2182   else:        self._on_pcm(payload)
```

`_on_text` is where `barge_in` and `audio.cancelled` are dispatched. Both are
unreachable while the reader is inside `_on_pcm`.

### 4.3 An unbounded blocking write on that thread — the load-bearing line

```
body/src/body/shell/audio.py:2861   ok = self.speaker.write(pcm, speech=True)
```

**No `timeout`.** So `deadline = None` (`:1048`) and the wait loop
(`:1050-1061`) does `self._cond.wait(0.25)` for as long as the buffer sits at
`high_water_samples`. **The other three `speaker.write` call sites all pass
`timeout=1.0`** (`:3475`, `:3503`, `:3518`, all verified at `20a23d79`). The
socket reader was the one that did not.

**So the chain is:** speaker full → the write parks the reader → no text frame
can be read → **the cancel is invisible to the Pi** → the reader is released
only as the device drains → the next PCM is read, written and **played** →
repeat, **at realtime**, until the audio queued ahead of the cancel is
exhausted → only then `_on_text` → `_on_barge_in` (`:2777`) → `_cancel_run`
(`:2950`) → `clear()` (`:2969`).

Part A's "the clear drops its ~3 s buffer instantly" is true. "No speech plays
after the cancel" does not follow from it, and is false whenever anything was
queued in the link.

### 4.4 The code already knew half of it

The comment immediately below that write (`audio.py:2863-2868` at `20a23d79`)
carries rules 19.2 verbatim:

> "A barge-in interrupt can fire while `write()` is blocked on backpressure …
> that one chunk (~450 ms of audio) plays after the interrupt, producing the
> 'audio cuts, tiny gap, fragment plays, cuts again' symptom."

The guard it added covers the **one chunk in hand when the write returns**.
**Nobody asked what the parked reader cannot do while it waits** — which is
read the cancel at all. The hazard was named, in the right place, beside the
right line, for however many months; the question one step past it was never
put.

### 4.5 Line numbers, as cited and at HEAD today

`session.py` lost ~640 lines to task 84 and `audio.py` gained the 0.8.4
handoff, so the A.4 citations are stale at HEAD. Both are given.

| what | cited as (`20a23d79`) | at HEAD `163d2c08` | checked |
| --- | --- | --- | --- |
| `send_json=` / `send_bytes=` | `server.py:145-146` | `server.py:145-146` | unchanged |
| `await self.send(protocol.barge_in())` | `session.py:3599` | **`session.py:2963`** | moved |
| `await self._cancel_tts(notify=True, reason="barge_in")` | `session.py:3605` | **`session.py:2969`** | moved |
| `_send_frames` | `session.py:3232-3262` | **`session.py:2555`+** (now the paced sender) | rewritten by `6f9c9b34` |
| `ws.recv_message()` | `audio.py:2174` | **`audio.py:2289`** | moved |
| `_on_pcm` | `audio.py:2848` | **`audio.py:3005`** | moved, rewritten |
| the unbounded `speaker.write` | `audio.py:2861` | **`audio.py:3155`**, now `write(pcm, speech=True, gen=gen)` on the **writer thread** | fixed |
| the rules-19.2 comment | `audio.py:2862-2868` | n/a (0.8.4 rewrote the block) | **off by one: `:2862` is `run.written_samples`; the comment is `:2863-2868`** |
| the three `timeout=1.0` sites | `audio.py:3475,3503,3518` | **`audio.py:3842,3870,3885`** | moved |
| `_on_barge_in` / `_cancel_run` | `audio.py:2777` / `:2950` | **`:2934` / `:3268`** | moved |
| `MIN_BARGE_SPEECH_RUN_S = 0.4` | `gates.py:113` | `gates.py:113` | unchanged |
| `min_speech_s: float = 0.10` | `vad.py:205` | `vad.py:205` | unchanged |

---

## 5. The send-ahead: nothing in the application bounded it

### 5.1 The producer-side gates did not bind

`_send_frames` looped over 20 ms frames and awaited `send_bytes` with **no
pacing, no sleep and no reference to the Pi's playback position.** The two
constants a reader would reach for:

| candidate bound | literal | live value at the read | binds? |
| --- | --- | --- | --- |
| `clause_lookahead` | 1 | **0** (`BRAIN_CLAUSE_LOOKAHEAD=0` in the environ) | no — the hold is never constructed |
| `CLAUSE_BUFFER_MAX_S` | 2.0 s | 2.0 s | **no** — it is the *hold's* budget, and there is no hold |

So the only bound was the transport. `in-flight.md` computed it as ~388 KB ≈
8.1 s plus the Pi's 3.0 s speaker = **~11.1 s**, "agreeing with the observed
peak to 2 %". **`6f9c9b34` corrected that arithmetic**, and the corrected
figure is the one this file carries: the brain can only have in flight what
the Pi **advertises**, and `ss -tmi` reads `snd_wnd 86,528`, not the Pi's
whole `rb131072` — so

> **~344 KB ≈ 7.2 s below the application, plus the Pi's 3.0 s speaker buffer
> = a ~10.2 s pipeline, against a 10.861 s observed maximum** over 465 live
> `tts_trace` rows.

They agree well; they do not agree to 2 %, and the earlier claim that they did
was an artefact of the over-count. Per-reply **peak** send-ahead, reconstructed
from `tts_trace.chunks` (`[index, bytes, t_received_ms, t_sent_ms]`, all
numeric — no clause text was read) as
`max_i( Σbytes_i/(2·rate) − (t_sent_i − t_sent_0)/1000 )`:

| n traces | p50 | p90 | p95 | max |
| --- | --- | --- | --- | --- |
| **465** | 2.71 s | 5.99 s | 7.53 s | **10.861 s** |

And the link really is full, as a rule rather than as an incident. `ss -tmi`
on the voice socket (`192.168.88.1:18800 ↔ 192.168.88.2:38882`), gx10-1 side:

```
busy:105851ms  rwnd_limited:90816ms(85.8%)   tb191488  snd_wnd:86528
```

**~85 % of that socket's sending life has been spent blocked on the Pi's
receive window** (85.8 % at the `in-flight.md` read, 85.5 % at the 0.8.4 read
— two readings of a live counter about an hour apart).

### 5.2 The 1,087 ms outlier is the rule at depth

`send()` awaits `self.writable` *before* writing; `writable` is cleared by
`pause_writing` at asyncio's 65,536 B high water and set again by
`resume_writing` at the 16,384 B low water, and **uvicorn never calls
`set_write_buffer_limits`** for websockets (grepped, no hit). A brain at the
high water cannot hand the socket the barge frame until **49,152 bytes have
drained = 1.024 s at 48,000 B/s**. Part A measured that span at **1,087 ms**
max over 120 barges. Same number to 6 %. It settles Part A's open question,
and it is a **second** term landing on top of the in-flight playout: the brain
is stalled for it and the Pi keeps playing throughout.

### 5.3 What Ryan hears, decomposed

**0.5 s decision gate + the in-flight tail + the ~1.0 s asyncio stall.** The
derivable per-barge lead (`speaking_audio_ms − speaking_elapsed_ms`, a
one-sided bound, n = 89 of 121) is p50 0.62 s, p90 2.69, p95 4.13, max 6.43,
with 8 of 89 exceeding the Pi's 3.0 s buffer outright. **The in-flight term is
a TAIL** — seconds on roughly the worst tenth of barges. Part A's decision
term is real and was never wrong; it was simply never the whole of what he
hears. His "3–5 seconds" is the sum.

---

## 6. Part B, both halves, in one restart

Body 0.8.4 (`84c5d24f`, 04:26:56Z) and the brain's pacer (`6f9c9b34`,
04:27:27Z). Deployed 04:34Z; `brain_started` in the ledger at
**2026-09-24T04:35:23.783Z** (`ledger.id = 583455`).

### 6.1 The body: a handoff, so the reader cannot be parked

A `deque` under a `Condition`, and **one new tracked thread**
(`body-pcm-writer`, spawned at `audio.py:2693`) as the only thing in the
module allowed to block on the speaker. `_on_pcm` resamples, appends, returns.

```
body/src/body/shell/audio.py:271   PCM_HANDOFF_TIMEOUT_S = 0.25
body/src/body/shell/audio.py:291   PCM_HANDOFF_DEPTH_S   = 16.0
```

`PCM_HANDOFF_TIMEOUT_S` is now **the only interval for which the reader can be
unable to read a text frame**, and it is `SpeakerBuffer.write`'s own poll
interval — one number in the file, not two. `PCM_HANDOFF_DEPTH_S = 16.0 s`
absorbs the ~7.2 s below the application plus the 10.861 s observed peak.

**"No PCM of a cancelled run plays after it" is now true BY CONSTRUCTION**,
not by a window in which it was not observed. `_cancel_run`
(`audio.py:3268`) orders **flag under the lock → discard the handoff → clear**,
and a new `gen` argument closes both interleavings: if the clear lands after
the writer read `clears`, the buffer refuses the chunk under its own lock; if
before, the flag was set before it too. There is no third order.

0.8.4 also owed two things this task had made visible: a `speaker_report` on
the **cancel** path (§7 is the first two rows that record has ever produced),
and `underruns_speech`/`underruns_filler`, because a per-reply underrun total
cannot answer "did the speaker starve on THIS reply" when an ambient-filler
stop inside the window counts in it.

### 6.2 AND THE FIX EVERYONE PROPOSES FIRST WOULD NOT HAVE WORKED

This is worth as much as the fix. The obvious repair is a bounded `timeout` on
that write. It hands the reader **a cancel flag that nothing can set**:

> `run.cancelled` becomes true for a barge only via `_on_text` →
> `_on_barge_in` / `_on_audio_cancelled` — **both dispatched on the very
> thread that is blocked, from the very socket it is not reading.**

All a timeout buys is a *bounded* park, after which the only way to make
progress is to **drop the chunk** — on a link measured at `rwnd_limited`
~85 % — punching a hole in ordinary speech on most replies to cure one barge
in ten. **It would have passed a careless test**: the barge would get faster,
and the cost would land somewhere nobody was looking. It was verified in the
source before the design was chosen, not after.

### 6.3 The brain: `SEND_AHEAD_MAX_S = 2.0`, argued from a curve

```
brain/src/brain/gateway_voice/protocol.py:111   SEND_AHEAD_MAX_S = 2.0
brain/src/brain/gateway_voice/protocol.py:62    TTS_FRAME_MS = 20
```

A **virtual playback clock**, not a sleep per frame: `_pace_deadline`
(`session.py:2593-2628`) is the instant the audio already handed to
`send_bytes` finishes playing. Per frame — clamp forward to `now` if it has
fallen behind (a reply that stalled must not be **owed** a burst afterwards,
which is exactly how a naive `audio_sent − wall_elapsed` would put ten seconds
back in the link after one hole), wait only the excess over the bound, send,
advance. The wait is **interruptible**: `_cancel_tts` sets `_pace_wake`
(`session.py:2726-2727`), so a barge never waits on a timer.

**First-audio latency is protected structurally, not by a special case.**
`ahead` is audio sent and not yet played, so it cannot exceed the bound until
`bound` seconds are already out of the door: the first frame finds
`ahead == 0`, and every frame of the first 2 s goes out in a burst at exactly
the speed it did before. Pacing engages only once the cushion it protects
exists.

**The constant was argued from the curve, not taken from the brief.** Pacing
the socket throttles the *producer* with it (one coroutine reads the engine's
body and sends), so the bound must exceed a production stall: the engine's
first byte is p50 583 ms / p90 624 ms and the inter-chunk gap p99 1.003 s, so
2.0 s is 3.4× the first byte and clear of the p99. A simulation over the same
465 traces counts the dead air each bound would have caused:

| bound | dead air over 465 replies | verdict |
| --- | --- | --- |
| 1.5 s | **41.4 s** | **2.5× the dead air of 2.0 s** |
| **2.0 s** | **16.8 s** | chosen |
| 2.5 s | — | buys back **22 ms a reply**, pays **0.5 s onto every worst-case barge** |

(The agent's first simulation double-counted underruns and produced a 566 s
outlier; the table above is the corrected one, and the fault is recorded
rather than the table quietly replaced.)

### 6.4 The live window is stated as bounds, and the boot line prints the enforced figure

In flight is `[0, SEND_AHEAD_MAX_S + TTS_FRAME_MS/1000] = **[0, 2.020] s**`,
because the pacer releases at the bound and then hands over one more frame.
Three things can only make it smaller: the knob is **absent** from the running
process's environ, `_seconds()` reads junk as the default rather than 0, and
the only transformations are negative → 0 and unparseable → 2.0.

Re-checked today against the **live** brain, **pid 62488** (the child of
wrapper 62483 — `MainPID` is the wrapper and is the wrong process to read),
by matching the name and never printing a value:

```
$ python3 -c "
names=[n.split(b'=',1)[0].decode() for n in
       open('/proc/62488/environ','rb').read().split(b'\0') if b'=' in n]
for k in ('BRAIN_VOICE_SEND_AHEAD_MAX_S','BRAIN_CLAUSE_LOOKAHEAD','BRAIN_DECODE_PACING'):
    print(f'{k}: {\"PRESENT\" if k in names else \"ABSENT\"}')
"
BRAIN_VOICE_SEND_AHEAD_MAX_S: ABSENT
BRAIN_CLAUSE_LOOKAHEAD: ABSENT
BRAIN_DECODE_PACING: PRESENT
```

Names matched, no value read and none printed, no environ dumped. The first
line is the one this section needs: **the knob is not set, so the literal 2.0
is the live value and `[0, 2.020]` is the live window.** The second is §9
item 7 — the lookahead knob is not `0` any more, it is gone.

And the boot line prints **the enforced figure, not the knob** — the label
would not be the arithmetic — pinned by exact string equality so it cannot
drift from the constant (`app.py:1146` `log_send_ahead`, emitted at `:1175`,
called at `:1721`):

```python
log.info(
    "voice: send_ahead_max_s=%.2f (in flight <= %.3f s of audio beyond "
    "realtime, incl. the %d ms frame in hand)",
    bound, bound + voice_protocol.TTS_FRAME_MS / 1000.0, voice_protocol.TTS_FRAME_MS,
)
```

---

## 7. LIVE, 2026-09-24 07:16–07:17Z — his two validated interruptions

Ryan interrupted the robot twice and then reported:

> "the barge fix is working, validated"

**This read was taken fresh for this file at 2026-09-24 17:1xZ**, read-only
(`?mode=ro`, `uri=True`), columns by name, no `select json` on any
text-bearing source. Every figure below is this session's own re-derivation,
not a copy of the handoff's.

### 7.1 The two rows

```python
import sqlite3
db = sqlite3.connect('file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro', uri=True)
db.row_factory = sqlite3.Row
db.execute("""
select id, ts,
       json_extract(json,'$.run_id')            run_id,
       json_extract(json,'$.end_reason')        end_reason,
       json_extract(json,'$.cleared_samples')   cleared_samples,
       json_extract(json,'$.clears')            clears,
       json_extract(json,'$.buffered_max')      buffered_max,
       json_extract(json,'$.underruns_speech')  underruns_speech,
       json_extract(json,'$.underruns_filler')  underruns_filler,
       json_extract(json,'$.behind_ms')         behind_ms
  from ledger
 where source='gateway' and json_extract(json,'$.event')='body.speaker'
   and json_extract(json,'$.end_reason')='cancelled'
 order by id
""")
```

| | **id 589522**, 07:16:59.800Z | **id 589620**, 07:17:28.536Z |
| --- | --- | --- |
| `run_id` | `r870cec039daf` | `rda80eb7c46d7` |
| `end_reason` | `cancelled` | `cancelled` |
| `cleared_samples` | **21,600 = 1.350 s** | **17,088 = 1.068 s** |
| `clears` | 1 | 1 |
| `buffered_max` | 21,600 = 1.350 s | **32,696 = 2.043 s** |
| `underruns_speech` / `underruns_filler` | **0 / 0** | **0 / 0** |
| `behind_ms` | **0.0** | **920.2** |

Seconds are `samples / 16000` (`SPEAKER_RATE`); `device_rate` on the row reads
16000. Every figure matches the handoff's to the sample.

**`cleared_samples` 1.350 s and 1.068 s against the 3.004 s every barge threw
away before.** `underruns_speech = 0` on both says the speaker did not starve
while the paced reply played — the bound did not buy the barge by making the
robot stutter.

### 7.2 The controls, in the same call as the numbers

All-time, no window, no `ts` bound anywhere:

```sql
select json_extract(json,'$.end_reason') er, count(*) n, min(ts), max(ts)
  from ledger where source='gateway' and json_extract(json,'$.event')='body.speaker'
 group by 1 order by 2 desc;
```

| `end_reason` | n (17:1xZ today) | n at the validation read (07:17:54.880Z) |
| --- | --- | --- |
| `drained` | 34 | 22 |
| `cancelled` | **2** | **2** |
| `deadline` | 1 | 1 |
| **total** | **37** | **25** |

The handoff's "25 rows — drained 22, deadline 1, cancelled 2" was exact **as
of 07:17:54.880Z**; twelve more `drained` rows have accrued since, through
15:40:20.491Z. **`cancelled` is still 2.**

**That record was structurally impossible before 0.8.4.** `_emit_speaker_report`
had exactly one caller — `_tick_playback`'s end branch, reached only once
`run.ended` — and `_cancel_run` sets `cancelled`, at which point
`_tick_playback` returns nineteen lines earlier. `bench/83/gx10-1/census.md`
counted **0 of 121 barges with a `speaker_report`**, and all 14 `body.speaker`
rows then in the store carried `cleared_samples: 0, clears: 0`. Re-read today,
the barge control is:

```sql
select json_extract(json,'$.session_id') s, count(*) n, min(ts), max(ts) from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge' group by 1;
-- ('reachy', 122, 2026-09-12T01:21:16.477Z, 2026-09-24T07:16:59.797Z)
-- one row; still no bench session has ever barged
select json_extract(json,'$.why') why, count(*) from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped' group by 1;
-- ('barge', 122)   -- the control on `why`: there is no other kind of drop
```

### 7.3 Before and after, on the one quantity both eras record

`underruns_speech` exists **only** on 0.8.4 rows (it was added in the same
commit as the fix, and the brain's parser with it), so the era split needs no
`ts` cutoff and cannot be got wrong by a boundary second:

```sql
select case when json_extract(json,'$.underruns_speech') is null
            then 'pre-0.8.4' else 'post-0.8.4' end era,
       count(*) n,
       min(json_extract(json,'$.buffered_max')) mn,
       max(json_extract(json,'$.buffered_max')) mx,
       sum(json_extract(json,'$.buffered_max') >= 48000) at_or_over_cap,
       sum(json_extract(json,'$.buffered_max') >  32320) over_2020ms
  from ledger where source='gateway' and json_extract(json,'$.event')='body.speaker'
 group by 1;
```

| era | n | `buffered_max` min | max | **rows at/over the 48,000 cap** | rows over 32,320 (= 2.020 s) |
| --- | --- | --- | --- | --- | --- |
| pre-0.8.4 | 15 | 23,296 = 1.456 s | **57,248 = 3.578 s** | **12 of 15** | 12 |
| post-0.8.4 | 22 | 10,240 = 0.640 s | 33,400 = 2.087 s | **0 of 22** | 12 |

**That is the contrast the fix predicts, and it is falsifiable in the right
column.** Before: twelve of fifteen replies drove the Pi's speaker to or past
its 48,000-sample high water, and every barge cleared 48,071 = 3.004 s with
the buffer at its cap — the observable signature of a just-released parked
writer. After: **not one row of twenty-two reaches the cap**, and the maximum
across the whole post-fix population is 33,400 samples = 2.087 s.

### 7.4 The falsifiable prediction, restated honestly

The claim carried into this file was: *"`buffered_max` now peaks at 2.043 s
against an enforced 2.020 s window — 23 ms over, inside one 20 ms frame; a
single row above the bound would have refuted it, and there was none."*

**Checked today, that is wrong as stated, and it is corrected rather than
repeated.** 2.043 s is the maximum over the **two cancelled rows**, not over
the population. Over all 22 post-0.8.4 rows, **twelve are above 32,320 samples
(= 2.020 s)**, and one of them predates the validation read:

```sql
select id, ts, json_extract(json,'$.end_reason') er, json_extract(json,'$.buffered_max') bm
  from ledger where source='gateway' and json_extract(json,'$.event')='body.speaker'
   and json_extract(json,'$.underruns_speech') is not null
   and json_extract(json,'$.buffered_max') > 32320
 order by 4 desc;
```

| id | ts | `end_reason` | `buffered_max` | over 2.020 s by |
| --- | --- | --- | --- | --- |
| 597981 | 15:38:58.621Z | drained | 33,400 = 2.0875 s | **+67.5 ms** |
| 588788 | **07:11:05.847Z** | drained | 33,144 = 2.0715 s | +51.5 ms |
| 589139 | 07:13:58.527Z | drained | 33,056 = 2.0660 s | +46.0 ms |
| 597822 | 15:38:32.286Z | drained | 33,056 = 2.0660 s | +46.0 ms |
| 598137 | 15:39:46.979Z | drained | 32,971 = 2.0607 s | +40.7 ms |
| 588558 | 07:09:56.726Z | drained | 32,952 = 2.0595 s | +39.5 ms |
| 588656 | 07:10:19.304Z | drained | 32,896 = 2.0560 s | +36.0 ms |
| 589276 | 07:14:55.046Z | drained | 32,843 = 2.0527 s | +32.7 ms |
| 598413 | 15:40:20.491Z | drained | 32,760 = 2.0475 s | +27.5 ms |
| **589620** | **07:17:28.536Z** | **cancelled** | **32,696 = 2.0435 s** | +23.5 ms |
| 597181 | 15:37:09.157Z | drained | 32,576 = 2.0360 s | +16.0 ms |
| 597434 | 15:37:32.415Z | drained | 32,544 = 2.0340 s | +14.0 ms |

**But `buffered_max` was never the bound's own instrument, and reading it as
one is the label-not-the-arithmetic fault.** The brain's pacer bounds *audio
sent and not yet played on the brain's virtual clock*. `buffered_max` is the
**Pi's** `SpeakerBuffer` depth, and the Pi does not begin playing until
`prefill_samples` are buffered:

```
body/src/body/shell/audio.py:205    PREFILL_MS = 80.0
body/src/body/shell/audio.py:1003   self.prefill_samples = int(rate * prefill_ms / 1000.0)
                                    -> 1,280 samples = 80.0 ms at 16 kHz
```

That head start — plus the device's own `output_latency_s = 0.064` — is not in
the brain's clock, so the Pi's buffer legitimately sits **above** the brain's
window by up to that much. **Every excess observed is 14.0–67.5 ms, and all
twelve are inside the 80 ms prefill.** The bound holds; the quantity that
tests it directly is not in any row, which is §8.3.

The prediction that *is* structural and *was* falsifiable in these rows is the
one in §7.3: **0 of 22 post-fix rows at the 48,000-sample cap, against 12 of
15 before.** A single post-fix row at the cap would have said the reader was
still being parked. There is none.

### 7.5 n = 2, and the statistical claim is nil

Two cancelled rows. **No percentile, no rate, no trend can be read off them**,
and none is claimed here. What they carry is categorical and that is why they
are worth recording: a row shape that could not exist eighteen hours earlier
now exists, twice, with `cleared_samples` at a third of the old fixed 3.004 s
and `underruns_speech = 0`. The **population** evidence is §7.3's 22 rows
against 15. The **validation** is Ryan's ear, and it is the same instrument
that refuted Part A.

### 7.6 One thing the read found that the record did not say

The second interruption (07:17:28.536Z, `rda80eb7c46d7`) has **no
`speech_dropped` row**. The barge count since the restart is **one**:

```sql
select id, ts, json_extract(json,'$.run_id') run_id from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge' and ts > '2026-09-24T04:35:19';
-- id=589520  ts=2026-09-24T07:16:59.797Z  run_id=r870cec039daf     -- one row
```

The second one is visible only as `speech_cancelled reason='barge_in'`
(`ledger.id = 589616`, 07:17:28.534Z) and the `cancelled` speaker_report two
milliseconds later. The reason is Part A's own footnote — `SpeechFloor.barge`
writes nothing when the floor is already empty, which is why the log holds 138
barges against the store's 121 — and here it is the **interesting** case:
`speech_outcome_set why='audio.end'` fired at **07:17:27.579Z**, a second
earlier. **The brain had finished sending the reply and considered it over;
the Pi still had 1.068 s of it to play, and he interrupted that.** `behind_ms
= 920.2` on the row is the same gap measured on the Pi's own clock. That
residue is precisely what the 2.0 s bound caps and what used to be 3.0 s of
buffer plus up to 7.2 s of socket.

---

## 8. Two gaps, stated not glossed

### 8.1 No `pcm_handoff` counter moved — and that is the design working, not a measurement of it

`PCM_HANDOFF_DEPTH_S = 16.0` was sized to absorb ~7.2 s of transport plus a
10.861 s peak; with the send-ahead now bounded at 2.020 s it should never
fill, and nothing suggests it did. **But this file cannot show you that from
the store.** The handoff counters live on the Pi's `/status`
(`audio.py:4060-4072`) and are **not carried on the `speaker_report` frame** —
the frame's fields are exactly

```
behind_ms, buffered_end, buffered_max, cleared_samples, clears, device_rate,
end_reason, event, filler_dropped_samples, frame_ts, run_id, session_id,
underruns, underruns_filler, underruns_speech
```

(`select distinct je.key from ledger, json_each(ledger.json) je where
source='gateway' and json_extract(ledger.json,'$.event')='body.speaker'`),
and:

```sql
select count(*) from ledger where json like '%pcm_handoff%';   -- 0
```

**Recorded as a figure with no reproducible command from the store, dated
2026-09-24** (results 75 set that precedent today). The instrument it needs is
either a `/status` read — which this session did not take, because the robot
was out of scope — or `pcm_handoff_max` / `pcm_handoff_drops` carried onto the
`speaker_report` frame, where every other per-reply counter already is.

### 8.2 The onset-to-silent span is still not computable

`_cancel_run` (`audio.py:3268`) **stamps no clock**. Read at HEAD today: it
takes the lock, sets `cancelled`, bumps `_epoch`, drops anchors, discards the
handoff, clears, sends `tts_cancel`, emits `playback state="cancelled"`, emits
the speaker_report — and writes no wall stamp and no `samples_out` of the
clear anywhere. `behind_ms` on a cancelled row is documented in the method's
own docstring as **neither a measurement nor a bound** on that path: it is the
wall time since `audio.end` if one ever came and 0.0 if it did not.

So Part A's span D (cancel sent → the Pi's clear) and span E (cleared → the
device actually silent) remain **n = 0**. The field was named as missing in
Part A §6 and is **now task 93's**: `774b540d` ("stamp the barge decision and
cancel send so the onset-to-silent span is computable") is a **brief edit
only** — `git show --stat 774b540d` is 12 lines added to
`docs/tasks/93-camera-abort-on-voice.md` and no code.

### 8.3 (Added by this read) The bound's own instrument does not exist

§7.4: nothing in the store records *audio sent and not yet played on the
brain's clock*. `buffered_max` is the nearest stand-in and it is offset by the
Pi's 80 ms prefill and 64 ms device latency. The instrument that would test
`[0, 2.020]` directly is one field: the pacer's `ahead` at its maximum over
the reply, on the `tts_trace` row it already writes.

---

## 9. What was wrong when checked, today

Checked against HEAD `163d2c08` and the live store, 2026-09-24 17:1xZ.

1. **The `buffered_max` bound claim (§7.4).** "`buffered_max` peaks at 2.043 s
   … a single row above the bound would have refuted it, and there was none"
   is wrong: **12 of 22** post-0.8.4 rows are above 32,320 samples, to
   **+67.5 ms**, and one of them (`id 588788`, 07:11:05Z) predates the
   validation read. The excesses are all inside the Pi's 80 ms prefill and the
   bound is not refuted — but the *test* as stated was not the test that was
   run. The structural prediction that **was** falsifiable and **was** met is
   0 of 22 at the 48,000 cap against 12 of 15 (§7.3).
2. **The `speaker_report` control has moved: 37 rows, not 25** (drained 34,
   deadline 1, cancelled 2). 25/22/1/2 was exact at 07:17:54.880Z and is
   reproduced above as a dated reading, not as the current control.
3. **The second interruption is not a recorded barge** (§7.6). One
   `speech_dropped why='barge'` row since the restart, not two; the second is
   `speech_cancelled reason='barge_in'` on a floor the brain had already
   closed.
4. **The send-ahead figures.** The brief for this file carried ~344 KB /
   7.2 s / 10.2 s / 465 traces, which is `6f9c9b34`'s **corrected**
   arithmetic and is what §5.1 records. `bench/83/gx10-1/in-flight.md` still
   carries the superseded ~388 KB / 8.1 s / 11.1 s / 450 traces and the "agree
   to 2 %" claim. **Not fixed**: `bench/83/` is committed and out of this
   file's scope. The mechanism it supports is unaffected.
5. **The rules-19.2 comment citation is off by one.** `20a23d79` says
   `audio.py:2862-2868`; `:2862` is `run.written_samples += len(pcm) // 2` and
   the comment is `:2863-2868`. The line the finding turns on, `:2861`, is
   right.
6. **Every `session.py` line number in A.4 is stale at HEAD** by ~636 lines
   (§4.5). `:3599` → `:2963`, `:3605` → `:2969`. A reader opening those
   numbers today lands in the middle of something else.
7. **`CLAUSE_BUFFER_MAX_S` no longer exists.** A.4 recorded it as inert
   because `BRAIN_CLAUSE_LOOKAHEAD=0` meant the hold was never constructed.
   Task 84 then removed the lookahead outright: at HEAD the only occurrence of
   the name in `brain/` is a comment at `protocol.py:73` explaining that it
   did not bind. The knob is **absent from the live process's environ** too
   (§6.4) — it is not `0` any more, it is gone.
8. **From Part A, kept because it is the trap that keeps recurring:** the
   brain's pid is the **child**, not `MainPID`. It was 3485474 (not 3485469)
   at the Part A read and it is **62488** (not 62483) today. Part A had sent
   agents to read the wrapper's environ and every knob reading came out right
   **by inheritance, not by method** — it would not have, had the child been
   exec'd with a modified environment.

---

## 10. Provenance

**Every number in this file traces to one of four places**, and none of them
is prose:

| source | what it carries |
| --- | --- |
| `bench/83/gx10-1/README.md`, `census.md`, `spans.md` (+ the two scripts, both re-runnable) | Part A's spans, the census, the floor arithmetic, the n's |
| `bench/83/gx10-1/in-flight.md` | the mechanism, the `ss -tmi` read, the lead distribution — with §9 item 4's superseded transport arithmetic |
| commits `71d63658`, `20a23d79`, `84c5d24f`, `6f9c9b34`, `378bfdad` | the verdicts as published, the design arguments, the corrections |
| this session's store read, 2026-09-24 17:1xZ, `?mode=ro` | all of §7, and §8.1's zero |

The source line numbers were opened at both `20a23d79` and HEAD `163d2c08`
(§4.5). The two figures this file could **not** reproduce are named as such
and dated: §8.1's handoff counters, and §7.4's `ahead` at its maximum.

**Record.** No transcript, partial, clause or turn text of any length appears
in this file. `turn_cut.partial`, `tts_trace` clause text and `turns.text`
were never selected; `select json` was not run on any text-bearing source; the
one whole-row read taken was `json_each` over `body.speaker` for **key names
only**. Only ids, stamps, sample counts, byte counts, milliseconds and counts
appear above. The one environ read matched three names and printed a boolean
per name, never a value.

---

**Ryan, 2026-09-24, on the two interruptions above:**

> "the barge fix is working, validated"

Task 83 closes on his ear, which is the same instrument that opened it and the
same one that refuted Part A. What is still open is not the mechanism: it is
§8.2's span, which needs one clock stamp in `_cancel_run`, and which is now
task 93's.

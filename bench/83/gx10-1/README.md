# Task 83 Part A: the barge lag, measured end to end (gx10-1)

Read 2026-09-24T03:0x–03:3xZ. **Reads only** — no code changed, no knob moved,
nothing restarted, nothing deployed. Brain live on pid 3485474 (child of the
`uv run brain` wrapper 3485469) throughout; body 0.8.3 live on the Pi as
pid 162136, started 2026-09-24 01:40:53 BST = **2026-09-24T00:40:53Z**.

Scripts here, both run, both re-runnable:

| file | what it does | output |
| --- | --- | --- |
| `census.py` | A.1's per-barge stamps out of the store alone | `census.md` |
| `spans.py`  | A.2's four spans out of `brain.log` + the store | `spans.md` |

## clocks, named per column

* **gx10-1, UTC** — `ledger.ts`, `runs.ts`, and every line of
  `~/.local/state/hexapod/log/brain.log` (`2026-09-24 01:06:47,504` is the same
  instant as `ledger.ts = 2026-09-24T01:06:47.504Z`; checked on the barge rows).
* **Pi, BST** — every `journalctl -t hexapod-body` stamp, exactly one hour
  ahead. Verified against body 0.8.3's own self-converting line, not assumed:
  `Sep 24 03:49:51 … speaker underrun wall=2026-09-24T02:49:51.214Z`.
* **Pi monotonic** — `behind_ms`, `buffered_max`, `output_latency_s`. Never
  differenced against anything on gx10-1.

No cross-box join was needed for any span reported below, because **no Pi-side
stamp of the clear exists** (see "what the data cannot settle").

## bench sessions, excluded before anything was counted

`runs.session_id` holds 36 distinct ids, 35 of them benches or probes
(`bench19-speak`, `reachy-iv`, `ceiling-*`, `bench-56-*`, `bench-73-d4-*`, …).
The barge predicate was run without a session filter as the control:

```sql
select json_extract(json,'$.session_id') s, count(*) from ledger
 where source='gateway' and json_extract(json,'$.event')='speech_dropped'
   and json_extract(json,'$.why')='barge' group by 1 order by 2 desc;
-- ('reachy', 121)   -- one row, no other session
```

**No bench session has ever barged.** All 121 are `reachy`. The brain log
agrees independently: all 138 `barge-in fired` lines name `reachy` on the floor
line. `runs.state` is upper case and was read that way where it was read.

---

## 1. The correction that makes the rest of this readable

**`speech_dropped.ts` is not the decision.** It is written by
`floor.barge` → `drop_speech`, and `floor.barge` runs *after*
`_barge_in()`'s `await self.send(protocol.barge_in())` (`session.py:3599-3601`).
Taking it as the decision folds the send into the decision and hides the term
this task is hunting. On the most recent barge that difference is **1,087 ms**:

```
02:49:43,137  voice: barge held by speech_run_too_short (audible via playback)   <- the arm
02:49:43,521  voice: barge-in fired (audible via playback)                       <- THE DECISION
02:49:43,521  voice: barge-in on speech onset during playback                    <- just before send()
02:49:44,608  voice: barge on reachy (run r9de48ce82e5c) clears the speaker …    <- send() returned
```

and `ledger.id=578902`, the `speech_dropped` row, carries `02:49:44.608Z`.

So the decision stamp used below is the brain log's `barge-in fired`, and
`census.md`'s `decision_ts` column is the floor row — a **1,088 ms upper
bound**, not the decision. Both are published rather than one quietly replacing
the other.

The arm line at `43,137` is an independent check on the onset instrument: the
onset file published `open_wall = 1790218183.1371696` = `02:49:43.137Z` for the
same utterance. The two agree to the millisecond.

## 2. The four spans

`spans.md` has the per-barge rows. Query/derivation for each is given with it.

### A. onset → decision — **THE LAG**

*onset* = `speech-onset.json`'s `first_voiced_wall`, the wall stamp
`SileroVad.feed` takes at the first voiced frame (`speech_onset.py`,
`vad.py:344`). **Chosen over the STT's first partial** because the STT partial
is 300–400 ms downstream of it and is not what arms the barge — `_arm_barge`
is called from `speech_start`, the Silero event, and the gates are asked from
that moment on. The partial is an *input* to two of the six gates, not the
trigger.

The onset is published to a file, and the only way it reaches the store is
perception's `onset` block when it happens to read it, so the direct
measurement is thin:

```sql
select id, ts, json from ledger
 where source='perception' and json like '%first_voiced_wall%' order by ts;
-- 116 publications, 2026-09-20T21:43:48Z .. 2026-09-24T02:49:47Z
```
matched to a fire symmetrically — `first_voiced_wall <= fired` **and**
`read_ts >= fired` — so an onset the file had already replaced cannot be taken.

| n | p50 | p90 | max | min |
| --- | --- | --- | --- | --- |
| **8** | **522.2 ms** | **896.4 ms** | **897.0 ms** | 492.6 ms |

Corroborated at higher n by the arm, which the log stamps on every barge.
The arm is one audio frame after Silero's `speech_start`, which is
`min_speech_s = 0.10 s` (`vad.py:205`) after `first_voiced_wall` — measured at
128 ms on the one barge where both stamps exist.

Which holds belong to which arm is decided by a property of the writer, not by
a guess about timing: `_arm_barge` sets `self._barge_logged = ""`
(`session.py:3541`) and `_maybe_barge` logs only on a change of reason, so **two
consecutive holds with the same reason are an arm boundary**. A 5 s gap is the
second boundary, because an arm cannot outlive one Silero speech run.

| span | n | p50 | p90 | max | min |
| --- | --- | --- | --- | --- | --- |
| arm → decision, **pure case**: the only hold is `speech_run_too_short` | **62** | **426.0 ms** | 448.0 ms | 458.0 ms | 319.0 ms |
| arm → decision, all barges | 138 | 453.5 ms | 2,095.1 ms | 4,479.0 ms | 319.0 ms |

The pure case is the speech-run gate's own cost and nothing else: no partial
arrived, no audibility flicker. `MIN_BARGE_SPEECH_RUN_S = 0.4 s`
(`gates.py:113`), measured on the endpointer's audio clock, and 426 ms is it
plus one frame. Two independent instruments therefore agree:
`0.10 s` (Silero min-speech) + `0.40 s` (the gate) ≈ **0.5 s floor**, and the
onset-file measurement's floor is 492.6–532.8 ms on four of its eight rows.

### B. decision → cancel frame handed to the socket

`barge-in fired` → `barge-in on speech onset during playback`, the line
immediately before `await self.send(protocol.barge_in())`.

| n | p50 | p90 | max |
| --- | --- | --- | --- |
| 138 | 0.0 ms | 1.0 ms | 1.0 ms |

### C. the `await send()` itself

Entry line → `SpeechFloor.barge`'s line, which is the first statement reached
after the send returns. n is 120 and not 138 because `SpeechFloor.barge` logs
nothing when the floor was already empty (18 barges, `run_id` null).

| n | p50 | p90 | max | mean |
| --- | --- | --- | --- | --- |
| 120 | 0.0 ms | 0.1 ms | **1,087.0 ms** | 9.2 ms |

**This is not the Pi's receipt.** It is how long the gateway's own websocket
took to *accept* the frame. It matters because that websocket is the same
object that carries the reply's PCM — `server.py:145-146` passes
`websocket.send_json` and `websocket.send_bytes` from one `websocket` — so a
`barge_in` text frame is queued behind every PCM byte already written to it.
One barge in 120 paid 1,087 ms for that.

### D. cancel sent → the Pi's clear

**NOT MEASURABLE.** Nothing stamps it on either side. `_on_barge_in`
(`audio.py:2777`) → `_cancel_run` (`audio.py:2950`) → `speaker.clear()` is
synchronous and silent: no log line, no counter with a time on it, and the one
frame it does emit — `_emit_playback(run, "cancelled", force=True)` — is
consumed into the brain's in-memory `PLAYBACK` registry (`app.py:104,1784`)
and written to no ledger row.

The zero is shown a window it must find rows in, with a control on a sibling
field of a frame that IS recorded:

```sql
select json_extract(json,'$.event') e, count(*) from ledger
 where json_extract(json,'$.event') like 'body.%' group by 1 order by 2 desc;
-- body.pose 363889 | body.rest 1983 | body.emotion 471 | body.sfx 212
-- | body.speaker 14          -- no body.playback, ever

select count(*) from ledger where json like '%samples_played%';   -- 0
select count(*) from ledger where json like '%buffered_max%';     -- 14 (control)
```

`samples_played` is the `playback` frame's own field and appears nowhere in the
store; `buffered_max` is `speaker_report`'s and the same reader finds all 14.
The `playback` frame is genuinely unrecorded, not merely unfound.

### E. cleared → the device actually silent

**NOT MEASURABLE**, and bounded rather than guessed. `clear()` empties the
shell's `_pending`; what survives it is only what PortAudio already holds:
`output_latency_s = 0.064` (live `/status`, read 03:1xZ) plus one
`BLOCKSIZE = 512` block at `SPEAKER_RATE = 16000` = 0.032 s. **≤ ~96 ms.**

### Which term is the lag Ryan feels

**The decision. Specifically the speech-run gate.**

Everything after the decision that any instrument can see is ≤ 1 ms, and the
two spans no instrument can see are bounded above by ~96 ms of device latency
plus a link the same repo measured at 18.8 ms p50. The decision is
**p50 522 ms and p90 ~900 ms from Ryan's first voiced frame**, with a tail to
4.5 s when a short partial or an audibility flicker holds the gate longer. It
is ~85 % of everything measurable and it has a hard floor of 0.5 s built out of
two constants.

The one caveat that is not settled, and is flagged rather than folded in: the
cancel frame shares a socket with the PCM, and span C shows that costing a
second once in 120.

---

## 3. Did the three-second buffer story survive contact with the stamps?

**No — not as a term in the lag.** It survives as the *cost* of a barge.

`SpeakerBuffer.clear()` (`audio.py:1075-1101`) is a **drop, not a drain**: under
the lock it does `self._pending.clear()`, adds `self._buffered` to
`cleared_samples`, zeroes `_buffered`, and bumps a generation counter so a
writer parked on back-pressure returns False rather than refilling the emptied
buffer. There is no code path on which those three seconds are played. The
obvious story — "three seconds sit in the buffer, so a barge takes three
seconds" — is the kind that fits and did not happen.

What the three seconds **do** mean for the barge is upstream, and it is the
open question flagged above: they are the same three seconds that are sitting
in the socket ahead of the `barge_in` frame.

---

## 4. A.3: what a barge costs when everything is prompt

### Audio discarded per barge

From the Pi's live `/status` (`curl --max-time 8`, read only):

```
audio_detail/voice/barge_ins        = 2
audio_detail/speaker/clears         = 2
audio_detail/speaker/cleared_samples= 96142
audio_detail/speaker/high_water_samples = 48000
```

These are lifetime counters on a process started 2026-09-24T00:40:53Z. The
store holds exactly two barges since then (`r04e361f69849` 01:06:47Z,
`r9de48ce82e5c` 02:49:44Z), and exactly two `speech_cancelled` rows with
`notified = 1` in the same window — the only rows that send `audio.cancelled`
and so the only other way `_cancel_run` could fire. The three counters and the
two barges therefore line up one-to-one:

> **48,071 samples per barge = 3.004 s of speech thrown away**, at 16 kHz,
> against a 48,000-sample high water. The buffer was genuinely full at both.

### Does any speech play after the cancel was sent?

**No, from the shell.** `_cancel_run` sets `run.cancelled` under `_run_lock`,
bumps `_epoch` (so PCM already in flight for the run is not written),
`_drop_anchored`, `speaker.clear()`, then emits **one** `playback` frame with
`state="cancelled"`. Every subsequent `_tick_playback` returns at
`if not run.started or run.cancelled: return` (`audio.py:3152-3153`), so no further
`position` frame and no further audio is scheduled. The only sound that can
reach the ear after the clear is the ≤96 ms PortAudio already holds — bounded,
not measured.

### The field the brief asked for does not exist for a barge

**0 of 121 barges has a `speaker_report`.** Not one. `_emit_speaker_report` is
called from exactly one place — `_tick_playback`'s *end* branch, after
`run.ended` and `drained`/`deadline` (`audio.py:3167-3175`) — and a cancelled
run returns 14 lines earlier. All 14 `body.speaker` rows in the store carry
`cleared_samples: 0, clears: 0` and belong to replies that finished normally.

```sql
-- every body.speaker row ever written
select json_extract(json,'$.run_id'), json_extract(json,'$.cleared_samples'),
       json_extract(json,'$.clears')
  from ledger where json_extract(json,'$.event')='body.speaker';
-- 14 rows, cleared_samples = 0 and clears = 0 on every one
```

So the brief's A.1 join — `speech_dropped` to `speaker_report` by `run_id` — is
**empty by construction**, and `cleared_samples` per barge is readable today
only as a lifetime counter on `/status`, divided by a barge count the store
supplies.

---

## 5. Does n support the verdict?

Partly, and the parts are different sizes.

* **121 barges in the store / 138 in the log** over twelve days. Ample for the
  decision spans: n=138 for decision→send, n=120 for the send, n=62 for the
  pure speech-run case. Those percentiles are real.
* **n=8** for the direct onset→decision measurement. Eight is thin, and its
  p90 and max come from two rows. It is published because two independent
  instruments agree on it (n=62 arm→decision + a constant that explains the
  floor to the millisecond), not because eight rows are enough on their own.
* **n=2** for `cleared_samples` per barge. That is a mean of two. It is stated
  as "3.004 s, twice" rather than as a percentile, because percentiles of two
  are theatre. The number is nonetheless the buffer's cap, which is where a
  full buffer has to land.
* **n=0** for cancel→cleared and cleared→silent. No instrument exists.

The verdict — that the decision is the term — does not rest on the thin arms.
It rests on the fact that **every other measurable span is ≤ 1 ms** and the
two unmeasurable ones are bounded at ~96 ms by a device latency read live.
Even if the onset span were the 492.6 ms floor on every barge, it would still
be 80× the rest of what can be seen.

The one thing n cannot yet decide is whether span C's 1,087 ms outlier is a
rule at depth or an accident. That is 1 of 120.

---

## 6. What the data cannot settle, and the field that would settle it

| question | why it cannot be settled | the field that would settle it |
| --- | --- | --- |
| cancel frame sent → Pi's buffer cleared | `_on_barge_in` → `_cancel_run` → `clear()` logs nothing and stamps nothing; the `playback state=cancelled` frame it emits reaches no ledger row | a `cleared_at` (Pi monotonic) and a `cleared_samples` on that `playback` frame, plus a `body.playback` ledger row on the brain side carrying arrival time — the brain would then have both ends of the span on its own clock |
| cleared → device actually silent | nothing records the first silent callback after a clear | `SpeakerBuffer` already has `_silent_cbs` and `samples_out`; a `silent_at` recorded at the first zero-fill after `clears` incremented, on the same frame |
| per-barge `cleared_samples` | `_emit_speaker_report` is unreachable on a cancelled run | call it from `_cancel_run` too, with `end_reason="cancelled"` — the `SpeechRun` and its `start_mark` are both in hand there |
| onset → decision at n>8 | the onset is a file; it reaches the store only when perception happens to read it | `_barge_in` already holds the arm (`_barge_armed_audio_s`) and the verdict; put `onset_ts` and `onset_to_fire_ms` on the `speech_dropped` gate row beside `barge_gate` |
| whether the barge frame queues behind PCM in the socket | `await send_json` returning says the transport accepted it, not that the Pi received it; the transport's own queue depth is not read | a Pi-side receipt stamp (above) differenced against the brain's `fired`; or `transport.get_write_buffer_size()` sampled at the send |
| whether the 1,087 ms send is the rule at high buffer depth | 1 of 120 | the same receipt stamp, on Ryan's next few barges (Part B.4) |

---

## 7. Premises checked, and the ones that were wrong

Checked and **correct**:

* the barge route is task 48's — `floor.barge` is the one path, two callers
  (`driven.py:382`, `session.py:3601`);
* `_cancel_tts` has five `await` call sites in `session.py` — 1009, 1782, 2270,
  3605, 3937, and `:3605` is the `"barge_in"` one;
* `why.DROPS = (DROP_BARGE, DROP_QUEUE_REPLACED, DROP_RUN_TERMINAL)` and
  `DROP_BARGE = "barge"` (`floor.py:61`);
* `tts_trace` rows carry `reason: 'barge'` (e.g. `ledger.id=578905`);
* body 0.8.0 clears on cancel, 0.8.3 counts `cleared_samples`;
* `speaker_report` rows are `event: body.speaker`;
* `model_gateway` rows hold `json` as a JSON-encoded string —
  `json_type(json) = 'text'` on all of them, and `json_extract(json,'$')`
  unwraps it. (`json_type(json_extract(json,'$'))` is *not* the control: it
  returns `object` for both shapes.)
* the Pi journal is `--system` scope and BST, one hour ahead.

**Wrong when checked:**

1. **`model_gateway`'s count is 29,21x and rising, not 28,041.** The shape claim holds;
   the number has moved since it was written.
2. **The brain is pid 3485474, not 3485469.** 3485469 is the `uv run brain`
   wrapper; 3485474 is its child and is the process that writes
   `brain_started`, the onset file and the ledger.
3. **The task brief's A.1 join to `speaker_report` is empty by
   construction** — no barged run has ever had one, for a structural reason
   (§4). The brief treats `cleared_samples` per barge as a stored quantity; it
   is not, and Part B.2 will need the fix in §6 before B.4 can measure it.
4. **`speech_dropped.ts` is not the barge decision** (§1), which is the premise
   both briefs' A.1 phrasing implies. It is the decision plus the send, and the
   difference reached 1,087 ms on the most recent barge — larger than most of
   the decision span itself.
5. A smaller one: the orienting note says the Pi's clear may "drain rather than
   drop". It drops. `clear()` is three statements under a lock.

---

## 8. Record

No transcript, partial, clause or turn text of any length appears in this file,
in `census.md`, in `spans.md`, or in either script. The scripts reduce every
text-bearing field to a length before it leaves them, and the four brain-log
lines they parse carry no text at all. Checked by grep over all five files.

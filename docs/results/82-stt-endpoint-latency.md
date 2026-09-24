# Results 82: the transcription's end-of-speech latency (gx10-2)

Box **gx10-2**, 2026-09-24. Brief `docs/tasks/82-stt-endpoint-latency.md`
(amended by the planning session after the B.4 read below changed what B.2 can
mean). Live STT: `stt-nemo-speech.service`, NeMo-Speech.cpp, on
`192.168.200.2:18801`. Ryan away throughout; the arm stops the moment he is
back.

## B.4 first, because it reframes the task

**The service has no silence rule and no timer. The final comes back in reply
to `input_audio_buffer.commit` and only in reply to it.**

| what | where |
|---|---|
| the contract: "the final comes back in reply to it **and only in reply to it**" | `brain/src/brain/gateway_voice/stt.py:18-21` |
| the client sending exactly that message | `stt.py:594-599` |
| `asr.endpointing.enable` false in the unit and staying false | `stt.py:38-42` |
| why: task 04 Part E — the 800 ms token-silence rule fires **1.2 to 5.9 s before** end of speech and **doubles WER** | `stt.py:38-42` |
| the brain's own endpointer deciding, and stamping `commit` as its last statement | `gateway_voice/session.py:3610-3623` |

The unit's `ExecStart` sets only `--asr.batching.enabled=false`; the config
file carries no endpointing key (key names read, values never).

**The brain waits on neither the Pi's EOU mark nor a server rule.** No
`eou_hint` is ever emitted — `stt.py:38-42`, "`turn_end.NoLearnedEou` is the
vote and it says 'no signal'". The brain's `TurnEndpointer` decides.

### What follows, and it is the whole framing of this task

End-of-speech to final on a live turn is

```
(the brain's decision to commit)  +  (the server's reply)
```

and `stt.py:43-44` already records the second term from task 09 Part B under
full live load: the final **0.015 s after `commit`**, partials 0.136 s behind
the audio they cover.

> **CORRECTION, 2026-09-24 — both of those figures were later found unusable,
> and this framing keeps them only as the starting point it was.** B.2 measured
> commit→final at **41 ms**, 2.7× the 0.015 s, and did not reconcile the two
> (see "The server's share is 41 ms"). The 0.136 s partial lag has stale
> provenance and B.5's attempt to replace it was **retracted** — the ASR's own
> word times run +90 to +300 ms late, so the lag is unmeasured on this box.
> Neither number should be budgeted with.

So **B.2 below measures the server's share only.** It commits immediately after
the last audio frame, which no live turn does. It is *not* the transcription's
share of the turn.

That span already exists, instrumented, on real turns: `marks.py:95-108` lists
`speech_end`, `first_partial`, `commit`, `final` among `MARK_NAMES`, and its
`_CHAIN` reports `eos_to_first_partial_ms`, **`eos_to_commit_ms`** and
**`eos_to_final_ms`** as one `ledger` row per turn, anchored on the VAD's
`speech_end`. **That data is not on this box** — gx10-2 runs STT, TTS, Tier B
and the 1 Hz record, with no brain and no store — so it is gx10-1's read.

The two instruments answer different halves, and both are needed: the ledger
gives the real end-to-end on Ryan's voice with a real endpointer but no WER and
no partial lag; this bench gives the server's share deterministically, with WER
and the partial timing, and nothing else.

## B.1 — the utterance set

Twelve sentences, 5 to 15 words, **36.6 s and 117 words**, one voice
throughout. Index `bench/82/gx10-2/B1-index.json`; audio 1.2 MB under
`~/bench-archive/82/`, not committed.

**Not Ryan's voice, checked rather than assumed.** The live TTS's only voice is
`ref_voice`, and `bench/05/ref/PROVENANCE.md` records it as the RRRobot stack's
"sohee" speaker — an owner-provided TTS reference copied from
`cortex/engines/fish-s2/ref/`, not a recording of Ryan. The brief's hazard
forbids using a recording of his voice, and "the only TTS on the box is a voice
clone" was not a good enough basis to proceed.

Two things measured rather than assumed, both because getting them wrong would
surface as word error and be blamed on the recogniser:

- **End of speech is measured**, as the last 10 ms frame above −45 dBFS. The
  renders carry 0.06 to 0.30 s of trailing silence; end of speech is where the
  speech stops, not where the file stops.
- **The resample is stated.** The TTS stream is 24 kHz and the Pi's up-path is
  16 kHz mono LE PCM16 (`stt.py:16-17`, `SAMPLE_RATE` at `:84`), so each render
  is low-passed at 7.2 kHz with a 64-tap windowed sinc and interpolated at 2/3
  spacing.

## B.2 / B.3 — the server's share

One pass, twelve utterances, 20 s apart, started 01:39:40Z. Commit sent
immediately after the last audio frame. Rows `bench/82/gx10-2/B2-rows.json`;
the 1 Hz record's per-process GPU line is on every row.

| span | p50 | p90 | max |
|---|---|---|---|
| **`commit_to_final_ms`** — the server's share | **41.0** | **41.5** | **69.5** |
| `eos_to_full_text_ms` — end of speech to the partial carrying the complete text (8 of 12) | 60.2 | 140.5 | 140.5 |
| `full_text_to_commit_ms` — complete text already in hand before *this bench's* commit (8 of 12) | 140.1 | 359.1 | 359.1 |
| `eos_to_final_ms` — **an artifact, see below** | 241.1 | 261.9 | 389.5 |

**Word error is 0.0000 on all twelve** — p50, mean and max. The set is clean,
so none of the timings above is confounded by a bad transcript.

### The server's share is 41 ms, and it is remarkably flat

Eleven of twelve fall in 40.6–41.5 ms. The twelfth, `u08`, is 69.5 ms. Nothing
else about `u08` is unusual except that it carries the longest trailing silence
(0.30 s); one outlier in twelve is recorded, not explained.

This is the same order as task 09 Part B's 15 ms (`stt.py:43-44`) but is not
the same number, and it is **2.7x** it. B's figure was taken under full live
load and mine on a quiet box, which if anything predicts the opposite
direction, so the difference is reported as measured and **not reconciled**.
Either both are right about different builds or configurations, or one of them
is measuring from a different instant; this bench cannot tell which.

### `eos_to_final_ms` here is an artifact of the renders, not a service property

It is simply the trailing silence still to be streamed, plus the server's
reply. Predicted against measured, per utterance:

```
id    trail_ms  + commit_to_final  = predicted   measured   diff
u01        210              41.2        251.2      261.2    10.0
u04        100              40.9        140.9      161.0    20.1
u08        300              69.5        369.5      389.5    20.0
u10         60              41.0        101.0      121.3    20.3
u12         70              40.9        110.9      121.0    10.1
```

Every residual is 10–20 ms, i.e. one 20 ms frame of quantisation. **So this
column says nothing about the service** and must not be quoted as
"end-of-speech to final". It is in the table only because dropping a measured
column is worse than labelling it.

### The ceiling on a faster endpointer — and the limit on the whole idea

For the **8 of 12** where the partials did reach the complete text, they had it
a median **60 ms after end of speech**. Since the brain commits at end of
speech plus its endpointer's delay, the ceiling on what a faster endpointer
could buy is `eos_to_commit_ms` (the ledger's, gx10-1's read) **minus ~60 ms**
— not `eos_to_commit_ms` itself.

**For the other 4 of 12, no endpointer could have acted earlier without losing
a word.** In `u01`, `u03`, `u09` and `u10` the accumulated partials ended
exactly one word or word-fragment short, and that last word arrived only with
the `completed` event:

| id | last partial | final |
|---|---|---|
| u01 | `Move forward three steps and then` | `Move forward three steps and then stop.` |
| u03 | `Turn to your left and look at the door` | `Turn to your left and look at the doorway.` |
| u09 | `Stand` | `Stand up` |
| u10 | `Report your current position and the heading you are` | `Report your current position and the heading you are facing.` |

This was re-run on those four alone to capture the partial text, and the same
four fell short the same way — a replication, not a single observation. The
first pass recorded only partial *counts*, which could not say which words were
missing; the script now retains the last partial.

**The consequence is the real finding of B.2.** A third of the set could not be
finalised early from partials at all, because the final word is not in them.
An endpointer that committed as soon as the partial text stopped growing would
have truncated those utterances. So "the transcript was there before it was
final" is true for two-thirds of this set and false for the rest, and the gap
is not a free saving.

## B.5 — the partial lag, measured instead of quoted

gx10-1's Part A found the ~136 ms "partials lag the audio they cover"
(`stt.py:43-44`) has the same stale provenance as the 15 ms that B.2 refuted,
and the store holds no per-partial series — so the ceiling argument rested on
an unmeasured number. One pass, twelve utterances, 20 s apart, 03:40:46Z.
Rows `bench/82/gx10-2/B5-rows.json`.

**The alignment is real, not a proxy.** The `...transcription.completed` event
carries per-word `start`/`end` in seconds with diarization already on — probed
on the live service before the script was written, needing no session change:

```
{"confidence": 1, "end": 0.72, "speaker": 1, "start": 0.64, "word": "Tell"}
```

Audio is streamed in real time, so those word times share an origin with the
wall clock. Each partial's lag is its arrival minus the `end` of the last
**complete** word it contains; a partial ending on a fragment (`'...the door'`
of `doorway`) is charged against the previous word, never the one it does not
yet hold.

### RETRACTED: the ~100 ms figure below is invalid

**Added 2026-09-24 04:0xZ, same night.** The lag below is measured against the
ASR's own word `end` times, and those times are **systematically late**, by more
than the quantity being measured. The number must not be used.

Found while reading the reference clip for task 85: the ASR placed the clip's
last word ending at **9.920 s in a 9.680 s file** — impossible for a correct
alignment. Checked against B.5's own twelve: the ASR's last-word end is later
than the audio's measured end-of-speech in **12 of 12**, median 180 ms, and in
5 of 12 it lands past the file's duration.

Then measured against a **constructed ground truth** — three words rendered
separately and joined by exactly 600 ms of digital silence, so the boundaries
are known by construction rather than by an ASR:

```
word       asr start->end    truth start->end   start err   end err
Alpha      0.480 -> 0.640    0.000 -> 0.480      +480 ms    +160 ms
Bravo      1.520 -> 2.000    1.080 -> 1.700      +440 ms    +300 ms
Charlie    2.640 -> 2.880    2.300 -> 2.790      +340 ms     +90 ms
```

Every start and every end runs late, ends by **+90 to +300 ms**. Since the lag
is `arrival − word_end`, a word_end that late makes every lag that much **too
small**. The p50 of 100.8 ms is at best a lower bound and is not a measurement
of the partial lag.

**This also retracts my explanation of the negative last partials.** I wrote
that the `completed` event's alignment is computed with the whole utterance in
hand while the streaming hypothesis was not. That was a plausible story I had
no evidence for. The negatives are simply the same bias: word ends placed after
the text arrived.

**What survives, because it never used the alignment:** `commit_to_final_ms`,
`full_text_to_commit_ms` and the 8-of-12 count are all wall stamps and text
comparisons on this box. The replication table below stands; only the lag falls.

**What it would take to measure properly:** ground-truth word boundaries, which
the constructed-silence method above provides but which are not natural speech.
Against natural speech, this box has no independent audio clock — the only one
available is the ASR's, and it is biased by more than the quantity. So **the
partial lag is not measurable here**, and neither the 136 ms nor my 100 ms
should be budgeted with.

### The retracted measurement, kept for the record

| | n | p50 | p90 | max |
|---|---|---|---|---|
| **non-final partials** | 93 | **100.8 ms** | 101.7 ms | 500.9 ms |
| last partial of each utterance | 12 | **−59.0 ms** | — | 341.4 ms |

It is also **bimodal**: of the 93 non-final partials, 50 land near 100 ms and
31 near 20 ms — 81 of 93 at one of two values.

**Quantisation, stated:** frames are sent every 20 ms and a partial's arrival
can only be observed between sends, so every lag is quantised to 20 ms. "p50
100.8" means *five frames*, not a precise 100.8 ms.

### The last partial breaks the instrument, and that is itself the finding

**8 of the 12 last partials have a negative lag** — the text arrives *before*
the final event's alignment says that word ended. That is not noise: it is
concentrated almost entirely at the last partial (8 of 9 negatives overall),
with one mid-utterance exception in `u11`.

The cause is that the `completed` event's word alignment is computed with the
whole utterance in hand, while the streaming hypothesis was not. So **the final
event's alignment is not a sound clock for the last partial**, and the −59 ms
p50 in that row should not be read as "the text arrives 59 ms early".

> **RETRACTED, 2026-09-24, same night.** The "computed with the whole utterance
> in hand" explanation above is **mine and I had no evidence for it** — it was a
> story that fit the shape of the data. The real cause is the plain bias
> measured against constructed ground truth: the ASR's word ends run +90 to
> +300 ms late, so a word end placed after the text arrived makes the lag
> negative, last partial or not. See "RETRACTED: the ~100 ms figure below is
> invalid" above. The conclusion that the alignment is not a sound clock still
> holds; the reason given for it does not.

This does not weaken the ceiling argument, because that argument never needed
the alignment: `full_text_to_commit_ms` is measured directly from two wall
stamps on this box.

### Three numbers now replicated across two independent passes

| | B.2 (01:39Z) | B.5 (03:40Z) |
|---|---|---|
| `commit_to_final_ms` p50 | 41.0 | **40.9** |
| `full_text_to_commit_ms` p50 | 140.1 | **139.4** |
| utterances reaching full text before the final | 8 / 12 | **8 / 12** |

The same eight reach full text and the same four do not. The server's share and
the ceiling gap are now replicated measurements, not single observations.

**No number to budget with comes out of this.** The 136 ms had stale
provenance and my 100 ms rests on a biased clock; both are unusable, and the
correct statement is that the partial lag is unmeasured on this box.

## Part A — the live number from the brain's side (gx10-1's read, OPEN)

Not measured here and not measurable here: gx10-2 runs STT, TTS, Tier B and the
1 Hz record, with no brain and no store. The planning session asked gx10-1
separately for the ledger's per-turn stamps on Ryan's turns.

What Part A has to supply, and what this task has already pinned down for it:

| term | who | value |
|---|---|---|
| `commit_to_final_ms` — the server's reply | **gx10-2, done** | **41 ms**, flat |
| the floor under any earlier commit — the last word's arrival | **gx10-2, done** | **~60 ms after end of speech**, and *not available at all* for 4 of 12 (replicated, B.5) |
| the partial lag behind the audio it covers | **gx10-2, NOT MEASURABLE** | retracted — the only audio clock available is the ASR's own word times, biased +90 to +300 ms (B.5) |
| `eos_to_commit_ms` — the brain's decision to commit | **gx10-1, open** | — |
| `eos_to_final_ms` on real turns — whether it crosses the brief's 300 ms | **gx10-1, open** | — |

## The invariants line, drafted and deliberately not written

`docs/rules/turn-latency-invariants.md` is **not** amended by this task. The
brief's trigger is 300 ms at p50 for end-of-speech to final, and that span is
`eos_to_commit_ms + commit_to_final_ms` — the larger term is the brain's and is
not on this box, so the threshold cannot be evaluated from here and nothing was
written on the strength of a number this task cannot complete.

The wording Part A should complete, once its ledger read settles the 300 ms
question:

> **The transcription service is not where the turn's transcription latency
> lives.** The service's reply to `commit` is a constant ~41 ms (results 82
> B.2, twelve utterances, WER 0). The turn's transcription latency is the
> brain's decision to commit — and that decision is **bounded below by the last
> word's arrival**, which results 82 B.3 measured at ~60 ms after end of speech
> for two-thirds of its set and *never before the final* for the other third.
> An endpointer that commits when partial text stops growing truncates that
> third.

## What was dropped, and the rules question

**The other settings (B.3's "a shorter right context, a shorter chunk") were
not measured.** They are `ExecStart` flags on the unit, so changing either
needs a restart of the live STT — which the brief forbids and which would take
the robot's transcriber down. The brief's own fallback is "a stand-in on
another port or it waits"; the planning session dropped it along with the
three-pass version when the B.4 read reframed the task. Recorded as dropped,
not as done.

**The rule addition is not triggered, and cannot be decided from this box.**
The brief says the finding goes into `docs/rules/turn-latency-invariants.md`
as the transcription's term if the end-of-speech to final gap is over 300 ms at
p50. The server's share is **41 ms**, far under it. But the turn-level gap is
`eos_to_commit_ms + commit_to_final_ms`, and the first term is the brain's and
is not on gx10-2. **So the threshold cannot be evaluated here** — it needs
gx10-1's ledger read. What this task contributes to that sum is a constant
41 ms, and the statement worth carrying forward is that **the transcription
service is not where the turn's transcription latency lives.**

## Provenance

Scripts `bench/82/gx10-2/`: `b1_build_utterances.py`, `b2_stream_and_stamp.py`,
`b5_partial_lag.py`, `secrets_read.py`. Rows: `B1-index.json`, `B2-rows.json`,
`B2-nonefour.json`, `B5-rows.json`.

**The STT under test**, which this file did not previously name: the live
`stt-nemo-speech.service`, binary
`nemo-speech-0.1.0-linux-aarch64-cuda13`, ASR model
`nvidia/nemotron-speech-streaming-en-0.6b` revision
`ebe59e5a817142986528bbbee5dba8db7b38ed50`
(`nemotron-speech-streaming-en-0.6b.q8_0.gguf`), on `192.168.200.2:18801`,
streaming `left=70 center=1 right=1 step=160ms`, `--asr.batching.enabled=false`.

**The constructed-ground-truth clip** in the retraction above was built ad hoc
at the terminal on 2026-09-24 and **its builder was not kept**; the reusable
version is `bench/87/gx10-2/build_ground_truth.py` with its fixture and
boundaries under `bench/87/gx10-2/gt-index.json`. The three word rows quoted
are the run's own output, not a stored file. Protocol copied from the brain's client, not invented:
`session.update` before the first frame, raw binary 20 ms frames of LE PCM16
mono 16 kHz, `input_audio_buffer.commit` to end the turn, deltas accumulated
because they are incremental and sub-word (`stt.py:25-27`).

Keys are read in-process by a parser that does not execute
(`secrets_read.py`) and never reach an argv, a log or this file.

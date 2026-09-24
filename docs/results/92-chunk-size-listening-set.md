# Results 92: chunk_size by ear, and by the buffer (gx10-2)

Box **gx10-2**, 2026-09-24. Brief `docs/tasks/92-chunk-size-listening-set.md`.
TTS stand-in only (task 78's image and weights, `127.0.0.1:8014`); the live TTS
on `:8013`, its unit and its `voices.json` were not touched.

> ## THE QUESTION AND THE PASS LINE, WRITTEN BEFORE RYAN HEARS ANYTHING
>
> Recorded here first, and unchanged afterwards, so the listening test cannot
> be read backwards from whatever the numbers turn out to say.
>
> **The question, for each of the twelve clauses:**
>
> 1. Of the three versions (A, B, C — the order is shuffled per clause and the
>    key is in a file you open afterwards), **which sounds most natural?**
> 2. **Is any of them audibly worse** — clicks, gaps, a pitch step or a seam
>    you can hear partway through?
>
> **The pass line:** *no setting is marked audibly worse on more than one
> clause of twelve.* Among the settings that clear that line, **the pick is
> Ryan's** — this task does not choose for him, and a smaller chunk_size being
> faster to first byte is not by itself a reason to take it.
>
> **What "audibly worse" is not:** a difference in voice, emphasis or pacing.
> The three renders use the same seed and the same reference, but a different
> chunk boundary changes where the decoder's windows fall, so the wording may
> be spoken slightly differently. That is expected and is not a fault. The
> question is about **seams**, not about preference of delivery — question 1
> collects the preference separately.

## The twelve clauses

Drawn from task 80's corpus (`bench/80/gx10-2/`, synthetic — see its
`PROVENANCE.md`; nothing of Ryan's), four short, four medium, four long, with
both filler-dash openings among them.

| corpus id | chars | opening | audio at cs 8 |
|---|---|---|---|
| i01 | 25 | soft | 1.6 s |
| i02 | 22 | soft | 2.3 s |
| i03 | 22 | soft | 2.0 s |
| i04 | 25 | soft | 1.6 s |
| i17 | 65 | soft | 5.1 s |
| i18 | 63 | soft | 4.0 s |
| i20 | 71 | filler-dash | 5.2 s |
| i23 | 75 | filler-dash | 4.3 s |
| i38 | 138 | soft | 8.8 s |
| i39 | 144 | soft | 8.9 s |
| i40 | 147 | soft | 8.1 s |
| i41 | 169 | soft | 10.6 s |

Four short (22–25), four medium (63–75), four long (138–169), both
filler-dash openings included.

## A.1 — the renders

Thirty-six renders: twelve clauses at `chunk_size` 4, 8 and 16 on the task 78
stand-in, **same seed (1234), same `context_frames` (the image's 25)**, only
`chunk_size` changing. Rows in `bench/92/gx10-2/A1-renders.json`; audio under
`~/bench-archive/92/raw-do-not-open-before-listening/`.

## A.2 — the blind set

`~/bench-archive/92/listen/` holds **36 single renders** under opaque ids
(`c07-B-1f3a9c2b4d.wav`) and **12 `c NN -ABC.wav`** files with a 0.8 s gap
between the three, so each clause can be heard back to back. The A/B/C order is
**shuffled per clause** from a fixed seed, so it is reproducible from the key
and carries no pattern to learn across twelve clauses.

`KEY-open-after-listening.json` and `SHEET.md` sit **outside** `listen/`. No
filename inside `listen/` names a setting — checked, 0 of 48. The
setting-named raw renders were moved to
`raw-do-not-open-before-listening/` for the same reason: they were sitting
beside the sheet.

## B — the buffer side

**These are bounds, not live rates.** They say what each setting carries on a
quiet box with a local socket: the Pi's jitter, the network and the body's own
scheduling are not in them. The live number is body 0.8.4's `underruns_speech`
after any change, and that change is gx10-1's.

Live bounds, read from source rather than taken on trust:
`SEND_AHEAD_MAX_S = 2.0` (`gateway_voice/protocol.py:111`),
`SPEAKER_HIGH_WATER_S = 3.0` (`gateway_voice/gates.py:626`).

| chunk_size | first byte p50 | first byte max | chunks/clause | chunk seconds | worst buffer min | late chunks | clauses with a late chunk |
|---|---|---|---|---|---|---|---|
| **4** | **373.4 ms** | 1,172.6 | 16 | 0.32 s | **−2.003 s** | 84 | **12 / 12** |
| **8** (live) | 538.8 ms | 3,262.7 | 8 | 0.64 s | −0.431 s | 15 | **2 / 12** |
| **16** | 963.2 ms | 1,024.6 | 4 | 1.28 s | **+0.171 s** | **0** | **0 / 12** |

The capped simulation (applying the pacer's 2.0 s ceiling as audio arrives)
gives the same minima here, because none of the three ever built more than 2 s
of lead to be capped.

### What 4 buys and what it risks

**It buys 165 ms** of first byte against the live 8 (373.4 against 538.8), which
is the 226 ms results 72 measured, a little smaller on this corpus.

**It costs a buffer that never gets ahead.** At 4 the stream falls **2.0 s
behind** playback at its worst and **every one of the twelve clauses** has at
least one chunk arriving after the moment its audio was wanted. At 8 that is 2
clauses of 12; at 16, none. The trade is monotonic across the three settings in
every column — faster to speak, thinner against a stall.

**A caveat on the 8 column.** Its first-byte *maximum* is 3,262.7 ms, far worse
than 4's or 16's. One render of twelve carried it; the p50 is unaffected. It is
recorded rather than explained.

### The plain statement

On the buffer side alone, **4 is the riskiest of the three and 16 the safest**,
and the live 8 sits between them with 2 clauses of 12 exposed. Nothing here
chooses: the exposure at 4 is a bound on a quiet box, and whether it becomes an
audible stall depends on the Pi, which this task does not measure. **The ear is
the other half, and it is Ryan's.**

## The 1 Hz record

```
409 samples, 06:22:00-06:36:00Z
Tier B busy 46 (11.2 %)   GPU util max 96 %
GPU memory max 35,157 MiB   available min 63.12 GiB
pressure_some_avg10 max 0.00
```

## An instrument error caught before publishing

The first version of the buffer table reported **"30 chunks, 0.168 s" for all
three settings** — which is what an 8 KB HTTP read granularity looks like when
it is mistaken for a chunk boundary. A chunk count that does not change with
`chunk_size` is wrong on its face. The chunk columns are now derived from the
codec's 12.5 steps a second (`chunk_size / 12.5` seconds per chunk), and the
read count is reported separately as what it is. The arrival-time columns —
buffer minimum and late chunks — were never affected: they use *when bytes
arrived*, and a finer granularity than a chunk is the right granularity for a
buffer.

## Provenance

`bench/92/gx10-2/`: `selection.json`, `render.py`, `build_listening_set.py`,
`analyse_buffer.py`, `A1-renders.json`, `B-buffer.json`, `A2-key.json`.
Stand-in: task 78's image `faster-qwen3-tts-dgx-spark:local-u026`,
`127.0.0.1:8014`, `TTS_LOCK_MODE=whole`, removed at the close. The live TTS on
`:8013`, its unit and its `voices.json` were not touched. Clauses are task 80's
synthetic corpus (its `PROVENANCE.md`); nothing of Ryan's.

## Ryan's answers — 2026-09-24

He listened to all twelve and reported, in his own words: **"absolutely no
audible difference between the three variations"** — phrasing, emphasis, tone,
delivery, speed, everything he thought to listen for "sounded identical".

### Against the pass line, written before he heard anything

> *No setting is marked audibly worse on more than one clause of twelve.*

**All three settings clear it, with nothing marked worse on any clause.**
`chunk_size` 4, 8 and 16 are indistinguishable by ear on this corpus.

### The null is real, and here is the check that says so

A listener hearing no difference is the same output as three identical files,
so the renders were compared before the answer was accepted:

| | result |
|---|---|
| clauses where all three renders are byte-identical | **0 / 12** |
| distinct sha256 per clause across the three settings | **12 / 12** |
| audio duration across the three | identical to the centisecond |

The audio genuinely differs at the byte level in every clause — different
decoder window boundaries produce different samples — and it is
**inaudible**. Same duration at the same seed and text is expected and is not
evidence of a null render.

### What this answer does and does not settle

**It settles the audio question.** Nothing about chunk boundaries — clicks,
gaps, pitch steps at seams — is audible at 4, 8 or 16. The concern the draft
raised about smaller chunks degrading the sound is not borne out.

**It cannot settle the latency question, by construction.** A saved wav begins
at its own first byte, so the 373 ms / 539 ms / 963 ms difference in time-to-
first-byte **is not present in the files he heard**. The listening set tests
seams, not speed; question 1 asked which sounded most natural, and the honest
answer to it turned out to be "they are the same".

### So the pick is now a buffer-and-latency decision alone

With the ear giving no signal, nothing weighs against the Part B table:

| chunk_size | first byte p50 | worst buffer min | clauses with a late chunk |
|---|---|---|---|
| 4 | **373 ms** | −2.003 s | **12 / 12** |
| 8 (live) | 539 ms | −0.431 s | 2 / 12 |
| 16 | 963 ms | **+0.171 s** | **0 / 12** |

**There is no longer any case for `chunk_size` 4 on audio grounds**: it buys
165 ms of first byte and carries a late chunk on every clause of twelve, and it
does not sound better — or different — for it.

**Between 8 and 16 the trade is 425 ms of first byte against the last of the
underrun exposure.** Results 44 records Ryan's own complaint about time to
first audio, so 425 ms is not free. That is his call and this task does not
make it; what it removes is the third option and the idea that the ear should
have a vote.

**Still unmeasured:** whether the exposure at 4 or 8 becomes an audible stall
on the Pi. The Part B numbers are bounds on a quiet box with a local socket;
the live rate is body 0.8.4's `underruns_speech` after any change.

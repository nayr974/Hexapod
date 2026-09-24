# Task 80, read half — gx10-1's live record of the clause head trim

**Box:** gx10-1 (DGX Spark, Ubuntu 24.04 arm64), brain live on pid 3217463 throughout.
**Date of reading:** 2026-09-24.
**Store:** `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` (`uri=True`), read-only.
**Nothing was changed.** No knob, no restart, no deploy, no commit. No request was made to the
TTS service, to gx10-2 or to the robot. The only process inspected was pid 3217463's `environ`.

**No clause text and no turn text appears in this file.** `tts_trace` clause objects carry
`text` and `text_truncated`; the extraction script never reads either key
(`bench/80/gx10-1/live_trim_population.py`, the `KEEP` tuple). Everything below is ids,
counts, lengths, levels, byte counts, timestamps and durations.

## Scripts (both written here and both RUN; the output below is theirs)

| file | what it does | how it was run |
|---|---|---|
| `bench/80/gx10-1/live_trim_population.py` | rebuilds the population from the ledger, items 1–4 and 6 | `python3 bench/80/gx10-1/live_trim_population.py` |
| `bench/80/gx10-1/trim_arith_check.py` | drives the **shipped** `ClauseSilenceTrim` over synthetic PCM to settle what `head_trim_ms` is; no network, no engine | `./.venv/bin/python bench/80/gx10-1/trim_arith_check.py` |

---

## 0. The headline, before the tables

Two things the read settles, and they point in opposite directions to the retraction's reasoning.

1. **`head_trim_ms` IS a position in the clause's own waveform.** All four alternative
   readings put to it — chunk-grid quantisation, the first-clause hold's release point,
   an accumulation across chunks, a path where the detector never ran — are refuted, by
   code and by a run of the shipped class, and confirmed byte-exactly against the live
   chunk record. Section 6.
2. **Therefore "4 of 27 exceeded 990 ms" is not evidence of over-trimming.** The trim cut
   where it said it cut, and by construction it cannot cut audio that a 10 ms frame reads
   above −50 dBFS RMS. The 990 ms it was being judged against is a figure measured
   **off-path** (task 78's stand-in, `127.0.0.1:8014`; results 72 §B.7b), so the comparison
   is between two different engines' deliveries and carries no verdict. Results 74 §K's
   retraction reasoning needs correcting on this point.
   **Ryan's report of clipped words is untouched by this and remains valid.** It is a
   separate observation and must not be merged with the 990 ms comparison. What the live
   trace cannot say is whether the ~1.1 s the trim discarded contained a quiet leading
   phoneme — §7 names the field that would say.
3. **Two things in the code are not what their names say**, and both matter to task 80:
   `CLAUSE_TRIM_HEAD_MAX_MS = 1200` is a bound on the **scan**, not on the **cut** (§8), and
   `head_trim_bounded = True` means **nothing was cut at all** (§3, §8).

---

## 1. The population, re-derived

A clause the head hold ran on is one with `head_trim_ms > 0` **or** `head_trim_bounded`.
`head_trim_ms == 0.0` does *not* mean "the hold was on and the onset was inside the first
40 ms": with the hold off, `_head_done` starts `True` (tts.py:1229) and `head_trim_ms` is
written `0.0` regardless, so `0.0` is indistinguishable from "hold off". The window is
therefore derived from the positive values and then **checked for any 0.0 inside it**.

**Query (item 1).** `ledger.ts` is a COLUMN; `json_extract(json,'$.ts')` is NULL on these
rows. `tts_trace` json is *not* double-encoded.

```sql
select ts, json from ledger
 where source = 'gateway'
   and json_extract(json, '$.event') = 'tts_trace'
 order by id
```
…then, per clause of `$.clauses`, keep those with `head_trim_ms > 0 or head_trim_bounded`.

| | |
|---|---|
| tts_trace clauses in the whole store | 6,838 |
| clauses with `head_trim_ms > 0` or bounded | **27** |
| sessions they fall in | `reachy` × 27 — **no other session, live or bench** |
| window | **2026-09-23T19:52:27.766Z → 2026-09-23T22:49:26.329Z** |
| runs | 6 |
| every clause of every session inside that window | 27 |
| …of those, `head_trim_ms == 0.0` | 0 |
| …of those, `head_trim_ms is None` | 0 |
| clauses between 2026-09-23T19:07:00Z and 19:52:27.766Z | **0** |

**"27 clauses since 19:07Z" — the count holds; the window as stated does not.** n is exactly
27 and the window is clean: every clause spoken inside it was trimmed, and no trimmed clause
falls outside it. But the first trimmed clause is at **19:52:27.766Z**, 45 minutes after
19:07Z, and nothing at all was spoken in between — so 19:07Z is presumably when the knob was
set, not when the population starts. The population's own window is 2 h 57 m, not 3 h 45 m,
and it is **six runs of one live session**, not a continuous stretch of speech: three runs
inside 37 s at 19:52–19:53, one at 20:35, two at 22:48–22:49.

**No bench session is in this population**, so nothing is pooled. The head hold was never on
for any session but `reachy`.

## 2. The distributions

**Query (item 2).** Same extraction; percentiles by nearest rank.

### `head_trim_ms`, n = 27

| min | p50 | p90 | max |
|---|---|---|---|
| **150.0** | **610.0** | **1010.0** | **1100.0** |

The brief's `p50 610 / p90 1010 / MAX 1100` is **confirmed exactly**. The min, 150 ms, was not
in the brief and is the single low outlier (`r500b13a3f0d4#7`); the next lowest is 440.

Sorted, all 27: 150, 440, 450, 490, 490, 490, 490, 490, 500, 550, 580, 590, 600, 610, 670,
700, 710, 730, 750, 750, 810, 950, 970, 1000, 1010, 1010, 1100.

### `onset_level_db`, n = 27 (non-null on all 27)

| min | p50 | max | within 5 dB of the −50.0 floor (≤ −45.0) |
|---|---|---|---|
| **−49.04** | **−44.26** | **−27.54** | **12 / 27** |

The brief's `min −49.0, p50 −44.3, 12 of 27` is **confirmed** (its min is the rounding of
−49.04). `head_trim_bounded` was **true on 0 of 27**.

### The control the retraction handed us for free

With the hold off, the onset is still measured (`_sniff_onset`, tts.py:1372–1381) — only the
**position** is lost. So every clause spoken after 22:52:13Z on the same engine, same
threshold, same frame, is a control for the level distribution.

| population | n | min | p50 | max | ≤ −45.0 |
|---|---|---|---|---|---|
| hold ON (the 27) | 27 | −49.04 | −44.26 | −27.54 | 12/27 = 44% |
| hold OFF, `reachy`, after 22:49:26.329Z | 119 | −49.92 | −43.33 | −18.42 | 49/119 = 41% |

**"12 of 27 onsets landed within 5 dB of the −50 dBFS floor" is not a fact about the trimmed
clauses.** It is what this detector reports on this engine all the time, trim or no trim: the
control's rate is the same to within noise. As an item of evidence against the trim it has no
force, and it should be withdrawn from the case in results 74 §K.

Worse for the original reading: firing near the floor is the **conservative** outcome, not the
risky one. `trim_arith_check.py`'s last block shows why — when a quiet leading segment exists
and is *above* the threshold, the detector fires on it and `onset_level_db` reads near the
floor and the quiet segment is **kept**; when the quiet segment is *below* the threshold, the
detector skips it and `onset_level_db` reads the body's level, high, and the quiet segment is
**cut**:

```
leading  -42.0 dBFS -> head_trim_ms=360.0  onset_level_db=-42.02  (the quiet 300 ms is KEPT)
leading  -48.0 dBFS -> head_trim_ms=360.0  onset_level_db=-48.03  (the quiet 300 ms is KEPT)
leading  -52.0 dBFS -> head_trim_ms=660.0  onset_level_db=-20.0   (the quiet 300 ms is CUT)
leading  -56.0 dBFS -> head_trim_ms=660.0  onset_level_db=-20.0   (the quiet 300 ms is CUT)
leading  -60.0 dBFS -> head_trim_ms=660.0  onset_level_db=-20.0   (the quiet 300 ms is CUT)
```

So a **high** `onset_level_db` is the flag worth watching, not a low one. Clause
`r1aea5c68d71a#3` (`onset_level_db = −27.54`) and `r1aea5c68d71a#1` (−35.65) are the ones this
diagnostic points at, and the second of those is the largest trim in the record.

## 3. The four over-trims, individually

**Query (item 3).** `head_trim_ms > 990.0` over the 27.

| # | ts (UTC) | run_id | idx | chars | `head_trim_ms` | `onset_level_db` | `head_trim_bounded` | `audio_seconds` | emit | terminal |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-09-23T20:35:18.282Z | `r500b13a3f0d4` | 2 | 31 | **1010.0** | −40.50 | **False** | 2.03 | boundary | sentence |
| 2 | 2026-09-23T20:35:18.282Z | `r500b13a3f0d4` | 5 | 53 | **1010.0** | −45.18 | **False** | 2.83 | boundary | sentence |
| 3 | 2026-09-23T20:35:18.282Z | `r500b13a3f0d4` | 6 | 178 | **1000.0** | −43.19 | **False** | 11.32 | boundary | sentence |
| 4 | 2026-09-23T22:49:26.329Z | `r1aea5c68d71a` | 1 | 149 | **1100.0** | −35.65 | **False** | 9.30 | boundary | sentence |

(The `ts` is the `tts_trace` row's — the trace is written once per reply, so all clauses of a
reply share it. Within the reply the clause is located by `index` and by `t_request_ms` /
`t_engine_first_byte_ms`, which are on the row and in the script's dump.)

**The late-onset / bound split: it is 4 late onsets and 0 bound cases.** `head_trim_bounded`
is `False` on all four, and on all 27.

**What the detector must have seen.** `head_trim_ms = onset_frame_start − 40` exactly
(tts.py:1320–1321, `drop = max(0, start - self._preroll)`), so for each of the four the first
10 ms frame whose RMS exceeded −50.0 dBFS began at:

| # | id | first frame above −50 dBFS began at | its level |
|---|---|---|---|
| 1 | `r500b13a3f0d4#2` | **1050 ms** | −40.50 dBFS |
| 2 | `r500b13a3f0d4#5` | **1050 ms** | −45.18 dBFS |
| 3 | `r500b13a3f0d4#6` | **1040 ms** | −43.19 dBFS |
| 4 | `r1aea5c68d71a#1` | **1140 ms** | −35.65 dBFS |

That is: **no 10 ms frame in the first ~1.05 s of those clauses' engine output read above
−50 dBFS RMS.** The engine really did deliver a head that long below the threshold. The trim's
arithmetic is not in question (§6); what the trace cannot say is whether anything audible to a
person was *inside* that sub-threshold second (§7).

### Why "the bound did the cutting" is not an available explanation

The brief offered `head_trim_bounded` as possibly meaning "the detector never fired and the
bound did the cutting". **It cannot mean that.** On the bound path the release is
`_release_head(0)` (tts.py:1327) — `drop = 0`, nothing is dropped, `head_trim_ms` stays at its
initialised `0.0`, and the clause is sent as it came. Run against the shipped class:

```
the bound (head silence 2000 ms, no onset before it)
    head_trim_ms=0.0 bounded=True onset_level_db=-20.0
    bytes_in=144000 bytes_out=144000 dropped=0
```

So `head_trim_bounded = True` is a record of a cut that **did not happen**. A bounded clause
and a long trim are mutually exclusive, not two flavours of the same fault.

## 4. Does anything separate the four from the other 23?

Comparisons made, stated with n on each side. A population of four supports no statistic; this
is a description.

| field | over (n=4) | rest (n=23) | verdict |
|---|---|---|---|
| `chars` | min 31, p50 53, max 178 | min 17, p50 55, max 189 | **not separated by this** — the ranges nest |
| `audio_seconds` | 2.03 … 11.32, p50 2.83 | 1.27 … 11.03, p50 3.57 | **not separated by this** |
| `index` | 1, 2, 5, 6 | 0 … 8, p50 2 | **not separated by this**; and **clause 0 is not different** — no clause 0 is in the four, and clause 0's own trims are 970, 750, 580, 710, 490, 750 (mid-range) |
| `chunks` | 6 … 32 | 4 … 37 | **not separated by this** |
| `pause_ms` | 200 on all four | 0 … 200, p50 200 | **not separated by this** |
| `produce_ms` | 2889 … 9105 | 1509 … 9058 | **not separated by this** |
| `tail_ms` | 140 … 330 | 20 … 390 | **not separated by this** |
| `t_engine_first_byte_ms` | 4700 … 26684 | 536 … 38732 | **not separated by this** |
| `emit_reason` | `boundary` ×4 | `boundary` ×19, `forced` ×2, `head_end` ×2 | weak, and 19/23 of the rest are also `boundary` — **not separated by this** |
| `terminal_mark` | `sentence` ×4 | `sentence` ×17, `clause` ×5, `none` ×1 | same shape — **not separated by this** |
| `error` | `None` ×4 | `None` ×23 | no failures anywhere |
| `head_trim_bounded` | `False` ×4 | `False` ×23 | no bound anywhere |
| `onset_level_db` | −45.18 … −35.65, p50 −43.19 | −49.04 … −27.54, p50 −44.84 | **not separated by this** — the four sit inside the rest's range |

**What does cluster is the run.** Three of the four are in one reply:

| run_id | first ts | n clauses | n over | `head_trim_ms`, in clause order |
|---|---|---|---|---|
| `r59e7d0ecb4ca` | 19:52:27.766Z | 3 | 0 | 970, 670, 490 |
| `r3b11a309e6b5` | 19:52:48.297Z | 3 | 0 | 750, 610, 730 |
| `r2689ac896afd` | 19:53:03.982Z | 4 | 0 | 580, 490, 590, 700 |
| `r500b13a3f0d4` | 20:35:18.282Z | 9 | **3** | 710, 450, **1010**, 490, 550, **1010**, **1000**, 150, 490 |
| `rfeda377aac96` | 22:48:43.951Z | 3 | 0 | 490, 440, 950 |
| `r1aea5c68d71a` | 22:49:26.329Z | 5 | **1** | 750, **1100**, 810, 600, 500 |

`r500b13a3f0d4` is also the longest reply in the record (9 clauses) and holds both the largest
cluster of long trims *and* the single shortest trim in the whole population (150 ms). Whether
that is the reply's length, its content, or the engine's state at 20:35 is **not answerable
from the trace**, and the two candidate causes are not separable at n=4. Stated as a
description, not a finding: **three of the four over-trims are consecutive-ish clauses of one
9-clause reply spoken at 20:35Z, and the fourth is a different reply two hours later.**

There is no time clustering beyond that: the four span 2 h 14 m.

## 5. Threshold and bound as constraints — and the limit of this data

### What can be said

* **No threshold at or below −50.0 dBFS would have fired earlier** on any of the 27, by
  definition of what was recorded: the first frame over −50 is at `head_trim_ms + 40`, and a
  *lower* threshold can only fire at or before that. The trace gives no frame levels before
  the onset, so **how much earlier a lower threshold would have fired is unknown** for every
  clause in the population.
* **A threshold above −50 would have fired later or not at all** on the 12 clauses whose
  onset frame read ≤ −45.0 dBFS. Raising the floor to −45 would have *lengthened* 12 of the 27
  trims by an unknown amount and pushed some toward the scan bound. Raising it is therefore
  the wrong direction on this evidence.
* **A bound that would have prevented every trim over 990 ms is any bound ≤ 1000 ms**, applied
  *as a cut*. It is not the current constant: the current constant bounds the scan, and on the
  bound path nothing is cut at all (§3, §8). A cut-bound would have to be a new behaviour —
  "trim at most B ms" — not the existing `CLAUSE_TRIM_HEAD_MAX_MS`.
* **A cut-bound of 1000 ms would have changed 4 of 27 clauses** (1010, 1010, 1000→unchanged at
  exactly 1000, 1100), leaving ≤ 110 ms of the engine's head in place on each. A cut-bound of
  900 ms would have changed 6 of 27 (adding 950 and 970). Those are the only two rows the data
  supports; anything finer is invented.

### What cannot be said, exactly

**This population cannot settle whether any of the 27 cuts removed speech.** The trace records
*where the onset was detected* and *at what level*, and nothing whatever about the audio
before it. A cut that removed 1,100 ms of true digital silence and a cut that removed 800 ms
of silence plus a 300 ms leading fricative at −55 dBFS produce **identical rows**:
`head_trim_ms = 1100`, `onset_level_db` = the body's level, `head_trim_bounded = False`. That
is the whole of the gap, and no re-reading of the existing fields closes it.

### The exact fields that would answer it

Two, both cheap, both writable on the row through the existing `CLAUSE_TRIM_FIELDS` tuple
(tts.py:1026) so no second spelling can appear:

1. **`head_max_db`** — the maximum 10 ms frame RMS in dBFS over the bytes actually
   **dropped**. This is the field that answers item 5 directly: if the loudest thing in the
   discarded head sits at the engine's noise floor, the cut removed nothing; if it reads −55,
   a phoneme was thrown away and the −50 floor is too high. Cost: one pass over frames already
   scanned, so it can be accumulated inside the existing `_scan_head` loop (tts.py:1313–1323)
   for no extra work at all — the loop already computes `_frame_dbfs` on every one of those
   frames and currently discards the value.
2. **`onset_ms`** — the detected onset's absolute position in the clause, recorded
   **whether or not the head hold is on**. Today the position exists only when the hold is on
   (`head_trim_ms`); with the hold off, `_sniff_onset` (tts.py:1372–1381) records the level and
   throws the position away, so `head_trim_ms` reads 0.0. Adding it means task 80 can gather a
   live population of any size **with the knob off and nothing cut** — no risk to Ryan's
   speech, no second corpus, and on the engine the robot actually speaks with. On tonight's
   evidence that is the single highest-value change in this file: the control population above
   is already 119 clauses in three minutes' worth of the ledger, and it would have carried the
   positions too.

A third, if the frame-level detail is wanted: **`head_profile`** — the first crossing at a
small ladder of thresholds, e.g. (−70, −60, −50, −40), as four ms values. That measures the
ramp on the **live** path directly, which is the quantity results 72 §B.7 only ever measured
off-path.

## 6. What `head_trim_ms` is — the four hypotheses, settled

Put to it: (a) quantised on the engine's **chunk grid**; (b) the point where the first-clause
**hold** released, not where the detector fired; (c) **accumulated** across chunks, so a head
spanning two chunks reports their sum; (d) written on a path where **the detector never ran**.

### From the code

`head_trim_ms` is set in exactly one place, `ClauseSilenceTrim._scan_head`:

```
tts.py:1314   while self._scanned < frames:
tts.py:1315       start = self._scanned * self._frame
tts.py:1317       level = _frame_dbfs(frame, self._floor_peak)
tts.py:1318       if level is not None and level > self._level:
tts.py:1319           self.onset_level_db = round(level, 2)
tts.py:1320           drop = max(0, start - self._preroll)
tts.py:1321           self.head_trim_ms = round(drop / self._bytes_per_ms, 3)
```

* `start` is an **absolute byte offset into this clause's own head buffer**, counted in
  `self._frame` = 480-byte units (10 ms at 24 kHz, tts.py:1220). It is a waveform position.
  → **(a) refuted**: the chunk grid appears nowhere in the arithmetic; `_head_buf` is a flat
  `bytearray` accumulated across chunk boundaries (tts.py:1249).
  → **(c) refuted**: `start` is an offset, not a sum; `_scanned` is a frame cursor that
  advances monotonically and is never added to anything.
* The trim is constructed **per clause** and fed **only** the engine's PCM for that clause
  (`session.py:3267–3277`, "one trim per clause, at this engine's rate"; the two feed sites are
  `session.py:3063` and `session.py:2615`, both `trim.feed(pcm)` straight off
  `self.tts_engine.stream(...)`). Nothing is prepended, and the first-clause hold
  (`BRAIN_DECODE_PACING=first_clause_hold`, `BRAIN_FIRST_CLAUSE_RELEASE=event`, both live on
  pid 3217463) acts on *when the reply's decode is released*, not on the bytes inside a
  clause's stream. → **(b) refuted**.
* With the hold off, `_head_done` starts `True` (tts.py:1229) and `_scan_head` never runs, so
  `head_trim_ms` stays `0.0`. Every non-zero value in the store therefore came from that loop
  and from nowhere else. → **(d) refuted**.

### From running the shipped class

`trim_arith_check.py`, against the real `ClauseSilenceTrim` on synthetic PCM — 1,140 ms of
digital silence then a hard −20 dBFS onset, fed at five different chunkings:

```
  engine chunk 30720     head_trim_ms=1100.0  dropped_bytes=52800  first_piece_bytes=8640
  split 14474/16246      head_trim_ms=1100.0  dropped_bytes=52800  first_piece_bytes=8640
  tiny 8-byte chunks     head_trim_ms=1100.0  dropped_bytes=52800  first_piece_bytes=8
  one 3140 ms chunk      head_trim_ms=1100.0  dropped_bytes=52800  first_piece_bytes=97920
  ragged 7001            head_trim_ms=1100.0  dropped_bytes=52800  first_piece_bytes=3208
  expected = onset_frame_start - preroll = 1140 - 40 = 1100
```

Chunk-size invariant, and equal to `onset − 40` every time. Walking the onset in 10 ms steps
gives 460 / 470 / 480 / 480 / 1100 for heads of 500 / 510 / 520 / 525 / 1145 ms — the 10 ms
frame grid, and nothing coarser.

### Against the live record, byte for byte

The engine's unit of delivery in the window is **30720 bytes = 640 ms** at 24 kHz, handed over
whole (×32) or split by the transport as **14474 + 16246** (×125 / ×126 — and those two sum to
exactly 30720). Measured over every chunk record in the window.

If the trim were chunk-grid quantised, the first chunk delivered after a cut would be one of
those whole delivery sizes. **It is a partial on 27 of 27.** Sizes observed: 1440, 1920, 2400,
2880, 4320, 6314, 6720, 7200 (×5), 7274, 8640, 9120, 9194 (×2), 9600, 11114, 11594, 12960 (×2),
13114, 13440, 15840, 26400, 29280.

The 1,100 ms clause reproduces exactly. `r1aea5c68d71a#1` recorded `head_trim_ms = 1100` and a
first delivered chunk of **8640 bytes**. 1,100 ms = 52,800 bytes; the engine chunk is 30,720, so
52,800 = 30,720 + 22,080 and 30,720 − 22,080 = **8,640**. The synthetic reproduction at the
same chunking gives 8,640. The same arithmetic closes on `r1aea5c68d71a#0` (750 ms → 36,000
bytes → a 14,474-byte transport piece cut at 5,280, leaving 9,194 — the recorded first chunk).

**`head_trim_ms` is a byte-exact waveform position on the 10 ms frame grid.** The number we
retracted the feature over is the number we thought it was. What is *not* what we thought is
the 990 ms it was compared against.

## 7. What this population can and cannot settle

**It can settle:**

* That the head hold ran on exactly **27 live clauses**, in one session, over 2 h 57 m, in 6
  replies, and on no bench session.
* That the trim's recorded cut is a true position in the engine's PCM for that clause, to the
  byte (§6).
* That the **bound never fired** — `head_trim_bounded` is false on all 27 — so nothing in this
  record is a bound case, and the bound's behaviour was never exercised live.
* That the **onset-level distribution is not a property of the trim**: the hold-off control
  (n=119, same engine, same detector) has the same distribution, so "12 of 27 near the floor"
  carries no verdict (§2).
* That **nothing recorded on the clause row separates the four long trims from the other 23**
  (§4), beyond three of them sharing one reply.
* That every clause in the window was spoken by the **live TTS the robot actually uses**
  (`BRAIN_VOICE_TTS_URL` on pid 3217463 points at the robot's TTS host, port 8013 — read from
  the running process, not from a file). Unlike `bench/80/gx10-2/index.json`, whose provenance
  the orchestrator has since confirmed as task 78's stand-in at `127.0.0.1:8014`, this
  population's provenance is not in doubt.

**It cannot settle:**

* **Whether any of the 27 cuts removed audible speech.** The trace has no field describing the
  audio that was discarded. This is the gap, and §5 names `head_max_db` as the field that
  closes it.
* **What threshold would have fired on the true onset.** For every clause the trace records
  one crossing at one threshold. Where a lower threshold would have fired is unrecorded, so no
  candidate floor can be scored against this population. §5 names `head_profile` for that.
* **Why the engine delivered ~1.05 s of sub-threshold head on three clauses of one reply.**
  Nothing on the clause row correlates with it (§4), and the engine's internal state is not in
  the ledger.
* **Anything at n = 4.** The four over-trims are a description with ids, not a sample.

**The consequence for task 80's acceptance test.** Because §6 shows the cut is exactly
`onset(−50) − 40`, any candidate parameter set can be scored against these 27 *arithmetically*
for the cut it would have made — but only from the onset position the trace already has, which
is the position at **−50 dBFS and no other threshold**. So a proposed floor of, say, −60 dBFS
**cannot** be shown not to reproduce these four from this data. It can only be shown to cut
*at least* as much. **Demonstrating that a new parameter set does not reproduce these four
requires re-measuring them, and the only way to re-measure them on the live path is to add
`head_max_db` / `head_profile` and gather again with the knob off** — which is possible
precisely because `onset_ms` would be recordable with nothing cut (§5.2).

## 8. The trim's live parameters, as they are today

Read from source at HEAD `32f201f2` and from pid 3217463's `environ` (never from a `.env`,
never from a default, never from a brief).

### The constants

| constant | file:line | source value | live value | changed by any knob? |
|---|---|---|---|---|
| `CLAUSE_TRIM_FRAME_MS` | `brain/src/brain/gateway_voice/tts.py:1000` | `10` | **10 ms** = 480 bytes at 24 kHz | no |
| `CLAUSE_TRIM_LEVEL_DBFS` | `tts.py:1004` | `-50.0` | **−50.0 dBFS RMS** | no |
| `CLAUSE_TRIM_PREROLL_MS` | `tts.py:1006` | `40` | **40 ms** = 1,920 bytes | no |
| `CLAUSE_TRIM_HEAD_MAX_MS` | `tts.py:1010` | `1200` | **see below — not 1,200 ms as a cut** | no, but see below |
| `CLAUSE_TRIM_TAIL_MAX_MS` | `tts.py:1022` | `400` | **400 ms** (tail measurement only) | no |
| `TTS_SAMPLE_RATE` | `brain/src/brain/gateway_voice/protocol.py:59` | `24000` | **24 kHz** — and the trace's own `sample_rate` is 24000 on every row in the window | no |

Derivations, `tts.py:1220–1223`: `_frame = 480 B`, `_preroll = 1920 B`, `_head_max = 57600 B`,
`_tail_max = 19200 B`. Threshold-to-sample: `_floor_peak = int(32768 × 10^(−50/20)) = 103`
(tts.py:1218) — a frame whose peak sample is ≤ 103 is rejected without computing RMS.

**No environment variable modifies any of these five numbers.** `grep` over all of
`brain/src/brain/` finds no other reference to `CLAUSE_TRIM_LEVEL_DBFS`,
`CLAUSE_TRIM_PREROLL_MS`, `CLAUSE_TRIM_HEAD_MAX_MS`, `CLAUSE_TRIM_FRAME_MS` or the `level_dbfs`
parameter outside `tts.py` itself; `session.py:3275–3277` constructs the trim with
`sample_rate`, `enabled` and `head` only, and takes the threshold's default. So the
`FIRST_CUT_MIN_CHARS = 0` → "live floor of 37 characters" pattern **does not apply to the four
numbers**. It does apply to the bound, in a different way.

### The knobs, read from `/proc/3217463/environ`

| knob | file:line of the read | live value | effect |
|---|---|---|---|
| `BRAIN_CLAUSE_TRIM` | `tts.py:1035`, read at `session.py:848` | **unset → ON** (default on unless in `("0","false","no","off")`, tts.py:1065–1068) | the trim runs: onset measured, tail measured, pause shortened |
| `BRAIN_CLAUSE_TRIM_HEAD` | `tts.py:1059`, read at `session.py:852` | **`0` → OFF** (must be in `("1","true","yes","on")`, tts.py:1071–1073) | the head is **not held and not cut**; `head_trim_ms` is written `0.0` on every clause |
| `BRAIN_TTS_TRACE` | — | **`1`** | the `tts_trace` rows exist at all |
| `BRAIN_DECODE_PACING` | — | **`first_clause_hold`** | reply-level pacing; does not enter the clause's PCM (§6) |
| `BRAIN_FIRST_CLAUSE_RELEASE` | — | **`event`** | as above |
| `BRAIN_FIRST_CLAUSE_MIN_S` | — | **`2.0`** | as above |
| `BRAIN_VOICE_TTS_FIRST_CUT_CHARS` | — | **`120`** | the cutter, not the trim |

**The retraction is confirmed live: `BRAIN_CLAUSE_TRIM_HEAD=0` on pid 3217463 right now.**

### The live window, after everything

**With the head hold OFF (today): `head_trim_ms` is identically 0.0 and no byte is cut.** The
onset's *level* is still measured and written; its *position* is not.

**With the head hold ON, the live window of `head_trim_ms` is `[0, ~1230] ms` — not
`[0, 1200]`, and the ceiling is a function of the engine's delivery size, not of the
constant.** This is the `FIRST_CUT_MIN_CHARS` pattern in its second form: the constant is real
but the arithmetic around it makes the live bound something else.

`_scan_head` (tts.py:1313–1330) scans **every frame already in the buffer** before it tests the
bound. So a crossing past 1,200 ms that is already in the buffer is found *first* and trimmed;
the bound fires only when a whole delivery lands with no crossing anywhere in ≥ 1,200 ms of
accumulated frames. Run against the shipped class:

```
  the bound's LIVE value, per delivery size (live engine chunk = 30720 bytes = 640 ms)
    640 ms chunks         largest UNBOUNDED trim: head=1270 ms -> head_trim_ms=1230.0 (bound first fires at head=1280 ms)
    the split delivery    largest UNBOUNDED trim: head=1270 ms -> head_trim_ms=1230.0 (bound first fires at head=1280 ms)
    whole clause in one delivery
                          largest UNBOUNDED trim: head=3990 ms -> head_trim_ms=3950.0 (bound NEVER fires)
```

With the engine's live 640 ms deliveries the ceiling is **1,230 ms**. If the engine ever
delivered a clause in one piece — which it does for short clauses — the bound **cannot fire at
all**, because the onset is already in the buffer when the first scan runs, and the trim is
unbounded. The observed max, 1,100 ms, is inside the 1,230 ms live ceiling, so no clause in
the record came near it.

**And `CLAUSE_TRIM_HEAD_MAX_MS` is not a bound on the cut in any case**: on the bound path
`_release_head(0)` drops nothing (tts.py:1327). A bound that limits the *cut* does not exist in
the code today. Task 80 should treat "the bound" as a thing to be **built**, not tuned.

## 9. Corrections to the brief this read produced

| claim as briefed | verdict |
|---|---|
| "27 clauses spoken since 19:07Z" | **n = 27 confirmed; window wrong.** The population runs 19:52:27.766Z → 22:49:26.329Z; **0 clauses** were spoken between 19:07Z and 19:52:27Z. 6 runs, session `reachy` only. |
| `head_trim_ms p50 610 / p90 1010 / MAX 1100` | **confirmed exactly.** (min 150, not briefed.) |
| "4 of 27 trims EXCEEDED 990 ms" | **arithmetically confirmed**, but it is **not evidence of over-trimming**: 990 ms comes from results 72 §B.7b, measured on task 78's stand-in, off-path. §0, §6. |
| "12 of 27 onsets landed within 5 dB of the −50 dBFS floor (min −49.0, p50 −44.3)" | **numbers confirmed** (min −49.04, p50 −44.26); **the inference is not.** The hold-off control, n = 119, gives 49/119 = 41% vs 44% — the same distribution. It says nothing about the trim. Worse, near-floor firing is the *conservative* case, not the risky one. §2. |
| "`head_trim_bounded` being set would mean the bound did the cutting" | **wrong.** On the bound path nothing is cut: `_release_head(0)`, `head_trim_ms` stays 0.0, bytes out == bytes in. `head_trim_bounded = True` records a cut that did **not** happen. §3, §8. |
| "bounded at 1,200 ms" | **wrong as a live value.** 1,200 ms bounds the **scan**. The live ceiling on the cut is ~1,230 ms at the engine's 640 ms deliveries, and is **unbounded** when a clause arrives in one delivery. §8. |
| the field list (`index`, `chars`, … `text_truncated`) | **incomplete.** The clause object also carries `t_first_sent_ms`, `t_last_sent_ms`, `take` and `error`. (All present; none of them separates the four.) |
| "`ledger.ts` is a COLUMN", "`tts_trace` is not double-encoded", "group by `session_id`" | **all three confirmed.** The session grouping mattered: it is how "no bench session ever had the head on" is established. |
| the orchestrator's "the corpus's onsets do not ramp, contradicting §B.7b" | **withdrawn by the orchestrator mid-task, and correctly.** The −50→−40 interval (median 10 ms) and the −40→working-level interval (20–40 ms) are different quantities that were compared under one name; both are true of all 42 corpus clauses and there was never a conflict. This is the **stopwatch-named-by-the-wrong-thing** fault CLAUDE.md records from task 50 — the "TTFB" that meant time-to-1.37-s-of-audio in one arm and time-to-85-ms in the other. It is recorded here because a brief's premise is worth the same audit as a result. Nothing in this file rests on the corpus. |

## 10. Provenance and hygiene

* Read-only throughout; the store was opened `mode=ro` with `uri=True` and never written.
* No `sudo`, no `systemctl`, no restart, no deploy, no `git add/commit/push`.
* gx10-2, the robot (`10.0.0.43`, `192.168.88.2`) and the TTS service (`192.168.200.2:8013`)
  were not contacted. `trim_arith_check.py` synthesises its own PCM and opens no socket.
* Knob values were read from `/proc/3217463/environ`, never from a file or a default.
  `BRAIN_VOICE_TTS_KEY` is in that environ; **its value is not recorded here or anywhere**,
  and only the URL's host:port is quoted.
* Both scripts in this directory were run before this file was written; the blocks quoted
  above are their output.
* No clause text, no turn text, no `text` or `text_truncated` field value appears above.

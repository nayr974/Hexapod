# C.2 cell 2 — perception ON, store sink off — and the paired slice

Armed `2026-09-12T04:43:31.855Z`, **+660.037 s** before gx10-1's actual start
`04:54:31.892286Z`; gap 0.000 s. Stopped 05:05:46.288Z.
`tts_posts_live=51 tts_posts_merged=51 backfilled_extra=0`.

One continuous window deliberately covering three things, because a single
uninterrupted capture is what made the 04:14 kill demonstrable rather than
arguable:

| span | what |
|---|---|
| 04:44:05.961 – **04:44:41.474** | an **aborted cell 2**, EXCLUDED |
| 04:53:34 – 04:53:44 | a **reflective pass**, in the lead |
| **04:54:31.892 onward** | cell 2 |

The abort: gx10-1's runner waited on an epoch 1,200 s in the past and started
immediately. Four clauses, one socket `:42448`, **no pairing** — so the preflight
held even in the accident, and the ghost was still dead half an hour after the
kill. Bounded here to 04:44:41.474; exclude 04:44:05.961–04:44:45.

## THE PAIRED SLICE — the deliverable

Over gx10-1's two speak-arm windows, the only spans in which both cells did the
same work (62.831 s and 61.800 s, 1.031 s apart, 3 clean runs each):

| cell | span | clauses | sockets | overlaps | median interval |
|---|---:|---:|---:|---:|---:|
| 1 perception OFF | 62.83 s | 12 | 3 | **0** | 4.179 s |
| 2 perception ON | 61.80 s | 12 | 3 | **0** | 4.161 s |

| cell | GPU n | >50 % | median | power mean | **Tier B chg** |
|---|---:|---:|---:|---:|---:|
| 1 | 30 | 21 | 96 % | 28.09 W | **0** |
| 2 | 30 | 21 | 95 % | 28.08 W | **0** |

    power difference cell2 - cell1 = -0.01 W, pooled SE 2.49 W -> 0.01 SE
    busy fraction 21/30 vs 21/30, identical
    stt_tx 2,449 vs 2,516 B/s (3 %), one STT socket each

**Result, with its precision:** gx10-2's GPU, clause cadence, socket behaviour and
STT load are **indistinguishable** between perception-off and perception-on, **at
n=30 samples per cell, detection floor ≈ 5 W.** Not "no effect" — a null without
a floor reads as stronger than it is. It licenses nothing about a longer cell, a
busier room, perception with its sink on, or more than three runs per cell.

> **THE FLOOR IS THIS BOX'S AND DOES NOT TRAVEL.** ~5 W is a property of
> *gx10-2's* sampler over *these* 30 samples. Added 2026-09-12T05:25Z because it
> was then used across the fabric: a draft of results 31 took this floor and
> called a **gx10-1** effect undetectable with it. Recomputed from gx10-1's own
> CSVs over the same 62 s speak windows, that effect is
>
>     perception OFF  n=62  power p50 11.57 W  util p50 0.0 %  p95 0 %
>     perception ON   n=61  power p50 14.22 W  util p50 9.0 %  p95 9 %
>     difference +2.65 W p50, +2.69 W mean, pooled SE 0.074 W -> 36.2 SE
>
> **Thirty-six standard errors — nowhere near any floor.** So perception costs
> gx10-1 about **+2.65 W standing** on a box idling near 11.6 W, roughly 23 %,
> while costing gx10-2 nothing detectable. **Stating a limit and scoping it are
> two different jobs**; this file did the first and not the second.
>
> And gx10-1's GPU is idle in the speak window in *both* cells — util p50 **and**
> p95 0 % with perception off — because TTS runs on gx10-2, so no part of the
> speech path touches gx10-1's GPU. **The +2.65 W is therefore perception's
> standing cost with no interaction term**, which is a stronger result than the
> null it replaced: a number rather than an absence.
>
> The corrected pair: **perception is free to the speech path on both boxes, and
> not free on the box that hosts it.** The placement decision is unchanged; its
> justification is now true rather than convenient.

## Three caveats this box raised, all artefacts of the wrong window

| raised | over the whole cell | over the speak arm |
|---|---|---|
| Tier B unmatched | 11 recalls vs 1 | **0 vs 0** |
| STT 1.5x higher in cell 2 | 1,677 vs 2,484 B/s | **2,449 vs 2,516 B/s** |
| +22.3 s to first clause | 0.241 s vs 22.522 s | not a property of either system |

The 22 s was a **deliberate 20 s warm-up** plus 2.25 s of tick bring-up, so the
first measured run would not measure engine warm-up. The other two were the
blocked ten-turn arm — different lengths on each side, never meant to be
compared — contributing unequal load to a control that spanned it.

**Each was a correctly measured number belonging to a window that was not the
comparison.** That happened four times in one night, in four different tools; this
was the first one stopped before publication rather than retracted after.

## Also established here

* **STT recognition is cheap beside synthesis on this GPU.** Every GPU sample
  above 50 % with no synthesis beside it — 7 of 7 in cell 2, 22 of 24 in cell 1 —
  sits within 5 s of a **Tier B** transaction. The control has two material
  movers, not three; STT is a bytes-only difference and must be labelled as such,
  or the next reader repeats the inference this box made and withdrew.
* **The mind's reflective pass runs on a 1800.0 s period**, re-phased on every
  brain restart. Two passes captured here by byte onset, `rx`-to-`rx` and
  `tx`-to-`tx` both exactly 1800 s; gx10-1 then confirmed 1800.0 s with a 22 ms
  median error across **51** intervals from its store. The 12.1 s "drift"
  originally reported was an interval spanning a brain restart.
* **The ledger row marks the pass's END.** Work begins ~4 s earlier: `rx` onset
  04:x3:34, `tx` 04:x3:38, row written 04:x3:38.5. A window anchored on ledger
  timestamps is systematically ~4 s late at its head; clear `ledger − 5 s` to
  `+6 s`.
* **Cross-validation of two instruments:** `stt_tx` bytes against gx10-1's
  `speech_end` count gives 7,282 and 8,339 bytes per final across the two cells —
  agreeing to 15 % by wholly unrelated means. `stt_tx` can proxy for a final count
  when the ledger is not to hand.

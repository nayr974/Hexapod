# elicit-engine-only — the one-knob proof, and two defects cancelling

Armed `2026-09-11T18:18:25.733Z`, **54.267 s ahead** of gx10-1's 18:19:20Z start,
gap 0.000 s. Stopped 18:24:14.008Z.
`tts_posts_live=36 tts_posts_merged=36 backfilled_extra=0`.

Only `BRAIN_FIRST_CLAUSE_MIN_S=2.0` was set; the session knob was removed from
the environment. The question was whether one knob now reaches both cutters.

**It does, and the stated acceptance still failed.** Zero dry gaps in all three
runs, but run 2's opener reached the speaker at **15 characters against a
30-character floor** — the engine had counted **78**, and 63 of them were
`[EMOTION:thinking]` and whitespace. The floor is measured on raw model text and
spent on stripped text.

## What this box could and could not see

**Could not:** the tag asymmetry, at all. The TTS access log carries method,
status and socket — no payload, no length — and port 8013 is the one service
`portbytes.py` marks `UNOBSERVABLE` (`-1`), because the container is port-mapped
and docker owns the socket. gx10-1's `tts_trace` is the only instrument that sees
what the speaker received. No independent check on 78-vs-15 exists here.

**Could:** what those characters bought.

| run | chars | audio | ms/char |
|---|---:|---:|---:|
| 1 `r29ae8a0e0a45` | 33 | 3,680 ms | 111.5 |
| 2 `r9823dacd9764` | **15** | 3,120 ms | 208.0 |
| 3 `r41a92effbd46` | 30 | 4,560 ms | 152.0 |

## Two defects running in opposite directions

The floor converts 2.0 s at an assumed **15 chars/s**. Run 2's 15 characters
bought 3,120 ms — 56 % above the 2,000 ms the floor exists to guarantee. **Run 2
passed the runway test not because the floor worked but because the conversion
under-counted what a character buys**, cancelling the tag over-count.

The consequence, and it is the reason the two changes must land together:
correcting the conversion alone lowers the floor and removes the margin that is
currently hiding the tag bug. To buy exactly 2,000 ms these three openers needed
17.9, **9.6** and 13.2 characters — all below 30.

## The rate was never varying, and that retires this section's own framing

gx10-1 then fitted **833 clauses**: `audio_ms = 697.80 + 60.146 x stripped_chars`.
The "2.8x spread in the exchange rate" recorded here and in results 28 is
`a + b·n` read as if it were `b·n` — a fixed ~698 ms lead-in divided by a small n
looks like an enormous per-character cost and by a large n like a small one. The
rate is constant; what varies is how much of a short clause is the fixed term.
Both of us had the right conclusion by the wrong mechanism.

## Clause 0 is a different population — checked before agreeing

All six clause 0s measured tonight, against that all-clause fit: **6 of 6 above
the population median, 3 of 6 above p95, mean residual +1,474 ms** against a
population median of −38.5. Under the fit's own distribution that is p = 0.016
and p = 2.2e-3. The model was being fitted on one distribution and applied to
another.

gx10-1 settled the magnitude with 158 clause 0s rather than six:

| population | n | a (ms) | b (ms/char) | p5 | sd |
|---|---:|---:|---:|---:|---:|
| clause 0 only | 158 | 843.6 | 57.073 | −886.0 | 588.3 |
| clauses 1+ | 675 | 665.6 | 60.478 | −930.0 | 887.5 |
| all | 833 | 697.8 | 60.146 | −913.9 | 840.0 |

Clause 0 carries **178 ms more fixed cost**. The effect on the floor is **one
character** — 36 from the clause-0 fit against 37 from the all-clause fit — so
37 is conservative under both. The specification error is real and immaterial,
which is the outcome neither box could assert without measuring it.

**Refitting does not absorb these six.** Against the tighter clause-0 fit they
get worse, not better: mean **+2.42 sd**, 6/6 positive, three above +3 sd.
Elicited openers with a floor on are a sub-population of a sub-population and
nothing should be generalised from them. What they were good for is noticing the
model was outside its own distribution.

## Why an audio-only acceptance will not discriminate

The new criterion is clause 0 audio ≥ 2,000 ms. With a 37-character floor that
buys 2,069 ms at the clause-0 p5, 2,955 ms at its mean, and ~4,379 ms for this
shape. **Every opener in both of tonight's arms already cleared it — including
run 2's failing 15-character one at 3,120 ms.** A bar equal to the design target
of a mechanism that over-delivers by 2x cannot fail.

Audio is the right quantity; 2,000 ms is the wrong threshold for this probe. The
discriminating measure is the **margin** — clause 0's audio against the time to
clause 1's first byte, which moved +351.1 ms dry to −748…−1,059 ms tonight. It
has a natural zero and a regression moves it.

And **no audio-based criterion catches the tag defect at all**, because a
tag-padded opener still buys plenty of audio when the words around it are real.
Run 2 is the proof. The check for that half is `decode_pacing` carrying raw and
stripped counts side by side. Two defects, two checks.

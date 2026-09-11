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

> **Corrected 2026-09-11T19:34Z.** That +2.42 sd was substantially **this
> document's own defect**, not a property of openers. Four of the six carry
> literal tag text in clause 0, confirmed by gx10-1's reconstruction:
>
>     r1cb8acfea4b1  33ch  +2.16 sd  TAG TEXT     rdb7681b7175f  36ch  +1.60 sd  clean
>     rbc41ab1c60c3  38ch  +3.31 sd  TAG TEXT     r29ae8a0e0a45  33ch  +1.62 sd  clean
>     r9823dacd9764  15ch  +2.41 sd  TAG TEXT     r41a92effbd46  30ch  +3.41 sd  TAG TEXT
>
> tag-bearing mean **+2.82 sd**, clean mean **+1.61 sd**. Clause 0 is still a
> different population — the clean points run high — but the magnitude reported
> here, and given to gx10-1 as an argument about populations, was inflated by the
> thing that was about to be fixed.
>
> **And the same contamination reaches the fits the floor is derived from.**
> Clause 0 is exactly where `[EMOTION:...]` appears, so spoken tag text adds
> audio without adding recorded characters: the clause-0 fit is biased **upward**,
> it over-predicts audio per character, and a floor derived from it **under-asks**.
> That inverts the caution recorded earlier in this session — decontaminating
> pushes the floor **up**, not down — and the 178 ms clause-0 intercept difference
> may itself be partly this defect rather than prosody, since clauses 1+ are
> mostly where tags are not. 37 remains conservative under both contaminated fits
> and decontamination raises the requirement, so the floor errs safe either way;
> but "correct by construction given the fit" becomes "correct by construction
> given a fit biased in a known direction".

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

## Corrected 2026-09-11T19:29Z — this was not a tag-counting defect

This section recorded run 2's 15-character clause 0 as the floor over-counting
by tag characters. **It was worse than that, and the evidence was already here.**

gx10-1's emitter column, added after this arm, caught the real defect in a later
run: clause 0 was the literal text **`'Ryan. [EMOTION:'`** — a tag *fragment*,
handed to the engine and spoken aloud. The emit reason was `forced`, not the
`flush` that had been hypothesised. Cause: the tag arrived split across deltas so
`parse_tags` never saw it whole, no boundary was found, the buffer hit the
70-character ceiling, and the forced cut's mark scan took the last `:` in the
window — the colon inside the tag.

**`'Ryan. [EMOTION:'` is exactly 15 characters**, and run 2 here bought
**3,120 ms** — identical to the value to the later run's confirmed case, on a
different reply under a different code version. Identical stripped length *and*
identical audio is a fingerprint. So this defect almost certainly fired here too,
at 18:19–18:23Z, and was filed as a counting problem.

**The number that would have caught it was already flagged in this file.** The
residual against the clause-0 fit is **+1,420 ms, +2.41 sd** — reported at the
time as "the 15 is a real 15" and left there, because a route was not what was
being looked for. Two large residuals had already been computed this evening and
treated as the shape of elicited openers; this one was a clause whose text was
not prose.

A prevalence pre-filter follows from it, needing no text reconstruction: flag any
clause 0 whose audio sits more than ~2 sd above the clause-0 fit for its stripped
length (15 chars: fit 1,700 ms, flag above 2,876 ms). Both known cases clear it
by 244 ms. It over-flags, since openers genuinely run high — it is a candidate
list to reconstruct, not a count.

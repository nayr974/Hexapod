# B.7b — the head is constant, not proportional; and it varies enough that a fixed trim is unsafe

Twelve clauses, **17 to 191 characters** (11.2×), one arm at `chunk_size` 8, PCM
kept, back to back. 16:10:29Z to 16:11:33Z — **64 seconds**, twelve requests, so
the lock was held for about a minute in total. Ten kept, two excluded for Tier B
contention.

## The answer: constant

| | |
|---|---|
| chars range | 17 → 191 (**11.2×**) |
| leading silence range | 450 → 900 ms (**2.0×**) |
| median | **490 ms** (mean 546, sd 133) |
| correlation with chars | **r = −0.455** |

If the head were proportional, an 11.2× range in characters would give an 11.2×
range in the head. It gives 2.0×, and the correlation is **negative** — if
anything the shortest clause (17 chars) had one of the longest heads (680 ms).
**The head is a property of generation, not of the text length.** B.7's 480 ms at
64–66 chars was the median, not a coincidence of that length.

Trailing silence likewise: 40 → 320 ms, median 165 ms, r = −0.397.

## An independent confirmation of gx10-1's fit

Fitting audio duration against characters on the kept rows:

    gx10-2, 10 bench clauses   audio_s = 0.951 + 0.05014 x chars   (r = +0.991)
    gx10-1, 1,091 live clauses audio_s = 0.961 + 0.0573  x chars

**The intercepts agree to 10 milliseconds** — 0.951 against 0.961 s — from two
entirely different measurement paths, twelve bench clauses on one box against
1,091 live clauses on the other. That is strong evidence the intercept is real
and is the engine's fixed overhead rather than an artifact of either fit.

The slopes differ (0.0501 vs 0.0573), which is what different content and pacing
would do; the intercept is the part that transfers.

My measured head + tail is 490 + 165 = **655 ms** against the 951 ms intercept.
The remaining ~300 ms is not accounted for here and should not be assumed to be
more silence — it may be low-level audio above −50 dBFS at the edges of the
utterance. I have not decomposed it.

## THE ONSET IS RAMPED, NOT ABRUPT — and this governs the trim

First five 10 ms frames at or above −40 dBFS, kept rows:

| chars | onset (dBFS) |
|---|---|
| 17 | −26.0, −20.8, −20.0, −21.1, −29.5 |
| 34 | −27.7, −22.6, −18.5, −19.4, −19.2 |
| 50 | −27.1, −22.0, −20.5, −19.2, −18.5 |
| 70 | −34.5, −21.2, −19.0, −20.4, −23.0 |
| 88 | −37.6, −37.4, −15.9, −17.8, −19.0 |
| 146 | −21.6, −17.7, −19.2, −20.2, −19.7 |
| 154 | −26.0, −17.0, −15.7, −15.7, −15.3 |
| 155 | −39.4, −29.0, −18.7, −18.1, −18.5 |
| 169 | −34.1, −41.2, −36.5, −22.2, −21.2 |
| 191 | −26.5, −24.3, −24.7, −27.8, −28.9 |

Every onset **climbs**. The first frame above −40 is typically −21 to −39 dBFS
and reaches its working level 20–40 ms later. The 169-char clause takes **four
frames** to get there, and the 88-char one sits at −37 for two frames before
jumping.

**A trim that cuts at the −40 dBFS crossing will clip the attack of the first
phoneme.** It should leave a margin before that crossing — 30–50 ms covers every
onset here, and the 169-char case argues for the upper end.

## THE FINDING THAT MATTERS MOST FOR THE TRIM: it is not a fixed number

The head ranges **450 to 900 ms** with sd 133 ms across ten clean requests of one
voice at one `chunk_size` and one seed.

**So a fixed trim is unsafe in both directions.** Trim 480 ms and the 900 ms
clause keeps 420 ms of silence — the gap Ryan hears survives. Trim 600 ms and the
450 ms clauses lose 150 ms of real audio, clipping the onset.

The trim has to **detect** the onset per clause, not subtract a constant. The
numbers that make that safe are in this table: a −40 dBFS crossing with a 30–50 ms
pre-roll, applied per clause.

## Provenance

`chunk_size` 8, seed 1234, voice `ref_voice`, image `local-u026`. PCM under
`~/bench-archive/72/b7b/` as `b7b-<chars>chars.wav`, sha256 in `B7b-rows.json`,
out of `bench/`. 1 Hz Tier B record in `B7b-tierb-1hz.tsv`; the two excluded rows
(107 and 144 chars) were contended and are in the raw table, not the summary.
Nothing of Ryan's is in these files — the clauses are a purpose-built bench set,
`bench/72/clauses-b7b.txt`.

The 12 clauses span 17–191 rather than the 16–173 named in the brief; that range
came from Ryan's own clauses in the 15:44 reply, and I built a bench set covering
it rather than using his text.

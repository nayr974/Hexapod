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

---

# B.7c — the position effect is TEXT-DRIVEN, and it is the filler, not the whitespace

Four requests, 16:13:18Z–16:13:29Z, same 66-character clause, `chunk_size` 8,
PCM kept, all four Tier B idle.

| variant | chars | audio | head −50 | vs plain | tail −50 | zeros in first 600 ms |
|---|---|---|---|---|---|---|
| plain | 66 | 3.52 s | 480 ms | — | 150 | 9938 / 14400 |
| leading space + newline | 68 | 3.52 s | **480 ms** | **+0** | 150 | 9938 / 14400 |
| `"Okay, — "` filler + em dash | 74 | 5.04 s | **990 ms** | **+510** | 70 | **3672 / 14400** |
| trailing ellipsis | 66 | 3.44 s | 490 ms | +10 | 60 | 9897 / 14400 |

**A leading filler roughly doubles the head. Leading whitespace does nothing at
all** — the space-and-newline render is identical to plain in every measure
including the exact-zero count, so whitespace is stripped before generation.

So gx10-1's 236 ms first-clause penalty **is the text**, and the engine's
apparent "knowledge of position" is just the different words a first clause
carries. Direction and order of magnitude agree: one filler+dash opening costs
+510 ms here, and a live mix of openings — some plain, some filled — would
average to something smaller, which 236 ms is.

### One thing in that row is not what it looks like

The filler variant's head is 990 ms **but only 3,672 of its first 14,400 samples
are exactly zero**, against 9,938 for plain. Its head is *quiet* (below −50 dBFS)
without being digital silence — there is a low-level signal there that plain does
not have. So the filler does not simply extend the same silence; it puts
something in it. I have not identified what, and a trim keyed on −50 dBFS would
treat the two the same while a trim keyed on exact zeros would not.

### Limits

**n = 1 per variant.** These are single renders at a pinned seed, so they are
reproducible (B.3) but they are not a distribution. The +510 ms is one
observation of one filler; it establishes that leading text moves the head, not
by how much on average.

The ellipsis moved nothing meaningful (+10 ms head, and the tail fell 150 → 60 ms,
which is the direction an ellipsis rendering as a trailing pause would *not* go).

### For the trim

The trim's bound must cover the larger head: **450 to 990 ms** across everything
measured in B.7b and B.7c. That is a 2.2× range, and it reinforces B.7b's
conclusion — a fixed subtraction cannot work, the onset has to be detected per
clause, with the 30–50 ms pre-roll the ramped onsets require.

PCM under `~/bench-archive/72/b7c/`, sha256 in `B7c-rows.json`. Script
`b7c_leading_text.py`. Nothing of Ryan's is in it — the filler text is mine.

---

# B.7d — the openings that actually occur: the head moves, the rate does not separate

Four requests, 16:15:15Z–16:15:28Z, `chunk_size` 8, PCM kept, all Tier B idle.
B.7c's variants (whitespace, em dash, ellipsis) occur **0 of 1,091 times** in
Ryan's traffic per gx10-1, so they stand only as bounds on the head; these are
the shapes that open his replies.

| variant | chars | audio | head −50 | vs plain | voiced | rate (ch/s) | vs plain |
|---|---|---|---|---|---|---|---|
| plain | 66 | 3.52 s | 480 ms | — | 2.89 s | 22.84 | — |
| greeting-led `"Hey, Ryan. …"` | 77 | 5.04 s | **600 ms** | **+120** | 4.27 s | 18.03 | −4.81 |
| name-led `"Ryan, …"` | 72 | 4.24 s | 540 ms | +60 | 3.59 s | 20.06 | −2.78 |
| connective-led `"So, …"` | 70 | 4.72 s | 500 ms | +20 | 4.05 s | 17.28 | −5.56 |

## The head: yes, and it is about half the effect

A greeting adds **+120 ms** to the head, a bare name +60, a connective +20. So
the opening does move it, in the order gx10-1 predicted, and a greeting-led
clause 0 against a connective-led later clause is a **+100 ms** difference from
this cause alone.

That is **part** of the 236 ms, not all of it. The rest is elsewhere, and B.7b
already showed the head varies 450–900 ms clause to clause at constant text
shape, so some of a 236 ms average difference is simply that variance.

## The rate: THE HYPOTHESIS IS NOT REPRODUCED, and my measure cannot settle it

Clause 0 was expected to be **steeper per character** — articulation, not
silence. The rate does fall for every leading phrase, but **the connective falls
furthest (−5.56 ch/s), and connectives are what LATER clauses open with.** If the
effect were about first-clause articulation, the greeting should lead and the
connective should not.

So on this evidence the rate effect is **not clause-0-specific**: any short
leading phrase followed by a comma slows the whole utterance.

And my measure cannot tell you why, which is the honest limit. `chars_per_voiced_s`
counts everything between the leading and trailing silence as voiced, so **the
pause after the comma is inside the denominator**. A leading phrase adds a
mid-clause pause, and that alone lowers the rate without any change in
articulation speed. Separating the two needs pause detection inside the
utterance, which I have not done.

The comparison is also confounded by length: the variants are 70–77 chars against
plain's 66, so they are not the same sentence with a different opening, they are
longer sentences. A clean test would hold total length constant.

## What this leaves for the trim

Unchanged, and slightly widened: the head now spans **450–990 ms** across B.7b,
B.7c and B.7d. A greeting-led first clause sits at 600 ms, comfortably inside
that. The bound and the method stand — **detect the onset per clause, 30–50 ms
pre-roll, never a fixed subtraction**.

n = 1 per variant, pinned seed: reproducible, not a distribution.

PCM under `~/bench-archive/72/b7d/`, sha256 in `B7d-rows.json`, script
`b7d_opening_shapes.py`. Ryan's name appears in the bench text because the shape
under test is a name-led opening; none of his conversation is in these files.

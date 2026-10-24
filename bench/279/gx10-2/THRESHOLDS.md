# Task 279 step 3 — accuracy thresholds, WRITTEN BEFORE THE RUN

Written 2026-10-24T22:14:39Z by gx10-2, **before any Granite WER number
existed**. The brief asks for this in those words, and the reason is the one
this night keeps re-learning: a pass condition chosen after the numbers are
in is a description of the numbers, not a test of them.

One Granite transcript existed when this was written — clip `n01` from the
step 1 smoke call, which returned `sortformer tagged two speakers in that
turn.` against the reference `Sortformer tagged two speakers in that turn.`
That single transcript is disclosed here rather than hidden, because it is
the one piece of outcome knowledge that could have biased the thresholds
below, and in particular it is why threshold **K2** names Sortformer as
already-known rather than counting it as a prediction.

## The baseline these are set against

Results 103 B.1, same ten clips, same references, numbers normalised:

| shape | n | streaming (nemotron q8_0) | second pass (parakeet) |
|---|---|---|---|
| names | 6 | 0.130 | 0.113 |
| homophones | 2 | 0.000 | 0.000 |
| cut | 2 | 0.000 | 0.000 |
| **overall** | 10 | **0.0779** | **0.0679** |

The parakeet column is re-measured in THIS run rather than quoted, because a
year-old number from a different client is not a control. The quoted column
is the cross-check: if my re-measured parakeet WER does not land on 0.0679,
something about my harness differs from 103's and the Granite number inherits
that difference. **That cross-check is itself a threshold (C1).**

## Thresholds

**C1 — the control reproduces.** Re-measured parakeet overall WER on these
ten clips must equal 0.0679 to within ±0.01 absolute. If it does not, no
Granite/parakeet comparison is quoted from this run until the difference is
explained; the harness is then the finding, not the model.

**W1 — not worse overall.** Granite overall WER ≤ parakeet overall WER as
re-measured in the same run (C1's number, not 103's). A stand-in that is
worse than the incumbent on the incumbent's own set does not advance.

**W2 — materially better, to be worth a swap.** Granite overall WER ≤
0.0340, i.e. at most half the re-measured parakeet WER. W1 is the floor for
"keep looking"; W2 is the bar for "this is the recommendation". Set at half
because the incumbent's entire measured benefit on this set is ONE word
(`coxa`), so a replacement that merely ties has bought nothing for a second
resident model in unified memory.

**W3 — no regression on the shapes parakeet already gets perfect.** Granite
WER on the `homophones` and `cut` shapes must be 0.000, as both models' are
today. A model that fixes house words by damaging ordinary speech is worse
for this robot, and the overall figure would partly hide it at n=10.

**K1 — the four known misrecognitions, one by one.** Results 103 B.4's table
is the list, and it is the STREAMING recogniser's error set; parakeet fixes
exactly one of the four (`coxa`):

| reference | streaming returns | parakeet today |
|---|---|---|
| Sortformer | `Sort former` | not fixed |
| Nemotron | `Nematron` | not fixed |
| coxa | `cocca` | **fixed** |
| tripod gait | `tripod gate` | not fixed |

Granite must fix **at least 2 of 4** to clear K1. Two, not one, because one
is a tie with the incumbent and this arm exists to separate them.

**K2 — Sortformer is not evidence for K1's prediction.** It is already known
to pass from the step 1 smoke call, so K1 is really a bet on the remaining
three, of which at least one must come right. Stated separately so that a
reader cannot be shown "2 of 4" as though both were discovered here.

**R1 — reproducibility.** Every accuracy arm runs **twice**, as whole runs,
and both runs' per-clip transcripts must be identical before any WER is
quoted. A differing pair is reported as non-determinism and the thresholds
above are not applied to either run.

## Scoring

`wer()` and `toks()` are imported from `bench/103/gx10-2/b4_run.py` —
the same scorer that produced the baseline column, not a re-implementation.
`toks` lowercases, strips everything but `[a-z0-9']`, and splits.

**Number normalisation is ADDED here and was not in `toks`.** Results 103's
table says in as many words that it normalises numbers before scoring, and
records why: `c01`'s reference is `seventeen` and parakeet returns `17`,
which is inverse text normalisation and not a recognition error — "counting
it as one would have argued against the better model". `toks` alone keeps
digits and would therefore score that pair as an error, so the published
0.0679 cannot have come from `toks` alone. A spelled-number-to-digit map is
applied to BOTH reference and hypothesis before scoring, and C1 is what
tells us whether that reconstruction matches what 103 actually did.

## Deadline (step 4)

`second_pass.DEADLINE_MS = 250.0` at
`brain/src/brain/gateway_voice/second_pass.py:46`. It is imported, never
re-typed, and if Granite's p95 exceeds it that is NAMED with the number.
Nothing in task 279 changes it.

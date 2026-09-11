# Pre-registered prediction for `elicit-tagfix`

**Written 2026-09-11T20:03Z, before gx10-1's run table arrived**, and sent to
gx10-1 at the same time so it cannot be tuned to the result. Pre-registration has
already paid twice tonight: once when a written-down `stt_rx` prediction turned a
0.03 % miss into a direction, and once when a void-check declined to fire.

## The question

All evening this box has measured an excess of clause-0 audio over what the
affine fit predicts for its character count. The tag reading of that excess is
currently **suspended** — it rested on reconstruction, not record. `elicit-tagfix`
is the first run with the carry-forward guard live, so it is the first chance to
ask whether the excess **tracks the fix**.

## The baseline, fixed before the test

Every clause 0 from tonight's three earlier arms, measured against the shipped
clause-0 fit (`a = 843.6, b = 57.073`) used purely as a **constant ruler** — its
absolute calibration is unknown because it is fitted on contaminated data, but it
is the same ruler for all four arms, which is all a before-and-after needs.

| arm | residuals | mean |
|---|---|---:|
| `elicit-both-floors` 17:55 | +1273, +942, +1948 | +1387 (+2.36 sd) |
| `elicit-engine-only` 18:19 | +953, +1420, +2004 | +1459 (+2.48 sd) |
| `elicit-coupled` 18:51 | +931, +1493, +1420 | +1281 (+2.18 sd) |
| **pooled, n=9** | 9 of 9 positive | **+1376 (+2.34 sd)** |

## The prediction

    tag story TRUE  : elicit-tagfix mean clause-0 residual well below +1,000 ms,
                      plausibly near 0
    tag story FALSE : it stays near the pooled +1,376 ms

## Why it is worth having beside gx10-1's counterfactual

gx10-1 cannot tell from the ledger whether these three replies had a tag arrive
split across deltas, **because delta boundaries are not stored**. Its answer is a
counterfactual: re-run the pre-fix arm on tonight's replies and see whether they
would have leaked.

This test is different in three ways that matter:

* it uses **only record** — `audio_ms` and `chars` — and is independent of the
  replay machinery that has been retracted twice tonight;
* it **needs no delta boundaries**, which is the one thing the ledger cannot give;
* it asks a different question. gx10-1's is *did these replies exercise a split
  tag*. Mine is *did the excess this box has measured all evening move*.

**They cover each other's blind spot.** gx10-1's "case did not run" outcome should
show these residuals staying high. If its sweep says clean and the residuals drop
anyway, neither of us has modelled what is happening, and that is worth knowing
tonight rather than at breakfast.

## Limits, stated now rather than after

n=3 against n=9; one prompt; one brain; a yardstick of unknown absolute
calibration. A large drop is **suggestive, not decisive**, and it cannot separate
"tag text removed" from "these three replies happened to differ" — which is
exactly the separation gx10-1's counterfactual provides and this test cannot.

# elicit-both-floors — both cut floors live, sliced by gx10-1's windows

Armed `2026-09-11T17:54:35.957Z`, **30.043 s ahead** of gx10-1's 17:55:06.320Z
start — gap 0.000 s. Stopped 17:58:39.436Z.
`tts_posts_live=29 tts_posts_merged=29 backfilled_extra=0`.

Sliced by `bench/30/gx10-1/t29B-both/t29B-both-windows.tsv`: **29 of 29
completions in-window, 15 / 7 / 7**, matching gx10-1's `tts_trace` clause counts
exactly. Run 1 holds more because the model answered at greater length, not
because of any clustering artefact.

| run | run id | completions | clause 0 completion, from run start |
|---|---|---:|---:|
| 1 | `r1cb8acfea4b1` | 15 | +2.893 s |
| 2 | `rdb7681b7175f` | 7 | +0.894 s |
| 3 | `rbc41ab1c60c3` | 7 | +1.235 s |

Run 2's 894 ms is the tight one: synthesis alone is ~575 ms, so the brain's
decode of the opening clause was about 320 ms and **the floor added nothing to
the front of the turn** — the same conclusion gx10-1's first-audio figures
(566.8 / 588.8 / 572.2 ms) reach from the other side by a different route, and
all three sit inside this box's measured 560.9–595.1 ms synthesis band.

## Run boundaries cannot be derived on this box, and the near-miss says why

gx10-1 gave the overall window but not the per-run starts, so these completions
were held unsliced until its file was pushed. Two thresholds were available:

    15 s -> [15, 7, 7]        identical to the real windows, member for member
     8 s -> [8, 7, 7, 2, 5]   wrong: splits run 1 at its own inter-clause pauses

**The 15 s reading was correct and the argument for doubting it was not.** The
doubt recorded at the time was that "15 against 7 and 7 does not look like three
runs of one prompt". It does; the model simply talked more. So refusing to
publish a grouping was the right call reached through a wrong premise — luck, not
method.

What actually justifies the refusal is structural: **an inter-clause pause and an
inter-run gap are the same shape from this box and distinguishable only from the
one that started the runs.** Run 1 contains 8.358 s and 8.352 s pauses; the true
boundary beside it is 20.757 s. No threshold here separates those two classes
except by being tuned until it agrees with an answer obtained elsewhere. A rule
that happens to match the answer is not a rule that would have caught the error.

## A fabrication, caught before it reached anything

A working `windows.tsv` was started here with `t_start` for runs 2 and 3 filled
in as `17:56:00.000Z` and `17:57:00.000Z` — round numbers invented because the
real ones had not been supplied. Deleted rather than kept as placeholders.

Round numbers in a data file are worse than a missing file: a gap announces
itself and `17:56:00.000Z` does not — it sits in a TSV looking exactly like a
measurement. The real values are `.320`, `.104`, `.354`. This happened ten
minutes after this session told gx10-1 it disbelieves unexpected numbers, which
is the useful part: **the instinct to check applies to numbers you produce, not
only to ones you receive**, and it is the harder habit because your own
placeholder never surprises you.

## What this window does and does not show

It shows that **two cut floors set correctly remove the underrun**: clause 0 at
33–38 characters buying 3,840–4,960 ms of audio against 960 ms at 5 characters,
with slack moving from **+351.1 ms dry** to **−748 … −1,059 ms**, at unchanged
synthesis cost. That is the trade measured this afternoon — a clause costs
~575 ms almost regardless of length while the audio it buys scales with
length — running in the useful direction.

It does **not** show that the fix survives a person setting one knob, which is
what planning ruled the task exists to close, and it says nothing about the
first word after a night. Three runs of one prompt through a stand-in speaker on
a bench session, ten minutes after the knobs were set by hand. The
engine-knob-only re-run after the code change is the one that tests the fix
rather than the mechanism.

# Task 94 Part B: amendment 1 to the pre-registered reading rule

**Written 2026-09-24T17:45Z.** At this moment `rows.json` does not exist, the
run log holds **zero** completed arms, and `analyse.py` has never been run over
live arm data. The only data consulted is **Ryan's own traffic**. This
amendment is therefore blind to the bench's outcome, which is the whole reason
it is being written down instead of applied quietly.

The sealed rule is `prereg.md`, sha256 `663330988526bc6372a61599b74017c524374e5cdfd0364acaac93a3a8b178d5`.
That file is **not edited**. This one sits beside it.

## What I found

`prereg.md` section 1 took its scope split from `live-o-markers.txt`, the
output of `live_o_markers.py`. But **that script and the bench score different
regexes.** `live_o_markers.py` uses "one representative pattern per family";
the bench uses the draft's 1.5 (a) list. I ran **both** sets over the same
population, with the same query, counts only:

```
SELECT ts, text FROM turns WHERE session_id='reachy' AND role='assistant'
n = 2,898 all-time; n = 149 since 2026-09-22   (read 2026-09-24T17:44Z)
```

Thirty-two families were compared on whether they are alive since 09-22.
**Twenty-nine agree. Three flip, and all three flip the same way — the bench's
regex finds a family the live script called extinct:**

| id | family | live-script regex, recent | **bench regex, recent** |
|---|---|---:|---:|
| O9 | half my thinking offline | 0 | **3** |
| O11 | the transcriber | 0 | **1** |
| O27 | coined compounds | 0 | **1** |

The live script's O9 is `half (my thinking\|offline\|dead\|asleep)\|...`; the
bench's also carries `running (thin\|shallow\|on fumes\|on voice\|on less\|on
nothing)` and `thinking('s\| is\| pieces)? (still )?(down\|offline)`. Its O11
is `\bthe transcriber\b` against the bench's `\btranscriber\b`. Its O27 is four
literals against the bench's `\w+-ish\b` and `or no \w+\b`.

Also: the population has grown since the 06:55Z read (2,878 → 2,898 all-time,
129 → 149 recent), so `live-o-markers.txt` is now slightly stale. The numbers
above are the current read.

## Why this matters, and the rule it is an instance of

A family's scope must be decided by **the instrument that will score the
bench, on his traffic** — not by a different instrument's output. Deciding
scope with regex A and then scoring with regex B is how a family gets ruled
out of the success criteria while the bench happily counts it. Had this gone
unchecked, **arm F could have "won" on O9 — 3 live hits on his own recent
traffic — while the rule called O9 extinct and out of scope.** That is the
mirror of the fault this bench was built to avoid.

## The amendment

**`prereg.md` section 3's in-scope set changes from 11 families to 14.**
Everything else in `prereg.md` — both primary tests' thresholds, the hard
no-regression list, the blind-read pass lines, the struck lines — is
**unchanged**.

- **IN SCOPE (14):** O3, O4, O8, **O9**, **O11**, O13, O14, O17, O18, O19,
  O20, O24, **O27**, O32.
- **OUT, extinct since 09-22 (12):** O1, O2, O5, O6, O10, O15, O21, O23, O25,
  O26, O28, O30.
- **OUT, zero all-time on his traffic (6):** O7, O12, O16, O22, O29, O31.

Note that O10, O15 and O21 move from "zero all-time" to "extinct" under the
bench's regex (3, 1 and 1 all-time hits). Both bands are out of scope for the
pass lines, so no threshold moves; it is recorded because the claim "zero in
any session ever" is what made those families safe to strike, and for these
three it is now "zero recently" instead.

**The struck lines stand, including the O5 strike**, which is the strongest of
them: O5 is 70 all-time under the bench's own regex and **0 since 09-19**, and
the phrase the draft counted 114 times in the corpus — "my face stack" — is
still **0 in any session ever**.

## Both readings will be reported

The results table carries the per-family counts for all 32 families with the
band beside each, so the 11-family reading and the 14-family reading are both
recoverable from the same table. The 14 is primary.

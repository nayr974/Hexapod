# `clause_rows_all_history.tsv` — every clause row the ledger holds

Exported 2026-09-11T19:38Z from `~/.local/share/hexapod/hexapod.db` (opened
read-only) for gx10-2's tiny-clause sizing. **Record only: no text, no
reconstruction, no derived classification.**

    run_id  clause_index  chars  audio_ms  ts

* **2,374 clause rows** from **446** `tts_trace` rows.
* `chars` is verbatim from the row. **The ledger stores no clause text** — see
  results 29, *What the row cannot say*.
* `audio_ms` is derived, `bytes / (2 × sample_rate) × 1000`, the same derivation
  results 29 fits on. `sample_rate` was present on all 446 rows; none defaulted.
* `ts` is the **row's** timestamp (one per speak task), not per clause.

## The sample frame, which is the part to read before using it

**The span is 2026-09-07T10:18:27Z to 2026-09-11T19:16:38Z, and that is not the
system's history.** The ledger itself begins **2026-09-06T07:14:44Z** and
`decode_pacing` begins 09-06T10:02Z. The first ~27 hours of turns produced no
clause rows at all: the gap is missing **instrumentation**, not missing activity.

**Coverage is wildly uneven and is not a random sample of turns:**

| day | `decode_pacing` | `tts_trace` | ratio |
|---|---:|---:|---:|
| 2026-09-06 | 271 | 0 | 0.0 % |
| 2026-09-07 | 854 | 239 | 28.0 % |
| 2026-09-08 | 12 | 10 | 83.3 % |
| 2026-09-10 | 18 | 30 | 166.7 % |
| 2026-09-11 | 162 | 167 | 103.1 % |

The ratio exceeds 100 % on two days, so the two events are **not** 1:1 per turn
and the column is not a coverage percentage — it is a caution. What it does
establish is that **09-07 traced roughly a quarter of its turns while later days
traced most of theirs**, and tracing is conditional (`BRAIN_TTS_TRACE=1`), so the
traced set is concentrated in measurement arms rather than in ordinary use.

**Consequence for any rate computed from this file:** a per-day tiny-clause
percentage describes *the turns that happened to be traced that day*. The 09-07
figure in particular (12.37 %, the one that makes the behaviour look like it
predates the floor work) rests on 239 of 854 turns selected by whether an arm was
running. It supports "this is not new" — the behaviour is present on the first
day instrumentation existed — but it does **not** support a stable population
rate, and it cannot speak to 09-06 at all.

A frame chosen after seeing the result is the failure this file is trying not to
repeat.

# task 28 Part G replay -- `elicit-min20`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `reachy`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T06:32:11.891Z
- windows for gx10-2 to slice to: `elicit-min20-windows.json`, `elicit-min20-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `ra84dd3b91956` | 7 | 5 | 590.7 | 1 | 1456.4 | 1 | 1456.4 | 1593.7 | 2.33 |
| 2 | 2 | `r654129004fd7` | 7 | 6 | 590.5 | 1 | 402.9 | 1 | 402.9 | 569.7 | 2.41 |
| 3 | 3 | `r131021ece3f0` | 7 | 5 | 568.3 | 1 | 411.5 | 1 | 411.5 | 549.3 | 2.29 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 590.5 | 568.3 | 590.7 |
| largest dry gap ms | 3 | 411.5 | 402.9 | 1456.4 |
| max Tier A wait ms | 3 | 569.7 | 549.3 | 1593.7 |
| max brain-send lag ms | 3 | 2.33 | 2.29 | 2.41 |

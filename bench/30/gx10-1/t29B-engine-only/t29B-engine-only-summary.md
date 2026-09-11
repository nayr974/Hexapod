# task 28 Part G replay -- `t29B-engine-only`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T18:22:32.442Z
- windows for gx10-2 to slice to: `t29B-engine-only-windows.json`, `t29B-engine-only-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r29ae8a0e0a45` | 33 | 8 | 577.1 | 0 | - | None | 0 | 0.1 | 2.31 |
| 2 | 2 | `r9823dacd9764` | 15 | 13 | 584.7 | 0 | - | None | 0 | 0.1 | 2.34 |
| 3 | 3 | `r41a92effbd46` | 30 | 15 | 565.7 | 0 | - | None | 0 | 0.1 | 2.54 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 577.1 | 565.7 | 584.7 |
| largest dry gap ms | 3 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 3 | 0.1 | 0.1 | 0.1 |
| max brain-send lag ms | 3 | 2.34 | 2.31 | 2.54 |

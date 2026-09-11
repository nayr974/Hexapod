# task 28 Part G replay -- `min20`

- utterance: `I don't think this is in your long.`
- session: `reachy`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T06:28:43.731Z
- windows for gx10-2 to slice to: `min20-windows.json`, `min20-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r1ab27921f61d` | 24 | 7 | 575.8 | 0 | - | None | 0 | 0.1 | 2.12 |
| 2 | 2 | `r6bcb75a80878` | 47 | 1 | 569.7 | 0 | - | None | 0 | 0.0 | 2.01 |
| 3 | 3 | `r7ba387face04` | 47 | 1 | 579.8 | 0 | - | None | 0 | 0.0 | 2.13 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 575.8 | 569.7 | 579.8 |
| largest dry gap ms | 3 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 3 | 0.0 | 0.0 | 0.1 |
| max brain-send lag ms | 3 | 2.12 | 2.01 | 2.13 |

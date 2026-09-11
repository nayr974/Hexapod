# task 28 Part G replay -- `partc-overlap`

- utterance: `I don't think this is in your long.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 2 of 2 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 2 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T22:16:56.900Z
- windows for gx10-2 to slice to: `partc-overlap-windows.json`, `partc-overlap-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `rd39cef4e9dd9` | 39 | 2 | 590.3 | 0 | - | None | 0 | 0.1 | 1.22 |
| 2 | 2 | `rc7860aa15775` | 31 | 15 | 569.7 | 0 | - | None | 0 | 0.1 | 2.74 |

## across runs

p50/min/max below are computed over the 2 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 2 | 569.7 | 569.7 | 590.3 |
| largest dry gap ms | 2 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 2 | 0.1 | 0.1 | 0.1 |
| max brain-send lag ms | 2 | 1.22 | 1.22 | 2.74 |

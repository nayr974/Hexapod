# task 28 Part G replay -- `baseline`

- utterance: `I don't think this is in your long.`
- session: `reachy`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T06:09:23.352Z
- windows for gx10-2 to slice to: `baseline-windows.json`, `baseline-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `rea044b2a6109` | 28 | 9 | 585.4 | 0 | - | None | 0 | 0.1 | 2.29 |
| 2 | 2 | `rf557ec7c7750` | 28 | 9 | 566.4 | 0 | - | None | 0 | 0.6 | 2.01 |
| 3 | 3 | `rdb7d3d06f2f6` | 31 | 7 | 591.3 | 0 | - | None | 0 | 0.1 | 2.35 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 585.4 | 566.4 | 591.3 |
| largest dry gap ms | 3 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 3 | 0.1 | 0.1 | 0.6 |
| max brain-send lag ms | 3 | 2.29 | 2.01 | 2.35 |

# task 28 Part G replay -- `flushknob-off`

- utterance: `I don't think this is in your long.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 2 of 2 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 2 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T22:30:55.017Z
- windows for gx10-2 to slice to: `flushknob-off-windows.json`, `flushknob-off-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r17bf76f9f6b1` | 59 | 8 | 565.2 | 0 | - | None | 0 | 0.1 | 2.34 |
| 2 | 2 | `r9055dc7e6cb4` | 44 | 7 | 569.4 | 0 | - | None | 0 | 0.1 | 2.43 |

## across runs

p50/min/max below are computed over the 2 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 2 | 565.2 | 565.2 | 569.4 |
| largest dry gap ms | 2 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 2 | 0.1 | 0.1 | 0.1 |
| max brain-send lag ms | 2 | 2.34 | 2.34 | 2.43 |

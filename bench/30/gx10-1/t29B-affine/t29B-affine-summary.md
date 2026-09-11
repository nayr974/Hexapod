# task 28 Part G replay -- `t29B-affine`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T18:54:29.639Z
- windows for gx10-2 to slice to: `t29B-affine-windows.json`, `t29B-affine-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r8c74dd10464e` | 39 | 12 | 571.3 | 0 | - | None | 0 | 0.1 | 2.54 |
| 2 | 2 | `r0a69ee7a339b` | 67 | 10 | 583.2 | 0 | - | None | 0 | 0.1 | 2.41 |
| 3 | 3 | `rc6c907da4b13` | 15 | 11 | 568.1 | 0 | - | None | 0 | 0.3 | 2.32 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 571.3 | 568.1 | 583.2 |
| largest dry gap ms | 3 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 3 | 0.1 | 0.1 | 0.3 |
| max brain-send lag ms | 3 | 2.41 | 2.32 | 2.54 |

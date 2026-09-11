# task 28 Part G replay -- `t29B-both`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T17:57:41.305Z
- windows for gx10-2 to slice to: `t29B-both-windows.json`, `t29B-both-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r1cb8acfea4b1` | 33 | 15 | 566.8 | 0 | - | None | 0 | 0.1 | 2.23 |
| 2 | 2 | `rdb7681b7175f` | 36 | 7 | 588.8 | 0 | - | None | 0 | 0.7 | 2.35 |
| 3 | 3 | `rbc41ab1c60c3` | 38 | 7 | 572.2 | 0 | - | None | 0 | 0.1 | 2.27 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 572.2 | 566.8 | 588.8 |
| largest dry gap ms | 3 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 3 | 0.1 | 0.1 | 0.7 |
| max brain-send lag ms | 3 | 2.27 | 2.23 | 2.35 |

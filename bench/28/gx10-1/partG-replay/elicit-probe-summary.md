# task 28 Part G replay -- `elicit-probe`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `reachy`  (the Pi is the speaker)
- **clean runs: 1 of 1 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 1 of at most 1; require-clean OFF
- arm complete: **yes**
- generated 2026-09-11T06:21:27.163Z
- windows for gx10-2 to slice to: `elicit-probe-windows.json`, `elicit-probe-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `rd69ce8d62e65` | 7 | 9 | 567.6 | 0 | - | None | 0 | 0.1 | 2.33 |

## across runs

p50/min/max below are computed over the 1 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 1 | 567.6 | 567.6 | 567.6 |
| largest dry gap ms | 1 | 0.0 | 0.0 | 0.0 |
| max Tier A wait ms | 1 | 0.1 | 0.1 | 0.1 |
| max brain-send lag ms | 1 | 2.33 | 2.33 | 2.33 |

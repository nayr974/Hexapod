# task 28 Part G replay -- `elicit-floor0`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `reachy`  (the Pi is the speaker)
- **clean runs: 3 of 3 wanted**
- **discarded runs: 0**  (contaminated, or no trace row)
- attempts made: 3 of at most 8; require-clean ON
- arm complete: **yes**
- generated 2026-09-11T06:25:00.162Z
- windows for gx10-2 to slice to: `elicit-floor0-windows.json`, `elicit-floor0-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

None: every attempt was clean.

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 1 | `r4ca309d89e92` | 5 | 8 | 595.2 | 1 | 519.4 | 2 | 519.4 | 498.8 | 2.25 |
| 2 | 2 | `r4f6f22815a34` | 5 | 8 | 572.0 | 1 | 500.1 | 2 | 500.1 | 495.4 | 2.16 |
| 3 | 3 | `r6a9d527c39b7` | 5 | 6 | 562.8 | 1 | 1548.7 | 2 | 1548.7 | 1540.2 | 2.27 |

## across runs

p50/min/max below are computed over the 3 CLEAN run(s) ONLY; the 0 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 3 | 572.0 | 562.8 | 595.2 |
| largest dry gap ms | 3 | 519.4 | 500.1 | 1548.7 |
| max Tier A wait ms | 3 | 498.8 | 495.4 | 1540.2 |
| max brain-send lag ms | 3 | 2.25 | 2.16 | 2.27 |

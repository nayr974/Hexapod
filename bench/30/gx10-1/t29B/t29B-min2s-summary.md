# task 28 Part G replay -- `t29B-min2s`

- utterance: `Start your reply with just my name and a full stop, then tell me what you have been working on tonight.`
- session: `bench19-speak`  (the Pi is the speaker)
- **clean runs: 0 of 3 wanted**
- **discarded runs: 8**  (contaminated, or no trace row)
- attempts made: 8 of at most 8; require-clean ON
- arm complete: **NO**
- generated 2026-09-11T17:28:30.019Z
- windows for gx10-2 to slice to: `t29B-min2s-windows.json`, `t29B-min2s-windows.tsv` (one row per attempt, discards included so they can be excluded)

## discards -- what contaminated each

- attempt 1 (`r40fdb32ca400`), window 2026-09-11T17:21:45.899Z .. 2026-09-11T17:22:28.809Z: no tts_trace row for r40fdb32ca400 within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 2 (`r5e9ea2a3ead4`), window 2026-09-11T17:22:43.861Z .. 2026-09-11T17:23:21.200Z: no tts_trace row for r5e9ea2a3ead4 within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 3 (`rd401309b573f`), window 2026-09-11T17:23:36.250Z .. 2026-09-11T17:24:12.056Z: no tts_trace row for rd401309b573f within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 4 (`ra4e52946c361`), window 2026-09-11T17:24:27.089Z .. 2026-09-11T17:25:01.996Z: no tts_trace row for ra4e52946c361 within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 5 (`rf0f1fe7c0799`), window 2026-09-11T17:25:17.028Z .. 2026-09-11T17:25:55.039Z: no tts_trace row for rf0f1fe7c0799 within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 6 (`r3ee551e52f8e`), window 2026-09-11T17:26:10.071Z .. 2026-09-11T17:26:47.970Z: no tts_trace row for r3ee551e52f8e within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 7 (`ra7916b9e2036`), window 2026-09-11T17:27:03.001Z .. 2026-09-11T17:27:37.694Z: no tts_trace row for ra7916b9e2036 within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)
- attempt 8 (`re73fdcc6c7bb`), window 2026-09-11T17:27:52.725Z .. 2026-09-11T17:28:29.971Z: no tts_trace row for re73fdcc6c7bb within 30 s; the reply may be longer than the bound (the row is written when the last chunk is sent) -- re-run with a larger --row-wait, or query the ledger by this run id
    - (no contaminating run id; see `why` above)

## the clean runs

| run | attempt | run id | clause 0 chars | clauses | first audio ms | dry gaps | largest dry gap ms | before clause | total dry ms | max Tier A wait ms | max send lag ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|

## across runs

p50/min/max below are computed over the 0 CLEAN run(s) ONLY; the 8 discarded run(s) are recorded in full but excluded.

| measure | n | p50 | min | max |
|---|---:|---:|---:|---:|
| first audio (clause 0 first byte) ms | 0 | - | - | - |
| largest dry gap ms | 0 | - | - | - |
| max Tier A wait ms | 0 | - | - | - |
| max brain-send lag ms | 0 | - | - | - |

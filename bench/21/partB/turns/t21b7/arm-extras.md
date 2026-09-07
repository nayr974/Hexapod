# `t21b7` -- the extras D.9's table needs

Window `2026-09-07T16:00:51.949Z` .. `2026-09-07T16:08:53.204Z`; generated 2026-09-07T16:08:55+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 3.584 s | same |
| eos -> first audio p90 | 11.349 s | same |
| eos -> first audio p95 | 11.349 s | same |
| eos -> first audio min / max | 1.928 / 11.349 s | same (n=9) |
| first clause -> first audio p50 | 610.1 ms | driven `turn_marks.chain` (n=13) |
| first clause -> first audio p90 | 3918.2 ms | same |
| first clause -> first audio max | 4091.5 ms | same |
| attach -> first audio p50 | 1727.5 ms | same |
| underruns, total | 7 | `measure.md` Pi playback |
| chunks, total | 13055 | same |
| **underruns per 100 chunks** | 0.05 | same |
| behind_ms, total | 173370 | same |
| GPU power p50 / p90 / max | 31.81 / 34.68 / 83.94 W | `gpu.csv` (n=487) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 1.0 | `vllm-metrics.csv` (n=474) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 38 |
| `counters.absent` | 38 |
| `counters.held` | 0 |
| `counters.deduped` | 0 |
| `counters.appraised` | 0 |
| `counters.contract_failures` | 0 |
| `counters.unreachable` | 0 |
| `counters.acts` | 0 |
| `counters.proposals_made` | 0 |
| `counters.proposals_delivered` | 0 |
| `counters.proposals_consumed` | 0 |
| `hold.enabled` | True |
| `hold.active` | False |
| `hold.holds` | 9 |
| `hold.releases` | 9 |
| `hold.expiries` | 0 |
| `hold.held_count` | 78 |
| `hold.total_hold_s` | 375.128 |
| `hold.last_hold_s` | 49.179 |
| `hold.held_by` | `{"mind_appraise": 38, "mind_residents:intents": 38, "mind_predict": 2}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 6 / 6 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 12 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 968.5 / 1550.1 / 1764.9 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 6 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 6 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 7902.0 / 10979.0 / 10979.0 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

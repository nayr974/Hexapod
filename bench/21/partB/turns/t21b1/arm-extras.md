# `t21b1` -- the extras D.9's table needs

Window `2026-09-07T14:47:47.661Z` .. `2026-09-07T14:58:15.767Z`; generated 2026-09-07T14:58:17+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 3.740 s | same |
| eos -> first audio p90 | 9.551 s | same |
| eos -> first audio p95 | 9.551 s | same |
| eos -> first audio min / max | 2.126 / 9.551 s | same (n=9) |
| first clause -> first audio p50 | 596.5 ms | driven `turn_marks.chain` (n=12) |
| first clause -> first audio p90 | 3541.8 ms | same |
| first clause -> first audio max | 5251.4 ms | same |
| attach -> first audio p50 | 1617.9 ms | same |
| underruns, total | 14 | `measure.md` Pi playback |
| chunks, total | 22119 | same |
| **underruns per 100 chunks** | 0.06 | same |
| behind_ms, total | 290929 | same |
| GPU power p50 / p90 / max | 32.37 / 43.76 / 85.70 W | `gpu.csv` (n=634) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 1.0 | `vllm-metrics.csv` (n=617) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 71 |
| `counters.absent` | 71 |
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
| `hold.held_count` | 144 |
| `hold.total_hold_s` | 523.031 |
| `hold.last_hold_s` | 31.036 |
| `hold.held_by` | `{"mind_appraise": 53, "mind_residents:intents": 53, "mind.preoccupation": 37, "mind_predict": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 4 / 4 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 985.7 / 1564.0 / 2000.8 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 4 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 4 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 5916.0 / 13188.9 / 13188.9 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

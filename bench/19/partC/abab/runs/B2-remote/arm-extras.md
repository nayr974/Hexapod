# `B2-remote` -- the extras D.9's table needs

Window `2026-09-07T13:28:27.946Z` .. `2026-09-07T13:36:03.571Z`; generated 2026-09-07T14:09:49+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 2.771 s | same |
| eos -> first audio p90 | 17.935 s | same |
| eos -> first audio p95 | 17.935 s | same |
| eos -> first audio min / max | 2.002 / 17.935 s | same (n=10) |
| first clause -> first audio p50 | 596.0 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 619.1 ms | same |
| first clause -> first audio max | 3893.4 ms | same |
| attach -> first audio p50 | 1438.3 ms | same |
| underruns, total | 4 | `measure.md` Pi playback |
| chunks, total | 18305 | same |
| **underruns per 100 chunks** | 0.02 | same |
| behind_ms, total | 250509 | same |
| GPU power p50 / p90 / max | 11.83 / 36.38 / 82.80 W | `gpu.csv` (n=461) |
| GPU util p50 / p90 | 0 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=450) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 15 |
| `counters.absent` | 15 |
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
| `hold.holds` | 10 |
| `hold.releases` | 10 |
| `hold.expiries` | 0 |
| `hold.held_count` | 65 |
| `hold.total_hold_s` | 317.571 |
| `hold.last_hold_s` | 35.311 |
| `hold.held_by` | `{"mind_appraise": 32, "mind_residents:intents": 32, "mind_predict": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 3 / 2 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 989.9 / 1601.3 / 1954.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 3 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 2 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 13376.8 / 15961.0 / 15961.0 |
| wall ms p50, under TTS | 15961.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

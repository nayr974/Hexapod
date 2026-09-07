# `A2-local` -- the extras D.9's table needs

Window `2026-09-07T12:44:53.538Z` .. `2026-09-07T12:52:50.551Z`; generated 2026-09-07T13:26:15+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 4.819 s | same |
| eos -> first audio p90 | 24.518 s | same |
| eos -> first audio p95 | 24.518 s | same |
| eos -> first audio min / max | 1.791 / 24.518 s | same (n=10) |
| first clause -> first audio p50 | 925.8 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 3817.8 ms | same |
| first clause -> first audio max | 12062.1 ms | same |
| attach -> first audio p50 | 1800.8 ms | same |
| underruns, total | 34 | `measure.md` Pi playback |
| chunks, total | 12768 | same |
| **underruns per 100 chunks** | 0.27 | same |
| behind_ms, total | 272029 | same |
| GPU power p50 / p90 / max | 35.03 / 41.44 / 79.14 W | `gpu.csv` (n=483) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=471) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 14 |
| `counters.absent` | 14 |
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
| `hold.held_count` | 71 |
| `hold.total_hold_s` | 347.507 |
| `hold.last_hold_s` | 22.062 |
| `hold.held_by` | `{"mind_appraise": 35, "mind_residents:intents": 35, "mind_predict": 1}` |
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
| wall ms p50 / p90 / max | 1913.6 / 2379.8 / 3699.9 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 3 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 2 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 12500.3 / 22394.2 / 22394.2 |
| wall ms p50, under TTS | 22394.2 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

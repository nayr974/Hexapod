# `appraiser-yield-recheck` -- the extras D.9's table needs

Window `2026-09-07T00:18:24.735Z` .. `2026-09-07T00:21:42.039Z`; generated 2026-09-07T00:21:48+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 6.484 s | same |
| eos -> first audio p90 | 10.283 s | same |
| eos -> first audio p95 | 10.283 s | same |
| eos -> first audio min / max | 3.625 / 10.283 s | same (n=8) |
| first clause -> first audio p50 | 3751.2 ms | driven `turn_marks.chain` (n=12) |
| first clause -> first audio p90 | 6232.6 ms | same |
| first clause -> first audio max | 6404.9 ms | same |
| attach -> first audio p50 | 4526.8 ms | same |
| underruns, total | 12 | `measure.md` Pi playback |
| chunks, total | 742 | same |
| **underruns per 100 chunks** | 1.62 | same |
| behind_ms, total | 12799 | same |
| GPU power p50 / p90 / max | 35.90 / 57.26 / 75.56 W | `gpu.csv` (n=203) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=198) |
| /metrics waiting max | 1.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 13 |
| `counters.absent` | 0 |
| `counters.held` | 0 |
| `counters.deduped` | 2 |
| `counters.appraised` | 7 |
| `counters.contract_failures` | 0 |
| `counters.unreachable` | 4 |
| `counters.acts` | 0 |
| `counters.proposals_made` | 0 |
| `counters.proposals_delivered` | 0 |
| `counters.proposals_consumed` | 0 |
| `hold.enabled` | True |
| `hold.active` | False |
| `hold.holds` | 24 |
| `hold.releases` | 24 |
| `hold.expiries` | 0 |
| `hold.held_count` | 8 |
| `hold.total_hold_s` | 30.339 |
| `hold.last_hold_s` | 5.386 |
| `hold.held_by` | `{"mind_appraise": 4, "mind_residents:intents": 4}` |
| `source='appraiser'` ledger rows in the window | 11 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

| `appraiser` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 3 |
| with an error | 4 (['DeadlineExceeded']) |
| wall ms p50 / p90 / max | 9030.7 / 10001.3 / 10002.2 |
| wall ms p50, under TTS | 10000.9 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `mind.intent` calls | value |
|---|---|
| calls | 28 |
| **of those with audio going out (under TTS)** | 4 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2389.2 / 4192.3 / 5306.9 |
| wall ms p50, under TTS | 3173.4 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 20167.0 / 20167.0 / 20167.0 |
| wall ms p50, under TTS | 20167.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

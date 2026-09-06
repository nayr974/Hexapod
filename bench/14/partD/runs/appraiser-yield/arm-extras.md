# `appraiser-yield` -- the extras D.9's table needs

Window `2026-09-06T23:26:18.367Z` .. `2026-09-06T23:33:34.510Z`; generated 2026-09-06T23:33:48+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 6.412 s | same |
| eos -> first audio p90 | 10.964 s | same |
| eos -> first audio p95 | 10.964 s | same |
| eos -> first audio min / max | 4.118 / 10.964 s | same (n=9) |
| first clause -> first audio p50 | 3704.5 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 5005.6 ms | same |
| first clause -> first audio max | 6205.6 ms | same |
| attach -> first audio p50 | 4302.7 ms | same |
| underruns, total | 42 | `measure.md` Pi playback |
| chunks, total | 5296 | same |
| **underruns per 100 chunks** | 0.79 | same |
| behind_ms, total | 216365 | same |
| GPU power p50 / p90 / max | 36.54 / 46.56 / 78.16 W | `gpu.csv` (n=442) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=430) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 11 |
| `counters.absent` | 0 |
| `counters.held` | 0 |
| `counters.deduped` | 3 |
| `counters.appraised` | 8 |
| `counters.contract_failures` | 0 |
| `counters.unreachable` | 0 |
| `counters.acts` | 0 |
| `counters.proposals_made` | 0 |
| `counters.proposals_delivered` | 0 |
| `counters.proposals_consumed` | 0 |
| `hold.enabled` | True |
| `hold.active` | False |
| `hold.holds` | 11 |
| `hold.releases` | 11 |
| `hold.expiries` | 0 |
| `hold.held_count` | 66 |
| `hold.total_hold_s` | 313.179 |
| `hold.last_hold_s` | 27.842 |
| `hold.held_by` | `{"mind_appraise": 33, "mind_residents:intents": 33}` |
| `source='appraiser'` ledger rows in the window | 8 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 11 / 11 |

| `appraiser` calls | value |
|---|---|
| calls | 8 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 6407.6 / 7654.6 / 7654.6 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `mind.intent` calls | value |
|---|---|
| calls | 10 |
| **of those with audio going out (under TTS)** | 2 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2403.6 / 5246.4 / 5246.4 |
| wall ms p50, under TTS | 5246.4 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 11 |
| with an error | 11 (['DeadlineExceeded']) |
| wall ms p50 / p90 / max | 30002.0 / 30002.3 / 30002.6 |
| wall ms p50, under TTS | 30002.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

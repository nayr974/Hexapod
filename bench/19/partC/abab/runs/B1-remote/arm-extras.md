# `B1-remote` -- the extras D.9's table needs

Window `2026-09-07T12:00:00.518Z` .. `2026-09-07T12:03:22.009Z`; generated 2026-09-07T12:41:22+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 2.139 s | same |
| eos -> first audio p90 | 3.022 s | same |
| eos -> first audio p95 | 3.022 s | same |
| eos -> first audio min / max | 1.421 / 3.022 s | same (n=10) |
| first clause -> first audio p50 | 606.0 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 676.2 ms | same |
| first clause -> first audio max | 1301.3 ms | same |
| attach -> first audio p50 | 988.9 ms | same |
| underruns, total | 11 | `measure.md` Pi playback |
| chunks, total | 4356 | same |
| **underruns per 100 chunks** | 0.25 | same |
| behind_ms, total | 58614 | same |
| GPU power p50 / p90 / max | 11.19 / 42.02 / 82.58 W | `gpu.csv` (n=207) |
| GPU util p50 / p90 | 0 / 96 % | same |
| /metrics running max | 1.0 | `vllm-metrics.csv` (n=203) |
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
| `hold.holds` | 13 |
| `hold.releases` | 13 |
| `hold.expiries` | 0 |
| `hold.held_count` | 14 |
| `hold.total_hold_s` | 84.623 |
| `hold.last_hold_s` | 1.493 |
| `hold.held_by` | `{"mind_appraise": 7, "mind_residents:intents": 7}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 1 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 980.1 / 1605.4 / 1741.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 1 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 1704.6 / 1704.6 / 1704.6 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

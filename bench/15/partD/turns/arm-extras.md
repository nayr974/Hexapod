# `d3-link-ten-turns-quiet` -- the extras D.9's table needs

Window `2026-09-07T02:12:18.114Z` .. `2026-09-07T02:19:25.751Z`; generated 2026-09-07T02:19:27+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 14.756 s | same |
| eos -> first audio p90 | 22.308 s | same |
| eos -> first audio p95 | 22.308 s | same |
| eos -> first audio min / max | 1.832 / 22.308 s | same (n=6) |
| first clause -> first audio p50 | 1700.4 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 5049.9 ms | same |
| first clause -> first audio max | 8719.6 ms | same |
| attach -> first audio p50 | 3611.8 ms | same |
| underruns, total | 13 | `measure.md` Pi playback |
| chunks, total | 4728 | same |
| **underruns per 100 chunks** | 0.27 | same |
| behind_ms, total | 117555 | same |
| GPU power p50 / p90 / max | 36.62 / 54.81 / 81.35 W | `gpu.csv` (n=433) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=421) |
| /metrics waiting max | 1.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 65 |
| `counters.absent` | 65 |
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
| `hold.holds` | 49 |
| `hold.releases` | 49 |
| `hold.expiries` | 0 |
| `hold.held_count` | 149 |
| `hold.total_hold_s` | 694.224 |
| `hold.last_hold_s` | 15.572 |
| `hold.held_by` | `{"mind_appraise": 76, "mind_residents:intents": 73}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | [('r931d50d2da56', 100), ('re751b97763c1', 100), ('r84e77e38578e', 100), ('r1ea6c04c9251', 100)] |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 10 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2541.4 / 5406.7 / 5406.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 24467.7 / 24467.7 / 24467.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

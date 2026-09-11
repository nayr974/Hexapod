# `task28-e3-aligned` -- the extras D.9's table needs

Window `2026-09-11T04:25:35.427Z` .. `2026-09-11T04:32:10.534Z`; generated 2026-09-11T04:32:13+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 1.597 s | same |
| eos -> first audio p90 | 3.280 s | same |
| eos -> first audio p95 | 3.280 s | same |
| eos -> first audio min / max | 1.257 / 3.280 s | same (n=10) |
| first clause -> first audio p50 | 722.5 ms | driven `turn_marks.chain` (n=13) |
| first clause -> first audio p90 | 2150.9 ms | same |
| first clause -> first audio max | 2798.4 ms | same |
| attach -> first audio p50 | 1187.0 ms | same |
| underruns, total | 8 | `measure.md` Pi playback |
| chunks, total | 12516 | same |
| **underruns per 100 chunks** | 0.06 | same |
| behind_ms, total | 159820 | same |
| GPU power p50 / p90 / max | 34.53 / 46.18 / 81.35 W | `gpu.csv` (n=834) |
| GPU util p50 / p90 | 95 / 96 % | same |
| /metrics running max | - | `vllm-metrics.csv` (n=0) |
| /metrics waiting max | - | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 285 |
| `counters.absent` | 285 |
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
| `hold.holds` | 31 |
| `hold.releases` | 31 |
| `hold.expiries` | 0 |
| `hold.held_count` | 69 |
| `hold.total_hold_s` | 368.153 |
| `hold.last_hold_s` | 35.373 |
| `hold.held_by` | `{"mind_appraise": 34, "mind_residents:intents": 34, "gateway:mind.intent": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 12 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 987.2 / 1891.1 / 2426.8 |
| wall ms p50, under TTS | 2426.8 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 8994.7 / 8994.7 / 8994.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

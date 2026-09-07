# `t21b6` -- the extras D.9's table needs

Window `2026-09-07T15:33:29.621Z` .. `2026-09-07T15:39:48.867Z`; generated 2026-09-07T15:39:50+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 3.401 s | same |
| eos -> first audio p90 | 4.648 s | same |
| eos -> first audio p95 | 4.648 s | same |
| eos -> first audio min / max | 2.107 / 4.648 s | same (n=9) |
| first clause -> first audio p50 | 602.2 ms | driven `turn_marks.chain` (n=13) |
| first clause -> first audio p90 | 1263.9 ms | same |
| first clause -> first audio max | 1434.4 ms | same |
| attach -> first audio p50 | 1518.2 ms | same |
| underruns, total | 10 | `measure.md` Pi playback |
| chunks, total | 11488 | same |
| **underruns per 100 chunks** | 0.09 | same |
| behind_ms, total | 147607 | same |
| GPU power p50 / p90 / max | 13.12 / 37.58 / 82.88 W | `gpu.csv` (n=385) |
| GPU util p50 / p90 | 0 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=375) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 21 |
| `counters.absent` | 21 |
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
| `hold.holds` | 11 |
| `hold.releases` | 11 |
| `hold.expiries` | 0 |
| `hold.held_count` | 58 |
| `hold.total_hold_s` | 273.298 |
| `hold.last_hold_s` | 20.195 |
| `hold.held_by` | `{"mind_appraise": 28, "mind_residents:intents": 28, "gateway:mind.intent": 1, "mind_predict": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 5 / 5 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 13 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 965.9 / 1554.0 / 1942.7 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 5 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 5 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 4325.1 / 10304.1 / 10304.1 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

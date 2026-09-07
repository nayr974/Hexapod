# `d3-link-ten-turns` -- the extras D.9's table needs

Window `2026-09-07T02:02:20.373Z` .. `2026-09-07T02:06:02.661Z`; generated 2026-09-07T02:06:04+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 6.226 s | same |
| eos -> first audio p90 | 6.226 s | same |
| eos -> first audio p95 | 6.226 s | same |
| eos -> first audio min / max | 3.486 / 6.226 s | same (n=2) |
| first clause -> first audio p50 | 4117.1 ms | driven `turn_marks.chain` (n=10) |
| first clause -> first audio p90 | 8604.0 ms | same |
| first clause -> first audio max | 8604.0 ms | same |
| attach -> first audio p50 | 4157.6 ms | same |
| underruns, total | 3 | `measure.md` Pi playback |
| chunks, total | 418 | same |
| **underruns per 100 chunks** | 0.72 | same |
| behind_ms, total | 16697 | same |
| GPU power p50 / p90 / max | 38.33 / 60.83 / 82.89 W | `gpu.csv` (n=228) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=222) |
| /metrics waiting max | 2.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 28 |
| `counters.absent` | 28 |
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
| `hold.holds` | 32 |
| `hold.releases` | 32 |
| `hold.expiries` | 0 |
| `hold.held_count` | 65 |
| `hold.total_hold_s` | 296.335 |
| `hold.last_hold_s` | 0.003 |
| `hold.held_by` | `{"mind_appraise": 33, "mind_residents:intents": 32}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | [('r2549772faea8', 100), ('r4ce77d352b61', 100), ('r866884c88785', 100), ('r4423561d639b', 100), ('ra631978ff4c3', 100)] |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 13 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2333.6 / 4106.0 / 4575.3 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 27649.1 / 27649.1 / 27649.1 |
| wall ms p50, under TTS | 27649.1 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

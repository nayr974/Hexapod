# `partF-ten-turns` -- the extras D.9's table needs

Window `2026-09-07T00:37:41.103Z` .. `2026-09-07T00:42:41.272Z`; generated 2026-09-07T00:42:43+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 4.631 s | same |
| eos -> first audio p90 | 19.717 s | same |
| eos -> first audio p95 | 19.717 s | same |
| eos -> first audio min / max | 3.172 / 19.717 s | same (n=9) |
| first clause -> first audio p50 | 931.1 ms | driven `turn_marks.chain` (n=13) |
| first clause -> first audio p90 | 3725.8 ms | same |
| first clause -> first audio max | 4629.0 ms | same |
| attach -> first audio p50 | 1981.4 ms | same |
| underruns, total | 16 | `measure.md` Pi playback |
| chunks, total | 3234 | same |
| **underruns per 100 chunks** | 0.49 | same |
| behind_ms, total | 74809 | same |
| GPU power p50 / p90 / max | 35.98 / 56.42 / 75.25 W | `gpu.csv` (n=306) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=298) |
| /metrics waiting max | 1.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 18 |
| `counters.absent` | 18 |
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
| `hold.holds` | 12 |
| `hold.releases` | 12 |
| `hold.expiries` | 0 |
| `hold.held_count` | 40 |
| `hold.total_hold_s` | 170.524 |
| `hold.last_hold_s` | 17.429 |
| `hold.held_by` | `{"mind_appraise": 20, "mind_residents:intents": 20}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | [('r22c28518cc4e', 100)] |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 12 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 1500.5 / 4635.0 / 4725.6 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 26217.6 / 26217.6 / 26217.6 |
| wall ms p50, under TTS | 26217.6 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

# `appraiser-off` -- the extras D.9's table needs

Window `2026-09-06T23:09:46.109Z` .. `2026-09-06T23:17:06.638Z`; generated 2026-09-06T23:27:53+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 8.023 s | same |
| eos -> first audio p90 | 11.942 s | same |
| eos -> first audio p95 | 11.942 s | same |
| eos -> first audio min / max | 3.993 / 11.942 s | same (n=9) |
| first clause -> first audio p50 | 3696.7 ms | driven `turn_marks.chain` (n=12) |
| first clause -> first audio p90 | 7532.1 ms | same |
| first clause -> first audio max | 11255.0 ms | same |
| attach -> first audio p50 | 3990.3 ms | same |
| underruns, total | 33 | `measure.md` Pi playback |
| chunks, total | 3794 | same |
| **underruns per 100 chunks** | 0.87 | same |
| behind_ms, total | 154530 | same |
| GPU power p50 / p90 / max | 35.83 / 47.04 / 79.99 W | `gpu.csv` (n=446) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=434) |
| /metrics waiting max | 1.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | False |
| `counters.ticks` | None |
| `counters.absent` | None |
| `counters.held` | None |
| `counters.deduped` | None |
| `counters.appraised` | None |
| `counters.contract_failures` | None |
| `counters.unreachable` | None |
| `counters.acts` | None |
| `counters.proposals_made` | None |
| `counters.proposals_delivered` | None |
| `counters.proposals_consumed` | None |
| `hold.enabled` | None |
| `hold.active` | None |
| `hold.holds` | None |
| `hold.releases` | None |
| `hold.expiries` | None |
| `hold.held_count` | None |
| `hold.total_hold_s` | None |
| `hold.last_hold_s` | None |
| `hold.held_by` | `null` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 12 / 12 |

`appraiser` Tier calls in the window: **0**.

`mind.intent` Tier calls in the window: **0**.

| `history_summary` calls | value |
|---|---|
| calls | 12 |
| **of those with audio going out (under TTS)** | 12 |
| with an error | 12 (['DeadlineExceeded']) |
| wall ms p50 / p90 / max | 30001.4 / 30001.9 / 30002.4 |
| wall ms p50, under TTS | 30001.4 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

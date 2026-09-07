# `appraiser-off-recheck` -- the extras D.9's table needs

Window `2026-09-07T00:14:03.686Z` .. `2026-09-07T00:16:55.729Z`; generated 2026-09-07T00:18:01+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 2.254 s | same |
| eos -> first audio p90 | 14.997 s | same |
| eos -> first audio p95 | 14.997 s | same |
| eos -> first audio min / max | 1.287 / 14.997 s | same (n=10) |
| first clause -> first audio p50 | 1144.9 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 2565.9 ms | same |
| first clause -> first audio max | 3721.1 ms | same |
| attach -> first audio p50 | 1361.1 ms | same |
| underruns, total | 8 | `measure.md` Pi playback |
| chunks, total | 1144 | same |
| **underruns per 100 chunks** | 0.70 | same |
| behind_ms, total | 23248 | same |
| GPU power p50 / p90 / max | 32.85 / 56.82 / 79.50 W | `gpu.csv` (n=178) |
| GPU util p50 / p90 | 56 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=174) |
| /metrics waiting max | 0.0 | same |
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
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

`mind.intent` Tier calls in the window: **0**.

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 19630.0 / 19630.0 / 19630.0 |
| wall ms p50, under TTS | 19630.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

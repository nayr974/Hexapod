# `appraiser-on` -- the extras D.9's table needs

Window `2026-09-06T23:18:26.441Z` .. `2026-09-06T23:25:55.509Z`; generated 2026-09-06T23:27:53+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 9.753 s | same |
| eos -> first audio p90 | 13.563 s | same |
| eos -> first audio p95 | 13.563 s | same |
| eos -> first audio min / max | 5.120 / 13.563 s | same (n=9) |
| first clause -> first audio p50 | 4738.9 ms | driven `turn_marks.chain` (n=13) |
| first clause -> first audio p90 | 8182.1 ms | same |
| first clause -> first audio max | 12571.1 ms | same |
| attach -> first audio p50 | 5666.9 ms | same |
| underruns, total | 33 | `measure.md` Pi playback |
| chunks, total | 5314 | same |
| **underruns per 100 chunks** | 0.62 | same |
| behind_ms, total | 214735 | same |
| GPU power p50 / p90 / max | 36.50 / 44.94 / 80.10 W | `gpu.csv` (n=455) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=442) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 43 |
| `counters.absent` | 0 |
| `counters.held` | 0 |
| `counters.deduped` | 28 |
| `counters.appraised` | 13 |
| `counters.contract_failures` | 0 |
| `counters.unreachable` | 2 |
| `counters.acts` | 0 |
| `counters.proposals_made` | 0 |
| `counters.proposals_delivered` | 0 |
| `counters.proposals_consumed` | 0 |
| `hold.enabled` | False |
| `hold.active` | False |
| `hold.holds` | 0 |
| `hold.releases` | 0 |
| `hold.expiries` | 0 |
| `hold.held_count` | 0 |
| `hold.total_hold_s` | 0.0 |
| `hold.last_hold_s` | None |
| `hold.held_by` | `{}` |
| `source='appraiser'` ledger rows in the window | 15 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 11 / 11 |

| `appraiser` calls | value |
|---|---|
| calls | 15 |
| **of those with audio going out (under TTS)** | 12 |
| with an error | 2 (['DeadlineExceeded']) |
| wall ms p50 / p90 / max | 8471.4 / 10001.1 / 10001.6 |
| wall ms p50, under TTS | 8337.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `mind.intent` calls | value |
|---|---|
| calls | 26 |
| **of those with audio going out (under TTS)** | 12 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2343.5 / 4703.8 / 5710.9 |
| wall ms p50, under TTS | 3530.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 11 |
| with an error | 11 (['DeadlineExceeded']) |
| wall ms p50 / p90 / max | 30002.0 / 30002.7 / 30004.3 |
| wall ms p50, under TTS | 30002.0 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

# `A1-local` -- the extras D.9's table needs

Window `2026-09-07T10:54:16.067Z` .. `2026-09-07T11:00:00.702Z`; generated 2026-09-07T11:35:37+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 3.231 s | same |
| eos -> first audio p90 | 24.785 s | same |
| eos -> first audio p95 | 24.785 s | same |
| eos -> first audio min / max | 1.796 / 24.785 s | same (n=10) |
| first clause -> first audio p50 | 953.2 ms | driven `turn_marks.chain` (n=11) |
| first clause -> first audio p90 | 3740.0 ms | same |
| first clause -> first audio max | 9977.7 ms | same |
| attach -> first audio p50 | 2404.2 ms | same |
| underruns, total | 24 | `measure.md` Pi playback |
| chunks, total | 6166 | same |
| **underruns per 100 chunks** | 0.39 | same |
| behind_ms, total | 123384 | same |
| GPU power p50 / p90 / max | 34.54 / 46.53 / 79.00 W | `gpu.csv` (n=350) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 2.0 | `vllm-metrics.csv` (n=342) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 32 |
| `counters.absent` | 32 |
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
| `hold.holds` | 10 |
| `hold.releases` | 10 |
| `hold.expiries` | 0 |
| `hold.held_count` | 39 |
| `hold.total_hold_s` | 187.523 |
| `hold.last_hold_s` | 22.569 |
| `hold.held_by` | `{"mind_appraise": 19, "mind_residents:intents": 19, "mind_predict": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 1 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 10 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 1850.2 / 3823.5 / 3823.5 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 1 |
| **of those with audio going out (under TTS)** | 1 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 31016.6 / 31016.6 / 31016.6 |
| wall ms p50, under TTS | 31016.6 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

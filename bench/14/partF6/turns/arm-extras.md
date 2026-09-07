# `f6-abort` -- the extras D.9's table needs

Window `2026-09-07T02:39:28.138Z` .. `2026-09-07T02:44:18.840Z`; generated 2026-09-07T02:44:21+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 9.125 s | same |
| eos -> first audio p90 | 24.684 s | same |
| eos -> first audio p95 | 24.684 s | same |
| eos -> first audio min / max | 2.635 / 24.684 s | same (n=5) |
| first clause -> first audio p50 | 1858.6 ms | driven `turn_marks.chain` (n=14) |
| first clause -> first audio p90 | 7673.3 ms | same |
| first clause -> first audio max | 13031.8 ms | same |
| attach -> first audio p50 | 3489.5 ms | same |
| underruns, total | 12 | `measure.md` Pi playback |
| chunks, total | 885 | same |
| **underruns per 100 chunks** | 1.36 | same |
| behind_ms, total | 7926 | same |
| GPU power p50 / p90 / max | 37.34 / 54.27 / 72.79 W | `gpu.csv` (n=296) |
| GPU util p50 / p90 | 96 / 96 % | same |
| /metrics running max | 3.0 | `vllm-metrics.csv` (n=288) |
| /metrics waiting max | 0.0 | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 6 |
| `counters.absent` | 4 |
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
| `hold.active` | True |
| `hold.holds` | 29 |
| `hold.releases` | 28 |
| `hold.expiries` | 0 |
| `hold.held_count` | 60 |
| `hold.total_hold_s` | 278.896 |
| `hold.last_hold_s` | 26.747 |
| `hold.held_by` | `{"mind_appraise": 30, "mind_residents:intents": 30}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | [('r09b249a6dd69', 100), ('r2a4a8f575c20', 100), ('re76effab96b1', 100)] |
| `history_summary` Tier A calls / of those DeadlineExceeded | 7 / 7 |

| `appraiser` calls | value |
|---|---|
| calls | 2 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 2 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 7811.2 / 7811.2 / 7811.2 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `mind.intent` calls | value |
|---|---|
| calls | 6 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 2298.9 / 4063.3 / 4063.3 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

| `history_summary` calls | value |
|---|---|
| calls | 7 |
| **of those with audio going out (under TTS)** | 2 |
| with an error | 7 (['AmbientAborted']) |
| wall ms p50 / p90 / max | 7186.4 / 7889.8 / 7889.8 |
| wall ms p50, under TTS | 7561.1 |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

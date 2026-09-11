# `task28-e1` -- the extras D.9's table needs

Window `2026-09-11T02:47:33.105Z` .. `2026-09-11T02:52:52.237Z`; generated 2026-09-11T02:52:54+00:00.

| number | value | source |
|---|---|---|
| turns joined to Pi playback | 10 | `measure.md` ### Joined |
| eos -> first audio p50 | 2.146 s | same |
| eos -> first audio p90 | 3.718 s | same |
| eos -> first audio p95 | 3.718 s | same |
| eos -> first audio min / max | 1.014 / 3.718 s | same (n=10) |
| first clause -> first audio p50 | 603.5 ms | driven `turn_marks.chain` (n=12) |
| first clause -> first audio p90 | 2703.2 ms | same |
| first clause -> first audio max | 2991.8 ms | same |
| attach -> first audio p50 | 965.5 ms | same |
| underruns, total | 5 | `measure.md` Pi playback |
| chunks, total | 10167 | same |
| **underruns per 100 chunks** | 0.05 | same |
| behind_ms, total | 133748 | same |
| GPU power p50 / p90 / max | 34.57 / 46.18 / 81.35 W | `gpu.csv` (n=758) |
| GPU util p50 / p90 | 95 / 96 % | same |
| /metrics running max | - | `vllm-metrics.csv` (n=0) |
| /metrics waiting max | - | same |
| tier-a journal ERROR/Traceback lines | 0 | `journalctl --user -u tier-a-vllm` (read-only) |

| the mind, after the arm | value |
|---|---|
| `mind.enabled` | True |
| `counters.ticks` | 23 |
| `counters.absent` | 23 |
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
| `hold.held_count` | 45 |
| `hold.total_hold_s` | 211.736 |
| `hold.last_hold_s` | 30.078 |
| `hold.held_by` | `{"mind_appraise": 22, "mind_residents:intents": 22, "mind_predict": 1}` |
| `source='appraiser'` ledger rows in the window | 0 |
| delivery runs (priority 15) | none |
| ABORTED runs | none |
| `history_summary` Tier A calls / of those DeadlineExceeded | 0 / 0 |

`appraiser` Tier calls in the window: **0**.

| `mind.intent` calls | value |
|---|---|
| calls | 11 |
| **of those with audio going out (under TTS)** | 0 |
| with an error | 0 ([]) |
| wall ms p50 / p90 / max | 1014.3 / 1625.7 / 1788.2 |
| wall ms p50, under TTS | - |
| note | a non-streaming `complete_json` call has `ttft_ms == total_ms`, so `yield_rows.py`'s tok/s column is `-` for every one of these by construction; wall time is the number that exists |

`history_summary` Tier calls in the window: **0**.

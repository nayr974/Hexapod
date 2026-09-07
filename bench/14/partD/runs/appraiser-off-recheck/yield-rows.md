# `appraiser-off-recheck` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-off-recheck/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T00:16:56+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | None | None | - |
| `absent` | None | None | - |
| `held` | None | None | - |
| `deduped` | None | None | - |
| `appraised` | None | None | - |
| `contract_failures` | None | None | - |
| `unreachable` | None | None | - |
| `acts` | None | None | - |
| `proposals_made` | None | None | - |
| `proposals_delivered` | None | None | - |
| `proposals_consumed` | None | None | - |
| `proposals_declined` | None | None | - |

| hold | before | after |
|---|---|---|
| `enabled` | None | None |
| `active` | None | None |
| `holds` (times taken) | None | None |
| `releases` | None | None |
| `expiries` (leaks) | None | None |
| `held_count` (job fires stopped) | None | None |
| `held_by` | `null` | `null` |
| `total_hold_s` | None | None |
| `last_hold_s` | None | None |

`mind.enabled`: before False, after False. Last tick: `null`.

Window: `2026-09-07T00:14:03Z` .. `2026-09-07T00:16:55Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

10 audio window(s) from `turn_marks`; 58 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 3 | 13.7 | 13.9 | 5.8 | 3.0 | 0.2 |
| Tier A, not under TTS | 22 | 12.0 | 16.0 | 9.6 | 5.0 | 0.4 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 0 | - | - | - | - | - |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-07T00:14:07.337+00:00 | None | 15.594 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T00:14:07.337+00:00 | None | 16.805 | 1 | - | no |
| 3 | a | turn | 2026-09-07T00:14:09.424+00:00 | 342.15 | 2080.699 | None | - | no |
| 4 | a | turn | 2026-09-07T00:14:12.838+00:00 | 730.203 | 2611.164 | 11 | 5.8 | r9242c7b8f0b0 |
| 5 | embed | recall.write | 2026-09-07T00:14:12.874+00:00 | None | 29.786 | 1 | - | r9242c7b8f0b0 |
| 6 | a | warm | 2026-09-07T00:14:16.430+00:00 | 3103.138 | 3319.435 | 3 | 13.9 | r9242c7b8f0b0 |
| 7 | embed | recall.write | 2026-09-07T00:14:33.193+00:00 | None | 22.136 | 1 | - | no |
| 8 | embed | recall | 2026-09-07T00:14:33.194+00:00 | None | 23.602 | 1 | - | no |
| 9 | a | turn | 2026-09-07T00:14:33.665+00:00 | 364.327 | 464.879 | 2 | 19.9 | no |
| 10 | embed | recall.write | 2026-09-07T00:14:33.678+00:00 | None | 10.022 | 1 | - | no |
| 11 | a | warm | 2026-09-07T00:14:36.352+00:00 | 2211.828 | 2403.271 | 3 | 15.7 | no |
| 12 | embed | recall.write | 2026-09-07T00:14:45.798+00:00 | None | 16.894 | 1 | - | no |
| 13 | embed | recall | 2026-09-07T00:14:45.799+00:00 | None | 18.029 | 1 | - | no |
| 14 | a | turn | 2026-09-07T00:14:46.591+00:00 | 350.692 | 786.012 | 5 | 11.5 | no |
| 15 | embed | recall.write | 2026-09-07T00:14:46.618+00:00 | None | 12.32 | 1 | - | no |
| 16 | a | warm | 2026-09-07T00:14:50.318+00:00 | 3234.273 | 3421.975 | 3 | 16.0 | no |
| 17 | embed | recall.write | 2026-09-07T00:15:00.361+00:00 | None | 14.5 | 1 | - | no |
| 18 | embed | recall | 2026-09-07T00:15:00.362+00:00 | None | 15.691 | 1 | - | no |
| 19 | a | turn | 2026-09-07T00:15:11.159+00:00 | None | 10791.31 | 104 | 9.6 | no |
| 20 | a | turn | 2026-09-07T00:15:13.977+00:00 | 519.75 | 2815.668 | 22 | 9.6 | no |
| 21 | embed | recall.write | 2026-09-07T00:15:14.007+00:00 | None | 25.132 | 1 | - | no |
| 22 | a | warm | 2026-09-07T00:15:19.213+00:00 | 4668.312 | 4886.527 | 3 | 13.7 | red56c5c9bc8f |
| 23 | embed | recall | 2026-09-07T00:15:34.391+00:00 | None | 19.988 | 1 | - | no |
| 24 | embed | recall.write | 2026-09-07T00:15:34.399+00:00 | None | 28.005 | 1 | - | no |
| 25 | a | turn | 2026-09-07T00:15:35.218+00:00 | 380.681 | 820.334 | 5 | 11.4 | no |
| 26 | embed | recall.write | 2026-09-07T00:15:35.236+00:00 | None | 12.36 | 1 | - | no |
| 27 | a | warm | 2026-09-07T00:15:39.011+00:00 | 3224.474 | 3414.853 | 3 | 15.8 | no |
| 28 | embed | recall.write | 2026-09-07T00:15:49.212+00:00 | None | 26.867 | 1 | - | no |
| 29 | embed | recall | 2026-09-07T00:15:49.213+00:00 | None | 28.747 | 1 | - | no |
| 30 | a | turn | 2026-09-07T00:15:50.335+00:00 | 674.649 | 1111.342 | 5 | 11.4 | no |
| 31 | embed | recall.write | 2026-09-07T00:15:50.351+00:00 | None | 12.132 | 1 | - | no |
| 32 | a | history_summary | 2026-09-07T00:15:58.642+00:00 | 19629.932 | 19629.967 | 173 | - | no |
| 33 | a | warm | 2026-09-07T00:16:01.099+00:00 | 2002.521 | 2197.942 | 3 | 15.4 | no |
| 34 | a | warm | 2026-09-07T00:16:02.714+00:00 | 1178.381 | 1374.875 | 3 | 15.3 | no |
| 35 | embed | recall.write | 2026-09-07T00:16:05.830+00:00 | None | 10.967 | 1 | - | no |
| 36 | embed | recall | 2026-09-07T00:16:05.833+00:00 | None | 13.76 | 1 | - | no |
| 37 | a | turn | 2026-09-07T00:16:06.618+00:00 | 345.379 | 779.694 | 5 | 11.5 | no |
| 38 | embed | recall.write | 2026-09-07T00:16:06.635+00:00 | None | 12.314 | 1 | - | no |
| 39 | a | warm | 2026-09-07T00:16:10.269+00:00 | 3136.581 | 3334.754 | 3 | 15.1 | no |
| 40 | embed | recall.write | 2026-09-07T00:16:19.393+00:00 | None | 12.097 | 1 | - | no |
| 41 | embed | recall | 2026-09-07T00:16:19.394+00:00 | None | 13.216 | 1 | - | no |
| 42 | a | turn | 2026-09-07T00:16:20.197+00:00 | 356.208 | 797.44 | 5 | 11.3 | no |
| 43 | embed | recall.write | 2026-09-07T00:16:20.212+00:00 | None | 11.909 | 1 | - | no |
| 44 | embed | recall.write | 2026-09-07T00:16:22.101+00:00 | None | 17.29 | 1 | - | r6c08fb6d8c04 |
| 45 | embed | recall | 2026-09-07T00:16:22.103+00:00 | None | 19.895 | 1 | - | r6c08fb6d8c04 |
| 46 | a | warm | 2026-09-07T00:16:24.136+00:00 | 3418.374 | 3617.419 | 3 | 15.1 | no |
| 47 | a | turn | 2026-09-07T00:16:24.353+00:00 | 1826.009 | 2242.288 | 5 | 12.0 | no |
| 48 | embed | recall.write | 2026-09-07T00:16:24.371+00:00 | None | 13.171 | 1 | - | no |
| 49 | a | warm | 2026-09-07T00:16:27.988+00:00 | 3202.627 | 3294.888 | 2 | 21.7 | no |
| 50 | embed | recall.write | 2026-09-07T00:16:35.661+00:00 | None | 21.627 | 1 | - | no |
| 51 | embed | recall | 2026-09-07T00:16:35.662+00:00 | None | 22.933 | 1 | - | no |
| 52 | a | turn | 2026-09-07T00:16:36.491+00:00 | 391.171 | 821.649 | 5 | 11.6 | no |
| 53 | embed | recall.write | 2026-09-07T00:16:36.512+00:00 | None | 10.884 | 1 | - | no |
| 54 | a | warm | 2026-09-07T00:16:40.253+00:00 | 3205.833 | 3395.792 | 3 | 15.8 | no |
| 55 | embed | recall.write | 2026-09-07T00:16:52.375+00:00 | None | 20.682 | 1 | - | no |
| 56 | embed | recall | 2026-09-07T00:16:52.377+00:00 | None | 22.032 | 1 | - | no |
| 57 | a | turn | 2026-09-07T00:16:53.216+00:00 | 390.78 | 832.548 | 5 | 11.3 | no |
| 58 | embed | recall.write | 2026-09-07T00:16:53.233+00:00 | None | 11.713 | 1 | - | no |

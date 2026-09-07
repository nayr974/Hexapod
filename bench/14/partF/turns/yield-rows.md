# `partF-ten-turns` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partF/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T00:42:42+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 7 | 18 | 11 |
| `absent` | 7 | 18 | 11 |
| `held` | 0 | 0 | 0 |
| `deduped` | 0 | 0 | 0 |
| `appraised` | 0 | 0 | 0 |
| `contract_failures` | 0 | 0 | 0 |
| `unreachable` | 0 | 0 | 0 |
| `acts` | 0 | 0 | 0 |
| `proposals_made` | 0 | 0 | 0 |
| `proposals_delivered` | 0 | 0 | 0 |
| `proposals_consumed` | 0 | 0 | 0 |
| `proposals_declined` | 0 | 0 | 0 |

| hold | before | after |
|---|---|---|
| `enabled` | True | True |
| `active` | False | False |
| `holds` (times taken) | 0 | 12 |
| `releases` | 0 | 12 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 40 |
| `held_by` | `{}` | `{"mind_appraise": 20, "mind_residents:intents": 20}` |
| `total_hold_s` | 0.0 | 170.524 |
| `last_hold_s` | None | 17.429 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T00:42:18.931Z", "state": "absent"}`.

Window: `2026-09-07T00:37:41Z` .. `2026-09-07T00:42:41Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 88 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 22 | 5.9 | 13.5 | 1.3 | 8.0 | 1.5 |
| Tier A, not under TTS | 17 | 9.0 | 14.7 | 4.8 | 8.0 | 1.8 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 12 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-07T00:37:44.762+00:00 | None | 15.932 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T00:37:44.766+00:00 | None | 20.354 | 1 | - | no |
| 3 | a | turn | 2026-09-07T00:37:46.936+00:00 | 335.886 | 2162.27 | None | - | no |
| 4 | a | turn | 2026-09-07T00:37:48.536+00:00 | None | 761.967 | 1 | 1.3 | r5010d2cabc75 |
| 5 | embed | recall.write | 2026-09-07T00:37:48.558+00:00 | None | 17.848 | 1 | - | r5010d2cabc75 |
| 6 | a | warm | 2026-09-07T00:37:51.447+00:00 | 2365.391 | 2570.326 | 3 | 14.6 | no |
| 7 | b | mind.intent | 2026-09-07T00:37:59.929+00:00 | 1038.69 | 1038.744 | 18 | - | no |
| 8 | embed | recall | 2026-09-07T00:38:03.571+00:00 | None | 16.844 | 1 | - | no |
| 9 | embed | recall.write | 2026-09-07T00:38:03.588+00:00 | None | 32.917 | 1 | - | no |
| 10 | a | turn | 2026-09-07T00:38:05.445+00:00 | 333.815 | 1859.059 | None | - | no |
| 11 | a | turn | 2026-09-07T00:38:12.181+00:00 | 728.688 | 5847.656 | 35 | 6.8 | r9f86d8125fc5 |
| 12 | embed | recall.write | 2026-09-07T00:38:12.228+00:00 | None | 43.049 | 1 | - | r9f86d8125fc5 |
| 13 | a | warm | 2026-09-07T00:38:18.299+00:00 | 4268.26 | 5813.826 | 8 | 5.2 | r9f86d8125fc5 |
| 14 | b | mind.intent | 2026-09-07T00:38:29.932+00:00 | 1038.014 | 1038.076 | 18 | - | no |
| 15 | embed | recall | 2026-09-07T00:38:34.903+00:00 | None | 19.247 | 1 | - | no |
| 16 | embed | recall.write | 2026-09-07T00:38:34.910+00:00 | None | 25.318 | 1 | - | no |
| 17 | b | mind.intent | 2026-09-07T00:38:43.622+00:00 | 4725.601 | 4725.626 | 37 | - | no |
| 18 | a | turn | 2026-09-07T00:38:50.334+00:00 | None | 15425.196 | 118 | 7.6 | no |
| 19 | a | turn | 2026-09-07T00:38:52.630+00:00 | 513.256 | 2286.002 | 16 | 9.0 | no |
| 20 | embed | recall.write | 2026-09-07T00:38:52.652+00:00 | None | 17.252 | 1 | - | no |
| 21 | a | warm | 2026-09-07T00:38:57.511+00:00 | 4367.256 | 4571.685 | 3 | 14.7 | no |
| 22 | embed | recall.write | 2026-09-07T00:39:07.072+00:00 | None | 21.709 | 1 | - | no |
| 23 | embed | recall | 2026-09-07T00:39:07.072+00:00 | None | 22.744 | 1 | - | no |
| 24 | a | turn | 2026-09-07T00:39:10.011+00:00 | 343.734 | 2932.411 | None | - | no |
| 25 | a | turn | 2026-09-07T00:39:12.869+00:00 | 757.986 | 2040.213 | 7 | 5.5 | r6be43d0e75d9 |
| 26 | embed | recall.write | 2026-09-07T00:39:12.909+00:00 | None | 31.626 | 1 | - | r6be43d0e75d9 |
| 27 | a | warm | 2026-09-07T00:39:17.652+00:00 | 4137.162 | 4381.599 | 3 | 12.3 | r6be43d0e75d9 |
| 28 | b | mind.intent | 2026-09-07T00:39:30.814+00:00 | 1911.246 | 1911.267 | 35 | - | no |
| 29 | embed | recall | 2026-09-07T00:39:33.571+00:00 | None | 16.848 | 1 | - | no |
| 30 | embed | recall.write | 2026-09-07T00:39:33.581+00:00 | None | 26.775 | 1 | - | no |
| 31 | a | turn | 2026-09-07T00:39:35.933+00:00 | 355.361 | 2353.331 | None | - | no |
| 32 | a | turn | 2026-09-07T00:39:40.599+00:00 | 750.381 | 3815.096 | 15 | 4.9 | r0a40b143242d |
| 33 | embed | recall.write | 2026-09-07T00:39:40.634+00:00 | None | 30.101 | 1 | - | r0a40b143242d |
| 34 | a | warm | 2026-09-07T00:39:44.772+00:00 | 2683.625 | 3826.771 | 8 | 7.0 | no |
| 35 | embed | recall.write | 2026-09-07T00:39:47.799+00:00 | None | 10.132 | 1 | - | no |
| 36 | a | turn | 2026-09-07T00:39:49.500+00:00 | 258.447 | 1712.56 | None | - | no |
| 37 | a | turn | 2026-09-07T00:39:51.995+00:00 | 528.419 | 1686.695 | None | - | r22c28518cc4e |
| 38 | embed | recall.write | 2026-09-07T00:39:52.019+00:00 | None | 15.657 | 1 | - | no |
| 39 | embed | recall.write | 2026-09-07T00:39:52.025+00:00 | None | 26.579 | 1 | - | no |
| 40 | a | warm | 2026-09-07T00:39:57.115+00:00 | 3908.245 | 4663.878 | 8 | 10.6 | no |
| 41 | a | turn | 2026-09-07T00:39:58.380+00:00 | 4254.793 | 6379.257 | None | - | no |
| 42 | a | turn | 2026-09-07T00:40:04.717+00:00 | 636.93 | 5535.247 | 25 | 5.1 | rda635f693c95 |
| 43 | embed | recall.write | 2026-09-07T00:40:04.746+00:00 | None | 23.994 | 1 | - | rda635f693c95 |
| 44 | embed | recall | 2026-09-07T00:40:04.748+00:00 | None | 26.628 | 1 | - | rda635f693c95 |
| 45 | embed | recall.write | 2026-09-07T00:40:04.764+00:00 | None | 42.895 | 1 | - | rda635f693c95 |
| 46 | a | warm | 2026-09-07T00:40:09.649+00:00 | 3443.483 | 4562.38 | 8 | 7.1 | rda635f693c95 |
| 47 | a | turn | 2026-09-07T00:40:13.127+00:00 | 2946.496 | 8368.179 | None | - | rda635f693c95 |
| 48 | a | turn | 2026-09-07T00:40:17.849+00:00 | 821.092 | 2346.019 | 8 | 5.2 | rda635f693c95 |
| 49 | embed | recall.write | 2026-09-07T00:40:17.883+00:00 | None | 31.73 | 1 | - | rda635f693c95 |
| 50 | b | mind.intent | 2026-09-07T00:40:31.342+00:00 | 2420.611 | 2420.66 | 20 | - | no |
| 51 | embed | recall.write | 2026-09-07T00:40:32.150+00:00 | None | 18.084 | 1 | - | no |
| 52 | embed | recall | 2026-09-07T00:40:32.152+00:00 | None | 20.614 | 1 | - | no |
| 53 | b | mind.intent | 2026-09-07T00:40:35.977+00:00 | 4634.92 | 4634.971 | 37 | - | no |
| 54 | b | mind.intent | 2026-09-07T00:40:38.279+00:00 | 2301.36 | 2301.383 | 18 | - | no |
| 55 | a | turn | 2026-09-07T00:40:39.369+00:00 | 3207.958 | 7206.99 | None | - | no |
| 56 | a | turn | 2026-09-07T00:40:48.727+00:00 | 1102.586 | 5746.281 | 24 | 5.2 | rb0dca298c6b3 |
| 57 | embed | recall.write | 2026-09-07T00:40:48.778+00:00 | None | 40.538 | 1 | - | rb0dca298c6b3 |
| 58 | a | history_summary | 2026-09-07T00:40:50.870+00:00 | 26217.581 | 26217.603 | 156 | - | rb0dca298c6b3 |
| 59 | a | warm | 2026-09-07T00:40:53.258+00:00 | 1914.723 | 2136.436 | 3 | 13.5 | rb0dca298c6b3 |
| 60 | b | mind.intent | 2026-09-07T00:41:09.924+00:00 | 998.94 | 998.986 | 18 | - | no |
| 61 | embed | recall.write | 2026-09-07T00:41:10.042+00:00 | None | 16.051 | 1 | - | no |
| 62 | embed | recall | 2026-09-07T00:41:10.047+00:00 | None | 21.063 | 1 | - | no |
| 63 | b | mind.intent | 2026-09-07T00:41:12.037+00:00 | 2112.494 | 2112.547 | 18 | - | no |
| 64 | a | turn | 2026-09-07T00:41:13.653+00:00 | 684.327 | 3600.168 | None | - | no |
| 65 | a | turn | 2026-09-07T00:41:15.992+00:00 | 680.282 | 1529.6 | 5 | 5.9 | rb4eb2bc99f4d |
| 66 | embed | recall.write | 2026-09-07T00:41:16.019+00:00 | None | 22.926 | 1 | - | rb4eb2bc99f4d |
| 67 | embed | recall | 2026-09-07T00:41:16.026+00:00 | None | 30.666 | 1 | - | rb4eb2bc99f4d |
| 68 | embed | recall.write | 2026-09-07T00:41:16.036+00:00 | None | 41.675 | 1 | - | rb4eb2bc99f4d |
| 69 | a | warm | 2026-09-07T00:41:19.778+00:00 | 3277.463 | 3510.502 | 3 | 12.9 | rb4eb2bc99f4d |
| 70 | a | turn | 2026-09-07T00:41:27.342+00:00 | None | 11307.542 | 56 | 5.0 | rb4eb2bc99f4d |
| 71 | a | turn | 2026-09-07T00:41:36.959+00:00 | 1051.265 | 7811.197 | 55 | 8.1 | rf796d5c0335c |
| 72 | embed | recall.write | 2026-09-07T00:41:37.015+00:00 | None | 53.912 | 1 | 18.5 | rf796d5c0335c |
| 73 | embed | recall.write | 2026-09-07T00:41:39.764+00:00 | None | 18.237 | 1 | - | rf796d5c0335c |
| 74 | embed | recall | 2026-09-07T00:41:39.768+00:00 | None | 22.967 | 1 | - | rf796d5c0335c |
| 75 | a | warm | 2026-09-07T00:41:42.415+00:00 | 4735.948 | 5172.565 | 3 | 6.9 | rf796d5c0335c |
| 76 | a | turn | 2026-09-07T00:41:45.036+00:00 | 2201.775 | 5260.649 | None | - | rf796d5c0335c |
| 77 | a | turn | 2026-09-07T00:41:55.654+00:00 | 714.268 | 6616.383 | 35 | 5.9 | rf796d5c0335c |
| 78 | embed | recall.write | 2026-09-07T00:41:55.690+00:00 | None | 31.018 | 1 | - | rf796d5c0335c |
| 79 | a | warm | 2026-09-07T00:41:59.992+00:00 | 3818.035 | 4029.234 | 3 | 14.2 | r1173eb94f302 |
| 80 | b | mind.intent | 2026-09-07T00:42:09.889+00:00 | 953.972 | 953.998 | 18 | - | no |
| 81 | b | mind.intent | 2026-09-07T00:42:11.390+00:00 | 1500.487 | 1500.515 | 28 | - | no |
| 82 | b | mind.intent | 2026-09-07T00:42:12.398+00:00 | 1006.813 | 1006.859 | 18 | - | no |
| 83 | embed | recall.write | 2026-09-07T00:42:22.030+00:00 | None | 16.799 | 1 | - | no |
| 84 | embed | recall | 2026-09-07T00:42:22.034+00:00 | None | 20.72 | 1 | - | no |
| 85 | a | turn | 2026-09-07T00:42:25.444+00:00 | 352.158 | 3402.625 | None | - | no |
| 86 | a | turn | 2026-09-07T00:42:31.730+00:00 | 729.83 | 5484.305 | 23 | 4.8 | no |
| 87 | embed | recall.write | 2026-09-07T00:42:31.777+00:00 | None | 42.472 | 1 | - | no |
| 88 | a | warm | 2026-09-07T00:42:34.809+00:00 | 2575.709 | 2794.883 | 3 | 13.7 | no |

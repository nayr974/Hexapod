# `d3-link-ten-turns` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T02:06:04+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 22 | 28 | 6 |
| `absent` | 22 | 28 | 6 |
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
| `active` | True | False |
| `holds` (times taken) | 16 | 32 |
| `releases` | 15 | 32 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 32 | 65 |
| `held_by` | `{"mind_appraise": 16, "mind_residents:intents": 16}` | `{"mind_appraise": 33, "mind_residents:intents": 32}` |
| `total_hold_s` | 144.726 | 296.335 |
| `last_hold_s` | 0.546 | 0.003 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T02:06:01.315Z", "state": "absent"}`.

Window: `2026-09-07T02:02:20Z` .. `2026-09-07T02:06:02Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

9 audio window(s) from `turn_marks`; 102 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 18 | 6.0 | 9.6 | 1.7 | 16.0 | 2.9 |
| Tier A, not under TTS | 26 | 8.0 | 13.6 | 2.4 | 8.0 | 1.9 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 13 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | a | warm | 2026-09-07T02:02:20.170+00:00 | None | 2758.777 | 8 | 2.9 | no |
| 2 | a | turn | 2026-09-07T02:02:20.917+00:00 | 2220.364 | 3791.564 | None | - | no |
| 3 | embed | recall.write | 2026-09-07T02:02:20.938+00:00 | None | 17.296 | 1 | - | no |
| 4 | embed | recall.write | 2026-09-07T02:02:20.945+00:00 | None | 19.96 | 1 | - | no |
| 5 | a | turn | 2026-09-07T02:02:22.454+00:00 | None | 1530.79 | None | - | no |
| 6 | embed | recall.write | 2026-09-07T02:02:22.475+00:00 | None | 14.502 | 1 | - | no |
| 7 | embed | recall | 2026-09-07T02:02:22.480+00:00 | None | 19.51 | 1 | - | no |
| 8 | b | mind.intent | 2026-09-07T02:02:23.606+00:00 | 2302.455 | 2302.5 | 18 | - | no |
| 9 | b | mind.intent | 2026-09-07T02:02:26.011+00:00 | 2404.436 | 2404.456 | 18 | - | no |
| 10 | a | turn | 2026-09-07T02:02:27.363+00:00 | None | 4876.913 | None | - | no |
| 11 | embed | recall.write | 2026-09-07T02:02:27.386+00:00 | None | 18.623 | 1 | - | no |
| 12 | embed | recall | 2026-09-07T02:02:27.388+00:00 | None | 21.307 | 1 | - | no |
| 13 | b | mind.intent | 2026-09-07T02:02:28.400+00:00 | 2388.122 | 2388.166 | 18 | - | no |
| 14 | a | warm | 2026-09-07T02:02:29.285+00:00 | 6843.949 | 8026.255 | 8 | 6.8 | no |
| 15 | a | turn | 2026-09-07T02:02:31.486+00:00 | 1375.949 | 4093.173 | None | - | no |
| 16 | a | warm | 2026-09-07T02:02:31.834+00:00 | 1370.407 | 2148.283 | 8 | 10.3 | no |
| 17 | a | turn | 2026-09-07T02:02:42.318+00:00 | 926.87 | 9906.986 | 54 | 6.0 | r25e9290b53f9 |
| 18 | embed | recall.write | 2026-09-07T02:02:42.343+00:00 | None | 19.81 | 1 | - | r25e9290b53f9 |
| 19 | embed | recall.write | 2026-09-07T02:02:42.354+00:00 | None | 32.209 | 1 | - | r25e9290b53f9 |
| 20 | embed | recall | 2026-09-07T02:02:42.355+00:00 | None | 32.171 | 1 | - | r25e9290b53f9 |
| 21 | a | warm | 2026-09-07T02:02:47.548+00:00 | 3274.143 | 4856.339 | 8 | 5.1 | r25e9290b53f9 |
| 22 | a | turn | 2026-09-07T02:02:49.556+00:00 | 2113.484 | 7191.433 | None | - | r25e9290b53f9 |
| 23 | a | turn | 2026-09-07T02:03:12.686+00:00 | 888.091 | 19126.564 | 109 | 6.0 | r25e9290b53f9 |
| 24 | embed | recall.write | 2026-09-07T02:03:12.770+00:00 | None | 80.649 | 1 | 12.4 | no |
| 25 | embed | recall.write | 2026-09-07T02:03:13.327+00:00 | None | 9.88 | 1 | - | no |
| 26 | embed | recall | 2026-09-07T02:03:13.328+00:00 | None | 11.026 | 1 | - | no |
| 27 | a | warm | 2026-09-07T02:03:17.446+00:00 | 3686.973 | 4416.63 | 8 | 11.0 | no |
| 28 | a | turn | 2026-09-07T02:03:18.061+00:00 | 3383.319 | 4728.22 | None | - | no |
| 29 | a | turn | 2026-09-07T02:03:21.447+00:00 | 657.395 | 2579.152 | 13 | 6.8 | rceee2c4d3f0f |
| 30 | embed | recall.write | 2026-09-07T02:03:21.465+00:00 | None | 16.867 | 1 | - | rceee2c4d3f0f |
| 31 | embed | recall.write | 2026-09-07T02:03:22.205+00:00 | None | 13.823 | 1 | - | rceee2c4d3f0f |
| 32 | embed | recall | 2026-09-07T02:03:22.215+00:00 | None | 24.574 | 1 | - | rceee2c4d3f0f |
| 33 | a | warm | 2026-09-07T02:03:25.083+00:00 | 2948.986 | 3260.572 | 3 | 9.6 | rceee2c4d3f0f |
| 34 | a | turn | 2026-09-07T02:03:25.962+00:00 | 2549.451 | 3740.374 | 7 | 5.9 | rceee2c4d3f0f |
| 35 | embed | recall.write | 2026-09-07T02:03:25.982+00:00 | None | 10.265 | 1 | - | rceee2c4d3f0f |
| 36 | a | warm | 2026-09-07T02:03:31.944+00:00 | 4577.197 | 5579.373 | 8 | 8.0 | no |
| 37 | b | mind.intent | 2026-09-07T02:03:33.511+00:00 | 2194.897 | 2194.944 | 18 | - | no |
| 38 | b | mind.intent | 2026-09-07T02:03:35.817+00:00 | 2305.999 | 2306.049 | 18 | - | no |
| 39 | embed | recall.write | 2026-09-07T02:03:36.460+00:00 | None | 16.144 | 1 | - | no |
| 40 | b | mind.intent | 2026-09-07T02:03:38.113+00:00 | 2294.836 | 2294.9 | 18 | - | no |
| 41 | a | turn | 2026-09-07T02:03:39.469+00:00 | 760.583 | 3027.813 | None | - | no |
| 42 | a | turn | 2026-09-07T02:03:44.606+00:00 | 861.437 | 1540.049 | 4 | 5.9 | re817cffac418 |
| 43 | embed | recall.write | 2026-09-07T02:03:44.631+00:00 | None | 17.686 | 1 | - | re817cffac418 |
| 44 | embed | recall.write | 2026-09-07T02:03:44.634+00:00 | None | 23.931 | 1 | - | re817cffac418 |
| 45 | a | turn | 2026-09-07T02:03:49.703+00:00 | 1651.433 | 5090.987 | None | - | re817cffac418 |
| 46 | a | turn | 2026-09-07T02:03:54.779+00:00 | 855.212 | 1075.035 | 3 | 13.6 | no |
| 47 | embed | recall.write | 2026-09-07T02:03:54.806+00:00 | None | 23.435 | 1 | - | no |
| 48 | embed | recall.write | 2026-09-07T02:03:57.165+00:00 | None | 12.39 | 1 | - | no |
| 49 | embed | recall | 2026-09-07T02:03:57.170+00:00 | None | 17.771 | 1 | - | no |
| 50 | a | turn | 2026-09-07T02:03:58.602+00:00 | 1114.414 | 1425.268 | None | - | r2ea3079e82c9 |
| 51 | embed | recall.write | 2026-09-07T02:03:58.615+00:00 | None | 9.797 | 1 | - | r2ea3079e82c9 |
| 52 | embed | recall.write | 2026-09-07T02:03:58.618+00:00 | None | 9.625 | 1 | - | r2ea3079e82c9 |
| 53 | a | history_summary | 2026-09-07T02:03:59.594+00:00 | 27649.031 | 27649.073 | 156 | - | r2ea3079e82c9 |
| 54 | a | warm | 2026-09-07T02:04:01.754+00:00 | 1661.462 | 1896.876 | 3 | 12.7 | r2ea3079e82c9 |
| 55 | a | turn | 2026-09-07T02:04:03.852+00:00 | None | 5244.831 | None | - | r2ea3079e82c9 |
| 56 | embed | recall.write | 2026-09-07T02:04:03.870+00:00 | None | 8.758 | 1 | - | r2ea3079e82c9 |
| 57 | a | warm | 2026-09-07T02:04:08.861+00:00 | None | 4704.234 | 8 | 1.7 | r2ea3079e82c9 |
| 58 | a | turn | 2026-09-07T02:04:10.222+00:00 | 3448.697 | 6362.413 | 16 | 5.5 | r2ea3079e82c9 |
| 59 | embed | recall.write | 2026-09-07T02:04:10.249+00:00 | None | 22.272 | 1 | - | no |
| 60 | embed | recall.write | 2026-09-07T02:04:10.251+00:00 | None | 22.538 | 1 | - | no |
| 61 | embed | recall | 2026-09-07T02:04:10.254+00:00 | None | 26.743 | 1 | - | no |
| 62 | a | warm | 2026-09-07T02:04:14.388+00:00 | 3120.631 | 3845.098 | 8 | 11.0 | no |
| 63 | a | turn | 2026-09-07T02:04:24.680+00:00 | None | 14414.5 | 94 | 6.5 | r2f15fb0866bb |
| 64 | b | mind.intent | 2026-09-07T02:04:25.415+00:00 | 4105.958 | 4105.983 | 34 | - | no |
| 65 | b | mind.intent | 2026-09-07T02:04:29.991+00:00 | 4575.258 | 4575.292 | 37 | - | no |
| 66 | b | mind.intent | 2026-09-07T02:04:32.325+00:00 | 2333.572 | 2333.596 | 18 | - | no |
| 67 | a | turn | 2026-09-07T02:04:37.816+00:00 | 995.864 | 13130.398 | 61 | 5.0 | r9a8059164937 |
| 68 | embed | recall.write | 2026-09-07T02:04:37.848+00:00 | None | 24.333 | 1 | - | no |
| 69 | embed | recall | 2026-09-07T02:04:37.852+00:00 | None | 30.127 | 1 | - | no |
| 70 | embed | recall.write | 2026-09-07T02:04:37.874+00:00 | None | 53.018 | 1 | 18.9 | no |
| 71 | b | mind.intent | 2026-09-07T02:04:44.830+00:00 | 3518.154 | 3518.178 | 20 | - | no |
| 72 | a | warm | 2026-09-07T02:04:45.352+00:00 | 5756.663 | 7246.068 | 7 | 4.7 | no |
| 73 | a | turn | 2026-09-07T02:04:45.581+00:00 | 3772.071 | 7719.448 | None | - | no |
| 74 | b | mind.intent | 2026-09-07T02:04:47.148+00:00 | 2317.36 | 2317.383 | 18 | - | no |
| 75 | a | turn | 2026-09-07T02:04:53.392+00:00 | 1044.45 | 3809.478 | 22 | 8.0 | re65dbb735349 |
| 76 | embed | recall.write | 2026-09-07T02:04:53.419+00:00 | None | 19.248 | 1 | - | no |
| 77 | embed | recall | 2026-09-07T02:04:53.420+00:00 | None | 21.966 | 1 | - | no |
| 78 | embed | recall.write | 2026-09-07T02:04:53.432+00:00 | None | 35.711 | 1 | - | no |
| 79 | a | warm | 2026-09-07T02:04:58.081+00:00 | 3579.842 | 4338.854 | 8 | 10.5 | no |
| 80 | a | turn | 2026-09-07T02:05:01.247+00:00 | 3783.274 | 7817.29 | None | - | no |
| 81 | a | turn | 2026-09-07T02:05:14.435+00:00 | 511.502 | 9186.835 | 83 | 9.6 | no |
| 82 | embed | recall.write | 2026-09-07T02:05:14.487+00:00 | None | 42.818 | 1 | - | no |
| 83 | embed | recall | 2026-09-07T02:05:14.489+00:00 | None | 46.123 | 1 | - | no |
| 84 | embed | recall.write | 2026-09-07T02:05:14.521+00:00 | None | 80.007 | 1 | 12.5 | no |
| 85 | a | warm | 2026-09-07T02:05:17.519+00:00 | 2468.363 | 2675.057 | 3 | 14.5 | no |
| 86 | a | turn | 2026-09-07T02:05:20.640+00:00 | 2095.992 | 6136.378 | None | - | no |
| 87 | a | turn | 2026-09-07T02:05:38.581+00:00 | 1304.635 | 13939.782 | 96 | 7.6 | no |
| 88 | embed | recall.write | 2026-09-07T02:05:38.613+00:00 | None | 26.442 | 1 | - | no |
| 89 | embed | recall | 2026-09-07T02:05:38.624+00:00 | None | 38.141 | 1 | - | no |
| 90 | embed | recall.write | 2026-09-07T02:05:38.670+00:00 | None | 85.259 | 1 | 11.7 | no |
| 91 | a | warm | 2026-09-07T02:05:42.886+00:00 | 2430.797 | 3968.743 | 8 | 5.2 | no |
| 92 | b | mind.intent | 2026-09-07T02:05:43.751+00:00 | 2430.967 | 2430.999 | 20 | - | no |
| 93 | a | turn | 2026-09-07T02:05:44.148+00:00 | 1963.173 | 5512.244 | None | - | no |
| 94 | b | mind.intent | 2026-09-07T02:05:45.297+00:00 | 1545.732 | 1545.774 | 18 | - | no |
| 95 | a | turn | 2026-09-07T02:05:53.737+00:00 | 944.64 | 7804.798 | 53 | 7.7 | no |
| 96 | embed | recall.write | 2026-09-07T02:05:53.762+00:00 | None | 14.642 | 1 | - | no |
| 97 | embed | recall.write | 2026-09-07T02:05:53.778+00:00 | None | 35.564 | 1 | - | no |
| 98 | a | warm | 2026-09-07T02:05:57.442+00:00 | None | 3315.3 | 8 | 2.4 | no |
| 99 | a | turn | 2026-09-07T02:05:58.449+00:00 | 2832.165 | 4703.664 | 16 | 8.5 | no |
| 100 | embed | recall.write | 2026-09-07T02:05:58.469+00:00 | None | 15.249 | 1 | - | no |
| 101 | embed | recall | 2026-09-07T02:06:00.037+00:00 | None | 21.047 | 1 | - | no |
| 102 | embed | recall.write | 2026-09-07T02:06:00.049+00:00 | None | 33.122 | 1 | - | no |

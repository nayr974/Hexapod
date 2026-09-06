# `appraiser-on` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-on/store-snapshot.sqlite` (mode=ro). Generated 2026-09-06T23:25:57+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 0 | 43 | 43 |
| `absent` | 0 | 0 | 0 |
| `held` | 0 | 0 | 0 |
| `deduped` | 0 | 28 | 28 |
| `appraised` | 0 | 13 | 13 |
| `contract_failures` | 0 | 0 | 0 |
| `unreachable` | 0 | 2 | 2 |
| `acts` | 0 | 0 | 0 |
| `proposals_made` | 0 | 0 | 0 |
| `proposals_delivered` | 0 | 0 | 0 |
| `proposals_consumed` | 0 | 0 | 0 |
| `proposals_declined` | 0 | 0 | 0 |

| hold | before | after |
|---|---|---|
| `enabled` | False | False |
| `active` | False | False |
| `holds` (times taken) | 0 | 0 |
| `releases` | 0 | 0 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 0 |
| `held_by` | `{}` | `{}` |
| `total_hold_s` | 0.0 | 0.0 |
| `last_hold_s` | None | None |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-06T23:25:49.920Z", "state": "deduped"}`.

Window: `2026-09-06T23:18:26Z` .. `2026-09-06T23:25:55Z`.

### The appraiser's own ledger rows

15 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|
| 1 | 2026-09-06T23:18:39.089Z | a |  | 0 | calm | hold | None |
| 2 | 2026-09-06T23:18:49.850Z | a | appraiser unreachable | 0 | calm | hold | None |
| 3 | 2026-09-06T23:19:08.211Z | a |  | 2 | calm | feel | None |
| 4 | 2026-09-06T23:19:19.436Z | a |  | 2 | calm | hold | None |
| 5 | 2026-09-06T23:19:39.861Z | a | appraiser unreachable | 0 | calm | hold | None |
| 6 | 2026-09-06T23:19:58.038Z | a |  | 1 | calm | hold | None |
| 7 | 2026-09-06T23:20:28.344Z | a | note | 2 | curiosity | note | None |
| 8 | 2026-09-06T23:21:19.280Z | a |  | 1 | calm | hold | None |
| 9 | 2026-09-06T23:21:26.046Z | a |  | 1 | calm | hold | None |
| 10 | 2026-09-06T23:21:48.032Z | a |  | 2 | calm | hold | None |
| 11 | 2026-09-06T23:22:37.833Z | a |  | 1 | calm | hold | None |
| 12 | 2026-09-06T23:23:18.967Z | a |  | 2 | curiosity | feel | None |
| 13 | 2026-09-06T23:24:08.117Z | a |  | 2 | calm | hold | None |
| 14 | 2026-09-06T23:24:59.474Z | a | note | 2 | curiosity | note | None |
| 15 | 2026-09-06T23:25:48.263Z | a |  | 1 | calm | hold | None |

Gap between appraisals: p50 30.3 s, max 51.4 s, mean 30.7 s (the job's cadence is 10 s; a long gap is the dedupe, the presence gate, or the hold).

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 116 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 39 | 5.3 | 5.9 | 3.7 | 39.0 | 5.2 |
| Tier A, not under TTS | 14 | 8.7 | 14.7 | 5.0 | 40.0 | 2.4 |
| Tier A, the appraiser only | 15 | - | - | - | 43.0 | 0.0 |
| Tier A, the appraiser under TTS | 11 | - | - | - | 43.0 | 0.0 |
| Tier B (the floor classifier and friends) | 26 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-06T23:18:30.140+00:00 | None | 19.411 | 1 | - | no |
| 2 | embed | recall | 2026-09-06T23:18:30.141+00:00 | None | 21.791 | 1 | - | no |
| 3 | b | mind.intent | 2026-09-06T23:18:32.046+00:00 | 2196.866 | 2196.914 | 18 | - | no |
| 4 | b | mind.intent | 2026-09-06T23:18:34.304+00:00 | 2256.717 | 2256.782 | 18 | - | no |
| 5 | a | turn | 2026-09-06T23:18:35.480+00:00 | 1537.095 | 5331.087 | None | - | no |
| 6 | b | mind.intent | 2026-09-06T23:18:38.474+00:00 | 4169.237 | 4169.265 | 34 | - | no |
| 7 | a | appraiser | 2026-09-06T23:18:39.082+00:00 | 9236.691 | 9236.737 | 40 | - | no |
| 8 | a | turn | 2026-09-06T23:18:44.281+00:00 | 1805.114 | 4799.931 | 11 | 3.7 | r2e91faa4fca4 |
| 9 | embed | recall.write | 2026-09-06T23:18:44.314+00:00 | None | 28.411 | 1 | - | r2e91faa4fca4 |
| 10 | b | mind.intent | 2026-09-06T23:18:45.564+00:00 | 5710.846 | 5710.867 | 37 | - | r2e91faa4fca4 |
| 11 | b | mind.intent | 2026-09-06T23:18:47.908+00:00 | 2343.504 | 2343.545 | 18 | - | r2e91faa4fca4 |
| 12 | a | appraiser | 2026-09-06T23:18:49.850+00:00 | None | 10001.572 | None | - | r2e91faa4fca4 |
| 13 | b | mind.intent | 2026-09-06T23:18:51.439+00:00 | 3530.011 | 3530.046 | 20 | - | r2e91faa4fca4 |
| 14 | b | mind.intent | 2026-09-06T23:19:02.236+00:00 | 2377.693 | 2377.726 | 20 | - | no |
| 15 | b | mind.intent | 2026-09-06T23:19:04.510+00:00 | 2273.776 | 2273.849 | 18 | - | no |
| 16 | b | mind.intent | 2026-09-06T23:19:06.772+00:00 | 2261.761 | 2261.795 | 18 | - | no |
| 17 | a | appraiser | 2026-09-06T23:19:08.205+00:00 | 8353.1 | 8353.142 | 42 | - | no |
| 18 | embed | recall.write | 2026-09-06T23:19:10.371+00:00 | None | 15.267 | 1 | - | no |
| 19 | embed | recall | 2026-09-06T23:19:10.375+00:00 | None | 19.244 | 1 | - | no |
| 20 | b | mind.intent | 2026-09-06T23:19:12.080+00:00 | 2221.366 | 2221.405 | 18 | - | no |
| 21 | a | history_summary | 2026-09-06T23:19:14.289+00:00 | None | 30002.466 | None | - | r2e91faa4fca4 |
| 22 | a | turn | 2026-09-06T23:19:15.379+00:00 | 1539.399 | 4996.606 | None | - | no |
| 23 | b | mind.intent | 2026-09-06T23:19:15.545+00:00 | 3463.95 | 3463.992 | 28 | - | no |
| 24 | b | mind.intent | 2026-09-06T23:19:17.840+00:00 | 2294.155 | 2294.187 | 18 | - | no |
| 25 | a | appraiser | 2026-09-06T23:19:19.431+00:00 | 9577.041 | 9577.084 | 41 | - | no |
| 26 | b | mind.intent | 2026-09-06T23:19:22.144+00:00 | 2287.554 | 2287.583 | 13 | - | r403791276788 |
| 27 | b | mind.intent | 2026-09-06T23:19:24.481+00:00 | 2336.297 | 2336.325 | 18 | - | r403791276788 |
| 28 | b | mind.intent | 2026-09-06T23:19:26.998+00:00 | 2516.4 | 2516.438 | 18 | - | r403791276788 |
| 29 | a | turn | 2026-09-06T23:19:27.888+00:00 | 1718.117 | 8508.534 | 30 | 4.4 | r403791276788 |
| 30 | embed | recall.write | 2026-09-06T23:19:27.919+00:00 | None | 22.9 | 1 | - | r403791276788 |
| 31 | embed | recall | 2026-09-06T23:19:27.924+00:00 | None | 30.978 | 1 | - | r403791276788 |
| 32 | embed | recall.write | 2026-09-06T23:19:27.938+00:00 | None | 46.063 | 1 | - | r403791276788 |
| 33 | a | turn | 2026-09-06T23:19:32.722+00:00 | 1126.687 | 4790.201 | None | - | r403791276788 |
| 34 | b | mind.intent | 2026-09-06T23:19:34.828+00:00 | 4966.219 | 4966.251 | 34 | - | r403791276788 |
| 35 | a | appraiser | 2026-09-06T23:19:39.857+00:00 | None | 10001.143 | None | - | r403791276788 |
| 36 | a | turn | 2026-09-06T23:19:40.964+00:00 | 1647.952 | 4239.079 | 12 | 4.6 | r403791276788 |
| 37 | embed | recall.write | 2026-09-06T23:19:40.995+00:00 | None | 27.12 | 1 | - | r403791276788 |
| 38 | a | history_summary | 2026-09-06T23:19:57.895+00:00 | None | 30001.126 | None | - | r403791276788 |
| 39 | a | appraiser | 2026-09-06T23:19:58.030+00:00 | 8170.142 | 8170.184 | 45 | - | r982b40944573 |
| 40 | embed | recall.write | 2026-09-06T23:20:07.313+00:00 | None | 20.694 | 1 | - | r982b40944573 |
| 41 | embed | recall | 2026-09-06T23:20:07.315+00:00 | None | 23.955 | 1 | - | r982b40944573 |
| 42 | a | turn | 2026-09-06T23:20:12.531+00:00 | 1755.858 | 5208.376 | None | - | r982b40944573 |
| 43 | b | mind.intent | 2026-09-06T23:20:14.388+00:00 | 4518.377 | 4518.397 | 37 | - | no |
| 44 | a | turn | 2026-09-06T23:20:25.150+00:00 | 1715.808 | 8617.132 | 31 | 4.5 | rbb235b0787c5 |
| 45 | embed | recall.write | 2026-09-06T23:20:25.193+00:00 | None | 39.313 | 1 | - | rbb235b0787c5 |
| 46 | a | history_summary | 2026-09-06T23:20:27.905+00:00 | None | 30002.687 | None | - | r982b40944573 |
| 47 | a | appraiser | 2026-09-06T23:20:28.337+00:00 | 8471.344 | 8471.39 | 43 | - | rbb235b0787c5 |
| 48 | a | history_summary | 2026-09-06T23:20:57.910+00:00 | None | 30004.333 | None | - | rbb235b0787c5 |
| 49 | embed | recall.write | 2026-09-06T23:20:59.067+00:00 | None | 7.196 | 1 | - | no |
| 50 | b | mind.intent | 2026-09-06T23:21:02.099+00:00 | 2218.447 | 2218.487 | 18 | - | no |
| 51 | a | turn | 2026-09-06T23:21:02.582+00:00 | 583.296 | 3524.318 | None | - | no |
| 52 | a | turn | 2026-09-06T23:21:05.150+00:00 | 1188.31 | 1765.888 | 4 | 6.9 | rbd1f78b35e7f |
| 53 | embed | recall.write | 2026-09-06T23:21:05.183+00:00 | None | 29.6 | 1 | - | rbd1f78b35e7f |
| 54 | embed | recall.write | 2026-09-06T23:21:05.195+00:00 | None | 13.403 | 1 | - | rbd1f78b35e7f |
| 55 | a | turn | 2026-09-06T23:21:09.068+00:00 | 1381.765 | 3889.104 | None | - | rbd1f78b35e7f |
| 56 | b | mind.intent | 2026-09-06T23:21:13.438+00:00 | 3554.791 | 3554.807 | 20 | - | no |
| 57 | a | turn | 2026-09-06T23:21:15.689+00:00 | 1130.948 | 2618.054 | 13 | 8.7 | no |
| 58 | embed | recall.write | 2026-09-06T23:21:15.723+00:00 | None | 29.638 | 1 | - | no |
| 59 | a | appraiser | 2026-09-06T23:21:19.273+00:00 | 9397.651 | 9397.7 | 40 | - | r97f4bb2b76bc |
| 60 | a | appraiser | 2026-09-06T23:21:26.040+00:00 | 6162.354 | 6162.369 | 40 | - | r97f4bb2b76bc |
| 61 | embed | recall.write | 2026-09-06T23:21:26.123+00:00 | None | 22.571 | 1 | - | r97f4bb2b76bc |
| 62 | embed | recall | 2026-09-06T23:21:26.126+00:00 | None | 25.459 | 1 | - | r97f4bb2b76bc |
| 63 | a | turn | 2026-09-06T23:21:30.536+00:00 | 1471.726 | 4403.733 | None | - | r97f4bb2b76bc |
| 64 | b | mind.intent | 2026-09-06T23:21:33.560+00:00 | 3676.246 | 3676.296 | 20 | - | r97f4bb2b76bc |
| 65 | a | history_summary | 2026-09-06T23:21:35.183+00:00 | None | 30002.159 | None | - | rbd1f78b35e7f |
| 66 | a | turn | 2026-09-06T23:21:41.125+00:00 | 1330.931 | 6587.874 | 28 | 5.3 | r5cb4d200ea14 |
| 67 | embed | recall.write | 2026-09-06T23:21:41.168+00:00 | None | 39.424 | 1 | - | r5cb4d200ea14 |
| 68 | a | appraiser | 2026-09-06T23:21:47.998+00:00 | 8116.57 | 8116.603 | 43 | - | r5cb4d200ea14 |
| 69 | a | history_summary | 2026-09-06T23:22:05.187+00:00 | None | 30002.238 | None | - | r5cb4d200ea14 |
| 70 | a | warm | 2026-09-06T23:22:07.620+00:00 | 1794.357 | 1999.033 | 3 | 14.7 | no |
| 71 | embed | recall.write | 2026-09-06T23:22:17.981+00:00 | None | 24.932 | 1 | - | no |
| 72 | embed | recall | 2026-09-06T23:22:17.983+00:00 | None | 27.183 | 1 | - | no |
| 73 | a | turn | 2026-09-06T23:22:21.100+00:00 | 657.086 | 3109.447 | None | - | no |
| 74 | b | mind.intent | 2026-09-06T23:22:22.097+00:00 | 2204.196 | 2204.211 | 18 | - | no |
| 75 | a | turn | 2026-09-06T23:22:33.144+00:00 | 1385.851 | 8042.063 | 39 | 5.9 | rbad73c985faa |
| 76 | embed | recall.write | 2026-09-06T23:22:33.193+00:00 | None | 44.457 | 1 | - | rbad73c985faa |
| 77 | a | history_summary | 2026-09-06T23:22:37.623+00:00 | None | 30001.806 | None | - | rbad73c985faa |
| 78 | a | appraiser | 2026-09-06T23:22:37.828+00:00 | 7936.844 | 7936.873 | 42 | - | rbad73c985faa |
| 79 | embed | recall | 2026-09-06T23:22:56.108+00:00 | None | 7.721 | 1 | - | no |
| 80 | embed | recall.write | 2026-09-06T23:22:56.112+00:00 | None | 11.774 | 1 | - | no |
| 81 | a | turn | 2026-09-06T23:23:00.544+00:00 | 1573.988 | 4433.135 | None | - | no |
| 82 | b | mind.intent | 2026-09-06T23:23:01.534+00:00 | 1632.369 | 1632.408 | 18 | - | no |
| 83 | a | turn | 2026-09-06T23:23:08.407+00:00 | 1032.352 | 6252.106 | 29 | 5.6 | r0ab3669bbbe2 |
| 84 | embed | recall.write | 2026-09-06T23:23:08.455+00:00 | None | 43.3 | 1 | - | r0ab3669bbbe2 |
| 85 | a | appraiser | 2026-09-06T23:23:18.961+00:00 | 9062.225 | 9062.265 | 47 | - | r0ab3669bbbe2 |
| 86 | a | history_summary | 2026-09-06T23:23:38.415+00:00 | None | 30001.978 | None | - | r0ab3669bbbe2 |
| 87 | embed | recall | 2026-09-06T23:23:40.597+00:00 | None | 7.704 | 1 | - | no |
| 88 | embed | recall.write | 2026-09-06T23:23:40.603+00:00 | None | 13.789 | 1 | - | no |
| 89 | a | turn | 2026-09-06T23:23:43.395+00:00 | 514.109 | 2793.597 | None | - | no |
| 90 | a | turn | 2026-09-06T23:23:49.839+00:00 | 1065.5 | 5585.257 | 24 | 5.3 | rc49fef5cc1da |
| 91 | embed | recall.write | 2026-09-06T23:23:49.862+00:00 | None | 16.541 | 1 | - | rc49fef5cc1da |
| 92 | embed | recall | 2026-09-06T23:23:49.870+00:00 | None | 25.857 | 1 | - | rc49fef5cc1da |
| 93 | embed | recall.write | 2026-09-06T23:23:49.887+00:00 | None | 43.864 | 1 | - | rc49fef5cc1da |
| 94 | b | mind.intent | 2026-09-06T23:23:52.170+00:00 | 2261.575 | 2261.594 | 18 | - | rc49fef5cc1da |
| 95 | b | mind.intent | 2026-09-06T23:23:56.874+00:00 | 4703.824 | 4703.84 | 28 | - | rc49fef5cc1da |
| 96 | a | turn | 2026-09-06T23:23:57.150+00:00 | 1918.172 | 7272.059 | None | - | rc49fef5cc1da |
| 97 | a | turn | 2026-09-06T23:24:07.037+00:00 | 1320.976 | 5886.323 | 25 | 5.5 | rc49fef5cc1da |
| 98 | embed | recall.write | 2026-09-06T23:24:07.066+00:00 | None | 24.642 | 1 | - | rc49fef5cc1da |
| 99 | a | appraiser | 2026-09-06T23:24:08.111+00:00 | 8206.005 | 8206.042 | 44 | - | rc49fef5cc1da |
| 100 | a | history_summary | 2026-09-06T23:24:19.847+00:00 | None | 30001.925 | None | - | rc49fef5cc1da |
| 101 | embed | recall | 2026-09-06T23:24:33.897+00:00 | None | 18.699 | 1 | - | r1e9d066abdf3 |
| 102 | embed | recall.write | 2026-09-06T23:24:33.905+00:00 | None | 26.491 | 1 | - | r1e9d066abdf3 |
| 103 | a | turn | 2026-09-06T23:24:38.580+00:00 | 1636.515 | 4676.872 | None | - | r1e9d066abdf3 |
| 104 | b | mind.intent | 2026-09-06T23:24:42.287+00:00 | 2370.792 | 2370.813 | 18 | - | no |
| 105 | a | history_summary | 2026-09-06T23:24:49.849+00:00 | None | 30001.182 | None | - | rc49fef5cc1da |
| 106 | a | turn | 2026-09-06T23:24:51.377+00:00 | 1578.994 | 8786.541 | 42 | 5.8 | ra7260cb18f1a |
| 107 | embed | recall.write | 2026-09-06T23:24:51.433+00:00 | None | 52.939 | 1 | 18.9 | ra7260cb18f1a |
| 108 | a | appraiser | 2026-09-06T23:24:59.468+00:00 | 9555.041 | 9555.091 | 46 | - | ra7260cb18f1a |
| 109 | a | history_summary | 2026-09-06T23:25:21.382+00:00 | None | 30001.456 | None | - | ra7260cb18f1a |
| 110 | embed | recall | 2026-09-06T23:25:27.675+00:00 | None | 10.389 | 1 | - | no |
| 111 | embed | recall.write | 2026-09-06T23:25:27.684+00:00 | None | 18.301 | 1 | - | no |
| 112 | b | mind.intent | 2026-09-06T23:25:31.526+00:00 | 1598.011 | 1598.042 | 13 | - | no |
| 113 | a | turn | 2026-09-06T23:25:31.531+00:00 | 673.598 | 3849.338 | None | - | no |
| 114 | a | turn | 2026-09-06T23:25:36.155+00:00 | 1354.802 | 3767.253 | 12 | 5.0 | no |
| 115 | embed | recall.write | 2026-09-06T23:25:36.190+00:00 | None | 31.09 | 1 | - | no |
| 116 | a | appraiser | 2026-09-06T23:25:48.258+00:00 | 8336.968 | 8336.989 | 45 | - | no |

# `t21b7` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T16:08:54+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 27 | 38 | 11 |
| `absent` | 27 | 38 | 11 |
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
| `holds` (times taken) | 0 | 9 |
| `releases` | 0 | 9 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 78 |
| `held_by` | `{}` | `{"mind_appraise": 38, "mind_residents:intents": 38, "mind_predict": 2}` |
| `total_hold_s` | 0.0 | 375.128 |
| `last_hold_s` | None | 49.179 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T16:08:00.888Z", "state": "absent"}`.

Window: `2026-09-07T16:00:51Z` .. `2026-09-07T16:08:53Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 87 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 18 | 11.1 | 11.3 | 8.0 | 94.0 | 7.7 |
| Tier A, not under TTS | 20 | 12.8 | 17.8 | 10.6 | 39.0 | 1.9 |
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
| 1 | embed | recall | 2026-09-07T16:00:55.577+00:00 | None | 8.49 | 1 | - | no |
| 2 | embed | recall.write | 2026-09-07T16:00:55.585+00:00 | None | 16.841 | 1 | - | no |
| 3 | a | turn | 2026-09-07T16:00:56.611+00:00 | 315.545 | 1027.475 | None | - | no |
| 4 | a | turn | 2026-09-07T16:01:04.810+00:00 | 321.209 | 7693.33 | 83 | 11.3 | r6fad46ab2ba2 |
| 5 | embed | recall.write | 2026-09-07T16:01:04.888+00:00 | None | 71.828 | 1 | 13.9 | r6fad46ab2ba2 |
| 6 | a | warm | 2026-09-07T16:01:18.307+00:00 | 1838.879 | 2007.831 | 3 | 17.8 | no |
| 7 | b | mind.intent | 2026-09-07T16:01:21.774+00:00 | 967.559 | 967.576 | 18 | - | no |
| 8 | embed | recall | 2026-09-07T16:01:27.328+00:00 | None | 8.012 | 1 | - | no |
| 9 | embed | recall.write | 2026-09-07T16:01:27.339+00:00 | None | 18.878 | 1 | - | no |
| 10 | a | turn | 2026-09-07T16:01:29.453+00:00 | 321.766 | 2118.597 | None | - | no |
| 11 | a | turn | 2026-09-07T16:01:37.430+00:00 | 323.809 | 7446.975 | 80 | 11.2 | r548db2b200eb |
| 12 | embed | recall.write | 2026-09-07T16:01:37.473+00:00 | None | 28.339 | 1 | - | r548db2b200eb |
| 13 | embed | recall | 2026-09-07T16:01:37.475+00:00 | None | 30.632 | 1 | - | r548db2b200eb |
| 14 | embed | recall.write | 2026-09-07T16:01:37.490+00:00 | None | 47.081 | 1 | - | r548db2b200eb |
| 15 | a | turn | 2026-09-07T16:01:40.891+00:00 | 1244.96 | 3405.103 | None | - | r548db2b200eb |
| 16 | a | turn | 2026-09-07T16:01:57.662+00:00 | 384.408 | 13013.761 | 141 | 11.2 | r548db2b200eb |
| 17 | embed | recall.write | 2026-09-07T16:01:57.757+00:00 | None | 88.568 | 1 | 11.3 | rfc927227e940 |
| 18 | embed | recall.write | 2026-09-07T16:02:06.698+00:00 | None | 6.641 | 1 | - | rfc927227e940 |
| 19 | embed | recall | 2026-09-07T16:02:06.707+00:00 | None | 15.933 | 1 | - | rfc927227e940 |
| 20 | a | turn | 2026-09-07T16:02:13.614+00:00 | None | 6902.068 | 55 | 8.0 | rfc927227e940 |
| 21 | a | turn | 2026-09-07T16:02:21.021+00:00 | 729.854 | 6347.894 | 63 | 11.2 | rfc927227e940 |
| 22 | a | turn | 2026-09-07T16:02:27.084+00:00 | None | 5247.102 | 47 | 9.0 | rfc927227e940 |
| 23 | a | turn | 2026-09-07T16:02:40.032+00:00 | 310.723 | 10209.709 | 110 | 11.1 | r4733c75f5116 |
| 24 | embed | recall.write | 2026-09-07T16:02:40.093+00:00 | None | 48.117 | 1 | - | r4733c75f5116 |
| 25 | a | warm | 2026-09-07T16:02:57.140+00:00 | 1970.263 | 2594.205 | 8 | 12.8 | no |
| 26 | b | mind.intent | 2026-09-07T16:03:01.794+00:00 | 962.433 | 962.458 | 18 | - | no |
| 27 | b | mind.intent | 2026-09-07T16:03:03.344+00:00 | 1550.102 | 1550.125 | 29 | - | no |
| 28 | embed | recall.write | 2026-09-07T16:03:04.910+00:00 | None | 4.564 | 1 | - | no |
| 29 | b | mind.intent | 2026-09-07T16:03:05.110+00:00 | 1764.914 | 1764.936 | 33 | - | no |
| 30 | a | turn | 2026-09-07T16:03:08.594+00:00 | None | 3689.699 | 39 | 10.6 | no |
| 31 | a | turn | 2026-09-07T16:03:26.584+00:00 | 489.711 | 15857.062 | 170 | 11.1 | r118773a3d896 |
| 32 | embed | recall.write | 2026-09-07T16:03:26.628+00:00 | None | 21.935 | 1 | - | r118773a3d896 |
| 33 | embed | recall.write | 2026-09-07T16:03:26.685+00:00 | None | 86.128 | 1 | 11.6 | r118773a3d896 |
| 34 | a | turn | 2026-09-07T16:03:28.939+00:00 | 1254.019 | 2336.61 | None | - | r118773a3d896 |
| 35 | a | turn | 2026-09-07T16:03:35.823+00:00 | 347.948 | 2975.962 | 30 | 11.4 | r118773a3d896 |
| 36 | embed | recall.write | 2026-09-07T16:03:35.858+00:00 | None | 28.601 | 1 | - | r118773a3d896 |
| 37 | a | warm | 2026-09-07T16:04:00.337+00:00 | 2050.596 | 2674.803 | 8 | 12.8 | no |
| 38 | b | mind.intent | 2026-09-07T16:04:01.817+00:00 | 968.255 | 968.311 | 18 | - | no |
| 39 | b | mind.intent | 2026-09-07T16:04:02.913+00:00 | 1095.375 | 1095.419 | 20 | - | no |
| 40 | a | history_summary | 2026-09-07T16:04:03.581+00:00 | 863.181 | 2754.921 | None | - | no |
| 41 | embed | recall | 2026-09-07T16:04:03.606+00:00 | None | 26.195 | 1 | - | no |
| 42 | embed | recall.write | 2026-09-07T16:04:03.621+00:00 | None | 41.391 | 1 | - | no |
| 43 | a | turn | 2026-09-07T16:04:06.137+00:00 | 429.668 | 2516.571 | None | - | no |
| 44 | a | turn | 2026-09-07T16:04:18.607+00:00 | 369.282 | 11970.409 | 128 | 11.0 | r5a905b46cb30 |
| 45 | embed | recall.write | 2026-09-07T16:04:18.711+00:00 | None | 76.601 | 1 | 13.1 | r5a905b46cb30 |
| 46 | b | mind.intent | 2026-09-07T16:04:41.925+00:00 | 1068.19 | 1068.246 | 20 | - | no |
| 47 | a | history_summary | 2026-09-07T16:04:48.657+00:00 | 259.041 | 10028.583 | None | - | no |
| 48 | embed | recall | 2026-09-07T16:04:48.682+00:00 | None | 26.337 | 1 | - | no |
| 49 | embed | recall.write | 2026-09-07T16:04:48.700+00:00 | None | 43.749 | 1 | - | no |
| 50 | b | mind.intent | 2026-09-07T16:04:51.830+00:00 | 968.463 | 968.499 | 18 | - | no |
| 51 | a | turn | 2026-09-07T16:04:52.279+00:00 | 1395.189 | 3580.704 | None | - | no |
| 52 | a | turn | 2026-09-07T16:05:00.958+00:00 | 490.668 | 8156.394 | 85 | 11.1 | r38a157971706 |
| 53 | embed | recall.write | 2026-09-07T16:05:01.033+00:00 | None | 73.032 | 1 | 13.7 | r38a157971706 |
| 54 | a | history_summary | 2026-09-07T16:05:25.299+00:00 | 256.178 | 4339.699 | None | - | no |
| 55 | embed | recall.write | 2026-09-07T16:05:25.319+00:00 | None | 21.691 | 1 | - | no |
| 56 | embed | recall | 2026-09-07T16:05:25.321+00:00 | None | 24.135 | 1 | - | no |
| 57 | a | turn | 2026-09-07T16:05:27.605+00:00 | 547.561 | 2272.842 | None | - | no |
| 58 | a | turn | 2026-09-07T16:05:37.437+00:00 | 500.078 | 8992.991 | 94 | 11.1 | r81ce5c5821d1 |
| 59 | embed | recall.write | 2026-09-07T16:05:37.489+00:00 | None | 45.143 | 1 | - | r81ce5c5821d1 |
| 60 | b | mind.intent | 2026-09-07T16:05:51.829+00:00 | 963.514 | 963.535 | 18 | - | no |
| 61 | a | history_summary | 2026-09-07T16:05:59.423+00:00 | 257.279 | 1983.986 | None | - | no |
| 62 | embed | recall.write | 2026-09-07T16:05:59.445+00:00 | None | 22.838 | 1 | - | no |
| 63 | embed | recall | 2026-09-07T16:05:59.446+00:00 | None | 25.018 | 1 | - | no |
| 64 | a | turn | 2026-09-07T16:06:01.993+00:00 | 622.807 | 2536.562 | None | - | no |
| 65 | a | turn | 2026-09-07T16:06:19.995+00:00 | 583.024 | 17487.541 | 186 | 11.0 | re0fc59e37c31 |
| 66 | embed | recall | 2026-09-07T16:06:20.029+00:00 | None | 24.901 | 1 | - | re0fc59e37c31 |
| 67 | embed | recall.write | 2026-09-07T16:06:20.046+00:00 | None | 41.401 | 1 | - | re0fc59e37c31 |
| 68 | embed | recall.write | 2026-09-07T16:06:20.082+00:00 | None | 79.422 | 1 | 12.6 | re0fc59e37c31 |
| 69 | a | turn | 2026-09-07T16:06:22.880+00:00 | 835.352 | 2836.334 | None | - | re0fc59e37c31 |
| 70 | a | turn | 2026-09-07T16:06:33.459+00:00 | 816.483 | 9316.029 | 94 | 11.1 | re0fc59e37c31 |
| 71 | embed | recall.write | 2026-09-07T16:06:33.515+00:00 | None | 46.272 | 1 | - | re0fc59e37c31 |
| 72 | b | mind.intent | 2026-09-07T16:07:11.850+00:00 | 963.802 | 963.855 | 18 | - | no |
| 73 | b | mind.intent | 2026-09-07T16:07:13.348+00:00 | 1497.251 | 1497.3 | 28 | - | no |
| 74 | a | history_summary | 2026-09-07T16:07:16.366+00:00 | 256.243 | 7901.972 | None | - | no |
| 75 | embed | recall.write | 2026-09-07T16:07:16.389+00:00 | None | 23.173 | 1 | - | no |
| 76 | embed | recall | 2026-09-07T16:07:16.390+00:00 | None | 24.865 | 1 | - | no |
| 77 | a | turn | 2026-09-07T16:07:19.072+00:00 | 852.961 | 2669.289 | None | - | no |
| 78 | a | turn | 2026-09-07T16:07:31.327+00:00 | 794.945 | 11759.657 | 121 | 11.0 | r8c102c34e05f |
| 79 | embed | recall.write | 2026-09-07T16:07:31.413+00:00 | None | 82.469 | 1 | 12.1 | r8c102c34e05f |
| 80 | b | mind.intent | 2026-09-07T16:07:51.867+00:00 | 970.835 | 970.892 | 18 | - | no |
| 81 | a | history_summary | 2026-09-07T16:08:02.307+00:00 | 260.142 | 10978.953 | None | - | no |
| 82 | embed | recall.write | 2026-09-07T16:08:02.332+00:00 | None | 25.327 | 1 | - | no |
| 83 | embed | recall | 2026-09-07T16:08:02.334+00:00 | None | 27.614 | 1 | - | no |
| 84 | a | turn | 2026-09-07T16:08:05.269+00:00 | 917.061 | 2920.145 | None | - | no |
| 85 | a | turn | 2026-09-07T16:08:25.226+00:00 | 880.785 | 19459.665 | 204 | 11.0 | no |
| 86 | a | turn | 2026-09-07T16:08:36.951+00:00 | 279.831 | 11718.787 | 126 | 11.0 | no |
| 87 | embed | recall.write | 2026-09-07T16:08:37.042+00:00 | None | 83.345 | 1 | 12.0 | no |

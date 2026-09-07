# `f6-abort` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partF6/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T02:44:20+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 4 | 6 | 2 |
| `absent` | 4 | 4 | 0 |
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
| `active` | False | True |
| `holds` (times taken) | 10 | 29 |
| `releases` | 10 | 28 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 6 | 60 |
| `held_by` | `{"mind_appraise": 3, "mind_residents:intents": 3}` | `{"mind_appraise": 30, "mind_residents:intents": 30}` |
| `total_hold_s` | 28.317 | 278.896 |
| `last_hold_s` | 0.428 | 26.747 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T02:39:19.585Z", "state": "absent"}`.

Window: `2026-09-07T02:39:28Z` .. `2026-09-07T02:44:18Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

13 audio window(s) from `turn_marks`; 96 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 20 | 5.9 | 7.5 | 5.0 | 48.0 | 4.7 |
| Tier A, not under TTS | 22 | 9.7 | 10.9 | 4.7 | 24.0 | 2.6 |
| Tier A, the appraiser only | 2 | - | - | - | - | 7.8 |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 6 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | a | history_summary | 2026-09-07T02:39:31.809+00:00 | None | 7561.1 | None | - | r0cb3018fc176 |
| 2 | a | turn | 2026-09-07T02:39:34.641+00:00 | 957.821 | 4308.172 | 25 | 7.5 | r0cb3018fc176 |
| 3 | embed | recall | 2026-09-07T02:39:34.666+00:00 | None | 19.134 | 1 | - | no |
| 4 | embed | recall.write | 2026-09-07T02:39:34.676+00:00 | None | 28.925 | 1 | - | no |
| 5 | embed | recall.write | 2026-09-07T02:39:34.681+00:00 | None | 35.949 | 1 | - | no |
| 6 | a | turn | 2026-09-07T02:39:37.499+00:00 | 977.558 | 2824.549 | None | - | no |
| 7 | a | turn | 2026-09-07T02:39:43.082+00:00 | 477.553 | 1582.163 | 12 | 10.9 | no |
| 8 | embed | recall | 2026-09-07T02:39:43.119+00:00 | None | 30.541 | 1 | - | no |
| 9 | embed | recall.write | 2026-09-07T02:39:43.130+00:00 | None | 42.866 | 1 | - | no |
| 10 | embed | recall.write | 2026-09-07T02:39:43.131+00:00 | None | 41.472 | 1 | - | no |
| 11 | a | turn | 2026-09-07T02:39:44.760+00:00 | 515.072 | 1631.383 | None | - | no |
| 12 | a | turn | 2026-09-07T02:39:45.971+00:00 | None | 401.929 | None | - | r09b249a6dd69 |
| 13 | embed | recall.write | 2026-09-07T02:39:45.986+00:00 | None | 10.347 | 1 | - | no |
| 14 | embed | recall.write | 2026-09-07T02:39:45.988+00:00 | None | 8.756 | 1 | - | no |
| 15 | a | turn | 2026-09-07T02:39:51.166+00:00 | 2112.273 | 5187.836 | None | - | no |
| 16 | a | history_summary | 2026-09-07T02:39:52.065+00:00 | None | 5252.758 | None | - | no |
| 17 | embed | recall.write | 2026-09-07T02:39:54.052+00:00 | None | 22.038 | 1 | - | no |
| 18 | embed | recall | 2026-09-07T02:39:54.054+00:00 | None | 23.321 | 1 | - | no |
| 19 | embed | recall.write | 2026-09-07T02:39:54.061+00:00 | None | 29.92 | 1 | - | no |
| 20 | a | turn | 2026-09-07T02:39:59.305+00:00 | 1088.831 | 5245.269 | None | - | no |
| 21 | a | history_summary | 2026-09-07T02:40:04.515+00:00 | None | 7448.015 | None | - | r41fea10e98fa |
| 22 | a | turn | 2026-09-07T02:40:09.060+00:00 | 1424.059 | 6169.851 | 27 | 5.7 | r41fea10e98fa |
| 23 | embed | recall.write | 2026-09-07T02:40:09.093+00:00 | None | 25.799 | 1 | - | r41fea10e98fa |
| 24 | embed | recall | 2026-09-07T02:40:09.095+00:00 | None | 28.405 | 1 | - | r41fea10e98fa |
| 25 | embed | recall.write | 2026-09-07T02:40:09.112+00:00 | None | 47.025 | 1 | - | r41fea10e98fa |
| 26 | a | turn | 2026-09-07T02:40:11.940+00:00 | 1260.205 | 2832.052 | None | - | r41fea10e98fa |
| 27 | a | turn | 2026-09-07T02:40:18.814+00:00 | 1274.058 | 2872.63 | 12 | 7.5 | r41fea10e98fa |
| 28 | embed | recall.write | 2026-09-07T02:40:18.845+00:00 | None | 25.646 | 1 | - | r41fea10e98fa |
| 29 | b | mind.intent | 2026-09-07T02:40:31.899+00:00 | 2294.577 | 2294.595 | 18 | - | no |
| 30 | b | mind.intent | 2026-09-07T02:40:34.266+00:00 | 2366.675 | 2366.705 | 18 | - | no |
| 31 | b | mind.intent | 2026-09-07T02:40:36.566+00:00 | 2298.802 | 2298.86 | 18 | - | no |
| 32 | a | history_summary | 2026-09-07T02:40:37.411+00:00 | None | 7889.817 | None | - | no |
| 33 | a | appraiser | 2026-09-07T02:40:37.411+00:00 | None | 7811.185 | None | - | no |
| 34 | embed | recall.write | 2026-09-07T02:40:37.424+00:00 | None | 14.884 | 1 | - | no |
| 35 | a | turn | 2026-09-07T02:40:38.669+00:00 | 635.312 | 1261.839 | None | - | no |
| 36 | a | turn | 2026-09-07T02:40:48.641+00:00 | 970.014 | 9151.987 | 72 | 8.8 | reeab87404bd2 |
| 37 | embed | recall | 2026-09-07T02:40:48.669+00:00 | None | 22.308 | 1 | - | no |
| 38 | embed | recall.write | 2026-09-07T02:40:48.679+00:00 | None | 31.237 | 1 | - | no |
| 39 | embed | recall.write | 2026-09-07T02:40:48.684+00:00 | None | 38.426 | 1 | - | no |
| 40 | a | turn | 2026-09-07T02:40:51.180+00:00 | 657.934 | 2502.878 | None | - | no |
| 41 | a | turn | 2026-09-07T02:41:02.020+00:00 | 1292.004 | 10032.286 | 51 | 5.8 | r87a25784e4aa |
| 42 | embed | recall | 2026-09-07T02:41:02.048+00:00 | None | 23.071 | 1 | - | r87a25784e4aa |
| 43 | embed | recall.write | 2026-09-07T02:41:02.058+00:00 | None | 32.349 | 1 | - | r87a25784e4aa |
| 44 | embed | recall.write | 2026-09-07T02:41:02.060+00:00 | None | 35.44 | 1 | - | r87a25784e4aa |
| 45 | a | turn | 2026-09-07T02:41:05.004+00:00 | 1539.467 | 2947.588 | None | - | r87a25784e4aa |
| 46 | a | turn | 2026-09-07T02:41:20.453+00:00 | 1429.589 | 11446.911 | 57 | 5.7 | r87a25784e4aa |
| 47 | embed | recall.write | 2026-09-07T02:41:20.487+00:00 | None | 29.312 | 1 | - | r0abf8c0de232 |
| 48 | embed | recall.write | 2026-09-07T02:41:25.371+00:00 | None | 12.47 | 1 | - | r0abf8c0de232 |
| 49 | embed | recall | 2026-09-07T02:41:25.373+00:00 | None | 14.841 | 1 | - | r0abf8c0de232 |
| 50 | a | turn | 2026-09-07T02:41:30.074+00:00 | 1747.403 | 4694.471 | None | - | r0abf8c0de232 |
| 51 | a | turn | 2026-09-07T02:41:39.488+00:00 | 1764.691 | 7611.334 | 29 | 5.0 | r47eeab9ad5d1 |
| 52 | embed | recall.write | 2026-09-07T02:41:39.518+00:00 | None | 23.988 | 1 | - | r47eeab9ad5d1 |
| 53 | embed | recall | 2026-09-07T02:41:39.521+00:00 | None | 27.401 | 1 | - | r47eeab9ad5d1 |
| 54 | embed | recall.write | 2026-09-07T02:41:39.534+00:00 | None | 41.211 | 1 | - | r47eeab9ad5d1 |
| 55 | a | turn | 2026-09-07T02:41:45.059+00:00 | 1871.871 | 5527.418 | None | - | r47eeab9ad5d1 |
| 56 | a | turn | 2026-09-07T02:41:56.831+00:00 | 1841.087 | 9918.345 | 48 | 5.9 | r47eeab9ad5d1 |
| 57 | embed | recall.write | 2026-09-07T02:41:56.890+00:00 | None | 55.138 | 1 | 18.1 | r47eeab9ad5d1 |
| 58 | a | history_summary | 2026-09-07T02:42:04.009+00:00 | None | 1583.167 | None | - | no |
| 59 | embed | recall | 2026-09-07T02:42:04.025+00:00 | None | 16.637 | 1 | - | no |
| 60 | embed | recall.write | 2026-09-07T02:42:04.039+00:00 | None | 30.193 | 1 | - | no |
| 61 | a | turn | 2026-09-07T02:42:11.317+00:00 | 2036.818 | 7281.264 | None | - | no |
| 62 | a | turn | 2026-09-07T02:42:21.677+00:00 | 1715.06 | 9432.97 | 47 | 6.1 | ree23f33216d2 |
| 63 | embed | recall.write | 2026-09-07T02:42:21.703+00:00 | None | 18.0 | 1 | - | no |
| 64 | embed | recall | 2026-09-07T02:42:21.707+00:00 | None | 23.054 | 1 | - | no |
| 65 | embed | recall.write | 2026-09-07T02:42:21.744+00:00 | None | 61.543 | 1 | 16.2 | no |
| 66 | a | turn | 2026-09-07T02:42:26.108+00:00 | 1772.777 | 4393.519 | None | - | no |
| 67 | b | mind.intent | 2026-09-07T02:42:31.846+00:00 | 2209.722 | 2209.752 | 18 | - | no |
| 68 | b | mind.intent | 2026-09-07T02:42:35.910+00:00 | 4063.33 | 4063.347 | 33 | - | no |
| 69 | a | history_summary | 2026-09-07T02:42:36.202+00:00 | None | 7186.438 | None | - | no |
| 70 | a | appraiser | 2026-09-07T02:42:36.202+00:00 | None | 6581.556 | None | - | no |
| 71 | a | turn | 2026-09-07T02:42:37.262+00:00 | 1992.644 | 7152.568 | 24 | 4.7 | no |
| 72 | embed | recall.write | 2026-09-07T02:42:37.293+00:00 | None | 24.236 | 1 | - | no |
| 73 | embed | recall.write | 2026-09-07T02:42:37.295+00:00 | None | 27.816 | 1 | - | no |
| 74 | embed | recall | 2026-09-07T02:42:37.296+00:00 | None | 27.217 | 1 | - | no |
| 75 | b | mind.intent | 2026-09-07T02:42:38.209+00:00 | 2298.663 | 2298.68 | 18 | - | no |
| 76 | a | turn | 2026-09-07T02:42:39.665+00:00 | 1521.468 | 2361.814 | None | - | no |
| 77 | a | turn | 2026-09-07T02:42:50.220+00:00 | 1953.15 | 9748.075 | 54 | 6.9 | r47cd43051923 |
| 78 | embed | recall.write | 2026-09-07T02:42:50.251+00:00 | None | 24.548 | 1 | - | r47cd43051923 |
| 79 | embed | recall | 2026-09-07T02:42:50.254+00:00 | None | 29.13 | 1 | - | r47cd43051923 |
| 80 | embed | recall.write | 2026-09-07T02:42:50.283+00:00 | None | 58.666 | 1 | 17.0 | r47cd43051923 |
| 81 | a | turn | 2026-09-07T02:42:55.674+00:00 | 2110.706 | 5409.765 | None | - | r47cd43051923 |
| 82 | a | turn | 2026-09-07T02:43:15.347+00:00 | 1914.974 | 18029.61 | 85 | 5.3 | r47cd43051923 |
| 83 | embed | recall.write | 2026-09-07T02:43:15.421+00:00 | None | 70.545 | 1 | 14.2 | r47cd43051923 |
| 84 | embed | recall.write | 2026-09-07T02:43:27.211+00:00 | None | 8.73 | 1 | - | no |
| 85 | a | turn | 2026-09-07T02:43:30.592+00:00 | 2068.248 | 3392.311 | None | - | no |
| 86 | a | turn | 2026-09-07T02:43:33.170+00:00 | None | 1771.189 | None | - | re76effab96b1 |
| 87 | embed | recall.write | 2026-09-07T02:43:33.182+00:00 | None | 8.857 | 1 | - | no |
| 88 | embed | recall.write | 2026-09-07T02:43:33.194+00:00 | None | 18.862 | 1 | - | no |
| 89 | embed | recall | 2026-09-07T02:43:33.198+00:00 | None | 23.418 | 1 | - | no |
| 90 | a | turn | 2026-09-07T02:43:36.555+00:00 | 2960.774 | 3351.162 | None | - | no |
| 91 | a | turn | 2026-09-07T02:43:50.003+00:00 | 188.886 | 9446.626 | 90 | 9.7 | no |
| 92 | embed | recall.write | 2026-09-07T02:43:50.060+00:00 | None | 54.612 | 1 | 18.3 | no |
| 93 | embed | recall.write | 2026-09-07T02:43:50.063+00:00 | None | 54.942 | 1 | 18.2 | no |
| 94 | embed | recall | 2026-09-07T02:43:50.064+00:00 | None | 57.235 | 1 | 17.5 | no |
| 95 | a | history_summary | 2026-09-07T02:43:51.574+00:00 | None | 333.177 | None | - | no |
| 96 | a | turn | 2026-09-07T02:43:53.552+00:00 | 1652.771 | 3478.118 | None | - | no |

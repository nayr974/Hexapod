# `d3-link-ten-turns-quiet` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T02:19:27+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 60 | 65 | 5 |
| `absent` | 60 | 65 | 5 |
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
| `holds` (times taken) | 33 | 49 |
| `releases` | 33 | 49 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 75 | 149 |
| `held_by` | `{"mind_appraise": 38, "mind_residents:intents": 37}` | `{"mind_appraise": 76, "mind_residents:intents": 73}` |
| `total_hold_s` | 342.579 | 694.224 |
| `last_hold_s` | 46.244 | 15.572 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T02:18:01.429Z", "state": "absent"}`.

Window: `2026-09-07T02:12:18Z` .. `2026-09-07T02:19:25Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 111 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 26 | 5.9 | 10.2 | 1.2 | 10.0 | 4.3 |
| Tier A, not under TTS | 24 | 10.8 | 10.9 | 3.4 | 8.0 | 2.0 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 10 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-07T02:12:21.754+00:00 | None | 5.982 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T02:12:21.762+00:00 | None | 14.219 | 1 | - | no |
| 3 | a | turn | 2026-09-07T02:12:23.620+00:00 | 319.2 | 1852.197 | None | - | no |
| 4 | a | turn | 2026-09-07T02:12:38.541+00:00 | 676.522 | 14121.893 | 81 | 6.0 | r28ecf844c528 |
| 5 | embed | recall.write | 2026-09-07T02:12:38.579+00:00 | None | 34.162 | 1 | - | r28ecf844c528 |
| 6 | a | warm | 2026-09-07T02:12:44.694+00:00 | 4358.074 | 5865.744 | 8 | 5.3 | r28ecf844c528 |
| 7 | b | mind.intent | 2026-09-07T02:13:02.340+00:00 | 954.731 | 954.788 | 18 | - | no |
| 8 | embed | recall.write | 2026-09-07T02:13:09.289+00:00 | None | 6.172 | 1 | - | no |
| 9 | embed | recall | 2026-09-07T02:13:09.290+00:00 | None | 7.223 | 1 | - | no |
| 10 | a | turn | 2026-09-07T02:13:11.676+00:00 | 323.098 | 2380.334 | None | - | no |
| 11 | a | turn | 2026-09-07T02:13:32.467+00:00 | 712.814 | 19980.701 | 108 | 5.6 | r3eec46bf3495 |
| 12 | embed | recall | 2026-09-07T02:13:32.494+00:00 | None | 22.043 | 1 | - | r3eec46bf3495 |
| 13 | embed | recall.write | 2026-09-07T02:13:32.502+00:00 | None | 27.838 | 1 | - | r3eec46bf3495 |
| 14 | embed | recall.write | 2026-09-07T02:13:32.523+00:00 | None | 51.106 | 1 | 19.6 | r3eec46bf3495 |
| 15 | a | warm | 2026-09-07T02:13:39.321+00:00 | None | 6575.754 | 8 | 1.2 | r3eec46bf3495 |
| 16 | a | turn | 2026-09-07T02:13:43.571+00:00 | 3746.268 | 11070.2 | None | - | r3eec46bf3495 |
| 17 | a | turn | 2026-09-07T02:14:07.037+00:00 | 919.215 | 22634.43 | 117 | 5.4 | r3eec46bf3495 |
| 18 | embed | recall.write | 2026-09-07T02:14:07.093+00:00 | None | 51.401 | 1 | 19.5 | r3eec46bf3495 |
| 19 | a | warm | 2026-09-07T02:14:13.266+00:00 | 4745.286 | 5883.74 | 8 | 7.0 | r3eec46bf3495 |
| 20 | embed | recall.write | 2026-09-07T02:14:31.256+00:00 | None | 10.246 | 1 | - | no |
| 21 | a | turn | 2026-09-07T02:14:34.996+00:00 | 2744.5 | 3751.401 | None | - | no |
| 22 | a | turn | 2026-09-07T02:14:40.919+00:00 | 738.942 | 1920.935 | None | - | no |
| 23 | embed | recall.write | 2026-09-07T02:14:40.938+00:00 | None | 16.695 | 1 | - | no |
| 24 | embed | recall.write | 2026-09-07T02:14:40.953+00:00 | None | 30.171 | 1 | - | no |
| 25 | embed | recall | 2026-09-07T02:14:40.957+00:00 | None | 33.453 | 1 | - | no |
| 26 | b | mind.intent | 2026-09-07T02:14:43.729+00:00 | 2327.289 | 2327.323 | 18 | - | no |
| 27 | a | warm | 2026-09-07T02:14:48.693+00:00 | 5092.651 | 7431.168 | 8 | 3.4 | no |
| 28 | b | mind.intent | 2026-09-07T02:14:49.136+00:00 | 5406.664 | 5406.701 | 34 | - | no |
| 29 | b | mind.intent | 2026-09-07T02:14:52.589+00:00 | 3451.961 | 3451.995 | 18 | - | no |
| 30 | a | turn | 2026-09-07T02:14:52.843+00:00 | 5049.508 | 11879.497 | None | - | no |
| 31 | a | turn | 2026-09-07T02:14:57.651+00:00 | 777.313 | 2735.87 | 10 | 5.1 | rf97592a0584c |
| 32 | embed | recall.write | 2026-09-07T02:14:57.700+00:00 | None | 22.398 | 1 | - | rf97592a0584c |
| 33 | embed | recall | 2026-09-07T02:14:57.707+00:00 | None | 31.086 | 1 | - | rf97592a0584c |
| 34 | embed | recall.write | 2026-09-07T02:14:57.722+00:00 | None | 47.371 | 1 | - | rf97592a0584c |
| 35 | a | warm | 2026-09-07T02:15:02.416+00:00 | 2897.274 | 4390.026 | 8 | 5.4 | rf97592a0584c |
| 36 | a | turn | 2026-09-07T02:15:04.140+00:00 | 2116.779 | 6420.235 | None | - | rf97592a0584c |
| 37 | a | turn | 2026-09-07T02:15:31.833+00:00 | 798.361 | 24666.665 | 135 | 5.7 | rcb46f54e6ed3 |
| 38 | embed | recall.write | 2026-09-07T02:15:31.887+00:00 | None | 52.384 | 1 | 19.1 | rcb46f54e6ed3 |
| 39 | a | warm | 2026-09-07T02:15:38.444+00:00 | 4749.225 | 6276.851 | 8 | 5.2 | rcb46f54e6ed3 |
| 40 | embed | recall.write | 2026-09-07T02:15:42.292+00:00 | None | 37.118 | 1 | - | no |
| 41 | a | turn | 2026-09-07T02:15:45.011+00:00 | 537.961 | 2758.29 | None | - | no |
| 42 | a | turn | 2026-09-07T02:15:51.596+00:00 | 474.28 | 2583.737 | 21 | 10.0 | no |
| 43 | embed | recall.write | 2026-09-07T02:15:51.624+00:00 | None | 22.88 | 1 | - | no |
| 44 | embed | recall | 2026-09-07T02:15:51.626+00:00 | None | 25.766 | 1 | - | no |
| 45 | embed | recall.write | 2026-09-07T02:15:51.637+00:00 | None | 38.53 | 1 | - | no |
| 46 | a | turn | 2026-09-07T02:15:53.663+00:00 | None | 2028.129 | None | - | no |
| 47 | embed | recall.write | 2026-09-07T02:15:53.689+00:00 | None | 18.684 | 1 | - | no |
| 48 | embed | recall | 2026-09-07T02:15:53.692+00:00 | None | 21.882 | 1 | - | no |
| 49 | a | turn | 2026-09-07T02:15:56.455+00:00 | 643.241 | 2755.364 | None | - | no |
| 50 | a | turn | 2026-09-07T02:16:00.655+00:00 | None | 197.522 | None | - | no |
| 51 | embed | recall.write | 2026-09-07T02:16:00.690+00:00 | None | 30.102 | 1 | - | no |
| 52 | embed | recall.write | 2026-09-07T02:16:00.692+00:00 | None | 30.121 | 1 | - | no |
| 53 | embed | recall | 2026-09-07T02:16:00.693+00:00 | None | 31.543 | 1 | - | no |
| 54 | b | mind.intent | 2026-09-07T02:16:05.674+00:00 | 4253.79 | 4253.827 | 35 | - | no |
| 55 | a | turn | 2026-09-07T02:16:07.607+00:00 | 728.861 | 6902.602 | None | - | no |
| 56 | b | mind.intent | 2026-09-07T02:16:10.202+00:00 | 4527.807 | 4527.826 | 37 | - | no |
| 57 | b | mind.intent | 2026-09-07T02:16:12.483+00:00 | 2280.0 | 2280.024 | 18 | - | no |
| 58 | a | history_summary | 2026-09-07T02:16:12.915+00:00 | 24467.692 | 24467.735 | 156 | - | no |
| 59 | a | warm | 2026-09-07T02:16:15.271+00:00 | 1269.37 | 2011.333 | 8 | 10.8 | no |
| 60 | a | turn | 2026-09-07T02:16:21.495+00:00 | 1101.52 | 9887.066 | 78 | 8.9 | no |
| 61 | embed | recall.write | 2026-09-07T02:16:21.537+00:00 | None | 36.969 | 1 | - | no |
| 62 | embed | recall | 2026-09-07T02:16:21.556+00:00 | None | 56.329 | 1 | 17.8 | no |
| 63 | embed | recall.write | 2026-09-07T02:16:21.579+00:00 | None | 81.134 | 1 | 12.3 | no |
| 64 | a | warm | 2026-09-07T02:16:24.749+00:00 | 2261.843 | 2999.839 | 8 | 10.8 | no |
| 65 | a | turn | 2026-09-07T02:16:26.148+00:00 | 1762.675 | 4574.323 | None | - | no |
| 66 | a | turn | 2026-09-07T02:16:44.696+00:00 | 940.617 | 17714.17 | 101 | 6.0 | r12ad4e45c743 |
| 67 | embed | recall.write | 2026-09-07T02:16:44.747+00:00 | None | 44.935 | 1 | - | r12ad4e45c743 |
| 68 | a | warm | 2026-09-07T02:16:49.290+00:00 | 3519.972 | 4304.091 | 8 | 10.2 | r12ad4e45c743 |
| 69 | embed | recall.write | 2026-09-07T02:16:58.826+00:00 | None | 11.465 | 1 | - | no |
| 70 | embed | recall | 2026-09-07T02:16:58.833+00:00 | None | 18.301 | 1 | - | no |
| 71 | a | turn | 2026-09-07T02:17:01.484+00:00 | 294.613 | 2644.932 | None | - | no |
| 72 | a | turn | 2026-09-07T02:17:12.568+00:00 | 578.308 | 10276.189 | 57 | 5.9 | r5dd4e35632b1 |
| 73 | embed | recall.write | 2026-09-07T02:17:12.591+00:00 | None | 16.081 | 1 | - | r5dd4e35632b1 |
| 74 | embed | recall | 2026-09-07T02:17:12.593+00:00 | None | 18.695 | 1 | - | r5dd4e35632b1 |
| 75 | embed | recall.write | 2026-09-07T02:17:12.636+00:00 | None | 63.348 | 1 | 15.8 | r5dd4e35632b1 |
| 76 | a | turn | 2026-09-07T02:17:17.186+00:00 | 4347.914 | 4580.906 | None | - | r5dd4e35632b1 |
| 77 | a | warm | 2026-09-07T02:17:17.308+00:00 | 4176.399 | 4406.181 | 3 | 13.1 | r5dd4e35632b1 |
| 78 | a | turn | 2026-09-07T02:17:32.130+00:00 | 745.231 | 10941.186 | 60 | 5.9 | r5dd4e35632b1 |
| 79 | embed | recall.write | 2026-09-07T02:17:32.168+00:00 | None | 32.922 | 1 | - | r5dd4e35632b1 |
| 80 | a | warm | 2026-09-07T02:17:35.663+00:00 | 2992.032 | 3217.522 | 3 | 13.3 | r5dd4e35632b1 |
| 81 | b | mind.intent | 2026-09-07T02:18:02.394+00:00 | 960.064 | 960.144 | 18 | - | no |
| 82 | embed | recall.write | 2026-09-07T02:18:02.464+00:00 | None | 10.788 | 1 | - | no |
| 83 | embed | recall | 2026-09-07T02:18:02.469+00:00 | None | 16.532 | 1 | - | no |
| 84 | b | mind.intent | 2026-09-07T02:18:04.494+00:00 | 2098.208 | 2098.286 | 18 | - | no |
| 85 | a | turn | 2026-09-07T02:18:06.921+00:00 | 613.263 | 4443.735 | None | - | no |
| 86 | b | mind.intent | 2026-09-07T02:18:07.036+00:00 | 2541.359 | 2541.422 | 20 | - | no |
| 87 | a | turn | 2026-09-07T02:18:12.195+00:00 | 357.927 | 1271.465 | 10 | 10.9 | no |
| 88 | embed | recall.write | 2026-09-07T02:18:12.231+00:00 | None | 27.832 | 1 | - | no |
| 89 | embed | recall | 2026-09-07T02:18:12.234+00:00 | None | 32.359 | 1 | - | no |
| 90 | embed | recall.write | 2026-09-07T02:18:12.246+00:00 | None | 45.926 | 1 | - | no |
| 91 | a | warm | 2026-09-07T02:18:15.488+00:00 | 2190.657 | 2929.569 | 8 | 10.8 | no |
| 92 | a | turn | 2026-09-07T02:18:16.904+00:00 | 2390.557 | 4659.641 | None | - | no |
| 93 | a | turn | 2026-09-07T02:18:26.082+00:00 | 740.176 | 8370.091 | 49 | 6.4 | r3064382dfe04 |
| 94 | embed | recall.write | 2026-09-07T02:18:26.109+00:00 | None | 19.816 | 1 | - | r3064382dfe04 |
| 95 | embed | recall | 2026-09-07T02:18:26.110+00:00 | None | 22.093 | 1 | - | r3064382dfe04 |
| 96 | embed | recall.write | 2026-09-07T02:18:26.147+00:00 | None | 59.542 | 1 | 16.8 | r3064382dfe04 |
| 97 | a | warm | 2026-09-07T02:18:33.195+00:00 | 5151.316 | 6725.282 | 8 | 5.1 | r3064382dfe04 |
| 98 | a | turn | 2026-09-07T02:18:35.805+00:00 | 3922.106 | 9684.076 | None | - | r3064382dfe04 |
| 99 | a | turn | 2026-09-07T02:18:52.214+00:00 | 909.636 | 12406.626 | 72 | 6.3 | r3064382dfe04 |
| 100 | embed | recall.write | 2026-09-07T02:18:52.251+00:00 | None | 32.703 | 1 | - | r862c87a3d863 |
| 101 | a | warm | 2026-09-07T02:18:57.146+00:00 | 3801.235 | 4587.82 | 8 | 10.2 | r862c87a3d863 |
| 102 | embed | recall.write | 2026-09-07T02:19:04.847+00:00 | None | 8.373 | 1 | - | no |
| 103 | a | turn | 2026-09-07T02:19:06.706+00:00 | None | 1869.013 | None | - | no |
| 104 | embed | recall.write | 2026-09-07T02:19:06.722+00:00 | None | 8.521 | 1 | - | no |
| 105 | a | turn | 2026-09-07T02:19:10.318+00:00 | 1919.01 | 3606.425 | None | - | no |
| 106 | a | turn | 2026-09-07T02:19:15.531+00:00 | 946.829 | 1621.954 | 4 | 5.9 | r760b39104245 |
| 107 | embed | recall.write | 2026-09-07T02:19:15.554+00:00 | None | 18.342 | 1 | - | r760b39104245 |
| 108 | embed | recall | 2026-09-07T02:19:18.586+00:00 | None | 21.203 | 1 | - | r760b39104245 |
| 109 | embed | recall.write | 2026-09-07T02:19:18.596+00:00 | None | 30.977 | 1 | - | r760b39104245 |
| 110 | a | turn | 2026-09-07T02:19:21.759+00:00 | 1127.01 | 3164.517 | 17 | 8.3 | r760b39104245 |
| 111 | embed | recall.write | 2026-09-07T02:19:21.778+00:00 | None | 15.93 | 1 | - | r760b39104245 |

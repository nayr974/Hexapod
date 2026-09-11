# `task28-e3-aligned` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-11T04:32:12+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 271 | 285 | 14 |
| `absent` | 271 | 285 | 14 |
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
| `holds` (times taken) | 21 | 31 |
| `releases` | 21 | 31 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 17 | 69 |
| `held_by` | `{"mind_appraise": 8, "mind_residents:intents": 8, "gateway:mind.intent": 1}` | `{"mind_appraise": 34, "mind_residents:intents": 34, "gateway:mind.intent": 1}` |
| `total_hold_s` | 79.161 | 368.153 |
| `last_hold_s` | 7.777 | 35.373 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-11T04:31:34.513Z", "state": "absent"}`.

Window: `2026-09-11T04:25:35Z` .. `2026-09-11T04:32:10Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 85 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 16 | 24.5 | 25.4 | 24.0 | 81.0 | 2.3 |
| Tier A, not under TTS | 20 | 29.3 | 41.0 | 21.1 | 8.0 | 0.1 |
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
| 1 | embed | recall.write | 2026-09-11T04:25:39.069+00:00 | None | 6.347 | 1 | - | no |
| 2 | embed | recall | 2026-09-11T04:25:39.077+00:00 | None | 13.99 | 1 | - | no |
| 3 | a | turn | 2026-09-11T04:25:40.031+00:00 | 874.331 | 949.598 | None | - | no |
| 4 | a | turn | 2026-09-11T04:25:43.293+00:00 | 380.496 | 2705.38 | 58 | 24.9 | red79b8cf358f |
| 5 | embed | recall.write | 2026-09-11T04:25:43.340+00:00 | None | 43.408 | 1 | - | red79b8cf358f |
| 6 | a | warm | 2026-09-11T04:25:56.846+00:00 | 1259.452 | 1531.078 | 8 | 29.5 | no |
| 7 | b | mind.intent | 2026-09-11T04:26:05.428+00:00 | 983.958 | 983.98 | 18 | - | no |
| 8 | embed | recall.write | 2026-09-11T04:26:06.474+00:00 | None | 5.971 | 1 | - | no |
| 9 | embed | recall | 2026-09-11T04:26:06.475+00:00 | None | 7.051 | 1 | - | no |
| 10 | a | turn | 2026-09-11T04:26:07.605+00:00 | 384.386 | 1122.394 | None | - | no |
| 11 | a | turn | 2026-09-11T04:26:09.924+00:00 | 396.739 | 1797.579 | 35 | 25.0 | rb0835fb93c86 |
| 12 | embed | recall.write | 2026-09-11T04:26:09.948+00:00 | None | 18.829 | 1 | - | rb0835fb93c86 |
| 13 | embed | recall | 2026-09-11T04:26:09.951+00:00 | None | 23.183 | 1 | - | rb0835fb93c86 |
| 14 | embed | recall.write | 2026-09-11T04:26:09.972+00:00 | None | 45.218 | 1 | - | rb0835fb93c86 |
| 15 | a | turn | 2026-09-11T04:26:11.285+00:00 | 881.218 | 1328.606 | None | - | rb0835fb93c86 |
| 16 | a | turn | 2026-09-11T04:26:13.429+00:00 | 427.786 | 1333.345 | 23 | 25.4 | rb0835fb93c86 |
| 17 | embed | recall.write | 2026-09-11T04:26:13.456+00:00 | None | 20.486 | 1 | - | rb0835fb93c86 |
| 18 | a | warm | 2026-09-11T04:26:31.073+00:00 | 1272.837 | 1306.185 | 2 | - | no |
| 19 | b | mind.intent | 2026-09-11T04:26:35.443+00:00 | 992.864 | 992.883 | 18 | - | no |
| 20 | b | mind.intent | 2026-09-11T04:26:37.334+00:00 | 1891.128 | 1891.145 | 34 | - | no |
| 21 | embed | recall.write | 2026-09-11T04:26:38.011+00:00 | None | 7.281 | 1 | - | no |
| 22 | embed | recall | 2026-09-11T04:26:38.011+00:00 | None | 7.825 | 1 | - | no |
| 23 | a | turn | 2026-09-11T04:26:38.491+00:00 | 388.439 | 474.585 | None | - | no |
| 24 | a | turn | 2026-09-11T04:26:44.199+00:00 | 392.443 | 4952.487 | 111 | 24.3 | r03e415a4895f |
| 25 | embed | recall.write | 2026-09-11T04:26:44.239+00:00 | None | 33.684 | 1 | - | r03e415a4895f |
| 26 | a | warm | 2026-09-11T04:27:05.711+00:00 | 1288.682 | 1556.226 | 8 | 29.9 | no |
| 27 | b | mind.intent | 2026-09-11T04:27:06.273+00:00 | 1787.253 | 1787.277 | 33 | - | no |
| 28 | embed | recall.write | 2026-09-11T04:27:14.452+00:00 | None | 4.41 | 1 | - | no |
| 29 | a | turn | 2026-09-11T04:27:14.815+00:00 | 293.745 | 369.422 | None | - | no |
| 30 | b | mind.intent | 2026-09-11T04:27:15.541+00:00 | 1086.322 | 1086.337 | 18 | - | no |
| 31 | a | turn | 2026-09-11T04:27:19.621+00:00 | 308.979 | 3431.084 | 75 | 24.0 | rca1755546d99 |
| 32 | embed | recall.write | 2026-09-11T04:27:19.643+00:00 | None | 12.156 | 1 | - | rca1755546d99 |
| 33 | embed | recall.write | 2026-09-11T04:27:19.682+00:00 | None | 56.63 | 1 | 17.7 | rca1755546d99 |
| 34 | a | turn | 2026-09-11T04:27:21.014+00:00 | 840.4 | 1384.333 | 14 | 25.7 | rca1755546d99 |
| 35 | embed | recall.write | 2026-09-11T04:27:21.033+00:00 | None | 12.935 | 1 | - | rca1755546d99 |
| 36 | a | warm | 2026-09-11T04:27:25.119+00:00 | 1289.779 | 1322.368 | 2 | - | rca1755546d99 |
| 37 | b | mind.intent | 2026-09-11T04:27:26.887+00:00 | 2426.772 | 2426.787 | 20 | - | rca1755546d99 |
| 38 | embed | recall.write | 2026-09-11T04:27:36.536+00:00 | None | 6.131 | 1 | - | rca1755546d99 |
| 39 | embed | recall | 2026-09-11T04:27:36.547+00:00 | None | 17.396 | 1 | - | rca1755546d99 |
| 40 | a | turn | 2026-09-11T04:27:37.024+00:00 | 394.828 | 471.44 | None | - | rca1755546d99 |
| 41 | a | turn | 2026-09-11T04:27:43.586+00:00 | 395.149 | 4435.317 | 99 | 24.5 | r990e223cd3a5 |
| 42 | embed | recall.write | 2026-09-11T04:27:43.654+00:00 | None | 62.378 | 1 | 16.0 | r990e223cd3a5 |
| 43 | a | warm | 2026-09-11T04:28:05.172+00:00 | 1967.545 | 2062.349 | 2 | 21.1 | no |
| 44 | b | mind.intent | 2026-09-11T04:28:05.452+00:00 | 985.304 | 985.38 | 18 | - | no |
| 45 | a | history_summary | 2026-09-11T04:28:12.583+00:00 | 1582.669 | 8994.677 | 181 | 24.4 | no |
| 46 | a | warm | 2026-09-11T04:28:14.022+00:00 | 1221.034 | 1294.239 | 3 | 41.0 | no |
| 47 | embed | recall.write | 2026-09-11T04:28:14.743+00:00 | None | 8.07 | 1 | - | no |
| 48 | embed | recall | 2026-09-11T04:28:14.744+00:00 | None | 9.159 | 1 | - | no |
| 49 | a | turn | 2026-09-11T04:28:15.226+00:00 | 398.95 | 476.488 | None | - | no |
| 50 | a | turn | 2026-09-11T04:28:21.635+00:00 | 392.01 | 5825.889 | 131 | 24.1 | r25854a467a1d |
| 51 | embed | recall.write | 2026-09-11T04:28:21.710+00:00 | None | 70.691 | 1 | 14.1 | r25854a467a1d |
| 52 | a | warm | 2026-09-11T04:28:50.672+00:00 | 1247.921 | 1520.761 | 8 | 29.3 | no |
| 53 | b | mind.intent | 2026-09-11T04:28:55.466+00:00 | 979.157 | 979.175 | 18 | - | no |
| 54 | embed | recall | 2026-09-11T04:28:59.968+00:00 | None | 6.447 | 1 | - | no |
| 55 | embed | recall.write | 2026-09-11T04:28:59.974+00:00 | None | 12.025 | 1 | - | no |
| 56 | a | turn | 2026-09-11T04:29:00.435+00:00 | 386.76 | 461.795 | None | - | no |
| 57 | a | turn | 2026-09-11T04:29:07.738+00:00 | 382.825 | 6746.624 | 155 | 24.4 | r41b0031fa8b5 |
| 58 | embed | recall.write | 2026-09-11T04:29:07.783+00:00 | None | 40.799 | 1 | - | r41b0031fa8b5 |
| 59 | a | warm | 2026-09-11T04:29:37.513+00:00 | 1276.365 | 1352.468 | 3 | 39.4 | no |
| 60 | b | mind.intent | 2026-09-11T04:29:45.482+00:00 | 986.565 | 986.581 | 18 | - | no |
| 61 | embed | recall.write | 2026-09-11T04:29:46.891+00:00 | None | 5.514 | 1 | - | no |
| 62 | embed | recall | 2026-09-11T04:29:46.892+00:00 | None | 5.991 | 1 | - | no |
| 63 | a | turn | 2026-09-11T04:29:47.353+00:00 | 382.207 | 456.731 | None | - | no |
| 64 | a | turn | 2026-09-11T04:29:54.451+00:00 | 400.281 | 6513.119 | 153 | 25.0 | re8416f161107 |
| 65 | embed | recall.write | 2026-09-11T04:29:54.475+00:00 | None | 19.218 | 1 | - | re8416f161107 |
| 66 | embed | recall | 2026-09-11T04:29:54.478+00:00 | None | 24.106 | 1 | - | re8416f161107 |
| 67 | embed | recall.write | 2026-09-11T04:29:54.529+00:00 | None | 76.305 | 1 | 13.1 | re8416f161107 |
| 68 | a | turn | 2026-09-11T04:29:55.983+00:00 | 972.865 | 1499.242 | None | - | re8416f161107 |
| 69 | a | turn | 2026-09-11T04:30:02.568+00:00 | 487.48 | 3828.662 | 82 | 24.5 | re8416f161107 |
| 70 | embed | recall.write | 2026-09-11T04:30:02.604+00:00 | None | 29.262 | 1 | - | re8416f161107 |
| 71 | a | warm | 2026-09-11T04:30:48.220+00:00 | 1307.602 | 1342.987 | 2 | - | no |
| 72 | b | mind.intent | 2026-09-11T04:30:55.492+00:00 | 981.279 | 981.303 | 18 | - | no |
| 73 | embed | recall.write | 2026-09-11T04:30:55.581+00:00 | None | 7.533 | 1 | - | no |
| 74 | embed | recall | 2026-09-11T04:30:55.593+00:00 | None | 20.257 | 1 | - | no |
| 75 | a | turn | 2026-09-11T04:30:56.532+00:00 | 409.152 | 929.764 | None | - | no |
| 76 | b | mind.intent | 2026-09-11T04:30:57.143+00:00 | 1651.196 | 1651.218 | 28 | - | no |
| 77 | a | turn | 2026-09-11T04:31:01.406+00:00 | 411.36 | 3625.077 | 81 | 25.2 | r30c09f01158e |
| 78 | embed | recall.write | 2026-09-11T04:31:01.442+00:00 | None | 30.34 | 1 | - | r30c09f01158e |
| 79 | a | warm | 2026-09-11T04:31:22.632+00:00 | 1323.315 | 1601.102 | 8 | 28.8 | no |
| 80 | b | mind.intent | 2026-09-11T04:31:25.508+00:00 | 987.135 | 987.158 | 18 | - | no |
| 81 | embed | recall | 2026-09-11T04:31:34.582+00:00 | None | 9.807 | 1 | - | no |
| 82 | embed | recall.write | 2026-09-11T04:31:34.593+00:00 | None | 20.097 | 1 | - | no |
| 83 | a | turn | 2026-09-11T04:31:35.070+00:00 | 403.941 | 478.582 | None | - | no |
| 84 | a | turn | 2026-09-11T04:31:42.075+00:00 | 396.02 | 6305.257 | 144 | 24.4 | no |
| 85 | embed | recall.write | 2026-09-11T04:31:42.120+00:00 | None | 40.695 | 1 | - | no |

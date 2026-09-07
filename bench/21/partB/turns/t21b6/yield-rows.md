# `t21b6` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T15:39:50+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 10 | 21 | 11 |
| `absent` | 10 | 21 | 11 |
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
| `holds` (times taken) | 0 | 11 |
| `releases` | 0 | 11 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 58 |
| `held_by` | `{}` | `{"mind_appraise": 28, "mind_residents:intents": 28, "gateway:mind.intent": 1, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 273.298 |
| `last_hold_s` | None | 20.195 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T15:39:26.974Z", "state": "absent"}`.

Window: `2026-09-07T15:33:29Z` .. `2026-09-07T15:39:48Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 87 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 18 | 11.2 | 17.4 | 11.0 | 71.0 | 4.8 |
| Tier A, not under TTS | 19 | 12.9 | 16.7 | 8.8 | 8.0 | 1.6 |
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
| 1 | embed | recall.write | 2026-09-07T15:33:33.274+00:00 | None | 10.82 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T15:33:33.278+00:00 | None | 15.141 | 1 | - | no |
| 3 | a | turn | 2026-09-07T15:33:34.470+00:00 | 295.857 | 1187.865 | None | - | no |
| 4 | a | turn | 2026-09-07T15:33:40.649+00:00 | 301.915 | 5681.185 | 61 | 11.3 | r4c7bb4c25bbe |
| 5 | embed | recall.write | 2026-09-07T15:33:40.696+00:00 | None | 39.991 | 1 | - | r4c7bb4c25bbe |
| 6 | a | warm | 2026-09-07T15:33:53.121+00:00 | 1789.31 | 2409.673 | 8 | 12.9 | no |
| 7 | b | mind.intent | 2026-09-07T15:33:57.877+00:00 | 958.694 | 958.719 | 18 | - | no |
| 8 | embed | recall | 2026-09-07T15:34:01.971+00:00 | None | 6.905 | 1 | - | no |
| 9 | embed | recall.write | 2026-09-07T15:34:01.979+00:00 | None | 14.455 | 1 | - | no |
| 10 | a | turn | 2026-09-07T15:34:05.878+00:00 | 309.827 | 3900.631 | None | - | r56ccbcf1a035 |
| 11 | a | turn | 2026-09-07T15:34:14.796+00:00 | 455.829 | 8916.472 | 95 | 11.2 | r56ccbcf1a035 |
| 12 | embed | recall.write | 2026-09-07T15:34:14.832+00:00 | None | 28.225 | 1 | - | r56ccbcf1a035 |
| 13 | embed | recall | 2026-09-07T15:34:14.833+00:00 | None | 30.841 | 1 | - | r56ccbcf1a035 |
| 14 | embed | recall.write | 2026-09-07T15:34:14.885+00:00 | None | 83.477 | 1 | 12.0 | r56ccbcf1a035 |
| 15 | a | turn | 2026-09-07T15:34:17.937+00:00 | 1207.283 | 3093.06 | None | - | r56ccbcf1a035 |
| 16 | a | turn | 2026-09-07T15:34:24.428+00:00 | 387.909 | 5147.123 | 54 | 11.3 | r56ccbcf1a035 |
| 17 | embed | recall.write | 2026-09-07T15:34:24.502+00:00 | None | 68.265 | 1 | 14.6 | r56ccbcf1a035 |
| 18 | a | warm | 2026-09-07T15:34:45.991+00:00 | 1877.113 | 2048.426 | 3 | 17.5 | r56ccbcf1a035 |
| 19 | b | mind.intent | 2026-09-07T15:34:47.887+00:00 | 960.062 | 960.087 | 18 | - | no |
| 20 | b | mind.intent | 2026-09-07T15:34:49.441+00:00 | 1553.946 | 1553.968 | 29 | - | no |
| 21 | embed | recall.write | 2026-09-07T15:34:55.737+00:00 | None | 8.315 | 1 | - | no |
| 22 | embed | recall | 2026-09-07T15:34:55.737+00:00 | None | 9.352 | 1 | - | no |
| 23 | a | turn | 2026-09-07T15:34:57.696+00:00 | 335.147 | 1950.779 | None | - | no |
| 24 | a | turn | 2026-09-07T15:35:07.577+00:00 | 332.423 | 9381.555 | 101 | 11.2 | rded199ef38ab |
| 25 | embed | recall.write | 2026-09-07T15:35:07.630+00:00 | None | 46.296 | 1 | - | rded199ef38ab |
| 26 | a | warm | 2026-09-07T15:35:24.714+00:00 | 1921.771 | 2542.005 | 8 | 12.9 | no |
| 27 | b | mind.intent | 2026-09-07T15:35:28.884+00:00 | 1942.646 | 1942.664 | 37 | - | no |
| 28 | embed | recall.write | 2026-09-07T15:35:32.471+00:00 | None | 7.024 | 1 | - | no |
| 29 | a | turn | 2026-09-07T15:35:33.868+00:00 | 239.081 | 1404.691 | None | - | no |
| 30 | a | turn | 2026-09-07T15:35:34.413+00:00 | 341.635 | 513.734 | 3 | 17.4 | r8fc5ad1b399b |
| 31 | embed | recall.write | 2026-09-07T15:35:34.446+00:00 | None | 25.685 | 1 | - | r8fc5ad1b399b |
| 32 | embed | recall.write | 2026-09-07T15:35:34.449+00:00 | None | 22.147 | 1 | - | r8fc5ad1b399b |
| 33 | a | warm | 2026-09-07T15:35:37.175+00:00 | 1352.627 | 1532.515 | 3 | 16.7 | no |
| 34 | a | turn | 2026-09-07T15:35:37.542+00:00 | 1142.711 | 3119.066 | None | - | r8fc5ad1b399b |
| 35 | b | mind.intent | 2026-09-07T15:35:37.952+00:00 | 1014.809 | 1014.83 | 18 | - | no |
| 36 | a | turn | 2026-09-07T15:35:41.114+00:00 | 243.974 | 2864.999 | 30 | 11.4 | r357756035977 |
| 37 | embed | recall.write | 2026-09-07T15:35:41.154+00:00 | None | 31.461 | 1 | - | r357756035977 |
| 38 | a | warm | 2026-09-07T15:35:48.210+00:00 | None | 623.563 | None | - | no |
| 39 | embed | recall.write | 2026-09-07T15:35:48.224+00:00 | None | 14.96 | 1 | - | no |
| 40 | embed | recall | 2026-09-07T15:35:48.235+00:00 | None | 25.671 | 1 | - | no |
| 41 | a | turn | 2026-09-07T15:35:51.770+00:00 | 1440.842 | 3524.544 | None | - | no |
| 42 | a | turn | 2026-09-07T15:36:04.217+00:00 | 360.03 | 11919.237 | 128 | 11.1 | rca8491f2c27b |
| 43 | embed | recall.write | 2026-09-07T15:36:04.287+00:00 | None | 57.579 | 1 | 17.4 | rca8491f2c27b |
| 44 | a | warm | 2026-09-07T15:36:25.241+00:00 | 2277.107 | 2616.112 | 3 | 8.8 | no |
| 45 | b | mind.intent | 2026-09-07T15:36:28.019+00:00 | 1057.715 | 1057.79 | 20 | - | no |
| 46 | b | mind.intent | 2026-09-07T15:36:29.110+00:00 | 1089.651 | 1089.708 | 20 | - | no |
| 47 | a | history_summary | 2026-09-07T15:36:34.413+00:00 | 919.823 | 10193.367 | None | - | no |
| 48 | embed | recall.write | 2026-09-07T15:36:34.441+00:00 | None | 28.485 | 1 | - | no |
| 49 | embed | recall | 2026-09-07T15:36:34.443+00:00 | None | 31.519 | 1 | - | no |
| 50 | a | turn | 2026-09-07T15:36:36.905+00:00 | 445.224 | 2446.472 | None | - | no |
| 51 | a | turn | 2026-09-07T15:36:45.526+00:00 | 372.759 | 8122.034 | 86 | 11.1 | r1ab97f59c82c |
| 52 | embed | recall.write | 2026-09-07T15:36:45.581+00:00 | None | 47.458 | 1 | - | r1ab97f59c82c |
| 53 | b | mind.intent | 2026-09-07T15:37:07.916+00:00 | 960.17 | 960.217 | 18 | - | no |
| 54 | a | history_summary | 2026-09-07T15:37:09.854+00:00 | 498.932 | 4325.145 | None | - | no |
| 55 | embed | recall | 2026-09-07T15:37:09.876+00:00 | None | 22.53 | 1 | - | no |
| 56 | embed | recall.write | 2026-09-07T15:37:09.889+00:00 | None | 35.734 | 1 | - | no |
| 57 | a | turn | 2026-09-07T15:37:14.131+00:00 | 1324.21 | 4243.625 | None | - | reee21b623195 |
| 58 | a | turn | 2026-09-07T15:37:18.432+00:00 | 559.874 | 4300.517 | 42 | 11.2 | reee21b623195 |
| 59 | embed | recall.write | 2026-09-07T15:37:18.475+00:00 | None | 34.872 | 1 | - | reee21b623195 |
| 60 | b | mind.intent | 2026-09-07T15:37:37.921+00:00 | 964.522 | 964.539 | 18 | - | no |
| 61 | a | history_summary | 2026-09-07T15:37:40.613+00:00 | 495.626 | 2178.778 | None | - | no |
| 62 | embed | recall.write | 2026-09-07T15:37:40.634+00:00 | None | 20.717 | 1 | - | no |
| 63 | embed | recall | 2026-09-07T15:37:40.637+00:00 | None | 24.015 | 1 | - | no |
| 64 | a | turn | 2026-09-07T15:37:42.803+00:00 | 519.634 | 2155.527 | None | - | no |
| 65 | a | turn | 2026-09-07T15:37:57.652+00:00 | 450.616 | 14346.605 | 153 | 11.0 | r6b9bf9f58d69 |
| 66 | embed | recall.write | 2026-09-07T15:37:57.693+00:00 | None | 26.794 | 1 | - | r6b9bf9f58d69 |
| 67 | embed | recall | 2026-09-07T15:37:57.697+00:00 | None | 31.664 | 1 | - | r6b9bf9f58d69 |
| 68 | embed | recall.write | 2026-09-07T15:37:57.731+00:00 | None | 70.976 | 1 | 14.1 | r6b9bf9f58d69 |
| 69 | a | turn | 2026-09-07T15:38:00.114+00:00 | 581.054 | 2402.445 | None | - | r6b9bf9f58d69 |
| 70 | a | turn | 2026-09-07T15:38:08.252+00:00 | 573.204 | 6966.085 | 71 | 11.1 | r6b9bf9f58d69 |
| 71 | embed | recall.write | 2026-09-07T15:38:08.301+00:00 | None | 42.354 | 1 | - | r6b9bf9f58d69 |
| 72 | b | mind.intent | 2026-09-07T15:38:37.934+00:00 | 964.857 | 964.878 | 18 | - | no |
| 73 | b | mind.intent | 2026-09-07T15:38:39.450+00:00 | 1516.406 | 1516.462 | 28 | - | no |
| 74 | a | history_summary | 2026-09-07T15:38:40.599+00:00 | 495.438 | 2341.908 | None | - | no |
| 75 | embed | recall.write | 2026-09-07T15:38:40.625+00:00 | None | 26.976 | 1 | - | no |
| 76 | embed | recall | 2026-09-07T15:38:40.627+00:00 | None | 30.544 | 1 | - | no |
| 77 | a | turn | 2026-09-07T15:38:43.171+00:00 | 709.386 | 2530.044 | None | - | no |
| 78 | a | turn | 2026-09-07T15:38:56.474+00:00 | 632.503 | 12797.916 | 134 | 11.0 | r8ffbf081e171 |
| 79 | embed | recall.write | 2026-09-07T15:38:56.537+00:00 | None | 57.342 | 1 | 17.4 | r8ffbf081e171 |
| 80 | b | mind.intent | 2026-09-07T15:39:17.951+00:00 | 965.843 | 965.896 | 18 | - | no |
| 81 | a | history_summary | 2026-09-07T15:39:26.780+00:00 | 504.86 | 10304.143 | None | - | no |
| 82 | embed | recall.write | 2026-09-07T15:39:26.800+00:00 | None | 20.974 | 1 | - | no |
| 83 | embed | recall | 2026-09-07T15:39:26.801+00:00 | None | 22.429 | 1 | - | no |
| 84 | b | mind.intent | 2026-09-07T15:39:27.708+00:00 | 729.669 | 729.705 | 13 | - | no |
| 85 | a | turn | 2026-09-07T15:39:29.155+00:00 | 892.246 | 2342.062 | None | - | no |
| 86 | a | turn | 2026-09-07T15:39:38.794+00:00 | 811.698 | 8769.946 | 88 | 11.1 | no |
| 87 | embed | recall.write | 2026-09-07T15:39:38.848+00:00 | None | 46.431 | 1 | - | no |

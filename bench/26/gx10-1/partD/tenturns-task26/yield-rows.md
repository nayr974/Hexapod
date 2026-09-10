# `task26` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-10T20:10:39+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 188 | 199 | 11 |
| `absent` | 188 | 199 | 11 |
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
| `holds` (times taken) | 1 | 11 |
| `releases` | 1 | 11 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 4 | 52 |
| `held_by` | `{"mind_appraise": 2, "mind_residents:intents": 2}` | `{"mind_appraise": 26, "mind_residents:intents": 26}` |
| `total_hold_s` | 22.023 | 248.445 |
| `last_hold_s` | 22.023 | 56.04 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-10T20:09:34.708Z", "state": "absent"}`.

Window: `2026-09-10T20:04:52Z` .. `2026-09-10T20:10:37Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

10 audio window(s) from `turn_marks`; 77 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 11 | 15.0 | 16.1 | 9.6 | 28.0 | 1.9 |
| Tier A, not under TTS | 23 | 34.7 | 41.0 | 18.8 | 8.0 | 0.5 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 10 | - | - | - | 14.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | a | warm | 2026-09-10T20:04:52.546+00:00 | 7586.61 | 7808.167 | 8 | 36.1 | no |
| 2 | embed | recall | 2026-09-10T20:04:56.602+00:00 | None | 7.283 | 1 | - | no |
| 3 | embed | recall.write | 2026-09-10T20:04:56.619+00:00 | None | 24.164 | 1 | - | no |
| 4 | a | turn | 2026-09-10T20:04:58.299+00:00 | 693.689 | 1680.431 | None | - | no |
| 5 | a | turn | 2026-09-10T20:05:00.823+00:00 | 720.322 | 1777.652 | 16 | 15.1 | r837a07879255 |
| 6 | embed | recall.write | 2026-09-10T20:05:00.845+00:00 | None | 15.754 | 1 | - | r837a07879255 |
| 7 | a | warm | 2026-09-10T20:05:10.593+00:00 | 672.108 | 903.92 | 8 | 34.5 | no |
| 8 | b | mind.intent | 2026-09-10T20:05:15.273+00:00 | 598.401 | 598.469 | 14 | - | no |
| 9 | embed | recall.write | 2026-09-10T20:05:23.735+00:00 | None | 7.223 | 1 | - | no |
| 10 | embed | recall | 2026-09-10T20:05:23.747+00:00 | None | 20.056 | 1 | - | no |
| 11 | a | turn | 2026-09-10T20:05:25.052+00:00 | 533.022 | 1298.308 | None | - | no |
| 12 | a | turn | 2026-09-10T20:05:28.494+00:00 | 697.34 | 2580.991 | 18 | 9.6 | r4bf24433d84a |
| 13 | embed | recall.write | 2026-09-10T20:05:28.526+00:00 | None | 26.265 | 1 | - | r4bf24433d84a |
| 14 | a | warm | 2026-09-10T20:05:36.362+00:00 | 687.129 | 905.597 | 8 | 36.6 | no |
| 15 | b | mind.intent | 2026-09-10T20:05:45.385+00:00 | 704.864 | 704.891 | 14 | - | no |
| 16 | embed | recall | 2026-09-10T20:05:47.200+00:00 | None | 8.184 | 1 | - | no |
| 17 | embed | recall.write | 2026-09-10T20:05:47.212+00:00 | None | 19.636 | 1 | - | no |
| 18 | a | turn | 2026-09-10T20:05:48.417+00:00 | 503.676 | 1205.747 | None | - | no |
| 19 | a | turn | 2026-09-10T20:05:52.534+00:00 | 688.914 | 3364.188 | 27 | 10.1 | r333169982938 |
| 20 | embed | recall.write | 2026-09-10T20:05:52.600+00:00 | None | 33.715 | 1 | - | r333169982938 |
| 21 | a | warm | 2026-09-10T20:06:00.998+00:00 | 683.677 | 910.066 | 8 | 35.3 | no |
| 22 | b | mind.intent | 2026-09-10T20:06:05.455+00:00 | 775.514 | 775.536 | 14 | - | no |
| 23 | embed | recall.write | 2026-09-10T20:06:11.389+00:00 | None | 5.886 | 1 | - | no |
| 24 | embed | recall | 2026-09-10T20:06:11.390+00:00 | None | 6.765 | 1 | - | no |
| 25 | a | turn | 2026-09-10T20:06:12.630+00:00 | 621.4 | 1232.998 | None | - | no |
| 26 | a | turn | 2026-09-10T20:06:15.435+00:00 | 700.207 | 2057.251 | 18 | 13.3 | r081af40f5169 |
| 27 | embed | recall.write | 2026-09-10T20:06:15.467+00:00 | None | 26.217 | 1 | - | r081af40f5169 |
| 28 | a | warm | 2026-09-10T20:06:22.128+00:00 | 682.837 | 914.835 | 8 | 34.5 | no |
| 29 | b | mind.intent | 2026-09-10T20:06:25.538+00:00 | 852.144 | 852.207 | 14 | - | no |
| 30 | embed | recall | 2026-09-10T20:06:33.897+00:00 | None | 9.375 | 1 | - | no |
| 31 | embed | recall.write | 2026-09-10T20:06:33.904+00:00 | None | 16.324 | 1 | - | no |
| 32 | a | turn | 2026-09-10T20:06:35.496+00:00 | 513.767 | 1592.961 | None | - | no |
| 33 | a | turn | 2026-09-10T20:06:38.871+00:00 | 721.247 | 2630.184 | 19 | 10.0 | r0529ae5b23a3 |
| 34 | embed | recall.write | 2026-09-10T20:06:38.906+00:00 | None | 29.66 | 1 | - | r0529ae5b23a3 |
| 35 | a | warm | 2026-09-10T20:06:47.506+00:00 | 691.644 | 922.521 | 8 | 34.7 | no |
| 36 | b | mind.intent | 2026-09-10T20:06:55.450+00:00 | 763.043 | 763.108 | 14 | - | no |
| 37 | embed | recall.write | 2026-09-10T20:06:58.328+00:00 | None | 10.978 | 1 | - | no |
| 38 | embed | recall | 2026-09-10T20:06:58.333+00:00 | None | 15.633 | 1 | - | no |
| 39 | a | turn | 2026-09-10T20:06:59.398+00:00 | 534.438 | 1054.538 | None | - | no |
| 40 | a | turn | 2026-09-10T20:07:02.682+00:00 | 708.571 | 2527.992 | 28 | 15.4 | rae7b2448d51b |
| 41 | embed | recall.write | 2026-09-10T20:07:02.720+00:00 | None | 33.003 | 1 | - | rae7b2448d51b |
| 42 | a | warm | 2026-09-10T20:07:10.404+00:00 | 684.814 | 901.513 | 8 | 36.9 | no |
| 43 | b | mind.intent | 2026-09-10T20:07:15.461+00:00 | 768.712 | 768.771 | 14 | - | no |
| 44 | embed | recall.write | 2026-09-10T20:07:20.382+00:00 | None | 4.337 | 1 | - | no |
| 45 | embed | recall | 2026-09-10T20:07:20.401+00:00 | None | 23.288 | 1 | - | no |
| 46 | a | turn | 2026-09-10T20:07:21.554+00:00 | 518.819 | 1142.38 | None | - | no |
| 47 | a | turn | 2026-09-10T20:07:29.887+00:00 | 690.837 | 7578.389 | 107 | 15.5 | r86cf4124a9f7 |
| 48 | embed | recall.write | 2026-09-10T20:07:29.955+00:00 | None | 39.25 | 1 | - | r86cf4124a9f7 |
| 49 | a | warm | 2026-09-10T20:07:54.674+00:00 | 687.83 | 838.758 | 8 | 53.0 | no |
| 50 | b | mind.intent | 2026-09-10T20:07:56.164+00:00 | 1461.58 | 1461.637 | 14 | - | no |
| 51 | a | history_summary | 2026-09-10T20:07:58.666+00:00 | 749.588 | 3776.435 | 124 | 41.0 | no |
| 52 | a | warm | 2026-09-10T20:08:04.514+00:00 | None | 5576.626 | None | - | no |
| 53 | embed | recall | 2026-09-10T20:08:04.521+00:00 | None | 8.699 | 1 | - | no |
| 54 | embed | recall.write | 2026-09-10T20:08:04.528+00:00 | None | 14.745 | 1 | - | no |
| 55 | b | mind.intent | 2026-09-10T20:08:07.420+00:00 | 2720.476 | 2720.516 | 14 | - | no |
| 56 | a | turn | 2026-09-10T20:08:07.518+00:00 | 2247.503 | 2991.114 | None | - | no |
| 57 | a | turn | 2026-09-10T20:08:14.916+00:00 | 693.208 | 6628.204 | 63 | 10.6 | rccdb31cf6404 |
| 58 | embed | recall.write | 2026-09-10T20:08:14.930+00:00 | None | 10.231 | 1 | - | rccdb31cf6404 |
| 59 | embed | recall | 2026-09-10T20:08:14.931+00:00 | None | 12.087 | 1 | - | rccdb31cf6404 |
| 60 | embed | recall.write | 2026-09-10T20:08:14.979+00:00 | None | 60.787 | 1 | 16.5 | rccdb31cf6404 |
| 61 | a | turn | 2026-09-10T20:08:16.951+00:00 | 1332.494 | 2006.088 | None | - | rccdb31cf6404 |
| 62 | a | turn | 2026-09-10T20:08:22.874+00:00 | 887.51 | 3555.122 | 43 | 16.1 | rccdb31cf6404 |
| 63 | embed | recall.write | 2026-09-10T20:08:22.899+00:00 | None | 19.544 | 1 | - | rccdb31cf6404 |
| 64 | a | warm | 2026-09-10T20:08:49.336+00:00 | 677.754 | 826.544 | 3 | 20.2 | no |
| 65 | b | mind.intent | 2026-09-10T20:08:56.014+00:00 | 1307.379 | 1307.431 | 36 | - | no |
| 66 | embed | recall.write | 2026-09-10T20:08:56.217+00:00 | None | 7.671 | 1 | - | no |
| 67 | embed | recall | 2026-09-10T20:08:56.227+00:00 | None | 18.601 | 1 | - | no |
| 68 | a | turn | 2026-09-10T20:08:57.319+00:00 | 554.697 | 1082.375 | None | - | no |
| 69 | a | turn | 2026-09-10T20:09:04.942+00:00 | 746.615 | 6864.808 | 92 | 15.0 | r5e3be6ea35a9 |
| 70 | embed | recall.write | 2026-09-10T20:09:05.014+00:00 | None | 69.031 | 1 | 14.5 | r5e3be6ea35a9 |
| 71 | a | warm | 2026-09-10T20:09:27.552+00:00 | 688.453 | 839.381 | 3 | 19.9 | no |
| 72 | b | mind.intent | 2026-09-10T20:09:35.410+00:00 | 695.64 | 695.697 | 14 | - | no |
| 73 | embed | recall.write | 2026-09-10T20:09:40.353+00:00 | None | 9.241 | 1 | - | no |
| 74 | embed | recall | 2026-09-10T20:09:40.353+00:00 | None | 10.039 | 1 | - | no |
| 75 | a | turn | 2026-09-10T20:09:41.374+00:00 | 544.585 | 1014.44 | None | - | no |
| 76 | a | turn | 2026-09-10T20:09:55.041+00:00 | 806.358 | 12872.985 | 227 | 18.8 | no |
| 77 | embed | recall.write | 2026-09-10T20:09:55.139+00:00 | None | 96.202 | 1 | 10.4 | no |

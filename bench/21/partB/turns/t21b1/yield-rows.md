# `t21b1` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T14:58:17+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 61 | 71 | 10 |
| `absent` | 61 | 71 | 10 |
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
| `held_count` (job fires stopped) | 0 | 144 |
| `held_by` | `{}` | `{"mind_appraise": 53, "mind_residents:intents": 53, "mind.preoccupation": 37, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 523.031 |
| `last_hold_s` | None | 31.036 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T14:57:41.270Z", "state": "absent"}`.

Window: `2026-09-07T14:47:47Z` .. `2026-09-07T14:58:15Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 88 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 15 | 11.0 | 11.2 | 7.1 | 126.0 | 10.9 |
| Tier A, not under TTS | 25 | 9.8 | 17.7 | 3.4 | 43.0 | 4.2 |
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
| 1 | embed | recall | 2026-09-07T14:47:51.316+00:00 | None | 14.102 | 1 | - | no |
| 2 | embed | recall.write | 2026-09-07T14:47:51.324+00:00 | None | 21.434 | 1 | - | no |
| 3 | a | turn | 2026-09-07T14:47:52.526+00:00 | 313.778 | 1203.175 | None | - | no |
| 4 | a | turn | 2026-09-07T14:48:04.601+00:00 | 310.403 | 11573.63 | 126 | 11.2 | r322542c6284b |
| 5 | embed | recall.write | 2026-09-07T14:48:04.695+00:00 | None | 88.373 | 1 | 11.3 | r322542c6284b |
| 6 | a | warm | 2026-09-07T14:48:23.624+00:00 | 1828.95 | 2451.921 | 8 | 12.8 | no |
| 7 | b | mind.intent | 2026-09-07T14:48:32.129+00:00 | 967.599 | 967.623 | 18 | - | no |
| 8 | embed | recall | 2026-09-07T14:48:32.319+00:00 | None | 7.869 | 1 | - | no |
| 9 | embed | recall.write | 2026-09-07T14:48:32.324+00:00 | None | 12.015 | 1 | - | no |
| 10 | a | turn | 2026-09-07T14:48:34.165+00:00 | 317.333 | 1841.631 | None | - | no |
| 11 | a | turn | 2026-09-07T14:48:45.863+00:00 | 317.763 | 11182.297 | 121 | 11.1 | rcd9009c69d07 |
| 12 | embed | recall.write | 2026-09-07T14:48:45.897+00:00 | None | 23.124 | 1 | - | rcd9009c69d07 |
| 13 | embed | recall | 2026-09-07T14:48:45.899+00:00 | None | 26.47 | 1 | - | rcd9009c69d07 |
| 14 | embed | recall.write | 2026-09-07T14:48:45.953+00:00 | None | 81.67 | 1 | 12.2 | rcd9009c69d07 |
| 15 | a | turn | 2026-09-07T14:48:48.877+00:00 | 1242.235 | 2966.935 | None | - | rcd9009c69d07 |
| 16 | a | turn | 2026-09-07T14:49:14.333+00:00 | 408.155 | 22048.843 | 240 | 11.1 | rcd9009c69d07 |
| 17 | a | turn | 2026-09-07T14:49:18.489+00:00 | 1345.795 | 4148.141 | 32 | 11.4 | r6664bd5ff206 |
| 18 | embed | recall.write | 2026-09-07T14:49:18.591+00:00 | None | 97.023 | 1 | 10.3 | r6664bd5ff206 |
| 19 | embed | recall.write | 2026-09-07T14:49:23.862+00:00 | None | 6.628 | 1 | - | r6664bd5ff206 |
| 20 | embed | recall | 2026-09-07T14:49:23.872+00:00 | None | 16.514 | 1 | - | r6664bd5ff206 |
| 21 | a | turn | 2026-09-07T14:49:29.357+00:00 | None | 5477.068 | 39 | 7.1 | r6664bd5ff206 |
| 22 | a | turn | 2026-09-07T14:50:10.527+00:00 | 745.569 | 38691.775 | 418 | 11.0 | r6664bd5ff206 |
| 23 | embed | recall.write | 2026-09-07T14:50:10.694+00:00 | None | 154.978 | 1 | 6.5 | r04e274e95845 |
| 24 | a | warm | 2026-09-07T14:51:05.545+00:00 | 1952.517 | 2036.693 | 2 | 23.8 | no |
| 25 | b | mind.intent | 2026-09-07T14:51:12.145+00:00 | 950.356 | 950.381 | 18 | - | no |
| 26 | b | mind.intent | 2026-09-07T14:51:13.704+00:00 | 1557.798 | 1557.821 | 29 | - | no |
| 27 | embed | recall.write | 2026-09-07T14:51:14.906+00:00 | None | 6.595 | 1 | - | no |
| 28 | embed | recall | 2026-09-07T14:51:14.906+00:00 | None | 7.535 | 1 | - | no |
| 29 | b | mind.intent | 2026-09-07T14:51:15.706+00:00 | 2000.743 | 2000.798 | 37 | - | no |
| 30 | a | turn | 2026-09-07T14:51:16.699+00:00 | 342.003 | 1785.97 | None | - | no |
| 31 | a | turn | 2026-09-07T14:51:37.006+00:00 | 347.915 | 19803.552 | 215 | 11.1 | r2b8258e87473 |
| 32 | embed | recall.write | 2026-09-07T14:51:37.093+00:00 | None | 81.039 | 1 | 12.3 | r2b8258e87473 |
| 33 | a | warm | 2026-09-07T14:52:07.699+00:00 | 2049.186 | 2219.131 | 3 | 17.7 | no |
| 34 | b | mind.preoccupation | 2026-09-07T14:52:11.139+00:00 | 4659.6 | 4659.624 | 89 | - | no |
| 35 | b | mind.intent | 2026-09-07T14:52:12.764+00:00 | 1563.979 | 1564.001 | 30 | - | no |
| 36 | embed | recall.write | 2026-09-07T14:52:18.291+00:00 | None | 8.318 | 1 | - | no |
| 37 | embed | recall | 2026-09-07T14:52:18.292+00:00 | None | 9.693 | 1 | - | no |
| 38 | b | mind.intent | 2026-09-07T14:52:22.272+00:00 | 1067.629 | 1067.686 | 20 | - | no |
| 39 | a | turn | 2026-09-07T14:52:22.533+00:00 | None | 4232.196 | 43 | 10.2 | no |
| 40 | a | turn | 2026-09-07T14:52:29.668+00:00 | None | 5227.316 | 50 | 9.6 | r41ac56d96e87 |
| 41 | a | turn | 2026-09-07T14:52:39.295+00:00 | None | 8995.028 | 84 | 9.3 | no |
| 42 | a | turn | 2026-09-07T14:52:50.067+00:00 | None | 8066.811 | 75 | 9.3 | no |
| 43 | a | turn | 2026-09-07T14:52:58.925+00:00 | None | 4253.11 | 38 | 8.9 | no |
| 44 | a | turn | 2026-09-07T14:53:04.371+00:00 | None | 5185.683 | 41 | 7.9 | no |
| 45 | a | turn | 2026-09-07T14:53:16.660+00:00 | None | 11785.298 | 85 | 7.2 | no |
| 46 | a | turn | 2026-09-07T14:53:27.511+00:00 | None | 7383.815 | 72 | 9.8 | no |
| 47 | a | turn | 2026-09-07T14:53:57.051+00:00 | None | 24426.693 | 82 | 3.4 | no |
| 48 | embed | recall.write | 2026-09-07T14:53:57.072+00:00 | None | 16.787 | 1 | - | no |
| 49 | a | warm | 2026-09-07T14:53:59.555+00:00 | 2046.38 | 2220.731 | 3 | 17.2 | no |
| 50 | embed | recall | 2026-09-07T14:54:08.620+00:00 | None | 8.194 | 1 | - | no |
| 51 | embed | recall.write | 2026-09-07T14:54:08.629+00:00 | None | 16.991 | 1 | - | no |
| 52 | a | turn | 2026-09-07T14:54:10.818+00:00 | 370.926 | 2190.211 | None | - | no |
| 53 | a | turn | 2026-09-07T14:54:23.854+00:00 | 379.305 | 12543.889 | 134 | 11.0 | r43d3f354ceea |
| 54 | embed | recall.write | 2026-09-07T14:54:23.920+00:00 | None | 58.666 | 1 | 17.0 | r43d3f354ceea |
| 55 | b | mind.intent | 2026-09-07T14:54:52.221+00:00 | 975.175 | 975.217 | 18 | - | no |
| 56 | a | history_summary | 2026-09-07T14:54:54.772+00:00 | 920.194 | 5916.018 | None | - | no |
| 57 | embed | recall.write | 2026-09-07T14:54:54.790+00:00 | None | 18.09 | 1 | - | no |
| 58 | embed | recall | 2026-09-07T14:54:54.792+00:00 | None | 20.854 | 1 | - | no |
| 59 | a | turn | 2026-09-07T14:54:57.962+00:00 | 1431.106 | 3156.361 | None | - | no |
| 60 | a | turn | 2026-09-07T14:55:11.710+00:00 | 450.223 | 13247.079 | 141 | 11.0 | rdd36d0aa6c41 |
| 61 | embed | recall.write | 2026-09-07T14:55:11.777+00:00 | None | 63.896 | 1 | 15.7 | rdd36d0aa6c41 |
| 62 | b | mind.intent | 2026-09-07T14:55:32.208+00:00 | 960.695 | 960.761 | 18 | - | no |
| 63 | a | history_summary | 2026-09-07T14:55:39.695+00:00 | 315.017 | 7982.316 | None | - | no |
| 64 | embed | recall.write | 2026-09-07T14:55:39.718+00:00 | None | 23.705 | 1 | - | no |
| 65 | embed | recall | 2026-09-07T14:55:39.720+00:00 | None | 26.544 | 1 | - | no |
| 66 | a | turn | 2026-09-07T14:55:42.109+00:00 | 557.602 | 2378.637 | None | - | no |
| 67 | a | turn | 2026-09-07T14:55:50.664+00:00 | 554.624 | 8047.834 | 83 | 11.1 | r2f415179aa4b |
| 68 | embed | recall.write | 2026-09-07T14:55:50.694+00:00 | None | 23.824 | 1 | - | r2f415179aa4b |
| 69 | embed | recall | 2026-09-07T14:55:50.698+00:00 | None | 28.108 | 1 | - | r2f415179aa4b |
| 70 | embed | recall.write | 2026-09-07T14:55:50.720+00:00 | None | 51.36 | 1 | 19.5 | r2f415179aa4b |
| 71 | a | turn | 2026-09-07T14:55:52.683+00:00 | 611.267 | 1970.227 | None | - | r2f415179aa4b |
| 72 | a | turn | 2026-09-07T14:56:07.189+00:00 | 625.613 | 10505.45 | 109 | 11.0 | r2f415179aa4b |
| 73 | embed | recall.write | 2026-09-07T14:56:07.249+00:00 | None | 51.114 | 1 | 19.6 | r2f415179aa4b |
| 74 | a | history_summary | 2026-09-07T14:56:37.199+00:00 | 317.305 | 5005.859 | None | - | no |
| 75 | embed | recall.write | 2026-09-07T14:56:37.229+00:00 | None | 30.627 | 1 | - | no |
| 76 | embed | recall | 2026-09-07T14:56:37.231+00:00 | None | 32.813 | 1 | - | no |
| 77 | a | turn | 2026-09-07T14:56:39.544+00:00 | 842.454 | 2297.195 | None | - | no |
| 78 | a | turn | 2026-09-07T14:56:59.630+00:00 | 799.58 | 19561.493 | 206 | 11.0 | r9a3cd00e07ec |
| 79 | embed | recall.write | 2026-09-07T14:56:59.732+00:00 | None | 97.36 | 1 | 10.3 | r9a3cd00e07ec |
| 80 | b | mind.intent | 2026-09-07T14:57:32.238+00:00 | 963.968 | 964.02 | 18 | - | no |
| 81 | b | mind.intent | 2026-09-07T14:57:33.746+00:00 | 1507.052 | 1507.124 | 28 | - | no |
| 82 | b | mind.intent | 2026-09-07T14:57:34.732+00:00 | 985.624 | 985.668 | 18 | - | no |
| 83 | a | history_summary | 2026-09-07T14:57:42.822+00:00 | 319.896 | 13188.9 | None | - | no |
| 84 | embed | recall | 2026-09-07T14:57:42.848+00:00 | None | 26.743 | 1 | - | no |
| 85 | embed | recall.write | 2026-09-07T14:57:42.861+00:00 | None | 39.271 | 1 | - | no |
| 86 | a | turn | 2026-09-07T14:57:45.654+00:00 | 883.785 | 2794.713 | None | - | no |
| 87 | a | turn | 2026-09-07T14:57:57.791+00:00 | 852.695 | 11643.053 | 119 | 11.0 | no |
| 88 | embed | recall.write | 2026-09-07T14:57:57.902+00:00 | None | 73.933 | 1 | 13.5 | no |

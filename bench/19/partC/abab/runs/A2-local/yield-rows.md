# `A2-local` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A2-local/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T13:26:15+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 1 | 14 | 13 |
| `absent` | 1 | 14 | 13 |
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
| `held_count` (job fires stopped) | 0 | 71 |
| `held_by` | `{}` | `{"mind_appraise": 35, "mind_residents:intents": 35, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 347.507 |
| `last_hold_s` | None | 22.062 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T12:52:23.971Z", "state": "absent"}`.

Window: `2026-09-07T12:44:48Z` .. `2026-09-07T12:52:52Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 78 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 16 | 6.0 | 7.6 | 5.4 | 69.0 | 11.2 |
| Tier A, not under TTS | 18 | 11.4 | 23.2 | 7.1 | 3.0 | 1.0 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 11 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-07T12:44:57.183+00:00 | None | 7.681 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T12:44:57.190+00:00 | None | 15.331 | 1 | - | no |
| 3 | a | turn | 2026-09-07T12:44:57.754+00:00 | 326.143 | 559.502 | None | - | no |
| 4 | a | turn | 2026-09-07T12:44:59.746+00:00 | 672.022 | 1176.118 | 4 | 7.9 | r52334adb6e82 |
| 5 | embed | recall.write | 2026-09-07T12:44:59.770+00:00 | None | 15.947 | 1 | - | r52334adb6e82 |
| 6 | a | warm | 2026-09-07T12:45:04.746+00:00 | 1992.057 | 2709.323 | 8 | 11.2 | no |
| 7 | b | mind.intent | 2026-09-07T12:45:05.971+00:00 | 2068.605 | 2068.639 | 18 | - | no |
| 8 | embed | recall.write | 2026-09-07T12:45:16.153+00:00 | None | 9.021 | 1 | - | no |
| 9 | embed | recall | 2026-09-07T12:45:16.154+00:00 | None | 9.63 | 1 | - | no |
| 10 | a | turn | 2026-09-07T12:45:17.543+00:00 | 332.55 | 1384.623 | None | - | no |
| 11 | a | turn | 2026-09-07T12:45:31.460+00:00 | 690.031 | 13121.553 | 79 | 6.4 | rc7d85e8b9baa |
| 12 | embed | recall.write | 2026-09-07T12:45:31.529+00:00 | None | 63.399 | 1 | 15.8 | rc7d85e8b9baa |
| 13 | a | warm | 2026-09-07T12:45:48.956+00:00 | 2048.111 | 2134.231 | 2 | 23.2 | no |
| 14 | b | mind.intent | 2026-09-07T12:45:54.897+00:00 | 985.596 | 985.636 | 18 | - | no |
| 15 | embed | recall.write | 2026-09-07T12:45:58.681+00:00 | None | 9.837 | 1 | - | no |
| 16 | embed | recall | 2026-09-07T12:45:58.681+00:00 | None | 10.543 | 1 | - | no |
| 17 | a | turn | 2026-09-07T12:46:02.357+00:00 | None | 3671.187 | 34 | 9.3 | no |
| 18 | a | turn | 2026-09-07T12:46:19.893+00:00 | 1581.11 | 16551.972 | 90 | 6.0 | r9181894189ba |
| 19 | embed | recall.write | 2026-09-07T12:46:19.966+00:00 | None | 66.845 | 1 | 15.0 | r9181894189ba |
| 20 | a | warm | 2026-09-07T12:46:38.006+00:00 | 2103.338 | 2288.491 | 3 | 16.2 | no |
| 21 | b | mind.intent | 2026-09-07T12:46:45.678+00:00 | 1759.497 | 1759.537 | 33 | - | no |
| 22 | embed | recall.write | 2026-09-07T12:46:47.007+00:00 | None | 6.502 | 1 | - | no |
| 23 | embed | recall | 2026-09-07T12:46:47.008+00:00 | None | 7.377 | 1 | - | no |
| 24 | a | turn | 2026-09-07T12:46:47.913+00:00 | 357.077 | 898.575 | None | - | no |
| 25 | a | turn | 2026-09-07T12:46:51.342+00:00 | 726.137 | 2622.613 | 13 | 6.9 | r9f38e43487dc |
| 26 | embed | recall.write | 2026-09-07T12:46:51.369+00:00 | None | 23.535 | 1 | - | r9f38e43487dc |
| 27 | a | warm | 2026-09-07T12:46:56.783+00:00 | 2134.217 | 2837.602 | 8 | 11.4 | no |
| 28 | b | mind.intent | 2026-09-07T12:47:05.786+00:00 | 1868.408 | 1868.458 | 35 | - | no |
| 29 | embed | recall.write | 2026-09-07T12:47:06.687+00:00 | None | 13.39 | 1 | - | no |
| 30 | embed | recall | 2026-09-07T12:47:06.692+00:00 | None | 17.802 | 1 | - | no |
| 31 | a | turn | 2026-09-07T12:47:09.538+00:00 | 349.179 | 2841.496 | None | - | no |
| 32 | a | turn | 2026-09-07T12:47:22.871+00:00 | 742.911 | 12531.881 | 71 | 6.0 | ra7bc2909418c |
| 33 | embed | recall.write | 2026-09-07T12:47:22.919+00:00 | None | 41.294 | 1 | - | ra7bc2909418c |
| 34 | a | warm | 2026-09-07T12:47:40.818+00:00 | 2189.465 | 2386.355 | 3 | 15.2 | no |
| 35 | b | mind.intent | 2026-09-07T12:47:45.010+00:00 | 1083.674 | 1083.715 | 20 | - | no |
| 36 | embed | recall | 2026-09-07T12:47:50.001+00:00 | None | 9.535 | 1 | - | no |
| 37 | embed | recall.write | 2026-09-07T12:47:50.011+00:00 | None | 19.325 | 1 | - | no |
| 38 | a | turn | 2026-09-07T12:47:52.042+00:00 | 364.01 | 2032.221 | None | - | no |
| 39 | a | turn | 2026-09-07T12:48:01.614+00:00 | 795.936 | 8759.602 | 48 | 6.0 | r99ba566f76cc |
| 40 | embed | recall.write | 2026-09-07T12:48:01.653+00:00 | None | 34.283 | 1 | - | r99ba566f76cc |
| 41 | a | warm | 2026-09-07T12:48:15.354+00:00 | 2738.261 | 3152.165 | 3 | 7.2 | no |
| 42 | b | mind.intent | 2026-09-07T12:48:15.848+00:00 | 1913.594 | 1913.63 | 18 | - | no |
| 43 | embed | recall.write | 2026-09-07T12:48:23.175+00:00 | None | 5.394 | 1 | - | no |
| 44 | embed | recall | 2026-09-07T12:48:23.181+00:00 | None | 11.448 | 1 | - | no |
| 45 | b | mind.intent | 2026-09-07T12:48:26.186+00:00 | 2241.88 | 2241.912 | 18 | - | no |
| 46 | a | turn | 2026-09-07T12:48:26.953+00:00 | 380.933 | 3764.944 | None | - | no |
| 47 | a | turn | 2026-09-07T12:48:37.682+00:00 | 784.951 | 9912.513 | 53 | 5.8 | rbcb85432597d |
| 48 | embed | recall.write | 2026-09-07T12:48:37.715+00:00 | None | 29.549 | 1 | - | rbcb85432597d |
| 49 | a | warm | 2026-09-07T12:48:53.014+00:00 | 2279.665 | 2471.138 | 3 | 15.7 | no |
| 50 | a | history_summary | 2026-09-07T12:49:01.241+00:00 | 577.832 | 3558.448 | None | - | no |
| 51 | embed | recall.write | 2026-09-07T12:49:01.262+00:00 | None | 21.319 | 1 | - | no |
| 52 | embed | recall | 2026-09-07T12:49:01.265+00:00 | None | 25.169 | 1 | - | no |
| 53 | a | turn | 2026-09-07T12:49:02.811+00:00 | 488.291 | 1536.027 | None | - | no |
| 54 | a | turn | 2026-09-07T12:49:11.419+00:00 | 782.914 | 7794.789 | 43 | 6.1 | r62655ea17e6f |
| 55 | embed | recall | 2026-09-07T12:49:11.443+00:00 | None | 19.016 | 1 | - | r62655ea17e6f |
| 56 | embed | recall.write | 2026-09-07T12:49:11.453+00:00 | None | 28.434 | 1 | - | r62655ea17e6f |
| 57 | embed | recall.write | 2026-09-07T12:49:11.454+00:00 | None | 30.947 | 1 | - | r62655ea17e6f |
| 58 | a | turn | 2026-09-07T12:49:16.488+00:00 | 2317.255 | 5036.961 | None | - | r62655ea17e6f |
| 59 | a | turn | 2026-09-07T12:49:32.924+00:00 | 834.917 | 12434.181 | 64 | 5.5 | r62655ea17e6f |
| 60 | embed | recall.write | 2026-09-07T12:49:32.994+00:00 | None | 64.397 | 1 | 15.5 | r62655ea17e6f |
| 61 | embed | recall.write | 2026-09-07T12:49:49.441+00:00 | None | 12.849 | 1 | - | rf0bc19e5f899 |
| 62 | embed | recall | 2026-09-07T12:49:49.451+00:00 | None | 23.224 | 1 | - | rf0bc19e5f899 |
| 63 | a | turn | 2026-09-07T12:49:53.136+00:00 | 990.109 | 3677.659 | None | - | rf0bc19e5f899 |
| 64 | a | turn | 2026-09-07T12:50:07.698+00:00 | 1014.774 | 13746.36 | 69 | 5.4 | r8e32a05173ef |
| 65 | a | turn | 2026-09-07T12:50:31.589+00:00 | 1971.193 | 21695.546 | 111 | 5.6 | r8e32a05173ef |
| 66 | a | turn | 2026-09-07T12:51:11.534+00:00 | 3197.783 | 38054.692 | 200 | 5.7 | r8e32a05173ef |
| 67 | embed | recall.write | 2026-09-07T12:51:11.675+00:00 | None | 134.907 | 1 | 7.4 | r8e32a05173ef |
| 68 | b | mind.intent | 2026-09-07T12:52:06.341+00:00 | 2363.814 | 2363.844 | 18 | - | no |
| 69 | a | history_summary | 2026-09-07T12:52:09.039+00:00 | 585.075 | 12500.339 | None | - | no |
| 70 | embed | recall | 2026-09-07T12:52:09.057+00:00 | None | 21.838 | 1 | - | no |
| 71 | embed | recall.write | 2026-09-07T12:52:09.072+00:00 | None | 36.108 | 1 | - | no |
| 72 | b | mind.intent | 2026-09-07T12:52:10.042+00:00 | 3699.85 | 3699.875 | 28 | - | no |
| 73 | b | mind.intent | 2026-09-07T12:52:12.422+00:00 | 2379.775 | 2379.844 | 18 | - | no |
| 74 | b | mind.intent | 2026-09-07T12:52:15.720+00:00 | 1745.143 | 1745.162 | 13 | - | no |
| 75 | a | turn | 2026-09-07T12:52:26.319+00:00 | None | 17249.155 | 123 | 7.1 | no |
| 76 | a | history_summary | 2026-09-07T12:52:36.436+00:00 | 1747.235 | 22394.212 | 157 | 7.6 | r146b140dc972 |
| 77 | a | turn | 2026-09-07T12:52:38.704+00:00 | 1222.06 | 12377.229 | 68 | 6.1 | r146b140dc972 |
| 78 | embed | recall.write | 2026-09-07T12:52:38.743+00:00 | None | 34.658 | 1 | - | r146b140dc972 |

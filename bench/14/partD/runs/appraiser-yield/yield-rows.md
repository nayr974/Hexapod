# `appraiser-yield` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-yield/store-snapshot.sqlite` (mode=ro). Generated 2026-09-06T23:33:36+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 0 | 11 | 11 |
| `absent` | 0 | 0 | 0 |
| `held` | 0 | 0 | 0 |
| `deduped` | 0 | 3 | 3 |
| `appraised` | 0 | 8 | 8 |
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
| `held_count` (job fires stopped) | 0 | 66 |
| `held_by` | `{}` | `{"mind_appraise": 33, "mind_residents:intents": 33}` |
| `total_hold_s` | 0.0 | 313.179 |
| `last_hold_s` | None | 27.842 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-06T23:32:59.648Z", "state": "feel"}`.

Window: `2026-09-06T23:26:18Z` .. `2026-09-06T23:33:34Z`.

### The appraiser's own ledger rows

8 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|
| 1 | 2026-09-06T23:26:45.752Z | a |  | 1 | calm | hold | None |
| 2 | 2026-09-06T23:27:35.530Z | a |  | 2 | calm | hold | None |
| 3 | 2026-09-06T23:28:47.268Z | a | note | 2 | curiosity | note | None |
| 4 | 2026-09-06T23:29:17.102Z | a |  | 1 | calm | hold | None |
| 5 | 2026-09-06T23:29:45.664Z | a |  | 1 | calm | hold | None |
| 6 | 2026-09-06T23:30:36.037Z | a |  | 1 | calm | hold | None |
| 7 | 2026-09-06T23:31:16.313Z | a | note | 2 | curiosity | note | None |
| 8 | 2026-09-06T23:33:06.119Z | a |  | 2 | curiosity | feel | None |

Gap between appraisals: p50 49.8 s, max 109.8 s, mean 54.3 s (the job's cadence is 10 s; a long gap is the dedupe, the presence gate, or the hold).

### Tier A decode, with TTS and without

10 audio window(s) from `turn_marks`; 82 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 21 | 6.2 | 9.2 | 5.0 | 29.0 | 30.0 |
| Tier A, not under TTS | 18 | 9.7 | 9.7 | 5.4 | 42.0 | 1.8 |
| Tier A, the appraiser only | 8 | - | - | - | 42.0 | 0.0 |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 10 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall | 2026-09-06T23:26:22.038+00:00 | None | 19.435 | 1 | - | no |
| 2 | embed | recall.write | 2026-09-06T23:26:22.049+00:00 | None | 30.098 | 1 | - | no |
| 3 | a | turn | 2026-09-06T23:26:24.443+00:00 | 635.87 | 2396.385 | 17 | 9.7 | no |
| 4 | embed | recall.write | 2026-09-06T23:26:24.482+00:00 | None | 15.215 | 1 | - | no |
| 5 | b | mind.intent | 2026-09-06T23:26:41.769+00:00 | 2170.135 | 2170.189 | 18 | - | no |
| 6 | a | history_summary | 2026-09-06T23:26:42.848+00:00 | None | 30001.841 | None | - | r26cb5113128c |
| 7 | a | appraiser | 2026-09-06T23:26:45.745+00:00 | 6152.543 | 6152.572 | 41 | - | no |
| 8 | embed | recall.write | 2026-09-06T23:26:49.653+00:00 | None | 29.104 | 1 | - | no |
| 9 | embed | recall | 2026-09-06T23:26:49.655+00:00 | None | 32.068 | 1 | - | no |
| 10 | a | turn | 2026-09-06T23:26:53.666+00:00 | 1804.955 | 4000.38 | None | - | no |
| 11 | a | turn | 2026-09-06T23:27:04.709+00:00 | 1463.056 | 7434.512 | 30 | 5.0 | r6dba60518e29 |
| 12 | embed | recall.write | 2026-09-06T23:27:04.756+00:00 | None | 42.964 | 1 | - | r6dba60518e29 |
| 13 | a | history_summary | 2026-09-06T23:27:12.851+00:00 | None | 30000.865 | None | - | r6dba60518e29 |
| 14 | b | mind.intent | 2026-09-06T23:27:31.774+00:00 | 2168.85 | 2168.894 | 18 | - | no |
| 15 | a | appraiser | 2026-09-06T23:27:35.523+00:00 | 5923.753 | 5923.781 | 42 | - | no |
| 16 | embed | recall.write | 2026-09-06T23:27:37.320+00:00 | None | 24.725 | 1 | - | no |
| 17 | embed | recall | 2026-09-06T23:27:37.322+00:00 | None | 27.817 | 1 | - | no |
| 18 | a | turn | 2026-09-06T23:27:40.230+00:00 | 793.92 | 2895.739 | None | - | no |
| 19 | a | history_summary | 2026-09-06T23:27:42.855+00:00 | None | 30002.026 | None | - | r6dba60518e29 |
| 20 | a | turn | 2026-09-06T23:27:55.676+00:00 | 1069.29 | 12250.374 | 69 | 6.2 | raf0ba79c4d03 |
| 21 | embed | recall.write | 2026-09-06T23:27:55.749+00:00 | None | 68.948 | 1 | 14.5 | raf0ba79c4d03 |
| 22 | a | history_summary | 2026-09-06T23:28:25.683+00:00 | None | 30001.578 | None | - | raf0ba79c4d03 |
| 23 | embed | recall | 2026-09-06T23:28:42.027+00:00 | None | 17.951 | 1 | - | no |
| 24 | embed | recall.write | 2026-09-06T23:28:42.040+00:00 | None | 30.25 | 1 | - | no |
| 25 | b | mind.intent | 2026-09-06T23:28:44.038+00:00 | 4424.671 | 4424.688 | 37 | - | no |
| 26 | a | turn | 2026-09-06T23:28:45.473+00:00 | 1467.263 | 3435.338 | None | - | no |
| 27 | a | appraiser | 2026-09-06T23:28:47.263+00:00 | 7654.593 | 7654.618 | 44 | - | no |
| 28 | a | turn | 2026-09-06T23:28:50.655+00:00 | 1095.272 | 2717.475 | 15 | 9.2 | r9b331f51848f |
| 29 | embed | recall.write | 2026-09-06T23:28:50.681+00:00 | None | 22.862 | 1 | - | r9b331f51848f |
| 30 | b | mind.intent | 2026-09-06T23:29:13.813+00:00 | 4185.947 | 4185.975 | 35 | - | no |
| 31 | embed | recall.write | 2026-09-06T23:29:14.472+00:00 | None | 24.554 | 1 | - | no |
| 32 | embed | recall | 2026-09-06T23:29:14.476+00:00 | None | 28.683 | 1 | - | no |
| 33 | a | appraiser | 2026-09-06T23:29:17.093+00:00 | 7480.14 | 7480.182 | 42 | - | no |
| 34 | a | turn | 2026-09-06T23:29:17.321+00:00 | 846.251 | 2835.043 | None | - | no |
| 35 | a | history_summary | 2026-09-06T23:29:20.661+00:00 | None | 30001.975 | None | - | r9b331f51848f |
| 36 | a | turn | 2026-09-06T23:29:23.925+00:00 | 1251.243 | 3011.297 | 9 | 5.1 | rad848537372e |
| 37 | embed | recall.write | 2026-09-06T23:29:23.956+00:00 | None | 25.819 | 1 | - | rad848537372e |
| 38 | b | mind.intent | 2026-09-06T23:29:42.030+00:00 | 2403.59 | 2403.641 | 20 | - | no |
| 39 | a | appraiser | 2026-09-06T23:29:45.655+00:00 | 6036.84 | 6036.884 | 42 | - | no |
| 40 | embed | recall.write | 2026-09-06T23:29:47.916+00:00 | None | 23.825 | 1 | - | no |
| 41 | embed | recall | 2026-09-06T23:29:47.918+00:00 | None | 25.78 | 1 | - | no |
| 42 | a | turn | 2026-09-06T23:29:49.226+00:00 | 870.306 | 1302.143 | None | - | no |
| 43 | a | history_summary | 2026-09-06T23:29:53.933+00:00 | None | 30001.904 | None | - | rad848537372e |
| 44 | a | turn | 2026-09-06T23:29:58.802+00:00 | 1410.24 | 5973.099 | 33 | 7.2 | r17a5204f924c |
| 45 | embed | recall.write | 2026-09-06T23:29:58.839+00:00 | None | 34.969 | 1 | - | r17a5204f924c |
| 46 | a | history_summary | 2026-09-06T23:30:28.808+00:00 | None | 30002.629 | None | - | r17a5204f924c |
| 47 | b | mind.intent | 2026-09-06T23:30:31.833+00:00 | 2188.689 | 2188.745 | 18 | - | no |
| 48 | embed | recall.write | 2026-09-06T23:30:33.020+00:00 | None | 20.636 | 1 | - | no |
| 49 | embed | recall | 2026-09-06T23:30:33.022+00:00 | None | 23.369 | 1 | - | no |
| 50 | a | turn | 2026-09-06T23:30:35.790+00:00 | 926.109 | 2759.836 | None | - | no |
| 51 | a | appraiser | 2026-09-06T23:30:36.032+00:00 | 6407.569 | 6407.623 | 44 | - | no |
| 52 | a | turn | 2026-09-06T23:30:42.363+00:00 | 1367.632 | 5642.466 | 29 | 6.8 | rd60d9b5b61f2 |
| 53 | embed | recall.write | 2026-09-06T23:30:42.407+00:00 | None | 38.866 | 1 | - | rd60d9b5b61f2 |
| 54 | b | mind.intent | 2026-09-06T23:31:11.808+00:00 | 2171.815 | 2171.868 | 18 | - | no |
| 55 | a | history_summary | 2026-09-06T23:31:12.394+00:00 | None | 30002.063 | None | - | rd60d9b5b61f2 |
| 56 | embed | recall.write | 2026-09-06T23:31:14.325+00:00 | None | 14.451 | 1 | - | no |
| 57 | embed | recall | 2026-09-06T23:31:14.328+00:00 | None | 18.359 | 1 | - | no |
| 58 | a | appraiser | 2026-09-06T23:31:16.307+00:00 | 6674.031 | 6674.086 | 45 | - | no |
| 59 | a | turn | 2026-09-06T23:31:18.318+00:00 | 903.46 | 3982.255 | 30 | 9.7 | no |
| 60 | embed | recall.write | 2026-09-06T23:31:18.343+00:00 | None | 17.059 | 1 | - | no |
| 61 | embed | recall | 2026-09-06T23:31:18.348+00:00 | None | 24.144 | 1 | - | no |
| 62 | embed | recall.write | 2026-09-06T23:31:18.359+00:00 | None | 36.305 | 1 | - | no |
| 63 | b | mind.intent | 2026-09-06T23:31:22.999+00:00 | 3359.591 | 3359.629 | 18 | - | reb2fb10f44ac |
| 64 | a | turn | 2026-09-06T23:31:26.521+00:00 | 2326.633 | 8164.416 | None | - | reb2fb10f44ac |
| 65 | b | mind.intent | 2026-09-06T23:31:28.246+00:00 | 5246.361 | 5246.403 | 28 | - | reb2fb10f44ac |
| 66 | a | turn | 2026-09-06T23:31:40.791+00:00 | 1444.048 | 10269.04 | 54 | 6.1 | reb2fb10f44ac |
| 67 | embed | recall.write | 2026-09-06T23:31:40.851+00:00 | None | 55.107 | 1 | 18.1 | r88fb92c50e51 |
| 68 | a | history_summary | 2026-09-06T23:31:48.327+00:00 | None | 30002.079 | None | - | reb2fb10f44ac |
| 69 | embed | recall.write | 2026-09-06T23:31:52.397+00:00 | None | 22.972 | 1 | - | r88fb92c50e51 |
| 70 | embed | recall | 2026-09-06T23:31:52.400+00:00 | None | 26.418 | 1 | - | r88fb92c50e51 |
| 71 | a | turn | 2026-09-06T23:31:58.148+00:00 | 2229.771 | 5738.885 | None | - | r88fb92c50e51 |
| 72 | a | turn | 2026-09-06T23:32:08.794+00:00 | 2182.5 | 6645.134 | 29 | 6.5 | r88fb92c50e51 |
| 73 | embed | recall.write | 2026-09-06T23:32:08.835+00:00 | None | 36.748 | 1 | - | r88fb92c50e51 |
| 74 | a | history_summary | 2026-09-06T23:32:18.331+00:00 | None | 30002.28 | None | - | r88fb92c50e51 |
| 75 | a | history_summary | 2026-09-06T23:32:48.335+00:00 | None | 30001.593 | None | - | r88fb92c50e51 |
| 76 | b | mind.intent | 2026-09-06T23:33:01.788+00:00 | 2134.317 | 2134.364 | 18 | - | no |
| 77 | embed | recall.write | 2026-09-06T23:33:03.870+00:00 | None | 26.861 | 1 | - | no |
| 78 | embed | recall | 2026-09-06T23:33:03.872+00:00 | None | 29.019 | 1 | - | no |
| 79 | a | appraiser | 2026-09-06T23:33:06.111+00:00 | 6461.828 | 6461.87 | 43 | - | no |
| 80 | a | turn | 2026-09-06T23:33:07.566+00:00 | 1156.087 | 3686.061 | None | - | no |
| 81 | a | turn | 2026-09-06T23:33:15.112+00:00 | 1925.762 | 6740.707 | 26 | 5.4 | no |
| 82 | embed | recall.write | 2026-09-06T23:33:15.187+00:00 | None | 41.174 | 1 | - | no |

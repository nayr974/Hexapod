# `A1-local` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A1-local/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T11:35:37+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 16 | 32 | 16 |
| `absent` | 16 | 32 | 16 |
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
| `holds` (times taken) | 0 | 10 |
| `releases` | 0 | 10 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 39 |
| `held_by` | `{}` | `{"mind_appraise": 19, "mind_residents:intents": 19, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 187.523 |
| `last_hold_s` | None | 22.569 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T10:59:36.100Z", "state": "absent"}`.

Window: `2026-09-07T10:54:10Z` .. `2026-09-07T11:00:02Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 76 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 14 | 6.5 | 9.1 | 5.0 | 41.0 | 5.6 |
| Tier A, not under TTS | 19 | 11.3 | 21.3 | 7.1 | 3.0 | 0.7 |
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
| 1 | embed | recall | 2026-09-07T10:54:19.718+00:00 | None | 16.388 | 1 | - | no |
| 2 | embed | recall.write | 2026-09-07T10:54:19.728+00:00 | None | 26.069 | 1 | - | no |
| 3 | a | turn | 2026-09-07T10:54:20.285+00:00 | 324.839 | 560.563 | None | - | no |
| 4 | a | turn | 2026-09-07T10:54:27.790+00:00 | 673.986 | 6687.037 | 45 | 7.5 | r46c810b7b4fb |
| 5 | embed | recall.write | 2026-09-07T10:54:27.837+00:00 | None | 43.271 | 1 | - | r46c810b7b4fb |
| 6 | a | warm | 2026-09-07T10:54:40.775+00:00 | 2000.409 | 2697.113 | 8 | 11.5 | no |
| 7 | b | mind.intent | 2026-09-07T10:54:47.697+00:00 | 1632.034 | 1632.08 | 18 | - | no |
| 8 | embed | recall.write | 2026-09-07T10:54:52.128+00:00 | None | 13.122 | 1 | - | no |
| 9 | embed | recall | 2026-09-07T10:54:52.131+00:00 | None | 16.226 | 1 | - | no |
| 10 | a | turn | 2026-09-07T10:54:53.304+00:00 | 323.506 | 1168.842 | None | - | no |
| 11 | a | turn | 2026-09-07T10:54:55.230+00:00 | 682.365 | 1120.817 | 3 | 6.8 | r7f3bd0676cee |
| 12 | embed | recall.write | 2026-09-07T10:54:55.255+00:00 | None | 17.245 | 1 | - | r7f3bd0676cee |
| 13 | a | warm | 2026-09-07T10:55:00.696+00:00 | 2028.965 | 2222.273 | 3 | 15.5 | no |
| 14 | b | mind.intent | 2026-09-07T10:55:07.034+00:00 | 964.072 | 964.112 | 18 | - | no |
| 15 | embed | recall | 2026-09-07T10:55:10.337+00:00 | None | 13.496 | 1 | - | no |
| 16 | embed | recall.write | 2026-09-07T10:55:10.342+00:00 | None | 18.88 | 1 | - | no |
| 17 | a | turn | 2026-09-07T10:55:12.848+00:00 | 328.202 | 2506.335 | None | - | no |
| 18 | a | turn | 2026-09-07T10:55:17.397+00:00 | 717.094 | 3738.546 | 15 | 5.0 | r7a67e0859d48 |
| 19 | embed | recall.write | 2026-09-07T10:55:17.435+00:00 | None | 34.123 | 1 | - | r7a67e0859d48 |
| 20 | a | warm | 2026-09-07T10:55:29.427+00:00 | 3587.697 | 4011.614 | 3 | 7.1 | no |
| 21 | b | mind.intent | 2026-09-07T10:55:29.890+00:00 | 3823.494 | 3823.543 | 33 | - | no |
| 22 | embed | recall.write | 2026-09-07T10:55:36.739+00:00 | None | 8.935 | 1 | - | no |
| 23 | embed | recall | 2026-09-07T10:55:36.746+00:00 | None | 15.945 | 1 | - | no |
| 24 | a | turn | 2026-09-07T10:55:37.439+00:00 | 351.208 | 686.96 | None | - | no |
| 25 | a | turn | 2026-09-07T10:55:39.967+00:00 | 722.476 | 1712.754 | 9 | 9.1 | r21354443a7db |
| 26 | embed | recall.write | 2026-09-07T10:55:39.994+00:00 | None | 19.707 | 1 | - | r21354443a7db |
| 27 | a | warm | 2026-09-07T10:55:45.415+00:00 | 2134.438 | 2841.232 | 8 | 11.3 | no |
| 28 | b | mind.intent | 2026-09-07T10:55:47.921+00:00 | 1850.193 | 1850.234 | 35 | - | no |
| 29 | embed | recall.write | 2026-09-07T10:55:55.137+00:00 | None | 11.609 | 1 | - | no |
| 30 | embed | recall | 2026-09-07T10:55:55.147+00:00 | None | 20.981 | 1 | - | no |
| 31 | b | mind.intent | 2026-09-07T10:55:58.548+00:00 | 2465.792 | 2465.809 | 20 | - | no |
| 32 | a | turn | 2026-09-07T10:56:15.070+00:00 | None | 19914.581 | 181 | 9.1 | no |
| 33 | a | turn | 2026-09-07T10:56:21.274+00:00 | 548.494 | 6197.801 | 41 | 7.3 | ra2da3f9904fc |
| 34 | embed | recall.write | 2026-09-07T10:56:21.320+00:00 | None | 38.477 | 1 | - | ra2da3f9904fc |
| 35 | a | warm | 2026-09-07T10:56:32.143+00:00 | 2173.847 | 2269.343 | 2 | 20.9 | no |
| 36 | embed | recall | 2026-09-07T10:56:41.554+00:00 | None | 19.282 | 1 | - | no |
| 37 | embed | recall.write | 2026-09-07T10:56:41.560+00:00 | None | 25.42 | 1 | - | no |
| 38 | b | mind.intent | 2026-09-07T10:56:48.318+00:00 | 2232.406 | 2232.481 | 18 | - | no |
| 39 | a | turn | 2026-09-07T10:56:51.510+00:00 | None | 9951.361 | 83 | 8.3 | no |
| 40 | a | turn | 2026-09-07T10:57:08.861+00:00 | 503.849 | 17343.005 | 108 | 6.4 | rd88fb0ede5a6 |
| 41 | a | turn | 2026-09-07T10:57:12.095+00:00 | 594.571 | 3226.799 | 25 | 9.5 | rd88fb0ede5a6 |
| 42 | embed | recall.write | 2026-09-07T10:57:12.150+00:00 | None | 43.452 | 1 | - | rd88fb0ede5a6 |
| 43 | a | warm | 2026-09-07T10:57:19.150+00:00 | 2223.834 | 2317.523 | 2 | 21.3 | no |
| 44 | embed | recall.write | 2026-09-07T10:57:27.655+00:00 | None | 10.722 | 1 | - | no |
| 45 | embed | recall | 2026-09-07T10:57:27.657+00:00 | None | 12.688 | 1 | - | no |
| 46 | a | turn | 2026-09-07T10:57:29.147+00:00 | 328.954 | 1486.11 | None | - | no |
| 47 | a | turn | 2026-09-07T10:57:34.234+00:00 | 760.165 | 4280.347 | 21 | 6.0 | rbf8078421a3f |
| 48 | embed | recall.write | 2026-09-07T10:57:34.273+00:00 | None | 33.969 | 1 | - | rbf8078421a3f |
| 49 | a | warm | 2026-09-07T10:57:41.020+00:00 | 2271.08 | 2364.449 | 2 | 21.4 | no |
| 50 | b | mind.intent | 2026-09-07T10:57:47.072+00:00 | 979.264 | 979.305 | 18 | - | no |
| 51 | embed | recall | 2026-09-07T10:57:49.213+00:00 | None | 11.586 | 1 | - | no |
| 52 | embed | recall.write | 2026-09-07T10:57:49.217+00:00 | None | 15.883 | 1 | - | no |
| 53 | b | mind.intent | 2026-09-07T10:57:58.338+00:00 | 2242.121 | 2242.145 | 18 | - | no |
| 54 | a | turn | 2026-09-07T10:58:01.947+00:00 | None | 12730.247 | 102 | 8.0 | no |
| 55 | a | turn | 2026-09-07T10:58:12.778+00:00 | 721.337 | 10823.82 | 69 | 6.8 | rd7735314613d |
| 56 | embed | recall.write | 2026-09-07T10:58:12.801+00:00 | None | 18.787 | 1 | - | rd7735314613d |
| 57 | embed | recall | 2026-09-07T10:58:12.812+00:00 | None | 29.739 | 1 | - | rd7735314613d |
| 58 | embed | recall.write | 2026-09-07T10:58:12.837+00:00 | None | 55.532 | 1 | 18.0 | rd7735314613d |
| 59 | a | turn | 2026-09-07T10:58:18.291+00:00 | 2289.335 | 5470.895 | None | - | rd7735314613d |
| 60 | a | history_summary | 2026-09-07T10:58:25.252+00:00 | 724.875 | 31016.567 | 184 | 6.1 | rd7735314613d |
| 61 | a | turn | 2026-09-07T10:58:28.934+00:00 | 1282.582 | 6641.765 | 35 | 6.5 | rd7735314613d |
| 62 | embed | recall.write | 2026-09-07T10:58:28.990+00:00 | None | 50.133 | 1 | 19.9 | rd7735314613d |
| 63 | a | warm | 2026-09-07T10:58:51.203+00:00 | 2011.961 | 2214.075 | 3 | 14.8 | no |
| 64 | embed | recall.write | 2026-09-07T10:58:57.588+00:00 | None | 25.947 | 1 | - | no |
| 65 | embed | recall | 2026-09-07T10:58:57.590+00:00 | None | 28.734 | 1 | - | no |
| 66 | b | mind.intent | 2026-09-07T10:58:57.609+00:00 | 1508.751 | 1508.787 | 28 | - | no |
| 67 | a | turn | 2026-09-07T10:58:59.312+00:00 | 356.949 | 1710.557 | None | - | no |
| 68 | a | turn | 2026-09-07T10:59:10.082+00:00 | 688.929 | 9959.296 | 58 | 6.3 | r286c55347f45 |
| 69 | embed | recall.write | 2026-09-07T10:59:10.121+00:00 | None | 34.161 | 1 | - | r286c55347f45 |
| 70 | a | warm | 2026-09-07T10:59:26.283+00:00 | 2043.351 | 2312.927 | 3 | 11.1 | no |
| 71 | b | mind.intent | 2026-09-07T10:59:27.296+00:00 | 1191.691 | 1191.732 | 18 | - | no |
| 72 | embed | recall.write | 2026-09-07T10:59:37.627+00:00 | None | 14.024 | 1 | - | no |
| 73 | embed | recall | 2026-09-07T10:59:37.631+00:00 | None | 18.725 | 1 | - | no |
| 74 | a | turn | 2026-09-07T10:59:39.630+00:00 | 344.128 | 1993.823 | None | - | no |
| 75 | a | turn | 2026-09-07T10:59:49.467+00:00 | 717.004 | 9023.7 | 47 | 5.7 | re664f7c69df5 |
| 76 | embed | recall.write | 2026-09-07T10:59:49.529+00:00 | None | 56.145 | 1 | 17.8 | re664f7c69df5 |

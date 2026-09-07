# `appraiser-yield-recheck` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-yield-recheck/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T00:21:42+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 0 | 13 | 13 |
| `absent` | 0 | 0 | 0 |
| `held` | 0 | 0 | 0 |
| `deduped` | 0 | 2 | 2 |
| `appraised` | 0 | 7 | 7 |
| `contract_failures` | 0 | 0 | 0 |
| `unreachable` | 0 | 4 | 4 |
| `acts` | 0 | 0 | 0 |
| `proposals_made` | 0 | 0 | 0 |
| `proposals_delivered` | 0 | 0 | 0 |
| `proposals_consumed` | 0 | 0 | 0 |
| `proposals_declined` | 0 | 0 | 0 |

| hold | before | after |
|---|---|---|
| `enabled` | True | True |
| `active` | False | False |
| `holds` (times taken) | 0 | 24 |
| `releases` | 0 | 24 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 8 |
| `held_by` | `{}` | `{"mind_appraise": 4, "mind_residents:intents": 4}` |
| `total_hold_s` | 0.0 | 30.339 |
| `last_hold_s` | None | 5.386 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T00:21:28.163Z", "state": "hold"}`.

Window: `2026-09-07T00:18:24Z` .. `2026-09-07T00:21:42Z`.

### The appraiser's own ledger rows

11 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|
| 1 | 2026-09-07T00:18:38.139Z | a | appraiser unreachable | 0 | calm | hold | None |
| 2 | 2026-09-07T00:18:58.144Z | a | appraiser unreachable | 0 | calm | hold | None |
| 3 | 2026-09-07T00:19:13.518Z | a | note | 2 | curiosity | note | None |
| 4 | 2026-09-07T00:19:27.951Z | a | note | 2 | curiosity | note | None |
| 5 | 2026-09-07T00:19:38.151Z | a | appraiser unreachable | 0 | calm | hold | None |
| 6 | 2026-09-07T00:19:57.184Z | a |  | 1 | calm | hold | None |
| 7 | 2026-09-07T00:20:16.650Z | a | note | 2 | curiosity | note | None |
| 8 | 2026-09-07T00:20:34.623Z | a |  | 2 | calm | hold | None |
| 9 | 2026-09-07T00:20:58.170Z | a | appraiser unreachable | 0 | calm | hold | None |
| 10 | 2026-09-07T00:21:12.814Z | a |  | 2 | calm | hold | None |
| 11 | 2026-09-07T00:21:33.961Z | a |  | 2 | calm | hold | None |

Gap between appraisals: p50 19.0 s, max 23.5 s, mean 17.6 s (the job's cadence is 10 s; a long gap is the dedupe, the presence gate, or the hold).

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 101 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 11 | 4.9 | 9.6 | 3.2 | 8.0 | 1.6 |
| Tier A, not under TTS | 26 | 6.9 | 11.5 | 4.8 | 16.0 | 0.9 |
| Tier A, the appraiser only | 11 | - | - | - | 42.0 | 0.0 |
| Tier A, the appraiser under TTS | 2 | - | - | - | - | 10.0 |
| Tier B (the floor classifier and friends) | 28 | - | - | - | 18.0 | 0.0 |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-07T00:18:28.471+00:00 | None | 18.803 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T00:18:28.474+00:00 | None | 23.036 | 1 | - | no |
| 3 | a | turn | 2026-09-07T00:18:30.290+00:00 | 926.061 | 1807.293 | 5 | 5.7 | no |
| 4 | embed | recall.write | 2026-09-07T00:18:30.303+00:00 | None | 10.645 | 1 | - | no |
| 5 | b | mind.intent | 2026-09-07T00:18:30.358+00:00 | 2216.965 | 2216.982 | 18 | - | no |
| 6 | b | mind.intent | 2026-09-07T00:18:32.755+00:00 | 2396.116 | 2396.158 | 18 | - | no |
| 7 | a | warm | 2026-09-07T00:18:37.685+00:00 | 4723.254 | 7090.516 | 8 | 3.4 | r2b08f1bd907e |
| 8 | b | mind.intent | 2026-09-07T00:18:38.062+00:00 | 5306.844 | 5306.868 | 33 | - | r2b08f1bd907e |
| 9 | a | appraiser | 2026-09-07T00:18:38.137+00:00 | None | 10001.077 | None | - | r2b08f1bd907e |
| 10 | embed | recall.write | 2026-09-07T00:18:49.410+00:00 | None | 21.666 | 1 | - | no |
| 11 | embed | recall | 2026-09-07T00:18:49.411+00:00 | None | 23.238 | 1 | - | no |
| 12 | b | mind.intent | 2026-09-07T00:18:52.283+00:00 | 4140.995 | 4141.046 | 35 | - | no |
| 13 | a | turn | 2026-09-07T00:18:53.839+00:00 | 1068.747 | 4420.358 | 16 | 4.8 | no |
| 14 | embed | recall.write | 2026-09-07T00:18:53.867+00:00 | None | 23.27 | 1 | - | no |
| 15 | embed | recall.write | 2026-09-07T00:18:53.869+00:00 | None | 22.44 | 1 | - | no |
| 16 | embed | recall | 2026-09-07T00:18:53.872+00:00 | None | 26.495 | 1 | - | no |
| 17 | b | mind.intent | 2026-09-07T00:18:54.838+00:00 | 2554.751 | 2554.767 | 20 | - | no |
| 18 | b | mind.intent | 2026-09-07T00:18:57.228+00:00 | 2389.183 | 2389.209 | 18 | - | no |
| 19 | a | appraiser | 2026-09-07T00:18:58.139+00:00 | None | 10001.333 | None | - | no |
| 20 | a | warm | 2026-09-07T00:18:59.485+00:00 | 4960.187 | 5299.031 | 2 | 5.9 | r00fa45f28487 |
| 21 | b | mind.intent | 2026-09-07T00:19:01.316+00:00 | 3173.409 | 3173.43 | 18 | - | no |
| 22 | a | turn | 2026-09-07T00:19:02.520+00:00 | 3699.655 | 8640.789 | 16 | 3.2 | r00fa45f28487 |
| 23 | embed | recall.write | 2026-09-07T00:19:02.543+00:00 | None | 18.687 | 1 | - | no |
| 24 | b | mind.intent | 2026-09-07T00:19:03.480+00:00 | 2162.839 | 2162.858 | 18 | - | no |
| 25 | a | warm | 2026-09-07T00:19:07.961+00:00 | 4515.124 | 5139.911 | 3 | 4.8 | no |
| 26 | b | mind.intent | 2026-09-07T00:19:08.241+00:00 | 4761.082 | 4761.102 | 33 | - | no |
| 27 | embed | recall.write | 2026-09-07T00:19:13.098+00:00 | None | 23.728 | 1 | - | no |
| 28 | embed | recall | 2026-09-07T00:19:13.101+00:00 | None | 27.182 | 1 | - | no |
| 29 | a | appraiser | 2026-09-07T00:19:13.514+00:00 | 5371.224 | 5371.251 | 43 | - | no |
| 30 | a | turn | 2026-09-07T00:19:15.218+00:00 | 582.014 | 2106.33 | 16 | 10.5 | no |
| 31 | embed | recall.write | 2026-09-07T00:19:15.238+00:00 | None | 16.463 | 1 | - | no |
| 32 | a | warm | 2026-09-07T00:19:20.290+00:00 | 3876.506 | 4775.066 | 5 | 5.6 | no |
| 33 | b | mind.intent | 2026-09-07T00:19:22.324+00:00 | 4178.954 | 4178.98 | 35 | - | no |
| 34 | b | mind.intent | 2026-09-07T00:19:24.828+00:00 | 2478.212 | 2478.246 | 20 | - | no |
| 35 | b | mind.intent | 2026-09-07T00:19:27.096+00:00 | 2267.026 | 2267.063 | 18 | - | no |
| 36 | a | appraiser | 2026-09-07T00:19:27.944+00:00 | 9802.577 | 9802.649 | 45 | - | no |
| 37 | embed | recall.write | 2026-09-07T00:19:28.973+00:00 | None | 19.05 | 1 | - | no |
| 38 | embed | recall | 2026-09-07T00:19:28.975+00:00 | None | 21.407 | 1 | - | no |
| 39 | b | mind.intent | 2026-09-07T00:19:30.283+00:00 | 2135.484 | 2135.532 | 18 | - | no |
| 40 | b | mind.intent | 2026-09-07T00:19:32.552+00:00 | 2268.128 | 2268.202 | 18 | - | no |
| 41 | a | turn | 2026-09-07T00:19:33.925+00:00 | 1185.567 | 4940.073 | 18 | 4.8 | no |
| 42 | embed | recall.write | 2026-09-07T00:19:33.946+00:00 | None | 16.807 | 1 | - | no |
| 43 | b | mind.intent | 2026-09-07T00:19:36.093+00:00 | 3539.701 | 3539.722 | 28 | - | no |
| 44 | a | appraiser | 2026-09-07T00:19:38.146+00:00 | None | 10002.215 | None | - | no |
| 45 | a | warm | 2026-09-07T00:19:39.084+00:00 | 4120.853 | 4776.913 | 3 | 4.6 | r4f5d492947e6 |
| 46 | b | mind.intent | 2026-09-07T00:19:40.708+00:00 | 2558.635 | 2558.664 | 18 | - | no |
| 47 | b | mind.intent | 2026-09-07T00:19:41.437+00:00 | 728.709 | 728.751 | 13 | - | no |
| 48 | b | mind.intent | 2026-09-07T00:19:42.426+00:00 | 988.453 | 988.501 | 18 | - | no |
| 49 | b | mind.intent | 2026-09-07T00:19:50.291+00:00 | 2138.645 | 2138.715 | 18 | - | no |
| 50 | embed | recall.write | 2026-09-07T00:19:53.474+00:00 | None | 18.875 | 1 | - | no |
| 51 | embed | recall | 2026-09-07T00:19:53.479+00:00 | None | 24.443 | 1 | - | no |
| 52 | b | mind.intent | 2026-09-07T00:19:54.453+00:00 | 4160.991 | 4161.014 | 34 | - | no |
| 53 | a | appraiser | 2026-09-07T00:19:57.178+00:00 | 9030.647 | 9030.664 | 39 | - | no |
| 54 | a | turn | 2026-09-07T00:19:57.824+00:00 | 1022.226 | 4330.343 | 16 | 4.8 | no |
| 55 | embed | recall.write | 2026-09-07T00:19:57.843+00:00 | None | 15.208 | 1 | - | no |
| 56 | b | mind.intent | 2026-09-07T00:19:58.270+00:00 | 3815.697 | 3815.736 | 33 | - | no |
| 57 | a | warm | 2026-09-07T00:20:01.579+00:00 | 2937.267 | 3370.548 | 3 | 6.9 | no |
| 58 | b | mind.intent | 2026-09-07T00:20:12.349+00:00 | 4192.308 | 4192.33 | 35 | - | no |
| 59 | embed | recall | 2026-09-07T00:20:13.792+00:00 | None | 19.083 | 1 | - | no |
| 60 | embed | recall.write | 2026-09-07T00:20:13.800+00:00 | None | 26.955 | 1 | - | no |
| 61 | b | mind.intent | 2026-09-07T00:20:14.617+00:00 | 2266.986 | 2267.017 | 18 | - | no |
| 62 | a | turn | 2026-09-07T00:20:16.412+00:00 | 1021.887 | 2613.182 | 16 | 10.1 | no |
| 63 | embed | recall.write | 2026-09-07T00:20:16.432+00:00 | None | 15.559 | 1 | - | no |
| 64 | a | appraiser | 2026-09-07T00:20:16.646+00:00 | 8493.365 | 8493.435 | 46 | - | no |
| 65 | a | warm | 2026-09-07T00:20:20.917+00:00 | 3389.662 | 4085.825 | 8 | 11.5 | no |
| 66 | embed | recall.write | 2026-09-07T00:20:29.787+00:00 | None | 16.687 | 1 | - | no |
| 67 | embed | recall | 2026-09-07T00:20:29.790+00:00 | None | 19.811 | 1 | - | no |
| 68 | b | mind.intent | 2026-09-07T00:20:30.286+00:00 | 2122.287 | 2122.304 | 18 | - | no |
| 69 | a | turn | 2026-09-07T00:20:32.293+00:00 | 886.232 | 2497.489 | 16 | 9.9 | no |
| 70 | embed | recall.write | 2026-09-07T00:20:32.314+00:00 | None | 13.371 | 1 | - | no |
| 71 | a | appraiser | 2026-09-07T00:20:34.618+00:00 | 6460.647 | 6460.665 | 42 | - | no |
| 72 | b | mind.intent | 2026-09-07T00:20:40.345+00:00 | 2179.408 | 2179.436 | 18 | - | no |
| 73 | a | history_summary | 2026-09-07T00:20:41.085+00:00 | 20166.984 | 20167.031 | 156 | - | no |
| 74 | a | warm | 2026-09-07T00:20:43.098+00:00 | 1116.158 | 1818.903 | 8 | 11.4 | no |
| 75 | a | warm | 2026-09-07T00:20:44.605+00:00 | 1148.842 | 1342.338 | 3 | 15.5 | no |
| 76 | embed | recall.write | 2026-09-07T00:20:47.530+00:00 | None | 6.277 | 1 | - | no |
| 77 | embed | recall | 2026-09-07T00:20:47.531+00:00 | None | 7.089 | 1 | - | no |
| 78 | b | mind.intent | 2026-09-07T00:20:50.360+00:00 | 2189.874 | 2189.898 | 18 | - | no |
| 79 | a | turn | 2026-09-07T00:20:51.021+00:00 | 336.403 | 3488.066 | 18 | 5.7 | no |
| 80 | embed | recall.write | 2026-09-07T00:20:51.042+00:00 | None | 16.79 | 1 | - | no |
| 81 | embed | recall | 2026-09-07T00:20:51.044+00:00 | None | 17.235 | 1 | - | no |
| 82 | embed | recall.write | 2026-09-07T00:20:51.055+00:00 | None | 27.318 | 1 | - | no |
| 83 | a | warm | 2026-09-07T00:20:55.560+00:00 | 3272.605 | 4189.328 | 5 | 5.5 | r4524425e507b |
| 84 | a | turn | 2026-09-07T00:20:56.984+00:00 | 2209.907 | 5931.039 | 16 | 4.3 | r4524425e507b |
| 85 | embed | recall.write | 2026-09-07T00:20:57.008+00:00 | None | 18.582 | 1 | - | no |
| 86 | a | appraiser | 2026-09-07T00:20:58.164+00:00 | None | 10000.939 | None | - | r4524425e507b |
| 87 | b | mind.intent | 2026-09-07T00:21:02.358+00:00 | 4190.431 | 4190.452 | 28 | - | rdb7be59ca703 |
| 88 | a | warm | 2026-09-07T00:21:03.474+00:00 | 4491.767 | 6138.814 | 8 | 4.9 | rdb7be59ca703 |
| 89 | embed | recall.write | 2026-09-07T00:21:09.544+00:00 | None | 26.483 | 1 | - | no |
| 90 | embed | recall | 2026-09-07T00:21:09.547+00:00 | None | 29.496 | 1 | - | no |
| 91 | a | turn | 2026-09-07T00:21:12.356+00:00 | 575.925 | 2799.264 | 22 | 9.9 | no |
| 92 | embed | recall.write | 2026-09-07T00:21:12.383+00:00 | None | 21.856 | 1 | - | no |
| 93 | a | appraiser | 2026-09-07T00:21:12.811+00:00 | 4646.654 | 4646.706 | 41 | - | no |
| 94 | a | warm | 2026-09-07T00:21:17.237+00:00 | 3069.194 | 4581.408 | 8 | 5.3 | re7ef69cc3b80 |
| 95 | b | mind.intent | 2026-09-07T00:21:30.317+00:00 | 2148.521 | 2148.598 | 18 | - | no |
| 96 | embed | recall.write | 2026-09-07T00:21:32.142+00:00 | None | 22.303 | 1 | - | no |
| 97 | embed | recall | 2026-09-07T00:21:32.144+00:00 | None | 24.639 | 1 | - | no |
| 98 | a | appraiser | 2026-09-07T00:21:33.955+00:00 | 5790.35 | 5790.382 | 42 | - | no |
| 99 | a | turn | 2026-09-07T00:21:35.279+00:00 | 524.825 | 3124.739 | 26 | 10.0 | no |
| 100 | embed | recall.write | 2026-09-07T00:21:35.307+00:00 | None | 17.38 | 1 | - | no |
| 101 | a | warm | 2026-09-07T00:21:40.402+00:00 | 4615.012 | 4823.89 | 2 | 9.6 | r2510a99483ff |

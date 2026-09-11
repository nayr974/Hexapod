# `task28-e1` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/store-snapshot.sqlite` (mode=ro). Generated 2026-09-11T02:52:54+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 12 | 23 | 11 |
| `absent` | 12 | 23 | 11 |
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
| `held_count` (job fires stopped) | 0 | 45 |
| `held_by` | `{}` | `{"mind_appraise": 22, "mind_residents:intents": 22, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 211.736 |
| `last_hold_s` | None | 30.078 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-11T02:52:19.190Z", "state": "absent"}`.

Window: `2026-09-11T02:47:33Z` .. `2026-09-11T02:52:52Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 66 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 12 | 24.5 | 31.1 | 24.3 | 93.0 | 3.2 |
| Tier A, not under TTS | 9 | 26.8 | 26.8 | 26.5 | 13.0 | 0.5 |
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
| 1 | embed | recall.write | 2026-09-11T02:47:36.750+00:00 | None | 11.584 | 1 | - | no |
| 2 | embed | recall | 2026-09-11T02:47:36.758+00:00 | None | 18.944 | 1 | - | no |
| 3 | a | turn | 2026-09-11T02:47:37.751+00:00 | 433.54 | 968.367 | None | - | no |
| 4 | a | turn | 2026-09-11T02:47:41.287+00:00 | 408.829 | 2993.098 | 63 | 24.4 | r781075b2fe28 |
| 5 | embed | recall.write | 2026-09-11T02:47:41.319+00:00 | None | 26.181 | 1 | - | r781075b2fe28 |
| 6 | b | mind.intent | 2026-09-11T02:48:00.777+00:00 | 1625.682 | 1625.7 | 18 | - | no |
| 7 | embed | recall | 2026-09-11T02:48:06.923+00:00 | None | 9.368 | 1 | - | no |
| 8 | embed | recall.write | 2026-09-11T02:48:06.935+00:00 | None | 20.892 | 1 | - | no |
| 9 | a | turn | 2026-09-11T02:48:07.909+00:00 | 454.274 | 974.947 | None | - | no |
| 10 | a | turn | 2026-09-11T02:48:12.156+00:00 | 470.484 | 3677.612 | 79 | 24.6 | r67d8d01054c5 |
| 11 | embed | recall.write | 2026-09-11T02:48:12.221+00:00 | None | 60.793 | 1 | 16.4 | r67d8d01054c5 |
| 12 | b | mind.intent | 2026-09-11T02:48:30.138+00:00 | 985.116 | 985.15 | 18 | - | no |
| 13 | embed | recall.write | 2026-09-11T02:48:38.250+00:00 | None | 7.151 | 1 | - | no |
| 14 | embed | recall | 2026-09-11T02:48:38.251+00:00 | None | 8.26 | 1 | - | no |
| 15 | a | turn | 2026-09-11T02:48:39.244+00:00 | 494.061 | 985.795 | None | - | no |
| 16 | a | turn | 2026-09-11T02:48:42.539+00:00 | 490.658 | 2724.842 | 55 | 24.6 | r56af66cc0bee |
| 17 | embed | recall.write | 2026-09-11T02:48:42.568+00:00 | None | 25.026 | 1 | - | r56af66cc0bee |
| 18 | b | mind.intent | 2026-09-11T02:49:00.946+00:00 | 1788.188 | 1788.204 | 33 | - | no |
| 19 | embed | recall.write | 2026-09-11T02:49:03.807+00:00 | None | 4.049 | 1 | - | no |
| 20 | a | turn | 2026-09-11T02:49:04.738+00:00 | 445.973 | 936.0 | 13 | 26.5 | no |
| 21 | embed | recall.write | 2026-09-11T02:49:04.755+00:00 | None | 13.478 | 1 | - | no |
| 22 | embed | recall.write | 2026-09-11T02:49:04.929+00:00 | None | 3.483 | 1 | - | no |
| 23 | a | turn | 2026-09-11T02:49:05.574+00:00 | 456.73 | 649.923 | 6 | 31.1 | rb1e78ec78956 |
| 24 | embed | recall.write | 2026-09-11T02:49:05.588+00:00 | None | 9.829 | 1 | - | rb1e78ec78956 |
| 25 | b | mind.intent | 2026-09-11T02:49:20.154+00:00 | 993.382 | 993.405 | 18 | - | no |
| 26 | embed | recall.write | 2026-09-11T02:49:20.611+00:00 | None | 6.475 | 1 | - | no |
| 27 | embed | recall | 2026-09-11T02:49:20.621+00:00 | None | 16.86 | 1 | - | no |
| 28 | b | mind.intent | 2026-09-11T02:49:21.316+00:00 | 1160.843 | 1160.923 | 20 | - | no |
| 29 | a | turn | 2026-09-11T02:49:21.898+00:00 | 567.078 | 1260.249 | None | - | no |
| 30 | a | turn | 2026-09-11T02:49:27.857+00:00 | 542.49 | 5397.065 | 118 | 24.3 | r7450ca70da06 |
| 31 | embed | recall.write | 2026-09-11T02:49:27.903+00:00 | None | 39.624 | 1 | - | r7450ca70da06 |
| 32 | b | mind.intent | 2026-09-11T02:50:00.270+00:00 | 1097.596 | 1097.618 | 20 | - | no |
| 33 | embed | recall.write | 2026-09-11T02:50:03.907+00:00 | None | 5.918 | 1 | - | no |
| 34 | embed | recall | 2026-09-11T02:50:03.917+00:00 | None | 16.357 | 1 | - | no |
| 35 | a | turn | 2026-09-11T02:50:06.157+00:00 | 1376.936 | 2226.216 | None | - | no |
| 36 | a | turn | 2026-09-11T02:50:10.839+00:00 | 319.356 | 4136.166 | 93 | 24.4 | rbb535304b068 |
| 37 | embed | recall.write | 2026-09-11T02:50:10.876+00:00 | None | 31.005 | 1 | - | rbb535304b068 |
| 38 | b | mind.intent | 2026-09-11T02:50:30.166+00:00 | 990.082 | 990.105 | 18 | - | no |
| 39 | embed | recall.write | 2026-09-11T02:50:39.727+00:00 | None | 4.358 | 1 | - | no |
| 40 | embed | recall | 2026-09-11T02:50:39.734+00:00 | None | 11.255 | 1 | - | no |
| 41 | a | turn | 2026-09-11T02:50:41.038+00:00 | 810.431 | 1295.131 | 13 | 26.8 | no |
| 42 | embed | recall.write | 2026-09-11T02:50:41.061+00:00 | None | 16.881 | 1 | - | no |
| 43 | b | mind.intent | 2026-09-11T02:50:50.163+00:00 | 982.62 | 982.643 | 18 | - | no |
| 44 | embed | recall.write | 2026-09-11T02:50:54.833+00:00 | None | 8.309 | 1 | - | no |
| 45 | embed | recall | 2026-09-11T02:50:54.837+00:00 | None | 13.029 | 1 | - | no |
| 46 | a | turn | 2026-09-11T02:50:56.190+00:00 | 818.77 | 1344.582 | None | - | no |
| 47 | a | turn | 2026-09-11T02:51:00.785+00:00 | 389.096 | 4043.683 | 93 | 25.4 | r472bc1fe0ba3 |
| 48 | embed | recall.write | 2026-09-11T02:51:00.813+00:00 | None | 19.556 | 1 | - | r472bc1fe0ba3 |
| 49 | embed | recall | 2026-09-11T02:51:00.815+00:00 | None | 21.95 | 1 | - | r472bc1fe0ba3 |
| 50 | embed | recall.write | 2026-09-11T02:51:00.856+00:00 | None | 64.384 | 1 | 15.5 | r472bc1fe0ba3 |
| 51 | a | turn | 2026-09-11T02:51:01.932+00:00 | 869.16 | 1107.073 | None | - | r472bc1fe0ba3 |
| 52 | a | turn | 2026-09-11T02:51:07.771+00:00 | 418.703 | 5062.05 | 113 | 24.3 | r472bc1fe0ba3 |
| 53 | embed | recall.write | 2026-09-11T02:51:07.845+00:00 | None | 67.807 | 1 | 14.7 | r472bc1fe0ba3 |
| 54 | embed | recall.write | 2026-09-11T02:51:40.934+00:00 | None | 6.579 | 1 | - | r4361531d6b15 |
| 55 | embed | recall | 2026-09-11T02:51:40.946+00:00 | None | 19.064 | 1 | - | r4361531d6b15 |
| 56 | a | turn | 2026-09-11T02:51:41.558+00:00 | 481.754 | 602.722 | None | - | r4361531d6b15 |
| 57 | a | turn | 2026-09-11T02:51:48.447+00:00 | 472.595 | 4228.706 | 92 | 24.5 | r26b500a2e8dc |
| 58 | embed | recall.write | 2026-09-11T02:51:48.481+00:00 | None | 28.601 | 1 | - | r26b500a2e8dc |
| 59 | b | mind.intent | 2026-09-11T02:52:10.199+00:00 | 1003.429 | 1003.453 | 18 | - | no |
| 60 | b | mind.intent | 2026-09-11T02:52:11.756+00:00 | 1554.569 | 1554.592 | 28 | - | no |
| 61 | b | mind.intent | 2026-09-11T02:52:12.770+00:00 | 1014.239 | 1014.261 | 18 | - | no |
| 62 | embed | recall | 2026-09-11T02:52:21.060+00:00 | None | 8.801 | 1 | - | no |
| 63 | embed | recall.write | 2026-09-11T02:52:21.072+00:00 | None | 20.104 | 1 | - | no |
| 64 | a | turn | 2026-09-11T02:52:22.243+00:00 | 518.691 | 1172.928 | None | - | no |
| 65 | a | turn | 2026-09-11T02:52:28.148+00:00 | 557.845 | 5351.734 | 117 | 24.4 | rc1ac1ad72976 |
| 66 | embed | recall.write | 2026-09-11T02:52:28.189+00:00 | None | 35.662 | 1 | - | rc1ac1ad72976 |

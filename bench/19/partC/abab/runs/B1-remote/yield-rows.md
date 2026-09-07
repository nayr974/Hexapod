# `B1-remote` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B1-remote/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T12:41:22+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | 1 | 15 | 14 |
| `absent` | 1 | 15 | 14 |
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
| `holds` (times taken) | 0 | 13 |
| `releases` | 0 | 13 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 14 |
| `held_by` | `{}` | `{"mind_appraise": 7, "mind_residents:intents": 7}` |
| `total_hold_s` | 0.0 | 84.623 |
| `last_hold_s` | None | 1.493 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T12:03:18.744Z", "state": "absent"}`.

Window: `2026-09-07T11:59:55Z` .. `2026-09-07T12:03:23Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 72 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 9 | 11.5 | 13.3 | 11.3 | 24.0 | 2.1 |
| Tier A, not under TTS | 19 | 12.9 | 26.0 | 12.3 | 7.0 | 0.6 |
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
| 1 | embed | recall.write | 2026-09-07T12:00:04.152+00:00 | None | 15.626 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T12:00:04.153+00:00 | None | 16.991 | 1 | - | no |
| 3 | a | turn | 2026-09-07T12:00:05.437+00:00 | 297.606 | 1277.073 | 12 | 12.3 | no |
| 4 | embed | recall.write | 2026-09-07T12:00:05.468+00:00 | None | 21.567 | 1 | - | no |
| 5 | a | warm | 2026-09-07T12:00:08.015+00:00 | 1746.36 | 2367.51 | 8 | 12.9 | no |
| 6 | b | mind.intent | 2026-09-07T12:00:09.689+00:00 | 971.974 | 971.991 | 18 | - | no |
| 7 | embed | recall.write | 2026-09-07T12:00:20.587+00:00 | None | 14.502 | 1 | - | no |
| 8 | embed | recall | 2026-09-07T12:00:20.591+00:00 | None | 18.875 | 1 | - | no |
| 9 | a | turn | 2026-09-07T12:00:21.336+00:00 | 299.314 | 736.893 | None | - | no |
| 10 | a | turn | 2026-09-07T12:00:22.684+00:00 | 311.178 | 761.372 | 6 | 13.3 | rb95891c9d2bb |
| 11 | embed | recall.write | 2026-09-07T12:00:22.713+00:00 | None | 21.242 | 1 | - | rb95891c9d2bb |
| 12 | a | warm | 2026-09-07T12:00:27.959+00:00 | 1798.117 | 1875.108 | 2 | 26.0 | no |
| 13 | b | mind.intent | 2026-09-07T12:00:29.689+00:00 | 968.626 | 968.651 | 18 | - | no |
| 14 | embed | recall.write | 2026-09-07T12:00:37.830+00:00 | None | 5.847 | 1 | - | no |
| 15 | embed | recall | 2026-09-07T12:00:37.839+00:00 | None | 15.093 | 1 | - | no |
| 16 | a | turn | 2026-09-07T12:00:38.333+00:00 | 313.354 | 485.655 | None | - | no |
| 17 | a | turn | 2026-09-07T12:00:42.222+00:00 | 315.601 | 3383.224 | 35 | 11.4 | r88744a1b342f |
| 18 | embed | recall.write | 2026-09-07T12:00:42.265+00:00 | None | 35.789 | 1 | - | r88744a1b342f |
| 19 | b | mind.intent | 2026-09-07T12:00:50.464+00:00 | 1741.611 | 1741.651 | 33 | - | no |
| 20 | a | warm | 2026-09-07T12:00:50.956+00:00 | 1827.651 | 2457.527 | 8 | 12.7 | no |
| 21 | embed | recall | 2026-09-07T12:00:59.914+00:00 | None | 6.933 | 1 | - | no |
| 22 | embed | recall.write | 2026-09-07T12:00:59.922+00:00 | None | 14.368 | 1 | - | no |
| 23 | a | turn | 2026-09-07T12:01:01.135+00:00 | 314.924 | 1213.73 | None | - | no |
| 24 | a | turn | 2026-09-07T12:01:04.398+00:00 | 319.197 | 2756.739 | 28 | 11.5 | rbf234827aba0 |
| 25 | embed | recall.write | 2026-09-07T12:01:04.447+00:00 | None | 34.94 | 1 | - | rbf234827aba0 |
| 26 | a | warm | 2026-09-07T12:01:12.288+00:00 | 1873.207 | 1954.433 | 2 | 24.6 | no |
| 27 | b | mind.intent | 2026-09-07T12:01:20.334+00:00 | 1605.419 | 1605.441 | 30 | - | no |
| 28 | embed | recall | 2026-09-07T12:01:22.908+00:00 | None | 15.102 | 1 | - | no |
| 29 | embed | recall.write | 2026-09-07T12:01:22.919+00:00 | None | 25.355 | 1 | - | no |
| 30 | a | turn | 2026-09-07T12:01:23.778+00:00 | 315.602 | 860.641 | None | - | no |
| 31 | a | turn | 2026-09-07T12:01:26.696+00:00 | 327.0 | 2413.819 | 24 | 11.5 | r530236b2db66 |
| 32 | embed | recall.write | 2026-09-07T12:01:26.736+00:00 | None | 34.992 | 1 | - | r530236b2db66 |
| 33 | a | warm | 2026-09-07T12:01:34.964+00:00 | 1908.655 | 2539.308 | 8 | 12.7 | no |
| 34 | b | mind.intent | 2026-09-07T12:01:39.791+00:00 | 1063.716 | 1063.739 | 20 | - | no |
| 35 | embed | recall | 2026-09-07T12:01:43.958+00:00 | None | 14.006 | 1 | - | no |
| 36 | embed | recall.write | 2026-09-07T12:01:43.968+00:00 | None | 23.567 | 1 | - | no |
| 37 | a | turn | 2026-09-07T12:01:45.575+00:00 | 336.191 | 1608.205 | None | - | no |
| 38 | a | turn | 2026-09-07T12:01:49.240+00:00 | 339.606 | 3153.55 | 32 | 11.4 | r01d33217d417 |
| 39 | embed | recall.write | 2026-09-07T12:01:49.293+00:00 | None | 46.079 | 1 | - | r01d33217d417 |
| 40 | b | mind.intent | 2026-09-07T12:01:59.723+00:00 | 985.726 | 985.799 | 18 | - | no |
| 41 | a | warm | 2026-09-07T12:02:00.404+00:00 | 1955.697 | 2579.681 | 8 | 12.8 | no |
| 42 | embed | recall.write | 2026-09-07T12:02:08.749+00:00 | None | 6.503 | 1 | - | no |
| 43 | embed | recall | 2026-09-07T12:02:08.755+00:00 | None | 12.684 | 1 | - | no |
| 44 | a | turn | 2026-09-07T12:02:09.642+00:00 | 338.159 | 880.138 | 7 | 12.9 | no |
| 45 | embed | recall.write | 2026-09-07T12:02:09.670+00:00 | None | 20.402 | 1 | - | no |
| 46 | a | warm | 2026-09-07T12:02:11.983+00:00 | 2000.273 | 2077.261 | 2 | 26.0 | no |
| 47 | b | mind.intent | 2026-09-07T12:02:19.719+00:00 | 980.063 | 980.086 | 18 | - | no |
| 48 | embed | recall.write | 2026-09-07T12:02:22.234+00:00 | None | 5.105 | 1 | - | no |
| 49 | embed | recall | 2026-09-07T12:02:22.241+00:00 | None | 11.932 | 1 | - | no |
| 50 | a | turn | 2026-09-07T12:02:24.877+00:00 | 356.304 | 2629.588 | None | - | no |
| 51 | a | turn | 2026-09-07T12:02:27.055+00:00 | 358.797 | 1719.932 | 16 | 11.8 | r2f75af7ae0fa |
| 52 | embed | recall.write | 2026-09-07T12:02:27.100+00:00 | None | 29.264 | 1 | - | r2f75af7ae0fa |
| 53 | embed | recall | 2026-09-07T12:02:27.103+00:00 | None | 33.062 | 1 | - | r2f75af7ae0fa |
| 54 | embed | recall.write | 2026-09-07T12:02:27.122+00:00 | None | 53.272 | 1 | 18.8 | r2f75af7ae0fa |
| 55 | a | turn | 2026-09-07T12:02:30.046+00:00 | 1288.976 | 2926.901 | None | - | r2f75af7ae0fa |
| 56 | a | turn | 2026-09-07T12:02:32.722+00:00 | 368.419 | 1552.918 | 14 | 11.8 | r2f75af7ae0fa |
| 57 | embed | recall.write | 2026-09-07T12:02:32.760+00:00 | None | 30.304 | 1 | - | r2f75af7ae0fa |
| 58 | a | warm | 2026-09-07T12:02:43.612+00:00 | 1169.274 | 1340.883 | 3 | 17.5 | no |
| 59 | b | mind.intent | 2026-09-07T12:02:49.725+00:00 | 979.845 | 979.868 | 18 | - | no |
| 60 | b | mind.intent | 2026-09-07T12:02:51.256+00:00 | 1530.489 | 1530.511 | 28 | - | no |
| 61 | embed | recall.write | 2026-09-07T12:02:51.476+00:00 | None | 13.658 | 1 | - | no |
| 62 | embed | recall | 2026-09-07T12:02:51.481+00:00 | None | 18.643 | 1 | - | no |
| 63 | a | turn | 2026-09-07T12:02:53.222+00:00 | 374.377 | 1732.95 | None | - | no |
| 64 | a | turn | 2026-09-07T12:02:56.929+00:00 | 378.258 | 2852.587 | 28 | 11.3 | rcbfcd934ac42 |
| 65 | embed | recall.write | 2026-09-07T12:02:56.971+00:00 | None | 37.18 | 1 | - | rcbfcd934ac42 |
| 66 | b | mind.intent | 2026-09-07T12:03:09.719+00:00 | 971.212 | 971.237 | 18 | - | no |
| 67 | a | history_summary | 2026-09-07T12:03:18.635+00:00 | 181.123 | 1704.574 | None | - | no |
| 68 | embed | recall.write | 2026-09-07T12:03:18.659+00:00 | None | 24.574 | 1 | - | no |
| 69 | embed | recall | 2026-09-07T12:03:18.660+00:00 | None | 26.701 | 1 | - | no |
| 70 | b | mind.intent | 2026-09-07T12:03:19.494+00:00 | 730.547 | 730.602 | 13 | - | no |
| 71 | a | turn | 2026-09-07T12:03:19.706+00:00 | 486.982 | 1034.887 | 7 | 12.8 | no |
| 72 | embed | recall.write | 2026-09-07T12:03:19.729+00:00 | None | 20.491 | 1 | - | no |

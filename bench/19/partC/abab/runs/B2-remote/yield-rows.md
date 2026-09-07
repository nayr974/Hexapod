# `B2-remote` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B2-remote/store-snapshot.sqlite` (mode=ro). Generated 2026-09-07T14:09:48+00:00.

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
| `holds` (times taken) | 0 | 10 |
| `releases` | 0 | 10 |
| `expiries` (leaks) | 0 | 0 |
| `held_count` (job fires stopped) | 0 | 65 |
| `held_by` | `{}` | `{"mind_appraise": 32, "mind_residents:intents": 32, "mind_predict": 1}` |
| `total_hold_s` | 0.0 | 317.571 |
| `last_hold_s` | None | 35.311 |

`mind.enabled`: before True, after True. Last tick: `{"at": "2026-09-07T13:35:26.184Z", "state": "absent"}`.

Window: `2026-09-07T13:28:22Z` .. `2026-09-07T13:36:05Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

11 audio window(s) from `turn_marks`; 76 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 13 | 11.0 | 11.2 | 3.5 | 92.0 | 8.3 |
| Tier A, not under TTS | 19 | 17.2 | 25.0 | 10.1 | 3.0 | 0.9 |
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
| 1 | embed | recall.write | 2026-09-07T13:28:31.574+00:00 | None | 9.602 | 1 | - | no |
| 2 | embed | recall | 2026-09-07T13:28:31.581+00:00 | None | 16.877 | 1 | - | no |
| 3 | a | turn | 2026-09-07T13:28:32.683+00:00 | 294.316 | 1098.232 | None | - | no |
| 4 | a | turn | 2026-09-07T13:28:33.474+00:00 | None | 285.942 | 1 | 3.5 | rf20bc7db3e65 |
| 5 | embed | recall.write | 2026-09-07T13:28:33.503+00:00 | None | 21.61 | 1 | - | rf20bc7db3e65 |
| 6 | a | warm | 2026-09-07T13:28:36.877+00:00 | 1786.731 | 1959.373 | 3 | 17.4 | no |
| 7 | b | mind.intent | 2026-09-07T13:28:37.092+00:00 | 974.3 | 974.324 | 18 | - | no |
| 8 | embed | recall.write | 2026-09-07T13:28:49.106+00:00 | None | 12.075 | 1 | - | no |
| 9 | embed | recall | 2026-09-07T13:28:49.110+00:00 | None | 16.206 | 1 | - | no |
| 10 | a | turn | 2026-09-07T13:28:50.676+00:00 | 306.951 | 1558.531 | None | - | no |
| 11 | a | turn | 2026-09-07T13:29:06.410+00:00 | 308.267 | 15236.822 | 166 | 11.1 | r325f72daf59f |
| 12 | embed | recall.write | 2026-09-07T13:29:06.503+00:00 | None | 89.981 | 1 | 11.1 | r325f72daf59f |
| 13 | a | warm | 2026-09-07T13:29:31.117+00:00 | 1832.083 | 2002.644 | 3 | 17.6 | no |
| 14 | b | mind.intent | 2026-09-07T13:29:37.092+00:00 | 965.622 | 965.639 | 18 | - | no |
| 15 | embed | recall | 2026-09-07T13:29:40.940+00:00 | None | 8.924 | 1 | - | no |
| 16 | embed | recall.write | 2026-09-07T13:29:40.946+00:00 | None | 14.808 | 1 | - | no |
| 17 | a | turn | 2026-09-07T13:29:42.161+00:00 | 316.939 | 1215.552 | None | - | no |
| 18 | a | turn | 2026-09-07T13:29:50.404+00:00 | 317.73 | 7744.137 | 83 | 11.2 | rbf3b84364764 |
| 19 | embed | recall.write | 2026-09-07T13:29:50.481+00:00 | None | 71.48 | 1 | 14.0 | rbf3b84364764 |
| 20 | a | warm | 2026-09-07T13:30:04.980+00:00 | 1874.477 | 2047.415 | 3 | 17.3 | no |
| 21 | b | mind.intent | 2026-09-07T13:30:08.080+00:00 | 1954.65 | 1954.681 | 37 | - | no |
| 22 | embed | recall.write | 2026-09-07T13:30:14.354+00:00 | None | 6.859 | 1 | - | no |
| 23 | embed | recall | 2026-09-07T13:30:14.354+00:00 | None | 7.685 | 1 | - | no |
| 24 | a | turn | 2026-09-07T13:30:15.664+00:00 | 317.035 | 1306.05 | None | - | no |
| 25 | a | turn | 2026-09-07T13:30:35.511+00:00 | 323.019 | 19329.796 | 210 | 11.0 | rc67b9392d2e8 |
| 26 | embed | recall.write | 2026-09-07T13:30:35.593+00:00 | None | 74.512 | 1 | 13.4 | rc67b9392d2e8 |
| 27 | a | warm | 2026-09-07T13:31:02.667+00:00 | 1918.817 | 2093.05 | 3 | 17.2 | no |
| 28 | b | mind.intent | 2026-09-07T13:31:07.737+00:00 | 1601.25 | 1601.272 | 30 | - | no |
| 29 | embed | recall.write | 2026-09-07T13:31:13.109+00:00 | None | 12.505 | 1 | - | no |
| 30 | embed | recall | 2026-09-07T13:31:13.113+00:00 | None | 16.957 | 1 | - | no |
| 31 | a | turn | 2026-09-07T13:31:15.987+00:00 | 327.044 | 2869.06 | None | - | no |
| 32 | a | turn | 2026-09-07T13:31:24.568+00:00 | 333.666 | 8166.991 | 87 | 11.1 | r821d916b6224 |
| 33 | embed | recall.write | 2026-09-07T13:31:24.624+00:00 | None | 49.26 | 1 | - | r821d916b6224 |
| 34 | a | warm | 2026-09-07T13:31:41.632+00:00 | 1957.181 | 2132.94 | 3 | 17.1 | no |
| 35 | b | mind.intent | 2026-09-07T13:31:47.221+00:00 | 1075.039 | 1075.061 | 20 | - | no |
| 36 | embed | recall | 2026-09-07T13:31:51.136+00:00 | None | 7.584 | 1 | - | no |
| 37 | embed | recall.write | 2026-09-07T13:31:51.145+00:00 | None | 16.737 | 1 | - | no |
| 38 | b | mind.intent | 2026-09-07T13:31:57.141+00:00 | 989.843 | 989.927 | 18 | - | no |
| 39 | a | turn | 2026-09-07T13:32:05.643+00:00 | None | 14498.973 | 156 | 10.8 | no |
| 40 | a | turn | 2026-09-07T13:32:21.391+00:00 | 480.369 | 15744.067 | 168 | 11.0 | r7c2f4624c8ec |
| 41 | embed | recall.write | 2026-09-07T13:32:21.461+00:00 | None | 63.82 | 1 | 15.7 | r7c2f4624c8ec |
| 42 | a | warm | 2026-09-07T13:32:44.595+00:00 | 1997.77 | 2077.891 | 2 | 25.0 | no |
| 43 | embed | recall.write | 2026-09-07T13:32:53.294+00:00 | None | 7.014 | 1 | - | no |
| 44 | embed | recall | 2026-09-07T13:32:53.295+00:00 | None | 7.901 | 1 | - | no |
| 45 | a | turn | 2026-09-07T13:32:55.157+00:00 | 306.313 | 1853.116 | None | - | no |
| 46 | a | turn | 2026-09-07T13:33:04.336+00:00 | 356.845 | 8678.203 | 92 | 11.1 | r2fff12ba5654 |
| 47 | embed | recall.write | 2026-09-07T13:33:04.420+00:00 | None | 75.33 | 1 | 13.3 | r2fff12ba5654 |
| 48 | a | warm | 2026-09-07T13:33:20.961+00:00 | 2039.628 | 2668.681 | 8 | 12.7 | no |
| 49 | b | mind.intent | 2026-09-07T13:33:27.137+00:00 | 967.054 | 967.109 | 18 | - | no |
| 50 | a | history_summary | 2026-09-07T13:33:28.865+00:00 | 784.549 | 4524.335 | None | - | no |
| 51 | embed | recall.write | 2026-09-07T13:33:28.884+00:00 | None | 21.053 | 1 | - | no |
| 52 | embed | recall | 2026-09-07T13:33:28.885+00:00 | None | 23.316 | 1 | - | no |
| 53 | a | turn | 2026-09-07T13:33:30.207+00:00 | 401.412 | 1308.945 | None | - | no |
| 54 | a | turn | 2026-09-07T13:33:38.987+00:00 | 358.44 | 8252.159 | 87 | 11.0 | rcc99be1cb6f3 |
| 55 | embed | recall.write | 2026-09-07T13:33:39.022+00:00 | None | 27.482 | 1 | - | rcc99be1cb6f3 |
| 56 | embed | recall | 2026-09-07T13:33:39.024+00:00 | None | 30.687 | 1 | - | rcc99be1cb6f3 |
| 57 | embed | recall.write | 2026-09-07T13:33:39.045+00:00 | None | 52.834 | 1 | 18.9 | rcc99be1cb6f3 |
| 58 | a | turn | 2026-09-07T13:33:41.290+00:00 | 1348.233 | 2255.352 | None | - | rcc99be1cb6f3 |
| 59 | a | turn | 2026-09-07T13:33:49.642+00:00 | 427.924 | 4548.869 | 46 | 11.2 | rcc99be1cb6f3 |
| 60 | embed | recall.write | 2026-09-07T13:33:49.698+00:00 | None | 50.418 | 1 | 19.8 | rcc99be1cb6f3 |
| 61 | embed | recall | 2026-09-07T13:34:08.178+00:00 | None | 9.452 | 1 | - | no |
| 62 | embed | recall.write | 2026-09-07T13:34:08.184+00:00 | None | 15.609 | 1 | - | no |
| 63 | a | turn | 2026-09-07T13:34:09.721+00:00 | 450.789 | 1537.664 | None | - | no |
| 64 | a | turn | 2026-09-07T13:34:30.605+00:00 | 448.332 | 20386.966 | 218 | 10.9 | r09e86727a113 |
| 65 | embed | recall.write | 2026-09-07T13:34:30.713+00:00 | None | 103.667 | 1 | 9.6 | r09e86727a113 |
| 66 | b | mind.intent | 2026-09-07T13:35:07.153+00:00 | 969.895 | 969.927 | 18 | - | no |
| 67 | b | mind.intent | 2026-09-07T13:35:08.657+00:00 | 1503.575 | 1503.625 | 28 | - | no |
| 68 | b | mind.intent | 2026-09-07T13:35:09.655+00:00 | 997.067 | 997.147 | 18 | - | no |
| 69 | a | history_summary | 2026-09-07T13:35:13.986+00:00 | 185.577 | 13376.827 | None | - | no |
| 70 | embed | recall.write | 2026-09-07T13:35:14.017+00:00 | None | 31.866 | 1 | - | no |
| 71 | embed | recall | 2026-09-07T13:35:14.019+00:00 | None | 34.59 | 1 | - | no |
| 72 | b | mind.intent | 2026-09-07T13:35:16.902+00:00 | 710.765 | 710.819 | 13 | - | no |
| 73 | a | turn | 2026-09-07T13:35:26.543+00:00 | None | 12509.268 | 126 | 10.1 | no |
| 74 | a | history_summary | 2026-09-07T13:35:34.949+00:00 | 346.916 | 15961.022 | 157 | 10.1 | r771554c05b1f |
| 75 | a | turn | 2026-09-07T13:35:42.959+00:00 | 1015.697 | 16409.857 | 165 | 10.7 | r771554c05b1f |
| 76 | embed | recall.write | 2026-09-07T13:35:43.032+00:00 | None | 68.588 | 1 | 14.6 | r771554c05b1f |

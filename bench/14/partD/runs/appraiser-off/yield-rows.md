# `appraiser-off` -- the yield numbers

Store: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-off/store-snapshot.sqlite` (mode=ro). Generated 2026-09-06T23:17:08+00:00.

### `/health.mind`, before and after

| counter | before | after | delta |
|---|---|---|---|
| `ticks` | None | None | - |
| `absent` | None | None | - |
| `held` | None | None | - |
| `deduped` | None | None | - |
| `appraised` | None | None | - |
| `contract_failures` | None | None | - |
| `unreachable` | None | None | - |
| `acts` | None | None | - |
| `proposals_made` | None | None | - |
| `proposals_delivered` | None | None | - |
| `proposals_consumed` | None | None | - |
| `proposals_declined` | None | None | - |

| hold | before | after |
|---|---|---|
| `enabled` | None | None |
| `active` | None | None |
| `holds` (times taken) | None | None |
| `releases` | None | None |
| `expiries` (leaks) | None | None |
| `held_count` (job fires stopped) | None | None |
| `held_by` | `null` | `null` |
| `total_hold_s` | None | None |
| `last_hold_s` | None | None |

`mind.enabled`: before False, after False. Last tick: `null`.

Window: `2026-09-06T23:09:46Z` .. `2026-09-06T23:17:06Z`.

### The appraiser's own ledger rows

0 row(s) with `source='appraiser'` in the window. One row per
appraisal, written whether the call answered or not.

| # | ts | tier | why | salience | drive | suggest | latency ms |
|---|---|---|---|---|---|---|---|

### Tier A decode, with TTS and without

12 audio window(s) from `turn_marks`; 71 model call(s) in the arm's window.

| set | calls | tok/s p50 | tok/s p90 | tok/s min | completion p50 | decode s p50 |
|---|---|---|---|---|---|---|
| Tier A, under TTS | 28 | 5.7 | 8.8 | 4.5 | 25.0 | 5.7 |
| Tier A, not under TTS | 7 | - | - | - | - | 1.8 |
| Tier A, the appraiser only | 0 | - | - | - | - | - |
| Tier A, the appraiser under TTS | 0 | - | - | - | - | - |
| Tier B (the floor classifier and friends) | 0 | - | - | - | - | - |

`tok/s` is `completion_tokens / ((total_ms - ttft_ms) / 1000)` off the
`model_gateway` ledger row; "under TTS" is a decode span overlapping any
`turn_marks` first_audio..last_audio window. A reply's own decode overlaps
its own audio by construction, so the row that answers the brief's question
is **the appraiser under TTS**: in the yield arm it should be empty.

| call | tier | consumer | ts | ttft ms | total ms | completion | tok/s | under TTS |
|---|---|---|---|---|---|---|---|---|
| 1 | embed | recall.write | 2026-09-06T23:09:49.755+00:00 | None | 9.995 | 1 | - | no |
| 2 | embed | recall | 2026-09-06T23:09:49.759+00:00 | None | 13.756 | 1 | - | no |
| 3 | a | turn | 2026-09-06T23:09:52.545+00:00 | 1039.631 | 2781.276 | None | - | no |
| 4 | a | turn | 2026-09-06T23:09:56.034+00:00 | 2124.766 | 2692.517 | 5 | 8.8 | r7c53b85ae5ec |
| 5 | embed | recall.write | 2026-09-06T23:09:56.063+00:00 | None | 24.501 | 1 | - | r7c53b85ae5ec |
| 6 | embed | recall.write | 2026-09-06T23:10:15.924+00:00 | None | 20.102 | 1 | - | no |
| 7 | embed | recall | 2026-09-06T23:10:15.926+00:00 | None | 22.728 | 1 | - | no |
| 8 | a | turn | 2026-09-06T23:10:18.858+00:00 | 1280.028 | 2922.862 | None | - | no |
| 9 | a | history_summary | 2026-09-06T23:10:26.042+00:00 | None | 30002.426 | None | - | r7c53b85ae5ec |
| 10 | a | turn | 2026-09-06T23:10:29.214+00:00 | 1778.214 | 6768.057 | 35 | 7.0 | r374dbbdea486 |
| 11 | embed | recall.write | 2026-09-06T23:10:29.243+00:00 | None | 22.858 | 1 | - | r374dbbdea486 |
| 12 | embed | recall | 2026-09-06T23:10:29.244+00:00 | None | 26.189 | 1 | - | r374dbbdea486 |
| 13 | embed | recall.write | 2026-09-06T23:10:29.264+00:00 | None | 46.289 | 1 | - | r374dbbdea486 |
| 14 | a | turn | 2026-09-06T23:10:33.485+00:00 | 3302.289 | 4234.227 | 5 | 5.4 | r374dbbdea486 |
| 15 | embed | recall.write | 2026-09-06T23:10:33.500+00:00 | None | 12.363 | 1 | - | r374dbbdea486 |
| 16 | embed | recall.write | 2026-09-06T23:10:58.484+00:00 | None | 23.703 | 1 | - | no |
| 17 | embed | recall | 2026-09-06T23:10:58.486+00:00 | None | 25.856 | 1 | - | no |
| 18 | a | history_summary | 2026-09-06T23:10:59.220+00:00 | None | 30001.333 | None | - | r374dbbdea486 |
| 19 | a | turn | 2026-09-06T23:11:02.493+00:00 | 1676.681 | 3998.519 | None | - | no |
| 20 | a | turn | 2026-09-06T23:11:13.909+00:00 | 649.882 | 7835.628 | 41 | 5.7 | r300a37b906d7 |
| 21 | embed | recall.write | 2026-09-06T23:11:13.964+00:00 | None | 50.717 | 1 | 19.7 | r300a37b906d7 |
| 22 | a | history_summary | 2026-09-06T23:11:29.222+00:00 | None | 30001.468 | None | - | r300a37b906d7 |
| 23 | embed | recall.write | 2026-09-06T23:11:54.744+00:00 | None | 14.163 | 1 | - | no |
| 24 | a | turn | 2026-09-06T23:11:56.846+00:00 | 1328.013 | 2118.422 | None | - | no |
| 25 | a | history_summary | 2026-09-06T23:11:59.226+00:00 | None | 30001.925 | None | - | r300a37b906d7 |
| 26 | a | turn | 2026-09-06T23:12:15.977+00:00 | 2148.426 | 16081.95 | 95 | 6.8 | rf4bb25cb410b |
| 27 | embed | recall.write | 2026-09-06T23:12:16.000+00:00 | None | 12.965 | 1 | - | rf4bb25cb410b |
| 28 | embed | recall.write | 2026-09-06T23:12:16.048+00:00 | None | 66.876 | 1 | 15.0 | rf4bb25cb410b |
| 29 | a | turn | 2026-09-06T23:12:21.838+00:00 | 2836.605 | 5854.166 | None | - | rf4bb25cb410b |
| 30 | a | turn | 2026-09-06T23:12:27.303+00:00 | 380.373 | 1464.297 | 10 | 9.2 | rf4bb25cb410b |
| 31 | embed | recall.write | 2026-09-06T23:12:27.327+00:00 | None | 20.459 | 1 | - | rf4bb25cb410b |
| 32 | a | history_summary | 2026-09-06T23:12:45.987+00:00 | None | 30001.452 | None | - | rf4bb25cb410b |
| 33 | a | history_summary | 2026-09-06T23:13:15.990+00:00 | None | 30001.029 | None | - | rf4bb25cb410b |
| 34 | embed | recall | 2026-09-06T23:13:17.549+00:00 | None | 21.715 | 1 | - | rf4bb25cb410b |
| 35 | embed | recall.write | 2026-09-06T23:13:17.564+00:00 | None | 36.01 | 1 | - | rf4bb25cb410b |
| 36 | a | turn | 2026-09-06T23:13:22.705+00:00 | 2778.496 | 5143.695 | None | - | rf4bb25cb410b |
| 37 | a | turn | 2026-09-06T23:13:30.824+00:00 | 667.855 | 5997.352 | 28 | 5.3 | rf4bb25cb410b |
| 38 | embed | recall.write | 2026-09-06T23:13:30.853+00:00 | None | 24.655 | 1 | - | rf4bb25cb410b |
| 39 | embed | recall.write | 2026-09-06T23:13:52.511+00:00 | None | 20.758 | 1 | - | no |
| 40 | embed | recall | 2026-09-06T23:13:52.513+00:00 | None | 22.987 | 1 | - | no |
| 41 | a | turn | 2026-09-06T23:13:57.106+00:00 | 1658.349 | 4582.205 | None | - | no |
| 42 | a | history_summary | 2026-09-06T23:14:00.830+00:00 | None | 30001.175 | None | - | rf4bb25cb410b |
| 43 | a | turn | 2026-09-06T23:14:07.066+00:00 | 989.856 | 6381.048 | 30 | 5.6 | r534bd6bfe0e8 |
| 44 | embed | recall.write | 2026-09-06T23:14:07.095+00:00 | None | 26.219 | 1 | - | r534bd6bfe0e8 |
| 45 | a | history_summary | 2026-09-06T23:14:37.072+00:00 | None | 30001.356 | None | - | r534bd6bfe0e8 |
| 46 | embed | recall.write | 2026-09-06T23:14:38.946+00:00 | None | 6.179 | 1 | - | no |
| 47 | embed | recall | 2026-09-06T23:14:38.947+00:00 | None | 6.897 | 1 | - | no |
| 48 | a | turn | 2026-09-06T23:14:42.208+00:00 | 1412.51 | 3257.672 | None | - | no |
| 49 | a | turn | 2026-09-06T23:14:49.422+00:00 | 718.565 | 6411.029 | 37 | 6.5 | rf5c353be4a45 |
| 50 | embed | recall.write | 2026-09-06T23:14:49.449+00:00 | None | 22.865 | 1 | - | rf5c353be4a45 |
| 51 | a | history_summary | 2026-09-06T23:15:19.428+00:00 | None | 30001.4 | None | - | rf5c353be4a45 |
| 52 | embed | recall | 2026-09-06T23:15:26.505+00:00 | None | 7.186 | 1 | - | no |
| 53 | embed | recall.write | 2026-09-06T23:15:26.509+00:00 | None | 10.92 | 1 | - | no |
| 54 | a | turn | 2026-09-06T23:15:30.574+00:00 | 1467.739 | 4066.25 | None | - | no |
| 55 | a | turn | 2026-09-06T23:15:34.436+00:00 | 856.572 | 3055.805 | 11 | 5.0 | rb7c1fdb8a1af |
| 56 | embed | recall.write | 2026-09-06T23:15:34.459+00:00 | None | 16.835 | 1 | - | rb7c1fdb8a1af |
| 57 | embed | recall | 2026-09-06T23:15:34.461+00:00 | None | 21.109 | 1 | - | rb7c1fdb8a1af |
| 58 | embed | recall.write | 2026-09-06T23:15:34.476+00:00 | None | 37.024 | 1 | - | rb7c1fdb8a1af |
| 59 | a | turn | 2026-09-06T23:15:41.188+00:00 | 4145.447 | 6717.937 | None | - | rb7c1fdb8a1af |
| 60 | a | turn | 2026-09-06T23:15:50.390+00:00 | 1373.676 | 5200.475 | 25 | 6.5 | rb7c1fdb8a1af |
| 61 | embed | recall.write | 2026-09-06T23:15:50.431+00:00 | None | 35.787 | 1 | - | rb7c1fdb8a1af |
| 62 | a | history_summary | 2026-09-06T23:16:04.442+00:00 | None | 30001.498 | None | - | rb7c1fdb8a1af |
| 63 | embed | recall.write | 2026-09-06T23:16:15.962+00:00 | None | 23.499 | 1 | - | rf0b177074830 |
| 64 | embed | recall | 2026-09-06T23:16:15.968+00:00 | None | 29.33 | 1 | - | rf0b177074830 |
| 65 | a | turn | 2026-09-06T23:16:22.585+00:00 | 1405.058 | 6612.359 | None | - | rf0b177074830 |
| 66 | a | turn | 2026-09-06T23:16:31.917+00:00 | 1316.157 | 5736.24 | 20 | 4.5 | rb3f94f5900f5 |
| 67 | embed | recall.write | 2026-09-06T23:16:31.960+00:00 | None | 39.376 | 1 | - | rb3f94f5900f5 |
| 68 | a | history_summary | 2026-09-06T23:16:34.445+00:00 | None | 30001.178 | None | - | rf0b177074830 |
| 69 | a | history_summary | 2026-09-06T23:17:04.448+00:00 | None | 30001.592 | None | - | rb3f94f5900f5 |
| 70 | embed | recall.write | 2026-09-06T23:17:05.021+00:00 | None | 12.4 | 1 | - | no |
| 71 | embed | recall | 2026-09-06T23:17:05.030+00:00 | None | 21.288 | 1 | - | no |

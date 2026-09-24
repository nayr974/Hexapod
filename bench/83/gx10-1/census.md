# Task 83 A.1 -- the barge census (gx10-1, UTC)

## base rates, with the predicate
query BARGE_ANY_SESSION: select json_extract(json, '$.session_id') s, count(*) from ledger where source = 'gateway' and json_extract(json, '$.event') = 'speech_dropped' and json_extract(json, '$.why') = 'barge' group by 1 order by 2 desc
  session_id='reachy'                 n=121

n barges in session 'reachy': 121
window: 2026-09-12T01:21:16.477Z .. 2026-09-24T02:49:44.608Z

onset publications visible in the store (perception `onset` block): 116, 2026-09-20T21:43:48.619Z .. 2026-09-24T02:49:47.248Z

`body.speaker` (0.8.3 speaker_report) rows: 14 over 14 run_ids

## per-barge table  (ids only; no transcript, no clause, no partial)
| drop_id | decision_ts (UTC, gx10-1) | run_id | gate | audible_src | pos_src | echo | spk_audio_ms | spk_elapsed_ms | clause_i | cancel_ids/notified | onset_ts (UTC) | onset->dec ms | speaker_report? |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 27597 | 2026-09-12T01:21:16.477Z | rc18434c99102 | None | None | None | None | 1920 | 1183 | 0 | (none) | (no publication in the store) | None | NO |
| 73936 | 2026-09-15T19:59:01.360Z | r9eedbe5dd9ce | onset_during_playback | playback | device | no_text_match | 1280 | 563 | 0 | (none) | (no publication in the store) | None | NO |
| 74185 | 2026-09-15T20:43:13.890Z | rd803c8a0d021 | onset_during_playback | playback | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 74203 | 2026-09-15T20:43:20.117Z | rcae5ccd4bd34 | onset_during_playback | playback | device | no_text_match | 640 | 45 | 0 | (none) | (no publication in the store) | None | NO |
| 74214 | 2026-09-15T20:43:24.194Z | rc59ddadfc577 | onset_during_playback | playback | device | no_text_match | 640 | 106 | 0 | (none) | (no publication in the store) | None | NO |
| 74237 | 2026-09-15T20:43:38.144Z | r4882d804030f | onset_during_playback | playback | device | no_text_match | 9320 | 7164 | 1 | (none) | (no publication in the store) | None | NO |
| 74263 | 2026-09-15T20:43:48.212Z | r7ec58a827ed9 | onset_during_playback | playback | device | no_text_match | 3800 | None | 0 | (none) | (no publication in the store) | None | NO |
| 74278 | 2026-09-15T20:44:09.952Z | r847ffc70f801 | onset_during_playback | playback | device | no_text_match | 11280 | None | 0 | (none) | (no publication in the store) | None | NO |
| 74291 | 2026-09-15T20:44:12.020Z | r6d0a280cc03e | onset_during_playback | playback | device | no_text_match | 1280 | None | None | (none) | (no publication in the store) | None | NO |
| 75590 | 2026-09-15T21:49:00.586Z | r50cf5816a5d3 | onset_during_playback | gateway_send | device | no_text_match | 0 | None | None | (none) | (no publication in the store) | None | NO |
| 75624 | 2026-09-15T21:50:14.823Z | re103f3dfa6dd | onset_during_playback | playback | device | no_text_match | 11240 | 8921 | 2 | (none) | (no publication in the store) | None | NO |
| 100297 | 2026-09-16T04:35:00.129Z | r2a0af1e8883b | onset_during_playback | playback | device | no_text_match | 3200 | 2237 | 0 | (none) | (no publication in the store) | None | NO |
| 129579 | 2026-09-16T18:15:21.079Z | r4e2b1d2e62cc | onset_during_playback | playback | device | no_text_match | 640 | 47 | 0 | (none) | (no publication in the store) | None | NO |
| 131979 | 2026-09-16T19:17:02.327Z | r7103683f7413 | onset_during_playback | playback | device | no_text_match | 1280 | 861 | None | (none) | (no publication in the store) | None | NO |
| 132028 | 2026-09-16T19:17:10.582Z | r6161055bba7a | onset_during_playback | playback | device | no_text_match | 1280 | None | None | (none) | (no publication in the store) | None | NO |
| 132053 | 2026-09-16T19:17:13.916Z | r769f9b8dd598 | onset_during_playback | playback | device | no_text_match | 640 | 50 | 0 | (none) | (no publication in the store) | None | NO |
| 132069 | 2026-09-16T19:17:16.469Z | rde9507328181 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 132087 | 2026-09-16T19:17:20.693Z | r5ed2c84d915b | onset_during_playback | playback | device | no_text_match | 640 | 11 | 0 | (none) | (no publication in the store) | None | NO |
| 132107 | 2026-09-16T19:17:24.161Z | r8fb115522b1e | onset_during_playback | playback | device | no_text_match | 640 | 32 | None | (none) | (no publication in the store) | None | NO |
| 132125 | 2026-09-16T19:17:27.867Z | r23cfbf12436f | onset_during_playback | playback | device | no_text_match | 640 | 41 | None | (none) | (no publication in the store) | None | NO |
| 132169 | 2026-09-16T19:17:34.005Z | r993b2112646b | onset_during_playback | playback | device | no_text_match | 3120 | 2277 | 1 | (none) | (no publication in the store) | None | NO |
| 132195 | 2026-09-16T19:17:37.084Z | r7f1a4c5731b6 | onset_during_playback | playback | device | no_text_match | 1280 | None | None | (none) | (no publication in the store) | None | NO |
| 132212 | 2026-09-16T19:17:39.893Z | rd0e1f5dea3c1 | onset_during_playback | playback | device | no_text_match | 1280 | 615 | None | (none) | (no publication in the store) | None | NO |
| 132248 | 2026-09-16T19:17:46.548Z | rbdcce4483438 | onset_during_playback | playback | device | no_text_match | 5280 | 3943 | 1 | (none) | (no publication in the store) | None | NO |
| 132292 | 2026-09-16T19:17:53.141Z | r2c4200daaae2 | onset_during_playback | playback | device | no_text_match | 920 | None | 0 | (none) | (no publication in the store) | None | NO |
| 132317 | 2026-09-16T19:18:00.437Z | r26b90d2aa1a8 | onset_during_playback | playback | device | no_text_match | 4200 | None | 0 | (none) | (no publication in the store) | None | NO |
| 132395 | 2026-09-16T19:18:15.285Z | r81e9f12ca1bb | onset_during_playback | playback | device | no_text_match | 5000 | None | None | (none) | (no publication in the store) | None | NO |
| 132408 | 2026-09-16T19:18:18.424Z | rd321659c3031 | onset_during_playback | playback | device | no_text_match | 640 | 16 | 0 | (none) | (no publication in the store) | None | NO |
| 132424 | 2026-09-16T19:18:20.468Z | rf92d050b2807 | onset_during_playback | playback | device | no_text_match | 640 | 65 | 0 | (none) | (no publication in the store) | None | NO |
| 132446 | 2026-09-16T19:18:22.516Z | r6b2c256dc234 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 132464 | 2026-09-16T19:18:26.804Z | rbbe59e30b613 | onset_during_playback | playback | device | no_text_match | 1280 | 720 | None | (none) | (no publication in the store) | None | NO |
| 132488 | 2026-09-16T19:18:30.132Z | re2f64a4b6c51 | onset_during_playback | playback | device | no_text_match | 640 | 405 | None | (none) | (no publication in the store) | None | NO |
| 132561 | 2026-09-16T19:18:41.439Z | r4e25da72f517 | onset_during_playback | playback | device | no_text_match | 3480 | 8099 | None | (none) | (no publication in the store) | None | NO |
| 132628 | 2026-09-16T19:18:53.621Z | r8392b656d8e6 | onset_during_playback | playback | device | no_text_match | 760 | None | None | (none) | (no publication in the store) | None | NO |
| 132641 | 2026-09-16T19:18:56.372Z | rb20562c1b83c | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 132721 | 2026-09-16T19:19:11.159Z | rf7c6f33fd8a4 | onset_during_playback | playback | device | no_text_match | 640 | 25 | 0 | (none) | (no publication in the store) | None | NO |
| 133169 | 2026-09-16T19:21:37.469Z | rf17e251933c5 | onset_during_playback | playback | device | no_text_match | 640 | 57 | 0 | (none) | (no publication in the store) | None | NO |
| 133240 | 2026-09-16T19:21:49.041Z | rf7dac22ab9a7 | onset_during_playback | playback | device | no_text_match | 7640 | 5798 | 1 | (none) | (no publication in the store) | None | NO |
| 133302 | 2026-09-16T19:22:01.455Z | re08ebc2c9274 | onset_during_playback | playback | device | no_text_match | 1280 | 631 | 0 | (none) | (no publication in the store) | None | NO |
| 133345 | 2026-09-16T19:22:11.250Z | r5c5026ced8d6 | onset_during_playback | playback | device | no_text_match | 640 | 313 | 0 | (none) | (no publication in the store) | None | NO |
| 133392 | 2026-09-16T19:22:20.334Z | ra49bb0fcdd50 | onset_during_playback | playback | device | no_text_match | 1720 | 4676 | None | (none) | (no publication in the store) | None | NO |
| 133479 | 2026-09-16T19:22:38.830Z | raad6cc4d0b39 | onset_during_playback | gateway_send | device | no_text_match | 920 | None | None | (none) | (no publication in the store) | None | NO |
| 133488 | 2026-09-16T19:22:40.942Z | r840087a1ee2e | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 133534 | 2026-09-16T19:22:48.751Z | rd6bdbc5a142e | onset_during_playback | playback | device | no_text_match | 4840 | 3322 | 1 | (none) | (no publication in the store) | None | NO |
| 133582 | 2026-09-16T19:22:58.222Z | r5fba70075c07 | onset_during_playback | playback | device | no_text_match | 1720 | None | None | (none) | (no publication in the store) | None | NO |
| 133663 | 2026-09-16T19:23:15.501Z | r20f37d424eb2 | onset_during_playback | playback | device | no_text_match | 4680 | None | 0 | (none) | (no publication in the store) | None | NO |
| 133678 | 2026-09-16T19:23:19.726Z | r3b463092a7ae | onset_during_playback | gateway_send | device | no_text_match | 640 | 4 | 0 | (none) | (no publication in the store) | None | NO |
| 133705 | 2026-09-16T19:23:22.348Z | re8eca097c6a2 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 134004 | 2026-09-16T19:25:04.172Z | r5973b379a053 | onset_during_playback | playback | device | no_text_match | 3200 | 2521 | 0 | (none) | (no publication in the store) | None | NO |
| 134025 | 2026-09-16T19:25:06.218Z | r6233fbd953c1 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 134044 | 2026-09-16T19:25:09.550Z | r9d09e6f93df3 | onset_during_playback | playback | device | no_text_match | 640 | 241 | 0 | (none) | (no publication in the store) | None | NO |
| 134117 | 2026-09-16T19:25:22.678Z | r8fb9f77e4c40 | onset_during_playback | playback | device | no_text_match | 640 | 50 | 0 | (none) | (no publication in the store) | None | NO |
| 134136 | 2026-09-16T19:25:26.198Z | rde7db5d30a2e | onset_during_playback | playback | device | no_text_match | 1280 | 549 | 0 | (none) | (no publication in the store) | None | NO |
| 134163 | 2026-09-16T19:25:31.882Z | r091aa12b9224 | onset_during_playback | playback | device | no_text_match | 2560 | 2029 | 0 | (none) | (no publication in the store) | None | NO |
| 134177 | 2026-09-16T19:25:34.441Z | r646e1d65e501 | onset_during_playback | playback | device | no_text_match | 640 | 328 | 0 | (none) | (no publication in the store) | None | NO |
| 134220 | 2026-09-16T19:25:40.907Z | r744170313d7f | onset_during_playback | playback | device | no_text_match | 640 | 18 | 0 | (none) | (no publication in the store) | None | NO |
| 134247 | 2026-09-16T19:25:43.530Z | rd7e12fb4990b | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 134502 | 2026-09-16T19:27:01.863Z | reb3aea88a756 | onset_during_playback | gateway_send | device | no_text_match | 0 | None | None | (none) | (no publication in the store) | None | NO |
| 134534 | 2026-09-16T19:27:07.562Z | r7994eff113bb | onset_during_playback | playback | device | no_text_match | 640 | 296 | 0 | (none) | (no publication in the store) | None | NO |
| 134557 | 2026-09-16T19:27:10.825Z | rc0a3a8a2e31a | onset_during_playback | playback | device | no_text_match | 640 | 76 | None | (none) | (no publication in the store) | None | NO |
| 134592 | 2026-09-16T19:27:14.472Z | r10bc99280915 | onset_during_playback | playback | device | no_text_match | 640 | None | None | (none) | (no publication in the store) | None | NO |
| 134678 | 2026-09-16T19:27:36.294Z | rad55558ad8ad | onset_during_playback | playback | device | no_text_match | 3400 | None | None | (none) | (no publication in the store) | None | NO |
| 134696 | 2026-09-16T19:27:39.110Z | rfbe5fcadf488 | onset_during_playback | playback | device | no_text_match | 640 | 299 | 0 | (none) | (no publication in the store) | None | NO |
| 134728 | 2026-09-16T19:27:46.854Z | rf38660a2926e | onset_during_playback | gateway_send | device | no_text_match | 640 | 3 | 0 | (none) | (no publication in the store) | None | NO |
| 134959 | 2026-09-16T19:28:39.845Z | r6ca2258b89e1 | onset_during_playback | playback | device | no_text_match | 1280 | 711 | None | (none) | (no publication in the store) | None | NO |
| 135586 | 2026-09-16T19:34:00.414Z | r9f1353af06c8 | onset_during_playback | playback | device | no_text_match | 2560 | 1913 | None | (none) | (no publication in the store) | None | NO |
| 185166 | 2026-09-17T07:51:10.436Z | r32791f7110e0 | onset_during_playback | playback | device | no_text_match | 1280 | 889 | 0 | (none) | (no publication in the store) | None | NO |
| 185285 | 2026-09-17T07:52:08.803Z | re29f7ce7f55a | onset_during_playback | gateway_send | device | no_text_match | 0 | None | None | (none) | (no publication in the store) | None | NO |
| 185319 | 2026-09-17T07:52:28.773Z | rfa4be4efb3c5 | onset_during_playback | playback | device | no_text_match | 640 | 282 | 0 | (none) | (no publication in the store) | None | NO |
| 185328 | 2026-09-17T07:52:32.041Z | rf2f675c1bc03 | onset_during_playback | playback | device | no_text_match | 640 | 18 | 0 | (none) | (no publication in the store) | None | NO |
| 205139 | 2026-09-17T20:39:13.937Z | r695bec9155bc | onset_during_playback | gateway_send | device | no_text_match | 1400 | 16538 | None | (none) | (no publication in the store) | None | NO |
| 213104 | 2026-09-17T22:24:47.132Z | r81aaee74d659 | onset_during_playback | playback | device | no_text_match | 2320 | None | 0 | (none) | (no publication in the store) | None | NO |
| 213265 | 2026-09-17T22:25:26.044Z | r0b4e696824b4 | onset_during_playback | playback | device | no_text_match | 6240 | 4913 | 1 | (none) | (no publication in the store) | None | NO |
| 213292 | 2026-09-17T22:25:29.820Z | r2bf08bcdc1e5 | onset_during_playback | playback | device | no_text_match | 1280 | 1035 | 0 | (none) | (no publication in the store) | None | NO |
| 213312 | 2026-09-17T22:25:33.853Z | rfbb269337a82 | onset_during_playback | playback | device | no_text_match | 1280 | 980 | 0 | (none) | (no publication in the store) | None | NO |
| 221301 | 2026-09-18T02:01:40.976Z | rc08d5aaa10a6 | onset_during_playback | playback | device | no_text_match | 640 | 225 | 0 | (none) | (no publication in the store) | None | NO |
| 221353 | 2026-09-18T02:01:53.050Z | r5c3ceb61364c | onset_during_playback | playback | device | no_text_match | 3720 | None | 0 | (none) | (no publication in the store) | None | NO |
| 256411 | 2026-09-18T15:33:56.396Z | r9bbd9a9c6c53 | onset_during_playback | playback | device | no_text_match | 640 | 171 | 0 | (none) | (no publication in the store) | None | NO |
| 278624 | 2026-09-18T21:58:02.465Z | rd4ae15840713 | onset_during_playback | playback | device | no_text_match | 3840 | 2584 | 0 | (none) | (no publication in the store) | None | NO |
| 278964 | 2026-09-18T22:00:05.209Z | raf2a71b48923 | onset_during_playback | playback | device | no_text_match | 15760 | 11632 | 2 | (none) | (no publication in the store) | None | NO |
| 278984 | 2026-09-18T22:00:10.981Z | rb6a837c7517a | onset_during_playback | playback | device | no_text_match | 640 | 20 | None | (none) | (no publication in the store) | None | NO |
| 279426 | 2026-09-18T22:02:49.759Z | r3b11e466d0f5 | onset_during_playback | playback | device | no_text_match | 640 | 51 | 0 | (none) | (no publication in the store) | None | NO |
| 281537 | 2026-09-18T22:29:13.593Z | r31c4346ea4ab | onset_during_playback | playback | device | no_text_match | 1280 | 1715 | 0 | (none) | (no publication in the store) | None | NO |
| 285138 | 2026-09-19T01:50:19.607Z | ra5c071d540b0 | onset_during_playback | playback | device | no_text_match | 4680 | 6679 | 1 | (none) | (no publication in the store) | None | NO |
| 285165 | 2026-09-19T01:50:27.906Z | r18b6003fefdc | onset_during_playback | playback | device | no_text_match | 640 | 166 | 0 | (none) | (no publication in the store) | None | NO |
| 285280 | 2026-09-19T01:52:11.987Z | rf0bcadf0721a | onset_during_playback | playback | device | no_text_match | 4520 | 3544 | 2 | (none) | (no publication in the store) | None | NO |
| 292487 | 2026-09-19T04:05:31.004Z | r724206df34ca | onset_during_playback | playback | device | no_text_match | 11960 | 9272 | 2 | (none) | (no publication in the store) | None | NO |
| 293027 | 2026-09-19T04:09:16.279Z | r21ee24b48cdd | onset_during_playback | playback | device | no_text_match | 14800 | 11178 | 3 | (none) | (no publication in the store) | None | NO |
| 293254 | 2026-09-19T04:10:10.020Z | r5c16998f927f | onset_during_playback | playback | device | no_text_match | 16640 | 12656 | 2 | (none) | (no publication in the store) | None | NO |
| 298357 | 2026-09-19T05:08:55.716Z | r1013d93f59ea | onset_during_playback | playback | device | no_text_match | 640 | 20 | 0 | (none) | (no publication in the store) | None | NO |
| 308113 | 2026-09-19T08:10:16.429Z | re81b23b0db3d | onset_during_playback | playback | device | no_text_match | 4400 | 10464 | 1 | (none) | (no publication in the store) | None | NO |
| 308164 | 2026-09-19T08:10:35.501Z | rfee181c12a22 | onset_during_playback | playback | device | no_text_match | 6920 | 8962 | 1 | (none) | (no publication in the store) | None | NO |
| 308249 | 2026-09-19T08:10:52.651Z | rfa8951c36154 | onset_during_playback | playback | device | no_text_match | 18360 | 13867 | 5 | (none) | (no publication in the store) | None | NO |
| 308310 | 2026-09-19T08:11:02.836Z | rd4d6010ca3a8 | onset_during_playback | playback | device | no_text_match | 640 | 51 | 0 | (none) | (no publication in the store) | None | NO |
| 308338 | 2026-09-19T08:11:07.371Z | r470181c02fc6 | onset_during_playback | playback | device | no_text_match | 0 | None | None | (none) | (no publication in the store) | None | NO |
| 308368 | 2026-09-19T08:11:10.382Z | r8cdae8b65c7a | onset_during_playback | playback | device | no_text_match | 640 | 370 | None | (none) | (no publication in the store) | None | NO |
| 308609 | 2026-09-19T08:12:21.104Z | re0da9c10b02f | onset_during_playback | playback | device | no_text_match | 1280 | 549 | 0 | (none) | (no publication in the store) | None | NO |
| 309414 | 2026-09-19T08:16:38.054Z | r1c282444a198 | onset_during_playback | playback | device | no_text_match | 640 | 63 | 0 | (none) | (no publication in the store) | None | NO |
| 309447 | 2026-09-19T08:16:40.750Z | rde66b09da4e1 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | (none) | (no publication in the store) | None | NO |
| 310048 | 2026-09-19T08:20:24.874Z | r6133638a8c0a | onset_during_playback | playback | device | no_text_match | 6720 | 5167 | 1 | (none) | (no publication in the store) | None | NO |
| 310232 | 2026-09-19T08:21:33.258Z | rc1795c494e13 | onset_during_playback | playback | device | no_text_match | 3080 | None | None | (none) | (no publication in the store) | None | NO |
| 310483 | 2026-09-19T08:23:29.501Z | r2f534e147120 | onset_during_playback | gateway_send | device | no_text_match | 43607 | None | 7 | (none) | (no publication in the store) | None | NO |
| 310954 | 2026-09-19T08:25:58.853Z | rd950bcab41cc | onset_during_playback | playback | device | no_text_match | 4720 | 3638 | 1 | (none) | (no publication in the store) | None | NO |
| 329966 | 2026-09-19T19:56:15.394Z | rda6483c5aa41 | onset_during_playback | gateway_send | device | no_text_match | None | None | None | 329967:barge=-;329969:barge_in=- | (no publication in the store) | None | NO |
| 330003 | 2026-09-19T19:56:18.522Z | r37711c4c855d | onset_during_playback | playback | device | no_text_match | 1280 | 553 | None | 330004:barge=N;330006:barge_in=- | (no publication in the store) | None | NO |
| 330068 | 2026-09-19T19:56:25.301Z | rffda966543d4 | onset_during_playback | playback | device | no_text_match | 1280 | 553 | 0 | 330069:barge=N;330072:barge_in=-;330096:barge_in=- | (no publication in the store) | None | NO |
| 330120 | 2026-09-19T19:56:33.173Z | r91f177f5e877 | onset_during_playback | playback | device | no_text_match | 640 | 32 | 0 | 330121:barge=N;330124:barge_in=- | (no publication in the store) | None | NO |
| 392201 | 2026-09-20T23:45:25.406Z | r0c29698b87be | onset_during_playback | playback | device | no_text_match | 29840 | 28006 | 7 | 392204:barge=N;392206:barge_in=- | 2026-09-20T23:45:24.509Z | 896.1 | NO |
| 410823 | 2026-09-21T05:33:43.370Z | r628ae59534d0 | onset_during_playback | playback | device | no_text_match | 23280 | 17423 | 3 | 410826:barge=N;410828:barge_in=- | 2026-09-21T05:33:42.859Z | 511.0 | NO |
| 420889 | 2026-09-21T14:58:08.618Z | ra5311663deef | onset_during_playback | playback | device | no_text_match | 1280 | 554 | 0 | 420890:barge=N;420893:barge_in=- | (no publication in the store) | None | NO |
| 421170 | 2026-09-21T14:59:27.419Z | r6f7e4f7089b2 | onset_during_playback | playback | device | no_text_match | 8080 | 9499 | 1 | 421171:barge=N;421174:barge_in=- | 2026-09-21T14:59:26.886Z | 532.8 | NO |
| 424364 | 2026-09-21T15:38:50.681Z | rfcc3e26f38c7 | onset_during_playback | playback | device | no_text_match | 640 | 10 | 0 | 424365:barge=N;424368:barge_in=- | (no publication in the store) | None | NO |
| 441762 | 2026-09-21T20:18:40.416Z | r6b43a26002ff | onset_during_playback | playback | device | no_text_match | 640 | 11 | 0 | 441763:barge=N;441766:barge_in=- | (no publication in the store) | None | NO |
| 457132 | 2026-09-22T00:35:26.516Z | r66dc15a324f3 | onset_during_playback | playback | device | no_text_match | 16080 | 12362 | 3 | 457135:barge=N;457137:barge_in=- | (no publication in the store) | None | NO |
| 457181 | 2026-09-22T00:35:38.863Z | rc50cf6d75174 | onset_during_playback | playback | device | no_text_match | 9960 | 7697 | 2 | 457184:barge=N;457186:barge_in=- | (no publication in the store) | None | NO |
| 457298 | 2026-09-22T00:36:11.759Z | raa9eb898a33f | onset_during_playback | playback | device | no_text_match | 28760 | 22327 | 5 | 457301:barge=N;457303:barge_in=- | 2026-09-22T00:36:10.862Z | 897.0 | NO |
| 459654 | 2026-09-22T01:40:42.854Z | r316adc885dd4 | onset_during_playback | playback | device | no_text_match | 11400 | 8780 | 2 | 459657:barge=N;459659:barge_in=- | 2026-09-22T01:40:42.360Z | 493.6 | NO |
| 569883 | 2026-09-23T22:52:41.474Z | r824d6f37440b | onset_during_playback | playback | device | no_text_match | 15380 | 12775 | 4 | 569887:barge=N;569889:barge_in=- | (no publication in the store) | None | NO |
| 570377 | 2026-09-23T22:55:21.322Z | r9acd4d2ac49e | onset_during_playback | playback | device | no_text_match | 50010 | 47425 | 8 | 570381:barge=N;570383:barge_in=- | 2026-09-23T22:55:20.575Z | 746.5 | NO |
| 576020 | 2026-09-24T01:06:47.504Z | r04e361f69849 | onset_during_playback | playback | device | no_text_match | 24840 | 19596 | 5 | 576024:barge=N;576026:barge_in=- | 2026-09-24T01:06:46.992Z | 511.7 | NO |
| 578902 | 2026-09-24T02:49:44.608Z | r9de48ce82e5c | onset_during_playback | playback | device | no_text_match | 85424 | 83398 | 14 | 578906:barge=N;578908:barge_in=- | 2026-09-24T02:49:43.009Z | 1598.7 | NO |

rows carrying a `barge_gate` (task 48's gateway gate table): 120 of 121
rows with an onset publication in the store: 8
rows with a 0.8.3 `speaker_report`: 0

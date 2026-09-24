# Task 83 A.2 -- the four spans (gx10-1 clock, UTC)

`barge-in fired` lines in /home/ryan/.local/state/hexapod/log/brain.log: 138 (2026-09-15 19:59:01.360000+00:00 .. 2026-09-24 02:49:43.521000+00:00)
of those in session `reachy`: 138 (no other session appears; the log names the session on the floor line only, and every one of them is `reachy`)
session ids seen on the floor line: ['reachy']

### onset_to_decision_ms   n=8
  p50=522.2  p90=896.4  max=897.0  min=492.6  mean=637.3
  onset = `speech-onset.json`'s `first_voiced_wall`, the wall stamp Silero takes at the first voiced frame; decision = `barge-in fired`.

### arm_to_decision_ms   n=138
  p50=453.5  p90=2095.1  max=4479.0  min=319.0  mean=952.7
  arm = the first `barge held` line of this arm, one audio frame after `_arm_barge` (Silero `speech_start`, `min_speech_s`=0.10 s after first voiced). A lower bound on onset_to_decision.

### decision_to_cancel_sent_ms   n=138
  p50=0.0  p90=1.0  max=1.0  min=0.0  mean=0.2
  `barge-in fired` -> `barge-in on speech onset during playback`, the line immediately before `await self.send(protocol.barge_in())`.

### arm_to_decision_ms, THE PURE CASE   n=62
  the arms whose only logged hold is `speech_run_too_short`: no
  partial arrived, no audibility flicker, so this span IS the
  speech-run gate's own cost, `MIN_BARGE_SPEECH_RUN_S` = 0.4 s
  (gates.py:113) measured on the endpointer's audio clock.
  p50=426.0  p90=448.0  max=458.0  min=319.0

### cancel_send_returned_ms   n=120
  p50=0.0  p90=0.1  max=1087.0  min=0.0  mean=9.2
  that `await self.send(...)` itself: entry line -> `SpeechFloor.barge`'s line, which is the first statement after the send returns. NOT the Pi's receipt: it is how long the gateway's own socket took to accept the frame.

## per-barge (ids only)

| run_id | fired_ts (UTC) | audible | onset->dec ms | arm->dec ms | dec->sent ms | send ms | holds on this arm |
|---|---|---|---|---|---|---|---|
| r9eedbe5dd9ce | 2026-09-15T19:59:01.360+00:00 | playback | None | 2060.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| rd803c8a0d021 | 2026-09-15T20:43:13.890+00:00 | playback | None | 748.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| rcae5ccd4bd34 | 2026-09-15T20:43:20.117+00:00 | playback | None | 1791.0 | 0.0 | 0.0 | not_audible |
| rc59ddadfc577 | 2026-09-15T20:43:24.193+00:00 | playback | None | 2410.0 | 1.0 | 0.0 | not_audible,speech_run_too_short,cooldown,speech_run_too_short,not_audible,short_partial |
| r4882d804030f | 2026-09-15T20:43:38.143+00:00 | playback | None | 362.0 | 0.0 | 1.0 | speech_run_too_short,short_partial |
| r7ec58a827ed9 | 2026-09-15T20:43:48.212+00:00 | playback | None | 4479.0 | 0.0 | 0.0 | speech_run_too_short,short_partial,speech_run_too_short |
| r847ffc70f801 | 2026-09-15T20:44:09.952+00:00 | playback | None | 1003.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| r6d0a280cc03e | 2026-09-15T20:44:12.019+00:00 | playback | None | 830.0 | 0.0 | 1.0 | speech_run_too_short,cooldown |
| r50cf5816a5d3 | 2026-09-15T21:49:00.586+00:00 | gateway_send | None | 385.0 | 0.0 | 0.0 | speech_run_too_short |
| re103f3dfa6dd | 2026-09-15T21:50:14.823+00:00 | playback | None | 446.0 | 0.0 | 0.0 | speech_run_too_short |
| None | 2026-09-16T04:34:11.683+00:00 | playback | None | 385.0 | 0.0 | None | speech_run_too_short |
| r2a0af1e8883b | 2026-09-16T04:35:00.129+00:00 | playback | None | 383.0 | 0.0 | 0.0 | speech_run_too_short |
| None | 2026-09-16T18:09:40.645+00:00 | playback | None | 555.0 | 0.0 | None | speech_run_too_short,short_partial |
| None | 2026-09-16T18:10:03.558+00:00 | playback | None | 751.0 | 0.0 | None | speech_run_too_short,short_partial |
| r4e2b1d2e62cc | 2026-09-16T18:15:21.078+00:00 | playback | None | 1411.0 | 0.0 | 0.0 | not_audible |
| r7103683f7413 | 2026-09-16T19:17:02.326+00:00 | playback | None | 3136.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| None | 2026-09-16T19:17:07.638+00:00 | playback | None | 385.0 | 0.0 | None | speech_run_too_short |
| r6161055bba7a | 2026-09-16T19:17:10.582+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| r769f9b8dd598 | 2026-09-16T19:17:13.916+00:00 | playback | None | 2694.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,not_audible |
| rde9507328181 | 2026-09-16T19:17:16.469+00:00 | gateway_send | None | 704.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,cooldown |
| r5ed2c84d915b | 2026-09-16T19:17:20.692+00:00 | playback | None | 766.0 | 1.0 | 0.0 | not_audible |
| r8fb115522b1e | 2026-09-16T19:17:24.161+00:00 | playback | None | 457.0 | 0.0 | 0.0 | not_audible |
| r23cfbf12436f | 2026-09-16T19:17:27.867+00:00 | playback | None | 967.0 | 0.0 | 0.0 | speech_run_too_short,not_audible |
| r993b2112646b | 2026-09-16T19:17:34.004+00:00 | playback | None | 446.0 | 1.0 | 0.0 | speech_run_too_short |
| r7f1a4c5731b6 | 2026-09-16T19:17:37.084+00:00 | playback | None | 392.0 | 0.0 | 0.0 | speech_run_too_short |
| rd0e1f5dea3c1 | 2026-09-16T19:17:39.893+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| rbdcce4483438 | 2026-09-16T19:17:46.548+00:00 | playback | None | 319.0 | 0.0 | 0.0 | speech_run_too_short |
| r2c4200daaae2 | 2026-09-16T19:17:53.141+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| r26b90d2aa1a8 | 2026-09-16T19:18:00.437+00:00 | playback | None | 385.0 | 0.0 | 0.0 | speech_run_too_short |
| r81e9f12ca1bb | 2026-09-16T19:18:15.285+00:00 | playback | None | 385.0 | 0.0 | 0.0 | speech_run_too_short |
| rd321659c3031 | 2026-09-16T19:18:18.424+00:00 | playback | None | 1923.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,not_audible |
| rf92d050b2807 | 2026-09-16T19:18:20.468+00:00 | playback | None | 831.0 | 0.0 | 0.0 | not_audible |
| r6b2c256dc234 | 2026-09-16T19:18:22.516+00:00 | gateway_send | None | 1598.0 | 0.0 | 0.0 | not_audible |
| rbbe59e30b613 | 2026-09-16T19:18:26.804+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| re2f64a4b6c51 | 2026-09-16T19:18:30.132+00:00 | playback | None | 1662.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,cooldown,short_partial,speech_run_too_short |
| r4e25da72f517 | 2026-09-16T19:18:41.439+00:00 | playback | None | 1323.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| None | 2026-09-16T19:18:43.573+00:00 | gateway_send | None | 768.0 | 0.0 | None | not_audible,cooldown |
| r8392b656d8e6 | 2026-09-16T19:18:53.621+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| rb20562c1b83c | 2026-09-16T19:18:56.371+00:00 | gateway_send | None | 448.0 | 1.0 | 0.0 | speech_run_too_short |
| rf7c6f33fd8a4 | 2026-09-16T19:19:11.159+00:00 | playback | None | 3843.0 | 0.0 | 0.0 | speech_run_too_short,short_partial,speech_run_too_short |
| rf17e251933c5 | 2026-09-16T19:21:37.469+00:00 | playback | None | 1482.0 | 0.0 | 0.0 | not_audible |
| rf7dac22ab9a7 | 2026-09-16T19:21:49.040+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| None | 2026-09-16T19:21:51.088+00:00 | gateway_send | None | 1663.0 | 0.0 | None | not_audible |
| re08ebc2c9274 | 2026-09-16T19:22:01.454+00:00 | playback | None | 958.0 | 0.0 | 1.0 | not_audible,short_partial,speech_run_too_short |
| r5c5026ced8d6 | 2026-09-16T19:22:11.249+00:00 | playback | None | 386.0 | 1.0 | 0.0 | not_audible,speech_run_too_short |
| ra49bb0fcdd50 | 2026-09-16T19:22:20.333+00:00 | playback | None | 445.0 | 0.0 | 1.0 | speech_run_too_short |
| raad6cc4d0b39 | 2026-09-16T19:22:38.830+00:00 | gateway_send | None | 1407.0 | 0.0 | 0.0 | not_audible |
| r840087a1ee2e | 2026-09-16T19:22:40.942+00:00 | gateway_send | None | 831.0 | 0.0 | 0.0 | not_audible,cooldown |
| rd6bdbc5a142e | 2026-09-16T19:22:48.750+00:00 | playback | None | 448.0 | 0.0 | 1.0 | speech_run_too_short |
| r5fba70075c07 | 2026-09-16T19:22:58.222+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| r20f37d424eb2 | 2026-09-16T19:23:15.501+00:00 | playback | None | 383.0 | 0.0 | 0.0 | speech_run_too_short |
| None | 2026-09-16T19:23:17.485+00:00 | playback | None | 768.0 | 1.0 | None | speech_run_too_short,cooldown |
| r3b463092a7ae | 2026-09-16T19:23:19.726+00:00 | gateway_send | None | 1408.0 | 0.0 | 0.0 | not_audible |
| re8eca097c6a2 | 2026-09-16T19:23:22.348+00:00 | gateway_send | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| r5973b379a053 | 2026-09-16T19:25:04.172+00:00 | playback | None | 449.0 | 0.0 | 0.0 | speech_run_too_short |
| r6233fbd953c1 | 2026-09-16T19:25:06.218+00:00 | gateway_send | None | 1535.0 | 0.0 | 0.0 | not_audible |
| r9d09e6f93df3 | 2026-09-16T19:25:09.549+00:00 | playback | None | 386.0 | 1.0 | 0.0 | not_audible,speech_run_too_short |
| r8fb9f77e4c40 | 2026-09-16T19:25:22.677+00:00 | playback | None | 460.0 | 1.0 | 0.0 | not_audible |
| rde7db5d30a2e | 2026-09-16T19:25:26.197+00:00 | playback | None | 458.0 | 1.0 | 0.0 | speech_run_too_short |
| r091aa12b9224 | 2026-09-16T19:25:31.882+00:00 | playback | None | 380.0 | 0.0 | 0.0 | speech_run_too_short |
| r646e1d65e501 | 2026-09-16T19:25:34.441+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short,cooldown |
| r744170313d7f | 2026-09-16T19:25:40.907+00:00 | playback | None | 2817.0 | 0.0 | 0.0 | not_audible |
| rd7e12fb4990b | 2026-09-16T19:25:43.529+00:00 | gateway_send | None | 1856.0 | 0.0 | 1.0 | not_audible,short_partial,speech_run_too_short |
| reb3aea88a756 | 2026-09-16T19:27:01.863+00:00 | gateway_send | None | 382.0 | 0.0 | 0.0 | speech_run_too_short |
| r7994eff113bb | 2026-09-16T19:27:07.561+00:00 | playback | None | 2561.0 | 1.0 | 0.0 | not_audible,short_partial |
| rc0a3a8a2e31a | 2026-09-16T19:27:10.825+00:00 | playback | None | 2177.0 | 0.0 | 0.0 | not_audible,short_partial,speech_run_too_short,not_audible,speech_run_too_short |
| r10bc99280915 | 2026-09-16T19:27:14.471+00:00 | playback | None | 447.0 | 0.0 | 1.0 | speech_run_too_short |
| rad55558ad8ad | 2026-09-16T19:27:36.294+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| rfbe5fcadf488 | 2026-09-16T19:27:39.110+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| rf38660a2926e | 2026-09-16T19:27:46.853+00:00 | gateway_send | None | 2046.0 | 0.0 | 0.0 | not_audible |
| r6ca2258b89e1 | 2026-09-16T19:28:39.844+00:00 | playback | None | 1789.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| r9f1353af06c8 | 2026-09-16T19:34:00.414+00:00 | playback | None | 3009.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| r32791f7110e0 | 2026-09-17T07:51:10.436+00:00 | playback | None | 445.0 | 0.0 | 0.0 | speech_run_too_short |
| re29f7ce7f55a | 2026-09-17T07:52:08.803+00:00 | gateway_send | None | 895.0 | 0.0 | 0.0 | not_audible |
| rfa4be4efb3c5 | 2026-09-17T07:52:28.772+00:00 | playback | None | 384.0 | 0.0 | 1.0 | not_audible,speech_run_too_short |
| rf2f675c1bc03 | 2026-09-17T07:52:32.041+00:00 | playback | None | 1733.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,not_audible |
| r695bec9155bc | 2026-09-17T20:39:13.937+00:00 | gateway_send | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| r81aaee74d659 | 2026-09-17T22:24:47.131+00:00 | playback | None | 384.0 | 1.0 | 0.0 | speech_run_too_short |
| r0b4e696824b4 | 2026-09-17T22:25:26.043+00:00 | playback | None | 384.0 | 1.0 | 0.0 | speech_run_too_short |
| r2bf08bcdc1e5 | 2026-09-17T22:25:29.819+00:00 | playback | None | 385.0 | 0.0 | 1.0 | speech_run_too_short |
| rfbb269337a82 | 2026-09-17T22:25:33.852+00:00 | playback | None | 383.0 | 1.0 | 0.0 | speech_run_too_short |
| rc08d5aaa10a6 | 2026-09-18T02:01:40.975+00:00 | playback | None | 447.0 | 1.0 | 0.0 | not_audible,speech_run_too_short |
| r5c3ceb61364c | 2026-09-18T02:01:53.049+00:00 | playback | None | 619.0 | 1.0 | 0.0 | speech_run_too_short,short_partial |
| r9bbd9a9c6c53 | 2026-09-18T15:33:56.395+00:00 | playback | None | 1149.0 | 1.0 | 0.0 | not_audible,short_partial |
| None | 2026-09-18T21:55:59.456+00:00 | playback | None | 385.0 | 1.0 | None | speech_run_too_short |
| rd4ae15840713 | 2026-09-18T21:58:02.464+00:00 | playback | None | 445.0 | 0.0 | 0.0 | speech_run_too_short |
| None | 2026-09-18T21:58:54.790+00:00 | playback | None | 939.0 | 0.0 | None | speech_run_too_short,short_partial |
| raf2a71b48923 | 2026-09-18T22:00:05.209+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| rb6a837c7517a | 2026-09-18T22:00:10.980+00:00 | playback | None | 393.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| None | 2026-09-18T22:00:33.243+00:00 | playback | None | 386.0 | 0.0 | None | speech_run_too_short |
| r3b11e466d0f5 | 2026-09-18T22:02:49.759+00:00 | playback | None | 711.0 | 0.0 | 0.0 | not_audible |
| None | 2026-09-18T22:02:52.311+00:00 | gateway_send | None | 577.0 | 0.0 | None | not_audible,speech_run_too_short,cooldown |
| r31c4346ea4ab | 2026-09-18T22:29:13.593+00:00 | playback | None | 385.0 | 0.0 | 0.0 | speech_run_too_short |
| ra5c071d540b0 | 2026-09-19T01:50:19.606+00:00 | playback | None | 384.0 | 1.0 | 0.0 | speech_run_too_short |
| r18b6003fefdc | 2026-09-19T01:50:27.906+00:00 | playback | None | 875.0 | 0.0 | 0.0 | not_audible,short_partial |
| rf0bcadf0721a | 2026-09-19T01:52:11.987+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| r724206df34ca | 2026-09-19T04:05:31.004+00:00 | playback | None | 384.0 | 0.0 | 0.0 | speech_run_too_short |
| r21ee24b48cdd | 2026-09-19T04:09:16.279+00:00 | playback | None | 447.0 | 0.0 | 0.0 | speech_run_too_short |
| r5c16998f927f | 2026-09-19T04:10:10.019+00:00 | playback | None | 1003.0 | 1.0 | 0.0 | speech_run_too_short,short_partial |
| r1013d93f59ea | 2026-09-19T05:08:55.716+00:00 | playback | None | 1581.0 | 0.0 | 0.0 | not_audible |
| re81b23b0db3d | 2026-09-19T08:10:16.428+00:00 | playback | None | 447.0 | 1.0 | 0.0 | speech_run_too_short |
| None | 2026-09-19T08:10:19.308+00:00 | gateway_send | None | 384.0 | 1.0 | None | speech_run_too_short |
| rfee181c12a22 | 2026-09-19T08:10:35.500+00:00 | playback | None | 385.0 | 0.0 | 0.0 | speech_run_too_short |
| rfa8951c36154 | 2026-09-19T08:10:52.651+00:00 | playback | None | 446.0 | 0.0 | 0.0 | speech_run_too_short |
| rd4d6010ca3a8 | 2026-09-19T08:11:02.836+00:00 | playback | None | 776.0 | 0.0 | 0.0 | not_audible |
| r470181c02fc6 | 2026-09-19T08:11:07.370+00:00 | playback | None | 1471.0 | 0.0 | 1.0 | not_audible,speech_run_too_short |
| r8cdae8b65c7a | 2026-09-19T08:11:10.381+00:00 | playback | None | 1154.0 | 0.0 | 0.0 | not_audible,speech_run_too_short,cooldown,speech_run_too_short |
| None | 2026-09-19T08:12:05.673+00:00 | playback | None | 448.0 | 0.0 | None | speech_run_too_short |
| re0da9c10b02f | 2026-09-19T08:12:21.104+00:00 | playback | None | 4038.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| None | 2026-09-19T08:16:33.098+00:00 | playback | None | 613.0 | 1.0 | None | speech_run_too_short,short_partial |
| r1c282444a198 | 2026-09-19T08:16:38.053+00:00 | playback | None | 2296.0 | 0.0 | 1.0 | speech_run_too_short,not_audible |
| rde66b09da4e1 | 2026-09-19T08:16:40.749+00:00 | gateway_send | None | 392.0 | 1.0 | 0.0 | speech_run_too_short |
| None | 2026-09-19T08:20:16.929+00:00 | playback | None | 385.0 | 1.0 | None | speech_run_too_short |
| r6133638a8c0a | 2026-09-19T08:20:24.874+00:00 | playback | None | 394.0 | 0.0 | 0.0 | speech_run_too_short |
| rc1795c494e13 | 2026-09-19T08:21:33.258+00:00 | playback | None | 3238.0 | 0.0 | 0.0 | speech_run_too_short,short_partial,speech_run_too_short,short_partial |
| r2f534e147120 | 2026-09-19T08:23:29.501+00:00 | gateway_send | None | 384.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| rd950bcab41cc | 2026-09-19T08:25:58.853+00:00 | playback | None | 619.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| rda6483c5aa41 | 2026-09-19T19:56:15.393+00:00 | gateway_send | None | 399.0 | 1.0 | 0.0 | speech_run_too_short |
| r37711c4c855d | 2026-09-19T19:56:18.521+00:00 | playback | None | 1607.0 | 1.0 | 0.0 | not_audible,speech_run_too_short |
| rffda966543d4 | 2026-09-19T19:56:25.300+00:00 | playback | None | 2817.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| None | 2026-09-19T19:56:27.794+00:00 | gateway_send | None | 833.0 | 0.0 | None | not_audible,speech_run_too_short,cooldown |
| r91f177f5e877 | 2026-09-19T19:56:33.172+00:00 | playback | None | 1153.0 | 1.0 | 0.0 | not_audible |
| r0c29698b87be | 2026-09-20T23:45:25.406+00:00 | playback | 896.1 | 832.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| r628ae59534d0 | 2026-09-21T05:33:43.369+00:00 | playback | 510.0 | 382.0 | 1.0 | 0.0 | speech_run_too_short |
| ra5311663deef | 2026-09-21T14:58:08.618+00:00 | playback | None | 3941.0 | 0.0 | 0.0 | not_audible,speech_run_too_short |
| r6f7e4f7089b2 | 2026-09-21T14:59:27.419+00:00 | playback | 532.8 | 407.0 | 0.0 | 0.0 | speech_run_too_short |
| rfcc3e26f38c7 | 2026-09-21T15:38:50.681+00:00 | playback | None | 708.0 | 0.0 | 0.0 | not_audible |
| r6b43a26002ff | 2026-09-21T20:18:40.416+00:00 | playback | None | 848.0 | 0.0 | 0.0 | not_audible |
| r66dc15a324f3 | 2026-09-22T00:35:26.515+00:00 | playback | None | 450.0 | 0.0 | 0.0 | speech_run_too_short |
| rc50cf6d75174 | 2026-09-22T00:35:38.863+00:00 | playback | None | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| raa9eb898a33f | 2026-09-22T00:36:11.759+00:00 | playback | 897.0 | 834.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| r316adc885dd4 | 2026-09-22T01:40:42.853+00:00 | playback | 492.6 | 383.0 | 1.0 | 0.0 | speech_run_too_short |
| None | 2026-09-22T07:34:48.923+00:00 | playback | None | 448.0 | 1.0 | None | speech_run_too_short |
| None | 2026-09-22T07:38:50.815+00:00 | playback | None | 552.0 | 0.0 | None | speech_run_too_short,short_partial |
| r824d6f37440b | 2026-09-23T22:52:41.474+00:00 | playback | None | 375.0 | 0.0 | 0.0 | speech_run_too_short |
| r9acd4d2ac49e | 2026-09-23T22:55:21.322+00:00 | playback | 746.5 | 619.0 | 0.0 | 0.0 | speech_run_too_short,short_partial |
| r04e361f69849 | 2026-09-24T01:06:47.504+00:00 | playback | 511.7 | 448.0 | 0.0 | 0.0 | speech_run_too_short |
| r9de48ce82e5c | 2026-09-24T02:49:43.521+00:00 | playback | 511.7 | 384.0 | 0.0 | 1087.0 | speech_run_too_short |

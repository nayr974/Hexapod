# Task 10 measurement: A2-local

Generated 2026-09-07T13:26:15+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A2-local/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788785033' --until '@1788787573'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r52334adb6e82 | 12:44:56.778 | speech_end | 35 | 0.393 | 0.000 | 0.351 | 0.839 | 1.791 | 3.466 | 3.84 | driven |
| rc7d85e8b9baa | 12:45:15.776 | speech_end | 73 | 0.366 | 0.000 | 0.975 | 1.645 | 2.561 | 28.483 | 24.48 | driven |
| r9181894189ba | 12:45:58.276 | speech_end | 53 | 0.392 | 0.000 | 3.690 | 4.139 | 4.819 | 32.620 | 28.44 | driven |
| r9f38e43487dc | 12:46:46.603 | speech_end | 38 | 0.393 | 0.000 | 0.376 | 1.202 | 2.115 | 5.225 | 4.72 | driven |
| ra7bc2909418c | 12:47:06.307 | speech_end | 64 | 0.365 | 0.000 | 1.107 | 2.998 | 4.031 | 28.092 | 25.20 | driven |
| r99ba566f76cc | 12:47:49.597 | speech_end | 47 | 0.392 | 0.000 | 1.028 | 2.332 | 3.256 | 19.348 | 17.36 | driven |
| rbcb85432597d | 12:48:22.798 | speech_end | 25 | 0.368 | 0.000 | 1.469 | 4.044 | 4.970 | 22.774 | 20.56 | driven |
| rf0bc19e5f899 | 12:49:14.566 | first_delta | - | - | - | - | 1.705 | 13.767 | 22.464 | 20.24 | driven |
| r8e32a05173ef | 12:49:49.032 | speech_end | 84 | 0.393 | 0.000 | 1.025 | 2.724 | 4.916 | 121.373 | 92.68 | driven |
| r146b140dc972 | 12:52:08.604 | speech_end | 67 | 0.425 | 0.001 | 19.167 | 20.700 | 24.518 | 17.136 | 17.84 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.724 | 20.700 | 0.839 | 20.700 | 2.07 |
| eos -> first audio sent | 10 | 4.819 | 24.518 | 1.791 | 24.518 | 5.03 |
| eos -> final | 9 | 0.392 | 0.425 | 0.365 | 0.425 | - |
| send -> first delta (TTFT) | 9 | 1.028 | 19.167 | 0.351 | 19.167 | - |
| first audio -> last audio | 10 | 22.774 | 121.373 | 3.466 | 121.373 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r52334adb6e82 | 12:45:02.891 | 5.38 | 21 | 3 | 3270 | 192 | 6 | 999 | 0 | yes |
| rc7d85e8b9baa | 12:45:51.531 | 34.42 | 441 | 3 | 27182 | 1224 | 125 | 3708 | 0 | yes |
| r9181894189ba | 12:46:41.578 | 39.23 | 512 | 3 | 30908 | 1422 | 188 | 5520 | 0 | yes |
| r9f38e43487dc | 12:46:55.210 | 7.84 | 80 | 4 | 4992 | 236 | 7 | 1292 | 0 | yes |
| ra7bc2909418c | 12:47:43.101 | 35.33 | 450 | 2 | 26823 | 1260 | 123 | 3726 | 0 | yes |
| r99ba566f76cc | 12:48:15.719 | 24.71 | 298 | 3 | 18771 | 868 | 38 | 3746 | 0 | yes |
| rbcb85432597d | 12:48:54.501 | 29.87 | 318 | 1 | 21868 | 1028 | 69 | 3696 | 0 | yes |
| r62655ea17e6f | 12:49:37.700 | 35.94 | 261 | 2 | 31840 | 818 | 26 | 9193 | 0 | no |
| rf0bc19e5f899 | 12:49:58.050 | 43.49 | 349 | 1 | 11674 | 1012 | 269 | 76 | 0 | yes |
| r8e32a05173ef | 12:52:07.710 | 137.27 | 1582 | 13 | 110023 | 4634 | 727 | 3736 | 256 | yes |
| r146b140dc972 | 12:52:53.723 | 25.54 | 295 | 1 | 16518 | 892 | 36 | 1227 | 64 | yes |

- **underrun_chunks** over the 10 joined turns: total 34, p50 3, p95 13, max 13
- **behind_ms** over the 10 joined turns: total 272029, p50 21868, p95 110023, max 110023
- **wall_s** over the 10 joined turns: total 383.08, p50 34.42, p95 137.27, max 137.27
- **chunks** over the 10 joined turns: total 12768, p50 1028, p95 4634, max 4634
- **slow** over the 10 joined turns: total 1588, p50 123, p95 727, max 727

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r52334adb6e82 | 0.839 | 1.791 | 3.466 | 5.38 | 3 | 3270 | 6/192 |
| rc7d85e8b9baa | 1.645 | 2.561 | 28.483 | 34.42 | 3 | 27182 | 125/1224 |
| r9181894189ba | 4.139 | 4.819 | 32.620 | 39.23 | 3 | 30908 | 188/1422 |
| r9f38e43487dc | 1.202 | 2.115 | 5.225 | 7.84 | 4 | 4992 | 7/236 |
| ra7bc2909418c | 2.998 | 4.031 | 28.092 | 35.33 | 2 | 26823 | 123/1260 |
| r99ba566f76cc | 2.332 | 3.256 | 19.348 | 24.71 | 3 | 18771 | 38/868 |
| rbcb85432597d | 4.044 | 4.970 | 22.774 | 29.87 | 1 | 21868 | 69/1028 |
| rf0bc19e5f899 | 1.705 | 13.767 | 22.464 | 43.49 | 1 | 11674 | 269/1012 |
| r8e32a05173ef | 2.724 | 4.916 | 121.373 | 137.27 | 13 | 110023 | 727/4634 |
| r146b140dc972 | 20.700 | 24.518 | 17.136 | 25.54 | 1 | 16518 | 36/892 |

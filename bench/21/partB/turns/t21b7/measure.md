# Task 10 measurement: t21b7

Generated 2026-09-07T16:10:26+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/21/partB/turns/t21b7/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788796791' --until '@1788797425'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r548db2b200eb |  | - | - | - | - | - | - | - | 24.770 | 23.28 | driven |
| r6fad46ab2ba2 | 16:00:55.188 | speech_end | 35 | 0.376 | 0.001 | 0.867 | 1.334 | 1.928 | 19.181 | 24.44 | driven |
| r4733c75f5116 | 16:02:06.287 | speech_end | 53 | 0.402 | 0.000 | 6.927 | 7.431 | 11.349 | 36.907 | 33.04 | driven |
| rdf40f70ecf4f | 16:03:28.665 | first_delta | - | - | - | - | 0.089 | 4.181 | 24.814 | 12.04 | driven |
| r5a905b46cb30 | 16:04:03.200 | speech_end | 64 | 0.372 | 0.000 | 1.372 | 2.844 | 3.436 | 30.336 | 39.08 | driven |
| r38a157971706 | 16:04:48.249 | speech_end | 47 | 0.399 | 0.001 | 2.347 | 3.939 | 4.552 | 21.762 | 27.76 | driven |
| r81ce5c5821d1 | 16:05:24.889 | speech_end | 26 | 0.399 | 0.001 | 1.491 | 2.968 | 3.554 | 20.226 | 26.56 | driven |
| r221de921c9de | 16:06:21.508 | first_delta | - | - | - | - | 1.280 | 2.634 | 39.406 | 28.44 | driven |
| r8c102c34e05f | 16:07:15.984 | speech_end | 84 | 0.376 | 0.000 | 1.516 | 2.995 | 3.584 | 29.013 | 37.28 | driven |
| raa1d946ca33e | 16:08:01.894 | speech_end | 67 | 0.405 | 0.001 | 1.595 | 3.283 | 3.872 | 47.307 | 60.80 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 2.968 | 7.431 | 0.089 | 7.431 | 2.07 |
| eos -> first audio sent | 9 | 3.584 | 11.349 | 1.928 | 11.349 | 5.03 |
| eos -> final | 7 | 0.399 | 0.405 | 0.372 | 0.405 | - |
| send -> first delta (TTFT) | 7 | 1.516 | 6.927 | 0.867 | 6.927 | - |
| first audio -> last audio | 10 | 29.013 | 47.307 | 19.181 | 47.307 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r6fad46ab2ba2 | 16:01:21.524 | 25.13 | 404 | 1 | 17800 | 1265 | 186 | 1041 | 0 | yes |
| r548db2b200eb | 16:01:56.166 | 27.66 | 450 | 3 | 23574 | 1210 | 55 | 3416 | 0 | yes |
| rfc927227e940 | 16:02:36.219 | 56.63 | 757 | 0 | 25316 | 2073 | 579 | 74 | 96 | no |
| r4733c75f5116 | 16:03:09.367 | 55.79 | 525 | 0 | 20731 | 1710 | 469 | 71 | 64 | yes |
| r118773a3d896 | 16:03:59.237 | 50.68 | 905 | 0 | 35230 | 2529 | 569 | 2199 | 96 | no |
| rdf40f70ecf4f | 16:04:11.379 | 42.75 | 171 | 1 | 6167 | 625 | 141 | 68 | 0 | yes |
| r5a905b46cb30 | 16:04:50.542 | 45.64 | 706 | 1 | 24917 | 2027 | 565 | 75 | 192 | yes |
| r38a157971706 | 16:05:20.495 | 29.54 | 477 | 1 | 20009 | 1432 | 235 | 588 | 0 | yes |
| r81ce5c5821d1 | 16:05:54.926 | 28.18 | 526 | 0 | 19128 | 1382 | 238 | 593 | 0 | yes |
| re0fc59e37c31 | 16:07:05.836 | 65.17 | 862 | 5 | 56020 | 2653 | 326 | 9210 | 128 | no |
| r221de921c9de | 16:07:34.321 | 72.85 | 518 | 0 | 17396 | 1478 | 398 | 73 | 0 | yes |
| r8c102c34e05f | 16:08:11.627 | 53.79 | 663 | 0 | 23648 | 1926 | 537 | 73 | 0 | yes |
| raa1d946ca33e | 16:09:12.683 | 68.83 | 1155 | 1 | 40110 | 3161 | 905 | 70 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 8, p50 1, p95 3, max 3
- **behind_ms** over the 10 joined turns: total 213480, p50 20731, p95 40110, max 40110
- **wall_s** over the 10 joined turns: total 450.16, p50 45.64, p95 72.85, max 72.85
- **chunks** over the 10 joined turns: total 16216, p50 1478, p95 3161, max 3161
- **slow** over the 10 joined turns: total 3729, p50 398, p95 905, max 905

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r548db2b200eb | - | - | 24.770 | 27.66 | 3 | 23574 | 55/1210 |
| r6fad46ab2ba2 | 1.334 | 1.928 | 19.181 | 25.13 | 1 | 17800 | 186/1265 |
| r4733c75f5116 | 7.431 | 11.349 | 36.907 | 55.79 | 0 | 20731 | 469/1710 |
| rdf40f70ecf4f | 0.089 | 4.181 | 24.814 | 42.75 | 1 | 6167 | 141/625 |
| r5a905b46cb30 | 2.844 | 3.436 | 30.336 | 45.64 | 1 | 24917 | 565/2027 |
| r38a157971706 | 3.939 | 4.552 | 21.762 | 29.54 | 1 | 20009 | 235/1432 |
| r81ce5c5821d1 | 2.968 | 3.554 | 20.226 | 28.18 | 0 | 19128 | 238/1382 |
| r221de921c9de | 1.280 | 2.634 | 39.406 | 72.85 | 0 | 17396 | 398/1478 |
| r8c102c34e05f | 2.995 | 3.584 | 29.013 | 53.79 | 0 | 23648 | 537/1926 |
| raa1d946ca33e | 3.283 | 3.872 | 47.307 | 68.83 | 1 | 40110 | 905/3161 |

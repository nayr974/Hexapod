# Task 10 measurement: task28-e3-aligned

Generated 2026-09-11T04:32:12+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1789100678' --until '@1789101216'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| red79b8cf358f | 04:25:38.667 | speech_end | 35 | 0.394 | 0.000 | 0.896 | 1.330 | 1.920 | 14.719 | 18.20 | driven |
| r0636adb38d09 | 04:26:10.838 | first_delta | - | - | - | - | 0.407 | 1.257 | 17.671 | 11.72 | driven |
| r03e415a4895f | 04:26:37.607 | speech_end | 53 | 0.394 | 0.000 | 0.404 | 0.888 | 1.490 | 25.056 | 32.88 | driven |
| rbf1fa51654d9 | 04:27:20.471 | first_delta | - | - | - | - | 0.501 | 1.258 | 2.067 | 3.32 | driven |
| r990e223cd3a5 | 04:27:36.116 | speech_end | 63 | 0.410 | 0.000 | 0.424 | 0.882 | 3.033 | 23.958 | 31.08 | driven |
| r25854a467a1d | 04:28:14.366 | speech_end | 47 | 0.368 | 0.000 | 0.415 | 0.852 | 1.443 | 33.341 | 42.12 | driven |
| r41b0031fa8b5 | 04:28:59.566 | speech_end | 25 | 0.393 | 0.000 | 0.401 | 0.835 | 1.424 | 35.168 | 44.16 | driven |
| r81fa630414e3 | 04:29:55.458 | first_delta | - | - | - | - | 0.482 | 3.280 | 48.136 | 30.36 | driven |
| r30c09f01158e | 04:30:55.141 | speech_end | 84 | 0.428 | 0.000 | 0.443 | 1.350 | 2.639 | 23.249 | 30.36 | driven |
| r4c04505a5fe3 | 04:31:34.172 | speech_end | 67 | 0.399 | 0.000 | 0.425 | 0.874 | 1.597 | 34.600 | 43.92 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 0.874 | 1.350 | 0.407 | 1.350 | 2.07 |
| eos -> first audio sent | 10 | 1.597 | 3.280 | 1.257 | 3.280 | 5.03 |
| eos -> final | 7 | 0.394 | 0.428 | 0.368 | 0.428 | - |
| send -> first delta (TTFT) | 7 | 0.424 | 0.896 | 0.401 | 0.896 | - |
| first audio -> last audio | 10 | 25.056 | 48.136 | 2.067 | 48.136 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| red79b8cf358f | 04:25:59.620 | 19.66 | 281 | 2 | 13703 | 929 | 103 | 1564 | 0 | yes |
| rb0835fb93c86 | 04:26:27.650 | 20.78 | 284 | 4 | 17334 | 819 | 27 | 3655 | 0 | no |
| r0636adb38d09 | 04:26:39.362 | 28.51 | 172 | 0 | 5907 | 597 | 136 | 67 | 128 | yes |
| r03e415a4895f | 04:27:12.259 | 33.83 | 552 | 1 | 23021 | 1682 | 336 | 600 | 0 | yes |
| rca1755546d99 | 04:27:42.915 | 28.17 | 378 | 0 | 21260 | 1245 | 101 | 3299 | 0 | no |
| rbf1fa51654d9 | 04:27:46.243 | 25.76 | 57 | 1 | 194 | 170 | 5 | 64 | 0 | yes |
| r990e223cd3a5 | 04:28:17.408 | 40.45 | 491 | 0 | 19142 | 1595 | 439 | 74 | 192 | yes |
| r25854a467a1d | 04:28:59.649 | 44.49 | 649 | 0 | 28446 | 2157 | 541 | 544 | 32 | yes |
| r41b0031fa8b5 | 04:29:46.432 | 46.07 | 666 | 2 | 31947 | 2267 | 510 | 1954 | 0 | yes |
| re8416f161107 | 04:30:43.263 | 55.98 | 668 | 4 | 52177 | 2269 | 83 | 8598 | 256 | no |
| r81fa630414e3 | 04:31:13.981 | 78.50 | 456 | 1 | 18711 | 1559 | 428 | 71 | 0 | yes |
| r30c09f01158e | 04:31:44.381 | 48.36 | 457 | 1 | 18749 | 1560 | 427 | 69 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 8, p50 1, p95 2, max 2
- **behind_ms** over the 9 joined turns: total 159820, p50 18749, p95 31947, max 31947
- **wall_s** over the 9 joined turns: total 365.63, p50 40.45, p95 78.5, max 78.5
- **chunks** over the 9 joined turns: total 12516, p50 1560, p95 2267, max 2267
- **slow** over the 9 joined turns: total 2925, p50 427, p95 541, max 541

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| red79b8cf358f | 1.330 | 1.920 | 14.719 | 19.66 | 2 | 13703 | 103/929 |
| r0636adb38d09 | 0.407 | 1.257 | 17.671 | 28.51 | 0 | 5907 | 136/597 |
| r03e415a4895f | 0.888 | 1.490 | 25.056 | 33.83 | 1 | 23021 | 336/1682 |
| rbf1fa51654d9 | 0.501 | 1.258 | 2.067 | 25.76 | 1 | 194 | 5/170 |
| r990e223cd3a5 | 0.882 | 3.033 | 23.958 | 40.45 | 0 | 19142 | 439/1595 |
| r25854a467a1d | 0.852 | 1.443 | 33.341 | 44.49 | 0 | 28446 | 541/2157 |
| r41b0031fa8b5 | 0.835 | 1.424 | 35.168 | 46.07 | 2 | 31947 | 510/2267 |
| r81fa630414e3 | 0.482 | 3.280 | 48.136 | 78.50 | 1 | 18711 | 428/1559 |
| r30c09f01158e | 1.350 | 2.639 | 23.249 | 48.36 | 1 | 18749 | 427/1560 |
| r4c04505a5fe3 | 0.874 | 1.597 | 34.600 | - | - | - | - |

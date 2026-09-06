# Task 10 measurement: ttft-poll

Generated 2026-09-06T17:06:44+00:00.
Chain source: `bench/12/release/runs/poll/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788713821' --until '@1788714403'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r6e97f8bfa2b7 |  | - | - | - | - | - | - | - | 0.442 | 1.12 | driven |
| r00b7b6f28d97 | 16:58:01.477 | speech_end | 35 | 0.393 | 0.000 | 3.139 | 4.623 | 5.534 | 9.725 | 10.52 | driven |
| rc578ab9994e8 | 16:58:41.399 | first_delta | - | - | - | - | 2.372 | 3.573 | 12.884 | 8.16 | driven |
| r3fd6eeb66768 | 16:59:05.375 | speech_end | 54 | 0.396 | 0.000 | 1.837 | 3.636 | 4.652 | 19.644 | 18.76 | driven |
| r94c6ef32f4e7 | 16:59:58.445 | speech_end | 64 | 0.390 | 0.000 | 29.051 | 29.503 | 32.325 | 194.364 | 22.80 | driven |
| r77aee6f22fe3 | 17:03:56.216 | speech_end | 47 | 0.365 | 0.000 | 2.001 | 3.957 | 5.303 | 7.063 | 8.08 | driven |
| rd4adb332a9fe | 17:04:19.015 | speech_end | 27 | 0.397 | 0.000 | 2.673 | 3.763 | 4.670 | 8.396 | 8.52 | driven |
| r75d1244c0999 | 17:04:52.888 | first_delta | - | - | - | - | 2.180 | 6.616 | 10.569 | 8.24 | driven |
| rbe2dcb8e4711 | 17:05:18.590 | speech_end | 85 | 0.373 | 0.000 | 1.169 | 2.442 | 3.345 | 32.664 | 27.84 | driven |
| r278183ae68ba | 17:06:07.862 | speech_end | 67 | 0.365 | 0.000 | 2.881 | 3.395 | 4.255 | 12.583 | 11.24 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 3.636 | 29.503 | 2.180 | 29.503 | 2.07 |
| eos -> first audio sent | 9 | 4.670 | 32.325 | 3.345 | 32.325 | 5.03 |
| eos -> final | 7 | 0.390 | 0.397 | 0.365 | 0.397 | - |
| send -> first delta (TTFT) | 7 | 2.673 | 29.051 | 1.169 | 29.051 | - |
| first audio -> last audio | 10 | 12.583 | 194.364 | 0.442 | 194.364 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r00b7b6f28d97 | 16:58:18.909 | 13.88 | 98 | 1 | 9146 | 526 | 16 | 1180 | 0 | yes |
| r014853973648 | 16:58:56.479 | 25.85 | 195 | 1 | 20375 | 644 | 20 | 4881 | 128 | no |
| rc578ab9994e8 | 16:59:04.668 | 23.25 | 88 | 2 | 3514 | 408 | 81 | 74 | 0 | yes |
| r3fd6eeb66768 | 16:59:33.150 | 25.52 | 310 | 0 | 18826 | 938 | 38 | 2008 | 128 | yes |
| r6e97f8bfa2b7 | 16:59:46.782 | 4.39 | 1 | 0 | 397 | 56 | 1 | 417 | 0 | yes |
| rd9339f18c47b | 17:00:14.748 | 30.20 | 208 | 4 | 26540 | 766 | 24 | 3717 | 0 | no |
| r94c6ef32f4e7 | 17:03:48.060 | 200.16 | 398 | 6 | 193077 | 1140 | 36 | 159346 | 0 | yes |
| r77aee6f22fe3 | 17:04:10.459 | 11.85 | 142 | 1 | 6595 | 404 | 13 | 1016 | 0 | yes |
| rd4adb332a9fe | 17:04:33.693 | 11.58 | 108 | 1 | 7945 | 426 | 13 | 1174 | 256 | yes |
| r594738d185dd | 17:05:06.911 | 21.60 | 129 | 2 | 18285 | 544 | 17 | 5566 | 0 | no |
| r75d1244c0999 | 17:05:15.165 | 22.26 | 138 | 3 | 3557 | 412 | 82 | 76 | 0 | yes |
| rbe2dcb8e4711 | 17:06:00.027 | 39.87 | 500 | 5 | 31130 | 1393 | 167 | 3678 | 0 | yes |
| r278183ae68ba | 17:06:27.356 | 16.21 | 165 | 3 | 11998 | 562 | 17 | 3677 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 22, p50 2, p95 6, max 6
- **behind_ms** over the 10 joined turns: total 286185, p50 9146, p95 193077, max 193077
- **wall_s** over the 10 joined turns: total 368.97, p50 22.26, p95 200.16, max 200.16
- **chunks** over the 10 joined turns: total 6265, p50 526, p95 1393, max 1393
- **slow** over the 10 joined turns: total 464, p50 36, p95 167, max 167

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r6e97f8bfa2b7 | - | - | 0.442 | 4.39 | 0 | 397 | 1/56 |
| r00b7b6f28d97 | 4.623 | 5.534 | 9.725 | 13.88 | 1 | 9146 | 16/526 |
| rc578ab9994e8 | 2.372 | 3.573 | 12.884 | 23.25 | 2 | 3514 | 81/408 |
| r3fd6eeb66768 | 3.636 | 4.652 | 19.644 | 25.52 | 0 | 18826 | 38/938 |
| r94c6ef32f4e7 | 29.503 | 32.325 | 194.364 | 200.16 | 6 | 193077 | 36/1140 |
| r77aee6f22fe3 | 3.957 | 5.303 | 7.063 | 11.85 | 1 | 6595 | 13/404 |
| rd4adb332a9fe | 3.763 | 4.670 | 8.396 | 11.58 | 1 | 7945 | 13/426 |
| r75d1244c0999 | 2.180 | 6.616 | 10.569 | 22.26 | 3 | 3557 | 82/412 |
| rbe2dcb8e4711 | 2.442 | 3.345 | 32.664 | 39.87 | 5 | 31130 | 167/1393 |
| r278183ae68ba | 3.395 | 4.255 | 12.583 | 16.21 | 3 | 11998 | 17/562 |

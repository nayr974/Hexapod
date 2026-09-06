# Task 10 measurement: addendum-continuous

Generated 2026-09-06T11:14:23+00:00.
Chain source: `bench/10/runs/addendum/continuous/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788692795' --until '@1788693343'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rf9e238246581 | 11:07:35.010 | speech_end | 35 | 0.393 | 0.000 | 0.254 | 1.459 | 4.398 | 13.074 | 13.92 | driven |
| r9f4b550e3408 | 11:08:06.139 | speech_end | 73 | 0.365 | 0.000 | 0.247 | 2.027 | 5.715 | 54.646 | 48.68 | driven |
| r306e5bcafa4f | 11:09:17.630 | speech_end | 54 | 0.393 | 0.000 | 0.246 | 2.242 | 5.924 | 63.101 | 57.28 | driven |
| r96cd00a5131e | 11:10:37.635 | speech_end | 38 | 0.393 | 0.000 | 0.252 | 2.549 | 3.335 | 2.521 | 3.96 | driven |
| ra52cecc14690 | 11:10:55.819 | speech_end | 64 | 0.393 | 0.000 | 0.263 | 1.960 | 5.648 | 13.125 | 15.56 | driven |
| r8e7007fa8761 | 11:11:25.669 | speech_end | 47 | 0.368 | 0.000 | 0.252 | 2.231 | 5.240 | 8.528 | 11.44 | driven |
| rabda326720a8 | 11:11:49.989 | speech_end | 26 | 0.366 | 0.000 | 0.259 | 2.333 | 6.023 | 13.812 | 15.44 | driven |
| rf2e619b52316 | 11:12:27.806 | first_delta | - | - | - | - | 1.227 | 15.353 | 25.237 | 25.12 | driven |
| r08625e14e923 | 11:12:59.905 | speech_end | 84 | 0.406 | 0.000 | 0.529 | 5.187 | 12.190 | 15.998 | 20.84 | driven |
| r9d5f626c4b3e | 11:13:41.394 | speech_end | 67 | 0.397 | 0.000 | 0.261 | 1.769 | 5.474 | 14.471 | 15.64 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.231 | 5.187 | 1.227 | 5.187 | 2.07 |
| eos -> first audio sent | 10 | 5.715 | 15.353 | 3.335 | 15.353 | 5.03 |
| eos -> final | 9 | 0.393 | 0.406 | 0.365 | 0.406 | - |
| send -> first delta (TTFT) | 9 | 0.254 | 0.529 | 0.246 | 0.529 | - |
| first audio -> last audio | 10 | 14.471 | 63.101 | 2.521 | 63.101 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| rf9e238246581 | 11:08:50.208 | 73.93 | 193 | 0 | 7419 | 696 | 170 | 69 | 0 | yes |
| r9f4b550e3408 | 11:09:38.908 | 92.15 | 1022 | 1 | 31171 | 2434 | 714 | 70 | 0 | yes |
| r306e5bcafa4f | 11:10:36.186 | 77.90 | 967 | 1 | 41674 | 2864 | 592 | 2277 | 0 | yes |
| r96cd00a5131e | 11:10:44.954 | 6.05 | 58 | 1 | 2352 | 198 | 5 | 535 | 0 | yes |
| ra52cecc14690 | 11:11:17.977 | 21.49 | 226 | 0 | 12450 | 778 | 32 | 1156 | 128 | yes |
| r8e7007fa8761 | 11:11:42.368 | 16.07 | 188 | 1 | 7897 | 572 | 17 | 570 | 0 | yes |
| rabda326720a8 | 11:12:13.081 | 21.84 | 276 | 0 | 13104 | 772 | 30 | 1178 | 256 | yes |
| r14abb0134972 | 11:12:48.345 | 27.60 | 154 | 3 | 21929 | 610 | 20 | 3664 | 0 | no |
| rf2e619b52316 | 11:13:13.496 | 45.68 | 234 | 0 | 15103 | 1256 | 346 | 72 | 0 | yes |
| r08625e14e923 | 11:13:34.360 | 32.42 | 337 | 1 | 13623 | 1042 | 198 | 586 | 0 | yes |
| r9d5f626c4b3e | 11:14:05.080 | 22.50 | 281 | 2 | 13964 | 782 | 43 | 1981 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 7, p50 1, p95 2, max 2
- **behind_ms** over the 10 joined turns: total 158757, p50 13623, p95 41674, max 41674
- **wall_s** over the 10 joined turns: total 410.03, p50 32.42, p95 92.15, max 92.15
- **chunks** over the 10 joined turns: total 11394, p50 782, p95 2864, max 2864
- **slow** over the 10 joined turns: total 2147, p50 170, p95 714, max 714

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rf9e238246581 | 1.459 | 4.398 | 13.074 | 73.93 | 0 | 7419 | 170/696 |
| r9f4b550e3408 | 2.027 | 5.715 | 54.646 | 92.15 | 1 | 31171 | 714/2434 |
| r306e5bcafa4f | 2.242 | 5.924 | 63.101 | 77.90 | 1 | 41674 | 592/2864 |
| r96cd00a5131e | 2.549 | 3.335 | 2.521 | 6.05 | 1 | 2352 | 5/198 |
| ra52cecc14690 | 1.960 | 5.648 | 13.125 | 21.49 | 0 | 12450 | 32/778 |
| r8e7007fa8761 | 2.231 | 5.240 | 8.528 | 16.07 | 1 | 7897 | 17/572 |
| rabda326720a8 | 2.333 | 6.023 | 13.812 | 21.84 | 0 | 13104 | 30/772 |
| rf2e619b52316 | 1.227 | 15.353 | 25.237 | 45.68 | 0 | 15103 | 346/1256 |
| r08625e14e923 | 5.187 | 12.190 | 15.998 | 32.42 | 1 | 13623 | 198/1042 |
| r9d5f626c4b3e | 1.769 | 5.474 | 14.471 | 22.50 | 2 | 13964 | 43/782 |

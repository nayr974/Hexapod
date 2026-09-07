# Task 10 measurement: f6-abort

Generated 2026-09-07T02:44:20+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partF6/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788748711' --until '@1788749152'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r2a4a8f575c20 |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| reeab87404bd2 |  | - | - | - | - | - | - | - | 1.563 | 1.28 | driven |
| r8ca57ee6d17e |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| re76effab96b1 |  | - | - | - | - | - | - | - | 1.766 | 1.28 | driven |
| r23563ae796a9 | 02:39:31.386 | speech_end | 35 | 0.419 | 0.000 | 3.847 | - | - | - | 0.00 | driven |
| rdebe0b040eae | 02:40:10.369 | first_delta | - | - | - | - | 1.451 | 9.125 | 7.497 | 8.28 | driven |
| r0abf8c0de232 | 02:40:53.238 | speech_end | 64 | 0.488 | 0.001 | 9.870 | 11.652 | 24.684 | 13.339 | 5.28 | driven |
| r5710442388b7 | 02:41:35.245 | speech_end | 47 | 0.478 | 0.000 | 8.180 | 9.699 | 11.665 | 13.522 | 4.56 | driven |
| rc90f8a41b6f4 | 02:42:52.376 | first_delta | - | - | - | - | 3.081 | 4.939 | 26.396 | 14.64 | driven |
| reb348eb3caf8 | 02:43:51.727 | first_delta | - | - | - | - | 1.713 | 2.635 | 24.112 | 11.52 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 5 | 3.081 | 11.652 | 1.451 | 11.652 | 2.07 |
| eos -> first audio sent | 5 | 9.125 | 24.684 | 2.635 | 24.684 | 5.03 |
| eos -> final | 3 | 0.478 | 0.488 | 0.419 | 0.488 | - |
| send -> first delta (TTFT) | 3 | 8.180 | 9.870 | 3.847 | 9.870 | - |
| first audio -> last audio | 7 | 13.339 | 26.396 | 1.563 | 26.396 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| rf83e19ba5125 | 02:39:02.108 | 23.67 | 217 | 4 | 16674 | 694 | 28 | 3333 | 0 | no |
| r41fea10e98fa | 02:40:23.706 | 25.67 | 205 | 3 | 19288 | 618 | 20 | 4182 | 0 | no |
| rdebe0b040eae | 02:40:32.218 | 21.83 | 104 | 4 | 3569 | 414 | 82 | 75 | 0 | yes |
| r87a25784e4aa | 02:41:34.010 | 44.65 | 323 | 1 | 30675 | 764 | 25 | 8666 | 0 | no |
| r0abf8c0de232 | 02:41:44.012 | 40.39 | 362 | 0 | 0 | 0 | 0 | 0 | 0 | yes |
| r47eeab9ad5d1 | 02:42:02.199 | 33.93 | 220 | 3 | 16692 | 620 | 58 | 8485 | 0 | no |
| r5710442388b7 | 02:42:02.204 | 18.28 | 284 | 3 | 0 | 0 | 0 | 0 | 0 | yes |
| ree23f33216d2 | 02:42:36.656 | 27.94 | 286 | 1 | 12928 | 308 | 10 | 3702 | 0 | no |
| r47cd43051923 | 02:43:20.792 | 41.95 | 296 | 5 | 37851 | 860 | 27 | 11387 | 0 | no |
| rc90f8a41b6f4 | 02:43:27.204 | 34.81 | 487 | 5 | 4357 | 471 | 100 | 70 | 0 | yes |

- **underrun_chunks** over the 4 joined turns: total 12, p50 3, p95 5, max 5
- **behind_ms** over the 4 joined turns: total 7926, p50 0, p95 4357, max 4357
- **wall_s** over the 4 joined turns: total 115.31, p50 21.83, p95 40.39, max 40.39
- **chunks** over the 4 joined turns: total 885, p50 0, p95 471, max 471
- **slow** over the 4 joined turns: total 182, p50 0, p95 100, max 100

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r2a4a8f575c20 | - | - | - | - | - | - | - |
| reeab87404bd2 | - | - | 1.563 | - | - | - | - |
| r8ca57ee6d17e | - | - | - | - | - | - | - |
| re76effab96b1 | - | - | 1.766 | - | - | - | - |
| r23563ae796a9 | - | - | - | - | - | - | - |
| rdebe0b040eae | 1.451 | 9.125 | 7.497 | 21.83 | 4 | 3569 | 82/414 |
| r0abf8c0de232 | 11.652 | 24.684 | 13.339 | 40.39 | 0 | 0 | 0/0 |
| r5710442388b7 | 9.699 | 11.665 | 13.522 | 18.28 | 3 | 0 | 0/0 |
| rc90f8a41b6f4 | 3.081 | 4.939 | 26.396 | 34.81 | 5 | 4357 | 100/471 |
| reb348eb3caf8 | 1.713 | 2.635 | 24.112 | - | - | - | - |

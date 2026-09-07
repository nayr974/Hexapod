# Task 10 measurement: partF-ten-turns

Generated 2026-09-07T00:42:42+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partF/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788741404' --until '@1788741864'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rb4eb2bc99f4d |  | - | - | - | - | - | - | - | 12.280 | 4.88 | driven |
| r5010d2cabc75 | 00:37:44.350 | speech_end | 35 | 0.393 | 0.000 | 1.765 | 2.469 | 3.422 | 1.716 | 1.80 | driven |
| r9f86d8125fc5 | 00:38:03.159 | speech_end | 73 | 0.394 | 0.000 | 1.676 | 2.174 | 3.172 | 16.883 | 12.12 | driven |
| r50e14fd536a9 | 00:38:34.489 | speech_end | 54 | 0.393 | 0.000 | 17.256 | 18.009 | 19.717 | 1.478 | 1.40 | driven |
| r6be43d0e75d9 | 00:39:06.653 | speech_end | 38 | 0.393 | 0.000 | 1.630 | 3.244 | 4.175 | 9.968 | 7.84 | driven |
| r0a40b143242d | 00:39:33.158 | speech_end | 64 | 0.393 | 0.000 | 1.638 | 3.027 | 3.624 | 4.772 | 5.36 | driven |
| r52635bad7f4e | 00:39:57.251 | speech_end | 47 | 0.393 | 0.000 | 12.887 | 15.656 | 18.250 | 8.690 | 6.24 | driven |
| rb0dca298c6b3 | 00:40:31.649 | speech_end | 26 | 0.477 | 0.001 | 6.093 | 7.605 | 11.330 | 16.359 | 12.36 | driven |
| r1173eb94f302 | 00:41:39.325 | speech_end | 84 | 0.417 | 0.000 | 4.506 | 5.964 | 10.593 | 18.534 | 13.32 | driven |
| rf406e79e09ee | 00:42:21.614 | speech_end | 67 | 0.396 | 0.000 | 1.603 | 3.718 | 4.631 | 14.798 | 12.16 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 3.718 | 18.009 | 2.174 | 18.009 | 2.07 |
| eos -> first audio sent | 9 | 4.631 | 19.717 | 3.172 | 19.717 | 5.03 |
| eos -> final | 9 | 0.393 | 0.477 | 0.393 | 0.477 | - |
| send -> first delta (TTFT) | 9 | 1.765 | 17.256 | 1.603 | 17.256 | - |
| first audio -> last audio | 10 | 12.280 | 18.534 | 1.478 | 18.534 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r5010d2cabc75 | 00:37:50.037 | 3.52 | 14 | 0 | 1645 | 90 | 2 | 1075 | 128 | yes |
| r9f86d8125fc5 | 00:38:25.430 | 20.18 | 200 | 3 | 16236 | 606 | 18 | 3734 | 0 | yes |
| r50e14fd536a9 | 00:38:56.469 | 4.32 | 14 | 2 | 1437 | 70 | 1 | 1457 | 0 | yes |
| r6be43d0e75d9 | 00:39:21.813 | 13.13 | 116 | 3 | 9544 | 392 | 12 | 1328 | 0 | yes |
| r0a40b143242d | 00:39:57.442 | 22.23 | 117 | 0 | 8565 | 236 | 7 | 3474 | 0 | yes |
| rda635f693c95 | 00:40:22.474 | 25.03 | 173 | 2 | 21398 | 602 | 19 | 4354 | 0 | no |
| r52635bad7f4e | 00:40:28.756 | 18.21 | 86 | 2 | 2214 | 312 | 51 | 68 | 0 | yes |
| rb0dca298c6b3 | 00:41:01.650 | 23.41 | 175 | 2 | 15592 | 618 | 19 | 3566 | 320 | yes |
| rb4eb2bc99f4d | 00:41:27.571 | 14.94 | 68 | 0 | 12024 | 244 | 7 | 3772 | 128 | yes |
| rf796d5c0335c | 00:42:00.145 | 32.78 | 262 | 3 | 30406 | 716 | 21 | 7841 | 0 | no |
| r1173eb94f302 | 00:42:13.585 | 29.32 | 204 | 4 | 7552 | 666 | 130 | 532 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 16, p50 2, p95 4, max 4
- **behind_ms** over the 9 joined turns: total 74809, p50 8565, p95 16236, max 16236
- **wall_s** over the 9 joined turns: total 149.26, p50 18.21, p95 29.32, max 29.32
- **chunks** over the 9 joined turns: total 3234, p50 312, p95 666, max 666
- **slow** over the 9 joined turns: total 247, p50 12, p95 130, max 130

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rb4eb2bc99f4d | - | - | 12.280 | 14.94 | 0 | 12024 | 7/244 |
| r5010d2cabc75 | 2.469 | 3.422 | 1.716 | 3.52 | 0 | 1645 | 2/90 |
| r9f86d8125fc5 | 2.174 | 3.172 | 16.883 | 20.18 | 3 | 16236 | 18/606 |
| r50e14fd536a9 | 18.009 | 19.717 | 1.478 | 4.32 | 2 | 1437 | 1/70 |
| r6be43d0e75d9 | 3.244 | 4.175 | 9.968 | 13.13 | 3 | 9544 | 12/392 |
| r0a40b143242d | 3.027 | 3.624 | 4.772 | 22.23 | 0 | 8565 | 7/236 |
| r52635bad7f4e | 15.656 | 18.250 | 8.690 | 18.21 | 2 | 2214 | 51/312 |
| rb0dca298c6b3 | 7.605 | 11.330 | 16.359 | 23.41 | 2 | 15592 | 19/618 |
| r1173eb94f302 | 5.964 | 10.593 | 18.534 | 29.32 | 4 | 7552 | 130/666 |
| rf406e79e09ee | 3.718 | 4.631 | 14.798 | - | - | - | - |

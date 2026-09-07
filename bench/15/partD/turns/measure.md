# Task 10 measurement: d3-link-ten-turns-quiet

Generated 2026-09-07T02:19:27+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788747081' --until '@1788747682'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r8eb13bc1f6e6 |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| r84e77e38578e |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| r791c622f4cf3 |  | - | - | - | - | - | - | - | - | 0.00 | driven |
| r28ecf844c528 | 02:12:21.353 | speech_end | 35 | 0.393 | 0.000 | 1.464 | 2.151 | 3.063 | 33.869 | 26.96 | driven |
| r9d5691a60848 | 02:13:38.634 | first_delta | - | - | - | - | 4.067 | 5.767 | 41.141 | 20.32 | driven |
| rcb46f54e6ed3 | 02:14:48.295 | speech_end | 54 | 0.479 | 0.000 | 13.937 | 16.097 | 18.869 | 31.721 | 20.20 | driven |
| r12ad4e45c743 | 02:16:25.149 | first_delta | - | - | - | - | 1.250 | 1.832 | 27.826 | 18.84 | driven |
| rb8aa542ee813 | 02:17:07.373 | speech_end | 26 | 0.480 | 0.000 | 9.101 | 9.706 | 14.756 | 29.780 | 17.12 | driven |
| r862c87a3d863 | 02:18:22.469 | speech_end | 84 | 0.414 | 0.000 | 11.180 | 13.589 | 22.308 | 18.454 | 13.36 | driven |
| r568cd42f0da4 | 02:19:18.139 | speech_end | 67 | 0.421 | 0.001 | 2.593 | 3.495 | - | - | 0.00 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 7 | 4.067 | 16.097 | 1.250 | 16.097 | 2.07 |
| eos -> first audio sent | 6 | 14.756 | 22.308 | 1.832 | 22.308 | 5.03 |
| eos -> final | 5 | 0.421 | 0.480 | 0.393 | 0.480 | - |
| send -> first delta (TTFT) | 5 | 9.101 | 13.937 | 1.464 | 13.937 | - |
| first audio -> last audio | 6 | 31.721 | 41.141 | 18.454 | 41.141 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r28ecf844c528 | 02:13:03.165 | 39.94 | 392 | 2 | 32530 | 1348 | 137 | 3856 | 320 | yes |
| r3eec46bf3495 | 02:14:42.516 | 91.74 | 590 | 0 | 76116 | 1762 | 55 | 13882 | 0 | no |
| r9d5691a60848 | 02:14:48.658 | 70.01 | 696 | 2 | 0 | 0 | 0 | 0 | 0 | yes |
| rf97592a0584c | 02:15:07.641 | 16.38 | 82 | 0 | 11379 | 304 | 9 | 3761 | 128 | no |
| rcb46f54e6ed3 | 02:15:53.852 | 51.13 | 691 | 3 | 34204 | 978 | 30 | 3724 | 0 | yes |
| r12ad4e45c743 | 02:17:07.094 | 41.93 | 531 | 0 | 28635 | 910 | 29 | 3726 | 0 | yes |
| r5dd4e35632b1 | 02:17:47.832 | 47.45 | 331 | 4 | 38750 | 1030 | 29 | 6978 | 128 | no |
| rb8aa542ee813 | 02:18:05.302 | 48.34 | 298 | 5 | 9622 | 856 | 221 | 65 | 0 | yes |
| r3064382dfe04 | 02:18:51.110 | 35.10 | 281 | 1 | 22588 | 752 | 23 | 3735 | 0 | no |
| r862c87a3d863 | 02:19:14.935 | 40.85 | 396 | 0 | 12564 | 636 | 26 | 5901 | 0 | yes |
| r760b39104245 | 02:19:25.559 | 15.56 | 30 | 1 | 9659 | 200 | 6 | 3729 | 0 | no |
| r568cd42f0da4 | 02:19:25.566 | 4.40 | 25 | 1 | 0 | 0 | 0 | 0 | 0 | yes |

- **underrun_chunks** over the 7 joined turns: total 13, p50 2, p95 5, max 5
- **behind_ms** over the 7 joined turns: total 117555, p50 12564, p95 34204, max 34204
- **wall_s** over the 7 joined turns: total 296.6, p50 41.93, p95 70.01, max 70.01
- **chunks** over the 7 joined turns: total 4728, p50 856, p95 1348, max 1348
- **slow** over the 7 joined turns: total 443, p50 29, p95 221, max 221

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r8eb13bc1f6e6 | - | - | - | - | - | - | - |
| r84e77e38578e | - | - | - | - | - | - | - |
| r791c622f4cf3 | - | - | - | - | - | - | - |
| r28ecf844c528 | 2.151 | 3.063 | 33.869 | 39.94 | 2 | 32530 | 137/1348 |
| r9d5691a60848 | 4.067 | 5.767 | 41.141 | 70.01 | 2 | 0 | 0/0 |
| rcb46f54e6ed3 | 16.097 | 18.869 | 31.721 | 51.13 | 3 | 34204 | 30/978 |
| r12ad4e45c743 | 1.250 | 1.832 | 27.826 | 41.93 | 0 | 28635 | 29/910 |
| rb8aa542ee813 | 9.706 | 14.756 | 29.780 | 48.34 | 5 | 9622 | 221/856 |
| r862c87a3d863 | 13.589 | 22.308 | 18.454 | 40.85 | 0 | 12564 | 26/636 |
| r568cd42f0da4 | 3.495 | - | - | 4.40 | 1 | 0 | 0/0 |

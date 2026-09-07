# Task 10 measurement: B1-remote

Generated 2026-09-07T12:41:22+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B1-remote/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788782340' --until '@1788784880'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rbee0472b324d | 12:00:03.758 | speech_end | 35 | 0.374 | 0.000 | 0.940 | 1.582 | 2.186 | 0.749 | 1.64 | driven |
| rb95891c9d2bb | 12:00:20.197 | speech_end | 73 | 0.371 | 0.000 | 0.331 | 1.048 | 1.724 | 4.160 | 5.68 | driven |
| r88744a1b342f | 12:00:37.418 | speech_end | 53 | 0.402 | 0.000 | 0.342 | 0.823 | 1.421 | 9.658 | 11.92 | driven |
| rbf234827aba0 | 12:00:59.502 | speech_end | 38 | 0.402 | 0.000 | 0.959 | 1.540 | 2.139 | 8.691 | 9.64 | driven |
| r530236b2db66 | 12:01:22.488 | speech_end | 64 | 0.401 | 0.000 | 0.344 | 1.200 | 1.794 | 8.141 | 10.68 | driven |
| r01d33217d417 | 12:01:43.538 | speech_end | 47 | 0.403 | 0.000 | 0.364 | 1.941 | 2.547 | 11.736 | 14.80 | driven |
| r28f1237f92fb | 12:02:08.338 | speech_end | 26 | 0.403 | 0.000 | 0.361 | 1.209 | 1.826 | 1.501 | 2.52 | driven |
| r9dba5b8e44eb | 12:02:28.409 | first_delta | - | - | - | - | 1.457 | 2.759 | 11.101 | 9.96 | driven |
| rcbfcd934ac42 | 12:02:51.053 | speech_end | 83 | 0.407 | 0.000 | 0.936 | 2.420 | 3.022 | 11.076 | 14.64 | driven |
| rd9532268f450 | 12:03:18.224 | speech_end | 67 | 0.401 | 0.001 | 0.534 | 1.387 | 1.994 | 1.493 | 2.52 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.457 | 2.420 | 0.823 | 2.420 | 2.07 |
| eos -> first audio sent | 10 | 2.139 | 3.022 | 1.421 | 3.022 | 5.03 |
| eos -> final | 9 | 0.402 | 0.407 | 0.371 | 0.407 | - |
| send -> first delta (TTFT) | 9 | 0.364 | 0.959 | 0.331 | 0.959 | - |
| first audio -> last audio | 10 | 8.691 | 11.736 | 0.749 | 11.736 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| rbee0472b324d | 12:00:07.602 | 2.54 | 14 | 1 | 665 | 86 | 2 | 515 | 0 | yes |
| rb95891c9d2bb | 12:00:27.633 | 6.74 | 56 | 1 | 3892 | 292 | 10 | 586 | 0 | yes |
| r88744a1b342f | 12:00:51.163 | 13.01 | 176 | 1 | 9119 | 619 | 27 | 1202 | 192 | yes |
| rbf234827aba0 | 12:01:12.605 | 11.75 | 139 | 1 | 8239 | 501 | 17 | 2229 | 0 | yes |
| r530236b2db66 | 12:01:35.068 | 11.84 | 165 | 1 | 7689 | 555 | 20 | 580 | 0 | yes |
| r01d33217d417 | 12:02:00.881 | 16.59 | 217 | 0 | 10993 | 769 | 37 | 591 | 256 | yes |
| r28f1237f92fb | 12:02:12.699 | 3.61 | 31 | 1 | 1417 | 130 | 4 | 538 | 0 | yes |
| r2f75af7ae0fa | 12:02:40.177 | 16.87 | 175 | 2 | 12693 | 589 | 25 | 5078 | 0 | no |
| r9dba5b8e44eb | 12:02:50.140 | 21.74 | 167 | 3 | 4750 | 513 | 109 | 68 | 0 | yes |
| rcbfcd934ac42 | 12:03:08.699 | 16.31 | 185 | 1 | 10460 | 762 | 51 | 580 | 0 | yes |
| rd9532268f450 | 12:03:22.777 | 3.62 | 31 | 1 | 1390 | 129 | 4 | 533 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 11, p50 1, p95 3, max 3
- **behind_ms** over the 10 joined turns: total 58614, p50 7689, p95 10993, max 10993
- **wall_s** over the 10 joined turns: total 107.75, p50 11.84, p95 21.74, max 21.74
- **chunks** over the 10 joined turns: total 4356, p50 513, p95 769, max 769
- **slow** over the 10 joined turns: total 281, p50 20, p95 109, max 109

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rbee0472b324d | 1.582 | 2.186 | 0.749 | 2.54 | 1 | 665 | 2/86 |
| rb95891c9d2bb | 1.048 | 1.724 | 4.160 | 6.74 | 1 | 3892 | 10/292 |
| r88744a1b342f | 0.823 | 1.421 | 9.658 | 13.01 | 1 | 9119 | 27/619 |
| rbf234827aba0 | 1.540 | 2.139 | 8.691 | 11.75 | 1 | 8239 | 17/501 |
| r530236b2db66 | 1.200 | 1.794 | 8.141 | 11.84 | 1 | 7689 | 20/555 |
| r01d33217d417 | 1.941 | 2.547 | 11.736 | 16.59 | 0 | 10993 | 37/769 |
| r28f1237f92fb | 1.209 | 1.826 | 1.501 | 3.61 | 1 | 1417 | 4/130 |
| r9dba5b8e44eb | 1.457 | 2.759 | 11.101 | 21.74 | 3 | 4750 | 109/513 |
| rcbfcd934ac42 | 2.420 | 3.022 | 11.076 | 16.31 | 1 | 10460 | 51/762 |
| rd9532268f450 | 1.387 | 1.994 | 1.493 | 3.62 | 1 | 1390 | 4/129 |

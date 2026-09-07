# Task 10 measurement: t21b6

Generated 2026-09-07T15:41:22+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/21/partB/turns/t21b6/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788795149' --until '@1788795681'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r8fc5ad1b399b |  | - | - | - | - | - | - | - | 1.741 | 2.60 | driven |
| r4c7bb4c25bbe | 15:33:32.860 | speech_end | 35 | 0.400 | 0.000 | 0.852 | 1.519 | 2.107 | 15.743 | 19.44 | driven |
| r713425735dcb | 15:34:16.675 | first_delta | - | - | - | - | 1.171 | 2.605 | 24.660 | 18.84 | driven |
| rded199ef38ab | 15:34:55.320 | speech_end | 54 | 0.403 | 0.000 | 0.977 | 2.285 | 2.875 | 23.975 | 30.64 | driven |
| rca8491f2c27b | 15:35:47.831 | speech_end | 64 | 0.374 | 0.000 | 2.375 | 3.845 | 4.467 | 30.325 | 39.08 | driven |
| r1ab97f59c82c | 15:36:34.003 | speech_end | 47 | 0.402 | 0.000 | 1.403 | 2.812 | 3.401 | 21.528 | 27.36 | driven |
| reee21b623195 | 15:37:09.442 | speech_end | 25 | 0.404 | 0.001 | 2.271 | 4.045 | 4.648 | 15.948 | 20.56 | driven |
| r41f794515a45 | 15:37:58.923 | first_delta | - | - | - | - | 1.098 | 2.362 | 34.443 | 24.76 | driven |
| r8ffbf081e171 | 15:38:40.218 | speech_end | 84 | 0.371 | 0.000 | 1.665 | 2.860 | 3.458 | 29.468 | 38.12 | driven |
| r9b8165058bff | 15:39:26.366 | speech_end | 67 | 0.404 | 0.001 | 1.555 | 3.042 | 3.658 | 18.497 | 24.20 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 2.812 | 4.045 | 1.098 | 4.045 | 2.07 |
| eos -> first audio sent | 9 | 3.401 | 4.648 | 2.107 | 4.648 | 5.03 |
| eos -> final | 7 | 0.402 | 0.404 | 0.371 | 0.404 | - |
| send -> first delta (TTFT) | 7 | 1.555 | 2.375 | 0.852 | 2.375 | - |
| first audio -> last audio | 10 | 23.975 | 34.443 | 1.741 | 34.443 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r4c7bb4c25bbe | 15:33:54.952 | 20.89 | 312 | 2 | 14942 | 1006 | 103 | 1608 | 0 | yes |
| r56ccbcf1a035 | 15:34:47.368 | 44.24 | 632 | 6 | 38719 | 1728 | 127 | 6257 | 0 | no |
| r713425735dcb | 15:35:06.268 | 49.64 | 341 | 1 | 11049 | 975 | 247 | 69 | 0 | yes |
| rded199ef38ab | 15:35:36.903 | 40.25 | 575 | 1 | 19238 | 1595 | 432 | 73 | 0 | yes |
| r8fc5ad1b399b | 15:35:39.530 | 5.99 | 24 | 1 | 0 | 134 | 0 | 1 | 0 | yes |
| r357756035977 | 15:35:51.579 | 14.35 | 171 | 0 | 7554 | 623 | 69 | 582 | 128 | no |
| rca8491f2c27b | 15:36:31.494 | 40.96 | 706 | 2 | 27935 | 2028 | 403 | 594 | 0 | yes |
| r1ab97f59c82c | 15:37:04.709 | 28.95 | 484 | 0 | 20037 | 1420 | 221 | 607 | 0 | yes |
| reee21b623195 | 15:37:34.724 | 22.65 | 331 | 1 | 14930 | 1064 | 144 | 593 | 0 | yes |
| r6b9bf9f58d69 | 15:38:28.675 | 46.93 | 813 | 2 | 40309 | 2195 | 218 | 4958 | 128 | no |
| r41f794515a45 | 15:38:53.571 | 54.70 | 405 | 1 | 15107 | 1285 | 342 | 72 | 0 | yes |
| r8ffbf081e171 | 15:39:31.719 | 49.51 | 717 | 1 | 24369 | 1981 | 551 | 75 | 0 | yes |
| r9b8165058bff | 15:39:55.908 | 27.62 | 432 | 1 | 15785 | 1257 | 292 | 602 | 128 | yes |

- **underrun_chunks** over the 10 joined turns: total 11, p50 1, p95 2, max 2
- **behind_ms** over the 10 joined turns: total 163392, p50 15785, p95 27935, max 27935
- **wall_s** over the 10 joined turns: total 341.16, p50 40.25, p95 54.7, max 54.7
- **chunks** over the 10 joined turns: total 12745, p50 1285, p95 2028, max 2028
- **slow** over the 10 joined turns: total 2735, p50 292, p95 551, max 551

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r8fc5ad1b399b | - | - | 1.741 | 5.99 | 1 | 0 | 0/134 |
| r4c7bb4c25bbe | 1.519 | 2.107 | 15.743 | 20.89 | 2 | 14942 | 103/1006 |
| r713425735dcb | 1.171 | 2.605 | 24.660 | 49.64 | 1 | 11049 | 247/975 |
| rded199ef38ab | 2.285 | 2.875 | 23.975 | 40.25 | 1 | 19238 | 432/1595 |
| rca8491f2c27b | 3.845 | 4.467 | 30.325 | 40.96 | 2 | 27935 | 403/2028 |
| r1ab97f59c82c | 2.812 | 3.401 | 21.528 | 28.95 | 0 | 20037 | 221/1420 |
| reee21b623195 | 4.045 | 4.648 | 15.948 | 22.65 | 1 | 14930 | 144/1064 |
| r41f794515a45 | 1.098 | 2.362 | 34.443 | 54.70 | 1 | 15107 | 342/1285 |
| r8ffbf081e171 | 2.860 | 3.458 | 29.468 | 49.51 | 1 | 24369 | 551/1981 |
| r9b8165058bff | 3.042 | 3.658 | 18.497 | 27.62 | 1 | 15785 | 292/1257 |

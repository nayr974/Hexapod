# Task 10 measurement: appraiser-yield-recheck

Generated 2026-09-07T00:21:42+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-yield-recheck/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788740247' --until '@1788740614'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r00fa45f28487 |  | - | - | - | - | - | - | - | 1.557 | 1.40 | driven |
| r4524425e507b |  | - | - | - | - | - | - | - | 1.771 | 1.72 | driven |
| r2b08f1bd907e | 00:18:27.974 | speech_end | 35 | 0.474 | 0.000 | 0.961 | 2.092 | 8.497 | 1.726 | 1.48 | driven |
| r9af67bdaad9e | 00:19:12.676 | speech_end | 53 | 0.393 | 0.000 | 1.735 | 2.430 | 3.625 | 1.114 | 1.40 | driven |
| r4f5d492947e6 | 00:19:28.520 | speech_end | 38 | 0.430 | 0.000 | 4.079 | 5.174 | 10.283 | 1.890 | 1.72 | driven |
| rb6e4e344281a | 00:19:53.026 | speech_end | 63 | 0.425 | 0.000 | 3.495 | 4.576 | 8.557 | 0.607 | 1.40 | driven |
| r81430bcceb4c | 00:20:13.356 | speech_end | 47 | 0.414 | 0.000 | 2.203 | 2.935 | 4.476 | 1.119 | 1.40 | driven |
| r6211e6ecf09f | 00:20:29.355 | speech_end | 26 | 0.410 | 0.000 | 2.095 | 2.826 | 6.484 | 1.064 | 1.40 | driven |
| re7ef69cc3b80 | 00:21:09.090 | speech_end | 84 | 0.423 | 0.001 | 1.882 | 3.145 | 6.896 | 2.465 | 2.92 | driven |
| r2510a99483ff | 00:21:31.721 | speech_end | 67 | 0.393 | 0.000 | 1.407 | 3.438 | 4.615 | 5.385 | 4.60 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 8 | 2.935 | 5.174 | 2.092 | 5.174 | 2.07 |
| eos -> first audio sent | 8 | 6.484 | 10.283 | 3.625 | 10.283 | 5.03 |
| eos -> final | 8 | 0.414 | 0.474 | 0.393 | 0.474 | - |
| send -> first delta (TTFT) | 8 | 1.882 | 4.079 | 0.961 | 4.079 | - |
| first audio -> last audio | 10 | 1.726 | 5.385 | 0.607 | 5.385 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r2b08f1bd907e | 00:18:39.011 | 9.60 | 14 | 0 | 1690 | 74 | 1 | 1710 | 128 | yes |
| r00fa45f28487 | 00:19:01.796 | 8.87 | 14 | 1 | 1516 | 70 | 1 | 1536 | 0 | yes |
| r38d582453b75 | 00:19:10.371 | 8.68 | 14 | 3 | 1022 | 70 | 1 | 1042 | 0 | no |
| r9af67bdaad9e | 00:19:18.307 | 3.50 | 14 | 2 | 1067 | 70 | 1 | 1087 | 0 | yes |
| r4f5d492947e6 | 00:19:41.220 | 8.19 | 14 | 1 | 1812 | 86 | 2 | 1324 | 0 | yes |
| rb6e4e344281a | 00:20:02.978 | 6.02 | 14 | 1 | 572 | 70 | 1 | 592 | 0 | yes |
| r81430bcceb4c | 00:20:19.684 | 3.70 | 14 | 2 | 1082 | 70 | 1 | 1102 | 0 | yes |
| r6211e6ecf09f | 00:20:37.668 | 5.80 | 14 | 3 | 1018 | 70 | 1 | 1038 | 0 | yes |
| r4524425e507b | 00:20:57.058 | 6.49 | 14 | 1 | 1699 | 86 | 2 | 1180 | 0 | yes |
| rdb7be59ca703 | 00:21:04.163 | 7.60 | 14 | 2 | 1151 | 70 | 1 | 1171 | 0 | no |
| re7ef69cc3b80 | 00:21:19.459 | 8.05 | 43 | 1 | 2343 | 146 | 4 | 1200 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 12, p50 1, p95 3, max 3
- **behind_ms** over the 9 joined turns: total 12799, p50 1516, p95 2343, max 2343
- **wall_s** over the 9 joined turns: total 60.22, p50 6.49, p95 9.6, max 9.6
- **chunks** over the 9 joined turns: total 742, p50 70, p95 146, max 146
- **slow** over the 9 joined turns: total 14, p50 1, p95 4, max 4

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r00fa45f28487 | - | - | 1.557 | 8.87 | 1 | 1516 | 1/70 |
| r4524425e507b | - | - | 1.771 | 6.49 | 1 | 1699 | 2/86 |
| r2b08f1bd907e | 2.092 | 8.497 | 1.726 | 9.60 | 0 | 1690 | 1/74 |
| r9af67bdaad9e | 2.430 | 3.625 | 1.114 | 3.50 | 2 | 1067 | 1/70 |
| r4f5d492947e6 | 5.174 | 10.283 | 1.890 | 8.19 | 1 | 1812 | 2/86 |
| rb6e4e344281a | 4.576 | 8.557 | 0.607 | 6.02 | 1 | 572 | 1/70 |
| r81430bcceb4c | 2.935 | 4.476 | 1.119 | 3.70 | 2 | 1082 | 1/70 |
| r6211e6ecf09f | 2.826 | 6.484 | 1.064 | 5.80 | 3 | 1018 | 1/70 |
| re7ef69cc3b80 | 3.145 | 6.896 | 2.465 | 8.05 | 1 | 2343 | 4/146 |
| r2510a99483ff | 3.438 | 4.615 | 5.385 | - | - | - | - |

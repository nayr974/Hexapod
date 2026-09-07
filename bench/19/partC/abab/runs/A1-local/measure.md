# Task 10 measurement: A1-local

Generated 2026-09-07T11:35:37+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A1-local/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788778396' --until '@1788780935'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r46c810b7b4fb | 10:54:19.306 | speech_end | 35 | 0.393 | 0.000 | 0.351 | 0.842 | 1.796 | 16.976 | 14.92 | driven |
| r7f3bd0676cee | 10:54:51.716 | speech_end | 73 | 0.394 | 0.000 | 0.349 | 1.474 | 2.392 | 4.365 | 5.12 | driven |
| r7a67e0859d48 | 10:55:09.927 | speech_end | 53 | 0.393 | 0.000 | 0.353 | 2.587 | 3.731 | 11.757 | 12.16 | driven |
| r21354443a7db | 10:55:36.332 | speech_end | 38 | 0.394 | 0.000 | 0.378 | 0.995 | 1.921 | 4.320 | 4.24 | driven |
| ra2da3f9904fc | 10:55:54.757 | speech_end | 64 | 0.364 | 0.000 | 20.504 | 21.064 | 24.785 | 10.329 | 12.12 | driven |
| rd88fb0ede5a6 | 10:56:41.167 | speech_end | 47 | 0.365 | 0.000 | 11.091 | 11.552 | 15.282 | 20.382 | 11.76 | driven |
| rbf8078421a3f | 10:57:27.247 | speech_end | 26 | 0.393 | 0.000 | 0.351 | 1.780 | 2.705 | 8.701 | 7.92 | driven |
| r12004c5dc54d | 10:58:15.111 | first_delta | - | - | - | - | 2.714 | 12.692 | 21.184 | 15.28 | driven |
| r286c55347f45 | 10:58:57.162 | speech_end | 84 | 0.393 | 0.000 | 0.403 | 2.042 | 2.959 | 23.847 | 21.32 | driven |
| re664f7c69df5 | 10:59:37.211 | speech_end | 67 | 0.397 | 0.000 | 0.373 | 2.304 | 3.231 | 20.107 | 18.48 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.304 | 21.064 | 0.842 | 21.064 | 2.07 |
| eos -> first audio sent | 10 | 3.231 | 24.785 | 1.796 | 24.785 | 5.03 |
| eos -> final | 9 | 0.393 | 0.397 | 0.364 | 0.397 | - |
| send -> first delta (TTFT) | 9 | 0.373 | 20.504 | 0.349 | 20.504 | - |
| first audio -> last audio | 10 | 16.976 | 23.847 | 4.320 | 23.847 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r46c810b7b4fb | 10:54:41.124 | 21.11 | 200 | 5 | 16266 | 746 | 25 | 3691 | 0 | yes |
| r7f3bd0676cee | 10:54:59.660 | 7.23 | 52 | 0 | 4120 | 256 | 8 | 1129 | 0 | yes |
| r7a67e0859d48 | 10:55:27.627 | 16.98 | 177 | 1 | 11155 | 608 | 18 | 1232 | 0 | yes |
| r21354443a7db | 10:55:43.628 | 6.56 | 51 | 1 | 4125 | 212 | 6 | 1514 | 192 | yes |
| ra2da3f9904fc | 10:56:32.968 | 17.38 | 203 | 3 | 9757 | 606 | 18 | 1333 | 0 | yes |
| rd88fb0ede5a6 | 10:57:18.536 | 25.95 | 189 | 3 | 19829 | 588 | 17 | 4968 | 256 | yes |
| rbf8078421a3f | 10:57:40.167 | 12.21 | 151 | 2 | 8309 | 396 | 12 | 1542 | 320 | yes |
| rd7735314613d | 10:58:45.469 | 42.09 | 287 | 4 | 36346 | 896 | 28 | 6976 | 0 | no |
| r12004c5dc54d | 10:59:00.764 | 45.67 | 279 | 1 | 8357 | 764 | 192 | 66 | 0 | yes |
| r286c55347f45 | 10:59:28.133 | 30.20 | 310 | 6 | 22116 | 1066 | 86 | 3699 | 0 | yes |
| re664f7c69df5 | 11:00:03.780 | 25.83 | 292 | 2 | 19350 | 924 | 33 | 2568 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 24, p50 2, p95 6, max 6
- **behind_ms** over the 10 joined turns: total 123384, p50 11155, p95 22116, max 22116
- **wall_s** over the 10 joined turns: total 209.12, p50 21.11, p95 45.67, max 45.67
- **chunks** over the 10 joined turns: total 6166, p50 608, p95 1066, max 1066
- **slow** over the 10 joined turns: total 415, p50 18, p95 192, max 192

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r46c810b7b4fb | 0.842 | 1.796 | 16.976 | 21.11 | 5 | 16266 | 25/746 |
| r7f3bd0676cee | 1.474 | 2.392 | 4.365 | 7.23 | 0 | 4120 | 8/256 |
| r7a67e0859d48 | 2.587 | 3.731 | 11.757 | 16.98 | 1 | 11155 | 18/608 |
| r21354443a7db | 0.995 | 1.921 | 4.320 | 6.56 | 1 | 4125 | 6/212 |
| ra2da3f9904fc | 21.064 | 24.785 | 10.329 | 17.38 | 3 | 9757 | 18/606 |
| rd88fb0ede5a6 | 11.552 | 15.282 | 20.382 | 25.95 | 3 | 19829 | 17/588 |
| rbf8078421a3f | 1.780 | 2.705 | 8.701 | 12.21 | 2 | 8309 | 12/396 |
| r12004c5dc54d | 2.714 | 12.692 | 21.184 | 45.67 | 1 | 8357 | 192/764 |
| r286c55347f45 | 2.042 | 2.959 | 23.847 | 30.20 | 6 | 22116 | 86/1066 |
| re664f7c69df5 | 2.304 | 3.231 | 20.107 | 25.83 | 2 | 19350 | 33/924 |

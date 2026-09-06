# Task 10 measurement: appraiser-yield

Generated 2026-09-06T23:33:36+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-yield/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788737121' --until '@1788737707'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| reb2fb10f44ac |  | - | - | - | - | - | - | - | 18.540 | 5.00 | driven |
| r26cb5113128c | 23:26:21.620 | speech_end | 35 | 0.394 | 0.000 | 0.669 | 2.693 | 6.398 | 7.395 | 5.08 | driven |
| r6dba60518e29 | 23:26:49.228 | speech_end | 73 | 0.394 | 0.000 | 1.850 | 4.321 | 8.044 | 28.295 | 12.60 | driven |
| raf0ba79c4d03 | 23:27:36.879 | speech_end | 54 | 0.411 | 0.000 | 0.838 | 3.108 | 6.546 | 47.275 | 24.24 | driven |
| r9b331f51848f | 23:28:41.523 | speech_end | 38 | 0.481 | 0.000 | 3.238 | 3.827 | 6.412 | 13.957 | 6.08 | driven |
| rad848537372e | 23:29:14.029 | speech_end | 64 | 0.412 | 0.001 | 2.207 | 3.167 | 6.883 | 15.377 | 6.64 | driven |
| r17a5204f924c | 23:29:47.480 | speech_end | 47 | 0.407 | 0.001 | 0.908 | 1.626 | 5.347 | 29.321 | 11.92 | driven |
| rd60d9b5b61f2 | 23:30:32.600 | speech_end | 26 | 0.394 | 0.000 | 2.250 | 3.077 | 4.118 | 27.067 | 12.04 | driven |
| r9be9d1d91c92 | 23:31:51.953 | speech_end | 84 | 0.417 | 0.000 | 5.072 | 5.958 | 10.964 | 47.234 | 10.60 | driven |
| rfa347bb30ef4 | 23:33:03.445 | speech_end | 67 | 0.393 | 0.000 | 2.474 | 4.003 | 4.925 | 25.785 | 11.72 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 3.167 | 5.958 | 1.626 | 5.958 | 2.07 |
| eos -> first audio sent | 9 | 6.412 | 10.964 | 4.118 | 10.964 | 5.03 |
| eos -> final | 9 | 0.407 | 0.481 | 0.393 | 0.481 | - |
| send -> first delta (TTFT) | 9 | 2.207 | 5.072 | 0.669 | 5.072 | - |
| first audio -> last audio | 10 | 27.067 | 47.275 | 7.395 | 47.275 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r18201769a073 | 23:25:55.879 | 26.29 | 113 | 8 | 22371 | 468 | 14 | 3714 | 0 | no |
| r26cb5113128c | 23:26:36.071 | 13.38 | 29 | 1 | 7141 | 254 | 7 | 1205 | 0 | yes |
| r6dba60518e29 | 23:27:26.372 | 34.89 | 184 | 10 | 27564 | 630 | 21 | 3714 | 0 | yes |
| raf0ba79c4d03 | 23:28:32.292 | 54.15 | 366 | 7 | 45919 | 1212 | 39 | 3714 | 0 | yes |
| r9b331f51848f | 23:29:02.690 | 17.44 | 76 | 4 | 13614 | 304 | 10 | 3708 | 0 | yes |
| rad848537372e | 23:29:37.121 | 20.45 | 71 | 3 | 14942 | 332 | 11 | 3726 | 0 | yes |
| r17a5204f924c | 23:30:22.817 | 34.01 | 170 | 5 | 28707 | 596 | 18 | 3713 | 0 | yes |
| rd60d9b5b61f2 | 23:31:04.416 | 29.16 | 159 | 4 | 26412 | 602 | 18 | 3698 | 0 | yes |
| reb2fb10f44ac | 23:31:40.002 | 23.59 | 87 | 1 | 18287 | 250 | 7 | 9715 | 0 | yes |
| r88fb92c50e51 | 23:32:40.543 | 75.74 | 288 | 5 | 58786 | 1006 | 29 | 9794 | 0 | no |
| r9be9d1d91c92 | 23:32:51.359 | 53.90 | 154 | 5 | 8638 | 530 | 40 | 1201 | 128 | yes |
| rfa347bb30ef4 | 23:33:35.007 | 28.68 | 184 | 2 | 25141 | 586 | 18 | 3699 | 128 | yes |

- **underrun_chunks** over the 10 joined turns: total 42, p50 4, p95 10, max 10
- **behind_ms** over the 10 joined turns: total 216365, p50 25141, p95 45919, max 45919
- **wall_s** over the 10 joined turns: total 309.65, p50 29.16, p95 54.15, max 54.15
- **chunks** over the 10 joined turns: total 5296, p50 586, p95 1212, max 1212
- **slow** over the 10 joined turns: total 189, p50 18, p95 40, max 40

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| reb2fb10f44ac | - | - | 18.540 | 23.59 | 1 | 18287 | 7/250 |
| r26cb5113128c | 2.693 | 6.398 | 7.395 | 13.38 | 1 | 7141 | 7/254 |
| r6dba60518e29 | 4.321 | 8.044 | 28.295 | 34.89 | 10 | 27564 | 21/630 |
| raf0ba79c4d03 | 3.108 | 6.546 | 47.275 | 54.15 | 7 | 45919 | 39/1212 |
| r9b331f51848f | 3.827 | 6.412 | 13.957 | 17.44 | 4 | 13614 | 10/304 |
| rad848537372e | 3.167 | 6.883 | 15.377 | 20.45 | 3 | 14942 | 11/332 |
| r17a5204f924c | 1.626 | 5.347 | 29.321 | 34.01 | 5 | 28707 | 18/596 |
| rd60d9b5b61f2 | 3.077 | 4.118 | 27.067 | 29.16 | 4 | 26412 | 18/602 |
| r9be9d1d91c92 | 5.958 | 10.964 | 47.234 | 53.90 | 5 | 8638 | 40/530 |
| rfa347bb30ef4 | 4.003 | 4.925 | 25.785 | 28.68 | 2 | 25141 | 18/586 |

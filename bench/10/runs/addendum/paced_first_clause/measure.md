# Task 10 measurement: addendum-paced-first-clause

Generated 2026-09-06T11:37:31+00:00.
Chain source: `bench/10/runs/addendum/paced_first_clause/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788694025' --until '@1788694729'"   # read-only
```

10 turn(s) with a run id; 9 spoken by the Pi's driven socket, 1 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rb7376b8cce32 |  | - | - | - | - | - | - | - | 18.047 | 7.32 | driven |
| r0e9d93d50174 | 11:28:05.930 | speech_end | 35 | 0.393 | 0.000 | 0.245 | 1.549 | 3.668 | 15.657 | 15.28 | driven |
| r7f5994dd4183 | 11:28:46.330 | first_delta | - | - | - | - | 3.988 | 7.788 | 15.270 | 10.24 | driven |
| r4aba2d85fd00 | 11:29:18.150 | speech_end | 54 | 0.393 | 0.000 | 0.246 | 2.638 | 3.536 | 21.037 | 19.60 | driven |
| r0371f4c71900 | 11:29:53.835 | speech_end | 38 | 0.366 | 0.000 | 0.247 | 0.929 | 3.722 | 16.538 | 16.24 | driven |
| rfc78c09d1ace | 11:30:26.339 | speech_end | 64 | 0.365 | 0.000 | 0.250 | 1.538 | 3.656 | 15.013 | 14.76 | driven |
| rc375be3c1321 | 11:30:56.189 | speech_end | 47 | 0.392 | 0.000 | 0.252 | 2.245 | 3.589 | 10.562 | 10.88 | driven |
| r6083c58d4cf4 | 11:31:20.750 | speech_end | 27 | 0.368 | 0.004 | - | - | - | - | 0.00 | drive |
| r5966ac4e3775 | 11:36:17.703 | first_delta | - | - | - | - | 2.447 | 3.682 | 12.187 | 12.16 | driven |
| r1d1491361518 | 11:36:46.794 | speech_end | 67 | 0.393 | 0.000 | 0.249 | 1.949 | 3.635 | 7.217 | 8.24 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 8 | 1.949 | 3.988 | 0.929 | 3.988 | 2.07 |
| eos -> first audio sent | 8 | 3.656 | 7.788 | 3.536 | 7.788 | 5.03 |
| eos -> final | 7 | 0.392 | 0.393 | 0.365 | 0.393 | - |
| send -> first delta (TTFT) | 6 | 0.249 | 0.252 | 0.245 | 0.252 | - |
| first audio -> last audio | 9 | 15.270 | 21.037 | 7.217 | 21.037 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r0e9d93d50174 | 11:28:28.360 | 21.77 | 290 | 2 | 14883 | 764 | 24 | 2389 | 0 | yes |
| r4d63ef044890 | 11:29:09.512 | 32.22 | 205 | 4 | 26394 | 812 | 27 | 5049 | 0 | no |
| r7f5994dd4183 | 11:29:19.753 | 32.49 | 147 | 0 | 4916 | 512 | 113 | 65 | 0 | yes |
| r4aba2d85fd00 | 11:29:45.096 | 25.58 | 307 | 3 | 19905 | 980 | 33 | 1668 | 0 | yes |
| r0371f4c71900 | 11:30:17.672 | 23.21 | 285 | 2 | 15811 | 812 | 43 | 3692 | 0 | yes |
| rfc78c09d1ace | 11:30:47.495 | 20.51 | 214 | 0 | 14170 | 738 | 25 | 1448 | 128 | yes |
| rc375be3c1321 | 11:31:12.518 | 15.15 | 192 | 1 | 9986 | 544 | 17 | 1176 | 128 | yes |
| rb7376b8cce32 | 11:35:56.674 | 21.39 | 86 | 3 | 17689 | 366 | 11 | 8106 | 0 | yes |
| r0656c5487ee3 | 11:36:24.256 | 45.20 | 399 | 0 | 16755 | 1380 | 384 | 69 | 256 | no |
| r5966ac4e3775 | 11:36:36.416 | 17.43 | 187 | 0 | 8740 | 608 | 16 | 1356 | 256 | yes |
| r1d1491361518 | 11:36:59.456 | 11.39 | 111 | 1 | 6746 | 412 | 13 | 1175 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 12, p50 1, p95 3, max 3
- **behind_ms** over the 9 joined turns: total 112846, p50 14170, p95 19905, max 19905
- **wall_s** over the 9 joined turns: total 188.92, p50 21.39, p95 32.49, max 32.49
- **chunks** over the 9 joined turns: total 5736, p50 608, p95 980, max 980
- **slow** over the 9 joined turns: total 295, p50 24, p95 113, max 113

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rb7376b8cce32 | - | - | 18.047 | 21.39 | 3 | 17689 | 11/366 |
| r0e9d93d50174 | 1.549 | 3.668 | 15.657 | 21.77 | 2 | 14883 | 24/764 |
| r7f5994dd4183 | 3.988 | 7.788 | 15.270 | 32.49 | 0 | 4916 | 113/512 |
| r4aba2d85fd00 | 2.638 | 3.536 | 21.037 | 25.58 | 3 | 19905 | 33/980 |
| r0371f4c71900 | 0.929 | 3.722 | 16.538 | 23.21 | 2 | 15811 | 43/812 |
| rfc78c09d1ace | 1.538 | 3.656 | 15.013 | 20.51 | 0 | 14170 | 25/738 |
| rc375be3c1321 | 2.245 | 3.589 | 10.562 | 15.15 | 1 | 9986 | 17/544 |
| r6083c58d4cf4 | - | - | - | - | - | - | - |
| r5966ac4e3775 | 2.447 | 3.682 | 12.187 | 17.43 | 0 | 8740 | 16/608 |
| r1d1491361518 | 1.949 | 3.635 | 7.217 | 11.39 | 1 | 6746 | 13/412 |

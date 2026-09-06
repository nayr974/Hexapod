# Task 10 measurement: partf-first-clause-hold

Generated 2026-09-06T13:25:48+00:00.
Chain source: `bench/11/partF/runs/first_clause_hold/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788700656' --until '@1788701118'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r1fbbe00d101a | 13:18:36.505 | speech_end | 35 | 0.366 | 0.000 | 1.201 | 2.360 | 4.049 | 3.656 | 5.00 | driven |
| r43b1cc52a53b | 13:18:58.037 | speech_end | 73 | 0.393 | 0.000 | 1.193 | 3.573 | 6.252 | 16.800 | 17.04 | driven |
| r6ebd8a565c12 | 13:19:32.566 | speech_end | 53 | 0.393 | 0.000 | 1.190 | 2.979 | 6.362 | 5.287 | 4.04 | driven |
| r1a3d65c9ecaf | 13:20:00.311 | first_delta | - | - | - | - | 1.509 | 2.297 | 1.463 | 2.32 | driven |
| rdc5da65d2879 | 13:20:16.356 | speech_end | 64 | 0.365 | 0.000 | 0.330 | 3.404 | 5.312 | 22.357 | 23.24 | driven |
| rba25ab2f6ae8 | 13:20:55.327 | speech_end | 47 | 0.393 | 0.000 | 1.166 | 2.446 | 6.172 | 16.836 | 18.12 | driven |
| rd0c8b30739e0 | 13:21:28.925 | speech_end | 26 | 0.392 | 0.000 | 1.132 | 2.820 | 6.309 | 28.219 | 26.84 | driven |
| r7003c34ea8fd | 13:22:13.685 | speech_end | 25 | 0.392 | 0.000 | 0.336 | 1.953 | 2.744 | 1.813 | 2.04 | driven |
| r245fb7a37433 | 13:22:30.739 | speech_end | 84 | 0.373 | 0.000 | 1.165 | 2.626 | 6.341 | 25.238 | 24.08 | driven |
| r9cb77591942f | 13:23:15.530 | speech_end | 67 | 0.397 | 0.000 | 1.219 | 3.100 | 6.359 | 118.159 | 107.84 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 2.820 | 3.573 | 1.509 | 3.573 | 2.07 |
| eos -> first audio sent | 10 | 6.252 | 6.362 | 2.297 | 6.362 | 5.03 |
| eos -> final | 9 | 0.392 | 0.397 | 0.365 | 0.397 | - |
| send -> first delta (TTFT) | 9 | 1.166 | 1.219 | 0.330 | 1.219 | - |
| first audio -> last audio | 10 | 16.836 | 118.159 | 1.463 | 118.159 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r1fbbe00d101a | 13:18:45.582 | 7.50 | 36 | 0 | 3360 | 250 | 9 | 566 | 128 | yes |
| r43b1cc52a53b | 13:19:24.427 | 24.21 | 289 | 1 | 16031 | 852 | 33 | 1791 | 0 | yes |
| r6ebd8a565c12 | 13:19:46.442 | 12.28 | 75 | 2 | 5100 | 202 | 5 | 1194 | 0 | yes |
| r276294825990 | 13:20:10.123 | 13.27 | 97 | 1 | 7198 | 346 | 10 | 2612 | 0 | no |
| r1a3d65c9ecaf | 13:20:12.429 | 12.11 | 22 | 1 | 0 | 116 | 0 | 0 | 256 | yes |
| rdc5da65d2879 | 13:20:47.946 | 30.25 | 293 | 4 | 21121 | 1162 | 76 | 1205 | 128 | yes |
| rba25ab2f6ae8 | 13:21:22.377 | 25.47 | 325 | 2 | 16044 | 906 | 71 | 1536 | 0 | yes |
| rd0c8b30739e0 | 13:22:09.097 | 38.64 | 540 | 3 | 26948 | 1342 | 166 | 3686 | 0 | yes |
| r7003c34ea8fd | 13:22:19.016 | 3.87 | 19 | 3 | 1735 | 102 | 2 | 1079 | 0 | yes |
| r245fb7a37433 | 13:23:07.337 | 35.05 | 506 | 1 | 23893 | 1204 | 144 | 3698 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 17, p50 2, p95 4, max 4
- **behind_ms** over the 9 joined turns: total 114232, p50 16031, p95 26948, max 26948
- **wall_s** over the 9 joined turns: total 189.38, p50 24.21, p95 38.64, max 38.64
- **chunks** over the 9 joined turns: total 6136, p50 852, p95 1342, max 1342
- **slow** over the 9 joined turns: total 506, p50 33, p95 166, max 166

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r1fbbe00d101a | 2.360 | 4.049 | 3.656 | 7.50 | 0 | 3360 | 9/250 |
| r43b1cc52a53b | 3.573 | 6.252 | 16.800 | 24.21 | 1 | 16031 | 33/852 |
| r6ebd8a565c12 | 2.979 | 6.362 | 5.287 | 12.28 | 2 | 5100 | 5/202 |
| r1a3d65c9ecaf | 1.509 | 2.297 | 1.463 | 12.11 | 1 | 0 | 0/116 |
| rdc5da65d2879 | 3.404 | 5.312 | 22.357 | 30.25 | 4 | 21121 | 76/1162 |
| rba25ab2f6ae8 | 2.446 | 6.172 | 16.836 | 25.47 | 2 | 16044 | 71/906 |
| rd0c8b30739e0 | 2.820 | 6.309 | 28.219 | 38.64 | 3 | 26948 | 166/1342 |
| r7003c34ea8fd | 1.953 | 2.744 | 1.813 | 3.87 | 3 | 1735 | 2/102 |
| r245fb7a37433 | 2.626 | 6.341 | 25.238 | 35.05 | 1 | 23893 | 144/1204 |
| r9cb77591942f | 3.100 | 6.359 | 118.159 | - | - | - | - |

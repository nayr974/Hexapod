# Task 10 measurement: ttft-event

Generated 2026-09-06T17:27:32+00:00.
Chain source: `bench/12/release/runs/event/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788715067' --until '@1788715650'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r0160dfef5504 |  | - | - | - | - | - | - | - | 41.330 | 18.16 | driven |
| r11d4d1abf93b | 17:18:47.700 | speech_end | 35 | 0.366 | 0.000 | 1.790 | 2.452 | 3.358 | 7.258 | 7.00 | driven |
| rf5c022e31725 | 17:19:29.349 | first_delta | - | - | - | - | 2.564 | 7.854 | 18.014 | 12.32 | driven |
| ra957d71d63fe | 17:20:06.481 | speech_end | 54 | 0.393 | 0.000 | 5.381 | 5.846 | 6.441 | 71.375 | 44.52 | driven |
| rb268b1cac4e1 | 17:21:35.286 | speech_end | 38 | 0.394 | 0.000 | 1.195 | 2.878 | 5.348 | 27.092 | 25.16 | driven |
| r8a00d12ee95a | 17:22:19.872 | speech_end | 64 | 0.392 | 0.000 | 1.074 | 1.770 | 2.675 | 9.140 | 8.76 | driven |
| r4d7ea955bb0a | 17:22:43.001 | speech_end | 47 | 0.394 | 0.000 | 1.999 | 2.794 | 3.704 | 10.940 | 10.36 | driven |
| rb28fcd4aeac3 | 17:23:07.961 | speech_end | 27 | 0.393 | 0.000 | 1.881 | 2.471 | 3.378 | 12.590 | 11.96 | driven |
| r3d81e5c6f863 | 17:24:34.096 | speech_end | 85 | 0.372 | 0.000 | 0.395 | 0.887 | 1.798 | 43.112 | 29.76 | driven |
| r969a5458a067 | 17:25:32.246 | speech_end | 67 | 0.394 | 0.000 | 1.204 | 2.692 | 3.599 | 100.892 | 73.40 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 2.564 | 5.846 | 0.887 | 5.846 | 2.07 |
| eos -> first audio sent | 9 | 3.599 | 7.854 | 1.798 | 7.854 | 5.03 |
| eos -> final | 8 | 0.393 | 0.394 | 0.366 | 0.394 | - |
| send -> first delta (TTFT) | 8 | 1.204 | 5.381 | 0.395 | 5.381 | - |
| first audio -> last audio | 10 | 27.092 | 100.892 | 7.258 | 100.892 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r11d4d1abf93b | 17:18:59.921 | 10.04 | 86 | 1 | 6869 | 350 | 11 | 2170 | 0 | yes |
| r2a276145d7c7 | 17:20:04.048 | 52.86 | 404 | 3 | 46753 | 1452 | 45 | 7145 | 128 | no |
| rf5c022e31725 | 17:20:16.400 | 47.02 | 214 | 1 | 6356 | 616 | 146 | 65 | 0 | yes |
| ra957d71d63fe | 17:21:30.958 | 78.67 | 791 | 6 | 65105 | 2226 | 286 | 12645 | 0 | yes |
| rb268b1cac4e1 | 17:22:12.753 | 35.85 | 479 | 1 | 25755 | 1258 | 140 | 3691 | 0 | yes |
| r8a00d12ee95a | 17:22:33.486 | 12.11 | 110 | 1 | 8652 | 438 | 14 | 1682 | 0 | yes |
| r4d7ea955bb0a | 17:22:59.789 | 14.37 | 166 | 1 | 10372 | 518 | 16 | 2485 | 256 | yes |
| rb28fcd4aeac3 | 17:23:26.735 | 16.47 | 170 | 1 | 11958 | 598 | 18 | 3402 | 0 | yes |
| r0160dfef5504 | 17:24:22.221 | 43.21 | 278 | 1 | 40354 | 908 | 28 | 8954 | 0 | yes |
| r6a6d8e68b6da | 17:24:37.900 | 20.99 | 227 | 1 | 9254 | 662 | 31 | 571 | 0 | no |
| r3d81e5c6f863 | 17:25:24.941 | 50.05 | 507 | 6 | 39357 | 1488 | 208 | 15360 | 0 | yes |
| r969a5458a067 | 17:27:26.156 | 112.28 | 1399 | 8 | 95771 | 3670 | 515 | 3710 | 128 | yes |

- **underrun_chunks** over the 10 joined turns: total 27, p50 1, p95 8, max 8
- **behind_ms** over the 10 joined turns: total 310549, p50 25755, p95 95771, max 95771
- **wall_s** over the 10 joined turns: total 420.07, p50 43.21, p95 112.28, max 112.28
- **chunks** over the 10 joined turns: total 12070, p50 908, p95 3670, max 3670
- **slow** over the 10 joined turns: total 1382, p50 140, p95 515, max 515

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r0160dfef5504 | - | - | 41.330 | 43.21 | 1 | 40354 | 28/908 |
| r11d4d1abf93b | 2.452 | 3.358 | 7.258 | 10.04 | 1 | 6869 | 11/350 |
| rf5c022e31725 | 2.564 | 7.854 | 18.014 | 47.02 | 1 | 6356 | 146/616 |
| ra957d71d63fe | 5.846 | 6.441 | 71.375 | 78.67 | 6 | 65105 | 286/2226 |
| rb268b1cac4e1 | 2.878 | 5.348 | 27.092 | 35.85 | 1 | 25755 | 140/1258 |
| r8a00d12ee95a | 1.770 | 2.675 | 9.140 | 12.11 | 1 | 8652 | 14/438 |
| r4d7ea955bb0a | 2.794 | 3.704 | 10.940 | 14.37 | 1 | 10372 | 16/518 |
| rb28fcd4aeac3 | 2.471 | 3.378 | 12.590 | 16.47 | 1 | 11958 | 18/598 |
| r3d81e5c6f863 | 0.887 | 1.798 | 43.112 | 50.05 | 6 | 39357 | 208/1488 |
| r969a5458a067 | 2.692 | 3.599 | 100.892 | 112.28 | 8 | 95771 | 515/3670 |

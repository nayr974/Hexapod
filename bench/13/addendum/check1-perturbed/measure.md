# Task 10 measurement: check1-as-it-will-run

Generated 2026-09-06T20:36:06+00:00.
Chain source: `bench/13/addendum/check1/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788726505' --until '@1788727048'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r919ea56f657b | 20:29:25.612 | speech_end | 35 | 0.393 | 0.000 | 2.568 | 3.263 | 4.161 | 5.625 | 5.52 | driven |
| r06c6009e8b65 | 20:30:02.576 | first_delta | - | - | - | - | 1.969 | 5.343 | 37.530 | 23.00 | driven |
| rcda049a3e1b3 | 20:30:39.274 | speech_end | 54 | 0.394 | 0.000 | 3.207 | 5.540 | 6.798 | 16.436 | 15.40 | driven |
| rc2a2cc742431 | 20:31:22.865 | first_delta | - | - | - | - | - | - | - | 0.00 | driven |
| rb1f6d925eaaf | 20:31:35.143 | speech_end | 63 | 0.388 | 0.000 | 1.120 | 4.135 | - | - | 0.00 | driven |
| r22c6633d75bf | 20:32:38.995 | speech_end | 47 | 0.405 | 0.000 | 2.721 | 3.998 | - | - | 0.00 | driven |
| re7838b8c2719 | 20:33:13.873 | speech_end | 26 | 0.394 | 0.000 | 1.247 | 4.459 | - | - | 0.00 | driven |
| r1fa16e4cf27d | 20:34:11.710 | first_delta | - | - | - | - | 1.138 | 12.859 | 17.215 | 15.84 | driven |
| r029f7513c49f | 20:34:48.488 | speech_end | 84 | 0.372 | 0.000 | 1.447 | 3.327 | 4.466 | 18.344 | 16.80 | driven |
| re304606f5a53 | 20:35:24.479 | speech_end | 67 | 0.397 | 0.000 | 2.156 | 4.277 | 5.635 | 20.345 | 19.52 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 3.998 | 5.540 | 1.138 | 5.540 | 2.07 |
| eos -> first audio sent | 6 | 5.635 | 12.859 | 4.161 | 12.859 | 5.03 |
| eos -> final | 7 | 0.394 | 0.405 | 0.372 | 0.405 | - |
| send -> first delta (TTFT) | 7 | 2.156 | 3.207 | 1.120 | 3.207 | - |
| first audio -> last audio | 6 | 18.344 | 37.530 | 5.625 | 37.530 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r919ea56f657b | 20:29:36.663 | 8.10 | 63 | 2 | 5337 | 276 | 8 | 1760 | 0 | yes |
| r998a25248f78 | 20:30:29.458 | 40.37 | 339 | 4 | 35895 | 908 | 28 | 7574 | 128 | no |
| r06c6009e8b65 | 20:30:52.498 | 49.93 | 329 | 0 | 13652 | 1150 | 313 | 73 | 0 | yes |
| rcda049a3e1b3 | 20:31:07.924 | 25.06 | 160 | 1 | 8754 | 771 | 176 | 496 | 0 | yes |
| rc2a2cc742431 | 20:32:27.876 | 65.03 | 0 | 2 | 0 | 0 | 0 | 0 | 48064 | yes |
| rb1f6d925eaaf | 20:32:32.898 | 56.26 | 689 | 2 | 0 | 0 | 0 | 0 | 48192 | yes |
| r22c6633d75bf | 20:33:08.411 | 26.30 | 145 | 0 | 0 | 0 | 0 | 0 | 48192 | yes |
| re7838b8c2719 | 20:33:48.750 | 33.24 | 326 | 0 | 0 | 0 | 0 | 0 | 48128 | yes |
| r28b89083085c | 20:34:16.718 | 181.79 | 95 | 1 | 136181 | 8400 | 1946 | 2767 | 0 | no |
| r448f320a060d | 20:34:36.812 | 37.36 | 109 | 6 | 18569 | 390 | 13 | 9045 | 0 | no |
| r1fa16e4cf27d | 20:34:52.749 | 41.05 | 250 | 0 | 8756 | 792 | 201 | 70 | 224 | yes |
| r029f7513c49f | 20:35:14.703 | 24.40 | 306 | 1 | 17643 | 840 | 32 | 3522 | 0 | yes |
| re304606f5a53 | 20:35:54.572 | 27.55 | 327 | 1 | 19543 | 976 | 70 | 1669 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 9, p50 1, p95 2, max 2
- **behind_ms** over the 10 joined turns: total 73685, p50 8754, p95 19543, max 19543
- **wall_s** over the 10 joined turns: total 356.92, p50 33.24, p95 65.03, max 65.03
- **chunks** over the 10 joined turns: total 4805, p50 771, p95 1150, max 1150
- **slow** over the 10 joined turns: total 800, p50 32, p95 313, max 313

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r919ea56f657b | 3.263 | 4.161 | 5.625 | 8.10 | 2 | 5337 | 8/276 |
| r06c6009e8b65 | 1.969 | 5.343 | 37.530 | 49.93 | 0 | 13652 | 313/1150 |
| rcda049a3e1b3 | 5.540 | 6.798 | 16.436 | 25.06 | 1 | 8754 | 176/771 |
| rc2a2cc742431 | - | - | - | 65.03 | 2 | 0 | 0/0 |
| rb1f6d925eaaf | 4.135 | - | - | 56.26 | 2 | 0 | 0/0 |
| r22c6633d75bf | 3.998 | - | - | 26.30 | 0 | 0 | 0/0 |
| re7838b8c2719 | 4.459 | - | - | 33.24 | 0 | 0 | 0/0 |
| r1fa16e4cf27d | 1.138 | 12.859 | 17.215 | 41.05 | 0 | 8756 | 201/792 |
| r029f7513c49f | 3.327 | 4.466 | 18.344 | 24.40 | 1 | 17643 | 32/840 |
| re304606f5a53 | 4.277 | 5.635 | 20.345 | 27.55 | 1 | 19543 | 70/976 |

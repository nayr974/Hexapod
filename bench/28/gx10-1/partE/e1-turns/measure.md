# Task 10 measurement: task28-e1

Generated 2026-09-11T02:52:53+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/15/partD/turns/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1789094796' --until '@1789095262'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r781075b2fe28 | 02:47:36.345 | speech_end | 35 | 0.369 | 0.000 | 0.784 | 1.363 | 1.948 | 14.469 | 19.12 | driven |
| r67d8d01054c5 | 02:48:06.515 | speech_end | 73 | 0.396 | 0.000 | 0.751 | 1.353 | 1.962 | 17.846 | 23.28 | driven |
| r56af66cc0bee | 02:48:37.844 | speech_end | 53 | 0.394 | 0.000 | 0.789 | 1.358 | 1.970 | 13.669 | 17.92 | driven |
| rb1e78ec78956 | 02:49:03.404 | speech_end | 23 | 0.395 | 0.000 | 0.450 | 1.292 | 1.914 | 2.592 | 4.04 | driven |
| r7450ca70da06 | 02:49:20.194 | speech_end | 64 | 0.406 | 0.000 | 0.840 | 1.662 | 2.266 | 29.678 | 38.84 | driven |
| rbb535304b068 | 02:50:03.485 | speech_end | 47 | 0.395 | 0.000 | 1.714 | 2.628 | 3.217 | 22.158 | 29.12 | driven |
| r0e368f1f3938 | 02:50:39.324 | speech_end | 26 | 0.395 | 0.000 | 0.836 | 1.673 | 2.260 | 2.591 | 4.04 | driven |
| r4361531d6b15 | 02:51:01.695 | first_delta | - | - | - | - | 0.197 | 1.014 | 40.926 | 32.32 | driven |
| r26b500a2e8dc | 02:51:40.499 | speech_end | 84 | 0.425 | 0.000 | 0.514 | 1.015 | 3.718 | 23.164 | 29.96 | driven |
| rc1ac1ad72976 | 02:52:20.649 | speech_end | 67 | 0.398 | 0.000 | 0.819 | 1.559 | 2.146 | 29.149 | 37.56 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.363 | 2.628 | 0.197 | 2.628 | 2.07 |
| eos -> first audio sent | 10 | 2.146 | 3.718 | 1.014 | 3.718 | 5.03 |
| eos -> final | 9 | 0.395 | 0.425 | 0.369 | 0.425 | - |
| send -> first delta (TTFT) | 9 | 0.789 | 1.714 | 0.450 | 1.714 | - |
| first audio -> last audio | 10 | 22.158 | 40.926 | 2.591 | 40.926 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r781075b2fe28 | 02:47:57.425 | 19.91 | 286 | 1 | 13511 | 978 | 115 | 585 | 0 | yes |
| r67d8d01054c5 | 02:48:31.793 | 24.12 | 377 | 1 | 16295 | 1191 | 185 | 581 | 0 | yes |
| r56af66cc0bee | 02:48:57.712 | 18.68 | 306 | 0 | 12849 | 919 | 89 | 575 | 0 | yes |
| rb1e78ec78956 | 02:49:09.361 | 5.11 | 64 | 0 | 2436 | 207 | 5 | 551 | 128 | yes |
| r8470caf19ab4 | 02:49:11.085 | 5.69 | 18 | 0 | 0 | 87 | 0 | 0 | 0 | no |
| r7450ca70da06 | 02:50:01.457 | 40.01 | 609 | 1 | 27036 | 1977 | 422 | 590 | 0 | yes |
| rbb535304b068 | 02:50:35.820 | 30.22 | 465 | 0 | 20481 | 1494 | 275 | 576 | 0 | yes |
| r0e368f1f3938 | 02:50:45.611 | 5.05 | 64 | 0 | 2429 | 207 | 5 | 538 | 128 | yes |
| r472bc1fe0ba3 | 02:51:29.067 | 33.40 | 465 | 3 | 29883 | 1437 | 44 | 5630 | 0 | no |
| r4361531d6b15 | 02:52:01.515 | 59.81 | 553 | 1 | 20288 | 1655 | 458 | 76 | 0 | yes |
| r26b500a2e8dc | 02:52:31.594 | 50.15 | 398 | 1 | 18423 | 1539 | 421 | 71 | 0 | yes |

- **underrun_chunks** over the 9 joined turns: total 5, p50 1, p95 1, max 1
- **behind_ms** over the 9 joined turns: total 133748, p50 16295, p95 27036, max 27036
- **wall_s** over the 9 joined turns: total 253.06, p50 24.12, p95 59.81, max 59.81
- **chunks** over the 9 joined turns: total 10167, p50 1191, p95 1977, max 1977
- **slow** over the 9 joined turns: total 1975, p50 185, p95 458, max 458

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r781075b2fe28 | 1.363 | 1.948 | 14.469 | 19.91 | 1 | 13511 | 115/978 |
| r67d8d01054c5 | 1.353 | 1.962 | 17.846 | 24.12 | 1 | 16295 | 185/1191 |
| r56af66cc0bee | 1.358 | 1.970 | 13.669 | 18.68 | 0 | 12849 | 89/919 |
| rb1e78ec78956 | 1.292 | 1.914 | 2.592 | 5.11 | 0 | 2436 | 5/207 |
| r7450ca70da06 | 1.662 | 2.266 | 29.678 | 40.01 | 1 | 27036 | 422/1977 |
| rbb535304b068 | 2.628 | 3.217 | 22.158 | 30.22 | 0 | 20481 | 275/1494 |
| r0e368f1f3938 | 1.673 | 2.260 | 2.591 | 5.05 | 0 | 2429 | 5/207 |
| r4361531d6b15 | 0.197 | 1.014 | 40.926 | 59.81 | 1 | 20288 | 458/1655 |
| r26b500a2e8dc | 1.015 | 3.718 | 23.164 | 50.15 | 1 | 18423 | 421/1539 |
| rc1ac1ad72976 | 1.559 | 2.146 | 29.149 | - | - | - | - |

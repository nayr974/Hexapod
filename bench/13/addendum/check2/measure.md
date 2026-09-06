# Task 10 measurement: check2-like-for-like

Generated 2026-09-06T20:44:57+00:00.
Chain source: `bench/13/addendum/check2/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788727037' --until '@1788727583'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r91c518e893b9 |  | - | - | - | - | - | - | - | 10.635 | 5.92 | driven |
| re0a92c9e0e92 | 20:38:17.080 | speech_end | 35 | 0.393 | 0.000 | 3.424 | 4.123 | 4.926 | 0.487 | 1.40 | driven |
| r5584bb1f8a8b | 20:38:36.081 | speech_end | 73 | 0.393 | 0.000 | 3.553 | 4.861 | 5.772 | 29.710 | 25.84 | driven |
| rbaf17a6bfd80 | 20:39:22.741 | speech_end | 54 | 0.393 | 0.000 | 2.338 | 3.735 | 4.648 | 18.171 | 16.68 | driven |
| rab401df8fd61 | 20:40:06.948 | first_delta | - | - | - | - | 1.655 | 5.042 | 17.706 | 14.40 | driven |
| rc5a9b3481b19 | 20:40:33.970 | speech_end | 64 | 0.393 | 0.000 | 3.104 | 4.515 | 5.434 | 27.713 | 24.88 | driven |
| rffd9db9bcf55 | 20:41:18.462 | speech_end | 47 | 0.365 | 0.000 | 3.624 | 4.392 | 5.309 | 15.908 | 14.36 | driven |
| r5c46def6d1d0 | 20:41:49.979 | speech_end | 26 | 0.393 | 0.000 | 2.295 | 3.807 | 4.726 | 38.030 | 32.12 | driven |
| rd3de965e1a8a | 20:43:11.315 | speech_end | 84 | 0.367 | 0.000 | 2.511 | 4.199 | 5.111 | 49.417 | 42.04 | driven |
| r98152385ac44 | 20:44:19.067 | speech_end | 67 | 0.393 | 0.000 | 2.560 | 4.366 | 5.284 | 16.883 | 14.76 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 4.199 | 4.861 | 1.655 | 4.861 | 2.07 |
| eos -> first audio sent | 9 | 5.111 | 5.772 | 4.648 | 5.772 | 5.03 |
| eos -> final | 8 | 0.393 | 0.393 | 0.365 | 0.393 | - |
| send -> first delta (TTFT) | 8 | 2.560 | 3.624 | 2.295 | 3.624 | - |
| first audio -> last audio | 10 | 18.171 | 49.417 | 0.487 | 49.417 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| re0a92c9e0e92 | 20:38:23.432 | 2.54 | 14 | 1 | 444 | 70 | 1 | 464 | 0 | yes |
| r5584bb1f8a8b | 20:39:17.063 | 37.05 | 456 | 2 | 28471 | 1292 | 161 | 3707 | 0 | yes |
| rbaf17a6bfd80 | 20:39:49.128 | 23.66 | 200 | 0 | 17380 | 834 | 34 | 3070 | 128 | yes |
| r6cebbe642bdf | 20:40:22.598 | 24.74 | 142 | 4 | 21605 | 532 | 17 | 7330 | 0 | no |
| rab401df8fd61 | 20:40:37.445 | 30.51 | 175 | 5 | 7738 | 720 | 178 | 71 | 0 | yes |
| rc5a9b3481b19 | 20:41:12.709 | 35.25 | 416 | 1 | 26368 | 1244 | 157 | 3704 | 0 | yes |
| rffd9db9bcf55 | 20:41:43.043 | 20.60 | 222 | 4 | 15172 | 718 | 24 | 3694 | 0 | yes |
| r5c46def6d1d0 | 20:42:38.725 | 46.07 | 473 | 3 | 35709 | 1606 | 229 | 4092 | 0 | yes |
| r91c518e893b9 | 20:43:00.034 | 13.14 | 92 | 0 | 10285 | 296 | 10 | 3574 | 128 | yes |
| rf13161b4e4e3 | 20:43:14.113 | 18.88 | 150 | 3 | 10890 | 550 | 17 | 2606 | 0 | no |
| rd3de965e1a8a | 20:44:14.147 | 59.97 | 692 | 4 | 46583 | 2102 | 340 | 3717 | 0 | yes |
| r98152385ac44 | 20:44:43.970 | 21.96 | 270 | 3 | 15951 | 738 | 25 | 2736 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 23, p50 3, p95 5, max 5
- **behind_ms** over the 10 joined turns: total 204101, p50 17380, p95 46583, max 46583
- **wall_s** over the 10 joined turns: total 290.75, p50 30.51, p95 59.97, max 59.97
- **chunks** over the 10 joined turns: total 9620, p50 834, p95 2102, max 2102
- **slow** over the 10 joined turns: total 1159, p50 157, p95 340, max 340

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r91c518e893b9 | - | - | 10.635 | 13.14 | 0 | 10285 | 10/296 |
| re0a92c9e0e92 | 4.123 | 4.926 | 0.487 | 2.54 | 1 | 444 | 1/70 |
| r5584bb1f8a8b | 4.861 | 5.772 | 29.710 | 37.05 | 2 | 28471 | 161/1292 |
| rbaf17a6bfd80 | 3.735 | 4.648 | 18.171 | 23.66 | 0 | 17380 | 34/834 |
| rab401df8fd61 | 1.655 | 5.042 | 17.706 | 30.51 | 5 | 7738 | 178/720 |
| rc5a9b3481b19 | 4.515 | 5.434 | 27.713 | 35.25 | 1 | 26368 | 157/1244 |
| rffd9db9bcf55 | 4.392 | 5.309 | 15.908 | 20.60 | 4 | 15172 | 24/718 |
| r5c46def6d1d0 | 3.807 | 4.726 | 38.030 | 46.07 | 3 | 35709 | 229/1606 |
| rd3de965e1a8a | 4.199 | 5.111 | 49.417 | 59.97 | 4 | 46583 | 340/2102 |
| r98152385ac44 | 4.366 | 5.284 | 16.883 | 21.96 | 3 | 15951 | 25/738 |

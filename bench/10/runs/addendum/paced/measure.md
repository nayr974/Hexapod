# Task 10 measurement: addendum-paced

Generated 2026-09-06T11:26:56+00:00.
Chain source: `bench/10/runs/addendum/paced/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788693347' --until '@1788694086'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r07e8308c94c9 |  | - | - | - | - | - | - | - | 15.530 | 13.28 | driven |
| r03281b6b372f | 11:16:47.183 | speech_end | 35 | 0.393 | 0.000 | 0.257 | 0.967 | 1.752 | 0.540 | 1.48 | driven |
| r864ff6299f26 | 11:17:03.142 | speech_end | 73 | 0.365 | 0.007 | 0.251 | 0.944 | 4.635 | 40.452 | 31.88 | driven |
| r61562167cbaa | 11:17:59.883 | speech_end | 54 | 0.393 | 0.000 | 0.254 | 2.250 | 5.363 | 15.549 | 17.32 | driven |
| r2363242760a6 | 11:19:20.683 | first_delta | - | - | - | - | 1.280 | 7.258 | 221.251 | 164.40 | driven |
| r1edebfef93b1 | 11:23:20.482 | speech_end | 47 | 0.365 | 0.000 | 0.266 | 2.133 | 5.379 | 9.895 | 11.80 | driven |
| r974562e13a72 | 11:23:46.163 | speech_end | 26 | 0.370 | 0.000 | 0.255 | 1.338 | 5.048 | 49.567 | 32.52 | driven |
| r3c7afd7b9122 | 11:24:51.082 | speech_end | 25 | 0.393 | 0.000 | 0.255 | 2.052 | 4.036 | 5.463 | 3.80 | driven |
| rffb4c0ea288f | 11:25:11.437 | speech_end | 84 | 0.393 | 0.000 | 0.251 | 2.351 | 5.341 | 34.959 | 22.72 | driven |
| r74e030152e21 | 11:26:05.008 | speech_end | 67 | 0.393 | 0.000 | 0.251 | 1.856 | 5.432 | 20.982 | 18.84 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 1.856 | 2.351 | 0.944 | 2.351 | 2.07 |
| eos -> first audio sent | 9 | 5.341 | 7.258 | 1.752 | 7.258 | 5.03 |
| eos -> final | 8 | 0.393 | 0.393 | 0.365 | 0.393 | - |
| send -> first delta (TTFT) | 8 | 0.254 | 0.266 | 0.251 | 0.266 | - |
| first audio -> last audio | 10 | 20.982 | 221.251 | 0.540 | 221.251 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r03281b6b372f | 11:16:50.388 | 2.55 | 14 | 0 | 496 | 74 | 1 | 516 | 128 | yes |
| r864ff6299f26 | 11:17:51.124 | 47.34 | 598 | 5 | 38641 | 1594 | 53 | 8464 | 0 | yes |
| r61562167cbaa | 11:18:23.380 | 22.84 | 299 | 1 | 14586 | 866 | 27 | 3084 | 0 | yes |
| r07e8308c94c9 | 11:18:53.203 | 21.82 | 173 | 2 | 14820 | 664 | 20 | 3674 | 0 | yes |
| rceff30c619d5 | 11:19:37.108 | 54.58 | 524 | 2 | 39873 | 1712 | 116 | 4865 | 128 | no |
| r2363242760a6 | 11:23:12.015 | 231.31 | 2529 | 15 | 194742 | 8220 | 684 | 10992 | 0 | yes |
| r1edebfef93b1 | 11:23:37.680 | 16.04 | 201 | 1 | 9243 | 590 | 19 | 931 | 0 | yes |
| r974562e13a72 | 11:24:41.934 | 55.12 | 505 | 3 | 47747 | 1626 | 51 | 7244 | 0 | yes |
| r3c7afd7b9122 | 11:25:01.454 | 9.00 | 29 | 2 | 5294 | 190 | 5 | 2328 | 0 | yes |
| r04a1b007b855 | 11:25:03.503 | 7.55 | 19 | 3 | 0 | 102 | 0 | 0 | 0 | no |
| rffb4c0ea288f | 11:25:53.163 | 41.07 | 411 | 2 | 33673 | 1136 | 37 | 9805 | 128 | yes |
| r74e030152e21 | 11:26:33.738 | 28.07 | 335 | 2 | 19934 | 942 | 29 | 4730 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 33, p50 2, p95 15, max 15
- **behind_ms** over the 10 joined turns: total 379176, p50 19934, p95 194742, max 194742
- **wall_s** over the 10 joined turns: total 475.16, p50 28.07, p95 231.31, max 231.31
- **chunks** over the 10 joined turns: total 15902, p50 942, p95 8220, max 8220
- **slow** over the 10 joined turns: total 926, p50 29, p95 684, max 684

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r07e8308c94c9 | - | - | 15.530 | 21.82 | 2 | 14820 | 20/664 |
| r03281b6b372f | 0.967 | 1.752 | 0.540 | 2.55 | 0 | 496 | 1/74 |
| r864ff6299f26 | 0.944 | 4.635 | 40.452 | 47.34 | 5 | 38641 | 53/1594 |
| r61562167cbaa | 2.250 | 5.363 | 15.549 | 22.84 | 1 | 14586 | 27/866 |
| r2363242760a6 | 1.280 | 7.258 | 221.251 | 231.31 | 15 | 194742 | 684/8220 |
| r1edebfef93b1 | 2.133 | 5.379 | 9.895 | 16.04 | 1 | 9243 | 19/590 |
| r974562e13a72 | 1.338 | 5.048 | 49.567 | 55.12 | 3 | 47747 | 51/1626 |
| r3c7afd7b9122 | 2.052 | 4.036 | 5.463 | 9.00 | 2 | 5294 | 5/190 |
| rffb4c0ea288f | 2.351 | 5.341 | 34.959 | 41.07 | 2 | 33673 | 37/1136 |
| r74e030152e21 | 1.856 | 5.432 | 20.982 | 28.07 | 2 | 19934 | 29/942 |

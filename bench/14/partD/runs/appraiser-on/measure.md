# Task 10 measurement: appraiser-on

Generated 2026-09-06T23:25:57+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-on/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788736649' --until '@1788737250'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rbd1f78b35e7f |  | - | - | - | - | - | - | - | 9.972 | 4.24 | driven |
| r2e91faa4fca4 | 23:18:29.683 | speech_end | 35 | 0.434 | 0.000 | 4.019 | 5.571 | 10.309 | 19.108 | 6.24 | driven |
| r982b40944573 | 23:19:31.382 | first_delta | - | - | - | - | 0.992 | 13.563 | 25.075 | 7.92 | driven |
| rbb235b0787c5 | 23:20:06.862 | speech_end | 54 | 0.426 | 0.000 | 1.791 | 5.441 | 10.133 | 31.849 | 14.80 | driven |
| r5cb4d200ea14 | 23:21:25.692 | speech_end | 64 | 0.407 | 0.000 | 2.964 | 5.095 | 12.899 | 27.790 | 12.44 | driven |
| rbad73c985faa | 23:22:17.542 | speech_end | 47 | 0.408 | 0.000 | 2.001 | 3.328 | 7.673 | 19.967 | 14.36 | driven |
| r0ab3669bbbe2 | 23:22:55.701 | speech_end | 25 | 0.396 | 0.000 | 2.809 | 4.623 | 6.453 | 27.832 | 12.76 | driven |
| r1e9d066abdf3 | 23:23:55.140 | first_delta | - | - | - | - | 1.727 | 7.663 | 34.732 | 9.80 | driven |
| ra7260cb18f1a | 23:24:33.456 | speech_end | 84 | 0.418 | 0.000 | 4.042 | 4.999 | 9.753 | 31.000 | 14.36 | driven |
| r18201769a073 | 23:25:27.267 | speech_end | 67 | 0.396 | 0.000 | 1.919 | 4.044 | 5.120 | 22.867 | 9.36 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 4.623 | 5.571 | 0.992 | 5.571 | 2.07 |
| eos -> first audio sent | 9 | 9.753 | 13.563 | 5.120 | 13.563 | 5.03 |
| eos -> final | 7 | 0.408 | 0.434 | 0.396 | 0.434 | - |
| send -> first delta (TTFT) | 7 | 2.809 | 4.042 | 1.791 | 4.042 | - |
| first audio -> last audio | 10 | 27.790 | 34.732 | 9.972 | 34.732 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r2e91faa4fca4 | 23:18:59.694 | 25.55 | 71 | 3 | 18768 | 312 | 9 | 6340 | 128 | yes |
| r403791276788 | 23:19:56.079 | 41.60 | 162 | 2 | 34560 | 502 | 16 | 10325 | 0 | no |
| r982b40944573 | 23:20:10.732 | 39.34 | 80 | 1 | 13639 | 396 | 9 | 3704 | 0 | yes |
| rbb235b0787c5 | 23:20:49.325 | 40.24 | 180 | 4 | 30987 | 740 | 24 | 3705 | 0 | yes |
| rbd1f78b35e7f | 23:21:14.090 | 11.98 | 32 | 1 | 9759 | 212 | 6 | 4292 | 0 | yes |
| r97f4bb2b76bc | 23:21:35.532 | 26.94 | 75 | 1 | 17423 | 294 | 9 | 4180 | 0 | no |
| r5cb4d200ea14 | 23:22:06.953 | 37.87 | 183 | 3 | 27091 | 622 | 19 | 3711 | 128 | yes |
| rbad73c985faa | 23:22:47.977 | 28.00 | 222 | 2 | 19161 | 718 | 22 | 3684 | 0 | yes |
| r0ab3669bbbe2 | 23:23:30.664 | 31.75 | 197 | 6 | 27134 | 638 | 20 | 3695 | 0 | yes |
| rc49fef5cc1da | 23:24:21.480 | 39.22 | 156 | 3 | 36195 | 478 | 15 | 10328 | 128 | no |
| r1e9d066abdf3 | 23:24:38.119 | 42.96 | 143 | 1 | 15594 | 490 | 14 | 3703 | 0 | yes |
| ra7260cb18f1a | 23:25:14.918 | 36.99 | 222 | 4 | 30231 | 718 | 22 | 3703 | 96 | yes |
| r18201769a073 | 23:25:55.879 | 26.29 | 113 | 8 | 22371 | 468 | 14 | 3714 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 33, p50 3, p95 8, max 8
- **behind_ms** over the 10 joined turns: total 214735, p50 22371, p95 30987, max 30987
- **wall_s** over the 10 joined turns: total 320.97, p50 36.99, p95 42.96, max 42.96
- **chunks** over the 10 joined turns: total 5314, p50 622, p95 740, max 740
- **slow** over the 10 joined turns: total 159, p50 19, p95 24, max 24

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rbd1f78b35e7f | - | - | 9.972 | 11.98 | 1 | 9759 | 6/212 |
| r2e91faa4fca4 | 5.571 | 10.309 | 19.108 | 25.55 | 3 | 18768 | 9/312 |
| r982b40944573 | 0.992 | 13.563 | 25.075 | 39.34 | 1 | 13639 | 9/396 |
| rbb235b0787c5 | 5.441 | 10.133 | 31.849 | 40.24 | 4 | 30987 | 24/740 |
| r5cb4d200ea14 | 5.095 | 12.899 | 27.790 | 37.87 | 3 | 27091 | 19/622 |
| rbad73c985faa | 3.328 | 7.673 | 19.967 | 28.00 | 2 | 19161 | 22/718 |
| r0ab3669bbbe2 | 4.623 | 6.453 | 27.832 | 31.75 | 6 | 27134 | 20/638 |
| r1e9d066abdf3 | 1.727 | 7.663 | 34.732 | 42.96 | 1 | 15594 | 14/490 |
| ra7260cb18f1a | 4.999 | 9.753 | 31.000 | 36.99 | 4 | 30231 | 22/718 |
| r18201769a073 | 4.044 | 5.120 | 22.867 | 26.29 | 8 | 22371 | 14/468 |

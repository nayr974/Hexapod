# Task 10 measurement: c3-continuous

Generated 2026-09-06T09:59:50+00:00.
Chain source: `bench/10/runs/c3-continuous/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788688299' --until '@1788688785'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rcdf3da591530 | 09:52:39.787 | speech_end | 35 | 0.393 | 0.000 | 0.265 | 1.768 | 5.463 | 29.108 | 28.36 | driven |
| r337c32bf6bb7 | 09:53:28.039 | speech_end | 73 | 0.393 | 0.000 | 0.260 | 0.978 | 1.765 | 0.749 | 1.64 | driven |
| r68261f2174bf | 09:53:41.928 | speech_end | 53 | 0.393 | 0.000 | 0.260 | 1.858 | 5.536 | 37.358 | 34.56 | driven |
| r3db36b5cebb7 | 09:54:35.692 | speech_end | 38 | 0.393 | 0.000 | 0.269 | 1.964 | 5.648 | 8.871 | 11.20 | driven |
| rd3f8a2da003b | 09:55:02.437 | speech_end | 64 | 0.364 | 0.000 | 0.264 | 2.921 | 6.619 | 16.266 | 18.32 | driven |
| r1185b7a6d0b1 | 09:55:36.608 | speech_end | 47 | 0.393 | 0.000 | 0.268 | 2.561 | 4.228 | 5.240 | 7.20 | driven |
| rddae7f9d0202 | 09:55:56.527 | speech_end | 26 | 0.398 | 0.000 | 0.260 | 1.166 | 1.960 | 1.460 | 2.52 | driven |
| r4f5cf208b192 | 09:56:14.022 | first_delta | - | - | - | - | -1.274 | 1.799 | 55.566 | 32.00 | driven |
| r2b377db23849 | 09:57:15.782 | speech_end | 85 | 0.372 | 0.000 | 0.259 | 1.843 | 5.441 | 9.024 | 12.16 | driven |
| r9e94a53f10f5 | 09:57:43.453 | speech_end | 66 | 0.396 | 0.000 | 0.265 | 2.459 | 6.160 | 25.579 | 26.48 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.858 | 2.921 | -1.274 | 2.921 | 2.07 |
| eos -> first audio sent | 10 | 5.463 | 6.619 | 1.765 | 6.619 | 5.03 |
| eos -> final | 9 | 0.393 | 0.398 | 0.364 | 0.398 | - |
| send -> first delta (TTFT) | 9 | 0.264 | 0.269 | 0.259 | 0.269 | - |
| first audio -> last audio | 10 | 16.266 | 55.566 | 0.749 | 55.566 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| rcdf3da591530 | 09:53:20.431 | 39.98 | 449 | 2 | 27105 | 1418 | 212 | 3679 | 0 | yes |
| r337c32bf6bb7 | 09:53:31.633 | 2.93 | 13 | 1 | 667 | 82 | 2 | 513 | 0 | yes |
| r68261f2174bf | 09:54:31.280 | 48.69 | 679 | 6 | 35195 | 1728 | 245 | 3661 | 0 | yes |
| r3db36b5cebb7 | 09:54:52.654 | 15.67 | 137 | 0 | 8282 | 560 | 17 | 766 | 0 | yes |
| rd3f8a2da003b | 09:55:29.517 | 25.82 | 299 | 1 | 15381 | 916 | 75 | 1198 | 0 | yes |
| r1185b7a6d0b1 | 09:55:48.076 | 10.79 | 127 | 0 | 4889 | 360 | 11 | 607 | 0 | yes |
| rddae7f9d0202 | 09:56:01.068 | 3.87 | 31 | 1 | 1358 | 126 | 3 | 537 | 0 | yes |
| r523c769fb362 | 09:57:16.416 | 64.95 | 77 | 6 | 53773 | 1600 | 52 | 12866 | 48288 | no |
| r4f5cf208b192 | 09:57:41.163 | 87.13 | 375 | 0 | 16383 | 1336 | 375 | 68 | 160 | yes |
| r2b377db23849 | 09:57:53.323 | 36.69 | 213 | 0 | 6226 | 608 | 143 | 65 | 160 | yes |
| r9e94a53f10f5 | 09:58:20.586 | 35.85 | 355 | 1 | 20298 | 1324 | 176 | 2402 | 0 | yes |

- **underrun_chunks** over the 10 joined turns: total 12, p50 1, p95 6, max 6
- **behind_ms** over the 10 joined turns: total 135784, p50 15381, p95 35195, max 35195
- **wall_s** over the 10 joined turns: total 307.42, p50 35.85, p95 87.13, max 87.13
- **chunks** over the 10 joined turns: total 8458, p50 916, p95 1728, max 1728
- **slow** over the 10 joined turns: total 1259, p50 143, p95 375, max 375

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rcdf3da591530 | 1.768 | 5.463 | 29.108 | 39.98 | 2 | 27105 | 212/1418 |
| r337c32bf6bb7 | 0.978 | 1.765 | 0.749 | 2.93 | 1 | 667 | 2/82 |
| r68261f2174bf | 1.858 | 5.536 | 37.358 | 48.69 | 6 | 35195 | 245/1728 |
| r3db36b5cebb7 | 1.964 | 5.648 | 8.871 | 15.67 | 0 | 8282 | 17/560 |
| rd3f8a2da003b | 2.921 | 6.619 | 16.266 | 25.82 | 1 | 15381 | 75/916 |
| r1185b7a6d0b1 | 2.561 | 4.228 | 5.240 | 10.79 | 0 | 4889 | 11/360 |
| rddae7f9d0202 | 1.166 | 1.960 | 1.460 | 3.87 | 1 | 1358 | 3/126 |
| r4f5cf208b192 | -1.274 | 1.799 | 55.566 | 87.13 | 0 | 16383 | 375/1336 |
| r2b377db23849 | 1.843 | 5.441 | 9.024 | 36.69 | 0 | 6226 | 143/608 |
| r9e94a53f10f5 | 2.459 | 6.160 | 25.579 | 35.85 | 1 | 20298 | 176/1324 |

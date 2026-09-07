# Task 10 measurement: t21b1

Generated 2026-09-07T14:59:49+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/21/partB/turns/t21b1/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788792407' --until '@1788793187'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rcd9009c69d07 |  | - | - | - | - | - | - | - | 37.161 | 37.76 | driven |
| r322542c6284b | 14:47:50.900 | speech_end | 35 | 0.400 | 0.000 | 0.867 | 1.536 | 2.126 | 28.143 | 36.36 | driven |
| r04e274e95845 | 14:49:23.441 | speech_end | 54 | 0.410 | 0.000 | 5.508 | 6.009 | 9.551 | 90.512 | 109.32 | driven |
| r2b8258e87473 | 14:51:14.485 | speech_end | 38 | 0.410 | 0.000 | 0.895 | 2.121 | 2.717 | 48.274 | 62.56 | driven |
| r41ac56d96e87 | 14:52:17.870 | speech_end | 64 | 0.404 | 0.000 | 4.261 | 4.738 | 5.333 | 1.365 | 2.36 | driven |
| r43d3f354ceea | 14:54:08.201 | speech_end | 47 | 0.406 | 0.000 | 1.011 | 2.522 | 3.108 | 32.546 | 41.40 | driven |
| rdd36d0aa6c41 | 14:54:54.362 | speech_end | 25 | 0.401 | 0.000 | 2.008 | 3.510 | 4.101 | 30.695 | 39.44 | driven |
| r83ce07dd3151 | 14:55:51.862 | first_delta | - | - | - | - | 1.073 | 6.324 | 33.429 | 32.88 | driven |
| r9a3cd00e07ec | 14:56:36.818 | speech_end | 85 | 0.373 | 0.000 | 1.435 | 2.632 | 3.250 | 49.069 | 63.28 | driven |
| r3c1083dc70a8 | 14:57:42.407 | speech_end | 67 | 0.409 | 0.001 | 1.552 | 3.151 | 3.740 | 29.256 | 37.52 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 9 | 2.632 | 6.009 | 1.073 | 6.009 | 2.07 |
| eos -> first audio sent | 9 | 3.740 | 9.551 | 2.126 | 9.551 | 5.03 |
| eos -> final | 8 | 0.404 | 0.410 | 0.373 | 0.410 | - |
| send -> first delta (TTFT) | 8 | 1.435 | 5.508 | 0.867 | 5.508 | - |
| first audio -> last audio | 10 | 33.429 | 90.512 | 1.365 | 90.512 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r322542c6284b | 14:48:29.320 | 37.19 | 620 | 0 | 25858 | 1885 | 376 | 963 | 128 | yes |
| rcd9009c69d07 | 14:49:12.902 | 40.29 | 649 | 2 | 31526 | 1963 | 283 | 3507 | 0 | yes |
| r6664bd5ff206 | 14:49:56.763 | 69.02 | 845 | 1 | 27849 | 2270 | 636 | 77 | 0 | no |
| r04e274e95845 | 14:51:46.631 | 137.31 | 2051 | 1 | 73277 | 5692 | 1665 | 77 | 0 | yes |
| r2b8258e87473 | 14:52:49.540 | 93.79 | 1061 | 1 | 40777 | 3247 | 934 | 77 | 0 | yes |
| r41ac56d96e87 | 14:53:57.379 | 94.88 | 21 | 8 | 0 | 122 | 0 | 0 | 0 | yes |
| r43d3f354ceea | 14:54:53.119 | 43.54 | 706 | 1 | 29727 | 2157 | 435 | 637 | 0 | yes |
| rdd36d0aa6c41 | 14:55:38.432 | 41.70 | 729 | 1 | 27999 | 2054 | 421 | 588 | 0 | yes |
| r2f415179aa4b | 14:56:25.299 | 44.50 | 453 | 6 | 38835 | 1563 | 148 | 9621 | 0 | no |
| r83ce07dd3151 | 14:56:58.259 | 66.43 | 550 | 0 | 20333 | 1704 | 470 | 73 | 320 | yes |
| r9a3cd00e07ec | 14:58:02.129 | 83.54 | 1057 | 0 | 41432 | 3295 | 944 | 75 | 0 | yes |
| r3c1083dc70a8 | 14:58:39.932 | 55.60 | 628 | 0 | 23908 | 1955 | 541 | 71 | 96 | yes |

- **underrun_chunks** over the 10 joined turns: total 14, p50 1, p95 8, max 8
- **behind_ms** over the 10 joined turns: total 314837, p50 29727, p95 73277, max 73277
- **wall_s** over the 10 joined turns: total 694.27, p50 66.43, p95 137.31, max 137.31
- **chunks** over the 10 joined turns: total 24074, p50 2054, p95 5692, max 5692
- **slow** over the 10 joined turns: total 6069, p50 470, p95 1665, max 1665

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rcd9009c69d07 | - | - | 37.161 | 40.29 | 2 | 31526 | 283/1963 |
| r322542c6284b | 1.536 | 2.126 | 28.143 | 37.19 | 0 | 25858 | 376/1885 |
| r04e274e95845 | 6.009 | 9.551 | 90.512 | 137.31 | 1 | 73277 | 1665/5692 |
| r2b8258e87473 | 2.121 | 2.717 | 48.274 | 93.79 | 1 | 40777 | 934/3247 |
| r41ac56d96e87 | 4.738 | 5.333 | 1.365 | 94.88 | 8 | 0 | 0/122 |
| r43d3f354ceea | 2.522 | 3.108 | 32.546 | 43.54 | 1 | 29727 | 435/2157 |
| rdd36d0aa6c41 | 3.510 | 4.101 | 30.695 | 41.70 | 1 | 27999 | 421/2054 |
| r83ce07dd3151 | 1.073 | 6.324 | 33.429 | 66.43 | 0 | 20333 | 470/1704 |
| r9a3cd00e07ec | 2.632 | 3.250 | 49.069 | 83.54 | 0 | 41432 | 944/3295 |
| r3c1083dc70a8 | 3.151 | 3.740 | 29.256 | 55.60 | 0 | 23908 | 541/1955 |

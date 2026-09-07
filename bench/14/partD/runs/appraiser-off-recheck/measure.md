# Task 10 measurement: appraiser-off-recheck

Generated 2026-09-07T00:16:56+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/14/partD/runs/appraiser-off-recheck/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788739986' --until '@1788740333'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r9242c7b8f0b0 | 00:14:06.925 | speech_end | 35 | 0.393 | 0.000 | 1.499 | 2.389 | 3.299 | 8.771 | 6.24 | driven |
| ra586255727db | 00:14:32.774 | speech_end | 73 | 0.393 | 0.000 | 0.500 | 0.974 | 1.287 | 0.002 | 0.36 | driven |
| ra319842e9fbb | 00:14:45.385 | speech_end | 53 | 0.393 | 0.000 | 0.378 | 1.092 | 2.275 | 1.245 | 1.48 | driven |
| red56c5c9bc8f | 00:14:59.950 | speech_end | 38 | 0.393 | 0.000 | 11.339 | 12.431 | 14.997 | 6.784 | 5.92 | driven |
| r44a7afe3a8d1 | 00:15:33.975 | speech_end | 64 | 0.393 | 0.000 | 0.411 | 1.131 | 2.202 | 1.233 | 1.48 | driven |
| r52687862bfb9 | 00:15:48.786 | speech_end | 47 | 0.395 | 0.000 | 0.719 | 1.425 | 5.146 | 1.204 | 1.48 | driven |
| r05ab9eb55400 | 00:16:05.424 | speech_end | 26 | 0.393 | 0.000 | 0.368 | 1.077 | 2.254 | 1.239 | 1.48 | driven |
| r6c08fb6d8c04 | 00:16:18.985 | speech_end | 25 | 0.393 | 0.000 | 0.378 | 1.099 | 2.244 | 1.237 | 1.48 | driven |
| reb3de97f0dc1 | 00:16:35.240 | speech_end | 84 | 0.396 | 0.000 | 0.424 | 1.135 | 2.213 | 1.237 | 1.48 | driven |
| r8a5c53404e46 | 00:16:51.951 | speech_end | 66 | 0.401 | 0.000 | 0.423 | 1.154 | 2.214 | 1.228 | 1.48 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.135 | 12.431 | 0.974 | 12.431 | 2.07 |
| eos -> first audio sent | 10 | 2.254 | 14.997 | 1.287 | 14.997 | 5.03 |
| eos -> final | 10 | 0.393 | 0.401 | 0.393 | 0.401 | - |
| send -> first delta (TTFT) | 10 | 0.424 | 11.339 | 0.368 | 11.339 | - |
| first audio -> last audio | 10 | 1.237 | 8.771 | 0.002 | 8.771 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| r9242c7b8f0b0 | 00:14:20.330 | 11.49 | 71 | 3 | 8453 | 312 | 9 | 2311 | 0 | yes |
| ra586255727db | 00:14:34.469 | 0.79 | 3 | 1 | 0 | 18 | 0 | 0 | 0 | yes |
| ra319842e9fbb | 00:14:49.702 | 3.53 | 14 | 0 | 1207 | 74 | 1 | 1227 | 128 | yes |
| red56c5c9bc8f | 00:15:22.918 | 11.22 | 101 | 3 | 6451 | 296 | 9 | 1217 | 0 | yes |
| r44a7afe3a8d1 | 00:15:38.213 | 3.42 | 14 | 0 | 1194 | 74 | 1 | 1214 | 128 | yes |
| r52687862bfb9 | 00:15:55.942 | 6.04 | 14 | 0 | 1169 | 74 | 1 | 1189 | 128 | yes |
| r05ab9eb55400 | 00:16:09.892 | 3.71 | 14 | 1 | 1194 | 74 | 1 | 1214 | 0 | yes |
| r6c08fb6d8c04 | 00:16:23.267 | 3.51 | 14 | 0 | 1197 | 74 | 1 | 1217 | 128 | yes |
| r5651417158b5 | 00:16:27.427 | 3.48 | 14 | 0 | 1210 | 74 | 1 | 1230 | 128 | no |
| reb3de97f0dc1 | 00:16:39.524 | 3.46 | 14 | 0 | 1197 | 74 | 1 | 1217 | 128 | yes |
| r8a5c53404e46 | 00:16:56.228 | 3.45 | 14 | 0 | 1186 | 74 | 1 | 1206 | 128 | yes |

- **underrun_chunks** over the 10 joined turns: total 8, p50 0, p95 3, max 3
- **behind_ms** over the 10 joined turns: total 23248, p50 1197, p95 8453, max 8453
- **wall_s** over the 10 joined turns: total 50.62, p50 3.53, p95 11.49, max 11.49
- **chunks** over the 10 joined turns: total 1144, p50 74, p95 312, max 312
- **slow** over the 10 joined turns: total 25, p50 1, p95 9, max 9

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| r9242c7b8f0b0 | 2.389 | 3.299 | 8.771 | 11.49 | 3 | 8453 | 9/312 |
| ra586255727db | 0.974 | 1.287 | 0.002 | 0.79 | 1 | 0 | 0/18 |
| ra319842e9fbb | 1.092 | 2.275 | 1.245 | 3.53 | 0 | 1207 | 1/74 |
| red56c5c9bc8f | 12.431 | 14.997 | 6.784 | 11.22 | 3 | 6451 | 9/296 |
| r44a7afe3a8d1 | 1.131 | 2.202 | 1.233 | 3.42 | 0 | 1194 | 1/74 |
| r52687862bfb9 | 1.425 | 5.146 | 1.204 | 6.04 | 0 | 1169 | 1/74 |
| r05ab9eb55400 | 1.077 | 2.254 | 1.239 | 3.71 | 1 | 1194 | 1/74 |
| r6c08fb6d8c04 | 1.099 | 2.244 | 1.237 | 3.51 | 0 | 1197 | 1/74 |
| reb3de97f0dc1 | 1.135 | 2.213 | 1.237 | 3.46 | 0 | 1197 | 1/74 |
| r8a5c53404e46 | 1.154 | 2.214 | 1.228 | 3.45 | 0 | 1186 | 1/74 |

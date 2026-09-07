# Task 10 measurement: B2-remote

Generated 2026-09-07T14:09:48+00:00.
Chain source: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B2-remote/chain.json`.

```
$ ssh -o BatchMode=yes pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso --no-pager --since '@1788787647' --until '@1788790187'"   # read-only
```

10 turn(s) with a run id; 10 spoken by the Pi's driven socket, 0 by the gateway's own drive socket.

End-of-speech anchor(s): first_delta, speech_end.

## The chain, per turn (seconds from end of speech)

| run | eos (UTC) | anchor | chars | eos>final | final>send | send>delta (TTFT) | eos>tts req | eos>audio | audio | pcm s | speaker |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rf20bc7db3e65 | 13:28:31.186 | speech_end | 35 | 0.376 | 0.000 | 0.319 | 1.407 | 2.002 | 1.728 | 2.84 | driven |
| r325f72daf59f | 13:28:48.716 | speech_end | 73 | 0.374 | 0.000 | 0.956 | 1.870 | 2.456 | 37.939 | 48.80 | driven |
| rbf3b84364764 | 13:29:40.526 | speech_end | 54 | 0.403 | 0.000 | 0.955 | 1.541 | 2.133 | 20.271 | 22.12 | driven |
| rc67b9392d2e8 | 13:30:13.971 | speech_end | 38 | 0.371 | 0.000 | 0.963 | 1.603 | 2.210 | 44.390 | 52.48 | driven |
| r821d916b6224 | 13:31:12.716 | speech_end | 64 | 0.378 | 0.000 | 0.979 | 3.084 | 3.684 | 23.097 | 29.64 | driven |
| r7c2f4624c8ec | 13:31:50.725 | speech_end | 47 | 0.399 | 0.000 | 15.629 | 17.315 | 17.935 | 33.856 | 43.48 | driven |
| r2fff12ba5654 | 13:32:52.886 | speech_end | 25 | 0.397 | 0.000 | 0.866 | 2.180 | 2.771 | 22.633 | 28.80 | driven |
| r38a320fd83b9 | 13:33:40.384 | first_delta | - | - | - | - | 0.815 | 4.709 | 21.558 | 17.36 | driven |
| r09e86727a113 | 13:34:07.761 | speech_end | 84 | 0.403 | 0.000 | 0.471 | 1.868 | 2.456 | 50.121 | 63.84 | driven |
| r771554c05b1f | 13:35:13.572 | speech_end | 67 | 0.403 | 0.000 | 14.155 | 15.992 | 16.588 | 33.280 | 43.24 | driven |

## Against task 09 (p50 / p95, nearest rank)

| span | n | p50 s | p95 s | min | max | task 09 s |
|---|---|---|---|---|---|---|
| eos -> first TTS request | 10 | 1.870 | 17.315 | 0.815 | 17.315 | 2.07 |
| eos -> first audio sent | 10 | 2.771 | 17.935 | 2.002 | 17.935 | 5.03 |
| eos -> final | 9 | 0.397 | 0.403 | 0.371 | 0.403 | - |
| send -> first delta (TTFT) | 9 | 0.956 | 15.629 | 0.319 | 15.629 | - |
| first audio -> last audio | 10 | 33.280 | 50.121 | 1.728 | 50.121 | - |

## The Pi's playback (`ws-speak summary`)

| run | end (UTC) | wall s | spoken | underruns | behind ms | chunks | slow | max gap ms | buffered at end | in chain |
|---|---|---|---|---|---|---|---|---|---|---|
| rf20bc7db3e65 | 13:28:36.076 | 4.22 | 34 | 0 | 1583 | 147 | 4 | 554 | 96 | yes |
| r325f72daf59f | 13:29:40.330 | 50.31 | 831 | 0 | 34478 | 2529 | 572 | 599 | 64 | yes |
| rbf3b84364764 | 13:30:07.679 | 25.82 | 429 | 1 | 19322 | 1144 | 138 | 3836 | 256 | yes |
| rc67b9392d2e8 | 13:31:11.934 | 56.65 | 909 | 2 | 39814 | 2723 | 626 | 4119 | 0 | yes |
| r821d916b6224 | 13:31:45.982 | 31.93 | 521 | 0 | 21501 | 1541 | 258 | 596 | 128 | yes |
| r7c2f4624c8ec | 13:32:52.518 | 45.79 | 813 | 0 | 30879 | 2252 | 473 | 587 | 256 | yes |
| r2fff12ba5654 | 13:33:24.392 | 30.27 | 511 | 0 | 20741 | 1498 | 246 | 591 | 0 | yes |
| rcc99be1cb6f3 | 13:33:57.991 | 28.18 | 429 | 1 | 23023 | 1304 | 68 | 3324 | 0 | no |
| r38a320fd83b9 | 13:34:15.341 | 34.98 | 282 | 0 | 9973 | 906 | 225 | 73 | 256 | yes |
| r09e86727a113 | 13:35:19.333 | 70.72 | 1156 | 1 | 41697 | 3307 | 951 | 76 | 0 | yes |
| r771554c05b1f | 13:36:13.433 | 45.32 | 815 | 0 | 30521 | 2258 | 489 | 588 | 192 | yes |

- **underrun_chunks** over the 10 joined turns: total 4, p50 0, p95 2, max 2
- **behind_ms** over the 10 joined turns: total 250509, p50 30521, p95 41697, max 41697
- **wall_s** over the 10 joined turns: total 396.01, p50 45.32, p95 70.72, max 70.72
- **chunks** over the 10 joined turns: total 18305, p50 2252, p95 3307, max 3307
- **slow** over the 10 joined turns: total 3982, p50 473, p95 951, max 951

### Joined

| run | eos>tts req s | eos>audio s | audio s | Pi wall s | underruns | behind ms | slow/chunks |
|---|---|---|---|---|---|---|---|
| rf20bc7db3e65 | 1.407 | 2.002 | 1.728 | 4.22 | 0 | 1583 | 4/147 |
| r325f72daf59f | 1.870 | 2.456 | 37.939 | 50.31 | 0 | 34478 | 572/2529 |
| rbf3b84364764 | 1.541 | 2.133 | 20.271 | 25.82 | 1 | 19322 | 138/1144 |
| rc67b9392d2e8 | 1.603 | 2.210 | 44.390 | 56.65 | 2 | 39814 | 626/2723 |
| r821d916b6224 | 3.084 | 3.684 | 23.097 | 31.93 | 0 | 21501 | 258/1541 |
| r7c2f4624c8ec | 17.315 | 17.935 | 33.856 | 45.79 | 0 | 30879 | 473/2252 |
| r2fff12ba5654 | 2.180 | 2.771 | 22.633 | 30.27 | 0 | 20741 | 246/1498 |
| r38a320fd83b9 | 0.815 | 4.709 | 21.558 | 34.98 | 0 | 9973 | 225/906 |
| r09e86727a113 | 1.868 | 2.456 | 50.121 | 70.72 | 1 | 41697 | 951/3307 |
| r771554c05b1f | 15.992 | 16.588 | 33.280 | 45.32 | 0 | 30521 | 489/2258 |

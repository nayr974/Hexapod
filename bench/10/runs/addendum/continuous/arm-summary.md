# Addendum arm 1: continuous (BRAIN_DECODE_PACING=off): per turn, and the p50s

`clean` = the mic row is anchored on `speech_end`. A turn the endpointer
split leaves the second half with no `speech_end`, so its eos-anchored
columns are artefacts of the anchor and it is excluded from the p50s
(the rule `c3-continuous/NOTES.md` set for the first run's turn 8).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | bursts | prompt tok | prompt tok/burst |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rf9e238246581` | y | 0.393 | 0.254 | 1.459 | 4.398 | 2.939 | 17.47 | 0 | 10.0 | 8.95 | - | 14444 | - |
| 2 | `r9f4b550e3408` | y | 0.365 | 0.247 | 2.027 | 5.715 | 3.688 | 60.36 | 1 | 33.8 | 5.87 | - | 14453 | - |
| 3 | `r306e5bcafa4f` | y | 0.393 | 0.246 | 2.242 | 5.924 | 3.681 | 69.03 | 1 | 53.5 | 6.17 | - | 14448 | - |
| 4 | `r96cd00a5131e` | y | 0.393 | 0.252 | 2.549 | 3.335 | 0.786 | 5.86 | 1 | 38.9 | 10.45 | - | 14445 | - |
| 5 | `ra52cecc14690` | y | 0.393 | 0.263 | 1.960 | 5.648 | 3.688 | 18.77 | 0 | 57.9 | 7.37 | - | 14450 | - |
| 6 | `r8e7007fa8761` | y | 0.368 | 0.252 | 2.231 | 5.240 | 3.009 | 13.77 | 1 | 49.1 | 9.63 | - | 14447 | - |
| 7 | `rabda326720a8` | y | 0.366 | 0.259 | 2.333 | 6.023 | 3.690 | 19.84 | 0 | 60.0 | 7.00 | - | 14441 | - |
| 8 | `rf2e619b52316` | **n** | - | - | 1.227 | 15.353 | 14.125 | 40.59 | 0 | 33.1 | 5.89 | - | 14445 | - |
| 9 | `r08625e14e923` | y | 0.406 | 0.529 | 5.187 | 12.190 | 7.003 | 28.19 | 1 | 42.0 | 5.68 | - | 14455 | - |
| 10 | `r9d5f626c4b3e` | y | 0.397 | 0.261 | 1.769 | 5.474 | 3.705 | 19.95 | 2 | 62.1 | 7.25 | - | 14453 | - |

## p50 / p95, nearest rank

| span | n (clean) | p50 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.393 | 0.406 | 0.365 | 0.406 | 9 | 0.393 |
| send -> first delta (TTFT) | 9 | 0.254 | 0.529 | 0.246 | 0.529 | 9 | 0.254 |
| eos -> first TTS request | 9 | 2.231 | 5.187 | 1.459 | 5.187 | 10 | 2.231 |
| eos -> first audio sent | 9 | 5.648 | 12.190 | 3.335 | 12.190 | 10 | 5.715 |
| first clause -> first audio | 9 | 3.688 | 7.003 | 0.786 | 7.003 | 10 | 3.688 |
| total (eos -> audio.end) | 9 | 19.84 | 69.03 | 5.86 | 69.03 | 10 | 19.95 |
| `behind` as % of the Pi's reply wall | 9 | 49.1 | 62.1 | 10.0 | 62.1 | 10 | 49.1 |
| Tier A tok/s while TTS runs | 9 | 7.25 | 10.45 | 5.68 | 10.45 | 10 | 7.25 |
| prompt tokens per turn | 9 | 14448 | 14455 | 14441 | 14455 | 10 | 14448 |

- **underruns**: 7 over the 9 clean turns; 7 over all 10 joined turns (per turn: [0, 1, 1, 1, 0, 1, 0, 0, 1, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])

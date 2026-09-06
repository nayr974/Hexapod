# Addendum arm 3: paced_first_clause (BRAIN_DECODE_PACING=paced_first_clause): per turn, and the p50s

`clean` = the mic row is anchored on `speech_end`. A turn the endpointer
split leaves the second half with no `speech_end`, so its eos-anchored
columns are artefacts of the anchor and it is excluded from the p50s
(the rule `c3-continuous/NOTES.md` set for the first run's turn 8).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | bursts | prompt tok | prompt tok/burst |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r0e9d93d50174` | y | 0.393 | 0.245 | 1.549 | 3.668 | 2.119 | 19.32 | 2 | 68.4 | 6.36 | 2 | 28912 | [14444, 14468] |
| 2 | `r7f5994dd4183` | **n** | - | - | 3.988 | 7.788 | 3.800 | 23.06 | 0 | 15.1 | 6.14 | 2 | 28914 | [14445, 14469] |
| 3 | `r4aba2d85fd00` | y | 0.393 | 0.246 | 2.638 | 3.536 | 0.898 | 24.57 | 3 | 77.8 | 3.29 | 3 | 43432 | [14448, 14472, 14512] |
| 4 | `r0371f4c71900` | y | 0.366 | 0.247 | 0.929 | 3.722 | 2.793 | 20.26 | 2 | 68.1 | 6.61 | 2 | 28914 | [14445, 14469] |
| 5 | `rfc78c09d1ace` | y | 0.365 | 0.250 | 1.538 | 3.656 | 2.119 | 18.67 | 0 | 69.1 | 5.93 | 2 | 28924 | [14450, 14474] |
| 6 | `rc375be3c1321` | y | 0.392 | 0.252 | 2.245 | 3.589 | 1.344 | 14.15 | 1 | 65.9 | 6.06 | 2 | 28918 | [14447, 14471] |
| 7 | `r6083c58d4cf4` | y | 0.368 | - | - | - | - | - | - | - | - | 1 | 14442 | [14442] |
| 8 | `rb7376b8cce32` | **n** | - | - | - | - | 2.157 | - | 3 | 82.7 | 6.94 | 2 | 28908 | [14442, 14466] |
| 9 | `r5966ac4e3775` | **n** | - | - | 2.447 | 3.682 | 1.234 | 15.87 | 0 | 50.1 | 5.54 | 2 | 28934 | [14455, 14479] |
| 10 | `r1d1491361518` | y | 0.393 | 0.249 | 1.949 | 3.635 | 1.686 | 10.85 | 1 | 59.2 | 6.16 | 2 | 28930 | [14453, 14477] |

## p50 / p95, nearest rank

| span | n (clean) | p50 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.392 | 0.393 | 0.365 | 0.393 | 7 | 0.392 |
| send -> first delta (TTFT) | 6 | 0.249 | 0.252 | 0.245 | 0.252 | 6 | 0.249 |
| eos -> first TTS request | 6 | 1.949 | 2.638 | 0.929 | 2.638 | 8 | 1.949 |
| eos -> first audio sent | 6 | 3.656 | 3.722 | 3.536 | 3.722 | 8 | 3.656 |
| first clause -> first audio | 6 | 2.119 | 2.793 | 0.898 | 2.793 | 9 | 2.119 |
| total (eos -> audio.end) | 6 | 19.32 | 24.57 | 10.85 | 24.57 | 8 | 18.67 |
| `behind` as % of the Pi's reply wall | 6 | 68.4 | 77.8 | 59.2 | 77.8 | 9 | 68.1 |
| Tier A tok/s while TTS runs | 6 | 6.16 | 6.61 | 3.29 | 6.61 | 9 | 6.14 |
| prompt tokens per turn | 7 | 28918 | 43432 | 14442 | 43432 | 10 | 28918 |

- **underruns**: 9 over the 6 clean turns; 12 over all 9 joined turns (per turn: [2, 0, 3, 2, 0, 1, 3, 0, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'SILENT', 'FINAL', 'FINAL', 'FINAL'])
- **bursts per turn**: [2, 2, 3, 2, 2, 2, 1, 2, 2, 2]

# Addendum arm 2: paced (BRAIN_DECODE_PACING=paced): per turn, and the p50s

`clean` = the mic row is anchored on `speech_end`. A turn the endpointer
split leaves the second half with no `speech_end`, so its eos-anchored
columns are artefacts of the anchor and it is excluded from the p50s
(the rule `c3-continuous/NOTES.md` set for the first run's turn 8).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | bursts | prompt tok | prompt tok/burst |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r03281b6b372f` | y | 0.393 | 0.257 | 0.967 | 1.752 | 0.785 | 2.29 | 0 | 19.5 | 11.74 | 1 | 14444 | [14444] |
| 2 | `r864ff6299f26` | y | 0.365 | 0.251 | 0.944 | 4.635 | 3.691 | 45.09 | 5 | 81.6 | 3.08 | 3 | 43479 | [14453, 14493, 14533] |
| 3 | `r61562167cbaa` | y | 0.393 | 0.254 | 2.250 | 5.363 | 3.114 | 20.91 | 1 | 63.9 | 4.50 | 2 | 28936 | [14448, 14488] |
| 4 | `r07e8308c94c9` | **n** | - | - | - | - | 3.699 | - | 2 | 67.9 | 4.31 | 2 | 28922 | [14441, 14481] |
| 5 | `r2363242760a6` | **n** | - | - | 1.280 | 7.258 | 5.978 | 228.51 | 15 | 84.2 | 2.33 | 13 | 190970 | [14450, 14490, 14530, 14570, 14610, 14650, 14690, 14730, 14770, 14810, 14850, 14890, 14930] |
| 6 | `r1edebfef93b1` | y | 0.365 | 0.266 | 2.133 | 5.379 | 3.246 | 15.27 | 1 | 57.6 | 3.51 | 2 | 28934 | [14447, 14487] |
| 7 | `r974562e13a72` | y | 0.370 | 0.255 | 1.338 | 5.048 | 3.709 | 54.62 | 3 | 86.6 | 3.00 | 4 | 57979 | [14441, 14481, 14521, 14536] |
| 8 | `r3c7afd7b9122` | y | 0.393 | 0.255 | 2.052 | 4.036 | 1.984 | 9.50 | 2 | 58.8 | 10.07 | 1 | 14442 | [14442] |
| 9 | `rffb4c0ea288f` | y | 0.393 | 0.251 | 2.351 | 5.341 | 2.990 | 40.30 | 2 | 82.0 | 2.52 | 3 | 43485 | [14455, 14495, 14535] |
| 10 | `r74e030152e21` | y | 0.393 | 0.251 | 1.856 | 5.432 | 3.577 | 26.41 | 2 | 71.0 | 3.59 | 2 | 28946 | [14453, 14493] |

## p50 / p95, nearest rank

| span | n (clean) | p50 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.393 | 0.393 | 0.365 | 0.393 | 8 | 0.393 |
| send -> first delta (TTFT) | 8 | 0.254 | 0.266 | 0.251 | 0.266 | 8 | 0.254 |
| eos -> first TTS request | 8 | 1.856 | 2.351 | 0.944 | 2.351 | 9 | 1.856 |
| eos -> first audio sent | 8 | 5.048 | 5.432 | 1.752 | 5.432 | 9 | 5.341 |
| first clause -> first audio | 8 | 3.114 | 3.709 | 0.785 | 3.709 | 10 | 3.577 |
| total (eos -> audio.end) | 8 | 20.91 | 54.62 | 2.29 | 54.62 | 9 | 26.41 |
| `behind` as % of the Pi's reply wall | 8 | 63.9 | 86.6 | 19.5 | 86.6 | 10 | 71.0 |
| Tier A tok/s while TTS runs | 8 | 3.51 | 11.74 | 2.52 | 11.74 | 10 | 3.59 |
| prompt tokens per turn | 8 | 28936 | 57979 | 14442 | 57979 | 10 | 28946 |

- **underruns**: 16 over the 8 clean turns; 33 over all 10 joined turns (per turn: [0, 5, 1, 2, 15, 1, 3, 2, 2, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **bursts per turn**: [1, 3, 2, 2, 13, 2, 4, 1, 3, 2]

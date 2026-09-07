# appraiser-off-recheck: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r9242c7b8f0b0` | y | 0.393 | 1.499 | 2.389 | 3.299 | 0.910 | 12.07 | 3 | 73.6 | 2.13 | 20863 | 20384 | 479 |
| 2 | `ra586255727db` | y | 0.393 | 0.500 | 0.974 | 1.287 | 0.313 | 1.29 | 1 | 0.0 | 19.80 | 22426 | 21952 | 474 |
| 3 | `ra319842e9fbb` | y | 0.393 | 0.378 | 1.092 | 2.275 | 1.182 | 3.52 | 0 | 34.2 | 11.47 | 23946 | 23520 | 426 |
| 4 | `red56c5c9bc8f` | y | 0.393 | 11.339 | 12.431 | 14.997 | 2.566 | 21.78 | 3 | 57.5 | 9.58 | 25720 | 25088 | 632 |
| 5 | `r44a7afe3a8d1` | y | 0.393 | 0.411 | 1.131 | 2.202 | 1.071 | 3.44 | 0 | 34.9 | 11.36 | 27122 | 26656 | 466 |
| 6 | `r52687862bfb9` | y | 0.395 | 0.719 | 1.425 | 5.146 | 3.721 | 6.35 | 0 | 19.4 | 11.42 | 28719 | 28224 | 495 |
| 7 | `r05ab9eb55400` | y | 0.393 | 0.368 | 1.077 | 2.254 | 1.177 | 3.49 | 1 | 32.2 | 11.49 | 20838 | 20384 | 454 |
| 8 | `r6c08fb6d8c04` | y | 0.393 | 0.378 | 1.099 | 2.244 | 1.145 | 3.48 | 0 | 34.1 | 11.31 | 22401 | 21952 | 449 |
| 9 | `reb3de97f0dc1` | y | 0.396 | 0.424 | 1.135 | 2.213 | 1.078 | 3.45 | 0 | 34.6 | 11.60 | 25581 | 25088 | 493 |
| 10 | `r8a5c53404e46` | y | 0.401 | 0.423 | 1.154 | 2.214 | 1.060 | 3.44 | 0 | 34.4 | 11.31 | 27137 | 26656 | 481 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r9242c7b8f0b0` | 2 | 20863 | 20384 | 479 | 239.5 | **y** | 5 | 16.985 | 4.348 | 21.333 | 462 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `ra586255727db` | 1 | 22426 | 21952 | 474 | 474.0 | **y** | 6 | 23.815 | 5.040 | 28.855 | 550 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `ra319842e9fbb` | 1 | 23946 | 23520 | 426 | 426.0 | **y** | 5 | 18.222 | 4.682 | 22.904 | 453 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `red56c5c9bc8f` | 1 | 25720 | 25088 | 632 | 632.0 | **n** | 7 | 15.888 | 3.677 | 19.565 | 542 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r44a7afe3a8d1` | 1 | 27122 | 26656 | 466 | 466.0 | **y** | 7 | 20.257 | 5.576 | 25.833 | 546 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r52687862bfb9` | 1 | 28719 | 28224 | 495 | 495.0 | **y** | 7 | 29.087 | 8.504 | 37.591 | 585 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r05ab9eb55400` | 1 | 20838 | 20384 | 454 | 454.0 | **y** | 7 | 13.998 | 4.500 | 18.498 | 484 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r6c08fb6d8c04` | 1 | 22401 | 21952 | 449 | 449.0 | **y** | 5 | 13.449 | 3.877 | 17.326 | 412 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `reb3de97f0dc1` | 1 | 25581 | 25088 | 493 | 493.0 | **y** | 7 | 23.094 | 5.376 | 28.470 | 625 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r8a5c53404e46` | 1 | 27137 | 26656 | 481 | 481.0 | **y** | 5 | 22.266 | 5.728 | 27.994 | 558 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r9242c7b8f0b0` | first_clause_hold | 2 | 44 | 0.910 | 0.802 | audio_sent | 20863 |
| 2 | `ra586255727db` | first_clause_hold | 1 | 0 | 0.313 | 0.000 | - | - |
| 3 | `ra319842e9fbb` | first_clause_hold | 1 | 11 | 1.182 | 0.000 | - | - |
| 4 | `red56c5c9bc8f` | first_clause_hold | 1 | 0 | 2.566 | 0.000 | - | - |
| 5 | `r44a7afe3a8d1` | first_clause_hold | 1 | 11 | 1.071 | 0.000 | - | - |
| 6 | `r52687862bfb9` | first_clause_hold | 1 | 11 | 3.721 | 0.000 | - | - |
| 7 | `r05ab9eb55400` | first_clause_hold | 1 | 11 | 1.177 | 0.000 | - | - |
| 8 | `r6c08fb6d8c04` | first_clause_hold | 1 | 11 | 1.145 | 0.000 | - | - |
| 9 | `reb3de97f0dc1` | first_clause_hold | 1 | 11 | 1.078 | 0.000 | - | - |
| 10 | `r8a5c53404e46` | first_clause_hold | 1 | 11 | 1.060 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 10 | 0.393 | 0.401 | 0.401 | 0.393 | 0.401 | 10 | 0.393 |
| send -> first delta (TTFT) | 10 | 0.424 | 11.339 | 11.339 | 0.368 | 11.339 | 10 | 0.424 |
| eos -> first TTS request | 10 | 1.135 | 12.431 | 12.431 | 0.974 | 12.431 | 10 | 1.135 |
| eos -> first audio sent | 10 | 2.254 | 14.997 | 14.997 | 1.287 | 14.997 | 10 | 2.254 |
| first clause -> first audio | 10 | 1.145 | 3.721 | 3.721 | 0.313 | 3.721 | 10 | 1.145 |
| total (eos -> audio.end) | 10 | 3.49 | 21.78 | 21.78 | 1.29 | 21.78 | 10 | 3.49 |
| `behind` as % of the Pi's reply wall | 10 | 34.4 | 73.6 | 73.6 | 0.0 | 73.6 | 10 | 34.4 |
| Tier A tok/s while TTS runs | 10 | 11.42 | 19.80 | 19.80 | 2.13 | 19.80 | 10 | 11.42 |
| prompt tokens per turn | 10 | 25581 | 28719 | 28719 | 20838 | 28719 | 10 | 25581 |
| cached tokens per turn | 10 | 25088 | 28224 | 28224 | 20384 | 28224 | 10 | 25088 |
| **uncached tokens per turn** (sum over requests) | 10 | 479 | 632 | 632 | 426 | 632 | 10 | 479 |
| **uncached tokens per request** | 10 | 474.0 | 632.0 | 632.0 | 239.5 | 632.0 | 10 | 474.0 |
| recall hits | 10 | 7 | 7 | 7 | 5 | 7 | 10 | 7 |
| recall embed ms | 10 | 20.257 | 29.087 | 29.087 | 13.449 | 29.087 | 10 | 20.257 |
| recall query ms | 10 | 5.040 | 8.504 | 8.504 | 3.677 | 8.504 | 10 | 5.040 |
| **recall total ms** | 10 | 25.833 | 37.591 | 37.591 | 17.326 | 37.591 | 10 | 25.833 |
| requests per turn | 10 | 1 | 2 | 2 | 1 | 2 | 10 | 1 |
| first clause chars | 10 | 11 | 44 | 44 | 0 | 44 | 10 | 11 |
| hold s | 10 | 0.000 | 0.802 | 0.802 | 0.000 | 0.802 | 10 | 0.000 |
| continuation prompt tokens | 1 | 20863 | 20863 | 20863 | 20863 | 20863 | 1 | 20863 |

- **underruns**: 8 over the 10 clean turns; 8 over all 10 joined turns (per turn: [3, 1, 0, 3, 0, 0, 1, 0, 0, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 239.5, max 632.0, budget 500; requests over budget: [4]
- **uncached tokens per turn (all requests)**: min 426, max 632
- **cached tokens**: [20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 37.591 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo']
- **gate admit values**: [True] (shadow admits whatever it rules)

# appraiser-yield: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r26cb5113128c` | y | 0.394 | 0.669 | 2.693 | 6.398 | 3.704 | 13.79 | 1 | 53.4 | 9.65 | 33401 | 32928 | 473 |
| 2 | `r6dba60518e29` | y | 0.394 | 1.850 | 4.321 | 8.044 | 3.723 | 36.34 | 10 | 79.0 | 2.27 | 33467 | 32928 | 539 |
| 3 | `raf0ba79c4d03` | y | 0.411 | 0.838 | 3.108 | 6.546 | 3.438 | 53.82 | 7 | 84.8 | 3.93 | 33567 | 32928 | 639 |
| 4 | `r9b331f51848f` | y | 0.481 | 3.238 | 3.827 | 6.412 | 2.586 | 20.37 | 4 | 78.1 | 2.10 | 33653 | 32928 | 725 |
| 5 | `rad848537372e` | y | 0.412 | 2.207 | 3.167 | 6.883 | 3.716 | 22.26 | 3 | 73.1 | 1.05 | 33687 | 32928 | 759 |
| 6 | `r17a5204f924c` | y | 0.407 | 0.908 | 1.626 | 5.347 | 3.720 | 34.67 | 5 | 84.4 | 3.30 | 33742 | 32928 | 814 |
| 7 | `rd60d9b5b61f2` | y | 0.394 | 2.250 | 3.077 | 4.118 | 1.042 | 31.19 | 4 | 90.6 | 3.45 | 33775 | 32928 | 847 |
| 8 | `reb2fb10f44ac` | **n** | - | - | - | - | 2.670 | - | 1 | 77.5 | 9.74 | 33810 | 32928 | 882 |
| 9 | `r9be9d1d91c92` | y | 0.417 | 5.072 | 5.958 | 10.964 | 5.006 | 58.20 | 5 | 16.0 | 2.05 | 34002 | 32928 | 1074 |
| 10 | `rfa347bb30ef4` | y | 0.393 | 2.474 | 4.003 | 4.925 | 0.922 | 30.71 | 2 | 87.7 | 2.58 | 34070 | 32928 | 1142 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r26cb5113128c` | 1 | 33401 | 32928 | 473 | 473.0 | **y** | 5 | 19.866 | 6.656 | 26.522 | 462 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r6dba60518e29` | 2 | 33467 | 32928 | 539 | 269.5 | **y** | 6 | 32.410 | 8.055 | 40.465 | 550 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `raf0ba79c4d03` | 2 | 33567 | 32928 | 639 | 319.5 | **y** | 7 | 28.304 | 9.472 | 37.776 | 622 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r9b331f51848f` | 2 | 33653 | 32928 | 725 | 362.5 | **y** | 7 | 18.425 | 7.898 | 26.323 | 542 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rad848537372e` | 2 | 33687 | 32928 | 759 | 379.5 | **y** | 7 | 29.018 | 8.436 | 37.454 | 546 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r17a5204f924c` | 2 | 33742 | 32928 | 814 | 407.0 | **y** | 6 | 25.882 | 5.352 | 31.234 | 555 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rd60d9b5b61f2` | 2 | 33775 | 32928 | 847 | 423.5 | **y** | 7 | 23.802 | 5.773 | 29.575 | 484 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `reb2fb10f44ac` | 1 | 33810 | 32928 | 882 | 882.0 | **n** | 5 | 18.763 | 5.323 | 24.086 | 412 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r9be9d1d91c92` | 2 | 34002 | 32928 | 1074 | 537.0 | **n** | 6 | 26.674 | 7.034 | 33.708 | 625 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rfa347bb30ef4` | 2 | 34070 | 32928 | 1142 | 571.0 | **n** | 6 | 29.570 | 6.219 | 35.789 | 558 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r26cb5113128c` | first_clause_hold | 1 | 45 | 3.704 | 0.000 | - | - |
| 2 | `r6dba60518e29` | first_clause_hold | 2 | 55 | 3.723 | 3.607 | audio_sent | 33467 |
| 3 | `raf0ba79c4d03` | first_clause_hold | 2 | 76 | 3.438 | 3.195 | audio_sent | 33567 |
| 4 | `r9b331f51848f` | first_clause_hold | 2 | 41 | 2.586 | 2.463 | audio_sent | 33653 |
| 5 | `rad848537372e` | first_clause_hold | 2 | 53 | 3.716 | 3.592 | audio_sent | 33687 |
| 6 | `r17a5204f924c` | first_clause_hold | 2 | 12 | 3.720 | 3.601 | audio_sent | 33742 |
| 7 | `rd60d9b5b61f2` | first_clause_hold | 2 | 53 | 1.042 | 0.930 | audio_sent | 33775 |
| 8 | `reb2fb10f44ac` | first_clause_hold | 1 | 98 | 2.670 | 0.000 | - | - |
| 9 | `r9be9d1d91c92` | first_clause_hold | 2 | 45 | 5.006 | 4.001 | cap | 34002 |
| 10 | `rfa347bb30ef4` | first_clause_hold | 2 | 81 | 0.922 | 0.805 | audio_sent | 34070 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.407 | 0.481 | 0.481 | 0.393 | 0.481 | 9 | 0.407 |
| send -> first delta (TTFT) | 9 | 2.207 | 5.072 | 5.072 | 0.669 | 5.072 | 9 | 2.207 |
| eos -> first TTS request | 9 | 3.167 | 5.958 | 5.958 | 1.626 | 5.958 | 9 | 3.167 |
| eos -> first audio sent | 9 | 6.412 | 10.964 | 10.964 | 4.118 | 10.964 | 9 | 6.412 |
| first clause -> first audio | 9 | 3.704 | 5.006 | 5.006 | 0.922 | 5.006 | 10 | 3.704 |
| total (eos -> audio.end) | 9 | 31.19 | 58.20 | 58.20 | 13.79 | 58.20 | 9 | 31.19 |
| `behind` as % of the Pi's reply wall | 9 | 79.0 | 90.6 | 90.6 | 16.0 | 90.6 | 10 | 79.0 |
| Tier A tok/s while TTS runs | 9 | 2.58 | 9.65 | 9.65 | 1.05 | 9.65 | 10 | 3.30 |
| prompt tokens per turn | 9 | 33687 | 34070 | 34070 | 33401 | 34070 | 10 | 33742 |
| cached tokens per turn | 9 | 32928 | 32928 | 32928 | 32928 | 32928 | 10 | 32928 |
| **uncached tokens per turn** (sum over requests) | 9 | 759 | 1142 | 1142 | 473 | 1142 | 10 | 814 |
| **uncached tokens per request** | 9 | 407.0 | 571.0 | 571.0 | 269.5 | 571.0 | 10 | 423.5 |
| recall hits | 9 | 6 | 7 | 7 | 5 | 7 | 10 | 6 |
| recall embed ms | 9 | 26.674 | 32.410 | 32.410 | 18.425 | 32.410 | 10 | 26.674 |
| recall query ms | 9 | 7.034 | 9.472 | 9.472 | 5.352 | 9.472 | 10 | 7.034 |
| **recall total ms** | 9 | 33.708 | 40.465 | 40.465 | 26.323 | 40.465 | 10 | 33.708 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 53 | 81 | 81 | 12 | 81 | 10 | 53 |
| hold s | 9 | 3.195 | 4.001 | 4.001 | 0.000 | 4.001 | 10 | 3.195 |
| continuation prompt tokens | 8 | 33687 | 34070 | 34070 | 33467 | 34070 | 8 | 33687 |

- **underruns**: 41 over the 9 clean turns; 42 over all 10 joined turns (per turn: [1, 10, 7, 4, 3, 5, 4, 1, 5, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 269.5, max 882.0, budget 500; requests over budget: [8, 9, 10]
- **uncached tokens per turn (all requests)**: min 473, max 1142
- **cached tokens**: [32928] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 40.465 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo']
- **gate admit values**: [True] (shadow admits whatever it rules)

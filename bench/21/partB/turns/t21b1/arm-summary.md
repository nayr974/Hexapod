# t21b1: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r322542c6284b` | y | 0.400 | 0.867 | 1.536 | 2.126 | 0.590 | 30.27 | 0 | 69.5 | 9.72 | 19251 | 18816 | 435 |
| 2 | `rcd9009c69d07` | **n** | - | - | - | - | 0.606 | - | 2 | 78.2 | 9.15 | 20821 | 20384 | 437 |
| 3 | `r04e274e95845` | y | 0.410 | 5.508 | 6.009 | 9.551 | 3.542 | 100.06 | 1 | 53.4 | 10.15 | 24545 | 23520 | 1025 |
| 4 | `r2b8258e87473` | y | 0.410 | 0.895 | 2.121 | 2.717 | 0.597 | 50.99 | 1 | 43.5 | 9.88 | 25535 | 25088 | 447 |
| 5 | `r41ac56d96e87` | y | 0.404 | 4.261 | 4.738 | 5.333 | 0.594 | 6.70 | 8 | 0.0 | 0.87 | 33734 | 0 | 33734 |
| 6 | `r43d3f354ceea` | y | 0.406 | 1.011 | 2.522 | 3.108 | 0.586 | 35.65 | 1 | 68.3 | 9.02 | 28687 | 28224 | 463 |
| 7 | `rdd36d0aa6c41` | y | 0.401 | 2.008 | 3.510 | 4.101 | 0.591 | 34.80 | 1 | 67.1 | 9.11 | 28819 | 28224 | 595 |
| 8 | `r83ce07dd3151` | **n** | - | - | 1.073 | 6.324 | 5.251 | 39.75 | 0 | 30.6 | 6.87 | 29130 | 28224 | 906 |
| 9 | `r9a3cd00e07ec` | y | 0.373 | 1.435 | 2.632 | 3.250 | 0.618 | 52.32 | 0 | 49.6 | 9.56 | 29286 | 28224 | 1062 |
| 10 | `r3c1083dc70a8` | y | 0.409 | 1.552 | 3.151 | 3.740 | 0.589 | 33.00 | - | - | 8.45 | 29525 | 28224 | 1301 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r322542c6284b` | 2 | 19251 | 18816 | 435 | 217.5 | **y** | 7 | 14.458 | 4.867 | 19.325 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rcd9009c69d07` | 2 | 20821 | 20384 | 437 | 218.5 | **y** | 7 | 8.119 | 3.233 | 11.352 | 511 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r04e274e95845` | 1 | 24545 | 23520 | 1025 | 1025.0 | **n** | 7 | 16.703 | 6.838 | 23.541 | 620 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r2b8258e87473` | 2 | 25535 | 25088 | 447 | 223.5 | **y** | 7 | 7.710 | 5.331 | 13.041 | 540 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r41ac56d96e87` | 1 | 33734 | 0 | 33734 | 33734.0 | **n** | 7 | 9.863 | 7.266 | 17.129 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r43d3f354ceea` | 2 | 28687 | 28224 | 463 | 231.5 | **y** | 7 | 8.486 | 6.172 | 14.658 | 585 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rdd36d0aa6c41` | 2 | 28819 | 28224 | 595 | 297.5 | **y** | 7 | 21.148 | 11.821 | 32.969 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r83ce07dd3151` | 2 | 29130 | 28224 | 906 | 453.0 | **y** | 7 | 28.667 | 12.294 | 40.961 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r9a3cd00e07ec` | 2 | 29286 | 28224 | 1062 | 531.0 | **n** | 7 | 33.314 | 13.358 | 46.672 | 628 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r3c1083dc70a8` | 2 | 29525 | 28224 | 1301 | 650.5 | **n** | 7 | 27.640 | 9.138 | 36.778 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r322542c6284b` | first_clause_hold | 2 | 26 | 0.590 | 0.501 | audio_sent | 19251 |
| 2 | `rcd9009c69d07` | first_clause_hold | 2 | 65 | 0.606 | 0.516 | audio_sent | 20821 |
| 3 | `r04e274e95845` | first_clause_hold | 1 | 0 | 3.542 | 0.000 | - | - |
| 4 | `r2b8258e87473` | first_clause_hold | 2 | 57 | 0.597 | 0.503 | audio_sent | 25535 |
| 5 | `r41ac56d96e87` | first_clause_hold | 1 | 0 | 0.594 | 0.000 | - | - |
| 6 | `r43d3f354ceea` | first_clause_hold | 2 | 71 | 0.586 | 0.491 | audio_sent | 28687 |
| 7 | `rdd36d0aa6c41` | first_clause_hold | 2 | 65 | 0.591 | 0.500 | audio_sent | 28819 |
| 8 | `r83ce07dd3151` | first_clause_hold | 2 | 49 | 5.251 | 4.000 | cap | 29130 |
| 9 | `r9a3cd00e07ec` | first_clause_hold | 2 | 55 | 0.618 | 0.523 | audio_sent | 29286 |
| 10 | `r3c1083dc70a8` | first_clause_hold | 2 | 74 | 0.589 | 0.493 | audio_sent | 29525 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.404 | 0.410 | 0.410 | 0.373 | 0.410 | 8 | 0.404 |
| send -> first delta (TTFT) | 8 | 1.435 | 5.508 | 5.508 | 0.867 | 5.508 | 8 | 1.435 |
| eos -> first TTS request | 8 | 2.632 | 6.009 | 6.009 | 1.536 | 6.009 | 9 | 2.632 |
| eos -> first audio sent | 8 | 3.250 | 9.551 | 9.551 | 2.126 | 9.551 | 9 | 3.740 |
| first clause -> first audio | 8 | 0.591 | 3.542 | 3.542 | 0.586 | 3.542 | 10 | 0.597 |
| total (eos -> audio.end) | 8 | 34.80 | 100.06 | 100.06 | 6.70 | 100.06 | 9 | 35.65 |
| `behind` as % of the Pi's reply wall | 7 | 53.4 | 69.5 | 69.5 | 0.0 | 69.5 | 9 | 53.4 |
| Tier A tok/s while TTS runs | 8 | 9.11 | 10.15 | 10.15 | 0.87 | 10.15 | 10 | 9.15 |
| prompt tokens per turn | 8 | 28687 | 33734 | 33734 | 19251 | 33734 | 10 | 28819 |
| cached tokens per turn | 8 | 25088 | 28224 | 28224 | 0 | 28224 | 10 | 28224 |
| **uncached tokens per turn** (sum over requests) | 8 | 595 | 33734 | 33734 | 435 | 33734 | 10 | 906 |
| **uncached tokens per request** | 8 | 297.5 | 33734.0 | 33734.0 | 217.5 | 33734.0 | 10 | 453.0 |
| recall hits | 8 | 7 | 7 | 7 | 7 | 7 | 10 | 7 |
| recall embed ms | 8 | 14.458 | 33.314 | 33.314 | 7.710 | 33.314 | 10 | 16.703 |
| recall query ms | 8 | 6.838 | 13.358 | 13.358 | 4.867 | 13.358 | 10 | 7.266 |
| **recall total ms** | 8 | 19.325 | 46.672 | 46.672 | 13.041 | 46.672 | 10 | 23.541 |
| requests per turn | 8 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 8 | 55 | 74 | 74 | 0 | 74 | 10 | 57 |
| hold s | 8 | 0.493 | 0.523 | 0.523 | 0.000 | 0.523 | 10 | 0.501 |
| continuation prompt tokens | 6 | 28819 | 29525 | 29525 | 19251 | 29525 | 8 | 28687 |

- **underruns**: 12 over the 7 clean turns; 14 over all 9 joined turns (per turn: [0, 2, 1, 1, 8, 1, 1, 0, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 217.5, max 33734.0, budget 500; requests over budget: [3, 5, 9, 10]
- **uncached tokens per turn (all requests)**: min 435, max 33734
- **cached tokens**: [0, 18816, 20384, 23520, 25088, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 46.672 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

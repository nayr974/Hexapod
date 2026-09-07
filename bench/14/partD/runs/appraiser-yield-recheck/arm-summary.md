# appraiser-yield-recheck: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2b08f1bd907e` | y | 0.474 | 0.961 | 2.092 | 8.497 | 6.405 | 10.22 | 0 | 17.6 | 5.67 | 17717 | 17248 | 469 |
| 2 | `r00fa45f28487` | **n** | - | - | - | - | 5.872 | - | 1 | 17.1 | 4.77 | 19252 | 18816 | 436 |
| 3 | `r9af67bdaad9e` | y | 0.393 | 1.735 | 2.430 | 3.625 | 1.195 | 4.74 | 2 | 30.5 | 10.49 | 22379 | 21952 | 427 |
| 4 | `r4f5d492947e6` | y | 0.430 | 4.079 | 5.174 | 10.283 | 5.110 | 12.17 | 1 | 22.1 | 4.79 | 24002 | 23520 | 482 |
| 5 | `rb6e4e344281a` | y | 0.425 | 3.495 | 4.576 | 8.557 | 3.981 | 9.16 | 1 | 9.5 | 4.83 | 25559 | 25088 | 471 |
| 6 | `r81430bcceb4c` | y | 0.414 | 2.203 | 2.935 | 4.476 | 1.541 | 5.59 | 2 | 29.2 | 10.05 | 27151 | 26656 | 495 |
| 7 | `r6211e6ecf09f` | y | 0.410 | 2.095 | 2.826 | 6.484 | 3.658 | 7.55 | 3 | 17.6 | 9.93 | 28679 | 28224 | 455 |
| 8 | `r4524425e507b` | **n** | - | - | - | - | 3.734 | - | 1 | 26.2 | 5.71 | 19265 | 18816 | 449 |
| 9 | `re7ef69cc3b80` | y | 0.423 | 1.882 | 3.145 | 6.896 | 3.751 | 9.36 | 1 | 29.1 | 9.89 | 22446 | 21952 | 494 |
| 10 | `r2510a99483ff` | y | 0.393 | 1.407 | 3.438 | 4.615 | 1.177 | 10.00 | - | - | 10.00 | 23962 | 23520 | 442 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2b08f1bd907e` | 1 | 17717 | 17248 | 469 | 469.0 | **y** | 6 | 23.463 | 6.342 | 29.805 | 492 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r00fa45f28487` | 1 | 19252 | 18816 | 436 | 436.0 | **y** | 5 | 23.583 | 6.166 | 29.749 | 418 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r9af67bdaad9e` | 1 | 22379 | 21952 | 427 | 427.0 | **y** | 5 | 27.614 | 8.123 | 35.737 | 451 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r4f5d492947e6` | 1 | 24002 | 23520 | 482 | 482.0 | **y** | 7 | 21.717 | 7.808 | 29.525 | 542 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rb6e4e344281a` | 1 | 25559 | 25088 | 471 | 471.0 | **y** | 6 | 24.779 | 9.323 | 34.102 | 577 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r81430bcceb4c` | 1 | 27151 | 26656 | 495 | 495.0 | **y** | 7 | 19.581 | 5.040 | 24.621 | 585 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r6211e6ecf09f` | 1 | 28679 | 28224 | 455 | 455.0 | **y** | 7 | 20.109 | 4.263 | 24.372 | 484 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r4524425e507b` | 1 | 19265 | 18816 | 449 | 449.0 | **y** | 5 | 7.202 | 2.092 | 9.294 | 412 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `re7ef69cc3b80` | 1 | 22446 | 21952 | 494 | 494.0 | **y** | 6 | 30.234 | 7.513 | 37.747 | 625 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r2510a99483ff` | 1 | 23962 | 23520 | 442 | 442.0 | **y** | 4 | 25.204 | 8.083 | 33.287 | 462 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r2b08f1bd907e` | first_clause_hold | 1 | 11 | 6.405 | 0.000 | - | - |
| 2 | `r00fa45f28487` | first_clause_hold | 1 | 37 | 5.872 | 0.000 | - | - |
| 3 | `r9af67bdaad9e` | first_clause_hold | 1 | 37 | 1.195 | 0.000 | - | - |
| 4 | `r4f5d492947e6` | first_clause_hold | 1 | 46 | 5.110 | 0.000 | - | - |
| 5 | `rb6e4e344281a` | first_clause_hold | 1 | 37 | 3.981 | 0.000 | - | - |
| 6 | `r81430bcceb4c` | first_clause_hold | 1 | 37 | 1.541 | 0.000 | - | - |
| 7 | `r6211e6ecf09f` | first_clause_hold | 1 | 37 | 3.658 | 0.000 | - | - |
| 8 | `r4524425e507b` | first_clause_hold | 1 | 46 | 3.734 | 0.000 | - | - |
| 9 | `re7ef69cc3b80` | first_clause_hold | 1 | 65 | 3.751 | 0.000 | - | - |
| 10 | `r2510a99483ff` | first_clause_hold | 1 | 75 | 1.177 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.414 | 0.474 | 0.474 | 0.393 | 0.474 | 8 | 0.414 |
| send -> first delta (TTFT) | 8 | 1.882 | 4.079 | 4.079 | 0.961 | 4.079 | 8 | 1.882 |
| eos -> first TTS request | 8 | 2.935 | 5.174 | 5.174 | 2.092 | 5.174 | 8 | 2.935 |
| eos -> first audio sent | 8 | 6.484 | 10.283 | 10.283 | 3.625 | 10.283 | 8 | 6.484 |
| first clause -> first audio | 8 | 3.658 | 6.405 | 6.405 | 1.177 | 6.405 | 10 | 3.751 |
| total (eos -> audio.end) | 8 | 9.16 | 12.17 | 12.17 | 4.74 | 12.17 | 8 | 9.16 |
| `behind` as % of the Pi's reply wall | 7 | 22.1 | 30.5 | 30.5 | 9.5 | 30.5 | 9 | 22.1 |
| Tier A tok/s while TTS runs | 8 | 9.89 | 10.49 | 10.49 | 4.79 | 10.49 | 10 | 9.89 |
| prompt tokens per turn | 8 | 23962 | 28679 | 28679 | 17717 | 28679 | 10 | 23962 |
| cached tokens per turn | 8 | 23520 | 28224 | 28224 | 17248 | 28224 | 10 | 23520 |
| **uncached tokens per turn** (sum over requests) | 8 | 469 | 495 | 495 | 427 | 495 | 10 | 469 |
| **uncached tokens per request** | 8 | 469.0 | 495.0 | 495.0 | 427.0 | 495.0 | 10 | 469.0 |
| recall hits | 8 | 6 | 7 | 7 | 4 | 7 | 10 | 6 |
| recall embed ms | 8 | 23.463 | 30.234 | 30.234 | 19.581 | 30.234 | 10 | 23.583 |
| recall query ms | 8 | 7.513 | 9.323 | 9.323 | 4.263 | 9.323 | 10 | 7.513 |
| **recall total ms** | 8 | 29.805 | 37.747 | 37.747 | 24.372 | 37.747 | 10 | 29.805 |
| requests per turn | 8 | 1 | 1 | 1 | 1 | 1 | 10 | 1 |
| first clause chars | 8 | 37 | 75 | 75 | 11 | 75 | 10 | 37 |
| hold s | 8 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 10 | 0.000 |
| continuation prompt tokens | 0 | - | - | - | - | - | 0 | - |

- **underruns**: 10 over the 7 clean turns; 12 over all 9 joined turns (per turn: [0, 1, 2, 1, 1, 2, 3, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 427.0, max 495.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 427, max 495
- **cached tokens**: [17248, 18816, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 37.747 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo']
- **gate admit values**: [True] (shadow admits whatever it rules)

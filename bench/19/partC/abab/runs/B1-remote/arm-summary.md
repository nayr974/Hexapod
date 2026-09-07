# B1-remote: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rbee0472b324d` | y | 0.374 | 0.940 | 1.582 | 2.186 | 0.603 | 2.94 | 1 | 26.2 | 12.20 | 16086 | 15680 | 406 |
| 2 | `rb95891c9d2bb` | y | 0.371 | 0.331 | 1.048 | 1.724 | 0.676 | 5.88 | 1 | 57.7 | 3.36 | 17666 | 17248 | 418 |
| 3 | `r88744a1b342f` | y | 0.402 | 0.342 | 0.823 | 1.421 | 0.598 | 11.08 | 1 | 70.1 | 8.62 | 19209 | 18816 | 393 |
| 4 | `rbf234827aba0` | y | 0.402 | 0.959 | 1.540 | 2.139 | 0.599 | 10.83 | 1 | 70.1 | 6.73 | 20806 | 20384 | 422 |
| 5 | `r530236b2db66` | y | 0.401 | 0.344 | 1.200 | 1.794 | 0.593 | 9.94 | 1 | 64.9 | 6.93 | 22355 | 21952 | 403 |
| 6 | `r01d33217d417` | y | 0.403 | 0.364 | 1.941 | 2.547 | 0.606 | 14.28 | 0 | 66.3 | 6.48 | 23958 | 23520 | 438 |
| 7 | `r28f1237f92fb` | y | 0.403 | 0.361 | 1.209 | 1.826 | 0.617 | 3.33 | 1 | 39.3 | 12.87 | 25473 | 25088 | 385 |
| 8 | `r9dba5b8e44eb` | **n** | - | - | 1.457 | 2.759 | 1.301 | 13.86 | 3 | 21.8 | 3.24 | 27142 | 26656 | 486 |
| 9 | `rcbfcd934ac42` | y | 0.407 | 0.936 | 2.420 | 3.022 | 0.602 | 14.10 | 1 | 64.1 | 5.53 | 28711 | 28224 | 487 |
| 10 | `rd9532268f450` | y | 0.401 | 0.534 | 1.387 | 1.994 | 0.607 | 3.49 | 1 | 38.4 | 12.75 | 28753 | 28224 | 529 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rbee0472b324d` | 1 | 16086 | 15680 | 406 | 406.0 | **y** | 7 | 17.171 | 5.249 | 22.420 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rb95891c9d2bb` | 2 | 17666 | 17248 | 418 | 209.0 | **y** | 7 | 19.081 | 6.262 | 25.343 | 580 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r88744a1b342f` | 2 | 19209 | 18816 | 393 | 196.5 | **y** | 6 | 15.313 | 6.737 | 22.050 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rbf234827aba0` | 2 | 20806 | 20384 | 422 | 211.0 | **y** | 7 | 7.201 | 5.210 | 12.411 | 540 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r530236b2db66` | 2 | 22355 | 21952 | 403 | 201.5 | **y** | 7 | 15.405 | 7.602 | 23.007 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r01d33217d417` | 2 | 23958 | 23520 | 438 | 219.0 | **y** | 7 | 14.280 | 7.192 | 21.472 | 587 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r28f1237f92fb` | 1 | 25473 | 25088 | 385 | 385.0 | **y** | 7 | 13.000 | 6.193 | 19.193 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r9dba5b8e44eb` | 2 | 27142 | 26656 | 486 | 243.0 | **y** | 7 | 33.253 | 13.058 | 46.311 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rcbfcd934ac42` | 2 | 28711 | 28224 | 487 | 243.5 | **y** | 7 | 18.871 | 6.810 | 25.681 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rd9532268f450` | 1 | 28753 | 28224 | 529 | 529.0 | **n** | 7 | 27.229 | 9.422 | 36.651 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `rbee0472b324d` | first_clause_hold | 1 | 28 | 0.603 | 0.000 | - | - |
| 2 | `rb95891c9d2bb` | first_clause_hold | 2 | 23 | 0.676 | 0.586 | audio_sent | 17666 |
| 3 | `r88744a1b342f` | first_clause_hold | 2 | 5 | 0.598 | 0.505 | audio_sent | 19209 |
| 4 | `rbf234827aba0` | first_clause_hold | 2 | 29 | 0.599 | 0.506 | audio_sent | 20806 |
| 5 | `r530236b2db66` | first_clause_hold | 2 | 28 | 0.593 | 0.503 | audio_sent | 22355 |
| 6 | `r01d33217d417` | first_clause_hold | 2 | 56 | 0.606 | 0.510 | audio_sent | 23958 |
| 7 | `r28f1237f92fb` | first_clause_hold | 1 | 26 | 0.617 | 0.000 | - | - |
| 8 | `r9dba5b8e44eb` | first_clause_hold | 2 | 76 | 1.301 | 1.122 | audio_sent | 27142 |
| 9 | `rcbfcd934ac42` | first_clause_hold | 2 | 61 | 0.602 | 0.853 | audio_sent | 28711 |
| 10 | `rd9532268f450` | first_clause_hold | 1 | 26 | 0.607 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.402 | 0.407 | 0.407 | 0.371 | 0.407 | 9 | 0.402 |
| send -> first delta (TTFT) | 9 | 0.364 | 0.959 | 0.959 | 0.331 | 0.959 | 9 | 0.364 |
| eos -> first TTS request | 9 | 1.387 | 2.420 | 2.420 | 0.823 | 2.420 | 10 | 1.457 |
| eos -> first audio sent | 9 | 1.994 | 3.022 | 3.022 | 1.421 | 3.022 | 10 | 2.139 |
| first clause -> first audio | 9 | 0.603 | 0.676 | 0.676 | 0.593 | 0.676 | 10 | 0.606 |
| total (eos -> audio.end) | 9 | 9.94 | 14.28 | 14.28 | 2.94 | 14.28 | 10 | 10.83 |
| `behind` as % of the Pi's reply wall | 9 | 64.1 | 70.1 | 70.1 | 26.2 | 70.1 | 10 | 64.1 |
| Tier A tok/s while TTS runs | 9 | 6.93 | 12.87 | 12.87 | 3.36 | 12.87 | 10 | 6.93 |
| prompt tokens per turn | 9 | 22355 | 28753 | 28753 | 16086 | 28753 | 10 | 23958 |
| cached tokens per turn | 9 | 21952 | 28224 | 28224 | 15680 | 28224 | 10 | 23520 |
| **uncached tokens per turn** (sum over requests) | 9 | 418 | 529 | 529 | 385 | 529 | 10 | 422 |
| **uncached tokens per request** | 9 | 219.0 | 529.0 | 529.0 | 196.5 | 529.0 | 10 | 243.0 |
| recall hits | 9 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 9 | 15.405 | 27.229 | 27.229 | 7.201 | 27.229 | 10 | 17.171 |
| recall query ms | 9 | 6.737 | 9.422 | 9.422 | 5.210 | 9.422 | 10 | 6.810 |
| **recall total ms** | 9 | 22.420 | 36.651 | 36.651 | 12.411 | 36.651 | 10 | 23.007 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 28 | 61 | 61 | 5 | 61 | 10 | 28 |
| hold s | 9 | 0.505 | 0.853 | 0.853 | 0.000 | 0.853 | 10 | 0.506 |
| continuation prompt tokens | 6 | 22355 | 28711 | 28711 | 17666 | 28711 | 7 | 22355 |

- **underruns**: 8 over the 9 clean turns; 11 over all 10 joined turns (per turn: [1, 1, 1, 1, 1, 0, 1, 3, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 196.5, max 529.0, budget 500; requests over budget: [10]
- **uncached tokens per turn (all requests)**: min 385, max 529
- **cached tokens**: [15680, 17248, 18816, 20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 46.311 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

# t21b7: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r6fad46ab2ba2` | y | 0.376 | 0.867 | 1.334 | 1.928 | 0.594 | 21.11 | 1 | 70.8 | 9.31 | 19252 | 18816 | 436 |
| 2 | `r548db2b200eb` | **n** | - | - | - | - | 0.618 | - | 3 | 85.2 | 8.18 | 20827 | 20384 | 443 |
| 3 | `r4733c75f5116` | y | 0.402 | 6.927 | 7.431 | 11.349 | 3.918 | 48.26 | 0 | 37.2 | 4.16 | 25470 | 25088 | 382 |
| 4 | `rdf40f70ecf4f` | **n** | - | - | 0.089 | 4.181 | 4.092 | 29.00 | 1 | 14.4 | 3.77 | 25507 | 25088 | 419 |
| 5 | `r5a905b46cb30` | y | 0.372 | 1.372 | 2.844 | 3.436 | 0.592 | 33.77 | 1 | 54.6 | 8.78 | 28665 | 28224 | 441 |
| 6 | `r38a157971706` | y | 0.399 | 2.347 | 3.939 | 4.552 | 0.612 | 26.31 | 1 | 67.7 | 7.82 | 28866 | 28224 | 642 |
| 7 | `r81ce5c5821d1` | y | 0.399 | 1.491 | 2.968 | 3.554 | 0.586 | 23.78 | 0 | 67.9 | 8.13 | 28949 | 28224 | 725 |
| 8 | `r221de921c9de` | **n** | - | - | 1.280 | 2.634 | 1.354 | 42.04 | 0 | 23.9 | 7.47 | 29326 | 28224 | 1102 |
| 9 | `r8c102c34e05f` | y | 0.376 | 1.516 | 2.995 | 3.584 | 0.589 | 32.60 | 0 | 44.0 | 8.60 | 29468 | 28224 | 1244 |
| 10 | `raa1d946ca33e` | y | 0.405 | 1.595 | 3.283 | 3.872 | 0.589 | 51.18 | - | - | 3.74 | 29902 | 29792 | 110 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r6fad46ab2ba2` | 2 | 19252 | 18816 | 436 | 218.0 | **y** | 7 | 8.775 | 5.511 | 14.286 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r548db2b200eb` | 2 | 20827 | 20384 | 443 | 221.5 | **y** | 7 | 8.298 | 5.633 | 13.931 | 511 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r4733c75f5116` | 1 | 25470 | 25088 | 382 | 382.0 | **y** | 6 | 16.128 | 4.277 | 20.405 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rdf40f70ecf4f` | 2 | 25507 | 25088 | 419 | 209.5 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r5a905b46cb30` | 2 | 28665 | 28224 | 441 | 220.5 | **y** | 7 | 26.619 | 12.556 | 39.175 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r38a157971706` | 2 | 28866 | 28224 | 642 | 321.0 | **y** | 7 | 26.989 | 13.437 | 40.426 | 585 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r81ce5c5821d1` | 2 | 28949 | 28224 | 725 | 362.5 | **y** | 7 | 24.357 | 9.808 | 34.165 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r221de921c9de` | 2 | 29326 | 28224 | 1102 | 551.0 | **n** | 7 | 25.772 | 12.366 | 38.138 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r8c102c34e05f` | 2 | 29468 | 28224 | 1244 | 622.0 | **n** | 7 | 25.031 | 11.291 | 36.322 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `raa1d946ca33e` | 2 | 29902 | 29792 | 110 | 55.0 | **y** | 7 | 27.918 | 13.197 | 41.115 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r6fad46ab2ba2` | first_clause_hold | 2 | 20 | 0.594 | 0.505 | audio_sent | 19252 |
| 2 | `r548db2b200eb` | first_clause_hold | 2 | 61 | 0.618 | 0.528 | audio_sent | 20827 |
| 3 | `r4733c75f5116` | first_clause_hold | 1 | 0 | 3.918 | 0.000 | - | - |
| 4 | `rdf40f70ecf4f` | first_clause_hold | 2 | 26 | 4.092 | 3.908 | audio_sent | 25507 |
| 5 | `r5a905b46cb30` | first_clause_hold | 2 | 72 | 0.592 | 0.498 | audio_sent | 28665 |
| 6 | `r38a157971706` | first_clause_hold | 2 | 75 | 0.612 | 0.521 | audio_sent | 28866 |
| 7 | `r81ce5c5821d1` | first_clause_hold | 2 | 56 | 0.586 | 0.838 | audio_sent | 28949 |
| 8 | `r221de921c9de` | first_clause_hold | 2 | 75 | 1.354 | 1.262 | audio_sent | 29326 |
| 9 | `r8c102c34e05f` | first_clause_hold | 2 | 65 | 0.589 | 0.494 | audio_sent | 29468 |
| 10 | `raa1d946ca33e` | first_clause_hold | 2 | 75 | 0.589 | 0.496 | audio_sent | 29626 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.399 | 0.405 | 0.405 | 0.372 | 0.405 | 7 | 0.399 |
| send -> first delta (TTFT) | 7 | 1.516 | 6.927 | 6.927 | 0.867 | 6.927 | 7 | 1.516 |
| eos -> first TTS request | 7 | 2.995 | 7.431 | 7.431 | 1.334 | 7.431 | 9 | 2.968 |
| eos -> first audio sent | 7 | 3.584 | 11.349 | 11.349 | 1.928 | 11.349 | 9 | 3.584 |
| first clause -> first audio | 7 | 0.592 | 3.918 | 3.918 | 0.586 | 3.918 | 10 | 0.612 |
| total (eos -> audio.end) | 7 | 32.60 | 51.18 | 51.18 | 21.11 | 51.18 | 9 | 32.60 |
| `behind` as % of the Pi's reply wall | 6 | 67.7 | 70.8 | 70.8 | 37.2 | 70.8 | 9 | 54.6 |
| Tier A tok/s while TTS runs | 7 | 8.13 | 9.31 | 9.31 | 3.74 | 9.31 | 10 | 8.13 |
| prompt tokens per turn | 7 | 28866 | 29902 | 29902 | 19252 | 29902 | 10 | 28866 |
| cached tokens per turn | 7 | 28224 | 29792 | 29792 | 18816 | 29792 | 10 | 28224 |
| **uncached tokens per turn** (sum over requests) | 7 | 441 | 1244 | 1244 | 110 | 1244 | 10 | 443 |
| **uncached tokens per request** | 7 | 321.0 | 622.0 | 622.0 | 55.0 | 622.0 | 10 | 321.0 |
| recall hits | 7 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 7 | 25.031 | 27.918 | 27.918 | 8.775 | 27.918 | 10 | 25.031 |
| recall query ms | 7 | 11.291 | 13.437 | 13.437 | 4.277 | 13.437 | 10 | 11.291 |
| **recall total ms** | 7 | 36.322 | 41.115 | 41.115 | 14.286 | 41.115 | 10 | 36.322 |
| requests per turn | 7 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 7 | 65 | 75 | 75 | 0 | 75 | 10 | 65 |
| hold s | 7 | 0.498 | 0.838 | 0.838 | 0.000 | 0.838 | 10 | 0.521 |
| continuation prompt tokens | 6 | 28949 | 29626 | 29626 | 19252 | 29626 | 9 | 28866 |

- **underruns**: 3 over the 6 clean turns; 7 over all 9 joined turns (per turn: [1, 3, 0, 1, 1, 1, 0, 0, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 55.0, max 622.0, budget 500; requests over budget: [8, 9]
- **uncached tokens per turn (all requests)**: min 110, max 1244
- **cached tokens**: [18816, 20384, 25088, 28224, 29792] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 41.115 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

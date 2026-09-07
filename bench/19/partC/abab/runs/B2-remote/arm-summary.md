# B2-remote: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rf20bc7db3e65` | y | 0.376 | 0.319 | 1.407 | 2.002 | 0.595 | 3.73 | 0 | 37.5 | 0.63 | 17658 | 17248 | 410 |
| 2 | `r325f72daf59f` | y | 0.374 | 0.956 | 1.870 | 2.456 | 0.587 | 40.40 | 0 | 68.5 | 9.77 | 19238 | 18816 | 422 |
| 3 | `rbf3b84364764` | y | 0.403 | 0.955 | 1.541 | 2.133 | 0.592 | 22.40 | 1 | 74.8 | 9.08 | 20820 | 20384 | 436 |
| 4 | `rc67b9392d2e8` | y | 0.371 | 0.963 | 1.603 | 2.210 | 0.607 | 46.60 | 2 | 70.3 | 10.08 | 22371 | 21952 | 419 |
| 5 | `r821d916b6224` | y | 0.378 | 0.979 | 3.084 | 3.684 | 0.600 | 26.78 | 0 | 67.3 | 7.82 | 23940 | 23520 | 420 |
| 6 | `r7c2f4624c8ec` | y | 0.399 | 15.629 | 17.315 | 17.935 | 0.619 | 51.79 | 0 | 67.4 | 11.01 | 25709 | 25088 | 621 |
| 7 | `r2fff12ba5654` | y | 0.397 | 0.866 | 2.180 | 2.771 | 0.592 | 25.40 | 0 | 68.5 | 8.57 | 27053 | 26656 | 397 |
| 8 | `r38a320fd83b9` | **n** | - | - | 0.815 | 4.709 | 3.893 | 26.27 | 0 | 28.5 | 4.97 | 28753 | 28224 | 529 |
| 9 | `r09e86727a113` | y | 0.403 | 0.471 | 1.868 | 2.456 | 0.589 | 52.58 | 1 | 59.0 | 9.92 | 28839 | 28224 | 615 |
| 10 | `r771554c05b1f` | y | 0.403 | 14.155 | 15.992 | 16.588 | 0.596 | 49.87 | 0 | 67.3 | 10.72 | 29265 | 28224 | 1041 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rf20bc7db3e65` | 2 | 17658 | 17248 | 410 | 205.0 | **y** | 7 | 17.010 | 3.057 | 20.067 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r325f72daf59f` | 2 | 19238 | 18816 | 422 | 211.0 | **y** | 7 | 16.435 | 6.351 | 22.786 | 580 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rbf3b84364764` | 2 | 20820 | 20384 | 436 | 218.0 | **y** | 7 | 9.157 | 4.309 | 13.466 | 620 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rc67b9392d2e8` | 2 | 22371 | 21952 | 419 | 209.5 | **y** | 7 | 7.782 | 3.324 | 11.106 | 540 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r821d916b6224` | 2 | 23940 | 23520 | 420 | 210.0 | **y** | 7 | 17.047 | 4.469 | 21.516 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r7c2f4624c8ec` | 1 | 25709 | 25088 | 621 | 621.0 | **n** | 7 | 7.868 | 6.894 | 14.762 | 587 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r2fff12ba5654` | 2 | 27053 | 26656 | 397 | 198.5 | **y** | 7 | 10.643 | 5.489 | 16.132 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r38a320fd83b9` | 2 | 28753 | 28224 | 529 | 264.5 | **y** | 7 | 30.899 | 8.918 | 39.817 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r09e86727a113` | 2 | 28839 | 28224 | 615 | 307.5 | **y** | 7 | 9.649 | 4.371 | 14.020 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r771554c05b1f` | 1 | 29265 | 28224 | 1041 | 1041.0 | **n** | 7 | 34.983 | 12.494 | 47.477 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `rf20bc7db3e65` | first_clause_hold | 2 | 28 | 0.595 | 0.504 | audio_sent | 17658 |
| 2 | `r325f72daf59f` | first_clause_hold | 2 | 46 | 0.587 | 0.496 | audio_sent | 19238 |
| 3 | `rbf3b84364764` | first_clause_hold | 2 | 27 | 0.592 | 0.499 | audio_sent | 20820 |
| 4 | `rc67b9392d2e8` | first_clause_hold | 2 | 28 | 0.607 | 0.516 | audio_sent | 22371 |
| 5 | `r821d916b6224` | first_clause_hold | 2 | 89 | 0.600 | 0.413 | audio_sent | 23940 |
| 6 | `r7c2f4624c8ec` | first_clause_hold | 1 | 0 | 0.619 | 0.000 | - | - |
| 7 | `r2fff12ba5654` | first_clause_hold | 2 | 64 | 0.592 | 0.500 | audio_sent | 27053 |
| 8 | `r38a320fd83b9` | first_clause_hold | 2 | 39 | 3.893 | 3.803 | audio_sent | 28753 |
| 9 | `r09e86727a113` | first_clause_hold | 2 | 67 | 0.589 | 0.496 | audio_sent | 28839 |
| 10 | `r771554c05b1f` | first_clause_hold | 1 | 0 | 0.596 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.397 | 0.403 | 0.403 | 0.371 | 0.403 | 9 | 0.397 |
| send -> first delta (TTFT) | 9 | 0.956 | 15.629 | 15.629 | 0.319 | 15.629 | 9 | 0.956 |
| eos -> first TTS request | 9 | 1.870 | 17.315 | 17.315 | 1.407 | 17.315 | 10 | 1.870 |
| eos -> first audio sent | 9 | 2.456 | 17.935 | 17.935 | 2.002 | 17.935 | 10 | 2.771 |
| first clause -> first audio | 9 | 0.595 | 0.619 | 0.619 | 0.587 | 0.619 | 10 | 0.596 |
| total (eos -> audio.end) | 9 | 40.40 | 52.58 | 52.58 | 3.73 | 52.58 | 10 | 40.40 |
| `behind` as % of the Pi's reply wall | 9 | 67.4 | 74.8 | 74.8 | 37.5 | 74.8 | 10 | 67.4 |
| Tier A tok/s while TTS runs | 9 | 9.77 | 11.01 | 11.01 | 0.63 | 11.01 | 10 | 9.77 |
| prompt tokens per turn | 9 | 23940 | 29265 | 29265 | 17658 | 29265 | 10 | 25709 |
| cached tokens per turn | 9 | 23520 | 28224 | 28224 | 17248 | 28224 | 10 | 25088 |
| **uncached tokens per turn** (sum over requests) | 9 | 422 | 1041 | 1041 | 397 | 1041 | 10 | 436 |
| **uncached tokens per request** | 9 | 211.0 | 1041.0 | 1041.0 | 198.5 | 1041.0 | 10 | 218.0 |
| recall hits | 9 | 7 | 7 | 7 | 7 | 7 | 10 | 7 |
| recall embed ms | 9 | 10.643 | 34.983 | 34.983 | 7.782 | 34.983 | 10 | 16.435 |
| recall query ms | 9 | 4.469 | 12.494 | 12.494 | 3.057 | 12.494 | 10 | 5.489 |
| **recall total ms** | 9 | 16.132 | 47.477 | 47.477 | 11.106 | 47.477 | 10 | 20.067 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 28 | 89 | 89 | 0 | 89 | 10 | 39 |
| hold s | 9 | 0.496 | 0.516 | 0.516 | 0.000 | 0.516 | 10 | 0.499 |
| continuation prompt tokens | 7 | 22371 | 28839 | 28839 | 17658 | 28839 | 8 | 22371 |

- **underruns**: 4 over the 9 clean turns; 4 over all 10 joined turns (per turn: [0, 0, 1, 2, 0, 0, 0, 0, 1, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 198.5, max 1041.0, budget 500; requests over budget: [6, 10]
- **uncached tokens per turn (all requests)**: min 397, max 1041
- **cached tokens**: [17248, 18816, 20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 47.477 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

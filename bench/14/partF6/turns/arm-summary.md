# f6-abort: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r23563ae796a9` | y | 0.419 | 3.847 | - | - | - | - | - | - | 1.61 | 28782 | 28224 | 558 |
| 2 | `r2a4a8f575c20` | **n** | - | - | - | - | - | - | - | - | - | - | - | - |
| 3 | `rdebe0b040eae` | **n** | - | - | 1.451 | 9.125 | 7.673 | 16.62 | 4 | 16.3 | 1.42 | 29041 | 28224 | 817 |
| 4 | `reeab87404bd2` | **n** | - | - | - | - | 0.930 | - | - | - | 6.79 | 28805 | 28224 | 581 |
| 5 | `r0abf8c0de232` | y | 0.488 | 9.870 | 11.652 | 24.684 | 13.032 | 38.02 | 0 | 0.0 | 3.38 | 29181 | 28224 | 957 |
| 6 | `r5710442388b7` | y | 0.478 | 8.180 | 9.699 | 11.665 | 1.966 | 25.19 | 3 | 0.0 | 3.11 | 29374 | 28224 | 1150 |
| 7 | `r8ca57ee6d17e` | **n** | - | - | - | - | - | - | - | - | 1.74 | 29475 | 28224 | 1251 |
| 8 | `rc90f8a41b6f4` | **n** | - | - | 3.081 | 4.939 | 1.859 | 31.34 | 5 | 12.5 | 3.70 | 29664 | 28224 | 1440 |
| 9 | `re76effab96b1` | **n** | - | - | - | - | 0.918 | - | - | - | - | - | - | - |
| 10 | `reb348eb3caf8` | **n** | - | - | 1.713 | 2.635 | 0.923 | 26.75 | - | - | - | - | - | - |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r23563ae796a9` | 2 | 28782 | 28224 | 558 | 279.0 | **y** | 7 | 19.553 | 6.325 | 25.878 | 525 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r2a4a8f575c20` | 1 | - | - | - | - | - | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rdebe0b040eae` | 2 | 29041 | 28224 | 817 | 408.5 | **y** | 5 | 28.773 | 10.567 | 39.340 | 454 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `reeab87404bd2` | 2 | 28805 | 28224 | 581 | 290.5 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r0abf8c0de232` | 2 | 29181 | 28224 | 957 | 478.5 | **y** | 7 | 23.543 | 6.287 | 29.830 | 546 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r5710442388b7` | 2 | 29374 | 28224 | 1150 | 575.0 | **n** | 7 | 27.738 | 8.309 | 36.047 | 585 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r8ca57ee6d17e` | 2 | 29475 | 28224 | 1251 | 625.5 | **n** | 6 | 23.370 | 5.747 | 29.117 | 430 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rc90f8a41b6f4` | 2 | 29664 | 28224 | 1440 | 720.0 | **n** | 7 | 29.356 | 8.327 | 37.683 | 527 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `re76effab96b1` | 2 | - | - | - | - | - | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `reb348eb3caf8` | 1 | - | - | - | - | - | - | - | - | - | - | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r23563ae796a9` | first_clause_hold | 2 | 36 | - | 4.000 | cap | 28782 |
| 2 | `r2a4a8f575c20` | first_clause_hold | 1 | 44 | - | 2.860 | cap | - |
| 3 | `rdebe0b040eae` | first_clause_hold | 2 | 36 | 7.673 | 4.001 | cap | 29041 |
| 4 | `reeab87404bd2` | first_clause_hold | 2 | 20 | 0.930 | 0.819 | audio_sent | 28805 |
| 5 | `r0abf8c0de232` | first_clause_hold | 2 | 49 | 13.032 | 4.002 | cap | 29181 |
| 6 | `r5710442388b7` | first_clause_hold | 2 | 73 | 1.966 | 1.853 | audio_sent | 29374 |
| 7 | `r8ca57ee6d17e` | first_clause_hold | 2 | 44 | - | 4.001 | cap | 29475 |
| 8 | `rc90f8a41b6f4` | first_clause_hold | 2 | 58 | 1.859 | 1.642 | audio_sent | 29664 |
| 9 | `re76effab96b1` | first_clause_hold | 2 | 30 | 0.918 | 0.805 | audio_sent | - |
| 10 | `reb348eb3caf8` | - | - | - | 0.923 | - | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 3 | 0.478 | 0.488 | 0.488 | 0.419 | 0.488 | 3 | 0.478 |
| send -> first delta (TTFT) | 3 | 8.180 | 9.870 | 9.870 | 3.847 | 9.870 | 3 | 8.180 |
| eos -> first TTS request | 2 | 11.652 | 11.652 | 11.652 | 9.699 | 11.652 | 5 | 3.081 |
| eos -> first audio sent | 2 | 24.684 | 24.684 | 24.684 | 11.665 | 24.684 | 5 | 9.125 |
| first clause -> first audio | 2 | 13.032 | 13.032 | 13.032 | 1.966 | 13.032 | 7 | 1.859 |
| total (eos -> audio.end) | 2 | 38.02 | 38.02 | 38.02 | 25.19 | 38.02 | 5 | 26.75 |
| `behind` as % of the Pi's reply wall | 2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4 | 0.0 |
| Tier A tok/s while TTS runs | 3 | 3.11 | 3.38 | 3.38 | 1.61 | 3.38 | 7 | 3.11 |
| prompt tokens per turn | 3 | 29181 | 29374 | 29374 | 28782 | 29374 | 7 | 29181 |
| cached tokens per turn | 3 | 28224 | 28224 | 28224 | 28224 | 28224 | 7 | 28224 |
| **uncached tokens per turn** (sum over requests) | 3 | 957 | 1150 | 1150 | 558 | 1150 | 7 | 957 |
| **uncached tokens per request** | 3 | 478.5 | 575.0 | 575.0 | 279.0 | 575.0 | 7 | 478.5 |
| recall hits | 3 | 7 | 7 | 7 | 7 | 7 | 9 | 6 |
| recall embed ms | 3 | 23.543 | 27.738 | 27.738 | 19.553 | 27.738 | 9 | 23.370 |
| recall query ms | 3 | 6.325 | 8.309 | 8.309 | 6.287 | 8.309 | 9 | 6.287 |
| **recall total ms** | 3 | 29.830 | 36.047 | 36.047 | 25.878 | 36.047 | 9 | 29.117 |
| requests per turn | 3 | 2 | 2 | 2 | 2 | 2 | 9 | 2 |
| first clause chars | 3 | 49 | 73 | 73 | 36 | 73 | 9 | 44 |
| hold s | 3 | 4.000 | 4.002 | 4.002 | 1.853 | 4.002 | 9 | 2.860 |
| continuation prompt tokens | 3 | 29181 | 29374 | 29374 | 28782 | 29374 | 7 | 29181 |

- **underruns**: 3 over the 2 clean turns; 12 over all 4 joined turns (per turn: [4, 0, 3, 5])
- **turns that finished**: 7 of 10 (states: ['FINAL', 'ABORTED', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'ABORTED', None])
- **uncached tokens per request**: min 279.0, max 720.0, budget 500; requests over budget: [6, 7, 8]
- **uncached tokens per turn (all requests)**: min 558, max 1440
- **cached tokens**: [28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 9 rows, max total 39.340 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo', 'presence:present rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

# t21b6: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r4c7bb4c25bbe` | y | 0.400 | 0.852 | 1.519 | 2.107 | 0.588 | 17.85 | 2 | 71.5 | 8.63 | 17664 | 17248 | 416 |
| 2 | `r713425735dcb` | **n** | - | - | 1.171 | 2.605 | 1.434 | 27.27 | 1 | 22.3 | 6.45 | 19398 | 18816 | 582 |
| 3 | `rded199ef38ab` | y | 0.403 | 0.977 | 2.285 | 2.875 | 0.590 | 26.85 | 1 | 47.8 | 8.79 | 22400 | 21952 | 448 |
| 4 | `r8fc5ad1b399b` | **n** | - | - | - | - | 0.249 | - | 1 | 0.0 | 1.75 | 23735 | 23520 | 215 |
| 5 | `rca8491f2c27b` | y | 0.374 | 2.375 | 3.845 | 4.467 | 0.621 | 34.79 | 2 | 68.2 | 8.81 | 27075 | 26656 | 419 |
| 6 | `r1ab97f59c82c` | y | 0.402 | 1.403 | 2.812 | 3.401 | 0.589 | 24.93 | 0 | 69.2 | 8.10 | 28670 | 28224 | 446 |
| 7 | `reee21b623195` | y | 0.404 | 2.271 | 4.045 | 4.648 | 0.602 | 20.60 | 1 | 65.9 | 5.82 | 28766 | 28224 | 542 |
| 8 | `r41f794515a45` | **n** | - | - | 1.098 | 2.362 | 1.264 | 36.80 | 1 | 27.6 | 7.13 | 29050 | 28224 | 826 |
| 9 | `r8ffbf081e171` | y | 0.371 | 1.665 | 2.860 | 3.458 | 0.598 | 32.93 | 1 | 49.2 | 8.86 | 29169 | 28224 | 945 |
| 10 | `r9b8165058bff` | y | 0.404 | 1.555 | 3.042 | 3.658 | 0.616 | 22.16 | - | - | 7.93 | 29333 | 28224 | 1109 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r4c7bb4c25bbe` | 2 | 17664 | 17248 | 416 | 208.0 | **y** | 7 | 15.353 | 3.117 | 18.470 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r713425735dcb` | 2 | 19398 | 18816 | 582 | 291.0 | **y** | 7 | 31.118 | 8.607 | 39.725 | 532 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rded199ef38ab` | 2 | 22400 | 21952 | 448 | 224.0 | **y** | 7 | 9.524 | 6.719 | 16.243 | 620 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r8fc5ad1b399b` | 2 | 23735 | 23520 | 215 | 107.5 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rca8491f2c27b` | 2 | 27075 | 26656 | 419 | 209.5 | **y** | 7 | 26.180 | 9.047 | 35.227 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r1ab97f59c82c` | 2 | 28670 | 28224 | 446 | 223.0 | **y** | 7 | 31.879 | 12.434 | 44.313 | 585 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `reee21b623195` | 2 | 28766 | 28224 | 542 | 271.0 | **y** | 7 | 23.088 | 10.063 | 33.151 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r41f794515a45` | 2 | 29050 | 28224 | 826 | 413.0 | **y** | 7 | 31.950 | 12.185 | 44.135 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r8ffbf081e171` | 2 | 29169 | 28224 | 945 | 472.5 | **y** | 7 | 30.911 | 10.778 | 41.689 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r9b8165058bff` | 2 | 29333 | 28224 | 1109 | 554.5 | **n** | 7 | 22.608 | 10.283 | 32.891 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r4c7bb4c25bbe` | first_clause_hold | 2 | 26 | 0.588 | 0.497 | audio_sent | 17664 |
| 2 | `r713425735dcb` | first_clause_hold | 2 | 72 | 1.434 | 1.343 | audio_sent | 19398 |
| 3 | `rded199ef38ab` | first_clause_hold | 2 | 71 | 0.590 | 0.498 | audio_sent | 22400 |
| 4 | `r8fc5ad1b399b` | first_clause_hold | 2 | 28 | 0.249 | 0.030 | audio_sent | 23735 |
| 5 | `rca8491f2c27b` | first_clause_hold | 2 | 72 | 0.621 | 0.527 | audio_sent | 27075 |
| 6 | `r1ab97f59c82c` | first_clause_hold | 2 | 80 | 0.589 | 0.499 | audio_sent | 28670 |
| 7 | `reee21b623195` | first_clause_hold | 2 | 123 | 0.602 | 0.000 | audio_sent | 28766 |
| 8 | `r41f794515a45` | first_clause_hold | 2 | 67 | 1.264 | 1.171 | audio_sent | 29050 |
| 9 | `r8ffbf081e171` | first_clause_hold | 2 | 57 | 0.598 | 0.504 | audio_sent | 29169 |
| 10 | `r9b8165058bff` | first_clause_hold | 2 | 51 | 0.616 | 0.868 | audio_sent | 29333 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.402 | 0.404 | 0.404 | 0.371 | 0.404 | 7 | 0.402 |
| send -> first delta (TTFT) | 7 | 1.555 | 2.375 | 2.375 | 0.852 | 2.375 | 7 | 1.555 |
| eos -> first TTS request | 7 | 2.860 | 4.045 | 4.045 | 1.519 | 4.045 | 9 | 2.812 |
| eos -> first audio sent | 7 | 3.458 | 4.648 | 4.648 | 2.107 | 4.648 | 9 | 3.401 |
| first clause -> first audio | 7 | 0.598 | 0.621 | 0.621 | 0.588 | 0.621 | 10 | 0.602 |
| total (eos -> audio.end) | 7 | 24.93 | 34.79 | 34.79 | 17.85 | 34.79 | 9 | 26.85 |
| `behind` as % of the Pi's reply wall | 6 | 68.2 | 71.5 | 71.5 | 47.8 | 71.5 | 9 | 49.2 |
| Tier A tok/s while TTS runs | 7 | 8.63 | 8.86 | 8.86 | 5.82 | 8.86 | 10 | 8.10 |
| prompt tokens per turn | 7 | 28670 | 29333 | 29333 | 17664 | 29333 | 10 | 28670 |
| cached tokens per turn | 7 | 28224 | 28224 | 28224 | 17248 | 28224 | 10 | 28224 |
| **uncached tokens per turn** (sum over requests) | 7 | 448 | 1109 | 1109 | 416 | 1109 | 10 | 542 |
| **uncached tokens per request** | 7 | 224.0 | 554.5 | 554.5 | 208.0 | 554.5 | 10 | 271.0 |
| recall hits | 7 | 7 | 7 | 7 | 7 | 7 | 10 | 7 |
| recall embed ms | 7 | 23.088 | 31.879 | 31.879 | 9.524 | 31.879 | 10 | 26.180 |
| recall query ms | 7 | 10.063 | 12.434 | 12.434 | 3.117 | 12.434 | 10 | 10.063 |
| **recall total ms** | 7 | 33.151 | 44.313 | 44.313 | 16.243 | 44.313 | 10 | 35.227 |
| requests per turn | 7 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 7 | 71 | 123 | 123 | 26 | 123 | 10 | 71 |
| hold s | 7 | 0.499 | 0.868 | 0.868 | 0.000 | 0.868 | 10 | 0.504 |
| continuation prompt tokens | 7 | 28670 | 29333 | 29333 | 17664 | 29333 | 10 | 28670 |

- **underruns**: 7 over the 6 clean turns; 10 over all 9 joined turns (per turn: [2, 1, 1, 1, 2, 0, 1, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 107.5, max 554.5, budget 500; requests over budget: [10]
- **uncached tokens per turn (all requests)**: min 215, max 1109
- **cached tokens**: [17248, 18816, 21952, 23520, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 44.313 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

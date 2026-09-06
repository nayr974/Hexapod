# appraiser-on: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2e91faa4fca4` | y | 0.434 | 4.019 | 5.571 | 10.309 | 4.739 | 29.42 | 3 | 73.5 | 0.87 | 32054 | 31360 | 694 |
| 2 | `r982b40944573` | **n** | - | - | 0.992 | 13.563 | 12.571 | 38.64 | 1 | 34.7 | 1.01 | 32163 | 31360 | 803 |
| 3 | `rbb235b0787c5` | y | 0.426 | 1.791 | 5.441 | 10.133 | 4.693 | 41.98 | 4 | 77.0 | 1.93 | 32241 | 31360 | 881 |
| 4 | `rbd1f78b35e7f` | **n** | - | - | - | - | 0.916 | - | 1 | 81.5 | 0.73 | 32081 | 31360 | 721 |
| 5 | `r5cb4d200ea14` | y | 0.407 | 2.964 | 5.095 | 12.899 | 7.805 | 40.69 | 3 | 71.5 | 2.07 | 32353 | 31360 | 993 |
| 6 | `rbad73c985faa` | y | 0.408 | 2.001 | 3.328 | 7.673 | 4.345 | 27.64 | 2 | 68.4 | 2.69 | 33445 | 32928 | 517 |
| 7 | `r0ab3669bbbe2` | y | 0.396 | 2.809 | 4.623 | 6.453 | 1.830 | 34.29 | 6 | 85.5 | 2.70 | 33496 | 32928 | 568 |
| 8 | `r1e9d066abdf3` | **n** | - | - | 1.727 | 7.663 | 5.936 | 42.39 | 1 | 36.3 | 1.64 | 33642 | 32928 | 714 |
| 9 | `ra7260cb18f1a` | y | 0.418 | 4.042 | 4.999 | 9.753 | 4.754 | 40.75 | 4 | 81.7 | 2.65 | 33714 | 32928 | 786 |
| 10 | `r18201769a073` | y | 0.396 | 1.919 | 4.044 | 5.120 | 1.076 | 27.99 | 8 | 85.1 | 1.54 | 33793 | 32928 | 865 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2e91faa4fca4` | 2 | 32054 | 31360 | 694 | 347.0 | **y** | 5 | 22.121 | 5.214 | 27.335 | 462 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r982b40944573` | 2 | 32163 | 31360 | 803 | 401.5 | **y** | 5 | 31.512 | 5.238 | 36.750 | 472 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rbb235b0787c5` | 2 | 32241 | 31360 | 881 | 440.5 | **y** | 7 | 24.306 | 6.216 | 30.522 | 622 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rbd1f78b35e7f` | 2 | 32081 | 31360 | 721 | 360.5 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r5cb4d200ea14` | 2 | 32353 | 31360 | 993 | 496.5 | **y** | 7 | 25.918 | 4.514 | 30.432 | 546 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rbad73c985faa` | 2 | 33445 | 32928 | 517 | 258.5 | **y** | 6 | 27.342 | 6.544 | 33.886 | 555 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r0ab3669bbbe2` | 2 | 33496 | 32928 | 568 | 284.0 | **y** | 7 | 7.914 | 2.454 | 10.368 | 486 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r1e9d066abdf3` | 2 | 33642 | 32928 | 714 | 357.0 | **y** | 7 | 26.061 | 6.683 | 32.744 | 529 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `ra7260cb18f1a` | 2 | 33714 | 32928 | 786 | 393.0 | **y** | 7 | 19.072 | 5.703 | 24.775 | 625 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r18201769a073` | 2 | 33793 | 32928 | 865 | 432.5 | **y** | 6 | 10.686 | 5.137 | 15.823 | 558 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r2e91faa4fca4` | first_clause_hold | 2 | 44 | 4.739 | 4.001 | cap | 32054 |
| 2 | `r982b40944573` | first_clause_hold | 2 | 54 | 12.571 | 4.002 | cap | 32163 |
| 3 | `rbb235b0787c5` | first_clause_hold | 2 | 67 | 4.693 | 4.001 | cap | 32241 |
| 4 | `rbd1f78b35e7f` | first_clause_hold | 2 | 45 | 0.916 | 0.801 | audio_sent | 32081 |
| 5 | `r5cb4d200ea14` | first_clause_hold | 2 | 72 | 7.805 | 4.000 | cap | 32353 |
| 6 | `rbad73c985faa` | first_clause_hold | 2 | 47 | 4.345 | 4.001 | cap | 33445 |
| 7 | `r0ab3669bbbe2` | first_clause_hold | 2 | 81 | 1.830 | 1.610 | audio_sent | 33496 |
| 8 | `r1e9d066abdf3` | first_clause_hold | 2 | 52 | 5.936 | 4.000 | cap | 33642 |
| 9 | `ra7260cb18f1a` | first_clause_hold | 2 | 55 | 4.754 | 4.001 | cap | 33714 |
| 10 | `r18201769a073` | first_clause_hold | 2 | 80 | 1.076 | 0.856 | audio_sent | 33793 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.408 | 0.434 | 0.434 | 0.396 | 0.434 | 7 | 0.408 |
| send -> first delta (TTFT) | 7 | 2.809 | 4.042 | 4.042 | 1.791 | 4.042 | 7 | 2.809 |
| eos -> first TTS request | 7 | 4.999 | 5.571 | 5.571 | 3.328 | 5.571 | 9 | 4.623 |
| eos -> first audio sent | 7 | 9.753 | 12.899 | 12.899 | 5.120 | 12.899 | 9 | 9.753 |
| first clause -> first audio | 7 | 4.693 | 7.805 | 7.805 | 1.076 | 7.805 | 10 | 4.739 |
| total (eos -> audio.end) | 7 | 34.29 | 41.98 | 41.98 | 27.64 | 41.98 | 9 | 38.64 |
| `behind` as % of the Pi's reply wall | 7 | 77.0 | 85.5 | 85.5 | 68.4 | 85.5 | 10 | 77.0 |
| Tier A tok/s while TTS runs | 7 | 2.07 | 2.70 | 2.70 | 0.87 | 2.70 | 10 | 1.93 |
| prompt tokens per turn | 7 | 33445 | 33793 | 33793 | 32054 | 33793 | 10 | 33445 |
| cached tokens per turn | 7 | 32928 | 32928 | 32928 | 31360 | 32928 | 10 | 32928 |
| **uncached tokens per turn** (sum over requests) | 7 | 786 | 993 | 993 | 517 | 993 | 10 | 786 |
| **uncached tokens per request** | 7 | 393.0 | 496.5 | 496.5 | 258.5 | 496.5 | 10 | 393.0 |
| recall hits | 7 | 7 | 7 | 7 | 5 | 7 | 10 | 7 |
| recall embed ms | 7 | 22.121 | 27.342 | 27.342 | 7.914 | 27.342 | 10 | 24.306 |
| recall query ms | 7 | 5.214 | 6.544 | 6.544 | 2.454 | 6.544 | 10 | 5.238 |
| **recall total ms** | 7 | 27.335 | 33.886 | 33.886 | 10.368 | 33.886 | 10 | 30.432 |
| requests per turn | 7 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 7 | 67 | 81 | 81 | 44 | 81 | 10 | 55 |
| hold s | 7 | 4.001 | 4.001 | 4.001 | 0.856 | 4.001 | 10 | 4.001 |
| continuation prompt tokens | 7 | 33445 | 33793 | 33793 | 32054 | 33793 | 10 | 33445 |

- **underruns**: 30 over the 7 clean turns; 33 over all 10 joined turns (per turn: [3, 1, 4, 1, 3, 2, 6, 1, 4, 8])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 258.5, max 496.5, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 517, max 993
- **cached tokens**: [31360, 32928] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 36.750 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo', 'presence:present rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

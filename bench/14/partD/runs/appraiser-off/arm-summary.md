# appraiser-off: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r7c53b85ae5ec` | y | 0.393 | 2.181 | 3.085 | 3.993 | 0.908 | 15.44 | 3 | 82.0 | 0.96 | 31266 | 29792 | 1474 |
| 2 | `rc4a12261772d` | **n** | - | - | 0.687 | 11.942 | 11.255 | 14.33 | 6 | 0.0 | 5.36 | 31357 | 29792 | 1565 |
| 3 | `r300a37b906d7` | y | 0.408 | 3.153 | 4.322 | 8.023 | 3.701 | 46.48 | 6 | 86.2 | 2.98 | 31432 | 31360 | 72 |
| 4 | `r1d6638b58a5d` | **n** | - | - | 0.934 | 8.466 | 7.532 | 44.05 | 0 | 0.0 | 1.18 | 31395 | 31360 | 35 |
| 5 | `r54474b8e3c53` | y | 0.403 | 4.260 | 5.836 | 7.704 | 1.867 | 13.07 | 2 | 27.2 | 2.67 | 31631 | 31360 | 271 |
| 6 | `r534bd6bfe0e8` | y | 0.397 | 3.095 | 4.897 | 8.594 | 3.697 | 35.96 | 7 | 80.1 | 2.33 | 31729 | 31360 | 369 |
| 7 | `rf5c353be4a45` | y | 0.369 | 2.643 | 3.521 | 4.440 | 0.919 | 37.24 | 5 | 91.9 | 4.08 | 31738 | 31360 | 378 |
| 8 | `rf0b177074830` | **n** | - | - | 0.883 | 5.951 | 5.069 | 41.13 | 0 | 41.4 | 2.12 | 31908 | 31360 | 548 |
| 9 | `rb3f94f5900f5` | y | 0.412 | 4.236 | 6.939 | 10.657 | 3.718 | 35.93 | 4 | 76.6 | 1.38 | 31990 | 31360 | 630 |
| 10 | `r7602a21e3ad3` | y | 0.393 | 1.331 | - | - | - | - | 0 | 0.0 | 11.24 | 32025 | 31360 | 665 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r7c53b85ae5ec` | 2 | 31266 | 29792 | 1474 | 737.0 | **n** | 5 | 13.983 | 3.890 | 17.873 | 462 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rc4a12261772d` | 1 | 31357 | 29792 | 1565 | 1565.0 | **n** | 5 | 26.412 | 4.890 | 31.302 | 472 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r300a37b906d7` | 2 | 31432 | 31360 | 72 | 36.0 | **y** | 7 | 26.040 | 7.316 | 33.356 | 622 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r1d6638b58a5d` | 2 | 31395 | 31360 | 35 | 17.5 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r54474b8e3c53` | 2 | 31631 | 31360 | 271 | 135.5 | **y** | 7 | 22.671 | 8.949 | 31.620 | 546 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r534bd6bfe0e8` | 2 | 31729 | 31360 | 369 | 184.5 | **y** | 6 | 23.202 | 8.884 | 32.086 | 555 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rf5c353be4a45` | 2 | 31738 | 31360 | 378 | 189.0 | **y** | 6 | 6.998 | 2.653 | 9.651 | 432 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rf0b177074830` | 2 | 31908 | 31360 | 548 | 274.0 | **y** | 7 | 21.530 | 6.095 | 27.625 | 529 | (hit) | `presence:present rest:awake floor:solo admission:queued` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rb3f94f5900f5` | 2 | 31990 | 31360 | 630 | 315.0 | **y** | 6 | 29.543 | 4.045 | 33.588 | 625 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r7602a21e3ad3` | 1 | 32025 | 31360 | 665 | 665.0 | **n** | 6 | 21.503 | 4.933 | 26.436 | 558 | (hit) | `presence:present rest:awake floor:solo` | `presence:present rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r7c53b85ae5ec` | first_clause_hold | 2 | 44 | 0.908 | 0.796 | audio_sent | 31266 |
| 2 | `rc4a12261772d` | first_clause_hold | 1 | 22 | 11.255 | 0.000 | - | - |
| 3 | `r300a37b906d7` | first_clause_hold | 2 | 75 | 3.701 | 3.579 | audio_sent | 31432 |
| 4 | `r1d6638b58a5d` | first_clause_hold | 2 | 53 | 7.532 | 4.000 | cap | 31395 |
| 5 | `r54474b8e3c53` | first_clause_hold | 2 | 70 | 1.867 | 2.120 | audio_sent | 31631 |
| 6 | `r534bd6bfe0e8` | first_clause_hold | 2 | 79 | 3.697 | 3.578 | audio_sent | 31729 |
| 7 | `rf5c353be4a45` | first_clause_hold | 2 | 53 | 0.919 | 0.802 | audio_sent | 31738 |
| 8 | `rf0b177074830` | first_clause_hold | 2 | 53 | 5.069 | 4.002 | cap | 31908 |
| 9 | `rb3f94f5900f5` | first_clause_hold | 2 | 95 | 3.718 | 3.595 | audio_sent | 31990 |
| 10 | `r7602a21e3ad3` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.397 | 0.412 | 0.412 | 0.369 | 0.412 | 7 | 0.397 |
| send -> first delta (TTFT) | 7 | 3.095 | 4.260 | 4.260 | 1.331 | 4.260 | 7 | 3.095 |
| eos -> first TTS request | 6 | 4.897 | 6.939 | 6.939 | 3.085 | 6.939 | 9 | 3.521 |
| eos -> first audio sent | 6 | 8.023 | 10.657 | 10.657 | 3.993 | 10.657 | 9 | 8.023 |
| first clause -> first audio | 6 | 3.697 | 3.718 | 3.718 | 0.908 | 3.718 | 9 | 3.701 |
| total (eos -> audio.end) | 6 | 35.96 | 46.48 | 46.48 | 13.07 | 46.48 | 9 | 35.96 |
| `behind` as % of the Pi's reply wall | 7 | 80.1 | 91.9 | 91.9 | 0.0 | 91.9 | 10 | 76.6 |
| Tier A tok/s while TTS runs | 7 | 2.67 | 11.24 | 11.24 | 0.96 | 11.24 | 10 | 2.67 |
| prompt tokens per turn | 7 | 31729 | 32025 | 32025 | 31266 | 32025 | 10 | 31729 |
| cached tokens per turn | 7 | 31360 | 31360 | 31360 | 29792 | 31360 | 10 | 31360 |
| **uncached tokens per turn** (sum over requests) | 7 | 378 | 1474 | 1474 | 72 | 1474 | 10 | 548 |
| **uncached tokens per request** | 7 | 189.0 | 737.0 | 737.0 | 36.0 | 737.0 | 10 | 274.0 |
| recall hits | 7 | 6 | 7 | 7 | 5 | 7 | 10 | 6 |
| recall embed ms | 7 | 22.671 | 29.543 | 29.543 | 6.998 | 29.543 | 10 | 22.671 |
| recall query ms | 7 | 4.933 | 8.949 | 8.949 | 2.653 | 8.949 | 10 | 4.933 |
| **recall total ms** | 7 | 31.620 | 33.588 | 33.588 | 9.651 | 33.588 | 10 | 31.302 |
| requests per turn | 7 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 7 | 70 | 95 | 95 | 0 | 95 | 10 | 53 |
| hold s | 7 | 2.120 | 3.595 | 3.595 | 0.000 | 3.595 | 10 | 3.578 |
| continuation prompt tokens | 6 | 31729 | 31990 | 31990 | 31266 | 31990 | 8 | 31631 |

- **underruns**: 27 over the 7 clean turns; 33 over all 10 joined turns (per turn: [3, 6, 6, 0, 2, 7, 5, 0, 4, 0])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 17.5, max 1565.0, budget 500; requests over budget: [1, 2, 10]
- **uncached tokens per turn (all requests)**: min 35, max 1565
- **cached tokens**: [29792, 31360] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 33.588 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:present rest:awake floor:solo']
- **runs.gate values**: ['presence:present rest:awake floor:solo', 'presence:present rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

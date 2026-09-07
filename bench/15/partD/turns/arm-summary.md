# d3-link-ten-turns-quiet: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r28ecf844c528` | y | 0.393 | 1.464 | 2.151 | 3.063 | 0.912 | 36.93 | 2 | 81.4 | 4.92 | 19229 | 18816 | 413 |
| 2 | `r9d5691a60848` | **n** | - | - | 4.067 | 5.767 | 1.700 | 46.91 | 2 | 0.0 | 3.80 | 20944 | 20384 | 560 |
| 3 | `rcb46f54e6ed3` | y | 0.479 | 13.937 | 16.097 | 18.869 | 2.773 | 50.59 | 3 | 66.9 | 4.22 | 25591 | 25088 | 503 |
| 4 | `r8eb13bc1f6e6` | **n** | - | - | - | - | - | - | - | - | 2.38 | 28428 | 28224 | 204 |
| 5 | `r84e77e38578e` | **n** | - | - | - | - | - | - | - | - | - | - | - | - |
| 6 | `r12ad4e45c743` | **n** | - | - | 1.250 | 1.832 | 0.581 | 29.66 | 0 | 68.3 | 4.73 | 17948 | 17248 | 700 |
| 7 | `rb8aa542ee813` | y | 0.480 | 9.101 | 9.706 | 14.756 | 5.050 | 44.54 | 5 | 19.9 | 3.95 | 20858 | 20384 | 474 |
| 8 | `r791c622f4cf3` | **n** | - | - | - | - | - | - | - | - | 1.10 | 23915 | 23520 | 395 |
| 9 | `r862c87a3d863` | y | 0.414 | 11.180 | 13.589 | 22.308 | 8.720 | 40.76 | 0 | 30.8 | 3.25 | 25620 | 25088 | 532 |
| 10 | `r568cd42f0da4` | y | 0.421 | 2.593 | 3.495 | - | - | - | 1 | 0.0 | 8.34 | 28669 | 28224 | 445 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r28ecf844c528` | 2 | 19229 | 18816 | 413 | 206.5 | **y** | 7 | 14.450 | 4.052 | 18.502 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r9d5691a60848` | 2 | 20944 | 20384 | 560 | 280.0 | **y** | 5 | 22.402 | 4.206 | 26.608 | 472 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rcb46f54e6ed3` | 2 | 25591 | 25088 | 503 | 251.5 | **y** | 7 | 31.463 | 10.027 | 41.490 | 622 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r8eb13bc1f6e6` | 2 | 28428 | 28224 | 204 | 102.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r84e77e38578e` | 2 | - | - | - | - | - | 4 | 22.354 | 6.073 | 28.427 | 319 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r12ad4e45c743` | 2 | 17948 | 17248 | 700 | 350.0 | **y** | 5 | 56.983 | 12.608 | 69.591 | 676 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rb8aa542ee813` | 2 | 20858 | 20384 | 474 | 237.0 | **y** | 7 | 24.037 | 5.766 | 29.803 | 484 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r791c622f4cf3` | 2 | 23915 | 23520 | 395 | 197.5 | **y** | 6 | 16.907 | 6.023 | 22.930 | 444 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r862c87a3d863` | 2 | 25620 | 25088 | 532 | 266.0 | **y** | 7 | 22.316 | 8.820 | 31.136 | 625 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r568cd42f0da4` | 1 | 28669 | 28224 | 445 | 445.0 | **y** | 7 | 22.068 | 6.159 | 28.227 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r28ecf844c528` | first_clause_hold | 2 | 38 | 0.912 | 0.798 | audio_sent | 19229 |
| 2 | `r9d5691a60848` | first_clause_hold | 2 | 106 | 1.700 | 0.832 | audio_sent | 20944 |
| 3 | `rcb46f54e6ed3` | first_clause_hold | 2 | 66 | 2.773 | 3.025 | audio_sent | 25591 |
| 4 | `r8eb13bc1f6e6` | first_clause_hold | 2 | 29 | - | 4.001 | cap | 28428 |
| 5 | `r84e77e38578e` | first_clause_hold | 2 | 73 | - | 4.001 | cap | - |
| 6 | `r12ad4e45c743` | first_clause_hold | 2 | 69 | 0.581 | 0.833 | audio_sent | 17948 |
| 7 | `rb8aa542ee813` | first_clause_hold | 2 | 6 | 5.050 | 4.002 | cap | 20858 |
| 8 | `r791c622f4cf3` | first_clause_hold | 2 | 50 | - | 4.002 | cap | 23915 |
| 9 | `r862c87a3d863` | first_clause_hold | 2 | 69 | 8.720 | 4.002 | cap | 25620 |
| 10 | `r568cd42f0da4` | first_clause_hold | 1 | 47 | - | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 5 | 0.421 | 0.480 | 0.480 | 0.393 | 0.480 | 5 | 0.421 |
| send -> first delta (TTFT) | 5 | 9.101 | 13.937 | 13.937 | 1.464 | 13.937 | 5 | 9.101 |
| eos -> first TTS request | 5 | 9.706 | 16.097 | 16.097 | 2.151 | 16.097 | 7 | 4.067 |
| eos -> first audio sent | 4 | 14.756 | 22.308 | 22.308 | 3.063 | 22.308 | 6 | 14.756 |
| first clause -> first audio | 4 | 2.773 | 8.720 | 8.720 | 0.912 | 8.720 | 6 | 2.773 |
| total (eos -> audio.end) | 4 | 40.76 | 50.59 | 50.59 | 36.93 | 50.59 | 6 | 44.54 |
| `behind` as % of the Pi's reply wall | 5 | 30.8 | 81.4 | 81.4 | 0.0 | 81.4 | 7 | 30.8 |
| Tier A tok/s while TTS runs | 5 | 4.22 | 8.34 | 8.34 | 3.25 | 8.34 | 9 | 3.95 |
| prompt tokens per turn | 5 | 25591 | 28669 | 28669 | 19229 | 28669 | 9 | 23915 |
| cached tokens per turn | 5 | 25088 | 28224 | 28224 | 18816 | 28224 | 9 | 23520 |
| **uncached tokens per turn** (sum over requests) | 5 | 474 | 532 | 532 | 413 | 532 | 9 | 474 |
| **uncached tokens per request** | 5 | 251.5 | 445.0 | 445.0 | 206.5 | 445.0 | 9 | 251.5 |
| recall hits | 5 | 7 | 7 | 7 | 7 | 7 | 10 | 7 |
| recall embed ms | 5 | 22.316 | 31.463 | 31.463 | 14.450 | 31.463 | 10 | 22.354 |
| recall query ms | 5 | 6.159 | 10.027 | 10.027 | 4.052 | 10.027 | 10 | 6.073 |
| **recall total ms** | 5 | 29.803 | 41.490 | 41.490 | 18.502 | 41.490 | 10 | 28.427 |
| requests per turn | 5 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 5 | 47 | 69 | 69 | 6 | 69 | 10 | 66 |
| hold s | 5 | 3.025 | 4.002 | 4.002 | 0.000 | 4.002 | 10 | 4.001 |
| continuation prompt tokens | 4 | 20858 | 25620 | 25620 | 19229 | 25620 | 8 | 20944 |

- **underruns**: 11 over the 5 clean turns; 13 over all 7 joined turns (per turn: [2, 2, 3, 0, 5, 0, 1])
- **turns that finished**: 9 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'ABORTED', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 102.0, max 445.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 204, max 700
- **cached tokens**: [17248, 18816, 20384, 23520, 25088, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 69.591 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

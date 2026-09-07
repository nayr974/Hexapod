# A1-local: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r46c810b7b4fb` | y | 0.393 | 0.351 | 0.842 | 1.796 | 0.953 | 18.77 | 5 | 77.1 | 5.81 | 17656 | 17248 | 408 |
| 2 | `r7f3bd0676cee` | y | 0.394 | 0.349 | 1.474 | 2.392 | 0.918 | 6.76 | 0 | 57.0 | 1.08 | 19236 | 18816 | 420 |
| 3 | `r7a67e0859d48` | y | 0.393 | 0.353 | 2.587 | 3.731 | 1.144 | 15.49 | 1 | 65.7 | 2.23 | 20794 | 20384 | 410 |
| 4 | `r21354443a7db` | y | 0.394 | 0.378 | 0.995 | 1.921 | 0.926 | 6.24 | 1 | 62.9 | 3.14 | 22366 | 21952 | 414 |
| 5 | `ra2da3f9904fc` | y | 0.364 | 20.504 | 21.064 | 24.785 | 3.721 | 35.11 | 3 | 56.1 | 7.26 | 24202 | 23520 | 682 |
| 6 | `rd88fb0ede5a6` | y | 0.365 | 11.091 | 11.552 | 15.282 | 3.730 | 35.66 | 3 | 76.4 | 1.25 | 25842 | 25088 | 754 |
| 7 | `rbf8078421a3f` | y | 0.393 | 0.351 | 1.780 | 2.705 | 0.925 | 11.41 | 2 | 68.1 | 3.36 | 27051 | 26656 | 395 |
| 8 | `r12004c5dc54d` | **n** | - | - | 2.714 | 12.692 | 9.978 | 33.88 | 1 | 18.3 | 2.53 | 28735 | 28224 | 511 |
| 9 | `r286c55347f45` | y | 0.393 | 0.403 | 2.042 | 2.959 | 0.917 | 26.81 | 6 | 73.2 | 4.78 | 19252 | 18816 | 436 |
| 10 | `re664f7c69df5` | y | 0.397 | 0.373 | 2.304 | 3.231 | 0.927 | 23.34 | 2 | 74.9 | 4.09 | 20811 | 20384 | 427 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r46c810b7b4fb` | 2 | 17656 | 17248 | 408 | 204.0 | **y** | 7 | 16.722 | 5.272 | 21.994 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r7f3bd0676cee` | 2 | 19236 | 18816 | 420 | 210.0 | **y** | 7 | 16.393 | 3.635 | 20.028 | 580 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r7a67e0859d48` | 2 | 20794 | 20384 | 410 | 205.0 | **y** | 6 | 13.730 | 3.995 | 17.725 | 535 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r21354443a7db` | 2 | 22366 | 21952 | 414 | 207.0 | **y** | 7 | 16.095 | 5.147 | 21.242 | 542 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `ra2da3f9904fc` | 1 | 24202 | 23520 | 682 | 682.0 | **n** | 7 | 21.196 | 7.298 | 28.494 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rd88fb0ede5a6` | 1 | 25842 | 25088 | 754 | 754.0 | **n** | 7 | 19.723 | 4.416 | 24.139 | 585 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rbf8078421a3f` | 2 | 27051 | 26656 | 395 | 197.5 | **y** | 7 | 12.884 | 3.575 | 16.459 | 484 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r12004c5dc54d` | 2 | 28735 | 28224 | 511 | 255.5 | **y** | 7 | 30.567 | 6.497 | 37.064 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r286c55347f45` | 2 | 19252 | 18816 | 436 | 218.0 | **y** | 7 | 29.014 | 9.039 | 38.053 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `re664f7c69df5` | 2 | 20811 | 20384 | 427 | 213.5 | **y** | 7 | 18.896 | 3.997 | 22.893 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r46c810b7b4fb` | first_clause_hold | 2 | 5 | 0.953 | 0.816 | audio_sent | 17656 |
| 2 | `r7f3bd0676cee` | first_clause_hold | 2 | 34 | 0.918 | 0.805 | audio_sent | 19236 |
| 3 | `r7a67e0859d48` | first_clause_hold | 2 | 82 | 1.144 | 0.810 | audio_sent | 20794 |
| 4 | `r21354443a7db` | first_clause_hold | 2 | 12 | 0.926 | 0.815 | audio_sent | 22366 |
| 5 | `ra2da3f9904fc` | first_clause_hold | 1 | 0 | 3.721 | 0.000 | - | - |
| 6 | `rd88fb0ede5a6` | first_clause_hold | 1 | 0 | 3.730 | 0.000 | - | - |
| 7 | `rbf8078421a3f` | first_clause_hold | 2 | 41 | 0.925 | 0.806 | audio_sent | 27051 |
| 8 | `r12004c5dc54d` | first_clause_hold | 2 | 73 | 9.978 | 4.001 | cap | 28735 |
| 9 | `r286c55347f45` | first_clause_hold | 2 | 56 | 0.917 | 0.810 | audio_sent | 19252 |
| 10 | `re664f7c69df5` | first_clause_hold | 2 | 60 | 0.927 | 0.813 | audio_sent | 20811 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.393 | 0.397 | 0.397 | 0.364 | 0.397 | 9 | 0.393 |
| send -> first delta (TTFT) | 9 | 0.373 | 20.504 | 20.504 | 0.349 | 20.504 | 9 | 0.373 |
| eos -> first TTS request | 9 | 2.042 | 21.064 | 21.064 | 0.842 | 21.064 | 10 | 2.304 |
| eos -> first audio sent | 9 | 2.959 | 24.785 | 24.785 | 1.796 | 24.785 | 10 | 3.231 |
| first clause -> first audio | 9 | 0.927 | 3.730 | 3.730 | 0.917 | 3.730 | 10 | 0.953 |
| total (eos -> audio.end) | 9 | 18.77 | 35.66 | 35.66 | 6.24 | 35.66 | 10 | 23.34 |
| `behind` as % of the Pi's reply wall | 9 | 68.1 | 77.1 | 77.1 | 56.1 | 77.1 | 10 | 68.1 |
| Tier A tok/s while TTS runs | 9 | 3.36 | 7.26 | 7.26 | 1.08 | 7.26 | 10 | 3.36 |
| prompt tokens per turn | 9 | 20811 | 27051 | 27051 | 17656 | 27051 | 10 | 22366 |
| cached tokens per turn | 9 | 20384 | 26656 | 26656 | 17248 | 26656 | 10 | 21952 |
| **uncached tokens per turn** (sum over requests) | 9 | 420 | 754 | 754 | 395 | 754 | 10 | 427 |
| **uncached tokens per request** | 9 | 210.0 | 754.0 | 754.0 | 197.5 | 754.0 | 10 | 213.5 |
| recall hits | 9 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 9 | 16.722 | 29.014 | 29.014 | 12.884 | 29.014 | 10 | 18.896 |
| recall query ms | 9 | 4.416 | 9.039 | 9.039 | 3.575 | 9.039 | 10 | 5.147 |
| **recall total ms** | 9 | 21.994 | 38.053 | 38.053 | 16.459 | 38.053 | 10 | 22.893 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 34 | 82 | 82 | 0 | 82 | 10 | 41 |
| hold s | 9 | 0.810 | 0.816 | 0.816 | 0.000 | 0.816 | 10 | 0.810 |
| continuation prompt tokens | 7 | 20794 | 27051 | 27051 | 17656 | 27051 | 8 | 20794 |

- **underruns**: 23 over the 9 clean turns; 24 over all 10 joined turns (per turn: [5, 0, 1, 1, 3, 3, 2, 1, 6, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 197.5, max 754.0, budget 500; requests over budget: [5, 6]
- **uncached tokens per turn (all requests)**: min 395, max 754
- **cached tokens**: [17248, 18816, 20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 38.053 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

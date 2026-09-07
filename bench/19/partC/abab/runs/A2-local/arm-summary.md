# A2-local: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r52334adb6e82` | y | 0.393 | 0.351 | 0.839 | 1.791 | 0.952 | 5.26 | 3 | 60.8 | 1.80 | 17670 | 17248 | 422 |
| 2 | `rc7d85e8b9baa` | y | 0.366 | 0.975 | 1.645 | 2.561 | 0.916 | 31.04 | 3 | 79.0 | 5.28 | 19252 | 18816 | 436 |
| 3 | `r9181894189ba` | y | 0.392 | 3.690 | 4.139 | 4.819 | 0.680 | 37.44 | 3 | 78.8 | 5.13 | 21556 | 20384 | 1172 |
| 4 | `r9f38e43487dc` | y | 0.393 | 0.376 | 1.202 | 2.115 | 0.914 | 7.34 | 4 | 63.7 | 3.27 | 22383 | 21952 | 431 |
| 5 | `ra7bc2909418c` | y | 0.365 | 1.107 | 2.998 | 4.031 | 1.033 | 32.12 | 2 | 75.9 | 4.49 | 23954 | 23520 | 434 |
| 6 | `r99ba566f76cc` | y | 0.392 | 1.028 | 2.332 | 3.256 | 0.923 | 22.60 | 3 | 76.0 | 4.27 | 25541 | 25088 | 453 |
| 7 | `rbcb85432597d` | y | 0.368 | 1.469 | 4.044 | 4.970 | 0.926 | 27.74 | 1 | 73.2 | 3.75 | 27075 | 26656 | 419 |
| 8 | `rf0bc19e5f899` | **n** | - | - | 1.705 | 13.767 | 12.062 | 36.23 | 1 | 26.8 | 3.34 | 28736 | 28224 | 512 |
| 9 | `r8e32a05173ef` | y | 0.393 | 1.025 | 2.724 | 4.916 | 2.192 | 126.29 | 13 | 80.2 | 2.47 | 30336 | 28224 | 2112 |
| 10 | `r146b140dc972` | y | 0.425 | 19.167 | 20.700 | 24.518 | 3.818 | 41.65 | 1 | 64.7 | 6.09 | 29335 | 28224 | 1111 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r52334adb6e82` | 2 | 17670 | 17248 | 422 | 211.0 | **y** | 7 | 15.491 | 3.131 | 18.622 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rc7d85e8b9baa` | 2 | 19252 | 18816 | 436 | 218.0 | **y** | 7 | 9.715 | 3.708 | 13.423 | 580 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r9181894189ba` | 1 | 21556 | 20384 | 1172 | 1172.0 | **n** | 6 | 10.650 | 4.103 | 14.753 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r9f38e43487dc` | 2 | 22383 | 21952 | 431 | 215.5 | **y** | 7 | 7.576 | 5.150 | 12.726 | 540 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `ra7bc2909418c` | 2 | 23954 | 23520 | 434 | 217.0 | **y** | 7 | 17.974 | 4.344 | 22.318 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r99ba566f76cc` | 2 | 25541 | 25088 | 453 | 226.5 | **y** | 7 | 9.809 | 7.189 | 16.998 | 587 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rbcb85432597d` | 2 | 27075 | 26656 | 419 | 209.5 | **y** | 7 | 11.644 | 5.574 | 17.218 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rf0bc19e5f899` | 2 | 28736 | 28224 | 512 | 256.0 | **y** | 7 | 19.229 | 7.065 | 26.294 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r8e32a05173ef` | 2 | 30336 | 28224 | 2112 | 1056.0 | **n** | 7 | 23.457 | 6.546 | 30.003 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r146b140dc972` | 1 | 29335 | 28224 | 1111 | 1111.0 | **n** | 7 | 22.383 | 10.274 | 32.657 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r52334adb6e82` | first_clause_hold | 2 | 5 | 0.952 | 0.816 | audio_sent | 17670 |
| 2 | `rc7d85e8b9baa` | first_clause_hold | 2 | 34 | 0.916 | 0.795 | audio_sent | 19252 |
| 3 | `r9181894189ba` | first_clause_hold | 1 | 0 | 0.680 | 0.000 | - | - |
| 4 | `r9f38e43487dc` | first_clause_hold | 2 | 17 | 0.914 | 0.806 | audio_sent | 22383 |
| 5 | `ra7bc2909418c` | first_clause_hold | 2 | 92 | 1.033 | 0.800 | audio_sent | 23954 |
| 6 | `r99ba566f76cc` | first_clause_hold | 2 | 62 | 0.923 | 0.812 | audio_sent | 25541 |
| 7 | `rbcb85432597d` | first_clause_hold | 2 | 73 | 0.926 | 0.815 | audio_sent | 27075 |
| 8 | `rf0bc19e5f899` | first_clause_hold | 2 | 59 | 12.062 | 4.001 | cap | 28736 |
| 9 | `r8e32a05173ef` | first_clause_hold | 2 | 89 | 2.192 | 0.815 | audio_sent | 28851 |
| 10 | `r146b140dc972` | first_clause_hold | 1 | 0 | 3.818 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.392 | 0.425 | 0.425 | 0.365 | 0.425 | 9 | 0.392 |
| send -> first delta (TTFT) | 9 | 1.028 | 19.167 | 19.167 | 0.351 | 19.167 | 9 | 1.028 |
| eos -> first TTS request | 9 | 2.724 | 20.700 | 20.700 | 0.839 | 20.700 | 10 | 2.724 |
| eos -> first audio sent | 9 | 4.031 | 24.518 | 24.518 | 1.791 | 24.518 | 10 | 4.819 |
| first clause -> first audio | 9 | 0.926 | 3.818 | 3.818 | 0.680 | 3.818 | 10 | 0.952 |
| total (eos -> audio.end) | 9 | 31.04 | 126.29 | 126.29 | 5.26 | 126.29 | 10 | 32.12 |
| `behind` as % of the Pi's reply wall | 9 | 75.9 | 80.2 | 80.2 | 60.8 | 80.2 | 10 | 75.9 |
| Tier A tok/s while TTS runs | 9 | 4.27 | 6.09 | 6.09 | 1.80 | 6.09 | 10 | 4.27 |
| prompt tokens per turn | 9 | 23954 | 30336 | 30336 | 17670 | 30336 | 10 | 25541 |
| cached tokens per turn | 9 | 23520 | 28224 | 28224 | 17248 | 28224 | 10 | 25088 |
| **uncached tokens per turn** (sum over requests) | 9 | 436 | 2112 | 2112 | 419 | 2112 | 10 | 453 |
| **uncached tokens per request** | 9 | 218.0 | 1172.0 | 1172.0 | 209.5 | 1172.0 | 10 | 226.5 |
| recall hits | 9 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 9 | 11.644 | 23.457 | 23.457 | 7.576 | 23.457 | 10 | 15.491 |
| recall query ms | 9 | 5.150 | 10.274 | 10.274 | 3.131 | 10.274 | 10 | 5.574 |
| **recall total ms** | 9 | 17.218 | 32.657 | 32.657 | 12.726 | 32.657 | 10 | 18.622 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 34 | 92 | 92 | 0 | 92 | 10 | 59 |
| hold s | 9 | 0.806 | 0.816 | 0.816 | 0.000 | 0.816 | 10 | 0.812 |
| continuation prompt tokens | 7 | 23954 | 28851 | 28851 | 17670 | 28851 | 8 | 23954 |

- **underruns**: 33 over the 9 clean turns; 34 over all 10 joined turns (per turn: [3, 3, 3, 4, 2, 3, 1, 1, 13, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 209.5, max 1172.0, budget 500; requests over budget: [3, 9, 10]
- **uncached tokens per turn (all requests)**: min 419, max 2112
- **cached tokens**: [17248, 18816, 20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 32.657 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

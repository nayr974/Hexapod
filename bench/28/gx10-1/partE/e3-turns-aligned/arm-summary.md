# task28-e3-aligned: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `red79b8cf358f` | y | 0.394 | 0.896 | 1.330 | 1.920 | 0.590 | 16.64 | 2 | 69.7 | 17.37 | 13191 | - | - |
| 2 | `r0636adb38d09` | **n** | - | - | 0.407 | 1.257 | 0.850 | 18.93 | 0 | 20.7 | 8.87 | 14066 | - | - |
| 3 | `r03e415a4895f` | y | 0.394 | 0.404 | 0.888 | 1.490 | 0.602 | 26.55 | 1 | 68.0 | 19.15 | 15575 | - | - |
| 4 | `rbf1fa51654d9` | **n** | - | - | 0.501 | 1.258 | 0.757 | 3.33 | 1 | 0.8 | 25.69 | 16272 | - | - |
| 5 | `r990e223cd3a5` | y | 0.410 | 0.424 | 0.882 | 3.033 | 2.151 | 26.99 | 0 | 47.3 | 14.91 | 17977 | - | - |
| 6 | `r25854a467a1d` | y | 0.368 | 0.415 | 0.852 | 1.443 | 0.591 | 34.78 | 0 | 63.9 | 20.19 | 14008 | - | - |
| 7 | `r41b0031fa8b5` | y | 0.393 | 0.401 | 0.835 | 1.424 | 0.589 | 36.59 | 2 | 69.3 | 21.01 | 14769 | - | - |
| 8 | `r81fa630414e3` | **n** | - | - | 0.482 | 3.280 | 2.798 | 51.42 | 1 | 23.8 | 11.53 | 15777 | - | - |
| 9 | `r30c09f01158e` | y | 0.428 | 0.443 | 1.350 | 2.639 | 1.290 | 25.89 | 1 | 38.8 | 15.01 | 17219 | - | - |
| 10 | `r4c04505a5fe3` | y | 0.399 | 0.425 | 0.874 | 1.597 | 0.722 | 36.20 | - | - | 20.34 | 17996 | - | - |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `red79b8cf358f` | 2 | 13191 | - | - | - | - | 7 | 14.180 | 3.403 | 17.583 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r0636adb38d09` | 2 | 14066 | - | - | - | - | 6 | 23.467 | 4.118 | 27.585 | 502 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r03e415a4895f` | 2 | 15575 | - | - | - | - | 6 | 7.915 | 4.089 | 12.004 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rbf1fa51654d9` | 1 | 16272 | - | - | - | - | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r990e223cd3a5` | 2 | 17977 | - | - | - | - | 7 | 17.593 | 4.946 | 22.539 | 543 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r25854a467a1d` | 2 | 14008 | - | - | - | - | 7 | 9.239 | 4.481 | 13.720 | 584 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r41b0031fa8b5` | 2 | 14769 | - | - | - | - | 7 | 6.604 | 4.218 | 10.822 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r81fa630414e3` | 2 | 15777 | - | - | - | - | 7 | 24.300 | 4.519 | 28.819 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r30c09f01158e` | 2 | 17219 | - | - | - | - | 7 | 20.494 | 7.449 | 27.943 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r4c04505a5fe3` | 2 | 17996 | - | - | - | - | 7 | 10.072 | 7.782 | 17.854 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `red79b8cf358f` | first_clause_hold | 2 | 6 | 0.590 | 0.556 | audio_sent | 13191 |
| 2 | `r0636adb38d09` | first_clause_hold | 2 | 46 | 0.850 | 0.811 | audio_sent | 14066 |
| 3 | `r03e415a4895f` | first_clause_hold | 2 | 6 | 0.602 | 0.756 | audio_sent | 15575 |
| 4 | `rbf1fa51654d9` | first_clause_hold | 1 | 45 | 0.757 | 0.000 | - | - |
| 5 | `r990e223cd3a5` | first_clause_hold | 2 | 6 | 2.151 | 2.125 | audio_sent | 17977 |
| 6 | `r25854a467a1d` | first_clause_hold | 2 | 6 | 0.591 | 0.584 | audio_sent | 14008 |
| 7 | `r41b0031fa8b5` | first_clause_hold | 2 | 6 | 0.589 | 0.552 | audio_sent | 14769 |
| 8 | `r81fa630414e3` | first_clause_hold | 2 | 53 | 2.798 | 2.755 | audio_sent | 15777 |
| 9 | `r30c09f01158e` | first_clause_hold | 2 | 53 | 1.290 | 1.248 | audio_sent | 17219 |
| 10 | `r4c04505a5fe3` | first_clause_hold | 2 | 6 | 0.722 | 0.699 | audio_sent | 17996 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.394 | 0.428 | 0.428 | 0.368 | 0.428 | 7 | 0.394 |
| send -> first delta (TTFT) | 7 | 0.424 | 0.896 | 0.896 | 0.401 | 0.896 | 7 | 0.424 |
| eos -> first TTS request | 7 | 0.882 | 1.350 | 1.350 | 0.835 | 1.350 | 10 | 0.874 |
| eos -> first audio sent | 7 | 1.597 | 3.033 | 3.033 | 1.424 | 3.033 | 10 | 1.597 |
| first clause -> first audio | 7 | 0.602 | 2.151 | 2.151 | 0.589 | 2.151 | 10 | 0.757 |
| total (eos -> audio.end) | 7 | 26.99 | 36.59 | 36.59 | 16.64 | 36.59 | 10 | 26.99 |
| `behind` as % of the Pi's reply wall | 6 | 68.0 | 69.7 | 69.7 | 38.8 | 69.7 | 9 | 47.3 |
| Tier A tok/s while TTS runs | 7 | 19.15 | 21.01 | 21.01 | 14.91 | 21.01 | 10 | 19.15 |
| prompt tokens per turn | 7 | 15575 | 17996 | 17996 | 13191 | 17996 | 10 | 15777 |
| cached tokens per turn | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per turn** (sum over requests) | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per request** | 0 | - | - | - | - | - | 0 | - |
| recall hits | 7 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 7 | 10.072 | 20.494 | 20.494 | 6.604 | 20.494 | 10 | 14.180 |
| recall query ms | 7 | 4.481 | 7.782 | 7.782 | 3.403 | 7.782 | 10 | 4.481 |
| **recall total ms** | 7 | 17.583 | 27.943 | 27.943 | 10.822 | 27.943 | 10 | 17.854 |
| requests per turn | 7 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 7 | 6 | 53 | 53 | 6 | 53 | 10 | 6 |
| hold s | 7 | 0.699 | 2.125 | 2.125 | 0.552 | 2.125 | 10 | 0.756 |
| continuation prompt tokens | 7 | 15575 | 17996 | 17996 | 13191 | 17996 | 9 | 15575 |

- **underruns**: 6 over the 6 clean turns; 8 over all 9 joined turns (per turn: [2, 0, 1, 1, 0, 0, 2, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **cached tokens**: [] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 28.819 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

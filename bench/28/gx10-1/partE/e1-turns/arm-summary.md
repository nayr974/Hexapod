# task28-e1: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r781075b2fe28` | y | 0.369 | 0.784 | 1.363 | 1.948 | 0.585 | 16.42 | 1 | 67.9 | 15.47 | 12472 | - | - |
| 2 | `r67d8d01054c5` | y | 0.396 | 0.751 | 1.353 | 1.962 | 0.610 | 19.81 | 1 | 67.6 | 16.57 | 12560 | - | - |
| 3 | `r56af66cc0bee` | y | 0.394 | 0.789 | 1.358 | 1.970 | 0.612 | 15.64 | 0 | 68.8 | 14.52 | 12660 | - | - |
| 4 | `rb1e78ec78956` | y | 0.395 | 0.450 | 1.292 | 1.914 | 0.622 | 4.51 | 0 | 47.7 | 26.53 | 12544 | - | - |
| 5 | `r7450ca70da06` | y | 0.406 | 0.840 | 1.662 | 2.266 | 0.603 | 31.94 | 1 | 67.6 | 17.74 | 12796 | - | - |
| 6 | `rbb535304b068` | y | 0.395 | 1.714 | 2.628 | 3.217 | 0.589 | 25.38 | 0 | 67.8 | 16.81 | 12980 | - | - |
| 7 | `r0e368f1f3938` | y | 0.395 | 0.836 | 1.673 | 2.260 | 0.587 | 4.85 | 0 | 48.1 | 26.75 | 13051 | - | - |
| 8 | `r4361531d6b15` | **n** | - | - | 0.197 | 1.014 | 0.817 | 41.94 | 1 | 33.9 | 18.59 | 13227 | - | - |
| 9 | `r26b500a2e8dc` | y | 0.425 | 0.514 | 1.015 | 3.718 | 2.703 | 26.88 | 1 | 36.7 | 13.12 | 13369 | - | - |
| 10 | `rc1ac1ad72976` | y | 0.398 | 0.819 | 1.559 | 2.146 | 0.587 | 31.30 | - | - | 17.84 | 13489 | - | - |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r781075b2fe28` | 2 | 12472 | - | - | - | - | 7 | 19.201 | 23.140 | 42.341 | 525 | (hit) | `presence:no-perception rest:shadow:stir floor:solo` | `presence:no-perception rest:shadow:stir floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r67d8d01054c5` | 2 | 12560 | - | - | - | - | 6 | 10.112 | 9.211 | 19.323 | 550 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r56af66cc0bee` | 2 | 12660 | - | - | - | - | 6 | 8.393 | 5.988 | 14.381 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rb1e78ec78956` | 1 | 12544 | - | - | - | - | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r7450ca70da06` | 2 | 12796 | - | - | - | - | 7 | 17.057 | 14.753 | 31.810 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rbb535304b068` | 2 | 12980 | - | - | - | - | 7 | 16.620 | 11.953 | 28.573 | 584 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r0e368f1f3938` | 1 | 13051 | - | - | - | - | 7 | 11.501 | 7.653 | 19.154 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r4361531d6b15` | 2 | 13227 | - | - | - | - | 7 | 22.209 | 8.474 | 30.683 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r26b500a2e8dc` | 2 | 13369 | - | - | - | - | 7 | 19.251 | 7.272 | 26.523 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rc1ac1ad72976` | 2 | 13489 | - | - | - | - | 7 | 9.065 | 8.422 | 17.487 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r781075b2fe28` | first_clause_hold | 2 | 34 | 0.585 | 0.543 | audio_sent | 12472 |
| 2 | `r67d8d01054c5` | first_clause_hold | 2 | 41 | 0.610 | 0.569 | audio_sent | 12560 |
| 3 | `r56af66cc0bee` | first_clause_hold | 2 | 36 | 0.612 | 0.570 | audio_sent | 12660 |
| 4 | `rb1e78ec78956` | first_clause_hold | 1 | 53 | 0.622 | 0.000 | - | - |
| 5 | `r7450ca70da06` | first_clause_hold | 2 | 52 | 0.603 | 0.562 | audio_sent | 12796 |
| 6 | `rbb535304b068` | first_clause_hold | 2 | 67 | 0.589 | 0.545 | audio_sent | 12980 |
| 7 | `r0e368f1f3938` | first_clause_hold | 1 | 53 | 0.587 | 0.000 | - | - |
| 8 | `r4361531d6b15` | first_clause_hold | 2 | 18 | 0.817 | 0.776 | audio_sent | 13227 |
| 9 | `r26b500a2e8dc` | first_clause_hold | 2 | 11 | 2.703 | 2.660 | audio_sent | 13369 |
| 10 | `rc1ac1ad72976` | first_clause_hold | 2 | 50 | 0.587 | 0.552 | audio_sent | 13489 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.395 | 0.425 | 0.425 | 0.369 | 0.425 | 9 | 0.395 |
| send -> first delta (TTFT) | 9 | 0.789 | 1.714 | 1.714 | 0.450 | 1.714 | 9 | 0.789 |
| eos -> first TTS request | 9 | 1.363 | 2.628 | 2.628 | 1.015 | 2.628 | 10 | 1.363 |
| eos -> first audio sent | 9 | 2.146 | 3.718 | 3.718 | 1.914 | 3.718 | 10 | 2.146 |
| first clause -> first audio | 9 | 0.603 | 2.703 | 2.703 | 0.585 | 2.703 | 10 | 0.610 |
| total (eos -> audio.end) | 9 | 19.81 | 31.94 | 31.94 | 4.51 | 31.94 | 10 | 25.38 |
| `behind` as % of the Pi's reply wall | 8 | 67.6 | 68.8 | 68.8 | 36.7 | 68.8 | 9 | 67.6 |
| Tier A tok/s while TTS runs | 9 | 16.81 | 26.75 | 26.75 | 13.12 | 26.75 | 10 | 17.74 |
| prompt tokens per turn | 9 | 12796 | 13489 | 13489 | 12472 | 13489 | 10 | 12980 |
| cached tokens per turn | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per turn** (sum over requests) | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per request** | 0 | - | - | - | - | - | 0 | - |
| recall hits | 9 | 7 | 7 | 7 | 0 | 7 | 10 | 7 |
| recall embed ms | 9 | 11.501 | 19.251 | 19.251 | 0.000 | 19.251 | 10 | 16.620 |
| recall query ms | 9 | 8.422 | 23.140 | 23.140 | 0.000 | 23.140 | 10 | 8.474 |
| **recall total ms** | 9 | 19.323 | 42.341 | 42.341 | 0.000 | 42.341 | 10 | 26.523 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 50 | 67 | 67 | 11 | 67 | 10 | 50 |
| hold s | 9 | 0.552 | 2.660 | 2.660 | 0.000 | 2.660 | 10 | 0.562 |
| continuation prompt tokens | 7 | 12796 | 13489 | 13489 | 12472 | 13489 | 8 | 12796 |

- **underruns**: 4 over the 8 clean turns; 5 over all 9 joined turns (per turn: [1, 1, 0, 0, 1, 0, 0, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **cached tokens**: [] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 42.341 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:shadow:stir floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued', 'presence:no-perception rest:shadow:stir floor:solo']
- **gate admit values**: [True] (shadow admits whatever it rules)

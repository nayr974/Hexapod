# task26: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r837a07879255` | y | 0.393 | 0.935 | 1.935 | 2.844 | 0.909 | 13.49 | 2 | 69.5 | 4.56 | 12183 | - | - |
| 2 | `r4bf24433d84a` | y | 0.394 | 0.881 | 1.976 | 2.583 | 0.607 | 12.12 | 0 | 69.1 | 4.28 | 12432 | - | - |
| 3 | `r333169982938` | y | 0.368 | 0.693 | 1.514 | 2.350 | 0.835 | 13.27 | 0 | 69.3 | 5.57 | 12681 | - | - |
| 4 | `r081af40f5169` | y | 0.394 | 0.943 | 1.563 | 2.391 | 0.829 | 10.23 | 1 | 70.3 | 5.27 | 12944 | - | - |
| 5 | `r0529ae5b23a3` | y | 0.393 | 0.697 | 1.926 | 2.749 | 0.823 | 13.09 | 0 | 67.5 | 4.27 | 13200 | - | - |
| 6 | `rae7b2448d51b` | y | 0.393 | 0.729 | 1.498 | 2.252 | 0.754 | 11.60 | 1 | 70.2 | 7.36 | 13444 | - | - |
| 7 | `r86cf4124a9f7` | y | 0.394 | 0.792 | 1.488 | 2.328 | 0.840 | 33.85 | 1 | 74.8 | 11.95 | 13700 | - | - |
| 8 | `r067fda507b13` | **n** | - | - | 0.512 | 2.878 | 2.367 | 32.07 | 1 | 20.7 | 6.52 | 12793 | - | - |
| 9 | `r5e3be6ea35a9` | y | 0.394 | 0.731 | 1.504 | 2.261 | 0.757 | 30.89 | 1 | 65.8 | 11.29 | 13222 | - | - |
| 10 | `r8cce1519ca6b` | y | 0.393 | 0.797 | 1.345 | 2.221 | 0.876 | 57.23 | - | - | 16.06 | 13458 | - | - |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r837a07879255` | 2 | 12183 | - | - | - | - | 7 | 7.428 | 15.506 | 22.934 | 525 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r4bf24433d84a` | 2 | 12432 | - | - | - | - | 6 | 20.242 | 5.745 | 25.987 | 550 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r333169982938` | 2 | 12681 | - | - | - | - | 6 | 8.668 | 8.882 | 17.550 | 533 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r081af40f5169` | 2 | 12944 | - | - | - | - | 7 | 7.132 | 5.705 | 12.837 | 539 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r0529ae5b23a3` | 2 | 13200 | - | - | - | - | 7 | 9.627 | 5.509 | 15.136 | 546 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rae7b2448d51b` | 2 | 13444 | - | - | - | - | 6 | 15.868 | 9.297 | 25.165 | 509 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r86cf4124a9f7` | 2 | 13700 | - | - | - | - | 7 | 23.489 | 9.524 | 33.013 | 485 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r067fda507b13` | 2 | 12793 | - | - | - | - | 7 | 12.246 | 11.949 | 24.195 | 530 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r5e3be6ea35a9` | 2 | 13222 | - | - | - | - | 7 | 18.877 | 8.073 | 26.950 | 625 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r8cce1519ca6b` | 2 | 13458 | - | - | - | - | 7 | 10.112 | 5.391 | 15.503 | 558 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r837a07879255` | first_clause_hold | 2 | 101 | 0.909 | 0.746 | audio_sent | 12183 |
| 2 | `r4bf24433d84a` | first_clause_hold | 2 | 60 | 0.607 | 0.860 | audio_sent | 12432 |
| 3 | `r333169982938` | first_clause_hold | 2 | 70 | 0.835 | 0.752 | audio_sent | 12681 |
| 4 | `r081af40f5169` | first_clause_hold | 2 | 31 | 0.829 | 0.748 | audio_sent | 12944 |
| 5 | `r0529ae5b23a3` | first_clause_hold | 2 | 77 | 0.823 | 0.744 | audio_sent | 13200 |
| 6 | `rae7b2448d51b` | first_clause_hold | 2 | 59 | 0.754 | 0.755 | audio_sent | 13444 |
| 7 | `r86cf4124a9f7` | first_clause_hold | 2 | 79 | 0.840 | 0.754 | audio_sent | 13700 |
| 8 | `r067fda507b13` | first_clause_hold | 2 | 68 | 2.367 | 2.368 | audio_sent | 12793 |
| 9 | `r5e3be6ea35a9` | first_clause_hold | 2 | 74 | 0.757 | 0.751 | audio_sent | 13222 |
| 10 | `r8cce1519ca6b` | first_clause_hold | 2 | 41 | 0.876 | 0.794 | audio_sent | 13458 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.393 | 0.394 | 0.394 | 0.368 | 0.394 | 9 | 0.393 |
| send -> first delta (TTFT) | 9 | 0.792 | 0.943 | 0.943 | 0.693 | 0.943 | 9 | 0.792 |
| eos -> first TTS request | 9 | 1.514 | 1.976 | 1.976 | 1.345 | 1.976 | 10 | 1.514 |
| eos -> first audio sent | 9 | 2.350 | 2.844 | 2.844 | 2.221 | 2.844 | 10 | 2.391 |
| first clause -> first audio | 9 | 0.829 | 0.909 | 0.909 | 0.607 | 0.909 | 10 | 0.835 |
| total (eos -> audio.end) | 9 | 13.27 | 57.23 | 57.23 | 10.23 | 57.23 | 10 | 13.49 |
| `behind` as % of the Pi's reply wall | 8 | 69.3 | 74.8 | 74.8 | 65.8 | 74.8 | 9 | 69.3 |
| Tier A tok/s while TTS runs | 9 | 5.57 | 16.06 | 16.06 | 4.27 | 16.06 | 10 | 6.52 |
| prompt tokens per turn | 9 | 13200 | 13700 | 13700 | 12183 | 13700 | 10 | 13200 |
| cached tokens per turn | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per turn** (sum over requests) | 0 | - | - | - | - | - | 0 | - |
| **uncached tokens per request** | 0 | - | - | - | - | - | 0 | - |
| recall hits | 9 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 9 | 10.112 | 23.489 | 23.489 | 7.132 | 23.489 | 10 | 12.246 |
| recall query ms | 9 | 8.073 | 15.506 | 15.506 | 5.391 | 15.506 | 10 | 8.882 |
| **recall total ms** | 9 | 22.934 | 33.013 | 33.013 | 12.837 | 33.013 | 10 | 24.195 |
| requests per turn | 9 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 9 | 70 | 101 | 101 | 31 | 101 | 10 | 70 |
| hold s | 9 | 0.752 | 0.860 | 0.860 | 0.744 | 0.860 | 10 | 0.754 |
| continuation prompt tokens | 9 | 13200 | 13700 | 13700 | 12183 | 13700 | 10 | 13200 |

- **underruns**: 6 over the 8 clean turns; 7 over all 9 joined turns (per turn: [2, 0, 0, 1, 0, 1, 1, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **cached tokens**: [] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 33.013 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

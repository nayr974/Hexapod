# check2 (like-for-like with task 12 arm B: fixture rows + keepalive): per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `re0a92c9e0e92` | y | 0.393 | 3.424 | 4.123 | 4.926 | 0.803 | 5.41 | 1 | 17.5 | 10.52 | 28761 | 26656 | 2105 |
| 2 | `r5584bb1f8a8b` | y | 0.393 | 3.553 | 4.861 | 5.772 | 0.911 | 35.48 | 2 | 76.8 | 4.76 | 28854 | 28224 | 630 |
| 3 | `rbaf17a6bfd80` | y | 0.393 | 2.338 | 3.735 | 4.648 | 0.913 | 22.82 | 0 | 73.5 | 4.33 | 28859 | 28224 | 635 |
| 4 | `rab401df8fd61` | **n** | - | - | 1.655 | 5.042 | 3.387 | 22.75 | 5 | 25.4 | 2.51 | 28718 | 28224 | 494 |
| 5 | `rc5a9b3481b19` | y | 0.393 | 3.104 | 4.515 | 5.434 | 0.919 | 33.15 | 1 | 74.8 | 4.87 | 28943 | 28224 | 719 |
| 6 | `rffd9db9bcf55` | y | 0.365 | 3.624 | 4.392 | 5.309 | 0.917 | 21.22 | 4 | 73.7 | 4.01 | 28963 | 28224 | 739 |
| 7 | `r5c46def6d1d0` | y | 0.393 | 2.295 | 3.807 | 4.726 | 0.919 | 42.76 | 3 | 77.5 | 4.81 | 28989 | 28224 | 765 |
| 8 | `r91c518e893b9` | **n** | - | - | - | - | 0.914 | - | 0 | 78.3 | 2.75 | 29010 | 28224 | 786 |
| 9 | `rd3de965e1a8a` | y | 0.367 | 2.511 | 4.199 | 5.111 | 0.912 | 54.53 | 4 | 77.7 | 5.20 | 29123 | 28224 | 899 |
| 10 | `r98152385ac44` | y | 0.393 | 2.560 | 4.366 | 5.284 | 0.918 | 22.17 | 3 | 72.6 | 3.84 | 29167 | 28224 | 943 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `re0a92c9e0e92` | 1 | 28761 | 26656 | 2105 | 2105.0 | **n** | 4 | 21.433 | 2.867 | 24.300 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r5584bb1f8a8b` | 2 | 28854 | 28224 | 630 | 315.0 | **y** | 5 | 27.952 | 5.149 | 33.101 | 583 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rbaf17a6bfd80` | 2 | 28859 | 28224 | 635 | 317.5 | **y** | 6 | 24.613 | 2.328 | 26.941 | 539 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rab401df8fd61` | 2 | 28718 | 28224 | 494 | 247.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rc5a9b3481b19` | 2 | 28943 | 28224 | 719 | 359.5 | **y** | 7 | 21.428 | 5.924 | 27.352 | 547 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rffd9db9bcf55` | 2 | 28963 | 28224 | 739 | 369.5 | **y** | 6 | 28.038 | 5.062 | 33.100 | 511 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r5c46def6d1d0` | 2 | 28989 | 28224 | 765 | 382.5 | **y** | 7 | 12.227 | 2.484 | 14.711 | 488 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r91c518e893b9` | 2 | 29010 | 28224 | 786 | 393.0 | **y** | 4 | 20.452 | 3.482 | 23.934 | 358 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rd3de965e1a8a` | 2 | 29123 | 28224 | 899 | 449.5 | **y** | 6 | 28.641 | 4.892 | 33.533 | 625 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r98152385ac44` | 2 | 29167 | 28224 | 943 | 471.5 | **y** | 6 | 26.819 | 4.757 | 31.576 | 590 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `re0a92c9e0e92` | first_clause_hold | 1 | 37 | 0.803 | 0.000 | - | - |
| 2 | `r5584bb1f8a8b` | first_clause_hold | 2 | 75 | 0.911 | 0.800 | audio_sent | 28854 |
| 3 | `rbaf17a6bfd80` | first_clause_hold | 2 | 52 | 0.913 | 0.800 | audio_sent | 28859 |
| 4 | `rab401df8fd61` | first_clause_hold | 2 | 55 | 3.387 | 3.274 | audio_sent | 28718 |
| 5 | `rc5a9b3481b19` | first_clause_hold | 2 | 68 | 0.919 | 0.808 | audio_sent | 28943 |
| 6 | `rffd9db9bcf55` | first_clause_hold | 2 | 47 | 0.917 | 0.800 | audio_sent | 28963 |
| 7 | `r5c46def6d1d0` | first_clause_hold | 2 | 67 | 0.919 | 0.810 | audio_sent | 28989 |
| 8 | `r91c518e893b9` | first_clause_hold | 2 | 40 | 0.914 | 0.809 | audio_sent | 29010 |
| 9 | `rd3de965e1a8a` | first_clause_hold | 2 | 53 | 0.912 | 0.806 | audio_sent | 29123 |
| 10 | `r98152385ac44` | first_clause_hold | 2 | 56 | 0.918 | 0.807 | audio_sent | 29167 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.393 | 0.393 | 0.393 | 0.365 | 0.393 | 8 | 0.393 |
| send -> first delta (TTFT) | 8 | 2.560 | 3.624 | 3.624 | 2.295 | 3.624 | 8 | 2.560 |
| eos -> first TTS request | 8 | 4.199 | 4.861 | 4.861 | 3.735 | 4.861 | 9 | 4.199 |
| eos -> first audio sent | 8 | 5.111 | 5.772 | 5.772 | 4.648 | 5.772 | 9 | 5.111 |
| first clause -> first audio | 8 | 0.913 | 0.919 | 0.919 | 0.803 | 0.919 | 10 | 0.917 |
| total (eos -> audio.end) | 8 | 22.82 | 54.53 | 54.53 | 5.41 | 54.53 | 9 | 22.82 |
| `behind` as % of the Pi's reply wall | 8 | 73.7 | 77.7 | 77.7 | 17.5 | 77.7 | 10 | 74.8 |
| Tier A tok/s while TTS runs | 8 | 4.76 | 10.52 | 10.52 | 3.84 | 10.52 | 10 | 4.76 |
| prompt tokens per turn | 8 | 28943 | 29167 | 29167 | 28761 | 29167 | 10 | 28963 |
| cached tokens per turn | 8 | 28224 | 28224 | 28224 | 26656 | 28224 | 10 | 28224 |
| **uncached tokens per turn** (sum over requests) | 8 | 739 | 2105 | 2105 | 630 | 2105 | 10 | 765 |
| **uncached tokens per request** | 8 | 369.5 | 2105.0 | 2105.0 | 315.0 | 2105.0 | 10 | 382.5 |
| recall hits | 8 | 6 | 7 | 7 | 4 | 7 | 10 | 6 |
| recall embed ms | 8 | 24.613 | 28.641 | 28.641 | 12.227 | 28.641 | 10 | 24.613 |
| recall query ms | 8 | 4.757 | 5.924 | 5.924 | 2.328 | 5.924 | 10 | 4.757 |
| **recall total ms** | 8 | 27.352 | 33.533 | 33.533 | 14.711 | 33.533 | 10 | 27.352 |
| requests per turn | 8 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 8 | 53 | 75 | 75 | 37 | 75 | 10 | 55 |
| hold s | 8 | 0.800 | 0.810 | 0.810 | 0.000 | 0.810 | 10 | 0.807 |
| continuation prompt tokens | 7 | 28963 | 29167 | 29167 | 28854 | 29167 | 9 | 28963 |

- **underruns**: 18 over the 8 clean turns; 23 over all 10 joined turns (per turn: [1, 2, 0, 5, 1, 4, 3, 0, 4, 3])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 247.0, max 2105.0, budget 500; requests over budget: [1]
- **uncached tokens per turn (all requests)**: min 494, max 2105
- **cached tokens**: [26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 33.533 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:daemon-stale rest:awake floor:solo admission:queued', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)

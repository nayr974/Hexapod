# check1 (as it will run: no fixture write, no keepalive): per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r108bd114471a` | y | 0.394 | 1.768 | 2.677 | 3.582 | 0.905 | 8.04 | 0 | 59.2 | 1.04 | 29130 | 28224 | 906 |
| 2 | `r084744e4b4b8` | **n** | - | - | 3.498 | 6.637 | 3.139 | 31.91 | 1 | 22.4 | 2.46 | 29190 | 28224 | 966 |
| 3 | `r60be8bfbceeb` | y | 0.393 | 0.730 | 1.828 | 2.746 | 0.918 | 21.72 | 1 | 49.4 | 4.28 | 29185 | 28224 | 961 |
| 4 | `r7ef5f2881a7b` | y | 0.393 | 1.424 | 1.916 | 2.833 | 0.916 | 10.30 | 2 | 71.2 | 3.04 | 29151 | 28224 | 927 |
| 5 | `rafad60aaf752` | y | 0.365 | 0.746 | 2.424 | 3.338 | 0.914 | 45.58 | 6 | 84.3 | 1.65 | 29384 | 28224 | 1160 |
| 6 | `r4b72bf738bf0` | y | 0.396 | 0.773 | 9.674 | 11.235 | 1.562 | 24.13 | 0 | 48.5 | 1.34 | 29270 | 28224 | 1046 |
| 7 | `rf106ac6cbee5` | y | 0.393 | 2.620 | 4.638 | 6.572 | 1.934 | 29.30 | 1 | 70.1 | 3.31 | 28680 | 28224 | 456 |
| 8 | `rc113b1ef79a1` | **n** | - | - | 1.100 | 2.385 | 1.285 | 20.62 | 4 | 23.8 | 4.11 | 28698 | 28224 | 474 |
| 9 | `rc6a98e924895` | y | 0.397 | 1.503 | 2.397 | 3.313 | 0.916 | 26.02 | 4 | 75.0 | 5.53 | 28766 | 28224 | 542 |
| 10 | `r2e076d487720` | y | 0.365 | 1.918 | 9.516 | 10.569 | 1.052 | 83.43 | 2 | 73.5 | 4.35 | 28786 | 28224 | 562 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r108bd114471a` | 2 | 29130 | 28224 | 906 | 453.0 | **y** | 4 | 14.421 | 1.286 | 15.707 | 398 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r084744e4b4b8` | 2 | 29190 | 28224 | 966 | 483.0 | **y** | 4 | 31.564 | 2.751 | 34.315 | 406 | (hit) | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r60be8bfbceeb` | 2 | 29185 | 28224 | 961 | 480.5 | **y** | 7 | 9.025 | 1.626 | 10.651 | 622 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r7ef5f2881a7b` | 2 | 29151 | 28224 | 927 | 463.5 | **y** | 5 | 14.724 | 1.810 | 16.534 | 443 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rafad60aaf752` | 2 | 29384 | 28224 | 1160 | 580.0 | **n** | 6 | 16.802 | 3.869 | 20.671 | 576 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r4b72bf738bf0` | 2 | 29270 | 28224 | 1046 | 523.0 | **n** | 7 | 8.520 | 3.148 | 11.668 | 587 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rf106ac6cbee5` | 2 | 28680 | 28224 | 456 | 228.0 | **y** | 7 | 13.104 | 1.433 | 14.537 | 488 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rc113b1ef79a1` | 2 | 28698 | 28224 | 474 | 237.0 | **y** | 6 | 30.382 | 4.553 | 34.935 | 464 | (hit) | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rc6a98e924895` | 2 | 28766 | 28224 | 542 | 271.0 | **y** | 7 | 10.322 | 1.788 | 12.110 | 625 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r2e076d487720` | 2 | 28786 | 28224 | 562 | 281.0 | **y** | 6 | 19.602 | 1.902 | 21.504 | 590 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r108bd114471a` | first_clause_hold | 2 | 44 | 0.905 | 0.803 | audio_sent | 29130 |
| 2 | `r084744e4b4b8` | first_clause_hold | 2 | 107 | 3.139 | 0.957 | audio_sent | 29190 |
| 3 | `r60be8bfbceeb` | first_clause_hold | 2 | 43 | 0.918 | 0.808 | audio_sent | 29185 |
| 4 | `r7ef5f2881a7b` | first_clause_hold | 2 | 23 | 0.916 | 0.796 | audio_sent | 29151 |
| 5 | `rafad60aaf752` | first_clause_hold | 2 | 54 | 0.914 | 0.806 | audio_sent | 29205 |
| 6 | `r4b72bf738bf0` | first_clause_hold | 2 | 81 | 1.562 | 0.840 | audio_sent | 29270 |
| 7 | `rf106ac6cbee5` | first_clause_hold | 2 | 134 | 1.934 | 0.800 | audio_sent | 28680 |
| 8 | `rc113b1ef79a1` | first_clause_hold | 2 | 21 | 1.285 | 1.067 | audio_sent | 28698 |
| 9 | `rc6a98e924895` | first_clause_hold | 2 | 22 | 0.916 | 0.801 | audio_sent | 28766 |
| 10 | `r2e076d487720` | first_clause_hold | 2 | 37 | 1.052 | 0.910 | audio_sent | 28786 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 8 | 0.393 | 0.397 | 0.397 | 0.365 | 0.397 | 8 | 0.393 |
| send -> first delta (TTFT) | 8 | 1.424 | 2.620 | 2.620 | 0.730 | 2.620 | 8 | 1.424 |
| eos -> first TTS request | 8 | 2.424 | 9.674 | 9.674 | 1.828 | 9.674 | 10 | 2.677 |
| eos -> first audio sent | 8 | 3.338 | 11.235 | 11.235 | 2.746 | 11.235 | 10 | 3.582 |
| first clause -> first audio | 8 | 0.916 | 1.934 | 1.934 | 0.905 | 1.934 | 10 | 1.052 |
| total (eos -> audio.end) | 8 | 24.13 | 83.43 | 83.43 | 8.04 | 83.43 | 10 | 26.02 |
| `behind` as % of the Pi's reply wall | 8 | 70.1 | 84.3 | 84.3 | 48.5 | 84.3 | 10 | 70.1 |
| Tier A tok/s while TTS runs | 8 | 3.04 | 5.53 | 5.53 | 1.04 | 5.53 | 10 | 3.31 |
| prompt tokens per turn | 8 | 29130 | 29384 | 29384 | 28680 | 29384 | 10 | 29151 |
| cached tokens per turn | 8 | 28224 | 28224 | 28224 | 28224 | 28224 | 10 | 28224 |
| **uncached tokens per turn** (sum over requests) | 8 | 906 | 1160 | 1160 | 456 | 1160 | 10 | 927 |
| **uncached tokens per request** | 8 | 453.0 | 580.0 | 580.0 | 228.0 | 580.0 | 10 | 463.5 |
| recall hits | 8 | 6 | 7 | 7 | 4 | 7 | 10 | 6 |
| recall embed ms | 8 | 13.104 | 19.602 | 19.602 | 8.520 | 19.602 | 10 | 14.724 |
| recall query ms | 8 | 1.788 | 3.869 | 3.869 | 1.286 | 3.869 | 10 | 1.902 |
| **recall total ms** | 8 | 14.537 | 21.504 | 21.504 | 10.651 | 21.504 | 10 | 16.534 |
| requests per turn | 8 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 8 | 43 | 134 | 134 | 22 | 134 | 10 | 44 |
| hold s | 8 | 0.803 | 0.910 | 0.910 | 0.796 | 0.910 | 10 | 0.808 |
| continuation prompt tokens | 8 | 29130 | 29270 | 29270 | 28680 | 29270 | 10 | 29151 |

- **underruns**: 16 over the 8 clean turns; 21 over all 10 joined turns (per turn: [0, 1, 1, 2, 6, 0, 1, 4, 4, 2])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 228.0, max 580.0, budget 500; requests over budget: [5, 6]
- **uncached tokens per turn (all requests)**: min 456, max 1160
- **cached tokens**: [28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 34.935 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:solo']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:solo', 'presence:daemon-stale rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

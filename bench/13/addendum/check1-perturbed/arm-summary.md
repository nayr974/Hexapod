# check1 (as it will run: no fixture write, no keepalive): per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r919ea56f657b` | y | 0.393 | 2.568 | 3.263 | 4.161 | 0.898 | 9.79 | 2 | 65.9 | 2.49 | 27247 | 26656 | 591 |
| 2 | `r06c6009e8b65` | **n** | - | - | 1.969 | 5.343 | 3.374 | 42.87 | 0 | 27.3 | 4.16 | 27295 | 26656 | 639 |
| 3 | `rcda049a3e1b3` | y | 0.394 | 3.207 | 5.540 | 6.798 | 1.258 | 23.23 | 1 | 34.9 | 3.56 | 27394 | 26656 | 738 |
| 4 | `rc2a2cc742431` | **n** | - | - | - | - | - | - | 2 | 0.0 | 10.09 | 27200 | 25088 | 2112 |
| 5 | `rb1f6d925eaaf` | y | 0.388 | 1.120 | 4.135 | - | - | - | 2 | 0.0 | 3.62 | 27421 | 26656 | 765 |
| 6 | `r22c6633d75bf` | y | 0.405 | 2.721 | 3.998 | - | - | - | 0 | 0.0 | 1.88 | 27462 | 26656 | 806 |
| 7 | `re7838b8c2719` | y | 0.394 | 1.247 | 4.459 | - | - | - | 0 | 0.0 | 2.58 | 27482 | 26656 | 826 |
| 8 | `r1fa16e4cf27d` | **n** | - | - | 1.138 | 12.859 | 11.721 | 30.07 | 0 | 21.3 | 2.92 | 28679 | 28224 | 455 |
| 9 | `r029f7513c49f` | y | 0.372 | 1.447 | 3.327 | 4.466 | 1.139 | 22.81 | 1 | 72.3 | 4.13 | 28710 | 28224 | 486 |
| 10 | `re304606f5a53` | y | 0.397 | 2.156 | 4.277 | 5.635 | 1.359 | 25.98 | 1 | 70.9 | 3.29 | 28737 | 28224 | 513 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r919ea56f657b` | 2 | 27247 | 26656 | 591 | 295.5 | **y** | 4 | 14.348 | 1.454 | 15.802 | 398 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r06c6009e8b65` | 2 | 27295 | 26656 | 639 | 319.5 | **y** | 4 | 27.328 | 2.872 | 30.200 | 406 | (hit) | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rcda049a3e1b3` | 2 | 27394 | 26656 | 738 | 369.0 | **y** | 7 | 14.315 | 2.893 | 17.208 | 622 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `rc2a2cc742431` | 1 | 27200 | 25088 | 2112 | 2112.0 | **n** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rb1f6d925eaaf` | 2 | 27421 | 26656 | 765 | 382.5 | **y** | 7 | 22.953 | 3.917 | 26.870 | 547 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r22c6633d75bf` | 2 | 27462 | 26656 | 806 | 403.0 | **y** | 6 | 21.831 | 4.122 | 25.953 | 511 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `re7838b8c2719` | 2 | 27482 | 26656 | 826 | 413.0 | **y** | 7 | 16.203 | 3.222 | 19.425 | 488 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r1fa16e4cf27d` | 2 | 28679 | 28224 | 455 | 227.5 | **y** | 7 | 18.684 | 3.358 | 22.042 | 530 | (hit) | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r029f7513c49f` | 2 | 28710 | 28224 | 486 | 243.0 | **y** | 6 | 19.676 | 3.150 | 22.826 | 625 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `re304606f5a53` | 2 | 28737 | 28224 | 513 | 256.5 | **y** | 6 | 20.210 | 3.065 | 23.275 | 590 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r919ea56f657b` | first_clause_hold | 2 | 38 | 0.898 | 0.792 | audio_sent | 27247 |
| 2 | `r06c6009e8b65` | first_clause_hold | 2 | 31 | 3.374 | 3.160 | audio_sent | 27295 |
| 3 | `rcda049a3e1b3` | first_clause_hold | 2 | 45 | 1.258 | 1.043 | audio_sent | 27394 |
| 4 | `rc2a2cc742431` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 5 | `rb1f6d925eaaf` | first_clause_hold | 2 | 43 | - | 4.001 | cap | 27421 |
| 6 | `r22c6633d75bf` | first_clause_hold | 2 | 35 | - | 4.001 | cap | 27462 |
| 7 | `re7838b8c2719` | first_clause_hold | 2 | 57 | - | 4.001 | cap | 27482 |
| 8 | `r1fa16e4cf27d` | first_clause_hold | 2 | 68 | 11.721 | 4.002 | cap | 28679 |
| 9 | `r029f7513c49f` | first_clause_hold | 2 | 78 | 1.139 | 0.803 | audio_sent | 28710 |
| 10 | `re304606f5a53` | first_clause_hold | 2 | 104 | 1.359 | 0.795 | audio_sent | 28737 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.394 | 0.405 | 0.405 | 0.372 | 0.405 | 7 | 0.394 |
| send -> first delta (TTFT) | 7 | 2.156 | 3.207 | 3.207 | 1.120 | 3.207 | 7 | 2.156 |
| eos -> first TTS request | 7 | 4.135 | 5.540 | 5.540 | 3.263 | 5.540 | 9 | 3.998 |
| eos -> first audio sent | 4 | 4.466 | 6.798 | 6.798 | 4.161 | 6.798 | 6 | 5.635 |
| first clause -> first audio | 4 | 1.139 | 1.359 | 1.359 | 0.898 | 1.359 | 6 | 1.359 |
| total (eos -> audio.end) | 4 | 22.81 | 25.98 | 25.98 | 9.79 | 25.98 | 6 | 25.98 |
| `behind` as % of the Pi's reply wall | 7 | 34.9 | 72.3 | 72.3 | 0.0 | 72.3 | 10 | 27.3 |
| Tier A tok/s while TTS runs | 7 | 3.29 | 4.13 | 4.13 | 1.88 | 4.13 | 10 | 3.56 |
| prompt tokens per turn | 7 | 27462 | 28737 | 28737 | 27247 | 28737 | 10 | 27462 |
| cached tokens per turn | 7 | 26656 | 28224 | 28224 | 26656 | 28224 | 10 | 26656 |
| **uncached tokens per turn** (sum over requests) | 7 | 738 | 826 | 826 | 486 | 826 | 10 | 738 |
| **uncached tokens per request** | 7 | 369.0 | 413.0 | 413.0 | 243.0 | 413.0 | 10 | 369.0 |
| recall hits | 7 | 6 | 7 | 7 | 4 | 7 | 10 | 6 |
| recall embed ms | 7 | 19.676 | 22.953 | 22.953 | 14.315 | 22.953 | 10 | 19.676 |
| recall query ms | 7 | 3.150 | 4.122 | 4.122 | 1.454 | 4.122 | 10 | 3.150 |
| **recall total ms** | 7 | 22.826 | 26.870 | 26.870 | 15.802 | 26.870 | 10 | 22.826 |
| requests per turn | 7 | 2 | 2 | 2 | 2 | 2 | 10 | 2 |
| first clause chars | 7 | 45 | 104 | 104 | 35 | 104 | 10 | 45 |
| hold s | 7 | 1.043 | 4.001 | 4.001 | 0.792 | 4.001 | 10 | 3.160 |
| continuation prompt tokens | 7 | 27462 | 28737 | 28737 | 27247 | 28737 | 9 | 27462 |

- **underruns**: 7 over the 7 clean turns; 9 over all 10 joined turns (per turn: [2, 0, 1, 2, 2, 0, 0, 0, 1, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 227.5, max 2112.0, budget 500; requests over budget: [4]
- **uncached tokens per turn (all requests)**: min 455, max 2112
- **cached tokens**: [25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 30.200 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:solo']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:solo', 'presence:daemon-stale rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

# partF-ten-turns: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r5010d2cabc75` | y | 0.393 | 1.765 | 2.469 | 3.422 | 0.953 | 5.14 | 0 | 46.7 | 0.29 | 17668 | 17248 | 420 |
| 2 | `r9f86d8125fc5` | y | 0.394 | 1.676 | 2.174 | 3.172 | 0.997 | 20.05 | 3 | 80.5 | 4.24 | 19248 | 18816 | 432 |
| 3 | `r50e14fd536a9` | y | 0.393 | 17.256 | 18.009 | 19.717 | 1.708 | 21.20 | 2 | 33.3 | 9.02 | 21007 | 20384 | 623 |
| 4 | `r6be43d0e75d9` | y | 0.393 | 1.630 | 3.244 | 4.175 | 0.931 | 14.14 | 3 | 72.7 | 1.28 | 22394 | 21952 | 442 |
| 5 | `r0a40b143242d` | y | 0.393 | 1.638 | 3.027 | 3.624 | 0.597 | 8.40 | 0 | 38.5 | 2.25 | 23941 | 23520 | 421 |
| 6 | `r52635bad7f4e` | y | 0.393 | 12.887 | 15.656 | 18.250 | 2.594 | 26.94 | 2 | 12.2 | 0.79 | 27167 | 26656 | 511 |
| 7 | `rb0dca298c6b3` | y | 0.477 | 6.093 | 7.605 | 11.330 | 3.726 | 27.69 | 2 | 66.6 | 1.80 | 28689 | 28224 | 465 |
| 8 | `rb4eb2bc99f4d` | **n** | - | - | - | - | 0.916 | - | 0 | 80.5 | 0.95 | 17653 | 17248 | 405 |
| 9 | `r1173eb94f302` | y | 0.417 | 4.506 | 5.964 | 10.593 | 4.629 | 29.13 | 4 | 25.8 | 2.56 | 20832 | 20384 | 448 |
| 10 | `rf406e79e09ee` | y | 0.396 | 1.603 | 3.718 | 4.631 | 0.913 | 19.43 | - | - | 2.46 | 22399 | 21952 | 447 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r5010d2cabc75` | 2 | 17668 | 17248 | 420 | 210.0 | **y** | 6 | 20.480 | 7.270 | 27.750 | 492 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r9f86d8125fc5` | 2 | 19248 | 18816 | 432 | 216.0 | **y** | 6 | 17.763 | 12.892 | 30.655 | 580 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r50e14fd536a9` | 1 | 21007 | 20384 | 623 | 623.0 | **n** | 7 | 19.674 | 4.570 | 24.244 | 620 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r6be43d0e75d9` | 2 | 22394 | 21952 | 442 | 221.0 | **y** | 7 | 22.943 | 4.813 | 27.756 | 542 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r0a40b143242d` | 2 | 23941 | 23520 | 421 | 210.5 | **y** | 7 | 18.058 | 6.561 | 24.619 | 546 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r52635bad7f4e` | 2 | 27167 | 26656 | 511 | 255.5 | **y** | 7 | 26.991 | 8.875 | 35.866 | 585 | (hit) | `presence:daemon-stale rest:awake floor:solo admission:queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rb0dca298c6b3` | 2 | 28689 | 28224 | 465 | 232.5 | **y** | 7 | 20.916 | 8.682 | 29.598 | 484 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rb4eb2bc99f4d` | 2 | 17653 | 17248 | 405 | 202.5 | **y** | 5 | 21.266 | 4.874 | 26.140 | 412 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r1173eb94f302` | 2 | 20832 | 20384 | 448 | 224.0 | **y** | 6 | 23.286 | 5.959 | 29.245 | 625 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rf406e79e09ee` | 2 | 22399 | 21952 | 447 | 223.5 | **y** | 6 | 20.949 | 6.072 | 27.021 | 558 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r5010d2cabc75` | first_clause_hold | 2 | 45 | 0.953 | 0.837 | audio_sent | 17668 |
| 2 | `r9f86d8125fc5` | first_clause_hold | 2 | 36 | 0.997 | 0.887 | audio_sent | 19248 |
| 3 | `r50e14fd536a9` | first_clause_hold | 1 | 0 | 1.708 | 0.000 | - | - |
| 4 | `r6be43d0e75d9` | first_clause_hold | 2 | 94 | 0.931 | 0.817 | audio_sent | 22394 |
| 5 | `r0a40b143242d` | first_clause_hold | 2 | 62 | 0.597 | 0.848 | audio_sent | 23941 |
| 6 | `r52635bad7f4e` | first_clause_hold | 2 | 74 | 2.594 | 2.375 | audio_sent | 27167 |
| 7 | `rb0dca298c6b3` | first_clause_hold | 2 | 70 | 3.726 | 3.611 | audio_sent | 28689 |
| 8 | `rb4eb2bc99f4d` | first_clause_hold | 2 | 62 | 0.916 | 0.809 | audio_sent | 17653 |
| 9 | `r1173eb94f302` | first_clause_hold | 2 | 58 | 4.629 | 4.001 | cap | 20832 |
| 10 | `rf406e79e09ee` | first_clause_hold | 2 | 92 | 0.913 | 0.801 | audio_sent | 22399 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.393 | 0.477 | 0.477 | 0.393 | 0.477 | 9 | 0.393 |
| send -> first delta (TTFT) | 9 | 1.765 | 17.256 | 17.256 | 1.603 | 17.256 | 9 | 1.765 |
| eos -> first TTS request | 9 | 3.718 | 18.009 | 18.009 | 2.174 | 18.009 | 9 | 3.718 |
| eos -> first audio sent | 9 | 4.631 | 19.717 | 19.717 | 3.172 | 19.717 | 9 | 4.631 |
| first clause -> first audio | 9 | 0.997 | 4.629 | 4.629 | 0.597 | 4.629 | 10 | 0.997 |
| total (eos -> audio.end) | 9 | 20.05 | 29.13 | 29.13 | 5.14 | 29.13 | 9 | 20.05 |
| `behind` as % of the Pi's reply wall | 8 | 38.5 | 80.5 | 80.5 | 12.2 | 80.5 | 9 | 46.7 |
| Tier A tok/s while TTS runs | 9 | 2.25 | 9.02 | 9.02 | 0.29 | 9.02 | 10 | 2.25 |
| prompt tokens per turn | 9 | 22394 | 28689 | 28689 | 17668 | 28689 | 10 | 22394 |
| cached tokens per turn | 9 | 21952 | 28224 | 28224 | 17248 | 28224 | 10 | 21952 |
| **uncached tokens per turn** (sum over requests) | 9 | 447 | 623 | 623 | 420 | 623 | 10 | 447 |
| **uncached tokens per request** | 9 | 223.5 | 623.0 | 623.0 | 210.0 | 623.0 | 10 | 223.5 |
| recall hits | 9 | 7 | 7 | 7 | 6 | 7 | 10 | 7 |
| recall embed ms | 9 | 20.916 | 26.991 | 26.991 | 17.763 | 26.991 | 10 | 20.949 |
| recall query ms | 9 | 6.561 | 12.892 | 12.892 | 4.570 | 12.892 | 10 | 6.561 |
| **recall total ms** | 9 | 27.756 | 35.866 | 35.866 | 24.244 | 35.866 | 10 | 27.756 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 62 | 94 | 94 | 0 | 94 | 10 | 62 |
| hold s | 9 | 0.848 | 4.001 | 4.001 | 0.000 | 4.001 | 10 | 0.848 |
| continuation prompt tokens | 8 | 22394 | 28689 | 28689 | 17668 | 28689 | 9 | 22394 |

- **underruns**: 16 over the 8 clean turns; 16 over all 9 joined turns (per turn: [0, 3, 2, 3, 0, 2, 2, 0, 4])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 202.5, max 623.0, budget 500; requests over budget: [3]
- **uncached tokens per turn (all requests)**: min 405, max 623
- **cached tokens**: [17248, 18816, 20384, 21952, 23520, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 35.866 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:solo']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:solo', 'presence:daemon-stale rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

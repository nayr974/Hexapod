# Part F arm 2: first_clause_hold (BRAIN_DECODE_PACING=first_clause_hold), gates shadow, recall live, blocks populated: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1fbbe00d101a` | y | 0.366 | 1.201 | 2.360 | 4.049 | 1.689 | 7.71 | 0 | 44.8 | 10.03 | 16175 | 15680 | 495 |
| 2 | `r43b1cc52a53b` | y | 0.393 | 1.193 | 3.573 | 6.252 | 2.680 | 23.05 | 1 | 66.2 | 6.53 | 32370 | 31360 | 1010 |
| 3 | `r6ebd8a565c12` | y | 0.393 | 1.190 | 2.979 | 6.362 | 3.383 | 11.65 | 2 | 41.5 | 6.62 | 32239 | 31360 | 879 |
| 4 | `r1a3d65c9ecaf` | **n** | - | - | 1.509 | 2.297 | 0.788 | 3.76 | 1 | 0.0 | 5.24 | 15969 | 15680 | 289 |
| 5 | `rdc5da65d2879` | y | 0.365 | 0.330 | 3.404 | 5.312 | 1.908 | 27.67 | 4 | 69.8 | 5.91 | 32288 | 31360 | 928 |
| 6 | `rba25ab2f6ae8` | y | 0.393 | 1.166 | 2.446 | 6.172 | 3.726 | 23.01 | 2 | 63.0 | 6.52 | 32126 | 31360 | 766 |
| 7 | `rd0c8b30739e0` | y | 0.392 | 1.132 | 2.820 | 6.309 | 3.489 | 34.53 | 3 | 69.7 | 6.11 | 32098 | 31360 | 738 |
| 8 | `r7003c34ea8fd` | y | 0.392 | 0.336 | 1.953 | 2.744 | 0.791 | 4.56 | 3 | 44.8 | 10.49 | 16127 | 15680 | 447 |
| 9 | `r245fb7a37433` | y | 0.373 | 1.165 | 2.626 | 6.341 | 3.715 | 31.58 | 1 | 68.2 | 6.32 | 32158 | 31360 | 798 |
| 10 | `r9cb77591942f` | y | 0.397 | 1.219 | 3.100 | 6.359 | 3.259 | 124.52 | - | - | 6.15 | 32358 | 31360 | 998 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1fbbe00d101a` | 1 | 16175 | 15680 | 495 | 495.0 | **y** | 5 | 20.047 | 2.513 | 22.560 | 504 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r43b1cc52a53b` | 2 | 32370 | 31360 | 1010 | 505.0 | **n** | 4 | 19.171 | 2.723 | 21.894 | 509 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r6ebd8a565c12` | 2 | 32239 | 31360 | 879 | 439.5 | **y** | 3 | 20.038 | 3.252 | 23.290 | 390 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r1a3d65c9ecaf` | 1 | 15969 | 15680 | 289 | 289.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `queued` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `rdc5da65d2879` | 2 | 32288 | 31360 | 928 | 464.0 | **y** | 5 | 9.184 | 1.264 | 10.448 | 484 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `rba25ab2f6ae8` | 2 | 32126 | 31360 | 766 | 383.0 | **y** | 4 | 23.819 | 3.113 | 26.932 | 218 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rd0c8b30739e0` | 2 | 32098 | 31360 | 738 | 369.0 | **y** | 4 | 18.825 | 2.178 | 21.003 | 196 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r7003c34ea8fd` | 1 | 16127 | 15680 | 447 | 447.0 | **y** | 4 | 6.926 | 1.335 | 8.261 | 389 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r245fb7a37433` | 2 | 32158 | 31360 | 798 | 399.0 | **y** | 4 | 30.849 | 2.275 | 33.124 | 255 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r9cb77591942f` | 2 | 32358 | 31360 | 998 | 499.0 | **y** | 4 | 27.145 | 4.050 | 31.195 | 472 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r1fbbe00d101a` | first_clause_hold | 1 | 29 | 1.689 | 0.000 | - | - |
| 2 | `r43b1cc52a53b` | first_clause_hold | 2 | 80 | 2.680 | 0.753 | audio_sent | 16205 |
| 3 | `r6ebd8a565c12` | first_clause_hold | 2 | 63 | 3.383 | 0.504 | audio_sent | 16127 |
| 4 | `r1a3d65c9ecaf` | first_clause_hold | 1 | 16 | 0.788 | 0.000 | - | - |
| 5 | `rdc5da65d2879` | first_clause_hold | 2 | 62 | 1.908 | 0.753 | audio_sent | 16164 |
| 6 | `rba25ab2f6ae8` | first_clause_hold | 2 | 32 | 3.726 | 0.000 | audio_sent | 16083 |
| 7 | `rd0c8b30739e0` | first_clause_hold | 2 | 58 | 3.489 | 0.252 | audio_sent | 16069 |
| 8 | `r7003c34ea8fd` | first_clause_hold | 1 | 38 | 0.791 | 0.000 | - | - |
| 9 | `r245fb7a37433` | first_clause_hold | 2 | 59 | 3.715 | 0.000 | audio_sent | 16099 |
| 10 | `r9cb77591942f` | first_clause_hold | 2 | 82 | 3.259 | 0.502 | audio_sent | 16199 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.392 | 0.397 | 0.397 | 0.365 | 0.397 | 9 | 0.392 |
| send -> first delta (TTFT) | 9 | 1.166 | 1.219 | 1.219 | 0.330 | 1.219 | 9 | 1.166 |
| eos -> first TTS request | 9 | 2.820 | 3.573 | 3.573 | 1.953 | 3.573 | 10 | 2.820 |
| eos -> first audio sent | 9 | 6.252 | 6.362 | 6.362 | 2.744 | 6.362 | 10 | 6.252 |
| first clause -> first audio | 9 | 3.259 | 3.726 | 3.726 | 0.791 | 3.726 | 10 | 3.259 |
| total (eos -> audio.end) | 9 | 23.05 | 124.52 | 124.52 | 4.56 | 124.52 | 10 | 23.05 |
| `behind` as % of the Pi's reply wall | 8 | 63.0 | 69.8 | 69.8 | 41.5 | 69.8 | 9 | 63.0 |
| Tier A tok/s while TTS runs | 9 | 6.52 | 10.49 | 10.49 | 5.91 | 10.49 | 10 | 6.52 |
| prompt tokens per turn | 9 | 32158 | 32370 | 32370 | 16127 | 32370 | 10 | 32158 |
| cached tokens per turn | 9 | 31360 | 31360 | 31360 | 15680 | 31360 | 10 | 31360 |
| **uncached tokens per turn** (sum over requests) | 9 | 798 | 1010 | 1010 | 447 | 1010 | 10 | 798 |
| **uncached tokens per request** | 9 | 447.0 | 505.0 | 505.0 | 369.0 | 505.0 | 10 | 447.0 |
| recall hits | 9 | 4 | 5 | 5 | 3 | 5 | 10 | 4 |
| recall embed ms | 9 | 20.038 | 30.849 | 30.849 | 6.926 | 30.849 | 10 | 20.038 |
| recall query ms | 9 | 2.513 | 4.050 | 4.050 | 1.264 | 4.050 | 10 | 2.513 |
| **recall total ms** | 9 | 22.560 | 33.124 | 33.124 | 8.261 | 33.124 | 10 | 22.560 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 59 | 82 | 82 | 29 | 82 | 10 | 59 |
| hold s | 9 | 0.252 | 0.753 | 0.753 | 0.000 | 0.753 | 10 | 0.252 |
| continuation prompt tokens | 7 | 16127 | 16205 | 16205 | 16069 | 16205 | 7 | 16127 |

- **underruns**: 16 over the 8 clean turns; 17 over all 9 joined turns (per turn: [0, 1, 2, 1, 4, 2, 3, 3, 1])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 289.0, max 505.0, budget 500; requests over budget: [2]
- **uncached tokens per turn (all requests)**: min 289, max 1010
- **cached tokens**: [15680, 31360] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 33.124 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

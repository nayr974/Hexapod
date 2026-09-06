# poll: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r00b7b6f28d97` | y | 0.393 | 3.139 | 4.623 | 5.534 | 0.911 | 15.26 | 1 | 65.9 | 1.90 | 16023 | 15680 | 343 |
| 2 | `rc578ab9994e8` | **n** | - | - | 2.372 | 3.573 | 1.201 | 16.46 | 2 | 15.1 | 1.19 | 16024 | 15680 | 344 |
| 3 | `r3fd6eeb66768` | y | 0.396 | 1.837 | 3.636 | 4.652 | 1.016 | 24.30 | 0 | 73.8 | 3.70 | 16046 | 15680 | 366 |
| 4 | `r6e97f8bfa2b7` | **n** | - | - | - | - | 3.184 | - | 0 | 9.0 | 11.59 | 15841 | 14112 | 1729 |
| 5 | `r94c6ef32f4e7` | y | 0.390 | 29.051 | 29.503 | 32.325 | 2.822 | 226.69 | 6 | 96.5 | 0.21 | 16998 | 14112 | 2886 |
| 6 | `r77aee6f22fe3` | y | 0.365 | 2.001 | 3.957 | 5.303 | 1.345 | 12.37 | 1 | 55.7 | 1.34 | 16051 | 15680 | 371 |
| 7 | `rd4adb332a9fe` | y | 0.397 | 2.673 | 3.763 | 4.670 | 0.908 | 13.07 | 1 | 68.6 | 2.60 | 16015 | 15680 | 335 |
| 8 | `r75d1244c0999` | **n** | - | - | 2.180 | 6.616 | 4.436 | 17.19 | 3 | 16.0 | 1.58 | 16030 | 15680 | 350 |
| 9 | `rbe2dcb8e4711` | y | 0.373 | 1.169 | 2.442 | 3.345 | 0.904 | 36.01 | 5 | 78.1 | 5.20 | 16072 | 15680 | 392 |
| 10 | `r278183ae68ba` | y | 0.365 | 2.881 | 3.395 | 4.255 | 0.860 | 16.84 | 3 | 74.0 | 4.82 | 16070 | 15680 | 390 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r00b7b6f28d97` | 2 | 16023 | 15680 | 343 | 171.5 | **y** | 4 | 21.423 | 2.389 | 23.812 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `rc578ab9994e8` | 2 | 16024 | 15680 | 344 | 172.0 | **y** | 4 | 26.200 | 1.453 | 27.653 | 406 | (hit) | `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` | `presence:daemon-stale rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r3fd6eeb66768` | 2 | 16046 | 15680 | 366 | 183.0 | **y** | 5 | 16.706 | 2.161 | 18.867 | 506 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r6e97f8bfa2b7` | 1 | 15841 | 14112 | 1729 | 1729.0 | **n** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r94c6ef32f4e7` | 1 | 16998 | 14112 | 2886 | 2886.0 | **n** | 6 | 26.248 | 4.056 | 30.304 | 546 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r77aee6f22fe3` | 2 | 16051 | 15680 | 371 | 185.5 | **y** | 6 | 27.579 | 1.838 | 29.417 | 511 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `rd4adb332a9fe` | 2 | 16015 | 15680 | 335 | 167.5 | **y** | 6 | 22.550 | 3.723 | 26.273 | 431 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `r75d1244c0999` | 2 | 16030 | 15680 | 350 | 175.0 | **y** | 6 | 22.628 | 3.641 | 26.269 | 467 | (hit) | `presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued` | `presence:daemon-stale rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rbe2dcb8e4711` | 2 | 16072 | 15680 | 392 | 196.0 | **y** | 5 | 20.177 | 2.951 | 23.128 | 628 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r278183ae68ba` | 2 | 16070 | 15680 | 390 | 195.0 | **y** | 6 | 28.013 | 4.319 | 32.332 | 590 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r00b7b6f28d97` | first_clause_hold | 2 | 69 | 0.911 | 1.004 | audio_sent | 16023 |
| 2 | `rc578ab9994e8` | first_clause_hold | 2 | 61 | 1.201 | 1.255 | audio_sent | 16024 |
| 3 | `r3fd6eeb66768` | first_clause_hold | 2 | 93 | 1.016 | 1.005 | audio_sent | 16046 |
| 4 | `r6e97f8bfa2b7` | first_clause_hold | 1 | 20 | 3.184 | 0.000 | - | - |
| 5 | `r94c6ef32f4e7` | first_clause_hold | 1 | 0 | 2.822 | 0.000 | - | - |
| 6 | `r77aee6f22fe3` | first_clause_hold | 2 | 90 | 1.345 | 1.004 | audio_sent | 16051 |
| 7 | `rd4adb332a9fe` | first_clause_hold | 2 | 52 | 0.908 | 1.005 | audio_sent | 16015 |
| 8 | `r75d1244c0999` | first_clause_hold | 2 | 51 | 4.436 | 4.002 | cap | 16030 |
| 9 | `rbe2dcb8e4711` | first_clause_hold | 2 | 47 | 0.904 | 1.006 | audio_sent | 16072 |
| 10 | `r278183ae68ba` | first_clause_hold | 2 | 26 | 0.860 | 1.004 | audio_sent | 16070 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 7 | 0.390 | 0.397 | 0.397 | 0.365 | 0.397 | 7 | 0.390 |
| send -> first delta (TTFT) | 7 | 2.673 | 29.051 | 29.051 | 1.169 | 29.051 | 7 | 2.673 |
| eos -> first TTS request | 7 | 3.763 | 29.503 | 29.503 | 2.442 | 29.503 | 9 | 3.636 |
| eos -> first audio sent | 7 | 4.670 | 32.325 | 32.325 | 3.345 | 32.325 | 9 | 4.670 |
| first clause -> first audio | 7 | 0.911 | 2.822 | 2.822 | 0.860 | 2.822 | 10 | 1.201 |
| total (eos -> audio.end) | 7 | 16.84 | 226.69 | 226.69 | 12.37 | 226.69 | 9 | 16.84 |
| `behind` as % of the Pi's reply wall | 7 | 73.8 | 96.5 | 96.5 | 55.7 | 96.5 | 10 | 68.6 |
| Tier A tok/s while TTS runs | 7 | 2.60 | 5.20 | 5.20 | 0.21 | 5.20 | 10 | 2.60 |
| prompt tokens per turn | 7 | 16051 | 16998 | 16998 | 16015 | 16998 | 10 | 16046 |
| cached tokens per turn | 7 | 15680 | 15680 | 15680 | 14112 | 15680 | 10 | 15680 |
| **uncached tokens per turn** (sum over requests) | 7 | 371 | 2886 | 2886 | 335 | 2886 | 10 | 371 |
| **uncached tokens per request** | 7 | 185.5 | 2886.0 | 2886.0 | 167.5 | 2886.0 | 10 | 185.5 |
| recall hits | 7 | 6 | 6 | 6 | 4 | 6 | 10 | 6 |
| recall embed ms | 7 | 22.550 | 28.013 | 28.013 | 16.706 | 28.013 | 10 | 22.628 |
| recall query ms | 7 | 2.951 | 4.319 | 4.319 | 1.838 | 4.319 | 10 | 2.951 |
| **recall total ms** | 7 | 26.273 | 32.332 | 32.332 | 18.867 | 32.332 | 10 | 26.273 |
| requests per turn | 7 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 7 | 52 | 93 | 93 | 0 | 93 | 10 | 52 |
| hold s | 7 | 1.004 | 1.006 | 1.006 | 0.000 | 1.006 | 10 | 1.005 |
| continuation prompt tokens | 6 | 16051 | 16072 | 16072 | 16015 | 16072 | 8 | 16030 |

- **underruns**: 17 over the 7 clean turns; 22 over all 10 joined turns (per turn: [1, 2, 0, 0, 6, 1, 1, 3, 5, 3])
- **turns that finished**: 10 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 167.5, max 2886.0, budget 500; requests over budget: [4, 5]
- **uncached tokens per turn (all requests)**: min 335, max 2886
- **cached tokens**: [14112, 15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 32.332 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:margin:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:margin:ambient admission:queued', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)

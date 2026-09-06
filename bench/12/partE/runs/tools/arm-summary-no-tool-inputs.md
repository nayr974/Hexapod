# parte-tools: the five carried, tool-free inputs: per turn, and the percentiles

**Subset**: positions [1, 3, 5, 7, 9] of `run_ids.txt` (5 of 10 turns). The numbering is the whole arm's.

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | y | 0.393 | 26.022 | 26.708 | 29.853 | 3.145 | 34.04 | - | - | 9.39 | 16347 | 14112 | 2235 |
| 3 | `r80194b0c6b1e` | **n** | - | - | 1.177 | 11.336 | 10.160 | 27.24 | - | - | 3.30 | 16019 | 15680 | 339 |
| 5 | `r11c9aecfb70d` | y | 0.397 | 1.146 | 3.117 | 4.029 | 0.912 | 43.25 | - | - | 1.96 | 16245 | 14112 | 2133 |
| 7 | `r236a91edf5cd` | y | 0.366 | 2.723 | 4.236 | 4.830 | 0.594 | 33.61 | - | - | 4.43 | 16122 | 15680 | 442 |
| 9 | `r3557dacb1541` | y | 0.364 | 2.654 | 4.421 | 5.325 | 0.904 | 15.50 | - | - | 2.42 | 16036 | 15680 | 356 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | 1 | 16347 | 14112 | 2235 | 2235.0 | **n** | 4 | 21.342 | 3.512 | 24.854 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r80194b0c6b1e` | 2 | 16019 | 15680 | 339 | 169.5 | **y** | 4 | 27.460 | 3.229 | 30.689 | 406 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient admission:queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r11c9aecfb70d` | 2 | 16245 | 14112 | 2133 | 1066.5 | **n** | 4 | 16.990 | 1.626 | 18.616 | 474 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r236a91edf5cd` | 2 | 16122 | 15680 | 442 | 221.0 | **y** | 6 | 21.371 | 3.378 | 24.749 | 716 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r3557dacb1541` | 2 | 16036 | 15680 | 356 | 178.0 | **y** | 4 | 17.661 | 3.165 | 20.826 | 446 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | first_clause_hold | 1 | 0 | 3.145 | 0.000 | - | - |
| 3 | `r80194b0c6b1e` | first_clause_hold | 2 | 54 | 10.160 | 4.000 | cap | 16019 |
| 5 | `r11c9aecfb70d` | first_clause_hold | 2 | 63 | 0.912 | 1.003 | audio_sent | 16033 |
| 7 | `r236a91edf5cd` | first_clause_hold | 2 | 60 | 0.594 | 1.003 | audio_sent | 16122 |
| 9 | `r3557dacb1541` | first_clause_hold | 2 | 61 | 0.904 | 1.006 | audio_sent | 16036 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 4 | 0.366 | 0.397 | 0.397 | 0.364 | 0.397 | 4 | 0.366 |
| send -> first delta (TTFT) | 4 | 2.654 | 26.022 | 26.022 | 1.146 | 26.022 | 4 | 2.654 |
| eos -> first TTS request | 4 | 4.236 | 26.708 | 26.708 | 3.117 | 26.708 | 5 | 4.236 |
| eos -> first audio sent | 4 | 4.830 | 29.853 | 29.853 | 4.029 | 29.853 | 5 | 5.325 |
| first clause -> first audio | 4 | 0.904 | 3.145 | 3.145 | 0.594 | 3.145 | 5 | 0.912 |
| total (eos -> audio.end) | 4 | 33.61 | 43.25 | 43.25 | 15.50 | 43.25 | 5 | 33.61 |
| `behind` as % of the Pi's reply wall | 0 | - | - | - | - | - | 0 | - |
| Tier A tok/s while TTS runs | 4 | 2.42 | 9.39 | 9.39 | 1.96 | 9.39 | 5 | 3.30 |
| prompt tokens per turn | 4 | 16122 | 16347 | 16347 | 16036 | 16347 | 5 | 16122 |
| cached tokens per turn | 4 | 14112 | 15680 | 15680 | 14112 | 15680 | 5 | 15680 |
| **uncached tokens per turn** (sum over requests) | 4 | 442 | 2235 | 2235 | 356 | 2235 | 5 | 442 |
| **uncached tokens per request** | 4 | 221.0 | 2235.0 | 2235.0 | 178.0 | 2235.0 | 5 | 221.0 |
| recall hits | 4 | 4 | 6 | 6 | 4 | 6 | 5 | 4 |
| recall embed ms | 4 | 17.661 | 21.371 | 21.371 | 16.990 | 21.371 | 5 | 21.342 |
| recall query ms | 4 | 3.165 | 3.512 | 3.512 | 1.626 | 3.512 | 5 | 3.229 |
| **recall total ms** | 4 | 20.826 | 24.854 | 24.854 | 18.616 | 24.854 | 5 | 24.749 |
| requests per turn | 4 | 2 | 2 | 2 | 1 | 2 | 5 | 2 |
| first clause chars | 4 | 60 | 63 | 63 | 0 | 63 | 5 | 60 |
| hold s | 4 | 1.003 | 1.006 | 1.006 | 0.000 | 1.006 | 5 | 1.003 |
| continuation prompt tokens | 3 | 16036 | 16122 | 16122 | 16033 | 16122 | 4 | 16033 |

- **underruns**: 0 over the 0 clean turns; 0 over all 0 joined turns (per turn: [])
- **turns that finished**: 5 of 5 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 169.5, max 2235.0, budget 500; requests over budget: [1, 5]
- **uncached tokens per turn (all requests)**: min 339, max 2235
- **cached tokens**: [14112, 15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 5 rows, max total 30.689 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

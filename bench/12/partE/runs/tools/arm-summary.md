# parte-tools (all ten): per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | y | 0.393 | 26.022 | 26.708 | 29.853 | 3.145 | 34.04 | - | - | 9.39 | 16347 | 14112 | 2235 |
| 2 | `r12d7b36da7a5` | y | 0.365 | 16.209 | 18.066 | 21.771 | 3.706 | 77.18 | - | - | 1.79 | 16482 | 14112 | 2370 |
| 3 | `r80194b0c6b1e` | **n** | - | - | 1.177 | 11.336 | 10.160 | 27.24 | - | - | 3.30 | 16019 | 15680 | 339 |
| 4 | `r67301a7a88ca` | y | 0.393 | 1.978 | 4.063 | 5.081 | 1.018 | 27.48 | - | - | 4.28 | 16064 | 15680 | 384 |
| 5 | `r11c9aecfb70d` | y | 0.397 | 1.146 | 3.117 | 4.029 | 0.912 | 43.25 | - | - | 1.96 | 16245 | 14112 | 2133 |
| 6 | `r47c30d30532b` | y | 0.364 | - | - | - | - | - | - | - | - | 15941 | 14112 | 1829 |
| 7 | `r236a91edf5cd` | y | 0.366 | 2.723 | 4.236 | 4.830 | 0.594 | 33.61 | - | - | 4.43 | 16122 | 15680 | 442 |
| 8 | `rff625ef69402` | y | 0.364 | 5.842 | 16.485 | 20.206 | 3.721 | 33.07 | - | - | 2.57 | 16207 | 14112 | 2095 |
| 9 | `r3557dacb1541` | y | 0.364 | 2.654 | 4.421 | 5.325 | 0.904 | 15.50 | - | - | 2.42 | 16036 | 15680 | 356 |
| 10 | `rb589eb4239b6` | y | 0.392 | 1.972 | 2.956 | 3.872 | 0.916 | 38.25 | - | - | 3.46 | 16499 | 14112 | 2387 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | 1 | 16347 | 14112 | 2235 | 2235.0 | **n** | 4 | 21.342 | 3.512 | 24.854 | 398 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r12d7b36da7a5` | 1 | 16482 | 14112 | 2370 | 2370.0 | **n** | 3 | 22.829 | 2.303 | 25.132 | 596 | (hit) | `presence:daemon-stale rest:awake floor:classifier:respond` | `presence:daemon-stale rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `r80194b0c6b1e` | 2 | 16019 | 15680 | 339 | 169.5 | **y** | 4 | 27.460 | 3.229 | 30.689 | 406 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient admission:queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r67301a7a88ca` | 2 | 16064 | 15680 | 384 | 192.0 | **y** | 4 | 22.474 | 3.169 | 25.643 | 633 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r11c9aecfb70d` | 2 | 16245 | 14112 | 2133 | 1066.5 | **n** | 4 | 16.990 | 1.626 | 18.616 | 474 | (hit) | `presence:daemon-stale rest:awake floor:solo` | `presence:daemon-stale rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r47c30d30532b` | 1 | 15941 | 14112 | 1829 | 1829.0 | **n** | 2 | 28.262 | 4.315 | 32.577 | 254 | (hit) | `presence:present rest:awake floor:classifier:respond` | `presence:present rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r236a91edf5cd` | 2 | 16122 | 15680 | 442 | 221.0 | **y** | 6 | 21.371 | 3.378 | 24.749 | 716 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rff625ef69402` | 1 | 16207 | 14112 | 2095 | 2095.0 | **n** | 3 | 16.386 | 2.624 | 19.010 | 496 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r3557dacb1541` | 2 | 16036 | 15680 | 356 | 178.0 | **y** | 4 | 17.661 | 3.165 | 20.826 | 446 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rb589eb4239b6` | 2 | 16499 | 14112 | 2387 | 1193.5 | **n** | 4 | 19.545 | 3.820 | 23.365 | 500 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r1731e8f54e9e` | first_clause_hold | 1 | 0 | 3.145 | 0.000 | - | - |
| 2 | `r12d7b36da7a5` | first_clause_hold | 1 | 0 | 3.706 | 0.000 | - | - |
| 3 | `r80194b0c6b1e` | first_clause_hold | 2 | 54 | 10.160 | 4.000 | cap | 16019 |
| 4 | `r67301a7a88ca` | first_clause_hold | 2 | 75 | 1.018 | 1.003 | audio_sent | 16064 |
| 5 | `r11c9aecfb70d` | first_clause_hold | 2 | 63 | 0.912 | 1.003 | audio_sent | 16033 |
| 6 | `r47c30d30532b` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 7 | `r236a91edf5cd` | first_clause_hold | 2 | 60 | 0.594 | 1.003 | audio_sent | 16122 |
| 8 | `rff625ef69402` | first_clause_hold | 1 | 0 | 3.721 | 0.000 | - | - |
| 9 | `r3557dacb1541` | first_clause_hold | 2 | 61 | 0.904 | 1.006 | audio_sent | 16036 |
| 10 | `rb589eb4239b6` | first_clause_hold | 2 | 28 | 0.916 | 1.003 | audio_sent | 16023 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 9 | 0.366 | 0.397 | 0.397 | 0.364 | 0.397 | 9 | 0.366 |
| send -> first delta (TTFT) | 8 | 2.654 | 26.022 | 26.022 | 1.146 | 26.022 | 8 | 2.654 |
| eos -> first TTS request | 8 | 4.236 | 26.708 | 26.708 | 2.956 | 26.708 | 9 | 4.236 |
| eos -> first audio sent | 8 | 5.081 | 29.853 | 29.853 | 3.872 | 29.853 | 9 | 5.325 |
| first clause -> first audio | 8 | 0.916 | 3.721 | 3.721 | 0.594 | 3.721 | 9 | 1.018 |
| total (eos -> audio.end) | 8 | 33.61 | 77.18 | 77.18 | 15.50 | 77.18 | 9 | 33.61 |
| `behind` as % of the Pi's reply wall | 0 | - | - | - | - | - | 0 | - |
| Tier A tok/s while TTS runs | 8 | 2.57 | 9.39 | 9.39 | 1.79 | 9.39 | 9 | 3.30 |
| prompt tokens per turn | 9 | 16207 | 16499 | 16499 | 15941 | 16499 | 10 | 16207 |
| cached tokens per turn | 9 | 14112 | 15680 | 15680 | 14112 | 15680 | 10 | 14112 |
| **uncached tokens per turn** (sum over requests) | 9 | 2095 | 2387 | 2387 | 356 | 2387 | 10 | 2095 |
| **uncached tokens per request** | 9 | 1193.5 | 2370.0 | 2370.0 | 178.0 | 2370.0 | 10 | 1193.5 |
| recall hits | 9 | 4 | 6 | 6 | 2 | 6 | 10 | 4 |
| recall embed ms | 9 | 21.342 | 28.262 | 28.262 | 16.386 | 28.262 | 10 | 21.371 |
| recall query ms | 9 | 3.169 | 4.315 | 4.315 | 1.626 | 4.315 | 10 | 3.229 |
| **recall total ms** | 9 | 24.749 | 32.577 | 32.577 | 18.616 | 32.577 | 10 | 24.854 |
| requests per turn | 9 | 2 | 2 | 2 | 1 | 2 | 10 | 2 |
| first clause chars | 9 | 28 | 75 | 75 | 0 | 75 | 10 | 54 |
| hold s | 9 | 1.003 | 1.006 | 1.006 | 0.000 | 1.006 | 10 | 1.003 |
| continuation prompt tokens | 5 | 16036 | 16122 | 16122 | 16023 | 16122 | 6 | 16036 |

- **underruns**: 0 over the 0 clean turns; 0 over all 0 joined turns (per turn: [])
- **turns that finished**: 9 of 10 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'ERROR', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 169.5, max 2370.0, budget 500; requests over budget: [1, 2, 5, 6, 8, 10]
- **uncached tokens per turn (all requests)**: min 339, max 2387
- **cached tokens**: [14112, 15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 32.577 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:daemon-stale rest:awake floor:solo', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

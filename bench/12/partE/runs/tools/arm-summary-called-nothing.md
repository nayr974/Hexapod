# parte-tools: the four turns that called nothing: per turn, and the percentiles

**Subset**: positions [3, 4, 7, 9] of `run_ids.txt` (4 of 10 turns). The numbering is the whole arm's.

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | `r80194b0c6b1e` | **n** | - | - | 1.177 | 11.336 | 10.160 | 27.24 | - | - | 3.30 | 16019 | 15680 | 339 |
| 4 | `r67301a7a88ca` | y | 0.393 | 1.978 | 4.063 | 5.081 | 1.018 | 27.48 | - | - | 4.28 | 16064 | 15680 | 384 |
| 7 | `r236a91edf5cd` | y | 0.366 | 2.723 | 4.236 | 4.830 | 0.594 | 33.61 | - | - | 4.43 | 16122 | 15680 | 442 |
| 9 | `r3557dacb1541` | y | 0.364 | 2.654 | 4.421 | 5.325 | 0.904 | 15.50 | - | - | 2.42 | 16036 | 15680 | 356 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 3 | `r80194b0c6b1e` | 2 | 16019 | 15680 | 339 | 169.5 | **y** | 4 | 27.460 | 3.229 | 30.689 | 406 | (hit) | `presence:present rest:awake floor:shadow:margin:ambient admission:queued` | `presence:present rest:awake floor:shadow:margin:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r67301a7a88ca` | 2 | 16064 | 15680 | 384 | 192.0 | **y** | 4 | 22.474 | 3.169 | 25.643 | 633 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r236a91edf5cd` | 2 | 16122 | 15680 | 442 | 221.0 | **y** | 6 | 21.371 | 3.378 | 24.749 | 716 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `r3557dacb1541` | 2 | 16036 | 15680 | 356 | 178.0 | **y** | 4 | 17.661 | 3.165 | 20.826 | 446 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 3 | `r80194b0c6b1e` | first_clause_hold | 2 | 54 | 10.160 | 4.000 | cap | 16019 |
| 4 | `r67301a7a88ca` | first_clause_hold | 2 | 75 | 1.018 | 1.003 | audio_sent | 16064 |
| 7 | `r236a91edf5cd` | first_clause_hold | 2 | 60 | 0.594 | 1.003 | audio_sent | 16122 |
| 9 | `r3557dacb1541` | first_clause_hold | 2 | 61 | 0.904 | 1.006 | audio_sent | 16036 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 3 | 0.366 | 0.393 | 0.393 | 0.364 | 0.393 | 3 | 0.366 |
| send -> first delta (TTFT) | 3 | 2.654 | 2.723 | 2.723 | 1.978 | 2.723 | 3 | 2.654 |
| eos -> first TTS request | 3 | 4.236 | 4.421 | 4.421 | 4.063 | 4.421 | 4 | 4.063 |
| eos -> first audio sent | 3 | 5.081 | 5.325 | 5.325 | 4.830 | 5.325 | 4 | 5.081 |
| first clause -> first audio | 3 | 0.904 | 1.018 | 1.018 | 0.594 | 1.018 | 4 | 0.904 |
| total (eos -> audio.end) | 3 | 27.48 | 33.61 | 33.61 | 15.50 | 33.61 | 4 | 27.24 |
| `behind` as % of the Pi's reply wall | 0 | - | - | - | - | - | 0 | - |
| Tier A tok/s while TTS runs | 3 | 4.28 | 4.43 | 4.43 | 2.42 | 4.43 | 4 | 3.30 |
| prompt tokens per turn | 3 | 16064 | 16122 | 16122 | 16036 | 16122 | 4 | 16036 |
| cached tokens per turn | 3 | 15680 | 15680 | 15680 | 15680 | 15680 | 4 | 15680 |
| **uncached tokens per turn** (sum over requests) | 3 | 384 | 442 | 442 | 356 | 442 | 4 | 356 |
| **uncached tokens per request** | 3 | 192.0 | 221.0 | 221.0 | 178.0 | 221.0 | 4 | 178.0 |
| recall hits | 3 | 4 | 6 | 6 | 4 | 6 | 4 | 4 |
| recall embed ms | 3 | 21.371 | 22.474 | 22.474 | 17.661 | 22.474 | 4 | 21.371 |
| recall query ms | 3 | 3.169 | 3.378 | 3.378 | 3.165 | 3.378 | 4 | 3.169 |
| **recall total ms** | 3 | 24.749 | 25.643 | 25.643 | 20.826 | 25.643 | 4 | 24.749 |
| requests per turn | 3 | 2 | 2 | 2 | 2 | 2 | 4 | 2 |
| first clause chars | 3 | 61 | 75 | 75 | 60 | 75 | 4 | 60 |
| hold s | 3 | 1.003 | 1.006 | 1.006 | 1.003 | 1.006 | 4 | 1.003 |
| continuation prompt tokens | 3 | 16064 | 16122 | 16122 | 16036 | 16122 | 4 | 16036 |

- **underruns**: 0 over the 0 clean turns; 0 over all 0 joined turns (per turn: [])
- **turns that finished**: 4 of 4 (states: ['FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 169.5, max 221.0, budget 500; requests over budget: none
- **uncached tokens per turn (all requests)**: min 339, max 442
- **cached tokens**: [15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 4 rows, max total 30.689 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:shadow:margin:ambient admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

# parte-tools: the five tool-inviting inputs: per turn, and the percentiles

**Subset**: positions [2, 4, 6, 8, 10] of `run_ids.txt` (5 of 10 turns). The numbering is the whole arm's.

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | `r12d7b36da7a5` | y | 0.365 | 16.209 | 18.066 | 21.771 | 3.706 | 77.18 | - | - | 1.79 | 16482 | 14112 | 2370 |
| 4 | `r67301a7a88ca` | y | 0.393 | 1.978 | 4.063 | 5.081 | 1.018 | 27.48 | - | - | 4.28 | 16064 | 15680 | 384 |
| 6 | `r47c30d30532b` | y | 0.364 | - | - | - | - | - | - | - | - | 15941 | 14112 | 1829 |
| 8 | `rff625ef69402` | y | 0.364 | 5.842 | 16.485 | 20.206 | 3.721 | 33.07 | - | - | 2.57 | 16207 | 14112 | 2095 |
| 10 | `rb589eb4239b6` | y | 0.392 | 1.972 | 2.956 | 3.872 | 0.916 | 38.25 | - | - | 3.46 | 16499 | 14112 | 2387 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | `r12d7b36da7a5` | 1 | 16482 | 14112 | 2370 | 2370.0 | **n** | 3 | 22.829 | 2.303 | 25.132 | 596 | (hit) | `presence:daemon-stale rest:awake floor:classifier:respond` | `presence:daemon-stale rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `r67301a7a88ca` | 2 | 16064 | 15680 | 384 | 192.0 | **y** | 4 | 22.474 | 3.169 | 25.643 | 633 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r47c30d30532b` | 1 | 15941 | 14112 | 1829 | 1829.0 | **n** | 2 | 28.262 | 4.315 | 32.577 | 254 | (hit) | `presence:present rest:awake floor:classifier:respond` | `presence:present rest:awake floor:classifier:respond` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `rff625ef69402` | 1 | 16207 | 14112 | 2095 | 2095.0 | **n** | 3 | 16.386 | 2.624 | 19.010 | 496 | (hit) | `presence:present rest:awake floor:shadow:classifier:ambient` | `presence:present rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `rb589eb4239b6` | 2 | 16499 | 14112 | 2387 | 1193.5 | **n** | 4 | 19.545 | 3.820 | 23.365 | 500 | (hit) | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | `presence:daemon-stale rest:awake floor:shadow:classifier:ambient` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 2 | `r12d7b36da7a5` | first_clause_hold | 1 | 0 | 3.706 | 0.000 | - | - |
| 4 | `r67301a7a88ca` | first_clause_hold | 2 | 75 | 1.018 | 1.003 | audio_sent | 16064 |
| 6 | `r47c30d30532b` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 8 | `rff625ef69402` | first_clause_hold | 1 | 0 | 3.721 | 0.000 | - | - |
| 10 | `rb589eb4239b6` | first_clause_hold | 2 | 28 | 0.916 | 1.003 | audio_sent | 16023 |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 5 | 0.365 | 0.393 | 0.393 | 0.364 | 0.393 | 5 | 0.365 |
| send -> first delta (TTFT) | 4 | 1.978 | 16.209 | 16.209 | 1.972 | 16.209 | 4 | 1.978 |
| eos -> first TTS request | 4 | 4.063 | 18.066 | 18.066 | 2.956 | 18.066 | 4 | 4.063 |
| eos -> first audio sent | 4 | 5.081 | 21.771 | 21.771 | 3.872 | 21.771 | 4 | 5.081 |
| first clause -> first audio | 4 | 1.018 | 3.721 | 3.721 | 0.916 | 3.721 | 4 | 1.018 |
| total (eos -> audio.end) | 4 | 33.07 | 77.18 | 77.18 | 27.48 | 77.18 | 4 | 33.07 |
| `behind` as % of the Pi's reply wall | 0 | - | - | - | - | - | 0 | - |
| Tier A tok/s while TTS runs | 4 | 2.57 | 4.28 | 4.28 | 1.79 | 4.28 | 4 | 2.57 |
| prompt tokens per turn | 5 | 16207 | 16499 | 16499 | 15941 | 16499 | 5 | 16207 |
| cached tokens per turn | 5 | 14112 | 15680 | 15680 | 14112 | 15680 | 5 | 14112 |
| **uncached tokens per turn** (sum over requests) | 5 | 2095 | 2387 | 2387 | 384 | 2387 | 5 | 2095 |
| **uncached tokens per request** | 5 | 1829.0 | 2370.0 | 2370.0 | 192.0 | 2370.0 | 5 | 1829.0 |
| recall hits | 5 | 3 | 4 | 4 | 2 | 4 | 5 | 3 |
| recall embed ms | 5 | 22.474 | 28.262 | 28.262 | 16.386 | 28.262 | 5 | 22.474 |
| recall query ms | 5 | 3.169 | 4.315 | 4.315 | 2.303 | 4.315 | 5 | 3.169 |
| **recall total ms** | 5 | 25.132 | 32.577 | 32.577 | 19.010 | 32.577 | 5 | 25.132 |
| requests per turn | 5 | 1 | 2 | 2 | 1 | 2 | 5 | 1 |
| first clause chars | 5 | 0 | 75 | 75 | 0 | 75 | 5 | 0 |
| hold s | 5 | 0.000 | 1.003 | 1.003 | 0.000 | 1.003 | 5 | 0.000 |
| continuation prompt tokens | 2 | 16064 | 16064 | 16064 | 16023 | 16064 | 2 | 16064 |

- **underruns**: 0 over the 0 clean turns; 0 over all 0 joined turns (per turn: [])
- **turns that finished**: 4 of 5 (states: ['FINAL', 'FINAL', 'ERROR', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 192.0, max 2370.0, budget 500; requests over budget: [2, 6, 8, 10]
- **uncached tokens per turn (all requests)**: min 384, max 2387
- **cached tokens**: [14112, 15680] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 5 rows, max total 32.577 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **runs.gate values**: ['presence:daemon-stale rest:awake floor:classifier:respond', 'presence:daemon-stale rest:awake floor:shadow:classifier:ambient', 'presence:present rest:awake floor:classifier:respond', 'presence:present rest:awake floor:shadow:classifier:ambient']
- **gate admit values**: [True] (shadow admits whatever it rules)

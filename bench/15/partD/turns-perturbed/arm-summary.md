# d3-link-ten-turns: per turn, and the percentiles

`clean` = the mic row is anchored on `speech_end` (task 10's rule, kept).

| # | run | clean | eos>final | TTFT | eos>tts req | eos>audio | first clause>first audio | total (eos>audio.end) | underruns | behind % | tok/s | prompt tok | cached tok | uncached tok |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2549772faea8` | **n** | - | - | - | - | - | - | - | - | - | - | - | - |
| 2 | `r0812a77ebb05` | **n** | - | - | 1.373 | 6.226 | 4.853 | 22.49 | - | - | 3.86 | 22519 | 21952 | 567 |
| 3 | `rf911e948bade` | y | 0.426 | 3.786 | - | - | - | - | 1 | 0.0 | 5.88 | 27076 | 26656 | 420 |
| 4 | `re817cffac418` | **n** | - | - | - | - | 3.724 | - | 0 | 71.2 | 0.54 | 28434 | 28224 | 210 |
| 5 | `r2f15fb0866bb` | **n** | - | - | - | - | 1.523 | - | 1 | 23.0 | 5.49 | 17509 | 15680 | 1829 |
| 6 | `r9a8059164937` | **n** | - | - | - | - | 5.394 | - | 1 | 21.8 | 5.03 | 20938 | 20384 | 554 |
| 7 | `r750034a7474f` | **n** | - | - | - | - | - | - | - | - | 4.82 | 22423 | 21952 | 471 |
| 8 | `raee5415e7465` | **n** | - | - | - | - | - | - | - | - | 4.37 | 24141 | 23520 | 621 |
| 9 | `rb131ad4cef12` | **n** | - | - | 1.484 | 3.486 | 2.002 | 4.04 | - | - | 4.03 | 25714 | 25088 | 626 |
| 10 | `r5f5162b5f305` | **n** | - | - | - | - | 4.117 | - | - | - | 8.55 | 27008 | 25088 | 1920 |

## Slice 2 per turn: the tokens against the budget, recall, and the gates

Budget: the volatile tail is **500 tokens**, recall inside it (`blocks.TAIL_BUDGET_TOKENS`). `uncached` is the whole uncached prompt -- the tail *plus* the chat template's framing -- so it is an upper bound on the tail and the verdict below is conservative.

| # | run | requests | prompt | cached | uncached | uncached/request | <= budget | recall hits | embed ms | query ms | recall total ms | recall chars | recall reason | runs.gate | gate trace (ledger) | modes | admit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r2549772faea8` | 1 | - | - | - | - | - | 4 | 25.607 | 6.473 | 32.080 | 393 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 2 | `r0812a77ebb05` | 2 | 22519 | 21952 | 567 | 283.5 | **y** | 5 | 32.444 | 7.907 | 40.351 | 511 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 3 | `rf911e948bade` | 1 | 27076 | 26656 | 420 | 420.0 | **y** | 7 | 24.948 | 5.229 | 30.177 | 622 | (hit) | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 4 | `re817cffac418` | 2 | 28434 | 28224 | 210 | 105.0 | **y** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 5 | `r2f15fb0866bb` | 1 | 17509 | 15680 | 1829 | 1829.0 | **n** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 6 | `r9a8059164937` | 1 | 20938 | 20384 | 554 | 554.0 | **n** | 7 | 27.117 | 8.896 | 36.013 | 546 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 7 | `r750034a7474f` | 2 | 22423 | 21952 | 471 | 235.5 | **y** | 5 | 22.563 | 7.631 | 30.194 | 373 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 8 | `raee5415e7465` | 2 | 24141 | 23520 | 621 | 310.5 | **y** | 5 | 46.540 | 12.071 | 58.611 | 522 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 9 | `rb131ad4cef12` | 2 | 25714 | 25088 | 626 | 313.0 | **y** | 5 | 38.589 | 9.359 | 47.948 | 544 | (hit) | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |
| 10 | `r5f5162b5f305` | 1 | 27008 | 25088 | 1920 | 1920.0 | **n** | 0 | 0.000 | 0.000 | 0.000 | 0 | short | `presence:no-perception rest:awake floor:solo admission:queued` | `presence:no-perception rest:awake floor:solo` | floor=shadow,presence=shadow,rest=shadow | True |

## The first-clause hold, per turn

| # | run | mode | requests | first clause chars | first clause>first audio | hold s | hold release | continuation prompt tok |
|---|---|---|---|---|---|---|---|---|
| 1 | `r2549772faea8` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 2 | `r0812a77ebb05` | first_clause_hold | 2 | 74 | 4.853 | 4.002 | cap | 22519 |
| 3 | `rf911e948bade` | first_clause_hold | 1 | 0 | - | 0.000 | - | - |
| 4 | `re817cffac418` | first_clause_hold | 2 | 40 | 3.724 | 3.596 | audio_sent | 28434 |
| 5 | `r2f15fb0866bb` | first_clause_hold | 1 | 40 | 1.523 | 0.000 | - | - |
| 6 | `r9a8059164937` | first_clause_hold | 1 | 0 | 5.394 | 0.000 | - | - |
| 7 | `r750034a7474f` | first_clause_hold | 2 | 135 | - | 4.000 | cap | 22423 |
| 8 | `raee5415e7465` | first_clause_hold | 2 | 115 | - | 4.001 | cap | 24141 |
| 9 | `rb131ad4cef12` | first_clause_hold | 2 | 51 | 2.002 | 1.783 | audio_sent | 25714 |
| 10 | `r5f5162b5f305` | first_clause_hold | 1 | 40 | 4.117 | 0.000 | - | - |

## p50 / p90 / p95, nearest rank

| span | n (clean) | p50 | p90 | p95 | min | max | n (all) | p50 (all) |
|---|---|---|---|---|---|---|---|---|
| eos -> final | 1 | 0.426 | 0.426 | 0.426 | 0.426 | 0.426 | 1 | 0.426 |
| send -> first delta (TTFT) | 1 | 3.786 | 3.786 | 3.786 | 3.786 | 3.786 | 1 | 3.786 |
| eos -> first TTS request | 0 | - | - | - | - | - | 2 | 1.484 |
| eos -> first audio sent | 0 | - | - | - | - | - | 2 | 6.226 |
| first clause -> first audio | 0 | - | - | - | - | - | 6 | 4.117 |
| total (eos -> audio.end) | 0 | - | - | - | - | - | 2 | 22.49 |
| `behind` as % of the Pi's reply wall | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 4 | 21.8 |
| Tier A tok/s while TTS runs | 1 | 5.88 | 5.88 | 5.88 | 5.88 | 5.88 | 9 | 4.82 |
| prompt tokens per turn | 1 | 27076 | 27076 | 27076 | 27076 | 27076 | 9 | 24141 |
| cached tokens per turn | 1 | 26656 | 26656 | 26656 | 26656 | 26656 | 9 | 23520 |
| **uncached tokens per turn** (sum over requests) | 1 | 420 | 420 | 420 | 420 | 420 | 9 | 567 |
| **uncached tokens per request** | 1 | 420.0 | 420.0 | 420.0 | 420.0 | 420.0 | 9 | 313.0 |
| recall hits | 1 | 7 | 7 | 7 | 7 | 7 | 10 | 5 |
| recall embed ms | 1 | 24.948 | 24.948 | 24.948 | 24.948 | 24.948 | 10 | 25.607 |
| recall query ms | 1 | 5.229 | 5.229 | 5.229 | 5.229 | 5.229 | 10 | 7.631 |
| **recall total ms** | 1 | 30.177 | 30.177 | 30.177 | 30.177 | 30.177 | 10 | 32.080 |
| requests per turn | 1 | 1 | 1 | 1 | 1 | 1 | 10 | 2 |
| first clause chars | 1 | 0 | 0 | 0 | 0 | 0 | 10 | 40 |
| hold s | 1 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 10 | 1.783 |
| continuation prompt tokens | 0 | - | - | - | - | - | 5 | 24141 |

- **underruns**: 1 over the 1 clean turns; 3 over all 4 joined turns (per turn: [1, 0, 1, 1])
- **turns that finished**: 9 of 10 (states: ['ABORTED', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL', 'FINAL'])
- **uncached tokens per request**: min 105.0, max 1920.0, budget 500; requests over budget: [5, 6, 10]
- **uncached tokens per turn (all requests)**: min 210, max 1920
- **cached tokens**: [15680, 20384, 21952, 23520, 25088, 26656, 28224] (the stable prefix is 15,680 = 10 x 1,568)
- **recall**: 10 rows, max total 58.611 ms, deadline 400 ms; over deadline: none
- **gate traces seen (ledger)**: ['presence:no-perception rest:awake floor:solo']
- **runs.gate values**: ['presence:no-perception rest:awake floor:solo', 'presence:no-perception rest:awake floor:solo admission:queued']
- **gate admit values**: [True] (shadow admits whatever it rules)

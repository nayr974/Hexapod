# `B2-remote` -- the three columns task 19 Part C adds

Arm dir `bench/19/partC/abab/runs/B2-remote`; generated 2026-09-07T14:09:49+00:00.

* store snapshot: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B2-remote/store-snapshot.sqlite`
* GPU 1 Hz: `gpu-arm.csv`, 468 rows
* Tier A/B 1 Hz: `tiers.csv`, 2249 rows
* harness feed: `feed.jsonl`, 10 record(s) with a run id

## Per turn

`decode tok/s` is `completion_tokens / ((total_ms - ttft_ms)/1000)` summed over the turn's Tier A `consumer: turn` calls that reported tokens; a `first_clause_hold` turn's aborted first burst reports none and is counted in `aborted bursts`. `STT first partial` is the harness's own `partials[0] - feed_start` (audio out to partial back); `STT final` is `final - end of speech` on the same clock. `gw commit>final` is the gateway's `eos_to_final_ms - eos_to_commit_ms` -- the STT engine's round trip after the endpointer decided, which is the leg that crosses the LAN on the remote arm. `eos - first partial` is positive because partials arrive *during* speech; it is not a latency.

| # | run | decode tok/s | tokens | decode s | aborted bursts | STT first partial s | partials | STT final s | gw commit>final ms | gw eos>final ms | eos - first partial s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rf20bc7db3e65` | - | - | 0.00 | 2 | 0.652 | 8 | 0.107 | 23.7 | 375.7 | 1.722 |
| 2 | `r325f72daf59f` | 11.12 | 166 | 14.93 | 1 | 0.814 | 15 | 0.024 | 21.6 | 373.6 | 4.997 |
| 3 | `rbf3b84364764` | 11.18 | 83 | 7.43 | 1 | 0.777 | 11 | 0.133 | 51.3 | 403.3 | 2.513 |
| 4 | `rc67b9392d2e8` | 11.05 | 210 | 19.01 | 1 | 1.058 | 8 | 0.022 | 19.3 | 371.3 | 2.028 |
| 5 | `r821d916b6224` | 11.11 | 87 | 7.83 | 1 | 0.415 | 13 | 0.108 | 25.9 | 377.9 | 3.889 |
| 6 | `r7c2f4624c8ec` | 11.01 | 168 | 15.26 | 1 | 0.776 | 8 | 0.209 | 47.4 | 399.3 | 2.394 |
| 7 | `r2fff12ba5654` | 11.06 | 92 | 8.32 | 1 | 0.775 | 6 | 0.047 | 45.2 | 397.2 | 1.745 |
| 8 | `r38a320fd83b9` | 11.16 | 46 | 4.12 | 1 | 0.787 | 12 | -2.637 | - | - | 4.228 |
| 9 | `r09e86727a113` | 10.93 | 218 | 19.94 | 1 | 0.879 | 15 | 0.053 | 51.3 | 403.3 | 3.781 |
| 10 | `r771554c05b1f` | 10.72 | 165 | 15.39 | 1 | 1.017 | 14 | 0.132 | 50.6 | 402.6 | 4.195 |

## The arm's three columns

| number | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **Tier A decode tok/s** (per turn, ledger) | 9 | 11.06 | 11.18 | 10.72 | 11.18 |
| STT first partial s (harness: audio out -> partial back) | 10 | 0.777 | 1.017 | 0.415 | 1.058 |
| STT final s (harness: end of speech -> final) | 10 | 0.053 | 0.133 | -2.637 | 0.209 |
| gateway commit -> final ms (the STT engine's round trip) | 9 | 45.2 | 51.3 | 19.3 | 51.3 |
| gateway eos -> final ms | 9 | 397.2 | 403.3 | 371.3 | 403.3 |
| gateway eos -> commit ms (the endpointer's hold) | 9 | 352.0 | 352.0 | 351.9 | 352.0 |
| eos - first partial s (positive: partials precede eos) | 10 | 2.513 | 4.228 | 1.722 | 4.997 |
| **GPU power W** (468 samples at 1 Hz, whole arm) | 468 | 11.84 | 36.38 | - | 82.80 |
| GPU util % / temp max C | 468 | 0 | - | - | 60 |
| Tier A running / waiting (max) | 2249 | 0.0 | - | - | 2.0 / 0.0 |
| Tier B running / waiting (max), at the arm's address | 2249 | 0.0 | - | - | 1.0 / 0.0 |
| /metrics poll round trip s, tier A / tier B (p50) | 2249 | 0.0055 / 0.0280 | - | - | 0.0631 |

- GPU throttle reasons seen: `{'0x0000000000000000': 468}` (anything but `0x0000000000000000` makes the power column a different measurement)
- harness `STT final s` is NEGATIVE on 1 turn(s) (`r38a320fd83b9`): the engine's final landed before the harness finished sending the utterance's audio. Task 15's arm had three; they are the turns whose `turn_marks` row is not anchored on `speech_end`, so read the gateway columns for those and not this one.
- aborted Tier A bursts over the arm: 11 (the `first_clause_hold` first burst; it reports no tokens by construction)

<!-- json: /home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B2-remote/extras.json -->

# `A1-local` -- the three columns task 19 Part C adds

Arm dir `bench/19/partC/abab/runs/A1-local`; generated 2026-09-07T11:35:37+00:00.

* store snapshot: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A1-local/store-snapshot.sqlite`
* GPU 1 Hz: `gpu-arm.csv`, 357 rows
* Tier A/B 1 Hz: `tiers.csv`, 2300 rows
* harness feed: `feed.jsonl`, 10 record(s) with a run id

## Per turn

`decode tok/s` is `completion_tokens / ((total_ms - ttft_ms)/1000)` summed over the turn's Tier A `consumer: turn` calls that reported tokens; a `first_clause_hold` turn's aborted first burst reports none and is counted in `aborted bursts`. `STT first partial` is the harness's own `partials[0] - feed_start` (audio out to partial back); `STT final` is `final - end of speech` on the same clock. `gw commit>final` is the gateway's `eos_to_final_ms - eos_to_commit_ms` -- the STT engine's round trip after the endpointer decided, which is the leg that crosses the LAN on the remote arm. `eos - first partial` is positive because partials arrive *during* speech; it is not a latency.

| # | run | decode tok/s | tokens | decode s | aborted bursts | STT first partial s | partials | STT final s | gw commit>final ms | gw eos>final ms | eos - first partial s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r46c810b7b4fb` | 7.48 | 45 | 6.01 | 1 | 0.648 | 8 | 0.122 | 41.2 | 393.2 | 1.726 |
| 2 | `r7f3bd0676cee` | 6.84 | 3 | 0.44 | 1 | 0.869 | 15 | 0.043 | 41.9 | 393.9 | 4.941 |
| 3 | `r7a67e0859d48` | 4.96 | 15 | 3.02 | 1 | 0.966 | 10 | 0.363 | 40.7 | 392.7 | 2.323 |
| 4 | `r21354443a7db` | 9.09 | 9 | 0.99 | 1 | 0.926 | 8 | 0.044 | 41.6 | 393.6 | 2.158 |
| 5 | `ra2da3f9904fc` | 7.26 | 41 | 5.65 | 1 | 0.448 | 13 | 0.095 | 12.2 | 364.2 | 3.857 |
| 6 | `rd88fb0ede5a6` | 6.83 | 133 | 19.47 | 1 | 0.847 | 10 | 0.176 | 13.5 | 365.4 | 2.323 |
| 7 | `rbf8078421a3f` | 5.97 | 21 | 3.52 | 1 | 0.727 | 6 | 0.124 | 41.2 | 393.2 | 1.792 |
| 8 | `r12004c5dc54d` | 6.53 | 35 | 5.36 | 1 | 0.848 | 12 | -2.652 | - | - | 4.167 |
| 9 | `r286c55347f45` | 6.26 | 58 | 9.27 | 1 | 0.765 | 20 | 0.043 | 41.4 | 393.4 | 3.894 |
| 10 | `re664f7c69df5` | 5.66 | 47 | 8.31 | 1 | 0.968 | 14 | 0.127 | 44.9 | 396.9 | 4.242 |

## The arm's three columns

| number | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **Tier A decode tok/s** (per turn, ledger) | 10 | 6.53 | 7.48 | 4.96 | 9.09 |
| STT first partial s (harness: audio out -> partial back) | 10 | 0.847 | 0.966 | 0.448 | 0.968 |
| STT final s (harness: end of speech -> final) | 10 | 0.095 | 0.176 | -2.652 | 0.363 |
| gateway commit -> final ms (the STT engine's round trip) | 9 | 41.2 | 44.9 | 12.2 | 44.9 |
| gateway eos -> final ms | 9 | 393.2 | 396.9 | 364.2 | 396.9 |
| gateway eos -> commit ms (the endpointer's hold) | 9 | 352.0 | 352.0 | 352.0 | 352.0 |
| eos - first partial s (positive: partials precede eos) | 10 | 2.323 | 4.242 | 1.726 | 4.941 |
| **GPU power W** (357 samples at 1 Hz, whole arm) | 357 | 34.50 | 44.41 | - | 79.19 |
| GPU util % / temp max C | 357 | 96 | - | - | 69 |
| Tier A running / waiting (max) | 2300 | 0.0 | - | - | 2.0 / 0.0 |
| Tier B running / waiting (max), at the arm's address | 2300 | 0.0 | - | - | 1.0 / 1.0 |
| /metrics poll round trip s, tier A / tier B (p50) | 2300 | 0.0056 / 0.0050 | - | - | 0.0128 |

- GPU throttle reasons seen: `{'0x0000000000000000': 357}` (anything but `0x0000000000000000` makes the power column a different measurement)
- harness `STT final s` is NEGATIVE on 1 turn(s) (`r12004c5dc54d`): the engine's final landed before the harness finished sending the utterance's audio. Task 15's arm had three; they are the turns whose `turn_marks` row is not anchored on `speech_end`, so read the gateway columns for those and not this one.
- aborted Tier A bursts over the arm: 10 (the `first_clause_hold` first burst; it reports no tokens by construction)

<!-- json: /home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A1-local/extras.json -->

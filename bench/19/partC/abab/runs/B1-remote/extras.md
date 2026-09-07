# `B1-remote` -- the three columns task 19 Part C adds

Arm dir `bench/19/partC/abab/runs/B1-remote`; generated 2026-09-07T12:41:22+00:00.

* store snapshot: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B1-remote/store-snapshot.sqlite`
* GPU 1 Hz: `gpu-arm.csv`, 214 rows
* Tier A/B 1 Hz: `tiers.csv`, 2250 rows
* harness feed: `feed.jsonl`, 10 record(s) with a run id

## Per turn

`decode tok/s` is `completion_tokens / ((total_ms - ttft_ms)/1000)` summed over the turn's Tier A `consumer: turn` calls that reported tokens; a `first_clause_hold` turn's aborted first burst reports none and is counted in `aborted bursts`. `STT first partial` is the harness's own `partials[0] - feed_start` (audio out to partial back); `STT final` is `final - end of speech` on the same clock. `gw commit>final` is the gateway's `eos_to_final_ms - eos_to_commit_ms` -- the STT engine's round trip after the endpointer decided, which is the leg that crosses the LAN on the remote arm. `eos - first partial` is positive because partials arrive *during* speech; it is not a latency.

| # | run | decode tok/s | tokens | decode s | aborted bursts | STT first partial s | partials | STT final s | gw commit>final ms | gw eos>final ms | eos - first partial s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `rbee0472b324d` | 12.25 | 12 | 0.98 | 0 | 0.678 | 8 | 0.104 | 21.7 | 373.7 | 1.696 |
| 2 | `rb95891c9d2bb` | 13.33 | 6 | 0.45 | 1 | 0.898 | 15 | -0.031 | 19.4 | 371.3 | 4.913 |
| 3 | `r88744a1b342f` | 11.41 | 35 | 3.07 | 1 | 0.935 | 13 | 0.132 | 50.3 | 402.3 | 2.355 |
| 4 | `rbf234827aba0` | 11.49 | 28 | 2.44 | 1 | 0.895 | 9 | 0.051 | 49.7 | 401.7 | 2.189 |
| 5 | `r530236b2db66` | 11.50 | 24 | 2.09 | 1 | 0.392 | 12 | 0.131 | 49.3 | 401.2 | 3.913 |
| 6 | `r01d33217d417` | 11.37 | 32 | 2.81 | 1 | 0.777 | 11 | 0.212 | 50.9 | 402.9 | 2.393 |
| 7 | `r28f1237f92fb` | 12.92 | 7 | 0.54 | 0 | 0.775 | 6 | 0.133 | 51.1 | 403.0 | 1.745 |
| 8 | `r9dba5b8e44eb` | 11.82 | 14 | 1.18 | 1 | 0.939 | 12 | -2.616 | - | - | 4.076 |
| 9 | `rcbfcd934ac42` | 11.32 | 28 | 2.47 | 1 | 0.696 | 18 | 0.057 | 55.5 | 407.4 | 3.964 |
| 10 | `rd9532268f450` | 12.78 | 7 | 0.55 | 0 | 0.779 | 16 | 0.132 | 49.5 | 401.4 | 4.432 |

## The arm's three columns

| number | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **Tier A decode tok/s** (per turn, ledger) | 10 | 11.50 | 12.92 | 11.32 | 13.33 |
| STT first partial s (harness: audio out -> partial back) | 10 | 0.777 | 0.935 | 0.392 | 0.939 |
| STT final s (harness: end of speech -> final) | 10 | 0.104 | 0.133 | -2.616 | 0.212 |
| gateway commit -> final ms (the STT engine's round trip) | 9 | 49.7 | 55.5 | 19.4 | 55.5 |
| gateway eos -> final ms | 9 | 401.7 | 407.4 | 371.3 | 407.4 |
| gateway eos -> commit ms (the endpointer's hold) | 9 | 352.0 | 352.0 | 351.9 | 352.0 |
| eos - first partial s (positive: partials precede eos) | 10 | 2.393 | 4.432 | 1.696 | 4.913 |
| **GPU power W** (214 samples at 1 Hz, whole arm) | 214 | 11.19 | 43.17 | - | 82.71 |
| GPU util % / temp max C | 214 | 0 | - | - | 59 |
| Tier A running / waiting (max) | 2250 | 0.0 | - | - | 1.0 / 0.0 |
| Tier B running / waiting (max), at the arm's address | 2250 | 0.0 | - | - | 1.0 / 0.0 |
| /metrics poll round trip s, tier A / tier B (p50) | 2250 | 0.0056 / 0.0288 | - | - | 0.0588 |

- GPU throttle reasons seen: `{'0x0000000000000000': 214}` (anything but `0x0000000000000000` makes the power column a different measurement)
- harness `STT final s` is NEGATIVE on 2 turn(s) (`rb95891c9d2bb, r9dba5b8e44eb`): the engine's final landed before the harness finished sending the utterance's audio. Task 15's arm had three; they are the turns whose `turn_marks` row is not anchored on `speech_end`, so read the gateway columns for those and not this one.
- aborted Tier A bursts over the arm: 7 (the `first_clause_hold` first burst; it reports no tokens by construction)

<!-- json: /home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/B1-remote/extras.json -->

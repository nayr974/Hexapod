# `A2-local` -- the three columns task 19 Part C adds

Arm dir `bench/19/partC/abab/runs/A2-local`; generated 2026-09-07T13:26:15+00:00.

* store snapshot: `/home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A2-local/store-snapshot.sqlite`
* GPU 1 Hz: `gpu-arm.csv`, 490 rows
* Tier A/B 1 Hz: `tiers.csv`, 2299 rows
* harness feed: `feed.jsonl`, 10 record(s) with a run id

## Per turn

`decode tok/s` is `completion_tokens / ((total_ms - ttft_ms)/1000)` summed over the turn's Tier A `consumer: turn` calls that reported tokens; a `first_clause_hold` turn's aborted first burst reports none and is counted in `aborted bursts`. `STT first partial` is the harness's own `partials[0] - feed_start` (audio out to partial back); `STT final` is `final - end of speech` on the same clock. `gw commit>final` is the gateway's `eos_to_final_ms - eos_to_commit_ms` -- the STT engine's round trip after the endpointer decided, which is the leg that crosses the LAN on the remote arm. `eos - first partial` is positive because partials arrive *during* speech; it is not a latency.

| # | run | decode tok/s | tokens | decode s | aborted bursts | STT first partial s | partials | STT final s | gw commit>final ms | gw eos>final ms | eos - first partial s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `r52334adb6e82` | 7.93 | 4 | 0.50 | 1 | 0.652 | 8 | 0.123 | 40.7 | 392.6 | 1.722 |
| 2 | `rc7d85e8b9baa` | 6.35 | 79 | 12.43 | 1 | 0.928 | 14 | -0.036 | 13.8 | 365.8 | 4.882 |
| 3 | `r9181894189ba` | 6.01 | 90 | 14.97 | 1 | 0.846 | 11 | 0.361 | 40.5 | 392.5 | 2.442 |
| 4 | `r9f38e43487dc` | 6.85 | 13 | 1.90 | 1 | 0.948 | 9 | 0.044 | 41.1 | 393.0 | 2.137 |
| 5 | `ra7bc2909418c` | 6.02 | 71 | 11.79 | 1 | 0.448 | 13 | 0.094 | 12.8 | 364.8 | 3.856 |
| 6 | `r99ba566f76cc` | 6.03 | 48 | 7.96 | 1 | 0.765 | 8 | 0.202 | 40.5 | 392.5 | 2.405 |
| 7 | `rbcb85432597d` | 5.81 | 53 | 9.13 | 1 | 0.848 | 6 | 0.099 | 16.1 | 368.1 | 1.672 |
| 8 | `rf0bc19e5f899` | 5.52 | 64 | 11.60 | 1 | 0.873 | 13 | -2.650 | - | - | 4.141 |
| 9 | `r8e32a05173ef` | 5.65 | 380 | 67.31 | 1 | 0.747 | 20 | 0.043 | 40.8 | 392.8 | 3.911 |
| 10 | `r146b140dc972` | 6.10 | 68 | 11.16 | 1 | 1.043 | 15 | 0.155 | 72.7 | 424.6 | 4.169 |

## The arm's three columns

| number | n | p50 | p90 | min | max |
|---|---|---|---|---|---|
| **Tier A decode tok/s** (per turn, ledger) | 10 | 6.02 | 6.85 | 5.52 | 7.93 |
| STT first partial s (harness: audio out -> partial back) | 10 | 0.846 | 0.948 | 0.448 | 1.043 |
| STT final s (harness: end of speech -> final) | 10 | 0.094 | 0.202 | -2.650 | 0.361 |
| gateway commit -> final ms (the STT engine's round trip) | 9 | 40.5 | 72.7 | 12.8 | 72.7 |
| gateway eos -> final ms | 9 | 392.5 | 424.6 | 364.8 | 424.6 |
| gateway eos -> commit ms (the endpointer's hold) | 9 | 352.0 | 352.0 | 351.9 | 352.0 |
| eos - first partial s (positive: partials precede eos) | 10 | 2.442 | 4.169 | 1.672 | 4.882 |
| **GPU power W** (490 samples at 1 Hz, whole arm) | 490 | 35.03 | 42.86 | - | 80.97 |
| GPU util % / temp max C | 490 | 96 | - | - | 70 |
| Tier A running / waiting (max) | 2299 | 0.0 | - | - | 2.0 / 0.0 |
| Tier B running / waiting (max), at the arm's address | 2299 | 0.0 | - | - | 1.0 / 0.0 |
| /metrics poll round trip s, tier A / tier B (p50) | 2299 | 0.0056 / 0.0049 | - | - | 0.0146 |

- GPU throttle reasons seen: `{'0x0000000000000000': 490}` (anything but `0x0000000000000000` makes the power column a different measurement)
- harness `STT final s` is NEGATIVE on 2 turn(s) (`rc7d85e8b9baa, rf0bc19e5f899`): the engine's final landed before the harness finished sending the utterance's audio. Task 15's arm had three; they are the turns whose `turn_marks` row is not anchored on `speech_end`, so read the gateway columns for those and not this one.
- aborted Tier A bursts over the arm: 10 (the `first_clause_hold` first burst; it reports no tokens by construction)

<!-- json: /home/ryan/Repos/Hexapod/bench/19/partC/abab/runs/A2-local/extras.json -->

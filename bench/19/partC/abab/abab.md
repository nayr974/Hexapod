# Task 19 Part C: the ten turns on each arm, twice each, ABAB

Every number is read out of the arm's own artefacts: `arm-summary.md` (`bench/12/partE/arm_summary.py`), `arm-extras.md` (`bench/14/partD/arm_extras.py`) and `extras.json` (`bench/19/partC/abab/extras.py`). p50 is nearest rank over the arm's own turns; the ten turns of each arm are the same ten inputs (`bench/10/inputs.tsv`), fed by `bench/15/partD/run_turns.sh` unchanged.

* `A1-local`: 10 turn row(s) — HEAD 6635575c11a3; BRAIN_VOICE_STT_URL=ws://127.0.0.1:18801/v1/realtime; BRAIN_VOICE_TTS_URL=http://127.0.0.1:8013; BRAIN_TIER_B_URL=http://127.0.0.1:8004
* `B1-remote`: 10 turn row(s) — HEAD a1ca843ff9b6; BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime; BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013; BRAIN_TIER_B_URL=http://10.0.0.46:8004
* `A2-local`: 10 turn row(s) — HEAD 56da367a7c57; BRAIN_VOICE_STT_URL=ws://127.0.0.1:18801/v1/realtime; BRAIN_VOICE_TTS_URL=http://127.0.0.1:8013; BRAIN_TIER_B_URL=http://127.0.0.1:8004
* `B2-remote`: 10 turn row(s) — HEAD 3a708daffb2b; BRAIN_VOICE_STT_URL=ws://10.0.0.46:18801/v1/realtime; BRAIN_VOICE_TTS_URL=http://10.0.0.46:8013; BRAIN_TIER_B_URL=http://10.0.0.46:8004

## 1. The four arms, in run order

| span (p50 over the arm's turns) | `A1-local` | `B1-remote` | `A2-local` | `B2-remote` |
|---|---|---|---|---|
| eos -> final s | 0.393 | 0.402 | 0.392 | 0.397 |
| TTFT (send -> first delta) s | 0.373 | 0.364 | 1.028 | 0.956 |
| eos -> first audio s | 2.959 | 1.994 | 4.031 | 2.456 |
| first clause -> first audio s | 0.927 | 0.603 | 0.926 | 0.595 |
| total (eos -> audio.end) s | 18.77 | 9.94 | 31.04 | 26.78 |
| `behind` as % of the reply's wall | 65.7 | 57.7 | 73.2 | 67.3 |
| prompt tokens | 20811 | 22355 | 23954 | 23940 |
| cached tokens | 20384 | 21952 | 23520 | 23520 |
| hold s | 0.810 | 0.505 | 0.806 | 0.496 |
| **Tier A decode tok/s** (ledger) | 6.53 | 11.50 | 6.02 | 11.06 |
| **STT first partial s** (harness) | 0.847 | 0.777 | 0.846 | 0.777 |
| **STT final s** (harness, eos -> final) | 0.095 | 0.104 | 0.094 | 0.053 |
| STT commit -> final ms (gateway) | 41.2 | 49.7 | 40.5 | 45.2 |
| **underruns per 100 chunks** (whole arm) | 0.39 | 0.25 | 0.27 | 0.02 |
| underruns, total | 24 | 11 | 34 | 4 |
| chunks, total | 6166 | 4356 | 12768 | 18305 |
| turns joined to Pi playback | 10 | 10 | 10 | 10 |
| **GPU power W p50** (1 Hz, whole arm) | 34.50 | 11.19 | 35.03 | 11.84 |
| GPU power W p90 | 44.41 | 43.17 | 42.86 | 36.38 |
| GPU power W max | 79.19 | 82.71 | 80.97 | 82.80 |
| GPU samples | 357 | 214 | 490 | 468 |
| Tier A running, max | 2.0 | 1.0 | 2.0 | 2.0 |
| Tier B running, max (arm's address) | 1.0 | 1.0 | 1.0 | 1.0 |
| Tier B /metrics round trip s, p50 | 0.0050 | 0.0288 | 0.0049 | 0.0280 |

## 2. Drift: the same arm, an hour and one switch apart

A1 vs A2 and B1 vs B2 are the same arm on the same ten inputs with a switch, a cold start and about an hour in between. Whatever moves here is the error bar on the local-vs-remote comparison in table 3.

| span | pair | first | second | second - first | % of first |
|---|---|---|---|---|---|
| eos -> final s | `A1-local` vs `A2-local` | 0.393 | 0.392 | -0.001 | -0.3 |
| TTFT (send -> first delta) s | `A1-local` vs `A2-local` | 0.373 | 1.028 | 0.655 | 175.6 |
| eos -> first audio s | `A1-local` vs `A2-local` | 2.959 | 4.031 | 1.072 | 36.2 |
| first clause -> first audio s | `A1-local` vs `A2-local` | 0.927 | 0.926 | -0.001 | -0.1 |
| total (eos -> audio.end) s | `A1-local` vs `A2-local` | 18.77 | 31.04 | 12.27 | 65.4 |
| `behind` as % of the reply's wall | `A1-local` vs `A2-local` | 65.7 | 73.2 | 7.5 | 11.4 |
| prompt tokens | `A1-local` vs `A2-local` | 20811 | 23954 | 3143 | 15.1 |
| cached tokens | `A1-local` vs `A2-local` | 20384 | 23520 | 3136 | 15.4 |
| hold s | `A1-local` vs `A2-local` | 0.810 | 0.806 | -0.004 | -0.5 |
| **Tier A decode tok/s** (ledger) | `A1-local` vs `A2-local` | 6.53 | 6.02 | -0.51 | -7.8 |
| **STT first partial s** (harness) | `A1-local` vs `A2-local` | 0.847 | 0.846 | -0.001 | -0.1 |
| **STT final s** (harness, eos -> final) | `A1-local` vs `A2-local` | 0.095 | 0.094 | -0.001 | -0.6 |
| STT commit -> final ms (gateway) | `A1-local` vs `A2-local` | 41.2 | 40.5 | -0.7 | -1.8 |
| underruns per 100 chunks | `A1-local` vs `A2-local` | 0.39 | 0.27 | -0.12 | -30.8 |
| GPU power W p50 | `A1-local` vs `A2-local` | 34.50 | 35.03 | 0.53 | 1.5 |
| eos -> final s | `B1-remote` vs `B2-remote` | 0.402 | 0.397 | -0.005 | -1.2 |
| TTFT (send -> first delta) s | `B1-remote` vs `B2-remote` | 0.364 | 0.956 | 0.592 | 162.6 |
| eos -> first audio s | `B1-remote` vs `B2-remote` | 1.994 | 2.456 | 0.462 | 23.2 |
| first clause -> first audio s | `B1-remote` vs `B2-remote` | 0.603 | 0.595 | -0.008 | -1.3 |
| total (eos -> audio.end) s | `B1-remote` vs `B2-remote` | 9.94 | 26.78 | 16.84 | 169.4 |
| `behind` as % of the reply's wall | `B1-remote` vs `B2-remote` | 57.7 | 67.3 | 9.6 | 16.6 |
| prompt tokens | `B1-remote` vs `B2-remote` | 22355 | 23940 | 1585 | 7.1 |
| cached tokens | `B1-remote` vs `B2-remote` | 21952 | 23520 | 1568 | 7.1 |
| hold s | `B1-remote` vs `B2-remote` | 0.505 | 0.496 | -0.009 | -1.8 |
| **Tier A decode tok/s** (ledger) | `B1-remote` vs `B2-remote` | 11.50 | 11.06 | -0.44 | -3.9 |
| **STT first partial s** (harness) | `B1-remote` vs `B2-remote` | 0.777 | 0.777 | 0.000 | 0.0 |
| **STT final s** (harness, eos -> final) | `B1-remote` vs `B2-remote` | 0.104 | 0.053 | -0.050 | -48.6 |
| STT commit -> final ms (gateway) | `B1-remote` vs `B2-remote` | 49.7 | 45.2 | -4.5 | -9.1 |
| underruns per 100 chunks | `B1-remote` vs `B2-remote` | 0.25 | 0.02 | -0.23 | -92.0 |
| GPU power W p50 | `B1-remote` vs `B2-remote` | 11.19 | 11.84 | 0.65 | 5.8 |

## 3. The arm medians: the two runs of each arm pooled

| span | local (A1+A2) | n | remote (B1+B2) | n | remote - local | % of local |
|---|---|---|---|---|---|---|
| eos -> final s | 0.393 | 18 | 0.401 | 18 | 0.008 | 2.0 |
| TTFT (send -> first delta) s | 0.403 | 18 | 0.866 | 18 | 0.463 | 114.9 |
| eos -> first audio s | 3.256 | 20 | 2.210 | 20 | -1.046 | -32.1 |
| first clause -> first audio s | 0.927 | 20 | 0.600 | 20 | -0.327 | -35.3 |
| total (eos -> audio.end) s | 26.81 | 20 | 14.10 | 20 | -12.71 | -47.4 |
| `behind` as % of the reply's wall | 68.1 | 20 | 64.9 | 20 | -3.2 | -4.7 |
| prompt tokens | 22383 | 20 | 23940 | 20 | 1557 | 7.0 |
| cached tokens | 21952 | 20 | 23520 | 20 | 1568 | 7.1 |
| hold s | 0.810 | 20 | 0.500 | 20 | -0.310 | -38.3 |
| **Tier A decode tok/s** (ledger) | 6.10 | 20 | 11.32 | 19 | 5.22 | 85.6 |
| **STT first partial s** (harness) | 0.847 | 20 | 0.777 | 20 | -0.070 | -8.3 |
| **STT final s** (harness, eos -> final) | 0.095 | 20 | 0.104 | 20 | 0.009 | 9.7 |
| STT commit -> final ms (gateway) | 40.7 | 18 | 49.3 | 18 | 8.5 | 20.9 |
| **underruns per 100 chunks** (summed) | 0.31 | 2 arms | 0.07 | 2 arms | -0.24 | -78.4 |
| GPU power W p50 (mean of the two arms) | 34.77 | — | 11.52 | — | -23.25 | -66.9 |
| Tier B /metrics round trip s p50 | 0.0049 | — | 0.0284 | — | 0.0235 | 476.4 |

`remote - local` is positive when the remote arm is slower or larger. The underrun rate is pooled as sums (total underruns over total chunks), not as a median of two rates.

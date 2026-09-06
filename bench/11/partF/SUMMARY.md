# Task 11 Part F: the measurement on the robot

Everything here was produced on `gx10-1` on **2026-09-06 between 12:58 and
13:28 UTC**, against the deployed robot (`10.0.0.43`, both sockets up), with
the four engine units untouched and only `brain.service` restarted — three
times, one per arm plus the final one that makes the running brain match the
knob this file records.

Repo state at the start: `git rev-parse HEAD` =
`742bae195abf6b3b4962cf8b7e795273ace8a7f9`, `git status --short | wc -l` = 64
(the slice-2 working tree, uncommitted). Versions:
kernel 6.17.0-1032-nvidia, driver 580.173.02 / CUDA 13.0, uv 0.12.9,
Python 3.12.14, Tier A vLLM **0.28.0** serving `unsloth/Qwen3.8-27B-NVFP4`
(`max_model_len` 65536, block size 1568), `bench/11/partF/00-before-versions.txt`.

## The files

| file | what |
|---|---|
| `00-before-versions.txt` | commit, tree, kernel/driver/uv/python, Tier A `/version` and `/v1/models` |
| `01-box-before.txt` | units, memory, sockets, ambient load, `/health` **before** anything |
| `02-units-install.txt` | `make units-install`: what it does, the unit diff, the engines' PIDs before and after |
| `04-throwaway-turn-before-fixture.txt` | the 0-uncached-prefix check: one turn, empty blocks |
| `05-fixture-rows.txt` | the Room/Self/Recall fixture, and why it was written with `--store` |
| `06-throwaway-turn-after-fixture.txt` | the same turn with the blocks populated |
| `07-blocks-live.txt` | the two turns side by side, plus `ROOM.md` and `SELF.md` |
| `10-final-health.json`, `11-box-final.txt` | the state the box was left in |
| `12-make-lint.txt` | `make lint` after this pass added the scripts below |
| `logs/03-restart-continuous.txt` | arm 1's restart, with this start's whole `brain.log` tail |
| `logs/08-restart-first-clause-hold.txt` | arm 2's restart |
| `logs/09-restart-final-off.txt` | the final restart back to `off` |
| `runs/continuous/`, `runs/first_clause_hold/` | the two arms |
| `runs/aborted-continuous-stale-room/` | the first attempt at arm 1, and the reason for the fixture refresher |
| `arm_summary.py` | the per-turn table and the percentiles, per arm |
| `one_turn.py` | one text turn on `/robot`, on a session the Pi is not on |
| `fixture_keepalive.sh` | re-runs the fixture every 120 s so the room block stays inside its 360 s window |
| `set_knob_and_restart.sh` | task 10's script with the fourth mode added |
| `block-align.py`, `block-align.txt`, `block-size-probe.txt` | written earlier, by the block-size-alignment pass |

Per arm: `box-before.txt` / `box-after.txt`, `gpu.csv` (1 Hz), `feed.jsonl`,
`inputs.tsv`, `run_ids.txt`, `store-snapshot.sqlite`, `chain.json`/`chain.txt`,
`measure.md` (with the Pi's journal), `pi-journal.txt`, `arm-table.txt`,
`arm-summary.md`, `ledger-audit.txt`, `fixture-keepalive.log`,
`mic_feed.stdout.txt`, and the two PID files the sampler and the refresher were
stopped by.

## The two arms

```
bash bench/11/partF/set_knob_and_restart.sh <off|first_clause_hold>
bash bench/11/partF/fixture_keepalive.sh <arm>/fixture-keepalive.log 120    # by PID
bash bench/05/gpu_sample.sh 2400 <arm>/gpu.csv                              # by PID
uv run python bench/10/mic_feed.py --drive-speak 0 --out <arm> \
    --label partf-<arm> --turn-timeout 420 --driven-grace 240
uv run python bench/10/pi_summary.py --chain <arm>/chain.json --ssh pollen@10.0.0.43 \
    --journal-out <arm>/pi-journal.txt --out <arm>/measure.md --label partf-<arm>
python3 bench/10/runs/arm_table.py <arm>/store-snapshot.sqlite <arm>/run_ids.txt
python3 bench/11/partF/arm_summary.py bench/11/partF/runs/<arm>
python3 bench/10/runs/addendum/ledger_audit.py <arm>/store-snapshot.sqlite \
    <arm>/run_ids.txt --ledger-baseline N --runs-baseline N --since ...
```

| | arm 1 | arm 2 |
|---|---|---|
| directory | `runs/continuous/` | `runs/first_clause_hold/` |
| `BRAIN_DECODE_PACING` | `off` | `first_clause_hold` |
| brain | restarted 12:59:22Z, `MainPID=509585` | restarted 13:18:01Z, `MainPID=537634` |
| window | 13:07:44 – 13:14:55Z | 13:18:37 – 13:24:11Z |
| ledger / runs baseline | 330 / 243 | 440 / 282 |
| turns delivered of ten | **10** | **10** |
| GPU (1 Hz) | 451 rows, power p50 33.91 W, util p50 96 %, **0** throttled rows | 436 rows, power p50 33.57 W, util p50 96 %, **0** throttled rows |

## The headline

| metric (p50 / p90 over the clean turns) | `off` | `first_clause_hold` |
|---|---|---|
| eos → first audio sent | **6.352 / 7.901 s** | 6.252 / 6.362 s |
| first clause → first audio | 3.700 / 3.721 s | **3.259 / 3.726 s** |
| total (eos → audio.end) | 23.29 / 69.22 s | 23.05 / 124.52 s |
| **underruns over the joined turns** | **9 / 10 turns, 0.083 per 100 chunks** | 17 / 9 turns, 0.277 per 100 chunks |
| **uncached tokens per request** | **455 / 473** | 447 / 505 |
| uncached tokens per turn (all requests) | **455 / 473** | 798 / 1010 |
| prompt tokens per turn | **16,135** | 32,158 |
| cached tokens per turn | 15,680 | 31,360 (2 × 15,680) |
| recall, end to end | 21.96 / 31.46 ms | 22.56 / 33.12 ms |
| requests per turn | 1 | **2** |

**The decision, by the brief's rule** (leave the hold on only if its first-audio
p50 is under 3 s *and* its underruns are no worse): **`BRAIN_DECODE_PACING=off`.**
The hold's first audio is 6.252 s, more than twice the 3 s bar and only 0.100 s
better than continuous; its underruns are 1.9× continuous by count and 3.3× by
rate. Neither half of the rule is met. The knob was set back to `off` and the
brain restarted a third time at 13:27:42Z so the running process matches
(`logs/09-restart-final-off.txt`, `10-final-health.json`).

**Why the hold bought nothing.** Request 1 is a 40-token burst
(`burst_tokens`, not the 24-token `first_burst_tokens` the task 10
`paced_first_clause` arm used). At the 6–7 tok/s this box decodes at, 40 tokens
is ~6 s — *longer* than the ~3.3 s the TTS needs from clause to audio. So by
the time request 1 returns, the first audio has already gone out and the hold
has nothing left to wait for: `hold_s` p50 **0.252 s**, seven of the ten turns
released on `audio_sent`, two of them at `hold_s` 0.000. What the mode
delivered was not a hold but a second 15,680-token prefill in the middle of
every reply, which is where the extra underruns come from.

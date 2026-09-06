# `bench/14/partD` — task 14 Part D, the measurement (results §D.9)

Run 2026-09-06 **23:08–23:36 UTC** on `gx10-1`, HEAD `be0bf14`. The write-up is
`docs/results/14-mind-slice-1.md` **§D.9**; this file is the index to the raw.

## What was run

D.7's procedure verbatim, in D.7's order — control first, yield last:

```
bash bench/14/partD/run_arm.sh appraiser-off     # LOOP=0 YIELD=1, the control
bash bench/14/partD/run_arm.sh appraiser-on      # LOOP=1 YIELD=0
bash bench/14/partD/run_arm.sh appraiser-yield   # LOOP=1 YIELD=1
uv run python bench/14/partD/preempt_on_wire.py | tee preempt/00-preempt-on-wire.txt
uv run python bench/14/partD/arm_extras.py runs/<arm> > runs/<arm>/arm-extras.md
```

Ten `bench/10/mic_feed.py` turns per arm on `bench/10/inputs.tsv`,
`--drive-speak 0`, session `reachy`, the Pi speaking every reply. Three
`brain.service` restarts, one per arm, `uv run python -c "import brain.app"`
checked green before each. No engine unit touched. Every background process
stopped by the pid in `runs/<arm>/samplers.txt` or `preempt/presence.pid.txt` —
never by pattern.

## The three arms

| | `appraiser-off` | `appraiser-on` | `appraiser-yield` |
|---|---|---|---|
| knobs | `LOOP=0 YIELD=1` | `LOOP=1 YIELD=0` | `LOOP=1 YIELD=1` |
| restart / MainPID | 23:09:38Z / 1306708 | 23:18:19Z / 1333990 | 23:26:08Z / 1361515 |
| **eos → first audio p50 / p90** | **8.023 / 11.942 s** | **9.753 / 13.563 s** | **6.412 / 10.964 s** |
| first clause → first audio p50 | 3.701 s | 4.739 s | 3.704 s |
| underruns total / per 100 chunks | 33 / **0.87** | 33 / **0.62** | 42 / **0.79** |
| Tier A tok/s under TTS (per call) | 5.7 | 5.3 | 6.2 |
| appraisals ran | 0 (loop off) | **13** (+2 timed out) | **8** |
| ambient fires held by the scheduler | — | **0** | **66** (33 appraise, 33 intents) |
| **appraiser calls under TTS** | 0 of 0 | **12 of 15** | **0 of 8** |
| holds / releases / expiries | — | 0 / 0 / 0 | **11 / 11 / 0** |
| GPU power p50 | 35.83 W | 36.50 W | 36.54 W |
| `/metrics` running / waiting max | 2 / 1 | 3 / 0 | 3 / 0 |
| `tier-a` journal ERRORs | 0 | 0 | 0 |
| delivery runs / ABORTED runs | none | none | none |

**Task 06's prediction — "the yield arm matches the control".** On first audio
it beats it (6.412 s p50 against 8.023 s, with the no-yield arm worst at
9.753 s). On underruns it does not reproduce: the three arms are 0.87, 0.62 and
0.79 per 100 chunks and `behind_ms` is 77–79 % of the reply wall in all three,
the control included — the stutter on this box is the TTS engine's, not the
appraiser's. §D.9.9 has the caveats (one run per arm; the region grew across the
arms; see D-D1).

## Preempt on the wire — PASS, first attempt

`preempt/00-preempt-on-wire.txt`, `preempt/01-runs.txt`. Delivery run
**`r615745a42ef8`** (priority 15) → `ABORTED`, `reason: "preempt"`; voice turn
**`rf6a7eef9c08c`** (priority 100) took the freed slot and reached `FINAL`;
proposal **`p1a07912c939`** stayed spooled with its id; 17.7 s later
**`r5a0a2b955112`** re-delivered it and the spool row went away.
`proposals_delivered: 2, proposals_consumed: 1` — delivered twice, consumed
once. The robot spoke both halves.

## Two defects, recorded not fixed (no code was changed)

* **D-D1** — the history summariser on `reachy` **has never completed**: 34 Tier
  A `history_summary` calls across the three arms, **34 `DeadlineExceeded` at
  30 s**, `summaries: 0`, `blocks` 9→11 against `max_blocks: 8`. An identical
  uncontrolled ambient load under all three arms. §D.9.6.
* **D-D2** — `/health.mind.last_appraisal.tier` carries the appraisal's
  `suggest` (`"hold"`), not the tier; the `state` row `mind.appraisal` writes it
  wrong at the source. The ledger rows are correct. §D.9.6.

## Layout

```
00-versions.txt          HEAD, kernel, driver, CUDA, uv, both engines' /v1/models,
                         the two knobs by anchor grep (never a value), import guards
99-final-state.txt       the state the brain is left in: knobs, unit, /health, pids
SUMMARY.md               this file
arm_extras.py            NEW this pass: p90, underruns/100 chunks, GPU p50,
                         /metrics max, the tier-a ERROR check, per-consumer wall times
runs/<arm>/
  00-restart.txt         the knob sed, the restart, /health.mind, this start's log
  box-before.txt  box-after.txt
  01-presence-first-write.txt   presence-keepalive.log   presence.pid.txt
  02-health-before.json/.txt    03-health-after.json
  samplers.txt           every pid, and what stopped it
  gpu.csv  vllm-metrics.csv     1 Hz
  feed.jsonl  run_ids.txt  inputs.tsv  store-snapshot.sqlite
  chain.json  chain.txt  summary.json  mic_feed.stdout.txt
  measure.md  pi-journal.txt     pi_summary.py --ssh, read-only
  arm-summary.md  pacing-rows.md  yield-rows.md  arm-extras.md
preempt/
  00-preempt-on-wire.txt  01-runs.txt  02-presence-cleared.txt
  presence-keepalive.log  presence.pid.txt
```

## Changes made to the scripts, both recorded in §D.9.7

1. `run_arm.sh` line 48: the arm directory moved to `bench/14/partD/runs/<arm>/`.
2. `arm_extras.py` is new. Everything else under `bench/14/partD/` ran
   unmodified; nothing under `brain/` was touched.

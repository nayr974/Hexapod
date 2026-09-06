# `bench/13/addendum/` -- the task 13 addendum: two bounded checks

Run on `gx10-1` 2026-09-06 20:23-20:57 UTC against the deployed robot at
`10.0.0.43`, on HEAD **a239fb8**, against the brain that was already running
(`MainPID 1078906`, up since 19:55:29Z). **Nothing was restarted**: the room
state the checks turn on is read per turn from the store
(`GateStack._decide` -> `read_room(self.store)`,
`brain/src/brain/turn/gates.py:1190`), so there is nothing cached in memory
that a restart would have to clear.

Written for `docs/results/13-addendum.md`.

## What the two checks are

1. **check 1 -- the brain as it will actually run.** Ten harness turns with no
   fixture write and no keepalive, so the floor gate takes the solo bypass and
   the Tier B classifier is never called. `check1/` is the arm of record;
   `check1-perturbed/` is its first attempt, kept, with `perturbation.txt`
   saying why it was rerun.
2. **check 2 -- like-for-like with task 12 arm B.** The same ten inputs with
   `bench/11/partD/fixture_rows.py` written first and
   `bench/11/partF/fixture_keepalive.sh` running at 120 s, exactly as task 12's
   release arm B had them, so the fixture's two-occupant room makes the floor
   gate call the classifier.

Both arms: `bench/10/mic_feed.py --drive-speak 0 --inputs bench/10/inputs.tsv
--turn-timeout 420 --driven-grace 240`, mode `first_clause_hold` + release
`event` (the live knobs, unchanged, confirmed by anchor grep, `/health` and
every `decode_pacing` ledger row's `hold_release_mode`).

## The headline

| | task 12 arm B | check 1 (as it will run) | check 2 (like-for-like) |
|---|---|---|---|
| TTFT, chain `send > first delta`, p50 / p90 | 1.204 / 5.381 s | **1.424 / 2.620 s** | **2.560 / 3.624 s** |
| turns that called the Tier B floor classifier | 6 of 10 | **0 of 10** | 8 of 10 |
| the classifier call itself | 823.5-836.4 ms | -- | 826.5-836.3 ms |
| prompt / cached tokens, p50 | 16,185 / 15,680 | 29,130 / 28,224 | 28,943 / 28,224 |

`COMPARE.md` is the full three-arm table (`compare.py` builds it from each
arm's own `store-snapshot.sqlite`, so one piece of arithmetic covers all three).

## The store finding (check 1)

`state.room_now` **is** a fixture row -- writer `bench.11.partD.fixture`, last
written 2026-09-06T17:26:43Z by task 12 arm B's keepalive -- but it is **not**
what makes the classifier run, and **it was not deleted**. Its payload `ts` was
already ~3 h old, far past `FLOOR_N_PRESENT_FRESH_S = 90 s`, so
`n_present_from()` was already returning 1 and every run since 17:26:44Z had
already read `floor:solo`. See `check1/01-store-state-before.txt` for the row
verbatim and `docs/results/13-addendum.md` "Check 1" for the file:line
reasoning and the decision.

## Layout

```
00-versions.txt              HEAD, kernel, driver, CUDA, uv, both engines' /v1/models,
                             and the anchor greps of the knob names (never a value)
COMPARE.md / compare.py      the three arms side by side
03-solo-confirm/             one `/robot` turn after check 2's keepalive stopped:
                             `floor:solo`, 0 tier-b rows for the run
check1/                      the arm of record for "as it will run"
check1-perturbed/            its first attempt + perturbation.txt
check2/                      the like-for-like arm

each arm/                    box-before.txt, box-after.txt, 01-store-state-*.txt,
                             02-log-baseline.txt, samplers.txt, gpu.csv,
                             vllm-metrics.csv, metrics-check.txt, tier-a-window.txt,
                             feed.jsonl, run_ids.txt, inputs.tsv, chain.json/.txt,
                             store-snapshot.sqlite, summary.json, measure.md,
                             pi-journal.txt, arm-summary.md, pacing-rows.md,
                             ttft-and-tierb.md
check2 also                  fixture-first-write.txt, fixture-keepalive.log,
                             classifier-timeline.txt, 03-store-state-after.txt
```

## Health

| | check 1 | check 2 |
|---|---|---|
| turns that produced a run | 10 of 10 | 10 of 10 |
| terminal state | 10 FINAL | 10 FINAL |
| `tier-a-vllm.log` new lines / `ERROR\|Traceback\|Exception\|CRITICAL` | 493 / **0** | 449 / **0** |
| `400 Bad Request` | **0** | **0** |
| `tier-b-vllm.log` new lines / chat completions | 0 / **0** | 24 / **8** |
| `brain.log` new lines / `ERROR\|Traceback\|CRITICAL` | 219 / **0** | 203 / **0** |
| `/metrics` 1 Hz, running max / waiting max | 2 / 1 | **1 / 0** |
| GPU 1 Hz | 34.97 W p50, 79.95 max, 96 % util, 56 C p50 | 35.05 W p50, 80.46 max, 96 % util, 57 C p50 |
| Pi journal | read-only over ssh, `pi-journal.txt` | same |
| unmasked URL-query secrets written | **0** | **0** |

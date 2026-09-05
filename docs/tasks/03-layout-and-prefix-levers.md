# Task 03: the layout and prefix levers

Phase 1 of `REWRITE-PLAN.md`, continued. Task 02 measured the two-process
layout and left two numbers on the table
(`docs/results/02-tier-b-and-floor-deadline.md`, Part D and its addendum):

- With every ambient stream on a second process, the floor classifier
  passes its 1 s deadline with margin, but the interactive turn's TTFT rises
  from 3.27 s to 4.87 s, because Tier B is in flight during 99.9 percent of
  every interactive prefill and two CUDA contexts time-slice on GB10. Tier
  B's in-flight fraction is 46.9 percent of wall time, and 96 percent of
  that is the appraiser and the scene gist; the floor classifier is 2.6
  percent.
- The interactive turn carries about 4,100 uncached tokens behind an
  11,200-token cached prefix, and prefilling them is the whole TTFT. The
  volatile tail is 1,500 tokens; the rest is lost to the 1,600-token
  attention block.

This task measures the levers those two numbers point at, one at a time,
with the same load generator and the models already loaded. It does not
choose models. Ryan has said model choice is not to be optimized now, so
every model here is a placeholder with a pinned revision.

Results go to `docs/results/03-layout-and-prefix-levers.md`. Raw output,
scripts and logs go under `bench/03/`. Task 01 and 02 files stay as they
are; copy, do not move.

## Goal

By the end of this task we know, from files in this repo, which combination
of process layout, ambient cadence and prompt shape meets both budgets at
once on this box:

- floor classifier TTFT p95 at or under 1.0 s, and
- interactive TTFT p50 at or under task 02's all-on-A control (3.27 s),

and how close it gets to the interactive-only floor task 02 measured with
Tier B idle (2.34 s).

## Preconditions

- Both servers are up from task 02. **Restart Tier A on `STEP=7`** (MTP
  n=3) before anything else, and record it. Every Part D number in task 02
  was taken on MTP n=3, this task compares against them, and DFlash2's
  output quality is unmeasured. Sequential start, Tier A first, as task 02
  Part B measured.
- Tier B stays on `bench/02/vllm-b/serve.sh` `STEP=7` at 0.20. Its model is
  a placeholder; do not change it.
- Ryan logged out of the GNOME session on 2026-09-04 before this task.
  Confirm it with `ps aux --sort=-%cpu | head -5` and `uptime` before r0,
  record both, and repeat them before and after each run. If `gnome-shell`
  is back above 100 percent CPU, say so in the results file and proceed;
  the comparisons survive it, the absolute numbers do not. Note that Ryan's
  remote access path may now differ; do not start a desktop session.
- Nothing needs sudo.

## Part A: extend the load generator

`bench/03/loadgen.py`, a copy of `bench/02/loadgen.py` with these additions
and no other behaviour change. Every new option is recorded in
`summary.json` under `config`, and `--dry-run` still works with no server.

1. `--route STREAM=TARGET`, repeatable, TARGET `a` or `b`, for `ambient`,
   `scene` and `floor` (interactive is always `a`). Default matches task
   02's `--tier-b-*` behaviour when those are given: all three to `b`.
2. `--ambient-period`, `--scene-period`, `--floor-period` in seconds,
   defaults 10, 20, 30. The floor offset stays +2 s from interactive.
3. `--ambient-max-tokens` and `--scene-max-tokens`, defaults 60 and 80.
4. `--interactive-tail-tokens N`, default 1500: the size of the volatile
   tail (room block, self block, recall, wall clock, user text), scaled
   proportionally across those blocks.
5. `--align-prefix N`: after building the stable interactive prefix, pad it
   with filler so that its token count, as reported by the server's
   `/tokenize` endpoint at startup, is a multiple of N. Record the prefix
   token count before and after padding in `summary.json`.
6. The per-request record gains `uncached_tokens` (prompt minus cached).
7. `bench/03/compare_runs.py`: copy of task 02's, plus columns for uncached
   tokens p50, Tier B in-flight fraction (the union method from
   `bench/02/part_d_addendum.py` section 1a), floor TTFT p95, and the
   option values above, so every run in this task is one row.

Diff both scripts against task 02's copies in the results file.

## Part B: the runs

Screening runs r0 to r5 are 10 minutes each; r6 and r7 are 30 minutes. The
effects are large (a 1.6 s TTFT shift, a 100 versus 0 percent miss rate)
and 18 scored interactive turns resolve them; only the candidate needs to
show it holds. All runs: `--priority-mode send`, thinking off on every stream,
`bench/01/warmup.py` against each server after any restart, the 1 Hz
sampler from `bench/02/gpu_sample.sh`, and the minute-29 snapshot, exactly
as task 02 Part D did. Use `bench/02/run_part_d.sh` or a copy under
`bench/03/`. Tier A on `STEP=7` at 0.50, Tier B at 0.20, for every run
until Part C.

| Run | Routing (interactive / ambient / scene / floor) | Periods (ambient / scene) | Reply caps (ambient / scene) | Tail | Align | Purpose |
|---|---|---|---|---|---|---|
| `r0-control` | A / A / A / A, floor deadline 30 s | 10 / 20 | 60 / 80 | 1500 | off | Same as task 02 `all-on-a-30m`, on the restarted server, so every delta below is against a run from the same day and PID. |
| `r1-floor-only-b` | A / A / A / B | 10 / 20 | 60 / 80 | 1500 | off | The layout lever. Tier B's duty cycle falls from 47 percent to about 3. |
| `r2-decimated` | A / B / B / B | 30 / 60 | 60 / 80 | 1500 | off | The cadence lever. Same streams, a third of the fires. |
| `r3-short-replies` | A / B / B / B | 10 / 20 | 24 / 40 | 1500 | off | The reply-length lever. Tier B's cost was 87 percent decode. This changes the appraiser and gist contracts, so it is a product lever; measure it, do not adopt it. |
| `r4-aligned` | A / B / B / B | 10 / 20 | 60 / 80 | 1500 | 1600 | The block-alignment lever alone. |
| `r5-aligned-tail-500` | A / B / B / B | 10 / 20 | 60 / 80 | 500 | 1600 | Alignment plus a short tail. |
| `r6-combined` | the best of r1 to r3 by interactive TTFT p50 with floor p95 at or under 1.0 s | as that run | as that run | 500 | 1600 | The candidate. |

Also run the contention probe from task 02 (`bench/02/contention_probe.py`)
with Tier B carrying only the floor stream, 5 fires, so r1's mechanism is
confirmed the same way task 02's was.

For every run, the task 02 Part D table plus the new columns. Then, in the
results file, one table with one row per run and these columns: interactive
TTFT p50 and p95, interactive decode p50, uncached tokens p50, floor TTFT
p95 and misses at 1.0 s, ambient and scene TTFT p50 with target, Tier B
in-flight fraction, GPU power mean and p90 at 1 Hz, `MemAvailable` min.

State plainly, one sentence each:

- For each of r1 through r5, the change in interactive TTFT p50 against
  r0, and whether floor p95 stayed at or under 1.0 s.
- Whether r6 meets both budgets, with its interactive TTFT p50 and floor
  p95.
- How many uncached tokens r5 and r6 carry per turn, and what one uncached
  token costs on this box in milliseconds of TTFT, from the r0 and r5 pairs.

## Part C: prefill chunking, one A/B

Every speculative run in tasks 01 and 02 logged that
`max_num_scheduled_tokens` was set to 2048 by the speculative config and
suggested raising `max_num_batched_tokens`. On the r6 configuration, restart
Tier A with `--max-num-batched-tokens 8192` (add it through an environment
override in `bench/01/vllm/serve.sh` in the same style as `SPEC_CONFIG`,
default unset so `STEP` 1 to 8 stay byte-identical on a dry run), warm up,
and repeat r6 as `r7-batched-8192`. Record the KV pool change and the
interactive TTFT delta. Leave Tier A on whichever of r6 and r7 had the lower
interactive TTFT p50, and record which.

## Part C2: the drafter's share of the uncached tokens

Added 2026-09-04 after r6. Task 01 measured that with the MTP drafter the
last complete 1,600-token block of the prefix is never served from cache,
which would be about 1,600 of r6's 2,214 uncached tokens. Two 10-minute
runs on the r6 configuration, Tier A restarted each time, in the same
one-row table: `r8-no-spec` with no speculative config at all (add a
`NO_SPEC=1` override to `bench/01/vllm/serve.sh` that drops step 4's flag,
default unset), and `r9-dflash2` on `STEP=8`. Record uncached tokens p50,
interactive TTFT p50 and interactive decode p50 for each, and state in one
sentence what the drafter costs in TTFT against what it returns in decode.

## Part D: leave the box in a known state

- Both servers up, sequentially started, on the configuration Part C chose,
  PIDs and launch commands in the results file.
- `deploy/tier-a-vllm.service` updated only if the speculator or the
  batched-tokens flag changed; note it in the unit's header. Both units
  remain drafts.
- `bench/03/README.md` says how to reproduce every row.

## Acceptance

- Part A's two scripts exist, their diffs against task 02's are in the
  results file, and `--dry-run` runs with no server.
- r0 through r6 are recorded with the one-row-per-run table, and the
  three sets of sentences in Part B are in the results file.
- r7 is recorded, or the reason it was not reached.
- No restart, OOM or client error inside any 30-minute run; a run that
  fails is recorded and rerun once.
- The box state in Part D is recorded.

## Ryan's parts, not blocking

- Wall-meter readings are deferred: Ryan has no meter available. Leave the
  wall-watts rows out of this task's results file entirely.
- The 28 V adapter test and the QSFP port check remain open.

## Out of scope

Model changes on either tier, a DFlash2 quality evaluation (its own brief
later), STT, TTS, the head link, installing the systemd units, the second
GX10, and any change to the contracts in `REWRITE-PLAN.md` section 5.
r3 measures a contract change; adopting it is Ryan's decision. If something
outside this list blocks a step, record it and continue with the next part.

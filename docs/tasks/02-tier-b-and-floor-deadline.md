# Task 02: Tier B as a second process, and the floor-classifier deadline

Phase 1 of `REWRITE-PLAN.md`, continued. Task 01 established Tier A and
found one acceptance failure: with every ambient consumer on Tier A, the
floor classifier missed its 1 s deadline on 292 of 292 requests, and
`priority` could not help because the engine never queued
(`docs/results/01-gx10-baseline-and-tier-a.md`, Part E). `REWRITE-PLAN.md`
decision 8 and the risk table already say the fix is a second vLLM process
for the small model. This task builds it and measures whether it works.

Results go to `docs/results/02-tier-b-and-floor-deadline.md`. Raw output,
scripts and logs go under `bench/02/`. Everything in task 01's `bench/01/`
stays as it is; copy, do not move.

## Goal

By the end of this task we know, from files in this repo:

1. Which 4B-class vision model serves as Tier B on this box, on which vLLM
   flags, at what memory cost, and what Tier A had to give up to make room.
2. Whether moving the ambient appraiser, scene gist and floor classifier to
   Tier B brings floor-classifier deadline misses under 5 percent and leaves
   interactive TTFT on Tier A no worse than task 01's.
3. Correct GPU power, utilisation, temperature and clock numbers for the
   robot-shaped load, sampled at 1 Hz. Task 01's 10 s sampler aliased
   against the 10 s ambient period and read everything low.
4. Whether the three free Tier A speedups from `bench/01/vllm/tuned-recipes.md`
   section 7.1 move decode on this box, measured with the forum's battery so
   the numbers compare with the published ones.

## Preconditions

- Tier A is up from task 01 (PID 273403 at handoff, `127.0.0.1:8000`,
  `STEP=7 bench/01/vllm/serve.sh`). It will be restarted in Part A.
- The `uv` venv `/home/ryan/venvs/vllm` (vLLM 0.28.0, Python 3.12.14) is
  reused for Tier B. Same engine, same wheel; a second venv is not needed
  unless Tier B's model needs a different transformers or vLLM version, in
  which case create `/home/ryan/venvs/vllm-b` and record why.
- Push works over SSH with the deploy key registered 2026-09-04.
- Docker: the daemon is up and `ryan` is in the docker group as of
  2026-09-04, verified with `sg docker -c "docker info"` (server 29.2.1).
  The NVIDIA runtime is not registered; Part G says how to handle that.
  Re-check `docker info` at the start and record the answer.
- Nothing needs sudo. If a step seems to, record it and skip it.

## Part A: make room on Tier A

Task 01 ran Tier A at `--gpu-memory-utilization 0.70` (85 GiB reserved,
94 to 96 GiB used of 121, 26 GiB available). vLLM's own accounting was
25.3 GiB weights, 2.3 GiB activation, 57.5 GiB KV pool, and the pool was
2.5x what `8 x 65536` needs.

1. Restart Tier A with `GPU_MEM_UTIL=0.50 STEP=7 bench/01/vllm/serve.sh`
   (`serve.sh` already reads that variable). Record the KV pool in tokens
   and GiB from the log, `free -h` after load, and time to ready. The
   expectation from task 01's arithmetic is about 33 GiB of KV, about
   740k tokens, still 1.4x the `8 x 65536` requirement. If the pool comes
   in under 524,288 tokens, raise to 0.55 and record both.
2. Run `bench/01/warmup.py` so the first-request JIT spike is out of the way.
3. Record `free -h` with Tier A up and idle. This is the memory Tier B has.

## Part B: Tier B bring-up

Target: a Qwen3.5-4B class vision-language model, or its current successor
in the same family, that vLLM 0.28.0 loads on GB10 with vision, JSON
output and tool calling. Scope before downloading, the way task 01 did in
`bench/01/vllm/scoping.md`: write `bench/02/vllm-b/scoping.md` with the
candidate repo ids, sizes, quantization formats, and the reason for the
pick. Prefer an NVFP4 or FP8 checkpoint from the model authors or
`unsloth`; BF16 is acceptable at this size (about 8 GB). Record the exact
repo id and revision, and pin `--revision` on every launch.

Serve on `127.0.0.1:8004` as `tier-b` (`REWRITE-PLAN.md` section 3 gives
Tier B port 8004; Tier A stays on 8000 for now and both ports get settled
in `deploy/` at the end of Phase 1). Write `bench/02/vllm-b/serve.sh` in
the shape of task 01's, with the same `STEP`, `DETACH`, `DRY_RUN` and
`GPU_MEM_UTIL` variables.

Flags to bring up in this order, recording pass or fail, time to ready,
KV pool and `free -h` for each step:

1. Plain serve, `--max-model-len 16384`, `--max-num-seqs 8`,
   `--gpu-memory-utilization` sized so the process fits in what Part A
   left; start at 0.15 and record the number that works. vLLM checks free
   memory against `fraction x total` at startup, so the fraction is of
   121.6 GiB, not of what is free.
2. `--enable-prefix-caching`. Verify with two identical 4k prompts, the
   ambient appraiser's shape, that the second reports `cached_tokens`
   (`--enable-prompt-tokens-details` as in task 01). Record the attention
   block size the log reports; if this model is also a hybrid with a large
   block, say what that means for the 4k prefix.
3. `--scheduling-policy priority`. Load only; Part D measures it.
4. Vision: one image and four images with `--limit-mm-per-prompt
   '{"image":4}'`, using `bench/01/vllm/probe.py`'s generated PNGs. Both
   must describe the shapes correctly.
5. JSON verdict: the ambient appraiser prompt from `bench/01/loadgen.py`
   (`build_ambient_messages`) must return parseable JSON in the contract
   shape. Record whether `response_format` or guided decoding was needed.
6. Floor classifier idle latency: `bench/01/floor_probe.py` pointed at
   Tier B, 20 requests, record TTFT and total. Task 01 measured 0.402 s
   TTFT and 0.537 s total on Tier A idle; Tier B must beat both.
7. Tool calling with the parser the model card names; one request with a
   tool definition returns a parsed call. Record whether a reasoning
   parser is needed, as it was for Tier A.

Record for the final configuration: the full launch command, `free -h`
with both servers up, and both servers' idle GPU power at 1 Hz for 60 s.
Put a draft user unit at `deploy/tier-b-vllm.service`, marked untested
like Tier A's, and add a comment in both units about start order and the
memory dependency between them. The old RRRobot "sequential engine start"
rule is a hypothesis here: record whether starting both at once works or
whether the second start fails on free memory.

## Part C: fix the sampler and extend the load generator

1. `bench/02/gpu_sample.sh`: copy of task 01's with the interval at 1 s,
   and the throttle-reason column kept. Every `gpu.csv` in this task is
   1 Hz. Note the file size for a 60-minute run.
2. `bench/02/loadgen.py`: copy of `bench/01/loadgen.py` with two additions
   and no other behaviour change:
   - `--tier-b-base-url` and `--tier-b-model`. When given, the ambient,
     scene and floor streams go to Tier B and the interactive stream stays
     on Tier A. Record the target of every request in `requests.jsonl`.
   - `--floor-deadline` (default 1.0 s) so the deadline is a parameter.
   Keep `--priority-mode send` on both servers. Diff against task 01's
   copy in the results file so the change is reviewable.
3. `--dry-run` must still work with no server.

## Part D: the split runs

Three runs, all with `--priority-mode send`, thinking off on every stream
as in task 01, `bench/01/warmup.py` after every restart, and the 1 Hz
sampler running for each. Record the same table as task 01 Part E for each,
plus per-stream target and Tier B TTFT.

| Run | Server layout | Duration | Purpose |
|---|---|---|---|
| `all-on-a-30m` | Tier A at 0.50, Tier B up but unused | 30 min | Control: task 01's final run with the memory change and the fixed sampler. Also record the full distribution of floor TTFT and total so we know what deadline Tier A alone would pass. |
| `split-30m` | interactive on A; ambient, scene, floor on B | 30 min | The measurement. |
| `split-60m` | same | 60 min | The acceptance run. |

For each run: interactive TTFT p50 and p95, decode tok/s, ambient and scene
TTFT p50 by target, floor deadline misses, prefix cache hit rate from each
server's metrics endpoint, MTP acceptance on A, GPU power mean, p50, p90,
max at 1 Hz, utilisation mean, temperature max, SM clock min, throttle
reasons, `MemAvailable` min, and `free -h` at minute 30.

Ryan's part, if present: wall watts at minute 10 and 30 of `split-60m`.
Because the sampler is at 1 Hz, note the exact clock time of each reading
so the GPU-domain figure at that second can sit next to it.

State plainly, in one sentence each:

- Does Tier B bring floor-classifier deadline misses under 5 percent, and
  what is the miss rate?
- Does moving the ambient streams off Tier A change interactive TTFT p50,
  and by how much, against `all-on-a-30m`?
- What is the smallest floor deadline that Tier A alone would have passed
  at 95 percent, from the `all-on-a-30m` distribution?

## Part E: free Tier A speedups, measured with the forum battery

After Part D, with both servers up and no load generator running. Time box
three hours; record what was not reached.

1. Fetch `bench-matrix.sh` from `hasso5703/dgx-spark-qwen38` at a pinned
   commit and **read it fully before running it**. Run it only if it does
   nothing beyond HTTP calls to the URL you give it and writing files
   under the current directory. Record the commit hash and a one-line
   summary of what it does in the results file. Save a copy under
   `bench/02/battery/`.
2. Run it against Tier A as is (MTP n=3). This gives the row comparable to
   the thread's vLLM plus `unsloth` plus MTP figure of about 21 tok/s.
   Record box state with it: `uptime`, load average, time since server
   start.
3. A/B `num_speculative_tokens` 2, 4 and 5 on the MTP head, one restart and
   one battery each. Record acceptance from the metrics counters and
   emitted tokens per forward, per content type where the battery reports
   it.
4. If time remains: DFlash2. Download `z-lab/Qwen3.8-27B-DFlash2` at the
   revision `tuned-recipes.md` section 7.2 names, restart Tier A with the
   `dflash` speculative config in that section, run the battery. A load
   failure is a result; record the traceback.
5. Leave Tier A on whichever configuration won the battery on the prose
   rows, not the code rows, since the robot's turns are prose. Record the
   choice and update `bench/01/vllm/serve.sh`'s step 4 only if the winner
   is a different MTP width; a DFlash2 winner gets its own step 8 so the
   ladder stays reproducible.

## Part F: housekeeping from task 01

- `bench/01/vllm/ladder.md` names PID 162738 as the running server; add a
  one-line correction pointing at `bench/01/runs/COMPARISON.md`.
- `bench/01/README.md` and `bench/01/runs/COMPARISON.md` say temperature
  and clock columns are unaffected by the sampler cadence; the results
  file showed they are not. Add a one-line pointer to the correction in
  `docs/results/01-gx10-baseline-and-tier-a.md`, Part E.

## Part G: container cross-check, only if Docker works

Check `docker info` at the start of the task. If the socket is still
denied, record that and skip this part. If it works:

1. `docker run --rm --gpus all` on a small CUDA 13 arm64 image, `nvidia-smi`
   inside. Record the image and output. Known state on 2026-09-04: the
   daemon is up (server 29.2.1) but the NVIDIA runtime is not registered
   (no `/etc/docker/daemon.json`, default runtime `runc`), while a CDI spec
   exists at `/var/run/cdi/nvidia.yaml`. Try `--device nvidia.com/gpu=all`
   first, then `--gpus all`. If neither gives `nvidia-smi` inside the
   container, record both errors and ask Ryan to run
   `sudo nvidia-ctk runtime configure --runtime=docker` and restart
   docker; skip the rest of Part G until then. Your shell predates the
   group change, so prefix docker commands with `sg docker -c "..."` or
   open a new login shell.
2. Stop both native servers (the forum reports two engines do not fit; a
   container plus a native server is the same problem). Bring up Tier A's
   step 7 configuration in `nvcr.io/nvidia/vllm:26.08-py3` with
   `RUNTIME=docker STEP=7 bench/01/vllm/serve.sh`, recording the vLLM
   version inside, which flags the older version rejects, and time to
   ready.
3. Run the battery from Part E against it. Record the comparison with the
   native 0.28.0 row.
4. Stop the container and restart the native servers in the Part D final
   layout. Confirm both are back with `bench/01/warmup.py`.

## Acceptance

- Part B is recorded in files: model, revision, every ladder step, the
  final launch command, and `deploy/tier-b-vllm.service`.
- `split-60m` runs with no restart and no OOM on either server, and the
  floor-classifier deadline miss rate is at or under 5 percent at 1.0 s.
- Interactive TTFT p50 in `split-60m` is no worse than in `all-on-a-30m`
  by more than 10 percent, or the results file says why.
- The three sentences in Part D are in the results file.
- Every `gpu.csv` under `bench/02/` is 1 Hz.
- Part E has the baseline battery row at minimum; the A/B rows or the
  reason they were not reached.
- `bench/02/` has every script needed to reproduce the numbers, and
  `bench/02/README.md` says how.

## Ryan's parts, not blocking

- `sudo usermod -aG docker ryan` and a new login, before Part G.
- Wall-meter readings during `split-60m`.
- The 28 V adapter test (task 01 Part C) stays open and is not part of
  this task; it becomes its own short brief when the adapter arrives.

## Out of scope

STT, TTS, diarization, the head link, the second GX10, any model larger
than Tier A, and any change to Tier A's flags other than the memory
fraction in Part A and the speculator in Part E. If something outside this
list blocks a step, record it and continue with the next part.

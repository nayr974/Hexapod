# Task 24: GLM-5.3-Flash on the pair

For both workers: `gx10-2` is node 0 (the head that serves on `:8000`,
reachable on its wired LAN address 10.0.0.45 and its Wi-Fi 10.0.0.46),
`gx10-1` is node 1 (the worker rank). Ryan's word on 2026-09-08: "Putting
the robot work aside ... shut down the robot services for today, then try
to bring up the keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock model"
from `github.com/tonyd2wild/GLM-5.3-Flash-NVFP4-DFlash2-2x-DGX-Spark` with
its two-Spark playbook. The recipe wants the whole of both boxes, so the
robot's engines and brain are stopped for the day; they are restored only
when Ryan says.

The recipe's own recommended checkpoint is `RedHatAI/GLM-5.3-Flash-NVFP4`;
Ryan chose the abliterated `drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock`,
which the recipe lists as an alternative. Record that choice and, if it
fails to load or corrupts tokens where the recipe warns the stock NVFP4
does, say so and stop rather than switching checkpoints; the switch is
Ryan's. Drafter: `incoai/GLM-5.3-Flash-DFlash2`. Image:
`ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2` at
`sha256:4def0ef644cb2e9814136dcffd5e385e21bc594f48f3b292234051904abe85a6`,
digest recorded from the registry before the pull on each box, as task
17 did.

Rules that stand: no `mstflint` on either box (it took gx10-2's kernel
down at 02:30Z today; results 22, bench/22/lockup). No sudo by a worker;
the recipe's `drop_caches`, swap-off and any sysctl are Ryan's, listed in
Part C. The two workers may message each other directly for the launch
handshake in Part D only (gx10-1: `bridge:session_01GFKa7mUfcKoZ53FSRgToKX`;
gx10-2: `bridge:session_01KNtoHe3YfdyCAYqRBQWZdT`); neither changes
anything on the other's box. Never crash-loop: after two unexplained
consecutive failures, stop and report. Capture `docker logs` before any
`docker rm -f`, and run the container without `--rm` so a hang leaves
its log (tonight's lesson). Ryan's rule on size: the smoke test and a
ten-minute screening bench, not hours.

Results go to `docs/results/24-glm-pair-bench.md`, one file, each worker
writing its box's sections under its own heading. Raw output under
`bench/24/<box>/`; nothing over 5 MB.

## Part A: the robot's services down (both boxes)

gx10-1: stop `brain` and `tier-a-vllm` (the three local speech units are
already inactive); note the Pi's app will keep reconnecting and that is
fine. gx10-2: stop `tts-qwen3-vc`, `stt-nemo-speech`, `tier-b-vllm`.
Record MemFree and the GPU's resident processes after; the desktop
session on gx10-2 (439 MiB on the GPU) is noted, not killed. Write the
restore list at the top of the results: the units to start, in order,
and that they are not started until Ryan says.

## Part B: the inputs (both boxes, in parallel)

1. The image: digest from the registry first, then the pull, then the
   digest of what landed; the tag and digest must match on both boxes.
2. The checkpoint under `/var/tmp/glm-5.3-flash-nvfp4/` on each box (the
   recipe's path; a symlink from wherever the box has room is fine, and
   the recipe's `chat_template_mm.jinja` copied into the weights
   directory as it requires), verified per shard against the Hub's
   hashes with the checker task 17 fixed; free disk before and after,
   download time and the interface it came over (gx10-1's is now the
   fabric through gx10-2's NAT, which is itself a number worth having).
   The drafter under `/var/tmp/models/GLM-5.3-Flash-DFlash2/`.
3. The SM121 patch: `~/patches/sparse_attn_indexer_kpool.py` from the
   repo's `docker/sparse_attn_indexer_kpool_sm121.py`, both boxes.
4. The repo cloned at a recorded commit on both boxes; read
   `docs/DEPLOY-REPORT.md`, `docs/DFLASH2-SPECULATIVE-DECODING.md` and
   `docs/OPEN-PROBLEMS.md` and list, in the results, every step the
   launcher takes that needs adapting to this fabric.

## Part C: the fabric and the pre-launch ritual

1. NCCL environment, from what task 17's launch plan and tonight's
   probes established: both virtual NICs (`ibdev2netdev` on each box),
   `NCCL_IB_HCA` naming both, `NCCL_IB_MERGE_NICS=1`,
   `NCCL_SOCKET_IFNAME` the first fabric NIC, `NCCL_IB_ADDR_RANGE`
   covering 192.168.200.0/30 and 192.168.201.0/30, `NCCL_IB_GID_INDEX`
   unset (the drift finding), `NCCL_DEBUG=WARN` for the first boot. The
   recipe says MTU 1500 is fine; ours is 9000 on both ends and stays.
   Write the exact environment into `bench/24/env.sh`, identical on both
   boxes except the rank, and diff it.
2. Ryan's steps, on both boxes, immediately before Part D:
   `sync; echo 3 | sudo tee /proc/sys/vm/drop_caches`, then
   `sudo swapoff -a && sudo swapon -a` and `sudo sysctl vm.swappiness=0`.
   (Corrected 2026-09-08 during the task: the brief first said
   `swapoff -a`; the recipe's own docs, README 316-318, OPEN-PROBLEMS
   110-114 and the DFlash2 doc 161-165, say swap stays on, cycled, with
   swappiness 0, because the worker rank dies during the MoE marlin
   repack without it. Ryan ran the corrected form on both boxes.) Record
   what `free -g` and `swapon --show` say before and after.
3. A watchdog patience of 60 minutes for the first boot: the recipe says
   about 15 minutes of shard loading, and task 17's plan recorded about
   36 minutes of JIT tuning after any NCCL topology change. Nothing is
   declared hung before then.

## Part D: launch

Node 1 (gx10-1) first, with the launcher's `1`; it tells node 0 by
message; node 0 (gx10-2) launches about 25 s later with `0`. Both record
the launch command verbatim, the container id, and `docker logs -f` to a
file from the first line. Poll `/health` on gx10-2:8000, not
`/v1/models`. Record: time to first NCCL ring, time to shards loaded,
time to `/health` 200, the KV pool the profiler sized, GPU memory and
power on both boxes at 1 Hz through the boot, and whether JIT tuning ran.
If a rank dies, its log is captured before anything is torn down, both
ranks are torn down, and the second attempt is the last before stopping
to report.

## Part E: smoke and a ten-minute screen

1. The recipe's smoke request (`2+2=?`, `enable_thinking: false`).
2. Single-stream decode on a code prompt and a prose prompt at
   temperature 0, three runs each, tokens per second and draft acceptance
   from the server's own metrics; against the recipe's 46.9 tok/s at 74 %
   acceptance and task 03's single-box 27B numbers for scale.
3. `probes/bench_c1c6.py` for ten minutes, not the full sweep.
4. One 30k-token prompt, to exercise the SM121 top-k patch past 24k.
5. GPU power on both boxes through it, and the fabric's NCCL bandwidth
   from the log if it prints it.

## Part F: teardown and the state left

Both containers stopped (logs captured first), the ranks torn down, the
GPU memory freed, MemFree recorded. The robot's services stay down until
Ryan says; the restore list from Part A is the last section of the
results. Push from both boxes.

## Acceptance

- Part A's stop and the restore list.
- Part B's inputs verified, digests matching on both boxes.
- Part C's environment in the repo and Ryan's ritual recorded.
- Part D's boot timeline on both boxes, or two attempts' logs and a stop.
- Part E's numbers, or how far it got.
- Part F's teardown; nothing over 5 MB; no secrets.

## Ryan's parts

- Authorise the stops in `gx10-2`'s own session if it asks (its
  permissions need his word there for the speech-path units).
- `drop_caches` and `swapoff -a` on both boxes before Part D, when the
  workers say the inputs are in.
- The word to restore the robot's services afterwards.

## Out of scope

Any tuning beyond the recipe's shipped flags, the TP4 variant, the vision
template beyond copying it where the recipe requires, DeepSeek, and any
change to the robot's code. If something blocks a step, record it and
continue with the rest.

## Attempt 2 (added 2026-09-08 06:20Z, Ryan: "ready for attempt 2")

Attempt 1 (results 24) got both ranks through the ring, the weights and
the repack, allocated the pinned 6.0 GiB KV pool cleanly, and then
starved both boxes inside FlashInfer autotuning: MemFree under 1 GiB for
twenty minutes with the GPU idle and 16 GiB of swap untouched, until the
power button. The recipe's `docs/GB10-KV-MEMORY-LADDER.md` and
`OPEN-PROBLEMS.md:127-136` explain it: with `kv_cache_memory_bytes`
pinned, vLLM ignores `--gpu-memory-utilization` and reserves no host
headroom; the authors' 4.14 GiB worked 3 of 3 and every pin at or above
5.5 GiB died 5 of 5.

**One change:** the pin goes to **4,445,864,591 bytes (4.14 GiB)** on
both boxes, in `bench/24/launch-pair-hexapod.sh`, marked `HEXAPOD:` with
the ladder citation. Nothing else changes: same image, checkpoint,
drafter, patch, NCCL environment, `max_model_len`, order of launch. If
the engine prints a suggested `--kv-cache-memory` at any point, record it
verbatim; it is the number attempt 3 would use if this one fails.

**The watchdog, on each box, started before its rank:**
`bench/24/<box>/watchdog.sh`, 1 Hz: when MemFree is under 2 GiB **and**
GPU utilisation is 0 % for 60 consecutive seconds (either alone
false-positives during shard load), it writes the reason and the time,
captures `docker logs` of its rank to a file, stops its container by id,
and messages the other worker to do the same. Its PID is recorded; it is
stopped by PID after `/health` answers.

**Preconditions, in order:** all five robot units inactive and disabled
on both boxes (attempt 1's disable); `vllm_glm53` from attempt 1 removed
on both boxes after its log is confirmed saved; MemFree over 110 GiB on
both; Ryan's ritual on both boxes immediately before launch
(`drop_caches`, swap cycle, `vm.swappiness=0`; the reboot reset
swappiness to 60); the watchdogs running.

**Launch:** as Part D, gx10-1 rank 1 first, gx10-2 rank 0 about 25 s
later, sixty minutes of patience unless the watchdog fires. Then Part E
as written. If attempt 2 fails, stop: two failures is the recipe's own
limit, and the next step is the profiler's suggestion or the recipe's
recommended checkpoint, both Ryan's decisions.

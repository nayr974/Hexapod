# Draft: launching DeepSeek V4 Flash across the GX10 pair

**Status: a plan, not a run. Nothing in this file has been executed.** Task 17
Part D.2 prepares the pair; the brief is explicit that nothing is launched,
because without the QSFP cable there is no second rank and the recipe wants the
whole box. Written on `gx10-2`, 2026-09-07. Every number about `gx10-2` is
measured; every number about the recipe is the upstream author's and is labelled
as such.

Sources: `DESIGN-SUMMARY.md` 6.3 and its link list; the recipe repo
`tonyd2wild/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark` at
`d841fdbc519e9543c7697617311d023e06905afa`, cloned to
`/home/ryan/build/pair-recipe/tonyd2wild`.

## 1. Which lane, and which checkpoint

The recipe repo carries **two** supported lanes. They are not interchangeable:
different checkpoint, different image, different flags.

| | **0731 text lane** (this plan) | vision lane |
|---|---|---|
| checkpoint | `deepseek-ai/DeepSeek-V4-Flash-0731` | `deepseek-ai/DeepSeek-V4-Flash-Vision-Exp` |
| size | 155.44 GiB, 74 files, 48 shards | 156.31 GiB, 84 files |
| recipe file | `sparkrun/deepseek-v4-flash-0731-dspark-nvfp4-1m-vllm.yaml` | `launchers/ds4-vision-tp2.sh` |
| image | `ghcr.io/bjk110/vllm-spark@sha256:d8492e76…f027be` (pinned **by digest**) | `ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b` |
| `gpu-memory-utilization` | **0.78** | 0.85 |
| `max-num-seqs` | **6** | 12 |
| extra staging | none — self-contained | six files bind-mounted from `/var/tmp` |

**This plan takes the 0731 text lane**, for three reasons. It is what
`DESIGN-SUMMARY.md` 6.3's headline row describes (V4 Flash on two GB10s at FP8,
"~167 GB" — the checkpoint is 166,898,661,074 B = 166.9 GB, so 6.3's figure is
the whole checkpoint, not the per-box share). It is the lane the repo says to
use for text. And it is self-contained: `sparkrun/` pins its image by digest and
needs no hand-staged patch files.

**A trap worth naming.** `prepare-dspark-model-cache.sh` still defaults to
`DSPARK_MODEL=deepseek-ai/DeepSeek-V4-Flash-DSpark`, which is the **preview**
checkpoint. `DEFAULT-CONFIG.md`'s 2026-07-31 note supersedes it — *"This repo now
targets `DeepSeek-V4-Flash-0731`"* — and README, `docs/PORTABILITY.md` and
`DSPARK-SHARED-EXPERT-FIX.md` all quote their numbers against 0731. The two are
within 5 KB of each other in total size, so a wrong download looks right on disk.
This task started on the preview by following the script's default, caught it
from the superseding note, stopped, deleted the partial, and re-downloaded 0731.

## 2. What is on `gx10-2` now, verified

| Artefact | State |
|---|---|
| `deepseek-ai/DeepSeek-V4-Flash-0731` @ `7872f01b1d1fe23eabc4c98b48bffcef5a386062` | downloaded, **155.44 GiB**, hash-verified — see Part D.2 in the results |
| `ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-…-p2b` | pulled, digest `sha256:c2560d5a…15440`, **arm64/linux**, 13,226,812,244 B |
| `ghcr.io/bjk110/vllm-spark@sha256:d8492e76…f027be` | **not pulled**; manifest confirmed reachable anonymously, 23 layers, 12.32 GiB compressed |
| recipe repo | cloned at `d841fdbc…`, launcher hashes match the repo's own published record |
| patch files | 7 under `patches/`, all sha256-recorded; 2 overlay sources recorded |

`gx10-1` holds **none** of this. Everything in section 5 has to be done there too.

## 3. Memory: the pair cannot share this box with the speech engines

This is the finding that governs the whole plan.

Measured on `gx10-2` with all three speech engines up and healthy:

| Consumer | GPU |
|---|---|
| Tier B vLLM at `--gpu-memory-utilization 0.20` | 19,730 MiB |
| TTS container | 5,613 MiB |
| STT | 1,094 MiB |
| Xorg / GNOME remote-desktop session | 439 MiB |
| **in use** | **26,876 MiB = 26.25 GiB** |
| **free of 121.6 GiB unified** | **≈ 95.4 GiB** |

The 0731 lane asks for `gpu_memory_utilization: 0.78`. On a GB10 that fraction is
of **total** memory, and total is host memory, so the ask is
0.78 × 121.6 = **94.85 GiB**.

94.85 GiB wanted against 95.4 GiB free is a margin of about **half a gigabyte**.
That is not a fit. Task 01's failure 2 is the precedent: vLLM compares its
requested fraction against free memory at startup and refuses outright — on
`gx10-1` it refused 0.92 (111.9 GiB) against 111.55 GiB free, a shortfall of a
third of a gigabyte. The same check will refuse here on any ordinary variation,
and the 0.78 figure is itself not headroom to trim: `sparkrun`'s comment records
that 0.80 *boots and passes smoke tests, then dies under traffic* (upstream
issue #8), because DSpark allocates its buffers on the first real request rather
than at boot.

**So the three speech engines must be stopped before a rank starts here**, and
`gx10-2` cannot serve task 19's speech role and a pair rank at the same time.
With the engines stopped, the arithmetic is comfortable: ≈121.2 GiB free against
94.85 GiB wanted, ≈26 GiB spare.

Weights alone, for the record: 155.44 GiB across TP=2 is **≈77.7 GiB per rank**,
leaving ≈17 GiB per box inside the 94.85 GiB budget for KV, activations and the
drafter. Upstream reports a KV pool of 1,548,597 tokens for the text lane at
`nvfp4_ds_mla` — their number, not measured here.

**This is a scheduling decision, not a technical one, and it belongs to the
planning session.** The pair and the speech box are mutually exclusive uses of
`gx10-2` until something changes.

## 4. Preconditions, in the order they bind

1. **The QSFP cable.** Nothing runs without it. Both boxes' ConnectX-7s are
   fitted and were probed at boot, then powered down by the `cx7-pcie-hotplug`
   driver for want of a cable: both root ports read `runtime_status=suspended`,
   `lspci -nn -d 15b3:` is empty, and there are no `enp1s0f*` netdevs. Ryan has a
   0.5 m 200G QSFP56 passive DAC on order. Attaching it should bring back four
   functions per box.
2. **`gx10-2`'s speech engines stopped** — section 3.
3. **Both boxes at the same software baseline.** `gx10-2` is there as of task 17
   Part B; `gx10-1` was already.
4. **The checkpoint on both boxes**, or one exporting to the other. 155.44 GiB
   per box if copied; `gx10-1`'s free disk has not been checked by this session
   and is `gx10-1`'s worker's to report.
5. **MTU 9000 on both ends**, persisted. See section 6.

## 5. The two-box launch, as it would run

Addresses are placeholders until the cable exists and the interfaces appear.

| rank | box | role | port |
|---|---|---|---|
| 1 | `gx10-2` | worker, `--headless` | — |
| 0 | `gx10-1` | head, serves the OpenAI-compatible API | 8888 |

**Start order: rank 1 first, then rank 0.** The recipe's own TP4 instructions
start the workers and the head last (`3, 2, 1, then 0`); the head is what binds
the served port and it expects its workers to be reachable.

Which box should be the head is **not settled here**. `gx10-1` holds the brain
and the robot's head link, so serving from `gx10-1` keeps the brain's hop local;
against that, `gx10-2` is the box with no other duties once its engines are
stopped. Recommend `gx10-1` as head, and record it as a decision for the
planning session rather than a conclusion.

Serve flags, from `sparkrun/deepseek-v4-flash-0731-dspark-nvfp4-1m-vllm.yaml`:

```
--tensor-parallel-size 2 --pipeline-parallel-size 1
--served-model-name deepseek-v4-flash-0731
--kv-cache-dtype nvfp4_ds_mla
--block-size 256
--max-model-len 1048576
--max-num-seqs 6
--max-num-batched-tokens 8192
--gpu-memory-utilization 0.78
--tokenizer-mode deepseek_v4
--tool-call-parser deepseek_v4 --enable-auto-tool-choice
--reasoning-parser deepseek_v4
--speculative-config '{"method":"dspark","num_speculative_tokens":5,"draft_sample_method":"probabilistic"}'
--default-chat-template-kwargs '{"thinking":false}'
--nnodes 2 --node-rank <0|1> --master-addr <head fabric IP> --master-port 25440
```

`k=5` is not a free parameter: the drafter emits exactly 5 tokens per pass, and
the repo's rule is **`k <= 5`, or a multiple of 5**. `k=7` boots and then crashes
on first generation. The 0731 model card's own `k=7` recommendation does not work
on this runtime. Any `k=3` guidance in that repo is retracted (its issue #48).

Container: `network_mode: host`, `ipc: host`, `shm_size: 64gb`, all GPUs via CDI,
`-v /dev/infiniband:/dev/infiniband`, memlock unlimited.

## 6. NCCL, and two places the recipe contradicts itself

The launcher ships **placeholders** for this fleet's devices and says so. On the
GX10s the netdevs task 01 saw at boot were `enp1s0f0np0`, `enp1s0f1np1`,
`enP2p1s0f0np0`, `enP2p1s0f1np1`; map RDMA device to netdev with `ibdev2netdev`
once the cable is in, and do not assume the launcher's `rocep1s0f0`.

**The GB10 QSFP port is two virtual NICs (2 × PCIe x4), not one.** With one
configured, `DEFAULT-CONFIG.md` measured ~98 Gb/s; with both listed and
`NCCL_IB_MERGE_NICS=1`, **161 Gb/s** (+64 % busbw on nccl-tests). Both interfaces
need an IP on **separate subnets**, and on DGX OS they must be persisted with a
**netplan drop-in** — `nmcli` profiles live in `/run` and evaporate on reboot.

Two contradictions between `launchers/ds4-vision-tp2.sh` and the dual-HCA note in
`DEFAULT-CONFIG.md`, to be resolved in favour of the note, which is the later
field report:

| | launcher sets | dual-HCA note says |
|---|---|---|
| `NCCL_IB_GID_INDEX` | `3` | **leave unset** — GID indexes drift when interface events reshuffle the table (3→4 within 30 min observed); a pinned index hangs the TP handshake silently on one HCA |
| `NCCL_IB_MERGE_NICS` | `0` | **`1`** — this is the setting worth +64 % busbw |

The rest of the launcher's NCCL block is a reasonable starting point:
`NCCL_NET=IB`, `NCCL_IB_DISABLE=0`, `NCCL_CROSS_NIC=0`, `NCCL_CUMEM_ENABLE=0`,
`NCCL_IGNORE_CPU_AFFINITY=1`, `NCCL_DEBUG=WARN`, `NCCL_NVLS_ENABLE=0`, with
`NCCL_SOCKET_IFNAME` / `GLOO_SOCKET_IFNAME` / `TP_SOCKET_IFNAME` all set to the
fabric interface.

**MTU 9000 on both ends**, checked after every reboot: a firmware capsule reboot
has been seen resetting one side to 1500, which shows up as
`IBV_WC_RETRY_EXC_ERR(12)` on large transfers rather than as an MTU error.

**Do not call the first boot a hang.** After any NCCL topology change the first
start re-runs JIT tuning — ~36 minutes observed upstream. A watchdog that gives
up at 20 minutes will "confirm" a hang that is not one. Budget an hour for the
first successful pair boot.

## 7. What this plan does not know

- **Nothing here is measured on a pair.** Every throughput, KV-pool and
  time-to-healthy figure in the recipe is the upstream author's, on their
  hardware and their fabric — a switched CRS812 fabric, not the direct DAC Ryan
  has ordered. Direct-attach behaviour may differ.
- **The `bjk110` image has not been pulled or run here**, only confirmed
  reachable and recorded by digest.
- **`gx10-1`'s side is untouched** — its disk space, its ConnectX-7 after the
  cable, and its willingness to give up the GPU are all its worker's to report.
- **Which box is the head** is a recommendation, not a decision.
- **Whether the pair is worth the speech box** is the real open question, and
  section 3 says it is a straight either/or on `gx10-2` today.

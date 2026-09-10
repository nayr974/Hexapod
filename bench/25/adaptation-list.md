# Task 25 Part B.3 — every line of the recipe that must change for this fabric and this checkpoint

Recipe: `tonyd2wild/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark`
at **`d841fdbc519e9543c7697617311d023e06905afa`** (2026-09-02), the commit task
17 cloned, clone at `/home/ryan/build/pair-recipe/tonyd2wild`, working tree
clean. `origin/main` has moved one commit to `43201d1` (2026-09-10, "README:
point to the DeepSeek-V4.1-Flash four-Spark vLLM repo") which touches
`README.md` only and none of the files below, so the pin stays at `d841fdb`.

## 0. Which recipe this is — the brief's file list points at the vision lane

`CURRENT.md` is explicit that this repo carries **two** recipes:

> **The text-lane 0731 compose recipe** — `DEFAULT-CONFIG.md`,
> `docker-compose.dspark.yml`, `.env.dspark.example` ... is a **second
> documented recipe** for the text checkpoint ... **It is not the vision
> recipe: if you are serving the vision build, use the launchers above.**

Our checkpoint is text-only. So the entry point is **`docker-compose.dspark.yml`
+ `.env.dspark`**, and the authority on flags is **`DEFAULT-CONFIG.md`**, not
`VISION-EXP-DEFAULT-CONFIG.md`, which the brief lists. `launchers/ds4-vision-tp2.sh`
is still worth reading — it is the only file that shows a real two-box fabric
adaptation — but it must not be run against this checkpoint (item 6).

## 1. Fabric addresses

| variable | recipe ships | ours | why |
|---|---|---|---|
| `MASTER_ADDR` | `head-roce-ip` (launcher: `192.168.192.3`) | `192.168.200.2` | gx10-2 plane A |
| `WORKER_HOST` | `worker-host-or-roce-ip` | `192.168.200.1` | gx10-1 plane A |
| `VLLM_HOST_IP` | `head-roce-ip` | `192.168.200.2` | this box |
| `WORKER_VLLM_HOST_IP` | `worker-roce-ip` | `192.168.200.1` | gx10-1 |
| `MASTER_PORT` | `25000` | `25000` | unchanged, per the brief |
| `VLLM_PORT` | `8888` | **`8000`** | the brief checks `/health` on `192.168.200.2:8000`, and Ryan's Open WebUI already points at `http://10.0.0.45:8000/v1` |

Both of gx10-1's planes answer from here: `192.168.200.1` and `192.168.201.1`
both reply to ping.

## 2. HCAs and the dual-NIC merge

`ibdev2netdev` on gx10-2:

```
rocep1s0f0   port 1 ==> enp1s0f0np0    (Up)   192.168.200.2/30  MTU 9000
rocep1s0f1   port 1 ==> enp1s0f1np1    (Down)
roceP2p1s0f0 port 1 ==> enP2p1s0f0np0  (Up)   192.168.201.2/30  MTU 9000
roceP2p1s0f1 port 1 ==> enP2p1s0f1np1  (Down)
```

- `NCCL_IB_HCA`: recipe placeholder `rocepXsYfZ,rocePWpXsYfZ` → **`rocep1s0f0,roceP2p1s0f0`**.
- `NCCL_IB_MERGE_NICS`: the **launcher** hardcodes `0` and says why — on the
  author's fleet plane B was link-local on one node (`169.254.61.52` vs
  `192.168.193.1`), so merging would build RC QPs across mismatched subnets.
  **That constraint is theirs, not ours**: both our planes sit on proper /30s
  with MTU 9000 on both ends. `.env.dspark.example` ships `1`, and task 24 ran
  these two HCAs merged. **Ours: 1.**
- `NCCL_SOCKET_IFNAME`: the example lists **both** netdevs. **Ours lists one**,
  `enp1s0f0np0`. This variable also feeds `GLOO_SOCKET_IFNAME` and
  `TP_SOCKET_IFNAME` through the compose defaults, and those are
  single-interface bootstrap sockets; the merge happens at the IB layer above.
  Task 24 ran exactly this shape and the ranks met.
- Added, not in the example, carried from task 24's proven env:
  `NCCL_IB_ROCE_VERSION_NUM=2`, `NCCL_IB_ADDR_FAMILY=AF_INET`,
  `NCCL_IB_ADDR_RANGE=192.168.200.0/22` (must span **both** /30s; 200.0–203.255
  contains both and nothing else, and the LAN is 10.0.0.0/24).
- `NCCL_CROSS_NIC`: example `1`, task 24 used `0`. **We ship the example's `1`**
  and flag it: this is the one fabric value where we diverge from what is
  proven on this hardware. If the ranks fail to meet, it is the first thing to
  try at `0`.

## 3. `NCCL_IB_GID_INDEX` — removing it from the env file is NOT enough

The guide ships `3` and its own comment says never to re-enable it, because GID
table indexes drift. On our pair it is worse than drift: **gx10-2 has its IPv4
RoCE v2 GID at index 3 and gx10-1 at index 5** (task 19's probe, results 24
Part C.1), so no single pinned value is correct on both boxes, and the wrong
one hangs the TP handshake *silently* on one HCA.

The example also warns:

> If your compose maps this variable, map it to null — an EMPTY STRING parses
> as 0, which selects the fe80 link-local GID and is worse than the pin.

**`docker-compose.dspark.yml` maps it exactly the way the warning describes**:
`NCCL_IB_GID_INDEX: "${NCCL_IB_GID_INDEX:-}"`. Leaving the line out of
`env.dspark` therefore does not remove the variable — it sets it to `""`.
Measured, not assumed:

| compose form | var in shell | what reaches the container |
|---|---|---|
| stock `"${NCCL_IB_GID_INDEX:-}"` | unset | **`NCCL_IB_GID_INDEX=` (empty — the bad case)** |
| with our `NCCL_IB_GID_INDEX: null` | unset | **absent** ✓ |
| stock | `3` | `3` |
| with our null | `3` | `3` (deliberate pinning still possible) |

Fix: `bench/25/docker-compose.override.yml` maps it to `null`. **The launching
shell must also not have `NCCL_IB_GID_INDEX` set**, or it passes through.

## 4. `restart: unless-stopped` → `no`

The stock compose sets `restart: unless-stopped`. This box has had four abrupt
stops (results 25), and results 24 records that units coming back by themselves
after a reboot is precisely what surprised us at 05:44Z on 2026-09-08. Task 24's
containers ran `--restart no`. Changed in the override.

## 5. `--max-cudagraph-capture-size` is missing from the compose path

`DEFAULT-CONFIG.md`: "**`--max-cudagraph-capture-size` MUST equal
`--max-num-seqs`**". Both launchers pass it; the compose `command:` never does.
Rendering rank 0 confirmed it absent. With `MAX_NUM_SEQS=12` it must be `12`.
Compose cannot append to a command, so the override restates the command in
full with that one flag added and nothing else changed.

## 6. The checkpoint is text-only — do NOT carry the vision lane's overrides

`launchers/ds4-vision-tp2.sh` passes
`--hf-overrides '{"architectures":["DeepseekV4VForConditionalGeneration"]}'`
and bind-mounts four ported files (`ds4v_model.py`, `ds4v_vision.py`,
`ds4v_mm.py`, `ds4v_registry.py`). All of that exists because the Vision-Exp
checkpoint needs a class the image does not ship. **Ours does not.** Read from
the image today:

```
DeepseekV4ForCausalLM:                True   <- our checkpoint's class
DeepseekV4VForConditionalGeneration:  False  <- only exists via the vision registry patch
```

So: no `--hf-overrides`, no `ds4v_*` mounts. Confirmed absent from the render.

## 7. Patches 3, 4, 5

The launcher bind-mounts `/var/tmp/patch3-scheduler.py` and
`/var/tmp/spec-dspark.py` and exits if either is missing. The **compose path
mounts neither**, and its comment says why:

> DSpark source patches are baked into the image from `recipe/overlay/` (see
> README "vLLM version note"); do not bind-mount a proposer copy here — a copy
> from one vLLM version crashes another.

All three target files exist inside our image. Checked what is actually
mountable, and the answer is nothing:

- **Patch 3 has no file to mount.** `patches/` contains no `0003-*`; the only
  `patch3-scheduler.py` in the tree is under `verified-deployed-2026-07-04/`,
  which `CURRENT.md` lists under **"Do not use"**. The real source is
  `recipe/overlay/vllm/v1/core/sched/scheduler.py`, i.e. baked into the image.
- **Patch 5 has no mountable source for our image.** `patches/` has
  `0005-port-vllm-0.25-apply.py` (a port script) and
  `0005-suppress-stops-in-reasoning.patch` (a diff) — neither is a module to
  bind-mount, and the compose's own comment warns that a proposer copy from one
  vLLM version crashes another.
- **Patch 4 is the mandatory one and is checked, not mounted.**
  `DSPARK-SHARED-EXPERT-FIX.md`: without it the draft's always-on shared expert
  loads uninitialised, 12 tensors are dropped via a `logger.debug` invisible at
  INFO, and decode runs at **about half speed with perfect output quality** —
  "a warm smoke test passes on a broken deployment". Measured cost on the
  vision port: count-to-100 50.7 → 80.1 tok/s once restored.

`scripts/check-patch4.sh` takes container names and `docker exec`s into them, so
it can only run **after** boot. Sequence: boot, run it on both containers, and
mount `spec-dspark.py` **only if it reports FAIL**. Mount nothing pre-emptively.
(Settled with gx10-1; the file claims above verified in this clone.)

## 15. `fp8_ds_mla` is not a fallback on this tree

`.env.dspark.example` offers `fp8_ds_mla` as "the conservative choice when
4-bit KV quality under long agentic context matters more than reach", and both
names are valid in the image. But
`benchmarks/campaign-2026-08-20/RESULTS-BLUEY-2026-08-20.md:29` records:

> ✗ KV `fp8_ds_mla` — **label-only on this tree for deepseek_v4** (same 584
> B/token, same kernels)

So it is not a lever at all here: same bytes per token, same kernels. If
`nvfp4_ds_mla` misbehaves against these FP8 weights, the real levers are
`gpu_memory_utilization` and `max_model_len`. Recorded because the example's own
comment would otherwise send the next person down a dead end.

## 8. Caches on local disk

`JIT_CACHE_DIR` uncommented to `${HOME}/.cache/vllm-dspark` (node-local NVMe),
a separate tree from `HF_CACHE`. The compose already points all seven JIT
caches at the `/vllm-cache` mount and sets `VLLM_CACHE_ROOT=/vllm-cache`.

**`DEFAULT-CONFIG.md`'s last line contradicts this** — it ends with
`VLLM_CACHE_ROOT=/cache/huggingface/vllm-cache`, i.e. the JIT tree *inside* the
HF cache, which is the exact configuration issue #27 documents as causing a
torch.compile makedirs race, DeepGEMM `runtime != nullptr`, and a silently
ABI-mismatched FlashInfer `sampling.so`. **Follow the compose, not that line.**

## 9. Model path

`LOCAL_MODELS_DIR=/var/tmp` (the parent, mounted `/models:ro`) and
`DSPARK_MODEL=/models/deepseek-v4-flash-dspark-ablit`. The compose warns that
`DSPARK_MODEL` must name a real directory inside the mount — a symlink out of
it resolves to a host path the container cannot see and vLLM then reads the
value as a Hub repo id.

## 10. `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE`

Example ships `0`/`0`. **Ours: `1`/`1`.** The weights are local and verified,
and the serve path must never reach the Hub; the token is a download-time
credential only and is not in `env.dspark`.

## 11. Context length

`MAX_MODEL_LEN=1048576`, confirmed against this checkpoint's own `config.json`
(`max_position_embeddings: 1048576`, YaRN `factor: 16` × `original: 65536`).
`CURRENT.md` retracts the `1500000` guidance still carried in
`vision-exp/README.md`'s "Measured" table.

## 12. `MTP_NUM_TOKENS`

`5`, not `3`. `CURRENT.md` retracts every `k=3` note in the repo (issue #48):
that A/B ran without the Patch 4 mount, which collapses draft acceptance.

## 13. Patience, not a hang — for whoever writes the watchdog

`DEFAULT-CONFIG.md`'s dual-HCA note:

> First boot after ANY NCCL topology change re-runs JIT tuning (**~36 min
> observed**) — a watchdog that gives up at 20 min will "confirm" a hang that
> isn't one.

This will be our first boot of this image on this topology. Task 24 lost time
to watchdogs twice, in both directions. The brief already allows 60 minutes.

## 14. The image bakes a fabric environment, and compose passes only what it lists

Raised by gx10-1's Part B (`bench/25/gx10-1/B4-image-env-findings.md`),
confirmed here against this image's own `Config.Env`. **`docker-compose.dspark.yml`
has no `env_file`**, so it delivers only the names in its `environment:` block.
A value set in `env.dspark` whose name is *not* in that block never reaches the
container, and the image's baked value survives instead.

Rendered rank 0 and compared all 84 baked variables against the 71 compose
passes. Seven fabric-relevant ones fell through:

| variable | baked | why it matters here |
|---|---|---|
| `NCCL_IB_ADDR_RANGE` | `192.168.192.0/24` | **launch-breaker.** `env.dspark` sets `192.168.200.0/22`; without an override the baked value wins and **neither** of our fabric addresses (`192.168.200.2/30`, `192.168.201.2/30`) is inside it |
| `MN_IF_NAME` | `enP7s7` | see below |
| `OMPI_MCA_btl_tcp_if_include` | `enP7s7` | see below |
| `NODE_IP` | `192.168.50.58` | an address on neither box |
| `NCCL_P2P_DISABLE` | `1` | in neither the example nor the compose; nobody chose it |
| `NCCL_IB_ROCE_VERSION_NUM` | `2` | happens to equal ours |
| `NCCL_IB_ADDR_FAMILY` | `AF_INET` | happens to equal ours |

**`enP7s7` is not dead on gx10-2.** The hand-off described it as "the dead wired
port on gx10-2". It is the **LAN interface**: `10.0.0.45/24`, MTU 1500, UP — the
very address Part F points Open WebUI at. A live wrong interface is worse than a
dead one: `MN_IF_NAME` and `OMPI_MCA_btl_tcp_if_include` left at the baked value
would quietly carry traffic over the 1500-MTU LAN instead of the 9000-MTU RoCE
fabric, rather than failing loudly. (`NCCL_SOCKET_IFNAME`, `GLOO_SOCKET_IFNAME`
and `TP_SOCKET_IFNAME` also bake to `enP7s7`, but the compose *does* list those,
so `env.dspark` already overrode them.)

All seven are now in `bench/25/docker-compose.override.yml`, and the two with no
prior line (`NCCL_P2P_DISABLE`, and `NODE_IP` which tracks `VLLM_HOST_IP`) were
added to `env.dspark` so gx10-1 picks them up from the same file. Re-rendered:
14 of 14 fabric variables correct, `NCCL_IB_GID_INDEX` absent.

The other 16 fall-throughs are toolchain and conda paths (`CUDA_HOME`,
`NVCC_PREPEND_FLAGS`, `MAMBA_*`, `PATH`, `HOME=/tmp`, …) which are correct as
baked and which the compose command re-exports anyway. Three are worth knowing
rather than changing:

- **`UCX_NET_DEVICES=rocep1s0f0:1,roceP2p1s0f0:1`** — names **both** of our
  HCAs, correctly, by luck: the GB10 enumerates the same device names on every
  box. Note the image is internally inconsistent here, baking both HCAs for UCX
  but only `rocep1s0f0` for NCCL.
- **`OMP_NUM_THREADS=4`**, in neither the example nor the compose.
- **`VLLM_ENFORCE_STRICT_TOOL_CALLING=0`** and `TRITON_CACHE_AUTOTUNING=1`.
  The Triton autotune cache still lands node-local because the compose points
  `TRITON_CACHE_DIR` at `/vllm-cache/triton-cache`.

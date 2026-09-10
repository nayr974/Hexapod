# Task 25 B.1/B.4 (gx10-1): what the launcher IMAGE bakes in, and why it matters

Read 2026-09-10T14:24Z from
`ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-pr1-nvfp4-probe-c-keys-concurrency-p2b`
@ `sha256:c2560d5a7a5f66209689e1de33feef292e1349f6b51e411b6f2bc96414e15440`,
via `docker image inspect` only — no container was created or run. Raw in
`B4-image-cache-env.txt`.

**Everything below is inherited by the container unless we explicitly override
it.** That is the headline. The image ships a complete, opinionated environment
from the author's own two-Spark rig, and several of its values are actively
wrong for this pair — not merely absent.

## 1. The JIT cache question from task 24 is answered — by the COMPOSE, not the image

Task 24's GLM run bind-mounted `/var/tmp/glm53-vllm-cache` at `/cache` and it
stayed **empty at 4.0K** while TileLang recompiled `mhc_pre_big_fuse_with_norm_tilelang`
seven times in one day (results 24, Part F). The reason is now visible: that was
a *different image*, and the cache variables were never set in it.

This image **does** set all seven, but pointed under `/cache/huggingface`:

| variable | image default | **compose overrides to** |
|---|---|---|
| `VLLM_CACHE_ROOT` | `/cache/huggingface/vllm-cache` | `/vllm-cache` |
| `TILELANG_CACHE_DIR` | `/cache/huggingface/tilelang` | `/vllm-cache/tilelang` |
| `TRITON_CACHE_DIR` | `/cache/huggingface/triton-cache` | `/vllm-cache/triton-cache` |
| `TORCHINDUCTOR_CACHE_DIR` | `/cache/huggingface/torchinductor-cache` | `/vllm-cache/torchinductor-cache` |
| `DG_JIT_CACHE_DIR` | `/cache/huggingface/deepgemm-cache` | `/vllm-cache/deepgemm-cache` |
| `TORCH_EXTENSIONS_DIR` | `/cache/huggingface/torch_extensions` | `/vllm-cache/torch_extensions` |
| `FLASHINFER_WORKSPACE_BASE` | `/cache/huggingface/flashinfer` | `/vllm-cache/flashinfer` |

**CORRECTION to an earlier draft of this file.** It said `JIT_CACHE_DIR` is not
a variable this stack reads and that one mount at `/cache` would carry all seven
caches. Both are wrong for the path we are actually taking. Reading the image
alone gives the image's defaults; `docker-compose.dspark.yml:57` and `:66-73`
supersede them. The correct statement:

- `JIT_CACHE_DIR` **is** the right variable. It is the **host** path for a
  node-local mount: `${JIT_CACHE_DIR:-${HOME}/.cache/vllm-dspark}:/vllm-cache`
  (`docker-compose.dspark.yml:57`).
- All seven caches are deliberately moved **off** the HF tree onto that separate
  mount. Two mounts, not one: `HF_CACHE` → `/cache/huggingface` (weights,
  tokenizer) and `JIT_CACHE_DIR` → `/vllm-cache` (compiled artefacts).
- `bench/25/env.dspark` sets `JIT_CACHE_DIR=${HOME}/.cache/vllm-dspark`, which on
  this box is `/home/ryan/.cache/vllm-dspark` on the local NVMe. **Correct as
  shipped** — nothing to change for rank 1.

**Why it must be node-local**, quoting the compose's own comment
(`docker-compose.dspark.yml:48-57`): seven caches are written concurrently by
both ranks, and on a shared cache the failures are "serial and misleading — a
torch.compile makedirs race, DeepGEMM `runtime != nullptr` from half-written
cubins, and — worst — an ABI-mismatched FlashInfer `sampling.so` built by one
node and silently loaded by the other, silent because this stack runs
`FLASHINFER_DISABLE_VERSION_CHECK=1`. None of the error messages point at the
cache." Reported as issue #27. That is the race the planning session flagged;
the fix is already in the env file, and the thing to verify is that it stays
local on *both* boxes.

Post-boot acceptance test (this is what task 24 never had): after boot 1,
`/home/ryan/.cache/vllm-dspark/tilelang` must be **non-empty**, and boot 2 must
not recompile the same kernel. Also worth one look: `TILELANG_CLEANUP_TEMP_FILES=1`
should remove only scratch, and `HOME=/tmp` with `WorkingDir=/tmp` means anything
falling back to `$HOME/.cache` is written into the container layer and lost on
`docker rm`. No `VOLUME` is declared (`Config.Volumes` is `null`), so nothing
silently shadows either mount.

## 2. The image's baked NCCL/network env is WRONG for this pair — override every line

These are not omissions to fill in; they are wrong values that will be inherited
silently. **`enP7s7` is this box's Ethernet head link to the Reachy**, not the
200G fabric — an unoverridden run would try to carry TP traffic over the robot
link.

| variable | image ships | must become on gx10-1 (rank 1) | why |
|---|---|---|---|
| `NCCL_SOCKET_IFNAME` | `enP7s7` | `enp1s0f0np0` | `enP7s7` is the robot head link, not the fabric |
| `GLOO_SOCKET_IFNAME` | `enP7s7` | `enp1s0f0np0` | same |
| `TP_SOCKET_IFNAME` | `enP7s7` | `enp1s0f0np0` | same |
| `MN_IF_NAME` | `enP7s7` | `enp1s0f0np0` | same |
| `OMPI_MCA_btl_tcp_if_include` | `enP7s7` | `enp1s0f0np0` | same |
| `VLLM_HOST_IP` | `192.168.192.1` | `192.168.200.1` | author's subnet, not ours |
| `NCCL_IB_ADDR_RANGE` | `192.168.192.0/24` | `192.168.200.0/30` | same |
| `NODE_IP` | `192.168.50.58` | this box's fabric address | stale from the author's rig |
| `NCCL_IB_HCA` | `rocep1s0f0` (one NIC) | `rocep1s0f0,roceP2p1s0f0` | brief C.1 wants both |
| `NCCL_IB_MERGE_NICS` | `0` | `1` | brief C.1 |
| **`NCCL_IB_GID_INDEX`** | **`3`** | **must be actively removed** | task 19 found gx10-1's IPv4 RoCE v2 GID at index **5**, not 3. **Omitting it from our env file is NOT enough — the image sets it, so it must be explicitly cleared.** How to clear it so NCCL treats it as unset (rather than as empty/0) is an open question; test before launch. |
| `NCCL_P2P_DISABLE` | `1` | decide deliberately | inherited silently otherwise |
| `NCCL_IB_MERGE_NICS`/`UCX_NET_DEVICES` | `UCX_NET_DEVICES=rocep1s0f0:1,roceP2p1s0f0:1` | consistent with HCA choice | already names both NICs, unlike `NCCL_IB_HCA` |

## 3. The default `Cmd` is already the TEXT lane — and it disagrees with the brief

The image's baked `Cmd` (full text in `B4-image-cache-env.txt`) serves
`/cache/huggingface/fraserprice/DeepSeek-V4-Flash-DSpark` — the text-only
alternative checkpoint the brief names, **not** the Vision-Exp one. Useful: the
text lane is the image's own default. Differences from the brief to settle:

| flag | image ships | brief / our need |
|---|---|---|
| `--port` | `8888` | brief serves on **`:8000`** |
| `--gpu-memory-utilization` | `0.78` | brief C.2 starts at the guide's **0.85**, no pin |
| `--kv-cache-dtype` | `nvfp4_ds_mla` | **the NVFP4-KV-on-an-FP8-checkpoint mismatch the brief says to carry, not hide.** It is baked into the default command, so it applies unless overridden |
| `--node-rank` | `0` | **`1`** on this box |
| `--master-addr` | `192.168.192.1` | `192.168.200.2` (gx10-2 is the head) |
| `--master-port` | `29525` | as the guide ships / env.dspark |
| model path | `fraserprice/DeepSeek-V4-Flash-DSpark` | `/var/tmp/deepseek-v4-flash-dspark-ablit/` mounted under `/cache` |
| `--served-model-name` | `deepseek-v4-flash-dspark deepseek-v4-flash-spark deepseek-v4-flash` | records the name the client must select (brief Part F) |
| `--max-model-len` | `1048576` | matches Ryan's card |
| `--tensor-parallel-size` | `2`, `--nnodes 2` | correct for the pair |

`MTP_NUM_TOKENS=5` in the image matches Ryan's checkpoint card exactly, and
`--speculative-config '{"method":"dspark","num_speculative_tokens":5}'` agrees
with it. `VLLM_USE_B12X_MOE=1` and the rest of the B12X block the brief calls
essential are **already set in the image**; they do not need re-adding, only
not clobbering.

## 4. What this changes about how we launch

Because the image carries a full environment, the safe form is to pass our
overrides explicitly and **render the command with a stub `docker` first**
(brief C.1), then diff the container's actual `printenv` against this table
before the engine is allowed to load. Task 24's lesson was that a wrong value
inherited quietly costs a whole boot; here there are a dozen of them.

## 5. The `NCCL_IB_GID_INDEX` question — ANSWERED by gx10-2, and it was a real trap

This file originally left one item open: whether clearing `NCCL_IB_GID_INDEX`
with an empty value makes NCCL treat it as unset or as `0`. **gx10-2 settled it
in their Part B (047cd48) and the answer is the bad one.** The stock compose
writes `"${NCCL_IB_GID_INDEX:-}"`, which passes an **empty string**, and NCCL
**parses that as 0** — selecting the `fe80` link-local GID. It does not mean
"unset".

It is worse than a single wrong value, because the two boxes do not agree: the
IPv4 RoCE v2 GID is at index **3 on gx10-2** and index **5 on gx10-1**, so
*any* single value hangs the handshake on one side or the other. The variable
must be overridden to **genuinely absent** on both boxes, which is what
`bench/25/docker-compose.override.yml` now does.

Two consequences for this box specifically:

- The image bakes `NCCL_IB_GID_INDEX=3` into its own env (table in section 2),
  so absence has to be achieved *against* the image's default — omitting it from
  our env file inherits `3`, which is gx10-2's index, not ours.
- **The launching shell must also have no `NCCL_IB_GID_INDEX` set**, or compose
  interpolation puts it straight back. Check `printenv NCCL_IB_GID_INDEX` in the
  shell that runs the launch, not only the rendered file.

Nothing above is now left undetermined.

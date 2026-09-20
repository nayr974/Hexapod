# Task 55: swap the voice engine to the sm12x-exl3 recipe EXL3 K4.25 profile

Brief: `docs/tasks/55-exl3-swap.md`. Raw under `bench/55/<box>/`.

# gx10-2

## A.1 — space on the NVMe

One ext4 partition carries everything on this box: `/`, `/var/lib/docker`,
`/home/ryan` and `/var/tmp` are all `/dev/nvme0n1p2`, 931.2 GiB of a 931.5 GiB
device. **At 21:12Z: 917 G size, 710 G used, 161 G available, 82 % used.**

There is no second filesystem, so the checkpoint, the image and the engine
compete for one pool. 95 GiB of checkpoint takes 82 % to roughly 93 %. That is
enough, and it is not comfortable: the margin afterwards is about 66 GiB, less
whatever the Spark image adds on top.

## A.2 — the Spark release image: NOT PULLED, registry says unauthorized

```
docker pull ghcr.io/tpurtell/spark-exl3-qwen3.8-flash-next@sha256:67f7b104…eb33
Error response from daemon: error from registry: unauthorized
```

**It failed cleanly and no credentials were tried.** The digest matches
`platform-config.sh:9`'s `DEFAULT_RELEASE_IMAGE` exactly, so the name is right.

Which failure it is, established rather than assumed — the distinction decides
what Ryan has to do:

| probe | result |
|---|---|
| `ghcr.io/token?…scope=repository:tpurtell/spark-exl3-qwen3.8-flash-next:pull` | **200**, an anonymous token is issued |
| `GET /v2/…/manifests/sha256:67f7b104…` with that token | **401** |

An anonymous token is granted and then **refused on the manifest**, which is
GHCR's shape for a **private package** — not a wrong name, not a typo, not a
network fault. A 404 would have meant the opposite. **So this is Ryan's item:
either the package is made public, or a GHCR PAT with `read:packages` is
provided.**

One thing that supports the recipe's lineage claim from our side: its base,
`vllm/vllm-openai@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`,
**is already on this box** — 30.6 GB, tagged `qwen38-flash-next`, pulled three
weeks ago. So the release image's layers would largely be shared and the
incremental cost is much smaller than its total size.

## A.2b — can we build it ourselves if the package stays private? YES

Every input the Dockerfile needs is public **except the release image itself**,
which a local build replaces. Probed anonymously, no credentials:

| input | where | result |
|---|---|---|
| `spark-exl3-qwen3.8-flash-next` (the release image) | GHCR | **no anonymous access** |
| `glm-5.3-flash-exl3-4bpw-2x-rtx` (EXL3 source stage, `Dockerfile:2,4`) | GHCR | **PUBLIC** — token 200, manifest 200 |
| `tpurtell/sparkinfer-glmrt` (B12x kernel) | GitHub | **PUBLIC**, and commit `c76a40ee` resolves 200 |
| `vllm/vllm-openai@sha256:fc120ece…` (base, `Dockerfile:3,5`) | Docker Hub | **already on this box**, 30.6 GB |
| the 19 files in `patches/` | the recipe repo | in-tree, nothing fetched |

**The Dockerfile has exactly two `FROM`s and one network fetch**, and the fetch
is `Dockerfile:10-19`: a `urllib.request.urlretrieve` of
`github.com/tpurtell/sparkinfer-glmrt/archive/c76a40ee….tar.gz`, confirmed
**HTTP 200, 4,418,205 bytes, 959 entries**. The install is
`pip install --no-deps -e /opt/b12x` (`:20`), so **no PyPI resolution** either.

**The cost of the amd64 stage, which is worth knowing before starting.**
`Dockerfile:4` is `FROM --platform=linux/amd64`, and its index carries
**linux/amd64 only** — no arm64. Its amd64 manifest is **81 layers, 8.10 GiB
compressed**, and exactly **one file** is taken out of it (`Dockerfile:21`,
`exl3.py`, pure Python). `COPY --from` does not execute the stage, so no
emulation is needed on GB10 — but 8.1 GiB must be pulled to extract one `.py`.

**So the release image is not the only route.** If the package stays private, a
local `build.sh` on the Spark is possible with public inputs, at a cost of about
8.1 GiB of amd64 pull plus build time, and it is the same recipe by
construction. That does not make it *preferable* — a locally built image is not
byte-identical to the one the author measured, and the README's Spark figures
were taken on theirs.

### A note on the release-image probe, because the codes moved

The first probe returned **token 200, manifest 401**; a second probe minutes
later returned **token 401, manifest 403**. Both mean no anonymous access and
neither is a 404, so the package exists and is not public — but the exact status
is not stable across attempts, most likely anonymous rate limiting after
repeated unauthenticated requests. Recorded as it happened rather than reported
as the tidier of the two readings.

## A.3 — the EXL3 checkpoint, detached

`wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1` at revision
`73a050c27b8c488c65acd6d1c74e45ff02be5fab`, confirmed **public and ungated**
before starting (HF API 200, `gated: False`, `private: False`, and the returned
`sha` equals the requested revision). 37 files.

Run **as a detached container, never as a harness background task**, which
CLAUDE.md:189-190 requires because a bulk download that dies with its harness
costs a retry:

```
docker run -d --name t55-exl3-download \
  -v /var/tmp/t55-exl3:/out \
  --entrypoint hf vllm/vllm-openai:qwen38-flash-next \
  download wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1 \
    --revision 73a050c27b8c488c65acd6d1c74e45ff02be5fab \
    --local-dir /out --max-workers 8
```

Started **21:13:18Z**. First bytes inside 25 s; byte counts below are read from
the **file system** (`du -sb`), not from the tool's own progress bar.

**`--local-dir`, not the cache layout, and that is a deliberate difference from
the recipe's own `download.sh`.** `download.sh` calls `snapshot_download` into
`HF_HOME`, producing `models--…/snapshots/<rev>/` full of **symlinks into
`blobs/`**, and `start.sh:21-25` requires exactly that path. A symlink farm is
the wrong thing to serve over a link. `--local-dir` gives real files, one
directory, which is what A.5 has to ship. **gx10-1 must place them into
`$HF_CACHE/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab/`
or `start.sh` will refuse with "Missing checkpoint".**

## A.4 — the Spark argv the recipe assembles, quoted

From `start.sh` and `platform-config.sh` at recipe HEAD `847f45b`, on
`uname -m` = `aarch64`, `QUANT` unset (so `exl3`).

**Platform defaults** (`platform-config.sh:4-12`):

```
DEFAULT_EXL3_MTP_TOKENS=2
DEFAULT_B12X_VOCAB=1
PLATFORM_KIND=spark
DEFAULT_GPU_MEMORY_UTILIZATION=0.7
DEFAULT_CUTE_DSL_ARCH=sm_121a
```

**The assembled command** (`start.sh:34-60`), with Spark's defaults resolved:

```
docker run -d --name qwen38-exl3 \
  --gpus device=0 --ipc=host --network=host \
  -e OMP_NUM_THREADS=8 \
  -e CUDA_CACHE_PATH=/root/.cache/cuda -e TRITON_CACHE_DIR=/root/.cache/triton \
  -e QWEN38_B12X_VOCAB=1 -e QWEN38_B12X_NVFP4=0 \
  -e VLLM_PLE_MMAP=1 \
  -e VLLM_PLE_MMAP_WORKERS=32 -e VLLM_PLE_MMAP_CHUNK=2048 \
  -e VLLM_PLE_MMAP_PREWARM=0 -e VLLM_PLE_MMAP_READAHEAD=2048 \
  -e VLLM_PLE_MMAP_PINNED=0 -e VLLM_PLE_MMAP_SERIAL=128 \
  -e VLLM_PLE_CPU_OFFLOAD=0 -e VLLM_PLE_OFFLOAD_READY_TIMEOUT=1800 \
  -v "$RUNTIME_CACHE:/root/.cache" \
  -v "$HF_CACHE:/root/.cache/huggingface:ro" \
  <image> /root/.cache/huggingface/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab \
  --served-model-name qwen38-exl3 --port 8001 \
  --tensor-parallel-size 1 --distributed-executor-backend mp \
  --max-model-len 262144 \
  --max-num-seqs 16 \
  --max-num-batched-tokens 2048 \
  --gpu-memory-utilization 0.7 \
  --kv-cache-dtype fp8 \
  --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3 \
  --speculative-config '{"method":"mtp","num_speculative_tokens":2}'
```

`VLLM_PLE_CPU_OFFLOAD` is `$((1 - PLE_MMAP))` (`start.sh:48`), so with
`PLE_MMAP=1` it is **0**. `MTP_TOKENS` resolves to **2** for `exl3` on Spark
(`start.sh:26`), giving the `--speculative-config` above.

### THREE THINGS THE SWAP MUST CHANGE OR CHECK, AND ONE IS A BIND

**1. THERE IS NO `--host` IN THIS ARGV, AND THE CONTAINER IS `--network=host`.**
vLLM's default bind is `0.0.0.0`, and with host networking that is *every*
interface on the box, with no API key anywhere in the recipe. Our engines bind
loopback or the overlay deliberately. **`--host 127.0.0.1` has to be appended**
— `start.sh:60` ends with `"$@"`, so trailing arguments pass through, and that
is the supported way to add it.

**2. `--port` defaults to 8001** via `PORT`. Whatever we choose must not collide
with anything already listening, and `--network=host` means a collision is with
the *host's* ports, not a container's.

**3. `--gpu-memory-utilization` cannot be passed as an argument on Spark.**
`start.sh:8-16` exits 2 if it appears in `"$@"`, and validates
`GPU_MEMORY_UTILIZATION` is `> 0 and <= 0.7`. It is set by environment only.


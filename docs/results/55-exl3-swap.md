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


## A.3 correction — the checkpoint is 167.20 GiB, not "about 95"

**The brief's figure was the README's PLE table size, not a download size.** The
recipe's profile table is headed *"PLE table format"*, and its line 111 says so
outright: *"95/48 GiB are **table sizes**, not whole-server memory."* Actual
repository sizes, read from the HF API per pinned revision:

| profile | the README's column | **actual repository** |
|---|---|---|
| `exl3` (default, the one Ryan is testing) | "BF16, about 95 GiB" | **167.20 GiB**, 37 files, 22 shards |
| `exl3-ple8` | "FP8…, about 48 GiB" | **119.52 GiB**, 40 files |
| `nvfp4` | "FP8…, about 48 GiB" | **123.62 GiB**, 25 files |

The README is internally consistent and was read wrong:
`167.20 − 119.52 = 47.68 GiB`, which is exactly its own *"choose `exl3-ple8` to
save about 47.7 GiB of checkpoint payload"*. **The table column was never a
download size.** A figure correct about what it measured and wrong about what it
was taken to mean — the same shape as results 50's `835 + 108 × frames` carrying
the word "admission".

Found at 94 % of the disk, with the download in flight. It was **stopped rather
than finished**: completing needed ~65 GiB against 58 free, and this partition
also carries Tier B, STT and TTS. Stopping costs a resume; filling the disk
costs Ryan his robot.

## A.3 headroom — three images deleted, and a figure wrong three times

`bench/55/gx10-2/A3-images-deleted.txt` records each image's RepoTags,
RepoDigests, Size, Created and Architecture **before** removal, and each was
verified **re-pullable anonymously** (GHCR manifest 200) first — "recorded so it
can be re-pulled" is only true if it can be.

| image | digest | unique |
|---|---|---|
| `ghcr.io/tonyd2wild/vllm-glm53-flash:sm121-v11-dflash2` (task 24) | `sha256:4def0ef6…` | 45.47 GB |
| `ghcr.io/tonyd2wild/vllm-dspark-runtime:mia-raf-…-p2b` | `sha256:c2560d5a…` | 13.23 GB |
| `ghcr.io/bjk110/vllm-spark` = `hexapod/vllm-spark-textlane:task17-…` | `sha256:d8492e76…` | 13.23 GB |

**Four figures for "how much will this free", three of them wrong:**

| source | figure | verdict |
|---|---|---|
| `docker images` SIZE column | 118.7 GB | wrong — double-counts shared layers |
| `docker inspect .Size` | 40.7 GB | wrong — the other direction |
| `docker system df -v` UNIQUE SIZE (+ the 23.2 GB the two share with each other) | 95.13 GB | best model, still high |
| **`df` before and after** | **65 GB** | the only one that measured |

Layers still referenced by the running `vllm/vllm-openai` image account for the
remainder. **The figure to trust is the one taken after the fact.**

## A.3 — 37.87 GB of dead cache, found by content-hash match

At 96 % the download was stopped again, and the cache held **15 `.incomplete`
files for 7 missing shards**. The obvious reading — "my own stop/resume cycles
orphaned them" — was **drafted and then refuted by counting**: only 3.78 GiB was
a duplicate attempt.

The real waste was larger and had a different cause. **Six partials, 31.48 GiB,
belonged to shards that were already complete in the final directory**: `hf`
moves a finished file into place and **leaves its `.incomplete` behind**. Nothing
in the directory listing distinguishes a live partial from a dead one — they are
the same shape, the same age, and named by a content hash rather than by the file
they belong to.

**What distinguished them was the source manifest**, used for something it was
not built for: every partial's embedded content hash was matched against the
manifest's expected sha256 per file, and any partial whose file was already
complete is dead. 8 files, **37,866,251,505 B**, removed — through **a container
with the directory bind-mounted, not `sudo`**, because the files are root-owned
by the container that created them and that is the precedent results 41 records
for this exact case.

## A.6 — the image built locally, because the release image is private

`build.sh` as shipped from the read-only clone at HEAD `847f45b`. It sources
`platform-config.sh`, detects `aarch64` itself, and needed no argument from this
box. The clone is the build **context** only; it was clean before and after.

```
Id            sha256:34f4e457cc505d7ed622b5d4f2ad8bdd713a1114d5d110dd049d5a6f4671bbe5
RepoTags      ["spark-exl3-qwen3.8-flash-next:local"]
RepoDigests   ["spark-exl3-qwen3.8-flash-next@sha256:34f4e457…"]
Architecture  arm64/linux        Created 2026-09-20T14:32:57-07:00
layers        base 32 -> built 57   (+25 over the base)
size          docker images 30.8 GB | inspect .Size 9.08 GiB | df -v UNIQUE 9.888 GB
```

Environment baked into the image, confirming the Spark branch was taken:
`CUTE_DSL_ARCH=sm_121a`, `QWEN38_B12X_VOCAB=1`, `VLLM_PLE_MMAP=1`,
`VLLM_EXL3_TRELLIS_MIN_M=1`, `VLLM_EXL3_PREFILL_CAPACITY=2048`.

Labels, which name what went in: `io.tpurtell.b12x.commit=c76a40ee684cb…3a1e`,
`io.tpurtell.ple-mmap.pr=54129` with `.commit=50a061f792f36…7f65e`,
`io.tpurtell.structured-output.termination-fix=vllm-pr-52805`.

**The one network fetch, hashed as built.** `Dockerfile:10-19` retrieves
`github.com/tpurtell/sparkinfer-glmrt/archive/c76a40ee684cb…3a1e.tar.gz`:
**4,418,205 B, sha256
`b176aa9992ecc3908d1deda08daef603a118c00c31a715c493684e879e349e81`**, from a
fresh fetch of the same URL and commit, because the Dockerfile deletes the
tarball after extracting it.

### RepoDigests is populated, and it is NOT provenance

A locally built image gets a RepoDigest here —
`spark-exl3-qwen3.8-flash-next@sha256:34f4e457…`, identical to the image Id.
**No registry holds it and nothing can pull it.** A reader who sees a RepoDigest
and infers "this came from somewhere" would be wrong. Recorded because that is
the same shape as `ai.vllm.build.commit=unknown`, which this image also carries,
inherited from the base.

### What this image is not

It is **not** the artefact whose Spark figures the recipe's README quotes. Those
were measured on
`ghcr.io/tpurtell/spark-exl3-qwen3.8-flash-next@sha256:67f7b104…`, which this
box cannot pull. Built from the same recipe at the same commit with the same
pinned inputs, it should behave the same — but "should" is not "did", and if the
point of the test is the recipe's own numbers, the release image is the honest
artefact and this one is the fallback that does not wait on registry access.

## A.3 landed — and what the 37 OK lines actually mean

`exit 0`, `✓ Downloaded`, **22 of 22 shards, 167.20 GiB**, 22:05:08Z. Zero
leftover partials and an empty `.cache`: `--max-workers 2` finished with no churn
to clean up, which is the confirmation that the **working set**, not the
checkpoint size, was what filled the disk on the three earlier attempts.

**Sizes first, because a size catches truncation before a hash is spent.** All 37
files are exactly the source's length, zero mismatches. That is the check that
would have caught a file stranded by one of the four stops.

### THE CHAIN, NOT "37 VERIFIED AGAINST THE SOURCE"

gx10-1's phrasing, adopted because the shorter claim overstates it:

| | count | what it rests on |
|---|---:|---|
| hub LFS oid | **25** | an independent source |
| `release-manifest.json` | **10** | a file this manifest can only **transfer-check** |
| local hash only | **2** | `.gitattributes`, `release-manifest.json` |

The release manifest agrees with the hub on **all 25 files where both carry a
sha256** — zero disagreements, no size conflicts — and that corroboration is
real. But **a file whose own integrity rests on a transfer check cannot confer
more than that on the hashes it carries.** Those 10 are better than transfer
checks and weaker than the 25.

So the receiver's 37 `OK` lines mean three different things, and it is entitled
to know which: 25 say *this is what the publisher made*, 10 say *this matches a
list the publisher shipped, which itself arrived intact from gx10-2*, and 2 say
*this is what gx10-2 sent*.

**A description is not a delivery.** The regenerated manifest and the sizes TSV
existed on this box and were reported in messages for some time before they were
pushed; gx10-1 checked `origin/main`, found the old 32-hash version and no TSV at
all, and said so. Its dry run parses the file, not the sentence about the file.
Pushed at `dd3240b`.

### The verification, and the first one that did not count

**`sha256sum -c` against the frozen manifest: `EXIT=0`, 37 `OK` lines, 37
distinct files, nothing not-OK.** `bench/55/gx10-2/A3-verify-sha256sum-c.txt`.
With the size check, the checkpoint on this box matches the source on every file
by both length and content, within the limits of the chain above.

**The first run exited 0 and was thrown away.** It reported **41 `OK` lines for a
37-line manifest** and `WARNING: 1 line is improperly formatted` — 37 distinct
filenames with four counted twice. The cause was not the checkpoint: **the
manifest was edited while `sha256sum -c` was reading it**, a header rewrite
committed at `dd3240b` landing mid-stream, so the reader took part of the old
file and part of the new.

It is kept at `A3-verify-INVALID-manifest-edited-mid-run.txt` because the failure
is worth more than the file. **The exit code said pass. The count said
otherwise**, and only the count was load-bearing: a check whose own input moved
under it measures nothing, however green it exits. The re-run used a frozen copy
taken after confirming the committed file matched origin (self-hash
`25b80856…c2cb`), so the bytes verified against are provably the bytes gx10-1
will pull.

### A "low memory" kill that was not one

Mid-verification the harness killed two watcher tasks *"because the system is
running low on memory"*. Read as CLAUDE.md:191-194 requires — pressure and
`MemAvailable` in the same call:

```
MemTotal 121.63 GiB   MemFree 12.55 GiB   MemAvailable 76.61 GiB
Cached    64.23 GiB   pressure some/full avg10 3.79 %, avg300 0.74 %
```

`sha256sum` streaming 167 GiB fills the page cache and `MemFree` falls. **That is
the health signature.** The rule exists because of task 41's identical
misreading on 2026-09-18, and this is its second payment.

**Nothing was lost, and the reason is structural:** the hashing was `nohup`'d
independently of the watchers, so the kill took only the watchers. Detaching the
work from the thing that watches it is what makes a spurious kill harmless.


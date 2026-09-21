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


# gx10-1

## Part B — the engine that serves, and the four boots before it

The live engine is container `qwen38-flash` on image
`spark-exl3-qwen3.8-flash-next:local` (gx10-2's A.6 build), published
loopback-only with `-p 127.0.0.1:18300:8000` under bridge networking rather
than the recipe's `--network=host`. Its argv, as docker reports it:

```
<checkpoint>/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab
--served-model-name qwen3.8-flash-next --host 0.0.0.0 --port 8000
--tensor-parallel-size 1 --distributed-executor-backend mp
--max-model-len 131072 --max-num-seqs 16 --max-num-batched-tokens 8192
--gpu-memory-utilization 0.8 --kv-cache-dtype fp8
--enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3
--speculative-config {"method":"mtp","num_speculative_tokens":2}
--enable-log-requests
```

`--host 0.0.0.0` is the container's interface, not the box's: the publish flag
is what binds, and it names `127.0.0.1`. The checkpoint is gx10-2's delivery at
its pinned revision,
`/var/tmp/hf-qwen28/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab`.

**This engine's attention block is 3,184 tokens. The NVFP4 engine it replaced
used 800.** Every number below that involves a cache boundary is downstream of
that one fact.

### The KV ladder — five boots, one variable each

Every figure in this table is the engine's own `gpu_worker.py:923`
decomposition, read from its start log, not computed from the flags.

| ctx | batched | util | KV GiB | tokens | concurrency | outcome |
|---:|---:|---:|---:|---:|---:|---|
| 262144 | 2048 | 0.7 | 2.99 | — | — | failed to start |
| 131072 | 2048 | 0.7 | 3.11 | 164,395 | 1.25x | up |
| 131072 | 8192 | 0.7 | 2.14 | — | — | failed to start |
| 65536 | 8192 | 0.7 | 1.61 | 65,536 | 1.00x | up |
| **131072** | **8192** | **0.8** | **15.58** | **824,198** | **6.29x** | **up (boot 5, live)** |

For comparison, the NVFP4 engine this replaced: **8.28 GiB of KV, 331,847
tokens, 2.53x maximum concurrency.**

**One tenth of a point of utilisation bought a 9.7x KV pool** — 1.61 GiB to
15.58 GiB — because the weights sit just under the 0.7 line and everything
above it goes to KV. The pool is not a fraction of the budget; it is the
remainder after the weights, so a small move in the budget is a large move in
the remainder.

**Raising the prefill budget COSTS KV.** Boot 3 is boot 2 with
`--max-num-batched-tokens` 2048 → 8192 and nothing else, and the KV fell 3.11
→ 2.14 GiB: the larger batch took **0.97 GiB** of activation memory against a
**0.64 GiB** margin, and the engine exited rather than start. Budget and KV
compete for one pool; there is no setting of the budget flag alone that fixes
a block/budget mismatch at 0.7.

**At 0.7 whether the engine started was not determined by its flags.**
`gpu_worker.py:923` read **80.84 GiB** consumed for the weights on one boot and
**82.23 GiB** on another, identical weights either time — a **1.39 GiB**
boot-to-boot swing against margins measured in hundreds of MiB. At 0.8 the
margin swallows the swing.

The recipe's own `start.sh` caps `GPU_MEMORY_UTILIZATION` at 0.7 and validates
it (A.4's third finding), and we honoured that cap through four boots. **The
cap, not the hardware, was the constraint** — and the engine itself says so on
every start, offering `--kv-cache-memory=26.64 GiB to fully utilize gpu
memory`.

## Part C — the read for Ryan: "very very slow responses, I wonder why?"

Read 2026-09-21 03:00–03:20Z, on boot 5.

### C.1 — the pin nothing checked

The brain's `/health` reported its prefix block as

```
prefix_block = {"tokens": 800, "source": "env", "detail": "BRAIN_PREFIX_BLOCK"}
```

while the engine it was talking to uses 3,184. `resolve_block_size`
(`brain/src/brain/context/align.py`) asks in four places, in order:
`BRAIN_PREFIX_BLOCK`; Tier A's `/metrics` `vllm:cache_config_info` `block_size`
label; the unit log's `"Setting attention block size to N tokens"`; then
`DEFAULT_BLOCK_TOKENS = 1568` with a WARNING. **Clause 1 wins, and `brain.env`
pinned 800 — an operator override set for an engine that no longer serves — so
the brain never asked this engine what its block was.** Clauses 2 and 3, which
would have read 3,184 off the live process, were never reached.

### C.2 — the change, at the three-clause quiet gate

At **2026-09-21T03:10:17.712Z**, two values in `brain.env`:

| key | was | now |
|---|---:|---:|
| `BRAIN_PREFIX_BLOCK` | 800 | 3184 |
| `BRAIN_HISTORY_MAX_BLOCKS` | 16 | 4 |

The second follows the first and is not an independent choice: 16 × 800 =
**12,800** tokens of history, 4 × 3,184 = **12,736** — the same region, carried
in four coarser blocks instead of sixteen fine ones.

The gate and the tree were read in the same call as the restart: **quiet 328 s
since the last gateway turn; 0 runs whose last row is non-terminal in 900 s;
control 139 `runs` rows in 24 h, non-zero; 0 `TierUnavailable` ERRORs in 900 s;
tree clean at 7d5499b2.** The second and fourth clauses are the ones the
00:2xZ outage added — a zero that means quiet and a zero that means the engine
is dead read identically without them.

### C.3 — the change took, and the seal now lands ON a boundary

```
brain.app: prefix block: 3184 tokens (source env: BRAIN_PREFIX_BLOCK)
brain.app: context: prefix aligned 12855 -> 19104 tokens (+6249 padding, 6 block(s) of 3184, block size from env, 8 tool(s) counted)
context: 5 bootstrap files, prefix 12855 -> 19104; bootstrap sealed at 15920, the prelude owns the 3184 token(s) above it
```

**19,104 = 6 × 3,184 exactly**, with the bootstrap sealed at 15,920 = 5 × 3,184
and the prelude owning the sixth block. The previous layout was 14,400, which
is **4.52 blocks of 3,184** — overhanging a block boundary by **1,664 tokens**,
every one of which had to be recomputed on every call because a partial block
is not cacheable.

### C.4 — THE PADDING WENT UP, NOT DOWN

Aligning to the larger block raised the sealed prefix from **14,400 to 19,104**
tokens. That is **4,704 more cacheable-but-real tokens**, paid once and then
cached — the alignment is bought, not free.

And the history region is padded to whole blocks by the same machinery
(`brain/src/brain/context/history.py:1268-1281`, `region_text`, with the
`minimum=` argument resolved at `brain/src/brain/context/align.py:481-491`), so
raising the block multiplied the padded history region by the same factor.
**The observed prompt now grows a whole block at a time**: C.5's last three
rows go 22,141 → 25,489 → 28,673, deltas of +3,348 and then exactly +3,184.

### C.4a — the prompt decomposes exactly, and that is the instrument

A voice-warm prompt on this brain is exactly

```
prompt_tokens = aligned_prefix + history_blocks x block + sealed_tail
```

with `sealed_tail = 17` (thinking off;
`brain/src/brain/context/assembly.py:120-130`, `SEALED_TAIL_TOKENS`). **It
closes to the token on three independent rows spanning both configurations:**

| row | aligned prefix | block | history blocks | + tail | = observed prompt |
|---|---:|---:|---:|---:|---:|
| post-restart 03:15:52.216Z | 19,104 | 3,184 | 3 | 17 | **28,673** |
| pre-restart steady band (n=57) | 14,400 | 800 | 9 | 17 | **21,617** |
| pre-restart, history at its ceiling | 14,400 | 800 | 16 | 17 | **27,217** |

**The third row is not a fit.** 27,217 is a prompt actually observed on a
pre-restart warm (ttft 5,578.9 ms, C.9), and 16 is `BRAIN_HISTORY_MAX_BLOCKS`
as it was then set — so the arithmetic predicts an observed value it was not
built from. That is what makes it an instrument rather than a description.

**The history region is padded to whole engine blocks**
(`brain/src/brain/context/history.py:1268-1281`, `region_text`, with the
`minimum=` argument at `brain/src/brain/context/align.py:481-491`), **so the
block size multiplies the prompt, not just the alignment.** `/health` at
03:20Z:

```
history {"layout":"per_turn","max_blocks":4,"turns":37,"tokens":924,"blocks":3,"filler_words":3036}
```

**924 tokens of real transcript occupying three 3,184-token blocks.**

#### The ceiling comparison, which is the number to carry forward

| configuration | at its ceiling | prompt |
|---|---|---:|
| old (block 800, 16 blocks) | 14,400 + 16 × 800 + 17 | **27,217** |
| new (block 3,184, 4 blocks) | 19,104 + 4 × 3,184 + 17 | **31,857** |

**The same conversation costs 4,640 more prompt tokens under the aligned
configuration**, and at C.7's ~1,060 tok/s that is **about 4.4 s of prefill**
whenever those blocks are cold. **The alignment saved a 1,664-token overhang at
the seal; the padding cost 4,640. On this arithmetic the trade is negative**,
and a revert to `BRAIN_PREFIX_BLOCK=800` is a live candidate for tomorrow's
first arm if a steady-state row does not come in under the 3,657.1 ms band of
C.5.

#### The open question inside this subsection, not resolved here

`BRAIN_HISTORY_MAX_BLOCKS` is documented at
`brain/src/brain/context/history.py:447-460` as a count of **turns** under
`per_turn` and of **blocks** under `spend_down`, and the live layout is
`per_turn` — yet `/health` above shows **37 turns in 3 blocks against a ceiling
of 4**. **The docstring and the instrument do not obviously agree, and which
one governs the rescale from 16 to 4 is NOT established from this read.** It is
written here as a question rather than answered, because the rescale in C.2 was
made on the token reading (`max_blocks × block` as a region size, 16 × 800 =
12,800 against 4 × 3,184 = 12,736) and that reading is the one the numbers in
this subsection close on.

Recorded beside it: **the same docstring already carries this exact class of
drift** — *"A STALE COPY OF IT LET THIS DRIFT FOR TWO WEEKS"* (task 46). The
constant is sized by the region in tokens, which is why 16 × 800 was rescaled
to 4 × 3,184 rather than left alone.

### C.5 — the five warm rows after the restart, against the pre-restart band

Pre-restart, with the BRAIN's block pinned at 800 against a seal of 14,400,
the warm's prompt was constant at **21,617** for the whole window and its TTFT
was a fixed, deterministic recompute: **n=57, min 3,586.4 ms, mean 3,657.1 ms,
max 4,342.3 ms.** That band is what the change had to beat.

> **CORRECTION, 2026-09-21 04:2xZ.** That band is **boot 5's**, not the old
> NVFP4 engine's, and anywhere this file's tables label it "old engine" or
> "block 800" without qualification they are wrong. The 800 was the *brain's*
> `BRAIN_PREFIX_BLOCK` pin; **the engine underneath it was already EXL3 with a
> 3,184-token attention block**, because boot 5's container started
> 2026-09-21T00:18:21Z and this window runs 01:00–02:58Z. The old NVFP4
> engine had stopped serving hours earlier. So the comparison this section
> draws is **boot 5 (engine block 3,184, brain pin 800) against boot 7
> (engine block 1,600, brain pin 1,600)**, on different prompts and different
> loads — weak, as C.10 and D.5 both say. The band Ryan's turns should be
> measured against is the **old engine's** warm probe, which planning's C.2
> read of 23:5xZ puts at **514 to 605 ms on 20 of 28 calls** — a figure taken
> from their read, not re-measured here.

After the restart, every warm row that exists. `q_delta` and `h_delta` are the
engine's `prefix_cache_queries` / `_hits` deltas over the row's bracket;
`uncached` is `q_delta − h_delta`; `clean` is `uncached_clean`:

| ts | ttft_ms | total_ms | prompt | prompt−19104 | q_delta | h_delta | uncached | clean |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 03:10:57.223Z | 31130.9 | 35293.2 | 22305 | 3201 | 49038 | 22288 | 26750 | false |
| 03:10:57.234Z | 31155.1 | 35088.4 | 22141 | 3037 | 49038 | 22288 | 26750 | false |
| 03:13:13.410Z | 9013.2 | 11333.2 | 22141 | 3037 | 24437 | 12736 | 11701 | false |
| 03:14:41.848Z | 11069.3 | 11486.9 | 25489 | 6385 | 28303 | 15920 | 12383 | false |
| 03:15:52.216Z | 4992.7 | 14415.0 | 28673 | 9569 | 35925 | 22288 | 13637 | false |

The first two rows are **one pair of concurrent cold warms repopulating the new
layout** — identical stamps to 11 ms, identical counter deltas, and not a
result. **None of the five is a steady-state row**: the prompt grew by a fresh
history block each time, so every row paid a full uncached block, which is
exactly the regime in which the coarser block is most expensive.

### C.6 — what the cache counters are, and what they are not

`prefix_cache_queries` / `prefix_cache_hits` on a warm row are a **delta of the
engine's process-wide `vllm:prefix_cache_queries_total` / `_hits_total`**,
taken around a bracket that **opens before the warm's prompt is even built**
(`brain/src/brain/app.py:2165` for non-periodic warms,
`brain/src/brain/context/warm_loop.py:363` for periodic ones) and **closes when
the ledger row is written** (`brain/src/brain/gateway/gateway.py:824` / `:845`
→ `warm_loop.py:205`). The subtraction is `warm_loop.py:149-150`; `uncached` is
queries-minus-hits at `warm_loop.py:158`, purely derived; `uncached_clean` is
false exactly when the queries delta does not equal the row's own
`prompt_tokens` (`warm_loop.py:162-164`).

**Nothing serialises Tier A calls** — no Semaphore, no Lock, no
`max_concurrency` anywhere in `gateway.py` — so any other Tier A consumer (a
turn, the appraiser, `history_summary`, an enrolment wake, a second warm) can
land inside the bracket and be counted into it. **Every one of the five rows
reads `uncached_clean: false`, so not one of these query/hit figures is that
request's alone.**

The 03:13:13 row makes the contamination legible rather than merely possible:
**24,437 − 22,141 = 2,296**, which is exactly one SEV describe's prompt (C.8).

### C.7 — the arithmetic that does hold, and the ceiling it predicts

Taking `uncached` as `prompt − h_delta` — the hits are the row's own cached
prefix, whatever else landed in the bracket — and dividing by the row's TTFT:

| row | prompt − h_delta | ttft_ms | tok/s |
|---|---:|---:|---:|
| 03:13:13.410Z | 9,405 | 9013.2 | 1,043 |
| 03:14:41.848Z | 9,569 | 11069.3 | 864 |
| 03:15:52.216Z | 6,385 | 4992.7 | 1,279 |

Consistent within the contamination, and consistent with the engine's own `Avg
prompt throughput`, which peaks at **1,237.7 tok/s** in its 10-second windows.
**TTFT on this engine is, to first order, uncached tokens divided by about
1,060 tok/s.**

A true steady state — the prompt stops growing, and the recompute is only the
partial block past the last boundary — therefore predicts a ceiling of
**3,183 / 1,060 = about 3.0 s**: at best level with the old engine's 3,657 ms
band, not below it. **That prediction is UNTESTED.** The voice session closed
at 03:15 and the periodic warm is held on `"no voice session"`, so no
steady-state row exists yet.

### C.8 — THE ENGINE IS NEVER IDLE, AND IT IS NOT THE BRAIN

Sampling `/metrics` every 2 s for seven minutes: **`prefix_cache_queries_total`
rises by EXACTLY 2,296 every 6 to 8 seconds while `prefix_cache_hits_total`
does not move at all.** In the same three minutes the brain's own log records
**zero** POSTs to 18300 and perception's log records **zero**, so the caller is
neither of the two processes that account for the brain's traffic. `ss -tnp`
sampled twice a second for thirty seconds names it: **`perception-tick`, one
process, holding short-lived connections to 127.0.0.1:18300.**

**303 requests reached the engine in the last hour against 267 successes since
a boot three hours ago, so most of them are aborted.** `mm_cache_hits_total` is
**0.0 against 184 queries**.

**A 2,296-token multimodal describe with zero prefix-cache reuse every seven
seconds is about 290 tokens per second of permanent background prefill on an
engine that prefills at about 1,060** — roughly a quarter of its prefill
capacity spent on work that never hits any cache — **and results 53's mechanism
says a priority-0 voice turn waits for whatever prefill is in flight.** 2,296
is exactly the 8-frame clip prefill results 53 measured.

### C.9 — the before, on the same axis, and the population that is unmeasured

Ryan's turns before the restart, tails computed against the OLD seal of 14,400:

| ts | priority | ttft_ms | total_ms | prompt | prompt−14400 |
|---|---:|---:|---:|---:|---:|
| 02:58:41.247Z | 30 | 16060 | 23111 | 22175 | 7775 |
| 02:59:11.477Z | 100 | 5094 | 12986 | 22882 | 8482 |
| 03:00:32.720Z | 100 | 42381 | 54158 | 23554 | 9154 |
| 03:00:51.670Z | 100 | 5652 | 18947 | 24438 | 10038 |
| 03:01:29.428Z | 100 | 13279 | 19460 | 26014 | 11614 |
| 03:04:29.500Z | 100 | 9050 | 15416 | 26739 | 12339 |

And the warm climbing off its own band in the same window as his history grew
the prompt: **10,460.3 ms at 16,017** and **11,122.2 ms at 16,017** after the
fold, **5,578.9 ms at 27,217**, **13,860.2 ms at 26,417**. Four warms in that
window carry `AmbientAborted`.

**After the restart Ryan has not spoken.** The only two runs are priority 30:
8,406 ms at prompt 22,784 (tail 3,680) and 8,820 ms at 26,137 (tail 7,033).
**His turns are the population the fix was for and they are unmeasured.**

### C.10 — the honest verdict

The alignment defect was real and it is fixed: **19,104 is a block boundary and
14,400 was not**, and a prefix that overhangs a boundary by 1,664 tokens
recomputes those tokens on every single call for as long as it stands.

**But the fix has not been shown to make anything faster, and on the rows that
exist the warm is worse, not better** — 4,992.7 to 11,069.3 ms against a
3,657.1 ms mean — at prompts inflated by the very padding that bought the
alignment. **The registered expectation, "the warm's TTFT falls well under
3.6 s", is NOT met by these rows, and it is NOT yet falsified either, because
no steady-state row exists to test it against.**

The block's granularity is the cost that replaced the misalignment. With an
800-token block a fresh history block cost 800 tokens of recompute; with 3,184
it costs 3,184, and the same coarseness bounds the tail on Ryan's turns at
C.7's ceiling. **`--kv-cache-dtype auto` is the arm on that floor** — it halves
the block and doubles the KV bytes, which the 15.58 GiB pool makes affordable
where the 1.61 GiB pool would not have — and it is tomorrow's, after the
instrument boot.

## Part F, A.4 for `nvfp4` — the argv, the diff, and a gap in the recipe's own qualification

`QUANT=nvfp4` on `aarch64`, from `start.sh` and `model-profiles.sh` at recipe
HEAD `847f45b`.

### What the profile changes

```
MODEL_REPO       nvidia/Qwen3.8-Flash-Next-NVFP4        (model-profiles.sh:12)
MODEL_REVISION   2061e0b0c5d92bdf7c8fbd4241bbc2af239d7e2d  (:13)
MODEL_CACHE_NAME models--nvidia--Qwen3.8-Flash-Next-NVFP4  (:17)
```

### The diff against the `exl3` argv, line by line

| | `exl3` | `nvfp4` |
|---|---|---|
| model path | `models--wrldsuksgo2mars--…EXL3-K4.25-v1/snapshots/73a050c2…` | `models--nvidia--Qwen3.8-Flash-Next-NVFP4/snapshots/2061e0b0…` |
| `--served-model-name` | `qwen38-exl3` | **`qwen38-nvfp4`** |
| container name | `qwen38-exl3` | **`qwen38-nvfp4`** |
| `MTP_TOKENS` | `$DEFAULT_EXL3_MTP_TOKENS` → **2** on Spark | hard-coded **2** (`start.sh:26`) |
| everything else | — | **identical** |

**There is no quantization flag, no `--kv-cache-dtype` change, and no other
argument difference.** `--kv-cache-dtype fp8`, `--max-model-len 262144`,
`--max-num-seqs 16`, `--max-num-batched-tokens 2048`,
`--gpu-memory-utilization 0.7`, `--tensor-parallel-size 1`,
`--distributed-executor-backend mp`, the tool and reasoning parsers, and the
whole `VLLM_PLE_*` environment block are **byte-identical between the two
profiles**. vLLM picks the quantization up from the checkpoint's own
`config.json`; the recipe never names it.

**`MTP_TOKENS` deserves a note because the values coincide and the routes do
not.** `start.sh:26` reads
`[[ ${QUANT} == nvfp4 ]] && echo 2 || echo "$DEFAULT_EXL3_MTP_TOKENS"`. On Spark
`DEFAULT_EXL3_MTP_TOKENS` is also 2, so the two profiles agree **here** — on RTX
they would not (3 vs 2). A reader comparing the two Spark argvs would see no
difference and could conclude the branch is inert. It is not.

`QWEN38_B12X_NVFP4` stays **0**: `start.sh:40` defaults it off for every profile,
and README:260 says so outright — *"`B12X_NVFP4=1` retains the tested optional
bridge; it is off by default"*, having lost the end-to-end blend at 136.74
against 152.40 tokens/s.

### THE RECIPE HAS NOT QUALIFIED nvfp4 ON SPARK

Its Profiles table gives NVFP4 as **MTP 2, GPU fraction 0.94, PLE storage
resident**. Spark cannot use 0.94 — `start.sh:8-16` caps it at 0.7 and *exits 2*
if it is passed as an argument — and `start.sh:27` defaults `PLE_MMAP=1`, mmap.
So the configuration `start.sh` will actually run for arm 2 is **nvfp4 + 0.7 +
mmap**, and no row of that table describes it.

Checked rather than inferred:

* every `benchmarks/spark-*` directory is **exl3** — `spark-mtp0` … `spark-mtp4`,
  `spark-final`, `spark-structured-final`, `spark-review`;
* the `nvfp4-*` benchmark sets are dev8–dev14 and `nvfp4-final`, none of which
  mentions Spark;
* the only occurrence of "nvfp4" inside `benchmarks/spark-final/`'s runtime files
  is the environment line **`QWEN38_B12X_NVFP4=0`** — the B12x bridge flag, set
  off, *inside an exl3 run*. It is not an nvfp4 measurement.

**So arm 2 is not "the recipe's nvfp4 profile as measured".** Its published NVFP4
numbers are RTX numbers at a GPU fraction this box cannot use. That does not make
the profile wrong — it makes it **unmeasured on this hardware**, which is worth
Ryan knowing before he compares arm 2's feel against arm 1's. It is the same
distinction as the release image versus the local build: same recipe, same
commit, and nobody has run *this* combination.

### CORRECTION: `start.sh` is not what runs, so the gap is wider than the above

Everything above reads `start.sh` as the thing that will execute. **It is not.**
Per the planning session, gx10-1 has **never run `start.sh`**: since its boot 2
the engine runs the recipe's *image* under our own
`deploy/qwen38-exl3-recreate.sh` — a `docker run` carrying the recipe's Spark
argv **plus named deviations**. Recorded as reported to this box, not verified
here:

| deviation | recipe | ours |
|---|---|---|
| GPU utilisation | 0.7 (capped, `start.sh` exits 2 above it) | **0.8** — deviation 9, boots 5–7, because 0.7 left 3 GiB of KV under 80.84 GiB of weights |
| `--max-num-batched-tokens` | 2048 | **8192** |
| `--kv-cache-dtype` | `fp8` | **auto** |
| bind | none — `0.0.0.0` under `--network=host` | **loopback** |
| `--served-model-name` | `qwen38-nvfp4` | ours |
| — | — | instrument flags |

**This makes the `0.7` analysis above right about `start.sh` and beside the point
about the run**, and it makes the qualification gap *larger*, not smaller: arm 2
is **the recipe's nvfp4 profile, modified by us on six axes, on hardware the
recipe never benchmarked that profile on**. Two of those deviations touch exactly
what a quantisation profile is sensitive to — the KV cache dtype and the batched
token budget.

So the honest sentence for Ryan is the planning session's: **arm 2 measures, it
does not confirm.** Nothing about it inherits the README's NVFP4 numbers, and the
`0.7`-versus-`0.8` question is not a discrepancy to reconcile — it is one of the
named deviations.

### Part F — the NVFP4 checkpoint, landed and verified

`exit 0`, `✓ Downloaded`, **25 files, 123.62 GiB**, 2026-09-21T04:47:42Z, in
**19 m 39 s**. Started 04:26:46Z. **Zero stops, zero leftover partials, no cache
churn to clean up** — the first of the two fetches to run straight through.

`--max-workers 2`, chosen for the disk rather than the link. The reasoning,
since the number alone is not the point: the working set does **not** add to the
final total, because `hf` writes its partial in `.cache` on the same filesystem
and **moves** it, so a file in flight occupies its bytes once and peak ≈ final.
What the worker count bounds is **how much a single restart can strand**. With a
**50.03 GiB** largest file (`model-fp8-mtp-ple.safetensors`), two workers cap the
worst in-flight pairing at 59.35 GiB; eight could strand ~100 GiB, which is
exactly what filled the disk during A.3. `df` 200.44 GiB before, 86 G after,
91 % at peak, never near the line.

**Size check first: all 25 files exactly the source's length.**
**`sha256sum -c` against a frozen manifest copy: `EXIT=0`, 25 `OK`, 25 distinct
files, nothing not-OK** — `bench/55/gx10-2/F-nvfp4-verify-sha256sum-c.txt`. The
copy was frozen *before* the run began, which is the A.3 lesson: editing a
manifest while a checker streams it produced 41 `OK` lines for a 37-line file and
a green exit that meant nothing.

#### The chain is weaker here, and not because of anything done on this box

```
13  sha256 from the hub's LFS oid   — every .safetensors shard and tokenizer.json
12  sha256 computed on gx10-2       — transfer checks only
```

**The EXL3 checkpoint shipped its own `release-manifest.json`; this one does
not.** That file is what let A.3 raise 10 of its small files from transfer checks
to corroborated source hashes, after confirming it agreed with the hub on all 25
files where both carried a sha256. NVIDIA's checkpoint offers no equivalent, so
the 12 small files here rest on a transfer check alone.

**By file count the source coverage is 13 of 25. By bytes it is 123.61 of
123.62 GiB — 99.992 %.** Both are true; the byte figure is the one that matters
for the weights, and the file count is the one that matters for anyone reading
25 `OK` lines and inferring what they mean.

## Open items

34. **The pin that nothing checked.** The brain's prefix block was pinned by an
    env value set for an engine that no longer serves (C.1), and **nothing
    compared the pin against the engine at brain start**. The fix is a startup
    comparison of the pinned block against the engine's own start line — read
    from `docker logs`, **NOT** from `/metrics`, whose `cache_config_info`
    `block_size` label reports **4** on this engine and is not the attention
    block — with a health warning on mismatch, and the recreate script's header
    carrying the pin as a checklist line beside the argv. The same family, on
    the same box tonight: **the lock disagreeing with the engine.** The brain
    logs `WARNING start: the lock's Tier A files are
    'RadixArk/Qwen3.8-Flash-Next-NVFP4'; the engine is serving
    'wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1'`, `agrees=False`. A
    results sweep should carry both, next to the argv rule.
35. **The describe flood.** C.8's 2,296-token, zero-hit describe every seven
    seconds, from `perception-tick`, costing about a quarter of the engine's
    prefill capacity. Three questions, none of them established by this read:
    **is that rate intended?** **Are the aborts (303 requests against 267
    successes) task 54's abort path working, or something failing?** **Why is
    `mm_cache_hits_total` 0.0 across 184 queries?**
36. **No per-request cache instrument.** Every warm row is
    `uncached_clean: false` (C.6), and the engine runs without
    `--enable-prompt-tokens-details`, so the brain **derives** `uncached` and
    nothing on the row is that request's alone. The instrument boot
    (deviation 10) is the fix; until it lands, **per-request cache arithmetic
    on this engine is contaminated by definition**, and a number taken from one
    of these rows carries that sentence or is not quoted.

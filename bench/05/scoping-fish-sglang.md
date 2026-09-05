# Scoping: Fish Audio S2 on the SGLang serving path — is it reachable on gx10-1?

Scoping only. **Nothing was pulled, built, run or changed on this box.** Network
work was limited to reads: HF API, PyPI JSON, GitHub API and raw files, Docker
Hub v2 tag API, and `sg docker -c "docker manifest inspect ..."` (manifest
inspection, no layer download). No server was touched. Written 2026-09-05.

Marking convention follows `bench/05/scoping.md`: **LOCAL** = read off this box,
**NET** = fetched from the internet with the URL given, **RRROBOT** = the
workstation's config, reference only. Anything I could not confirm is marked
**UNVERIFIED** in place.

---

## 0. Summary — the six lines

| | |
|---|---|
| exists as image/build? | **Build yes, image effectively no.** `sglang-omni` is a normal PyPI package (`sglang-omni==0.1.4`, `py3-none-any`, 1.58 MB, 2026-09-01) — an SGLang **plugin/companion, not a fork** — pinning `sglang==0.5.18`. The two Docker images the docs and cookbook name (`hongccc/sglang-omni:dev`, `frankleeeee/sglang-omni:dev`) are **amd64-only, no arm64 manifest**, so neither runs here |
| Docker needed? | **Yes in practice**, but not their image. Route: arm64 `lmsysorg/sglang:v0.5.18-cu130` (13.91 GB compressed, arm64 digest below) + `uv pip install sglang-omni==0.1.4` inside, memory-capped. Native is possible on paper (every wheel has aarch64) but `bench/01/vllm/tuned-recipes.md:548,551` says native SGLang on GB10 can hard-freeze the box |
| precision | **bf16.** `dtype: "bfloat16"` is the hardcoded GPU default in the S2-Pro engine builder, and upstream states S2 "was trained entirely in bfloat16 including the RoPE frequencies". No fp8/quantised path from fishaudio; community fp8/gguf/w4a16 forks exist (§6) |
| footprint | Not documented as a number for S2-Pro. What *is* documented: `mem_fraction_static: 0.85` default (GPU), `context_length: 4096`, `max_running_requests: 64`, `max_new_tokens: 2048`. The 0.85 default is **above the 0.50 that `tuned-recipes.md:551` calls the GB10 freeze threshold** |
| the H200 claim | Vendor, verbatim: *"achieving an RTF of 0.195 and a time-to-first-audio below 100 ms"* (arXiv 2603.08823 abstract). H200 HBM3e **4.8 TB/s** vs GB10 **273 GB/s** (`DESIGN-SUMMARY.md:218`) = **~17.6× the memory bandwidth**. This is not an expectation for this box (§5) |
| follow-up cost | ~10 min of network + ~35–50 min on the box **if** the SM121 blocker in §2.4 is cleared first; otherwise the follow-up is a 5-minute code read that closes the question. No pull is worth making until then |

**The finding that dominates everything else:** the S2-Pro pipeline in
`sglang-omni` carries an explicit compute-capability allowlist — `{89, 90, 100,
120}` — and GB10 reports **SM121**. On today's `main` *and* on the released
`v0.1.4` tag, starting S2-Pro on this box raises
`RuntimeError: FishAudio S2-Pro Fast-AR does not support SM121`, and the message
itself says an override cannot bypass it. See §2.4 — verbatim source quoted.

---

## 1. Does the published SGLang path exist? Where is it?

### 1.1 It is not a fishaudio repo

NET, `https://api.github.com/orgs/fishaudio/repos?per_page=100` — the fishaudio
org has `fish-speech`, `docs`, `fish-diffusion`, `audio-preprocess`, `vocoder`,
`opuscodec`, `fish-scales-ops`, the language SDKs, and forks of `ms-swift` and
`dify`. **There is no fishaudio SGLang repo, fork, or serving repo.** The
"SGLang-based inference engine" the paper says they release is delivered
*through the SGLang project*, not from their own org.

fish-speech's own README points there (NET,
`https://raw.githubusercontent.com/fishaudio/fish-speech/main/README.md`):

> **SGLang**: "For SGLang server, please read [SGLang-Omni README]" →
> `https://github.com/sgl-project/sglang-omni/blob/main/sglang_omni/models/fishaudio_s2_pro/README.md`
> **vLLM**: refer to the vLLM-Omni Fish Speech S2 Pro Recipe

So the two supported paths are symmetric: `vllm-omni` (what we measured) and
`sglang-omni`. Same shape, different framework.

### 1.2 The project: `sgl-project/sglang-omni`

NET, `https://api.github.com/repos/sgl-project/sglang-omni`:

| Field | Value |
|---|---|
| Description | "SGLang-Omni is a high-performance serving framework for audio models (TTS, ASR) and unified multimodal models." |
| Fork? | **No** — original repo, not a fork of `sgl-project/sglang` |
| Licence | **Apache-2.0** (the *code*; the S2-Pro weights stay under the Fish Audio Research License, §6) |
| Created | 2026-01-07; last push 2026-09-05 |
| Stars | 1,101 |
| Homepage | https://sgl-project.github.io/sglang-omni/ |

**It is a plugin/companion, not a fork.** The README says it "compos[es] with
SGLang for high-performance autoregressive scheduling and model execution where
applicable" (NET, repo README), and PyPI confirms it depends on SGLang rather
than vendoring it. This is exactly the same relationship `vllm-omni` has to
`vllm`, which `bench/05/scoping.md:2.4` already established — including the same
"no hard pin, matching-version convention" hazard, except here the pin **is**
declared.

### 1.3 The SGLang version pin — declared, unlike vllm-omni

NET, `https://pypi.org/pypi/sglang-omni/json`:

| Field | Value |
|---|---|
| Latest | **0.1.4**, uploaded **2026-09-01** |
| Release history | 0.1.1 (2026-08-08), 0.1.2 (2026-08-16), 0.1.3 (2026-08-20), 0.1.4 (2026-09-01) |
| Wheel | `sglang_omni-0.1.4-py3-none-any.whl`, **1.58 MB**, pure Python — *architecture-independent, no source build* |
| requires_python | `>=3.10,<3.13` |
| **`sglang`** | **`sglang==0.5.18`** (exact `==`, on non-macOS/non-arm64-Mac) |
| torch | `torch==2.13.0` |
| transformers | `transformers==5.12.1` |
| flashinfer | `flashinfer_python[cu13]==0.6.17` |
| kernels | `>=0.14.1,<0.15` |
| Licence | Apache-2.0 |

Note `transformers==5.12.1` — **an exact pin, and lower than the `5.14.1` in
`/home/ryan/venvs/vllm-omni` and the `5.16.1` in `/home/ryan/venvs/vllm`**
(LOCAL, `bench/05/scoping.md` §2.4). Same conclusion as for vLLM-Omni: this
needs **its own venv**, and it is a stricter constraint than vllm-omni's
`<5.15` range.

Docs install line, NET, `https://sgl-project.github.io/sglang-omni/get_started/installation.html`:

```
uv pip install --prerelease=allow "sglang-omni==0.1.4"
```

`--prerelease=allow` is required — the dependency set drags prereleases
(`flash-attn-4 >=4.0.0b18` is named as a manual build prerequisite on that page,
alongside "UCX 1.20.x with CUDA + verbs").

### 1.4 The published images — and why neither one helps

Two images are named upstream, both on **personal** Docker Hub accounts, both
tagged `:dev`. NET, `sg docker -c "docker manifest inspect ..."` run on this box
2026-09-05 (inspection only; **nothing was pulled**):

| Image | Source | Manifest kind | Platforms | Layers | Compressed | Digest |
|---|---|---|---|---|---|---|
| `hongccc/sglang-omni:dev` | official docs installation page | single Docker v2 manifest | **`linux/amd64` only** | 76 | **14 797 689 878 B ≈ 14.80 GB** | `sha256:02a85f00438c901c72a2eb2ef738974a807f63af3d13084445604f3344067b19` |
| `frankleeeee/sglang-omni:dev` | SGLang Cookbook S2-Pro page | OCI index | **`linux/amd64` only** (+ one `unknown/unknown` attestation blob) | 46 | **17 541 117 391 B ≈ 17.54 GB** | `sha256:8695891eecd68abb8e8dd56b59fab3514c62e304a424e59c1e9742d0cf8135dd` |

`lmsysorg/sglang-omni:latest` → **`no such manifest`** (NET, same method). There
is **no official, no organisation-owned, and no arm64 sglang-omni image.**

**Answer to (1): it exists as a documented build, not as a usable image.** The
build is a two-line pip install of a 1.58 MB pure-Python wheel on top of an
SGLang the project pins exactly; the only published containers are amd64-only
`:dev` tags from individual accounts.

### 1.5 The documented build, verbatim

NET, docs installation page — the container route as written upstream:

```
docker run -it --shm-size 32g --gpus all --ipc host --network host \
  --privileged hongccc/sglang-omni:dev /bin/zsh
# inside:
pip install --upgrade pip && pip install uv
uv venv .venv -p 3.12 && source .venv/bin/activate
uv pip install --prerelease=allow "sglang-omni==0.1.4"
```

NET, SGLang Cookbook `https://cookbook-sg-lang.vercel.app/omni/S2-Pro` — the
source route:

```
docker pull frankleeeee/sglang-omni:dev
docker run -it --shm-size 32g --gpus all frankleeeee/sglang-omni:dev /bin/zsh
git clone https://github.com/sgl-project/sglang-omni.git && cd sglang-omni
uv venv .venv -p 3.12 && source .venv/bin/activate
uv pip install -v ".[s2pro]"
huggingface-cli download fishaudio/s2-pro
```

The serve line, NET, `sglang_omni/models/fishaudio_s2_pro/README.md`:

```
sgl-omni serve --model-path fishaudio/s2-pro \
  --config examples/configs/s2pro_tts.yaml \
  --port 8000 --allowed-local-media-path .
```

NET, `examples/configs/s2pro_tts.yaml` is two lines in full:

```yaml
config_cls: S2ProPipelineConfig
model_path: fishaudio/s2-pro
```

**Note two things about `--privileged` and `--ipc host --network host` in the
upstream docker line.** They are upstream's convenience flags, not requirements
we have verified, and `--privileged` is more than this box should be given for a
benchmark. The CDI form this repo already uses
(`bench/02/docker/gpu-check.txt`, step 4a) is
`docker run --rm --device nvidia.com/gpu=all …` and it works unprivileged under
`sg docker -c` with no sudo (LOCAL, gpu-check.txt steps 1b/1c/4a: three CDI
devices discovered, `nvidia.com/gpu=all` among them; Docker 29.2.1 has CDI on by
default so `features: {cdi: true}` is not needed — gpu-check.txt step 4c).

### 1.6 The API surface is the same shape as the vLLM-Omni baseline

NET, `docs/basic_usage/tts.md`: `POST /v1/audio/speech` (OpenAI-compatible),
`POST /v1/audio/voices` for reusable speaker samples, WebSocket
`/v1/audio/speech/stream`, streaming needs `"stream": true` +
`"response_format": "pcm"`, `speed` 0.25–4.0, `references` for cloning,
`--tts-batch-max-items` default 32, and a batch endpoint
`/v1/audio/speech/batch`. Voice cloning takes `ref_audio` + `ref_text`, same
contract as vLLM-Omni's `FishSpeechAdapter.validate()`
(`bench/05/scoping.md` §2.2).

**Consequence for us: `bench/05/adapters/fish_omni.py` would very likely work
against it with only a base-URL change.** UNVERIFIED — not tested, and the
`initial_codec_chunk_frames` knob the vLLM-Omni adapter uses has no confirmed
equivalent here.

---

## 2. Would it need Docker on this box? — and the blocker that comes first

### 2.1 The aarch64 wheel question: it is *not* the blocker

Every layer of the dependency stack has an aarch64 wheel (NET, PyPI JSON):

| Package | Pin | aarch64 wheel? |
|---|---|---|
| `sglang-omni` | 0.1.4 | `py3-none-any` — architecture-independent |
| `sglang` | ==0.5.18 | **yes**, `sglang-0.5.18-cp312-cp312-manylinux_2_34_aarch64.whl` (uploaded 2026-08-21) |
| `sglang-kernel` | ==0.4.6.post1 | **yes**, `sglang_kernel-0.4.6.post1-cp310-abi3-manylinux2014_aarch64.whl`, **30.74 MB** |
| `flashinfer_python[cu13]` | ==0.6.17 | `py3-none-any` (16.0 MB) — it JIT-compiles kernels at runtime |
| `torch` | ==2.13.0 | already on the box in both venvs as `2.13.0+cu130` (LOCAL) |

**Flag, and it matters:** the aarch64 `sglang-kernel` wheel is **30.74 MB**
against **377.09 MB** for x86_64 — a 12× difference that strongly suggests the
ARM wheel ships far fewer precompiled architectures. Whether it contains sm_121
(or sm_120) SASS is **UNVERIFIED** — settling it needs `cuobjdump --list-elf` on
the extracted `.so`, exactly the check `bench/05/scoping.md` §2.5 ran on
`fa3_fwd` (which turned out to be sm_80/sm_90a only, with no PTX). That check is
a download, not a build, and belongs in the follow-up (§7).

Historical note, NET, `sgl-project/sglang-omni` issue **#620**, *"sgl-kernel
fails on DGX Spark (GB10, aarch64, CUDA 13): libnvrtc.so.12 / libcudart.so.12
not found"*, opened 2026-05-30, **still open**, last updated 2026-06-07: the
prebuilt `sm100/common_ops.abi3.so` was linked against CUDA 12 on a CUDA-13-only
Spark. That report predates the current pins by three months (it names torch
2.9.1, and the package has since been renamed `sgl-kernel` → `sglang-kernel`),
so it may be stale — **UNVERIFIED whether it still reproduces**. It is evidence
that this exact box class has been tried and that ARM/CUDA-13 packaging has
bitten before.

**Positive counter-evidence: GB10 is in this project's routine test loop.** NET,
GitHub issue search on the repo returns PRs and issues whose validation was run
on GB10 / DGX Spark: **#710** (Qwen3-ASR offset fix, "tested on GB10 with CUDA
13.0"), **#677** (CI SGLang backend bump, GB10 CUDA 13.0), **#873** (Dots TTS,
"single-GPU Spark (GB10, CUDA 13.0)"), **#1549** (aarch64 Spark deployment,
mono-downmix bug, closed 2026-08-15), **#720** (streaming overflow seen "on
Spark and Blackwell hardware"). So sglang-omni *does* run on a GB10 for other
models. That does not extend to S2-Pro — see §2.4.

### 2.2 The freeze note is the reason Docker is the practical route

LOCAL, `bench/01/vllm/tuned-recipes.md:548` (quoting basbunarhasan, post #1 of
the NVIDIA forum thread):

> "One hard-won warning for fellow GB10 owners: do NOT run SGLang natively on
> this machine. Its memory accounting doesn't see 25-40 GB of transient
> allocations (flashinfer autotuner, CUDA graph capture) on unified memory — I
> froze my box hard enough to need a power cycle before moving everything into a
> memory-capped container with `--mem-fraction-static 0.50`."

and `tuned-recipes.md:551` (that repo's README):

> "SGLang's memory accounting **does not see 25-40 GB** of transient allocations
> on GB10 unified memory (the flashinfer fp8 autotuner and CUDA graph capture
> allocate outside the tracked pool). Running `--mem-fraction-static` above
> **0.50**, or running SGLang natively (outside Docker), can drive host
> available memory to **zero**: on a machine where SSH often rides on the same
> memory, that means a hard freeze only a power cycle fixes. We learned this the
> hard way."

`tuned-recipes.md:854` records the same thing in the comparison table:
`--mem-fraction-static 0.50` + docker `--memory 100g`; **">0.50 documented as a
freeze risk"**.

Two of the named leak sources — **the flashinfer autotuner and CUDA graph
capture** — are exactly what the S2-Pro path turns on: it resolves to the
`flashinfer` backend on every non-Hopper GPU (§2.4) and ships
`disable_cuda_graph: False` (§4). The warning is not incidental to this workload;
it is aimed at it.

**Practical route, stated plainly:**

1. **Do not run this natively on gx10-1.** Not because the wheels are missing —
   they are all there — but because the one documented GB10 failure mode for
   SGLang is a hard freeze that costs a power cycle, and two vLLM tiers are
   live on this box.
2. **Do not use the upstream images** — `hongccc/sglang-omni:dev` and
   `frankleeeee/sglang-omni:dev` are amd64-only (§1.4). They will not start
   here.
3. **The route that exists:** `lmsysorg/sglang:v0.5.18-cu130` — **the exact
   SGLang version `sglang-omni==0.1.4` pins**, CUDA 13, with a real arm64
   manifest. NET, Docker Hub v2 tags + `docker manifest inspect`:

   | | |
   |---|---|
   | Tag | `lmsysorg/sglang:v0.5.18-cu130`, last updated 2026-08-21 |
   | arm64 manifest digest | `sha256:db37df8aded8fa169f7264404f3c893672f8046609a4a43d15bedcb4f63d692a` |
   | arm64 layers / compressed | **66 layers, 13 912 514 757 B ≈ 13.91 GB** |
   | amd64 digest (for contrast) | `sha256:bde16a8447b19e89056b9eea06c72be6c02801dc89d528c9ea90c53368fd74bf` |

   Sibling arm64 tags at the same version: `v0.5.18`, `v0.5.18-cu129`,
   `v0.5.18-runtime`, `v0.5.18-cu130-runtime`, `v0.5.18-cu129-runtime`. The
   `-runtime` variants are 12.9 GB (Docker Hub `full_size`, uncompressed
   accounting) versus 14.2 GB for the full tag.

   This is the same family the Qwen recipe in `tuned-recipes.md:532` used
   (`lmsysorg/sglang:qwen38-27b`, "arm64: 81 layers, 17.8 GB compressed, ~39 GB
   unpacked"), so the disk arithmetic is comparable: **expect ~14 GB pulled and
   roughly 30–35 GB unpacked on the Docker partition** — UNVERIFIED, scaled from
   that recipe's 17.8 → 39 GB ratio, not measured.

   Then inside the container: `uv pip install --prerelease=allow
   "sglang-omni==0.1.4"`, run with CDI (`--device nvidia.com/gpu=all`, LOCAL
   gpu-check.txt step 4a) and a hard `--memory` cap, and `--mem-fraction-static`
   **at or below 0.50** per `tuned-recipes.md:551` — never the 0.85 default.

   **UNVERIFIED:** that `sglang-omni==0.1.4` installs cleanly *on top of* the
   SGLang already baked into that image without pulling a second, conflicting
   torch. It pins `torch==2.13.0` and `sglang==0.5.18`, which is what the image
   should contain, so the odds are good — but "should" is not a measurement.

4. Docker on this box needs **no sudo** and no daemon change: `ryan` is in group
   `docker` (gid 988) and every command goes through `sg docker -c "..."`
   (LOCAL, `bench/02/docker/gpu-check.txt` step 1a).

### 2.3 Precedent in this repo for why Docker is not free

`tuned-recipes.md:963` already books this cost against a different engine: "The
whole recipe is a `docker run`; the author explicitly warns that running SGLang
natively on GB10 can hard-freeze the box … `install.sh --no-service` avoids
**sudo**, not Docker." The same sentence applies here verbatim.

### 2.4 **The blocker: S2-Pro's SM allowlist excludes SM121**

This is the finding that decides whether any of the above is worth doing.

NET, `sglang_omni/models/fishaudio_s2_pro/engine_builder.py` — **verbatim, and
identical on `main` and on the released tag `v0.1.4`**:

```python
_VALIDATED_AUTO_ATTENTION_BACKENDS = {
    89: "flashinfer",
    90: "fa3",
    100: "flashinfer",
    120: "flashinfer",
}


def _resolve_fast_ar_attention_backend(*, gpu_id: int) -> str:
    sm_version = get_visible_gpu_sm_version(gpu_id)
    if sm_version is None:
        raise RuntimeError(
            "FishAudio S2-Pro cannot validate Fast-AR attention because "
            f"CUDA compute capability for gpu_id={gpu_id} could not be detected."
        )

    backend = _VALIDATED_AUTO_ATTENTION_BACKENDS.get(sm_version)
    if backend is None:
        raise RuntimeError(
            f"FishAudio S2-Pro Fast-AR does not support SM{sm_version}; "
            "supported architectures are SM89, SM90, SM100, and SM120. "
            "A Slow-AR attention_backend override cannot bypass this requirement."
        )
    ...
```

And the SM number is not normalised. NET,
`sglang_omni/utils/gpu_compat.py`, verbatim:

```python
def get_visible_gpu_sm_version(
    logical_gpu_id: int,
    env: Mapping[str, str] | None = None,
) -> int | None:
    """Return the CUDA SM version for a logical visible GPU."""
    source_env = os.environ if env is None else env
    capability = _get_compute_capability(logical_gpu_id, source_env)
    if capability is None:
        return None
    major, minor = capability
    return major * 10 + minor
```

with

```python
_GPU_ARCHITECTURES = {
    89: "ada",
    90: "hopper",
    100: "blackwell",
    103: "blackwell",
    120: "blackwell",
}
```

GB10 is compute capability **12.1** (LOCAL, `bench/05/engines/fish_omni/BUILD.md`
header: "sm_121 (compute cap 12.1)"), so `major*10 + minor` = **121**. `121` is
in neither dict. **The S2-Pro pipeline therefore raises
`RuntimeError: FishAudio S2-Pro Fast-AR does not support SM121; supported
architectures are SM89, SM90, SM100, and SM120.` before it ever allocates
memory** — and the message explicitly forecloses the obvious workaround: *"A
Slow-AR attention_backend override cannot bypass this requirement."*

Worth noting because it cuts the other way elsewhere in the same repo: NET,
issue **#1205** ("[Qwen3-Omni] Fail fast when BF16 talker MoE kernel needs a
source build", open, 2026-07-27) describes detecting *"the pinned FlashInfer
aliases `SM110 → SM100` and `SM121 → SM120`"* — so **FlashInfer itself already
treats SM121 as SM120**, and the kernels are very likely fine. It is
`sglang-omni`'s own allowlist, keyed on the un-aliased `121`, that stops it. That
makes this look like a one-line gap rather than a kernel gap — but adding `121:
"flashinfer"` to that dict is a **patch to a third-party package**, which is
outside "documented standard configuration" and outside what this scoping note is
allowed to propose as a measurement. It is the right thing to ask upstream for,
and the right thing to record.

**How this differs from the failure RRRobot hit.** `bench/05/scoping.md` §2.5
records the earlier reason RRRobot chose vLLM-Omni over SGLang-Omni: s2-pro
decode hard-called `flash_attn_with_kvcache`, whose `is_fa3_supported()` is
sm_8x/9x only, and it died with *"no kernel image is available for execution on
the device"*. Upstream has since replaced that crash with an explicit, early,
well-worded allowlist error — **better engineering, same outcome for us.** The
`90: "fa3"` entry above is the old Hopper path, now correctly fenced off from
everything else.

**Status: UNVERIFIED only in the sense that it was not executed on this box** —
no server was started. The claim is a code read of the exact released artifact,
against a compute capability this repo has already measured.

---

## 3. Precision, and quantised variants it names

- **bf16.** NET, `engine_builder.py` GPU defaults include `"dtype": "bfloat16"`
  (the Ascend/NPU default block is also `bfloat16`). There is no `quantization`
  key set anywhere in the S2-Pro builder or in `s2pro_tts.yaml`.
- Upstream is explicit that bf16 is not a choice but a property of the
  checkpoint. NET, `sglang_omni/models/fishaudio_s2_pro/README.md`:

  > "SGLang's default RoPE implementation precomputes `cos_sin_cache` in
  > float32, but S2's model was trained entirely in bfloat16 including the RoPE
  > frequencies."

  — a mismatch they had to fix, i.e. the serving path is bf16 by construction
  and the fp32 detail was a *bug*.
- This matches what this box already measured on the other framework: LOCAL,
  `bench/05/engines/fish_omni/BUILD.md:201` — "text side is a 36-layer Qwen3,
  dim 2560, 32 heads / 8 KV heads, **bf16**".
- **`sglang-omni` names no quantised s2 variant at all.** Its S2-Pro config
  (`config.py`, quoted in §4) hardcodes `architecture:
  "FishQwen3OmniForCausalLM"` and takes only `model_path`. NET,
  `https://huggingface.co/api/models?author=fishaudio` — **fishaudio publishes no
  fp8, int8, gguf or awq build of s2-pro.** The only quantised things are
  third-party (§6).

---

## 4. Documented memory footprint / recommended GPU memory

There is **no published "S2-Pro needs N GB" figure**, from Fish Audio or from
SGLang. What is documented is the knob set. NET, `engine_builder.py`, verbatim
defaults:

```python
# GPU platform defaults
"max_running_requests": 64,
"disable_cuda_graph": False,
"mem_fraction_static": 0.85,
"chunked_prefill_size": 8192,
"dtype": "bfloat16",
"enable_torch_compile": sm_version == 90,   # only True for SM90
```

plus, from the same file, `context_length: 4096`, and `disable_overlap_schedule:
True` as a server-arg override. NET, `config.py` (the S2-Pro pipeline, quoted in
full in §1.5's sibling): a **three-stage pipeline**, `preprocessing` (CPU) →
`tts_engine` (GPU 0, `FactoryArgs(max_new_tokens=2048)`) → `vocoder` (GPU 0,
terminal, streaming) — structurally the same split as the vLLM-Omni
`slow_ar → dac_decoder` we already ran, with the CPU stage broken out.

Three things follow:

1. **`mem_fraction_static: 0.85` is 1.7× the GB10 ceiling.**
   `tuned-recipes.md:551,854` documents **>0.50 as a freeze risk on this
   hardware**. The S2-Pro default would have to be overridden on the very first
   launch. This is not tuning; it is the difference between a benchmark and a
   power cycle.
2. **`context_length: 4096` is the same context this box already serves Fish at**
   (LOCAL, `BUILD.md:33`: `GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096`), which makes
   the two runs like-for-like on that axis for free.
3. **`max_running_requests: 64` and `disable_cuda_graph: False`** are both
   memory-expensive on a box with two live vLLM tiers. `BUILD.md`'s §6 already
   records that the wall on this box is not the KV budget but **MemFree at the
   moment the second stage forks** — three `CUDA error: out of memory` deaths at
   `gmu 0.16` before 0.145 worked. SGLang's graph capture is precisely the
   allocation `tuned-recipes.md:551` says the accounting *does not see*.

Nearest thing to an official memory target, NET, `sgl-project/sglang-omni` issue
**#1120**, "[Roadmap] Consumer GPU support for ASR and TTS serving": the first
target is "one RTX 4090 (Ada, SM89, 24 GB)", with RTX 5090 (SM120, 32 GB) as a
later validation target; **FishAudio S2-Pro is explicitly listed in the TTS
models in scope**, with "conservative 24 GB and 32 GB memory profiles". So
upstream's own working assumption is that **S2-Pro in bf16 fits in 24 GB with
headroom for a colocated vocoder** — which is consistent with the 17.64 GiB this
box budgeted under vLLM-Omni (LOCAL, `BUILD.md:33,416`). Note the roadmap
enumerates SM89 / SM100 / SM120 and, again, **not SM121**.

---

## 5. The vendor's H200 figure, and the bandwidth ratio

### 5.1 The claim, verbatim

NET, arXiv **2603.08823**, "Fish Audio S2 Technical Report" (Shijia Liao,
Yuxuan Wang, Songting Liu, Yifan Cheng, Ruoyi Zhang, Tianyu Li, Shidong Li,
Yisheng Zheng, Xingwei Liu, Qingzheng Wang, Zhizhuo Zhou, Jiahua Liu, Xin Chen,
Dawei Han; v1 2026-03-09, v2 2026-03-11), abstract, **verbatim**:

> "To push the frontier of open-source TTS, we release our model weights,
> fine-tuning code, and an SGLang-based inference engine. The inference engine
> is production-ready for streaming, achieving an RTF of 0.195 and a
> time-to-first-audio below 100 ms."

The same numbers, attributed to a single H200, appear on the model card and the
blog. NET, `https://huggingface.co/fishaudio/s2-pro` and
`https://fish.audio/blog/fish-audio-open-sources-s2/` — quoted fragments:
**"Real-Time Factor (RTF): 0.195"**, **"Time-to-first-audio: ~100 ms"**,
**"3,000+ acoustic tokens/s while maintaining RTF below 0.5"**, all "On a single
NVIDIA H200 GPU"; the paper adds that "SGLang's RadixAttention automatically
caches these KV states, achieving an average prefix-cache hit rate of 86.4%".

### 5.2 The bandwidth ratio

| Box | Memory bandwidth | Source |
|---|---|---|
| NVIDIA H200 (SXM, 141 GB HBM3e) | **4.8 TB/s** | NVIDIA product page, https://www.nvidia.com/en-us/data-center/h200/ — "141 gigabytes (GB) of HBM3e memory at 4.8 terabytes per second (TB/s)" |
| ASUS Ascent GX10 / GB10, 128 GB unified | **273 GB/s** | LOCAL, `DESIGN-SUMMARY.md:218` — "NVIDIA GB10, 128 GB unified memory (121 GiB usable as measured in task 01), 273 GB/s" |

**4 800 ÷ 273 = 17.58 — call it ~17.6× the memory bandwidth.**

### 5.3 The sentence that has to be here

**The vendor's 0.195 RTF and ~100 ms TTFA are an H200 number and must not be
read as an expectation for gx10-1.** The H200 has ~17.6× this box's memory
bandwidth, and autoregressive decode — which is what both of S2's AR stages are
— is memory-bandwidth-bound; the H200 figure is additionally a *production
batched serving* figure with an 86.4 % prefix-cache hit rate, not a single-stream
latency figure, so it is not even the same measurement as the RTF this repo
records. `CLAUDE.md:13-15` applies in full: treat it as an expectation to verify,
never as a fact about this box, and `CLAUDE.md` "Never quote a number for this
box that is not in `docs/results/`."

### 5.4 SGLang's own numbers are much less flattering — and they matter more

The vendor's 0.195 is the best case. The serving project publishes two other
H200 numbers for the same model, both worse, and both closer to the shape of
what we measure:

NET, SGLang Cookbook, `https://cookbook-sg-lang.vercel.app/omni/S2-Pro`,
**H200**:

| Batch size | tok/s | RTF | Latency | TTFT | TTFB |
|---|---|---|---|---|---|
| 1 | 63.3 | **0.340** | 1.33 s | 19.6 ms | **172.8 ms** |
| 2 | 45.8 | 0.473 | 1.80 s | 22.0 ms | 249.9 ms |
| 4 | 31.9 | 0.676 | 2.69 s | 31.6 ms | 319.1 ms |
| 8 | 19.6 | 1.097 | 4.36 s | 50.7 ms | 509.6 ms |

and NET, `sglang_omni/models/fishaudio_s2_pro/README.md`, quoting
*"By integrating S2's backbone into SGLang, we achieve an RTF of 0.34 and 63.3
tok/s on single H200 GPU at single batch size"*, then a second table described as
"The full 1,088-utterance SeedTTS English set was measured at concurrency 16
after one warmup request":

| Hardware | Throughput (req/s) | Mean latency (s) | RTF | Success |
|---|---:|---:|---:|---:|
| Ascend 910, 64 GiB | 1.428 | 11.14 | 2.88 | 1088/1088 |
| H100 reference | 1.700 | 9.38 | 2.48 | 1088/1088 |
| H200 reference | 1.005 | 15.84 | **4.27** | 1088/1088 |

**Read those two tables together before quoting 0.195 to anyone.** On the
serving project's own instrument, single-stream H200 RTF is **0.340**, not
0.195; at batch 8 it is **1.097** — worse than real time; and per-request RTF at
concurrency 16 on the full SeedTTS set is **4.27 on an H200**. The vendor's
0.195 is evidently an aggregate-throughput framing under batching with a warm
prefix cache. The number that is like-for-like with what
`bench/05/engines/fish_omni/BUILD.md` measures — one stream, cold-ish, latency
to finish an utterance — is **0.340 on an H200**.

### 5.5 The like-for-like column against what this box actually did

LOCAL, `bench/05/engines/fish_omni/BUILD.md:506-507` (`tts_feed.py`, 3 items,
warm, vLLM-Omni 0.28.0, `GPU_MEM_UTIL=0.145 MAX_MODEL_LEN=4096`, **four
co-resident engines and an exhausted swap file**):

```
TTFA   p50 0.499s  p95 0.504s  (n=3)
RTF    p50 2.179   p95 2.201   (n=3)   generation-only p50 1.925
```

| | vendor, H200 | SGLang project, H200, bs=1 | **gx10-1, vLLM-Omni, measured** |
|---|---|---|---|
| RTF | 0.195 | 0.340 | **2.179** (p50) |
| first audio | ~100 ms | 172.8 ms (TTFB) | **0.499 s** (p50 TTFA) |

`BUILD.md:474` states the consequence in its own words: **"RTF is above 1.
These sentences take 2.3–3.3× their own duration to synthesise, i.e. the engine
is *slower than real time* on this box in this state,"** and it explicitly does
not attribute that to GB10 — "Whether that is GB10, or the four co-resident
engines and an exhausted swap file, is not separable from this run — it needs a
pass on a quiet box." **That caveat carries forward: the 2.179 above is not yet
a clean GB10 number either.** Both columns need re-measuring before any ratio
between them means anything.

---

## 6. Smaller and quantised s2 variants that would change RTF

### 6.1 From fishaudio: none that help

NET, `https://huggingface.co/api/models?author=fishaudio&full=true`:

| Repo | Last modified | Licence | Note |
|---|---|---|---|
| `fishaudio/s2-pro` | 2026-03-11 | `other` / fish-audio-research-license | the only S2. 4B Slow AR + 400M Fast AR; **11.01 GB of files** as this box downloaded them (LOCAL, `BUILD.md:199`) |
| `fishaudio/s1-mini` | 2026-02-06 | **CC-BY-NC-SA-4.0** | previous generation (S1), `dual_ar`. Not an S2 variant |
| `fishaudio/fish-speech-1.5` / `-1.4` / `-1.2` / `-1` | 2024–2025 | CC-BY-NC-SA-4.0 | older generations |

**There is no `s2-mini`, no `s2-base`, and no first-party quantisation.**
`bench/05/scoping.md` §2.6 already established that S2-Pro is a *successor
generation* to S1, not a size variant of it — so `s1-mini` is a different model,
not a smaller S2, and it would not be a fair swap in the bake-off.

### 6.2 Third-party quantisations that exist

NET, `https://huggingface.co/api/models?search=s2-pro&full=true`:

| Repo | Format | Size / files | Licence | Downloads |
|---|---|---|---|---|
| **`drbaph/s2-pro-fp8`** | **fp8**, tagged `sglang` | `model.safetensors` **6 163 326 632 B** + `codec.pth` 1 871 099 728 B, **8 046 644 232 B total (~8.05 GB)**; rev `f4639232dd9081b8f9327fca20af73c272a207c7`, 2026-03-12 | `other` / fish-audio-research-license, with the non-commercial gate checkbox | 1 043 |
| `AEmotionStudio/fish-speech-s2-pro-fp8` | fp8 | — | — | 67 |
| `rodrigomt/s2-pro-gguf` | gguf, q2_k…q8_0 + f16 | — | — | 10 011 |
| `baicai1145/s2-pro-w4a16` | 4-bit GPTQ | — | — | 104 |
| `groxaxo/s2-pro-BnB-4Bits` | nf4 / bitsandbytes | — | 2026-08-22 | 344 |
| `mlx-community/fish-audio-s2-pro-bf16`, `-8bit`, `majentik/…-MLX-4bit` | MLX | — | — | Apple Silicon only, irrelevant here |

**Would any of them change RTF here? Probably not, and here is why.**

- **The licence does not improve.** `drbaph/s2-pro-fp8` carries the same
  `fish-audio-research-license` and the same non-commercial gate as the original
  (NET, its cardData). `bench/05/scoping.md` §2.6 quotes the operative clause —
  *"Any use of the Fish Audio Materials or Derivative Works for a Commercial
  Purpose requires a separate written license agreement from Fish Audio"* — and
  "Derivative Works" covers a quantised copy. A third-party quantisation
  inherits the restriction; it does not launder it.
- **The size saving is smaller than it looks.** 8.05 GB vs 11.01 GB is ~27 %,
  and most of what is *not* saved is the 1.87 GB `codec.pth` DAC vocoder, which
  is bf16 in both. On a 121 GiB unified-memory box where the measured wall was
  **MemFree at stage fork**, not total capacity (LOCAL, `BUILD.md` §6), 3 GB of
  weights is a real but second-order help.
- **Nothing in the serving path is set up to load it.** `S2ProPipelineConfig`
  hardcodes `architecture: "FishQwen3OmniForCausalLM"` and no `quantization`
  key; `_VALIDATED_AUTO_ATTENTION_BACKENDS` is about attention, not weights. It
  is **UNVERIFIED** whether `sgl-omni serve --model-path drbaph/s2-pro-fp8`
  even loads, and equally unverified for vLLM-Omni.
- **fp8 on GB10 is its own hazard.** `tuned-recipes.md:551` names "the
  flashinfer **fp8** autotuner" as one of the two allocators whose 25–40 GB the
  memory accounting cannot see. Choosing fp8 walks *toward* the documented
  freeze mechanism, not away from it.
- **RTF here is not obviously weight-bound.** The measured `generation-only p50
  1.925` vs total `2.179` (LOCAL, `BUILD.md:507`) says most of the cost is
  generation, i.e. the AR decode loop, which on a 273 GB/s box is bandwidth
  bound — where fp8 *would* help — but the box was also running four engines
  and an exhausted swap, so the attribution is not established.

**Verdict for (6): no fishaudio smaller/quantised S2 exists; the community fp8
build is real, ~27 % smaller, same licence, unproven in either serving stack,
and lands on top of a documented GB10 fp8 hazard. Not a lever to pull before the
clean-box baseline exists.**

---

## 7. What a short follow-up brief would need

Ordered so that the cheapest thing that can kill the whole line comes first.

1. **Settle SM121 before anything is downloaded. (~5 min, network only,
   possibly zero.)** §2.4 is already the answer from a code read of `v0.1.4` and
   `main`. What a brief should add is: check whether an issue or PR now adds
   `121` to `_VALIDATED_AUTO_ATTENTION_BACKENDS` (GitHub issue/PR search on the
   repo for `SM121`, and re-read `engine_builder.py` at whatever the current
   release tag is), and if not, **open one** citing #1205's SM121→SM120
   FlashInfer alias. **If SM121 is still excluded, stop — items 2–5 are dead
   weight, and the finding is the deliverable.** This is the single highest-value
   line in the follow-up and it costs nothing.
2. **Image pull size and disk. (~15–25 min wall, mostly download.)** If and only
   if item 1 clears: `lmsysorg/sglang:v0.5.18-cu130`, arm64 digest
   `sha256:db37df8aded8fa169f7264404f3c893672f8046609a4a43d15bedcb4f63d692a`,
   **13.91 GB compressed / 66 layers**, expect ~30–35 GB unpacked (UNVERIFIED,
   §2.2). Record `docker system df` before and after and free space on the
   Docker partition, the way `tuned-recipes.md:532` records "~84 GB" for the
   Qwen recipe. Weights are already local — `fishaudio/s2-pro` rev
   `1de9996b6be38b745688de084d87a5633f714e4e`, 11.01 GB, is on the box
   (LOCAL, `BUILD.md:199`) — **so the brief should point HF_HOME at the existing
   cache and re-download nothing.**
3. **Docker: the exact run line, and the guardrails. (~10 min.)** CDI form
   (`--device nvidia.com/gpu=all`, LOCAL gpu-check.txt step 4a), **not**
   upstream's `--privileged --ipc host --network host`. A hard `--memory` cap in
   the `tuned-recipes.md:854` style (`--memory 100g` there; here it must be
   sized against whatever Tier A/B hold at the time). `--mem-fraction-static`
   **≤ 0.50**, never the 0.85 default (§4). Everything through `sg docker -c`,
   no sudo. And a stated abort rule: if MemFree drops below the ~8 GiB at which
   `BUILD.md` §6 recorded an OOM at the stage-1 fork, kill it — the failure mode
   above that is not an OOM, it is the power-cycle freeze.
4. **Memory beside the two tiers — the number the brief actually needs.** The
   whole reason this is hard is that Tier A (:8000, gmu 0.50) and Tier B (:8004,
   gmu 0.20) are live and Fish only fit at **`GPU_MEM_UTIL=0.145
   MAX_MODEL_LEN=4096` = 17.64 GiB across two stages** (LOCAL, `BUILD.md:33,416`,
   after five attempts). SGLang's `mem_fraction_static` is a *fraction of the
   whole device*, not a byte budget, so the brief must state the target as bytes
   and derive the fraction from MemFree at launch — and must sample MemFree
   through startup the way `fish-memfree-*.tsv` already does, because
   `tuned-recipes.md:551` says SGLang's own accounting will not show 25–40 GB of
   it. Precondition to state explicitly: **Tier B is not touched**; whether Tier
   A must drop from 0.50 is a decision for the brief, not the operator.
5. **Which measurement to repeat: `tts_feed.py`, unchanged.** The comparison is
   only worth anything if the instrument is identical, so run
   `python bench/05/tts_feed.py --manifest bench/05/text/manifest.tsv --engine
   fish_omni --limit 3` against the SGLang endpoint (base-URL change only; the
   adapter should port, §1.6 — UNVERIFIED) and report the same four lines:
   **TTFA p50/p95, RTF p50/p95, granularity p50, underruns.** Two conditions,
   both needed:
   - **the same busy box**, so it is directly comparable to
     `BUILD.md:506-507` (TTFA 0.499 s, RTF 2.179);
   - **a quiet box**, because `BUILD.md:474` says outright that the busy-box
     number cannot separate GB10 from the four co-resident engines. **The
     quiet-box vLLM-Omni pass has to be repeated at the same time or the SGLang
     number has nothing honest to sit beside.** That re-measurement is the
     prerequisite, not an extra.

**Estimated cost of the whole follow-up: ~5 minutes if item 1 fails (the likely
case on today's code), ~10 min network + 35–50 min on the box if it clears —
plus the quiet-box vLLM-Omni re-run, which is owed regardless of what happens
here.**

---

## 8. Sources

NET:
- arXiv 2603.08823 — https://arxiv.org/abs/2603.08823 (abstract, verbatim §5.1); HTML v2 https://arxiv.org/html/2603.08823v2
- Fish Audio blog — https://fish.audio/blog/fish-audio-open-sources-s2/
- Model card — https://huggingface.co/fishaudio/s2-pro ; raw README https://huggingface.co/fishaudio/s2-pro/raw/main/README.md
- fish-speech README — https://raw.githubusercontent.com/fishaudio/fish-speech/main/README.md
- fishaudio org repos — https://api.github.com/orgs/fishaudio/repos?per_page=100
- sglang-omni repo — https://api.github.com/repos/sgl-project/sglang-omni
- S2-Pro model README — https://raw.githubusercontent.com/sgl-project/sglang-omni/main/sglang_omni/models/fishaudio_s2_pro/README.md
- S2-Pro engine builder — .../main/sglang_omni/models/fishaudio_s2_pro/engine_builder.py and the same file at tag **v0.1.4**
- S2-Pro pipeline config — .../main/sglang_omni/models/fishaudio_s2_pro/config.py
- SM helper — .../main/sglang_omni/utils/gpu_compat.py
- TTS usage docs — .../main/docs/basic_usage/tts.md (note: the older `tts_s2pro.md` path is now 404; content moved into `tts.md`)
- Install docs — https://sgl-project.github.io/sglang-omni/get_started/installation.html
- SGLang Cookbook, S2-Pro — https://cookbook-sg-lang.vercel.app/omni/S2-Pro
- Issues — #620 (GB10 sgl-kernel CUDA 13, open), #1120 (consumer-GPU roadmap), #1205 (SM121→SM120 FlashInfer alias), #710 / #677 / #873 / #1549 / #720 (GB10 / Spark test evidence)
- PyPI — sglang-omni, sglang 0.5.18, sglang-kernel 0.4.6.post1, flashinfer-python 0.6.17
- Docker Hub — `lmsysorg/sglang` tag API; `docker manifest inspect` on `hongccc/sglang-omni:dev`, `frankleeeee/sglang-omni:dev`, `lmsysorg/sglang:v0.5.18-cu130`, and `lmsysorg/sglang-omni:latest` (does not exist)
- H200 bandwidth — https://www.nvidia.com/en-us/data-center/h200/
- HF model search — `?author=fishaudio`, `?search=s2-pro`, `drbaph/s2-pro-fp8?blobs=true`

LOCAL:
- `CLAUDE.md:13-15, 39-42`
- `DESIGN-SUMMARY.md:218` (273 GB/s)
- `bench/05/scoping.md` §2.1–2.7
- `bench/05/engines/fish_omni/BUILD.md:33, 199, 201, 416, 474, 506-507`
- `bench/01/vllm/tuned-recipes.md:532, 548, 551, 854, 963`
- `bench/02/docker/gpu-check.txt` steps 1a, 1b, 1c, 4a, 4c

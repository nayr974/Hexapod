# Task 04 Part C: scoping note for the STT bake-off

Written on `gx10-1` (DGX Spark, GB10, arm64, Ubuntu 24.04, kernel 6.17,
driver 580.173.02, CUDA 13.0.88 at `/usr/local/cuda`) on 2026-09-05, before
any engine was built. Everything here is Hub metadata, PyPI JSON, registry
metadata and upstream source read over the network, plus four local facts
that are marked as such. It is not a measurement of any engine on this box;
those go to `docs/results/04-stt-bakeoff.md`.

Ownership: this file scopes all five Part C candidates. Candidate 1 is built
by this session (`bench/04/engines/parakeet_cpp/BUILD.md`). Candidates 2/3
(NeMo, ONNX Runtime / sherpa-onnx) and 4 (CTranslate2) are built by parallel
sessions; the scoping below is theirs to use and to correct with measurements.

---

## 0. Summary table

| # | Candidate | arm64 CUDA path documented? | Prebuilt wheel/binary for aarch64+CUDA 13? | Streaming API? | EOU / endpoint signal? |
|---|---|---|---|---|---|
| 1 | **parakeet.cpp** (mudler) + ggml CUDA, nemotron cache-aware streaming 0.6B + parakeet TDT 0.6B — **BUILT AND MEASURED**, see §7 and `engines/parakeet_cpp/BUILD.md` | **Yes, and on this exact SKU** — upstream benchmarks the CUDA build on an NVIDIA GB10 and the CUDA docker image is CUDA 13, multi-arch incl. arm64 | **No** for the CLI tarball (Linux arm64 release is `cpu` only); **yes** as a multi-arch `ghcr.io` CUDA image. Source build is the documented path | **Yes** — `parakeet_capi_stream_begin/feed/finalize`, CLI `--stream`, cache-aware chunk schedule | **Yes, model-dependent.** `parakeet_realtime_eou_120m-v1` emits `<EOU>`/`<EOB>` surfaced through `*eou_out` and `[EOU @ t]` CLI markers. The 0.6B nemotron streaming models: no EOU token in vocab → **no** |
| 2 | **NeMo** cache-aware streaming + Canary-class, arm64 | Yes, via the NGC `nvcr.io/nvidia/nemo` container (arm64 manifest exists for 26.08) | `nemo_toolkit` is a pure-python wheel; the risk is the dependency tree. `torch` 2.14.0 **does** have a `cp312 manylinux_2_28_aarch64` wheel (454 MB) | Yes — `speech_to_text_cache_aware_streaming_infer.py`, `cache_aware_rnnt.yaml` pipeline | Model-dependent, same as 1. Cache-aware streaming itself has no endpoint event; `parakeet_realtime_eou_120m-v1` has the EOU token |
| 3 | **ONNX Runtime CUDA EP** / sherpa-onnx | Partly. ORT ships aarch64 wheels built against CUDA 13; **no vendor statement found that the CUDA EP carries sm_121 kernels**. This is the open question and the reason the brief asks for it | **Yes.** `onnxruntime-gpu` 1.29.0 `cp312-manylinux_2_34_aarch64`; `sherpa-onnx` 1.13.7 `+cuda` `cp312-linux_aarch64` from the k2-fsa index | Yes for sherpa-onnx (online recognizers + its own endpointer); ORT itself is a tensor runtime, streaming is the harness's job | sherpa-onnx has a **rule-based** endpointer (silence/trailing rules), not a learned EOU. `soniqo/Parakeet-EOU-120M-ONNX-INT8` is an ONNX export of the EOU model |
| 4 | **whisper large-v3-turbo via CTranslate2 CUDA** (faster-whisper) | Yes for CTranslate2 in general; **not for the published aarch64 wheel** | **No.** Verified locally: the `ctranslate2-4.8.2-cp312-manylinux_2_27_aarch64` wheel is CPU-only — no `libcudart/libcublas/libcudnn` in `ctranslate2.libs/`, and the binary contains the literal string `This CTranslate2 package was not compiled with CUDA support`. Source build required | **No** — batch only, by design. It is the offline-rescore candidate | **No** |
| 5 | **NVIDIA `NeMo-Speech.cpp`** (the pick; see §5 for why, and for the ones rejected) | **Yes, explicitly.** Official NVIDIA repo, ggml backend, CUDA 12 and 13 both supported, and a `linux-aarch64-cuda13` release tarball is published | **Yes** — `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz`, 69.5 MB, sha256 `53215f74…67f9bc3`. No sudo, no compile | **Yes** — `--stream` (160 ms input chunks), `--live`, and a streaming-by-default file pass | Not documented as a separate event in `docs/cli.md`; to be measured. Same model family, so the EOU token path exists in principle |

**The single most consequential thing the scoping turned up** is that
`nvidia/nemotron-speech-streaming-en-0.6b` — the exact model RRRobot runs —
now ships **its own GGUF** (`nemotron-speech-streaming-en-0.6b.q8_0.gguf`,
699.9 MB) in NVIDIA's own Hub repo, aimed at **NVIDIA/NeMo-Speech.cpp**, not
at mudler/parakeet.cpp. RRRobot converted that checkpoint by hand
(`cortex/engines/convert-stt-model.sh:15,29`).

> **Resolved by measurement, 06:07 UTC — see §7.** mudler/parakeet.cpp
> **cannot load NVIDIA's GGUFs**: they are two different GGUF dialects.
> NVIDIA's files declare `general.architecture = "asr"` and namespace their
> keys `asr.*`; mudler's converter writes `parakeet.arch` and `parakeet.*`.
> So candidate 1's streaming model is the multilingual
> `nemotron-3.5-asr-streaming-0.6b`, and RRRobot's English checkpoint is
> reachable only through a `.nemo` conversion (candidate 2's dependency
> tree) or through candidate 5. This raises candidate 5 from "one more
> streaming engine" to the only cheap way to measure the baseline's actual
> model on this box.

---

## 1. Candidate 1 — parakeet.cpp (the RRRobot baseline)

### 1.1 What RRRobot actually runs, with sources

Read from `/home/ryan/Repos/RRRobot`, recorded so the re-test is against the
real thing and not a memory of it. **No code was imported.**

| Fact | Where it is stated |
|---|---|
| Upstream repo `https://github.com/mudler/parakeet.cpp`, cloned `--recursive`, **no pinned commit** | `cortex/engines/BUILD-parakeet-cpp.md:20` |
| Built on WSL2 + conda (`cmake` + `cuda-toolkit=13.2` from conda-forge, no sudo), for **sm_120** | `cortex/engines/BUILD-parakeet-cpp.md:11-16, 23` |
| CMake flags: `-DPARAKEET_GGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120 -DPARAKEET_BUILD_CLI=ON -DPARAKEET_SHARED=ON -DCMAKE_BUILD_TYPE=Release` | `cortex/engines/BUILD-parakeet-cpp.md:23-24` |
| Verified on an RTX PRO 6000 Blackwell (sm_120); the stated reason for ggml-cuda over ONNX Runtime is that prebuilt ORT CUDA does not run on Blackwell | `cortex/engines/BUILD-parakeet-cpp.md:5-6` |
| Streaming model: `nvidia/nemotron-speech-streaming-en-0.6b`, converted from `.nemo` to f16 GGUF because it had **no published GGUF** | `cortex/engines/BUILD-parakeet-cpp.md:31-34`, `cortex/engines/convert-stt-model.sh:15`, `cortex/engines/run-stt.sh:12-17` |
| Offline rescore model: `tdt-0.6b-v3-f16.gguf`, chosen over `tdt-1.1b` (better WER, no punctuation/casing) and `tdt-0.6b-v2` (P&C, English only) | `cortex/engines/run-stt.sh:18-24` |
| TDT is offline-only in parakeet.cpp — it does **not** stream through the incremental API | `cortex/engines/BUILD-parakeet-cpp.md:42-43`, `cortex/engines/convert-stt-model.sh:5-6` |
| Wire protocol: binary PCM16LE in → `{type:partial}` per finalized words; `<EOU>` bit or a `{commit}`/`{stop}` control → `{type:final}`; `<EOB>` (backchannel) ignored | `cortex/engines/BUILD-parakeet-cpp.md:76-81`, `cortex/engines/parakeet_cpp_stt.py:4-6,183-191` |
| The engine emits a distinct **`{type:eou_hint}`** message on the model's EOU bit and does **not** treat it as the turn boundary — cortex's Silero+endpointer is the endpointer of record and sends `{commit}` | `cortex/engines/parakeet_cpp_stt.py:187-191` |
| EOU/EOB are a bitmask on `stream_feed`: `EOU_BIT, EOB_BIT = 1, 2` | `cortex/engines/parakeet_cpp_stt.py:49` |
| On `{commit}` the whole turn is re-decoded offline on the TDT model, bounded by `PARAKEET_RESCORE_TIMEOUT_S=2.5`, falling back to the streaming final on timeout | `cortex/engines/parakeet_cpp_stt.py:53-64,197-230` |
| Teardown hack: parakeet.cpp's CUDA static destructor aborts during driver shutdown, so the engine `os._exit(0)`s on SIGINT/SIGTERM | `cortex/engines/BUILD-parakeet-cpp.md:82-83` |
| The **older** CPU engine was sherpa-onnx with `parakeet-tdt-0.6b-v2-int8`, i.e. candidate 3's runtime is the stack this one replaced | `cortex/engines/requirements-parakeet.txt:2-12` |

Two of those are hypotheses on this box and are re-tested, per `CLAUDE.md`:
the sm_120 arch value (GB10 is **sm_121**, `nvidia-smi --query-gpu=compute_cap`
returns `12.1` locally) and the CUDA-destructor teardown hack.

### 1.2 Source, version, licence

- Repo: `https://github.com/mudler/parakeet.cpp`, MIT, created 2026-05-28,
  779 stars, from the LocalAI team.
  <https://api.github.com/repos/mudler/parakeet.cpp>
- Latest release **v0.5.0**, 2026-08-01, `1bfbebfaaf493866f49597cd3b7901959d395c60`.
- Master tip at scoping time: **`e75de9b6b9b688fd293aa22f7e27aa724ea286f8`**
  (2026-08-18, "mel: skip zero-weight filterbank entries in the mel projection",
  PR #64) — one commit ahead of v0.5.0, and the mel change is on the accuracy
  path, so **this is the pin used for the build**.
- Vendored ggml submodule: `e705c5fed490514458bdd2eaddc43bd098fcce9b`
  (2026-05-25), reported by the build as `ggml version 0.13.0`.
- <https://github.com/mudler/parakeet.cpp/blob/master/README.md>

### 1.3 arm64 CUDA: what is documented

- Release binaries: **Linux arm64 = `cpu` only.** CUDA bundles exist for Linux
  x64 and Windows x64 only (README "Performance" table). So the arm64 CUDA path
  is a **source build or the container**, not a download.
- The CUDA **docker image is multi-arch** (`linux/amd64` + `linux/arm64`), built
  on CUDA 13, and the README says in as many words that it "covers everything
  from Turing up through Blackwell, including GB10 / Grace-Blackwell (DGX Spark)
  on arm64" (README, Docker section). `ghcr.io/mudler/parakeet.cpp-cli:latest-cuda`,
  `ghcr.io/mudler/parakeet.cpp-server:latest-cuda`.
- Upstream's own GPU benchmark table is measured **on an NVIDIA GB10**, against
  NeMo-GPU in the `nvcr.io/nvidia/nemo` container, median 1.25x and up to 4.3x
  (README "Performance"). Batched decode reaches 10–12x at batch 16 on GB10.
  So this candidate is not a hope on this hardware; it is upstream's own box.
- Build flags per the README "CMake options" table: `PARAKEET_GGML_CUDA` (fwd
  `GGML_CUDA`), `PARAKEET_SHARED`, `PARAKEET_BUILD_CLI`, `PARAKEET_BUILD_TESTS`,
  `GGML_NATIVE=OFF` for portability.

### 1.4 Models

GGUFs come from two places now. `mudler/parakeet-cpp-gguf`
(sha `bf0af9f425fa01809cadec671b3cb672709d13e9`, CC-BY-4.0) holds the ones
parakeet.cpp validates at WER 0 vs NeMo; NVIDIA's own model repos have started
shipping `q8_0` GGUFs for NeMo-Speech.cpp.

| Role | File | Repo @ revision | Size | sha256 (LFS oid) | Licence |
|---|---|---|---|---|---|
| Cache-aware streaming 0.6B (**multilingual**, prompt-conditioned) | `nemotron-3.5-asr-streaming-0.6b-f16.gguf` | `mudler/parakeet-cpp-gguf` @ `bf0af9f4…` | 1.484 GB | `b64413c3886edf2b45eb3e757f911f1bc8020b7cf157622cd0bd0452c6d84aac` | CC-BY-4.0 (repo); model OpenMDW-1.1 |
| Streaming + **EOU/EOB events** 120M | `realtime_eou_120m-v1-f16.gguf` | `mudler/parakeet-cpp-gguf` @ `bf0af9f4…` | 266.5 MB | `d1a2b12f12b8a096a57499c9111ed13b442a2b786e17a292c168be45088f0edc` | CC-BY-4.0 (repo); model `nvidia-open-model-license` |
| Batch **TDT 0.6B**, English | `tdt-0.6b-v2-f16.gguf` | `mudler/parakeet-cpp-gguf` @ `bf0af9f4…` | 1.404 GB | `f8df7f5dc7b9ceb5cd0637a81194aab5d93022ace555ce81c8969c7a694b8f3d` | CC-BY-4.0 |
| Batch TDT 0.6B, multilingual (RRRobot's rescore choice) | `tdt-0.6b-v3-f16.gguf` | `mudler/parakeet-cpp-gguf` @ `bf0af9f4…` | 1.441 GB | `8ba47343e1e919895aca90e099150a01ed203ee0942d8ed31e27295efc5abb22` | CC-BY-4.0 |
| Cache-aware streaming 0.6B, **English** (RRRobot's streaming model) | `nemotron-speech-streaming-en-0.6b.q8_0.gguf` | `nvidia/nemotron-speech-streaming-en-0.6b` @ `ebe59e5a817142986528bbbee5dba8db7b38ed50` | 699.9 MB | `d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d` | `nvidia-open-model-license` |
| Batch TDT 0.6B v3 (NVIDIA's own GGUF) | `parakeet-tdt-0.6b-v3.q8_0.gguf` | `nvidia/parakeet-tdt-0.6b-v3` @ `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` | 714.0 MB | `e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e` | CC-BY-4.0 |

Upstream `.nemo` sources, for the record: `nvidia/nemotron-speech-streaming-en-0.6b`
`.nemo` 2.473 GB (`283638054c44f6794e74fe9af9048d78a6d9d6c058c12131856c7859a62ac9cd`);
`nvidia/parakeet-tdt-0.6b-v3` `.nemo` 2.509 GB
(`3cbdc85877e668ca7b82d0d56770eb1fac76691f55d6b97545e8d61ca588d10d`);
`nvidia/parakeet-tdt-0.6b-v2` @ `ae9ad07059c7c739ffaf932226a8fe64ae2620b0`, `.nemo` 2.472 GB,
CC-BY-4.0; `nvidia/parakeet_realtime_eou_120m-v1` @ `a7e2b4629593dce0ec19f600e00e9904353fda2d`
(552 downloads, `.nemo` only).

**Quantisation.** f16 and q8_0 are the two forms in play. The repo also
publishes q6_k / q5_k / q4_k for each model; K-quants are produced by
`parakeet-cli quantize`, not by the Python converter (README "Converting a
model"). The bake-off uses f16 for the mudler files and q8_0 for NVIDIA's,
which is the form each publisher ships as the default.

**The model-support gap.** parakeet.cpp's supported-model table and
`docs/parity.md` at `e75de9b6` list `nemotron-3.5-asr-streaming-0.6b` and
`parakeet_realtime_eou_120m-v1` as the streaming models. The English
`nemotron-speech-streaming-en-0.6b` (HF `model_type: nemotron_asr_streaming`,
24-layer cache-aware FastConformer + RNNT, vocab 1025, blank 1024,
`supported_num_lookahead_tokens [13,6,1,0]`) is **not named anywhere in that
tree** (`git ls-tree` + `docs/parity.md` grep). RRRobot converted it anyway and
reports it working, and the converter emits streaming params generically for
any `att_context_style != "regular"` checkpoint
(`scripts/convert_parakeet_to_gguf.py:216-277`). So there are three
possibilities, resolved by test, not by reading: NVIDIA's q8_0 GGUF loads
as-is; it needs conversion through `convert_parakeet_to_gguf.py`; or the arch
is unsupported in mudler's tree and only NeMo-Speech.cpp (candidate 5) runs it.

**EOU, precisely.** Only `parakeet_realtime_eou_120m-v1` has `<EOU>`=1024 and
`<EOB>`=1025 in its vocabulary (`docs/parity.md:32,45-48,438`). The C-API
surfaces them through `*eou_out` and strips them from the text; `finalize()`
deliberately does **not** fabricate an `<EOU>` NeMo would not emit
(README "Streaming (cache-aware EOU model)", `docs/parity.md:49-56`). The
0.6B nemotron streaming models are not documented as emitting one. This
matters for Part E: the learned EOU vote and the 0.6B accuracy may not be
available in the same model, which is a finding, not a failure.

**Expected memory.** Weights 0.27–1.5 GB depending on model; PR #53 ("release
host weight staging buffer after device upload") claims 47% memory saving, so
expect roughly weights + a small activation/cache working set. Well under the
~27 GiB of host memory free with both vLLM tiers up. Two contexts loaded at
once (streaming + TDT rescore, as RRRobot does) is about 2.2 GB of weights in
f16, or 1.4 GB with both NVIDIA q8_0 files.

### 1.5 Build plan and estimate

Source build, no sudo, no venv needed for inference (`uv` venv only if the
`.nemo → GGUF` conversion is required, which needs `nemo_toolkit[asr]`).
Local toolchain: gcc/g++ 13.3.0, cmake 3.28.3, nvcc 13.0.88, 20 cores.
`ninja` is **not** installed; the Makefile generator is used instead.
Estimate: clone under a minute, configure seconds, ggml-cuda compile
20–45 min at `-j16` with two other agents competing for the same cores.
Downloads about 5.6 GB. Well inside the 2 h box.

---

## 2. Candidate 2 — NeMo on arm64

- Source: `https://github.com/NVIDIA-NeMo/NeMo`. PyPI `nemo_toolkit` latest
  **3.0.0**, `requires_python >=3.10`, published as a single
  `py3-none-any` wheel plus an sdist — so the wheel itself is arch-neutral and
  the arm64 question is entirely about the dependency tree.
  <https://pypi.org/pypi/nemo_toolkit/json>
- `torch` 2.14.0 has `torch-2.14.0-cp312-cp312-manylinux_2_28_aarch64.whl`
  (454 MB), so the heaviest dependency resolves on aarch64. Whether that build
  is a CUDA 13 build and whether it runs on sm_121 is for the owning session to
  record. Recent NeMo versions on PyPI: 2.6.0rc0, 2.6.1, 2.6.2, 2.7.0, 2.7.1,
  2.7.2, 2.7.3, 3.0.0. parakeet.cpp validates parity against **NeMo 2.7.3**,
  which is the version to prefer if a pin is needed for a like-for-like WER
  comparison.
- Model card install recipe requires `apt-get install libsndfile1 ffmpeg`
  (`nvidia/nemotron-speech-streaming-en-0.6b` README, "NVIDIA NeMo"). **Neither
  `ffmpeg` nor `sox` is installed on this box** (checked locally) and there is
  no sudo, so either the container path is used or `soundfile`'s bundled
  `libsndfile` wheel has to suffice. Record the package and the error if it
  blocks — that is the brief's rule.
- Container fallback: `nvcr.io/nvidia/nemo`. Tag list queried through the
  registry with an anonymous `proxy_auth` token; **`26.08` has a `linux/arm64`
  manifest**, digest `sha256:ac012c8d5b7b72fe60ca53e2519175fa8c27966b2d2f8efe6d1ed0559aff4ba0`
  (amd64 is `sha256:d8257dd0…97b6195`). `26.06` also has arm64
  (`sha256:6ecd3aaf…037258cf`). `26.07` returned a single non-index manifest and
  should not be used. Newest numeric tags available: 26.08 / 26.08.00, 26.06,
  26.04, 26.02, 25.11, 25.09, 25.07. Docker works through CDI without sudo
  (task 02 Part G), so this path is open.
- Streaming: `examples/asr/asr_cache_aware_streaming/speech_to_text_cache_aware_streaming_infer.py`
  with `att_context_size=[70,r]`, `r ∈ {0,1,6,13}` → chunk 0.08 / 0.16 / 0.56 /
  1.12 s. Also a `PipelineBuilder` path with
  `examples/asr/conf/asr_streaming_inference/cache_aware_rnnt.yaml` giving PnC
  and ITN. Both from the model card, "Streaming Inference".
- Canary-class batch model: pick at build time; `parakeet-tdt-0.6b-v3`
  (CC-BY-4.0, 756k downloads) is the safe batch reference since it is the same
  checkpoint parakeet.cpp runs, which makes the NeMo-vs-ggml comparison
  like-for-like.
- EOU: cache-aware streaming has no endpoint event of its own. Only
  `parakeet_realtime_eou_120m-v1` carries the learned EOU token.
- Expected memory: 0.6B model in fp32/bf16 under torch, plus the torch CUDA
  context — budget 3–6 GB host, and note that this is a **third CUDA context**
  on a box where a busy second one costs the interactive turn 1.6 s of TTFT
  (`REWRITE-PLAN.md` §9).
- Build plan: `uv venv` at `/home/ryan/venvs/nemo`, `uv pip install
  "nemo_toolkit[asr]==2.7.3"`, and if resolution or `libsndfile`/`ffmpeg` blocks
  it, `sg docker -c "docker run … nvcr.io/nvidia/nemo:26.08"`. Estimate 30–60 min
  for the venv (large downloads), 20–40 min for the container pull.
  `REWRITE-PLAN.md` §9 lists "NeMo will not build on arm64" as a live risk for
  the diarizer, so the answer is recorded either way.

---

## 3. Candidate 3 — ONNX Runtime CUDA EP / sherpa-onnx

- `onnxruntime-gpu` **1.29.0**, `requires_python >=3.11`, ships
  `onnxruntime_gpu-1.29.0-cp312-cp312-manylinux_2_34_aarch64.whl` (also cp311,
  cp313, cp313t, cp314, cp314t). Its `cuda` extra pins
  `nvidia-cuda-nvrtc~=13.0`, `nvidia-cuda-runtime~=13.0`, `nvidia-cufft~=12.0`,
  `nvidia-curand~=10.0`, and the `cudnn` extra `nvidia-cudnn-cu13~=9.0` — i.e.
  **this wheel is a CUDA 13 build**, and it is the first ORT release where the
  aarch64 GPU wheel and CUDA 13 line up. `manylinux_2_34` needs glibc ≥ 2.34;
  Ubuntu 24.04 has 2.39, so that is fine.
  <https://pypi.org/pypi/onnxruntime-gpu/1.29.0/json>
- Supporting CUDA wheels for aarch64 all exist: `nvidia-cudnn-cu13` 9.25.1.1
  (`py3-none-manylinux_2_27_aarch64`), `nvidia-cublas` 13.6.1.10,
  `nvidia-cuda-runtime` 13.3.29. So no sudo and no system CUDA is required.
- **The open question is sm_121.** Nothing in the ORT release metadata states
  which `CMAKE_CUDA_ARCHITECTURES` the aarch64 CUDA build was compiled for.
  RRRobot's own note says prebuilt ORT CUDA did not run on Blackwell sm_120 and
  that is *the* reason it moved to ggml-cuda
  (`cortex/engines/BUILD-parakeet-cpp.md:5-6`) — that was an older ORT on a
  different Blackwell part, so it is a hypothesis here, not a fact. If the
  kernels are not there, the failure mode is either a load error or a silent
  PTX-JIT (slow first inference); both are worth recording, and
  `CUDA_MODULE_LOADING` / `nvidia-smi` during first inference distinguishes
  them. `REWRITE-PLAN.md` §9 pre-registers the fallback: "ONNX Runtime CUDA EP
  unusable on sm_121 → TensorRT export for the vision models; CPU for the small
  ones." Perception needs this answer regardless of what STT does.
- `sherpa-onnx` **1.13.7**: PyPI has CPU aarch64 wheels
  (`cp312-manylinux2014_aarch64`), and the k2-fsa CUDA index at
  <https://k2-fsa.github.io/sherpa/onnx/cuda.html> has
  `sherpa_onnx-1.13.7+cuda-cp312-cp312-linux_aarch64.whl` — a **prebuilt aarch64
  CUDA wheel**, which is the least-effort GPU path of the three in this row.
  This is `REWRITE-PLAN.md` §9's declared fallback runtime for STT.
- ONNX model forms, by download count on the Hub:
  `istupakov/parakeet-tdt-0.6b-v3-onnx` (49.5k), `istupakov/parakeet-tdt-0.6b-v2-onnx`
  (4.9k), `istupakov/parakeet-ctc-0.6b-onnx`, `onnx-community/parakeet-ctc-0.6b-ONNX`;
  streaming side: `onnx-community/nemotron-3.5-asr-streaming-0.6b-onnx-int4`
  (1.6k), `soniqo/Nemotron-3.5-ASR-Streaming-Multilingual-0.6B-ONNX-FP16` /
  `-INT8`, `tonythethompson/Nemotron-3.5-ASR-Streaming-0.6B-ONNX`; and for the
  EOU model, `soniqo/Parakeet-EOU-120M-ONNX-INT8`. All community exports —
  pin the revision sha and record it, none of them is an NVIDIA release.
  sherpa-onnx's own release assets (`k2-fsa/sherpa-onnx` tag `asr-models`) carry
  a first-party `sherpa-onnx-nemo-parakeet-tdt-0.6b-v2` bundle, which is what
  RRRobot's CPU engine used (`cortex/engines/requirements-parakeet.txt:10-12`)
  and is the safest ONNX artefact to start from.
- Streaming: sherpa-onnx's online recognizers stream and carry a **rule-based**
  endpointer (trailing-silence rules), which is an endpoint signal but not a
  learned EOU. Raw ORT has no streaming API; the cache tensors have to be driven
  by hand from `stream_feed.py`.
- Expected memory: 0.6B fp16 ONNX ≈ 1.2–1.3 GB, int8 ≈ 0.6 GB, plus the ORT CUDA
  EP's arena.
- Build plan: `uv venv /home/ryan/venvs/ort` (python 3.12), `uv pip install
  onnxruntime-gpu==1.29.0 "onnxruntime-gpu[cuda,cudnn]"`, then a five-line
  `get_available_providers()` + one-session smoke test to answer the sm_121
  question in the first ten minutes. Then `sherpa-onnx==1.13.7+cuda` from the
  k2-fsa index into `/home/ryan/venvs/sherpa`. Estimate 20–40 min to the sm_121
  answer; the rest is model wrangling.

---

## 4. Candidate 4 — whisper large-v3-turbo via CTranslate2 CUDA

- `ctranslate2` **4.8.2**, `requires_python >=3.9`, has
  `ctranslate2-4.8.2-cp312-cp312-manylinux_2_27_aarch64.manylinux_2_28_aarch64.whl`
  (16.9 MB) — but **it is CPU-only**. Verified locally by downloading the wheel
  and inspecting it, not by inference from its size:
  - `ctranslate2.libs/` contains exactly two shared objects,
    `libctranslate2-eda45376.so.4.8.2` (4.1 MB) and `libgomp-…so.1.0.0`. No
    `libcudart`, no `libcublas`, no `libcudnn`.
  - `readelf -d ctranslate2/_ext.cpython-312-aarch64-linux-gnu.so` lists only
    `libctranslate2`, `libstdc++`, `libm`, `libgcc_s`, `libpthread`, `libc`.
  - `strings libctranslate2-…so` contains **`This CTranslate2 package was not
    compiled with CUDA support`** and `unsupported device Device::CUDA`, and zero
    matches for `cudaMalloc|cublas|cudnn`.
  - For contrast the x86_64 wheel of the same version is 39.6 MB.
  So `Device::CUDA` will raise at runtime. **A source build is mandatory.**
- `faster-whisper` **1.2.1** is `py3-none-any` — pure Python, no arch problem;
  it inherits whatever CTranslate2 underneath it can do.
- Source build: `https://github.com/OpenNMT/CTranslate2`, `cmake -DWITH_CUDA=ON
  -DWITH_CUDNN=ON -DWITH_MKL=OFF -DOPENMP_RUNTIME=COMP
  -DCMAKE_CUDA_ARCHITECTURES=121` (or the `121a` family form ggml resolves to;
  see §6), then `pip install -e python/`. cuDNN is **not** installed
  system-wide and there is no sudo, so it comes from the
  `nvidia-cudnn-cu13` 9.25.1.1 aarch64 wheel and `CUDNN_ROOT` points into the
  venv's `nvidia/cudnn`. Budget: this is the most likely of the five to burn the
  full 2 h box, because it is a from-source CUDA build of a library that has
  never been built for this arch/toolkit combination in this project.
- Models (all CT2-converted, `model.bin` + `tokenizer.json` + `vocabulary.json`):
  `deepdml/faster-whisper-large-v3-turbo-ct2` @ `4df90f75321148c3a29a9e2351b7ddf8f5b115a8`,
  MIT, 90k downloads — the canonical turbo conversion;
  `dropbox-dash/faster-whisper-large-v3-turbo` (1.36 M downloads) as the
  higher-traffic alternate; `Systran/faster-whisper-large-v3` @
  `edaa852ec7e145841d8ffdb056a99866b5f0a478`, MIT, as the non-turbo reference.
  Quantisation is chosen at load time by faster-whisper's `compute_type`
  (`float16` / `int8_float16` / `int8`), not baked into the repo, except for
  pre-quantised repos like `Zoont/faster-whisper-large-v3-turbo-int8-ct2`.
- Streaming: **none.** Batch only. It is the offline-rescore candidate and its
  adapter reports final latency with `n/a` partials, which the brief explicitly
  allows (Part B).
- EOU: none.
- Expected memory: large-v3-turbo is 809 M parameters; ≈1.6 GB at float16,
  ≈0.9 GB at int8_float16.

---

## 5. Candidate 5 — NVIDIA `NeMo-Speech.cpp`

**The pick**, and the justification is that it is the only additional candidate
that is simultaneously (a) first-party NVIDIA, (b) has a **published
aarch64 + CUDA 13 binary**, (c) streams, and (d) runs the *exact* checkpoints
the baseline runs, so it is a runtime-for-runtime comparison against candidate 1
with the model held constant. It also directly answers a `REWRITE-PLAN.md` §6.2
open item beyond STT: it ships **streaming Sortformer 4-speaker diarization**,
the diarizer the plan lists as a nice-to-have that NeMo-on-arm64 may block.

- Repo: `https://github.com/NVIDIA/NeMo-Speech.cpp`, **Apache-2.0**, created
  2026-07-15, 95 stars. Sole tag **v0.1.0** = `4f9676226f667d14608487df744f375db87127f8`
  (2026-08-19). Main tip `69d7fd46b253043ed6649bf35d68407448912a8e` (2026-09-03,
  "CI: Build & Test on Linux/Windows/Mac", PR #25). ggml-based, "NVIDIA's
  official local speech inference solution, with day-0 support for our latest
  speech models".
- **Prebuilt, no build needed:**
  `nemo-speech-0.1.0-linux-aarch64-cuda13.tar.gz`, 69.5 MB, sha256
  `53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3`.
  Also `-cuda12` (47.0 MB), `-vulkan` (17.7 MB), `-cpu` (4.3 MB).
  <https://github.com/NVIDIA/NeMo-Speech.cpp/releases/tag/v0.1.0>
- Models supported (README "Models and applications"): Nemotron 3.5 ASR
  Streaming 0.6B, **Nemotron Speech Streaming 0.6B (English)** — the RRRobot
  model, which mudler's tree does not list — Parakeet TDT 0.6B v3, Parakeet CTC
  1.1B, and `diar_streaming_sortformer_4spk-v2`. Model files are the `q8_0`
  GGUFs in NVIDIA's own Hub repos, listed in §1.4; `nemo-speech pull nemotron-en`
  fetches and SHA-256-verifies them.
- Streaming: `nemo-speech transcribe file.wav --stream` feeds a WAV through the
  streaming recognizer in **160 ms input chunks**; `--live` uses the same
  recognizer on a live device; the file pass is "a stateful streaming pass … by
  default". **Offline-only models such as Parakeet TDT reject `--stream` and
  `--live`** (`docs/cli.md:57-65,172-176`) — the same offline/streaming split as
  candidate 1, which keeps the two-engine adapter shape identical.
- EOU: `docs/cli.md` describes flush-on-stop and a final transcript but does not
  document a separate endpoint event. To be measured, not assumed.
- Source build, if the tarball is not used: CMake ≥ 3.26 (have 3.28.3), **Ninja
  (not installed here)**, C++17 (have gcc 13.3.0), and **SentencePiece
  development files**. Ubuntu instructions are `sudo apt-get install …
  libsentencepiece-dev` (`docs/build.md:28-29`) — **not available without sudo**,
  but the repo ships `scripts/build_sentencepiece_static.sh` as the sudo-free
  route (`docs/build.md:197-201`). Presets: `scripts/configure.sh cuda-asr` /
  `cuda-speech` / `cuda-server` / `cuda-full`; CUDA presets apply pinned ggml
  patches from `ggml-patches/`, and a manual configure must pass
  `-DGGML_CUDA=ON -DNEMO_SPEECH_GGML_PATCHED=OFF` against stock ggml
  (`docs/build.md:84-85,127-134`). Both CUDA 12 and 13 are supported and
  `CMAKE_CUDA_ARCHITECTURES` is called out as the knob for non-native GPUs
  (`docs/build.md:18,60-62`). `ninja` comes from a PyPI wheel in a `uv` venv, no
  sudo.
- Build plan: **download the aarch64-cuda13 tarball first** (2 min, verify the
  sha256), and treat the source build as the fallback. Estimate 15 min to a
  first transcript; the whole candidate should fit in well under an hour.
- Expected memory: same GGUFs as candidate 1, 0.7–1.5 GB of weights.

**The ones rejected, and why.** *Moonshine* (Useful Sensors) is genuinely
low-latency and small, but it is a variable-length **batch** encoder-decoder with
no cache-aware streaming state and no EOU, so it competes with candidate 4's
role, not with the baseline's, and the brief allows only one extra.
*Kyutai / Moshi STT* streams natively and is the most interesting research
alternative, but its documented deployment is a Rust/PyTorch server with no
published aarch64 CUDA artefact, so it would consume the whole 2 h box on a
build with no arm64 evidence behind it. *whisper-streaming / WhisperLive*
variants are a chunking wrapper over a batch model — the latency they report is
the wrapper's policy, not an engine property, and they would inherit candidate
4's CTranslate2 problem underneath. NeMo-Speech.cpp beats all three on the one
axis that decides this task: a documented, published arm64 CUDA path.

---

## 6. Local facts this note relies on

Recorded here because the rest of the document is network metadata and these
four are not. Full versions go to `bench/04/logs/versions.txt`.

```
$ nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv
NVIDIA GB10, 580.173.02, 12.1
$ gcc --version | head -1        -> gcc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0
$ cmake --version | head -1      -> cmake version 3.28.3
$ /usr/local/cuda/bin/nvcc --version | tail -2
Cuda compilation tools, release 13.0, V13.0.88
$ nproc                          -> 20
$ free -h | head -2              -> total 121Gi, available 28Gi (both vLLM tiers up)
$ which ffmpeg sox ninja         -> (all absent)
$ dpkg -l | grep sentencepiece   -> (absent)
$ df -h /home/ryan               -> 736G available
```

**sm_121 and the CUDA architecture flag.** GB10's compute capability is
**12.1**, not the 12.0 RRRobot built for. Passing
`-DCMAKE_CUDA_ARCHITECTURES=121` to parakeet.cpp is accepted and ggml rewrites
it to the family form itself:

```
-- Replacing 121 in CMAKE_CUDA_ARCHITECTURES with 121a
-- Replacing 121-real in CMAKE_CUDA_ARCHITECTURES_NATIVE with 121a-real
-- Using CMAKE_CUDA_ARCHITECTURES=121a CMAKE_CUDA_ARCHITECTURES_NATIVE=121a-real
```

`121a` is the architecture-specific ("family") form CUDA 13 wants for
Blackwell-with-accelerated-features. Candidates 2–5 should expect the same
rewrite where ggml is the backend, and should pass `121` (letting the build
system pick the suffix) rather than hand-writing `sm_121a`, unless the build
system does not do the rewrite — CTranslate2 does not, so candidate 4 should
try plain `121` first and record what nvcc says.

**Missing system packages, for the record** (the brief's rule: record the
package and the error, then stop that candidate's path):

| Package | Needed by | Consequence without sudo |
|---|---|---|
| `ffmpeg` / `sox` | Part A corpus conversion; NeMo's model-card install line | Part A uses the stdlib WAV converter the brief allows |
| `libsndfile1` | NeMo audio IO | `soundfile`'s wheel bundles its own libsndfile; try that before declaring it blocked |
| `libsentencepiece-dev` | NeMo-Speech.cpp source build | Use the prebuilt tarball, or `scripts/build_sentencepiece_static.sh` |
| `ninja-build` | NeMo-Speech.cpp presets | `uv pip install ninja` in a venv |

Nothing above has been attempted with `sudo`, and nothing will be.

---

## 7. What the candidate-1 build then measured (added 06:20, after the fact)

This section is the only part of this file that is a measurement on this box.
It is here because it changes three of the scoping answers above, and the
scoping document is where the next session looks first. The full record is
`bench/04/engines/parakeet_cpp/BUILD.md`.

**Candidate 1 passed.** Pinned `e75de9b6b9b688fd293aa22f7e27aa724ea286f8`,
`cmake -DCMAKE_BUILD_TYPE=Release -DPARAKEET_GGML_CUDA=ON
-DCMAKE_CUDA_ARCHITECTURES=121 -DPARAKEET_BUILD_CLI=ON -DPARAKEET_SHARED=ON`,
`cmake --build build -j16` → **2 min 4 s wall, 0 warnings**, gcc 13.3.0 +
nvcc 13.0.88. ggml rewrote `121` to **`121a`** by itself. Streaming and batch
both run on CUDA0 on the GB10.

Three corrections to what is written above:

1. **§0 row 1, §1.4 — the GGUF dialect split is real and it bites.** Both of
   NVIDIA's `q8_0` GGUFs fail to load in mudler's runtime
   (`failed to load …`, and `parakeet_capi_load` returns NULL with an *empty*
   last-error string). Reading the GGUF headers with a stdlib parser shows
   why: NVIDIA writes `general.architecture=asr` + `asr.encoder.*` +
   `asr.rnnt.*` + `asr.tokenizer.type=sentencepiece_bpe`; mudler writes
   `parakeet.arch` + `parakeet.encoder.*`
   (`scripts/convert_parakeet_to_gguf.py:180,216-277`). The three
   `mudler/parakeet-cpp-gguf` files all load. So: **NVIDIA's GGUFs are
   NeMo-Speech.cpp artefacts** and the two runtimes do not share models,
   only a container format.
2. **§0 row 1, the EOU column — narrower than the docs imply.** Only
   `parakeet_realtime_eou_120m-v1` emits one (vocab 1026, `<EOU>`=1024). The
   0.6B streaming models have vocab 13087 / 1025 and cannot. Further, the
   event does **not** arrive on `stream_feed`'s `*eou_out` bitmask during the
   feed loop; it arrives on the typed queue drained after
   `parakeet_capi_stream_finalize`, and its `frame` / `time_sec` fields come
   back **zero** there. The engine reports *that* an EOU happened, not
   *when*. On LibriSpeech (no trailing silence) EOU latency after end of
   speech measured 0.008 / 0.008 / 0.038 s on three clips, which is a
   property of the corpus, not of the model; Part F's recordings are the ones
   that will actually test it.
3. **§0 row 1, "arm64 CUDA path documented?" — documented and now true, with
   one hole.** `parakeet-cli --stream` **segfaults on CUDA** in
   `pk::MelKernel::MelKernel` via `pk::run_stream_over_pcm`, for both
   streaming models; the same CLI streams fine on `PARAKEET_DEVICE=cpu`, the
   CLI's offline `transcribe` works on CUDA, and the **C-API streaming path
   works on CUDA**. The adapter uses the C-API (as RRRobot's engine does), so
   this is not a blocker, but anyone reaching for the CLI to reproduce a
   streaming number will hit it. Details and backtrace: BUILD.md §5.1.

Numbers other candidates should compare against (single 10.555 s clip, both
vLLM tiers up, two other agents active):

| | load | GPU (`nvidia-smi`, this process) | stream/batch wall | RTF |
|---|---|---|---|---|
| `realtime_eou_120m-v1-f16` streaming | 0.354 s | 424 MiB | 1.827 s | 0.173 |
| `nemotron-3.5-asr-streaming-0.6b-f16` streaming | 0.978 s | 1,585 MiB | 1.505 s | 0.143 |
| `tdt-0.6b-v2-f16` batch | 0.960 s | 1,509 MiB | 0.254 s | 0.024 |

And one thing every candidate on this box needs to know, which nothing in the
scoping predicted:

> **An extra CUDA context can fail to *start*.** Six of the smoke runs died
> with `CUDA error: out of memory / current device: 0, in function
> ggml_cuda_init at ggml-cuda.cu:308 / cudaSetDevice(id)` — before a single
> weight was allocated — while `free -h` still showed 33 GiB available and a
> parallel session held 57.9 GB on the device. Each succeeded on retry within
> a minute (a fourth context, candidate 2's Canary pass, was also open).
> GB10's memory is unified, so context creation competes with the
> vLLM tiers and with every other engine for one pool. Any full pass should
> confirm the engine came up before it trusts a timing, and Part D should
> expect this as the failure mode rather than graceful degradation.

Two scoping claims that the build **confirmed** rather than changed:
`CMAKE_CUDA_ARCHITECTURES=121` is the right thing to pass (§6 — ggml produces
`121a` from it, and nvcc 13.0.88 emits no unsupported-architecture warning at
all), and the teardown abort RRRobot documented on the workstation reproduces
here verbatim (`ggml_backend_cuda_buffer_free_buffer` → `ggml_abort` inside
`__run_exit_handlers`, exit 134, after all work is done).

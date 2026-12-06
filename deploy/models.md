# Model and image manifest for gx10-1

What each `deploy/*.service` unit serves: the exact repo, the pinned revision,
the file hashes where a task recorded them, the runtime it runs in, the port it
answers on, and what it costs in memory. Every value here is copied from a
`bench/NN/` record or a `docs/results/NN-*.md` file and is cited to it.

**Nothing in this file was measured by writing it.** Where a task never
recorded a hash or a licence, the cell says **not recorded (task NN)** rather
than a value. Those cells are open items, not defaults; no hash was computed
and none was inferred. **Task 07 closed the one exception**: the 22 GB Tier A
and 8.8 GB Tier B weight files, which tasks 01-04 never hashed, were hashed on
2026-09-06 over the actual files the units load. Those cells now carry values
and say so. Everything else that says "not recorded" still means it.

**All five units in `deploy/` are TESTED as of 2026-09-06** (tier-a, tier-b, tts: task 07 Part A; stt, brain: task 09 Part B —
`bench/07/logs/partA.md`). They were installed as user units under linger,
started for real, and all three reached `/health` 200 from a single cold
`systemctl --user start` in 310 s. Tier A and Tier B needed no edit; the TTS
unit needed two, both recorded as diffs against the committed draft in
`bench/07/logs/partA/unit-diffs/`. Each unit's header now carries its own
`TESTED 2026-09-06` block with its cold-start number and log path — read it
before installing.

**Since 2026-09-06 all three are `enabled`, and all three log outside the repo**
(`bench/07/logs/partA/40-enable-and-logging.md`). `systemctl --user enable
tier-a-vllm tier-b-vllm tts-qwen3-vc` created the three `default.target.wants`
symlinks, so under linger the chain comes up at boot in the order its barriers
enforce — that has been tested from `systemctl --user start`, never yet from an
actual boot. And `StandardOutput=`/`StandardError=` on every unit is now
`append:%h/.local/state/hexapod/log/<unit>.log`: Tier A and Tier B used to
append into `bench/01/logs/` and `bench/02/logs/`, which are task 01's and task
02's measurement records, and the TTS unit used to go to the journal. **The
directory must exist before a unit starts** — systemd opens the log file before
the first `ExecStartPre`, so the `mkdir` each unit now carries cannot create it;
if it is ever deleted, `mkdir -p ~/.local/state/hexapod/log` once.

One thing that blocks is still open and is in that record: the cold start has
**not** been measured with the network down (`nmcli` refuses without privilege).

Start order is **tier-a-vllm → tier-b-vllm → tts-qwen3-vc → stt-nemo-speech →
brain**, each gated on the previous one's `/health`; stop order is the reverse.
The last two were added in **task 09 Part B** (`bench/09/partB/`); the first
three are task 07's. The reason is in all three
unit headers: GB10 is a unified-memory part, vLLM sizes its KV pool against
whatever the box holds at profile time, and task 02 Part B killed Tier B by
starting it beside a still-loading Tier A.

## The table

| # | Engine / unit | Model repo | Revision | Files + sha256 | Size | Licence | Runtime / image (digest) | Port | Memory | Source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Tier A LLM** — `deploy/tier-a-vllm.service`, served name `tier-a` | `unsloth/Qwen3.8-27B-NVFP4` | `57926baca9a82b4d6906b43f2750d55315f5b10f` | `model.safetensors`, 22,568,192,096 B — sha256 **`c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05`**; `model_mtp.safetensors`, 849,400,392 B — sha256 **`1d8268aa85ace093a561e3e7b63b9d390dac1cd55a90cd55b5ec509c3c9da9fe`** — computed in **task 07** over the files the unit loads (`deploy/models.lock`, `bench/07/logs/partC.md`) | **22 GB** on disk, `~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4` | **not recorded (task 01)** | vLLM **0.28.0**, PyPI aarch64 wheel, native venv `/home/ryan/venvs/vllm`; torch **2.13.0+cu130**, transformers 5.16.1, Python 3.12.14 (uv). **No container.** | `127.0.0.1:8000` | `--gpu-memory-utilization` **0.50** = 60.81 GiB of the 121.63 GiB unified pool; measured 22-26 GiB weights + non-torch, KV pool **33.14-33.37 GiB / 944,810-951,637 tok / 14.4-14.5x**; ready in **201 s** warm | `bench/01/vllm/ladder.md`; `docs/results/01-gx10-baseline-and-tier-a.md`; 0.50 from `docs/results/02-…` Part A; no-speculator from `docs/results/04-stt-bakeoff.md` + `bench/04/logs/tier-a-restart-step7-nospec.txt` |
| 2 | **Tier B LLM** — `deploy/tier-b-vllm.service`, served name `tier-b` | `Qwen/Qwen3.5-4B` | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` | `model.safetensors-00001-of-00002.safetensors`, 5,329,398,688 B — sha256 **`26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61`**; `model.safetensors-00002-of-00002.safetensors`, 3,990,429,408 B — sha256 **`cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188`** — computed in **task 07** over the files the unit loads (`deploy/models.lock`, `bench/07/logs/partC.md`) | **8.8 GB** on disk (HF reports 9.32 GB of BF16 weights), `~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B` | **not recorded (task 02)** | vLLM **0.28.0**, the **same venv as Tier A** (`/home/ryan/venvs/vllm`), no second venv; torch 2.13.0+cu130. **No container.** | `127.0.0.1:8004` | `--gpu-memory-utilization` **0.20** = 24.33 GiB; measured 11.1-11.3 GiB weights + non-torch, KV pool **11.31-11.90 GiB / 302,672-318,194 tok / 18.5-19.4x**; ready 181 s cold, ~100 s warm | `bench/02/vllm-b/ladder.md`; `docs/results/02-tier-b-and-floor-deadline.md` |
| 2b | **Tier B LLM successor** (task 102, not yet swapped) — `deploy/gx10-2/tier-b-qwen36-a3b.service`, served name `tier-b` | `unsloth/Qwen3.6-35B-A3B-NVFP4` | `739af1e7aac320af1682ed1e0cce369af4c5265d` | 18 files, 26.5 GB | runs on the `vllm/vllm-openai:qwen38-flash-next` image (vLLM `v0.1.dev20073+g8e685d198`), NOT the venv; the row above is the way back |
| 3 | **TTS voice clone** — `deploy/tts-qwen3-vc.service`, container `qwen3-tts-vc` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | `fd4b254389122332181a7c3db7f27e918eec64e3` | `model.safetensors`, 3,857,413,744 B — sha256 **`38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`** | **4,544,229,700 B = 4.23 GiB** on disk | **apache-2.0** (model-card front matter, `license: apache-2.0`, no `extra_gated_*`, no non-commercial clause) | **Local image** `faster-qwen3-tts-dgx-spark:local-u026`, image id **`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`**, 8,325,377,311 B = 7.75 GiB, `linux/arm64`. Packaging `mARTin-B78/dgx-spark-faster-qwen3-tts` @ **`4eafdc338bc4b5f9115d87edddc79060862bf5ef`** (MIT), upstream **pinned `--build-arg FASTER_QWEN3_TTS_REF=0.2.6`** = `5ae964a39fadec39141db779f5c5e4768ddd2b22`. Base `nvidia/cuda:13.0.2-base-ubuntu24.04` @ `sha256:2ab6381d970b211fb93853796dc6707eb8a72575a375c422b17cf4d8b2641701`. In-image: torch **2.14.0+cu130**, transformers 4.57.6, qwen-tts 0.1.1, Python 3.12.3. GPU over **CDI** (`--device nvidia.com/gpu=all`) | `127.0.0.1:8013` → container 8000 | **Footprint, not a fraction** (this engine takes no memory-utilisation flag): GPU **5.47 GiB** after boot+warmup, **6.00 GiB** after a 40-item pass — **plan on 6.0 GiB**. Host RSS/peak 2.71/4.57 GiB, `docker stats` 3.38→3.78 GiB. `MemFree` 29.34→12.19 GiB across start; **+8.97 GiB** released on stop. **Ready in 34 s cold** | `bench/06/engines/qwen3_tts_fq2/BUILD.md`; `docs/results/06-tts-two-experiments.md` Part B; `bench/06/runs/TABLE.md`; row hashes from `bench/05/engines/qwen3_tts/BUILD.md` |
| 3b | *(same unit — see note)* `Qwen/Qwen3-TTS-Tokenizer-12Hz` | `7dd38ad4e9bad454aae9cd937d0cd577604fe229` | `model.safetensors`, 682,293,092 B — sha256 **`836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258`** | **682,300,739 B = 651 MiB** on disk | **apache-2.0** (same card metadata as the base repo) | *see row 3* | *n/a* | *n/a* | `bench/05/engines/qwen3_tts/BUILD.md` §"model + tokeniser download"; revisions from `bench/05/scoping.md` §5.4, both resolved unchanged at download |
| 4 | **STT** — `deploy/stt-nemo-speech.service`, the cache-aware streaming English recogniser | `nvidia/nemotron-speech-streaming-en-0.6b` | `ebe59e5a817142986528bbbee5dba8db7b38ed50` | `nemotron-speech-streaming-en-0.6b.q8_0.gguf`, 699,872,960 B — sha256 **`d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d`** — recorded in **task 04** (`bench/04/engines/nemo_speech/BUILD.md` §2, verified by `nemo-speech pull` and again by `sha256sum`), re-verified in task 09 | **699,872,960 B = 667 MiB** on disk, `/home/ryan/build/nemo-speech/models/nvidia/nemotron-speech-streaming-en-0.6b/<rev>/` | **NVIDIA Open Model License** — `nemo-speech pull` prints it and its URL before downloading (`BUILD.md` §1.4, §2) | **NeMo-Speech.cpp 0.1.0**, NVIDIA's prebuilt `linux-aarch64-cuda13` release, tag `v0.1.0` = `4f9676226f667d14608487df744f375db87127f8`, tarball sha256 **`53215f745c3bb3381012c5240fd2c5c063f9a38ab5edd09ad55d05bf967f9bc3`** (69,485,227 B), install dir `/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13`. **No build, no venv, no container, no cuDNN**; every library but glibc, libgomp's host pieces and the driver's `libcuda.so.1` comes out of the tarball through `RUNPATH=$ORIGIN:$ORIGIN/../lib`. See row 4b for the locked file list | `10.0.0.45:18801`, HTTP + WebSocket `/v1/realtime` (**corrected 2026-10-08, task 147 Part A**: this cell read `127.0.0.1:18801`, which was never the service's bind address but `gateway_voice/stt.py:128`'s `DEFAULT_STT_URL` — a CODE DEFAULT, correct only for a consumer on this box, and the brain is on gx10-1. `ss -ltn` reads `10.0.0.45:18801` at 06:16Z, which is what the unit binds from `${HEXAPOD_BIND_ADDR}` after Part A moved speech onto the LAN. **The loopback default is the same shape as the second-pass fault gx10-1 found live** — a default that IS the configuration when the env key is absent everywhere — so whether `BRAIN_VOICE_STT_URL` is set in gx10-1's `brain.env` is gx10-1's to read, not inferable from here; STT demonstrably works, so it is presumed set, and presumed is not read) | **Footprint, not a fraction** (no memory-utilisation flag): **1,094 MiB** on the device under systemd (`bench/09/partB/`; the hand-started smoke measured 1,134 MiB) beside Tier A, Tier B and the TTS container — within a few MiB of the 1,096 MiB task 04 §5.4 measured through the C ABI. Host cost below `free -h`'s resolution; `MemFree` 12.98 → 14.28 GiB on stop. **Ready in 2 s** from `systemctl --user start` with the chain up (the hand-started smoke took 12 s) | `bench/04/engines/nemo_speech/BUILD.md`; `docs/results/04-stt-bakeoff.md` Part E; `bench/09/partB/` |
| 4b | *(same unit — the runtime, not a model)* NeMo-Speech.cpp 0.1.0 install tree | tag `v0.1.0` = `4f9676226f667d14608487df744f375db87127f8` | 18 regular files locked under label `stt-runtime`: `bin/nemo-speech` **`82a7178c2370995b57e9ced2cf8456d4ad6e48f68934839d844c1d4b95a11bbc`** (1,544,248 B); `lib/libnemo_speech_asr.so` **`41631b200b276079603e9b29e83edfe09832e5957a5220b7bf70af9f5d2bcfed`**; `lib/libnemo_speech_asr_c.so.1` **`7b33ebf0c8feb5679ba727b22f980bb7afb0b703f55736c6b06cb9f1eed802f6`** (the C ABI task 04 bound); `lib/libggml-cuda.so.0.12.0` **`748470b6102bf869f2c174e9448d54f90d1ddd8caff35dbfd16c4a5c83dfbbf7`** (76,971,360 B, 92 % of the tree); `lib/libggml.so.0.12.0` **`b778f1b5fbfaf058952bde320122cd1b1cd9f2684b7338bc16428418138739fa`**; `lib/libggml-base.so.0.12.0` **`d516ea892cf6789f20bb93e3ac786ea64dbde8adcf0f077b5ab5b61f3ae2a708`**; `lib/libggml-cpu.so.0.12.0` **`b583dcd413982b27c96f45637389a524f8fb0cc84af81b54b716a1f70736fb9c`**; `lib/libllama.so.0.0.0` **`82625ba39c005f946f29fe264cf60c65f2e367e981789f2a9df937de32599a75`**; `lib/libcudart.so.13` **`edad5240df2253b1ea17b66cce62c9fe76110c86a921a78e9996e4f17cd56afc`**; `lib/libcublas.so.13` **`4573eddb260690362ac6db6ac9694e706a0b5805aab1ac13929907787151ff50`** (NVIDIA's cuBLAS *shim*, not cuBLAS — `BUILD.md` §1.2); `lib/libnemo_speech_tts.so.1` **`9f208a786b12236c5d7183461f566f5d8bca6ecbcbc929b26a11fa11aa20d51b`**; `lib/libnemo_speech_nmt.so` **`986f85e0c50e5c781d1ee48c0615e9ff2a42e9cae4a433145bbafcd188780ec5`**; `lib/libnemo_speech_nmt_c.so.1` **`c90d39569d73cd6479fef64e0527825d1efa20b5a51bffe52afbfe11454b89ab`**; `lib/libstdc++.so.6` **`d5106b70d2682294dee634486749ee06cf24ac830190996dcab95a246ebc152b`**; `lib/libgcc_s.so.1` **`42e40b1edf78999d41d763cb169c70b563e8b5dbc665e072380f96832ad4a407`**; `lib/libgomp.so.1` **`77ecc1d6ec640f5c148cc18cdc2dd399346dff100e6f0b3bb7673176e60e7771`**; `lib/libatomic.so.1` **`7107aedf71161e1f80e26d1868a3172ede38fbb468208e594cc09e1ee276e4cd`**; `share/nemo-speech/model-index.json` **`97c5528753dfc54aaf42a6ed71ffa3a3761c7525c9f93498802ec8d448662d91`** (7,197 B, the pinned repo/revision/sha index `pull` reads) — all computed in **task 09** | **87 MB** on disk, 68 files in the tree | **Apache-2.0** (`share/licenses/nemo-speech/LICENSE`); third-party notices cover ggml (MIT), llama.cpp (MIT), sentencepiece, **cpp-httplib (MIT)** — which is the HTTP/WebSocket server this unit runs — miniaudio, the CUDA runtime redistributable and the GCC runtime | *see row 4* | *n/a* | *n/a* | `bench/04/engines/nemo_speech/BUILD.md` §1; hashes computed 2026-09-06 in task 09 |
| 4c | **STT second pass** (task 108, Ryan 2026-09-25: "Let's build and enable the second-pass transcriber") — `deploy/gx10-2/stt-second-pass.service`, served name `parakeet-tdt` | `nvidia/parakeet-tdt-0.6b-v3` | `541d1f99c6b0c3cd0b11a95167540bb8edefd82b` | `parakeet-tdt-0.6b-v3.q8_0.gguf`, 713,975,456 B — sha256 **`e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e`** — recorded in **task 04** §2 | **713,975,456 B = 681 MiB** on disk; **~1.1 GiB resident** beside a serving Tier B (`MemAvailable` 56.1 → 55.0 GiB, steady over seven restarts, results 103 stage 1(a)) | **CC-BY-4.0** | *see row 4 — same NeMo-Speech.cpp 0.1.0 binary and tarball* | `10.0.0.45:18804`, HTTP `/v1/audio/transcriptions` (**corrected 2026-10-08, task 147**: this cell read `192.168.200.2:18804`, the 200G fabric's /30, until Ryan removed that cable on 2026-10-07/08 and the /30 ceased to exist; `10.0.0.45:18804` answered 401 from gx10-1 at 03:46:09Z — up and authenticated); `/health` unauthenticated, `/v1/models` keyed | **Warm per utterance at gx10-1's own turn lengths** (n=3,104): p50 (32 c) 17 ms, p95 (187 c) 37 ms, p99 (575 c) 97 ms, max (789 c) 116 ms; cold 180 ms at max. Restart after SIGTERM measured 6.6 s | `bench/04/engines/nemo_speech/BUILD.md` §2, §5.2; `docs/results/103-stt-quality.md` stage 1; `docs/results/108-second-pass-stt.md` |
| 4d | **STT second pass, English only** (brief 710b, Ryan 2026-11-30: "Swap the second listen for the english-only version") — `deploy/gx10-2/stt-second-pass.service.d/710b-parakeet-v2.conf`, a drop-in on row 4c's unit that changes the model path only; NOT LIVE until the parent installs it | `nvidia/parakeet-tdt-0.6b-v2` | `c00e38779b028d48624b08ab3d9909952db43901` | checkpoint `parakeet-tdt-0.6b-v2.nemo`, 2,472,222,720 B — sha256 **`d99e39955c9d3d0350d8fb7c75e40c64a2b2eaeb003883d7c941fd2e8747b28c`** (= the repo's LFS oid); converted `parakeet-tdt-0.6b-v2.q8_0.gguf`, 700,133,856 B — sha256 **`e53065aca673ccb72a0c3c31383512efa59e4d7c28a20a813f397aa44ac3a1ec`**. No GGUF is published and the release's model index has no v2, so: NeMo-Speech.cpp's own `convert_model.py` at tag `v0.1.0` (`4f9676226f66`), its `requirements.txt` (torch 2.6.0+cpu) in a venv off the tree, `python convert_model.py nvidia/parakeet-tdt-0.6b-v2 --revision c00e3877… --outfile parakeet-tdt-0.6b-v2.q8_0.gguf` (defaults: q8_0, block layout). Same tensor set, shapes (bar the 1,025-token vocab) and Q8_0/F16/F32 tally as row 4c's GGUF; `nemo-speech model info` reads `runtime_compatible: true`, served id `parakeet-tdt-0.6b-v2.q8_0` | **700,133,856 B = 668 MiB** on disk, beside v3's (kept) | **CC-BY-4.0** | *same NeMo-Speech.cpp 0.1.0 binary as rows 4 and 4c* | `192.168.88.3:18804` once switched (row 4c's port) | Bench 710b, 1,000 onset-ring clips, both models on 127.0.0.1 bench ports beside a busy GPU: v2 p50 64 ms, p99 163-171 ms, max 245 ms, 1,000/1,000 inside 250 ms; v3 alongside p50 66 ms, max 212-307 ms | `bench/710b/README.md`; `docs/tasks/710b-the-second-listen-is-english-only.md` |
| 5 | **Voice-gateway VAD** — `deploy/brain.service`, the Silero v5 speech detector the gateway runs on the up-path | *(no HF repo — extracted from PyPI `silero_vad` **5.1.2**)* | wheel `silero_vad-5.1.2-py3-none-any.whl`, sha256 **`93b41953d7774b165407fda6b533c119c5803864e367d5034dc626c82cfdf661`** | `silero_vad.onnx`, 2,327,524 B — sha256 **`2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f`** — computed in **task 09** (`docs/results/09-voice-gateway-and-robot-deploy.md` Part C), re-verified when this row was added | **2,327,524 B = 2.22 MiB** on disk, `/home/ryan/build/silero-vad/` | **MIT** (silero-vad, `snakers4/silero-vad`) | **CPU `onnxruntime` 1.29.0**, the aarch64 PyPI wheel in the brain's own venv (`brain/pyproject.toml`), 1 intra-op thread. **No torch**: the `silero-vad` package hard-depends on `torch>=1.12` and `torchaudio>=0.12`, so only the model file was taken out of its wheel — see the note below | *n/a* (in-process, inside `brain.service`) | Host only; one ONNX session, `input:[1,576]` / `state:[2,1,128]` / `sr` int64. No device memory | `docs/results/09-voice-gateway-and-robot-deploy.md` Part C, "Dependencies added"; `docs/rules/voice-gateway.md` §3; `brain/src/brain/gateway_voice/vad.py` |
| 6 | **Recall embedder** — `deploy/brain.service`, the sentence embedder the brain's recall path runs in process | `BAAI/bge-small-en-v1.5` | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` | the repo's own **`onnx/model.onnx`**, 133,093,490 B — sha256 **`828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35`** (equal to the LFS oid the Hub reports for this revision, so the download is verified against the Hub's own record); `tokenizer.json`, 711,396 B — **`d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66`**; `config.json`, 743 B — **`094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750`**; `tokenizer_config.json`, 366 B — **`9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3`**; `special_tokens_map.json`, 125 B — **`b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3`**; `1_Pooling/config.json`, 190 B — **`d1caf60c96f5fba2157c0c26b76d80818fad6cf0b8eb5e73ec372ff9818eba5c`** — all six computed in **task 11 Part C** (`bench/11/partC/MODELS-NOTE.md`) | **133,806,692 B = 128 MiB** on disk, `~/.cache/huggingface/hub/models--BAAI--bge-small-en-v1.5` — six files, no torch weights and no `vocab.txt` | **MIT** (the repo's `license: mit` card tag) | **CPU `onnxruntime` 1.29.0**, the aarch64 PyPI wheel already in the brain's own venv, 2 intra-op / 1 inter-op thread, plus `tokenizers` 0.23.2 for the WordPiece. **No torch, no sentence-transformers, no optimum, no ONNX export**: the repo ships its own `onnx/model.onnx`. Loaded **in the brain process** by `brain.gateway.embed.BgeSmallEmbedder` and reached through `ModelGateway.embed`, whose `ledger` rows carry `tier` = the literal `embed` | *n/a* (in-process, inside `brain.service`; no unit, no port) | Host only, **no device memory**. Loads in **171–187 ms** once at brain start; **~5.8 ms p50 / 6.2 ms p95** per spoken-length query. CLS pooling then L2 normalise, 384 floats, which is exactly what the store's `embeddings` table declares (`FLOAT[384] distance_metric=cosine`) | `docs/results/11-brain-slice-2.md` Part C; `bench/11/partC/MODELS-NOTE.md`; `bench/11/partC/recall-timing.txt` |
| 7 | **Object detector, class list as a graph input** (brief 702b, Ryan 2026-11-30: "For the objects, le'ts swap to a new model. License is fine.") — `deploy/perception.service`, `perception/detect_objects.py` `TPE_MODEL`; NOT LIVE until 702b's FULL landing restarts perception. The old graph (`~/models/hexapod/31/yolo_world_v2s_640.*`, task 31) is kept and is `PERCEPTION_OBJECT_MODEL=yolo_world_v2s_640` back | ultralytics assets `v8.4.0`: `yoloe-26s-seg.pt` (detector), `mobileclip2_b.ts` (text encoder) | assets tag `v8.4.0` (702's download) | sources: `yoloe-26s-seg.pt` sha256 **`48f24206bc8680d60cbbfa296b0140da849669b9515058b72f5a945142df0654`**; `mobileclip2_b.ts` sha256 **`35d7f213e4d75f38514e4656ad3cb91158bd33e3805d8ac349f23b186f66982f`**. Built offline on gx10-1 by `python -m perception.object_plans export|build|seed` in 702's bench venv (ultralytics 8.4.223, torch 2.14.0+cu130, TensorRT 11.3.0.99), `nice -n 19`, into `~/models/hexapod/702b/`: `yoloe26s_tpe160.onnx` 48,810,850 B **`addde2a2327821dc71773eb78ce956b85fa8eb4a0a7d2b5191dec3e395c210d1`**; `yoloe26s_tpe160.plan` 51,050,100 B **`f79893555f8de0a3699e9e0a5a3475ab075df0c8e2af8efbe8dc8e717e29abef`**; `yoloe26s_tpe160.classes.json` **`dc3166dd99c4dc740daca47abb6a1d1e8652adf47b8504af2cd6806323255d7f`**; `yoloe26s_tpe160.seed.npz` (the fixed 40's features) **`9671372a358678f292815b86f76a48a483435ad6c4316452b6ed4b93fb886e11`**; `mobileclip2_b_text16.onnx` 253,783,253 B **`3e69f46c052b5c25a88f8d1dac66edd880a081f3823c284ecedd877907a761ac`**; `mobileclip2_b_text16.plan` 254,772,388 B **`fbffe81df35f2ef042cade772bad9d538740451bec2f1e3f391aa736aa2a4121`**; `bpe_simple_vocab_16e6.txt.gz` (CLIP's merges, from the `clip` package) **`924691ac288e54409236115652ad4aa250f48203de50a9e4722a6ecd48d6804a`** | ~610 MB in `~/models/hexapod/702b/` (none in git) | **AGPL-3.0** (YOLOE-26 and ultralytics, docs.ultralytics.com/models/yoloe), **accepted on Ryan's word** ("License is fine", 2026-11-30); MobileCLIP2 weights: Apple's model licence as shipped in ultralytics' assets; CLIP's BPE merges and the ported tokenizer: MIT (OpenAI CLIP) | TensorRT 11.3.0.99 plans (FP32, strongly typed), the unit's `uv run --with tensorrt==11.3.0.99` overlay; the encoder runs on the stage's worker thread, never in the tick | *n/a* (in-process) | 702 on gx10-1: s fused 4.38 ms a frame QUIET, +0.86 ms for the 160-slot input; engine memory 59.4 MiB (fused s). The bench run here, niced, beside the live perception unit, the Tier A engine and 661b-2's gate unit: a whole `detect()` (letterbox, plan, decode at 0.15) p50 24.1 ms with 160 names; the encoder 0.145 s for 390 names, 5.3 ms a call of 16 | `bench/702b/raw/{parity,parity-trt,sequences,rederive}.json`; `docs/results/702-a-newer-detector-and-a-living-list.md`; `docs/tasks/702b-the-detector-looks-for-what-the-scene-holds-now.md` |

### Note on row 3b

The tokeniser repo was downloaded in **task 05** for the **vLLM-Omni** path
(`bench/05/engines/qwen3_tts/`), which is *not* the runtime that was chosen.
**Nothing in `bench/06/` references `Qwen3-TTS-Tokenizer-12Hz`**, and the
container's boot log shows the 12 Hz tokeniser being constructed from defaults
inside the base checkpoint:

```
INFO:qwen_tts.core.tokenizer_12hz.configuration_qwen3_tts_tokenizer_v2:encoder_config is None. Initializing encoder with default values
```

The container is started with `--model <base snapshot>` and no tokeniser path.
So row 3b is recorded because the repo is on disk and pinned, **not** because
this unit is known to load it — whether it does was never measured. Do not
delete that snapshot on the strength of this file.

**Task 07 addendum, from hashing every file in both snapshots.** The base
checkpoint contains a `speech_tokenizer/` subdirectory whose
`model.safetensors` is **682,293,092 B with sha256
`836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258`** — the
same size and the same hash as row 3b's file, byte for byte. That is a fact
about the bytes, not a claim about the loader: it explains how the container
can build a 12 Hz tokeniser from "defaults inside the base checkpoint" without
being pointed at row 3b, and it means the standalone repo is a duplicate of a
file the unit already has. It still does not prove which of the two the
container opens, so row 3b stays in `deploy/models.lock` marked **`opt`** — a
miss warns, it does not fail the boot check.

### Note on rows 4, 4b and 4c

**The STT engine is a server, and the unit runs it as one.** Task 04 drove
NeMo-Speech.cpp in-process through its C ABI and `BUILD.md` §6 records "No
`serve` / websocket path" as one of the things that task did not do. `serve`
exists: `doctor` reports the `http` and `realtime_websocket` features, and task
09 exercised the WebSocket end to end before writing the unit
(`bench/09/partB/10-smoke-serve.txt`, `11-ws-probe.txt`, `12-ws-two-turns.txt`).
The unit runs `nemo-speech serve` so there is **one CUDA context for STT, owned
by systemd**, with the page-cache drop in front of it and the chain's readiness
barrier behind it — rather than a context created inside `brain.service`
whenever the brain restarts. The full reasoning, the measured cost, and the
protocol the voice gateway must speak are in
`deploy/stt-nemo-speech.service`'s header.

**One server loads one ASR model.** `--asr-model` is singular and the HTTP
routes use "its one loaded ASR model" (the tarball's `docs/api.md`), so **row
4c's TDT checkpoint is not loaded by this unit and there is no rescoring path
in it.** It is locked `opt` because it is on disk, pinned, and measured (task
04 §5.2: 55 ms and 28 ms finals on 11.64 s and 5.82 s clips). A rescorer would
be a second instance of the unit on a second port, and it would cost one more
CUDA context.

**A third checkpoint is on the disk and is deliberately not locked.**
`nvidia/nemotron-3.5-asr-streaming-0.6b` @
`1c8deaecc64b91f034d73e08dd8b64625eb3395d`
(`nemotron-3.5-asr-streaming-0.6b.q8_0.gguf`, 741,548,352 B, sha256
`a5c435f294eea8f88ce68dd27b8c3bfea7f777cb2fbba04fcd30eaa555f429ae`, NVIDIA
Open Model License / OpenMDW 1.1) was pulled in task 04 as the multilingual
stand-in for the baseline engine. Part E recommends the **English** checkpoint,
row 4 is that checkpoint, and nothing in `deploy/` references the multilingual
one. It is recorded here so the pin is not lost; do not delete it on the
strength of this file.

**The endpointer is off and stays off.** `asr.endpointing.enable` defaults
false and nothing on the ExecStart line changes it. Task 04 §5.5 and Part E
measured what turning it on does: on 200 utterances the 800 ms token-silence
rule fired 99 times at −5.866 s p50 / −1.231 s p95 relative to end of speech
and never once after it, and it took WER from 2.68 % to 5.30 % (deletions
11 → 75). The gateway is the endpointer of record
(`docs/rules/voice-gateway.md` §1).

**`--asr.batching.enabled=false` is the one non-default on the run line**, and
it is the setting that reproduces task 04's measured latency over the socket
rather than a tuning experiment on top of it: same clip, same binary, same
feed, the final lands **0.052 s** after end of speech with the `serve` default
and **0.015 s** with batching off, transcript identical
(`bench/09/partB/13-batching-ab.txt`; task 04 §5.1 in-process was
0.010–0.015 s). 37 ms of every turn.

### Note on row 5

**Silero VAD is in this manifest but it is not a downloaded model repo.** The
voice gateway needs the v5 ONNX detector (`docs/rules/voice-gateway.md` §3),
and the obvious way to get it — `uv add silero-vad` — pulls `torch>=1.12.0`
and `torchaudio>=0.12.0` into the brain process, because that package declares
both as hard dependencies and its `onnx-cpu` extra only *adds* onnxruntime
rather than replacing them. Task 09 Part C therefore took the model file out
of the project's own published wheel and nothing else:

```bash
curl -sL -o silero_vad-5.1.2-py3-none-any.whl \
  https://files.pythonhosted.org/packages/py3/s/silero-vad/silero_vad-5.1.2-py3-none-any.whl
python3 -c "import zipfile; zipfile.ZipFile('silero_vad-5.1.2-py3-none-any.whl')\
  .extract('silero_vad/data/silero_vad.onnx','.')"
```

**Version 5.1.2 on purpose, not 6.x.** The rules describe the **v5** ONNX
signature — `input:[1,576]` (64 context + 512 window), `state:[2,1,128]`,
`sr` as int64 — and the extracted file reports exactly that. A 6.x file has a
different I/O and would not be the thing the rules were written against.

**The wheel is kept beside the model and is deliberately not locked.**
`/home/ryan/build/silero-vad/silero_vad-5.1.2-py3-none-any.whl`, 5,026,737 B,
sha256 `93b41953d7774b165407fda6b533c119c5803864e367d5034dc626c82cfdf661`, is
provenance for where `silero_vad.onnx` came from. No unit opens it, so it is
recorded here in prose and left out of `models.lock`, the same way row 4b
leaves the tarball out and locks the installed tree.

**Why `req` when a miss degrades rather than crashes.** `brain.service` runs
no `check-models.sh` barrier, so nothing about this row can stop a boot. If
the file is absent the gateway logs once and runs with VAD off (rules §3,
`VAD_ENABLED`) and the other five turn-end paths still stand — but path 1, the
VAD speech-end path, is the one that fires on every normal turn (task 09 Part
C's smoke: reason `silence:0.35`, three runs of three). A silent downgrade
from "0.35 s to `final`" to "2.0 s fallback" is exactly what a lock is for, so
a miss is an error here, not a warning.

### Note on row 6

**Nothing serves this model.** It is not a unit, it has no port and it takes
no GPU memory: `brain.gateway.embed.BgeSmallEmbedder` builds one
`onnxruntime` session on the CPU provider inside `brain.service` and
`ModelGateway.embed` calls it on a worker thread, so the body's websocket
keeps being served for the ~6 ms it takes. Every call still writes one
`ledger` row, with `tier` = the literal `embed` — a value no engine tier can
take — so the embed path is priced in the same table as the two LLM tiers
(`docs/contracts/model-gateway.md`, "The embed path").

**133 MB, not the ~30 MB the task 11 brief expected.** 30 MB is bge-small's
*int8 quantised* ONNX, which BAAI's own repo does not carry — only community
mirrors do (`Xenova/bge-small-en-v1.5`). Task 11 Part C took the fp32 file
from the model's own repo instead: it is the model the card and the MTEB
numbers describe, it needs no second publisher to trust, and it costs ~6 ms,
which is 1.5 % of recall's 0.4 s budget with 340 ms of headroom at 50,000
rows (`bench/11/partC/recall-timing.txt`). `BgeSmallEmbedder` takes a
`model_dir=` if the quantised build is ever wanted.

**Only six files were downloaded**, which is why the snapshot is 128 MiB and
not the ~380 MiB a full clone would be: `pytorch_model.bin`,
`model.safetensors`, `vocab.txt`, `README.md`, `modules.json`,
`sentence_bert_config.json` and `config_sentence_transformers.json` are *not*
here. Nothing in the brain loads torch weights and `tokenizer.json` is
self-contained. `bench/11/partC/fetch_bge_small.py` fetches exactly those six
into the standard HF cache layout with stdlib `urllib` (no
`huggingface_hub` call), and re-running it is a no-op when they are present.

**Why `req` when a miss degrades rather than crashes** — the same reasoning as
row 5. `brain.service` runs no `check-models.sh` barrier, so this row cannot
stop a boot. With the snapshot missing the brain logs a WARNING and falls back
to `brain.gateway.embed.HashEmbedder`, a deterministic vector from the text's
own bytes that is **not a semantic model**; recall's two FTS5 legs still work
and the turn still goes out ("recall is garnish",
`docs/rules/brain-core.md` section 11). `/health` reports it —
`recall.available: false`, `recall.model: "hash"` — because a silent downgrade
from retrieval to word-hashing is exactly what a lock is for.

## The TTS reference voice

Not a model, but it is pinned like one: the clone is only as reproducible as
the clip it clones from.

| file | what | sha256 | source |
|---|---|---|---|
| `deploy/tts-qwen3-vc/voice.wav` | 24 kHz mono 16-bit PCM, 9.68 s, 464,684 B | `3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab` | byte-identical copy of `bench/05/ref/voice.wav`; hash matches `bench/05/ref/PROVENANCE.md`, verified on copy |
| `deploy/tts-qwen3-vc/voices.json` | the whole clone configuration: `chunk_size: 8` (set by the planning session from the task 06 chunk addendum, see the note below), `seed: 1234`, sampling keys deliberately absent | `2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef` (computed in task 07; 349 B) | `bench/06/engines/qwen3_tts_fq2/config/voices.json` plus the `seed` key; `ref_text` is byte-identical to `bench/05/ref/voice.txt` (142 B) |
| `deploy/tts-qwen3-vc/run_server.py` | the packaging repo's own launcher **plus task 22's bearer check** (no longer verbatim: `_require_bearer`, gated on `TTS_API_KEY`, inert while that is unset); **not baked into the image**, the image expects it on `/config` | `1c9c602c35c77c745766683ab4e628d66d74f6c5735f08d229cb97fdc53b8b63` | identical to the copies task 05 and task 06 ran, verified on copy |
| `deploy/tts-qwen3-vc/speakers/` | where the server caches the computed speaker embedding (37,045 B in task 06) | written at runtime | `bench/06/engines/qwen3_tts_fq2/BUILD.md` §4 |

**674b: the padded prompt (Ryan, "yes" to the padded reference on the live voice).**
The live store is `~/.local/state/hexapod/tts-voices/` (the unit mounts it as
`/voices` read-only and `/config` read-write); its `voice.wav` and `voices.json`
are byte-identical to the rows above (sha256 `3833d22d...c04ab`, `2f7e1aab...dbef`,
read 2026-11-28). `voices.json` names the prompt `/config/speakers/ref_voice.pt`,
i.e. `~/.local/state/hexapod/tts-voices/speakers/ref_voice.pt`: until 674b it was
the unpadded build, sha256 `00fa8b552d54822b99216e6424cb42601891e02758de2e7d122b59cb0058be63`
(37,045 B, 2026-09-07). The padded prompt is `voice.wav` + 0.3 s of digital
zeros through the same build step (qwen_tts `create_voice_clone_prompt` then
`_prompt_items_to_voice_clone_prompt`, upstream `openai_server.py:315`; an
unpadded build this way is tensor-equal to the live file): `ref_voice-pad03.pt`,
sha256 `27e01afa18f103620e73bb6c4db1afa2f38ca72d0fc079570475a2638e3edd47`
(37,989 B, `ref_code` 125 x 16), committed as `bench/674/ref_voice-pad03.pt` (the
`speakers/*.pt` cache stays gitignored). It is the exact file results 674 measured
(arm c03). The swap keeps the old file as `ref_voice.pt.bak-20261128`. Cloned
voices get the same pad when registered (`voice_store.PAD_S`, `TTS_REF_PAD_S`).

**714b: the re-ordered prompt (Ryan, on brief 714's clips: "tailother is the best of the three").**
The prompt is `voice.wav` RE-ORDERED to end on a mid-phrase comma; `voice.wav` itself is unchanged (sha256
`3833d22d...c04ab`). The audio is `voice.wav` from 3.20 s to its end ("and I'm glad to be here with you today.
Let me know what you'd like to do, and I'll do my best to help."), 0.3 s of zeros, `voice.wav` from 0 to 2.72 s
("Hello there. I'm your robot assistant,"), then 674b's 0.3 s padding, kept. `ref_text` is those words in that
order, and lives in `voices.json` (a dict-form ICL prompt takes its text from the request,
faster_qwen3_tts `_resolve_precomputed_voice_clone_prompt`), so `voices.json` changes in `ref_text` alone.
Built by `deploy/tts-qwen3-vc/reorder_prompt.py` (test: `tests/deploy/test_714b_reorder_prompt.py`):

| file | what | sha256 |
|---|---|---|
| `voice-reordered.wav` | the re-ordered audio, 9.80 s, 470,444 B (provenance only: the server never reads it) | `6990abfb21deb54607b87f0b33c71c76fcf51b2da4b134f1883c8bc74d76ae26` |
| `ref_voice.pt` | the prompt: `create_voice_clone_prompt` in-context mode, `ref_code` 123 x 16, 37,557 B | `9037db35f04b435c888f129ee3f9ea972747e01b344d383605175581e5c5dd52` |
| `voices.json` | the live store's, with `ref_voice.ref_text` re-ordered and nothing else | `d00d7d46c892181cec30b3848855fa6dfa3e12bee6aabe9b631723a84cef9d42` |

Rebuild (writes only to `<dir>`): `python3 deploy/tts-qwen3-vc/reorder_prompt.py audio --voice voice.wav --out <dir>`;
`... voices --voices <live voices.json> --out <dir>`; then the prompt inside the live image by id, GPU, offline:
`docker run --rm --network none --device nvidia.com/gpu=all -e HOME=/tmp -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1
--user 1000:1000 -v ~/.cache/huggingface:/hf:ro -v deploy/tts-qwen3-vc/reorder_prompt.py:/srv/reorder_prompt.py:ro
-v <dir>:/stage:rw sha256:85d459f3...44d16 python3 /srv/reorder_prompt.py prompt --model
/hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/fd4b254389122332181a7c3db7f27e918eec64e3 --out /stage`
(run as unit `bench714-tts`, 2026-12-01). On the bench copy at the live settings (KV 1024,
`TTS_REF_CONTEXT_FRAMES=50`), these three files loaded as the live unit loads them render brief 714's
`clips3/*_tailother.wav` byte for byte, and the store before them renders `clips3/*_live.wav`
(`bench/714b/proof*.txt`). The swap keeps the old files as `ref_voice.pt.bak-20261130` and
`voices.json.bak-20261130`.

`voice.wav` and `voice.txt` are Ryan's owner-provided reference, copied from
the RRRobot repository (`cortex/engines/fish-s2/ref/`, commit 60f97ac) on
2026-09-05. Provenance and consent: `bench/05/ref/PROVENANCE.md`.

## Settings that are part of the identity, not tuning

- **Tier A runs with NO speculator.** REWRITE-PLAN.md decision 16; the numbers
  are in `deploy/tier-a-vllm.service`'s header and
  `docs/results/03-layout-and-prefix-levers.md` Part C.
- **TTS `chunk_size: 8`** (= 640 ms at the 12.5 Hz codec). Task 06 Part B
  measured 4 (320 ms) as the standalone first-audio winner, 0.792 s to
  **0.348 s** p50, and the Part C addendum measured 4, 8 and 12 inside the
  turn under the ambient load: none keeps up, but 8 is the only one whose
  per-chunk cadence beats real time (0.558 s per 640 ms), with the smallest
  engine-charged underrun (34.1 s against 52.9 and 42.5 over ten turns) and
  the smallest Tier A decode cost, for +0.48 s of first audio. The planning
  session set 8 here on that measurement (`docs/results/06-tts-two-experiments.md`,
  Part C addendum). The contention itself is a shared-GPU problem that the
  brain rule in `REWRITE-PLAN.md` 6.1 (ambient consumers yield while
  speaking) addresses; revisit this value once that rule is measured.
- **TTS sampling defaults are unset on purpose**, so the patched server's own
  defaults apply: temperature **0.8**, top_k **50**, top_p **0.9**.
  `repetition_penalty` is **not a key this server reads at all**.
- **TTS `seed: 1234`** is per *voice*, in `voices.json`, not per request. It is
  the seed the drift renders ran at, where three renders of the same line came
  back byte-identical. The measured 40-item pass ran with **no** seed key, i.e.
  at the derived default `md5("ref_voice") mod 2**31 = 780975343`.
- **One TTS engine resident at a time** — the rule every task 05 and 06
  measurement was taken under.
- **Every vLLM engine runs with `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1`**
  (brief 844: nothing leaves the two boxes). vLLM's usage-stats reporter is on
  by default, and under host networking it reached the internet from both live
  engines. These are vLLM's own two documented off switches, and the engines set
  both. Tier A takes them through `live_plan.py`'s `ENV_ALLOW`/`ENV_INTRODUCED`
  (the recreate is in `model-performance-d9d10/OPERATIONAL.md`, 2026-12-05).
  Tier B and every other vLLM unit set them on the unit, as `-e` for a container
  or `Environment=` for the host venv. The other live units' switches
  (`HF_HUB_DISABLE_TELEMETRY`, `HF_HUB_OFFLINE`, `LLAMA_ARG_OFFLINE`) are listed
  per unit in `tests/rules/test_844_engines_send_no_usage_reports.py`.

## The image is local and not pullable

`faster-qwen3-tts-dgx-spark:local-u026` exists only in this box's Docker store.
It has no RepoDigest, `docker pull` cannot recover it, and the published
`martinb78/faster-qwen3-tts-dgx-spark:latest-streaming` is **not** a substitute
(it predates the v6.9 per-request `instruct` this engine was chosen for). To
rebuild:

```bash
git clone https://github.com/mARTin-B78/dgx-spark-faster-qwen3-tts \
    /home/ryan/build/dgx-spark-faster-qwen3-tts
git -C /home/ryan/build/dgx-spark-faster-qwen3-tts \
    checkout 4eafdc338bc4b5f9115d87edddc79060862bf5ef
cd /home/ryan/build/dgx-spark-faster-qwen3-tts
sg docker -c "docker build --progress=plain \
    --build-arg FASTER_QWEN3_TTS_REF=0.2.6 \
    -t faster-qwen3-tts-dgx-spark:local-u026 ."
```

**The `--build-arg` is not optional.** On the repo's defaults
(`ARG FASTER_QWEN3_TTS_REF=main`) the image builds and then dies four seconds
into boot: the Dockerfile's last pip line (`qwen-asr`) downgrades transformers
to 4.57.6, and upstream 0.4.0 calls the transformers 5.x API
`standardize_rope_params()` unconditionally. Full traceback:
`bench/06/engines/qwen3_tts_fq2/BUILD.md` §3.2. `deploy/tts-qwen3-vc.service`
carries an `ExecStartPre` that refuses to start unless the tag still resolves
to the image id in row 3.

## Tier A is not row 1 any more (tasks 28, 36 K.2 and 55)

> **READ THIS BEFORE RUNNING `deploy/gen-models-lock.py`.** Row 1 of the table
> above, and the `tier-a` entry in the manifest block below, describe the model
> `deploy/tier-a-vllm.service` would load. **That unit has been `inactive
> (dead)` since 2026-09-11** and nothing has served `unsloth/Qwen3.8-27B-NVFP4`
> since. Tier A has been replaced twice, both times outside this repository, and
> both times `deploy/models.lock` had to be corrected by hand afterwards. The
> lock's own header carries the two correction blocks; this section is the half
> of each correction that belongs in *this* file, so that the generator's
> source of truth stops lying about what is loaded.

**The three identities, in order.**

| when | what `GET /v1/models` answers | how it is labelled in `models.lock` |
|---|---|---|
| task 01, 2026-09-05 | `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9a82b4d6906b43f2750d55315f5b10f`, served by `deploy/tier-a-vllm.service` | `tier-a-unit-not-served` (13 files) — renamed from `tier-a` by hand in **task 36 K.2**, 2026-09-13 |
| task 28, 2026-09-11 | `RadixArk/Qwen3.8-Flash-Next-NVFP4` @ `7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid`, container `qwen38-flash` on `:18300`, weights under `HF_CACHE=/var/tmp/hf-qwen28` | `tier-a-nvfp4-not-served` (421 files) — added by hand in task 36 K.2 as `tier-a`, renamed by hand in **task 55**, 2026-09-21 |
| task 55, 2026-09-21 — retired by task 58 | `wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1` @ `73a050c27b8c488c65acd6d1c74e45ff02be5fab`, same container path, `/var/tmp/hf-qwen28` bind-mounted at `/root/.cache/huggingface` | `tier-a` (37 files) — added by hand in **task 55** |

**The NVFP4 checkpoint was relabelled, not deleted, because it is the way
back.** All 123.26 GiB of it are still at
`/var/tmp/hf-qwen28/hub/models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8hybrid`,
and its 421 lock lines are unchanged apart from the label. 206 of those lines
carry `-` in the sha256 column — this format's "not recorded" value — because
task 36 K.2 declined to push 123 GiB through the page cache of a
unified-memory box while the engine held 70 % of it. **That is why no manifest
entry below describes them**: the generator has no way to keep a hash it was
not asked to compute, so a regeneration would either re-hash 123 GiB or
overwrite 215 real hashes with `-`.

### The 37 files of the current Tier A checkpoint

179,527,123,742 B = 167.20 GiB, the whole snapshot. **No bytes were hashed to
write this section or the lock lines it describes.** Every hash below was
already recorded in `bench/55/gx10-2/A3-checkpoint-MANIFEST.sha256`, produced
on gx10-2 and verified against this box's copy with `sha256sum -c` (EXIT=0,
37 OK); every size is from `bench/55/gx10-2/A3-checkpoint-SIZES.tsv` and was
confirmed here with `stat`, which reads no file contents.

**These 37 hashes are not all the same kind of fact.** The checkpoint was
downloaded in four stopped-and-restarted passes, and a manifest built from what
landed would describe the *transfer* rather than the *model* — a truncated file
verifies perfectly against a hash of itself. So the table names the source of
each one:

* **25 from the hub's own LFS oid** (`/api/models/.../tree/<rev>?expand=true`),
  an independent source.
* **10 from the checkpoint's own `release-manifest.json`** (schema
  `qflashrt.exl3-release.v1`, `run_identity`
  `d8413370b3e143a6925d73f5ff441eee9d832506ba1ff66f360b0362219f7bae`). It
  agrees with the hub on all 25 files where both carry a sha256 — zero
  disagreements, no size conflicts — and that corroboration is real. But that
  manifest is itself one of the two transfer-only files below, and a file whose
  own integrity rests on a transfer check cannot confer more than that on the
  hashes it carries. **Better than a transfer check, weaker than the 25.**
* **2 rest on a transfer check alone**: `.gitattributes` and
  `release-manifest.json`, hashed on gx10-2 from the completed copy with no
  independent source to compare against.

**25 source, 10 corroborated-but-derived, 2 transfer-only. Not 37 verified.**

| file | size (B) | sha256 | provenance | lock |
|---|---|---|---|---|
| `.gitattributes` | 1,692 | `cbd8ff8b87966445aafdab28a9ccbc7006411f42fdc32606e94aca71b9d1de02` | **transfer check only** | `opt` |
| `LICENSE` | 3,235 | `a0dc422560841fd68e06d974907f8b4c709bca44a67daad2b528437bdf676c08` | release-manifest.json (hub-corroborated) | `opt` |
| `README.md` | 3,300 | `aae2b052e7064e032f60244de7f04d51089ce8c7a5794db9d64479fea9d55b84` | release-manifest.json (hub-corroborated) | `opt` |
| `chat_template.jinja` | 8,952 | `c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041` | release-manifest.json (hub-corroborated) | `req` |
| `config.json` | 8,233 | `aadcae9a25ec40d72234b8d82f5914ba22cc543f0d57679e839f10af694bb88e` | release-manifest.json (hub-corroborated) | `req` |
| `generation_config.json` | 202 | `e70c136c1b78ddc1fb0905bac8e733a4dc448d4f852a5dd75143fffc70be550e` | release-manifest.json (hub-corroborated) | `req` |
| `merges.txt` | 3,353,259 | `a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d` | release-manifest.json (hub-corroborated) | `req` |
| `model-00001-of-00022.safetensors` | 8,013,268,456 | `130102dc87ea013d3daba20a99f32b42eb6d98cbc23605b81f82b5c23ea4fc63` | hub LFS oid | `req` |
| `model-00002-of-00022.safetensors` | 8,000,040,040 | `283129d98afabbe949e5ef33e72b0d04f775c0da329dece5129ecfbadc2c00d4` | hub LFS oid | `req` |
| `model-00003-of-00022.safetensors` | 8,000,040,040 | `3f72bddbf623ccac45cf389de9470e85c21f59ac16ebb2dd2e885b55a079afc9` | hub LFS oid | `req` |
| `model-00004-of-00022.safetensors` | 8,000,040,040 | `254043b3db3a52d8bd9b1af6d84d486f1cc3fa71f9f971aca7f4998855daf563` | hub LFS oid | `req` |
| `model-00005-of-00022.safetensors` | 8,000,040,032 | `f5f5d4030915fddecb69016b6f76476e56a6829931bcbaf9620589aa048f0e61` | hub LFS oid | `req` |
| `model-00006-of-00022.safetensors` | 8,000,040,032 | `0846c29346a44439316e8f33e96b53d9f1961a91059c026cf1cc0eb38ff9cc8a` | hub LFS oid | `req` |
| `model-00007-of-00022.safetensors` | 8,000,040,032 | `2dbcb2635c72f1273f3a2c19862564f2271d1df5a1bcbece4ff7b593f9c28514` | hub LFS oid | `req` |
| `model-00008-of-00022.safetensors` | 8,000,040,032 | `02feba793cdf24db66f977edaca302eb7d0c01f5fa5023107d7d0c9f369a2a52` | hub LFS oid | `req` |
| `model-00009-of-00022.safetensors` | 8,000,040,032 | `cf05a49e69920284745f6f3eb681226e6ae562147d481d482fc793a3b3960385` | hub LFS oid | `req` |
| `model-00010-of-00022.safetensors` | 8,000,040,032 | `768fd6a835c146ccddf5106e2317923f77605ceddd5d8042100c2aaeff055615` | hub LFS oid | `req` |
| `model-00011-of-00022.safetensors` | 8,000,040,032 | `99dc19e0f29f73a8682d9d527b89a677f21692e671ddb15a8bcaaa02917bc8e2` | hub LFS oid | `req` |
| `model-00012-of-00022.safetensors` | 8,000,040,032 | `c48d1539c35c364f985e01e60c7465f424009e231ca058f75d406b62a6e9719c` | hub LFS oid | `req` |
| `model-00013-of-00022.safetensors` | 8,000,040,032 | `cdf782a2444b8475185e2822b3d46cbf8fc5187b803d6692a223ecb87f38ea30` | hub LFS oid | `req` |
| `model-00014-of-00022.safetensors` | 8,573,473,184 | `e235b5ed49d5d817ed51f70e2e2c5fd319e0f9c4baddd98de86cdb0caf8ed6b1` | hub LFS oid | `req` |
| `model-00015-of-00022.safetensors` | 8,594,199,088 | `d59582fc6003cb8317aa98df7f3c955673f2443122e024e698da8434f4c3abd0` | hub LFS oid | `req` |
| `model-00016-of-00022.safetensors` | 8,594,452,588 | `91f5b22728fdfe1b90a22a1faba2fc858e84f98ffef631c3d599bc954fcfb2c6` | hub LFS oid | `req` |
| `model-00017-of-00022.safetensors` | 8,593,885,304 | `72e5076af5117e4c5974e78705b43432fc51dc0ac8c9ffb068c179f4515205db` | hub LFS oid | `req` |
| `model-00018-of-00022.safetensors` | 8,594,207,876 | `2ac4852891025cebd5e912c3ded965bf25517414190ecc59bc9025372012d5e2` | hub LFS oid | `req` |
| `model-00019-of-00022.safetensors` | 8,594,481,976 | `64db96ef9410180fd6a91bb3543410569517089c998784dcb0780a912391c2d2` | hub LFS oid | `req` |
| `model-00020-of-00022.safetensors` | 8,594,097,792 | `618dea2daa9cd7f3dc513095b65e502e4e0a083ff01264e441c6af894a092006` | hub LFS oid | `req` |
| `model-00021-of-00022.safetensors` | 8,594,262,328 | `488a74ab139de724bdca81e353aceb12d570d43dd349dd8d640f801ef41b72e1` | hub LFS oid | `req` |
| `model-00022-of-00022.safetensors` | 6,659,901,432 | `33972d955d842b54de4449786f064a6fd4dc452c12c61b9d438d220e997c6e32` | hub LFS oid | `req` |
| `model.safetensors.index.json` | 31,334,689 | `4be63d793de784e4e89b1a1aba3809109b3c88c87f58f0b79b88251000c5c148` | hub LFS oid | `req` |
| `preprocessor_config.json` | 390 | `27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516` | release-manifest.json (hub-corroborated) | `req` |
| `quantize_config.json` | 66,141,098 | `b07ffac83e5b8abac109ab4833f8ba30c534c19596c2e4ef720490e4ab04c871` | hub LFS oid | `req` |
| `release-manifest.json` | 7,868 | `ecad0ae1a55c834b513acf46ccd46943656251d80f2ddedc48282bbc6f270e8e` | **transfer check only** | `opt` |
| `tokenizer.json` | 12,809,320 | `0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3` | hub LFS oid | `req` |
| `tokenizer_config.json` | 17,928 | `b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27` | release-manifest.json (hub-corroborated) | `req` |
| `video_preprocessor_config.json` | 385 | `7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13` | release-manifest.json (hub-corroborated) | `req` |
| `vocab.json` | 6,722,759 | `ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003` | release-manifest.json (hub-corroborated) | `req` |

`req`/`opt` follows the rule task 36 K.2 set for the NVFP4 lines: the weights,
their index, `config.json`, the chat template, the generation config, the quant
config (`quantize_config.json` here, `hf_quant_config.json` there) and the
tokeniser/processor set are `req`; the README, the licence, `.gitattributes`
and `release-manifest.json` are `opt`, because a lock that refuses a start over
a file the engine never opens is worse than one that warns.

Unlike every other group in `models.lock`, these 37 paths are **regular files,
not symlinks into a `blobs/` store**: the snapshot was transferred from gx10-2
rather than downloaded by `huggingface_hub`, so `readlink -f` resolves each to
itself and the lock's `blob` column repeats its `path` column.

### What a regeneration would and would not do

> **`deploy/gen-models-lock.py` cannot reproduce `deploy/models.lock` as it
> stands, and this section is not enough to make it able to.** What the edits
> below fix is the *lie*: the manifest no longer labels a model nobody serves
> `tier-a`, and it now names the checkpoint that is actually loaded. What they
> cannot fix:
>
> 1. **The 421 `tier-a-nvfp4-not-served` lines have no manifest entry and a
>    regeneration would drop them**, for the reason given above — 206 of them
>    carry no hash by design.
> 2. **A default run would hash all 167 GiB of the new Tier A checkpoint.** The
>    generator hashes every file it locks unless `--no-hash` is passed, and
>    `--no-hash` writes `-` for *every* sha256 in the file. There is no mode
>    that carries a hash it was given rather than one it computed. The hashes
>    in the table above were therefore typed into the manifest block, and a
>    default run would *verify* them rather than invent them — which is the
>    honest behaviour, but it is not a cheap one.
> 3. **`snapshot_dir()` builds every `models` path from the single `hf_home`
>    key**, so it cannot reach `/var/tmp/hf-qwen28`. The new Tier A is
>    therefore two `files` entries with an absolute `root`, one `required` and
>    one not, which is how the lock's 33 `req` / 4 `opt` split survives a
>    generator whose `required` flag is per-entry and not per-file.
>
> Until the generator can carry a hash it was given, **`deploy/models.lock` is
> edited by hand on gx10-1 and the generator is not run there.**

## Task 57 reconciliation, 2026-09-22

Current engine: task 58 boot 3, local-inference-lab/Qwen3.8-Flash-Next-NVFP4
at `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`, on MiaAI runtime
`e74e7af934c19799eca5a2c0dc9f97bc6decd784`. The current `tier-a` label now
names its 50 received files; EXL3 rows are optional `tier-a-exl3-retired`.
This corrects the earlier historical table's current-label claim. The identity
was read from the exact running boot and the checkpoint files stat-size checked.
Hashes come from the verified task-58 receipt (38 hub LFS, 12 transfer-only),
not a new bulk read beside the serving engine. See results 57 and its manifest
reconciliation record. The machine-readable manifest is updated too, so its
next regeneration will not silently restore EXL3 as the current model.

## Task 435: Tier A is the FP8-engram checkpoint, 2026-11-11

The engine `qwen38-flash` serves `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @
`7c4f1bc1` with its n-gram (PLE) engram re-cast to per-tensor FP8 (E4M3, one global scale
2.002716e-4) from the BF16 original `Qwen/Qwen3.8-Flash-Next` @ `de4b8e4d43b9`: results 434's
arm E, decision 166. The checkpoint was moved on gx10-1 (a rename on one filesystem, no copy)
from `~/bench-archive/434/out/ckpt` into the live models' home as the snapshot
`7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram`, beside the NVFP4 snapshot, which stays on
disk as the way back. 50 files, 128,296,068,646 B. The packed table the runtime mmaps
(`VLLM_PLE_PACKED_TABLE_DIR`) moved the same way to
`~/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4-fp8engram/`
(51,200,245,760 B, `shard_dtype F8_E4M3`); it is not a lock line, like the live table before it.

The 31 files the build hard-linked (every config but `config.json`, the tokenizer, the chat
template, 19 weight shards) share the live snapshot's inodes, so they are its bytes; the 13
under 64 MiB were also hashed equal. The 19 that differ, read with O_DIRECT beside the serving
engine (`bench/435/raw/hashes.json`; `config.json` differs in `text_config.ple_embedding_dtype`
only, `model-00034` only by the engram's dropped `weight_scale_2`, its other 5,352 tensors
byte-identical to live's). All 50, so the manifest's recorded hashes appear in this prose
(`gen-models-lock.py`'s cross-check; it read 43 tier-a hashes missing at 104ed61b):

| file | bytes | sha256 | bytes are |
|---|---|---|---|
| `.gitattributes` | 1,635 | `d1a8f4a1d2e3787c5956393d9306365ebefe1912cb76828870682b1ab16f5c27` | live (same inode) |
| `README.md` | 5,068 | `38073ec4fabac40c2ed0372a8f74e58e8fa51c38bd0ac671c586958347251477` | live (same inode) |
| `chat_template.jinja` | 8,952 | `c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041` | live (same inode) |
| `config.json` | 109,916 | `a7efce7c68a4ed028b44c4c06fe6a07cd818c706e0b208392faa8e329f32c94f` | new |
| `export-manifest.json` | 78,375 | `8a0b93599e3edb4ab25357e8af16cf1ac2c6a61354fcec9d6aa50ee9fbf94397` | live (same inode) |
| `generation_config.json` | 2,097 | `735ec63e625c2086fbec18327233a03a7b060fddabfd7915af4e6fdcec3187a2` | live (same inode) |
| `hf_quant_config.json` | 99,088 | `d60c54caa65317fd8f1338bdeb81b9014512ac8f21ec18da22541cb88c6784b7` | live (same inode) |
| `merges.txt` | 3,353,259 | `a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d` | live (same inode) |
| `model-00001-of-00036.safetensors` | 4,248,628,952 | `a786f7bc8721e688f145f654cc0039aa37b906eac56646b2a63e03be99c790a1` | live (same inode) |
| `model-00003-of-00036.safetensors` | 1,716,167,248 | `a6fdb45c7e2a846da393df5a1a30d1c4293362fa62684f534394b9b432ceb5f1` | live (same inode) |
| `model-00004-of-00036.safetensors` | 4,248,633,272 | `bf3a6e32c3af0d949203c1ff015517e95f63740b1bc738c6aaf85ede43f9df06` | live (same inode) |
| `model-00006-of-00036.safetensors` | 4,248,633,272 | `cd1d451050a7b4cee18b1a862c70705883a950b1ebdbbc02dcbbea45a58dcea7` | live (same inode) |
| `model-00008-of-00036.safetensors` | 4,248,645,368 | `185b71a1d00fd1f828c211f925941bdf4ac9497f48786e0760aa5a450aa2ae50` | live (same inode) |
| `model-00010-of-00036.safetensors` | 4,248,647,096 | `e7bd40743d3d03031c2984b92771a2fdd37adb600332222c0f41782c3c7e0861` | live (same inode) |
| `model-00012-of-00036.safetensors` | 4,248,647,096 | `bd5d5f790a27aae66dcf57663ede321835dfbeb470c9607f810dd9f02ca1e08e` | live (same inode) |
| `model-00014-of-00036.safetensors` | 4,248,647,096 | `27816478b50e7566afa7ee4fd2097414a602499e1d901aa8ef2f2629fd01a601` | live (same inode) |
| `model-00016-of-00036.safetensors` | 4,248,647,096 | `4e452062ee8ab0c48b1b789fe3f2ea74fa03c2f134d174fb1ab446a715837451` | live (same inode) |
| `model-00018-of-00036.safetensors` | 4,248,647,096 | `3ea1419ac7bec2b594e5ef40bee541d1dd6b7c4ab51a5812b14c1bbf68e5d3ed` | live (same inode) |
| `model-00020-of-00036.safetensors` | 4,248,647,096 | `8ad9a9d3c23c72ad4c7e266292fb1d5a2020d0f328287d3e88112b21befb968a` | live (same inode) |
| `model-00022-of-00036.safetensors` | 4,248,647,096 | `a136501dd94d9c331341de7e836c87955e83dacb4068d76fe20f392603c4df86` | live (same inode) |
| `model-00024-of-00036.safetensors` | 4,248,647,096 | `07bbd539fbab1c1e6f977e56d3673ff293d19242239f85f95ee58f147b7b9fac` | live (same inode) |
| `model-00026-of-00036.safetensors` | 4,248,647,096 | `c18ef2cc99412c6698414f254a278f1c8afc68164920d2a77bef62a9aa728112` | live (same inode) |
| `model-00028-of-00036.safetensors` | 4,248,647,096 | `9f9160cf3d99ee90f61fc9e602655c403ed00e113d468afc834fd64d20f56eb4` | live (same inode) |
| `model-00030-of-00036.safetensors` | 4,248,647,096 | `c3d2c1c8c3076630ef3e12ce4b0690e71e44d31e09b220d8f3a083f315efe1d5` | live (same inode) |
| `model-00032-of-00036.safetensors` | 4,248,647,096 | `b05e9a64aad944eab94ae6a2497c6bb053e056c0f9b15d403c8c5ea1ea1d3bd8` | live (same inode) |
| `model-00034-of-00036.safetensors` | 4,548,275,828 | `da5123c8f2e7a49cb9468a05abaded349eca9bce2a68e1c0befcee9744a6f313` | new |
| `model-00035-of-00036.safetensors` | 2,786,893,032 | `94994a8d548461eba44e86805c4e373ec90fd9c6080cb6bbce088a1836a9cb60` | live (same inode) |
| `model-00036-of-00036.safetensors` | 9,669,968 | `72c76c2b5249adfeaf9d284a1725aa988b8c87e63dd193faba173900a5d2c849` | live (same inode) |
| `model-ngramfp8-00001-of-00016.safetensors` | 3,200,016,820 | `4ef04341309042b6d356b3a2a2a82a521295e0761690f1e2f74171e9420eb679` | new |
| `model-ngramfp8-00002-of-00016.safetensors` | 3,200,016,696 | `293713a4cb3f94cb8a4d4e2f29a3eb3e51e17a4dbf2e8109adfdff8654607566` | new |
| `model-ngramfp8-00003-of-00016.safetensors` | 3,200,016,696 | `e940eb1cab7ea2bfd91cce014b4895c7359ffbc5890daaba1faaa2b1cf771bd4` | new |
| `model-ngramfp8-00004-of-00016.safetensors` | 3,200,016,696 | `49cf003ebf2e604dc0af3373bd4270a20787992e6a67d69714e2a9fd665dbeea` | new |
| `model-ngramfp8-00005-of-00016.safetensors` | 3,200,016,696 | `48498114ba663840e772d6e955884dbff182c02e852c22d9488786d681670f09` | new |
| `model-ngramfp8-00006-of-00016.safetensors` | 3,200,016,696 | `6558b63576045d1730be7a0a1baca68a4ee18de0484b7483d855792ebd37b4ab` | new |
| `model-ngramfp8-00007-of-00016.safetensors` | 3,200,016,696 | `ebcd19f82cd91980a75ccb4eec00af732d8433dabcb024aea9def2e62ef8e839` | new |
| `model-ngramfp8-00008-of-00016.safetensors` | 3,200,016,696 | `c94a18d741594755421cbc4bf0fe57008433dab5ae93ba597d916f9ab425c490` | new |
| `model-ngramfp8-00009-of-00016.safetensors` | 3,200,016,696 | `408afa1d1b73623b9811ecc25e1f43244e1c03da5d2480a80f91f58b9045f8fc` | new |
| `model-ngramfp8-00010-of-00016.safetensors` | 3,200,016,696 | `c1b51287400a5eb91bf9f710b1bfd30db501826c5f90259df3516c67282f5915` | new |
| `model-ngramfp8-00011-of-00016.safetensors` | 3,200,016,696 | `45de501714be9ecf1dddae3bdd21a36b2fb0365cbeafd0b53efb450f4227609b` | new |
| `model-ngramfp8-00012-of-00016.safetensors` | 3,200,016,696 | `b1acb08d56730ac0460c47a96f6ce8a10569a3d7b7dc7f036973dfd853f881a2` | new |
| `model-ngramfp8-00013-of-00016.safetensors` | 3,200,016,696 | `f078f84f1af0a468acf531923a85bb91ece323c0ac780feac93a17ecfd21c2d8` | new |
| `model-ngramfp8-00014-of-00016.safetensors` | 3,200,016,704 | `0e8893cc58a10d504341827dd3502988c77dc32dc2cf931f7818939c14cbc2d7` | new |
| `model-ngramfp8-00015-of-00016.safetensors` | 3,200,016,704 | `f119e5e8effabc1b42fe2371d084e0cd72002d840cafc52a7f6390d54ef56e01` | new |
| `model-ngramfp8-00016-of-00016.safetensors` | 3,200,016,704 | `a5802353bec8bc80015b47fcf73142d938585948924ec58c2e105c1242e787ce` | new |
| `model.safetensors.index.json` | 33,280,098 | `e39f87d80b4ea902aa764dda4c87758bd8f7e32ed674f83d310b0f1881eb193e` | new |
| `preprocessor_config.json` | 390 | `27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516` | live (same inode) |
| `tokenizer.json` | 12,809,320 | `0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3` | live (same inode) |
| `tokenizer_config.json` | 17,928 | `b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27` | live (same inode) |
| `video_preprocessor_config.json` | 385 | `7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13` | live (same inode) |
| `vocab.json` | 6,722,759 | `ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003` | live (same inode) |

## Machine-readable manifest (source of truth for `models.lock`)

Task 07 Part C needs `deploy/models.lock`: one line per model file the three
units need, with the path, the sha256 and the size. The table above is prose —
its "Files + sha256" cells are sentences, not fields, and it names snapshots,
not files. **It is not machine-parseable, and pretending otherwise would mean
a fragile regex over English.** So the fenced JSON block below is the
machine-readable source of truth that `deploy/gen-models-lock.py` reads.

The block carries only what a human must decide: which repo, which revision,
which directory each unit points at, and the hashes an earlier task recorded.
Everything else in the lock — the file list, the sizes, the resolved blob
paths, the hashes that were never recorded — is **derived from the disk** by
the generator, never typed here. The generator also scans the prose table for
64-hex strings and refuses to run if one of them contradicts this block, so
the two cannot silently drift apart.

Paths in the units this is derived from:
`deploy/tier-a-vllm.service` and `deploy/tier-b-vllm.service` set
`HF_HOME=/home/ryan/.cache/huggingface` and pass `--revision`, so vLLM resolves
`<HF_HOME>/hub/models--<org>--<name>/snapshots/<revision>/`.
`deploy/tts-qwen3-vc.service` bind-mounts that cache read-only at `/hf` and
names the snapshot path outright, plus it bind-mounts
`deploy/tts-qwen3-vc/` at `/config` and `/voices`.
`deploy/stt-nemo-speech.service` uses **neither**: NeMo-Speech.cpp is not a
`transformers` process and has no HF cache. `nemo-speech pull` writes
`$NEMO_SPEECH_MODEL_DIR/<org>/<name>/<revision>/<file>`, so the three STT
entries below are `files` entries with an **absolute root** that carries the
revision, and the unit names that path outright as `--asr-model`. The lock's
`stt-runtime` entry is the engine binary and its bundled libraries, which no
other unit has because every other engine runs out of a venv or a container.

```json
{
  "schema": "hexapod-models-manifest/1",
  "hf_home": "/home/ryan/.cache/huggingface",
  "models": [
    {
      "label": "tier-a-unit-not-served",
      "unit": "deploy/tier-a-vllm.service",
      "repo": "unsloth/Qwen3.8-27B-NVFP4",
      "revision": "57926baca9a82b4d6906b43f2750d55315f5b10f",
      "required": true,
      "note": "row 1; resolved from HF_HOME + --revision on the vllm serve line. RELABELLED 2026-09-21 (task 55) to match deploy/models.lock, which task 36 K.2 corrected by hand on 2026-09-13: this unit has been inactive (dead) since 2026-09-11 and nothing serves this model. The label matters because brain/src/brain/app.py:lock_tier_a matches the lock's label column EXACTLY against 'tier-a'; leaving this entry labelled 'tier-a' meant a regeneration would name a model no process has open. See the section 'Tier A is not row 1 any more' above.",
      "recorded_sha256": {
        "model.safetensors": "c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05",
        "model_mtp.safetensors": "1d8268aa85ace093a561e3e7b63b9d390dac1cd55a90cd55b5ec509c3c9da9fe"
      }
    },
    {
      "label": "tier-b",
      "unit": "deploy/tier-b-vllm.service",
      "repo": "Qwen/Qwen3.5-4B",
      "revision": "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a",
      "required": true,
      "note": "row 2; resolved from HF_HOME + --revision on the vllm serve line",
      "recorded_sha256": {
        "model.safetensors-00001-of-00002.safetensors": "26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61",
        "model.safetensors-00002-of-00002.safetensors": "cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188"
      }
    },
    {
      "label": "tts-base",
      "unit": "deploy/tts-qwen3-vc.service",
      "repo": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
      "revision": "fd4b254389122332181a7c3db7f27e918eec64e3",
      "required": true,
      "note": "row 3; named outright as --model on the run_server.py line",
      "recorded_sha256": {
        "model.safetensors": "38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c",
        "speech_tokenizer/model.safetensors": "836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258"
      }
    },
    {
      "label": "embed-bge-small",
      "unit": "deploy/brain.service",
      "repo": "BAAI/bge-small-en-v1.5",
      "revision": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
      "required": true,
      "note": "row 6; the recall embedder, loaded IN the brain process by brain.gateway.embed.BgeSmallEmbedder on onnxruntime's CPU provider. No unit, no port, no GPU memory, and no HF_HOME on any ExecStart line: the path is resolved from the default cache root by brain/src/brain/gateway/embed.py's snapshot_dir(), which is the same layout HF uses and the same one every other model here sits in. Only six files were downloaded (no torch weights, no vocab.txt), so the snapshot IS the file list. A miss degrades to HashEmbedder with a warning rather than crashing, and is reported on /health; it is locked `req` for the same reason row 5 is.",
      "recorded_sha256": {
        "1_Pooling/config.json": "d1caf60c96f5fba2157c0c26b76d80818fad6cf0b8eb5e73ec372ff9818eba5c",
        "config.json": "094f8e891b932f2000c92cfc663bac4c62069f5d8af5b5278c4306aef3084750",
        "onnx/model.onnx": "828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35",
        "special_tokens_map.json": "b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3",
        "tokenizer.json": "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
        "tokenizer_config.json": "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3"
      }
    },
    {
      "label": "tts-tokenizer",
      "unit": "deploy/tts-qwen3-vc.service",
      "repo": "Qwen/Qwen3-TTS-Tokenizer-12Hz",
      "revision": "7dd38ad4e9bad454aae9cd937d0cd577604fe229",
      "required": false,
      "note": "row 3b; OPTIONAL. No unit references this repo and the container builds its 12 Hz tokeniser from defaults inside the base checkpoint. Locked because it is on disk and pinned, and because models.md says do not delete it on the strength of that note. A miss here is a warning, not a boot failure.",
      "recorded_sha256": {
        "model.safetensors": "836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258"
      }
    }
  ],
  "files": [
    {
      "label": "tier-a-exl3-retired",
      "unit": "container qwen38-flash (NOT a deploy/*.service unit)",
      "repo": "wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1",
      "revision": "73a050c27b8c488c65acd6d1c74e45ff02be5fab",
      "required": false,
      "root": "/var/tmp/hf-qwen28/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab",
      "include": [
        "chat_template.jinja",
        "config.json",
        "generation_config.json",
        "merges.txt",
        "model-00001-of-00022.safetensors",
        "model-00002-of-00022.safetensors",
        "model-00003-of-00022.safetensors",
        "model-00004-of-00022.safetensors",
        "model-00005-of-00022.safetensors",
        "model-00006-of-00022.safetensors",
        "model-00007-of-00022.safetensors",
        "model-00008-of-00022.safetensors",
        "model-00009-of-00022.safetensors",
        "model-00010-of-00022.safetensors",
        "model-00011-of-00022.safetensors",
        "model-00012-of-00022.safetensors",
        "model-00013-of-00022.safetensors",
        "model-00014-of-00022.safetensors",
        "model-00015-of-00022.safetensors",
        "model-00016-of-00022.safetensors",
        "model-00017-of-00022.safetensors",
        "model-00018-of-00022.safetensors",
        "model-00019-of-00022.safetensors",
        "model-00020-of-00022.safetensors",
        "model-00021-of-00022.safetensors",
        "model-00022-of-00022.safetensors",
        "model.safetensors.index.json",
        "preprocessor_config.json",
        "quantize_config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "video_preprocessor_config.json",
        "vocab.json"
      ],
      "note": "Task 57: retired EXL3 checkpoint retained for rollback; not served. TIER A AS ACTUALLY SERVED since task 55, 2026-09-21. A `files` entry with an absolute root and not a `models` entry, because snapshot_dir() builds every `models` path from the single `hf_home` key above and these weights are under /var/tmp/hf-qwen28, which the container bind-mounts at /root/.cache/huggingface. The 33 files the engine opens: 22 safetensors shards, their index, config.json, the chat template, the generation config, quantize_config.json and the tokeniser/processor set. Split from the `opt` entry of the same label below because `required` here is per-entry and the lock's req/opt split is per-file. THE HASHES WERE NOT COMPUTED BY THIS FILE: they are copied from bench/55/gx10-2/A3-checkpoint-MANIFEST.sha256 and carry three different grades of provenance -- 25 hub LFS oid, 10 release-manifest.json, 2 transfer-only -- which the prose section above states per file and this block cannot. A default regeneration VERIFIES these 37 hashes, which means hashing 167.20 GiB.",
      "recorded_sha256": {
        "chat_template.jinja": "c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041",
        "config.json": "aadcae9a25ec40d72234b8d82f5914ba22cc543f0d57679e839f10af694bb88e",
        "generation_config.json": "e70c136c1b78ddc1fb0905bac8e733a4dc448d4f852a5dd75143fffc70be550e",
        "merges.txt": "a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d",
        "model-00001-of-00022.safetensors": "130102dc87ea013d3daba20a99f32b42eb6d98cbc23605b81f82b5c23ea4fc63",
        "model-00002-of-00022.safetensors": "283129d98afabbe949e5ef33e72b0d04f775c0da329dece5129ecfbadc2c00d4",
        "model-00003-of-00022.safetensors": "3f72bddbf623ccac45cf389de9470e85c21f59ac16ebb2dd2e885b55a079afc9",
        "model-00004-of-00022.safetensors": "254043b3db3a52d8bd9b1af6d84d486f1cc3fa71f9f971aca7f4998855daf563",
        "model-00005-of-00022.safetensors": "f5f5d4030915fddecb69016b6f76476e56a6829931bcbaf9620589aa048f0e61",
        "model-00006-of-00022.safetensors": "0846c29346a44439316e8f33e96b53d9f1961a91059c026cf1cc0eb38ff9cc8a",
        "model-00007-of-00022.safetensors": "2dbcb2635c72f1273f3a2c19862564f2271d1df5a1bcbece4ff7b593f9c28514",
        "model-00008-of-00022.safetensors": "02feba793cdf24db66f977edaca302eb7d0c01f5fa5023107d7d0c9f369a2a52",
        "model-00009-of-00022.safetensors": "cf05a49e69920284745f6f3eb681226e6ae562147d481d482fc793a3b3960385",
        "model-00010-of-00022.safetensors": "768fd6a835c146ccddf5106e2317923f77605ceddd5d8042100c2aaeff055615",
        "model-00011-of-00022.safetensors": "99dc19e0f29f73a8682d9d527b89a677f21692e671ddb15a8bcaaa02917bc8e2",
        "model-00012-of-00022.safetensors": "c48d1539c35c364f985e01e60c7465f424009e231ca058f75d406b62a6e9719c",
        "model-00013-of-00022.safetensors": "cdf782a2444b8475185e2822b3d46cbf8fc5187b803d6692a223ecb87f38ea30",
        "model-00014-of-00022.safetensors": "e235b5ed49d5d817ed51f70e2e2c5fd319e0f9c4baddd98de86cdb0caf8ed6b1",
        "model-00015-of-00022.safetensors": "d59582fc6003cb8317aa98df7f3c955673f2443122e024e698da8434f4c3abd0",
        "model-00016-of-00022.safetensors": "91f5b22728fdfe1b90a22a1faba2fc858e84f98ffef631c3d599bc954fcfb2c6",
        "model-00017-of-00022.safetensors": "72e5076af5117e4c5974e78705b43432fc51dc0ac8c9ffb068c179f4515205db",
        "model-00018-of-00022.safetensors": "2ac4852891025cebd5e912c3ded965bf25517414190ecc59bc9025372012d5e2",
        "model-00019-of-00022.safetensors": "64db96ef9410180fd6a91bb3543410569517089c998784dcb0780a912391c2d2",
        "model-00020-of-00022.safetensors": "618dea2daa9cd7f3dc513095b65e502e4e0a083ff01264e441c6af894a092006",
        "model-00021-of-00022.safetensors": "488a74ab139de724bdca81e353aceb12d570d43dd349dd8d640f801ef41b72e1",
        "model-00022-of-00022.safetensors": "33972d955d842b54de4449786f064a6fd4dc452c12c61b9d438d220e997c6e32",
        "model.safetensors.index.json": "4be63d793de784e4e89b1a1aba3809109b3c88c87f58f0b79b88251000c5c148",
        "preprocessor_config.json": "27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516",
        "quantize_config.json": "b07ffac83e5b8abac109ab4833f8ba30c534c19596c2e4ef720490e4ab04c871",
        "tokenizer.json": "0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3",
        "tokenizer_config.json": "b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27",
        "video_preprocessor_config.json": "7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13",
        "vocab.json": "ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003"
      }
    },
    {
      "label": "tier-a-exl3-retired",
      "unit": "container qwen38-flash (NOT a deploy/*.service unit)",
      "repo": "wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1",
      "revision": "73a050c27b8c488c65acd6d1c74e45ff02be5fab",
      "required": false,
      "root": "/var/tmp/hf-qwen28/hub/models--wrldsuksgo2mars--Qwen3.8-Flash-Next-EXL3-K4.25-v1/snapshots/73a050c27b8c488c65acd6d1c74e45ff02be5fab",
      "include": [
        ".gitattributes",
        "LICENSE",
        "README.md",
        "release-manifest.json"
      ],
      "note": "Task 57: retired EXL3 checkpoint retained for rollback; not served. The 4 files of the same snapshot the engine does not open: README.md, LICENSE, .gitattributes and release-manifest.json. `opt` so a miss warns rather than refusing a start, which is task 36 K.2's rule for the NVFP4 lines. release-manifest.json is provenance: it is the source of 10 of the 37 recorded hashes and is itself one of the 2 that rest on a transfer check alone.",
      "recorded_sha256": {
        ".gitattributes": "cbd8ff8b87966445aafdab28a9ccbc7006411f42fdc32606e94aca71b9d1de02",
        "LICENSE": "a0dc422560841fd68e06d974907f8b4c709bca44a67daad2b528437bdf676c08",
        "README.md": "aae2b052e7064e032f60244de7f04d51089ce8c7a5794db9d64479fea9d55b84",
        "release-manifest.json": "ecad0ae1a55c834b513acf46ccd46943656251d80f2ddedc48282bbc6f270e8e"
      }
    },
    {
      "label": "stt-en-stream",
      "unit": "deploy/stt-nemo-speech.service",
      "repo": "nvidia/nemotron-speech-streaming-en-0.6b",
      "revision": "ebe59e5a817142986528bbbee5dba8db7b38ed50",
      "required": true,
      "root": "/home/ryan/build/nemo-speech/models/nvidia/nemotron-speech-streaming-en-0.6b/ebe59e5a817142986528bbbee5dba8db7b38ed50",
      "include": [
        "nemotron-speech-streaming-en-0.6b.q8_0.gguf"
      ],
      "note": "row 4; NOT in the HF cache. `nemo-speech pull` lays models out as $NEMO_SPEECH_MODEL_DIR/<org>/<name>/<revision>/<file>, so this is a `files` entry with an absolute root and the revision in the path, and deploy/stt-nemo-speech.service names that path outright as --asr-model. The .lock and .verified markers pull writes beside the gguf are deliberately excluded by `include`.",
      "recorded_sha256": {
        "nemotron-speech-streaming-en-0.6b.q8_0.gguf": "d9a01898d2a611c8764e23a1c2f45e70bbd5a425dc4de93692ac951dd603812d"
      }
    },
    {
      "label": "stt-tdt-rescore",
      "unit": "deploy/stt-nemo-speech.service",
      "repo": "nvidia/parakeet-tdt-0.6b-v3",
      "revision": "541d1f99c6b0c3cd0b11a95167540bb8edefd82b",
      "required": false,
      "root": "/home/ryan/build/nemo-speech/models/nvidia/parakeet-tdt-0.6b-v3/541d1f99c6b0c3cd0b11a95167540bb8edefd82b",
      "include": [
        "parakeet-tdt-0.6b-v3.q8_0.gguf"
      ],
      "note": "row 4c; OPTIONAL and NOT LOADED. One `nemo-speech serve` process loads exactly one ASR model, so there is no rescoring path in the unit as it ships. Locked because it is on disk, pinned and measured (task 04 \u00a75.2); a rescorer would be a second instance of the unit on a second port and one more CUDA context. A miss here is a warning, not a boot failure.",
      "recorded_sha256": {
        "parakeet-tdt-0.6b-v3.q8_0.gguf": "e3880d0aaaaf2c308ea2c35016b2b895c423eb3fda924c1b463d1c19b7f4d32e"
      }
    },
    {
      "label": "stt-runtime",
      "unit": "deploy/stt-nemo-speech.service",
      "root": "/home/ryan/build/nemo-speech/nemo-speech-0.1.0-linux-aarch64-cuda13",
      "required": true,
      "note": "row 4b; the NeMo-Speech.cpp 0.1.0 prebuilt tree, not a model. The 18 REGULAR files that carry the runtime: the binary the unit executes, the 16 shared objects it resolves through RUNPATH=$ORIGIN:$ORIGIN/../lib (BUILD.md 1.3 -- zero `not found` lines, and the only host libraries are glibc, libgomp's host pieces and the driver's libcuda.so.1), and model-index.json, which is what `nemo-speech pull` reads for the pinned repo/revision/sha of every model. The tree also holds 26 unversioned SYMLINKS to those .so files, 4 headers, 24 doc files, 12 licence files and 6 config examples; none of those is executed and none is locked.",
      "include": [
        "bin/nemo-speech",
        "lib/libatomic.so.1",
        "lib/libcublas.so.13",
        "lib/libcudart.so.13",
        "lib/libgcc_s.so.1",
        "lib/libggml-base.so.0.12.0",
        "lib/libggml-cpu.so.0.12.0",
        "lib/libggml-cuda.so.0.12.0",
        "lib/libggml.so.0.12.0",
        "lib/libgomp.so.1",
        "lib/libllama.so.0.0.0",
        "lib/libnemo_speech_asr.so",
        "lib/libnemo_speech_asr_c.so.1",
        "lib/libnemo_speech_nmt.so",
        "lib/libnemo_speech_nmt_c.so.1",
        "lib/libnemo_speech_tts.so.1",
        "lib/libstdc++.so.6",
        "share/nemo-speech/model-index.json"
      ],
      "recorded_sha256": {
        "bin/nemo-speech": "82a7178c2370995b57e9ced2cf8456d4ad6e48f68934839d844c1d4b95a11bbc",
        "lib/libatomic.so.1": "7107aedf71161e1f80e26d1868a3172ede38fbb468208e594cc09e1ee276e4cd",
        "lib/libcublas.so.13": "4573eddb260690362ac6db6ac9694e706a0b5805aab1ac13929907787151ff50",
        "lib/libcudart.so.13": "edad5240df2253b1ea17b66cce62c9fe76110c86a921a78e9996e4f17cd56afc",
        "lib/libgcc_s.so.1": "42e40b1edf78999d41d763cb169c70b563e8b5dbc665e072380f96832ad4a407",
        "lib/libggml-base.so.0.12.0": "d516ea892cf6789f20bb93e3ac786ea64dbde8adcf0f077b5ab5b61f3ae2a708",
        "lib/libggml-cpu.so.0.12.0": "b583dcd413982b27c96f45637389a524f8fb0cc84af81b54b716a1f70736fb9c",
        "lib/libggml-cuda.so.0.12.0": "748470b6102bf869f2c174e9448d54f90d1ddd8caff35dbfd16c4a5c83dfbbf7",
        "lib/libggml.so.0.12.0": "b778f1b5fbfaf058952bde320122cd1b1cd9f2684b7338bc16428418138739fa",
        "lib/libgomp.so.1": "77ecc1d6ec640f5c148cc18cdc2dd399346dff100e6f0b3bb7673176e60e7771",
        "lib/libllama.so.0.0.0": "82625ba39c005f946f29fe264cf60c65f2e367e981789f2a9df937de32599a75",
        "lib/libnemo_speech_asr.so": "41631b200b276079603e9b29e83edfe09832e5957a5220b7bf70af9f5d2bcfed",
        "lib/libnemo_speech_asr_c.so.1": "7b33ebf0c8feb5679ba727b22f980bb7afb0b703f55736c6b06cb9f1eed802f6",
        "lib/libnemo_speech_nmt.so": "986f85e0c50e5c781d1ee48c0615e9ff2a42e9cae4a433145bbafcd188780ec5",
        "lib/libnemo_speech_nmt_c.so.1": "c90d39569d73cd6479fef64e0527825d1efa20b5a51bffe52afbfe11454b89ab",
        "lib/libnemo_speech_tts.so.1": "9f208a786b12236c5d7183461f566f5d8bca6ecbcbc929b26a11fa11aa20d51b",
        "lib/libstdc++.so.6": "d5106b70d2682294dee634486749ee06cf24ac830190996dcab95a246ebc152b",
        "share/nemo-speech/model-index.json": "97c5528753dfc54aaf42a6ed71ffa3a3761c7525c9f93498802ec8d448662d91"
      }
    },
    {
      "label": "tts-config",
      "unit": "deploy/tts-qwen3-vc.service",
      "root": "deploy/tts-qwen3-vc",
      "root_relative_to": "repo",
      "required": true,
      "note": "bind-mounted at /config and /voices. speakers/ is written by the server at runtime and is excluded.",
      "include": [
        "voice.wav",
        "voices.json",
        "run_server.py"
      ],
      "recorded_sha256": {
        "voice.wav": "3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab",
        "run_server.py": "1c9c602c35c77c745766683ab4e628d66d74f6c5735f08d229cb97fdc53b8b63",
        "voices.json": "2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef"
      }
    },
    {
      "label": "vad-silero",
      "unit": "deploy/brain.service",
      "root": "/home/ryan/build/silero-vad",
      "required": true,
      "note": "row 5; the Silero v5 VAD the voice gateway runs on the up-path (task 09 Part C, docs/rules/voice-gateway.md \u00a73). Not an HF repo and not a `nemo-speech pull` tree: the file was extracted from PyPI's silero_vad 5.1.2 wheel because the package itself hard-depends on torch, which must not enter the brain process. brain.service names the path through BRAIN_VOICE_VAD_MODEL in its EnvironmentFile. The wheel it came out of is kept beside it and is deliberately NOT locked: it is provenance, not a file any unit opens. A miss degrades VAD off (rules \u00a73) rather than crashing the brain, but it costs turn-end path 1, which is the path that fires on every normal turn, so it is locked `req`.",
      "include": [
        "silero_vad.onnx"
      ],
      "recorded_sha256": {
        "silero_vad.onnx": "2623a2953f6ff3d2c1e61740c6cdb7168133479b267dfef114a4a3cc5bdd788f"
      }
    },
    {
      "label": "tier-a",
      "container": "qwen38-flash",
      "unit": "container qwen38-flash",
      "repo": "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
      "revision": "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram",
      "required": true,
      "root": "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram",
      "include": [
        "chat_template.jinja",
        "config.json",
        "export-manifest.json",
        "generation_config.json",
        "hf_quant_config.json",
        "merges.txt",
        "model-00001-of-00036.safetensors",
        "model-00003-of-00036.safetensors",
        "model-00004-of-00036.safetensors",
        "model-00006-of-00036.safetensors",
        "model-00008-of-00036.safetensors",
        "model-00010-of-00036.safetensors",
        "model-00012-of-00036.safetensors",
        "model-00014-of-00036.safetensors",
        "model-00016-of-00036.safetensors",
        "model-00018-of-00036.safetensors",
        "model-00020-of-00036.safetensors",
        "model-00022-of-00036.safetensors",
        "model-00024-of-00036.safetensors",
        "model-00026-of-00036.safetensors",
        "model-00028-of-00036.safetensors",
        "model-00030-of-00036.safetensors",
        "model-00032-of-00036.safetensors",
        "model-00034-of-00036.safetensors",
        "model-00035-of-00036.safetensors",
        "model-00036-of-00036.safetensors",
        "model-ngramfp8-00001-of-00016.safetensors",
        "model-ngramfp8-00002-of-00016.safetensors",
        "model-ngramfp8-00003-of-00016.safetensors",
        "model-ngramfp8-00004-of-00016.safetensors",
        "model-ngramfp8-00005-of-00016.safetensors",
        "model-ngramfp8-00006-of-00016.safetensors",
        "model-ngramfp8-00007-of-00016.safetensors",
        "model-ngramfp8-00008-of-00016.safetensors",
        "model-ngramfp8-00009-of-00016.safetensors",
        "model-ngramfp8-00010-of-00016.safetensors",
        "model-ngramfp8-00011-of-00016.safetensors",
        "model-ngramfp8-00012-of-00016.safetensors",
        "model-ngramfp8-00013-of-00016.safetensors",
        "model-ngramfp8-00014-of-00016.safetensors",
        "model-ngramfp8-00015-of-00016.safetensors",
        "model-ngramfp8-00016-of-00016.safetensors",
        "model.safetensors.index.json",
        "preprocessor_config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "video_preprocessor_config.json",
        "vocab.json"
      ],
      "note": "Task 435 (2026-11-11): the FP8-engram checkpoint, results 434 arm E: the live NVFP4 body @ 7c4f1bc1 with its n-gram engram re-cast to per-tensor FP8 from the BF16 original (bench/434/build.py), moved on gx10-1 from ~/bench-archive/434/out/ckpt into this repo dir as snapshot 7c4f1bc1...-fp8engram. 31 files share the live NVFP4 snapshot's inodes; 19 are new (16 model-ngramfp8 shards, model-00034, config.json, the index). Hashes: bench/435/raw/tier-a-files.tsv and hashes.json. The NVFP4 entry this replaced is the way back, at 104ed61b.",
      "recorded_sha256": {
        "chat_template.jinja": "c3cf9e34abf4f9e36c2d72165aa9c132d3e2a725b6c2586aaa3a8af9d7a81041",
        "config.json": "a7efce7c68a4ed028b44c4c06fe6a07cd818c706e0b208392faa8e329f32c94f",
        "export-manifest.json": "8a0b93599e3edb4ab25357e8af16cf1ac2c6a61354fcec9d6aa50ee9fbf94397",
        "generation_config.json": "735ec63e625c2086fbec18327233a03a7b060fddabfd7915af4e6fdcec3187a2",
        "hf_quant_config.json": "d60c54caa65317fd8f1338bdeb81b9014512ac8f21ec18da22541cb88c6784b7",
        "merges.txt": "a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d",
        "model-00001-of-00036.safetensors": "a786f7bc8721e688f145f654cc0039aa37b906eac56646b2a63e03be99c790a1",
        "model-00003-of-00036.safetensors": "a6fdb45c7e2a846da393df5a1a30d1c4293362fa62684f534394b9b432ceb5f1",
        "model-00004-of-00036.safetensors": "bf3a6e32c3af0d949203c1ff015517e95f63740b1bc738c6aaf85ede43f9df06",
        "model-00006-of-00036.safetensors": "cd1d451050a7b4cee18b1a862c70705883a950b1ebdbbc02dcbbea45a58dcea7",
        "model-00008-of-00036.safetensors": "185b71a1d00fd1f828c211f925941bdf4ac9497f48786e0760aa5a450aa2ae50",
        "model-00010-of-00036.safetensors": "e7bd40743d3d03031c2984b92771a2fdd37adb600332222c0f41782c3c7e0861",
        "model-00012-of-00036.safetensors": "bd5d5f790a27aae66dcf57663ede321835dfbeb470c9607f810dd9f02ca1e08e",
        "model-00014-of-00036.safetensors": "27816478b50e7566afa7ee4fd2097414a602499e1d901aa8ef2f2629fd01a601",
        "model-00016-of-00036.safetensors": "4e452062ee8ab0c48b1b789fe3f2ea74fa03c2f134d174fb1ab446a715837451",
        "model-00018-of-00036.safetensors": "3ea1419ac7bec2b594e5ef40bee541d1dd6b7c4ab51a5812b14c1bbf68e5d3ed",
        "model-00020-of-00036.safetensors": "8ad9a9d3c23c72ad4c7e266292fb1d5a2020d0f328287d3e88112b21befb968a",
        "model-00022-of-00036.safetensors": "a136501dd94d9c331341de7e836c87955e83dacb4068d76fe20f392603c4df86",
        "model-00024-of-00036.safetensors": "07bbd539fbab1c1e6f977e56d3673ff293d19242239f85f95ee58f147b7b9fac",
        "model-00026-of-00036.safetensors": "c18ef2cc99412c6698414f254a278f1c8afc68164920d2a77bef62a9aa728112",
        "model-00028-of-00036.safetensors": "9f9160cf3d99ee90f61fc9e602655c403ed00e113d468afc834fd64d20f56eb4",
        "model-00030-of-00036.safetensors": "c3d2c1c8c3076630ef3e12ce4b0690e71e44d31e09b220d8f3a083f315efe1d5",
        "model-00032-of-00036.safetensors": "b05e9a64aad944eab94ae6a2497c6bb053e056c0f9b15d403c8c5ea1ea1d3bd8",
        "model-00034-of-00036.safetensors": "da5123c8f2e7a49cb9468a05abaded349eca9bce2a68e1c0befcee9744a6f313",
        "model-00035-of-00036.safetensors": "94994a8d548461eba44e86805c4e373ec90fd9c6080cb6bbce088a1836a9cb60",
        "model-00036-of-00036.safetensors": "72c76c2b5249adfeaf9d284a1725aa988b8c87e63dd193faba173900a5d2c849",
        "model-ngramfp8-00001-of-00016.safetensors": "4ef04341309042b6d356b3a2a2a82a521295e0761690f1e2f74171e9420eb679",
        "model-ngramfp8-00002-of-00016.safetensors": "293713a4cb3f94cb8a4d4e2f29a3eb3e51e17a4dbf2e8109adfdff8654607566",
        "model-ngramfp8-00003-of-00016.safetensors": "e940eb1cab7ea2bfd91cce014b4895c7359ffbc5890daaba1faaa2b1cf771bd4",
        "model-ngramfp8-00004-of-00016.safetensors": "49cf003ebf2e604dc0af3373bd4270a20787992e6a67d69714e2a9fd665dbeea",
        "model-ngramfp8-00005-of-00016.safetensors": "48498114ba663840e772d6e955884dbff182c02e852c22d9488786d681670f09",
        "model-ngramfp8-00006-of-00016.safetensors": "6558b63576045d1730be7a0a1baca68a4ee18de0484b7483d855792ebd37b4ab",
        "model-ngramfp8-00007-of-00016.safetensors": "ebcd19f82cd91980a75ccb4eec00af732d8433dabcb024aea9def2e62ef8e839",
        "model-ngramfp8-00008-of-00016.safetensors": "c94a18d741594755421cbc4bf0fe57008433dab5ae93ba597d916f9ab425c490",
        "model-ngramfp8-00009-of-00016.safetensors": "408afa1d1b73623b9811ecc25e1f43244e1c03da5d2480a80f91f58b9045f8fc",
        "model-ngramfp8-00010-of-00016.safetensors": "c1b51287400a5eb91bf9f710b1bfd30db501826c5f90259df3516c67282f5915",
        "model-ngramfp8-00011-of-00016.safetensors": "45de501714be9ecf1dddae3bdd21a36b2fb0365cbeafd0b53efb450f4227609b",
        "model-ngramfp8-00012-of-00016.safetensors": "b1acb08d56730ac0460c47a96f6ce8a10569a3d7b7dc7f036973dfd853f881a2",
        "model-ngramfp8-00013-of-00016.safetensors": "f078f84f1af0a468acf531923a85bb91ece323c0ac780feac93a17ecfd21c2d8",
        "model-ngramfp8-00014-of-00016.safetensors": "0e8893cc58a10d504341827dd3502988c77dc32dc2cf931f7818939c14cbc2d7",
        "model-ngramfp8-00015-of-00016.safetensors": "f119e5e8effabc1b42fe2371d084e0cd72002d840cafc52a7f6390d54ef56e01",
        "model-ngramfp8-00016-of-00016.safetensors": "a5802353bec8bc80015b47fcf73142d938585948924ec58c2e105c1242e787ce",
        "model.safetensors.index.json": "e39f87d80b4ea902aa764dda4c87758bd8f7e32ed674f83d310b0f1881eb193e",
        "preprocessor_config.json": "27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516",
        "tokenizer.json": "0997f410c57a1f4e53b09e4be8f4a172d90edd9564368fb0847030937229b9f3",
        "tokenizer_config.json": "b11349aafa7cdc6a320767cf7ceb29ed82f7eda5d65e8e0819e76f0ce947bf27",
        "video_preprocessor_config.json": "7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13",
        "vocab.json": "ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003"
      }
    },
    {
      "label": "tier-a",
      "container": "qwen38-flash",
      "unit": "container qwen38-flash",
      "repo": "local-inference-lab/Qwen3.8-Flash-Next-NVFP4",
      "revision": "7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram",
      "required": false,
      "root": "/home/ryan/.cache/huggingface/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4/snapshots/7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd-fp8engram",
      "include": [
        ".gitattributes",
        "README.md"
      ],
      "note": "Task 435 (2026-11-11): the FP8-engram checkpoint, results 434 arm E: the live NVFP4 body @ 7c4f1bc1 with its n-gram engram re-cast to per-tensor FP8 from the BF16 original (bench/434/build.py), moved on gx10-1 from ~/bench-archive/434/out/ckpt into this repo dir as snapshot 7c4f1bc1...-fp8engram. 31 files share the live NVFP4 snapshot's inodes; 19 are new (16 model-ngramfp8 shards, model-00034, config.json, the index). Hashes: bench/435/raw/tier-a-files.tsv and hashes.json. The NVFP4 entry this replaced is the way back, at 104ed61b.",
      "recorded_sha256": {
        ".gitattributes": "d1a8f4a1d2e3787c5956393d9306365ebefe1912cb76828870682b1ab16f5c27",
        "README.md": "38073ec4fabac40c2ed0372a8f74e58e8fa51c38bd0ac671c586958347251477"
      }
    }
  ],
  "not_a_file": {
    "image": "faster-qwen3-tts-dgx-spark:local-u026",
    "image_id": "sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb",
    "why_not_in_the_lock": "The local Docker image is not a file on a path; a lock line for it could not be checked with sha256sum. deploy/tts-qwen3-vc.service already carries an ExecStartPre that refuses to start unless the tag still resolves to this image id, which is the check that matters and the one that runs at the right moment. check-models.sh does not duplicate it."
  }
}
```

## Open items

1. ~~**No sha256 for the Tier A or Tier B weights**~~ — **closed in task 07**.
   Rows 1 and 2 now carry a per-file sha256 for every weight file, computed on
   2026-09-06 with one `sha256sum` pass over the snapshot paths the units
   resolve: 35.40 GiB across all 49 locked files in 19.80 s wall (1.92 GB/s).
   The full per-file list is `deploy/models.lock`, generated by
   `deploy/gen-models-lock.py`; the run is `bench/07/logs/partC/gen-models-lock.txt`
   and `bench/07/logs/partC.md`. Two independent confirmations came out of the
   same run: the four hashes tasks 05 and 06 *had* recorded (the TTS base
   weights, the tokeniser weights, `voice.wav`, `run_server.py`) all verified
   unchanged, and every computed weight hash equals the name of the blob the
   snapshot symlink points at — Hugging Face names LFS blobs by their sha256,
   so the values agree with what the Hub served. `deploy/check-models.sh`
   re-verifies the lock, size-only by default and `--full` for the hashes.
2. **No licence recorded for `unsloth/Qwen3.8-27B-NVFP4` or `Qwen/Qwen3.5-4B`**
   — nothing under `bench/01/` or `bench/02/` states one. Task 04 left four
   licence cells blank for the same reason and `docs/HANDOFF-PLANNING-SESSION.md`
   already lists them as a follow-up; add these two to that list.
3. **Row 3b's relevance is unproven** — see the note above.
4. ~~None of the three units has ever been started.~~ **Closed 2026-09-06:** all five units installed, started, enabled (task 07 Part A, task 09 Part B); a reboot has still never been tested.

> `deploy/tts-qwen3-vc/speakers/*.pt` is a derived runtime cache: the TTS server computes the speaker embedding from `deploy/tts-qwen3-vc/voice.wav` on first start and writes `ref_voice.pt` there. It is gitignored (planning session's call, 2026-09-06); it is not a model file and is not in `models.lock`.

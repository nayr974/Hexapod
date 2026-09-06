# Model and image manifest for gx10-1

What each `deploy/*.service` unit serves: the exact repo, the pinned revision,
the file hashes where a task recorded them, the runtime it runs in, the port it
answers on, and what it costs in memory. Every value here is copied from a
`bench/NN/` record or a `docs/results/NN-*.md` file and is cited to it.

**Nothing in this file was measured by writing it.** Where a task never
recorded a hash or a licence, the cell says **not recorded (task NN)** rather
than a value. Those cells are open items, not defaults; no hash was computed
and none was inferred. In particular no sha256 was taken over the 22 GB Tier A
or the 8.8 GB Tier B snapshots — they are multi-file trees and nothing in
tasks 01-04 hashed them.

**Every unit in `deploy/` is a DRAFT and has never been started** (no sudo on
this box, and enabling one would have taken a port from a running server).
Read each unit's own header before installing it.

Start order is **tier-a-vllm → tier-b-vllm → tts-qwen3-vc**, each gated on the
previous one's `/health`; stop order is the reverse. The reason is in all three
unit headers: GB10 is a unified-memory part, vLLM sizes its KV pool against
whatever the box holds at profile time, and task 02 Part B killed Tier B by
starting it beside a still-loading Tier A.

## The table

| # | Engine / unit | Model repo | Revision | Files + sha256 | Size | Licence | Runtime / image (digest) | Port | Memory | Source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Tier A LLM** — `deploy/tier-a-vllm.service`, served name `tier-a` | `unsloth/Qwen3.8-27B-NVFP4` | `57926baca9a82b4d6906b43f2750d55315f5b10f` | **not recorded (task 01)** — no per-file sha256 was taken; the snapshot is a multi-file NVFP4 tree (`model.safetensors.index.json` + shards + a separate `model_mtp.safetensors`, 0.849 GB) | **22 GB** on disk, `~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4` | **not recorded (task 01)** | vLLM **0.28.0**, PyPI aarch64 wheel, native venv `/home/ryan/venvs/vllm`; torch **2.13.0+cu130**, transformers 5.16.1, Python 3.12.14 (uv). **No container.** | `127.0.0.1:8000` | `--gpu-memory-utilization` **0.50** = 60.81 GiB of the 121.63 GiB unified pool; measured 22-26 GiB weights + non-torch, KV pool **33.14-33.37 GiB / 944,810-951,637 tok / 14.4-14.5x**; ready in **201 s** warm | `bench/01/vllm/ladder.md`; `docs/results/01-gx10-baseline-and-tier-a.md`; 0.50 from `docs/results/02-…` Part A; no-speculator from `docs/results/04-stt-bakeoff.md` + `bench/04/logs/tier-a-restart-step7-nospec.txt` |
| 2 | **Tier B LLM** — `deploy/tier-b-vllm.service`, served name `tier-b` | `Qwen/Qwen3.5-4B` | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` | **not recorded (task 02)** — no per-file sha256 was taken; 2 BF16 safetensors shards, no `quantization_config` | **8.8 GB** on disk (HF reports 9.32 GB of BF16 weights), `~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B` | **not recorded (task 02)** | vLLM **0.28.0**, the **same venv as Tier A** (`/home/ryan/venvs/vllm`), no second venv; torch 2.13.0+cu130. **No container.** | `127.0.0.1:8004` | `--gpu-memory-utilization` **0.20** = 24.33 GiB; measured 11.1-11.3 GiB weights + non-torch, KV pool **11.31-11.90 GiB / 302,672-318,194 tok / 18.5-19.4x**; ready 181 s cold, ~100 s warm | `bench/02/vllm-b/ladder.md`; `docs/results/02-tier-b-and-floor-deadline.md` |
| 3 | **TTS voice clone** — `deploy/tts-qwen3-vc.service`, container `qwen3-tts-vc` | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` | `fd4b254389122332181a7c3db7f27e918eec64e3` | `model.safetensors`, 3,857,413,744 B — sha256 **`38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c`** | **4,544,229,700 B = 4.23 GiB** on disk | **apache-2.0** (model-card front matter, `license: apache-2.0`, no `extra_gated_*`, no non-commercial clause) | **Local image** `faster-qwen3-tts-dgx-spark:local-u026`, image id **`sha256:55acc9bebf7e09b2e60f5893ae324a6937686408e3cdc397dda8ff22a47a44eb`**, 8,325,377,311 B = 7.75 GiB, `linux/arm64`. Packaging `mARTin-B78/dgx-spark-faster-qwen3-tts` @ **`4eafdc338bc4b5f9115d87edddc79060862bf5ef`** (MIT), upstream **pinned `--build-arg FASTER_QWEN3_TTS_REF=0.2.6`** = `5ae964a39fadec39141db779f5c5e4768ddd2b22`. Base `nvidia/cuda:13.0.2-base-ubuntu24.04` @ `sha256:2ab6381d970b211fb93853796dc6707eb8a72575a375c422b17cf4d8b2641701`. In-image: torch **2.14.0+cu130**, transformers 4.57.6, qwen-tts 0.1.1, Python 3.12.3. GPU over **CDI** (`--device nvidia.com/gpu=all`) | `127.0.0.1:8013` → container 8000 | **Footprint, not a fraction** (this engine takes no memory-utilisation flag): GPU **5.47 GiB** after boot+warmup, **6.00 GiB** after a 40-item pass — **plan on 6.0 GiB**. Host RSS/peak 2.71/4.57 GiB, `docker stats` 3.38→3.78 GiB. `MemFree` 29.34→12.19 GiB across start; **+8.97 GiB** released on stop. **Ready in 34 s cold** | `bench/06/engines/qwen3_tts_fq2/BUILD.md`; `docs/results/06-tts-two-experiments.md` Part B; `bench/06/runs/TABLE.md`; row hashes from `bench/05/engines/qwen3_tts/BUILD.md` |
| 3b | *(same unit — see note)* `Qwen/Qwen3-TTS-Tokenizer-12Hz` | `7dd38ad4e9bad454aae9cd937d0cd577604fe229` | `model.safetensors`, 682,293,092 B — sha256 **`836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258`** | **682,300,739 B = 651 MiB** on disk | **apache-2.0** (same card metadata as the base repo) | *see row 3* | *n/a* | *n/a* | `bench/05/engines/qwen3_tts/BUILD.md` §"model + tokeniser download"; revisions from `bench/05/scoping.md` §5.4, both resolved unchanged at download |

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

## The TTS reference voice

Not a model, but it is pinned like one: the clone is only as reproducible as
the clip it clones from.

| file | what | sha256 | source |
|---|---|---|---|
| `deploy/tts-qwen3-vc/voice.wav` | 24 kHz mono 16-bit PCM, 9.68 s, 464,684 B | `3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab` | byte-identical copy of `bench/05/ref/voice.wav`; hash matches `bench/05/ref/PROVENANCE.md`, verified on copy |
| `deploy/tts-qwen3-vc/voices.json` | the whole clone configuration: `chunk_size: 8` (set by the planning session from the task 06 chunk addendum, see the note below), `seed: 1234`, sampling keys deliberately absent | — | `bench/06/engines/qwen3_tts_fq2/config/voices.json` plus the `seed` key; `ref_text` is byte-identical to `bench/05/ref/voice.txt` (142 B) |
| `deploy/tts-qwen3-vc/run_server.py` | the packaging repo's own launcher, verbatim; **not baked into the image**, the image expects it on `/config` | `16a6c710481ab1bd4daefe2f194fcaee0ee839b72ea6740fed98e87f2c497610` | identical to the copies task 05 and task 06 ran, verified on copy |
| `deploy/tts-qwen3-vc/speakers/` | where the server caches the computed speaker embedding (37,045 B in task 06) | written at runtime | `bench/06/engines/qwen3_tts_fq2/BUILD.md` §4 |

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

## Open items

1. **No sha256 for the Tier A or Tier B weights** (tasks 01 and 02 recorded
   repo, revision and on-disk size only). Both are pinned by `--revision` on
   the launch line, which is what makes them reproducible today; a hash would
   make them verifiable offline. Cheap to add with `hf download --revision`
   re-verification or a `sha256sum` over the snapshot, and it was not done here
   because the task that owns those files did not do it.
2. **No licence recorded for `unsloth/Qwen3.8-27B-NVFP4` or `Qwen/Qwen3.5-4B`**
   — nothing under `bench/01/` or `bench/02/` states one. Task 04 left four
   licence cells blank for the same reason and `docs/HANDOFF-PLANNING-SESSION.md`
   already lists them as a follow-up; add these two to that list.
3. **Row 3b's relevance is unproven** — see the note above.
4. **None of the three units has ever been started.**

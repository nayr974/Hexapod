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

**All three units in `deploy/` are TESTED as of 2026-09-06** (task 07 Part A,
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

Start order is **tier-a-vllm → tier-b-vllm → tts-qwen3-vc**, each gated on the
previous one's `/health`; stop order is the reverse. The reason is in all three
unit headers: GB10 is a unified-memory part, vLLM sizes its KV pool against
whatever the box holds at profile time, and task 02 Part B killed Tier B by
starting it beside a still-loading Tier A.

## The table

| # | Engine / unit | Model repo | Revision | Files + sha256 | Size | Licence | Runtime / image (digest) | Port | Memory | Source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | **Tier A LLM** — `deploy/tier-a-vllm.service`, served name `tier-a` | `unsloth/Qwen3.8-27B-NVFP4` | `57926baca9a82b4d6906b43f2750d55315f5b10f` | `model.safetensors`, 22,568,192,096 B — sha256 **`c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05`**; `model_mtp.safetensors`, 849,400,392 B — sha256 **`1d8268aa85ace093a561e3e7b63b9d390dac1cd55a90cd55b5ec509c3c9da9fe`** — computed in **task 07** over the files the unit loads (`deploy/models.lock`, `bench/07/logs/partC.md`) | **22 GB** on disk, `~/.cache/huggingface/hub/models--unsloth--Qwen3.8-27B-NVFP4` | **not recorded (task 01)** | vLLM **0.28.0**, PyPI aarch64 wheel, native venv `/home/ryan/venvs/vllm`; torch **2.13.0+cu130**, transformers 5.16.1, Python 3.12.14 (uv). **No container.** | `127.0.0.1:8000` | `--gpu-memory-utilization` **0.50** = 60.81 GiB of the 121.63 GiB unified pool; measured 22-26 GiB weights + non-torch, KV pool **33.14-33.37 GiB / 944,810-951,637 tok / 14.4-14.5x**; ready in **201 s** warm | `bench/01/vllm/ladder.md`; `docs/results/01-gx10-baseline-and-tier-a.md`; 0.50 from `docs/results/02-…` Part A; no-speculator from `docs/results/04-stt-bakeoff.md` + `bench/04/logs/tier-a-restart-step7-nospec.txt` |
| 2 | **Tier B LLM** — `deploy/tier-b-vllm.service`, served name `tier-b` | `Qwen/Qwen3.5-4B` | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` | `model.safetensors-00001-of-00002.safetensors`, 5,329,398,688 B — sha256 **`26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61`**; `model.safetensors-00002-of-00002.safetensors`, 3,990,429,408 B — sha256 **`cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188`** — computed in **task 07** over the files the unit loads (`deploy/models.lock`, `bench/07/logs/partC.md`) | **8.8 GB** on disk (HF reports 9.32 GB of BF16 weights), `~/.cache/huggingface/hub/models--Qwen--Qwen3.5-4B` | **not recorded (task 02)** | vLLM **0.28.0**, the **same venv as Tier A** (`/home/ryan/venvs/vllm`), no second venv; torch 2.13.0+cu130. **No container.** | `127.0.0.1:8004` | `--gpu-memory-utilization` **0.20** = 24.33 GiB; measured 11.1-11.3 GiB weights + non-torch, KV pool **11.31-11.90 GiB / 302,672-318,194 tok / 18.5-19.4x**; ready 181 s cold, ~100 s warm | `bench/02/vllm-b/ladder.md`; `docs/results/02-tier-b-and-floor-deadline.md` |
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

## The TTS reference voice

Not a model, but it is pinned like one: the clone is only as reproducible as
the clip it clones from.

| file | what | sha256 | source |
|---|---|---|---|
| `deploy/tts-qwen3-vc/voice.wav` | 24 kHz mono 16-bit PCM, 9.68 s, 464,684 B | `3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab` | byte-identical copy of `bench/05/ref/voice.wav`; hash matches `bench/05/ref/PROVENANCE.md`, verified on copy |
| `deploy/tts-qwen3-vc/voices.json` | the whole clone configuration: `chunk_size: 8` (set by the planning session from the task 06 chunk addendum, see the note below), `seed: 1234`, sampling keys deliberately absent | `2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef` (computed in task 07; 349 B) | `bench/06/engines/qwen3_tts_fq2/config/voices.json` plus the `seed` key; `ref_text` is byte-identical to `bench/05/ref/voice.txt` (142 B) |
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

```json
{
  "schema": "hexapod-models-manifest/1",
  "hf_home": "/home/ryan/.cache/huggingface",
  "models": [
    {
      "label": "tier-a",
      "unit": "deploy/tier-a-vllm.service",
      "repo": "unsloth/Qwen3.8-27B-NVFP4",
      "revision": "57926baca9a82b4d6906b43f2750d55315f5b10f",
      "required": true,
      "note": "row 1; resolved from HF_HOME + --revision on the vllm serve line",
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
      "label": "tts-config",
      "unit": "deploy/tts-qwen3-vc.service",
      "root": "deploy/tts-qwen3-vc",
      "root_relative_to": "repo",
      "required": true,
      "note": "bind-mounted at /config and /voices. speakers/ is written by the server at runtime and is excluded.",
      "include": ["voice.wav", "voices.json", "run_server.py"],
      "recorded_sha256": {
        "voice.wav": "3833d22d5f5ca8f6ad76bb467a94ebe42ece341973a0eba47a1f5a3b964c04ab",
        "run_server.py": "16a6c710481ab1bd4daefe2f194fcaee0ee839b72ea6740fed98e87f2c497610",
        "voices.json": "2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef"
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
4. **None of the three units has ever been started.**

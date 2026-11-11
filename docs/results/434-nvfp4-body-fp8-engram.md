# 434: the live body with a per-tensor FP8 engram on the live runtime (arm E)

Brief: `docs/tasks/434-an-nvfp4-body-with-an-fp8-engram.md`, amended by decisions 163-165: arm D
(BF16) waits on a runtime patch, so arm E runs, as the runtime is. The box is gx10-1, driven from
gx10-2 over SSH, on 2026-11-11. Raw files are in `bench/434/raw/`. The scripts that ran are
`bench/434/*.py|sh`; they are byte-identical to `~/bench-archive/434/scripts/`
(`raw/scripts-sha256.txt`, checked with `sha256sum -c`).

## Versions

| what | value | read by |
|---|---|---|
| runtime | live image `sha256:d464f3b466fa` (`vllm/vllm-openai:qwen38-flash-next`, vLLM `0.1.dev20073+g8e685d198`) plus the MiaAI `e74e7af934c1-mtp0-d8/files/*` bind mounts; sha256s in `raw/step0-reads.txt` | `docker inspect`, `raw/server-E.full.log` |
| driver / kernel | NVIDIA 580.173.02, kernel 6.17.0-1032-nvidia, GB10 at 121.63 GiB | `nvidia-smi --version`, `uname -r`, vLLM log |
| live body | `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @ `7c4f1bc1a2d6` (`ple_embedding_dtype: "nvfp4"`, an 80+10 B/row table) | `config.json` |
| original | `Qwen/Qwen3.8-Flash-Next` @ `de4b8e4d43b9`. Both come from the live README (`base_model:` line 2, the license link's pin); config `_name_or_path` is `""` | `raw/step0-reads.txt` |
| build tools | numpy 2.5.4, ml_dtypes 0.6.0 (a venv at `~/bench-archive/434/venv`); the runtime's own `files/build_ple_packed_table.py` (sha256 `a56b633c9c53`) | `uv pip` |
| live tree | gx10-1 `/home/ryan/Repos/Hexapod` at `fe46e838`, read only | `git log -1` |

## (0) Feasibility, engine up (answered 17:06Z)

- **(0a)** The engram is **host-mapped**, never a device buffer.
  - `VLLM_PLE_CPU_OFFLOAD=1` puts it in a CPU offload worker. That worker does
    `np.memmap(..., mode="r")` and `madvise(MADV_RANDOM)` (`files/ple_offload/worker.py:538-545`),
    gathers rows by `index_select` (`ple_layer_patched.py:686-697`), and sends them through a
    pinned host buffer (`worker.py:660-668`).
  - The dtype is NOT free. The packed path takes NVFP4 `U8` or `F8_E4M3` with ONE per-tensor scale
    (`build_ple_packed_table.py:70-82`, `:79`).
  - BF16 is refused there (`worker.py:519-520`). With no packed table the loader falls back to RAM
    (`worker.py:405-407`), which would be ~102 GB of anonymous memory.
  - So D needs a patch, and E is per-tensor, not per-row.
- **(0b)** The original's engram is 128 `shard_N.weight` BF16 [2500012,160] tensors in 33 files,
  `model-00005` to `00037-of-00131`, 104,298,732,704 B (`raw/ngram-shards.tsv`, from its
  `model.safetensors.index.json`). Free on `/` was 115,644,665,856 B (`df -B1 /`), so it was refused.

## (0c) The Unsloth files (decision 164)

`raw/deletion-0c.txt` (17:22:23Z) lists 5 candidates by path, size and link count:
- UD-IQ4_XS `-00001/2/3-of-00004.gguf` and `engram-BF16`/`engram-Q8_0.gguf_file`, 221,672,974,330 B in all.
- All five are Unsloth LFS downloads whose sha256 stays recorded in `bench/424/raw/sha256.txt`.

- Removal: the dry-run count (5) was asserted equal to the live `find hf -type f -name '*.gguf' -o
  -name '*.gguf_file'` count (5) before the first rm; each by `rm -- <explicit path>`, rc 0.
- Kept: `engram/README.md`, `engram/set_split.py` (4 KB), 424's 8 `armB/armC` symlinks (now
  dangling), `~/bench-archive/424/{llama.cpp,raw,scripts}` and `bench/424/`.

Free space went from 115,641,384,960 B to **337,314,402,304 B**.

## (1) Download, engine up

`bench/434/download.sh` (curl, public repo, no token, no HF cache).
- The space gate: shards + 102.5 GB output bound + 50 GB = 256.8 GB need, against 337.3 GB free.
- 33 files, 104.3 GB, in 1,098 s (17:24:24Z to 17:42:42Z).
- **sha256: 33/33 MATCH** their LFS oids (`raw/sha256-shards.txt`).

## The scale (read-only scan, engine up)

`scan.py` (8 procs, 57 s, max RSS 1.58 GB, DONTNEED after each chunk), `raw/scan.json`:
- 0 non-finite and 0 zero values in 51.2e9.
- amax 0.08935546875 (shard 63).
- **scale = 2.002716e-4**: amax/448 rounded UP to a bf16 value, because the runtime multiplies in bf16.
  amax/scale is 446.17, so nothing saturates.

The sampled error against the BF16 original (shards 0, 64 and 127; 400,001,920 values each), with the
live NVFP4 decoded by the runtime's own LUT/scale rule:

| | FP8 per-tensor (E) | live NVFP4 |
|---|---|---|
| relative RMS error | 2.655% (all three shards) | 9.51-9.52% |
| non-zero values flushed to 0 | 0.0020-0.0056% | 6.77-6.78% |
| mean row cosine | 0.99962-0.99965 | 0.99549-0.99553 |
| max abs error | 0.0016-0.0030 | 0.0061-0.0068 |

## (2) Build, engine DOWN (17:45:56Z)

`build.py` ran in 216 s (`raw/build.json`):
- 31 live files hard-linked.
- The 16 NVFP4-engram-only files left out.
- `model-00034` rewritten without its `weight_scale_2`.
- 16 new `model-ngramfp8-*-of-00016.safetensors` files written, 8 shards each plus the global
  `ngram_embedding.weight_scale` (F32 [1]).
- `config.json` `text_config.ple_embedding_dtype` changed `"nvfp4"` -> `"fp8"`. Nothing else was
  edited; `hf_quant_config` does not name the engram.
- The cast is a 65,536-entry bf16->e4m3fn table, computed by the same float32 divide and the
  round-to-nearest-even `ml_dtypes` cast.

The runtime's `build_ple_packed_table.py` then wrote the mmap table in 176 s: 51,200,245,760 B,
320,001,536 rows x 160 B, `shard_dtype F8_E4M3`.

Checks before any load:
- `dtypes.py`: **CHECK PASS** (`raw/dtypes-out.txt`). That is 128 F8_E4M3 [2500012,160] shards, one
  F32 [1] scale, no other engram tensor, and 301,473 non-engram tensors with dtypes and shapes equal
  to live.
- `verify.py`: **PASS** (`raw/verify.json`). 655,360 values read from the packed table, 0 bit
  mismatches against the slow float path.
- New blocks on disk: 107.0 GB (df: 232.95 to 125.96 GB free).

## (3) The arm: `qwen38-flash-bench434`

What it ran:
- The live image and the live argv, except `/bench434/ckpt` and `--port 18434`; `--host 127.0.0.1`
  is kept.
- The live env, except `VLLM_PLE_PACKED_TABLE_DIR`.
- The live mounts `:ro`, except an empty `~/bench-archive/434/vllm-cache` in place of `~/.cache/vllm`.
- Listing in `raw/bench-container.txt`.

- Cold start: the table's and FP8 shards' pages were dropped first (`posix_fadvise DONTNEED`).
  Memory floor: brain RSS (470,388 kB, its cgroup) + 8 GiB = 9,071,611,904 B MemAvailable, 2 s
  memwatch (`raw/memwatch-E.tsv`).

**The sampling, and why the turns differ from 424's.**
- Every request carries what the live brain sends: `chat_template_kwargs.enable_thinking: false`
  (brain `/health` `thinking.enabled false`) and NO sampling parameters.
- The brain logs `turn sampling: nothing sent; the engine decodes at the checkpoint's
  generation_config (today's body)` (brain.log 05:44:15Z), and no BRAIN_TURN_* knob is set.
- The engine therefore decoded at the checkpoint's `generation_config.json` (do_sample,
  temperature 1.0, top_p 0.95, top_k 20).
- **424's C ran at the card's non-thinking values: 0.7 / 0.8 / 20 / presence 1.5.**
- Request fields are in `raw/measure-E.json` `request_fields`.

| | E: live body + FP8 engram (this) | live engine (same body, NVFP4 engram) | 424 C (llama.cpp, BF16 mmap) |
|---|---|---|---|
| loads | yes: `docker run` to `/health` 200 in 686 s; "Model loading took 70.98 GiB and 486.1 s" | same-day restart 18:08:15Z to Tier A 200 in 552 s; 70.98 GiB, 479.9 s | yes, 95 s |
| PLE table | `mmap table attached (320001536 rows x 160 B = 47.68 GiB) [MADV_RANDOM]` | `... x 90 B = 26.82 GiB` | 102 GB mmap |
| CUDA, nvidia-smi `VLLM::Worker` | 81,119 MiB after load; 81,993 after runs | 82,515 MiB at Tier A 200 (18:17:27Z) | 62,777 / 62,849 MiB |
| vLLM KV cache | 7.05 GiB = 548,532 tokens (2.09x of 262,144) | 8.98 GiB = 698,545 tokens (2.66x) | n/a |
| host: bench cgroup | 12.41 GB after load (anon 7.47, file 4.57); 13.41 GB after runs; peak 32.98 GB during load | n/a | RSS 1.90 GiB |
| MemAvailable, min | 26.94 GB (18:05:10Z), floor 9.07 GB never hit | 28.96 GB at engine-up | 53.34 GiB |
| prefill, seal uncached (`cached_tokens 0`, nonce-led) | 14,456 tok / 10.514 s = **1,375 tok/s** (table cold); 14,458 / 8.194 s = **1,765 tok/s** | **~1,811 tok/s** (19,217 tokens with tools, the brain's 11-10 first warm: 424) | 775 / 799 tok/s |
| decode, 256 tokens (`ignore_eos`, streamed) | **21.67 tok/s** | (no same-conditions reading) | 23.67 tok/s |
| replay decode median, cold / warm | 23.18 / 23.50 tok/s | | 23.62 |
| first token, 40 turns, seal cached (14,400), tail median 24 tokens | **cold pass median 0.252 s** (p90 0.287, max 0.369); **warm 0.258 s** (max 0.303) | | tail prefill median 249 ms |
| wall per turn, median / max | 0.90 / 18.34 s cold; 0.85 / 2.86 s warm | | 1.08 / 2.13 s |
| errors; finish | 0 / 80; 80 stop | | 0; 40 stop |
| **loops** (424's rule, `bench/424/loops.py`) | **0 / 40 cold, 0 / 40 warm** | | **0 / 40** |
| output tokens median / max | 16.5 / 403 cold; 13.5 / 58 warm | | 19.5 / 46 |
| `[EMOTION:` tag present | 28 / 40 cold; 31 / 40 warm | | 38 / 40 |

Notes on the table:
- Runs after load took 151.4 s; ten minutes was the ceiling, as in 424.
- The first-token warm pass equals the cold one to within 6 ms median: the table's page-ins do not
  show at this tail size.
- The one place they cost is the first uncached seal (1,375 against 1,765 tok/s on the second run).
- Commands: prefill = `prompt_tokens / wall` of a 1-token non-streamed request; decode =
  `(completion_tokens - 1) / (last - first content chunk)`; loops and medians = `python3 -I
  bench/424/loops.py raw/turns-E.jsonl raw/turns-E-warm.jsonl`; memory = `awk` over the raw tsv/txt.

**Two cold-pass outputs are planning prose in `content`**: turn 19799 (403 tokens, "The user is
asking me to put music on ...") and 21624 (300 tokens). Thinking was off, `reasoning` was empty, and
neither is a loop. There were none in the warm pass and none in 424's C. This is probably the
temperature-1.0 generation_config rather than the table, but it is unattributed. Ryan reads
`turns-E.jsonl` against `bench/424/raw/turns-C.jsonl`.

## (4) After

- 18:08:12Z: the client finished. 18:08:14Z: `docker stop qwen38-flash-bench434` rc 0.
  18:08:15Z: `docker rm qwen38-flash-bench434` rc 0, **removed by name**; `docker ps -a` shows no
  bench434.
- 18:08:15Z: `docker start qwen38-flash` rc 0. 18:17:27Z: Tier A `/v1/models` 200, and the
  `b434-guard.timer` was disarmed on that 200 (`raw/window.log`).
- The engine was down from 17:45:56Z to 18:17:27Z.
- Brain `/health` (18:18:47Z): **status `ok`**, `engine_verification.status verified`,
  `started_at 18:08:15.096Z`, **`reverified: 1`** (426's reverify fired), block_agrees and
  lock_agrees true.
- `python3 tools/hexapod-bootcount.py "2026-11-11T18:08:15Z"` (the engine restart; live tree):
  **WARNING 2, ERROR 0**:
  - `engine verification: engine boot verification unavailable`
  - `boot probes: engine_boot did not land at boot; re-attempting every 120 s`

  Both are the brain seeing the engine still loading. At Tier A 200
  (`"2026-11-11T18:17:27Z"`): WARNING 0, ERROR 0, clean.
- During the outage the brain logged 15 `prefix warm failed (tier a is not answering)`, 10
  `history: the reseal failed` and 1 `recall: gateway.embed failed`. It also logged 14
  `gaze feed: stale`, which started 17:27Z, before the window.
- Failed user units: only `update-notifier-crash`. brain and hexapod-memwatch are active.
- Nothing was deleted but the 0c list and the bench container. `~/bench-archive/434/{hf,out}` stay
  (104.3 GB + 107.0 GB of new blocks); 125.96 GB is free.

## Reading

- On speed, E is the live engine: the same 70.98 GiB load, ~81-82 GiB CUDA, ~1,765 tok/s warm
  prefill on the 14.4k seal, and ~23 tok/s decode. That is twice 424's llama.cpp prefill.
- Its costs:
  - 1.93 GiB less KV cache (548k against 699k tokens, still 2.09x a full 262k context).
  - A 47.7 GiB page-cache table instead of 26.8 GiB.
  - A slower first cold seal.
- On the table itself, FP8 per-tensor is 3.6x closer to the BF16 original than the live NVFP4 is
  (2.66% against 9.5% RMS), and it flushes almost nothing to zero (against 6.8%).
- **Pin swap:** a swap would cost nothing measurable in speed and fits beside the brain. Whether it
  is worth doing rests on Ryan's read of `turns-E.jsonl` against `turns-C.jsonl` and the robot,
  because these 40 turns ran at the checkpoint's generation_config, not 424's sampling. The swap
  itself is a later brief through `live_plan.py`.

## Audit rows

No row in `docs/architecture/personality.md` changed (section 3.7 included). This is a screen of a
candidate engram, and nothing the robot runs moved.

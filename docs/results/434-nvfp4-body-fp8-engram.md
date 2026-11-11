# 434: the live body with a BF16 (or FP8) engram on the live runtime: STOPPED at step (0)

Brief: `docs/tasks/434-an-nvfp4-body-with-an-fp8-engram.md` (amended 04:43Z, decision 163: arm D,
the live body with the original BF16 engram, no re-quantization). The box is gx10-1, driven from
gx10-2 over SSH. Reads were taken 2026-11-11 ~16:55Z-17:01Z. Raw files are in `bench/434/raw/`.
**Result: STOP at step (0).** (0a) does not admit arm D, and (0b) refuses the download. Nothing
was downloaded and nothing was built. **The live engine was never stopped**: no guard was armed,
no bench container was created, and no turns were run.

## Versions

| what | value | read by |
|---|---|---|
| live container | `qwen38-flash`, image `sha256:d464f3b466fa` = `vllm/vllm-openai:qwen38-flash-next` (created 2026-08-26), running since 2026-11-11T05:34:05Z | `docker inspect` |
| MiaAI runtime | `~/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0-d8/files/*`, bind-mounted read-only OVER the image's vLLM files (so these are the code that runs, not the image copies); sha256 of each file in `raw/step0-reads.txt` | `docker inspect .Mounts` |
| PLE env | `VLLM_PLE_CPU_OFFLOAD=1`, `VLLM_PLE_PACKED_TABLE_DIR=/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4`, `VLLM_USE_V2_MODEL_RUNNER=1` | `docker inspect .Config.Env` (PLE/HOST/V2 values only; other keys by name) |
| live checkpoint | `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` snapshot `7c4f1bc1a2d6`, `text_config.ple_embedding_dtype: "nvfp4"`; engram in 17 of its 36 shards (257 tensors) | `config.json`, `model.safetensors.index.json` |
| original | **`Qwen/Qwen3.8-Flash-Next`**. Source: the live README's `base_model:` line 2, `base_model_relation: quantized` (line 3). `_name_or_path` is empty (`""` in `text_config`; absent at the top level). The README pins revision `de4b8e4d43b9`; HF `main` reads `812d96e10a0d` today, and the index was fetched at the README pin | `raw/step0-reads.txt`, `raw/hf-model.json` |
| live tree | gx10-1 `/home/ryan/Repos/Hexapod` at `fe46e838` (read only) | `git log -1` |

## (0a) Where the runtime puts `ple.ple_embedding.ngram_embedding`

**It is host-mapped and not a device buffer, but only for NVFP4 or per-tensor FP8. BF16 is not free.**

- **Placement.** With `VLLM_PLE_CPU_OFFLOAD=1` the table belongs to a separate CPU offload worker.
  `files/ple_offload/worker.py:538` reads `mm = np.memmap(path, dtype=np.uint8, mode="r", ...)`, and
  `:541-545` applies `madvise(MADV_RANDOM)`. `:549-550` wraps it as `torch.from_numpy(mm)`
  ("zero-copy, file-backed, evictable"), and `:557` frees the anonymous weight. Each step gathers
  only the touched rows (`ple_layer_patched.py:686-697`: `_ple_prefetch_rows` posix_fadvise, then
  `index_select` from the mmap) into a pinned host buffer (`worker.py:660-668`,
  `pin_memory=True`), which is then copied to the GPU. Live today: one packed table of
  28,800,138,240 B, which is 320,001,536 rows x 90 B (80 B of codes + 10 B of FP8 scales, head_dim
  160), in the page cache. So the table's width never costs CUDA memory, as 424's arm C found under
  llama.cpp.
- **Dtype: only two storage dtypes are packable, and BF16 is not one of them.**
  - `build_ple_packed_table.py:70-82` accepts `U8` (NVFP4 codes plus per-shard scales) or `F8_E4M3`
    with ONE global scale (`:79` asserts `"FP8 PLE scale must be per-tensor"`). Any other dtype
    exits at `:81-82` (`unrecognized PLE shard dtype`).
  - `worker.py:516-523` (`_attach_packed_table`): for an unquantized table (`packed_row_width`
    None) it raises at `:519-520` unless `emb.weight.dtype == float8_e4m3fn`, which gives
    `"unsupported packed dtype"` for BF16.
  - With no packed table, `worker.py:405-407` logs `"no packed table ...; loading shards into
    RAM"`. The BF16 table then becomes ~102.4 GB of anonymous memory in the offload process
    (320,001,536 x 160 x 2 B), on a 121 GiB box that also holds the ~55 GiB body. That is a
    certain OOM of the live units, not an arm.
  - The method selector `ple_layer_patched.py:391-458` maps `ple_embedding_dtype` "nvfp4" or "fp8"
    (or ModelOpt mixed NVFP4/FP8) to the packed methods; anything else returns None, which is the
    unquantized path above. The table is special-cased, as the brief expected, but only for these
    two formats.
- **So:**
  - **Arm D cannot run on the unpatched live runtime.** Serving BF16 host-mapped needs a code
    change to the MiaAI loader: a BF16 branch in `_attach_packed_table` and in the builder. The
    gather (`index_select` into a `.view(torch.uint8)` buffer) is dtype-agnostic. That patch is a
    runtime change outside this measurement.
  - **Arm E is the only arm the runtime serves as it is, and only as per-tensor FP8.** That is the
    NVIDIA layout (one global `ngram_embedding.weight_scale`). The brief's per-row-scaled e4m3 is
    rejected at `build_ple_packed_table.py:79`.

## (0b) Disk and the original's shards

- Free on `/` (the NVMe, `/dev/nvme0n1p2`): **115,644,665,856 B (115.6 GB; `df -h` 108G)**, from
  `df -B1 /`. `~/.cache` and `~/bench-archive` are on the same filesystem.
- The original's `model.safetensors.index.json` (at the README pin, sha256 `99e81524...`):
  - All 128 `ngram_embedding.shard_N.weight` tensors sit in **33 files, `model-00005` to
    `model-00037-of-00131`**, totalling **104,298,732,704 B (104.3 GB)**. Sizes come from the HF
    tree API (`raw/hf-tree.json`).
  - `-00005` carries 15 other tensors and `-00037` carries 18. The original has no
    `ngram_embedding.weight_scale` (BF16).
  - Per-file list with LFS oids: `raw/ngram-shards.tsv`. The repo is public and ungated
    (`raw/hf-model.json`), so no token was needed or touched.
- The rule is that the shards plus the output plus 50 GB must fit:

  | arm | shards | output | + 50 GB | needs | free | verdict |
  |---|---|---|---|---|---|---|
  | D (BF16 packed) | 104.3 | 102.4 | 50 | **256.7 GB** | 115.6 | refuse |
  | E (FP8 packed, 160 B/row) | 104.3 | 51.2 | 50 | **205.5 GB** | 115.6 | refuse |
  | download alone | 104.3 | 0 | 50 | 154.3 GB | 115.6 | refuse |

  The output is the packed table the runtime mmaps. The hard-linked body adds no blocks, and an
  arm-E checkpoint may need FP8 shards on top, so these are lower bounds. **Download refused.**
  Deleting anything to make room is outside the brief.

## Steps (1)-(4)

Not run: the STOP condition of step (0) was met. No bench container `qwen38-flash-bench434` was
ever created, the engine was not stopped, and the brain was not touched.

| | live (NVFP4 engram) | 424 C (llama.cpp, BF16 engram mmap) | 434 |
|---|---|---|---|
| fit | yes, ~80 GiB CUDA (424's engine-up snapshot) | yes, 62.8 GiB CUDA | not loaded |
| prefill | ~1,811 tok/s (19,217 tokens, 424's reading) | 775 / 799 tok/s | not measured |
| decode | (no same-conditions reading) | 23.67 tok/s | not measured |
| loops / 40 | n/a | 0 | not run |

## After

- `curl http://127.0.0.1:18800/health` on gx10-1: `status ok`, `engine_verification.status
  verified` (repo `local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, snapshot `7c4f1bc1`).
- Tier A `/v1/models` gives 200, and `qwen38-flash` is `running` since 05:34:05Z, untouched.
- There was no restart, so there is no bootcount window and 426's reverify had nothing to fire on.
- Nothing was deleted. On gx10-1, `~/bench-archive/434/` holds only `hf/model.safetensors.index.json`
  and `raw/` (the index, tree and model metadata, about 230 KB).

## What would unblock it (for planning)

1. **Space.** Every arm needs >= 90 GB more free on `/`, or a second disk. Alternatively,
   **424's BF16 GGUF table is already on disk**:
   `~/bench-archive/424/hf/engram/Qwen3.8-Flash-Next-engram-BF16.gguf_file`, 102,400,491,712 B.
   Taking it as the source, after checking its rows bit-for-bit against the original's
   safetensors, needs no download. Arm E (51.2 + 50 = 101.2 GB) would then fit in 115.6 GB; arm D
   (102.4 + 50) would not.
2. **For arm D, a runtime patch** (BF16 in `_attach_packed_table` and in the builder), its own
   brief. Arm E is servable as it stands, as per-tensor FP8.

## Audit rows

No row in `docs/architecture/personality.md` changed (section 3.7 included). No arm ran, so there is no
measurement to move one.

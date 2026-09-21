# Task 58: local-inference-lab/Qwen3.8-Flash-Next-NVFP4, the swap not taken

Brief: `docs/tasks/58-lil-nvfp4-swap.md`. Part A (gx10-2, the fetch) is
gx10-2's to write in its own section. This file's Part B was written on
gx10-1 from source reads alone. **No boot was taken and no bytes were
received.** The engine stays on arm C (results 56).

Sources: every code line below was read from files pulled out of the two
images by the throwaway pattern (`docker create`, one named file copied to
`/dev/shm/t58src/`, `docker rm`, never started):

- vendor `qwen38-flash-dgx:video-embeds-2`: `site-packages/vllm_ple_mmap.py`
  (byte-identical to `~/Repos/qwen3.8-Flash-DGX/src/vllm_ple_mmap.py`, `cmp`
  clean), `vllm/models/qwen3_8_flash_next/nvidia/ple_layer.py`, and
  `vllm/model_executor/layers/quantization/modelopt.py`;
- recipe `spark-exl3-qwen3.8-flash-next:local`: the same `ple_layer.py` and
  `modelopt.py` paths, plus `vllm/models/qwen3_8_flash_next/nvidia/ple_mmap.py`.

Below, "vendor" and "recipe" name those files.

# gx10-1

## Part B

### B.1 The checkpoint's layout (gx10-2's read)

This is gx10-2's read of the index and of model-00002's own safetensors
header, cited here and not re-read on gx10-1:

- `local-inference-lab/Qwen3.8-Flash-Next-NVFP4` @`7c4f1bc1`: public, 50 files, 98.62 GiB, 36 shards.
- modelopt `MIXED_PRECISION`:
  - mxfp8 group 32 on attention, the shared experts and vision;
  - nvfp4 group 16 on the routed experts;
  - w4a16 nvfp4 on the MTP experts and vision fc2.
- **No separate PLE file.** The PLE n-gram table is NVFP4 inside the shards: 266 PLE-like tensors across 18 of the 36 shards.
  - `…ple.ple_embedding.ngram_embedding.shard_N.weight` is U8 `[2500012, 80]`.
  - Each has a per-group `shard_N.weight_scale`, F8_E4M3 `[2500012, 10]`: 16 four-bit values per FP8 scale.
  - There are 128 of each, and one `weight_scale_2`.

**The geometry was corroborated on both boxes.** 2,500,012 × 128 =
320,001,536 rows. That is exactly the row count the vendor loader logs for
RadixArk's FP8 table:

> `PLE mmap: layer 1, 128 shards, 320001536 rows x 160 B (47.7 GiB on disk), dtype F8_E4M3, 32 workers`

(`bench/56/gx10-1/boot-armA-container.log:284`)

**Size.** The table is about 26.8 GiB in-shard (320,001,536 × (80 + 10) B).
The old separate FP8 table's rows are 47.68 GiB. nvidia's file is 50.03 GiB;
the 2.35 GiB difference is unmeasured, and gx10-2 said so.

### B.2 Both images take the checkpoint's quantisation at the model level

Case-insensitive `grep -c` over each image's `modelopt.py` gives the same
counts in both:

| image | `MIXED_PRECISION` | `mxfp8` | `w4a16` |
|---|---|---|---|
| vendor | 5 | 112 | 32 |
| recipe | 5 | 112 | 32 |

The two files are not byte-identical: they first differ at line 1582, and
they are 2,435 and 2,444 lines long. Both carry the `MIXED_PRECISION` config
class (vendor `modelopt.py:2144`, `"""Config class for ModelOpt
MIXED_PRECISION.`).

**The model-level quantisation is not the blocker. The PLE table is.**

### B.3 The two refusals, at named lines

**Recipe (`ple_mmap.py`).** The table is found under the model path
(`resolve_model_path(model_config)`, `:1392`) by `_SHARD_RE` / `_SCALE_RE`
(`:121-126`). No environment variable redirects it: there is no `_DIR`
anywhere in `ple_mmap.py` or `ple_layer.py`. With mmap on, the check runs at
construction: `ple_layer.py:320` `ple_mmap.validate_shards_for(…)` →
`:1407` `_validate_layer_shards(…)`. That check has three walls, in this
order:

- **Width** (`:1255-1259`). This fires first on this checkpoint:
  ```
  if layer_shards.cols != head_dim:
      raise RuntimeError(
          f"PLE mmap: layer {layer_idx} shard width {layer_shards.cols} "
          f"!= head_dim {head_dim}"
  ```
  → `shard width 80 != head_dim 160`.
- **Dtype** (`:1260-1267`). `_PLE_DTYPES` (`:103-110`) is `{"F8_E4M3", "BF16"}` only, so U8 would be refused as
  `shards have unsupported dtype 'U8'; only ['BF16', 'F8_E4M3'] are supported`.
- **Scale size** (`:1292-1298`). The scale must be one scalar:
  `… expected {expected_nbytes} for a single {scale_dtype_str} scalar — per-channel PLE scales are unsupported; export a single global scale for this layer`.
  This checkpoint would not reach it: its scales are named `shard_N.weight_scale`, which `_SCALE_RE` does not match.

With mmap off, `ple_layer.py:333-341` builds a resident
`VocabParallelEmbedding(padded_vocab_size, self.head_dim, params_dtype=…)`.
Its quant method (`:196-202`) is FP8 only when `_resolve_quant_algo(prefix) ==
"FP8"`, and `None` otherwise. At BF16 that is 320,001,536 × 160 × 2 B =
**95.37 GiB resident**, allocated before any weight streams. The shard shape
check then refuses the rows:

```
if tuple(loaded_weight.shape) != expected_shape:
    raise ValueError(
        f"Shape mismatch for PLE embedding shard {shard_index}: "
```

(`ple_layer.py:784-789`: expected `(2500012, 160)`, got `(2500012, 80)`)

**Vendor (`vllm_ple_mmap.py`).** `_find_shards` reads the index `weight_map`
(`:325-333`) with this regex:

```
rf"layers\.{layer_idx}\.ple\.ple_embedding\.ngram_embedding\.shard_(\d+)\.weight$"
```

(`:318-320`) and a scale regex matching only `…ngram_embedding\.weight_scale$`
(`:321-323`). `_setup_table` then applies two checks:

```
if cols != self.head_dim:
    raise RuntimeError(f"PLE mmap: shard width {cols} != head_dim {self.head_dim}")
if dtype_str not in _TABLE_DTYPES:
    raise RuntimeError(f"PLE mmap: unsupported shard dtype {dtype_str}")
```

(`:540-543`). `_TABLE_DTYPES` (`:67-78`) is F8_E4M3, F8_E5M2, BF16 and F16.
The scale is one scalar: `_read_scale` unpacks `raw[:4]` or `raw[:2]` and
nothing more (`:374-386`). With mmap off, the stock path is the same as the
recipe's: `_get_ple_embedding_quant_method` returns `None` for any non-`Fp8Config`
(vendor `ple_layer.py:193-194`), giving about 95 GiB resident BF16 and then
the shard shape check (`ple_layer.py:511-516`).

**Order, read from the code (not run).** The wrapper's `load_weights` calls
`orig_load_weights(self, rest)` at `:518` *before* `_setup_table(self)` at
`:519`, and on this checkpoint `rest` already holds the 128
`shard_N.weight_scale` and the `weight_scale_2` (see B.5). So on the vendor
build, `:540` stands in the code but is reached only if the stock loader has
not already raised on those names. Which of the two fires first on a real
load is **not established**. Either one fires before serving.

**Neither loader has a path for group-scaled NVFP4 PLE rows.**

- Both take one scalar scale per layer.
- Both dequantise with one scalar multiply, and only when `is_fp8(embeddings)` is true:
  `return embeddings.to(output_dtype) * weight_scale.to(output_dtype)` (vendor `ple_layer.py:640`, recipe `ple_layer.py:926`).
- Both width-check against 160.

Neither mis-reads silently: every path above raises.

### B.4 The decision not to boot

**No outage was taken to reproduce a refusal the code states at named lines.**
Our two builds lack an NVFP4 group-scaled PLE path. The checkpoint itself
runs on a GB10 under some runtime. Ryan: "This model is confirmed running on
this device, but I have no details." A refusal here is a limitation of our
build, not of the checkpoint.

### B.5 Option 3, considered and dropped

**The idea.** Serve RadixArk's FP8 PLE table beside this checkpoint through
the vendor's override:

```
# VLLM_PLE_MMAP_DIR: serve the table from a different directory than the
# checkpoint (e.g. an FP8 copy of the table on local NVMe).
model_path = os.environ.get("VLLM_PLE_MMAP_DIR") or self._ple_mmap_model_path
```

(`vllm_ple_mmap.py:525-527`)

**It also refuses at load, on the checkpoint's own group scales.** The
wrapper's name filter:

```
for name, w in weights:
    if name.startswith("ngram_embedding.shard_") and name.endswith(".weight"):
        loaded.add(name)  # served from disk, never materialised
        continue
    if name == "ngram_embedding.weight_scale":
        self.register_buffer(
            "_offload_weight_scale",
            ...
        continue
    rest.append((name, w))
loaded.update(orig_load_weights(self, rest))
```

(`:505-518`)

The filter drops only `shard_N.weight` and the exact name
`ngram_embedding.weight_scale`. `shard_N.weight_scale` ends in `_scale`, not
`.weight`, and `weight_scale_2` is not the exact name. So all 129 go to the
stock `load_weights` (vendor `ple_layer.py:450`). There they fall through the
shard branch (`:491`, which needs `.endswith(".weight")`) into
`regular_weights` → `AutoWeightsLoader(self).load_weights(regular_weights)`
(`:529-530`).

The module has no parameter by those names. The wrapper constructs it with
`quant_config=None` and swaps in `_MmapNgramEmbedding` (`:473-484`), whose
docstring says it has "No ``weight`` attribute on purpose" (`:255`) and which
registers no parameters.

The vendor README records loading dying on an unmatched PLE scale, in a
different path (CPU offload under `modelopt_fp4`): "the FP8 PLE shards are
rejected and loading dies on `ngram_embedding.weight_scale`"
(`~/Repos/qwen3.8-Flash-DGX/README.md:562-564`). That is the same family, not
the same name. That AutoWeightsLoader raises on `shard_N.weight_scale` here
is read from the code and **not run**.

**Option not taken.** A patched name filter: when `VLLM_PLE_MMAP_DIR` is set,
drop the checkpoint's `shard_N.weight_scale` and `weight_scale_2` as well,
delivered as a bind-mounted override of `site-packages/vllm_ple_mmap.py`.
Planning rejected it as two unknowns for one try:

- a live loader patch;
- a PLE table of unestablished numerical provenance. The geometry match is not a numerical match. The table would be RadixArk's until someone establishes that both were quantised from the same base table.

### B.6 What comes next

The model card's discussion names MiaAI-Lab's runtime:
`github.com/MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark` @`e74e7af9`, the
original that the vendor image reimplements. It serves this revision on an
ASUS Ascent GX10 with:

- vLLM `0.1.dev20073+g8e685d198` (the same version string as our recipe image);
- 262144 context;
- FP8 KV;
- MTP 3;
- max-num-seqs 8.

gx10-2 builds it and smoke-boots it on its own box. Only a build that served
and answered comes to gx10-1. The engine stays on arm C meanwhile.

**One open conflict, stated as it stands.** Receiving the checkpoint while
arm C serves would breach CLAUDE.md's page-cache rule: it is a bulk write on
the engine's NVMe while the engine serves. So the receipt happens inside the
swap outage, as the brief specifies.

### What was not measured

- No boot was taken on this checkpoint by gx10-1, under either image. Every refusal above is read from source, not observed.
- It is not established which refusal fires first on the vendor build: the stock loader on `shard_N.weight_scale` (`:518`), or `_setup_table`'s width check (`:540`).
- It is not established that AutoWeightsLoader raises, and with what message, on the checkpoint's shard scales. vLLM's `AutoWeightsLoader` source was not read.
- No checkpoint bytes were received or hashed on gx10-1. The layout in B.1 is gx10-2's read.
- The numerical validity of any cross-checkpoint PLE table (RadixArk's FP8 rows beside this checkpoint) is not established.
- The 2.35 GiB between nvidia's 50.03 GiB PLE file and the 47.68 GiB of rows is not accounted for.
- MiaAI-Lab's runtime has not been built or run by this project.

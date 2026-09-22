# Task 58: local-inference-lab/Qwen3.8-Flash-Next-NVFP4, the swap not taken

> Current gx10-1 state correction, 2026-09-22 07:17Z: the historical arms/boots
> below are unchanged evidence. Task59 now serves the retained task58 model/
> revision with seqs8, batch8192, captures1..8, MTPoff, context262144, block1600;
> KV13.15GiB/1,022,816 tokens/3.90x. See `59-prefill-and-sequence-budget.md`.
> The prior task58 boot3 is retained stopped for rollback.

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

## Part B (cont.) — the swap, on MiaAI's runtime

Written after the window, from `bench/58/gx10-1/B-*` and the brain's ledger.
**This supersedes the file's opening lines (“No boot was taken and no bytes
were received”), B.6's “The engine stays on arm C meanwhile”, and the last
line of “What was not measured” above.** Those were true when written. They
are left as written, and this section records what changed.

### B.7 The runtime, and why this one

Both of our builds refuse the in-shard NVFP4 PLE table at named lines (B.3).
So the swap ran on the runtime the model card's discussion names:
MiaAI-Lab's `github.com/MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark`
@`e74e7af934c1` (B.6), the original that the vendor image reimplements.

- **Image.** Stock `vllm/vllm-openai@sha256:fc120ece…05bf8`, tagged
  `vllm/vllm-openai:qwen38-flash-next`, local id `sha256:d464f3b4…`.
  - All 32 of its layers were already on gx10-1 inside the recipe image.
  - The layer-list fingerprint (sha256 over the RootFS digests) read
    `08e7f1c1…` over 32 layers, which matches gx10-2's statement
    (`B-stock-image-fingerprint-expected.txt`). The check was seen to fail
    first: all 57 of the EXL3 image's layers give `ef2522d9…`
    (`B-launch-plan.md` step 3).
  - The pull by digest at 17:42:19Z answered `Status: Image is up to date`
    (`B-window.log`), so it fetched only the manifest and config.
- **Patches.** MiaAI's own, applied by its own `start.sh --no-launch`. It ran
  under `env -i` from a `git archive` stage copy
  (`~/.cache/qwen38-mia-runtime/e74e7af934c1`, 33 tracked files
  `cmp`-identical to the commit). The clone is never written.
  `start.sh:414`'s `pgrep -f "ComfyUI/main.py"` runs even under
  `--no-launch`. It is named in the script's header and was not removed.
- **`.env`.** gx10-2's smoke-tested `bench/58/gx10-2/B-smoke-boot.env`, byte
  for byte (sha256 `3cc49e6e…`, `HOST_RESERVE_GIB` 30, no `HF_TOKEN` line).
  start.sh derived GMU 0.753 and `--memory 96g` from MemTotal 121.63 GiB, the
  same as gx10-2's attempt 3.
- **Our deviations, D1 to D6, on the written command only**
  (`deploy/qwen38-mia-recreate.sh` header). The staged diff of
  `.last_launch.sh` against the argv that runs (`B-stage-only.log`, and again
  in `B-launch.log`) is exactly this:
  ```
  5c5,7        < vllm-t58-smoke      > qwen38-flash / --restart / no      (D3, D6)
  98a101,103   > --scheduling-policy / priority / --enable-log-requests   (D5, D4)
  100c105      < 0.0.0.0             > 127.0.0.1                          (D1)
  102c107      < 8899                > 18300                              (D1)
  ```
  - D2 (`--served-model-name qwen3.8-flash-next`) and
    `--enable-prompt-tokens-details` are start.sh's own (`:655`, `:654`).
    They were checked, not added.
  - D1 is a flag inside a `--network host` container, so docker does not
    enforce it. The header says so, and the watch reads `ss` after the boot.
- **gx10-2 smoke-booted this runtime first** on its own box
  (`bench/58/gx10-2/C-engine-lines-attempt3.txt`):
  - block 1664 (padding 0.48 %);
  - KV 12.51 GiB, 834,760 tokens, 3.18× at 262,144;
  - the PLE mmap table attached;
  - init 76.68 s;
  - three fixed prompts answered (`C-three-prompts.txt`: “Tokyo”, “1081”,
    and a two-sentence summary, all `finish_reason: stop`).

### B.8 The window, in order

The stamps are from `B-window.log`, `B-receipt.log`, `B-ple-build.log` and
`B-launch.log`.

| stamp (Z) | step |
|---|---|
| 17:41:40.696 | Outage announced. MemAvailable 10.19 GiB, pressure `some avg10=0.00`. |
| 17:41:40 | Arm C's identity captured (`B-armC-identity-20260921T174140Z.json`: `spark-exl3-qwen3.8-flash-next:local`, `sha256:22579bd7…`, running since 08:15:09Z, `unless-stopped`, restarts 0). |
| 17:42:05.339 | Arm C stopped (`Exited (0)`). MemAvailable 113.18 GiB with it down. |
| 17:42:19 | Pull by digest (“up to date”), tag, fingerprint MATCH. `df /` 181G free. |
| 17:42:30.505 | Receipt starts, into an **empty** HF-cache target. The preflight read “target holds 0 regular file(s) at depth 1 (of 50 expected)”. |
| 17:42:30 to 17:44:11 | 50 `GET` lines (`grep -c '     GET http' B-receipt.log` = 50), serial over the link from `192.168.200.2:8055`. Summary: “50 size+sha256 ok, 0 size-only, 0 missing, 0 wrong size, 0 wrong hash”. 38 hashes come from the hub's LFS oid; 12 are transfer-only; no release manifest. |
| 17:45:38.647 to 17:46:09.889 | Packed PLE table **rebuilt on gx10-1** from the verified checkpoint with MiaAI's `files/build_ple_packed_table.py`, in a detached `--user` service: “128 shards x 2500012 rows x 90 B = 26.82 GiB (dtype=U8) … done in 31s”. |
| after the build | `sha256sum -c` against gx10-2's committed `T58-ple-table-MANIFEST.sha256` (3a8ff99f) read `packed_u8: OK` and `packed_u8.json: OK`, binary `27fa5c08…` and sidecar `682f7178…`. |
| window | `refs/main` written by `printf %s`: 40 bytes, last byte `d`, no trailing newline. Offline `snapshot_download` on the host resolved to the snapshot path. |
| 17:46:41 to 42 | `STAGE_ONLY=1`: the diff in B.7, all invariants `ok`, “all checks pass”. |
| 17:47:20.926 | Launch. Start line 17:47:21Z: MemAvailable 112.75 GiB, pressure `some avg10=0.00`. Container `1fc03ed5…`. The memwatch and restart-policy transient services started. |

**Two records disagreed on the receipt, and gx10-1's 50 of 50 stands.**
gx10-2's committed access log showed 19 file GETs against gx10-1's 50. gx10-2
traced that to its own sequence (10f55e02, its words): “I ran `git add` on the
serve log two seconds after that line landed -- with the transfer still in
flight -- then `git fetch && git rebase origin/main`. The rebase rewrote the
worktree from that snapshot and replaced the file. The running server's fd
continued appending to the replaced inode, where nothing could read it.” Its
independent evidence was that `vocab.json`'s atime matches gx10-1's last
fetch (17:44:11.86Z) to the millisecond.

**The table match proves two things. Nothing inside the table could.** The
two boxes built the table independently from the same checkpoint and got the
same 28,800,138,240 B binary, so MiaAI's builder is deterministic across
boxes. The binary on gx10-1 was built here from the checkpoint verified here,
which binds it to this box's checkpoint. The table itself records nothing
about its source. The sidecar's `snapshot` field carries the revision since
3a8ff99f.

### B.9 Boot 1: MTP 3, as shipped

The engine's own lines, from `B-launch.log` and
`B-first-boot-20260921T174720Z.log`:

- **Served.** `Application startup complete` at 18:00:03.325Z (docker's
  timestamp on the line). The watch read “UP after 767s”. The outage from
  arm C's stop was 17 m 58 s.
- **Block.** `Setting attention block size to 1664 tokens`, `Padding mamba
  page size by 0.48%`.
- **KV.** `Available KV cache memory: 12.39 GiB`, then `GPU KV cache size:
  827,437 tokens, Maximum concurrency for 262,144 tokens per request: 3.16x`.
  start.sh had predicted about 12.69 GiB.
- **Memory profile.** `gpu_worker.py:919` read 77.53 GiB consumed (weights
  and non-torch), 1.67 GiB peak activation and 0.44 GiB CUDA graphs.
- **PLE.** `PLE offload matched 260 checkpoint tensor(s)` and `mmap table
  attached (320001536 rows x 90 B = 26.82 GiB) [MADV_RANDOM]` at 17:48:53.
  The handoff's count makes this the sixth independent confirmation of the
  row count, and the second from a consumer (gx10-2's attempt 3 was the
  first).
- **Init.** `init engine (profile, create kv cache, warmup model) took
  135.66 s`.
- **Speculative decoding.** `speculative_config=SpeculativeConfig(method='mtp'…`.
- **Listener.** `LISTEN 0 2048 127.0.0.1:18300`, “ok: only 127.0.0.1:18300”.
  The same read lists 22 further listeners that the boot added, on the box's
  global IPv6 address at high ports (`--network host`). What opens them was
  not read.
- **Restart policy.** `B-restart-policy-20260921T174720Z.log` read “18:00:08Z
  200 … after 766s”, then `docker update --restart unless-stopped` exit 0,
  then “read-back … = unless-stopped … exit 0”. Restarts 0.
- **Memory after serve.** The launch log read MemAvailable 15.86 and MemFree
  5.63 GiB at 18:00:09Z, pressure `some avg10=16.54`. The session's reader at
  about 18:13Z read MemFree 2.05 and MemAvailable 13.54 GiB. That is inside
  memwatch's floors (6 GiB available; 2 GiB free, applied only while
  available is under 10) with little room.

**The brain's pin was set at the gate.** The brain was restarted at
18:13:55.396Z; the gate read the last turn at 16:45:16Z, in-flight 0, and 0
engine errors since serve. Two changes (the brain.env diff):

- `BRAIN_PREFIX_BLOCK` 800 → 1664;
- `BRAIN_HISTORY_MAX_BLOCKS` 16 → 8, which is 12,800 → 13,312 tokens.

The brain's start line read `prefix aligned 12855 -> 14976 tokens (+2121
padding, 9 block(s) of 1664 …)`.

**The read.** The instrument is the brain's ledger, `source='model_gateway'`
with `tags.consumer='warm'`, and floor = `(prompt_tokens-1)/1664*1664`:

| t (Z) | TTFT ms | prompt | cached | floor | uncached | |
|---|---|---|---|---|---|---|
| 18:14:07.166 | 6,496.2 | 16,657 | 11,648 | 16,640 | 5,009 | first after the brain restart |
| 18:14:07.303 | 7,551.3 | 16,493 | 11,648 | 14,976 | 4,845 | first after the brain restart |
| 18:16:12.871 | 3,178.5 | 16,493 | **13,312** | 14,976 | 3,181 | settled |
| 18:18:15.074 | 1,957.4 | 16,493 | **13,312** | 14,976 | 3,181 | settled |

- **One whole 1,664 block is withheld on both settled rows.** They cache
  13,312 = 8 × 1,664 against a floor of 14,976 = 9 × 1,664. The uncached
  3,181 is 1,664 plus the 1,517 partial past the floor (16,493 − 14,976).
- Settled warm TTFT was 1,957 to 3,178 ms.
- This is the signature of results 55 D.4/D.5: vLLM's eagle trim
  (`drop_eagle_block`, `single_type_kv_cache_manager.py:769-778`, gated on
  `use_eagle`), as named in the script's D7 header. **MTP 3 on this runtime
  carries the eagle trim too.**

### B.10 Boot 2: MTP 0 (deviation D7)

**How D7 was applied.** `MTP_TOKENS=0` changes one line in the stage's
*copy* of the `.env`: `33c33 < MTP_NUM_SPECULATIVE_TOKENS=3 > …=0`, copy
sha256 `e672208b…`. The committed `.env` was untouched and still
sha256-checked as the base (`B-launch-boot2.log`).

**It was staged into a separate directory**,
`~/.cache/qwen38-mia-runtime/e74e7af934c1-mtp0`. start.sh rewrites
`files/*_patched.py` in place (truncate and write, same inode), and boot 1's
stage was the live container's bind-mount source.

**Against boot 1's argv, start.sh's MTP-0 path changed only two things.**
The diff against gx10-2's `B-launch-command.sh` in `B-launch-boot2.log` shows
them, and the script's D7 header gives the reasons:

- it drops `--speculative-config` (`start.sh:678`, `if MTP > 0`);
- by start.sh's own rule it changes the capture list `[4,8,12,16]` →
  `[1,2,3,4]` (`CUDAGRAPH_CAPTURE_SIZES=auto` is (1+K)·S, `:698-718`).

Nothing else changed. The diff of the written command against the argv that
runs is D1 to D6 again, and nothing more. GMU 0.753 and `--memory 96g` stayed
the same because the cap still binds. start.sh's KV estimate rose to about
14.18 GiB (`B-stage-start-sh-20260921T182455Z.log`).

**The engine's own lines**, from `B-launch-boot2.log` and
`B-first-boot-20260921T182455Z.log`:

- **Outage.** Announced 18:24:30.145Z. The memwatch unit was stopped first,
  then boot 1 at 18:24:55.423Z (MemAvailable 113.37 GiB). Boot 1's identity
  was captured before removal (`B-replaced-identity-20260921T182455Z.txt`,
  exit 0, `unless-stopped`).
- **Served.** `Application startup complete` at 18:36:03.568Z, so the outage
  from the stop was **11 m 8 s**. The watch read “UP after 677s”, and the
  engine read `speculative_config=None`.
- **Block.** `Setting attention block size to 1600 tokens`, `Padding mamba
  page size by 0.25%`.
- **KV.** `Available KV cache memory: 13.86 GiB`, then `GPU KV cache size:
  1,078,881 tokens … 4.12x`.
  - **The block moved with the drafter again, and its memory came back:**
    +1.47 GiB and +30 % tokens against boot 1.
  - `gpu_worker.py:919` read 75.8 GiB consumed, 1.92 GiB peak activation and
    0.07 GiB CUDA graphs.
- **PLE.** `mmap table attached (320001536 rows x 90 B = 26.82 GiB)` at
  18:26:12.
- **Init.** `init engine … took 132.77 s`.
- **Listener.** `127.0.0.1:18300` only. The read again lists 22 more
  listeners on the global IPv6 address, not read further.
- **Restart policy.** `B-restart-policy-20260921T182455Z.log` read
  “18:36:12Z … read-back … = unless-stopped … exit 0”. Restarts 0.
- **Memory after serve.** The launch log read MemAvailable 17.68 and MemFree
  4.73 GiB at 18:36:13Z. The session's reader at about 18:50Z read
  MemAvailable 16.56 and MemFree 3.10 GiB.

**The brain's pin was set at the gate.** The brain was restarted at
18:50:49.313Z. The gate at 18:50:48Z read the last turn at 18:13:55.452Z,
in-flight 0, 0 engine errors since the 18:36:03Z serve, and 0 tracked
changes. One change: `BRAIN_PREFIX_BLOCK` 1664 → 1600. The brain then read
`prefix_tokens 16000` (= 10 × 1,600). `BRAIN_HISTORY_MAX_BLOCKS` stayed at 8,
which is now 12,800 tokens.

**The read.** The same ledger instrument, `ts > '2026-09-21T18:51:00Z'`,
floor = `(prompt_tokens-1)/1600*1600`. These are all five rows:

| t (Z) | TTFT ms | prompt | cached | floor | uncached |
|---|---|---|---|---|---|
| 18:53:04.322 | 959.9 | 17,453 | 16,000 | 16,000 | 1,453 |
| 18:55:05.583 | 897.1 | 17,453 | 16,000 | 16,000 | 1,453 |
| 18:57:06.945 | 955.2 | 17,453 | 16,000 | 16,000 | 1,453 |
| 18:59:08.176 | 893.3 | 17,453 | 16,000 | 16,000 | 1,453 |
| 19:01:09.474 | 874.8 | 17,453 | 16,000 | 16,000 | 1,453 |

- **Cached is 16,000 on all five: at the floor.** No block is withheld.
- The uncached 1,453 is only the partial past the last boundary
  (17,453 − 16,000).
- Warm TTFT was 874.8 to 959.9 ms.

### B.11 Boot 1 against boot 2

| | block | padding | KV GiB | KV tokens | concurrency @262,144 | settled cached vs floor | settled warm TTFT ms |
|---|---|---|---|---|---|---|---|
| boot 1, MTP 3 | 1,664 | 0.48 % | 12.39 | 827,437 | 3.16× | 13,312 vs 14,976 (one block short) | 1,957.4 to 3,178.5 (n=2) |
| boot 2, MTP 0 | 1,600 | 0.25 % | 13.86 | 1,078,881 | 4.12× | 16,000 vs 16,000 (at the floor) | 874.8 to 959.9 (n=5) |

**The TTFT column is not a matched comparison.** The two boots' warms
differ in prompt (16,493 against 17,453) and in uncached tokens (3,181
against 1,453). Each figure is its own boot's warm reading, not a
measurement of MTP's cost or saving on one prompt.

### B.12 The FP4 lines in these boots, and gx10-2's note on them

Counts by `grep -c` on each first-boot log:

| boot | `FLASHINFER_CUTLASS` | `MarlinNvFp4LinearKernel` | `marlin_utils_fp4.py:354` warning |
|---|---|---|---|
| boot 1 | 3 | 2 | 1 |
| boot 2 | 2 | 2 | 0 |

That boot 2 lacks the warning is recorded, not explained.

gx10-2's `bench/58/gx10-2/E-fp4-marlin-why.md` reads the same image and makes
three points. It **retracts gx10-2's own earlier line** that GB10 has no
native FP4.

- **The gate passes.** This GB10 reports capability 121, and
  `cutlass_fp4_supported()` returns True.
- **The routed-expert MoE runs a real FP4 path.** It uses the
  `FLASHINFER_CUTLASS` NvFp4 MoE backend.
- **Only the dense linears go to Marlin.** They are W4A16 (weight-only), and
  vLLM forces Marlin for weight-only NVFP4 on any device
  (`model_executor/kernels/linear/__init__.py:1047-1049`; `:1066-1067`
  filters CUTLASS out before its `is_supported` is asked).

The “Your GPU does not have native support for FP4” warning is emitted
unconditionally on entry to the Marlin preparation path
(`marlin_utils_fp4.py:342-359`). **It is not a statement about this
hardware.** The one SM121-specific exclusion in the selection path withholds
`FLASHINFER_B12X` from auto-selection (`fused_moe/oracle/nvfp4.py:176-179`),
and it did not cost the FP4 path. Nothing in these boots measured what any of
this costs.

### B.13 The state left in, and the way back

**Serving: boot 2 (MTP 0).**

- `qwen38-flash` runs on `vllm/vllm-openai:qwen38-flash-next`
  (`sha256:d464f3b4…`) from the stage `e74e7af934c1-mtp0`, under
  `unless-stopped`, read back at 18:36:12Z.
- MiaAI's `memwatch.sh` runs unchanged as the transient `--user` service
  `hexapod-memwatch-qwen38-flash`. It is an actor: it `docker stop`s the
  container below its floors. **It does not survive a reboot. The container
  does, under `unless-stopped`, so relaunch memwatch by hand** (the script's
  header).
- Stop it with `systemctl --user stop`, always before a graceful `docker
  stop`.
- The brain is on `BRAIN_PREFIX_BLOCK` 1600 and `BRAIN_HISTORY_MAX_BLOCKS` 8.
- **Keep both stage directories.** Delete neither while a container mounts it.

**The way back, step 1: boot 1 (MTP 3).** Stop the memwatch unit and the
container as above. Then run the same file with `MTP_TOKENS` unset:
`IMAGE_ID_EXPECTED=sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a deploy/qwen38-mia-recreate.sh`.
That restages boot 1's directory, which nothing mounts by then. The brain's
pin goes back to 1664, with history 8 (13,312 tokens).

**The way back, step 2: arm C.** Invocation as `B-launch-plan.md` gives it:

```
systemctl --user stop hexapod-memwatch-qwen38-flash
docker stop -t 30 qwen38-flash
MTP_TOKENS=0 KV_CACHE_DTYPE=auto IMAGE=spark-exl3-qwen3.8-flash-next:local \
IMAGE_ID_EXPECTED=sha256:22579bd7fb0f3b2bbb578e2d961f5441d0471968e5f25670399fbbcf2fa3add3 \
MAX_MODEL_LEN=131072 MAX_BATCHED_TOKENS=8192 GPU_MEMORY_UTILIZATION=0.75 \
ENABLE_LOG_REQUESTS=1 SCHEDULING_POLICY=priority \
  deploy/qwen38-exl3-recreate.sh --enable-prompt-tokens-details
```

The brain's pin then goes back to 800 with history 16. Those are the values
the 18:13:55Z diff replaced.

### What was not measured (the swap)

- **No bench.** The brief says “No benchmarks”.
- **Decode rate**, on either boot.
- **Ryan's turns.** None is recorded on either boot here. The 18:50:48Z gate
  read the last turn at 18:13:55.452Z, 56 ms after boot 1's brain-restart
  stamp. What wrote that row was not read, and nothing was re-queried after
  19:01Z.
- **The cost side of the trade.** It is not measured whether MTP 0 decodes
  slower than MTP 3 on this runtime. Boot 2 buys the whole prefix block and
  +1.47 GiB of KV. What it costs in decode is unread.
- **The TTFT difference in B.11.** It is not attributed to MTP. The prompts
  and uncached counts differ.
- **The lock still names EXL3.** The brain's lock line reads `agrees=False`
  (item 34's family). It was not changed in this window.
- **The IPv6 listeners.** The 22 added on each boot were listed, not traced.
- **The warning.** Why boot 2 carries no `marlin_utils_fp4.py:354` warning
  was not read.
- **Where the reads live.** The session's reader outputs (the
  18:00:03.325Z and 18:36:03.568Z stamps, the MemFree/MemAvailable after
  serve, both warm tables) are not under `bench/58/`. The warm rows stand in
  the brain's ledger and re-read with the queries named above.

## B.14 — SECURITY FINDING: the engine's internal sockets listen on the box's public IPv6 address

Raised 2026-09-21 ~19:10Z, after boot 2 served. **D1 holds for the API** (`127.0.0.1:18300`),
but MiaAI's runtime runs `--network host`, and each boot (1 and 2 alike) added **22 TCP
listeners on the box's GLOBAL IPv6 address**, at high ports:

```
[2001:569:be2a:2700:9cd8:c054:b761:3c06]:34449 ... :46741      (22 ports, from `ss -ltn`)
ip -6 addr: 2001:569:be2a:2700:9cd8:c054:b761:3c06/64 dynamic   -- a publicly routable prefix
/etc/ufw/ufw.conf: ENABLED=no
```

These are **almost certainly** vLLM's internal multiprocess-executor and PLE-offload-worker
sockets (ZMQ / torch distributed), bound to whatever `get_ip()` returns. That is inference
from the port pattern and timing: `ss -p` cannot name another user's container processes
without privilege. Such sockets exchange pickled messages, so **if reachable from outside,
this is an RCE-class exposure.** Whether they are reachable depends on the router's inbound
IPv6 policy, which **is not established from this box.** Arm C did not have this: its bridge
networking kept internal sockets inside the container's namespace.

Proposed, none taken at the time of writing: D8 `VLLM_HOST_IP=127.0.0.1` on the written
command (a boot); Ryan's answer on the router's inbound IPv6 policy; and enabling a host
firewall, which needs sudo and is Ryan's decision.

### B.14 (cont.) — D8 taken; the 22 listeners are gone

**Boot 3 = boot 2 (MTP 0) plus D8: `-e VLLM_HOST_IP=127.0.0.1 -e GLOO_SOCKET_IFNAME=lo`.** There
are two knobs because the source read predicted `VLLM_HOST_IP` alone would not move these sockets:
vLLM's `get_ip()` would give 192.168.200.1, and none of the 22 was on it. The global IPv6 is what
the **hostname resolves to**, which is torch Gloo's fallback bind. Against the live boot-2
container the dry-run diff was exactly those two `-e` entries. It was staged into a fresh
directory, because the stage guard refuses any directory a stopped container still mounts.

- **Outage:** boot 2 stopped 19:14:22.513Z; `Application startup complete` **19:24:20.363Z**
  (9 m 58 s).
- **Engine lines:** block **1,600** (unchanged, as expected); KV **14.24 GiB / 1,109,187 tokens /
  4.23×**; restarts 0.
  Dated update2026-09-22: these are boot3 historical KV figures; task59
  now reads13.15GiB/1,022,816 tokens/3.90x at the same block/context.
- **Policy:** proved `19:24:25Z read-back = unless-stopped`.
- **Brain pin:** unchanged at 1600.

**THE PASS CRITERION, READ TWICE.** The script's own check reads `ok: every listener the boot added
is loopback (D8 took)`. An independent `ss -ltn` over both families at 19:24:40Z shows **zero
listeners on 2001:569:…**, against 22 before (`B-listeners-before-D8.txt` and
`B-listeners-after-D8.txt`). The non-loopback listeners left are not the engine's:

```
0.0.0.0:22  [::]:22   sshd
*:3389                 remote desktop
10.0.0.44 / 192.168.88.1 :18792 :18800   the brain (the Pi's LAN, intended)
```

**The engine-side exposure is closed.** Still Ryan's, and not a worker's to change: ufw is
disabled; sshd and the remote desktop listen on all interfaces including the global IPv6; and
whether the router drops unsolicited inbound IPv6 is not established from this box.
**The ownership of the 22 listeners stays an inference** (Gloo, by the source and the knob that
closed them). Unprivileged `ss -p` could not name the container's processes.

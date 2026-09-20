# Task 53 / F3-chunk — second read: is the scheduler block size really 800?
# gx10-1, 2026-09-20.  A READ, not a measurement.  Nothing was sent to 127.0.0.1:18300.
#
# Asked because READ-chunk-bound.md's limit #2 was "the group list is inferred, not read":
# if any kv_cache_group's block size differed, the LCM could be 3200, last_cache_position
# would be 0, and the 2296-token clip would prefill as ONE chunk instead of 1600+696.
#
# Method: `docker logs -t qwen38-flash` and `docker inspect`; single named files copied out
# of image qwen38-flash-dgx:video-embeds-2 via `docker create` (never started) + `docker cp`,
# size-checked in the tar stream, onto /dev/shm, container removed afterwards.  Plus a plain
# host read of the model's config.json at the bind mount /var/tmp/hf-qwen28 -> /hf.

## ANSWER: 800.  Confirmed, and the 3200 alternative is excluded structurally.

--------------------------------------------------------------------------------
## 1. The log does NOT enumerate the groups.  Say so plainly.

`docker logs` over the full startup (container up since 10:27:25Z, 4965 lines) contains
exactly four lines bearing on cache geometry, and no group list, no page-size summary,
no per-group block counts, no `kv_cache_groups` dump:

  2026-09-20T10:36:17.806188133Z [interface.py:915] Setting attention block size to 800
      tokens to ensure that attention page size is >= mamba page size.
  2026-09-20T10:36:17.806207014Z [interface.py:939] Padding mamba page size by 0.25% to
      ensure that mamba page size and attention page size are exactly equal.
  2026-09-20T10:37:54.938187313Z [gpu_worker.py:693] Available KV cache memory: 8.28 GiB
  2026-09-20T10:37:54.942001400Z [kv_cache_utils.py:2258] GPU KV cache size: 331,847
      tokens, Maximum concurrency for 131,072 tokens per request: 2.53x

Two absences are themselves evidence (both are unconditional `logger.info`/`logger.warning`
on the paths that would change a block size):
  - no "Using block size %d for hidden-state cache layer %s" (kv_cache_utils.py:2199)
    => there are no HiddenStateCacheSpec groups.
  - no "Add %d padding layers, may waste at most %.2f%% KV cache memory"
    (kv_cache_utils.py:1238) => every layer bucket divides evenly by the group size.

So route 1 alone cannot settle it.  Route 2 does.

--------------------------------------------------------------------------------
## 2. What the engine actually built — every cache owner enumerated from the code

Model config (host read, `/var/tmp/hf-qwen28/.../config.json`):
    num_hidden_layers 48; layer_types = 36 x linear_attention + 12 x full_attention
    (full_attention_interval 4); ple_layer_ids [2] -> exactly one PLE layer
    num_key_value_heads 2; head_dim 256; indexer_n_heads 4
    linear_num_key_heads 16 / linear_num_value_heads 48 / head dims 128 / conv kernel 4

`Qwen3_8FlashNextDecoderLayer.__init__` (models/qwen3_8_flash_next/nvidia/model.py:171-233)
builds exactly three kinds of KV-cache owner and nothing else:
  - layer_type "full_attention" + indexer_n_heads set -> `Qwen3_8FlashNextQSAAttention`
  - layer_type "linear_attention"                     -> `QwenGatedDeltaNetAttention` (mamba)
  - `(layer_idx+1) in ple_layer_ids`                  -> `Qwen3_8FlashNextPLELayer`

Their specs:
  nvidia/qsa.py:382-390   Qwen3_8FlashNextQSAAttention.get_kv_cache_spec ->
      FullAttentionSpec(block_size=vllm_config.cache_config.block_size, ...)
  model_executor/layers/mamba/abstract.py:67-84  MambaBase.get_kv_cache_spec ->
      MambaSpec(block_size=cache_config.mamba_block_size,
                page_size_padded=cache_config.mamba_page_size_padded,
                mamba_cache_mode=cache_config.mamba_cache_mode, ...)
  nvidia/ple_layer.py:534  `class Qwen3_8FlashNextPLELayer(nn.Module, MambaBase)` — so the
      PLE layer goes through that SAME MambaBase.get_kv_cache_spec.  Its only differences
      are shapes and `is_kv_cache_tp_replicated=True` (ple_layer.py:643-648); not block size.

The vision tower uses MMEncoderAttention (its own encoder cache, log
`encoder_runner.py:120`, budget 16384) and contributes no KVCacheSpec.  MTP is not loaded
(`speculative_config=None`, log line 48), so no draft-model specs.

=> every group's spec block size is either `cache_config.block_size` or
   `cache_config.mamba_block_size`.

## 3. Both of those are 800, and `align` mode welds them together

  platforms/interface.py:912-917  if cache_config.block_size < attn_block_size:
                                      cache_config.block_size = attn_block_size   (logged: 800)
  platforms/interface.py:920-922  if cache_config.mamba_cache_mode == "align":
                                      cache_config.mamba_block_size = cache_config.block_size

Independent arithmetic check that 800 is the real attention block size — it reproduces TWO
logged numbers from the config, not one:

  attn page per token = (K+V) * num_kv_heads * head_size * 2 B (bf16)
                      = 2 * 2 * 256 * 2 = 2048 B
  GDN mamba page      = ssm state 48 * 128 * 128 * 2 B      = 1,572,864
                      + conv state (16*128*2 + 48*128) * 3 * 2 B = 61,440
                      = 1,634,304 B
  interface.py:908-912  attn_block_size = kernel_block_alignment_size
                          * cdiv(mamba_page_size, kernel_block_alignment_size * 2048)
                        = 16 * cdiv(1,634,304 / 32,768) = 16 * 50 = 800      <-- matches log
  interface.py:925-945  padding % = 100 * (800*2048 - 1,634,304) / 1,634,304
                                  = 100 * 4096 / 1,634,304 = 0.2506%  -> "0.25%"  <-- matches log

Both logged numbers fall out of the same page size.  A block size of 3200 would require
mamba_page_size in (3184*2048, 3200*2048] = (6.52 MB, 6.55 MB], four times the actual state,
and would print a different padding percentage.  3200 is arithmetically excluded.

## 4. The only code that can change a group's block size cannot fire here

`resolve_kv_cache_block_sizes` (v1/core/kv_cache_utils.py:608-673):
  - `len(groups) <= 1`  -> `bs = cache_config.block_size * dcp` = 800 * 1 = 800.
    (dcp = decode_context_parallel_size = 1, log line 48.)
  - otherwise -> `math.lcm(*group_block_sizes)` where attention groups are scaled by dcp
    (x1) and mamba groups are not.  All inputs are 800, so the LCM is 800.
Either branch gives 800, so the group COUNT does not matter — only the per-group block sizes.

The single mechanism in this build that can hand a group a block size other than
`cache_config.block_size` is `unify_kv_cache_spec_page_size` (kv_cache_utils.py:1044-1106):

    layer_page_size = layer_spec.page_size_bytes
    if max_page_size % layer_page_size == 0:
        ratio = max_page_size // layer_page_size
        new_spec = replace(layer_spec, block_size=layer_spec.block_size * ratio)

THIS is the falsifier the first read could not rule out — a ratio of 4 would produce 3200.
It cannot fire, for two independent reasons:
  (a) it returns early when `len(page_sizes) <= 1` (:1065-1067), and all pages here are
      exactly equal: the attention page is 800 * 2048 = 1,638,400 B, and every MambaSpec
      carries `page_size_padded = cache_config.mamba_page_size_padded`, which interface.py
      :932-947 set to exactly that same 1,638,400 B — which is what the logged
      "Padding mamba page size by 0.25%" line at 10:36:17.806207014Z records happening.
      `MambaSpec.page_size_bytes` (v1/kv_cache_interface.py:715-724) returns
      `page_size_padded` when set, so GDN and PLE report the identical page despite
      different state shapes.
  (b) even if it did run, the branch that multiplies block_size applies only to a layer
      whose page is SMALLER than the max.  `interface.py:925-926` asserts
      `attn_page_size >= mamba_page_size`, so the attention group always holds the maximum
      and is never the one scaled; MambaSpec is explicitly excluded from that branch
      (:1075-1084) and is padded instead.

Grouping itself never touches block sizes: `_get_kv_cache_groups_uniform_page_size`
(:1114-1256) only buckets and splits layers, and `get_kv_cache_config_from_groups`
(:1368-1453) only computes num_blocks and tensors.  The two alternate dispatch paths in
`get_kv_cache_groups` (:2124-2213) are unreachable for this model:
  - `_get_kv_cache_groups_csa_linear` requires a `CircularBufferSpec` (:1676-1677); QSA
    emits a plain FullAttentionSpec, so `_classify_csa_linear_specs` returns None.
  - `group_and_unify_kv_cache_specs` requires a `SlidingWindowMLASpec` (:1597-1600); none.
And a HiddenStateCacheSpec group, had there been one (there isn't — see the missing log
line), gets `_largest_divisor_at_most(gcd_of_groups, ...)`, i.e. a DIVISOR of 800, which
cannot raise the LCM either.

## 5. The value reaches the scheduler unmodified

  v1/engine/core.py:157-169   scheduler_block_size, hash_block_size =
                                  resolve_kv_cache_block_sizes(kv_cache_config, vllm_config)
                              Scheduler(..., block_size=scheduler_block_size,
                                             hash_block_size=hash_block_size)
  v1/core/sched/scheduler.py:174  self.block_size = block_size   (sole assignment)
  v1/core/sched/scheduler.py:392  block_size = self.block_size
                                  # scheduler block size (LCM of groups) == mamba block size

`hash_block_size` is also 800 (gcd of the same set; `prefix_match_unit` is None — not in
argv, not in the non-default-args echo), so scheduler.py:322-325
`self.hash_block_size < self.block_size` is False and `mamba_partial_cache_hit` is False,
which zeroes the tail_boundary stop.  That reproduces the first read's assumption.

## 6. The arithmetic, re-derived on the same file

  2296-token cold prompt, start=0, prefill_end = max(2296, 2295) = 2296
  scheduler.py:397  last_cache_position = 2296 - 2296 % 800 = 2296 - 696 = 1600
  scheduler.py:401  use_eagle False -> no back-off
  scheduler.py:404  `end (2296) < prefill_end (2296)` is False -> no aligned_end clip
  scheduler.py:419  next_block_boundary stop = 0 (start % 800 == 0)
  scheduler.py:420-424 tail_boundary = 0 (mamba_partial_cache_hit False)
  scheduler.py:432-436 shared-prefix stop = 0
  scheduler.py:439  stops = (0, 1600, 0, 0); min(s for s in stops if 0 < s < 2296) = 1600
  => chunk 1 = 1600 ; chunk 2 = start 1600, 696 tokens, no stop applies.
  **2 chunks: 1600 + 696.**  (At 3200 it would have been last_cache_position = 0, every
  stop filtered out, and one 2296-token chunk.  That case does not arise.)

--------------------------------------------------------------------------------
## WHAT I DID NOT ESTABLISH

1. **I did not read the runtime `kv_cache_groups` object either.**  There is no path to it
   that does not contact the engine.  `EngineCore.get_kv_cache_group_metadata()`
   (v1/engine/core.py:421-437) returns exactly `{"group_idx", "kind", "block_size",
   "sliding_window"}` per group and would settle it by direct observation; reaching it
   means a request, which is refused while another agent is measuring.  What I did instead
   was close the question by exhaustion: enumerate every cache owner the architecture can
   construct, and every code path that can assign or alter a group block size.  The
   conclusion is 800 on all of them, and 800 regardless of how many groups there are.

2. **I could not reproduce "GPU KV cache size: 331,847 tokens / 2.53x".**
   `get_max_concurrency_for_kv_cache_config` (:922-944) = num_blocks / sum over groups of
   cdiv(max_memory_usage_bytes, page_size).  With the structure I derived — 12 attention
   groups at cdiv(131072,800)=164 blocks each, 37 mamba groups at 2 blocks each in "align"
   mode (v1/kv_cache_interface.py:732-733), group_size 1, page 1,638,400 B, ~8.28 GiB —
   I get 5426/2042 = 2.71x, not 2.53x.  No integer num_blocks reproduces 331,847 at that
   blocks-per-request, so my group/memory model is wrong in some detail I did not chase.
   **This does not discriminate 800 from 3200**: a block size of 3200 gives 41 blocks per
   attention group and fails to reproduce 331,847 just as badly.  I am recording it as an
   unreconciled number rather than bending it into agreement — it is the one figure in this
   read I cannot account for, and it bears on memory accounting, not on chunk length.

3. Items 1, 3, 4, 5 and 6 of READ-chunk-bound.md's own "could not establish" list are
   untouched by this read and still stand — in particular the per-step split of the
   1.35-1.55 s, and the warm/prefix-hit case.

## ENGINE CONTACT
**Nothing was sent to 127.0.0.1:18300 or to the container's port 8000.**  No request, no
health check, no /metrics.  Only `docker logs`, `docker inspect`, `docker create` (never
started) + `docker cp` of single named files, `docker rm` of that throwaway container, and
a host-side read of the bind-mounted model config.json.

# Task 53 / F3-chunk — the scheduler's chunk bound on a colliding voice turn
# gx10-1, 2026-09-20.  A READ, not a measurement.  Nothing was sent to 127.0.0.1:18300.

Method: `docker inspect qwen38-flash` (argv + metadata), `docker logs qwen38-flash`,
and single named files copied out of image `qwen38-flash-dgx:video-embeds-2`
(sha256:064c6c1eab08) via `docker create` (never started) + `docker cp <file>`,
size-checked in the tar stream, onto /dev/shm.  Container removed afterwards.
Build string from the log: vLLM `v0.1.dev20073+g8e685d198`.
All `file:line` below are line numbers in the files as copied out of THAT image.

--------------------------------------------------------------------------------
## 1. Live argv + logged non-default args

`docker inspect qwen38-flash --format '{{json .Config.Cmd}}'`, entrypoint `["vllm","serve"]`:

    ... --max-num-seqs 8 --gpu-memory-utilization 0.70 --enable-prefix-caching
        --enable-chunked-prefill --max-num-batched-tokens 8192 ...
        --scheduling-policy priority ... --enable-mm-embeds

Engine's own echo, `docker logs` line 7, `api_utils.py:272` `non-default args:`
    'max_num_batched_tokens': 8192, 'enable_chunked_prefill': True,
    'max_num_seqs': 8, 'scheduling_policy': 'priority', 'enable_prefix_caching': True,
    'enable_mm_embeds': True, 'max_model_len': 131072
and `scheduler.py:246` at 10:27:44:
    "Chunked prefill is enabled with max_num_batched_tokens=8192."

=> **max_num_batched_tokens = 8192. Chunked prefill = ON.**  Both passed explicitly.

NOT passed, therefore at this build's defaults:
  `--long-prefill-token-threshold`  -> 0 (cap disabled)      config/scheduler.py:70
  `--max-num-scheduled-tokens`      -> None -> = 8192        config/scheduler.py:55
  `disable_chunked_mm_input`        -> False                 config/scheduler.py:108
  `--num-speculative-tokens` / speculative_config -> None (log line 48: `speculative_config=None`)
  `prefix_match_unit`               -> None

--------------------------------------------------------------------------------
## 2. This build's defaults for those two, had they NOT been passed

`vllm/config/scheduler.py:43`   DEFAULT_MAX_NUM_BATCHED_TOKENS: ClassVar[int] = 2048
`vllm/config/scheduler.py:49`   max_num_batched_tokens: int = Field(default=DEFAULT_MAX_NUM_BATCHED_TOKENS, ge=1)
`vllm/config/scheduler.py:50-53` """... The default value here is mainly for convenience when
                                 testing. In real usage, this should be set in
                                 `EngineArgs.create_engine_config`."""

So 2048 is NOT the serving default.  The serving default is chosen by device class in
`vllm/engine/arg_utils.py:get_batch_defaults`:
  arg_utils.py:2582-2591  device_memory >= 160 GiB  -> {LLM_CLASS: 16384, OPENAI_API_SERVER: 16384}
  arg_utils.py:2593-2602  >= 70 GiB and not a100    -> {LLM_CLASS: 16384, OPENAI_API_SERVER: 8192}
  arg_utils.py:2604-2612  else                      -> {LLM_CLASS: 8192,  OPENAI_API_SERVER: 2048}
selected at arg_utils.py:2777-2780.  GB10 on this box reports 121.63 GiB free at startup
(`gpu_worker.py:919`), i.e. the >=70 GiB branch, and `vllm serve` is the
OPENAI_API_SERVER usage context => **the default would also have been 8192.**
The 8192 on the command line is not changing anything; it is the default for this box.

`enable_chunked_prefill` default: `config/scheduler.py:74  enable_chunked_prefill: bool = True`,
and in real usage arg_utils.py:2649-2653 sets it from `model_config.is_chunked_prefill_supported`.
It is on for this model either way.

--------------------------------------------------------------------------------
## 3. How many chunks a 2,296-token clip prefill takes TODAY

Measured prompt_tokens for an f8 clip at max_edge 960 = **2296** (F2-raw.json, all 12 rows,
both arms).  The naive answer "2296 < 8192, therefore one chunk" is WRONG on this build.

This is a hybrid mamba model in cache mode `align`, and the scheduler applies a
**block-alignment clip to every prefill chunk before the budget ever matters**:

  v1/core/sched/scheduler.py:316-318
      self.need_mamba_block_aligned_split = (
          self.has_mamba_layers and self.cache_config.mamba_cache_mode == "align")
  log line 37, `config.py:605`:
      "Mamba cache mode is set to 'align' for Qwen4ExpForConditionalGeneration by
       default when prefix caching is enabled"      -> need_mamba_block_aligned_split = True

  v1/core/sched/scheduler.py:970-975 (waiting-queue path) and :578-582 (running path)
      # Apply Mamba alignment before encoder caps.
      if self.need_mamba_block_aligned_split:
          num_new_tokens = self._mamba_block_aligned_split(...)

  v1/core/sched/scheduler.py:366-441  `_mamba_block_aligned_split`
      """Clip a prefill chunk so it ends where Mamba state must be cached."""
      :394  block_size = self.block_size   # scheduler block size (LCM of groups) == mamba block size
      :397-399 last_cache_position = request.num_tokens - request.num_tokens % block_size
               (use_eagle False here, so no extra block backed off)
      :431-437 stops = (next_block_boundary if start % block_size != 0 else 0,
                        last_cache_position,
                        tail_boundary ... , shared-prefix junction ...)
      :439  end = min((s for s in stops if start < s < end), default=end)

block_size for this container = **800**:
  log line 296, `platforms/interface.py:915`
     "Setting attention block size to 800 tokens to ensure that attention page size
      is >= mamba page size."
  platforms/interface.py:921-922
     if cache_config.mamba_cache_mode == "align":
         cache_config.mamba_block_size = cache_config.block_size
  => every group's block size is 800, so LCM = 800 and GCD = 800 in
     kv_cache_utils.py:608-673 `resolve_kv_cache_block_sizes` -> (800, 800).
  Because hash_block_size (800) is NOT < block_size (800),
     scheduler.py:322-325  self.mamba_partial_cache_hit = False  -> the tail_boundary stop is 0.

### The arithmetic (cold prompt, no prefix hit, shared_prefix_boundary = 0)

  budget available to the request = min(token_budget 8192, input_budget - draft_slots 8192) = 8192
  num_new_tokens before alignment = 2296

  chunk 1: start = 0
           prefill_end = max(num_prompt_tokens 2296, num_tokens-1 2295) = 2296
           end = 0 + 2296 = 2296 ; `end < prefill_end` is FALSE -> no aligned_end clip
           next_block_boundary stop: start % 800 == 0 -> 0 (not a stop)
           last_cache_position = 2296 - (2296 % 800) = 2296 - 696 = **1600**
           0 < 1600 < 2296  -> end = 1600
           => **1600 tokens**
  chunk 2: start = 1600, num_new_tokens = 696, end = 2296
           start % 800 == 0 -> no boundary stop; last_cache_position 1600 is not > start
           => **696 tokens**

  **2 chunks: 1600 + 696.  The longest is 1600 tokens.**

`_reserve_prefill_lookahead` (scheduler.py:456-474) is a no-op: speculative_config is None,
so `self.num_prefill_lookahead = 0` (scheduler.py:256, only set non-zero at :265-271).

### Do other requests' tokens share that budget in the same step?  YES.

There is exactly ONE per-step counter, opened once per `schedule()` call and decremented
by every request in both loops:
  scheduler.py:496  token_budget = self.max_num_scheduled_tokens          # = 8192
  scheduler.py:499  input_budget = self.scheduler_config.max_num_batched_tokens   # = 8192
  scheduler.py:523  "# First, schedule the RUNNING requests."
  scheduler.py:700-701   token_budget -= num_new_tokens ; input_budget -= ...
  scheduler.py:747  "# Next, schedule the WAITING requests."
  scheduler.py:1145-1146 token_budget -= num_new_tokens ; input_budget -= ...
  scheduler.py:1184 assert total_num_scheduled_tokens <= self.max_num_scheduled_tokens

So the 8192 is a *step* budget across all requests, not a per-request allowance.  After the
clip takes 1600, 6592 remain in the same step for everyone else.

### The vision encode rides in chunk 1, whole

`_try_schedule_encoder_inputs` (scheduler.py:1544-1700) is called AFTER the mamba clip.
The mm item's embeddings are scheduled in full for whichever step first overlaps the
placeholder range — the item is never split:
  scheduler.py:1652-1655  "# NOTE(woosuk): We assume that the encoder input tokens should
                           be processed altogether, as the encoder usually uses
                           bidirectional attention."
  scheduler.py:1694-1696  num_embeds_to_schedule += num_encoder_embeds
                          encoder_compute_budget -= num_encoder_embeds
`disable_chunked_mm_input` is False, so the rollback at scheduler.py:1636-1647 does not fire.
The encoder budget is NOT max_num_batched_tokens — check the noun on this label:
  scheduler.py:232-234   self.max_num_encoder_input_tokens = mm_budget.encoder_compute_budget
  v1/core/encoder_cache_manager.py:322-327
     encoder_compute_budget = max(scheduler_config.max_num_encoder_input_tokens,
                                  max_tokens_per_mm_item)
  log, `encoder_runner.py:120`: "Encoder cache will be initialized with a budget of
  16384 tokens" -> 16384, not 8192.  2040 embeds (F2 A-tower-checks: shape [2040, 2560],
  grid_thw [[4,34,60]]) are nowhere near it.  The encoder is not the binding constraint.

=> **step 1 = the entire clip vision encode + 1600 decoder tokens.  step 2 = 696 tokens.**

--------------------------------------------------------------------------------
## 4. The longest single step a priority-0 voice turn can be scheduled behind

Priority does not reorder an in-flight prefill.  `self.running` is a plain list
(scheduler.py:191) walked by index (scheduler.py:525) before the waiting queue is even
looked at (scheduler.py:747).  Priority enters in exactly two places, as Planning said:
  - waiting-queue order:  scheduler.py:189  self.waiting = create_request_queue(self.policy)
  - preemption victim:    scheduler.py:643-646
        if self.policy == SchedulingPolicy.PRIORITY:
            preempted_req = max(self.running, key=lambda r: (r.priority, r.arrival_time))

**Token answer.**  A voice turn that arrives after step 1's `schedule()` has returned waits
for the remainder of step 1's forward pass.  That step carries:
  - 1600 tokens of the clip prefill (the largest chunk the alignment allows), plus
  - the clip's whole vision encode, plus
  - up to 8192 - 1600 = 6592 tokens of anybody else's work in the same step.
So the bound is **one step of at most 8192 batched tokens, of which this clip contributes
at most 1600**.  It is NOT 2296.  On the next `schedule()` the voice turn is admitted and
co-batched with the clip's 696-token tail (running loop first, then waiting loop, same step) —
it does not wait a further whole step.

One extra-step hazard, from the code: scheduler.py:748
    if not preempted_reqs and self._pause_state == PauseState.UNPAUSED:
If ANY request was preempted in that step, no waiting request is admitted at all that step.
Under KV pressure the voice turn can therefore slip an additional step.

**Millisecond answer: the code does not support the conversion, so I am not giving one.**
There is no token->time model anywhere in the scheduler; `schedule()` counts tokens and
sequences only.  What the record supports, stated as measurement and not as code:
F2-raw.json medians are prefill 1551.9 ms (pixels, n=6) and 1347.3 ms (embeds, n=6) for
the WHOLE 2296-token prefill, i.e. both steps together.  1600/2296 = 69.7% of the tokens
are in step 1, and the entire vision encode is in step 1 too, so step 1 is more than 69.7%
of that wall time — but the split between the two steps was never measured and I will not
invent it.  That measurement is the remaining gap (see "could not establish").

**Ryan's one-second bound:** it is NOT busted by a single 2296-token chunk, because there
is no single 2296-token chunk.  It is still very likely busted, because step 1 is ~1600
tokens plus the whole encode out of a 1.35-1.55 s prefill.  But the size of the miss is a
measurement this read cannot make, and the lever is NOT `--max-num-batched-tokens`: at
8192 that knob is not what is choosing 1600.  **The chunk length here is set by the mamba
block size (800), not by the batched-token budget.**  Lowering max_num_batched_tokens below
1600 would shorten the chunk; lowering it to between 1600 and 8192 would change nothing.

--------------------------------------------------------------------------------
## 5. What a smaller chunk would cost — what THIS build's own text says

The only knob this build documents for chunk length, and the only trade text it carries:

  vllm/config/scheduler.py:70-72
      long_prefill_token_threshold: int = Field(default=0, ge=0)
      """For chunked prefill, a request is considered long if the prompt is
      longer than this number of tokens. 0 disables the cap (default)."""

  vllm/config/scheduler.py:49-53
      max_num_batched_tokens: int = Field(default=DEFAULT_MAX_NUM_BATCHED_TOKENS, ge=1)
      """Maximum number of tokens that can be processed in a single iteration. ..."""

  vllm/config/scheduler.py:74-76
      enable_chunked_prefill: bool = True
      """If True, prefill requests can be chunked based
      on the remaining `max_num_batched_tokens`."""

  vllm/config/vllm.py:411-416   (the only latency/throughput trade stated in words anywhere
                                 I read in this build)
      performance_mode: PerformanceMode = "balanced"
      """Performance mode for runtime behavior, 'balanced' is the default.
      'interactivity' favors low end-to-end per-request latency at small batch
      sizes (fine-grained CUDA graphs, latency-oriented kernels).
      'throughput' favors aggregate tokens/sec at high concurrency (larger CUDA
      graphs, more aggressive batching, throughput-oriented kernels)."""
      -- and arg_utils.py:2788-2793: "# If throughput mode is set, double
         max_num_batched_tokens and max_num_seqs."  (an explicit statement that
         a LARGER batched-token budget is the throughput direction, hence a
         smaller one is the latency direction.)

Costs this build's code states directly, as opposed to general vLLM lore:

  (a) A smaller budget re-triggers torch.compile / CUDA-graph work, because
      max_num_batched_tokens is a compile-cache hash factor:
      config/scheduler.py:207-216
        "# max_num_batched_tokens need to be included in the hash due
         # to two reasons:
         # 1. LoRA creates static buffers based on max_num_batched_tokens. ...
         # 2. Inductor decides whether using 32-bit or 64-bit indexing integer
         #    based on the data sizes."
      and the live log shows the compile range is pinned to it:
      `compile_ranges_endpoints: [8192]`, `backends.py:393` "Compiling a graph for
      compile range (1, 8192) takes 16.60 s".  Changing it means a fresh compile.

  (b) `max_num_batched_tokens` must stay >= `max_num_seqs`:
      config/scheduler.py:267-272 raises ValueError otherwise.  max_num_seqs is 8 here,
      so the floor is far below anything useful.

  (c) Below the mamba block size the alignment logic changes behaviour rather than just
      shortening the chunk — scheduler.py:407-412:
        max_prefill_tokens = self.max_num_scheduled_tokens
        ...
        if aligned_end > start or block_size <= max_prefill_tokens:
            end = aligned_end
      with the comment at :402-406 "A block too wide for one chunk advances sub-block
      and re-aligns at the next boundary", and the failure mode named in the
      "cannot be scheduled" list at scheduler.py:615-619:
        "# 4. Insufficient budget for a block-aligned chunk in hybrid
         #    models with mamba cache mode \"align\"."
      i.e. a budget set below 800 puts this model into the sub-block regime, and the
      scheduler documents "insufficient budget for a block-aligned chunk" as a reason a
      request gets no tokens at all that step.

This build does not, anywhere I read, state a throughput number for the trade.

--------------------------------------------------------------------------------
## WHAT I COULD NOT ESTABLISH

1. **The per-step split of the 1.35-1.55 s.**  No measurement exists of step 1 vs step 2.
   The code offers no token->ms conversion.  Refused to estimate.
2. **The group list is inferred, not read.**  I read that attention block size is 800
   (log/interface.py:915) and that align mode sets mamba_block_size = block_size
   (interface.py:921-922), so LCM = GCD = 800.  I did NOT enumerate the actual
   `kv_cache_groups` (that needs runtime state).  If any group's spec block size differs,
   `resolve_kv_cache_block_sizes` (kv_cache_utils.py:608-673) returns a different LCM and
   the split changes: e.g. an LCM of 3200 would give last_cache_position = 0, the stop
   would be filtered out, and the clip WOULD be one 2296-token chunk.  The 2-chunk answer
   depends on block_size = 800.  I could not falsify 800 from logs alone.
3. **Prefix-cache interaction.**  The engine reports an 81.3% prefix cache hit rate right
   now.  A warm clip enters with num_computed_tokens > 0 and the chunk boundaries move.
   The 1600/696 split is the COLD case, which is what F2 measured (all kept rows have
   usage_cached_tokens == 0 and prompt_tokens_cached_counter == 0).
4. **The placeholder offset within the prompt.**  I asserted the encoder rides in step 1
   because any placeholder block of ~2040-2072 embeds inside a 2296-token prompt must
   start at offset <= ~250 and therefore overlaps [0,1600).  I did not read the actual
   offset out of a request.
5. **The 2,072 figure.**  The brief says 2,072 video placeholders; A-tower-checks.json
   records embeds shape [2040, 2560] from grid_thw [[4,34,60]] (4*34*60/4 = 2040).
   2072 - 2040 = 32 is presumably per-frame framing tokens counted as placeholders.
   I did not chase this down; it does not affect the chunk arithmetic, which uses the
   total prompt length 2296.
6. I did not verify `shared_prefix_boundary` is 0 for these requests (scheduler.py:434-436).
   If a Marconi shared-prefix junction lands inside chunk 1 the first chunk is shorter,
   never longer — so 1600 is an upper bound on chunk 1 either way.

## ENGINE CONTACT
**Nothing was sent to 127.0.0.1:18300 or to the container's port 8000.**  No request, no
health check, no /metrics.  Only `docker inspect`, `docker logs`, `docker create` (never
started) + `docker cp` of single named files, and `docker rm` of that throwaway container.
`docker logs` shows another consumer polling /metrics and POSTing /v1/chat/completions
throughout this read; none of that traffic is mine.

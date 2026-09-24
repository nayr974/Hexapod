# Why the perception gist takes 3.9 s on Tier B (gx10-2, read only)

2026-09-24, asked by the planning session. No window, no change made, nothing
restarted. Sources: the unit's `ExecStart`, `192.168.200.2:8004/metrics`, and
the brain's own source.

## The premise is wrong: it is not the prompt

The question was "why is a **306-token prompt** 3.9 s on a GB10". The engine's
own counters say the prompt is 2 percent of it.

Per request, mean over the **3,898 completed requests** in this engine's life:

| term | value | share of e2e |
|---|---|---|
| e2e | **3.661 s** | 100 % |
| **prefill** | **0.082 s** | **2.2 %** |
| **decode** | **3.561 s** | **97.3 %** |
| queue | 0.058 **ms** | ~0 % |
| prompt tokens | 300.6 | — |
| output tokens | **72.7** | — |

```
prefill rate   3,674 tok/s
decode rate       20.4 tok/s
```

`time_to_first_token` confirms it independently: **3,901 of 3,903** requests
reach first token in ≤ 0.25 s, and 2,102 in ≤ 0.1 s.

**So the 3.9 s is 72.7 output tokens generated one at a time at 20.4 tok/s.**
The prompt's length is almost irrelevant to it. Every candidate aimed at the
prompt is aimed at 82 ms.

Mean prompt 300.6 tokens matches the gist's 306, and 3,897 of 3,898 requests
finished `stop` — so essentially all of this engine's traffic *is* the gist,
and these means describe it rather than a mixture.

## Prefix caching: on, and it has never hit once

```
vllm:prefix_cache_queries_total  1,171,716
vllm:prefix_cache_hits_total             0      <- hit rate 0.0000 %
```

Enabled (`--enable-prefix-caching`, and `cache_config_info` echoes
`enable_prefix_caching="True"`), queried on every request, and **zero hits in
3,898 requests**.

**The mechanism is in the same metric line.** `block_size="528"` — not the
usual 16, and `user_specified_block_size="False"`, so vLLM resolved it. Prefix
caching works in whole blocks, and the mean prompt is **300.6 tokens, which
never fills a single 528-token block**. Nothing cacheable is ever produced, so
nothing can ever be reused.

**But fixing it is worth at most 82 ms.** Even a perfect cache removes only
prefill, which is 2.2 percent of the request. This is a real anomaly and worth
recording; it is *not* the cause of the 3.9 s, and I nearly reported it as the
headline before doing the arithmetic.

## `--gpu-memory-utilization 0.20` is costing nothing measurable

| evidence | value |
|---|---|
| `kv_cache_usage_perc` | **0.0** |
| `kv_cache_size_tokens` | 312,158 |
| `num_gpu_blocks` | 724 |
| `kv_cache_max_concurrency` | 19.05 full-length sequences |
| `--max-num-seqs` | 8 |
| `num_requests_waiting` | 0.0 |
| `num_requests_waiting_by_reason{capacity}` | **0.0** |
| mean queue time | **0.058 ms** |

The KV cache holds 19 concurrent 16,384-token sequences against a concurrency
cap of 8, sits at 0 percent, and nothing has ever waited on capacity. **Raising
`--gpu-memory-utilization` would buy nothing**, and the 0.20 setting is not
what makes the gist slow. Its real value is that Tier B leaves the rest of the
GPU to the speech engines.

## Why decode is 20.4 tok/s

Batch-1 decode is bound by reading the weights once per token. The snapshot is
**8.8 GB** on disk, so 20.4 tok/s is about **180 GB/s** of weight traffic.

**Stated as approximate:** that is the right order for this class of part, but
I did not measure achievable memory bandwidth on this box, so treat the
"roughly two-thirds of peak" reading as an estimate, not a measurement. What is
measured is the 20.4 tok/s.

The consequence either way: **there is no Tier B *setting* that makes this
faster.** It is not queueing, not KV-starved, not prefill-bound.

## The candidates, as a plan and not a change

| candidate | what it takes off the 3.9 s | what it risks |
|---|---|---|
| **A shorter gist answer** (perception-side prompt) | **~1.78 s for half the tokens** — the only large lever, since output tokens are 97 % of the time | a less useful gist; this is a quality call for whoever owns the prompt, not a latency call |
| Cap `max_tokens` lower | **~0** — see below | truncating the 1-in-3,898 long answer |
| Fix the prefix cache (block size) | ≤ 82 ms (2.2 %) | changing `block_size` affects every Tier B consumer's memory layout for a 2 % gain |
| Raise `--gpu-memory-utilization` | 0 | takes GPU from the speech engines for no gain |
| A smaller or quantised model | proportional to weight bytes | a different model is a different decision, and out of scope for a latency fix |

**Why capping `max_tokens` will not work, which is worth being explicit about.**
`DEFAULT_CAMERA_MAX_TOKENS = 220` (`brain/src/brain/tools/config.py:94`,
overridable by `BRAIN_CAMERA_MAX_TOKENS`, used at `tools/camera.py:340`). The
cap is not what ends these requests: `request_success_total{finished_reason=
"length"}` is **1** against `"stop"` **3,897**. The model stops on its own at
72.7 tokens; the cap binds once in 3,898. **Lowering a cap only helps if it
truncates** — so the lever is asking for a shorter answer, not capping a longer
one. Below ~73 tokens a cap would start cutting answers mid-sentence rather
than shortening them.

## Left for gx10-1

Whether the gist call **streams** and whether the caller waits on anything
besides the engine. The engine side is settled — queue time is 58 µs and e2e is
prefill plus decode with nothing unaccounted — but whether the *caller* blocks
for the whole completion, and could instead act on a partial, is brain-side and
is gx10-1's to answer. If it does block, streaming would not make the engine
faster but could let perception start using the gist ~3.5 s sooner.

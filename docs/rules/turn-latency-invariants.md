# Turn-latency invariants: what has broken, how it showed, how to check

Started 2026-09-23 04:00Z on Ryan's words: "let's make sure to document these in a
place where future investigations into turn performance will find them
if regression occurs or we face similar issues in the future." Read this
before any investigation of the robot's turn latency or the engine's
memory, and before any model or engine migration (Ryan, the same day:
"In some months a Qwen4.0-Next-Flash model is scheduled to come out and
we will likely try to migrate to it"). Every entry names the symptom as
it appears in the ledger or the engine's log, the check that finds it,
the results file that established it, and the fix taken. Numbers are the
results files'; this file quotes, it does not measure. Add an entry
whenever a task finds a new one, in the same push as its results file;
correct an entry with a dated line rather than rewriting it.

## The chain, and the baseline to compare against

A voice turn is: end of speech → STT final → the brain's first request
(the first clause, `first_clause_hold`, aborted at a clause boundary) →
the continuation request → clauses to TTS → first audio heard. The
ledger legs and their joins are in results 55 D7
(`bench/55/gx10-1/D7-turn-legs-old-vs-arm2.txt`) and results 69 B.1.
Baselines on the engine kept on 2026-09-23 (results 69): prefill
TTFT = 237.9 ms + 0.4715 ms per uncached token (2,121 tok/s); decode
25.5 tok/s; Ryan's first request carries a median 488 uncached tokens
(task 70 A.1). The old vendor engine's per-leg medians are results 56
column A and results 55 D7 (eos→first heard 2.71 s).

## Invariants

1. **The brain's block pin equals the engine's attention block.**
   `BRAIN_PREFIX_BLOCK` must be the number the engine prints at start
   (`interface.py:915 Setting attention block size to N tokens`), which
   changes with `--kv-cache-dtype` (fp8 makes it larger) and with MTP
   (the drafter enlarges it); `/metrics` reports 4 and is not the
   source. Symptom: the warm's `uncached` fixed at a large constant on
   an identical prompt (3,634.9 ms ± 128 on block 3,184 under a pin of
   800, results 55 D.5); `cached_tokens` values that are not multiples
   of the engine's block. Check: the distinct `cached_tokens` values
   over a day are all multiples of one number, and that number is the
   engine's line. Fix: the pin follows the printed block at every
   engine boot (task 55 Part D). Open: a startup comparison of the pin
   against the engine's line with a warning (item 34).
2. **With MTP on, vLLM withholds the last complete cached block.**
   `drop_eagle_block` in `v1/core/single_type_kv_cache_manager.py` and
   the scheduler's `last_cache_position` back-off, both conditional on
   a speculative config (results 55 Part E; results 58 boot 1 on the
   MiaAI runtime). Symptom: the warm's `cached` settles exactly one
   block below its prompt's floor; `uncached` = block + partial. Fix
   taken: MTP off. MTP with the block kept needs a cache-manager patch
   and is open.
3. **The seal lands on the engine's block boundary.** The history
   region's first seal can race the tools realign at boot and record a
   size measured against an 8-tool prefix under a 9-tool count, 164
   tokens off (task 70 A.3; `assembly.py:574`, `history.py:1592`,
   `app.py:1462-1463`; the 164 confirmed by the engine's `/tokenize`).
   Symptom: one warm family N+17 / M / (N−M+17) with M a multiple of
   the block and N−M not (17453 / 16000 / 1453, n 295, 1,029.6 ms)
   beside families N+17 / N / 17 at 220 to 460 ms; the brain's
   `prefix_tokens` (its belief, `assembly.py:706-711`) disagreeing with
   the engine's `prompt_tokens`. Check: any warm `uncached` above 17
   persisting past one row. Fix (task 70): tools registered before the
   first align, every region re-sealed after any realign, a
   recorded-size against fresh-count check that refuses on mismatch.
4. **Under mamba `align`, a prefix caches one prefill chunk per pass.**
   A prefix longer than `--max-num-batched-tokens` needs several warms
   to cache in full (16,023 tokens: 11,200 → 15,200 → 16,000; results
   55 read 3, results 56 seal passes). Symptom: the first warm after a
   re-seal caches to the first chunk boundary and the next turn pays
   the rest. Fix taken: the warm repeats until `cached_tokens` stops
   growing, cap 3 (task 57 B). The vendor build sealed in one pass.
5. **Every flag of the previous engine's live argv is a named
   deviation on the next.** `--scheduling-policy priority` was dropped
   for seven boots (results 55 read 3): the brain's priority 0 for
   voice and 1 for ambient work is ignored under FCFS and a turn queues
   behind describes. Check: the live container's argv against the last
   engine's identity file, flag for flag (the CLAUDE.md rule).
6. **The multimodal processor cache leaks host memory per image.**
   EngineCore's mirrored cache keeps zero-copy views into ZeroMQ receive
   frames (`v1/serial_utils.py`, `v1/engine/core.py:977-979`,
   `multimodal/cache.py:712`), 24,484 kB per SEV clip describe, and
   never hits because camera frames never repeat. Symptom:
   `VLLM::EngineCore` RssAnon rising in page-aligned steps with
   describes and flat without; the memory watchdog stopping the engine
   at its free-memory floor with `MemAvailable` still about 10 GiB
   (results 61, 66, 68). Fix taken: `--mm-processor-cache-gb 0`
   (results 68: 65 describes → +8 kB against 13 → +251 MiB). An upstream
   vLLM defect, to be reported.
7. **The thinking-budget field costs prefill on some runtimes.**
   `thinking_token_budget` sent with thinking off cost 0.2 to 0.35 s a
   request on the recipe stack (results 55 read 3); not sent when
   thinking is off since task 57 A. Check on any new engine: the
   turn-shape bench with and without the field at identical uncached.
8. **The first-clause floor is a character count, not seconds.**
   `BRAIN_FIRST_CLAUSE_MIN_S` converts once into spoken characters
   through three constants fitted on clause-0 rows (`pacing.py:591`;
   the constants at :379, :394, :401), binds only on sentence marks,
   and also ends request 1 (results 69 Part A). A refit's population is
   `reason='audio_end'` only; fitting cancelled or barged clauses
   triples the lower tail and inflates the floor (task 70 B.1: 37 → 72
   wrongly, 37 → 34 correctly). The refit script has no `reason` filter
   (open defect). The constants are refitted whenever the model or the
   TTS changes (the code's own rule at `pacing.py:297-406`).
9. **The quiet gate is three clauses read in one call**, bounded by the
   engine's serve line: no non-terminal run, no engine-side ERROR since
   the engine last began serving (never a designed `AmbientAborted`),
   and the engine answering `/v1/models` (CLAUDE.md).

## Migration checklist for a new model or engine

Written for the Qwen4.0-Next-Flash migration Ryan expects and for any
swap before it. Each item is an invariant above that a swap has broken
once already, in the order a swap meets them.

1. The checkpoint's layout before any boot: `config.json`'s quant
   method and groups, the safetensors index for the PLE (n-gram) table's
   files, dtypes and scales, and whether the target runtime's loader
   accepts that layout (results 58 Part B: both of our runtimes refused
   an in-shard NVFP4 PLE table at named lines; the publisher's own
   runtime was the one that loaded it). A refusal is the runtime's, not
   the checkpoint's, and the model card's discussions may name the
   runtime that works.
2. Tokenizer and chat template compared by hash with the previous
   checkpoint's (results 55 read 2: identical across all four
   checkpoints of one family; a difference changes the seal and every
   count).
3. The new engine's argv as the diff from the previous engine's LIVE
   argv, every dropped flag named (invariant 5); the bind on loopback
   for the API and for vLLM's internal sockets under host networking
   (`VLLM_HOST_IP`, `GLOO_SOCKET_IFNAME`; results 58 D8: 22 listeners on
   the public IPv6 without them).
4. The engine's start lines read before the brain is touched: the
   attention block (invariant 1), the KV pool and concurrency, the
   listeners, the restart policy proved by read-back from a detached
   job in its own cgroup (CLAUDE.md).
5. The brain's pins re-resolved at the swap: `BRAIN_PREFIX_BLOCK` to
   the printed block, `BRAIN_HISTORY_MAX_BLOCKS` to the same token span,
   the model lock to the served model and revision (item 34).
6. MTP off until the withheld block is handled (invariant 2); the
   multimodal cache off unless frames can repeat (invariant 6).
7. The first warm's `cached_tokens` at the floor (invariants 3, 4),
   and the clause constants refitted on `reason='audio_end'` rows once
   the new voice has produced about 800 clause-0 rows (invariant 8).
8. The frozen conversation suite (task 60's protocol, task 69's
   manifest shape) run once under a producer hold as the new baseline,
   then Ryan's turns read per leg against results 69 and results 56
   column A. His judgement of coherence decides the model; the suite
   decides the latency and the regressions.
9. A memory watch for the first hours (task 68's sampler shape:
   per-process RssAnon, the cgroup's `anon` against `file`, driver
   memory, the request counters) before any long bench.

## Instrument caveats that have produced false readings

- `runs` is a transition log: an orphan is the LATEST state per run_id,
  never a count of PENDING or STREAMING rows (results 68).
- The engine's `Prefix cache hit rate` line is a windowed aggregate
  over all consumers; it cannot answer a per-request or per-population
  question (results 55).
- Aborted requests (the first-clause request) return no usage block:
  `cached_tokens` NULL is unknown, not zero; take the uncached count
  from the completed sibling (results 55 D7).
- Perception's SEV clip describes go over raw http.client and write no
  ledger row unless an EVENT survives (`sev.py:1311-1325`, `:2565-2570`);
  the engine's request log is their only witness (results 68).
- `hold_release='cap'` is initialised before the loop (`engine.py:3096`)
  and is false on about half the rows that carry it (results 69).
- `chain.eos_to_first_heard_ms` is attach-anchored under an eos label;
  `marks_ms.eos` is NULL on every row; do not use it until fixed
  (results 69).
- `request1_max_tokens` reads 512 whenever tools are offered
  (`engine.py:3044`); the abort is the only ceiling (results 69).
- `TAIL_BUDGET_TOKENS` is a word count (no `count_tokens` on the
  assembler, `app.py:1433-1453`), not the engine's token count (task 70).
- A bench row is kept only when the engine's queue, prefill and
  inference counters each moved by exactly 1 in its window; a decode or
  brain-path row beside production describes is reported load-annotated
  with its in-window request count (results 56, 69).
- The engine's throughput log line carries two figures; a greedy
  pattern captures the second (generation) one (results 68).
- The memory quantity that sees harm is `buff/cache` and the loader's
  `ms/op`, and for a container the cgroup's `anon`; `MemAvailable`
  counts reclaimable cache (CLAUDE.md).

## Where to look first when a turn is slow

1. The warm's last ten rows: `prompt_tokens`, `cached_tokens`,
   `uncached`, `ttft_ms`. Uncached 17 at 220 to 460 ms is healthy on
   the 2026-09-23 engine. A constant large uncached is invariant 1 or
   3; one block exactly is invariant 2; growing over passes is
   invariant 4.
2. The engine's start lines: the block, the KV pool, the argv against
   the previous engine's identity file (invariants 1, 5).
3. Ryan's turns, request 1 and request 2 apart, with the tail
   (prompt − seal) and the `Running`/`Waiting` gauges nearest each; a
   turn with `Waiting 0` beside a warm's 12,000-token prefill is a
   collision, not the engine (results 55 D7, task 57 C).
4. `VLLM::EngineCore` RssAnon against the request log's describes
   (invariant 6) and the watchdog's own log.
5. The per-leg table against results 69 and results 56 column A.

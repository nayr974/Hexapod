# Results 96: the per-turn prompt tail's churn

## gx10-2, B.1 — the offline measurement, 2026-09-24

Two fixture states one turn apart — the same room seen a minute later, one new
recall line — through the real block renderers, tokenised with
**Qwen/Qwen3.5-4B's own tokenizer** from the local snapshot, offline. No store,
no model call, no live state. Script `bench/96/gx10-2/churn.py`, rows
`B1-churn.json`.

### The tail, block by block

| block | tokens (turn A) | tokens (turn B) | lines | churned lines | what churns |
|---|---|---|---|---|---|
| `## Now` | 24 | 24 | 2 | **2 (all)** | the minute stamp |
| `## Room model (live)` | 18 | 18 | 2 | **2** | `Seen 12 s ago.` → `Seen 72 s ago.` |
| `## Self (live)` | 66 | 66 | 8 | **0** | — |
| recall | 111 | 138 | 5 | **1** | the genuinely new line |
| **total** | **219** | **246** | | | |

58 of 246 tail tokens differ between two consecutive turns (23.6 %).

### The number that matters is displacement, not churn

The prefix cache is valid up to the **first differing byte**, so a churning
block costs its own tokens *and every token after it*. Per-block churn is not
the saving; **the order is**.

| order | displaced |
|---|---|
| today — `now → room → self → recall` | **246** (the whole tail: `## Now` churns first) |
| `## Now` moved last — `self → room → recall → now` | 180 |
| …and the room's `ago()` bucketed | **162** |

```
saving from moving `## Now` to the end            66 tokens
saving from the move + bucketing room's ago()     84 tokens
```

### Against the brief's own 20-token floor, two steps change

**Take: `## Now` to the very end — 66 tokens.** It is the largest single win
and it needs no change to what any line *says*. Today `## Now` churns first and
therefore displaces the entire tail, including the 66-token `## Self` block
that is **already byte-stable between turns**. Results 70's A.3b predicted
`## Self` "becomes reusable"; the measurement says `## Self` never churned — it
was only ever displaced by what sat in front of it.

**Marginal: bucketing the room's `ago()` — 18 tokens on its own.** Under the
brief's rule ("a step saving under 20 tokens is not taken") this **does not
qualify by itself**, once `## Now` has moved. It is worth taking only if
bundled with the move, where the pair is 84.

**Do not take: coarsening recall's minute stamps.** `recall.py:776-780`
`_short_ts` truncates an **absolute** timestamp, so the four existing recall
lines are **byte-identical between consecutive turns** — only the genuinely new
line differs. Coarsening them to the hour or to "today" changes what the model
reads and saves **zero churn tokens**, because they were never churning. They
would only churn if the stamp were rendered *relative*, and it is not. This is
a step the brief names that the measurement removes.

**Not applicable: `## Self` moved before the seal when unchanged.** It is
already unchanged; moving it earlier is exactly the reordering above and is
counted there, not separately.

### Three fixture faults found and fixed before these numbers

Each would have measured the churn away, and each is recorded because the first
run reported the wrong answer confidently:

1. **The room's observation advanced with the clock**, so both renders said
   "12 s ago" and the room showed **zero churn** — the opposite of A.3b's
   premise. In a real pair of turns it is the *same* observation seen a minute
   later. Fixed: the observation stamp is fixed and only `now` moves.
2. **The room dict used invented keys** and rendered the *blind* path ("the
   camera is not ok"), so `ago()` never ran at all. Fixed: the live row shape
   from `tests/rules/test_context.py:737`.
3. **The self state rendered empty** (0 tokens), so the block A.3b is about was
   not being measured. Fixed: the shape from `test_context.py:1177`, every
   stamp fixed so any churn would come from the renderer and not the fixture.

### What this does not say

The 230 ms in results 70 is the **whole tail's** cost, and this measures token
churn, not milliseconds. Turning 84 tokens into a time needs gx10-1's Part A
read of uncached tokens and the engine's block size — a saving that does not
cross a block boundary may buy nothing at all. **No step should be written
until Part A says what a token is worth here.**

Sample size is one pair of consecutive turns on a fixture. A quiet minute with
no new recall line, or a turn where the room genuinely changes, will churn
differently.

## gx10-1: Part A and Part C

*(gx10-1's dated sections)*

---


Nothing written to the store, nothing restarted, no source file touched, no request
sent to the engine except one `GET /metrics` scrape (recorded below). Store opened
`file:...?mode=ro` with `PRAGMA query_only = ON` throughout.

## The engine and the window

| thing | value | where from |
|---|---|---|
| container | `qwen38-flash`, id `ee687353b1c1`, image `vllm/vllm-openai:qwen38-flash-next` | `docker ps` |
| engine version | vLLM `0.1.dev20073+g8e685d198`, model `local-inference-lab/Qwen3.8-Flash-Next-NVFP4`, served as `qwen3.8-flash-next` | banner, `docker logs --until 2026-09-23T01:50:00Z` |
| container start | 2026-09-23T01:43:07.271874021Z | `docker inspect --format '{{.State.StartedAt}}'` |
| **serve line** | **`INFO: Application startup complete.` 09-23 01:53:05Z** (first request served 01:53:10Z) | same bounded `docker logs` |
| restart policy | `unless-stopped` | `docker inspect` |
| brain | `brain.service` MainPID 2577765 (`uv run brain` wrapper), child **2577770** (`.venv/bin/brain`), ActiveEnterTimestamp **2026-09-25 04:04:01 UTC** | `systemctl --user show brain.service -p MainPID -p ActiveEnterTimestamp`, `/proc/2577765/task/*/children` |

Bound driven against a row known IN and a row known OUT (CLAUDE.md's four `ts` traps):

    last  reachy voice user turn BEFORE 2026-09-23T01:53:05 : 2026-09-22T07:38:53.004Z  r4a10e5ca8082
    first reachy voice user turn AT/AFTER                    : 2026-09-23T04:22:14.866Z  r75b56f65f181
    (model_gateway turn/reachy rows: 5,071 before, 282 at/after)

## A.1 (1) — `prompt_tokens − cached_tokens` on his first request

Population: `turns` rows `session_id='reachy' AND role='user' AND source='voice' AND
speaker='speaker_1' AND ts >= '2026-09-23T01:53:05'`, joined by `run_id` to
`ledger.source='model_gateway'` rows with `tags.consumer='turn'`. Uncached =
**request 1's `prompt_tokens` − the run's `cached_tokens` from the completed sibling**
(request 1 is the aborted first-clause call; its own `cached_tokens` is NULL —
`gateway.py:1140-1153`, results 70's caveat).

Query: the repo's own instrument, unmodified —

    .venv/bin/python3 bench/70/gx10-1/first_request_uncached.py --since 2026-09-23T01:53:05

      speaker='speaker_1'             n=  99  p50=415.0  mean=568.2  min=180  max=2081  <800=87
      speaker IS NULL OR 'speaker_1'  n= 105  p50=412.0  mean=570.0  min=180  max=2081  <800=92

p90 and the mode split (same query, p90 added, in
`<scratchpad>/a1b.py` and `<scratchpad>/split.py`):

| arm | n | p50 | p90 | mean | min | max |
|---|---|---|---|---|---|---|
| **all his voice turns since the serve line** | **99** | **415.0** | **1826.8** | 568.2 | 180 | 2081 |
| k=0: `cached_tokens` == the live seal (tail only) | 87 | **382.0** | **492.0** | — | 180 | 535 |
| k=1: one whole 1,600 block missing as well | 12 | 1972.0 | — | — | 1818 | 2081 |

The p90 of the whole population is **not** a tail measurement — it sits in the second
mode. The tail's own p90 is **492**.

**The distribution is exactly bimodal and the modes are one block apart.** For all 99
rows, `uncached − (prompt_tokens mod 1600) ∈ {0, 1600}` (checked, True for 99/99), and
every `cached_tokens` in the population is an exact multiple of 1,600 — the set is
{16000, 17600, 19200, 20800, 22400, 24000, 25600, 27200, 28800} = 10…18 × 1,600.

The k=1 rows are **"he spoke again before the warm cached the newly re-sealed block"**,
confirmed directly against the assembler's own log lines for three of the twelve:

    03:18:59  prefix alignment 17726 -> 19200 (re-seal, grew)   03:19:18 turn  19438 - 17600 = 1838
    03:19:21  prefix alignment 19247 -> 20800 (re-seal, grew)   03:19:24 turn  21031 - 19200 = 1831
    03:20:01  prefix alignment 22565 -> 24000 (re-seal, grew)   03:20:15 turn  24393 - 22400 = 1993

and supported by the gap to his previous voice turn: all 12 k=1 turns came within 92 s
of it (p50 25.1 s) against p50 46.8 s for the 87 k=0 turns.

## A.1 (2) — the engine's cache block size, by results 28's method

**1,600 tokens.** Both of results 28's instruments agree, and `/metrics` is wrong again.

1. **The engine's own startup line** (bounded `docker logs --until 2026-09-23T02:10:00Z`):

       (Worker pid=255) INFO 09-23 01:51:23 [interface.py:915] Setting attention block
       size to 1600 tokens to ensure that attention page size is >= mamba page size.

2. **The cache's own hit granularity** — the only instrument results 28 trusts.
   All `model_gateway` rows since the serve line, every consumer, `cached_tokens`
   non-null and non-zero: **n = 2,201, GCD = exactly 1,600, violations of `% 1600` = 0.**
   (`% 1568` and `% 3184` violate on 2,201 of 2,201; `% 800` and `% 16` are satisfied
   but the smallest non-zero value observed is 3,200 and no odd multiple of 800 or of
   400 ever appears in 2,201 samples, so 1,600 is the granularity, not a multiple of it.)
   Pinned from below by the bimodality above: **one missed block costs exactly 1,600
   uncached tokens**, observed 12 times.

3. **`/metrics` says 4 and flags itself resolved**, live, scraped 2026-09-25 05:2xZ:

       vllm:cache_config_info{_block_size_resolved="True",block_size="4",...,
       mamba_block_size="16",...,user_specified_block_size="False",
       prefix_match_unit="None",num_gpu_blocks="724",...} 1.0

   This is results 28:1512's trap, third incarnation, now fourth: same `block_size="4"`,
   same `_block_size_resolved="True"`, on a different engine and a different vLLM.

## VERDICT on the `/metrics` defusal of ~2 h ago

**The conclusion stands. The instrument and the reasoning fall, and the reasoning would
have passed a value already known to be wrong on this box.**

- `BRAIN_PREFIX_BLOCK=1600` is not merely "conservative and correct" — it is **exactly
  the engine's block**, confirmed by the engine's own line and by 2,201 hit granularities.
  Read from the running process: `tr '\0' '\n' < /proc/2577770/environ | grep -E
  '^BRAIN_PREFIX_BLOCK='` → `BRAIN_PREFIX_BLOCK=1600`; the brain logged
  `prefix block: 1600 tokens (source env: BRAIN_PREFIX_BLOCK)` at 04:04:01,733.
- **Is a fixed fraction of every prompt being recomputed on every call right now? No.**
  Task 55 D's symptom is absent. The last warm reads `prompt_tokens 19217,
  cached_tokens 19200, uncached 17, uncached_clean True` — 0.09 % of the prompt. His
  turns recompute a p50 of 382 tokens of ~20,000, i.e. **1.9 %**, and that 382 is the
  volatile tail itself, not misalignment. Every seal the assembler has built in this
  window landed on an exact engine block.
- **But the argument was non-discriminating.** "1600 is an exact multiple of 4 and of
  16" is true of 1,568 as well (1568 = 4×392 = 16×98) — and 1,568 is precisely
  `align.py`'s `DEFAULT_BLOCK_TOKENS`, the value task 11 proved wrong for a 1,600-block
  engine. A test that passes the known-bad value tests nothing. The right instruments
  were the two results 28 names, and both were available without touching the engine.
- **A live latent hazard this exposes.** `align.py`'s source 2 is `/metrics`, and its
  `METRICS_BLOCK_RE = r'[{,]block_size="(\d+)"'` matches the live line and returns **4**
  (verified against the actual line text). The env pin is the *only* thing standing
  between this brain and a 4-token block. If `BRAIN_PREFIX_BLOCK` is ever unset — a new
  unit, a fresh deploy, gx10-2, a container that does not inherit the host environment
  (CLAUDE.md, task 102 B) — the aligner pads to a multiple of 4, the seal lands inside a
  1,600 block, and task 55 D repeats in full. `align.py:23-26` still names `/metrics` as
  "the authority"; on this engine it is the worst of the four sources.

## A.1 (3) — where the seal sits relative to the tail

**At the last warm** (2026-09-25T04:16:53.585Z, `warm_pass 3/3`, `warm_pass_state
stable`):

| quantity | value |
|---|---|
| assembly `prefix_tokens` (align line 04:16:48.220Z, "re-sealed (grew) … prefix 17600 -> 19200") | **19,200** |
| engine `prompt_tokens` | **19,217** |
| engine `cached_tokens` | **19,200** |
| `uncached` (engine counters, not inferred) | **17**, `uncached_clean` True |
| ttft | 229.5 ms |

**The seal equals `cached_tokens` exactly, and it is 17 tokens below the end of the
warm's prompt.** On his turns the same seal is 180 to 535 tokens below the end of the
prompt (p50 382).

Two corrections to the brief's picture, both load-bearing for Part B:

1. **The seal is not the 16,000 line.** 16,000 is only where the bootstrap+prelude
   sealed at the 04:04:01Z restart. The history re-seal moves the seal up in whole
   1,600-token blocks on a large fraction of turns, and drops it back when the history
   is summarised. In this window it took nine distinct values, 16,000 → 28,800, e.g.

       03:04:30 re-sealed (summary) 16000 -> 17600      03:20:01 -> 24000
       03:18:59 re-sealed (grew)    17600 -> 19200      03:20:26 -> 25600
       03:19:21 re-sealed (grew)    19200 -> 20800      03:21:34 -> 27200
       03:19:25                     -> 22400            03:43:15 -> 28800
       03:43:45 re-sealed (summary) 16000 -> 17600      04:16:48 -> 19200

2. **The seal and the engine's last block boundary are the same line**, necessarily:
   the aligner pads the seal to an exact multiple of 1,600, and the unsealed tail is
   always shorter than one block (max observed 624 including the one non-voice turn;
   535 across his 99 voice turns), so `floor(prompt_tokens / 1600) × 1600` is the seal
   for every row in the population. There is no second boundary between the seal and
   the end of the prompt for a reordering to move text across.

### What that settles for Part B

The brief's driving conclusion is **confirmed, and sharper than stated**:

- The whole tail lives inside **one partial block that can never be cached**, whatever
  order its blocks are in. There is no sub-block caching: `cached_tokens` is a multiple
  of 1,600 on 2,201 of 2,201 rows.
- Therefore **step (c) — `## Now` moved to the very end — saves exactly zero engine
  tokens and zero TTFT.** Its stated rationale ("so it displaces nothing") assumes a
  boundary inside the tail that does not exist. The amendment's own suspicion ("a
  reordering that does not move a block boundary out of the tail saves no time") is
  correct, and Part A can now say it does not, ever, at this block size.
- **What does save is the tail's token COUNT, 1:1.** Uncached = `prompt_tokens` − seal,
  so every token removed from the tail is one uncached token fewer. On results 69's fit
  (TTFT = 237.9 + 0.4715 × uncached, results 70:284) the *whole* median tail is
  415 × 0.4715 ≈ **196 ms**, not 230 — the ceiling has come down with the window, and
  the addressable share of it (ours, ~60 % on results 70's decomposition) is ≈ **118 ms**.
  Step (b)'s 18 tokens is ≈ **8 ms**. Under the brief's own 20-token floor and well
  under C.2's 50 ms stop line.
- **The only other lever is moving stable text below the seal**, which is what the brief
  says and is what step (d) meant. The cost is stated by the aligner's own arithmetic:
  moving a ~400-token stable `## Self` across the seal makes the sealed prefix grow to
  the next multiple of 1,600 (i.e. +1,600 of prompt, most of it filler), converts ~400
  uncached tokens to cached, and makes every change of that block a cold 1,600-token
  block plus a re-warm. Invariant 14 applies to it: the last `ALIGN_HEAD` 34 tokens
  below the boundary cannot reach it.

### The bigger cost this read found, which is not the tail

**12 of his 99 turns (12.1 %) paid a whole extra 1,600-token block** because he spoke
inside the window between a history re-seal and the warm that caches it. At 0.4715
ms/token that is ≈ **754 ms on those turns** — four times the entire tail prize, on one
turn in eight. It is a warm-scheduling cost, not a tail-composition cost, and nothing in
task 96 Parts B or C addresses it.

## The split at the 04:04:01Z prompt change

`prompts/TOOLS.md` +276 tokens; bootstrap base 13,412 → 13,688; brain restarted
04:04:01Z. The split is clean but one-sided:

| arm | n | p50 | p90 |
|---|---|---|---|
| serve line → 2026-09-25T04:04:01Z (old TOOLS.md) | **99** | 415.0 | 1826.8 |
| 2026-09-25T04:04:01Z → 05:29Z (new TOOLS.md) | **0** | — | — |

**Ryan has spoken no voice turn since the restart.** His last was 2026-09-25T03:43:14Z
(`turns` id 7547). The only `reachy` turn after the restart is id 7549 at
04:16:43.583Z with `source` **NULL** (not voice — a console/text turn), which results
70's predicate correctly excludes; for the record its first request read
`18,224 − 17,600 = 624` uncached. So every number above belongs to the pre-change prompt
and the post-change arm cannot be taken yet. C.2's before/after must not be run until he
has spoken enough voice turns after a restart to fill the second arm.

The restart's own alignment, for the record (04:04:01–02Z):

    prefix alignment: 13688 -> 14400 tokens, 678 filler words, 5 token counts
    prefix alignment: 14527 -> 16000 tokens, 1439 filler words, 4 token counts
    context: 5 bootstrap files, prefix 13815 -> 16000 tokens (+2185 padding);
             bootstrap sealed at 14400, the prelude owns the 1600 token(s) above it
    prefix block: 1600 tokens (source env: BRAIN_PREFIX_BLOCK)

and the cold/warm pair straight after it, which is the block size demonstrating itself:

    04:04:14.276  prompt 17617  cached     0  uncached 19913  ttft 11302.8 ms  (cold, growing)
    04:04:15.016  prompt 17617  cached 17600  uncached    17  ttft   337.3 ms  (pass 2)
    04:04:15.568  prompt 17617  cached 17600  uncached    17  ttft   221.8 ms  (pass 3, stable)

## Things in the brief the data does not contradict, and one it does

- Double-encoded `model_gateway` rows: confirmed, **`json_type(json)='text'` on all
  30,660 rows**, no mixed shape. `tags.consumer` is where the faculty lives.
- `ALIGN_HEAD` 34 tokens, invariant 14, the `block`/`skipped`/`slack` instrument not yet
  live: not exercised by this read, and the old-shape lines are what the log holds.
- The brief's "`prompt_tokens − cached_tokens` per first request, p50/p90" is reported
  as asked, but **p90 on this population is a mode, not a tail** — it should be read as
  the two modes above or it will be mistaken for a bad tail turn.
- Results 70 A.2's p50 488 (n 70) is not reproduced on this window: **415 (n 99)**.
  Same shape, lower centre; the 230 ms ceiling in the brief's "Why" is correspondingly
  ~196 ms today.

## One observation outside the brief

**No `warm` row since 2026-09-25T04:16:53.585Z** — 72 minutes at 05:29:05Z — while
`appraiser`, `mind.predict`, `mind.preoccupation` keep running on the same gateway. The
periodic warm was on a ~2-minute metronome from 04:04 to 04:16 and then stopped. Not
investigated (out of scope, and it is consistent with the warm's "voice session open"
guard now that he has not spoken since 03:43), but if it is the guard from task 46's
mutant finding, the first turn after the quiet will pay the cold block.

## Files

All read-only, all in the session scratchpad
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/`:

    a1b.py     A.1(1) with p90 and the 04:04:01Z split (same query as bench/70's script)
    split.py   the k=0/k=1 mode split and the block arithmetic checks
    blk.py     A.1(2): GCD and %-violations of every cached_tokens since the serve line
    warm.py    the warm rows since 03:00Z
    turns.py   per-run first-request prompt/cached detail
    gap.py     seconds since his previous voice turn, by mode
    96-partA-findings.md   this file

Nothing was written to the store, no source file changed, nothing committed, nothing
restarted, no `docker exec`, and the only engine traffic was one `/metrics` GET.

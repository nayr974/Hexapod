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

---


READ ONLY. Store opened `file:...?mode=ro` with `PRAGMA query_only = ON`. No source
file changed, nothing committed, nothing restarted, no `docker exec`, no model
request, no write to the store. Log read with bounded `tail -c` only (40-120 MB of a
455,854,646-byte `brain.log`). Scripts and outputs in `<scratchpad>/96B/`.

## 0. The window, and the population

| thing | value |
|---|---|
| engine serve line | 2026-09-23T01:53:05Z (results 96 Part A) |
| his voice turns, serve line -> 2026-09-25T03:43:14Z | **n = 99**, p50 415, p90 1,826.8, **k=1 = 12** (reproduces Part A exactly) |
| his voice turns, 04:04:01Z restart -> now | **n = 10**, p50 299.5, p90 419.7, **k=1 = 0**, window 05:39:41.563Z .. 05:45:47.641Z |
| last `speaker_1` voice turn | **2026-09-25T05:45:47.641Z** (id 7571) |
| reachy history reseals in the window | **n = 183** (grew 140, first 29, summary 14) |

The 12-turn population is the PRE-04:04:01Z arm and nothing else.

## 1. The re-seal trigger, at file:line

`Store._fire_view_hooks` (`store.py:387`) -> hook `history-per-turn` registered at
`app.py:3220` by `_arm_per_turn_seal` (`app.py:3196`) -> `_on_turn_row`
(`app.py:3228`) fires on a `turns` row whose `role == 'assistant'` ->
`_schedule_per_turn_seal` (`app.py:3255`) -> `per_turn_seal` (`app.py:3270`,
refreshes the region at `:3294`) -> `reseal_history(throttle=False)`
(`app.py:3584`) -> `ContextAssembler.seal_history` (`assembly.py:864`) ->
`SessionHistory.seal` (`history.py:1776`), which calls
`aligner.align(base, minimum=base_tokens + want * self.block)` at **`history.py:1827`**.

So: **the trigger is the assistant `turns` row of every terminal turn**, written by
`RunEngine._finalize`. Not a fold, not a room change, not his turn's end.
`needs_reseal` under `per_turn` is "any line appended since the seal"
(`history.py:1262-1288`).

STALE CITATION: `align.py:679` cites this as `history.py:1810`. It is 1827.

## 2. Where his request fell on the 12 that paid — the answer is unambiguous

**BEFORE THE WARM EVER STARTED. 12 of 12. Not one had a warm in flight.**

`reseal_history` issues the warm at `app.py:3639`, but `warm_prefix` calls
`_defer_warm` first (`app.py:2265`, `_defer_warm` at `app.py:3693`): the speech
hold is held because `_finalize` runs while the robot is still SPEAKING its reply,
so the warm is registered pending and nothing is sent. When his turn is admitted,
`RunEngine._abort_ambient_for` (`engine.py:735`) -> `Gateway.abort_ambient`
(`gateway.py:698`) -> `drop_deferred` (`gateway.py:740`) ->
`_drop_pending_warm` (`app.py:3790`) drops it.

The log says so on all twelve, same shape every time:

    03:18:59,189  history: session reachy re-sealed (grew) ... prefix 17600 -> 19200
    03:18:59,190  context: the prefix warm for session reachy waits for the last audio chunk
    03:19:16,204  context: the deferred prefix warm ... was dropped (voice:reachy)
    03:19:16.230  his request: prompt 19438, cached 17600, uncached 1838

| turn | request (UTC) | unc | seal | reseal->request | events between |
|---|---|---|---|---|---|
| 7327 | 2026-09-23T15:02:46.613Z | 1903 | 17600 | 1.28 s | deferred > DROPPED |
| 7344 | 2026-09-23T15:07:56.239Z | 1894 | 20800 | 20.41 s | deferred > DROPPED |
| 7355 | 2026-09-23T15:29:21.293Z | 2081 | 19200 | 5.32 s | deferred > DROPPED |
| 7391 | 2026-09-23T19:52:50.295Z | 1990 | 22400 | 10.61 s | deferred > DROPPED |
| 7412 | 2026-09-23T22:55:25.451Z | 2007 | 28800 | 22.82 s | deferred > DROPPED |
| 7424 | 2026-09-24T01:06:49.741Z | 2051 | 24000 | 15.87 s | deferred > DROPPED |
| 7430 | 2026-09-24T01:09:21.257Z | 1980 | 17600 | 0.98 s | deferred > DROPPED |
| 7455 | 2026-09-24T02:49:51.005Z | 1818 | 28800 | 45.51 s | deferred > DROPPED |
| 7479 | 2026-09-24T07:17:01.041Z | 1824 | 27200 | 3.92 s | deferred > DROPPED |
| 7527 | 2026-09-25T02:05:10.306Z | 1964 | 22400 | 8.77 s | deferred > DROPPED |
| 7537 | 2026-09-25T03:19:16.230Z | 1838 | 19200 | 17.04 s | deferred > DROPPED |
| 7543 | 2026-09-25T03:20:13.308Z | 1993 | 24000 | 12.26 s | deferred > DROPPED |

Control: of the other 97 turns, **93 had a warm on their seal completed before the
request** and 4 had no covering warm and still did not pay (their seal was already
the cached one).

## 3. The gap distribution

Reseal COMPLETE (ledger row ts) -> the warm ON ITS OWN NEW SEAL (a `consumer='warm'`
row with `prompt_tokens` in [S, S+60], S = `prefix_tokens_after`), n = 159 of 183
matched (24 never warmed on their own seal):

| quantity | n | min | p10 | p25 | p50 | p75 | p90 | p95 | max |
|---|---|---|---|---|---|---|---|---|---|
| reseal -> warm START (s) | 159 | 0.01 | 0.01 | 0.03 | **6.26** | 13.64 | 24.38 | 33.86 | 122.7 |
| reseal -> warm END, block cached (s) | 159 | 0.52 | 1.35 | 1.93 | **9.65** | 16.14 | 25.76 | 37.38 | 124.1 |

It is bimodal because the speech hold splits it. From the log's own lines
(seal -> `waits for the last audio chunk` -> `runs now (audio.end)` / `was dropped`),
n = 183 seals:

* **132 (72 %) DEFERRED behind the speech hold** — the seal lands while the robot
  is still speaking its reply;
  * 115 released at `audio.end`: seal -> valve p50 **11.45 s**, p90 29.78 s, max 122.7 s
  * **17 dropped/aborted by a voice turn**: seal -> drop p50 12.17 s, p90 27.12 s, max 45.5 s
* 51 (28 %) issued at once (`first` 27, `summary` 12, `grew` 12).

Reseal -> HIS next request: the 12 that paid, p50 **11.4 s**, p90 22.6, min 0.98,
max 45.5. The 97 that did not, p50 31.1 s, p90 637.3 s.

Costs of the pieces:
* seal itself (`at` -> ledger ts): p50 **222 ms**, p90 297, max 437.
* covering warm `total_ms`: p50 **1,393 ms**, p90 3,873, p95 5,485, max 14,009 (148
  of 159 actually paid a block).
* any warm that pays a whole block (n = 512): `total_ms` p50 1,522 / p90 3,148 /
  p95 4,139; `ttft_ms` p50 1,109 / p90 2,022; `uncached` p50 2,313.
* a warm that is already cached (n = 1,344): `total_ms` p50 555, `ttft` p50 246.

## 4. The reseal slack distribution, and the skip question

**The four `slack 58` samples are ONE state read four times, not four samples.**
All four are the startup `first` seal `17508 -> 17600, 58 filler words`, identical
c0, identical filler count, 20 turns, at the four restarts — Ryan has not spoken
since 05:45:47Z, so the region has not moved. n = 4 readings, n = 1 distinct state.

**ALIGN_HEAD costs 33 on this box, not 34.** The instrument gives it exactly:
`slack = max(0, count - c0 - overhead - 1)` (`align.py:684`), so
`overhead = count - c0 - slack - 1`. All twelve new-instrument lines read **33**:
712-678-1, 1473-1439-1, 92-58-1. The docstring's 34 is `(count - c0) - words`, which
is `overhead + 1` (the filler block contributes `words + 1` tokens). Consequence for
the window: `first = n*ceil((c0 + overhead + 1)/n)`, so a base `d` tokens below a
boundary reaches it iff **d >= 34**; the unreachable window is **d in [1, 33]**,
33 tokens of 1,600 (2.06 %). `d = 0` takes the early-return branch (slack 0, the
cliff edge, no skip).

Retrospective slack over the whole window (c0 and count parsed from all 184
`prefix alignment` lines paired to their `re-sealed` line since the serve line):

| d = distance of the base below the boundary it reached | n |
|---|---|
| **d in [1,33] — INSIDE the skip window** | **0** |
| d in [34,99] | 5 — all `first`, `17541->17600` (d 59) and `17508->17600` (d 92) x4 |
| d in [100,399] | 5 (3 `first`, 2 `summary`) |
| d >= 400 | 174 |

minimum d by reason: **first 59, summary 231, grew 1,261**.

* **Has any reseal ever skipped? No.** `grep -c "prefix alignment SKIPPED"` over a
  120 MB tail of `brain.log` = **0**. `blocks_after - blocks_before` is 1 on 172 and
  2 on 12, and every one of the 12 is a `first`(11) or `summary`(1) seal whose
  `want = estimated_blocks` was 2 — a floor the caller asked for, not a skip. No
  `grew` seal has ever advanced more than one block.
* **A `grew` reseal structurally cannot skip here.** Its floor is
  `pt_before + 1600` with `pt_before` a multiple of 1,600, and the unsealed overhang
  is p50 94 / p90 216 / max 339 tokens, so d is 1,261-1,506. A skip would need one
  turn to add >= 1,567 tokens.
* **The exposure is the `first` and `summary` seals**, whose `want` is a word-count
  estimate. The live one sits at d = 92 with 58 of margin: **59 more tokens of
  transcript and the startup seal goes to 19,200 instead of 17,600.**

CORRECTION to the brief's cost model for a skip. A skipped reseal does **not** cost
his next turn 1,600 uncached tokens by the same mechanism as the warm-timing mode,
and it **is** distinguishable in the uncached count:

* a skip moves the seal one extra block UP; the warm then caches that seal, and his
  turns read `uncached = tail` as before. The standing cost is **1,600 extra
  permanently-CACHED prefix tokens on every turn** (KV space and attention, not
  prefill) plus one extra 1,600-token prefill on the warm that first covers it, plus
  one of `history_max_blocks` consumed, which brings the summary fold forward. On
  results 69's fit (`TTFT = 237.9 + 0.4715 x uncached`) cached tokens do not appear,
  so its TTFT cost is ~0 and it is NOT the 754 ms mode.
* if a skip and the warm-timing mode coincide, his turn pays **3,200**, not 1,600,
  and Part A's own check (`uncached - (prompt mod 1600) in {0, 1600}`, true 99/99)
  would have caught it. It did not fire, consistent with 0 skips.

CORRECTION to the instrument trap as stated. The `reachable = max(n*ceil(c0/n),
floor_tokens)` guard (`align.py:681-683`) is right, but the naive
`(count - n*ceil(c0/n)) // n` reads **0 on 184 of 184** history reseals in this
window and **0 on the last 37 distinct alignment lines** (at n = 1600 and at
n = 1568). The floor and the naive boundary coincide on every live line, because
`pt_before` is a multiple of the block and the overhang is under one block. The
"32 of 37 would read skipped > 0" figure does not reproduce on this data.

## 5. The three candidates, each costed both ways

### (c) a request that finds a warm in flight waits, up to a bound — RULED OUT

**It fires on 0 of 12.** On all twelve the warm had not been sent; it was pending
behind the speech hold and was dropped at admission. There is no in-flight warm to
wait for. Saving: **exactly zero on the measured population.**

Were it to fire, the bound would have to come from the warm's own distribution: a
covering warm is p50 1,393 ms, p90 3,873 ms, p95 5,485 ms, max 14,009 ms, and the
warms that pay a block are p50 1,522 / p90 3,148. The prize is 754 ms. **A bound
large enough to be worth waiting for (>= p90, 3.9 s) is five times the prize, and a
bound small enough to be safe (750 ms) is under the warm's p50, so it would expire
on more than half the occasions it fired** — paying the wait AND the block. It
converts a 754 ms cache miss into a deliberate stall in front of Ryan's reply, and
the stall is before the first token, where the robot is silent.

### (a) warm at the instant of the re-seal, while the robot is still speaking

Saves 10 of 12 (the two turns at 0.98 s and 1.28 s after the seal still land inside
a p50 1.52 s warm; at p95 4.1 s it is 3 of 12 still exposed; at the warm's max
14.0 s, 7 of 12).

What it costs when it goes wrong:
* It is **engine work inside his reply's decode**, not beside it. A warm that pays
  a block prefills a p50 of **2,313 uncached tokens** with `ttft` p50 1,109 ms /
  p90 2,022 ms. Results 106 A.2 measured a describe in flight at PENDING costing
  **+1,230 ms p50 TTFT** (CI [+935, +1,770], z = 4.15, band-matched +1,310) and says
  plainly that the cost is **sharing the batch, not queueing**
  (`request_queue_time_seconds` 0.000 across that window). The warm here is larger
  than a describe's prompt.
* The failure is not a slower TTFT; it is a **gap in speech**. The decode feeding
  the TTS is what slows. Nothing in `docs/results/` measures a warm's prefill
  against the decode of a reply in flight, so this cost is **unmeasured**, and it
  lands on every one of the 132 deferred seals (72 % of them), not on the 12.
* It is not a knob over one line. It reverses task 18's 2026-09-07 ruling in two
  independent places: `_defer_warm` (`app.py:3693`) AND the gateway's own ambient
  admission, which raises `AmbientHeld` at `gateway.py:623` for any ambient call
  while the hold is held, plus `VoiceAdmission.run_warm`. A knob that only skipped
  `_defer_warm` would be refused by the gateway and land in the `AmbientHeld`
  handler (`app.py:2434-2441`), which re-defers it — i.e. no change at all.

### (b) defer the re-seal until the warm can follow it at once — THE ONE THE EVIDENCE SUPPORTS

Take the seal at the valve's release (`audio.end`) instead of at `_finalize`. The
seal and its warm then run back to back, and a turn arriving during the reply finds
the region UNSEALED rather than sealed-and-uncached.

What it saves, from the measurement: the unsealed overhang a `grew` seal pads is
**p50 94, p75 144, p90 216, max 339 tokens**. So on the 12 his turn pays
`tail + ~94..339` instead of `tail + 1,600`: **1,261 to 1,506 tokens saved, ~595 to
710 ms at 0.4715 ms/token**, on 12 of 99 turns (12.1 %). The p90 of his whole
uncached distribution falls from 1,826.8 to ~500.

What it costs when it goes wrong:
* **The exposure window moves, it does not vanish.** Today it is
  `[_finalize, audio.end + warm]`, p50 ~13 s wide. Under (b) it is
  `[audio.end, audio.end + seal + warm]`, p50 **1.6 s**, p90 **4.2 s**
  (seal p50 222 / p90 297 ms, warm p50 1,393 / p90 3,873 ms). Measured against his
  actual arrivals: the interval from an `audio.end` release to his next request has
  **min 3.60 s, p05 6.43 s, p10 7.60 s; 0 of 108 within 2.0 s and 2 of 108 within
  4.2 s.** So (b)'s residual window would have caught **0 of 12 at p50 and at most 1
  of 108 at a p90 warm.**
* **Every turn inside the reply pays the overhang** instead of nothing. Today a turn
  arriving after the seal but after the warm too pays only the tail; under (b) a
  turn arriving mid-reply pays `tail + 94..339`. That is the 17 dropped occasions,
  and it is 17x cheaper than what they pay now. If he barges in repeatedly the
  overhang accumulates (94 per turn), and the safety valve is already written:
  `needs_reseal`'s at-ceiling branch tolerates up to a whole block of unsealed lines
  (`history.py:1279-1286`).
* **Two entry points must carry the gate, not one.** `_schedule_per_turn_seal`
  (`app.py:3255`) is the per-turn path, but `_on_history_reseed` (`app.py:3145`),
  signalled from inside `ContextAssembler.build`, creates the same
  `per_turn_seal` task at `app.py:3190`. A knob on one leaves the other firing
  mid-reply. `reseal_history`'s other two callers — `realign_and_rewarm` and
  `rebuild_prelude_and_rewarm` — must NOT be deferred: their base has moved and a
  delayed seal there is `StaleAlignmentError` territory (`assembly.py:905-925`).
* **A deferral that never resolves loses the seal.** `_defer_warm` already has this
  problem solved (`_warm_pending`, `on_release`, `_wait_voice_warms` polling at
  `POLL_S = 0.05`, `voice_admission.py:17`); a deferred seal needs the same pending
  record plus a backstop, or a reply that ends without an `audio.end` (a cancel, a
  barge, a closed socket) leaves the region growing.
* Longer between `_finalize` and the seal means more chance a tools realign or the
  04:00 prelude rebuild moves the base underneath it. That is already refused
  loudly (`StaleAlignmentError`) and re-taken by the realign's own re-seal, so it
  costs one reseal, not a wrong one.

A note on (b)'s variant: "take the seal but keep serving the previous seal's bytes
until a warm confirms them cached" is the same thing — the seal only ever APPENDS
filler (`history.py:1466-1476`, `per_turn_body`), so withholding the new bytes is
byte-identical to not having sealed. (b) is the cheaper mechanics.

## 6. Things in Part A or the brief the data contradicts

1. **"Ryan has spoken no voice turn since the restart" (results 96 Part A, read at
   05:29Z) is now out of date.** Ten `speaker_1` voice turns landed 05:39:41 ->
   05:45:47Z. The post-TOOLS.md arm exists: **n = 10, p50 299.5, p90 419.7, k=1 = 0**.
   Too small to rule on, but C.2's second arm is no longer empty, and the tail did
   not grow with TOOLS.md's +276 tokens (it is in the stable prefix, not the tail).
2. **The brief's "Ryan has not spoken since 05:48:35Z"** — 05:48:35 is an alignment
   line. His last `speaker_1` voice turn is **05:45:47.641Z** (id 7571); 05:46:12 is
   `speaker_2` and 05:48:31 has `speaker` NULL.
3. **"four consecutive samples of slack 58"** — four readings of one unchanged state
   (same c0 17508, same 58 filler words, same 20 turns), not four samples.
4. **`ALIGN_HEAD` costs 33, not 34**, read off the new instrument's own arithmetic on
   all 12 live lines. The unreachable window is d in [1,33].
5. **A skipped reseal does not cost his next turn 1,600 uncached tokens**, and it is
   not indistinguishable from the warm-timing mode: see section 4.
6. **The naive `skipped` formula does not misfire on live data** (0 of 184, 0 of the
   37 distinct lines, at either block value). The guard is correct; the "32 of 37"
   figure does not reproduce.
7. **`align.py:679` cites `history.py:1810`; the line is 1827.**
8. Part A's "12 turns ... he spoke between a re-seal and its warm" is right, and now
   exact: he spoke between a re-seal and a warm **that was never sent**.

## Files

`<scratchpad>/96B/`: `load.py`, `gap2.out`, `gap3.out`, `gap4.out`, `place.out`,
`growth.out`, `seq.out`, `seq2.out`, `twelve.out`, `bcost.out`, `sim.out`,
`align_lines.txt`, `pairs.txt`, `seq.txt`, `warmlog.txt`, `recs.pkl`.

### Orchestrator's note: a second speaker was heard and the floor still read solo

Part B's read found **`speaker_2` on turn 7573 at 05:46:12.279Z**, which I
confirmed: ten `speaker_1` turns 05:39:41-05:45:47, then **`speaker_2`**,
then one with `speaker = None` at 05:48:31.

**This matters to task 102 C.1, which declared the floor classifier
unmeasurable because "with one person in the room it is never called".**
That framing is too kind to the instrument. Checked directly:

    05:45:47  gate='presence:present rest:awake floor:solo'  (speaker_1)
    05:46:12  gate='presence:present rest:awake floor:solo'  (speaker_2)
    05:48:31  gate='presence:present rest:awake floor:solo'  (speaker None)
    model_gateway rows carrying tags.kind since 05:40: 0

**A second voice was heard, attributed to a distinct speaker, and the gate
still read `floor:solo` on that very turn -- with no classifier call.** So
the precondition is not "a second person in the room" as C.1 assumed; on
this evidence **voice diarization alone does not reach it.** Either the
room model saw one person throughout, or `score.solo` does not consult the
speaker at all (`gates.py:1510-1516` returns before `_classify`).

**Consequence for task 102's day-two read: asking for "a second voice" may
not satisfy C.1.** It needs whatever `score.solo` actually reads, and that
should be established at file:line before anyone waits on a second person
to make the classifier measurable. **Recorded here rather than acted on**
-- it is task 102's, not 96's.

### [CORRECTION 2026-09-25] Part B named the wrong two callers

Section 5(b) above says *"`reseal_history`'s other two callers —
`realign_and_rewarm` and `rebuild_prelude_and_rewarm` — must NOT be
deferred"* (lines 611-612). **Both names are wrong, and the conclusion is
right.** gx10-2 caught it against its tree and I confirmed it against
mine.

**`reseal_history` has FOUR callers, not three:**

    app.py:3235   _on_history_reseed      entry point, gated at :3229
    app.py:3358   per_turn_seal           entry point, gated at :3311
    app.py:3566   summarise_history       NOT gated -- correct
    app.py:4084   _arm_summary_retry      NOT gated -- correct

**`realign_and_rewarm` does not call `reseal_history` at all** (read its
body, not a grep of the file), and **`rebuild_prelude_and_rewarm` is a
module function at `context/prelude.py:350`, not a `Brain` method.** The
pair that must stay ungated is **`summarise_history` and
`_arm_summary_retry`**, for the reason the original sentence gave: their
base has moved, which is `StaleAlignmentError` territory.

**Why this is worth correcting rather than leaving as a near-miss: a
future reader checking "are the right callers exempt?" against the
original list would have been checking two functions that do not call
`reseal_history`** — and would have found nothing wrong either way,
because there is nothing there to find. **A check against the wrong name
passes for the wrong reason**, which is the same shape as the `gate IS
NULL` filter that matched zero rows for ever and the literal-versus-
constant grep that read a live field as having no writer.

`_defer_per_turn_seal` (`app.py:3846`) is called from **exactly two
places, `:3229` and `:3311`**, and they are the two seal entry points.
Verified on this tree before the lever was landed.

### [2026-09-25 16:5xZ] The lever's first firing, live — and the regression it did NOT cause

gx10-1, read-only. Store `file:…/hexapod.db?mode=ro`; `brain.service`
`MainPID=3568849` (wrapper), brain child **3568858** (3 fds on the store),
active since **2026-09-25 11:11:45 UTC**, `NRestarts=0` — the restart that
turned `BRAIN_HISTORY_DEFER_RESEAL` on. **Nothing restarted, nothing sent to
session `reachy`, no commit.** No text of his or the robot's is in this
section; ids, roles, counts, char-lengths, shas and timings only.

Ryan spoke at 16:40:03Z for the first time since 05:48:35Z, so these are the
**first deferrals the lever has ever taken**. `/health.history_seal_deferrals`
read `{"backstop":0,"deferred":3,"pending":[],"resumed":3}` at 16:42:14Z.

#### 1. The finding that matters: the warm followed every resume, and none was dropped

**That is the defect 96 B was built for** — the warm deferred at the seal and
then DROPPED when he spoke, never slow and never in flight. It did not recur:

| # | deferred | resumed (reason) | held | seal (`history_reseed`) | **warm completed** | warm's own numbers | next turn's `cached_tokens` |
|---|---|---|---|---|---|---|---|
| 1 | 16:40:05,322 | 16:40:05,323 (`terminal final`) | **1 ms** | 16:40:05.721 `first` 0→1 blk, 16000→17600 | **16:40:10,510** (4,788 ms) | prompt 17617 / cached 16000, history 2 turns / 1 blk | `rb3f27e0adbc9` **17600** |
| 2 | 16:40:17,269 | 16:40:20,084 (`audio.end`) | **2,815 ms** | 16:40:20.320 `grew` 1→2, 17600→19200 | **16:40:23,167** (2,846 ms) | prompt 19217 / cached 17600, history 4 turns / 2 blk | `r95499549c494` **19200** |
| 3 | 16:40:27,608 | 16:40:30,627 (`audio.end`) | **3,019 ms** | 16:40:30.871 `grew` 2→3, 19200→20800 | **16:40:36,294** (5,422 ms) | prompt 20817 / cached 19200, history 6 turns / 3 blk | `rc35d676efa3a` **20800** |

The deferrals attach to assistant turns **7580** (`r76f2e75a210d`), **7582**
(`rb3f27e0adbc9`) and **7584** (`r95499549c494`); each
`waits for the last audio chunk` line lands 1–3 ms after that turn's own
`turns.ts`, which is the view hook firing.

**Deferral 2 is the load-bearing one.** Its warm finished at 16:40:23,167 —
**1.31 s before his 16:40:24.478Z utterance** — and that turn's `runs` row
reads **`prompt_tokens 19489 / cached_tokens 19200`**, a full-cache hit on the
block the deferred-then-resumed warm had just prefilled. Deferred, resumed,
warmed, and used, inside 7 s.

Two further deferrals landed while this was being written (16:44:12,617 →
resumed 16:44:38,904; 16:45:11,863), so the `deferred` counter is above the 3
that `/health` showed at 16:42:14Z. A counter read is a reading with a time.

Log lines (`~/.local/state/hexapod/log/brain.log`, `awk`/`grep` on the slice —
never read whole, 456 MB):

    grep -aE "^2026-09-25 16:(39|4[0-5])" | grep -aiE "warm|audio released|waits for the last audio chunk|prefix alignment"

#### 2. The aligner lines

    16:40:05,720  prefix alignment: 16075 -> 17600 tokens, 1491 filler words, 4 token counts, block 1600, skipped 0, slack 1491
    16:40:20,320  prefix alignment: 17645 -> 19200 tokens, 1521 filler words, 4 token counts, block 1600, skipped 0, slack 1521
    16:40:30,871  prefix alignment: 19249 -> 20800 tokens, 1517 filler words, 4 token counts, block 1600, skipped 0, slack 1517
    16:40:59,020  prefix alignment: 16122 -> 17600 tokens, 1444 filler words, 4 token counts, block 1600, skipped 0, slack 1444   (session reachy-iv)
    16:44:39,147  prefix alignment: 20989 -> 22400 tokens, 1377 filler words, 4 token counts, block 1600, skipped 0, slack 1377

No `bootstrap sealed` line falls in the slice; the bootstrap seal predates it,
at the 11:11:45Z start.

* base → padded: 16,075→17,600; 17,645→19,200; 19,249→20,800; 20,989→22,400.
* **`skipped` reads 0 on all five — now 189 of 189 reseals.** Consistent with
  the structural argument that a `grew` seal cannot land in the last
  `ALIGN_HEAD` tokens below a boundary.
* `slack` equals `filler words` on every line.
* **`ALIGN_HEAD = 33 real tokens` checks out** against all three `reachy`
  lines: 17600−16075 = 1,525 against 1,491 + 33 = 1,524; 19200−17645 = 1,555
  against 1,521 + 33 = 1,554; 20800−19249 = 1,551 against 1,517 + 33 = 1,550.
  One token over on each, which is the word→token rounding, and **nowhere near
  the docstring's 34** (overhead + 1).

#### 3. `backstop: 0` — reachable, with a real writer, but it does NOT mean what the brief assumed

**Correction, recorded as its own item.** `backstop: 0` means **every deferral
was resolved by SOME release inside the bound**. It does **not** mean every
reply ended with an `audio.end`: **one of the three released on
`terminal final`**, not on audio (deferral 1, 16:40:05,323). The two statements
are different and the row says which.

The counter has a real writer and a non-zero is reachable:

* `_seal_backstop` (`brain/src/brain/app.py:3898-3925`) increments
  `self._seal_backstop_fired` at `:3919` and logs a WARNING naming the owed
  sessions.
* It is armed by `_arm_seal_backstop` on **every** deferral (`app.py:3882`).
* It fires when `_seal_pending` is still non-empty after
  `self._history_defer_backstop_s`, **hard-coded 60.0 s at `app.py:1385`**
  (no env knob).
* `seal_deferrals()` (`app.py:3934`) is what `/health` publishes.

So a non-zero needs one deferral to go 60 s without a release. **Longest hold
observed: 3,019 ms — 5 % of the bound.** The zero is known reachable, not a
reader with no writer.

#### 4. The lever did NOT cause the "it has lost its own last line" report

Ryan reported at ~16:45Z that the robot did not have its own previous line in
context. The lever had been on for 5.5 h and was the obvious suspect. **It is
exonerated, on the source and on the rows, and the way back was not taken.**

**Source.** `ContextAssembler.build()` (`context/assembly.py:959`) calls
`self.refresh_history(session_id or "")` at **`:1069`** and takes
`region.region_text()` from the region it just refreshed, on **every** build.
`refresh_history` (`assembly.py:852-861`) reads the session's new `turns` rows
in unconditionally. `region_text()` → `per_turn_body()`
(`context/history.py:1466-1476`) returns `_sealed_text + "\n" + unsealed_text()
+ "\n"` — sealed **plus everything appended since the last seal**. The only
code path that removes an entry is `drop_to_ceiling()` (`history.py:1494`,
"the only place anything leaves the region"), and `seal()` states `per_turn`
**never** drops (`history.py:1819-1822`).

`_defer_per_turn_seal` (`app.py:3831-3885`) only decides **when**
`per_turn_seal` → `reseal_history` runs, and `reseal_history`
(`app.py:3647-3714`) does exactly two things: `assembler.seal_history()`
(re-pad to the next block boundary) and `warm_prefix()`. **Neither touches
which conversation turns the next prompt carries.**

> **The deferred re-seal moves the re-padding and the warm, and never the
> content. It cannot remove an already-written assistant turn from the next
> prompt.**

**Rows.** `turn_request` ledger id **644660**, ts 2026-09-25T16:40:24.532Z, run
`r95499549c494`, `request_index` 1:

* `history_row_ids = [7579, 7580, 7581, 7582]` — roles user, assistant, user,
  assistant. **7582, the 16:40:17Z assistant turn, is present.**
* `history_run_ids = ["r76f2e75a210d","r76f2e75a210d","rb3f27e0adbc9","rb3f27e0adbc9"]`
* `fold = {sealed_blocks:2, max_blocks:8, sealed_tokens:3200, lines_words:38,
  dropped:0, reseeds:2, last_row_id:7583, boundary_seq:7578,
  layout:"per_turn", at_ceiling:false, promises_cut:0}`

**Timing, independently.** The seal for 7582 was deferred at 16:40:17,269,
resumed at 16:40:20,084 and **completed at 16:40:20,320 — 4.16 s BEFORE his
16:40:24.478Z utterance.** Nothing was pending at that instant; `sealed_blocks
= 2 / sealed_tokens = 3200` on the 16:40:24 request is that seal already
landed. `/health`'s empty `pending` at 16:42:14Z says nothing about 16:40:24;
the log lines do, and they agree.

**The pre-lever control, which is the load-bearing half.** The knob was unset
and OFF by default for the whole day before 11:11:45Z, and Ryan says he has
seen this "a number of times". Predicate: *is the previous same-session
assistant turn in `history_row_ids`?*

    WITH r AS (SELECT id, ts, CASE WHEN json_type(json)='text'
                                 THEN json_extract(json,'$') ELSE json END AS j
                 FROM ledger WHERE source='gateway'
                  AND ts >= '2026-09-25T00:00:00' AND ts <= '2026-09-25T23:59:59'),
    tr AS (SELECT ts, json_extract(j,'$.run_id') AS run_id,
                  json_extract(j,'$.session_id') AS sess,
                  json_extract(j,'$.fold.last_row_id') AS last_row,
                  json_extract(j,'$.history_row_ids') AS hist
             FROM r WHERE json_extract(j,'$.event')='turn_request'
              AND json_extract(j,'$.request_index')=1)
    SELECT tr.ts, tr.run_id, tr.last_row,
           CASE WHEN EXISTS (SELECT 1 FROM json_each(tr.hist)
                              WHERE CAST(value AS INTEGER) =
                                (SELECT MAX(t.id) FROM turns t
                                  WHERE t.session_id='reachy' AND t.role='assistant'
                                    AND t.id < tr.last_row))
                THEN 'PRESENT' ELSE 'MISSING' END,
           (tr.ts < '2026-09-25T11:11:45')
      FROM tr WHERE tr.sess='reachy' ORDER BY tr.ts;

**36 of 36 exchanges PRESENT — 29 of them pre-lever, 7 post.** The single
non-PRESENT row is run `r76f2e75a210d` at 16:40:03.550Z, the first turn after
the restart, with `history_row_ids=[]` and `boundary_seq=7578`: the region
starts empty at a restart and everything ≤7578 lives below the boundary in the
bootstrap prefix (system message 55,476 chars on that request). **That is the
boundary mechanism, not a loss.**

**So the fault Ryan describes does not show up as a missing turn in the prefix,
pre-lever or post-lever. The plumbing is exonerated.** What it is instead is
recorded in results 109, this date — a structural finding about where the
robot's own last line SITS in the prompt, not whether it is there.

**A trap that nearly produced a false regression report** is recorded in
results 108 §C.6.5: the first pass of this control used `last_row_id - 1` as a
stand-in for "the previous assistant turn" and reported 3 misses, all three
false because ids 7555/7556, 7575/7576 and 7585/7586 belong to
`session_id='reachy-iv'`. The same-session predicate above is the fix. Also
§C.6.4: `brain.log` timestamps use a SPACE, not a `T`, and the first grep for
the seal lines returned zero rows with no error.

#### 4. `deferred` and `resumed` DO NOT PAIR — read `pending` and `backstop` instead

**Recorded 2026-09-25 17:1xZ, after `/health` read
`{"backstop":0,"deferred":14,"pending":[],"resumed":7}`.** Read with the
obvious pairing assumption that is seven lost seals. It is not: the two
counters count different things, by design, and the difference is a
coalescing count.

* `_seal_pending` is a dict **keyed by SESSION** — `app.py:3869` does
  `self._seal_pending[session] = {...}`, an **overwrite**, not an append —
  while `self._seal_deferred += 1` fires on **every deferral attempt**.
* The release (`_on_seal_release`, `app.py:3927-3937`) does
  `owed = list(self._seal_pending)` and then `self._seal_resumed += len(owed)`,
  so `resumed` counts **pending records released, one per session**, never
  deferrals.
* Two turns deferring on the same session before a release therefore give
  `deferred += 2` and `resumed += 1`. Nothing is lost: the single
  `_start_per_turn_seal(session)` that follows seals that session's whole
  region, so the second turn's seal is taken by the same call.

**So the health condition is `pending` empty and `backstop` 0**, not
`deferred == resumed`. `deferred − resumed` is the coalescing count. A
non-zero `backstop` remains the thing to look at, and is named by the replies
that ended without a release inside the 60 s bound (item 3 above), never
merely counted.

**This qualifies §1's reading of the first firing.** The 3 / 3 reported at
16:42:14Z was numerically right, and it paired only because his three replies
were spaced far enough apart that each released before the next deferred. The
pairing was a property of that conversation's timing, not of the counters. At
14 / 7 the same reading manufactures seven lost seals out of correct
behaviour.

**Owed, not done:** the same sentence belongs beside the field in
`seal_deferrals()`' docstring (`app.py:3939-3944`), where the next reader will
actually look. It is a docstring-only change to a package the live brain unit
imports, so by the worktree rule it rides the next brain landing with the
whole-tree run rather than going in unaccompanied — a restart publishes the
tree on disk, and an edit whose only value is documentation does not earn its
own publish.

# Task 70: the first request's uncached tail, then the first-clause floor

Brief: `docs/tasks/70-tail-and-floor.md`, with its Part A amendment
(2026-09-23 03:42Z), its Part B amendment (03:25Z) and the correction appended to
that amendment (03:30Z). Box: gx10-1. Raw under `bench/70/gx10-1/`. Written
2026-09-23 04:2xZ (`date -u`, this box).

The findings of Parts A and B are mirrored into
`docs/rules/turn-latency-invariants.md` (invariants 3 and 8) in the same push by
the planning session; this file is the record and that file quotes it.

**What this file establishes.** Ryan's first request past the seal is 486 tokens
and its composition is known segment by segment with residual 0; about 60 % of
them are ours. That tail is worth ~230 ms, not the ~1.1 s results 69 Part C
assumed, and Part A.2 corrects that premise with the query. The larger cost was
the seal itself landing 164 tokens off the engine's 1,600-token grid, which made
one warm family cost 1,030.3 ms instead of 237.4; it is fixed, published at
`e0be9bbd`, and accepted on three reads plus the re-seal read that was owed when
this file was begun and arrived while it was being written. Part B refits the
first-clause conversion constants, records the wrong path taken to them, and
defines the arm; **B's publish has not been taken at the time of writing.**

---

## Part A.1 — Ryan's turn, decomposed past the seal

### The turn

    turns.id 7233   2026-09-22T07:38:53.004Z   session reachy   run r4a10e5ca8082
    role user   source voice   speaker speaker_1
    "No, but you can talk about it more coherently."

This is the last genuine voice turn in the store (results 69 "Also recorded" 4
establishes that the nine user turns after it are `[camera-presence]` arrival
wakes, not speech).

### The three anchor rows

`source='model_gateway'` rows carry **double-decoded** JSON, so every field is
reached as `json_extract(json_extract(json,'$'),'$.field')`. Reading that wrong
returns nothing, which is not the same as a field being empty (CLAUDE.md's
fourth count).

    ts (UTC)        kind     prompt   cached   sealed_tail  ttft_ms   system_sha
    07:38:50.313Z   warm     25,617   NULL     1            1069.5    332ffd6125fab7c1
    07:38:55.456Z   turn/1   26,086   NULL     -             577.094  332ffd6125fab7c1
    07:38:57.262Z   turn/2   26,127   25,600   -             578.595  332ffd6125fab7c1

The field names are the row's own: there is **no `kind` field** on a
`model_gateway` row — "warm" and "turn" above are `tags.consumer`, and `turn/1`
and `turn/2` are `tags.burst`.

`cached` is NULL on the warm and on request 1 because an aborted request returns
no usage block (the invariants file's instrument caveat); NULL is unknown, not
zero. The warm's own row says why in as many words: `error="AmbientAborted"`,
`aborted_for_voice`, `warm_pass 1/3`. Request 2 completed
(`finish_reason="stop"`), so its `cached_tokens` is the engine's own number.

**A trap for anyone re-deriving this by timestamp:** a *second* warm row sits
1 ms after the first, id 478445 at **07:38:50.314Z**, `periodic: true`, with
every token field null. Selecting "the warm at 07:38:50" by timestamp alone can
take the wrong one. The row used here is **id 478444**; the turn's two requests
are ids **478466** and **478467**, joined by `tags.run_id = r4a10e5ca8082`, and
`turns` carries a `run_id` column of its own (indexed, `turns_run`), so the
turn→request join is exact rather than heuristic.

### Why this is a record and not a reconstruction

Three facts, each checked rather than assumed, make the system message's size a
measured quantity for this turn:

1. `row_keys.system_sha` (`brain/src/brain/row_keys.py:948-999`) hashes the
   **rendered system message and the tool specs together**. The warm and both
   of the turn's requests carry the identical digest `332ffd6125fab7c1`, so the
   system message and the tool list were byte-identical across all three.
2. The warm is `sealed_only` (`assembly.py:725-731`): its prompt is exactly
   system + an **empty** user turn + the chat template's remainder, and
   nothing else — the empty user content is appended at `assembly.py:764-766`
   under the comment at `:759-763` that says why.
3. `SEALED_TAIL_TOKENS = 17` (`assembly.py:124`) is the thinking-off value of
   that remainder.

Therefore **system = 25,617 − 17 = 25,600 = 16 × 1,600 exactly** — sixteen whole
engine blocks. Request 2's `cached_tokens` of 25,600 is the engine agreeing with
that arithmetic from the other side of the wire, which is the second witness.

The distinction matters because CLAUDE.md records a decomposition that fitted
and had not happened (task 46 Part Q, 800 + 163). Here the split is not inferred
from a round number; the seal's size is read off a prompt that contains nothing
else, under a digest that says the prompt did not change.

### The decomposition — total 486, residual 0

    26,086 (request 1's prompt) − 25,600 (the seal) = 486

| segment | tokens | where it is placed |
|---|---|---|
| unsealed history (the last exchange) | **0 uncached** | `assembly.py:750-757`; `context/history.py:1249` (`unsealed_text`) / `:1268` (`region_text`) |
| `system_context`, the per-turn directive | **0** | slot `assembly.py:744`, selected `:748`, merged into the system message `:758` → `apply_system_context` at `:178` |
| tool specs (9 offered) | **0 past the seal** | attached to the request body at `gateway.py:1099-1100`; they render at the HEAD of the system message, inside the seal |
| `## Now` | **24** | `assembly.py:739` → `render_now`, `blocks.py:149-159` |
| room + self + recall, as a group | **430** | `blocks.py:268` / `blocks.py:860` / `recall.py:715` |
| his own words, the `Ryan: …` line | **15** | rendered `assembly.py:733`, slotted `:743`; the label passed at `turn/engine.py:3508` from `_speaker_label`, `:1564` |
| chat-template remainder | **17** | `assembly.py:124` |
| **total** | **486** | **residual 0** |

The unsealed history is 0 **for this turn**, not by construction: the seal had
already taken the last exchange. On a turn where it has not, that row is not
zero, and the total is correspondingly larger.

**Order and joins.** `render_tail` (`blocks.py:963`) joins the non-empty slots
with `"\n\n"` in the order now → room → self → recall → user. `fit_tail`
(`blocks.py:904`) caps the result at `TAIL_BUDGET_TOKENS = 500`
(`blocks.py:51`) — a word count, not the engine's count; see "Also recorded".

### Inside the 430 — an estimate, and labelled as one

**The 430 is exact. The split of it between room, self and recall is not**, and
nothing below should be quoted without that sentence.

Three readings bound it:

- the run's own recall event read **`hits 6, chars 462, truncated false`** —
  this one **is** in the store and was re-read at 04:25Z:

      SELECT ts,json FROM ledger WHERE source='gateway'
       AND json_extract(json,'$.event')='recall'
       AND json_extract(json,'$.run_id')='r4a10e5ca8082';
      -- 2026-09-22T07:38:57.263Z | hits 6, chars 462, truncated false,
      --   legs ["vec","turns_fts","ledger_fts"], total_ms 33.027

- over his turns whose recall event read `chars = 0`, room + self measured
  **255 to 289 tokens, median 268**;
- a live render today tokenized room at **125** and self at **158**.

So room + self ≈ 268 and recall ≈ 162, ±~17.

**The provenance of the second and third readings must be stated, because it is
not the ledger.** There is no assembly or tail event anywhere in the store: a
sweep of every `source`/`event` pair since 2026-09-21, every distinct top-level
key on `gateway` rows, and a text search for `tail_tokens`, `room_tokens`,
`block_tokens` and `"blocks"` returns nothing that carries a per-block token
size. The nearest thing, `history_reseed`, carries block *counts* and *prefix*
totals, never a room or self block's size. So the 255–289 figures and the
125/158 render are **offline measurements, not ledger reads**, and this file
cannot point a later reader at the rows behind them. The 430 is exact and
ledger-derived; everything inside it is not.

---

## Part A.1, the control — the bench row, which has no tail at all

`bench/69/gx10-1/suite/rows.json`, the 13th row (the artefact carries no `row`
key; this is its 1-based position in the file):

    kind budget   case reasoning
    prompt_tokens 18,975   cached_tokens 17,600   uncached 1,375
    first_content_ms 868.24   total_ms 1,423.70   completion_tokens 15   finish stop
    prompt_sha256 e1aaddf23c9528386314b7888c11dc407712a17c84166e75b87ba20cf54decb0

    .venv/bin/python3 -c "import json; r=json.load(open('bench/69/gx10-1/suite/rows.json'))[12]; \
      print({k:r[k] for k in ('kind','case','prompt_tokens','cached_tokens','first_content_ms','prompt_sha256')})"

Its 18,975 was rebuilt cumulatively through the engine's `/tokenize`, and the
`prompt_sha256` was verified against the row's own value **before** anything was
counted, so the thing tokenized is the thing the engine was sent:

    bootstrap                     10,806   (10,796 bare, + the 10-token wrapper)
    + namespace                      +14
    + synthetic history           +8,123
    + the user question              +25
    + the generation prompt           +7
    ------------------------------------
                                  18,975   = the row's own prompt_tokens

and the uncached region decomposes with the same residual as Ryan's turn:

    1,343 history tail + 25 user + 7 template = 1,375   (residual 0)

**Why this is the right control for A.3's read.** The bench row has no unsealed
history, no dynamic block, no recall, no per-turn directive and no tool specs,
and it does not go through `ContextAssembler.build` at all — it reaches past it
to the raw bootstrap prefix, so **there is no alignment in it to fix**. Nothing
in A.3 could shrink it, and the prefill *rate* it measures should therefore not
move. A control whose value cannot be changed by the intervention is the one
that can testify that the rate did not change.

---

## Part A.2 — whose tokens they are

Of the 486:

- **His: 61, 13 %.** 15 tokens of speech, the unsealed last exchange (0 on this
  turn because the seal had taken it), and recall (~162), whose *selection* is
  ours and whose *content* is his own past words.
- **Ours: ~292, 60 %**, plus the **17** of chat template, which is neither.

The three blocks that make up "ours", with what each costs and how stable it is:

**`## Now` — 23–24 tokens, and it carries the time to the minute.**
`render_now` at `blocks.py:149-159`, formatted at `:156` as
`%A, %B %-d, %Y · %-I:%M %p %Z`. It is constructed `protected=True` by its
caller (`assembly.py:739`; `TailBlock.protected` defaults False at
`blocks.py:901`), so it is the last thing `fit_tail` would trim. Every turn in a
new minute rewrites it, and because it is the first slot in `render_tail`'s
order, a change in its length moves the byte offset of everything after it.

**There is a second minute-resolution stamp**, and it is easy to miss: every
recall line carries one, `recall.py:767 _short_ts`, whose own comment says
"minute granularity, like `## Now`". Coarsening `## Now` alone would leave the
churn in place.

**`## Room model (live)` — ~125 tokens, and its text changes on EVERY turn**
even when the roster is identical, because the header and every roster line
carry "seen N s ago" — the roster line at `blocks.py:759` and the header at
`:319`, both through `ago()` at `blocks.py:191-198`.

The consequence is already recorded in the brain's own source, and is not a new
claim here: `assembly.py:703-706` notes that `## Self` was byte-identical across
three renders and still unreusable, because the room block above it changes
length and moves its offset. A prefix cache matches from the front; a block that
is stable but displaced is not a cache hit.

**`## Self (live)` — ~158 tokens, ours, and near-stable** (`render_self` at `blocks.py:860`,
`SELF_LINES` at `:836`, the `## Self (live)` header itself at `:794`). It is the strongest candidate for the A.3b that was not
taken.

**The stability is evidence, not an assertion.** Over the 24 recall-empty turns,
room + self measured:

    255, 260, 260, 261, 261, 261, 261, 261, 262, 262, 262, 266,
    267, 268, 269, 269, 269, 271, 273, 273, 275, 279, 280, 283,
    283, 285, 289

— a 34-token spread over two days. (The list holds 27 values against 24 turns;
see "Not established".)

### The correction results 69 Part C needs

**Results 69 Part C's premise of "roughly 1,900 uncached tokens" on a voice
turn is wrong, and it is wrong by a factor of about four at the median.**

The population is Ryan's genuine voice turns since 2026-09-21:

    session_id='reachy' AND role='user' AND source='voice'
      AND (speaker IS NULL OR speaker='speaker_1')

Rows whose `source` is NULL and whose text begins `[camera-presence]` are
arrival wakes, not turns, and are excluded — that is the identity-column rule,
and results 69 "Also recorded" 4 is the same fault caught on the other side.

**The metric needs its own sentence, because the obvious reading of it is
wrong.** Request 1 is the aborted first-clause request and **its own
`cached_tokens` is NULL**, so `prompt − COALESCE(cached,0)` on that row returns
the whole prompt — 22,371 at the median, which is not an uncached count at all.
The uncached figure is `request 1's prompt_tokens − the run's cached_tokens
taken from the completed sibling`, which is the invariants file's own caveat
("take the uncached count from the completed sibling") applied. On turn 7233
that is 26,086 − 25,600 = 486, the number Part A.1 decomposes.

Read at **2026-09-23 04:30Z**, joining `turns.run_id` to `tags.run_id` on
`tags.consumer='turn'` rows and taking the run's first burst's prompt against
its first non-null `cached_tokens`. The script is retained, read-only, and
prints both predicates:

    .venv/bin/python3 bench/70/gx10-1/first_request_uncached.py
    .venv/bin/python3 bench/70/gx10-1/first_request_uncached.py --until 2026-09-23

| population | n | p50 | mean | min | max | < 800 |
|---|---|---|---|---|---|---|
| `speaker='speaker_1'`, since 2026-09-21, **before today's conversation** | 64 | 489.5 | 763.9 | 307 | 3,500 | 49 |
| the same, **including the six turns he spoke at 04:22–04:25 today** | 70 | 488.5 | 732.5 | 307 | 3,500 | 55 |
| `speaker IS NULL OR 'speaker_1'`, since 2026-09-21, now | 73 | 488.0 | 719.4 | 307 | 3,500 | 58 |

**The p50 is 488–490 uncached tokens on every variant, and the extremes 307 and
3,500 are identical on all three.** The handoff's figures — n 64, p50 488.5,
mean 713.1, min 307, max 3,500, 51 under 800 — reproduce the population size,
the extremes and the median, **but not the mean or the under-800 count**, and no
variant tried here returns 713.1 / 51 exactly. That is recorded rather than
smoothed over: the median and the extremes are what the conclusion rests on, and
they hold; the mean's derivation is not re-established.

On results 69's fit, TTFT = 237.9 + 0.4715 × uncached, a median of 488 is
**468 ms, not 1,134 ms**. The fixed cost is 237.9 ms of it, so **the whole
per-turn tail is worth about 230 ms** — which is the ceiling on anything A.3b
could ever buy, and it is stated as a ceiling rather than a prize. Every variant
above gives the same answer: 442 to 518 uncached at the median across every
window and predicate tried, none of them anywhere near 1,900.

The correction has been applied to `docs/results/69-performance-baseline.md`
Part C as a dated line beside the original, not by rewriting it.

---

## Part A.3 — the seal alignment: the fault, the fix, the publish

The tail is worth ~230 ms. The seal was worth ~800 ms, on every warm and on both
of his per-turn requests, and it was ours entirely.

### The fault

**The history region's first seal raced the tools realign at boot**, and
recorded its size against a base measured with one fewer tool. The brain's own
log for the 02:31:56 boot, verbatim and in order:

    02:31:56,045  prefix alignment: 12728 -> 12800     8 tools on the count
    02:31:56,207  prefix aligned 12855 -> 14400 (8 tool(s) counted)
    02:31:56,247  tools: family rest registered ... scheduling a realign
    02:31:56,575  prefix alignment: 12892 -> 14400     the SAME string, 9 tools
    02:31:56,638  re-sealed (first) ... prefix 14400 -> 16000
    02:31:56,880  prefix REaligned 13019 -> 16000 (9 tool(s) counted)

**The seal lands between the realign's two pads** — after the realign has
started and before it has finished — and so records a size that was never true.

The chain, file by file:

- `Brain.reseal_history` (`app.py:3496`) builds a counter through
  `prefix_token_counter` (`app.py:2772`, whose `specs` argument defaults to
  `warm_tool_specs()`, `:2779-2782`) — that is, it renders the tool specs **as
  of now**, which at 02:31:56,638 is nine.
- `ContextAssembler.seal_history` (`def` at `assembly.py:560`) passes the
  **previous** alignment's recorded size at `:620`
  (`region.seal(self.aligned.text, self.aligned.tokens_after, aligner)`),
  because `align()` assigns `self.aligned` only near its end (`:501` / `:504`,
  returning at `:519`) — so mid-realign the attribute still holds the 8-tool
  figure.
- `SessionHistory.seal` subtracts those two counts at
  `context/history.py:1618` (`region_tokens = aligned.tokens_after -
  base_tokens`, the align call above it at `:1617`), and they are counts **of
  two different prompts**.
- The region then keeps BYTES, not a target (`context/history.py:1643`,
  `self._sealed_text = aligned.text[len(base_text) + 2:]`), so the error is
  frozen into the region rather than recomputed later.
- `realign_and_rewarm` (`app.py:2939`) re-sealed nothing, so no later path
  corrected it.

On the wire the result was **16,000 + 1,436 + 17 = 17,453 with cached 16,000**:
1,436 stable tokens re-prefilled on every single request.

### The 164 tokens, measured against the engine

All three of the numbers in the brain's own log were reproduced from the prompt
files through the engine's `/tokenize` with no brain involvement:

    bare bootstrap          10,806 raw   /   10,796 net
    with 8 tool specs       12,738 raw   /   12,728 net    <- the log's 12728
    with 9 tool specs       12,902 raw   /   12,892 net    <- the log's 12892
    Δ                                          164

The 10-token wrapper was **re-derived rather than assumed**, and it cancels in
the difference in any case.

**164 is stable and is not an artefact of the list's length or the system
text.** It reads 164 on a 42 KB system message, on a 44-character one, and on a
10 KB one, and going from `[camera]` to `[camera, rest]`. And `rest` sorts to
position **7 of 9**, so this is a **mid-block insertion**, not a tail append —
which is why every downstream offset moves.

The spec list came from `build_core_families`, which is documented
side-effect-free. **`tests/test_prefix_warm.py` was NOT a usable source** and is
recorded as a failure of the obvious route: its fixture builds synthetic tool
stand-ins and asserts ordering, not schema text, so counting its specs would
have measured the fixture.

### Why the brain could not see it

`build()` reports **its own belief**:

    prefix_tokens = self.aligned.tokens_after  ...  += region.sealed_blocks * self.block
                                                          (assembly.py:752-757)

which came to **17,600**, while the engine saw **17,436**. Nothing anywhere
compared the two. That is the whole reason this ran for days with a ledger full
of the evidence: the brain's instrument was reading the brain.

### The scale, before the fix

Warm rows grouped by (prompt, cached) over the window from 2026-09-21T00:00Z to
the restart at 04:15:59Z, every family with n ≥ 25, read **2026-09-23 04:31Z**:

    prompt / cached / uncached      n     mean ttft    min      max
    17453 / 16000 / 1453          309      1030.3    838.4   2883.4   <- the fault
    21617 / 21600 /   17           93       290.2    179.9   1727.6
    17617 / 17600 /   17           87       335.7    204.6   1490.7
    15217 / 15200 /   17           84       224.2    201.6    294.2
    27217 / 27200 /   17           77       461.1    225.1   6100.9
    22417 / 22400 /   17           76       408.7    213.6   1666.8
    19217 / 19200 /   17           70       615.1    213.8   6561.3
    20817 / 20800 /   17           70       426.5    207.1   1861.9
    21617 /   NULL / 21617         67      5219.2   3586.4  63044.0   <- see below
    14417 / 14400 /   17           29       222.1    202.0    283.0
    16017 / 16000 /   17           29       237.1    192.7    744.1
    23217 / 23200 /   17           26       380.7    230.1   1535.6

    SELECT prompt_tokens, cached_tokens, count(*), avg(ttft_ms), min(ttft_ms), max(ttft_ms)
      -- all three reached as json_extract(json_extract(json,'$'),'$.<field>')
      FROM ledger WHERE source='model_gateway'
       AND ts>='2026-09-21T00:00:00Z' AND ts<'2026-09-23T04:15:59Z'
       AND tags.consumer='warm' AND prompt_tokens IS NOT NULL
     GROUP BY 1,2 HAVING count(*)>=25 ORDER BY 3 DESC;

**Every family whose `cached` is known is `N+17 / N / 17` with N a multiple of
1,600 — except `17453 / 16000 / 1453`, which is the largest of them all at
n = 309 and the only one above 17 uncached.** That is the finding, and it is
this table rather than any single row.

Three corrections to the table as the handoff carried it, all of them found by
re-reading it at 04:31Z rather than quoting:

- **The handoff's n for the fault family was 295; it is 309.** The family was
  still growing when the number was taken. It stopped at the restart — its last
  row is 04:15:33.461Z — so 309 is now final and will not move again.
- **A family was missing from the handoff's list entirely**, `23217 / 23200 /
  17`, n = 26. It is the same healthy shape, and its absence changes nothing,
  but a list presented as "every family" was not one.
- **The "220–460 ms" band is wrong as written.** Two of the healthy families sit
  above it on the mean — 19217 at 615.1 ms and 27217 at 461.1 ms — and both are
  dragged there by rare multi-second maxima (6,561.3 and 6,100.9), which are the
  engine serving something else in the same window, not the seal. The figure
  that is stable across every healthy family is the **minimum, 179.9 to
  230.1 ms**, and that is the one to quote.

**The twelfth family, `21617 / NULL`, is not a 21,617-token uncached read and
must not be quoted as one.** Its `cached_tokens` is NULL because those warms were
aborted (`AmbientAborted`, aborted for voice) and an aborted request returns no
usage block. NULL is unknown, not zero; the 21,617 is the whole prompt and the
5,219 ms mean is the time to an abort. It is printed here only so that the next
reader who groups this table does not meet it unlabelled.

### Why it sometimes landed right

**The discriminator is whether the region's first seal ran before or after the
realign settled** — not the day, not the load, not the session.

The log holds **20 stale-base first seals**, the earliest at 2026-09-19 22:08. A
session whose history region is **empty at boot** has nothing to seal then, seals
on its first turn instead, and lands right: at 11:48:45 the log reads
`prefix 16000 -> 17600`. And **every seal after a correct one stays correct**,
because the region's recorded size is then consistent with the base it is
measured against.

### The fix, committed at `e0be9bbd`

    e0be9bbd0e02c6e6af17c92e335f3f083bc4da35  2026-09-23T04:15:10+00:00
    task 70 A.3: the seal lands on the engine's block boundary

Three parts:

1. **The gate stack and the `rest` registration move above `_render_prelude` /
   `_align` in `Brain.start`**, so the tool list is complete before the first
   align runs and no realign is scheduled at all. The move is lines **1476–1512
   of the pre-fix file, not 1487–1512**, deliberately: the wider span carries the
   gates block's own comment with it, so the code and its reason do not separate.
   In the tree at `e0be9bbd` the moved block sits at `app.py:1478-1492` (its
   comment) and `:1504-1512` (the gate stack and the `rest` registration), with
   `self._render_prelude()` now below it at `:1515`; `Brain.start` begins at
   `:1321`. It was verified
   by AST that nothing the moved block loads is bound between the two positions,
   and `GateStack` touches no assembler, hub, view or pacing object.
2. **`realign_and_rewarm` re-seals every region after any realign**
   (the call at `app.py:2988` under the comment at `:2977-2987`, with
   `Brain._reseal_regions` at `:3009-3055`), so the
   path that moves the base is also the path that repairs what was measured
   against it.
3. **`seal_history` re-counts the base with the counter the seal is about to
   use**, and raises `StaleAlignmentError` when it disagrees with the recorded
   size. The exception type is `align.py:467-486`; **the re-count and the test
   are in the assembler**, `assembly.py:585-618` (`base_now =
   counter(self.aligned.text)` at `:611`, the inequality at `:612`, the raise at
   `:613-618`).

**Part (3) refuses rather than re-aligns, and that is the deliberate choice.**
Re-aligning at that moment would move the prefix the brain is currently serving
out from under `Brain.aligned` with no re-warm — which is the same class of
fault one level up, a size recorded against a base that has moved. Both callers
already record the error and keep the previous seal, so a refusal degrades to
the pre-fix behaviour for one seal rather than to a worse one.

### The tests

Four new tests, **each seen to fail against the current code** before the fix
was applied, by running them against a reverted copy of the tree on tmpfs. That
is CLAUDE.md's rule that a check is seen to fail before it is trusted, and it
was done for all four rather than argued for.

The first of them **drives the sequence, not the predicates**, and asserts **the
engine's arithmetic rather than the brain's**: unfixed, the seal reports ok and
the engine counts 12,380 — 1,404 past a 1,568 boundary, the same shape as the
live 1,453. A test that asked the brain whether it was happy would have passed.

A fifth test pins the ordering by reading `Brain.start`'s source, because
**`Brain.start` is exercised by no test in the tree**. That is a weaker
instrument than an execution and is written here as one.

No existing test was weakened.

**The whole tree, before the publish:**

    5,792 passed, 22 skipped, 1 xfailed, 1 failed

The one failure is `test_nothing_here_ever_touched_the_live_state_file`, which
asserts that a runtime file does not exist. It fails because **the LIVE brain
published that file at 02:31:56.332**, 93 minutes before the earliest edit in
this task. It fails identically on a pristine `git archive HEAD` copy, which was
checked rather than assumed. It is recorded as a failure, not explained away:
the test is asserting something about the box, not about the change.

### The publish, and its acceptance

Brain restarted at `e0be9bbd`, `NRestarts 0`. The ledger's own row:

    SELECT id,ts,json FROM ledger WHERE source='gateway'
     AND json_extract(json,'$.event')='brain_started' ORDER BY ts DESC LIMIT 1;
    -- 508651 | 2026-09-23T04:15:59.742Z | commit e0be9bbd0e02c6e6af17c92e335f3f083bc4da35

**04:15:59.742Z, not the 04:15:58Z the handoff carried** — 1.7 s later, read
from the row rather than from the step line. (The same row is followed in the
same millisecond by a `models_lock_engine_disagree`, the engine snapshot reading
None against the lock's `7c4f1bc…`; that is the brain starting before the engine
answers, it is not new, and nothing here depends on it.) Note also that this is
the **second** restart of the night — the first was 02:31:56.320Z, and it is the
one whose boot log Part A.3 quotes as the fault.

The boot log, in the order the fault used to occur in:

    family rest registered            <- BEFORE the align, which is part (1)
    aligning the stable prefix (9717 tokens by word budget, 9 tool(s) on the count)
    prefix aligned 13019 -> 16000 (+2981 padding, 10 block(s) of 1600, 9 tool(s) counted)
    (no `scheduling a realign` line at all)
    re-sealed (first) -- 14 turn(s), 0 block(s) -> 1, prefix 16000 -> 17600

The absence of the `scheduling a realign` line is the direct evidence for part
(1): there is no realign because there is nothing left to register.

On the wire, every `warm` row from 04:15:00Z (read 04:30:31Z):

    04:15:33.461   17453 / 16000 / 1453   ttft  950.5   the fault's LAST row
    ------------------------------------------------- restart 04:15:59.742
    04:16:01.364   17617 / 16000 / 1617   ttft 1035.3   transient, paying for the new block
    04:16:05.460   17617 / 16000 / 1617   ttft 2159.0   transient
    04:18:10.431   17617 / 17600 /   17   ttft  237.4   ACCEPTANCE
    04:20:11.033   17617 / 17600 /   17   ttft  239.9   and again
    04:22:11.645   17617 / 17600 /   17   ttft  235.1   and again

The handoff quoted the first three. The two that followed are added here because
a single acceptance row is one row: **three consecutive settles at 237.4, 239.9
and 235.1 ms** is the read.

**Before and after, on the same quantity:**

    17453 / 16000 / 1453   at 1,030.3 ms mean over 309 rows, min 838.4
    17617 / 17600 /   17   at   237.4, 239.9, 235.1 ms

**About 800 ms off every warm, and off both of his per-turn requests.** The 164
tokens the fix *adds* to the prefix are inside the seal and therefore cached;
the prefix got longer and the work got smaller.

**The two transient rows are invariant 4 working exactly as it is recorded** — a
prefix longer than one prefill chunk caches over successive passes — not a
partial failure of the fix. They are the price of the new block, paid once.

### The re-seal read, which was owed and arrived while this file was being written

This section was drafted as "still owed: it waits on Ryan speaking." **He spoke
at 04:22.** Six genuine voice turns, `turns.id` 7253 through 7267, turn_seq 5823
to 5835, beginning "Hey robot" at 04:22:14.866Z — the first since 7233, the turn
Part A.1 decomposes, 20 h 43 min earlier. The read below was taken at
**2026-09-23 04:30:31Z**, during the conversation, and it is a live read rather
than a controlled one; that is stated before the numbers, not after.

**The expectation was `19217 / 19200 / 17`. That is what the wire says:**

    04:22:16.743   turn/1   17927 / 17600 /  327   ttft  517.8
    04:22:18.383   warm     19217 / 17600 / 1617   ttft 1035.1   the new block
    04:22:22.322   warm     19217 / 17600 / 1617   ttft 2006.9   invariant 4, second pass
    04:22:25.199   warm     19217 / 19200 /   17   ttft 2467.0   <- settled, but slow; see below
    04:22:25.924   warm     19217 / 19200 /   17   ttft  307.3   <- THE RE-SEAL READ
    04:22:30.699   turn/1   19690 /   NULL / ----  ttft  593.1   aborted; no usage block
    04:22:33.021   turn/2   19708 / 19200 /  508   ttft  498.0

and it holds for every later turn of the conversation as history grew, each one
caching on a fresh multiple of 1,600:

    04:23:05.554   turn/2   21264 / 20800 /  464   ttft  618.6
    04:23:38.375   turn/2   22770 / 22400 /  370   ttft  558.5
    04:24:46.914   turn/2   24343 / 24000 /  343   ttft  551.2
    04:25:13.267   turn/1   26239 / 25600 /  639
    04:25:44.608   turn/2   27710 / 27200 /  510

**Every one of his requests in this conversation cached on a 1,600 boundary —
17,600, 19,200, 20,800, 22,400, 24,000, 25,600, 27,200 — and every uncached
count is tail-sized: 327, 508, 464, 370, 343, 639, 510.** Part A.1's 486 is the
middle of that range. **The `17453 / 16000 / 1453` shape has not recurred once
since 04:15:33.461Z**, which was its last row and is before the restart:

    SELECT min(ts), max(ts), count(*) FROM ledger WHERE source='model_gateway'
     AND tags.consumer='warm' AND prompt_tokens=17453 AND cached_tokens=16000;
    -- 2026-09-21T18:53:04.322Z | 2026-09-23T04:15:33.461Z | 309

So **part (2), the re-seal, is exercised in production and it lands on the
grid.** That was the one thing A.3 still owed.

**Three honesty notes on this read, none of which changes the conclusion:**

1. **It is not a clean window.** This was Ryan's live conversation, with the
   appraiser, the inner voice, recall embeds and `mind.*` consumers all on the
   same engine. It is not a producer-hold measurement and nothing here is a
   latency baseline; it is a read of *which block the seal landed on*, which is
   an integer and is not affected by load.
2. **One settle row is slow**: `19217 / 19200 / 17` at **2,467.0 ms**,
   immediately followed by the same shape at 307.3 ms. Seventeen uncached tokens
   cannot take 2.5 s of prefill, so that row is the engine serving something
   else, which is the pre-existing collision the invariants file's "where to
   look first" item 3 describes. It is recorded, not dropped.
3. **The warms after the later turns did not get to settle.** 20817, 22417,
   24017, 25617, 27217 and 28817 each show their two 1,617-uncached passes and
   no 17-uncached row, because he spoke again before the warm finished caching
   the new block. That is invariant 4 with a conversation outrunning it, not a
   failure of the seal — the turn requests themselves cached on the boundary
   every time, which is the quantity that matters.

### Open items from A.3, none of them hidden

- **`Brain.start()` is exercised by no test**, so part (1)'s first real exercise
  was the publish itself. The source-reading test pins the ordering; it does not
  run it.
- **The 04:00 prelude rebuild moves the base too, and still re-seals nothing.**
  It is benign only because the service-day boundary empties every region at the
  same moment, so there is nothing sealed to be wrong. Part (3)'s check will not
  catch it, because there is no stale recorded size to compare. Out of scope
  here; left as an item rather than quietly fixed.
- **`invalidate_seal` puts a region back on the first-seal path**, so a
  `spend_down` region that is over its ceiling drops to the ceiling at a re-seal
  exactly as it does at a restart. Pre-existing behaviour, surfaced by this
  work.
- **`realign_and_rewarm` re-seals every session but still warms only the default
  one.** Pre-existing, unchanged by this fix.


### A note on the file:line references in this Part

**Every `file:line` above is the tree at `e0be9bbd`, which is what is running.**
The handoff and the task brief cite the same code at its **pre-fix** line
numbers, because `e0be9bbd` inserted 526 lines across five source files and
shifted everything below them (`assembly.py` +48, `app.py` +107,
`context/history.py` +26, `align.py` +22). Both sets are correct against their
own tree; a reader following the brief's numbers in the current checkout lands
in a docstring. The shift is recorded rather than the brief silently re-quoted,
and the checks are in this file's closing report.

---

## Part B.1 — the refit, and the path that was wrong

### The defect in the refit script

The refit is the code's own read-only command,
`bench/30/gx10-1/refit_clause_audio.py`. It opens the store `mode=ro` with
`PRAGMA query_only`, so it is safe, and **its arithmetic is correct**. Its
filters are `--since`, `--until`, `--session`, `--max-rows` and `--min-chars`,
and that is the whole list: **it has no filter on the trace's `reason`.** So it
fits every clause-0 row in the window, whether or not the synthesis it is
measuring ever finished.

Run that way over the window since the task 32 tag fix, it fitted **1,247**
clause-0 rows and returned **p5 = −2,727.7**, which converts the live 2.0 s
floor to **72** spoken characters against the live **37**. A refit that
*lengthens* the opening is the opposite of the arm the brief asked for.

### The cause, and it was one field away

**104 rows carrying exactly 640.0 ms of audio, across 5 to 68 characters.**
640 ms is not short speech: it is two chunks (30,720 bytes at 24 kHz, 16-bit) of
a synthesis that was **cancelled**. The text went to TTS in full and the audio
stopped when the clause was interrupted, so the row pairs a full character count
with a fraction of its audio — a point dragged hard below the line at every
character count.

Verified directly rather than taken from the earlier report (read 04:34Z):
**104 clause-0 rows sit at exactly 640.0 ms, their `bytes` field is 30,720 on
every one of them, and their `chars` run from 5 to 68.**

    SELECT json_extract(c.value,'$.chars'), json_extract(c.value,'$.bytes'),
           json_extract(ledger.json,'$.reason')
      FROM ledger, json_each(json_extract(ledger.json,'$.clauses')) c
     WHERE source='gateway' AND json_extract(ledger.json,'$.event')='tts_trace'
       AND ledger.ts >= '2026-09-11T19:59:58Z'
       AND json_extract(c.value,'$.index')=0 AND json_extract(c.value,'$.bytes')>0
       AND json_extract(c.value,'$.chars')>=1
       AND COALESCE(json_extract(c.value,'$.error'),'')='';
    -- filtered to bytes*1000/(2*sample_rate) == 640.0 : 104 rows, all bytes=30720

**And their `reason` breakdown is the argument in one line:**

    tts_cancel 51 ... barge 30 ... final 10 ... audio_end 7 ... closed 6

**Seven of the 104 are `audio_end`** — genuinely completed syntheses that happen
to be 640 ms long. So the by-value filter and the by-cause filter are not two
routes to the same set: **the value filter deletes 7 rows that belong in the fit
and keeps 97 rows' worth of siblings that do not** (every other `tts_cancel` and
`barge` row at some other duration). That is why the two answers diverge by 20
characters, and it is the concrete form of "a population is defined by cause".

The clause-0 population splits by `reason`, and the split was printed in the
same output the p5 came from:

    audio_end    853   mean audio 3.77 s at 44.6 chars    <- complete synthesis
    tts_cancel   135   mean 1.63 s at 48.7                <- cancelled, partial
    closed       121   mean 3.75 s at 54.8
    barge         74   mean 2.15 s at 43.1                <- barged, partial
    final         46   mean 2.50 s at 49.7
    barge_in      16   mean 3.35 s at 42.2
    error          1   mean 1.84 s at 25.0
    aborted        1   mean 1.92 s at 65.0

### THE PATH THAT WAS WRONG

This is recorded because planning ruled it in, and because the reasoning is the
finding:

**The first attempt excluded the 640.0 ms rows by VALUE, three different ways** —
by the exact value; by an implied rate below 20 ms per character; and by the
value with a character guard. The three answers came out within one character of
each other (the 2.0 s floor converting to 54, 53 and 54), **and the three
agreeing was reported as robustness.**

It was not robustness. They agreed **because they removed the same symptom while
leaving the rest of the contaminated population in place** — the 135 `tts_cancel`
rows, the 74 `barge` rows and the rest are still partial syntheses whether or not
they happen to sit at 640 ms. A `BRAIN_FIRST_CLAUSE_MIN_S` of **0.33 s** was
derived from that fit and would have been published.

**Three filters agreeing on the same contaminated population is not robustness.**
A population is defined by cause — by the field that says whether the thing being
measured actually happened — and that field was one column away in a row the
script had already printed.

One more thing worth recording about the contaminated fit, because it is a
self-check that was available and was not used: **it could not reach a
24-character floor from ANY seconds value.** Its p5 puts the conversion's minimum
at 34 characters even at `min_s = 0` (`24 chars -> unreachable` in the script's
own output). A conversion that cannot reach the target from any input is not
describing the voice; it is describing something else.

This is now CLAUDE.md's rule "a population is defined by cause, never cleaned by
value" (added at `2312bf1d`), and invariant 8 in
`docs/rules/turn-latency-invariants.md`.

### The fits, all four

`bench/70/gx10-1/refit_by_cause.py` reproduces every line of this and **prints
the population split before the fit**, so the identity field cannot be skipped
by a later reader. It is read-only: `mode=ro`, `PRAGMA query_only = ON`, and the
only statement it issues is the `SELECT` in its own `ROWS_SQL`.

    .venv/bin/python3 bench/70/gx10-1/refit_by_cause.py
    .venv/bin/python3 bench/70/gx10-1/refit_by_cause.py --reason audio_end,closed

Retained output: `bench/70/gx10-1/refit-by-cause-20260923T0335Z.txt`
(the default run, taken 03:35Z).

| population | n | a | b | p5 | sd | 2.0 s → |
|---|---|---|---|---|---|---|
| **`reason='audio_end'` only — the one that applies** | **853** | **973.41** | **62.813** | **−1,052.1** | **654.7** | **34** |
| `audio_end` + `closed` | 974 | 1039.00 | 59.595 | −1,029.8 | 745.2 | 34 |
| all reasons (contaminated) | 1,247 | 921.19 | 53.533 | −2,727.7 | 1213.2 | 72 |
| the 2026-09-11 fit, live today | 833 | 697.80 | 60.146 | −913.9 | 840.0 | 37 |

The live constants are in the tree at `brain/src/brain/turn/pacing.py:338`
(`DEFAULT_FIRST_CLAUSE_AUDIO_MS_FIXED = 697.80`), `:347`
(`..._PER_CHAR = 60.146`) and `:361` (`..._P5_RESIDUAL = -913.9`).

**The original fit's population is `audio_end`** — complete syntheses — which has
**853** clause-0 rows today against that fit's own recorded **833**. On that
definition, **the refit barely moves the conversion, 37 → 34, and the residual
scatter IMPROVES: sd 655 against 840.** That is exactly what you expect once
incomplete syntheses stop being counted as slow ones, and it is the reason to
believe the clean fit rather than merely to prefer it.

### The fitted population is live, and the constants drift with it

Recorded because it bears on which numbers get applied, and because the house
rule is that a query result is read in the same call as the sentence quoting it.

The store is still being written. Re-running the same script three times between
03:35Z and 04:23Z on 2026-09-23 read the `audio_end` population at **853, 854 and
855 rows**, and the fit moved with it:

    03:35Z   n=853   a=973.41   b=62.813   p5=-1052.1   sd=654.7   | 2.0 s -> 34  | 24 chars -> 1.37 s
    04:22Z   n=855   a=971.44   b=62.834   p5=-1049.6   sd=654.8   | 2.0 s -> 34  | 24 chars -> 1.37 s

    .venv/bin/python3 bench/70/gx10-1/refit_by_cause.py     (re-run 2026-09-23 04:22Z)

**The conversions are unchanged** — 2.0 s still gives 34, and 24 characters still
gives 1.37 s — so nothing in B.1 or B.2 turns on the drift. But **the constants
themselves are not identical from one run to the next**, so the three numbers
that get written into `pacing.py` must be the ones from a named run at a named
time, not "the refit". The run this file applies is the retained 03:35Z one:
**a = 973.41, b = 62.813, p5 = −1,052.1, n = 853.** The contaminated fit drifted
too, its 2.0 s conversion reading 72 at 03:35Z and 71 at 04:22Z, which is a
further reason not to stand anything on it.

---

## Part B.2 — the arm, defined by its character floor

Planning's ruling: **the target is the floor in characters, not a seconds
value.** A seconds value that lengthens the opening is not the arm, and under a
changed conversion the same seconds number means a different opening.

**Target: 24 spoken characters**, two thirds of today's 37.

Under the applied constants that is **`BRAIN_FIRST_CLAUSE_MIN_S = 1.37 s`**.
Under the live 2026-09-11 constants the same 24 characters would be 1.17 s, and
the brief's original 1.2 gave 24 under those — which is precisely why the arm is
stated in characters.

**The arithmetic, in full.** The conversion is `pacing.py:591`:

    n = ceil((min_s × 1000 − (a + p5)) / b)

with `floor_ms = fixed + p5_residual` at `:590` and `per_char` at `:585`. For
a = 973.41, b = 62.813, p5 = −1,052.1 and min_s = 1.37:

    ceil((1370 − (973.41 + (−1052.1))) / 62.813)
      = ceil((1370 − (−78.69)) / 62.813)
      = ceil(1448.69 / 62.813)
      = ceil(23.065…)
      = 24

and the same expression at min_s = 2.0 gives `ceil((2000 + 78.69) / 62.813) =
ceil(33.09) = 34`, which is the table's "2.0 s → 34".

### B.1 and B.2 go as ONE publish

**Applying the constants alone would put a 34-character floor live**, between two
publishes, with `BRAIN_FIRST_CLAUSE_MIN_S` still at 2.0 — a change to the thing
the arm is measuring, made silently, in the gap. The variable that matters is the
character count, so the constants and the seconds value move together or not at
all.

**That publish has NOT been taken at the time of writing.** It follows this
file. Nothing in Part B is live: `pacing.py` still carries 697.80 / 60.146 /
−913.9 and the live `BRAIN_FIRST_CLAUSE_MIN_S` is still 2.0, giving the live
37-character floor.

### The unit observation, recorded for the next reader

**The floor is a character count expressed as seconds through three fitted
constants, and those constants have now moved once.** So
`BRAIN_FIRST_CLAUSE_MIN_S=1.37` will read to the next person as "1.37 seconds of
audio", and **it is not**: it is "24 characters, under the constants fitted on
2026-09-23". If the constants are refitted again and the seconds line is left
alone, the floor moves without anyone editing it.

The fix is a character-count setting, or the seconds value derived once and
**logged in characters at startup** so the ledger carries the quantity that
binds. That is a later brief; it is not taken here, and it is not folded into
B's publish, because a settings-shape change in the same publish as a constants
change would make the read ambiguous.

---

## Also recorded

### `TAIL_BUDGET_TOKENS = 500` is a WORD count, not the engine's token count

`ContextAssembler` is constructed with **no `count_tokens` argument**
(`app.py:1433-1454` — the arguments are the prompts root, `block`, `live`,
`history`, `history_max_blocks`, `history_robot_label`, `history_layout`,
`history_fold_silence_s`, `history_fold_backstop_blocks` and
`on_history_reseed`, and that is all). So `fit_tail` and `tail_tokens` run on
`approx_tokens` (`blocks.py:143-146`, `int(round(len(text.split()) /
WORDS_PER_TOKEN))`) while `align()` and `seal_history()` are handed the Tier A
counter explicitly.

Measured: **469** for the decomposed turn against its 486 real tokens, and a
**maximum of 524** across 63 turns. The two are consistent — the word count
tracks the token count closely on this text — but **500 is not a bound the
engine has agreed to**, and a turn can and does exceed it in real tokens while
the budget reads under. This is now an instrument caveat in the invariants file.

**Those two numbers are not ledger-derived and this file cannot point at the
rows behind them.** `AssembledContext` does carry a `tail_tokens: int` field
(`assembly.py:359`, set from `fit_tail(...)` at `:746`), but
`grep -rn "\.tail_tokens" --include=*.py brain/` returns **nothing**: the field
is computed at assembly time and never read, never logged, never persisted.
Only a test reads the concept at all (`tests/rules/test_context.py:173`,
`ctx.tail_tokens <= TAIL_BUDGET_TOKENS`). So 469 and 524 came from an offline
measurement, they are recorded as such, and **a later reader cannot re-derive
them from the store**. The *structural* claim — that the budget is enforced with
`approx_tokens`, because no `count_tokens` reaches the assembler — is code, is
checked, and stands on its own.

### Next-slice item: compare the brain's belief against the engine's count

**`build()` reporting its own belief rather than the engine's count is the
reason A.3 ran for days** with a ledger full of the evidence. The item is a
startup and per-warm comparison of the brain's `prefix_tokens`
(`assembly.py:752-757`) against the engine's returned `prompt_tokens`, warning
on a mismatch — beside the block-pin check that is invariant 1's open item, since
both are the same shape of check and neither exists.

### Next-slice item: A.3b, the per-turn churn that is ours — NOT taken

The change A.3b would make:

- `## Now` and recall's per-line minute stamps (`recall.py:767 _short_ts`)
  coarsened, or moved to the tail's END so they stop displacing what follows;
- the room block's "seen N s ago" (`blocks.py:759`, `:319`, `ago()` at
  `:191-198`) bucketed, so its text is stable between turns and **`## Self`
  becomes reusable** — which `assembly.py:703-706` records as currently
  impossible for a block that is already byte-identical.

**Worth about 230 ms on a median turn by Part A's own numbers**, and it is
stated as that rather than as a prize: 230 ms is the whole tail, so A.3b's real
figure is some fraction of it. It was not taken, because A.3 was the larger
cost and the brief made A.3b conditional on A.3's read leaving budget.

---

## Not established

Written out rather than left to inference. None of the following is a number
this file stands on.

- **The split of the 430 between room, self and recall on turn 7233.** The 430
  is exact; the split into ~268 and ~162 is inferred from a population of
  recall-empty turns and a live render taken today, not measured on that turn.
  No ledger row carries a per-block token count.
- **The room+self population, at either of its two stated sizes.** The list as
  recorded in the handoff holds **27 values** and is described as **24 turns**;
  the two do not reconcile. Worse for both, the store says the population of
  Ryan's turns since 2026-09-21 whose recall event read `chars = 0` is
  **41**, not 24 or 27:

      SELECT count(*) FROM turns t JOIN ledger l
        ON json_extract(l.json,'$.run_id') = t.run_id
       WHERE json_extract(l.json,'$.event')='recall'
         AND json_extract(l.json,'$.chars')=0
         AND t.session_id='reachy' AND t.role='user' AND t.source='voice'
         AND (t.speaker IS NULL OR t.speaker='speaker_1') AND t.ts>='2026-09-21';
      -- 41   (read 2026-09-23 04:26Z)

  So the 24 is neither the 27 values listed nor the 41 turns the predicate
  selects, and the room+self sizes themselves are not in the store at all (see
  Part A.1). The range 255–289, the 34-token spread and the median 268 are
  quoted in this file **only** as the offline measurement they are. Nothing in
  Part A.2's conclusion — that `## Self` is the stable block and the room block
  is the churning one — depends on them: that rests on `blocks.py:759` and
  `assembly.py:703-706`, which are code.

- **The mean and the under-800 count of the first-request uncached
  distribution.** The handoff's 713.1 and 51 are not reproduced by any variant
  read at 04:30Z (see Part A.2's table). The median and the extremes are.
- **Why the 17453 shape begins 2026-09-21T18:53** when the ordering fault is
  visible in the brain's log from 2026-09-19 22:08. Two days are unexplained.
  The fix does not depend on the answer, and the answer is not guessed at.
- **The realign path's behaviour on a runtime family change.** Read from the
  code, never observed, because all three integrations that would register a
  family at runtime are unreachable on this box. **Part (2) of the fix is now
  exercised in production** — the re-seal read in A.3 — but by history growing,
  which is the ordinary path, not by a family appearing at runtime, which is
  still the unobserved one.
- **An invalid attempt to measure the history region's content directly was
  discarded, and no number from it is used anywhere in this file.** A read-only
  store shim dropped the day-scoping arguments and read all 5,748 `reachy`
  turns instead of the day's. It is recorded here because a discarded
  instrument that is not written down is one somebody re-derives.

---

## Where the raw data lives

    bench/70/gx10-1/refit_by_cause.py                          the by-cause refit, read-only, prints the population split BEFORE the fit
    bench/70/gx10-1/refit-by-cause-20260923T0335Z.txt          its default run -- THE APPLIED CONSTANTS (a 973.41, b 62.813, p5 -1052.1, n 853)
    bench/70/gx10-1/refit-by-cause-20260923T0422Z.txt          the same command 47 min later: n 855, the drift read
    bench/70/gx10-1/refit-by-cause-audio_end-closed-20260923T0422Z.txt   the --reason audio_end,closed variant
    bench/70/gx10-1/first_request_uncached.py                  Part A.2's distribution, read-only, both speaker predicates
    bench/70/gx10-1/first-request-uncached-20260923T0433Z.txt  its output at 04:33Z
    bench/30/gx10-1/refit_clause_audio.py                      the original refit; the missing `reason` filter is the defect B.1 records
    bench/69/gx10-1/suite/rows.json                            the bench control row (13th row, budget/reasoning)
    docs/rules/turn-latency-invariants.md                      invariants 3 and 8, written from this file by the planning session

Every script under `bench/70/gx10-1/` opens the store `mode=ro` with
`PRAGMA query_only = ON` and issues only SELECTs; none of them sends anything to
the engine. Nothing was added under `bench/` over 5 MB; the whole of
`bench/70/gx10-1` is 32 KB (`du -sh`, 04:34Z).

**The `audio_end + closed` row of B.1's table has no artefact at 03:35Z.** The
retained 03:35Z output is the default run only. The variant's numbers in that
table are the handoff's (n 974, a 1039.00, b 59.595, p5 −1,029.8, sd 745.2); the
same command re-run at 04:22Z on a population one row larger reads n 975,
a 1039.14, b 59.597, p5 −1,029.4, sd 744.8, and that run IS retained above. The
2.0 s conversion is 34 on both. Nothing applies those constants — they are the
sensitivity check beside the fit that does.

---

## Part C

*Pending.* Part C is the brief's one-paragraph reading of what each change
bought, what it cost, and whether the next lever is continuous generation or
nothing; it is not written here, and B's publish and A.3's re-seal read both
precede it.

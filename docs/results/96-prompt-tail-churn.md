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

# Task 49: what four requests waited on together

**Box:** gx10-1. **Raw:** `bench/49/gx10-1/`. **Opened** 2026-09-19 18:03Z.
**A read and a bench — nothing is changed by this task.**

## The observation that opened it, and it corrects results 46 Part R.2

Part R.2 accounted for Ryan's 4,903 ms first call at 16:22:02Z as *"`reachy-iv`
woke and built its prefix from zero"*, with the iv's warm at 4,919 ms beside it.

**The arithmetic does not support that attribution.** The iv warm carried
**817 uncached tokens**, and results 46's fit — `TTFT = 220 + 0.586 × uncached`,
r=0.957 — predicts **~700 ms**, not 4,919. **The iv's own prefill is ~14 % of
what it cost.**

**So the shared cost is not the iv's prefill.** All four requests in that window
waited on something together:

```
16:21:55.408  appraiser              ttft 5,006 ms   p 5,096 / c 4,800
16:22:01.820  warm (iv prefix)       ttft 4,919 ms   p 15,217 / c 14,400
16:22:02.380  turn  reachy burst 1   ttft 4,903 ms   p 17,992
16:22:03.981  appraiser              ttft 3,578 ms   p 5,011 / c 4,000
```

**And the `appraiser` is the common member of both this row and Part R's
02:06:22 row.** That is the thread this task pulls.

**My attribution in Part R.2 was too quick**: I found a cold prefix build in the
window, and it fitted, and I stopped. **A decomposition that fits is not one that
happened** — the rule this project already carries from task 46 Part Q, applied
to me for the third time today.

## The reads

1. **The appraiser's calls over two days** — `prompt_tokens`, `cached_tokens`,
   uncached where present, TTFT, and **its `prefix_id` against the turn's**, so
   its cold prefill is sized. Results 44 already has it at **2,997 ms p50 with
   misses**. The same for `mind.intent` and the iv session's first reseal.
2. **The engine's own settings, from the running argv and its start line** —
   chunked prefill on or off, `max_num_batched_tokens`, `max_num_seqs`, and what
   this vLLM version does with a large cold prefill beside a small priority-0
   request: **does the priority policy order admission only, or also the prefill
   chunk schedule?**
3. **A bench, engine-direct, no robot**: a priority-0 call at the live turn shape
   arriving while a priority-1 call with **N uncached tokens** is prefilling,
   **N ∈ {800, 4,000, 10,000}**, ten each — first-token p50 for the turn and the
   prefill's own time. **A cost curve against prefill size replaces the two
   rows.**

## The candidates, to be sized and not chosen

* The appraiser and the iv **sharing the stable prefix**, so their cold prefill
  shrinks.
* **Ambient submissions held while a voice turn is plausible** — Ryan present and
  his last turn inside a window — rather than only from the first token.
* **The engine's chunk size**, if (2) shows a knob.
* **The iv's first build deferred** out of the seconds after his arrival.

## Rules this task is held to

* Every number carries **n, population, span, and its query.**
* **Label INFERRED where inferred.** **A decomposition that fits is not one that
  happened.** **An impossible result is the instrument before it is a finding.**
* **An absence a query manufactures is not a finding** — check the field exists
  and is named correctly before reporting a null.

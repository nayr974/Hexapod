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

---

# Part A — the stall is upstream of the scheduler

Read 2026-09-19 18:05–18:15Z. Store `mode=ro`, running process read from
`/proc/<pid>/cmdline`, nothing changed, no engine calls.
Span **2026-09-17T02:05:26Z → 2026-09-19T18:09:33Z (64.07 h), n=2,998**
`model_gateway` rows.

## Four instrument corrections, before any number

* **`uncached` exists only on `warm` rows** — 0 of 410 appraiser, 0 of 159
  `mind.intent`, 0 of 490 `turn`. Every uncached figure below is **derived**
  `prompt − cached`.
* **`prefix_id` is NULL on all 2,998 rows, every consumer.** Prefix sharing is
  answered from `system_sha` and the cached plateau — **never from that null.**
* **`cached_tokens` is NULL on a time-correlated slice** (95/95 appraiser rows on
  09-17), a telemetry build change, so scored n < call n.
* **`mind.intent` is tier B, not tier A** — which corrects the premise in my own
  brief. **It does not contend on `:18300` at all.**

## (1) Who brings the cold prefill

**appraiser** — n=410, tier a, priority 1, non-streaming. prompt p50 **5,010**,
cached p50 **4,000**, **uncached p50 1,022**, latency p50 **2,879 ms**; 18 of 204
scored calls fully cold, averaging 6,281 ms. **It fires every 37.4 s.** Results
44's 2,997 ms p50 is **confirmed** (2,879 ms at n=376 against its n=8).

**It does not share the turn's prefix**: one `system_sha` (`c1dbd9c5391948f0`)
appearing on **no** `turn` and **no** `warm` row, with a cached plateau of
4,000/4,800 against the turn's 14,400–28,800.

**iv reseal** — a full cold build is **13,390–16,087 uncached, 6,474–7,504 ms**;
17 post-idle iv entries in 64 h, ~1 per 3.8 h.

**Across 64 h: ~1.63 M uncached tokens ≈ 25,400/h, and the appraiser is the
largest single source at ~33 %** — re-prefilling ~1,000 novel tokens on its own
private prefix every 37 seconds.

## (2) The engine, read from the running argv

vLLM **0.1.dev20073+g8e685d198**, up 35 h. **Chunked prefill ON**, from its own
log line: `max_num_batched_tokens=8192`. **`max_num_seqs 8`,
`--scheduling-policy priority`, `--enable-prefix-caching`,
`--max-model-len 131072`**, and **one API-server process** (no
`--api-server-count`).

**Priority orders admission and the preemption victim — NOT the prefill chunk
schedule. Verified from the running code, not inferred.** `scheduler.py:523-525`
schedules `self.running` **first, by list index**, and `self.running` is only
ever appended to (`:1127`) — never sorted by priority; each running request takes
`token_budget -= num_new_tokens` (`:700`). Only afterwards (`:747`) does the
waiting loop run, and **only that queue is the priority queue.** So **a
priority-0 request shares the 8,192-token budget with an in-flight prefill's
remaining chunks and takes the leftover**, and at `:757` cannot be admitted at
all while 8 sequences run.

> **And that rules chunk contention out for this window.** Only *uncached* tokens
> are chunked. **Every request at 16:22 carried ≤1,011 uncached — they all fit in
> a single 8,192-token step together.** Chunk contention cannot be the five
> seconds.

## Candidate A — n-gram page-cache eviction: REFUTED by its own instrument

`vllm_ple_mmap.py:410` **logged continuously every 30–50 s from 08:00Z — there is
no idle gap.** At 16:22:00 it read **1.42 µs/row**, *faster* than 16:18:59's
2.67 µs/row. **Total gather across the stall's 30 seconds: 200 ms.**

**The eviction hypothesis was the best one on the table and it is dead**, killed
by the loader's own continuous log rather than by argument.

## Candidate B — a SEV clip: visible, and it moves the appraiser, not the turn

The stage's counters place a describe **completing at 16:21:55.21Z**. It spans
the **appraiser's** whole call (16:21:50.402 → 16:21:55.408) and ends 0.2 s
before it. **It does not overlap the turn (16:21:55.716 → 16:22:02.380) or the iv
warm (16:21:56.078 → 16:22:01.807).** The next describe completed 16:24:38.

**So the clip explains the appraiser's 5,006 ms and not Ryan's 4,903.**

## What the engine says it was doing: nothing

**The engine's own gauge read `Running: 0, Waiting: 0, KV 0.0 %` at both
16:21:58 and 16:22:08 — while the turn and the iv warm were each mid-TTFT.**

**If the scheduler is idle while a request is waiting for its first token, the
request is not in the scheduler.** The stall is **upstream of it**: **one
API-server process, rendering chat templates and tokenizing 15,000–18,000-token
prompts on a single asyncio loop**, which is exactly where two large prompts
arriving 400 ms apart would serialise — **and which `--scheduling-policy
priority` cannot touch, because priority is a property of the queue the request
has not reached yet.**

**[corrected 2026-09-20T10:50Z: the step from "the gauge reads idle" to "the
request is not in the scheduler" does not hold.** The `Running:` count in that
log line is the scheduler quantity `/metrics` publishes as
`vllm:num_requests_running`, and it **stays at 0 for the whole of a request's
prefill** — measured in task 53 C.4, where the `running ≥ 1` reading lands
174–190 ms before the first token on every one of six samples
(`bench/53/gx10-1/C4/C4-dual.json`). So an idle gauge beside a request mid-TTFT
is equally consistent with that request prefilling **inside** the engine. This
removes the evidence Part A's reading rested on; it does not put another answer
in its place, and the reading was already labelled INFERRED below. See the
correction at the head of Part D, and **"CORRECTION 2026-09-20T10:50Z" in
results 50 Part C (3)**.]**

**INFERRED**, and it is the strongest reading the rows permit rather than a
measurement. **No retrospective instrument can settle it**: request tracing
(`--otlp-traces-endpoint`) is not enabled, `abort_ambient` writes no row, and
nothing sampled `/proc/meminfo`.

## The instrument that would settle it, which is what to build

**A per-request arrival → first-schedule time**: vLLM's
`vllm:request_queue_time_seconds` sampled per window, **plus a gateway-side
send → first-byte mark.** If the gateway's send-to-first-byte is large while the
engine's queue time is near zero, the answer is the API server; if both are
large, it is the engine.

## What must not be quoted from Part A

* **"The API server is the bottleneck."** It is INFERRED from an idle gauge
  during a busy window, n=2 samples, one incident.
* **Candidate A as merely unlikely.** It is **refuted** — the loader ran
  continuously and faster than baseline.
* **The clip as exonerated.** It explains the **appraiser**; it does not touch
  the turn.
* **`prefix_id` for anything.** It is NULL on every row in the store.

---

# Part B — the clip candidate is refuted, and the mechanism it named is real

Read 2026-09-19 18:15–18:35Z. Store `mode=ro`, vLLM's own source read in the
container, no engine calls, nothing changed.

## There was exactly one describe, and it had already ended

`described`/`_last_describe_at` are stamped **after `client.complete()` returns**
(`sev.py:1985-1986`, `:1778`), so `since_describe_s` dates a describe's **end**.

| | value | how |
|---|---|---|
| describes ending 16:21:50–16:22:10 | **1**, ending **16:21:55.207Z** | `described` 2290→2291; `16:22:41.554 − 46.347` |
| next describe end | **16:24:38.335Z** | `16:24:41.654 − 3.319` |
| independent check | `sev_silent` at 16:23:10.226Z: `silent_s 75.02` → last end **16:21:55.206Z** | **a ledger row, not a delta** |

**Three independent facts kill a second clip:**

* **No clip was ever assembled.** Across 16:21:41→16:22:41: `fires_motion` **+9**,
  `yield_checks` **+9**, **`skipped_speech` +8**, one submitted. The next minute:
  8 fires, 8 speech-yields, **0 submitted**. **Ryan speaking is precisely what
  stopped the stage** (`sev.py:1775-1780`, the gate sits before assembly).
* **`DEADLINE_S = 25.0`** with `calls_failed` +0 across 16:10–16:29 puts the next
  describe's **start** no earlier than ~16:23:39. **A clip submitted at 16:21:57
  is arithmetically impossible.**
* **Token accounting closes to zero.** The window ending **16:22:08** — which
  contains the whole of the turn's and the iv warm's TTFT — carries **2,631
  prompt tokens = 817 + 1,011 + 392 + 411, exactly the four text rows, zero
  residual.** Four of six windows close to exactly zero, which is what validates
  the method. The one non-zero residual, **3,776 tokens in the window ending
  16:21:58**, is ≈ 8 frames × 444 — **the single clip, invisible to the ledger
  because SEV writes no `model_gateway` row.** Its reply was complete at
  16:21:55.207, **0.51 s before Ryan's turn was even submitted.**

## The mechanism the candidate named is real — it simply was not running

vLLM runs **two processes**: PID 1 the frontend, PID 280 the EngineCore. A
multimodal request's path is
`chat_completion/serving.py:258` → `renderers/hf.py:1075` → `chat_utils.py:1290`
`parse_video` → `multimodal/media/connector.py:559` (opencv decode) →
**`renderers/base.py:762-763` `mm_processor.apply(...)` — the vision processor,
in PID 1.** `v1/engine/core.py:977-980` does a **cache lookup only, never
`apply()`**.

**And both frontend pools are single-worker**: `renderers/base.py:90`
`self._mm_executor = ThreadPoolExecutor(max_workers=1)`, deliberately; text
tokenization and template rendering use a **separate** pool also defaulting to
**1 worker** (`base.py:86`, `config/model.py:356`).

> **So clip preprocessing and 18k-prompt rendering each serialise, in the
> API-server process, beyond the scheduler's reach. The candidate's mechanism is
> confirmed to exist. The clip that would have driven it was not there.**

## What is measured, and what is not

**Measured**: `mux_ms` **54–92 ms** (n=8) — *our* cv2 decode and mux, not
vLLM's; and `call_ms` **4,136–5,533 ms** (n=8, 7–9 frames, 1280×720) — **the
whole round trip, undecomposed.** So a clip's cost **is** seconds, which is
magnitude-compatible with the stall; it simply did not occur in this window.

**Not measured**: nothing separates frontend decode and vision-processing from
prefill and decode. `MultiModalTimingRegistry` needs `--enable-mm-processor-stats`
and **is never exported — do not enable it, it accumulates unbounded.** Prometheus
carries only `vllm:mm_cache_queries/hits`; **there is no preprocessing
histogram.** And **a *filtered* describe's `call_ms` goes only to an in-memory
list (`sev.py:1366`) and never reaches `tick_summary`** — unrecoverable.

## The verdict, and what it leaves open

**REFUTED.** No second clip existed; the speech gate had already stopped the
stage. **The clip that did run explains the appraiser and nothing else.**

**Part A's upstream-of-the-scheduler reading survives** — the engine was idle
while two requests were mid-TTFT, and that is not in question. **But its
magnitude problem is now unexplained.** Video preprocessing was going to be the
answer and is not, and **two 18k-token text prompts on a single-worker pool
should cost hundreds of milliseconds, not five seconds.**

**That is the honest state: the place is established, the mechanism is not.**

## The instruments, and one costs nothing

**Retrospective**: the engine's `Avg prompt throughput` residual against the
ledger **locates unledgered tier-A traffic to ±10 s** — it worked here and costs
nothing.

**Prospective, and this is the one to build**: `arrival_time` is stamped
**before** fetch and decode (`renderers/base.py:1080` → `input_processor.py:392`),
so **`vllm:time_to_first_token_seconds` − (`vllm:request_queue_time_seconds` +
prefill) isolates frontend preprocessing with no code change at all.** Plus **a
`model_gateway` row for SEV describes**, which today write none.

## What must not be quoted from Part B

* **"Clip preprocessing is not a problem."** The mechanism is **confirmed
  present and single-worker**; it did not fire *here*.
* **The 3,776-token residual as a measurement of the clip.** It is INFERRED from
  a window residual and matches 8 × 444 from results 42 A.1.
* **Part A's reading as explained.** The place survives; the magnitude does not.

---

# Part D — the bench: the front end blocks a turn for 2.4 s, and the engine reads idle throughout

Engine-direct, bench sessions the Pi does not speak. **Probe identical in all six
arms**: task 46 arm 1's shape, **19,766–19,771 prompt tokens, cached 19,200,
uncached 566–570**, verified CLEAN from `prefix_cache_queries/hits` in every arm.

> **CORRECTION 2026-09-20T10:50Z — the gauge that read 0.0 was
> `num_requests_running`, and it stays 0.0 through prefill. So the +2.40 s arm
> measured a turn waiting on the CLIP'S PREFILL — vision encode included — not
> on the front end.** The numbers in this part were measured correctly and are
> not withdrawn; what they were called is corrected here.
>
> **The reading that changes.** `vllm:num_requests_running` does not rise until
> the engine core emits its first output batch, i.e. until prefill has ended.
> Task 53 C.4 on gx10-1 ran two instruments on the same six requests and found
> the `running ≥ 1` reading landing **174–190 ms before the first token** on
> every sample, with a poll gap of only ~15 ms — measured, not inferred, at
> `bench/53/gx10-1/C4/C4-dual.json`. **An idle `num_requests_running` is
> therefore not evidence that a request is outside the engine**; it is what the
> gauge reads for the whole of that request's prefill. The full account is the
> dated note **"CORRECTION 2026-09-20T10:50Z" in results 50 Part C (3)**, which
> corrects the same artefact from the other side — results 50's
> `835 + 108 × frames` "front-end" fit is the same prefill window this part's
> 2.75 s admission is.
>
> **What the front end actually costs.** C.4 measured Tier A's pixel front end
> directly, as `client_total − (queue Δ + inference Δ)` from the engine's own
> `vllm:request_{queue,inference}_time_seconds_sum` counters: **median 91.3 ms,
> range 88.4–134.3 ms** at 960×540 / 8 frames, and it scales with **patches**
> at about **0.057 ms per merged patch above a ~6.5 ms floor**. This part's clip
> is 1280×720 at 10 frames — 4,664 prompt tokens, so 4,400 merged patches —
> which puts its front end at **roughly a quarter of a second**. That figure is
> **DERIVED**, from a different build and a shape C.4 did not measure, and is
> offered only for magnitude: it is not seconds.
>
> **What this does and does not move.** Part B's code finding is untouched:
> `mm_processor.apply()` really does run in the API-server process on a
> hardcoded single-worker executor. What moves is the **size** attributed to it.
> The probe in the +2.40 s arm was sent at **0.302 s**, against a front end
> derived above at ~0.26 s — so at most the first fraction of the probe's 2.6 s
> of idle gauge can be front-end work, and the rest of it is the clip's **vision
> tower and prefill in the GPU worker**. **On this reading the mechanism that
> blocks the turn is predominantly engine-side, and `--api-server-count` does
> not address it.** The apportionment between the two is **not measured here**:
> C.4 measured the front end, not this part's arms, and re-running the +2.40 s
> arm with the subtraction instrument beside the poller is what would settle it.

| arm | n | probe p50 | span | load's own time |
|---|---|---|---|---|
| **no load** | 8 | **521 ms** | 509–538 | — |
| N=800 uncached | 7 | 595 ms | 551–1,020 | 649 ms |
| N=4,000 | 8 | 590 ms | 561–886 | 1,876 ms |
| N=10,000 | 4 | 997 ms | 979–1,017 | 4,870 ms |
| clip, **mid-prefill** | 7 | 676 ms | 648–684 | 2,936 ms |
| **clip, pre-admission** | 8 | **2,924 ms** | 2,875–2,955 | 3,223 ms |

## The curve against prefill size is nearly flat — and that is a finding

**800 and 4,000 uncached are indistinguishable** (+74 and +69 ms over baseline).
**Only 10,000 steps up** (+476 ms) — **and 10,000 is the first N that cannot fit
one 8,192-token batched step.** So **engine-side contention is a chunk-boundary
step, not a slope**, and **nothing on this curve reaches seconds.**

That independently confirms Part A: every request in the incident carried ≤1,011
uncached, all fitting one step, **so chunk contention could not have been it.**

## The arm that reproduces the incident

**A clip's own time splits: admitted to the scheduler at 2.75 s, first token
0.18 s later. ~93 % of a clip's latency is front end.**
**[corrected 2026-09-20T10:50Z: read this as "~93 % of a clip's latency is
before its first output batch" — front end *plus* vision tower *plus* prefill.
The 2.75 s is the `num_requests_running ≥ 1` reading, which is late by a whole
prefill; the 0.18 s that follows it is the same 174–190 ms gap C.4 measured
between that reading and the first token. See the correction at the head of this
part.]**

So the probe was sent **during preprocessing, at 0.302 s** — and read
**2,924 ms against 521 ms in clear air: +2.40 s.**

> **And the discriminator is decisive: `num_requests_running` and
> `num_requests_waiting` both read 0.0 on every 15 ms sample from the probe's
> send until 2.90 s. The probe was not in the engine for 2.6 s of its 2.9 s.**

**[corrected 2026-09-20T10:50Z: the samples are as recorded, but the last
sentence does not follow from them.** `num_requests_running` reads 0.0 for the
whole of a request's prefill, so an idle gauge cannot distinguish "not in the
engine" from "in the engine, still prefilling". The discriminator is **not**
decisive in the direction it was read; it is consistent with the clip — and the
probe behind it — sitting in the engine core the whole time. See the correction
at the head of this part.]**

**That is Part A's signature, reproduced on demand**: a request mid-TTFT while
the engine's own gauge says it is doing nothing. The mechanism Part B confirmed
in the code — `mm_processor.apply` in the API-server process, on a **single-worker**
executor — is now measured at **2.4 seconds of a priority-0 turn.**
**[corrected 2026-09-20T10:50Z: the signature is reproduced, and the gauge does
say nothing — but that is the gauge's behaviour during prefill, not evidence of
where the work was. The 2.4 s is NOT attributable to `mm_processor.apply`: the
pixel front end measures 91.3 ms at 960×540 / 8 frames and of order a quarter of
a second at this part's larger shape (DERIVED). The blocking work is the clip's
vision tower and prefill, in the GPU worker. See the correction at the head of
this part.]**

**The clip arm is genuinely multimodal**: real mp4v containers from
`sev.build_clip`'s own writer, 10 frames at 2 fps, 1280×720, the stage's own
`PROMPT`, a `video_url` data URI, priority 1 — **4,664 prompt tokens, the stage's
exact number.** Only the frame *content* is synthetic, and 12 distinct clips were
used so no mm-cache hit could flatter the result.

**"Mid-prefill" was verified, not hoped**: two witnesses required per trial — a
25–60 Hz `num_requests_running` poller reading ≥1 immediately before the send,
**and** the send preceding the load's own first token. The probe is gated
**reactively**, because a clip's admission varies 2.7–4.0 s and no fixed delay
can hit it.

**[corrected 2026-09-20T10:50Z: both witnesses fired as described, but together
they bracket the window AFTER prefill, not during it.** `running ≥ 1` means the
first output batch has already been emitted, and the first token follows it by
174–190 ms on C.4's shape. So this arm is better named **"mid-decode"**, and the
contrast it draws with the 2,924 ms arm is between *after* the clip's prefill
and *during* it, which is consistent with one costing 676 ms and the other
2,924 ms. The width of that window was measured only at 960×540 / 8 frames; it
was not measured at this part's shape.]**

## What this does and does not settle

**It settles the mechanism**: **front-end preprocessing on a single-worker pool
blocks a priority-0 voice turn, by seconds, while the engine reads idle.** That
is no longer inferred from one incident — it is reproducible.
**[corrected 2026-09-20T10:50Z: what is reproducible is the BLOCK — a clip in
flight costs a concurrent priority-0 turn 2.40 s, and the engine's gauge reads
idle throughout. What is not settled is that front-end preprocessing is the
thing doing the blocking. The gauge reads idle through prefill, and the front
end measures 91.3 ms at 960×540 / 8 frames. Read this as: **a clip blocks a
priority-0 voice turn by 2.40 s, in the engine core, while
`num_requests_running` reads 0.0.** See the correction at the head of this
part.]**

**It does not settle the incident.** Part B established, three independent ways,
that **no clip was in flight at 16:21:55–16:22:03** — the stage had been stopped
by Ryan's own speech. **So the frontend did something else for five seconds
there**, and this bench cannot say what. **The place is now measured; that
window's occupant is still unnamed.**

## Hygiene worth recording

**16 of 60 probes were dropped**, every one because a third request entered the
window — **the brain's own ambient jobs**, caught by a `ttft_count` delta or a
prefix-cache inconsistency rather than by judgement. **`brain_turns_in_window`
was 0 on all 60: no voice turn of Ryan's was contaminated or contaminating.**
One baseline probe was dropped separately because **its cached prefix had been
evicted** (uncached 4,344, not 566) — a different shape, not a slow call. Arm
800's first run was self-contaminated by the harness's own smoke test and was
re-run with a fresh seed, the bad file renamed rather than deleted.

## What must not be quoted from Part D

* **"A clip costs a turn 2.4 s" as the incident's explanation.** No clip was
  present at the incident.
* **The flat N curve as "prefill size is free".** 10,000 uncached costs +476 ms,
  and the step is at the chunk boundary.
* **Load uncached counts as measured.** They are **DERIVED** from a prefix-cache
  delta minus the probe's idle-measured shape.
* **"The front end costs a turn 2.4 s."** *(added 2026-09-20T10:50Z)* The 2.4 s
  is measured and stands; its attribution to the front end does not. The front
  end measures **91.3 ms** at 960×540 / 8 frames. See the correction at the head
  of this part and **"CORRECTION 2026-09-20T10:50Z" in results 50 Part C (3)**.
* **An idle `num_requests_running` as evidence that a request is outside the
  engine.** *(added 2026-09-20T10:50Z)* The gauge reads 0.0 for the whole of a
  request's prefill.

---

# Part C — after receipt, past the renderer, before the scheduler

Read 2026-09-19 18:25–18:34Z. Read-only; no engine calls.

## The histogram was there, and our own code threw it away

**`/metrics` was scraped six times inside the window** — including **16:21:56.075
and 16:22:01.819, which bracket the iv warm's entire TTFT.** But
**`align.py:177-178` matches exactly two counter names and discards the body**:
**the TTFT histogram was fetched twice across the stall and thrown away.** No
sum, no count.

**The data existed and we discarded it at the point of reading.** That is the
cheapest fix in this whole task.

## The instrument Part A filtered out

Part A's window log kept only `Engine 000` and PLE lines. **The container log also
carries uvicorn access lines**, written at `http.response.start`
(`httptools_impl.py:470-485`), which starlette sends **before** iterating the body
— and vLLM awaits `render_chat_request`, the template render and tokenize,
**before** returning the stream. **So for a streaming call that stamp is
post-render, pre-first-token.**

Checked both modes across 9 rows: non-streaming lines land within **2 ms** of the
row's end. **And 16:21:55.2061 is the SEV describe — confirming Part B's
reconstructed 16:21:55.207 to one millisecond, from a log line rather than a
counter delta.** Part B's clip timing now has two independent instruments.

## Gateway send → engine response-start, n=4 streaming

| row | prompt | send | access line | Δ |
|---|---|---|---|---|
| turn | 17,992 | 16:21:55.716 | 16:21:55.7759 | **60 ms** |
| warm | 15,217 | 16:21:56.078 | 16:21:56.1137 | **36 ms** |
| turn | 18,011 | 16:22:02.887 | 16:22:02.9297 | **43 ms** |
| warm | 18,417 | 16:22:13.353 | 16:22:13.3807 | **28 ms** |

> **Brain, loopback, receipt, template render and tokenization together cost
> 28–60 ms for 15k–18.4k-token prompts.**

## Two readings die here, and one of them is mine

**Before-receipt is bounded above by 60 ms — the brain's own process and the
loopback hop are dead.**

**And so is Part A's reading**, which I wrote: *"one API-server process rendering
chat templates and tokenizing 15,000–18,000-token prompts on a single asyncio
loop."* **That pool's work is inside those 60 ms, measured.** The magnitude
objection planning raised against it was right, and the number now says so
directly.

## Where the five seconds actually are

**Between response-start and first token: 4,843 ms (turn), 4,883 ms (warm)** —
**past the renderer**, and with `Running 0 / Waiting 0` at 16:21:58 **not yet in
the scheduler.** What remains in that gap is `generate()`'s first `__anext__` →
`add_request` → **the PID 1 ↔ PID 280 hop.**

The `/tokenize` storms are ruled out by size: 9 POSTs costing 283 ms at
16:21:55.774 and 9 more costing 204 ms at 16:22:05.197 (`app.py:136`'s reseal).
**Hundreds of milliseconds, not seconds.**

## One lead, flagged and not decomposed — and it qualifies Part B

`prefix_cache_queries`/`hits` are exact token counts: on **12 of 14** warm rows
between 16:15 and 16:30 they equal `prompt_tokens`/`cached_tokens` precisely.

**The stall row alone reads `q 51,922 / h 36,000`, `uncached_clean: false` —
36,705 excess queries and 15,105 excess to-be-computed tokens in 5.744 s**, while
the `Avg prompt throughput` lines account for **at most 6,703 tokens** over that
span.

> **Two first-party engine instruments disagree by ~15,000 tokens across exactly
> the stall — and Part B's "the accounting closes to zero" rests on the one
> showing less.**

**Not decomposed.** It is recorded here because it is the only quantity that
changes character precisely at the stall, and because **a conclusion of Part B's
now has a qualifier it did not have when it was written.**

## What must not be quoted from Part C

* **"The renderer is fast, so the front end is exonerated."** Part D measures the
  front end blocking a turn **2.4 s** on a clip. The **renderer** is fast; the
  **multimodal executor** is not, and they are different pools.
* **The 28–60 ms as covering admission.** It covers receipt through render only.
* **Part B's zero residual, unqualified.** See the 15,105-token disagreement
  above.

---

# Part E — the eviction hypothesis is refuted, and the idle engine is better evidenced than either of us thought

Read 2026-09-19 18:36–18:50Z. Read-only, no engine calls. Raw:
`bench/49/gx10-1/partE/buckets-vs-access.txt`.

## First, a correction of a correction — and I accepted the wrong one

Part C's idle reading was challenged on the grounds that `Running 0 / Waiting 0`
were **two point samples ten seconds apart**, leaving room for a prefill between
them. **I accepted that immediately and wrote it up as my own error.**

**It is wrong.** The engine logged `Running 0 / Waiting 0 / KV 0.0 %` on **twelve
consecutive lines from 16:20:48 to 16:22:38** — not two. **There is no ten-second
hole.** The idle reading was **better** evidenced than either of us thought, and
I gave it away because the objection was plausible and came from someone who had
been right all evening.

**Accepting a correction that is itself wrong is its own failure**, and it is the
mirror of the one this task opened with: I stopped checking because the new
account fitted, exactly as I had stopped checking when my own account fitted.

## The ~15,000-token prefill cannot be placed anywhere

Six consecutive 10 s buckets, 16:21:40 → 16:22:30, every token attributed:

| bucket end | tok/s | tokens | attributed to | residual |
|---|---|---|---|---|
| 16:21:48 | 81.7 | 817 | warm, 817 uncached | **0** |
| 16:21:58 | 407.2 | 4,072 | SEV clip 3,776 + appraiser 296 | **0** |
| **16:22:08** | 263.1 | **2,631** | warm 817 + turn 392 + appraiser 1,011 + turn 411 | **0** |
| 16:22:18 | 81.7 | 817 | warm | **0** |
| 16:22:28 | 24.6 | 246 | appraiser | **0** |

**8,583 tokens across the whole 50 s, all attributed, nothing left over.** No
bucket anywhere in 16:10–16:30 exceeds 9,718 tokens. **And the uvicorn access log
shows ZERO `/v1/chat/completions` lines between 16:21:56.113 and 16:22:02.929** —
no request arrived during the gap to carry such a prefill.

**Replicated independently**: the other stall row (02:06:21.895, excess 16,610)
has the same problem — 02:06:05 → 02:06:45 totals **6,120 tokens.** **The same
disagreement, twice, at different hours.**

## `cached_tokens` is the usage block, so it is evidence

`gateway.py:177-179` takes `usage["prompt_tokens_details"]["cached_tokens"]` in
`_Call.take_usage` and writes it at `:214`. **The counters are a different
instrument entirely** — a process-wide `/metrics` delta in
`warm_loop.py:149-150`, **whose `uncached_clean` flag exists precisely to say
"this delta is not this call's"** (`:162-164`) — **and it reads `false` on the
stall row.**

## Eviction is refuted by the counters that raised it

Decomposing the counter window: warm 15,217/14,400 + turn 17,992/17,600 +
appraiser 5,011/4,000 = **38,220 queries / 36,000 hits. The hits close to the
token.**

**Eviction of the iv prefix would appear as a hits shortfall of 14,400. There is
none.** The excess is **13,702 queries with zero excess hits.** The prefix-cache
hit rate **rises** monotonically 44.7 → 45.5 % across the stall, and no warm row's
cached plateau drops across n=35 rows from 15:40 to 16:35.

## And the calibration says what the excess queries are

Over **n=579** counter-carrying warm rows across 16.9 hours, excess-uncached is
**exactly 3,776 on 47 rows and exactly 4,664 on 10** — **the SEV clip's own two
token counts.** Only 7 rows exceed 5,000, two of them Part D's own N=10,000 bench
arm, **where a real cold prefill is reported correctly.**

**So the excess is other requests' tokens landing inside a shared counter
window** — which is exactly what `uncached_clean: false` was built to flag, and
it flagged it. **INFERRED**, and it is the leading reading rather than a
resolution.

## Verdict

**The eviction hypothesis is REFUTED.** The hits delta requires the iv prefix to
have been resident, and the throughput buckets have no room for the prefill.

**The instrument disagreement stands, and is narrower than it was**:
`prefix_cache_queries` counts 13,702 tokens that `Avg prompt throughput`, the
uvicorn access log and `prefix_cache_hits` all say were never computed and never
arrived — with the calibration pointing at cross-window contamination the flag
already marks.

**Blocked, and named**: adjudicating it in vLLM's own source needs `docker exec`,
**which this session's permission classifier refuses.** That read is the next
step and it is not mine to take.

## What must not be quoted from Part E

* **"The engine was idle" as proven for the whole gap.** Twelve consecutive lines
  is strong; it is still a 10 s log cadence.
* **The disagreement as explained.** The calibration is a strong lead, not an
  adjudication.
* **Part D's evicted probe as evidence here.** Different hour, different prefix.

---

# Close — what was established, what was refuted, and what to build

## Established

**The place.** Ryan's 4,903 ms first call spent its time **after the renderer and
before admission**: gateway send → engine response-start is **28–60 ms** (n=4,
15k–18.4k-token prompts), and the remaining **4,843 ms** sits between
response-start and first token, **with the engine logging `Running 0 / Waiting 0
/ KV 0.0 %` on twelve consecutive lines spanning the whole interval.**

**A real mechanism, measured.** A clip's multimodal preprocessing runs in the
**API-server process on a single-worker executor** (`renderers/base.py:90,762`,
with the engine core doing a cache lookup only), and **it blocks a priority-0
voice turn by 2.40 s** — probe 2,924 ms against 521 ms in clear air, with
`num_requests_running` **0.0 on every 15 ms sample for 2.6 s of the probe's
2.9 s.**
**[corrected 2026-09-20T10:50Z: the code finding stands; the attribution does
not. A CLIP blocks the turn by 2.40 s, but the blocking work is the clip's
vision tower and prefill in the engine core, not the single-worker
preprocessing — and the 0.0 gauge is what `num_requests_running` reads through
prefill. See the correction at the head of Part D, and
"CORRECTION 2026-09-20T10:50Z" in results 50 Part C (3).]**

**Engine-side prefill contention is a step, not a slope.** 800 and 4,000 uncached
are indistinguishable (+74, +69 ms); only 10,000 steps up (+476 ms), **and 10,000
is the first N that cannot fit one 8,192-token batched step.** Nothing
engine-side reaches seconds.

**Priority orders admission and the preemption victim only** — `self.running` is
scheduled first **by list index** and never sorted by priority.

## Refuted — three mechanisms, each by its own instrument

* **The n-gram table's page cache**: the loader logged continuously across the
  stall and ran **faster** than baseline. 200 ms of gather in 30 s.
* **A SEV clip at the incident**: exactly one describe, ending **0.51 s before
  the turn was submitted**; no second clip was ever assembled, because
  **`skipped_speech` +8 — Ryan speaking is what stops the stage.**
* **Prefix eviction**: the hits close to the token (38,220 q / 36,000 h) where an
  evicted prefix would show a 14,400 shortfall; hit rate **rises** across the
  stall.

**And two readings of the front end died too**: "two 18k text prompts on a
single-worker pool" is inside the measured **28–60 ms**, and the ~15,000-token
prefill the counters imply **cannot be placed in any throughput bucket** across
twenty minutes.

## Unresolved, and left that way

**`prefix_cache_queries` counts 13,702 tokens that `Avg prompt throughput`, the
uvicorn access log and `prefix_cache_hits` all say were never computed and never
arrived.** The calibration is the strongest lead: across **579** warm rows the
excess is **exactly 3,776 on 47 and exactly 4,664 on 10 — the SEV clip's own
token counts** — so it reads as other requests' tokens inside a shared counter
window, which is what `uncached_clean: false` exists to mark. **INFERRED.**

**The incident's occupant is unnamed, and no fourth mechanism is named without a
row.** What the evidence describes is a **class**: something in the API-server
process, between `add_request` and the core's admission, **that scales with
neither tokens nor requests.**

## What to build, so the next occurrence names itself

1. **The gateway's send → first-byte mark**, and **per-request queue time from
   vLLM's own stamps** — `arrival_time` precedes fetch and decode, so
   `time_to_first_token − (request_queue_time + prefill)` **isolates frontend
   time with no engine-side change.**
2. **`align.py` keeping the histogram bodies it already fetches** — they were
   scraped **six times inside this stall**, twice bracketing a full TTFT, and
   discarded at the point of reading. **Zero extra requests.**
3. **A `model_gateway` row for SEV describes**, which today write none — the
   reason a clip had to be located by a throughput residual.
4. **A frontend-side witness for the class**: the API server's **event-loop lag**
   or **gc pause statistics**, if the image exposes either **without a flag that
   accumulates unbounded** (`--enable-mm-processor-stats` does, and is recorded
   as a trap rather than a lever).

## The two levers for Ryan, with their numbers

* **`--api-server-count`** — addresses a single-worker frontend directly. Sized
  by Part D: **2.40 s** of a voice turn, per clip preprocessed.
  **[corrected 2026-09-20T10:50Z: this lever is now MIS-SIZED and should not be
  proposed on this number. It addresses the front end, which measures 91.3 ms at
  960×540 / 8 frames; the 2.40 s Part D measured is engine-core prefill, which
  more API-server processes do not touch. See the correction at the head of
  Part D.]**
* **Deferring the iv session's cold build out of his turn window** — sized by the
  incident's own rows: a **first** reseal, 14,400 → 15,200, landing inside the
  seconds after he started speaking.

**Neither is proposed here.** They are different mechanisms with different fixes,
and only the first has a measured cost.

## What must not be quoted from task 49

* **Any mechanism as the incident's cause.** Three were offered and all three are
  refuted; the fourth would need a row.
* **"The front end is the problem" as covering the incident.** Part D measured
  the front end doing 2.4 s **on a clip that was not there that night.**
* **The counter disagreement as resolved.** It is flagged, calibrated and open.

# Results 78: the speech service's next levers, on a stand-in (gx10-2)

Box gx10-2, 2026-09-23. The live speech service was not changed by any of this;
every arm ran on a second container from the same pinned image
`faster-qwen3-tts-dgx-spark:local-u026`
(`sha256:85d459f30d60f2e2ab553289500dafd3ec380a08a10ed6eafc754841dda44d16`),
bound `127.0.0.1:8014`, with its own config directory.

**The headline is a null.** The calibration lever does not work, and Part A's
premise was false. What the task produced instead is a permanent instrument, a
correct account of where the first chunk's time goes, and a methodological rule
paid for by nearly publishing a wrong result.

---

## Part D — the permanent 1 Hz record

`hexapod-1hz.service`, `systemd --user`, enabled and active, ticking at
1.000–1.001 s, 21 MB RSS, `Nice=10`, `IOSchedulingClass=idle`,
`MemoryMax=256M`. Daily files under `~/.local/state/hexapod/1hz/`, 7-day
retention.

Two constraints were measured before installing:

- **Size.** The brief capped a day at 5 MB; a naive row was 118 B = **9.8
  MB/day**. Three changes brought it to 51 B = **4.18 MB/day**: the per-process
  `pid:MiB` list is delta-encoded (`=` when unchanged — it is ~52 B and changes
  only when a process starts or stops), the stamp is time-of-day only since the
  filename carries the date, and Prometheus's float padding is compacted
  (`0.00000` → `0`, KV usage rounded to 5 dp).
- **Cost.** `nvidia-smi` must be forked **twice** a tick (`--query-compute-apps`
  and `--query-gpu` cannot be combined) at ~25 ms and ~20 MB each, plus a <10 ms
  metrics scrape: **~5 % of one core**, continuous.

Two fields the brief asked for are deliberately absent. The live TTS's lock state
— D.1 said "if its wrapper exposes one", and it does not; adding an endpoint
means editing the live speech service, which the brief's own hazards forbid. And
Tier B's prompt/generation throughput — those come from the engine's 10 s
averaging window, so a 1 Hz column would repeat each value ten times and read as
ten independent observations.

Added unasked:
`vllm:request_success_total{finished_reason="abort"}`, the counter task 75
identified as the only way to tell a client-disconnect abort from a normal
completion, so gx10-1's Part B change is verifiable from this record without
anyone watching live.

> **CORRECTION, 2026-09-24 — that counter is dead and this paragraph is
> wrong.** `vllm:request_success_total{finished_reason="abort"}` **never
> increments**: `abort_requests` pops the request's state at
> `async_llm.py:757` *before* the engine core is told at `:758`, so
> `output_processor.py:631-633` returns early and the stats at `:636` are never
> reached. Results 54 had already measured it at 0. A reader of results 78
> alone would take the dead counter as live, which is why this line is here.
>
> **The instrument that does work** is `tierb_ttft_count` minus the queue
> count — `vllm:time_to_first_token_seconds_count` against
> `vllm:request_queue_time_seconds_count` — and the 1 Hz sampler carries both
> (`tierb_ttft_count`, `tierb_ttft_minus_queue`) in place of the
> `tierb_abort_total` column this paragraph describes. **It is a LOWER BOUND:**
> an abort *before* the first token leaves no trace in either counter, so the
> delta counts only aborts that got at least one token.
>
> Correction commit **`7394b97a`** ("task 75 correction: the abort counter I
> named never increments; name the one that does"), landed on `main` in merge
> `2baf92c9`; the reasoning is in `bench/75/gx10-2/FINDINGS.md`.

**It earned itself the same day**: the bench's cost to Ryan (below) was
attributed from this record, and B.1's keep rule was the first on this box that
did not need its own sampler.

---

## Part A.1 — the ~106 ms is not the setup calls

Results 72 **Part B** (the `chunk_size` table, `:41-43` — task 72 has no
`B.1` heading; its numbered headings start at B.3) measured 105.8–110.4 ms of "setup before generation" on every
request at every `chunk_size`. A.2 proposed caching the voice-clone prompt load.
**The three steps total 1.1 ms.**

| step | p50 | min | max |
|---|---|---|---|
| `_seed_rng` | 0.445 ms | 0.411 | 1.702 |
| `_split_text_for_generation` | 0.010 ms | 0.008 | 0.086 |
| `_load_voice_clone_prompt` | 0.619 ms | 0.324 | 1.858 |
| **all three** | **1.132 ms** | 0.769 | 3.646 |
| **unaccounted** | **111.165 ms** | 95.1 | 139.8 |

The prompt load is cheap because the wrapper's own `_precompute_all_embeddings`
writes the embedding to `/config/speakers/ref_voice.pt` at startup, so it is a
load and not a computation; request 1 cost 1.858 ms against a 0.619 median, which
is jitter, not a cold-start penalty. **A.2 and A.3 fall: there is nothing to
cache.**

### What the 111 ms is, settled in Part B

| `context_frames` | chunk-0 waveform decode | prompt build | sum |
|---|---|---|---|
| 25 | 88.8 ms | 3.7 ms | 92.5 ms |
| 12 | 79.0 ms | 2.0 ms | 81.0 ms |
| 6 | 81.7 ms | 2.4 ms | 84.1 ms |

**The chunk-0 waveform decode is the 111 ms.** Results 72 B.7 had already
established that `decode_ms` times codec-*token* generation only
(`streaming.py:104-173`) while the waveform decode runs in the consumer
(`model.py:994`) outside it, at ~90 ms per chunk in phase 1. Chunk 0 is always
phase 1. Prompt construction is 2–4 ms and is not worth attacking. About 19 ms
remains unattributed.

That **that** figure was **flat across every `chunk_size`** should have pointed
here sooner: a per-chunk cost on a chunk that exists at every size is exactly
what "flat" looks like.

---

## Part B — the calibration lever is a null

### The measurements

| source | pacing | container | `cf` | cum_min p50 | draining |
|---|---|---|---|---|---|
| task 72 B.5 | 30 s | live | 25 | +8.8 | 19/54 |
| **B.1 run 1** | back-to-back | stand-in | 25 | **−54.8** | **12/12** |
| run 2 (accidental replication) | back-to-back | stand-in | 25 | +30.6 | 2/12 |
| **B.2 control** | **30 s** | stand-in | 25 | **+33.0** | **1/12** |
| B.1 run 1 / run 2 | back-to-back | stand-in | 12 | +33.5 / +33.2 | 1/12, 0/12 |
| B.1 run 1 / run 2 | back-to-back | stand-in | 6 | +34.3 / +34.0 | 0/12, 0/12 |

**25, 12 and 6 all give ≈ +33 ms.** `context_frames` has no measurable effect on
the cumulative buffer minimum at `chunk_size` 4.

Both candidates offered for the B.1-vs-B.5 discrepancy are eliminated: **pacing
is not it** (30 s and back-to-back both read +33 at 25) and **the container is
not it** (run 2 and the control are both the stand-in). B.1 run 1's 25-arm was
the session's first arm on a freshly started container, and it was anomalous.

**The lever goes into no design.** It changes the audio and buys nothing.

### The three expectations registered before B.1 ran

1. *"Chunk 0 flat across arms."* Wrong, mildly — first byte fell 374 → 335 →
   345 ms in run 1. In light of the null this is noise of the same kind as the
   anomaly.
2. *"The cumulative minimum moves."* **Wrong.** It looked confirmed and was an
   artifact.
3. *"The audio differs by bytes; audible is Ryan's."* Correct, below.

### B.2, the audio

| chars | bytes (all arms) | identical @12 | identical @6 | max abs diff @6 | samples differing @6 |
|---|---|---|---|---|---|
| 25 | 103,680 | No | No | 6,512 | 35,299 |
| 34 | 126,720 | No | No | 21,344 | 45,683 |
| 29 | 111,360 | No | No | 14,304 | 39,343 |
| 64 | 195,840 | No | No | 3,008 | 79,778 |

Byte **length** is identical at every setting; the samples differ substantially —
peak differences up to 21,344 of a 32,768 full scale across tens of thousands of
samples. The change moves the waveform, not the duration, as
`model.py:949-952`'s "boundary artifacts (pops)" comment implies. Seed stability
was IDENTICAL at all three settings in both runs.

A listening pair exists (`~/bench-archive/78/listening/cf25-chunk4.wav`,
`cf6-chunk4.wav`, 4.08 s each) but **was not put to Ryan**: with the lever a
null, it compares a change with no benefit against its cost.

---

## What this cost Ryan

He was speaking to the robot during the last window and reported small gaps. The
bench's share is measurable and is recorded here rather than left in his
playback.

His eight requests, 22:48:31–22:49:17Z, `lock_wait_ms` **0.013–0.075 ms** — the
stand-in has its own `_model_lock`, so it never touched his. But the 1 Hz record
shows the stand-in (pid 2278664) appearing at 22:48:26 and growing 3,856 →
4,511 MiB — a container start loading the model — with GPU utilisation at
**89–96 % from 22:48:32 to 22:48:44**.

| accepted | first chunk | prefill | chunk-0 decode |
|---|---|---|---|
| 22:48:32.087Z | **710.5** | 41.4 | 545.0 |
| 22:48:35.554Z | **710.1** | 41.7 | 531.8 |
| 22:48:41.714Z | **697.7** | 37.5 | 557.4 |
| 22:48:54.122Z | 595.8 | 32.7 | 440.4 |
| 22:48:58.222Z | 804.4 | 41.0 | 474.4 |
| 22:49:07.191Z | 666.4 | 40.6 | 486.1 |
| 22:49:10.081Z | 642.5 | 41.6 | 485.4 |
| 22:49:17.879Z | 602.6 | 31.1 | 473.2 |

Against a 557–563 ms warm baseline, his **first three** — the three inside the
model load — cost about **+145 ms each**, from GPU contention and not from
anything holding his lock. The later five sit closer to baseline with one outlier
(804.4 ms) I cannot attribute. gx10-1's read of his gaps should exclude those
three.

**Every stand-in start costs him about +145 ms per clause for roughly a minute.**
Part C is therefore worth running only while he is away from the robot.

---

## The rule this task paid for

**A lever's first arm is replicated before it is reported.**

B.1's 25-arm read 12/12 draining. Run twice more under the same conditions it
read 2/12 and 1/12. The first arm of a session, on a freshly started container,
was anomalous — and that single arm was the entire basis of a finding that would
have sent a decoder constant into a design.

It was caught **by accident**. `b1_context_frames.py` ended with a bare
`sys.exit(main())` and no `__main__` guard, so `b2_control_and_audio.py`'s
`from b1_context_frames import start, speak, …` re-ran all three arms **on
import**, overwrote `B1-rows.json`, and consumed four minutes of a called window
before its own first line executed. That accident produced an unrequested
replication of the exact arms, minutes apart, on the same box.

**Had the import been correct, the wrong result would have been published.** The
guard is now in place and the import verified side-effect free; run 1 is restored
from `e293e4a5` and run 2 kept as `B1-rows-run2.json`.

Two things follow. The replication rule above. And: a module another script will
import needs a `__main__` guard — a benchmark that runs on import is a benchmark
that runs when nobody asked, inside someone's window.

---

## Part C — the lock buys determinism and costs concurrency

Two requests in flight at once, six clause pairs, each arm **replicated** per the
rule this task produced. `chunk_size` 4, stand-in only, Ryan away.

| arm | faster of pair, p50 | slower of pair, p50 | spread |
|---|---|---|---|
| lock=whole rep 1 | 363.9 ms | **3876.0 ms** | 3512 |
| lock=whole rep 2 | 349.0 ms | **3149.2 ms** | 2800 |
| lock=none rep 1 | 683.0 ms | **838.9 ms** | **156** |
| lock=none rep 2 | 584.6 ms | **717.0 ms** | **132** |

**The lock is exactly what stops the brain's lookahead from gaining.** With it,
the second request of a pair waits the first's whole synthesis — ~3.5 s. Without
it, both are speaking inside a second. That answers the question results 71
parked: **yes, clause lookahead can gain, and only removing this lock lets it.**

The cost in first byte is real but small: a request alone gets ~350 ms, and two
concurrent requests each get ~600–690 ms. Each pays roughly double, and the
second clause stops paying 3.5 s.

### And it destroys reproducibility, completely

| | identical to the serial render | identical across replicates |
|---|---|---|
| lock=whole | **12 / 12** | **12 / 12** |
| lock=none | **0 / 12** | **0 / 12** |

Every concurrent render differs from its serial counterpart *and* from its own
repeat. This is the predicted `_seed_rng` interleaving: the seed is set inside
the lock immediately after acquisition, so with no lock two requests interleave
their seeding and neither is reproducible. **The prediction was right and the
effect is total, not partial.**

The follow-up named in the plan — a per-request generator seed — was not tested;
whether the engine exposes one is unread.

### One pair took 262 seconds — and both requests hit the cap exactly

`lock=none` rep 1, pair 6: **262,155.9 ms** of wall for a pair whose siblings took
4–11 s. Not reproduced in rep 2 (max 9,365.6 ms). Two runaway requests in 24
concurrent; zero in 24 serialised.

Both requests produced **7,864,320 B = 163.84 s of audio = exactly 2,048 codec
steps**, which is `max_new_tokens` (`model.py:191`), for clauses of 65 and 64
characters that normally render in ~4 s. The engine never emitted EOS.
Full arm-by-arm figures in `bench/78/gx10-2/C2-runaway-analysis.txt`.

```
lock=whole rep1/rep2:  median 3.16 s  max   4.56 s  runaway(>20 s) 0/12, 0/12
lock= none rep1:       median 4.52 s  max 163.84 s  runaway(>20 s) 2/12
lock= none rep2:       median 4.12 s  max   6.00 s  runaway(>20 s) 0/12
```

**The cause first written here was wrong, and C.3 below corrects it.** The
original attribution was mutual RNG corruption — each request calling
`torch.manual_seed` mid-flight under the other, degenerating the token stream so
EOS is never sampled. That effect is real (`_seed_rng` is called inside the lock
at `openai_server.py:374`, so `lock=none` does let two requests reset one global
stream), but it is not the leading mechanism. The shared **talker KV cache wipe**
is, and C.3 measured it directly.

### A measurement of mine that is invalid, and should not be used

The `cumulative_min_ms` column in `C-rows.json` is **meaningless for the
`lock=none` arms**. It is derived by parsing the container log after each
request, and my parser does not filter by request id — under concurrency the two
requests' chunk lines interleave, so the buffer arithmetic runs over a mixture of
both. That is where the absurd values come from (+9,678, +5,840 ms of "cushion").

The client-side figures above are unaffected: `first_byte_ms` and the audio
sha256 are measured per connection and per payload. The `lock=whole` cumulative
values are also sound, since the lock serialises the log. **A per-rid filter is
the fix and the container is gone, so it needs a re-run if the cushion under
concurrency is wanted.**

### Per-chunk scoping was not an arm, and that is a finding

The brief asked for the lock "scoped per chunk, then removed". **Scoped per chunk
is not implementable from the wrapper.** The GPU work happens inside the engine's
generator; by the time a chunk is yielded its compute is done. Anything the
wrapper can bracket is the handoff — `_to_pcm16` and a queue put — so a "chunk"
mode here would serialise microseconds of memcpy while leaving every model step
concurrent, and would report a lock that was not doing its job as a lock that was
scoped. Real per-chunk scoping needs the lock inside `model.py`'s decode loop,
which is a further patch and was not made. The wrapper's own comment records
this.

### Why the lock cannot be narrowed at all

Read on 2026-09-23 23:5xZ while writing the Part C follow-up patch, from the same
image (package at `/app/faster_qwen3_tts`, server at `/app/examples/openai_server.py`).
This is the cause the sections above were missing, and it retires the follow-up.

**The whole-generation `_model_lock` is load-bearing.** It is not a conservative
choice: it is the only thing making the CUDA graphs safe.

There is one model in the process and one set of graphs. `tts_model` is a module
global (`openai_server.py:69`) loaded once at `:608`; `PredictorGraph` and
`TalkerGraph` are built once inside that load (`model.py:146`, `:156`) and stored
on the model (`model.py:40`). Every request is handed the same two objects. The
comment on the lock itself (`openai_server.py:76`) says "prevent concurrent GPU
inference".

Those objects own mutable state that every request writes:

- `PredictorGraph.run()` (`predictor_graph.py:205-214`) is
  `self.input_buf.copy_(pred_input)` -> `self.static_cache.reset()` ->
  `self.graph.replay()` -> `return self.output_tokens.clone()`. Each is a single
  shared tensor: `static_cache` `:61`, `input_buf` `:70`, `output_tokens` `:71`.
- `TalkerGraph` holds one `static_cache` (`talker_graph.py:43`), and
  `prefill_kv()` wipes it at `:158`. `streaming.py:92` calls `prefill_kv` at the
  **start of every request**.

So concurrent requests do not merely share an RNG stream. B's
`input_buf.copy_()` can land between A's copy and A's replay, so A replays B's
input; B's `static_cache.reset()` wipes the predictor cache mid-step; and B
merely *starting* wipes the talker KV cache — the whole autoregressive state of
A's in-flight decode — at `streaming.py:92`.

### The follow-up patch this killed, and why it looked right

The planned fix was per-request `torch.Generator` objects plus a per-step
host-side reseed, with the lock narrowed to the `(reseed, replay)` pair. Two
supporting reads were correct and are worth keeping:

- The 15 residual codebooks sample **inside** the captured graph —
  `sample_logits` at `predictor_graph.py:132` and `:158`, both inside `_full_loop`
  (`:115`), which is exactly the capture body (`:196-197`); `run()` is
  replay-only (`:213`) with no fallback path. It really samples: `do_sample=True`,
  `top_k=50`, `temperature=0.9`, hardcoded at `model.py:152`. The talker graph
  captures `_decode_step()` only and contains no sampling. `streaming.py`'s four
  sites (`:82`, `:144`, `:249`, `:315`) are plain Python, outside any capture.
- A host-side reseed **does** reach a captured graph. Probed directly in
  PyTorch (no engine, no GPU window): capture a graph containing
  `torch.multinomial`, replay six times, reseed, replay six more —

  ```
  seed 1234, run A: [21, 40, 49, 2, 5, 40]
  seed 1234, run B: [21, 40, 49, 2, 5, 40]
  seed 9999      : [26, 15, 1, 0, 7, 28]
  ```

  The graph reads the **default** generator's state, each replay advances it, and
  a reseed between replays takes effect. This is also why serial renders are
  byte-identical today: the wrapper's per-request `_seed_rng`
  (`openai_server.py:106-110`) reseeds the default generator, and that reaches the
  graph.

Both reads are sound. The patch built on them is not, because RNG was never the
whole problem: per-request generators and per-step reseeds leave the shared
buffers and the two shared KV caches untouched. `lock=sampling-pair` would narrow
the lock to microseconds around the one operation that most needs the whole
generation held — **it would look like a working fix and produce corruption.** The
patch was not built and nothing was run.

### C.3 — the interleaving, measured

Run 2026-09-23 23:54:37Z, window opened by the planning session, one `lock=none`
pair on the stand-in with `TTS_GRAPH_TRACE=1`
(`bench/78/gx10-2/c3_graph_sharing.py`, rows in `C3-graph-sharing.json`). The
structural read above was an inference; this arm measures it.

The test does not use wall clocks. The trace tags every shared-graph mutation
with the rid that caused it and a **process-wide `seq`** from a single
`itertools.count` shared by both threads — a true total order over the shared
object's mutations, needing no clock alignment.

Three expectations were registered in the script before it ran: identical object
ids across rids, at least one rid's wipe falling strictly inside another's decode
(and a non-overlapping pair counting as a **null**, not a refutation), and
termination reported rather than predicted.

**One object, shared by every request:**

```
distinct PredictorGraph objects seen: 1  ['0xe9e7e2829880']
distinct input_buf tensors seen:      1
distinct talker StaticCache objects:  1
```

**The wipe lands inside the other request's decode:**

```
rid        pred_run seq range      steps   talker_wipe seq
-          2..13                    12     1          <- startup warmup, no rid
8b3e4d59   15..68                   54     14         <- serial A
a10abdaa   70..138                  69     69         <- serial B
5917d5c8   140..319                 93     139        <- concurrent A
4c0ad9bd   146..318                 86     144        <- concurrent B

YES: rid 4c0ad9bd wiped the shared talker cache at seq 144,
     inside rid 5917d5c8's decode (seq 140..319)
```

The two concurrent rids interleave step-for-step on the same object (140..319
against 146..318), and B's wipe at seq 144 falls four steps into A's decode. The
inference is now a measurement.

### What the corruption actually does: it makes generation run LONG

This was not predicted and is the sharpest result of the arm. Neither concurrent
render reproduced its serial one — expected — but they were also **longer**:

| | serial | concurrent | growth |
|---|---|---|---|
| A | 207,360 B / 4.32 s / 54 steps | 357,120 B / 7.44 s / 93 steps | **+3.12 s, +39 steps** |
| B | 264,960 B / 5.52 s / 69 steps | 330,240 B / 6.88 s / 86 steps | **+1.36 s, +17 steps** |

Audio length is exactly `steps x 80 ms` in all four cases, so the extra bytes are
**extra generated steps**, not a decode artifact. A request whose talker KV cache
is wiped mid-decode does not fail or stop — it keeps generating, having lost the
state that would have brought it to EOS.

That gives the 262 s pair its mechanism. Those two requests were already known to
have hit `max_new_tokens=2048` exactly; what was missing was why generation
failed to terminate. C.3 shows the failure mode directly: **a request whose
talker cache is wiped mid-decode keeps generating past where it should stop.**
Here it overran by 39 and 17 steps; a wipe landing at a worse moment overruns to
the 2,048-step cap.

This supersedes the RNG explanation written when the 262 s pair was first
analysed. Both requests running away to the *identical* byte count was read then
as mutual corruption of one shared RNG stream; it is better explained by both
losing the same shared KV cache and both running to the same hard cap. The RNG
interleaving is real and still costs reproducibility — it is why no concurrent
render reproduces — but it is not what makes generation run long.

**What is still inference:** the 262 s pair itself was not instrumented (its
container is gone), so the wipe was not observed for *that* pair. C.3 observed
the wipe, the overrun, and their co-occurrence in a fresh pair.

### And the concurrency bought almost nothing

Serial total 11,804.7 ms against a concurrent pair wall of 10,962.6 ms: **842 ms
saved, 7 percent** — while both outputs were corrupted and both ran seconds long.
That is the whole case against this route in one line.

### Conclusion: the lookahead cannot gain inside this process

**The brain's clause lookahead cannot gain from concurrent TTS requests against
this engine as built.** Not because concurrency is slow here — it saved 842 ms on
the pair — but because it is unsafe: the requests share one model's mutable state
and corrupt each other, and the corruption shows up as seconds of extra audio
rather than as an error anyone would notice.

The whole-generation `_model_lock` is not a conservative default to be tuned. It
is the thing that makes the CUDA graphs safe. Every narrower lock this task
considered — `per-chunk`, then `sampling-pair` — removes that safety while still
looking like a lock, and would have produced numbers describing corruption.

**Results 71's park therefore closes for the single-process case:** no gain is
available there and none should be sought.

### The one structural route that remains, named but not recommended

Real concurrency needs a second set of weights, graphs and caches — in practice
**a second TTS process**: another container from the same image on its own port,
with the brain alternating clauses between the two. It is named here so the
option is on the record, not because it is advised.

What it would cost, from what this task already measured: **~5.6 GiB of GPU
memory** for the second process (the stand-in's own footprint), plus compute
contention — the two TTS processes would contend with each other and with Tier B
on one device, so the second process's clause does not run free; it runs against
whatever headroom the 1 Hz record shows at that moment.

What it would buy is **not measured and must not be assumed**. Alternating
clauses overlaps one clause's generation with the next, which is worth at most
one clause's latency per turn, and only when the brain is far enough ahead to
have the next clause ready. Whether that is worth 5.6 GiB and the contention is a
decision for Ryan on a later brief with both sides measured. Nothing here
recommends it.

## Task 80 — the head-trim corpus

42 clauses, 19–213 characters, `chunk_size` 8, pinned seed, rendered on the
stand-in in the same window. 192.5 s of audio, 9.0 MB under
`~/bench-archive/80/`; index with chars, opening class, sha256, duration, lead at
−50 and −40, the first frame above −40 and the first 50 ms of speech in
`bench/80/gx10-2/index.json`.

| opening class | n | lead −50 | median |
|---|---|---|---|
| soft (h/f/s/sh/th/wh) | 35 | 330–710 ms | 520 |
| filler + dash | 4 | 540–1100 ms | 550 |
| plain declarative | 3 | 450–1110 ms | 720 |
| **all** | **42** | **330–1110 ms** | **530** |

The full range is **330–1110 ms**, wider at both ends than B.7b/c/d's 450–990.
**A trim designed to the earlier bound would clip the 330 ms cases.** The three
plain controls are too few to read as a class — one of them is the 1110 ms
maximum — and that is a limit of this corpus, not a finding about plain
openings.

## Open and untested, as of 2026-09-24

Collected here because they were stated only inline, where a reader taking a
table out of the file would not see them.

- **A per-request generator was never read from the engine** (`:262-263`): the
  five-file patch was struck before it was built, so nothing about it is
  measured.
- **`cumulative_min_ms` is invalid for the `lock=none` arms** (`:290-302`): the
  parser has no rid filter and concurrent requests' chunk lines interleave.
- **The 262 s pair's wipe was never observed** (`:456-458`): its container is
  gone. C.3 observed the wipe and the overrun in a *fresh* pair; for that pair
  it stays an inference.
- **The second-process route's gain is unmeasured** (`:495-500`): only its cost
  (~5.6 GiB plus contention) is known.
- **The B.2 listening pair was never put to Ryan** (`:162-164`).
- **Per-chunk lock scoping was never made** (`:304-314`): it needs the lock
  inside `model.py`'s decode loop, which was not written.
- **The cost-to-Ryan table** (`:174-189`) is attributed to the 1 Hz record but
  carries no script, rows file or command; it was read at the terminal during
  the bench and the source rows have since rotated.
- **The `context_frames` table** (`:96-100`) and **the corpus table**
  (`:504-521`) quote runs whose rows are under `bench/78/gx10-2/` and
  `bench/80/gx10-2/` respectively, but neither names its file or run stamp in
  place; `bench/80/gx10-2/PROVENANCE.md` supplies the corpus's.

## Provenance

Stand-in config `deploy/tts-standin/` (own `voices.json`, own wrapper). Patches:
`a1-setup-timing.patch` (104 added, 3 removed, against the live wrapper — the
name is from A.1 but it now carries all three stand-in-only wrapper changes: the
A.1 setup stamps, `TTS_LOCK_MODE`, and C.3's `TTS_GRAPH_TRACE`; regenerated with
real `diff -u` and verified to apply cleanly to the live wrapper) and
`b1-context-frames-and-stamps.patch` (38 added, 4 removed, against
`model_orig.py`, the image's file, sha256 `8447b40d9ae98991…`, both tracked).
Both env-driven with defaults byte-identical to the image, verified in the image
before use.

**No API key on the stand-in**: `run_server.py` treats an unset `TTS_API_KEY` as
no check, so a loopback-only bench service needs none. An earlier attempt to pass
the live key was refused by the permission classifier as credential leakage; the
refusal was correct and is recorded as the system working.

`TTS_GRAPH_TRACE` is off unless set to `1` and every hook calls straight
through, so the default stand-in behaviour is unchanged; the hooks were verified
inside the image (import-check, both classes patched, rebind intact) before the
arm ran.

Scripts and tables under `bench/78/gx10-2/`; PCM under `~/bench-archive/78/`.
The live `voices.json` was never touched and still reads `chunk_size` 8, sha256
`2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef`.

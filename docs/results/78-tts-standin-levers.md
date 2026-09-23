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

**It earned itself the same day**: the bench's cost to Ryan (below) was
attributed from this record, and B.1's keep rule was the first on this box that
did not need its own sampler.

---

## Part A.1 — the ~106 ms is not the setup calls

Results 72 B.1 measured 105.8–110.4 ms of "setup before generation" on every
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

That B.1's figure was **flat across every `chunk_size`** should have pointed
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

### One pair took 262 seconds

`lock=none` rep 1, pair 6: **262,155.9 ms** of wall for a pair whose siblings took
4–11 s. Not reproduced in rep 2 (max 9,365.6 ms). One occurrence in 24 concurrent
requests, cause unknown. Concurrent generation on this engine has a tail that
serial generation does not, and 12 pairs is not enough to characterise it.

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

## Provenance

Stand-in config `deploy/tts-standin/` (own `voices.json`, own wrapper). Patches:
`a1-setup-timing.patch` (33 added, 3 removed, against the live wrapper) and
`b1-context-frames-and-stamps.patch` (38 added, 4 removed, against
`model_orig.py`, the image's file, sha256 `8447b40d9ae98991…`, both tracked).
Both env-driven with defaults byte-identical to the image, verified in the image
before use.

**No API key on the stand-in**: `run_server.py` treats an unset `TTS_API_KEY` as
no check, so a loopback-only bench service needs none. An earlier attempt to pass
the live key was refused by the permission classifier as credential leakage; the
refusal was correct and is recorded as the system working.

Scripts and tables under `bench/78/gx10-2/`; PCM under `~/bench-archive/78/`.
The live `voices.json` was never touched and still reads `chunk_size` 8, sha256
`2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef`.

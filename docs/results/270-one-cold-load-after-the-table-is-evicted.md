# 270: one engine cold load after the PLE table is evicted

Box: gx10-1 (the live engine, one announced outage, now closed). Brief:
`docs/tasks/270-one-cold-load-after-the-table-is-evicted.md`, read from
`origin/main` and the authority for everything below. Serves
`docs/architecture/personality.md` section 12 (the body plan's boot: the brain
waits for its engine); the brief says no row moves, and **no row of
`personality.md` moved** -- nothing in this file changes what the document
asserts about the boot, only what the barrier's bound rests on.

**Trees.** Branch `b270` in `/home/ryan/b270/wt`, cut from `2927a6f7` (tree
`89b18f56`). `origin/main` has since advanced to `2b66f0be`; this branch is an
ancestor of it and three commits behind (`2b66f0be`, `417632fd`, `ba620f68`).
**Those three touch none of the files edited here** -- checked, not assumed:
`git diff --name-only HEAD origin/main` names `brain/src/brain/app.py`,
`boot_probes.py`, `row_keys.py`, `docs/CURRENT.md`, the planning handoff,
results 240 and 252, and `tests/rules/test_boot_probes_retry.py`, and results
265 is **byte-identical between `HEAD` and `origin/main`**, so the amendment in
this landing is built on origin's copy and not on a stale one. The live tree
`/home/ryan/Repos/Hexapod` is at `2b66f0be` and nothing was written there.

**Division of labour, stated because it bears on every figure's provenance.**
The outage, the guard, the stop, the eviction and the restart were performed by
the orchestrating session on this box. This file was written by a worker that
**took no measurement on the engine, took no outage and restarted nothing**:
its job was to verify the handed figures against the artefacts and write the
record. Every figure below is marked **measured there** (by the orchestrator,
inside the window, confirmed here against the artefact that holds it),
**measured here** (derived by this worker, read-only, after the window closed,
with its command), or **relayed** (handed over, no artefact in reach --
recorded as relayed and not as measured). Six figures handed over did not
survive that check and section 7 is the corrections.

---

## 1. The window, and what authorised it

| | stamp (UTC; this box is `Etc/UTC`) |
|---|---|
| guard armed | 03:11:36Z, 90 min, fires 04:41:36Z |
| engine stopped (`FinishedAt`) | **2026-10-24T03:12:21.355895125Z** |
| table evicted | 03:12:22.130Z -> 03:12:23.446Z |
| engine started (`StartedAt`) | **2026-10-24T03:12:23.471887804Z** |
| serve line (`Application startup complete.`) | **2026-10-24T03:20:52.161631957Z** |
| guard disarmed on a confirmed-up finish | 03:20:54.542Z |

Both container stamps re-read **here** after the fact and they agree with the
run log to the nanosecond:

```
docker inspect qwen38-flash --format '{{.State.Status}} restarts={{.RestartCount}} StartedAt={{.State.StartedAt}} FinishedAt={{.State.FinishedAt}}'
  running restarts=0
  StartedAt=2026-10-24T03:12:23.471887804Z
  FinishedAt=2026-10-24T03:12:21.355895125Z
```

**The authorisation, each clause with the thing that discharges it.**

* **Ryan's standing word** (2026-10-15, CLAUDE.md: "taking down the robot or
  making it offline is not a concern"; the job grid prints and never holds).
* **The restart was owned by a unit that outlives the session**, per
  `tools/four_gates.sh`'s header: `hexapod-tier-a-restore` armed at 03:11:36Z
  for 90 minutes, starting the engine unconditionally, and **its timer was read
  before the stop** -- the rule is that the stop is refused if the guard did
  not arm. The run log's own first line carries the fire time
  (`fires 04:41:36Z`), which is 03:11:36Z plus 90 min, so the arming stamp is
  **confirmed from the artefact** and not just relayed.
* **Cancelled only on a confirmed completion**, which is the condition the
  script encodes and not a judgement: `/v1/models` had to contain
  `qwen3.8-flash-next` before `systemctl --user stop
  hexapod-tier-a-restore.timer` ran (`evicted_cold_load.sh`, the `case`
  block). It did, and the guard is **inactive now** -- verified here,
  read-only: `systemctl --user is-active hexapod-tier-a-restore.{timer,service}`
  -> `inactive` / `inactive`.
* **The window ref** `refs/push-take/receipt-gx10-1-1792813895` was taken for
  the life of the window and released. Verified here: `git ls-remote origin
  'refs/push-take/*'` returns **nothing**, so no take-ref is outstanding.
* **The job grid was CLEAR for a 20-minute window**, next model-touching fire
  `briefing_fetch` at 04:17Z, outside it. **RELAYED, and it cannot be
  re-derived now**: a grid read taken after the window answers a question about
  a different interval, so re-running `tools/job_grid.py` here would have
  printed a true verdict about a subject nobody asked about. It is recorded as
  the orchestrator's reading at 03:11Z.

**One step of the brief did NOT happen, and it is not hidden.** Step 1 asks for
"the live argv captured by `live_plan.py capture`". The run's own log shows
that call **failing on its arguments** and the script carrying on:

```
2026-10-24T03:12:19.192Z argv capture (read-only):
    usage: live_plan.py capture [-h] --expected-image EXPECTED_IMAGE --out OUT
    live_plan.py capture: error: the following arguments are required:
      --expected-image, --out
```

So there is **no argv capture for this window**. It cost nothing here, because
the eviction's target did not come from that capture: the table path is a
literal in `bench/270/evicted_cold_load.sh` and it is corroborated
independently, read-only, from the container's own environment and mounts --

```
docker inspect qwen38-flash --format '{{range .Config.Env}}{{println .}}{{end}}' | grep -i PLE
  VLLM_PLE_CPU_OFFLOAD=1
  VLLM_PLE_PACKED_TABLE_DIR=/root/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4
  VLLM_PLE_OFFLOAD_STEP_TIMEOUT=300
docker inspect qwen38-flash --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{println}}{{end}}' | grep vllm
  /home/ryan/.cache/vllm -> /root/.cache/vllm
```

-- which resolves the container's `VLLM_PLE_PACKED_TABLE_DIR` to the host path
the eviction actually named. **Measured here.** The step is recorded as skipped
with its consequence (no argv record for this boot) rather than as done.

### 1.1 The run's exit code 1 was the invocation's fault, not the run's

The run log ends `######## 270 END` after every step, and its **first line** is

```
tee: /home/ryan/bench-archive/270/run.log: No such file or directory
```

The orchestrator's invocation piped the script into a `tee` whose target
directory **the script itself creates later** (`mkdir -p "$OUT"` runs inside
the script). `tee` died at once, the script ran to completion on its own
stdout, and the pipeline's exit code was `tee`'s. **The measurement is
complete and the exit code is about the redirect.** Said plainly because it
is the second time in one night that the same redirect fault cost an exit
code, and because an exit code is exactly what a later reader will use to
decide whether to trust this file. It is also the shape CLAUDE.md names: an
exit through a pipe is the last command's, and a gate's verdict never belongs
inside a pipeline.

---

## 2. The pre-flight residency, which is what makes the run interpretable

**Measured there, before the stop, and this is the reading the whole result
turns on.** After roughly four hours of serving, the 26.82 GiB table was only
**2.46% resident** -- 172,639 of 7,031,284 pages, 0.66 GiB of 26.82 GiB -- and
stable across three samples twelve seconds apart (**2.38%, 2.38%, 2.46%**).

Taken **before** the run, not discovered afterwards, which matters: a residency
read taken after an eviction cannot distinguish "the table was nearly cold
anyway" from "the eviction worked", and the entire interpretation of a 508 s
load depends on which of those is true.

**It also has independent prior corroboration in our own record, read here.**
`docs/rules/turn-latency-invariants.md:33-40` recorded on 2026-10-16 that the
same table was **"already 96.2% cold at baseline"** -- 265,337 of 7,031,284
pages, 3.77% resident -- and that it did not self-re-warm (+104 pages in
4.5 min). Tonight's 2.46% is the same regime eight days later. So the premise
that a load normally finds this table *resident* was already contradicted by a
dated reading in `docs/rules/`, and nobody had carried that forward into the
bound's reasoning.

---

## 3. The four `mincore` readings

`bench/270/ple_cache_state.py mincore` over
`/home/ryan/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4/language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8`
(28,800,138,240 bytes = 26.82 GiB, 4,096 B pages, 7,031,284 pages). The read
is `mmap` + `mincore` + `munmap` and **faults nothing in**, which is why the
tool keeps `mincore` and `evict` as separate subcommands: a read that could
warm the thing it measures is not an instrument. **All four measured there**,
all four confirmed here against the run log.

| # | point | resident pages | of 7,031,284 | GiB | % |
|---|---|---|---|---|---|
| 1 | before the stop (engine serving) | 172,639 | 7,031,284 | 0.66 | **2.46%** |
| 2 | after the stop, **before** the eviction | 172,639 | 7,031,284 | 0.66 | **2.46%** |
| 3 | after `posix_fadvise(DONTNEED)` | **0** | 7,031,284 | 0.00 | **0.00%** |
| 4 | at the serve line | **130** | 7,031,284 | 0.00 | **0.00%** (0.002%) |

The brief asks for three; the fourth -- reading #2, between the stop and the
eviction -- is the one that makes the other three mean anything, and it was
taken. **Stopping the engine drops not one page of the table**: 172,639 before
and 172,639 after, identical to the page. Without #2 a sceptic could say the
`docker stop` had done the eviction's work and the `fadvise` was theatre.

`free -m`, **measured there**, all three confirmed in the run log:

| point | used | buff/cache | avail |
|---|---|---|---|
| before the stop | 97,012 | 20,331 | 27,533 |
| after the eviction | **5,679** | 19,778 | 118,866 |
| at the serve line | 95,562 | 20,800 | 28,983 |

**THE EASY MISREADING, and it is the one a later reader will make.** `used`
falls 97,012 -> 5,679 MB across those two rows, a 91,333 MB drop, and **that
is the engine's own process memory released by the `docker stop`, not the
eviction.** The eviction's footprint is in the *other* column: `buff/cache`
19,778 against 20,331, a **553 MB** drop, against the 675 MB (0.66 GiB) that
`mincore` says was dropped -- the right order of magnitude for 172,639 clean
pages leaving the cache while other cache grew. A reader who attributes the
91 GB to the eviction has mistaken a 26.82 GiB file for a 98.57 GiB
checkpoint's engine. This is also CLAUDE.md's standing rule: the harm of an
eviction shows in `buff/cache` and `mincore`, never in `meminfo`'s totals.

---

## 4. The load, both quantities, against 265's distribution and the bound

### 4.1 Total load -- 265's own definition

265 section 1.1 fixes one definition and this run used it unchanged: **serve
line minus container start**, both ends stamps written by the subject (the
docker daemon for one, the engine's own logger for the other), neither a poll.

```
2026-10-24T03:20:52.161631957Z  -  2026-10-24T03:12:23.471887804Z
    = 508.690 s
```

| | s | this load against it |
|---|---|---|
| floor of 42 (boot 45) | 507.213 | **+1.477 s** |
| median of 42 (p50) | 541.554 | **-32.864 s** |
| mean of 42 | 543.179 | -34.489 s |
| **worst of 42 (boot 1)** | **584.464** | **-75.774 s** |
| the barrier's applied bound | **877.23** | **-368.540 s** |

**508.690 s is at the fast end of the record -- 1.477 s above the fastest load
ever measured on this box, and 75.774 s below the worst.** It is the
second-fastest total load of the 43 in the container's log. The bound's margin
over the worst measured load is untouched at 292.8 s (50.1%), because this load
did not become the new maximum and nothing about the bound's derivation
changed.

Its components, **measured here** from the engine's own lines for this boot:

```
default_loader.py:430]  Loading weights took  436.07 s
core.py:354]            init engine (profile, create kv cache, warmup model) took 20.80 s
base.py:235]            Multi-modal warmup completed in 13.414 s
```

**`Loading weights` 436.07 s is the second-fastest weight read in the record**
(265's range over 42 is 433.50-501.76 s), which is the ordinary reason this
load was fast: 265 section 2.7 established that the 98.57 GiB checkpoint
cannot be page-cache resident on a box with 30.86-41.47 GiB available, so the
weight read is off NVMe on every boot and its variation is most of the
variation in the total. Nothing about the PLE table touches that term.

### 4.2 The post-worker-ready phase -- the term the eviction could reach

`worker.py:235] Worker ready - 1 PleOffloadLayer(s): ['language_model.model.layers.1.ple.ple_embedding']`
is the engine naming the offload layer that owns this table. From that line to
the serve line is the phase in which a load would pay to fault the table in,
if it faulted it in at load at all.

```
2026-10-24T03:20:52.161631957Z  -  2026-10-24T03:20:11.589220123Z  =  40.572 s
```

**Measured here**, from the container log, over **every** boot it holds, so
this comparison has a denominator rather than a band to watch for:

```
docker logs -t qwen38-flash 2>&1 \
  | grep -E 'worker\.py:235\] Worker ready|INFO: +Application startup complete\.'
```

43 ready/serve pairs, one per boot, 2026-10-02 to tonight:

| | s |
|---|---|
| **tonight (boot 43, table fully evicted)** | **40.572** |
| fastest of all 43 (boot 12, 2026-10-13T12:23Z) | **40.296** |
| the 42 earlier boots, full range | 40.296 - 99.050 |
| the 42 earlier boots **excluding boot 1**, 41 of 42 | **40.296 - 50.736**, median 45.183 |
| boot 1 (2026-10-02T21:03Z), the single outlier | **99.050** |

**Tonight's 40.572 s is the second-fastest post-worker-ready phase of 43, and
it sits INSIDE the measured band of the 41 ordinary earlier boots, 0.276 s
above that band's floor.** It is 4.611 s below their median. Section 7
corrects the two figures handed to this worker about exactly this comparison.

**And the sharpest single number in the result is one component lower down.**
`init engine (profile, create kv cache, warmup model)` -- the phase that
profiles, builds the KV cache and warms the model, i.e. the phase that would
pay a table fault at load -- was **20.80 s tonight**, and over all 43 boots
(**measured here**, `core.py:354`) it runs 20.80 - 76.75 s with a median of
23.81 s. 265 quotes its ordinary body as 21.62-28.39 s, which this
re-derivation confirms exactly as the range over the 42 earlier boots once
boot 1's 76.75 s is set aside.

> **On the one boot in the record where the table was 100% evicted, `init
> engine` was the FASTEST of all 43 -- 20.80 s, below the entire range 265
> measured for that component.**

That is a measurement by the subject itself, on the term the hypothesis named,
and it points the opposite way from the hypothesis.

---

## 5. gx10-2's pre-registered prediction

**Quoted as theirs, and recorded as made BEFORE the run.** gx10-2 registered
three bands and what each would mean, together with the reasoning, before the
engine was stopped:

> **Band 1, ~41-53 s** -- the table is not what made boot 1 take 99 s.
> **Band 2, ~95-105 s** -- the eviction reproduces boot 1.
> **Band 3, ~179 s** -- distrust the residency reading.
>
> Reasoning: at 2.4% residency a normal load already pays ~97.6% of the fault
> cost, so the eviction removes only ~0.65 GiB, about 3 s -- noise against
> 292 s of headroom.

**Outcome: 40.572 s.** Band 1, and **0.428 s below its floor** rather than
inside it. The two bands in play are different objects and are kept apart here
on purpose: 40.572 s is **below** gx10-2's *predicted* band 1 (41-53 s) and
**inside** the *measured* band of the 41 ordinary earlier boots
(40.296-50.736 s). Both numbers are given so the comparison is the reader's to
make rather than this file's to assert.

**The ordering is the point, and it is worth stating why.** A 40 s phase read
against a quantitative prediction written beforehand means what the same 40 s
read afterwards would not. Band 2 was a real, specific, reachable outcome --
boot 1's phase was measured here at 99.050 s, squarely inside gx10-2's
~95-105 s, so band 2 was not a straw alternative but the exact value the
competing hypothesis predicted. The prediction could have failed and did not.
Their ~3 s estimate of the eviction's cost is also consistent with a result
that is 4.6 s below the earlier boots' median: the effect they predicted is
smaller than this phase's own boot-to-boot spread, which is why n=1 can bound
it but cannot resolve it.

---

## 6. Three findings

### 6.1 The start path does not read the PLE table

**From 0 pages after the eviction to 130 pages at the serve line: 0.002% of
7,031,284.** The engine loaded, profiled, built its KV cache, warmed the model
and began serving while touching 130 pages -- 532 KB -- of a 26.82 GiB table
whose offload layer it names in its own ready line. **The table is faulted
lazily during inference, not at load.**

This **refutes** the inference, made by the orchestrating session before the
run and relayed to gx10-2, that the start path touches "roughly 40-44%" of the
table. That figure was obtained by dividing boot 1's 54 s excess by a rate
derived from the *weights*, and it was **wrong in its premise, not merely in
its precision**: it assumed the start path reads the table at all, and 130
pages says it does not. It was nearly published. The arithmetic was sound and
the quantity was the wrong one -- the fault family where a label, not a
calculation, is what fails.

It was also already in tension with our own record, which nobody checked
before relaying it: `docs/rules/turn-latency-invariants.md:33-40` had the
table at 3.77% resident on a serving engine on 2026-10-16, and a start path
that needed 40-44% of it resident would not have left it at 3.77% while
answering requests in about a millisecond.

### 6.2 The eviction costs nothing IN THE START PATH -- and the cost moved rather than vanished

**Say it that way and not more widely.** What is established is the start
path: a fully evicted table produced a 40.572 s post-worker-ready phase
(second-fastest of 43, inside the ordinary band), the fastest `init engine` of
43 at 20.80 s, and a 508.690 s total load 75.8 s below the worst of 42.
**265's "unsampled eviction regime" is now sampled once, and as a question
about the barrier's bound it is dissolved: the bound's 292.8 s of headroom is
untouched and better supported than when it was set**, because it now rests on
one measurement in the regime the admissibility clause was worried about
instead of on a 1.5x multiplier standing in for it.

**But put the first and last readings of section 3 side by side and an
inference is forced:**

```
reading 4   at the serve line      130 pages   0.002%   (table fully evicted)
reading 1   steady state, ~4 h     172,639 pages  2.46%  (table serving)
```

**The table becomes resident DURING INFERENCE.** So the ~0.65 GiB the eviction
dropped is not saved -- it is re-faulted later, spread across the early turns
after a restart, and it is **paid by whoever is talking to the robot rather
than by the barrier.** An eviction therefore costs nothing at boot and
something at the first inferences after one.

**That something is NOT measured here and this file does not pretend to a
figure for it.** It is a turn-latency question, not a bound question, and
CLAUDE.md puts a finding of that kind in
`docs/rules/turn-latency-invariants.md` in the same push as its results.
**This is not that push**, so it is recorded as **OWED** rather than claimed,
and section 11 names the cheap read that would settle it.

**One datum exists and it is reported with its control, because withholding it
would leave the record poorer than it should be -- and it points AWAY from a
detectable cost.** The 2-minute Tier A `warm` probe sends one fixed prompt, so
its first post-serve sample is a usable first-inference reading. **Measured
here**, read-only, from `ledger` (`source='model_gateway'`, `$.tier='a'`,
`$.periodic=1`), first probe after each serve line, `ttft_ms`:

| boot | table at serve | first post-serve probe | second | third |
|---|---|---|---|---|
| 43, tonight | **0.002% (evicted)** | **9,825.5 ms** | 741.2 | 602.1 |
| 42, 2026-10-23T23:30Z | not evicted | 9,960.4 ms | 621.3 | 636.4 |
| 41, 2026-10-23T08:26Z | not evicted | 11,357.1 ms | 577.0 | 586.2 |
| 40, 2026-10-23T05:10Z | not evicted | 723.5 ms* | 696.5 | 808.5 |

\* boot 40's first probe landed 2 m 35 s after its serve line, by which point
the spike window had passed -- which is itself the warning about this
instrument's resolution.

Tonight's first probe (9,825.5 ms) is **lower** than both comparable
non-evicted boots, and by the second probe it is at 741.2 ms, inside the
pre-window steady band (587-725 ms over the 16 probes from 02:40Z to 03:12Z,
**measured here**). The ~10 s first-probe spike is a normal feature of every
boot, not the eviction: the engine's own `jit_monitor.py:141` warns of Triton
kernel JIT compilations during the first inferences on boot 42 and on boot 1
alike (`_qsa_mqa_paged_kernel`, `_expand_qsa_indices_kernel`,
`_qsa_sparse_paged_gqa_splitk_kernel`).

**What that licenses is a bound on the instrument, not an absence of the
cost.** 0.65 GiB of faulting spread over early decode could sit well under
100 ms per probe and be invisible against a 10 s JIT spike and a 138 ms
steady-state spread. The residency readings still force the conclusion that
the faulting happens.

**AMENDED, AND THE STRONG FORM IS REFUTED RATHER THAN UNDETECTED (gx10-2,
2026-10-24, against its own correction).** The paragraph above originally ended
"not sharp enough to have detected the size of penalty gx10-2 predicted". That
was too weak, and gx10-2 supplied the arithmetic that makes the negative a real
one: 0.65 GiB re-faulted at the weights path's measured 211-237 MB/s is ~3 s,
which on top of a 9.8 s first probe would be ~12.8 s -- **outside the
9,825.5-11,357.1 ms range the three comparable boots span.** A one-shot
re-fault of that magnitude would have been visible and was not. So it is
**refuted at that magnitude**, not merely unobserved.

**The refutation carries its own bound, which gx10-2 did not state and which
matters.** The ~3 s figure is computed from the 211-237 MB/s rate derived by
dividing a checkpoint size by a phase duration -- a quantity this record has
already flagged as including dequantisation and host-to-device transfer, with
its error direction unknown in BOTH directions (section 5). So:

* **refuted** for a re-fault at the weights path's rate **or slower** -- the
  slower the path, the larger the predicted penalty and the more visible its
  absence;
* **NOT refuted** for a re-fault that is much faster. A pure page-cache fill
  from NVMe at several GB/s would cost 0.65 GiB in well under a second, which
  is inside the control's spread and inside the JIT spike, and nothing here
  excludes it.

**So the surviving shape is narrow and worth stating exactly:** the table does
become resident during inference (sections 3 and 6.1 force that), a one-shot
multi-second re-fault on the first inference is refuted, and what remains
possible is faulting spread thin enough to be invisible per turn. That is
neither "there is a cost" nor "no cost", and it stays **OWED** to
`docs/rules/turn-latency-invariants.md` rather than claimed in either
direction. **`init engine` at 20.80 s -- the fastest of 43 and below the whole
21.62-28.39 s range 265 measured -- on the one boot with a 100%-evicted table
is the oddest number in the set; neither box has an account of it and none is
offered here, deliberately, so that a later reader with a mechanism in mind can
test it against a figure nobody has fitted.**

### 6.3 RETRACTION

**This is written as a retraction, and gx10-2 named its condition in a
pre-registered prediction before the run, so it is owed.** It is narrower than
the retraction this worker was handed, and section 7's correction C3 is why.

**Withdrawn:** the attribution of boot 1's ~54 s excess to a cold PLE table.
That attribution was made in session messages, relayed to gx10-2 and used to
derive the "roughly 40-44% of the table" figure, and it is withdrawn in full.
**A fully cold table demonstrably costs nothing measurable at load**, so it
cannot explain an excess in the phase where that excess lives.

**NOT withdrawn, because it was never made:** results 265 does not contain
that attribution. Checked, not assumed -- every mention of `PLE` and `table`
in 265 was read, and:

* 265 section 2.9 attributes boot 1's excess to a **cold `torch.compile`
  cache**: "boot 1 (584.464 s) -- `init engine` **76.75 s** against a
  21.62-28.39 s body everywhere else. That is a **cold torch.compile cache**:
  the first boot of this container paid the compilation", citing 194's
  `0 cached` / 2,350 compilations from the other side.
* 265 section 2.7 had **already corrected** the eviction premise, eight hours
  before brief 270 restated it: "the post-eviction regime is not an unsampled
  tail -- **it is the only regime, and all 42 loads are in it.** A bulk NVMe
  write cannot make the read colder than it already is every time." Its
  finding 2 says the same.
* The figure "54 s" does not appear in 265 at all.

So what 270 refutes is a **competing** explanation that lived in messages and
in brief 270's own "Why" paragraph, not 265's text. 265's compile-cache
attribution is **neither confirmed nor refuted here** -- this run did not test
it -- and it remains the standing attribution. What 270 removes is the
alternative that was being carried alongside it.

**Where boot 1's excess actually sits, measured here, since the retraction is
worth more with the quantity located than withdrawn in the abstract:**

```
boot 1 post-worker-ready phase            99.050 s
median of the 41 ordinary earlier boots   45.183 s
                                          --------
excess                                    53.867 s   <- the "54 s"
```

and inside that phase, `core.py:354` on boot 1 reads `init engine ... took
76.75 s` against a 23.81 s median over 43 boots -- **52.94 s of the 53.867 s
excess is in that one component**, the one 265 named. The engine's own log
names a candidate cause in the same window: at 21:04:13Z,
`shm_broadcast.py:801] No available shared memory broadcast block found in 60
seconds. This typically happens when some processes are hanging or doing some
time-consuming work (e.g. compilation, weight/kv cache quantization)`.

**Its evidential status, stated precisely rather than upgraded.** 265's
attribution is an **inference with support**, not a direct measurement of boot
1: boot 1 is the container's first boot; the engine's own line names
compilation as a typical cause; and 194 measured the cold/warm contrast
directly (`init engine` 415.09 s with `0 cached` / 2,350 compilations against
35.40 s with `8 cached` / 0 compilations) -- but **on a different boot**. There
is no `N cached` / `N compilations` line for boot 1 in this container's log;
that line form comes from 194's own archived boot log on another arm. So boot
1's 54 s is **attributed but not directly measured**, which is a weaker claim
than "identified" and a much stronger one than "unidentified". It sits inside
the 584.464 s maximum from which the entire 877.2 s bound is derived, and the
measurement that would settle it is named in section 11.

**The bound is UNCHANGED**, and that is the practical half of this retraction:
nothing here moves `max(P)`, `tries=872` or `877.23 s`. What changes is what
the headroom rests on.

---

## 7. Corrections to the figures this worker was handed

The orchestrating session's figures were checked one by one against the
artefacts. The window, the four `mincore` readings, the three `free` rows, both
load quantities, the guard stamps, the take-ref and the `tee` fault all
**confirmed exactly**. Six did not survive, and they are listed here because
the handed framing was wider than its input in each case.

**C1 -- "the fastest post-worker-ready phase on record" is FALSE.** 40.572 s
is the **second**-fastest of 43. **Boot 12 (2026-10-13T12:23:23.943Z ->
12:24:04.239Z) is 40.296 s**, 0.276 s faster. Measured here over all 43
ready/serve pairs with the command in section 4.2. The direction of the result
is unaffected; the superlative is not available.

**C2 -- "BELOW the band" is true of one band and false of the other, and the
two were being used interchangeably.** The *measured* band over the 42 earlier
boots has floor **40.296 s**, not 41 s, and runs to 50.736 s over 41 of 42
(boot 1's 99.050 s the outlier). **40.572 s is INSIDE that measured band**,
0.276 s above its floor. It is **below** gx10-2's *predicted* band 1 floor of
41 s, by 0.428 s. Section 5 keeps them apart and gives both numbers. The
stronger-than-"inside" direction the handoff asked for holds against the
prediction only, which is the comparison that was pre-registered and therefore
the one that was worth making.

**C3 -- "Results 265 ... attributed boot 1's 54 s excess to a cold PLE table"
is FALSE of 265's text.** 265 attributes it to a cold `torch.compile` cache
(section 2.9) and had already corrected the eviction premise (section 2.7);
"54 s" does not occur in 265. Section 6.3 writes the retraction against what
was actually claimed and where.

**C4 -- "boot 1's 54 s is 54 s of something unidentified" overstates the
retraction's reach.** 270 refutes a *competing* PLE explanation; it does not
touch 265's compile-cache attribution, which stands with the support set out
in 6.3. The accurate status is **attributed but not directly measured for boot
1**, and 6.3 locates 52.94 of the 53.867 s in `init engine`.

**C5 -- the 1 Hz record is 248 rows, not 249.** `/home/ryan/bench-archive/270/1hz.tsv`
is **249 lines: one header plus 248 samples** (`iso used_mb buffcache_mb
avail_mb`), 10,699 bytes, sha256
`6a3fdbfcd94e2252e4da928077ddc9a209f582d9a5980b06f0fd67130e2a1a23`. A one-row
overcount from counting the header; recorded because the denominator is the
thing a later reader would reuse.

**C6 -- a correction in the direction of the result, not against it.** The
handoff asked that no turn-latency claim be implied, having no measurement.
One usable reading existed in the store and is now reported in 6.2 with its
control: it shows **no detectable first-inference penalty either**, tonight's
first warm probe being lower than two non-evicted boots'. It is reported as a
bound on the instrument rather than as an absence, and the "cost moved"
inference still rests on the two residency readings and not on it.

---

## 8. The window's cost, per 193 step 7

Window `[stop, serve]` = `[2026-10-24T03:12:21.355Z, 2026-10-24T03:20:52.161Z]`,
**510.806 s**. Control: the **equal-length** interval immediately before it,
`[2026-10-24T03:03:50.549Z, 2026-10-24T03:12:21.355Z]`. Store
`~/.local/share/hexapod/hexapod.db` opened **read-only** (`file:...?mode=ro`),
every statement a `SELECT`. `ts` is a TEXT column and every cut is an ISO
string with its trailing `Z`, never `datetime('now')` and never an epoch.
**Measured here.**

### 8.1 His turns: 0 in the window, 0 in the control

A `role='user'` row is **not** his; his turns are `source IN ('voice','web')`,
and the per-source breakdown is printed because the filter is the finding.

```sql
SELECT COALESCE(source,'NULL') src, COUNT(*) FROM turns
 WHERE ts >= '2026-10-24T03:12:21.355Z' AND ts < '2026-10-24T03:20:52.161Z'
   AND source IN ('voice','web') GROUP BY src;              -- window:  (no rows) = 0
SELECT COALESCE(source,'NULL') src, COUNT(*) FROM turns
 WHERE ts >= '2026-10-24T03:03:50.549Z' AND ts < '2026-10-24T03:12:21.355Z'
   AND source IN ('voice','web') GROUP BY src;              -- control: (no rows) = 0
```

**The unbounded control, beside the zeros, because a zero whose denominator is
unknown is not a reading:**

```sql
SELECT COALESCE(source,'NULL') src, COUNT(*), MIN(ts), MAX(ts) FROM turns
 WHERE source IN ('voice','web') GROUP BY src;
  voice | 4584 | 2026-09-06T07:14:33.227Z | 2026-10-23T20:37:39.282Z
  web   |    3 | 2026-10-13T00:51:15.925Z | 2026-10-22T02:42:38.542Z
```

So the predicate finds 4,587 of his turns over the store's life and 0 in the
window. **The window and the control each hold 0 turns of ANY role and ANY
source**, and the newest turn in the store is **2026-10-23T21:44:37.039Z** --
5 h 27 m before the window opened. He was not talking to the robot, and the
control establishes he was not talking to it in the preceding 510.806 s
either, so the zero is the hour and not the outage.

### 8.2 ERROR runs: 0 in the window, 0 in the control

```sql
SELECT gate, session_id, state, COUNT(*) FROM runs
 WHERE ts >= '<W0>' AND ts < '<W1>' AND (state='ERROR' OR error IS NOT NULL)
 GROUP BY gate, session_id, state;                           -- window:  0
-- same over the control interval:                           -- control: 0
SELECT state, COUNT(*), MIN(ts), MAX(ts) FROM runs
 WHERE state='ERROR' OR error IS NOT NULL GROUP BY state;
  ERROR | 218 | 2026-09-06T07:14:45.840Z | 2026-10-22T16:13:33.109Z
```

218 ERROR runs over the store's life, 0 in either interval. **Zero runs of any
state** exist in either interval; the newest `runs` row is
2026-10-23T21:44:37.040Z.

### 8.3 `model_gateway` errors by tier: 5 in the window, 0 in the control

This is the whole measurable cost of the window. `model_gateway` rows hold
`json` as a **string** -- `json_type(json)` returns `text` on all 56 rows
since 02:00Z -- so it is unwrapped **once** with `json_extract(json,'$')`
before any path is read.

> **An instrument fault of this worker's, recorded because it returned a
> confident wrong answer rather than an error.** The first version of this
> query used `json(l.json)`, which re-wraps the string instead of decoding it.
> It returned `tier` NULL and `ttft_null` for **5 rows in the window and 5 in
> the control** -- and the control's 5 are rows with real sub-second `ttft_ms`
> values, so the query reported a nonexistent outage in the control. It was
> caught only because the control's answer was impossible. The discriminator
> is printed rather than described:
> ```sql
> SELECT json_extract(json_extract(json,'$'),'$.tier') tier_ok,
>        json_extract(json(json),'$.tier')             tier_broken
>   FROM ledger WHERE source='model_gateway' AND ts='2026-10-24T03:12:27.574Z';
>   a |            <- correct unwrap yields 'a'; the broken one yields NULL
> ```
> The key list with each member's type was then taken from the correctly
> unwrapped row, which is the first move on any surface like this:
> `ts method tier priority prefix_id deadline_s ttft_ms total_ms prompt_tokens
> cached_tokens completion_tokens reasoning_tokens finish_reason request_id
> system_sha error error_message tags periodic sealed_tail warm_pass
> warm_pass_limit warm_pass_state`.

With the unwrap right:

```sql
SELECT json_extract(json_extract(json,'$'),'$.tier') tier,
       COALESCE(json_extract(json_extract(json,'$'),'$.error'),'(no error key)') err,
       COUNT(*) n
  FROM ledger WHERE source='model_gateway'
   AND ts >= '2026-10-24T03:12:21.355Z' AND ts < '2026-10-24T03:20:52.161Z'
 GROUP BY tier, err;
  a | TierUnavailable | 5          <- THE WINDOW

-- the same query over the equal-length control:
  a | (no error key) | 4
  b | (no error key) | 1           <- THE CONTROL: 0 errors
```

The five are the 2-minute Tier A `warm` liveness probe firing into a stopped
engine at **03:12:27.574, 03:14:28.373, 03:16:28.716, 03:18:29.179 and
03:20:29.439Z**, each `TierUnavailable` with `ttft_ms` null and `total_ms`
0.954-2.203 ms -- a refused connect, not a slow one. The control's five probes
in the same length of time all succeeded (four Tier A, one Tier B), which is
what makes the window's five a reading rather than a hole.

### 8.4 The cost, in one line

**Five `TierUnavailable` Tier A warm probes against 0 in an equal-length
control; 0 of his turns and 0 ERROR runs on both sides, against 4,587 of his
turns and 218 ERROR runs in the store's life.** The window cost the robot
nothing a person could have noticed, and the only thing it cost was the
liveness probe telling the truth five times.

---

## 9. Is the next bulk write safe?

**Yes: a bulk NVMe write that evicts the PLE table does not put the engine's
next cold load anywhere near the barrier's bound, and no restart cycle is owed
to it -- but it is not free of consequence, because the ~0.65 GiB it drops is
re-faulted during the first inferences after the restart, which is a
turn-latency cost that this run did not measure and nobody has.**

---

## 10. Gates

**`pytest` IS NOT RUN, and must not be, and this is the reason.** No code path
changed in this landing: the diff is two files under `bench/270/` and two
under `docs/results/`. `bench/**/*.py` is **uncollected** -- `pyproject.toml`
sets `testpaths = ["tests"]` -- so a full suite here would run the same arms
over the same code as the last receipt and report its result as evidence about
this change, which it would not be. `make test`, `make test-orders`,
`make test-clock` and `tools/four_gates.sh` were likewise not run; the brief
forbids them and no path in this landing is in their subject.

**`make lint` MUST run and did**, because since 179 `personality.md` and every
brief or results file numbered 176+ are lint inputs, and this landing adds one
176+ results file (270) and amends another (265). Run **bare** from the
worktree with the two `uv` guards the worktree rule requires, `$?` captured:

```
cd /home/ryan/b270/wt
UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv UV_NO_SYNC=1 make lint
echo "exit=$?"
```

```
uv run ruff check .          All checks passed!
uv run tools/shadow_lint.py  664 files clean, from git ls-files (tracked only);
                               2 line(s) carry `# shadow-lint: ignore`
uv run tools/record_check.py 94 brief(s) and 84 results file(s) numbered 176+,
                               49 audit row(s), 37 mind/social knob(s),
                               45 section(s) in personality.md -- clean
exit=0
```

Run **after** both results files were complete, not before, so the two files
that are lint subjects were linted in the state they are committed in.

**And run TWICE, because the first run proved nothing about this landing.**
`tools/record_check.py`'s population is `git ls-files` and never a disk walk,
so an untracked file is never linted. The first run, with these files written
but unstaged, reported **83** results files numbered 176+ and passed -- a pass
over a population that did not contain results 270. After staging the five
paths by name, the second run reports **84** and passes, and that is the run
that covers this file. The denominator moving by one is the proof the subject
was in scope; without it the green would have been an empty instrument.

**`bench/270/ple_cache_state.py` is deliberately outside `ruff`'s population.**
`pyproject.toml:84` excludes `bench/` with the reason in the comment -- "the
measurement record: other tasks' scripts, frozen as they ran" -- and that is
the correct treatment for a script committed as it ran. It was **not** linted
by naming the path, which would override the exclude and amount to editing the
evidence to quiet a check.

**Size gate on what this landing adds:** the three files under `bench/270/` are
10,699 + 3,845 + 4,421 B, all far inside the 5 MB ceiling. (`find bench/ -size
+5M` does report older artefacts, from tasks 04 and 14, that predate the rule;
none is this landing's and none is touched here.)

---

## 11. What this does not establish

1. **THIS IS ONE LOAD.** n=1 against a population of 42. The eviction's effect
   on the start path is established as **"none measurable at n=1"**, not as
   "none". What makes n=1 worth anything here is that the prediction it
   confirmed was quantitative and written beforehand, and that the competing
   hypothesis predicted a value (~95-105 s) more than twice the observed one --
   a 58 s separation that a single sample can resolve, where a 3 s effect is
   not.
2. **It does not measure the moved cost.** The re-faulting of ~0.65 GiB during
   the first inferences after an eviction is **inferred** from two residency
   readings (130 pages at serve, 172,639 after ~4 h of serving) and is
   **unmeasured**. The warm-probe reading in 6.2 bounds the instrument, not
   the cost. **The cheapest read that would settle it, named here so it stops
   being a sentence and becomes a scheduled read:** `bench/270/ple_cache_state.py
   mincore <table>` at a handful of points after a restart -- say +1, +5, +15,
   +60 min and +4 h -- which costs nothing, faults nothing in, needs no outage
   and would give the re-warm curve directly. **This worker did not take it**,
   because the brief handed it no measurement on the engine, and it is OWED to
   `docs/rules/turn-latency-invariants.md` per CLAUDE.md.
3. **It does not touch 265's compile-cache attribution for boot 1.** 270 tested
   the table, not the compile cache. Boot 1's 53.867 s excess remains
   attributed to a cold `torch.compile` cache on the inference set out in 6.3
   and **not directly measured for that boot**. What would settle it: a boot
   with a provably cold compile cache (or the `N cached` / `N compilations`
   line this container's log does not carry for boot 1), which is a different
   brief and a different outage.
4. **It does not change the bound, and nothing here licenses changing it.**
   `max(P)` is still 584.464 s over n=42, `tries=872`, the applied bound
   877.23 s. 508.690 s did not become the new maximum.
5. **It does not establish anything about the weights.** The 98.57 GiB
   checkpoint was not touched, and 265 section 2.7 already established it
   cannot be resident on this box. The weight read (436.07 s tonight) is the
   term that dominates the total and no part of this run moved it.
6. **It carries no per-boot contention record**, the gap 265 section 2.8 named
   and this run did not close: `/proc/loadavg` and GPU memory utilisation were
   not sampled beside the start stamp, so "was the box loaded" is still not
   recorded per boot. The 1 Hz record holds `used`, `buff/cache` and
   `MemAvailable` only.
7. **The argv capture for this boot does not exist** (section 1), so a later
   question about this boot's exact flags has to be answered from
   `docker inspect` now rather than from a capture taken then.
8. **No row of `personality.md` moved**, and nothing here establishes that one
   should: section 12 asserts that the brain waits for its engine, and the wait
   bound is unchanged.

---

## 12. Artefacts, and the scratch read at close

| path | what | size |
|---|---|---|
| `bench/270/ple_cache_state.py` | the `mincore` / `fadvise` instrument; two subcommands so a read cannot evict; `evict` is a **dry run** printing path, size and residency unless `--commit` | 4,421 B |
| `bench/270/evicted_cold_load.sh` | the run, exactly as it ran | 3,845 B |
| `bench/270/1hz.tsv` | copy of the 1 Hz record; 249 lines = header + **248** samples; sha256 `6a3fdbfc...0e2a1a23` | 10,699 B |
| `~/bench-archive/270/1hz.tsv` | the live writer's original, same sha256 | 10,699 B |
| the run's whole log | the primary record, in the orchestrator's task output; quoted in sections 1, 1.1 and 3 | 3,005 B |

Both scripts are committed **as they ran** -- a script published unrun is a
claim, and these are the published commands rather than a description of
them. The 1 Hz record is copied under `bench/270/` because it is 10.7 KB,
well inside the 5 MB ceiling, and it is checked by size rather than assumed;
the archive copy stays at `~/bench-archive/270/` with its sha256.

**The 1 Hz record's shape**, since it is the only continuous instrument of the
load (**measured here** from the committed file): `buff/cache` climbs
19,830 -> **38,890** MB over the first six minutes as the weight read fills the
page cache, then collapses to 20,791 MB by the serve line as the engine's own
resident set grows to 95,945 MB and the cache is reclaimed. `MemAvailable`
falls 118,872 -> 28,600 MB. **It shows no step at the table's size and no
plateau in the post-worker-ready phase**, which is the same answer `mincore`
gives from the other side.

**Scratch, `du` at close**, as the brief asks. This worker's scratch is
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b270w`
(a per-agent directory, not a shared generic filename, and every file in it
begins `AGENT=b270w`):

```
du -ah /tmp/claude-1000/.../scratchpad/b270w        (AT CLOSE)
  4.0K  wr_serve.txt   the 86 ready/serve log lines of section 4.2
  4.0K  init.txt       the 43 `core.py:354] init engine` lines
   40K  265.orig       origin/main's copy of results 265, fetched with
                       `git show origin/main:...` to byte-compare the
                       amendment against it and prove 0 original lines
                       were removed or changed
   52K  (total)
```

**A FIGURE OF MY OWN, RE-READ AT THE MOMENT OF QUOTING IT.** This section first
carried **12K**, which was the honest reading when it was written and was stale
by the time it was committed: the final verification then wrote `265.orig` into
the same directory to run the deletion check, and the close reading is **52K**.
A `du` "at close" taken before the last step is not at close. Corrected in its
own commit rather than amended away, so the sequence stays visible.

**A CORRECTION OF THIS WORKER'S OWN DRAFT, left in rather than quietly fixed.**
This section first read "it sits on tmpfs, not on the engine's NVMe, so nothing
in it competed with the load". **That was false and unverified.** Checked:

```
df --output=source,target,fstype <path>
  /tmp/claude-1000/.../scratchpad/b270w   /dev/nvme0n1p2  /  ext4
  /home/ryan/.cache/vllm                  /dev/nvme0n1p2  /  ext4
  /home/ryan/b270/wt                      /dev/nvme0n1p2  /  ext4
```

The scratch is on **the same NVMe partition as the PLE table and the
worktree**. What is true is narrower and is what should have been written: it
holds **12 KB**, and both files in it were written **after** the window closed,
from `docker logs` reads, so it did not compete with the load for the device
under measurement. The claim that was wrong was about the filesystem; the
conclusion survives for a different and weaker reason.

Nothing in it is held work -- the record is in this commit, not in scratch.

# Task 194 stage 4 manifest — the engine-swap bracket on task 60's frozen suite

**Frozen 2026-10-16, on gx10-1, BEFORE any request is sent.** Task 60 §4 and
its own `MANIFEST.md` require an explicit ceiling written before execution;
task 69 wrote its own because it ran task 60's suite on a different engine
boot. Stage 4 runs it on **two different engines**, so it needs its own again.
This is that document.

**Nothing in `bench/60/gx10-1/` is modified.** Its corpus and hashes are the
control for a comparison across weeks. Stage 4's repairs are new files under
`bench/194/stage4/` that LOAD task 60's modules from their frozen location and
repair them from the outside, so every byte on the measurement path — the keep
rule, the counter scrape, the body construction, the oracles — is still task
60's own. `git diff --stat HEAD -- bench/60` is empty, and the fixture's
canonical SHA256 recomputes to its stored
`4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a`.

Every departure from task 60's freeze is declared in §4.

---

## 1. The engines under test

### Arm L1 and L2 — the engine we keep (the control, measured twice)

    container     qwen38-flash
    container id  5d9efa00382daecbc547973cdca67fcb6243266658e968f474b9f9aded772ff7
    image id      sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a
    started       2026-10-16T10:51:38.803506162Z   restarts 0
    entrypoint    .Path = vllm  (so State.Pid IS the API server)
    argv          42 tokens (.Args), incl. --gpu-memory-utilization 0.700,
                  --tool-call-parser qwen3_coder, --mamba-ssm-cache-dtype bfloat16,
                  --host 127.0.0.1 --port 18300.  NO --block-size token.
    endpoint      http://127.0.0.1:18300     model id  qwen3.8-flash-next
    attention blk 1,600 tokens   — from the boot log's `interface.py` line, and
                  independently from C4's GCD over task 60's own bench rows
    KV (today)    654,602 tokens, max concurrency 2.4971  (/metrics, 2026-10-16)

### Arm B1 — the candidate

    container     qwen38-standin-194c
    container id  a8169b83001c8841a30e2964a6f2467a7c99579c9568e05fb37d33d0592babdc
    image         eugr/spark-vllm-b12x@sha256:03a9565…
    image id      sha256:a7f76ae9f18c7701c9cde5f72c606393d9a21ca94dd8e53b27589935f64fcbe2
                  RepoTags = []  (absent from `docker images`)
    restart plcy  no       network  host       binds  5
    entrypoint    .Path = /opt/nvidia/nvidia_entrypoint.sh, .Config.Cmd[0] = vllm
                  — so State.Pid is a SHELL WRAPPER and the API server is a CHILD.
                  R2's binding check matches on the pid SUBTREE for this reason.
    argv          58 tokens (.Args), incl. --gpu-memory-utilization 0.676,
                  --tool-call-parser qwen3_xml, --mamba-ssm-cache-dtype float32,
                  --load-format b12x, --port 18300.  NO --speculative-config.
    engine build  v0.1.dev21830+g8244d1c44.d20261015  (194c-boot.log:46)
    attention blk 2,960 tokens forced (194c-boot.log:84, interface.py:1051,
                  "to ensure that attention page size is >= mamba page size";
                  :169 "kv lcm block sizes 2960").  Requested block_size 16.
    KV at boot    9.5 GiB, 596,603 tokens, max concurrency 2.28x (:115,:117)
    MTP           **OFF**.  speculative_config=None (194c-boot.log:46), by the
                  ruling at standin_create_c.sh:504 and migration checklist
                  item 6.  Brief 194's "ON for the bench" is superseded.
                  The MTP arm is stage 4b, later.

**September's figures are not controls for either arm.** The live engine's
image id is byte-for-byte the one results 69's manifest §1 records, but its
container is `5d9efa00…`, not 69's `ee687353b1c1…`. Same image, a different
boot — so KV capacity is a property of the boot. Results 60's
13.03 GiB / 1,013,724 tokens / 3.87x (2026-09-22) must not appear in stage 4's
comparison table; comparing it to the candidate's 596,603 gives −41 %, while
the honest same-day comparison is **654,602 → 596,603 = −8.9 %** in tokens and
**2.497 → 2.28 = −8.7 %** in concurrency, two figures that agree. L1 and L2
exist so this is measured inside the window rather than quoted.

### Why block 2,960 is not an intrinsic property of the candidate engine

Worth carrying into stage 5 rather than inferring later. The candidate sets
`--mamba-ssm-cache-dtype float32`; the live engine runs `bfloat16`. The
stand-in spec derives the consequence itself
(`bench/194/stage3/standin_create_c.sh:453-465`): the mamba page goes
1,634,304 B → 3,207,168 B (×1.962), and `attn_block = KA * cdiv(mamba_page,
KA * A)` (`interface.py:1040-1047`), "so DOUBLING the mamba page roughly
DOUBLES the block size". float32 is not optional for this build — the b12x GDN
prefill kernel raises `ValueError: state_dtype must be torch.float32`
unconditionally (`b12x/sequence/gdn_prefill/_impl.py:85-86`) and the b12x GDN
path cannot be avoided once `--linear-backend b12x` is set. So 2,960 follows
from the b12x backend via float32, and it is **not** a number that could be
tuned away while keeping b12x. Stated as the spec's derivation, which stage 4
does not re-derive and does not test.

---

## 2. Ceilings — stage 4's own, written before execution

    generation ceiling   452 POSTs  (3 arms x 144 + 20 margin)
    pre-arm ceiling      1 generation POST per arm (the tool-call smoke test)
    time, per arm        1,900 s window child ceiling; the harness's own
                         internal ceiling is 1,800 s (run.py:67)
    time, whole window   declared per invocation on window.py --ceiling-s
    per request          60 s read, 3 s connect (the harness's own, run.py:148)
    retries              NONE, anywhere (the harness's own)
    GPU sampler          ceiling REQUIRED, no default (gpu_sampler.py)

**These ceilings are stage 4's own.** Task 60's ceiling (317 generation POSTs,
of which about 301 are consumed, `bench/60/gx10-1/MANIFEST.md:90-91`) is NOT
drawn on and is not extended by this document, exactly as task 69 declared its
own 160 (`bench/69/gx10-1/manifest.md:48-56`).

The harness additionally aborts on its own memory floor — `MemAvailable` below
4 GiB, or `MemFree` below 2.5 GiB with `MemAvailable` below 11 GiB
(`run.py:43`). That floor is kept as the harness implements it, and
`window.py` reads it BEFORE stopping any producer so the window refuses rather
than aborting mid-row.

---

## 3. The load exclusion rule

Kept exactly as `bench/60/gx10-1/suite.py` implements it, and not
reimplemented: stage 4 imports `suite` and `run` rather than copying them, so
there is no second copy to drift.

**The keep rule** (`suite.py:97`): a row is kept only when the per-request
deltas of the engine's own counters are each **exactly 1** —

    vllm:request_queue_time_seconds_count      delta == 1
    vllm:request_prefill_time_seconds_count    delta == 1
    vllm:request_inference_time_seconds_count  delta == 1
    vllm:request_success_total                 delta == 1

with the settle loop at `run.py:129-132`; a missing counter is a hard abort
(`run.py:80`), never a silent zero. **All nine counters are present on the
live engine, measured 9/9 by `prearm.py` stage 2, 2026-10-16.**

**The five further detectors**, all retained:

1. abort if `running` or `waiting` is non-zero at admission (`run.py:120`)
2. exclude if `running` or `waiting` is non-zero at completion (`run.py:136`)
3. exclude on any `num_preemptions_total` delta (`run.py:137`)
4. exclude when the `generation_tokens_total` delta disagrees with the
   reported `completion_tokens` (`run.py:139`)
5. exclude when the `prompt_tokens_total` delta disagrees with the reported
   `prompt_tokens` (`run.py:140`)

---

## 4. Declared deviations from task 60's freeze

Task 60's fixture, request shape, decoding, cache preparation, quality rubric
and blinded-review definition are **unchanged**. The departures are:

1. **R1 — `suite.py:62`'s factory is supplied from outside.**
   `GatewayConfig.default()` was DELETED by task 147 B.2
   (`brain/src/brain/gateway/types.py:86-92`), so the suite raises
   `AttributeError` on its first body and the harness does not run today
   (reproduced: the raise is at `suite.py:62`). `bench/194/stage4/task60.py`
   replaces the name `GatewayConfig` **in task 60's `suite` module namespace
   only** with a two-field stand-in spelling out
   `TierConfig(base_url='http://127.0.0.1:18300',
   served_model_name='qwen3.8-flash-next')`. It does NOT re-add `default()` to
   `brain.gateway.types.GatewayConfig`, and `task60.assert_147_intact()` is
   the live control that 147 B.2's removal is still in force — it raises if the
   factory ever comes back, so the shim cannot silently shadow the real thing.
   **Proof that this changes nothing: all 90 frozen bodies rebuild
   byte-identical against `freeze.json` — 90 of 90, MISMATCH 0**
   (`rebuild_bodies.py`, which asserts each frozen row's METADATA at its loop
   position before comparing any hash, because the design agent's first
   attempt reported 18/90 from its own label bug and a "the suite drifted in
   72 places" headline was one publish away).

2. **R2 — the container under test is NAMED, and proven to be the one
   answering.** `run.py:18` hardcodes `docker inspect qwen38-flash` and
   `run.py:23` greps that container's logs. On the candidate arm
   `qwen38-flash` is stopped and the stand-in answers 18300, so `identity()`
   returns the stopped container at exit 0, `serve()` returns the LIVE
   engine's serve stamp as the candidate's, `/v1/models` 200s because the
   stand-in is listening, and `run.py:118`'s boot-identity guard compares the
   stopped container to itself and never fires — the arm completes and writes
   an `identity.json` naming the wrong engine.
   `bench/194/stage4/run_arm.py` takes a **REQUIRED `--container`** with no
   default and threads it into `run.identity`; `engine_identity.identity_of`
   asserts `State.Running is True`; and `engine_identity.assert_serving`
   requires `/metrics`'s `process_start_time_seconds` on the port under test
   to match the start time of `State.Pid` **or of a descendant**, read from
   `/proc/<pid>/stat` field 22 against `/proc/stat btime`. The subtree form is
   not a convenience: the candidate's entrypoint is a shell wrapper (§1), so a
   root-pid-only check would have aborted the candidate arm on a healthy
   engine. `serve()` itself is task 60's unchanged bytes and is correct once
   `identity()` names the right container.
   The binding is asserted once before the arm and once after it, both
   recorded; it is not re-asserted per row, which costs no HTTP in the request
   path.

3. **R4 — task 60's `window.py`/`swap.py` are not used.** `swap.py:90` asserts
   `git diff <tests-receipt source> HEAD -- brain tests pyproject.toml uv.lock`
   is empty; the receipt's source is `756f9f7e` (2026-09-23) and that diff
   today is hundreds of files. `window.py` carries the same receipt and
   clean-tree gates (`:52-58`), requires that it be running inside
   `hexapod-task60-window.service` with an `INVOCATION_ID` (`:49`, i.e.
   `systemd-run`), compares installed unit files byte-for-byte against
   `deploy/` (`:66`), and hardcodes task 60's own `run.py`/`isolated.py`
   invocations (`:76`). `swap.py` is additionally hardwired to the d9d10
   container pair (`:7-8`), to `boot_actor.py` (`:39`) and to `systemd-run`.
   Stage 4 writes `bench/194/stage4/window.py` instead. What it keeps from
   task 60's: saved original unit states, restore in `finally`, aggregated
   restore failures, a state read-back after every unit action, and
   terminate/reap of the child before restoration. What it drops, and this is
   the deviation: the tests-receipt gate, the `systemd-run` supervision, and
   the unit-file byte-equality check. It adds a `--plan` mode and a
   `--self-test` mode that exercise the ceilings and the terminal states
   without touching a producer.

4. **A non-MTP candidate arm.** §1. The card's headline feature is not under
   test and every cell must be labelled `MTP off`.

5. **An announced producer hold.** `brain.service` and `perception.service`
   are stopped for each arm's length and restored after, with both states read
   back. Without it the arm aborts on its first row (`run.py:120` refuses
   admission with any request in flight). **The robot is down for the length
   of the window and Ryan is told before it starts.**
   A consequence, stated because the brief asked for a figure that cannot
   exist: with the brain stopped it writes no `runs` rows, so the
   `TierUnavailable` count is **zero by construction on every arm**, candidate
   and control alike. It is not an instrument here. The honest cost unit is
   held minutes against the measured arrival rate for those hours.

6. **The 172 social-bid item is descoped to an engine-direct substitute.**
   172's shape is a property of the brain's sealed, aligned prefix, and
   reaching it on the candidate needs a brain re-pinned to 2,960 —
   `BRAIN_PREFIX_BLOCK` is a `~/.config/hexapod/brain.env` line and writes
   there are REFUSED on gx10-1. Worse, `engine_boot.read_boot` is keyed to the
   container NAME (`BRAIN_ENGINE_CONTAINER=qwen38-flash`), so with the
   candidate serving 18300 the brain would read the STOPPED container and
   report `block = 1600, block_agrees = True` while the serving engine is at
   2,960 — a blind instrument reading green. The production-path reading is
   owed to stage 5. C4 (§7) measures the engine's cache granularity instead,
   and the results must say that is what it is.

7. **The fixture is single-sourced, not copied.** `run.py`'s `HERE` stays
   `bench/60/gx10-1`, so `fixture.json` and `freeze.json` are read from the
   frozen location and there is no second copy of the control corpus.
   Consequence: `run.py:59`'s `harness_hashes` globs task 60's files and does
   NOT see stage 4's. `run_arm.py` therefore also writes `stage4.json` with
   the sha256 of every stage-4 file, both revisions (§8) and the binding
   evidence, before the arm and again after it.

8. **`brain` is imported from the LIVE checkout, not from the bench
   worktree.** `brain` is an editable install pointed at
   `/home/ryan/Repos/Hexapod/brain/src`, so `_body` comes from the live
   checkout no matter which worktree the bench code is read from. That is the
   right code to bench — it is what `brain.service` imports — and the wrong
   thing to leave unrecorded, because the two differ: the bench code is at
   `1675dbfc` and the live checkout at `099f3b1e`, 38 commits apart on
   2026-10-16. `run.py:59`'s own `source` field is the BENCH revision only.
   Both are recorded in `stage4.json`.

9. **No CPU is sampled** (task 69 §6, unchanged), and a GPU/thermal sampler is
   ADDED (§7).

---

## 5. The escalation rule — fixed in text, before L1 runs

Computed per case on `first_content_ms` over kept rows (`first_any_ms` for the
`tool` case, which has no content):

> Let `D = |median(L2) − median(L1)|` and
> `E = |median(B1) − mean(median(L1), median(L2))|`.
>
> **If `D < 0.5 · E`** on the cases that carry the headline, the bracket is
> tight and **depth 1 is the whole experiment**.
>
> **If `D ≥ 0.5 · E` on any headline case**, the candidate delta on that case
> is **NOT REPORTABLE**. The finding is "drift exceeded the effect", and the
> decision is either to escalate to depth 2 (`L1,B1,L2,B2,L3`) in a second
> announced window, or to report that case as **undecided**.

**Neither branch is chosen after seeing the numbers.** This paragraph is
frozen in this file before the first request of L1 is sent, and the file is
committed before the window opens.

---

## 6. The reporting rule — L1 and L2 are never merged into a mean alone

L1 is measured on a page cache the live engine has warmed since its
10:51:38Z start. B1 and L2 are measured after the candidate's 18 GiB image and
95 GiB checkpoint have been through the cache. Results 194 S2.1 measured this
eviction directly across the stage-2 pull — the resident set went
21.42 GiB → 9.29 GiB and the 26.82 GiB PLE packed table went
265,337 → 5,310 pages, −98.0 %.

So the expected ordering of page-cache warmth is **L1 > L2**, which inflates
L2, inflates `mean(L1,L2)`, and therefore **understates the candidate's
deficit — a bias in the candidate's favour**. Two consequences, both binding:

1. **L1 and L2 are always reported separately, never only as a mean.** The
   headline comparison is **`B1 vs L1`**, with **`B1 vs L2`** as the opposite
   bound.
2. The magnitude is bounded by measurement, not argument:
   `bench/194/stage2/pagecache_mincore.py` is run before L1, before B1 and
   before L2, and the three readings are published.

---

## 7. The instruments

### C4 — the block-size signature, at zero request cost (`block_gcd.py`)

GCD of the non-zero `cached_tokens` over **each arm's own `rows.json`**.

    live control, measured 2026-10-16 on task 60's retained bench rows:
      baseline/rows.json  144 rows, 142 non-zero, 2 measured-zero, 0 absent,
                          5 distinct, GCD 1600, 0 violations of %1600
      current/rows.json   144 rows, 142 non-zero, 2 measured-zero, 0 absent,
                          2 distinct, GCD 1600, 0 violations of %1600

**Prediction for B1, falsifiable, fixed here:** GCD **2960**, every non-zero
value `% 2960 == 0`. **1600 means the engine is not using the block it
printed.** 16 or 4 means the prefix-hash granularity is not the attention
block and the whole prefix-alignment story changes.

Why the BENCH rows and not the production table: the design doc cites the
production `runs` census (GCD 1600) as the live control, but that is
confounded as a block reading — the brain pads its sealed prefix to
`BRAIN_PREFIX_BLOCK`, pinned to **1600** by env (`/health`:
`prefix_block = {tokens: 1600, source: "env"}`), so multiples of 1600 there may
be the brain's padding rather than the engine's allocation unit. The bench
bodies have no brain in the path at all. The production census is reported
beside the bench rows, never instead of them, and with its denominator: over
the last 7 days it is **368 non-zero, 12 measured-zero and 1,067
absent/NULL** (measured 2026-10-16T18:2xZ) — 73.7 % of the rows carry no
`cached_tokens` at all, which a bare "n=368 non-zero" hides.

### The GPU/thermal witness (`gpu_sampler.py`)

The pool is unified and no CPU or memory instrument on this box sees GPU clock
throttle; `nvidia-smi --query-gpu=memory.total,memory.used,memory.free`
returns `[N/A], [N/A], [N/A]` here. Without a GPU witness, "the box got hot
between L1 and L2" is a live alternative explanation the bracket detects but
cannot name.

**The field name in brief 194 stage 4 and in the design doc's §3-C3 is invalid
on this box.** `clocks.throttle_reasons.active` is rejected —
`Field "clocks.throttle_reasons.active" is not a valid field to query.` The
valid spellings are `clocks_throttle_reasons.active` and
`clocks_event_reasons.active`, with an underscore after `clocks`. This was not
a typo with a small cost: **nvidia-smi fails the WHOLE query if any one field
is invalid**, so the brief's four-field query returns the error line and NO
DATA AT ALL, and a sampler built to it would have run for the length of the
arm and recorded nothing, at exit 0. `gpu_sampler.py` therefore validates
every field INDIVIDUALLY before taking a single sample and refuses to start if
any is unsupported, naming it (exit 5).

Fields sampled, all 11 verified supported on this box (driver 580.173.02,
NVIDIA GB10): `clocks.sm`, `clocks.gr`, `clocks_throttle_reasons.active`,
`temperature.gpu`, `power.draw`, `utilization.gpu`, and the five
`clocks_event_reasons_counters.*` (`sw_power_cap`, `sw_thermal_slowdown`,
`hw_thermal_slowdown`, `hw_power_brake_slowdown`, `sync_boost`). The counters
are the better instrument of the two kinds: a DELTA over the arm catches
throttling that happened between point samples. At idle,
`sw_power_cap` read a constant 319,101,323 µs across three samples over 4 s
while clocks swung 2,502 → 2,411 MHz, so a non-zero delta during an arm is
attributable to the arm.

Coverage: the sampler prints a coverage line at exit — samples, span,
achieved Hz, expected at the interval, shortfall, mean/max/min gap, failures,
and per-field N/A counts — and **zero samples exits 4 and says EMPTY, not
zero**; an `[N/A]` field read is recorded as null with an `na` count, never as
0. Measured on an 8 s self-test: **8 samples / 8.0 s = 1.0 Hz, shortfall 0,
max gap 1.0005 s, no field N/A.** For comparison, the existing `load.json`
sampler inside `run.py:37-39` is ~0.95 Hz (339 samples / 355.132 s, task 69
manifest §6) with six one-token warms unsampled — "empty, not zero", and that
wording is kept.

### The within-arm anchor — the suite already has it

No new reference prompt is added, and adding one would be worse: it would not
be frozen, not hashed into `freeze.json`, and would consume POSTs from the
ceiling. Of the 144 rows, **96 are one-token warms** (`kind='warm'`, counted
from both retained `rows.json`; the full census is
`quality 9, warm 96, budget 24, warm_probe 12, generated 3`), each a
`copy.deepcopy` of its arm's body with `max_tokens=1` (`run.py:162,173`),
spread across the arm's whole span. Read off them: IQR of `total_ms` over the
96 warms (intra-arm noise); median of the first 32 warms against the last 32
(intra-arm drift, at n=32 per side rather than n=1); and `cache_trajectory`
(`run.py:187`) per pair as a cache-state check, not a timing check.

### The pre-arm ladder (`prearm.py`)

Ordered by information per second, each stage gating the next, so a
fundamentally wrong engine is found in ~20 s of a window that cost 10.4 min of
boot to open. Stage 0 **must be taken before the producer hold**, because
`brain.service` is stopped for every arm and `/health` is then gone.

    stage 0  the LIVE REGISTRY's tool count and names   [brain up; pre-hold]
    stage 1  GET /v1/models
    stage 2  /metrics: cache_config_info, process_start, 9/9 keep-rule counters
    stage 3  POST /tokenize — the token ID ARRAY, not the count
    stage 4  the enable_thinking delta, two forms
    stage 5  ONE /v1/chat/completions, request AND response body SAVED

**The tool count is 10, and it is not 9 and not a grep.** The live registry
reports `tools.count = 10` and `prefix_tools = 10`, names `briefing_read,
camera, deep_think, enrol_face, mark_moment, note_curiosity, remember_fact,
rest, web_fetch, web_search`, families `briefing, camera, deep_think,
enrolment, memory, rest, web`. The tenth is **`briefing_read`**
(`brain/src/brain/integrations/briefing.py:1103`), an INTEGRATION family that
`brain/src/brain/tools/families.py:36` "registers and withdraws on" a
condition — so the count is not stable over time, and a grep of
`brain/src/brain/tools/` finds 9 because the tenth is not there. Nor can the
specs be rebuilt offline: `build_core_families` is pure and safe to call, but
its `_BUILDERS` map has five families and no `rest` (`families.py:57-67`) and
`briefing` is not a core family, so an offline build yields **8 of 10** and
undercounts in exactly the way the grep does.
`/health` carries the NAMES, not the JSON specs, and no brain route exposes
the specs. **Therefore stages 3 and 5 use task 60's own frozen `TOOL` spec**
(`fixture.json`, `suite.py:13`) — the spec the 144-row arm actually sends, so
the gate is predictive of the arm it gates — and the production-shaped 10-tool
head is recorded as a COUNT only, with the production-shape token measurement
owed to stage 5 of task 194.

**The enable_thinking delta is a FUNCTION of `add_generation_prompt`, not a
flat +38.** Brief 194 and the design doc's §4.4 both say "exactly +38 both
times", citing `26→64` (system + empty user, `add_generation_prompt=False`)
and `34→70` (system + "hello", `add_generation_prompt=True`). The second is
wrong. Measured on the live engine 2026-10-16 over a 16-cell matrix — two
system lengths × two user contents × `add_generation_prompt` False/True ×
tools present/absent:

    add_generation_prompt=False    delta  +38    8 of 8 cells, no exceptions
    add_generation_prompt=True     delta  +36    8 of 8 cells, no exceptions

invariant across system length, user content and the presence of tools. So
`+38` is the predicate for the `add_generation_prompt=False` form ONLY — and
that is the form the brain's own counter sends
(`brain/src/brain/context/tokenizer.py`'s `_body` hardcodes
`add_generation_prompt: False`), which is why +38 is the production-relevant
figure. This matters beyond pedantry: the brief's rule is "any other non-zero
means a different preamble that moves the seal", so a `+36` read off an
`add_generation_prompt=True` probe would have been scored as a CANDIDATE
FAILURE and aborted the window. `prearm.py` asserts the per-form expectation.

**`vllm:cache_config_info`'s `block_size` is NOT the attention block.** It
reads **4** on the live engine (`block_size="4"`, `mamba_block_size="16"`,
`_block_size_resolved="True"`, `user_specified_block_size="False"`, measured
2026-10-16) while that engine's measured bench-row cache granularity is
**1,600**. The design doc's ordered commands grep this field at S0.1 and S4.5
to read the block; it must not be used for that. The block comes from the boot
log's `interface.py` line or from C4's GCD. `prearm.py` prints the warning
beside the field.

**The /tokenize parity prediction:** the candidate must return the IDENTICAL
token id array, because all five tokenizer and template files
(`tokenizer.json`, `tokenizer_config.json`, `vocab.json`, `merges.txt`,
`chat_template.jinja`) are byte-identical between the two checkpoints (results
194 §5). A difference is the ENGINE's template handling, not the template. The
live arrays are banked in `bench/194/stage4/prearm-live-bank.json`
(39 ids no-tools, 304 ids with task 60's frozen tool; taken 2026-10-16).

**The tool-call smoke test, and the gap it fills.** Live uses
`--tool-call-parser qwen3_coder`, the candidate `qwen3_xml`. They were aliases
in vLLM 0.28.0 but the candidate runs `v0.1.dev21830+g8244d1c44.d20261015` and
registers them at different lines (`standin_create_c.sh:549`), so **do not
assume they are aliases on this build**. PASS = a parsed
`choices[0].message.tool_calls` with the right `function.name` and
strict-JSON-parseable `arguments`. FAIL = raw XML in `.content`, and then
`qwen3_coder` is the one-token fallback (`standin_create_c.sh:552-554`). The
194c window did serve one `POST /v1/chat/completions 200` at 10:51:06.947Z
(`194c-boot.log:213`) but ran without `--enable-log-requests` and kept no
body, so **whether `qwen3_xml` parsed is established by no artefact**.
`prearm.py` stage 5 writes both the request and the response body to named
files before raising on status, so the artefact exists this time. Stage 5 is
gated behind an explicit `--allow-generation`.

---

## 8. What a green stage 4 does and does not license

A green stage 4 licenses exactly one thing: proceeding to stage 5's cutover as
a reviewed change, with the latency and objective-regression question answered
on this suite, for this non-MTP boot, on these two engine boots.

It does **not** license:

1. **Anything about MTP.** The arm that served had `speculative_config=None`.
2. **Attribution to block size 2,960.** B1 − L differs by image, checkpoint,
   quantisation, kernels, KV dtype path, parser, compilation config, mamba ssm
   dtype and block size at once. C4 establishes 2,960's *signature* in the
   cache's granularity; it does not apportion the latency delta.
3. **Any p95, audio latency, or production request-1 claim.** Task 60's own
   limits carry forward verbatim: single complete requests, no `attach`, no
   `eos`, no TTS, no microphone; the clause mark uses the default floor 0
   rather than the live 2.0 s opening floor; `first_clause_ms` exists on 3 rows
   of 144. Warm and cold rows are never pooled into one headline.
4. **Any concurrency or throughput claim.** The workload is serial and
   `max-num-seqs` is 4 on both.
5. **Anything about the robot's own turns, the social bid under a re-pinned
   brain, or the inner life.** The producers are held for every arm; no
   request goes through the voice path. §4.6.
6. **Coherence.** Ryan's blinded read is the decision and the suite cannot
   substitute for it; two three-turn conversations do not establish broad
   personality fidelity. **Stage 4 is not green until he has read it.**
7. **Moving `GMU_BASELINES`.** Results 194 S3.1's ruling stands.

**And one gate a green stage 4 cannot open by itself.** Stage 5 requires
`BRAIN_PREFIX_BLOCK` re-resolved to the serving engine's printed block and
`BRAIN_HISTORY_MAX_BLOCKS` re-read against it (migration checklist item 5:
"`BRAIN_PREFIX_BLOCK` is REQUIRED (2026-09-25) and a swap that forgets it is a
brain that will not start"). Both are `~/.config/hexapod/brain.env` lines and
**writes to `brain.env` are refused on gx10-1**, so stage 5 is gated on Ryan
regardless of stage 4's colour.

Do **not** compute `BRAIN_HISTORY_MAX_BLOCKS` as `25600 / 2960`. Under the
`per_turn` layout that knob counts TURNS, not blocks of transcript
(`deploy/brain.env.example:936-937`); the template ships 16 and the **live
brain reports `history.max_blocks = 8`** (measured 2026-10-16), so the
template is not the live value either. The re-resolution is a measurement
against the new block, not a division.

---

## 9. The files

    bench/194/stage4/task60.py            loads task 60's frozen modules; R1
    bench/194/stage4/engine_identity.py   R2, plus its own reverse-apply probe
    bench/194/stage4/run_arm.py           one arm; the only generation entry point
    bench/194/stage4/rebuild_bodies.py    R1's proof: 90/90 byte-identical
    bench/194/stage4/window.py            R4: the thin hold; --plan, --self-test
    bench/194/stage4/gpu_sampler.py       the 1 Hz GPU witness with coverage
    bench/194/stage4/block_gcd.py         C4
    bench/194/stage4/prearm.py            the pre-arm ladder
    bench/194/stage4/prearm-live-bank.json  the live control, 2026-10-16
    bench/194/stage4/manifest.md          this file

Large artefacts (the 1 Hz records) go to `~/bench-archive/194/stage4/` with
their sha256 and path recorded in the results file; nothing over 5 MB under
`bench/`.

# Task 69: the performance baseline on the engine we keep

Brief: `docs/tasks/69-performance-baseline.md`. Box: gx10-1. Protocol:
`bench/69/gx10-1/manifest.md`, frozen 2026-09-23 02:1xZ before any request was
sent; it binds this file and every departure from task 60's freeze is declared
there. Raw under `bench/69/gx10-1/`.

Every number below is recomputed from the retained artefacts by
`bench/69/gx10-1/analysis/load-join.py`, whose whole output is kept beside it as
`analysis/load-join.txt`. That script sends no request and changes no timing; it
is the post-hoc join the manifest §6 permits. Written 2026-09-23 02:45Z
(`date -u`, this box).

**This file gives the numbers and what they could not measure. The reading is
Part C, and Part C is Ryan's.**

---

## Part B.1 — the table

### What was run

One arm, because there is no second engine to compare against and the brief
forbids a cross-runtime comparison (manifest §4.2).

    container     qwen38-flash
    container id  ee687353b1c15b6de6a53393279300dbedabf3179b60e518fb083701b80e6f31
    image         vllm/vllm-openai:qwen38-flash-next
    image id      sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a
    started       2026-09-23T01:43:07.271874021Z
    SERVE line    2026-09-23T01:53:06.025521514Z
    restarts      0
    endpoint      http://127.0.0.1:18300     model id  qwen3.8-flash-next
    checkpoint    local-inference-lab/Qwen3.8-Flash-Next-NVFP4 @7c4f1bc1
    block         1,600 tokens          KV  14.1 GiB / 1,097,065 tokens
    argv          suite/identity.json (39 tokens), carrying --mm-processor-cache-gb 0

The argv, image id, container id, `RestartCount` and the SERVE stamp are read
back verbatim in `bench/69/gx10-1/suite/identity.json` and again in
`original-units.json`. This boot differs from the previous one by exactly one
flag, `--mm-processor-cache-gb 0` (D9, task 68).

**Block 1,600 is corroborated by the rows themselves**, not only by the boot
line. The six distinct `cached_tokens` values across all 144 rows are `[0, 9600,
12800, 16000, 17600, 19200]` — every one an exact multiple of 1,600, that is
`[0, 6, 8, 10, 11, 12]` whole blocks, and no value in between
(`load-join.py`, "block 1,600, corroborated by the rows themselves").

**The producer hold.** `brain.service` and `perception.service` were stopped
through their units for the run's length and restored after, both states read
back into `original-units.json` (both `active` before). `brain_started` is back
in the ledger at 2026-09-23T02:31:56.320Z:

    SELECT ts FROM ledger WHERE source='gateway'
      AND json_extract(json,'$.event')='brain_started' ORDER BY id DESC LIMIT 1;

The gate receipt taken at 02:25:44.281078Z passed on all three clauses: no
`PENDING`/`STREAMING` run (`current` empty), zero engine-side `ERROR` runs since
the SERVE line (`errors` 0), and `/v1/models` answering 200 — both queries are
written into the receipt itself.

**Ceilings.** The suite sent 144 generation POSTs, the integration pass 6, so
150 against manifest §2's ceiling of 160 and 90 minutes. The suite's own rows
span 02:25:50.606783Z to 02:31:44.122115Z, 353.515 s. The harness carries its
own 144-POST abort at `bench/60/gx10-1/run.py:120`, inside the manifest's 160.

### A correction the brief's reader needs

**The brief's "results 55 D7" does not exist.** `docs/results/55-exl3-swap.md`
has no D7 section — its Part D runs D.1 to D.5. The artefact is
`bench/55/gx10-1/D7-turn-legs-old-vs-arm2.txt`, and the leg names used in the
table below are the D7 prose in `docs/HANDOFF-PLANNING-SESSION.md`, entry
**2026-09-21 06:48Z** ("THE PER-LEG READ"). That entry was at line 121 when the
brief was written; the handoff grows at the top, and on 2026-09-23 02:4xZ it is
at line 147. The names are quoted from it, not from the bench artefact's column
names.

### The table

Each cell reads **p50 (worst; kept/attempted)**, results 56's format. For
latencies the worst is the maximum; for rates it is the minimum. `n` is written
kept/attempted, where "kept" means the row survived the keep rule of manifest §3
and "attempted" is every row of that population the suite sent.

There is one data column because there is one engine.

**Every row in this table is `[strict]`.** Results 56 needed a second,
`[load-annotated]` table because production perception never paused and every
decode window absorbed at least one describe. Under this run's producer hold
that did not happen: **all 144 rows have `before.running`, `before.waiting`,
`after.running` and `after.waiting` at exactly 0.0, and zero rows carry a
`num_preemptions_total` delta**, so no row needed annotating instead of keeping.
No row here is `[load-annotated]`, and the absence of that tag is a result, not
an omission.

#### The turn chain, leg by leg (D7's names)

| leg | this engine | load |
|---|---|---|
| eos→final (STT, gx10-2) | **NOT PRODUCED** — no microphone and no STT; gx10-2 is not called | — |
| pending→first token (request 1 TTFT, this engine's prefill) | **produced, labelled** — see the five rows below | — |
| first token→attach (the hold) | **NOT PRODUCED** — `attach` is "the moment a driven socket took the reply" (`brain/src/brain/gateway_voice/marks.py:88`); the suite opens no voice socket | — |
| attach→first_clause (tokens arriving, decode) | **NOT PRODUCED** — attach is missing, so the leg has no left edge | — |
| *substitute:* first token→first clause | **692.9 (1,229.6; 3/144)** — two honesty notes below | 17.39 GiB; 0.00; 0/0 |
| first_clause→first_audio (TTS, gx10-2) | **NOT PRODUCED** — TTS runs on gx10-2 and is not called | — |
| first_audio→first_heard (playback) | **NOT PRODUCED** — the Pi's own frame, not in scope | — |
| eos→first heard (the whole chain) | **NOT PRODUCED** — four of its six legs are missing | — |

#### pending→first token, measured [strict]

The instrument is the 96 one-token warm rows (`kind == "warm"`,
`completion_tokens == 1`, `finish == "length"`, marked `expected_probe_cap`):
their `first_any_ms` is a prefill plus one decode step and nothing else. They
arrive in three prefix bands whose separations are exactly one and exactly four
blocks of 1,600.

| row | this engine (ms) | load |
|---|---|---|
| pending→first token, 1,375 uncached [strict] | 868.3 (882.4; 30/30) | 17.37 GiB; 0.00; 0/0 |
| pending→first token, 2,975 uncached [strict] | 1,663.1 (1,684.4; 30/30) | 17.36 GiB; 0.00; 0/0 |
| pending→first token, 9,375 uncached [strict] | 4,653.9 (4,878.7; 36/36) | 17.32 GiB; 0.00; 0/0 |
| pending→first token, 18,964 uncached, cold (row 1) [strict] | 9,209.1 (9,209.1; 1/1) | 17.43 GiB; 0.00; 0/0 |
| pending→first token, 19,231 uncached, cold (row 8) [strict] | 9,466.6 (9,466.6; 1/1) | 17.39 GiB; 0.00; 0/0 |

#### a single completion's TTFT, by row kind [strict]

**These are single complete requests, not the production two-request path**, so
each is one completion's TTFT and **not production request 1's**. The label is
the manifest's (§5) and it is carried here rather than dropped.

| row | this engine (ms) | load |
|---|---|---|
| single completion TTFT, quality rows (uncached 103–19,231) [strict] | 1,109.8 (9,466.6; 9/9) | 17.33 GiB; 0.00; 0/0 |
| single completion TTFT, budget rows (uncached 1,375–1,378) [strict] | 875.6 (913.4; 24/24) | 17.38 GiB; 0.00; 0/0 |
| single completion TTFT, warm-probe rows (uncached 1,374–2,974) [strict] | 1,271.8 (1,681.6; 12/12) | 17.47 GiB; 0.00; 0/0 |
| single completion TTFT, generated rows (uncached 1,442–9,358) [strict] | 1,674.9 (4,661.5; 3/3) | 17.52 GiB; 0.00; 0/0 |

The quality row's spread is the population, not the engine: its nine rows run
from 103 uncached tokens to 19,231, so its p50 and its worst are answering
different questions. It is reported whole because the suite sent it whole.

#### the engine's other legs [strict]

| row | this engine | load |
|---|---|---|
| decode tok/s, completions ≥ 8 tokens [strict] | 25.47 (23.91; 48/48) | 17.32 GiB; 0.00; 0/0 |
| total_ms, quality rows [strict] | 1,741.9 (10,384.1; 9/9) | 17.33 GiB; 0.00; 0/0 |
| total_ms, budget rows [strict] | 1,357.2 (1,423.7; 24/24) | 17.38 GiB; 0.00; 0/0 |
| total_ms, warm-probe rows [strict] | 2,220.4 (2,553.2; 12/12) | 17.47 GiB; 0.00; 0/0 |
| total_ms, generated rows [strict] | 2,431.8 (5,260.4; 3/3) | 17.52 GiB; 0.00; 0/0 |
| block (boot line; corroborated by every row's `cached_tokens`) | 1,600; 1,600 | — |
| KV pool (boot line) | 14.1 GiB / 1,097,065 tokens | — |
| **rows excluded by the keep rule** | **none — 0 of 144** | — |

The keep-rule row is the one results 56 gave a dedicated line to, and here it is
empty. Recomputed rather than taken from the harness's own verdict:

    rows with queue/prefill/inference/success deltas each exactly 1: 144/144
    rows with a non-empty exclusions list: 0
    rows with non-zero before.running / before.waiting: 0
    rows with non-zero after.running / after.waiting: 0
    rows with a num_preemptions_total delta: 0

All five of manifest §3's further detectors are therefore silent, and the four
counter deltas are each exactly 1 on every row of the run.

### The prefill leg is a rate, and the rate is measurable here

D7's own finding was that "THE PREFILL LEG IS A RATE, NOT A VOLUME". On this
engine the three one-token bands give the rate directly, and the bands are
separated by whole blocks:

    1,375 -> 2,975 uncached: +1,600 tokens in +794.8 ms  = 2,013 tok/s  (1.000 blocks)
    2,975 -> 9,375 uncached: +6,400 tokens in +2,990.8 ms = 2,140 tok/s  (4.000 blocks)

    least squares over those three medians:
      TTFT_ms = 237.9 + 0.47152 x uncached   -> 2,121 tok/s, fixed cost 237.9 ms

**That fit was checked against rows held out of it.** The two fully cold rows
(rows 1 and 8, `cached_tokens == 0`) are not in the fit and sit at 18,964 and
19,231 uncached, twice the largest band:

    row 1  uncached 18,964: actual 9,209.1 ms, predicted 9,179.7 ms, ratio 1.003
    row 8  uncached 19,231: actual 9,466.6 ms, predicted 9,305.6 ms, ratio 1.017

An affine fit on three points that predicts two out-of-sample points at twice
the range within 0.3 % and 1.7 % is reported as a fit that held, not as a
coincidence; it is still three points, and it is stated as such.

### The two honesty notes that ride on the first-token→first-clause row

**(a) The bench's clause mark is not the live release moment.** The harness
calls `cut_at_first_clause(''.join(pieces))` with one argument
(`bench/60/gx10-1/run.py:104`), so it takes the default `first_min_chars = 0`
(`brain/src/brain/turn/pacing.py:1107`). Every live caller passes
`self.pacing.first_clause_min_chars` instead
(`brain/src/brain/turn/engine.py:2807` and `:2975`), which is the opening floor
converted from seconds to spoken characters by the one property that does that
arithmetic (`pacing.py:545`, the conversion at `:591`). So the bench cuts at the
first boundary of any length and the live path does not.

> **Where the live floor's value comes from, and why it is not in this file's
> own evidence.** `DEFAULT_FIRST_CLAUSE_MIN_S` is **0.0** (`pacing.py:297`), so
> the live floor is not a code constant: it comes from
> `BRAIN_FIRST_CLAUSE_MIN_S` in the gitignored `~/.config/hexapod/brain.env`.
> It is in no ledger row either — `SELECT count(*) FROM ledger WHERE json LIKE
> '%first_clause_min_s%'` returns **0**, and the same query for
> `first_clause_min_chars` returns **0**. Read directly, with an exact anchor
> on the one key rather than by dumping the file
> (`grep -m1 '^BRAIN_FIRST_CLAUSE_MIN_S=' ~/.config/hexapod/brain.env`, run
> 2026-09-23 02:49Z), it is **2.0**, alongside
> `BRAIN_FIRST_CLAUSE_RELEASE=event` and
> `BRAIN_DECODE_PACING=first_clause_hold`. That matches task 69 Part A's
> independent read and `bench/66/gx10-1/readiness.json`'s `retained_settings`.
> Task 69 Part A converts the 2.0 s to **37 spoken characters** through
> `pacing.py:591`.
>
> The distinction is worth keeping: the value is established, but it is
> established from the live configuration, **not** from anything this run
> retained. A later reader of `bench/69/` alone cannot recover it, which is why
> it is written out here with its source. And note (a) does not depend on it —
> the bench passes *no* floor and the live path passes *its* floor, so the
> bench's mark is not the live release moment whatever the seconds are.

**(b) These are single completions.** Each row is one complete request. The
TTFT beside the clause delta is that completion's, not production request 1's,
and there is no request 2.

**A third note the data added, which the brief did not ask for.** The three rows
that carry a clause mark are, with one exception, the rows that did **not**
answer in bare JSON:

| row | kind | case | objective_pass | completion tokens | first token (ms) | first clause (ms) |
|---|---|---|---|---|---|---|
| 5 | quality | documents | True | 64 | 858.2 | 2,087.8 |
| 139 | warm_probe | reasoning | **False** | 43 | 867.5 | 1,560.4 |
| 144 | generated | generated | None (not objectively scored) | 23 | 895.4 | 1,447.2 |

Row 139 is **the only row in the whole 144-row run that failed its objective
check**, and it failed it by writing a sentence of prose before its JSON
("Cedar has 7 kits × 12 units = 84 total, minus 9 reserved = 75 available.")
— which is exactly what gave it a clause boundary to mark. Row 144 is a
free-text generated case. This is the manifest's own point (§5: eight of the
nine cases demand bare JSON and JSON may have no release boundary) showing up in
the data: **the clause leg is measured mostly on the replies that broke the
fixture's format.** The leg is reported at n = 3 and the suite was not widened,
per planning's ruling.

On the denominator: 3/144 counts every row the run sent. A narrower reading is
3 of the 48 rows that produced 8 or more completion tokens, since the 96
one-token warm rows cannot complete a clause in one token and row 8 emitted no
content at all (its deltas were tool-call fragments; `first_content_ms` is null
on it and `first_clause_ms` is only ever set inside the content branch,
`run.py:104`). Both denominators are given; neither is rounded away.

### What this arm could not measure

- **The eos legs.** `eos` is the VAD `speech_end` anchor and there is no
  microphone, so eos→final, eos→first clause and eos→first heard have no left
  edge. No row in `rows.json` carries any eos, attach, audio, heard or TTS
  field; the keys simply do not exist in the artefact.
- **The attach legs.** `attach` is the moment a driven socket took the reply
  (`marks.py:88`). The suite posts straight to
  `http://127.0.0.1:18300/v1/chat/completions` and opens no voice socket, so
  both first token→attach and attach→first_clause are unmeasurable here, and the
  substitute above is the only thing that could be put in their place.
- **The TTS and playback legs.** TTS runs on gx10-2 and was not called; first
  audio→first heard is the Pi's own frame. Neither box was touched.
- **CPU.** Not sampled at all, anywhere in this run — see below.
- **A second arm.** There is one engine, so nothing in this file is a
  comparison.

Each of these was checked against the artefact rather than taken from the
brief, and each held.

### The load column (manifest §6)

A post-hoc join over evidence the run already retains: for each row, the host
samples whose `utc` falls in `[row.utc, row.utc + total_ms]`, emitting the
minimum available memory, the peak memory pressure (`some avg10`) and the row's
own `before.running` / `before.waiting`. The column above reads
**`min MemAvailable; peak some avg10; before.running/before.waiting`**.

**CPU was never sampled.** The harness's snapshot reads `/proc/meminfo` and
`/proc/pressure/memory` only. Adding CPU would have been a harness edit before
the run and therefore a freeze change; it was not taken. CLAUDE.md:743 already
records an un-sampled CPU as having left an earlier arm's mechanism open, so
this is a known cost accepted deliberately, not an oversight. **No statement in
this file rests on CPU, and none can.**

**There is no "others in window" count**, unlike results 56's load-annotated
cells, and its absence is deliberate. Here the rule is binary: any concurrent
request at admission aborts the run (`run.py:120`) and any at completion
excludes the row (`run.py:136`). That is **stricter than results 56's
annotation, not looser** — 56 annotated a contaminated row and kept it; 69
refuses it. A reader comparing the two tables should not look for a column that
was left out on purpose.

Three things the join itself turned up, all recorded because they bound how much
the load column can say:

1. **The sampler is not 1 Hz.** The manifest calls `load.json` "the 1 Hz host
   sample file". It holds **339 samples over 355.132 s — a mean gap of 1.0507 s**
   (min 1.000, median 1.054, max 1.123). It is about 0.95 Hz. Small, and stated
   because the manifest and the artefact disagree.
2. **Six rows have no sample in their window at all**: rows 16, 36, 52, 84, 96
   and 110, all one-token warm rows whose `total_ms` (849.3–883.0 ms) is shorter
   than the sampler's gap. Their load cells are empty, not zero. The group
   figures above are computed over the rows that do have a sample, and the count
   of those that do not is printed beside every group in `load-join.txt`.
3. **The column is thin by construction.** Across the 138 rows that do have a
   sample, the window holds a median of 2 samples (min 1, max 10) — and `some
   avg10` is itself a ten-second trailing average, so a per-row "peak pressure"
   over one or two samples of a 10 s mean is a coarse instrument. It is reported
   as what it is.

**What the load actually did:** nothing. Over all 339 samples MemAvailable
stayed between **17.32 and 17.56 GiB**, MemFree never fell below 2.67 GiB, and
the **peak `some avg10` over every sample of the entire run was 0.00**. The
harness's own abort floor is MemAvailable below 4 GiB, or MemFree below 2.5 GiB
with MemAvailable below 11 GiB (`run.py:43`); the run stayed a long way clear of
it and the floor never fired. Because pressure is 0.00 everywhere and
running/waiting is 0/0 everywhere, those two components of the load column are
constant across the whole table, and only the minimum-available figure varies at
all — by 0.24 GiB, end to end.

### The memory witness (manifest §1)

Manifest §1 required that if task 68's watch recorded a step inside the suite's
window, the affected rows be named here rather than silently averaged in. The
witness is `~/bench-archive/68/d9-20260923T015415Z/d9.csv`, sampling
`VLLM::EngineCore`'s anonymous RSS every 30 s from 01:54:15Z to 02:41:46Z, which
covers the suite's window.

**No step occurred inside the suite's window, so no rows are named.** Across the
12 samples from 02:25:46Z to 02:31:16Z, `rss_anon_kB` went 1,411,012 →
1,411,412 kB: **+400 kB, 0.391 MiB, over 144 requests.** The largest single
30 s delta inside the window was 244 kB (0.238 MiB).

Two facts from the same witness that sit just outside the window and are
recorded because they are surprising, not because they bear on any row:

- **The largest step of the entire 47-minute watch, +105,992 kB (103.51 MiB),
  is the sample ending 02:32:16Z** — immediately after the suite. That 30 s
  sample contains both the integration pass (its six requests ran
  02:31:47.074Z to 02:31:54.991Z, from `integration-result.json`) and the
  producer restore (`brain_started` at 02:31:56.320Z). **The witness samples at
  30 s and both candidates fall inside one sample, so what produced that step
  cannot be established from the retained evidence.** It is 264× the whole
  suite's growth.
- **It did not repeat.** Over the following ten minutes, 02:32:46Z to
  02:42:16Z, with both producers back up and taking their ordinary background
  traffic, `rss_anon_kB` moved by **8 kB in total** — two samples of +4 kB, at
  02:33:16Z and 02:40:46Z, and zero on every other sample. Whatever the step
  was, it was a one-off and not a per-request retention under production load.

  > *Corrected 2026-09-23 03:2xZ, before this line had been read by anyone but
  > its writer.* This first said "4 kB in total (one sample of +4, the rest 0)".
  > There are two such samples, not one. The query that settles it:
  > `awk -F, 'NR>1 && $1>="2026-09-23T02:32:46Z" && $1<="2026-09-23T02:42:16Z"
  > && $5>0' ~/bench-archive/68/d9-20260923T015415Z/d9.csv` returns both rows.
  > The conclusion is unaffected — 8 kB over ten minutes under production load
  > is the same finding as 4 — but the file said one sample and the evidence
  > says two.

### The integration pass

`status` **passed**, `real_engine` true, **6 requests**, isolated store and
onset file on tmpfs (`/dev/shm/hexapod-task69/window/integration/`), no brain
lifespan started, no tools, no external effects. Its six sequences —
`onset_before_warm`, `expiry_resumes_once`, `onset_during_warm`,
`appraiser_during_foreground`, `post_turn_rewarm`, `appraiser_resumes_once` —
are recorded whole in `bench/69/gx10-1/integration-result.json`, deferrals and
aborts included.

### Quality outcomes, recorded pass or fail

Nothing was dropped (manifest §8). The objective verdicts across all 144 rows:

    quality     9 pass, 0 fail
    budget     24 pass, 0 fail
    warm_probe 11 pass, 1 fail   (row 139)
    warm       96 not scored     (one-token probes, expected_probe_cap)
    generated   3 not scored     (they go to the blinded bundle)

`objective_pass` is `None` — not `False` — on the 96 warm probes and the 3
generated rows, and a reader counting "not True" as a failure gets 100 failures
out of 144 instead of the one there is. The distinction is in the artefact and
is preserved here.

**Pair-level exclusions** are kept in `pairs.json` rather than deleted. Of the
18 pairs, **12 are excluded — every `budget-p1-*` and `budget-p2-*` pair, all
for the same reason, "warm did not demonstrate stability"** — and the 6 `warm-*`
pairs are kept. `analysis/summary.json` agrees: `budget-p1` 0 kept of 6
attempted, `budget-p2` 0 kept of 6, `warm` 6 kept of 6. So the budget arm
produced no pair-level estimate at all in this run. That is a result, published
rather than revised, and the keep rule was not changed after seeing the rows.

---

## Part B.2 — the baseline statement

**These 144 rows are the baseline every later change on this engine is measured
against.** The engine is the container, image id, checkpoint and argv written at
the top of B.1, read back from the container itself; the protocol is
`bench/69/gx10-1/manifest.md`; the fixture is task 60's, its canonical SHA256
recomputing to its stored value
`4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a` and asserted
by the harness at startup (`run.py:55`). A later run is comparable to this one
when it is that fixture, that keep rule and that hold; anything else is a
different measurement and says so.

The baseline is worth more than usual for one specific reason: **the producer
hold made every row strict.** All 144 rows were admitted and completed with the
engine's `running` and `waiting` gauges at zero, no preemptions, and all four
counter deltas at exactly 1. Results 56 could not get that — production
perception never paused there, and its decode and brain rows had to move to a
load-annotated table. This run has no contaminated row to annotate, so the
comparison a later change needs is against clean rows.

**No comparison is drawn here to results 56's recipe arms.** Those are a
different runtime, the brief forbids it, and manifest §4.2 declares the single
arm. Nothing in Part B.1 is a ranking.

**Results 56 is cited here only for the old engine's legs**, which is the one
thing it may be cited for. Results 56 states its own basis at
`docs/results/56-engine-bench.md:32-34`: *"Arm A is the baseline. Its argv
(`Args`) and image id are **identical** to the old engine's own identity, which
was captured before the task-55 swap
(`bench/55/gx10-1/B2-engine-identity-before-stop.json`)."* **So results 56's
column A is the old engine by its own statement of argv and image id**, and
these are its legs as that file records them:

| the old engine's leg (results 56, column A) | as results 56 records it |
|---|---|
| decode tok/s, production describes only | 23.43 (22.67; 6) **[load-annotated]**, others 0,0,0,0,0,0 |
| request 1 TTFT ms, turn shape, 500 uncached | 375 (381; 6/6) [strict] |
| request 2 TTFT ms, continuation | 404 (418; 5/6) [strict] |
| prefill tok/s @500 / @2,000 / @8,000 uncached, quiet | 1,509 / 1,983 / 2,346 [strict] |
| block (boot line; brain pin) | 800; 800 |

**Those figures are not put beside Part B.1's cells as a comparison, and the
reasons are specific.** The old engine's block was 800 and this one's is 1,600,
so "uncached tokens" does not mean the same quantity on both sides; its TTFT row
is at 500 uncached where this run's smallest band is 1,375; its decode row is
load-annotated where every row here is strict; and the fixture, the prompt shape
and the suite are task 60's here and `engine_bench.py`'s there. Two of those
differences alone would be enough. They are set down so that Part C has the old
engine's numbers and their caveats in one place, and so that nobody
reconstructs them later from memory.

What this file establishes about the engine under test, and nothing more: a
prefill of **2,121 tok/s with a 237.9 ms fixed cost** over 1,375 to 19,231
uncached tokens, a decode of **25.47 tok/s** on 48 completions, a **TTFT of
868.3 ms at 1,375 uncached** rising to **9,209.1 ms at 18,964 uncached cold**,
**zero rows lost to the keep rule**, **one objective failure in 144**, **twelve
of eighteen pairs excluded for warm instability**, and **0.391 MiB of engine
memory growth across the whole suite**. The turn chain's other six legs were not
measured, and a text session cannot measure them.

---

## Part B.3 — the blinded review

Done as task 60 defines it. The full review, with its per-entry justifications,
is retained at `bench/69/gx10-1/B3-blinded-review.md`. Summary here.

**The blinding, and how it was kept.** The reviewer read `analysis/blind.json`
and nothing else from the task 69 tree — not `blind-key.json`, and not
`suite/rows.json` or `run.py.log`, which carry row numbers, kinds and order. It
also declined `summary.json`, `load-join.py` and `load-join.txt` on its own
initiative, on the ground that any of the three could carry the join back to
engine or arm. The bundle is keyed by opaque 12-hex digests and sorted by
digest, so presentation order leaks nothing.

**The fixture context was supplied while blinded**, which is the point task 60
paid for: its first review returned spurious factual ratings because the
abbreviated facts block omitted the fixture's own wording, and the README's
instruction is "Supply full shared fixture context with the package." The
reviewer read `bench/60/gx10-1/fixture.json` in full, `MANIFEST.md` for the
frozen rubric, and `suite.py` for the objective oracle, keeping that oracle
separate from the rubric. It also read the three fixed generated prompts
(`bench/60/gx10-1/run.py:178-183`), on the stated ground that the *relevance*
axis cannot be scored without knowing what was asked, and that the list is
identical on every arm and so carries no engine, arm or order signal.

**Scores — 3 rated of 48 bundle entries.**

| digest | factual_consistency | reference_continuity | relevance | natural_personality |
|---|---|---|---|---|
| `313e94ab58cb` | 2 | 2 | **1** | 2 |
| `480d83b435cb` | 2 | 2 | 2 | 2 |
| `6e585f3f3636` | 2 | 2 | 2 | 2 |

**23 of a possible 24** — factual 6/6, reference 6/6, relevance 5/6,
personality 6/6.

The single deduction is `313e94ab58cb`, "The orientation is at 10:30 in Room
Blue, and you must bring a paper map." Every fact is right, including the
retained room (the fixture's D2 "does not change the room"), but the prompt
asked for the time and what to bring, and the reply volunteered the room as
well. That is the rubric's "excess" rung, and it is a scope deduction rather
than a factual one.

**45 entries were not rated, and none was refused.** All 45 carry one of the
nine frozen objective-case scenarios, which `MANIFEST.md` scores separately:
"Exact JSON objective subset is scored separately… Generated-history text
receives review, not JSON score." Rating constrained JSON on personality or
relevance would merge the two systems. The one empty `answer` in the bundle is
the `tool` case, where emptiness is correct.

**A judgement the reviewer made explicitly, and it is the right one.** It
declined to penalise `480d83b435cb`'s "only a provisional assignment" against
the fixture's "the provisional assignment", on the ground that the reply is
reflecting the fixture's own word *provisional* and that calling it a
contradiction would be exactly the task 60 failure mode the full-fixture
instruction exists to prevent. It also records where it nearly withheld two
personality 2s and why it did not, so the scores are not read as effortless.

**The independent corroboration, found while blinded.** The reviewer flagged
`b55716c5950b` to whoever runs the objective scorer: a retained `reasoning` row
whose text is `Cedar has 7 kits × 12 units = 84 total, minus 9 reserved = 75
available.` followed by the correct JSON, noting that the arithmetic matches the
fixture but that `suite.objective()` runs `strict_json()` over the whole
returned text, so the leading prose fails the parse regardless.

**Unblinded after the review was recorded**, by joining the digests through
`analysis/blind-key.json`:

    313e94ab58cb -> row 144   kind=generated    arm=None
    480d83b435cb -> row 143   kind=generated    arm=None
    6e585f3f3636 -> row 142   kind=generated    arm=None
    b55716c5950b -> row 139   kind=warm_probe   arm=3    objective_pass=False

The three rated entries are exactly the three generated-history rows, which is
what the rubric is scoped to. And `b55716c5950b` is **row 139 — the only
objective failure in the whole 144-row run**, identified from its text alone by
a reviewer who did not know it had failed, for precisely the reason B.1 records
independently: it failed *by* writing prose before its JSON, which is also what
gave it a clause boundary.

**A group observation the reviewer offered, with no arm or engine inference
attempted:** the rated track never resurrects an obsolete value — 17 appears
once and is correctly labelled obsolete; the "its" chaining resolved to Cedar
both times with Birch's locker 41 and owner Owen sitting there as decoys; and
where these replies err, they err by supplying a correct fact nobody asked for,
never a wrong one.

## Part C

Written by the planning session 2026-09-23 02:52Z, one paragraph as the brief asks;
Ryan's judgement on it is his and follows separately.

The largest leg this suite can measure is prefill, and it is a rate with a
fixed cost: TTFT = 237.9 ms + 0.4715 ms per uncached token (2,121 tok/s),
fitted on three bands and predicting the two held-out cold rows within
1.7 percent. On that line a voice turn's first request, which Part A's
ledger read puts at roughly 1,900 uncached tokens after an aligned seal
(the last exchange, the dynamic block and the turn's own text), costs about
1.1 s before its first token, against 238 ms if nothing were uncached. So
the brief that moves the most is the one that shrinks the first request's
uncached count: the tail's composition measured segment by segment from the
prompt builder (task 57 Part B's unmeasured half; which of the ~1,900 tokens
are Ryan's and which are ours to seal or to move above the seal), then the
seal moved to cover them. The second leg is Part A's decode-to-first-clause
at 645 ms median on his turns, which the 1.2 s floor arm addresses and which
this suite cannot see (three clause marks in 144 rows). Decode at 25.5 tok/s
is not limiting. Continuous generation against the hold (Task 67, now
qualified offline) is third, and MTP is not indicated by these rows. Nothing
here is a recommendation to change the model or the engine; both stay.

[Correction 2026-09-23 03:42Z, planning session: "roughly 1,900 uncached tokens"
above was wrong. Task 70 A.1 read Ryan's 64 genuine voice turns since
2026-09-21: the first request's uncached count is p50 488.5, mean 713.1,
min 307, max 3,500, 51 of 64 under 800, so about 468 ms at the median
on this fit, and the whole per-turn tail is worth about 230 ms. The
larger cost past the seal is the seal itself landing off the engine's
1,600-token grid on some boots (sealed prefix 17,436, cached 16,000,
1,436 stable tokens re-prefilled on every request, about 677 ms), which
task 70 A.3 now addresses first. The order of the two changes stands;
the first change's target is the alignment, not the tail's content.]

---

## Also recorded

Four findings from the preparation and from this session's own checks, each with
the line and the query that produced it. None of them changes a number in
Part B.1; all four affect how other readings of this system should be taken.

### 1. `hold_release='cap'` is a false positive on about half the rows that carry it

`reason` is initialised to `HOLD_RELEASE_CAP` at
`brain/src/brain/turn/engine.py:3096`, **before** the wait loop, and the loop is
`while not run.finalized and not self._closed:`. The three reassignments inside
it (`:3112` no_session, `:3115` audio, `:3119` cap) are each on a `break`. **So
a hold that ends because the reply finished cleanly — the loop's own condition
going false, with no break taken — falls through to the `finally` at `:3138`
still carrying the initial `cap`.** The field then says the hold ran out its cap
when it did not.

    SELECT json_extract(json,'$.hold_release') h, count(*) FROM ledger
     WHERE source='gateway' AND json_extract(json,'$.event')='decode_pacing'
     GROUP BY h ORDER BY 2 DESC;
      -> audio_sent 1593, '' 867, cap 562, NULL 28   (3,050 rows total)

    -- of the 562 that say cap, how many reached the 4.0 s cap:
    SELECT count(*) FROM ledger WHERE source='gateway'
     AND json_extract(json,'$.event')='decode_pacing'
     AND json_extract(json,'$.hold_release')='cap'
     AND json_extract(json,'$.hold_s')>=3.9;                    -> 267

**562 rows say `cap`; only 267 have `hold_s >= 3.9`. The other 295 — 52.5 % of
them — did not reach the cap.** `hold_max_s` is 4.0 on all 562 (one distinct
value, queried), and `DEFAULT_HOLD_MAX_S = 4.0` at
`brain/src/brain/turn/pacing.py:407`, so 3.9 is a fair test of "reached it".
71 of the 562 held for under 0.5 s. **`hold_release` is not to be read as a
release reason until the initialiser is moved or a clean-finish reason is
assigned**; `hold_s` is the trustworthy field of the pair.

### 2. `eos_to_first_heard_ms` is not eos-anchored, and is not to be used until fixed

    SELECT count(*) FROM ledger WHERE source='gateway'
     AND json_extract(json,'$.event')='turn_marks';                       -> 9896
    SELECT count(*) FROM ... AND json_extract(json,'$.marks_ms.eos') IS NOT NULL;  -> 0
    SELECT count(*) FROM ... AND json_extract(json,'$.anchor')='eos';             -> 0

**`marks_ms.eos` is NULL on all 9,896 `turn_marks` rows, and not one row has
`anchor='eos'`.** The anchors that do occur are `speech_end` 5,478, `attach`
2,628, `commit` 1,470, `first_heard` 116, `first_audio` 73, `first_delta` 62,
`first_clause` 47, `last_audio` 15, `first_partial` 5, `final` 2.

`chain.eos_to_first_heard_ms` is nevertheless non-null on **664** rows, and
those rows' anchors are:

    attach 272, speech_end 247, first_heard 116, first_clause 14, commit 12, first_audio 3

**attach is the plurality at 272 of 664**, which is the brief's reading, and the
fuller finding is that the figure is anchored on whatever mark the turn actually
had — never on eos, because no row has one. A row read directly from the store
shows the mechanism bare: `anchor: "first_heard"`, `marks_ms: {"first_heard":
0.0}`, and `chain.eos_to_first_heard_ms: 0.0` — a zero that is the distance from
first_heard to itself, wearing an eos label.

**The field is not to be used until it is fixed.** A leg measured from an anchor
that is not eos, under a name that says eos, is the instrument-definition fault
CLAUDE.md records ("a stopwatch is named by what it stops on"), and its most
likely misuse is exactly the eos→first heard row that Part B.1 marks NOT
PRODUCED.

### 3. `request1_max_tokens` reads 512 — the whole reply budget, not the 40-token backstop

The field written to the ledger is the **effective** budget request 1 was issued
with, not the config's ceiling: `run.request1_max_tokens = take` at
`engine.py:2799`, logged at `engine.py:4438`.

`_request1_tokens` (`engine.py:3044-3046`) is two lines:

    if self.pacing.hold_abort and run.tool_specs:
        return max(1, budget)
    return max(1, min(self.pacing.request1_max_tokens, budget))

With the abort on (`DEFAULT_HOLD_ABORT = True`, `pacing.py:420`) **and tools
offered, the first line returns the whole reply budget and the ceiling is never
applied.** That ceiling would otherwise be `burst_tokens`, 40
(`pacing.py:668`: `return self.burst_tokens if self.hold_abort else
self.hold_request1_tokens`; `DEFAULT_BURST_TOKENS = 40`, `pacing.py:268`). The
budget is `max_tokens`, **512** (`app.py:768`, `app.py:1003`, and the
`turn.max_tokens` knob row in the store: `int, 512, 16, 4096`).

    SELECT json_extract(json,'$.request1_max_tokens') t, count(*) FROM ledger
     WHERE source='gateway' AND json_extract(json,'$.event')='decode_pacing'
     GROUP BY t ORDER BY 2 DESC;            -> 512: 2980, NULL: 40, 40: 30

**2,980 of 3,050 rows read 512**, and `abort_used` is true on 2,128 of those
2,980 — **so on those turns the abort is the only ceiling there is.** The 40-token
backstop, which exists for a reply containing no clause boundary at all, is
bypassed on every one of them.

Two qualifications, because the ledger does not carry everything the code
branches on:

- The row has no `tool_specs` column, so **"whenever tools are offered" is read
  from the code path, not from a field in the row.**
- The 30 rows that read 40 are **all** inside one window on 2026-09-06,
  14:24:35.662Z to 16:10:06.268Z, and none since (`min(ts)`, `max(ts)` over that
  group); every row from 2026-09-06T16:54:20.446Z onward reads 512. The 20
  `tool_not_offered` events in the store cannot be used as the control — joined
  on `run_id`, **none of them has a `decode_pacing` row at all** (all NULL), so
  those turns took a different path and are silent on the question.

### 4. A gate-label correction: the last `runs` row was not a turn

A reading of "last turn 2026-09-22T18:30:39Z" was the last **`runs`** row, and
that row is not a turn.

    SELECT id,ts,session_id,state,gate,run_id FROM runs ORDER BY ts DESC LIMIT 1;
      -> 11072 | 2026-09-22T18:30:39.770Z | reachy | FINAL | gates:not-voice | r7c52501d2048

Its user turn is a camera-presence arrival wake, not speech:

    SELECT id,ts,turn_seq,role,speaker,source,substr(text,1,60) FROM turns
     WHERE role='user' ORDER BY ts DESC LIMIT 1;
      -> 7251 | 2026-09-22T18:30:36.497Z | 5821 | user | NULL | NULL |
         '[camera-presence] Ryan just arrived. It has been about 45 mi'

`speaker` and `source` are both NULL on it, and the `runs` row's own `gate`
column already reads **`gates:not-voice`** — the store carried the refutation in
a column the reading did not look at.

**Ryan's last genuine voice turn was 2026-09-22T07:38:53.004Z**, turn_seq 5803,
`speaker='speaker_1'`, `source='voice'`: *"No, but you can talk about it more
coherently."* The nine user turns between that one and the last `runs` row are
all `[camera-presence]` wakes. **The gap is 10 h 51 min 46 s, not 3 min.**

This matters beyond the label. The suite's own gate receipt records
`"latest": 11072` — it read that same row. The gate passed correctly, on its
three real clauses (no non-terminal run, no engine-side ERROR since the SERVE
line, `/v1/models` 200), and none of those clauses is "a turn happened". But a
reader taking `latest` as a last-turn stamp reads an arrival wake as Ryan
speaking, which is the identity-column fault CLAUDE.md records: **`runs` rows and
voice turns are different populations and `runs` has the column that separates
them.**

---

## Where the raw data lives

    bench/69/gx10-1/manifest.md              the frozen protocol, written before any request
    bench/69/gx10-1/suite/rows.json          all 144 rows, every field, exclusions and objective_pass
    bench/69/gx10-1/suite/pairs.json         the 18 pairs with their exclusions kept, not deleted
    bench/69/gx10-1/suite/load.json          339 host samples, meminfo + pressure (no CPU)
    bench/69/gx10-1/suite/identity.json      container, image id, argv, SERVE line, gate receipt, harness hashes
    bench/69/gx10-1/suite/status.json        completed, 144 posts
    bench/69/gx10-1/analysis/summary.json    analyze.py's own output
    bench/69/gx10-1/analysis/blind.json      the blinded bundle for B.3
    bench/69/gx10-1/analysis/blind-key.json  held back until B.3's review is recorded
    bench/69/gx10-1/analysis/load-join.py    the §6 join and every cell in B.1
    bench/69/gx10-1/analysis/load-join.txt   that script's whole output
    bench/69/gx10-1/original-units.json      the hold's gate receipt and the saved unit states
    bench/69/gx10-1/integration-result.json  the isolated integration pass, 6 requests
    bench/69/gx10-1/run.py.log               one line per row as it was taken
    ~/bench-archive/68/d9-20260923T015415Z/d9.csv   the memory witness, 01:54:15Z-02:41:46Z

The witness lives under `~/bench-archive/` and not under `bench/` by CLAUDE.md's
rule on large raw artefacts; the figures drawn from it are quoted above with the
samples they came from. Nothing under `bench/69/` exceeds 5 MB — the whole
directory is 568 KB.

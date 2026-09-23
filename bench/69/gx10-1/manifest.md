# Task 69 manifest — the performance baseline on the engine we keep

**Frozen 2026-09-23 02:1xZ on gx10-1, BEFORE any request is sent.** Task 60
§4 and its own `MANIFEST.md` require an explicit ceiling written before
execution; task 69 runs task 60's frozen suite on a different engine boot,
so it needs its own. This is that document. Nothing in `bench/60/gx10-1/`
is modified — the suite, its fixture and its protocol stay frozen as they
are, and every departure from them is declared here.

Written on planning's ruling of 2026-09-23 ~02:09Z, which also amends
`docs/tasks/69-performance-baseline.md` on the points marked below.

---

## 1. The engine under test

    container     qwen38-flash
    container id  ee687353b1c15b6de6a53393279300dbedabf3179b60e518fb083701b80e6f31
    image         vllm/vllm-openai:qwen38-flash-next
    image id      sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a
    started       2026-09-23T01:43:07.271874021Z
    SERVE line    2026-09-23T01:53:06.025Z
    restarts      0          policy  unless-stopped
    endpoint      http://127.0.0.1:18300     model id  qwen3.8-flash-next
    block         1,600 tokens (interface.py:915)
    KV            14.1 GiB, 1,097,065 tokens
    checkpoint    local-inference-lab/Qwen3.8-Flash-Next-NVFP4
    runtime       MiaAI-Lab's, via deploy/qwen38-mia-recreate.sh, deviations D1..D9

This boot differs from every previous one by exactly one flag,
`--mm-processor-cache-gb 0` (D9, task 68). The argv diff against the
previous live argv was those two tokens and nothing else, with a control
showing the pre-edit script reproduced all 39 tokens of the live argv.

**The engine's memory behaviour is not fully settled at the time of
writing** and this is declared, not hidden: D9 removed the steady
per-describe retention (the MM cache hit-rate line went from 4,095
occurrences to 0, and 13 single-frame tick describes produced no step),
but growth is not flat — three steps remained in the first half hour,
beside anomalous larger prompts rather than beside ticks. Task 68's watch
runs beside this suite as the memory witness. If the witness records a
step inside the suite's window, the affected rows are named in results 69
rather than silently averaged in.

## 2. Ceilings — the frozen limits for this task

    request ceiling   160 generation POSTs
    time ceiling      90 minutes wall
    per-request       60 s read, 3 s connect (the harness's own, run.py:148)
    retries           NONE, anywhere (the harness's own)

160 is the harness's 144-request schedule plus margin for rows that abort
and are retried by re-running, not by the harness. **These ceilings are
task 69's own.** Task 60's ceiling (317 generation POSTs, of which about
301 are already consumed) is NOT drawn on and is not extended by this
document.

The harness additionally aborts on its own memory floor — `MemAvailable`
below 4 GiB, or `MemFree` below 2.5 GiB with `MemAvailable` below 11 GiB
(`run.py:43`). That floor is kept as the harness implements it.

## 3. The load exclusion rule

Kept exactly as `bench/60/gx10-1/suite.py` implements it. CLAUDE.md's
minimum is the first line; the harness exceeds it and the excess is kept.

**The keep rule** (`suite.py:97`): a row is kept only when the per-request
deltas of the engine's own counters are each **exactly 1** —

    vllm:request_queue_time_seconds_count      delta == 1
    vllm:request_prefill_time_seconds_count    delta == 1
    vllm:request_inference_time_seconds_count  delta == 1
    vllm:request_success_total                 delta == 1   (beyond CLAUDE.md)

Counters are scraped before and after every request with a settle loop
(`run.py:129-132`); a missing counter is a hard abort (`run.py:80`), never
a silent zero.

**The five further detectors**, all retained and all named here so that a
reader knows what a "strict" row survived:

1. abort if `running` or `waiting` is non-zero at admission (`run.py:120`)
2. exclude if `running` or `waiting` is non-zero at completion (`run.py:136`)
3. exclude on any `num_preemptions_total` delta (`run.py:137`)
4. exclude when the `generation_tokens_total` delta disagrees with the
   reported `completion_tokens` (`run.py:139`)
5. exclude when the `prompt_tokens_total` delta disagrees with the
   reported `prompt_tokens` (`run.py:140`)

Nothing is added to the request path to implement this. It is already
there, and it was driven by task 60's own negative controls
(`suite.py:109`, a row with empty deltas fails).

## 4. Declared deviations from task 60's freeze

Task 60's fixture, request shape, decoding, cache preparation, quality
rubric and blinded-review definition are **unchanged**; the fixture's
canonical SHA256 recomputes to its stored value
`4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a`, and
`run.py:55` asserts it at startup. The departures are:

1. **A different engine boot**, carrying `--mm-processor-cache-gb 0`
   (§1). Task 60's retained run was on a different boot of a different
   runtime.
2. **A single arm.** There is no second engine to compare against, and
   the brief forbids drawing a cross-runtime comparison.
3. **`blind.py` is not used.** It requires two arms (`blind.py:7`) and
   asserts three generated rows in each (`blind.py:9`). The single-arm
   blinded review uses `analyze.py`'s `blind.json` with `blind-key.json`
   held back until the review is recorded. Task 60's lesson is carried:
   the full shared fixture context is supplied *with* the blinded bundle,
   because omitting it produced spurious factual ratings on task 60's
   first review.
4. **An announced producer hold.** `brain.service` and `perception.service`
   are stopped through their units for the run's length and restored
   after, with both states read back. Without it the run aborts on its
   first row: the harness refuses admission with any request in flight
   (`run.py:120`), and this engine takes about two background requests a
   minute that the brain's own tables cannot see (CLAUDE.md:623-627). On
   2026-09-22 the attempt without a hold got one row in before refusing.
   **The robot is down for the length of the run and Ryan is told before
   it starts.** This is a producer hold, not a bench through the voice
   session; no request is routed through `reachy` or `reachy-iv`.
5. **The load column is a post-hoc join**, not a new sampler (§6).
6. **No CPU is sampled** (§6), and its absence is stated in the results.

## 5. The table, and what it can and cannot measure

**Format** (planning's ruling, amending the brief): results 56's table
format — each cell `p50 (worst; n)` with `n` written **kept/attempted**,
rows tagged `[strict]` or `[load-annotated]`, and a dedicated row for
rows excluded by the keep rule — using the leg names from the D7 prose.

**The brief's "results 55 D7" is corrected**: there is no D7 section in
`docs/results/55-exl3-swap.md` (its Part D is D.1 to D.5). The artefact is
`bench/55/gx10-1/D7-turn-legs-old-vs-arm2.txt` and the leg names live in
`docs/HANDOFF-PLANNING-SESSION.md:121`. Results 56's column A is the old
engine by its own statement of argv and image id, and is the only thing
cited for the old engine's legs.

**Legs a text session can produce:**

| leg | produced? | why |
|---|---|---|
| request 1 TTFT | yes, **labelled** | `first_any_ms` / `first_content_ms`. These are single complete requests, not the production two-request path, so this is a single completion's TTFT and **not production request 1's**. |
| first token → first clause | yes, **n = 3** | the substitute for attach → first clause. |
| first token → attach | **no** | `attach` is the moment a driven socket took the reply (`marks.py:88`). There is no socket. |
| attach → first clause | **no** | attach is missing. |
| eos → anything | **no** | `eos` is the VAD `speech_end` anchor; there is no microphone. |
| first clause → first audio (TTS) | **no** | TTS runs on gx10-2 and is not called. |
| first audio → first heard (playback) | **no** | the Pi's own frame; not in scope. |

**The n = 3 leg is reported at n = 3 and the suite is NOT widened**
(planning's ruling). Eight of the nine cases demand bare JSON and task
60's manifest states that JSON may have no release boundary; the retained
144-row run carries `first_clause_ms` on 3 rows. Two honesty notes ride
on that row in the results:

- the bench calls `cut_at_first_clause` with the **default floor 0**
  (`run.py:104`), not the live 2.0 s opening floor, so the bench's clause
  mark is **not the live release moment**;
- these are single completions, so the TTFT beside it is not request 1's.

The live per-leg read for the floor is Part A's ledger query on Ryan's own
turns, and the arm's read will be that same query on his turns — **not**
this suite.

## 6. The load columns

**AMENDED 2026-09-23 ~02:50Z, after the run, from the run's own data.** This
section called `load.json` "the 1 Hz host sample file". Measured, it is
**339 samples over 355.132 s — a mean gap of 1.0507 s, about 0.95 Hz**
(min 1.000, median 1.054, max 1.123). The consequence is recorded in
results 69 rather than hidden: **six rows have no load sample at all**
(rows 16, 36, 52, 84, 96, 110, all one-token warms whose `total_ms` of
849.3–883.0 ms is shorter than the sampler's gap), so their load cells are
**empty, not zero**. Across the 138 rows that do have samples the join
window holds a median of 2 samples, and `some avg10` is itself a 10 s
trailing mean, so the per-row load column is a coarse instrument. It did
not matter for this run — peak `some avg10` was 0.00 on every one of the
339 samples and every row was strict — but the description was wrong and
a later run under real load would be misled by it.

**Per row, by post-hoc join** over evidence the run already retains: for
each row, join the host sample file on `utc` across
`[row.utc, row.utc + total_ms]` and emit minimum available memory, peak
memory pressure (`some avg10`), and the row's own `before.running` and
`before.waiting`. This is analysis over retained evidence: it changes no
timing and sends no request, so it does not break the freeze.

**CPU is not sampled at all.** The harness's snapshot reads `/proc/meminfo`
and `/proc/pressure/memory` only. Adding CPU would be a harness edit before
the run and therefore a freeze change; it is **not** taken, and the absence
is stated in results 69. CLAUDE.md:743 already names an un-sampled CPU as
having left an earlier arm's mechanism open, so this is a known cost being
accepted deliberately rather than overlooked.

**No "others in window" count**, unlike results 56's load-annotated cells.
Here it is binary — any concurrent request excludes the row outright,
which is stricter, not looser. Stated so a reader comparing to 56 does not
look for a column that is deliberately absent.

## 7. Session, label and isolation

**There is no session id to set.** The suite posts directly to
`http://127.0.0.1:18300/v1/chat/completions` and never opens a brain
session, so "its own text session" is not a settable thing. The namespace
is the label, injected into the system prompt after the immutable
bootstrap and before history (`suite.py:54-55`), giving each run a fresh
prefix-cache namespace. A unique label is used for every run on a boot.

**AMENDED 2026-09-23 ~02:26Z, before any request was sent.** This section
first said the label would be `bench-69-<nonce>`. It is **`engine0`**.
Task 60's supervised wrapper `window.py` hardcodes `--label engine0`
(`window.py:40`, `window.py:76`), and planning's ruling is to run Part B
*through that wrapper*, because it is what carries the producer hold with
its saved states, its `finally` restoration, its independent
`ExecStopPost` fallback and its readback asserts. Changing the label would
mean editing task 60's frozen wrapper, which is a freeze change taken for
cosmetic reasons, so it is **declined**.

The uniqueness requirement is still met: the README's concern is a label
unique *per boot*, and no run has used `engine0` on this boot (the engine
served at 01:53:06Z and this is its first suite run), so the prefix-cache
namespace is fresh. The label is recorded here rather than silently
diverging from a frozen document.

The wrapper's own ceilings sit **inside** this manifest's: it plans a
154-generation ceiling and a 2,100 s hold against §2's 160 and 90 minutes,
so §2 remains the binding limit and is not relaxed. The wrapper also runs
an isolated integration pass against the real engine after the suite; its
requests count against §2's 160 and are reported.

**Isolation from `reachy` and `reachy-iv` is structural, not nominal**, and
this is written here because a reader looking for a guarded session name
will not find one:

- the suite opens the store **read-only** (`run.py:9`);
- it reads the onset file **read-only** and aborts if it changes
  (`run.py:62-66`);
- it aborts if any production run appears mid-run (`run.py:62-66`);
- it opens no voice socket, calls no TTS, and touches no tmux session.

## 8. What is recorded, pass or fail

Nothing is dropped. `rows.json` keeps **every** request with its
`exclusions` list and `objective_pass`, including the intentional
one-token warm probes (marked `expected_probe_cap` so their
`finish == 'length'` is not read as a quality failure). Pair-level
exclusions are kept in `pairs.json` rather than deleted. Every
quality/generated/budget/warm-probe row enters the blinded bundle
regardless of outcome, keyed by digest and sorted by digest so that
presentation order leaks nothing. Failed rows are retained and published,
and the keep rule is not revised after seeing the rows — task 60's
precedent was to excluded pairs prospectively and publish that as the
result rather than change the rule retrospectively.

## 9. Order

1. This manifest, pushed, before any request. *(this document)*
2. Task 68's memory hour read, posted.
3. The producer hold announced; `brain.service` and `perception.service`
   stopped through their units; Ryan told the robot is down.
4. `--quality-only` smoke (9 requests), `status.json` and `rows.json` read.
5. The full schedule, then `analyze.py`, then the load join, then the
   table.
6. Producers restored, both states read back, the robot confirmed working.
7. B.3's blinded review with the full shared fixture context supplied.
8. Part C's paragraph, then stop for review.

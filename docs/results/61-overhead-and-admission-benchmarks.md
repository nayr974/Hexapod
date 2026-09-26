# Task 61: overhead and admission benchmarks — GX1

Completed. Frozen bounds and schedule are in `bench/61/gx10-1/MANIFEST.md`.
No production source, environment or engine setting is changed by this task.

## Reconciliation

Task 60 author copies were archived before sync at
`/dev/shm/task60-author-before-61.tar` with a verified SHA256 sidecar. Every
overlapping bench file was byte-identical to planning's publication. The three
author result files were preserved in that archive, the tree fast-forwarded to
`d12d6e49`, and the unrelated Task 57 script/private qualification directory
were left untouched.

## Frozen ceilings

At most 250 tokenizer POSTs, 200 generation POSTs and 35 minutes measured work,
including all calibration, warm, failure and cancellation requests. The v1
manifest initially preallocated A160/B20/C20 tokenizer requests. Before any
live request, a mocked run through the actual assembly path counted 11 align,
0 ordinary-build and 5 reseal POSTs. A was therefore prospectively raised to
200 (144 transport plus a 56 profiling cap), leaving B20/C20 and 10 unused;
B80 generation allocation is unchanged. Before C's first live request, its
qualified production-path schedule raised C from 60 to 90 and reduced the
unused generation reserve from 60 to 30; the aggregate 200 ceiling was
unchanged. No retry-to-success.

Before the first live request, execution was split prospectively: A/B receive
the first independently restored hold (200 tokenizer, 80 generation, 25
minutes); C receives a later independently restored hold (20 tokenizer, 90
generation, 10 minutes) after its production-path actor is reviewed. This
keeps C redesign from delaying the already-qualified A/B measurement and does
not expand the aggregate ceiling.

## Offline qualification commands

Before the A/B hold, the bounded controls were run with the existing
interpreter and no live model requests:

```sh
PYTHONPATH=brain/src .venv/bin/python bench/61/gx10-1/checks.py
PYTHONPATH=brain/src .venv/bin/python \
  bench/61/gx10-1/admission_controls.py
PYTHONPATH=brain/src .venv/bin/python \
  bench/60/gx10-1/isolated.py \
  --out /dev/shm/hexapod-task61-isolated-control-1790069248
PYTHONPATH=brain/src timeout 60s .venv/bin/python \
  bench/61/gx10-1/assembly.py --mock \
  --out /dev/shm/task61-assembly-mock-default8-1790069906
```

The first two controls passed the body/oracle, premature-cache-plateau,
production-object admission and negative-sequence checks. The reused isolated
control passed six mocked requests and the actual onset-before-warm resume,
onset-during-warm abort, appraiser hold, foreground terminal, post-turn warm
and appraiser-resume sequence. The final command passed with 16 tokenizer
POSTs: align 11, ordinary build zero and reseal five, with 168 frozen turns,
five history blocks and zero drops. The compact checked-in receipt is
`bench/61/gx10-1/offline-checks.json`; full transient JSON remains at the two
listed `/dev/shm` paths for this boot.

## A/B measured window

The successful independently restored window ran from exact source
`8195aadf12a7c64248d81c499f861ed65a76bf46` and completed in 59.64 seconds.
The checked-in raw receipts are under `bench/61/gx10-1/ab3/`. It used 144
tokenizer POSTs for the transport schedule, 14 for assembly profiling and 31
generation POSTs for B. All request bodies and all three returned token counts
matched within every fresh/reuse pair.

Across 12 initialization calls, fresh-client wall time had a 43.73 ms median
and scoped reuse 34.67 ms, a reuse-minus-fresh difference of -9.06 ms. CPU
medians were 15.15 and 7.14 ms (-8.01 ms). Across 24 steady calls, wall
medians were 30.09 and 27.31 ms (-2.78 ms), and CPU medians were 5.01 and
2.32 ms (-2.69 ms). Those parenthesized values are differences between the
two arm medians. Using one initialization difference per case, the median
paired saving was 8.17 ms; using each case's mean of its two steady calls, the
median paired saving was 2.14 ms. These are loopback tokenizer-call costs,
not turn TTFT.

The actual isolated assembly path used nine tokenizer POSTs and 128.59 ms in
off-event-loop bootstrap/prelude alignment, zero tokenizer POSTs and 1.80 ms
in ordinary synchronous `build`, and five tokenizer POSTs and 159.43 ms in
off-event-loop history reseal. The frozen history contributed 168 individual
turns, sealed to six blocks with zero drops. The scoped client closed once.
This locates the measured HTTP saving in alignment/reseal preparation rather
than the ordinary turn assembly path.

## B — prospective budget v2

Both fixed profiles reached the full eligible cache target of 17,600 tokens.
Ordinary needed three preparation passes (`0, 17600, 17600`); continuation
needed four (`9600, 9600, 17600, 17600`), directly confirming why the earlier
two-equal-count rule was insufficient. All 12 pairs were eligible: equal
prompt/cache counts, body equality outside `thinking_token_budget`, terminal
completion, clean counter deltas and both quality oracles passing.

For ordinary completion (six pairs), budget-present minus budget-absent first
meaningful-token time had median -2.58 ms and mean -2.96 ms. Total time had
median -62.05 ms and mean -25.90 ms, with noisy pair deltas from -287.02 to
+369.98 ms. Correct ordinary outputs varied between 12, 15 and 22 completion
tokens because JSON whitespace differed, so those raw total-time differences
do not isolate decode speed. For fixed continuation (six pairs), all arms used
12 completion tokens; first-token difference had
median -0.80 ms and mean +0.14 ms; total difference had median -0.83 ms and
mean +0.73 ms. This is a null result at this sample size: carrying an explicit
budget of 21 while thinking is off produced no material latency or quality
change.

## C — private onset/admission

The independently restored C window ran once from exact source
`d7b74bba703e87df1864896f9e7071960fe64a27` and runner SHA256
`b3d7f9c6…f8622`. It started at 10:56:00Z as
`hexapod-task61-c.service`, invocation
`59d936bc5f28485a9022a15ca5d9248a`, with `MemoryMax=768M`,
`RuntimeMaxSec=840s`, `TimeoutStopSec=240s`, `KillMode=control-group`, a
600-second child ceiling and independent `ExecStopPost` restoration. The
fresh output was `/dev/shm/hexapod-task61/c-d7b74bba`; no engine boot or
configuration changed.

All twelve prospective warm bodies were constructed before live generation.
The six planned pairs each matched exactly at 19,086 tokens. The separate
expiry preflight then made one live generation POST: a warm deferred during
onset, resumed exactly once after a simulated private-clock advance of 31
seconds, retained all 168 public-history rows, and completed normally in
4.065 seconds. This is live HTTP lifecycle evidence with simulated expiry
time, not evidence for 31 seconds of real voice TTL.

The first measured enabled arm proved the functional cancellation sequence.
The initial warm received HTTP 200 and an exact idle-to-running engine witness
before any meaningful content. Onset followed at monotonic
`1063441.620530010`; local cancellation was recorded at
`1063441.644290176`, 23.760 ms later and 2,977.947 ms before foreground
submission. The 3,001.707 ms onset-to-submit lead was within the frozen
tolerance. The foreground reached `FINAL`, the obsolete warm was dropped,
two replacement-warm passes reached a stable 17,600-token cache, and one
held appraiser ran after release.

The arm then failed the frozen strict quality oracle. The model returned
`I will use the most recent explicit correction for Cedar's locker.` followed
by `{"locker": 23}`. The recalled fact was correct, but the extra prose
violated the requested JSON-only format. The result is a format failure, not
memory loss or a wrong locker fact. The foreground used 19,125 prompt tokens,
17,600 cached tokens, 22 completion tokens, 2,290 ms stored TTFT and 3,120 ms
stored total time; transport first-content minus dispatch was 2,284.017 ms.
Those timings are one failed-quality arm and are not an admission-performance
estimate. C has zero eligible matched pairs, so it establishes no comparative
latency gain.

The C foreground used the production `RunEngine` wrapper: thinking disabled,
96 maximum output tokens and no explicit temperature. Task 60/B's frozen
quality body instead used temperature zero and a 384-token cap. The full
production bootstrap also carries conversational response instructions. These
are observed wrapper differences that can explain why prose was possible;
this run does not isolate their causal contribution and the oracle was not
changed post hoc. Every live initial-warm body matched its pre-tokenized SHA;
the adapter recorded the full history in the first body and the frozen cache
namespace in every warm/foreground body. The caller's stronger all-body
history loop was skipped when the adapter asserted, and raw bodies were not
persisted, so full-history presence in every later body cannot be claimed.

The window stopped after the failure with exactly 12 `/tokenize` POSTs and six
generation POSTs: one expiry, one cancelled initial warm, one foreground, two
replacement warms and one appraiser. Counts are the line counts of the
fsynced `tokenize-tickets.jsonl` and `post-tickets.jsonl`; there was no retry.
`GeneratorExit` annotations after streams that also have `normal_terminal`
are client generator closure after terminal data, not engine errors. The
appraiser hold is the synchronous `MindLoop.hold` callback seam used by the
private harness, not measured sustained audio playback.

Both producers were restored at 10:56:30Z. Final verification found brain,
perception and `hexapod-memwatch-qwen38-flash.service` active; the C transient
unit inactive; `/v1/models` HTTP 200; the same engine container
`7908ecbe…43762`, start `09:45:52.216695425Z`, running with restart count zero;
15,277,916 KiB available, 3,989,240 KiB free and zero current memory PSI.
Small raw artifacts, the full offline qualification receipt, failing-control
receipt, actor log, memory trace and final state are preserved under
`bench/61/gx10-1/c-failure/`; private SQLite databases are intentionally
omitted.

## Pre-admission failure and recovery

The first announced actor refused before any POST because the current engine
had already been stopped at 09:22:25Z. Its unchanged memwatch recorded five
consecutive samples with MemFree about 1.15 GiB while MemAvailable fell from
10,239 to 10,225 MiB, then issued the clean stop; `NV_ERR_NO_MEMORY` count was
zero. Container anonymous memory had grown by about 3.4 GiB over the preceding
22 minutes while the driver estimate stayed flat. This is bounded evidence of
CPU-side serving growth, not proof of a specific cache or allocator cause.

One reviewed unchanged recovery boot started at 09:45:52Z and reached SERVE at
09:54:33Z with block 1,600, 13.55 GiB available KV cache, 1,054,637 KV tokens
and 4.02x maximum concurrency. The boot actor restored `unless-stopped`, the
unchanged memwatch and both producers. Chronologically, `/dev/shm/hexapod-task61/ab`
is the pre-recovery gate refusal; after recovery, `ab2` refused before any POST
when it observed the expected onset RuntimeDirectory removal at producer stop.
The phase-aware guard was then
corrected to allow only that verified removal while still rejecting busy,
incremented or reappearing writers; `ab3` is the successful run.

After restoration, container `7908ecbe…43762` is running from
`2026-09-22T09:45:52.216695425Z`, restart count zero, `unless-stopped`, and
`/v1/models` returns 200. Brain, perception and the unchanged memwatch are
active. The immediate final snapshot had 15.0 GiB available, 4.4 GiB free and
zero current memory PSI.

The durable evidence is in `bench/61/gx10-1/recovery/`: full watch output
through the stop, both refused A/B actor logs, the refused recovery preflight,
the successful recovery actor, and a final state snapshot. SHA256 values are
`764a4126…a7d6a` (watch), `f2c63cee…f70f` (initial gate),
`ec38e32b…8dae` (onset guard), `2a6150a1…2511` (recovery preflight), and
`74d02a83…a98` (successful recovery). The stop query was the watch's own
per-second `/proc/meminfo` trace; final state used `docker inspect`,
`systemctl --user is-active`, loopback `GET /v1/models`, `/proc/meminfo`,
`/proc/pressure/memory`, `docker top -eo pid,ppid,rss,comm`, and the exact
container cgroup's `memory.current`/`memory.stat`.

The recovery command used the reviewed `boot_actor.py`, frozen `plan.json` and
`candidate-reviewed.json` in `hexapod-d9d10-policy.service`, with fresh tmpfs
logs, `MemoryMax=256M`, `RuntimeMaxSec=1500s`, and independent producer
restoration. The successful A/B command used `hexapod-task61-ab.service` with
`MemoryMax=768M`, unit/actor ceilings 1,740/1,500 seconds, direct interpreter,
and `ExecStopPost` restoration. Request counts are exact sums of durable
dispatch tickets for A (144 transport + 14 assembly) and retained generation
rows for B (7 preparation + 24 measured = 31).

During publication, a soft restack onto the disjoint Task 63 brief staged that
new brief as a deletion because it was absent from the old working tree. The
next commit restored the exact `18d2a367` blob. Subsequent pushes stage explicit
paths and review cached filenames before committing.

C completed as the single fail-closed window described above. No replacement
run was made.

## Correction, 2026-09-26: the recovery boot's own 1 Hz record was never committed

The section above reports "one reviewed unchanged recovery boot started at
09:45:52Z and reached SERVE at 09:54:33Z", and says the durable evidence is
`bench/61/gx10-1/recovery/`, whose watch output is `memwatch-through-stop.log`.
**That file is the record of the STOP, not of the recovery boot.** It is 414
lines from 08:49:14 to 09:22:27, and it ends twenty-three minutes before the
boot this section reviews began.

The recovery boot's own record — 4,209 lines, **09:45:52 to 15:23:36** — is now
committed at `bench/61/gx10-1/recovery2/memwatch.log`. Neither file is a prefix
of the other; they are different runs. Across the load `driver=` goes 3,272 to
95,265 MiB and `avail=` 116,575 to 18,084 MiB.

**Every figure in this section about the recovery boot's memory was therefore read
from a record that does not cover it.** The SERVE time, the block size, the KV
cache figures and the concurrency all come from the boot's own log and stand; the
memory statements attributed to "the unchanged memwatch" during and after recovery
are bounded by 09:22:27 unless they are re-read from `recovery2/`. The "immediate
final snapshot had 15.0 GiB available" is a snapshot and is unaffected.

It was recovered from `/dev/shm/hexapod-task61/recovery2/` four days after it was
written, while sweeping that tmpfs under a criterion that removes a scratch
directory only when the last commit touching its `bench/NN/` is later than the
directory's newest mtime. That clause is the only reason this file still existed:
the directory's newest mtime (15:23:36) was later than the last `bench/61/` commit
(11:00:03), so the sweep kept it instead of deleting it.

**The container log from the same boot is NOT committed and NOT in the archive.**
**IT WAS DELETED UNREAD ON 2026-09-26 AT 14:49Z, BY ACCIDENT, AND IT IS NOT
RECOVERABLE.** It had been at
`/dev/shm/hexapod-task61/recovery2/archive/qwen38-flash-20260922T152333-container.log`
(672 KB, 3,000 lines), held for Ryan to decide because an engine's container log
can carry request text and a grep of three key names returning zero is not a
proof of absence. A move of it to `~/bench-archive/61/` was attempted earlier that
day and **denied by this session's own PII guard**, which was the correct outcome
for an unread file of that kind.

It was then destroyed by a tmpfs sweep of this box's scratch directories. The
sweep's rule was: remove a directory only when `docs/results/NN-*.md` exists AND
the last commit touching `bench/NN/` is later than the directory's newest mtime,
so that nothing inside it postdates what was kept. **That second clause was the
only thing protecting this file, and committing the memwatch record above is what
invalidated it**: commit `63941f6b` at 2026-09-26T12:53:00Z set the last commit
touching `bench/61/`, which is later than the directory's 2026-09-22 contents, so
the directory that had been KEPT twice for exactly this reason now passed and was
removed with the log inside it.

The deletion matches what the planning session had recommended to Ryan, but the
decision was his to make and it was taken by accident instead. Nothing else was
lost: the memwatch record is committed above, and no other held artefact existed.
**The rule this earns: a criterion cannot protect a file when the actor applying
it is also moving the quantity the criterion reads.** A hold belongs on an
explicit list checked independently of any sweep rule, not on a timestamp
comparison the sweeper's own commits change.

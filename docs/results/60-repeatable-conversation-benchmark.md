# Task 60: repeatable conversation benchmark — GX1

Completed, 2026-09-22. Both frozen engine arms and isolated component tracks ran; the current engine and original producers were restored. The larger batch/sequence configuration regressed one-warm latency and increased three-warm preparation cost, with no observed objective or blinded quality difference. Frozen inputs and reusable
harness are under `bench/60/gx10-1/`; independent review is
`60-benchmark-review-gx10-2.md`.

## Frozen suite and checks

`MANIFEST.md` fixes requests, ceilings, keep rules, deviations and rubric before
any generation. `freeze.json` records 90 tokenization requests: ordinary
~18,964 tokens, long history28,760; independently namespaced paired inputs have
equal actual token counts. Immutable production bootstrap remains whole and
may be shared in cache. Public synthetic Harbor/Cedar/Birch history has explicit
corrections and source documents. No real session content is read into prompts.
Fixture canonical hash:
`4fa394584f833bd07da0a25bec58579f3ff21f8cb84dca61e70af464ba63e48a`.

`checks.py` tests wrong/missing/contradictory/duplicate JSON, malformed and wrong
ID tool calls, empty/incomplete/truncated streams, impossible cache/timing/
completion counts, content versus tool-only SSE and idempotent unit restoration.
Strict JSON assertions are an explicitly constrained subset, not a claim that
natural-language synonyms are wrong. Open generated-history conversations have
separate blinded rubric anchors and are planned in each controlled run.

`isolated.py` offline passed with actual Brain/ContextAssembler/ModelGateway/
RunEngine/MindLoop and private SQLite/onset. Evidence `offline-components-v3.json`:
6 mocked gateway requests; warm held before onset, expiry resumes exactly once,
mid-warm abort, real in-process foreground admission, appraiser held then resumed,
post-turn repeat warm completed. A new foreground intentionally drops the obsolete
deferred warm; post-turn rewarm is separately recorded. No brain lifespan, robot
socket, audio service or external tool is started. HTTP transport is mocked in
this evidence. It is not yet a real-engine prefill-cancellation measurement.

## Initial live attempt: ambient producers present

Executed 08:01Z in `hexapod-task60-initial.service`, MemoryMax768M,
RuntimeMax600s, command `uv run --offline --no-sync python
bench/60/gx10-1/run.py --out /dev/shm/hexapod-task60/initial --label initial
--quality-only`. It used the uncommitted harness; exact source file hashes and
HEAD are captured in identity.json, and this deviation is explicit. No service
was stopped. Evidence is under `initial/`.

One generation request was sent (query: `len(rows)` from initial/rows.json),
answering Cedar opening date correctly. First content10,291.93ms, completion
10,694.86ms, cached0. This row is excluded from clean timing: engine remained
busy at completion and prompt/generated total counters disagreed. Next
admission refused ambient load; no retry. Status at08:01:36Z records1 POST.
This is not a speed estimate or a model comparison. Controlled producer hold
is required to obtain matched rows; do not substitute natural robot conversation.

## Prepared controlled window (subsequently executed)

`window.py --window /dev/shm/hexapod-task60/window1` produces the tested dry-run
manifest. It preserves engine state, requires tracked clean revision, stopped
test writer, installed-unit byte equality/no-op and effective readback, then
reads all three gate clauses immediately before stopping exact brain/perception
units. Both originally active units restore via finally and independent
ExecStopPost. Real component integration is refused unless both producers are
inactive and boot identity/onset remain unchanged. Planning announcement is
required before `--execute`. Whole-tree offline tests passed: 5830 passed, 13 live/slow deselected, 1 expected failure, 181 warnings, 218.33s. Row-key lint passed. Exact log and receipt are committed. The child uses the existing venv interpreter directly; failure/timeout is terminated and reaped before restoration. Fault controls prove restoration attempts both units even when the first fails.

At this preparation checkpoint, no baseline container operation had happened in Task60. The retained baseline
and current candidate remain unchanged. The later swap/restore protocol must
be separately tested and announced before that comparison is run.

## Watchdog stop and bounded recovery

At08:08:57Z the announced window refused models connection before stopping any
producer or sending a request. Inspection found the candidate had been stopped
by its existing watchdog at08:03:02Z. At08:03:00 the fifth low-free sample read
MemFree827MiB/MemAvailable10,213MiB, crossing the unchanged free<2GiB with
available<10GiB rule. Docker exit0, OOMKilledfalse. This overlapped our offline
suite (08:02:11–08:05:50); the allocation responsible is not isolated. It is a
Task60-associated operational failure, not an engine benchmark result. The
original available-only benchmark guard would not catch this threshold shape.

Planning announced recovery. One unchanged-candidate restart ran through the
reviewed Task59 boot actor, with producers held, fixed watchdog thresholds and
automatic original producer restoration. Task60-owned pytest temporaries481MiB
were removed after preserving results; no model/cache files were changed.
No further broad offline suite will run beside this live engine in this task.

New engine StartedAt08:11:23.196380312Z, SERVE08:19:52.477469621Z; policy actor
succeeded08:19:54Z, both producers restored active. Same candidate/image/argv,
block1600; this boot allocated KV13.35GiB/1,037,969tokens/3.96x at262144.
Gate at08:20:18Z: current nonterminal0, engine errors since new SERVE0,
models200 (queries in run.py gate and retained identities). Brain health200;
startup warm3 passes reported incomplete_at_cap, so not claimed fully cached.
Evidence/scripts are in `recovery/`; full reviewed actor logs remain
`/home/ryan/bench-archive/60/recovery-20260922T0811Z/`.

Benchmark guard amended BEFORE controlled measurements: refuse if available<4GiB
or free<2.5GiB AND available<11GiB; save per-second free/available/cache/shmem/PSI.
This adds margin to the actual watchdog without changing its thresholds.
Boundary controls passed (three admitted/three refused), SSE/restoration controls
repassed, and isolated offline sequence repassed. Production source/tests did
not change, so the completed full-tree test result remains applicable; no second
broad run was performed. The integrated track now also retains attempt/ledger
on failure and monitors the same memory margin during streams.

## Current engine: controlled measurements complete

At revision86d977ff, the announced `hexapod-task60-window.service` held only
brain/perception and ran the frozen144-request schedule, followed by6 actual
isolated-component requests. HTTP schedule completed08:28:45Z; original
producers restored08:28:54Z. Post-restore gate08:29:34Z passed all clauses,
brain health statusok/warmok. Current engine remained unchanged throughout.
Evidence: `bench/60/gx10-1/current/` (all outputs/chunks/cache/metrics/load,
identity, pairs, summary, unit receipt and component ledger). Driver580.173.02.

Counts are computed by `Counter((r['kind'],r['objective_pass']) for r in rows)`:
96 intentional one-token warm probes;24 budget measurements,12 warm-policy
next-turn measurements,9 fixed quality cases,3 generated-history turns. All45
objective-scored answers passed. All144 request rows passed their individual
load/usage/completion checks; warm length endings are explicitly expected probe
caps, not passing quality answers. Tool-only completion is separately measured.

All12 budget pairs (6 ordinary completion,6 fixed assistant-continuation)
were excluded by the prospective stability rule. Each arm showed the cache
trajectory9600,9600,17600 across its three warms, followed by measured17600.
Measured prompt/cache counts matched, but the final two *warm* counts differed.
The formal budget effect is inconclusive; no retrospective keep-rule change,
extra warm or preferred-result retry was made. These are complete requests,
not production request1 clause-abort/continuation or audio timings.

All6 warm1-versus-warm3 pairs had matched starting cache and no exclusions.
Three warms versus one: median next-turn first content0.873s versus4.011s;
mean paired delta−3.142s, descriptive pair-bootstrap95% interval[−3.152,−3.134]s.
Median completion1.556s versus4.563s; mean paired delta−3.046s.
Median total warm work8.919s versus4.040s; mean paired extra cost+4.874s.
Thus warm+completion work grew by1.827s on average while the following turn
started sooner. This is six synthetic paired repeats on one engine, not a
stable p95, audio-latency claim or batch/sequence engine comparison.
Individual deltas and deterministic resampling are retained by analyze.py.

The actual-component real-engine track passed6 gateway requests with its own
store/onset: held warm sent0 calls while held, expiry resumed exactly once,
onset during warm caused a local abort, foreground RunEngine completed,
post-turn rewarm completed, and appraiser held/resumed exactly once. Its
transport onset event precedes HTTP send, so it does **not** prove an accepted
engine prefill was cancelled. No external tool/audio/robot effect occurred.
`offline-reseal.json` additionally records actual Brain.reseal_history, history
preservation and rewarm/no-op behavior with mocked counter/gateway; alignment
and cost there are explicitly not real-engine measurements.

## Retained baseline window preparation (subsequently executed)

Exact script swap.py, dry-run swap-dry-run.json, controls swap_checks.py and
swap-checks.jsonl are published for planning announcement. Retained baseline
654c40bd… (batch2048/seq4) and current7908ecbe… (batch8192/seq8) are named by full
IDs in the script. The unchanged Task59 actors and watchdog perform both boots;
no rebuild/mount/model changes. Frozen144+at-most10 component requests repeat
on baseline, then current is restored before original producers restart.

Independent SERVICE RuntimeMax5700s, TimeoutStopSec1700s and exact ExecStopPost
allow the bounded restoration boot. Reentry while current is loading waits
for the same recorded actor instead of launching a duplicate; idempotent names
are checked before rename. An intent file without a launched actor fails
explicitly. A failed current restoration leaves producers held and reports the
failure for active recovery; it never claims completion with an unready engine.
Planning subsequently announced this tested manifest/revision and the window below executed.

## Both engine arms measured

The retained baseline completed its frozen144 HTTP requests at08:49:03Z and
its actual isolated-component sequence passed6 requests. Counts from
`Counter((r['kind'],r['objective_pass']) for r in rows)` match current exactly:
96 capped warm probes,24 budget measurements,12 warm-policy next turns,
9 quality cases,3 generated-history turns. All45 objective answers passed on
each engine; no individual load/usage/completion exclusions on either controlled
arm. Initial ambient attempt remains separate and excluded. Total real generation
requests:1+144+6+144+6=301, below317; no preferred-result retries.

Per-scenario objective results (one fixed case per engine; repeated arithmetic
performance answers are counted separately above):

| Scenario | Baseline | Current |
|---|---|---|
|Remembered opening date|pass|pass|
|Corrected current locker|pass|pass|
|Reference/owner resolution|pass|pass|
|Constrained inventory arithmetic|pass|pass|
|D1/D2 synthesis and attribution|pass|pass|
|Unanswerable badge serial|pass|pass|
|Long-history recall|pass|pass|
|Tool selection and exact arguments|pass|pass|
|Supplied tool-result use|pass|pass|

Both arms'12 budget pairs were excluded by the same original warm-stability
rule. Baseline warms progressed9600→16000→17600 cached tokens; current progressed
9600→9600→17600. Both measured budget requests ultimately cached17600, but the
last two pre-measurement warm counts differed. No budget-field speed estimate is
claimed from this protocol. These trajectories are mechanism evidence, not a
retroactive replacement keep rule.

### Cross-engine warm-policy comparison

Six fresh namespace pairs per policy; initial warm cache9600 on both engines.
Final next-turn cache is an outcome of the fixed warm protocol: after1 warm,
baseline16000 versus current9600; after3 warms, both17600. The comparison below
therefore measures the whole warm policy, not prefill speed at equal final cache.
Current-minus-baseline deltas and descriptive pair-bootstrap intervals are in
`engine-comparison.json`; analysis rules were prepared before baseline output.

| Fixed warm policy / metric | Baseline2048/4 median | Current8192/8 median | Mean paired current−baseline |
|---|---:|---:|---:|
|1 warm: next first content|1.670s|4.011s|+2.346s|
|1 warm: next completion|2.217s|4.563s|+2.298s|
|1 warm: preparation cost|4.643s|4.040s|−0.601s|
|3 warms: next first content|0.867s|0.873s|+0.007s|
|3 warms: next completion|1.543s|1.556s|+0.009s|
|3 warms: preparation cost|7.184s|8.919s|+1.744s|

For one warm, first-content mean regression is+2.346s, descriptive95% paired
bootstrap[+2.333,+2.356]s. For three warms, first-content mean delta+0.007s has
interval[−0.003,+0.018]s; no clear gain. Total warm+completion work is greater on
current by+1.697s afterone warm and+1.753s afterthree warms on average.

Larger batch/sequence configuration is therefore **not an across-the-board
conversation speed improvement** on this suite. It saved time in the initial
warm but made one-warm cache progress worse and required more total preparation
for equivalent three-warm next-turn latency. No quality regression appeared in
the objective checks. No seq8 concurrency benefit can be inferred from this
serial workload or from the single bounded cancellation sequence.

Cold quality cases show the other side of the tradeoff, at n=1 each: remembered
date first content7.667s current versus9.408s baseline, both cached0; tool-only
first-tool event8.110s versus9.546s, both cached0. These are descriptive single
observations, not repeated speed estimates. The longer-history and supplied-tool
result timing comparisons are excluded for differing request-local cache counts
(9600/12800 and17600/19200 current/baseline respectively); their quality results
remain visible. Warm/cold cases must not be pooled into one headline latency.

The engine treatment is combined batch/seq/capture configuration, not an isolated
individual flag. Boots ran in fixed order with no repetitions of the boots,
and their profiled KV capacities differ (current13.35GiB baseline14.79GiB).
The six namespace pairs estimate variability within these boots, not across
boot order, thermal state or deployment days. No stable p95 or acoustic result
is claimed. Model revision, full262144 context, production bootstrap and useful
history were retained. No configuration change is selected from this benchmark;
restoration returns the pre-test serving configuration, as announced in the window.

## Independent quality review

The combined arm-blind synthetic conversation artifact was generated after both
tracks finished, before decoding the reviewer mapping. Two conversations of
three chronological turns each, shuffled opaque IDs, frozen rubric/facts, no
arm/timing labels. Mapping stored separately. Planning coordinates GX2 review;
objective JSON assertions remain separate from that rubric. Published review: `60-blinded-conversation-review-gx10-2.md`. After the still-blinded context supplement, both conversations score2/2 on factual consistency, reference continuity, relevance and natural personality. The original1/2 factual ratings remain preserved: the abbreviated reviewer facts omitted the fixture’s explicit “provisional” and “equipment” wording. Shared source excerpts resolved that omission before mapping reveal; outputs and rubric did not change. Mapping was decoded only after reading the published addendum: current=`01ee02ba29b5`, baseline=`58a83262a7d5`. Two three-turn conversations do not establish broad personality fidelity or general quality equivalence.

## Final restoration

Current engine StartedAt08:49:14.56790595Z, SERVE08:57:55.615063068Z; both producers restored08:58:02Z, swap supervisor inactive. Final read08:59:01Z: models200, no current nonterminal run, no engine-side errors since new SERVE, brain statusok, warmok; restart policyunless-stopped, memwatchactive, retained baseline stopped. Final production warm used3 passes and remained incomplete_at_cap (prompt17453/cached16000); readiness is not a claim of full cache coverage. No production environment/model/context/history knobs changed. Actual final block/KV lines follow:

- `2026-09-22T08:57:06.908732558Z (Worker pid=249) INFO 09-22 08:57:06 [interface.py:915] Setting attention block size to 1600 tokens to ensure that attention page size is >= mamba page size.`
- `2026-09-22T08:57:25.510680834Z (Worker pid=249) INFO 09-22 08:57:25 [gpu_worker.py:693] Available KV cache memory: 13.03 GiB`
- `2026-09-22T08:57:25.686013172Z (EngineCore pid=175) INFO 09-22 08:57:25 [kv_cache_utils.py:2258] GPU KV cache size: 1,013,724 tokens, Maximum concurrency for 262,144 tokens per request: 3.87x`
- `2026-09-22T08:57:55.615063068Z (APIServer pid=1) INFO:     Application startup complete.`

Final readback and boot evidence are in `restoration/`. The live watchdog log was copied as a dated snapshot; no active log inode was staged. No further model calls were made for analysis or review.

## Planning publication closeout

The GX1 task encountered a model-capacity error after measurements and runtime
restoration, before its final commit. Planning copied the intended small result
files and evidence to Windows, verified each SHA256 against the GX1 original,
reviewed the comparison and published them. No runtime operation was repeated.
The GX1 author's working copies remain in place; future synchronization must
reconcile those already-published copies without including unrelated files.

Independent planning read at 2026-09-22T09:00:26.908990Z confirmed candidate
7908ecbe… running with StartedAt 08:49:14.56790595Z and restart policy
unless-stopped. Brain, perception and watchdog were active; the model endpoint
returned 200. Commands: `docker inspect qwen38-flash` (selected State/Id/policy
fields only); `systemctl --user show UNIT -p ActiveState -p MainPID -p NRestarts`
for brain.service, perception.service and hexapod-memwatch-qwen38-flash.service;
GET `http://127.0.0.1:18300/v1/models`. These independently corroborate the saved
08:59 final-state receipt; they are not extra inference requests.

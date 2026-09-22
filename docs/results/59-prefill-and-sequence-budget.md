# Task 59: prefill/sequence budget qualification

## Prepared, not executed — 2026-09-22 06:58Z

Task brief read: `docs/tasks/59-prefill-and-sequence-budget.md`.
Task57 source commit: `8df78fac` (5830 passed, 13 explicitly excluded live/slow,
1 xfailed; final row-key lint 20 registered files clean). Reviewed source hashes
match the tested tree. Source/test writers settled. The staged-publication env
editor and A+D/C/B rollback details are in results57. No environment edit,
restart or outage has yet occurred.

D9/D10 local qualification and its false-default correction are recorded in
`docs/results/model-performance-d9d10-gx10-1.md`. Source and candidate:

- Source `654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176`,
  canonical qwen38-flash, unchanged task58 boot3.
- Candidate `7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762`,
  qwen38-flash-d9d10-654c40bdb5f6, created/stopped, restart=no, never started.
- Private record `/home/ryan/Repos/Hexapod/bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z`;
  plan.json and candidate-reviewed.json remain private/untracked. Their SHA256s
  are in the committed sanitized qualification summary, not their contents.

At 06:58:06Z: current nonterminal runs0, engine errors since old SERVE0,
/v1/models200. This is a preparation reading, **not the immediate outage gate**.
Brain active MainPID1383586; perception active PID215790; memwatch active
PID1432668, transient. Perception is an engine-side ambient producer; preserve
its active state and hold it through its unit during the future outage. Restore
it afterward. No other service is implicitly authorized for stopping.
Brain's installed unit matches the repository exactly: installation **no-op**.
Engine, model/context/history and perception settings remain unchanged.

## Exact prospective cutover and rollback together

These commands are review material. Root dispatches the announced A+D brain
publish first (`BRAIN_PREFIX_WARM_MAX_PASSES=1`, `BRAIN_VOICE_ADMISSION=0`), then
separately announces the one engine outage. Do not execute this section before
that dispatch. Each operation stops progression on failure. Read clean
brain/tests, expected revision/writers, all three gate clauses and engine
identity in the same tool invocation immediately before the first service stop.
Revalidate the candidate and original mounted-file receipts first:

```sh
repo=/home/ryan/Repos/Hexapod
tool="$repo/deploy/model-performance-d9d10"
record="$repo/bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z"
old_id=654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176
new_id=7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762
rollback_name=qwen38-flash-rollback-654c40bdb5f6
PYTHONDONTWRITEBYTECODE=1 python3 "$tool/live_plan.py" check-stopped \
  --plan "$record/plan.json" --receipt "$record/candidate-reviewed.json"
```

At the announced gate, preserve unit states and a private env backup, create
one private small-log directory `window=/home/ryan/bench-archive/59/<UTC stamp>`,
and require all preceding checks before these commands:

```sh
systemctl --user stop brain.service
systemctl --user stop perception.service
systemctl --user stop hexapod-memwatch-qwen38-flash.service
docker stop -t 30 "$old_id"
docker rename "$old_id" "$rollback_name"
docker rename "$new_id" qwen38-flash
systemd-run --user --unit=hexapod-d9d10-policy --collect \
  --service-type=exec --expand-environment=no \
  -p RuntimeMaxSec=1500s -p TimeoutStopSec=45s -p MemoryMax=256M \
  -p StandardOutput=append:"$window/policy.log" \
  -p StandardError=append:"$window/policy.log" \
  --setenv=PYTHONDONTWRITEBYTECODE=1 \
  /usr/bin/python3 "$tool/boot_actor.py" \
  --plan "$record/plan.json" --receipt "$record/candidate-reviewed.json" \
  --log-dir "$window"
```

The actor owns start, watchdog launch/monitoring, 1200-second readiness ceiling,
policy application/readback and failure-stop in its separate service cgroup.
Read policy log/unit/watchdog at +60s latest and at least each minute afterward.
No engine start is delegated to a disposable harness waiter. Verify actual
post-SERVE model/revision, block/KV, argv, memory/pressure, loopback listeners,
watchdog and restart policy before restoring traffic. Do not force block1600
if the boot reports otherwise, and do not shrink context/history to fit.

Task59 permits at most three independent text-only sanity requests, one each
for arithmetic, a factual response and summary of a supplied short paragraph.
Prepare exact small bodies before sending, preserve model/thinking/text-only
shape, set finite completion/time ceilings, record identities/outcomes, and
claim only sanity coverage. No user-session/Pi request or broad benchmark.
After acceptance, restore the previously active producers/brain through units,
then announce separate C (`1,1`) and B (`3,1`) brain stages with fresh gates.

If candidate qualification fails, inspect unit/candidate state first; stop the
policy actor and watcher through their named units if still present/active.
Stop only the recorded candidate ID if it is running, preserve the baseline,
and restore canonical naming before launching rollback:

```sh
# Run only for confirmed existing units; absent collected units must be
# established exited, not replaced with pattern-kills.
systemctl --user stop hexapod-d9d10-policy.service
systemctl --user stop hexapod-memwatch-qwen38-flash.service
# If the recorded candidate is running:
docker stop -t 30 "$new_id"
docker rename "$new_id" qwen38-flash-rejected-7908ecbe0d0a
docker rename "$old_id" qwen38-flash
systemd-run --user --unit=hexapod-d9d10-rollback --collect \
  --service-type=exec --expand-environment=no \
  -p RuntimeMaxSec=1500s -p TimeoutStopSec=45s -p MemoryMax=256M \
  -p StandardOutput=append:"$window/rollback-policy.log" \
  -p StandardError=append:"$window/rollback-policy.log" \
  --setenv=PYTHONDONTWRITEBYTECODE=1 \
  /usr/bin/python3 "$tool/boot_actor.py" --rollback \
  --plan "$record/plan.json" --receipt "$record/candidate-reviewed.json" \
  --log-dir "$window"
```

Read rollback log/unit/watchdog on the same schedule. The rollback SERVICE owns
the entire retained-source start/watchdog/readiness/policy sequence. Re-read
actual post-SERVE identity/block/error gate; restore brain env/pin and previously
active producer states before restoring traffic. Partial cutover failures must
be resolved from exact IDs/current names, not by blindly repeating all renames.
No source/model/cache deletion. No force-push or destructive reset.

## Remaining readiness gates

Commit/push confirmation and clean final revision; announced A+D publication
and readback; separate root-announced engine outage; immediate quiet gate and
candidate/file identity revalidation. Startup/correctness/performance and
post-restore C/B outcomes are **not yet measured**. Naturally occurring ordinary
turns are later observational evidence; absence of new turns must not delay
restoring service. No conversational quality or latency gain is claimed here.


## A+D stage accepted, 07:01:42Z

Published revision33ad5b3179ee2d0a83d85d97bbaa820542984f24, unit-install no-op,
maxpasses1/admission0. Brain active/ready, MainPID2750911/worker2750914; passive
boot block/model verification agrees; one mic socket reconnected (no audio yet).
Only the two stage keys changed in the private env. Immediate and post gates
passed; engine remains the original boot. Exact readings and the legacy
/models snapshot-unknown warning are detailed in results57 and sanitized evidence
under `bench/59/gx10-1/ad-publication-20260922/`. No speedup is claimed.

Planning subsequently announced/authorized the engine outage, known three-shape
sanity check and restoration of A+D traffic. C/B remain off until their own
later announcements. The next entry will record the actual outcome.


## Engine accepted and A+D traffic restored, 2026-09-22 07:17Z

Planning announced the outage before execution. Immediately before the first
stop, own SERVICE `hexapod-task59-cutover` rechecked revision
**8ca743dec90ecac6f36d2666190d6f300e91f633**, pushed upstream, tested source hashes,
clean brain/tests, sole writer lock, installed-unit no-op, original private
plan/candidate receipt, source and all mounted-file receipts, and all three
quiet-gate clauses together. Evidence: `bench/59/gx10-1/engine-cutover-20260922/`.
`preflight.json` and `boot-dispatch.json` retain exact times, commands and IDs.

Stopped brain, perception and prior memwatch through their units, then stopped
the exact old container, retained it as
`qwen38-flash-rollback-654c40bdb5f6`, and renamed the candidate `qwen38-flash`.
The cutover SERVICE had RuntimeMaxSec240/MemoryMax256M; no operation was left
only in a foreground waiter. The separate reviewed `hexapod-d9d10-policy`
SERVICE (invocation `d1b414feec614fe298f1a5ad9f29dd86`) owned boot, watchdog,
readiness, policy and failure-stop with RuntimeMaxSec1500/MemoryMax256M and
its internal1200-second boot ceiling. First read was within60s, and subsequent
reads remained within a minute; progress was reported through shard load,
profiling, autotuning and readiness. No rollback was needed.

Candidate start **07:05:41.774472116Z**, exact SERVE
**07:16:06.320104865Z** (about10m25s). Actual runtime:

| Field | Observed |
| --- | --- |
| Container | 7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762 |
| Image | sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a |
| Model/revision | local-inference-lab/Qwen3.8-Flash-Next-NVFP4 @7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd |
| vLLM/runtime | 0.1.dev20073+g8e685d198; original MiaAI e74e7af9 modules retained |
| Context / MTP | 262144 / off |
| Seqs / batch | 8 / 8192 |
| Captures | 1,2,3,4,5,6,7,8; mode0/FULL_DECODE_ONLY |
| Attention block | **1600**, engine boot line; brain pin retained |
| KV | **13.15 GiB / 1,022,816 tokens / 3.90x at262144** |
| Policy/watchdog | unless-stopped read back; memwatch active PID2757238 |
| Restart count | 0 |

The KV pool is smaller than baseline14.24GiB/1,109,187 tokens/4.23x. Sequence
slots8 do **not** mean eight simultaneous full-context262144 requests: the boot's
full-context concurrency is3.90x. The configured useful context262144, brain
history max_blocks8, prefix1600, model/precision, recall/personality/perception
settings were preserved. No module rewrite, model read/hash/download, docker exec,
third-party edit or cross-box operation was performed.

`boot-acceptance.json`: complete intended argv readback, original module receipts,
block/model/revision agreement, no post-SERVE errors, /v1/models200, watchdog and
policy. Independent TCP listener read found API127.0.0.1:18300 and loopback
internal sockets. Only pre-existing SSH22 and RDP3389 listeners were nonloopback
while brain was stopped; the actor independently rejected added nonloopback
listeners. Available memory at acceptance18,785,596KiB (~17.9GiB).

### Three authorized sanity shapes, no benchmark

Bodies were frozen before sending in `sanity-bodies.json`, text-only system/user,
thinkingfalse, priority0, no tools/session/robot connection, caps16/16/64 and
60-second request timeouts. Own SERVICE `hexapod-task59-sanity`,
RuntimeMaxSec210/MemoryMax256M, made exactly **three** requests with no retry:

| Shape | Result | Completion tokens | Wall seconds |
| --- | --- | ---: | ---: |
| 17+25 | 42 | 3 | 1.407 |
| Capital of France | Paris | 2 | 0.761 |
| Supplied workshop paragraph | One sentence preserved Thursday,10a.m.,library | 21 | 1.400 |

All finished normally with reasoning_tokens0. Exact synthetic responses/usage
are in `sanity-results.json` and `sanity.txt`. These tiny whole-request wall
times are neither first-token latency nor a comparison to the old engine.
They establish bounded sanity only, not conversational quality or speedup.

### Traffic restored promptly

After acceptance, `hexapod-task59-restore` SERVICE (RuntimeMaxSec180/MemoryMax256M)
started brain, waited for readiness with a120-second ceiling, then restored the
previously active perception unit. Brain start07:16:50Z/MainPID2771464;
perception start07:17:06Z/MainPID2771843; verified ready07:17:07Z. One open mic
socket reconnected, bytes/frames0; no speech test was injected and natural-turn
speech continuity/quality/latency remain unmeasured. C/B remained off:
voice_admissionfalse, maxpasses1.

Startup warm: one pass/single_pass, prompt17453/cached9600/request-local
uncached7853/completion8, wall12.493s. Aggregate cache probe was contaminated
(`uncached_clean=false`; window uncached23870), so no cache/latency improvement
is inferred. `traffic-restored.json` contains counter-only health/history.
The older /models snapshot-unknown warning remains the known separate legacy
probe; new exact-boot health verification agrees with model/revision/block.

`post-restore.json` at07:17:48Z: brain/perception/watchdog active; candidate
running unless-stopped/restarts0; original container retained stopped;
current nonterminal runs0, engine errors since **new SERVE**0, /v1/models200.
MemAvailable15,340,624KiB (~14.6GiB), memory PSI avg10=0, avg60=.64%, avg300=.87%.
The original source is available for supervised rollback. Private policy/watchdog
logs are under `/home/ryan/bench-archive/59/20260922T070537Z/`; bounded snapshots
are committed, original append-only logs retained. No natural-turn wait delayed
restoration. C is now separately announced by planning; B still awaits its own
stage. No further engine change is planned in those brain stages.


## C enabled independently, 2026-09-22 07:20Z

After the separate planning announcement, published **C only** at
`d87f380b786634cd08c4467306317189ea664351`, already pushed. Unit-install no-op.
Own SERVICE `hexapod-task59-c-publish` (invocation
`323771c6f9634636934c1c18725fa4e6`, RuntimeMaxSec150/MemoryMax256M/CPUQuota100%)
rechecked tested hashes, clean brain/tests, sole writer ownership, exact engine
identity, active watchdog/unless-stopped and all three quiet-gate clauses in
the same invocation before restart. Error cutoff was the **new** engine SERVE
2026-09-22T07:16:06.320104865Z, not the previous engine's SERVE.

Parsed env changed only `BRAIN_VOICE_ADMISSION=1`; warm maxpasses remains1,
history max_blocks8, prefix1600, thinkingoff. Original env privately backed up
under `/home/ryan/.local/state/hexapod/task59/20260922-c/`, never sourced/printed.
Actual brain start07:20:40Z, MainPID2777358/worker2777361. Ready07:20:45Z,
8.032s after dispatch, mic socket open1/bytes0/frames0. New-boot block/model/lock
verification agrees with no warnings. Voice admission enabled=true; hold/abort/
appraiser/read-error counters0 at verification. This is enabled/readiness
coverage, **not natural-onset or collision-prevention measurement**; no synthetic
speech/collision was injected. B remains disabled.

One startup warm, single_pass: prompt16017/cached12800/request-local uncached3217,
completion8, wall3.392s. Aggregate window again marked uncached_clean=false;
no performance comparison is made. Reseal retained17 entries/dropped0. Effective
argv/env readback, before/after health, immediate gate and readings are in
`bench/59/gx10-1/c-publication-20260922/`. The post gate passed. Engine ID,
StartedAt07:05:41Z/restarts0/unless-stopped and watchdogPID2757238 are unchanged;
original source remains retained stopped for rollback. B awaits a separate
announced stage.

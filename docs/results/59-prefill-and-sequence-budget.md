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

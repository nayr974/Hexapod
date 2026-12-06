# Preferred owner path: reuse immutable MTP0 mounts

This supersedes the staging-based route for the D9/D10 experiment. It does
not require `launcher.patch`, `start.sh`, extraction, patch regeneration,
new runtime stage directories, or a watchdog lifecycle redesign.
**No operational command in this document has been run by gx10-2.** The
owner must use its own live configuration; fixture plans are not deployable.

## Why no staging is needed

At MiaAI `e74e7af934c19799eca5a2c0dc9f97bc6decd784`, `start.sh:578–620`
passes only fixed source filenames to the five Python patch generators.
Neither `MAX_NUM_SEQS` nor `MAX_NUM_BATCHED_TOKENS` occurs in any generator.
The two knobs feed `start.sh:658–659` and the capture-size arithmetic at
`:698–718`. They do not change the generated modules or mounted weights.
MTP remains off on both arms.

`check_live.py` copied the existing pristine module files and pinned
generator scripts individually into owned tmpfs directories after size
checks. Running their source-text replacements with MTP0/4/2048 and
MTP0/8/8192 produced identical SHA256s for all nine outputs, recorded in
`bench/model-performance-d9d10/gx10-2/immutable-live-checks.json`.
No image, model, CUDA kernel, engine or build process was run. The owner's
mounted modules are not those test copies: the owner captures and rechecks
its actual existing files, and never rewrites them.

## What the tools do

`live_plan.py capture` reads only the owner's local Docker socket and small
runtime files. It checks the named running MTP0 baseline, explicit image
ID, checkpoint ref, module paths, read-only mounts, runtime marker,
watchdog hash and fixed engine profile. It records inode/size/mtime/SHA256
for small files; the packed PLE table is stat-only, never rehashed.

It preserves the complete Docker Config and HostConfig, with these explicit
exceptions: the image reference becomes its same immutable image ID;
`Config.Env` is **not copied**. It records only allowlisted overrides and
lets Docker inherit unchanged image defaults. Any unknown override,
removed default, credential key or custom logging option refuses without
printing values. **DATED CORRECTION, 2026-10-02: the only engine change is now
`--gpu-memory-utilization 0.753→0.700`, and the D9/D10 profile this paragraph
described is GONE.** It read "max seqs4→8, batch2048→8192, and captures1..4→1..8"
until that date, and those three mutations were deleted from
`live_plan.py::proposed_args` because they are a different experiment that was
never served: the D9/D10 cutover never happened (its candidate is recorded
"created, Running=false, no start event" and its source is today
`qwen38-flash-retained-654c40bdb5f6`, Exited (0)), so the live engine has always
been at `--max-num-seqs 4`. The reviewed delta is the utilisation, for the NVRM
`NV_ERR_NO_MEMORY` finding in results 130 s5: the driver refuses a second CUDA
context's graphics buffers beside an engine reserving 0.753, correlated across
every replay failure of that day. `--memory` deliberately stays at 96 GiB; it is
the container's host-RAM cgroup cap and independent of vLLM's share of the
unified device pool. Initial restart policy is `no` for qualification.
Every bind remains byte-for-byte the original path/options, including all
existing read-only generated modules. No mounts are moved or rewritten.

`create-stopped` uses Docker's local create API with that configuration.
Before any start is possible, it compares **every** returned Config,
HostConfig and Mounts field against the captured baseline plus the explicit
delta (environment compared by key/value, mount order normalized). It also
checks effective Path/Args, image and file receipts. An ignored field or
Docker default that changes behavior causes refusal and deletion of only
the newly created stopped candidate. Unknown fields are compared too.
This makes real Docker round-trip fidelity an owner-side, pre-start check,
rather than an assumption from a partial `docker run` reconstruction.

`boot_actor.py` starts only the verified stopped candidate after the owner
has stopped/renamed the baseline. It must run as the named systemd user
SERVICE below. It starts the unchanged pinned memwatch script in its own
service with the original 6/2/10-GiB floors, five samples and 30-second stop.
Failure to start memwatch, loss of memwatch, boot timeout, unexpected
listeners or failed restart-policy readback stops the candidate and leaves
the rollback container untouched. It never silently continues without the
watchdog. This actor itself writes and reads back `unless-stopped` after
`/v1/models` 200, so harness death cannot lose the restart-policy step.

## Exact next owner actions

Run on **gx10-1 only**, after that owner accepts the current plan. The
gx10-2 worker neither accesses nor operates that box. Copy this package
through the planning owner; do not copy the fixture plan. No git mutation
is necessary. Set these shell variables in the owner's shell:

```sh
set -euo pipefail
repo=/home/ryan/Repos/Hexapod   # replace with the owner's confirmed repo path
tool="$repo/deploy/model-performance-d9d10"
record="/home/ryan/bench-archive/model-performance-d9d10/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$record"
chmod 700 "$record"
# Set owner_verified_image to the image ID from the qualified boot identity.
# The tool checks it against BOTH the live container and local image metadata.
: "${owner_verified_image:?set the independently verified current image ID}"
python3 "$tool/live_plan.py" capture \
  --expected-image "$owner_verified_image" --out "$record/plan.json"
python3 "$tool/live_plan.py" create-stopped \
  --plan "$record/plan.json" --receipt "$record/candidate.json"
python3 "$tool/live_plan.py" check-stopped \
  --plan "$record/plan.json" --receipt "$record/candidate.json"
```

These steps do not stop the old engine, start a new one, or touch mount
contents. Review the plan's exact profile/mount delta and failed checks
before proceeding. A Docker create incompatibility is caught here; nothing
is started to find out whether fields survived. The real daemon round trip
has not been exercised on gx10-2 and is this owner's concrete next check.

Before the publish window: stop all writers, confirm clean brain/tests,
record the revision and complete `make test` (the repo's whole-tree target).
Unit installation is a named **no-op** for this experiment: no installed
unit is changed. Re-read the current owner argv/identity and the three gate
clauses together: no nonterminal run, no engine-side ERROR since the old
engine's SERVE line, `/v1/models` 200. Announce the outage. Do not infer
quiet from a dead engine or query Ryan's session as a benchmark.

Immediately before the cutover, re-run `check-stopped`. Read only the
nonsecret IDs from the local records, then retain the old container:

```sh
old_id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_id"])' "$record/plan.json")"
new_id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["candidate_id"])' "$record/candidate.json")"
rollback_name="qwen38-flash-rollback-${old_id:0:12}"
python3 "$tool/live_plan.py" check-stopped \
  --plan "$record/plan.json" --receipt "$record/candidate.json"
# a collected transient that already exited is `not-found`: that is exited (851)
systemctl --user stop hexapod-memwatch-qwen38-flash.service \
  || [ "$(systemctl --user show -p LoadState --value hexapod-memwatch-qwen38-flash.service)" = not-found ]
docker stop -t 30 "$old_id"
docker rename "$old_id" "$rollback_name"
docker rename "$new_id" qwen38-flash
systemd-run --user --unit=hexapod-d9d10-policy --collect \
  --service-type=exec --expand-environment=no \
  --property=RuntimeMaxSec=1500s --property=TimeoutStopSec=45s \
  --property=MemoryMax=256M \
  --property=StandardOutput=append:"$record/policy.log" \
  --property=StandardError=append:"$record/policy.log" \
  /usr/bin/python3 "$tool/boot_actor.py" \
  --plan "$record/plan.json" --receipt "$record/candidate.json" --log-dir "$record"
```

Do not continue after a failed command. The candidate starts with policy
`no`; the actor has its own 1200-second boot ceiling inside the service's
1500-second ceiling. It reads candidate identity/state, memwatch state and
readiness every five seconds and logs the outcome. Schedule the owner's
first log read at +60 seconds and further reads each minute until completion:

```sh
systemctl --user show hexapod-d9d10-policy.service \
  -p ActiveState -p MainPID -p ControlGroup -p Result -p ExecMainStatus
tail -n 25 "$record/policy.log"
systemctl --user show hexapod-memwatch-qwen38-flash.service \
  -p ActiveState -p MainPID -p ControlGroup -p Result
```

At serve, record the **actual** block/KV/concurrency/memory lines (block1600
is expected, never forced), effective argv, loopback listeners and policy.
Re-read the owner's errors **since this engine's SERVE line**, and perform
the agreed correctness/performance checks in independent sessions. Keep
the existing model, context/history, recall, personality and perception.
No live turn probing is authorized by this document. Preserve the rollback
container until qualification is complete; do not delete its mounted files.

### Rollback, by retained identity

On any qualification failure, first stop the policy actor and memwatch
through their units (if a collected transient unit is absent, establish
that it has exited; do not search/kill by pattern). Inspect the candidate
by `new_id`; if running, stop it with `docker stop -t 30 "$new_id"`.
Then, still inside the announced outage:

```sh
docker rename "$new_id" "qwen38-flash-rejected-${new_id:0:12}"
docker rename "$old_id" qwen38-flash
systemd-run --user --unit=hexapod-d9d10-rollback --collect \
  --service-type=exec --expand-environment=no \
  --property=RuntimeMaxSec=1500s --property=TimeoutStopSec=45s \
  --property=MemoryMax=256M \
  --property=StandardOutput=append:"$record/rollback-policy.log" \
  --property=StandardError=append:"$record/rollback-policy.log" \
  /usr/bin/python3 "$tool/boot_actor.py" --rollback \
  --plan "$record/plan.json" --receipt "$record/candidate.json" --log-dir "$record"
```

Do **not** start the old engine in the foreground. The rollback SERVICE
owns the entire start → watchdog launch/check → bounded readiness → policy
readback sequence, so losing the initiating shell cannot leave an engine
running between the start and watchdog steps. It checks the old container's
captured identity/config/files and requires both containers stopped with
the old one canonical before doing anything operational.

The service temporarily sets the restored baseline's restart policy to
`no`, then starts it and launches its watchdog. Its five-second checks,
1200-second boot ceiling, listener test and failure-stop behavior are the
same as candidate boot. On readiness it restores and reads back the original
`unless-stopped` policy. No image, engine flags or mount contents change.
The rejected candidate remains untouched. A failure leaves the baseline
stopped with policy `no`; after fixing the cause, rerun only the service
launch above (not the renames). A retry accepts precisely that stopped/no
state while still matching every other captured setting and file receipt.

Read the rollback log first at +60 seconds and each minute until completion:

```sh
systemctl --user show hexapod-d9d10-rollback.service \
  -p ActiveState -p MainPID -p ControlGroup -p Result -p ExecMainStatus
tail -n 25 "$record/rollback-policy.log"
systemctl --user show hexapod-memwatch-qwen38-flash.service \
  -p ActiveState -p MainPID -p ControlGroup -p Result
```

Then verify active state, engine readiness and the owner's post-SERVE gate.
Candidate failure does not automatically select rollback: the owner explicitly
launches the rollback service. Watchdog logs are `$record/memwatch.log` or
`$record/rollback-memwatch.log`; both use `$record/archive`, calculated by
`Host.start_watch` as `Path(log).parent / 'archive'`, not the runtime stage.
The command-sentinel test asserts this exact environment argument.

## Evidence and deliberate limits

`PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check_live.py`
uses only fabricated Docker records and fake API/service adapters. It
checks exact configuration round trips, unknown-field rejection, unchanged
binds, environment filtering, source preservation, candidate cleanup,
watcher failures, lost start response, policy readback failure and listener
controls for both candidate and rollback, rollback retry/drift refusal,
exact service-cgroup requirements and the archive path. It never opens the
Docker socket or calls a real service.

**DATED CORRECTION, 2026-10-03: the command above had never once completed on
gx10-1 until today, and this paragraph did not say so.** It described the harness
as if it ran anywhere, because it was written on gx10-2 and run there. Two
one-box assumptions were baked into it, both now parameters:

* `check_live.py`'s generator-recipe path was the single string
  `/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark`, which is gx10-2's
  spelling. On gx10-1 the checkout is `/home/ryan/Repos/...`, so the script died
  at module import on a bare `FileNotFoundError` from `src.stat()`, before one
  fixture was built and with nothing naming a path as the cause. It is collected
  by no gate, so from 2026-09-22 to 2026-10-03 nothing reported it. Both
  spellings are now named in the file and tried in order, `D9D10_RECIPE`
  overrides, and a miss prints every path it tried.
* the report was written back into `bench/model-performance-d9d10/gx10-2/`, so
  the first gx10-1 run would have overwritten gx10-2's committed record. The
  report now goes to `bench/model-performance-d9d10/<hostname>/`; gx10-2's
  directory is read for the MTP0 baseline argv and never written.

**gx10-2's committed fixture plan is STALE as well as foreign, and is DELIBERATELY
LEFT THAT WAY.** `bench/model-performance-d9d10/gx10-2/immutable-live-fixture-plan.json`
carries `--max-num-seqs 8` and `--max-num-batched-tokens 8192`. That is output of
the D9/D10 code path **deleted** from `live_plan.py::proposed_args` on 2026-10-02 --
a profile that **never served**, for the reason the dated correction at the top of
this file gives: its candidate is recorded "created, Running=false, no start event"
and the live engine has always been at `--max-num-seqs 4`. Re-running the harness
rewrites those two tokens to `4` and `2048`, which is precisely why it no longer
writes into that directory: **a record edited to satisfy a present assertion stops
being a record.** The file keeps its 2026-09 content, and this note is its
correction. Read it as a record of what that code path once emitted, never as a
description of what the tooling proposes today.

This note is placed here, in the document a reader of the harness opens, rather
than beside a citation of that file -- **it is cited nowhere in the tree.** Its only
appearance anywhere is as a `write_text(...)` target in `check_live.py` (the second
of the two report writes, after the one for the case list). **Mind the filenames,
because this is where citations into this package go wrong:**
`immutable-live-fixture-plan.json` (the fabricated plan; stale; cited nowhere) is a
**different file** from `immutable-live-checks.json` (the case list, which this
document cites above for the nine-output generation evidence, and which the
`PASS-WITH-1-NOT-RUN` above qualifies), and both differ again from the plain
`checks.json` sitting beside them. The same directory also holds
`mtp0-baseline.txt`, `mtp0-d9d10.txt`, `delta.txt` and `default.txt`. Cite by full
path, and read the path before citing it.

**On gx10-1 the generation evidence cannot be reproduced at all**, and that is a
fact about the checkouts rather than the harness: this box holds the five
generator scripts but none of the nine pristine originals and no `ple_offload/`
subtree. That one case is now **SKIPPED and recorded `"result": "not run"`** with
the missing inputs named, `generator_hashes_*` are `null` with the reason, and the
final line reads `PASS-WITH-1-NOT-RUN` rather than `PASS`. It is not counted as a
pass. The originals are deliberately not manufactured here, because a comparison
against inputs invented on this box is a comparison of something else; replicating
that checkout is a separate task.

**First gx10-1 completion, 2026-10-03: exit 0, 42 recorded checks, 1 not run.**
The other claims in this paragraph were verified in the file before that run: no
Docker socket, no real service. The fake `CommandHost` overrides `command()`, so
`start_watch`'s `systemd-run` and its `active()` readback both hit a sentinel.

**The harness also now replays each frozen argv under the baseline it was FROZEN
UNDER** (`live_plan.py`'s dated `GMU_BASELINES`), not under the moving reviewed
value: the 2026-09-22 qualification's 39 tokens at `0.753`, a recorded 2026-10-03
live shape of 41 tokens at `0.700`, each accepted and proposing nothing, and drift
refused in both directions. Before 2026-10-03 the baseline was one constant, so
only one of the two could pass and moving it broke the other silently.

**DATED RULING, 2026-10-03: THE TWO `immutable-live-*.json` FILES ARE RECORDS,
AND THE DEFAULT RUN OF `check_live.py` NO LONGER WRITES THEM.** Until this
ruling the harness ended with two unconditional `write_text(...)` calls, so
**every** run rewrote both
`bench/model-performance-d9d10/<hostname>/immutable-live-checks.json` and
`immutable-live-fixture-plan.json`. That made a harness this document cites as
evidence (the generation claim above rests on the first of those files) into a
generator of its own evidence: the prose and the file could disagree inside a
single commit with nobody editing either, which is how three different check
counts came to be quoted for one package (30, 36, 42). It was not theoretical.
One run on gx10-2 restated its committed fixture plan in the post-cutover
engine's values -- `--gpu-memory-utilization` 0.753 to 0.700, `--max-num-seqs`
8 to 4, `--max-num-batched-tokens` 8192 to 2048 -- as a side effect of checking
an unrelated figure, and it was reverted byte-for-byte with `git checkout --`.
A record edited to satisfy a present assertion stops being a record, and a
harness has no authority to move qualification evidence on its way past.

So, from 2026-10-03:

* **the default run is READ-ONLY and COMPARES.** It builds exactly what it
  would have written, reads the committed record, and reports agreement or
  disagreement. A disagreement **exits non-zero** naming the differing keys by
  path (`/payload/Cmd[4]`, `/gmu_baselines_replayed/current`). An **absent**
  record is also non-zero and says so; the default run does not create it, nor
  even its directory. Bytes that parse equal but are not this package's own
  serialisation (`json.dumps(indent=2)` plus a trailing newline) are a `FORMAT`
  finding, which is the only way a hand-edit to the file shows up once the
  parsed object compares equal.
* **`--regenerate` is the only path that writes.** It prints what it is about
  to change before changing it, and stamps each file with a top-level
  `regenerated` block naming the run id, the UTC time, the key paths it
  replaced and -- from 2026-10-03 -- **`superseded_sha256`, the sha256 of the
  whole file it overwrote**, bytes as they were on disk, so a regenerated
  record still says on its face how it was made AND which file it replaced.
  The key list says what moved, the digest says which file moved; the digest is
  `null` only for a brand-new record, and records regenerated before that date
  do not carry the key and name their predecessor only in the commit message
  that replaced them. That one block is excluded from the comparison (it carries a clock reading,
  and comparing it would make every run after a regeneration disagree for the
  one reason that is not a finding). Commit a regeneration or revert it; do
  not leave one lying in the tree.
* **values are printed, environment values never are.** A difference under an
  `Env` or `environment` key at any depth is reported by variable NAME and
  count only; the walk stops at such a node rather than descending into it, so
  there is no path on which an entry is reached as `/payload/Env[3]` and
  rendered as a string. Engine argv, container and image ids, binds and case
  names are printed in full, because that is what makes a disagreement
  actionable.
* **`<hostname>/` routing is unchanged.** A box still reads and writes only
  under its own hostname, never a sibling's.
* **the verdict line keeps its wording** and gains one clause on the SAME
  line: `PASS-WITH-1-NOT-RUN 42 recorded checks, 1 NOT RUN (see report);
  fixtures only; real Docker/service calls = 0; report under <dir>; records
  AGREE (2 of 2)`. A run whose records moved reads `RECORD-MISMATCH` in place
  of `PASS`, in that same line, so a `grep PASS` cannot read green off the
  fixture half of a red run.

The comparison, the redaction and the stamp live in `record_gate.py` beside
this package, and `tests/deploy/test_d9d10_records.py` drives them -- including
every shape that could put an environment value into the report, and the
default run of the harness itself with both records' sha256 asserted across
it. That test file and `tests/deploy/test_d9d10_pins.py` both run inside `make
test`, so this directory is no longer collected by nothing.

**`record_gate.py` IS PINNED, and the pinned set is SIX from 2026-10-03** (see
this package's README for the list and the reasoning). `check_live.py` imports
it, so a pin covering only `check_live.py` would cover the shell and not the
substance -- and the substance is the redactor, the one component here whose
failure prints Ryan's words. It remains outside the operational path:
`live_plan.py` and `boot_actor.py` do not import it, so nothing on the owner's
boot or rollback route reaches it.

**This re-dates one sentence above.** The note on gx10-2's stale fixture plan
says that file's "only appearance anywhere is as a `write_text(...)` target in
`check_live.py` (the second of the two report writes)". That was true when it
was written; as of this ruling there are no write calls in `check_live.py` at
all, and the file is named there as one of two records handed to
`record_gate.gate(...)`. Everything else that note says still holds: gx10-2's
committed plan keeps its 2026-09 content, and a default run on that box now
**reports** the 0.753/8/8192 disagreement instead of silently overwriting it.

Real Docker API acceptance and daemon normalization are intentionally
resolved by the stopped-candidate comparison above. Real startup, memory,
graph capacity, block size, correctness and performance are not established.
Existing mounted artifacts must stay unchanged and writer ownership must
be settled throughout the window. The earlier staging/extraction concern
does not apply to this route because extraction and rewriting are absent.
Reboot-persistent memwatch remains a separate documented follow-up, **not
a prerequisite for this supervised planned boot**. The existing transient
watchdog remains running after successful qualification until the engine
stops or the host reboots, as before.

## 2026-10-16: two engine specifications, selected by image digest (task 196)

`live_plan.py` now holds its reviewed engine shape as **data**, in `SPECS`,
keyed by the image digest, and `make_plan` reads the spec for the container it
was handed. Before this every value was a literal inside `make_plan`, so the
tool had exactly one engine and **refused a correct new one** — fail-closed,
which is right for a tool with one spec and wrong for a cutover.

**`d9d10` — the engine under the robot.** Digest
`sha256:d464f3b466fa…`, read from gx10-1's own capture in
`bench/194/stage2/live_inspect.json`. Its values are the literals `make_plan`
has always asserted, moved verbatim: entrypoint `['vllm','serve']`, nine
read-only patched-module binds from one stage, twelve mounts, 96 GiB memory,
`unless-stopped`, block 1600, and its own `GMU_BASELINES` (0.700 reviewed,
0.753 historical) **untouched**. The d9d10 plan is byte-identical before and
after this change, verified against that captured container.

**`b12x` — the successor, PENDING.** Digest
`sha256:03a956544e9f…`. **It carries no other value, deliberately.** The
spec's numbers must come from results 194 stage 3's final `docker inspect` of
a stand-in that has SERVED, and as of 2026-10-16 none has: two attempts died
(`PLE format 'nvfp4' requires the b12x execution backend`, then
`state_dtype must be torch.float32`) and reading the vendor card's serve line
then found five further divergences. The argv token count and the mount count
have each already been corrected once (44 from 43; 5 from 2), so any value
written now would be a constant quoted from a reading nobody has taken —
which is how `0.753` outlived the engine it described, in two tools at once.
`make_plan` REFUSES a plan from a pending spec and names it.

**The key is the digest, never the dated alias.** `nightly-20261015` names the
same image in the registry and does not exist locally: a digest pull sets no
tag, `RepoTags` is `[]`, and `docker inspect eugr/spark-vllm-b12x` answers
"no such object". `docker images <name>` printing an empty table is therefore
not evidence the image is absent.

**An image in no spec is refused by name**, never silently planned under the
spec the tool happens to know — that would assert the old engine's shape
against a new one and refuse it for the wrong reason, which is the behaviour
this change exists to end.

`check_live.py` is untouched; the `immutable-*` files remain the d9d10 record.

## 2026-11-08: a successor built from its spec, under its own name (task 395 stage ii)

`capture` can only re-create the SAME engine: it copies the live container's
whole Config/HostConfig and changes a reviewed delta. A different image, model,
argv, env and mount set is not a delta of that container, which is what stage
(i) of brief 395 found. `live_plan.py capture-successor --spec gemma4` builds
the candidate from `SUCCESSOR_SPECS['gemma4']` instead (schema 2): it READS the
running `/qwen38-flash` for its identity, its `--host`/`--port` and the pinned
memwatch recipe, copies nothing of it, and records its behaviour digest so the
baseline is re-proved unchanged at every later step. `create-stopped` and
`check-stopped` dispatch on the plan's schema; the receipt adds the
candidate's own behaviour digest. `boot_actor.py --successor` runs under
`hexapod-successor-policy.service` and starts the candidate **under its own
name** (`gemma4-a4b`) with the baseline stopped and **never renamed**: the
`qwen38-flash*` containers are the way back and are not touched. Its memwatch
is boot_actor's own form under the candidate's name
(`hexapod-memwatch-gemma4-a4b`, `6 5`, 2/10/30); readiness is read on the port
the plan took from the baseline's argv; `unless-stopped` is written and read
back after `/v1/models` 200; any failure stops the candidate with restart `no`.

```sh
python3 "$tool/live_plan.py" capture-successor --spec gemma4 \
  --expected-image sha256:a0dfdeea1d42d4201c82d9bb44f2f4bb1ac2ef5aea196e9e0d1007a2834d2f70 \
  --out "$record/plan.json"
python3 "$tool/live_plan.py" create-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
python3 "$tool/live_plan.py" check-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
# inside the window, after the restore guard is armed and qwen38-flash stopped:
systemd-run --user --unit=hexapod-successor-policy --collect \
  --service-type=exec --expand-environment=no \
  --property=RuntimeMaxSec=1500s --property=TimeoutStopSec=45s --property=MemoryMax=256M \
  --property=StandardOutput=append:"$record/policy.log" \
  --property=StandardError=append:"$record/policy.log" \
  /usr/bin/python3 "$tool/boot_actor.py" --successor \
  --plan "$record/plan.json" --receipt "$record/candidate.json" --log-dir "$record"
```

The way back is not this tool: it is `docker start qwen38-flash` with the
successor stopped by name, which `bench/395/scripts/restore-stage2.sh` does
as the window's guard. Tests: `tests/rules/test_395_the_successor_is_built_from_its_spec.py`.

## 2026-11-11: a checkpoint change, ending named `qwen38-flash` (task 435)

The model argument (`Cmd[0]`) and `VLLM_PLE_PACKED_TABLE_DIR` are plan fields
chosen from `live_plan.CHECKPOINTS`, a dated reviewed table of (model, table)
pairs: `nvfp4-7c4f1bc1` (served 2026-09-21 to 435, the way back) and
`fp8engram-435` (results 434 arm E). The source's pair must be one row.
`capture --checkpoint NAME` plans another row; the plan then carries
`checkpoint` and `delta`, and `delta` is exactly `Cmd[0]` and the table dir.
A plan naming no checkpoint, or the source's own, carries neither and is
byte-identical to the pre-435 plan. `file_receipts` reads the checkpoint's
snapshot (through `refs/main` for a repo id, directly for a path) and stat-checks
its table at the row's size. `create-stopped`'s receipt carries `model`,
`ple_table_dir` and `delta`. Tests:
`tests/deploy/test_435_live_plan_checkpoint.py`.

The renames are the tool's own verbs now. `cutover` re-proves what
`check-stopped` proves, then stops the baseline by id, renames it
`qwen38-flash-rollback-<id12>` and the candidate `qwen38-flash`, and leaves the
candidate stopped for `boot_actor.py`. `rollback-rename` needs both stopped and
renames the candidate `qwen38-flash-rejected-<id12>` and the baseline
`qwen38-flash`, for `boot_actor.py --rollback`. Neither removes anything.

```sh
python3 "$tool/live_plan.py" capture --checkpoint fp8engram-435 \
  --expected-image sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a \
  --out "$record/plan.json"
python3 "$tool/live_plan.py" create-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
python3 "$tool/live_plan.py" check-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
# inside the window, after the restore guard is armed:
python3 "$tool/live_plan.py" cutover --plan "$record/plan.json" --receipt "$record/candidate.json"
systemd-run --user --unit=hexapod-d9d10-policy --collect ... boot_actor.py \
  --plan "$record/plan.json" --receipt "$record/candidate.json" --log-dir "$record"
# the way back (the guard's body): stop the policy unit; the candidate stopped by id;
python3 "$tool/live_plan.py" rollback-rename --plan "$record/plan.json" --receipt "$record/candidate.json"
systemd-run --user --unit=hexapod-d9d10-rollback --collect ... boot_actor.py --rollback ...
```

## 2026-12-05: two environment keys introduced, vLLM's usage reports off (brief 844)

**Nothing leaves the two boxes.** vLLM's usage-stats reporter is on by default
and the engine runs under host networking, so it has been sending reports.
vLLM documents two off switches, `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1`,
and the engine gets both. `ENV_ALLOW` carries them. They are also in
`live_plan.ENV_INTRODUCED`, the one reviewed exception to "required environment
absent". Every other allowlisted key must already be on the live container,
which makes a new key impossible to add. If the source lacks a key in
`ENV_INTRODUCED`, `make_plan` puts it in the payload at exactly that value and
records it under `env_introduced`. `capture` prints it as `Introduced
environment (844): ...`. If the source has the key, it must have that value (the
ordinary drift check). `compare_candidate` expects the introduced keys only as
the plan names them, refuses a plan that introduces anything outside the table,
and refuses one that introduces a key the baseline already has. Nothing else is
loosened. After the recreate, the source has both keys and the next plan
introduces nothing. `SUCCESSOR_SPECS['gemma4'].env` also has both keys. Tests:
`tests/rules/test_844_engines_send_no_usage_reports.py`.

The recreate uses the 435 route with no `--checkpoint`, because the live
`(Cmd[0], table)` pair is already a reviewed row. Run it on gx10-1, from a
checkout at the landed revision:

```sh
set -euo pipefail
repo=/home/ryan/Repos/Hexapod
tool="$repo/deploy/model-performance-d9d10"
record="/home/ryan/bench-archive/model-performance-d9d10/844-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$record"; chmod 700 "$record"
: "${owner_verified_image:?the live qwen38-flash image id, sha256:d464f3b466fa...}"
python3 "$tool/live_plan.py" capture --expected-image "$owner_verified_image" \
  --out "$record/plan.json"          # prints: Introduced environment (844): DO_NOT_TRACK=1, VLLM_NO_USAGE_STATS=1.
python3 "$tool/live_plan.py" create-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
python3 "$tool/live_plan.py" check-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
old_id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["source_id"])' "$record/plan.json")"
new_id="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["candidate_id"])' "$record/candidate.json")"
# THE RESTORE GUARD, ARMED BEFORE THE STOP. Its body is "Rollback, by retained
# identity" above, as the tool's own verbs. It fires unless it is disarmed after
# /v1/models 200. 45 min is more than the policy unit's RuntimeMaxSec (1500 s) plus
# 371's measured outage (617 s).
cat > "$record/restore.sh" <<GUARD
#!/bin/sh
systemctl --user stop hexapod-d9d10-policy.service
systemctl --user stop hexapod-memwatch-qwen38-flash.service
docker stop -t 30 $new_id
python3 $tool/live_plan.py rollback-rename --plan $record/plan.json --receipt $record/candidate.json || exit 1
exec systemd-run --user --unit=hexapod-d9d10-rollback --collect \
  --service-type=exec --expand-environment=no \
  --property=RuntimeMaxSec=1500s --property=TimeoutStopSec=45s --property=MemoryMax=256M \
  --property=StandardOutput=append:$record/rollback-policy.log \
  --property=StandardError=append:$record/rollback-policy.log \
  /usr/bin/python3 $tool/boot_actor.py --rollback \
  --plan $record/plan.json --receipt $record/candidate.json --log-dir $record
GUARD
chmod 700 "$record/restore.sh"
systemd-run --user --on-active=45min --unit=hexapod-tier-a-restore-844 \
  --timer-property=AccuracySec=1s /bin/sh "$record/restore.sh"
systemctl --user list-timers hexapod-tier-a-restore-844.timer --no-pager   # must list it; else stop here
# inside the window: re-prove, stop memwatch through its unit, then the tool's cutover.
# Under `set -e` a bare stop of a transient that has already exited and been
# collected fails (`Unit ... not loaded.`, exit 5) and ends the script before the
# cutover (851). Not-found counts as exited, as the Rollback section says; any
# other failed stop (the unit loaded and still running) still ends it.
python3 "$tool/live_plan.py" check-stopped --plan "$record/plan.json" --receipt "$record/candidate.json"
systemctl --user stop hexapod-memwatch-qwen38-flash.service \
  || [ "$(systemctl --user show -p LoadState --value hexapod-memwatch-qwen38-flash.service)" = not-found ]
python3 "$tool/live_plan.py" cutover --plan "$record/plan.json" --receipt "$record/candidate.json"
systemd-run --user --unit=hexapod-d9d10-policy --collect \
  --service-type=exec --expand-environment=no \
  --property=RuntimeMaxSec=1500s --property=TimeoutStopSec=45s --property=MemoryMax=256M \
  --property=StandardOutput=append:"$record/policy.log" \
  --property=StandardError=append:"$record/policy.log" \
  /usr/bin/python3 "$tool/boot_actor.py" \
  --plan "$record/plan.json" --receipt "$record/candidate.json" --log-dir "$record"
# after the policy log's "SERVE observed /v1/models 200 ... unless-stopped readback passed":
systemctl --user stop hexapod-tier-a-restore-844.timer
```

To read it back, check that `docker inspect qwen38-flash` has both names. Read
one name per call, never the whole list:
`docker inspect --format '{{range .Config.Env}}{{if eq . "DO_NOT_TRACK=1"}}{{.}}{{end}}{{end}}' qwen38-flash`,
then the same for `VLLM_NO_USAGE_STATS=1`. Check
that `/health` engine verification reads `verified`. Check that
`qwen38-flash-rollback-<old12>` exists and is stopped. Nothing is removed. The
restore script names the policy and memwatch units, a container id and the
tool's verbs. It never names an argv pattern. If the cutover never ran, the
renames refuse and the script exits before any start. The baseline then keeps
running as it was.

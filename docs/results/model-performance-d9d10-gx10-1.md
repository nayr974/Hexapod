# D9/D10 owner-local stopped-candidate qualification: gx10-1

Current status, 2026-09-22 06:45Z: **reviewed stopped-candidate round trip
and check-stopped passed; candidate retained, never started.** See the final
qualification entry below. Earlier refusals are preserved as diagnostic evidence.

Initial 06:32Z qualification refused and removed its candidate. The running baseline,
its configuration, mounted-file receipts, image and start time are unchanged.
This is not a deployment or performance result.

Task 57 results/change inventory were finalized first in
`docs/results/57-brain-side-seconds.md`; brain/tests writes were settled before
this separate qualification. Explicit commit/publish permission remains pending.

## Helper and independently verified source

Read all 340 lines of transferred `deploy/model-performance-d9d10/live_plan.py`.
Its SHA256 matched the planning transfer receipt:
`bcc9fe83d43e4e3980b40b84aa229dcf06cb6be7dc0431ffbab69139ed5c3f92`.
No helper edits, guard relaxation or generator changes were made.

Before capture, `docker inspect` of `qwen38-flash` and `docker image inspect`
independently agreed on immutable image ID:
`sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a`.

Source container:
`654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176`.
StartedAt `2026-09-21T19:14:24.176410111Z`, Running=true, RestartCount=0.

Private evidence directory (mode0700; files mode0600):
`bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/`.
`plan.json` retains the allowlisted capture; it was not printed. Full live
Config.Env was neither printed nor serialized. No credentials were sourced or
placed in argv. Each command used `PYTHONDONTWRITEBYTECODE=1`; subprocess ceilings
were 90 seconds, and the actual capture/create operations each finished within
a second. All operations used the local Docker Unix socket, on this box only.

## Requested delta

| Setting | Captured baseline | Proposed stopped candidate |
| --- | --- | --- |
| max-num-seqs | 4 | 8 |
| max-num-batched-tokens | 2048 | 8192 |
| cudagraph_capture_sizes | 1,2,3,4 | 1,2,3,4,5,6,7,8 |
| RestartPolicy | unless-stopped | no |
| Image reference | existing reference resolving to verified ID | same immutable image ID |

Compilation mode0/FULL_DECODE_ONLY, model, revision, context262144, block1600,
MTP off, memory96GiB, bindings, other arguments, mounts and their contents were
intended to remain the same. Capture checks exact read-only module file binds,
small runtime file hashes and the packed PLE table's stat/size only. No model
weights or large table were read/hashed. The helper did not extract/stage code,
modify a runtime file or download anything.

## Exact commands and outcome

Run from `/home/ryan/Repos/Hexapod`:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/live_plan.py \
  capture \
  --expected-image sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a \
  --out bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/plan.json

PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/live_plan.py \
  create-stopped \
  --plan bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/plan.json \
  --receipt bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/candidate.json
```

`capture-result.json`: exit0 at 06:31:58Z, allowlisted plan captured.
`create-result.json`: exit2 at 06:32:11Z, exact nonsecret refusal:

> D9/D10 refused: stopped candidate differs from baseline outside the reviewed delta

`compare_candidate` failed the full normalized Config/HostConfig/mount equality
check before the effective-command/stopped assertions. The helper's existing
exception path then deleted only the newly created candidate. It emitted no
field-level mismatch, so the differing setting is **not established**; no
normalization explanation is guessed or treated as harmless.

Docker's historical events confirmed create followed by destroy for candidate:
`2b3a34779cc02185414dbd0c8008412d836c3274547b4f202440dbb5cc72f9cd`,
name `qwen38-flash-d9d10-654c40bdb5f6`. There was no start event in that sequence.
Evidence: `candidate-events.json`. Filtering Docker events by the removed
container's name returned no events; reading the bounded historical container
events and selecting the name in memory recovered the create/destroy pair,
without printing other event attributes.

There is no `candidate.json` receipt. `check-stopped` was therefore not run:
there is no retained candidate to check. `docker ps -a` with the exact candidate
name returned no container. This outcome does **not** qualify the candidate.

## Final checks and next prerequisite

`final-check.json` at 06:32:39Z records source still running with the same ID,
image, StartedAt and restart count. Calling the helper's read-only `recheck`
verified unchanged source behavior hash, image Config hash and every mounted
file receipt. The helper SHA256 remained unchanged. `source-before.json`
provides the selected identity before capture.

The remaining prerequisite is a reviewed field-path-only mismatch diagnostic
that preserves the guard and withholds environment/secret values, followed by
separately bounded owner-local qualification if authorized. Do not start this
configuration or weaken full equality based on a suspected Docker default.
No retry was made. No start/stop/rename/restart, source deletion, git mutation,
service change, model write, docker exec, cross-box operation, or live-session
probe occurred. The only container mutation was the authorized stopped create
and the helper's cleanup of that same refused candidate.

## Final review-package receipt

The subsequent five-file frozen package was verified locally against every
entry in `final-hashes.json`; all matched (`package-hashes.json`). Read README
and OPERATIONAL. Their new boot and rollback routes each require their own
systemd SERVICE, watchdog, deadline and failure-stop. They are review material,
not authorization or local operational qualification. Neither `boot_actor.py`
nor gx10-2-specific `check_live.py` was executed. The original owner-local
private captured plan is retained unchanged. The real Docker refusal above
still blocks stopped-candidate qualification. Final private text evidence is
under 50 KiB; no new bulk scratch or model artifacts were created.

## Authorized field-path diagnostic, 06:35:21Z

Planning authorized one additional stopped create with a diagnostic wrapper,
while preserving the original equality gate and automatic cleanup. The wrapper
imported the frozen helper with `PYTHONDONTWRITEBYTECODE=1`, reused the original
private owner-local plan, constructed the identical expected behavior and
recorded only differing JSON paths/types before calling the original
`compare_candidate`. No field values were emitted; Env/Labels would have been
reported only as whole-field differences, without their keys or values.

Exactly one difference was observed:

| JSON path | Captured/expected type | Candidate type |
| --- | --- | --- |
| `/host/OomKillDisable` | `NoneType` | `bool` |

Evidence: private `sanitized-differences.json`. Candidate
`42e8c2d5c6b13c25ab2fc562cfd329c0cdcaca0d93878be00e5416b8e313137d`
was refused by the unchanged original gate and deleted by its original cleanup
path. Source config/image/mounted-file recheck passed afterward. No helper
edits, normalization or starts occurred. The observed type difference alone
does not establish semantic equivalence; author review and a precise regression
are required before changing the gate or payload.

## Explicitly authorized Boolean fact check, 06:39:46Z

The earlier diagnostic process had not retained the actual Boolean. Planning
therefore authorized exactly one more stopped create with the unchanged helper,
original private plan, full equality gate and cleanup, to record only this named
nonsecret value in addition to paths/types. Result:
`HostConfig.OomKillDisable`: captured source **null**, candidate **false**.
The sole differing path remained `/host/OomKillDisable` (NoneType -> bool).
Evidence: `oom-boolean-diagnostic.json`. Candidate
`ddf42e64067bf6cf6c4729873c3ae55dce8a35d371a81ee0cd647b6baac12ad0`
was refused and deleted by the unchanged helper. Source configuration/file
recheck passed and the source remained running. No normalization was applied;
this is the exact fact for author review, not authorization to relax the gate.


## Reviewed correction and successful qualification, 06:45Z

Planning transferred and authorized one create using the reviewed helper.
All five local files matched the updated frozen manifest before use:
`reviewed-package-hashes.json`. New `live_plan.py` SHA256:
`ac565a8e6577b035e194e8a9a2081d3d6ef0f347ae4b3dc5edd0086802687f1e`.
Read the comparison change and author regression cases. Only the stopped
comparison accepts explicit None/False for HostConfig.OomKillDisable; True,
missing and other types fail. Full other-field equality remains in force, and
the raw source capture/recheck fingerprint is unchanged. The owner did not run
the author harness containing gx10-2 paths or any boot actor.

Used the **original private plan**, without recapture or modification:
SHA256 `843cf5c1ec85417ab9767b5ade528941c92a634e17ecb029fa4eacad39a6407c`.
Exactly one new create was attempted. Commands from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/live_plan.py \
  create-stopped \
  --plan bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/plan.json \
  --receipt bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/candidate-reviewed.json
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/live_plan.py \
  check-stopped \
  --plan bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/plan.json \
  --receipt bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/candidate-reviewed.json
```

Both exited0. Logs: `create-reviewed-result.json`, `check-reviewed-result.json`.
Final selected-state/argv/receipt evidence: `qualification-passed.json`.

Retained candidate ID:
`7908ecbe0d0a4f2c7c8dfc4282b9711f6f830a2a51228571abe0b53147a43762`.
Name `qwen38-flash-d9d10-654c40bdb5f6`; status **created**, Running=false,
PID0, StartedAt=`0001-01-01T00:00:00Z`, RestartPolicy=no/MaximumRetryCount0.
It has never been started.

Exact engine argv differences, independently read back from Docker:

- `--max-num-seqs`: `4` -> `8`.
- `--max-num-batched-tokens`: `2048` -> `8192`.
- `--compilation-config`: captures `[1,2,3,4]` -> `[1,2,3,4,5,6,7,8]`,
  retaining `mode:0` and `cudagraph_mode:FULL_DECODE_ONLY`.

The explicit immutable Image reference and stopped RestartPolicy=no are the
other planned create changes. OomKillDisable reads null on the source and false
on the candidate, covered only by the reviewed comparison normalization. All
other Config/HostConfig/mount fields passed equality. All **17 file receipts**
matched the original capture, including **nine module mounts**; the large PLE
artifact remains stat-only. No mount contents or model artifacts were modified.
The source retains the original ID/image/StartedAt, Running=true, RestartCount0.

### Ready for review, not a boot authorization

Real Docker create compatibility and stopped-state verification are now
qualified. This establishes no startup, graph memory, correctness or speed
result. The candidate is intentionally retained stopped with restart=no.
Before any cutover: explicit operation/commit permission, settled writers and
clean approved revision, current owner-local plan/file/identity recheck and
`check-stopped`, immediate three-clause gate, announced outage and reviewed
SERVICE-owned boot/watchdog/readiness/policy/rollback steps are still required.
Unit installation is a named no-op for the proposed experiment; no unit was
installed here. Post-SERVE actual block/KV/memory/listener/policy and correctness/
performance qualification remain unmeasured. No automatic start or cleanup of
the retained baseline/candidate is authorized by this receipt.

Task 57's settled source passed its final integrated offline suite separately:
5830 passed, 13 live/slow deselected, 1 xfailed. This helper qualification did
not write brain/tests, rerun inference, mutate git, operate another box, or
start/stop/rename/restart an engine. Commit permission remains pending.

## Source-of-truth commit preparation

Ryan now authorizes Hexapod commit/push. The operational package is committed
from gx10-1; gx10-2 retains ownership of remaining author evidence. The private
live capture and candidate receipts are excluded from git. Their local paths
and SHA256s, selected nonsecret qualification state and frozen package hashes
are recorded in `bench/model-performance-d9d10/gx10-1/reviewed-qualification-summary.json`.
The candidate passed check-stopped again before staging. No operational
authority beyond the stopped qualification is inferred from commit permission.

## Operational status update, 2026-09-22 07:17Z

The previously retained stopped candidate was started under task59 after its
separate announced outage, qualified and accepted. It is now canonical/running
with unless-stopped; the old engine is retained stopped for rollback. Historical
qualification statements above describe their dates. See results59 for actual
boot/KV/listener/watchdog/sanity/restoration evidence.


## Task60 measured comparison and restoration — 2026-09-22 08:59Z

Task60 exercised the retained baseline and current candidate with the same frozen
conversation suite, then restored candidate7908ecbe… and both original producers.
Final SERVE08:57:55.615063068Z; batch8192/seq8 unchanged, block1600, this boot
KV13.03GiB/1,013,724tokens/3.87x at262144. Watchdog and unless-stopped policy active;
models/brain healthy, baseline stopped. Earlier KV numbers remain measurements
of their named boots, not the latest allocation. The comparison found worse
one-warm latency and higher three-warm preparation cost on current, with no
observed objective or blinded quality difference; it does not support a blanket
speed-gain claim. Full evidence, the earlier watchdog-stop/recovery incident,
limits and final readback are in [Task60](60-repeatable-conversation-benchmark.md).

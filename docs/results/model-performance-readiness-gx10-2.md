# Model performance readiness — gx10-2

**Latest status (2026-09-22 06:43Z):** the intended D9/D10 path is now
the immutable live-capture/recreate proposal in
`deploy/model-performance-d9d10/OPERATIONAL.md`, finalized below. The initial
staging-based `launcher.patch` is **superseded for this experiment**, retained
only as evidence. Candidate and rollback starts are now both supervised
end-to-end; the latest transfer hashes are in the OomKillDisable correction at
the end of this note. No deployment or other-box access occurred.

Read-only observations on **2026-09-22 05:30–05:32 UTC**, from this box's
`date -u` / Python UTC clock. Scope: readiness and source inspection only;
no build, download, engine launch, benchmark, service change, or deployment.
The only task write is this note. Preserve model quality, context/history,
recall, personality and perception; no smaller model or context pruning.

## Decision

**Artifacts are present, but engine qualification is not yet authorized or
validated. A later stand-in boot using task 58's arrangement requires an
announced speech outage.** Installed TTS requires Tier B, so stopping Tier B
also stops TTS. Starting Tier B does not restore TTS automatically. STT has
ordering dependencies but no Requires/BindsTo dependency on those services.
Even leaving STT running would not establish usable speech during a large
engine load or GPU contention. No co-resident qualification is established.

## Repository and work reconciliation

`/home/ryan/Repos` does not exist; the repository is
`/home/ryan/repos/Hexapod`, HEAD
`10f55e02e64aff51f13bfe45116bf2871d706254`. Read CLAUDE.md, the rewrite/design
plans' applicable topology/voice/compute sections, tasks 56–58, results 58,
task 58 bench records, and the planning handoff. No root AGENTS.md exists
in Hexapod, `/home/ryan/repos`, or `/home/ryan`; the discovered Hexapod
AGENTS.md applies to `prompts/`, which this work does not touch.

Task 58's results file is stale: its final claim that MiaAI has not been
built/run conflicts with the later local handoff and smoke artifacts.
The 2026-09-21 17:27Z handoff reports a successful smoke boot, following a
newline-in-refs failure and a watchdog stop, with a 28.8-minute TTS outage.
`bench/58/gx10-2/C-engine-lines-attempt3.txt` records block 1664, KV 12.51 GiB,
834,760 tokens, concurrency 3.18 at 262144 context, and startup GPU budget
0.753. `C-three-prompts.txt` records Tokyo, 1081, and a two-sentence hexapod
description. These are historical records, not newly reproduced checks.
The third prompt does **not** summarize a supplied fixed paragraph as task
58 C.3 requested; that exact acceptance shape remains unverified.

Do not blindly replay `B-launch-command.sh`: it still says utilization
0.786, while attempt 3 records 0.753 and the saved smoke configuration says
HOST_RESERVE_GIB=30. The tracked results also do not establish the eventual
gx10-1 deployment; this dispatch did not inspect that box. Task 57 remains
gx10-1 work; its brief is not authority to implement or qualify it here.
The current bounded dispatch supersedes task 58's build/boot/push instructions.

Initial `git --no-optional-locks status --short` showed only the pre-existing
untracked `bench/55/gx10-2/F-serve-nvfp4-access.log`. No `.git/index.lock`
existed at 05:31:27Z, and `systemctl --user list-jobs --no-pager` reported
no jobs. Neither observation proves all writers have stopped. No agent or
live conversation was probed, and writer exclusivity is **not certified**.
No state-changing git command was used.

## Installed services and capacity

Read with `systemctl --user show stt-nemo-speech.service
tts-qwen3-vc.service tier-b-vllm.service video-tower-e.service`, selecting
Id, ActiveState, SubState, MainPID, ActiveEnterTimestamp, Restart, NRestarts,
Requires, Wants, After, Before, PartOf, BindsTo, FragmentPath, DropInPaths,
MemoryCurrent and ControlGroup. Environment and secret-bearing argv were
not printed.

| Unit | Observed state / PID | Restart | Dependency relevant to qualification |
|---|---|---|---|
| STT | active/running, 3048135 | on-failure | After Tier B and TTS; Requires only app.slice/basic.target |
| TTS | active/running, 4037697 | on-failure | Requires and After tier-b-vllm.service |
| Tier B | active/running, 4037008 | always | Requires app.slice/basic.target |
| video-tower-e | inactive/dead, 0 | always | Not running |

The same query returned NRestarts=0, no drop-ins, and empty BindsTo/PartOf
for these units. These are unit states, not functional speech tests.
Docker's running-container listing showed `qwen3-tts-vc` on
`faster-qwen3-tts-dgx-spark:local-u026`; stopped task-58 download/PLE-build
containers remained. No smoke engine appeared in `docker ps -a`.
`ss -ltnH 'sport = :8899 or sport = :8055'` returned no listeners at 05:31Z;
that is a snapshot, not a port reservation.

At 05:30:03Z, `hostname`, `uname -r`, `free -b`,
`cat /proc/pressure/memory`, `df -B1 / /dev/shm`, and
`nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu --format=csv`
reported gx10-2, kernel 6.17.0-1032-nvidia, GB10, driver 580.173.02:

- RAM total 130,596,048,896 B; available 82,731,274,240 B; free
  3,649,273,856 B; buff/cache 80,690,909,184 B. Swap used 0.
- Memory PSI some/full avg10, avg60 and avg300 all 0.00. GPU utilization
  1%; NVIDIA's memory fields were N/A on this unified-memory machine.
- Root filesystem available 89,691,508,736 B (91% used); `/dev/shm`
  available 65,166,249,984 B. No capacity for an assumed fresh checkpoint
  duplicate plus image/build working set has been established.

Current available memory is below task 58's historical 91.59 GiB startup
GPU budget, before host reserve. It does not support declaring the old
profile safe alongside current speech services. Re-read RAM, PSI, disk and
GPU load after any later coordinated stop; do not infer health from free
memory alone or treat the old profile as a current capacity proof.

## Local identities and artifacts

- Read-only MiaAI checkout:
  `/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark`, HEAD
  `e74e7af934c19799eca5a2c0dc9f97bc6decd784`; tracked status clean.
  Its generated ignored `files/*_patched.py`, original files and
  `files/ple_offload/` are present. Clean tracked status does not authenticate
  ignored generated code. Future changes belong under Hexapod `deploy/`.
- `docker image ls --no-trunc` confirms local stock image
  `vllm/vllm-openai:qwen38-flash-next`, ID
  `sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`,
  displayed size 30.6GB. Task 58 identifies its vLLM as
  `0.1.dev20073+g8e685d198`; not executed/reverified today. The MiaAI route
  uses this image plus patched mounts, not evidence of a new custom build.
- Checkpoint `/var/tmp/t58-lil`; HF snapshot/ref
  `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd` for
  `local-inference-lab/Qwen3.8-Flash-Next-NVFP4`. A Python `Path.iterdir()`
  query selecting immediate `is_file()` entries and summing `stat().st_size`
  returned **50 files, 105,895,996,845 B**. Parsing every noncomment TSV row
  in `T58-checkpoint-SIZES.tsv` and comparing `stat().st_size` returned
  **50 entries, no missing/size-mismatched files**. No large file was read
  or rehashed. HF `refs/main` is the exact revision with no newline.
- Packed PLE file under
  `~/.cache/vllm/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4/`:
  `language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8`,
  stat size 28,800,138,240 B; JSON sidecar 214 B. Checkpoint and table
  manifests are in `bench/58/gx10-2/`; present-day content integrity is not
  proven by size or the historical hash record.
- Saved smoke env parsed as text with an allowlist (never sourced): model
  as above, context 262144, MTP 3, FP8 KV, BF16 Mamba state, seqs 4, batched
  tokens 2048, host reserve 30. This is historical configuration, not a
  recommendation to change precision or model quality.

## Speculative/Mamba invariant from existing local source

Full scheduler/cache source is available in
`/home/ryan/venvs/vllm/lib/python3.12/site-packages/vllm/`, whose `_version.py`
declares **0.28.0, g2cf0a6915**. This is **not** the pinned MiaAI image's
declared version. No image was created, extracted, or executed. The MiaAI
checkout contains recipe patches and generated model code, not its complete
pinned scheduler tree. Exact pinned-image parity remains a prerequisite.

Read chain in that local package:

1. `config/speculative.py:1477–1481`: `use_eagle()` includes `mtp`.
   `v1/core/sched/scheduler.py:247–282` passes that flag to KVCacheManager.
2. `v1/core/kv_cache_manager.py:256–262` caps hits at request tokens minus
   one to recompute logits; this ordinary cap is distinct from speculative
   withholding.
3. `v1/core/kv_cache_coordinator.py:104–133` selects EAGLE groups, falling
   back to all groups if none are flagged. Its correctness rationale is
   explicit: chunked-prefill draft KV can contain the next lookahead token
   after a shared prefix. Reusing that tail for a different suffix would
   reuse contaminated KV. Multi-module lookahead must fit the excluded tail.
4. `single_type_kv_cache_manager.py:766–778` drops one hash unit or cache
   block in FullAttentionManager. `sched/scheduler.py:391–431` also backs
   off the last cacheable boundary for EAGLE and states the Mamba invariant:
   slot p must hold state after exactly `(p+1)*block_size` tokens. Chunk
   endpoints, partial tails, and shared-prefix junctions must materialize
   the corresponding state; a later recurrent state cannot be truncated
   like append-only attention KV.
5. `single_type_kv_cache_manager.py:1295–1370` Mamba lookup finds an actual
   matching boundary state and does not apply `drop_eagle_block` itself.
   `kv_cache_coordinator.py:785–850` coordinates common hit lengths, applies
   EAGLE drop at most once per candidate, and excludes Mamba from the extra
   lookup margin. `:720–740` restricts cache publication to finalized KV.

Thus the withheld block is not demonstrated to be a removable redundant
guard. Reader trimming, writer boundary states, lookahead finalization and
draft hidden-state reconstruction must agree. Task 55's historical report
of fewer misses with MTP off does not prove that MTP on without the guard is
correct. Source hashes read today (SHA256, small source files only):

| Local vLLM file | SHA256 |
|---|---|
| v1/core/sched/scheduler.py | 4b79ab760c3864af6838d555c01335deea3aac97c9be2be415fa0e5dab32f07e |
| v1/core/single_type_kv_cache_manager.py | dc6d2e64cc4cd8cbb3f4bd77d2d035038658d75b6e52f9ace0cf637a4897f71f |
| v1/core/kv_cache_coordinator.py | 9e6542c45f138480b1a535a69ed5b16cf489e23b1185ef7e86bee096d4b1ccc6 |
| v1/core/kv_cache_manager.py | 2d20c3d98845cfd8d88a2f66b8fc6402ea1fcfbee16879d2364a4a9e45b8fa47 |

## Prerequisites for later qualification — all untested here

- Reconcile the actual pinned image scheduler, cache coordinator, runner,
  draft hidden-state/rejection paths and tests with the above source before
  designing a patch. Any image read must size-check an exact file first and
  land only in `/dev/shm`; no directory extraction or live-engine exec.
- Prove cold versus prefix-hit equivalence with shared prefixes and divergent
  suffixes at block/hash boundaries ±1, including lookahead wider than one;
  prompts longer than a block, partial tails, chunks smaller than a block,
  multi-pass warms and cross-request state isolation. Check target logits,
  deterministic output and recurrent boundary-state identity, not only hit
  counts. Validate rejection/acceptance, draft startup and vocabulary mapping,
  abort/resume/preemption, eviction/reuse and concurrency. Negative controls
  must detect deliberately wrong boundary state or contaminated draft KV.
  A few coherent replies or increased cached_tokens do not establish safety.
- Preserve checkpoint, tokenizer/template, useful context and model precision
  for the comparison. Any precision-changing historical setting needs its
  own quality evidence; throughput alone cannot authorize it. Cover actual
  tool/multimodal request shapes, with malformed tensors rejected before
  scheduling on the stand-in, never first on the live robot engine.
- Announce the speech outage; coordinate the robot-side gate through the
  planning owner, without this worker probing the other box. Stop through
  units, record ordering, and explicitly restore Tier B then TTS and verify
  functional speech afterward. Current inspection does not authorize that stop.
- Recheck resource headroom and bindings; use an explicit loopback listener
  and pinned image/patch identities. A detached job needs its own systemd user
  SERVICE/cgroup, log, resource/time ceiling, scheduled read and cleanup via
  its supervisor. Do not run upstream `start.sh` blindly: the historical
  wrapper needed an explicit host override and avoidance of pattern kills.
- Before any eventual publish: whole-tree validation, clean brain/tests,
  confirmed stopped writers, exact revision/argv diff, live block and model
  pins, rollback and restart-policy readback. The three-clause gate must read
  together: no nonterminal run; no engine-side error since the engine's
  **SERVE** line; `/v1/models` 200. Designed ambient aborts are not engine
  failures. Exercise gate positive and negative controls first. None of these
  publish checks was run or claimed open in this readiness-only dispatch.

No test was run, no performance/quality gain established, no remote host
contacted, no service or existing artifact changed. No bench or scratchpad
files were created. Final close-out readings are recorded below.

Close-out at **2026-09-22T05:33:58Z**: the selected `systemctl --user show`
query still returned all three speech-stack units active/running with the
same PIDs and NRestarts=0. `git --no-optional-locks status --short` showed
only this untracked note plus the pre-existing task-55 access log. Tracked
`git diff --check` was clean; a separate Python line scan of this untracked
note found no trailing whitespace. `du -h` on the task's sole artifact read
16K (13,205 bytes before this close-out paragraph). No task scratchpad
exists to accumulate other files. Edits remain uncommitted; standing down.

## D9/D10 preparation — 2026-09-22, closed 06:05:58Z

Follow-up scope: reviewable code and offline validation only, no engine
launch/outage/build/download. The preceding readiness-only final state is
historical; this follow-up adds the files listed below. No shared launcher,
third-party clone, model, unit or existing bench artifact was edited.

### Source provenance and exact patch base

The local shared launcher is stale (D1–D6), SHA256
`db92ce8250b7a5e4f3219c010ab5f36a5489797b4a16bb926e7546ce2b91efa8`.
An initial draft against it was replaced, not left as an alternative.
Planning then supplied its current D1–D8 source as review data at
`/dev/shm/hexapod-mia-recreate-review-20260922.sh`:

- Raw size 88,088 bytes, SHA256
  `3c48c3596924bd871f0b323ba686bcd9671a4519004e4194a04fd11378ece657`.
- Normalized only with Python `bytes.replace(b'\r\n', b'\n')`; size
  86,655 bytes, SHA256
  `3ac06490d1c79a3b1f8383e9dd83784545796ade618270ee81ebf0e3731c69da`.
  Both expected hashes asserted before use. The normalized copy is
  `/dev/shm/model-performance-d9d10/base.sh`.
- Planning reports that LF hash matches gx10-1's actual launcher. This
  worker did not contact gx10-1 and does **not** claim live-argv verification.
- Pinned MiaAI recipe remains `e74e7af934c19799eca5a2c0dc9f97bc6decd784`;
  its `start.sh` SHA256 is
  `1590031bb1ee0dcc6ea15082d235f36ba08b139803ed418bebd8e6984322509f`.
  Published smoke env SHA256:
  `3cc49e6e617b40cc29c833cdd68d05356e4941575f838d15032ba22c078a0c38`.

Review package (all under `deploy/model-performance-d9d10/`):

| File | Purpose |
|---|---|
| `launcher.patch` | Unapplied exact diff against the supplied D1–D8 base |
| `argv.py` | Closed profile validation, staged two-line env edit, data parser and assembled-argv checks |
| `make_patch.py` | Hash-checks the supplied base and reproduces the diff |
| `check.py` | Author-run offline writer/generator/launcher checks and negative controls |
| `README.md` | Reproduction, prerequisites, parser review item and persistent memwatch design |

Patch SHA256:
`e824a6afea7a5eccf5dcf6500b34c381a30e73b19e9597623b09cbed5b85549b`.
Helper SHA256:
`c3325d7fa4cb4f05d4e4a9478685eaead607c4ce26505cbd2722e3e204c2e767`.
Patched tmpfs launcher SHA256:
`6306ba99d9da301075ecb106b8eec5a50b90457d74185d8eb54953491ea5d011`.
The shared local launcher still has its original hash above.

### Proposed behavior and exact dry-run evidence

Explicit `MTP_TOKENS=0 MIA_MAX_NUM_SEQS=8
MIA_MAX_NUM_BATCHED_TOKENS=8192` selects the requested pair. Defaults retain
the existing base's MTP3/seqs4/batch2048; MTP0/4/2048 is the comparison arm.
Other combinations refuse before Docker. Priority, request logging, prompt
details, context262144, FP8 KV, BF16 Mamba state, and both
`VLLM_HOST_IP=127.0.0.1` / `GLOO_SOCKET_IFNAME=lo` are preserved. There is
no MTP guard patch. Expected block **1600** is not forced or proven; read
the actual boot line before setting any brain pin.

The actual staged COPY writer changes the two settings; the pinned recipe's
own Build vLLM args segment then generates them and capture sizes. MTP0's
capture check derives from selected seqs rather than hardcoding 1..4.
Expanded stage defaults to the distinct persistent `e74e7af934c1-mtp0-d9d10`
directory under `~/.cache/qwen38-mia-runtime/`; none was created here.

Author commands, Python 3.12.3 and GNU bash 5.2.21 on aarch64:

```sh
python3 deploy/model-performance-d9d10/make_patch.py
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check.py
```

`check.py` applies the patch with `patch --batch --fuzz=0` to its **own
tmpfs replica**, checks `bash -n`, and runs the patched launcher's
`DRY_RUN=1 D9_D10_ARGV_ONLY=1 D9_D10_INPUT=<fixture>` path. That path uses
the same parse/transform/RUN array as the real launch and exits before box
preflight. Docker/systemctl/systemd-run sentinels must remain uncalled.

Outputs in `bench/model-performance-d9d10/gx10-2/`:

- `default.txt`, `mtp0-baseline.txt`, `mtp0-d9d10.txt`: complete dry-run
  commands, input-to-output diffs, D8 listener controls and final ARGV_JSON.
- `delta.txt`: full MTP0 baseline-to-proposed assembled argv difference.
  Engine flags: seqs **4 → 8**, batch **2048 → 8192**, capture list
  **[1,2,3,4] → [1,2,3,4,5,6,7,8]**. Other differences are only persistent
  stage paths. No speculative config is present in either MTP0 output.
- `checks.json`: named cases, exit codes, refusal messages, other checks
  and the empty forbidden-call log. At 06:05:58Z, Python
  `len(d['cases'])` = **24**; `sum(x['expected']=='pass' for x in d['cases'])`
  = **3**, and the corresponding `'refuse'` query = **21**. The harness
  asserts every expected result against its actual return code. Recorded
  forbidden-call text length = **0**.

The decisive generation check starts with the unchanged published `.env`,
applies D7's literal MTP line edit and the **actual `stage_env()` function**
on an owned tmpfs copy. Only its persistent-location guard is mocked for
that writer test. The resulting env is parsed without execution and feeds
the exact pinned `VLLM_ARGS=()` through `VLLM_ARGS_STR=...` source segment.
The test does not simply hand the verifier an already edited engine argv.
A no-op mutation of the writer produces the wrong settings and is refused.
Duplicate env settings also fail the writer. Full start.sh --no-launch,
the stage transaction, extraction, budget calculation and Docker-prefix
heredoc remain untested. The prefix/mount relocation and 0.753/96g figures
are explicit historical fixtures, not new measurements.

Other negative controls reject unpaired/unsupported/non-numeric knobs,
MTP-on expansion, removal of logging/priority/D8, unsafe stage roots,
writeable/escaped code mounts, wrong capture list, duplicate engine flags,
an IPv6 wildcard host, Docker publish-all, offline mode combined with real
mode, and shell substitution. The inherited D8 classifier is exercised on
its literal bad-address and loopback sets. Watchdog/restart-policy actor
bodies compare byte-for-byte with the supplied base; neither actor ran.

Two early harness failures were corrected before the passing run: the
new parser's overly broad credential filter mistook JSON
`num_speculative_tokens` for a secret, and fixture environment assembly
passed `SERVED_MODEL_NAME` twice. Both exited before Docker. The corrected
filter checks assignment keys rather than arbitrary JSON substrings.

### Separate parser review and remaining operational prerequisites

The parser hunk is deliberately called out separately in README: the old
`parse_written` sources shell under a restricted PATH, which still permits
builtins/redirection/absolute executables. Arbitrary offline fixture input
must be parsed as data. The replacement uses restricted shlex syntax and
fails before printing suspected credentials; it is **not a performance
change**. Review this safety prerequisite independently; do not keep the
new external-input path with the old sourcing parser if rejecting it.

This package is **not deployment-ready approval**. In particular:

- The full staging path still has inherited image extraction that does not
  implement the required size-first exact-file reads into tmpfs. Do not run
  it unchanged. The shared source and ownership must be reconciled by its
  worker before integration; no writer exclusivity is claimed here.
- The inherited stage guard checks the named engine's mounts, not every
  potential consumer. All existing container mounts must be checked before
  reusing a stage. The offline mount checks establish path/readonly rules,
  not file availability, identity or absence of live consumers.
- Increasing batch/sequence ceilings and capture sizes may consume more
  activation/graph/KV memory. No capacity, latency, throughput, quality,
  concurrency, actual block size or engine-CLI compatibility was measured.
  No precision, model quality, context/history, recall, personality or
  perception reduction is proposed to compensate.
- Existing memwatch launch failure warns but does not stop the new engine;
  a later operational review must address that failure path. Current
  transient memwatch also disappears across reboot. README outlines a
  persistent user service/wrapper, explicit container identity, bounded
  Docker readiness, trip latch and `RestartPreventExitStatus=2`, log
  retention and lifecycle tests. Simply enabling a watcher cannot guarantee
  coverage before Docker's auto-restart; that requires coordinated lifecycle
  ownership. No unit/config was created, installed, reloaded or enabled.
- An announced speech outage, owner's live argv reconciliation, resource
  checks, whole-tree validation, clean brain/tests, stopped writers,
  three-clause gate including errors since SERVE, qualified rollback and
  post-boot listener/policy/speech checks remain prerequisites.

Close-out command `systemctl --user show` on STT/TTS/Tier B again returned
active, unchanged PIDs 3048135/4037697/4037008 and NRestarts=0 at 06:05:58Z.
`git --no-optional-locks status --short` showed this note, the new task-specific
deploy/bench directories and the untouched pre-existing task-55 access log.
`du -sh` read **320K tmpfs scratch**, **56K deploy package**, **60K bench**.
Python stat scans for `st_size > 5_000_000` under both new directories
returned empty lists. Only small text/code artifacts exist. No state-changing
git, service mutation, build, download, engine launch or other-box contact
was performed; all changes remain uncommitted.

## Final intended path: immutable live capture and stopped-candidate comparison

Follow-up completed **2026-09-22T06:25:47Z**, gx10-2's `date -u`. Planning
requested a concrete path that avoids inherited staging obstacles. The
owner can use `live_plan.py` and `boot_actor.py` without applying the initial
patch or rerunning the upstream launcher. The separate reboot-persistence
design is **not** a gate to this supervised planned boot.

### Dependency established, then tested independently

Source query on pinned MiaAI `e74e7af934c19799eca5a2c0dc9f97bc6decd784`:

```sh
rg -n 'MAX_NUM_SEQS|MAX_NUM_BATCHED_TOKENS|MTP_NUM_SPECULATIVE_TOKENS|os.environ|getenv|argparse' \
  start.sh files/patch_ple_layer.py files/patch_modelopt_mxfp8.py \
  files/patch_qsa_fp8_kv.py files/patch_mtp_draft_vocab.py files/patch_ple_offload.py
```

`start.sh:578–620` passes fixed file paths to the generators; neither
requested knob occurs in their source. The knobs affect engine arguments
at `:658–659` and capture-size generation at `:698–718`, not generated
module content. Environment references in emitted source concern runtime
draft vocabulary and PLE timeout/table location, not the two knobs.

`check_live.py` size-checks and individually copies the existing pristine
module source files and pinned patch-generator scripts into owned tmpfs.
It runs only source-text replacements in a minimal environment, once at
MTP0/4/2048 and once at MTP0/8/8192. No vLLM/model import, model execution,
compilation, image build, extraction or download occurs. In
`immutable-live-checks.json`, query
`len(d['generator_hashes_4_2048'])` returned **9**, and comparison
`d['generator_hashes_4_2048'] == d['generator_hashes_8_8192']` returned
**True**. The file carries each output hash. This corroborates the source
dependency finding: reuse of the owner's unchanged mounted files is valid
for this two-knob experiment; their correctness/quality is still the
qualified baseline's responsibility.

### Reviewable operational tools

All paths below are under `deploy/model-performance-d9d10/`:

- `live_plan.py capture`: read-only owner-local Docker/file inspection,
  writing only a private review plan. Requires a separately verified image
  ID; checks running canonical baseline, MTP0, fixed precision/context,
  loopback, logging/priority, module mounts, stage commit, pinned watchdog,
  checkpoint ref and small config/template receipts. The packed PLE table
  is stat-only. No source container or mounted file is modified.
- `create-stopped`: creates a separate stopped candidate while the source
  stays running. Preserves full Config/HostConfig and existing mount strings;
  normalizes the image reference to the same image ID; changes only engine
  seqs/batch/captures and initial policy `no`. Full Config.Env is never
  serialized or replayed: unchanged image defaults are inherited, only
  allowlisted overrides are emitted, unknown/credential changes refuse
  without values. Before any start, **all** returned Config/HostConfig/Mounts
  fields are compared against the baseline plus explicit delta, including
  unknown fields. A mismatch deletes only its own stopped candidate.
- `check-stopped`: repeats complete comparison and source/file identity
  checks immediately before the owner's window. This is the concrete real
  Docker round-trip qualification step; it was not simulated as a live pass.
- `boot_actor.py`: a separate, named systemd user SERVICE for the later
  announced window. Requires source stopped/renamed and verified candidate
  canonical. Starts the existing pinned memwatch script with original
  floors/debounce/grace, then polls identity, watcher state and readiness.
  Failure to launch/retain memwatch, timeout, non-loopback added listeners,
  or failed restart-policy readback stops the candidate, policy `no`,
  preserving the old rollback container and all mounted source files.
  After `/v1/models` 200 it writes/read-backs `unless-stopped` itself, so the
  actor's lifetime is independent of the harness. Watchdog logs/archive go
  into the window record, not the mounted runtime stage.
- `OPERATIONAL.md`: exact owner commands for capture/create/compare first,
  **without stopping the source**; then separately, gate/announcement,
  stop-by-unit and explicit Docker IDs, renames, supervised boot, scheduled
  reads and identity-preserving rollback. It records the 1200-second actor
  ceiling inside a 1500-second/256-MiB user service. No unit is installed.

The initial parser rewrite and `launcher.patch` are not dependencies of
this route. Their earlier findings remain evidence only. The new tool
never sources `.env` or generated shell and never extracts an image file.
Immutable read-only mounts retain their **original paths**, so the
staging-rewrite risk does not arise. The live Docker API round-trip compares
effective settings rather than assuming CLI reconstruction is exhaustive.

### Final checks and unverified parts

Author command:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check_live.py
```

Final output: `PASS 19 recorded checks; fixtures only; real Docker/service
calls = 0`. Count query: `len(json.load(open(
'bench/model-performance-d9d10/gx10-2/immutable-live-checks.json'))['cases'])`.
This records source generation independence, complete candidate comparison,
unchanged mounts/source, omission of inherited image env from the payload,
unknown-field loss rejection, secret/unknown env refusal, unsafe mounts,
watcher launch/loss failures, lost start response, timeout, bad listeners,
restart-policy readback failure, successful policy readback, and supervisor
command construction. Docker and service adapters are fakes; the actual
Docker socket was never opened by this test. The saved fixture plan is
explicitly marked `NONDEPLOYABLE FIXTURE` with fabricated IDs/host.

No claim is made about real Docker API acceptance/normalization until the
owner's stopped-candidate check passes. No real engine boot, memory/graph
capacity, block1600, performance, model quality or watchdog behavior was
measured. Complete whole-tree testing, writer quiescence, clean brain/tests
and the owner's three-clause gate remain required before the later publish.
No smaller model, context pruning, precision reduction, recall/personality/
perception change or MTP-guard modification is proposed. Reboot watchdog
persistence is deferred separately, not imposed on this bounded experiment.

### Transfer hashes at 06:25:47Z — superseded by rollback correction below

SHA256s (also in `deploy/model-performance-d9d10/SHA256SUMS`):

| File | SHA256 |
|---|---|
| `live_plan.py` | eb20c772fa1122e0ab7e44a4934d127704773371c74cbb844507b85fe3f2e8d7 |
| `boot_actor.py` | 387ffeb4950af5e65c67b99e9c04f965637946a7dea151b2391496caa70fd22a |
| `check_live.py` | ff311058ae6391ff0be6d75fcfdfa1e5466c5f51411b20a045e36670982b792b |
| `OPERATIONAL.md` | 4098d85fbe60debee6323c23ecabfe40684bd0280a055d1182b1c9ffd7c3ed30 |
| `README.md` | 7029b51f0c20bcfba970c316fec4b84f7158c703fcf4f6028fbf01be284ff4e1 |

Only the first two are operational dependencies (Python standard library).
`check_live.py` is review evidence with gx10-2-local source/fixture paths,
not an owner-side launch command. The planning owner transfers the exact
small files; this worker did not message, copy to or inspect the other box.

Close-out: `systemctl --user show` again read STT/TTS/Tier B active, unchanged
PIDs 3048135/4037697/4037008 and NRestarts=0. Shared launcher SHA256 remains
`db92ce8250b7a5e4f3219c010ab5f36a5489797b4a16bb926e7546ce2b91efa8`.
`du -sh` read 1.8M of small source/text scratch on tmpfs, 112K deploy
package and 72K bench before this final note/manifest. Existing modules,
images, checkpoints and services remain unchanged. No git mutations or
deployment; all review artifacts remain uncommitted.

## Rollback supervision correction — final 2026-09-22T06:32:19Z

Planning identified an execution gap in the earlier rollback instructions:
foreground `docker start old_id` followed by foreground Python watcher
launch could lose its second step if the harness died. Those instructions
have been removed. `OPERATIONAL.md` now renames only stopped containers,
then launches **`hexapod-d9d10-rollback.service`** with the actor's
`--rollback` option. That service owns the entire start, watchdog launch,
active-state check, bounded readiness/listener monitoring and original
restart-policy readback. It has a dedicated `rollback-policy.log`, the same
1200-second internal ceiling, 1500-second systemd ceiling and 256-MiB
service memory ceiling. The first owner log read is scheduled at +60 seconds,
then each minute; the actor checks every five seconds. No broader lifecycle
redesign or installed unit change is included.

Rollback checks both retained identities and requires both containers
stopped, with the original baseline canonical. It temporarily sets the
baseline's policy to `no` before starting. A watchdog failure/loss, lost
start response, readiness timeout, bad listener or failed policy readback
leaves that baseline stopped with `restart=no`, without changing image,
engine argv, module mounts or the rejected candidate. A successful rollback
restores/read-backs `unless-stopped`. It cannot run as a foreground shell
or scope: the entry point requires the **exact** rollback service cgroup
component and a systemd invocation ID; candidate boot requires its own
distinct service.

`live_plan.py` gained one narrow opt-in for rollback retries: recheck can
normalize only the known **stopped + restart=no** failure state to the
captured baseline policy for comparison. All other Config/HostConfig fields,
image metadata and file receipts must match. Default capture/create/check
behavior is unchanged. This file was frozen before the remaining correction
work, and its frozen hash remains
`bcc9fe83d43e4e3980b40b84aa229dcf06cb6be7dc0431ffbab69139ed5c3f92`.

Archive-path review: the code present at this correction already used
`Path(log).parent / 'archive'` (the prior correction had removed the stage
path). The new command-sentinel assertion explicitly requires that exact
`MEMWATCH_ARCHIVE_DIR` argument and rejects any `stage/logs` argument.
Candidate and rollback logs therefore archive under the window record's
`archive/`, matching the instructions. No actual archive operation ran.

Final validation command:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check_live.py
```

Output: `PASS 30 recorded checks; fixtures only; real Docker/service calls
= 0`. Count query: `len(d['cases'])` for
`bench/model-performance-d9d10/gx10-2/immutable-live-checks.json` = **30**.
**DATED NOTE, 2026-10-03 (gx10-2).** Two of the three figures above are stale or
were never right, and the harness was re-run on this box to say which is which
rather than taking either from a report:

```
$ PYTHONDONTWRITEBYTECODE=1 python3 deploy/model-performance-d9d10/check_live.py
PASS 36 recorded checks; fixtures only; real Docker/service calls = 0
```

* **The count is 36, not 30, and the file has never held 30.** The paragraph above
  quotes the output as `PASS 30 recorded checks` AND states the count query
  `len(d['cases'])` = **30**; run against the file it names, that query returns
  **36**, and `bench/model-performance-d9d10/gx10-2/immutable-live-checks.json` has
  exactly ONE revision (`3a9ad747`, the commit that recorded this file) in which it
  has always held 36.
* **AND THE MECHANISM, which is the part worth keeping:
  `check_live.py` IS A GENERATOR, NOT A CHECKER.** Its last three lines
  (`:440-442`) WRITE both `immutable-live-checks.json` and
  `immutable-live-fixture-plan.json` on every run, unconditionally. So the prose and
  the file can disagree INSIDE ONE COMMIT without anybody editing either by hand:
  the 30 was written from an earlier run, the harness then grew, a later run
  regenerated the JSON to 36, and the sentence was never re-read. That is the
  "an instrument arriving looks exactly like the quantity changing" family -- the
  harness's own size is the moving quantity, and gx10-1 now reports 42 -- and it is
  why the number here is worth nothing without the run that produced it. The
  original lines stay as written, because a results file is a record and a
  correction goes beside it with a date.
* **A WARNING FOR ANYBODY WHO RUNS IT: the run rewrites gx10-2's recorded
  qualification evidence.** This note's own `check_live.py` run left
  `immutable-live-fixture-plan.json` modified -- `gpu-memory-utilization` 0.753 ->
  0.700, `max-num-seqs` 8 -> 4, `max-num-batched-tokens` 8192 -> 2048, the cudagraph
  capture sizes narrowed to [1,2,3,4] -- because it regenerates the plan from
  whatever `live_plan.py` says NOW, and gx10-1's reviewed halving has since landed.
  **It was reverted with `git checkout --`, byte-for-byte**: that file is the record
  of what was qualified at the time and not a scratch output, and a file named
  `immutable-` that a read rewrites is a trap for the next reader. If the plan is
  meant to follow the live engine, that is a deliberate regeneration for whoever
  owns the tooling to commit, not a side effect of someone checking a figure.
* **The output FORM on this box is unchanged**, which is the opposite of what I was
  asked to note and is worth stating plainly: the line above is what the harness
  prints here today, in the same `PASS N recorded checks; fixtures only; real
  Docker/service calls = 0` shape the paragraph quotes.
* **A form change is reported from gx10-1** -- `PASS-WITH-1-NOT-RUN 42 recorded
  checks, 1 NOT RUN`, at commit `7da5aaf3` -- and **that hash resolves neither in
  this tree nor on origin** (`git cat-file -t` fatal, `git branch -r --contains`
  malformed), so it is a change in that box's unpushed work. It is recorded here as
  RELAYED and unverified rather than as a fact about the harness: whichever form a
  future reader meets depends on whether that commit has landed, and the count it
  prints (42 against this box's 36) is a different population from this file's.

Nothing here changes what the paragraph concludes -- fixtures only, zero real
Docker or service calls, every negative path asserted -- which is the claim the
section exists to make.

New controls exercise rollback success, watchdog launch/loss, timeout,
non-loopback listener, policy-readback failure, lost start response, retry
after watchdog failure, refusal of unrelated config drift, exact candidate/
rollback cgroup requirements and archive location. The negative paths
assert that the restored baseline stops and the rejected container remains
unchanged. These are fake Docker/service tests; neither restore nor boot
has been run operationally.

**Current frozen transfer SHA256s** (`SHA256SUMS` and `final-hashes.json`,
the latter with an empty `pending` list):

| File | SHA256 |
|---|---|
| `live_plan.py` | bcc9fe83d43e4e3980b40b84aa229dcf06cb6be7dc0431ffbab69139ed5c3f92 |
| `boot_actor.py` | 8ea67705103716e4c206c850a2e043be11ad573d0b4aeffb4dde9429bd2bd44a |
| `check_live.py` | 2b6a89d4a3aa4c6f690431c38aabc48a3cef85615a88f7cbafc5221d3296a730 |
| `OPERATIONAL.md` | 77c0e14d66c9e64b65c1aa25da6cf8e464fd8bb49d9729f47a465302bb3ae36d |
| `README.md` | 8f6cea30b6b3e9221126d6b66e516ed973a8d5d612746d4045070af08ae63dd2 |

At 06:32:19Z, the same selected `systemctl --user show` query again read
STT/TTS/Tier B active, PIDs 3048135/4037697/4037008, NRestarts=0. `du -sh`
read tmpfs scratch 1.8M, deploy package 132K and bench 76K. No operational
launch, service mutation, other-box access, model build/download or git
mutation occurred. Review edits remain uncommitted; prior real-world
qualification limits still apply.

## Owner round-trip refusal reported; local audit 2026-09-22T06:35:47Z

Planning reports that gx10-1 capture passed, Docker created a stopped
candidate, complete comparison refused, and the candidate was deleted with
the live source unchanged. This is an owner-reported result, not a gx10-2
observation. Sanitized differing field paths/types are still pending.

Read-only inspection of `make_plan`, `behavior`, `compare_candidate` and
the fake daemon confirms the expected delta remains limited to engine
seqs/batch/capture list, immutable image reference and initial restart
policy. Environment reconstruction is checked by key/value; mount ordering
is normalized. An own-box synthetic dictionary audit confirmed that other
list ordering, null versus empty mapping, and omitted fields still fail
comparison. These are descriptions of the checker, **not guesses about
which field Docker changed**. The fake daemon copies HostConfig directly
and therefore does not model real daemon normalization; its passing tests
never established that real round-trip behavior.

No payload, normalization or frozen code was changed. The next correction
must be derived from the owner's actual field evidence and keep refusal/
deletion and complete comparison intact; no blanket ignored fields or
weakened equality is proposed. Frozen `live_plan.py` remains
`bcc9fe83d43e4e3980b40b84aa229dcf06cb6be7dc0431ffbab69139ed5c3f92`.
No Docker operations, service changes, other-box access or git mutations
were performed during this audit. An import-generated bytecode cache was
removed from this task's own directory; no existing artifact was removed.
Close-out `du -sh`: 1.8M tmpfs scratch, 132K deploy, 76K bench.

## OomKillDisable correction — 2026-09-22 06:43Z

Planning relayed the owner's 06:39:50Z confirmation: source
`HostConfig.OomKillDisable` was null, candidate was Boolean false, and this
was the sole difference. The unchanged gate refused/deleted the stopped
candidate and source recheck passed. This is owner-reported evidence;
no gx10-1 access or Docker operation ran from this worker.

Verified primary source: [Moby v28.3.3 daemon_unix.go](https://github.com/moby/moby/blob/v28.3.3/daemon/daemon_unix.go#L351-L354),
`adaptContainerSettings`, lines 351–354, maps nil OomKillDisable to false.
Lines 441–447 clear the option to nil when unsupported. This establishes
why null and false can represent the OOM-killer-enabled default; it does
not establish why this particular source originally stored null.
Local installed `dockerd --version` is 29.2.1, build 6bc6209;
`docker --version` is 29.2.1, build a5c7197. Installed docker-create(1)
shows `--oom-kill-disable[=false]` at decompressed line 293. Compressed
manpage SHA256: d043a3f735a70c4c2bb6dafeb260f3467ca9c99564e54ba27ddcba006d5a12e1.
Local static disassembly exposed a nil-check/allocation, but the available
debug information did not establish the field/type; it is not treated as
proof. Local matching source was unavailable, and matching-version web
fetches failed. The cited v28 source is a verified versioned reference,
not an assertion about the installed binary or the owner's Docker version.
Only small public source pages were read through the web tool; no source
checkout, package/model download, build or dependency installation ran.

The correction is restricted to `compare_candidate`: deep-copy both
comparison views and canonicalize only explicit null or literal false at
`host.OomKillDisable` to false. Literal true, missing fields and non-Boolean
values (including integer zero) are refused on either side. All other
Config/HostConfig/Mounts comparison and effective-command checks remain.
`behavior`, captured raw payloads, source fingerprint algorithm, file
receipts and source recheck are unchanged; existing capture files require
no migration. A source changing from null to false still fails recheck.

Author validation: `PYTHONDONTWRITEBYTECODE=1 python3
deploy/model-performance-d9d10/check_live.py` returned **PASS 36 recorded
checks; fixtures only; real Docker/service calls = 0**. The fake daemon now
models the actual null-to-false creation result. Added checks cover both
equivalent directions, no mutation of inputs, unchanged raw capture and
strict source recheck, true/missing/non-Boolean rejection, and deletion of
only the stopped candidate for true or unrelated null-to-empty drift.
All prior candidate/rollback fault tests and generation checks still pass.

These hashes supersede the preceding frozen manifest:

| File | SHA256 |
|---|---|
| `live_plan.py` | `ac565a8e6577b035e194e8a9a2081d3d6ef0f347ae4b3dc5edd0086802687f1e` |
| `boot_actor.py` | `8ea67705103716e4c206c850a2e043be11ad573d0b4aeffb4dde9429bd2bd44a` |
| `check_live.py` | `dcc3f35cd610234bc5cc5e3aa1722583814ca9d6b1895ce104d756838c21fb1d` |
| `OPERATIONAL.md` | `77c0e14d66c9e64b65c1aa25da6cf8e464fd8bb49d9729f47a465302bb3ae36d` |
| `README.md` | `425880455c14794d1e8ede54c60dd4634769735c5e2e1f86d6e0a8505d4a1285` |

`SHA256SUMS` and `final-hashes.json` agree; pending is empty. Changes are
ready for transfer and one owner stopped-candidate qualification. No
engine/source-container operations, service changes, other-box access or
git mutations occurred during this correction. Prior operational and
quality/performance qualification limits remain.

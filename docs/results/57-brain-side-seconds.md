# Task 57: A/C/B/D preparation and bounded A.3, gx10-1

Current status: Task57 source committed/pushed; **A/C/B/D live; final B publication at ae48fbde**,
D9/D10 engine accepted; original engine retained stopped for rollback. See the publication entry below.
Final integrated offline suite: **5830 passed, 13 deselected, 1 xfailed**,
zero CPU throttling; see 06:40Z final validation below.
A.3 stopped on background load after one valid request-1 pair; inconclusive,
no request-2 data. See the final preparation entry below for evidence and
publish prerequisites. Earlier entries preserve their original scope/status.

## 2026-09-22 inspection; no publish

Authorized scope: reconcile tasks 57/58 and writers, read existing ordinary-turn
instrumentation, implement Part A if unowned. No new inference requests, engine
restart, brain restart, deployment, state-changing git, other-box access or agents.
Chosen model, context, history, recall, personality and perception are unchanged.

Base HEAD: `262f777e9db781f45777285913bb8fd716fab1da`. Initial `git status
--short` showed only `?? bench/57/`; its pre-existing
`bench/57/gx10-1/A-read3-pair-block1600.py` was neither changed nor run.
There was no results 57 file. This entry creates it; existing records are preserved.
New raw evidence is in `bench/57/gx10-1/inspection-20260922/`.

Read CLAUDE.md, the relevant topology/contracts/voice sections of REWRITE-PLAN.md,
compute/serving sections of DESIGN-SUMMARY.md, tasks 57/58, results 56/58 and the
latest planning handoff. No root AGENTS.md exists here or at /home/ryan or
/home/ryan/Repos. The Windows draft plan is not present; D9/D10 definitions are
therefore not assumed.

### Ownership reconciliation

At 05:30:48Z, `lslocks -o PID,COMMAND,PATH`, filtered to thread-writer-locks and
this repo, showed only this thread's writer lock, held by PID 2504626. No
`.git/index.lock` existed. `ps -C codex,claude -o pid,ppid,comm,lstart` plus
exact-PID /proc cmdline/cwd reads identified 2504626 as the managed app-server,
2504830 as its update loop, and 2527621 as an app-server proxy; no Claude
process was returned. All had cwd /home/ryan. These observations support no
competing local task writer at the read; they are not a permanent lock on
future edits. The latest committed handoff says gx10-1 stood down on boot 3.
No competing ownership of Part A was found. Recheck writers before any publish.

### Actual serving state

`state.json` records time, commands' selected outputs, full redacted argv, mounts,
listeners, version strings, unit settings and boot lines. It was captured using
`docker inspect qwen38-flash`, `docker logs --timestamps --since <StartedAt>
--tail 150000 qwen38-flash` (retaining only boot identity/block/KV/SERVE lines),
`ss -ltn`, and `systemctl --user show brain.service
hexapod-memwatch-qwen38-flash.service -p Id -p MainPID -p ActiveState -p Restart
-p FragmentPath -p UnitFileState -p Transient -p ActiveEnterTimestamp`.
No docker exec or image extraction was used. Logs were filtered in memory.

- Container `654c40bdb5f6dd08c98ee9ccc7ea47a26829d29e91898c0de1d67a84eadfb176`
  is running, not OOM-killed, restart count 0 (inspect fields, not a log count).
- Image `vllm/vllm-openai:qwen38-flash-next`, immutable ID
  `sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a`.
  Runtime stage `e74e7af934c1-mtp0-d8`; task 58 pins upstream
  `e74e7af934c19799eca5a2c0dc9f97bc6decd784`.
- Engine initialization resolves `local-inference-lab/Qwen3.8-Flash-Next-NVFP4`
  at `7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd`. This is the running
  engine's log, not a fresh checkpoint hash. No bulk model reads performed.
- vLLM `0.1.dev20073+g8e685d198`; host kernel `6.17.0-1032-nvidia`, driver
  `580.173.02`, test Python `3.12.14`, pytest `9.1.1`. CUDA toolkit version
  was not independently queried.
- Argv: context 262144, sequences 4, batched tokens 2048, GMU .753, fp8 KV,
  bfloat16 mamba state, lazy safetensors, chunked prefill, priority scheduling,
  request logging and prompt-token details; compilation mode 0,
  FULL_DECODE_ONLY capture [1,2,3,4]. Speculative config None (MTP off).
  Full argv is in state.json; no credentials were emitted.
- SERVE `2026-09-21T19:24:20.363257851Z`. Block 1600 at 19:22:42Z;
  KV 14.24 GiB / 1,109,187 tokens / 4.23x at 262144 at 19:23:44Z.
- Brain live process PID 1383591 environment was parsed without execution
  with an explicit non-secret whitelist: prefix block 1600, history max
  blocks 8 (12,800 tokens), thinking 0. File and process agree. Evidence:
  `live-brain-settings.json`. Config's default budget remains 21. No history
  or context reduction. The brain unit has been active since 18:50:51Z.
- Docker restart is `unless-stopped`, memory limit 96 GiB, host network.
  Watchdog `hexapod-memwatch-qwen38-flash.service` is active, MainPID
  1432668, Restart=no, Transient=yes, UnitFileState=transient. It does not
  persist across reboot while the container does. No repair authorized here.
- API listener `127.0.0.1:18300`; env binds `VLLM_HOST_IP=127.0.0.1` and
  `GLOO_SOCKET_IFNAME=lo`. `ss -ltn` retains the high loopback listeners;
  non-loopback listeners are SSH, RDP and brain LAN addresses as in task 58.
  No new attribution of individual internal sockets to processes is claimed.
- Model-lock disagreement remains: first `tier-a` TSV row in deploy/models.lock
  names EXL3 `wrldsuksgo2mars/Qwen3.8-Flash-Next-EXL3-K4.25-v1` at
  `73a050c27b8c488c65acd6d1c74e45ff02be5fab`, unlike the live boot identity.
  Existing app.py:520 compares repo and snapshot, so this is a mismatch.
  No lock rewrite and no new /health or /v1/models request was made.

### Part A: reviewable change and failure before pass

Only production change: `brain/src/brain/gateway/gateway.py:1082` now requires
`req.thinking` as well as a nonzero configured budget before adding
`thinking_token_budget`. Enabled-thinking semantics are unchanged, including
omission for None/0 and preservation of the existing int conversion.

Construction audit command: `rg -n 'thinking_token_budget' brain/src --glob
'*.py'`. The only production assignment is gateway.py:1085. Its common `_body`
is used by stream_turn (:750), complete (:850) and complete_json (:866).
Turn construction sites engine.py:3451 and :3478 pass the configured budget;
app.py:997-1001 resolves BRAIN_THINKING and BRAIN_THINKING_BUDGET. Thinking-off
must therefore be tested with a nonzero budget, not only a default None.
Existing deep_think test covered enabled 1200 and an absent budget, missing
this failure. The new `tests/test_thinking_budget_body.py` covers stream and
completion bodies with thinking on/off and None, 0, 21, 1200 budgets.

Commands from the repo root, all local tests with no model inference:

```
PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest tests/test_thinking_budget_body.py
# Before production fix: 4 failed, 12 passed (A-before.txt).
PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest tests/test_thinking_budget_body.py tests/contract/test_model_gateway.py tests/rules/test_tools_deep_think.py
# After: 135 passed, 1 skipped, 2 deprecation warnings (A-after.txt).
PYTHONDONTWRITEBYTECODE=1 .venv/bin/pytest -m 'not live' tests/rules/test_run_engine.py tests/rules/test_decode_pacing.py tests/test_prefix_warm.py
# 209 passed, 8 warnings (A-regression.txt).
.venv/bin/ruff check brain/src/brain/gateway/gateway.py tests/test_thinking_budget_body.py
# All checks passed after correcting the new test's import grouping.
git diff --check
# Passed.
```

Tests ran between 05:31 and 05:34Z. The logs retain warning details; they concern
Starlette/anyio deprecations and invalid escape sequences, not new failures.
Whole-tree validation has NOT run: this is a bounded offline change, not a
publish. No speedup is claimed. A.3's matched requests and post-publish
ordinary-turn comparison are explicitly untested and were not authorized.

### Existing ordinary-turn baseline and instrumentation

`python3 bench/57/gx10-1/inspection-20260922/read_baseline.py` reads SQLite with
mode=ro. The full parameterized SQL, exact window and selection are retained
in `baseline.json` and the script. Window: boot-3 SERVE through
2026-09-22T05:32:25.666229+00:00. JSON is decoded twice when the stored value is
itself a JSON string; the first attempted reader exposed this and was corrected
before any count was reported. No conversation text was selected or saved.

The query selects model_gateway rows by timestamp and earliest ledger id per
(tags.session, tags.run_id) with consumer=turn. On reachy this yields 49 first
calls, 47 with TTFT: median 1417.227 ms, maximum 7714.453 ms. Query and raw
selected rows are in baseline.json; interpretation in baseline-interpretation.json
uses all non-null first-call TTFTs, separately by session. First-call closure
labels: GeneratorExit 36, no error 10, CancelledError 3. The initial baseline
script also reports the narrower no-error population (10, median 1408.469 ms,
max 2623.610 ms); that is not the whole ordinary-turn baseline. GeneratorExit
can be intentional first-clause stream closure. It is not an engine outage
classification. Inner voice reachy-iv is separate, never pooled with reachy.

The runs table contains state-transition records, so its grouped PENDING counts
are historical events, NOT current active runs. No quiet-gate claim is made.
Gateway rows carry per-call TTFT, usage and run/session tags (engine.py:3457);
the gateway source's decode-pacing rows carry continuation timings and clause
metadata (engine.py:4360 onward). The run summary's first TTFT and last usage
must not be combined as one request. Closed first streams can lack terminal
usage; no matched-uncached comparison or send-to-first-delta decomposition was
attempted here. These are observational timings, not isolated engine TTFTs or
before/after evidence. Recent warm rows and counts by consumer are retained
with the same query, not used to predict ordinary-turn performance.

### Landed status and exact next safe step

- **A:** absent at HEAD; builder fix and regression are now uncommitted,
  tested, not live. Measurement/publish incomplete.
- **B:** not landed: app.py:2240 issues one warm request, no bounded repeat
  to cached-token stabilization or pass-count row.
- **C:** not landed as specified: existing warm loop has run/audio guards and
  admission-time ambient cancellation, but no task-57 onset hold/abort and
  warm_held/warm_aborted/appraiser_held instrumentation. Task-54 onset plumbing
  already exists; it is not proof that this task's consumers use it.
- **D:** incomplete: existing model-lock comparison exists, lock still stale;
  align.py:421 accepts the operator pin without cross-checking the engine boot
  line. Actual block agreement today does not implement a mismatch warning.

  > **DATED CORRECTION, 2026-09-25 (task 111 A.1). BOTH HALVES OF D ARE
  > IMPLEMENTED AND THE THREE LINES ABOVE ARE STALE.** They are kept as the
  > 2026-09-22 state; this is what a reader gets today.
  >
  > `brain/src/brain/engine_boot.py` exists: `parse_boot` reads the engine's
  > own start line out of `docker logs` (it matches "Setting attention block
  > size to N tokens"), and `compare_boot` sets `block_agrees`, `lock_agrees`
  > and a `warnings` list, appending `f"prefix block {pin} differs from engine
  > boot {boot['block']}"` at `engine_boot.py:70-71` and "model lock differs
  > from engine boot repo/snapshot" at `:72-73` — the mismatch warning this
  > bullet says is not implemented. It is scheduled at `brain/src/brain/app.py:2090`,
  > run in `_verify_engine_boot` at `app.py:4199-4206` (which logs every
  > warning through `log.warning("engine verification: %s", ...)`), and
  > published on `/health` as `engine_verification` at `app.py:4267`. Five
  > tests cover it in `tests/test_engine_boot_verification.py`. Landed at
  > `8df78fac` ("brain: prepare staged task 57 budget, admission, warm and
  > identity fixes").
  >
  > The fallback that caused the original fault is gone as well:
  > `brain/src/brain/context/align.py:84-96` removes `DEFAULT_BLOCK_TOKENS`
  > 1568 and the brain now refuses to start unpinned
  > (`tests/rules/test_context.py:388-441`).
  >
  > **How this was established**: the files, functions and line numbers above
  > were read at HEAD `39458ba3` on 2026-09-25, not taken from
  > `docs/results/111-phase-5-carried-items.md`, which is where the staleness
  > was noticed (its next-slice row 34). Nothing was restarted and no engine
  > was asked anything.
- **D9/D10:** no occurrences in the local recreate script, whose header says
  D1-D8; `rg -n 'D9|D10' deploy/qwen38-mia-recreate.sh` returns no matches.
  No evidence they landed here. Their absent Windows definitions prevent a
  semantic equivalence claim. The watchdog is observably still transient.

Next safe step: review the uncommitted one-condition fix and regression, then
obtain the next bounded instruction. Do not restart to exercise it now.
Before any later publish: reconcile writers again, validate the whole tree,
resolve the dirty brain/tests state under the user's git policy (this session
must not commit), identify the approved clean revision, and read all three
quiet-gate clauses together: no non-terminal run, no engine-side ERROR since
SERVE, and /v1/models 200. Existing transition rows or a running container alone
do not satisfy that gate. Name unit-install/no-op and announce the publish.

At close, no deployment/config/git mutation has occurred. Source fix and tests
remain on disk for review; the already-running brain has not reloaded them.
`du -sh /tmp/claude-1000` read 258M of pre-existing shared scratch; this task
created nothing there. New task text evidence read 72K before this results
write; final byte inventory is in close.txt. No bench file exceeds 5 MB.

## 2026-09-22 continuation: C, B, D preparation in progress (06:09Z)

The planning dispatch extended exclusive scope to C, B, D, still with no publish,
restart, inference benchmark or state-changing git. Initial recheck showed only
this thread's writer lock and exactly the Part A changes previously recorded.

C now extends the existing SpeechHold/deferred-warm callbacks with task-54's
in-process onset publisher (the source of speech-onset.json), plus independent
live voice-run state. It polls only while a warm is in flight or pending. Missing
onset observation fails open for that observation, not for a known live run.
Onset aborts select only warms and do not discard deferred work. The existing
voice-admission drop behavior remains when a real turn arrives. Proactive work
retains pending state and rearms its existing one-shot jobs when held.

B now repeats startup/reseal/fold warms up to three requests, records per-pass
state, and stops on observed stability, regression, or unavailable terminal
usage. A fingerprint covers messages, tools and thinking; different prompt
shapes are not convergence pairs. Periodic/ordinary single warms retain their
one fallback retry; a capped repetition cannot report an unsent fallback as
successful. Review found and corrected that cap/fallback interaction, and found
the initially coupled onset/run observation; both have regression coverage.

D now prepares exact-container/boot verification off the event loop, with
per-command timeouts and unavailable distinguished from mismatch. No metrics
block is used. The lock relabels 37 old EXL3 rows as optional retired and adds
50 current checkpoint entries from the existing task-58 receipt manifest;
all current paths were stat-size checked, not bulk rehashed. The query and
old first TSV line are in D-lock-reconciliation.json.

Failure-before evidence: C-before.txt (2 failures: onset admission and mid-warm
abort); B-before.txt (4 failures: missing repetition); D-before.txt (3 failures:
missing boot verification). Initial integration exposed an obsolete one-pass
rewarm assertion and the missing single-pass fallback; both were corrected.
A test fixture initially constructed EngineError without its required body;
that fixture was fixed before trusting the fallback cases.

Focused current coverage: BCD-expanded.txt, 123 passed, 11 pre-existing
pytest-mark warnings. This includes existing fresh-mic/zero-byte sequence tests,
onset without an admitted turn expiring and resuming, onset between passes,
independent run-state flips, appraiser resumption and proactive proposal
retention/rearming. Final validation and further checks will be appended.

Whole-tree offline validation started in systemd user SERVICE
hexapod-task57-offline-tests, its own cgroup, RuntimeMaxSec=900, MemoryMax=4G,
CPUQuota=200%, log whole-tree.txt (ulimit -f 9000). Temp files are under
/dev/shm/hexapod-task57-tests. Command: uv run --offline --no-sync with the
installed perception unit's exact four overlays (nvidia-nvimgcodec-cu13==0.9.0.20,
opencv-python-headless==5.0.0.93, tensorrt==11.3.0.99, cuda-python==13.4.1),
pytest -m 'not live and not slow'. The exclusions avoid engine requests and
hardware/model replay beside the live engine; they remain publication
limitations. No dependencies were changed. Scheduled log reads occurred during
implementation, including 06:09Z; completion is not yet claimed. The first run
has failures that must be examined; it is not a publish gate pass.

## 2026-09-22 final preparation and bounded A.3 outcome (06:29Z)

This entry supersedes the earlier in-progress statuses, not their historical
observations. Planning explicitly extended scope to uncommitted A/C/B/D and then
to one narrow direct-engine A.3 experiment after validation. No publish was
performed. Part E and live before/after measurements remain outside this dispatch.

### Validation and failure diagnosis

`whole-tree-final.txt` completed at 06:21:06Z: **3 failed, 5827 passed,
13 deselected, 1 xfailed**, 181 warnings, 274.52 s. It is not described as an
all-green whole-tree run. Its three remaining failures were resolved/diagnosed
with the focused reruns below; planning explicitly directed not to repeat
unrelated passing tests.

The full-tree command was the installed perception overlay, offline and without
sync, with both temp and runtime state isolated:

```sh
TMPDIR=/dev/shm/hexapod-task57-tests \
XDG_RUNTIME_DIR=/dev/shm/hexapod-task57-tests/runtime \
PYTHONDONTWRITEBYTECODE=1 \
/home/ryan/.local/bin/uv run --offline --no-sync \
  --with nvidia-nvimgcodec-cu13==0.9.0.20 \
  --with opencv-python-headless==5.0.0.93 \
  --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
  pytest -m 'not live and not slow'
```

It ran in user SERVICE `hexapod-task57-offline-tests-final`, own cgroup,
RuntimeMaxSec=900, MemoryMax=4G, CPUQuota=200%, file-size ceiling 9000 blocks;
stdout/stderr went to `whole-tree-final.txt`. The 13 excluded live/slow cases
remain unvalidated here; this does not establish hardware or live-session parity.

1. `test_record_start_lands_a_row_in_a_real_ledger`: the fixture monkeypatched
   `engine_identity`, but `start_rows(probe=engine_identity)` had already bound
   the original function. Thus these two method-level fixtures inadvertently
   performed a real read-only `/v1/models` GET. That endpoint reports the repo
   without the resolved snapshot; agreement correctly remained false. Fix:
   monkeypatch `start_rows` with `partial(start_rows, probe=fixture)`, keeping the
   real row builder and the real throwaway SQLite schema/FTS check. No production
   comparison was relaxed. The complete 24-test start-row module now passes.
2. Crop p95 was 6.357 ms against the unchanged 1 ms limit, and the SEV tick was
   18.44 ms against the unchanged 10 ms limit. `timing-check.txt` reproduced the
   crop failure at 6.092 ms p95 with OpenCV's **20 threads** inside a two-core
   quota. The cgroup recorded five throttled periods and 6,072,834 cumulative
   throttled microseconds (including import; two periods were added during
   pytest). This is test-runner resource interference, not evidence that task 57
   changed either perception algorithm.
3. `timing-serial.txt`: **26 passed in 0.56 s**, consisting of the entire
   start-row module plus both exact timing tests. OpenCV was set to one thread,
   OMP/OPENBLAS threads to one, with the same two-core quota, and `cpu.stat`
   reported **zero throttled periods / zero throttled microseconds**, before and
   after. No threshold, skip marker, timing assertion, or perception production
   code was changed. This validates the checks under a non-throttled test
   configuration; it does not certify live perception latency.

Exact focused service launch (the Python wrapper additionally printed OpenCV
thread count and its cgroup's `cpu.stat` before/after, as retained in the log):

```sh
systemd-run --user --unit=hexapod-task57-timing-serial --collect \
  -p RuntimeMaxSec=180 -p MemoryMax=2G -p CPUQuota=200% \
  -p WorkingDirectory=/home/ryan/Repos/Hexapod \
  -p StandardOutput=append:/home/ryan/Repos/Hexapod/bench/57/gx10-1/inspection-20260922/timing-serial.txt \
  -p StandardError=inherit \
  --setenv=TMPDIR=/dev/shm/hexapod-task57-tests \
  --setenv=XDG_RUNTIME_DIR=/dev/shm/hexapod-task57-tests/runtime \
  --setenv=PYTHONDONTWRITEBYTECODE=1 \
  --setenv=OPENBLAS_NUM_THREADS=1 --setenv=OMP_NUM_THREADS=1 \
  /home/ryan/.local/bin/uv run --offline --no-sync \
  --with nvidia-nvimgcodec-cu13==0.9.0.20 \
  --with opencv-python-headless==5.0.0.93 \
  --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
  python -c 'import cv2,pytest,pathlib; cv2.setNumThreads(1); print("OpenCV threads",cv2.getNumThreads(),flush=True); p=pathlib.Path("/sys/fs/cgroup")/pathlib.Path("/proc/self/cgroup").read_text().strip().split(":")[-1].lstrip("/")/"cpu.stat"; print(p.read_text(),flush=True); code=pytest.main(["-ra","tests/rules/test_brain_started_row.py","tests/rules/test_perception_mint_crops.py::test_the_crop_costs_the_tick_less_than_a_millisecond","tests/rules/test_perception_sev.py::test_the_tick_side_is_cheap_and_the_trigger_arms"]); print(p.read_text(),flush=True); raise SystemExit(code)'
```

Earlier integration corrections are retained in the logs, not hidden: current
model identity fixtures; repeated-warm request counts; gaze path assertions
made independent of `/tmp`; SEV fake client's existing `on_sent` callback API;
and health key registration. The first suite's live-onset-file absence sentinel
was investigated before rerunning: the file's mtime/ctime was 05:39:11Z, before
the suite's 06:07:07Z start, owned by the running brain PID 1383591. No test
modified that live file. `onset-isolation-investigation.json` records this;
subsequent runs isolated `XDG_RUNTIME_DIR` as well as both onset-path overrides.
The sentinel itself was not weakened. Final file timestamps are unchanged.

Final changed-file Ruff check and `git diff --check` passed.
`.venv/bin/python tools/row_keys_lint.py` reported 20 registered files clean,
with two existing explicit ignores. Python 3.12.14, pytest 9.1.1; dependency
versions were neither installed anew nor changed.

### A.3: inconclusive; stopped on live background load

The old untracked `A-read3-pair-block1600.py` was read in full and not changed or
run. It is unsuitable for this comparison: it combines budget and continuation
as different arms, changes user text between arms, allows cache/uncached
count tolerances, counts the role header as TTFT, and lacks per-request engine
counter deltas and onset abort. Its dry-run prints a plan rather than bodies.

New local text-only harness: `a3_compare.py`, with gate helpers in `a3_gate.py`.
`--dry-run` saved all four exact structural bodies in `A3-dry-run.json`, content
withheld using lengths/hashes; complete body and prompt hashes are retained.
Bodies come through production `_body`; the budget21 arm explicitly restores
the pre-fix field. Within each position, budget21 versus absent is the only
body difference. Both use thinking=false, priority=0, streaming continuous
usage and the same synthetic system/user messages. Position 1 cap=40; position
2 adds a fixed assistant prefix, continuation=true, generation prompt=false,
cap=472. These are controlled text-only shapes: no tools, actual user context,
robot socket, session request, production DB write, or first-clause cancellation.
Both streams run to terminal usage for exact cache matching. The fixed second
prefix/cap is not claimed to be a measured live continuation.

Limits were six valid budget-comparison pairs **total**, three per position,
twelve attempted pairs, six warm requests, thirty POSTs maximum and 180 seconds.
The user SERVICE `hexapod-task57-a3-compare` had RuntimeMaxSec=200, MemoryMax=512M,
CPUQuota=100%, own cgroup and `ulimit -f 9000`; log `A3-service.txt`.
Commands:

```sh
.venv/bin/python bench/57/gx10-1/inspection-20260922/a3_compare.py --dry-run
systemd-run --user --unit=hexapod-task57-a3-compare --collect \
  -p RuntimeMaxSec=200 -p MemoryMax=512M -p CPUQuota=100% \
  -p WorkingDirectory=/home/ryan/Repos/Hexapod \
  -p StandardOutput=append:/home/ryan/Repos/Hexapod/bench/57/gx10-1/inspection-20260922/A3-service.txt \
  -p StandardError=inherit --setenv=PYTHONDONTWRITEBYTECODE=1 \
  /bin/bash -c 'ulimit -f 9000; exec .venv/bin/python bench/57/gx10-1/inspection-20260922/a3_compare.py --run'
```

Gate evidence: `A3-gate-initial.json` and `A3-gate-at-run.json` contain queries,
ISO cutoff and results: current nonterminal runs=0, engine errors since SERVE=0,
`/v1/models`=200. Current state is max(id) per run over all rows, not a historical
PENDING count. Errors use the engine's 2026-09-21T19:24:20.363257851Z SERVE cutoff,
exclude designed AmbientAborted, and recognize TierUnavailable/HTTP5xx/connect
failures. In-memory positive/negative controls exercised current versus terminal
state and real engine-error versus designed abort. During streaming the harness
checked onset sequence/effective busy and new/current runs every ~100 ms,
closing its own stream on interruption. It checked identity each request and
rejected load/counter/cache mismatches. It stopped rather than disabling ambient
work or waiting/retrying to manufacture a clean population.

**Observed outcome:** 6 POSTs, 12.257 s, status `Abort: engine load at admission`.
Three warm requests observed cached counts **0, 9600, 9600** of 10709 prompt
tokens. Those are synthetic warm observations, not B's live reseal measurement.
One valid request-1 pair followed:

| Position | Arm | Prompt | Cached | Uncached | First-content TTFT ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | budget21 | 10709 | 9600 | 1109 | 712.177 |
| 1 | absent | 10709 | 9600 | 1109 | 729.507 |

Each retained request had queue/prefill/inference/success counter deltas exactly
1, idle admission/completion, no preemption, and matching prompt fingerprint.
The next absent-arm row measured 734.715 ms with the same counts but had load
at completion and was excluded. The following admission was busy, so its paired
budget arm was never sent. Position 2 has **zero observations**. Raw per-request
usage, timing, engine identity, counters/deltas and exclusion reasons are in
`A3-rows.json`; pair summaries/abort reason in `A3-result.json`.

One retained pair, fixed arm order for that pair, no position-2 data: **inconclusive**.
The 17.330 ms pair difference establishes neither speedup nor regression. No
old-recipe cost is extrapolated, and no production before/after gain is claimed.
No further attempt was made after the stop.

### Complete change inventory and review state

- `brain/src/brain/gateway/gateway.py`: A omits the budget with thinking off;
  C lets onset abort only warm consumers without discarding deferred work.
- New `brain/src/brain/voice_admission.py`: independent effective onset and
  current voice-run guards, bounded warm observation/cancellation, counters.
- `brain/src/brain/turn/engine.py`: current active/queued voice-run predicate.
- `brain/src/brain/scheduler/hold.py`: external admission predicate, existing
  release callbacks and audio-hold behavior retained.
- `brain/src/brain/context/warm_loop.py`: periodic admission hold/counter.
- `brain/src/brain/mind_loop/loop.py`: appraiser held counter and proactive
  hold/rearm while retaining pending work.
- `brain/src/brain/app.py`: guard wiring, one deferred-warm observer, lifecycle
  cancellation; capped startup/reseal/fold repeats, per-pass fingerprint and
  cache state; fallback cap and missing-usage handling; async boot verification
  and health diagnostics. Ordinary/periodic successful warms remain one request.
- `brain/src/brain/context/prelude.py`: resealed warm entry point.
- New `brain/src/brain/engine_boot.py`: bounded Docker inspect/log/inspect of
  exact boot, resolved snapshot and block. It reads no secrets or model bytes.
  Review caught Docker `--tail` hiding an old boot before time filtering:
  removed it and retained both failed/corrected live read evidence. Current
  block1600 and repo/snapshot agree (`D-live-read-corrected.json`).
- `brain/src/brain/row_keys.py`: both health diagnostic keys registered.
- `deploy/models.lock`, `deploy/models.md`: current 50-file checkpoint receipt
  and retired optional EXL3 entries, with provenance/size reconciliation.
  No bulk hash or download. `D-lock-reconciliation.json` preserves the exact
  former first tier-a line for a later authorized commit description.
- `deploy/brain.env.example`: documented knobs only; live env unchanged.
  `BRAIN_PREFIX_WARM_MAX_PASSES=1` restores single-pass behavior plus existing
  shape fallback; default3/clamped1..3. `BRAIN_VOICE_ADMISSION=0` restores prior
  admission behavior. `BRAIN_ENGINE_CONTAINER=qwen38-flash` selects boot read;
  empty reports unavailable without Docker. Missing observation is distinct
  from agreement. Default/rejection/rollback cases have tests.
- New tests: `tests/test_thinking_budget_body.py`, `test_voice_admission.py`,
  `test_warm_repetition.py`, `test_engine_boot_verification.py`.
- Updated tests: `tests/test_prefix_warm.py`; `tests/rules/test_yield.py`,
  `test_history.py`, `test_brain_started_row.py`, `test_body_gaze_relay.py`,
  `test_perception_sev.py`, for new behavior or the diagnosed fixture issues.
- This results file and the dated evidence directory are new. Pre-existing
  `bench/57/gx10-1/A-read3-pair-block1600.py` remains untouched.

A/C/B/D implementation and review are prepared, **uncommitted and not live**.
Changed-source hashes are in `final-review.json`. The chosen model, useful
context/history, recall, personality and perception behavior were not reduced.
Review covered interruption between warm passes, absent usage, cache regression,
shape fallback at the cap, startup hold migration, onset expiry without a turn,
independent run-state protection, and shutdown cancellation. No outstanding
source correction is known from these checks; runtime effectiveness is pending.

### Remaining publish prerequisites and stopped state

1. Obtain explicit commit/publish authority; this dispatch did not grant it.
   Reconcile writers again, review this full inventory and arrange a clean,
   named approved revision under `brain/` and `tests/`. This working tree is
   deliberately dirty and cannot be used as a clean publish artifact.
2. Validate the final approved tree with the installed perception overlay and
   isolated runtime/temp state, accounting explicitly for test-runner thread
   limits. The full run plus targeted fixes above is the present evidence;
   do not call the historical failing full-run log an all-green run. Retain
   the live/slow/hardware exclusions until separately authorized.
3. Re-read all three gate clauses together immediately before an announced
   publish, recheck exact engine identity and writers, and name unit-install
   versus no-op. No brain/engine restart, deployment, daemon-reload, docker exec,
   or state-changing git was performed here. Respect separately staged parts
   and the approved publish order; do not silently publish this combined tree.
4. After authorized deployment, collect actual request-1 TTFT and reseal cache
   behavior, plus C's collision observations on ordinary turns. Those A/B/C
   production comparisons remain missing. A.3 is inconclusive and would need a
   separately bounded future opportunity, not an automatic retry loop.
5. D9/D10 remain unqualified locally; the running watchdog is still transient.
   Any incoming stopped-candidate/capture helper needs owner-local read-only
   qualification and separate start/stop authority. No such helper was changed
   or run in this dispatch. Part E remains separate work.

At 06:28:57Z, `final-review.json` confirmed the same engine container/image and
StartedAt with restart count0, and unchanged brain MainPID1383586/start
2026-09-21 18:50:51Z (worker1383591). The final gate remained open. HEAD is still
`262f777e9db781f45777285913bb8fd716fab1da`; only this task's writer lock was present.
All task test/bench services had finished. Brain/tests writers are settled.
Before final report, `du -sh` read 484M task-owned tmpfs test scratch, 258M
pre-existing `/tmp/claude-1000` (untouched), and 476K dated text evidence. Largest
individual evidence file was 113581 bytes, well under 5 MB. No bulk NVMe writes.


## Final integrated validation, 2026-09-22 06:40:47Z

Planning authorized one final integrated run after the fixture corrections,
using the diagnosed non-throttled configuration. **5830 passed, 13 deselected,
1 xfailed, 181 warnings in 222.94 s**. Exit0, service Result=success/inactive.
The earlier failed whole-tree logs remain evidence of diagnosis; this new run
supersedes them as final integrated validation. No source correction or inference
rerun was required. Existing timing thresholds were unchanged.

Raw log: `bench/57/gx10-1/inspection-20260922/whole-tree-integrated-final.txt`.
Exact generated service, including full ExecStart, environment and ceilings:
`bench/57/gx10-1/inspection-20260922/integrated-final-unit.txt`.
Service `hexapod-task57-integrated-final`, invocation
`da687bbcb3b441e0abc60684a9fbe864`, started 06:37:03Z, ended 06:40:47Z.
It ran in its own systemd user SERVICE cgroup with RuntimeMaxSec900,
MemoryMax4G, CPUQuota200%, `ulimit -f 9000`, and append-only stdout/stderr log.
Scheduled progress reads occurred during the run and completion was read promptly.

Exact pytest invocation inside that recorded service:

```python
import cv2, pytest, pathlib
cv2.setNumThreads(1)
print("OpenCV threads", cv2.getNumThreads(), flush=True)
p = (pathlib.Path("/sys/fs/cgroup") /
     pathlib.Path("/proc/self/cgroup").read_text().strip().split(":")[-1].lstrip("/") /
     "cpu.stat")
print(p.read_text(), flush=True)
code = pytest.main(["-m", "not live and not slow"])
print(p.read_text(), flush=True)
raise SystemExit(code)
```

Executed by `/home/ryan/.local/bin/uv run --offline --no-sync` with the exact
installed perception overlay: nvidia-nvimgcodec-cu13==0.9.0.20,
opencv-python-headless==5.0.0.93, tensorrt==11.3.0.99, cuda-python==13.4.1.
Environment: TMPDIR=/dev/shm/hexapod-task57-tests,
XDG_RUNTIME_DIR=/dev/shm/hexapod-task57-tests/runtime,
PYTHONDONTWRITEBYTECODE=1, OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1.
OpenCV reported one thread. Before and after `cpu.stat` reported zero throttled
periods and zero throttled microseconds. The 13 live/slow deselections and one
expected failure remain explicit; this is not a live/hardware validation claim.

This satisfies publish prerequisite 2 for the current settled source tree and
these explicit exclusions. Commit/publish authority, clean approved revision,
writer reconciliation, the immediate three-clause gate and post-publish runtime
measurements remain pending. A subsequent source change must be assessed for
appropriate revalidation. Brain/tests remain untouched since fixture correction.
The independent D9/D10 stopped-candidate diagnostics did not change this source
or start/stop the engine; their results are in the separate qualification report.

## Commit authorization and staged publication preparation

Ryan explicitly authorized ongoing commits and pushes to Hexapod; planning
relayed that this supersedes the earlier no-git constraint. Before committing,
verified settled source hashes and the retained candidate's check-stopped.
Fetched origin and inspected the only upstream change: 801987870bdb99d0418f93593c6b186deadbb2b4,
a direct child of the original base touching only two handoff lines. Authorized
fast-forward-only synchronization completed before creating local commits;
no reviewed dirty file was touched and no source retest was needed for that
handoff-only synchronization. No force/rebase/merge commit or branch creation.

`make test` consists of row-key lint followed by pytest. The final-tree lint
was run again: **20 registered files clean, two existing explicit ignores**
(`row-keys-final.txt`). Exact 13 excluded test IDs are in
`excluded-tests-verified.txt`, collected with the repository's importlib mode
and cache-provider disable preserved. An initial listing-only invocation cleared
all addopts to remove quiet formatting and produced collection errors; the
corrected listing restored importlib. This did not run tests or change source.

Exclusions inspected: one gateway completion smoke; five context checks (four
live tokenizer/alignment checks and one actual prelude-cache completion check);
five live enrolment model replays; two slow recorded perception sequences
(370/682 frames). The recordings exist locally, but those tests spawn a cold
perception model replay, so they are not lightweight offline checks to run
beside the serving engine. No extra inference/model loads were issued. These
explicit exclusions remain the qualification boundary, not hidden successes.

### Deliberate order adjustment and exact prospective operations

**Not executed.** The approved preparation stages the combined tested source
as **A+D, then C, then B**. D is passive identity/block/lock verification and
ships deliberately with A, rather than silently waiting behind C/B in the old
task ordering. Stage controls:

| Announced stage | BRAIN_PREFIX_WARM_MAX_PASSES | BRAIN_VOICE_ADMISSION |
| --- | ---: | ---: |
| A+D | 1 | 0 |
| C | 1 | 1 |
| B | 3 | 1 |

Each stage requires its own explicit publish dispatch, immediate quiet gate,
clean brain/tests, fixed reviewed revision and no active writer. Do not perform
all three restarts in a loop. No D9/D10 engine cutover is part of this plan.

Installed `/home/ryan/.config/systemd/user/brain.service` is byte-identical to
`deploy/brain.service`, no drop-ins, ExecStart=`/home/ryan/.local/bin/uv run brain`,
EnvironmentFile=`/home/ryan/.config/hexapod/brain.env`, TimeoutStopSec10,
KillMode=control-group, Restart=on-failure. **Unit installation: no-op.**
No daemon-reload is indicated. Current live process has neither stage knob,
so both must be explicitly written before the first restart: defaults would
otherwise enable C/B. The currently running old process is unchanged.

Prospective environment edit, only after the announced publish dispatch.
Arguments are max-passes and admission (first stage `1 0`, C `1 1`, B `3 1`):

```sh
python3 - 1 0 <<'PY'
import os, pathlib, re, sys, tempfile
path = pathlib.Path('/home/ryan/.config/hexapod/brain.env')
values = {'BRAIN_PREFIX_WARM_MAX_PASSES': sys.argv[1],
          'BRAIN_VOICE_ADMISSION': sys.argv[2]}
assert tuple(values.values()) in {('1', '0'), ('1', '1'), ('3', '1')}
assert path.is_file() and not path.is_symlink()
raw = path.read_bytes()
# Preserve one exact private pre-publication rollback copy, never in git.
backup = path.with_name('brain.env.before-task57')
if not backup.exists():
    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f: f.write(raw)
lines = raw.decode().splitlines()
lines = [line for line in lines if not any(
    re.match(r'^\s*' + re.escape(key) + r'\s*=', line) for key in values)]
updated = '\n'.join(lines + [key + '=' + value for key, value in values.items()]) + '\n'
fd, name = tempfile.mkstemp(prefix='.task57-', dir=path.parent)
try:
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(updated); f.flush(); os.fsync(f.fileno())
    os.replace(name, path)
finally:
    if os.path.exists(name): os.unlink(name)
PY
```

No env file is sourced or printed. Immediately before `systemctl --user restart
brain.service`, in the **same tool invocation**, require:
`git status --porcelain -- brain tests` empty; expected HEAD and writer ownership;
`a3_gate.check()['passed']` true (with current engine SERVE identity confirmed);
and the selected stage values read from the parsed env file. The gate helper
is read-only and does not run A.3. Restart command for each announced stage:

```sh
systemctl --user restart brain.service
systemctl --user show brain.service -p MainPID -p ActiveState -p Result \
  -p ActiveEnterTimestamp -p TimeoutStopUSec -p KillMode -p Restart
```

Read-only post-checks: `/health` on loopback, passive boot verification/block/lock
agreement, expected voice-admission enabled value, parsed child-process stage
knobs, warm pass_count/state/cached_tokens from normal startup, unchanged engine
identity and since-SERVE error/current-run gate. Wait for readiness with a fixed
ceiling and stop progression on failure; no synthetic robot-session turn or
inference benchmark. A+D must show admission off and single-pass warm behavior;
C enables admission while keeping single pass; B changes only the pass cap.
Before each subsequent stage, record the prior stage's observed result.

Rollback commands are also **prospective**. B -> C: write `1 1` using the same
env editor, then re-gate and announce/restart. C -> A+D: write `1 0`, then
re-gate and announce/restart. These knobs retain the A fix and D diagnostics.
A+D has no budget-field rollback switch: reverting the Task57 source commit
with `git revert --no-edit <Task57-source-commit>` produces a new reviewable
rollback commit without rewriting history. Restore the private pre-stage env
copy atomically, validate the rollback tree and resolve any dirty paths, then
re-gate and restart only under the explicit rollback dispatch. Do not use a
dirty source checkout/reset or assume restoring only the env undoes A+D.
Commit/push authorization alone does not authorize any of these restarts.

Planning's newly transferred task 59 brief makes the intervening engine step
explicit: A+D brain publish, then one separately announced D9/D10 outage, then
C and B brain stages. The stage knobs above are unchanged. The outage and its
three bounded text sanity requests remain pending root's announced dispatch;
preparing/committing the brief does not execute them.

Commit review: source/tests/deploy/docs passed staged whitespace checks. Raw
pytest failure transcripts contain pytest's trailing whitespace and are retained
byte-for-byte as evidence; whole-index whitespace warnings on those transcripts
are not hidden or repaired by rewriting historical measurements. The pre-existing
A-read3 script and private D9/D10 capture/receipts are not staged.


## A+D published, 2026-09-22 07:01Z

Reviewed source commit8df78fac and helper/brief commit33ad5b31 were pushed to
origin/main. After planning's explicit announced dispatch, A+D alone published
at **33ad5b3179ee2d0a83d85d97bbaa820542984f24**. Unit installation no-op; actual
installed unit matches repository. In the same service invocation immediately
before restart: source hashes matched the tested tree, brain/tests were clean,
only this writer lock existed, the three-clause gate passed, and selected env
values were set to maxpasses1/admission0. Original secret-bearing env was backed
up privately and edited without execution/printing; parsed before/after values
differ only in those two keys.

Own SERVICE `hexapod-task59-ad-publish`, invocation
`d8bb4b1560e54685a826bb23cf181d55`, RuntimeMaxSec150, MemoryMax256M, CPUQuota100%.
Actual brain start07:01:26Z, uv MainPID2750911, worker2750914; actual argv/unit
readbacks in `bench/59/gx10-1/ad-publication-20260922/process-readback.json`.
Health ready07:01:42Z, 18.146 seconds after dispatch. Engine boot verification
block1600/model/revision agree, warnings empty; voice admission false; startup
warm exactly one pass/single_pass. Prompt17453, cached12800, request-local
uncached4653, completion8; warm13.549s. Aggregate cache window was contaminated
(`uncached_clean=false`, reported window uncached22966), not a turn latency
measurement or a cache-regression conclusion. History max_blocks8 and all
model/context knobs retained. One open mic socket reconnected; bytes/frames0,
so audio continuity remains unmeasured, without injecting speech.

The older `brain_started` /v1/models probe still logs snapshot unknown and
agrees=False because that endpoint returns a repo without revision. The new
exact-boot verifier independently resolves the expected snapshot and agrees.
This legacy warning is disclosed; it is not silently treated as agreement or
used to override the boot evidence. Its tree_dirty=true includes deliberately
untracked private/evidence files; brain/tests were clean and tested.

Before/after/immediate gate and sanitized health are under the same bench59
record. Full health can contain history recap text, so original full-health
records were moved to the private backup directory; only counter-only derivatives
are published. Private env/raw-health directory:
`/home/ryan/.local/state/hexapod/task59/20260922-ad/` (not committed).
Post-restart gate passed and engine ID/StartedAt/restart0 stayed unchanged.
No C/B enable or engine operation occurred in this publication. Planning's later
3a9ad747 documentation/evidence-only update was fast-forwarded after readiness;
it does not change the actual deployed revision above.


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


## B enabled and rollout complete, 2026-09-22 07:25Z

After its separate announcement, **B only** published at
`ae48fbde625dbc36661b831ec8f98e5b4c2e3a11`, already pushed. Unit-install no-op.
Own SERVICE `hexapod-task59-b-publish`, invocation
`6b4b513ebd8349b79a283f279ab4832a`, RuntimeMaxSec150/MemoryMax256M/CPUQuota100%.
The same-invocation gate/source/writer/status checks passed using the new
SERVE2026-09-22T07:16:06.320104865Z. Only parsed env key
`BRAIN_PREFIX_WARM_MAX_PASSES` changed1->3; voice admission stayed1. Private
rollback copy under `/home/ryan/.local/state/hexapod/task59/20260922-b/`.
Brain start07:23:10Z/MainPID2781184/worker2781187, ready07:23:16Z, mic socket1.
The first ready health reading displayed a concurrent ordinary single-pass
warm, so that reading alone was **not** accepted as repeated-warm verification.
Follow-up ledger and final health verified the completed reseal repeat:

| Pass | Prompt | Cached | Request-local uncached | State |
| --- | ---: | ---: | ---: | --- |
| 1 | 16017 | 14400 | 1617 | growing |
| 2 | 17453 | 16000 | 1453 | growing |
| 3 | 17453 | 16000 | 1453 | stable |

Pass1 system fingerprint differed from passes2/3; it is not their convergence
partner. Passes2/3 have the same system fingerprint and matching prompt/cache
counts; the implementation also checks its full prompt/tool/thinking fingerprint.
Final health pass_count3/pass_statestable, repeat wall7.856s. The stable cached
count leaves1453 tokens uncached: stability does **not** mean the full prompt
is cached. This run was not cache regression, missing-usage or incomplete-at-cap.
The concurrent ordinary warm has pass_limit2/single_pass and must not be merged
into the capped repeat. Aggregate metrics on final health were contaminated
(uncached_cleanfalse, window uncached3749); use terminal request usage above,
not that window, and infer no latency gain from these startup observations.

Exact metadata-only ledger query/rows: `warm-ledger-final.json`; final health and
process/env/unit/engine/gate readbacks: `final-health.json`, `final-state.json`,
under `bench/59/gx10-1/b-publication-20260922/`. C remains enabled; all hold/abort/
appraiser/read-error counters0 at this read. Model/revision/block verification
agrees. History max_blocks8,17 entries,dropped0, context262144, block1600 and
thinkingoff remain. Perception remained active throughout C/B restarts.

### Natural traffic and remaining measurement limits

A read-only post-SERVE query found two runs at07:17:21Z and07:17:38Z, **before
C/B publication**. One user row has source=voice; the other's source is NULL and
is left unclassified rather than presumed voice. Both assistant rows record
speech_outcome=spoken (6840/9200ms). No text/audio was inspected or injected.
Their first-request TTFTs were3325.426/2075.055ms, prompt18052/19527, cachedNULL;
GeneratorExit was the intentional first-clause stream close. Their second
requests were1463.609/439.245ms, prompt18078/19560, cached16000/19200. Request
positions are assigned by earliest ledger id within (session,run), not mixed
between the first TTFT and later usage. Queries, cutoff, IDs, source/outcome and
usage metadata are in `natural-traffic.json`.

This tiny unmatched population does not establish a speedup/regression or
conversation quality. Spoken outcome is delivery evidence, not an independent
acoustic/end-to-end continuity test. No natural turn/onset has yet exercised
the final C/B configuration; matched ordinary-turn latency, quality, warm/turn
or appraiser/turn collision reduction, first-turn-after-reseal benefit and the
next-hour observation remain unmeasured follow-ups. A.3 remains inconclusive.
No broad benchmark, forced collision or user-session probe was performed, and
service restoration was never held waiting for user speech.

### Final serving state

At07:25:39Z, brain/perception/watchdog active, health ready; engine
7908ecbe... canonical/running/unless-stopped/restarts0, StartedAt07:05:41Z;
old654c40bd... retained stopped as rollback. Gate open: current nonterminal0,
engine errors since new SERVE0,/v1/models200. MemAvailable14,381,080KiB
(~13.7GiB), memory PSI avg10/avg60=0 and avg300=.14%. Tested source hashes still
match, brain/tests clean; no implementation changes after final5830-pass suite.
The known legacy /models snapshot-unknown startup warning remains separate
from authoritative boot agreement. Transient memwatch is active; reboot
persistence remains a documented separate follow-up, not claimed implemented.

Full raw env/private live plan/receipts remain local. Committed evidence contains
only nonsecret identities, counters and the three synthetic sanity responses.
All individual evidence files remain below5MB. Scratch read: task-owned tmpfs
tests485M, pre-existing `/tmp/claude-1000`258M untouched; task57 evidence600K,
task59 evidence228K before final record, engine policy/watchdog window56K.
The original benchmark script remains untouched/untracked. No rollback was
needed; retained baseline and the reviewed separate rollback SERVICE route are
available. This completes the announced deployment stages; measurements above
state their limits rather than treating those follow-ups as completed tests.

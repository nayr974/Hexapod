# Task 64: autonomous performance benchmark package

## Status

**READY_ADMISSION_CONTINUATION_DEFERRED.** The deterministic admission-v2
package completed its full offline preparation-to-report path on gx10-2. No
live request, tokenizer request, engine/service action, Pi/audio interaction,
dependency change or production-source edit occurred. Continuation is deferred
at the exact missing private-lifecycle seam described below; admission remains
ready as a self-contained handoff.

Final offline preparation ran under `ulimit -v 524288` with BLAS thread pools
fixed at one. The exact three-second onset path was exercised. A second
complete live-entry qualification used only mock HTTP/metrics and took all 12
predeclared arms through the real Task61 runner path.

## Admission v2

Saved Task61 C evidence explains the failure without reinterpretation. The
foreground returned:

```text
I will use the most recent explicit correction for Cedar's locker.

{"locker": 23}
```

The answer contains the right fact but is not one JSON document, so the strict
Task60 oracle correctly recorded `quality mismatch`. The failed row remains in
the package with `retry_authorized=false`.

Task61 C used the production turn request's default `temperature=None`; Task61
B explicitly used zero. Admission v2 pins `TurnRequest.temperature=0.0` through
the existing supported request field using benchmark-only wrappers around
`RunEngine._request_for` and `_burst_request`. Production files and prompt text
are unchanged. The complete offline path verified `temperature: 0.0` in every
foreground body and retained the strict whole-output oracle.

The frozen live schedule remains six balanced pairs, fixed 3.0-second onset
lead, 73 worst-case generation POSTs, 20 tokenizer POSTs and 10 measured
minutes. It fits the Task64 review ceiling of 120/32/15. Every possible warm
pass is included. A failed quality arm is retained, its pair excluded without
retry, and later predeclared pairs proceed only through Task61's existing
terminal/cleanup guards. Fewer than four eligible pairs is reported as
`ADMISSION_INSUFFICIENT_ELIGIBLE_PAIRS`.

## Passive prefix audit

The package generated and retained the exact production-shaped request bodies
for all 12 arms. Every warm and foreground body contained all 168 public
history rows. Arm IDs are predeclared and equal length. Within each pair:

- serialized prompt character lengths are identical (`81,315` each);
- the first text difference is character 70, inside the intended arm nonce;
- replacing the two nonces makes the prompts byte-identical;
- each arm records its nonce-prefixed stable-prefix SHA-256;
- warm-to-foreground first-difference positions are recorded separately.

Token positions are deliberately null because Task64 made no tokenizer call.
The eventual GX1 preparation retains Task61's real tokenizer equality gate
before generation.

The corrected live transport writes each complete public request body to a
durable per-arm JSONL replay **before** forwarding it, including failed calls.
The mock live-entry qualification retained those files under
`evidence/live-body-replay/`; all 12 arms have five replay rows and the expiry
case has one. The earlier `bodies.json` is a prompt-audit artifact containing
system strings and hashes, not the full replay.

## Controls

The reused complete-path controls passed: exact metrics parsing and negative
half-series rejection; HTTP 200 plus idle-to-running acceptance; rejection of
acceptance after meaningful content; fragmented CRLF SSE; role-only chunks not
counted as content; true pending-read cancellation distinct from closure;
normal terminal handling; full adapter arm and expiry; production URL/model and
body-hash equivalence; durable pre-send POST cap; explicit request-deadline
exhaustion; and Task61's independent `ExecStopPost` restoration evidence.

No production units were touched during this offline package. The live command
still requires a fresh original-units capture and the reviewed Task61 window
actor/restoration path.

The full mock live-entry run injected one strict quality failure in pair 1.
That arm remained `quality mismatch`, no retry was issued, pair 1 was excluded,
and all remaining predeclared arms completed. The final summary recorded five
eligible pairs, 61 generation dispatches, 12 mock tokenizer dispatches, and
`ADMISSION_COMPLETE`. No failed case was converted to a pass.

## Continuation blocker

The production path is identified:

- `brain/turn/pacing.py`: `cut_at_first_clause` and `SpeechProgress`;
- `RunEngine._stream_first_clause_hold`: first request and abort;
- `RunEngine._await_first_clause_hold`: playback hold/release;
- `RunEngine._burst_request`: `continue_final_message=True` continuation;
- `RunEngine._finalize` and `SpeechProgress.note_head_end`: terminal delivery.

Task63's lifecycle constructs a continuous `RunEngine` and manually brackets a
`MindLoop` hold. It has no injection seam for `PacingConfig`, a private
`SpeechProgressRegistry`, speaker flush/playback, or mocked tool execution.
Adding short-answer, multi-clause playback, and tool-boundary/cancellation arms
would therefore require a separate lifecycle harness, outside Task64's single
bounded implementation pass. The optional live continuation block is frozen at
zero reserved calls and must be reported skipped.

## Commands and artifacts

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
ulimit -v 524288
timeout 600 .venv/bin/python bench/64/gx10-2/package.py offline \
  --out /dev/shm/task64-final2-1790078663

.venv/bin/python bench/64/gx10-2/package.py dry-run
```

The eventual, separately authorized GX1 `systemd-run` argv is frozen in
`bench/64/gx10-2/manifest.json` and
`evidence/supervisor-dry-run.json`. It addresses
`/home/ryan/Repos/Hexapod`, runs `window_task64.py` over the reviewed Task61
supervisor, verifies expected HEAD plus package/dependency hashes, and installs
an independent `ExecStopPost` restoration invocation. Its measurement ceiling
is 600 seconds inside an 840-second unit ceiling, with `TimeoutStopSec=240`;
requests remain bounded to 60
seconds and package `live` retains its 900-second outer backstop. The compact operator result is
`bench/64/gx10-2/evidence/offline-report.json`; `bodies.json` is the public
prompt-audit artifact and `live-body-replay/` contains every full replay body.

Pinned SHA-256 values:

- package: `616c139f5f74354b78c60bb99125127effd1ab762865b796e2d0da077df34bf3`
- GX1 live entry: `ac2a6919048c92d6d9bfa02bcc195feaa8b575997b0ca57f1fbf4faee1dd6e63`
- GX1 supervisor shim: `03a20fc9f02b72239ab4d64f4b8e984187faf80e728af9a8439f2538437efcbd`
- Task63 adapter: `041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc`
- Task61 C runner: `b3d7f9c67b79fd64812dc804c87fac84154079f75ccdaf98718a51bbdd0f8622`
- Task61 C controls: `1d2054527cc056954834cc8892a77e957474c54b9d37905808bd756994def025`
- Task60 fixture: `079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb`

Mocks support no speed or live-quality claim.

## GX1 execution

The initial announced preflight at 16:29:46Z was
`BLOCKED_ENGINE_DOWN`: container `7908ecbe…43762` had stopped cleanly at
15:23:36Z, `/v1/models` refused the connection and the unchanged memory watch
was inactive. Zero requests were sent and `bench/64/gx10-1/blocked.json`
preserves that decision. A later explicit authorization allowed one unchanged
recovery, superseding only the no-boot restriction.

The recovery used the previously qualified `boot_actor.py` unchanged (SHA-256
`8ea67705…44a`), frozen plan digest `217bdb41…b5e`, candidate receipt for the
same container, and watchdog script SHA-256 `7c090fbc…fde7`. It ran once as
`hexapod-d9d10-policy.service`, invocation
`2523a8dac8754c5dbc54ea1f10a55af6`, with `MemoryMax=256M`,
`RuntimeMaxSec=1500s`, `TimeoutStopSec=300s`, `KillMode=control-group` and an
independent producer-restoring `ExecStopPost`. It retained the exact image,
model revision, precision, mounts, context limits, 8-sequence/8,192-batched
schedule and watchdog thresholds. No recovery retry or configuration change
occurred.

The boot started at 16:58:47Z and reached SERVE at 17:07:32Z. Readback showed
block size 1,600, 13.67 GiB KV cache, 1,063,728 KV tokens and 4.06x maximum
concurrency. Restart policy returned to `unless-stopped`; brain, perception
and the watchdog were active. After their warm-up, engine running/waiting was
0/0, available memory was 15.47 GiB and current PSI was 0.02.

The live admission-v2 window then ran once from exact source
`6a7d187f16dcb120fb679ffd4237de0b159e1b9b` and live-entry SHA-256
`ac2a6919…6e63`. It started at 17:09:11Z as
`hexapod-task61-c.service`, invocation
`43dffc763fc54967860dd9ad27c81ea9`, using the inherited reviewed Task 61
supervisor with `MemoryMax=768M`, `RuntimeMaxSec=840s`,
`TimeoutStopSec=240s`, `KillMode=control-group`, a 600-second measurement
ceiling and independent restoration. `TASK64_OFFLINE_LIVE` was absent.

All six counterbalanced pairs were eligible. Every foreground returned exactly
`{"locker": 23}`, every terminal state was `FINAL`, every warm/foreground
body retained all 168 public-history rows, every pair matched at 19,084
tokens, and no pair was retried or excluded. The run used exactly 61 generation
POSTs and 12 tokenizer POSTs in 168.835 seconds. Those are line counts from
the fsynced dispatch ledgers, and remain below the 90/20 live caps.

Enabled minus disabled foreground TTFT by pair was
`[37, -17, -18, -19, -8, 11]` ms: median **-12.5 ms**, mean **-2.3 ms**.
Total-time differences were `[45, -12, -16, -19, -8, 10]` ms: median
**-10 ms**, mean **0 ms**. At this sample size admission timing is a practical
null result. It does establish the lifecycle behavior: enabled cancellation
followed onset by median 20.678 ms (range 11.510–45.690 ms), while disabled
arms preserved the warm until foreground admission and then cancelled it.
The expiry preflight, replacement warms and deferred appraiser also completed.

At 17:12:05Z the final gate had zero active/error production runs and HTTP
200 model health. Both producers restored, watchdog active, engine identity
and boot unchanged, restart count zero, running/waiting 0/0, 15,016,088 KiB
available and current PSI zero. The same watchdog has nevertheless stopped
this engine twice after multi-hour host-memory growth. Short supervised
windows with the existing memory abort remain bounded; unattended or extended
benchmarking on this boot is unsafe without continued watchdog coverage.

The corrected shim still pins SHA-256
`03a20fc9f02b72239ab4d64f4b8e984187faf80e728af9a8439f2538437efcbd`.
Recovery logs, full public body replays, request ledgers, per-arm receipts,
memory trace, summary and restoration evidence are under
`bench/64/gx10-1/live/`; private SQLite stores are omitted.

## Correction, 2026-09-26: the committed memory trace is a truncated snapshot

The closing paragraph lists a "memory trace" under `bench/64/gx10-1/live/`. That
file, `live/recovery/memwatch.log`, is **189 lines ending 2026-09-22 17:14:31**,
and it is a **byte-exact prefix** of a 2,209-line record of the *same run* that
continues to **20:05:19**. Same first stamp, 16:58:47, so it is not a different
boot: 189 seconds were kept of a watchdog run that went on for nearly three hours.
The full record is now committed beside it as
`live/recovery/memwatch-full-to-2005Z.log`, and the check is

    head -c $(wc -c < memwatch.log) memwatch-full-to-2005Z.log | cmp - memwatch.log

which is silent.

**So every memory figure in this file that was read from the trace is bounded by
17:14:31**, and anything the run recorded after that time was not available to be
read. The truncated file is deliberately kept rather than replaced, because it is
what these results were read from, and removing it would hide the discrepancy this
correction records.

This is the same fault as task 58's staged access log — "a log staged mid-write is
a record of the instant it was staged wearing the authority of a run" — where the
committed log showed 19 file GETs against 50. Here the quantity is an engine
load's memory record. The rule earned a second instance four days later, in a
different file, on a different box's task, which is the argument for its being a
rule.

Recovered from `/dev/shm/task64-recovery-20260922T1632Z/` while sweeping that
tmpfs; the sweep kept the directory because its newest mtime (20:05:19) was later
than the last commit touching `bench/64/` (17:16:05), which is exactly what that
clause is for.

**The container log from the same window is NOT committed and NOT in the archive.**
**IT WAS DELETED UNREAD ON 2026-09-26 AT 14:49Z, BY ACCIDENT, AND IT IS NOT
RECOVERABLE.** It had been at
`/dev/shm/task64-recovery-20260922T1632Z/archive/qwen38-flash-20260922T200517-container.log`
(699 KB, 3,000 lines), unread and held for Ryan, because an engine's container log
can carry request text; a move to `~/bench-archive/64/` was attempted the same day
and **denied by this session's own PII guard**.

It was destroyed by the same tmpfs sweep described in the correction to results
61, by the same mechanism: the sweep keeps a directory whose newest mtime is later
than the last commit touching its `bench/NN/`, and commit `63941f6b` at
2026-09-26T12:53:00Z — which committed the full memwatch record named above out of
that very directory — moved `bench/64/`'s last commit forward past the
directory's 2026-09-22 contents. The clause that had kept this directory twice
was invalidated by the act of rescuing the file beside it.

The outcome is the one that had been recommended to Ryan, but it was his decision
and it was taken by accident. **A hold belongs on an explicit list checked
independently of a sweep's criterion, never on a timestamp the sweeper's own
commits move.**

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

**BLOCKED_ENGINE_DOWN.** At the announced GX1 preflight on 2026-09-22 at
16:29:46Z, the existing `qwen38-flash` container was stopped and
`GET /v1/models` refused the connection. Container
`7908ecbe…43762` had stopped cleanly at 15:23:36Z with exit code zero,
restart count zero and restart policy `unless-stopped`; its unchanged memory
watch was inactive. Brain and perception remained active. Host memory had
117,929,628 KiB available and zero current PSI, so the finding is specifically
an absent serving process rather than a current low-memory gate.

The frozen rule forbids an engine boot or recovery for this window. The
supervisor was therefore never started, producers were not held, and Task 64
sent zero tokenizer and zero generation POSTs. No admission pair, expiry row,
quality result or latency estimate exists on GX1.

Before recording the block, the launch shim was corrected to place the reused
Task 61 supervisor directory on `sys.path`, fail closed if
`TASK64_OFFLINE_LIVE` is present, and include `TimeoutStopSec=240` in the
frozen systemd arguments. A no-`--execute` invocation resolved the reused
imports, printed the expected bounded plan and created no window directory.
Both the process environment and user-manager environment lacked
`TASK64_OFFLINE_LIVE`. The corrected shim SHA-256 is
`03a20fc9f02b72239ab4d64f4b8e984187faf80e728af9a8439f2538437efcbd`.
The compact blocked receipt is `bench/64/gx10-1/blocked.json`.

# Task 63: private admission benchmark adapter

## Result

**Qualified offline for GX1 review and later real-engine injection. No live
engine evidence was collected.** The adapter uses the real `Brain`,
`ModelGateway`, `RunEngine`, `VoiceAdmission`, `MindLoop`, `Store`,
`HistorySource`, `ContextAssembler`, and `OnsetWriter` lifecycle. It never
starts `Brain`'s lifespan. The only transport used in this author run was a
controlled `httpx.AsyncBaseTransport`; its `simulated_acceptance` stamp is
explicitly not an accepted-prefill or engine witness.

The frozen Task 60 fixture is verified against its embedded SHA-256 before
use. Its transcript is written as 168 individual production-shaped `turns`
rows in a private tmpfs store and read back through the real `HistorySource`.
For both arms, the adapter inspected the actual first outbound HTTP body and
found all 168 expected row texts, the exact frozen bootstrap, and the key
correction/document facts. Missing history rows: **0** in both arms. This is
the acceptance check that prevents a row-count-only fixture from passing
while the request silently clips or omits history.

## Lifecycle evidence

Author run: `2026-09-22T10:29:20Z`, Python 3.12.14, Linux aarch64, 3.706 s.
The shell fixed OpenBLAS, OMP, MKL, and NumExpr to one thread and applied
`ulimit -v 524288` before Python started.

| arm | configured lead | onset → submit | submit → dispatch | cancellation after onset | terminal | output | POSTs |
|---|---:|---:|---:|---:|---|---|---:|
| VoiceAdmission enabled | 0.1 s | 101.672 ms | 3.216 ms | 47.722 ms | FINAL | `{"locker":23}` | 5 |
| VoiceAdmission disabled | 0.1 s | 100.707 ms | 3.276 ms | 102.310 ms | FINAL | `{"locker":23}` | 5 |
| 3-second timing control, enabled | 3.0 s | 3,002.588 ms | 3.227 ms | 48.731 ms | FINAL | `{"locker":23}` | 5 |

The enabled arm cancelled the accepted mock warm before foreground
submission. The disabled arm left it running through the fixed 100 ms delay;
the unchanged `RunEngine.submit` `abort_ambient` path then cancelled it after
submission began and before the foreground POST. Both cancellation witnesses
are `CancelledError` observations inside the response byte stream, separately
stamped from stream closure.

The prospective live protocol uses the separately qualified **3.0-second**
lead. The checker compares onset to `RunEngine.submit` against the configured
lead with bounded jitter and records submit-to-HTTP-dispatch independently.
This gives onset cancellation time to separate from a cold 8,192-token prefill
chunk. The offline 3-second control used the identical lifecycle and checker
and made no network call.

The foreground used Task 60's frozen correction prompt and Task 60's strict
JSON objective oracle, avoiding a phrase-exact natural-language check. The
real run terminal row was `FINAL` in each arm. Tools were absent, so the
private lifecycle could not perform external actions.

The real `MindLoop.hold(True/False)` callback seam was exercised around the
blocked foreground first delta in both arms. This is the one fixture-only
voice deviation: there is no Pi/audio lifecycle offline, so the adapter calls
the same callbacks that the voice gateway calls at spoken-output start/end.
`tick_appraise()` returned `skipped=held` during that interval, then the actual
due appraisal completed after release; `counters.appraised == 1` in each arm.

The enabled arm recorded the obsolete deferred warm as dropped, and both arms
completed a replacement post-turn warm. A separate onset-without-foreground
case deferred the original warm, advanced past the real onset ceiling, resumed
exactly one request, completed it, and left no pending warm. That expiry
request also contained all 168 frozen history rows.

## Controls and failure evidence

Five deliberately corrupted rows entered the same `check_arm` function as the
successful arms. It rejected:

- simulated acceptance moved before send completion;
- a foreground `ERROR` terminal;
- the obsolete locker in otherwise valid JSON;
- a missing resumed appraisal/deferred-work counter;
- onset moved before the intended acceptance boundary.

The transport records dispatch before every attempted POST, including calls
that are cancelled. `partial.json` is rewritten at acceptance, onset,
foreground submission, held appraisal, and terminal completion while the
private store is still open. Cleanup cancels and joins the warm task and Brain
warm helpers, closes `RunEngine` and `ModelGateway`, closes the store, restores
the prior global onset writer, and restores both modified environment
variables. The top-level failure receipt remains the final fallback.

## GX1 seam and bounded schedule

`one_arm` accepts an injected transport, acceptance waiter, base URL, served
model, wall clock, monotonic clock, request/acceptance/foreground timeouts,
real-mode flag, acceptance-event name, and a benchmark-only context prefix.
The author run qualified equal-length arm-unique prefixes before the complete
frozen bootstrap; every background, foreground, and replacement-warm body in
an arm carried the same prefix, bootstrap, and complete history. This is the
fixture deviation that gives every real arm a fresh cache namespace without
mutating an HTTP body after assembly. A GX1 wrapper must preserve the
transport contract: forward request bodies unchanged; count at dispatch;
provide distinct send, headers, acceptance, first-content, cancellation, and
closure witnesses; and retain partial evidence when terminal usage is absent.
For real execution, the acceptance waiter must require HTTP 200 plus an
otherwise-idle running-counter transition and record whether first content had
already arrived. The offline `simulated_acceptance` event cannot satisfy that
requirement.

The dry run alternates order across six balanced pairs. The observed offline
path used five POSTs per arm: initial background, foreground, two stable
replacement-warm passes, and appraiser. The conservative real bound must use
the configured three-pass maximum for `repeat=True`, so it is six per arm:
initial background, foreground, up to three replacement-warm passes, and
appraiser. With one expiry preflight that is **73 generation POSTs**, **20
tokenizer POSTs**, at most two concurrent requests, and **10 measured
minutes**.

Therefore the original 60-generation-POST C subcap does **not** accommodate
the required lifecycle and the adapter reports that before handoff. A
prospective C allocation of 90 does: Task 61 B spent 31, so `31 + 73 = 104`
remains within the unchanged global ceiling of 200. No useful warm pass was
removed to manufacture a fit.

The three-pass figure is read from production `Config`, not duplicated in the
schedule. At foreground terminal the enabled arm read `deferred=1, dropped=1,
resumed=0, pending=[]`; the disabled arm read all zero with `pending=[]`. The
shared checker requires `resumed=0` and an empty pending list, proving that the
foreground dropped the obsolete warm before release. Therefore no automatic
resumed-warm dispatch is missing from the 73-POST bound.

## Author commands

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
ulimit -v 524288
timeout 30 .venv/bin/python bench/63/gx10-2/adapter.py \
  --out /dev/shm/task63-reviewed5-1790072956

ulimit -v 524288
.venv/bin/python bench/63/gx10-2/adapter.py \
  --out /dev/shm/unused-task63 --dry-run
```

Evidence:

- `bench/63/gx10-2/evidence/offline-receipt.json`
- `bench/63/gx10-2/evidence/dry-run.json`
- `bench/63/gx10-2/evidence/dry-run.txt`
- `bench/63/gx10-2/evidence/source-sha256.txt`

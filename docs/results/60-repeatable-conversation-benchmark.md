# Task 60: repeatable conversation benchmark — GX1

In progress, 2026-09-22. No engine A/B result yet. Frozen inputs and reusable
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

## Pending controlled window

`window.py --window /dev/shm/hexapod-task60/window1` produces the tested dry-run
manifest. It preserves engine state, requires tracked clean revision, stopped
test writer, installed-unit byte equality/no-op and effective readback, then
reads all three gate clauses immediately before stopping exact brain/perception
units. Both originally active units restore via finally and independent
ExecStopPost. Real component integration is refused unless both producers are
inactive and boot identity/onset remain unchanged. Planning announcement is
required before `--execute`. Whole-tree offline tests passed: 5830 passed, 13 live/slow deselected, 1 expected failure, 181 warnings, 218.33s. Row-key lint passed. Exact log and receipt are committed. The child uses the existing venv interpreter directly; failure/timeout is terminated and reaped before restoration. Fault controls prove restoration attempts both units even when the first fails.

No baseline container operation has happened in Task60. The retained baseline
and current candidate remain unchanged. The later swap/restore protocol must
be separately tested and announced before that comparison is run.

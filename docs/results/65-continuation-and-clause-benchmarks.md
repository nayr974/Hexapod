# Task 65: continuation and clause benchmark package

## Planning review, 2026-09-22 16:51Z

**OFFLINE_PREPARATION_COMPLETE; NOT_APPROVED_FOR_LIVE.** The author record below
describes mock qualification, not a live-ready package. Focused review of
`56b7eb34` found these remaining blockers:

- `window_task65.py` loads the Task61 supervisor without adding its directory
  to `sys.path`, repeating the Task64 `window_ab` import fault.
- `schedule()` marks the first arm `fail_quality` in both modes, and `run()`
  requires that arm to fail even in live mode, where no failure is injected.
  A correct real answer would therefore abort the comparison.
- `one_arm()` closes RunEngine on the success path only. Its `finally` closes
  the gateway and registry but does not close the engine after exceptions.
- The transport counts POSTs after execution but does not enforce the declared
  aggregate dispatch cap before forwarding. Cache preparation/equality is also
  absent, so paired timing would not yet isolate continuation overhead.
- The implemented quality check matches fact substrings/counts and terminal
  state; it does not establish all claimed instruction/coherence checks. Live
  request-local first-content, usage/cache and discarded-output evidence also
  needs verification before a speed comparison can be accepted.

No additional test or production action was taken in this review. Preserve the
offline evidence; correct and qualify the live path before execution. Task64's
separately recorded engine-down condition prevents live work in any event.
Monitoring is paused rather than repeatedly waking on these unchanged blockers.

Status: **READY_FOR_PUBLISH** for package review. No GX1 request was made and
no production file, unit, service, engine, dependency, robot, Pi, STT or TTS
was touched. GX1 reported its engine already stopped at `2026-09-22T15:23:36Z`;
that blocks later live comparisons but does not invalidate this offline
qualification.

The package uses the actual production `RunEngine`, `PacingConfig`,
`SpeechProgress`, `SpeechProgressRegistry`, `ModelGateway`, and `ClauseCutter`.
The private simulated speaker registers the production flush and head-end
callbacks, credits emitted/spoken text through `SpeechProgress`, and marks the
first simulated audio frame. Playback is explicitly simulated: these results
cannot establish acoustic quality or first-heard latency.

## Frozen comparison

Six balanced pairs contain twelve predeclared arms. Pairs 1-3 use a short
one-sentence recall profile; pairs 4-6 use a two-clause profile. Each pair has
one continuous arm and one production `first_clause_hold` arm in alternating
order. Both preserve the same full 168-row public history, model, temperature
0, tools setting, 96-token useful reply budget, and simulated playback policy.

The exact live entry was exercised against mock HTTP/SSE. All twelve arms ran;
the intentional quality failure in pair 1 remained `quality mismatch`, was not
retried, and excluded that pair. The other eleven arms passed fixed fact,
instruction, nonduplication, coherence, and terminal-state checks. Five pairs
remain eligible. Fifteen generation bodies were durably written and fsynced
before forwarding. Every body contains the complete public history and
temperature 0. Tokenizer calls were zero; token-difference positions are
therefore `null`, never estimated from characters.

Short hold replies ended in request 1 without a hold or continuation. Each
successful multi-clause hold arm aborted request 1 at the production clause
boundary, released on the simulated first-audio event, and made exactly one
continuation. The retained output contained the two facts once and reached one
FINAL terminal. The mock timing values are scheduling evidence only and make
no performance claim.

Three additional private controls aborted the actual engine during request 1,
during the hold, and during the continuation. Each closed its active stream
and produced exactly one ABORTED terminal. Six existing focused controls also
passed, covering stream abort, short request-1 completion, clause abort,
event-driven release, a mocked tool boundary with no second hold, and terminal
delivery of a reply shorter than the cutter floor.

## Clause replay and prefix audit

The replay compares the current zero-character baseline with one prospectively
fixed 2.0-second candidate. The candidate resolves through production
`PacingConfig.first_clause_min_chars` to 37 spoken characters and uses the real
cutter. It retained the punctuation, decimal, tool-preamble and short-reply
cases without broken phrases. The short reply correctly had no mid-stream
release and remains available to the end-of-stream flush. The candidate avoids
the baseline's early `Dr.` cut by releasing the complete 71-character sample.
No production threshold is selected or changed.

The prefix audit operates on the exact saved JSON request bodies by arm and
request. It records first differing character positions and stable-prefix
SHA-256 values. Intended differences are the arm/profile tail on request 1 and
the assistant continuation on request 2. Token positions remain unavailable
until GX1 calls the real tokenizer. Reordering is not proposed from mock data.

## Bounds and handoff

The schedule has 12 arms and at most 18 generation POSTs: six continuous
requests plus up to twelve requests for six hold arms. It has no warm or
tokenizer POST in this private lifecycle comparison. This is below the frozen
ceilings of 120 generation POSTs, 32 tokenizer POSTs, 15 measured minutes and
60 seconds per request. The GX1 supervisor allows 900 seconds of measurement
inside a 960-second systemd unit, uses a 768 MiB memory cap, verifies exact
HEAD and source hashes, and has independent `ExecStopPost` restoration.

The offline qualification ran on Python 3.12.14 under `ulimit -v 524288` with
BLAS thread pools fixed at one. The complete command is recorded in
`bench/65/gx10-2/evidence/offline-report.json`. Focused production controls:

```text
.venv/bin/pytest -q \
  tests/rules/test_decode_pacing.py::test_abort_mid_burst_ends_the_run_once \
  tests/rules/test_decode_pacing.py::test_a_reply_shorter_than_a_clause_ends_normally \
  tests/rules/test_decode_pacing.py::test_request_one_ends_at_the_first_clause_and_the_engine_is_aborted \
  tests/rules/test_decode_pacing.py::test_the_event_release_submits_the_continuation_on_the_audio_mark \
  tests/rules/test_tool_loop.py::test_a_tool_call_in_the_hold_mode_continuation_resumes_with_no_new_hold \
  tests/rules/test_clause_emit_reason.py::test_end_of_stream_still_speaks_a_reply_shorter_than_the_floor
```

The assembled supervisor argv is in `bench/65/gx10-2/manifest.json` and
`bench/65/gx10-2/evidence/supervisor-dry-run.json`. It targets
`/home/ryan/Repos/Hexapod` and leaves the final published HEAD as an explicit
operator substitution.

Pinned SHA-256 values:

- package: `f2026b508336f07a47876df4ab9a9477c55f2d75be8e332d0ea0b0c14fdfafc4`
- cancellation controls: `778b0fe075f76477ae0c29e137143ab414dd1de893c9dc762133209530250bc4`
- GX1 live entry: `a649de2ff04d532ad416639900a9357559beac2a862b60d8555f2c712c4a11d7`
- GX1 supervisor shim: `3f8fe377dcb0c80825e78dc81e653537824e9be5ea23ec53556b0056ceb736c8`
- Task63 adapter: `041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc`
- production pacing: `a8160a5911fd86105f3058701498979e3aa33049b0f9f7dc4e91abcb0aa08f86`
- production engine: `2413c254e06547b71b8cd98b8e1f6a68b36ef4b10cd2d6d6e72ab60a7447e700`
- production cutter: `73950dd64818de6ae9675df175a0c3a8872aeef388275390cd9914ffeb03e43d`
- Task60 fixture: `079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb`

Raw mock outputs, full pre-forward bodies, controls, cutter replay and prefix
audit are retained under `bench/65/gx10-2/evidence/`. Real model quality,
prefill cost, discarded generation, continuation latency, gap behavior and
acoustic/prosody quality remain for a separately authorized GX1 window after
the engine is available.

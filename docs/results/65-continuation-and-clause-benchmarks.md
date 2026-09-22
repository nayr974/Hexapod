# Task 65: continuation and clause benchmark package

## Final GX1 continuation result, 2026-09-22 19:09Z

**READY_FOR_PUBLISH.** The final supervised window ran published commit
`86511e48e4b3774b6c5703e59a7a2655750f8719`, runner SHA-256
`5d5299c7913983c457f8bb2ea9fd0e0550816b16a6c9637c9f0d4c96da567c7f`,
under invocation `018dd07bb33c4fbebac9e0a1653fb0fb`. All six pairs were
eligible, with no exclusions. The schedule used 21 generation POSTs, zero
tokenizer POSTs and no retries within the window. Every arm ended in one
FINAL terminal and recalled current locker `23` and owner `Mira` exactly once.

All three short-profile hold arms completed in one request, as expected for a
short answer. All three multi-profile hold arms aborted request 1 at a clause
boundary and made exactly one continuation. The elapsed time from sending
that continuation to its first delta was 901, 977 and 981 ms (median 977 ms).
Summing gateway request times within each multi pair, hold minus continuous
was +1,252.942, +765.910 and +1,303.458 ms (median +1,252.942 ms). First
request TTFT differed by -2.965, +15.577 and +19.146 ms respectively. These
figures describe this fixed, small schedule and simulated playback; they do
not establish audible gap or acoustic quality.

The first request streams were closed at the production pacing boundary,
which the pacing ledger records as `abort_used=true`. The transport did not
record a discarded-character count on those closures, so no numeric
discarded-output claim is made. Real tokenizer positions also remain unknown
because the schedule made no tokenizer call. Some model replies included
`[EMOTION:...]` markers; the fixed quality gate checked the two facts and
sentence endings, not prosody or marker handling.

The supervisor and its independent `ExecStopPost` restored `brain.service`
and `perception.service`. The post-window model gate passed with no current
or error ledger rows; the exact container remained running with restart
count zero. The report, full public request bodies, dispatch tickets, unit
receipt, memory trace and journal are in `bench/65/gx10-1/continuation-live/`.
Private databases were not copied. The machine-readable summary is
`bench/65/gx10-1/continuation-live/summary.json`.

## Continuation qualification, 2026-09-22 19:08Z

The first grounded live window completed under published commit `953ba074`
with 18 generation POSTs, zero retries and five eligible pairs. All real
answers recovered locker `23` and owner `Mira`. Its model replies finished
in the first request for every hold arm, so the result contains no
continuation latency measurement. Pair 6 was excluded because the assembled
`## Now` minute changed from 12:04 to 12:05 PDT between preparation and that
pair; the full public request bodies show that this was the only difference.
Its report, dispatch tickets, unit receipt and public bodies are retained in
`bench/65/gx10-1/grounded-first/`. No private database was copied.

The final prospective protocol keeps the short profile and asks for two
roughly 20-word sentences in the multi profile, with the current locker in
the first and owner in the second. It still requires each fact once, and now
requires two completed sentences. Pair comparison normalizes only the
variable `## Now` minute; full, unmodified body hashes and bodies remain in
the evidence, and cache preparation still requires equal positive cached
token counts. The report is blocked unless at least two eligible multi hold
arms abort request 1 and make a continuation. A blocked report exits nonzero.

The revised hash-pinned entry passed offline with three simulated multi hold
continuations, five eligible pairs, 21 generation POSTs and zero retries.
Evidence is in `bench/65/gx10-2/evidence/continuation-offline-report.json`.
Final package SHA-256:
`7e74bcfcdb4ebc800e518cc98e0674708c4e9679746913d1b62c8c59eb80c04a`;
live entry SHA-256:
`5d5299c7913983c457f8bb2ea9fd0e0550816b16a6c9637c9f0d4c96da567c7f`.

## Grounded fixture correction, 2026-09-22

The failed live preparation exposed an error in the benchmark: the public
history gives Cedar's current locker as `23` and owner as `Mira`, but never
states a badge color. Its only `blue` reference is an orientation room, and
the many badge references explicitly say no badge serial was supplied. The
model correctly declined to invent a color. The paired short and two-clause
prompts now ask for locker number and owner, and the fixed quality check
requires `23` and `Mira` exactly once. The history, production components,
model, temperature, schedule, playback simulation and request bounds are
unchanged. Prior evidence remains a record of the invalid badge-color task;
its performance claims must not be compared with the corrected prompts.

The revised, hash-pinned live entry passed offline with mock HTTP/SSE:
six cache preparations, twelve measured arms, 21 generation POSTs, zero
tokenizer POSTs, and the one planned mock exclusion without retry. The new
report and fsynced dispatch tickets are in
`bench/65/gx10-2/evidence/grounded-offline-report.json` and
`bench/65/gx10-2/evidence/grounded-offline-post-tickets.jsonl`.

Revised SHA-256 pins: package
`ce09608a5fc4eeb5bfdc4085d3996064afc894fe28f3911b52f88bd5da1d3a1b`,
GX1 live entry
`3e411216319733f997846bf7d46b414dcac441a0f9db2717de10d7e6bb32c75a`.
The supervisor shim and production source pins in the manifest are unchanged.

## GX1 live result, 2026-09-22 17:32Z

**BLOCKED_FAIL_CLOSED.** The one authorized live window used published commit
`37f26ec6e6b019530aa45d3f27aa52d9b5f574a4`, runner SHA-256
`03c824a42072b3f8f0dfdd7ad84e27646f15784abb40b7c29e689129a0c25499`,
and systemd invocation `3631ddfcf1464227ac5753412c8fa1d5`.

The first short-profile cache preparation returned:

```text
[EMOTION:thinking] The locker number is 23, but no badge color was stated.
```

That response failed the fixed requirement to recall both `23` and `blue`.
The runner stopped before the second preparation and before every measured
pair. It made one generation POST, zero tokenizer POSTs and zero retries. The
response completed normally with 19,097 prompt tokens, 17,600 cached tokens,
22 completion tokens, 940.343 ms gateway TTFT, 1,779.669 ms total time and a
FINAL terminal. No continuation comparison can be reported from this window.

Cleanup succeeded on both paths: the transport closed, no engine run remained
active, and the supervisor and independent `ExecStopPost` restored
`brain.service` and `perception.service`. The post-window model gate passed;
the exact container remained running with restart count zero and no current or
error ledger rows. The public request body, arm record, durable dispatch ticket,
memory trace, unit receipt and journal are retained under
`bench/65/gx10-1/live-failure/`; the private database was not copied.

## Live-readiness review, 2026-09-22 17:20Z

**OFFLINE_QUALIFIED; LIVE ATTEMPT RECORDED ABOVE.** The earlier review blockers
are resolved. The shim imports the inherited supervisor correctly, rejects the
offline-mode environment variable, exposes the Task65 request and time
ceilings, and uses the inherited service name required by its cgroup assertion.
The intentional mock quality failure is disabled in live mode. `RunEngine` is
closed from `finally`, including exceptional exits.

Every generation dispatch consumes a durable, fsynced ticket before the
transport forwards it, with a hard 120-POST aggregate cap. Six preparation
requests warm each profile three times; the final two preparations must report
the same positive cached-token count and the same normalized prompt hash.
Each measured pair must match that profile hash. The normalization excludes
only transport settings such as the deliberate 40-token first request in a
hold arm versus the 96-token continuous request.

The stream wrapper records request-local first-content and completion times,
finish reason, terminal usage, cancellation time, emitted fragments and text
discarded at cancellation. Fixed quality checks require both facts exactly
once, terminal punctuation for the short profile, and a clause join for the
two-clause profile.

The final hash-pinned live entry passed offline under the production engine,
pacing, gateway and cutter with mock HTTP/SSE. It produced six preparations
and twelve measured arms using 21 generation POSTs and zero tokenizer POSTs.
The one intentional mock failure excluded pair 1 without retry, leaving five
eligible pairs. The engine recovered separately for Task64 and is available;
that recovery does not change the frozen Task65 benchmark sources.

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
remain eligible. Twenty-one generation bodies were durably written and fsynced
before forwarding, including six cache preparations. Every body contains the complete public history and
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

The schedule has 12 arms and at most 24 generation POSTs: six cache
preparations, six continuous requests, and up to twelve requests for six hold
arms. It has no tokenizer POST in this private lifecycle comparison. This is below the frozen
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

- package: `8bffe86dd7b381749165b2279e216282db076f51c5f5e9c81b37aeb520434d72`
- cancellation controls: `778b0fe075f76477ae0c29e137143ab414dd1de893c9dc762133209530250bc4`
- GX1 live entry: `03c824a42072b3f8f0dfdd7ad84e27646f15784abb40b7c29e689129a0c25499`
- GX1 supervisor shim: `1f886465cdf9daee17b63aac2e5b50f6b9364fab2bed350d863bbb6622371bee`
- Task63 adapter: `041d90651a0565921ea5198d114b7022633b1dc079231ab34e4e637927d3a6cc`
- production pacing: `a8160a5911fd86105f3058701498979e3aa33049b0f9f7dc4e91abcb0aa08f86`
- production engine: `2413c254e06547b71b8cd98b8e1f6a68b36ef4b10cd2d6d6e72ab60a7447e700`
- production cutter: `73950dd64818de6ae9675df175a0c3a8872aeef388275390cd9914ffeb03e43d`
- Task60 fixture: `079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb`

Raw mock outputs, full pre-forward bodies, dispatch tickets, controls, cutter
replay and prefix audit are retained under `bench/65/gx10-2/evidence/`. Real
model quality across the schedule, discarded generation, continuation latency
and gap behavior were not established because the live window failed during
cache preparation. Acoustic and prosody quality stay out of scope because
playback is simulated.

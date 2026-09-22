# Task 61 frozen execution manifest v1

Source target: `d12d6e49`; production source and environment are unchanged.
All sizeable outputs go to `/dev/shm/hexapod-task61`; sanitized summaries and
scripts return here after closed runs. This task never writes the production
store or onset file and never invokes robot, audio, external-tool or multimodal
paths.

Aggregate hard ceilings, including setup/calibration/failures/cancellations:

- 250 `/tokenize` POSTs. Allocation: A transport and assembly 200; B prompt
  verification 20; C 20; reserve 10. A request counter aborts before excess.
- 200 generation POSTs. Allocation: B 80; C 90; reserve 30. Actual planned B
  is at most 44 (two profiles, up to ten preparation warms each, 24 measured).
  C uses six balanced pairs, at most six requests per arm (72), plus one expiry
  preflight (73 total prospectively). The C cap was raised before its first live
  request after the qualified production-path adapter exposed the full retry-free
  warm/appraiser lifecycle; the global 200-POST ceiling is unchanged.
- 35 minutes measured work, plus at most 180 seconds producer restoration.
  Per request 60 seconds. No retry after contamination or an invalid pair.
- One foreground generation at a time except C's deliberate maximum of one
  background plus one foreground. No optional continuation architecture run in
  this schedule; it needs a separately frozen SpeechProgress negative control
  and would not improve the answers to A-C within this ceiling.

The measured work is prospectively split into two restored producer holds.
Window 1 runs A and B only: at most 200 tokenizer POSTs (144 transport plus
56 assembly profiling), 80 generation POSTs and 25 minutes. Window 2 runs C
only after its production-path actor passes review: at most 20 tokenizer
POSTs, 90 generation POSTs and 10 minutes. The global reserve remains unused;
neither window may borrow from it after its first request. The profiling cap
was increased before the first request after an actual mocked production-path
count measured 11 align, 0 ordinary-build and 5 reseal POSTs; 16 is the
observed total, while the 56 cap preserves bounded headroom for live behavior
without truncating the requested profile. The prior 16 allocation would have
truncated the requested profile. Each window restores
the originally active producers independently before any later work begins.

## A — tokenizer transport and assembly

Use Task 62's published, author-run adapter after byte/hash review. Exact
Task 60 coherent ordinary/long contexts, tools on/off and thinking on/off.
Compare new client per POST with one scoped reused client. Count/body equality
is required before timing. Separate first setup call, calibration calls and
steady calls; record wall/CPU time and exact POST bodies/counts. Exercise real
isolated ContextAssembler ordinary `build` (expected zero tokenize calls) and
reseal/alignment (off-event-loop, counted calls and elapsed time). No turn-TTFT
claim follows from tokenizer-only timing.

## B — prospective budget v2

Two fixed profiles: ordinary completion and fixed assistant continuation. Each
profile has one identical frozen prompt for both arms. Thinking remains false;
the present arm explicitly carries `thinking_token_budget=21`, absent omits it.
Temperature zero, max output 384, terminal usage and finish reason required.
Warm the shared prompt until two consecutive request-local cached counts are
equal, up to ten passes. Then run six counterbalanced present/absent pairs.
Prompt/body identity excluding only the budget field and equal prompt/cache
counts are required. Cache growth across a measured pair excludes that pair;
retain it and do not retry. Task 60's arithmetic JSON oracle must pass.

## C — private onset/admission

Six balanced enabled/disabled pairs in separate private Brain/RunEngine/MindLoop
instances, own tmpfs Store/runtime/OnsetWriter and no-op broadcast/tools. Fixed
known text bodies and onset schedule. Offline controls establish onset after
HTTP-send instrumentation, foreground arrival, background local cancellation or
completion, foreground terminal completion and deferred appraiser/warm draining.
Real-engine rows record client send, any server-side request/count or running
evidence, local cancellation, queue/prefill/inference/success deltas, foreground
first content/completion and deferred outcomes. If server acceptance cannot be
proved, report functional local admission only. Disabled protection must not
discard useful background work merely to make foreground faster.

## Admission and restoration

Initial read-only attempts may run only if ambient producers do not contaminate
the declared row. Otherwise use one planning-announced hold: exact brain and
perception units stopped, engine unchanged. The tested actor must require full
clean tracked tree and clean `brain/`/`tests/` including untracked, exact tested
HEAD, prior test receipt, inactive writers, installed-unit byte equality,
effective unit readback, current boot identity and same-call three-clause gate.
It runs as `hexapod-task61-window.service`, direct existing interpreter,
`MemoryMax=768M`, `RuntimeMaxSec=2400s`, `TimeoutStopSec=240s`,
`KillMode=control-group`; independent `ExecStopPost` restores every originally
active producer and aggregates failures. Children are terminated/reaped before
restoration. Per-second memory trace aborts below available 4 GiB or when free
is below 2.5 GiB while available is below 11 GiB. Engine errors/onset/activity/
boot changes abort measured work. No engine boot or watchdog change.

No broad test suite runs beside the engine. Task 60's unchanged-production-tree
full result is the standing suite result. Task 61 adds bounded offline checker,
counter, lifecycle, child-timeout and restoration-failure controls only.

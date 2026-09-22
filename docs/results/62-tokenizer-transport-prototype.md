# Task 62: tokenizer transport prototype — GX2

## Result

Completed offline on GX2 at 2026-09-22T09:17:55Z from repository revision
`d12d6e491a0291f2ba304cfceb9215c13d74637c`, using the existing repo
`.venv` Python 3.12.14 and httpx 0.28.1. No production source was edited.
No live endpoint, engine, service, STT/TTS/Tier B, other box or external tool
was called.

The reusable artifact is `bench/62/gx10-2/transport_adapter.py`. It imports and
runs the actual `brain.context.tokenizer.tier_a_counter` closure, including its
system-only rejection, two-probe calibration, tools behavior, thinking flag and
fallback state. It changes only the tokenizer module's local `httpx` binding,
inside a `try/finally`, to a proxy whose `Client` is either a fresh-client lease
or a lease over one scoped reusable client. It does not copy or reimplement the
production calibration. The shared imported `httpx` module is never modified.

## Commands and bounds

The dry run and offline checks were run with a 512 MiB virtual-memory ceiling,
30/60 second command ceilings, no bytecode writes and the existing interpreter:

```sh
ulimit -v 524288
PYTHONDONTWRITEBYTECODE=1 timeout 30s .venv/bin/python \
  bench/62/gx10-2/transport_adapter.py --dry-run \
  > bench/62/gx10-2/dry-run.json
PYTHONDONTWRITEBYTECODE=1 timeout 60s .venv/bin/python \
  bench/62/gx10-2/transport_adapter.py --offline-check \
  --out bench/62/gx10-2 > bench/62/gx10-2/offline-command.json
```

The frozen GX1 live schedule in `dry-run.json` is 12 cases: the unshortened
Task 60 ordinary history, its long history and Unicode/boundary-sensitive text,
crossed with tools on/off and thinking on/off. Each case has a fresh/reuse pair
and three calls per counter. Under the production fallback shape, each arm uses
six POSTs: rejected system-only, chat calibration, plain calibration, first
count and two steady counts. Planned live total is **144 POSTs**, within the
shared Task 61 ceiling of 250; the adapter also refuses more than 250 or more
than 300 seconds. Its httpx value of 60 seconds is a phase timeout, **not** a
whole-request deadline; Task 61's outer supervised actor must enforce the
brief's 60-second wall deadline around each request. GX1 must use a new output
directory for `--measure`; it is created before the first request. Fresh/reuse
order alternates prospectively across the 12 cases and is explicit in
`dry-run.json`. The dry run sends no request.

Before each live POST, the lease invokes a global budget/deadline admission
hook. Every admitted POST appends and `fsync`s a `started` ticket with its index
and body hash **before send**, then appends a `completed` event with status/error
and elapsed time afterward. A hard interruption therefore leaves the in-flight
attempt visible. Each completed transport arm atomically
updates `partial-rows.json`. On any exception, previous receipts and completed
arms remain, and `failure.json` is written before reraising. Thus the cap is
checked before work rather than after a multi-POST case.

## Offline run

`offline-checks.json` reports `status: passed`, **12 parity pairs**, **158 actual
mock POSTs plus 2 pre-POST refusals (160 attempts)**. The recorded count query is
`actual=sum(rows fresh/reuse posts)+sum(fallback posts)+unique admitted control
tickets; refused=count(control event=refused); attempts=actual+refused`. The 144
schedule POSTs are the exact live
schedule. Twelve additional mock POSTs exercise plain-calibration failure in
both transports. Four attempts exercise pre-POST refusal: two admitted POSTs
and two recorded refusals. Production calibration catches the first refusal as
its documented plain-probe failure; the subsequent count reaches the same
closed gate and reraises it. Mocked offline controls do not consume Task 61's live POST
allowance.

For every scheduled pair:

- all three returned counts matched;
- the complete six-body sequence matched byte-for-byte after canonical JSON
  encoding, including calibration bodies;
- tools-off omitted the `tools` key rather than sending an empty list;
- the thinking flag remained a Boolean at the production field path;
- fresh transport made six factory calls, created six clients and closed all
  six;
- reuse transport made six factory calls/leases, created one client and closed
  it exactly once.

The plain-form-unavailable control preserved production behavior: calibration
returned zero and both transports returned the same visible uncorrected count.
The negative oracle rejected a wrong count, a missing tool field, a non-Boolean
thinking field and an omitted calibration body. A scoped exception control
created the shared client, raised deliberately, then proved the tokenizer
binding restored and the client closed once. In the same scope an unrelated
client constructed through the real `httpx.Client` completed against a separate
mock transport, proving the adapter did not intercept the shared module.
The pre-POST failure control set a two-POST ceiling, retained both admitted
`started`/`completed` ticket pairs and both refusal events, counted the two
unique admitted tickets, preserved a prior partial-arm checkpoint,
wrote the failure record and reraised the budget refusal. It added no live
request.

The initially authored isolation approach assigned
`tokenizer_module.httpx.Client`; planning correctly observed that both names
refer to the shared module and it could intercept unrelated clients. It was
replaced before the successful evidence run. The first cleanup-control run then
failed because it asserted a shared client was closed without first constructing
one. The control was corrected to construct a lease before its injected
exception. Both failures were offline and caused no request or runtime change.

The successful run emitted an existing repository `SyntaxWarning` from
`brain/context/blocks.py:694` about `\w`; it did not fail the import or checks.

## Timing interpretation

Mock-transport wall medians from `rows.json` were:

| transport | initialization/fallback call | steady call |
|---|---:|---:|
| fresh client | 1.156 ms (n=12) | 0.491 ms (n=24) |
| scoped reuse | 1.103 ms (n=12) | 0.439 ms (n=24) |

These numbers measure Python/httpx/mock overhead on GX2. They do **not** measure
network setup on GX1 and do not establish turn latency savings. Alignment is
mostly startup/off-event-loop work. GX1 must first reproduce body/count parity,
then report initialization and steady live calls separately and profile where
the real assembly/reseal path pays the cost.

## Receipts

| file | SHA256 |
|---|---|
| `transport_adapter.py` | `621be2dc37f969d2d02ca494abebc9daceb2573797fa75fc53ef46ca087d1724` |
| `dry-run.json` | `e71e312f040499d7efd68d4beebc0acd82b90788f5aaf53052739bbb806e4e9f` |
| `offline-checks.json` | `b98299a87b6bd531129f656dc41e73c8d8078ba74f97b0a71eca090d8a039da1` |
| `offline-command.json` | `b98299a87b6bd531129f656dc41e73c8d8078ba74f97b0a71eca090d8a039da1` |
| `rows.json` | `98961d284d4ff75b818db0e9cb626f24969d41d0547b1fe2c650f9dcaf1c1414` |
| production `tokenizer.py` | `55a632fd5d470b758c935bf8fa804ca63e20a07cf403c5ed792e88e8b93a6f29` |
| Task 60 `fixture.json` | `079aa4141b556cf01badb8b5f19e38b28463488b16106ea2f5e8b8ca4a2eb9eb` |

The published Task 62 directory is under 100 KiB and every artifact is below
5 MiB. A benchmark-only transport result remains a prototype until GX1's live
controlled measurement and review.

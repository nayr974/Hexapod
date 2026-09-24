# Task 93: the camera look aborts on voice onset, as the gist does (gx10-1)

Box: **gx10-1**. Written 2026-09-24 by the planning session from gx10-1's
read of 06:4xZ, after task 88 moved the camera tool to the voice engine
(`BRAIN_CAMERA_TIER=a`, live at task 91's restart). After task 91.

## Why

The camera tool has no abort on voice onset: `brain/src/brain/tools/
camera.py` has no `abort_for_voice`, `aborted_for_voice` or
`speaking_verdict`; the gist has all three (`perception/gist.py:112`,
`:280`, `:412`, `:579`, `:1224`, task 75). Task 75 measured a gist in
flight at voice onset costing +814 ms p50 on first audio and built the
abort for it. On Tier A a detailed look (600-token ceiling, 25 s
deadline) is a bigger call than a gist and now sits on the engine that
serves Ryan's voice with nothing to call it off. Exposure differs (the
gist fires once a minute unbidden; the tool fires when he asks, and a
person who just asked "what can you see" rarely interrupts in the next
breath), which is a plausibility argument, not a measurement.

## Part A: the exposure, from the ledger (a read)

A.1. Every camera tool call since 2026-09-06 (`tool_loop` rows with
`tool=camera`, keys by name): n, look ms p50/p90/max by tier and by
`detail`, and how many overlapped a voice onset of Ryan's (a `turns` row
or STT partial inside the look's window); the query beside each count.
Also the one fact task 88 raised: his experience of the tool has
differed by which path fired (`DEFAULT_CAMERA_DETAIL_TIER` was already
`"a"`), so the two populations are reported separately.

## Part B: the abort

B.1. The tool's describe call takes the gist's onset signal and cancels
its request on voice onset the way `gist.py` does (the same
`aborted_for_voice` vocabulary in the ledger, the same verification
counter rule from CLAUDE.md: the engine's abort counter never
increments; the TTFT-minus-queue lower bound is the instrument). The
tool result on abort is `{"ok": False, "error": "look cancelled: the
person spoke"}` so the turn that called it answers from what it has
rather than waiting out the deadline. A test on the sequence (look in
flight, onset, the request cancelled, the tool result returned inside
one tick), seen to fail first.

B.2. One thing the gist does not have to decide: the turn that called
the tool is itself the one now being interrupted (the person spoke over
the robot's "let me take a look"), so the barge route (task 48) may
already be cancelling the run. Read the order: if the barge cancels the
run before the tool's abort fires, the abort is redundant and the tool's
task must still be cancelled with the run (say where that happens today,
by file:line); if not, the abort is the thing that frees the engine.

B.3. The whole tree's tests, a gated restart, the step line, and the
result read on Ryan's next camera turns; the first-audio cost on a turn
following a look, before and after, from the ledger.

## Part C: the barge's missing clock (added 2026-09-24 07:2xZ)

C.1. Task 83 A named the onset-to-silent span as unmeasured, and gx10-1's
07:18Z read of Ryan's two interruptions found why it still is:
`_cancel_run` stamps no clock. Stamp the barge decision and the cancel
frame's send on the brain's clock on the run's own row, so that with the
arrival of the Pi's `cancelled` speaker_report the span from Ryan's onset
to the device falling silent is computable (brain-clock ends only; the
Pi's stamps never subtracted). A test that both stamps land on a barge
sequence and are absent on an uninterrupted reply. Rides this task's
restart.

## Record

`docs/results/93-camera-abort-on-voice.md`; a line in
`docs/rules/turn-latency-invariants.md` beside task 75's term.

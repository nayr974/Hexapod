# Task 77: the disk-drive tool sound, and the robot's own health in its context (gx10-1)

Box: **gx10-1**. Written 2026-09-23 from Ryan's report after body 0.8.1
(his words: "the tool sound worked, but it's not the 'disk drive
sound' that should have been ported from the old app. Separately, the
robot consistently complains that its functions are down. I'm not sure
if the health information is broken or just not implemented yet. If
broken, let's fix it. If not implemented, let's remove it from the
robot's context until working.").

## Part A: port the old app's tool sound (body 0.8.2)

A.1. Read where the old app's tool sound comes from in the RRRobot
clone (read-only): a recorded file, or a synthesis, and how it is
played (variants, gain, duration). Results 73 measured five variants of
0.360 to 0.640 s at 0.2510 full scale; body 0.8.1's cue matched the
envelope with a synthesised tick, not the sound.

A.2. Port the sound itself. If it is a recording, it is Ryan's own
asset from his own app, and it ships inside the `body` package as data
(he has asked for it by name; the "licence, inspectability" reason in
`_tool_bank`'s docstring applied to third-party recordings and does
not apply to his own). If it is synthesised, port the synthesis. The
bank keeps five variants and the random pick; `TOOL_PEAK` stays his
knob. Render `bench/77/gx10-1/sfx/tool-ported.wav` beside the 0.8.1
clip so he can hear both.

A.3. The pre-speech flush and the ledger row from 0.8.1 stay. Tests
seen to fail first; version 0.8.2; the deploy by the route in CLAUDE.md
(wheel, scp, pip install --force-reinstall --no-deps, the daemon's stop
and start, pip show body, app status and camera), on his standing
authorisation; the way back is 0.8.1's wheel.

## Part B: the health information in the robot's context

B.1. Find every place the robot's prompt or context tells the model
about its own state (services up or down, "thinking models offline",
"eyes and ears out", tools available, perception state): the builder
(file:line), the source of each field, and how often it is refreshed.
Quote the block as the model saw it on three of Ryan's turns today, one
where it complained.

B.2. For each field: is it a real read (a health check, a socket state,
a ledger read) that is WRONG or STALE, or a placeholder or hardcoded
value that was never wired? Give the evidence (the check's result at
the time against what the block said).

B.3. The fix, per field, by Ryan's rule: a real but broken field is
fixed (the check corrected, the refresh made honest, with a test seen
to fail on the stale case); a never-wired field is REMOVED from the
context until it works, with an item naming what wiring it needs. The
model must not be told anything about its own state that the brain has
not verified in that turn or a bounded time before it.

B.4. Whole-tree receipt, one gated restart, then read his next turns
for the complaint's absence (the phrases from B.1) and for the block's
content beside the actual service states, with the query.

## Record

`docs/results/77-cue-port-and-health-context.md`; the block quotes
with Ryan's text reduced to shapes; `bench/77/`. Done means A.1 to
A.3 deployed and heard, B.1 to B.4 live and read.

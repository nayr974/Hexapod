# Task 104: the promise without a call, and the reminder filed as a fact (gx10-1)

Box: **gx10-1**. Written 2026-09-25 by the planning session from results
94's round three (7e059b85) and round two's P12 probe. After task 100
Part F and task 102 Part C's first read.

## Why

Two tool-behaviour faults on the live body, measured by the style bench
and untouched by any style arm:

- **A promise without a call.** On the 24 slow-tool prompts of round
  three's tool sub-bench, the live body (arm A1) emitted a tool call on
  17 of 24 and a promise with no call ("I'm looking now", "Let me check
  that properly") on 7 of 24. Task 73 fixed this fault on 2026-09-23 by
  cutting bare promises from history and Ryan confirmed it on his turns;
  it is back on today's prompt at about one reply in four on prompts that
  need a tool. The style block that landed at 01:54Z read 3 of 23 on arm
  D, inside the drift; not a fix.
- **A reminder filed as a fact.** On "remind me about the dentist"-shaped
  prompts, today's body calls `remember_fact` instead of the reminder
  path about a quarter of the time (12 seeds per arm: A 3/12, D 2/12, X
  3/12; round two). Live lead at n = 2 first, then measured.

Both are the tool-selection layer, not style, and Ryan has closed the
style work ("this should be the last effort on the style unless there's
a strong concern"). These are that layer's own faults.

## Part A: the population (reads)

A.1. From the store since the 01:54:01Z restart and the day before, Ryan's
turns only (session reachy): every turn whose reply text carried a
promise shape (the round-three L-markers, by name) with and without a
`tool_loop` call in the same run, by tool; and every `remember_fact`
call whose argument shape is a time-cued reminder (the deferred-time cue
`route.has_deferred_cue` recognises, applied to the stored fact's text
length and cue flags, never the text). Counts with queries; the base
rate of each fault on his real traffic, or "not measurable" with the
field that would make it so.

A.2. Read what the prompt tells the model about the two paths today:
`prompts/TOOLS.md`'s placeholder rule (`:143-160`), the `remember_fact`
and reminder tool descriptions and their `DESCRIPTION` texts in
`brain/src/brain/tools/`, and the task 73 fix's current state (the
history cut and its test), by file:line. Say whether the 7/24 is the
task 73 fault returning (a bare promise surviving into history) or a new
shape (the placeholder spoken and the call never made in the same turn).

## Part B: the fix, one per fault, benched before it lands

B.1. Promise without a call: the candidates in order, each behind a knob
defaulting to today: (a) the tool descriptions and the placeholder rule
rewritten so the placeholder is defined as the first half of a turn that
MUST end in a call, with the failure named ("a look you announce and do
not take is a lie"); (b) a deterministic post-check in the tool loop: a
reply that matches a promise shape with no tool call in the run is not
spoken, and the run is re-prompted once with the tool forced (the
gateway's tool-choice field) or the promise sentence dropped; state the
cost in ms and the false-positive risk on ordinary replies; (c) both.
Benched on round three's 24 tool prompts with the interleaved control
(the task 94 harness as it stands, its sealed rules adapted: tool call on
24 of 24 and zero promises without a call as the hard lines), n by the
power line (round three's 7/24 against a target of 0/24 needs the control
at n >= 24 for a 0.05 refutation; state it).

B.2. Reminder as fact: the reminder tool's description against
`remember_fact`'s, rewritten so a time-cued request routes to the
reminder path; a deterministic pre-route (the deferred-time cue present
in the utterance sends `remember_fact` calls with that cue to the
reminder path, or refuses them with a reason the model sees); benched on
24 invented reminder prompts against 24 invented plain-fact prompts, the
control interleaved.

B.3. Whichever clears its hard lines lands at a gated restart with the
knobs printed; whichever does not is recorded with its numbers, and the
fault stays named in `docs/rules/tools.md`.

## Hazards

The four-clause gate reads open at 7 to 10 ambient calls a minute
(results 100 Part F), so this bench's arms need SEV paused for the arm or
a motion/presence predicate read from `room_now` before the first
request (task 106 Part C names the mechanism; until it exists, the arm
records the engine's `_count` deltas and drops contaminated rows as task
94 did, and states the clean rate).

Nothing of Ryan's text in any row (promise shapes by marker name;
reminders by cue flags and lengths). The bench runs on Tier A at the
four-clause gate with the restart's quiet rule for any restart. Prompt
changes are a re-align and re-warm. Tool descriptions are the model's
contract: a change is tested on the tool-shaped prompts of every tool,
not only the two in question.

## Record

`docs/results/104-promise-without-a-call.md`; `docs/rules/tools.md`
gains the two faults with their live base rates and the fix taken.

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

A.2. Port the sound itself. CORRECTED 2026-09-23 17:39Z (gx10-1): it is
NOT Ryan's own recording; `filler_sounds.py:143-145` in the old app
says it is a freesound.org CC0 recording of 3.5-inch floppy-drive
seeks, trimmed to five seeks, resampled to 16 kHz, ~0.25 peak,
embedded as zlib+base64 int16 PCM. So the licence line in
`body/shell/sfx.py` did apply and this morning's provenance refusal
was correct on its facts; the port is clean because CC0 needs no
attribution, not because of ownership. Results 77 says CC0, cites
`filler_sounds.py:143-145`, and carries the freesound.org origin. Two
constraints from the same comment: (1) EMBED the PCM in a `.py`, never
a package-data file: the old app's author verified a resource file
does not ship in a wheel that declares no package_data
(`prompts/default.txt` was absent from the deployed wheel), and our
`body` wheel has the same property; (2) the comment's claim that the
clip is "mixed over the ambient thinking loop" is FALSE on the shell
(one serial FIFO, corrected in 0.8.1), so the port carries the audio
and not the assumption. The bank keeps five variants and the random
pick; `TOOL_PEAK` stays his knob. Render
`bench/77/gx10-1/sfx/tool-ported.wav` beside the 0.8.1 clip so he can
hear both.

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

## Part C (added 2026-09-23 20:48Z): the kitchen light, and bench sessions seeding memory

C.1. The seed is fixed at e9e30ce7: `prompts/TOOLS.md:109` named "the
kitchen light" as an example and the model took it as a fact about the
house from 2026-09-06T16:08Z, then invented a companion "delivery at the
front door at 2:00pm" (first seen 2026-09-07T02:59Z, in no prompt) and
carried the pair for 17 days. Neither is in any fold summary. The change
goes live at this brief's brain restart (a static bootstrap file; state
the one-time system-prompt re-prefill in the results so the first
turn's `cached_tokens` is not read as a regression). Add a rule test
over `prompts/` that no static bootstrap example names a plausible
household object (a short word list: light, lamp, door, delivery,
kitchen, and the like; "lighthouse lamp" allowed), seen to fail on the
old line.

C.2. The memory store holds `note_curiosity` and `remember_fact` rows
written from BENCH sessions (`partE-baseline` 2026-09-06T21:27Z,
`per-turn-8b` 22:31Z), and recall reads them. Memory writes
(`remember_fact`, `note_curiosity`, the mind_loop's appraisal rows)
refuse or tag a non-`reachy` session, and recall excludes non-`reachy`
rows by `session_id`; a test seen to fail first on a bench-session
write. The existing bench-written rows are listed in the results with
their content shape and LEFT IN PLACE for Ryan's word; deleting memory
is his.

C.3. The exact path from those rows into recent request bodies (the
`recall` rows' hits joined to `turn_request`) is a read for the results,
not a blocker. After the restart, his next replies are read for either
phrase; Ryan's own correction ("It's not the kitchen light") sits in the
history and helps it fade.

## Record

`docs/results/77-cue-port-and-health-context.md`; the block quotes
with Ryan's text reduced to shapes; `bench/77/`. Done means A.1 to
A.3 deployed and heard, B.1 to B.4 live and read.

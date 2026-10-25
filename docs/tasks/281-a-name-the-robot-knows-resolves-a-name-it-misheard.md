# 281: a name the robot knows resolves a name it misheard

**Serves `docs/architecture/personality.md` section 2** (2.5 Hearing: what the
robot does with a transcript it knows is machine-heard) **and section 3** (the
turn's context). Box: gx10-2 builds in its worktree; the publish is gx10-1's at
its next gated restart. Results:
`docs/results/281-a-name-the-robot-knows-resolves-a-name-it-misheard.md`; raw
under `bench/281/gx10-2/`. Receipt by the classifier, mode as it falls, the
reason line quoted in results. After 269: Ryan's ask, decision 112 (e), his
words 2026-10-25: "it's not house words that are the problem, it's just
mis-hearing things: Eon vs Don. Who's on or \"Who's gone\" vs \"Who's Don?\"
Small things that throw the robot off"; and "if we're going to add a second or
more latency that's probably too much".

## Why

Results 279 closed the bigger-model route: the better second pass cannot be
told names, misses the deadline on long turns, and the transcriber's errors on
Ryan's short turns are ordinary near-homophones, a known person's name among
them. No transcriber change fixes "who's on" against "who's Don"; a listener
who KNOWS a Don is in the house does. The reply engine is that listener, and
today the prompt names only the people the roster has in view
(`brain/context/assembly.py` `scan_entities`, the room model) and the
provisional enrolment names (`provisional_names`); the people the robot knows
but cannot see (`mind/src/mind/people.py`, the relationship records, loaded by
`people.load`) reach no prompt line. This brief adds no latency: it is prompt
text, read once at boot, with its token cost measured.

## Steps

0. **Census, counts only.** How many records `people.load` holds on the live
   store (gx10-1 reads it on request, one line); how a record's display name is
   spelled (the field, from the writer `new_record`); and whether any prompt
   block already names a person not in view (read `assembly.py` to the end of
   the roster and bootstrap paths; cite the line that would state it).
1. **The line.** One block, built in `brain/context` beside the roster, bounded
   to the N most recently seen or mentioned records (N a named constant with
   its reason; the records' own stamps, never the clock alone), spelled as the
   records spell them: the names the robot knows and whether each is in view
   now. It states, once, that the transcript is machine-heard and that a word
   sounding like one of these names is probably that name, especially a short
   turn. The bound keeps the cost under a stated token figure, predicted by the
   prefix aligner before and read off the process after (CLAUDE.md's prompt
   rule); the block sits in the position the aligner keeps cheap.
2. **The test.** The block is built by calling the writer's `new_record` into a
   store double with the production signature, renders the names and the
   in-view flag, drops a name past the bound, and renders NOTHING when there
   are no records (an empty block is absent, not a heading). A pre-fix arm
   shows the current frame carries no such name.
3. **The measurement, interleaved, bench session.** Ten short transcripts of
   the misheard kind, written by gx10-2 with a KNOWN name substituted by a
   near-homophone ("who's on" for a known Don; the known names come from the
   census, not invented), sent to the live reply engine on a bench session
   with and without the block, interleaved, each twice; the reply is read for
   whether it names the person. n is small, so the result is a difference
   against the interleaved control and nothing more; the engine is Tier A on
   gx10-1, so this arm runs after gx10-1's publish and is gx10-1's bench, or
   against gx10-2's decision service if it shares the model (say which, with
   the served name). Ryan is not asked to speak; his next misheard turn is the
   live read, named in results.
4. Results: the census, the block as rendered on the live store (one example),
   the token cost predicted and read, the bench table with its control, and
   the audit rows for 2.5 and section 3 moved in the same push.

Constraints: no transcriber, deadline or engine change; the live tree receives
the change by gx10-1's pull alone; secrets never in argv or messages; counts by
default, a name quoted when the finding needs it; the robot's live session is
not a bench; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-25 05:56Z: STEP 1's ORDERING PREMISE IS REFUTED, AND STEP 3's BENCH IS gx10-1's (gx10-2's reading of the writer, relayed by gx10-1)

`people.nightly` (`people.py:822`, "verify this") calls `familiarity_step` and `warmth_step` unconditionally for every record and both assign the pass date, so `familiarity_at` and `warmth_at` carry no per-person information and may not order or bound the block; `last_seen` advances only for records seen that day (`:859-860`) and is the one per-person stamp. Step 1's bound orders by `last_seen` (absent sorting last and still admitted up to the bound), and gx10-2 names in results any second per-person stamp it finds. Step 3: gx10-2's Tier B is a different model (its container's argv, not the unit) from Tier A's `qwen3.8-flash-next`, so the bench runs on gx10-1 against Tier A after the publish, on a bench session, as the brief's default had it; gx10-2 writes the ten transcripts and the client, gx10-1 runs them.

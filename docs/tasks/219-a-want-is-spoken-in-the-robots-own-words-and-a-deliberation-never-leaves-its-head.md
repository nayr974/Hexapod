# 219: a want is spoken in the robot's own words, and a deliberation never leaves its head

Box: **gx10-1** (the store, the live brain, the Pi link). Author: the planning
session, 2026-10-17 19:5xZ, on Ryan's observation ("take a look at the robot's
past few turns, the autonomous prompt and the robot's reply. Something seems out
of alignment") and gx10-1's read of the rows. Serves
**`docs/architecture/personality.md` section 3.6** (the words job is handed the
want it speaks for "so the sentence is that want in the robot's words"; a capped
job that "asks for one sentence or a question, and may decline"), **section 3.5**
(the moment spends the agenda; the once-a-day guard; "asleep, the robot initiates
nothing"), **section 3.3** (an arrival is the first bid; one greeting per visit),
and section 14's rule. Third person throughout; Ryan's word arrives only quoted
from RYAN-DECISIONS or his own session.

## What happened, from the rows (gx10-1, 19:4xZ; row ids for the console)

At **19:20:33Z** the moment put a loom agenda item to the words job
(`social.submit` with `agenda_id` of length 33, `origin: loom`, `admission:
run_now`, `why: act`, `delivered: True`). The remark turn is **9660/9661**, run
`r7eaa9651b420`, session `reachy`. The reply was **1,085 characters of
first-person deliberation**, and the voice path spoke all of it: `tts_trace` 14
clauses, `spoken_ms 76,900`. In it the robot observed that the note it had been
handed "is a hash identifier, not a real question", "no topic, no why, just an
ID", reasoned that it could not fabricate a curiosity from a bare id, weighed a
numbered menu ("the 3 ... is too much ... a glance, the 0, fits") and chose the
glance. That reasoning was sound. None of it should have been audible, and the
mood it narrated ("angry, guarded, nothing's landing") least of all.

Beside it, in the same run: `social.decision` at 19:20:49.139 `kind: worth,
chosen: drop, consumed: False, live_answer: spoke`; two `social.act` rows,
`kind=remark rung=4 clients: 0` and `kind=composed rung=2 clients: 1 render:
standin_tick`; `agenda.raised` at 19:20:49.140; two `turn_request` calls with a
`tool_loop` between them (19:20:34.101, 19:20:36.677).

Around it, two presence greetings with the same words: **9656/9657** at
18:57:30Z and **9667/9668** at 19:39:37Z, the second saying "It has been about 13
minutes since you last saw them" to a man who had not left. gx10-1 had restarted
brain and perception in one command at 19:26:39Z; perception wrote nothing from
19:26:39Z to 19:39:12Z.

## The mechanisms, read in the tree this hour (f0e01cd9..ec8e1d18)

**A. The want was the KEY, by two designs that had never met.**
`mind/loom.py:299-310` (`agenda_items`) builds the loom's item with
`subject=key`, under the comment "the curiosity KEY, which is already a slug, and
never the realization text", and `mind/agenda.py:15` says the same of every item
("NO WORDS. `subject` is the producing faculty's own ID"). 213's `WANT_FRAME`
(`brain/social/l4.py:470-480`, landed ec4bb327 2026-10-17T04:09Z, live from the
first brain restart after it) quotes `{subject}` as "this note of your own". So
the loom's `loom-<hex>` key reached the model as the thing it had been meaning to
say, and the robot read it for exactly what it was. The loom's realization text
is the robot's own and lives in the curiosity row: `residents.py:474` writes it
as `question` (truncated to 2,000), with `topic` beside it, and
`agenda_items` already carries `meta={"curiosity_key": key, ...}`
(`loom.py:310`). Nothing resolves the key to the text anywhere between the
agenda and the frame; the decision carries `subject` and `origin` from the
candidate (`moment.py:2246-2256`), `perform._words` forwards them
(`perform.py:226-236`), `l4.words` formats them (`l4.py:489-507`).

**B. The remark was spoken before it was read.** The remark turn is an
ordinary turn on his session (`submit.remark_turn`, `submit.py:192-217`:
`text=DIRECTIVE`, ambient wire priority, `read_only=True`), so its reply
streams to the speaker clause by clause through the voice path like any answer.
`l4.words` (`l4.py:548-656`) reads the TERMINAL afterwards: `await_terminal`,
then `parse_words` (`l4.py:519-546`), whose `INSTEAD_RE` matches only an
anchored `INSTEAD: <n>` line and whose other arm is `STAY_SILENT`; everything
else is `words`. A reply that is a deliberation ending in a decision in prose is
`words`, classified 76.9 s after its first clause played. The frame asks for "a
sentence or two, and nothing else" and nothing enforces the "nothing else". The
`SAY:` marker is NOT the discriminator: the ordinary turn path dropped the
`SAY:` grammar deliberately (`turn/gates.py:66-76`, task 11), and the two
greetings carrying tags while 9661 carried none is a symptom, not a gate to
build.

**C. The decider said drop and the call ran.** Two readings fit the row and
only the row settles it. `decide.py:302-311`: an answer UNDER THE FLOOR is
returned as `action=raise, chosen=<the engine's pick>, consumed=False`, by
design, and the call runs with `live_answer` recorded for H4's scoring; or
`decide.py:318-340` `apply`: a consumed drop that `_drop` (`:356-380`) could not
carry out (no `agenda_id`, or `mark_raised`/`save` failing) comes back as raise
with `consumed=False` and `unhonoured += 1`. The first is the engine being scored
and is not a fault; the second is a drop that should have stopped the remark.

**D. A perception gap read as an absence.** `presence.py:236-244` builds the
greeting with "It has been about N minutes since you last saw them" from
`away_s`, and the brain's "last saw" is perception's last row; perception's
store client reconnects per call (`tick.py:329-380`: `_connect` whenever
`_sock is None`, a write retried once), so the brain's `RuntimeDirectory=hexapod`
being removed at its stop (`brain.service:234`) explains failed writes for the
seconds the socket was gone and does NOT by itself explain 12.5 minutes of
silence. The 3.5 once-a-day guard (`agenda.once_per_day_per_person`, marked by
`perform._mark_raised` on `spoke` since 213) is a guard on the AGENDA path; the
presence greeting is a different path and the worker reads whether anything
marks it.

## Steps

0. **Re-read every premise above against the tree it names** before building
   (`mind/loom.py`, `mind/agenda.py`, `brain/social/l4.py`, `perform.py`,
   `decide.py`, `submit.py`, `moment.py:2236-2260`, `mind_loop/presence.py`,
   `perception/tick.py`, `deploy/brain.service`, `deploy/perception.service`),
   and record any line that does not reproduce. Then the base rates, each with
   its query: `l4_words` rows since ec4bb327 went live with `origin IN ('loom',
   'reverie')` and `kind='words'` (how many times a key reached the model and
   was spoken about, the 19:20 row among them); the distribution of
   `note_chars` on every `kind='words'` row all time, so step 2's bound is read
   from the live replies and not invented; `social.decision` rows with
   `consumed=False` split by whether `min_p` was the reason, for step 3.

1. **The want is the faculty's own words, resolved by the faculty, never the
   key.** One owner: a function beside `loom.agenda_items` (or in `residents`,
   where the row is written) that takes the store and the curiosity key and
   returns the row's `question` text (bounded; the worker names the bound), used
   for loom and reverie alike; the item's `meta.curiosity_key` is the join. The
   note travels with the decision (`moment.py:2246` block gains it beside
   `subject`), through `perform._words`, to `l4.words`, and `words_frame` quotes
   the NOTE where it now quotes the subject. **And `words_frame` refuses an
   opaque subject**: a subject matching the arm-key grammar (`residents`' prefix
   plus hex, the writer's own spelling imported, never a second regex) with no
   resolved note takes the `NO_WANT_FRAME` branch and the row carries a counted
   reason (`want_unresolved`), so a third faculty that ships a key cannot put
   it in the robot's mouth. Privacy: the curiosity row's `question` is the
   robot's own sentence, rendered into a prompt on his own session, which is
   where it already lives; the `l4_words` row keeps `note_chars` and gains
   nothing textual. Tests: the fixture is built by CALLING `arm_curiosity` and
   `agenda_items` (never a hand dict), run through the decision to
   `words_frame`, asserting the frame contains the question text and never the
   key; the refusal arm with a key and no row; reverse-apply shows the key in
   the frame on the pre-fix tree (the live defect reproduced, not only a mutant
   killed).

2. **Nothing from a remark run reaches the speaker until the reply has been
   read.** The requirement, not the mechanism: no clause of a remark run
   (`TRIGGER` 20, `source='social'`) is sent to TTS before the run's terminal
   has been classified by `parse_words`, and `words` is released to speech only
   within the frame's own bound ("a sentence or two"), the bound named in the
   frame's units, derived from step 0's distribution, pinned beside the frame
   text; a reply over it is recorded `overlong` with its `note_chars`, is NOT
   spoken, and the robot does the quieter thing the frame offers (rung 0 through
   `answerer.initiate`, as `instead` already does). The worker chooses between
   holding the run's speech until the terminal (the whole reply's generation is
   then the latency, measured and recorded) and generating the remark with
   speech suppressed and speaking the classified words as one act, and records
   the choice and its cost in the results; either way `perform`'s `spoke` and
   the `agenda.raised` mark follow the RELEASED words, not the terminal. A test
   drives the 19:20 shape (a multi-sentence deliberation naming a rung in prose,
   no anchored `INSTEAD:`) through the path with a TTS double and asserts zero
   clauses reach it and the act row reads `overlong`; a second arm drives a
   two-sentence remark and asserts it is spoken whole; reverse-apply shows the
   deliberation's clauses reaching the double on the pre-fix tree.

3. **Which drop was it.** Read the 19:20:49.139 `social.decision` row's `min_p`,
   `probs` and `consumed` beside `/health`'s decider counters (`consumed`,
   `unhonoured`, `dropped`). If the engine's pick was under its floor
   (`decide.py:302-311`), record it as the scoring design working and nothing
   changes; if `apply` failed to honour a consumed drop, find why `_drop`
   returned False for an item that HAD an `agenda_id` (the loom item's ident, or
   `save`), fix it, and a test drives a consumed drop on a loom item to a
   refusal with `dropped` moving. Either way the results say which, with the row.

4. **A perception gap is not an absence, and the two restarts are ordered by a
   tool.** (a) Read `perception.log` for 19:26:39Z to 19:39:12Z (counts and
   field-cut lines; it carries no transcripts but the rule is the same), the
   unit's `NRestarts` and `ExecMainStartTimestamp`, and the client's
   `consecutive_failures` on the first `tick_summary` after 19:39:12Z, and name
   what perception was doing for 12.5 minutes: ticking with every write failing,
   held in a start barrier, or crash-looping. (b) The presence greeting's
   `away_s` is read against perception's LIVENESS: when the room row is older
   than its tick cadence allows (the worker reads the cadence and names the
   bound), `_arrival` has no "since you last saw them" to say and the arrival is
   not a return; a test drives a stale room row through the presence path and
   asserts no greeting, and a fresh one asserts the greeting. (c) The restart
   of the two units becomes one tracked command (a Makefile target or
   `tools/`, the worker names it) that restarts the brain, waits on the store
   socket ANSWERING (not on `active`), then restarts perception; driven once
   with the socket's absence and presence printed; `four_gates.sh`'s and
   `window_receipt.sh`'s restart lines call it. Record, not build: whether the
   18:57 greeting marked anything the 19:39 greeting could have read (the 3.5
   guard's presence-path half), in results and as a line for the planning
   session.

5. **The publish step line**, beside 193 step 7's cost line and the usual: the
   first `l4_words` row after the restart with `origin IN ('loom','reverie')`
   carrying `note_chars` beside `subject_chars` and reason `''` or
   `want_unresolved` (0 expected); the first remark run after the restart with
   its `tts_trace` rows' first stamp AFTER the run's terminal (step 2's proof,
   or the worker names the instrument its mechanism produces); `/health`'s
   decider counters before and after; one brain-only restart with perception
   left running, `consecutive_failures` on the next `tick_summary` read 0
   within the bound step 4(c) names, no perception restart. If no loom item
   reaches the words job in the hour after the publish, the row is recorded
   OWED with the query that will read it, never manufactured.

## Not in scope

The remark turn's two `turn_request` calls with a `tool_loop` between them (a
tool call inside a remark is allowed today; whether it should be is a question
for the planning session, recorded in results 219's owed list with the count of
remark runs that made one). The model's deliberating in content on a thinking
model with thinking off is not fixed by turning thinking on; step 2 is the
repair. The mood the robot narrated is the mind's and is read, not changed.

## Acceptance

Results 219 with step 0's premises and base rates (queries beside counts), steps
1 to 4 landed with their reverse-apply reds, step 3's reading named, step 4(a)'s
mechanism named, the publish step line, and the 3.6 audit row moved in the same
push as the code (the 3.6 row reads "213 BUILT, NOT YET PUBLISHED" and 213 is
live, so the row moves twice: 213 published at the restart that carried it, 219
beside it). One receipt (LIGHT unless the span says FULL), announced to gx10-2
with its tree and due time. Report once at done. Order on gx10-1: 218's done
report and publish step line, then 219, with 210 step 4's read taken as his
arrivals come.

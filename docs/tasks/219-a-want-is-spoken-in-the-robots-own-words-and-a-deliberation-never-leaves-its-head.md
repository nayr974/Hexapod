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

## Amendments ruled 2026-10-17 22:12Z, on gx10-1's step 0 (live tree 7a36eacf, no code
## difference from origin; five claims of the brief did not reproduce)

The defect is LIVE and firing: 7 of 7 post-213 `l4_words` rows with `origin IN
('loom','reverie')` are `kind='words'` with `subject_chars=26`, the first
19:20:49Z, the seventh 21:30:58Z. Citations that moved, for the record: `WANT_FRAME`
is `l4.py:468-474`; the forwarding is `moment.py:2257-2258` and `perform.py:237-238`;
the under-floor branch `decide.py:305-309`; `_arrival` `presence.py:235-243`;
`l4.py:489-507` is `words_frame`, `l4.words` is 548-652. The remark's trigger is
`SOCIAL_TRIGGER = "proactive"` (`turn/states.py:90`); 20 is its priority (`:78`),
so a test selecting the remark run selects on the trigger string, never on 20.

**Step 1, re-ruled: THE KEY TRAVELS AS A FIELD, NOT AS A GRAMMAR.** Two of the
brief's premises were wrong: `Item.as_row()` (`agenda.py:289-303`) persists ten
keys and not `meta`, so `meta.curiosity_key` dies at the first `collect` and has no
reader anywhere; and `as_row` stores `slug(subject)`, where `slug` (`common.py:156-161`)
maps every non-alphanumeric run to a space, so the live subject is
`curiosity loom <11 hex>` (26 chars, 2 spaces, 0 dots, 0 hyphens on all 9 live
items), which no `state` lookup can resolve and no imported spelling can match.
So: the agenda item gains ONE persisted field carrying the producing faculty's
EXACT store key (the worker names it; written by `as_row`, read by `from_row`,
carried by `to_candidate` into the decision, tolerated absent on every row written
before it existed), and the NOTE is resolved at `perform._words` by one faculty
function (`residents`, beside the row's writer: key in, the row's `question` text
out, bounded) and handed to `l4.words` beside `subject`. `words_frame`'s refusal
becomes STRUCTURAL and needs no matcher: an item that carries a key and whose note
did not resolve takes `NO_WANT_FRAME` with the counted `want_unresolved`; an item
with no key (becoming, intentions, the spool: their subjects are already words)
quotes its subject as today. Tests as before, the fixture through `arm_curiosity`
and `agenda_items` and a round trip through `as_row`/`from_row`, the reverse-apply
showing the slugged key in the frame. The state-shape change is named in the
results with the row count it touched.

**Step 2, confirmed and bounded: 400 characters.** The bound is read from the
live distribution (n=147 `kind='words'` rows: median 89, p95 188, p99 301, max
1,085; exceedances >200: 5, >300: 2, >320: 1, >500: 1), so any bound in 320-500
refuses exactly the 19:20 deliberation and nothing the robot has said well; 400
sits in the middle of that window and is pinned beside the frame text with the
four figures in the comment, to be re-read when the distribution is next taken.
The gate's identity is established: every `TextDelta` is broadcast at
`engine.py:3615-3624` once the `STAY_SILENT` head-hold (`gates.py:1322`, wired
`app.py:2430`) passes, and no length or structure gate exists on the delta path;
`SAY:` is recognised and consumed (`gates.py:73-81`), not a gate. Measured on turn
9661: 4 of 14 clauses were handed to TTS before the terminal existed, 3 had
finished playing, the first clause's audio requested 12.91 s before the reply
could be classified. The worker extends the hold for a remark run (trigger
`proactive`) to the terminal, classifies, and releases words within the bound or
refuses `overlong`; the mechanism choice and its latency cost in the results.

**Step 3 is a record.** Ledger row 2056089: `min_p=0.8`, probs raise 0.2147 /
hold 0.3816 / drop 0.4038, `consumed=0`; max p under the floor, so the drop could
never have been consumed (`decide.py:305-309`), the scoring design working. Second
route: of 463 `consumed=False` rows, 342 under-floor and 121 fallbacks, 0
unhonoured applies; `agenda.declined` 0 rows ever. Nothing changes.

**Step 4, re-ruled on the measured mechanism.** (a) The gap's mechanism is
`open_ledger` (`perception/tick.py:478-494`): it calls `sink._connect()` ONCE at
process start and on `OSError` returns a `LogLedger` for the life of the process;
the per-call reconnect the brief cited belongs to `StoreSocketLedger`, which the
process never held. Perception ticked normally into a log-only sink from
19:26:41.681Z (started 0 s after the brain, inside its RuntimeDirectory window) until
a SECOND HUMAN RESTART at 19:39:09Z ended it; `source='perception'` rows in
[19:26:39, 19:39:12) are 3, the old process's shutdown, against 564 before and
1,513 after; `systemctl show` keeps only the latest transition and `NRestarts`
counts automatic restarts only, so the unit's fields read as if perception never
ran. The fix is at the sink: a `LogLedger` chosen for want of the socket RETRIES the
socket on a bounded cadence and upgrades to the `StoreSocketLedger` when it answers,
with a counted row for the upgrade, so no human restart is ever the recovery; plus
the ordered restart tool as written (brain, the socket answering, then perception).
Test: a sink built with the socket absent, the socket appearing, the next write
landing in the store. (b) The stale-room reader is `presence.py:576-592` `read_room`,
which checks no age at all, so a frozen room row reads as PRESENCE; `gates.read_room`
(`:526-538`) is a second spelling of the same reader, also unbounded, while
`gates.py:541-561` reads stale as blind and `:564+` as one person: three answers.
One reader with one age bound (named from perception's tick cadence), both
spellings collapsed to it, every consumer's behaviour on a stale row written down.
(c) `away_s` is not the brain's: `_arrival` takes it from the wake row
(`presence.py:299`) and perception computes it (`people.py:1475`) across its own
outage. So the wake row carries whether perception was watching the whole interval
(the worker names the field: observed seconds, or a gap flag set from the process's
own start), and `_arrival` says 'since you last saw them' only when it was; a gap
reads as an arrival with no return clause. (d) RECORD, and a brief of its own:
`agenda.once_per_day_per_person` (`agenda.py:468`) has ZERO production callers
(8 matches: its definition and two test files; control `mark_raised(` 5 production
hits); the live same-day gate is the per-item `spent_today` (`:427-451`, called at
`:531`); so personality.md 3.4's guard predicate is written and unread. And one
`agenda_ref` was raised twice today (19:47:41Z and 21:20:26Z; 7 `agenda.raised`
rows, 6 distinct refs, 4 entries in `state.mind.agenda.raised`), plausibly expiry
pruning the entry and a re-mint (30 `agenda.expired` rows today), unverified; both
go to results 219's owed list with their queries.

The 3.6 audit row reads '213 BUILT, NOT YET PUBLISHED' while 213 is live; it moves
at this landing, twice. Two instrument faults recorded: the sub-agent's
`json_extract(json,'$.ref')` guessed path (0 chars on all 7 rows, a rank of 1 for
every one, reading cleanly as 'all seven are the same item'; the writer's key is
`agenda_ref`); and gx10-1's own `SELECT` of a whole `tts_trace` row, which printed
the robot's spoken clause text into its session, a crossing by the rule (project
the columns, never the row), recorded in results 219 in those words.

LANDED ON ORIGIN 2026-10-18 02:29Z (gx10-1; fed7e580, six commits: steps 1, 2, 4a, 4b/c plus a
ruff I001 fix and a module-level-assignment fix caught by `test_row_shapes`' tree-wide
rule, in no step's file list); FULL receipt green through five gates on tree d28edd51
(9,308 passed plus 16 skipped; replay 2 passed; overlay 34; three orders; clock at
three offsets), the THIRD attempt: attempt 1 was the subject split (no PYTHONPATH,
the worktree's tests against the live tree's code, `ImportError` on a name the
branches add; the fifth instance), attempt 2 red on one test. NOT YET LIVE: the gated
restart (the ordered one step 4a shipped) and results 219 follow; the 3.6 audit row
moves with results 219 in one push, the code push having moved none. D1 RULED as
gx10-1 acted: `presence_decision`'s 60 s and `n_present_from`'s 90 s windows stay;
retuning a live gate's score is its own brief with a number, not a rider on 4b's
read bound. A five-line NVRM out-of-memory burst at 00:59:55Z inside test-orders'
third order, Tier A untouched (up 30 h, 200), chased and not filed.

LIVE 2026-10-18 02:32Z (gx10-1): the ordered restart took at 02:28:57Z (brain) and 02:28:59Z
(perception); the store socket answered 1.133 s after the brain on two probes (a
connect and one `get`, never a file test) before perception started; both units
active, `NRestarts=0`; perception wrote 1,861 ledger rows in the first 90 s against 3
in 12.5 minutes during the 19:26Z outage, so the socket sink was chosen. Results 219
and the 3.6 audit row go up in one push after gx10-2's gates221 verdict (due 03:35Z;
the hold covers docs by the night's ruling). Two findings from the restart's own
verification, neither 219's: `object.leave` about 1,000 rows at EVERY restart
(999 at 22:14Z, 1,005 at 19:39Z, each beside one `objects.rehydrated`), a
rehydrate-then-expire storm at process start, pre-existing; and perception's
`ingest_head.fetch` writing a `swallowed_exception` row (`ConnectionRefusedError`)
42.7 times a minute with no backoff while Ryan's head is switched off for the antenna
repair (3,409 rows in 79.8 minutes from 01:11:08Z, half of everything the store took
in that time), harmless to the robot and a brief of its own.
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

DONE 2026-10-18 23:45Z (gx10-1): results 219 (1,096 lines, sha256 e518b474 byte-identical to local) and the 3.6 audit row ('219 IS LIVE'; 213's half a correction) at origin as 181b28b4, by `--push-docs` from a worktree with `PUSH_GATE_REPO` so the live tree stays at fed7e580, the receipted tree it restarted into; the push hit the Dated-line conflict with gx10-2's 221 push and the gate refused rather than crossing it (exit 3), gx10-1's first resolution silently dropped its own 3.6 edit (caught by a `comm -23` deletion check against both sides) and was redone to replace only the conflict lines. Live since 02:28:57Z by the ordered restart; the power cut re-published the same tree at 21:19:30Z.

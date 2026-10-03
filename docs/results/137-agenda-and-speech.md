# Results 137: E1 the agenda and its writers, E2 the proactive submitter and the history label

**Box:** gx10-2 builds; gx10-1 lands. **Brief:**
`docs/tasks/137-agenda-and-proactive-speech.md`. **Plans:** E1, E2; designs 3.5,
3.8, 3.9. **Written:** 2026-10-03, this box's `date -u`. **Raw:** `bench/137/`.

**NOTHING SPEAKS.** `BRAIN_SOCIAL_SPEECH` is off in code, absent from gx10-1's
`brain.env`, and nothing calls the submitter outside its tests: what the robot
would SAY is E3's (L4 words with caps), which is a later brief. E1 and E2 are two
commits with two receipts' worth of reasons and one receipt, because E2 cannot be
bisected away from E1 — it is E1's items it submits.

## 1. Two rulings taken before a line was written

Both were put to the planning session with the facts and ruled as recommended
(2026-10-02, 23:4xZ), and both changed the task:

**(a) "The proposal spool's rows migrate" is withdrawn as written.** The spool is
not dormant storage. It is the inner voice's whole propose/pick/deliver path
(`mind_loop/loop.py:406,627,660,690,879` — `read_spool`, `spool`, `pick`,
`respool_or_consume`), it is `rituals.spool_blocked`'s double-greet guard
(`rituals.py:427`, reading `mind.proposal.ritual`), and
`docs/contracts/store.md:932-938` freezes its three keys as a RULE: "There are at
most three, and that is the rule rather than an implementation detail". Moving
those rows would have changed the knob-off path at the restart that lands this
task, which is not what a knob is for. **0019 copies and deletes nothing.**

**(b) The agenda is `state` rows, not a table.** Every mind faculty persists as one
`state` row of JSON (`intentions.py:79`, `rituals.py:73`) and D1's candidates have
no table at all; a table would put the item list in front of the console and recall
by default, which is the opposite of design 3.9's line. The plan's word "schema" in
`mind/agenda.py` is the item's shape, not a table's.

## 2. E1: the agenda

`mind/src/mind/agenda.py`. Design 3.5's item — subject, target, origin, best
moment, shelf life, optional must-by — with the per-faculty TTLs, best-moment
matching and the two habituation rules. 38 tests.

**AN ITEM IS NOT A CANDIDATE, and the type system says so.** A `Candidate` (D1) is
a want the gate is deciding about now and `__post_init__` refuses a shelf life past
the held queue's 900 s; an item persists for DAYS. `to_candidate` is the one
crossing and it clamps to what remains of the item's own life and then to the
queue's TTL — the clamp is about this attempt, not about the intention, and the
item keeps its longer life in the store.

**No words.** `subject` is the producing faculty's own id, slugged, at most 48
characters. An intention's `do` is a sentence and its `quote` is up to 200
characters of RYAN'S OWN WORDS (`intentions.py:195`); a loom realization is the
robot's own sentence. Both stay in the faculty's row, and the agenda's rows go
under the `social` ledger source, whose rule is kinds, times and counts.

**The value scale is design section 7's** — "an agenda item 4-12 by origin, an
obligation 30". The bounds and the obligation are the design's and are asserted as
bounds; the spread inside [4, 12] is ours and is ordered by whose want it is: a
resident's intention 12, a ritual 9, a carried proposal 7, becoming 6, loom 5,
reverie 4. An obligation is 30 whatever its origin asked, because the design prices
promises rather than faculties.

**The shelf lives are derived, not chosen**: 14 days for an intention
(`intentions.MAX_AGE_DAYS`, the age at which that faculty sweeps it away), one day
for a ritual (its own cooldown is `daily` or `per_return`, so an item outliving the
day would be raised against a cooldown that had reset), one day for the three
nightly faculties, 1,800 s for a carried proposal (the reflective row's own TTL).

**The two habituations.** "An item raised and not taken up is not raised again the
same day" (`ivp:56`) is stored as a **date in `America/Vancouver`**, not a 24-hour
window: the two differ, and the test asserts both directions — 11 hours later is
still the same day and refused, 13 hours later is the next day and allowed. And
"once per day per person" is per `(origin, target)` rather than per item, because
two different first-sight rituals for one person on one day is the double-greet the
rule exists to stop.

### 2a. Two faults the tests found, both real

| # | what | how it showed |
| --- | --- | --- |
| 1 | the item id was `origin:subject`, so one greeting wanted for Ryan and the same greeting wanted for Sam **collapsed to one id** — the second upsert overwrote the first and one of the two people silently stopped being greeted | the per-person test failed on its first run with `ritual:greet` holding Sam's target and Ryan's mark |
| 2 | a ritual's person is `slug(name)` while the social layer's `present` list carries roster keys | the seeded `morning-greeting` trigger says `"person": "ryan"`, and `due()` compares against `["id:Ryan"]` |

**Fault 1's fix** puts the target in the id (`origin:target:subject`, `-` for an
untargeted want, which is a real and different want). Nothing parses it back apart,
so a target containing a colon costs nothing.

**FAULT 2 IS NOT FIXED, IT IS REFUSED AND PINNED.** `rituals.claim` does `person =
slug(name)` over the names it is handed; the social layer uses roster keys
(`id:Ryan`, `anon:<hex>`), which is what 136's gate and every `social` row use.
**There is no resolver between the two anywhere in this repo.** Writing `"id:" +
slug` here would be the invented join this repo has paid for — eleven invented keys,
and the `tr:` suffix join that read 0 of 521. So a ritual's items carry
`target=None` with the slug in `meta`, `claim` keeps the person rule at the raise,
and a test PINS the consequence so nobody reads it as working: **an arrival item
from a ritual is offered to the opening regardless of who arrived.** This is a
named question for the planning session, not a thing this task decided.

### 2b. The five writers, and what becoming's turned up

Each `agenda_items(store, *, now, tz)`, wrapping what the faculty already decides,
with its fixtures built by calling that faculty's own writer.

* **rituals** — confirmed rituals only, which is `selectable`'s own first line
  ("Candidates never fire"), at the ARRIVAL moment. **It offers; it does not
  claim**: `claim` is a transaction that CONSUMES, so calling it to answer "what
  could be raised" would fire the ritual to find out.
* **intentions** — the open ones. A `relational` intention asks for attention, a
  `task` one takes any opening (that faculty's own `stakes` distinction). **No
  intention is an obligation**: `MAX_AGE_DAYS` is a sweep horizon, not a promise to
  the person, and reading it as one would price every open intention at 30.
* **becoming** — last night's digest `intentions`, **the one field of the eight
  that nothing reads.** `digest.py:115-119` declares it `consumed_by ("goals",)`,
  `faculties.py:85` reserves the slot (`"goals": 46`), and no faculty is ever
  registered under it: the only reference outside the package is a test asserting
  that tuple. The field has been written nightly since it was declared with no
  reader — a WRITER with no reader, which is the familiar fault seen from the other
  side, and found by following the reads rather than grepping one file. The agenda
  is its first consumer. Every other digest field already has a route to the gate
  (`questions` and `events` become curiosity rows in `curiosity.integrate`, and so
  rung-2 candidates), so offering those here would be one want arriving twice.
* **loom and reverie** — their live arms, by prefix, through
  `residents.live_arms`, which is the faculty's own answer to "what is still open".
  One shared implementation with reverie's own `Spec`, exactly as `tick` already
  delegates.

**A BEHAVIOUR TO WATCH AT ARMING, named rather than resolved:** the same armed
curiosity reaches the gate **twice** — at rung 2 through `curiosity.candidates()`,
which offers every open curiosity row, and at rung 4 through the agenda. By the
design that is "show interest" and "actually raise it", two different acts at two
rungs that cannot both fire in one episode at one rung (136 D2's one draw per
(person, rung, episode)). Whether it READS that way, or as one want counted twice,
is a question for the arming. The item's `meta` carries the curiosity key so a
reader can join the two routes instead of guessing.

### 2c. Migration 0019, and its dry run

`0019_agenda_from_spool.sql` copies each unexpired spooled proposal in as an item
with `origin` `spool`, **back-dating `created_ts` to `expires_at - 1800`** so the
item expires at the instant the proposal would have. Writing `now` instead would
hand a proposal with 40 s left a fresh half hour — a migration extending a TTL it
was only supposed to carry, which is task 135's restart fault in another costume.

The cutoff is numeric (`json_extract` returns a REAL, compared against `CAST
(strftime('%s','now') AS REAL)`): an epoch against a TEXT column returns EVERY row
and an ISO string against an epoch returns none. `ON CONFLICT DO NOTHING`, because
a row that exists is newer than the migration.

`bench/137/dry_run_0019.py`, **run by its author against a built store before being
published**: it removes BOTH bookkeeping markers — `schema_migrations`' row and
`state.schema_version` — because a dry run that leaves the first is a dry run of
nothing (task 111 D.1: the runner correctly does nothing and the check reports
success over the un-migrated table). Its verdict on a store holding three
proposals, one with 59.9 s left, one with 899.9 s and one already expired:

```
VERDICT: PASSED -- 2 carried, 2 item(s) written, spool untouched=True
  spool:-:p1a0fef4ca2d why=share-thought expires in 59.9s (the proposal had 59.9s) -> carried
  spool:-:p1a0ff0f570d why=ritual-beat   expires in 899.9s (the proposal had 899.9s) -> carried
```

It reports the spool's rows by id, shape and remaining seconds and the
**length** of each proposal's text, never the text.

## 3. E2: the proactive submitter, and the two labels

`brain/src/brain/social/submit.py`. 27 tests.

**THE FOUR PRE-CHECKS, each driven as a SHUT/OPEN pair through the entry point**
(not by calling the predicate — a check tested in isolation says nothing about the
composition it sits in):

| check | SHUT when | why |
| --- | --- | --- |
| `resting` | `rest_factor < 1.0`, i.e. any depth | the gain clamps at any depth (26.2, 33, D2's clamp); there is no shallow doze in which the robot initiates |
| `speaking` | `hold.held()` | **`held()` IS TRUE WHEN SHUT.** The name reads like a permission and is a refusal — `if hold.held(): speak` would have made the robot talk over itself exactly when a voice turn was in flight |
| `run_in_flight` | a run on `reachy` whose LATEST state is non-terminal | `runs` holds one row per TRANSITION, so a count of non-terminal rows would mute the robot permanently after its first turn |
| `tts_down` | the injected probe is false, raises, or is absent | a remark the robot cannot say is worse than silence: the run burns a Tier A call, writes a turn Ryan never hears, and leaves a reply hanging |

Three details with reasons: the TTS probe is called **last and only when every
other door is open**, because it is a request on the voice box (asserted by counting
the calls while another door is shut); an unreadable hold and an unreadable `runs`
read both **fail closed**, because the cost of being wrong is the robot talking over
Ryan; and **no probe at all is not a pass**, which is the mirror of the same rule.

**`state.mute` IS NOT A PRE-CHECK — a deviation from the plan's list, ruled.** Plan
E2 says "before submitting: `state.mute` false". RYAN-DECISIONS 27 says "muting
should not silence speech": mute means stop LISTENING only, and D2 already carries
mute as the 1800 s post-unmute DAMPER on the gate's drive, which is the
quieter-not-silent reading. A second check here would be the veto he ruled against.
The test MUTES the store, watches the remark go, and asserts no mute name appears
among the refusals, so a future edit that adds one fails there.

**The call is ambient and therefore abortable with nothing to register.** The
gateway's ambient registry keys on `tier == "a"` and `priority >= AMBIENT_PRIORITY`
— "a consumer written next week is abortable without registering anywhere"
(`gateway.py:666`) — so `wire_priority=AMBIENT_PRIORITY` IS the registration, and a
voice turn cancels the remark before its first token. Its ADMISSION priority is the
trigger's 20: below a person at 100 and below the inner voice's own proposal at 40.

**Every attempt leaves one `social.submit` row**, delivered or not, with the door
that was shut and the directive's LENGTH. The acceptance criterion is that every
undelivered remark carries a reason, and "it did not speak" is not a measurement
while "`tts_down` 14 times today" is. `delivered` is about ADMISSION, not about
speech: whether the robot spoke is the run's terminal, which E3 awaits.

### 3a. The two render sites, and why they are the point

A `turns` row with `role='user'` and `source='social'` is the robot's own impulse
standing where a person's turn goes. `role` cannot change without breaking the
user/assistant pairing every history reader is built on, so `source` is the only
column that can say the row is not a person's — and **both readers label a
`role='user'` row as Ryan by default**:

* `context/history.py`'s `_entry` fell through to the speaker or `USER_LABEL`;
* `mind_loop/deliver.py`'s `grounding_block` had `who = "Ryan" if role == "user"`
  **hardcoded**, and had no test of its own before this task.

Without the branches, the model is handed the robot's own stage direction as
something Ryan said — and answers it; and the inner voice reasons about his evening
from a sentence he never spoke. Both now render it under the ROBOT's label with a
short fixed marker in place of the directive (the directive is ~200 characters and
would otherwise sit in the history of every remark for the rest of the session, at
`HISTORY_TURN_CHARS` each). Both tests seed the row **through the engine's own
writer**, and each has a control asserting ordinary turns are unchanged.

The source is decided in ONE place, `engine._turn_source`, and it comes from the
TRIGGER rather than from `via`: `via` names the channel a person arrived on, and on
a remark nobody arrived. `trigger="proactive"` was free — the priority table has
reserved the slot since task 11 and a grep finds only `note_held("proactive")`, a
hold counter's label — so no existing producer's rows are relabelled.

### 3b. MIGRATION 0020, WHICH THE BRIEF DID NOT NAME

**`turns.source` is CHECK-constrained and the column refused the value.** The brief
named the engine line that writes `source='social'`; the constraint is what made
that a two-part change, and it was found by a test getting `sqlite3.IntegrityError:
CHECK constraint failed: source IS NULL OR source IN ('voice', 'web', 'overheard')`
rather than by reading the schema first. The live tuple was three values, not the
two the plan names: `overheard` has been there since 0001.

`0020_turns_source_social.sql` widens it to four on 0002's method for this same
table (SQLite cannot widen a CHECK in place), with `schema.sql` updated to match and
the file idempotent on a fresh database, as 0002 established.

**WHAT A COPY OF 0002 WOULD HAVE SILENTLY DESTROYED, and this is the step that
matters most.** Since 0002 the table has gained FOUR columns and TWO indexes:
`speech_outcome`, `spoken_ms`, `chunks` (0009), `source_proposal_run` (0010),
`turns_speech` and `turns_proposal`. A rebuild that copied 0002's eleven columns
would have destroyed every speech outcome and every proposal attribution in the
store and left two indexes missing, with nothing failing at the time. The test
drives it on a database that HAS such a row and asserts the values back, not only
the shape.

**Its cost on the live store** is a full copy of `turns` — the table holding every
turn's text — plus an FTS5 rebuild, in one transaction with the brain stopped. It is
to be measured on a COPY taken with `VACUUM INTO` before the landing restart
(0008's and 0018's practice; never sqlite3's `.backup`, which restarts whenever the
source is written). At go-live it costs nothing: RYAN-DECISIONS 23 and 25 wipe
"Conversation + Mind + Faces + Names", and the conversation is this table.

### 3c. The knob

`BRAIN_SOCIAL_SPEECH`, `_on` (allowlist: only 1/true/yes/on, so a typo leaves it
off), off by default and absent from gx10-1's `brain.env`. It is **separate from the
three social knobs above it on purpose**: it is the first in the family that can
make the robot SPEAK, and arming the scene, the moment or the answerer must never
arm speech as a side effect. Unlike `social_answer` it is not refused at start-up
when `social_moment` is off, because the submitter takes its readings as ARGUMENTS
rather than reading the moment itself — the knob alone is not a knob with nothing
behind it, it is a door nothing is yet knocking on.

## 4. A version literal that went red in a file this task does not touch

`tests/contract/test_store_social_source.py:86` asserted `store.schema_version ==
18`. Opening a v17 database runs EVERY later migration, so 0019 turned it red
(`assert 19 == 18`) — the "version in four places" family. It now derives the
newest from the migrations directory. **And then I made the same mistake myself**
an hour later: my own 0019 test pinned `== 19` and 0020 reddened it, in the file
whose comment had just explained why not to. Both now derive, and the second one
says so.

## 5. Untested rules, named as untested

* ~~Nothing calls `agenda.collect`.~~ **Resolved in this task** by the ruling of
  2026-10-03: `mind_agenda` is registered behind `BRAIN_SOCIAL_SPEECH`, every
  600 s, and section 7 below has it. The reason given for not shipping dead
  storage is the one this task found: becoming's `intentions` field, written
  nightly for weeks with no reader.
* **No agenda item has ever reached the gate.** `to_candidate` produces a rung-4
  candidate, and rung 4 is not built: 136 D2 refuses it with `rung_not_built`,
  which is the designed behaviour and is what a census will show until E3.
* **No faculty produces an obligation.** `must_by` is exercised only by tests;
  none of the five writers has a deadline field, and reading a sweep horizon as one
  would price every open intention at 30.
* **The submitter has never submitted anything to a real engine.** Every test uses
  a stand-in carrying `submit`'s whole contract; what the robot would SAY is E3's.
* **The ritual person mismatch** (section 2a, fault 2) is pinned, not fixed.
* **Nothing has run with `BRAIN_SOCIAL_SPEECH` on**, so these are this box's tests
  only.

## 6. Owed at the arming, on gx10-1

The brief's measures are gx10-1's at the arming and are not in this file:

* a **`/metrics` snapshot stored before the landing restart** — a cumulative
  counter has no window without a boundary snapshot, and without it no per-request
  figure is reportable afterwards (task 88's lesson);
* the **directive's prefix cost**, read from `prompt_tokens_cached` before and
  after;
* **remarks per day**, **replies per remark**, and the **TTFT of Ryan's turns that
  collide with a remark** (results 106's collision instrument);
* **0020's cost measured on a `VACUUM INTO` copy** before the restart that applies
  it, unless the wipe has already emptied `turns`.

Acceptance, restated so the arming can check it: zero history lines rendering a
social row as his; every undelivered remark carrying a reason; the collision TTFT
reported.

## 7. The agenda's job, and the clock gate that went red first

**`mind_agenda`, every 600 s, registered only when `BRAIN_SOCIAL_SPEECH` is on**
(ruled 2026-10-03). `MindLoop.knob_jobs()` is the mirror of 136's
`superseded_jobs()` — that one withholds jobs when a knob is on, this one adds one
— and both read a DECLARED `MindConfig` field rather than a `getattr` default,
which would read False for ever if the field were renamed.

**Why behind the SPEECH knob and not its own.** An agenda item's only consumer is a
rung-4 raise, which is speech. Collecting items on a box that cannot speak would
fill a list nobody reads, which is exactly the fault section 2b reports finding in
becoming's `intentions` field. One knob: with it off the agenda is empty rather
than stale.

**600 s, derived.** The shortest shelf life on the agenda is a carried proposal's
1,800 s, so every item is seen at least twice before it can expire, and nothing
here is urgent — an item is a thing to raise when a moment comes. The job is five
`state` reads and one write, with no model call in it.

Four tests: the knob-OFF arm registering the same 21 jobs it has registered since
136 with `mind_agenda` nowhere; the ON arm at 22, asserted as the DIFFERENCE
between the arms and checked on the scheduler rather than on the returned list; the
two knobs proven INDEPENDENT (arming speech must not withhold the router, arming
the moment must not start collecting an agenda nothing can raise); and the handler
DRIVEN, because a registered job whose handler nobody calls is the
reader-with-no-writer fault from the other side. The handler is idempotent across
fires, so a job every 600 s does not grow the agenda.

**One existing assertion had to say what it meant.**
`test_the_job_table_is_the_rules_cadences` asserted `set(loop.handlers()) ==
set(JOB_SPECS)` under the comment "every one of them has a handler" — true while
every job was unconditional. Widening it to a subset would have stopped it noticing
a spec with no handler, so it now asserts the subset AND names the extras as
exactly the knob-gated jobs: the check stays exact.

## 8. The gates: three receipts, one pushed

**Raw: `bench/137/gates137*.txt`, all three, including the red one and the voided
one** -- a receipt that was taken and discarded is part of what happened, and these
two are the evidence behind sections 7a and 8a.

| run | tree | verdict |
| --- | --- | --- |
| `gates137` | `4faef7f7` | **RED** on test-clock (exit 2): six anchored FAILED where five are expected, the sixth mine. Section 7a. |
| `gates137b` | `2904766d` | **GREEN on all four**, and VOID for the push: 14 code paths landed from gx10-1 while it ran. Section 8a. |
| `gates137c` | `2ea553ca` | **the pushed receipt**, below. |

The pushed one, one transient `--user` unit on a still tree at `bc3b8ca6`, tree
`2ea553cab90379a3761d0ecd34ce4e289af84282`, 0 dirty lines before and after, cgroup outside the terminal scope, and a
box census of zero pytest processes at the start:

```
GATE lint exit 0  2026-10-03T02:07:48Z -> 2026-10-03T02:07:50Z
GATE test exit 0  2026-10-03T02:07:50Z -> 2026-10-03T02:14:25Z
GATE test-orders exit 0  2026-10-03T02:14:25Z -> 2026-10-03T02:34:02Z
GATE test-clock exit 0  2026-10-03T02:34:02Z -> 2026-10-03T02:53:44Z
```

Counts: 7420 passed, 23 skipped, 2 deselected, 1 xfailed, 185 warnings in 391.62s (0:06:31). **7420 passed against
run 2's 7387 is +33**, which is gx10-1's twelve-file commit `91215387` bringing its
own tests; my own contribution to the count is identical across all three receipts,
which is the reconciliation that says the rebase changed nothing of mine.

**The skip set, named, because a receipt quoted across boxes carries it:** the
replay gate reads **3 skipped, 0 passed** on this box -- the two recordings
`34-c3-enter-dwell-leave` and `34-c3-one-person`, which live only in gx10-1's
`~/bench-archive/31/` under the 5 MB rule, and the SEV detector's cv2 overlay test.
**This task touches no perception code**, so nothing here is landed by the box that
cannot run that gate.

**`anchored-FAILED 3` on the test-clock log is that log's EXPECTED state**, not its
verdict: the Makefile echoes the artefact line once per offset, and the verdict is
`tools/pytest_clock_shift.py --check`'s own line, which read "OK: the 5 known
artefacts and nothing else" at each of +30, +180 and +400.

### 8a. The live-lock, measured rather than remembered

Origin moved during every receipt tonight. Run 1 died red on my own fault; **runs 2
and 3 were each overtaken by code arriving from gx10-1 while they ran** -- 4 paths
under run 2, 14 under run 3 -- and each time the rebase voided a green chain, since
the union's receipt must precede the push and a rebase that changed a code path
restarts it. Three receipts is about 2 h 15 m of box time, which is the same figure
CLAUDE.md already records for this exact situation.

It was broken by asking the planning session for the ONE-OFF it is the right session
to order: both boxes hold their pushes until 137 is on origin, which is the shape
of the outage/restart ordering rule ("an explicit after-<box>'s-message in BOTH
briefs, never two separate after-your-own-step instructions"). A standing hold was
not proposed and should not be: the repo's own reason is that a rule depending on
two sessions remembering to wait is the weakest kind. What is worth keeping is the
measurement -- a worker whose receipt is overtaken twice should ask for the hold
rather than start a fourth chain.

### 7a. THE CLOCK GATE WENT RED, AND THE SIXTH FAILURE WAS MINE

The first receipt on `9cbed08b` read lint 0, test 0 (**7373 passed**), test-orders
0 (three seeds, each 7373) and **test-clock exit 2 — one finding at every one of
+30, +180 and +400.** Six anchored `FAILED` lines where the expected state is five:
the five known artefacts (three console thumbnail reads, the frame snapshot's
mtime, the SEV keyframe) plus

```
FAILED tests/contract/test_store_agenda_from_spool.py::test_0019_SKIPS_an_expired_proposal_and_an_empty_slot
```

**It is a clock-DOMAIN crossing in my own fixture, and the gate's "CALENDAR
FINDING" label was not the diagnosis.** The gate's wording is what it says about
any red it did not expect; the attribution is checked against the unshifted run,
and `make test` on the same tree was green, so the failure really was
clock-sensitive. The mechanism: the test stamped its spool rows with `time.time()`,
which `pytest_clock_shift` moves, while migration 0019's cutoff is
`CAST(strftime('%s','now') AS REAL)` **inside a `.sql` file, which takes no
parameters and reads the REAL clock**. Under +30 days the "expired" proposal was
stamped a month into Python's future, SQLite compared it against the real now, and
the migration CARRIED the row the test exists to watch it skip.

That is the shape CLAUDE.md names — an instrument placed inside the boundary it is
meant to observe across, the same fault as the two gaze rigs that ticked the body
on the real clock while their frames carried injected stamps. **The fix is not an
`ARTEFACTS` entry.** An artefact entry would have hidden it, and the gate's own rule
is that a stale artefact list is how a real regression hides inside an expected
failure. The fixtures now read `_sqlite_now(store._conn)` — the clock the SUBJECT
reads — so all eleven tests in that file are shift-INDEPENDENT, verified at +30,
+180, +400 and unshifted.

Worth stating as a property of the migration rather than of the test: **0019's
cutoff cannot be injected by anybody.** A `.sql` migration has no parameters, so
the only way for any caller or test to agree with it is to read the same clock it
reads. That is why `bench/137/dry_run_0019.py` takes its own `now` from
`time.time()` and compares RELATIVE remaining life — it runs unshifted, against a
real database, where the two clocks agree.

## 9. E1.1: the slug-to-roster-key resolver

The gap section 2a reported and PINNED is closed. `mind/people.py` gains the lookup,
`rituals.agenda_items` uses it, and **the pinned test is flipped**: an arrival item
is now offered only when the person it is about is present.

### 9a. Why `"id:" + slug` was never the mapping

Two vocabularies, and the reason they cannot be bridged by string arithmetic:

* this package's is `slug(name)` — `rituals.claim` does `person = slug(name)` over
  the names it is handed, and its seeds say `"person": "ryan"`;
* the social layer's is the ROSTER KEY, and perception's own writer defines it as
  `id:<name>` else `anon:<pid>` else `tr:<track_id>`
  (`perception/people.py:378`, `entity_key`; the `entities` schema comment states
  the same independently).

**The key carries the label AS WRITTEN and the slug is lowercased with its
punctuation stripped**, so `"id:" + slug("Ryan")` is `id:ryan` against a row keyed
`id:Ryan` — wrong on the HAPPY path, before the ambiguous cases are even reached.
The mapping is the `entities` table and nothing else, which is where `enrolled`
already reads the same identity signal, so the lookup lives beside it.

### 9b. `roster_key_for` — three outcomes, two of them refusals with distinct names

`people.roster_keys_for(store, name)` returns EVERY key whose person row carries
that name, because the honest answer is sometimes two; `roster_key_for` narrows it
to `(key, why)`:

| outcome | `why` | meaning |
| --- | --- | --- |
| one key | `""` | the ordinary case |
| none | `no_roster_key` | nobody enrolled under that name — **not** the same as a ritual about nobody |
| two or more | `ambiguous_roster_key` | a rekey in flight, or a household sharing a name. **Picking one is the invented join**; "the robot does not know which of you is meant" is the honest act |

Three forms are refused as a name match, each for a reason in the code: a row with
**no label** has no name, and matching it through `slug(key)` — which would give
`"anon ff44aa"` — is matching a KEY against a NAME, the invented join in miniature
inside the function written to refuse it; a **`tr:` key** is a track, excluded here
rather than relied upon to be absent, because a guard on one path is where the other
path's bypass goes to die (the 90 `tr:` rows that reached the table through
`_departed_rows`); and a **tombstoned** name is refused, because `forgotten` is this
package's "do not build a relationship with this person" and a ritual aimed at them
would be exactly that.

### 9c. What the ritual's item carries now

`target` when exactly one key resolves. Otherwise `None` **with the reason in
`meta["target_unresolved"]`** — because an item that silently lost its person is
indistinguishable from one that never had one, which is the state the pinned test
existed to stop anybody reading as working.

**`person: "any"` is not a lookup and carries NO reason.** A ritual for whoever
turns up is not a ritual about somebody called "any": it is unaimed, not unresolved,
and a census has to count those apart. The two seeds now behave differently from one
roster — `morning-greeting` (`"person": "ryan"`) resolves to `id:Ryan`, and
`welcome-back` (`"person": "any"`) stays unaimed and reports no failure.

### 9d. The fixtures, and a helper that had been writing a key perception never writes

Every roster key in these tests is built by **calling `entity_key` on a real
`Track`**, not typed — a hand-written stub of a writer's type is how one added field
broke seven test files at once (task 112 C.13), and here a stub would hide the exact
vocabulary under test. The untidy fixtures the brief asked for are all driven: a
name with two keys, a name with none, an `anon:` row with no label, plus a `tr:`
key, a tombstoned name, an empty name and an unreadable roster.

**And `test_mind_people.py`'s own `enrol()` helper was writing `person:<name>`, a
form perception has never written.** It survived because every reader in that file
goes through `slug(label or key)` and sees `"ryan"` either way: **an invented key
form is invisible until something RETURNS the key**, and `roster_key_for` is the
first thing that does. The helper is rebuilt on the writer in the same commit, and
all 46 tests in that file pass unchanged either way — which is the evidence that the
old form was inert for its existing readers rather than an argument that it was fine.

### 9d-i. E1.1's receipt

`gates137e11`, 03:51:34Z to 04:37:40Z, still tree at `68d9003f`, tree
`621582be4625f9f04a8dcb7ca60ff8d47ba808e0`, all four exit 0: **7493 passed**, 23
skipped, 2 deselected, 1 xfailed; test-orders three seeds each 7493; test-clock the
5 known artefacts at +30/+180/+400. Raw: `bench/137/gates137e11-E1.1-receipt.txt`.
The replay gate's 3 skipped, 0 passed on this box is unchanged and named in
section 8. Pushed 04:38Z: `08c2d66a` (E1.1) and `68d9003f` (the rung-cost
correction), both verified by `merge-base --is-ancestor` after the push.

### 9e. Knob-off behaviour unchanged, checked rather than asserted

`agenda_items` is reached only through `agenda.collect` (its `getattr` at
`agenda.py:517`), and `collect`'s only caller is `tick_agenda`, which is registered
only when `BRAIN_SOCIAL_SPEECH` is on. So **the resolver runs on no knob-off path**
and adds no `entities` query to any box today. Established by grepping every caller
of both functions, not by reasoning about intent.

**Still untested on the robot:** nothing has run with the knob on, so the
first-sight ritual's targeting is exercised by these tests only. What the arming
adds is the one thing a test cannot: whether the roster actually holds `id:Ryan`
when the morning greeting wants it, and how often `no_roster_key` is the answer in
the first week. Both are countable from the item rows the collect writes.

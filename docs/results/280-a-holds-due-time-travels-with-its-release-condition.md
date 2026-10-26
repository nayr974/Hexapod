# 280: a hold's due time travels with its release condition

Brief: `docs/tasks/280-a-holds-due-time-travels-with-its-release-condition.md`
(seven steps, as amended eight times on 2026-10-25). Box: gx10-1.
Serves `docs/architecture/personality.md` section 14 (the record's gates).

no-row-moved: every change here is tooling -- the inter-box hold protocol's
printed lines, the receipt's gates, the record gate and the clock gate. No
faculty, output, expression or console surface of the robot moved, so no audit
row of `personality.md` moves with this landing and none should.

That header field is not decoration: it is **step 6's own mechanism, used on
the first file that could use it**. Before this landing the same statement in
prose, anywhere in the body, exempted the whole file from the audit-date clause.

Every figure below is marked `measured here` (this box, this worktree,
2026-10-26), `read from a log`, or `relayed`. The worktree is
`/home/ryan/b280/wt`, detached at `2244125e` (origin/main when this started);
`brain`, `perception`, `mind` and `body` were asserted to import from inside it
before any run (`__file__` printed, all four under `/home/ryan/b280/wt/`).

---

## 0. What the brief asked for, and the one premise that did not resolve

Seven steps. Steps 1, 2, 5, 6 and 7 are built with tests; step 4 is the
citation sweep; step 3 is this file.

**THE BRIEF'S STEP 4 CITES A TABLE THAT IS NOT ON ORIGIN.** The amendment of
2026-10-25 07:30Z says "19 of 21 `tick.py:`/`ingest_head.py:` line citations in
live code were stale on origin before 274; 274 re-aimed 7 and left 12 in a table
in results 274 with resolved targets". Measured here against
`origin/main:docs/results/274-...md`: the only citation table in that file is
section 0a.14, and it is about **`window_receipt.sh`** (thirteen rows), not
about `tick.py`/`ingest_head.py`; the file's section 6, "The routed items", is
`PENDING` and carries no table at all. `git grep` over that file finds four
`tick.py:`/`ingest_head.py:` mentions, none of them a table of resolved targets.

So step 4's input did not exist and the step was done the only sound way: **the
census was re-derived here, with its command and its denominator**, and the
sweep was done over that population rather than over a count. Section 4 below.
This is the brief's own fault family -- a citation to our own results is as
checkable as one to source -- found in the brief about stale citations.

---

## 1. The hold line carries its release condition (step 1)

**THE READING THIS CLOSES, relayed from the brief:** gx10-2's gates277
announcement said due 21:35:03Z and the hold stood eleven minutes, because a
green receipt releases on its own push and the ceiling is reached only by an
author who took a receipt and never pushed. A peer reading `--takes` empty 31
minutes later inferred the hold had never been taken -- wrong, and wrong in the
direction that accuses a peer.

### 1.1 One owner for the wording

`tools/push_gate.sh` gains `release_clause()` and `green_tiebreak()`. Both boxes
run this file, so "one place both boxes' scripts read" is a function here, and
`tools/arm_watcher.sh` reaches it through a new verb rather than spelling the
sentence a second time (a name two components both spell will be spelled two
ways).

The clause, printed (measured here):

    receipt running on tree 99d3384e, due 2026-10-26T03:48:44Z (released on
    this box's push, or at 2026-10-26T03:48:44Z if none), OWNS gx10-1: Tier A,
    the store, the Pi link
    if both green: the push that unblocks held work goes first, the other
    re-receipts on the union

**THE SUBJECT IS A PARAMETER AND THE SENTENCE IS NOT.** The announcement is in
the arming box's voice ("this box's") and the recorded hold is in the reader's
("the holding box's"). One `printf`, two subjects: a reader of the record must
not be told that their own push releases a hold they did not take. The same
split already exists one function down, where `owns_render` says "they own" to
the recorder and "owns" to the announcer.

Read by four printers, all driven in tests: `--hold-line` (the announcement),
`hold_write` (`HOLD RECORDED`), `hold_show` (`HOLD`), and the route refusal --
which is the line a reader quotes, and which also carries the tiebreak.

### 1.2 `--hold-line`, and why it carries no mode

`push_gate.sh --hold-line "<tree> <due ISO> [<owns>...]"`. It takes no mode
field: the mode is the classifier's and an announcement names none before
arming (ruled 2026-10-23, `docs/CURRENT.md`'s receipts section). `--hold-from`
still wants one, because the recording box records what it was told once the
receipt prints its `######## MODE` line, so the printed record command carries
the mode as a visible placeholder rather than a guess -- a figure nothing
verified is the thing this protocol keeps paying for.

### 1.3 The arm prints the line, not just the number in it

`arm_watcher.sh` has printed the unit deadline with `<-- QUOTE THIS as the due
time` since 273, and the operator then wrote the sentence around it by hand.
That is exactly why gates277's announcement had a due time and no release
condition: **the condition was in nobody's file.** The arm now calls
`push_gate.sh --hold-line` with the tree id and that deadline.

**THE TREE ID, NOT THE COMMIT.** `--take-window` is handed `$TREE_HEAD`, a
commit, because that is what a ref points at; the announcement names the TREE,
because that is what `--push` and `--hold-from` take and what
`window_receipt.sh` logs as `######## TREE`. `TREE_ID` is read in the same call
as the HEAD it belongs to (`git rev-parse HEAD^{tree}`) and left EMPTY rather
than defaulted when unreadable. `tests/test_arm_watcher.py::
test_280_THE_ARM_ASKS_THE_ONE_OWNER_FOR_THE_HOLD_LINE` asserts the CALL (the
gate is that file's stub, so a text assertion would be about the stub) and
asserts the two 40-hex fields are DIFFERENT, because a commit handed where a
tree belongs has the same shape and nothing else would notice.

---

## 2. An empty `--takes` says which of the three (step 2)

**ONE OBSERVATION, THREE CAUSES.** An empty `git ls-remote origin
'refs/push-take/*'` is consistent with (a) a window released on its own push,
(b) a window that reached its ceiling, (c) a window never taken. The ref is
GONE in all three, so the discriminator cannot come from origin: it comes from
what the reading box SAW while the ref existed.

### 2.1 The journal, and why it is the denominator

Three files under `$PUSH_HOLD_DIR` (default `~/.local/state/hexapod/`, outside
the worktree, which the gate already refuses to violate):

| file | what it holds |
| --- | --- |
| `push-takes-seen` | transitions only: `<stamp> SEEN\|GONE <kind> <ref> <expiry> <sha>` |
| `push-takes-last` | the previous read's ref set, for the diff |
| `push-takes-reads` | `<first read> <last read> <count>` |

Written by EVERY read of origin's take refs -- `--takes` and every push route's
`assert_no_take` -- so a box that pushes is also a box that is watching.

**THE READ COUNTER IS IN ITS OWN FILE AND THAT IS NOT TIDINESS.** A `READ` line
per read inside the bounded journal would evict the sightings the bound exists
to keep, so after a few hundred pushes the file would have lost exactly the
evidence the verdict needs. The journal is trimmed to its newest 200 lines.

### 2.2 The three verdicts, and what each one rests on

| last transition for that box | verdict |
| --- | --- |
| a `DONE+` ref GONE before its own expiry | **RELEASED ON ITS OWN PUSH** -- a done-ref exists only after a green receipt, and only the push it is held for crosses it (`release_crossed_window`, after `verify_at_origin`) |
| a `DONE+` ref GONE at or past its expiry | **GREEN AND NEVER PUSHED** -- the hold expired with no push crossing it |
| a `WINDOW` ref GONE at or past its expiry | **EXPIRED AT ITS CEILING** -- the `--end` release on a window that ran out of time |
| a `WINDOW` ref GONE early, no done-ref seen | **ENDED BEFORE ITS CEILING AND NO DONE-REF WAS SEEN** -- a void, a kill or a red receipt, with the caveat in 2.6 |
| nothing in the journal | **NO TAKE REF RECORDED**, with the read count and the window those reads cover |

The last line is the one that matters most and it is the one a bare empty
listing got wrong: it is a statement about THIS BOX'S READS, never about the
other box's receipt, and it says so -- "the empty listing above is NOT evidence
that a window was never taken. It is ABSENT, not zero." A window that opened
and closed entirely between two reads is invisible here, and the line says that
too.

### 2.3 The split that keeps the verdict out of the parser

`takes_live` was the listing AND the `--takes` entry point. `assert_no_take`
consumes it through `< <(takes_live)` and its loop **deletes any ref whose
first field is not `LIVE`** -- so a verdict sentence on that stdout would be
read as a ref row and handed to `git push --delete`. The computation is now
`takes_listing`, the journal is a file, and the verdict belongs to
`takes_report`, which only `--takes` calls. `tests/test_push_gate.py::
test_280_THE_VERDICT_NEVER_REACHES_THE_PARSER_THAT_DELETES_REFS` drives a
refusal with another box's live window and asserts the ref SURVIVES.

One `ls-remote` per call: the listing is stashed, never recomputed for the
verdict, so the verdict cannot be about a listing the reader did not see.

### 2.4 The pre-fix control, and the three driven causes

`tests/test_push_gate.py::test_280_AN_EMPTY_TAKES_TELLS_RELEASED_FROM_EXPIRED_
FROM_NEVER_TAKEN` drives all three against a local bare remote, each with its
own hold directory (a shared one would let the previous arm answer this arm's
question). The pre-fix script is a copy with the dispatch reverse-applied
(`--takes) takes_report` -> `takes_live`), and it prints **zero bytes for all
three causes** -- asserted `["", "", ""]`, so the arm is measuring the fix and
not the fixture. Post-fix the three outputs are asserted to be three DIFFERENT
strings, not merely non-empty: three sentences that all said "something
happened" would be the same defect with more words.

### 1.4 The tiebreak keys on two GREEN receipts, and tonight's case was two OPEN windows

**MEASURED WHILE 280'S OWN RECEIPT RAN** (03:56:16Z,
`git ls-remote origin 'refs/push-take/*'`):

    c45506569e0835ecd7bbeb9a36d1ea41e5a2dd65  refs/push-take/receipt-gx10-1-1792992980
    9a9c6f4f260cd1b061ccae52f8845f9fce84ccb7  refs/push-take/receipt-gx10-2-1792993006

Two receipts holding each other, on the night 280 landed the sentence about it.
And the sentence did NOT print, correctly: the amendment's clause is
"**if both green**", so `--takes` counts DONE-refs and prints the tiebreak
beside two of them. These were two RUNNING windows, neither green yet, so
`dones` was 0 and no tiebreak line fired.

**THE RESOLUTION CAME FROM THE QUEUE AND A MESSAGE, NOT FROM THE PRINTED LINE.**
gx10-2 ceded the order in words -- relayed to this agent, not measured here:
"280 pushes first per your ordering and gx10-2 re-receipts on the union if the
ancestor test fails" -- which is exactly the resolution the hold line now
carries, arrived at by hand because the printed form had no subject yet.

Recorded rather than fixed: widening the line to two OPEN windows would make it
print on every ordinary concurrent pair, where there is nothing yet to resolve
(either receipt may still go red). The gap is that a box deciding order between
two OPEN windows has only `docs/CURRENT.md`'s queue to read, and the queue is
not in the hold line. One line of evidence for the next brief that wants it.

### 2.8 Two boxes in one journal, and a box name that contains a dash

The verdict reads the last transition PER BOX, so it splits a ref name into box
and expiry -- and `gx10-1` contains a dash, so any split on `-` files the
verdict under a box that does not exist. The expiry comes off the tail first
(it is the trailing segment, which is 240's whole mechanism), then the infix,
done-first (`receipt-done-...` matches `receipt-*` too).

Driven with a planted two-box journal (`tests/test_push_gate.py::
test_280_THE_VERDICT_IS_PER_BOX_AND_A_BOX_NAME_CONTAINS_A_DASH`): gx10-2's
expired window and gx10-1's released done-ref come back under their own names,
each with its OWN ref and sha, and the arm asserts no `gx10` survives outside
the two full names. The read count in that line is the journal's 7 PLUS THIS
READ -- `takes_note` runs before the verdict -- which the arm pins at 8 rather
than leaving it to be rediscovered as an off-by-one.

### 2.9 A positive control, and an imprecision in my own wording

At 06:00:49Z, both windows gone and origin's take refs EMPTY (measured here),
the verdict read RELEASED ON ITS OWN PUSH **for both boxes**, each with its ref,
its sha and its stamps. One of the two is a POSITIVE CONTROL rather than a
reading: gx10-1's done-ref was released by MY OWN push at 05:08:2xZ, which the
gate printed at the time (`WINDOW RELEASED refs/push-take/receipt-done-gx10-1-
1792992980`), so the instrument's verdict is checkable against ground truth
this box already held -- and it agrees.

**AND THE CHECK FOUND A FAULT IN MY OWN LINE.** It reads "the hold ... was
deleted at 2026-10-26T05:25:06Z", and 05:25:06Z is when this box FIRST READ the
absence, not when the ref was deleted: the true deletion was 05:08:2xZ, 17
minutes earlier. The stamp is an observation presented as the event -- the
family this whole brief is about, in a sentence written for it. The cure is one
word, "absent by" instead of "deleted at", plus the previous read's stamp as the
lower bound; it is NOT applied here because this landing's receipt is spent and
the fix belongs in the next brief that opens `push_gate.sh`. The verdict's
DIRECTION is unaffected: gone before its own expiry still means a push released
it, whenever inside that interval it happened.

Found while reading the new code against a real cross-box window (2.7), not by
a test. A green receipt re-stamps its window to `receipt-done-<box>-<expiry>`
and then deletes THAT ref on its own push. **If both of those fell between two
of this box's reads**, the window is simply gone before its expiry and reads
exactly like a void. So the `ENDED BEFORE ITS CEILING` line carries that caveat
and the read count that bounds it, and its wording was changed from "AND NEVER
WENT GREEN" (a claim about the other box) to "AND NO DONE-REF WAS SEEN" (a
claim about this box's reads).

The other three verdicts cannot be produced that way, which is why the caveat
is on this line only: a done-ref SEEN AT ALL proves the receipt went green, and
a window gone at or past its own expiry cannot have been re-stamped before it
(a re-stamp holds to `max(ceiling, done + grace)`, never less).

### 2.5 The live reading, 2026-10-26T02:35:27Z

Measured here, as the brief's release signal:
`git ls-remote origin 'refs/push-take/*'` returned **zero refs, exit 0**, so
`refs/push-take/receipt-gx10-2-1792987241` was ABSENT and gx10-2's hold was
released. The coordinator's message that the ref had been PRESENT at launch is
what makes that empty read a transition rather than a blind one -- which is
this whole step in one sentence, and the new verdict block prints exactly that
caveat when its journal is empty (it was: the journal is new code, this box had
read origin once).

### 2.7 And the journal's first real entry is a cross-box window

At 03:08:06Z a SECOND hold was on origin (gates284a, relayed; measured here as
`refs/push-take/receipt-gx10-2-1792990128` at sha `dfe9c009`, expiry
2026-10-26T04:48:48Z -- which is the announced due time 04:46:48Z plus 273's
120 s ref margin, so the ref and the message agree about the unit). Running the
new `--takes` against the production hold directory wrote the first real
sighting:

    1792984100 SEEN WINDOW refs/push-take/receipt-gx10-2-1792990128 \
      1792990128 dfe9c0094d5f5e0ee69d27c6db00e257936b1e50

So the next empty read on this box was not the blind read the gates277 reader
had. **It came 13 minutes later and here it is, verbatim** (measured here,
`--takes` against the production hold directory, 03:21:14Z, with
`git ls-remote origin 'refs/push-take/*'` returning zero refs at 03:21:01Z --
both halves of the two-step check, gates284a's ref gone AND no newer gx10-2 ref
in its place):

    TAKES EMPTY  no ref at origin. What this box SAW, per box, from
      /home/ryan/.local/state/hexapod/push-takes-seen (2 read(s) since
      2026-10-26T03:08:20Z):
      gx10-2: ENDED BEFORE ITS CEILING AND NO DONE-REF WAS SEEN --
          refs/push-take/receipt-gx10-2-1792990128 went at 2026-10-26T03:21:14Z,
          before its expiry 2026-10-26T04:48:48Z, and this box never saw a
          done-ref for it: a void, a kill or a red receipt.
          sha dfe9c0094d5f5e0ee69d27c6db00e257936b1e50.
          CAVEAT: a green receipt re-stamps to receipt-done-... and then
          deletes it on its own push. If both fell between two of this box's
          2 read(s) of origin, a RELEASE reads exactly like this. The
          other verdicts cannot be produced that way.

**AND THE CAVEAT IS THE TRUE READING OF THIS WINDOW.** gates284a came back
green and pushed (origin/main `b271ebba` -> `fbc0bf62`, measured here), so the
re-stamp AND the release both fell inside the 13-minute gap between this box's
two reads -- exactly the gap 2.6 was written for, on the first real window the
journal ever saw, two hours after it was written. The pre-fix gate printed zero
bytes for the same event.

What a reader now has that they did not have before: the ref, its sha, the
stamp it was last seen at, the stamp it went at, its expiry, the number of
reads behind the claim, and a named reason why this one verdict is the one a
reading gap can produce. What they still do not have is which of release-or-void
it was -- and the line says so instead of choosing.

---

## 4. The citation sweep (step 4)

### 4.1 The census, with its command and its denominator

    git grep -n -E '(tick|ingest_head)\.py:[0-9]+' -- . ':(exclude)docs/' ':(exclude)bench/'

**43 citations in 22 tracked files** (measured here, 2026-10-26, at
`2244125e` plus this worktree's edits). The exclusions are deliberate:
`docs/` is the dated record, which is never rewritten, and `bench/` is raw
material. A file census publishes its COMMAND, never a description of its
population.

**ONE OF THE 43 IS A FALSE MEMBER OF THE PATTERN, and it is a finding of its
own.** `tests/rules/test_mind_rituals.py` cites `proactive-tick.py:427-429`,
which the regex matches on `tick.py:` -- and `proactive-tick.py` **names no
file in this tree** (`git ls-files` finds nothing; the only `proactive` path is
brief 137). A grep wider than its subject counts a pool and calls it a
population. Re-aimed at brief 137's `[s5]` with the ghost named, and the real
owner spelled from the repo root (`mind/src/mind/common.py`'s `quiet_hours`,
which the docstring already named).

### 4.2 What the sweep did, and why by SYMBOL

39 citations were re-aimed; **38 of them to a SYMBOL with no line number**,
because a citation into a file under concurrent edit is by symbol (CLAUDE.md,
this date) and because a line number re-aimed today is the next stale citation.
Every cited path is now spelled FROM THE REPO ROOT: the auditor keys on
FILENAME, and a bare `ingest_head.py` resolves against RRRobot's unvendored
tree.

| was cited as | now | citers |
| --- | --- | --- |
| `ingest_head.py:105`, `:154` | `ingest_head.py`'s `DEFAULT_CAMERA_URL` | `body/shell/config.py`, `brain/body/camera_heal.py` |
| `ingest_head.py:1281-1289` | `CameraHealth` | `camera_heal.py`, `brain/row_keys.py`, `tests/rules/test_camera_heal.py` |
| `ingest_head.py:193-195` | `FROZEN_AFTER_S` | `camera_heal.py` |
| `ingest_head.py:173-176` | `DEFAULT_TIMEOUT_S` | `camera_heal.py` |
| `ingest_head.py:198-200` | `ARM_ENV` | `brain/app.py` |
| `ingest_head.py:1255` | `HeadIngest.last_etag` | both `row_keys.py` |
| `ingest_head.py:206` | `FAULT_REPORT_EVERY_S` | `console/perception_views.py` |
| `ingest_head.py:1820-1821` | `AppRestarter.consider` -- see 4.7 | `console/perception_views.py`, `tools/camera_wayback.sh` |
| `ingest_head.py:458-476, 520-576`, `:458-464` | `parse_etag`, `HeadIngest.fetch` | `body/shell/framesource.py` |
| `ingest_head.py:13` | `MAX_PULL_HZ` | `framesource.py` |
| `ingest_head.py:765-775` | `CameraHealth.camera_ok` | `perception/room.py` |
| `ingest_head.py:27-29` | the pull-rate docstring, the 15.0 entry | `perception/sev.py` |
| `tick.py:768`, `gaze.py:935` | the stages' own `describe()` -- see 4.3 | `console/overview_views.py` |
| `tick.py:886`, `:1207` | `PerceptionTick.tick()` (the `self.ingest.poll()` call) | both `row_keys.py`, `ingest_head.py` x2, `tests/rules/test_perception_ingest.py` x2 |
| `tick.py:1362` | `build_stages()` | `0016_ledger_event_index.sql` x2 |
| `tick.py:268-341` | `LedgerSink`, `StoreNotYet`, `LogLedger` | `brain/store/server.py` |
| `tick.py:292-309` | `StoreNotYet` | `brain/store/server.py` |
| `tick.py:1388` | `PerceptionTick._publish` | `perception/camera_recovery.py` |
| `tick.py:2543`, `:2219`, `:2684`, `:1293` | `_replay` (its detector guard, its report) | `faces_stage.py`, `replay.py`, `ingest_head.py`, 4 test files |
| `tick.py:1703-1710` | `PerceptionTick.run()` | `ingest_head.py` |
| `tick.py:1288-1293` | `PerceptionTick.stage_counters()` | `perception/room.py` |
| `tick.py:1227-1229` | `PerceptionTick.__init__` | `perception/sev.py` |

**THE RE-READ IS THE INSTRUMENT.** The same census command after the sweep
returns **2** citations, both of them VALID and both carrying a blob hash
(`camera_recovery.py`'s `ingest_head.py:1522` and `:405-406`, blob `f8d9b8ad`)
-- which is the one form CLAUDE.md accepts for a line number, so they are left
exactly as they are. 43 -> 2, and the 2 are deliberate.

Of the 43, **nine were VALID when read** (the two blob-qualified ones, plus
`FROZEN_AFTER_S`, `DEFAULT_TIMEOUT_S`'s neighbourhood, `FAULT_REPORT_EVERY_S`,
`:1820-1821`, `MAX_PULL_HZ`, `tick.py:292-309` and `tick.py:1227-1229`): they
resolved to the line that states the claim. **Seven of those nine were still
converted**, and two of them had to be: section 7's and this section's own edits
MOVE `ingest_head.py:1820-1821`, so the two citers of the `AppRestarter`
docstring were right when written and would have been stale on landing. The
rest were stale, by between 2 and 1,400 lines.

### 4.3 `describe` is a method on 32 stages, and both halves of that citation were wrong

`brain/console/overview_views.py` says `"describe"` is not an event name
because "the only `describe` in the perception tree is a METHOD on its stages".
The claim is right; both citations under it were not. `tick.py:768` is
`candidate._connect()` and `gaze.py:935` is not a `describe` either (gaze's
three are at `:580`, `:703`, `:1228`). Re-aimed at the owners, with the census
in the comment so the next reader re-derives instead of trusting it:

    grep -c '^    def describe(self)' perception/src/perception/*.py

**32 methods in 21 files** (measured here, 2026-10-26). The brief asked for
"the stage that owns it" (singular); measured, it is 32, and the comment names
`room.py`'s `RoomStage` and `gaze.py`'s stages as examples rather than
pretending to one owner.

### 4.4 The `AppRestarter` docstring said more than the method does

The brief's 11:02Z amendment, confirmed here. `AppRestarter`'s docstring read
"`consider()` also still runs and still records its suppressions" with **no
scope word**, which reads as "on any fault". The first statement in
`consider()` is `if health.state != CAMERA_DARK: return None`, before any
suppression is recorded -- so a FROZEN or ERROR fault produces no row from that
class at all, and a reader who went looking for dated evidence of a frozen
camera found nothing with no way to tell that from "nothing happened". Reworded
to say what it does (dark only), naming 275's camera ladder as the owner of the
other two states.

### 4.5 Results 251's six stale `push_gate.sh` citations: handed over, not rewritten

The brief's 09:03Z amendment and 274's section 5.11 disagree about the line and
the count; 274's reading was later and is the one that resolves against the
file. A results file is annotated, never rewritten, and the annotation is the
planning session's. **So the note is handed over here rather than applied**, and
it is handed over with SYMBOLS instead of line numbers, because this landing
adds 400+ lines to `push_gate.sh` and would stale any line-numbered resolution
in the same push:

> SUPERSEDED 2026-10-26 (brief 280 step 4): results 251's `:2175` citation of
> `tools/push_gate.sh:896-921` for `do_push_docs_union`, and the six citations
> in the table at `:2180-2184` (`:910-913`, `:914`, `:916`, `:918`,
> `:919-920`), are stale. The targets are `do_push_docs_union` and, in order,
> its incoming-span assertion, its rebase, its code-subtree comparison, its
> union lint and its push-and-verify. `:2166`'s `push_gate.sh:13-16` resolved
> when 274 read it and names a header sentence this landing did not move.

### 4.7 A correction of mine, caught in review: re-aimed at the old target instead of at the claim

The first cut of this sweep sent both citers of `ingest_head.py:1820-1821` to
the `AppRestarter` **docstring**, because that is what those line numbers used
to point at. Read again before publishing, both claims are about the **gate**:
each quotes `if health.state != CAMERA_DARK: return None`, which is
`consider()`'s first statement, and neither is about the docstring at all. The
old line number happened to sit inside the docstring that explains the gate.

So the right question when re-aiming is never "what was at the old line" but
"what does this sentence claim" -- verify the mechanism, not the conclusion.
Both now name `AppRestarter.consider`, and the two `camera_fault`-stall
sentences they carry are the exact claims section 4.4's reword is about.

### 4.6 What this step did NOT do

The population was `tick.py`/`ingest_head.py`, which is the brief's subject.
Other filenames carry the same disease (274's thirteen
`window_receipt.sh` citations are routed to 274's own section 6, still PENDING),
and this sweep says nothing about them. The denominator above is the whole
claim: 43 of 43 `tick.py`/`ingest_head.py` citations in live code were read,
and 2 remain by choice.

---

## 5. The receipt names its skips, and the instrument stops writing noise (step 5)

### 5.1 `-rs` on both invocations

The brief says the flag belongs "in `tools/window_receipt.sh`". **Measured
here: the suite and replay invocations are not in that file.** They are the
`Makefile`'s `test` recipe; `window_receipt.sh` runs `four_gates.sh`, which runs
`make test`. `tools/four_gates.sh`'s own comment says so and names this step --
"NO `-rs` HERE. The skip-reason half is 280 step 5's, on gx10-1". So the flag
went where the invocations are, and the deviation is recorded here rather than
applied to a file that could not carry it.

Both pytest lines in `make test` now carry `-rs`. Measured on this box
(one `-q`, as the recipe runs it): `-rs` adds one line per skip reason,

    SKIPPED [1] tests/rules/test_perception_sev.py:81: the detector's overlay:
      uv run --with opencv-python-headless==5.0.0.93

and with no `-rs` that line is absent while the count is unchanged. That single
entry is also **the only line an uncollected file ever prints** -- a column-0
`importorskip` removes a file's arms during collection, so the 34 cv2 arms have
no other representation in any receipt.

No instrument reads it: `four_gates.sh` anchors on `^FAILED `, `^ERROR `,
`N deselected` and the summary line, and `SKIPPED [` matches none of them.
Mode is unaffected (`Makefile` was already SHARED_INFRA).

**THE WHOLE SKIP SET, FROM THE PRE-CHECK RUN OF THE REAL SUITE** (measured here,
2026-10-26T03:10:26Z, `pytest -q -rs -m "not replay and not live"` over this
worktree, 10,513 passed / 16 skipped / 17 deselected / 1 xfailed in 699.17 s):
**15 `SKIPPED` entries for 16 skips** -- one entry carries `[2]`, which is why
the entry count and the skip count are not the same number and why both belong
in a sentence about either:

| entry | skips | why |
| --- | --- | --- |
| `rules/test_perception_sev.py:81` | 1 | the detector's overlay (`uv run --with opencv-python-headless==5.0.0.93`) -- and this is the column-0 `importorskip` whose 34 arms are uncollected |
| `rules/test_align_head_candidate.py:64` | 3 | three declared tokenizer snapshots absent on this box |
| `rules/test_perception_faces.py:618` | 1 | perception declares no runtime deps; the unit supplies cv2 as an overlay |
| `rules/test_sev_speech_onset.py` (9 entries) | 10 | perception's overlay, per arm |
| `test_receipt_mode.py:476` | 1 | no interpreter at `<worktree>/.venv/bin/python`; the arm needs the real venv |

Before this landing every one of those lines was absent from every receipt this
box has ever taken, and the record carried the number 16 alone.

### 5.1a And here they are inside gates280's own test gate, which is the point

`grep -c '^SKIPPED' gates280/gates/test.log` reads **17** (measured here,
03:57Z, from the running receipt's own gate log): the main suite's 15 entries
for its 16 skips, PLUS TWO FROM THE REPLAY INVOCATION -- the gate `make test`
runs alone after the suite, whose skip reasons had never appeared in any
receipt. One of them is a whole finding in a line:

    SKIPPED [1] tests/replay/test_perception_gate.py:508: 34-c3-one-person
      carries no attentive episode even at ATTENTION_AWAY_MIN_S 0.0 (flips 0,
      keys 0), so there is nothing for the debounce to merge; the counts are
      printed above

gates274 recorded "2" for that. The perception rule asks that a receipt NAME
its skipped gates and why; from this receipt on, it does.

### 5.2 `printf: write error: Broken pipe` in the certifying log

`window_receipt.sh`'s serve wait read the OLDEST entry of its `--tail 3000`
docker-logs capture as

    oldest=$(printf '%s\n' "$logs" | grep -m1 . | awk '{print $1}')

`grep -m1` exits on its first match and closes the pipe under a `printf` still
writing, so the shell took EPIPE and wrote a line about the READER into the log
that certifies the receipt.

**AND IT IS REACHABLE ONLY WHERE SIGPIPE IS IGNORED, WHICH IS WHY NOBODY
REPRODUCED IT BY HAND.** Measured here: with the default disposition the writing
subshell is killed by SIGPIPE and says nothing (3.7 MB of input, GNU grep 3.11,
silent; ugrep 7.8.4 -- what `grep` resolves to in an interactive shell on this
box -- does not even exit early). Under `trap '' PIPE`, which is what systemd's
`IgnoreSIGPIPE=yes` default does to the transient unit the receipt runs under,
the same line prints `printf: write error: Broken pipe`. So the defect lives in
the only environment that matters and is invisible from a terminal.

The read is now done in the shell with no pipe at all (`read -r` and not a
parameter expansion, because `awk '{print $1}'` skips leading whitespace).
`tests/test_window_receipt.py::test_280_THE_OLDEST_ENTRY_READ_WRITES_NO_NOISE_
INTO_THE_CERTIFYING_LOG` lifts both forms VERBATIM from the script (never
retyped: a retyped block is a test about the test), runs them under `trap ''
PIPE`, and asserts the pre-fix form writes `Broken pipe`, the new one does not,
and **both answer the same first field**. The arm's stated limit: it drives the
idiom, not `start_engine`, because the file's own harness gives the subject the
default SIGPIPE disposition and therefore cannot reproduce it.

The two surviving `grep -m1` in that file read a FILE and pipe their output
onward, so no writer can take EPIPE; the arm asserts `| grep -m1` is absent and
that the count of `grep -m1` readers is 2, so a third one gets looked at.

---

## 6. The record gate's exemption is a field, not a sentence (step 6)

`tools/record_check.py`'s audit-date clause skipped any results file whose BODY
matched "no (audit) row moved/changed". Results 274's step 0a part contains
exactly such a sentence -- true about step 0a, and 274's landing DOES move row
2.1 -- so the whole file was exempt, the audit's `Dated` line was re-dated by
hand instead, and **quoting the sentence in a correction re-armed the
exemption**. A check whose subject is "somewhere in 1,000 lines" is not a check.

The exemption is now a declared header field, read once:

    no-row-moved: <reason>

**THE HEADER IS EVERYTHING BEFORE THE FIRST `## ` SECTION**, which is where
these files already keep their title, their brief pointer and their `Serves`
line. A field inside a section would be a body match with extra steps: a
correction appended in section 9 could exempt a file whose step 1 moved a row.
A bare field with no reason is not a declaration -- the `Serves: none` rule,
for its reason: the statement is accepted, a bare field is not.

### 6.1 What it changes for the files that say it in prose: measured, zero today

Against `personality.md`'s `Dated 2026-10-26`, over the 101 results files
numbered 176+ that the tool scans:

| | count |
| --- | --- |
| results files scanned (176+) | 101 |
| carrying the prose sentence | 24 |
| of those, with a landing-line date later than `Dated` | **0** |

So nothing reds on this landing, and `tools/record_check.py` exits 0 over the
real tree (measured here: "record-check: clean", 112 briefs, 101 results files,
49 audit rows, 37 knobs, 45 sections). The exemption only ever mattered where a
file's landing date ran ahead of the audit's; when one of those 24 next acquires
such a date the remedy is one line in its header, and **the red now names both
remedies and says the prose is not one of them**, because a red that names one
remedy for two causes is how the hand-edited `Dated` line happened. The 24
historical files are not rewritten for a condition none of them is in.

`tests/test_record_check.py` drives it: the pre-fix condition was exactly
`NO_ROW_MOVED_PROSE.search(text)` -- the regex the module still carries for its
message -- so the planted two-tense file is shown exempt under the old
condition and RED under the new one, with the declaration then exempting the
same file. Three further arms: a field inside a section is not a header
declaration, a bare field is not a declaration, and the old arm that asserted
the prose exemption now asserts the field.

---

## 7. The clock gate's artefacts are re-derived by property (step 7)

`tools/pytest_clock_shift.py`'s `ARTEFACTS` was an exact-id allowlist. An
unknown failing id is a finding and a missing artefact is its own red, so the
list cannot miss a literal in a NEW file. **The hole is the mirror: a test that
KEEPS its id while acquiring a genuine calendar literal stays inside the list
and the gate reads OK.** Nothing tied an entry to the property that earned it --
an age of a file the test itself made.

### 7.1 The property was in nobody's output, which is why it was checked by id

Measured here at +30 days over the three artefact files, `--tb=line -q -q` as
`make test-clock` runs it:

| artefact | what its `--tb=line` entry said before 280 |
| --- | --- |
| `test_the_thumbnail_is_served_with_its_size_and_age` | the route's 503 body: `"age_s":2592000.005` |
| `test_the_thumbnail_is_refused_when_it_is_larger_than_the_faces_frame` | the same body |
| `test_the_bound_falls_back_and_says_so_when_the_faces_feed_is_gone` | **`assert 503 == 200`** and nothing else |
| `test_the_mtime_is_the_freshness_the_route_reads` | **two bare floats** |
| `test_an_emitting_describe_writes_its_keyframe_under_tmp_path` | **`expected one keyframe under tmp_path, got []`** |

Two of five printed the property. Three did not, so for three of the five there
was nothing a gate could have re-derived. Those three tests now report the age
they are implicitly judging, in the SAME spelling as the other two -- one
evidence pattern, not five:

* the bound-fallback test asserts `, r.text`, so the staleness body prints;
* the mtime test's message names `age_s <n> of a file this test just wrote`;
* the keyframe test gets `_keyframe_age_note()`, which also names the mechanism
  it had been hiding: `write_keyframe` writes the keyframe and **then prunes the
  directory by mtime** against `time.time()`, so under a shifted clock the
  production path deletes the file it just created. The probe file is written
  inside the message helper, so a green run writes nothing.

### 7.2 The table, and the count that makes it an instrument

`ARTEFACTS` is now `{id: (property, evidence regex)}` and `check()` requires,
for every artefact that FAILED, that the run's own `--tb=line` block shows its
evidence. `AGE_EVIDENCE` is `age_s\D{0,3}\d{6,}`: six digits is 11.6 days, and
the smallest offset the make target runs is +30 days = 2,592,000 s, so the
pattern cannot be satisfied by a real, unshifted age -- asserted both ways in
the tests (`age_s 4.2 seconds` does not match).

**COUNTED PER FILE.** Three of the five live in one file, so "does the log
contain the pattern anywhere" would let one of the three satisfy the exemption
for all three -- a denominator read as a verdict. The failing artefacts are
grouped by (file, evidence) and the group's SIZE is the denominator: three
failing artefacts in one file need three evidence-bearing entries for that file.

Driven (measured here) **at all three offsets the make target runs**, over the
three artefact files with the recipe's own flags (`--tb=line -q -q`):

| offset | the age the artefacts printed | `--check` |
| --- | --- | --- |
| +30 | `age_s 2592000` | `OK: the 5 known artefacts, each with its property re-derived from this run, and nothing else`, exit 0 |
| +180 | `age_s 15552000` | the same, exit 0 |
| +400 | `age_s 34560000` | the same, exit 0 |

**WHY THIS AND NOT A FULL `make test-clock` HERE, stated rather than left:**
test-clock is three whole suites (about 35 minutes beside an 11.6-minute suite),
and the FULL receipt runs it as a gate of record anyway. The blast radius of
step 7 is exactly what this table covers -- the five artefacts' messages and the
verdict over them -- and the tree's test-clock was green at all three offsets at
282 (`docs/CURRENT.md`, relayed). A new calendar finding elsewhere would be
pre-existing and is the receipt's to find. A planted literal in one of the three -- the id
unchanged, the message a date comparison -- gives exit 1 with
`1 of 3 artefact(s) in tests/contract/test_console_perception_views.py did NOT
re-derive their exemption: 2 of the 3 --tb=line entries ... match`, while the
pre-fix copy (the re-derivation block reverse-applied) reads the same log as a
clean sweep at exit 0. Two more arms: two literals in that file read `2 of 3`,
and a log with no `--tb=line` block at all re-derives NOTHING and says the
finding is about the instrument -- an empty instrument must not exit 0.

### 7.3 Three pre-existing arms changed meaning, and none was deleted

`tests/test_clock_shift.py` had three arms whose logs carry ids and no
evidence. Their intents are kept and their subjects are now named: the two "is
OK" arms drive the real +30 shape (strictly better than the synthetic 2026-10-03
capture they used), and the adversarial-injection arm keeps that capture and
asserts what it was written for -- no phantom id in the verdict, no "CALENDAR
FINDING" -- with its exit code now 1 for the one reason the verdict names. An
arm whose subject moved and whose assertion did not would be a green that means
nothing.

---

## 8. The practices this file KEEPS and did not build

Three of the brief's amendments are rulings handed to 280 to record rather than
steps to build (the 07:13Z amendment says so in its title, "TWO PRACTICES FROM
274 STEP 6, FOR THE RECORD 280 KEEPS"). Written down here so they are findable,
with their owners named:

1. **A citation into a file under concurrent edit is by SYMBOL with no line
   number.** Now a CLAUDE.md line, and section 4 above is its first wholesale
   application: 38 of 39 re-aims are symbols.
2. **A count a reader can grep carries the grep's denominator and names the
   subset that is the subject** -- "three of the five `exit 97` are statements;
   two are message text" -- because a true sentence a grep appears to refute
   reads as a false one. Section 4.1's census and section 6.1's 101/24/0 table
   are written that way.
3. **274 step 6's wording for the 93 defect is the SINGLE assertion that `$R`
   is this run's file before any read of it** (gx10-2's refinement), not a tree
   id beside the quote. That is 274's step 6's to apply -- its results section 6
   is still `PENDING` on origin -- and nothing here touches it.

The collected-count amendments (05:49Z and 05:51Z) ask the receipt line to
carry the column-0 `importorskip` census with each module's resolve verdict and
"collects N here" / "COLLECTS NOTHING here". **That is already built and
running**: `tools/four_gates.sh` runs `tools/module_level_skips.py --receipt`
after the `test` gate, with the interpreter printed beside its numbers, and its
comment names the 34 cv2 arms as the case it exists for. Driven here to be sure
the claim is about the tree and not about the brief:

    module-skips 1 of 3 declared file(s) stop collection here: 34 test(s)
    uncollected, 17 collected, of 376 test_*.py scanned [.venv/bin/python]
      body/test_shell_wsclient.py:29 needs websockets.sync.server: IMPORTS here,
        so its 6 test(s) are IN this total
      rules/test_perception_frame_snapshot.py:20 needs numpy: IMPORTS here, so
        its 11 test(s) are IN this total
      rules/test_perception_sev.py:81 needs cv2: 34 test(s) UNCOLLECTED by
        make test -- make test-overlay Step 5's `-rs` is the
other half of the same question -- the SKIP names, which no AST census can give
-- and section 5.1 is why that half had been missing.

---

## 3. The receipt, the gates, and what is on origin

(Section 3 is the brief's "results" step and is filled last, so it reads after
the sections it is about.)

### 3.1 The mode, in the classifier's words

`tools/receipt_mode.py` over the committed span, quoted whole (measured here,
exit 1 = FULL, 37 paths):

    mode: FULL
    reason: FULL: perception/src/perception/camera_recovery.py is under
      perception/ (the replay arm's subject)
      ... and the same for faces_stage.py, ingest_head.py, replay.py, room.py,
      row_keys.py and sev.py
    reason: FULL: tests/replay/test_perception_gate.py holds a `-m replay`
      test (found by collection)
    reason: FULL: Makefile is shared test infrastructure (Makefile), which
      reaches tests this span does not name
    reason: FULL: tools/pytest_clock_shift.py is shared test infrastructure
      (tools/pytest_clock_shift), ...
    reason: FULL: tools/window_receipt.sh is shared test infrastructure
      (tools/window_receipt.sh), ...
    span: 37 path(s) (origin/main..HEAD)

Eleven reason lines, three independent triggers. The brief predicted FULL from
the `window_receipt.sh` trigger alone; measured, step 4's perception citations
and step 7's `tests/replay` touch would each have forced it anyway.

### 3.2 The pre-checks, before anything was armed

A pre-check runs every gate the receipt runs, and these ran in this worktree
with `PYTHONPATH` over its own four src dirs and all four packages asserted to
import from inside it:

| check | reading |
| --- | --- |
| `ruff check .` | All checks passed (after 15 E501 re-wraps the repo-root spellings caused) |
| `tools/shadow_lint.py` | 679 files clean |
| `tools/record_check.py` | clean; 112 briefs, 102 results files, 49 audit rows, 37 knobs, 45 sections |
| `tools/row_keys_lint.py` | 25 registered files clean |
| `pytest -q -rs -m "not replay and not live"` | **10,513 passed, 16 skipped, 17 deselected, 1 xfailed, 699.17 s** |
| the clock gate, three offsets | section 7.2's table; `--check` OK at +30, +180, +400 |

### 3.3 The window, the hold line, and the first announcement to carry the clause

Armed 2026-10-26T03:34:20Z (the unit's own `ExecMainStartTimestamp`), one
chained statement so nothing could happen between the checks and the arm:

    no_competing_pytest.sh && push_gate.sh --prepare && arm_watcher.sh \
      --task 280 --unit gates280 --ceiling 7200 \
      --log ~/bench-archive/280/gates280.log \
      -- tools/window_receipt.sh /home/ryan/b280/wt \
         ~/bench-archive/280/gates280 90 --window-minutes 70 \
         --engine-outage tier-a

The competing-pytest precondition read **0**, with its pattern in a FILE and
naming an entry point (`" -m pytest "`) so the check cannot count itself; the
timer grid read `CLEAR: 0 of 2 in-scope timer(s) elapse inside the 7200s
ceiling (enumerated 23)`, which it did NOT do an hour earlier --
`hexapod-logrotate.timer` was due at 03:31:51Z and the arm waited for it rather
than shortening a FULL ceiling below 19 minutes.

`--prepare` rebased onto origin/main `60347906`, which had moved TWICE since
this work started (`2244125e` -> `b271ebba` -> `fbc0bf62` -> `60347906`): 40
incoming paths, **16 of them code**, so the incoming verdict was 3 (CODE
ARRIVED, the docs-only route off, receipt AFTER the rebase). RECEIPT-TREE
`7ebfaeaa6a0275fa4bb441adbab42b329480abcd`, RECEIPT-HEAD `c45506569e0835ecd7bbeb9a36d1ea41e5a2dd65`.

**AND THIS IS THE FIRST ANNOUNCEMENT THAT CARRIED THE CLAUSE** (step 3's own
ask). Printed by the arm, from `push_gate.sh --hold-line`, verbatim:

    receipt running on tree 7ebfaeaa6a0275fa4bb441adbab42b329480abcd, due
    2026-10-26T05:34:20Z (released on this box's push, or at
    2026-10-26T05:34:20Z if none), OWNS gx10-1: Tier A, the store, the Pi link
    if both green: the push that unblocks held work goes first, the other
    re-receipts on the union

Sent to both other sessions at 03:34:5xZ by bridge id. **The route reported
"accepted by the server, delivery not confirmed, not confirmed read"** for both
-- so the ANNOUNCEMENT is a courtesy that may not have arrived, and the thing
that actually holds origin is the ref: `refs/push-take/receipt-gx10-1-1792992980`,
expiring 05:36:20Z, which is the unit deadline plus 273's 120 s stop-phase
margin. The two numbers no longer disagree about the unit and the line names
which one is the due time.

### 3.4 A correction of mine, inside the window I was certifying

**I EDITED A TRACKED FILE IN THE WORKTREE UNDER RECEIPT WHILE THE GATES WERE
RUNNING.** At about 03:35:05Z, one minute after arming, I wrote section 3.3 into
`docs/results/280-...md` -- a file inside the tree the receipt certifies and an
input to `make lint` since 179. Noticed on the next read, restored to the
committed content at 03:35:43Z, and the edit held outside the tree from then on.
This is the rule in CLAUDE.md I had just been quoting: while an agent runs,
nothing in its scope is committed or measured from that tree.

**THE EXPOSURE IS BOUNDED BY MEASUREMENT, NOT BY ARGUMENT**, and the discriminator
is the gate files' own mtimes:

| reading | stamp |
| --- | --- |
| receipt's own dirty check | `tree 7ebfaeaa HEAD c4550656 dirty 0` at 03:34:24.572Z |
| gate 1 `lint.log` written | **03:34:34** |
| the edit existed | ~03:35:05Z to 03:35:43Z |
| gate 2 `test` mid-gate census | 03:34:38, still running at 03:36:26 |

So the ONE gate whose subject includes that file -- the lint gate, where
`record_check.py` reads it from disk -- had finished **31 seconds before the
edit existed**. The `test` gate was running inside the window, and no test in
the suite reads the real `docs/results` tree: `git grep` over `tests/` for a
read of it returns nothing, and `tests/test_record_check.py` repoints
`record_check.REPO` at `tmp_path` for every arm. The three remaining FULL gates
start later, with the tree already restored.

**The receipt therefore stands, and it stands on a reading rather than on my
word.** Had `lint.log` been one minute younger, the honest answer would have
been to re-arm, because a hand-run `make lint` afterwards is a diagnostic and
never an assertion inside a gate.

### 3.5 The gates: gates280, FULL, five at zero

    RECEIPT end 2026-10-26T04:57:55Z sum-of-exits 0 over 5 gates:
      lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
    ######## DONE (mode=FULL four_gates=0 engine=0)   05:06:57.483Z

| gate | reading |
| --- | --- |
| lint | anchored-FAILED 0, anchored-ERROR 0 |
| test | **10,554 passed, 16 skipped, 17 deselected, 1 xfailed in 666.28 s**; then the replay gate ALONE, **5 passed, 2 skipped, 10,581 deselected in 71.79 s** |
| test-overlay | 34 passed in 26.87 s (the cv2 arms a column-0 `importorskip` keeps out of `make test`) |
| test-orders | 0 |
| test-clock | `OK: the 5 known artefacts, each with its property re-derived from this run, and nothing else` at **+30, +180 and +400**, and `test-clock: no literal in tests/ is inside a window the clock is walking towards, out to 400 days` |

The module-skip census beside the test gate: `1 of 3 declared file(s) stop
collection here: 34 test(s) uncollected, 17 collected, of 378 test_*.py
scanned`. The per-file step ran all 13 test files in the span in their own
invocations, including this task's five: `test_push_gate.py` 115 passed,
`test_arm_watcher.py` 88, `test_window_receipt.py` 42, `test_record_check.py`
20, `test_clock_shift.py` 18.

**THE SUITE COUNT, RECONCILED RATHER THAN QUOTED.** The pre-check read 10,513
and the gate read 10,554, which is +41: **one** is this task's two-box verdict
arm, added after the pre-check (2.8), and the remaining **40** arrived with the
rebase onto `60347906` -- 284's and 285's test files. That split is by
subtraction against the pre-check, not a per-file measurement, and is marked as
such.

**THE ENGINE, BOTH ENDS.** Outage start 03:34:24.600Z (`docker stop` rc=0,
TierA=000 as expected); end 05:06:57.360Z, `TierA 200 after ~546s` with the
serve line at 05:06:56.590Z **newer than this start** 04:57:55.290Z, over a read
whose coverage is printed in the verdict sentence: 3,000 entries spanning
02:01:40.617Z..05:06:57.274Z. The guard disarmed on a clean finish.

**AND TWO OF 280'S OWN STEPS ARE VISIBLE IN THAT ONE LINE.** The `covering
<oldest>..<newest>` field is produced by step 5's repaired first-line read --
the pipe is gone -- and `grep -c 'write error\|Broken pipe'` over BOTH the
arm-watcher log and the receipt's own `receipt.txt` reads **0**. The instrument
wrote no noise into the log that certifies it, which is the whole of 5.2.

**240 (c) IS VISIBLE TOO.** At DONE the window was re-stamped and the line read
`WINDOW HELD TO ITS CEILING refs/push-take/receipt-done-gx10-1-1792992980
(green receipt; the ceiling 05:36:20Z already outlasts done plus 900s at
05:21:57Z, so the hold is LEFT where the arm put it and is NOT shortened)` --
the lengthening-sentence-over-a-shortening fault, not firing.

### 3.5 The push

PENDING.

### 3.7 The push, and the two green receipts resolved by the printed line

Pushed 05:08:20Z by `--push 7ebfaeaa...`, verified at origin by
`git merge-base --is-ancestor c4550656 origin/main` at 05:08:38Z (rc 0, run
here, after a fetch). The announce line the route printed carried 37 paths,
base `60347906` and this box's OWNS list.

**AND THE AMENDMENT'S CASE WAS LIVE AT THE MOMENT OF THE PUSH.** Measured at
05:07:47Z, both receipts green and both holding origin:

    LIVE DONE+900 refs/push-take/receipt-done-gx10-1-1792992980 ... c4550656
    LIVE DONE+900 refs/push-take/receipt-done-gx10-2-1792993006 ... 9a9c6f4f
    TWO GREEN RECEIPTS HOLD ORIGIN (2 done-refs live above).
      if both green: the push that unblocks held work goes first, the other
      re-receipts on the union

So the sentence 280 landed printed itself, unprompted, beside the two refs it is
about, 94 minutes after it was written. The resolution was then applied with
`--cross-hold`, whose reason line names gx10-2's ceded order **verbatim and as
RELAYED, not measured here** ("280 pushes first per your ordering and gx10-2
re-receipts on the union if the ancestor test fails"), the queue position that
backs it, and the fact that two green receipts are not resolved by expiry. The
crossing is counted in `~/.local/state/hexapod/push-hold-crossings.log`, never
only spoken.

Three things that went right by construction: `assert_no_take` handled
`mine_done` BEFORE the cross-hold branch, so the crossing skipped only THEIR
ref and my own done-ref was still released by the push it was held for
(`WINDOW RELEASED refs/push-take/receipt-done-gx10-1-1792992980`); the push take
was taken and released around the push; and origin had not moved under the
receipt (`60347906` at the arm and at the push), so the receipt certified the
union the push created.

### 3.6 In force, or not -- and the baseline read BEFORE the push

**280 ORDERS NO RESTART, and the reason is read from the live tree rather than
argued.** The decision procedure, run on `/home/ryan/Repos/Hexapod` at
03:16:5xZ, BEFORE this push, so the baseline is on record:

    git diff --name-only HEAD origin/main | awk -F/ '{print $1"/"$2}' \
      | sort | uniq -c | sort -rn
    -> 18 bench/285, 5 brain/src, 2 docs/tasks, 1 tests/rules, 1 docs/results,
       1 docs/HANDOFF..., 1 docs/CURRENT.md, 1 docs/architecture, 1 deploy/gx10-2

The live tree (`d71f9e91`) was **already five brain/src paths behind origin
before 280 touched anything**, and all five are gx10-2's 285 work:
`gateway_voice/{config,marks,second_pass,session}.py` and `brain/row_keys.py`.
`docs/CURRENT.md` says 285's publish is OWED TO RYAN'S THREE `brain.env` LINES
and is gx10-2's, so a restart ordered by 280 would publish another box's held
work -- which is why the figure above is read and named instead of acted on.

What 280 itself changes in the units' import set is **comments only**: step 4's
citations under `brain/`, `perception/` and `body/`. They are correct the moment
they are on origin and inert in the running child until the next gated restart,
which they do not need. Step 5's `Makefile`, steps 1/2's `push_gate.sh` and
`arm_watcher.sh`, step 6's `record_check.py` and step 7's
`pytest_clock_shift.py` are not imported by any unit: they take effect on their
next invocation, so **ON ORIGIN is IN FORCE for them**, and the first receipt
and the first push after this landing are their own proof.

**THE POST-PUSH READING.** Measured on the live tree at 05:09:14Z, after 280
landed: 23 code paths behind origin, of which **15 are `.py` in the units'
import set**. An AST instrument settles the question instead of my word
(`scratchpad/280/ast_inert.py`: parse each file at `60347906` and at
`c4550656`, strip every docstring, compare `ast.dump`):

    15 of 15 inert (AST identical with docstrings stripped); 0 with an
    executable change

So every one of 280's changes inside the units is a comment or a docstring, and
46 changed lines that are not `#`-prefixed are all docstring prose. The other
8 code paths the live tree lacks are gx10-2's 284/285 work
(`gateway_voice/{config,marks,second_pass,session}.py`, `social/moment.py`,
`console/{index.html,domain_views.py}`, `brain/row_keys.py` in part), whose
publish is theirs and, for 285, owed to Ryan's three `brain.env` lines.

**ON ORIGIN:** everything in this landing, at `c45506569e0835ecd7bbeb9a36d1ea41e5a2dd65`
(tree `7ebfaeaa`), pushed 05:08:20Z and verified by
`git merge-base --is-ancestor` at 05:08:38Z.

**THE DEPLOY OF THIS SPAN IS NOT 280'S, AND NOTHING HERE TOUCHED THE LIVE
TREE.** Ruled by the planning session at 05:1xZ and relayed: the whole span --
280 plus gx10-2's 284 and 285 code -- is the 285 publish agent's, because two
agents running the quiet gate and a brain restart on one box is a collision and
the first to restart silently takes the other's in-force reads. Stated plainly
for that agent, since nobody else can: **gx10-1's live tree was NOT
fast-forwarded and NO unit was restarted by 280.** The live tree is at
`d71f9e91` and the baseline above is its state at 05:09:14Z.

**IN FORCE:** the tools, immediately and by construction -- `push_gate.sh`,
`arm_watcher.sh`, `window_receipt.sh`, the `Makefile`, `record_check.py` and
`pytest_clock_shift.py` are read fresh by every invocation, and gates280 itself
already ran under step 5's `-rs`, step 5's repaired serve-line read and step 7's
new clock verdict. **NOT in force, and not owed:** the comment and docstring
changes inside the brain's and perception's running children, which are correct
on origin and take effect at whatever restart comes next for its own reasons.
280 orders none.

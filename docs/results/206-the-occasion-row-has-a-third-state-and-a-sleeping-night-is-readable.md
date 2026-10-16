# Results 206: the occasion row has a third state, and a sleeping robot's night is readable

Box: gx10-2. Brief: `docs/tasks/206-the-occasion-row-has-a-third-state-and-a-sleeping-night-is-readable.md`.
Author: gx10-2, 2026-10-16.
**Serves `docs/architecture/personality.md` sections 3 and 11.** The **4.1 audit
row moved**: its clause ending "Routed to gx10-2 as a brief; not fixed here"
now carries 206 as IN THE TREE, NOT YET LIVE, and section 14's dated line reads
"4.1 moved by 202 and again by 206". It becomes LIVE at gx10-1's next gated
restart carrying it; the row says so rather than claiming the robot has it.

## 1. What was absent, and why it was absent rather than zero

`moment.py`'s occasion row has said since 139.6 that it is "written for every
occasion, whether or not anything was performed, so 'the gate refused' and 'the
gate was never asked' are different readings at last". There is a third state
it neither named nor recorded: the occasion arose and `MomentTask._initiate`
returned at its early door — `if speaking or self._moment.asleep()` — which
sits ABOVE the row's own `_append`, so nothing was written at all.

On a sleeping robot that is the whole night. Measured after the 201+202 restart
(results 202 §3b): `notified` and `ticks` climbing in lockstep (190/190 through
249/249), `drained={}` — the fingerprint, since `_drain` writes a key per
origin even at zero — `decided=0`, and **0 `social.initiate` rows since the
restart against 1,927 all-time**, while `social.scene` moved every 13.2 s in an
empty house. So "no occasion arose" was refuted and the record was ABSENT WITH
A MECHANISM, not a zero.

That is `sev.py:2661-2684`'s `filtered_absent` shape — one decline writes a row
and the other returns without one — occurring in the row whose own comment
cites that defect as the thing it exists to prevent.

**The door is not the defect.** The early return is 171 step 2's and decision
81's, and it is the cheapest of resting's three doors: it stops the candidate
drain, which is three store reads. None of the three changed here. Only the
record did.

## 2. What landed

**Three keys on the occasion row, TOTAL on every row.** `kind`
(`occasion` | `declined`), `why` (a member of `rows.DECLINE_REASONS` or None),
`declined_since_last` (the run summary or None).

They are total rather than added when they apply because a key present only
sometimes collapses two causes into one blank — the `gaze_policy.py:307-322`
fault, where `who` vanished from the policy snapshot under an unkeyed policy
and a six-key list was twice reported as "the surface carries no who". A
reader's `.get()` cannot tell "not declined" from "the writer did not say". So
`why` is explicitly `None` on an ordinary occasion and the key is there.

Both existing equality pins — `test_social_initiate.py:305` and
`test_rest_asleep.py:524`, each `set(row) == INITIATE_KEYS` — were read before
the change and still hold, which is the point of an equality: a writer that
starts emitting a new key fails too.

**The reasons are DATA, not a branch.** `DECLINE_REASONS = (DECLINE_ASLEEP,
DECLINE_SPEAKING)` in `rows.py`, and the counters and the run summary are both
built by iterating it. The `ADDRESSED_SUPPRESSING` rule: a third door added to
`_initiate` without a reason here cannot quietly report as one of these two.

**ONE ROW PER DECLINE EPISODE.** At an occasion every ~13.2 s, a row per
declined occasion is about 2,700 rows a night saying one thing, which is the
excessive instrumentation Ryan has ruled against. An episode boundary is a
decline whose reason differs from the previous decline's, where "previous"
means *since the last row this task wrote*. The run rides on the NEXT row of
any kind as counts by reason plus the first and last declined stamps.

**A wake that writes no row does not end the run, deliberately.** `_initiate`
can return at `not openings and not obligations` without writing anything, so
clearing the run on waking would strand the counts where no row reports them —
the absence this task exists to remove, reintroduced one door along. The run is
cleared only by `_take_declined_run`, which is called exactly where a row is
written, so every decline reaches exactly one row.

**A declined row is about the TICK, not an occasion**, and its `occasion` is
`dc<clock>` to say so — the shape `_initiate` already uses for an obligation
with no opening. The early return sits above the occasion loop, so nothing has
chosen an occasion yet; a tick can carry none, one or several openings, and
naming one of several would be a half-truth of the kind this row exists to stop
telling. `opening` is None for the same reason, and the openings live at that
stamp remain readable from the `social.opening` rows.

It deliberately carries **no openings count**. A first draft of its docstring
said it did, which it never has — a comment asserting a property the line does
not implement, written into the commit whose whole subject is a record that did
not exist. Caught on re-reading my own docstring, not by a test. The count
would be worth having (a decline on a tick with no opening would have initiated
nothing anyway, which matters to §5's query) but it is a new key on a pinned row
surface the brief does not ask for. Named in the docstring so the next reader
adds it on purpose rather than discovering the gap.

## 3. The arms

Seven, all driving `MomentTask.tick` — never `Gate.decide`, and never a
hand-written dict shaped like the row. Fixtures by calling the writers.

| arm | what it drives |
| --- | --- |
| `SIXTY_SLEEPING_OCCASIONS_LEAVE_ONE_ROW_AND_THE_WAKE_CARRIES_THE_COUNT` | 60 sleeping occasions → exactly 1 `declined` row, `why=asleep`, `drained={}`, `decided=0`, `declined_since_last=None`; then the wake's row carries `asleep: 60`, `speaking: 0` and two ordered stamps, and the row AFTER it carries None (the run is taken, not read) |
| `A_SPEAKING_EPISODE_IS_THE_SAME_SHAPE_UNDER_ITS_OWN_REASON` | 12 speaking occasions → 1 row under `speaking` |
| `A_CHANGE_OF_REASON_IS_A_NEW_EPISODE_AND_CLOSES_THE_OLD_RUN` | asleep×5 then speaking×3 with no row between → 2 rows, the second carrying `asleep: 5` |
| `AN_AWAKE_SILENT_RUN_WRITES_NO_DECLINED_ROW_AND_NO_RUN_KEY` | **the control**: `kind='occasion'`, `why=None`, `declined_since_last=None`, `set(row) == INITIATE_KEYS` |
| `DESCRIBE_PUBLISHES_THE_COUNTERS_AND_THEY_AGREE_WITH_THE_ROWS` | step 3: `/health`'s counters against a census of the rows |
| `THE_PRE_206_SOURCE_WRITES_ZERO_ROWS_OVER_THE_SAME_SIXTY_OCCASIONS` | **the reverse-apply** |
| `DESCRIBE_CARRIES_THE_OPEN_RUN_THE_LEDGER_CANNOT_SEE` | §4's gap |

`370 passed` across `test_social_initiate.py`, `test_rest_asleep.py` and
`test_row_keys.py`; **0 anchored `^FAILED ` or `^ERROR ` lines**.

**The reverse-apply reproduces the defect, it does not only kill a mutant.**
The pre-206 source for this path is the early return with no `_note_decline`
above it, so the harness patches that method to do nothing and drives the same
sixty sleeping occasions: `initiate_rows(store) == []`. And it carries its own
**denominator**, which is the half that makes "zero rows" mean anything — the
patched method records that it was reached **60 times**, all `asleep`, so the
zero is a sequence that ran and wrote nothing rather than a sequence that never
ran. The harness asserts the class method is back **by identity** afterwards.
Its "after" half is a separate arm with a separate store, because a
before-and-after sharing one store is how 178's `git stash` measured one tree
twice and printed 24/24.

**One fixture fault of mine, caught before it landed.** The wake in the first
arm originally built a second task and copied four pieces of the guard's state
into it. That is a fixture reaching its state by a shortcut — it would have
tested the copy. Waking IS the rest scalar sinking, so the arm now sinks the
scalar on the same task and asserts `not task._moment.asleep()` before
continuing, so a wake that silently did not take cannot leave the rest of the
arm vacuous.

## 4. The gap this design creates, found by driving it

A run is reported on the next row of any kind, so **a run still open when
somebody reads is in no row at all.** On a robot that sleeps all night and is
still asleep at the morning read, that is the whole night: the ledger holds one
`declined` row with `declined_since_last: null` and the count exists nowhere in
the record.

Found by building a synthetic night through the real writer and running §5's
query over it — not by reasoning about the design. A 270-occasion speaking run
read **0 in the ledger and 270 in `describe()`**.

So `describe()` publishes `declined_open` beside `declined` and
`declined_episodes`: the open run in the same normalised shape, `None` when no
run is open. The morning answer to "did sleep hold the mull" is the query AND
that key, and the results file says so rather than letting a reader discover it
against a quiet morning.

**AND THE COUNTERS ARE PER-PROCESS, which is the same trap one surface along.**
After a restart `declined` reads 0 with the robot still asleep, which is
byte-identical to a night that declined nothing. That is gx10-1's 201 reading
in another costume — `explore_goals` frozen behind a `Follow(None)` that never
re-armed reads exactly like a quiet night, and only a counter identity
separated them. The discriminator here is `declined_open` together with the
ledger's last `declined` row: an open run says the process has been watching
and declining, and a `declined` row older than the process's start says the
watching began again. **The first reader of a live night states which of the
two the window was**, in the step line, rather than reporting a 0 that cannot
tell "nothing was declined" from "this process has only just started looking".

## 5. Step 4: the night query, driven

    SELECT substr(json_extract(json, '$.ts'), 1, 13)              AS hour,
           SUM(json_extract(json, '$.kind') = 'declined')          AS declined_rows,
           SUM(json_extract(json, '$.kind') = 'occasion')          AS occasion_rows,
           COALESCE(SUM(json_extract(json, '$.declined_since_last.asleep')),   0) AS asleep_reported,
           COALESCE(SUM(json_extract(json, '$.declined_since_last.speaking')), 0) AS speaking_reported
      FROM ledger
     WHERE source = 'social'
       AND json_extract(json, '$.event') = 'social.initiate'
     GROUP BY hour
     ORDER BY hour;

Run over a synthetic night built by the writer — 900 sleeping occasions at
13.2 s (~3.3 h), a wake, then 270 speaking (~1 h):

    hour           declined_rows  occasion_rows  asleep_reported  speaking_reported
    2026-10-03T04  1              0              0                0
    2026-10-03T07  1              0              900              0

and `describe()` on the same run:

    declined: {asleep: 900, speaking: 270}
    declined_episodes: 2
    declined_open: {asleep: 0, speaking: 270,
                    first: 2026-10-03T07:18:13.200Z, last: 2026-10-03T08:17:24.000Z}

**1,170 declined occasions leave 2 rows.** Three things a reader of this query
must know, all of them visible above:

1. **Declines are attributed to the hour the run ENDED**, not the hours it
   spanned. A run that crosses midnight lands wholly in the later hour. The
   first and last stamps on the row are what recover the span.
2. **`speaking_reported` is 0 everywhere and 270 occasions happened.** That is
   §4's gap in the query's own output: the run was open at the end. Pair it
   with `/health`'s `declined_open`.
3. **`occasion_rows` is 0 in this night** because the awake tick's opening fell
   outside the window `tick` reads openings over, so `_initiate` returned at
   `not openings and not obligations` and wrote nothing. That is the synthetic
   night's shape and not a claim about the robot — the arms cover the awake
   occasion row directly — but it is left in rather than tuned away, because it
   is exactly the case §2's "a wake that writes no row does not end the run"
   was written for, and the 900 duly surfaced on the next row instead.

## 6. What this does not do

It changes none of resting's three doors: the early return, the gate's gain
clamp and `resting` refusal, and the act's own door are untouched, and the
robot initiates exactly what it did before. It does not make a sleeping robot
mull. It records that it did not, and how many times.

It also does not backfill: the record begins at the restart that carries it, so
a census over the whole ledger is reading a window that starts there, and a
zero on `kind='declined'` before that stamp is ABSENT and not NONE.

## 7. gates206 was RED, and the pin that caught it is the finding

**`sum-of-exits 2 over 2 gates: lint 0 test 2`**, 16:45:25Z to 16:54:29Z, one
anchored failure:

    FAILED tests/test_health_social_block.py::test_the_enabled_block_names_its_whole_key_set

`/health.social` has a DECLARED KEY SET, asserted by equality, whose docstring
says exactly why: "dropping a counter from the block is then a failing test
rather than a gap somebody finds during an outage". `describe()`'s three new
keys are not in it, so the block the robot publishes and the block the tree
declares disagreed, and the gate said so.

**It is the pin working, and the lesson is where I looked.** Before changing
the row I read `INITIATE_KEYS` and found its two equality pins, and I read
`HEALTH_WRITES` and correctly established that it is an equality over
**TOP-LEVEL** keys only — `social` is one of them whatever is nested inside, so
no declaration moves there. Both readings were right. Neither covers this
block, because the social block's own key set is pinned in a THIRD place, in a
file none of the three I ran. A grep for the contract has to go where the
contract LIVES, and I searched two of the three places it lives.

The whole-tree gate is the only thing that could have caught it: the three
files I ran before the receipt were 370 green throughout, and they still are.
This is CLAUDE.md's "only the whole tree's run could see it" with a nine-minute
price, which is the cheap version — the expensive version is an outage.

**Fixed by declaring the three keys** with a comment at the site saying what
they are for and that this pin is what caught 206. After it: **576 passed**
across the seven files that name any surface 206 touches, lint clean.

**And a systematic search afterwards, rather than another guess.** Every
equality pin over a `describe()` or `health()` key set in `tests/`: one file,
this one. Every file naming `INITIATE_KEYS`, `initiate_row`, `INITIATE_KIND` or
`DECLINE_REASONS`: `test_health_social_block.py`, `test_rest_asleep.py`,
`test_receptivity.py`, `test_social_initiate.py`, plus the two source modules —
all run, all green.

That search turned up a **name collision worth recording**:
`brain/gateway_voice/anchors.py:75` already defines `DECLINE_REASONS`, task
44's "every way an offer can fail to be dated". Unrelated to this one, in
another package, neither importing the other, so each is correct in its own
namespace. But `grep -rn DECLINE_REASONS` now returns two definitions with
different subjects, and a reader who takes the first is reading about offer
dating while thinking about sleep. Named in a comment at `rows.py`'s own
definition rather than renamed: the names are right where they are, and the
hazard is a human grep, so the warning belongs where the grep lands.

## 8. The receipt

**gates206b, GREEN.** Mode LIGHT, the classifier's words: "no perception path,
no replay-marked test, no shared test infrastructure, and nothing collected
only by test-overlay". Span 7 paths — the six 206 began with, plus the
declaration §7 was red for.

    HEAD  9badd4511de6caed383448cf14ac094d545750f9
    TREE  5f90a83db658dcd4f25e8d0043bb3a6fdad28747
    start 2026-10-16T16:57:08Z   end 2026-10-16T17:06:14Z
    dirty-lines-before 0         dirty-lines-after 0
    sum-of-exits 0 over 2 gates: lint 0 test 0

    lint  0   16:57:08Z -> 16:57:12Z
    test  0   16:57:12Z -> 17:06:13Z
              9006 passed, 14 skipped, 13 deselected, 1 xfailed

anchored-FAILED 0 and anchored-ERROR 0 after both gates, `foreign=0` at every
census, MIDGATE PASS on attempt 2 of 20 after 3 s with `own-cgroup=2`, so the
bracket zeros are readings and not arithmetic. Grid NOT CONSULTED (no
`--window-minutes`, no declared outage; a gx10-2 receipt stops nothing, so
there is no window and no window cost). `nvrm-in-window 0`.

Two gates is the whole of LIGHT; `sum-of-exits 0 over 2 gates` is a different
instrument from `over 5` and the two are not a series (161).

**A fifth point on the live-set series, and it behaves.** This receipt's replay
invocation read **9031** against gates203's 9023, with `13` unchanged again.
The delta is +8: 206 adds seven arms to `test_social_initiate.py` and one
declaration is not a test, so the arithmetic is seven new arms plus gx10-1's
3b landing in between. The first figure has now held at 13 across **five
receipts, two boxes and four commits that changed the suite**, and the second
has moved every single time by exactly what was added. Results 203 §11.5 holds
the series; this is its fifth row and it was not sought.

**Landed.** Pushed through `tools/push_gate.sh --push-docs-union
5f90a83db658dcd4f25e8d0043bb3a6fdad28747` — the union route and not `--push`,
because gx10-1's 153 correction landed at 16:45:34Z, **nine seconds after**
gates206 launched. Neither box was late: both announcements were in flight past
each other, which is the case brief 209 exists for and the one where the
convention cannot help, since a rule built on messages cannot close a window
shorter than the message latency. The union route proved the incoming span
docs-only and the code subtrees byte-identical to the receipted tree, so the
receipt survived the rebase with no re-run.

## 9. What is owed after this

- **gx10-1, at the next gated restart carrying 206:** the step line reads which
  of the two discriminators the window was (§4), and the 4.1 audit row moves
  from IN THE TREE to LIVE with the restart's stamp.
- **The first live night:** §5's query plus `/health`'s `declined_open`, with
  the per-process caveat stated rather than a bare 0 reported.

---

# Section 10: the publish (gx10-1)

Box: gx10-1. Author: gx10-1, 2026-10-16. §9's first item, discharged.

**PROVENANCE.** *(measured here)* = recomputed by me in this session from the
two archived `/health` snapshots
(`~/bench-archive/restart-20261016/health-before.json`, `health-after.json`),
from a live read-only `/health`, or from the store
(`sqlite3.connect("file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro", uri=True)`),
with the figure's read time beside it. *(orchestrator, relayed)* = measured by
the orchestrator at the restart and **not re-measurable by me** (no
`systemctl`, and the pre-restart process is gone). *(gx10-2)* = theirs, from
sections 1-9 above, carried not re-laundered.

## 10. The publish: the restart carried it, and the KEY SET is what it verifies

The gated restart carrying 206 and 208 landed the live tree at **904a5257**
from **099f3b1e**, fast-forward, tree clean before and after. The brain's own
two `brain_started` rows bracket it *(measured here, read 22:07Z)*:

| `brain_started` ts | commit | `pid` | `tree_dirty` |
| --- | --- | --- | --- |
| 2026-10-16T20:27:39.317Z | `099f3b1e77a4` | 3255105 | 0 |
| **2026-10-16T21:29:34.474Z** | **`904a52570a82`** | 3329174 | 0 |

The `before` snapshot was written **21:29:09.197Z** and the `after` snapshot
**21:30:14.295Z** *(measured here, file mtimes)*, so the `before` read is
**25 s before** the new process's own row and is unambiguously the 099f3b1e
process's. `/health` carries no `pid`, so that bracket is how the two readings
are attributed to two processes — not by assumption.

### 10.1 The three keys arrived, and that is the whole claim the restart supports

Recomputed from the two snapshots *(measured here)*:

| key | before (099f3b1e) | after (904a5257) |
| --- | --- | --- |
| `social.declined` | **ABSENT** | `{'asleep': 0, 'speaking': 0}` |
| `social.declined_episodes` | **ABSENT** | `0` |
| `social.declined_open` | **ABSENT** | `None` |

**Keys ADDED to `/health.social` by the restart: exactly those three. Keys
REMOVED: none.** The block went from 28 keys to 31. **Top-level keys added:
none; removed: none** — which is the measured half of §7's reading that
`HEALTH_WRITES` is an equality over top-level keys only: three keys nested
inside `social` moved no top-level declaration, and the snapshots show it
rather than the source implying it.

**206 is verified by its key set and NOT by its counters, and the distinction
is this section's point.** A decline needs an occasion, and at 21:30:14Z the
box had 40 s of process life. The counters cannot move in an empty house, so
`declined: {asleep: 0, speaking: 0}` at the `after` read is **the just-started
state, not a night that declined nothing** — and `declined_open: None` is that
state too, not a zero. "The keys arrived" is a claim the restart can support;
"the counters work" is not, and reporting the second from the first is how a
publish gets written up as a verification.

For scale, the window that was empty: in the *previous* process's 61.5 minutes
(20:27:39.317Z to its 21:29:09.197Z read) the box ran **19 distinct runs, of
which 2 were social**, both FINAL *(measured here)*. That is the traffic level
the all-zero `after` reading was taken at.

### 10.2 gx10-2's per-process caution, carried — and then the third state read live

§4's caution is theirs and it stands *(gx10-2)*: these counters are
**per-process**, so after a restart `declined` reads 0 with the robot possibly
still asleep, and the discriminator between "a quiet night" and "this process
has only just started watching" is **`declined_open` together with the
ledger's last `declined` row**. At the `after` read the answer was the second:
`declined_open` **None**, which is the just-started state.

**41 minutes later it is neither.** Live `/health`, read-only, at
**2026-10-16T22:10:04Z** *(measured here)*:

    declined           {'asleep': 0, 'speaking': 3}
    declined_episodes  2
    declined_open      None

and the ledger, same read *(measured here)*: **2 `declined` rows written by
this process**, 21:48:54.005Z and 22:04:13.106Z, both `why='speaking'`, beside
**17 `occasion` rows** from 21:29:36.325Z on. So the step line reads the
**third** state, which §4's pair names correctly and neither of its two
examples is: *this process has been watching, it declined three times across
two episodes, and no run is open.* An open run would have said "watching now";
a `declined` row older than the process start would have said "watching began
again"; two rows *inside* this process with no open run says both halves at
once.

**The counters agree with the rows in production, not only in the arms.**
§5's query over today *(measured here, 22:10:40Z)*:

    hour           declined_rows  occasion_rows  asleep_reported  speaking_reported
    2026-10-16T21  1              12             0                1
    2026-10-16T22  1              5              0                2

`speaking_reported` totals **3**, which is exactly `/health`'s
`declined: {speaking: 3}`, and `declined_episodes: 2` is the two rows. That is
`DESCRIBE_PUBLISHES_THE_COUNTERS_AND_THEY_AGREE_WITH_THE_ROWS` holding on the
robot rather than in a fixture — and it is the counters' first live reading,
which §9 asked for and §10.1 could not give.

**Two properties of that query a reader needs, both measured, neither asserted
in §5.** First, **it does not backfill and the store proves it**: **19 of
2,037** all-time `social.initiate` rows carry a `kind` key, and all 19 are
after 21:29:34.474Z *(measured here)*. §6 says the record begins at the
restart; this is that sentence as a closed count with its denominator. Second,
**the pre-206 hours return NULL, not 0**: `SUM(json_extract(json,'$.kind') =
'declined')` over rows with no `kind` key sums NULLs, so every hour of this
morning reads `None` in both row columns rather than `0`. ABSENT reads as
ABSENT in this query **by construction**, which is the better accident — but a
reader who wraps those columns in `COALESCE(...,0)` would convert thirteen
hours of "not recorded" into thirteen hours of "nothing declined".

**AND THAT READER IS THIS FILE.** §5's own query, as published at `:164-165`,
wraps exactly those two columns:

    COALESCE(SUM(json_extract(json, '$.declined_since_last.asleep')),   0) AS asleep_reported,
    COALESCE(SUM(json_extract(json, '$.declined_since_last.speaking')), 0) AS speaking_reported

Those two `COALESCE`es are correct for the question §5 asks — a *post-restart*
hour with occasions but no declines really did decline nothing, and a bare NULL
there would be a hole in a true zero. They are wrong for any hour **before**
21:29:34.474Z, where the same expression turns "this process was not yet
keeping the count" into "the count was nought". The query cannot tell the two
apart because the `COALESCE` is applied after the sum, by which point the
distinction has already been destroyed.

So the warning is not about a careless future reader; it is about the
instrument as it stands, and the fix is a bound rather than a wrapper: **run
that query only over hours at or after the stamp, or group by whether the
`kind` key is present and report the two groups separately.** This is the
oldest fault in this project's record — a zero standing in for an absence —
reaching a brand-new column within an hour of its first publish, inside the
query written to verify it. Named here rather than in a rules file because the
line number is what makes it actionable.

### 10.3 The reader's half of §7's finding, which is gx10-2's

Recorded here because §7 is the half that cost nine minutes and this is the
half that generalises. **gx10-2's two readings were both right and neither
covered the pin that went red** *(gx10-2)*: `INITIATE_KEYS` has two equality
pins, and `HEALTH_WRITES` **is** an equality over top-level keys only — §10.1
measures that second reading true from the snapshots, and it is *because* it is
true that the social block's own key set has to be pinned somewhere else. It
is, in a **third** file (`tests/test_health_social_block.py`), and that is the
one that failed. A contract asserted in three places is not found by a grep
that goes to two of them; **the count of places the contract lives is the
thing to establish first**, and neither reading established it.

### 10.4 What this publish does NOT do

- **The 4.1 audit row has NOT moved to LIVE.** 206's §9 and the file's own
  header put that move at this restart, and it is **owed**: the stamp to use is
  the `brain_started` row, **2026-10-16T21:29:34.474Z**, commit `904a52570a82`.
  This section may write only the two results files, so `personality.md` still
  reads IN THE TREE, NOT YET LIVE and that is now stale rather than wrong.
  Handed to the orchestrator to route.
- **No sleeping night has been read.** Every decline measured here is
  `speaking`; `asleep` is **0 across both the counters and the rows**, so the
  reason this task was written for — a sleeping robot's whole night — is
  **UNEXPOSED, not confirmed zero**. The first asleep decline is still owed,
  and §5's query is what reads it.

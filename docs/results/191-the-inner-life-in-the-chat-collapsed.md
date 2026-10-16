# Results 191: the inner life comes back into the chat collapsed, and the publish that carried 195 and 197 with it

Box: gx10-1, the live robot. Brief:
`docs/tasks/191-the-inner-life-in-the-chat-collapsed.md` (the planning
session, 2026-10-15). **Serves `docs/architecture/personality.md` sections 11
and 4.1.** Ruled by Ryan, RYAN-DECISIONS 75.

**Audit rows moved: 11, 4.1, 3.4 and 6.2.** No status word changes -- all four
were LIVE and all four stay LIVE -- and the reasons inside them all do. Row 11
moves from "**191 IS THAT FOLLOW-UP AND IT IS BUILT, NOT YET LIVE**" to live
on the `2026-10-16T09:51:41.731Z` marker; 4.1 takes 197's rows and **the loss
of 189's keep** (section 7); 3.4 takes the agenda's lifecycle rows arriving at
0; 6.2 takes 195's decay row's first appearance. **Row 5.2 is deliberately
left exactly where it is** and section 9.5 says why. The 3.4 row about
candidates and pressure (`pressure is passed as a literal 0.0`) is a different
row under the same section number and nothing here touches it.

## 0. What this file claims, and what it does not

**The build half is relayed, the live half is measured here.** Sections 2 and
2a are read from the landing commits' own messages (`0eb6fefd` for the
feature, `97c6bc7c` for the fix) rather than re-derived; they are marked where
they appear and the commits are the record. Everything in sections 1 and 3
through 8 was measured on gx10-1 between 09:38Z and 10:0xZ on 2026-10-16, the
store reads taken read-only (`mode=ro`) against
`/home/ryan/.local/share/hexapod/hexapod.db`.

**Brief step 4's first look is OWED and is not in this file.** The page's half
has only ever been asserted over source -- there is no JavaScript engine on
either box, so the restart is the first execution of it, and "the newest pass
collapsed, expand works, nothing of his session changes" is a read nobody has
taken yet. It is named in section 10 rather than implied by a green receipt.

**Three renders, as built and not as executed.** Brief step 2's empty /
passes-only / mixed renders are asserted against the view's answers, not
against a rendered page, for the same reason. The one that carries weight is
the socket test of step 0, which has its own positive control: a stream opened
with no `session` is offered a `reachy-iv` row and then a `reachy` row, and
the next non-heartbeat event off the socket must be the conversation row,
with `bus.counts["turn"] >= 2` pinning that both were published. "No
inner-life event arrived" is equally true of a dead stream, a store that wrote
nothing, and a read taken too early.

---

## 1. Two receipts, and the red one was the test working

### 1a. `gates191c`, RED, and the failure was mine and correct

```
sum-of-exits 2 over 2 gates: lint 0 test 2
anchored-FAILED 1
1 failed, 8962 passed
```

The one failure was
`test_is_pass_is_a_positive_predicate_over_every_row_shape_task_191`, which
ASTs every `self._row` call site in `InnerLife` and asserts the denominator is
4 **"so a fifth shape added to the faculty fails this test rather than
appearing in his chat as a thought"** -- its own words, written in `0eb6fefd`.
197 (gx10-2, `8320883c`) added the fifth at `inner_life.py:995`, the blocked
firing, which until 197 wrote no row at all:

```
AssertionError: [1028, 1063, 995, 1045, 1007]
assert 5 == 4
```

**That is the test doing the only job it was built for**, one landing after it
was built, against a change from the other box. It is recorded here as a
success and not as a red receipt: the span was LIGHT, the red cost nine
minutes, and the alternative was a fifth row shape reaching his chat as a
thought with nothing saying so.

### 1b. `gates191d`, green

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
span: 31 path(s)                 classifier rc 0
RECEIPT start 2026-10-16T09:38:41Z
HEAD  301ced098107fd6d6680ed2c8970a726f0db1e3d
TREE  58977a56d1f42a8d88928de26c3c41a0474a958d
GATE lint exit 0   09:38:41Z -> 09:38:46Z
GATE test exit 0   09:38:46Z -> 09:47:59Z
RECEIPT end 2026-10-16T09:48:00Z  sum-of-exits 0 over 2 gates: lint 0 test 0
```

`anchored-FAILED 0` and `anchored-ERROR 0` in both brackets. **8964 passed, 23
skipped, 2 deselected, 1 xfailed, 274 warnings in 532.13s**; the replay arm **2
passed, 1 skipped, 8987 deselected**. `MIDGATE PASS test: own-cgroup=2 on
attempt 2 of 20 after 3s`, so the bracketing zeros are readings over a
non-empty candidate set and not arithmetic over nothing. `module-skips 1 of 3
declared file(s)`: cv2's 34 tests uncollected here, while websockets and numpy
import on this box -- **the declared denominator is 3 and the skip is 1**, which
is what makes the 1 a reading. `nvrm-in-window 0` against 2 in-window kernel
lines and 1,722 since boot **by the same `--since` mechanism**, so the zero
comes from a bound that works. `gpu 3 %, 12.93 W`. `dirty-lines-before 0`,
`dirty-lines-after 1` -- section 3 is about that 1.

---

## 2. The fix: `97c6bc7c` (pre-rebase `36ab7b91`)

Relayed from `git log -1 --format=%B 97c6bc7c`, which carries the full
argument; summarised here. **Both hashes are cited as what they are**:
`36ab7b91` (09:37:40Z, parent `9846cedf`) is the pre-rebase commit and is
still in this worktree's object store but is **not** an ancestor of
`origin/main`; `97c6bc7c` (09:38:08Z, parent `5f410c0e`) is what landed, and
the two differ by nothing but the seven docs files the rebase brought in.

**Production was sound and is unchanged.** `_is_pass` is
`bool(row.get("run_id")) and row.get("capped") is None`
(`brain/src/brain/console/mind_views.py:907`), and the blocked payload's keys
are exactly `at, blocked, effects, event, trigger, why` -- no `run_id`, so it
is refused. It is refused a **second time ahead of Python**, which is the
structural half: `_inner_life_rows_sql` (`:923`) filters
`json_extract(json,'$.run_id') IN (?)` and `NULL IN (...)` is NULL, measured
at 1 row for a real `run_id` and 0 for a NULL one, so a non-pass row cannot
reach the Python predicate at all.

**The denominator is now a named class and not a number**, each shape
identified by the keyword set its call site passes, read off the writer by AST:
a blocked firing `{now, blocked}` (`inner_life.py:995`), a cap refusal
`{now, capped, used}` (`:1007`), a cap clear `{now, capped, ticks, for_s}`
(`:1028`), an admission refusal `{now, admission}` (`:1045`), a pass
`{now, run_id, state, counts, ms, malformed}` (`:1063`). Three assertions, **the
count LAST**, because two sites could carry one keyword set and the first two
assertions would both hold over a wrong count.

**And the reason the enumeration is not hygiene.**
`_pass_line(blocked_row, {})` returns `"inner life, conversation ended: no
effects"` -- **byte-identical to the line a legitimate effect-free pass
produces**, which another 191 test asserts. A blocked row in that view is not
a tell; it is a believable thought. Now asserted rather than described.

### 2a. A second hole, which was mine, and 197 walked through it in silence

The comment at `mind_views.py:754` promised that keying `TRIGGER_WORDS`
(`:814`) on the writer's own imported constants means "a renamed trigger is an
ImportError here and not a label that quietly falls back to its raw spelling".
**That protects against a RENAME only.** 197 ADDED `TRIGGER_CAP_CLEARED`
(`inner_life.py:108`, written at `:1029`), the table did not grow, the
spelling took the `_`-to-space fallback (`mind_views.py:888`) with nothing
failing, and **no test anywhere referenced `TRIGGER_WORDS`**. Latent, because
a cap row is never a pass. The closing test reads the population off the
writer by two paths -- the module namespace, and every module-level
`TRIGGER_<NAME> = "<literal>"` in the source, because `_trigger_words` is
wrapped in a bare `except` returning `{}` and a namespace-only test would
compare two empty sets and pass -- and asserts the two equal so a discrepancy
is named rather than averaged. A must-fail arm replays 197's own history and
fires.

**The rendered phrase cannot be the instrument, and we nearly used it:** for
`conversation_ended` the `TRIGGER_WORDS` entry and the `_`-to-space fallback
are the **same string**, so a test reading the rendered phrase is blind on the
busiest trigger in the faculty's life. Membership is the instrument; the
collision is on the record.

### 2b. Six stale `inner_life.py` citations, all one cause

197 inserted +13/+22/+8 lines and everything below moved:
`:1056-1058` -> **`:1099-1101`** and `:849` -> **`:862`** in both the test
prose and `mind_views.py`'s own; `:1002` -> **`:1045`**; and `:986` was stale
**and false in the present tense** -- it claimed `_cap_cleared` writes
`Trigger(TRIGGER_QUIET, ...)`, which 197 changed. Past-tensed and dated rather
than deleted, keeping the substance: the series is **split at 2026-10-16**,
pre-cut rows carry `quiet_pressure` and are still what the view will be asked
to render, and the refusal is structural so it holds for both spellings.
`mind_views.py:927`'s `inner_life.py:80` was checked and **deliberately left**
-- 197 inserted at 93+, so it still lands on the sentence it quotes. All twelve
distinct citations across both files re-read at merge time. The
`mind_views.py` change is **comment-only**, checked mechanically: every added
and removed line in that file's diff is a `#:` comment.

---

## 3. The push, and a structural consequence nobody had named

The push gate refused first:

```
TREE DIRTY (1 lines) -- a push is a claim about a clean tree
```

**Cause, and it is not a mistake.** `tests/conftest.py:111`'s `live_out_dir`
fixture is session-scoped and writes one directory per pytest run under
`bench/08/live/<UTC stamp>/` (its docstring, `:112`). So **every suite run
dirties this tree by exactly one untracked directory**, and
`dirty-lines-after 1` in section 1b is the healthy reading, not a finding.

The artefact was **moved aside rather than committed**, so the pushed tree is
byte-identical to the receipted one:

```
ON ORIGIN 301ced098107fd6d6680ed2c8970a726f0db1e3d
tree      58977a56d1f42a8d88928de26c3c41a0474a958d   at 2026-10-16T09:49:32Z
```

Committing it instead would have pushed a tree no receipt covers, which is the
one thing the gate's sentence is about.

**The structural consequence, worth recording because it bounds how the next
receipt can be taken:** `receipt_mode.py` is **rc 2 REFUSED on a dirty tree**,
and a refusal takes FULL. A receipt leaves the tree dirty by construction.
Therefore **no two receipts can run back-to-back without committing that
artefact first** -- the second one's classifier refuses, and what it refuses on
is the first one's own healthy output. That is the same state-dependence
results 195 section 6c found one layer down, where an arm's verdict turned on
whether the fix had been committed yet.

---

## 4. The restart: the step line

| | |
|---|---|
| span | live tree `7c7ab1a9` -> `301ced09`, **54 commits**, clean ancestor |
| source in the span | **exactly 3 of 54**: 191 (`0eb6fefd`/`97c6bc7c`), 195 (`913facf1`), 197 (`8320883c`) |
| the four `.pth` sha256 prefixes | unchanged: `ecf7a632328ca39b` body, `74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7` perception |
| the files cited below | `curiosity.py`, `residents.py`, `inner_life.py`, `agenda.py` all **md5-match origin's blobs**; brain cwd is the live tree |
| quiet gate | **OPEN on all five clauses**, run bare with the exit captured before anything read it (no pipe) |
| his quiet | **24,093.17 s** since 03:10:04.567Z |
| clause 5 | courtesy WAIVED at 0 s by standing word |
| restart | issued 09:51:40Z; old pid 1964241, new pid 2538639, both units active |
| the marker | `brain_started` **2026-10-16T09:51:41.731Z** (previous 02:11:50.155Z) |
| after | `/health` 200; `prefix_warm` ran and ok, **17,600 of 17,617 cached** |
| knob read | `BRAIN_REST_CIRCADIAN=1`, from the new pid's `environ` |
| window cost | `nightly_window`'s in-flight pass **killed**; `briefing_fetch` outside; **0 of his turns** |
| first minute | 230 anchored stamped lines, **0 ERROR, 3 WARNING** |

**The md5 line is the instrument, not the commit log.** Prose about deployment
is not an instrument: what the process imported is established by the live
tree's blobs matching origin's, file by file for the four this landing cites.

**The knob is read as an ALLOWLIST, which changes what a reading of it means.**
`BRAIN_REST_CIRCADIAN` is resolved at
`brain/src/brain/turn/gates.py:442-443` by membership in
`("1","true","yes","on")` after `.strip().lower()`, so **a typo there is OFF
and silently OFF** -- `BRAIN_REST_CIRCADIAN=yes` is on, `=Y` is off, and
neither says so. One name was read from the new pid's environ; the rest of the
mind's knob surface is not evidence from this restart and is not claimed.

**The grid printed and did not hold, which is decision 77 working.** On the
receipt it printed `REFUSED ... earliest clean start 13:25:00Z`, and the
verdict read `NOTED (grid exit 95, no engine outage declared)`. The restart
went ahead on the measured cost rather than on the grid's refusal, and the
cost is the line above: one in-flight `nightly_window` pass (fired 08:45Z,
model call possibly in flight to 11:55Z) which **recovers at its own next fire,
2026-10-17T08:45:00Z**; `briefing_fetch` at 10:17Z, outside the window; and **0
of his turns, because he has not spoken since 03:10:04.567Z**.

**The first minute, counted and not quoted.** Over [09:51:41, 09:52:41) there
are 230 anchored stamped lines, against a non-zero all-time denominator of
**40,013** anchored lines -- so the 0 ERROR is a reading and not an empty
instrument. The three WARNINGs were chased **by logger**, which is what makes
them attributable: one `brain.mind_loop` "mind: mind_propose is not
registered" (the propose chain was superseded 2026-10-12, so this is the known
absence announcing itself at boot) and two `brain.body.gaze_relay` stale lines
(the relay cursor is reset by the restart, into an empty dark house at 02:51
local). Counts and logger names only; no line is printed here.

### 4a. The step line's one reading of 201, and it is only that

Two live facts were measured at the restart and **belong to 201**
(`docs/tasks/201-the-restless-need-is-damped-not-zeroed.md`), which gets its
own file; they are here as the step line's reading and nothing is concluded
from them:

* `/health.body.gaze_relay.policy.rest` reads `resting` **True**, `depth`
  **1.0**, `factor` **0.0**, `asleep` 4,577; `last_engaged_at`
  1792137410.463 held still for **118 minutes**.
* `restless_level` reads **0.0** at 117.9 minutes of disengagement with
  `quiet_hours` True, where **the ramp alone gives 0.3175** and the 0.6 floor
  needs 156.0 minutes.

A sampler `nightread201` is armed for it: a transient `--user` unit in its own
cgroup with a 19,800 s ceiling, writing
`~/bench-archive/201-nightread/night-20261016.tsv` **with a READ_FAILED
column**, so a failed read cannot be read back as an empty one.

---

## 5. 195's first row, 300.05 s after the marker

**2026-10-16T09:56:41.784Z**, the `mind_curiosity_decay` job's first fire --
300 s, declared at `mind/src/mind/residents.py:13`, and 300.05 s after the
marker to the hundredth.

Keys: `['abandoned','archived','at','decayed','event','open_after',
'open_before','over_cap','ts']`. Values: `decayed 22, open_before 22,
open_after 22, over_cap 0, abandoned 0, archived {}`.

**The comparability `curiosity.py`'s own comment intends holds, measured and
not assumed.** The state row `mind.curiosity_decay` at
`updated_at=09:56:41.783Z` carried `abandoned 0, decayed 22, over_cap 0` and
its own `at` 09:56:41.779Z -- the same pass's numbers, **1 ms apart**, which is
what the writer's comment at `mind/src/mind/curiosity.py:595-597` promises
("written AFTER the state row and before `_render`, so a reader comparing the
two sees the same pass's numbers").

**And the ledger row carries `open_before`/`open_after`, which the state row
does not.** That is the whole of 195: `open_before` is the denominator, and
without it a row of zeros cannot distinguish "nothing to do" from "nothing
there".

`over_cap 0` reads against the pre-190 series -- `02:16:50 over_cap 5 / NOT
READ / 02:26:50 over_cap 0` -- and is consistent with 190's repair holding.

**Privacy asserted, not trusted:** there is no key named `slug`, `subject` or
`text` on the row. A `curiosity.<slug>` key IS his content, which is why the
`state` table's keys are counted by prefix and never listed.

**An absence is decidable, which is the property that makes this row an
instrument.** The write is UNCONDITIONAL -- `curiosity.py:599-607`, inside a
try at `:598` that guards only the write and logs on failure at `:609` -- so a
missing row means **the job did not fire**, not "the job fired and had nothing
to say". That distinction is exactly what a row written only when something
decayed could never carry.

### 5a. The state row is already gone, and that is 195's point arriving early

Re-read at 10:0xZ: `mind.curiosity_decay` now reads `updated_at
2026-10-16T10:01:41.866Z` with its own `at` 10:01:41.780Z -- **the 09:56 pass's
state row has been overwritten by the 10:01 pass, five minutes later**, as a
300 s job must. The `curiosity.decay` ledger rows begin at 09:56:41.784Z and
continue on the 300 s grid -- 10:01:41.866Z, and a third that arrived while
this read was being taken, three all-time.

So within ten minutes of the publish, **the only surviving record of the 09:56
pass's `open_before`/`open_after` is the ledger row**. A primary source
overwritten on a schedule keeps no history, and the per-pass attribution the
state row looked like it held died at 10:01:41.

---

## 6. 197's rows read 0, and that is ABSENT and not zero

**The class, closed, with its denominator.** Six event names that 195 and 197
put into the writers read **0 rows all-time** on the pre-restart baseline of
**1,886,094** ledger rows, so a first appearance is unambiguous:

| name | 0 because | reads |
|---|---|---|
| `cap_cleared` (as a `mind.inner_life` trigger) | a cap episode must be reached and then close, and the hour has never reached the cap since 2026-10-15T15:39 | ABSENT |
| `blocked` (the key on a `mind.inner_life` row) | a trigger must fire **and be blocked**; `conversation_ended` is the only live trigger | ABSENT |
| `agenda.created` | the writer went live at 09:51:41.731Z and `collect` only logs idents it did not already hold | ARRIVING |
| `agenda.raised` | needs the faculty to keep another IDEA **and** an opening to raise it at | ARRIVING |
| `agenda.expired` | needs an item created **after** the writer went live to then expire | ARRIVING |
| `curiosity.drop` (195's sibling) | needs a decay pass that actually drops; `over_cap 0` and `abandoned 0` on both passes read | ABSENT |

**Filed as ARRIVING, not moved**, for the three agenda names: the faculty's
agenda history **begins** at 09:51:41.731Z and the 1,886,094 rows before it
carry none of them. A zero on a name whose writer is six minutes old is a
statement about the clock, not about the faculty; the distinction is only
decidable because the pre-restart baseline was taken before the restart and is
quoted here with its denominator. `curiosity.decay` is the one of the seven
that has fired, three times, and section 5 is its reading.

---

## 7. THE LOSS: 189's keep expired and was dropped 39.85 minutes before 197's writer went live

This is the most important thing in this file.

**189's keep is the one IDEA the inner life has ever successfully kept.** It
fired on the live robot at 2026-10-16T03:06:09.285Z (results 189 section 10b),
reached `save()`, and sat in `state.mind.agenda` as the only `inner_life`
item the agenda has ever held. Its arithmetic, from results 189: created
**03:05:50.955Z**, `shelf_life_s` **21600.0** (`IDEA_SHELF_LIFE_S`,
`inner_life.py:177`), so it expired **09:05:50.955Z**.

**It was dropped by the collect at 09:11:50.793Z**: `items 10 -> 9, added 9,
dropped 1`, with `items 10` at 08:41:50.696Z, 08:51:50.741Z and 09:01:50.722Z
and `items 9, dropped 0` at 09:21/09:31/09:41. 197's lifecycle writer went
live with the marker at **09:51:41.731Z**.

**39.85 minutes after the drop. 45.85 minutes after the expiry.**

What the store holds about it now:

* `agenda.created`, `agenda.raised` and `agenda.expired`: **0 rows all-time.**
* Ledger rows carrying an inner_life agenda origin, all-time: **0.**
* `state.mind.agenda`: **9 items**, origins loom 4, reverie 3, ritual 2 --
  **no `inner_life`**; moments `attentive_episode` 7, `arrival` 2; **0 of 9**
  with an expiry already past; 0 of 9 carrying a `raised` key.
* The only trace of the keep anywhere in the store is
  `agenda_collect.dropped=1` on the 09:11:50.793Z row. **A count with no
  identity**: not which item, not its origin, not its moment, not whether it
  was ever raised.

**The 189 audit note predicted this, in these words:** "after the expiry
nothing in the store will record that the item existed, its subject, its
moment, or whether it was ever raised." It was written as a durability gap
routed to the planning session; 197 is the repair; the repair missed the only
subject it has ever had by 39.85 minutes.

**What saves the FACT is the results file.** Results 189 holds the subject's
**LENGTH** (24 characters -- never the value; it is his words), the moment
`any`, `shelf_life_s` 21600.0 and `created_ts` 03:05:50.955Z. That is the
results-file-is-the-record rule earning its place in a way nothing else here
could: **the ROW is gone for good**, and the only reason the keep can still be
described at all is that somebody wrote the figures down in prose while the
row existed.

**Two consequences, recorded because they bound what the next reader may
conclude:**

1. **The faculty's agenda history begins at 09:51:41.731Z.** The 1,886,094
   rows before it carry none. Any rate, any lifecycle census, any "the agenda
   has never done X" taken over the whole ledger is reading a window that
   starts at the restart, and must say so.
2. **`agenda.raised` stays 0 until the faculty keeps another IDEA**, which
   with `conversation_ended` the only live trigger depends on **Ryan holding a
   conversation and ending it**. So the first `agenda.raised` row is not a
   matter of waiting; it is a matter of him talking to the robot. A zero on
   that name next week is still ABSENT.

---

## 8. A correction of my own: a typed epoch constant four hours off

My **first** computation of the gap in section 7 used a typed epoch constant
that was four hours wrong and read the expiry as **05:05Z**, which would have
put the drop before the expiry and made the whole section incoherent.

It was recomputed from a **known epoch/ISO pair taken out of the store itself**
-- the 09:56 decay row's own `at`, `1792144601.779 == 2026-10-16T09:56:41.779Z`
-- rather than from a constant I typed. The **45.85 / 39.85** figures in
section 7 are the checked ones.

The shape is the one this week keeps producing: a label (a constant I believed)
standing in for the arithmetic (a pair the store can prove). The cheap
discriminator was available the whole time and cost one query.

---

## 9. The audit rows

### 9.1 Row 11, the console's per-faculty views: BUILT -> live

The row kept its 184 and 188 narrative verbatim and its "scoped in the browser
only" sentence as the state **at 188**. The 191 clause moves from "BUILT, NOT
YET LIVE" to live on the 09:51:41.731Z marker, carrying the receipt
(`gates191d`, tree `58977a56`) and `97c6bc7c`'s two additions.

**Two citations inside that row were corrected in the same edit, by the same
cause as section 2b**: `97c6bc7c` added 46 lines to `mind_views.py`, so the
row's `mind_views.py:879` for `_is_pass` is now **`:907`** and
`mind_views.inner_life`'s `:952` is now **`:980`**; and its
`inner_life.py:1056-1058` for the counts inside `$.effects` is now
**`:1099-1101`**, 197's insertion. All three were right when written and were
moved by a later commit -- which is only catchable by re-reading at merge time,
and was.

### 9.2 Row 4.1, the inner life: 197's rows, the cut date, and the loss

The row keeps its whole existing narrative and takes a dated clause: 197 live
from the marker; `_blocked` now **writes** a row where the row says it writes
none; `_cap_cleared` writes `TRIGGER_CAP_CLEARED` and **not**
`Trigger(TRIGGER_QUIET, ...)`, with the series **split at 2026-10-16** so the
33 historical `quiet_pressure` rows still mean *the cap cleared*; the four new
row kinds at 0 with section 6's reasons; and **the loss**, which is the part of
this file the row most needs to carry.

**And the row's `inner_life.py` line numbers are re-anchored, every one of
them, by one cause.** The row was written in gx10-1's first-hour re-read of
189 against a tree where 197 was not yet merged; the restart merged it, and
197's +13/+22/+8 moved everything below. Corrected in the row: `:144` ->
**`:157`** (`PASSES_PER_HOUR = 6`, with the cap test at `:998`); `:120` ->
**`:133`** (`TRIGGER_SCENE` survives as a name); `:306-319` -> **`:319`** (the
`scene_change` arming row kept as a comment); `:355-359` -> **`:342`**
(`choose_trigger`, still with no `scene_change` branch); `:371` -> **`:384`**
(`restless {x} and quiet`); `:152` -> **`:165`** (`QUIET_FLOOR`), tested at
**`:379`**; `:164` -> **`:177`** (`IDEA_SHELF_LIFE_S`); `:909-928` -> **`:944`**
(`_blocked`); `:986` -> **`:1015`/`:1029`** (`_cap_cleared` and the trigger it
now writes); `_rows_since_sql`'s `:500-517` -> **`:513`**; and
`mind/src/mind/agenda.py:82-83` for `MOMENT_ANY` in `MOMENTS` -> **`:86-87`**.
`mood.py:1062-1090`, `:1091-1092`, `:1101` and `drives.py:199` were re-read and
**still land where the row says**.

### 9.3 Row 3.4, the agenda and its writers

Takes 197's lifecycle rows arriving at 0 from the marker, the 9 items with
their origins, and the loss's second consequence -- that the agenda's recorded
history starts at 09:51:41.731Z. The privacy constraint is stated in the row
because it is the reason the rows carry a **ref**: `Item.ident()` is
`origin:target:slug(subject)[:SUBJECT_CHARS]`
(`mind/src/mind/agenda.py:238`), which **is** readable English containing the
subject, so the lifecycle rows carry `ref_for(ident)` -- 16 hex characters of
its sha256, imported from `candidates` and not re-spelled, so these rows join
to the social row's `agenda_ref` rather than being a second hash of one id.

### 9.4 Row 6.2, curiosity

Takes 195's decay row's **first appearance, 2026-10-16T09:56:41.784Z**, the
keys, `open_before` as the denominator, `over_cap 0` against the pre-190
series, and section 5a: the state row is overwritten every 300 s and the
ledger row is the history. This is the reading results 195 said was gx10-1's
to take ("this box cannot take that reading because it has no store").

### 9.5 Row 5.2, needs (drives): deliberately left where it is

**The restart did not move it and I will not pretend it did.** Of the 54
commits, exactly three touch source, and none of them is `mood.py`,
`drives.py` or anything else that produces `$.drives`; the row's own subject --
the `$.drives` producer that 192 step 0a repaired and that went live with the
02:11:50.155Z restart -- is the same code it was this morning, and I have no
post-restart `mood_history` reading to add to it.

The 201 facts in section 4a are *about* drives, and they are not a correction
to this row: 5.2 claims the series exists, is non-empty and moves, and nothing
measured today contradicts any of the three. Nor do they contradict 4.1's
"the floor is REACHABLE at 156 minutes of disengagement **outside quiet
hours**", which already carries the qualifier that makes today's
`restless_level` 0.0 at 117.9 minutes consistent with it. Whether the level is
damped or zeroed inside quiet hours -- which is what `ramp` 0.3175 against a
reading of 0.0 actually poses -- **is 201's question and 201's file**. A row
moved on a reading that belongs to another task is how a measurement gets
quoted out of the only context that bounds it.

---

## 10. What is owed after this

* **Brief step 4's first look**, which is the page's first execution anywhere:
  the newest pass collapsed, expand works, nothing of his session changes.
  Not taken; section 0 says why it could not have been taken before the
  restart.
* **`bench/08/live/20261016T094015Z/`** is still untracked in the worktree
  this file was written in, deliberately: it is the receipt's own artefact and
  Ryan commits it. Until it is committed, section 3's structural note applies
  -- the next receipt's classifier refuses on the dirty tree.
* **201's own file**, carrying section 4a's two facts and the sampler's night.
* **The first `agenda.raised` row**, which section 7 consequence 2 says is
  waiting on a conversation and not on time.

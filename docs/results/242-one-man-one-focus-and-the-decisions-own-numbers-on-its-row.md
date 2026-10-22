# Results 242: one man, one focus, and the decision's own numbers on its row

Box: **gx10-2** (build); **gx10-1** publishes. Worker: the gx10-2 session,
2026-10-22. Brief:
`docs/tasks/242-one-man-one-focus-and-the-decision-s-own-numbers-on-its-row.md`.
Serves `docs/architecture/personality.md` **sections 3.1 and 3.2**, and
section 14's rule.

**Audit rows annotated:** section 3.1 (the gaze policy follows the person) and
section 3.2 (openness), both with 242 IS IN THE TREE, NOT YET LIVE.

---

## 1. Step 0: the premises, and the four that do not reproduce as written

Every `file:line` re-read against the base this work started from
(`8aaff2fb`).

### 1.1 Reproduces

| premise | where | reading |
|---|---|---|
| `focus_keys` raises every present key | `moment.py:301-350` | arm 3, and the caller passes `resolved=()` (`:3039`), so arms 2 and 3 carry every turn |
| `render`'s two Follow arms | `moment.py:442` (ENGAGED + who), `:446` (TRAILING band + who) | both |
| the focus map is pruned **nowhere** | `moment.py` | written by `note` (`:1090`), `migrate` (`:1133`) and `load` (`:1618`); popped ONLY by a migration (`:1124`) |
| `social.openness.why` collapses two cases | `moment.py:1486-1490` | four arms, the last two both the literal `focus` |
| `social.gaze_policy` carries no `best_f` | `app.py:1977-1984` | the row is `describe(policy)` plus `from`, nothing else |
| the aside counters have no row | `gaze_policy.py:667-684`, `:1548` | five counters on `DriverCounts`, published by `snapshot()`'s `dict(self.counts.__dict__)` to `/health` and to no row |
| `best_who`/`best_f` are on no row | `moment.py` `describe()` | `/health` only |

### 1.2 Does NOT reproduce: the mechanism of `best_focus`'s wrong answer

The brief says his turn raises every key to 1.0 "so duplicate keys of one man
all sit at 1.0 and `best_focus`'s max is decided by whichever was raised
last". **The effect is right and the mechanism is not, and the difference
decides the fix.**

`best_focus` (`moment.py:1063-1070`) compared DECAYED levels with a strict
`>`, and `focus_of` decays the stored value from its own raise instant. So two
keys raised by one turn never sit at 1.0 together: the later raise is simply
worth more NOW. The brief's own `/health` reading says so -- `anon:450ed9` at
0.3268 against `id:Ryan` at 0.3086, raise instants 33 s apart, not a tie. And
on an EXACT tie the strict `>` keeps the FIRST key in `present`'s order, not
the last raised.

**Why it matters:** a preference written as a tie-break on float equality
would almost never fire in production, and the one place it would fire is a
frozen test clock -- green offline, absent in the field, which is the
2026-10-03 clock-domain shape. So the fix orders on the BAND, which is the
quantity every consumer actually acts on, and the arms put the duplicate
handle's level strictly ABOVE the named key's inside one band.

### 1.3 Does NOT reproduce: there is no periodic relay row

The brief offers "the relay's periodic row (or a new one, the worker's call)".
There is no periodic row. The only relay row is `body.gaze_drop`
(`gaze_relay.py:930-985`), written **on CHANGE of the drop state** with
`return None` otherwise, so a healthy feed that never drops writes no row for
hours and the window a reader asks about has none. `ReachWindow` rolls a real
window and publishes it to `/health` alone. **A new row it is**, and the
checking is the reason rather than the preference.

### 1.4 Does NOT reproduce: there is no resolution to narrow the raise by

Step 1 asks the raise to skip a bare key "the roster or `entities` resolves to
the same person". Nothing can resolve it:

* `people.entity_key` (`people.py:463`) is a **LADDER OVER ONE TRACK** --
  `id:<name>` else `anon:<pid>` else `tr:<track_id>`. One entity has one key,
  so two keys for one man are two ENTITIES, and `tr:` is the **no-pid rung by
  construction**. There is no pid to join on.
* The join that would make an unembedded track Ryan's face is **brief 241's
  subject and perception's**.
* And the row this module actually reads carries less still: `scene.person`
  (`scene.py:300-326`) publishes `who` and `identity`, and `identity` is the
  **CLASS**, never a name and never a pid. `_raise_focus` is handed the
  scene's `people` (`moment.py:2078`), not `room_now`'s roster.

So the discriminator in hand is the RUNG, and the raise is narrowed by it.
Section 3.1 states the cost of that, which is real.

### 1.5 Found while reading: `bearing_deg` was undeclared for three days

`GAZE_POLICY_KEYS` (`social/rows.py:36`) held six names and
`Brain._gaze_aside_row` (task 226) writes a seventh, `bearing_deg`, on every
aside row. The round-trip arm (`test_social_gaze_policy.py:474`) is a
CONTAINMENT (`<=`) **and drives only `_gaze_policy_row`**, so an undeclared
key on a row kind the arm never produces is invisible in both directions. 242
declares it and adds the arm that drives the aside writer.

### 1.6 The brain had no rung helper and two partial spellings

The brain does not import `perception` (checked: zero imports), so
`people.key_rung` is unreachable from the decider. `brain/tools/enrolment.py`
already spelled `anon:` (`:201`) and `id:` (`:209`) -- two of three, with no
`tr:` -- and the social layer compared no rung at all. Section 2.2a records
where the new declaration lives and why it is not in both key modules.

---

## 2. Step 1: one man, one focus

### 2.1 The raise, by rung (`focus_keys` arm 2a)

When any present key is on the `id:` rung, a turn's raise goes to **the `id:`
keys only**. Arms 1 (the roster's own resolution) and 2 (exactly one person
present) are untouched and still come first, and when **no** `id:` key is
present arm 3 carries every present key exactly as before -- 224's case and
the brief's own clause.

**THE COST, STATED, BECAUSE IT IS REAL.** A genuine second person standing on
a bare key does not get their `F` raised by Ryan's turn. That is the smaller
error in both directions:

* `F` is the robot's engagement with a PERSON and his turn is evidence about
  HIM; arm 3's premise ("a conversation in a room, where the robot is in it
  with all of them") is the group reading and it is false for a house with one
  man under three handles;
* a stranger still earns raises from their **own looks** --
  `_raise_for_looks` is per roster entry and keyed by the entry's own `who`;
* and the moment either of them speaks, the diarizer resolution arm 1 is
  waiting for resolves it properly.

Against: the error this replaces aims the head at a stale `tr:` bearing for a
quarter of a conversation, **every time**, in a house with one man in it.

### 2.2 The decision: band, then rung, then `F`

`best_focus` now orders on `(band, rung, f)`:

* **band first**, so a genuinely engaged second person in the high band still
  outranks a forgotten `id:` key decayed to silence. A rung-dominant rule
  would pin the head on a named person the robot had not spoken to in twenty
  minutes while somebody else was talking to it -- the same fault with the
  sign flipped, and an arm drives exactly that case.
* **rung second**, so inside one band the strongest handle wins and a
  duplicate key can never take the head off `id:Ryan`.
* **`F` last**, which is what it was. Because `band` is monotone in `f`, this
  is the SAME order as `f` alone everywhere except where the rung intervenes
  inside one band -- which is the whole intended change and nothing else.

Two details that are not decoration:

* **`f > 0.0` keeps the old reading exactly.** The pre-242 loop seeded at 0.0
  with a strict `>`, so a roster of keys holding no level returned
  `(None, 0.0)` -- and `describe()`'s own block names that None as the reading
  that says the ROSTER was empty rather than the levels. A comparison seeded
  below zero would have made every present key a candidate and retired that
  instrument in silence. Pinned.
* **an unrecognised key ranks below every real rung** (`key_rung` returns -1,
  not a raise), so a key the ladder cannot read never wins by being
  unreadable.

The brain-side `rows.key_rung` reads `row_keys.KEY_RUNG_PREFIXES`, declared in
**both** key modules (so `test_the_two_keys_modules_agree` holds the halves
equal) and pinned against `people.key_rung`'s own ORDERING by a new arm --
the `ROSTER_STATUS_UNKNOWN_STABLE` arrangement. The arm pins the order and not
the numbers, because perception's `key_rung` counts up from the bottom for a
MIGRATION DIRECTION and this one counts for a PREFERENCE: two deliberately
different quantities, no number crossing the boundary. `enrolment.py`'s two
older spellings are pinned equal rather than re-pointed, so a drift fails
instead of becoming a fourth ladder.

### 2.2a A deviation recorded: the ladder is NOT mirrored into perception

"A new row key lands in both modules in one commit" is the standing rule, and
`KEY_RUNG_PREFIXES` is declared in `brain/row_keys.py` alone. The reason is
that **it is not a row key and perception already holds the ladder**:
`people._RUNGS` behind `key_rung` is the real one, so a copy on that side
would be a fourth spelling with no reader there -- the no-reader fault from
the declaration end, in a commit written to remove a third spelling.

The pin is therefore aimed at the OWNER instead of a mirror: the new arm
drives `people.key_rung` AND `rows.key_rung` over the declared prefixes and
requires the same ORDER from both, which is one step closer to the thing that
would actually be a fault than two tables compared to each other. It also
asserts the mirror is ABSENT, so a later reader cannot read the omission as
forgetfulness. `brain.row_keys.BODY_GAZE_DROP_EVENT` is the precedent: a
brain-side row's keys have lived in the brain's module alone since task 168.

**The receipt mode is a consequence of this and not its reason, and it is
stated because it is a real cost either way.** The first cut of 242 did mirror
the constant, and `tools/receipt_mode.py` then classified the span **FULL**
("perception/src/perception/row_keys.py is under perception/"), a five-gate
receipt with an engine stop -- for a constant perception would never read.
With the mirror dropped the classifier reads **LIGHT**, which is what brief
242 expected. The engineering argument above stands on its own; the 58
minutes are what made it worth checking rather than assuming.

### 2.3 The prune, and the bound named from a level

A key goes when it is **absent from `present` AND its decayed level is under
`FOCUS_TRAILING_F`**.

**The bound is a LEVEL, not an age, and it is derived.** The brief asks for
"longer than the focus half-life"; a time bound has to assume what the raise
was worth, and both `migrate` and `load` install levels that are already
decayed. `FOCUS_TRAILING_F` (0.25) is the lowest level any consumer acts on:
`render`'s second Follow arm is the last thing that reads a level at all,
`band()` calls everything under it `silent`, and `hold_window_s` is written
against exactly that edge. From a 1.0 raise that edge is **814.1 s, two
half-lives (407.07 s)** -- so the brief's bound is met and exceeded with no
second constant to keep in step.

**"Gone AND spent" is a conjunction and neither half is redundant**, each with
its own arm: a present person is allowed to decay to silence and come back on
their next word (dropping them would cost them their history mid-room), and an
absent key that is still worth something is a person who stepped out of frame
for a breath.

`_bands` is pruned with `_focus`, which is `migrate`'s own argument: a band
left behind makes the next tick write a `social.focus` row about an edge the
person never crossed.

It runs at the top of `tick`, which **cannot change a decision** -- every key
it drops is absent from `present` and below every edge -- so the order was
free to choose and is chosen for the reader: `/health`'s focus map and the
tick's `best_who` are then the same set of keys. `focus_pruned` is on
`describe()`, because a prune with no counter is a silent one and a large map
beside a dead prune must not read like a busy room.

---

## 3. Step 2: the decision's numbers on its row

### 3.1 `social.gaze_policy`

Both writers -- `_gaze_policy_row` and `_gaze_aside_row`, so a row that says
the head looked AWAY says who it was looking at -- now carry `best_who`,
`best_f`, `best_band` and `present_n`, read through one new method,
`Moment.gaze_decision()`.

* **One method, not three `getattr`s at the writer.** The writer reaches the
  moment LATE-BOUND (`_aside_band`'s arrangement: the social block is built far
  below the relay), and a `getattr` with a safe default over a duck-typed
  object is what read `rest_factor` 1.0 for ever on 2026-10-14 -- it can never
  report ABSENT.
* **And the absent case writes NOTHING rather than zeros.** With
  `BRAIN_SOCIAL_MOMENT=0` there is no decider, and `best_f: 0.0` beside
  `policy: follow` would read as a decision taken at zero focus. Pinned by its
  own arm.
* `best_band` is derived at the row and never stored, so it cannot disagree
  with `best_f` on the same row.
* `present_n` is a SIZE and never the keys. It is the denominator the
  124-key reading needed.
* Privacy: `best_who` is a ROSTER KEY, which `scene.person`'s own rule admits
  on a `social` row, and this row already carried `who` from `describe()`.

### 3.2 `social.openness.why`

The last two arms were both `focus`. They are now `below_edge` (somebody is
here and under the edge) and `nobody_present` (an empty room), from the same
`bool(present)` the openness table was just decided on. `OPENNESS_WHYS` is
declared as the closed vocabulary -- `MIGRATION_DIRECTIONS`' rule, so a
producer cannot add a sixth word in silence -- and the arm that checks it
**drives the tick** over the states it can reach rather than asserting from
the constant, so the declaration answers for the writer. `activity` stays in
the set although `OPENNESS_ABSORBED` is unreachable today (`interruptible` is
telemetry by ruling), which is exactly where a wrong value waits through a
green gate.

### 3.3 `body.gaze_asides`: a new row, periodic and unconditional

`AsideWindow` in `gaze_relay.py`, ticked from the real `poll` after the drop
watch, writing through the same ledger sink.

**PERIODIC AND UNCONDITIONAL, which is the opposite rule to `body.gaze_drop`'s
and for the opposite reason.** The drop watch writes on change because at
~8 Hz a per-poll row is 691,200 a day. Here the unit IS the window: one row
per window, written whether anything moved or not, because **five zeros and NO
row must not read alike** -- an on-change rule would make "the head had no
reason to look away" and "the instrument stopped" the same silence, which is
the free zero this project keeps paying for. An absent row is a dead writer.

**The window is DERIVED from the cadence it measures.**
`ASIDE_WINDOW_S = GLANCE_ASIDE_HIGH_S[1] * ASIDE_WINDOW_PERIODS` = 40.0 x 8.0
= **320 s**, about 270 rows a day. A window shorter than a few aside periods
has an uninformative zero: at the slow end of the engaged band one aside is
due every 40 s, so a 40 s window of zeros says nothing. Ryan moving the bands
moves the window with them, which is deviation 1's rule.

It lives in `social/rows.py` and is **handed down** to the relay, because
`body/` must not import `social/` (`gaze_relay.py:468`, `:1645`,
`gaze_policy.py:716`) and a default inside the relay would be a second copy of
Ryan's own constant -- `GazePolicyDriver.aside_dwell`'s own reasoning, followed
rather than re-decided. `aside_window_s=None` (every caller that is not
`app.py`) means no window and no row, so a brain without the social layer
behaves exactly as before, and `/health` reads `null`, which says INERT rather
than quiet.

The row carries the five counters as deltas, the window's **measured** length
beside its nominal one (a relay whose poll loop stalled closes a long window),
the boot-wide `asides` total, and the window's own sequence number, so a lost
row is visible without a timestamp join. `GAZE_ASIDES_WRITES` is an
**EQUALITY** set -- which `GAZE_POLICY_KEYS` cannot be, since its two writers
carry different subsets by design, and which is why `bearing_deg` went
undeclared there for three days.

A counter that RESET re-baselines and is counted (`resets`), `DropWatch`'s own
case: `GazeRelay.policy` can be replaced wholesale, which starts a fresh
`DriverCounts` at zero and would otherwise read every delta negative for the
rest of the process.

---

## 4. Step 3: the tests

`tests/rules/test_social_one_focus.py`, **31 arms, all passing**, plus one new
arm in `tests/rules/test_row_keys.py` and two existing files re-pointed
(section 4.2).

The arms the brief asks for, and the ones the reading added:

* **the headline**, parametrized over all **six** orders of his three handles:
  the decision follows `id:Ryan` in every one. Each arm asserts the state it
  is about before the outcome -- all three levels in ONE band and the LAST
  raised strictly the highest -- so a rule reading `F` alone would answer
  `order[-1]` and only a rung preference answers `id:`. Both `present` orders
  too, so nobody mistakes it for an arm about the old strict `>`.
* **the reverse-apply**: the pre-242 `best_focus` body restored verbatim
  (`max` over `F`, strict `>`) follows `anon:450ed9` on the same fixture --
  **the live defect, not a mutant of the fix**.
* a lone unresolved `tr:` is still followed, and so is a room of strangers.
* an engaged stranger still outranks a forgotten named key (band before rung).
* an empty roster and a roster with no levels both read `None`.
* the prune: gone and spent goes; present stays whatever its level; absent but
  still worth something stays; and the real `tick` prunes.
* `nobody_present` and `below_edge` are two words, and every `why` a tick can
  write is in the declared set.
* the rows, **built by calling the writer** with a real `Moment` behind it, the
  aside row's `bearing_deg`, and the no-decider case carrying no fields.
* the aside window: equality against the declared keys, a quiet window writing
  a row of zeros, a reset re-baselining, the row written **through the real
  `poll`** (a class driven alone says nothing about whether anything ticks it
  -- `box_census.sh`'s shape), an inert relay, and a ledger that raises not
  stopping the poll.
* **the CALLER, end to end**: `MomentTask._raise_focus` with his three handles
  present raises exactly one key and the real `Moment.tick` pushes
  `Follow('id:Ryan')`. A fix's test drives the consumer that motivated the
  fix; `focus_keys`' own round trip agreed with the helper before 242 as
  readily as after.

### 4.1 Three faults in my own instruments, all caught by a red

1. The three row arms built a stub owner without `_gaze_decision` and read
   `AttributeError`. Fixed by binding `Brain`'s **real** method to the stub, so
   the arm drives the method and not a double of it.
2. `GazeRelay.snapshot()` takes `now`, not `at`, and publishes under
   `reaching`, not `reach`. Two wrong guesses at a surface in one arm -- the
   key-list-first rule, which I did not follow.
3. The first `best_focus` rewrite seeded its comparison below zero, which made
   every present key a candidate and would have retired `best_who`'s
   documented None reading in silence. Caught before the run by reading the
   docstring of the instrument I was about to change; it now has its own arm.

### 4.2 Two existing arms changed deliberately, neither relaxed

* `test_social_focus_raise.py::test_THE_THREE_ARMS_OF_THE_KEY_CHOICE` asserted
  arm 3 returning all three of his handles -- **which is the live defect**. The
  assertion is MOVED to the input arm 3 still owns (a room with no named person
  in it) rather than weakened, with 242's measurement and the new file named
  at the line, and its sibling (a two-key resolution falling through to arm 3)
  re-pointed at arm 2a.
* `test_social_gaze_policy.py::test_every_policy_change_writes_one_social_row_with_kinds_and_no_bearing`
  read **zero rows** when 242 landed, because its stub owner lacks
  `_gaze_decision` and `GazePolicyDriver.set` swallows an `on_change` that
  raises. Fixed the same way as (1), with the mechanism recorded at the line:
  **a row writer that raises on this seam is a silence, not a red.**

---

## 4.3 gates242 went RED, and the red was 234's arm, not 242's code

`sum-of-exits 2 over 2 gates: lint 0 test 2`. **One failure in 9,701**, and
nothing of 242's or the robot's:

```
tests/test_four_gates.py::test_A_DECLARED_OUTAGE_REFUSES_WHEN_THE_CONTAINER_IS_RUNNING
REFUSING: --engine-outage tier-a was declared, and this span classifies LIGHT.
```

The arm drives the real `four_gates.sh` with a stub docker reporting a RUNNING
container and asserts exit 2 plus `IS RUNNING` on stdout. It got exit 2 **for
the wrong reason** — the script refused because 242's own span is LIGHT — so
`returncode == 2` passed and only the string assertion caught that the arm had
never reached the branch it is about.

**THE MECHANISM IS 195's, AND THE ARM IS MINE FROM 234.** 193 made the gate
list a function of the working tree's own diff; 195 found eleven arms here
inheriting whatever this repo's current span classified as and built the
`FOUR_GATES_MODE_TOOL` seam, whose helper's docstring states the rule in bold:
*every arm that drives the script needs one*. 234's `_run_gates` helper, which
I wrote on 2026-10-19 **in the same task whose results file quotes 195's
lesson**, builds its env as `{**os.environ, "PATH": ...}` and pins no mode. Its
three arms have inherited the live classification ever since.

**They passed for three days because 234's span touched `four_gates.sh` and so
classified FULL — the classifier classifying a change to itself.** That is
`_mode_tool`'s own phrase ("deterministic by accident") about a different arm
two hundred lines up. **242 is the first LIGHT span since 234 landed**, so this
is the first run that could have exposed it, and the receipt is what did.

The generalisation is worth more than the repair: **any arm driving a
diff-selected tool is deterministic only while the span under test happens to
select the branch the arm wants, and the landing that introduces such a tool is
structurally the span most likely to select the expensive branch.** The tool
and its tests live in one span, so the tool's own landing cannot exercise the
other branch.

### 4.3.1 The repair, and the guard 195's lesson asked for and never left

1. `_run_gates` takes `mode="FULL"` and pins `FOUR_GATES_MODE_TOOL`. FULL
   because it is the mode those three arms were written under and the only one
   in which `--engine-outage` means anything —
   `test_A_LIGHT_RECEIPT_REFUSES_A_DECLARED_ENGINE_OUTAGE` already owns the
   LIGHT case **and pins its own mode, which is why it was green throughout.**
2. `test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE`: an AST walk
   requiring every site that takes a RECEIPT to pin the mode. Driven RED
   against the unfixed helper first (1 of 5 sites), then green.

**THE GUARD'S FIRST TWO VERSIONS WERE WORSE THAN THE DEFECT, which is the part
worth keeping.** Version 1 reported **six** faults and four were its own:

* it judged every `subprocess.run` of the script, including `bash -n` and the
  two `--nvrm-*` readings, which never reach the classifier at all. Fixed by
  discriminating on the ROUTE from the call's own argv — the script has exactly
  three routes in its usage header — rather than on a list of arm names a
  reader would maintain.
* it missed that `env=_stub_make(tmp_path)` names the key inside the helper,
  so two correctly pinned arms read as faults. Fixed by resolving the env ONE
  HOP into the helper it calls.
* and `sh(*args)` splats its argv, so its definition carries no route; its
  route is its CALLERS', every one of which passes `--nvrm-*`. Fixed by a
  second hop outward.

**And its denominator assertion was wrong and caught itself.** I asserted the
walk must find ≥ 8 receipt sites, from a grep of `_mode_tool(` occurrences —
which counts the helper's own definition and two env dicts, not call sites. The
real figure is 5 (four pinned by hand plus `_run_gates`). A checker's verdict
is worth nothing until its count agrees with what is known to be there, and
here the count disagreed and said so. The arm now asserts three denominators:
receipt sites found, at least one site exempted (so the route predicate
discriminates), and at least four reading as PINNED (so the pin detector is not
the broken thing).

A guard reporting four false positives beside one real one teaches the next
reader to weaken it, which is how a pin for a band edge came to be falsified by
an unrelated loop.

### 4.3.2 One finding NOT repaired here, and why

Re-running the gates file by hand went red on a different arm,
`test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE`,
with `assert "pytest" in ln` against
`MIDGATE-OWN pid=… argv[0..2]=uv run --no-sync`.

**That was my own invocation form and not a defect**: I was running
`uv run --no-sync python -m pytest` and the gate runs `$(UV) run pytest`
(`Makefile:69`), so `pytest` sat past the row's three-token display window.
Checked at the matcher rather than inferred: `box_census.sh`'s `-m` scan runs
from `start` to end-of-argv, so it **does** match that form — the census is not
blind, only its printed evidence line is. 106 of 106 pass under the gate's own
invocation.

But the receipt's own evidence row can therefore print a matched process
without showing the token that matched it, for exactly the wrapper forms the
matcher was extended to catch — evidence that omits the reason it is evidence.

**CONFIRMED AT THE CODE BY gx10-1** (2026-10-22, who would not take it on a
reading because it is their own receipt's precondition): `four_gates.sh:349`
and `:372` both print `argv[0..2]`, under a comment at `:369` reading
"argv[0..2] AND NO MORE" — so the truncation is a decision, not an oversight.
gx10-1's framing of the consequence is better than mine and is the candidate's
first line: **the printed evidence line is narrowest exactly where the matcher
is widest.** The window can show why a row matched for the three forms that
match inside three tokens (`pytest …`, `python pytest …`, `uv run pytest`) and
**structurally cannot** for the `-m` forms the matcher was extended to catch,
because there the matching token is at argv[3] or beyond. A reader checking
"does this row really name a pytest?" against the printed tokens concludes it
does not. The row is right and its evidence is unreadable.

They also settled why the header misleads: its "the `-m` scan is ANCHORED ON
argv[0]" fixes where the scan BEGINS — the real defence against awk's flat
field splitting — and says nothing about how far it reads.

**THE REPAIR IS NOT "WIDEN IT", and the candidate says so**, because that is
what a later reader tries first: printing whole command lines into a receipt is
what the truncation exists to prevent. The shape is to print the **matched
token and its index** beside the window.

**Not repaired in 242**: it is `tools/four_gates.sh`, which is shared test
infrastructure, so touching it would reclassify this span FULL for an unrelated
improvement. Raised to the planning session as a brief candidate instead.

**And the operational half is adopted on both boxes now**, which is worth more
than the repair would have been: **if a census row shows three tokens with no
`pytest` among them, believe the ROW and disbelieve the WINDOW.** That is the
opposite of the instinct, and it is the instinct that cost me a reading here.

And the lesson for this box: **run the suite the way the gate runs it.** A
local invocation that differs from the gate's produces reds the gate will not
have and hides none that it will.

## 5. Step 4 is gx10-1's, and what to read

Over his next exchange: `who` on the pose rows reading `id:Ryan` for the whole
of his presence (the 70.3 percent against 100), the focus map's SIZE on
`/health.social.moment.focus` beside `focus_pruned`, and the new fields on the
decision rows.

Two readings this landing makes possible that were not:

* `social.gaze_policy` now answers "what did the decider see" without a
  reconstruction -- `best_who`, `best_f`, `best_band`, `present_n` on every
  policy change and every aside.
* `body.gaze_asides` gives a PAST window the five-way delta, so "the head
  never looked away during that exchange" has a cause rather than one zero.
  The first such row is 320 s after the publish; its `windows` counter starts
  at 1, so a reader can tell the first window from a lost row.

---

## 6. Owed

* **The publish and step 4 -- gx10-1's.** Nothing of 242 is live on any box
  until its gated restart.
* **Sections 3.1 and 3.2's prose** is the planning session's; the audit rows
  are annotated here.
* **The `tr:`-to-`id:` join is not fixed and is not fixable brain-side**
  (section 1.4). 242 stops a duplicate handle capturing the head; it does not
  make the brain know the track is his face. That is brief 241's.
* One thing this does NOT change: `focus_keys` arm 1 is still dormant, because
  the roster still resolves no diarizer tag to a person key. 242 adds a rung
  preference for want of that resolution, not instead of it.

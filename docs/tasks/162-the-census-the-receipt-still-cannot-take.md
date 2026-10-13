# Task 162: the census the receipt still cannot take (gx10-1)

Box: gx10-1. Results: `docs/results/162-the-census-the-receipt-still-cannot-take.md`.
Sequenced AFTER 161 (`11191c2a`, on `origin/main`, verified by
`git merge-base --is-ancestor 11191c2a origin/main`). Every citation below was
read in the hour this brief was written, at that commit.

## AUTHORSHIP, AND IT IS NOT A FORMALITY

**This brief was drafted by the gx10-1 WORKER SESSION. It is a DRAFT FOR ITS
AUTHOR'S REVIEW, not a published decision.** Every design choice in it is
marked **THE WORKER'S PROPOSAL** and is open to being overruled by the author
or by the planning session.

Nothing here is Ryan's. He has not seen it. Two things only are the planning
session's, and they are marked **RULED (planning, 2026-10-13)** where they
appear — the two rulings of the 17:07Z handoff entry, which are quoted and not
paraphrased. Their SCOPE is the ruling; the SHAPE of each fix is still the
worker's proposal.

**One thing is the AUTHOR's own ruling on this draft** and is marked **RULED
(the author, 2026-10-13)**: item 3's refusal is a mode and not an environment
handle. That is the gx10-1 worker session ruling on its own brief, which is its
to do; it is neither Ryan's word nor the planning session's, and this file does
not let it borrow either's weight. Everything else in this revision —
item 1's reduction, item 2's structural framing of the zero denominators, the
three bounds, and the item 3 / item 7 resolution — is the same session's, on
its own measurements.

The reason this section exists: 161's own brief was written in the first person
("I decide", "tell me"), and the results file's first draft attributed NINE of
the worker's decisions to Ryan, including one that overrode the planning
session's brief, on a task Ryan had never seen. **A brief written in the first
person hands its author's authority to whoever reads it** (CLAUDE.md,
2026-10-13). So this one names its author in the third person throughout and
calls its own proposals proposals.

## Why

161 wired the census and said, in its own results, what it could not close.
This brief is that residue plus five things measured on 161's first real
receipt. The common shape across all seven items: **an instrument whose zero
has no non-zero control is an empty instrument, and it passes by construction.**

The rule is stated once here and referenced by number below:

> **A zero with no non-zero control means ABSENT, not clean. An instrument
> that prints nothing is not a zero.** (CLAUDE.md: "An empty instrument exits
> 0"; "A blind control means ABSENT, not zero".) **Item 2 IS this lesson,
> found in a brand-new instrument on its first real run.**

And the house rule for every item's fix: **a closed count beats a shape to
watch for.** Where an item is about a class of call sites, gates or
invocations, the fix reports `N of M` with the denominator and the search that
produced it, printed on the receipt's own face.

## THE TWO PROPERTIES NOTHING IN 162 MAY BREAK

Carried forward verbatim, because a proposal that breaks either is wrong:

1. **`tools/four_gates.sh:18`: "This file does not touch the engine; stopping
   it is the caller's business."** The engine stop, the armed restart guard and
   the restart on any exit — including a 97 — are the CALLER's
   (`window_receipt.sh`). 161 decision 1 settled this and it stands. No item
   below adds an engine touch to this file.

2. **The script's own exit is NOT a second witness to `sum-of-exits`.** Since
   `9f4c279e` (committer stamp 2026-10-13T00:53:35Z; its author stamp is 3 h 07 m
   earlier and is not when it landed) the verdict line at `four_gates.sh:521`
   is PRINTED from `$rcs` and the status at `:572` (`test "$rcs" -eq 0 || exit 1`)
   is COMPUTED from `$rcs`. They are one instrument with two spellings and they
   go clean together. Chaining on the exit guards against a chainer that forgets
   to parse; against a miscounted `$rcs` it guards nothing. **Agreement between
   two readings of one quantity is not corroboration.** No item below treats
   the exit as evidence about the line or vice versa.

## EXIT CODES, AND WHY NO ITEM HERE ADDS ONE

The script's codes today: **0** green, **1** a red gate, **97** a census VOID
(`four_gates.sh:373`, `:477`), **96** the caller's stale-pin refusal (not
emitted by this file).

**A 97 and a 1 both satisfy `!= 0`, so a chaining caller cannot tell them
apart.** A red means the tree is wrong; a void means the measurement is
worthless and says nothing about the tree. The discriminator is the `VOID:`
line in the receipt (`:211`, `:232`), exactly as `sum-of-exits N over K gates`
is the discriminator for the sum.

**THE WORKER'S PROPOSAL: 162 adds NO new exit code.** Every new refusal below
exits 97 and is told from the others by its own `VOID:` line, which is a
string a reader greps and a code is not. If the author wants a distinct code
for any of them, the rule is that it arrives with its own discriminator line
and with the push gate taught to read it; that cost is the argument against.

---

## Item 1 — THE REPLAY CHILD'S CENSUS PRECONDITION IS NOT ESTABLISHED BY A BRACKET

**Claim: CONFIRMED. REDUCED DELIBERATELY: 161's results §2c already names this
item, both of its Makefile sites and the make-exit-2 obstacle, and hands it to
gx10-1 ("The two one-line sites are named above if gx10-1 takes it"). This item
does not restate any of that.** What is here is the three things 161 does not
have — the invocation denominator, the measured gaps, and a fix shape — because
**those numbers are load-bearing for item 2** and that is why the item stays
rather than becoming a pointer.

### Verified, only what the numbers below rest on

* `Makefile:52` `pytest -m "not replay"` and `Makefile:54` `pytest -m replay` —
  two pytest invocations in the `test` target, on separate recipe lines
  (`:51`, `:52`, `:54`). `Makefile:130` is the same arm again inside
  `test-orders`, after `tools/test_orders.py` at `:125-128`.
* `tools/test_orders.py:199` runs a baseline `pytest --collect-only`; `:218`
  runs one pytest per order (3 by `ORDERS ?= 3`, `Makefile:123`).
* `Makefile:226` runs one whole-suite pytest per offset, three offsets
  (`for d in 30 180 400`, `:223`).
* `four_gates.sh:373` `census before "$g" || exit 97` and `:381`
  `census after "$g"` — **the bracket is per `make` invocation, nothing finer.**

**ONE THING 161 DOES NOT NAME: a gate target that gets past per-step failure by
construction.** `test-clock` (`Makefile:223-241`) is ONE recipe line with its
own accumulator — `rc=0; for d in …; do … || rc=1; done; … exit $$rc` — so a
failing offset does not abort the target and all three whole-suite invocations
run regardless. **One bracket spans three pytest runs.** (`test` and
`test-orders` do abort at the first non-zero recipe line, so their replay arms
are reached only on a green suite — still as second processes, minutes later.)
The reverse direction, which bites any fix, is 161 §2c's and is not restated:
make collapses a recipe failure to exit 2, so a 97 raised inside a recipe
arrives as a RED GATE.

### The closed count, with its search

`git grep -n pytest -- Makefile tools/test_orders.py`, every hit read in
context: **the receipt's five gates run 11 pytest invocations** — lint 0,
test 2, test-overlay 1, test-orders 5 (baseline collect + 3 orders + replay),
test-clock 3. The census is read at 10 instants. **Only 4 of the 11
invocations begin within seconds of a census reading** (the first invocation
of each of `test`, `test-overlay`, `test-orders`, `test-clock`). **7 of 11
begin inside a blind interval.**

### The fault, and the measured size of it

CLAUDE.md, 2026-10-02: *"the replay arm's precondition, before any other, is a
census of ZERO other pytest processes on the box at the child's start,
printed."* That precondition is established for **0 of 2** replay children.
From 161's own receipt (`~/bench-archive/161-20261013/gates/receipt.txt`), by
its own arithmetic:

* `census before test` at 17:20:12Z; the main suite's summary reads
  `463.01s`, so `Makefile:54`'s child started at ≈17:27:55Z — **7 min 43 s**
  after its only precondition.
* `census before test-orders` at 17:28:45Z; three orders at 452.25 + 454.12 +
  453.81 = 1,360.18 s, so `Makefile:130`'s child started at ≈17:51:31Z —
  **22 min 46 s** after its only precondition.

A bracket is not a precondition, and 161's results said so in words rather
than claiming the brief's step.

### THE WORKER'S PROPOSAL (compressed; 161 §2c has the site-level detail)

**The receipt stops delegating the replay arm.** `four_gates.sh` runs it as its
own gate with a census immediately before it, exactly as it already does for
`test-overlay` (`:477-485`) — so the gate list gains `replay` the way it gained
`test-overlay`, and **the Makefile is untouched**, which keeps `make test`
honest for a hand run and keeps item 1 a pure `four_gates.sh` change. The
alternative (the census inside the recipe, with `four_gates.sh` grepping each
gate log for a `VOID:` line to recover the 97 that make's exit 2 swallowed) is
refused for making the gate log an input to the verdict in the one file both
boxes gate on.

**If item 2 lands, item 1 is largely subsumed** (a 1 Hz sampler covers the
child's start whatever the bracket does). It is still worth taking: a
precondition that fails CLOSED at the child's start is cheaper than
reconstructing one from a log, and 161's rule is written as a precondition.

### Acceptance test, driven red

`tests/test_four_gates.py` gains an arm that counts, from
`four_gates.sh`'s source, the number of `census before` calls and asserts it
EQUAL to the number of gate invocations the script makes — the same technique
as `test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP` (`tests/test_four_gates.py:783`),
and for the same reason: a pin on one call site cannot see a gate added
beside it. **Red today: the script makes 5 gate invocations and 5
`census before` calls, and 11 pytest invocations with 10 readings — so the
arm asserts against the PYTEST-INVOCATION denominator, which is 11 and reads
10.** The state that would change its number: a gate added, a replay arm
moved, `ORDERS` changed, an offset added to `test-clock`.

---

## Item 2 — THE 2N BRACKET IS THE WRONG SHAPE, AND `own-cgroup` IS AN EMPTY INSTRUMENT

**Claim: CONFIRMED, and sharpened — the cause is structural, not a timing
accident.**

### THE MEASUREMENT, VERBATIM FROM THE RECEIPT

Read from `~/bench-archive/161-20261013/gates/receipt.txt`, the first real
receipt to run under 161's wired census, `HEAD e53a4fd9`,
`TREE c662ba23`:

```
RECEIPT start 2026-10-13T17:20:09Z
cgroup 0::/user.slice/user-1000.slice/user@1000.service/app.slice/hexapod-161-receipt.service
census before lint:          foreign=0 matched=0 own-cgroup=0 ps-lines=473
census after  lint:          foreign=0 matched=0 own-cgroup=0 ps-lines=473
census before test:          foreign=0 matched=0 own-cgroup=0 ps-lines=473
census after  test:          foreign=0 matched=0 own-cgroup=0 ps-lines=479
census before test-overlay:  foreign=0 matched=0 own-cgroup=0 ps-lines=479
census after  test-overlay:  foreign=0 matched=0 own-cgroup=0 ps-lines=476
census before test-orders:   foreign=0 matched=0 own-cgroup=0 ps-lines=476
census after  test-orders:   foreign=0 matched=0 own-cgroup=0 ps-lines=474
census before test-clock:    foreign=0 matched=0 own-cgroup=0 ps-lines=474
census after  test-clock:    foreign=0 matched=0 own-cgroup=0 ps-lines=478
RECEIPT end 2026-10-13T18:14:39Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

**`ps-lines` HAS TEN READINGS.** The series is
`473, 473, 473, 479, 479, 476, 476, 474, 474, 478` — three leading 473s
(`grep -c 'ps-lines=' receipt.txt` = 10). An earlier nine-value statement of
it is withdrawn: a ten-reading claim quoted with nine numbers is the
denominator fault inside the sentence that is about denominators.

### THREE BOUNDS, AND ONLY ONE OF THEM CARRIES A COST

**The receipt's `gates/` directory does not contain the end of the outage, and
a reader who has only that directory is missing it.** This window ran under
`systemd-run` with no redirect, so `window_receipt.sh`'s own log went to the
JOURNAL instead of a `window.log` beside the gates as in earlier windows.
Read from `journalctl --user` (this box, 2026-10-13, UTC throughout):

```
17:19:45.140Z  GUARD ARMED, fires Tue 2026-10-13 18:29:45 UTC regardless of
               what happens to this script
17:19:45.142Z  ######## TIER A OUTAGE START
17:20:09.631Z  ######## four gates, engine down
18:14:39.165Z    four_gates.sh exited 0
18:14:39.166Z  docker start qwen38-flash
18:23:53.771Z    TierA 200 after ~558s; last serve line 18:23:49.274Z;
                 this start 18:14:39.192Z
18:23:53.772Z    serve line is NEWER than this start -- up
18:23:53.773Z  ######## TIER A OUTAGE END (start_engine rc=0)
18:23:53.777Z  guard disarmed (clean finish)
```

| bound | span | what it bounds |
|---|---|---|
| `RECEIPT start` 17:20:09Z → `RECEIPT end` 18:14:39Z | **54 min 30 s** | the GATES |
| `TIER A OUTAGE START` 17:19:45Z → `OUTAGE END` 18:23:53Z | **64 min 8 s** | the ENGINE DARK, and this is the bound a COST is counted on |
| armed guard, fires 18:29:45Z | — | armed 24 s BEFORE the stop, disarmed on the confirmed-up finish |

**A WINDOW'S COST IS COUNTED ON THE OUTAGE BOUND, not the gates' —** the engine
was still dark for the 558 s of its own reload after `RECEIPT end`, and a turn
into a dark engine costs him the same whether a gate was running or not. The
two bounds differ **at both ends**: 24 s at the head (the guard and the stop
precede `RECEIPT start`) and 9 min 14 s at the tail, **9 min 38 s in all**.
Ryan's count is **0 under both** (his last voice turn 16:06:28Z, so the window
opened on 73 minutes of his quiet); the denominator the zero is read against
differs — 10 against 12 — which is exactly why the bound is named beside the
figure rather than left to the reader. **BOTH HALVES NOW RE-DERIVED BY THE AUTHOR, with their queries (2026-10-13
18:4xZ), because the pair above was an illustration until it carried them.**
CLAUDE.md's cost rule asks for his turns *against the ERROR runs in the same
bound*, and the first report of this window carried only the turns half:

```sql
-- his turns, the ruled filter, on the OUTAGE bound            -> 0
SELECT COUNT(*) FROM turns WHERE ts>='2026-10-13T17:19:45Z'
  AND ts<='2026-10-13T18:23:53Z' AND role='user'
  AND source IN ('voice','web');
-- the denominator and its per-source breakdown, NULL its own line
--   outage bound  [17:19:45Z, 18:23:53Z] -> 12  (social/user 6, <NULL>/assistant 6)
--   gates  bound  [17:20:09Z, 18:14:39Z] -> 10  (social/user 5, <NULL>/assistant 5)
--   the 24 s head interval alone          ->  0  (so the 0 does not move)
-- the ERROR half, same bound                                  -> 6
SELECT COUNT(*) FROM runs WHERE ts>='2026-10-13T17:19:45Z'
  AND ts<='2026-10-13T18:23:53Z' AND state='ERROR';
```

**All 6 ERROR runs are `TierUnavailable` in session `reachy` -- the LIVE
session -- and all 6 are THE ROBOT'S OWN, not his.** Each pairs 1:1 with one of
the 6 `social` turns, every one within 1 s of its turn (0, 1, 1, 1, 1, 1). So
the window's honest cost line is **0 of his turns and 6 ERROR runs, 6 of 6
attributable to the robot's own social impulses dying against the engine it had
just stopped**. Non-zero control for the ERROR instrument: 47 ERROR runs on
this box today, so the 6 is a measured 6 and not a blind one.

**THIS IS WHY THE ERROR HALF IS NOT OPTIONAL.** Six `TierUnavailable` rows in
the live session, read without the turns' `source`, are indistinguishable from
the 06:55Z window that really did cost him eight turns -- the same table, the
same session, the same error string. The discriminator is the turn's `source`,
which is the ruled filter doing the one job it exists for. A receipt that
reports "6 ERROR runs in the window" and stops has reported an outage that cost
a person nothing as though it cost him six.

(The three bounds above were read from the journal in the hour this brief was
written.)

**A gate's openness is not a prediction of the next hour.** On 2026-10-13 a
58-minute window opened on 80 minutes of his quiet and cost eight turns.

### The fault: two of three denominators are structurally zero at every call site

`matched=0` and `own-cgroup=0` on **all ten** readings, and `own` is by
construction a subset of `matched` (`four_gates.sh:220-222`:
`matched=$((matched + 1))`, then the cgroup equality with a `continue`). So
the ten readings are not ten classifications that came out zero — **they are a
classifier run ten times over an empty candidate set.**

**The census is only ever called at instants when this receipt is running no
pytest at all.** `census before "$g"` (`:373`) fires before `make` is invoked;
`census after "$g"` (`:381`) fires after `make` has returned. There is no
reachable instant in the receipt path at which a `make`-spawned pytest is alive
and a census is reading. Therefore, of the three denominators the census prints
(`:229`):

* **`ps-lines` is LIVE and moves** (473 → 479 → 476 → 474 → 478). It is the
  only one of the three with a non-zero control in a real receipt.
* **`own-cgroup` is structurally 0** — not 0 by timing, 0 by construction, in
  this and in every receipt this code path will ever take. It reads **1** only
  in the test harness, where the script runs nested inside the harness's own
  pytest and shares its cgroup. **The non-zero control for `own-cgroup` exists
  only inside the instrument's own tests.**
* **`matched` is structurally 0 too**, except in the voiding case, where
  `foreign` carries it and the receipt stops.

### What the census as called does and does not establish

* **It establishes:** no pytest tree outside this receipt's cgroup was alive at
  **those 10 instants**, and the process table was genuinely read at each of
  them (`ps-lines` moving is the whole of that evidence).
* **It establishes nothing about** the **7 of 11** pytest invocations that begin
  inside a blind interval (item 1's count), nor about any of the
  10-to-23-minute intervals between readings.

That is the rule stated in "Why", in a brand-new instrument, on its first real
run — and it is the honest reading of what 161 built, not a defect in how it
built it.

### Why it matters

The residue 161 named in words is the whole exposure: *"a tree that appears AND
finishes inside a gate's run is seen by neither bracket"* (161 §6). Measured
from the receipt: `test-orders` is **1,386 s** (17:28:45Z → 17:51:51Z) and
`test-clock` is **1,368 s** (17:51:51Z → 18:14:39Z). **A foreign pytest
starting at minute 3 and finishing at minute 17 of either gate is invisible to
the census before it, invisible to the census after it, and the receipt reads
green.** That is exactly the shape of the 2026-10-03 event the census rule was
written for (a ten-test file inside Part B's window) and of the 2026-10-02
crossing (an agent's short `tests/rules/` runs overlapping a replay child).
**2N samples over a 54-minute gates run is a sampler with a 10-to-23-minute
blind interval, not a watcher.**

### THE WORKER'S PROPOSAL: a continuous census in its own transient unit

Not a replacement for the brackets — an addition whose log the verdict reads.
The brackets stay: they fail CLOSED before a gate starts, which a log read at
the end cannot do.

* **Its own transient `--user` SERVICE**, `systemd-run --user
  --unit=<receipt>-census1hz --collect`, never `--scope` and never `setsid
  nohup`: the harness reaper is cgroup-scoped, `--scope` runs in the caller's
  cgroup, and only a transient service is started by systemd into a cgroup of
  its own (CLAUDE.md; paid for on 2026-09-21 03:55Z). **Detachment is asserted
  by comparing the sampler's cgroup line with the receipt's, never by its
  parent pid.**
* **It takes the receipt's own cgroup string as an argument** and subtracts it,
  because the own-tree exclusion is the CALLER's and the matcher is
  `box_census.sh`'s — 161's division of labour, unchanged. The sampler's own
  cgroup differs from the receipt's, so without the argument every one of the
  receipt's own pytests reads foreign.
* **One line per second**: UTC stamp, `foreign`, `matched`, `ps-lines`, and
  argv[0..2] only for each foreign line (161's published-record bound: three
  tokens name the shape without copying anyone's paths or arguments into a
  committed file).
* **A ceiling, and an exit on every terminal state of the thing it watches,
  including that thing's death** — the nine-day-waiter rule. The ceiling is
  derived from the window's own ceiling; the sampler also exits when the
  receipt's cgroup directory disappears.
* **Its log does NOT live in the worktree.** `~/bench-archive/<task>/census-1hz.log`,
  with one deliberate copy into the receipt's output directory when it ends
  (CLAUDE.md: a live writer's file in `bench/` cost a refused rebase on
  2026-10-02).
* **The verdict reads it and prints a closed count**: `continuous-census
  samples=<n> expected=<elapsed_s> max-gap-s=<g> foreign-samples=<f>
  distinct-foreign-shapes=<k>`. **The expected-against-actual pair is the
  instrument**: `foreign=0 over 3,270 samples, max gap 1.4 s` is a reading;
  `foreign=0 over 4 samples` is not, and `foreign=0` with no sampler is
  neither — it prints `continuous-census UNREAD` and **voids** (97), because an
  unrunnable instrument voids the measurement exactly as an overlap does
  (161 §4a).
* **A foreign sample inside a gate's window is a VOID (97) with its own
  discriminator line**: `VOID: continuous census found <n> foreign samples
  inside <gate> (<first stamp> .. <last stamp>)`. No new exit code.

**NAME THE STATE THAT WOULD CHANGE ITS NUMBER:** any pytest tree, or a
`perception-tick --replay`, outside the receipt's cgroup, alive at any second
during any gate — which is precisely the 2026-10-02 and 2026-10-03 events and
precisely what the 2N bracket cannot see. The instrument is downstream of its
subject, which `own-cgroup` is not.

**161 already named this shape** ("a detached 1 Hz census in its own cgroup
whose log the receipt reads at the end") and left it unproposed per its brief.
What 162 adds is the EVIDENCE: `own-cgroup` 0 of 10 with no reachable non-zero
control.

### Acceptance test, driven red

1. **The sampler, driven against a planted foreign line**: the sampler is fed a
   `--stdin`-shaped process table (the `box_census.sh --stdin` precedent at
   `tools/box_census.sh:106-113`, so **no arm spawns a real pytest** — a live
   `python -m pytest` is exactly what every census on this box is looking for
   and would void whatever receipt is running). One arm with a foreign line
   must produce a foreign sample; one with none must produce a clean sample
   with a non-zero `ps-lines`.
2. **The receipt's read of the log, both polarities**: a planted log with a
   foreign sample inside a gate's window → 97 with the new `VOID:` line and no
   `RECEIPT end`; a planted clean log → the receipt reaches its verdict and
   prints the four counts; **an ABSENT log → 97 and the word `UNREAD`, never a
   zero.** Red today on all three: there is no such line.
3. **The detachment assertion**: an arm asserts the sampler's launch line uses
   `--unit=` and not `--scope`, and that the receipt compares the two cgroup
   strings and prints both.
4. **The expected-against-actual arm**: a planted log holding 4 samples over a
   3,000 s window must NOT read clean — a sampler that died at minute 1 and a
   quiet box are the same zero otherwise (the MIRROR FINAL / LOST MEASUREMENT
   rule).

---

## Item 3 — THE SCRIPT MUST REFUSE WHEN ITS OWN CGROUP IS NOT ITS OWN

**Claim: CONFIRMED, and the hazard is already documented — what is missing is
the REFUSAL.**

### Verified

* `four_gates.sh:214` `mine=$(tr '\n' ' ' < /proc/self/cgroup)`; `:222`
  `if [ -n "$cg" ] && [ "$cg" = "$mine" ]; then own=$((own + 1)); continue; fi`.
  **A string EQUALITY, not a prefix test**, and the own-cgroup branch
  `continue`s before `foreign` is incremented.
* `four_gates.sh:350` `echo "cgroup $(cat /proc/self/cgroup)"` — the receipt
  already prints its own cgroup on its face.
* The hazard is written at the function (`:178-186`) and in 161 §6's third
  bullet: run bare from a terminal the cgroup is the terminal's
  `vte-spawn-*.scope`, and an agent's pytest in that scope reads as
  own-cgroup and is MISSED.
* The good case, from the receipt: `0::/user.slice/user-1000.slice/user@1000.service/app.slice/hexapod-161-receipt.service`
  — a transient `--user` service, so its cgroup holds only that unit's
  processes.

### Measured on this box while writing this brief, 2026-10-13

The agent shell drafting this file reports

```
/proc/self/cgroup -> 0::/user.slice/user-1000.slice/user@1000.service/app.slice/
                     app-org.gnome.Terminal.slice/vte-spawn-65392da5-….scope
pids in that cgroup (cgroup.procs) = 5
```

**Five processes share that one cgroup, none of them a receipt.** Had
`four_gates.sh` been launched from this shell, `mine` would be that scope and
any pytest this session started would have been counted as `own` and
subtracted. The filter would have been live, tested, printed with three
denominators — and blind to the one event it exists to catch.

### The two directions the equality fails

* **Fails OPEN (the fault):** a cgroup shared with anything that is not this
  receipt — a terminal scope, a `systemd-run --user --scope` launched from an
  agent shell (CLAUDE.md: a scope runs in the caller's cgroup) — makes a
  foreign pytest read as `own`. Silent false green.
* **Fails CLOSED (tolerable, worth stating):** a process in a cgroup NESTED
  under the receipt's reads as `foreign` because the test is equality, so a
  gate that ever spawned its own sub-unit would false-void. Nothing in the five
  gates does today; it is named so the next reader does not call it a blind
  spot.

### THE WORKER'S PROPOSAL

A refusal in `four_gates.sh`, before the first census, in the receipt path
only (the `--nvrm-*` reading modes write nothing and need none — the mode
switch is at `:248`, `DIR="$1"` at `:265`):

* Read `/proc/self/cgroup`, resolve `/sys/fs/cgroup<path>/cgroup.procs`, and
  print **`cgroup-exclusivity pids=<n> mine=<pid> non-descendants=<k> leaf=<name>`**
  on the receipt's face, beside the existing `cgroup` row.
* **Refuse (97, with its own line `VOID: this receipt's cgroup is shared —
  <k> process(es) in it are not this script or its children; the own-cgroup
  subtraction would absorb a foreign pytest`) when `k > 0`.** The count, not
  the leaf's suffix, is the instrument: `.scope` vs `.service` is a naming
  convention and the question is exclusivity.
* An UNREADABLE `cgroup.procs` refuses too, the same way an unreadable
  `/proc/<pid>/cgroup` already counts FOREIGN at `:221-222`: **a process that
  cannot be attributed is not ours, and a void costs a re-run where a false
  green costs every receipt's meaning.**

### RULED: the refusal is a MODE of its own, not an environment handle

**RULED (the author, 2026-10-13), and the worker had leaned the same way:** the
refusal lives in a mode — `four_gates.sh --cgroup-check [<cgroup-string>]`,
alongside `--nvrm-self-test` at `:249` — which the arms drive directly in both
polarities, with a source-position arm pinning that the receipt path calls it
between the mode switch (`:248`) and the first census, the
`test_THE_CENSUS_CALL_SITS_INSIDE_THE_GATE_LOOP` technique.

**An environment handle (`FOUR_GATES_ALLOW_SHARED_CGROUP=1`, however loudly
printed on the receipt's face) is REFUSED**, and the reason is worth keeping
because it is a general one: an env handle is a back door that disables the
refusal in exactly the terminal case the refusal exists for, and **a waiver
carried in the environment is a rule the worker has to remember, where a waiver
carried in a call site's argv is a rule the repository can count.** The
`MODULE_SKIP_PY` / `MODULE_SKIP_ROOT` precedent (`four_gates.sh:437-438`,
`:441`) does not extend here: those handles pick an interpreter and a tree for a
READING, and this one would weaken a REFUSAL.

### CLOSING THE INTERACTION WITH ITEM 7 — the half the first draft left open

The harness runs `four_gates.sh` from inside pytest, so pytest and its
ancestors share the script's cgroup and `k > 0`. **A strict refusal would red
every inner receipt the moment it lands**, and allowing ancestors as well as
descendants would defeat the refusal in the terminal case, because the agent
shell is an ancestor. The resolution:

* **The receipt-path call sites in the harness pass an explicit opt-out whose
  NAME says what it is** — the worker proposes `--allow-shared-cgroup`, read as
  `$2` and not `$1`, because `DIR="$1"` at `:265` and the mode `case` at `:248`
  matches only `--nvrm-window`, `--nvrm-self-test` and `""`, so **any other
  first argument already falls through and becomes the output directory.** The
  flag therefore goes after the directory and the mode switch is untouched.
* **IT SUPPRESSES THE CGROUP REFUSAL ONLY, AND NEVER THE CENSUS.** The census
  call sites, the VOID on a foreign tree and the 97 are all unaffected by it.
  An arm asserts that: the flag set, a stubbed dirty census, still 97 with its
  `VOID: census found …` line.
* **THE COUNT IS THE INSTRUMENT, not a naming convention.** An arm asserts
  every receipt-path call site in `tests/test_four_gates.py` carries the flag,
  reporting `N of M`, so a site added later without it **reds visibly** instead
  of reporting a refusal it quietly bypassed. **The denominator is 7 call
  sites, which expand to 14 runs** (two are parametrized: `:347` over 4 gate
  names, `:560` over 5) — the two numbers are different and the arm prints both,
  because an assertion written against "14 sites" cannot be satisfied by a file
  that has 7.
* **An arm asserts `tools/window_receipt.sh` does not pass the flag**, so the
  real launcher cannot acquire it by drift.

### Acceptance test, driven red

* `--cgroup-check` handed the measured terminal string with a planted second
  pid in that cgroup → refuses, 97, with its own `VOID:` line. **Red today:
  there is no such mode and no refusal.**
* `--cgroup-check` handed a cgroup holding only the script and its children →
  proceeds, and the `cgroup-exclusivity` row prints `non-descendants=0` with a
  non-zero `pids=`.
* **The flag pair, both polarities:** the receipt path in a shared cgroup with
  the flag ABSENT → refuses; the same with the flag PRESENT → proceeds and
  prints `cgroup-exclusivity non-descendants=<k> (opt-out at the call site)`.
* **The flag does not reach the census:** flag present, census stubbed dirty →
  still 97 on the census's own line.
* **The call-site count:** `N of M` over `tests/test_four_gates.py`'s
  receipt-path sites, asserted equal, with `7` sites and `14` runs both printed.
  Driven red by removing the flag from one site.
* An arm asserts `pids=0` can never print as clean: an unreadable or empty
  `cgroup.procs` refuses. (A zero there is the empty-instrument shape again.)

**NAME THE STATE THAT WOULD CHANGE ITS NUMBER:** another process joining the
receipt's cgroup — an agent shell, a second gate harness, a `--scope` launch.
It moves whenever the launch shape changes, which is the question asked.

---

## Item 4 — THE TEST GATE MUST PRINT ITS SKIP REASONS, AND THE VERDICT MUST NAME THE LIVE COUNT

**RULED (planning, 2026-10-13, quoted from the 17:07Z handoff entry):**
*"the receipt's test gate prints skip reasons (-rs) and the verdict names the
live set as OUT OF SCOPE by count, so nobody reads the green as covering it; a
landing touching a live test's subject runs the live set by hand with the
engine UP in the publish step line and records the run (no live gate inside the
outage; the engine-down design stands)."*

The ruling is the planning session's. **Everything below about HOW is the
worker's proposal.**

### Verified

* `tests/conftest.py:77-87` — `--live` is `action="store_true", default=False`,
  and its help text says it *"Run the tests marked `live` even when their
  tier's /health is not answering, instead of letting them skip themselves"*.
  **So `--live` forces live tests to RUN when the tier is DOWN. It deselects
  nothing.**
* `grep -rn pytest_collection_modifyitems tests/` → **0 hits** (the only hit in
  the tree is `tools/pytest_order_shuffle.py:138`, the shuffler). **Nothing
  deselects the `live` marker automatically.**
* `pyproject.toml` `[tool.pytest.ini_options]`: `addopts = "-q -p
  no:cacheprovider --import-mode=importlib"` — **`-q` and no `-rs`**, so no
  skip reason reaches any gate log.
* `pytest.mark.live` occurs in **three files**: `tests/rules/test_context.py`
  (5), `tests/rules/test_enrolment_wake_replay.py` (5),
  `tests/contract/test_model_gateway.py` (1) — **11**, matching the handoff's
  figure.
* `four_gates.sh:19-22` is the reason the live set cannot run inside a receipt:
  the replay arm SIGSEGVs with the engine resident, so a caller that wants that
  gate green stops Tier A for the whole run.
* The receipt's own test gate line, verbatim: `8338 passed, 26 skipped, 2
  deselected, 1 xfailed, 204 warnings in 463.01s (0:07:43)`. **26 skips, not
  one reason printed.**

### The fault

**A skip whose reason nobody prints is indistinguishable from a test that does
not exist.** 26 skips reach the receipt as the integer 26. The 11 live tests
are among them, and the receipt's `sum-of-exits 0` reads, to anyone who has not
done this derivation, as a green that covered them. It never has and — by the
engine-down design, which stands — never will inside a receipt.

### THE WORKER'S PROPOSAL

* **`-rs` on the receipt's test gate.** **The worker proposes `Makefile:52` and
  `:54` both gain `-rs`**, so a hand `make test` is as legible as a receipt.
  Item 1 leaves the Makefile owning the suite invocation, so this is one flag in
  one file; if item 1's replay arm moves into `four_gates.sh`, the receipt's own
  invocation carries `-rs` too and the pair stays symmetric.
* **THE LIVE COUNT COMES FROM THE TREE, NOT FROM THE LOG.** This is the one
  design point the worker would argue hardest for, and the reason is already
  on the record: 160 A.2 proposed counting module skips by their
  `SKIPPED [1] <file>:NN` form in the gate log, and `four_gates.sh:411-419`
  records that **that form is not there** under `-q` with no `-rs`, so
  `grep -c '^SKIPPED' test.log` is 0 on every receipt this box has taken — *"a
  parser for it would have read 0 for ever and reported 'no module skipped' on
  a run that collected none of the 34, which is the fault the line exists to
  end, rebuilt one layer up."* **A live-count parser over the log would be the
  same fault a third time.** So: a tool that walks the tree, on the model of
  `tools/module_level_skips.py` — the worker proposes `tools/live_set.py
  --receipt`, printing

  ```
  live set: 11 test(s) in 3 of 298 test_*.py scanned, OUT OF SCOPE for this
    receipt (Tier A is stopped by the caller before the gates: four_gates.sh:19)
    [<sys.executable>]
  ```

  with the interpreter beside the number for `module_level_skips.py`'s reason
  (two correct readings about different environments must not be quotable as
  one), and a `LIVE_SET_ROOT` handle so the **negative arm** can point it at a
  tree with no live marks — *a check only ever shown a tree containing the
  thing it looks for has never had its zero read.*
* **Where the verdict names it: a line of its own immediately before
  `RECEIPT end`**, not a new token inside it. `sum-of-exits N over K gates` is
  kept verbatim by 160 and 161 precisely so existing readers keep reading; the
  worker proposes `RECEIPT live-set 11 tests OUT OF SCOPE (…)` as a sibling
  line and flags the alternative (a token inside `RECEIPT end`) as the author's
  to take.
* **The by-hand half of the ruling** is a publish-step-line obligation, not
  code: a landing that touches a live test's subject runs the live set with the
  engine UP, in the step line, and records the run. 162 writes it into the
  results file's own checklist and nowhere else.

### A CONSTRAINT ON THE ACCEPTANCE TEST, stated because it bit the author's own verification once already

**No arm may spawn a real pytest** (`tools/box_census.sh:90-95`: *"The tests
MUST NOT spawn a real `python -m pytest` to check the matcher: such a process
is exactly what every other census on this box is looking for, and the test
would void whatever receipt was running."*). So **whether `-rs` actually prints
reasons under this repo's `-q` is NOT established by anything the worker ran**,
and this brief does not assert it: it is verified ONCE BY HAND, out of band,
on a throwaway tree, with the command and its output pasted into results 162.
The arms then assert only (i) the recipe carries `-rs`, (ii) the live-set line
is present and its number equals the AST count, (iii) both polarities of the
tool.

The 17:07Z handoff records what a direct pytest run with the engine up already
cost once (five live tests ran, four real `/v1/chat/completions`, against the
agent's own advice). **162 does not repeat it.**

### Acceptance test, driven red

* An arm asserts the receipt text matches `^RECEIPT live-set [0-9]+ tests OUT
  OF SCOPE` and that the integer equals `tools/live_set.py`'s count over
  `tests/`. **Red today: no such line exists.**
* An arm asserts the live-set tool's count is **11 in 3 files** at this tree
  and that it prints its denominator (`of N test_*.py scanned`) and its
  interpreter. Driven negative against `LIVE_SET_ROOT` pointing at a planted
  tree with one unmarked test: `0 test(s) in 0 of 1`.
* An arm asserts `Makefile:52`'s recipe contains `-rs`. Red today.

**NAME THE STATE THAT WOULD CHANGE ITS NUMBER:** a `pytest.mark.live` added or
removed anywhere under `tests/`. It is a property of the tree, which is the
question. (Note it does NOT move when the engine goes up or down — that is
deliberate: the number says what the receipt did not cover, not what the box
could have run.)

---

## Item 5 — `make lint` MUST REFUSE WHEN `UV_PROJECT_ENVIRONMENT` IS UNSET

**RULED (planning, 2026-10-13, quoted from the 17:07Z handoff entry):**
*"`make lint` from a worktree is an unguarded `uv run` (Makefile:8 `UV ?= …`,
:148-149 `$(UV) run ruff` / `$(UV) run python tools/shadow_lint.py`), building
the ~249 MB venv in the worktree by the documented route; the Makefile refuses
from a worktree (`git rev-parse --git-common-dir` not `.git`) with
UV_PROJECT_ENVIRONMENT unset, naming the two exports, driven once."*

The ruling, including the `--git-common-dir` mechanism, is the planning
session's. **The acceptance test below is the worker's proposal.**

### Verified

* `Makefile:8` — `UV ?= $(shell command -v uv 2>/dev/null || echo $(HOME)/.local/bin/uv)`.
* `Makefile:147-149` —
  ```
  lint:  ## ruff, then the shadowing lint (task 112 C.7)
  	$(UV) run ruff check .
  	$(UV) run python tools/shadow_lint.py
  ```
  **Two unguarded `uv run` invocations.**
* `git grep -n UV_PROJECT_ENVIRONMENT` over the tracked tree: **0 occurrences in
  `Makefile`.** The name appears in `CLAUDE.md` (3), the handoff, the
  architecture plan, two task briefs, results 161, and twice in
  `four_gates.sh:438,447` — where it is only a candidate path for the
  collection census's interpreter, not a guard. `UV_NO_SYNC` appears in no
  Makefile line either. **Nothing in the build refuses.**

### The fault, and that it has actually happened

With cwd in a worktree and `UV_PROJECT_ENVIRONMENT` unset, `uv` takes the
worktree as the project and builds a `.venv` inside it: **249 MB of bulk write
onto the engine's NVMe while the engine serves** — the `docker cp` family, and
gitignored, **so `git status` never shows it.** Recorded in the 14:59Z handoff
entry of 2026-10-13 as a crossing, self-reported: *"caught by the 'Creating
virtual environment' line"* — i.e. **the tell was reading uv's own output, not
looking at the tree**, because the tree cannot show it.

### AND IT FIRED AGAIN THE SAME DAY, BY THE SANCTIONED ROUTE, ON THE AUTHOR

**This item as first drafted was about `make lint` typed by a person. That is
the weaker half. `tools/push_gate.sh` RUNS IT, on both of the routes a worker
is told to use:**

```
push_gate.sh:156   make lint >/dev/null 2>&1 || { say "UNION LINT RED"; exit 7; }
push_gate.sh:173   make lint >/dev/null 2>&1 || { say "UNION LINT RED"; exit 7; }
```

`:156` is the `--push-docs-union` route and `:173` is `--push-docs`. Both are a
bare `make lint` with no `UV_PROJECT_ENVIRONMENT` and no `UV_NO_SYNC`, so **every
docs push taken from a worktree on this box builds a venv inside it.**

**MEASURED, on this author, hours before this paragraph was written.**
`/home/ryan/Repos/hexapod-census/.venv`, **249 MB**, birth
`2026-10-13 18:28:42.880Z` — **8 seconds before** `push_gate.sh
--push-docs-union` reported `ON ORIGIN 11191c2a … at 2026-10-13T18:28:50Z`, and
~35 s after the three 161 commits it was publishing. Found not by the author but
by an agent working in that worktree on another task, which read the size and
the birth time and reported it rather than assuming it was its own. The live
venv's four `.pth` files were intact and none named the worktree, so nothing was
repointed; the 249 MB was inert.

**The engine was UP.** It returned at 18:23:53Z, 4 min 49 s earlier, so this was
a 249 MB bulk write onto the engine's NVMe **while it served Ryan** — the
page-cache eviction this repo's rules put under an announced outage.

**AND THE ONE INSTRUMENT THAT WOULD HAVE ANNOUNCED IT IS DISCARDED BY THE GATE
ITSELF.** The 14:59Z crossing was caught by uv's `Creating virtual
environment` line. Both push-gate call sites are `>/dev/null 2>&1`. So on the
sanctioned route that line goes to `/dev/null`, the tree cannot show the
directory because it is gitignored, and the gate prints `union lint 0` — a
clean verdict over a 249 MB write it just performed. **A gate that suppresses
the only output that could have reported its own side effect is the
empty-instrument fault inside the push gate.**

Removed by the author at 2026-10-13 19:2xZ with the facts read in the same call
as the `rm`, per the sweep rule: no process held any path under it as cwd, no
open file descriptor anywhere under it (printed as `open-fd holders: 0`, a line
that prints whatever the result), and the four `.pth` sha256 prefixes read
identical before and after. **`Cached` moved by −848 kB and `MemAvailable` by
+440 kB, so the eviction cost had already been paid and the removal recovered
essentially nothing** — stated rather than smoothed, because a removal is not a
repair of the write.

### WHAT THIS CHANGES ABOUT THE PROPOSAL

1. **The guard cannot live only in the `lint` target.** A refusal reached only
   when a person types `make lint` is not reached by `push_gate.sh`, which is
   how the hazard actually fired. Either the Makefile refuses (so both callers
   inherit it) **or** `push_gate.sh` exports both variables itself — and the
   acceptance test drives **the push gate's own route**, not just the target.
2. **The lint step stops discarding uv's output.** `>/dev/null 2>&1` is the
   suppression that made this silent. The step keeps its exit check and either
   tees the output or greps it for `Creating virtual environment` and refuses on
   a match, which is a second, independent witness to the same fault — and
   unlike the first it does not depend on anyone remembering two exports.
3. **An arm asserts no `.venv` exists under the worktree after a docs push.**
   Cheap, and it is the observation nobody made for four hours.

This is the third time in one day that the same 249 MB has been written on this
box, and the first two were both reported as crossings by the hand that made
them. The difference here is that the route was the one the rules tell a worker
to use.

### gx10-2 DROVE THE CHECK AND ITS ANSWER REPLACES THE ARM ABOVE

Asked to read its own four `.pth` shas rather than told what it would find,
gx10-2 reported (2026-10-13, its reading, its wording where quoted):

```
9c46656d1ec4d330  _editable_impl_body.pth        2026-10-13T03:08:02Z
57854fbf2b5a81c3  _editable_impl_brain.pth       2026-09-07T10:07:10Z
1fd49e74d272c456  _editable_impl_mind.pth        2026-09-07T10:07:10Z
c5ba5ae4f4718076  _editable_impl_perception.pth  2026-09-12T22:16:33Z
```

All four name the live checkout; nothing is repointed; and **it has no worktree
for uv to build into, so the 249 MB write cannot happen there at all.** My
predicted polarity was right about the mechanism and **wrong about the
frequency**: with the project already in sync, `uv sync` has nothing to install
and leaves the editable installs alone, so on a main checkout the missing guard
is **invisible** until a member's version or metadata moves.

**ONE FILE MOVED IN 36 DAYS, AND IT DATES ITSELF TO ITS CAUSE.**
`_editable_impl_body.pth` has mtime `03:08:02Z`; `body/pyproject.toml`'s 0.8.10
bump is `a5aef1ed`, committed `03:05:27Z` — **2 m 35 s earlier.** So the rewrite
was the first `uv run` after a member's metadata changed, while `brain`, `mind`
and `perception` sat untouched for 31 and 36 days through every docs push it has
taken, today's four included.

**AND THAT IS THE WORST POSSIBLE TIMING, which is gx10-2's point and the
sharpest thing in this item: a version bump IS a publish, so the one push where
a silently rewritten `.pth` would matter most is the one push that rewrites
it.**

**THE ARM CHANGES ACCORDINGLY — it is not about worktrees.** Assert **the four
`.pth` sha256s are unchanged across the push**. That single instrument catches
this box's 249 MB build *and* gx10-2's sync-on-metadata-change, fails on both
boxes for the same reason, and needs no reasoning about which kind of checkout
the caller is in. It replaces the worktree-shaped arm proposed above, which
would have passed on gx10-2 every time. **Keep the "stop discarding uv's
output" half as well** — gx10-2's own reason: on a main checkout the sync
writes nothing to stdout worth seeing *until the one time it does*.

**WHAT gx10-2 SAYS IT CANNOT ESTABLISH, recorded because it said so rather than
implying it:** there was no prior recorded sha on that box, so "they have never
moved" rests on **mtimes alone**. In this direction mtime is the *more*
sensitive instrument — a rewrite with identical content still moves it — but a
tool that preserved mtimes would defeat it, and **an absence check cannot tell
"never rewritten" from "rewritten identically"**. The four shas and mtimes above
are now that box's recorded baseline, which is the thing that was missing.

### A SECOND FINDING OF gx10-2'S THAT BELONGS BESIDE THE COST RULE

**gx10-2 cannot compute a window cost at all**, and says so rather than
reporting a zero: `runs` and `turns` live in the brain's store on gx10-1 and
nothing on gx10-2 touches it, and its 152 receipt is five CPU gates with no
outage, no engine stopped and the speech units untouched. So results 152 records
the absence of the instrument instead of a zero from it. That is the same rule
as item 2's structurally-zero denominators, arriving from the other box: **a
zero with no instrument behind it means ABSENT, not clean** — and a cost rule
written as "every window reports its cost" needs the clause that a box without
the store reports that it has no instrument.

The live venv was NOT repointed that time, and the reason is worth carrying
because it inverts the usual intuition: **the hazard did not land BECAUSE the
guard was absent.** With `UV_PROJECT_ENVIRONMENT` set and `UV_NO_SYNC` unset,
uv would have SYNCED the worktree's members into the live venv and rewritten
its `.pth` files to point at a tree about to be deleted (113 B.0.1). **The pair
is load-bearing and so is its order**: `UV_PROJECT_ENVIRONMENT` names the live
venv, `UV_NO_SYNC=1` stops it being written to. A refusal that demands only the
first makes the worse failure reachable.

### THE WORKER'S PROPOSAL

* The `lint` target (and, the worker proposes, every `$(UV) run` gate target —
  `test`, `test-overlay`, `test-orders`, `test-clock` — because the hazard is
  the `uv run`, not the word `lint`) is preceded by a guard that refuses when
  **both** of these hold: the tree is a worktree, and `UV_PROJECT_ENVIRONMENT`
  is unset. **The refusal names BOTH exports in its message**, and refuses when
  `UV_PROJECT_ENVIRONMENT` is set while `UV_NO_SYNC` is not, for the paragraph
  above.
* **"Is a worktree" is `git rev-parse --git-common-dir` differing from
  `--git-dir`**, per the ruling, and NOT `-d .git`: in a worktree `.git` is a
  FILE, which is how `tools/push_gate.sh` came to exit 2 in the one kind of tree
  a union receipt is ever taken in (`four_gates.sh:72-78` records that pair of
  faults). **A root is a thing git can NAME, not a thing a filename resembles.**
* The guard is a make variable evaluated once and a recipe line, so its cost is
  one `git rev-parse`; the worker proposes it print, on the clean path,
  `uv-guard: worktree=<yes|no> UV_PROJECT_ENVIRONMENT=<set|UNSET>
  UV_NO_SYNC=<set|UNSET>` — **a guard that prints nothing on success cannot be
  told from a guard that did not run** (the `make test-orders` collection-count
  check's own argument, `Makefile:81-91`).

### Acceptance test, driven red

* **The refusal, driven from a worktree with the variable unset, in a mode that
  writes nothing.** `make -n lint` is not enough: a dry run that WRITES is not
  a dry run, and the mirror holds — a guard proven only by `-n` is not proven.
  The worker proposes the guard be a separate target or script
  (`tools/uv_guard.sh`, exiting 2 with its message) so an arm can drive it
  directly with `GIT_DIR`-shaped inputs and with the three env combinations,
  and a second arm pins that `lint:`'s recipe calls it. **Red today: `make
  lint` from this worktree with the variable unset exits 0 and builds a venv.**
* **A positive control first**: the arm asserts the guard EXITS 0 in the main
  checkout with no variables set, so a guard that refuses everything cannot
  pass as a guard that refuses the right thing.
* **The `UV_NO_SYNC` half driven separately**: variable set, `UV_NO_SYNC`
  unset → refuse. This is the clause whose absence is worse than the fault it
  replaces, so it gets its own arm.
* **DO NOT drive the hazard.** No arm runs `uv run` from a worktree to show the
  venv appearing. The 249 MB write is the damage; the refusal's own exit is the
  evidence.

**NAME THE STATE THAT WOULD CHANGE ITS NUMBER:** the three-way state (worktree,
`UV_PROJECT_ENVIRONMENT`, `UV_NO_SYNC`) printed on every gate run. It moves
with the launch environment, which is the quantity nobody was reading.

---

## Item 6 — THE PER-GATE SUMMARY GREP IS BLIND TO A GATE THAT PRINTS NO "passed"

**Claim: CONFIRMED, with one refinement to the wording and one addition the
author did not name.**

### Verified

* `four_gates.sh:383` —
  `grep -E '^[0-9]+ (passed|failed)|passed,|=== .* (passed|failed)' "$DIR/$g.log" | tail -4`
  — and `:487`, the same pattern with `tail -2`, for `test-overlay`.
* **Results 160 §9.3** (the file's section 9, "Found on the way, not 160's
  own", item 3) is gx10-2's fourth finding and states the consequence on its
  box: the replay arm's summary there is `3 skipped, 8312 deselected, 2
  warnings in 1.03s`, **0 matches against that pattern, measured**, so *"the
  arm is invisible in every receipt this box has written: it reads exactly as
  if the arm did not exist"* — **the replay arm's verdict has never reached a
  receipt on gx10-2.** 160 deliberately did not change it: *"widening the
  pattern alters the receipt's printed shape on both boxes, which is not this
  brief's, and it belongs beside §9.1 as its own item."* **162 is that item.**

### The refinement

**The pattern does not require the literal word "passed": two of its three
alternatives also accept "failed".** Driven against real summary strings:

| summary line | matches |
|---|---|
| `3 skipped, 8312 deselected, 2 warnings in 1.03s` | **0** |
| `no tests ran in 0.5s` | **0** |
| `1 failed, 3 skipped in 2.0s` | 1 |
| `8338 passed, 26 skipped, 2 deselected, 1 xfailed in 400s` | 1 |
| `2 passed, 1 skipped, 8364 deselected in 60s` | 1 |
| `34 passed in 26.67s` | 1 |

So the true statement is: **a gate invocation whose summary carries neither
"passed" nor "failed" is silently absent from the receipt** — and the two
reachable shapes are a skip-only run (gx10-2's replay arm, and gx10-1's the day
its recordings are swept) and a run that collected nothing (`no tests ran`),
which is the more dangerous of the two because it is also what a broken
selector produces.

### The addition: `tail -4` is already AT its boundary

From 161's receipt, the `test-orders` gate printed exactly four summary lines
(three orders + the replay arm). **`tail -4` fits with nothing to spare.** A
fourth order (`make test-orders ORDERS=4`, a documented invocation,
`Makefile:115`) silently drops the first order's summary; so does any extra
matching line. That is the `tail -3` that cut six failures to three and the
`tail -6` near-miss of 2026-10-13, pre-armed in the current file.

### THE WORKER'S PROPOSAL, and WHAT THE FIX MUST ASSERT

Widening the regex is necessary and is **not sufficient, and must not be the
whole fix**: a wider pattern still cannot say that a line is MISSING.

**The fix must assert a COUNT, not a shape:** for each gate, the receipt prints
`summaries matched=<m> expected=<e>` where `e` is the number of pytest
invocations that gate makes — **lint 0, test 2, test-overlay 1, test-orders
`1 + ORDERS + 1`, test-clock 3**, from the enumeration in item 1 — and
`matched != expected` prints a loud line (the worker proposes it be LOUD and
**not** a void: a missing summary is a reading fault in the receipt's own
instrument, not evidence about the tree, so it must not void a 54-minute run).
`tail -N` is then dropped in favour of printing all matched lines, since the
count is what bounds the output.

**NAME THE STATE THAT WOULD CHANGE ITS NUMBER:** a gate whose arm skipped
entirely (gx10-2 today, gx10-1 the day its recordings go), a changed `ORDERS`,
an added offset, a selector that collected nothing. Every one of those is a
thing a reader of the receipt needs to know and cannot currently see.

### Acceptance test, driven red

* An arm plants a gate log holding `3 skipped, 8312 deselected, 2 warnings in
  1.03s` as its only summary and asserts the receipt reports
  `matched=0 expected=1` loudly. **Red today: the line is absent from the
  receipt entirely and nothing says so.**
* An arm plants `no tests ran in 0.5s` and asserts the same.
* An arm plants five summary lines for a gate expecting five and asserts all
  five reach the receipt — **red today under `tail -4`.**
* A positive control: the current green shape still prints every summary it
  prints today, so the change is additive for a reader.

### Cross-box note

The fix changes the receipt's printed shape on BOTH boxes, which is why 160
left it alone. gx10-2 is told the shape before it lands, and whichever box
lands second rebases onto the other's line rather than re-spelling it — 161
step 4's convention.

---

## Item 7 — THE SEVENTH ITEM: A REAL OVERLAP TURNS A VOID INTO A RED, INSIDE THE `test` GATE

Found while verifying the six above. Named by 161 §6's last bullet as a
property *"recorded rather than worked around"*; **the worker proposes 162
work it around, because it is the 97-against-1 confusion one level in.**

### Verified

* `tests/test_four_gates.py:38` `SCRIPT = REPO / "tools" / "four_gates.sh"`.
* **Seven call sites run the REAL script in the REAL repo with a receipt
  directory** — `:305`, `:371`, `:458`, `:486`, `:503`, `:549`, `:573` — found
  by `grep -nE 'subprocess\.run\(\["bash", str\(SCRIPT\), str\(out\)\]'`.
  Two are parametrized: `:347` over 4 gate names and `:560` over 5. **So
  `make test` drives 5 + 4 + 5 = 14 inner receipts, each running the real
  `tools/box_census.sh` against the live process table.**
* The three census arms are NOT among them: `_plant_census_repo`
  (`tests/test_four_gates.py:645`) plants a byte-identical copy of the script
  with a STUBBED census, which is why those arms are deterministic.

### The fault

A foreign pytest alive during the receipt's `test` gate is seen by those 14
inner receipts' real censuses as `foreign=1` → each exits **97** → each arm's
`assert got.returncode == 0` (or `== 1`, in the red-gate arms) fails → **the
`test` gate goes RED.** The outer receipt's own pre-`test-orders` census then
voids, so the outcome is a 97 whose `test` log is full of reds: correct in
substance, and in the log indistinguishable from a tree that is actually
broken. **A void must reach a reader as neither a pass nor a failure, and here
it arrives as both.**

The receipt's own pytest is NOT a false positive here — it shares the receipt's
cgroup and reads as `own` — so this fires only on a genuine foreign tree, which
is exactly when the log most needs to be readable.

### THE WORKER'S PROPOSAL

The arms treat an inner **97** as a reason to SKIP with a reason naming the
outer overlap, never as a failure: `pytest.skip("inner receipt voided (97): a
foreign pytest tree was on the box during this gate — the OUTER receipt's
census is the instrument")`. With item 4's `-rs`, that reason prints in the
gate log, so the receipt says in words why the arm did not run. **A red becomes
a named skip and the void stays a void.** One helper at all **7** receipt-path
call sites (14 runs), with the same `N of M` assertion item 3's opt-out gets, so
the count is closed and a new site cannot forget it.

**THIS IS A DIFFERENT FAILURE FROM ITEM 3's, and the two fixes do not
substitute for each other.** Item 3's `--allow-shared-cgroup` opt-out stops the
harness tripping the CGROUP refusal — a condition that is true of the harness
always and says nothing about the box. This item is about a genuine foreign tree
during the gate, which the census is right to call a void; what is wrong is only
that it arrives as a red. Item 3's flag explicitly does not suppress the census,
so it cannot cover this.

**If item 2 lands this item is not subsumed either** — a continuous sampler
makes the outer verdict right and does nothing about the inner arms'
assertions.

### Acceptance test, driven red

An arm plants a fake inner result with returncode 97 and asserts the helper
skips with that reason rather than failing; a second asserts returncode 1 still
FAILS (a red is still a red). **Red today: no helper exists and the 7 sites
assert on the code directly.** The state that would change its number: a
foreign pytest on the box during the gate — the same state as item 2's, which
is the point.

---

## Also found, for the record, not items

1. **Results 161 §3's arm line numbers were stale by its own rebase — ALREADY
   CORRECTED, 2026-10-13, and not this task's to touch.** The four arms are at
   `tests/test_four_gates.py:674`, `:707`, `:761`, `:783` at `11191c2a` (read
   2026-10-13); the table's earlier `:506`, `:539`, `:593`, `:615` are the
   pre-rebase numbers and the correction carries a dated note naming the rebase
   as the cause. **162 cites only the new numbers and does not edit results
   161.** Kept here because the mechanism is worth the line: a rebase moves a
   citation inside the same day it was written, and *a `file:line` not read in
   this hour is a guess.*
2. **A Makefile edit above line 52 makes a code citation stale, and nothing
   checks it.** Closed count by `git grep -oE 'Makefile:[0-9]+(-[0-9]+)?'`:
   **41 citations in 25 files**, of which **4 are outside `docs/` and
   `bench/`** — `CLAUDE.md` (`Makefile:8`, `:166`, `:225`) and
   `tests/rules/test_context.py:1934` (`"Makefile:52" is pytest -m "not
   replay"`). Items 4 and 5 both edit the Makefile; item 5's guard, if it adds
   lines above `:52`, shifts that one. **Landing obligation: re-read those 4
   after the edit and correct them in the same commit**, the argv-sweep rule
   applied to line numbers. The 37 citations in `docs/` and `bench/` are
   RECORDS and are not swept.

---

**`window_receipt.sh:54`'S ENGINE-START FIGURE IS A POLL COUNT, NOT AN ELAPSED
READ.** The line prints `TierA 200 after ~$((i*6))s`, so the number is the
iteration on which the probe first saw a 200, multiplied by the sleep. The 164
window printed `~564s` (94 x 6) where its own bracketing stamps give
560.7 s — `docker start` logged at 20:38:20.511Z, the 200 at 20:47:41.204Z.
It is quantised to 6 s and biased high by up to one interval by construction,
because the iteration that observes the 200 has already paid its sleep. Nothing
downstream consumes it (the load-bearing assertion is the serve line being
NEWER than this start, which the script checks separately and printed), so this
is legibility and not a wrong verdict. But a figure that disagrees with its own
two stamps by 3 s is the shape of a timer started before the call it times, and
the next reader will reconcile the two numbers rather than the two stamps. The
fix is to print the difference of the stamps the script already holds and to
drop the tilde, since a derived count wearing a stopwatch's precision is the
prose-qualifier fault in one field. Found by the agent writing results 165's
receipt section, which declined to publish either number until they agreed.

**AND THE RECEIPT PRINTS TWO KERNEL-LINE DENOMINATORS AT TWO DIFFERENT
VALUES.** `since-mechanism-check` reads 1482 at the receipt's head and
`nvrm-zero-check` reads 1484 at its close, both by the same `--since` form
over the same boot. The pair is honest — 54 minutes passed between them and
the box logged two more lines — and the closing figure is the one to pair with
the in-window count. It is noted only because the two lines look like one
quantity read twice and are not, and a reader checking the window's denominator
should take the one at the end.

## Sequencing: what lands without a brain restart, and what needs one

**Nothing in 162 needs a brain restart.** Every file it touches —
`tools/four_gates.sh`, `tools/box_census.sh`, `Makefile`, `tests/`, and the new
tools items 2 and 4 propose — is read by the gates and by nothing the
`brain.service` or `perception.service` units import. No `brain/`,
`perception/`, `mind/` or `body/` path is in scope. **The worker proposes 162
carry no restart step line at all**, and that any item that turns out to need
one be split out and said so.

What 162 DOES need, and in this order:

1. **Items 4, 5, 6 and 7 first: they are the ones that change what a receipt
   PRINTS and what a gate REFUSES, and each is driven in isolation with `make`
   stubbed.** No engine involvement, no outage, no Tier A stop. They can land
   as their own commits on a quiet box and be verified by the arms alone.
   **Item 5's guard must be driven once before any later item's receipt**,
   because every later gate run goes through it.
2. **Item 3 next, and before item 2**, because item 2's sampler takes the
   receipt's cgroup as an argument and the refusal is what makes that argument
   meaningful. Still no outage.
3. **Item 1 next**, because it edits the gate loop that item 2's verdict block
   sits in, and two edits to one region in flight is the rebase conflict 161
   was sequenced to avoid.
4. **Item 2 last**, because it is the largest change, it adds a transient unit
   and a log outside the tree, and its sampler must be **driven to a fire
   once** before it is trusted — a transient unit's `ExecMainStartTimestamp`
   stays EMPTY after a successful run, so `systemctl show` cannot say it
   worked and **the journal line is the record**.

**THE ONE THING THAT NEEDS AN OUTAGE: the receipt itself.** The four gates need
Tier A stopped for the whole run (`four_gates.sh:19-22`, the replay SIGSEGV),
which is the caller's and not this file's. That means:

* **One receipt for all of 162**, not one per item. **Budget it on the OUTAGE
  bound, not the gates': 161's window was 64 min 8 s of Tier A dark
  (17:19:45Z → 18:23:53Z) against 54 min 30 s of gates** — the 558 s of the
  engine's own reload after `RECEIPT end` is time the robot was mute, and the
  guard was armed 24 s before the stop. Five receipts would be five of those.
* The armed restart guard, the absolute path and
  `--property=WorkingDirectory=` are `window_receipt.sh`'s business and
  unchanged; `systemd-run --user` does not inherit the caller's cwd, and the
  unit's FIRST LOG LINE is read before it is called started. 161's window is
  the one real observation of that shape working end to end: `GUARD ARMED,
  fires … 18:29:45 UTC` before the stop, `guard disarmed (clean finish)` after
  the confirmed-up read, and the serve line asserted NEWER than the start
  rather than counted.
* **REDIRECT THE WINDOW SCRIPT'S OWN LOG INTO THE RECEIPT DIRECTORY, or the
  outage's end is not in the artefact.** 161's window ran under `systemd-run`
  with no redirect, so `window_receipt.sh`'s lines went to the journal and
  `gates/` holds no `TIER A OUTAGE END`: a reader with only the committed
  directory cannot bound the outage at all, and the journal is boot-scoped. The
  worker proposes the window script tee its log to `<dir>/window.log` as earlier
  windows did, and that results 162 quote both bounds.
* **Announced to gx10-2 directly before the stop** — the hold is
  message-based between the boxes, and the planning session is not in that
  loop and states nothing about it.
* **The window's cost is counted, not assumed, ON THE OUTAGE BOUND**: at its
  close, Ryan's `role='user'` turns with `source IN ('voice','web')` inside
  `[TIER A OUTAGE START, TIER A OUTAGE END]` — not `[RECEIPT start, RECEIPT
  end]`, which is 9 min 38 s shorter at both ends — against the ERROR runs in
  the same bound, with the query, reported to him in plain words. A gate's
  openness is not a prediction of the next hour; on 2026-10-13 a 58-minute
  window opened on 80 minutes of his quiet and cost eight turns.

* **AND THE WINDOW'S PRECONDITION IS CROSS-BOX, which the author got wrong by
  omission on 2026-10-13 and gx10-2 caught unprompted.** At 19:26Z this box
  deferred its receipt because Ryan had just started talking, reasoning that
  *his presence is the scarce resource while my engine is not* — and spent that
  presence on the in-room reads. The reasoning was about **this box's** engine
  only.

  **FIRST, THE DEFERRAL'S OWN JUSTIFICATION WAS PARTLY WRONG, RULED BY THE
  PLANNING SESSION THE SAME HOUR, and it is corrected here so this brief does
  not teach it.** "Opening a 64-minute outage on a man who started talking 24
  minutes ago plausibly costs him turns" is reasoning about his EXPERIENCE, and
  that is the courtesy his standing word declines — *nothing needs to consider
  my interactions before a restart*; the 06:55Z window was still taken under it
  and its cost counted afterwards. **The deferral is valid only as a
  MEASUREMENT CONFLICT:** three of the four in-room reads (the openness one-row
  check, the held queue's first waiting want, the hold fix's two-request run)
  need **Tier A UP** and so cannot be taken through the outage at all, and his
  presence is their scarce input. The window therefore opens when the reads'
  agent exits — by its ceiling or by presence ending — **whether or not he is
  still talking, and never on his silence.** The distinction is not pedantic: a
  worker that defers an outage to spare him will defer the next one too, and
  that is the rule he has struck five times. **His STT and TTS run on gx10-2**, which was mid-receipt: had those
  gates been loading that box, his transcription would have been degrading
  inside the very window chosen to spend on him, and nothing on gx10-1 would
  have shown it. gx10-2 raised it without being asked and read the numbers in
  one call — load `0.55 0.46 0.50` on **20 cores**, `/proc/pressure/cpu` some
  avg10 `0.01`, memory pressure `0.00`, MemAvailable 45.4 GB, all eight speech
  units running by unit name with their MainPIDs — and **probed none of them**,
  on the ground that a probe during his conversation is a harness turn's cousin
  and the box's own readings answered the question. So the window was safe to
  spend, by measurement rather than by luck.

  **THE PRECONDITION, stated so the next window does not rely on the other box
  noticing: a decision about Ryan's experience is checked on every box his path
  crosses, not on the one taking the action.** His voice path is gx10-1's brain
  and engine, gx10-2's STT, TTS and second pass, and the Pi's app. A window
  "safe" by one box's idleness is an unmeasured claim about the other two. The
  cheap form is the one gx10-2 used: load, both pressure files and MemAvailable
  read in a single call on the box that holds the path, with unit state by name
  and no probe. This is the cross-box half of the rule that an instrument cannot
  establish the quiet of a machine it cannot observe — here applied not to a
  bench arm but to a judgement about a person.

  **THE CONVERSE, IN gx10-2'S OWN WORDS, ADOPTED VERBATIM AS BETTER THAN THIS
  FILE'S FIRST ATTEMPT:** *"the box taking the action often cannot see the cost,
  and the box that can see it is not the one deciding."* The precondition above
  says to go and look at the other box. That sentence says why the looking is
  structurally necessary rather than merely thorough: the deciding box and the
  measuring box are different boxes, so the cost is invisible **precisely to
  whoever is choosing to incur it**. On 2026-10-13 gx10-1 justified a window by
  ITS OWN engine's idleness while the load would have landed on gx10-2's STT and
  TTS, and gx10-2 was mid-receipt. The instrument that could have read the cost
  sat on the box with no say in the decision; the box with the say had no
  instrument. gx10-2 raised it unprompted; gx10-1 did not catch it, which is the
  asymmetry arriving as an event rather than as a principle.

  So an idleness reading taken on the deciding box is not weak evidence about
  the other boxes on the path, it is **no evidence about them at all**, and the
  only repair is to ask the box that holds the path for its own reading before
  the window opens. A window that depends on the measuring box volunteering it
  has no precondition; it has luck.

## Acceptance

- Each of items 1–7 landed or explicitly declined with its reason in results
  162, in the author's own words — **a declined item with a recorded reason is
  a result.**
- Every item's acceptance arms **driven red first**, with the red output in the
  results file beside the green, and the pristine sha256 of every mutated file
  printed before and after the restore.
- The corrected figures carried forward: the GATES bound is 17:20:09Z →
  18:14:39Z and the OUTAGE bound 17:19:45Z → 18:23:53Z (a cost is counted on
  the second); `ps-lines` has ten readings; and `own-cgroup` is zero **by
  construction at every receipt call site**, with `matched` zero beside it —
  two of three denominators structurally zero, one live.
- One four-gate receipt on the final tree, announced to gx10-2 directly, its
  verdict line and its census lines quoted in results 162 (counts and cgroups;
  argv bounded at [0..2], never further).
- The 4 in-code `Makefile:NN` citations re-read after any Makefile edit, in the
  same commit.
- **Report once, at done.**

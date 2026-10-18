# Results 209: the push gate announces the push and refuses to cross a hold it was told about

Box: gx10-2. Brief: `docs/tasks/209-the-push-gate-announces-the-push-and-refuses-to-cross-a-hold-it-was-told-about.md`.
Worker: the gx10-2 session. Written 2026-10-18.

**Serves: none** (push tooling; no behaviour of the robot). **No row of
`docs/architecture/personality.md` moved and none should** — nothing here reaches
the mind, the social layer, perception, the body or the console. The document was
read for a section this could serve and there is none; this is the operator's half
of the inter-box protocol made mechanical.

Files: `tools/push_gate.sh` (393 → 702 lines), `tests/test_push_gate.py`
(39 → 67 arms), `bench/209/reverse_apply.py` (new).

---

## 1. What the gate does now, in one place

Three subcommands and one flag, all on the existing script because a second script
is a second thing to forget:

```
tools/push_gate.sh --hold-from "<tree> <mode> <due ISO>"   # the message arrived
tools/push_gate.sh --hold-done | --hold-show | --takes
tools/push_gate.sh [--cross-hold "<reason>"] --prepare | --push <tree>
                                             | --push-docs-union <tree> | --push-docs
```

Every route that moves origin now does, in this order: `assert_no_hold` →
`assert_no_take` → `announce_push` → (for the two receipted routes) `take_origin` →
the existing checks → the push → `release_origin` on the EXIT trap.

## 2. The record (brief step 1)

`$PUSH_HOLD_DIR`, defaulting to `${XDG_STATE_HOME:-$HOME/.local/state}/hexapod/push-hold`.
One line: `<tree> <mode> <due epoch> <recorded ISO>`. The due time is stored as an
EPOCH and the ISO stamp is kept beside it for a human, because `date -d "$STAMP +15
minutes"` parses `+15` as a timezone (CLAUDE.md, 2026-10-03) and every comparison
here is integer arithmetic.

- **Expiry is the announced due time plus `HOLD_GRACE_S=900`**, which is the
  inter-box rule's own number ("until done or T plus 15 minutes, whichever first").
  An expired record refuses nothing and says how long ago it died rather than
  being deleted, so `--hold-show` can still tell "nothing was ever recorded" from
  "the hold you are thinking of ended 40 minutes ago".
- **`--hold-from` refuses a malformed announcement rather than recording it**: three
  fields or exit 2, and a mode that is not LIGHT or FULL is exit 2. A record that
  silently takes garbage is a refusal that fires on the wrong tree later.
- **The record is refused a home inside the worktree** (exit 2, see §7.1).
- `--hold-done` clears it; the crossings log beside it is never cleared.

## 3. The announcement (brief step 2)

One line, printed from what the gate already computed:

```
ANNOUNCE  gx10-2  --push-docs-union  7 path(s)  mode FULL  tree aea45dcf…  at 2026-10-18T00:41:02Z
  send this to the other box before or with the push; it is the gate's own
  figures and not a retyped span.
```

The arm asserts the path count against `git diff --name-only origin/main..HEAD`
computed **in the arm from its own commits**, not against a literal — a hardcoded
`2` would pass against a gate that printed any number at all. A second arm asserts
the announcement comes BEFORE the refusal in the output on a route that then
refuses, because a line printed after a failed push is a line nobody sends.

## 4. The refusal and the override (brief step 3)

`assert_no_hold` exits **14** on all three routes, naming the peer's tree, the mode,
the due time, the live-until time, where the record was read from, and both ways
out. Parametrized over `--push`, `--push-docs-union` and `--push-docs`, and the
expiry case is parametrized the same way so "it refuses" and "it stops refusing"
are driven over the same three routes.

`--cross-hold "<reason>"` is **stripped from argv in a pre-pass before the route is
chosen**, so it composes with every route and no route has to know about it; an
arm asserts exactly that (the flag removed and the route still read correctly). A
crossing prints its reason and appends `<ISO> <route> crossed: <reason>` to
`push-hold-crossings.log` beside the record — a crossing is counted, never only
spoken. `--cross-hold` with no reason is exit 2.

**The refusal is an exit code, never a printed line the chain continues past**:
that is this repo's oldest unlearned lesson (a gate printed GATE SHUT and the
restart ran three seconds later, 2026-09-25; a `grep` in the pipeline, 2026-10-14,
with six of Ryan's turns inside it). Every arm reads the code.

## 5. The take (the brief's third element)

The brief left the design to the worker and asked it to say plainly what the record
cannot see.

**The design: a lightweight ref on origin, `refs/push-take/<box>-<expiry epoch>`.**

- **The expiry is in the NAME.** One `git ls-remote refs/push-take/*` tells live
  from dead with no object fetch and no second round trip, and a reader needs no
  agreement about a format inside an object. A crashed holder's take cannot
  outlive its name.
- `TAKE_TTL_S=900`, the same number as the hold's grace, because they bound the
  same thing.
- **`--push` and `--push-docs-union` take; `--push-docs` yields and never takes.**
  That is the brief's asymmetry put in the gate's rules and not in anyone's
  judgement: a receipted code push outranks a docs push, because a docs push can be
  retaken for nothing and a receipted one cannot.
- A box is never blocked by its own take (a lock that locks out its holder is a
  lock that gets crossed by habit), dead takes are swept by any gate that passes
  them, and the take is crossable by the SAME `--cross-hold` — one override for one
  family of refusal, because two flags for "I know, do it anyway" is how one of
  them gets used without reading.
- Release is an EXIT trap, and a failed release says so and names the expiry in the
  ref, which is the fallback.

**What the record cannot see, plainly.** The take is advisory: it binds the three
writers' GATES, not git. Anyone pushing without the gate, or crossing deliberately,
moves origin regardless, and the planning session pushes without a gate by
construction. A take also cannot reach a session already mid-push — that is the
case the brief recorded at 19:1xZ on 2026-10-16 and it is not fixable from here. And
`takes_live` reads origin, so a box with no network answers "no takes" rather than
failing; it is a refusal mechanism that fails OPEN, which is the right direction for
a tool whose worst outcome is a voided receipt and not a damaged robot, and it is
said here because nothing in the output says it.

## 6. The reverse-apply (`bench/209/reverse_apply.py`)

The sixth hand copy of the harness; `tools/reverse_apply.py` is task 199.

```
CONTROL: the arms that predate 209, on the POST-209 tree
  PASS  3 passed
  differs  tools/push_gate.sh  (origin/main 20592 bytes, working 36686)
BASELINE: every arm's tests on the POST-209 tree, which must be green
  PASS  24 passed

THE PROBE: does the PRE-209 gate push through a live hold record?
  PRE-209   exit 0  pushed-through-the-hold True
  POST-209  exit 14  pushed-through-the-hold False
  DISCRIMINATES: the old gate crossed a live hold and the new one refused it at exit 14

WHOLE-FILE ARM 1: the gate alone, with 209's tests kept
  sanity `grep -c assert_no_hold` over the set  post-209 4  ->  pre-209 0
  REPRODUCED  22 failed, 2 passed
  restored bytes-equal True  diff-identical-to-before True  (baseline was DIRTY)

2 arm(s), 2 reproduced, 0 still green
```

**The probe is the brief's own sentence driven**, not inferred: each script runs
against its OWN throwaway bare origin with a hold written in the post-209 format,
so neither half can be helped or hindered by the other's state, and the probe
reports "it has measured nothing" if the two halves agree.

**The two arms that stay green on the old gate are named rather than averaged
away**: `test_A_CROSSING_WITH_NO_REASON_IS_A_USAGE_ERROR` and
`test_A_BOX_IS_NOT_BLOCKED_BY_ITS_OWN_TAKE` both assert that something is NOT
refused, which is also the old gate's behaviour. They pin that the new refusals do
not over-fire; they cannot pin that the refusals exist, and 22 of 24 do.

**There are no line arms, deliberately.** 209 is new functions plus four call
sites, and a one-token mutation of a call site proves the site reachable rather
than the gate refusing — the expectation-computed-by-the-code-under-test fault in
a harness's clothing. The reason is in the module docstring so the next reader does
not add them.

## 7. Four things found while building it, three of them mine

### 7.1 The gate dirtied the tree it was about to push

The first cut defaulted `PUSH_HOLD_DIR` inside the worktree. The crossing branch
wrote its log there, and the docs route's SECOND `assert_clean` then refused the
push the gate had just announced. That is task 130 s4.3 — a live writer's file in
the worktree — committed inside the tool whose own comment cites it.

Fixed by a **gate-side refusal** (exit 2) of a hold directory under `$REPO`, the way
`arm_watcher.sh` refuses a log outside `~/bench-archive/`, with an arm driving it.
Refused rather than relocated: a tool that silently moves a path the operator chose
is a tool whose next surprise is worse.

### 7.2 The first reverse-apply arm scored a collection error as a reproduction

Arm 0 restored the gate AND its test file together and reported REPRODUCED with
twenty `ERROR: not found` lines: the 209 arms do not exist on the old tree, so
pytest died at collection and the harness read the non-zero exit as a refusal. The
module docstring had **predicted exactly that two paragraphs above the arm** and
the arm was written anyway.

Deleted and replaced by the probe above. A reproduction that is a collection error
is the blind-instrument family wearing a verdict's clothes, and the reason is kept
in the file so the arm does not come back.

### 7.3 The live incident: five arms read the operator's real hold record

**Found by the first real use of the thing being built, which is the only reason it
was found at all.** At 00:07:12Z this box recorded gx10-1's gates219 announcement
with `--hold-from` — the first time the record held something real. The suite then
went from 65 green to 60 green **with no edit to the tree**:

```
assert 7 == 13
  REFUSING: the other box announced a receipt and this box recorded it.
    their tree e6dc07d8  mode FULL
    recorded 2026-10-18T00:07:12Z  from /home/ryan/.local/state/hexapod/push-hold
```

`gate()` and `gate_as()` pass `PUSH_HOLD_DIR` as an argument, which is right. Five
arms that predate 209 build their own environment (`drive_probe` and the four
`.venv`/probe shapes) and inherited nothing, so the gate fell back to its real
default and answered 14 where the arm wanted 13. Both numbers were correct
behaviour of the gate; what was wrong was the arm's belief about which question it
had asked. **It is the 2026-10-17 family inside the landing that names it**: a check
whose soundness depends on WHERE it runs and never says so.

A per-helper argument cannot fix it, because the next helper written forgets again
— the 2026-10-15 rule, a repair that removes the chance to forget outranks a fourth
statement of it. The fix is an **autouse fixture** setting `PUSH_HOLD_DIR` and
`PUSH_BOX` in the environment every child inherits, so forgetting is unreachable;
`gate()` now SETS rather than `setdefault`s its per-fixture path, so the arms that
read the record back from Python still get their own directory. And the
contamination path is **driven on purpose** by
`test_AN_ARM_THAT_INHERITS_A_HOLD_RECORD_ANSWERS_7_WHERE_IT_WANTED_13`, so the
isolation is a fix that has been seen to be needed rather than a precaution.

The whole suite is green with the real hold live on this box, which is that fix
measured in the field and not under test.

### 7.4 Exit 7 was already taken, and the diff could not show it

The first cut gave the hold and take refusals **exit 7**, which
`--push-docs-union` has used for `UNION LINT RED` since the file was written. A
chainer branching on 7 would have had to tell "the other box holds origin, wait"
from "your tree does not lint, fix it" — two opposite remedies behind one number,
and nothing fails on it until something branches on it.

Found by listing every `exit <n>` in the whole file rather than reading the diff,
which is the only view in which the collision is visible. The refusals moved to
**14**, and the repair is a **declared table** pinned by
`test_NO_TWO_REFUSALS_WITH_DIFFERENT_REMEDIES_SHARE_AN_EXIT_CODE`: the set of codes
in the script must equal the set in the table, so a new code is added to the table
first, which is the only place that shows the whole set.

| exit | meaning |
|---|---|
| 2 | usage, not a repo, fetch failed, a hold dir inside the worktree |
| 3 | rebase failed |
| 4 | tree dirty, or the tree moved off the receipted one |
| 5 | origin moved, or the incoming span is not docs-only |
| 6 | a code subtree moved since the receipt |
| 7 | union lint red |
| 8 | push rejected by origin |
| 9 | this commit is not on origin |
| 10 | the union test gate is red |
| 11 | the union test gate printed no verdict |
| 12 | a `.venv` appeared under the worktree |
| 13 | a package did not resolve inside the tree |
| **14** | **a hold or a take the other box owns (209)** |

### 7.5 The receipt went RED on five of my own arms, and the clock gate is why

**gates221c, `test-clock` exit 2, `sum-of-exits 2 over 5 gates`** — lint, test,
test-overlay and test-orders all 0, and the clock sweep red at **every** offset
(+30, +180, +400) on the same five arms, all of them 209's:

```
tests/test_push_gate.py::test_AN_EXPIRED_HOLD_DOES_NOT_REFUSE_ANY_ROUTE[--push]
                                                            [--push-docs-union]
                                                            [--push-docs]
tests/test_push_gate.py::test_AN_EXPIRED_HOLD_REFUSES_NOTHING_and_says_how_long_ago
tests/test_push_gate.py::test_AN_EXPIRED_TAKE_IS_SWEPT_AND_REFUSES_NOTHING
5 CALENDAR FINDING(S): a literal the clock has walked past
```

**Two clock domains.** `tools/pytest_clock_shift` moves PYTHON's clock;
`push_gate.sh` compares with **bash's `date -u +%s`**, which it cannot move. So
at +30 days a stamp built from `datetime.now()` is a month in the FUTURE by the
gate's clock: an "expired" hold is live, the gate refuses correctly, and the arm
asserting it refuses nothing reads the refusal. Every failing arm is an EXPIRY
arm and no other arm moved, which is the signature — a future-dated take or hold
is still live in both domains, so those arms could not see it.

**The gate's behaviour is correct and unchanged.** In production both sides read
the same wall clock. What was wrong was the arms' belief about whose clock they
were building a stamp in.

**The fix is `gate_now()`, which reads `date -u +%s`, and `iso()` derives from
it.** This is CLAUDE.md's SQLite case in a shell — *"a `.sql` MIGRATION THAT
READS `now` IS IN SQLITE'S CLOCK DOMAIN, which the clock shift cannot move …
fixed by building the fixture in the clock domain its subject reads
(`_sqlite_now(conn)`), **never by an ARTEFACTS entry**, which would hide the next
real regression inside an expected failure."* An ARTEFACTS entry was available
and is not taken: these are fixtures, not artefacts. Verified at **+30 and
+400: 67 passed** where five were red.

**And the pin can only fail under the shift**, which is why it is worth having:
`test_THE_FIXTURES_CLOCK_IS_THE_GATES_CLOCK_AND_NOT_PYTHONS` asserts `iso(d)`
parses back to `gate_now() + d`, a relation that holds at +0 in both domains and
breaks at +30 the moment `iso` reads Python's clock again. 68 arms.

**This is the second time in two days this suite measured the operator's
environment instead of its subject** (§7.3 was the real hold record read by five
arms that built their own env). Same family, different axis: there the place,
here the clock. Both were invisible to every ordinary run and both were found by
a gate rather than by reading.

## 8. One divergence between this gate and the message that first used it

gx10-1's gates219 announcement said "Hold CODE pushes … **docs are fine**", which is
the 2026-10-03 wording. Brief 209 encodes the 2026-10-15 amendment, "every push that
moves origin, not only a code push", so **this gate refuses a docs push under a live
hold too** and is stricter than the sentence that arrived.

That is deliberate and it is also exactly the case `--cross-hold` exists for: the
holder said in its own words that docs are fine, so a docs push during gates219
is a crossing with that quotation as its reason, counted in the log. Flagged here
because a tool stricter than the protocol it encodes will be crossed routinely
unless the gap is written down, and a routinely-crossed refusal is not a refusal.
Which of the two the protocol means is the planning session's to settle.

## 9. The CLAUDE.md line (brief step 4, for the planning session to write)

The brief names the planning session as the writer. The line this box asks for,
under the 2026-10-15 announcement rule:

> FROM 2026-10-18 THE ANNOUNCEMENT AND THE HOLD ARE THE PUSH GATE'S (209, gx10-2):
> `tools/push_gate.sh` prints the announcement line to send on every route that
> moves origin, and refuses at **exit 14** while a hold this box recorded with
> `--hold-from "<tree> <mode> <due ISO>"` is live (the announced due time plus 15
> minutes); `--hold-done` clears it, `--cross-hold "<reason>"` crosses it with the
> reason counted in `~/.local/state/hexapod/push-hold-crossings.log`. The record is
> per box and the source of truth stays the MESSAGE between the boxes; the gate
> reads only what the operator was told. A receipted push also TAKES origin for 15
> minutes (`refs/push-take/<box>-<expiry>`), which a docs push on the other box
> yields to, because a docs push can be retaken for nothing and a receipted one
> cannot. The hand step is writing the record when the message arrives; it replaces
> the hand step of remembering.

## 10. The receipt

FULL by `tools/receipt_mode.py`: `tools/push_gate.sh` is shared test
infrastructure. A FULL receipt on gx10-2 stops nothing of the robot's, so it costs
gx10-1 nothing. Announced to gx10-1 per run with its tree and due time, as the
2026-10-15 rule requires.

*(receipt figures appended at §10.1 when it closes)*

---

## 11. A passenger: `four_gates.sh` asserts the import site before gate 1

**Not part of brief 209.** It is results 218 §6.1's owed item, gx10-1's, offered by
it at 2026-10-18T00:0xZ and taken here with its explicit assent ("YES — take it. It
is yours"). Recorded in this file rather than in results 218, which is gx10-1's
record and not this box's to write in; the planning session can number it.

**Why it belongs on gx10-2 and not on the box that found it.** `tools/four_gates.sh`
is shared test infrastructure, so the landing classifies FULL. A FULL receipt on
gx10-1 stops Tier A for about 58 minutes; one here stops nothing of the robot's.
And it rides the receipt 209 is already taking, which certifies `tools/` anyway —
one receipt instead of two, zero downtime instead of fifty-eight minutes. That is
the 2026-10-14/15 asymmetry (the cheap side is the one that does not take his engine
down) applied to a landing rather than to a push collision.

**The measured case, gx10-1's, carried here as the reason the lines exist.**
gates219 attempt 1, 2026-10-18:

```
ImportError: cannot import name 'ARRIVAL_RETURN_FLOOR_S' from 'brain.mind_loop.presence'
  (/home/ryan/Repos/Hexapod/brain/src/brain/mind_loop/presence.py)
```

— the LIVE tree's path, under a worktree receipt. `make test` is `$(UV) run pytest`
and sets no `PYTHONPATH`, so the live venv's editable `.pth` absolute paths win and
the gates collect the worktree's TESTS and run them against the live tree's CODE.
Every failure was an `ImportError` for a name the branch adds, which is the
signature. **"My change is broken" and "my tests never met my change" are the same
red**, and only the import site tells them apart. With this box's hold-record defect
(§7.3) that is **six instances of "a check whose soundness depends on where it runs
and never says so", four of them gx10-1's**; four of the six would have been caught
by these lines.

**What it does.** Before gate 1, the receipt imports `brain`, `perception`, `mind`
and `body`, prints each resolved `__file__` and the interpreter that answered, and
prints `import-site: <n> of <m> resolved inside <tree>, 4 expected`. It refuses at
**exit 95** when either number is not 4.

- **It prints on the GREEN path too**, which was gx10-1's one request: the line that
  would have saved it is the one it had to run by hand afterwards, and a guard that
  speaks only when it refuses leaves a reader of a green receipt unable to say which
  tree was certified.
- **It asserts and does not repair.** Setting `PYTHONPATH` here would change what
  every gate runs, a bigger claim than a receipt should make on its own authority;
  the repair belongs in the caller that chose the worktree, where
  `window_receipt.sh:272-273` already has it. A receipt's job is to refuse to
  certify a tree it is not testing.
- **The denominator is printed and both numbers are checked**, because a `grep -qv`
  over the printed lines passes when fewer lines are printed than there are
  packages: two of four, both inside, reads clean. An arm drives exactly that shape.
- **NOT APPLICABLE is a state with a name.** A tree without all four src dirs has no
  packages to resolve; the receipt says so with its count and proceeds.

**Two faults found building it, both mine, both by running rather than reading.**

1. **A one-member test for a four-member precondition.** The first cut skipped on
   `brain/src` alone, and the test sandbox plants `brain/src/brain/` for the grid
   arms and nothing else — so the guard refused **nine arms**. That is the
   denominator fault inside the guard whose whole point is printing a denominator,
   committed twenty minutes after writing the same lesson into
   `tests/test_push_gate.py`. The condition counts all four and prints the count.
2. **`test_NO_BOXS_PATH_IS_HARDCODED` failed on the comment quoting gx10-1's
   ImportError**, because it grepped the whole file for `/home/`. That is CLAUDE.md's
   own case — a "no hardcoded address" test matching the docstring that explains why
   there is none. **The repair was the test, not the comment**: censoring the
   evidence out of a comment to satisfy a blind grep is training the push past the
   gate. It now reads non-comment lines only, with both the code set and the comment
   set asserted non-empty so the narrowing cannot become a fiction.

Four new arms (92 → 96 in `tests/test_four_gates.py`), all driving the real script
with a stubbed interpreter (`IMPORT_SITE_PY`), because on this box the real one
resolves all four inside the tree every time and the refusal could never be driven
here otherwise.

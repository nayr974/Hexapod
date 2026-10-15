# Results 183: one owner for `REFLECTIVE_SOURCES`

Box: gx10-2 (`mind/`). Brief: `docs/tasks/183-one-owner-for-the-reflective-sources.md`.
**Serves `docs/architecture/personality.md` section 8** — the firewalls: a
reflective moment is never lived ground. **No audit row moved**, which is the
brief's own condition: step 1 found the two copies in AGREEMENT on the live
tree (symmetric difference empty), so there was nothing for the section 8 row
to record.

Landed: the set moves to `mind/common.py`; `mood.py` and `residents.py` import
it; 181's `INNER_LIFE_SOURCES` joins the owner's definition; the pin is
`tests/rules/test_reflective_sources_owner.py` (8 arms) and the two consumers'
old exact-set pins became import-graph assertions.

---

## 1. The census, before (step 1)

By AST over `git ls-files *.py`, **1,403 tracked files**. The population is
asserted non-zero in the pin, because a checker that scanned nothing passes.

| | before 183 |
|---|---|
| assignments to `REFLECTIVE_SOURCES` | **2** — `mind/mood.py:108` (a plain `frozenset({...})`), `mind/residents.py:108` (a `BinOp`: `frozenset({...}) \| INNER_LIFE_SOURCES`) |
| imports of the name | **5, every one in `tests/rules/test_inner_life.py`.** **ZERO production imports** |
| literal sets holding both `loom` and `reverie` | 14 |
| live values | `mood` n=11, `residents` n=11, **symmetric difference EMPTY** |

Of the 14 literal sets, **four were about this firewall** (the two
definitions' own literals and the two exact-set test pins) and ten are
unrelated namespaces that happen to contain both words: faculty names
(`faculties.py:49`, n=18), the `ledger.source` domain (`test_store.py:974`,
n=26), the console's curiosity census (n=4 × 3), a bench harness, a migration
verifier. **A copy under another name did not exist in production** — which is
worth having looked for, because the brief asked for the search and not for
the answer.

**THE ZERO IN THAT TABLE IS THE FINDING** (gx10-1, 2026-10-15). Two
definitions and no production importers means **"exactly one assignment in the
tree" is also satisfied by one definition and no consumers at all.** An
upper-bound-only pin would stay green over a constant that is defined, owned,
pinned and **dead** — `last_status success is not can-run` in a new costume:
registered, successful, unable to fire. The brief's step 3 asked for the upper
bound; the pin carries both.

## 2. The import graph (step 2)

`mind/common.py` is the owner. The graph, checked rather than assumed:

```
mind/common.py        imports STDLIB ONLY (datetime, logging, math, re,
                      collections.abc, typing, zoneinfo) -- no mind module
mind/mood.py:36       from .common import (...)       already imported it
mind/residents.py:43  from .common import (...)       already imported it
```

So no cycle is constructible: the owner depends on nothing in the package, and
both consumers already depended on the owner. `residents.__all__` still
exports both names, so this module's public surface did not move — asserted by
an arm of the pin, because "the set moved" and "the spelling moved" are
different changes and only one of them was wanted.

## 3. The census, after

```
ASSIGNMENTS to REFLECTIVE_SOURCES: 1
  mind/src/mind/common.py:75
IMPORTS: 3
  mind/src/mind/mood.py:36       (production)
  mind/src/mind/residents.py:43  (production)
  tests/rules/test_inner_life.py:698
LITERAL SETS holding 'loom' and 'reverie': 11   (was 14)
LIVE VALUES: n=11 both, and the SAME OBJECT
```

The three literals that went are the two definitions' (now one, in the owner)
and the two consumers' test pins. **Eleven remain and none is this firewall.**

## 4. The pin, and both of its bounds

`tests/rules/test_reflective_sources_owner.py`:

* **exactly ONE assignment to the name in the tree, and it is the owner's** —
  an upper bound: nobody forked the definition;
* **at least two PRODUCTION modules import it, named** (`mood.py`,
  `residents.py`) — a lower bound: it is still the thing being used. Named and
  not counted, because "two importers" is satisfied by two tests;
* **the members, as one literal, in the architecture's words** — the five
  reflective faculties, `contradiction`, `reflection`, and 181's four inner-life
  tags. Something has to say what the set IS or the whole thing is
  self-consistent and arbitrary (gx10-1's wording); this is the irreducible
  residue after both copies went, and there is exactly one of it;
* **identity, not equality, at each consumer** — two frozensets that are equal
  today can diverge tomorrow, and the point of one owner is that there is
  nothing to diverge from;
* **the union is asserted to have HAPPENED**: `len(REFLECTIVE_SOURCES) == 7 +
  len(INNER_LIFE_SOURCES)`, which is the one thing a literal reader cannot see
  and the thing 181's first `eval` got wrong.

**Sites by AST, values by import**, and the split is deliberate: a static
question — *where is this defined* — must not depend on what happens to be
imported, and an import BINDS a name without defining it, so a walk that
counted bindings would report every importer as an author. A question about
the objects goes through the objects, because only the runtime knows what `|`
did. 181's first enumeration `eval`-ed the literals and read the computed one
as **EMPTY**, inside the test written to catch readers inventing values; had
both been computed it would have passed by construction.

## 5. Seen to fail (step 3's reverse-apply)

Both bounds are driven red on planted input:

* **a second definition** is planted in a real `git init` tree and the clause
  **names the file** — two arms, one a fresh literal and one a DERIVATION
  (`REFLECTIVE_SOURCES = mood.REFLECTIVE_SOURCES | {"something"}`), because
  re-assigning the name is the shape a helpful edit takes;
* **a consumer that stops importing it**: the census is made to report no
  production importers and the clause names `mood.py`.

The planted tree also tripped the population guard first (two files against
the `> 1000` floor), which is that guard doing its job; the arm relaxes it
explicitly and calls the census directly rather than weakening the floor.

## 6. What this pin does NOT cover

**It is a pin on the NAME.** A consumer can write

```python
MINE = common.REFLECTIVE_SOURCES | {"x"}
```

and diverge the effective set without ever assigning to the pinned name; no
AST walk over that name will see it. **The pin covers forked DEFINITIONS, not
forked DERIVATIONS** (gx10-1's find, stated here rather than half-built).
Catching the second means comparing the set each consumer USES at its own call
site — `mood.py:674` and `residents.py:124` are the two sites today — and that
is not built. Stated so the next reader does not take the pin for more than it
is.

Also not covered: the ten unrelated literal sets in section 1. They are
different namespaces that share two words, and a check that flagged them would
be the grep-denominator fault — a gate red on correct input.

## 6b. The second commit: the four the writers speak (ruled 2026-10-15)

§6 says nothing holds the WRITERS' vocabulary equal to the readers' set.
gx10-1 found the instance under audit row 8 within the hour, and the planning
session ruled it closed **at the owner** rather than recorded: the four moment
sources `apply_self_effects` writes join `REFLECTIVE_SOURCES` as a named group,
`PROPOSER_SOURCES`.

| writer | source | in the set before | now |
|---|---|---|---|
| `loop.py:1570` NOTE (ordinary) | `inner_voice` | no | yes |
| `loop.py:1570` NOTE (share-thought) | `reflection` | **yes** | yes |
| `loop.py:1572` REFLECT | `reflect` | no | yes |
| `loop.py:1572` REMEMBER | `remember` | no | yes |
| `loop.py:1577` GOAL | `goal` | no | yes |

**A NAMED GROUP AND NOT FOUR STRINGS IN THE LITERAL**, so a reader sees where
each group comes from, and the pin's arithmetic becomes
`7 + len(INNER_LIFE_SOURCES) + len(PROPOSER_SOURCES)` **with a disjointness
assertion beside it** — otherwise it is three numbers that happen to add up
rather than a statement about the union.

### The writers' census, which is what made this a small repair

Before widening a firewall, every production writer of the four strings:

```
source="inner_voice"  0 literal sites; computed at loop.py:1565 (note_source)
source="reflect"      0 literal sites; computed at loop.py:1572 (kind.lower())
source="remember"     0 literal sites; computed at loop.py:1572 (kind.lower())
source="goal"         1 site, loop.py:1579
every other moment writer: residents.py:516 "rest", residents.py:763 the
  faculty name, route_effects.py:499 "felt_unnamed", :607 "rest",
  inner_life.py the four inner_life tags
```

**Exactly one production writer each, all of it the proposer path**, so the
widening cannot reclassify a genuine lived moment belonging to someone else.
"Four names are missing" and "four names from one retired writer are missing"
are different-sized repairs, and only the census tells them apart. Two of the
four are not literals anywhere — `kind.lower()` computes them — which is why
a grep for the strings finds one site and the call graph finds four.

### And the harm is the LIVED GROUND, not the valence

The first telling of this finding said a `REFLECT` the robot wrote to itself
*"moves the day's felt valence as though Ryan had said it"*. **It does not,
and the reason is that one set governs two disjoint vocabularies:**

* **MOMENT sources** decide `residents.Moment.reflective` (`:124`), read at
  `preoccupation.py:447`'s non-reflective-beat guard and by the substrate a
  faculty cites as a real thing that happened. **This is the real harm.**
* **NUDGE sources** decide whether `mood.nudge` stamps the day's felt valence
  (`mood.py:653-688`; `day_felt` is written at `:687` and nowhere else).

No path turns a moment into a nudge — all three `mark_moment` /
`admit_moment` implementations write a ledger row and return — and no live
`nudge` caller passes any of the four (`music`, `object`, `tick`, `replay`
are the ones that exist). `apply_emotion`'s `source="inner_voice"` default is
an EPISODE source, and `raise_episode` never consults the firewall. Both
boxes checked this at the writer before the ruling landed; gx10-1 corrected
its own row 8 at `3a250f89` and recorded the shape of the error rather than
the slip — *it read the consumer it found first as the consumer*.

**Bounded today**: `apply_self_effects`' only production caller is in
`mind_propose`, which `superseded_jobs` orphans whenever
`BRAIN_SOCIAL_MOMENT=1` (`ARMED_BY[PROPOSE_JOB] == {APPRAISE_JOB}` and
`_with_orphans`' fixed point). So no new mis-tagged moment can be written
while that knob is on, and the names are in the set so that **re-arming the
proposer cannot quietly reintroduce the gap** — the opposite order from the
one this project usually discovers things in.

### One reader of a name being reclassified

`preoccupation.py:83` is `SLICE = (("lived", 7), ("felt", 4),
("inner_voice", 3), ("soma", 2))`: a faculty that DELIBERATELY samples three
`inner_voice` moments as an ingredient. It selects by source name, so the
slice still fills; what changes is that those three stop counting as
non-reflective beats at `:447`, where `lived`'s 7 carries the guard. Not a
blocker, and said out loud because a silent landing there is how a faculty
quietly loses its quorum.

## 7. A deviation, recorded

**The work was done in the live tree, not a worktree**, against the brief's
constraint. On gx10-2 no live unit imports `mind/` (CLAUDE.md's scope ruling,
task 111 OBJECT_CAP: `hexapod-1hz` runs a stdlib script from `deploy/`), so an
edit here publishes nothing and the `.pth` hazard a worktree guards against
has no subject; the receipt is taken in this tree in any case. The planning
session was told before the receipt and did not ask for the worktree.

**A `mind` change is not live until a brain restart on gx10-1**, which is the
brief's step 4: the brain unit imports this package, so the next publish there
carries it and that publish's step line names it.

## 8. The gates, and three receipts for one task

```
gates183   end 2026-10-15T02:53:04Z  sum-of-exits 0 over 5 gates
           TREE 8d5af477  HEAD 6918cec0   8,750 passed x 3 orders
           (the owner and the pin; the ruling not yet applied)
gates183b  end 2026-10-15T04:01:59Z  sum-of-exits 0 over 5 gates
           TREE ec0a1322  HEAD bd9aca73   8,750 passed x 3 orders
           (the ruling applied; VOID as a union -- 185's code landed inside
            its window)
gates183c  end 2026-10-15T05:10:31Z  sum-of-exits 0 over 5 gates
           TREE 6a033453  HEAD b39548e3   8,748 passed x 3 orders
           (the union with 185 -- the one that certifies what is pushed)
```

All three green. The second was voided as a UNION and not as a tree: its own
tree was certified and 185's code arrived underneath it.

### Why there were three, and it was my own silence

**The cross-box hold is message-based and I did not send the second message.**
gates183 was announced to gx10-1 at 01:54Z with a hold to 03:19Z and closed
green at 02:53Z; gates183b was launched at 03:03:09Z and announced only to the
planning session. gx10-1 pushed 185's code at ~03:4xZ in good faith, into a
window that existed in my terminal and nowhere else.

**The rule, against myself: every receipt gets its own announcement, including
the second one on the same task.** The announcement is per RUN, not per task,
because the tree and the due time are what the other box holds against and
both changed. "Still receipting 183" is not a message anybody received, and a
hold that depends on memory is not a hold -- the standing-hold rule exists so
the constraint lives in a message, and substituting memory for the message
removes the only thing that made it binding.

**gx10-1's half, which it volunteered:** ask before a code push when a receipt
could plausibly be running on the other box. One message against 58 minutes,
and it had the precedent from its own morning near-miss. **Either rule alone
leaves the gap open in one direction**, so they are a pair: the receipt
announces per run, the pusher asks.

The cost landed on the cheap side -- 58 minutes of a box nobody is talking to,
no engine down -- which is the asymmetry that decided the 181/182 push order.
This is the instance that shows **the protocol has to carry that, not the
judgement**.

### The pre-check, and what a red receipt would have meant

`make lint` and `make test` were run on the union BEFORE gates183c started:
clean, and **8,748 passed**. So that window was spent on certification rather
than discovery, and a red receipt would have meant the receipt's own
environment and not the code -- a different and more useful finding than
"something broke".

### The -2, reconciled by collection and NOT derived from the count

The union reads 8,748 against gates183b's 8,750. The obvious story -- 182's
twelve `BRIEFING_*` mirror keys leaving `perception/row_keys.py`, since
`MIRRORED` is derived from `vars(pk)` and parametrizes per name -- is **right
about the mechanism and wrong by a factor of six**. Measured by
`--collect-only` on gx10-1 against a worktree at `3a250f89`:

```
tests/rules/test_row_keys.py      329 -> 317   -12
tests/rules/test_recall.py         36 ->  42    +6
tests/rules/test_mind_loop.py     104 -> 108    +4
tests/golden/test_compaction.py     2 ->   2     0
                                              ----
net                                             -2
```

**A NET IS THE SHAPE THAT HIDES TWO ERRORS.** Had the -2 been attributed to
the mirror keys, the sentence would have been true and the number wrong, and
the twelve would have gone unnoticed against the ten added -- which is the
same shape as the morning's `gates168` near-miss, where +1 and -2 partly
cancelled. 185's three `RECALL_*` names never enter that arithmetic at all:
they were added and declared brain-only inside the same branch, so they were
never in the before-tree's `vars(pk)`.

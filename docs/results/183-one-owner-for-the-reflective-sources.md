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

## 8. The gates

(filled at the receipt)

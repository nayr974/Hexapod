# Task 183: one owner for `REFLECTIVE_SOURCES` (gx10-2, before 178)

Box: gx10-2 (`mind/`). Results:
`docs/results/183-one-owner-for-the-reflective-sources.md`. Author: the
planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
section 8** (the firewalls: a reflective moment is never lived ground); it
moves no audit row unless the read in step 1 finds the two copies diverged on
the live tree, in which case the 8 row's note says so with the date.

## Why

`REFLECTIVE_SOURCES` is defined twice with the same seven members:
`mind/src/mind/mood.py:101` (the valence firewall at `:675`, "a confabulated
regret stamps every moment admitted today") and `mind/src/mind/residents.py:93`
(what a reflective faculty may cite, `:123`; re-exported at `:1003`).
`becoming.py:1189` names the set in prose as its own firewall. 181 added a
source to one of them by union (`frozenset({...}) | INNER_LIFE_SOURCES`), and
gx10-2's test asserting the two equal read the computed one as EMPTY on first
writing (an `eval` over the literal; results 181 section 2). A source present
in one copy and absent from the other is reflective to the nightly pass and
LIVED to the valence, or the reverse, and no test today can see a third copy
or a one-sided addition. The pattern is the two row_keys modules' (held equal
by a test) with the better fix available: the mind package has a module both
can import without a cycle.

## Steps

1. **Census every definition and reader.** By AST over `git ls-files`: every
   assignment to the name `REFLECTIVE_SOURCES`, every import of it, every
   literal set that contains `"loom"` and `"reverie"` together (a copy under
   another name is still a copy). Print the list with file and line; it is
   the results file's first table. Read the live tree's two values side by
   side (import both modules, print the symmetric difference).
2. **One owner.** The set moves to `mind/common.py` (the one module both
   `mood.py` and `residents.py` import without a cycle; state the import
   graph you checked). `mood.py` and `residents.py` import it; `residents`'s
   re-export at `:1003` stays so its public name does not move. 181's
   `INNER_LIFE_SOURCES` joins the owner's definition, not a consumer's union.
3. **The pin.** A test over `git ls-files` by AST asserting exactly ONE
   assignment to the name in the tree AND at least two production imports of
   it, named (gx10-1's point, 2026-10-15: 'exactly one assignment' is also
   satisfied by one definition and no consumers, a constant defined, owned,
   pinned and dead; the upper bound says nobody forked it, the lower bound
   says it is still the thing being used), and that each known consumer reads
   it by import. The results say in one sentence that the pin covers forked
   DEFINITIONS and not forked DERIVATIONS (`MINE = common.REFLECTIVE_SOURCES |
   {"x"}` diverges the effective set without assigning to the pinned name) (the two row_keys modules' equality test is the shape to avoid:
   an equality between two known copies cannot see a third). The members are
   asserted as the set in the architecture's words (the five faculties,
   contradiction, reflection, inner_life). Reverse-apply: restore a second
   literal copy and watch the test name the file.
4. **Receipt** on gx10-2, pushed; nothing restarts for it until the next
   publish on gx10-1 carries it (the mind package is imported by the brain
   unit; a `mind` change is live only after that restart, which the publish
   step line names).

## Constraints

Worktree with both `uv` guards and the `__file__` assertion; no push while a
receipt gx10-1 has announced is running; the usual refusals.

## Acceptance

Results 183 with the census table, the import graph, the pin's reverse-apply
and the receipt. Report once at done.

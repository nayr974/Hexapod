# Task 199: one reverse-apply harness, tracked (gx10-2, after 197)

Box: gx10-2 (`tools/reverse_apply.py`, its tests; the three bench copies left as
records). Results: `docs/results/199-one-reverse-apply-harness.md`. Author: the
planning session, 2026-10-16. **Serves: none** (test infrastructure; it proves fixes, it is not the robot's behaviour).

## Why

The reverse-apply harness (a fix's test is run against the PRE-fix source and
must go red, then against the fix and must go green; CLAUDE.md, 2026-10-03)
exists as three hand copies: `bench/152/reverse_apply.py`, `bench/189/reverse_apply.py`,
`bench/192/reverse_apply.py`. A copy is where a clause is dropped: 164's
post-condition asserted `git diff --quiet` on a path that was uncommitted work
and reported "THE FILE DID NOT COME BACK CLEAN" on a perfectly restored tree
(gx10-2, 2026-10-13), and each copy since has re-derived the snapshot, the
restore and the two assertions by hand.

## Steps

1. `tools/reverse_apply.py`: the arms as DATA (a list of `{path, pre_ref or
   patch, tests, expect}`), the harness tracked. For each arm: snapshot the
   file's bytes and its `git diff` output; apply the pre-fix source (from a ref
   or a reverse patch); run the named tests and assert the anchored `FAILED `
   count is non-zero (and, when `expect` names it, that a named assertion
   string appears); restore; assert the bytes equal the snapshot AND `git diff`
   on the path is byte-identical to the pre-arm output, printing which state it
   saw (clean or dirty baseline); drop the module's `.pyc` and push the source
   mtime forward on every write (the same-second bytecode trap, 112 C.9).
2. A run on an unmutated tree first; stop if red (a failing baseline proves
   nothing and looks like proving everything).
3. Tests with a fixture repository: an arm that goes red then green passes; an
   arm whose test stays green on the pre-fix source is reported as NOT
   REPRODUCED and fails the run; an arm whose restore differs by one byte fails
   loudly; a dirty-baseline path restores to dirty and is reported so.
4. The three bench copies gain a one-line header pointing at the tool; they
   are not edited otherwise (records). `pytest` is invoked without a second
   `-q` (addopts already carries one; `-qq` suppresses the summary).
5. Receipt in the classifier's mode (LIGHT expected); announce the run to
   gx10-1; report once at done.

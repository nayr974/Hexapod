# 233: the push gate announces what it is sending, not what the other box sent

Box: **gx10-2** (owner of `tools/push_gate.sh` since 209; a tools path, so a
receipt). Author: the planning session, 2026-10-19 11:4xZ, on gx10-1's
measurement at 11:30:11Z (results 225's push-span part). Serves
**`docs/architecture/personality.md` section 14's rule** (the record's gates:
the ANNOUNCE line is the instrument the two boxes use to tell each other what
is moving). Third person.

## The fault, measured (gx10-1, one call, 11:30:11Z)

`announce_push` (`tools/push_gate.sh:300-303`) computes its span as
`git diff --name-only "$(git rev-parse origin/main)..HEAD"`, a TREE-TO-TREE
diff, so it counts every path the OTHER box changed on origin that the pushing
branch still holds in its older form. On gx10-1's 225/227/229 docs push:

```
b136ea96..be855d3a                            -> 12 paths   (what the gate announced)
$(merge-base be855d3a b136ea96)..be855d3a     ->  4 paths   (the true outgoing span)
```

Eight of the twelve were gx10-2's and the planning session's files. Staleness
is excluded as the cause (the ref had been fetched 95 s earlier); the diff form
alone does it. A second defect on the same line, unmeasured: `announce_push` is
called before `do_push_docs`'s own `git fetch` (`:667` against the fetch inside
the route), so the base can also be stale. The line's own next sentence says
"it is the gate's own figures and not a retyped span", which tells the reader
not to re-derive it: the authority-asserted-in-its-own-output shape, in the
instrument both boxes read. CLAUDE.md's 2026-10-03 entry already states the
mirror for the INCOMING check (its base is `merge-base HEAD origin/main`,
never HEAD); the outgoing direction had not been written down, including in
the gate. gx10-1 made the same error by hand one minute before the push (7
where its agent had read 4) and recorded it.

## Steps

0. **Re-read the premises** (`announce_push` and every caller at `:618`,
   `:643`, `:667`; where each route fetches; `union_verdict`'s own base at
   `:671`, which may carry the same form). Record any line that does not
   reproduce.

1. **The span's base is the merge-base.** `announce_push` diffs
   `$(git merge-base HEAD origin/main)..HEAD`, after a fetch (or it prints
   that its base is as of the last fetch, with the stamp); every other
   expression in the file that computes an outgoing span takes the same base,
   found by reading the file and not by one grep.

2. **A test that drives the defect.** A fixture repository where the other
   side has moved a path the pushing branch does not touch: the pre-fix
   expression counts it (the live defect, a count asserted by reverse-apply),
   the fixed one does not; and a path the pushing branch DID change still
   counts. The announcement's count is asserted against `git diff --stat` of
   the true span in the same arm.

3. **The ANNOUNCE line names its base** beside the count (the merge-base's
   short hash and the fetch stamp), so a reader can re-derive it, and the
   sentence "not a retyped span" stays true.

## Acceptance

Results 233 with the measurement and the reverse-apply red; receipt by
`tools/receipt_mode.py` (a tools path: whatever it classifies), announced to
gx10-1 with its tree and due time. Order on gx10-2: before 226 (a half-hour
change; 226 is the night's), unless 226 is already past its step 0, in which
case right after it. No personality.md row moves (section 14's rule, not a
system).

LANDED AND DONE 2026-10-19 11:52Z (gx10-2): on origin at b66a14c8 with results 233; gates233 LIGHT green on tree b460086d (11:40:04Z to 11:49:33Z, 2 gates 0, 9,549 passed plus 14 skipped, 4 new arms); no rebase. The ANNOUNCE line now names its base and fetch stamp (`base 98b4b33e (merge-base HEAD origin/main; fetched 11:49:56Z)`), and its own push's agreement with the old form is NOT evidence (nothing of the other box's had landed); the arms are, the reverse-apply first. Two expressions read and deliberately left: the `git log` outgoing-commits range (always correct: `A..B` is a COMMIT range to `git log` and a TREE PAIR to `git diff`, two meanings one line apart) and `union_verdict`'s base on the docs route (sound only because the rebase above it makes HEAD a descendant; annotated, not copied).

LIVE 2026-10-19 13:51Z on gx10-1 with 232 (the 12:05:34Z restart) and demonstrated on its pushes: the pre-233 copy announced 12 for 4 and 11 for 2; origin's copy 1 for 1 with its base and fetch stamp.

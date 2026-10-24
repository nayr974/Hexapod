# 280: a hold's due time travels with its release condition

**Serves `docs/architecture/personality.md` section 14's rule** (the record's
gates; no row moves). Box: gx10-1 (`tools/push_gate.sh` and the announcement
line are the receipt hold's instruments, 240). Results:
`docs/results/280-a-holds-due-time-travels-with-its-release-condition.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
After 275 (273 is mid-flight and this is a different surface from its step 3,
which prints the due time of a RUNNING window).

## Why

gx10-1's reading, 2026-10-24 22:xxZ, on gx10-2's gates277 hold: the
announcement said due 21:35:03Z and the hold stood 11 minutes, because a
green receipt releases on its own push (`push_gate.sh:259`, "verify this")
and the ceiling is reached only by an author who took a receipt and never
pushed. A peer reading `--takes` empty 31 minutes later inferred the hold had
never been taken, which was wrong in the direction that accuses a peer. One
observation, an empty `--takes`, is consistent with three causes: released on
its own push, expired at its ceiling, never taken. The due time is an UPPER
BOUND and nothing beside it names the release condition.

## Steps

1. **The announcement names the release.** The hold line (240's shape) carries
   its due time AND its release condition in one clause: "released on this
   box's push, or at <due> if none"; the wording lives in one place both
   boxes' scripts read, not retyped.
2. **`--takes` says which kind it read.** An empty `--takes` prints what it
   can tell apart: the last done-ref seen for the box (the push that released
   it, with its hash and stamp) or "no take ref recorded"; a reader can then
   tell released from never-taken, and expired from released by the stamp
   against the due time. The test drives all three causes and asserts three
   different lines; the pre-fix output is seen to be one line for all three.
3. Results: the three lines, the test, the receipt's reason line; one line
   naming the first announcement that carried the clause.

Constraints: the hold protocol itself (240) is not changed, only what it
prints; nothing live is touched; `-m "not live"`; report once at DONE in the
fixed shape.

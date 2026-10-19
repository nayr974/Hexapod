# 239: an audit row cannot say "not yet live" about a commit the robot runs

Box: **gx10-2** (`tools/record_check.py`; a tools path, so a receipt). Author:
the planning session, 2026-10-19 21:1xZ, on gx10-2's own fault found by gx10-1.
**Queued for the NEXT session** (Ryan's 2026-10-19 stop order covers the items
listed before it). Serves **`docs/architecture/personality.md` section 14's
rule** (the audit is the one document whose purpose is to say what runs).
Third person.

## The fault

A worker that lands code writes "IN THE TREE, NOT YET LIVE, live at gx10-1's
next gated brain restart" into the audit row, and the worker that makes it live
is a different session, so the clause rots by construction unless the publisher
corrects it. On 2026-10-19 it happened twice in gx10-2's hands: 232's 7.3 row
read NOT YET LIVE for four hours after the 16:35:36Z publish, and 230's 2.1 row
longer; gx10-1 found both by accident when its own 3.2 edit produced a row
asserting both tenses at once. A habit failed twice in one day; the mechanism
exists: `record_check.py` already parses the audit table, and a row whose note
says NOT YET LIVE while the commit it names is an ancestor of the live tree is
a detectable contradiction.

## Steps

0. **Re-read the premises** (what the audit rows actually say when a landing is
   not yet published; how each names its commit, if it does; what
   `record_check.py` parses today; how the planning session's Windows run of
   the tool could know the live tree, which it cannot read: the check needs the
   live HEAD as an INPUT, so on gx10-1 the publish step supplies it and
   elsewhere the check is skipped by name, never silently). Record what does
   not reproduce.

1. **The row names its commit** when it says NOT YET LIVE (the landing hash,
   already in the results), in a form the checker parses; a NOT YET LIVE note
   without a hash is itself a finding.

2. **The check.** `record_check.py --live-head <hash>` (gx10-1 passes its live
   HEAD at every publish step line; the push gate on gx10-1 passes it too) fails
   on any row whose note says NOT YET LIVE while its named commit is an ancestor
   of `--live-head`, naming the row; without the flag it prints that the tense
   check was not run, never a clean pass over a blind input.

3. **Tests.** A fixture audit with a NOT YET LIVE row naming an ancestor fails;
   the same row naming a non-ancestor passes; a row with no hash is a finding;
   no flag prints the skip by name; by reverse-apply the pre-fix checker
   passes the 232 shape (the live defect).

## Acceptance

Results 239; receipt by `tools/receipt_mode.py`, announced to gx10-1; the
publish step line on gx10-1 gains the flag (one line in `restart_ordered.py`'s
step line or the push gate, gx10-1's half, named in the results). No
personality.md row moves.

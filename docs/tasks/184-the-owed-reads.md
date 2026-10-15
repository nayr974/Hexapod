# Task 184: the owed reads of the audit (gx10-1)

Box: gx10-1 (the brain's tree and its store; read-only, no window, no
restart). Results: `docs/results/184-the-owed-reads.md`. Author: the planning
session, 2026-10-15. **Serves `docs/architecture/personality.md` sections 3.8,
7, 8 and 11**: it moves the six READ OWED rows (3.8, 7.1, 7.2, 7.4, 8 the echo
cut, 11) to LIVE, BUILT-OFF or NOT BUILT, each with its citation, in the same
push as the results.

## Why

The audit of 2026-10-14 left six rows READ OWED: a claim the architecture
makes that nobody had checked against the code or the store. An owed read is
a row the document cannot stand on, and the gate (179) counts the audit stale
against the newest landing, so the rows are settled while the box's queue is
otherwise waiting on Ryan.

## The six, each with what settles it

1. **3.8 motive gains from the nightly pass.** Does the nightly pass write the
   gains the drives read (`mind/drives.py`, `mind/nightly.py`, `becoming.py`)?
   The writer's source, the key it writes, the reader's source, and whether
   the store holds a row written by that writer (count by key, never the
   values). LIVE if written and read; BUILT-OFF if the writer exists behind
   a knob that is off (name the knob and its live state from the child's
   environ, one name); NOT BUILT if no writer.
2. **7.1 whether the identity files are Ryan's.** The three context tiers'
   identity files (`prompts/`, the bootstrap): who writes them (a hand, the
   nightly pass, both), whether any line of them is his words (a tier that
   renders his turns is his; the 73 A.2 precedent), recorded as lengths and
   shas with the writer named, never the text.
3. **7.2 the private-session exclusion.** Recall's source filter: is
   `reachy-iv` (and any other hidden session) excluded from the sessions
   recall reads, at the query (`brain/.../recall`, `history`), shown by the
   predicate in the code and by one count: rows recall could return from
   that session against rows it does return (0 of N, with N non-zero).
4. **7.4 the identity file's byte-guarded floor.** The soul floor the nightly
   pass may not write below: the constant, the guard's line, and a reverse
   check that the guard fires (a test exists, or its absence is the finding).
5. **8 the echo cut.** The firewall that stops the robot's own voiced words
   from being folded back as his: the filter's line, what it keys on, and a
   count over moments of the robot's source folded against his (0 of N).
6. **11 the six-domain map as navigation.** The console's six-domain map
   (`docs/architecture/personality.md` section 11): does the console's
   navigation carry it (route and template), or is it the document's word
   only? A route listing by name, no store reads.

## Rules

A "no writer" or "no reader" is established from the SOURCE by following the
calls, never from a census; a count carries its query; a status row's age is
beside its status; each row's new status is one of the four words with the
citation in the note; the audit header's date moves. `-m "not live"` on any
test command; no `SELECT json`; the store's row keys are counted by prefix,
never listed; nothing restarts.

## Acceptance

Results 184 with the six reads, each a citation and a count where one
applies; the six rows moved in the same push; `record_check` clean. Report
once at done.

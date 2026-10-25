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

## AMENDMENT 2026-10-25 05:34Z: THE GREEN-AGAINST-GREEN TIEBREAK GOES IN THE HOLD LINE (gx10-1's finding, 2026-10-25 05:xxZ; incidents.md)

Step 1 also: when two green receipts hold each other, the hold line names the resolution, "if both green: the push that unblocks held work goes first, the other re-receipts on the union"; and `--takes` showing two done-refs prints that sentence beside them. The mechanism (the second push loses its receipt regardless of order) is in incidents.md under this date; 280 cites it. Step 6's 93 wording for 274 is the SINGLE assertion that `$R` is this run's file before any read of it (gx10-2's refinement), not a tree id beside the quote.

## AMENDMENT 2026-10-25 05:49Z: A COLLECTED COUNT TRAVELS WITH ITS IMPORTORSKIP CENSUS (gx10-2's caveat, gx10-1's confirmation, 2026-10-25)

"Collected is a property of the tree" holds only while nothing prevents collection: a column-0 `importorskip` whose module does not resolve removes a file's arms with no arm added or removed, so a box installing that module moves collected by the file's count and cross-box arithmetic diverges silently (the two boxes agreed twice because both lack `cv2`). Step 2 also: the receipt line's collected count carries the census of column-0 importorskips (CLAUDE.md's regex) with each module's resolve verdict ON THIS BOX and the arm count it gates; a reconciliation across boxes reads that list first.

## AMENDMENT 2026-10-25 05:51Z: AN UNCOLLECTED FILE PRINTS NOTHING (gx10-2's generalisation, gx10-1 confirmed on both boxes)

The test gate names skip reasons and reports the live set by count, so a skipped ARM is visible and a FILE that never collects leaves no line; 34 arms stayed dead across every receipt both boxes ever took. The importorskip census above is the detector; step 2 also prints, per column-0 importorskip, "collects N here" or "COLLECTS NOTHING here: <reason line>", so an absent file is a printed line and not a silence.

## AMENDMENT 2026-10-25 07:13Z: TWO PRACTICES FROM 274 STEP 6, FOR THE RECORD 280 KEEPS

A citation into a file under concurrent edit is by symbol with no line number (now a CLAUDE.md line). A count a reader can grep carries the grep's denominator and names the subset that is the subject ("three of the five `exit 97` are statements; two are message text"), because a true sentence a grep appears to refute reads as a false one.

## AMENDMENT 2026-10-25 07:30Z: STEP 4, THE CITATION SWEEP (gx10-1's auditor at 274's arm)

19 of 21 `tick.py:`/`ingest_head.py:` line citations in live code were stale on origin before 274; 274 re-aimed 7 and left 12 in a table in results 274 with resolved targets. Step 4 (gx10-1): re-aim those 12, each spelled from the repo root; `overview_views.py:68` cites `tick.py:768` for a `describe` that does not exist in `tick.py` (it is on the stages), so that one is re-aimed at the stage that owns it, named in results. The auditor keys on FILENAME: it is given repo-root paths or it resolves a brain citation against RRRobot's unvendored tree. A hand-run `make test` from a worktree without PYTHONPATH tests the live tree (CLAUDE.md line, this date).

## AMENDMENT 2026-10-25 09:03Z: ONE MORE FOR STEP 4, AND A NOTE ON THE UNION ROUTE

`docs/results/251:2166` cites `tools/push_gate.sh:896-921` for `do_push_docs_union`; the function is at `:1145-1171` on origin/main (a results file is annotated, never rewritten: a SUPERSEDED note by the planning session if 280 judges it worth one). The union route itself is sound: it asserts the incoming span and THEN rebases (`:1159-1163`); an operator who rebases by hand first hands it an empty span, which results 251's 2186-2200 part already records. 280's hold-line work says nothing about it; this note is here so the next reader of 274's `incoming paths (0)` line knows why it is vacuous and where the real verdict is (274's results, the by-hand run against 9f4dd787..9cc6f00a).

## AMENDMENT 2026-10-25 09:10Z: STEP 5, THE RECEIPT NAMES ITS SKIPS (gx10-1's gap in 274's receipt, ruled here because 280 is the brief about what the receipt line can tell)

gates274 ran the suite and the replay gate with `-q` and no `-rs`, so the skip COUNTS (16 and 2) are in the record and the skip NAMES are not; the perception rule's "a receipt NAMES skipped gates and why" was met by count only, and a hand `--collect-only` is another process, not the gate. Step 5 (gx10-1): `-rs` on the suite and replay invocations in `tools/window_receipt.sh` (SHARED_INFRA, so 280's receipt falls FULL by the classifier), the skip names landing in the gate log; the test drives a known skipping arm and reads its name in the log. Replays run inside every FULL receipt (`Makefile:67`: the replay gate alone after the suite), so a brief on gx10-1 names no separate replay arm.

## AMENDMENT 2026-10-25 09:39Z: STEP 6, THE RECORD GATE's EXEMPTION IS A FIELD, NOT A SENTENCE; AND TWO MORE FOR STEPS 4 AND 5 (gx10-1's findings at 274's results)

(1) `tools/record_check.py:105` and `:279` exempt a results file from the audit-date clause when a SENTENCE in it matches NO_ROW_MOVED; results 274's 0a.17 part contains such a sentence about step 0a, so the whole file was exempt and its `Dated` line was re-dated by hand; quoting the sentence in a correction re-armed the exemption. Step 6 (gx10-1): the exemption is a declared header field (`no-row-moved: <reason>`) read once, never a body match; the test plants the sentence in a body and sees the pre-fix check skip the file and the post-fix check read it. (2) Step 5 also: `window_receipt.sh:434`'s `grep -m1` under a 3,000-line `printf` writes `printf: write error: Broken pipe` into the certifying log; the pipe is drained or the read is done in the shell, the log carrying no noise from the instrument. (3) Step 4's pile: `docs/results/251:2175`'s block holds SIX stale `push_gate.sh` citations (not `:2166`, which is valid).

## AMENDMENT 2026-10-25 11:02Z: ONE MORE FOR STEP 4's SWEEP

`perception/src/perception/ingest_head.py`'s `AppRestarter` docstring (`:1778-1786` at cac48195, blob eeec9f0b; an agent cited `:1273-1276`, which does not resolve) says `consider()` "still records its suppressions ... dated evidence"; `consider()` returns None for every non-dark state, so for frozen and error faults it records nothing. The sentence is reworded to say what it does (dark only), 275 having filled the hole.

## AMENDMENT 2026-10-25 20:57Z: STEP 7, THE CLOCK GATE's ARTEFACTS ARE RE-DERIVED BY PROPERTY (gx10-1's reading at gates282)

`tools/pytest_clock_shift.py`'s `ARTEFACTS` (`:164-175`) is an exact-id allowlist checked for equality in `check()` (`:178-201`): an unknown failing id is a finding, a missing artefact is its own red, so the filter cannot miss a literal in a new file. The hole is the mirror: a test that KEEPS an artefact id while acquiring a genuine calendar literal stays inside the list and the gate reads OK; nothing ties an entry to the PROPERTY that earned it (an age of a file the test itself made). Step 7 (gx10-1): each artefact's exemption is re-derived by that property at check time (the shifted failure's message names the file age or the entry is a finding), the five current entries driven through it, and a test plants a literal in an artefact-named test and sees the pre-fix check pass and the post-fix check red.

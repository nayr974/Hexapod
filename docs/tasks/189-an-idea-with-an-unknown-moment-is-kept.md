# Task 189: an IDEA with an unknown moment is kept, and the budget's query is honest (gx10-2, after 178)

Box: gx10-2 builds (`brain/mind_loop/inner_life.py`, the frame in `prompts/`,
tests); gx10-1 publishes and re-reads. Results:
`docs/results/189-an-idea-with-an-unknown-moment-is-kept.md`. Author: the
planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
sections 4.1 and 6.3** (the inner life's ideas for later; the agenda that
spends them); it updates the 4.1 note.

## Why

1. **Three IDEAs were written and all three refused** (results 186 section 5,
   corrected by gx10-2 from gx10-1's first-hour read: drops
   `idea_unknown_moment` 3, malformed 0). The model produces the half of
   decision 71 Ryan named last, and the parser throws it away for naming a
   moment outside the closed set. Results 181 and 186 had said "the model
   never wrote an IDEA"; it did, and the field 186 added answered against us
   on its first hour. The repair the planning session rules: the model is
   TOLD the closed set in the frame (the moment names, one line), AND an IDEA
   whose moment is unknown is kept with the default moment (the agenda's
   "when he is back and not busy" or its nearest named equivalent; say which
   and why) and counted under `idea_default_moment`, never dropped. A refusal
   stays only for an IDEA with no subject. The vocabulary is not widened by
   this brief; a new moment name is the architecture's to add.
2. **`_rows_since` truncates to the 500 newest rows BEFORE the window bound
   and 186's `run_id` predicate** (results 186 section 9a). Post-186 the
   budget can read ZERO while spent the day a per-tick row type returns. The
   predicate and the window go into the WHERE; the limit, if kept, applies
   after them, and a test seeds 600 refusal-shaped rows above six passes and
   asserts the count reads 6.
3. **An admission refusal is free against the budget** (section 9b): the
   engine refuses admission most reliably when it is in trouble, so the
   restraint is weakest where it should be strongest. Not fixed here: one
   read, over the rows that exist, of admission refusals by hour beside the
   engine's state (the warm pass's tier-a row), and a sentence on whether the
   correlation is there (0 of 12 exposures today is not a baseline). A
   design change waits on that read.

## Steps

0. **The scene trigger is disabled** (RYAN-DECISIONS 75, 2026-10-15: "yes
   disable it"): `scene_change` leaves the trigger table (its arming row
   kept as a dated comment naming 151's object churn as the reason, and the
   return path Ryan named: the old design keyed this on a NOVELTY SCORE from
   SEV's events, so when the trigger comes back it is armed by SEV novelty
   above a floor, never by `object.enter`, with a specific question); the
   other three triggers stay;
   a test asserts the trigger set equals the three; the 4.1 note says so.
0b. **The receipt no longer holds on the grid** (RYAN-DECISIONS 77): `tools/
   four_gates.sh` keeps the grid read and its verdict line, which names the job
   the window kills and what recovers it; the `exit 95` path goes and
   `--force-window` with it (a flag that forces nothing teaches the next reader
   that windows are held); `tools/job_grid.py` keeps its exit 95, the tool
   reporting a clash. `tests/test_four_gates.py`'s refusal and forced arms
   become assertions that the receipt does NOT hold, driven to fail on the
   current script first.
0c. **`push_gate.sh:63`'s `CODE_SUBTREES` gains `console/`** (and any other
   directory a live unit serves that the list omits; enumerate against the
   brain unit's imports and the static files it serves): the docs-union route
   asserted eleven subtrees byte-identical to the receipted tree and never
   compared the directory holding 188's 115 lines (gx10-1's finding; the
   incoming side was covered by `union_check.py`'s prefixes, the receipt-
   validity side was not). A test plants a `console/` change and watches the
   route refuse.
1. The frame names the moment set; the parser keeps an IDEA with an unknown
   moment under the default, counted; fixtures by calling the parser with
   the three shapes (known, unknown, no subject); reverse-apply shows the drop.
2. The budget query's WHERE carries the window and the predicate; the
   600-row test; reverse-apply shows the zero.
3. The read in 3 above, with its query, in the results.
4. Receipt announced per run; gx10-1 publishes by a gated restart (grid
   consulted; 187 is in) and re-reads the first hour: IDEAs by outcome
   (kept known, kept default, refused no subject), the agenda rows with
   origin `inner_life` counted, the budget series.

## Constraints

Rows carry kinds and counts; an IDEA's subject is the robot's words in the
mind's store only; `-m "not live"`; the usual refusals.

## Acceptance

Results 189 with the three reverse-applies, the admission read, gx10-1's
first-hour re-read, the 4.1 note. Report once at done.

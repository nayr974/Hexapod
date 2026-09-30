# Task 127: the memory wipe erases the whole ledger

Ryan, 2026-09-30, in the cloud session, answering RYAN-DECISIONS 25: "yes,
erase the whole ledger. This feature is designed for essentially a one-time
go-live reset".

- **Who and where:** a cloud Claude Code session, directly on `main` from
  `45ed553`.
- **Live after a gated brain restart on gx10-1.** The wipe runs only when Ryan
  starts it.

## 1. Why the recommendation changed before he ruled

Entry 25 first recommended keeping the ledger minus its rows with words or
names, on the premise that the ledger is the system's log. **Read in the code,
it is also memory:**
- the memory tool's `mark_moment` writes its marked moments as ledger rows,
  and the mind's nightly episodic faculty reads them back
  (`mind/episodic.py:266`);
- the people and rhythm faculties read perception's arrival rows
  (`mind/people.py:243`, `mind/rhythm.py:616`).

A wipe that kept the ledger would keep part of what it exists to erase.
Nothing breaks without it: the scheduler keeps its state in `jobs` and "nothing
reads [the ledger] back" (`scheduler/ledger.py`'s header). The wipe's backup,
written first, is the record of everything before.

## 2. What changed (`brain/console/danger.py`, the Danger page)

- **`WIPE_WHOLE = ("ledger",)`.** The table is erased whole; its search index,
  `ledger_fts`, follows by its delete trigger. `ledger` leaves `KEPT_TABLES`.
- **Outside the confirmation total.** Perception writes ledger rows every
  second, so a phrase "wipe N" that counted them would never match, and the
  recount after the stop would always refuse. The dry run reports the ledger
  as `erase_whole` with its count at that moment, and the page shows it under
  the erased list with that reason.
- **`VACUUM` after the commit.** Both writers are already stopped, and it
  leaves no erased text in SQLite's freed pages (the review's M9 point).
- `left_after` includes the ledger, so the result proves it is empty.

## 3. Verified

**`tests/contract/test_console_danger.py`:**
- The erase test now asserts the ledger and `ledger_fts` are empty and that
  the backup still holds the ledger.
- New: `test_the_ledger_is_erased_whole_and_its_growth_never_moves_the_phrase`.
  A ledger row written between the dry run and the erase changes neither the
  phrase nor the recount, and is erased too; `PRAGMA freelist_count` reads 0
  afterwards.

**Three mutants, each caught** (`.pyc` dropped, mtime pushed forward, file
restored by sha `0faa3623b6e69e95…`):
- skipping the ledger: 2 failed;
- skipping the VACUUM: 1 failed;
- counting the ledger into the phrase: 2 failed.

**Records corrected beside what they said:**
- `docs/contracts/console-api.md`'s wipe row;
- results 116 section 1.3 ("The ledger is kept");
- entry 25 moved to Answered with Ryan's words.

## 4. Gates

- **`make lint`:** ruff clean, and shadow-lint clean on 492 files.
- **`make test`** on the final tree, 2026-09-30 06:59:28Z to 07:07:44Z:
  - **6,904 passed, 30 skipped, 1 xfailed, exit 0**, with zero test-verdict
    lines;
  - no file was written during the run.

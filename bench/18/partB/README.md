# bench/18/partB

Task 18 Part B (becoming, rituals, episodic, people, intentions) on `gx10-1`.

| file | what |
|---|---|
| `verify-migration-0008.py` | verifies `0008_ledger_faculty_sources.sql` on a **copy** of a store taken with the SQLite backup API over a read-only connection. Adapted from `bench/14/partA/verify-migration-0007.py`, which was 0006's and 0005's before it. Usage: `python3 verify-migration-0008.py <migration.sql> <source.db> [work_dir]` |
| `00-migration-0008-live-snapshot.txt` | its output against `~/.local/share/hexapod/hexapod.db` (14,032 ledger rows, schema 7 → the widened CHECK), including the 56,128-row scale run. `VERDICT: PASS` |
| `01-tests-partB.txt` | the test and lint runs, with the per-file counts |

The copies the script makes (`snapshot.sqlite`, `after-0008.sqlite`,
`scale-0008.sqlite`, up to 69.8 MB) stay in the session scratchpad and are not
kept: nothing over 5 MB goes under `bench/` (CLAUDE.md, the 2026-09-07 rule),
and they are reproducible from the live store with one command.

The live store was never written to: every run opens it `mode=ro` and backs it
up before touching anything.

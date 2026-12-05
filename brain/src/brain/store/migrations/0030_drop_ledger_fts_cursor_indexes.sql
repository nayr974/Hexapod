-- 0030: `ledger_fts` dropped; `ledger(source, id)` and `turns(session_id, id)`
-- added; `ANALYZE`. BRIEF 797 (Ryan, 2026-12-04: "Drop the index.").
--
-- WHY. docs/results/794-store-health.md, gx10-1 read-only, 2026-12-04:
--   * `ledger_fts` was 1.61 GB of a 7.28 GB file: an FTS5 index over EVERY
--     ledger row's whole json, fed by three triggers, so every append paid one
--     FTS insert. Nothing in production searched it: recall's ledger leg reads
--     `ledger_recall_fts` (0024) and only fell back to this one on a store
--     without that; the console's `/api/state/ledger_fts` was the other
--     reader. Both are removed in the same landing.
--   * presence's perception-cursor read (`mind_loop/presence.py:
--     read_undelivered`, 222.9 ms, ~60/min) and the scene's gateway-cursor
--     read (`social/scene.py:SceneTask._rows_after`, 297.3 ms, >= 12/min) are
--     `source = ? AND id > ? ORDER BY id LIMIT n`. The source-led indexes
--     (`ledger_source_ts`, `ledger_source_event_id`) answer that by SORTING
--     every row of the source (3.2 M, 4.6 M) to keep 50 or 100.
--     `ledger_source_id` makes each a range seek with no sort, and
--     `turns_session_id` does the same for a session's newest lines
--     (`RunEngine._late_lines`, the moment's session turns).
--   * `ANALYZE` once after the builds. NOTE 0028's warning: with
--     `sqlite_stat1` present the planner may plan the curiosity reads over
--     `state` (5 k rows) as a scan; that is a few ms, and planning asked for
--     the statistics. On a fresh or small database it writes a few rows.
--
-- WHAT. The three triggers first (a trigger naming a dropped table fails the
-- next append), then the table, which takes its shadow tables
-- (`ledger_fts_data`, `_idx`, `_docsize`, `_config`) with it. No ledger row
-- is touched: `ledger_fts` was external content, the json lives in `ledger`.
-- `ledger_recall_fts` and its triggers stay as they are.
--
-- IDEMPOTENT: every statement is IF EXISTS / IF NOT EXISTS, and ANALYZE
-- recomputes the same statistics, so a second run changes nothing.
--
-- A MIGRATION THAT REBUILDS `ledger` OR `turns` (0018's or 0029's method)
-- takes these indexes with the old table and must recreate them, and must
-- NOT recreate `ledger_fts` (0005, 0007, 0008 and 0018 do, and on a fresh
-- database this file then drops it again).
--
-- NOT HERE: the VACUUM that gives the freed pages back to the disk. It cannot
-- run in a transaction, needs free disk of about twice the file in WAL mode
-- (a temp copy and a WAL of the whole file), and an exclusive hold of the
-- file for minutes, so it is a landing step run by hand with the brain
-- stopped (brief 797's runbook), not a statement every fresh store runs.
--
-- COST ON THE LIVE STORE (8.7 M ledger rows, 4.23 GB): two index builds that
-- each read the whole table (`ledger_source_id` about 0.2-0.3 GB), a drop that
-- moves 1.61 GB of pages to the freelist, and ANALYZE over every index. Done
-- with the engine down (CLAUDE.md, THE ENGINE: a bulk write to gx10-1's NVMe).

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

CREATE INDEX IF NOT EXISTS ledger_source_id ON ledger (source, id);
CREATE INDEX IF NOT EXISTS turns_session_id ON turns (session_id, id);

ANALYZE;

COMMIT;

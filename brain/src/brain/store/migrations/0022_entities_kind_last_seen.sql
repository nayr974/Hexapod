-- 0022: an index on `entities (kind, last_seen)`, so a roster read is a range
-- read and not a sort of the whole table.
-- BRIEF 393 (3).
--
-- WHY. Every roster read is `scan_entities` (`context/assembly.py`): the
-- newest 12 `person` rows and the newest 64 `object` rows, each
-- `WHERE kind = ? ORDER BY last_seen DESC LIMIT ?`. With only `entities_kind`
-- the plan is `SEARCH USING INDEX entities_kind (kind=?)` + `USE TEMP B-TREE
-- FOR ORDER BY`: every row of that kind is read and sorted to keep 64. The
-- comment above `ENTITY_SCAN` sized it against a 246-row table; on gx10-1 at
-- 2026-11-07 18:2xZ the table held 218,208 rows, 216,899 of them objects.
--
-- WHAT IT COST, measured read-only on gx10-1 (`Store.open_read_only` on the
-- live file, `RenderedViews.render_all` timed, cProfile): one render 197 ms of
-- CPU and 54 MB read through 13,215 `read(2)`s of 4 KiB pages, 189 ms of it in
-- `scan_entities`' object read. `RenderedViews.on_write` renders on every
-- `state` write, debounced to 0.5 s, and `state.body_pose` is written about
-- five times a second, so it rendered 19 times in 10 s (`ROOM.md`'s mtime,
-- sampled every 20 ms): about 375 ms of every second on the brain's event
-- loop. The loop's own thread read 113 MB/s through 27,600 page reads a second
-- (`/proc/<pid>/task/<tid>/io`, 10 s) at 44-46% CPU with the room empty. Every
-- store-socket call perception makes waits behind a render, which is the pose
-- read's p95 of about 180 ms (391). The turn's own `LiveBlockSource` reads the
-- same scan once per turn.
--
-- WHAT THE PLANNER DOES WITH IT, on an in-memory copy of the live table
-- (218,210 rows; `bench/393/entities_index.py`):
--
--   BEFORE  object, LIMIT 64   SEARCH USING INDEX entities_kind (kind=?)
--                              USE TEMP B-TREE FOR ORDER BY       215.28 ms
--   AFTER   object, LIMIT 64   SEARCH USING INDEX
--                                entities_kind_last_seen (kind=?)   0.12 ms
--   BEFORE  person, LIMIT 12   the same plan as the object read      0.83 ms
--   AFTER   person, LIMIT 12   the new index                         0.03 ms
--   CREATE INDEX on the copy                                        75 ms
--
-- The order is the same rows: SQLite sorts NULL lowest, so `DESC` puts the 23
-- person rows with no `last_seen` last under either plan.
--
-- THE TABLE IS REBUILT BY 0011, 0012, 0015 AND 0017, and each of those
-- recreates its indexes by name. `schema.sql` declares this one beside
-- `entities_kind`, so a fresh database and a migrated one have the same shape
-- and a future rebuild copies the declaration it can see.
--
-- THE WAY BACK. A build before this one refuses a store at version 22
-- (`migrate.py`, `SchemaVersionError`). The index itself is harmless to older
-- code; going back past 393 means the version rows, not the index.

BEGIN;

CREATE INDEX IF NOT EXISTS entities_kind_last_seen ON entities (kind, last_seen);

COMMIT;

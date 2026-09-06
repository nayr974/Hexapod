-- 0004: `ledger_fts`, the second FTS5 leg recall reads.
--
-- WHY. Task 11 Part C: recall is "sqlite-vec KNN + FTS5 MATCH over `turns` and
-- `ledger` text in one pass". `turns_fts` has existed since 0001; the `ledger`
-- half did not, because task 08 built the store before there was a recall
-- module to read it. Nothing else in the schema changes: no column is added,
-- no table is rebuilt, and the `embeddings` table already declares
-- `FLOAT[384] distance_metric=cosine`, which is bge-small's width -- the model
-- this slice picked was picked to fit the table, not the other way round.
--
-- WHY 0004 AND NOT 0003. The task 11 brief assigns this number so that Part B
-- and Part D can take one of their own without three agents colliding on a
-- file name. **If 0003 lands after this file has already been applied to a
-- live database it will never run there**: `brain/store/migrate.py` skips
-- every migration whose version is at or below `MAX(version)` in
-- `schema_migrations`. The live store at ~/.local/share/hexapod/hexapod.db is
-- the one database this matters for. See bench/11/partC/STORE-NOTE.md.
--
-- HOW, and why it is correct on a fresh database. The rule 0002 set: a
-- migration that edits `schema.sql` must also be correct against a database
-- that already has the new shape. `CREATE VIRTUAL TABLE IF NOT EXISTS` and
-- `CREATE TRIGGER IF NOT EXISTS` are no-ops there, and the FTS5 'rebuild'
-- command reproduces the same index from the same content table whether it
-- runs over zero rows or over a year of them. So this file is idempotent and
-- runs unconditionally.
--
-- The rebuild is what backfills the rows `ledger` already holds; the triggers
-- only see writes from here on. On the live store that is a few thousand rows
-- and milliseconds. `executescript` on the migrator's autocommit connection
-- adds no transaction, so the BEGIN/COMMIT below is the transaction.

BEGIN;

CREATE VIRTUAL TABLE IF NOT EXISTS ledger_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS ledger_fts_insert AFTER INSERT ON ledger BEGIN
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

CREATE TRIGGER IF NOT EXISTS ledger_fts_delete AFTER DELETE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
END;

CREATE TRIGGER IF NOT EXISTS ledger_fts_update AFTER UPDATE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

INSERT INTO ledger_fts (ledger_fts) VALUES ('rebuild');

COMMIT;

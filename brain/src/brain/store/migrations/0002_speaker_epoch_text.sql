-- 0002: `turns.speaker_epoch` becomes TEXT.
--
-- Why. `docs/contracts/body-protocol-v1.md` 3.1 and
-- `docs/contracts/voice-protocol-v1.md` (the `final` frame) both say
-- `speaker_epoch` is a string -- "aosc-7f3a", 8 lowercase hex from
-- `secrets.token_hex(4)`. `brain.turn.turns.Turn.speaker_epoch` is
-- `str | None` and the engine writes it through unchanged
-- (`brain/turn/engine.py:_persist_user_turn`). Only the column was INTEGER,
-- which is a declared type SQLite's affinity rules quietly ignore for a
-- non-numeric string; `docs/results/08-brain-slice-1.md` Part C flagged it.
-- TEXT makes the declared type the protocol's type, and makes an epoch that
-- happens to be all digits come back as "3" rather than 3.
--
-- How, and why it is a full rebuild. SQLite's ALTER TABLE cannot change a
-- column's type, so `turns` is rebuilt: a new table with the same definition
-- but TEXT, the rows copied with the epoch CAST to TEXT, the old table
-- dropped, the new one renamed into its place, then the indexes.
--
-- `turns_fts` is an FTS5 *external content* table over `turns`
-- (`content='turns'`, `content_rowid='id'`): its rows are pointers, the text
-- lives in `turns`. Dropping `turns` would leave the index pointing at a table
-- that no longer exists, and `ALTER TABLE ... RENAME` does not rewrite another
-- virtual table's `content=` argument, so the index and its three triggers are
-- dropped up front and recreated against the new table, and the index is
-- refilled with FTS5's own `'rebuild'` command. Dropping the triggers first
-- also keeps the copy from writing index rows for a table that is about to go.
--
-- Idempotent on a fresh database, on purpose. `schema.sql` is the head of the
-- schema, not a frozen v1 snapshot: the contract puts "the schema" at that
-- path, migration 0001 includes it, and this migration edits it too, so a
-- fresh database is created with `speaker_epoch TEXT` by 0001 and then runs
-- this file anyway. That is safe and needs no version-detecting Python,
-- because the rebuild is written to be a no-op in content: on an empty or
-- already-TEXT `turns` the CAST changes nothing and the FTS rebuild
-- reproduces the same index. The rule this sets for 0003 onward: a migration
-- that changes `schema.sql` must also be correct when run against a database
-- that already has the new shape.
--
-- `PRAGMA foreign_keys` is toggled off around the rebuild, as SQLite's
-- "making other kinds of table schema changes" recipe requires. No table in
-- this store declares a FOREIGN KEY (see `schema.sql`), so nothing is
-- actually detached; the toggle is there so the recipe stays correct the day
-- one is added. `legacy_alter_table` is on for the rename only: it stops
-- SQLite re-parsing every view in the schema while `turns` does not yet
-- exist, which would fail once `brain/store/views/` holds a view over
-- `turns`. Both pragmas are restored.
--
-- The migrator runs each file with `executescript` on an autocommit
-- connection (`brain/store/migrate.py`), which adds no transaction of its
-- own, so the BEGIN/COMMIT below is the transaction: the rebuild lands whole
-- or not at all. The pragmas sit outside it -- `foreign_keys` is a no-op
-- inside a transaction.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns` except for `speaker_epoch`.
CREATE TABLE turns_new (
    id            INTEGER PRIMARY KEY,
    ts            TEXT NOT NULL,
    writer        TEXT NOT NULL,
    session_id    TEXT NOT NULL,
    turn_seq      INTEGER,
    role          TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    text          TEXT,
    speaker       TEXT,
    speaker_epoch TEXT,
    source        TEXT CHECK (source IS NULL OR source IN ('voice', 'web', 'overheard')),
    run_id        TEXT
);

INSERT INTO turns_new (id, ts, writer, session_id, turn_seq, role, text,
                       speaker, speaker_epoch, source, run_id)
    SELECT id, ts, writer, session_id, turn_seq, role, text,
           speaker, CAST(speaker_epoch AS TEXT), source, run_id
    FROM turns;

DROP TABLE turns;

PRAGMA legacy_alter_table = ON;
ALTER TABLE turns_new RENAME TO turns;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX IF NOT EXISTS turns_run         ON turns (run_id);
CREATE INDEX IF NOT EXISTS turns_ts          ON turns (ts);

CREATE VIRTUAL TABLE turns_fts USING fts5 (
    text,
    content='turns',
    content_rowid='id'
);

CREATE TRIGGER turns_fts_insert AFTER INSERT ON turns BEGIN
    INSERT INTO turns_fts (rowid, text) VALUES (new.id, new.text);
END;

CREATE TRIGGER turns_fts_delete AFTER DELETE ON turns BEGIN
    INSERT INTO turns_fts (turns_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;

CREATE TRIGGER turns_fts_update AFTER UPDATE ON turns BEGIN
    INSERT INTO turns_fts (turns_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO turns_fts (rowid, text) VALUES (new.id, new.text);
END;

INSERT INTO turns_fts (turns_fts) VALUES ('rebuild');

COMMIT;

PRAGMA foreign_keys = ON;

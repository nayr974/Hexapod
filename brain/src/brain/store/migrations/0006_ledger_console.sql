-- 0006: `ledger.source` widens from ten values to eleven, adding `console`.
--
-- WHY. `docs/contracts/console-api.md`, Rules, 4: "Every write is a `ledger`
-- row with `source: console` and the client's remote address." Task 13 Part A
-- builds that API, and the CHECK migration 0005 left behind lists ten values
-- and not that one, so SQLite refuses the row. The same choice 0005 faced is
-- faced again and settled the same way: a console write labelled `gateway` or
-- `scheduler` would be a lie the store cannot later undo, and recall reads
-- `ledger.source` to decide what may be put in front of the model
-- (`brain/context/recall.py`, LEDGER_SOURCES).
--
-- `console` is NOT added to `brain/context/recall.py`'s LEDGER_SOURCES. Those
-- are "the sources a person could have caused"; a console write is Ryan
-- turning a knob at a keyboard, which is a *configuration* event, not a
-- memory, and recalling "the floor gate's theta0 became 0.55" in front of the
-- model would put the robot's own settings screen into its recollection. It is
-- a ledger row so the audit trail exists, not so the model reads it.
--
-- ONE value and not several, unlike 0005. 0005 took five at once because it
-- could name each from the plan and a rebuild is cheapest while `ledger` is
-- small. Nothing else in `REWRITE-PLAN.md` names an eleventh ledger writer
-- that is not already covered, so there is nothing to take with it.
--
-- HOW: byte for byte 0005's method, and for 0005's reasons. SQLite's ALTER
-- TABLE cannot change a CHECK, so `ledger` is rebuilt -- a new table identical
-- but for the widened CHECK, the rows copied with their ids and in id order,
-- the old table dropped, the new one renamed into its place, then the index.
-- `ledger_fts` is FTS5 external content over `ledger` (`content='ledger'`),
-- so its rows are pointers into the table being dropped: the index and its
-- three triggers are dropped up front and recreated -- character for character
-- as 0004, 0005 and `schema.sql` declare them -- against the new table, and
-- refilled with FTS5's own `'rebuild'`. Dropping the triggers first also keeps
-- the copy from writing index rows for a table that is about to go.
--
-- Idempotent on a fresh database, as the rule 0002 set requires: `schema.sql`
-- is the head of the schema and carries the widened CHECK, so 0001 creates a
-- fresh database with the new shape and this file then runs anyway. It is
-- correct there because the copy changes no row -- the new CHECK is a strict
-- superset of the old -- and the FTS rebuild reproduces the same index from
-- the same content table whether it runs over zero rows or over a year.
--
-- `PRAGMA foreign_keys` is toggled off around the rebuild, as SQLite's "making
-- other kinds of table schema changes" recipe requires. `legacy_alter_table`
-- is on for the rename only. The migrator runs each file with `executescript`
-- on an autocommit connection (`brain/store/migrate.py`), so the BEGIN/COMMIT
-- below is the transaction: the rebuild lands whole or not at all.
--
-- Measured before it was committed, on a COPY of the live store, never the
-- live file: see `docs/results/13-console-and-golden-tests.md`, Part A,
-- "Migration 0006".

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

-- Identical to `schema.sql`'s `ledger` -- which now declares the same eleven.
CREATE TABLE ledger_new (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console')),
    json   TEXT NOT NULL
);

INSERT INTO ledger_new (id, ts, writer, source, json)
    SELECT id, ts, writer, source, json FROM ledger ORDER BY id;

DROP TABLE ledger;

PRAGMA legacy_alter_table = ON;
ALTER TABLE ledger_new RENAME TO ledger;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS ledger_source_ts ON ledger (source, ts);

CREATE VIRTUAL TABLE ledger_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);

CREATE TRIGGER ledger_fts_insert AFTER INSERT ON ledger BEGIN
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

CREATE TRIGGER ledger_fts_delete AFTER DELETE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
END;

CREATE TRIGGER ledger_fts_update AFTER UPDATE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

INSERT INTO ledger_fts (ledger_fts) VALUES ('rebuild');

COMMIT;

PRAGMA foreign_keys = ON;

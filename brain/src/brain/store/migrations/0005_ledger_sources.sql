-- 0005: `ledger.source` widens from five values to ten.
--
-- WHY. `ledger.source` has been CHECK-constrained to
-- ('model_gateway','scheduler','perception','gateway','integration') since
-- 0001. Task 12 Part C.3 asked the three memory tools (`remember_fact`,
-- `mark_moment`, `note_curiosity`) to write `source='memory'`; SQLite refused
-- the row, so they went in as `gateway` carrying `"family": "memory"` in the
-- payload, behind `BRAIN_MEMORY_LEDGER_SOURCE`, and that was recorded as
-- difference C1 in `docs/results/12-brain-slice-3.md`. Reviewing C1 the
-- planning session decided: "migration 0005 widens ledger.source now, adding
-- memory and any source the mind's 6.4 shapes will need (name them from the
-- plan: memory, mood, soma, appraiser, becoming), with the FTS rebuild done in
-- the migration; flip BRAIN_MEMORY_LEDGER_SOURCE to memory once it lands so no
-- row is ever mislabelled in the live store."
--
-- The point of doing it now rather than with 6.4 is that a rebuild is cheap
-- while `ledger` holds thousands of rows and every one of them is honestly
-- labelled. A `gateway` row that is really a memory write is a lie the store
-- cannot later undo -- nothing distinguishes it from the tool loop's own
-- accounting except a key inside the json -- and recall reads `ledger.source`
-- to decide what may be put in front of the model
-- (`brain/context/recall.py`, LEDGER_SOURCES).
--
-- THE FIVE NEW VALUES, and where the plan asks for each.
--
--   memory     `REWRITE-PLAN.md:697`, "Model-facing writes (`remember_fact`,
--              `mark_moment`, `note_curiosity`) are brain tools calling the
--              same functions". The one the tools need today.
--   mood       `REWRITE-PLAN.md:676-681`, the mood model, "the like/dislike
--              association ledger" (680) being a ledger by name.
--   soma       `REWRITE-PLAN.md:681-682`, "soma's five vitals with hysteresis,
--              anesthesia reset, refractory and intent ledger".
--   appraiser  `REWRITE-PLAN.md:684`, "the appraiser's JSON output contract
--              and its six-step prompt" -- a JSON output per appraisal is a
--              `ledger` row of json.
--   becoming   `REWRITE-PLAN.md:686`, "the becoming digest schema and run
--              order with the resume-only-missing guard".
--
-- The one other place 6.4 names a ledger write is `REWRITE-PLAN.md:711-713`:
-- music scrobbling and the briefing fetch "record 'skipped, unreachable' in
-- the ledger instead of failing". Those are scheduler jobs against the
-- integration, so `scheduler` and `integration` already carry them and no
-- sixth value is added for them. The other 6.4 engines the plan names --
-- drives, taste, rituals, episodic L1-L3, people tiers, intentions, predict,
-- the reflective faculties -- are described as readers of the ledgers or as
-- keyed state, not as ledger writers; when one turns out to need a source of
-- its own it takes a migration of its own, which is a rebuild of a table that
-- by then holds more rows. That is the cost this file accepts on their behalf
-- for the five it can name from the plan today.
--
-- HOW, and why it is a full rebuild. SQLite's ALTER TABLE cannot add, drop or
-- change a CHECK constraint, so `ledger` is rebuilt the way 0002 rebuilt
-- `turns`: a new table identical but for the widened CHECK, the rows copied
-- with their ids and in id order, the old table dropped, the new one renamed
-- into its place, then the index.
--
-- `ledger_fts` (migration 0004) is an FTS5 *external content* table over
-- `ledger` (`content='ledger'`, `content_rowid='id'`): its rows are pointers,
-- the json lives in `ledger`. Dropping `ledger` would leave the index pointing
-- at a table that no longer exists, and `ALTER TABLE ... RENAME` does not
-- rewrite another virtual table's `content=` argument, so the index and its
-- three triggers are dropped up front and recreated -- character for
-- character as 0004 and `schema.sql` declare them -- against the new table,
-- and the index is refilled with FTS5's own `'rebuild'` command. Dropping the
-- triggers first also keeps the copy from writing index rows for a table that
-- is about to go.
--
-- Idempotent on a fresh database, as the rule 0002 set requires: `schema.sql`
-- is the head of the schema and carries the widened CHECK, so 0001 creates a
-- fresh database with the new shape and then this file runs anyway. It is
-- correct there because the copy changes no row -- every value that satisfied
-- the old CHECK satisfies the new one, the new CHECK is a strict superset --
-- and the FTS rebuild reproduces the same index from the same content table
-- whether it runs over zero rows or over a year of them.
--
-- `PRAGMA foreign_keys` is toggled off around the rebuild, as SQLite's
-- "making other kinds of table schema changes" recipe requires; no table in
-- this store declares a FOREIGN KEY, so the toggle is there for the day one
-- does. `legacy_alter_table` is on for the rename only, so SQLite does not
-- re-parse every view in the schema while `ledger` does not yet exist.
--
-- The migrator runs each file with `executescript` on an autocommit
-- connection (`brain/store/migrate.py`), which adds no transaction of its
-- own, so the BEGIN/COMMIT below is the transaction: the rebuild lands whole
-- or not at all. The pragmas sit outside it -- `foreign_keys` is a no-op
-- inside a transaction.
--
-- Measured before it was committed, on a copy of the task 11 Part F
-- continuous-run snapshot (`bench/11/partF/runs/continuous/store-snapshot.sqlite`,
-- 2.4 MB, schema 4): see `docs/results/12-brain-slice-3.md` "Migration 0005".

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

-- Identical to `schema.sql`'s `ledger` -- which now declares the same ten.
CREATE TABLE ledger_new (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming')),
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

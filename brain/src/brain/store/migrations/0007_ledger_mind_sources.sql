-- 0007: `ledger.source` widens from eleven values to fifteen, adding the four
-- the mind's own engines write: `taste`, `rhythm`, `intent` and `route`.
--
-- WHY. Task 14 Part A builds `mind/` -- the affect engines of
-- `REWRITE-PLAN.md` 6.4 -- and each of them replaces a JSONL ledger that the
-- store contract says becomes a `ledger` row ("Replaces: ... the JSONL
-- ledgers"). Migration 0005 named the five the plan could see from the outside
-- (`memory`, `mood`, `soma`, `appraiser`, `becoming`); reading the extraction
-- (`docs/rules/mind-affect.md`) engine by engine turns up four more writers
-- that none of the eleven covers:
--
--   `taste`   the verdict miner's shadow log, one row per assistant turn it
--             classified (rule 122-125, `taste_verdict_shadow.jsonl`). Not
--             `mood`: it is written by `taste_verdicts`, not by the mood tick,
--             and its rows are evidence for a *like*, not for a feeling.
--   `rhythm`  the occurrence ledger, one row per ripe deviation per (kind,
--             cell, date) (rules 157-158, `rhythm_deviations.jsonl`). Not
--             `perception`: nothing observed it; it is the difference between
--             what was observed and what this house usually does.
--   `intent`  the utterance intent ledger's binds (rules 145-147,
--             `inner_voice.json.intents` and `iv_intents_durable.json`). This
--             is the *spoken* intent -- "I'll water the plants tonight" -- and
--             emphatically NOT soma's robot on/off intent, which is a `soma`
--             row (`docs/contracts/store.md`, the ledger table). The two share
--             a word and nothing else.
--   `route`   the inner-voice route's per-tick decision: tier, why, pressure,
--             the five dampers, the three gains, the four gates
--             (`docs/rules/mind-affect.md` rules 126-143, and
--             `mind-inner-voice.md` section 4.1's port note, "carry the shape
--             into the job ledger"). The alternatives were both lies:
--             `scheduler` is the job's own start/end accounting, and
--             `appraiser` is "one json output per appraisal" -- the appraiser
--             proposes and the route disposes, and a reader filtering for what
--             the model said would get what the machine decided.
--
-- Task 14 Part A writes `taste`, `rhythm` and `intent` in this slice; `route`
-- is named now and written by Part C, on migration 0005's own argument -- a
-- rebuild costs the whole table and the cost grows with it, so a value that
-- can be named is taken while `ledger` is small, and mislabelling a row in the
-- live store cannot be undone.
--
-- NONE of the four is added to `brain/context/recall.py`'s LEDGER_SOURCES.
-- Those are "the sources a person could have caused". A taste verdict, a
-- rhythm deviation, an intent bind and a route decision are all this process
-- reasoning about itself; putting them in front of the model as recollection
-- would hand it its own bookkeeping as memory. The 6.4 sources 0005 declared
-- (`mood`, `soma`, `appraiser`, `becoming`) are still 6.4's call to make; this
-- migration does not make it for them.
--
-- HOW: byte for byte 0006's method, which was byte for byte 0005's, and for
-- their reasons. SQLite's ALTER TABLE cannot change a CHECK, so `ledger` is
-- rebuilt -- a new table identical but for the widened CHECK, the rows copied
-- with their ids and in id order, the old table dropped, the new one renamed
-- into its place, then the index. `ledger_fts` is FTS5 external content over
-- `ledger` (`content='ledger'`), so its rows are pointers into the table being
-- dropped: the index and its three triggers are dropped up front and recreated
-- -- character for character as 0004, 0005, 0006 and `schema.sql` declare them
-- -- against the new table, and refilled with FTS5's own `'rebuild'`. Dropping
-- the triggers first also keeps the copy from writing index rows for a table
-- that is about to go.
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
-- Measured before it was committed, on a COPY of the live store taken with the
-- SQLite backup API over a read-only connection, never on the live file: see
-- `docs/results/14-mind-slice-1.md`, Part A, "Migration 0007", and
-- `bench/14/partA/`.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

-- Identical to `schema.sql`'s `ledger` -- which now declares the same fifteen.
CREATE TABLE ledger_new (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console',
               'taste', 'rhythm', 'intent', 'route')),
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

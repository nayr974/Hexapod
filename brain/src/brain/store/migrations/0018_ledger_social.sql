-- 0018: `ledger.source` widens from twenty-five values to twenty-six, adding
-- `social`: the rows of the social-autonomy layer
-- (`docs/architecture/social-autonomy-design.md` 3.2 to 3.9): the gaze
-- policy's changes (A1), the scene's openings (B1), openness and focus (C1),
-- and every act and its outcome (D2, D3).
--
-- WHY A SOURCE OF ITS OWN. `source` names the writer's KIND and is the column
-- recall and the console filter on (0008's argument). The social rows are this
-- process deciding what its body does next: kinds, rungs, times and target
-- keys, never words (the design's privacy line). They are NOT added to
-- `brain/context/recall.py`'s LEDGER_SOURCES, on `console`'s argument and
-- 0008's: putting the robot's own bid log in front of the model as recollection
-- would hand it its own bookkeeping as memory. A test asserts the absence.
--
-- NOT EXCLUDED FROM `ledger_fts`, and this is a deliberate narrowing of the
-- plan's "its FTS exclusion": `ledger_fts` is FTS5 EXTERNAL CONTENT over
-- `ledger`, and both its `'rebuild'` command and its delete trigger assume
-- every ledger row is indexed. A `WHEN new.source <> 'social'` on the insert
-- trigger would leave the rebuild indexing the rows anyway and the delete
-- trigger issuing FTS5 'delete' commands for rows that were never inserted,
-- which corrupts an external-content index. The rows carry no text a search
-- could leak, and recall reads the index through LEDGER_SOURCES, so the
-- exclusion that matters is that one.
--
-- HOW: byte for byte 0008's method (see its header for why each step is
-- there). One difference, and it is the step a copy of 0008 would miss:
-- migration 0016's expression index `ledger_source_event_id` lives on this
-- table, and DROP TABLE takes it, so it is recreated below exactly as 0016 and
-- `schema.sql` declare it. A fresh database runs this file too; the copy is
-- then a no-op in content, as 0005 to 0008 are.
--
-- COST ON THE LIVE STORE: a full copy of `ledger` and an FTS rebuild, inside
-- one transaction, with the brain stopped. Measure on a COPY taken with the
-- backup API before the landing restart (0008's practice, results 18 Part B);
-- the wipe of RYAN-DECISIONS 25 empties the ledger at go-live, after which it
-- costs nothing.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

-- Identical to `schema.sql`'s `ledger` -- which now declares the same twenty-six.
CREATE TABLE ledger_new (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console',
               'taste', 'rhythm', 'intent', 'route',
               'rituals', 'episodic', 'people', 'intentions', 'predict',
               'loom', 'reverie', 'replay', 'preoccupation', 'belief',
               'social')),
    json   TEXT NOT NULL
);

INSERT INTO ledger_new (id, ts, writer, source, json)
    SELECT id, ts, writer, source, json FROM ledger ORDER BY id;

DROP TABLE ledger;

PRAGMA legacy_alter_table = ON;
ALTER TABLE ledger_new RENAME TO ledger;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS ledger_source_ts ON ledger (source, ts);

CREATE INDEX IF NOT EXISTS ledger_source_event_id
    ON ledger (source, json_extract(json, '$.event'), id DESC);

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

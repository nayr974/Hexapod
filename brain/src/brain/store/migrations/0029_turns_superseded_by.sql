-- 0029: `turns.superseded_by`, the mark on a line he talked past. BRIEF 687.
--
-- WHY. A second final inside the merge window folds his fragment into the
-- turn in flight (`RunEngine._merge_locked`): the joined line runs as a NEW
-- run and writes a NEW `role='user'` row, and the first row -- written at its
-- own run's start, before anyone knew he would go on -- stayed in the record
-- as a line of his. Every reader of his words then read him twice ("I mean as
-- just a snack, but" at 45511 and "I mean as just a snack, but Pretty good."
-- at 45512, `turn_merged` ledger 7783934), and the noticing pass read it as
-- him repeating himself. On gx10-1 over the 14 days to 11-28: 147 such rows
-- of his, every one inaudible (the reply was aborted before it was heard).
--
-- WHAT. One nullable INTEGER: the `turns.id` of the row that replaced this
-- one (the merged run's user row, which carries these words joined to what
-- followed). NULL on every other row. A row is MARKED, never deleted or
-- rewritten: its text, its ids and every ledger row of its run are untouched,
-- and the transcript can still show it, struck. Written once, by the engine,
-- when the replacement row is appended (`Store.mark_superseded`), and by
-- `tools/mark_superseded_merges.py` once at landing for the 14 days before it.
-- No index: every reader filters it in Python on rows it already reads, and
-- the backfill finds its rows by `run_id` (`turns_run`).
--
-- HOW: 0025's method, step for step (0023's and 0021's before it): the FTS
-- triggers and index dropped, `turns_new` copied `ORDER BY id` with every id,
-- the old table dropped, the rename under `legacy_alter_table`, the five
-- indexes, the FTS table and its three triggers recreated, one `'rebuild'`.
-- One transaction. Every row is copied as it stands; the new column is NULL.
-- A rebuild and not an ADD COLUMN for 0009's reason: `schema.sql` already
-- carries the column, so a fresh database runs this file against the new
-- shape, where ADD COLUMN would fail and a rebuild is a no-op in content.
--
-- COST AT BRAIN BOOT: one copy of `turns` and one FTS rebuild, as 0025's.
-- Measured on a backup of gx10-1's store taken 2026-11-29T01:50Z (45,518
-- rows): see brief 687's DONE.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns`, which now carries `superseded_by`.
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
    source        TEXT CHECK (source IS NULL OR source IN
                      ('voice', 'web', 'overheard', 'social',
                       'presence', 'iv_proposal', 'iv_proposal_deliver',
                       'inner_life', 'timer')),
    run_id        TEXT,
    speech_outcome TEXT CHECK (speech_outcome IS NULL OR speech_outcome IN
                      ('spoken', 'cut', 'cancelled', 'silent')),
    spoken_ms     INTEGER,
    chunks        INTEGER,
    source_proposal_run TEXT,
    superseded_by INTEGER
);

-- The copy names only the fifteen columns `turns` has had since 0010, so it is
-- valid whether or not the source table already carries `superseded_by`,
-- which is left NULL: 0010's rule. The only database that reaches this file
-- already carrying the column is a fresh one (0001 created `turns` from the
-- current `schema.sql`), where nothing has written a row yet; a database with
-- rows is an older one, with no marks to preserve.
INSERT INTO turns_new (id, ts, writer, session_id, turn_seq, role, text,
                       speaker, speaker_epoch, source, run_id,
                       speech_outcome, spoken_ms, chunks, source_proposal_run)
    SELECT id, ts, writer, session_id, turn_seq, role, text,
           speaker, speaker_epoch, source, run_id,
           speech_outcome, spoken_ms, chunks, source_proposal_run
    FROM turns ORDER BY id;

DROP TABLE turns;

PRAGMA legacy_alter_table = ON;
ALTER TABLE turns_new RENAME TO turns;
PRAGMA legacy_alter_table = OFF;

-- All FIVE.
CREATE INDEX IF NOT EXISTS turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX IF NOT EXISTS turns_run         ON turns (run_id);
CREATE INDEX IF NOT EXISTS turns_ts          ON turns (ts);
CREATE INDEX IF NOT EXISTS turns_speech      ON turns (session_id, speech_outcome);
CREATE INDEX IF NOT EXISTS turns_proposal    ON turns (source_proposal_run);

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

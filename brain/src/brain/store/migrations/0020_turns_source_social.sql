-- 0020: `turns.source` widens from three values to four, adding `social`.
-- TASK 137 E2.
--
-- WHY. The proactive submitter writes a `role='user'` row for the robot's OWN
-- impulse, standing where a person's turn would go -- `role` cannot change without
-- breaking the user/assistant pairing every history reader is built on, so
-- `source` is the only column that can say the row is not a person's. Both render
-- sites label a `role='user'` row as Ryan by default
-- (`context/history.py`'s `_entry`, `mind_loop/deliver.py`'s `grounding_block`),
-- and without this column saying otherwise the model is handed the robot's own
-- directive as something Ryan said -- and answers it.
--
-- **THE BRIEF DID NOT NAME THIS MIGRATION AND THE COLUMN REFUSES THE VALUE
-- WITHOUT IT.** Task 137's E2 says the user row "carries the fixed marker and
-- `source='social'`" and names the engine line that writes it; the CHECK
-- constraint here is what made that a two-part change, found by a test that got
-- `sqlite3.IntegrityError: CHECK constraint failed` rather than by reading the
-- schema first. The live tuple was also three values and not the two the plan
-- names: `overheard` has been there since 0001.
--
-- HOW: 0002's method for this same table, because SQLite cannot widen a CHECK in
-- place. Its header carries the reasons each step is there (the FTS5 external
-- content index must be dropped before `turns` and rebuilt after; the trigger
-- drop keeps the copy from writing index rows for a table about to go;
-- `legacy_alter_table` for the rename).
--
-- **WHAT A COPY OF 0002 WOULD HAVE SILENTLY DROPPED, and this is the step that
-- matters most here.** Since 0002 the table has gained FOUR columns and TWO
-- indexes: `speech_outcome`, `spoken_ms` and `chunks` (0009), `source_proposal_run`
-- (0010), `turns_speech` and `turns_proposal`. A rebuild that copied 0002's eleven
-- columns would have destroyed every speech outcome and every proposal attribution
-- in the store and left two indexes missing, with nothing failing at the time.
-- The column list below is `schema.sql`'s current `turns`, column for column, and
-- the index list is all five.
--
-- Idempotent on a fresh database, as 0002 established for every migration that
-- edits `schema.sql`: 0001 includes the schema, which now declares the four
-- values, and this file then runs anyway and reproduces the same shape.
--
-- COST ON THE LIVE STORE: a full copy of `turns` and an FTS rebuild, inside one
-- transaction, with the brain stopped. `turns` is the table that holds every
-- turn's text, so this is the expensive kind -- measure it on a COPY taken with
-- `VACUUM INTO` before the landing restart (0008's and 0018's practice, and never
-- sqlite3's `.backup`, which restarts whenever the source is written). At go-live
-- it costs nothing: RYAN-DECISIONS 23 and 25 wipe "Conversation + Mind + Faces +
-- Names", and the conversation is this table.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns` -- which now declares the same four values.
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
                      ('voice', 'web', 'overheard', 'social')),
    run_id        TEXT,
    speech_outcome TEXT CHECK (speech_outcome IS NULL OR speech_outcome IN
                      ('spoken', 'cut', 'cancelled', 'silent')),
    spoken_ms     INTEGER,
    chunks        INTEGER,
    source_proposal_run TEXT
);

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

-- All FIVE, including the two that arrived after 0002.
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

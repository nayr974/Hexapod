-- 0010: the delivering assistant turn names the proposal it spoke.
--
-- WHY. Task 18 built the writeback drain -- the resident that folds a *voiced*
-- realization back as a moment -- and could not finish it. The gate it needs is
-- "an EXACT match, NOT a timing/supersede heuristic", so that no unrelated
-- proactive or ritual delivery is ever credited to a realization (`IV:938-948`,
-- the HIGH code-review finding). The identity it matches on is
-- `source_proposal_run` on the delivering turn (`engine.py:1453-1470`), and
-- `turns` had no such column. `residents.voiced_by_run` therefore returned
-- `None` ("the store cannot say"), every entry sat pending until its 2,400 s
-- give-up, and no moment was ever written -- which task 18 recorded as owed
-- rather than as a bug (results 18, "what the store still owes", item 2).
--
-- One column closes it. The other five fields `engine.py` names on that row --
-- `shape`, `was_silent`, `structured`, `inner_voice`, `spoken` -- are NOT added
-- here: the drain asks two questions, "which proposal was this" and "was it
-- spoken", and migration 0009 already answers the second with `speech_outcome`.
-- Columns for the rest would be schema for a record nothing reads.
--
-- HOW. The same full rebuild 0009 uses, for the same reason 0002 gave: this
-- migration edits `schema.sql`, so it must also be correct against a database
-- that already has the new shape, and ADD COLUMN has no IF NOT EXISTS. The copy
-- carries 0009's three columns forward, because by the time this runs on a real
-- database they may hold data.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns`, which now carries the three columns.
CREATE TABLE turns_new (
    id             INTEGER PRIMARY KEY,
    ts             TEXT NOT NULL,
    writer         TEXT NOT NULL,
    session_id     TEXT NOT NULL,
    turn_seq       INTEGER,
    role           TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    text           TEXT,
    speaker        TEXT,
    speaker_epoch  TEXT,
    source         TEXT CHECK (source IS NULL OR source IN ('voice', 'web', 'overheard')),
    run_id         TEXT,
    speech_outcome TEXT CHECK (speech_outcome IS NULL OR speech_outcome IN
                       ('spoken', 'cut', 'cancelled', 'silent')),
    spoken_ms      INTEGER,
    chunks         INTEGER,
    source_proposal_run TEXT
);

-- The copy names only the eleven columns every version of `turns` has had, so
-- it is valid whether or not the source table already carries the new three,
-- which are left NULL. Nothing is lost either way: the only database that
-- reaches this file already carrying the columns is a fresh one, where 0001
-- created `turns` from the current `schema.sql` and 0009 runs before anything
-- has written a row. A database with rows is by definition an older one, whose
-- `turns` has eleven columns and no outcomes to preserve. The migrator records
-- 0009 in `schema_migrations`, so this file never runs twice on one database.
INSERT INTO turns_new (id, ts, writer, session_id, turn_seq, role, text,
                       speaker, speaker_epoch, source, run_id,
                       speech_outcome, spoken_ms, chunks)
    SELECT id, ts, writer, session_id, turn_seq, role, text,
           speaker, speaker_epoch, source, run_id,
           speech_outcome, spoken_ms, chunks
    FROM turns;

DROP TABLE turns;

PRAGMA legacy_alter_table = ON;
ALTER TABLE turns_new RENAME TO turns;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX IF NOT EXISTS turns_run         ON turns (run_id);
CREATE INDEX IF NOT EXISTS turns_ts          ON turns (ts);
-- From 0009: the corpus and the digest both ask "which replies were spoken",
-- which is a scan of assistant turns by session.
CREATE INDEX IF NOT EXISTS turns_speech      ON turns (session_id, speech_outcome);
-- New in 0010: the writeback drain looks a turn up by the proposal that made it.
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

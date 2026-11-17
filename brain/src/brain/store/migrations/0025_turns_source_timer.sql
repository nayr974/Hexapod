-- 0025: `turns.source` widens from eight values to nine, adding `timer`.
-- BRIEF 535 (decision 198).
--
-- WHY. A timer he set fires as its own turn (`mind_loop/timers.py`, trigger
-- `timer`), whose `role='user'` row carries the firing's directive. With no
-- source it would be NULL, and `context/history.py` renders NULL under HIS
-- label: the robot would read its own timer note as something Ryan said.
-- `turn/states.py`'s `ROBOT_TURN_SOURCES` maps the trigger to `timer`, and the
-- column must admit it or the first timer is an IntegrityError.
--
-- HOW: 0023's method, step for step (0021's before it): the FTS triggers and
-- index dropped, `turns_new` copied `ORDER BY id` with every id, the old table
-- dropped, the rename under `legacy_alter_table`, the five indexes, the FTS
-- table and its three triggers recreated, one `'rebuild'`. One transaction.
-- Every row is copied as it stands; no value is rewritten.
--
-- THE COLUMN LIST IS THE LIVE ONE, RE-READ: `schema.sql`'s `turns` is still
-- 15 columns and 5 indexes, identical to 0023's.
--
-- NINE VALUES, TEN STATES (NULL is admitted by `source IS NULL OR ...`).
--
-- COST AT BRAIN BOOT: one copy of `turns` and one FTS rebuild, as 0023's.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns`, which now declares the same NINE values.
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

-- 0023: `turns.source` widens from seven values to eight, adding `inner_life`.
-- BRIEF 429.
--
-- WHY. The inner life's pass (`mind_loop/inner_life.py`, trigger
-- `inner_life`) writes a `role='user'` row on `reachy-iv` whose text is the
-- pass's own directive, and its `source` was NULL -- the fifth internal path,
-- unnamed by 0021. `context/history.py`'s renderer, total over
-- `ROBOT_ROW_MARKERS`, fell through and rendered the robot's own directive as
-- a `user:` line. `turn/states.py`'s `ROBOT_TURN_SOURCES` now maps the trigger
-- to `inner_life`, and the column must admit it or the first pass after the
-- landing is an IntegrityError.
--
-- THE OLD NULL ROWS STAY NULL (brief step 4, and 0021's rule): their trigger
-- is known only from their text, and a guess is not a label. This migration
-- copies every row as it stands and rewrites no value.
--
-- HOW: 0021's method, step for step, because SQLite cannot widen a CHECK in
-- place: the three FTS triggers and the FTS5 external-content index dropped
-- first (so the copy writes no index rows for a table about to go), a
-- `turns_new` copied `ORDER BY id` with the id column listed (every id kept),
-- the old table dropped, the rename under `legacy_alter_table`, all FIVE
-- indexes recreated, the FTS table and its three triggers recreated, and one
-- `'rebuild'` refilling the index from the rows. One transaction: the runner
-- runs this file with `executescript` and records it after the COMMIT.
--
-- THE COLUMN LIST IS THE LIVE ONE, RE-READ: `schema.sql`'s `turns` is still
-- 15 columns and 5 indexes, identical to 0021's. Nothing gained since.
--
-- Idempotent on a fresh database: 0001 includes `schema.sql`, which now
-- declares the same eight values, and this file then runs anyway and
-- reproduces the same shape.
--
-- EIGHT VALUES, NINE STATES: NULL is admitted by `source IS NULL OR ...` and
-- is not a member of the tuple (`tools/quiet_gate.py`'s `TURN_SOURCES`).
--
-- COST AT BRAIN BOOT: one copy of `turns` and one FTS rebuild, linear in the
-- rows, inside the migrator's run before the brain serves. Brief 429 timed
-- `Store.open` (which runs it) at 0.21 s on a synthetic 50,000-row, 22 MB
-- tmp store on gx10-2 (no live store was read).

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns`, which now declares the same EIGHT values.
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
                       'inner_life')),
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

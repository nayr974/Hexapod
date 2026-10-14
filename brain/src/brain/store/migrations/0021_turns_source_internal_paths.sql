-- 0021: `turns.source` widens from four values to seven, naming the three
-- REMAINING robot-written paths: `presence`, `iv_proposal`,
-- `iv_proposal_deliver`.
-- TASK 163.
--
-- WHY. `turn/engine.py`'s `_turn_source` says `source` "is the only column that
-- can say" that a `role='user'` row is the robot's own impulse rather than a
-- person's. It said so for ONE of the four paths that write such a row. The
-- other three returned NULL -- and NULL is ALSO what a person on an
-- unrecognised channel gets, so for all three readers the robot's own turns
-- were indistinguishable from his. 442 such rows from 2026-09-06T23:34:29Z to
-- 2026-10-13T15:25:45Z (gx10-1, measured, no text read), 4 on 2026-10-13
-- against 64 voice turns. NULL was never "predates the column".
--
-- THE FOUR PATHS, read at their builders rather than from the brief's table,
-- which merged the two `deliver.py` turns into one row:
--     presence.py:138  TRIGGER          = "presence"             turn at :736
--     deliver.py:121   PROPOSER_TRIGGER = "iv_proposal"          turn at :657
--     deliver.py:122   DELIVER_TRIGGER  = "iv_proposal_deliver"  turn at :680
--     submit.py:199    SOCIAL_TRIGGER   = "proactive"            -> 'social', already named
-- `PRIORITY` holds eight triggers; `inner_voice` (40) and `ritual` (20) build
-- NO turn (no `trigger=` site names either), so they are correctly absent here.
--
-- **ONE VALUE PER TRIGGER, AND THE TWO `deliver.py` PATHS ARE NOT MERGED.**
-- The brief asked for a single `proposer` covering both. That is the widening
-- its own step 1 forbids in the next breath ("so a FOURTH internal path appears
-- as a new NULL instead of hiding in an existing bucket"), and the two paths
-- are different things rather than two spellings of one: the proposer turn is
-- the robot THINKING (an observation, `read_only=True`, the registry's
-- read-only tools, admission 40) and the deliver turn is the robot SAYING a
-- chosen proposal out loud (`DELIVER_TEXT`, the render block and its shape
-- directive, admission 15). Folded together, "which of the two spoke" would be
-- unanswerable and the docstring's claim of totality would be false again the
-- first time anyone asked. The naming follows the TRIGGER CONSTANTS so the
-- mapping is 1:1 and readable in both directions.
--
-- THE 442 HISTORICAL NULLs STAY NULL (brief step 3). The trigger is not on the
-- row, so relabelling them would be a guess dressed as a backfill. A reader
-- that wants them treats NULL as "an internal path before 163", and
-- `_turn_source`'s docstring now says so.
--
-- HOW: 0020's method, which is 0002's, because SQLite cannot widen a CHECK in
-- place. 0020's header carries the reasons each step is there (the FTS5
-- external-content index dropped before `turns` and rebuilt after; the trigger
-- drop keeping the copy from writing index rows for a table about to go;
-- `legacy_alter_table` for the rename).
--
-- **THE COLUMN LIST IS THE LIVE ONE, RE-READ, NOT 0020's COPIED.** 0020's own
-- header records what a copy of 0002 would have destroyed: four columns and two
-- indexes that arrived after it, with nothing failing at the time. So this was
-- checked rather than inherited -- `schema.sql`'s `turns` is 15 columns and 5
-- indexes today, identical to 0020's list, nothing gained since. The check is
-- the point; the equality is the result.
--
-- Idempotent on a fresh database: 0001 includes `schema.sql`, which now
-- declares the same SEVEN VALUES, and this file then runs anyway and reproduces
-- the same shape.
--
-- **SEVEN VALUES, EIGHT STATES.** The CHECK is `source IS NULL OR source IN
-- (...)`, so NULL is a state the column admits and is NOT a member of the
-- tuple. `tools/quiet_gate.py` already draws that line (`TURN_SOURCES` is the
-- tuple; `TURN_SOURCE_UNLABELLED` is the fourth-now-eighth state with its own
-- census line), and getting it wrong is easy: this file said "seven states"
-- twice and gx10-2's own message to the planning session said "NULL plus six".
-- The tuple is the thing a bucket list slices; the state count is what a census
-- must print lines for.
--
-- COST ON THE LIVE STORE: a full copy of `turns` plus an FTS rebuild in one
-- transaction with the brain stopped -- the expensive kind, since `turns` holds
-- every turn's text. Measure it on a copy taken with `VACUUM INTO` before the
-- landing restart (0008's, 0018's and 0020's practice; never sqlite3's
-- `.backup`, which restarts whenever the source is written). At go-live it costs
-- nothing: RYAN-DECISIONS 23 and 25 wipe the conversation, which is this table.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS turns_fts_insert;
DROP TRIGGER IF EXISTS turns_fts_delete;
DROP TRIGGER IF EXISTS turns_fts_update;
DROP TABLE IF EXISTS turns_fts;

-- Identical to `schema.sql`'s `turns`, which now declares the same seven values.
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
                       'presence', 'iv_proposal', 'iv_proposal_deliver')),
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

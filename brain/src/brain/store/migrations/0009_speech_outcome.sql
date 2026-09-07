-- 0009: every assistant turn carries what happened to its audio.
--
-- WHY. Task 18's first digest (`docs/results/18-mind-slice-2.md` F.8.3) read
-- the collapse day of 2026-09-06 as Ryan's -- "repeated loops of identical
-- phrases", "identity confusion with multiple names" -- when it was the
-- robot's own replies looping, and most of them were cancelled before they
-- were spoken: 190 of 501 replies in the four worst sessions reached the
-- robot's speaker. The digest could not know, because becoming's corpus is
-- `turns` and a turn did not carry what became of its audio. Three columns
-- fix that at the source.
--
--   `speech_outcome`  what the gateway saw:
--                       'spoken'    the reply's audio ran to `audio.end`
--                       'cut'       barge-in or abort after audio had started
--                       'cancelled' ended before any audio went out
--                       'silent'    a tag-only or text-only reply, no audio
--                                   was ever attempted
--                       NULL        the turn never reached the voice gateway
--                                   (a web turn, or a user/system row)
--   `spoken_ms`       wall milliseconds between `audio.start` and the end,
--                     which is how much of the reply was actually heard. It
--                     is the gateway's own clock, not the Pi's.
--   `chunks`          clause chunks whose audio was handed to the socket.
--
-- WHAT IS DELIBERATELY NOT HERE. The Pi's `underruns` and `behind` counters
-- never reach the brain: voice protocol v1 has no frame for them and it is
-- frozen, so they stay in the Pi's journal. Nothing in this column set is
-- inferred from the Pi.
--
-- HOW, and why it is a full rebuild rather than three ADD COLUMNs. Migration
-- 0002 set the rule for everything after it: "a migration that changes
-- `schema.sql` must also be correct when run against a database that already
-- has the new shape". `schema.sql` is the head of the schema and 0001
-- includes it, so a fresh database is created WITH these columns and then
-- runs this file anyway. `ALTER TABLE ... ADD COLUMN` has no IF NOT EXISTS
-- and would fail on that fresh database; a rebuild is a no-op in content when
-- the columns are already there, which is exactly the property 0002 asked for.
-- The `turns_fts` external-content index and its three triggers are dropped
-- and recreated for the reason 0002 gives: `content='turns'` is not rewritten
-- by a RENAME.
--
-- The migrator runs each file with `executescript` on an autocommit
-- connection, so the BEGIN/COMMIT below is the transaction and the pragmas
-- sit outside it.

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
    chunks         INTEGER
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
                       speaker, speaker_epoch, source, run_id)
    SELECT id, ts, writer, session_id, turn_seq, role, text,
           speaker, speaker_epoch, source, run_id
    FROM turns;

DROP TABLE turns;

PRAGMA legacy_alter_table = ON;
ALTER TABLE turns_new RENAME TO turns;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX IF NOT EXISTS turns_run         ON turns (run_id);
CREATE INDEX IF NOT EXISTS turns_ts          ON turns (ts);
-- New in 0009: the corpus and the digest both ask "which replies were spoken",
-- which is a scan of assistant turns by session.
CREATE INDEX IF NOT EXISTS turns_speech      ON turns (session_id, speech_outcome);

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

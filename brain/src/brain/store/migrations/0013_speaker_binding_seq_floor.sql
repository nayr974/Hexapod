-- 0013: a binding says which turns it speaks for.
--
-- WHY. `docs/rules/mind-faculties.md` s8, Ryan-approved 2026-07-02 and hardened
-- to fail closed on 2026-07-03: the mint's quote rides only if the source turn
-- resolves to Ryan, "direct `speaker == ryan` or the latest binding with
-- `seq_floor <= seq`". `mind/intentions.speaker_is_ryan` implements that
-- sentence and reads `row["seq_floor"]` -- a column `speaker_bindings` has
-- never had. The field was always NULL, the guard always passed, and **a
-- binding written at 03:00 has always been able to claim a turn spoken at
-- 02:00**. Task 34 Part C found it and recorded it rather than fixing it
-- ("Found and not fixed, pre-existing"); this is the fix.
--
-- What the guard is worth on this robot: `speaker_is_ryan` decides whether the
-- mint renders HIS words in quotes. A turn spoken before anybody had been
-- identified is not Ryan's just because the face locked ten minutes later, and
-- the fired ask is the one place the robot quotes a person back to themselves.
--
-- AND IT MATTERS MORE NOW THAN WHEN IT WAS WRITTEN. Part C made the key the
-- pair `<speaker_epoch>:<speaker_N>`, and this box rotates its STT socket every
-- 30 minutes (~48 a day), so bindings are written and replaced far more often
-- than they were. "Which turns does this binding speak for" stopped being a
-- theoretical question the day the key started rotating.
--
-- ------------------------------------------------------------------------
-- WHY A COLUMN, AND NOT `ts`/`updated_at` AGAINST THE TURN'S `ts`
-- ------------------------------------------------------------------------
--
-- The table already carries two timestamps, and the cheap fix is to compare
-- one of them with the turn's. It is the wrong quantity, three times over:
--
--   1. `turn_seq` is what the rule is written in, what the turn row carries,
--      and what the wire already carries: `speaker_relabel.seq_floor` is
--      "first store seq this binding applies to" (`body-protocol-v1` 4.10) and
--      the console derives one for the frame it broadcasts. The value is
--      computed and travels today; it is simply never stored. A column makes
--      the wire and the store agree for the first time.
--   2. `updated_at` MOVES. `Store.set` rewrites it on every touch, and the
--      face binder touches a standing row whenever the confidence changes. A
--      floor that walks forward would make a binding stop speaking for turns
--      it had already, correctly, claimed.
--   3. The two clocks are not one clock. A turn's `ts` is the brain's write
--      time, an utterance's real time is the Pi's, and the comparison would
--      have to survive the 04:00 session boundary and any skew between them.
--      `turn_seq` is a monotone per-session counter with neither problem.
--
-- The floor is comparable to a turn's `turn_seq` because the key is already
-- scoped to a socket: a turn in another session carries another epoch, builds
-- another key, and never reads this row. The one exception is a legacy
-- bare-tag row, which is what the backfill below is about.
--
-- ------------------------------------------------------------------------
-- THE BACKFILL, AND THE ONE ROW ON gx10-1
-- ------------------------------------------------------------------------
--
-- A NULL floor is the inert guard in a new costume, so no row is left with
-- one: every writer sets it from here on (`RunEngine.bind_speaker`, the face
-- binder's unnamed branch, the console's relabel route), and the rows that
-- already exist are given the floor they would have been given when they were
-- written -- `MAX(turn_seq) + 1` over the turns that existed at that instant,
-- which is the same rule `_next_turn_seq` applies live.
--
-- gx10-1 holds exactly one binding:
--
--   key speaker_1  ts 2026-09-13T00:38:34.711Z  updated_at 02:35:13.087Z
--   name Ryan  face_id 450ed9  confidence 0.868  bound_by face  writer brain.turn
--
-- A bare tag, written before Part C. It is reachable only by a turn that
-- carries a tag and no epoch, because nothing builds a bare-tag key any more,
-- and there is exactly one such turn on this robot: seq 3548 at 02:34:39Z,
-- **after** the binding was written. So the row genuinely does speak for that
-- turn and the honest backfill says so rather than mechanically disowning it:
-- 3513 turns existed at 00:38:34, so its floor is 3514 and turn 3548 is his.
--
-- The MAX is taken across sessions rather than within one, because a bare-tag
-- key names no session and every session's turns can reach it. That is the
-- conservative direction -- it refuses more, never less -- and on this database
-- it is the same number either way, `reachy` being the only session with any
-- turn carrying a speaker.
--
-- HOW, and why a rebuild rather than ALTER TABLE ADD COLUMN. Migration 0002 set
-- the rule for everything after it: a migration that changes `schema.sql` must
-- also be correct when run against a database that already has the new shape.
-- `schema.sql` is the head of the schema and 0001 includes it, so a fresh
-- database is created WITH `seq_floor` and then runs this file anyway;
-- `ADD COLUMN` has no IF NOT EXISTS and would fail on it. The copy names only
-- the nine columns every version of this table has had, so it is valid either
-- way, and the UPDATE that follows is a no-op on a fresh database because there
-- are no rows. `speaker_bindings` has no FTS index, no triggers and no explicit
-- indexes -- `key`'s UNIQUE is the only one, and it comes with the table.
--
-- The migrator runs each file with `executescript` on an autocommit connection,
-- so the BEGIN/COMMIT below is the transaction and the pragmas sit outside it.

PRAGMA foreign_keys = OFF;

BEGIN;

-- Identical to `schema.sql`'s `speaker_bindings`, which now carries `seq_floor`.
CREATE TABLE speaker_bindings_new (
    id         INTEGER PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,
    ts         TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    writer     TEXT NOT NULL,
    name       TEXT,
    face_id    TEXT,
    confidence REAL,
    bound_by   TEXT,
    seq_floor  INTEGER
);

INSERT INTO speaker_bindings_new (id, key, ts, updated_at, writer, name,
                                  face_id, confidence, bound_by)
    SELECT id, key, ts, updated_at, writer, name, face_id, confidence, bound_by
    FROM speaker_bindings;

DROP TABLE speaker_bindings;

PRAGMA legacy_alter_table = ON;
ALTER TABLE speaker_bindings_new RENAME TO speaker_bindings;
PRAGMA legacy_alter_table = OFF;

-- The floor each existing row would have been given when it was written. The
-- `WHERE` makes it a no-op on a database that already has values, so the file
-- is safe to read as "what 0013 does" rather than only as "what ran once".
UPDATE speaker_bindings
   SET seq_floor = (SELECT COALESCE(MAX(t.turn_seq), 0) + 1
                      FROM turns t
                     WHERE t.ts <= speaker_bindings.ts)
 WHERE seq_floor IS NULL;

COMMIT;

PRAGMA foreign_keys = ON;

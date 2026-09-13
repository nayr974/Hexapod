-- 0015: why a person row was retired, and not only into what.
--
-- WHY. Migration 0012 gave `entities` one retirement pointer, `merged_into`,
-- and it answers exactly one question: this row is the same person as that
-- row. Task 35 Part C needs a second answer that `merged_into` cannot give,
-- because there is nowhere for the pointer to point:
--
--   * `anon:7e02e9` IS a person -- Ryan, re-minted mid-visit when his
--     embedding drifted past `ANON_THETA` -- so it retires into `id:Ryan` and
--     `merged_into` says so. That case is 0012's and needs nothing new.
--   * `anon:cda8c2` is not anybody. It lived 58.7 s in a room Ryan had left,
--     was never seen again, holds ten prototypes, and is one of the eleven
--     phantoms of results 34 -- "possibly actually, there are two small
--     pieces of art that have a face on the wall". Its bank is retired
--     because the pid NEVER resolved to a person, and there is no survivor to
--     forward to. Writing `merged_into` for it would be a forwarding address
--     to nowhere, and leaving it blank would make a retired row
--     indistinguishable from a live one.
--
-- So: one nullable TEXT column saying WHY, beside the one saying WHERE. A row
-- with either is retired; a row with neither is live. Task 35 Part C.2's
-- one-time repair writes `phantom_bank_2026-09-13` on the banks it clears,
-- and the console person page shows both columns for anonymous rows (C.3).
--
-- WHAT IT IS NOT. It is not a tombstone for the ROW: the `entities` row stays,
-- because perception writes it every time that key is in frame and because
-- nothing in this system can delete an `entities` row (0012's header, and the
-- store's four methods). The 352 anonymous person rows are left to the
-- existing 14-day rule, exactly as the brief says. What the repair removes is
-- the PROTOTYPES -- the matching surface, which is the harm: "every phantom
-- bank is a standing chance to match a real person to a ghost".
--
-- WHO MAY WRITE IT: the enrolment kind only (`acl.ENROLMENT`), never
-- `acl.PERCEPTION`, for exactly the reason `merged_into` is kept off
-- perception's list -- perception goes on writing the retired `anon:<pid>`
-- row every time that pid is in frame, `Store.set` writes only the columns it
-- is given, and a column perception cannot name is a column perception cannot
-- clear. The retirement survives every tick because of that line.
--
-- NO VALUE CHECK. `merged_into` has none either, and a CHECK here would have
-- to list reasons a future slice has not thought of yet. The value is a short
-- machine-readable token, dated when the repair that wrote it ran.
--
-- HOW, and why a rebuild rather than `ALTER TABLE ... ADD COLUMN`. The same
-- reason 0012 gives: a FRESH database is created from `schema.sql`, which now
-- carries this column, and every migration then runs over it in order -- so an
-- ADD COLUMN would fail on a fresh database, having no IF NOT EXISTS. The copy
-- names the eighteen columns 0012 left, so it is valid whether or not the
-- source already carries `retired_reason`. `entities` carries no triggers and
-- no FTS index, so the only things to carry across are its two indices.
--
-- NO INDEX. It is read by key (the console person page, having already
-- fetched the row) and scanned once by the repair over 455 rows. 0012 made
-- the same call for `merged_into` and nothing has needed one since.

PRAGMA foreign_keys = OFF;

BEGIN;

-- ------------------------------------------------------ entities, rebuilt

-- Identical to `schema.sql`'s `entities`, which now carries `retired_reason`.
CREATE TABLE entities_new (
    id             INTEGER PRIMARY KEY,
    key            TEXT NOT NULL UNIQUE,   -- entity id
    ts             TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    writer         TEXT NOT NULL,
    kind           TEXT CHECK (kind IS NULL OR kind IN ('person', 'object', 'place')),
    label          TEXT,
    x              REAL,
    y              REAL,
    z              REAL,
    yaw            REAL,
    frame          TEXT,
    last_seen      TEXT,
    confidence     REAL,
    source         TEXT CHECK (source IS NULL OR source IN ('head', 'body', 'fused')),
    face_person_id TEXT,
    enrolled_by    TEXT CHECK (enrolled_by IS NULL OR enrolled_by IN
                       ('conversation', 'console')),
    merged_into    TEXT,
    -- 0015: why this row was retired, when there is no survivor to point at.
    -- NULL on every live row.
    retired_reason TEXT
);

INSERT INTO entities_new (id, key, ts, updated_at, writer, kind, label,
                          x, y, z, yaw, frame, last_seen, confidence, source,
                          face_person_id, enrolled_by, merged_into)
    SELECT id, key, ts, updated_at, writer, kind, label,
           x, y, z, yaw, frame, last_seen, confidence, source,
           face_person_id, enrolled_by, merged_into
    FROM entities;

DROP TABLE entities;

PRAGMA legacy_alter_table = ON;
ALTER TABLE entities_new RENAME TO entities;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);

COMMIT;

PRAGMA foreign_keys = ON;

-- 0011: the anonymous ledger gets somewhere to live.
--
-- WHY. Slice 1 ran identity anonymous and the robot could not learn a face.
-- Ryan on 2026-09-12 (02:50Z): "should it not have registered my face with my
-- name?" It could not, and `perception/gallery.py`'s `NO_ENROLMENT` says why in
-- one sentence: "`entities` has no embedding column ... and the `embeddings`
-- vec0 table is FLOAT[384] bge-small text vectors written only by the brain's
-- recall module, which cannot hold a 512-d face vector." So the robot greeted
-- him, he said "I'm Ryan", and every following turn the room render still said
-- one unidentified person was present (results 31, the B.6 check and its
-- aftermath). Two things are missing and both are here.
--
--   `face_prototypes`  the bank. `docs/rules/perception.md` section 5: learn a
--                      prototype at cosine >= 0.6, `K = 12` per person, one per
--                      (brightness, yaw, roll) bucket, replace the most
--                      redundant when full, consolidate every 60 s, drop after
--                      14 days unseen. This is what `state/persons.json` held
--                      in the old service (rules 13, `persons.py:139-151`), one
--                      row per prototype instead of one JSON file per robot.
--   `entities.face_person_id`  perception's own pid for this person, so a pid
--                      the tracker is holding can be turned back into the row
--                      that carries the name. The entity key is not the pid:
--                      rules 5 keys a person `id:<name>` first and `anon:<pid>`
--                      only while they are a stranger, which is exactly the
--                      rename enrolment causes.
--   `entities.enrolled_by`  `conversation` (task 32 Part B's tool), `console`
--                      (Phase 7's view), or NULL for a person nobody named.
--                      The column is here and not in a ledger row because the
--                      question it answers -- "who decided this label" -- is
--                      asked of the row, every time the row is rendered, and a
--                      mis-heard name ("Rich" for "Reachy" on 2026-09-11) is a
--                      thing you want to see the provenance of at a glance.
--
-- WHAT IS DELIBERATELY NOT HERE.
--
--   *No FOREIGN KEY* from `face_prototypes.person_key` to `entities.key`,
--   though `key` is UNIQUE and would be a valid parent. `schema.sql`'s header
--   says no table declares one and that the pragma is on so a later migration's
--   constraint is enforced from the first row -- which is precisely the hazard:
--   perception writes the prototype rows and the person row as separate socket
--   calls, and a FK would turn "the entity write has not landed yet" into an
--   opaque IntegrityError on the prototype write, across a socket, in the
--   middle of a tick. The 14-day drop deletes both sides itself.
--
--   *No UNIQUE on `entities.face_person_id`*, though one pid naming two person
--   rows looks wrong. It is legal at the enrolment seam: rules 5 rekeys a
--   person from `anon:<pid>` to `id:<name>` when they are named, the old
--   `anon:` row is not deleted, and both carry the pid until the consolidate
--   pass reaps one. A UNIQUE index would fail perception's write at exactly the
--   moment enrolment succeeds. The plain index below serves the pid lookup.
--
--   *No CHECK on `quality`*. Part B has not fixed its scale (the old service's
--   crop meta carried brightness, `yaw_ratio` and `eye_angle_deg`, not one
--   number), and a CHECK on a range that turns out to be wrong costs another
--   full rebuild. The column is documented and unconstrained until it has a
--   scale worth freezing.
--
-- ONE CONSEQUENCE OF `NOT NULL`, WRITTEN DOWN BECAUSE IT IS A TRAP. `Store.set`
-- is `INSERT ... ON CONFLICT(key) DO UPDATE`, and SQLite checks NOT NULL on the
-- *insert* attempt, before the conflict resolves. So a partial write to an
-- existing slot -- `set(..., {"last_seen": now})` -- raises IntegrityError on
-- `person_key` rather than touching one column, which is not how `set` behaves
-- on any other keyed table (`state.json` is the only other NOT NULL payload
-- column, and `state` has no other column to omit). That is accepted, because
-- a prototype without its vector is not a prototype and the bank is saved a
-- whole slot at a time -- the 60 s consolidate pass writes the twelve rows it
-- holds in memory. Task 32 Part A.2: write the whole slot. A test pins it.
--
-- AND ONE THING THE STORE CANNOT DO AT ALL. "Drop persons unseen 14 days"
-- (rules 5) has no API: the store's four methods are `get`, `set`, `append`,
-- `query`, there is no `delete`, and `acl.py` refuses a fifth method rather
-- than passing it through. `face_prototypes_last_seen` makes the *scan* cheap,
-- but whoever reaps the rows is a decision task 32 Part A.2 has to make and
-- this migration cannot make for it.
--
-- THE INDICES, one per access pattern and no others:
--
--   `face_prototypes_person` UNIQUE (person_key, prototype_index) -- the bank is
--       12 slots per person, not an append log, so this is first a *constraint*:
--       an upsert of slot 3 must land on slot 3. It also serves the two reads,
--       because a leading-column lookup on `person_key` uses it: load-all at
--       tick start (ordered by person, then slot) and the 60 s consolidate pass
--       walking one person's twelve vectors. No separate `person_key` index is
--       created; it would be a second copy of this one's prefix.
--   `face_prototypes_last_seen` -- "drop after 14 days unseen" is a range scan
--       on `last_seen` every 60 s, over the one column that moves.
--   `entities_face_person` -- the enrolment tool has a pid and needs the row.
--       Not unique, for the reason above.
--
--   Nothing indexes `bucket` or `quality`: both are read only as part of a row
--   already found by person, and the redundancy check that uses them is 12
--   vectors of arithmetic in Python, not a query.
--
-- HOW. `face_prototypes` is a fresh CREATE TABLE and needs no rebuild: a table
-- that did not exist cannot be half-migrated, and `IF NOT EXISTS` makes it a
-- no-op on the fresh database that got it from `schema.sql` already.
--
-- `entities` does need the rebuild, for the rule 0002 set and 0009 and 0010
-- followed: this migration edits `schema.sql`, so it also runs against a
-- database that already has the new shape (0001 includes `schema.sql`), and
-- `ALTER TABLE ... ADD COLUMN` has no IF NOT EXISTS and would fail there. The
-- rebuild is a no-op in content either way. `entities` carries no triggers and
-- no FTS index -- it is not in `turns`' position -- so the only thing to carry
-- across is `entities_kind`, recreated below.
--
-- The migrator runs each file with `executescript` on an autocommit connection,
-- so the BEGIN/COMMIT below is the transaction and the pragmas sit outside it.

PRAGMA foreign_keys = OFF;

BEGIN;

-- ------------------------------------------------------------ the face bank

-- Identical to `schema.sql`'s `face_prototypes`.
CREATE TABLE IF NOT EXISTS face_prototypes (
    id              INTEGER PRIMARY KEY,
    key             TEXT NOT NULL UNIQUE,   -- "<person entity key>#<index>"
    ts              TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    writer          TEXT NOT NULL,
    person_key      TEXT NOT NULL,          -- `entities.key` of the person row
    prototype_index INTEGER NOT NULL CHECK (prototype_index BETWEEN 0 AND 11),
    -- 512 float32, little-endian: 2048 bytes, what `sqlite_vec.serialize_float32`
    -- produces and what the socket carries as {"$b64": ...}. The store does not
    -- serialize this one (`_VECTOR_COLUMN` is `embeddings` alone, and that path
    -- is 384-d bge-small); the caller sends the bytes and the CHECK is what
    -- keeps a 384-d text vector or a truncated write out of the bank.
    embedding       BLOB NOT NULL CHECK (length(embedding) = 2048),
    bucket          TEXT,                   -- "<bri>,<yaw>,<roll>", rules 5
    quality         REAL,                   -- the crop gate's score; see header
    first_seen      TEXT,                   -- UTC ISO 8601 ms, like every stamp
    last_seen       TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS face_prototypes_person
    ON face_prototypes (person_key, prototype_index);
CREATE INDEX IF NOT EXISTS face_prototypes_last_seen
    ON face_prototypes (last_seen);

-- ------------------------------------------------------- entities, rebuilt

-- Identical to `schema.sql`'s `entities`, which now carries the two columns.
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
                       ('conversation', 'console'))
);

-- The copy names only the fifteen columns every version of `entities` has had,
-- so it is valid whether or not the source table already carries the new two,
-- which are left NULL. Nothing is lost either way, by 0009's argument: the only
-- database that reaches this file already carrying the columns is a fresh one,
-- where 0001 created `entities` from the current `schema.sql` and 0011 runs
-- before anything has written a row. A database with rows is by definition an
-- older one, whose `entities` has fifteen columns and no face ids to preserve.
-- The migrator records 0011 in `schema_migrations`, so this never runs twice.
INSERT INTO entities_new (id, key, ts, updated_at, writer, kind, label,
                          x, y, z, yaw, frame, last_seen, confidence, source)
    SELECT id, key, ts, updated_at, writer, kind, label,
           x, y, z, yaw, frame, last_seen, confidence, source
    FROM entities;

DROP TABLE entities;

PRAGMA legacy_alter_table = ON;
ALTER TABLE entities_new RENAME TO entities;
PRAGMA legacy_alter_table = OFF;

-- From 0001: the room render and the gallery both ask for every person row.
CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
-- New in 0011: pid -> the row that carries the name. See the header for why it
-- is not UNIQUE.
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);

COMMIT;

PRAGMA foreign_keys = ON;

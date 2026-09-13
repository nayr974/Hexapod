-- 0012: one row per person, and the pointer from the row they used to be.
--
-- WHY. Migration 0011 REKEYS AND DOES NOT DELETE, and said so in its own
-- header: "rules 5 rekeys a person from `anon:<pid>` to `id:<name>` when they
-- are named, the old `anon:` row is not deleted, and both carry the pid until
-- the consolidate pass reaps one." There is no consolidate pass -- the store's
-- four methods are `get`, `set`, `append`, `query` and `acl.py` refuses a
-- fifth, so nothing in this system can delete an `entities` row. So on gx10-1
-- Ryan is two rows and both truthfully display "Ryan":
--
--   anon:450ed9   label "Ryan"   enrolled_by "conversation"   pid 450ed9   19 prototypes
--   id:Ryan       label "Ryan"   enrolled_by NULL             pid NULL      0 prototypes
--
-- The room render lists him twice, and a reader who follows `id:Ryan` -- the
-- key every name-shaped consumer builds -- finds an empty bank and no pid.
--
-- HOW THE PAIR IS MADE, because the repair has to stop it happening again and
-- not only clean up after it. Two different writers, each correct on its own:
--
--   * `brain/tools/enrolment.py` `_confirm` puts the label on the `anon:<pid>`
--     row, because that is the row that owns the prototype bank and
--     `gallery.load_gallery` joins the bank on the entity key;
--   * `perception/people.py` `entity_key` then keys the same live track
--     `id:<name>` as soon as the gallery matches the face (rules 5's ladder,
--     "`id:<name>` else `anon:<pid>` else `tr:<track_id>`"), and
--     `perception/room.py` writes THAT row on the next heartbeat.
--
-- Perception's own model migrates one entity up the ladder -- in memory it is
-- one person, one row. It is the STORE that keeps both, because a rekey there
-- is an insert and the old row has no way to go away.
--
-- ------------------------------------------------------------------------
-- THE THREE DECISIONS, STATED
-- ------------------------------------------------------------------------
--
-- 1. WHICH KEY SURVIVES: `id:<name>`.
--
--    It is the top of rules 5's ladder and the key perception's own
--    `PeopleModel._bind` migrates a live entity TO; it is the key
--    `room.py`'s linger rows, `identity_states`, the `arrival:<name>` wake
--    and the console person page already speak; and it does not depend on
--    the pid, so a person keeps their name across the anonymous ledger's
--    14-day drop, a pid churn, or a rebuilt bank. The `anon:<pid>` row is
--    NOT deleted (nothing can) and NOT made inert: perception legitimately
--    writes it for the seconds between "somebody is in frame" and "the face
--    lock says who", every single time that person walks in. It is RETIRED:
--    its `label` is cleared, `merged_into` points at the survivor, and its
--    `face_person_id` is left in place so the pid still finds its way home.
--
-- 2. WHAT HAPPENS TO `face_prototypes.person_key`: NOTHING. It stays
--    `anon:<pid>`, permanently, and that is now its definition -- it is
--    PERCEPTION'S key, minted by the embedding matcher, written by the one
--    process that never learns the name (`persons_store.save` calls
--    `person_entity_key(pid)` on every 60 s consolidate pass and has no name
--    to call anything else). Rekeying the bank would mean rewriting twelve
--    2048-byte blobs per enrolment, would leave the old twelve behind for
--    ever because there is no delete, and would lose the race with the very
--    next consolidate pass, which would write them straight back.
--
--    So the BANK does not move and the JOIN does instead:
--    `gallery.load_gallery` resolves a named row's bank through
--    `entities.face_person_id` (`anon:<pid>`), keeping the old
--    `person_key == entity key` path as a fallback for rows named before
--    this migration and for hand-written fixtures. This migration is what
--    puts `face_person_id` on the surviving row, so the join has something
--    to resolve through.
--
-- 3. WHAT A CONSUMER HOLDING THE OLD KEY SEES: its row, exactly where it
--    was. `get("entities", "anon:450ed9")` still answers, with `label` NULL,
--    `face_person_id` unchanged, and `merged_into = 'id:Ryan'` -- one `get`
--    from the row that has the name and the enrolment. Nothing 404s and
--    nothing raises. A consumer that lists people skips rows carrying
--    `merged_into` (`context/blocks.py` `_roster_admits`,
--    `console/perception_views.py`, `perception/gallery.py`), so nobody is
--    listed twice; a consumer that has NOT been taught the column sees a
--    nameless stranger row instead of a second Ryan. The failure mode is
--    "one row too few names", never "two Ryans" -- which is the direction
--    the failure has to point on a robot that greets people by name.
--
-- ------------------------------------------------------------------------
-- WHY THE REPAIR IS IN THIS FILE AND NOT A SCRIPT
-- ------------------------------------------------------------------------
--
-- The pair exists because of 0011's seam, so the file that closes the seam is
-- the file that repairs it. The migrator runs it exactly once, inside one
-- transaction, records it in `schema_migrations`, and needs no operator step
-- beyond the brain restart that is already owned by whoever publishes. It is
-- set-based rather than hand-written for Ryan: it repairs every pair 0011
-- left, and there is nothing to get wrong twice.
--
-- **IT REWRITES LIVE ROWS WHEN THE BRAIN NEXT STARTS.** That is the point,
-- and it is stated here so nobody is surprised by it. `bench/34/gx10-1/`
-- carries the before-state it was written against.
--
-- ORDER OF RESTART, and it matters: PERCEPTION FIRST, THEN THE BRAIN. The
-- new `gallery.load_gallery` reads a bank through `face_person_id` and also
-- through the old `person_key == key` path, so it is correct both before and
-- after this file runs. The OLD gallery is correct only before. Restart the
-- brain first and a perception still running the old join would find
-- `id:Ryan` named with an empty bank, and stop recognising him until it was
-- restarted too.
--
-- ------------------------------------------------------------------------
-- WHAT IS DELIBERATELY NOT HERE
-- ------------------------------------------------------------------------
--
--   *Still no UNIQUE on `entities.face_person_id`*, and 0011's reason is
--   unchanged rather than merely inherited: two rows legitimately carry one
--   pid, before AND after this migration. The difference is that one of them
--   is now marked as the retired one. A partial unique index
--   (`WHERE merged_into IS NULL`) would express the new invariant, and is not
--   taken, because it would make perception's write fail at exactly the
--   moment enrolment succeeds -- the same hazard 0011 refused, arriving
--   through a narrower door.
--
--   *No index on `merged_into`*. It is read by key (`get` on the old key) and
--   as a filter on rows already fetched by `kind`. Nothing scans it.
--
--   *No FOREIGN KEY from `merged_into` to `entities.key`*, for 0011's reason
--   and one more: the survivor may be written by a different process on a
--   different socket, and a dangling pointer must degrade to "I do not know
--   where they went", never to an IntegrityError in the middle of a tick.
--
-- HOW. `entities` needs the rebuild for the rule 0002 set and 0009, 0010 and
-- 0011 followed: this migration edits `schema.sql`, so it also runs against a
-- database that already has the new shape, and `ALTER TABLE ... ADD COLUMN`
-- has no IF NOT EXISTS. The copy names the seventeen columns 0011 left, so it
-- is valid whether or not the source already carries `merged_into`.
-- `entities` carries no triggers and no FTS index, so the only things to
-- carry across are its two indices, recreated below.

PRAGMA foreign_keys = OFF;

BEGIN;

-- ------------------------------------------------------ entities, rebuilt

-- Identical to `schema.sql`'s `entities`, which now carries `merged_into`.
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
    -- 0012: the entity key this row was folded into. NULL on every live row.
    merged_into    TEXT
);

INSERT INTO entities_new (id, key, ts, updated_at, writer, kind, label,
                          x, y, z, yaw, frame, last_seen, confidence, source,
                          face_person_id, enrolled_by)
    SELECT id, key, ts, updated_at, writer, kind, label,
           x, y, z, yaw, frame, last_seen, confidence, source,
           face_person_id, enrolled_by
    FROM entities;

DROP TABLE entities;

PRAGMA legacy_alter_table = ON;
ALTER TABLE entities_new RENAME TO entities;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);

-- ------------------------------------------------------------- the repair

-- Step 1: the survivor, when there is not one yet.
--
-- A labelled `anon:<pid>` row with no `id:<label>` beside it is a person the
-- enrolment tool named while the gallery had not yet matched the face -- the
-- state between the confirm and the next 60 s pass. The survivor is minted
-- from it, carrying the pid, the provenance and the timestamps, so nothing
-- about the person is lost at the seam.
--
-- `INSERT OR IGNORE` and not a plain INSERT: two labelled anon rows carrying
-- the SAME label would both want `id:<label>`, which is UNIQUE. That is a
-- state the enrolment tool can reach in principle (two strangers, both
-- confirmed "Ryan") and has not reached here. One row wins, the other is
-- retired against it by step 3, and step 2 folds its pid in only if the
-- winner had none -- which is the honest answer, because from here nothing
-- can tell the two apart.
INSERT OR IGNORE INTO entities
       (key, ts, updated_at, writer, kind, label, yaw, frame,
        last_seen, confidence, source, face_person_id, enrolled_by)
SELECT 'id:' || a.label,
       a.ts,
       strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
       'migration.0012',
       'person',
       a.label,
       a.yaw,
       a.frame,
       a.last_seen,
       a.confidence,
       a.source,
       COALESCE(a.face_person_id, substr(a.key, 6)),
       a.enrolled_by
FROM entities a
WHERE a.kind = 'person'
  AND a.key LIKE 'anon:%'
  AND a.merged_into IS NULL
  AND a.label IS NOT NULL
  AND trim(a.label) <> ''
  AND NOT EXISTS (SELECT 1 FROM entities b WHERE b.key = 'id:' || a.label);

-- Step 2: the survivor gains the pid, the provenance and the freshest stamp.
--
-- `COALESCE` in both directions: the survivor's own value always wins, and
-- the anon row fills what it left NULL. `face_person_id` falls back to the
-- key's own tail because `substr(key, 6)` after `anon:` IS the pid (rules 5's
-- key grammar, and `persons_store.pid_from_entity_key`'s inverse) -- on
-- gx10-1 the pid column happens to be set, and on an older row it may not be.
-- `last_seen` takes the later of the two as ISO 8601 strings, which sort
-- correctly because they are UTC with a fixed width.
UPDATE entities
   SET face_person_id = COALESCE(face_person_id, (
           SELECT COALESCE(a.face_person_id, substr(a.key, 6))
             FROM entities a
            WHERE a.kind = 'person' AND a.key LIKE 'anon:%'
              AND a.merged_into IS NULL
              AND a.label IS NOT NULL AND trim(a.label) <> ''
              AND 'id:' || a.label = entities.key
            ORDER BY a.id LIMIT 1)),
       enrolled_by = COALESCE(enrolled_by, (
           SELECT a.enrolled_by
             FROM entities a
            WHERE a.kind = 'person' AND a.key LIKE 'anon:%'
              AND a.merged_into IS NULL
              AND a.label IS NOT NULL AND trim(a.label) <> ''
              AND 'id:' || a.label = entities.key
            ORDER BY a.id LIMIT 1)),
       last_seen = NULLIF(MAX(COALESCE(last_seen, ''), COALESCE((
           SELECT a.last_seen
             FROM entities a
            WHERE a.kind = 'person' AND a.key LIKE 'anon:%'
              AND a.merged_into IS NULL
              AND a.label IS NOT NULL AND trim(a.label) <> ''
              AND 'id:' || a.label = entities.key
            ORDER BY a.id LIMIT 1), '')), ''),
       updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
       writer = 'migration.0012'
 WHERE kind = 'person'
   AND merged_into IS NULL
   AND EXISTS (
           SELECT 1 FROM entities a
            WHERE a.kind = 'person' AND a.key LIKE 'anon:%'
              AND a.merged_into IS NULL
              AND a.label IS NOT NULL AND trim(a.label) <> ''
              AND 'id:' || a.label = entities.key);

-- Step 3: retire the anonymous row. LAST, because steps 1 and 2 read the
-- label this clears. The pid stays, the bank stays where it is (decision 2),
-- and `merged_into` is the pointer decision 3 promises.
UPDATE entities
   SET merged_into = 'id:' || label,
       label = NULL,
       updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'),
       writer = 'migration.0012'
 WHERE kind = 'person'
   AND key LIKE 'anon:%'
   AND merged_into IS NULL
   AND label IS NOT NULL
   AND trim(label) <> ''
   AND EXISTS (SELECT 1 FROM entities b WHERE b.key = 'id:' || entities.label);

COMMIT;

PRAGMA foreign_keys = ON;

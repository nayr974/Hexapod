-- 0017: the body-frame bearing on an object row, and the pose it was taken at.
--
-- WHY. Task 111 D.6: every `[LOOK:<object>]` that resolves aims wrong by
-- exactly the current head yaw. `perception_views.object_bearing` serves
-- `yaw_deg` derived from the entity row's `yaw`, which is CAMERA-relative
-- (`frame` is `head_camera` on every one of the 29,861 object rows), and the
-- body's reader drives head+body yaw hard toward it as an ABSOLUTE angle. They
-- agree only at head yaw 0.
--
-- The fix cannot be arithmetic at the brain's call site, and that is what this
-- migration is for. The brain has the CURRENT head yaw at best; the bearing it
-- is compensating may have been recorded at another head yaw entirely -- an
-- object answer with `located: false` is an answer from MEMORY, and all 29,861
-- rows are in that state. Adding today's yaw to a bearing taken during another
-- pan swaps one silent frame error for another. So the compensation is
-- WRITE-side, at the one moment both numbers are in hand, and the pose it used
-- is written beside it so a reader can judge whether to trust it.
--
-- `state.body_pose` is ONE REPLACED ROW with no history, so there is no way to
-- ask afterwards what the head was doing at 14:02:11. That is the whole reason
-- this is four columns on the row rather than a join.
--
-- WHAT THE FOUR ARE, and they mirror `perception/room.py`'s roster entry
-- exactly, because two spellings of one geometry is how an axis ends up
-- mirrored in one place and not the other:
--
--   * `body_yaw_deg` -- the bearing through the head pose, degrees, positive
--     LEFT (contract 3.5's convention). `head.yaw_deg - degrees(bearing)`:
--     `bearing_rad` is positive RIGHT, so it is a subtraction. The same
--     subtraction as `gaze.head_frame_target` and as `room.py:830-832`, and
--     the tests assert the three agree on one input.
--   * `yaw_frame` -- which frame a consumer should read. `body` when there was
--     a pose, `head_camera` when there was not, exactly as `room.py:865` does
--     it. A consumer reads THIS, not the row's age, to decide what it has.
--   * `head_yaw_deg` -- the pose the compensation used. Without it,
--     `body_yaw_deg` is a number with no way back to the reading it came from.
--   * `pose_age_s` -- how old that pose was when it was used, by
--     `PoseReader.latest`'s own clock. `POSE_STALE_S` is 0.3 s, so a row that
--     carries a pose at all carries a fresh one; this says how fresh.
--
-- WHAT DOES NOT CHANGE. `yaw` and `frame` keep their meaning and their values:
-- `yaw` is the camera-relative bearing in radians and `frame` is `head_camera`,
-- for ever. Every existing reader goes on reading exactly what it read before
-- and nothing changes under it on the day a pose first arrives -- `room.py`'s
-- rule, and the reason the compensated angle gets its own keys rather than
-- overwriting the old ones.
--
-- NULL IS THE HONEST VALUE and it is the common one. All four are NULL when
-- the body is not reporting a pose, which is every run against a body that is
-- not attached -- and `yaw_frame` then reads `head_camera`, saying so. A row
-- written before this migration has NULL in all four, which is true of it: no
-- pose was recorded, and nothing may pretend one was. **A consumer that reads
-- `body_yaw_deg` without checking `yaw_frame` is the defect this migration
-- exists to fix, written a second time.**
--
-- THE `map` FRAME IS NOT HERE. `BODY_POSE_WRITES` carries yaw and pitch and NO
-- position, and `base_state.heading_deg` is null until Phase 6, so a
-- map-frame bearing is not derivable at the write and would be an invention.
-- The CHECK below allows the two frames that exist; the day `map` becomes
-- reachable is a migration, deliberately, so that it is a decision somebody
-- makes rather than a third spelling that appears.
--
-- WHO MAY WRITE THEM: `acl.PERCEPTION` only, added to `_ENTITY_COLUMNS`
-- beside `yaw` and `frame`. They are perception's numbers, taken by
-- perception's own pose reader, at perception's own tick.
--
-- NO INDEX. Nothing filters or orders on a bearing; the object reader ranks on
-- `(confidence, last_seen)` and reads the bearing off the row it picked.
--
-- HOW, and why a rebuild rather than `ALTER TABLE ... ADD COLUMN`: 0015's
-- reason, unchanged. A FRESH database is created from `schema.sql`, which now
-- carries these four, and every migration then runs over it in order, so an
-- ADD COLUMN would fail on a fresh database for want of IF NOT EXISTS. The
-- copy names 0015's nineteen columns, so it is valid whether or not the source
-- already carries these. `entities` has no triggers and no FTS index; its two
-- indices are recreated below.

PRAGMA foreign_keys = OFF;

BEGIN;

-- ------------------------------------------------------ entities, rebuilt

-- Identical to `schema.sql`'s `entities`, which now carries the four.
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
    retired_reason TEXT,
    -- 0017: the bearing through the head pose, and the pose it used.
    body_yaw_deg   REAL,
    yaw_frame      TEXT CHECK (yaw_frame IS NULL OR yaw_frame IN
                       ('head_camera', 'body')),
    head_yaw_deg   REAL,
    pose_age_s     REAL
);

INSERT INTO entities_new (id, key, ts, updated_at, writer, kind, label,
                          x, y, z, yaw, frame, last_seen, confidence, source,
                          face_person_id, enrolled_by, merged_into,
                          retired_reason)
    SELECT id, key, ts, updated_at, writer, kind, label,
           x, y, z, yaw, frame, last_seen, confidence, source,
           face_person_id, enrolled_by, merged_into, retired_reason
    FROM entities;

DROP TABLE entities;

PRAGMA legacy_alter_table = ON;
ALTER TABLE entities_new RENAME TO entities;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);

COMMIT;

PRAGMA foreign_keys = ON;

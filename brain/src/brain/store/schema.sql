-- brain/store/schema.sql -- the whole store, one CREATE ... IF NOT EXISTS per
-- table, exactly as docs/contracts/store.md requires.
--
-- This file is the head of the schema: what a fresh database is created with.
-- It is applied by migration 0001, which includes it (see
-- migrations/0001_initial.sql), and it is never applied twice.
--
-- A change to a table therefore lands in two places: here, so a fresh database
-- is created with the new shape, and in a new numbered migration that carries
-- its own SQL to bring an existing database to the same shape. The consequence,
-- and the rule for every migration after 0001: a migration that edits this file
-- also runs on a fresh database that already has the new shape, so it must be
-- correct there too. `migrations/0002_speaker_epoch_text.sql` is the worked
-- example.
--
-- Contract rules honoured here:
--   * every table has `id` (INTEGER PRIMARY KEY) and `ts`;
--   * keyed tables add `key` (unique) and `updated_at`;
--   * `writer` is stored on every write, so every table carries the column;
--   * `ts` / `updated_at` are UTC ISO 8601 with milliseconds, written by the
--     Python layer (`brain.store.store.utcnow`), never by SQLite.
--
-- No table declares a FOREIGN KEY. `PRAGMA foreign_keys` is ON (Store.open),
-- but the append tables repeat their logical keys by design -- `runs` holds one
-- row per state transition of a `run_id`, so `run_id` is not unique and cannot
-- be a parent key -- and `embeddings.source_id` points into whichever table
-- `source_table` names. The pragma is on so that any constraint a later
-- migration adds is enforced from the first row.

-- ---------------------------------------------------------------- migrations

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

-- -------------------------------------------------------------- append tables

-- Replaces sessions.db messages.
CREATE TABLE IF NOT EXISTS turns (
    id            INTEGER PRIMARY KEY,
    ts            TEXT NOT NULL,
    writer        TEXT NOT NULL,
    session_id    TEXT NOT NULL,
    turn_seq      INTEGER,
    role          TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    text          TEXT,
    speaker       TEXT,
    speaker_epoch TEXT,          -- a string on the wire; migration 0002
    -- Migration 0020 (task 137 E2): `social` is the robot's OWN impulse, written
    -- with `role='user'` because it stands where a person's turn goes. Both
    -- render sites label a `role='user'` row as Ryan by default, so this column
    -- is what keeps the robot's own words out of his mouth.
    -- Migration 0021 (task 163): the three REMAINING robot-written paths get
    -- their own names. `_turn_source`'s docstring claimed to be total and named
    -- one of four internal paths; NULL meant "every internal path" and was
    -- indistinguishable from "a person on a channel we do not recognise" for
    -- all three readers. One value per TRIGGER, never a shared bucket, so a
    -- fifth internal path appears as a new NULL rather than hiding in one of
    -- these. The 442 historical NULLs stay NULL: the trigger is not on the row,
    -- so relabelling them would be a guess.
    -- Migration 0023 (brief 429): `inner_life`, the inner life's pass on
    -- `reachy-iv` -- the fifth path, NULL until then. Its old NULL rows stay
    -- NULL for the same reason: a guess is not a label.
    -- Migration 0025 (brief 535): `timer`, a timer he set, firing.
    source        TEXT CHECK (source IS NULL OR source IN
                      ('voice', 'web', 'overheard', 'social',
                       'presence', 'iv_proposal', 'iv_proposal_deliver',
                       'inner_life', 'timer')),
    run_id        TEXT,
    -- Migration 0009: what happened to this turn's audio, from what the voice
    -- gateway itself knows at `audio.end` / `audio.cancelled`. NULL on every
    -- turn that never reached the gateway. The Pi's `underruns` and `behind`
    -- are deliberately absent: voice protocol v1 is frozen and carries no
    -- frame for them, so they stay in the Pi's journal.
    speech_outcome TEXT CHECK (speech_outcome IS NULL OR speech_outcome IN
                      ('spoken', 'cut', 'cancelled', 'silent')),
    spoken_ms     INTEGER,
    chunks        INTEGER,
    -- Migration 0010: the proposal this delivering turn spoke, for the
    -- writeback drain's exact-identity gate. NULL on every ordinary turn.
    source_proposal_run TEXT,
    -- Migration 0029 (brief 687): the `turns.id` of the row that REPLACED this
    -- one -- a line he talked past, folded by the merge into the next run's
    -- row. NULL on every other row. A mark, never a deletion: the row stays,
    -- and `row_keys.is_his_words` is what keeps it out of his words.
    superseded_by INTEGER
);

CREATE INDEX IF NOT EXISTS turns_session_seq ON turns (session_id, turn_seq);
CREATE INDEX IF NOT EXISTS turns_run         ON turns (run_id);
CREATE INDEX IF NOT EXISTS turns_ts          ON turns (ts);
CREATE INDEX IF NOT EXISTS turns_speech      ON turns (session_id, speech_outcome);
CREATE INDEX IF NOT EXISTS turns_proposal    ON turns (source_proposal_run);

-- Replaces the run ledger JSONL. Append-only: one row per state transition,
-- so `run_id` repeats and the current state of a run is its newest row.
CREATE TABLE IF NOT EXISTS runs (
    id                 INTEGER PRIMARY KEY,
    ts                 TEXT NOT NULL,
    writer             TEXT NOT NULL,
    run_id             TEXT NOT NULL,
    session_id         TEXT NOT NULL,
    state              TEXT NOT NULL CHECK (state IN (
                           'PENDING', 'STREAMING', 'FINAL', 'SILENT', 'ABORTED', 'ERROR')),
    admission_priority INTEGER,
    gate               TEXT,
    ttft_ms            INTEGER,
    total_ms           INTEGER,
    prompt_tokens      INTEGER,
    cached_tokens      INTEGER,
    completion_tokens  INTEGER,
    error              TEXT
);

CREATE INDEX IF NOT EXISTS runs_run         ON runs (run_id);
CREATE INDEX IF NOT EXISTS runs_session_ts  ON runs (session_id, ts);

-- Replaces the tool ledger.
CREATE TABLE IF NOT EXISTS tool_calls (
    id        INTEGER PRIMARY KEY,
    ts        TEXT NOT NULL,
    writer    TEXT NOT NULL,
    run_id    TEXT NOT NULL,
    name      TEXT NOT NULL,
    arguments TEXT,          -- json
    result    TEXT,          -- json
    ms        INTEGER,
    error     TEXT
);

CREATE INDEX IF NOT EXISTS tool_calls_run ON tool_calls (run_id);

-- Replaces every JSONL ledger.
--
-- `source` names the writer's *kind*, not its module (`writer` is the module).
-- The first five are task 08's; the next five were added by migration 0005 --
-- `memory` for the three model-facing writes (`REWRITE-PLAN.md:697`), and
-- `mood`, `soma`, `appraiser` and `becoming` for the 6.4 shapes that write a
-- ledger of their own (`REWRITE-PLAN.md:676-686`). A new value is a rebuild of
-- this table, because SQLite cannot ALTER a CHECK; 0005's header says what
-- that costs and why the five were taken together. `console` was added by
-- migration 0006 for `docs/contracts/console-api.md`'s rule 4, "Every write is
-- a `ledger` row with `source: console`" (task 13 Part A). Migration 0007
-- (task 14 Part A) added the last four, the mind's own writers: `taste` (the
-- verdict miner's shadow log), `rhythm` (the occurrence ledger of ripe
-- deviations), `intent` (the *spoken* intent ledger's binds -- never soma's
-- robot on/off intent, which is a `soma` row) and `route` (the inner-voice
-- route's per-tick decision). `docs/rules/mind-affect.md` rules 122-125,
-- 157-158, 145-147 and 126-143 are what each replaces.
-- Migration 0008 (task 18 Part B) added ten more, the nightly and reflective
-- faculties': `rituals` (the beat log -- claimed, honored, silent, reverted,
-- reconciled -- and every lifecycle transition), `episodic` (one row per
-- night's episode and per L2/L3 transition), `people` (the curator's
-- per-person outcome and the fact archive events), `intentions` (the robot's
-- OWN "when X, do Y" ledger -- never `intent`, which is the *spoken* intent
-- ledger's binds), `predict` (the forecast ring and the consume log) and the
-- five reflective faculties `loom`, `reverie`, `replay`, `preoccupation` and
-- `belief` (task 18 Part C), one value each because `source` is the column
-- recall and the console filter on. `docs/rules/mind-faculties.md` sections 5
-- to 10 are what each replaces.
CREATE TABLE IF NOT EXISTS ledger (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console',
               'taste', 'rhythm', 'intent', 'route',
               'rituals', 'episodic', 'people', 'intentions', 'predict',
               'loom', 'reverie', 'replay', 'preoccupation', 'belief',
               'social')),
    json   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ledger_source_ts ON ledger (source, ts);

-- 0016: the EVENT, indexed as an expression, so a reader can filter on it
-- BEFORE a cap. `event` is not a column and deliberately is not becoming one;
-- migration 0016's header carries the measured plans, the ~20 MB cost, and the
-- spelling trap (`json ->> '$.event'` is a DIFFERENT expression and loses this
-- index silently). COVERING for the series' query, and it leaves the
-- source-only query faster than it was (52.2 -> 10.1 ms filtered, 184.6 -> 21.8
-- control, on live-shaped data). NOT a covering index: the series selects `json`.

CREATE INDEX IF NOT EXISTS ledger_source_event_id
    ON ledger (source, json_extract(json, '$.event'), id DESC);

-- --------------------------------------------------------------- keyed tables

-- Replaces chat.bind state.
CREATE TABLE IF NOT EXISTS speaker_bindings (
    id         INTEGER PRIMARY KEY,
    -- "<speaker_epoch>:<turn_seq>:<speaker_N>" (task 34 Part C.2, migration
    -- 0014). The TURN is in the key, so a row is evidence about one utterance
    -- and no later utterance can inherit it. Built in exactly one place,
    -- `brain/turn/binder.py:binding_key`, which returns None -- and so writes
    -- nothing -- for a key missing any of the three.
    key        TEXT NOT NULL UNIQUE,
    ts         TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    writer     TEXT NOT NULL,
    name       TEXT,
    face_id    TEXT,
    confidence REAL,
    bound_by   TEXT,
    -- Migration 0013. The first `turns.turn_seq` of the session this binding
    -- speaks for: a binding written after a turn does not reach back and claim
    -- it. Since 0014 that is the same number as the key's `turn_seq`, so the
    -- floor and the key can never name two different turns. `speaker_relabel.seq_floor` has carried this number on the wire since
    -- task 08 and nothing stored it, so `mind.intentions.speaker_is_ryan` read
    -- a column that did not exist and its guard never ran.
    seq_floor  INTEGER
);

-- Replaces scheduler state.
CREATE TABLE IF NOT EXISTS jobs (
    id             INTEGER PRIMARY KEY,
    key            TEXT NOT NULL UNIQUE,   -- job name
    ts             TEXT NOT NULL,
    updated_at     TEXT NOT NULL,
    writer         TEXT NOT NULL,
    schedule       TEXT,
    misfire_policy TEXT CHECK (misfire_policy IS NULL OR misfire_policy IN ('skip', 'coalesce')),
    after_guards   TEXT,       -- json
    last_start     TEXT,
    last_end       TEXT,
    last_status    TEXT,
    running_pid    INTEGER,
    wall_cap_s     REAL
);

-- Replaces state/*.json. `schema_version` and `day_boundary` live here.
CREATE TABLE IF NOT EXISTS state (
    id         INTEGER PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,   -- dotted name
    ts         TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    writer     TEXT NOT NULL,
    json       TEXT NOT NULL
);
-- Migration 0028 (BRIEF 648): the curiosity ledger's live, resolved, merged
-- and resolution-stamped reads as SEARCHes of what they return (the migration's header has why; the
-- expressions match `store._EXPR_COLUMNS` character for character).
CREATE INDEX IF NOT EXISTS state_curiosity_status
    ON state (coalesce(nullif(json_extract(json, '$.status'), ''), 'open'), key);
CREATE INDEX IF NOT EXISTS state_merged_into
    ON state (json_type(json, '$.merged_into'));
CREATE INDEX IF NOT EXISTS state_resolved_at
    ON state (json_type(json, '$.resolved_at'));

-- Replaces reachyd.env tunables and the three prefs files. `value`, `min` and
-- `max` are declared with no type on purpose: SQLite's blank affinity stores an
-- int as an int and a float as a float, so a knob round-trips the Python type
-- its `type` column declares.
CREATE TABLE IF NOT EXISTS knobs (
    id                INTEGER PRIMARY KEY,
    key               TEXT NOT NULL UNIQUE,   -- knob name
    ts                TEXT NOT NULL,
    updated_at        TEXT NOT NULL,
    writer            TEXT NOT NULL,
    type              TEXT CHECK (type IS NULL OR type IN (
                          'int', 'float', 'bool', 'str', 'enum')),
    value,
    "min",
    "max",
    choices           TEXT,     -- json array
    description       TEXT,
    restart_required  INTEGER
);

-- Replaces ROOM.md entries and room_now.json. `pose` is flattened to the
-- map-frame columns the contract names.
CREATE TABLE IF NOT EXISTS entities (
    id         INTEGER PRIMARY KEY,
    key        TEXT NOT NULL UNIQUE,   -- entity id
    ts         TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    writer     TEXT NOT NULL,
    kind       TEXT CHECK (kind IS NULL OR kind IN ('person', 'object', 'place')),
    label      TEXT,
    x          REAL,
    y          REAL,
    z          REAL,
    yaw        REAL,
    frame      TEXT,
    last_seen  TEXT,
    confidence REAL,
    source     TEXT CHECK (source IS NULL OR source IN ('head', 'body', 'fused')),
    -- Migration 0011: who this is, to perception and to whoever named them.
    -- `face_person_id` is perception's own pid (rules 5); it is not the key,
    -- because the key is `id:<name>` once the person is named and `anon:<pid>`
    -- only while they are a stranger. `enrolled_by` says which path put the
    -- label on the row -- task 32 Part B's tool (`conversation`), Phase 7's
    -- console view (`console`) -- and is NULL for a person nobody named.
    face_person_id TEXT,
    enrolled_by    TEXT CHECK (enrolled_by IS NULL OR enrolled_by IN
                       ('conversation', 'console')),
    -- Migration 0012: ONE ROW PER PERSON. Enrolment rekeys a person from
    -- `anon:<pid>` to `id:<name>` and the store has no delete, so the old row
    -- stays. It is RETIRED rather than deleted: `label` cleared,
    -- `face_person_id` kept, and this column pointing at the entity key that
    -- now carries the name. NULL on every live row -- a row with a value here
    -- is a tombstone with a forwarding address, and every consumer that LISTS
    -- people skips it while every consumer that HOLDS the old key follows it.
    -- Perception keeps writing the retired `anon:<pid>` row (it is the key of
    -- a person in frame whose face has not locked yet) and never writes this
    -- column: it is not in `acl.PERCEPTION`'s allow-list, so the pointer
    -- survives every tick.
    merged_into    TEXT,
    -- Migration 0015: WHY a row was retired, for the retirement that has no
    -- survivor to point at. `merged_into` answers "this row is the same person
    -- as that row"; an anonymous bank that NEVER resolved to a person -- one
    -- of the eleven phantoms of results 34, a face on a wall carried across
    -- one head glance -- has nobody to forward to and still must not read as
    -- live. Task 35 Part C.2's one-time repair writes
    -- `phantom_bank_2026-09-13` here on the banks it clears. A row with either
    -- column set is retired; a row with neither is live. Same ACL rule as
    -- `merged_into`: the enrolment kind may write it, perception may not.
    retired_reason TEXT,
    -- Migration 0017 (task 111 D.1): the bearing THROUGH the head pose, and
    -- the pose it was taken at. `yaw`/`frame` above keep their meaning for
    -- ever -- camera-relative radians, `head_camera` -- and these four are the
    -- compensated angle beside them, mirroring `perception/room.py`'s roster
    -- entry so one geometry has one spelling. `body_yaw_deg` is
    -- `head.yaw_deg - degrees(bearing)`, positive LEFT; `yaw_frame` says which
    -- frame to READ (`body` with a pose, `head_camera` without, and a consumer
    -- that skips this check is task 111 D.6's defect written again);
    -- `head_yaw_deg` is the pose used and `pose_age_s` how old it was. All four
    -- are NULL with no pose, which is every run against a body that is not
    -- reporting, and on every row written before 0017.
    body_yaw_deg   REAL,
    yaw_frame      TEXT CHECK (yaw_frame IS NULL OR yaw_frame IN
                       ('head_camera', 'body')),
    head_yaw_deg   REAL,
    pose_age_s     REAL
);

CREATE INDEX IF NOT EXISTS entities_kind ON entities (kind);
-- Migration 0022 (BRIEF 393): the roster read, `kind = ? ORDER BY last_seen
-- DESC LIMIT ?`, as a range read instead of a sort of every row of the kind.
CREATE INDEX IF NOT EXISTS entities_kind_last_seen ON entities (kind, last_seen);
-- Migration 0011: pid -> the row that carries the name, for the enrolment tool.
-- Not UNIQUE: rules 5 rekeys a person from `anon:<pid>` to `id:<name>` when they
-- are named and the old row is not deleted, so one pid legitimately names two
-- rows across the enrolment seam. Still not unique after 0012, which marks
-- which of the two is the retired one but cannot stop both existing.
CREATE INDEX IF NOT EXISTS entities_face_person ON entities (face_person_id);

-- Replaces `state/persons.json` (docs/rules/perception.md section 13): the
-- anonymous ledger's face bank, one row per prototype. Section 5 fixes the
-- shape -- `K = 12` prototypes per person, one per (brightness, yaw, roll)
-- bucket, the most redundant replaced when full, consolidated every 60 s and
-- dropped after 14 days unseen -- so this is a fixed bank of twelve slots and
-- not an append log, which is what the UNIQUE index below says.
--
-- `embeddings` is not where these go: it is a vec0 FLOAT[384] index of
-- bge-small *text* vectors written by the brain's recall module (contract rule
-- 6), and a face is 512-d AdaFace. Migration 0011 and its header carry the rest
-- of the reasoning, including why there is no FOREIGN KEY on `person_key`.
--
-- The three NOT NULLs mean **a write of a slot writes the whole slot**:
-- `Store.set` is INSERT ... ON CONFLICT and SQLite checks NOT NULL on the
-- insert attempt, before the conflict resolves, so a partial update that omits
-- `person_key` raises IntegrityError instead of touching one column. A
-- prototype without its vector is not a prototype; the bank is saved whole
-- slots at a time.
CREATE TABLE IF NOT EXISTS face_prototypes (
    id              INTEGER PRIMARY KEY,
    key             TEXT NOT NULL UNIQUE,   -- "<person entity key>#<index>"
    ts              TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    writer          TEXT NOT NULL,
    person_key      TEXT NOT NULL,          -- `entities.key` of the person row
    prototype_index INTEGER NOT NULL CHECK (prototype_index BETWEEN 0 AND 11),
    -- 512 float32, little-endian: 2048 bytes. The store does not serialize this
    -- column (`_VECTOR_COLUMN` is `embeddings` alone); the caller sends the
    -- bytes and the CHECK keeps a 384-d text vector out of the bank.
    embedding       BLOB NOT NULL CHECK (length(embedding) = 2048),
    bucket          TEXT,                   -- "<bri>,<yaw>,<roll>", rules 5
    quality         REAL,                   -- the crop gate's score, unscaled
    first_seen      TEXT,
    last_seen       TEXT
);

-- Both a constraint and the only read index: an upsert of slot 3 must land on
-- slot 3, and a leading-column lookup on `person_key` is the tick-start load and
-- the 60 s consolidate pass.
CREATE UNIQUE INDEX IF NOT EXISTS face_prototypes_person
    ON face_prototypes (person_key, prototype_index);
-- "drop after 14 days unseen" is a range scan on the one column that moves.
CREATE INDEX IF NOT EXISTS face_prototypes_last_seen
    ON face_prototypes (last_seen);

-- ------------------------------------------------------------- search indexes

-- Replaces qmd. sqlite-vec virtual table; 384 floats is bge-small. No embedding
-- model is loaded in this slice (task 08 Part A) -- the table exists and takes
-- vectors, and the recall module that fills it is a later slice.
CREATE VIRTUAL TABLE IF NOT EXISTS embeddings USING vec0 (
    id           INTEGER PRIMARY KEY,
    embedding    FLOAT[384] distance_metric=cosine,
    source_table TEXT,
    source_id    INTEGER,
    +text        TEXT,
    +ts          TEXT,
    +writer      TEXT
);

-- The FTS5 half of recall. docs/contracts/store.md names FTS5 in the
-- performance envelope and in the last conformance test but not in the table
-- list, because it is an index over `turns`, not a table of its own: external
-- content, so the text is stored once, in `turns`.
CREATE VIRTUAL TABLE IF NOT EXISTS turns_fts USING fts5 (
    text,
    content='turns',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS turns_fts_insert AFTER INSERT ON turns BEGIN
    INSERT INTO turns_fts (rowid, text) VALUES (new.id, new.text);
END;

CREATE TRIGGER IF NOT EXISTS turns_fts_delete AFTER DELETE ON turns BEGIN
    INSERT INTO turns_fts (turns_fts, rowid, text) VALUES ('delete', old.id, old.text);
END;

CREATE TRIGGER IF NOT EXISTS turns_fts_update AFTER UPDATE ON turns BEGIN
    INSERT INTO turns_fts (turns_fts, rowid, text) VALUES ('delete', old.id, old.text);
    INSERT INTO turns_fts (rowid, text) VALUES (new.id, new.text);
END;

-- The other half of recall's FTS5 leg: the `ledger` text. Task 11 Part C.
-- `docs/rules/brain-core.md` section 8 gives recall two legs over the corpus,
-- and the task 11 brief names both `turns` and `ledger` as its text. Like
-- `turns_fts` this is external content, so the json is stored once, in
-- `ledger`; unlike it, it carries a second column.
--
-- `source` is UNINDEXED and is here so a MATCH can be *filtered* by it without
-- a join -- `query` never joins (contract, API). Recall reads the sources a
-- person could have caused (`perception`, `integration`, `scheduler`, and
-- since migration 0005 `memory`) and leaves `model_gateway` and `gateway`
-- out: those are this process talking to itself, tens of rows per turn, and
-- recalling them would put the robot's own accounting in front of the model
-- as if it were a memory. 0005's other four new values (`mood`, `soma`,
-- `appraiser`, `becoming`) are for 6.4 to place on one side or the other when
-- it writes them; until then no row carries them.
CREATE VIRTUAL TABLE IF NOT EXISTS ledger_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);

CREATE TRIGGER IF NOT EXISTS ledger_fts_insert AFTER INSERT ON ledger BEGIN
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

CREATE TRIGGER IF NOT EXISTS ledger_fts_delete AFTER DELETE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
END;

CREATE TRIGGER IF NOT EXISTS ledger_fts_update AFTER UPDATE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

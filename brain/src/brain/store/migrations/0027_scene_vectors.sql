-- 0027: `scene_vectors`, what a notice's novelty is measured against. BRIEF 592.
--
-- WHY. A notice (an emitted `sev_event`) is new or not by MEANING: "Lifts the
-- smartphone" is the same act as "brings his hand up to hold the smartphone",
-- and a word count calls it new. Nothing the robot has seen has a vector:
-- `embeddings` holds turns only, so the stored scenes cannot be compared by
-- meaning without one.
--
-- WHAT. A vec0 index of `embeddings`' shape plus a `kind` metadata column, so
-- one nearest-neighbour read can be held to one kind: `event` (a scene event's
-- EVENT line, the change), `doing` (its DOING line, the standing view naming
-- the object in hand) -- both `source_table` `ledger`, `source_id` the
-- `sev_event` row -- and `said` (the robot's own spoken line, `source_table`
-- `turns`). Kept apart from `embeddings` for `finding_vectors`' reason (0026):
-- the turn's vector leg takes its nearest few from `embeddings` unfiltered.
-- Written by the notice at its judgment (`brain.mind_loop.notice.judge`) and
-- by the nightly leg `scene_vectors` (`notice.backfill`), never on a turn.
--
-- IDEMPOTENT: created if absent; its rows are not derivable without the
-- embedder. COST ON THE LIVE STORE: an empty table; the backfill fills it.

BEGIN;

CREATE VIRTUAL TABLE IF NOT EXISTS scene_vectors USING vec0 (
    id           INTEGER PRIMARY KEY,
    embedding    FLOAT[384] distance_metric=cosine,
    kind         TEXT,
    source_table TEXT,
    source_id    INTEGER,
    +text        TEXT,
    +ts          TEXT,
    +writer      TEXT
);

COMMIT;

-- 0026: `finding_fts` and `finding_vectors`, what `recall_memory` searches
-- the robot's own findings by. BRIEF 566.
--
-- WHY. What the robot looked up for itself is written as ledger rows that
-- recall never reads: `goals.lookup` (source `becoming`, `mind.goals`, one
-- row per finding with its words in `finding`) and `curiosity.finding`
-- (source `route`, the inner life's DETAIL on an open question, with its
-- words in `finding`). `ledger_recall_fts` (0024) indexes only the four
-- sources the AUTOMATIC recall reads, and the automatic recall stays as it
-- is: these two indexes are read by the tool's findings leg alone
-- (`brain.context.findings`), so the turn's prelude cannot reach them.
--
-- WHAT. `finding_fts` is a plain FTS5 table (it keeps its own copy of the
-- searched words) whose rowid is the ledger row's id: the finding's words,
-- the step it was looked up for, and the question it answered. It is filled
-- by triggers on `ledger` under ONE condition, the same on every side, and
-- by the INSERT below for the rows that exist. `finding_vectors` is a vec0
-- index of the same shape as `embeddings`, kept apart from it because the
-- turn's vector leg takes its nearest few from `embeddings` with no filter
-- (`recall._vector_leg`) and a finding there would take one of those places
-- (`page_vectors.py`'s reason for keeping page vectors out of it). It is
-- written by the brain at the finding's write and by the nightly backfill
-- (`findings.backfill`), never on a turn.
--
-- A migration that rebuilds `ledger` (0018's method) takes these triggers
-- with the table and must recreate them, as it does `ledger_fts`'s.
--
-- IDEMPOTENT for the index: dropped and refilled from `ledger`. The vector
-- table is kept if it exists (its rows are not derivable without the
-- embedder).
--
-- COST ON THE LIVE STORE: the fill reads the `becoming`/`route` rows of the
-- two events through `ledger_source_event_id` (0016) -- tens to hundreds of
-- rows -- and writes an index of that size. No existing table is rewritten.

BEGIN;

DROP TRIGGER IF EXISTS finding_fts_insert;
DROP TRIGGER IF EXISTS finding_fts_delete;
DROP TRIGGER IF EXISTS finding_fts_update;
DROP TABLE IF EXISTS finding_fts;

CREATE VIRTUAL TABLE finding_fts USING fts5 (
    text,
    event UNINDEXED
);

CREATE TRIGGER finding_fts_insert AFTER INSERT ON ledger
WHEN new.source IN ('becoming', 'route')
 AND json_extract(new.json, '$.event') IN ('goals.lookup', 'curiosity.finding')
 AND json_type(new.json, '$.finding') = 'text'
BEGIN
    INSERT INTO finding_fts (rowid, text, event) VALUES (
        new.id,
        json_extract(new.json, '$.finding') || ' ' ||
        COALESCE(json_extract(new.json, '$.step'), '') || ' ' ||
        COALESCE(json_extract(new.json, '$.question'), ''),
        json_extract(new.json, '$.event'));
END;

CREATE TRIGGER finding_fts_delete AFTER DELETE ON ledger
BEGIN
    DELETE FROM finding_fts WHERE rowid = old.id;
END;

CREATE TRIGGER finding_fts_update AFTER UPDATE ON ledger
BEGIN
    DELETE FROM finding_fts WHERE rowid = old.id;
    INSERT INTO finding_fts (rowid, text, event)
        SELECT new.id,
               json_extract(new.json, '$.finding') || ' ' ||
               COALESCE(json_extract(new.json, '$.step'), '') || ' ' ||
               COALESCE(json_extract(new.json, '$.question'), ''),
               json_extract(new.json, '$.event')
        WHERE new.source IN ('becoming', 'route')
          AND json_extract(new.json, '$.event') IN ('goals.lookup', 'curiosity.finding')
          AND json_type(new.json, '$.finding') = 'text';
END;

INSERT INTO finding_fts (rowid, text, event)
    SELECT id,
           json_extract(json, '$.finding') || ' ' ||
           COALESCE(json_extract(json, '$.step'), '') || ' ' ||
           COALESCE(json_extract(json, '$.question'), ''),
           json_extract(json, '$.event')
    FROM ledger
    WHERE source IN ('becoming', 'route')
      AND json_extract(json, '$.event') IN ('goals.lookup', 'curiosity.finding')
      AND json_type(json, '$.finding') = 'text';

CREATE VIRTUAL TABLE IF NOT EXISTS finding_vectors USING vec0 (
    id           INTEGER PRIMARY KEY,
    embedding    FLOAT[384] distance_metric=cosine,
    source_table TEXT,
    source_id    INTEGER,
    +text        TEXT,
    +ts          TEXT,
    +writer      TEXT
);

COMMIT;

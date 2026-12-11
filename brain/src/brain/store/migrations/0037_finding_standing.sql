-- 0037: `standing_finding_vectors` and `standing_finding_fts`, the STANDING
-- findings' two indexes. BRIEF 943 (c1) (decision 393: a row that no longer
-- stands is never returned on the turn and never costs it time).
--
-- WHY. `recall_memory`'s findings leg (`brain.context.findings.search`) took
-- its k from `finding_fts` by rank and from `finding_vectors` by distance, and
-- dropped a withdrawn finding only after (`findings._finding`): a run of
-- findings of a retracted goal or a retired question nearer the words filled
-- the k and pushed a standing one out, and every one was read.
--
-- WHICH DESIGN. 942 (b2)'s, for the same reasons (`0035`): vec0's
-- k-nearest scans every chunk whatever a metadata filter says, so the side
-- table holds exactly the rows the turn may return. The FTS twin is a plain
-- FTS5 table (its own copy of the words), so a MATCH ranks standing rows only.
-- `finding_fts` and `finding_vectors` keep every row for the off-turn readers
-- (`mind_loop.yield_near`, `mind.recent_yield`, the console).
--
-- WHAT. Both rowids are THE FINDING'S LEDGER ID. A finding is born standing:
-- the insert trigger below puts its words here as `finding_fts_insert` puts
-- them in `finding_fts`, and its vector's writer (`findings._write_vectors`)
-- writes the side row while it stands. The four writers that kill a finding
-- -- a retracted goal or goal finding (`mind.goals.save`), a retired or
-- archived question (`residents.drop_curiosity`, `curiosity.retire`,
-- `curiosity.take_back`), a forgotten page (`pages.write_index`) -- tell the
-- store (`Store.settle_findings`), which takes the dead rows out of both and
-- puts back any that stand again (a page woken).
--
-- IDEMPOTENT: created if absent; the triggers dropped and created; the fill
-- below takes only the rows not yet held. THE WORDS are filled with every
-- finding here (from `finding_fts`, FTS5 only: hundreds of rows), so the FTS
-- leg returns what it returned before. THE VECTORS are not (a vec0 read here
-- would make every migration run need the extension): the side table is
-- EMPTY when created and the reader reads `finding_vectors` while it is
-- (`findings.search`). `tools/catch_up_943_finding_standing.py --apply`,
-- between the brain's stop and its start, fills the standing vectors and
-- takes the withdrawn findings' words out (a whole-store settle). Until then
-- the reader's own check drops a withdrawn finding, as before.

BEGIN;

CREATE VIRTUAL TABLE IF NOT EXISTS standing_finding_vectors USING vec0 (
    id           INTEGER PRIMARY KEY,
    embedding    FLOAT[384] distance_metric=cosine,
    source_table TEXT,
    source_id    INTEGER,
    +text        TEXT,
    +ts          TEXT,
    +writer      TEXT
);

CREATE VIRTUAL TABLE IF NOT EXISTS standing_finding_fts USING fts5 (
    text,
    event UNINDEXED
);

DROP TRIGGER IF EXISTS standing_finding_fts_insert;
DROP TRIGGER IF EXISTS standing_finding_fts_delete;

CREATE TRIGGER standing_finding_fts_insert AFTER INSERT ON ledger
WHEN new.source IN ('becoming', 'route')
 AND json_extract(new.json, '$.event') IN ('goals.lookup', 'curiosity.finding')
 AND json_type(new.json, '$.finding') = 'text'
BEGIN
    INSERT INTO standing_finding_fts (rowid, text, event) VALUES (
        new.id,
        json_extract(new.json, '$.finding') || ' ' ||
        COALESCE(json_extract(new.json, '$.step'), '') || ' ' ||
        COALESCE(json_extract(new.json, '$.question'), ''),
        json_extract(new.json, '$.event'));
END;

CREATE TRIGGER standing_finding_fts_delete AFTER DELETE ON ledger
BEGIN
    DELETE FROM standing_finding_fts WHERE rowid = old.id;
END;

INSERT INTO standing_finding_fts (rowid, text, event)
    SELECT rowid, text, event FROM finding_fts
    WHERE rowid NOT IN (SELECT rowid FROM standing_finding_fts);

COMMIT;

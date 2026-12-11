-- 0035: `turn_vectors_standing`, the standing turns' vectors as their own
-- vec0 index. BRIEF 942 (b2) (decision 393: a row that no longer stands is
-- never returned on the turn and never costs it time).
--
-- WHY. Recall's vector leg reads vec0 (`embeddings`) until the warm turn
-- matrix is loaded (`recall._vector_leg`), a k-nearest with no filter, and
-- the superseded turns were dropped only after it (`_scope_to_session`), so a
-- run of lines he talked past nearer the query than a standing one filled
-- the k and pushed it out. gx10-1: 25,739 standing turns' vectors, 340 of
-- superseded ones (12-11).
--
-- WHICH DESIGN, AND WHY A SIDE TABLE. vec0 can filter IN the search on a
-- metadata column (`standing = 1` beside the MATCH), but its k-nearest is a
-- brute-force scan of every chunk, so the dead rows are still read and the
-- search's time follows them; and `embeddings` is a vec0 table, which no
-- ALTER can give a column, so the column means rebuilding the 26,079-row
-- record. A partition key would skip the dead chunks but cannot be updated
-- (a supersede would be a delete and a re-insert of the record's row). A
-- STANDING-ONLY SIDE TABLE holds exactly the rows the turn may return: one
-- MATCH with `k` gives k standing rows, its scan never reads a dead one, and
-- `embeddings` (the record the off-turn readers keep) is untouched.
--
-- WHAT. The rowid IS THE TURN'S ID (`source_table` 'turns', `source_id` the
-- same id), so the supersede mark (`Store.mark_superseded`) deletes by rowid
-- in its own transaction, and the vector's writer (`write_embeddings_for` ->
-- `Store.stand_turn_vector`) writes a turn's row only while it stands.
--
-- IDEMPOTENT: created if absent. EMPTY when created: the rows are filled by
-- `tools/catch_up_942_turn_vectors.py --apply` between the brain's stop and
-- its start (one INSERT ... SELECT of the standing turns' `embeddings` rows,
-- ~38 MB on gx10-1). Until then the vec0 fallback reads `embeddings` (an
-- empty side table is never searched).

BEGIN;

CREATE VIRTUAL TABLE IF NOT EXISTS turn_vectors_standing USING vec0 (
    id           INTEGER PRIMARY KEY,
    embedding    FLOAT[384] distance_metric=cosine,
    source_table TEXT,
    source_id    INTEGER,
    +text        TEXT,
    +ts          TEXT,
    +writer      TEXT
);

COMMIT;

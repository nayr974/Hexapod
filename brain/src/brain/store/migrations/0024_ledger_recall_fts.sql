-- 0024: `ledger_recall_fts`, the index recall's ledger leg searches. BRIEF 496.
--
-- WHY. `recall._ledger_fts_leg` searched `ledger_fts`, which indexes EVERY
-- ledger row, and filtered on `source IN LEDGER_SOURCES` after the match.
-- `source` is UNINDEXED in `ledger_fts`, so the filter ran per match: each
-- matched rowid was ranked by bm25 and looked up in `ledger` for its source
-- before two were kept. A spoken sentence is an OR of its words, and on
-- gx10-1's 4.8 GB store (6.37M ledger rows) one query matched up to 3.7M of
-- them -- 1.9 to 3.1 s for the leg on the loop, p50 72 ms over twenty of his
-- turns (bench/496/before-raw.txt). Of the 2.39M rows in the four sources
-- recall reads, 2.23M are the trackers' and stages' own accounting
-- (`object.re_mint` alone 774k, `sev_call` 287k); recall never wants them.
--
-- WHAT. A second external-content FTS5 index over `ledger` holding only the
-- rows recall can return: `source` in the four of `LEDGER_SOURCES`, and an
-- event not listed in `ledger_recall_never` (`recall.LEDGER_NEVER_EVENTS`,
-- held equal by test). About 160k rows on the live store. The leg searches
-- it with no filter after the match. `ledger_fts` is left as it is: the
-- console and the memory tool's tests read it, and no row is deleted.
--
-- THE TRIGGERS CARRY THE SAME CONDITION ON BOTH SIDES, and that is what makes
-- a partial external-content index correct (0018's warning): a row is
-- inserted into the index only when it qualifies, and its FTS 'delete' is
-- issued only when the same row qualifies, so no 'delete' is ever sent for a
-- rowid that was never inserted. TWO COMMANDS MUST NEVER BE RUN ON IT:
-- `'rebuild'` (it would index every ledger row) and `'integrity-check'`
-- (it reports the rows left out as missing). A rebuild is this file again:
-- drop, recreate, refill. A change to `ledger_recall_never` is a migration
-- that does exactly that, because a row indexed under the old list must be
-- deleted under it. A migration that rebuilds `ledger` (0018's method) takes
-- these triggers with the table and must recreate them, as it does
-- `ledger_fts`'s.
--
-- IDEMPOTENT: everything is dropped first and rebuilt from `ledger`, so a
-- second run leaves the same index.
--
-- COST ON THE LIVE STORE (estimated from gx10-1's read-only measurements,
-- bench/496/before-raw.txt): the fill reads ~160k rows / 79 MB of json
-- through `ledger_source_event_id` (3.7 s measured for the same selection)
-- and writes an FTS index of roughly 30-45 MB in one transaction: about
-- 10 s at the first boot after the landing, and a WAL of that size. No
-- existing table is rewritten.

BEGIN;

DROP TRIGGER IF EXISTS ledger_recall_fts_insert;
DROP TRIGGER IF EXISTS ledger_recall_fts_delete;
DROP TRIGGER IF EXISTS ledger_recall_fts_update;
DROP TABLE IF EXISTS ledger_recall_fts;
DROP TABLE IF EXISTS ledger_recall_never;

CREATE TABLE ledger_recall_never (
    event TEXT PRIMARY KEY
) WITHOUT ROWID;

INSERT INTO ledger_recall_never (event) VALUES
    -- perception: the trackers' and the stages' own accounting
    ('object.re_mint'), ('object.enter'), ('object.leave'), ('objects.rehydrated'),
    ('sev_call'), ('sev_dropped'), ('sev_held'), ('sev_silent'), ('sev_aborted'),
    ('sev_recovered'), ('sev_paused'), ('sev_resumed'),
    ('faces.embed_divergence'), ('faces.zero_face'),
    ('tick_summary'), ('tick_started'), ('tick_stopped'),
    ('gist_call'), ('gist_skipped'), ('swallowed_exception'), ('wake_delivered'),
    ('camera_fault'), ('camera_recovered'), ('camera_recovery'), ('head_fetch_recovered'),
    ('retired_write_summary'), ('person.attentive_flip'), ('person.identity_edge'),
    ('person.key_migrated'), ('person.bank_append'), ('stage.blind'),
    ('store_upgraded'), ('store_socket_verify'),
    ('app_restart_suppressed'), ('app_restart_requested'),
    -- memory: the curiosity ledger's upkeep and the recall tool's own call log
    ('curiosity.decay'), ('curiosity.drop'), ('curiosity.opportunity'),
    ('curiosity.refused'), ('curiosity.rearmed'), ('recall_memory'),
    -- integration
    ('scrobble_skipped');

CREATE VIRTUAL TABLE ledger_recall_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);

CREATE TRIGGER ledger_recall_fts_insert AFTER INSERT ON ledger
WHEN new.source IN ('perception', 'integration', 'scheduler', 'memory')
 AND COALESCE(json_extract(new.json, '$.event'), '')
     NOT IN (SELECT event FROM ledger_recall_never)
BEGIN
    INSERT INTO ledger_recall_fts (rowid, json, source)
        VALUES (new.id, new.json, new.source);
END;

CREATE TRIGGER ledger_recall_fts_delete AFTER DELETE ON ledger
WHEN old.source IN ('perception', 'integration', 'scheduler', 'memory')
 AND COALESCE(json_extract(old.json, '$.event'), '')
     NOT IN (SELECT event FROM ledger_recall_never)
BEGIN
    INSERT INTO ledger_recall_fts (ledger_recall_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
END;

-- ONE update trigger, the delete before the insert in its body: two AFTER
-- UPDATE triggers would fire in an order SQLite does not promise.
CREATE TRIGGER ledger_recall_fts_update AFTER UPDATE ON ledger
BEGIN
    INSERT INTO ledger_recall_fts (ledger_recall_fts, rowid, json, source)
        SELECT 'delete', old.id, old.json, old.source
        WHERE old.source IN ('perception', 'integration', 'scheduler', 'memory')
          AND COALESCE(json_extract(old.json, '$.event'), '')
              NOT IN (SELECT event FROM ledger_recall_never);
    INSERT INTO ledger_recall_fts (rowid, json, source)
        SELECT new.id, new.json, new.source
        WHERE new.source IN ('perception', 'integration', 'scheduler', 'memory')
          AND COALESCE(json_extract(new.json, '$.event'), '')
              NOT IN (SELECT event FROM ledger_recall_never);
END;

INSERT INTO ledger_recall_fts (rowid, json, source)
    SELECT id, json, source FROM ledger
    WHERE source IN ('perception', 'integration', 'scheduler', 'memory')
      AND COALESCE(json_extract(json, '$.event'), '')
          NOT IN (SELECT event FROM ledger_recall_never);

COMMIT;

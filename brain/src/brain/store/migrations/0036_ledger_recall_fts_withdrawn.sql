-- 0036: a withdrawn fact leaves `ledger_recall_fts`. BRIEF 942 (b3)
-- (decision 393: a row that no longer stands is never returned on the turn
-- and never costs it time).
--
-- WHY. Recall's ledger leg (`recall._ledger_fts_leg`) takes its k by rank
-- from `ledger_recall_fts` (0024), and a retracted or superseded fact's
-- `remember_fact` row stayed in it, dropped only after the k was taken
-- (`recall._facts_in_force`), so withdrawn facts nearer the words filled the
-- k. gx10-1: 669 facts, 53 withdrawn (12-11).
--
-- WHAT. A TRIGGER on the withdrawal row (`fact.retracted`/`fact.superseded`,
-- written by `tools.memory._withdraw` in the same call as the fact's mark),
-- so the index loses the fact's earlier `remember_fact`/`told_fact` rows of
-- that key in the same statement. An external-content FTS5 'delete' of a row
-- that is not indexed corrupts the index, so only a row the index holds is
-- deleted (an FTS5 MATCH on the token `fact` with its rowid): a fact
-- withdrawn twice, a row of a source the index never took, or one a
-- catch-up already removed, is left alone. A row of the same key written
-- AFTER the withdrawal (the fact told again) stays. The `ledger` rows are
-- never touched: the off-turn readers keep the record.
--
-- IDEMPOTENT: the trigger is dropped and created. The rows withdrawn before
-- this are removed by `tools/catch_up_942_withdrawn_facts.py --apply`
-- (between the brain's stop and its start), never here.

-- AND THE WITHDRAWAL ROW ITSELF is never indexed: it is the filing card of a
-- fact taken back (`recall.FACT_WITHDRAWAL_EVENTS`, never shown), and its
-- key's words matched the query and took the k as the fact's own row did.
-- Its two events join `ledger_recall_never`, so 0024's insert trigger skips
-- them; the ones already indexed go by the same catch-up. (Until that runs,
-- a DELETE of an indexed withdrawal row would leave its index entry: only
-- the console's whole-ledger wipe deletes ledger rows.)

BEGIN;

INSERT OR IGNORE INTO ledger_recall_never (event) VALUES
    ('fact.retracted'), ('fact.superseded');

DROP TRIGGER IF EXISTS ledger_recall_fts_withdrawn;

CREATE TRIGGER ledger_recall_fts_withdrawn AFTER INSERT ON ledger
WHEN json_extract(new.json, '$.event') IN ('fact.retracted', 'fact.superseded')
 AND json_extract(new.json, '$.key') IS NOT NULL
BEGIN
    INSERT INTO ledger_recall_fts (ledger_recall_fts, rowid, json, source)
        SELECT 'delete', l.id, l.json, l.source FROM ledger l
        WHERE l.source IN ('perception', 'integration', 'scheduler', 'memory')
          AND json_extract(l.json, '$.event') IN ('remember_fact', 'told_fact')
          AND json_extract(l.json, '$.key') = json_extract(new.json, '$.key')
          AND l.id < new.id
          AND EXISTS (SELECT 1 FROM ledger_recall_fts f
                      WHERE f.ledger_recall_fts MATCH 'fact' AND f.rowid = l.id);
END;

COMMIT;

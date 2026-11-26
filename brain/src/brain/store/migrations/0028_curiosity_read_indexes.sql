-- 0028: the curiosity read's three indexes. BRIEF 648.
--
-- WHY. Every reader of the curiosity ledger read the whole `curiosity.*`
-- population (`mind.residents.read_curiosities`, `key LIKE 'curiosity.%'`)
-- and kept what it used in Python: on gx10-1 11-26 2,030 rows, of which 349
-- were live (`open`) and 1,401 archived. From 09:30:18Z the count passed the
-- 2,000 soft ceiling and every read said so, 981 times in ten minutes, on the
-- brain's loop. Nothing is deleted or capped (decisions 83, 187): each reader
-- now asks the store for what it uses, and these make that read cost what it
-- returns instead of the robot's whole history.
--
-- WHAT. `state_curiosity_status` indexes a row's status AS ITS READERS READ
-- IT -- `mind.curiosity.is_open`'s `str(row.get("status") or "open")`, so an
-- absent or empty status is `open` -- with `key` second, so a live read
-- (`IN ('open', 'pursuing')`) and a resolved read (`= 'resolved'`) are a
-- SEARCH of the rows they return and the `curiosity.` LIKE is checked from
-- the index. `state_merged_into` and `state_resolved_at` index the JSON type
-- of `topics.MERGED_INTO_FIELD` and of `resolved_at` (NULL on a row without
-- it), so the topics render's merged count and the growth need's resolutions
-- read the rows that carry the field (on 11-26 one archived row carried a
-- `resolved_at` too, which a status read would have lost) -- an equality,
-- because a bound range on the value itself (`> ?`) plans as the whole scan.
--
-- THE EXPRESSIONS ARE LITERALS AND MUST MATCH `brain.store.store._EXPR_COLUMNS`
-- character for character: SQLite matches an indexed expression against the
-- query's, and a different spelling loses the index silently (0016's trap).
-- `tests/rules/test_648_...` asserts the plans, as the store runs them: with
-- no `sqlite_stat1` (nothing in the tree runs `ANALYZE`; gx10-1's store has
-- none). The plan is then `SEARCH state USING INDEX state_curiosity_status
-- (<expr>=?)` and a temp b-tree for the `ORDER BY key` over the few rows.
-- WITH statistics the planner may take the whole scan instead (two status
-- values reading as half the table each): an `ANALYZE` on this store is a
-- change to re-plan these reads, not a maintenance step.
--
-- COST ON THE LIVE STORE: three indexes over `state` (2,418 rows on 11-26), no
-- table rewritten. Harmless to older code; going back past 648 means the
-- version rows, not the indexes.

BEGIN;

CREATE INDEX IF NOT EXISTS state_curiosity_status
    ON state (coalesce(nullif(json_extract(json, '$.status'), ''), 'open'), key);
CREATE INDEX IF NOT EXISTS state_merged_into
    ON state (json_type(json, '$.merged_into'));
CREATE INDEX IF NOT EXISTS state_resolved_at
    ON state (json_type(json, '$.resolved_at'));

COMMIT;

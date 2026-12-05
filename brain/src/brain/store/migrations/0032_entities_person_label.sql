-- 0032: `entities_person_label`, the named person rows as a SEARCH. BRIEF 824
-- (personality.md section 5, the people it knows).
--
-- WHY. Every reader of a person's name off `entities` read `kind = 'person'`
-- with a LIMIT and no order, which is the OLDEST rows: on gx10-1 12-05 the
-- first 500 of 1,375 person rows (1,283 `anon:` strangers, 90 `tr:` rows, two
-- named). id:Siddhang is row 998, so `mind.people.roster_keys_for("Siddhang")`
-- was [] and the face gallery never loaded his bank; id:Ryan (row 102) was
-- found only because his row is old. The readers now read every row with a
-- label (`label > ''`) and no limit (`mind.people.named_person_rows`,
-- `perception.gallery._person_rows`), and this index makes that read cost
-- the rows it returns, however many strangers the table holds.
--
-- WHAT. A partial index over the named person rows only: `(kind, label)`
-- WHERE `kind = 'person' AND label IS NOT NULL`. The read's `label > ?`
-- implies `label IS NOT NULL`, and its bound `kind = 'person'` matches the
-- `kind` term (SQLite re-prepares on the bound value). Partial, so the
-- 374,892 labelled `object` rows and every anonymous person are not in it and
-- an object write never touches it. The plan, on the live `sqlite_stat1`
-- (which has no row for this index until an `ANALYZE`) and without it:
-- `SEARCH entities USING INDEX entities_person_label (kind=? AND label>?)`,
-- pinned by `tests/rules/test_824_a_named_person_is_found_past_the_oldest_rows.py`.
--
-- IDEMPOTENT: created if absent. COST ON THE LIVE STORE: two rows indexed; the
-- build reads the `person` rows of `entities` once. No table rewritten.
-- Harmless to older code; going back past 824 means the version rows.

BEGIN;

CREATE INDEX IF NOT EXISTS entities_person_label
    ON entities (kind, label) WHERE kind = 'person' AND label IS NOT NULL;

COMMIT;

-- 0033: `entities_person_merged`, the merged person rows as a SEARCH. BRIEF 826
-- (personality.md section 5, the people it knows).
--
-- WHY. The face gallery (`perception.gallery.load_gallery`, every 60 s) reads
-- the named person rows by 0032's `entities_person_label` and the merged ones
-- by their pointer, `kind = 'person' AND merged_into > ''`
-- (`gallery.RETIRED_PERSON_WHERE`). With no index on `merged_into` that read
-- was a SEARCH of `entities_kind (kind=?)`: every person row, 1,375 on gx10-1
-- 12-05, ten of which it returns. Brief 826's nightly leg retires the unnamed
-- rows past `people.unnamed_expire_days` and keeps them (no delete), so the
-- person kind only grows; this makes the read cost the rows it returns.
--
-- WHAT. A partial index over the merged person rows only: `(kind,
-- merged_into)` WHERE `kind = 'person' AND merged_into IS NOT NULL`. The
-- read's `merged_into > ?` implies `merged_into IS NOT NULL` and its bound
-- `kind = 'person'` matches the `kind` term, as 0032's does. The plan, on the
-- live `sqlite_stat1` and without it: `SEARCH entities USING INDEX
-- entities_person_merged (kind=? AND merged_into>?)`, pinned by
-- `tests/rules/test_826_an_unnamed_person_row_expires.py`.
--
-- IDEMPOTENT: created if absent. COST ON THE LIVE STORE: ten rows indexed; the
-- build reads the `person` rows of `entities` once. No table rewritten.
-- Harmless to older code; going back past 826 means the version rows.

BEGIN;

CREATE INDEX IF NOT EXISTS entities_person_merged
    ON entities (kind, merged_into) WHERE kind = 'person' AND merged_into IS NOT NULL;

COMMIT;

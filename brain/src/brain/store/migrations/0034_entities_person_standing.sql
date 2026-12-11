-- 0034: `entities_person_standing`, the standing person rows as a SEARCH in
-- `last_seen` order. BRIEF 941 (a) (decision 393: a row that no longer stands
-- is never returned on the turn and never walked by it).
--
-- WHY. The roster (`brain.context.assembly.scan_entities`) read the newest 12
-- person rows by `entities_kind_last_seen (kind=?)`, whatever they were, and
-- gx10-1 held 53 standing people beside 1,329 merged or retired (940's census,
-- 12-11): a run of retirements newer than a standing person filled the LIMIT
-- and pushed him off the roster.
--
-- WHAT. An index over the person rows on `(kind, the retirement mark,
-- last_seen)`, the mark being `_EXPR_COLUMNS[("entities", "retired_mark")]`
-- written exactly as the read writes it: '' while the row stands. The read
-- `kind = 'person' AND mark = '' ORDER BY last_seen DESC LIMIT 12` is a SEARCH
-- with no sort, pinned by `tests/rules/test_941a_the_roster_reads_standing_
-- people_only.py`. Partial on `kind = 'person'`, so objects are not indexed.
--
-- IDEMPOTENT: created if absent. COST ON THE LIVE STORE: ~1,400 rows indexed;
-- the build reads the `person` rows of `entities` once. No table rewritten.
-- Harmless to older code; going back past 941 means the version rows.

BEGIN;

CREATE INDEX IF NOT EXISTS entities_person_standing
    ON entities (kind, (coalesce(merged_into, '') || coalesce(retired_reason, '')), last_seen)
    WHERE kind = 'person';

COMMIT;

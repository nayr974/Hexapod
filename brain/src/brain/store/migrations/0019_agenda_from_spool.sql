-- 0019: the agenda's first rows, carried over from the inner-voice proposal
-- spool. TASK 137 E1.
--
-- WHAT THIS IS NOT. Plan E1 said "the proposal spool's rows migrate"; that was
-- WITHDRAWN as written (ruled with the planning session, 2026-10-02, on gx10-2's
-- reading) because the spool is not dormant storage:
--
--   * the inner voice's whole propose/pick/deliver path reads it
--     (`mind_loop/loop.py:406,627,660,690,879` -- `read_spool`, `spool`, `pick`,
--     `respool_or_consume`), and that path runs today with the social knob off;
--   * `mind/rituals.py:427`'s `spool_blocked()` reads `mind.proposal.ritual` as
--     its double-greet guard ("a second claim would double-greet", act-shapes
--     s4.4), so moving the row makes that guard read False for ever -- a silent
--     regression in a faculty task 137 does not otherwise touch;
--   * `docs/contracts/store.md:932-938` FREEZES the three keys and states "There
--     are at most three, and that is the rule rather than an implementation
--     detail", with "An empty object is the absence of a proposal (a `state` row
--     is never deleted)".
--
-- So this migration COPIES and deletes nothing. The spool goes on working, and
-- the only thing that changes is that the agenda starts with whatever the robot
-- already meant to say. Moving those rows would have changed the knob-off path at
-- the landing restart, which is not what a knob is for.
--
-- THE ARITHMETIC THAT MATTERS: `created_ts` is `expires_at - 1800`, NOT `now`.
-- The agenda ages an item from its own `created_ts` against the `spool` origin's
-- 1800 s shelf life (`mind/agenda.py`'s `SHELF_LIFE_S`, the reflective row's own
-- TTL from `deliver.ROWS`), so this back-dating makes a carried item expire at
-- exactly the instant its proposal would have. Writing `now` instead would hand a
-- proposal with 40 s left a fresh half hour -- the migration extending a TTL it
-- was only supposed to carry, which is the restart fault of task 135 in another
-- costume (a remainder re-anchored at `now`).
--
-- THE CUTOFF IS NUMERIC, and this is the trap CLAUDE.md names in three
-- directions. `expires_at` reaches SQL through `json_extract`, which returns a
-- REAL for a JSON number, and it is compared against `CAST(strftime('%s','now')
-- AS REAL)`. An epoch compared against a TEXT column would return EVERY row (any
-- text sorts above any integer in SQLite), and an ISO string compared against an
-- epoch would return none; this is number against number, and the `CAST` is what
-- makes it so rather than `strftime`'s text.
--
-- A PROPOSAL CARRIES NO WORDS INTO THE AGENDA. `subject` is the spool record's own
-- `id` (`p<hex>`, minted in `deliver.spool`), and `why` is its `shape` (a slug:
-- `comment`, `ask`, `share-thought`, `ritual-beat`, `play`). `proposal_text`,
-- `observation` and `referent` stay in the spool row where they already are --
-- the agenda's rows are read by the `social` ledger source, whose rule is kinds,
-- times and counts (design 3.9).
--
-- DO NOTHING ON CONFLICT. `mind.agenda` is new in this build, so on every real
-- database this inserts or finds nothing; a row that somehow exists is NEWER than
-- this migration and clobbering it would lose items a running brain had written.
--
-- COST ON THE LIVE STORE: three `state` reads and at most one `state` write. The
-- wipe of RYAN-DECISIONS 25 may leave nothing to carry, in which case the SELECT
-- is empty and no row is written at all -- which is the common case and is not a
-- failure.

BEGIN;

INSERT INTO state (key, ts, updated_at, writer, json)
SELECT
    'mind.agenda',
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'),
    'brain.store.migrate',
    json_object(
        'version', 1,
        'raised', json_object(),
        'items', json_group_array(
            json_object(
                'id', 'spool:-:' || json_extract(json, '$.id'),
                'subject', json_extract(json, '$.id'),
                'origin', 'spool',
                'target', NULL,
                'best_moment', 'any',
                'value', 7.0,
                'shelf_life_s', 1800.0,
                'must_by', NULL,
                'why', json_extract(json, '$.shape'),
                'created_ts', json_extract(json, '$.expires_at') - 1800.0
            )
        )
    )
FROM state
WHERE key IN ('mind.proposal.moment', 'mind.proposal.reflective', 'mind.proposal.ritual')
  AND json_extract(json, '$.id') IS NOT NULL
  AND json_extract(json, '$.shape') IS NOT NULL
  AND COALESCE(json_extract(json, '$.proposal_text'), '') <> ''
  AND json_extract(json, '$.expires_at') > CAST(strftime('%s', 'now') AS REAL)
HAVING COUNT(*) > 0
ON CONFLICT(key) DO NOTHING;

COMMIT;

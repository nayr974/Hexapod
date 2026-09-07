-- 0008: `ledger.source` widens from fifteen values to twenty-five, adding the
-- ten the nightly and reflective faculties write: `rituals`, `episodic`,
-- `people`, `intentions`, `predict`, `loom`, `reverie`, `replay`,
-- `preoccupation` and `belief`.
--
-- WHY. Task 18 Part B builds the nightly faculties of `REWRITE-PLAN.md` 6.4 --
-- becoming, rituals, episodic, people, intentions -- and each of them replaces
-- a JSONL ledger or a log ring that the store contract turns into `ledger`
-- rows ("Replaces: ... the JSONL ledgers"). Migration 0005 named the five the
-- plan could see from outside (`memory`, `mood`, `soma`, `appraiser`,
-- `becoming`); 0006 added `console`; 0007 added the affect engines' four
-- (`taste`, `rhythm`, `intent`, `route`). Reading `docs/rules/mind-faculties.md`
-- faculty by faculty turns up five more writers that none of the fifteen
-- covers:
--
--   `rituals`     the beat log: claimed / honored / silent / reverted /
--                 reconciled, plus every lifecycle transition (s5,
--                 `rituals.py:558-632`, the `log[]` ring of 40). Not
--                 `becoming`: the claim and the honour happen during the day,
--                 on `proactive-tick`, and only the review runs at night.
--   `episodic`    one row per night's episode and per L2/L3 transition (s6,
--                 `episodic.py`). Not `memory`: `memory` is the three
--                 model-facing writes (`remember_fact`, `mark_moment`,
--                 `note_curiosity`), and an episode is what the mind made of a
--                 day, not what the model asked to keep.
--   `people`      the curator's per-person outcome, the fact archive events and
--                 the two seams (s7, `people.py`). Not `memory` for the same
--                 reason, and not `perception`: perception says a face was
--                 seen, this says what is now believed about the person.
--   `intentions`  the robot's OWN "when X, do Y" ledger -- mint, add, fire,
--                 sweep (s8, `intentions.py`). Emphatically NOT `intent`,
--                 which 0007 took for the *spoken* intent ledger's binds
--                 ("I'll water the plants tonight", `mind/route.py` rule 147).
--                 The two share a word and nothing else; the durable-intent
--                 reconcile that task 18 wires writes `intent`, because the row
--                 it reconciles is the route's.
--   `predict`     the forecast ring and the consume log (s9,
--                 `state/predictions.jsonl` and
--                 `state/prediction_consume_log.jsonl`, `predict.py:33-37`).
--                 Written by task 18 Part C.
--   `loom`, `reverie`, `replay`, `preoccupation`, `belief`
--                 the five reflective faculties (s10): the arm-and-fire pair
--                 and their writeback, the counterfactual replay's priors, the
--                 preoccupation store, and the hypothesis ledger's tallies,
--                 graduations and demotions. Written by task 18 Part C, which
--                 was labelling them `appraiser` with a `family` field because
--                 the CHECK had no value for them -- and `appraiser` is "one
--                 json output per appraisal" (0005), which a replay prior and a
--                 belief tally are not.
--
-- Six values rather than one shared `faculty`: `source` names the writer's
-- KIND and is the column recall and the console filter on without a join
-- (`ledger_source_ts`, and `source UNINDEXED` in `ledger_fts`). Five engines
-- with five stores, five refractories and five very different failure modes
-- under one label would be a distinction the store could never get back
-- without another rebuild, and a rebuild is exactly what this file is paying
-- for. The cost of the extra five is five strings in a CHECK.
--
-- NONE of the five is added to `brain/context/recall.py`'s LEDGER_SOURCES, on
-- `console`'s argument and 0007's: they are this process reasoning about
-- itself. A ritual's honour, an episode, a person's curation, an intention and
-- a forecast are all the mind's own bookkeeping, and putting them in front of
-- the model as recollection would hand it its own notes as memory. The
-- autobiography reaches the prompt as the rendered `STORY.md` view and the
-- blocks, which is a different path with a different budget.
--
-- HOW: byte for byte 0007's method, which was byte for byte 0006's and 0005's,
-- and for their reasons. SQLite's ALTER TABLE cannot change a CHECK, so
-- `ledger` is rebuilt -- a new table identical but for the widened CHECK, the
-- rows copied with their ids and in id order, the old table dropped, the new
-- one renamed into its place, then the index. `ledger_fts` is FTS5 external
-- content over `ledger` (`content='ledger'`), so its rows are pointers into the
-- table being dropped: the index and its three triggers are dropped up front
-- and recreated -- character for character as 0004 through 0007 and
-- `schema.sql` declare them -- against the new table, and refilled with FTS5's
-- own `'rebuild'`. Dropping the triggers first also keeps the copy from writing
-- index rows for a table that is about to go.
--
-- Idempotent on a fresh database, as the rule 0002 set requires: `schema.sql`
-- is the head of the schema and carries the widened CHECK, so 0001 creates a
-- fresh database with the new shape and this file then runs anyway. It is
-- correct there because the copy changes no row -- the new CHECK is a strict
-- superset of the old -- and the FTS rebuild reproduces the same index from the
-- same content table whether it runs over zero rows or over a year.
--
-- `PRAGMA foreign_keys` is toggled off around the rebuild, as SQLite's "making
-- other kinds of table schema changes" recipe requires. `legacy_alter_table` is
-- on for the rename only. The migrator runs each file with `executescript` on
-- an autocommit connection (`brain/store/migrate.py`), so the BEGIN/COMMIT
-- below is the transaction: the rebuild lands whole or not at all.
--
-- Measured before it was committed, on a COPY of the live store taken with the
-- SQLite backup API over a read-only connection, never on the live file: see
-- `docs/results/18-mind-slice-2.md`, Part B, "Migration 0008", and
-- `bench/18/partB/`.

PRAGMA foreign_keys = OFF;

BEGIN;

DROP TRIGGER IF EXISTS ledger_fts_insert;
DROP TRIGGER IF EXISTS ledger_fts_delete;
DROP TRIGGER IF EXISTS ledger_fts_update;
DROP TABLE IF EXISTS ledger_fts;

-- Identical to `schema.sql`'s `ledger` -- which now declares the same twenty-five.
CREATE TABLE ledger_new (
    id     INTEGER PRIMARY KEY,
    ts     TEXT NOT NULL,
    writer TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN (
               'model_gateway', 'scheduler', 'perception', 'gateway', 'integration',
               'memory', 'mood', 'soma', 'appraiser', 'becoming', 'console',
               'taste', 'rhythm', 'intent', 'route',
               'rituals', 'episodic', 'people', 'intentions', 'predict',
               'loom', 'reverie', 'replay', 'preoccupation', 'belief')),
    json   TEXT NOT NULL
);

INSERT INTO ledger_new (id, ts, writer, source, json)
    SELECT id, ts, writer, source, json FROM ledger ORDER BY id;

DROP TABLE ledger;

PRAGMA legacy_alter_table = ON;
ALTER TABLE ledger_new RENAME TO ledger;
PRAGMA legacy_alter_table = OFF;

CREATE INDEX IF NOT EXISTS ledger_source_ts ON ledger (source, ts);

CREATE VIRTUAL TABLE ledger_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);

CREATE TRIGGER ledger_fts_insert AFTER INSERT ON ledger BEGIN
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

CREATE TRIGGER ledger_fts_delete AFTER DELETE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
END;

CREATE TRIGGER ledger_fts_update AFTER UPDATE ON ledger BEGIN
    INSERT INTO ledger_fts (ledger_fts, rowid, json, source)
        VALUES ('delete', old.id, old.json, old.source);
    INSERT INTO ledger_fts (rowid, json, source) VALUES (new.id, new.json, new.source);
END;

INSERT INTO ledger_fts (ledger_fts) VALUES ('rebuild');

COMMIT;

PRAGMA foreign_keys = ON;

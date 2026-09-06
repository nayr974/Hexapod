# Part C: the store changes, and the one thing the other agents must read

Part C needed one schema change and one three-line change to `store.py`. Both
are below. **The migration-number hazard at the bottom is the part that can
bite Part B, Part D and Part E.**

## 1. `migrations/0004_recall.sql` — `ledger_fts`

`brain/store/schema.sql` gained an FTS5 index over `ledger`, and
`migrations/0004_recall.sql` carries the same SQL for an existing database.

```sql
CREATE VIRTUAL TABLE IF NOT EXISTS ledger_fts USING fts5 (
    json,
    source UNINDEXED,
    content='ledger',
    content_rowid='id'
);
-- + insert/delete/update triggers, mirroring turns_fts
-- + INSERT INTO ledger_fts (ledger_fts) VALUES ('rebuild');
```

**Why.** The task 11 brief makes recall "FTS5 MATCH over `turns` and `ledger`
text". `turns_fts` has existed since 0001; the `ledger` half had not, because
task 08 built the store before there was a recall module to read it.

**Why `source UNINDEXED`.** Recall reads only the `ledger` sources a person
could have caused — `perception`, `integration`, `scheduler` — and leaves
`model_gateway` and `gateway` out: those are the brain talking to itself, tens
of rows per turn of timings and token counts, and surfacing them would put the
robot's own accounting in front of the model as though it were a memory. The
store's API "never joins", so the filter has to be a column on the FTS table
itself; external content supplies its value from `ledger` and it costs no index
space.

**No other schema change was needed.** In particular the `embeddings` table was
already right: `FLOAT[384] distance_metric=cosine` is bge-small's width and
metric. The embedding model this slice picked was picked to fit the table task
08 froze, not the other way round. No column was added, no table rebuilt.

The file is idempotent and correct on a fresh database (`IF NOT EXISTS`
everywhere and an FTS5 `'rebuild'` that reproduces the same index over zero
rows or a year of them), which is the rule migration 0002 set for everything
after it.

## 2. `store.py`: three lines in `_MATCH_COLUMNS`

```python
_MATCH_COLUMNS = {
    "embeddings": ("distance",),
    "turns_fts": ("rank",),
    # Task 11 Part C, migration 0004: recall's second FTS5 leg.
    "ledger_fts": ("rank",),
}
```

`rank` is not a real column (`PRAGMA table_info` does not report it), so
without this entry `query("ledger_fts", ..., order="rank")` is refused by
`_order` and the lexical leg would come back in rowid order — which, with a
`LIMIT 2`, is the two oldest matching rows rather than the two best. Nothing
else in `store.py` was touched.

## 3. `tests/contract/test_store.py`: the schema version is now derived

`SCHEMA_VERSION = 2` was a literal, and five tests failed the moment a third
migration existed. It now reads the directory:

```python
MIGRATION_FILES = sorted(path.name for path in MIGRATIONS_DIR.glob("*.sql"))
MIGRATION_VERSIONS = [int(name[:4]) for name in MIGRATION_FILES]
MIGRATION_NAMES = [name[5:-4] for name in MIGRATION_FILES]
SCHEMA_VERSION = MIGRATION_VERSIONS[-1]
```

and the assertions compare against those lists rather than `[1, 2]` and
`len(names) == SCHEMA_VERSION` (which assumed contiguous numbering). `0001` and
`0002` are still asserted by name. **Add your migration and the contract test
follows you** — no edit needed, and no conflict with Part C.

## 4. ⚠ The migration-number hazard

The brief gave Part C the number **0004** so three agents would not collide on
a filename. `0003` is currently **unused**. That is safe in the repo, but it is
not safe on a database that has already run 0004:

`brain/store/migrate.py` applies a file only when `version > MAX(version) in
schema_migrations`. So **a `0003_*.sql` added after `0004` has been applied to a
live database will never run on that database.** It will run on every fresh
database (0001, 0002, 0003, 0004 in order), which is exactly the kind of
divergence that shows up as "works in the tests, wrong on the robot".

The one database this matters for is `~/.local/share/hexapod/hexapod.db`, the
brain unit's store. As of this writing it is at **schema_version 2** — Part C
did not migrate it (no brain restart this task; the timing arm used an online
`sqlite3` backup of it through a read-only connection and migrated the *copy*).
So there is still time.

**What to do, whoever needs the next migration:**

* If you have not written `0003` yet: **number yours `0005` or higher.** 0003
  stays permanently unused and the note explaining why lives in
  `0004_recall.sql`'s header.
* If you have already written a `0003`: it is fine as long as it is applied to
  the live store before or in the same brain restart as 0004 — i.e. as long as
  nobody restarts the brain between the two landing. Check
  `sqlite3 ~/.local/share/hexapod/hexapod.db "select * from schema_migrations"`
  before you assume.

Whoever restarts the brain first will take it from 2 to whatever the tree
carries. That restart is worth doing deliberately, with the version checked
before and after, rather than as a side effect of Part F.

## 5. What Part C did **not** do to the store

* Did not register a view hook. Contract rule 4's hook signature is
  `(table, key)` and `key` is `None` for append tables, so a hook cannot know
  which row was just appended and therefore cannot write `embeddings.source_id`
  (rule 6). The embed-after-append call is explicit instead —
  `brain.context.recall.embed_turn(store, gateway, turn_id, text)`. See
  `bench/11/partC/ASSEMBLY-NOTE.md`.
* Did not touch `brain/store/views/`, `boundary.py`, `server.py` or
  `migrate.py`.
* Did not write to `~/.local/share/hexapod/hexapod.db`. The live store was read
  through `sqlite3.connect("file:...?mode=ro", uri=True)` and copied with the
  online backup API; the running brain (pid 323239 at the time) was never
  signalled.

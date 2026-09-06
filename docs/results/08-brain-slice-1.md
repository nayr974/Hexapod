# Task 08 results: brain slice 1, a text turn over the body protocol

Brief: `docs/tasks/08-brain-slice-1.md`. Box `gx10-1` (DGX OS, Ubuntu 24.04
arm64, NVIDIA GB10), 2026-09-06. Raw output, scripts and logs are under
`bench/08/`.

The parts below were written in parallel, each by the agent that did it.
**Append to your own section; do not rewrite someone else's.**

## Part A: the store

Written by the Part A agent, 2026-09-06, 03:10–03:29 UTC. Code under
`brain/src/brain/store/`, tests in `tests/contract/test_store.py`, the one
recorded measurement in `bench/08/store-timing.txt` (script:
`bench/08/store_timing.py`, verbose test log: `bench/08/logs/pytest-store.txt`).
No dependency was added: `sqlite-vec>=0.1.9` was already in
`brain/pyproject.toml` and nothing else in the store needs a third-party import.

**The short version.** The store is built to `docs/contracts/store.md`: all ten
contract tables plus the FTS5 index the performance envelope assumes, one
`schema.sql`, a numbered migration applied by a 125-line migrator that refuses a
version it does not know, the four typed methods, the unix-socket server and
client carrying the same four calls as JSON lines, the rendered-view hook, and
the 04:00 boundary. **43 contract tests pass** — **47 once migration 0002
landed**, see `### Migration 0002` below, which is the number in `make test`'s
190; `make lint` is clean. The
measurement the contract asks to record and not assert: recall over 50,000
synthetic embeddings plus FTS5 is **32.1 ms at p95**, against a 400 ms budget.

### Modules and line counts

`wc -l`, and the same files counted with blank lines, comments and docstrings
removed, because most of the difference is contract citations in the code.

| file | `wc -l` | code only |
|---|---:|---:|
| `brain/src/brain/store/store.py` | 609 | 443 |
| `brain/src/brain/store/server.py` | 212 | 148 |
| `brain/src/brain/store/migrate.py` | 125 | 75 |
| `brain/src/brain/store/__init__.py` | 72 | 46 |
| `brain/src/brain/store/boundary.py` | 62 | 21 |
| `brain/src/brain/store/errors.py` | 47 | 8 |
| **Python total** | **1,127** | **741** |
| `brain/src/brain/store/schema.sql` | 229 | 152 |
| `brain/src/brain/store/migrations/0001_initial.sql` | 13 | 1 |
| `brain/src/brain/store/migrations/0002_speaker_epoch_text.sql` | 117 | 49 |
| `brain/src/brain/store/views/README.md` | 17 | — |
| `tests/contract/test_store.py` | 905 | — |
| `bench/08/store_timing.py` | 184 | — |

*(Reviewer, 2026-09-06, pre-commit: the three non-Python rows above were
re-counted against the files as they stand. Part A first wrote `schema.sql`
221, `0001_initial.sql` 11 and `test_store.py` 752; migration 0002, added
afterwards on the planning session's call, put `speaker_epoch TEXT` and its
"a migration that edits this file also runs on a fresh database" note into
`schema.sql`, added the 0002 file, and added four tests. The Python table
above is unchanged and verified: `wc -l` 1,127 / code-only 741.)*

`brain/store/views/` is empty of SQL by design; `Store.open()` executes every
`*.sql` it finds there after the migrations, and the README says why a join
lives there and not in `query`.

### The API

Exactly the four the contract types, synchronous, plus the lifecycle, the hook
and the boundary:

```python
class Store:
    @classmethod
    def open(cls, path: str | os.PathLike[str]) -> Store
    def close(self) -> None                                  # and a context manager

    def get(self, table: str, key: str) -> Row | None
    def set(self, table: str, key: str, value: dict, *, writer: str) -> None
    def append(self, table: str, value: dict, *, writer: str) -> int
    def query(self, table: str, where: dict | None = None,
              order: str | None = None, limit: int | None = None) -> list[Row]

    def register_view_hook(self, name: str, hook: ViewHook, *,
                           tables: Iterable[str] | None = None) -> None
    def day_boundary(self, *, writer: str, session_id: str | None = None,
                     now: datetime | None = None) -> Row
    def current_session_id(self) -> str | None

    # reflection, so callers and tests never touch the connection
    path: Path;  schema_version: int | None;  tables: tuple[str, ...]
    view_hooks: tuple[str, ...]
    def columns(self, table: str) -> tuple[str, ...]
    def kind(self, table: str) -> str          # "keyed" | "append" | "read-only"
    def pragma(self, name: str) -> Any         # read-only, the only way out
```

`Row = dict[str, Any]`. Socket form, `brain/store/server.py`:

```python
DEFAULT_SOCKET_PATH = "/run/hexapod/store.sock"

class StoreServer:                              # asyncio, JSON lines
    def __init__(self, store: Store, path=DEFAULT_SOCKET_PATH)
    async def start(self); async def stop(self)               # and async with

class StoreClient:
    def __init__(self, path=DEFAULT_SOCKET_PATH)
    async def connect(self); async def close(self)            # and async with
    async def get(table, key); async def set(table, key, value, *, writer)
    async def append(table, value, *, writer)
    async def query(table, where=None, order=None, limit=None)
```

Errors, in `brain/store/errors.py`, all under `StoreError`: `UnknownTableError`,
`TableKindError`, `ColumnError`, `KnobBoundsError`, `SchemaVersionError`,
`StoreRemoteError`. The socket sends the class name and the client re-raises the
same class, so a caller across the socket catches `KnobBoundsError` exactly as
an in-process one does.

The 04:00 arithmetic is `brain/store/boundary.py`: `BOUNDARY_HOUR = 4`,
`service_day()`, `boundary_at()`, `next_boundary()`, `default_session_id()`.

### Contract to test mapping

Every line of `docs/contracts/store.md` that says something checkable, and the
test named after it. 43 tests, all passing.

| contract line | test |
|---|---|
| Scope: one file `hexapod.db`, WAL mode | `test_scope_one_file_in_wal_mode_with_foreign_keys_on` |
| Tables: the ten-row table | `test_tables_every_table_the_contract_names_exists` |
| "Every table has `id` and `ts`; keyed tables add `key` (unique) and `updated_at`" | `test_tables_every_table_has_id_and_ts_keyed_tables_add_key_and_updated_at` |
| ... the `key` is unique | `test_tables_keyed_tables_have_a_unique_key` |
| The kind column (append vs keyed) | `test_tables_the_keyed_and_append_split_is_the_contract_s` |
| `embeddings`: sqlite-vec virtual table, bge-small, 384 floats | `test_tables_embeddings_is_a_sqlite_vec_table_of_384_floats` |
| Envelope: "sqlite-vec plus FTS5" | `test_tables_fts5_indexes_the_turns_text` |
| API: "`get`, `set` are for keyed tables" | `test_api_get_and_set_are_for_keyed_tables` |
| API: "`append` is for append-only tables ... returns the row id" | `test_api_append_is_for_append_only_tables_and_returns_the_row_id` |
| API: "`query` is read-only and never joins" | `test_api_query_is_read_only_and_never_joins` |
| API: "`writer` ... is stored on every write" | `test_api_writer_is_stored_on_every_write` |
| API: "All timestamps are UTC ISO 8601 with milliseconds, in a `ts` column" | `test_api_timestamps_are_utc_iso8601_with_milliseconds` |
| Rule 1: the 04:00 reset is a boundary, not a delete | `test_rule_1_the_04_00_reset_is_a_boundary_not_a_delete` |
| Rule 1, via `brain-core.md` §9: the hour, and the boundary key is max seq | `test_rule_1_the_boundary_hour_is_04_00_local` |
| Rule 2: retention, never pruned by the brain | `test_rule_2_retention_the_brain_never_prunes_the_append_tables` |
| Rule 3: `knobs` bounds are the row's, so a value-only `set` is still checked | `test_rule_3_knobs_bounds_survive_a_value_only_set` |
| Rule 4: "a render failure is logged and never blocks a write" | `test_rule_4_a_render_failure_is_logged_and_never_blocks_a_write` |
| Rule 4: the registration point exists and nothing registers yet | `test_rule_4_register_view_hook_is_the_registration_point_and_starts_empty` |
| Rule 5: "No caller holds a transaction across an `await`" | `test_rule_5_no_transaction_is_held_across_a_call` |
| Rule 6: embeddings "carry its table and id" | `test_rule_6_embeddings_carry_their_source_table_and_id` |
| Rule 6, the refusal | `test_rule_6_embeddings_without_a_source_row_are_refused` |
| **Conformance:** "Schema creates from empty" | `test_conformance_schema_creates_from_empty` |
| **Conformance:** "`schema_version` is set" | `test_conformance_schema_version_is_set` |
| **Conformance:** "a second open with a newer version refuses" | `test_conformance_a_second_open_with_a_newer_version_refuses` |
| **Conformance:** "`set` on a bounded knob outside its bounds raises with the bounds" | `test_conformance_set_on_a_bounded_knob_outside_its_bounds_raises_with_the_bounds` |
| ... the `choices` half of the same rule | `test_conformance_set_on_an_enum_knob_outside_its_choices_raises_with_the_choices` |
| **Conformance:** "`append` to `turns` ... round-trips every column" | `test_conformance_append_to_turns_round_trips_every_column` |
| **Conformance:** "... and `runs` ..." | `test_conformance_append_to_runs_round_trips_every_column` |
| **Conformance:** "`query` with `where`, `order`, `limit` returns the expected rows" | `test_conformance_query_with_where_order_limit_returns_the_expected_rows` |
| **Conformance:** "Two writer names on the same key: `writer` and `updated_at` reflect the last" | `test_conformance_two_writer_names_on_the_same_key_the_last_one_wins` |
| **Conformance:** "a second process performs all four calls and the file is opened for writing by one process only (`PRAGMA locking_mode`, `/proc`)" | `test_conformance_socket_form_a_second_process_performs_all_four_calls` |
| API: "the same four calls as JSON lines, one request per line, one reply per line" | `test_socket_form_is_json_lines_one_request_and_one_reply_per_line` |
| ... and the error classes survive the wire | `test_socket_form_re_raises_the_store_s_own_error_classes` |
| ... and a 384-float vector survives JSON | `test_socket_form_carries_an_embedding_vector_across_json` |
| **Conformance:** "Recall query over ... embeddings plus FTS5" (shape) | `test_conformance_recall_over_embeddings_and_fts5_returns_the_planted_rows` |
| **Conformance:** the 50,000-row timing, "recorded, not asserted" | `test_conformance_the_50000_row_recall_timing_is_recorded_not_asserted` (asserts only that `bench/08/store-timing.txt` exists) |
| Tables: "Migrations are numbered SQL files applied at start" | `test_migrations_are_numbered_and_recorded_in_schema_migrations` |
| ... applied once | `test_migrations_are_not_reapplied_on_a_second_open` |
| The typed API refuses what is not in the schema | `test_an_unknown_table_raises`, `test_an_unknown_or_store_owned_column_raises` |
| The contract's enumerations (`role`, `state`, `source`) are CHECK constraints | `test_a_check_constraint_holds_the_contract_s_enumerations` |
| 384 floats, or nothing | `test_embeddings_reject_a_vector_that_is_not_384_floats` |
| `where`/`order` take column names, never SQL | `test_order_and_where_reject_anything_that_is_not_a_column` |

### Where the brief and the contract differ, and what won

The contract won in each case, per the brief's own instruction.

1. **"async-friendly" four-method API (brief) vs the synchronous signatures in
   `store.md`.** The contract's signatures are carried verbatim: `get`, `set`,
   `append` and `query` are plain `def`. "Async-friendly" is satisfied the way
   contract rule 5 asks for — the connection runs in SQLite autocommit mode
   (`isolation_level=None`), every call is a single statement that has committed
   before it returns, and `connection.in_transaction` is never true between
   calls, which is what makes them safe to call directly from the brain's event
   loop with no thread pool. The `async def` surface is `StoreServer` /
   `StoreClient`, which is where the contract puts it.
2. **"the rendered-view hook as a no-op registration point" (brief) vs contract
   rule 4.** Registration is real and hooks fire after the committed write, with
   the failure discipline rule 4 names (logged, swallowed, never blocking).
   Nothing registers a hook in this slice, so it is a no-op in effect but not in
   code — 20 lines, and rule 4 is testable now rather than in the slice that
   writes `SELF.md`.
3. **"every table/index the contract names" (brief).** The contract's table list
   names ten tables and no indexes, but its performance envelope and its last
   conformance bullet both name FTS5. FTS5 is therefore built as `turns_fts`, an
   external-content FTS5 index over `turns.text` (so the text is stored once)
   maintained by three triggers, and the indexes the contract's own query shapes
   need are added: `turns(session_id, turn_seq)`, `turns(run_id)`, `turns(ts)`,
   `runs(run_id)`, `runs(session_id, ts)`, `tool_calls(run_id)`,
   `ledger(source, ts)`, `entities(kind)`.
4. **The 04:00 boundary "if the contract/rules put day boundaries in the store"
   (brief).** They do — contract rule 1 and `brain-core.md` §9 — so it is here:
   `Store.day_boundary()` writes a `state.day_boundary` row and a new
   `state.session_id`, keyed on `MAX(turns.id)` rather than a timestamp
   (`session.py:181`, "monotonic, unambiguous regardless of ms granularity"), and
   deletes nothing.

### Ambiguities in the contract, and how they were decided

Each of these is a place `store.md` does not say, and the code had to. They are
listed so the planning session can overrule any of them in the document.

1. **`PRAGMA locking_mode`.** The socket conformance bullet says to check it,
   but not what it should be. Decided **`normal`**: WAL needs normal locking for
   its shared-memory index, and `exclusive` would lock out even a read-only
   `sqlite3 hexapod.db` for debugging. The contract's actual requirement — one
   process with the file open for writing — is a property of the architecture
   (everyone else comes through the socket), and the test asserts it by scanning
   `/proc/<pid>/fd` for the database path while a second process is alive and
   mid-conversation with the socket: exactly one pid, the brain's.
2. **`set` replaces or merges.** Decided **merges**: `set` writes only the
   columns named in `value` and leaves the rest of the row. Rule 3 forces this —
   the console writing `{"value": 12}` to a knob has to be checked against the
   `min`/`max` already on the row, which a replacing `set` would have erased.
   `ts` is the row's creation time and never moves; `updated_at` and `writer` do.
3. **Who serialises the "(json)" columns.** Decided **the store, both
   directions**: pass the Python value to `set`/`append` and get the Python value
   back from `get`/`query`, for the six columns the contract annotates
   (`tool_calls.arguments`, `tool_calls.result`, `jobs.after_guards`,
   `knobs.choices`, `state.json`, `ledger.json`). A caller must not pass an
   already-serialised JSON string; it would be encoded twice.
4. **`Row`.** The contract types it and does not define it. Decided
   `Row = dict[str, Any]` — the brief says no ORM.
5. **`entities.pose`.** The contract writes it as one payload column whose
   sub-fields it then spells out. Flattened to `x`, `y`, `z`, `yaw`, `frame`
   columns, so `query`'s `where` can select on a pose field.
6. **Foreign keys.** `PRAGMA foreign_keys = ON`, but **no table declares one**.
   The append tables repeat their logical keys by design — `runs` holds one row
   per state transition of a `run_id`, so `run_id` is not unique and cannot be a
   parent key, and `embeddings.source_id` points into whichever table
   `source_table` names. The pragma is on so a constraint added by a later
   migration is enforced from its first row.
7. **How recall is expressed through `query`.** The four-method API has no other
   way to reach a MATCH, so: on a virtual table, the table's own name is a
   `where` key meaning MATCH (`where={"turns_fts": "kettle"}`), and on
   `embeddings` a vector on the `embedding` column is a k-nearest MATCH
   (`where={"embedding": vec}, limit=3`). Two vec0 facts leak through and are
   worth recording: it rejects `LIMIT` alongside `k`, so `limit` **is** the
   neighbour count; and it refuses a NULL text metadata column, so an append to
   `embeddings` requires `source_table` and `source_id` — which contract rule 6
   requires anyway, and the store raises the readable version of that refusal.
8. **`schema.sql` and numbered migrations, one copy of the SQL.** The contract
   puts the schema at `brain/store/schema.sql`; the brief wants numbered
   migrations. `migrations/0001_initial.sql` is a header plus one directive line,
   `-- include: schema.sql`, which is the only directive the migrator
   understands. Later migrations carry their own SQL and never touch
   `schema.sql`.
9. **What "a version it does not know" is read from.** Both markers: the newest
   row in `schema_migrations` and the `state.schema_version` row the contract
   names. Either one above the newest migration file this build carries raises
   `SchemaVersionError` before a statement runs.
10. **Boot reconcile is not the store's.** `brain-core.md` §1 has "non-terminal
    runs in the store become `error` at startup". That is the run engine's
    startup, not the store's, and it is deliberately not here; Part C owns it.

### The measurement: recall over 50,000 rows

`docs/contracts/store.md`, last conformance bullet: "Recall query over 50,000
synthetic embeddings plus FTS5 returns in under 0.4 s on the GX10 (recorded, not
asserted, on the Windows side)." Ran once on the box; not asserted anywhere.

```
uv run python bench/08/store_timing.py > bench/08/store-timing.txt
```

gx10-1, aarch64, kernel 6.17.0-1032-nvidia, Python 3.12.14, SQLite 3.53.1,
sqlite-vec 0.1.9, repo `c549be5`, 2026-09-06 03:25 UTC. The temp database sat on
`/dev/nvme0n1p2` (ext4) — the contract's NVMe. 50,000 `turns` rows and 50,000
384-float embeddings written through `Store.append` (9.5 s, 10,518 rows/s), 96.4
MB on disk with the FTS5 index. 50 trials, a fresh random probe vector and a
random FTS term each; the two legs are the ones `brain-core.md` §8 names.

| leg | p50 | p95 | max |
|---|---:|---:|---:|
| sqlite-vec top-3 | 21.35 ms | 22.06 ms | 24.21 ms |
| FTS5 top-2 | 10.04 ms | 10.14 ms | 10.35 ms |
| **both legs (recall)** | **31.41 ms** | **32.11 ms** | **34.56 ms** |

Against the 0.4 s budget on the voice path (`REWRITE-PLAN.md` 6.1): **8.0 % of
the budget used at p95, 368 ms of headroom**. Caveat worth carrying: this is an
idle box with no ambient load and with the embedding model absent — the vector
is handed in, not computed — so the recall module's own cost in a later slice is
not in this number.

### Test run

```
$ uv run pytest tests/contract/test_store.py
...........................................                              [100%]
43 passed in 0.46s

$ make lint
uv run ruff check .
All checks passed!
```

`make test` at the end of Part A passed across the whole tree -- this part's 43
plus whatever the other parts had landed by 03:29 UTC (122 tests at that moment,
14.6 s). The per-test verbose listing for Part A alone is
`bench/08/logs/pytest-store.txt`.

### Migration 0002

Added after Part A shipped, on the planning session's call (2026-09-06):
`brain/src/brain/store/migrations/0002_speaker_epoch_text.sql` makes
`turns.speaker_epoch` TEXT. It closes the Part C flag below (item 7) --
`speaker_epoch` is a string on both wire protocols and `str | None` in
`brain.turn.turns.Turn`, and only the column said INTEGER. The engine already
wrote the string form, so no engine code changed.

SQLite cannot ALTER a column's type, so the migration rebuilds `turns`: drop
the FTS5 index and its three triggers, create `turns_new` with the identical
definition but `speaker_epoch TEXT`, copy the rows with the epoch `CAST` to
TEXT, drop the old table, rename, recreate the three indexes, recreate
`turns_fts` and its triggers, and refill the index with
`INSERT INTO turns_fts (turns_fts) VALUES ('rebuild')`. The whole rebuild is
one `BEGIN`/`COMMIT` inside the file, because the migrator runs each file with
`executescript` on an autocommit connection and adds no transaction of its own.
`PRAGMA foreign_keys` is toggled off around it (SQLite's documented recipe; no
table here declares a foreign key, so nothing is actually detached) and
`legacy_alter_table` is on for the rename only, so SQLite does not re-parse
every view in the schema while `turns` momentarily does not exist -- which
would start failing the day `brain/store/views/` holds a view over `turns`.

The decision this forces, recorded because 0003 inherits it: `schema.sql` is
the **head** of the schema, not a frozen v1 snapshot. The contract puts "the
schema" at that path and 0001 includes it, so a table change lands in two
places -- `schema.sql`, so a fresh database is created with the new shape, and
a numbered migration, so an existing database converges on it. A fresh database
therefore runs 0002 against a `turns` that is already TEXT, and 0002 is written
to be correct there: the CAST changes nothing and the FTS rebuild reproduces
the same index. No version-detecting Python was added; the "one copy of the
SQL" property of the `-- include:` directive is unchanged. Version bookkeeping
needed no code either -- `migrate()` already writes both the `schema_migrations`
row and `state.schema_version`, which are now 2.

Four tests in `tests/contract/test_store.py`:
`test_migration_0002_a_fresh_database_declares_speaker_epoch_text`,
`test_migration_0002_converts_a_version_1_database_and_keeps_its_rows`,
`test_migration_0002_rebuilds_the_fts_index_over_the_new_turns_table`,
`test_migration_0002_a_string_speaker_epoch_round_trips_as_a_string`. The v1
fixture is built by the real migrator against a temporary migrations directory
holding only 0001 and a copy of `schema.sql` with `speaker_epoch` put back to
INTEGER, so what is migrated is a genuine v1 database rather than a hand-built
approximation of one.

```
$ uv run pytest tests/contract/test_store.py
...............................................                          [100%]
47 passed in 0.64s

$ make test
190 passed, 2 warnings in 15.66s

$ make lint
uv run ruff check .
All checks passed!
```

## Part B: the model gateway

`brain/src/brain/gateway/`, imported as `brain.gateway`. Specification:
`docs/contracts/model-gateway.md`, read in full; where the brief and the
contract differ the contract won and the difference is recorded below.
Wire shape from `bench/03/loadgen.py` (the request that ran against these
engines in task 03) and `bench/01/vllm/ladder.md` steps 6 and 7 (the
tool-call and vision response shapes).

### Modules

| file | lines | what |
|---|---|---|
| `brain/src/brain/gateway/__init__.py` | 76 | the public surface: `ModelGateway`, the request and delta types, the four error classes, the ledger sink |
| `brain/src/brain/gateway/gateway.py` | 496 | `ModelGateway`: one `httpx.AsyncClient` per tier, `stream_turn`, `complete`, `complete_json`, `health`, SSE parsing, tool-call assembly, deadline budget, error mapping |
| `brain/src/brain/gateway/types.py` | 221 | `TierConfig`/`GatewayConfig`, `TurnRequest`/`CompletionRequest`/`JsonRequest`, `TextDelta`/`ReasoningDelta`/`ToolCallDelta`/`UsageDelta`, `Usage`, `Completion`, the image counter |
| `brain/src/brain/gateway/ledger.py` | 117 | `LedgerRow`, the `LedgerSink` protocol, `InMemoryLedger`, `store_ledger_sink` |
| `brain/src/brain/gateway/errors.py` | 72 | `GatewayError` and the four contract classes, plus `ImageLimitExceeded` |
| **total, `brain/gateway/`** | **982** | |
| `tests/contract/test_model_gateway.py` | 1060 | 41 test functions, 65 cases, including `test_live_smoke` |
| `bench/08/cached-tokens-probe.py` | 48 | the `cached_tokens` probe recorded at the end of `bench/08/gateway-live.txt` |

Public API:

```python
class ModelGateway:
    def __init__(self, config: GatewayConfig | None = None, *,
                 ledger: LedgerSink | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None
    def client(self, tier: str) -> httpx.AsyncClient      # one pool per tier
    async def health(self, tier: str) -> bool
    async def aclose(self) -> None                        # also an async CM
    def stream_turn(self, req: TurnRequest) -> AsyncIterator[Delta]
    async def complete(self, req: CompletionRequest) -> Completion
    async def complete_json(self, req: JsonRequest) -> dict
```

Header arguments on all three requests, exactly the contract's table:
`tier`, `priority`, `deadline_s`, `prefix_id`, `thinking`, `tags`.
`Delta` is `TextDelta(text) | ReasoningDelta(text) |
ToolCallDelta(id, name, arguments_json) | UsageDelta(prompt_tokens,
cached_tokens, completion_tokens)`, each with the contract's `kind` string.

### Contract to test

Every sentence in the contract that says something testable, and the test
that holds it. `uv run pytest tests/contract/test_model_gateway.py`.

| contract | test |
|---|---|
| "every call carries `priority`" (conformance 1, invariant 2) | `test_every_call_forwards_priority` (3 methods x 3 priorities), `test_priority_is_forwarded_on_both_tiers` |
| "`thinking` maps to the template kwarg" (conformance 1) | `test_thinking_maps_to_chat_template_kwargs[False,True]`, `test_thinking_defaults_to_off` |
| "images are capped at four" / "rejects a fifth before sending" (conformance 1, Images) | `test_four_images_are_sent`, `test_a_fifth_image_is_rejected_before_sending` (all 3 methods; asserts the stub saw no request) |
| "yields text deltas in order" (conformance 2) | `test_stream_turn_yields_text_deltas_in_order` |
| "emits on every SSE chunk; it does not buffer to sentences" (`stream_turn`) | `test_stream_turn_emits_on_every_chunk_and_does_not_buffer` |
| "one assembled `tool_call`" (conformance 2, `tool_call` row) | `test_stream_turn_assembles_one_tool_call` (the ladder step 6 fragment shape) |
| "one final `usage` with `cached_tokens`", "exactly once, last", from `usage.prompt_tokens_details` | `test_stream_turn_yields_one_final_usage_with_cached_tokens`, `test_stream_turn_still_yields_usage_when_the_engine_sends_none` |
| "the server must run with `--enable-prompt-tokens-details` or `cached_tokens` is `None`" | `test_cached_tokens_is_none_without_prompt_tokens_details` |
| "`reasoning`: only when `thinking` is true; the reasoning parser's channel" | `test_stream_turn_yields_reasoning_deltas` |
| "a `deadline_s` of 0.05 against a slow stub raises `DeadlineExceeded` and the connection is closed" (conformance 3) | `test_a_deadline_of_0_05_raises_deadline_exceeded_and_closes_the_connection` (asserts the stub's stream was aborted, not completed), `test_complete_raises_deadline_exceeded` |
| "closing the iterator mid-stream closes the HTTP stream" (conformance 4, Cancellation) | `test_closing_the_iterator_mid_stream_closes_the_http_stream` (and the pool is reusable straight after) |
| "a refused connection raises `TierUnavailable` within `connect_timeout_s`" (conformance 5) | `test_a_refused_connection_raises_tier_unavailable_within_connect_timeout` (all 3 methods) |
| `EngineError`: "HTTP 4xx or 5xx with body" | `test_http_4xx_and_5xx_raise_engine_error_with_the_body` (400/404/500/503 x stream and complete) |
| `BadJson`: "raises `BadJson` with the raw text attached; it does not retry" | `test_complete_json_raises_bad_json_with_the_raw_text_and_does_not_retry` (asserts exactly one request), `test_complete_json_rejects_json_that_is_not_an_object` |
| "`complete` returns `Completion(text, usage, finish_reason)`" | `test_complete_returns_text_usage_and_finish_reason` |
| "`response_format` set to a JSON schema the caller supplies and the parsed object returned" | `test_complete_json_sends_the_schema_and_returns_the_parsed_object` |
| invariant 1, "never rewrites, reorders or truncates `messages`" | `test_messages_are_never_rewritten_reordered_or_truncated` |
| "`prefix_id` ... accounting only", "`tags` ... never sent to the engine" | `test_prefix_id_and_tags_are_never_sent_to_the_engine` |
| invariant 3, "one HTTP connection pool per tier; no request is ever sent to a tier other than the one named" | `test_one_pool_per_tier_and_no_request_reaches_the_other_tier`, `test_an_unknown_tier_is_refused` |
| invariant 5, "timeouts are the caller's deadline, never a library default" | `test_timeouts_are_the_callers_deadline_never_a_library_default`, `test_the_pools_own_timeout_has_no_read_default`, `test_a_slow_stream_with_no_deadline_is_not_cut_off` |
| Configuration: `base_url`, `served_model_name`, `api_key`, `health_path`, `connect_timeout_s`, "nothing else" | `test_configuration_comes_from_the_five_contract_names`, `test_an_api_key_is_sent_as_a_bearer_header`, `test_health_reports_the_tier`, `test_health_is_false_when_the_tier_is_refused` |
| "every call writes one `ledger` row with: tier, priority, prefix_id, deadline, TTFT, total time, prompt and cached and completion tokens, finish reason, error class if any, and the tags" | `test_a_streamed_call_writes_one_ledger_row_with_every_contract_field` (asserts the exact field set), `test_a_non_streaming_call_writes_one_ledger_row`, `test_a_failed_call_writes_a_ledger_row_naming_the_error_class`, `test_an_aborted_stream_still_writes_its_ledger_row`, `test_a_ledger_sink_that_raises_never_breaks_a_call`, `test_store_ledger_sink_appends_through_the_store_contract`, `test_the_ledger_row_is_written_by_the_time_the_usage_delta_arrives` |
| tiers a/b on 8000/8004, `tier-a`/`tier-b` (Tiers table) | `test_live_smoke` |

The stub is a real OpenAI-compatible server, not a mocked transport: two
FastAPI apps on uvicorn, on free ports, one per tier, each recording the
requests it saw and able to stall per chunk, return any status, or stream a
scripted SSE transcript. The gateway's job is httpx behaviour (streaming,
timeouts, aborts), and a mock transport would have tested the mock. The
abort tests assert on the server side: the stub counts a stream as
`aborted` when its generator is closed before `data: [DONE]`.

Versions: Python 3.12.14, httpx 0.28.1, fastapi 0.141.1, uvicorn 0.52.4,
pytest 9.1.1, pytest-asyncio 1.4.0, ruff 0.16.6, engines vLLM 0.28.0
(`system_fingerprint` `vllm-0.28.0-14e2c910`).

### Where the brief and the contract differ, and other decisions

1. **A fifth error class for the image cap.** The brief allows "error class
   or truncation per the contract"; the contract says the gateway "rejects a
   fifth before sending" and never truncates, but names no class for it (its
   four classes are all engine conditions). The gateway raises
   `ImageLimitExceeded`, a subclass of both `GatewayError` and `ValueError`,
   before any HTTP request is made. The contract's four classes are
   unchanged and are the only things raised for engine conditions.
2. **`temperature` on the requests.** Not in the contract's request tables.
   `docs/rules/brain-core.md` section 1 requires temperature 0 for the floor
   classifier ("temperature 0, max_tokens 24, thinking off, `priority: 1`"),
   so the three request types carry an optional `temperature` that is
   omitted from the body when `None`. Nothing else was added to the wire.
3. **`stream_turn` is an async generator**, so callers write
   `async for delta in gw.stream_turn(req)` and abort with
   `await stream.aclose()` -- there is no `await` on the call itself. The
   contract's `async def stream_turn(...) -> AsyncIterator[Delta]` is
   satisfied either way; the generator form is what makes "the caller closes
   the iterator; the gateway aborts the HTTP stream" a language feature
   rather than bookkeeping.
4. **`usage` is always emitted, exactly once, last** -- with `None` fields if
   the engine sent no usage block at all. The contract says "exactly once,
   last"; a consumer that waits for the usage delta must not hang because an
   engine dropped it.
5. **`reasoning` deltas are emitted whenever the channel appears**, not
   gated on `thinking`. The contract's "only when `thinking` is true"
   describes when the engine produces the channel (both units run
   `--reasoning-parser qwen3`); dropping content the engine sent would lose
   it silently.
6. **Ledger row: the contract's fields plus `ts`, `method` and
   `error_message`.** `ts` because the store contract requires a UTC ISO
   8601 `ts` on every row; `method` because TTFT means different things for
   `stream_turn` and `complete` and the yield rule is checked per method;
   `error_message` because "error class" alone cannot be read in the console.
   For `complete` and `complete_json`, `ttft_ms` is the time to the response
   body, which equals `total_ms` to within rounding -- there is no first
   token in a non-streamed call. A stream aborted by the caller records
   `error: "GeneratorExit"`, which is what `chat.abort` will look like in the
   ledger. The row is written when the last token is in hand, just before the
   `usage` delta is yielded, so a consumer that stops pulling at the usage
   delta (it knows the delta is last) still gets its row; the generator's
   `finally` covers the error and abort paths and never writes a second one.
7. **The ledger sink is a protocol, not the store.** Default sink is
   `InMemoryLedger`. `store_ledger_sink(store, writer=..., encode=json.dumps)`
   adapts any object with the store contract's
   `append(table, value, *, writer)`, writing `{"source": "model_gateway",
   "json": ...}` to the `ledger` table; pass `encode=None` if Part A's store
   serialises the column itself. There is no import of `brain.store`
   anywhere in `brain/gateway/`. A sink that raises is logged and never
   fails the model call.
8. **`health(tier)` exists but is not called before requests.** The contract
   lists `health_path` in the configuration and "health check failing" under
   `TierUnavailable` but names no method. Polling health on every call would
   double the round trips; the method is there for the run engine, the live
   test and the readiness barrier.
9. **JSON mode is `response_format: {"type": "json_schema", "json_schema":
   {"name", "schema", "strict": true}}`**, verified live against Tier B on
   vLLM 0.28.0 before it was written into the code (a `verdict`/`confidence`
   schema came back as clean JSON with `finish_reason: stop`). `guided_json`
   was not used: the contract says `response_format`.
10. **Configuration** takes the contract's five names per tier and nothing
    else, with defaults `http://127.0.0.1:8000` / `tier-a` and
    `http://127.0.0.1:8004` / `tier-b`, `health_path` `/health`,
    `connect_timeout_s` 2.0. `GatewayConfig.from_mapping` reads flat
    `gateway.tier_a.base_url` style names so the same reader serves the
    `knobs` table and the env file. A `base_url` that ends in `/v1` is
    accepted; the chat and health URLs are derived from the root.
11. **Test wiring added to shared files** (both minimal, both shared with the
    other parts of this task): `--live` in `tests/conftest.py`, and
    `asyncio_mode = "strict"` plus `asyncio_default_fixture_loop_scope =
    "function"` in the root `pyproject.toml`. The `live` marker was already
    registered there.

### The live smoke test

`test_live_smoke`, marked `live`. It runs when `--live` is given or when both
tiers answer `/health`, and skips otherwise. It streams one 20-token turn
(`max_tokens=20`, `temperature=0`, `priority=0`, thinking off, `deadline_s`
30) to each tier through the gateway and appends TTFT, total time, the
ledger's own `ttft_ms`/`total_ms` and the whole `usage` block to
`bench/08/gateway-live.txt`. Streaming rather than `complete`, because TTFT
is what the brief asks to record and a non-streamed call has none.

The test appends one block per run, so the file grows with every `make test`
on a box whose tiers are up. 11 runs were in `bench/08/gateway-live.txt` when
this was written, from 2026-09-06T03:21:02+0000 onward; the table below
summarises **those first 11 blocks only**. Tiers were the standing
`tier-a-vllm.service` on :8000 and `tier-b-vllm.service` on :8004, no other
load. (Since the task 08 review the test no longer appends: `bench/08/gateway-live.txt`
and `bench/08/context-align.txt` are frozen at their committed content — the smoke
blocks and the alignment record this file cites — and each later run writes its own
`gateway-live.txt` / `context-align.txt` under `bench/08/live/<UTC timestamp>/`.)

| tier | TTFT s min/med/max | total s min/med/max | prompt | cached | completion | finish |
|---|---|---|---|---|---|---|
| a (`tier-a`, :8000) | 0.115 / 0.117 / 0.260 | 0.841 / 0.846 / 0.988 | 38 | 0 | 9 | `stop` |
| b (`tier-b`, :8004) | 0.137 / 0.144 / 0.150 | 0.519 / 0.528 / 0.535 | 38 | 0 | 9 | `stop` |

First recorded run, 2026-09-06T03:21:02+0000: Tier A TTFT 0.260 s, total
0.988 s; Tier B TTFT 0.144 s, total 0.528 s. Both replies were sensible
one-liners ("Hello, I can see your text." / "Hello, and I see a user.") and
both stopped on their own at 9 completion tokens, under the 20-token cap.

`cached_tokens` is 0 in every smoke run because a 38-token prompt is too
short to fill the prefix blocks vLLM reports on. The plumbing is proved
separately by `bench/08/cached-tokens-probe.py`, recorded at the end of
`bench/08/gateway-live.txt`: the same 2,220-token prompt sent to Tier A
twice through the gateway gives `cached=0` then `cached=1568`, with TTFT
0.941 s then 0.371 s.

*(Reviewer, 2026-09-06 04:28Z, pre-commit: the file is append-only and now
holds **25 blocks**, the last written by the pre-commit live re-run recorded in
`bench/08/logs/review-live.txt`. Over all 25 the medians are unmoved — Tier A
TTFT 0.117 s, Tier B 0.140 s — but the maxima are not: Tier A TTFT 0.298 s and
total 1.453 s, Tier B TTFT 0.150 s and total 1.026 s, all from later blocks
taken while Part E's ambient load was on the box. The min/median/max in the
table are the first 11 blocks, as its sentence above now says; anyone
re-deriving from the raw file gets the 25-block figures instead. Every block
is `prompt 38 / cached 0 / completion 9 / finish stop` on both tiers.)*

These TTFT numbers are not comparable to task 03's 1.0 s interactive figure:
this is a 38-token prompt on an idle box, not a 16k aligned prefix under the
r6 ambient load. Part E is the comparable measurement.

### Test output

```
$ uv run pytest tests/contract/test_model_gateway.py
.................................................................        [100%]
65 passed in 13.81s
```

41 test functions, 65 cases, including `test_live_smoke` against the running
tiers. `uv run ruff check brain/src/brain/gateway tests/contract/test_model_gateway.py`
is clean.

## Part C: the run engine and the protocol server

Written by the Part C agent, 2026-09-06, 03:33–04:05 UTC. Code under
`brain/src/brain/turn/`, `brain/src/brain/body/`, `brain/src/brain/app.py` and
`brain/src/brain/__main__.py`; tests in `tests/contract/test_body_protocol_v1.py`
and `tests/rules/test_run_engine.py`; the manual end-to-end smoke and its
client in `bench/08/logs/partC-smoke.txt` and
`bench/08/logs/partC-smoke-client.py`. **No dependency was added**: `fastapi`,
`uvicorn[standard]`, `websockets`, `httpx` and `pydantic` were already in
`brain/pyproject.toml`, and `jsonschema` was already in the root dev group.
One line was added to `brain/pyproject.toml`: the `[project.scripts]` entry
`brain = "brain.app:main"`, which is what makes `uv run brain` work.

**The short version.** The run engine is the rules of `docs/rules/brain-core.md`
sections 1 and 5 with an injected clock; the protocol server is
`docs/contracts/body-protocol-v1.md` sections 1 to 4 on FastAPI's WebSocket
support. **64 tests pass** (31 contract, 33 rules), `make test` is 186 across
the repo, `make lint` is clean. The end-to-end smoke ran against the live
tiers on port 8090: one `chat.send`, one ack, three deltas, exactly one
terminal `run_state`, reply "Hey there!" from Tier A, and a second turn on
the same process at **TTFT 0.242 s with 14,112 of 14,449 prompt tokens
cached** — 337 uncached.

### Modules and line counts

`wc -l`, and the same files with blank lines, comments and docstrings removed,
the convention Parts A, B and D used.

| file | `wc -l` | code only | what |
|---|---:|---:|---|
| `brain/src/brain/turn/engine.py` | 794 | 522 | `RunEngine`: submit, abort, the emit chokepoint, the queue, the age cap, the watchdog, the store writes |
| `brain/src/brain/turn/clock.py` | 91 | 50 | `Clock`, `LoopClock`, `ManualClock` — the injected time |
| `brain/src/brain/turn/states.py` | 82 | 39 | `RunState`, `TERMINAL`, `Admission`, the priority table |
| `brain/src/brain/turn/turns.py` | 78 | 45 | `Turn` (submitted) and `Run` (live) |
| `brain/src/brain/turn/gate.py` | 74 | 26 | the `Gate` protocol, `AdmitEveryTurn`, `DropEveryTurn` |
| `brain/src/brain/turn/__init__.py` | 64 | 43 | the public names |
| **`brain/turn/` total** | **1,183** | **725** | |
| `brain/src/brain/body/server.py` | 274 | 188 | `/robot`, `/health`, auth, the converge push, the receive loop |
| `brain/src/brain/body/frames.py` | 222 | 128 | every contract frame built in one place, plus the schema validator |
| `brain/src/brain/body/hub.py` | 173 | 107 | bounded queues, the pump, the overflow rule |
| `brain/src/brain/body/__init__.py` | 59 | 41 | the public names |
| **`brain/body/` total** | **728** | **464** | |
| `brain/src/brain/app.py` | 399 | 305 | config, `Brain`, `main`, the startup and shutdown order |
| `brain/src/brain/__main__.py` | 10 | 5 | `python -m brain` |
| **Part C total** | **2,320** | **1,499** | |
| `tests/contract/test_body_protocol_v1.py` | 648 | 458 | 31 tests |
| `tests/rules/test_run_engine.py` | 663 | 451 | 33 tests |
| `bench/08/logs/partC-smoke-client.py` | 90 | — | the manual smoke client |
| `deploy/brain.service` | 192 | — | Part F |
| `deploy/brain.env.example` | 61 | — | Part F |

**All Python under `brain/`, excluding tests: 5,011 lines, 3,230 code, 30
files** (store 1,127 + gateway 982 + context 575 + this part 2,320, plus
`brain/__init__.py` 7). The brief's target was "under about 2,500 lines" for
the whole slice and it is twice that by `wc -l`; **the planning session
accepted the overrun** (see the Acceptance table, bullet 6, and follow-up 4).
Where the weight is, in
order: (1) rule and contract citations in comments and docstrings — 1,781 of
the 5,011 lines are neither code nor blank, and this repo's convention is that
the rule lives beside the code that implements it; (2) `engine.py` at 522 code
lines, which is the whole of brain-core sections 1 and 5 in one class; (3)
`app.py` at 305, which is process wiring rather than behaviour. The code-only
total, 3,230, is what a reader of the brief's number should compare against.

### The public API

```python
from brain.turn import RunEngine, Turn, RunState, Admission, ManualClock

engine = RunEngine(store=..., gateway=..., assembler=..., broadcast=hub.broadcast,
                   gate=None,        # default AdmitEveryTurn
                   clock=None,       # default LoopClock
                   tier="a", priority=0, max_tokens=512, deadline_s=None,
                   stall_timeout_s=120.0, queue_age_cap_s=30.0,
                   coalesce_max_chars=800, writer="brain.turn")

engine.reconcile_boot() -> list[str]                      # sync, at startup
await engine.submit(Turn(...))      -> (run_id | None, Admission)
await engine.abort(session_id, run_id=None, reason="user") -> bool
engine.on_robot_overflow(session_id, run_id=None)         # sync, from the hub
engine.overheard(Turn(...))         -> int | None         # stored, no run
engine.bind_speaker(session_id, speaker, label, confidence=1.0) -> Frame
engine.label_for(speaker)           -> str | None
engine.active_run_id(session_id);  engine.queued_run_id(session_id)
await engine.aclose()
```

```python
from brain.body import Hub, ConvergeState, build_app, frames

hub  = Hub(on_robot_overflow=engine.on_robot_overflow,
           robot_queue_max=256, web_queue_max=512)
app  = build_app(engine=..., hub=..., converge=ConvergeState(store),
                 token=None, debug_frames=False,
                 default_session_id="reachy", health=..., lifespan=...)
```

`frames.py` has one builder per outbound frame the contract lists and
deliberately none for `inner_voice` or `iv_proposal`; `validate_out` /
`validate_in` / `schema_available` are the boundary check.

### The three ack shapes and the terminal chokepoint

Every frame of a run leaves through `RunEngine._emit`, which carries the
generation guard: a frame is dropped when the run's generation is not the
session's or the run is already terminal, and the terminal `run_state` is the
one exception, because H4 makes it delivery-guaranteed (`hub.py:102-104`);
`_finalize` is the only caller of that exception and is idempotent through
`run.finalized`, so "exactly one terminal per run" is a property of the code
shape rather than of a check. The four ack shapes are all real and all tested:
an **admitted** turn is acked from `_drive` after its user row is persisted and
before any delta; a **gate-dropped** turn gets a `user_message_ack` with
`run_id: null`, no run, nothing persisted and no terminal; a **coalesced**
turn keeps only the incoming `client_msg_id`, so the earlier queued send is
never acked and the Pi times it out; and a queued turn the **30 s age cap**
drops gets a `run_state aborted` with reason `queue-age-cap` and no ack at
all, which is the first and only frame carrying that run id.

### Contract and rules, to test

Each row names the source line the rule came from and the test that holds it.
`C` = `tests/contract/test_body_protocol_v1.py`, `R` =
`tests/rules/test_run_engine.py`.

| rule | source | test |
|---|---|---|
| endpoint `/robot`, one JSON object per message | contract 1 | C, every socket test |
| session from `?session=`, default `reachy` | `app.py:33,346` | C `test_the_session_default_is_reachy`, `test_a_named_session_is_honoured` |
| auth: `?token=` or bearer; unauthorized = accept then close 4401, no frame | `app.py:197-201,342-345` | C `test_an_unauthorized_socket_is_closed_with_4401_and_no_frame`, `test_the_pi_may_authorize_with_a_bearer_header` |
| converge push order `mood`, `mute`, `beeps`, `rest`, before anything else | `app.py:349-373`, `test_ws.py:51-55` | C `test_converge_push_order_is_mood_mute_beeps_rest`, `test_converge_push_is_mute_and_beeps_on_an_empty_store` |
| `mood` only if enabled and younger than 35 min | `prosody.py:29,51-55` | C `test_a_stale_mood_file_is_not_pushed`, `test_mood_push_can_be_disabled` |
| `rest` on connect carries `event: null` | `rest.py:226-233` | C `test_converge_push_order_...` |
| disconnect unregisters and cancels the pump | `app.py:428-433` | C `test_disconnect_unregisters_the_client` |
| `chat.send` reply order: ack, message, deltas, one terminal | `engine.py:1029-1040`, invariant 6 | C `test_chat_send_produces_ack_message_deltas_and_one_terminal`, R `test_frame_order_is_ack_then_message_then_deltas_then_terminal` |
| `user_message` only when the text is non-empty | contract 4.2 | C `test_an_empty_send_still_acks_but_sends_no_user_message`, R `test_no_user_message_frame_when_the_text_is_empty` |
| `assistant_delta` is incremental, `seq` from 0, +1 | invariant 3 | R `test_deltas_are_incremental_and_seq_starts_at_zero` |
| a `silent` run has zero deltas | invariant 4 | C `test_a_silent_run_emits_no_deltas`, R `test_state_machine_terminals` |
| wire states are only the four terminals | invariant 2 | R `test_wire_states_are_only_the_four_terminals`, C `test_the_schema_rejects_a_malformed_frame` |
| exactly one terminal per run | invariant 1, `engine.py:1430-1434` | R `test_state_machine_terminals`, `test_abort_twice_still_produces_one_terminal` |
| gate-dropped: null-run ack only, nothing persisted | `app.py:397-407`, `engine.py:239` | C `test_a_gate_dropped_send_gets_a_null_run_ack_and_nothing_else`, R `test_ack_shape_gate_dropped_...` |
| `chat.abort` is authoritative; no delta after the terminal | invariant 5, `engine.py:1367-1383` | C `test_chat_abort_ends_the_run_with_one_terminal`, R `test_abort_is_authoritative_and_no_delta_follows_the_terminal`, `test_the_emit_chokepoint_drops_stale_and_terminal_deltas` |
| abort with no run id takes the active run; default reason `user` | `app.py:420-425,1607-1609` | C `test_chat_abort_without_a_run_id_takes_the_active_run` |
| abort of a foreign run id is a silent no-op | `engine.py:1367-1373` | R `test_abort_of_an_unknown_run_id_is_a_silent_no_op` |
| no assistant row on a `superseded-merge` abort | `engine.py:1471-1477` | R `test_abort_is_authoritative_...` |
| `chat.overheard`: stored, no run, no ack, no frame; whitespace discarded | contract 3.3, `engine.py:1412-1413` | C `test_chat_overheard_is_stored_and_answers_nothing`, R `test_overheard_is_stored_with_no_run_and_no_frame` |
| `chat.bind`: persist then broadcast `speaker_relabel`; empty fields ignored; bad confidence becomes 1.0 | `app.py:409-418`, `engine.py:1534-1558` | C `test_chat_bind_persists_and_answers_speaker_relabel`, `test_chat_bind_with_an_empty_field_is_ignored`, `test_chat_bind_coerces_an_unparseable_confidence_to_one`, R `test_bind_persists_and_broadcasts_speaker_relabel` |
| bound label reaches `user_message.label` | `engine.py:981`, `session.py:305-308` | R `test_a_bound_label_reaches_the_user_message_frame` |
| unknown type and unknown fields are ignored | invariant 12 | C `test_an_unknown_inbound_type_is_ignored`, `test_unknown_fields_on_a_known_frame_are_ignored` |
| depth-1 queue, single flight | `engine.py:14-15,321-328,740-747` | R `test_queue_is_depth_one_and_promotes_after_the_terminal` |
| priority < 100 colliding with a run is BUSY | `engine.py:748` | R `test_a_low_priority_turn_colliding_with_a_run_is_busy` |
| coalesce: `" / "`, capped, incoming ids win | `engine.py:390-407` | R `test_ack_shape_coalesce_loses_the_earlier_correlation_id`, `test_coalesced_text_is_capped` |
| 30 s age cap at promotion and at coalesce eligibility | `engine.py:41,741,1521` | R `test_ack_shape_age_capped_queue_gets_a_terminal_and_no_ack`, `test_a_stale_queued_turn_is_dropped_when_a_newer_one_arrives` |
| 120 s inactivity watchdog, terminal `aborted`, reason `stall-timeout` | 6.1 as corrected over D6 | R `test_watchdog_aborts_after_120s_of_provider_silence`, `test_watchdog_is_reset_by_every_provider_event` |
| robot overflow: drop, latch once per run, abort `robot-overflow` | `hub.py:114-134`, `engine.py:1385-1389` | C `test_overflow_drops_the_frame_aborts_the_run_and_latches_once`, `test_the_latch_resets_at_the_start_of_each_run`, R `test_robot_overflow_aborts_the_run` |
| a terminal frame evicts older frames and always lands | `hub.py:25-33,115-118` | C `test_a_terminal_frame_evicts_older_frames_and_always_lands` |
| web overflow is drop-and-count | `hub.py:21,119` | C `test_a_web_client_overflow_is_drop_and_count_only` |
| broadcast reaches every client of the session | `hub.py:98-127`, invariant 11 | C `test_broadcast_reaches_every_client_of_the_session` |
| `inner_voice` / `iv_proposal` never on `/robot` | contract 4.13, `hub.py:85-96` | C `test_a_web_only_frame_never_reaches_the_robot_socket`, `test_the_module_builds_no_web_only_frame` |
| persist before ack; assistant row before the terminal | `engine.py:1002,1430-1508` | R `test_store_writes_land_in_the_order_the_rules_name` |
| `runs` rows carry `prompt_tokens` / `cached_tokens` from `usage` | Part D.4, store contract | R `test_runs_rows_carry_the_usage_the_gateway_reported` |
| `turns` rows: user then assistant | store contract | R `test_turns_rows_are_the_user_then_the_assistant` |
| boot reconcile: non-terminal runs become `error` | `session.py:439-446` | R `test_boot_reconcile_closes_non_terminal_runs` |
| `tool_call.args` is a one-line preview string, not JSON | `engine.py:1697-1706` | R `test_a_tool_call_delta_becomes_the_contract_frame` |
| every emitted frame validates against the schema | Part C brief | C, `check()` on every frame plus `debug_frames=True` in the server |
| every outbound builder is emitter-complete | schema `x-emitter-required` | C `test_every_builder_emits_a_schema_valid_frame` |

### Where the brief and the contract differ, and what won

1. **The 120 s watchdog is an inactivity timer, not a wall-clock cap.** The
   extraction's D6 says the RRRobot watchdog is one `sleep(120)` from launch
   that "kills any tool-heavy turn over two minutes"; REWRITE-PLAN 6.1 as
   corrected says "The rewrite makes it an inactivity timer, 120 s since the
   last provider event". The plan won, which is what the brief asked for. The
   timer is re-armed on **every** delta the gateway yields, including the
   `usage` delta; `test_watchdog_is_reset_by_every_provider_event` is the
   proof that a slow turn survives.
2. **`silent` is defined on the delta count, not on the text.** The contract's
   invariant 4 is "A `silent` run has zero deltas". The structural-silence
   classifier that decides it in RRRobot (`STAY_SILENT`, the head-hold) is
   explicitly a later slice, so the rule is kept by construction instead: a
   run terminates `SILENT` if and only if `run.seq == 0` — nothing was
   emitted. That is the same test `engine.py:1292-1301` applies (`seq == 0`
   and still classifying), minus the classifier. A run that emitted anything
   can never end `silent`, which is exactly what the invariant promises the
   body.
3. **The abort order swaps steps 2 and 3, for a language reason.** The rule
   is bump the generation, close the provider stream, cancel the consumer
   (`engine.py:1367-1383`). In Python, `aclose()` on an async generator that
   another task is currently suspended inside raises `RuntimeError: aclose():
   asynchronous generator is already running`, and the consumer here always
   is. So: bump the generation (the guard is armed first, unchanged), cancel
   the consumer — which throws `CancelledError` in at the generator's own
   await, runs the gateway's `finally`, and aborts the HTTP stream, the
   contract's "the caller closes the iterator; the gateway aborts the HTTP
   stream" — then `aclose()` on the stopped generator to make the close
   unconditional, then finalize. Behaviour is the rule's; only the order of
   two lines differs, and it is commented at the call site.
4. **A stale queued turn is dropped when a newer one arrives, not only at
   promotion.** The contract documents the age cap at promotion
   (`engine.py:1521`) and at coalesce eligibility (`engine.py:741`), but not
   what happens to a queued turn older than 30 s when a new turn arrives —
   the code cannot coalesce into it. It is dropped here with the same
   `queue-age-cap` terminal promotion would have sent, and the new turn takes
   the slot, so a turn the user has long since talked past never delays a
   fresh one. Recorded as a decision, not a reading.
5. **Inbound frames that fail the schema are logged, not refused.** In debug
   mode the boundary validates both directions. An **outbound** frame that
   fails raises — that is the brain's bug and the test suite must see it. An
   **inbound** one only logs, because the contract's rule for a malformed
   inbound frame is "ignore, no reply" (invariant 12; `app.py:412-413` drops
   a `chat.bind` with an empty field, which is a frame the schema itself
   rejects). Debug mode must not change what the socket does.
6. **`BRAIN_PORT` defaults to 18792, not 8080.** The brief offered "per the
   contract or 8080"; the contract has a port — the Pi's `REACHYD_URL`
   default is `ws://localhost:18792/robot` (`config.py:100-103`) — so the
   contract won. Note that `bench/08/conformance_client.py` defaults to
   18800 and `bench/08/run_part_e.sh` takes the port as an argument, so
   Part E names the port explicitly either way.
7. **`turns.speaker_epoch` was declared `INTEGER` in `schema.sql` but the
   protocol's `speaker_epoch` is a string** (`"aosc-7f3a"`,
   contract 3.1). SQLite's type affinity stores the string unchanged, and the
   value round-trips, so nothing was changed in Part A's schema at the time;
   resolved by migration 0002 (planning session's call, 2026-09-06) -- the
   column is TEXT, see Part A's `### Migration 0002`.
8. **`user_message.seq` is the per-session `turn_seq`, not the row id.** The
   contract calls it "store sequence of the user row" (`engine.py:1009-1028`).
   Both are monotonic; `turn_seq` is the one that is per-session and is
   already the column the store contract names, and it is the same number
   `speaker_relabel.seq_floor` uses ("first store seq this binding applies
   to"), so the two frames agree.
9. **`runs` gets three rows per run, not one.** `schema.sql` says "one row per
   state transition of a `run_id` ... the current state of a run is its newest
   row", so a run writes `PENDING` at drive start, `STREAMING` at the first
   text delta, and the terminal row with `ttft_ms`, `total_ms` and the whole
   `usage` block. An age-capped queued turn writes the `PENDING`/`ABORTED`
   pair the rules name (`start_run` + `end_run`), which is what makes boot
   reconcile able to see it.
10. **`tool_call` frames are emitted but no tool loop runs.** The brief's
    scope has no tools. A `ToolCallDelta` from the gateway becomes the
    contract's `tool_call` frame (4.4, with the `k=v` preview cut at 80) so
    the body sees what the model asked for; nothing executes it and no
    `tool_calls` row is written. That is the seam the tool slice attaches to.
11. **The store socket is skipped, not fatal, when `/run/hexapod` is
    missing.** Perception is the only planned client and it is a later slice;
    a brain that cannot open the socket logs a warning and serves the robot.
12. **Reasoning deltas are dropped at the engine, not at the gateway.** Part
    B decided the gateway emits `reasoning` whenever the channel appears. The
    engine ignores them: "reasoning never reaches TTS" (`docs/rules/brain-core.md`,
    web-only frames). The web-only `inner_voice` frame that would carry them
    is a later slice.

### Ambiguities in the contract, and how they were decided

* **Ambiguity 2, "a queued or coalesced `chat.send` can go un-acked."**
  Carried exactly: the age-capped queued turn gets a terminal with no ack, and
  a coalesce keeps only the incoming `client_msg_id`. Both are asserted rather
  than fixed, because the Pi's 30 s ack timeout is what covers them.
* **Ambiguity 3, "`chat.abort` cannot cancel a queued run."** Carried: `abort`
  acts on the active run only, so an abort naming a queued run id returns
  `False`, sends nothing, and that turn still runs when it is promoted.
* **Ambiguity 6, "session ids other than `reachy` are only partly
  supported."** The socket honours `?session=` and every turn frame follows
  the socket's session properly here — the hard-wiring the ambiguity describes
  was in RRRobot's `rest`, `mood`, `mute` and `beeps` producers, none of which
  exist yet in this slice. The hard-wired default `reachy` is carried, and the
  note is carried with it in `server.py`'s docstring: when those producers
  land they must take the session, not assume it.
* **Ambiguity 4, "malformed inbound JSON closes the connection."** Left as the
  contract found it: `receive_json` raising propagates out of the handler and
  Starlette picks the close code. Not asserted, because the contract does not
  fix the code.
* **Ambiguity 10, "the queued-turn `run_id` is minted before any frame
  mentions it."** Carried, and it is why a promoted turn keeps the id it was
  given when it was queued: a body that saw that id in a `queue-age-cap`
  terminal and a body that sees it in an ack are looking at the same run.
* **Ambiguity 1, `session_reset` on the 04:00 boundary.** Untouched in this
  slice: the frame and its builder exist, nothing sends it, and the 04:00
  scheduler is a later slice.

### Framework versions

FastAPI **0.141.1** with its WebSocket support, on Starlette **1.6.0**,
served by uvicorn **0.52.4** with `ws="auto"` over websockets **17.1**
(`ws="websockets"` is deprecated in this uvicorn and would repoint at
`websockets-sansio`; `auto` is what the code passes). httpx **0.28.1**,
pydantic **2.13.5**, Python **3.12.14**. Tests: pytest **9.1.1**,
pytest-asyncio **1.4.0** in strict mode, jsonschema **4.26.0**, anyio
**4.15.1** (Starlette's `TestClient` portal), ruff **0.16.6**. Engines: vLLM
0.28.0 on :8000 and :8004, unchanged and not restarted.

The choice the brief asked to record: **FastAPI**, because "the console API in
a later slice needs the same server", and because the contract's extraction is
itself written against a FastAPI `@app.websocket("/robot")` handler, so the
lifecycle — accept, then close with 4401; `receive_json`; `WebSocketDisconnect`
— maps one to one. Starlette's `TestClient` is what lets the contract tests
drive a real socket in-process with no port.

### The manual end-to-end smoke

Full transcript in `bench/08/logs/partC-smoke.txt`; client in
`bench/08/logs/partC-smoke-client.py`. Run on a free port so nothing collided
with the standing services, against the live `tier-a-vllm.service` (:8000) and
`tier-b-vllm.service` (:8004), which were **not restarted**, with a scratch
store outside the repo:

```
BRAIN_STORE_PATH=<scratch>/hexapod.db BRAIN_STORE_SOCKET= \
  uv run brain --port 8090 --prompts prompts --env-file /dev/null
uv run python bench/08/logs/partC-smoke-client.py --port 8090
```

Startup, 2026-09-06 03:49:58Z:

```
store: <scratch>/hexapod.db (schema version 1)
context: aligning the stable prefix (11344 tokens by word budget)
prefix alignment: 13137 -> 14400 tokens, 1229 filler words, 4 token counts
context: prefix aligned 13137 -> 14400 tokens (+1263 padding, 9 block(s))
boot reconcile: 0 non-terminal run(s) closed as error
brain: serving /robot on ws://127.0.0.1:8090/robot
```

`GET /health`:

```json
{"status":"ok","version":"0.0.0","session_id":"reachy","store":"<scratch>/hexapod.db",
 "schema_version":1,"prefix_tokens":14400,"store_socket":null}
```

Turn 1 (cold prefix):

```
  + 0.000s  converge  {"type": "mute", "muted": false}
  + 0.000s  converge  {"type": "beeps", "enabled": true}
  + 0.000s  ->        {"type": "chat.send", "text": "hello reachy, say hello back in one short sentence", ...}
  + 0.009s  <-        {"type": "user_message_ack", "client_msg_id": "1553...5f5a", "run_id": "r1469f7f1ed4f"}
  + 0.009s  <-        {"type": "user_message", "run_id": "r1469f7f1ed4f", "text": "hello reachy, ...", "seq": 1, "via": "voice", "trigger": "voice", ...}
  + 6.349s  <-        {"type": "assistant_delta", "run_id": "r1469f7f1ed4f", "seq": 0, "text": "Hey"}   [TTFT]
  + 6.624s  <-        {"type": "run_state", "run_id": "r1469f7f1ed4f", "state": "final", "reason": ""}
deltas 3, terminal frames 1, TTFT 6.349 s, total 6.624 s, reply 'Hey there!'
```

Turn 2, same process, a second connection (the prefix is now in Tier A's
cache):

```
  + 0.002s  <-  user_message_ack   run_id rd403be43ac87
  + 0.242s  <-  assistant_delta    seq 0   [TTFT]
  + 1.356s  <-  run_state final
deltas 12, terminal frames 1, TTFT 0.242 s, total 1.356 s,
reply '[EMOTION:happy] Two plus two is four.'
```

The rows the brain wrote, read back from the scratch store:

| run_id | states | ttft_ms | total_ms | prompt | cached | completion | uncached |
|---|---|---:|---:|---:|---:|---:|---:|
| `r1469f7f1ed4f` | PENDING, STREAMING, FINAL | 6347 | 6622 | 14,450 | 0 | 4 | 14,450 |
| `rd403be43ac87` | PENDING, STREAMING, FINAL | 240 | 1354 | 14,449 | 14,112 | 13 | **337** |

`turns` holds the four rows in order (user, assistant, user, assistant) with
`turn_seq` 1 to 4, `source` `voice` on the user rows, and the `run_id` on all
four. `ledger` holds one `model_gateway` row per call, written by Part B's
sink into Part A's table.

Two things this measures beyond "it runs". The **alignment lever works
end to end**: 14,400 tokens of stable prefix, 14,112 of them cached on the
second turn, 337 uncached — against task 03's r8 reference of 898 uncached
under the r6 ambient load, on an idle box with no ambient load and no history
in the tail. And **TTFT tracks the uncached count** the way task 03 priced it
(~1 ms per uncached token): 6.35 s at 14,450 uncached, 0.24 s at 337. Part E
is the measurement under load; this is the smoke test.

Shutdown: `SIGTERM`, and the teardown runs inside uvicorn's ASGI lifespan
shutdown ("brain stopped" between "Waiting for application shutdown" and
"Application shutdown complete"). That placement is not cosmetic — uvicorn's
`capture_signals` re-raises the signal it caught once `serve()` returns, so a
`finally` after `serve()` is never reached on a SIGTERM, which is exactly how
`systemctl stop` ends the process. The brain was stopped and port 8090 is
free; the tiers were left running and untouched.

### Test run

```
$ uv run pytest tests/contract/test_body_protocol_v1.py tests/rules/test_run_engine.py
64 passed, 2 warnings in 0.65s
```

31 contract tests (29 functions, `test_body_protocol_v1.py`) and 33 rules
tests (29 functions parametrised over the 4-case state-machine table,
`test_run_engine.py`). The two warnings are Starlette's own deprecations
(`httpx` with `TestClient`, and `anyio.abc.BlockingPortal`), not this code's.

Whole repo, `make test`:

```
$ make test
/home/ryan/.local/bin/uv run pytest
........................................................................ [ 38%]
........................................................................ [ 77%]
..........................................                               [100%]
186 passed, 2 warnings in 15.14s
```

186 = 122 before this part (store 43, gateway 65, context 10, import smoke 4)
plus this part's 64. `make lint` is clean across the repo:

```
$ make lint
/home/ryan/.local/bin/uv run ruff check .
All checks passed!
```

### Not done in this part

The three real gates (the stub admits everything and the seam is a `Gate`
protocol), the tool loop, structural silence and the head-hold classify,
`supersedes_run_id` merge-in-place (the field is carried on `Turn` and
persisted with the turn, but `revise_user_turn` is a later slice), preemption
of a lower-priority autonomous run (the `PREEMPT` admission exists in the enum
and nothing produces it, because nothing autonomous runs yet), the `mood`,
`rest`, `session_reset` and `wake` producers (their builders and their
converge-time reads exist; nothing changes the state they read), the web
client kind end to end (the hub carries it, no console API connects yet), and
the 04:00 boundary job. Each has a seam or a builder waiting for it.

## Part D: context assembly

Done, on the box, 2026-09-06. The prefix aligns to 14,400 tokens against the
running Tier A, the same block boundary task 03 measured, and the ten context
tests pass.

### The modules

`brain/src/brain/context/`, all new. "code" is lines that are neither blank,
nor a comment, nor a docstring; the gap is the rule citations, which this repo
keeps next to the code that implements them.

| module | lines | code | what |
|---|---|---|---|
| `__init__.py` | 58 | 44 | the public names |
| `bootstrap.py` | 74 | 40 | `ORDER`, `load_bootstrap`, `render_bootstrap` — the static files |
| `blocks.py` | 118 | 55 | `render_now`, `TailBlock`, `fit_tail`, `render_tail`, `approx_tokens` — the volatile tail and its 500-token budget |
| `align.py` | 119 | 65 | `align_filler`, `PrefixAligner`, `AlignedPrefix`, `AlignmentError` — the 1,600-token padding |
| `tokenizer.py` | 47 | 23 | `tier_a_counter` — Tier A's `/tokenize` as a `TokenCounter` |
| `assembly.py` | 159 | 100 | `ContextAssembler`, `AssembledContext`, `TurnUsage` |
| **total** | **575** | **327** | |

Test: `tests/rules/test_context.py`, 229 lines, 10 tests.

The public API, in one paragraph. `ContextAssembler(prompts_root, tz=…,
block=1600, tail_budget=500, count_tokens=…, clock=…)` loads the bootstrap
files at construction; `.align(count_tokens)` runs once at startup and returns
an `AlignedPrefix(text, tokens_before, tokens_after, filler_words, calls,
note)`; `.build(user_text, prelude=…, recall=…, speaker=…, now=…)` returns an
`AssembledContext(messages, prefix_tokens, tail_tokens, slots, truncated)`
whose `messages` is the two-message list the gateway takes. `TurnUsage`
(`prompt_tokens`, `cached_tokens`, `completion_tokens`, `.uncached_tokens`,
`.from_usage(usage)`) is where the gateway's `usage` block lands on its way to
the store's `runs` row; Part C wires it. Every tokenizer is injected: the
default is the word budget, `tier_a_counter(base_url, model)` is the real one.

### The shape it builds

```
system:  ## AGENTS.md … ## SOUL.md … ## TOOLS.md … ## IDENTITY.md … ## USER.md
         ## Block alignment filler            <- padding to the block boundary
user:    [prelude slot: empty this slice]
         ## Now
         Sunday, September 6, 2026 · 8:04 AM PDT
         [recall slot: empty this slice]
         <the user's text>                    <- always last
```

Two messages, not one: the system message is byte-identical on every turn, so
it is what the engine's prefix cache holds, and it is the thing the aligner
counts. The four tail slots exist on every turn whether or not they have
content, so the slice that fills the prelude or recall moves nothing.

### `prompts/`

`prompts/PROVENANCE.md` carries this table with the copy commands and the
`/tokenize` command line. Token counts are Tier A's own, prompt form
(`unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9`, vLLM 0.28.0, `tier-a` on
`127.0.0.1:8000`), 2026-09-06.

| file | origin | bytes | sha256 (first 16) | tokens |
|---|---|---|---|---|
| `AGENTS.md` | RRRobot `fae7481:workspace-engines/AGENTS.md` | 26,033 | `82f9aca3bacdc88a` | 6,729 |
| `TOOLS.md` | RRRobot `fae7481:workspace-engines/TOOLS.md` | 8,854 | `f708edaf49c84f9b` | 2,366 |
| `SOUL.md` | **placeholder** (~2k asked, 2,042 measured) | 9,313 | `5fc6029959ea3d09` | 2,042 |
| `IDENTITY.md` | **placeholder** (~1k asked, 981 measured) | 4,525 | `bde20ef6c1272579` | 981 |
| `USER.md` | **placeholder** (~1k asked, 991 measured) | 4,561 | `847480bd8011fa92` | 991 |

The two copied files came from the RRRobot working tree on this box at commit
`fae7481275763f2ffae539c102a673cd87da54fb` ("remove headpet", 2026-07-10),
by `git show`, so they are byte-identical to that commit.

The three placeholders invent no persona. Each opens with the banner

```
<!-- PLACEHOLDER: Ryan's real file from ~/.local/share/reachyd/workspace/ replaces this; do not treat the content as the robot's persona -->
```

and every paragraph under every heading says, in its own words, that it is
filler. The headings are real: `SOUL.md` carries the dual-marker structure
RRRobot's `docs/personality-architecture.md` §3.11 documents (a human-owned
`<!-- soul:safety-floor -->`, a robot-authored block of four sections, then
Core truths / Boundaries / Vibe), `USER.md` the sections `AGENTS.md` line 20
implies ("slow-changing identity facts (name, pronouns, tz, durable
preferences)"). When Ryan's files land they are dropped in over these three and
the aligner re-pads at the next start; the tests assert the boundary, not the
count, so nothing needs editing.

### The alignment, measured

`bench/08/context-align.txt`, written by the `live` test against the running
Tier A at 03:18:43Z on 2026-09-06. The count form is the messages form —
`add_generation_prompt` false, `add_special_tokens` false,
`chat_template_kwargs {enable_thinking: false}` — exactly
`bench/03/loadgen.py:align_prefix`, because `bench/03/logs/preconditions.md`
step 4 measured that the prompt and messages forms count different things
(2 versus 54 tokens for "hello world") and "whichever form the load generator
uses to build the request is the form it must use to count".

| | this brain | task 03 r4/r5/r6 |
|---|---|---|
| prefix tokens before | **13,137** | 13,630 |
| prefix tokens after | **14,400** (9 × 1,600) | 14,400 (9 × 1,600) |
| padding | **1,263 tokens, 1,229 filler words** | 770 tokens, 736 filler words |
| `/tokenize` calls | 4 | 4 |
| form | messages | messages |

The two prefixes land on the same boundary from 493 tokens apart, which is a
coincidence of size and not a result: task 03's prefix was synthetic filler
built to a 16,000-token nominal budget, this one is five real markdown files.
What carries over is the boundary and the lever behind it — at 14,400 the whole
prefix is nine whole attention blocks, which is what moved `cached_tokens` p50
from 11,200 to 12,800 in task 03 (Part B) and, with decision 16's speculator-free
Tier A, left r8 at 898 uncached tokens and 1.0 s TTFT. Whether this brain's
turn reproduces that is Part E's measurement, not this part's.

The five files sum to 13,109 tokens counted individually in the prompt form;
assembled with their `## NAME.md` headers and counted in the messages form the
prefix is 13,137. The 28-token difference is the headers, the joins and the
chat template.

### Differences from the brief, and what the rules said

The brief and `docs/rules/brain-core.md` section 8 agree on the order. Seven
places where the rules, the plan or the measurement decided something the
brief did not spell out; the contract and the rules win, per the brief's own
opening.

1. **The bootstrap order is the full eight names, not five.** The rules give
   `AGENTS, SOUL, TOOLS, IDENTITY, USER, HEARTBEAT, BOOTSTRAP, MEMORY`
   (`bootstrap.py:16`, port note "verbatim order"); the brief names the five
   that exist. `ORDER` carries all eight and the loader takes the files that
   are there, so the result today is the brief's five and a `MEMORY.md`
   dropped into `prompts/` later needs no code change. The per-session-type
   filter (`main` / `cron` / `subagent`) is carried with it; only `main` is
   used this slice.
2. **The OpenClaw wrapper is dropped, the per-file header is kept.** The rules'
   wrapper row (`# Project Context` then `## NAME.md`) has port note "drop".
   The `# Project Context` preamble is gone; the `## NAME.md` header stays, so
   a file's text is still attributable inside the prompt. A partial drop, and
   recorded as one.
3. **The 150,000-char bootstrap cap is a runaway guard, not the budget.** The
   rules' cap row has port note "re-derive: the plan budgets the prefix in
   tokens to a 1,600-token block boundary". `MAX_TOTAL_CHARS` is kept at
   150,000 so a runaway file cannot silently eat the context window, but
   nothing in this slice comes near it and the operative budget is the block
   alignment.
4. **The prelude slot is in the volatile tail, not the stable prefix, and that
   is a problem the next slice inherits.** The brief puts the prelude after the
   static files; the rules put it first in the *dynamic* prefix
   (`builder.py:22-31`) and fire it on the first turn of a session only
   (`engine.py:328`, "prepend the daily prelude to the FIRST turn only"). A
   first-turn-only block is by definition not stable, so it cannot sit inside
   the cached prefix, and it therefore spends the same 500-token tail budget as
   the clock and the user's text. The rules' prelude caps are 1,200 chars per
   file and 2,800 total (`daily_memory.py:12-26`), i.e. roughly 700 tokens —
   more than the whole tail budget by itself. This slice's slot is empty so
   nothing is forced, but the slice that fills it has to choose: re-derive the
   prelude caps in tokens to fit inside 500 with the clock and the user text,
   or spend the first turn of each session over budget deliberately. The same
   tension the extraction records as D13 for the `Self` block.
5. **Tail truncation: oldest first among the droppable slots, the clock last
   of all.** The brief says "truncate oldest content first". Taken literally
   that drops the `## Now` block before recall, and the rule's stated reason
   for putting the clock first is that it "anchors everything below it"
   (`self_block.py:155-156`). `fit_tail` therefore trims the unprotected slots
   front to back (prelude, then recall), then the user's own text, then the
   clock — so a 900-word user turn loses its own tail rather than the room's
   clock, and the clock goes only if nothing else is left.
6. **The `## Now` format is carried verbatim although its port note says
   re-derive.** The rules give the format (weekday, date, 12-hour time, tz
   label, minute granularity, `self_block.py:86-102`) with port note
   "re-derive: minute-fresh text at the head of the tail defeats caching; plan
   wants the tail short". The format is kept: the block is 13 tokens, it lives
   in the tail, and the tail is uncached by construction, so what the port note
   is really asking for is a short tail — which is the 500-token cap, enforced
   here. If a later measurement shows the clock costs a cached block, this is
   the line to revisit.
7. **The filler is a fixed cycle, not loadgen's seeded draw.** `align_filler`
   uses the same word list as `bench/03/loadgen.py` (short, common,
   one-BPE-token words, so the count moves in steps of one) and keeps the
   property the search depends on — `align_filler(w)` is a prefix of
   `align_filler(w+1)` — but takes the words in a fixed cycle instead of
   carrying the script's RNG. Deterministic on every machine and process; the
   bytes differ from loadgen's, so the two would not pad the same base text to
   the same word count. The search loop itself is loadgen's, ported: ten
   attempts, the tokens-per-word ratio re-measured each pass, and the target
   moved to the next multiple on an overshoot.

Two smaller notes. The speaker label rule (`auto` when two or more distinct
speakers are resolved, `engine.py:989-1000`) is not implemented: `build()`
takes an optional `speaker=` and renders `speaker: text` when given, and the
resolution arrives with the diarizer. And the word-budget approximation is
task 03's, `words = tokens × 0.75` (`bench/03/loadgen.py`, "TOKEN
APPROXIMATION"), used only when no tokenizer callable is given.

### The test

`tests/rules/test_context.py`, ten tests, `uv run pytest
tests/rules/test_context.py -vv`:

```
============================= test session starts ==============================
platform linux -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0
rootdir: /home/ryan/Repos/Hexapod
configfile: pyproject.toml
plugins: anyio-4.15.1, asyncio-1.4.0
collected 10 items

tests/rules/test_context.py::test_bootstrap_files_load_in_the_rrrobot_order PASSED [ 10%]
tests/rules/test_context.py::test_repo_prompts_are_the_five_files_in_order PASSED [ 20%]
tests/rules/test_context.py::test_assembly_order_slots_and_user_last PASSED [ 30%]
tests/rules/test_context.py::test_now_block_format PASSED                [ 40%]
tests/rules/test_context.py::test_prefix_is_block_aligned_and_tail_fits_over_100_random_now_blocks PASSED [ 50%]
tests/rules/test_context.py::test_tail_truncates_the_oldest_content_first PASSED [ 60%]
tests/rules/test_context.py::test_align_filler_is_deterministic_and_grows_by_prefix PASSED [ 70%]
tests/rules/test_context.py::test_aligner_reports_a_no_op_when_the_prefix_is_already_aligned PASSED [ 80%]
tests/rules/test_context.py::test_turn_usage_from_a_stubbed_gateway_reports_the_uncached_count PASSED [ 90%]
tests/rules/test_context.py::test_live_prefix_alignment_against_tier_a_tokenize PASSED [100%]

============================== 10 passed in 0.29s ==============================
```

The brief's test is the fifth: a stub tokenizer that counts `words / 0.75`,
the real `prompts/` directory, one alignment, then 100 seeded random `Now`
stamps (a year of clock values) crossed with user turns of 1 to 900 words. For
every one of the hundred: the prefix is a multiple of 1,600, the tail is at
most 500 tokens, and the `Now` block is still at the head of the tail. The
ninth test is the `cached_tokens` half — a stubbed gateway `usage` whose cache
holds whole 1,600-token blocks, asserting that `TurnUsage.uncached_tokens` is
`prompt − cached` and lands under one block.

The tenth is the live one, marked `live`, skipped with a message when Tier A's
`/health` does not answer. It ran here and wrote `bench/08/context-align.txt`.
`live` is registered as a marker in the root `pyproject.toml`.

`uv run ruff check .` reports nothing in `brain/src/brain/context/` or
`tests/rules/test_context.py`.

### Not done in this part

The daily prelude (slot present, empty), recall (slot present, empty), the
`Room model (live)` and `Self (live)` blocks, history rows before the user
message, per-turn directives, and the 04:00 re-read of the bootstrap files
from disk. Each is a later slice, and each has a slot or a rule waiting for
it. `TurnUsage` is defined and tested but not yet written to a `runs` row;
that join is Part C's.

## Part E: the measured turn

Twenty text turns over body protocol v1 against the running brain, under the
task 03 r6 ambient load, on 2026-09-06. Raw output and the long-form writeup:
`bench/08/runs/partE/` and its `SUMMARY.md`. Procedure: `bench/08/README.md`.

### Method

The brain was started detached from the repo root, on the port Part C's smoke
used, with its own store file inside the run directory:

```
BRAIN_PORT=8090 BRAIN_STORE_PATH=bench/08/runs/partE/brain.sqlite \
BRAIN_PROMPTS_ROOT=prompts uv run brain          # nohup -> bench/08/logs/partE-brain.log
```

PID **946943** (the `uv run brain` wrapper 946940), started
**2026-09-06T04:00:55Z**. Startup, verbatim from the log:

```
04:00:55,265 INFO brain.app: store: bench/08/runs/partE/brain.sqlite (schema version 1)
04:00:55,265 WARNING brain.app: store socket directory /run/hexapod does not exist; the socket is not started (perception is a later slice)
04:00:55,363 INFO brain.context.assembly: prefix alignment: 13137 -> 14400 tokens, 1229 filler words, 4 token counts
04:00:55,530 INFO brain.app: context: prefix aligned 13137 -> 14400 tokens (+1263 padding, 9 block(s))
04:00:55,364 INFO brain.app: boot reconcile: 0 non-terminal run(s) closed as error
04:00:55,379 INFO brain.app: brain: serving /robot on ws://127.0.0.1:8090/robot
```

`GET /health` then returned `{"status":"ok", "schema_version":1,
"prefix_tokens":14400, "store_socket":null}` — the same 14,400-token aligned
prefix Part D measured, and the same one r8's `--align-prefix 1600` builds.

**The warm-up.** One turn through `conformance_client.py --turns 1`,
04:01:08→04:01:15Z, run `r58504bfeb64e`: TTFT 0.268 s, total 1.843 s, 17
deltas, one terminal, every assertion PASS. Output in
`bench/08/runs/partE/warmup/`. It is **excluded from every number below**; its
`runs` row is excluded by the `ts >= 04:01:55` bound on the query. Its store
row reads prompt 14,467 / cached 14,112 / uncached 355 — the prefix was
already resident in Tier A's cache from Part C's smoke, so this run measures a
warm cache throughout, as r8 did.

**The run.** `bash bench/08/run_part_e.sh 8090 bench/08/runs/partE`, started
**04:01:25Z**, finished **04:16:35Z**, exit **0**. In order it wrote
`box-before.txt`; started `bench/02/gpu_sample.sh` for 900 s (900 rows,
04:01:25→04:16:24Z); started `bench/08/loadgen_ambient.py` with the r6 flags
and `--no-interactive` (04:01:25→04:12:03Z, SIGINT'd when the client
finished); settled 30 s; ran `bench/08/conformance_client.py` for 20 turns ×
30 s with the abort at turn 7 and the queued send at turn 13
(04:01:55.575→04:12:02.759Z, 607.2 s); then wrote `box-after.txt` and
`pass-summary.txt`.

**Which engines were live.** All three standing user units, `active` before
and after and untouched by this run (`box-before.txt`, `box-after.txt`, and
the operator addendum appended to each): `tier-a-vllm.service`,
`tier-b-vllm.service`, `tts-qwen3-vc.service`. **Tier A is the no-speculator
unit** — `unsloth/Qwen3.8-27B-NVFP4` @ `57926baca9`, `--gpu-memory-utilization
0.50`, `--max-num-seqs 8`, no `--speculative-config` — which is the same
engine configuration r8 measured, so the comparison below is like for like.
Tier B is `Qwen/Qwen3.5-4B` @ `851bf6e806` at gmu 0.20. Driver 580.173.02,
CUDA 13.0, kernel 6.17.0-1032-nvidia; client Python 3.12.14, websockets 17.1,
jsonschema 4.26.0, httpx 0.28.1.

**Teardown.** `kill -TERM 946943` at **04:18:23Z**: `brain.app: brain stopped`,
uvicorn `Application shutdown complete`, port 8090 free, the WAL checkpointed
and removed (`brain.sqlite` 253,952 B, no `-wal` or `-shm` left). The brain's
log is 49 lines — 44 when this paragraph was written, plus the five uvicorn and
`brain stopped` lines this teardown itself appended — and contains **no
traceback, no error and no exception**; its
single `WARNING` is the expected missing `/run/hexapod`, and the only line
matching "error" is `boot reconcile: 0 non-terminal run(s) closed as error`.

### The table

| | Part E, this brain | r8-no-spec (task 03) |
|---|---:|---:|
| interactive TTFT p50 | **0.567 s** | 1.013 s |
| interactive TTFT p95 | 12.521 s | 1.570 s |
| TTFT p50, turns admitted at once (13 of 19) | 0.565 s | — |
| TTFT p50, turns that waited in the depth-1 queue (6 of 19) | 7.799 s | — |
| gateway-side TTFT p50 / p95 (`runs.ttft_ms`) | 0.558 s / 0.765 s | — |
| total p50 / p95 (send → terminal) | 25.787 s / 49.601 s | — |
| ack latency p50 | 0.002 s | — |
| **uncached prompt tokens p50** | **355.5** | **898** |
| cached tokens p50 | 14,112 | 14,112 |
| prompt tokens p50 | 14,467.5 | — |
| completion tokens p50 | 201.5 | — |
| decode p50 | 9.43 tok/s | 9.24 tok/s |
| runs seen | 20 | — |
| **terminal frames per run** | **exactly 1, for all 20** | — |
| terminal states | 18 `final`, 2 `aborted` | — |
| **schema failures** | **0** of 3,570 frames received | — |
| `x-emitter-required` fields missing | 0 | — |
| frames | 3,570 in, 22 out | — |
| assertions | 14 PASS, 2 SKIP (A15/A16, not exercised), 0 FAIL | — |
| ack shapes | `acked-with-run-id` ×19, `no-ack` ×2 | — |
| floor TTFT p50 / p95 (Tier B, 1 s budget) | 0.290 s / **0.369 s** | — / 0.229 s |
| floor timeouts | 0 of 20 | 0 of 18 |
| ambient / scene TTFT p50 (Tier A) | 1.084 s / 1.036 s | 1.346 s / 1.396 s |
| Tier A prefix-cache hit rate over the run | 0.7594 of 613,205 queries | — |
| preemptions, either tier | 0 | 0 |
| GPU power mean / max | 24.7 W / 70.7 W | — |
| GPU util mean / max | 58.4 % / 96 % | — |
| GPU temp max, throttle reasons | 65 °C, `0x0` on all 900 rows | — |
| MemAvailable min | 17.9 GiB | — |

TTFT and total percentiles are the client's own, over the 18 scored `normal`
turns (`conformance/summary.json → headline`), with the same interpolated
`pct()` as `bench/03/loadgen.py`. The two split rows below them are over all
19 turns that produced a TTFT at all — the 18 scored ones plus the aborted
turn 7 — split on whether the ack came back inside 1 s, so their n is 13 + 6.
The token and decode figures come from the brain's `runs` table — 18 rows, one
per run that reached a terminal usage row — joined to `conformance/turns.jsonl` on `run_id` in
`bench/08/runs/partE/runs-table.txt`. The load's own numbers are
`bench/08/runs/partE/load/summary.txt`; the box's are `gpu.csv`.

### The comparison to r8, in one sentence

**This brain's text turn reaches first audio-ready token in 0.567 s at the p50
against r8's 1.013 s — faster, not slower, despite paying a store write,
context assembly, the run engine and a WebSocket hop that r8's synthetic
`/v1/chat/completions` post did not — because it sends 355 uncached prompt
tokens where r8 sent 898 (the same 14,112-token cached prefix, but a real
~355-token volatile tail instead of r8's padded 500-token synthetic one) on
the same no-speculator Tier A, and because the brain's own overhead is
measurably small: the store's `ttft_ms` p50 is 0.558 s against the client's
0.567 s, so everything the brain adds between the socket and the engine costs
about 9 ms.**

The p95 is the other half of the story and it is not a regression in the
engine: 12.521 s is the **depth-1 queue**, not latency. Six of the nineteen
sends arrived while a previous run was still streaming — replies here run to a
p50 of 201 completion tokens at 9.4 tok/s, i.e. ~21 s of decode against a 30 s
send period — so they waited for promotion, and TTFT is measured from send.
Split out, the thirteen turns admitted at once have a TTFT p50 of 0.565 s and
a p95 of 0.608 s; the six that queued have a p50 of 7.799 s. r8 had no queue
because it never held a conversation: it posted a fresh independent request
every 30 s regardless of what was in flight. The fix is not in this slice —
it is the reply-length budget and the barge-in path.

### The queue path, and all three ack shapes

* **The abort, turn 7.** `chat.abort` sent after 3 deltas at t=181.03 s; run
  `r59c93398f651` terminated `aborted` / reason `user` 2 ms later, exactly one
  terminal, no late delta. A11 PASS.
* **The queued send, turn 13.** Sent while `r40b682a7d742` was streaming; it
  waited in the depth-1 queue and was acked with a run id on promotion 8.40 s
  later (`rfe7e3b96b134`, TTFT 8.704 s, total 59.762 s, 485 deltas, `final`).
* **The two un-acked sends.** The second queued send and turn 14 both arrived
  while `rfe7e3b96b134` was streaming, coalesced into the one queue slot, the
  slot aged out at the 30 s cap, and the brain terminated it as run
  **`r04b8807e8fb0`** with `state: aborted, reason: queue-age-cap` — a
  terminal carrying a run id that no ack ever named. That is contract
  ambiguity 2 and `docs/rules/brain-core.md`'s age cap, **observed rather than
  inferred**, and it is why 21 sends produce 18 scored turns and 20 runs.

No `acked-while-primary-still-running` was seen: single-flight held.

### One defect found, in the bench README, not in `brain/`

`bench/08/README.md`'s uncached-token SQL says `WHERE started_at >= <the run's
start>`. `runs` has no `started_at` column — `schema.sql` calls it `ts` — and
the table carries one row per state transition (`PENDING`, `STREAMING`,
terminal), so the terminal row is the one selected by `prompt_tokens IS NOT
NULL`. The query actually run is at the head of
`bench/08/runs/partE/runs-table.txt`. Nothing under `brain/` was changed for
Part E; no defect in the brain blocked the run.

## Part F: the unit

Written by the Part C agent, 2026-09-06. Two files, both committed, neither
installed: `deploy/brain.service` (192 lines) and `deploy/brain.env.example`
(61 lines). **Marked DRAFT — UNTESTED in its own header. Not copied to
`~/.config/systemd/user`, not `daemon-reload`ed, not enabled, not started.**
`systemd-analyze verify deploy/brain.service` is clean, which is a syntax
check and nothing more.

What is untested is precisely what systemd adds. What *was* tested by hand is
the command inside it: Part C's smoke ran `uv run brain` from the repo root
against the live tiers and is recorded in `bench/08/logs/partC-smoke.txt`.

### The header states the store ownership

The unit's second block, before `[Unit]`, is the sentence the brief asks for,
with the contract line behind it:

> **THE BRAIN OWNS THE STORE FILE.** `docs/contracts/store.md`, Scope: "One
> database file, `hexapod.db`, WAL mode, owned by the brain process ... There
> is exactly one process with the file open for writing." No other process
> opens it for writing — not perception, not the console, not a scheduler job,
> not a shell with `sqlite3` in write mode. Every other writer goes through the
> unix socket this process serves.

with the two operational consequences spelled out: there must never be a
second brain (so a by-hand `uv run brain` beside the unit must point
`BRAIN_STORE_PATH` somewhere else, exactly as the Part C smoke did), and WAL
means a read-only `sqlite3 ... "select ..."` is safe while writes are not.

### Ordering and the readiness barrier

```
After=network.target tier-a-vllm.service tier-b-vllm.service tts-qwen3-vc.service
Wants=network.target
ExecStartPre=/bin/sh -c 'for i in $(seq 1 600); do curl -sf -m 2 \
    http://127.0.0.1:8013/health >/dev/null && exit 0; sleep 1; done; \
    echo "tts on :8013 did not become healthy in 600 s; refusing to start the brain" >&2; exit 1'
```

The barrier is the same construction `tts-qwen3-vc.service` uses on Tier B's
:8004 — one probe a second with `-m 2`, 600 tries, nothing depending on `$i`
surviving systemd's expansion, a timeout that refuses rather than starts —
with the port moved to the TTS engine's :8013 as the brief asks. Because the
chain is tier-a → tier-b → tts and each already gates on the previous one's
`/health`, waiting for :8013 waits for all three transitively: one probe
instead of three. The cost, stated in the header, is that this slice has no
voice path yet and would still refuse to start behind a broken TTS engine;
that is the first line to reconsider when the voice gateway lands.

`Requires=` is deliberately **not** set on `tts-qwen3-vc.service`. Tier B's
unit ships its `Requires=tier-a` commented out for the same reason, and the
TTS unit's own header says to review its `Requires=` before enabling. A
`Requires=` here would tear the brain — with the store and every live run —
down on every TTS restart. Ordering yes, coupling no.

The barrier also has a measured reason beyond ordering: with Tier A down, the
startup prefix alignment against `/tokenize` is skipped with a warning and the
brain serves an unaligned prefix. It still answers; it answers without the
cache residency Part C measured on this code (14,400-token prefix, 14,112
cached on the second turn, TTFT 6.35 s cold and 0.24 s warm).

### The command, the environment and the timeouts

```
WorkingDirectory=/home/ryan/Repos/Hexapod
EnvironmentFile=-/home/ryan/Repos/Hexapod/deploy/brain.env
ExecStart=/home/ryan/.local/bin/uv run brain
```

`uv` by absolute path, because it is not on a non-login `PATH` — the same
resolution the `Makefile` does. The working directory is the repo root so `uv
run` finds the workspace and the relative defaults (`.env`, `prompts`) mean
what they mean by hand. **No flag is passed on the `ExecStart` line on
purpose**, so there is exactly one place to change a setting.

`EnvironmentFile` points at `deploy/brain.env`, which is **gitignored**
(`.gitignore`: `.env`, `.env.*`); `deploy/brain.env.example` is the committed
template and holds no secret. `BRAIN_TOKEN` is present and empty there with a
note that a real token goes only in the copy. The `-` prefix means a missing
file is not a failure: every setting has a default and the brain starts
without the file at all. The brain's own `--env-file` parser reads the same
`KEY=value`, `#`-comment, no-interpolation shape systemd's does, so one file
serves both.

Timeouts, with the arithmetic in the unit:

* `TimeoutStartSec=660` = 600 (the barrier's own budget) + 60 for a process
  whose startup measured about 0.15 s against a warm Tier A. Lower it only
  together with the 600 in the barrier.
* `TimeoutStopSec=30`, `KillSignal=SIGTERM`. The stop path is the one thing
  from the unit that *was* verified by hand on 2026-09-06: SIGTERM to the
  process logs `brain stopped` between uvicorn's "Waiting for application
  shutdown" and "Application shutdown complete", because the teardown hangs on
  the ASGI lifespan rather than on a `finally` after `serve()` — uvicorn's
  `capture_signals` re-raises the caught signal once `serve()` returns, so
  that `finally` is never reached, which is exactly how `systemctl stop` would
  have ended it. A run in flight is aborted, not waited for.
* `Restart=on-failure`, `RestartSec=5s`.
* `OOMScoreAdjust=-100`, matching Tier B rather than beating it: the brain is
  not more important than the engines it depends on.

### Logging, and the caveat that cannot bootstrap itself

```
ExecStartPre=/bin/mkdir -p %h/.local/state/hexapod/log
StandardOutput=append:%h/.local/state/hexapod/log/brain.log
StandardError=append:%h/.local/state/hexapod/log/brain.log
```

Same place and same mechanism as the three engine units since 2026-09-06. The
caveat is carried verbatim from what task 07 measured on the TTS unit and is
in the unit's own header: **systemd opens the stdout file before it runs the
first `ExecStartPre`, so that `mkdir` cannot create its own log directory.**
With `~/.local/state/hexapod/log` missing, the very first Exec line dies with
`status=209/STDOUT`. The `mkdir` is kept because it re-creates the directory
for every Exec line after the first and states the dependency in the unit
itself — it is not a guard. If the directory is ever deleted, run `mkdir -p
~/.local/state/hexapod/log` once before starting. `%h` expands to `/home/ryan`
in a unit file (verified in task 07; note it does *not* expand under
`systemd-run --user`, so do not test this with `systemd-run`). `append:` never
truncates and nothing here rotates it.

### What the unit deliberately does not do

Stated in a closing block in the file: no `/run/hexapod` (the store socket is
skipped with a warning when the directory is missing, and when perception
lands this needs either `RuntimeDirectory=hexapod` — which for a user unit is
`/run/user/<uid>/hexapod`, *not* `/run/hexapod` — or a socket path under
`%t`); no post-start health check, since `Type=simple` means started at fork
and anything that needs the brain ready should barrier on
`curl -sf http://127.0.0.1:18792/health` the way this unit barriers on :8013;
and no engine flags, model paths or GPU, because the brain reaches the engines
over loopback HTTP and holds no weights.

### Before the first start

```
cp deploy/brain.env.example deploy/brain.env    # gitignored; edit the copy
mkdir -p ~/.local/state/hexapod/log             # cannot bootstrap itself
make units-install                              # copies, enables nothing
systemctl --user start brain
```

## Acceptance

The brief's six bullets, each with the evidence path. Read on this box
2026-09-06, after Part E finished and the brain was stopped.

| # | criterion | verdict | evidence |
|---|---|---|---|
| 1 | `make test` passes: store, gateway and body-protocol contract tests, the run-engine rules tests, the context test. `make lint` passes. | **PASS** | `make test` at 2026-09-06T04:20:15Z: **190 passed, 2 warnings in 15.41s** — store 47, gateway 65 (including the live smoke), body protocol v1 31, run engine 33, context 10, import smoke 4. The two warnings are Starlette's own deprecations. `make lint` → `uv run ruff check .` → **All checks passed!** (Part C recorded 186 earlier the same night; four store tests landed between.) Per-part output: `bench/08/logs/pytest-store.txt` and the Test-run blocks in Parts A–D above. |
| 2 | The live gateway smoke test passes against the running tiers and its numbers are in the results file. | **PASS** | `test_live_smoke`, Part B "The live smoke test" above, table of 11 runs from 2026-09-06T03:21:02Z: Tier A TTFT 0.115/0.117/0.260 s, total 0.841/0.846/0.988 s; Tier B TTFT 0.137/0.144/0.150 s, total 0.519/0.528/0.535 s; both `finish_reason: stop` at 9 completion tokens. Raw: `bench/08/gateway-live.txt`, which grew by one block on the `make test` above. The cached-token plumbing is proved separately by `bench/08/cached-tokens-probe.py` (`cached=0` then `cached=1568` on the same 2,220-token prompt). |
| 3 | Part E ran for 20 turns with zero schema failures and exactly one terminal frame per run, and its table is in the results file with the one-sentence comparison to r8. | **PASS** | Part E above. 20 turns, 04:01:55→04:12:02Z, client exit 0. **0 schema failures of 3,570 frames received** and 0 of 22 sent; **exactly one terminal `run_state` for each of the 20 runs** (`summary.json → headline.terminals_per_run`, every value 1); 14 assertions PASS, 2 SKIP, 0 FAIL. Table and the one-sentence comparison are in Part E; raw output `bench/08/runs/partE/` (`conformance/summary.txt`, `frames.jsonl`, `turns.jsonl`, `runs-table.txt`, `gpu.csv`, `load/`, `pass-summary.txt`, `SUMMARY.md`). |
| 4 | `prompts/` exists with provenance and marked placeholders. | **PASS** | `prompts/` holds `AGENTS.md`, `TOOLS.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, `README.md` and `PROVENANCE.md`. `PROVENANCE.md` carries origin, bytes, sha256 and Tier A token count per file, with the copy commands: `AGENTS.md` and `TOOLS.md` are byte-identical to RRRobot `fae7481`; the other three are placeholders, each opening with the `<!-- PLACEHOLDER: ... do not treat the content as the robot's persona -->` banner and inventing no persona. Part D, "`prompts/`". |
| 5 | `deploy/brain.service` exists as a draft. | **PASS** | `deploy/brain.service`, 192 lines, plus `deploy/brain.env.example`, 61 lines. Marked **DRAFT — UNTESTED** in its own header, `After=`/readiness barrier on `tts-qwen3-vc.service`, `uv run brain` as the command. **Not copied to `~/.config/systemd/user`, not `daemon-reload`ed, not enabled, not started** — confirmed again after Part E: `systemctl --user` lists no `brain.service`. `systemd-analyze verify` is clean, which is syntax only. Part F above. |
| 6 | The results file names every module with its line count, and the total Python under `brain/` excluding tests. Under about 2,500 lines; if not, say where the weight is. | **PASS on the accounting, MISSED on the target — overrun accepted by the planning session** | Every module is named with `wc -l` and a code-only count in Parts A (store), B (gateway), C (turn, body, app) and D (context). Re-counted on this box after Part E, and **re-verified by the reviewer before commit**: **5,011 lines of Python across 30 files under `brain/`, excluding tests** — store 1,127, gateway 982, context 575, turn 1,183, body 728, `app.py`/`__main__.py`/`__init__.py` 416. That is twice the brief's "under about 2,500 lines". Where the weight is, in order: (1) rule and contract citations in comments and docstrings — 1,781 of the 5,011 lines are neither code nor blank, and this repo's convention is that the rule lives beside the code implementing it; the **code-only total is 3,230** (reviewer-recomputed per file, same convention: not blank, not a comment line, not a docstring); (2) `turn/engine.py` at 522 code lines, which is the whole of `brain-core.md` sections 1 and 5 in one class; (3) `app.py` at 305 code lines of process wiring. **The planning session reviewed this on 2026-09-06 and accepted the overrun**: the citations-beside-the-code convention is deliberate and the code-only 3,230 is the number the brief's target should be read against. Follow-up 4 carries the question forward for the next slice rather than as a defect in this one. (Part C's prose read "gateway 902"; corrected to 982 by the reviewer — the per-file table and the 5,011 total were always right.) |

### Ryan's parts, not blocking, all still open

* `SOUL.md`, `IDENTITY.md` and `USER.md` from
  `~/.local/share/reachyd/workspace/` on the Mac have not arrived. **The
  marked placeholders stand** and carried the whole of Part E: they are 4,014
  of the 14,400 aligned prefix tokens. Dropping the real files in over them
  needs no code change — the aligner re-pads at the next start and the tests
  assert the boundary, not the count — but every number in Parts D and E moves
  a little when it happens, because the prefix is rebuilt.
* **Pointing the Pi app at the GX10 is task 09.** Nothing in this task touched
  the Reachy. Part E's client ran on the GX10 box over loopback.
* **`/ws/sdk` on the Reachy is untouched.** The new brain never speaks it;
  the brain's socket is `/robot` and this task added no other client.

### Findings for other briefs

1. **The brain's own overhead is ~9 ms, and it is not the problem.** Part E:
   store `ttft_ms` p50 0.558 s against the client's 0.567 s. The store write,
   context assembly, the run engine and the WebSocket hop together cost about
   9 ms at the p50. Whatever the interactive path costs, it is the engine and
   the prompt, not the brain.
2. **The volatile tail is cheaper than task 03 assumed.** 355 uncached tokens
   per turn against r8's 898, with an identical 14,112-token cached prefix.
   Task 03's synthetic interactive prompt over-stated the uncached cost of a
   real turn by roughly 2.5x, which is worth knowing before any future TTFT
   budget is drawn from r6/r8 numbers.
3. **Reply length, not TTFT, is what makes a conversation feel slow here.**
   p50 201 completion tokens at 9.4 tok/s is ~21 s of decode, and total p50 is
   25.8 s — nearly the whole 30 s turn period. Six of nineteen sends queued
   behind a live run. The voice slice needs a reply-length budget, and the
   barge-in path matters more than another 100 ms of TTFT.
4. **The queue's age-cap path is real and was observed**, not inferred:
   `r04b8807e8fb0`, `aborted` / `queue-age-cap`, a terminal with a run id no
   ack ever named (contract ambiguity 2). The Pi app's 30 s ack timeout is the
   only thing that covers that case; task 09 should confirm the app does the
   right thing when an ack never comes.
5. **The GB10 sat at 24.7 W mean / 70.7 W max, 58 % util mean, 65 °C, and no
   throttle bit set on any of 900 samples** with both engines, the ambient
   load and the brain running. Headroom for the perception and voice slices is
   thermal and power-wise unproblematic; MemAvailable never dropped below
   17.9 GiB.
6. **Floor stayed inside its budget under the brain's load**: Tier B floor
   TTFT p95 0.369 s against the 1 s deadline, 0 timeouts of 20. Adding a real
   interactive client on Tier A did not push Tier B out of budget.

### Follow-ups

Reconciled by the reviewer before commit, 2026-09-06: items 1 and 5 are
**RESOLVED** in this task and are kept in the table with their resolution, so
the next brief inherits the history rather than the open item. Items 2, 3, 4,
6, 7 and 8 stand as written, except that 8 has been applied.

| # | item | where it came from |
|---|---|---|
| 1 | **RESOLVED.** `turns.speaker_epoch` was declared `INTEGER` in `schema.sql` while the protocol's `speaker_epoch` is a string (`"aosc-7f3a"`, contract 3.1). SQLite's type affinity stored it unchanged and it round-tripped, so Part C changed nothing at the time and raised it here. **Migration 0002 fixed the declared type on the planning session's call (2026-09-06)** — see Part A's `### Migration 0002`: `migrations/0002_speaker_epoch_text.sql` rebuilds `turns` with `speaker_epoch TEXT`, `schema.sql` carries the new shape as the head, `schema_version` is 2, and four tests in `tests/contract/test_store.py` hold it (fresh database declares TEXT; a real v1 database converts and keeps its rows; the FTS5 index is rebuilt over the new table; a string epoch round-trips as a string). No engine code changed — it already wrote the string form. Nothing is open. | Part C, difference 7; closed by Part A, Migration 0002 |
| 2 | **The prelude budget does not fit the tail.** The prelude slot is first-turn-only, so it cannot live in the cached prefix and spends the same 500-token tail budget as the clock and the user's text; the rules' caps (1,200 chars per file, 2,800 total) are roughly 700 tokens on their own. The slice that fills the prelude must either re-derive the caps in tokens or spend the first turn of each session over budget deliberately. Part E's measured tail was ~355 tokens, so there is ~145 tokens of room, not 700. | Part D, difference 4; measured in Part E |
| 3 | **`BRAIN_PORT` defaults to 18792**, the contract's port, not 8080. `conformance_client.py` defaults to 18800 and `run_part_e.sh` takes the port as an argument; Part C's smoke and Part E both named 8090 explicitly. Task 09 must set the port deliberately on both ends. | Part C, difference 6; Part E method |
| 4 | **The slice is 5,011 lines against a 2,500-line target** (3,230 code-only). **The planning session accepted the overrun on review, 2026-09-06**; it is carried here as a question, not a defect. The next slice should decide whether the citations-beside-the-code convention keeps paying, particularly in `turn/engine.py`. | Acceptance bullet 6 |
| 5 | **RESOLVED.** `bench/08/README.md`'s uncached-token SQL named a column that does not exist (`started_at`; it is `ts`) and did not say that `runs` holds one row per state transition. **Fixed by the reviewer before commit, 2026-09-06**: the README's query is now `WHERE prompt_tokens IS NOT NULL AND ts >= '<start, UTC ISO 8601>'`, with the one-row-per-transition rule and the consequence (an aborted run has no terminal usage row, so Part E scored 18 of 20) stated above it and a pointer to the per-run form at the head of `bench/08/runs/partE/runs-table.txt`. Nothing under `brain/` was involved. | Part E; fixed in review |
| 6 | **The `runs` table has no usage row for an aborted run.** Both aborted runs in Part E (the user abort and the age-cap abort) have `prompt_tokens NULL`, so a token-accounting query over a day of turns silently omits them. Fine for this slice; worth a decision before the ledger is used for anything cumulative. | Part E, `runs-table.txt` |
| 7 | **`/run/hexapod` does not exist on this box**, so the store's unix socket was skipped with a warning in both the Part C smoke and Part E. Perception is the first client; whichever brief brings it up needs the tmpfiles rule or the directory in `deploy/`. | Part C, difference 11; Part E startup log |
| 8 | **APPLIED.** Part C's prose read "gateway 902"; it should read 982, and the reviewer corrected it in place before commit. The per-file table and the 5,011 total were always correct. | Acceptance bullet 6; fixed in review |

### Reviewer's verification pass, 2026-09-06 04:20–04:35Z

Final read before commit. Every number in this file was checked against the
raw output under `bench/08/`; raw wins where they disagree. What was checked
and what it said:

* **Line counts.** `wc -l` over `brain/`, and a code-only recount with the same
  convention (not blank, not a comment line, not a docstring). Every Python
  figure in Parts A–D and the Acceptance table reproduces exactly: 5,011 total
  across 30 files, 3,230 code-only; store 1,127/741, gateway 982, context
  575/327, turn 1,183/725, body 728/464, `app.py` 399/305. Per-file code-only
  matches every row that quotes one. The three **non-Python** rows in Part A's
  table were stale after migration 0002 and are corrected above
  (`schema.sql` 221→229, `0001_initial.sql` 11→13, `test_store.py` 752→905),
  with the 0002 file added.
* **Tests.** `make test` → **190 passed, 2 warnings in 15.42s**, and the
  Acceptance table's breakdown is exact: store 47, gateway 65, body protocol
  31, run engine 33, context 10, import smoke 4 = 190. `make lint` →
  `All checks passed!`. `uv run brain --help` prints the usage above.
* **Live.** `uv run pytest -m live --live -v` re-run against the standing
  tiers (all three units `active`, :8000/:8004/:8013 all answering `/health`):
  **2 passed**. Recorded with the tier health check in
  `bench/08/logs/review-live.txt`. The gateway smoke's new block is
  `prompt 38 / cached 0 / completion 9 / stop` on both tiers; the context
  test re-derived **13,137 → 14,400 tokens, 1,263 padding, 1,229 filler words,
  4 `/tokenize` calls** — identical to what Part D recorded.
* **Store timing.** `bench/08/store-timing.txt` reads p50 31.41 ms, **p95
  32.11 ms**, max 34.56 ms, 367.9 ms headroom, 8.0 % of budget, 96.4 MB,
  10,518 rows/s — as Part A states.
* **Part E.** Every cell of the table reproduces from
  `bench/08/runs/partE/pass-summary.txt`, `conformance/summary.json`,
  `runs-table.txt` and `gpu.csv`: TTFT p50 0.567 s / p95 12.521 s, total
  25.787 / 49.601 s, ack p50 0.002 s, uncached p50 355.5, cached p50 14,112,
  prompt p50 14,467.5, completion p50 201.5, store ttft p50 0.558 / p95
  0.765 s, 20 runs each with exactly one terminal, 18 `final` + 2 `aborted`,
  0 schema failures of 3,570 in / 22 out, 14 PASS + 2 SKIP + 0 FAIL, ack
  shapes 19/2, floor 0.290 / 0.369 s with 0 timeouts of 20, ambient 1.084 s,
  scene 1.036 s, prefix-cache 0.7594 of 613,205, 0 preemptions, GPU 24.7 W
  mean / 70.7 W max, 58.4 % / 96 % util, 65 °C max, throttle `0x0` on all 900
  rows, MemAvailable min 17.9 GiB. The two split rows recompute too: the 13
  turns admitted at once give p50 0.565 s and p95 0.608 s, the 6 that queued
  give p50 7.799 s, with `loadgen.py`'s interpolated `pct()`. The
  one-sentence r8 comparison is present under "The comparison to r8, in one
  sentence".
* **`prompts/` provenance.** `sha256sum` of all five files matches
  `PROVENANCE.md` byte for byte, and
  `git -C ~/Repos/RRRobot show fae7481:workspace-engines/AGENTS.md | sha256sum`
  and the same for `TOOLS.md` reproduce `82f9aca3…4d67` (26,033 B) and
  `f708edaf…a94e` (8,854 B). `fae7481` is "remove headpet", 2026-07-10.
* **Acceptance.** All six of the brief's bullets are stated with a PASS/FAIL
  verdict and an evidence path; bullet 6 is the one qualified verdict and now
  records the planning session's acceptance of the 2,500-line overrun.
* **Housekeeping done in this pass, all outside `brain/`.** The
  `bench/08/README.md` SQL fix (follow-up 5); `gateway 902` → `982`
  (follow-up 8); follow-up 1 marked resolved by migration 0002; the Part A
  non-Python line counts; a note that `gateway-live.txt` is append-only and
  now holds 25 blocks so the 11-block table cannot be re-derived from the
  whole file; Part E's "the brain's log is 44 lines" → 49, the teardown the
  same paragraph describes having appended five more; scratch and harness
  paths scrubbed out of
  `bench/08/logs/partC-smoke.txt` (→ `$SCRATCH/brainsmoke`) and out of line 43
  of `bench/08/runs/partE/box-before.txt` and `box-after.txt` (a `ps` row that
  had captured the shell wrapper), each with a note in the file;
  `bench/08/runs/partE/load/metrics.prom` gzipped to `metrics.prom.gz`
  (2,524,307 → 253,840 B, the bench/02 and bench/03 convention) and the README
  listing updated. `bench/08/runs/partE/brain.sqlite` is **kept uncompressed at
  253,952 B** — it is the measurement's own store, the raw evidence behind the
  uncached-token column, and small. No `-wal`/`-shm` beside it. No `.env`
  exists anywhere in the tree; `deploy/brain.env.example` holds no secret. No
  file under `bench/01`–`bench/05` was touched.

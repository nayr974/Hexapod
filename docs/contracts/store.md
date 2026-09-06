# Contract: store

One SQLite file, one writer process, one typed API. `REWRITE-PLAN.md` 5.5
fixes the shape; this document freezes the tables and the access rules so
the brain, the mind and perception can be built against it independently.

## Scope

- One database file, `hexapod.db`, WAL mode, owned by the brain process.
- Perception and any other process write through the brain over a unix
  socket carrying the same API. There is exactly one process with the file
  open for writing.
- The markdown surfaces the model reads (`SELF.md`, `STORY.md`, `ROOM.md`,
  `memory/*.md`) are rendered views written by the brain from these tables.
  They are never read back as sources of truth.
- Replaces: `sessions.db`, the JSONL ledgers, `state/*.json`, `reachyd.env`
  for tunables, `vision_knobs.json`, `backend_prefs.json`,
  `model_prefs.json`, and the qmd index.

## API

```python
class Store:
    def get(self, table: str, key: str) -> Row | None
    def set(self, table: str, key: str, value: dict, *, writer: str) -> None
    def append(self, table: str, value: dict, *, writer: str) -> int
    def query(self, table: str, where: dict | None = None,
              order: str | None = None, limit: int | None = None) -> list[Row]
```

- `get`, `set` are for keyed tables (`state`, `knobs`, `speaker_bindings`,
  `entities`, `jobs`).
- `append` is for append-only tables (`turns`, `runs`, `tool_calls`,
  `ledger`, `embeddings`) and returns the row id.
- `query` is read-only and never joins; a caller that needs a join writes a
  view in SQL under `brain/store/views/` and reads it through `query`.
- `writer` is the process or module name and is stored on every write.
- All timestamps are UTC ISO 8601 with milliseconds, in a `ts` column.
- Every table has `id` (integer primary key) and `ts`; keyed tables add
  `key` (unique) and `updated_at`.

The socket form is the same four calls as JSON lines, one request per line,
one reply per line, over `/run/hexapod/store.sock`. Perception is the only
planned client.

## Tables

| table | kind | key | payload columns | replaces |
|---|---|---|---|---|
| `turns` | append | | `session_id`, `turn_seq`, `role` (`user`, `assistant`, `system`), `text`, `speaker`, `speaker_epoch`, `source` (`voice`, `web`, `overheard`), `run_id` | `sessions.db` messages |
| `runs` | append | | `run_id`, `session_id`, `state` (the 6.1 machine: `PENDING`, `STREAMING`, `FINAL`, `SILENT`, `ABORTED`, `ERROR`), `admission_priority`, `gate` (which of the three gates decided, and how; see below), `ttft_ms`, `total_ms`, `prompt_tokens`, `cached_tokens`, `completion_tokens`, `error` | run ledger JSONL |
| `tool_calls` | append | | `run_id`, `name`, `arguments` (json), `result` (json), `ms`, `error` | tool ledger |
| `speaker_bindings` | keyed | speaker id | `name`, `face_id`, `confidence`, `bound_by` | `chat.bind` state |
| `jobs` | keyed | job name | `schedule`, `misfire_policy`, `after_guards` (json), `last_start`, `last_end`, `last_status`, `running_pid`, `wall_cap_s` | scheduler state |
| `state` | keyed | dotted name | `json`, `writer` | `state/*.json` |
| `ledger` | append | | `source` (`model_gateway`, `scheduler`, `perception`, `gateway`, `integration`), `json` | every JSONL ledger |
| `embeddings` | append (sqlite-vec virtual table) | | `text`, `source_table`, `source_id`, `embedding` (bge-small, 384 floats) | qmd |
| `knobs` | keyed | knob name | `type` (`int`, `float`, `bool`, `str`, `enum`), `value`, `min`, `max`, `choices` (json), `description`, `restart_required` | `reachyd.env` tunables and the three prefs files |
| `entities` | keyed | entity id | `kind` (`person`, `object`, `place`), `label`, `pose` (map-frame `x`, `y`, `z`, `yaw`, `frame`), `last_seen`, `confidence`, `source` (`head`, `body`, `fused`) | `ROOM.md` entries, `room_now.json` |

Schema is in `brain/store/schema.sql`, one `CREATE TABLE IF NOT EXISTS` per
table, and a `schema_version` row in `state`. Migrations are numbered SQL
files applied at start; the brain refuses to start on a version it does not
know.

**Numbering: the next migration is `0005` or higher.** `migrate.py` skips
every migration whose version is at or below `MAX(version)` in
`schema_migrations`, and task 11 Part C took **`0004_recall.sql`** while
leaving `0003` unused. The live store at `~/.local/share/hexapod/hexapod.db`
was migrated 2 → 4 on 2026-09-06 at 12:59:22.424Z, so a `0003_*.sql` written
from now on would run on every fresh database and **never** on that one.
`docs/results/11-brain-slice-2.md`, Part F "Measurement" and Acceptance 4;
`bench/11/partC/STORE-NOTE.md` §4; the same warning is in
`0004_recall.sql`'s header.

### `runs.gate`: the trace, and the admission marker (task 11 addendum)

`gate` is TEXT and its shape is a **space-joined list of `name:verdict`
tokens**, not JSON -- `presence:present rest:awake floor:shadow:margin:ambient`
-- written by `brain.turn.gates.GateStack` (`" ".join(trace)`), with
`gates:off`, `gates:not-voice` and `gates:fail-open` as the single-token
forms. A reader should split on whitespace and then on the first colon; it
must not assume a fixed number of tokens.

**One token on the end is not a gate**: `admission:queued`, appended by
`brain.turn.gate.mark_queued` when a turn that waited in the single-flight
queue slot is promoted to a run. Task 11 Part F found the promoted run
overwriting the whole column with a bare `queued` (three of one arm's ten
turns), which lost the gates' trace for exactly the turns that arrived while
the robot was already talking; the marker keeps both. `gate LIKE
'%admission:queued%'` is the query for "this turn waited its turn", and
`gate = 'queue-age-cap'` is still the queued turn that was dropped without
ever running (`engine._drop_by_age_cap`).

### `state` rows the gates read and write (task 11 Part B)

Bare `engine.py`, `floor.py` and `rest.py` line references in this
subsection are **RRRobot's** files, carried from `docs/rules/brain-core.md`
sections 3, 6 and 7, not this repo's.

`state` is keyed by a dotted name and carries a `json` payload and the
`writer` that last set it. The three gates of `docs/rules/brain-core.md`
section 3 need two of those rows. They are frozen here so perception (Phase
4) and the gates can be built against each other; today a test fixture
writes them and `brain.turn.gates` is the only reader.

**`state.room_now`** — the room model snapshot. Writer `perception.room`
(today: any fixture; the gates never check the writer name). Replaces
RRRobot's `state/room_now.json` for the *gate's* purposes only; the roster
the `Room model` block renders comes from `entities`.

| key | type | required | meaning |
|---|---|---|---|
| `ts` | string | yes | UTC ISO 8601 with milliseconds: when perception **observed** the room. Freshness is measured from this, never from the row's `updated_at`, so a re-write of an unchanged snapshot cannot make a dead camera look live. |
| `camera_ok` | boolean | yes | the camera produced a frame for this snapshot. `false` is camera-dark. |
| `people` | integer | yes | committed, identified tracks in the room. |
| `unknowns` | integer | yes | committed tracks not yet identified. Occupancy is `people + unknowns`. |
| `last_present_ts` | string | no | UTC ISO 8601: the last observation whose occupancy was non-zero. Feeds the presence gate's grace window (`engine.py:469-473`: committed-tracks-only occupancy publishes an empty room during track churn). Absent ⇒ the gate uses only what it has seen itself. |
| `gaze` | object | no | `identity -> UTC ISO 8601` of that person's last gaze at the robot. The floor gate's 4 s gaze window reads it (`floor.py:48`, `present_set.json.gaze[ident].last_at_robot_ts`). |
| `names` | array of string | no | labels for the identified tracks, for logging and the blocks. |

**Staleness and the fail-open rule.** The gates fail OPEN on every blind or
degraded state (`engine.py:66-74`, "going mute on a camera or daemon hiccup
is a worse failure than answering an empty room"). Concretely: a missing
row, a payload that is not an object, a missing or unparseable `ts`,
`camera_ok`, `people` or `unknowns`, or `now - ts` greater than the
freshness window admits the turn. The presence gate's window is
`gates.presence.fresh_s` (default 60 s, `VOICE_PRESENCE_FRESH_S`); the floor
gate reads occupancy from the same row under its own, longer window
(default 90 s, `engine.py:530-548`) and falls back to `n_present = 1`, which
is the solo bypass, when the row is missing or older than that.

**`state.rest`** — the rest scalar's survival across a brain restart
(`rest.py:17-18`, `257-282`, ported from `state/rest.json`). Writer
`brain.turn.gates`, which is its **sole** writer; nothing else may set it.

| key | type | required | meaning |
|---|---|---|---|
| `w` | number | yes | wakefulness in `[0, 1]`. |
| `resting` | boolean | yes | the hysteresis-gated flag, so a restart mid-doze does not flap it. |
| `ts` | string | yes | UTC ISO 8601 of the write; the decay from then to boot is applied on load. |
| `depth` | number | no | the derived rest depth, written for the console; recomputed from `w` on load. |

## Rules

1. The 04:00 reset is a boundary, not a delete (`REWRITE-PLAN.md` 6.1): it
   writes a `state.day_boundary` row and starts a new `session_id`. Nothing
   is removed.
2. Retention: `turns`, `runs`, `tool_calls` and `ledger` are never pruned by
   the brain. A separate nightly job may archive rows older than a knob
   value to a dated `hexapod-YYYY-MM.db`; the console shows both.
3. `knobs` is the only write path for tuning at runtime, and the console API
   is its only client outside the brain. A `set` outside `min`/`max` or
   `choices` is rejected with the bounds in the error.
4. Rendered markdown views are regenerated on a timer and on the writes
   that change them; a render failure is logged and never blocks a write.
5. No caller holds a transaction across an `await`. Writes are single
   statements; batches use `executemany` inside one call.
6. `embeddings` rows are written only by the brain's recall module, after
   the source row exists, and carry its table and id.

## Performance envelope

From the box: the store lives on the GX10's NVMe. Recall's budget is 0.4 s
on the voice path (`REWRITE-PLAN.md` 6.1), which sqlite-vec plus FTS5 over
tens of thousands of rows meets locally; the contract test below asserts
it on a synthetic corpus of 50,000 rows.

## Conformance tests (`tests/contract/test_store.py`)

- Schema creates from empty; `schema_version` is set; a second open with a
  newer version refuses.
- `set` on a bounded knob outside its bounds raises with the bounds.
- `append` to `turns` and `runs` round-trips every column; `query` with
  `where`, `order`, `limit` returns the expected rows.
- Two writer names on the same key: `writer` and `updated_at` reflect the
  last.
- Socket form: a second process performs all four calls and the file is
  opened for writing by one process only (checked by `PRAGMA
  locking_mode` and by inspecting `/proc`).
- Recall query over 50,000 synthetic embeddings plus FTS5 returns in under
  0.4 s on the GX10 (recorded, not asserted, on the Windows side).

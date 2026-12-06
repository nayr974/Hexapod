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
  They are never read back as sources of truth. Task 18 Part B added the
  mind's four other pages the same way -- `BECOMING.md`, `PEOPLE.md`,
  `RITUALS.md`, `INTENTIONS.md` -- and made `STORY.md` real; see "Rendered
  views" below.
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

- **`query` WITHOUT `order` HAS NO ORDER.** Stated here since 2026-09-26
  (task 112 B.6) because it had to be learned: `query` used to come back in
  insertion order in practice, being a table scan, and eight tests asserted that
  without asking for it. Migration 0016 added an index the planner prefers for a
  `source=` filter, its rows arrive newest-first within an event, and those eight
  went red at once. **A reader that cares about order passes `order`**; an index
  added for any reason may change what an un-ordered read returns, and nothing
  will warn.

- `get`, `set` are for keyed tables (`state`, `knobs`, `speaker_bindings`,
  `entities`, `jobs`, `face_prototypes`).
- `append` is for append-only tables (`turns`, `runs`, `tool_calls`,
  `ledger`, `embeddings`) and returns the row id.
- `set_speech_outcome(turn_id, *, outcome, spoken_ms=None, chunks=None, writer)`
  is the **one** exception to `turns` being append-only, added by migration 0009.
  What became of a reply's audio is not known when the turn is written: the row
  lands as the reply is persisted and `audio.end` or `audio.cancelled` arrives
  seconds later. It sets `speech_outcome`, `spoken_ms` and `chunks` on a row
  that already exists, leaves `writer` alone (the turn's author is whoever
  produced the turn; this is an annotation, not a rewrite of authorship),
  rejects an outcome outside the four, and returns False rather than raising
  when `turn_id` matches nothing -- a reply a gate dropped has no row to mark.
  No other update to an append table exists or should be added without the same
  argument.
  **`spoken_ms` is audio, not wall clock** (ruled 2026-09-07, task 21 Part B):
  the PCM the gateway sent to the Pi before `audio.end` or the cancel, at the
  engine's sample rate -- what the robot *could* have played. It is not the time
  the gateway spent sending it (TTS runs faster than real time, and that reading
  was 14-19 s short of the reply on three of four live rows), and it is not the
  Pi's playback: protocol v1 carries no `behind` or `underrun` back, so what was
  actually heard is not the brain's to know. `chunks` is the reply's clauses.
- `query` is read-only and never joins; a caller that needs a join writes a
  view in SQL under `brain/store/views/` and reads it through `query`.
- `writer` is the process or module name and is stored on every write.
- All timestamps are UTC ISO 8601 with milliseconds, in a `ts` column.
- Every table has `id` (integer primary key) and `ts`; keyed tables add
  `key` (unique) and `updated_at`.

The socket form is the same four calls as JSON lines, one request per line,
one reply per line, over `/run/hexapod/store.sock`. Perception is the only
planned client.

**A second process never opens the store with `Store.open`** (task 36 Part E.4,
2026-09-13). That call **migrates**: `migrate()` and then `_load_views()`, which
DROPs and CREATEs the views. Opening it from a second process therefore runs DDL
against a live database while the brain holds it — so a reader or an occasional
writer that is not the brain uses a plain `sqlite3.connect` (WAL, a
`busy_timeout`, one statement per write in autocommit) and checks the columns it
intends to write against `PRAGMA table_info` first, so a row the reader cannot
use is a loud error rather than a silent skip. The socket is the supported route
and its ACL is the reason it is narrow; this is the rule for the cases the socket
does not cover.

**Shutdown, and what a client may assume** (task 36 Part A, 2026-09-13). **The
brain closes every client connection at shutdown**; a client's **write** retries
once on `OSError`; a client's **read** raises, and the client reopens. The rule
is here rather than in two docstrings because it is a cross-unit behaviour and
each side can only see half of it.

The half that is not obvious: before this, the brain's `StoreServer.stop()`
awaited `wait_closed()`, and asyncio wakes that waiter only once the active
connection count reaches zero. `_serve` sits in `await reader.readline()` for
the life of a client, so **a perfectly healthy client kept the brain alive** —
the first unit stop of the brain's life, 2026-09-13T21:34:19Z, ignored SIGTERM
for thirty seconds and died by SIGKILL because perception was doing its job. A
server that waits on its clients to leave cannot be shut down by anything but a
kill, so the server closes them instead.

## Tables

| table | kind | key | payload columns | replaces |
|---|---|---|---|---|
| `turns` | append | | `session_id`, `turn_seq`, `role` (`user`, `assistant`, `system`), `text`, `speaker`, `speaker_epoch`, `source` (`voice`, `web`, `overheard`), `run_id`, `speech_outcome` (`spoken`, `cut`, `cancelled`, `silent`, or null), `spoken_ms` (PCM sent, not wall clock), `chunks` | `sessions.db` messages |
| `runs` | append | | `run_id`, `session_id`, `state` (the 6.1 machine: `PENDING`, `STREAMING`, `FINAL`, `SILENT`, `ABORTED`, `ERROR`), `admission_priority`, `gate` (which of the three gates decided, and how; see below), `ttft_ms`, `total_ms`, `prompt_tokens`, `cached_tokens`, `completion_tokens`, `error` | run ledger JSONL |
| `tool_calls` | append | | `run_id`, `name`, `arguments` (json), `result` (json), `ms`, `error` | tool ledger |
| `speaker_bindings` | keyed | **`"<speaker_epoch>:<speaker_N>"`** (task 34 Part C; the bare tag before it) | `name`, `face_id` (perception's pid, task 32 Part C.1), `confidence`, `bound_by` (`robot` from `chat.bind`, `console`, `face` from the speaker binder; **no CHECK**, so a new value needs no migration), `seq_floor` (migration 0013: the first `turns.turn_seq` this binding speaks for) | `chat.bind` state |
| `jobs` | keyed | job name | `schedule`, `misfire_policy`, `after_guards` (json), `last_start`, `last_end`, `last_status`, `running_pid`, `wall_cap_s` | scheduler state |
| `state` | keyed | dotted name | `json`, `writer` | `state/*.json` |
| `ledger` | append | | `source` (`model_gateway`, `scheduler`, `perception`, `gateway`, `integration`, `memory`, `mood`, `soma`, `appraiser`, `becoming`, `console`, `taste`, `rhythm`, `intent`, `route`, `rituals`, `episodic`, `people`, `intentions`, `predict`, `loom`, `reverie`, `replay`, `preoccupation`, `belief` -- the five before `console` from migration `0005`, `console` from `0006`, the next four from `0007`, the last ten from `0008`, see below), `json` | every JSONL ledger |
| `embeddings` | append (sqlite-vec virtual table) | | `text`, `source_table`, `source_id`, `embedding` (bge-small, 384 floats) | qmd |
| `finding_vectors` | append (sqlite-vec virtual table, migration `0026`) | | as `embeddings`; one per finding ledger row (`source_table` `ledger`), read by `recall_memory`'s findings leg only, never by the turn's recall | -- |
| `scene_vectors` | append (sqlite-vec virtual table, migration `0027`) | | as `embeddings` plus `kind` (`event`, `doing`: a `sev_event` ledger row's two lines; `said`: a robot turn); read by the notice's novelty only (`brain.mind_loop.notice`), never by the turn's recall | -- |
| `memory_vectors` | keyed (migration `0031`) | `"fact:<state key>"` or `"moment:<ledger id>"` (the row); BRIEF 854: `"agenda:<curiosity key>"`, an open agenda item's line (854b: and `"agenda:<curiosity key>#question"`, that line without its producer's head) | `text_hash` (sha256 hex of the words embedded), `vector` (384 float32 little-endian, 1,536 bytes, unit); written by the warm memory's keeper only (`brain.context.warm_memory`; the `agenda:` rows as `brain.mind_loop.line_repeat`, deleted by `delete_if` when the item closes), replaced when the row's words change, read whole at boot | -- |
| `knobs` | keyed | knob name | `type` (`int`, `float`, `bool`, `str`, `enum`), `value`, `min`, `max`, `choices` (json), `description`, `restart_required` | `reachyd.env` tunables and the three prefs files |
| `entities` | keyed | entity id | `kind` (`person`, `object`, `place`), `label`, `pose` (map-frame `x`, `y`, `z`, `yaw`, `frame`), `last_seen`, `confidence`, `source` (`head`, `body`, `fused`), `face_person_id` (perception's pid, kind person, migration `0011`), `enrolled_by` (`conversation`, `console`, or null, migration `0011`) | `ROOM.md` entries, `room_now.json` |
| `face_prototypes` | keyed | `"<person entity key>#<index>"` | `person_key` (the `entities.key` of the person), `prototype_index` (0-11), `embedding` (512 float32 little-endian, 2048 bytes, AdaFace), `bucket` (`"<bri>,<yaw>,<roll>"`), `quality`, `first_seen`, `last_seen` | `state/persons.json` |

Schema is in `brain/store/schema.sql`, one `CREATE TABLE IF NOT EXISTS` per
table, and a `schema_version` row in `state`. Migrations are numbered SQL
files applied at start; the brain refuses to start on a version it does not
know.

**Numbering: the next migration is `0012`.** `migrate.py` skips every
migration whose version is at or below `MAX(version)` in `schema_migrations`,
and task 11 Part C took **`0004_recall.sql`** while leaving `0003` unused; task
12 took **`0005_ledger_sources.sql`**, task 13 Part A took
**`0006_ledger_console.sql`**, task 14 Part A took
**`0007_ledger_mind_sources.sql`**, task 18 Part B took
**`0008_ledger_faculty_sources.sql`**, task 20 Part A took
**`0009_speech_outcome.sql`** and task 20 Part B -- "the wiring task 18 left
owed" -- took **`0010_source_proposal_run.sql`** (both applied to the live store
on 2026-09-07 at 14:37:30.385Z), and task 32 Part A.1 takes
**`0011_face_prototypes.sql`**, so the next migration is `0012`. The live
store at `~/.local/share/hexapod/hexapod.db` was migrated 2 → 4 on 2026-09-06
at 12:59:22.424Z, so a `0003_*.sql` written from now on would run on every
fresh database and **never** on that one.
`docs/results/11-brain-slice-2.md`, Part F "Measurement" and Acceptance 4;
`bench/11/partC/STORE-NOTE.md` §4; the same warning is in
`0004_recall.sql`'s header.

### `ledger.source`: the twenty-six values, and what a new one costs (migrations 0005-0008, 0018)

`source` names the writer's **kind**; `writer` names the module. The column is
CHECK-constrained, so an unknown value is an `IntegrityError` at the insert and
not a typo that survives in the store.

| value | who writes it |
|---|---|
| `model_gateway` | the gateway's own per-request accounting |
| `scheduler` | jobs: start, end, misfire, after-guard, "skipped, unreachable" |
| `perception` | what the robot saw or heard about the room |
| `gateway` | the brain talking to itself about a turn, including the tool loop's `tool_loop` row, the per-request `turn_request` row, the history region's `history_reseed` / `history_summary` rows and the `swallowed_exception` row (perception writes the same event under `source='perception'`) |
| `integration` | an integration's reachability transitions |
| `memory` | `remember_fact`, `mark_moment`, `note_curiosity` (`REWRITE-PLAN.md:697`) |
| `mood` | 6.4's mood model and its like/dislike association ledger (`REWRITE-PLAN.md:676-680`) |
| `soma` | 6.4's vitals, refractory and intent ledger (`REWRITE-PLAN.md:681-682`) |
| `appraiser` | 6.4's appraiser, one json output per appraisal (`REWRITE-PLAN.md:684`) |
| `becoming` | 6.4's becoming digest (`REWRITE-PLAN.md:686`) |

The first five are task 08's. The last five were added together by
`0005_ledger_sources.sql` **because SQLite cannot ALTER a CHECK**: widening the
column is a full rebuild of `ledger`, and `ledger_fts` is an external-content
FTS5 index over it whose three triggers and index rows have to be dropped and
rebuilt with it. That cost grows with the table, so the four the mind's 6.4
shapes will need were taken at the same time as the one task 12 needed, while
the ledger was small. The four mind values are declared and **not yet
written**: naming them costs nothing until 6.4 lands, and mislabelling a row
in the live store cannot be undone.

Migration `0006` (task 13 Part A) added an eleventh, `console`, by the same
rebuild for the same reason: `docs/contracts/console-api.md` rule 4 is "Every
write is a `ledger` row with `source: console`", and labelling those writes
`gateway` would have been a lie the store cannot undo.

Migration `0007` (task 14 Part A) added the last four, by the same rebuild
again. They are the mind's own writers, one per JSONL ledger the affect
engines replace (`docs/rules/mind-affect.md`):

| value | who writes it |
|---|---|
| `taste` | the verdict miner's shadow log, one row per classified assistant turn (rules 122-125, `taste_verdict_shadow.jsonl`) |
| `rhythm` | the occurrence ledger, one row per ripe deviation per (kind, cell, date) (rules 157-158, `rhythm_deviations.jsonl`) |
| `intent` | the **spoken** intent ledger's binds (rules 145-147). Not soma's robot on/off intent, which is a `soma` row: the two share a word and nothing else |
| `route` | the inner-voice route's per-tick decision -- tier, why, pressure, dampers, gains, gates (rules 126-143). Declared by 0007 and written by task 14 Part C; `scheduler` is the job's own accounting and `appraiser` is the model's output, and the route is neither |

None of the four is in `recall.py`'s `LEDGER_SOURCES`, on the same argument as
`console`: they are this process reasoning about itself.

Migration `0008` (task 18 Part B) added the last ten, by the same rebuild a
fourth time. They are the nightly and reflective faculties of `REWRITE-PLAN.md`
6.4 (`docs/rules/mind-faculties.md` sections 5 to 10), one value per engine:

| value | who writes it |
|---|---|
| `rituals` | the beat log -- `claimed`, `honored`, `silent`, `reverted`, `reconciled` -- and every lifecycle transition (s5). Not `becoming`: the claim and the honour happen during the day, and only the review runs at night |
| `episodic` | one row per night's episode and per L2/L3 transition (s6). Not `memory`, which is the three model-facing writes: an episode is what the mind made of a day, not what the model asked to keep |
| `people` | the curator's per-person outcome, the fact archive events and the two seams (s7). Not `perception`, which says a face was seen; this says what is now believed about the person |
| `intentions` | the robot's **own** "when X, do Y" ledger -- mint, add, fire, sweep (s8). Emphatically **not** `intent`, which `0007` took for the *spoken* intent ledger's binds; the durable-intent reconcile task 18 wires writes `intent`, because the row it reconciles is the route's |
| `predict` | the forecast ring and the consume log (s9) |
| `loom`, `reverie`, `replay`, `preoccupation`, `belief` | the five reflective faculties (s10): the arm-and-fire pair and their writeback, the counterfactual replay's priors, the preoccupation store, and the hypothesis ledger's tallies, graduations and demotions |

Ten values rather than one shared `faculty`: `source` names the writer's kind
and is the column recall and the console filter on without a join
(`ledger_source_ts`, and `source UNINDEXED` in `ledger_fts`). Collapsing five
engines with five stores and five failure modes under one label is a
distinction the store could never get back without another rebuild, and the
rebuild is what this file is paying for. None of the ten is in `recall.py`'s
`LEDGER_SOURCES`, on `console`'s argument again: the autobiography reaches the
model as the rendered `STORY.md` and the blocks, not as its own bookkeeping.

Migration `0018` (social autonomy, package A1, 2026-09-30) added a
twenty-sixth, `social`, by the same rebuild a fifth time, recreating migration
0016's expression index `ledger_source_event_id` with the table:

| value | who writes it |
|---|---|
| `social` | the social-autonomy layer (`docs/architecture/social-autonomy-design.md` 3.2-3.9): gaze-policy changes, openings, openness and focus, each act and its outcome. Kinds, rungs, times and target keys, never words |

Not in `recall.py`'s `LEDGER_SOURCES` (the robot's bid log is not memory;
`tests/contract/test_store_social_source.py` asserts the absence). Its rows ARE
in `ledger_fts`: an external-content index's rebuild and delete trigger
assume every row is indexed, so excluding one source from it would corrupt it;
the rows carry no text a search could find.

Reading them back: `brain/context/recall.py`'s `LEDGER_SOURCES` is the list
recall's FTS5 leg will put in front of the model -- `perception`,
`integration`, `scheduler`, `memory`. `model_gateway` and `gateway` are this
process talking to itself; `console` is a person changing a setting, which is
configuration and not a memory; `0005`'s four mind sources are 6.4's call to
make when it writes its first row, and `0007`'s four (`taste`, `rhythm`,
`intent`, `route`) are excluded for `console`'s reason -- they are the mind
reasoning about itself, not something a person did.

### `face_prototypes` and the two `entities` face columns (task 32 Part A.1, migration `0011`)

Slice 1 ran identity anonymous because the store had nowhere to keep a face:
`entities` had no embedding column and `embeddings` is a vec0 FLOAT[384] index
of bge-small **text** vectors written by the brain's recall module (rule 6),
which cannot hold a 512-d AdaFace vector. The robot greeted Ryan, he said "I'm
Ryan", and it asked again on every turn. Migration `0011` is where the answer
lives.

**`face_prototypes`** is the anonymous ledger's bank -- what
`state/persons.json` held in the old service (`docs/rules/perception.md`
section 13) -- loaded at tick start, written on the 60 s consolidate pass and at
stop. Section 5 fixes its shape: learn a prototype at cosine `>= 0.6`, `K = 12`
per person, one per (brightness, yaw, roll) bucket, replace the most redundant
when full, drop a person unseen for 14 days.

| column | value |
|---|---|
| `key` | `"<person entity key>#<index>"`. The key is derived and the constraint is the UNIQUE index on (`person_key`, `prototype_index`): **the bank is twelve slots, not an append log**, so an upsert of slot 3 lands on slot 3. |
| `person_key` | the `entities.key` of the person row. There is no FOREIGN KEY: perception writes the prototype and the person row as separate socket calls, and a FK would turn "the entity write has not landed yet" into an opaque `IntegrityError` mid-tick. |
| `prototype_index` | 0 to 11, CHECK-constrained. |
| `embedding` | 512 float32, little-endian: 2048 bytes, CHECK-constrained on length. The store does **not** serialize this column -- `embeddings` is the only vector column it owns, and that path is 384-d -- so the caller sends the bytes, which the socket carries as `{"$b64": ...}`. |
| `bucket` | the (brightness, yaw, roll) triple as `"<bri>,<yaw>,<roll>"`. |
| `quality` | the crop gate's score for the crop this prototype came from. **No scale is frozen yet** and the column carries no CHECK; task 32 Part B fixes it, and a CHECK on the wrong range costs another table rebuild. |
| `first_seen`, `last_seen` | UTC ISO 8601 with milliseconds, like every other stamp. The two are **not the same subject** and task 32 Part A.2 fixed which is which: `first_seen` is THIS CROP's -- `absorb` replaces a slot wholesale, so the row's subject was first seen when it was banked, and that stamp is also what restores the prototype's own `ts` on load. `last_seen` is the **person's**, identical across their twelve rows, because the rule it serves is "drop persons unseen 14 days" and this is the indexed column that scan runs on. |

**`entities.face_person_id`** is perception's own pid for the person. It is not
the key: `docs/rules/perception.md` section 5 keys a person `id:<name>` once
they are named and `anon:<pid>` only while they are a stranger, which is exactly
the rename enrolment causes. Its index is deliberately **not** unique -- the
`anon:` row is not deleted at the seam, so one pid legitimately names two rows.

**`entities.merged_into` -- ONE ENTITY PER PERSON (migration 0012, task 34
Part C).** There is no consolidate pass to reap the second row and there cannot
be one: the store's four methods are `get`, `set`, `append`, `query` and
`acl.py` refuses a fifth, so nothing in this system can delete an `entities`
row. On gx10-1 that left Ryan as two rows, `anon:450ed9` with the label and the
bank and `id:Ryan` with neither. The three decisions:

* **`id:<name>` survives.** It is the top of rules 5's ladder, the key
  perception's own `PeopleModel` migrates a live entity *to*, and the key the
  `arrival:<name>` wake and the console person page already speak. It does not
  depend on the pid, so a person keeps their name across the anonymous
  ledger's 14-day drop or a rebuilt bank. On a confirmed enrolment it gets the
  label, `enrolled_by`, and **the pid**.
* **`face_prototypes.person_key` does not move.** It stays `anon:<pid>`, for
  ever, and that is now its definition: it is perception's key, written by
  `persons_store.save` on its 60 s pass from the one process that never learns
  the name. A rekeyed bank would be twelve blob rewrites, twelve orphans
  nothing can delete, and a lost race with the next consolidate pass. The JOIN
  moved instead: `perception/gallery.py` resolves a named row's bank through
  `entities.face_person_id`, keeping `person_key == entity key` as the
  fallback for rows named before 0012 and for fixtures.
* **A consumer holding the old key sees its row**, with `label` NULL,
  `face_person_id` unchanged and `merged_into` naming the survivor -- one
  `get` from the name. Nothing 404s. A consumer that LISTS people skips rows
  carrying `merged_into`; a consumer that has not been taught the column sees
  a nameless stranger row rather than a second Ryan, so the failure mode is
  "one row too few names" and never "two Ryans".

The retired row is **not inert**: perception goes on writing it every time that
person is in frame before their face locks, which is the honest meaning of
`anon:<pid>`. `merged_into` survives those writes because it is not in
`acl.PERCEPTION`'s column allow-list and `Store.set` writes only the columns it
is given.

**`entities.enrolled_by`** is `conversation` (task 32 Part B's `enrol_face`
tool), `console` (Phase 7's enrolment view), or NULL for a person nobody named.
It is a column and not a ledger row because the question it answers -- who
decided this label -- is asked of the row every time the row is rendered, and a
mis-heard name ("Rich" for "Reachy" on 2026-09-11) is a thing you want the
provenance of at a glance.

**`state.enrolment.provisional`** -- task 32 Part B.2, and the row that exists
so that a mis-heard name is not a label. Writer `brain.tools.enrolment`, written
**in-process** and never over the socket (no client kind may set it, and none
needs to). When the model is told a name it calls `enrol_face`, and the name
goes here and **not** into `entities.label`: perception's gallery treats every
non-empty label as an enrolment, so a provisional label would be a label, and
"Rich" for "Reachy" would have become a name from one utterance. `entities` is
written only when the person confirms the name on a **later run**.

| key | type | meaning |
|---|---|---|
| `version` | integer | the payload's shape, `1` |
| `at` | string | UTC ISO 8601 ms of the write |
| `pending` | object | `pid -> {name, pid, entity_key (`anon:<pid>`), session_id, run_id, at, expires_at, insisted}`. `expires_at` is epoch seconds; `insisted` is task 33 E.1.3's flag, true when the name got in by being said twice |

`run_id` is what enforces "not from one utterance": a confirmation whose run is
the proposing run is refused. `session_id` is what enforces "dropped if not
confirmed within the session". `expires_at` is `IDENTITY_LINGER_S` (600 s) out:
past the room model's own linger the robot has stopped claiming the person is
about, so a guess at their name has nothing left to attach to. A pending name
renders in the `Room model` block as **"probably Ryan"** and nowhere else.

**`state.enrolment.refused`** -- task 33 E.1.3, the row that lets a man called
Rich be enrolled anyway. `brain/tools/reserved_names.py` holds two lists: the
placeholder words (`anon`, `unknown`, `stranger`, `guest`, anything starting
`anon`, any single letter) which `enrol_face` refuses **always**, and the
robot's own names and their mishearings (`Reachy`, `Richie`, `Reggie`, `Vg`,
`Vee gee`, `Rich`) which it refuses on the **first statement only**, telling the
model to say so out loud and ask again. This row is what remembers that it did,
so the same person saying the same name again is taken. Writer
`brain.tools.enrolment`, in-process, read by nothing outside that module.

**Both paths into `enrol_face` now reach it** (task 35). Until then, route 2's
extraction dropped the robot's own names in `enrolment_wake.extract` before any
call was made, so a real Rich arriving down the primary path was refused
*silently* -- nothing said, nothing remembered, nothing to insist against. The
extraction now drops only the always-refused words and lets the insistable ones
through to the tool, and the main turn is given
`enrolment_wake.REFUSED_SYSTEM_LINE` so the refusal is spoken. The row, its
keying, its TTL and its ledger rows are unchanged and still the tool's: there is
one memory of a refusal, not one per path.

| key | type | meaning |
|---|---|---|
| `version` | integer | the payload's shape, `1` |
| `at` | string | UTC ISO 8601 ms of the write |
| `refused` | object | `pid -> squeezed_name -> {name, pid, session_id, run_id, rule, at, expires_at}` |

Keyed **pid first**: "the same person said it again" is a fact about a person,
and two people in a room must not be able to insist on each other's behalf. The
inner key is the name with punctuation stripped and casefolded
(`reserved_names.squeeze`), so `Rich` and `RICH` are one name said twice and
`Rich` then `Reggie` is not. `session_id` is checked at lookup for the reason
the provisional row's is, and `expires_at` is the same 600 s: insisting is
something a person does a sentence later, not something a stale row does for
them. `run_id` is read as well as stored (task 35): **an insistence must be a
LATER run than the refusal**, the same comparison `_confirm` makes between a
confirmation and its proposal, because the rule is that a *person* says the name
again and a second call on one turn is not that -- without it a model that
ignores what it was told writes a provisional from one human sentence. A repeat
on the same run is refused with `same_run: true` on the result and the ledger
row, and does not refresh the row's 600 s. A refusal writes
`ledger.enrol_face.refused`; the statement that is accepted after one writes
`ledger.enrol_face.provisional` with `insisted: true` and
`accepted_on: "insistence"`, so the two are told apart by a reader and not by
timing. **A refused name is never a provisional and is never rendered.**

**`speaker_bindings.key` is the triple `"<speaker_epoch>:<turn_seq>:<speaker_N>"`**
(task 34 Part C.2, migration 0014). **A row is evidence about ONE TURN, not a
standing map.** The diarizer's speaker id **cannot be relied on across an
utterance boundary** -- and that is the whole of what the evidence supports,
in either direction. gx10-2's cross-commit probe put two different voices in
two commits of one session, same epoch, and both came back `speaker_1`, three
times; this robot's own turns 38389-38391 of 2026-09-13 carried the numbering
straight across two boundaries (`speaker_1` alone, a split, then `speaker_2`
alone 3.2 s later); and of 318 single-voice turns that night 305 were
`speaker_1`, 13 `speaker_2` and one `speaker_3`. The turn in the key assumes
**neither** behaviour: no later turn can build an earlier turn's key, so
nothing can inherit a binding whichever way the service behaves.

The column is `TEXT NOT NULL UNIQUE` with no CHECK, so the triple needed no
schema change; migration 0014 **retires** every row whose key is not a whole
triple by clearing `name` (keeping `face_id`, `seq_floor` and the timestamps),
because such a row is exactly the standing map. `brain/turn/binder.py`
`binding_key` is the one place a key is built, and it returns **None** -- and
so writes nothing -- for a key missing any of the three. The **wire is
unchanged**: `user_message.speaker` and `speaker_relabel.speaker` carry the raw
tag, as `body-protocol-v1` says they do.

**What carries a name from one turn to the next is the FACE**, not the voice
id: a turn's speaker is the one face in view at that turn, and the binder
writes a fresh row on every turn the person is visible for. With two faces in
view a single-voice turn still binds nobody, until the Pi sends a direction of
arrival.

**`speaker_bindings.seq_floor` says which turns a binding speaks for.**
Migration 0013. The value is the first `turns.turn_seq` of the session the
binding applies to, so **a binding written after a turn does not reach back and
claim it** -- the person had not been identified when they said it.
`mind/intentions.speaker_is_ryan` is the reader (`docs/rules/mind-faculties.md`
s8: "the latest binding with `seq_floor <= seq`"), and until 0013 it read a
column that did not exist, so the field was always NULL and the guard never ran.
**Since 0014 the floor is the same number as the key's `turn_seq`**, so the
comparison is a tautology on every row a live writer produces; it is kept
because it is the rule as s8 writes it and because it still refuses a row that
carries no floor at all. The work it used to do is done by the key.
The number itself is not new: `speaker_relabel.seq_floor` has carried it on the
wire since task 08 and the console derived one for every frame it broadcast
without ever storing it; 0013 is where the wire and the store start agreeing.
**Every writer of a binding sets it** -- `RunEngine.bind_speaker` (the
`chat.bind` vote and the named half of the face binder), the face binder's
unnamed branch, and the console's relabel route -- because a column that is NULL
half the time is the same inert guard in a new costume; the reader fails closed
on a row that has none. The rows written before 0013 are backfilled with
`MAX(turn_seq) + 1` over the turns that existed when they were written.

**`speaker_bindings.face_id` has a writer.** Task 32 Part C.1. The column has
existed since the schema was laid down and nobody wrote it: `chat.bind` (the
Pi's ASD binder) and the console both write `name` only. When a voice turn
arrives while **exactly one** attentive person is in frame -- read from
`faces.json` under rules 12's 1.5 s window, by `enrol_face`'s own reader --
`RunEngine.bind_speaker_to_face` writes that person's pid to `face_id` with
`bound_by: "face"` and `confidence` = the unspent fraction of the 1.5 s window.
When the tracker has already resolved that face to a name, `name` is written
too and `label_for` reads it on the same turn's `user_message` frame; when it
has not, **`name` is not written at all** -- not as the pid (which would put
`p4f1a2` in front of a reader as a person's name) and not as NULL (which would
erase a standing binding, `Store.set` writing every column it is given). With
two or more faces in frame nothing is written: rules 12 binds direction of
arrival to a face, `body-protocol-v1` carries no bearing on `chat.send`, and a
guess there writes one person's name onto another person's voice in the table
`mind/intentions.speaker_is_ryan` reads. That case is left unbound and recorded
once per session in the `ledger` as `speaker_unbound`; a binding that is made
is recorded as `speaker_bound`, both under source `gateway`.

**`entities.label` is written only when there is a name.** Before task 32 Part B
`perception/room.py` wrote `label: entity.identity` on every row it published,
which is NULL for a stranger, on the `anon:<pid>` key -- which was then the row
`enrol_face` named, because it is the row `face_prototypes.person_key` joins to.
(Since task 34 Part C `enrol_face` names `id:<name>` instead and the bank is
joined through the pid; the rule below is unchanged and matters more, because
the retired `anon:<pid>` row must stay unlabelled.) `Store.set`
writes every column it is given, so the room heartbeat erased an enrolled name
within about five seconds. It now omits the column when there is no identity.
Nothing is lost: a row is keyed `anon:<pid>` *because* it has no identity, so on
that key the column was only ever writing NULL over NULL.

**`state.perception.persons`** -- the third row, and the one migration 0011 did
not anticipate. Writer `perception.persons`, key under the `perception.` prefix
the ACL already allows. `face_prototypes` holds the bank and
`entities.face_person_id` holds the pid, and between them there is nowhere to
put **`wake_fired`** -- which is the field that actually stops the robot
greeting someone twice (`docs/rules/perception.md` section 5, "One wake per
person"). Nor should there be: every `entities` column perception may write is
the room render's, written by `perception/room.py` every few seconds, and
whether a person has been greeted is not a fact about the roster. So the
per-person visit state -- what `state/persons.json` held in the old service
minus its vectors (rules 13) -- is one `state` row:

| key | type | meaning |
|---|---|---|
| `version` | integer | the payload's shape, `1` |
| `ts` | string | UTC ISO 8601 ms of the save |
| `theta` | number | the `ANON_THETA` the ledger ran at |
| `persons[]` | array | one object per person: `pid`, `entity_key` (`anon:<pid>`), `first_seen`, `last_seen`, `visit_start`, `last_matched`, `observations`, `wake_fired`, `wake_fired_at`, `prototypes` (the count) |

Every timestamp in it is **wall clock**, because every timestamp inside the
anonymous ledger is `time.monotonic()` -- the box's uptime, which means nothing
to the next process. The save converts through the one pair of readings it
took and the load converts back, which is what makes rules 5's "> 3600 s clears
`wake_fired`" and the 20 s dwell clock survive a restart instead of restarting
with it. Provisional clusters are deliberately not saved: rules 5 drops one
after 10 s unseen, so one that survived a restart would be a mint decision made
from evidence older than its own window.

**The 14-day drop is enforced at the READ, and the expired rows stay.** This is
the decision `0011`'s header left to task 32 Part A.2, and the store settles it:
there is no `delete` among the four methods, `acl.ClientAcl.check` refuses a
fifth rather than passing it through, `Store.day_boundary` is documented
"Deletes nothing", and `DELETE FROM` appears nowhere in `brain/` or `mind/` at
all. So the loader asks `face_prototypes` for `last_seen >= now - 14 days` --
precisely the range scan `face_prototypes_last_seen` exists for -- and a person
past that is never reconstructed, which is the same drop
`AnonLedger.consolidate` already performs in memory. The cost is recorded
rather than hidden: at most twelve rows of about 2 KB per person ever minted and
then unseen for a fortnight, so roughly 25 KB each, or 25 MB for a thousand
strangers. The day that matters, the answer is a brain-side compaction job with
the database open in-process -- a task, not a socket method.

**`quality`'s scale, fixed by Part A.2**: the Laplacian variance of the grey,
aligned **112x112** tile the embedding was taken from
(`perception/faces_stage.py:tile_sharpness`), in squared 8-bit grey levels,
unbounded. The old service's floors (40 anonymous, 100 known) are **not**
carried: they were measured on a differently-sized padded crop from a different
camera, and its own comment says the measure "scales ~quadratically with linear
resolution". Nothing in perception compares this column to a number today; six
real faces on this box measured 81 to 303 (`bench/32/gx10-1/quality-probe.json`),
which is the distribution a floor should be chosen from. The column still
carries no CHECK.

### The perception wake rows, and the brain's wake consumer (task 31 Part B.6)

Perception is a second process. It sees someone arrive and it must be able to
say so to a brain it cannot call into: no HTTP wake route exists, the socket
carries the four calls and no fifth, and every wake the brain runs today is an
in-process `engine.submit` (`docs/results/31-head-perception-slice-1.md` B.3.9).
**The transport is the `ledger`**, and these are the rows.

**The wake row** -- `source` `perception`, writer `perception.room`, written by
`perception/room.py`'s `LedgerWakeSink`:

| key | type | required | meaning |
|---|---|---|---|
| `event` | string | yes | `"wake"` |
| `kind` | string | yes | the wake vocabulary of `docs/rules/perception.md` section 7, and only that: `arrival:<name>` or `unknown:<pid>:dwell` |
| `at` | string or number | no | perception's own stamp. **Age is measured from the row's `ts` column**, which the store writes at the insert; a wake's own clock is the caller's and is not trusted for freshness |
| `event_type` | string | no | which of the four room events this wake belongs to, if perception knows. Absent ⇒ the consumer derives it from `kind` |
| `pid`, `identity`, `key`, `dwell_s`, `away_s` | | no | who and how long, per section 7 |
| `delivered` | boolean | no | perception writes `false`. A row that says `true` is not the consumer's |

**The room-event rows** -- same source and writer, one per emitted event, with
`event` one of the four types `docs/rules/perception.md` section 7 names:
`person.enter`, `person.leave`, `person.identity_resolved`,
`scene.lighting_change`, plus `at`, `key`, `identity`, `pid` and the event's own
detail. An event row that also carries a section 7 `kind` is a wake.

**The consumer** is the brain's scheduler job `mind_presence`
(`brain/mind_loop/presence.py`), every 10 s. It reads the perception rows past
its cursor, and for each one either submits a `Turn` with `trigger="presence"`
at admission priority **30** (`brain/turn/states.py`) on the main session, or
records why it did not. `person.leave` and `scene.lighting_change` **never**
wake the model; `person.enter` and `person.identity_resolved` wake it only when
the row carries a section 7 `kind`. **The row supplies the kind; the brain
writes the sentence** -- a row cannot supply the text that is spoken, and the
name or pid inside the kind is bounded before it is rendered.

**The delivery row** -- `source` `perception`, writer `brain.mind_loop`. The
ledger is append-only (rule 2), so "marked delivered" is a row and a cursor, not
an edit: `{event: "wake_delivered", at, wake_id, wake_event, kind, spoke, why,
run_id, admission}`.

**`state.mind.presence_wakes`** -- the consumer's cursor, writer
`brain.mind_loop`: `{ts, at, last_id, enabled, consumed}`. `last_id` is the
newest `ledger` id this brain has consumed; every perception row past it is
undelivered. It lives under `mind.` and is therefore **outside** what a
perception client may write (see rule 7), so nothing on the socket can rewind
the cursor and have a wake delivered twice. A brain that has never run the job
adopts the newest perception row id on its first tick rather than walking the
whole table.

`BRAIN_MIND_PRESENCE_WAKES` arms delivery and is **off by default**. Off, the
job still reads and reports and consumes nothing, so a row can be proved to be
minted and undelivered before anything is allowed to speak; a wake older than
120 s is consumed without being spoken, so arming never fires a backlog.

### `tool_calls`: what the six columns hold (task 12 Part B)

The table's shape needed no change: `brain/store/schema.sql` has declared
`run_id, name, arguments, result, ms, error` since migration `0001`, and the
live store at `~/.local/share/hexapod/hexapod.db` (schema 4, migrations 1, 2,
4) carries it column for column. **No migration was needed** -- `0005` was
taken afterwards, by `ledger.source`, not by this table. What follows is what the engine's tool loop puts in the six columns,
frozen so the console and the mind read the same thing.

| column | value |
|---|---|
| `run_id` | the run that made the call. There is **no `session_id` column**: RRRobot's row had one (`session.py:28-32`) and it is reachable through `runs` on the same `run_id`. |
| `name` | the tool the model asked for, **as it asked for it** -- including a name the registry does not have, so a hallucinated or withdrawn tool leaves a row rather than nothing. |
| `arguments` | a json column: the **parsed** arguments object, not the 80-character `k=v` preview RRRobot stored (`engine.py:1211`). The preview still exists and is the `tool_call` frame's `args` (`docs/contracts/body-protocol-v1.md` 4.4). Arguments that would not parse are stored as the raw string the model sent, with the reason in `error`. |
| `result` | a json column: whatever the executor returned. **A failed call still has a result**, `{"error": <the same text as the `error` column>}` -- that body is what the model is handed as the `tool` message, and the rule behind it is RRRobot's `registry.py:7-8`, "Executors NEVER raise into the stream". |
| `ms` | wall clock from the executor being entered to its result or its timeout, as an integer. `0` for a call that never reached an executor (an unknown tool, unparseable arguments). |
| `error` | `NULL` on success. Otherwise the message: `unknown tool: <name>`, `<ExcType>: <message>`, `<name> timed out after <n> s`, or `arguments are not JSON (...)`. A timeout is distinguishable by its text; the flag itself is on the ledger row, not here. |

The row is written **after** the call, because the result, the duration and
the error are three of its six columns. What RRRobot bought by writing it
before ("a wake claiming it acted with zero rows here is provably
confabulating", `engine.py:1214-1218`) is served by the `tool_call` frame,
which still goes to the body before execution. The consequence is stated
rather than hidden: a brain killed *during* a tool leaves no row for that
call.

One `ledger` row per turn that was offered tools, `source='gateway'`,
`event: "tool_loop"`, carries the per-turn totals: `tools_offered`,
`iterations`, `calls`, `ms`, `cap_hit`, `final_no_tools`, `max_iterations`.
`iterations` is the number of times tools ran and the turn re-opened, capped
at `REWRITE-PLAN.md` 6.1's eight; `final_no_tools` says the cap's last request
was issued with no `tools` field at all. A tools-free request answered with a
call anyway (brief 554) is followed by one more tools-free request, and both
of their calls count in `tool_deltas_dropped`; the row's keys are unchanged.

#### CHANGE-LOG for the `tool_loop` row, and the two gateway rows beside it

This paragraph is the ledger's only per-key contract, so it is also where a key
added to one of these rows is dated. The writer's own declaration is
`brain/row_keys.py:TOOL_LOOP_WRITES`, held to the emitted row by
`tests/rules/test_promise_history_cut.py`; **this list had drifted from it and
the drift is recorded here rather than quietly repaired**, because a reader of
an old row needs to know which keys its row can and cannot have.

**Already written and never listed above** (corrected 2026-09-25, no behaviour
change): `event`, `run_id` and `session_id` since task 12 Part B; `truncated`
(calls whose `arguments` would not parse, task 12 Part E turn 6); and task 73
Part A.1's three, live since **2026-09-23T11:17:39Z** — `tool_deltas_seen`,
`tool_deltas_dropped` and `request1_finish_reason`. A `tool_loop` row from
before that stamp has none of the last three, and their absence is not a zero:
`request1_finish_reason` is `None` for "nobody recorded why it stopped", which
is not `stop`.

**`opens_with_promise`, added 2026-09-25 (task 104 item 4).** A boolean:
`brain.context.history.opens_with_promise` — the same object task 73 D.1's fold
calls, evaluated by the turn engine on `run.text` at the instant the row is
written. It is one yes/no answer about the shape of the ROBOT's opening clause
and it carries no character of the reply, none of Ryan's words and nothing
about the scene. It exists so the promise-without-a-call rate stops being a
pass over `turns.text`, which is his conversation:
`opens_with_promise AND calls = 0` is the fault, in one query, over the ledger
alone. **Branch on KEY PRESENCE, never on `false`**: a row from before the
2026-09-25 restart does not carry the key, and `false` is a real verdict.

**`refused_read_only`, added 2026-10-14 (task 177, Ryan's decision 70).** An
integer: how many of this turn's calls were refused because the turn was one
the ROBOT started itself (`Turn.read_only` — the social bid, and the inner
voice's proposer if it ever runs again) and the tool asked for changes the
world. From this task every turn is OFFERED the whole registry, because the
tool list sits at the head of the chat template and a shorter head put the
robot's own turns in a different prefix family (5.8 s against 0.8 s, results
172); the read-only guarantee moved to `ToolRegistry.execute`, and this is the
number that makes the wall readable instead of a log line. `tools_offered`
therefore changes MEANING at the same restart — it reads 9 on bids where it
read 3, which is a counter changing under a fixed name and is why this entry
dates both. **Branch on KEY PRESENCE, never on `0`**: a row from before the
landing restart does not carry it, and `0` is a real verdict (no call was
refused).

**Two more gateway rows have no paragraph of their own and are dated here.**
`turn_request` (task 73 Part A.2, live since 2026-09-23T11:17:22Z) is one row
per request the turn engine sends, declared at
`brain/turn/rows.py:TURN_REQUEST_WRITES`; `history_reseed` / `history_summary`
are the history region's, written by `Brain._record_history_row`.

* **`turn_request.room_block`, added 2026-09-25 (task 104 item 4).**
  `{chars, sha, scene_chars, scene_sha}` — the `## Room model (live)` block as
  the FITTED tail carried it into that request, and the `Scene (vlm, …)` line
  inside it, each as a length and a 16-hex-character SHA-256 prefix. **Never
  the text**: the scene is what the camera saw of Ryan's room and the roster is
  who was in it, and `perception.gist_call` already records `chars` and never
  the sentence. `sha` is `null` when nothing was rendered, which is NOT the
  hash of `""` — a warm and a trimmed-away block are different facts. The
  scene is split out because `render_room` is never empty (every path, blind
  ones included, returns at least its header and a sentence), so `chars` alone
  separates nothing; the withheld Scene line does.
* **`turn_request.bid_cause`, added 2026-11-18 (brief 556).** `{at, state,
  text}` or `null`: the line telling the turn why the robot just moved on its
  own (`assembly.BID_CAUSE_SLOT`, `brain/social/last_bid.py:line`), as the
  fitted tail carried it whole -- `at` the kept act's `ts`, `state` its
  `last_bid` state (`want`, `cause`, `none`), `text` the line, which is the
  robot's own reason. `null` is "no line"; branch on KEY PRESENCE across
  the landing restart.
* **`turn_request.tail` and `turn_request.tools_sha`, added 2026-12-01 (brief
  724), and the `prompt_text` row.** `tail` is `{keep, messages}`: every
  message after the system message, verbatim, less the first `keep`, which are
  the previous request's of the same run (`rows.tail_record`). `tools_sha` is
  the tool definitions' sha, `null` when none were offered. The system message
  (the sealed prefix) and the tool list are stored ONCE each, by sha, on a
  `prompt_text` row `{event, kind: system|tools, sha, text, chars}` (the
  system sha is the one `messages[0].sha` already carries); the engine writes
  it the first time a request carries that sha. `rows.replay_request` puts a
  request back together and `body_sha` checks it. So the room block's text is
  now on the row inside `tail` (decision 107), while `room_block` itself stays
  a length and a hash. A text that looks like a credential
  (`rows.secret_shaped`) is withheld: `messages`/`text` `null` with
  `withheld: "secret-shaped"`. Branch on KEY PRESENCE across the landing
  restart: a row without `tail` can only be rebuilt, never replayed. **The
  LIVE session only** (`rows.REPLAY_SESSIONS`, `reachy`, about 17 MB a day):
  every other session's row (`reachy-iv`'s included) has `tail: null` and
  writes no `prompt_text`, keeping its shas. Nothing deletes these rows.
* **`history_reseed.promises_cut`, added 2026-09-25 (task 104 item 4).** The
  region's count of bare-promise turns task 73 D.1 did not carry, at that seal.
  It is **not** `dropped`, which is the ceiling shedding its oldest entries.
  The same number is in `turn_request.fold` from the same date, per request.
  Before this it existed only on `/health.history` as a per-process counter,
  so across 17 brain restarts the store held no evidence the fix had ever
  fired (`docs/results/104-promise-without-a-call.md` §5).

**`swallowed_exception` is written by BOTH processes, and `source` tells them
apart (perception's half added 2026-09-28).** The gateway's half is described
below; perception's is the same event name and the same seven-key arity, with
`source='perception'`, `writer='perception.swallow'`, and **`stage` where the
gateway has `session_id`** — the one field whose meaning is per-process, because
a tick has stages where a turn has sessions. Declared at
`perception/row_keys.py:SWALLOWED_WRITES`, written by `perception/swallow.py`'s
`SwallowRecorder`. So one predicate finds every swallowed exception in the robot:

```sql
SELECT source, json_extract(json,'$.site'), COUNT(*)
  FROM ledger
 WHERE json_extract(json,'$.event') = 'swallowed_exception'
 GROUP BY 1, 2;
```

* **The event name is one name in two files, by contract.** `brain` must not
  import `perception` and `perception` takes no dependency on `brain`, so the
  constant cannot be shared; `tests/rules/test_row_keys.py` holds the two copies
  equal, and names the six that deliberately differ with the reason each does.
* **Perception's seven `site` slugs** are `gist.busy.runs`, `gist.busy.state`,
  `gist.speech_busy`, `gist.room_active`, `ingest_head.idle.runs`,
  `ingest_head.idle.turns` and `ingest_head.fetch`. Each was chosen because it
  DECIDES rather than returning a value a caller can see: `gist.busy` answering
  BUSY on an unreadable store stops the gist stage and looks from outside like a
  quiet room, and `idle` answering "not assumed idle" makes a store that has
  been raising for an hour look like a robot that has been busy for an hour.
* **`since_start_s` is measured from `tick_started`**, the perception child's own
  start, as the gateway's is from `brain_started`.

**The gateway's half, added 2026-09-28.** One row per
exception caught by one of the brain's deliberate background `except Exception`
handlers, which swallow so that a failure behind the turn never costs Ryan a
reply: `event`, `ts`, `site`, `exc_type`, `exc_sha8`, `since_start_s` and
`session_id`, declared at `brain/row_keys.py:SWALLOWED_WRITES` and written by
`Brain._record_swallow`. It exists because on 2026-09-25 a `TypeError` in
`context/assembly.py` was swallowed 48 times over two days and the robot
answered nothing for six runs: the handlers were right, but a swallow left only
log lines, and this makes it a `select count(*)`.

* **The four `site` slugs** are `context.prefix_warm` (`_seal_before_warm`),
  `context.warm_outer` (`warm_prefix`'s outer handler, **whose `finally` sets
  `Brain.ready`** — a row here means the brain reported itself ready and served
  in that state), `history.reseal` and `history.reseed_row`. The first two are
  separate on purpose: both fired on the same exception on 2026-09-25, and a
  census that collapsed them would read one failure where two handlers
  swallowed.
* **`history.reseed_row` is the one to read beside a missing `history_reseed`.**
  A reseal that HAPPENS whose row fails to write leaves the step-line clause "a
  `history_reseed` row within 5 s of `brain_started`" reading ABSENT, exactly
  as a reseal that never ran does; those two want opposite repairs, and this
  row is what separates them.
* **`exc_sha8` is the first 8 hex of SHA-256 over `repr(exc)`, and the message
  is NEVER on the row.** `str(exc)` is a field we do not control and
  `reseal_history` sits on the history path, whose whole content is Ryan's
  conversation, so a `KeyError` from a text-handling line can carry a fragment
  of it. The hash answers "is this the same failure as the other 47" and
  carries nothing back; the message stays in `brain.log`.
* **`since_start_s`** is seconds from this process's `brain_started` row, so
  "the new child's first minute" is a WHERE clause on one row rather than
  arithmetic joining two tables by timestamp. **A failed write of this row
  itself is logged at ERROR**, never DEBUG, so an instrument that cannot write
  is still visible to a WARNING/ERROR count.

### `runs.gate`: the trace, and the admission marker (task 11 addendum)

`gate` is TEXT and its shape is a **space-joined list of `name:verdict`
tokens**, not JSON -- `rest:awake floor:shadow:margin:ambient addressing:open`
(before 643, a leading `presence:<word>` token; the room's word is now the
gate row's `detail.addressing.room`)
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

### `state.integration.<name>` rows (task 12 Part D)

One row per integration, keyed `integration.` plus the module's name --
`integration.home_assistant`, `integration.roon`, `integration.briefing`.
Writer `brain.integrations`, which is its **sole** writer. `REWRITE-PLAN.md`
6.1: "a status row the console and the self block can read."

| key | type | required | meaning |
|---|---|---|---|
| `name` | string | yes | the integration's own name; the key without the prefix. |
| `reachable` | boolean | yes | what the last probe found. The tool family is registered while this is true and withdrawn when it goes false. |
| `since` | string | yes | UTC ISO 8601 with milliseconds: when `reachable` last **changed**, not when it was last probed. |
| `last_error` | string or null | yes | why the last probe failed, or `null`. Never contains a token, a URL query or URL userinfo: `brain.integrations.base.sanitize_error` strips all three and caps the text at 200 characters, on the way *into* the row. `null` with `reachable: false` is an absence rather than a failure — the briefing with no sources configured. |
| `detail` | string | yes | one line for the console: what answered, or what is missing. Sanitised the same way. |
| `line` | string | yes | the sentence the Self block prints while this is unreachable ("Music control is unavailable: the Roon core is not answering."). It lives on the row so the block and the rendered `SELF.md` need no knowledge of what an integration is; the wording belongs to the integration's own module. |
| `family` | string or null | yes | the tool family this integration owns, or `null` when it owns none this slice (`briefing`, and any integration with no credentials). |

**The row is written only when it changes.** A reachable integration is probed
every 10 s (the backoff floor), and a write per probe would fire the rendered
view hook six times a minute per integration and would make `since` mean "the
last probe". So `updated_at` is the last time any field changed and `since` is
the last time `reachable` did. Liveness of the *probe* is the `jobs` row of
`integration_<name>`, not this row.

`ledger` carries one row per **transition**, `source = "integration"` (the
value the schema already allows), with `integration`, `reachable`, `was`,
`detail`, `last_error`, `family`, `probes` and `at`. Per transition and not per
probe, because rule 2 below never prunes it. The `integration_*` probe jobs are
declared `quiet` (`JobSpec.quiet`) for the same reason: they keep their `jobs`
row and write no scheduler history.

### `state.briefing.cache` and `state.mind.music` (task 18 Part D)

The two rows the "consult reachability first" jobs write. `REWRITE-PLAN.md`
6.4: "Music scrobbling and the briefing fetch are scheduler jobs that consult
the integration's reachability first and record 'skipped, unreachable' in the
ledger instead of failing." The reachability they consult is
`state.integration.<name>` above, which they only ever **read**.

**`state.briefing.cache`** — writer `brain.integrations`, written by the
`briefing_fetch` job (`17 */3 * * *`) on a successful fetch and never on a
skip, so a skipped fetch leaves the previous stamp in place and the night can
tell "stale" from "absent". Not under the `mind.` prefix: it is the
integration's row, and `mind/briefing.py` is its reader.

| key | type | required | meaning |
|---|---|---|---|
| `fetched_at` | string | yes | UTC ISO 8601 with milliseconds of the fetch that wrote the row. The nightly summary's freshness is this field's age. |
| `sources` | array of object | yes | one entry per configured source: `{source, ok, status, bytes, truncated, items}` or `{source, ok: false, error}`. `source` is scheme-and-host only — the path, query and userinfo are stripped, as they are everywhere else an integration writes (`sanitize_error`). |
| `items` | array of object | yes | the headlines, `{title, source}`, at most 20 per source and 100 in the row. Titles only: what the nightly summary needs from a feed is its headlines, and a body would put a stranger's prose in a `state` row. |
| `ok` | integer | yes | how many sources answered. `0` with a non-empty `sources` is "reached nothing", which reads as no news rather than as an error. |

**`state.mind.briefing`** — writer `mind.briefing`, written by the nightly
`briefing` faculty in **every** branch. That is discrepancy D10's correction:
today "a missing cache exits 1 with no write, a stale cache is used as-is".
`today` is the field `mind/becoming.py`'s `_news_lines` reads for the daily
digest's News row (`docs/rules/mind-faculties.md` s20, "first 3 lines, last 800
chars"), and it is one of exactly three values: the summary, `no news today`,
or s21's own sentinel `digest model unavailable`.

| key | type | required | meaning |
|---|---|---|---|
| `date` | string | yes | the target date, `YYYY-MM-DD`. Never `date.today()`. |
| `today` | string | yes | the summary, `no news today`, or `digest model unavailable`. |
| `status` | string | yes | `summarised` \| `no news` \| `unavailable`. |
| `why` | string | yes | "" when summarised; otherwise `no cache`, `no items`, `stale: <age>s > <window>s`, `cache has no fetched_at`, `held`, `no gateway`, or the error. |
| `fetched_at`, `age_s`, `fresh_s` | string/number | yes | the cache's stamp, its age at the summary, and the window it was judged against. |
| `items`, `sources` | integer | yes | how many headlines and sources the cache carried. |

**`state.mind.music`** — writer `mind.music` (the faculty) or
`brain.mind_loop.music` (the job). One row, four parts:

| key | type | required | meaning |
|---|---|---|---|
| `last` | object | no | the last track logged: `{at, artist, title, album, zone}`. `at` is a **local** ISO stamp, which is the field `music-scrobble.py:68` writes and the field s20's bug asked for as `ts`. |
| `recent` | array of object | no | the last 12 of those, for a reader that wants the day without a query. |
| `last_check` | object | yes | every fire writes it: `{at, status, reason, ...}` with `status` ∈ `scrobbled`, `no change`, `skipped`. |
| `last_skip` | object | no | the last refusal, kept separately so a skip does not erase what was playing. |
| `day` | object | no | the nightly faculty's summary of the target date: `{date, tracks, artists, rows, first, last}`. |

**The scrobble itself is a `ledger` row**, `source = "integration"` (the value
the schema already allows; migration 0008 adds the *faculty* sources and no
`music` or `briefing` one), `writer` naming the module, and
`{"event": "scrobble", at, artist, title, album, zone}`. One row per **track
change**, never per reading: "the scrobbler logs track CHANGES, not stops"
(s9, 2026-06-12). Every reader of the day's music — becoming's corpus s4.2 §4,
the daily digest's Music row s20, `mind.music.played` — reads `at`, and that
one agreement is s20's recorded bug fixed rather than carried.

**A skip is not a `ledger` row per fire.** `mind_music_scrobble` fires 103
times a day and, with no Roon core, refuses 103 times; rule 2 below never
prunes `ledger`. So the refusal goes to `state.mind.music.last_check` every
time and to `ledger` (`{"event": "scrobble_skipped", reason, detail, was}`)
only when the reason **changes** — the same per-transition shape
`state.integration.<name>` uses above, and for the same reason. The
`briefing_fetch` job records every skip, because eight fires a day is a record
rather than a flood.

### `jobs` rows the nightly window writes (task 18)

Additive, and no migration: the nightly window stamps **one `jobs` row per
(faculty, target date)**, keyed

```
nightly:<faculty>@<YYYY-MM-DD>        e.g.  nightly:becoming@2026-09-07
```

where the date is the *target date* -- the service day that just ended at the
04:00 boundary (`boundary_0400`; `docs/rules/brain-core.md` s9 D9), not the
night the window ran on. A window starting 01:45 on the 8th writes rows dated
the 7th.

The row uses the columns the table already has:

| column | what the window puts there |
|---|---|
| `key` | `nightly:<faculty>@<date>` |
| `schedule` | the window, `01:45-04:45` (`BRAIN_NIGHTLY_WINDOW`) |
| `misfire_policy` | null -- a faculty is not scheduled, the window is |
| `after_guards` (json) | the outcome: `{faculty, target_date, window, state, started, ended, ms, tier, priority, exit_code, detail, deps, outcome, gaps}` |
| `last_start`, `last_end` | the faculty's own start and end |
| `last_status` | `success`, `error`, `timeout` or `skipped` |
| `wall_cap_s` | that faculty's timeout, the one the pool killed it at |
| `running_pid` | null; the child is gone by the time the row is written |

`last_status == "success"` is the resume guard: a brain restarted mid-window
re-runs only the faculties whose row for that target date is missing or not
`success` (`mind/nightly.py`, `stamped`). This is the generalisation of
becoming's own re-run guard, which today only resumes a same-date rerun
(`docs/rules/mind-faculties.md` s4.4 and D4).

A row per faculty per date rather than added columns: a `target_date` column
would make `key` non-unique, which the schema forbids (`key TEXT NOT NULL
UNIQUE`), and a column per faculty is not expressible at all. The window job
itself (`nightly_window`, `nightly_resume`, `nightly_once`) keeps an ordinary
one-row-per-job entry written by the scheduler's own ledger.

**These rows are never pruned.** Fourteen faculties a night is about five
thousand rows a year, which is small; a reader that lists `jobs` for the
console should filter the `nightly:` prefix rather than assume one row per
job. Recorded as an open item in `docs/results/18-mind-slice-2.md`.

### `state` rows the mind writes (task 14)

Every row the mind owns is keyed `mind.` plus its name (`mind/common.py`,
`STATE_PREFIX`), so a reader can tell the personality's state from the brain's
at a glance. Writer `mind.<engine>` for the affect engines (Part A) and
`brain.mind_loop` for the inner voice (Part C). Two families of them are
frozen here because something outside the mind reads them: the console, and
`GET /health`.

**`mind.proposal.<row>`** — the inner-voice proposal spool, one row per
delivery row: `mind.proposal.moment`, `mind.proposal.reflective`,
`mind.proposal.ritual`. Replaces RRRobot's `state/iv_proposals/<uuid16>.json`
files. There are at most three, and that is the rule rather than an
implementation detail: `iv_proposal.py:339-348`, "the freshest proposal of a
row owns its one slot", which a keyed upsert *is*. An empty object is the
absence of a proposal (a `state` row is never deleted).

| key | type | required | meaning |
|---|---|---|---|
| `id` | string | yes | `p` + the millisecond stamp in hex. The identity a delivery is reconciled against. |
| `row` | string | yes | `moment` \| `reflective` \| `ritual`. The row this slot is, and what its TTL and dedup lookback are (`iv_proposal.py:41-49`). |
| `shape` | string | yes | `comment` \| `play` \| `do` \| `share-thought` \| `ask` \| `ritual-beat`. Picks the delivery directive. |
| `retagged` | boolean | yes | the proposer's `[tag]` moved it from the moment row to the reflective one, which prices it at the 600 s retag TTL rather than 1,800 s. |
| `proposal_text` | string | yes | what the proposer offered, at most 2,000 characters. |
| `observation` | string | yes | the wake text it was formed from, rendered under the block as "(it came from: …)". |
| `referent` | object | yes | `{tokens: [≤30], families: []}` — the anti-double-action dedup signal (`iv_proposal.py:124-133`). |
| `run_id` | string | yes | the **proposer's** run id, which is the identity the voiced gate matches on. |
| `ts` / `at` | number / string | yes | epoch seconds, and the same instant as UTC ISO 8601. |
| `expires_at` | number | yes | epoch seconds. A proposal at or past this is cleared when the spool is read; nothing sweeps it on a timer. |
| `declines` | integer | yes | silent declines so far. A reflective proposal dies at 2 (`RESPOOL_MAX_DECLINES`); a moment or ritual is consumed on any committed terminal. |

**`mind.agenda`** — what the robot means to raise, and when (task 137 E1,
`mind/agenda.py`; design 3.5's "subject, target, origin, best moment, shelf life,
optional must-by"). One row holding a list, not a table and not a row per item:
every mind faculty persists as one `state` row, and a table would put the item
list in front of the console and recall by default, which design 3.9 asks it not
to be. It is **not frozen** here — it is the mind's own, like the rows at the end
of this section — and it is described because migration 0019 writes it.

**It does not replace the spool above, and 0019 does not touch those three keys.**
Plan E1's "the proposal spool's rows migrate" was withdrawn as written: the spool
is the inner voice's live propose/pick/deliver path
(`mind_loop/loop.py:406,627,660,690,879`) and `rituals.spool_blocked`'s
double-greet guard reads `mind.proposal.ritual`, so moving those rows would change
the knob-off path at the restart that lands task 137. 0019 **copies** each
unexpired proposal in as an item with `origin` `spool`, back-dating `created_ts` to
`expires_at - 1800` so the item expires at the instant the proposal would have —
the carry-over must not extend a TTL. The three-key rule above stands unamended.

| key | type | required | meaning |
|---|---|---|---|
| `version` | integer | yes | 1. |
| `items` | array | yes | at most 24, oldest dropped. Each item is the row below. |
| `raised` | object | yes | item id → the local date (`America/Vancouver`) it was last raised. A DATE, not a stamp: the rule is "not again the same day", which is a question about the calendar and not a 24-hour window. |

Each item:

| key | type | required | meaning |
|---|---|---|---|
| `id` | string | yes | `origin:target:subject`, with `-` for an untargeted item. The target is in it because a want is about a person as much as about a subject: without it, one greeting wanted for two people collapsed to one id and one of them silently stopped being greeted. Nothing parses it back apart. |
| `subject` | string | yes | the producing faculty's own id, slugged, at most 48 characters. **Never a sentence**: an intention's `do` and its `quote` (Ryan's words) stay in that faculty's row, and a loom realization stays in its curiosity row. |
| `origin` | string | yes | `intention` \| `ritual` \| `becoming` \| `loom` \| `reverie` \| `spool`. Sets the shelf life and the value when the item does not ask. |
| `target` | string or null | yes | a roster key (`id:Ryan`), or null for an item about nobody in particular. A ritual's items carry null even when the ritual names a person: that faculty's vocabulary is `slug(name)` and the social layer's is the roster key, with no resolver between them, so the agenda does not invent the join. |
| `best_moment` | string | yes | one of the scene's five opening kinds, or `any`. A deliberate duplicate of `brain/social/rows.py`'s `OPENING_KINDS`, held equal by a test, because `mind/` imports nothing from `brain/`. |
| `value` | number | yes | design section 7's cost units: 4 to 12 by origin, and 30 for an obligation whatever its origin asked. |
| `shelf_life_s` | number | yes | derived from the producing faculty's own horizon — 14 days for an intention (`intentions.MAX_AGE_DAYS`), one day for a ritual and for the three nightly faculties, 1,800 s for a carried proposal. |
| `must_by` | number or null | yes | epoch seconds by which it must have been raised, or null. A missed must-by **expires** rather than being raised late. |
| `why` | string | yes | a slug, never a sentence; it rides the act row's `why`. |
| `created_ts` | number | yes | epoch seconds. Every age in the agenda is measured from this, never from the process's start and never from a literal — and re-offering an item keeps the original, so a faculty cannot extend an item's life by wanting it again. |

**`mind.need_lane`** — the drives' lane election, read by the Self block's
`Needs:` line, by the brief's `WANTING:` line and by the route's need gain.
Replaces `inner_voice.json`'s `need_lane` / `need_bands` / `need_routed`.

| key | type | required | meaning |
|---|---|---|---|
| `ts` | number | yes | epoch seconds of the election. |
| `lane` | string or null | yes | `connection` \| `stimulation` \| `growth`, or null below the 0.30 floor. |
| `why` | string | yes | `elected` \| `held` \| `stolen` \| `below floor`. |
| `lane_since` | number | yes | when the current lane was elected; the 300 s dwell is measured from it. |
| `levels` | object | yes | the **raw** drive levels per lane. The route receives these, not the discounted ones (`inner_voice.py:2793`). |
| `discounted` | object | yes | the same levels after the 1,800 s post-act cooldown. The election reads these. |
| `bands` | object | yes | `low` \| `moderate` \| `high` per lane, with the 0.70-on / 0.65-off hysteresis. |
| `acted_at` | object | yes | lane → epoch seconds of the last act that discharged it. |
| `routed` | boolean | yes | the elected lane is also in its high band. |

The other mind rows are `mind.mood`, `mind.soma`, `mind.robot_intent`,
`mind.taste`, `mind.taste_verdicts`, `mind.route`,
`mind.route_intents_durable`, `mind.rhythm_baseline`, `mind.rhythm_now`
(Part A), and `mind.drives`, `mind.utterances`, `mind.appraisal`, `mind.loop`,
`mind.pending_wake`, `mind.deliver_push` (Part C). They are the mind's own and
are not frozen here.

### `state` rows the nightly faculties write (task 18 Part B)

Same prefix, same rule: the mind's own rows, not frozen here, listed so a
reader of the store knows what a night leaves behind. Each is one row, and
each is the JSON file `docs/rules/mind-faculties.md` names it after.

| key | engine | shape |
|---|---|---|
| `mind.becoming` | `mind/becoming.py` | `{version, date, generated_at, digest, integrated{faculty: iso}, gaps{faculty: why}, persona}` -- s4.4's `state/becoming.json` plus `gaps` (D1's "record the gap", made durable) and `persona` (the digest says when it was written against the placeholder prompt files). `digest` is the eight fields of s4.3, and `mind/digest.py` is that schema as a type |
| `mind.daily_digest` | `mind/becoming.py` | s20's grounded block for the target date: `{date, rows{around, music, mood, news, objects}, line, quiet}` |
| `mind.opinions` | `mind/becoming.py` | s14's `{opinions{target: row}, archived[]}`, the nightly half only |
| `mind.rituals` | `mind/rituals.py` | s5's v2 `{version, rituals[], seen{person: {...}}, log[]}` |
| `mind.episodic` | `mind/episodic.py` | s6's L1/L2 `{version, episodes[], threads{}, marks[], lately, lately_line, last_thread_merge, last_heat_date}` |
| `mind.episodic_archive` | `mind/episodic.py` | s6's L3 `{chapters[], vivid_days[]}` |
| `mind.people` | `mind/people.py` | s7's v2 `{version, people{name: record}, forgotten[]}` |
| `mind.people_archive` | `mind/people.py` | s7's L3 `{archive{name: [facts]}}`, never auto-surfaced |
| `mind.intentions` | `mind/intentions.py` | s8's `{intentions[]}` -- the robot's own conditional intentions |

Two rows outside the prefix are read and written by these faculties and belong
to somebody else: `curiosity.<slug>`, which the people engine's C1→B2 seam
seeds under `note_curiosity`'s own key (the rule above -- "the model's
questions and the mind's must be one set"), and `fact.<who>.<kind>.<slug>`,
which `remember_fact` writes and the people curator adopts into a person's L2
facts. `mind.route_intents_durable` stays the route's row; becoming's `intents`
integrator reconciles it in place.

The per-faculty completion stamps are **`jobs` rows**, not `state` rows:
`nightly:<faculty>@<YYYY-MM-DD>` (`mind/nightly.py`, `stamp_name`), one per
faculty per target date, which is what makes resume-only-missing work across
dates (D4).

### Rendered views

`brain/context/views.py` writes seven files into the views directory beside
the store, from one hook on `state` and `entities` writes: `SELF.md` and
`ROOM.md` (task 08), and `BECOMING.md`, `PEOPLE.md`, `RITUALS.md`, `STORY.md`
and `INTENTIONS.md` (task 18 Part B). The last five render from the `mind.*`
rows above, and their contents are the rules' own: `RITUALS.md`
(`rituals.py:831-843`), `STORY.md` (s6: "lately, open/developing threads by
salience, last 14 days (⭐ at ≥0.7 or pinned), last 8 chapters"), and
`INTENTIONS.md`, which shows the robot's ledger and the durable one under two
headings because the whole difficulty with those two is that they share a
word. `BECOMING.md` and `PEOPLE.md` have no RRRobot original; they are the
night's digest with its stamps and gaps, and the L1 card per person with the
L2 facts under it -- never the L3 archive, which is "never auto-surfaced".

The rule that governs all seven is unchanged and is asserted:
`tests/rules/test_context.py::test_nothing_reads_the_rendered_views`. A
renderer that raises costs its own file and is logged; the other six still
render (contract rule 4, applied per view).

**Curiosities are NOT under the `mind.` prefix.** `note_curiosity` writes
`curiosity.<slug>` (`brain/tools/memory.py`), and the inner voice's curiosity
bubble writes the same key with the same shape, because the model's questions
and the mind's must be one set or `HOOKS:` shows half of them.

### `state.history.summary.<session>` (task 14 Part D.10)

One row per session, written by `brain.app.Brain._persist_summary` (writer
`brain.context.history`) whenever the `per_turn` history ceiling's summary
lands, and read back by `brain.context.history.HistorySource.adopt_summary` at
the first refresh of a fresh region. Its whole job is that a **restart does not
re-summarise**: Part E.2 kept the summary in memory only, so every start
rebuilt the region from `turns`, found it over the ceiling and paid Tier A for
the same condensation again (E.2.12.4) -- and on `reachy`, where the call never
completed, it paid a failing 30 s call every ~50 s for the life of the process
(D.9.6, defect D-D1).

| key | type | required | meaning |
|---|---|---|---|
| `session` | string | yes | the session the region belongs to; the same value as the key's suffix. |
| `text` | string | yes | the summary block's prose as it stands in the region: already collapsed one line each and clipped, so it is installed verbatim. The block's marker, note, register line and quoted replies are rendered around it and are not in this field. |
| `verbatim` | array of string | no | task 14 Part F.6: the robot's own last replies before the fold, at most two, each already collapsed and rendered as `label: "line"`. They are kept inside the summary block so a fold never leaves the prompt without a recent example of the robot's own voice (Part F.0). Absent on a row written before F.6, and on one whose region has not folded a reply yet; the region then adopts with none until its next fold. |
| `upto_row_id` | integer | yes | the highest `turns.id` the summary covers. On adoption the region's `last_row_id` moves to it, so those turns are never replayed. |
| `covered` | integer | yes | how many entries have been folded in, cumulative. `/health.history.summarised`. |
| `boundary_seq` | integer | yes | the `state.day_boundary.boundary_seq` the summary was written under. A row from another day is **not** adopted: the region resets on the boundary. |
| `chars` | integer | yes | `len(text)`, so a reader can size it without loading it. |
| `at` | number or null | yes | epoch seconds of the call that wrote it. |
| `summaries` | integer | no | how many summaries this region has installed. |

Nothing else reads this row, and losing it costs one summary call, not a
memory: every turn it covers is still a `turns` row, and the region is rebuilt
from those rows if the row is absent or from another day.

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
   The one exception (brief 551) is `set_if(table, key, value, *, expect,
   writer) -> bool`, `set` only if the row still equals `expect` (decoded
   column values, or None for "absent"): its SELECT and upsert are one
   `BEGIN IMMEDIATE` opened and closed inside that one synchronous call, so a
   second process's write cannot land between them. False means nothing was
   written and the caller re-reads.
   Its twin (brief 831, Ryan's "unless objects can be consistantly
   identified they should truely expire and be deleted") is
   `delete_if(table, {key: expect}) -> [keys deleted]`: the store's ONE
   delete, keyed tables only, each row deleted only if it still equals its
   `expect`, the chunk one `BEGIN IMMEDIATE`. It is not a socket method (the
   ACL still refuses a fifth), so only an in-process caller deletes: the
   nightly's `objects_expiry` and its one-time first run
   (`tools/repair_831_object_expiry.py`), object rows only.
6. `embeddings` rows are written only by the brain's recall module, after
   the source row exists, and carry its table and id.
7. **Every write over the socket is checked against the client kind's ACL**
   (`brain/store/acl.py`, task 31 Part B.6). The brain owns the database file
   and its own in-process writes are unchanged; the socket is the one write
   path it does not own, and before B.6 it carried no check at all -- a client
   could `set` `state.mind.proposal.ritual` and the robot spoke that text
   within about ten seconds (`docs/results/31-head-perception-slice-1.md`
   B.3.9). The rule table is (table, key-prefix, and since task 32 Part A.1
   column) per client kind. `perception` is the only kind on the socket:

   | table | may `set` | may `append` |
   |---|---|---|
   | `state` | `room_now`, `perception.*` (task 32 Part A.2 writes `perception.persons`) | -- |
   | `entities` | any key, with `kind` named on the write and one of `person`, `object`; columns `kind`, `label`, `x`, `y`, `z`, `yaw`, `frame`, `last_seen`, `confidence`, `source`, and `face_person_id` **on a person only** | -- |
   | `face_prototypes` | any key; columns `person_key`, `prototype_index`, `embedding`, `bucket`, `quality`, `first_seen`, `last_seen` | -- |
   | `ledger` | -- | yes |
   | `embeddings` | -- | yes |
   | everything else, `state.mind.*` included | no | no |

   The column list is an allow-list, so a column a later migration adds is
   closed until someone widens the rule. **`entities.enrolled_by` is not on it**
   and perception can never write it: the column records a decision a *person*
   made -- the model asked a name and heard an answer, or someone typed it into
   the console -- and the process holding the camera must not be able to claim
   it made that decision. That write belongs to the second kind:

   | kind | table | may `set` | may `append` |
   |---|---|---|---|
   | `enrolment` | `entities` | any key, `kind` person, columns `kind`, `label`, `enrolled_by` | -- |
   | `enrolment` | everything else | no | no |

   `enrolment` is `acl.ENROLMENT`. Task 32 Part B's `enrol_face` tool runs
   **inside** the brain, and the brain's in-process writes are not routed
   through this module (see the first paragraph of this rule), so that literal
   is the ceiling the tool holds *itself* to -- it calls `ENROLMENT.check`
   before its write -- rather than a wall the socket puts around it. If enrolment
   ever moves to its own process, `StoreServer(acl=ENROLMENT)` on that socket is
   the whole change.

   `get` and `query` are not restricted. A refused write is **refused and
   logged** -- one WARNING naming the method, the table, the key and the
   claimed writer, and a `WriteRefused` reply the client re-raises -- never a
   silent drop.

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
- Migration `0011` up on a version-10 fixture store keeps every `entities`
  row; a fresh database and a migrated one have the same columns and the same
  indexes on `entities` and `face_prototypes` (compared structurally, not as
  DDL text: a rebuilt table comes back from SQLite quoted, reindented and
  stripped of its comments). **There is no down-migration in this repo** --
  `brain/store/migrate.py` applies forward and otherwise only refuses -- and a
  test records that rather than leaving it to be discovered.
- The face bank's constraints: an upsert of slot 3 lands on slot 3, a
  thirteenth slot, a 384-d vector and a prototype belonging to nobody are all
  `IntegrityError`, a write of a slot writes the **whole** slot, and
  `enrolled_by` is a closed set.

  The 14-day drop has **no API**: there is no `delete` among the four methods
  and the socket ACL refuses a fifth rather than passing it through. The index
  makes finding the rows cheap; who reaps them is task 32 Part A.2's to decide.

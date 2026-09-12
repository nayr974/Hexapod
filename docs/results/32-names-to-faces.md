# Results 32: names to faces (Phase 4, slice 2), gx10-1

Brief: `docs/tasks/32-names-to-faces.md`. Raw under `bench/32/gx10-1/`.

## Part A.1 — the migration and the ACL (2026-09-12T05:54Z)

Committed at `be87219`, and its commit message is the record: migration
`0011_face_prototypes.sql` (**not** `0009` — that number was taken by task 20
Part A's `speech_outcome` and `0010` by its `source_proposal_run`, both applied
live on 2026-09-07; the brief was written off a `store.md` line that was true
when written and stale two tasks later, and that line is corrected). 99 tests in
`tests/contract/test_store.py` and `tests/rules/test_store_acl.py`. The live
store is at schema 10; `0011` applies on the next brain restart.

---

## Part A.2 — the anonymous ledger survives a restart (2026-09-12T06:15Z)

**The fault, in Ryan's words:** perception forgets everyone the moment it
restarts, so it re-greets a room it has already met. This is also task 31 Part
E's first gate.

### What was built

| file | what |
|---|---|
| `perception/src/perception/persons_store.py` | **new.** `LedgerStore.load` / `.save`: the bank to `face_prototypes`, the pid to `entities.face_person_id`, the visit and wake state to `state.perception.persons`. The monotonic↔wall conversion. The 14-day read filter. |
| `perception/src/perception/tick.py` | `_wire_encode` / `_wire_decode` (`{"$b64": …}`, both directions — `json.dumps` refuses `bytes`, so before this the keyed leg could carry every column of `face_prototypes` except the only one that matters). `build_stages` loads the ledger before tick 1, hangs the save on the consolidate pass, threads the store's `query` into the gallery, and returns a fourth element, the saver. `PerceptionTick(on_stop=)` saves **before** the `tick_stopped` row and before the sink is closed. |
| `perception/src/perception/persons.py` | `AnonLedger(now=)` seeds `_last_consolidate`; `on_consolidate` hook; `quality` on `Observation`, `Prototype`, `absorb` and the provisional tuples. |
| `perception/src/perception/faces_stage.py` | `tile_sharpness` (cv2, numpy fallback). `identify_stage` builds the aligned tile **once** and both embeds it and measures it. `FaceStage(query=)`. |
| `perception/src/perception/gallery.py` | reads `entities` **+ `face_prototypes`**, for a person row that carries a **label** and no other. `NO_ENROLMENT` rewritten — its first sentence had stopped being true. |
| `perception/src/perception/track.py`, `people.py` | `quality` rides beside the embedding from the crop to the prototype. |
| `perception/src/perception/replay.py` | the replay observer records the tick's `quality` values. |
| `tests/rules/test_perception_persist.py` | **new**, 20 tests. |
| `bench/32/gx10-1/quality_probe.py` | the two things `pytest` on this box cannot reach (below). |
| `docs/contracts/store.md` | `state.perception.persons`; what `first_seen`/`last_seen` mean on a prototype row; the reap decision; `quality`'s scale. |

### The gate: a restart with a person present mints no second wake

`test_a_restart_with_a_person_present_mints_no_second_wake`. One person dwells
past 20 s through the deployed stages (`PersonsStage` + `RoomStage`), is greeted
once, and the ledger is saved at stop into a real `brain.store.Store`. A second
process comes up **on a different monotonic base** — which is what
`time.monotonic()` does across a restart — loads the ledger before its first
tick, and the same person is still standing there. Result: the same pid, and no
second wake.

Three controls make the assertion mean what it says:

* `test_without_the_persistence_the_same_restart_greets_again` — the identical
  second run with the persistence off (what every perception process did before
  this part) mints a **new** pid and greets the same person a second time.
* the negative control inside the gate itself — clearing `wake_fired` on the
  reloaded ledger and running again **does** produce the wake, so the test is
  pinned to the field it names and not to some other accident of the reload.
* `test_two_people_keep_their_own_pids_and_their_own_wakes_across_the_restart`.

**It is a deterministic test, not a live measurement, and not a replay.** The
brief asked for it through C.3's replay machinery. The replay cannot express it,
for two independent reasons, both checked rather than assumed:

1. **No recorded sequence on this box contains a face.** Results 31, C.3:
   "Nothing here was recorded with a person in frame." Re-verified here —
   replaying `~/bench-archive/31/31-c3-one-person` (89.9 s, 720 ticks) produces
   `identify` n=240 at **0.000 ms** and `max faces 0`, exactly as task 31's own
   `bench/31/gx10-1/c3-decoder-cv2.json` did on the same sequence. The
   sequence's *name* describes what it was meant to capture; the orchestrator
   never cued the person.
2. **`--record` and `--replay` force the store sink OFF in code** (results 31,
   "why the tick's store sink is OFF for every cell"), so a replay has no store
   to persist into and `LedgerStore` refuses a sink with no `query`. That
   refusal is now visible on the replay's own `tick_started` row.

What the pixels would have added is also bounded, and this is the honest part:
because the vectors round-trip **bit-identical**, a reload cannot change a
cosine — the ledger after a restart computes exactly the numbers the same
process would have computed. What real frames would test is the *tracker's*
match rate on a moving person, which is task 31's question and is unchanged by
this part.

### The round trip is bit-identical, twice over

* Hand-built vectors, `test_the_prototypes_round_trip_bit_identical`:
  `restored.vector.tobytes() == original.tobytes()` for all twelve slots, plus
  bucket and quality.
* **Real AdaFace vectors**, `bench/32/gx10-1/quality-probe.json`: six faces
  embedded on the TensorRT engine, saved and reloaded through a scratch
  `Store`, `"bit_identical": true`, `"wake_fired_survived": true`.

Timestamps do **not** round-trip exactly and are not claimed to: they go through
UTC ISO 8601 with milliseconds (the store's format) and through a
monotonic↔wall conversion, so they come back to the millisecond on the new
process's clock. Nothing reads a prototype's `ts` as a gate; every gate is a
cosine, and those are exact.

### The 14-day drop: enforced at the read, rows left in place

`0011`'s header left the decision open. The store settles it: no `delete` among
the four methods, `acl.ClientAcl.check` refuses a fifth rather than passing it
through, `Store.day_boundary` is documented "Deletes nothing", and
`grep -rn "DELETE FROM" brain/ mind/` returns **nothing at all**. So `load` asks
`face_prototypes` for `last_seen >= now - 14 days` — the range scan
`face_prototypes_last_seen` was indexed for — and an expired person is never
reconstructed, which is the same drop `AnonLedger.consolidate` already performs
in memory. Rejected alternatives: there is no tombstone column on this table,
`embedding` is `NOT NULL CHECK (length = 2048)` so a row cannot be blanked, and
writing a zero vector to mean "deleted" puts a lie in a column whose only
consumer is a cosine.

**The cost, recorded rather than hidden:** ≤ 12 rows × ~2 KB per person ever
minted and then unseen for a fortnight — ~25 KB each, ~25 MB for a thousand
strangers. `test_the_fourteen_day_drop_is_enforced_by_the_loader_and_the_rows_stay`
asserts both halves, including that the row is still there.

### `quality`: Laplacian variance of the aligned tile, and no floor

The measure is the old service's, ported verbatim
(`~/Repos/RRRobot/service/app/presence.py:866-868`): grey, 4-neighbour
Laplacian, variance. What is **not** ported is either floor (40 anonymous, 100
known): those were measured on that service's variable-size padded crop from a
different camera, and its own comment says the measure "scales ~quadratically
with linear resolution (30 × 1.8² ≈ 100)". A detection floor does not travel
between boxes.

Two deliberate differences, both improvements for this column's purpose:

* **The aligned 112×112 tile, not the crop.** Fixed size, so the resolution
  term the old note had to correct for disappears and one number is comparable
  across frames, distances and input sizes.
* **It is a record, not a gate.** Nothing in perception compares it to a
  number. It is written so the distribution on *this* box can be read off the
  rows before anyone picks a floor — which is also why `0011` put no CHECK on
  the column.

Measured here, `bench/32/gx10-1/quality-probe.json`, six real faces
(InsightFace's own sample at 1920×1080, already on the box from task 31 B.1),
SCRFD + AdaFace on TensorRT 11.3:

| face | bbox px | detector score | `quality` (cv2) | numpy fallback | Δ |
|---|---:|---:|---:|---:|---:|
| 0 | 148.7 | 0.858 | 177.94 | 168.23 | −5.5 % |
| 1 | 140.4 | 0.857 | 205.90 | 196.94 | −4.4 % |
| 2 | 153.0 | 0.856 | **81.30** | 75.03 | −7.7 % |
| 3 | 159.8 | 0.850 | **303.28** | 291.95 | −3.7 % |
| 4 | 167.4 | 0.790 | 198.19 | 192.72 | −2.8 % |
| 5 | 168.3 | 0.742 | 299.55 | 289.30 | −3.4 % |

min 81.3, p50 202.0, max 303.3. The fallback reads 2.8–7.7 % low because
`cv2.Laplacian` replicates the border and the numpy path convolves the interior
only; the deployed path is always cv2 (the unit's overlay carries it) and the
fallback exists so the module stays importable in the brain's venv, which has
none. **Do not read the spread of six faces in one stock photograph as this
box's operating distribution** — it is the first evidence that the number has a
usable scale, not a tuning set.

### The gallery was empty by construction, and is not any more

`faces_stage.py:175` was `load_gallery()` — **no query callable** — so
`gallery.py` took its `if query is None` branch on every run this repo has ever
made and the store was never asked anything. `build_stages` now passes the
sink's `query`. `load_gallery` reads `entities` of kind person and then one
`face_prototypes` read for the keys that carry a **label**; an anonymous bank is
never a gallery entry, because a `Gallery` match sets `Track.label` and
`status = known` and the label would be the key — the robot would greet people
as `anon:5f3a1c`. `NO_ENROLMENT`'s first sentence ("`entities` has no embedding
column") is false as of `0011` and was rewritten; what is still true is that
nobody has been named.

### Two things found on the way

* **An ACL refusal costs two calls, not one.**
  `StoreSocketLedger._write_call` retries a write once on `OSError`, and a
  refusal arrives as one — the wire gives the client an error type it cannot
  tell from a socket that went away. So a refused write is attempted twice,
  logs twice server-side, and counts one client-side failure. Pinned in
  `test_the_acl_still_refuses_the_column_that_claims_a_person_was_named`.
* **The consolidate pass fires on tick 1 unless it is seeded.**
  `AnonLedger._last_consolidate` defaults to `0.0` while `now` is
  `time.monotonic()` (the box's uptime, a number in the thousands). Harmless
  while the pass only merged an empty person table; with the save hung off it, a
  run would write the ledger it had just loaded back over itself before seeing a
  face. `PersonsStage` now seeds it; `test_the_save_happens_on_the_sixty_second_pass_and_not_on_the_first_tick`.

### Commands and output

```
$ pgrep -a pytest          # empty: the box's concurrent-suite rule
$ uv run pytest tests/rules/test_perception_persist.py \
    tests/rules/test_perception_room.py tests/rules/test_perception_faces.py \
    tests/rules/test_perception_tracker.py tests/rules/test_perception_ingest.py \
    tests/rules/test_perception_replay.py tests/rules/test_perception_faces_feed.py \
    tests/rules/test_store_acl.py tests/contract/test_store.py
293 passed, 1 skipped, 2 warnings in 2.65s
```

(20 of those are the new file. `make test` was not run — concurrent pytest
suites deadlock on this box.)

```
$ PERCEPTION_MODEL_DIR=/home/ryan/models/hexapod/31 PERCEPTION_DECODER=cv2 \
  uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 \
    --with opencv-python-headless==5.0.0.93 \
    --with tensorrt==11.3.0.99 --with cuda-python==13.4.1 \
    perception-tick --replay ~/bench-archive/31/31-c3-one-person --report ...
replay 31-c3-one-person: 720 ticks, 89.9 s recorded, replayed in 4.3 s (21.0x real time)
  pass 1   fail 0   not-exercised 4   cannot-assert 6
```

Unchanged against task 31's run of the same sequence (`detect` p50 4.413 ms vs
4.303 ms; zero faces both times), which is what says the new `identify_stage`
path did not disturb the deployed one.

```
$ ... python bench/32/gx10-1/quality_probe.py \
    --frame ~/bench-archive/31/t1-1920x1080.jpg \
    --out bench/32/gx10-1/quality-probe.json
6 faces, 6 embedded, every embedding 512 float32 / 2048 bytes / norm 1.0
round_trip: bit_identical true, wake_fired_survived true
```

```
$ uv run python -c "import brain.app"          # ok
$ uv run python -c "import onnxruntime as ort; print(ort.get_available_providers())"
['AzureExecutionProvider', 'CPUExecutionProvider']      # CPU only, live venv intact
```

### What the next restart will do

The brain and perception run from this working tree. On the next brain restart
`0011` applies; on the next perception restart the tick loads the (empty)
ledger, asks the store for a gallery, and starts banking prototypes. Until the
brain has restarted, `face_prototypes` does not exist in the live store: the
gallery read and the ledger load both catch that and say so on the run's own
record, and each save attempt logs one refusal per 60 s pass rather than
costing a tick.

### Not done here

Part A.2 only. No live run, no wakes armed, nothing touching session `reachy`;
Part D.2 is the live check and needs Ryan present. Nothing committed.

## Part B — enrolment by conversation, with a confirmation (2026-09-12T06:39Z)

Parts B.1, B.2 and B.3, plus the Part D.1 items that belong to them. Nothing
committed, nothing restarted, no wake armed, session `reachy` untouched.

### The brief is wrong about the transport, and this is the third time

B.1: "the tool asks perception over the socket for the pid of the single unknown
person currently attentive". **There is no such socket.** `docs/rules/perception.md`
section 14 dropped the FRS HTTP service and put nothing in its place; perception
is a *client* of the brain's store socket and listens on nothing. Verified:
nothing under `perception/` binds or listens.

What is used instead, and it needs no new transport at all:

| | what it is | why / why not |
|---|---|---|
| **`faces.json`** — used | `perception/faces_feed.py`, atomic write every tick to `$XDG_RUNTIME_DIR/hexapod/faces.json`; per face `track_id, status, label, pid, attentive, bbox, landmarks`, top-level `ts` in epoch seconds; `STALE_S = 1.5` | 1.5 s **is** rules 12's staleness rule, and is the same number `brain/console/api.py:FACES_STALE_S` already refuses to serve past. The tool reads the document the Pi reads. |
| `state.room_now.roster[]` — rejected | has `key, identity, pid, status, attentive, ...` | written on a **5 s heartbeat** (`room.py:HEARTBEAT_S`), so it can be 5 s old on a perfectly healthy tick and cannot satisfy a 1.5 s rule. |
| a new socket — rejected | — | a second transport for a fact already published. |

The write goes back through the store, which keeps one writer per artefact.

### Two real defects found on the way, both of which made the design impossible

**1. The room heartbeat erased the name within five seconds.**
`room.entity_rows` built every row with `"label": entity.identity` — NULL for a
stranger — and `Store.set` writes every column it is given. The enrolment label
goes on `anon:<pid>`, because that is the row that owns the prototype bank
(`load_gallery` joins `face_prototypes.person_key` to the entity key), and that
is exactly the row the room writer republishes every 5 s. So the name would have
survived one heartbeat. Fixed: the column is written only when there is an
identity. Nothing is lost — a row is keyed `anon:<pid>` *because* it has no
identity, so on that key the column was only ever writing NULL over NULL. Pinned
by `test_the_room_writer_no_longer_erases_a_name_it_did_not_write`, which also
asserts the old shape's behaviour against real SQL.

**2. The gallery was read once per process and never again.**
`FaceStage.__init__` called `load_gallery(query)` and nothing else ever did, so a
name written mid-session could not reach `Gallery.match` **until the next
perception restart** — which would have made Part D.2's live check meaningless.
Fixed with `FaceStage.reload_gallery()`, chained to the existing 60 s consolidate
pass (`tick.consolidate_hook`), **after** the ledger save, so the pass that banks
a person is the pass that can name them. It is not on the tick: two store queries
at up to ~25 ms each (task 31 B.3) is a fifth of a 125 ms tick, eight times a
second, for a row that changes when a human says their name. A reload that comes
back empty is refused rather than applied, because `load_gallery` returns an
empty gallery when the store cannot be read and a swallowed failure would
silently un-know everyone mid-run.

**So: the name reaches perception's gallery within the session, within 60 s of
the confirmation — not at the next restart.** That is the answer to the question
that decides whether the live check means anything.

### Where "provisional" lives, and why it is not `enrolled_by`

`entities.enrolled_by` is CHECK-constrained to `conversation`/`console`/NULL, so
a third value is not available — but that is the small reason. The real one: a
provisional name **must not be in `entities.label` at all**, because
`load_gallery` treats every non-empty label as an enrolment. A provisional label
would *be* a label, and "Rich" for "Reachy" would have become a name from one
utterance, which is the exact failure B.2 exists to prevent.

So the provisional name lives in the brain, in one `state` row,
`enrolment.provisional` (`pid -> {name, pid, entity_key, session_id, run_id, at,
expires_at}`), written in-process by `brain.tools.enrolment`, and `entities` is
written **only on confirmation**. `enrolled_by` is then the honest thing it was
defined to be: a column that records a decision a person made, written at the
moment they made it. Three properties fall out and need no extra machinery:
"dropped if not confirmed" is free (it was never a label); the confirmation is
refused when its `run_id` equals the proposing run, so one utterance can never
enrol; and the room block renders a pending name as **"probably Ryan"** and
nowhere else.

### The sharpness floor: declined, with the numbers

The old service's usable-crop gate (`~/Repos/RRRobot/service/app/presence.py:860-871`,
read-only, cited) is sharpness ≥ 40, detector ≥ strict−0.2, eye angle ≤ 45°,
yaw ≤ 0.6. **Three of the four are already applied, and earlier**, by
`Detection.identifiable`: a face failing roll, yaw or score is never embedded at
all, so it can never reach a bank and never reach this tool.

The fourth, sharpness, gets **no floor here**, for three reasons and not for
timidity:

1. **The tool does not choose a crop.** The old service enrolled from ONE crop
   and needed a floor to reject a blurred one. Here perception has banked up to
   12 prototypes bucketed by brightness, yaw and roll over many frames (rules 5)
   and the tool names *that bank*. A per-frame floor is not a gate on the thing
   being named.
2. **`faces.json` carries no `quality` field and must not gain one.** Its seven
   per-face keys are the deployed Pi client's parse list; the compatibility claim
   is pinned by a test (`faces_feed.FACE_FIELDS`).
3. **The numbers do not support a floor.** Part A.2 measured six real faces on
   this box at min **81.3** / p50 **202.0** / max **303.3** on the fixed 112×112
   aligned tile (`bench/32/gx10-1/quality-probe.json`). Every one clears the old
   40 and the old 100. A floor fitted to a sample with **no negatives in it** is
   fitted to nothing: it would reject none of the six, and nobody has yet
   measured what a blurred face scores on this geometry. Part A.2's reason for
   carrying the operator and neither floor stands.

What is reported instead is `banked_prototypes`, the `face_prototypes` row count
for that person — **reported, never gated**, because perception saves the bank on
its 60 s pass, so a person named in their first minute legitimately has zero rows
yet and must still be named. The pass that banks them is the pass that reloads
the gallery, so nothing is lost by not gating.

### B.3: what the wake actually says

Not `arrival:ryan`. `perception/people.py:_maybe_arrival_wake` builds
`f"arrival:{entity.identity}"`, and `entity.identity` is the gallery label
**verbatim** — so an enrolled label `Ryan` gives **`arrival:Ryan`**, and the case
is the enrolled name's; nothing lowercases it. The consumer is
`brain/mind_loop/presence.vocabulary`, which produces
`[camera-presence] Ryan just arrived.` + `Greet Ryan …`. What it replaces is
`unknown:<pid>:dwell` (`persons.Wake.kind`) → `Someone you do not recognise …
[LOOK:<pid>]`, which is what Ryan got on 2026-09-11.

**A consequence worth naming**: `presence.NAME_RE` bounds what may be spoken —
at most three words, each starting with a letter, ≤24 characters, letters/digits/
apostrophe/hyphen. A name outside it makes the wake *silently unspeakable*:
`vocabulary` returns None, the row is consumed and nothing is said. So
`enrol_face` validates against the same regex before it writes anything, and a
test pins the two patterns equal.

### What was built

| file | what |
|---|---|
| `brain/src/brain/tools/enrolment.py` | new. `FAMILY = "enrolment"`, one tool `enrol_face(name, confirmed)`, fail-soft plain dicts throughout |
| `brain/src/brain/tools/config.py` | `CORE_FAMILIES` gains `enrolment`; three knobs (`BRAIN_ENROLMENT_FACES_PATH`, `_STALE_S`, `_PROVISIONAL_TTL_S`) |
| `brain/src/brain/tools/families.py` | `_BUILDERS["enrolment"]`, needs `store` |
| `brain/src/brain/context/blocks.py` | `render_room(..., provisional=)`, `_entity_line` renders `probably <name>` |
| `brain/src/brain/context/assembly.py` | `LiveBlockSource._provisional`: one `get` of `enrolment.provisional`, expiry filtered |
| `perception/src/perception/room.py` | `label` written only when there is an identity (defect 1) |
| `perception/src/perception/faces_stage.py` | `reload_gallery()`, `gallery_reloads` counter (defect 2) |
| `perception/src/perception/tick.py` | `consolidate_hook(...)` — save, then reload — extracted as a named function so it is testable on a box with no models |
| `deploy/brain.env.example`, `prompts/TOOLS.md`, `prompts/AGENTS.md`, `docs/contracts/store.md` | the knobs, the model's routing, the state row |
| `tests/rules/test_tools_enrolment.py` | new, 47 tests |

The ACL is honoured from inside: `ENROLMENT.check("set", ...)` is called
immediately before the entity write, which is Part A.1's instruction, and a test
asserts the write that was actually made passes that check and that
`face_person_id` next door is still refused.

### Commands and output

```
$ pgrep -a pytest                              # empty
$ uv run ruff check .
All checks passed!
$ uv run pytest tests/rules/test_tools_enrolment.py -q
47 passed

$ uv run pytest tests/rules/test_tools_enrolment.py tests/rules/test_tools_families.py \
    tests/rules/test_tools_memory.py tests/rules/test_tool_loop.py tests/rules/test_context.py \
    tests/rules/test_self_block.py tests/rules/test_perception_room.py \
    tests/rules/test_perception_persist.py tests/rules/test_perception_faces.py \
    tests/rules/test_perception_faces_feed.py tests/rules/test_perception_tracker.py \
    tests/rules/test_perception_replay.py tests/rules/test_perception_ingest.py \
    tests/rules/test_store_acl.py tests/rules/test_mind_presence_wakes.py \
    tests/contract/test_store.py tests/contract/test_console_api.py tests/rules/test_gates.py
781 passed, 5 skipped in 11.09s

$ uv run python -c "import brain.app"          # ok
$ uv run python -c "import onnxruntime as ort; print(ort.get_available_providers())"
['AzureExecutionProvider', 'CPUExecutionProvider']      # CPU only, live venv intact
```

Three existing tests were updated rather than worked around, and each is a real
statement about the change: `test_all_four_families_register…` became
`…all_five…`; `test_the_four_slow_core_tools_are_the_announced_ones` gained
`enrol_face` among the quiet ones; and
`test_a_present_person_writes_an_entity_row…` now asserts `"label" not in row`
instead of `row["label"] is None`. Reverting the `room.py` fix makes the last two
of those fail, which was checked.

### Not done here

Part B only. No live run and no wakes: Part D.2 speaks to Ryan and is his window
to give. Part C (the speaker binder and the render's "one person not yet
introduced") is not in this scope, nor is C.2's render test or D.3's cost pass.
Nothing committed, nothing pushed.

---

## Part C — the speaker binder, and the sentence that did the asking (2026-09-12T08:10Z)

Two things, and the second is the one Ryan will notice.

**C.1** makes "I'm Ryan" evidence about *the person in front of the camera*.
Before it, the turn carried a diarizer tag (`speaker_0`), the room carried a pid
(`anon:9636da`), and no row in the store said they were the same human.

**C.2** deletes the sentence that made the robot ask his name on every turn. It
read

```
Seen 2 s ago. 1 person (0 known, 1 unidentified).
```

and it was in front of the model on every voice turn of 02:37Z. **Nothing
instructed the robot to ask.** A grep of `prompts/` for a standing instruction
to ask for names finds none — the only line on the subject is Part B's own
routing line in `TOOLS.md` ("Someone you don't know tells you their name →
`enrol_face` …"), which is reactive and fires only after a name has been
offered. `AGENTS.md` line 121 says "never a stranger" about the *With you:*
line, and line 155 lists `[camera-presence]` among the wake tags; neither asks
for anything. The standing count did the work of an instruction on its own:
told once a turn that there is one unidentified person here, a model does the
obvious thing, and it does it again next turn because *the sentence has not
changed*. He answered; the sentence did not change; it asked again.

### The new head, in full

| room | head line |
|---|---|
| nobody | `Seen 0 s ago. The room is empty.` |
| one stranger | `Seen 0 s ago. One person not yet introduced is here.` |
| that stranger, mid-enrolment | `Seen 0 s ago. Probably Ryan is here.` |
| enrolled | `Seen 0 s ago. Ryan is here.` |
| Ryan plus a stranger | `Seen 0 s ago. Ryan and one person not yet introduced are here.` |
| two strangers | `Seen 0 s ago. Two people not yet introduced are here.` |
| `people: 2`, one name published | `Seen 10 s ago. Ryan and one other are here.` |

Small numbers are words, so the line reads as prose and not as a tally. Names
are capped at `ROOM_MAX_NAMES = 4` and the rest become "and N others" — four,
not six, because the head is charged to the same `ROOM_BUDGET_TOKENS` 110 as
the roster under it, and at six a twenty-person room spent enough of the budget
on names that the `(N more not listed.)` line stopped fitting. That was
measured, not guessed, by the existing budget test.

### The render reconciles two sources, and it has to

`room_now.people` / `.unknowns` are perception's and are authoritative on **how
many** are in view. The `entities` rows are what can put a **name** on those
slots — and they are *ahead of the counts* at exactly the moment that matters:
`enrol_face` writes `entities.label` the instant the person confirms, and
perception's own `room_now` does not learn the name until its gallery reload,
**up to 60 s later** (Part B). Without the reconciliation the block would go on
calling Ryan an unidentified person for a minute after the very moment it was
supposed to stop. So the head fills perception's slots from the freshest
`entities` rows, charging a found name to an unknown slot first.

`ROOM_PRESENT_S = 15.0` (three of perception's 5 s heartbeats) bounds which
rows may be used. It is not tidiness: `entities` rows are **never deleted** —
there is no delete among the store's four methods and the ACL refuses a fifth —
so the table holds every `anon:<pid>` the robot has ever met, and without the
window a stale row carrying a name could be matched to a stranger standing in
the room today. A test pins that (`…_a_name_on_a_row_nobody_has_seen_for_an_hour_names_nobody`).

### C.1: the pid's column finally has a writer

`speaker_bindings.face_id` has existed since the schema was laid down and
**nobody wrote it**: `chat.bind` (the Pi's ASD binder) and the console both
write `name` only. It is the pid's column and this is its writer.

* `face_id` is **always** the pid — that is the binding the brief asks for.
* `name` is written **only** when the tracker has already resolved that face to
  a name (`faces.json`'s per-face `label`, set from the gallery). `label_for`
  then reads it on the same turn's `user_message` frame, which is why the bind
  happens in `_drive` *before* `_persist_user_turn`: the binding's `seq_floor`
  is then this turn's own sequence.
* When there is no name, `name` is **not written at all** — not as the pid
  (which would put `p4f1a2` in front of a reader as a person's name, through
  `label_for` and a `speaker_relabel` frame) and not as NULL (which would erase
  a standing binding: Part B's defect 1 in another table). A test pins that a
  console-set name survives an unnamed face binding next to it.

`turns.speaker` is untouched: it holds the raw diarizer tag by contract and the
name is resolved at render time.

An unchanged binding is not rewritten and not re-broadcast — RRRobot's own
binder deduped the same way (`robot/src/rrrobot/binder/asd_binder.py:191`,
`self._last_sent.get(speaker) != label`, read-only, cited not ported).

### Two people in frame: nothing, and why that is the answer

Rules 12's binding is **DoA-to-face** — the utterance's direction of arrival
intersected with the face at that bearing. **The Pi does not send a direction of
arrival.** `docs/contracts/body-protocol-v1.md` sections 3 and 4 list every
inbound frame and every field of `chat.send`; there is no bearing, angle or DoA
among them, and `brain/body/server.py` reads `text`, `speaker`, `speaker_epoch`,
`client_msg_id`, `system_context`, `supersedes_run_id` and nothing else.

With two faces and no DoA there is no fact to bind on, only a guess, and a wrong
guess writes one person's name onto another person's voice in the table
`mind/intentions.speaker_is_ryan` reads to decide whether the speaker is Ryan.
So it is left unbound and recorded: a `ledger` row `speaker_unbound` (source
`gateway`) carrying the reason in full, **once per session** rather than once
per turn, because the condition holds for as long as two people stand there. A
binding that is made is recorded as `speaker_bound` on the same source, so Part
D.2's live run can read every step off the rows.

### Confidence: a convention, said to be one

The brief asks for "the confidence rules 12's staleness rule gives". **Rules 12
gives a threshold and no number** — `docs/rules/perception.md` section 12 has
"snapshot stale after `1.5 s`" and "DoA-to-face speaker naming (stale 1.5 s)",
and nothing else. So the mapping from age to confidence is chosen here and
recorded as a convention rather than passed off as a measurement: the unspent
fraction of the window, `1 - age / 1.5`. Monotone in the only quantity the rule
supplies; 1.0 for a snapshot taken this instant. Nothing gates on the value
today — the console and a person read it, not a branch.

### Part B's reader was reused, not rebuilt

`enrolment.read_feed` is the whole of "can I see anybody right now": the three
failures kept apart (no file / not JSON / stale), the 1.5 s window, the sentence
to say. The binder imports it unchanged. `attentive_unknowns` was refactored
into `attentive_people` (every attentive face with a pid, `label` carried
through) with `attentive_unknowns` as a one-line filter over it, because the two
consumers want opposite halves of the same list: the tool wants the people it
does not know, the binder wants everyone in frame — a room holding one stranger
and one Ryan is two people, and the binder must refuse it. One reader, one
freshness rule, one parser.

`brain.turn.engine` already imports `brain.tools` (`ToolContext`), so this adds
no new package dependency and no import cycle.

### The cost on the turn path

The read is synchronous, on the event loop, in `_drive` — no `to_thread` hop,
because the ordering matters (the bind must land before the turn row) and the
document is a few hundred bytes on tmpfs. Measured on this box, 2,000 reads of
a one-face `faces.json` through `FaceSpeakerBinder.look()`:

```
look(): n=2000 p50=0.010 ms p95=0.011 ms max=0.076 ms
```

Against a turn that takes hundreds of milliseconds to first token, that is
nothing. Everything in the path is guarded: an unreadable feed, a refused store
write and a failed ledger row each cost the binding and never the turn, and a
test drives a turn with no `faces.json` at all and asserts the run still ends
`final`.

### What was built

| file | what |
|---|---|
| `brain/src/brain/turn/binder.py` | new. `FaceSpeakerBinder`, `decide()`, `Decision`, `confidence_for()` — the rule, and no store |
| `brain/src/brain/turn/engine.py` | `face_binder=` (default `None` = the old behaviour exactly); `bind_speaker(..., face_id=)`; `bind_speaker_to_face`, `_record_face_crowd`, `_face_ledger`; one call in `_drive` before `_persist_user_turn` |
| `brain/src/brain/tools/enrolment.py` | `attentive_people`, with `attentive_unknowns` as a filter over it |
| `brain/src/brain/context/blocks.py` | `_room_sentence`, `ROOM_PRESENT_S`, `ROOM_MAX_NAMES`, `_number`, `_and_list`; the old counting head deleted |
| `brain/src/brain/app.py` | `_build_face_binder(cfg)` — same `faces.json` path and same staleness as `enrol_face`, from `ToolsConfig`, so the two cannot be pointed at different documents |
| `docs/contracts/store.md` | `speaker_bindings` row gains `face_id`'s writer and `bound_by: face`; a paragraph on what is and is not written |
| `tests/rules/test_speaker_binder.py` | new, 19 tests |

No new env knob: the binder reads `BRAIN_ENROLMENT_FACES_PATH` (falling back to
`PERCEPTION_FACES_PATH`) and `BRAIN_ENROLMENT_STALE_S`, which already exist.
No migration: `speaker_bindings.bound_by` has no CHECK.

### The three-turn test, and proof it would have failed

`test_three_turns_from_a_stranger_never_re_ask_after_the_wake` drives a real
`Store`, a real `faces.json`, the real `enrol_face` tool, a real
`ContextAssembler` over the repo's own `prompts/`, and the real `RunEngine`, so
what it asserts on is **the text that reached the model**, not a render called
by hand. The tally check runs per turn, immediately, so a regression fails on
the turn that caused it.

Checked by reverting, not asserted. With the old head restored in
`render_room` and nothing else changed:

```
$ uv run pytest tests/rules/test_speaker_binder.py -q
FAILED tests/rules/test_speaker_binder.py::test_an_unknown_is_a_person_not_yet_introduced_and_not_a_count
FAILED tests/rules/test_speaker_binder.py::test_the_render_before_and_after_enrolment
FAILED tests/rules/test_speaker_binder.py::test_a_name_on_a_row_nobody_has_seen_for_an_hour_names_nobody
FAILED tests/rules/test_speaker_binder.py::test_the_head_never_tells_the_model_to_do_anything
FAILED tests/rules/test_speaker_binder.py::test_three_turns_from_a_stranger_never_re_ask_after_the_wake

$ uv run pytest tests/rules/test_speaker_binder.py::test_three_turns_from_a_stranger_never_re_ask_after_the_wake -q
>       assert TALLY not in context, f"turn {turn} carried the unidentified count"
E       AssertionError: turn 1 carried the unidentified count
E         'unidentified' is contained here:
E            known, 1 unidentified).
E           - anon:p1 (person), seen 0 s ago
E           speaker_0: hi there
```

That is the 02:37Z sentence, reproduced from the store on turn 1 and every turn
after it. With the render restored the same test passes.

### Commands and output

```
$ pgrep -a pytest                              # empty
$ uv run ruff check .
All checks passed!

$ uv run pytest tests/rules/test_speaker_binder.py -q
19 passed

$ uv run pytest <every test file that names render_room, bind_speaker,
    speaker_bindings, LiveBlockSource, ContextAssembler, room_now or RunEngine,
    plus test_perception_persist.py and test_mind_presence_wakes.py>
1794 passed, 4 skipped, 158 warnings in 35.63s

$ uv run python -c "import brain.app"          # ok
```

`make test` was not run (concurrent suites deadlock); the 39 files above are
every file in `tests/` that touches a changed surface, run as one sequential
invocation.

### Three golden assertions changed, each a real statement about the change

* `tests/rules/test_context.py::test_room_block_renders_the_roster_from_state_and_entities`
  — `"2 people" in summary` became the whole sentence,
  `Seen 10 s ago. Ryan and one other are here.` That fixture is deliberately
  short a name (`people=2`, `names=["Ryan"]`), and the second person renders as
  "one other" and **not** "not yet introduced", which is reserved for `unknowns`.
* `tests/rules/test_perception_room.py::test_the_brains_room_block_renders_our_row_and_our_entities`
  — `"1 person" in text` became `"One person not yet introduced is here."`
* `tests/rules/test_perception_room.py::test_the_section_nine_gaps_are_gaps_in_the_render_and_not_in_our_row`
  — asserted the old head verbatim; now asserts the new one and that
  `"unidentified"` does not appear at all.

Nothing was worked around: each of the three pinned the sentence Part C.2 exists
to change.

### Not done here

Part C only. No live run, no wakes, nothing touched session `reachy`, no restart
— Part D.2 is Ryan's window to give. D.3's tick-cost pass is not in this scope.
Nothing committed, nothing pushed; what is on disk is what the next restart
loads.

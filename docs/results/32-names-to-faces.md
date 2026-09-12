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

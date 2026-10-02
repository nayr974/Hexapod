# Task 131: B1, the social scene and its feed (code and tests on gx10-2; landed by gx10-1)

**Box:** gx10-2 builds; gx10-1 lands. **Written:** 2026-10-02T05:39Z by the
planning session on Ryan's word ("autonomy is the next effort, start that
next"). **Results:** `docs/results/131-social-scene.md`; raw under
`bench/131/`. **Package:** plan B1 (`docs/architecture/social-autonomy-plan.md`),
design 3.2 (`docs/architecture/social-autonomy-design.md`).

## Why gx10-2 builds it

No unit on gx10-2 imports `brain/` (task 111 OBJECT_CAP ruling), so an edit
in its live tree publishes nothing and needs no worktree; gx10-1's units read
its working tree, so gx10-1 receives only a committed green result by pull.
gx10-2 does not pull onto a tree a gate is running on, and the receipt is
retaken on the union after any rebase.

## Build

- New `brain/src/brain/social/scene.py`; `brain/src/brain/social/rows.py`
  gains the constants (`SCENE_STATE = "social.scene"`, `OPENING =
  "social.opening"`, the opening kinds as a closed tuple, the key sets for the
  round-trip tests). The `social` source exists (migration 0018);
  `recall.LEDGER_SOURCES` (`brain/src/brain/context/recall.py:136`) is
  unchanged, with a test asserting `social` is absent from it.
- **Feed:** `Store.register_view_hook("room_now", enqueue)`
  (`brain/src/brain/store/store.py:388`) where the hook only puts the row on
  an `asyncio.Queue`; the scene task drains it. Lifespan pattern as A1 to A3
  (`app.py`: build in `start()`, attach in `_lifespan`, stop in `_teardown`
  under a `_shutdown_step` label).
  **Corrected 2026-10-02 05:46Z (gx10-2's read, checked here against the source):** the
  line above is wrong in four ways and is superseded. (1) `"room_now"` in
  `register_view_hook(name, hook, *, tables=None)` is the hook's NAME; `tables`
  is the filter and `None` means every write (`store.py:388-404`), so the
  line as written fires on every ledger append. (2) There is no `room_now`
  table: it is `state` with key `room_now`, so `tables=("state",)` and the
  hook compares the key. (3) The hook receives `(table, key)`, never the row
  (`_fire_view_hooks`, `store.py:410-417`); it enqueues a NOTIFICATION and the
  scene task reads `state.room_now` when it drains, which keeps the read out
  of the hook. (4) The hook can fire OFF the event loop: perception's socket
  writes dispatch on the loop (`server.py:363`), but `brain/tools/memory.py:407`
  writes `state` through `asyncio.to_thread`, so a bare `put_nowait` is a
  latent bug that no test short of the memory tool running concurrently would
  show; the hook captures the loop at build time and enqueues with
  `loop.call_soon_threadsafe(queue.put_nowait, ...)`, the queue unbounded so
  the enqueue cannot raise into a write path whose exceptions are swallowed.
  And because `_fire_view_hooks` runs synchronously inside the write path on
  the loop, work in the hook delays every brain task and the store server's
  replies to perception: the slow-consumer test is driven against the ENQUEUE.
  A test asserts the hook is registered with `tables=("state",)` and that a
  ledger append does not fire it.
- **Inputs, as the code has them** (the plan's handoff items 1 to 8; each
  citation re-read before use): roster keys from `perception/row_keys.py`;
  the end of a turn is the `turns` row with `role="user"` or the `turn_marks`
  ledger row (the mic path emits no end-of-turn event the brain can
  subscribe to), so `ended` is re-stated on those rows by a view hook on
  `turns` or `ledger`; the gate row is `"kind": "gate"` under
  `source='gateway'`, written in `brain/turn/gates.py`, addressed-against-
  ambient in its `gate` field (`floor:*:ambient` against `floor:name`,
  `floor:solo`, `floor:*:respond`); absence from the `wake` row's and
  `person.reappear`'s `away_s` (an anonymous person away longer reads
  `unknown`, never 0); speaking from `speaking_state.writer().describe()
  ["busy"]` and onset from `speech_onset.writer().snapshot()
  ["busy_effective"]`; in-flight runs as the LATEST state per `run_id`
  (`console/api.py:_runs_in_flight` or `tools/quiet_gate.py`'s
  `CLAUSE1_SQL`), never a row count; `state.mute` decoded with
  `muted_from_row`, never `.get("muted")`.
- **State** `social.scene` on change: people (identity class: named,
  anonymous pid, stranger; since; bearing; `attentive`; the attentive
  episode's start; absence before this appearance), conversation (idle,
  speaking, to the robot, to the room, `ended`), with `activity` and
  `interruptible` slots left `unknown` until task 132.
- **`ended`:** no non-terminal run on `reachy`, `speaking` false, onset not
  busy, 25 s since the last turn end. Tested as the sequence "run ends, audio
  tail 12 s, then 25 s", and each clause driven true and false.
- **Openings** (`social.opening` ledger rows: kind, strength, detector,
  window; no words; no bearing beyond `room_now`'s): the attentive episode
  start after >= 10 s not attentive (from `person.attentive_flip`) AND the
  attentive state then held for >= 5 s before the opening row is written
  (ruled 2026-10-02 on results 130 s1: the flip's dwell is median 13.9 s, p25
  6.6 s, about 100 flips per present hour on a seated person, so the raw flip
  is head-pose jitter as much as attention; the hold lives in the CONSUMER,
  the row stays telemetry; both constants in `rows.py` beside the kinds, and
  the openings-per-hour measure is read against the raw flip rate), an
  arrival or return (the `wake` row plus absence), a pause after speech, an
  ambient gate row (the first after >= 5 min quiet; the next two within 5 min
  suppressed). The activity change waits for task 132; departure and "the
  room went quiet" are not in B1.
- Behind `BRAIN_SOCIAL_SCENE` (default off in code; the dataclass default is
  the way back). Every test helper that builds the brain's config sets it
  from the LIVE value (off today); the scene's own tests set it on
  explicitly. `deploy/brain.env.example` gains the commented line.

## Tests (the rules)

Every fixture built by calling the WRITER (perception's room writer for
`room_now`, the wake sink, the gate-row writer, the `turn_marks` writer,
`speaking_state`), never a hand-written dict; the singletons swapped and
restored by the file's own fixture; the hook timed under a slow consumer (it
never computes); the empty store renders an empty scene; a restart
mid-episode reloads it; a new check seen to fail first; a must-fail run per
guard with the mutation harness on an unmutated green baseline, `.pyc`
dropped and mtime pushed (`bench/112/gx10-2/c6_mutate.py`'s shape); every
`query` passes `order`; no literal stamp a window reads; a guard that must be
seen raises `BaseException`. Gates before the push: `make lint`, `make test`,
`make test-orders`, `make test-clock` on a still tree, the receipt retaken on
the union after any rebase; the receipt names the gates that skipped on
gx10-2 (the golden replays) and why; the verdict read from anchored `FAILED `
and `ERROR ` lines over the whole log, never a tail; the stat read against the
commit message before the push and the file read at origin after.

## Landing (gx10-1, after gx10-2's message naming the hash on origin)

Pull, receipt (the replays included), gated brain restart with
`BRAIN_SOCIAL_SCENE=1` in its own announced restart after task 130's knobs
have each had their measure. Step line as task 130's. Measure: openings per
hour by kind (query); hook latency p50/p95 (the store's write timing, results
31 B.3's instrument); the scene row fresh within 2 s of a `room_now` change.
Acceptance per plan B1; no `social` row carries a text field (the row-keys
test asserts the key sets).

## B1.1: the scene reads the gist's fold (ruled 2026-10-02 08:50Z; gx10-2, after the 133 harness)

Task 132's fold keys (`activity`, `interruptible`, siblings of `text` on the
gist row; the two-gist confirm in perception) are now in the tree and the
brain carries the constants without reading them. The scene fills its two
`unknown` slots from the confirmed fold, by the shared constants, the row
fixture built by calling perception's fold writer, the empty store and a row
without the keys both rendering `unknown`, and the activity-change opening
(design 3.2's "a finished activity", a confirmed change of the enum, window
about 60 s) added with its sequence test. The scene's value lags the room by
one gist cadence, about 60 s, which design 3.2 states is fine for a state. If
the with-person frames make `interruptible` a three-level word (brief 132),
the scene carries the word, not a number. Behind the same knob; nothing new
is live until the knob is armed.
**Started 2026-10-02 09:07Z (gx10-2's reading, accepted):** B1.1 does not wait on the
frames. The scene PASSES THROUGH whatever the confirmed fold carries (a number
today, a three-level word if brief 132 re-asks it) or `unknown`; the row-keys
test asserts the fold's vocabulary, not a Python type; the activity-change
opening and the two `unknown` fallbacks are independent of the frames. The
frames gate only 132's second prompt patch and the key's name.

## Not in scope

B2's enum, C1's openness, anything spoken or any head motion. Nothing here
makes the robot speak or move.

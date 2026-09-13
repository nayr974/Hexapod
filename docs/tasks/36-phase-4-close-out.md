# Task 36: the Phase 4 close-out slice

For `gx10-1`, after task 35 (results 35, landed 2026-09-13 through
b8c59c1). Ryan's word on 2026-09-13 08:15Z: "can we start task 35 now
and continue through phase 4?" Task 35 landed the arrival wake's three
fixes, the floors, one bank per person, the mint crops, the replay
gate and the wake transport, and perception's wakes reach speech for
the first time. What remains of Phase 4 is the list the day produced,
each item with its measurement already in a results file, plus the
close-out itself. The two live judgements (the greeting by name on
Ryan's return; no dwell wake after a named re-mint) are not this
task's to stage; they are read from the rows when they happen and go
in results 36 whichever way they fall.

## Part A: the brain has no shutdown path

Results 35, "The brain does not stop cleanly": the 21:34:19Z stop was
the first stop of the brain by its unit in its life; SIGTERM was
ignored for the 30 s default, SIGKILL took `uv`, `brain` and a
`python3` child, and the unit ended `failed`. Every restart-as-publish
so far has ended in a kill; nothing was lost because SQLite is
crash-safe, and that is luck, not design.

1. Read what holds the event loop past SIGTERM (the body websocket to
   the Pi, the voice gateway's sockets, the store's writer, the mind
   loop's scheduler, a thread without a daemon flag), with the lines.
2. A shutdown path: SIGTERM closes the sockets with their close
   frames, flushes the store, stops the scheduler, and exits within a
   bound that is a decision (say the number and why; 5 s is the
   starting proposal); `TimeoutStopSec` in `deploy/brain.service` set
   to that decision with the reason beside it; `KillMode` stated.
3. Tests: a stop by the unit twice in a row ends `inactive` both
   times within the bound, the store opens clean, the Pi's socket
   sees a close frame (read from the gateway's own log, not the Pi).
   The stop is announced; it is a publish.

## Part B: the gist yields to speech, and leaves a row

Results 33 A.3.6: nine runs on `bench19-speak`; the first chunk is
untouched (p50 586.4 ms against the 579 ms `remote-idle` baseline);
the stream crosses below real time when a gist call sits six seconds
or more inside it (RTF p50 0.963 against 1.238), because the gist's
Tier B and the TTS share gx10-2. Results 33 A.3 also found the gist
writes no ledger row at all (869 calls in the day, readable only from
`perception.log`).

1. No gist call starts while a run is speaking or queued on the
   session (the store's speech outcome rows already say which); the
   cadence slot is skipped and the skip recorded; a gist already in
   flight is not cancelled (the cost is at most one call).
2. One ledger row per gist call (ok or not, call_ms, tokens, the
   skip reason when skipped), so the cadence and its cost are readable
   from the store; the console's camera health line shows the last
   gist and the last skip. Landed (3759576): no `text` on the row,
   because `recall.py`'s `LEDGER_SOURCES` includes `perception` and
   `ledger_fts` indexes the whole row, so prose on a gist row would
   become retrievable memory about 1,440 times a day, unpruned; no
   starvation floor (a forced call would sit inside the stream the
   yield protects; the fold going stale at 180 s is the consequence); a
   store read that raises yields, counted separately. Correction to
   results 33 A.3.6 on the way: the gist's `ts` is the call's start,
   not its end; recomputed, every overlapping run was slow and every
   non-overlapping run was fast, the figures unchanged to four
   decimals, and the "short tail overlap costs nothing" reading is
   withdrawn (those runs did not overlap at all), so the threshold
   below six seconds is unprobed.
3. Measured again with task 19 Part B's instrument on `bench19-speak`
   behind the quiet gate: three clean runs with a gist slot falling
   inside each, RTF back to the no-overlap figure, the skips in the
   rows. The contention itself stays an inference until gx10-2 reads
   it (optional: one read of gx10-2's GPU during a gist call while TTS
   streams).

## Part C: one row per object

Results 35, "The route answers today": `object_bearing` answers
`found: true` with `ambiguous: true` and 23 shelf instances, 14
bottles, 12 armchairs; 623 object rows across 26 labels. The object
table is doing what the person table did before task 35: many rows
for one thing, and a look resolves to the most salient of twenty-three.

1. Objects associate across ticks the way people do (rules 1 and 4:
   admission at 0.35 after the persistence ramp, the association
   phases, forgetting), so a shelf seen at the same bearing and size
   across minutes is one row, updated; a new row needs a new bearing
   beyond the tolerance or a new class. Say the tolerance and why.
2. The route answers unambiguous when one instance fits; the render
   collapses to one line per instance, not per class alone.
3. A one-time consolidation of the existing rows, archive first, with
   counts before and after; tests on task 31's object fixture and on
   the one-person recording (objects in frame).

## Part D: the write path honours the tombstone; state moves with the bank

Results 35 W.8: eight `person.enter` rows for `anon:450ed9` after the
repair against an `entities` row whose `merged_into` is `id:Ryan`; the
tombstone is visible to the reader and not to the writer, so "one row
per person, kept" holds on the read side only. Results 35 G.4: a pid
whose bank is in `face_prototypes` while its pid is absent from
`state.perception.persons` comes back with its dwell wake re-armed,
which is what a merge or a repair that changes the canonical pid
produces (task 35 C.4, placed for this slice).

1. Every write to a person row resolves `merged_into` first and writes
   the canonical row; a write that would have touched a retired row is
   counted on the tick summary.
2. A merge or repair moves the pid's state entry (`wake_fired`,
   last-seen, dwell) with the bank. Tests on the repair fixture (the
   450ed9 case) and on a consolidate merge of two anonymous pids; one
   dwell wake per person across the merge.

## Part E: the instrument's quiet gate, through the run

Results 33 A.3.6, run 8: a live `reachy` turn arrived mid-run (three
runs, `speaker_bound` at 21:40:24.827Z among them) and the measurement
read as the effect under study. Corrected 2026-09-13 22:11Z from
building it: there was no gate in the instrument at all; the 60 s
quiet gate lived in a wrapper around `speak_trace.py` and did not run
for the nine runs. Landed (d11a451): a run is contaminated when the
interval of any turn it did not itself start intersects the run's
window as closed intervals (rows inside the window would miss a turn
admitted before the run and finished after it; the longest run in the
store is 753.6 s); a turn is one run_id; everyone's turns count except
the run's own; the instrument refuses to start when busy, from the
same function; no automatic retry; the raw run files are not
rewritten, the verdict lives in the summary. By rule: 1 contaminated,
32 clean, 0 unjudged of 33; the kept eight give the A.3.6 figures.

2. Provenance (added 23:30Z): each run carries a provenance key (the
   brain and perception commits, the engine's model and revision, the
   gist on or off, the instrument's version), and `cells.py` groups by
   it and refuses to print one row across two software states without
   saying so; the fifteen `remote-idle` runs (six from 2026-09-07
   before the gist existed, nine from 2026-09-13) split into their two
   cells by that key. Landed (67dda0d): the fifteen runs are two
   states (six at first chunk 579 ms / RTF 1.268 on the TTS at
   10.0.0.46, eight at 582 / 1.236 on 192.168.200.2, the ConnectX-7
   path), and the combined figure appears nowhere; the commit is the
   one each process was started on (the reflog at
   ExecMainStartTimestamp), never HEAD at trace time; `tree_verified`
   is false always and stated; `?` is a value that never merges.
3. Added 2026-09-13 22:31Z: `speak_trace.py`'s `HEALTH_KEYS` has listed
   `engines`, `tts`, `stt`, `tier_a` and `tier_b` since task 19 and
   none has ever existed on `/health`; `trim_health` degrades quietly.
   Decided 2026-09-13 22:33Z: `/health` gains the engine block from Part K and
   `speak_trace` keeps asking for it, since a measurement should record
   the engine; the quiet trim becomes loud. The `tick_started` half (K.4)
   waits for Part B's `tick.py`.
4. Added 2026-09-13 22:56Z: `speak_trace.py --via tts` (the default, the path
   of every A.3.6 run) opens its own voice socket and writes no `runs`
   or `turns` row, so the instrument is invisible to Part B's yield it
   is meant to measure. It writes one `runs` row PENDING at the first
   `tts` request and FINAL at close, on the driver's own session (which
   the contamination rule already excuses), before B.3's
   re-measurement. Not `--via run`, which makes the Pi speak.

## Part F: the match threshold, measured

Results 35 C.4 and the repair: two of the four pids that resolved to
Ryan matched his bank at best cosines 0.499 and 0.468, below the 0.6
absorb bar; `ANON_THETA` 0.48 was never tuned (rules 15 item 13). Not
a tuning: the measurement that a tuning would need. From the rows since
the repair (every identity resolution carries its best cosine, or is
made to), the distribution of best cosine at resolution for Ryan, for
the phantoms that were retired, and for any other person, with the
crops from task 35 Part D beside the low ones. The number is decided
from that by the planning session; the results say what the
distribution supports.

## Part G: the close-out

1. The untested-rules list, in results 36, one line each with where
   each would be exercised: the voice socket's STT reconnect backoff
   (task 34 D.3, unexercised through a five-hour outage because the
   Pi was absent, not flapping), Part A.3's arrival greeting until
   Ryan's return, G's seen-to-work until a re-mint, and any rule the
   slices marked "never fires on this slice".
2. The phase's gates, a table: each gate from REWRITE-PLAN.md section
   7, where it is recorded, and its state (met, met with a stated
   caveat, relaxed by Ryan's word with the quote, open). Tick p50
   (results 33 A.3, 34.9 ms on healthy windows); presence and wake on
   recorded sequences (results 35 Part E); gaze against the Pi's loop
   (results 34 B.2, judged good, the proposal's numbers); task 33 gate
   (c) relaxed 2026-09-13 21:20Z.
3. The size against the target, from `git diff --shortstat a49f6e1..HEAD
   -- perception/ brain/ tests/` (the handoff's 08:20Z figures as the
   baseline), with one sentence per package on what the target did not
   count.
4. The planning session writes the REWRITE-PLAN.md section 9 rows and
   the DESIGN-SUMMARY.md entry from results 36; they are not this
   task's.

## Part H: the linger applied to minting and waking (added 2026-09-13 22:00Z)

Task 35 Part D's crops answered the face_id drift on their first
night: three of the first four mints were Ryan with his hand over the
side of his face, headphones on, in profile; `anon:968b92`'s five
prototypes score 0.267 to 0.330 best-single against his canonical
bank (results 36 Part F, frozen-archive figures; the first read said
0.293), against `ANON_THETA` 0.48, so the ledger minted a new pid as
told, four times in an hour. Eight minutes after task 35 Part G
landed, `unknown:968b92:dwell` fired at 21:21:43Z for a pid with
`status: identifying, label: None`; G.2's labelled check correctly did
not apply. With the transport live, the robot greets Ryan and then asks
him who he is when he rests his chin on his hand for twenty seconds.
There is no bar that separates a hand-occluded face from a phantom
(Part F's table on the frozen archive: at 0.48 six of 68 phantom
prototypes pass, the phantom maximum 0.5381 against a re-mint p50 of
0.4230; the first read's 0.566 and 0.460 counted the repair's own
absorbed copies twice). The fix is a
rule that exists and is not applied where it matters: rules 6, a lost
identity lingers as uncertain for `IDENTITY_LINGER_S` 600 rather than
becoming unknown.

1. A track that was known and lost its match is `uncertain`, visible
   in the row, not `identifying` or `unknown_stable`. The linger
   measures absence, not unrecognisability: on a track that is
   continuously detected the uncertain state holds for as long as the
   track lives, and `IDENTITY_LINGER_S` 600 runs only from the moment
   the track is lost (added 23:15Z; results 36 Part F: his own bank's
   internal spread reaches 0.4215, below the 0.48 mint bar, so two
   genuine views of the same man already score under it and no bar can
   do this rule's work).
2. The anonymous ledger does not mint a new pid, and banks nothing,
   under a track in its linger; the track keeps its pid.
3. `due_wakes` withholds for a pid whose track is in its linger,
   beside G.2's labelled check.
4. Tests, seen to fail both ways: the crops' own case (a known track
   whose embeddings fall to 0.3 for a minute and recover: one pid
   throughout, no wake, no new bank) and the control (a genuinely new
   track still mints and wakes once); and the long occlusion: chin on
   fist for twenty minutes on one continuous track, one pid
   throughout, no wake, no bank; then the track lost, and a fresh face
   eleven minutes later is a stranger, which is the inheritance
   behaving as designed and the results say which case the 600 s
   governs. Landed (031f75d): the uncertain state lives on the track,
   `IDENTITY_LINGER_S` moved to `track.py`, the label cleared on the
   flip; the 600 s governs none of the three cases (the graveyard
   purges a dead track at 300 s; the alive clause has no clock; a
   fresh track has no identity history), pinned in the docstring.
5. H.4 (added 2026-09-13 22:45Z): after a twenty-minute occlusion on
   one live track, recovery produced `arrival:Ryan`, because
   `REGREET_AFTER_SECONDS` reads `identity_last_seen`, stamped only
   while a track is `known`. The regreet rule measures absence and a
   man with his hand on his face is not absent: `identity_last_seen`
   is stamped while a track is alive and uncertain too, so recovery on
   a live track never produces an arrival, and a real departure (the
   track lost, the stamp stopped, a return after 300 s) still does.
   Test both. Landed (6bae67a) as two facts rather than a state word:
   the carried identity (the vote, or `was_known_as` while in the
   linger) and `misses == 0`, the sighting loop's own guard, because a
   stamp gated on "alive" would keep the regreet clock running for the
   seconds a track outlives its last detection and the 600 s after;
   gated on "detected this tick" it stops the instant the sightings do.
   Two findings on the way (H.5): the effective greeting floor is
   `max(REGREET_AFTER_SECONDS 300, PERSON_ENTER_REFRACTORY_S 600)`,
   because a row that departed under `id:<name>` re-enters through the
   refractory branch (`people.py:662`), which emits `person.reappear`
   and returns before the arrival check; measured on the rig, 301 s
   gives no wake, 700 s and 1300 s give `arrival:Ryan`; the control is
   written at 700 s and the 301 s behaviour pinned, recorded not
   changed (the refractory is rules 5's). And no arrival on this box
   has ever fired from a measured absence: both rows carry `away_s`
   null, the first face a process ever saw; the first real one carries
   `away_s >= 600`, which is the test.
6. Added 2026-09-13 23:00Z: task 35 G.1 reinstated. It was dropped on
   Ryan's word before the transport was live; with the transport live,
   the first face after any perception restart produces `arrival:<name>`
   with `away_s` null and the robot says it, and both arrivals in the
   store are that shape. Fifteen lines as the Part H agent scoped it:
   `identity_last_seen` seeded at load from `entities.last_seen` on the
   `id:<name>` rows (the field `load_gallery` already joins and
   discards), wall to mono; tests: a restart with a known person
   present produces no arrival, a return after 600 s still does. Lands
   with the perception restart, which then runs whenever Ryan is out of
   frame without destroying a pending judgement. The transport stays live meanwhile on Ryan's
   word (behaviour gaps wait; one wrong question), and he is told the
   exact trigger.

## Part I: every stage counter readable live (added 2026-09-13 22:19Z)

Three times in two days a counter that would have shown a defect was
invisible from the running unit: task 35 G's `wakes_withheld_labelled`
(read only by `room.describe()` inside a replay), task 36 D's retired
writes (published as its own row because `tick_summary` carries no
stage counter of any kind; `StageRing.summary` returns only p50, p95,
max, mean and n), and H's linger counts to come. One `"stage_counters"`
sibling of `"stages"` on `tick.summary_row`, fed from each stage's
`describe()["counters"]`, so every stage's counters ride the
`tick_summary` row once a minute; the console's camera health line
shows them. Test: the row carries every stage's counters and a stage
that withholds a wake is visible on the next row. Lands with B, C, D
and H's perception restart.

## Part J: a reader's key is a writer's key, enforced (added 2026-09-13 22:31Z)

Five times in one week a reader named a key the writer does not write
and passed silently for days: `pcm_sec` against `pcm_seconds` (task
34), `present_duration_s` against `present_s` (task 35 B.4), the
replay's detector (task 35 W.6), the stage counters (task 36 I), and
`HEALTH_KEYS` (task 36 E.3). CLAUDE.md's rule is right and nothing
enforces it. Every row surface a reader depends on (ledger event rows
by event, `tick_summary`, `room_now`, `/health`, the speech outcome
rows) has its keys declared once in a keys module that the writer and
every reader import; a lint in `make test` forbids string literals for
those keys in reader code; a round-trip test has the writers produce a
fixture of every row kind and asserts that every key any reader names
is present in the row that kind produces. Scope (2026-09-13 22:33Z):
J owns exactly "every key a reader names is one a writer writes", and
three of the five cases are its regression tests (`pcm_seconds`,
`present_s`, `HEALTH_KEYS`), each seen to fail against the pre-fix
shape; the other two (a correctly keyed report of zeros from a missing
detector; counters published into a `describe()` only the replay read)
are closed by the overlay rule and Part I and are named here so a later
instance of them is not read as J's regression. J lands last in the
slice, after the perception restart and Part A's two stops, on a quiet
tree with nothing else in flight, with its own announced restart if the
moved literals need one.

## Part K: the engine is the record, not the manifest (added 2026-09-13 22:31Z)

E.2 found `deploy/models.lock` pins `unsloth--Qwen3.8-27B-NVFP4@57926bac`
while `GET /v1/models` answers `qwen3.8-flash-next` rooted at
`models--RadixArk--Qwen3.8-Flash-Next-NVFP4/snapshots/7b719225…`; task
01's pin outlived task 28's launch line (results 28 Part F, the
source). Every results line that cites "the model" from the manifest
cites the wrong thing.

1. The brain writes a `brain_started` ledger row at unit start carrying
   `/v1/models`' answer (id, root, snapshot) beside its own commit and
   the process's start instant; a check at start writes a warning row
   when the lock and the engine disagree.
2. `deploy/models.lock` corrected to what is served, with the history of
   the divergence in its comment.
3. The results that cited the manifest get one correction line each,
   counted in results 36. Landed (f21a2c5), and narrower than the
   brief: of 14 files and 43 lines, 13 are dated measurement records
   correct on their day and take a dated correction line; exactly one
   turned a manifest number into a standing threshold, results
   14:163's argument for `DISK_MIN_GB = 25.0` from "the largest file
   the lock pins is 21.0 GiB" (the served snapshot is 421 files,
   123.26 GiB, largest 7.92 GiB), and the same sentence sits as a
   comment beside the live threshold in `mind/src/mind/vitals.py:90`;
   the floor is still adequate, the argument is stale, and the
   correction says exactly that in both places.
5. Added 2026-09-13 22:56Z: the structural cause. Tier A is served by no
   unit in `deploy/` at all: it is the Docker container `qwen38-flash`
   launched from another checkout (`~/Repos/qwen3.8-Flash-DGX/
   scripts/serve.sh`, `HF_CACHE=/var/tmp/hf-qwen28`), and
   `tier-a-vllm.service`, `tier-b-vllm`, `tts-qwen3-vc` and
   `stt-nemo-speech` are all inactive, so nothing in this repository
   had to change when Tier A changed and nothing did; the divergence
   never affected a turn (`BRAIN_TIER_A_MODEL=qwen3.8-flash-next` live).
   `gen-models-lock.py` derives every line from `deploy/models.md`,
   which still names the unit's model, so the next generator run
   silently undoes K.2's correction (in capitals in the lock's header).
   The durable fix is `deploy/models.md`'s JSON block and the prose
   table its 64-hex cross-check reads, stating what is served and by
   what (container and checkout), and `deploy/` saying which of its
   units are live and which are not. Lands with the brain restart.
4. `tick_started` carries every `PERCEPTION_` switch with its effective
   value and its source (env file, process environment, default), since
   `PERCEPTION_GIST` is on by default and set nowhere, and an env file
   is what someone intended at a past moment, not what is true.

## Part L: the idle probe has never been idle (added 2026-09-13 22:56Z)

`StoreIdleProbe.idle()` (`ingest_head.py`) asks `runs WHERE state IN
('PENDING','STREAMING') ORDER BY id DESC LIMIT 1`, and `runs` is
append-only: over 2,503 runs, zero have a non-terminal newest row, yet
the query returns a STREAMING row from a run that reached FINAL 462 ms
later. So the probe has answered "not idle" since the first run of its
life and the self-heal's idle gate has never opened; results 33 A.3.2's
"never fired because the camera was never dark" is now also "and could
not have". The probe reads the newest row per run and asks whether any
run's newest state is non-terminal; seen to fail on the 2,503-run fact.
The results confirm, with the query, that Part B's own
speaking-or-queued check reads the newest row per `run_id` and does not
share the probe's shape. Lands with the perception restart.

## Out of scope

The Pi-side list (Phase 5; fourteen items in the handoff), head pose
and the fixed-picture rule, the pushed gaze frame, behaviour rules
(deferred by Ryan), any change to the speaker key.

## Rules

Everything in CLAUDE.md and tasks 31 to 35's rules. Every restart is a
publish, announced, on a clean tree, the step line naming the commit:
the perception unit once for Parts B, C, D, H (with G.1), I and L together, the brain once
for Parts A, B and K together (Part A's stop is itself the test), and
once more for J if it needs it. Archive
before any write to the object or person tables. A count carries its
query; a check is seen to fail; a tool under an overlay names the
overlay; a rule that cannot be exercised is listed as untested.
Results `docs/results/36-phase-4-close-out.md`, raw under `bench/36/`.

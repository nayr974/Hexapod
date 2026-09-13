# Task 35: the arrival wake, the three floors, and the table (Phase 4, slice 5)

For `gx10-1`, starting now (Ryan, 2026-09-13 08:15Z: "can we start
task 35 now and continue through phase 4?"). Task 33 A.3's first-day
numbers are still taken after 2026-09-13 15:00Z from the ledger rows,
which survive this slice's restart; the restart is recorded as an event
in that day with its time, and tick percentiles are given per unit
instance as well as for the day. Source: results 34, the
2026-09-13 in-frame section (Ryan in frame 06:25Z to 07:45Z). The
per-turn speaker key passed its live check and task 31 C.3's two
person sequences were captured; the arrival test could not pass, and
the reads that followed found four defects that stand between this
phase and its last gate (task 32 D.2's greeting by name on return).
None is a tidy-up.

## Part A: the arrival wake suppresses itself

Results 34: Ryan returned at 07:36:59Z after twenty-four minutes out
of view, past `IDENTITY_LINGER_S` 600; `person.identity_resolved` and
`person.enter` fired for `id:Ryan` in the same millisecond and no wake
followed. `people.py:249` stamps `identity_last_seen[label] = now` for
every known track in the sighting loop; `people.py:370` then reads it
in the same tick, finds an absence of zero seconds against
`REGREET_AFTER_SECONDS` 300 (`people.py:93`), and returns. No absence
of any length can satisfy it. The function's own docstring says it
could never fire on slice 1 because the gallery was empty; the night
of the 13th was the first with a person in the gallery.

1. The arrival check reads the identity's last-seen as it stood before
   this tick's sightings. Which of the three orderings (read before
   the stamp, stamp after the enter pass, pass the pre-tick value) is
   right depends on what else reads that map inside a tick
   (`identity_states` at `people.py:388` is one); say which and why in
   the results.
2. Tests: a known identity returning after the linger produces exactly
   one `arrival:<name>`; a return inside 300 s produces none; a second
   known person arriving while the first is present produces one for
   the second only. A replay cannot test this as recorded (results 34:
   the replay's gallery is empty, `queried: false`, the store socket
   absent), so the fixture seeds a gallery with one labelled bank and
   replays `34-c3-enter-dwell-leave` (on the box,
   `~/bench-archive/31/`, manifest sha256 in results 34) against it,
   asserting one arrival wake at the re-entry and none at the first
   sighting.
3. The live check is not staged: Ryan's first entry of a morning after
   this lands, read from the rows (the wake row, the run it produced,
   what the robot said, once). Say in the results which morning.

## Part B: the three floors, one number

Results 34: eleven anonymous persons were minted in an empty room
between 07:17Z and 07:37Z, eight of them living 42.1 to 42.3 s
(`PERSON_TTL` 30 plus `PERSON_LEAVE_HOLD_S` 12, `people.py:76`: a
face seen once and never again), all at image bearings between 21 and
46 degrees. Ryan's answers in order: "no, there isn't" anything
face-like in the room, then "possibly actually, there are two small
pieces of art that have a face on the wall." The cause is not
provable tonight (Part D is what makes it provable); the floors stop
it regardless. Three floors exist and disagree:

| floor | value | where |
|---|---|---|
| anonymous ledger mints a pid | 8 consistent hits within 5.0 s | `persons.py:99-100`, `462-463` |
| tracker admits a person to `entities` | 3.0 s stable | `people.py:69`, `320` |
| a pid is banked (prototypes learned) | none beyond the mint | `persons.py` absorb path, rules 5 |

1. The tracker's admission aligned to the ledger's eight hits in five
   seconds, so a track becomes a person in `entities` on the same
   evidence the ledger needs to mint it; one constant, named once.
2. Banking moves from mint to dwell: a pid learns prototypes only after
   it has been present past `ANON_WAKE_DWELL_S` 20 s and attentive
   (rules 3's yaw ratio), so a face seen across one head glance never
   gets a bank. Results 34: `anon:cda8c2` lived 58.7 s, was never seen
   again, and holds ten prototypes; every phantom bank is a chance to
   match a real person to a ghost. The absorb rule itself (cos 0.6, K
   12 by bucket) does not change.
3. The R3 fault from the replay: at tick 157 of
   `34-c3-enter-dwell-leave` (t 19.626 s, a third of a second before
   the dwell threshold, as a second face appears) the published
   `n_present` read 1 while the roster held 2. `gates.py:481` reads
   `room_now.n_present` to decide whether the robot is alone. Diagnose
   from the recording (it reproduces on demand), fix so the published
   count and the roster are derived from one pass, and the replay
   passes R3 at every tick.
4. Tests: a single-tick detection reaches neither `entities` nor a
   bank; a synthetic eleven-phantom day (one detection every two
   minutes at one bearing) produces zero person rows and zero banks;
   a real entry (the one-person sequence) still mints, banks at dwell,
   and wakes once. `docs/rules/perception.md` sections 1, 2 and 5
   gain the aligned floor and the banking rule with the reason beside
   each.

## Part C: one bank per person, kept

Results 34: Ryan's `face_id` drifted from `450ed9` to `7e02e9` while
he sat continuously in frame; perception re-minted him, banked twelve
fresh prototypes under `anon:7e02e9`, the gallery matched them to
Ryan by cosine, and `id:Ryan.face_person_id` still points at the old
bank; the new one is an orphan. Task 34 Part C merged the two rows
that existed and nothing keeps a merge merged. The table at 07:52Z: 16
banks, 102 prototypes, 352 anonymous person rows, against one enrolled
human.

1. The rule in the tick: when a pid resolves to a labelled person,
   its prototypes are absorbed into the labelled row's bank (the
   existing absorb rule, K 12 by bucket) and the pid row is retired
   with `merged_into`; a labelled person never has two banks. Test on
   a re-mint fixture: two pids, one label, one bank after the tick.
2. The one-time repair, archive first: `VACUUM INTO` a copy under
   `~/bench-archive/35/` with its sha256 in the results before any
   write; then `anon:7e02e9` merged into `id:Ryan` by the Part C.1
   rule (no prototype of Ryan's is deleted; the bank keeps its best
   twelve by bucket and the results record which were kept); then
   every other anonymous bank whose pid never resolved to a person is
   retired (prototypes removed, the row kept with a `retired_reason`
   of `phantom_bank_2026-09-13`), with the count before and after. The
   352 rows are left to the existing 14-day rule. Part B's floors land
   in the same restart so the table does not refill.
3. The console person page shows `merged_into` and `retired_reason`
   for anonymous rows; the room view names Ryan from one row.
4. Added 2026-09-13 22:00Z from G's landing: when a merge or a repair
   changes a person's canonical pid, the pid's state entry
   (`wake_fired`, last-seen, dwell) moves with the bank, so "one wake
   per person" survives the change. The 20:52Z load read `wake_fired
   0 of 1, persons_without_state 1`: Ryan's live pid at the stop was
   `f1d0c1`, the repair made `450ed9` canonical, `450ed9` had a bank
   and no state entry, and the loader's conservative branch re-armed
   its dwell wake. G.2 masks the named case; the unnamed case (two
   anonymous pids merged by the 60 s consolidate) is the one this
   closes. Tests on the repair fixture and on a consolidate merge.
   Lands with the next natural perception restart, not as its own.

## Part D: the crop that shows what was minted

Perception keeps no frames, so the eleven phantoms are bearings in a
table and the cause (art on the wall, a detector habit, a reflection)
is a reading, not a fact. On every mint, perception writes the face
crop and the full frame at reduced size (no larger than the faces
feed's frame) under `~/bench-archive/perception/mints/<pid>/` on the
box, never under `bench/`, dropped when the pid resolves to a person
or when its row expires; bounded (say the bound and what happens at
it). The console person page shows the crop for anonymous rows,
bearer gated like the thumbnail. Tests: a mint writes, a resolve
drops, the bound holds. Then the next phantom is a picture someone can
look at, and results 35 shows the first one caught after the restart.

## Part E: the sequences as golden

`34-c3-one-person` (370 frames) and `34-c3-enter-dwell-leave` (682
frames) replay with every frame re-hashed (results 34). With Parts A
to C landed, both replay clean (R3 fixed, arrival exercised against a
seeded gallery), and the replay is added to `make test` as the
perception gate that task 31 Part E named, skipped with a reason when
the archive path is absent. The note on each recording (the head was
tracking Ryan from the brain's feed during capture) stays.

## Part F: the brain's consumer is wedged (added 2026-09-13 20:55Z)

The read for the window found it: the brain's presence consumer
(`brain/src/brain/mind_loop/presence.py`, cursor
`state.mind.presence_wakes`, `BRAIN_MIND_PRESENCE_WAKES=1` live) is
the transport for perception's `person.enter` and
`person.identity_resolved` rows, and it has been parked at ledger id
34130 since 2026-09-12 19:20:22Z, about 12,000 rows behind, while
`mind_presence` reported success on every spin. `read_undelivered`
(`presence.py:331`) reads 50 rows of any perception event past the
cursor and returns the ones `parse` recognises; `loop.py:695` returns
without saving the cursor when none parsed, so 50 consecutive unowned
rows (48 `tick_summary` rows across one quiet stretch, one
`wake_delivered`, one `object.enter`) wedge it for ever. Perception's
own `delivered: 0` / "no wake transport for a second process" on its
wake rows (`room.py:363-371`) is its in-process flag and not the
transport's state; that sentence in results 34 is withdrawn.

1. The fix, brain-side and small: `read_undelivered` reports the
   high-water mark of what it scanned; the loop saves the cursor to it
   when the batch parsed nothing and read rows; a batch that read no
   rows leaves the cursor alone. And the consumer's subject changes
   (decided 2026-09-13 21:05Z after the window): `WAKES` becomes the
   `wake` rows (`arrival:<name>`, `unknown:<pid>:dwell`, the vocabulary
   rules 7 names), not `person.enter` or `person.identity_resolved`,
   so perception's own rules (linger, regreet, one dwell wake per
   person, Part G) are the sole arbiter of when the robot speaks about
   presence and the brain renders the wake's text into the presence
   turn; raw enters and resolutions are records, not triggers. This
   makes "greet on every re-mint" impossible by construction. At landing the cursor is set forward
   to `presence.newest_id` rather than draining 12,000 stale rows at
   50 per ten-second tick (`MAX_AGE_S` 120 would mark every one stale
   over about forty minutes).
2. Tests seen to fail first: a consumer wedged on 50 unowned rows
   advances past them; a batch of zero rows does not move the cursor;
   the first owned row after a quiet stretch is consumed.
3. Before the brain restart, in the results, from the code: the exact
   chain from a person's return to speech (perception's enter and
   resolved rows, the consumer, the presence turn at priority 30, the
   wake vocabulary it renders), whether the `arrival:<name>` row Parts
   A and C write is read by anything, and what suppresses a second
   greeting on the brain's side given that Part C's rekey re-asks the
   enter questions on every key change and three pids resolved to Ryan
   in four hours on 2026-09-13. If the brain would greet on every
   re-mint, say so before the restart and stop there.
4. One brain restart, its own landing, announced, clean tree, the step
   line naming the commit; the rules line below is amended for it.
5. The job's own report: `mind_presence` says how many rows it scanned
   and how many it consumed, so a job that succeeds while consuming
   nothing is visible in the log.

## Part G: the arrival that was not one, and the dwell wake for a named man (added 2026-09-13 21:05Z)

The window (results 35 A to C): the first `arrival:Ryan` in the store's
life was written four seconds after the repaired unit started, born
`anon:450ed9` and caught by Part C's rekey path; it fired for a man
who never left (`away_s` null) because `identity_last_seen` is in
memory only and a cold start reads an empty map (the carried rule is
`REGREET_AFTER_SECONDS` 300, not the 600 s linger, which is the
tri-state horizon; corrected 22:00Z), which breaks task 33 gate (c) (a restart with Ryan present produces no second greeting); and
eighteen seconds later `unknown:450ed9:dwell` fired for his canonical
pid on the row keyed `id:Ryan`, because `persons.due_wakes`
(`persons.py:880-894`) asks nothing about whether the pid carries a
label. With Part F's transport these two would have the robot greet
Ryan by name and then ask him who he is, after every restart and every
re-mint. Perception-side, small, landed with F as one landing:

1. Dropped 2026-09-13 21:20Z on Ryan's word ("I don't really care if
   a restart breaks it, that's an exceptional circumstance"): seeding
   `identity_last_seen` from the ledger at load is a convenience if the
   agent has already written it, not a gate; task 33 gate (c), no
   second greeting on a restart with him present, is relaxed on that
   word and the results record the quote.
2. `due_wakes` gates on the pid not being bound to a labelled person.
   Test: a named pid at 20 s dwell produces no unknown wake; an
   anonymous one still does, once.
3. One perception restart, announced, on a clean tree, before F's
   brain restart; the live check is Ryan's first return after both.

## Part H: the reverse channel answers for a person (added 2026-09-13 21:20Z)

Results 35 (the object_bearing read): the route works for objects
(shelf, bottle, armchair answer with bearings), and every ask this
brain process has seen was for `ryan` (829 counter rows against 33 for
shelf); over the store's life the model emitted `[LOOK:...]` 491
times, overwhelmingly `[LOOK:ryan]`, and the route answered "no located
object of that class" every time. The head has never once turned to
Ryan because it was asked to. Console-side, landing on Part F's brain
restart: `object_bearing` answers for a person from `room_now`'s
roster in the same shape (class the identity, the ids the key and pid,
the age from `last_seen_age_s`), matching the ref on identity or on
pid case-normalised, because the dwell wake's text asks the model to
`[LOOK:<pid>]` for an unknown person (rules 7). Contract row and the
OpenAPI test updated; tests on an empty store and on rosters of one
and two; the Pi's own parser run against the served document over ssh
as task 34 Part A did. The object table's duplicates (23 shelf
instances, `ambiguous: true` on every found) are the next slice's item.

Amended 2026-09-13 22:15Z from building it: the sentence "the head has
never once turned to Ryan because it was asked to" was wrong. The Pi's
`_handle_look` tries the object route first and on `found: false`
falls through to the wide-attention selector, which arms the tracker
off the faces feed (142,262 pulls since 06:00Z), so `[LOOK:ryan]` does
turn the head today, closed-loop. What is true is that the reverse
channel has never answered for a person. A `found: true` for a person
would pre-empt that fall-through and turn the look into one open-loop
yaw with a 2.5 s hold and no lock, which is worse. So the person branch
lands behind a flag defaulting off (one name, documented in the
contract with the `kind` field and the reason); the served answer for
a person stays `found: false` until the Pi treats `kind: person` as
"arm the selector" rather than "command a yaw", which is Pi-side list
item 14 and Phase 5's motion slice. Tests: flag off answers `found:
false` with no `kind` for a person; flag on answers as built; both seen
to fail.

## Out of scope

Head pose to the brain and the rule for a face fixed in the room
(Phase 5's gaze frame; until then perception cannot tell a picture from
a person standing still and does not pretend to); the phantoms' cause
beyond what Part D shows; any behaviour rule; the speaker key (live,
task 34).

## Rules

Everything in CLAUDE.md and tasks 31 to 34's rules. Task 33 A.3's
numbers after 15:00Z, from the rows. The perception unit restarted by its unit only, once,
announced (the robot is blind to presence for the restart); the brain
restarted once for Part F (and once more only if Part B.3's fix
touches the brain side), the perception unit once more for Part G, each
on a clean tree, the step line naming the commit. No prototype of Ryan's is
deleted; the archive copy precedes every write to the table; no
enrolment of anyone but Ryan without his word. Every count with the
query that produced it, in the same line. Results
`docs/results/35-arrival-floors-and-the-table.md`, raw under
`bench/35/`.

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
restarted only if Part B.3's fix touches the brain side, once, on a
clean tree, the step line naming the commit. No prototype of Ryan's is
deleted; the archive copy precedes every write to the table; no
enrolment of anyone but Ryan without his word. Every count with the
query that produced it, in the same line. Results
`docs/results/35-arrival-floors-and-the-table.md`, raw under
`bench/35/`.

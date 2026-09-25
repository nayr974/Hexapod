# Results 35: the arrival wake, the three floors, and the table

`gx10-1`, 2026-09-13. Brief: `docs/tasks/35-arrival-floors-and-the-table.md`.
Raw under `bench/35/gx10-1/`.

> **Parts A, B and C's sections below are written by the orchestrator from the
> landing commits (`beb80fd`, `e830554`, `afd4700`), from the code as it stands
> at `81cf96d`, and from the bench artefacts -- not by the sessions that did the
> work.** Where a number could be re-read on the box it was re-read and carries
> the query; where it could not, the commit it comes from is named. The rule
> being satisfied is CLAUDE.md's: a result that lives only in a commit is not a
> record. Part D's section was written by the session that landed it.

---

## Part A: the arrival wake suppresses itself

**The fault.** `people.py:249` stamped `identity_last_seen[label] = now` for
every known track in the sighting loop; `:258` then ran the enter pass; `:369`
read that same stamp and returned because `(now - last) == 0` is less than
`REGREET_AFTER_SECONDS` 300 (`:93`). **No absence of any length could satisfy
it.** Ryan returned at 07:36:59.109Z on 2026-09-13 after twenty-four minutes
out of view, past `IDENTITY_LINGER_S` 600; `person.identity_resolved` and
`person.enter` fired for `id:Ryan` in the same millisecond and no wake
followed. The function's own docstring said it could never have fired on
slice 1 because the gallery was empty -- which is what turned this into an
hour's find instead of a week's, and is why CLAUDE.md now carries "a rule that
cannot be exercised yet is recorded as untested, not as implemented".

### A.1 The ordering, and the brief's premise for choosing was wrong

The third ordering was taken: **the pre-tick value is passed in**. The stamp
stays in the sighting loop; `tick()` records, per label sighted this tick, what
the map held *before* the stamp (`setdefault`, so the first reading wins when
two tracks carry one label) and hands that to the enter pass. The parameter is
optional, so a direct unit call reads the map as before.

The brief asked which ordering was right given "what else reads that map inside
a tick", naming `identity_states` at `people.py:388`. **That premise is wrong
and the landing session said so rather than quietly relying on it**: `:388` and
`room.py:791` both read the map in the *publish* stage, after `tick()` has
returned. Nothing reads it between the sighting loop and the end of `tick()`,
so all three orderings are observationally equivalent today. The third was
chosen anyway, for a reason that is about the next reader rather than this one:
it makes "the map is current the instant sightings are processed" structural
rather than dependent on the order of two loops, and it states "before this
tick" in a signature instead of implying it by loop position.

### A.2 Seen to fail first

Against the unfixed file, 5 of 6 new tests fail, including
`assert [] == ['arrival:Ryan']`, and the seeded-gallery replay fails with
"expected exactly one arrival:Ryan at the re-entry, got []". The sixth passes
either way **by design** -- it is the guard that the track really reaches
`known` -- and is named as a guard rather than counted as a pass.

### A.3 The seeded-gallery replay, and what the seeding is for

A replay's gallery is empty by design (`queried: false`, no store socket), so
the fixture replays `34-c3-enter-dwell-leave` twice against one continuous
model: pass 0 replays it with the deployed empty gallery and **harvests the
anonymous ledger's bank**, which is then served as one labelled `entities` row
plus its `face_prototypes` rows through the exact two-query shape
`load_gallery` reads. Nothing comes from the live store.

    682 of 999 frames re-hashed against the manifest, ALL MATCH
    pass 1  names ['Ryan'], wakes ['unknown:c42fe8:dwell']   <- no arrival
    900 s empty, person.leave for id:Ryan
    pass 2  arrival:Ryan at 1026.876, away_s 999.375, key id:Ryan

An interpretation recorded as an interpretation: the recording holds a single
124.9 s entry, so a re-entry and 300 s of absence cannot fit inside it; the two
passes and the 900 s gap are the fixture's construction, not the recording's
content. `identity_last_seen["Ryan"]` is seeded to t0 -- the live state at
07:17Z, the robot having just seen him.

**"682 frames" is 682 *fresh* frames across 999 manifest rows**; 317 were
unchanged, 0 dark, 0 error. Corrected from the first report of it.

### A.4 Two findings outside Part A, recorded and not acted on

* **pids are not reproducible across replays.** `persons.py:485` mints with
  `secrets.token_hex(3)`, so the same frames gave `4f0a43`, `c9ce67` and
  `2f6f43` on three runs. Behaviour is deterministic; pid *strings* are not.
  **Part E's gate must never assert a pid literal.**
* the deployed baseline reproduces R3's failure at i=157, t=19.626 s, published
  `n_present` 1 against a roster of 2 -- which is Part B.3's.

6 new tests; 179 passed with the neighbouring perception suites. Landed at
`beb80fd`.

---

## Part B: the three floors, one number

### B.1 One constant, named once -- and the brief was wrong about what it stops

`persons.MINT_FRAMES` 8 within `MINT_WINDOW_S` 5.0 is the one constant, kept
where the evidence is gathered. `people.PERSON_ENTER_STABLE_S` 3.0 is
**deleted** rather than re-timed, and deliberately **not aliased**: an alias is
a second name to keep true. The two floors are joined by `track.pid_minted`,
set in the one object that holds both tracker and ledger, because the pid
string alone cannot say which side of the mint it is on -- rules 5 makes the
provisional id *become* the pid.

Measured on Ryan's own recording: the old floor gave **one human two entity
rows** and two enter/leave pairs on `34-c3-enter-dwell-leave`; the aligned
floor gives one of each.

**And the brief was wrong about what this stops, which the landing session said
rather than letting the number look like the fix.** The eleven phantoms of the
night of the 13th were *minted*, so each was seen at least eight times inside
five seconds -- one head glance at 8 Hz is eight frames. **Aligning admission
does not stop the eleven.** It stops a different phantom: a track the embedder
never once looked at, which used to enter on a 3 s timer with no pid at all.
What stops the eleven is B.2. The brief's own synthetic test (one detection
every two minutes) passes on B.1 *for the wrong reason* -- 120 s between
detections is far longer than the 10 s evidence TTL -- so a test was added for
the case the eleven actually were.

### B.2 Banking moves from mint to dwell, and the second list that had to exist

`bank_is_open` is `attentive AND dwell >= ANON_WAKE_DWELL_S 20 s`, in front of
absorb in the match branch; `_mint` no longer absorbs at all. The absorb rule
(cos 0.6, K 12 by bucket) is untouched.

A design decision taken and stated rather than buried: **a minted pid with an
empty bank scores `best_cos` 0.0, so the same face re-clusters and re-mints
every second** -- a mint storm worse than the phantoms. So a `Person` now
carries two lists: the **bank** (persisted, matched by the gallery) and
**evidence** (the mint cluster, in memory, dropped 10 s after the visit ends).
A glance-phantom therefore ends with no bank and no evidence and is
unmatchable for ever, which closes the ghost-match harm on the in-memory side
too. The cost, stated rather than discovered: a real visitor who leaves for
more than 10 s before reaching 20 s of dwell re-mints.

### B.3 R3 is not two counts disagreeing -- it is one fact published at two precisions

At tick 157 an entity's true age was 4.0000-and-a-bit seconds, so `in_view` on
the raw float said gone and `unknowns` published 1, while the row published
`round(age, 3) = 4.0` and any consumer re-deriving membership from it got 2.
The count and the roster were **five independent walks of `entities`**, each
asking `in_view(now)` again, with the rounding *behind* the decision instead of
in front of it. Now `age_s()` rounds before the rule, `in_view` is measured on
the rounded value, `occupancy()` walks `entities` once, and `room.payload`
stamps each row's `in_view` from that set. R3's arithmetic is byte-for-byte
what failed -- not weakened -- with a second clause added.

Also corrected: tick 157 is **not** "a second face appearing" as the brief
says. The frame count is 1; the second roster row is the *older* entity ageing
out through the grace.

### B.4 And R2 had been asserting nothing

`RunObserver` read `present_duration_s`; `room.py` publishes `present_s`.

**Corrected by task 36 Part J: `present_duration_s` was not invented.**
`people.PersonEntity.as_dict` (`perception/people.py:321`) really does write it —
on `PeopleModel.snapshot()["people"][]`, which is **perception-internal** and
feeds `RoomStage.payload`. The row that *leaves* the process calls it
`present_s`. So R2 and R4 borrowed a **real key from the wrong surface, one hop
away**, which is a more interesting failure than a typo and a harder one to see.
Neither is renamed — a rename changes a live row shape for a spelling — and both
are now declared in the keys modules and pinned by a test. Every
row was `None`, so `delays` was empty, so `early` was empty, so R2 printed
"delay from first sighting [] s, all >= 3.0 s" and **passed** on both
sequences -- in results 34, and again in Part A's baseline, where it was
reported as a pass. R4's "longest dwell" `max` had the same dead key. Both
fixed. **Results 34's R2 line is withdrawn.** This is the second instance of
the family (task 34's `pcm_bytes` against `pcm_seconds` was the first) and is
why CLAUDE.md now carries "a check is seen to fail before it is trusted".

### B.5 A behaviour change flagged before the restart rather than found after

`n_present` now reads 0 for roughly the first second of a new face, and a
person the yaw gate never lets the embedder see is never counted present at
all -- so `gates.py:481`'s `solo` stays true for that first second. Asserted
explicitly rather than left to be met. **Part C then reversed the second half
of this**, for a reason recorded in C.2.

12 new tests; 809 passed, 10 skipped across 25 perception-adjacent files.
Landed at `e830554`.

---

## Part C: one bank per person, kept

### C.1 Presence and identity are two facts with two sources

`MINT_FRAMES` 8 within `MINT_WINDOW_S` 5.0 is now asked of **detections** for
presence (`Track.detections_in`, "consistent" meaning rules 4's association put
them on one track) and of **embeddings** for identity (the ledger, unchanged).
The detection floor is strictly the weaker of the two -- every embedded
observation is a detection -- which is what makes it safe as the presence
floor, and that is asserted rather than assumed.

Part B's defending sentence is quoted in the new docstring and **marked
wrong**: "Nothing about a face the embedder has never once been able to look at
is evidence that a human is in the room." It is wrong about a person in profile
-- detected, past rules 4's `MAX_YAW_RATIO` 0.7, never embedded -- and
`gates.py:476-478` turns that into silence toward someone standing in front of
the robot, which is the failure the gate exists to prevent. The phantom
residual and the 0.875 s first-window gap are accepted on the side the gate
already chose, and both are in the docstring rather than left to be
rediscovered.

### C.2 The finding that matters most: Part A reached one entry in forty

`arrival:<name>` only ever fired from `_maybe_enter`, i.e. for a row **born**
`id:<name>`. On this box, of 380 `person.enter` rows at the time of the
landing: 337 `anon:<pid>`, 34 `tr:<id>`, **nine** `id:<name>`. The deployed
pipeline mints a pid about a second in and names the track at two seconds, so
the row is born anonymous and **migrates**, and `_maybe_enter` never runs
again. Part A's ordering fix was necessary and nowhere near sufficient.

Re-read at 20:46Z on 2026-09-13, `SELECT CASE WHEN key LIKE 'anon:%' ... END,
COUNT(*) FROM ledger WHERE source='perception' AND event='person.enter' GROUP
BY 1` -> **anon: 360, tr: 41, id: 11**. Same shape, same conclusion.

`_rekeyed` now re-asks the two identity-shaped questions where the **key**
changes -- `person.reappear` for a same-key re-enter inside 600 s, else the
arrival check -- and `person.enter` is not re-emitted. **This is what produced
the first `arrival:Ryan` in the store's life** (see "the restart window"
below): the row was born `anon:450ed9` and migrated, so Part A alone would have
missed it.

`tr:<track_id>` rows are no longer written to `entities`: section 5 says
nothing may be keyed on a track id, such a row can never be matched, merged,
named or retired, and `entities` has no delete. The old 3.0 s floor had already
left 34 of them (41 by the re-read above). The person still appears in
`state.room_now`, which is what `gates.py` reads.

### C.3 One bank per person, kept

A known track whose pid is not the canonical one merges into it every tick,
absorb at cos 0.6 and K 12 by bucket unchanged, the pid retired into the
ledger's merged map -- which `persons_store` publishes and `load` refuses to
rebuild, so it survives two restarts. That is "nothing keeps a merge merged"
closed **without giving the store a delete**. Perception may not write
`entities.merged_into` (deliberately outside its ACL), so the tombstone is the
repair's enrolment-kind write.

### C.4 Four things the brief got wrong, all found by building it

* **"no prototype of Ryan's is deleted" and "K 12 by bucket" cannot both hold
  literally.** A full bank absorbing into a full bank evicts the most
  redundant, and three of Ryan's twelve are displaced. The repair deletes zero
  rows belonging to any pid that resolved to him, and writes the displaced
  vectors out base64 in full so they are recoverable without the archive.
* **it is not two pids but four** at the time of the landing: `450ed9`,
  `7e02e9`, `bc079e`, `d7c99f` all resolved to Ryan; `bc079e` and `d7c99f`
  clear nothing at cos 0.6 (best 0.499 and 0.468) and are borderline
  ghost-matches, retired contributing nothing. By the window it was
  **fourteen** -- see the window section, where the counting rule itself turned
  out to be too narrow.
* **the table moved**: 16 banks / 102 prototypes / 352 anonymous rows at
  07:52Z read 17 / 107 / 398 at 11:07Z and 19 / 112 / 430 at 20:49Z.
* **`retired_reason` did not exist**; migration 0015 adds it, `ENROLMENT` only.

### C.5 The re-mint mechanism makes most absorption impossible by construction

A pid re-mints because `best_cos < ANON_THETA 0.48`, while the absorb bar is
0.6 **on the same quantity** -- so 8 of 12 are refused. That is the rule
working, not failing, and the asymmetry is a standing item rather than a bug.

30 new tests, **all seen to fail first**: against HEAD, 21 failed and 3 errored,
including `assert 0 == 1` on the person-in-profile test. The 6 that pass either
way are named as guards rather than counted. 715 passed, 7 skipped across the
17 affected files. Landed at `afd4700`.

**One thing that count did not cover, found by Part D:**
`tests/rules/test_store_acl.py` was **red** at `afd4700` -- Part C added
`retired_reason` to `acl.ENROLMENT` and left two assertions on the old column
set. Confirmed by checkout rather than by report (`git checkout afd4700 &&
pytest tests/rules/test_store_acl.py` -> `FAILED
test_the_enrolment_kind_is_exactly_the_merge_on_a_person`), fixed in Part D.
The "17 affected files" did not include it.

---

## Part D: the crop that shows what was minted

**The fault, in one line.** Perception keeps no frames, so the eleven anonymous
persons minted in an empty room between 07:17Z and 07:37Z are bearings in a
table, and the cause — art on the wall, a detector habit, a reflection — is a
reading nobody can check. Ryan was asked and answered twice inside a minute,
differently ("no, there isn't" / "possibly actually, there are two small pieces
of art that have a face on the wall"), and **neither answer can be checked
against anything**. This part makes the next phantom a picture someone can look
at.

### D.1 Where the crop is written, and what the filenames are

```
~/bench-archive/perception/mints/<pid>/face.jpg     the padded face crop
                                      /frame.jpg    the whole frame, reduced
                                      /mint.json    the caption, written LAST
```

On the box, never under `bench/` (CLAUDE.md, and these are pictures of whoever
walked past the robot). `PERCEPTION_MINT_CROPS_DIR` names it for both sides and
is **deliberately left unset on gx10-1**: perception's default
(`mint_crops.DEFAULT_DIR`) and the brain's (`api.default_mint_crops_dir`)
resolve to the same absolute path, so nothing in the live env file has to change
for the restart.

* `face.jpg` — the detector's box padded by `FACE_PAD` **35 %** and clamped to
  the frame, longest edge at most `FACE_MAX_PX` **320 px**, never upscaled. The
  padding is the part that matters: a bare face box on a picture frame looks
  exactly like a bare face box on a person, and 35 % is what puts the picture's
  frame, or the wall, or a pair of shoulders, into the crop.
* `frame.jpg` — longest edge `MAX_PX` **640 px**, the same constant task 33
  Part C.3 used for the console thumbnail so the two pictures are comparable.
* `mint.json` — pid, wall time, `frame_wh`, `bbox`, `crop_box`, `track_id`,
  `bearing_deg`, detector `score`, `yaw_ratio`, `eye_roll_deg`, `quality`,
  `attentive`, `status`, `label`, `sightings`, `detections_in_window`, `bytes`.
  Written last, so its presence means the mint is complete; each image is
  renamed into place on its own, so a reader never sees a torn file.

**Written by the tick, not by a new stage.** `mint_crops.MintCrops` is owned by
`people.PersonsStage` — the one object that holds the frame, the track's box and
the ledger's answer in the same tick — and runs inside the `update` stage that
was already there. The ring's stage table is unchanged, so task 33 Part A's
recorded gate ("the deployed tick's `tick_started` row names its **seven**
stages") does not move. It ships **ON** (`PERCEPTION_MINT_CROPS=1`), unlike the
console thumbnail, because results 35 is to show "the first one caught after the
restart" and a feature that ships off cannot do that.

**A mint is detected from outside the ledger and the ledger is not asked to
announce it**: `_mint` is the only thing inside `assign_tick` that adds a key to
`ledger.persons`, so the keys that appear across that one call are this tick's
mints. Section 5's principle — "the only thing that crosses this module's
boundary is a 512-d vector and a little crop metadata" — holds: `persons.py`
never learns what a pixel is.

### D.2 The bound, and what happens at it — chosen, not discovered

| bound | value | what happens |
|---|---|---|
| `MAX_MINTS` | **256 mint directories** | the **oldest directory is deleted**, oldest first, until it holds |
| `MAX_TOTAL_BYTES` | **64 MB** over the tree | the same, and either bound can evict |
| `MAX_FILE_BYTES` | 400 kB per file | that one file is **not written**, counted `oversize` |
| `QUEUE_MAX` | 8 pending mints | the crop is **dropped**, counted `queue_full`; the tick never blocks |

**A ring, and not a stop.** The other choice — refuse to write once the tree is
full — fails silently in exactly the case this part was built for: a mint storm
is when the archive fills *and* when there is most to look at, and an instrument
that stops recording at the interesting moment is the fault of 2026-09-11 in a
new place. The ring keeps the property the part exists for: **the next phantom
is always a picture someone can look at**. What it costs is stated rather than
discovered — evidence older than the last 256 mints is gone, which on a night of
eleven phantoms is about twenty-three nights of history — and every eviction is
counted (`evicted`) and logged with the pids it took. The ring is also the only
thing that reclaims the crops of a pid that was merged away (D.3), which is a
second reason a stop would have been the wrong failure mode.

At the measured 72 kB a mint the **count** is what binds: 256 mints is 18.5 MB,
against 61 GB free on a disk that is 94 % full (`df -h ~`). The byte bound is
the backstop against a frame that encodes pathologically — uniform noise, the
worst case a JPEG encoder sees, measures 165 kB for the same 640x360.

### D.3 Which of merge / resolve / expire drops the crops, and why

| event | drops? | why |
|---|---|---|
| **resolve** | **yes** | the pid is the one a **labelled** `entities` row's `face_person_id` points at (`gallery.pid_for(label) == track.pid`). Perception cannot write that pair — it writes `face_person_id` only on `anon:<pid>` (`persons_store.py:497`) and a label only on `id:<name>` (`room.py:833`), and `acl.PERCEPTION` has neither `merged_into` nor `retired_reason` — so a labelled row carrying a pid is **an enrolment, a decision a person made**. The crop has no evidential value left (we know who it was) and a face photograph of a named member of the household should not sit in an archive |
| **expire** | **yes** | `AnonLedger.consolidate`'s 14-day sweep (rules 5, "drop persons unseen 14 days") removed the row, so nothing can ever name the crop again. `Person`'s own docstring already said the row "survives for the 14-day sweep **and for Part D's crop**"; this is the other end of that sentence |
| **merge** | **NO** | Part C's `_merge_resolved_pids` retires a re-minted pid into a labelled person's canonical bank **every tick**, on the gallery's vote: `MATCH_THRESHOLD` 0.4 over a top-3 mean. That vote can be wrong about a picture on a wall — Part C found `bc079e` and `d7c99f` had each "resolved to Ryan" while clearing nothing at the 0.6 absorb bar (best 0.499 and 0.468) and called them borderline ghost-matches. **If a merge dropped the crops, a ghost-match would delete the only picture of the thing it was wrong about**, in precisely the case Part D exists to catch. `AnonLedger.merged[pid]` still names the retired pid, which still names the directory, so the crop is what lets someone check the merge was right |

Two further corrections the building of it forced, both of them things the
brief's sentence does not say and a reader would have got wrong:

1. **"When its row expires" is the LEDGER's row, not the roster's.** The eleven
   phantoms died at `PERSON_TTL_S` 30 + `PERSON_LEAVE_HOLD_S` 12 = **42 s**,
   which is the room model's presence expiry. A crop deleted 42 s after it was
   taken would have been gone hours before anyone was awake to look at it — Part
   D would write files nobody could ever see, which is the failure it exists to
   end. Pinned by `test_the_rooms_42_second_expiry_does_not_drop_the_crops`.
2. **The drop must be idempotent.** The tick has no memory of what it asked for
   a second ago, so it asks for the resolve-drop on *every* tick a named
   person's canonical pid is on a live track. Without the `_dropped` memory that
   is eight `rmtree` jobs a second against a directory that no longer exists,
   and a full `QUEUE_MAX` would push a real mint's crop out. Found by the merge
   test, which counted 8 drops where 1 was meant.

### D.4 The console route, and how it is gated

`GET /api/perception/mint-crop?pid=<pid>&which=face|frame`, in the contract's
table and in `test_console_api.py`'s transcribed route list.

* **`api.authorize(request)` is the first line of the handler**, before the pid
  is read and before any path is built — task 33 Part C's shape. The SPA fetches
  it with the bearer into a `blob:` URL (an `<img>` cannot carry a header) and
  revokes the URL when the page is rebuilt or the view is torn down, exactly as
  the thumbnail does; the token never reaches the DOM.
* `test_the_crop_route_authorises_before_it_touches_the_file` asserts more than
  the 401: it asserts the 401 body is **identical** for a pid that has a crop
  and one that does not, so nobody without the token can probe which pids the
  robot has pictures of.
* **403 for a pid a labelled `entities` row carries.** Perception drops those
  crops itself; if that delete failed, raced, or the file predates the rule, the
  console must not hand out a photograph of somebody the store can name. The
  drop rule is checked at both ends for `frame_snapshot`'s stated reason: "a
  bound only the producer checks is a bound nobody checks."
* **404** when nothing was written, the crops were dropped, or the ring evicted
  them — all four reasons are in the detail. **422** for a pid that is not a
  path segment (`safe_pid`, checked on both sides).
* **Not staleness-checked**, unlike the thumbnail, and this is deliberate: the
  thumbnail is "the camera's last frame" and a stale one is a lie about now,
  while this is a picture of a moment that has passed whose whole value is being
  there the next morning. The age is served in a header and never used to refuse.
* The person page shows both pictures **for an anonymous row only** (`r.pid &&
  !r.name`), captioned with the size, the mint time and the bearing from
  `mint.json`.

**Perception's ACL was checked first and is unchanged.** `acl.PERCEPTION` may
set `state.room_now`, `state.perception.*`, `entities` (a fixed column set) and
`face_prototypes`. A crop path on an `entities` row is not in `_ENTITY_COLUMNS`
and would have meant widening it. **It was not widened**: the path is derivable
from the pid, both sides compute the same default, and **nothing about the crop
is written to the store at all**.

### D.5 The three tests, seen to fail first

`bench/35/gx10-1/35d-tests-seen-to-fail.txt` holds every run below.

| run | what was broken | what failed |
|---|---|---|
| HEAD `afd4700` | every Part D change reverted, `mint_crops.py` removed | collection: `ImportError: cannot import name 'mint_crops'` — a **weak** failure, which is why the three below exist |
| mutation 1 | the capture removed from `update_stage` | 7 tests, incl. `AssertionError: assert []` where a mint must have written |
| mutation 2 | the resolve branch left without its drop | `AssertionError: the crops outlived the resolve`; `assert [] == ['450ed9']` |
| mutation 3 | `enforce_bound` turned into a no-op | `the ring did not evict oldest-first`; `assert 10 == 4`; `['000000'…] == ['000003','000004','000005']` |
| landed | nothing | **20 passed** |

The brief asked for three; the file holds **20**, the extra ones being the merge
exception, the 42 s expiry, the millisecond ceiling, the idempotent drop, the
path-segment refusal and the five console-route assertions. No pid literal is
asserted anywhere (`persons.py:758` mints with `secrets.token_hex(3)` — the
brief cites 485, which is where it was before Part C); what is
asserted is its shape and where it went.

Whole affected-file run, after `pgrep -a pytest` was empty
(`bench/35/gx10-1/35d-tests.txt`): **613 passed, 3 skipped** over 20 files.
`make test` and the `--live` gate were not run.

### D.6 What the crop costs — bytes and tick milliseconds

`bench/35/gx10-1/35d_crop_cost.py` → `35d-crop-cost.json`, 2026-09-13T11:36:25Z,
against a real 1920x1080 frame off this box (the last frame of
`~/bench-archive/31/34-c3-one-person`) and the box perception's own tracker
produced for it, under the overlay the unit runs with (`opencv-python-headless
5.0.0`, numpy 2.5.2):

```
$ uv run --with opencv-python-headless==5.0.0.93 python bench/35/gx10-1/35d_crop_cost.py
```

| | |
|---|---|
| **the tick pays** | **0.336 ms p50, 0.400 ms p95** (max 7.74 ms, one allocation outlier), n=200 — a crop copy and one `cv2.resize` |
| the worker pays, off the tick | 0.489 ms face encode, 0.454 ms frame encode (p50), 6.8 ms end-to-end for one mint including the write |
| **bytes per mint** | **72 254 B** — `face.jpg` 13 890, `frame.jpg` 58 113, `mint.json` 251 |
| at the count bound | 256 × 72 kB = **18.5 MB** |

**Under the brief's stop condition of 1 ms p95, so Part D stands.** The
measurement overstates the deployed cost: the bench never drains its queue, so
every iteration's arrays are fresh pages, where the live path reuses the
allocator's. `cv2.INTER_LINEAR` and not `INTER_AREA` for the in-tick reduce:
AREA is the better downscale and costs 1.007 ms p95 on a 1080p frame against
LINEAR's 0.044 ms, and a millisecond is the whole budget this part was given, so
the picture takes the aliasing.

The venv the tests run in has **no cv2** (it is the brain's, and CLAUDE.md
forbids `uv sync --all-extras` on a box serving the brain), so there the numpy
stride fallback runs at 0.88 / 1.02 ms. The cost test asserts each path against
its own ceiling and says which ran, rather than asserting a number that is not
about the robot or letting the deployed path regress by a factor of five
unnoticed.

**Smoke against the real archive path**, before any restart (no unit touched):
one synthetic mint written to `~/bench-archive/perception/mints/5m0k30/`
(13 890 + 58 113 + 274 B), then dropped; the tree is empty again.

### D.7 What in the brief was wrong, and what else was found

1. **"No larger than the faces feed's `frame{w,h}`" is vacuous as a bound.** The
   faces feed publishes the **decoded** frame's size — 1920x1080 on this box
   (`faces_feed.py`) — so any frame satisfies it by construction. It is task 33
   Part C.3's sentence, where the real number was `frame_snapshot.MAX_PX` 640.
   Both are asserted here, and 640 is the one that bites.
2. **"Dropped … when its row expires" is ambiguous and the tempting reading is
   fatal**: the room model's 42 s presence expiry would delete every phantom's
   picture before morning. It is the ledger's 14-day row. (D.3)
3. **A merge cannot be treated as a resolve** — the brief's own sentence says
   "resolves to a person", and Part C made a merge happen on every tick on a
   cosine that can be wrong about a picture. (D.3)
4. **Task 33's "no face crop is stored anywhere" is now half false.** The
   contract's `GET /api/perception/gallery` row and the SPA's "Not yet" card
   both said it; both now say there is no crop of a **named** person anywhere,
   and point at Part D for the anonymous one. The gallery route is still 503 and
   this does not change that: Part D writes a crop for an anonymous mint and
   deletes it the moment an enrolment names that pid, which is the opposite of
   an enrolled gallery.
5. **`tests/rules/test_store_acl.py` was red at `afd4700` and this run is what
   found it.** Part C.2 added `retired_reason` to `acl.ENROLMENT` (migration
   0015) and left two assertions in that file naming the old column set;
   `afd4700`'s "715 passed across the 17 affected files" did not include this
   one. Fixed here, with the reason beside it, rather than left red.

### D.8 Owed, and not done here

* **The first phantom caught after the restart** — the restart is the
  orchestrator's window, after Part D, and this session restarted nothing. Until
  then this rule is **untested live** (CLAUDE.md: "a rule that cannot be
  exercised yet is recorded as untested, not as implemented"). The whole of
  D.1–D.4 has run only against fixtures and one real recorded frame.
* **A replay writes no crops.** `build_stages(crops=False)` on the `--replay`
  path, for the reason `--replay` forces the log sink: a replay's crops would
  land in the live archive under pids minted from pixels that are minutes or
  days old, and "the first one caught after the restart" would then be a lie.
* The live console cannot serve this route yet: the brain process (PID 3559007)
  predates it. Task 34's rule stands — a route committed and not restarted is
  not live.

---

## The restart window, 2026-09-13

Announced to the planning session and authorised by it on Ryan's standing word;
Ryan was in the room for the whole of it and had been told the robot would be
blind to presence. The session was quiet: last run `rb94998037421` FINAL at
19:05:46.542Z, last turn 19:05:46.535Z. Tree at `81cf96d`, `git status
--porcelain` 0 entries at the stop. **Blind for 2 min 46.6 s.**

    20:49:31.155Z  window open, tree 81cf96d clean
    20:49:31.392Z  systemctl --user stop perception   (was PID 3604795)
    20:51:20.312Z  archive re-taken, VACUUM INTO
                   ~/bench-archive/35/hexapod-pre-repair-20260913T2055Z.db
                   sha256 2102e112d649b1f872ca65ecd9786787a58a6a95a16c88895bc52777b8ce9a63
                   58,040,320 bytes
    20:51:25.879Z  repair --apply (the script re-computes the sha itself)
    20:51:26.006Z  repair done, 127 ms
    20:51:36.397Z  replay 1: 34-c3-one-person,        370 frames re-hashed, all match
    20:52:00.257Z  replay 2: 34-c3-enter-dwell-leave, 682 frames re-hashed, all match
    20:52:17.960Z  systemctl --user start perception  -> PID 32937
    20:52:19.888Z  tick_started
    20:56:20.020Z  the fourth tick_summary; one minute of rows read

An earlier archive was taken at 20:49:38.381Z (sha256
`6645abbc22c8b47014e115942142430b907b17dd8290485ebd0cc6478bbc3c69`) and kept;
the second was taken because the repair script was edited between the two, and
"the archive precedes every write" is about the write, not about the window.

### W.1 The dry run against the live table caught the repair breaking the brief's hardest rule

`resolved_pids` asked only `person.identity_resolved`. `anon:f1d0c1` holds 6
prototypes and has **no** such row, so the first plan classed it a phantom and
**would have deleted it**. But the ledger holds

    {"event": "person.leave", "key": "id:Ryan", "identity": "Ryan",
     "pid": "f1d0c1"}   at 2026-09-13T20:29:59.708Z

Part C's own `_rekeyed` path changes the pid under a row that is **already**
`id:<name>`, and a re-mint under a known row emits no fresh
`identity_resolved` — the name never "resolved" again because it was never
lost. So the repair's notion of *resolved* was narrower than the brief's by
exactly the mechanism Part C had introduced three hours earlier.

Widened to any perception row carrying both a pid and a labelled identity:

    SELECT DISTINCT json_extract(json,'$.pid'), json_extract(json,'$.identity')
      FROM ledger WHERE source='perception'
       AND json_extract(json,'$.pid') IS NOT NULL
       AND json_extract(json,'$.identity') IS NOT NULL
       AND json_extract(json,'$.identity') <> ''

resolved pids 5 → **14**; `f1d0c1` moved from *clear* to *merge*; phantom banks
15 → 14; phantom prototypes 74 → **68**. `tests/rules/test_task35_repair.py`
10 passed after the edit. The change is in `bench/35/gx10-1/repair_one_bank.py`
with the reason in the docstring.

### W.2 What the repair did, each count with the query the script printed

| | before | after |
|---|---|---|
| `SELECT count(DISTINCT person_key) FROM face_prototypes` | 19 | **5** |
| `SELECT count(*) FROM face_prototypes` | 112 | **44** |
| `SELECT count(*) FROM entities WHERE COALESCE(merged_into,'')<>'' OR COALESCE(retired_reason,'')<>''` | 1 | **19** |
| `SELECT count(*) FROM entities WHERE kind='person'` | 503 | 503 |
| `PRAGMA table_info(entities)` → `retired_reason` | false | **true** |

**No prototype of Ryan's was deleted.** 44 = 12 (`450ed9`, canonical) + 12
(`7e02e9`) + 10 (`bc079e`) + 4 (`d7c99f`) + 6 (`f1d0c1`): all five of his pids'
rows are intact, and the merge changed which twelve the ledger loads, not which
rows the table holds. Six of his prototypes were displaced from the canonical
bank by absorption and their vectors are written out base64 in
`bench/35/gx10-1/35c-repair-applied-live.json`. The 503 person rows are left to
the 14-day rule. Migration 0015 was applied by `Store.open` during `--apply`,
as Part C designed.

### W.3 The proof it took is in the new instance's own `tick_started` row

    gallery            people 1, vectors 12, queried true, source store.entities+face_prototypes
    persons_store.load loaded true, persons 1, prototypes 12, rows 44,
                       retired_banks_skipped 4, 18 retired pids listed
    mint_crops         attached true, enabled true, root ~/bench-archive/perception/mints
    stages             detect, identify, assign, update, objects, gist, room, faces_feed
    restart_armed      true

The gallery has read `people 0, vectors 0` on every previous start in this
store's life. `retired_banks_skipped` is the thing that undid task 34 Part C's
merge: the retirement map is published into `state.perception.persons.merged`
and `load` refuses to rebuild from it.

### W.4 The first `arrival:<name>` ever written — and two defects it exposed

    20:52:21.067Z  person.enter              key anon:450ed9, identity null, pid 450ed9
    20:52:22.046Z  person.identity_resolved  key id:Ryan, was_key anon:450ed9, pid 450ed9
    20:52:22.053Z  wake  kind "arrival:Ryan", key id:Ryan, identity Ryan, away_s null
    20:52:40.047Z  wake  kind "unknown:450ed9:dwell", pid 450ed9, dwell_s 20.099

`SELECT COUNT(*) FROM ledger WHERE source='perception' AND
json_extract(json,'$.event')='wake' AND json_extract(json,'$.kind') LIKE
'arrival:%'` read **0** over the whole store an hour before this. Note the
shape: the row was **born `anon:450ed9` and migrated**, so Part A's ordering fix
alone would have missed it and Part C.2's `_rekeyed` is what caught it — one
entry in forty, demonstrated live.

**Defect 1: it fired for a man who never left.** `away_s` is **null**, not a
number. `identity_last_seen` is in-memory only, so a cold start reads an empty
map and is indistinguishable from a return from infinity. Task 33's gate (c) —
"a perception restart with Ryan present produces no second greeting" — does not
hold today. It is silent only because nothing consumes the row.

**Gate (c) is relaxed on Ryan's word**, relayed 2026-09-13 about 21:10Z: *"I
don't really care if a restart breaks it, that's an exceptional circumstance."*
So the seeding of `identity_last_seen` from the persisted ledger at load is
dropped from Part G as a requirement; if it lands it is a convenience, not a
gate. **Defect 2 is not covered by that**, because it fires on every re-mint and
not only on a restart, and it is the whole of Part G as a result.

**Defect 2: the dwell wake fires for the enrolled man.** `450ed9` is Ryan's
canonical bank on the row keyed `id:Ryan`, named and resolved 18 s earlier.
`persons.due_wakes` (`persons.py:880-894`) gates on `dwell_s >= 20` and `not
wake_fired` and asks nothing about whether the pid now carries a label. The
text that wake produces begins "Someone whose face you have not registered has
been in the room", so with a transport the robot would greet Ryan by name and
then ask him who he is, twenty seconds later, after every restart and after
every re-mint — and three pids resolved to him in the four hours before this
window. Both defects are **Part G**, perception-side.

### W.5 The minute of rows

First `tick_summary` after the start: 480 ticks in 60.008 s, `in_hz` 7.999,
`fresh_hz` 5.749, camera ok, **faults all zero** (dark 0, errors 0,
restart_requests 0, restart_suppressions 0, overruns 0). Tick total **p50
32.967 ms / p95 45.091 ms / max 78.006 ms** against Phase 4's 97 ms gate.
Stage p50s: fetch 15.889, decode 3.912, detect 5.275, identify 6.476, assign
0.076, update 0.300, objects 0.066, gist 0.002, room 0.286, faces_feed 0.262.

`state.room_now` at 20:53:14.183Z: `n_present` 1, `names ["Ryan"]`, status
known, attentive true, confidence 0.7356, bearing −4.39°, **pid `450ed9`** —
the canonical bank, where earlier the same day it drifted to `7e02e9` and then
`f1d0c1`.

Zero anonymous mints in the first four minutes, so `ls
~/bench-archive/perception/mints/ | wc -l` → **0**: the first crop is still
owed, and Ryan being in the room is not a clean test of the floors.

### W.6 The replays I ran asserted nothing, and it was my fault, not the code's

**Reported first as a regression and withdrawn.** The 20:51Z replays produced
`entity_writes 0`, `wakes 0`, `n_present` 0 at every state write and `identify`
p50 0.0 ms, and I read that as Parts B/C having broken presence. It was neither
Part B nor Part C. **I ran them under the bare workspace `.venv`**, which
carries no `cv2`, no `nvimgcodec` and no `tensorrt` on purpose
(`perception/pyproject.toml:27-66`: installing them here would put
`onnxruntime-gpu` over the CPU `onnxruntime` the live brain loads from the same
directory). `detect_faces.preprocess` therefore raised `ModuleNotFoundError: No
module named 'cv2'` on **every fresh frame**, `FaceStage.detect_stage` swallowed
it per tick by design, and the run produced a complete, green-looking report.

    grep -c "No module named 'cv2'" bench/35/gx10-1/35b-replay-*.log
    -> 1111 (one-person) and 2047 (enter-dwell-leave)

The evidence was inside the artefacts the whole time. The tick — live or
replayed — only ever runs under the overlay the unit carries
(`deploy/perception.service:187`), which the live process is running now:
`uv run --with nvidia-nvimgcodec-cu13==0.9.0.20 --with
opencv-python-headless==5.0.0.93 --with tensorrt==11.3.0.99 --with
cuda-python==13.4.1 perception-tick`. The four-way check settles it: **`beb80fd`,
the "good" commit, produces exactly the same zero under the bare venv today**,
and both commits produce a person under the overlay. The variable was never the
code.

**Re-run under the overlay at 21:05Z, and this is the record:**

| | ticks | entity_writes | dwell wake | verdicts |
|---|---|---|---|---|
| `34-c3-one-person` | 559 | 44 | `unknown:aa812c:dwell` at 20.001 s | **pass 4, fail 0**, n/e 1, cannot-assert 6 |
| `34-c3-enter-dwell-leave` | 999 | 41 | `unknown:976cc3:dwell` at 20.375 s | **pass 5, fail 0**, n/e 0, cannot-assert 6 |

R1, R2, R3, R4 and R5 all pass on the second sequence. **R3's failure at tick
157 — published `n_present` 1 against a roster of 2 — is fixed**, which is what
Part B.3 said and what the bare-venv run could not have shown either way. R2 and
R4 pass on real data for the first time since Part B corrected the dead key they
were reading. **Part E is not blocked.**

### W.7 The guard, because the failure was silent and green

A replay whose detector threw on 100 % of frames exited **0** with **zero
`fail` verdicts**: R1/R4/R5 read "not-exercised" and **R3 passed vacuously on an
all-zero roster** ("all 559 ticks … equal the roster's"). `FaceStage.counters()`
reported only successes, so a totally-failed run and an empty room were the same
five numbers. That is CLAUDE.md's own fault — a check never seen to fail — and
it cost this task most of an evening.

`FaceStage` now counts `detect_errors` and keeps the last error's words, and
`_replay` refuses: if any frame was fresh and the detector ran on none of them,
the run logs the cause **and the exact overlay command** and returns **2**,
writing no report. Seen to fail, at 21:06:35Z:

    exit=2
    ERROR perception.tick: perception replay: the detector ran on 0 of 370 fresh
    frames (last error: ModuleNotFoundError: No module named 'cv2'). A replay
    whose detector never ran asserts nothing. Run it under the overlay the unit
    runs with (deploy/perception.service:187): uv run --with ...
    report written? no

and passing, under the overlay, in the table above. The four `35b-*` artefacts
in `bench/35/gx10-1/` are the re-run ones; the versions that recorded the
detector-less run are superseded and were never cited for anything but this
paragraph.

---

## The reverse channel's object look, read after the window

Asked for by the planning session after the Pi read showed `object_bearing`
with **21 pulls, 0 found, 21 not_found**, last at 07:40:23Z with `last_ref
"ryan"`: is the Pi asking the object route for a person, or is the label lookup
wrong on our side? It is the first, and the route is not at fault.

### The route answers today

Called on localhost, bearer on stdin, at the contract's path
(`/api/perception/object_bearing`, **no** `/attention` prefix):

    ref=shelf     found true,  azimuth_deg 19.9, n_matches 23, obj:shelf:1,   age 1.67 s
    ref=bottle    found true,  azimuth_deg 46.4, n_matches 14, obj:bottle:31, age 0.573 s
    ref=armchair  found true,  azimuth_deg 40.3, n_matches 12, bearing_conf 0.981
    ref=ryan      found false, "no located object of that class"
    ref=Ryan      found false, class normalised to "ryan", same answer

`SELECT label, COUNT(*), MAX(updated_at) FROM entities WHERE kind='object'
GROUP BY 1` → shelf 58 rows, last updated 2026-09-13T21:02:28.687Z; 623 object
rows across 26 labels. The 33 `shelf` asks that read `not_found` were
01:15:45Z–01:47:48Z under the **previous** brain process — `pull_counters` is
process-lifetime and this process's `since` is 06:00:36.941Z — before the
object table had rows for it.

### Every ask this process has seen was for a person

    SELECT DISTINCT json_extract(json,'$.routes.object_bearing.last_ref'),
           COUNT(*) FROM ledger WHERE source='console'
     AND json_extract(json,'$.event')='pull_counters'
     AND ts>='2026-09-13T00:00:00Z' GROUP BY 1
    -> ryan 829 rows, shelf 33, null 5

and the model is why:

    SELECT substr(text, instr(text,'[LOOK:'), 24), COUNT(*) FROM turns
     WHERE role='assistant' AND text LIKE '%[LOOK:%'
     AND ts>='2026-09-13T00:00:00Z' GROUP BY 1 ORDER BY 2 DESC
    -> the top twelve are all [LOOK:ryan]; one [LOOK:shelf]

    SELECT COUNT(*) FROM turns WHERE role='assistant' AND text LIKE '%[LOOK:%'
    -> 491 over the store's life

**The robot's commonest use of the tag, by a wide margin, is to look at the
person it is speaking to, and the reverse channel has answered "no located
object of that class" every time.**

**Corrected the same evening, before Part H landed.** I first wrote "the head
has never once turned toward Ryan because it was asked to", and that is **wrong**.
`core_tools._handle_look` on the Pi tries the object route first and, on
`found: false`, **falls through** to the wide-attention selector
(`_TRACK_ID_RE.fullmatch(target)` → `selector.request_track_id`, else
`selector.request_label(target)`, `core_tools.py:344-365`) — and that client is
live and busy: `faces.json` reads **142,262 pulls, 141,343 found** since
06:00:36.941Z. So `[LOOK:ryan]` today almost certainly *does* turn the head,
closed-loop off the faces feed, by the fall-through. The 21 `not_found`s were the
route declining and the Pi doing the right thing anyway. **The true fault is
narrower: the reverse channel has never answered for a person** — and the
consequence is the opposite of what I assumed, because an answer would *stop*
the fall-through. See Part H.

### It is ours

`prompts/AGENTS.md`'s object-look was repointed at the live roster, and the
live roster is mostly one person, so the prompt invites exactly what the route
refuses. `state.room_now`'s roster already carries `bearing_rad`,
`bearing_deg`, `identity`, `key`, `pid` and `last_seen_age_s`, and `room_now`
is already one of this route's two inputs by the contract — so the route can
answer for a person in the same shape, with `class` the identity,
`object_id`/`instance_id` the key and pid, and `last_bearing_age_s` from
`last_seen_age_s`. The Pi's parser then needs no change and its 60° envelope
applies unaltered. Proposed as **Part H**, console-side, to land on Part F's
brain restart.

### One thing recorded rather than fixed

All three object answers came back with **`ambiguous: true`** and `n_matches`
23, 14 and 12. Twenty-three `shelf` instances is the object table doing what
the person table was doing before tonight's repair — many rows for one thing —
and a `[LOOK:shelf]` that now resolves resolves to the most salient of
twenty-three. Not Part H's; a later slice's.

---

## Part G: the robot stops asking Ryan who he is

Ryan's word on the other half of this part, relayed 2026-09-13 about 21:10Z:
*"I don't really care if a restart breaks it, that's an exceptional
circumstance."* **G.1 — seeding `identity_last_seen` at load — is dropped**, and
task 33's gate (c) is relaxed with it. The gallery half of G.1 had been started
when that word arrived and was **reverted cleanly**; nothing of it remains in
the tree, and no convenience version of it is claimed here. The *"`away_s` null
is never an arrival"* clause is **not implemented**: `people.py:746` still
writes `"away_s": None if last is None else …`. Recorded as untested and
unbuilt rather than quietly dropped.

**G.2 stays, because it is not a restart bug.** A restart is an exceptional
circumstance; a re-mint is an ordinary Tuesday.

### G.1 The measurement that made G.2 the whole part

Correlating each dwell wake against the last `person.identity_resolved` for the
same pid before it:

    SELECT w.ts, json_extract(w.json,'$.kind'),
      (SELECT max(r.ts) FROM ledger r WHERE r.source='perception'
        AND json_extract(r.json,'$.event')='person.identity_resolved'
        AND json_extract(r.json,'$.pid')=json_extract(w.json,'$.pid')
        AND r.ts < w.ts) AS named_before
    FROM ledger w WHERE w.source='perception'
      AND json_extract(w.json,'$.event')='wake'
      AND json_extract(w.json,'$.kind') LIKE 'unknown:%:dwell'
      AND w.ts >= '2026-09-13' ORDER BY w.ts;

**Six of today's eighteen dwell wakes fired for a pid that had already been
resolved to a name**, each about eighteen seconds after the resolve:

    450ed9  00:09:26  (named 00:09:09)     7e02e9  16:45:24  (16:45:06)
    450ed9  02:30:45  (02:30:27)           7e02e9  20:20:11  (20:19:53)
    d7c99f  05:26:12  (05:25:54)           450ed9  20:52:40  (20:52:22)

and the only identity in the day's resolutions is `Ryan`. **With Part F's
transport the robot would have asked Ryan who he is six times today**, not once
after a restart. The re-mint spread behind it:
`450ed9` 24, `7e02e9` 16, `d7c99f` 1, `bc079e` 1, `016727` 1.

### G.2 The gate, and why the caller is the only honest source

`AnonLedger.due_wakes(now, *, labelled_pids=())` skips a token in
`labelled_pids`, counts it in the new `wakes_withheld_labelled`, and
**deliberately does not set `wake_fired`** — the pid is not owed an unknown
greeting that has been used up, it is owed none at all; if the label is later
withdrawn the dwell rule applies again from the same visit, which is the
conservative answer. `PersonsStage.update_stage` builds the set from
`{track.pid for track in self.tracker.live() if track.pid and track.label and
track.status == STATUS_KNOWN}`.

Three places know a pid belongs to a name and two are stale by construction:

* `Gallery.pid_for(label)` is the **store's** answer (`entities.face_person_id`),
  loaded once and refreshed on the 60 s consolidate pass. It names the
  **canonical** pid — precisely what a re-mint is not — so it would have caught
  the restart row and **missed every drift**.
* the `entities` row is written by `RoomStage` in the **publish** stage, one
  stage after `update`. Inside the tick the wake is decided, it is last tick's
  answer at best.
* the **caller** ran `tracker.update` at step 1 and `_merge_resolved_pids` at
  step 2b of this same tick, and nothing writes a track's `pid`, `label` or
  `status` between there and the wake at step 4. It cannot go stale inside a
  tick — it **is** this tick. Its domain is right too: `_live_tokens` is rebuilt
  every `assign_tick` from this tick's observations, so there is no pid
  `due_wakes` can be asked about that the caller cannot answer for.

### G.3 Seen to fail, twice, in both directions

`tests/rules/test_perception_named_dwell_wake.py`, 5 tests, offline.

* **gate disabled** (`if False and token in labelled`): **4 failed, 1 passed** —
  `AssertionError: the robot would ask Ryan who he is: ['unknown:5637e2:dwell']`.
  The one that passes is the unnamed control, which must pass either way.
* **gate blanket** (`if True`): **3 failed, including the control** —
  `assert [] == ['unknown:5858a5:dwell']`.

So neither a dead gate nor an over-eager one can pass this file, which is the
point of the second run and the reason the control exists. The stage-level tests
carry a guard on the guard (`assert dwell_s >= ANON_WAKE_DWELL_S`, status and
label asserted off the real vote) so they cannot pass on a wake that was never
due. 298 passed, 1 skipped across the fifteen perception test files.

### G.4 `wake_fired` is persisted and restored — and this restart re-armed one anyway

It **is** persisted per pid in `state.perception.persons` and restored by
`LedgerStore._person_from` (`persons_store.py:460`), so a restart does not
re-arm the room in general. But the window's `tick_started` records
`persons_store.load.wake_fired: 0` of 1 restored, with
`persons_without_state: 1`. From the pre-repair archive, the fifteen pids in the
state list do **not** include `450ed9` — Ryan's live pid at the stop was
`f1d0c1` — and the repair made `450ed9` canonical. `450ed9` had a bank in
`face_prototypes` and no entry in the state list, so the loader took its
documented conservative branch and re-armed the dwell wake.

**The general rule, recorded and not fixed: any pid whose bank is in
`face_prototypes` while its pid is absent from `state.perception.persons` comes
back re-armed — which is exactly what a merge or a repair that changes the
canonical pid produces.** G.2's gate covers the case that matters (the pid is
labelled) regardless of `wake_fired`, so this is masked rather than closed.
Watch `persons_without_state` on the next start.

### G.5 Two things in the brief that were wrong

1. **G.1's premise about where the last-seen lives.** The persisted anonymous
   ledger carries last-seen **per pid** and never learns a name (rules 5:
   perception proposes the face and never names it), so it cannot seed
   `identity_last_seen`. The per-identity last-seen that does exist is
   `entities.last_seen` on the `id:<name>` row, written by `room.py:806` on
   every publish — and `gallery.load_gallery` already queries exactly those rows
   and discards the column. Whoever picks G.1 up needs about fifteen lines, no
   new query and no new persisted field.
2. **The threshold named in G.1.** The brief says an arrival needs an absence
   past `IDENTITY_LINGER_S` (600 s). The carried rule (rules 7,
   `people.py:155`) is `REGREET_AFTER_SECONDS` **300**; `IDENTITY_LINGER_S` is
   the tri-state horizon. Moot now that G.1 is dropped, but it would have been
   a silent rule change.

### G.6 The landing, and the counter nobody can see

    21:13:52.759Z  window open, commit ba7888f, `git status --porcelain perception/` 0
    21:13:54.906Z  tick_started, PID 43402
    21:13:59.108Z  active

Six seconds of blindness, against the earlier window's 2 min 46.6 s: a restart
that carries no repair and no replay costs almost nothing.

**The repair survives a second restart, which is the claim Part C.3 made and
task 34's merge failed.** `gallery` reads people 1, vectors 12, queried true
again, and `persons_store.load` reads persons 1, prototypes 12, rows 44,
`retired_banks_skipped` 4.

**And G.4's re-arm is gone by itself**: `persons_without_state` **0** (was 1)
and `wake_fired` **1** restored (was 0), because `450ed9` acquired a state entry
during the previous instance's life. The defect is exactly as G.4 describes it —
a pid whose bank exists while its state entry does not — and it heals on the
next save. That is why it needs the Part C addendum rather than a rule here: it
recurs on every merge that moves the canonical pid, and heals silently, so it
will be rediscovered rather than remembered.

**The counter is not observable live, and the agent's watch item was wrong about
where it lands.** `AnonLedger.describe()` carries `wakes_withheld_labelled`, and
`PersonsStage.describe()` carries the ledger — but the only caller is
`tick.py:1293`, inside `_replay`, so it reaches the **replay report only**.
`SELECT COUNT(*) FROM ledger WHERE source='perception' AND json LIKE
'%wakes_withheld_labelled%'` → **0**. So the gate has no live visibility at all,
which is the one thing the counter was added for. It should be published in
`tick_summary` alongside the other stage counters, and that rides the Part C
addendum's restart.

**What is observable, and what it says so far.** `SELECT ... FROM ledger w WHERE
event='wake' AND kind LIKE 'unknown:%:dwell' AND w.ts>='2026-09-13T21:13:54Z'`
→ **no rows**, so nothing to fail yet; the gate bites only on a re-mint, and
Ryan came back on `450ed9` with `wake_fired` restored true, which would have
suppressed the wake anyway. **The live seen-to-work is still owed** and arrives
with his next drift.

The first row after the restart is Part A's path rather than Part C's, for the
first time:

    21:13:57.070Z  person.enter  key **id:Ryan**, identity Ryan, pid 450ed9
    21:13:57.071Z  wake  kind "arrival:Ryan", away_s null

Born named rather than migrating, because the gallery was loaded before the
first sighting — so `_maybe_enter` fired it. `away_s` is null again, which is
G.1 dropped on Ryan's word and is recorded here rather than presented as passing.

---

## Part F: the brain's consumer, unwedged — and the wake row becomes the trigger

### F.0 The two numbers that are the whole case for F.5

    grep -c "job mind_presence success" ~/.local/state/hexapod/log/brain.log   -> 15403
    awk '/^2026-09-12 19:20:22/,0' brain.log | grep -c "job mind_presence success" -> 9302
    grep -c "brain.mind_loop.presence" brain.log                               ->     1

**9,302 successes since the wedge, and one line from the module in the whole
log**, dated 2026-09-12 19:15:00. A job that reports success while consuming
nothing is invisible, and that is what cost twenty-five hours.

### F.1 The cursor

`read_undelivered` now returns a `Batch` (`presence.py:371`) carrying `wakes`,
`scanned` (rows the query returned, **whatever they turn out to be** — a row this
consumer will never own is exactly the row the cursor must get past) and
`high_id`. A failed read returns an empty batch: nothing scanned, so nothing may
move.

`loop.py:738-751` saves the cursor at `batch.high_id` when nothing parsed **and
rows were read**; a batch that read **no** rows leaves it alone, because
`high_id` is 0 there and 0 would rewind the consumer to the start of the ledger.
`loop.py:764,805` adds `stopped_early`, so when the loop decided every row it
scanned the cursor also passes the **unowned tail** — without it a wake followed
by 50 quiet rows is the same wedge in miniature on the next tick.

### F.2 The subject change: the wake row is the trigger

`WAKES` named two event types (`person.enter`, `person.identity_resolved`); it
now names **the wake row** (`presence.py:113`), and `presence.py:340` refuses to
speak for anything else. Room-event rows are still parsed, recorded and consumed
— so they cannot hold the cursor — and can never speak.

So perception's own rules (the 600 s linger, the 300 s re-greet, one dwell wake
per pid, and Part G's gate) are the sole arbiter of when the robot speaks about
presence, and the brain renders the wake's text. Raw enters and resolutions
become records. "Greet on every re-mint" becomes impossible **by construction**
rather than by a second suppression on the brain's side.

`vocabulary()` needed no change — it already accepted exactly `arrival:<name>`
(bounded by `NAME_RE`) and `unknown:<pid>:dwell` (bounded by `PID_RE`) and
refused everything else, and `parse` already accepted the wake shape. The change
was one constant and one gate expression.

**One behavioural regression is deliberate and is named**: a
`person.identity_resolved` row carrying a kind used to become a turn and must
not now. The old test is inverted into
`test_a_raw_identity_resolution_is_a_record_and_never_a_trigger`, with the
reason in its docstring.

### F.3 The chain from a return to speech, from the code, before the restart

1. `people._maybe_arrival_wake` (`people.py:743`) appends
   `{"kind": "arrival:<name>", "identity", "key": "id:<name>", "away_s"}`;
   `room.LedgerWakeSink.deliver` (`room.py:363-371`) writes it as
   `source='perception'`, `{"event": "wake", "delivered": false, …}`. The real
   row is id 46130 at 20:52:22.053Z.
2. `read_undelivered` queries `source='perception' and id > cursor order by id
   limit 50`; `parse` requires `event == "wake"`, falsy `delivered`, a `kind`,
   and the event in `WAKES`; `vocabulary` maps it to `_arrival(name, away_s)`.
3. The text is `"[camera-presence] Ryan just arrived."` — the "it has been about
   N minutes" clause only when `away_s >= 60`, and **`away_s` is null on the
   live row**, so no clause. The directive is "Greet Ryan the way you would
   greet someone you know walking back in: one short line, in your own voice. If
   you have nothing warm to say, say nothing."
4. `turn_for` builds `Turn(trigger="presence", client_msg_id="presence:46130")`
   at priority **30** from `states.PRIORITY` — below voice and the inner voice,
   above proactive and ritual. Never `chat.send`.
5. The gate stack runs in `MODE_SHADOW` (`BRAIN_GATE_*` unset), so a verdict is
   recorded and the turn admitted; `presence.record` writes `wake_delivered`
   with `wake_id` and `run_id`, and the cursor advances.
6. **What suppresses a second greeting is perception's rule and only
   perception's**: `REGREET_AFTER_SECONDS` 300 against `identity_last_seen` as
   it stood before this tick. Brain-side there are four mechanical guards and
   none is a greeting rule — the cursor, `MAX_AGE_S` 120, one speaking wake per
   tick, and the speech hold. There is **no** dedupe on `client_msg_id`.

**Is `arrival:<name>` read by anything today? No.** `SELECT COUNT(*) FROM ledger
WHERE json_extract(json,'$.event')='wake_delivered' AND
json_extract(json,'$.wake_id')>=34131` → **0**. The first arrival wake ever
written has never been read.

**Would the brain greet on every re-mint? No.** The re-greet gate is keyed on
the identity **name**, not the pid or the entity key, and `identity_last_seen`
is re-stamped every tick the person is sighted, so a rekey finds an absence of
about 0.1 s against 300 s. The subject change makes it structural as well:
`person.identity_resolved` cannot speak at all, whatever it carries.

### F.4 Seen to fail first

Modules restored to HEAD, same test file: **7 failed, 25 passed**.

| test | at HEAD |
|---|---|
| fifty unowned rows do not wedge the consumer | `assert 0 == 50` |
| the first owned row after a quiet stretch is consumed | `assert 0 == 50` |
| the unowned tail of a consumed batch is passed too | `assert 1 == 6` |
| a raw identity resolution is a record and never a trigger | a `Turn` was built: "Ryan just arrived. It has been about 15 minutes…" |
| the job reports what it scanned and what it consumed | `KeyError: 'scanned'` |
| a disabled consumer reports and still does not move | `KeyError: 'scanned'` |
| a batch of zero rows does not move the cursor | `KeyError: 'scanned'` only — the rule itself held at HEAD |

The zero-row rule guards the **new** code rather than HEAD's, so it was run
against a mutation that must fail it (`if not batch.scanned:` → `if False:`):
`assert 0 == 1` — **the cursor rewound to the start of the ledger**. Mutation
reverted and both modules' sha256 verified back.

32 passed in the file; 311 passed, 5 skipped with the neighbouring brain files;
`ruff check` clean on all three.

### F.5 The brief's row count was wrong, and the right number changes the argument

"about 12,000 rows behind" is the count over **every** ledger source
(`SELECT COUNT(*) FROM ledger WHERE id > 34130` → 12,184).
`read_undelivered` filters `source='perception'`:
`... AND source='perception'` → **4,794** at 21:14Z. So a drain is ~4,800 rows at
50 per ten-second tick ≈ **16 minutes**, not forty, and 1,034 of them are owned
rows that would each append a `wake_delivered` row — itself a perception row the
consumer then scans — adding about twenty ticks.

But the row count was never the real argument. Of the backlog's 21 wake rows all
would be marked stale by `MAX_AGE_S` 120 — **and a wake minted *during* the
drain would be fresh by the time the cursor reached it, and would be spoken.**
That is why the cursor is set forward at landing rather than drained.

---

## Part E: the sequences as `make test`'s perception gate

`tests/replay/test_perception_gate.py`, two parametrised cases. It **runs** the
replay rather than reading a report somebody ran by hand — that is the whole
difference between this and `tests/rules/test_perception_floors.py`, which reads
the stored reports and is the fast half.

**The overlay is read out of `deploy/perception.service`'s `ExecStart` line, not
retyped**, so the gate and the deployed tick cannot drift. Retyping it is how
this gate would come to test a configuration nothing runs.

**A pid literal is never asserted.** `persons.py` mints with
`secrets.token_hex(3)`, so the same frames gave `4f0a43`, `c9ce67` and `2f6f43`
on three runs (Part A.4). The wake is asserted by its shape,
`unknown:[0-9a-f]{6}:dwell` with `dwell_s >= 20.0`.

What each case asserts: exit 0; a report exists; `ticks > 0`; **no check has
status `fail`** (`not-exercised` and `cannot-assert` are verdicts with reasons,
not failures); R3 by name, because a rule that stopped being emitted would
otherwise pass by absence; `room.counters.entity_writes > 0`; and at least one
wake. The last two are exactly what the 2026-09-13 detector-less runs did not do
while reporting zero failures.

**Skipped, not failed, where the recordings are absent** — they live under
`~/bench-archive/31/` on gx10-1 and are not in the repo (CLAUDE.md's 5 MB rule).
The skip names the path and the `--record` command.

**Seen to fail, at 21:18Z**, by the one mutation that matters — `_overlay()`
returning `[]`, which is precisely the mistake of a few hours earlier:

    FAILED …[34-c3-one-person-370]        assert 2 == 0
    FAILED …[34-c3-enter-dwell-leave-682] assert 2 == 0

The 2 is `_replay`'s own guard (W.7) refusing to write a report. So the guard
and the gate catch the same fault from both sides, and the gate's failure
message carries the guard's words, which name the overlay. Mutation reverted;
`grep -c SEEN-TO-FAIL` → 0. Raw at `bench/35/gx10-1/35e-gate-seen-to-fail.log`.

Passing, unmutated: **2 passed**. The `slow` marker is registered in
`pyproject.toml` with what it costs and why it runs in `make test` anyway.

### W.8 The retired row is still being written to

Watched after Part G's restart and **not caused by it** — the pattern starts at
20:52:21.067Z, before G landed. `SELECT ts FROM ledger WHERE
json_extract(json,'$.event')='person.enter' AND
json_extract(json,'$.key')='anon:450ed9'` → **eight rows between 20:52:21.067Z
and 21:20:18.185Z** (the first draft of this line wrote `WHERE event=…`;
`ledger` has no `event` column — corrected from task 36 Part D), and `SELECT key, label,
face_person_id, merged_into, last_seen FROM entities WHERE kind='person' AND
(key LIKE '%450ed9%' OR face_person_id='450ed9')`:

    anon:450ed9        face_person_id 450ed9  merged_into id:Ryan  last_seen 21:20:18.184Z
    id:Ryan     Ryan   face_person_id 450ed9                        last_seen 21:21:13.452Z

So the repair retired `anon:450ed9` into `id:Ryan` — and **perception goes on
writing `person.enter` and `last_seen` to the retired row**, because a track is
born at the anonymous key and migrates, and nothing on the write path asks
whether the row it is about to touch has a `merged_into`. The tombstone is a
tombstone to the *reader* (`persons_store.load` skips it, `retired_banks_skipped`
4) and invisible to the writer.

It does no harm tonight — Part F's subject change means only a `wake` row can
speak, and `id:Ryan` is what `room_now` publishes — but it means "one row per
person, kept" (Part C.3) is kept on the read side only, and the `entities` table
will go on accumulating `last_seen` traffic on rows that are supposed to be
closed. Recorded for the next slice beside the object table's duplicates.

---

## Part H: the reverse channel can answer for a person, and ships switched off

### H.0 Why it ships off, which is the whole point of this part

The finding that prompted H was real — the reverse channel has **never** answered
for a person, against 491 `[LOOK:]` turns whose tags are overwhelmingly
`[LOOK:ryan]` — but **my reading of its consequence was backwards**, and building
H is what showed it. `core_tools._handle_look` on the Pi tries the object route
first and, on `found: false`, **falls through** to the wide-attention selector
(`core_tools.py:344-365`). That client is live and busy: `faces.json` reads
142,262 pulls, 141,343 found since 06:00:36.941Z. So today `[LOOK:ryan]` arms
the tracker that holds his face — **and an answer from us would stop it**,
replacing a closed loop with one open-loop `look_yaw_with_hold(yaw, turn 0.5,
hold 2.5)`: three seconds, no lock, no re-acquire.

The Pi's own parser says so, run in both states against our served document with
no restart involved (task 34 Part A's ephemeral-port trick; `core_tools.py`
fetched read-only, sha256 `ea4e2c36…`, byte-identical to the repo copy):

    persons off: ryan / Ryan / 450ed9 -> found false, _try_object_look None,
                 0 turns, falls_through_to_the_person_selector TRUE
                 shelf -> found true, 1 turn, no `kind`
    persons on:  ryan / Ryan / 450ed9 -> found true, kind person,
                 look_yaw_with_hold(45.6, 0.5, 2.5), falls_through FALSE

So the right fix is **Pi-side** — a `kind: "person"` answer should arm the
selector rather than command a yaw — and that is Pi-side item 14, for Phase 5's
motion slice. This part builds the answer and leaves it dark until then.

### H.1 The flag

`PERCEPTION_OBJECT_BEARING_PERSONS`, **default false**, read once at import into
`perception_views.OBJECT_BEARING_PERSONS` (`:1085`), vocabulary
`1|true|yes|on` case-insensitive, resolvable per call (`persons: bool | None`)
so a test holds either state without an environment.

**It goes in `~/.config/hexapod/brain.env`, never `perception.env`** — the brain
reads it, and the `PERCEPTION_` prefix names the *domain*, not the process. That
is written into the constant and the contract row because it is the silent
mistake: `perception.env` carries nineteen other `PERCEPTION_*` vars and the
brain never reads it. Verified off on this box:
`grep PERCEPTION_OBJECT_BEARING_PERSONS ~/.config/hexapod/*.env` → no match, and
`python -c "import brain.console.perception_views as pv; print(pv.OBJECT_BEARING_PERSONS)"`
→ **False**.

### H.2 Off means task 34's bytes, for every ref

`kind` is added only when the branch is armed — object refs included. A field
that appeared in one state and not the other is exactly the parser surprise the
flag exists to prevent. Against the live store, and against the live process on
18792 with the bearer on stdin:

    tree (flag off, ref=ryan): {"class":"ryan","found":false,"frame":"head_camera",
                                "missing":[],"reason":"no located object of that class","ref":"ryan"}
    live process (ref=ryan):   the same document
    identical: True

Armed, same store, roster `{id:Ryan, pid 450ed9, bearing_rad -0.7951,
persistence 1.0}`: `found true, kind person, class Ryan, n_matches 1, ambiguous
false, bearing_conf 1.0, azimuth_deg -45.6, yaw_deg 45.6, object_id id:Ryan,
instance_id 450ed9, last_bearing_age_s 0.0` — and `ref=450ed9` identical, as the
brief's pid clause requires.

### H.3 The design decisions, each with its reason

* **Object first, roster second, strictly additive.** Every ref that resolves
  today keeps its answer, so H can only turn a `found: false` into a
  `found: true` and can never regress a `[LOOK:<object>]` the head follows. A
  person named after a COCO class resolves to the furniture; `kind` says which
  branch answered and the cost is in the contract rather than left to be found.
* **`state.room_now.roster[]` only; `entities.yaw` is deliberately not a
  fallback.** A stale yaw turns the head where somebody used to be, and any
  `found: true` stops the fall-through — so a stale answer is worse than none.
* **`bearing_conf` is the roster's `persistence`, not the face-match
  `confidence`.** The object path's `bearing_conf` is persistence too
  (`perception/objects.py:433`); a face score is a detection floor and belongs
  to its own instrument.
* **The detector alias table is not applied to the person fold.** `_normalise_token`
  is the case-and-punctuation half only: folding "water bottle" to `bottle` is a
  fact about the detector's vocabulary and has no business renaming people.

### H.4 Seen to fail, twelve mutations

Two new tests for the flag, and the six from the first round re-run under it.
The pair that matters:

* **m7** default flipped on → `assert pv.OBJECT_BEARING_PERSONS is False` fails,
  and `…task_34s_document_exactly` fails on `assert 'kind' not in body`.
* **m7b** constant left false but the branch forced on — **the
  value-and-behaviour disagreement a value-only assertion would miss** →
  `{'found': True, 'class': 'Ryan', …} != {'found': False, 'class': 'ryan', …}`.

and the rest: **m8** `kind` served unconditionally; **m9** `kind` never served
(`KeyError`); **m10** the per-call override dropped; **m11** the flag's accepted
vocabulary extended with `"maybe"` (the only source mutation, since the test
reloads the module — file restored, sha256 identical before and after); **m12**
the four asserted contract sentences run against `git show HEAD:` and absent
there, present in the tree; **m1** Part H removed, failing twelve on-state
tests; **m2** person-first (`assert 'person' == 'object'`); **m3** the alias
table applied to the person fold; **m4** a bearing-less roster row answered at
0.0; **m5** a miss answered 404 instead of 200; **m6** a missing `?ref=`
answered 422 instead of 400.

**169 passed** across the two contract files, verified here and not taken from
the report; `import brain.app` ok.

### H.5 What is still not true

The live process (PID 3559007) predates all of this and answers `found: false`
for a person because the route has no person branch at all — not because the
flag is off. After tonight's restart it answers `found: false` because the flag
is off, which is the same document for the same reason as far as the Pi can
tell. **Nothing about `[LOOK:ryan]` changes tonight**, and that is the intended
outcome.

---

## The brain window, 2026-09-13 21:34–21:35Z

Announced first. Tree at `42b5924`, `git status --porcelain` **0 entries**; full
suite on that tree **3,880 passed, 11 skipped, 1 xfailed in 127.39 s**; the
secrets value-gate over all nine commits matched only URLs and paths already in
the repo. Session quiet since 21:00:53.314Z.

    21:34:19.097Z  stop brain (was PID 3559007)
    21:34:49.191Z  stopped -- SIGKILL after a 30 s SIGTERM timeout, see below
    21:35:06.712Z  cursor set forward, unit stopped, no second writer
    21:35:12.446Z  start brain, commit 42b5924
    21:35:24.521Z  active, PID 90913
    21:36:13.452Z  cursor advancing on its own; a minute of rows read

**Deaf and mute for 65 s.**

### The brain does not stop cleanly, and this is the first time we have stopped it by its unit

    brain.service: State 'stop-sigterm' timed out. Killing.
    Killing process 3559007 (uv) with signal SIGKILL
    Killing process 3559014 (brain) with signal SIGKILL
    Killing process 3688230 (python3) with signal SIGKILL
    Main process exited, code=killed, status=9/KILL
    Failed with result 'timeout'

Thirty seconds of SIGTERM ignored, then SIGKILL on all three processes, and the
unit's final state is `failed` rather than `inactive`. Nothing was lost — SQLite
is crash-safe and the store opened clean — but **a service that can only be
stopped by being killed has no shutdown path**, and every future restart is an
unclean one. Recorded here; not fixed tonight, and it belongs in a slice of its
own rather than in the middle of a landing.

### F: the cursor was set forward, and then it moved by itself

    before: {"at": "2026-09-12T19:20:22.925Z", "last_id": 34130, "enabled": true, "consumed": 184}
    newest perception id: 46524
    after:  {"at": "2026-09-13T21:35:06.712Z", "last_id": 46524, ...,
             "set_forward_from": 34130, "set_forward_at": "2026-09-13T21:35:06.712Z"}

and then, unattended:

    21:36:03,456 INFO brain.mind_loop: presence: scanned 1 perception row(s) past id 46524,
                 none of them this consumer's; cursor advanced to 46533 (task 35 Part F.1)
    21:36:13,452 INFO brain.mind_loop: presence: scanned 1 perception row(s) past id 46533,
                 none of them this consumer's; cursor advanced to 46534 (task 35 Part F.1)

with `"scanned": 2` now carried on the cursor row itself. **The wedge is
broken**: twenty-five hours parked at 34130, and the consumer is walking again
past rows it does not own — which is the exact case that held it. The `scanned`
field on the state row is the better half of F.5: a log line ages out, and the
cursor row is read by anyone asking what the consumer is doing.

### H is dark on the live process, as intended

    LIVE ref=ryan   -> {"found":false,"ref":"ryan","class":"ryan",
                        "reason":"no located object of that class","frame":"head_camera","missing":[]}
    LIVE ref=450ed9 -> the same shape
    LIVE ref=shelf  -> {"found":true,"ambiguous":true,"n_matches":23,"obj:shelf:46",...}

**No `kind` field on any of them**, person or object — task 34's document
exactly. `[LOOK:ryan]` still falls through to the wide-attention selector and
still arms the tracker. Nothing about it changed tonight, which was the point.

### Nothing spoke, and that is correct

`SELECT ts, run_id, state FROM runs WHERE ts>='2026-09-13T21:35:12Z'` → **no
rows**. `SELECT COUNT(*), MAX(ts) FROM ledger WHERE event='wake_delivered'` →
184, last 2026-09-12T19:20:22.930Z, still the wedge's own last write.
`SELECT ... WHERE event='wake' AND ts>='2026-09-13T21:35:12Z'` → **no rows**:
Ryan has not left and returned past the thresholds since the restart, so there
has been nothing to deliver.

### What is now live, and what is still owed

**Live for the first time**: perception's wake rows are a transport to speech.
The next `arrival:<name>` after a real absence past `REGREET_AFTER_SECONDS` 300
becomes a `presence` turn at priority 30 and the robot speaks — **task 32 D.2's
gate, and Ryan's to judge**.

**Still owed, and neither can be staged**: that first greeting by name on his
return, and **Part G's live seen-to-work**, which bites only on a re-mint — since
G landed he has come back on `450ed9` with `wake_fired` restored true, which
would have suppressed the dwell wake anyway. If a dwell wake follows a pid that
was already resolved to a name, G has failed, and it will be said here with the
row.

### The subject change, proven live twelve minutes later

By 21:47Z the consumer had not only advanced but **consumed**: `consumed` 184 →
**188**, `scanned` 23, cursor at 46618 — and the four rows it decided are the
whole argument for Part F.2 in four lines:

    21:43:53.513Z  wake_delivered  wake_id 46589  wake_event person.enter
                   kind ""  spoke false  why "person.enter does not wake"  run_id null
    21:44:23.518Z  ... 46595 ... the same
    21:46:03.575Z  ... 46613 ... the same
    21:47:03.584Z  ... 46617 ... the same

These are the first `wake_delivered` rows since 2026-09-12T19:20:22.930Z, and
they are **W.8's own churn**: the repeated `person.enter` on the retired
`anon:450ed9` row. Under the old `WAKES` set every one of them was a candidate
trigger for a greeting. Now each is **recorded and refused by name**, `run_id`
null, and `SELECT COUNT(*) FROM runs WHERE ts>='2026-09-13T21:41:00Z'` → **0**.

The consumer is walking, deciding, writing down what it decided, and speaking
for nothing but a wake row. That is Part F whole: F.1 advancing, F.2 refusing,
F.5 leaving a record — and none of it needed a person to do anything.

### The composite key's first unprompted live binding

Noted from the same window that contaminated A.3's run 8, and left alone:

    21:40:24.827Z  gateway speaker_bound  session reachy, speaker_1, outcome bound,
                   pid 450ed9, name Ryan, confidence 0.991, faces 1,
                   snapshot_age_s 0.0137, reason null

and the row it wrote, `speaker_bindings` id 30:

    key 4af57035:3738:speaker_1   name Ryan   face_id 450ed9
    confidence 0.991   bound_by face   seq_floor 3738

**`<epoch>:<turn_seq>:<speaker_N>`, bound by face, to the canonical pid** — the
key task 34 Part D settled and the pid the repair made canonical four hours
earlier, on a turn nobody staged. `snapshot_age_s` 0.0137 says the room model
was thirteen milliseconds old when the binder asked it. 30 rows in the table,
the previous one at 21:00:44.760Z under a different epoch. Recorded here because
it is the first one seen unprompted since the composite key landed; it is task
34's to account for, not this slice's.
## The arrival-wake latency distribution, from existing rows only — gx10-1, 2026-09-25 17:2xZ

Written 2026-09-25 17:2xZ (`date -u`, this box). **No bench, no probe, nothing
live. No source file changed, nothing restarted or signalled, no commit, no
`git add`.** Store opened `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`
with `uri=True` throughout. Scripts:
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/arrival/`
(`explore.py` `marks.py` `chain.py` `chain2.py` `chain3.py` `outliers.py`
`final.py` `checks.py` `checks2.py` `pid.py` `pid2.py` `tail.py` `hold.py`
`backlog.py` `live.py` `report.py`, 192 KB with its outputs; `final_rows.json` is the derived
table every number below is read from).

**Privacy.** No `turns.text`, no `partial`, no `tts_trace` clause text, no scene
text, no `SELECT *` and no `SELECT json` on a text-bearing source is in this
file. Columns and JSON keys are selected by name. Person keys in this store are
`id:<name>` / `anon:<pid>` / `tr:<n>`; every one printed here is rendered
`id:<name>` and the wake kind is rendered `arrival:<name>`.

**Population, stated before anything is counted.** Every `wake_delivered` row
that carries a `run_id` for an arrival wake resolves to **`session_id='reachy'`,
72 of 72**; the 66 of those that reached `turn_marks` also read `reachy`, 66 of
66. There is no `reachy-iv` and no `bench-*` run anywhere in this population, so
nothing was pooled and nothing had to be dropped for it.

```sql
SELECT session_id, COUNT(DISTINCT run_id) FROM runs WHERE run_id IN (
  SELECT json_extract(d.json,'$.run_id') FROM ledger d
   WHERE d.source='perception' AND json_extract(d.json,'$.event')='wake_delivered'
     AND json_extract(d.json,'$.run_id') IS NOT NULL
     AND json_extract(d.json,'$.wake_id') IN (
       SELECT id FROM ledger WHERE source='perception'
         AND json_extract(json,'$.event')='wake'
         AND json_extract(json,'$.kind') LIKE 'arrival:%'))
GROUP BY session_id;
-- ('reachy', 72)
```

### The reference row reproduces exactly

gx10-1's own reading of 2026-09-25, given to this task as the check on the
pipeline, before any of the numbers below were computed:

| | measured here | given |
|---|---|---|
| wake minted | `2026-09-25T16:39:58.426Z` | 16:39:58.426Z |
| `wake_delivered` | `2026-09-25T16:40:03.169Z` | 16:40:03.169Z |
| mint → delivered | **4.743 s** | 4.74 s |
| `away_s` | 29,166.872 | 29,166.872 |
| `spoke` / `admission` / `run_id` | 1 / `run_now` / `r76f2e75a210d` | same |

and the legs this pipeline adds to it: `person.enter` 16:39:54.945Z → mint
**3.481 s**; delivered → `attach` 16:40:04.946Z **1.777 s**; attach → first
clause 16:40:05.322Z; → first audio out 16:40:05.937Z (**delivered → audio
2.768 s**); → first sound heard in the room 16:40:05.999Z (**62 ms**).
End to end, enter → heard: **11.055 s**.

### The window: there is none, and the control says so

Every count below is **all-time over the whole store**, so none of the four `ts`
traps is in play; the all-time control is carried anyway.

```sql
SELECT COUNT(*) FROM ledger;                                   -- 647,159
SELECT COUNT(*) FROM ledger WHERE source='perception'
  AND json_extract(json,'$.event')='wake'
  AND json_extract(json,'$.kind') LIKE 'arrival:%';            -- 80
```

**80 arrival wakes exist in this store**, 2026-09-13T20:52:22.053Z →
2026-09-25T16:39:58.426Z, 3 to 12 a day. The event-name census was read before
any filter (`SELECT json_extract(json,'$.event'), COUNT(*) … GROUP BY 1` over
`source='perception'`): `person.enter` 2,004, `person.leave` 930,
`person.identity_resolved` 424, `person.reappear` 351, `wake` 167,
`wake_delivered` 3,757. There is no `person.arrive`.

**`delivered=0` on all 167 wake rows** (`why_not="no wake transport for a second
process"`) is the designed record, `perception/room.py:454`, and is not written
up here as a fault. The brain's own consumer, `brain/mind_loop/presence.py`, is
the delivery path, and it is the one measured.

### The four legs, defined

| leg | from | to | how it is found |
|---|---|---|---|
| **A** | `person.enter` / `person.reappear` | wake minted | the visit's first enter/reappear row for the **same `pid`** since that pid's last `person.leave`, to the `wake` row's `ts` |
| **B** | wake minted | `wake_delivered` | `wake_delivered` row's `ts`, joined `json_extract(json,'$.wake_id') = <wake row id>` |
| **C** | `wake_delivered` | first audio **out of the brain** | `turn_marks` for the delivery's `run_id`: `anchor_ts + chain.attach_to_first_audio_ms` |
| **D** | first audio out | **first sound in the room** | `chain.first_audio_to_first_heard_ms`, the body's playback stamp (task 44) |

A is joined on `pid` and not on `key`, because the key migrates
`tr:<n>` → `anon:<pid>` → `id:<name>` within one visit; a first attempt joined on
`key` and followed `was_key`, and read a p50 of **510,758 s** — the same person's
enter from six days earlier. The `pid` join reads p50 **1.31 s**. Recorded
because the wrong join produced a full, plausible-looking table.

### Legs A–D and the end to end, all time

| leg | n | mean | p50 | p90 | max |
|---|---:|---:|---:|---:|---:|
| **A** enter → mint | 67 | 1.28 | 1.31 | 1.57 | 3.58 |
| **B** mint → delivered (spoke=1) | 72 | **4.98** | **5.05** | 8.25 | 9.77 |
| **C** delivered → first audio out | 66 | 3.96 | 3.39 | 6.01 | **17.42** |
| — C1 delivered → `attach` | 66 | 2.54 | 1.92 | 4.03 | 16.09 |
| — C2 `attach` → first clause | 66 | 0.79 | 0.58 | 1.13 | 7.09 |
| — C3 first clause → first audio | 66 | 0.63 | 0.56 | 0.60 | 3.48 |
| **D** first audio → first heard | 41 | 0.087 | 0.084 | 0.105 | 0.320 |
| **E2E** enter → first audio out | 59 | 10.37 | 10.32 | 12.92 | 24.08 |
| **E2E** enter → **first sound heard** | 36 | **11.54** | **11.30** | **15.80** | **24.18** |

Seconds. The sum of the four means is 1.28 + 4.98 + 3.96 + 0.09 = **10.31 s**
against a measured E2E mean of 10.37 s, so the decomposition closes.

**B, all 78 deliveries rather than the 72 that spoke**, is a different number and
is given separately because its population is different: n=78, mean **23.53**,
p50 5.81, p90 9.30, **max 386.97**. The six rows that carry it are the six
arrivals the consumer reached after `presence.MAX_AGE_S = 120.0`
(`presence.py:187`) and refused to speak. They are not cleaned out of B; they are
a named subpopulation (`spoke=0`, `why` beginning `stale by`), and they are the
whole difference between a 5 s mean and a 24 s one.

### Per day, with the n stated and the raw values given

Arrivals are rare: **no day supports a p90.** Raw values, seconds, sorted.

| day | wakes | A enter→mint | B mint→delivered (spoke=1) | C delivered→audio | E2E enter→heard |
|---|---:|---|---|---|---|
| 09-13 | 3 | 0.64 | 7.08 | 2.69 | — |
| 09-14 | 7 | 0.50 0.87 0.88 1.00 1.02 1.38 | 0.71 0.81 2.99 3.53 5.45 7.83 9.08 | 1.80 2.06 2.14 2.15 2.40 3.81 8.58 | — |
| 09-15 | 6 | 0.62 0.76 0.77 0.78 0.90 | 4.43 5.91 6.36 6.54 6.90 | 1.87 1.87 2.19 2.64 4.83 | — |
| 09-16 | 5 | 0.00 1.03 1.25 1.43 1.50 | 1.89 5.01 5.05 6.60 9.15 | 2.07 2.24 2.56 2.80 2.88 | — |
| 09-17 | 5 | 1.36 1.43 1.50 1.57 3.14 | 0.27 1.26 2.69 2.79 3.21 | 2.47 2.55 2.75 2.88 4.34 | — |
| 09-18 | 5 | 1.21 1.22 1.42 1.85 3.58 | 0.13 1.74 7.83 7.86 7.93 | 2.33 3.19 3.65 4.76 8.95 | 12.18 12.80 18.31 |
| 09-19 | 8 | 0.00 0.86 1.09 1.31 1.36 1.43 1.43 1.44 | 0.43 3.17 4.25 6.27 8.14 8.25 8.35 | 2.73 2.82 2.88 3.98 4.36 4.47 6.44 | 7.81 8.29 9.14 12.01 12.39 12.52 12.72 |
| 09-20 | 6 | 0.00 0.93 1.34 1.36 1.72 | 3.19 3.72 4.07 6.24 6.84 6.91 | 2.08 2.47 6.51 9.34 | 10.32 10.41 11.15 15.63 |
| 09-21 | 7 | 0.85 1.17 1.26 1.47 1.51 1.53 | 1.19 3.16 5.81 6.88 7.82 9.30 9.77 | 2.81 3.93 4.64 5.06 6.01 **17.42** | 7.18 8.68 11.30 16.06 **24.18** |
| 09-22 | 12 | 1.07 1.14 1.20 1.25 1.28 1.36 1.45 | 0.98 1.92 1.99 2.83 5.83 6.56 7.78 8.25 8.28 | 2.83 3.32 3.47 3.61 3.66 4.21 5.24 | 6.94 10.57 11.58 12.68 |
| 09-23 | 3 | 1.22 1.31 | 3.70 4.40 | 5.50 5.68 | 10.49 11.71 |
| 09-24 | 8 | 1.23 1.29 1.45 1.45 1.47 1.55 1.59 | 0.78 1.48 2.24 4.03 6.61 6.82 7.50 9.46 | 3.28 3.60 3.68 3.87 4.31 4.80 6.75 | 8.91 9.32 11.18 12.68 12.99 15.80 |
| 09-25 | 5 | 1.04 1.37 1.48 1.60 3.48 | 0.94 3.98 4.74 4.86 7.68 | 2.39 2.77 3.39 3.43 3.91 | 4.43 9.44 9.74 11.05 12.78 |

Per-day n differs by leg because each leg has its own reachable population; the
counts are in the "what is missing, and why" section below, and the empty D
column before 09-18 is the instrument's birth, not a gap.

### B behaves exactly like a 10 s poll

`TICK_S = 10` (`loop.py:93`), presence registered `every_s=TICK_S,
misfire="skip"` (`loop.py:1068`). Against **uniform[0,10]**, over the 72
deliveries that spoke:

* deciles 0–1 … 9–10: **8, 7, 5, 8, 7, 6, 12, 9, 5, 5** (expected 7.2 each)
* mean **4.979** against 5.000; sd **2.717** against 2.887
* min 0.134, max 9.774 — **the support is [0,10] and nothing crosses it**
* Kolmogorov–Smirnov **D = 0.0952**, 5 % critical value 1.36/√72 = 0.1603 →
  **not rejected**

So the designed leg is the measured leg, and it is the single largest term.
The **tail is not in this distribution at all** — it is in the six `spoke=0`
rows, which sit at 166.4, 204.9, 205.2, 206.0, 307.7 and **387.0 s**, i.e. 17 to
39 consecutive missed ticks.

**What those six are not** (each checked, not assumed):

* not a brain restart — `brain_started` rows inside the gap: **1 of 6**
  (`SELECT COUNT(*) … source='gateway' AND json_extract(json,'$.event')='brain_started' AND ts>? AND ts<?`)
* not the speaking hold (`loop.py:788-790`, a wake waits while the robot speaks)
  — `runs` rows in `session_id='reachy'` inside the gap: **13 for the 09-15 one,
  0 for the other five**
* not the 50-row batch limit (`presence.BATCH = 50`) — perception `ledger` rows
  between the wake row id and its delivery row id: **15, 18, 36, 42, 47, 50**
  across 17 to 39 available ticks, i.e. 0.5 to 3.0 rows per tick against a
  ceiling of 50
* not a dead brain — `body.pose` rows inside the gap: **66, 179, 586, 64, 91,
  304**; the process was writing throughout

**And the store cannot say more, because the job is silent.** The presence job is
registered `quiet=True` (`loop.py:1064-1071`), so:

```sql
SELECT COUNT(*) FROM ledger WHERE source='scheduler'
  AND json_extract(json,'$.job')='mind_presence';    -- 0, all time
```

Zero, over the whole store. That zero is the **absence of a writer**, not the
absence of a spin, and it is recorded here as such rather than reported as a
scheduler gap. (The `source='scheduler'` rows carry `job status at exit_code ms
detail` and have no `event` key at all; the ten jobs that do write are
`boundary_0400 briefing_fetch mind_drives mind_mood mind_soma mind_taste
nightly_once nightly_resume nightly_window prefix_rewarm`.) The one mechanism
the code supports and the rows cannot decide is a **valve left shut** —
`held()` (`loop.py:291`) gates the whole batch and `note_held` bumps an
in-process counter only (`reflective.py:404`).

### Where the C tail comes from: the engine, not the presence path

C's max, **17.42 s** (09-21, wake 398050, run `rcc418cf1d289`), is C1
(delivered → `attach`) at 16.09 s, and the `runs` rows for that run read
`STREAMING ttft_ms=16060`, `FINAL total_ms=23111`, `prompt_tokens=22175`,
`cached_tokens=NULL`. The engine's own time to first token **is** the leg. The
next five C1 values (8.04, 5.45, 4.87, 4.17, 4.08 s) carry `ttft_ms` 5405, 5443,
4863, 4158, 3030 — C1 is TTFT plus about 1 s, every time. C2 and C3, the
brain's own clause and TTS legs, have p50s of 0.58 and 0.56 s and are not the
term that moves.

### What is missing from each leg, and why — the instrument checked before the gap is reported

**A: 13 of 80 have no reachable `person.enter`.**

* **7** have one, in a **previous perception epoch**: a `tick_started` row falls
  between the enter and the mint (2, 1, 1, 2, 1, 2, 2 of them respectively), so
  the room model was rebuilt and the person was carried across it by
  `objects.rehydrated` without a fresh enter row. Excluded **by that identity
  field**, not by their value; their raw legs are 85.9, 1,940.6, 3,240.2,
  4,719.3, 11,970.0, 27,178.9 and 51,366.2 s and are not arrival latencies.
* **6** have none at all. In each, the mint's `person.identity_resolved` is
  preceded for that `pid` by a `person.leave` with **no enter or reappear after
  it** (or, for wake 419109, by an `anon:<pid>` that has no person row in the
  store at all). **This is a real hole in the causal chain**: `tr:<n>` keys carry
  `pid: null` (86 enters, 50 leaves) and nothing records the
  `tr:` → `anon:` transition the way `was_key` records `anon:` → `id:`. An
  arrival wake can therefore be minted with no `person.enter` row that can be
  joined to it — 6 of 80, **7.5 %**.

**B: 2 of 80 have no `wake_delivered` row at all** — wake 46130
(2026-09-13T20:52:22.053Z) and wake 46389 (21:13:57.071Z). The instrument was
checked before the gap was believed: the previous `wake_delivered` row in the
whole store is id 34131 at **2026-09-12T19:20:22.930Z** and the next is id 46590
at **2026-09-13T21:43:53.513Z**. That is **the 25-hour wedge this file's Part F.1
already documents** — the consumer sitting at id 34130. The two rows are inside
it. Nothing new; the wedge ate two arrivals.

**C: 6 of the 72 that spoke have no `turn_marks` row.** Four are engine
failures, read from `runs`: `TierUnavailable: tier a dropped the connection`
(09-20 `rcb95753e9509`, 09-21 `ra0e4d51cc6a1`) and `tier a is not answering:
ConnectError` (09-22 `rfa4756b69468`, `r15a0c1a2c8e5`). Two reached `FINAL`
(09-20 `rd8a6fa671368`, ttft 4,437 ms; 09-24 `r72cae98d6845`, ttft 1,699 ms) and
wrote no marks row; the 09-24 one's assistant turn carries
`speech_outcome='silent'` and the 09-20 one carries `speech_outcome IS NULL`.

**D: 41 of 66.** By day: 09-13 0/1, 09-14 0/7, 09-15 0/5, 09-16 0/5, 09-17 0/5,
**09-18 3/5**, 09-19 7/7, 09-20 4/4, 09-21 6/6, 09-22 7/7, 09-23 2/2, 09-24 7/7,
09-25 5/5. The instrument was checked before the absence was called a gap:

```sql
SELECT MIN(ts), COUNT(*) FROM ledger WHERE source='gateway'
  AND json_extract(json,'$.event')='turn_marks'
  AND json_extract(json,'$.chain.first_audio_to_first_heard_ms') IS NOT NULL;
-- ('2026-09-18T20:02:09.685Z', 440)
SELECT MIN(ts), COUNT(*) FROM ledger WHERE source='gateway'
  AND json_extract(json,'$.event')='turn_marks';
-- ('2026-09-06T09:00:12.333Z', 10234)
```

`first_heard` **did not exist before 2026-09-18T20:02:09.685Z** — task 44's
stamp. Every arrival before it is missing the leg because the writer was not
born, and 09-18's 3/5 is the birth day. There is no missing-data question before
that date and none after it.

### An instrument note on D, and why it is believed here

Task 95 Part A found `eos_to_first_heard_ms` negative on 300 of 303
`speech_end`-anchored rows, and `marks.first_heard_ms` now refuses any row whose
anchor is not `speech_end` and any span under `FIRST_HEARD_FLOOR_MS = 300.0`
(`marks.py:208-238`). **Every arrival-wake row in this population is anchored
`attach`** (66 of 66; the whole-store anchor census is `speech_end` 5,590,
`attach` 2,771, `commit` 1,493, `first_heard` 172, `first_audio` 73,
`first_delta` 62, `first_clause` 50, `last_audio` 16, `first_partial` 5, `final`
2), which is correct — a presence turn has no end of speech to anchor on, and
`eos` in the chain is an alias for whichever anchor won. So `eos_to_first_heard_ms`
on these rows means **attach → heard**, and the number used above for leg D is
`first_audio_to_first_heard_ms`, which is anchor-independent.

Its values are 51 to 320 ms, tight, and **stable across the task 95 fix**:
09-18 to 09-24 (before the fix) p50 0.084 s, 09-25 (after it) 0.061 0.062 0.071
0.074 0.103 s. The single 0.320 s reading is 09-23. Nothing in this leg carries
the sign of the defect task 95 repaired, and it is reported as measured rather
than reconstructed.

### The answers, plainly

**1. Is the tail something Ryan would feel? Yes.** End to end, enter → first
sound in the room: p50 **11.30 s**, p90 **15.80 s**, max **24.18 s** (09-21),
n=36. Thirty-five of the thirty-six are over 6 s and thirty-two are over 8 s.
And **14 of 80 arrivals produced no sound at all** (17.5 %): 6 refused as stale
after a 166–387 s delivery gap, 4 engine `TierUnavailable`, 2 with a `FINAL` run
and no audio (one `silent`), 2 inside the 09-12/13 consumer wedge. The ~5 s mean
of the poll is **not** the whole story; it is under half of it.

**2. Does mint → delivered behave like a 10 s poll? Yes, exactly.** Mean 4.979
against 5.000, sd 2.717 against 2.887, support [0.134, 9.774], KS D 0.0952
against a 0.1603 critical value. The poll is not the interesting finding; the
six rows *outside* the support are.

**3. The dominant term is the poll.** Of a 10.37 s mean end to end: **poll
4.98 s (48 %)**, **the reply's own generation 3.96 s (38 %)**, identity
resolution 1.28 s (12 %), link and ALSA 0.09 s (0.8 %). At the p90 and at the
max the ranking inverts — the poll is bounded at 10 s by construction, and the
**24.18 s** worst case (09-21, wake 398050) is A 0.85 + B **5.81** + C **17.42**
+ D 0.10 s, i.e. engine TTFT three times the poll. So: the poll owns the middle
of the distribution and the engine owns the tail.

**4. Instrument artefacts found.** Four, none of them a latency:
(a) the `key`-based join that read a p50 of 510,758 s, corrected to a `pid`-based
join at 1.31 s; (b) `scheduler` has **zero** `mind_presence` rows all-time
because the job is `quiet=True` — an absent writer, not an absent spin;
(c) `first_heard` is absent before 2026-09-18T20:02:09.685Z because the stamp did
not exist, which is five of the thirteen days; (d) 6 of 80 arrival wakes have no
`person.enter` row joinable to them, because `tr:<n>` person rows carry
`pid: null` and nothing records the `tr:` → `anon:` key transition.

**No cadence value is recommended and nothing was changed.** This is a
measurement.

**Census note, 2026-09-25 17:2xZ.** The tables above are taken over the **80**
arrival wakes present when the read ran. A further arrival landed at
**2026-09-25T17:20:00.876Z** while the read was being written, taking the
all-time census to **81 wakes and 73 `wake_delivered` rows with `spoke=1`**
(my own query, 17:2xZ, against the agent's 80 / 72 twenty minutes earlier).
Both counts were right when taken; the tables are as of the stated census and
the 81st is not in them. Recorded because a count carries the query and the
time it ran, and this is the third count today that moved between one reading
and the next (the motion `sev_call` figure went 17 → 38 → 100 the same
afternoon).

Scripts and the derived tables: `bench/35/gx10-1/arrival-2026-09-25/`
(15 scripts, 3 derived JSON tables, 192 KB, nothing over 5 MB). The person key
appears in `rows.json` as `id:Ryan`, which is his own key and not conversation
content; no text of his and no third party appears in any of them.

# Results 35: the arrival wake, the three floors, and the table

`gx10-1`, 2026-09-13. Brief: `docs/tasks/35-arrival-floors-and-the-table.md`.
Raw under `bench/35/gx10-1/`.

> **Parts A, B and C's sections are owed by the sessions that landed them**
> (`beb80fd`, `e830554`, `afd4700`); their handoff commits carry the findings
> and the numbers in the meantime. This file was created by Part D's session
> because CLAUDE.md's rule is that a result living only in a commit is not a
> record, and Part D's numbers had nowhere else to go. Nothing below is Part A,
> B or C's account of itself.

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

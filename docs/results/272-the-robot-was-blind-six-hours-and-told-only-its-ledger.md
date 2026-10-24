# 272: the robot was blind for six hours and told only its ledger

**THE TITLE IS WRONG ON THE FACTS AND KEEPS THE FILE'S NAME. The robot did not
tell only its ledger: at 04:38:01.758Z on 2026-10-24 it told Ryan, in words, in
7,020 ms of speech, unprompted by any question about the camera --
`[EMOTION:thinking] [LOOK:ryan] Yeah, I'm here. [EMOTION:angry] Been sitting in
the dark, though -- my camera's been out for five and a half hours.` -- and he
acted on it. Planning ruled that explicitly (the brief's third amendment,
2026-10-24 08:38Z: "the brief's title is wrong on the facts and stays as the
file's name ... results say so in their first line"), so it is said here plainly
rather than worked around. What the ledger got that he did not was the SIX HOURS
BEFORE that sentence: 2,160 `camera_fault` rows, one every 10.058 s, with no
surface a human reads carrying any of it. That is what 272 fixes, and it fixes
only the saying: the console now says "the camera has been faulted since 22:57
and still is", on Perceive > Camera and on the Health page.**

**The sentence was also accurate to the minute it mattered and wrong in its own
arithmetic: at 04:38:01.758Z the stall was 20,436.234 s old (5 h 40 m 36.2 s),
so "five and a half hours" UNDERSTATES it by 10 m 36.2 s. The first fresh frame
came 1,308.622 s -- 21 m 48.6 s -- after he was told.**

Box: gx10-1 (the Pi link, the brain's camera leg, the console). Brief
`docs/tasks/272-the-robot-was-blind-six-hours-and-told-only-its-ledger.md`,
as amended five times on 2026-10-24 (08:02Z, 08:06Z, 08:38Z, 08:41Z, 09:32Z);
the amendments win over the numbered steps and are quoted where they bite.
Code landed at `a929547d` (tree `9895d3c6`), on origin, **in the tree and NOT
YET LIVE**. `docs/architecture/personality.md` row **2.1** (the blind room
block) moves with this landing; section 12 was read and nothing was added to it
(see section 15, which says why). Decision **109 is now answered** and what it
changes is section 13.

Worktree `/home/ryan/b272/wt`, detached at `a929547d`, clean. **`origin/main`
has since moved to `dd27a560`** -- six docs-only commits between 18:42Z and
19:10Z, among them Ryan's answers to 109 and 110, briefs 275 and 276, and an
amended CLAUDE.md. **`docs/architecture/personality.md` is byte-identical across
that span** (`git diff a929547d origin/main -- docs/architecture/personality.md`
is empty, checked at 19:1xZ), so the row below is moved on the version that is
on origin and not on a stale copy. Store read-only as a URI throughout
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`), every statement a
`SELECT`, `ts` cut with STRING comparisons.

**PROVENANCE IS MARKED ON EVERY FIGURE**, three words and no blending:
*measured-here* (this writer, this box, 2026-10-24 18:50-19:15Z, the query in
the same call as the sentence), *agent-measured* (the step-4 agent's report, in
full beside this file's artefacts, or the build agent's own run), *relayed*
(handed to this writer by the orchestrating session). Where a figure I was
handed does not reproduce, the correction is in section 16 (the relayed
figures, filed as that session's own) or section 17 (this writer's), with the
query in either case.

---

## 0. What shipped, in one list

NO NEW ROW KEY AND NO NEW FIELD. `camera_fault` and `camera_recovered` already
existed, already carried the outage's own grouping key, and already fired for
this stall. The whole landing is a reader, a renderer and an unwired tool:

1. `camera_outage(store)` in `brain/src/brain/console/perception_views.py` --
   ONE implementation, called twice: `/api/perception/room` carries it under
   `camera.outage` and `GET /api/health` under `perception.camera`.
2. `HealthMonitor._camera_outage` in `brain/src/brain/console/health.py`, which
   is the second caller and computes nothing of its own.
3. `console/index.html` renders the line in Perceive > Camera and reads it out
   on the Health page's perception row.
4. `tools/camera_wayback.sh` -- the Pi's way back as a tool, driven `DRY_RUN=1`
   by its author, **wired to nothing**.
5. Nine new test arms, each red under a named mutant.
6. `bench/272/` holds the three WITHDRAWN specifications as they ran, 216 K,
   unlinted and unreformatted.

And three things that deliberately did NOT ship: a `camera_stalled` row key, a
`stalled_for_s` field, a `blind_for_s` field. Each was built or specified and
each was withdrawn by ruling; section 7 has the order and the reason, and the
work is under `bench/272/` rather than skipped, because a skip is not a record.

### 0.1 THERE IS NO PRE-FIX RED FOR STEP 1, and that is a gap, not an omission

The repo's rule is that a fix's test reproduces the defect on the pre-fix code.
**For step 1 as the brief first wrote it, no such red exists any more**: the arm
it would have belonged to is gone. The field was built, its three writer arms
were green against it (`3 passed, 53 deselected in 0.29s`, agent-measured), and
planning withdrew the field before the pre-fix proof was run -- so the red was
never taken, and the arm that would have carried it is now at
`bench/272/withdrawn-field-writer-arms.py.txt`, moved OUT of `tests/` whole.

What the nine shipped arms have instead is a MUTANT each (section 8). That is a
different instrument and a weaker claim about history: a mutant proves the arm
can fail for the right reason, where a pre-fix red proves the defect was real.
The defect here was real and is measured in section 9 -- 2,160 fault rows and no
surface saying so -- but the measurement is of the store, not of a failing test.
Said plainly rather than left for a reader to notice.

---

## 1. The rule: an outage is a PAIR, and the pair joins on the writer's own key

`camera_fault` is written once per fault-report cadence while the fault stands
and carries the outage's start in `$.since`; `camera_recovered` is written once
on the way back and carries the SAME `$.since`. `since` is therefore the
writer's own grouping key for an outage, and it is what the join uses.

Measured-here, 2026-10-24 18:50Z:

```
sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' "
SELECT COUNT(*) FROM ledger WHERE json_extract(json,'\$.event')='camera_fault';
SELECT COUNT(DISTINCT json_extract(json,'\$.since')) FROM ledger
 WHERE json_extract(json,'\$.event')='camera_fault';
SELECT SUM(CASE WHEN typeof(json_extract(json,'\$.since'))<>'text' THEN 1 ELSE 0 END)
 FROM ledger WHERE json_extract(json,'\$.event')='camera_fault';"
-- 26554 | 47 | 0
```

**26,554 fault rows, 47 distinct `$.since`, 0 of 26,554 with a non-`text`
`since`.** 39 of the 47 have their own `camera_recovered` row, 8 have none,
39 + 8 = 47 with no remainder and 0 recovered rows orphaned
(`q2-turns-and-outages.out`, B14). The join is exact.

### 1.1 Two rules were tried and are wrong on real data

Both are recorded because both are the obvious implementation.

**"OPEN when the newest fault row is newer than the newest recovered row."**
Eight of the 47 outages have no closing row, and five of those eight run
consecutively on 2026-10-19 from 00:52 to 12:05Z. Under that rule the console
would have read OPEN for **15.4 hours across five real recoveries**. It is
withdrawn by the brief's second amendment and by the data.

**"Segment the fault rows into episodes on a 60 s inter-row gap."** 34
episodes and 3 unclosed, against the writer's own 47 and 8 -- the threshold
MERGED 13 real outages and understated the defect by more than half. It is
recorded here as the WRONG INSTRUMENT beside the exact one, which is the
brief's own wording, and it was this box's error before it was a rejected
design (section 16, item 5).

### 1.2 So the rule has two terms, and the second is why the first is safe

    OPEN iff  the newest fault row's `$.since` has no `camera_recovered` row
              carrying the same `$.since`
         AND  the newest fault row is RECENT.

Without the recency term the 8 unclosed outages read OPEN forever. With it, an
unclosed outage whose fault reports have stopped is neither OPEN nor RECOVERED
but **STALE** -- a third answer, and the reason it exists is that "nothing is
writing fault rows and nothing wrote a recovery" is not evidence the camera is
well. A camera that is actually well produces a `camera_recovered` row.

### 1.3 Four states, each naming itself

| state | reached when | what it is NOT |
| --- | --- | --- |
| `none` | no `camera_fault` row in this store at all | not `recovered`: nothing has been measured |
| `open` | no closing row for this `since`, and the fault row is recent | -- |
| `recovered` | a `camera_recovered` row carries the same `since` | NOT a claim that frames returned (section 10) |
| `stale` | no closing row, and the newest fault row is past the bound | not a well camera; the instrument stopped |

`none` is the empty store's answer and is pinned by two arms, because
"recovered" from an empty store is exactly the false all-clear this block
exists to refuse.

### 1.4 The bound is 60.348 s and never a bare 60

`CAMERA_OUTAGE_STALE_AFTER_S = round(CAMERA_FAULT_CADENCE_S *
CAMERA_OUTAGE_STALE_MULTIPLE, 3)` = `10.058 * 6` = **60.348 s**, with the
basis in the comment at the constant AND published on both API surfaces as
`stale_basis`, so a reader of the route never meets the number without where it
came from. `tests/contract/test_console_api.py` asserts both
(`camera["stale_after_s"] == 60.348` and `"10.058" in camera["stale_basis"]`),
and mutant M5 (a bare `60.0`) reds the arm.

**The cadence's denominator is INTERVALS, not rows.** Measured-here:

```
SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger
 WHERE json_extract(json,'$.event')='camera_fault'
   AND json_extract(json,'$.since')='2026-10-23T22:57:25.524Z';
-- 2160 | 2026-10-23T22:57:40.751Z | 2026-10-24T04:59:36.312Z
-- span 21,715.561 s over 2,159 intervals = 10.058 s/row
```

2,160 rows have 2,159 gaps between them. Dividing by 2,160 gives 10.062, and
dividing the OUTAGE's whole 21,736.913 s by the row count gives 10.0634 --
which mixes a span the rows do not cover with a count of the rows. Each is off
by about an interval's worth, and each would have been a bound derived from a
quantity nobody named.

The measured 10.058 and perception's configured `FAULT_REPORT_EVERY_S = 10.0`
(`perception/src/perception/ingest_head.py:206`, read in this worktree
2026-10-24, blob `e297885a8e4b`, byte-identical to the live tree's) agree to
0.6 %. That agreement is the corroboration that the knob is live; the constant
is nonetheless written as the MEASUREMENT, because the brain must not import
perception and a bound built from the rows this reader actually reads is the one
that survives the knob moving.

### 1.5 The rule reads the newest fault row whatever its `state` is

Deliberate, and the proportions are why. One row per outage keyed on `$.since`,
measured-here:

```
WITH f AS (SELECT json_extract(json,'$.since') s, json_extract(json,'$.state') st,
                  ROW_NUMBER() OVER (PARTITION BY json_extract(json,'$.since')
                                     ORDER BY id DESC) rn
             FROM ledger WHERE json_extract(json,'$.event')='camera_fault')
SELECT st, COUNT(*) FROM f WHERE rn=1 GROUP BY st;
-- error|39   frozen|4   dark|4
```

`frozen` is the RARE state and it is the one this stall had: all 2,160 of its
fault rows read `state='frozen'`, one distinct value, with `dark_s` exactly 0.0
(min = max = 0.0). A console rule that filtered to one state, or that spoke of a
dark camera, would have been silent for the whole outage this brief exists for.
Section 12 carries what that distribution does to the rest of the work.

---

## 2. Two durations, two keys, and a caveat that travels on the block

`open_for_s` is `now - since` and exists only while the outage is open.
`row_span_s` is `at - since` off the closing row and exists only once it has
closed. **They are two keys because they are bounded by different instants on
different clocks**, and one name carrying whichever applied would be a counter
whose meaning changes with the row it came from. Each carries a `*_from` string
naming its own arithmetic, so a derived number says it is derived.

The rendered line for a closed outage reads

    camera: fault cleared 2026-10-24T04:59:42.437Z, row span 21736.913 s from
    2026-10-23T22:57:25.524Z

and **never "recovered after" and never "blind for"**, because on a `frozen`
outage `at` is the app stop (section 10). `row_span_caveat` is a key ON the
block, not a sentence in this file, so no consumer of the API can read the
number without it -- a figure's caveat is as citable as the figure.

Two further choices at that subtraction, both of them pinned:

- **Not `_age_s`, which clamps at 0.** A closing row whose `at` precedes its
  `since` is two stamps disagreeing about the order of the outage's own ends --
  a defect to SEE. `max(0.0, ...)` would turn it into a 0.0 indistinguishable
  from an instantaneous outage. Mutant M3 is exactly that substitution.
- **Absent, not 0.0, when either end will not parse.** Mutant M4 is the 0.0.

---

## 3. One implementation, two surfaces, and `HEALTH_WRITES` untouched

`/api/perception/room` reaches it through `_camera`, which now takes `store`,
and `GET /api/health` through `HealthMonitor._camera_outage`, which imports and
calls the same function. Two renderings of one outage computed two ways is how
two surfaces come to disagree about whether the robot can see; mutant M7 makes
`/api/health` build its own line and the arm reds.

**`_camera` needed the store rather than the window's rows.** The room page's
ledger read is bounded at `FAULT_CAP` 4,000 rows over 24 h, and **2,160 fault
rows went in during this one outage** -- a longer one cuts the pair apart and
the closing row falls off the end of the window. `_event_rows` therefore takes
one event and no window, `camera_fault` at `limit 1` and `camera_recovered` at
`limit 500` against 39 rows all-time, both off migration 0016's
`ledger_source_event_id (source, json_extract(json,'$.event'), id DESC)` index
by spelling `event` as a column key. `recoveries_capped` is reported when the
cap bites, because a `since` not found in a capped scan is "not found HERE" and
not "no closing row exists".

**`HEALTH_WRITES` is not touched and could not be.** That equality is over the
BRAIN's own `/health` on 18792 (38 top-level keys); the console's `/api/health`
is a curated 20-key summary and a DIFFERENT surface (CLAUDE.md's rule from
252's publish, 2026-10-24). The new block is nested under `perception`, exactly
as `objects` already is, so the brain's declared route is unchanged.
`tests/contract/test_console_api.py` pops the new key and asserts it apart
rather than loosening the equality over that block to a subset.

**It is deliberately NOT cached where `objects` is.** The block carries
`fault_row_age_s`, an age computed at read time, and a cached age is a wrong
age.

### 3.1 `row_ts`, and why the row's own `ts` could not be read under `at`

`_ledger` merges a row's payload over `{"at": row.get("ts")}`, so a payload
carrying its own `at` silently wins -- and `camera_recovered.at` is exactly such
a key. The staleness term needs the `ts` COLUMN (when the row was WRITTEN), so
`_event_rows` carries it as `row_ts`, a name no payload uses. Reading the
outage's age off a key the payload can overwrite is the fault family where a
field answers the adjacent question.

### 3.2 `$.since` is the primary and `$.last_fresh_ts` is a NAMED fallback

The brief asked that if no fault row carries `since`, the line derive the start
from `last_fresh_ts` and that results say which key was read. All 26,554 rows
carry `since` (section 1), so the fallback is unexercised by production data;
it exists because the brief asked for it, and the block publishes `since_from`
so a reader is never shown a derived start as a recorded one. The two are NOT
the same quantity -- `since` is when the fault began, `last_fresh_ts` is the
last frame that arrived, and they differ by `dark_after_s` (15 s). For this
stall they differ by 3 ms (`since` 22:57:25.524Z, `last_fresh_ts` 22:57:25.521Z,
measured-here). Mutant M8 swaps the primary for the fallback and the arm reds.

A fault row carrying NEITHER key reads `stale` with "a fault row with no start
stamp" -- a reading that could not be taken, never a recovered camera.

---

## 4. The console

`console/index.html` renders `o.line` and **never rebuilds the sentence or
re-subtracts the stamps in JavaScript**: the API computes state, line, since and
span, and the page prints them. The `open` line takes the `err` class, `stale`
takes `note`, and the rest `mono dim`; `og.reason` is the title attribute, so
the two-term rule's own words are on hover.

- Perceive > Camera gets a `<p>` that **always prints a line**, including the
  `none` state, so it is never blank.
- The `recovered` state renders `row_span_caveat` beside the line.
- The `stale` state renders the bound, its basis, and "8 of 47 outages all-time
  end with no camera_recovered row".
- The Health page's perception row reads out
  `/api/health.perception.camera.line`, because that is the page a human opens
  to ask whether the robot is well.

**The `<tr>` placeholder requirement is already satisfied and no new table was
added.** The repo's rule ("a renderer is rendered against the EMPTY store too;
a placeholder is a `<tr>`") is about table bodies, and the shared helper at
`console/index.html:540` emits
`el("tr", null, el("td", {colspan: ...}, "no rows"))` for an empty row list.
This block is not a table: it is a paragraph that always has text, which is the
same guarantee one step stronger. Verified by
`test_the_room_page_carries_the_outage_on_an_empty_store` through the route and
the client, not the function.

**The Quiet card was NOT used.** The brief's step 2 named it; planning ruled on
2026-10-24 09:32Z that the card is about speech and the camera line's home is
Perceive > Camera and the Health page. That ruling was this box's reading first
and the brief's second, and it is followed here.

### 4.1 The console half of this landing has NOT been seen live

`console/index.html` is the one cited file in this landing whose blob differs
between this worktree and the live tree (`17bb8f43` here, `5964743a` live,
measured-here), because the live tree is at `e019089b` and 272 has not been
pulled. **So there is no live route read in this file and none is claimed.** The
block is exercised only through the contract tests, on the empty store and on
the fixture store, and the first live read -- the line on an `open` outage with
a real `since` -- is owed at the next gated restart.

---

## 5. `tools/camera_wayback.sh`: the way back as a tool, wired to nothing

614 lines, `bash -n` clean. **Nothing calls it**: not a timer, not a unit, not
`tick.py`, not another tool. It has never run live.

### 5.1 Two gates, neither inferred

1. `GET :8765/status` says `health.camera` is `fault`, **parsed as JSON**, never
   grepped -- "fault" also appears in `camera_detail.last_fault` and a substring
   match over 15 kB of status JSON would answer about the wrong key.
2. The stall row is OPEN **by the console's own rule, which the script CALLS**
   (`brain.console.perception_views.camera_outage`) rather than retypes. The
   rule has two terms and three rejected alternatives; a second copy of it in a
   shell script is how two readers of one outage come to disagree.

A refusal exits 2 and is not a failure: the commonest reason to refuse is that
the camera is well. It still prints what it read and still writes its row,
because a decision not to act is the thing most worth having a record of.

### 5.2 Every wait has a named ceiling and returns on ANY terminal state

`stop 60 s`, `start 90 s`, `camera 60 s`, `person 30 s`, `poll every 2 s`,
`HTTP timeout 8 s`, all overridable, all printed in the header of every run. A
loop that recognised only success would hang for its whole ceiling on an
outcome the daemon had already named. A daemon 400 or empty body is **"state
unknown"** and stops the walk.

- The camera check is `curl --head` reading `X-Frame-Age-Ms` against a 2,000 ms
  bound -- never a frame body, and never the status code alone, because a camera
  that answers 200 can serve one frame for a day.
- **"A person seen" is bounded and NEVER changes the exit code**: an empty room
  is not a failure.
- It asserts `perception_views.__file__` is inside its own tree, and derives the
  repo root from `BASH_SOURCE`, never a spelled path. A worktree has no `.venv`,
  so the interpreter is found through `--git-common-dir` with the failure
  printed rather than discarded.
- **No `sudo` invocation, by any route.** `grep -c sudo tools/camera_wayback.sh`
  returns **2**, and both are prose: `:65` names the root command as Ryan's and
  `:67` says "This script contains no `sudo`". The count is printed with what it
  matched because a bare "0 sudo" claim from a grep that returns 2 is how a true
  sentence gets written about the wrong population.

### 5.3 The dry runs, and the two real defects driving it dry found

`bench/272/dry-run-camera-wayback.txt` holds both runs whole.

**Run 1, against the live robot: exit 2, refused at gate 1** ("health.camera is
'ok', not 'fault'") and the `camera_wayback` row it WOULD have written printed
in full.

**Run 2, the full walk**: `/status` stubbed to `health.camera=fault` by a
`file://` URL and a scratch store carrying the real 2026-10-23 fault row, so the
outage reads `open` through the real rule (`open_for_s` 35,718.785 s,
`fault_row_age_s` 0.665 s, `stale_after_s` 60.348). Gate 1, gate 2, both POSTs
printed as argv, the stop poll, the start poll, and then **the real Pi's camera
headers**: `camera HTTP 200 X-Frame-Age-Ms 50.044 X-Frame-Seq 209668`. Exit 0.

**Proof the Pi was untouched**: `health.uptime_s` rose monotonically across both
runs (12,292.3 -> 13,994.9 s) and `health.app` stayed `body` -- a stop/start
would have reset the first to near zero (agent-measured, in that artefact).

Driving it dry found TWO defects in it that no reading had caught, both fixed
before the commit:

1. **`say` wrote to stdout and was being called inside `$(app_status)`.** The
   announcement landed INSIDE the captured value, so `current-app-status` came
   back as the announcement with `running` glued on the end, and the `case`
   matched a substring of a sentence rather than the daemon's answer. There is
   now a `note()` that writes stderr and the log only, with that incident in its
   comment: a line that prints into its own return value is a reader and a
   writer sharing one channel.
2. **The dry-run poll counter was a shell variable incremented inside a
   command-substitution SUBSHELL**, so it reset on every call and the first full
   run sat on its 60 s ceiling instead of walking to the end. It is now a
   per-process temp file (`mktemp`) with a `trap ... EXIT`.

**Without running it both would have shipped**, which is the whole of the
repo's rule that a script published unrun is a claim.

`shellcheck` is NOT installed on this box (`command -v shellcheck` finds
nothing), so the tool's only static instrument is `bash -n`. Recorded as a gap
rather than implied: nothing lints this file.

---

## 6. The nine arms

All in `tests/contract/`, all collected by `make test`, none marked `live` or
`replay`:

| # | arm | what it holds |
| --- | --- | --- |
| 1 | `test_an_open_stall_says_since_when_and_for_how_long` | the sentence that was missing for six hours, and `$.since` as the primary key |
| 2 | `test_a_closed_outage_shows_the_rows_span_labelled_as_the_rows_span` | the pair joins on `since`; the label is the ROW's span |
| 3 | `test_a_closing_row_with_no_readable_at_is_absent_and_never_zero` | absent, not 0.0 |
| 4 | `test_an_out_of_order_pair_is_a_negative_span_and_not_a_clamped_zero` | a defect stays visible |
| 5 | `test_an_unclosed_outage_whose_reports_stopped_is_stale_not_open_forever` | the recency term |
| 6 | `test_the_staleness_bound_is_a_stated_multiple_of_the_measured_cadence` | 60.348, not 60 |
| 7 | `test_the_outage_on_an_empty_store_is_none_and_not_recovered` | `none` is its own answer |
| 8 | `test_the_room_page_carries_the_outage_on_an_empty_store` | through the ROUTE and the client |
| 9 | `test_api_health_carries_the_same_outage_block_as_the_room_page` | one implementation, two surfaces |

plus the existing `/api/health` equality arm in `test_console_api.py`, extended
to pop the new nested key and assert the empty store's reading apart.

The fixtures are built in the shape the live rows really carry, each key read
off the newest fault row of this outage (`state`, `since`, `seconds`,
`camera_url`, `pull_hz`, `dark_s`, `frozen_s`, `last_fresh_ts`, `last_etag`,
`last_seq`, `consecutive`, `http_status`, `error`) and off the real closing row
(`was`, `since`, `at`, `etag`, `seq` -- six keys and no duration, which is what
all 39 rows in the store have).

---

## 7. What was withdrawn, in the order it was withdrawn

Four rulings in 39 minutes, each recorded because the shape of the work changed
under it and because the artefacts are kept as they ran.

| # | ruling | what it withdrew |
| --- | --- | --- |
| 1 | 08:02Z | a new `camera_stalled` row key -- the pair EXISTS and already fired; a third name for one event |
| 2 | 08:06Z | the open rule "newest fault newer than newest recovered" (section 1.1) |
| 3 | 08:38Z | `stalled_for_s` becomes `blind_for_s`, written only where `$.was='error'` |
| 4 | 08:41Z | **no duration field at all in 272**; step 1 is the console line only |

Ruling 3's premise was that an `error` row's `at` IS the camera's return,
measured on ONE outage (two instruments agreeing to 37 ms) and generalised in
relay. Ruling 4 withdrew it on the closed census: 24 of 39 recovered rows are
false and only 4 are `frozen`, so at least 20 `error` or `dark` rows are false
too (section 10). **A field named for the blindness does not ship on a boundary
validated once.** The field ships in 274, once the writer stamps `at` on a
fresh frame.

### 7.1 `bench/272/`, 216 K, unlinted on purpose

```
bench/272/WITHDRAWN-FIELD-NOTE.txt                 the three specs in order
bench/272/withdrawn-field-tick.py.diff             the writer as it ran
bench/272/withdrawn-field-perception-row_keys.txt  the key, perception side
bench/272/withdrawn-field-brain-row_keys.txt       the key, brain side
bench/272/withdrawn-field-writer-arms.py.txt       the three arms, moved whole
bench/272/dry-run-camera-wayback.txt               both dry runs
bench/272/full-suite-not-live.txt                  the whole suite, not live
bench/272/MOVED-TO-274-NOTE.txt                    the re-date's move
bench/272/moved-to-274-row_keys-redate.diff        the held diff
```

`bench/` is excluded from ruff BY DESIGN -- "frozen as they ran" -- and running
ruff over these to tidy them would destroy the thing they are kept for. They
carry a `.txt` suffix as well as living outside `testpaths`, so the moved arms
cannot be collected even by accident.

**TWO OF THOSE ARTEFACTS CARRY A WRONG FIGURE AND IT WAS NOT EDITED OUT.**
`withdrawn-field-tick.py.diff` and `withdrawn-field-writer-arms.py.txt` both
say "frozen is the common fault: 43 of 47 outages". That is INVERTED: `error`
is 39 of 47 and `frozen` is 4. The figure was this box's, circulated to the
build agent mid-build (section 16, item 1). The files were not corrected,
because a corrected artefact is no longer evidence of what ran; a `!!`-flagged
correction sits high in `WITHDRAWN-FIELD-NOTE.txt` naming both files, and the
true distribution is at the foot of that note.

### 7.2 The `row_keys.py` comment re-date MOVED TO 274

`perception/src/perception/row_keys.py:419-421` carries a dated comment --
"Measured 2026-10-19 on the live store ... 679 `swallowed_exception` rows
beside 15 `camera_fault` rows and 0 `camera_recovered`" -- which is now 26,554
and 39. It is a LOG of that episode and not a present tense, and re-dating it
was in the brief.

It moved to 274 and the diff is held at
`bench/272/moved-to-274-row_keys-redate.diff` (35 insertions, 3 deletions,
comment-only). The reason is the classifier:
`tools/receipt_mode.py:310-311`, read in this worktree 2026-10-24 (blob
`da6d4507d1ea`, byte-identical to the live tree's):

```python
    for p in paths:
        if p.startswith(PERCEPTION):
            reasons.append(f"FULL: {p} is under {PERCEPTION} (the replay arm's subject)")
```

**A path PREFIX, with no content awareness.** A comment-only diff under
`perception/` is a FULL receipt: five gates and a Tier A outage, for three
deleted lines of prose. 274 touches `perception/` for real and carries the
re-date there. Note the honest consequence: until 274 lands, the repo's own key
module carries a figure that is wrong by three orders of magnitude, and this
file is the only place that says so.

---

## 8. The mutants

The build agent's harness is at
`/home/ryan/b272/scratch/agent-a/mutate.py` (sha256
`fb178c3e6ebee473612570419061914aa108574a143066eeef981705821df229`, read here
2026-10-24 18:58Z). It satisfies the repo's mutation rules in its own code:
runs the UNMUTATED files first and asserts green, asserts an anchor count of
**exactly 1** before writing, drops every `__pycache__` and pushes mtime
forward 120 s around each write (a same-size reverse-apply inside one mtime
second serves a stale `.pyc`), restores from a saved copy and asserts the
sha256 matches before moving on, and runs green again after every restore.

**EIGHT mutants cover the nine arms** -- M6 covers both empty-store arms
through one selector -- and the arm each one reds:

| mutant | the change | arm |
| --- | --- | --- |
| M1 | drop the recency term (always OPEN while unclosed) | 5 |
| M2 | join the pair on `at` instead of `since` | 2 |
| M3 | compute the span through `_age_s`, which clamps at 0 | 4 |
| M4 | a 0.0 instead of absent when `at` will not parse | 3 |
| M5 | a bare `60.0` instead of a multiple of the cadence | 6 |
| M6 | an empty store reads `recovered` instead of `none` | 7 and 8 |
| M7 | `/api/health` builds its own line | 9 |
| M8 | read `last_fresh_ts` as the primary start | 1 |

A ninth mutant was reported in the hand-off (blanking `stale_basis`) and was
DISCARDED rather than counted: it produced a `SyntaxError` and rc 4, which is a
broken file and not a red. A mutant that cannot run is not a mutant.

**THE MUTATION RUN'S OUTPUT IS NOT IN THE TREE, and that is a gap I am naming
rather than papering over.** `bench/272/` holds the suite log and the dry runs;
it holds no mutation log. The harness is in a per-agent scratch directory, which
is not a commit, so the "nine arms, each red under a named mutant" claim rests
on the build agent's report plus this harness's source, which is reproducible
but is not a receipt of a run. **I did not re-run it**: my brief forbids pytest
on this box for this task, the suite being already receipted. Whoever lands 274
should either run the harness with its output committed under `bench/274/` or
treat this row as unverified.

Both files are at their committed contents now (`git status --porcelain` empty
over the whole worktree before this file was written), so the restore held.

---

## 9. Step 4: what six hours cost

The step-4 measurement was taken by an agent on this box at 2026-10-24
08:2x-08:3xZ and its full report, with all 25 raw query outputs, is beside this
file's artefacts (section 19). **Every figure quoted in a sentence below was
RE-RUN here, 18:50-19:15Z, because the store is live and a denominator belongs
in the same call as the sentence that uses it.** Where the re-run differs, both
readings are shown and the difference is attributed to the table growing, not to
an error, unless section 16 or 17 says otherwise.

### 9.1 The window, and the three instruments that disagree about its ends

**THE PUBLISHED BOUNDARIES ARE THE STORE'S** (the brief's first amendment).
Measured-here off the closing row:

```
SELECT json_extract(json,'$.since'), json_extract(json,'$.at'),
       json_extract(json,'$.was'), json_extract(json,'$.seq'),
       json_extract(json,'$.etag'), ts
  FROM ledger WHERE json_extract(json,'$.event')='camera_recovered'
   AND json_extract(json,'$.since')='2026-10-23T22:57:25.524Z';
-- 2026-10-23T22:57:25.524Z | 2026-10-24T04:59:42.437Z | frozen |
--   5542031 | "beb54217-j5542031" | 2026-10-24T04:59:42.444Z
```

`$.at` minus `$.since` is **21,736.913 s = 6 h 02 m 16.913 s** (measured-here),
and that is the published duration. **Four other instruments answer the same
question and none of them is blended into it**: perception's
`$.last_fresh_ts` on the fault rows, 2026-10-23T22:57:25.521Z (measured-here);
the Pi's last frame, 22:57:15Z (relayed); the uptime-derived app start,
04:59:47.966Z (agent-measured, from the Pi); and the first successful fetch,
04:59:50.380Z (measured-here, and section 10's subject).

Every count in this section is cut on the store's pair
(`ts >= '2026-10-23T22:57:25.524Z' AND ts <= '2026-10-24T04:59:42.437Z'`,
string comparison, no date function on the column). The control is the
EQUAL-LENGTH window immediately before it:
`ts >= '2026-10-23T16:55:08.611Z' AND ts < '2026-10-23T22:57:25.524Z'`.

**TWO THINGS ARE UNRESOLVED AND ARE NOT SMOOTHED.**

1. **The 10.524 s between the Pi's 22:57:15Z and perception's `last_fresh_ts`
   22:57:25.521Z.** Two instruments on two hosts with no measured offset. What
   can be said: the Pi publishes **no per-branch last-frame timestamp** --
   `camera_detail.branches` carries exactly `frames`, `hz`, `stalled`,
   `empty_pulls` per branch and no stamp -- so `/status` could not attribute the
   gap to a branch even if it had been captured before the restart. The two
   branches do drift (`jpeg_sink` 186,155 frames at 13.59 Hz against
   `lores_sink` 186,380 at 15.21 Hz, 225 frames apart, agent-measured), so a
   branch mismatch is the SHAPE of the discrepancy -- but no evidence for it was
   measured, and the old app's counters died with the app.
2. **The +5.529 s between the store's `$.at` and the app's own start.** Section
   10 resolves which of the two is measuring the wrong event, and it is not the
   one this box first blamed (section 16, item 3).

### 9.2 Sight stopped completely -- a total stop, not a degradation

Measured-here, three populations in one call:

| event | in the stall | in the control | all-time |
| --- | --- | --- | --- |
| `object.enter` | **0** | 2,332 | 131,824 |
| `object.re_mint` | **0** | 10,797 | 244,565 |
| `object.leave` | 23 (the tail, below) | 3,312 | 197,394 |
| `person.enter` | **0** | 82 | 6,726 |
| `gist_call` | **0** | 363 | 47,244 |
| `sev_call` | **0** | 2,711 | 130,194 |
| `tick_summary` | **362** | 363 | 54,145 |
| `camera_fault` | **2,160** | 0 | 26,554 |
| perception rows, any event | 2,907 | 21,918 | 979,140 |

**THE WRITER WAS ALIVE AND THE SUBJECT WAS DEAD.** `tick_summary` at 362
against 363 is the control that did NOT move: the tick ran at full cadence the
whole six hours and wrote its minute summary throughout. Every vision quantity
is zero in a window where perception wrote 2,907 rows. `perception.service`
started 2026-10-23 20:49:51 UTC and one child spanned the window
(`NRestarts` unchanged, agent-measured), so no restart boundary is in play.

The 23 `object.leave` rows are the only vision-shaped rows inside, and they are
dying tracks timing out, not sight: every one falls between +1.635 s and
+53.425 s of `since`, the last at 22:58:18.949Z. **After 22:58:18.949Z the next
vision row of any kind is 04:59:50.627Z -- a 21,691.678 s gap with no vision
row at all** (measured-here, both ends read in the same call as the
subtraction).

The frame counter did not advance once. Across all 2,160 fault rows of this
outage: **1 distinct `$.last_seq`, value 5,542,031; 1 distinct `$.last_etag`;
1 distinct `$.last_fresh_ts`; 1 distinct `$.state`, `frozen`; `$.dark_s` min =
max = 0.0** (measured-here, one query).

The control is a MOVING control and the zeros are zeros rather than absences:
the same writer wrote 21,918 rows in the control window, and `camera_fault`'s
own control is 0 in a window where perception was busy.

### 9.3 The robot told him

Turns by `(role, source)`, measured-here:

| role | source | in the stall | in the control |
| --- | --- | --- | --- |
| assistant | NULL | 1 | 15 |
| user | voice | **1** | 8 |
| user | overheard | 2 | 23 |
| user | social | 0 | 4 |
| user | presence | 0 | 2 |
| user | NULL | 0 | 1 |

**His turns by the rule (`source IN ('voice','web')`): 1 of the stall's 4
`turns` rows, against 8 of 53 in the control and 4,593 of 11,000 all-time.**
The four rows in order, with the one `console` row that precedes them:

```
04:37:27.858Z  console   robot_action  action=unmute  muted=0
04:37:42.941Z  user/overheard   speaker_1  "Why are you sleeping?"
04:37:45.517Z  user/overheard   speaker_1  "You should have seen me."
04:37:58.452Z  user/voice       speaker_1  "Reachy, are you there?"
04:38:01.758Z  assistant  spoken_ms 7020
    [EMOTION:thinking] [LOOK:ryan] Yeah, I'm here. [EMOTION:angry] Been
    sitting in the dark, though — my camera's been out for five and a half
    hours.
```

The arithmetic on that sentence, each term measured-here in the same call:

- elapsed since `$.since` at 04:38:01.758Z: **20,436.234 s = 5 h 40 m 36.2 s**,
  so "five and a half hours" understates it by **636.2 s = 10 m 36.2 s**.
- from the sentence to the **first successful fetch** (04:59:50.380Z):
  **1,308.622 s = 21 m 48.6 s**.
- from the sentence to the closing ROW (04:59:42.437Z): 1,300.679 s =
  21 m 40.7 s. Two different ends, 7.943 s apart, and section 10 says which one
  is the camera's.

**It is the robot's utterance and not an instrument**, and it is not treated as
one anywhere in this file.

Three things this does NOT establish, each refused on purpose:

- **`speaker_1` is a LABEL, not a person.** No presence claim is made from it.
  There are **0 `person.enter` rows in the window** against 6,726 all-time --
  perception was blind, so the field that answers presence could not answer.
  Whether he was in the room is his word, and this file does not need it.
- The 2 `overheard` rows are counted SEPARATELY per the rule and are not
  attributed to him. Note that the `speaker` column reads `speaker_1` on all
  three user turns, the `voice` one included, so the label does not discriminate
  either.
- **The bench exclusion is a no-op here and I say so rather than implying it
  filtered something.** The stall window holds one `session_id` (`reachy`, 4
  rows); the control holds TWO (`reachy` 51 and `reachy-iv` 2, the inner life's
  own session). Neither is a bench session, so the rule's filter removes nothing
  from either window -- which is a different sentence from "there is only one
  session", and section 16 item 15 carries the correction.

That `console` row is **the only `console` row in the six hours** (1 against 5
in the control and 3,986 all-time), it is an `unmute`, and it lands **15.1 s
before the first overheard line**. He came to the robot, unmuted it, asked, and
was told.

### 9.4 The fault cadence, per hour

Population: the 2,160 rows carrying this outage's `$.since` (0 of 26,554 fault
rows have a non-`text` `since`). Measured-here:

| UTC hour | rows | s/row |
| --- | --- | --- |
| 2026-10-23T22Z | 14 (partial, from 22:57:40.751Z) | -- |
| 2026-10-23T23Z | 357 | 10.084 |
| 2026-10-24T00Z | 359 | 10.028 |
| 2026-10-24T01Z | 358 | 10.056 |
| 2026-10-24T02Z | 358 | 10.056 |
| 2026-10-24T03Z | 358 | 10.056 |
| 2026-10-24T04Z | 356 (partial, to 04:59:36.312Z) | -- |

**10.058 s/row over the whole outage**, 21,715.561 s across 2,159 intervals
(section 1.4 for why the denominator is intervals). Control: **0** fault rows,
shown non-zero on the same writer in the same window.

### 9.5 A fresh app, not a recovered pipeline

The ETag's **salt** is the app-instance discriminator and it changed:
frozen `beb54217-j5542031` -> `a49a76fe-j188564` (agent-measured from the Pi,
two reads through two different surfaces; both camera reads were HEAD and no
frame body was fetched). A recovered pipeline would have continued from
5,542,031; instead the counter restarted under a new salt. 15.005 fps by the
lifetime mean and 14.97 fps across the 160.94 s between the two Pi reads -- a
moving control on the Pi's side.

### 9.6 The Tier A coincidence: NO CAUSAL PATH CLAIMED AND NONE MEASURED

| | window | duration |
| --- | --- | --- |
| the camera stall (the store's pair) | 22:57:25.524Z -> 04:59:42.437Z | 21,736.913 s |
| the FULL receipt's Tier A outage (relayed) | 22:08:48Z -> 23:31:05Z | 4,937 s |
| overlap | 22:57:25.524Z -> 23:31:05Z | 2,019.476 s |

- overlap / stall = **9.29 %**; overlap / outage = **40.90 %**
- the stall began **2,917.524 s (48.6 min) after** the outage began
- the stall ran on **19,717.437 s (5.477 h) after** Tier A came back

**The relayed Tier A bounds check out against the store**, measured-here. The
key read matters: `model_gateway` rows hold `json` as a STRING, so the first
run of this query with a single `json_extract` returned **0 rows of 156** and
would have read as "no Tier A row exists" (section 17.1). Unwrapped once:

```
SELECT COUNT(*), SUM(CASE WHEN json_extract(json_extract(json,'$'),'$.error')
                              ='TierUnavailable' THEN 1 ELSE 0 END)
  FROM ledger WHERE source='model_gateway'
   AND json_extract(json_extract(json,'$'),'$.tier')='a'
   AND ts>='2026-10-23T22:08:48Z' AND ts<='2026-10-23T23:31:05Z';
-- 42 | 42
```

**42 of 42 `tier='a'` rows inside the outage carry `TierUnavailable`; 0 of the
20 in the preceding 40 minutes do.** Last OK before 22:07:11.456Z, first
`TierUnavailable` 22:09:11.660Z, last 23:29:21.044Z, first OK after
23:31:31.812Z with `total_ms` 10,230.215 (a cold load against ~1,000 ms
neighbours). So the store brackets the start in (22:07:11.456Z, 22:09:11.660Z]
and the end in [23:29:21.044Z, 23:31:31.812Z), and both relayed figures fall
inside their brackets. A census on `$.event` over those rows returns **156 of
156 NULL** -- it classifies nothing, and that is said rather than reported as a
zero; the keys that discriminate are `$.tier` and `$.error`.

**The two subjects are different machines**: the camera is a GStreamer pipeline
in the body app on the Pi at 192.168.88.2, and Tier A is a container on gx10-1.
Nothing here tests whether either touched the other. The stall's start sits
inside the outage and its end sits 5.5 h outside it; that is a coincidence with
a stated overlap and nothing more. One adjacent fact, as a fact: his turn at
04:37:58Z fell 5 h 07 m after Tier A was back, so the engine was available when
he finally asked.

### 9.7 The ratio is the per-tick-over-edge shape, and the honest denominator

**26,554 fault rows against 39 recovered rows all-time = 680.9:1**, over 47
outages: the fault side writes **565.0 rows per outage** where the recovery side
writes **0.83**. In this one stall it was 2,160 to 1.

The code names that shape twice and **both times about a DIFFERENT row**, never
about `camera_fault`:

- `perception/src/perception/row_keys.py:405-407` -- "the OPENING edge is the
  existing `swallowed_exception` row, now written ONCE per outage (and again if
  the failure class changes) instead of once per attempt."
- `perception/src/perception/tick.py:1296` -- "Once per distinct reason, not
  once per tick", on `app_restart_suppressed`.

(Both read in this worktree 2026-10-24; blobs `8678bea5a363` and
`a453a5846d1c`, byte-identical to the live tree's.)

**`camera_fault` is a CADENCE row by design** -- `due_report()` returns a row
the first time a fault is seen and then once per cadence while it lasts -- so a
census counting fault rows is counting ticks-under-fault. **The only honest
denominator for "how many outages" is
`COUNT(DISTINCT json_extract(json,'$.since'))` = 47, of which 39 closed.** No
new row and no new key were written to reach any of this.

### 9.8 Not unusual in kind

Ranked by `$.at - $.since` over the 39 closed outages, measured-here:

```
26.234 h  2026-10-06T22:58:11.051Z -> 2026-10-08T01:12:14.541Z  frozen
22.532 h  2026-10-03T23:03:20.100Z -> 2026-10-04T21:35:16.645Z  frozen
 6.038 h  2026-10-23T22:57:25.524Z -> 2026-10-24T04:59:42.437Z  frozen  <- this one
 5.327 h  2026-09-13T11:21:09.074Z -> 2026-09-13T16:40:47.734Z  error
```

**Third-longest of 39, and the shortest of the three multi-hour frozen
outages.** All three of the long ones are `frozen`, which is section 10's
finding from the other side.

### 9.9 Looked for and did NOT find -- each absence with its denominator

Measured-here unless marked:

| looked for | found | denominator |
| --- | --- | --- |
| `camera_stalled` rows, any source, all-time | 0 | 2,920,509 ledger rows |
| `camera_wayback` rows, any source, all-time | 0 | 2,920,509 ledger rows |
| `stalled_for_s` on any `camera_recovered` row | 0 | 39 recovered rows |
| `blind_for_s` on any `camera_recovered` row | 0 | 39 recovered rows |
| `app_restart_requested` / `_suppressed` in the window | 0 | 2,160 ticks under fault |
| `person.enter` in the window | 0 | 6,726 all-time |
| `wake` in the window | 0 | 587 all-time |
| ERROR or ABORTED `runs` in the window | 0 | 218 ERROR and 1,101 ABORTED all-time |
| any `runs` row inside the Tier A outage | 0 | 16,565 rows in `runs` (see 17.2) |
| a `state` row tracking camera health | 0 | 462 state rows; the 1 matching `%camera%` is a curiosity |
| an `integration` row naming the camera | 0 | 22 integration rows in the window |
| a NULL bucket in perception's `$.event` census | 0 | 979,343 rows, 41 named events |

Three of those rows need their instrument named, not just their count:

- **The 0 `runs` rows inside the Tier A outage is not the discriminating
  reading.** An idle hour reads the same. The row that discriminates is the
  42-of-42 `TierUnavailable`, not the zero.
- **The `integration` absence was NOT established by a key census.** `$.event`
  is NULL on 22 of 22 and `$.kind` does not exist on those rows; the keys that
  discriminate are `$.integration` (18 rows: briefing 6, home_assistant 6,
  roon 6) and `$.job` (4: briefing_fetch 2, briefing_summarize 2). The zero
  above is `json LIKE '%camera%'` over the whole row -- 0 of 22 -- which is the
  wider instrument and the right one for "does anything here name the camera".
- `app_restart_*` all-time is **3 rows**, newest 2026-09-14, and the one request
  reads `$.why = "camera dark >= 120 s"`. Section 11 is why that path left no
  row at all this time.

### 9.10 Two extras for the record

**The robot is already carrying a question about this, written five days before
the stall.** `state` key `curiosity.does-the-camera-failure-while-the-robot-remained`,
writer `mind.residents`, `created_at` 2026-10-18T19:00:00.000Z, `status` open,
`spikes` 0, `log` 0 entries:

> "Does the camera failure, while the robot remained 'blind' but functional for
> voice interaction, prove that visual data is not strictly required for
> maintaining a coherent social presence with children?"

It has **never been touched since it was created**: `last_touched_ts` is
1792350000.0 (= 2026-10-18 19:00:00 UTC) and `last_decay_ts` is
1792867811.73345 (= 2026-10-24 18:50:11 UTC), both REAL epoch seconds and not
ISO text. Its `updated_at` column reads 2026-10-24T18:50:11.845Z, which is the
DECAY pass's write and not a revisit, so it is not reported as one.
`salience` read **0.406018** at 18:51Z here against 0.4353 at 08:2xZ
(agent-measured) -- it decays, so the figure carries its stamp or it means
nothing.

**The only lever was his, and that is section 13.**

---

## 10. FINDING A: `camera_recovered.$.at` is the fault state clearing, not the camera's return

This outlived the brief and is 274's to fix. It is the reason 272 ships no
duration field and the reason the rendered line says "row span".

### 10.1 The order, to the millisecond

Measured-here, one query over `source='perception'` across
04:59:36.000Z-05:00:00.000Z:

```
04:59:36.312Z  camera_fault           state=frozen  seconds=21730.789
04:59:42.299Z  swallowed_exception    exc_type=ConnectionRefusedError
04:59:42.437Z  camera_recovered       since=...22:57:25.524Z  seq=5542031
                                      etag="beb54217-j5542031"   (row ts .444Z)
04:59:47.966Z  the NEW app starts                 (agent-measured, from the Pi)
04:59:50.380Z  the first successful fetch         (head_fetch_recovered.$.since)
04:59:50.627Z  object.re_mint -- the first vision row in 21,691.678 s
04:59:50.640Z  head_fetch_recovered   fail_class=refused  seconds=8.083  attempts=5
04:59:50.720Z  start_pose.sealed_at               (agent-measured, from the Pi)
```

`camera_recovered` was written **138 ms after the refusal was logged** -- 140 ms
after the refused fetch's own stamp, which `head_fetch_recovered.$.since` puts
at 04:59:42.297Z -- and
**5.5 s before the app that serves the camera had started**, carrying the FROZEN
seq and the FROZEN salt. That is the fingerprint: no fresh frame had been seen.

### 10.2 The mechanism, read in the tree that ran it

`CameraHealth._recompute`, `perception/src/perception/ingest_head.py:1422-1437`
(blob `e297885a8e4b`, worktree copy byte-identical to the live tree's, read
2026-10-24):

```python
        state, since = CAMERA_OK, None
        if self._dark_since is not None and (now - self._dark_since) >= self._cfg.dark_after_s:
            state, since = CAMERA_DARK, self._dark_since
        elif self._error_since is not None and (now - self._error_since) >= self._cfg.dark_after_s:
            state, since = CAMERA_ERROR, self._error_since
        elif (
            self.last_fresh_mono is not None
            and self._dark_since is None
            and self._error_since is None
            ...
```

**The frozen branch is gated on `_error_since is None`.** When the app was
stopped the fetch began failing and `_error_since` was set, which LOCKS THE
FROZEN BRANCH OUT -- while the error branch's own 15 s (`dark_after_s`) had not
elapsed, so it was not armed either. With dark, error and frozen all
unavailable, `state` falls through to its initialiser `CAMERA_OK` at `:1423`,
and `perception/src/perception/tick.py:1271` --
`if health.state == CAMERA_OK and self._camera_was != CAMERA_OK:` -- writes the
recovery row. The error ran 8.083 s, so the 15 s window never elapsed and **no
`camera_error` fault row was ever written either**: the whole outage reads
`frozen`, 2,160 of 2,160, with no `error` fault row to its name.

### 10.3 The closed census: 24 FALSE of 39

A recovery is FALSE if the row's `$.seq` equals the `$.last_seq` of the newest
`camera_fault` row sharing its `$.since` -- equal means no new frame was ever
seen. NULL on either side is UNDETERMINED, not false. **39 of 39 rows joined**,
so the denominator is whole. Measured-here:

| `$.was` | FALSE (seq never moved) | real (seq moved) | undetermined |
| --- | --- | --- | --- |
| `frozen` | **4** | 0 | 0 |
| `dark` | 3 | 0 | 1 |
| `error` | 17 | 10 | 4 |
| **total of 39** | **24** | **10** | **5** |

```
WITH lastf AS (SELECT json_extract(json,'$.since') s,
                      json_extract(json,'$.last_seq') last_seq,
                      ROW_NUMBER() OVER (PARTITION BY json_extract(json,'$.since')
                                         ORDER BY id DESC) rn
                 FROM ledger WHERE json_extract(json,'$.event')='camera_fault'),
     rec AS (SELECT json_extract(json,'$.since') s, json_extract(json,'$.was') was,
                    json_extract(json,'$.seq') seq
               FROM ledger WHERE json_extract(json,'$.event')='camera_recovered')
SELECT r.was,
       CASE WHEN r.seq IS NULL OR f.last_seq IS NULL THEN 'undetermined'
            WHEN r.seq=f.last_seq THEN 'STALE seq' ELSE 'new seq' END, COUNT(*)
  FROM rec r JOIN lastf f ON f.s=r.s AND f.rn=1 GROUP BY r.was, 3;
```

**All 4 of 4 `frozen` outages in this store ended with a false recovery. No
frozen camera in this store has ever come back on its own**; every one was
closed by the app going away. And at most **10 of the 31 `error` rows** have a
boundary that is really the camera's return, which is what killed the
`blind_for_s` spec: the field would have landed on 31 rows of which 17 are
refuted and 4 unreadable.

**TWO INDEPENDENT-LOOKING READINGS OF THIS AGREE EXACTLY AND THAT IS NOT
CORROBORATION.** The step-4 agent and the build agent each ran this census and
each got 24/10/5 with the same by-state split. Both rest on the SAME frame
counter, so they share an input: that is REPRODUCTION. Agreement among
instruments sharing an input is not corroboration, and the honest claim is that
the census is reproducible, not that it is confirmed by a second route. A second
route exists and was not taken: `head_fetch_recovered` is the row that knows
when fetches came back, and 274 owns both the repair and the field.

### 10.4 What it does to the figure 272 publishes

For this stall the row's span is 21,736.913 s against a fetch-measured
21,744.856 s: the row under-reports by **7.943 s, 0.0365 %**. **Trivial in
size, wrong in KIND** -- the right-hand boundary is an artefact of the way back,
and for the 4 frozen outages it is always the app stop. What the console does
with that is section 2's contract, unchanged by this finding: it is the reason
for it.

---

## 11. FINDING B: the existing automatic recovery could not have fired

`perception/src/perception/ingest_head.py:1768-1769`, read in this worktree
2026-10-24:

```python
        if health.state != CAMERA_DARK:
            return None
```

All 2,160 fault rows of this stall read `state='frozen'` with `dark_s` **exactly
0.0** (min = max = 0.0, measured-here, one query). **It returned None on all
2,160 ticks.** That is also why there is no suppression row to find: `consider()`
returns before it builds an outcome, so the denominator is 2,160 ticks with
**0 requested and 0 suppressed**, and that zero is a zero by mechanism rather
than by absence of a writer.

All-time the one automatic lever covers `dark`, which is **4 of 47 outages and
55 of 26,554 fault rows** (measured-here). That is the figure the brief's third
amendment asked results to carry for Ryan, and it is why 275's trigger is every
fault kind rather than `dark`.

---

## 12. FINDING C: the state distribution, which this box had INVERTED

One row per outage keyed on `$.since`, and the closing rows' own `$.was`
(measured-here, section 1.5's query):

| | `error` | `frozen` | `dark` | total |
| --- | --- | --- | --- | --- |
| outages (newest fault row per `$.since`) | **39** | 4 | 4 | 47 |
| closing rows (`camera_recovered.$.was`) | 31 | 4 | 4 | 39 |
| unclosed (no closing row) | **8** | 0 | 0 | 8 |

**All 8 unclosed outages are `error` ones; `frozen` and `dark` are 4-of-4
closed.** So the two defects are in two different states:

- `error` outages sometimes end with NO closing row at all (8 of 39), which is
  the console's `stale` state's whole reason for existing.
- `frozen` outages always end with a FALSE closing row (4 of 4).

Both are 274's. Neither is chased here, per the brief's second amendment ("WHY
8 OUTAGES END WITH NO RECOVERED ROW ... is NOT chased in 272"), and the
2026-10-19 cluster (five consecutive unclosed outages, 00:52 to 12:05Z) is the
evidence 274 starts from.

This box asserted the opposite of the first row of that table, mid-build,
without measuring it. Section 16, item 1.

---

## 13. Decision 109 is ANSWERED, and what that does to this landing

272 was built and receipted under an OPEN decision 109 ("who owns the
recovery"), which is why `tools/camera_wayback.sh` is wired to nothing and why
the brief forbade a live run. **Ryan answered it while this receipt was
running.** His words, from `docs/RYAN-DECISIONS.md` on origin (`53ba6665`,
2026-10-24 11:42:42-07:00 = 18:42:42Z, one minute after this receipt's DONE):

> "the camera is already fixed. I would prefer the boxes do any fix themselves"

and on 110, "gx10-1 may use sudo if it has access". CLAUDE.md's Pi line is
amended in the same push and **brief 275 builds the ladder** (the app way back
first, `sudo -n systemctl restart reachy-mini-daemon` second from gx10-1's own
Pi login, a bound chosen from the 47-outage census, one row per rung, attempts
per hour bounded).

So the sentence this file would have carried an hour ago -- "the live run waits
on an open decision" -- is already stale, and what stands in its place is:

- **The tool stays wired to nothing in 272.** Nothing here was re-pointed on the
  strength of a decision answered after the receipt; 275 owns the trigger, the
  bound and the allowlist, and 275 is built on top of 274.
- **The root-reachability reading the brief called "RYAN'S to read" is now
  275's step 0** and is still not taken here: no `sudo` by any route in this
  task, a probe included. It became this box's only on **his own word, not on a
  relayed reading of it**: 275 carries two amendments 2 minutes apart, the first
  withdrawing a root grant the planning session had read into "I would prefer
  the boxes do any fix themselves" (this box refused that reading three times
  and was upheld on the record), the second quoting Ryan's answer to 110 -- "no,
  you understood my answer. gx10-1 may use sudo if it has access". Only Ryan
  changes a worker's boundary, and the sequence is in the brief because the
  first reading was nearly acted on.
- **275 step 1 cites this file's census** ("over the 47 outages (distinct
  `$.since`, results 272's query)"), so section 9.7's denominator and section 12's
  distribution are load-bearing for the next brief. Both are re-run here rather
  than relayed.

One thing worth stating for 275's author: **its "Why" says the 2026-10-23 stall
was "`error` then `frozen` and never `dark`".** Measured-here, this outage has
**0 `camera_fault` rows with `state='error'`** -- 2,160 of 2,160 are `frozen`,
one distinct value. If the camera did pass through an error state it left no
fault row saying so, which the mechanism in section 10.2 explains (an error
shorter than `dark_after_s` 15 s writes no row at all). The "never `dark`" half
is confirmed: `dark_s` is 0.0 on every row.

---

## 14. The receipt: three arms, one push

**THE HISTORY BELONGS IN THE FILE**, so all three arms are here, including the
one that measured nothing.

### 14.1 `gates272` -- green, then the push REFUSED

LIGHT GREEN on tree `70f1189e`, HEAD `f7e96aea`, DONE 09:46:57Z.

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
GATE lint exit 0  09:34:46Z -> 09:34:51Z
GATE test exit 0  09:34:51Z -> 09:46:56Z
RECEIPT end 09:46:57Z  sum-of-exits 0 over 2 gates: lint 0 test 0
10253 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 632.16s
5 passed, 2 skipped, 10280 deselected, 2 warnings in 89.13s
```

Then `--push` refused, exit 5: *"origin/main is not an ancestor of HEAD -- it
moved"*. The refusal was right and **the cause was not what was relayed**: four
docs-only commits had landed on origin BEFORE the arm, not during the gates.
Measured-here (section 16, item 11):

```
20808671  2026-10-24T08:19:19Z  271 DONE on gx10-2
c1abd841  2026-10-24T08:38:49Z  272 amendment: blind_for_s ...
294e0796  2026-10-24T08:41:06Z  272: no duration field ships ...
1f54f5d1  2026-10-24T09:32:29Z  published e019089b (271 live) ...
```

All four are docs-only and touch **six distinct files, every one under `docs/`**
(CURRENT.md, HANDOFF-PLANNING-SESSION.md, RYAN-DECISIONS.md, tasks/272,
tasks/274, architecture/personality.md). The receipted HEAD `f7e96aea` was
committed at 09:34:25Z on top of `e019089b` (08:17:49Z), so **its base was
already four commits behind origin when the arm started at 09:34:33Z**, and
`git log --since 09:34:33Z --until 09:46:57Z origin/main` returns **nothing**:
zero commits landed inside the gate span.

### 14.2 `gates272b` -- LOST MEASUREMENT, and it is not a red

Armed 09:48:51Z on the rebased tree `992616e0`, HEAD `b073e1e2` (parent
`1f54f5d1`, so the rebase was real). Lint exit 0 at 09:49:01Z.

**THE BOX LOST POWER AT 10:00:00Z** and stayed down 8 h 21 m. The arm's own
reading, re-run here at 19:02Z:

```
tools/arm_watcher.sh --status --unit gates272b --task 272 \
  --log /home/ryan/bench-archive/272/gates272b.log
LOST MEASUREMENT  unit=gates272b state=inactive lines=24
  the unit is gone and wrote no terminal line: its manager died or the log was cut
EXIT=1
```

That is the correct reading and **not a red**: the unit is gone and wrote no
terminal line, because the user manager it was a child of died with the box. Its
`receipt.txt` is 1,675 bytes and stops after `census before test` -- no
`GATE test exit` line was ever written.

**It was closer to green than the relay said.** Its `test.log` holds
`10253 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 638.41s`
at line 1,199 -- the same counts as `gates272` on the rebased tree -- and the
file's last lines are the replay gate's own header and three dots. So the main
suite had FINISHED at about 09:59:39Z and the invocation running when the power
went was the replay gate, which takes 89-105 s. The box died roughly 20 s into
the last gate of a green run (section 16, item 17).

**Ryan's word on the gap, relayed:** "the power was off". The evidence, re-run
here:

```
journalctl --list-boots
 -1  158e982f...  Thu 2026-10-22 08:16:32 UTC  Sat 2026-10-24 10:00:00 UTC
  0  71f733f2...  Sat 2026-10-24 18:21:02 UTC  (current)
```

- the previous boot ends at **exactly 10:00:00 UTC**; the new one begins
  18:21:02 UTC by `journalctl` and 18:20:56Z by the kernel's own `--since`
  stamp in `gates272c`'s receipt -- two instruments 6 s apart, both named.
  **Down 8 h 21 m 02 s** by the first, 8 h 20 m 56 s by the second.
- `last -x` records **no `shutdown system down` entry** between the Oct 22 boot
  and the Oct 24 one -- and the same instrument DOES print such rows for the
  clean shutdowns of Oct 22 08:15, Oct 18 03:12, Oct 12 20:06 and Oct 8 01:45,
  which is the positive control that makes its silence a reading.
- **0 error-priority lines** in the final ten minutes
  (`journalctl -b -1 -p err --since 09:50:00 --until 10:00:01` -> `-- No
  entries --`) against a window that holds **20 lines in all**.
- **0 kernel-fault lines** in the same window and **0 shutdown-intent lines in
  the whole boot** -- but only under tightened, case-sensitive, anchored
  patterns, each with a positive control. **Run as they were relayed those two
  zeros are a 1 and a 7, both false positives**: the patterns, the text they
  matched, the denominators and the controls are in **section 16, item 12**,
  because the figures were published before they were tightened.
- the last line of boot -1 is `sysstat-collect.service` finishing at
  10:00:00 -- a minute-granularity timer, mid-stride.

### 14.3 `gates272c` -- LIGHT GREEN, and the push

Armed 18:28:14Z on tree `9895d3c6`, HEAD `a929547d`. Receipt 18:28:19Z ->
18:41:03Z. The verdict file is 4,640 bytes, the smallest non-trivial file in
its output directory, and it is the record:

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
        infrastructure, and nothing collected only by test-overlay
span: 15 path(s) (origin/main..HEAD)
dirty-lines-before 0
import-site: 4 of 4 resolved inside /home/ryan/b272/wt, 4 expected
GATE lint exit 0  2026-10-24T18:28:19Z -> 2026-10-24T18:28:25Z
  anchored-FAILED 0  anchored-ERROR 0
GATE test exit 0  2026-10-24T18:28:25Z -> 2026-10-24T18:41:02Z
  MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s -- this receipt's
  own pytest was SEEN by the tracked matcher, so the ten bracket zeros are
  readings and not arithmetic
  anchored-FAILED 0  anchored-ERROR 0
  10273 passed, 17 skipped, 17 deselected, 1 xfailed, 253 warnings in 649.01s
  5 passed, 2 skipped, 10301 deselected, 2 warnings in 105.29s
dirty-lines-after 0
nvrm-in-window 0  (window 2026-10-24T18:28:19Z -> now)
  nvrm-zero-check: 0 kernel lines in-window; 1414 since boot by the SAME
  --since mechanism
gpu 94 %, 36.30 W
RECEIPT end 2026-10-24T18:41:03Z sum-of-exits 0 over 2 gates: lint 0 test 0
```

**The suite moved by +20 passed and +1 skipped** against `gates272`'s 10,253/16,
and **not one of those 21 is 272's** -- reconciled per file, because a suite
delta attributed to the wrong landing is a figure that will be cited against the
wrong change:

```
git show c124382a -- tests/ | grep -c '^+def test_'   -> 21   (and 0 removed)
git show a929547d -- tests/ | grep -c '^+def test_'   ->  9   (and 0 removed)
```

272's nine arms were ALREADY inside `gates272`'s 10,253: that receipt ran on
`f7e96aea`, whose parent is `e019089b` (08:17:49Z). The 21 that arrived between
the two receipts are gx10-2's, from `c124382a` (08:38:49Z, 260's second
amendment): `tests/rules/test_260_window_base_is_the_rooms_end.py` is a new file
with 21 test functions. 10,253 + 16 + 21 = 10,290 = 10,273 + 17, with no
remainder, and `git log e019089b..a929547d -- tests/` names exactly two commits
(those two), so **by that arithmetic** 20 of the 21 pass and 1 skips on this
box. That last clause is an attribution from the totals, not a per-test read:
nothing here ran pytest. The 17 deselected is the `-m "not replay and not live"` figure on
the gate's FIRST pytest, which is the live set PLUS the replay-marked tests and
is **out of scope by count**, per the receipt's own rule; `make test-live` runs
the live set on purpose with the engine up. The skip set the gate names itself:
`rules/test_perception_sev.py:81 needs cv2` leaves 34 tests uncollected by
`make test` (they run under `make test-overlay`), and the two other declared
module-skips IMPORT here, so their 6 and 11 tests are inside the total.

**A fresh output directory was required for the third arm.** `four_gates.sh`
refuses an occupied `<OUT>/gates` with **exit 93** and has deliberately no
`--force`: the guard this box built in results 251 section 17, whose own text
cites results 251 section 13.9(a) -- gates251c's FULL `test.log` lost under an
overwrite, "seventy minutes of Tier A outage that no re-run reproduces". The
dead run's evidence in `/home/ryan/bench-archive/272/gates/` and `272b/gates/`
is intact because of it, which is the whole of why section 14.2 could be
written at all.

**Pushed**: origin/main `a929547d`, tree `9895d3c6`, verified at origin by the
gate at 18:41:40Z (relayed) and re-verified here at 19:06Z --
`git merge-base --is-ancestor a929547d origin/main` exits 0 after a fetch, which
is what "landed" means. Both windows released. The window take was
`refs/push-take/receipt-done-gx10-1-1792871592`, held to its ceiling because the
receipt was green.

**No outage, and the log says why that is not a zero:** *"a LIGHT receipt has no
stop and no serve line, so there is no window to cost. NOT ZERO -- not measured,
because nothing was taken away. Tier A served throughout."* **That last clause
is the wrapper's and it checks out, but its own pre-state line does not say so:**
the pre-state read `running TierA=000` at 18:28:17Z, where both of the morning's
arms read `running TierA=200` -- the container up and the port not answering,
7 m 21 s after a cold boot. The store settles it, measured-here:

```
SELECT COUNT(*), SUM(CASE WHEN json_extract(json_extract(json,'$'),'$.error')
                               IS NULL THEN 1 ELSE 0 END), MIN(ts)
  FROM ledger WHERE source='model_gateway'
   AND json_extract(json_extract(json,'$'),'$.tier')='a'
   AND ts>='2026-10-24T18:21:00Z';
-- 64 | 58 | 2026-10-24T18:30:28.879Z
```

64 `tier='a'` rows since the boot, the FIRST at 18:30:28.879Z -- inside the
receipt's test gate -- **0 `TierUnavailable`**, and the 6 non-null errors are
`GeneratorExit` (a client-side abort). So Tier A was answering from 18:30:28Z
onward and the `000` is a reading taken two minutes before the first served
request, not an outage. What no instrument here establishes is the state between
18:21:02Z and 18:30:28Z: a loading engine and a dead one read the same on both
surfaces, and nothing asked.

---

## 15. `docs/architecture/personality.md`: row 2.1 moved, section 12 left alone

### 15.1 What moved

**Row 2.1, "the blind room block names WHICH blindness"** -- the row the brief
names -- gains 272's annotation at the end of its note. One line changed,
`git diff --stat` says `1 insertion(+), 1 deletion(-)`, and the table still has
49 rows and 4 cells in that row.

**It is an ANNOTATION on the existing row and NOT a new row, deliberately.**
The 2.1 cluster already records what happens when a landing adds a row where an
annotation was expected: 227 and 229 each deferred their 2.1 annotation to
"230's 2.1 move", 230 added a THIRD 2.1 row for its own claim instead of
annotating the first, "so the deferral pointed at nothing and neither
annotation had landed on any row until this push" (the row's own words). The
brief names "row 2.1, the blind room block", which is the third row, and that is
the row that moved.

**The status column stays `LIVE` and the qualifier is in the note.** The
column holds exactly one of four words so a census can count it
(`record_check.STATUSES`), and the row's subject -- 230's blindness naming -- is
live. 272's own half is `IN THE TREE, NOT YET LIVE`, which is a qualifier and
belongs in the note; that is also how 271's row 3.3 was carried between its
landing and its publish.

**The `Dated` line was NOT touched.** It already reads `Dated 2026-10-24` and
nothing in this file carries a landing date later than that, which is the
condition `record_check.check_audit_date_is_not_stale` actually tests. The
parenthetical after that date is a prose summary of recent moves, and the
prose is the planning session's: a worker moves rows.

### 15.2 Section 12 was read and nothing was added to it, and why

The brief says 272 serves "section 12 (the body plan: the camera's way back)".
Read to the end:

- **The section's prose does not mention the camera's way back at all.** It
  names the three application processes and what each owns; the Pi's two-call
  recovery route lives in CLAUDE.md, not here. `grep -n 'way back'` over the
  document returns three hits and not one of them is the camera's: the knobs
  clause at `:67`, convention 7 at `:739`, and one switch's note at `:770`,
  all three about a rollout's way back. `wayback` and `stop-current-app` return
  nothing.
- **Its one audit row is `| 12 | the body plan | LIVE | the speech box on the
  switch since 2026-10-12 |`.** The 49 rows of that table are faculties and
  systems; not one of them is a shell tool, and `tools/camera_wayback.sh` is an
  operator tool, not a faculty joining the architecture (section 13's
  conventions are explicitly "A faculty joining this architecture").
- **The status vocabulary would have forced a wrong word.** `BUILT-OFF` is the
  document's word for "in the tree, behind a switch that is off or without a
  caller", which describes the tool exactly -- but the 12 row's subject is the
  body plan, which is LIVE, and changing that word to describe a tool would make
  the row say something false about the thing it is a row for.

So the file's own convention does not require a row for an unwired operator
tool, and **the tool's clause rides on the 2.1 annotation instead**, where the
rest of 272 is. **Nothing in section 12 was changed.**

If the planning session wants the way back in the record -- there is a case for
it: the Pi's recovery route is architecture, and 275 is about to wire it -- the
material is this file's section 5 and section 13, and the row it would want is a
new one under 12 rather than an edit to the body-plan row. **Proposed here, not
taken**, the same way results 263 proposed a belief-specific 4.3 row for
planning to add rather than adding it.

### 15.3 The check that would have caught a missing move

`tools/record_check.py` is inside `make lint` and therefore inside every
receipt's gate 1 and every push gate. Its exit codes and output for this landing
are in section 19.2. Worth stating precisely what it does and does not catch
here: `check_results_mention_the_document` is **deliberately weak** -- it
catches a results file that never mentions `personality.md` at all, not a
results file that mentions it wrongly. The row move above is not verified by any
tool; it is verified by a reader.

---

## 16. gx10-1's own corrections

The house style records the orchestrating session's errors with the same
denominators as its findings. **Seventeen**, all from this task, 2026-10-24,
and none softened. Items 1 to 10 were handed to this writer by that session
itself; items **11 to 17 are figures it published that did not reproduce when
this file re-ran them**, and they are filed here rather than under section 17
because that session is the one that published them. Item 11 is the most
consequential thing in this file about our own work, and it is worse than what
was published.

1. **"frozen is the common case, 43 of 47."** INVERTED. It is `frozen` 4 of 47
   and `error` 39 (section 12's query). It was asserted to the build agent
   mid-build without being measured, inferred from the true "dark is 4 of 47",
   and it is frozen into two `bench/272/` artefacts that were deliberately not
   edited (section 7.1). **It was caught only because a later ruling made the
   proportion load-bearing** -- which is to say it was not caught by care.
2. **"87 `object.enter` rows in the boundary tail."** Reported to Ryan. The real
   tail between the Pi's 22:57:15Z and the store's `since` is **2** enters
   (whole tail: 2 enter + 2 re_mint + 6 leave + 1 sev_call = 11 rows), and 87 is
   not reproducible under any `object.enter` cut. The real tail sits INSIDE the
   store's window: 23 `object.leave` rows between +1.635 s and +53.425 s of
   `since`, ending 22:58:18.949Z (section 9.2).
3. **The `uptime_s` reversal.** This box told Ryan that `uptime_s` was not
   measuring what it claimed and to use the store's 04:59:42.437Z. **The
   opposite is true.** `uptime_s` is corroborated by the app's own independent
   `start_pose.sealed_at` 04:59:50.720Z after a 2.008 s start step, and the
   instrument measuring the wrong event is `camera_recovered.$.at` (section 10).
   The offset is **+5.529 s**, not the 5.2 s first stated.
4. **"2,071 fault rows by 04:44Z."** Measures **2,067** at that exact cut
   (`ts < '2026-10-24T04:44:00Z'`, of 2,160, re-run here). At 10.058 s/row the
   four extra rows imply a read taken nearer 04:44:40Z, so the figure is
   consistent with a later stamp rather than an error of kind -- but it was
   published against 04:44Z.
5. **A 60 s inter-row gap used to segment the outages**, giving 34 episodes and
   3 unclosed, where the writer's own `$.since` is exact and gives **47 and 8**.
   The threshold MERGED 13 real outages and understated the defect by more than
   half. Recorded as the wrong instrument beside the exact one (section 1.1).
6. **A dated comment read as a present tense.** `perception/row_keys.py:419-421`
   says "15 `camera_fault` and 0 `camera_recovered`"; it is now 26,554 and 39.
   This box had a message composed telling planning that `camera_recovered` had
   a key and no writer and had never fired. **The store refuted it before it was
   sent.**
7. **A peer's timer checked against the wrong box.** This box read gx10-2's
   `hexapod-nightly-receipt.timer` against gx10-1 (`LoadState` not-found, no
   unit file, a UTC box that cannot print PDT) and was one step from reporting
   the refusal text as fabricated. Results 251 section 18 line 6 already said it
   was a gx10-2 USER timer on `America/Vancouver`.
8. **`rc=0` printed through a `sed` pipe.** `$?` was sed's, not the script's --
   inside a check whose entire subject was an exit code.
9. **Guessed JSON paths on the Pi's `/status`**, returning `camera.state` None
   and `uptime_s` None on a payload carrying both under other keys; and guessed
   duration keys (`dark_s`, `outage_s`, `duration_s`, `consecutive`) on a
   `camera_recovered` row, all four empty. The row has six keys and none of them
   is a duration (section 6).
10. **"`--push-docs-union` is not available to a code push."** FALSE.
    `do_push_docs_union` (`tools/push_gate.sh:1145`, read here 2026-10-24) takes
    a receipted tree id, verifies the INCOMING span is docs-only, rebases, then
    runs `assert_code_subtrees_match` over `CODE_SUBTREES` (`:102`) and
    `union_lint code`. gx10-2 corrected it and this box verified it in the
    source. A brief this box had floated on the strength of the false premise
    was withdrawn.

11. **"Origin moved under the receipt" -- IT DID NOT, AND IT IS THE WORST OF
    THE SEVENTEEN.** Reported to Ryan, to gx10-2 and to the planning session as the
    cause of `gates272`'s push refusal: four commits "landed during my
    twelve-minute span". **None landed in that span.** Measured-here, both
    queries:

    ```
    git log --format='%H %cI %s' --since='2026-10-24T09:34:33Z' \
        --until='2026-10-24T09:46:57Z' origin/main
    -- (no output)

    git merge-base --is-ancestor 1f54f5d1 f7e96aea   ->  rc 1 (NOT an ancestor)
    git log -1 --format='%H %cI' f7e96aea^  ->  e019089b  2026-10-24T01:17:49-07:00
    ```

    The four docs-only commits landed at 08:19:19Z, 08:38:49Z, 08:41:06Z and
    **09:32:29Z -- the last of them 2 m 04 s before the arm at 09:34:33Z**, and
    the receipted HEAD `f7e96aea` was committed at 09:34:25Z on top of
    `e019089b` (08:17:49Z). **So the receipt was armed on a base already four
    commits behind origin, and nothing re-fetched between the rebase and the
    arm. That is not a race that was lost; it is a fetch that was not done**,
    and the push gate caught what should have been checked before a gate ran
    for twelve minutes. The gate's own words -- "origin/main is not an ancestor
    of HEAD -- it moved" -- are about ANCESTRY and say nothing about when; the
    timing was supplied by the reader and then published as the cause.
    **The cheap guard is a fetch and an `--is-ancestor` check in the call that
    ARMS the receipt, not at the push**, where the only remedy left is to run
    the whole thing again -- which is exactly what the morning cost
    (sections 14.1 and 14.2).

12. **"0 lines matching panic/Oops/BUG/out-of-memory/oom-kill/thermal/
    overtemp/hardware-error/MCE/Xid, and 0 shutdown-intent lines."** Reported
    to Ryan and to planning as the evidence that the 10:00:00Z power cut was
    not a software fault. **Run as that list reads -- case-insensitively -- the
    counts are 1 and 7, and every one is a false positive.** The matched text,
    which is the thing the house rule asks for and the thing the relay did not
    carry:

    ```
    Oct 24 09:58:14 gx10-1 python[1772736]: asyncio: mode=Mode.STRICT,
        debug=False, asyncio_default_fixture_loop_scope=None, ...
    ```

    `BUG` matched `de`**`bug`**. And the seven "shutdown intent" lines are four
    `geoclue[...]: Service not used for 60 seconds. Shutting down..` and three
    `gnome-shell[...]: Shutting down GNOME Shell`, **the newest at 04:43:08Z,
    5 h 17 m before the cut**, and not one of them inside the final ten minutes.

    Tightened -- case-sensitive and anchored -- both counts are **0**: 0 of
    the **20** lines in the final ten minutes, and 0 shutdown-intent lines in
    the boot's **11,620**. The two forms, since the counts are only as good as
    these:

    ```
    journalctl -b -1 --since "2026-10-24 09:50:00" --until "2026-10-24 10:00:01" \
      | grep -cE 'Kernel panic|\bOops\b|\bBUG:|Out of memory|oom-kill|[Tt]hermal|overtemp|Hardware Error|\bMCE\b|\bXid\b'
    journalctl -b -1 \
      | grep -cE 'systemd-shutdown|Reached target .*(Power-Off|Reboot|Halt)|Starting (Reboot|Power-Off|Halt)|systemd\[1\]: Shutting down'
    ```
 With their positive
    controls, because a zero from a pattern that cannot match is not a reading:
    the same fault pattern matches **24** lines across that boot (all benign,
    19 of them `thermal_sys: Registered thermal governor ...` in the first
    second) and the shutdown pattern matches **78** elsewhere in the journal.
    **The conclusion stands and the instrument did not.** This is the house's
    own "print what the pattern matched" rule broken in the one sentence that
    was meant to settle a hardware question.

13. **The robot's sentence relayed one tag short, twice to Ryan.** The quote as
    relayed begins `[LOOK:ryan] Yeah, I'm here.`; the row begins
    `[EMOTION:thinking] [LOOK:ryan]`. Re-found in its source and quoted whole
    in section 9.3. One dropped tag changes nothing about the finding, and it is
    still a quotation that did not match its row.

14. **"Accurate to within ten minutes"** is **10 m 36.2 s**: elapsed
    20,436.234 s at 04:38:01.758Z against the 19,800 s the robot said. Within
    ELEVEN minutes, not ten -- and the figure belongs in the sentence rather
    than a band around it (section 9.3).

15. **"One `session_id` (`reachy`) in both windows."** Wrong for the control
    window, which holds two:

    ```
    SELECT session_id, COUNT(*) FROM turns
     WHERE ts>='2026-10-23T16:55:08.611Z' AND ts<'2026-10-23T22:57:25.524Z'
     GROUP BY session_id;
    -- reachy|51   reachy-iv|2
    ```

    `reachy-iv` is the inner life's own session. **The conclusion survives and
    the sentence does not**: neither is a bench session, so the bench exclusion
    is still a no-op on both windows, which is what the rule requires to be
    stated. "There is only one session here" and "no session here is a bench
    session" are different claims and only the second is true.

16. **"21,627 `runs` rows all-time"** is **16,565**, and the table cannot have
    shrunk: `SELECT MIN(ts), MAX(ts), COUNT(*) FROM runs` returns
    `2026-09-06T07:14:33.227Z | 2026-10-24T19:04:01.753Z | 16565`, with 2,242
    rows on 2026-09-06 and 92 on 2026-10-24 -- monotonic, back to the first day.
    So 21,627 counts something else, and the denominator published in section
    9.9 is 16,565. `runs` ERROR 218 and ABORTED 1,101 from the same report
    reproduced exactly, which is why this figure is flagged rather than the
    table doubted.

17. **"`gates272b`'s `test.log` was still growing at 10:00:00Z"** is true and
    understates what was lost. That log's line 1,199 holds `10253 passed, 16
    skipped, 17 deselected, 1 xfailed, 253 warnings in 638.41s`, and the file's
    last lines are the replay gate's own header and its first dots. The test
    gate started at 09:49:01Z, so the main suite finished at about 09:59:39Z and
    the box died **roughly 20 s into the replay gate** (89.13 s on `gates272`,
    105.29 s on `gates272c`). **A GREEN main suite was lost to the power cut,
    not a failing one** -- "died mid-suite" says the wrong thing about the same
    log. The verdict is unchanged: `receipt.txt` stops after
    `census before test`, no terminal line was written, and `--status` reads
    LOST MEASUREMENT, which is the correct reading of a run that measured
    nothing.

**And one crossing, the build agent's own, reported unprompted and ruled intothis file by planning:** it ran `pgrep -c -u ryan -f pytest` once, as a
read-only count, while deciding whether the suite was still alive. **Its brief
forbade `pgrep -f` absolutely** (`pgrep -a` and `pgrep -P` are the permitted
forms). It killed nothing and it reported itself. A self-reported crossing is a
crossing, which is why it is here and not in a footnote.

---

## 17. Corrections of my own, this run

Five. The five relayed figures that did not reproduce are in section 16 above,
filed as the orchestrating session's own because that session published them;
what follows is this writer's.

### 17.1 The Tier A query that returned 0 of 156 rows

My first run of section 9.6's query used a single `json_extract` on
`source='model_gateway'` and returned **0 tier-`a` rows, 0 `TierUnavailable`,
and empty brackets** -- a clean, confident, entirely false "there is no Tier A
row here". `model_gateway` holds `json` as a STRING
(`json_type(json)` = `text` on 156 of 156 rows in that span), so the keys are
one unwrap down, and `json(json)` does not unwrap it either -- the form that
works is `json_extract(json_extract(json,'$'),'$.tier')`. **The control is the
`json_type` census and it was run in the same call as the fix.** This is a
documented trap in this repo's own rules and I walked into it; it is recorded
because the failure mode is a zero that reads like an absence.

A second spelling caught in the same place: the row count "4,739 gateway rows
in the stall against 29,761 in the control" is `source='gateway'`, not
`source='model_gateway'` (95 rows in the same span). Two sources, one word.

### 17.2 A suite delta attributed to the wrong landing

My first draft of section 14.3 read the +20 passed and +1 skipped between
`gates272` and `gates272c` as 272's own arms "and the parametrised cases inside
them". **272's nine arms were already inside the 10,253**, there is no
`parametrize` in the new block at all, and the 21 that arrived are gx10-2's from
`c124382a`. Caught by counting `^+def test_` per commit instead of reasoning
from the delta's size -- which is the repo's rule that a suite count difference
is reconciled per file, and the reconciliation is now in section 14.3.

### 17.3 The curiosity row's field types, and a figure that moves

`last_touched_ts` and `last_decay_ts` are **REAL epoch seconds**
(1792350000.0, 1792867811.73345), not the ISO text they were relayed as; the
key list from `json_each(state.json)` says `real` for both. And `salience` read
**0.406018** here at 18:51Z against 0.4353 at 08:2xZ: it moves on the decay
pass, so it is published with its stamp (section 9.10). The conclusion the
figure was used for -- the curiosity has never been revisited -- is carried by
`last_touched_ts` and `spikes 0`, not by `salience`, and is unaffected.

### 17.4 Two citations with two referents, both right

"The output-directory guard gx10-1 built in 251 section 17" and the guard's own
text citing "results 251 section 13.9(a)" are both correct and are about
different things: that file's section 17 is where the guard was built, its
13.9(a) is the
incident that earned it. Results 251 has both (`grep -nE '^## 1[4-9]\.'` returns
14 through 18). Recorded because "say which file, not which idea" applies to
section numbers too, and because I went looking for an error that was not there.

### 17.5 Live-table growth, not corrections

Every all-time perception denominator in this file is larger than the step-4
report's, because the table grew between 08:2xZ and 19:0xZ (the step-4 report's reads and mine):
`object.enter` 131,824 (was 131,643), `person.enter` 6,726 (6,710), `gist_call`
47,244 (47,125), `sev_call` 130,194 (129,614), `object.re_mint` 244,565
(243,931), `tick_summary` 54,145 (54,027), `wake` 587 (584), perception rows
979,140 (975,875), ledger rows 2,920,509 (2,913,267), `turns` 11,000 (10,992),
and the perception `$.event` census now names **41** events with 0 NULL where it
named 39. **The camera figures did not move at all** -- 26,554 fault rows, 39
recovered, 47 distinct `since`, 0 non-text -- because the camera has been well
since 04:59Z, which is itself the cheapest confirmation that those four numbers
are about a closed population.

**Two of this file's own figures disagree for the same reason and are left
disagreeing**: section 9.2 says 979,140 perception rows and section 9.9 says
979,343, taken minutes apart in the same run. Reconciling them to one number
would mean publishing a figure that was taken in neither call, which is worse
than a visible 203-row drift in a table that grows about 100 rows a minute.

Nothing above is a correction; it is the reason every figure in this file was
re-taken rather than copied, and the reason the numbers baked into the SOURCE
comments (26,554, 47, 39 + 8) are true as of 2026-10-24 and will date.

---

## 18. What this cannot establish

1. **Nothing here is live.** The code is on origin and the live tree is at
   `e019089b`; `console/index.html` is the one cited file whose blob differs
   between the two. **No live route was read, no console page was opened behind
   its token, and no live `open` outage has ever been rendered.** The first live
   read is owed at the next gated restart, and the thing to read is the Perceive
   > Camera line with a real `since` in it.
2. **The nine arms' mutation evidence is not in the tree** (section 8). The
   harness is reproducible from its source in a scratch directory; its run is
   not receipted and I did not re-run it.
3. **There is no pre-fix RED for step 1** (section 0.1). The defect is measured
   in the store; it is not measured by a failing test.
4. **Whether the camera stall and the Tier A outage are related.** Not measured
   and not claimed. Different machines, a stated overlap, nothing more
   (section 9.6).
5. **What stopped the Pi's pipeline.** Nothing in this file is evidence about
   the cause of the stall. The `frozen` state says the fetches kept succeeding
   with a counter that did not advance; why `libcamerasrc` stopped producing is
   not answered here, and the old app's counters died with it (section 9.1).
6. **Whether Ryan was in the room during the six hours.** 0 `person.enter` rows
   of 6,726 all-time, and perception was blind, so that field could not answer.
   `speaker_1` is a label. His presence is his word and this file does not ask
   for it (section 9.3).
7. **The 10.524 s between the Pi's last frame and perception's `last_fresh_ts`.**
   Two instruments on two hosts with no measured offset; a branch mismatch is
   the shape of it and no evidence for that was measured.
8. **What the box was doing between 18:21:02Z and 18:30:28Z**, the gap between
   the cold boot and Tier A's first served request (section 14.3). A loading
   engine and a dead one read the same on both surfaces available.
9. **Why the power went off.** Ryan's word is "the power was off"; the journal
   shows a boot ending mid-second with no shutdown intent and no fault line.
   That is consistent with a power cut and it does not distinguish a cut from a
   hard reset.
10. **Whether 8 `error` outages ending with no closing row is one defect or
    several.** Four of the eight are in one 2026-10-19 cluster; the other four
    are not characterised here. 274's.
11. **Anything about gx10-2.** Nothing on that box was read, written or
    restarted.

---

## 19. The record

### 19.1 Constraints honoured

Read-only on the store, always as a URI with `mode=ro`, every statement a
`SELECT`. No sudo by any route, a probe included. No service restart, no
`pkill`, no `pgrep -f` (`pgrep -a`/`-P` only, and in fact neither was needed).
Nothing under `~/.config/hexapod/` read, no token printed. No POST to the Pi and
no frame body fetched -- in fact no Pi request at all from this writer: the
camera headers and `/status` in this file are the build and step-4 agents',
marked as such. **No pytest**, the suite being already receipted. Nothing
written outside `/home/ryan/b272/wt` and
`/home/ryan/b272/scratch/agent-c`; `/home/ryan/Repos/Hexapod` was read (and
hashed) and never written. **No commit and no push.**

### 19.2 The checks, run from the worktree

**`make lint` whole, which is how `record_check` is invoked and the gate it runs
in, exit 0** (`UV_PROJECT_ENVIRONMENT` = the live venv, `UV_NO_SYNC=1`, from
`/home/ryan/b272/wt`):

```
uv run ruff check .                 -> All checks passed!
uv run python tools/shadow_lint.py  -> 670 files clean, from git ls-files
uv run python tools/record_check.py -> record-check: 98 brief(s) and 87 results
    file(s) numbered 176+, 49 audit row(s), 37 mind/social knob(s),
    45 section(s) in docs/architecture/personality.md
                                       record-check: clean
```

**The population line is the one to read**: 87 results files, which is 86 plus
this one. A results file that is not yet tracked is NOT in `git ls-files` and
therefore not in this check's population, so it was added to the index with
`git add -N` for the run above and the index was reset afterwards -- the working
tree is left with the file untracked. **Whoever commits this must `git add` both
paths**, or the gate will pass over a file it never read: that is the same
"checker that scanned nothing passes every check" shape the tool's own header
warns about, one level up.

**`tools/union_check.py` takes a base and a head COMMIT pair**, and this work is
uncommitted, so three spans were driven instead:

| span | verdict |
| --- | --- |
| `1f54f5d1^..1f54f5d1` (a docs commit touching `personality.md` and a numbered brief) | **exit 0**, 4 incoming paths, 416 files scanned, 0 read dependencies |
| `1f54f5d1..a929547d` (this landing as it was pushed) | **exit 3**, CODE ARRIVED (15 paths) -- correct: 272 is a code push and took the receipt route, not the docs-only one |
| `a929547d..origin/main` (the docs that landed after) | **exit 0**, 7 paths, 0 read dependencies, 6 non-Python mentions of `CLAUDE.md` printed as the weaker instrument |

The first row is the prediction for the commit that lands THIS file: the paths
are `docs/results/...` and `docs/architecture/personality.md`, and
`personality.md` passes because `record_check.py` reads it through a module
constant (`DOC`) rather than a literal inside the read call, so the AST scan
finds no string in the call expression. **That is the carve-out working as
designed, not a hole**: the union LINT is what covers these files, and it ran
above.

### 19.3 Artefacts

In the tree: `bench/272/` (section 7.1), this file, and one line of
`docs/architecture/personality.md`.

Outside it, named so they can be found while they exist: the three receipt arms
under `/home/ryan/bench-archive/272/` (`gates272.log`, `gates272b.log`,
`gates272c.log`, each with its own `gates/` holding `receipt.txt` and
`test.log` -- intact only because of the exit-93 guard, section 14.3); the
mutation harness at `/home/ryan/b272/scratch/agent-a/mutate.py` (sha256 in
section 8); the step-4 report and its 25 query outputs under
`/home/ryan/b272/scratch/agent-b/`; and this writer's seven `.sql` files with
their `.out` beside them, plus the row-move script, under
`/home/ryan/b272/scratch/agent-c/` -- `q4` is kept as the WRONG unwrap
(section 17.1) and `q5` is its fix. Every file there begins
`AGENT-C 272 results`, as a comment in the runnable ones, and the directory is
this writer's alone: a shared scratch filename is how one agent's census comes
back under another agent's query at exit 0.

### 19.4 What is owed

- **The publish.** 272 is on origin and not live; the next gated restart on this
  box publishes it, and its step line should read the Perceive > Camera line and
  `/api/health.perception.camera.line` from the running child.
- **274**: `camera_recovered` fires on a fresh frame, the duration field, the
  `row_keys.py` re-date (`bench/272/moved-to-274-row_keys-redate.diff`), and the
  two defects in two states from section 12.
- **275**: the ladder, built on 274, citing this file's 47-outage census.
- **The mutation run, receipted** (section 8), if 274's author wants that row to
  be evidence rather than a report.

MARKER: 272 results written 2026-10-24 19:02-19:20Z by gx10-1's results agent,
on worktree `/home/ryan/b272/wt` at `a929547d`; the store read-only; the row
moved in the same change.

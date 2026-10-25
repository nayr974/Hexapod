# 282: after the store comes back, the camera says where it stands

Box **gx10-1**, 2026-10-25. Brief
`docs/tasks/282-after-the-store-comes-back-the-camera-says-where-it-stands.md`,
read at `origin/main`, blob `2171ec313155e429e275cfad12bef10c64e936ff`, 56
lines including the **AMENDMENT of 2026-10-25 15:15Z** (`tools/camera_wayback.sh`
gate 2 under `DRY_RUN=1`). Raw material under
`/home/ryan/bench-archive/282/`.

**282 IS NOT ON ORIGIN AND THIS FILE IS WRITTEN IN THE PRESENT TENSE OF THE
RECORD.** Nothing described below is published, nothing is live, no unit was
restarted, and the receipt this tree took came back **RED** on a gate whose
four findings are in another task's file (section 8). The re-receipt goes on
the **union** after the census fix lands on the other box. No sentence here
claims a landing: where a step is owed it says OWED, and where a reading does
not exist it says ABSENT.

**What is built**, in one list: the camera state machine writes **one row at
the store sink's upgrade** saying where the camera stands — a `late_close` if
the camera is well and this process closed an outage the degraded sink
swallowed, a restated `camera_fault` if a fault still stands, **no row** if the
store missed no transition; the row **carries the degraded window explicitly**
because `store_upgraded` has no window start to recover it from; the console
block, `/api/health` and the room page read `late_close` and publish the span
as an **upper bound** with its caveat; `Store.open_read_only` is added and
`camera_wayback.sh`'s dry run takes it, so the documented dry run no longer
contends for the write lock the live brain holds. **Nothing buffered is
replayed: 219 stands and `store_upgraded.replayed` stays 0.**

## PROVENANCE IS MARKED ON EVERY FIGURE: THREE labels, and the third is the weakest

- **measured here** (results agent, gx10-1, 2026-10-25 21:28–21:33Z) — this
  writer's own reads: the live store **read-only only**
  (`sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'`, every
  query carrying an explicit `source=`), and `git show`/`git rev-parse` against
  `origin/main` and against this worktree's HEAD. Scripts and output under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/282-results/`
  (`MARKER-282-results.md` names this agent; `q1.sql`..`q6.out`).
  **`Store.open` was never called on the live store by this writer.**
- **read from a log** — quoted from a file on this box, each named by its
  absolute path: the build agent's pre-fix and post-fix pytest logs under
  `/tmp/claude-1000/.../scratchpad/282-build/`, the clock-attribution logs under
  `.../282-clock-attrib/`, and the receipt at
  `/home/ryan/bench-archive/282/gates282.log` with its gate directory
  `/home/ryan/bench-archive/282/gates/`. **These are other agents'
  measurements, not this writer's.**
- **relayed** — handed to this writer by the orchestrating session with no file
  behind it on this box. Three figures carry this label and one of them is
  **refuted** below (section 11).

**No pytest, no `make test`, no `make test-orders`, no `make test-clock`, no
receipt and no `four_gates.sh` was run for this file.** The one exception is
`make lint`'s three commands, run in this worktree after the last edit and
before the commit, because since task 179 every results file numbered 176+ is
an input to it; their output lines are in section 12.

---

# 0. The span this file documents, and the premise about it that measurement refuted

**HEAD `7f666b076eadc70b623ba889d870a275aecf8c8a`, tree
`927a79609984be0218bab7e6c31d6dc02b739483`, committed 2026-10-25T19:20:42Z**
(measured here). The receipt header names the same pair (section 8).

**`git diff origin/main..HEAD` IS NOT 282's SPAN, AND THE INSTRUCTION TO READ
IT AS ONE WAS WRONG BY THE TIME IT WAS WRITTEN.** Measured here: `origin/main`
is **four commits ahead of this branch's merge-base**, so that range reports 15
files and `1011+/106-` — and the 106 deletions are the **inverse of those four
commits**, not 282's work. The real span is against the merge-base:

    git merge-base origin/main HEAD   ->  edd35895d894069d861b8fe498739392458a9c07
    git diff --stat edd35895..HEAD    ->  8 files changed, 1005 insertions(+), 13 deletions(-)

**8 files, `1005+/13-`** (measured here), which is the figure the brief carries
and is right against the merge-base and wrong against today's `origin/main`.
The four commits that moved origin are, newest first (measured here):
`ca44e9ce` (a fresh worker session per task), `0bd859f3` (a date literal in a
test is a fuse), `aecffbc1` (gates282 red at test-clock), `2e926865` (brief 285;
decision 112 answered). **Three of the four are the record of this very
receipt's red**, which is why the reverse-diff reads as though 282 deletes them.

This is the stale-range shape CLAUDE.md already names — *an incoming check's
base is `merge-base HEAD origin/main` after a fetch, and so is the outgoing
span's* — and it is recorded here because a results file that published
`1011+/106-` would have attributed four other commits' deletions to 282.

**The eight files, with the blob each citation below is resolved against (all
measured here, at HEAD):**

| file | HEAD blob | what it carries |
|---|---|---|
| `perception/src/perception/tick.py` | `5ee23e46` | the window stamp, the hook, the writer |
| `brain/src/brain/store/store.py` | `bf81d9c5` | `Store.open_read_only` |
| `brain/src/brain/console/perception_views.py` | `91878493` | the `late_close` branch and key |
| `console/index.html` | `4455a08a` | the one rendered clause |
| `tools/camera_wayback.sh` | `8e670ce4` | gate 2's dry-run route |
| `tests/rules/test_perception_ingest.py` | `48f60b8b` | step 1's two arms |
| `tests/contract/test_console_perception_views.py` | `2ce9c36b` | the readers' three arms |
| `tests/rules/test_perception_camera_recovery.py` | `388bc973` | the amendment's arm |

Every `file:line` below is **re-resolved against one of those blobs, or against
`origin/main`, and says which.** A line quoted from a pre-fix log is the
pre-fix tree's and is marked so.

---

# 1. The census (step 0), with every query spelled out

**Measured here, 2026-10-25 21:28–21:30Z, against
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`.** Three rules are
obeyed in every query below and each of the three has cost this project a
figure before: **every `ledger` query carries an explicit `source='perception'`**
(the table is ~3 million rows and the index is
`ledger_source_event_id ON ledger (source, json_extract(json,'$.event'), id DESC)`,
so a query without it full-scans); **`ts` is a COLUMN**, never a JSON path; and
**`$.detail` is not a path on perception's rows** — the Event is flattened, so
every field read below is a top-level `$.<name>`.

## 1.1 `store_upgraded` is TWO rows all-time, and it has SEVEN keys and NO window start

    SELECT COUNT(*) FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='store_upgraded';
    -- 2

    SELECT id, ts, json_extract(json,'$.attempts'), json_extract(json,'$.degraded_s'),
           json_extract(json,'$.retry_every_s'), json_extract(json,'$.logged_rows'),
           json_extract(json,'$.logged_sets'), json_extract(json,'$.replayed')
      FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='store_upgraded'
     ORDER BY id;

| id | `ts` | attempts | `degraded_s` | `retry_every_s` | `logged_rows` | `logged_sets` | `replayed` |
|--:|---|--:|--:|--:|--:|--:|--:|
| 2146885 | 2026-10-18T21:19:35.828Z | 1 | 5.056 | 5.0 | 35 | 1 | **0** |
| 2200514 | 2026-10-19T09:21:36.507Z | 28 | **170.016** | 5.0 | 22 | 33 | **0** |

**The key list, taken from the rows themselves rather than from the writer's
source, because the question is what a READER can recover:**

    SELECT DISTINCT fullkey FROM ledger, json_tree(ledger.json)
     WHERE source='perception'
       AND json_extract(ledger.json,'$.event')='store_upgraded';
    -- $, $.event, $.attempts, $.degraded_s, $.retry_every_s,
    -- $.logged_rows, $.logged_sets, $.replayed

**Seven keys and not one of them is a window start.** The window
`[09:18:46.491Z, 09:21:36.507Z]` that this file quotes everywhere is
**back-dated from `ts` by `degraded_s`** — arithmetic a reader has to perform,
over a float, against a row it has to know to join. **That measurement is the
whole reason ruling 1 exists** (section 3.2): the late close carries
`degraded_since`, `degraded_until` and `degraded_s` **explicitly**, so no reader
of a camera row ever has to find `store_upgraded` and subtract.

**`replayed` is 0 on both rows, which is 219's decision standing on live data,
not an aspiration.**

## 1.2 The outage population: 47 distinct outages, 39 closed, 8 open

    SELECT COUNT(DISTINCT json_extract(json,'$.since')) FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='camera_fault';
    -- 47

    SELECT COUNT(*) FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='camera_fault';
    -- 26554

    SELECT COUNT(*),
           COUNT(DISTINCT json_extract(json,'$.since')) FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='camera_recovered';
    -- 39   39

**47 outages, 39 closed, 8 open**, every one of the 39 recovered `$.since`
values being one of the 47 (the two distinct counts are equal at 39, so no
recovery names an outage no fault opened). **These are the same figures results
274 §5.1 published** (read at `origin/main`, blob
`97bf450338e135426d72c8087fdc82390fc9d355`) and they are re-derived here rather
than copied: the store figure has **not moved since 274 landed**, which is
section 2's finding.

## 1.3 The 8 open outages, each with its cause

    WITH f AS (SELECT json_extract(json,'$.since') since, COUNT(*) rows_n,
                      MIN(id) id_min, MAX(id) id_max, MAX(ts) last_ts,
                      MIN(json_extract(json,'$.state')) state
                 FROM ledger
                WHERE source='perception'
                  AND json_extract(json,'$.event')='camera_fault'
                GROUP BY 1),
         r AS (SELECT DISTINCT json_extract(json,'$.since') since FROM ledger
                WHERE source='perception'
                  AND json_extract(json,'$.event')='camera_recovered')
    SELECT f.* FROM f LEFT JOIN r USING (since) WHERE r.since IS NULL
     ORDER BY f.since;

and, for the cause, the nearest `tick_stopped` at or after each one's last
fault row (the same `source='perception'` filter, `$.event='tick_stopped'`,
`s.ts >= u.last_ts ORDER BY s.ts LIMIT 1`, the gap in seconds by
`julianday() * 86400`):

| # | `$.since` | state | fault rows | ledger ids | last fault row | next `tick_stopped` | gap | cause |
|--:|---|---|--:|---|---|---|--:|---|
| 1 | 2026-09-15T03:20:29.525Z | error | 10 | 64386..64414 | 03:22:15.400Z | 03:22:20.526Z | **5.126 s** | perception restart mid-fault |
| 2 | 2026-10-18T01:11:08.631Z | error | 372 | 2108659..2111394 | 02:28:50.549Z | 02:28:58.990Z | **8.441 s** | perception restart mid-fault |
| 3 | 2026-10-18T02:29:02.589Z | error | 260 | 2112690..2146850 | 03:12:43.518Z | 03:12:46.745Z | **3.227 s** | perception restart mid-fault |
| 4 | 2026-10-19T00:52:59.551Z | error | 15 | 2183730..2184239 | 00:55:59.766Z | 00:56:03.125Z | **3.359 s** | perception restart mid-fault |
| 5 | 2026-10-19T03:49:00.189Z | error | 680 | 2193727..2198573 | 06:11:06.448Z | 06:11:06.699Z | **0.251 s** | perception restart mid-fault |
| 6 | 2026-10-19T06:11:13.343Z | error | 1,019 | 2198586..2200480 | 09:16:52.212Z | 09:16:55.206Z | **2.994 s** | perception restart mid-fault |
| **7** | **2026-10-19T09:17:01.645Z** | error | **9** | **2200498..2200510** | **09:18:38.203Z** | 12:05:34.581Z | **10,016.378 s** | **the close was WRITTEN and the degraded sink dropped it — 282's** |
| 8 | 2026-10-19T09:18:48.928Z | error | 897 | 2200524..2202142 | 12:05:30.819Z | 12:05:34.581Z | **3.762 s** | perception restart mid-fault |

**The discriminator is not close and does not need defending**: the seven span
**0.251 s to 8.441 s** and the eighth is **10,016.378 s** — three and a half
orders of magnitude apart, with nothing in between. The process that held
outage #7 was **alive for 2.8 hours after its last fault row**, so it saw the
camera come back and it wrote the close.

**This table reproduces results 274 §5.4's table row for row** (blob
`97bf4503`), re-derived here by this writer's own query rather than copied.

## 1.4 The 8th outage: where the close went

**Measured here.** Outage `$.since 2026-10-19T09:17:01.645Z`, kind `error`, **9
fault rows**, ledger ids **2200498..2200510**, last fault row **09:18:38.203Z**.
Its close had to be written in the **10.725 s** before the successor outage's
own `since` (**09:18:48.928Z**, outage #8 above) — because the state machine
cannot open a new outage while the old one stands. The degraded window
back-dated from `store_upgraded` id 2200514 is **[09:18:46.491Z,
09:21:36.507Z]** (`09:21:36.507 − 170.016 s`), and **2.437 s of that 10.725 s
interval lies inside it**. The close fell in that sliver. The sink logged 22
rows in the window and **replayed 0** of them (§1.1), and the row is gone.

**The fixture is chosen where OLD and NEW readers disagree**, which is the
brief's step 0 requirement: on this `$.since`, the pre-282 console reads
`state: open`, `open_for_s` growing without bound for ever, and the post-282
console reads `state: recovered` with `row_span_s` **274.862 s** declared an
**upper bound**. The two numbers that bracket it:

- `at − since` = `09:21:36.507 − 09:17:01.645` = **274.862 s** — what the
  console and 274's census arithmetic publish.
- The tightest true bound the store can support is the successor outage's
  `since`: `09:18:48.928 − 09:17:01.645` = **107.283 s**. The real return is
  somewhere in `[09:18:46.491Z, 09:18:48.928Z]` and **no row in the store says
  where.**

So the published figure is **inflated by at least 167.579 s** and is a bound,
not a reading. Both constants are pinned in the contract test by name
(`LATE_BOUND_S = 274.862`, `LATE_TRUE_BLIND_AT_MOST_S = 107.283`,
`tests/contract/test_console_perception_views.py:485` and `:489`, blob
`2ce9c36b`).

## 1.5 `blind_for_s` is present on 0 of the 39 recovered rows in the live store

    SELECT SUM(CASE WHEN json_type(json,'$.blind_for_s') IS NOT NULL THEN 1 ELSE 0 END),
           COUNT(*)
      FROM ledger
     WHERE source='perception' AND json_extract(json,'$.event')='camera_recovered';
    -- 0   39

**`blind_for_s` is present on 0 of 39 `camera_recovered` rows** (measured
here; `json_type` and not `json_extract`, because a JSON null and an absent key
both read as SQL NULL through the accessor and only `json_type` separates
them — and here the answer is **absent**, on all 39).

**That is a denominator fact about every blind-time figure any reader has ever
published.** `camera_outage`'s writer-subtraction branch
(`brain/src/brain/console/perception_views.py:820`, blob `91878493`:
`stored = closing.get("blind_for_s")`) has **never run on live data**: 274
step 3 added the key and the first row carrying it has not been written yet,
because no camera outage has closed since 274's publish. 282's two new arms are
its **first exercise**, and they exercise it with the value `None` — which is
the one case where the branch must decline and fall through.

The same census over the new fields, for the record of what the store holds
today: `late_close` present on **0 of 39** (measured here). Nothing 282 writes
exists in the store yet, and this file does not pretend otherwise.

## 1.6 The two events' key sets, taken from the rows

    SELECT DISTINCT fullkey FROM ledger, json_tree(ledger.json)
     WHERE source='perception'
       AND json_extract(ledger.json,'$.event')='camera_fault' AND fullkey != '$';
    -- camera_url, consecutive, dark_s, error, event, frozen_s, http_status,
    -- last_etag, last_fresh_ts, last_seq, pull_hz, seconds, since, state   (14)

    -- the same query for 'camera_recovered':
    -- at, etag, event, seq, since, was                                      (6)

**Two readings come out of this and both are design inputs, not decoration**
(both measured here):

1. **`camera_fault` has never carried an `at`**, over all 26,554 rows. So the
   restated fault row 282 writes mid-fault does **not** invent one: its instant
   is `degraded_until` and the ledger's `ts` column. Pinned by
   `assert "at" not in row` (`tests/rules/test_perception_ingest.py:1096`, blob
   `48f60b8b`).
2. **`camera_recovered` carries `etag` and `seq` on all 39 existing rows, and
   the late close carries NEITHER.** `health.last_fresh_etag/seq` at the upgrade
   name whatever frame is in hand *now*, which is not the frame that ended the
   outage; publishing it would be **274 step 1's own defect** — a recovery row
   carrying a frame it did not return on — in a new place. **ABSENT beats a
   frame identity that is merely nearby**, and the omission is asserted
   (`assert "etag" not in late and "seq" not in late`,
   `tests/rules/test_perception_ingest.py:1003`).

---

# 2. The 8-vs-7 correction, and the FALSE PREMISE in the brief's own *Why*

**The brief's *Why* opens:** *"274 step 2 (gx10-1, 2026-10-25) found 8 outages
never closed; it **fixed the 7** that were a perception restart mid-fault and
left the 8th…"* (read at `origin/main`, blob `2171ec31`).

**That sentence is false of the store, and the correction is the first thing
this file owes.** Measured here, 2026-10-25 21:29Z, after 274 landed and after
its ordered restart: **47 distinct outages, 39 closed, 8 OPEN** (§1.2). **The
store figure has not moved. It is 8, not 7, and 282 does not move it either.**

**274's "7 fixed" was PROSPECTIVE.** Read in 274's own words at `origin/main`
(blob `97bf4503`, §5.4): *"Those seven are one defect: the outage's start lives
in the child's memory, a stop mid-fault abandons it, and the next child opens
its own `since`. **The fix is a record, not a recovery** — `tick_stopped` now
carries `camera` and `camera_since`, both keys always."* And §5.1: *"the fix
moves it −7, to 40. The number to carry forward is 40."*

**40 is a projection about outages not yet opened.** `tick_stopped` carrying
`camera_since` lets a *future* reader see that a *future* restart abandoned an
open outage. It writes nothing onto the seven rows already in the store, and it
cannot: those seven children are gone. **274 landed a RECORD, not closes.** A
reader who took "fixed the 7" as a store fact would have expected 7 open today
and found 8.

**Why this matters beyond bookkeeping.** The brief's step 0 asks for the census
"for each, whether a `camera_fault` with no later `camera_recovered` lies inside
its degraded window". Had the 7 really been closed, the eighth would have been
*the* unclosed outage and the fixture would have been unique by construction.
It is not: it is **one of eight**, and the thing that distinguishes it is the
`tick_stopped` gap (§1.3), not its openness. The discriminator had to be
measured, and it was.

**Two more premises in the same paragraph, both checked:**

- **`store_upgraded` carries no window start** — confirmed, §1.1, seven keys
  from the rows themselves. The brief's own window
  `[09:18:46.491Z, 09:21:36.507Z]` is back-dated arithmetic and nothing in that
  row states it.
- **274's blind census is ABSENT from the tree** — confirmed, §5.2.

---

# 3. The 7 are RIGHT-CENSORED, and no synthetic close is written

## 3.1 The ruling, and it is not relitigated here

**The planning session ruled on 2026-10-25, relayed to this box by cross-session
message:** the 7 pre-274 unclosed outages **STAY OPEN**; they are listed in
results 282 as **right-censored**, each with its cause; **no synthetic close row
is written for history.** The reason given is the house rule, and CLAUDE.md
carries it in one line — *a population is defined by cause, never cleaned by
value*.

**The 7, as right-censored observations**, with their cause, read from §1.3:

| `$.since` | state | fault rows | observation ends at | cause of censoring |
|---|---|--:|---|---|
| 2026-09-15T03:20:29.525Z | error | 10 | 03:22:15.400Z | perception restart mid-fault, +5.126 s |
| 2026-10-18T01:11:08.631Z | error | 372 | 02:28:50.549Z | perception restart mid-fault, +8.441 s |
| 2026-10-18T02:29:02.589Z | error | 260 | 03:12:43.518Z | perception restart mid-fault, +3.227 s |
| 2026-10-19T00:52:59.551Z | error | 15 | 00:55:59.766Z | perception restart mid-fault, +3.359 s |
| 2026-10-19T03:49:00.189Z | error | 680 | 06:11:06.448Z | perception restart mid-fault, +0.251 s |
| 2026-10-19T06:11:13.343Z | error | 1,019 | 09:16:52.212Z | perception restart mid-fault, +2.994 s |
| 2026-10-19T09:18:48.928Z | error | 897 | 12:05:30.819Z | perception restart mid-fault, +3.762 s |

**Right-censored is the precise word and it is not a euphemism for "unknown".**
Each row licenses the statement *this outage lasted AT LEAST (last fault row −
`since`)* and licenses nothing about its end. The ends are not merely
unrecorded: the only process that knew them exited. **A synthetic close would
turn seven lower bounds into seven exact figures with no measurement behind
them**, and every later census — blind time, episode duration, the recovery
ladder's bound — would read those seven as data. That is the population being
cleaned by value, and it is refused.

## 3.2 THE CODE ALREADY CANNOT WRITE ONE, so no guard was added, and that is deliberate

**This is stated here rather than built, on the planning session's reasoning,
and the reasoning is sound on the code as written.** Step 1's writer fires from
the **live** state machine at the upgrade commit, reading `_fault_started_ts`,
`_last_close` and `ingest.health`
(`perception/src/perception/tick.py:1516`, `camera_state_after_store_upgrade`,
blob `5ee23e46`). It can only ever emit a row about an outage that is open **at
that moment, in this process**. The seven historical ones belong to seven dead
children and are **unreachable by construction**.

**So a "no synthetic close" guard would be a branch whose precondition cannot
occur** — an unexercised branch, added to a file that already has one of those
and says so (§1.5: `blind_for_s`'s writer-subtraction branch, 0 of 39 on live
data). The project's own rule is that a rule which cannot be exercised yet is
**listed as untested in results** rather than wrapped in dead code. It is listed
here.

**The ruling's second half, mine, accepted by planning: the `late_close` row
carries the degraded window EXPLICITLY** (`degraded_since`, `degraded_until`,
`degraded_s`), **stamped when each end happened and never back-dated.** §1.1 is
the forcing measurement: `store_upgraded` has seven keys and no window start, so
a reader joining a camera row cannot recover the window from the store at all.
`degraded_since` is taken at the sink's construction
(`perception/src/perception/tick.py:702`, `self.started_at = utcnow()`, blob
`5ee23e46`) — which is *when the store went away*, because `open_ledger` builds
that class only after a connect has already failed — and `degraded_until` is
taken at the upgrade (`:857`, with `degraded_since` read onto the window at
`:856`). `at` **IS** `degraded_until`: one instant, one
stamp, asserted (`assert late["at"] == late["degraded_until"]`,
`tests/rules/test_perception_ingest.py:991`).

---

# 4. What was built (step 1), by file and line

**Every line below is resolved against this worktree's HEAD blobs, named in
§0.** The writer is the state machine and the sink only calls it, which is the
brief's own assignment.

## 4.1 The sink hands over a window; it does not write a camera row

`perception/src/perception/tick.py` (blob `5ee23e46`):

- `:702` `self.started_at = utcnow()` — the degraded window's **start**, a
  wall-clock stamp taken when it happens. `_started` beside it is monotonic and
  cannot be published.
- `:707` `self.on_upgraded: Callable[[dict[str, Any]], Any] | None = None` —
  **one slot, not a list.** A second subscriber would be a second writer of the
  same row.
- `:820` `_announce_upgrade(row)` — called from `_upgrade` **after the counted
  `store_upgraded` row has landed and after `self.sock` is set**, which is both
  halves of the brief's *"from the upgrade commit after the counted row lands"*:
  the callback's row goes out through the socket the upgrade just committed, so
  it lands **after** the instrument that says there was a gap at all. Asserted
  on the fixture by ledger order, not by faith
  (`assert events.index(STORE_UPGRADED_EVENT) < events.index(CAMERA_RECOVERED_EVENT)`,
  `tests/rules/test_perception_ingest.py:974`).
- `:852`–`:868` — **a callback that raises does not break the write that
  triggered the upgrade.** The store coming back is the fact being committed; a
  sink whose `append` started raising because a *consequence* failed would turn
  a recovery into an outage. Logged at WARNING with the traceback, so a
  swallowed consequence is still countable.

## 4.2 The state machine holds its own standing, and it is not a buffer

- `:1287` `self._last_close: dict[str, Any] | None = None` — `{"was", "since"}`,
  set when a recovery row goes out (`:1464`) and **cleared when a new fault
  opens** (`:1400`). **Reading it is not a replay and 219 stands**: it holds the
  two facts the state machine itself decided — which outage closed and what it
  had been — and the writer restates them with its **own** stamp. `self.rows`
  (the log) is never touched.
- `:1299` `if hasattr(self.ledger, "on_upgraded")` — registered **last**, after
  every attribute the callback reads exists, and by `hasattr` because **three
  sink classes reach that line** and only `RetryingLogLedger` can ever upgrade.

## 4.3 The writer: two branches, and the discriminator is the camera

`camera_state_after_store_upgrade`, `:1516`. The discriminator is **the camera's
current state, not the record**:

| condition | row | key fields |
|---|---|---|
| camera `ok` **and** this process closed an outage | `camera_recovered` | `was`, `since`, `at` = `degraded_until`, `blind_for_s: None`, `late_close: true`, + the window |
| a fault still stands | `camera_fault` | `state`, `since` (the standing one), `seconds`, `late_fault: true`, + the window, + every `CameraHealth` detail |
| camera `ok` **and** this process closed nothing | **NO ROW** | — |

The third branch is the one most easily got wrong: the store missed no camera
transition, so **a row saying so would be a reading of nothing**.

**`blind_for_s` is PRESENT AND `None` on the late close, and that is two
decisions at once.** The key is always written because
`perception_views.camera_outage` reads its **absence** as "an older build"
(`brain/.../perception_views.py:690`, blob `91878493`: *"This row carries no
$.blind_for_s, so it predates brief 274"*) — so omitting it would backdate
today's writer. And the value is `None` because **the duration is not known
here**: the camera came back somewhere inside the window and nothing recorded
where.

**The restated fault row carries every `CameraHealth` detail and NOT
`consecutive`, `http_status` or `error`.** Those three belong to `due_report`'s
fault-**report** cadence and this row is a restatement of **STATE**. Their
absence is the honest reading rather than three `None`s that parse; asserted as
an absence, not a value
(`assert not {"consecutive", "http_status", "error"} & set(row)`,
`tests/rules/test_perception_ingest.py:1102`). The ordinary report-cadence
rows still go in beside it **unmarked**, and that too is asserted, so a reader
counting fault reports can tell them apart (`:1108`–`:1111`).

---

# 5. The readers (step 2c): every reader of `camera_recovered`, and how each treats `late_close`

The brief names three readers. **All three are accounted for and one of them
does not exist in the tree.** A fourth was found while checking them, and it is
left uncorrected on purpose (§5.3).

## 5.1 The console block and `/api/health`: ONE key, ONE quantity, and a caveat that names itself a bound

`brain/src/brain/console/perception_views.py` (blob `91878493`):

- `:674` `"late_close": False` on the block's default — **a key and not only a
  sentence**, because it changes what `row_span_s` *is*, and a consumer charting
  the number has to select on it without parsing English.
- `:782` `if closing.get("late_close") is True:` — the branch, and it runs
  **before** the `blind_for_s` branch at `:820` **deliberately**: a writer's
  number on a late close would otherwise be published as exact, and today's
  writer writes `None` there precisely because it does not know.
- The figure stays in **the same key as ever** (`row_span_s`, one quantity one
  key) with `row_span_from` and `row_span_caveat` both saying **"AN UPPER
  BOUND"**, and the caveat quotes the degraded window **off the row** — because
  `store_upgraded` has no window start to read it from (§1.1).
- **The join is unaffected and that is the point of the row.** This reader
  matches a close to a fault on **`$.since` equality** and never on `ts`, so the
  outage closes correctly and stops reading as open for ever.

**`GET /api/health`'s `perception.camera` is this same function called once
more** — `health.py`'s *"ONE IMPLEMENTATION, CALLED TWICE"* — so the bound and
its caveat reach it with no second branch. **Asserted, not assumed**:
`tests/contract/test_console_perception_views.py:551`–`:556` (blob `2ce9c36b`)
calls `HealthMonitor(...)._camera_outage()` and compares the caveat **string for
string** with the console's.

`console/index.html:4149` (blob `4455a08a`) adds the one clause — *"(late close:
stamped when the store came back, not when the camera did)"* — and **re-derives
no stamp**: the row's own field decides the words, and the span, its bound and
the caveat come from the block above. Still a pure render.

**And the control is the point of the second arm.**
`test_the_same_row_without_the_field_keeps_the_old_wording` (`:559`) puts the
**identical stamps** in with no `late_close` and no window, and asserts the
pre-282 reading is unchanged — same `row_span_s`, `"predates brief 274"` still
in the caveat, no "at most" in the line. **A caveat that moved for every row
alike would have proved nothing about the new one**, and this is every
`camera_recovered` row the store already holds (39 of 39, §1.5).

## 5.2 274's blind census: ABSENT from the tree, and pinned in a TEST rather than rebuilt

**Measured here: 274's blind census is not in the repository.** It ran from a
throwaway script and survives **only as figures in `docs/results/274-….md`**
(blob `97bf4503`, §5.1–5.4). The brief's step 2 names it as a reader to check,
and there is nothing to check.

**My ruling, accepted by planning: it is NOT rebuilt as production code.**
Building it would be a second census with **no caller** — the fault family where
a plan's dependency arrow is mistaken for a wiring. Its semantics are pinned in
a **test arm** instead:
`tests/contract/test_console_perception_views.py:580`,
`test_the_blind_census_reads_a_late_close_as_a_bound_and_closes_the_outage`
(blob `2ce9c36b`), which re-implements 274 §5's join inside the arm (every
fault `$.since` against every close's, `at − since` for the span) and asserts
**both** of its semantics:

1. **The late close closes the old outage** — `unclosed` goes from
   `{2026-10-19T09:17:01.645Z}` to `set()`, which is the **8 → 7** that 274's
   census alone can see (it is the only reader that joins *all* closes to *all*
   fault `$.since` values rather than reading the newest fault row).
2. **`at − since` on a `late_close` row is a STRICT UPPER BOUND, never the
   figure**: `assert spans[0] > LATE_TRUE_BLIND_AT_MOST_S` — 274.862 > 107.283.

**The two halves of the fixture are tied together by a key-set assertion in each
file**, so the contract fixture cannot drift from the writer's real row: both
`tests/rules/test_perception_ingest.py:1015` and
`tests/contract/test_console_perception_views.py:647` assert the **same** set —
`{event, was, since, at, blind_for_s, late_close, degraded_since,
degraded_until, degraded_s}`. A writer that drops or renames a key reds in the
rules file, and the comment in each is the pointer to the other.

## 5.3 THE `faults` HOURLY BUCKET: a limitation found here, measured, and LEFT UNCORRECTED

**A fourth reader the brief does not name.** `perception_views.faults()`
(`:1560`, blob `91878493`) buckets every row by **one bucket per calendar
hour**, and the bucket key is taken at `:1603`:

    bucket = index.get(str(row.get("at") or "")[:13])

**And `at` there is the PAYLOAD's `$.at`, not the ledger's `ts` column.**
Measured here by reading the merge in `_ledger` (`:478`):
`{"id": …, "at": row.get("ts"), …, **dict(payload)}` — the payload is merged
**over** the `ts`-derived value, so a payload with its own `at` silently wins.
The file already documents that precedence for the *other* helper (`:524`,
*"`row_ts` AND NOT `at`… a payload with its own `at` silently wins"*), which is
how this was found.

**So a late close buckets in the UPGRADE's hour**, by both routes at once — the
payload's `$.at` *is* `degraded_until`, and the ledger `ts` of a row written at
the upgrade is the same hour anyway. On the 8th outage's own numbers that is the
**09:00 hour**, while the camera actually returned in the **09:18** minute of
that same hour; the harm is small there and is **not bounded in general**: a
store that stays degraded across an hour boundary would bucket the close in an
hour in which the camera was never out.

**It is left uncorrected, and the reason is the whole point of this landing.**
Correcting it needs **the camera's real return instant**, and **nobody recorded
it** — that is the defect 282 answers, not one it can repair backwards. The only
other route would be to **back-date the row's stamp** into the window, which
ruling 1 forbids in terms (*stamped NOW, never back-dated*) and which would make
every stamp in the store unreliable to buy one bar on one chart. **A bar in the
wrong hour, visibly marked, beats a stamp that lies.** The honest statement is
the one the row already carries: the return is somewhere in the window, and the
window is on the row.

## 5.4 `row_keys` and `HEALTH_WRITES` were NOT touched, and the brief's sentence presumes a declaration site that does not exist

The brief's step 2 ends *"`HEALTH_WRITES` and `row_keys` updated in both
copies"*. **Neither was touched. Three measurements, all taken here:**

1. **The EVENT names are already in both copies.** `grep -n` over
   `perception/src/perception/row_keys.py` and `brain/src/brain/row_keys.py`
   (worktree HEAD): `STORE_UPGRADED = "store_upgraded"`, `CAMERA_FAULT =
   "camera_fault"`, `CAMERA_RECOVERED = "camera_recovered"` are defined in both
   (perception `:383`, `:388`, `:389`; brain `:656`, `:657`, `:658`) and both
   list all three in the module's own event tuple (perception `:1379`–`:1380`,
   brain `:1576`–`:1577`). **282 adds no new event.** The two files are
   deliberate duplicates held equal by `tests/rules/test_row_keys.py`, which
   passed on this tree (946 passed, §7.4).
2. **`HEALTH_WRITES` has 38 members and NOT ONE of them is about the camera.**
   Measured here by importing it from **this worktree**, with `__file__`
   asserted inside the worktree first (`PYTHONPATH` over the four src dirs,
   `UV_PROJECT_ENVIRONMENT` the live venv, `UV_NO_SYNC=1`):

       brain.row_keys.__file__ -> /home/ryan/b282/wt/brain/src/brain/row_keys.py
       type frozenset   n 38   camera members: []

   `HEALTH_WRITES` is an **equality over the BRAIN's `/health` route's
   top-level keys** — a surface this landing does not touch. CLAUDE.md already
   carries the distinction that makes the brief's sentence a category error:
   *`/health` on the brain's port and the console's `/api/health` are different
   surfaces… a key absent there proves nothing.* 282's change reaches
   `/api/health` through `perception.camera`, which is **inside** one of those
   38 keys, not a new one beside them.
3. **Row FIELD names on these events are not declared anywhere.** `grep -c` for
   `late_close`, `late_fault` and `degraded_since` over both `row_keys.py`
   copies returns **0 and 0** (measured here). `row_keys.py` declares **event
   names**; the payload field names of `camera_fault` and `camera_recovered`
   live nowhere but the writer and its readers. **The brief presumes a
   declaration site that fields on this event do not have**, and inventing one
   for three fields would be a new contract with one producer and no verifier —
   *a pin with no verifier pins nothing.*

**What stands in for it is the key-set equality across the two test files**
(§5.2): the field names are pinned **as a set, in two places, driven by the real
writer**. That is a verifier, and it reds on a rename.

---

# 6. The amendment, and the DEVIATION from it

## 6.1 What the amendment asked, and what was built instead

**The amendment, read at `origin/main` (blob `2171ec31`), verbatim:** *"under
`DRY_RUN=1` the script reads the outage state by a read-only route or prints
`DRY RUN: store not opened` and skips gate 2's read; the test drives `DRY_RUN=1`
with `HEXAPOD_STORE` pointing at a path that must not be opened and **asserts it
was not**."*

**THIS IS DECLARED AS A DEVIATION.** The amendment offers two routes and the
build took **the first** — the read-only route — and the first route makes the
amendment's last clause **unsatisfiable as written**: a `mode=ro` reader *does*
open the file. So the assertion is not "it was not opened". It is **"it was
never opened FOR WRITING"**, and the instrument is the file's own bytes:

    st = db.stat(); before = (st.st_size, st.st_mtime_ns, rows_ro())
    ...
    after = (st2.st_size, st2.st_mtime_ns, rows_ro())
    assert after == before, (
        f"the dry run wrote to the store: {before} -> {after}\n{out}")

(`tests/rules/test_perception_camera_recovery.py:602`–`:603` for the before
triple and `:645`–`:648` for the after triple and the assertion, blob
`388bc973`;
`rows_ro()` counts through its own `mode=ro` connection, so the instrument
cannot itself write.)

**Why the read-only route and not the skip.** The skip is the weaker of the two:
the documented dry run exists to print *what it would do*, and a dry run that
cannot read the outage state prints a verdict about nothing. `Store.open_read_only`
(`brain/src/brain/store/store.py:193`, blob `bf81d9c5`) is a `mode=ro`
connection that **creates nothing, migrates nothing and takes no write lock**,
so the dry run still reads the real state. **The skip branch is kept as the
fall-back and it NEVER falls back to the writing route** — that call is the
hazard this step exists to remove — and when it fires it prints the amendment's
own words, `DRY RUN: store not opened (…); gate 2's read is SKIPPED`
(`tools/camera_wayback.sh:426`, blob `8e670ce4`), and writes its own `step`
line at `:427`, because *"stall open since"* with no `since` would be a line
printing what it did not read (`:434`–`:437`, the branch that deliberately
emits no `step`).

## 6.2 THE POSITIVE CONTROL, and it runs LAST

**An assertion that nothing moved would pass on a file nothing could change.**
So the arm ends — **after** the evidence is taken, so it cannot contaminate it —
with `Store.open` on the same file and the mirror assertion:

    with Store.open(db):
        pass
    assert db.stat().st_mtime_ns != before[1], (
        "`Store.open` did not move the mtime, so the unmoved mtime above was "
        "no evidence at all")

(`:657`–`:661`, blob `388bc973`.) **`Store.open` moves the mtime**, so the
unmoved mtime is evidence. This is the shape the project's own rule demands —
*an after-read carries a positive control* — and §7.3 is the measurement that
the instrument sees a real write.

**AND THE CONTROL IS SHARPER THAN THE PRE-FIX RED NEEDED IT TO BE.** Read from
the pre-fix log (§7.3): when the dry run really did open the store for writing,
**the size did not move and the row count did not move. Only the mtime did.**
An instrument built on size and rows alone would have passed on the defect.
`st_mtime_ns` is the member of that triple that carries the finding.

## 6.3 MEASURED: a `mode=ro` reader still creates `-wal`/`-shm`, so the sidecar files are NOT the instrument

**Recorded because it is the obvious instrument and it is wrong.** Measured on
this box, 2026-10-25, and written into the route's own docstring
(`brain/src/brain/store/store.py:220`–`:225`, blob `bf81d9c5`): **on a WAL store
SQLite still creates `-shm` and `-wal` beside the file for a read-only reader
when the directory is writable, and leaves them there.** Their presence is **not
evidence of a write.**

What *is* evidence: **the database file's own size, mtime and row counts** —
and the control is that `Store.open` moves the mtime while the read-only route
does not. A test written against the sidecars would have reported the safe route
as unsafe, on every run, for ever: *broken subject and broken instrument read
alike*, and the cure was to measure the instrument before trusting it.

## 6.4 What `Store.open_read_only` does and does not promise

Three readings, all in the docstring so no caller mistakes them
(`:194`–`:226`, the docstring, blob `bf81d9c5`):

- **The schema is whatever is on disk.** No migration runs and `_load_views` is
  **not** called (it issues `CREATE VIEW`, a write), so a view the file does not
  already carry is **absent here rather than created**. `schema_version` reads;
  it is not enforced.
- **Writes raise.** `append`/`set` reach the connection and SQLite answers
  *"attempt to write a readonly database"*. This is a reader's handle and that
  is the right error.
- **`FileNotFoundError` if the file is absent**, raised in the method rather
  than left to SQLite's *"unable to open database file"*, because **"there is no
  store at this path" and "this store would not open" are different answers.**

`Store.open` is a writer's route **three times over** — it creates the file and
its parent, it sets `journal_mode = WAL`, and it runs the migrations — which is
why gate 2 under `DRY_RUN=1` was contending for the write lock the live brain
holds on `~/.local/share/hexapod/hexapod.db`, **on the box whose brain owns
it**. The header of `camera_wayback.sh` is corrected in the same commit to say
`DRY_RUN=1` changes **THREE** things and not two (`:25`–`:38`, blob `8e670ce4`).

**And it did not bite only by luck**: the first dry run (brief 272) had pointed
`HEXAPOD_STORE` at a scratch sentinel. The brief's amendment says so, and that
is the fact worth keeping — **the dry run was unsafe as written and the evidence
that it was safe came from an operator's choice of path.**

---

# 7. The three pre-fix REDS, SEEN before the fix

**Read from the build agent's logs**, under
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/282-build/`.
**These are the build agent's measurements, not this writer's.** Each red was
taken on the pre-fix production code with the new arms in place, which is the
project's rule — *a fix's test REPRODUCES THE DEFECT ON THE PRE-FIX CODE* — and
each shows the **defect**, not merely a missing attribute.

## 7.1 The outage is left open in the record (`prefix-red-arm-a.txt`)

    E       AssertionError: the outage was left open in the record: ['store_upgraded', 'tick_summary', 'tick_summary']
    E       assert 0 == 1
    E        +  where 0 = <built-in method count of list object at 0xf2faff45b4c0>('camera_recovered')
    E        +    where <built-in method count of list object at 0xf2faff45b4c0> = ['store_upgraded', 'tick_summary', 'tick_summary'].count

    tests/rules/test_perception_ingest.py:966: AssertionError
    =========================== short test summary info ============================
    FAILED tests/rules/test_perception_ingest.py::test_the_store_coming_back_closes_the_outage_the_degraded_sink_swallowed
    ========================= 1 failed, 1 warning in 3.52s =========================

**`assert 0 == 1`, and the list beside it is the finding**: on the pre-fix tree
the store ends the arm holding `store_upgraded` and two `tick_summary` rows and
**no camera row at all**. The fixture drove a real `dark` outage and a real
recovery while the sink was degraded, upgraded the sink, and **the outage is open
in the record for ever** — the 8th outage's own shape, reproduced. The two
WARNING lines captured in the same log are the mechanism in the sink's own
words: *"9 ledger rows and 0 state writes went to the log only in that time and
are NOT replayed"*.

`:966` is `assert events.count(CAMERA_RECOVERED_EVENT) == 1, (` — **re-resolved
against HEAD blob `48f60b8b`**, where it is still `:966`.

## 7.2 The readers cannot tell a late close from a close (`prefix-red-readers.txt`)

    >       assert out["late_close"] is False
                   ^^^^^^^^^^^^^^^^^
    E       KeyError: 'late_close'

    tests/contract/test_console_perception_views.py:573: KeyError
    =========================== short test summary info ============================
    FAILED tests/contract/test_console_perception_views.py::test_a_late_close_publishes_an_upper_bound_and_the_caveat_says_so
    FAILED tests/contract/test_console_perception_views.py::test_the_same_row_without_the_field_keeps_the_old_wording
    =========== 2 failed, 1 passed, 106 deselected, 3 warnings in 0.27s ============

**`KeyError: 'late_close'`, and it is the CONTROL arm that raised it** — the one
with no `late_close` on the row. **The key is absent from the block for every
row alike**, so the pre-fix console has no way to say which quantity
`row_span_s` holds; it publishes 274.862 s as the span of an outage that was at
most 107.283 s long. **Two arms red, not one**: the late-close arm and its
control both, which is the right shape — a field the block does not carry is
missing from both readings of it.

`:573` is `assert out["late_close"] is False` — **re-resolved against HEAD blob
`2ce9c36b`**, where it is still `:573`.

## 7.3 The dry run wrote to the store (`prefix-red-wayback.txt`)

    E       assert (249856, 1792...8421704479, 2) == (249856, 1792...7589698644, 2)
    E
    E         At index 1 diff: 1792955288421704479 != 1792955287589698644
    E         Use -v to get more diff

    tests/rules/test_perception_camera_recovery.py:647: AssertionError
    =========================== short test summary info ============================
    FAILED tests/rules/test_perception_camera_recovery.py::test_the_dry_run_reads_the_store_without_opening_it_for_writing
    ========================= 1 failed, 1 warning in 1.26s =========================

**The triple is `(size, mtime_ns, rows)` and the comparison is `after ==
before`**, so the pre-fix dry run moved the store: **mtime 1792955287589698644 →
1792955288421704479**, while **size stayed 249856 and the row count stayed 2**.
That is §6.2's point measured rather than argued — **only the mtime carried the
finding**, and an instrument built on size or row count would have reported the
defect as clean.

The same log shows gate 2 **ran and read the sentinel** on the pre-fix tree
(`REFUSED: the stall row is 'recovered', not 'open'`), so the red is about the
**route**, not about the gate failing to work.

`:647` is `assert after == before, (` — **re-resolved against HEAD blob
`388bc973`**, where it is still `:647`.

## 7.4 Post-fix, on the same tree

**Read from `282-build/green-final.txt`**, the build agent's named explicit
selection over the eight files the change can reach, with `__file__` asserted
inside the worktree first for all three production modules:

    AGENT 282-build  perception.tick -> /home/ryan/b282/wt/perception/src/perception/tick.py
    AGENT 282-build  brain.console.perception_views -> /home/ryan/b282/wt/brain/src/brain/console/perception_views.py
    AGENT 282-build  brain.store.store -> /home/ryan/b282/wt/brain/src/brain/store/store.py
    AGENT 282-build  the __file__ assertion PASSED; running pytest [...]
    collected 946 items
    ======================= 946 passed, 3 warnings in 22.38s =======================

**This is a hand-run selection and it is NOT quoted here as a gate.** The gate
is the receipt in section 8, and the receipt is red.

---

# 8. The receipt, honestly: `gates282` ran FULL on tree `927a7960` and came back RED

**Read from `/home/ryan/bench-archive/282/gates282.log` and its gate directory
`/home/ryan/bench-archive/282/gates/`.** Mode **FULL** as the classifier fell
(a `perception/` path makes it FULL, which the brief says in terms), engine
stopped for the window, guard armed.

## 8.1 The verdict line, verbatim

    ######## tree 927a79609984be0218bab7e6c31d6dc02b739483 HEAD 7f666b076eadc70b623ba889d870a275aecf8c8a dirty 0
    ...
    RECEIPT end 2026-10-25T20:39:02Z sum-of-exits 2 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 2

**RED.** `four_gates.sh exited 1 (0 green, 1 a red gate, 97 a census VOID)`. The
gate timings from the same receipt: lint 19:20:53→19:20:58Z, test
19:20:58→19:32:54Z, test-overlay 19:32:55→19:33:21Z, test-orders
19:33:21→20:06:41Z, **test-clock 20:06:41→20:39:01Z exit 2**;
`dirty-lines-before 0`, `dirty-lines-after 0`, and the box census **foreign=0,
matched=0** at every boundary.

**The window and its cost**, from the same log: Tier A down
`[2026-10-25T19:20:49, 2026-10-25T20:47:49]`, the end read off a serve line
newer than the start, `start_engine rc=0`, guard disarmed on a clean finish.

## 8.2 THE SMALLEST FILE IS THE VERDICT, and it says FOUR

**The clock gate's own verdict file is `gates/test-clock.log` at 1,748 bytes —
the smallest file in that directory after the 6-byte state marker — and it is
the finding list.** The per-offset logs are 19.5 kB each and their `^FAILED`
lines are a **pool**, not findings (§8.4). Verbatim, and identically at all
three offsets:

    === +30 days ===
      tests/test_census.py::test_EVENTS_PRINTS_THE_NULL_BUCKET_FIRST
      tests/test_census.py::test_GATES_PRINTS_ITS_KEY_LIST_BEFORE_ITS_COUNTS
      tests/test_census.py::test_PRESENCE_COUNTS_BOTH_EVENTS_WITH_THE_RUNGS_TYPE
      tests/test_census.py::test_TURNS_COUNTS_EVERY_DECLARED_SOURCE_AND_NAMES_THE_NULL
      4 CALENDAR FINDING(S): a literal the clock has walked past

**Four findings, the same four at +30, +180 and +400, and all four are in
`tests/test_census.py`.** That is **task 248's file** and it is **not in 282's
span**: the eight files 282 touches are listed in §0 and that file is not among
them. Measured here: the file's blob is **`123a95e6f9414e849e5ddbf4384f1c81976b1b9d`
at `origin/main`, at `2e926865` and at this worktree's HEAD** — byte-identical
at all three, so 282 did not touch it and neither did the four commits that
moved origin.

## 8.3 PRE-EXISTING, measured at `origin/main` 2e926865 — with the controls

**Read from `/tmp/claude-1000/.../scratchpad/282-clock-attrib/`**, a separate
worktree at `origin/main` `2e926865` (`/home/ryan/b282-attrib/wt`, which the log
lines name), so the attribution is to **origin/main and not to 282's tree**.
Agent-measured; the four summary lines verbatim:

| arm | log | summary line | reading |
|---|---|---|---|
| **+30 days** | `originmain-shift30.log` | `4 failed in 2.89s` (EXIT=1) | the four findings reproduce **at origin/main**, with 282's diff absent |
| **+0** (control) | `ctl-0.log` | `4 passed in 1.78s` | all four green on the real clock today |
| **+6 days** (control) | `ctl-6.log` | `1 passed in 0.41s` | green the day before the fuse |
| **+7 days** (control) | `ctl-7.log` | `4 failed in 3.17s` | **red** the day after |

**THE +6 CONTROL IS ONE ARM, NOT FOUR, AND THE SENTENCE MUST CARRY THAT.** Its
log shows `1 passed` over a single collected test, while +0 and +7 each ran all
four. So the +6 reading supports *"at least one of the four is still green at
+6"* and **not** *"all four are green at +6"*; the four-arm pair that brackets
the transition is **+0 (4 passed) and +7 (4 failed)**. The command behind the +6
log is not in the log, so which of the four it selected is **ABSENT** from this
record.

**The cause, measured here against the blob.**
`tests/test_census.py:27` (blob `123a95e6`, identical at `origin/main`,
`2e926865` and HEAD) reads:

    START, END = "2026-10-01T00:00:00", "2026-11-01T00:00:00"

with `AT = dt.datetime(2026, 10, 20, 12, 0, tzinfo=dt.UTC)` on `:28`. The
fixture rows those windows are asked about are stamped **at wall-now by the
writer**: `brain/src/brain/store/store.py:284` is
`params: list[Any] = [utcnow(), writer, *payload.values()]` **at `origin/main`
(blob `8ed00c8d`)** — and the same line is `:340` at this worktree's HEAD (blob
`bf81d9c5`), because 282 inserted 56 lines above it at `:189`. **Both citations
are given because the line moved inside this very task**, which is the stale-
citation shape the project keeps re-learning; `utcnow()` itself is
`:125`–`:127` in **both** blobs (`datetime.now(_dt.UTC)`).

So from **2026-11-01T00:00:00** the rows land outside the hard-coded window and
the four assertions fail. **Plain `make test` reds on BOTH boxes from that
date**, six days after the file landed, and the LIGHT receipt it landed under
cannot see it: `make lint` reads no date literal and `make test` runs at the
real clock. **The fix is gx10-2's**, relative to the fixture's clock, proven by
`make test-clock` in a worktree. **Nothing in 282 fixes it and nothing in 282
caused it.**

## 8.4 The five other `FAILED` entries are the clock gate's own allowlist — and the orchestrator premise about them is REFUTED

**A gate with an expected-failure set makes the runner's `FAILED` list a POOL.**
Measured here over all three per-offset logs: **9 `^FAILED` lines each, the same
9 at every offset** — the 4 census findings plus exactly these 5:

    tests/contract/test_console_perception_views.py::test_the_thumbnail_is_served_with_its_size_and_age
    tests/contract/test_console_perception_views.py::test_the_thumbnail_is_refused_when_it_is_larger_than_the_faces_frame
    tests/contract/test_console_perception_views.py::test_the_bound_falls_back_and_says_so_when_the_faces_feed_is_gone
    tests/rules/test_perception_frame_snapshot.py::test_the_mtime_is_the_freshness_the_route_reads
    tests/rules/test_perception_part_d_sev.py::test_an_emitting_describe_writes_its_keyframe_under_tmp_path

**Those five are the exact-id `ARTEFACTS` allowlist**, `tools/pytest_clock_shift.py:164`–`:175`
read at `origin/main`, blob `40dc9a1307241f32963b0c14e19f49e2d4551f75` — and
the set in the file **matches the five ids above one for one**. The blob is
**identical at `origin/main` and at HEAD**, so the allowlist is **unchanged in
282's span**. Being exact-id, it cannot tolerate an id it does not name; the
gate's verdict file (§8.2) is therefore right to print 4 and not 9. **This file
sent nobody after those five.**

**AND THE ORCHESTRATOR'S PREMISE ABOUT THEM WAS WRONG, BY MEASUREMENT.** The
premise handed to this writer — **relayed** — was that *three of the five sit in
a file 282 CREATED*. Measured here:

    git log --diff-filter=A --format='%H %cI %s' -- tests/contract/test_console_perception_views.py
    -> 378b652727f6b45085d35355fbc8e3cf377e7fae 2026-09-12T21:45:08+00:00
       task 33 Part C: the console sees the room, and two stubs stay stubs on purpose

**`tests/contract/test_console_perception_views.py` was created on 2026-09-12 by
task 33 Part C, at `378b6527`. 282 MODIFIED it — it added 193 lines to it
(§0) — and did not create it.** Three of the allowlist's five ids live in it,
and all three predate 282 by six weeks. **The correction matters because of what
the premise implied**: that 282 had brought three tolerated failures into a gate
with it. It had not. The tolerating mechanism is a six-week-old allowlist and
the three ids in it are not 282's arms. **A premise about authorship is settled
by `--diff-filter=A`, not by the fact that a diff touches the file.**

## 8.5 The test gate was green on both invocations — the cells sum to 10,485 and the tree collects 10,484

**Read from `/home/ryan/bench-archive/282/gates/test.log`**, both summary lines
verbatim:

    10451 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 638.51s (0:10:38)
    5 passed, 2 skipped, 10478 deselected, 2 warnings in 75.45s (0:01:15)

The two invocations are `pytest -q -m "not replay and not live"` (`:3`) and
`pytest -q -m replay` (`:1204`). `test-overlay` was `34 passed in 26.40s` on
`tests/rules/test_perception_sev.py` under `opencv-python-headless==5.0.0.93`;
`lint` and `test-orders` exited 0.

**A suite count travels as passed PLUS skipped with the skip set named, and the
two invocations must reduce to the same tree figure. Their CELLS do — at 10,485:**

    10451 + 16 + 17 + 1 (xfailed)  = 10485
    5     + 2  + 10478             = 10485

**But a cells sum is not `collected`, and on this tree the difference is exactly
one.** `-q` suppresses the `collected` line, so neither log can be checked
against its own print — which is why this was settled by RUNNING the instrument
rather than by extending the arithmetic. In this worktree, at HEAD, with all
four packages asserted importing from inside it:

    $ pytest --collect-only -q -m replay
    6/10484 tests collected (10478 deselected) in 1.43s

**So the tree's figure is 10,484 and the cells sum is 10,485.** The gap is
`tests/rules/test_perception_sev.py:81`'s column-0 `pytest.importorskip`: a
module that never collects is still counted as one skipped OUTCOME, emits no
progress character, is not deselected by `-m`, and is never inside `collected`.
Every summary line on this tree therefore has cells exceeding `collected` by
one, and 10,484 is 10,478 (the tree after 248's census arms) plus 282's six.

**The figure relayed to this writer, 10,484, was right; the 10,485 this section
first carried as "collected" was the cells sum under the wrong name.** That is
the same conflation that cost a cross-box correction earlier on 2026-10-25,
when a cell sum labelled "reported" was read as a figure pytest had printed —
and it is why the printed `collected` line, not the reconciliation, is the
instrument here.

**The skip set is NOT named in this receipt and that is a known gap, not this
file's finding**: results 274 §5.7 already records that the receipt prints skip
**counts** and not skip **names**, and that closing it needs `-rs` on the gate.
So the **16 skipped** here are **16 by count and ABSENT by name**, and nothing
below leans on them.

## 8.6 What the receipt does and does not say about 282

**It says 282's own gates are green**: lint 0, test 0, test-overlay 0,
test-orders 0, on tree `927a7960` with `dirty 0` at both ends and a clean box
census. **It says the tree is red**, because one gate found four calendar
literals in a file nobody in this task touched. **Those two sentences are both
true and neither replaces the other.**

**The re-receipt is OWED**, on the **union** after gx10-2's census fix lands —
not on this tree, because a receipt on a tree that does not carry the fix would
red again on the same four findings. The push protocol's own clause applies: the
box whose landing unblocks the most held work pushes first and the other
re-receipts on the union.

**TAKEN AND GREEN, 2026-10-25 23:08:54Z — §13.** The union receipt `gates282b`
ran on the rebased tree and came back `sum-of-exits 0 over 5 gates`. The two
paragraphs above stand as written: they were true of `gates282` on tree
`927a7960`, and §13 is the later reading, not a correction of them.

---

# 9. `personality.md` row 2.1: ABSENT, and the reason is the record's own rule

**The brief's step 3 ends *"row 2.1 moved"*. IT HAS NOT MOVED, and this file
says so rather than claiming it.**

**Measured here: `docs/architecture/personality.md` is not among the eight files
in 282's span** (§0). Nothing in that document changed. Three reasons, and the
first two are decisive on their own:

1. **This landing is not on origin, and the audit's own rule binds the row move
   to the landing push.** (**It is on origin as of 2026-10-25T23:20:00Z — §13.
   The reasoning in this item was true when written and the row move is now
   DUE, recorded as owed in §13.5 rather than taken retroactively here.**) CLAUDE.md: *a landing updates the section AND moves
   the audit row in the same push.* 282 has no push. **A row moved now would be
   re-tensed twice** — once for the red re-receipt and once for the publish —
   and that is precisely the reason results 275 §5.10 gave for not moving this
   same row (read at `origin/main`, blob `acca917d`): *"a landing moves its row
   in the same push — 275 is not there yet."* **This file does not contradict
   that section; it is the same reason, one task later.**
2. **The status column cannot be set without saying something false.** The
   column holds exactly one of `LIVE`, `BUILT-OFF`, `NOT BUILT`, `READ OWED`,
   enforced by `tools/record_check.py`'s `check_audit_status_column`. 282's code
   is **in a worktree and not on origin**, which is not any of the four as they
   apply to a shipped row, and the three existing `| 2.1 |` rows at
   `origin/main:docs/architecture/personality.md:818`–`:820` (blob
   `745971da`) carry `LIVE` about 174, 225, 230, 272 and 274. **One row cannot
   hold two statuses.**
3. **The prose is the planning session's**, by the same division 275 §5.10
   names, and this writer's deliverable is one results file.

**What whoever moves it needs is written here and does not have to be
invented**, which is the point of saying it early. The row's **existing note at
`:818` already cites this landing's own window** — *"the deliberate wrong-order
start of 09:18:46Z"* — and the note at `:820` cites it again — *"the 09:18:46 to
09:21:36Z gap held 0 turns of any role or source, so it is UNMEASURED and not
clean"*. **That is the degraded window of outage #7, already in the architecture
of record, described as a gap nobody could read.** The honest sentence 282
earns, for whoever writes it:

> *when the store comes back the camera says where it stands: a close the
> degraded sink dropped is restated from live state, stamped at the upgrade and
> marked `late_close`, and the span a reader gets from it is an upper bound and
> says so.*

**What it may NOT say**: that the robot knows how long it was blind across a
store outage (it does not — §1.4, and the bound is 274.862 s against at most
107.283 s); that the seven historical outages are closed (they are
right-censored — §3); or that any of this is live (§0).

**Row 2.1 is therefore recorded as ABSENT in this file and OWED at the
landing.**

---

# 10. What 282 does NOT do, and the state that would change each number

Each of these is a reading nobody has taken, named with the state that would
move it — not a caveat.

1. **No row 282 writes exists in the live store.** `late_close` is on **0 of
   39** recovered rows (§1.5). The state that changes it: a camera outage that
   closes while perception's store sink is degraded, after this lands. Until
   then every figure in §1.4 about the published bound is **computed from the
   fixture and from the 8th outage's stamps**, not read off a `late_close` row.
2. **The 8th outage stays open in the store.** 282 writes **no** row about it:
   the writer can only speak for an outage open **in the live process at the
   upgrade** (§3.2), and that process exited on 2026-10-19. **The record of
   outage #7 is permanently right-censored too** — it differs from the other
   seven in cause, not in remedy. The fix is for the **next** one.
3. **The `faults` hourly bucket stays wrong on a late close** (§5.3), by
   decision, because correcting it needs an instant nobody recorded.
4. **`blind_for_s`'s writer-subtraction branch has still never run on live
   data** — 0 of 39 (§1.5). 282's arms are its first exercise and they exercise
   the `None` path. The state that changes it: the first ordinary (non-late)
   recovery after 274's publish.
5. **The dry run has still never been run against the real store by this
   task.** The amendment's arm drives the whole script against a `tmp_path`
   sentinel (§6.1). `camera_wayback.sh` has **never run live** and its live run
   waits on decision 109, as its own header says. **What is proven is the
   route, not the live walk.**
6. **The re-receipt on the union is OWED** (§8.6), and so is the publish — which
   is the perception restart's, `tools/restart_ordered.py`, with the step line
   the rules require. **No unit was restarted for this file.**
7. **`personality.md` row 2.1** (§9).

---

# 11. Corrections to the record and to what this writer was handed

Everything in this section is a premise this writer was given, checked, and
found wrong. Each names the measurement that refuted it.

1. **"The diff you are documenting: `git diff origin/main..HEAD`, 8 files,
   1005+/13-."** The two halves disagree today: that range reports **15 files,
   1011+/106-**, because `origin/main` moved four commits ahead of the
   merge-base. The 8-file figure is right against `merge-base`
   `edd35895` and is the span this file documents. (§0; measured here.)
2. **"274 fixed the 7."** The store reads **8 open** today, unchanged since
   before 274. 274 landed a **record** (`tick_stopped.camera_since`), not
   closes, and its own −7 is explicitly a projection. (§2; measured here plus
   274's own words at blob `97bf4503`.)
3. **"Three of the five tolerated `FAILED` entries are in a file 282
   created."** The file was created by **task 33 Part C at `378b6527` on
   2026-09-12**; 282 **modified** it. (§8.4; measured here by
   `--diff-filter=A`.)
4. **"Both invocations reduce to 10,484 collected."** NOT REFUTED — the relayed
   figure was right, and this file's first draft was wrong to contradict it.
   10,485 is the **cells sum**, not `collected`; `pytest --collect-only -q -m
   replay` prints `6/10484 tests collected (10478 deselected)`. Corrected in
   §8.5 before publication. (§8.5; measured here with the collect instrument,
   not reconciled from the logs.)
5. **"Row 2.1 moved."** It did not, and under the audit's own rule it should not
   have, yet. Recorded **ABSENT** with the reason. (§9.)
6. **"`HEALTH_WRITES` and `row_keys` updated in both copies"** (the brief's own
   step 2). Neither needed updating and the sentence presumes a declaration site
   that payload **field** names on this event do not have. (§5.4; measured
   here.)
7. **The `-wal`/`-shm` instrument.** The obvious evidence that the dry run did
   not write is that the sidecars are absent — and it is false: a `mode=ro`
   reader creates them. Measured before it was trusted, and the finding is in
   the production docstring. (§6.3.)
8. **The amendment's own last clause** — *"asserts it was not opened"* — is
   unsatisfiable on the route the amendment's own first half offers. Declared as
   a **deviation** with the assertion restated as "never opened **for
   writing**", plus a positive control. (§6.1.)

**Two places where this file declines to state a figure it could have
guessed**, both marked ABSENT above: the **+6-day control's test selection**
(§8.3 — one arm passed, and which arm is not in the log) and the **receipt's 16
skips by name** (§8.5 — counts only, and naming them needs `-rs` on the gate,
which is 274's open item and not this one's).

---

# 12. `make lint`, the one gate this file ran

**Run in this worktree after the last edit to this file and before the commit**,
with `UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv` and `UV_NO_SYNC=1`
exported, because since task 179 **`personality.md` and every brief or results
file numbered 176+ are inputs to `make lint`** and a docs-only commit can red
the lint gate. Its three commands' output lines are reported with this commit,
and `tools/record_check.py`'s own count of results files numbered 176+ **moves
by one** with this file — the receipt's lint log (§8.1) read **99** before it.

**The PYTEST CLAUSE held: no pytest, no `make test`, no `make test-overlay`, no
`make test-orders`, no `make test-clock`, no `four_gates.sh` and no
`window_receipt.sh` was run for this file.** The code's gates are section 8's
and they are the receipt's, not this writer's.

## 12.1 The three output lines, measured here, and which of the three can see this file

**Measured here, in this worktree, 2026-10-25 21:3xZ, with the file STAGED
(`git add` of the one path; never `git add -A`):**

    uv run ruff check .                    -> All checks passed!                  (rc 0)
    uv run python tools/shadow_lint.py     -> shadow-lint: 679 files clean, from git ls-files
                                              (tracked files only; untracked are never
                                              linted); 2 line(s) carry `# shadow-lint: ignore`   (rc 0)
    uv run python tools/record_check.py    -> record-check: 108 brief(s) and 100 results
                                              file(s) numbered 176+, 49 audit row(s),
                                              37 mind/social knob(s), 45 section(s) in
                                              docs/architecture/personality.md
                                              record-check: clean                 (rc 0)

**`record_check`'s results-file count moved 99 → 100**, which is this file, and
the receipt's own lint log (§8.1) shows **99** at 19:20:53Z. **That is the
denominator check, and it only works once the file is STAGED**: run first with
the file written but untracked, `record_check` printed **99** and `clean` — a
true verdict about a population this file was not yet in. *A lint gate's
population is `git ls-files`*, so an unstaged results file is invisible to it
and the pass means nothing about the file.

**And two of the three are ABSENT about this file rather than green on it.**
`ruff check .` and `shadow_lint.py` both printed the **identical** line before
and after staging — 679 files, 2 ignores — because their population is Python
source and this file is Markdown. **`record_check` is the only one of the three
whose subject includes a 176+ results file**, which is exactly why task 179 put
it in `make lint`. Reporting all three as "green on this file" would be three
verdicts where there is one.


## 13 THE UNION RECEIPT, THE PUSH, AND THE READS THAT SAY IT IS IN FORCE

Everything in this section is **measured on gx10-1 after the re-receipt**, and
each figure is marked for where it was read.

## 13.1 `gates282b`: FULL, five gates at 0, and the clock gate now says OK

The tree under receipt is `fcfd1ad857371706014a58c534128caea4dac7ef` (HEAD
`d83a8e42b3447c38fe9e4ba1de791aa2a1e8a7f3`), this file's commit **rebased onto
`dfcd8305`**, which is gx10-2's census fix. Mode **FULL** by the classifier, for
the same reason as before: `perception/src/perception/tick.py` is under
`perception/`. Read from `/home/ryan/bench-archive/282b/gates282b.log`:

    tree fcfd1ad857371706014a58c534128caea4dac7ef HEAD d83a8e42... dirty 0
    GATE lint          exit 0
    GATE test          exit 0
    GATE test-overlay  exit 0
    GATE test-orders   exit 0
    GATE test-clock    exit 0
    RECEIPT end 2026-10-25T23:08:54Z sum-of-exits 0 over 5 gates
    mode agrees: this wrapper and the receipt header both say FULL
    ######## DONE (mode=FULL four_gates=0 engine=0)

**BOTH test invocations, not just the first** (`gates/test.log:1202` and
`:1217`): `10451 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in
637.56s` and `5 passed, 2 skipped, 10478 deselected, 2 warnings in 75.55s`.
Reading only the first is the error this file's §8.5 was written against.

**The clock gate's own verdict file** — the smallest file in the gate directory
— now reads, identically at **+30, +180 and +400 days**:

    OK: the 5 known artefacts and nothing else
    test-clock: no literal in tests/ is inside a window the clock is
      walking towards, out to 400 days.

**That is the same instrument that produced the four CALENDAR FINDINGS of §8.2,
run over a tree that carries the fix.** The allowlist was not touched to get
there: `ARTEFACTS` is the same five ids, and `check()` reds on a STALE entry as
well as an unexpected one (§8.4), so an allowlist edit could not have bought
this verdict quietly.

## 13.2 gx10-2's fix, verified here before the receipt was armed

A peer's count is not this box's reading, so the fix was driven here first, in
the rebased worktree, with `pytest_clock_shift` asserted importing from inside
it (`/home/ryan/b282/wt/tools/pytest_clock_shift.py`):

    +0   days: 17 passed in 1.40s   rc=0
    +30  days: 17 passed in 1.26s   rc=0
    +400 days: 17 passed in 1.19s   rc=0

**The first attempt at that read returned `rc=1` at all three offsets with no
summary line, and it was an instrument fault, not a red**: `pytest_clock_shift`
lives in `tools/`, which `Makefile:250` puts on `PYTHONPATH` for the gate and
which a hand-run does not inherit. `ModuleNotFoundError: No module named
'pytest_clock_shift'` was in the log. **A broken instrument and a broken subject
read alike; the log said which one this was.**

## 13.3 ON ORIGIN

    ANNOUNCE  gx10-1  --push  9 path(s)  tree fcfd1ad8...  at 2026-10-25T23:19:54Z
      base dfcd8305  (merge-base HEAD origin/main; fetched 2026-10-25T23:19:54Z)
    ON ORIGIN d83a8e42...  tree fcfd1ad8...  at 2026-10-25T23:20:00Z

`push_gate.sh --push` was given the **tree id**, not a path. The push crossed
this box's own green window (`refs/push-take/receipt-done-gx10-1-1792972367`),
which is held for exactly that purpose, and released it afterwards.

**The other box's hold was read as released from origin, not from a message**:
`refs/push-take/receipt-gx10-2-1792970221` was **absent** from
`git ls-remote origin 'refs/push-take/*'` at 23:19:29Z, and gx10-2's announced
due time of 23:15:01Z had passed. The announcement went to both boxes with the
base printed so either can re-derive it.

## 13.4 IN FORCE, which a green receipt does not prove

`git diff --name-only HEAD origin/main` over the live tree showed **`brain/src`
(2 files) and `perception/src` (1)** moved, so this publish cost a restart; a
docs-only move would not have.

    live tree 36ba8c90 -> d83a8e42 by pull --ff-only, dirty 0
    quiet gate: GATE OPEN (exit 0), five clauses; clause 5 courtesy WAIVED at
      0 s by Ryan's 2026-10-03 ruling, his quiet 3573.8 s MEASURED and printed
    ordered restart: brain.service 23:21:15 -> the store socket ANSWERED after
      2.278 s (3 probes) -> perception.service 23:21:18
    both units: active

**The in-force instrument is each changed module's `.pyc` mtime against its own
unit's `ExecMainStartTimestamp`, and all three land after it:**

    brain.service      started 23:21:15
      brain/.../store/__pycache__/store.cpython-312.pyc              23:21:15.773
      brain/.../console/__pycache__/perception_views.cpython-312.pyc 23:21:16.007
    perception.service started 23:21:18
      perception/.../__pycache__/tick.cpython-312.pyc                23:21:19.061

Perception's first minute: **4 journal lines, 0 WARNING, 0 ERROR**, then
`tick_started` at 23:21:22.255Z and a `tick_summary` at 23:22:22.288Z over 567
ticks with 462 fresh frames. **The gate was re-run chained to the restart**
(`quiet_gate && restart_ordered`) rather than read and then acted on, because a
verdict read minutes before an action is not the verdict that gated it.

## 13.5 What this landing does NOT yet show, and what it now owes

**282's late-close path has never fired on this robot.** Measured read-only
against the live store, source-scoped:

    SELECT count(*) FROM ledger WHERE source='perception' AND json LIKE '%late_close%';
    -> 0

and the newest `store_upgraded` row is **2026-10-19T09:21:36.507Z**, five days
before this landing. **The window 282 instruments has not occurred since the
code went in force**, so every claim in this file about the late close rests on
its test arms and not on a live firing. This is the same owed shape as 275's
first live rung: it is **OWED, not absent**, and it cannot be manufactured — it
needs a real store outage with a camera outage open across it.

**Also now due: the `personality.md` audit row.** §9 declined to move it because
the audit's rule binds the move to the landing push and there was no push. There
is one now, at 23:20:00Z, and the row did not move with it. The row's prose for
this family was written by the planning session for 275, so the move is
**recorded here as owed to that session** rather than taken unilaterally in a
follow-up commit — but it IS owed, and this paragraph exists so the omission is
in the record rather than only in the diff.

## 13.6 Two instrument faults of mine at the arm, both caught before they decided anything

**The replay arm's precondition is "no other pytest on the box", and my census
of it counted itself.** `ps -eo args | grep '[p]ytest'` matched the shell running
the pipeline, because my own `echo "pytest processes"` put the word in that
shell's argv. It read **2**, then **3**, all of them its own subshells, and it
refused to arm on a precondition that was in fact clean. **A pattern that can
match the searcher counts a pool and calls it a population.** The cure is
structural rather than a better regex: the pattern now lives in a script FILE,
so no command line carries it, and it matches a pytest **entry point**
(`-m pytest`, `/bin/pytest`) instead of the word anywhere in a line.

**Then the positive control for the new census was blind.** The first control
started a `--collect-only` that exited before the sample, so the census read
**0 with nothing alive** — a zero that meant ABSENT. Re-run against a subject
held alive across samples it read **COMPETING=1 while it ran and 0 after**, and
only then was the 0 believed and the receipt armed. **A control that cannot see
its own subject agrees with every verdict.**

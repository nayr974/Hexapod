# 275: the boxes fix the camera themselves

**This file is 275's record and it is filled step by step.** The brief
(`docs/tasks/275-the-boxes-fix-the-camera-themselves.md`, read at origin/main,
blob `ddf1270c01fd6426761c60c29b80f5ac4815c87b`, 110 lines, five amendments)
orders step 0 first and step 1 next, and both are done: **part 0 is the root
reading and part 1 is the census and the bound.** Steps 2, 3, 4 and 5 append
their own sections under their own numbers as they land; the ladder was being
built in another worktree while this was written, and nothing below describes
code that this file has seen run. **Nothing here is edited by a later step: a
later step appends.**

**Serves `docs/architecture/personality.md` section 2 (row 2.1, the blind-room
block) — and no row of `personality.md` moved in these two parts.** Row 2.1 is
275's row and 275 moves it, at the landing, with the ladder in the tree; parts
0 and 1 changed no code, no behaviour and no surface — part 0 is one read-only
probe on the Pi and part 1 is a census of rows already written. The row's own
vocabulary is specified below (part 0.3 for rung 2's two distinct readings,
part 1.5 for what the row must **not** be tensed as claiming), so that whoever
moves it has the words rather than inventing them.

## PROVENANCE IS MARKED ON EVERY FIGURE, and there are FOUR labels

- **measured by the orchestrator (gx10-1)** — the orchestrating session's own
  commands on this box, part 0's probe among them, 2026-10-25 10:49Z; its
  record is at
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-step0/record.md`.
- **agent-measured (census agent, gx10-1, 2026-10-25 10:52–11:02Z)** — the
  census sub-agent's own store reads, scripts and tables under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-census/`.
- **re-derived here (results agent, gx10-1, 2026-10-25 11:11–11:16Z)** — this
  writer's own independent script against the live store read-only
  (`PRAGMA query_only=ON`), output under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-results/`
  (`MARKER-275-results-agent-verify.py`, `-verify.txt`, `-verify2.*`,
  `-verify3.txt`). Thirteen figure groups were re-derived rather than copied;
  part 1.8 lists them and names what did not reconcile.
- **from the record** — quoted from results or decisions on origin/main, each
  with the blob hash it was read at.

A figure handed to this writer that did not reproduce is in part 1.8 with BOTH
values and both methods. **No pytest and no `make` target was run for this
file** — `make lint` included; the gates are the orchestrator's. The one tool
run here is `tools/record_check.py`, and its output is in part 1.8.

**THE SECTION THE PLANNING SESSION ASKED FOR IS 1.5.** It is the one place to
point at: the self-heal band, the overlap that refutes duration as a predictor,
and what "self-heal" can and cannot be said to mean. The bound itself is 1.6
and the rung projection is 1.7.

---

# 0. The root reading

## 0.1 Ryan's word, and the one command

**His words, his own session, RYAN-DECISIONS 110** (asked 2026-10-24 18:44Z,
answered 18:46Z; read at origin/main, blob
`95264be8a3e6279ea44f249eec0917d4f6665c4a`):

> "no, you understood my answer. gx10-1 may use sudo if it has access"

That is the authority for the probe and for nothing else. The brief's step 0
is one command, run once, from gx10-1's own Pi login by **gx10-1's own key**
(the key was never printed, copied or put in a message, and nothing of the
Pi's entered an argv but the constant):

    ssh -n -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10 \
        pollen@192.168.88.2 'id -un; hostname; sudo -n true; echo "SUDO_N_TRUE_RC=$?"'

**The reading, measured by the orchestrator (gx10-1):**

| | |
|---|---|
| stamp before | **2026-10-25T10:49:09.054394303Z** |
| stamp after | **2026-10-25T10:49:10.229749623Z** |
| login | `pollen` |
| host | `reachy-mini` (192.168.88.2) |
| `sudo -n true; echo $?` | **0** |
| ssh exit | **0** |
| stderr | **0 bytes** |

## 0.2 The effect: rung 2 is AVAILABLE, and nothing goes back to Ryan

The number is 0, so by the brief's own step 0 **rung 2 — the one root command
`sudo -n systemctl restart reachy-mini-daemon` — is AVAILABLE.** The brief's
non-zero arm is **not** taken: rung 2 is not marked UNAVAILABLE in the row's
vocabulary, it is not built around, and the `NOPASSWD`/sudoers question the
brief would have had the planning session open for Ryan **does not need
asking**. One probe answered the whole thing, which is what the discriminator
was chosen for.

## 0.3 THE LIMIT, recorded rather than inferred past

`sudo -n true` returning 0 proves **non-interactive sudo for `true`** — the
discriminator the brief itself names — and does **not** separately prove that
`systemctl restart reachy-mini-daemon` is permitted by the Pi's sudoers
policy. **No second probe was run**: `sudo -n -l` is a third sudo form nobody
granted, and the restart is not run against a healthy robot (the robot's live
session is Ryan's conversation, not a bench). Step 4's first live firing
therefore stays **OWED** as the brief writes it, and rung 2's first real exit
code is a reading still to be taken.

The consequence is in the row's vocabulary, and it is why that vocabulary needs
two words and not one: **a non-zero exit from the eventual rung-2 command is a
DISTINCT reading from this 0.** One says the command was never available to
this box at build time; the other says the policy refused this box at firing
time, which is new information about the Pi and not a repetition of part 0.

- **unavailable-at-build** — step 0 read non-zero, rung 2 was never armed.
  Not this landing's state.
- **refused-at-firing** — step 0 read 0, rung 2 was armed and attempted, and
  the root command came back non-zero. Unmeasured, and the row must be able to
  carry it.

---

# 1. The census, the bound, and what duration cannot tell anybody

The brief's step 1 is one sentence with a lot inside it: over the 47 outages
(distinct `$.since`, results 272's query) and 274's step 0 per-row truth, how
long each outage ran before it closed, split by kind, and a bound chosen from
that distribution so that the outages which healed on their own are not
restarted. The floor rule applies in full: **a threshold is set from the
measured distribution, never by analogy.**

## 1.1 The population: 47 outages by two methods, 39 closed and 8 right-censored

**An outage is a PAIR and the pair joins on the writer's own key** (results
272 section 1, origin blob `89a072542992c1113b3bdbf7a7410008b0b0c604`):
`camera_fault` carries the outage's start in `$.since` once per fault-report
cadence, `camera_recovered` carries the SAME `$.since` once on the way back.

**Re-derived here, two methods, 2026-10-25 11:11:40Z:**

| quantity | value | method |
|---|---:|---|
| `camera_fault` rows all-time | **26,554** | `source='perception'`, `$.event='camera_fault'` |
| distinct `$.since` | **47** | `COUNT(DISTINCT json_extract(json,'$.since'))` |
| distinct `$.since` | **47** | every fault row regrouped by its key in Python |
| rows with a NULL or non-text `$.since` | **0** | `typeof()` over the key |
| fault rows with a NULL `$.state` | **0** | — |
| `camera_recovered` rows all-time | **39** | — |
| recovered `$.since` values that are one of the 47 | **39 of 39** | set difference; **0 orphans** |
| closed + right-censored | **39 + 8 = 47** | no remainder |

This equals 272's published figure exactly — 272 measured 26,554 / 47 / 39 at
2026-10-24 18:50Z, the census agent read the same three numbers at 2026-10-25
10:52Z, and this writer read them again at 11:11Z. **Three reads, one set of
numbers: no fault row has been written since 272, which is itself the cheapest
confirmation that the camera has been well all week.**

**`source='perception'` on every query is not decoration, and the plan is
asserted rather than assumed.** 272's query as written carries no source
clause and its plan is `SCAN ledger`; with the clause the plan is
`SEARCH ledger USING INDEX ledger_source_event_id (source=? AND <expr>=?)`,
asserted present in the script before any count is taken (re-derived here; the
script aborts if the index is absent from the plan). Both forms return 47.

**And the filter is licensed by a source census, which came back with two NULL
buckets that are ABSENT and not zero.** Of the store's 24 sources, 22 return a
clean `0 / 0` for the two events and `perception` returns `26,554 / 39`: the
event has exactly one writer. Two buckets, `model_gateway` and `scheduler`,
came back **NULL** rather than 0, because their `json` column holds a
double-encoded string, so `json_extract` returns NULL on every one of their
rows and `SUM` over all-NULL is NULL. That is ABSENT, not zero, until read a
second way, and the second way is a text match over the column:

| source | rows | `typeof(json)` | rows whose text contains either event name | rows yielding a non-NULL `$.event` |
|---|---:|---|---:|---:|
| `model_gateway` | 67,971 (agent-measured 10:52Z) / **67,988** (re-derived here 11:16Z) | `text` | **0** | **0** |
| `scheduler` | 43,088 (agent-measured 10:52Z) / **43,112** (re-derived here 11:16Z) | `text` | **0** | **0** |

The row counts differ between the two reads by +17 and +24 because both tables
are being written to live; the load-bearing figure, **0**, is identical at both
reads. The filter loses nothing.

## 1.2 The kinds: one state per outage, and a passage too short to be written

**Re-derived here: 0 of 47 outages carry more than one `$.state` among their
own fault rows.** Every outage is one kind for its whole recorded life, so
"split by kind" is a partition and not an attribution:

| kind | outages |
|---|---:|
| `error` | **39** |
| `frozen` | **4** |
| `dark` | **4** |
| total | **47** |

This is the census 272 section 12 had INVERTED and corrected (`frozen` is 4 of
47, not 43 of 47), and it is the reason the brief's trigger is on every fault
kind: the live predicate the retired recovery path reads covers `dark`, which
is 4 of 47.

**AND A PASSAGE SHORTER THAN THE DARK CLOCK WRITES NO ROW, SO IT IS ABSENT AND
NOT ZERO.** `DARK_AFTER_S = 15.0` (`perception/src/perception/ingest_head.py`,
module constant, re-read here in this worktree at blob
`eeec9f0b65f1bccc25d09e884adc8cfcfb1ee690`; the same clock gates the standing
fault's `error` branch), so a camera that passes through `error` for less than 15 s
and recovers leaves **no `camera_fault` row at all**. The brief's fourth
amendment is the live instance of this: the 2026-10-23 stall's 2,160 fault
rows are all `frozen` and 0 carry `error`, and the Why's "`error` then
`frozen`" was corrected to "`frozen` throughout" — not because the passage
through error did not happen, but because a passage that short is unrecorded.
**Every count in this part is therefore a count of RECORDED outages, and the
population of real camera faults is at least 47.**

## 1.3 The duration distribution by kind, and the eight spans that are not durations

**Duration is `camera_recovered.$.at` minus `$.since`, over the 39 closed
outages only.** The 8 outages with no closing row are **RIGHT-CENSORED** and
are reported below as **spans** (last fault row minus `$.since`) in their own
block: a span is a floor on a duration and is never called one.

| population | n | min | p25 | median | p75 | p90 | max |
|---|---:|---:|---:|---:|---:|---:|---:|
| CLOSED, `error` — duration s | **31** | **15.686** | 29.480 | **36.409** | 57.028 | 1,165.988 | **19,178.660** |
| CLOSED, `frozen` — duration s | **4** | **916.066** | 16,531.701 | **51,426.729** | 84,448.281 | 90,445.407 | **94,443.490** |
| CLOSED, `dark` — duration s | **4** | **76.518** | 111.478 | **149.692** | 186.847 | 205.915 | **218.627** |
| CLOSED, all kinds — duration s | **39** | **15.686** | 30.430 | **48.543** | 156.242 | 16,009.541 | **94,443.490** |

The `n`, min, median and max columns are re-derived here; the p25/p75/p90
columns are agent-measured and were not re-derived individually.

**`frozen` and `dark` are printed in full, because n is 4 and a quartile over
four numbers is three-quarters interpolation.** Re-derived here:

- `frozen`, all four, seconds: **916.066, 21,736.913, 81,116.545, 94,443.490**
- `dark`, all four, seconds: **76.518, 123.131, 176.254, 218.627**

**The 8 right-censored spans, re-derived here, all `error`** (0 `frozen` and 0
`dark` are censored — ABSENT, not zero): **96.558, 105.875, 180.215, 2,620.929,
4,661.918, 8,526.259, 10,001.891, 11,138.869** seconds. These are the outages
whose record stopped mid-fault, which is 274 step 2's subject; seven of the
eight are that defect and the eighth is a different one (274 section 5.4).

**EVERY DURATION WAS RE-DERIVED BY A SECOND INSTRUMENT AND THE TWO AGREE TO
11 ms.** Method A is wall clock, `$.at` minus `$.since` off the row stamps.
Method B is the writer's own monotonic clock: `$.seconds` on the outage's LAST
fault row plus the wall gap from that row to the close. Re-derived here over
all 39 closed outages: **median |A−B| = 0.0000 s, max |A−B| = 0.0110 s**, the
maximum on outage `2026-10-18T21:19:33.473Z` (A 15.834, B 15.823). Over all 47
the row-span comparison is max 0.0120 s. The two clocks are not independent of
the same process, so this is a consistency check and not a corroboration — it
rules out an arithmetic or timezone error in either, which is what it was run
for.

## 1.4 The intervention split, and how each of the three human closes was evidenced

A duration only bounds a self-heal if the camera actually came back **by
itself**. Two independent questions have to be answered per outage: did the
closing row record a **genuinely fresh frame**, and is there **evidence of a
human** in the close. Human evidence takes priority over freshness, because a
fresh frame produced by Ryan's own restart is not a self-heal.

**Freshness is 274's step 0 per-row truth and it is re-derived here.** D1 is
frame identity (`last_fresh_etag`/`last_fresh_seq` are assigned only in the
FRESH branch, the recovered row copies them, so identity that did not move
across the outage means the row was not written on a fresh observation); D3 is
the successor outage's own fault clock, and it can prove FALSE and never REAL.
Re-derived here in this writer's own implementation, 2026-10-25 11:11:40Z:

| `$.was` | FALSE | REAL | UNDETERMINED | total |
|---|---:|---:|---:|---:|
| `error` | 17 | 13 | 1 | 31 |
| `frozen` | 4 | 0 | 0 | 4 |
| `dark` | 4 | 0 | 0 | 4 |
| **TOTAL** | **25** | **13** | **1** | **39** |

**That is 274's published census (25 FALSE / 13 REAL / 1 UNDETERMINED,
section 5.2, origin blob `97bf450338e135426d72c8087fdc82390fc9d355`) reproduced
exactly, including D1-alone's intermediate 24/13/2 and the single row D3 moves
(recovered id 33357, `dark`).** 274 publishes a SECOND census of the same 39
rows beside it — step 1's commit `ee9bfeb3` reads **26 FALSE / 13 REAL / 0
UNDETERMINED** (error 18, frozen 4, dark 4) — and the two disagree about
exactly one row, **recovered id 2147083** (`2026-10-18T21:19:33.473Z`, `error`,
one fault row 0.753 s before `at`, `etag` and `seq` NULL on both sides, 209
consecutive refusals). 274 rests on their agreement and so does this part: no
reading makes the not-fresh count fewer than 25 or more than 26, and **both
censuses put the same 13 rows in REAL**, which is the only column the bound is
built from. The disputed row is UNDETERMINED here and is counted in neither
the self-heal population nor the not-a-heal one.

**The split over the 47, re-derived here:**

| bucket | n | what it means |
|---|---:|---|
| **SELF-HEAL** | **11** | closed on a genuinely fresh frame with no evidenced human intervention |
| **HUMAN** | **3** | a human close is evidenced in the record (2 of the 3 also closed on a fresh frame) |
| **NOT-A-HEAL** | **24** | the close was not written on a fresh observation (D1/D3 FALSE) |
| **UNDETERMINED-FRESHNESS** | **1** | recovered id 2147083, the row the two censuses disagree about |
| **RIGHT-CENSORED** | **8** | no closing row at all |
| SUM | **47** | of the 39 closed: 3 + 11 + 24 + 1 |

**13 fresh closes minus the 2 fresh ones that are evidenced human = the 11 the
bound is measured on.** The three human closes, each with its evidence named:

**(1) `2026-09-13T11:21:09.074Z`, 19,178.660 s, closed 16:40:47.734Z on a
fresh frame — a power cycle.** From the record: results 111 (origin blob
`26a0856ae9fe9abeec850fd3b3a0479098198575`, the `--no-wake-up-on-start` row)
states "The Pi has not rebooted since 2026-09-13T16:36:44Z", which puts a
**boot 4 m 3.7 s before this close**; and results 36 (origin blob
`d63cb74c84d1077117d6d8a1e08acdd857252f9c`, the untested-rules table) calls
the same five-hour outage a **power cut with the Pi ABSENT**, not flapping.
Hardware, and hardware is Ryan's hand.

**(2) `2026-10-19T12:05:41.037Z`, 15,217.261 s, closed 16:19:18.298Z on a
fresh frame — the robot was off and he said so.** From the record:
`docs/HANDOFF-PLANNING-SESSION.md` (origin blob
`4659a2d58126ae5df0cd6ae9b6714920b7cc939f`, line **381**; the census agent read
the same line at **:375** an hour earlier and the file grew at the top between
the two reads) carries a section dated 2026-10-19 16:25Z whose first words are
Ryan's own: **"the robot is back online"**. From the store, re-derived here:
this outage's `head_fetch_recovered` row (id 2205760, ts 16:19:18.298Z) carries
`fail_class 'unreachable'`, **468 attempts**, 15,217.224 s and 187,988 skipped
fetches — unreachable, not refused, which is a robot that is **off** rather
than a camera that is wedged.

**And ~10 minutes of that close are unexplained.** The handoff records the time
he said it only as `(16:0xZ)`: the minute is not in the record. So the gap from
his sentence to the first fresh frame at 16:19:18.298Z is **at least 10.3
minutes and at most 19.3 minutes** (re-derived here from both bounds of
`16:0xZ`). Nothing in the store says what happened inside it — whether the Pi
was still coming up, whether the app had started and the camera had not, or
whether perception's own backoff was still in a long sleep. It is named here
because it is the one window in this census where a human's word and the
store's first fresh frame are minutes apart with no instrument between them,
and because the ladder being built will have to wait through exactly that
shape.

**(3) `2026-10-23T22:57:25.524Z`, 21,736.913 s, closed 2026-10-24T04:59:42.437Z
NOT on a fresh frame — a new app instance, and his own word.** From results 272
(section 9.1's timeline and section 9.5): a **NEW Pi app instance started
04:59:47.966Z**, which is **5.529 s AFTER the closing row** (re-derived here
from the two stamps), under a new ETag salt (`beb54217` → `a49a76fe`,
agent-measured from the Pi by 272), with the frame counter restarted rather
than continued from 5,542,031. And from the record, Ryan's own words on
RYAN-DECISIONS 109 quoted in 272 section 13: **"the camera is already fixed. I
would prefer the boxes do any fix themselves"** — the sentence that is this
brief's authority is also the evidence that the close was his.

**TWO CORRECTIONS TO THE BRIEF'S OWN WHY, both about this outage.** (a) The
Why names one date, 2026-10-23, so its "04:59Z" and "04:38Z" read as that day;
**both are 2026-10-24** (272: the closing row at `2026-10-24T04:59:42.437Z`,
the robot's one utterance at `04:38:01.758Z`). The outage spans midnight and
the stall's start, 2026-10-23 22:57Z, is right. (b) The Why says "Ryan
restarted the body app himself": the store can show a **new app instance** and
cannot name the hand that started it. His word on 109 and the brief's own
sentence carry the agency; this file does not promote the new instance into
proof of who caused it.

## 1.5 THE ONE PLACE TO POINT AT: duration carries no signal about healing, and "self-heal" names an agency this store cannot

This section is the one the planning session asked for. It holds three things.

**(a) THE SELF-HEAL BAND IS [29.416, 108.604] s.** Re-derived here, the 11
self-healed outages' durations in seconds, sorted:

    29.416  30.179  30.682  36.293  36.409  40.835  46.808  48.543  48.787
    49.325  108.604

All 11 are `kind=error`. **No `frozen` and no `dark` outage in this store has
ever closed on a genuinely fresh frame** — 0 of 4 and 0 of 4, which is ABSENT
rather than evidence that they cannot, since the denominator is four in each
case.

**(b) THE BAND DOES NOT SEPARATE, SO DURATION CARRIES NO SIGNAL ABOUT WHETHER
AN OUTAGE WILL HEAL.** Re-derived here over the 36 non-self-heal outages,
taking each one's end of blindness by the tightest instrument it has (on a
fresh close the recorded `$.at` IS the truth; on a non-fresh close the
recorded `$.at` is a floor, so the first fresh frame after it is used; on an
unclosed outage the last fault row's span, right-censored):

| where the 36 non-self-heal outages fall against [29.416, 108.604] s | n |
|---|---:|
| **INSIDE the band** | **11** |
| below it | **6** |
| above it | **19** |

The 11 inside, with their kind and bucket (agent-measured, and the count
re-derived here): 31.321 s, 33.460, 33.836, 36.673, 39.886, 43.955, 55.382,
60.379, 96.558, 98.835, 105.875 — nine NOT-A-HEAL and two RIGHT-CENSORED, all
`error`.

**So an outage of 40 s may heal and may not, and nothing in the duration tells
them apart.** The consequence is stated as plainly as it can be: **`bound_s` is
a PROTECTION FLOOR, not a predictor.** It answers one question only — "has this
outage already run longer than any outage that ever healed itself?" — and the
answer being yes does **not** mean this outage will not heal, only that no
measured self-heal took this long. 11 of the 36 stalls would have been
restarted no earlier than they are now had they been left alone, and 6 of them
are below the floor and would never be touched at all. Anyone who reads this
bound as a classifier is reading a number that was never fitted to one.

**(c) ALL 13 FRESH CLOSES CAME BACK ON A NEW PI APP INSTANCE, SO "SELF-HEAL"
NAMES AN AGENCY THE STORE CANNOT.** The ETag the Pi serves is
`<salt>-j<seq>`, and the **salt is one app instance**, not a per-frame value.
Re-derived here over the store's own `tick_summary` rows: **54,467 ETags
parsed, 0 malformed and 0 whose parsed `seq` disagrees with the row's own
`$.last_seq`, 54 distinct salts, `seq` from 4 to 6,496,651**, and a single salt
spanning `seq` **616 → 5,542,031** across 6,434 rows (salt `beb54217`, the
instance that served the 2026-10-23 stall). One salt covers millions of frames;
53 of the 54 salts cover more than one `seq`. The salt is the instance.

Across the 13 fresh closes, re-derived here: the salt **DIFFERS** across the
close in **10 of 13**, is **the same in 0 of 13**, and in the remaining **3**
the pre-close salt is ABSENT (the fault rows carry a NULL `last_etag`) — and
those three recovered rows carry `seq` **111, 171 and 177**, a counter that has
just restarted. **There is no measured case in this store of the SAME app
instance resuming frames.**

So the word "self-heal" in this file means exactly this and no more: **the Pi
app came back WITHOUT the ladder, on a new instance, by an agency the store
cannot name.** A crash plus the daemon's own restart, a session's own stop and
start, something on the Pi nobody instrumented — the store distinguishes none
of them. **That agency is UNDETERMINED**, and the 11 durations the bound is
built from are 11 measurements of how long the robot was blind before something
unidentified restarted its app.

**AND SO ROW 2.1 MUST NOT BE TENSED AS THOUGH THE ROBOT CAN TELL A SELF-HEAL
FROM A STALL.** It cannot, this landing does not give it that, and 1.5(b) is
the measurement that says so. The row may say that a fault older than
`bound_s` is acted on, that the floor is set so that no measured self-heal
would have been restarted, and that what the ladder does is **restart the app
rather than diagnose the fault**. It may not say that the robot waits for the
camera to heal and intervenes when it will not, or that the bound separates
the two cases, or that an outage past the bound is a stall. The honest tense
is: *past this floor the robot stops waiting.*

## 1.6 `bound_s` = 108.604 s

**`bound_s` = 108.604 s.** This is my decision as the box owner and the reason
is recorded here rather than put to anybody: the floor rule names the measured
distribution as the authority, the distribution is in 1.5(a), and the choice
between the three candidates in it is an owner's call with its arithmetic
shown.

**The rule sentence, which is what the row and the code should both say:**
`bound_s` is the **maximum time-to-close over the 11 outages that closed on a
genuinely fresh frame with no evidenced human intervention**; a ladder armed
at `t > bound_s` restarts **0 of 11** of them.

**The arithmetic, re-derived here:**

| quantity | value |
|---|---:|
| the 11 self-heal durations | the sorted list in 1.5(a) |
| **max** | **108.604 s** (outage `$.since 2026-09-15T03:22:22.527Z`) |
| second largest | 49.325 s |
| the gap between them | 59.279 s (**2.20×**) |
| p90 / p75 / median | 49.325 / 48.665 / 40.835 s |
| self-heals a ladder at `t > 108.604 s` would restart | **0 of 11** |
| self-heals a ladder at 272's `CAMERA_OUTAGE_STALE_AFTER_S` = 60.348 s would restart | **1 of 11** |
| self-heals a ladder at 49.325 s would restart | **1 of 11** |

**272's 60.348 s is not this bound and was never a candidate for it.** It is
the console's staleness bound, derived from the fault cadence
(`10.058 × 6`, results 272 section 1.4) — a bound on how old a fault ROW may
be before a reader calls it stale, which is a different question with a
different subject. Carried here only to show what it would have cost: one
self-heal restarted.

**THE SECOND DERIVATION AGREES TO 1.181 s.** The bound measured by the
upper-bound instrument instead — the first fresh-gated row after the close,
minus `$.since` — gives a maximum of **109.785 s** over the same 11 outages
(re-derived here; the 11 values run 30.290 to 109.785 s). The **1.181 s**
difference sits inside the REAL-row instrument lag band that 274 section 5.3
measured on exactly these rows, **[0.107, 4.949] s, median 1.225 s**: on a
genuinely fresh close the recorded `$.at` IS the truth, so the whole of that
band is the measuring instrument's own lag and none of it is error in the
field. The two derivations are the same number read through two instruments
whose disagreement has already been characterised.

**THE ROW THAT SETS THE BOUND IS A FRAGMENTATION ARTEFACT, AND IT IS KEPT
ANYWAY.** Re-derived here:

- The setting outage's `$.since` is **2026-09-15T03:22:22.527Z**.
- `tick_started` id 64418 is at **2026-09-15T03:22:22.523Z** — **4 ms earlier**.
- Its own first fault row carries **`consecutive=121`**: the child's very first
  fault report already had 121 consecutive failed fetches behind it.
- The preceding outage (`$.since 2026-09-15T03:20:29.525Z`) is one of the 8
  RIGHT-CENSORED, its last fault row at 03:22:15.400Z, with `tick_stopped`
  id 64417 at 03:22:20.526Z.

So this is **a new perception child that found the camera already faulted**,
and its `$.since` understates the real camera outage, whose start is the
censored predecessor's. **That is 274 step 2's fragmentation defect, and it is
the single row that sets this bound.**

**It is kept, and the reason is the subject of the comparison, not
convenience.** The live ladder will compare the **child's own** elapsed fault
time against `bound_s`: the fault reporter builds `seconds = now - since` from
`self._fault_since`, in-process state of the perception child, initialised to
`None` in its constructor and set when the camera leaves OK
(`perception/src/perception/ingest_head.py`, the fault state machine's
`due_report`, read here in this worktree at blob
`eeec9f0b65f1bccc25d09e884adc8cfcfb1ee690`). A fresh child's clock therefore
starts at its own `$.since` — exactly the quantity these 11 durations were
measured on. **The bound and the quantity compared against it have the same
subject, fragmentation included.** A bound derived from merged, true camera
outages would be compared against a child's partial clock and would be wrong
in the direction that matters: too high.

**The two alternatives were measured and rejected, arithmetic shown:**

| candidate | s | what it protects | why not |
|---|---:|---|---|
| (a) max of the 10 self-heals whose `$.since` is NOT a post-restart fragment | **49.325** | 10 of 11 | restarts one measured self-heal, and does it by discarding the one row whose subject matches the live comparison |
| **(b) max of all 11 as the writer's own key records them** | **108.604** | **11 of 11** | **adopted** |
| (c) the fragment pair MERGED (the censored predecessor's `$.since` to this close) | **221.606** | the same 11, plus the one true camera event behind the fragment | costs **+113.002 s of blindness on every stall**, for one historical row, against a clock that cannot see across a restart anyway |

**AND `camera_heal`'s 120 s WAS NOT ADOPTED.** The brain's disarmed
`CameraHealWatcher` carries `FROZEN_BOUND_S = 120.0`, `MIN_HEAL_GAP_S = 900.0`
and three heals an hour (`brain/src/brain/body/camera_heal.py`, re-read here at
blob `7e082e82535c9ed3373378ce314f90ab876e5727`), and its own bound is derived
from the measured capture interval — a different quantity with a different
argument. 108.604 s landing **11.396 s under** 120 s is **agreement with the
arithmetic above**, reported as agreement and nothing more; had the
distribution's maximum been 300 s this bound would have been 300 s.

## 1.7 The rung projection over the 47, and the assumption it rests on

**Which rung each of the 47 outages would have reached**, under
`bound_s = 108.604 s` and the rungs' own time budgets. The budgets are **read
from the tree and not from this distribution**: rung 1's worst case is
`STOP_CEILING_S 60 + START_CEILING_S 90 + CAMERA_CEILING_S 60 = 210 s`
(`tools/camera_wayback.sh`, the three ceiling defaults, blob
`92bea8a903a675149498fb80d4db5e8075957906`, byte-identical at 274's landing
commit `cac48195` and at this worktree's HEAD `1dcce8b8`). Thresholds:
**rung 1 at t > 108.604 s, rung 2 at t > 318.604 s, rung 3 at t > 468.604 s.**

| rung | outages | what it is |
|---|---:|---|
| **0** (never fires) | **28 of 47** | the outage cleared inside the bound |
| **1** (the app way back) | **6 of 47** | |
| **2** (the one root command) | **0 of 47** | |
| **3** (give up for a cooldown) | **13 of 47** | |
| SUM | **47** | |

By bucket (agent-measured; the totals re-derived here):

| bucket | rung 0 | rung 1 | rung 2 | rung 3 |
|---|---:|---:|---:|---:|
| SELF-HEAL (11) | **11** | 0 | 0 | 0 |
| HUMAN (3) | 0 | 0 | 0 | 3 |
| NOT-A-HEAL (24) | 14 | 5 | 0 | 5 |
| UNDETERMINED-FRESHNESS (1) | 1 | 0 | 0 | 0 |
| RIGHT-CENSORED (8) | 2 | 1 | 0 | 5 |

**THE ASSUMPTION IS LOAD-BEARING AND IT IS STATED: the projection assumes the
ladder changes nothing.** Each outage is replayed exactly as it ran, as though
the app restart had no effect on when the camera came back. That is
deliberately pessimistic — rung 1 IS an app restart, and a new app instance is
the only thing that has ever ended an outage in this store (1.5(c)) — and it
has two consequences that must travel with the table:

- **rung 3's 13 is an UPPER bound.** Every outage routed to rung 3 is one the
  ladder is assumed to have failed to fix; in reality rung 1 would have ended
  at least some of them, and each one it ends moves out of rung 3.
- **the 8 censored rows' rungs are LOWER bounds.** Their end of blindness is a
  span, which is a floor, so an outage shown at rung 0 or 1 may have run on
  past the next threshold. Two of the eight sit at rung 0 on a floor alone.

**And rung 2's 0 is not a verdict on rung 2.** It falls out of the shape of the
distribution — an outage either cleared well inside 318.604 s or ran for hours
past 468.604 s, and nothing in this store ends in the 150 s window between —
not out of any reading of whether the root command works. Which brings the
other half of the projection:

**RUNG 2's CEILING IS NOT IN THE TREE, SO IT IS A CHOSEN GUARD AND NOT A
DERIVED THRESHOLD.** The 150 s used above is `START_CEILING_S 90 +
CAMERA_CEILING_S 60` standing in: the daemon restart has **no committed
ceiling anywhere**, because nothing has ever run it from this box. Unlike
`bound_s`, that number is not measured, not derived and not defended by a
distribution; it is a guard chosen so the ladder cannot hang, and step 4's
first live firing is where its real cost gets a reading (part 0.3). It is
written here so that nobody later cites it as though it came out of the census.

## 1.8 What these two parts re-derived, and the five things that did not reconcile

**Re-derived here against the live store or the tree, 2026-10-25 11:11–11:16Z,
rather than copied** (thirteen groups; every one reproduced the census agent's
figure exactly unless named below):

1. the population — 26,554 fault rows, 47 distinct `$.since` by two methods,
   39 recovered, 0 orphans, 0 NULL/non-text keys, the index asserted in the
   plan. **Reproduced.**
2. the kind census — `error` 39 / `frozen` 4 / `dark` 4, and 0 of 47 with more
   than one state. **Reproduced.**
3. the freshness census — 25 FALSE / 13 REAL / 1 UNDETERMINED, D1-alone
   24/13/2, the single row D3 moves, the one row still undetermined
   (id 2147083). **Reproduced, and it is 274 section 5.2's published census.**
4. the 11 self-heal durations and the maximum, 108.604 s, with its `$.since`.
   **Reproduced.**
5. the second derivation, 109.785 s, and the 1.181 s gap. **Reproduced.**
6. the overlap — 11 of 36 inside the band, 6 below, 19 above. **Reproduced.**
7. the rung projection — 28 / 6 / 0 / 13 under the stated thresholds.
   **Reproduced.**
8. the duration cross-check — median |A−B| 0.0000 s, max 0.0110 s over 39.
   **Reproduced.**
9. the fragmentation of the setting row — `$.since` 4 ms after `tick_started`
   id 64418, first fault row `consecutive=121`, the censored predecessor and
   `tick_stopped` id 64417. **Reproduced.**
10. the ETag salt — 54,467 `tick_summary` ETags parsed, 0 malformed or
    mismatched, 54 salts, `seq` 4 to 6,496,651, one salt spanning 616 to
    5,542,031; and across the 13 fresh closes 10 DIFFERENT / 0 SAME / 3
    pre-close ABSENT with recovered `seq` 111, 171, 177. **Reproduced, and
    stronger than the figure handed over.**
11. the per-kind full lists and the 8 censored spans. **Reproduced.**
12. the alternatives — 49.325 s, 221.606 s, and +113.002 s. **Reproduced.**
13. the intervention-evidence rows — `tick_started` 105, `tick_stopped` 93,
    `app_restart_requested` 1, `app_restart_suppressed` 2,
    `head_fetch_recovered` 2, both of the latter in full. **Reproduced.**

**AND FIVE THINGS DID NOT RECONCILE. Both values are here in each case.**

1. **The handoff citation moved inside the hour.** The census agent read Ryan's
   "the robot is back online" at `docs/HANDOFF-PLANNING-SESSION.md:375`
   (10:58Z); at origin/main it is **line 381**, blob `4659a2d5`, read here at
   11:13Z. The file grows at the top, so the number drifts; the section's own
   date (2026-10-19 16:25Z) and the quoted sentence are the stable handles and
   are what part 1.4 cites.
2. **`tools/camera_wayback.sh:104-106 ... origin/main cac48195`.** The census
   gave `cac48195` as though it were the file's blob; it is **274's landing
   COMMIT**. The blob is **`92bea8a903a675149498fb80d4db5e8075957906`**, and
   `git diff cac48195 HEAD` over that path is empty, so the three ceilings are
   identical at both — the figure is right and the citation's form was not.
3. **The 2026-10-19 gap: "~10 minutes" against [10.3, 19.3] minutes.** The
   figure handed to this writer was approximately ten minutes; the handoff
   records the time of his sentence only as `16:0xZ`, so the measurable gap to
   the first fresh frame is **at least 10.3 and at most 19.3 minutes**. Ten is
   the lower bound, not the measurement, and part 1.4 carries both.
4. **The brief's Why dates its own outage's close to 2026-10-23.** It is
   **2026-10-24T04:59:42.437Z** (and the robot's one utterance is
   2026-10-24T04:38:01.758Z), per results 272; the outage spans midnight.
   Recorded in part 1.4 rather than silently corrected.
5. **`model_gateway` and `scheduler` row counts moved between the two reads** —
   67,971 / 43,088 (agent-measured 10:52Z) against 67,988 / 43,112 (re-derived
   here 11:16Z). Live tables, +17 and +24 rows in 24 minutes; the figure the
   argument rests on is 0 rows of either source carrying either event name, and
   that is identical at both reads.

**One figure is not a disagreement and is noted so nobody joins on it:** this
outage's `head_fetch_recovered` row carries `$.since
2026-10-19T12:05:41.036Z` while its `camera_fault` rows carry
`2026-10-19T12:05:41.037Z` — 1 ms apart, two writers, two keys that look like
one. The join in this part is on `camera_fault`/`camera_recovered` only.

**`tools/record_check.py`, run here after the last edit to this file** (from
this worktree, with `UV_PROJECT_ENVIRONMENT`, `UV_NO_SYNC=1` and `PYTHONPATH`
covering all four `src` dirs), and `git status --porcelain` showing this file
as the only change: both outputs are in the report that accompanies this
landing. No pytest and no `make` target was run for these two parts.

---

**WHAT IS STILL TO COME IN THIS FILE.** Parts 0 and 1 above are complete and
are not edited by what follows. Still owed, each appending its own section
under its own number: **step 2** (the ladder in perception's camera leg, the
four-call way back as a Python leg, the rows and the `camera_wayback` /
`camera_recovery` keys in both `row_keys` copies), **step 3** (the tests, red
first, including the rung-2-UNAVAILABLE arm and the flapping arm), **step 4**
(the dry run, and the live firing that part 0.3 records as OWED), and **step 5**
(the replays, the ordered restart, the receipt with its skipped gates and its
mode's reason line, the suite count, and row 2.1 moved).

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

**TWO EXCEPTIONS TO THAT, BOTH MADE BY STEP 5 ON 2026-10-25 AND BOTH MARKED IN
PLACE.** Parts 0 and 1 were committed and **not pushed** when step 5 measured a
figure they publish wrongly, so there was a version to correct rather than a
published record to append a superseded note to. The two are **part 1.7's rung
counts** and **part 1.8 item 7**; in each place the original sentence is kept
verbatim inside the correction, with what it said, what it says now, and why it
changed. **Nothing else above was edited**, and part 5.7 is the measurement.

**Serves `docs/architecture/personality.md` section 2 (row 2.1, the blind-room
block) — and no row of `personality.md` moved in these two parts.** Row 2.1 is
275's row and 275 moves it, at the landing, with the ladder in the tree; parts
0 and 1 changed no code, no behaviour and no surface — part 0 is one read-only
probe on the Pi and part 1 is a census of rows already written. The row's own
vocabulary is specified below (part 0.3 for rung 2's two distinct readings,
part 1.5 for what the row must **not** be tensed as claiming), so that whoever
moves it has the words rather than inventing them.

## PROVENANCE IS MARKED ON EVERY FIGURE: FOUR labels in parts 0 and 1, a FIFTH in parts 2 to 5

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

**The four labels above are parts 0 and 1's. Parts 2 to 5 have a different
writer and declare a FIFTH label of their own at the head of part 2** —
`read here (results-writing agent, gx10-1, 2026-10-25 15:3xZ)`, which covers
that writer's reads of the tree, the receipt log and the receipt, and covers
nothing about the store, the Pi or the kernel.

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

> **CORRECTED IN PLACE 2026-10-25 by step 5, and the superseded figures are
> kept here rather than overwritten. THE TWO TABLES ABOVE READ `28 / 6 / 0 /
> 13` (and the NOT-A-HEAL bucket's rung-0 cell read 14 against rung 1's 5, over
> a 24-row bucket). THE MEASURED FIGURE IS `29 / 5 / 0 / 13`.** One outage
> moves: **#8, `$.since 2026-09-14T07:59:19.394Z`, `dark`** — rung **0**, not
> rung 1, because its end of blindness lies in `(101.745, 107.173]` s and the
> whole interval is below `BOUND_S = 108.604`. Rung 2's **0** and rung 3's
> **13** are unchanged and were never in dispute, and both columns still sum to
> 47, which is why the arithmetic never caught it.
>
> **Why it changed:** the instrument behind the 6 dated each non-fresh close's
> end of blindness by the first visibility event or `tick_summary` row after
> the RECORDED close — a candidate set holding **no `camera_recovered` row** —
> and for #8 that returned 110.904 s from a `gist_call`. But the ladder reads
> `health.fault_s`, which the state machine clears on the FIRST FRESH FRAME and
> on nothing else, and that frame is pinned to on or before 08:01:06.567Z by
> the successor outage's own `camera_recovered` row under a NEW ETag salt — a
> row this same census classes a SELF-HEAL and counts 30.682 s of into the
> eleven durations that SET the bound. **Part 5.7 is the full measurement, the
> provenance of the three 28/6/0/13 publications, and the two corrections
> inside the correcting census's own reasoning.** The comment at
> `camera_recovery.py:194` still carries 28/6/0/13 in the tree and its fix
> costs a FULL receipt (part 5.9).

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
   **Reproduced.** — **CORRECTED IN PLACE 2026-10-25 by step 5, and the word
   "Reproduced" above is what is wrong with it.** The re-derivation script
   `275-results/MARKER-275-results-agent-verify.py:91-127` is a line-by-line
   re-implementation of the census agent's own `275-census/bound.py:16-30`: the
   `VIS` list at `:91` is **byte-identical** to `bound.py:16` by string
   compare, and the `tick_summary` scan, the branch structure, the `min()`
   combination and the thresholds all match. **Two implementations of one
   method over one input is not corroboration**, so this item re-ran the same
   expression and the figure it "reproduced" is the same reading, not a second
   one. The measured figure is **29 / 5 / 0 / 13** (part 1.7's correction note,
   part 5.7). **The other twelve groups in this list are unaffected** — they are
   independent re-derivations against the store or the tree, and item 7 is the
   only one whose method was inherited.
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

**WHAT IS STILL TO COME IN THIS FILE.** *(Written when parts 0 and 1 were
committed, and kept as written. All four parts it names are now below, appended 2026-10-25 by
step 5; the two in-place corrections the header declares are the only edits
above this line.)* Parts 0 and 1 above are complete and
are not edited by what follows. Still owed, each appending its own section
under its own number: **step 2** (the ladder in perception's camera leg, the
four-call way back as a Python leg, the rows and the `camera_wayback` /
`camera_recovery` keys in both `row_keys` copies), **step 3** (the tests, red
first, including the rung-2-UNAVAILABLE arm and the flapping arm), **step 4**
(the dry run, and the live firing that part 0.3 records as OWED), and **step 5**
(the replays, the ordered restart, the receipt with its skipped gates and its
mode's reason line, the suite count, and row 2.1 moved).

---

# 2. The ladder as built, and the state it is in

**A FIFTH PROVENANCE LABEL, declared because parts 2 to 5 have a different
writer.** The header's four labels are parts 0 and 1's. Parts 2 to 5 add:

- **read here (results-writing agent, gx10-1, 2026-10-25 15:3xZ)** — this
  writer's own reads of the tree, the receipt log and the receipt, with the
  blob hash beside every `file:line`. **No store query, no test, no `make`
  target but `make lint`, and nothing on the Pi.** `measured here` is not a
  label available to this writer for anything about the robot: every figure
  about the store, the Pi, the replays, the kernel or the live service is
  **agent-measured** and names the record it came out of.

The four agent records parts 2 to 5 are written from, each authoritative for
its own readings, all under
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/`:

| label used below | record | what it is authoritative for |
|---|---|---|
| **agent-measured (step-5 replays agent)** | `275-step5-replays/record.md` | the replay run, the Pi reads, the dry run, the offline argv, the arm's absence |
| **agent-measured (rung census agent)** | `275-step5-rungs/record.md` | the 47-outage rung census, the four gates, the interlock's 14 rows |
| **agent-measured (SIGSEGV control agent)** | `275-segv-control/record.md` | the 0-of-3/0-of-3 control, the machine characterisation, the kernel census |
| **agent-measured (outage #8 adjudicator)** | `275-outage8/record.md` | the #8 adjudication, the `<=` finding, the provenance of 28/6/0/13 |

Where two of them disagree, **both readings are published and neither is
reconciled away** (part 5.3 and part 5.5 are the two places that happens).

## 2.1 What is in the tree, with the blob hash beside every path

**Read here**, in the live tree at HEAD `69f7031c`, `git hash-object` on each
path in the same call as its line count. These hashes stand beside every
`file:line` in parts 2 to 5.

| path | blob | lines |
|---|---|---:|
| `perception/src/perception/camera_recovery.py` | `ba489d79a6b77a3fe025b69ef9a372b5fc2796b3` | **1,482** |
| `perception/src/perception/ingest_head.py` | `f8d9b8ade5a82d2407a88c261ead2879ccc8275b` | 2,123 |
| `perception/src/perception/tick.py` | `5f9c49a3842dd5853d1ae13fdc7740e4886c30d6` | 2,807 |
| `perception/src/perception/row_keys.py` | `f980c40b825918583be190a20f05aaa89ee5724d` | 2,944 |
| `tests/rules/test_perception_camera_recovery.py` | `4a94df4c3b8fa03408fd33ecc0516a20f36d1392` | **1,456** |
| `tests/conftest.py` | `f67a4a8ce885fd12f2442e196f92a481cf29e074` | 1,000 |
| `tests/replay/test_perception_gate.py` (NOT in the diff) | `ee60e2eb98355b145da5287ca33b1345c6af67eb` | 784 |
| `tools/camera_wayback.sh` (NOT in the diff) | `92bea8a903a675149498fb80d4db5e8075957906` | 614 |

**THE LIVE TREE MOVED TWICE WHILE PARTS 2 TO 5 WERE BEING WRITTEN, AND EVERY
CITATION WAS RE-RESOLVED RATHER THAN ASSUMED.** Read here: the hashes above were
taken at HEAD `69f7031c` and re-taken at HEAD **`7123a5f4`** after the last edit
to this file — **all eight blobs are byte-identical across the move**, and
`git diff --name-only 69f7031c HEAD` is **docs-only** (`CLAUDE.md`,
`docs/CURRENT.md`, `docs/HANDOFF-PLANNING-SESSION.md`,
`docs/rules/incidents.md` and brief 275 itself). `git merge-base
--is-ancestor 4a331592 HEAD` still exits 0. **The blob hash beside each
`file:line` is what makes that a check rather than luck**, and the one file
whose change matters is the brief: part 5.8's amendment note is the result of
re-reading it.

**The diff, read here** (`git diff --stat ee9bfeb3 4a331592`, the pre-275
commit against the receipted one), restricted to what 275 owns:
`camera_recovery.py` **new, 1,482 lines**; `ingest_head.py` **+35**;
`row_keys.py` **+64**; `tick.py` **+80**; `tests/conftest.py` **+11**; and the
arm file `tests/rules/test_perception_camera_recovery.py` **new, 1,456 lines**.

**A CORRECTION OF MY OWN PROSE, AND IT WAS IN THE BRIEF THIS FILE WAS WRITTEN
FROM.** Earlier prose of mine — the brief's own step-5 wording and the rung
census's §2.1 note about it — put `camera_recovery.py` at "~1600 lines". **It
is 1,482**, read here and agent-measured identically by the rung census agent
and the outage #8 adjudicator against the same blob. A round number carried in
prose is not a reading; the file is.

## 2.2 The three rungs and their constants, re-read at source

Every line below was **read here** against blob `ba489d79`, `grep -n '^<NAME>'`
in the same call as `git hash-object`.

| constant | line | as written | value |
|---|---|---|---:|
| `BOUND_S` | `camera_recovery.py:138` | `108.604` | 108.604 |
| `BOUND_RULE` | `:149` | (the rule sentence part 1.6 states) | — |
| `BRAIN_CAMERA_HEAL_WRITER` | `:145` | `"brain.body.camera_heal"` | — |
| `STOP_CEILING_S` / `START_CEILING_S` / `CAMERA_CEILING_S` | `:164` / `:165` / `:166` | `60.0` / `90.0` / `60.0` | 60 / 90 / 60 |
| `RUNG1_BUDGET_S` | `:169` | `STOP_CEILING_S + START_CEILING_S + CAMERA_CEILING_S` | **210.0** |
| `DAEMON_CEILING_S` | `:185` | `90.0` | 90.0 |
| `RUNG2_BUDGET_S` | `:189` | `DAEMON_CEILING_S + CAMERA_CEILING_S` | **150.0** |
| `RUNG1_AFTER_S` / `RUNG2_AFTER_S` / `RUNG3_AFTER_S` | `:197` / `:198` / `:199` | `BOUND_S`, `+ RUNG1_BUDGET_S`, `+ RUNG1_BUDGET_S + RUNG2_BUDGET_S` | **108.604 / 318.604 / 468.604** |
| `RUNG_AFTER_S` (the dict the gate indexes) | `:208` | built from those three names only | `{1: 108.604, 2: 318.604, 3: 468.604}` |
| `HOUR_S` | `:229` | `3600.0` | 3600.0 |
| `MIN_ATTEMPT_GAP_S` | `:246` | `113.002` | 113.002 |
| `ATTEMPTS_PER_HOUR` | `:268` | `4` | 4 |
| `COOLDOWN_S` | `:277` | `HOUR_S` | **3600.0** |
| `INTERLOCK_LOOKBACK_S` | `:285` | `RUNG1_BUDGET_S` | **210.0** |
| `INTERLOCK_ROWS_LIMIT` | `:291` | `50` | 50 |
| `STOP_PATH` / `APP_STATUS_PATH` / `START_PATH` / `SHELL_STATUS_PATH` | `:303` / `:304` / `:305` / `:306` | the four Pi routes | — |
| `FRAME_FRESH_MS` | `:317` | `2000.0` | 2000.0 |
| `DAEMON_UNIT` | `:323` | `"reachy-mini-daemon"` | — |
| `DAEMON_RESTART_COMMAND` | `:324` | `("sudo","-n","systemctl","restart",DAEMON_UNIT)` | — |
| `SSH_OPTIONS` / `SSH_TIMEOUT_S` | `:331` / `:338` | `("-o","BatchMode=yes","-o","IdentitiesOnly=yes")` / `10.0` | — |
| `ARM_ENV` / `SSH_KEY_ENV` / `SSH_TARGET_ENV` | `:358` / `:367` / `:368` | the three environment names | — |

**THREE OF THOSE NUMBERS ARE DERIVED AND NOT LITERAL, AND A READER WHO GREPS
FOR THE NUMBER WILL NOT FIND THE ASSIGNMENT.** `RUNG2_BUDGET_S` (`:189`),
`COOLDOWN_S` (`:277`) and `INTERLOCK_LOOKBACK_S` (`:285`) are each an
expression over other names: 150, 3600 and 210 are their **values**, not their
texts, so a change to `HOUR_S` or to any of the four ceilings moves them
silently. The precise reading, **read here**, because a parenthetical of mine
in the brief overstated it: a grep for `3600` **does** hit, one hop upstream at
`HOUR_S = 3600.0` (`:229`) and again in a comment at `:263`; `150` and `210`
appear only as trailing comments on the two derivations (`# 150.0` at `:189`,
`# 210.0` at `:169`). So the honest sentence is **none of the three names is
assigned a literal**, not "the literals are absent from the file".

**Rung 2's 150 s is still a chosen guard and not a derived threshold**, exactly
as part 1.7 says: `DAEMON_CEILING_S = 90.0` is the daemon restart's ceiling and
nothing has ever run that restart from this box, so there is no distribution
under it. Part 4.5's first live firing is where it gets a reading.

**The climb's mechanics, agent-measured (rung census agent) off the same
blob**, because the census depends on them: `_next_rung` offers the actuating
rungs lowest first and never out of order, so an outage already past rung 3's
threshold when the process starts still gets rung 1 first; a walk in flight
owns the tick (`consider` returns `_advance(...)` whenever `_phase is not
None`), so rung 2 cannot be offered while rung 1's walk runs; rung 3 actuates
nothing and arms the cooldown; and `_attempts` and `_cooldown_until` are BOX
state that survives an episode, which is why the census carries them across all
47 outages in `$.since` order.

## 2.3 The mechanical interlock, and the zero inside it is a reading

The 2026-10-25 11:02Z amendment ruled that the exclusion of the brain's
disarmed `CameraHealWatcher` is **mechanical**: rung 1 refuses, with an outcome
in the row's vocabulary, on store evidence of a recent brain-side heal. That is
`_second_actuator`, keyed on **the event name plus `healing`** and not on the
writer alone, over `INTERLOCK_LOOKBACK_S = 210.0` s and
`INTERLOCK_ROWS_LIMIT = 50`. The event names are declared in both `row_keys`
copies and **read here**: `perception/src/perception/row_keys.py:434-435` (blob
`f980c40b`) and `brain/src/brain/row_keys.py:3124-3125` (blob
`46213973af10305fb2f6e18d2beaad1d80464877`, re-resolved here at `7123a5f4`)
both spell them
`body.camera_heal_decided` / `body.camera_heal_outcome`.

**The measurement, agent-measured (rung census agent), with the denominator
inside the sentence: of the 14 `brain.body.camera_heal` rows that exist
all-time, 0 of 14 satisfy the interlock's predicate**, so the interlock would
have refused **0 of the 47** outages. All 14 are `body.camera_heal_decided`
with `healing = 0` and `reason = 'disarmed'`, ids 2874828 → 2883340, ts
`2026-10-23T23:00:51.417Z` → `2026-10-24T04:59:51.184Z` — every one of them
inside the 2026-10-23 stall.

**Three controls make those zeros readings rather than dead queries**, all
agent-measured in the same call as the count: `COUNT(DISTINCT writer)` over
`ledger` is **57**, so the column is populated and discriminating;
`writer LIKE '%camera%'` returns exactly the one name
`brain.body.camera_heal`, so there is no second spelling being missed; and a
known-busy writer, `writer='perception.tick'`, returns **82,155** rows, so an
empty result from this query would have been a real emptiness.
`body.camera_heal_outcome` rows all-time are **0**, and that zero is a reading
because the same query returns 14 rows for the sibling event on the same
writer.

**And the measurement confirms the design's own stated worry.** The
`_second_actuator` docstring says an interlock keyed on the writer alone would
"refuse rung 1 for ever while a DISARMED watcher polled" — and the 14 rows
**are** that disarmed polling. Keying on the event name plus `healing` is what
leaves the ladder reachable at all.

**One refusal path is not a per-outage fact and is excluded from every count
above.** `OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND` fires when the read leg is
absent or raises. That is a property of the deployed wiring at firing time, not
of any historical outage, so it cannot be projected from rows: **UNMEASURED,
and named as unmeasured** (agent-measured, rung census agent §6.1).

## 2.4 IT IS IN FORCE UNARMED, and that is measured on the running child

The code is in force on this box (part 3.5) and the ladder is **UNARMED**.
Agent-measured by the step-5 replays agent and independently by the rung census
agent, by **key NAMES only** out of `/proc/<pid>/environ` — no value was read,
printed or stored, and no `.env` file was read, catted or echoed:

| name | perception unit MainPID **2723863** | its one child **2723902** |
|---|---|---|
| `PERCEPTION_ALLOW_CAMERA_RECOVERY` | **ABSENT** | **ABSENT** |
| `PERCEPTION_PI_SSH_KEY` | **ABSENT** | **ABSENT** |
| `PERCEPTION_PI_SSH_TARGET` | **ABSENT** | **ABSENT** |

**ABSENT, not zero and not false**: the name is not in the child's environment
at all. **The name-count control is what makes that a reading**, and the two
agents counted it on their two pids: **66 environment NAMES** read out of pid
2723863 (`HOME` and `PATH` among them, rung census agent) and **69 names** out
of pid 2723902 (step-5 replays agent). Two pids, two counts, both non-zero —
the read works, so ABSENT is a reading and not a failed parse. The two figures
are about two different processes and are not reconciled.

**What that buys, in the code's own order.** `camera_recovery.py:817` is
`if not self._armed(): return None` — so with `ARM_ENV` absent the ladder
offers no rung at all. And `_fire_daemon` spends rung 2 **before building any
argv** when either of the two ssh names is absent, because those names have no
code default on purpose: the outcome is `unavailable` and the argv is `[]`
(part 4.3).

**So rung 2 carries two different words about two different subjects, and the
step-0 root reading answers only the first.** It is **AVAILABLE in the
vocabulary** — part 0's `sudo -n true` returned 0, so the brief's non-zero arm
is not taken — and **UNAVAILABLE in the environment**, because both of its
no-default names are absent from the running child. Part 0.3's two words,
`unavailable-at-build` and `refused-at-firing`, are still the row's and are
still both unmeasured at firing time.

---

# 3. The receipt

The brief asks for "receipt by the classifier, mode as it falls, the reason
line quoted in results". All of part 3 is **read here** out of two files I
hold: the wrapper's log `/home/ryan/bench-archive/275/gates275.log` (121
lines) and the receipt itself `/home/ryan/bench-archive/275/gates/receipt.txt`
(**8,636 bytes**, the wrapper's own figure against its 800-byte floor).

## 3.1 The mode is the classifier's, and here are its reason lines

**MODE FULL**, `classifier rc=1`, tool `tools/receipt_mode.py`
(`gates275.log:8`). The classifier's own reason lines, quoted rather than
summarised:

```
reason: FULL: perception/src/perception/camera_recovery.py is under perception/ (the replay arm's subject)
reason: FULL: perception/src/perception/ingest_head.py is under perception/ (the replay arm's subject)
reason: FULL: perception/src/perception/row_keys.py is under perception/ (the replay arm's subject)
reason: FULL: perception/src/perception/tick.py is under perception/ (the replay arm's subject)
reason: FULL: tests/conftest.py is shared test infrastructure (tests/conftest.py), which reaches tests this span does not name
span: 10 path(s) (origin/main..HEAD)
```

Five reasons over a 10-path span: four of them are the `perception/` prefix and
the fifth is `tests/conftest.py`, which the mode tool has treated as shared
infrastructure since 274. **No mode was announced before arming** and none was
named in the brief, which is the rule.

**The mode-agreement line**, which is the check that the wrapper and the
receipt header are not two different runs (`gates275.log:67`):

```
mode agrees: this wrapper and the receipt header both say FULL
```

## 3.2 The five gates, the window, and the outage the wrapper declared itself

**`sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0
test-clock 0`** — the receipt's own last line and the wrapper's
(`receipt.txt:86`, `gates275.log:66`). `four_gates.sh exited 0`
(`gates275.log:36`), and the per-gate record is that sum-of-exits line rather
than the single exit.

| gate | exit | window |
|---|---:|---|
| `lint` | **0** | 13:26:40Z → 13:26:46Z |
| `test` | **0** | 13:26:46Z → 13:38:36Z |
| `test-overlay` | **0** | 13:38:37Z → 13:39:04Z |
| `test-orders` | **0** | 13:39:04Z → 14:12:11Z |
| `test-clock` | **0** | 14:12:11Z → 14:44:18Z |

`dirty-lines-before 0` and `dirty-lines-after 0`; `anchored-FAILED 0` and
`anchored-ERROR 0` after every one of the five; the box census reads
`foreign=0 matched=0` at every bracket, and the MIDGATE line is what makes
those zeros readings: `MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after
3s -- this receipt's own pytest was SEEN by the tracked matcher, so the ten
bracket zeros are readings and not arithmetic` (`receipt.txt:46`).

**The window: `[2026-10-25T13:26:36, 2026-10-25T14:53:03]`**, and its end is
the engine's serve line and not the gates' end — the robot-facing end. Its cost
is `0` of his turns and `0` faculty passes at gate `gates:not-voice`, against
an all-time control of 154 ERROR runs at that gate over 16,697 `runs` rows, so
the zero has a non-zero denominator behind it.

**The Tier A outage was declared by the wrapper itself, and the wrapper says
why in its own words** (`gates275.log:25-28`):

> `FULL: declared --engine-outage tier-a to the grid -- THIS SCRIPT performs the
> stop below, so this script declares it; the operator typing it was never the
> mechanism, and a receipt that reads 'declared outage: none' over a stopped
> engine is what that cost (gates241b).`

The engine reading across it is **200 → 000 → 200**: `pre-state: running
TierA=200` at 13:26:36.731Z; `stop at 2026-10-25T13:26:36; state exited
(qwen38-flash ... docker stop rc=0, docker inspect rc=0); TierA=000 (expect
000)`; then `TierA 200 after ~534s` at 14:53:08.622Z with the serve line
`2026-10-25T14:53:03.881749327Z` read as **newer** than this start
(14:44:18.630139121Z). The grid's verdict is `CLEAR (declared outage: tier-a;
tier-a verified stopped ...; outage clauses: 1 of 1 verified (1 declared, none
NOT APPLICABLE))`.

**The guard was armed before the stop and disarmed clean.** `GUARD ARMED, fires
Sun 2026-10-25 14:56:36 UTC regardless of what happens to this script`, armed
at 13:26:36.787Z — 90 minutes of ceiling on a window that closed at 14:53 — and
`guard disarmed (clean finish)` at 14:53:08.635Z. It never fired.

## 3.3 The suite figures, and they are stated on COLLECTED and not on PASSED

The test gate's own summary line (`receipt.txt:49`):

```
10427 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 636.09s (0:10:36)
```

**10,427 passed + 16 skipped + 1 xfailed = 10,444, and 10,444 is the figure
this file publishes**, because passed alone is not the tree's population and a
suite count travels as passed PLUS skipped. **The 17 deselected cancel out of
that total rather than being missing from it**: they are `-m "not replay and
not live"`'s own exclusion on this gate's first pytest, and the receipt says in
its own words that the 17 is *"the LIVE set PLUS the replay-marked tests, not
the live set alone"* (`receipt.txt:55`) — the replay set runs in the same
gate's second invocation (`5 passed, 2 skipped, 10454 deselected` at
`receipt.txt:50`) and the live set runs on purpose under `make test-live`.

**AND THE SKIP FIGURES ARE CORRECTED HERE, 2026-10-25 — a verdict wider than its
subject, not a new finding.** Every `16 skipped` and `2 skipped` in this file is
pytest's own summary text and stays **verbatim**; what was wrong is this file's
own sentences about them. **The receipt's 16 is 15 ITEM SKIPS PLUS 1 UNCOLLECTED
MODULE**, and **the replay invocation's 2 is 1 ITEM SKIP PLUS THAT SAME
UNCOLLECTED MODULE** — `tests/rules/test_perception_sev.py:81`'s column-0
`pytest.importorskip`, which stops collection, is counted as one `skipped`, emits
no progress character, and is not deselected by `-m` (part 5.4(a) carries the
mechanism and today's `-rs` evidence; results 160 part A.3 the enumerated class;
`tools/module_level_skips.py` the census). So the total above reads
**10,427 passed + 15 item skips + 1 xfailed + 1 uncollected module = 10,444** —
the same figure with its parts named.

**`test-overlay`: 34 passed in 26.65 s** (`receipt.txt:61`) — and those 34 are
exactly the ones `make test` cannot collect. The receipt names its own
uncollected population: `module-skips 1 of 3 declared file(s) stop collection
here: 34 test(s) uncollected, 17 collected, of 375 test_*.py scanned`, the
stopper being `rules/test_perception_sev.py:81 needs cv2` (`receipt.txt:51-54`).
The other two declared `importorskip` files **import** in the live venv, so
their 6 and 11 tests are inside the 10,444.

`test-orders` ran three whole suites at `10427 passed, 16 skipped, 17
deselected, 1 xfailed` each (638.12 / 636.52 / 633.64 s) and then the same
replay invocation, `5 passed, 2 skipped`. `test-clock` read `OK: the 5 known
artefacts and nothing else` at +30, +180 and +400 days, with the `--check` line
as its verdict and not a `^FAILED` count.

## 3.4 The skip COUNT with no names, and the reason there are no names is the gate

**16 skipped — 15 item skips plus 1 uncollected module (part 3.3) — and this
file cannot name the 15.** The reason is a property of the
gate and not a choice of mine: **the gate carries no `-rs`** — read here,
`grep -n '\-rs' Makefile` (blob `5047028d`) returns nothing — so pytest prints
no `SKIPPED` lines, and `grep -c '^SKIPPED'` over
`/home/ryan/bench-archive/275/gates/receipt.txt` returns **0** (read here,
unpiped, `$?` read on the next line: the grep exits 1 on a zero count, which is
why the count is read and not the exit).

**That 0 is an ABSENCE of the names, not a reading that nothing was skipped**,
and the two are distinguished here deliberately: the count 16 comes from
pytest's own summary line and the names come from nowhere. The one skip
population the receipt DOES name is the collection-time one — the 34 behind
`test_perception_sev.py:81`'s cv2 `importorskip`, covered by `test-overlay` — and
those 34 uncollected tests are a different quantity from the item skips — but
**the module that stops them is counted ONCE inside the 16, as a single
`skipped`**, which is why the 16 is **15 item skips plus that one module** and
not 16 in-suite skips. Anyone who needs the **15** by name has to add `-rs` to
the gate, which is a `Makefile` change and therefore a receipt of its own.

## 3.5 On origin at `4a331592`, AND in force in the live tree — both halves, because a green receipt proves only the first

**On origin.** The receipted commit is **`4a33159204ed35c5d73b1bff5163afbffbcbfb90`**,
tree **`d6f4a1cd28784a3f8e5da6d06c513cf157eea786`** — the same HEAD and tree the
receipt header, the wrapper's verdict block and the replay record all carry, so
the receipt is about this tree and no other. `git merge-base --is-ancestor
4a331592 origin/main` **exits 0**, read here after a fetch.

**Two stamps about two different events, both published, neither reconciled.**
The commit's own `%cI` is **2026-10-25T13:26:08+00:00** (read here, `git log -1
--format=%cI`), which is when it was written — about half a minute before the
receipt started. The orchestrating session's push stamp is **14:53:52Z**, which
is when origin moved. The first answers "when was this commit made", the second
"when did it become the record"; a results file that prints one of them as the
other is the `%cI`-against-push-time confusion, so both are here with their
questions.

**In force.** `git merge-base --is-ancestor 4a331592 HEAD` in
`/home/ryan/Repos/Hexapod` **exits 0** (read here), with the live tree at
`69f7031c` and `git status --porcelain` empty — so the code reached the box by
fast-forward and THE PULL IS THE PUBLISH. **Both halves are stated because a
green receipt proves only the first**: a receipt is a statement about a tree in
a worktree, and it says nothing at all about whether the live units import that
tree. The live units import it, and the ladder they import is **unarmed** (part
2.4).

**AND THE PUBLISH READ IS OWED, which is a gap and not a formality.** The
brief's step 5 orders the perception restart through `tools/restart_ordered.py`.
A restart of both units **is** agent-measured by the SIGSEGV control agent, off
`systemctl --user show`: `brain.service` `ExecMainStartTimestamp` **2026-10-25
14:55:40 UTC**, MainPID 2723765; `perception.service` **14:55:42 UTC**, MainPID
2723863 — brain first, perception two seconds later, which is that tool's own
order, three minutes after the push stamp. **But no record this file is written
from names that restart as 275's**, and the three readings the publish rule
asks for are all unread here: the step line naming the commit, the new
perception child's own `tick_started` row (the rule's definition of a
perception restart being done), and the child's first-minute WARNING and ERROR
counts. **UNMEASURED, not clean** — and it is the one piece of step 5 this file
cannot close. What the restart's child DOES carry is the arm reading of part
2.4: pid 2723863 and its child 2723902 are that restart's processes, so the
three ABSENT names are measured on the post-push service and not on a stale
one.

---

# 4. Step 4: the dry run the brief asked for, the one that was accepted, and the firing that is OWED

## 4.1 The ruling, quoted verbatim, because this part deviates from the brief's literal words

The brief's step 4 as written is *"The committed helper is driven with
`DRY_RUN=1` printing argv against the live Pi's status before any live arm."*
That form was not obtainable and the planning session ruled on the substitute
the same afternoon. **The ruling, quoted verbatim from the brief at origin/main,
AMENDMENT 2026-10-25 15:15Z, clause (1):**

> `(1) DRY_RUN=1 tools/camera_wayback.sh exits 2 at gate 1 whenever the camera
> is well, and camera_recovery.py has no dry-run path, so the brief's step 4
> form is not obtainable on a healthy robot. The form accepted instead: the
> rung-2 argv built offline from the landed constants with post/get replaced by
> functions that raise, asserted equal in its last five elements to
> DAEMON_RESTART_COMMAND and carrying nothing but ssh, -i, the key path and the
> target; with the names absent it builds nothing and reports unavailable. No
> key read. Results record the deviation.`

Everything in part 4 is built against **that** version of step 4. The two
readings behind the amendment are in 4.2, the accepted form's output is in 4.3,
and the deviation is recorded rather than smoothed.

## 4.2 THE DEVIATION, both halves measured

**(a) The module has no dry-run path.** Agent-measured (step-5 replays agent)
over blob `ba489d79`: `grep -n "DRY_RUN\|dry_run\|dry-run"` on
`camera_recovery.py` returns **exactly two hits and both are prose** —
`camera_recovery.py:43`, *"step 4's dry-run proof. The two routes' URL PATHS are
the constants below and"* (read here, verbatim), which **points at the shell
tool and not at itself**, and its continuation at `:44-45`. The module names its
own dry-run proof as something else, so "the committed helper" in step 4 is
`tools/camera_wayback.sh` (brief 272 step 3, blob `92bea8a9`, 614 lines,
`DRY_RUN=${DRY_RUN:-0}` at `camera_wayback.sh:100`).

**(b) The shell tool refuses a well camera, upstream of every argv.**
Agent-measured (step-5 replays agent): `DRY_RUN=1 ./tools/camera_wayback.sh`
with `PYTHONPATH` unset on purpose, **unpiped exit 2**, 1,818 bytes of stdout
and 0 of stderr, at 15:05:56Z. The refusal is the script's gate 1:

```
2026-10-25T15:05:56.564Z   health.camera ok
2026-10-25T15:05:56.565Z REFUSED: health.camera is 'ok', not 'fault'
```

and the code is `camera_wayback.sh:353-357` (read here): `if [ "$CAMERA_HEALTH"
!= "fault" ]; then say "REFUSED: ..."; record 2 ...; exit 2; fi`. **Every
`pi_post` in the script sits downstream of that gate**, and the one place
`DRY_RUN` diverts a POST is `pi_post` itself (`:305-310`, the `would issue`
line), so **not one `would issue` line was printed and none could be**. The
camera was well when it ran, read twice from the robot by the same agent:
`GET /status` at 15:03:13.079Z gave `health.camera = "ok"`,
`camera_detail.faults 0`, `last_fault null`, neither sink stalled, body 0.8.10;
and `curl --head /camera/latest.jpg` at 15:05:21.690Z gave `X-Frame-Age-Ms
106.527` against the 2000 ms bound both the module (`camera_recovery.py:317`)
and the tool (`camera_wayback.sh:116`) use.

**That is the gate working, and this file does not call a refusal a dry run
that printed argv.** The faulted-Pi argv exists and is **relayed** by the same
agent from `bench/272/dry-run-camera-wayback.txt` (blob `e636f7dc`, 7,391 B,
driven 2026-10-24 while the gate passed): six `would issue` lines over
stop-current-app, current-app-status ×4 and start-app/body — **no ssh and no
sudo**, correctly, because the script has no rung 2 and says so itself
(`camera_wayback.sh:65-68`).

## 4.3 The accepted form: the rung-2 argv, built offline, with nothing performed

Agent-measured (step-5 replays agent). `CameraRecoveryLadder` injects every
outbound seam, so its argv builders were driven with **`post` and `get`
replaced by functions that raise** — making a request mechanically impossible
rather than merely unlikely — and `run_ssh` replaced by a recorder that records
and returns without spawning. The harness asserted its own
`camera_recovery.__file__` inside the worktree first; unpiped exit **0**.
**Neither raising seam raised. That is the instrument, not an assurance.**

**With the two names ABSENT — which is the live state (part 2.4) — no argv is
built at all:**

```
argv built  : []
row outcome : unavailable
row why     : rung 2 is UNAVAILABLE: PERCEPTION_PI_SSH_KEY and PERCEPTION_PI_SSH_TARGET
              absent, and these names have no code default, so no argv was built
```

**With the two names set, the argv is 13 elements** and is built at
`camera_recovery.py:1183` (read here):
`argv = ("ssh", *SSH_OPTIONS, "-i", key, target, *DAEMON_RESTART_COMMAND)`,
handed to `self._run_ssh(self._argv, SSH_TIMEOUT_S)`:

```
ssh -o BatchMode=yes -o IdentitiesOnly=yes -i <key path> pollen@192.168.88.2 sudo -n systemctl restart reachy-mini-daemon
ssh timeout: 10.0
argv[-5:] == DAEMON_RESTART_COMMAND : True
```

**IT CARRIES NOTHING BUT THE ONE ROOT COMMAND THE GRANT ALLOWS.** Subtract
`DAEMON_RESTART_COMMAND` (the five trailing elements, asserted equal) and
`SSH_OPTIONS` (four), and the residue is exactly four things: the `ssh` binary,
the `-i` flag, the key **path**, and the target. No second command, no shell —
`_run_ssh` passes a list and never `shell=` — and no other Pi route. Only one
address can enter, and it enters through `PERCEPTION_PI_SSH_TARGET`:
`DAEMON_RESTART_COMMAND` and `SSH_OPTIONS` contain no address. **No finding to
report loudly, which is the result being reported.**

**No key material was read or printed, by anybody, at any point.** Element 6 of
the recorded argv is a placeholder the agent supplied: the real path would come
from `PERCEPTION_PI_SSH_KEY`, which is set nowhere on this box, so **no key
path was read and no key contents were read, printed or written**. The module's
own log line names only the constant (`camera_recovery.py:1209-1210`), and the
argv this file publishes carries the key **path** as a placeholder and never
key bytes.

Rung 1's URLs were composed from the live config and **no request was issued**:
`GET http://192.168.88.2:8765/status`, `POST .../stop-current-app`,
`GET .../current-app-status`, `POST .../start-app/<app read above>`. Composing
a string performs nothing, and the raising seams are the proof rather than
anyone's word.

## 4.4 A SECOND DEFECT FOUND THERE, ROUTED TO 282 AND NOT FIXED HERE

**`tools/camera_wayback.sh`'s gate 2 calls `Store.open` on `$HEXAPOD_STORE`
even under `DRY_RUN=1`.** Read here at blob `92bea8a9`: `camera_wayback.sh:369`
opens a heredoc that runs `with Store.open(sys.argv[1]) as store:
camera_outage(store)` (`:371-377`), and the `DRY_RUN` branch at `:274-276`
diverts only the **row write** at the end, not that gate's read.

**On this box that takes the write lock the live brain holds**, which is why
the agent that drove the tool pointed `HEXAPOD_STORE` at an empty readable
sentinel in its own scratch directory — making `Store.open` on the live 2.27 GB
store mechanically impossible rather than merely unlikely, instead of betting
on gate 1 refusing first. The override is one the script documents
(`camera_wayback.sh:77-84`), it appears in exactly two printed lines, and it
changed no reading.

**It did not fire, and the reason it did not fire is not a fix.** Gate 2 was
never reached, because gate 1 refused at `:357` — so `Store.open` was never
called on either path. A defect whose only protection is that an earlier gate
happened to refuse first is still a defect: on a **faulted** camera gate 1
passes and gate 2 runs, which is exactly the state the tool exists for.
**Routed to brief 282 and deliberately not fixed here**, because `tools/` is
outside this brief's step list and a fix there is a change whose own receipt
this file does not hold.

## 4.5 THE FIRST LIVE FIRING IS OWED, and here is the read that will be taken

Step 4's own words: *"The first live firing is OWED: nobody fakes a stall on the
robot (its session is not a bench); results name the read that will be taken
when the next outage comes (the row, the Pi's app status before and after, the
first fresh frame)."* **Nothing in parts 2 to 5 moved it.** No live arm
happened, the three environment names are absent (part 2.4), and the robot's
live session is Ryan's conversation and not a bench — so no stall was summoned
and none will be.

**The read, named now so that whoever is here when it happens does not invent
it:**

1. **The row.** The first `camera_recovery` row ever written
   (`perception/src/perception/row_keys.py:408`, `CAMERA_RECOVERY =
   "camera_recovery"`, blob `f980c40b`): its `rung`, its `outcome`, its
   `since`, its `bound_s` (which must read **108.604**), and `blind_for_s` **if
   and only if** the frame returned. **No record this file is written from
   reports a `camera_recovery` row, and this writer ran no store query, so that
   count is UNREAD here — a third thing, distinct from both 0 and ABSENT.**
   What IS measured is the arm: `ARM_ENV` is absent from the running child
   (part 2.4) and `camera_recovery.py:817` returns None when it is, so the
   ladder has offered no rung.
2. **The Pi's app status before and after**, from the two reads this box is
   allowed: `GET http://192.168.88.2:8765/status` for `app`, `health.camera`,
   `camera_detail.faults` and `last_fault`, taken **before** the rung and again
   **after** it, with both stamps.
3. **The first fresh frame**, which is the only thing that ends the fault
   (`ingest_head.py:1399-1403`, `:1445`, `:1499`, blob `f8d9b8ad`): the ETag's
   **salt AND seq** across the firing, because a new salt is a new app instance
   and that is the only agency this store has ever recorded ending an outage
   (part 1.5(c)), plus `X-Frame-Age-Ms` against the 2000 ms bound.
4. **Rung 2's own exit code, if the climb reaches it** — the distinct reading
   part 0.3 reserved a word for. `sudo -n true` returning 0 at 10:49:10Z proves
   non-interactive sudo for `true` and **does not** prove the sudoers policy
   permits `systemctl restart reachy-mini-daemon`. A non-zero there is
   **refused-at-firing**, which is new information about the Pi, and not a
   repetition of part 0's 0.
5. **And the negative case is a reading too.** If the ladder fires and the
   camera does not come back, the row says `fired-and-no-frame` and that is the
   first evidence this project will ever have held about whether a rung fixes
   anything. Part 5.6 is explicit that the census cannot answer it.

---

# 5. The replays, the attribution, and the rung census

## 5.1 The replays: GREEN inside the receipt, then RED in a second hand-run invocation — run once, not re-run

**The command, quoted from the Makefile and not retyped.** `Makefile` blob
`5047028d`, read here: `Makefile:71` is `$(UV) run pytest -q -m replay` inside
target `test` (`Makefile:67`), and the **only other collector of the `replay`
marker** is the byte-identical line at `Makefile:151` inside `test-orders`.
**There is no `make test-replay` target.** The step-5 replays agent ran the
`:71` command itself rather than `make test`, so the reading is the replay gate
alone and not a whole-tree run with a replay tail; `make test-overlay` is not
it (that target is `tests/rules/test_perception_sev.py` only).

**The population was censused BEFORE the run**, agent-measured (step-5 replays
agent): `--collect-only` printed `6/10460 tests collected (10454 deselected)`.
**Collected 6**, so the instrument is not empty and the reading is not ABSENT.
The six are three test functions × the two sequences `SEQUENCES` declares
(`tests/replay/test_perception_gate.py:50-53`, blob `ee60e2eb`):
`34-c3-one-person` 370 frames and `34-c3-enter-dwell-leave` 682 frames. The
corpus holds six entries and the gate is parametrised over two of them, so the
other four directories are not in this gate's population at all — a property of
the gate's declared table, not of the selector.

**The run, agent-measured (step-5 replays agent):**

| figure | value |
|---|---|
| command | `/home/ryan/.local/bin/uv run pytest -q -m replay` |
| tree | `/home/ryan/b275/wt`, HEAD `4a331592`, tree `d6f4a1cd`, clean before and after |
| window | **2026-10-25T15:01:31Z → 15:02:39Z**, wall **67.777 s** (pytest's own 67.31 s) |
| collected | **6** (independently, by the collect-only census above) |
| summary | **`1 failed, 4 passed, 2 skipped, 10454 deselected, 2 warnings`** |
| progress string | `F..s..` — exactly 6 characters, byte-counted |
| **unpiped exit** | **1** — `RC=$?` on the line after the command, into its own file, never after a pipe |
| the whole log | **8,119 bytes**, kept untruncated, nothing to `/dev/null` |

**The failing case and the discriminator.**
`test_the_recorded_sequence_replays_clean[34-c3-enter-dwell-leave-682]` failed
at `tests/replay/test_perception_gate.py:219`, which is `assert run.returncode
== 0, (` (read here, blob `ee60e2eb`). **The child exited 139 = 128 + 11 =
SIGSEGV.** Two exits, two subjects, and they must not be collapsed: **pytest's**
exit was **1**, which is pytest's "a test failed" and not the replay's
discriminator; **the child's** was **139**, and that is the discriminator —
**neither a rule failure's 1 nor the overlay guard's 2**, but the third case the
gate's own comment at `:214-219` names from 2026-09-28.

The stderr guard also tripped and is carried **into the failing assertion's
message** rather than being the assertion: `826 -> 896 bytes, sha16
763a40a4588f6103 -> a64bf38f43313419`, one added line,
`[ERROR] [nvimgcodec] Failed to retain CUDA primary context`. The child's whole
896-byte stderr was copied out of the rotating pytest tmpdir and kept.

**The corpus was not mutated.** The gate's two before/after assertions
(`:195-203`) sit **above** the exit-code assert and therefore passed on this
failing run, and the agent checked it independently afterwards: both sequence
directories still carry mtimes `Oct 2 17:41` / `Sep 13 07:12`, and the two
manifest/meta sha256s are unchanged. Nothing in the recording has today's date.

**NO RE-RUN, and the rule's own conditions say why.** The re-run rule allows one
re-run per receipt only if *all* of: the failing assertion is task 113's stderr
guard, the child exited 0, the line names CUDA/nvjpeg/nvimgcodec/a primary
context, and the receipt carries the NVRM lines bounded to the child's window;
and **a SIGSEGV is never re-run**. Condition by condition, agent-measured:
the failing assertion is the **returncode**, not the stderr guard (the gate's
own `assert not verdict` at `:225` was never reached) — **fails**; the child
exited **139**, not 0 — **fails**; the line does name nvimgcodec and a primary
context — holds; the NVRM clause the agent reported it could not satisfy at
all (5.3 corrects that premise, and the premise was mine); and **the absolute
prohibition applies.** Two of the four permissive conditions fail outright and a
third was reported unsatisfiable. **The gate was run exactly once.**

**Reading 1's verdict, as the agent wrote it: RED — AND THAT VERDICT WAS WIDER
THAN ITS SUBJECT. Narrowed 2026-10-25; not a new finding, only this file's own
two figures read in order.** The replays the perception rule owes before a
perception change is in force **ran GREEN INSIDE THE RECEIPT**: `5 passed, 2
skipped` in the `test` gate at **13:38Z** and the same again in `test-orders`
(part 3.3, `receipt.txt:50`). The **15:01:31Z SIGSEGV was a SECOND, hand-run
invocation of the same gate, taken afterwards and outside any receipt** — so
"the replays did not pass" was never true of the receipt; what is red is that
one hand-run invocation. **The error was this writer's, and it is named for what
it was: a log grepped for summary lines where only the FIRST of the two was
read.** **The attribution to the machine is unchanged and stands** — 5.2's
kernel census is about the hand-run child's own window and is untouched by this
narrowing. What the agent would not
assert was the cause — *"a cause I cannot test is a guess"* — and 5.2 is the
control that settles it, taken afterwards by a different agent at a different
tree.

## 5.2 The attribution: it is the MACHINE, and what closes it is the kernel and not the green runs

**The control, agent-measured (SIGSEGV control agent), and it is a control at a
different tree and not a re-run of the red.** Six runs, interleaved
ctl / 275 / ctl / 275 / ctl / 275, 15:17:25Z → 15:24:46Z, three per tree and no
more:

> **0 of 3 runs red at tree `89272c17` (`ee9bfeb3`, pre-275) and 0 of 3 red at
> tree `d6f4a1cd` (`4a331592`), every child exit 0, over a GPU compute-apps
> census that was byte-identical in all 13 snapshots — against 1 of 1 red at
> tree `d6f4a1cd` at 15:01:31Z.**

The instrument that makes those rows about the trees they name is **not the
export**: every run first asserted, in the same `uv run` subprocess shape and
cwd, that `perception`, `perception.tick` and `perception.ingest_head` resolve
with that worktree among `Path(__file__).parents`, printed every `__file__`,
and recorded pytest's own `rootdir`. This matters exactly here, because the
live tree stood at `4a331592` when the control started: **a bare pytest from
the control worktree with `PYTHONPATH` unset would have tested 275's code and
printed a byte-identical green.** The structural proof of which tree is which
is that `camera_recovery.py` **does not exist** at `/home/ryan/b275ctl/wt`
(`ls` rc=2) and is 77,028 B at `/home/ryan/b275/wt`.

**AND 6-OF-6 GREEN DOES NOT CLEAR THE DIFF BY ITSELF. This file says that
plainly rather than declaring the matter closed.** The family is documented
flaky in this repo's own record: **results 130's 2026-10-10 row holds a pass and
a SIGSEGV twenty minutes apart on ONE tree with the engine constant at 89,217
MiB.** A flake that misses six times is not a flake that cannot happen, and an
absence of reds over six windows is evidence about those six windows.

**There is a second within-tree pass/fail pair in this task's own record, and it
is read here rather than left for someone to notice.** Tree `d6f4a1cd` ran the
replay gate **green twice inside the receipt** — `5 passed, 2 skipped` in the
`test` gate (13:26:46Z → 13:38:36Z) and again in `test-orders` (13:39:04Z →
14:12:11Z) — and then **red at 15:01:31Z on the same tree**. One qualification
travels with that, and it is the whole reason it is not offered as the
discriminator: **both receipt greens ran with the engine STOPPED** (the Tier A
outage held from 13:26:38Z to the 14:44:18.630Z start), which is the
engine-down arm of results 130's own causal contrast; the red at 15:01:31Z and
the control's six greens at 15:17–15:25Z all ran with the engine **up**. So
"engine up" is not the discriminator either — the control's six engine-up
greens are what forbid that reading.

**WHAT CLOSES THE ATTRIBUTION IS THE KERNEL.** Agent-measured (SIGSEGV control
agent), unprivileged, `journalctl -k -b -g NVRM`, unpiped count:

| minute | NVRM lines | what it is |
|---|---:|---|
| 2026-10-24T18:21 | 1 | the module-load banner, not an error |
| 2026-10-25T14:55 | 1 | `NV_ERR_NO_MEMORY` from `_memdescAllocInternal @ mem_desc.c:1359` at **14:55:45.582Z** — 3 s after `perception.service` started: the LIVE tick's own context acquisition hit the edge and recovered |
| **2026-10-25T15:01** | **16** | **15:01:33.506 → 15:01:33.965Z**, four groups of four, every one `Out of memory [NV_ERR_NO_MEMORY] (0x51)`, the chain `_memdescAllocInternal @ mem_desc.c:1359` → `kernel_graphics_context.c:1178` → `kgrctxAllocMainCtxBuffer @ kernel_graphics_context.c:1387` → **`kgrctxAllocCtxBuffers @ kernel_graphics_object.c:215`** |
| 15:17 – 15:25 (the six control runs) | **0** | no bucket exists for those minutes |
| **boot total** | **18** | and the three buckets above account for all 18 |

**The 16-line burst falls 2 s inside the red's 68-second window and nowhere
else.** It is the same kernel chain results 130 documents **7 events for 7** for
this signature, and it sits on that file's own severity scaling — "32 where both
children died fatally, 4-8 where one failed non-fatally at exit 0" — with
**one** child dead fatally and the count **16**.

**The zero over the control's six windows is a reading and not an empty
denominator**: same boot, same grep, a non-zero bucket 16 minutes earlier, and
a boot total that accounts for every line. The control's green runs each spawned
replay children that DID acquire CUDA contexts and ran the real detector to
completion, and the driver granted every one without logging a refusal.

**AND THE RECEIPT'S OWN NVRM INSTRUMENT AGREES WITH THAT CENSUS, ARITHMETICALLY
— two instruments, two agents, one number.** Read here: the receipt prints
`nvrm-this-boot 1  kernel-lines 1460  boot-start 2026-10-24T18:20:56Z` at its
end (14:44:18Z) and `nvrm-in-window 0` over 13:26:40Z → then, with
`since-mechanism-check: 1460 kernel lines (NOT NVRM lines) since boot ... 0 here
voids every NVRM row in this receipt` as its own denominator. **1 (the banner,
at receipt end) + 1 (14:55:45Z) + 16 (15:01:33Z) = 18**, which is the control's
boot total measured 40 minutes later by a different agent with a different
command. The receipt's `nvrm-prior-hour nvrm=0 kernel-lines=2` is the same shape
of reading for the hour before.

**The machine, in one sentence with its denominators.** The SIGSEGV attributes
to **GPU context-buffer allocation failing at 15:01:33Z** and not to the 275
diff: three independent legs point there — the per-minute kernel census (16 in
the red's window, 0 in all six control windows, 18 for the boot), the dataflow
read of `consider`'s early return (5.3 below), and the 0-of-3-vs-0-of-3 tree
symmetry — **and the first two would still point there if the control runs had
gone red.**

## 5.3 TWO FALSE PREMISES OF MINE, recorded as mine, because the brief I wrote carried them into the agents' work

Both of these are the orchestrating session's own, written into brief 275 and
into the step-5 agent prompts as though they were readings. Both are false, and
both were found by agents the premises were handed to.

**(1) I wrote that there is no route to the NVRM lines without `sudo`, because
`dmesg` is refused under `dmesg_restrict=1`. `journalctl -k` reads them
unprivileged.** Agent-measured (SIGSEGV control agent): `dmesg` is indeed
refused — `/proc/sys/kernel/dmesg_restrict` is **1** and `dmesg` exits 1 with
`read kernel buffer failed: Operation not permitted` — **and `journalctl -k -b
-g NVRM` works with no `sudo` and carries every one of the 18 lines.** The
fault is one shape: **I generalised one reader's refusal to the class**, and
then wrote the generalisation into the brief as a rule, which suppressed the
single piece of evidence that decides 5.2's attribution. The step-5 replays
agent inherited it and correctly stopped at the permission denial it was told
was the only route; the control agent, not carrying that sentence, found the
reading in one call. **A permission denial is about the ONE command that was
refused.**

**(2) I wrote that nothing in the diff can execute on the replay path because
the ladder is arm-gated. That is FALSE, and part of the diff runs on every
tick of every replay.** The causal chain, agent-measured (SIGSEGV control
agent) at the code and re-read here at the blobs:

- `tick.py:82` — `from .camera_recovery import CameraRecoveryLadder` is a
  **module-level** import, so `camera_recovery.py` is imported by every
  `perception-tick` invocation, replay included.
- `tick.py:1188-1189` — `self.recovery = recovery or CameraRecoveryLadder(
  self.config, clock=clock, query=self._recovery_query)`, constructed
  **unconditionally**, and `_replay`'s own `PerceptionTick(...)`
  (`tick.py:2682`) passes no `recovery=`, so the replay builds a real ladder.
- `tick.py:1388` — `recovery_row = self.recovery.consider(health, result)`,
  inside `_publish` (`:1307`), called on **every** tick. The replayed sequence
  is 682 frames / 999 ticks, so `consider` ran **~999 times** at `4a331592` and
  zero times at `ee9bfeb3`.

**The sound reason is a different line, and it is a dataflow fact rather than a
configuration one.** `camera_recovery.py:815` is
`if since_ts is None or health.state == CAMERA_OK: return None` — and it sits
**before** the `_armed()` check at `:817`, so in a replay the arming gate is
never even consulted. The executed prefix is `self._clock()`, a `_phase is
None` test and two property reads on `CameraHealth`. And the module imports
`json, logging, os, subprocess, time, urllib.*` — **no cv2, no cuda-python, no
tensorrt, no nvimgcodec** — with `subprocess`/`urllib` reachable only through
`_advance`/`_fire` behind `_phase is not None`, which only `_fire` sets.

**RIGHT ANSWER, WRONG REASON — and the wrong reason would have survived a
review that checked the answer.** "The ladder cannot touch the GPU in a replay"
is true. "Because it is arm-gated" is false, and anyone reasoning from it
would conclude that setting the arm makes the replay path dangerous, which is
also false, and would miss that the diff is **visible in the replay's own
output**: the run's report carries `summary.faults.recovery_rows = 0` over
`ticks: 999` at the 275 tree and the key **does not exist at all** at the
control tree — 592,004 B against 591,978 B, a 26-byte difference consistent
with the added `"recovery_rows": 0,`. The agent marked its own caveat on that
figure rather than leaning on it: **`WindowCounters` is per summary window, so
the 0 covers the FINAL window and not all 999 ticks.** The conclusive part is
the code path, not the counter.

## 5.4 Two small anomalies the planning session ruled into results with no brief behind them

**(a) Seven outcomes over six collected tests, and the second skip is
unexplained.** Agent-measured (step-5 replays agent): `1 failed + 4 passed + 2
skipped = 7` against a denominator of **6 collected**, while the `-q` progress
string is exactly six characters (`F..s..` — one `F`, four dots, one `s`). **Two
of the gate's own figures disagree: the progress string says one skip, the
summary line says two.** The agent looked for a report-mutating hook and found
none (`tests/conftest.py` has one `pytest_terminal_summary` and one
`pytest_runtest_protocol`, neither emitting an outcome); the one skip site that
plausibly fired is `test_perception_gate.py:508`, the away-debounce test's own
skip for a sequence with zero attentive episodes. **It was not re-run to
resolve it, because re-running the replay gate after this failure is what the
re-run rule forbids**, and the figure is published unexplained rather than
given a story. The denominator this file stands behind is the one measured
independently: **6 collected.** (The same arithmetic appears benignly at the
control tree, where `5 passed, 2 skipped` also sums to 7 over the same 6 — so
the extra outcome is not a property of the red.)

**POINTER ADDED 2026-10-25, and it resolves the arithmetic rather than reporting
anything new: the replay gate's spare skip is the cv2 overlay module stopping at
COLLECTION, not an extra arm.** `tests/rules/test_perception_sev.py:81`'s
column-0 `pytest.importorskip` stops collection, so pytest counts the whole FILE
as **one `skipped`**, emits **no progress character** for it, and `-m replay`
**cannot deselect it**, because the marker filter never sees items from a module
that stopped — which is exactly why the summary says two and the six-character
progress string says one. The class is enumerated and pinned in **results 160
part A.3** and censused by **`tools/module_level_skips.py`**. **Direct evidence,
relayed to this writer** (the task's own `-rs` reading on tree `5613acb1` in this
worktree, `PYTHONPATH` over all four `src` dirs with the `__file__` assertion
holding; **this writer ran no pytest**): `pytest -m replay --collect-only -rs`
printed `6/10461 tests collected (10455 deselected)` and `SKIPPED [1]
tests/rules/test_perception_sev.py:81: the detector's overlay: uv run --with
opencv-python-headless==5.0.0.93`.

**(b) The gate's comment says neither sequence carries a `faces-replay.json`;
both do.** Agent-measured (step-5 replays agent): the comment above `watched`
in `tests/replay/test_perception_gate.py` states *"Both sequences carry NO
`faces-replay.json` today (they were moved aside and left absent), so a run
that recreates one inside the recording is a visible regression"* — and **both
sequences carry one**, mode **0600**, mtime **Oct 2**, 75 bytes in
`34-c3-enter-dwell-leave` and 303 in `34-c3-one-person`, neither written by that
run. **The prose premise is false and the assertion built on it is not**,
because the assertion is before-versus-after and therefore immune; what is lost
is the regression the comment claims to catch *by name*, since the name is
already present in both listings. **Harmless, recorded, and not 275's** — a
reading about a comment.

## 5.5 One disagreement closed here, and two items of the control's that stay OPEN

**CLOSED: whether the engine was capturing at 15:01:33Z.** The control agent
reported two readings that disagree and declined to reconcile them, correctly
for its own scope: `docker inspect` says `StartedAt 2026-10-25T14:44:18.630Z`,
`RestartCount=0`, and pid 2719979 `etimes 1779` at 15:14:17Z all put the
engine's start today — while **`docker logs --timestamps qwen38-flash` ends at
`2026-10-24T10:00:33Z` and contains ZERO lines dated 2026-10-25** (121,551,324
bytes read, `grep -c '^2026-10-25T'` = 0; bounded `--since 14:40Z` returns 0
lines). **That is the unbounded-read defect brief 274 step 0a already named, and
not a dead engine**, and this file closes it from two instruments it holds:

- the receipt wrapper's own serve-line read, **`--tail 3000`**, returned 3,000
  entries covering **09:05:18.008Z..14:53:08.538Z** with the last serve line
  **14:53:03.881Z** (read here, `gates275.log:39`);
- the quiet gate's **`--tail 4000`** returned **4,132 entries** covering
  **07:06:41Z..14:55:36Z** with **2 serve lines** (relayed from the
  orchestrating session's own read of the same container).

Both bounded reads see today's lines; the unbounded one does not. **So the
engine's log IS readable and the apparent 2026-10-24 end is the reader's
defect, not the engine's death.** The bound on what that buys is stated rather
than stretched: the two reads reach **14:55:36Z**, which is 5 m 57 s short of
15:01:33Z, so they establish the engine alive and logging to 14:55:36Z and say
nothing about what it was doing at the burst. That is OPEN (1) below.

**OPEN (1): why 15:01:33Z had no context-buffer headroom and 15:17Z did is
UNMEASURED, not ruled out.** The compute-apps census was byte-identical from
15:14:08Z onward and **no census exists for 15:01Z** — `nvidia-smi` keeps no
history. Candidates named and untested: the live tick's arena settling after
its own 14:55:45Z OOM, the engine's allocator still growing after the
14:44:18Z start, `gnome-remote-desktop`. The figures that frame it, all
agent-measured (SIGSEGV control agent): four compute-apps rows totalling
**84,227 MiB** resident (`VLLM::Worker` 82,723; the live perception tick's own
`perception-tick` child, pid 2723902, holding **754 MiB** of CUDA context;
288 MiB; 462 MiB), `Memory-Usage: Not Supported` on this GB10 so no device
total is exposed at all, host `MemAvailable` **26.04–26.73 GB** across the six
runs and `/proc/pressure/memory some avg10` never above **0.09**, with the task
130 mitigation `--gpu-memory-utilization 0.700` still in force live.
**Host memory is not the quantity and this box exposes no instrument for the
one that is.**

**OPEN (2): `ls` on the container's `.LogPath` was Permission denied, and the
agent stopped there.** That is the standing rule and it was followed — no
`sudo`, no route around it, no peer asked. **It is recorded as open rather than
as done**, because the reading it would have given (the engine's own startup
log for 14:44–15:01Z) is the one machine-side sub-cause the control most wanted
and still does not hold. The 0-byte artefact the agent kept
(`engine-1444-1505.log`) is that empty window preserved honestly.

## 5.6 The rung census over the 47 outages: 29 / 5 / 0 / 13

**Of the 47 recorded camera outages in this store, 29 of 47 reach no rung at
all, 5 of 47 reach rung 1, 0 of 47 reach rung 2, and 13 of 47 reach rung 3;
29 + 5 + 0 + 13 = 47.** Agent-measured (rung census agent), the thresholds
re-read at source and the comparison done on `decimal.Decimal` values parsed
from the 3-dp strings rather than on IEEE doubles. **The same four numbers come
out of both of the census's two clocks** — projection A, the recorded close,
and projection B, the post-274 first-fresh-frame clock: 0 of the 47 outages
change rung between them.

**WHAT THIS COUNTS, AND NO SENTENCE HERE MAY BE READ OTHERWISE.** It counts
**which rung the ladder's arithmetic selects** over each outage's recorded
shape. **It does not count outages the ladder would have recovered**, and
nothing in this file says how many it would have. The only evidence about
whether a rung fixes a camera is the first live firing, which is **OWED**
(part 4.5), and nobody here is faking a stall to get it. A reader who turns
"5 of 47 reach rung 1" into "the ladder would have recovered 5" has invented a
quantity that was not measured.

Two further limits travel with the table, both load-bearing and both the
census's own: **the projection assumes the ladder changes nothing** (part 1.7's
stated assumption — deliberately pessimistic, since rung 1 IS an app restart
and a new app instance is the only thing that has ever ended an outage in this
store, part 1.5(c)), so **rung 3's 13 is an UPPER bound**; and **the 8
right-censored outages' rungs are LOWER bounds**, because a span is a floor on
a duration, so an outage shown at rung 0 or 1 may have run on past the next
threshold.

**LABELLED BY THE BOUND AND POPULATION IT WAS PROJECTED UNDER, as the 2026-10-25
15:37Z amendment requires: `29 / 5 / 0 / 13` over 47 is the projection under the
108.604 s bound in the tree at `4a331592`**, and nothing else. The same
amendment orders those counts re-derived under the re-derived bound over the
merged population, with its own denominator — see part 5.8's amendment note.

**By bucket** (agent-measured, rung census agent):

| bucket | n | rung 0 | rung 1 | rung 2 | rung 3 |
|---|---:|---:|---:|---:|---:|
| SELF-HEAL | 11 | **11** | 0 | 0 | 0 |
| HUMAN-EVIDENCED | 3 | 0 | 0 | 0 | **3** |
| NOT-A-HEAL (D1 FALSE) | 23 | 15 | 3 | 0 | 5 |
| UNDETERMINED-FRESHNESS | 2 | 1 | 1 | 0 | 0 |
| NEVER CLOSED IN THE DATA | 8 | 2 | 1 | 0 | 5 |
| **total** | **47** | **29** | **5** | **0** | **13** |

**11 of 11 self-healed outages reach rung 0**, independently reproduced — which
is the property `BOUND_S` was chosen for, and part 5.8's second open item is
about how thin that reproduction's margin is. The bucket split differs from part
1.4's by one row and **the difference reconciles**: 275 applies brief 274's D3
discriminator, which moves recovered id 33357 from UNDETERMINED to NOT-A-HEAL,
and the census measured D1 only. **Its rung is 1 either way**, so the rung table
is unaffected. The census's D1 reproduces 274's published D1-alone census
exactly (**24 FALSE / 13 REAL / 2 UNDETERMINED** over the 39 closed outages) and
the eleven self-heal durations fall out identical to part 1.5(a) to the
millisecond.

**The outage definition did not drift, and it was taken at the writer.** The
census reused results 272 §1's definition as the brief ordered — the outage is a
PAIR joined on the writer's own key `$.since`, `camera_fault` carrying the start
once per fault-report cadence and `camera_recovered` the same `$.since` once on
the way back — with the key **spellings read at `TickLoop._publish`** and cited
by SYMBOL because the file is long and was under concurrent edit. Its own
population read, 2026-10-25 15:01:55Z, is **26,554 fault rows / 47 distinct
`$.since` / 0 non-text / 39 recovered / 39 distinct recovered keys / 0 outages
carrying more than one `$.state`**, which makes **four** independent reads of
26,554 / 47 / 39 all agreeing (272 at 2026-10-24 18:50Z, a census agent at
10:52Z, part 1's writer at 11:11Z, this census at 15:01Z). The query plan is
asserted rather than assumed (`SEARCH ledger USING INDEX
ledger_source_event_id`), and `source='perception'` is on every `ledger` query.
**`$.blind_for_s` is ABSENT from all 39 recovered rows, not 0** — the writer
emits it since 274 step 3 but no row carrying it has been written yet, with the
control printed beside it (`SUM(... IS NOT NULL) = 0` over a denominator of 39)
— so the census computed `$.at − $.since` itself rather than read a column that
is not there.

**THE FOUR GATES: 0 suppressions over 31 projected actuations.** Agent-measured
(rung census agent), carrying box state across all 47 outages in `$.since`
order:

| gate | constant | projected worst case over the 47 | would it ever refuse? |
|---|---|---|---|
| floor between actuations | `MIN_ATTEMPT_GAP_S` **113.002 s** | **minimum gap between consecutive projected actuations 210.000 s** | **No** |
| rolling-hour ceiling | `ATTEMPTS_PER_HOUR` **4** | **maximum actuations in any rolling hour 2**, window opening **`2026-09-13T11:22:57.678Z`** | **No** |
| cooldown after a give-up | `COOLDOWN_S` **3600.0 s** | 13 cooldowns armed; **0** in force at any later outage's rung-1 or rung-2 tick | **No** |
| second-actuator interlock | `INTERLOCK_LOOKBACK_S` **210.0 s** | **0 qualifying rows of 14** (part 2.3) | **No** |

**That 0 is a genuine zero and not an absence**: the denominator is **31
actuations over 44 projected rows**, the refusal branches are in the exercised
code path, and the closest approach to any bound is **210.000 s against a
113.002 s floor** and **2 against a ceiling of 4**. The file's own derivation of
`ATTEMPTS_PER_HOUR` is independently confirmed — the comment at
`camera_recovery.py:268` says the maximum firings in any rolling hour over the
census is 2, the census measures 2, and the window it names is the hour the
comment names. The invariant `MIN_ATTEMPT_GAP_S × ATTEMPTS_PER_HOUR < HOUR_S`
holds: `113.002 × 4 = 452.008 < 3600`.

**RUNG 2's SET IS EMPTY, SO NO PROJECTED OUTCOME DEPENDS ON THE UNPROVEN
SUDOERS STEP.** 0 of 47 outages reach rung 2 — not because the root command was
judged, but because of the distribution's shape: an outage in this store either
cleared well inside 318.604 s or ran for hours past 468.604 s, and nothing ends
in the 150 s band between. The dependence table is therefore empty by
construction: the 29 rung-0 outages are never offered a rung, the 5 rung-1
outages are HTTP to the daemon with no `sudo` on their path, and rung 3
actuates nothing.

**AND THE 13 RUNG-3 OUTAGES REACH THE GIVE-UP *THROUGH* RUNG 2's THRESHOLD
WITHOUT RUNG 2 HAVING BEEN TRIED. This is said explicitly because the sentence
"13 outages reach rung 3" invites the opposite reading.** Each of those 13
paths crosses 318.604 s, where rung 2 is offered; whether rung 2 would have
*issued* anything there is exactly the unproven step, and today it would not get
that far at all, because both of its no-default environment names are absent and
the outcome would be `unavailable` (part 2.4). **So "13 reach rung 3" is a
statement about thresholds and clocks. It is not a statement that rung 2 was
tried and failed on 13 outages.**

**The three human-evidenced closes all reach rung 3**, which is the projection
agreeing with the record about **who ended the outage** — a power cycle
(2026-09-13), "the robot is back online" with a `head_fetch_recovered` row
carrying `fail_class 'unreachable'` (2026-10-19), and a new Pi app instance
5.529 s after the closing row under a new ETag salt plus RYAN-DECISIONS 109
(2026-10-23). It is **not** evidence that rung 1 or rung 2 would have ended them
sooner, and §0's pessimistic assumption forbids reading it that way.

**One outcome vocabulary the census deliberately did not project.** For the 5
rung-1 outages the historical return falls **inside** rung 1's own 210 s walk,
so whether `_PHASE_AWAIT_FRAME` had been reached decides between
`fired-and-the-frame-returned` and `fired-and-no-frame` — and that depends on
phase timings the rows cannot settle. **The census projects the RUNG and not the
outcome word**, on its own stated reasoning that a `fired-and-the-frame-returned`
there would be a coincidence of timing rather than the ladder working, and
reporting one would be the exact sentence the census is forbidden to write.

## 5.7 THE CORRECTION THAT MATTERS MOST, and it corrects parts 0 and 1: outage #8 is rung 0, so the count is 29 / 5 / 0 / 13

**What this file published before, and what it publishes now.** Part 1.7's rung
table and the bucket table under it published **28 / 6 / 0 / 13**, and the
comment at `camera_recovery.py:194` in the tree publishes the same four
numbers. **The true figure is 29 / 5 / 0 / 13.** Part 1.7 and part 1.8 item 7
are **corrected in place** above, with what they said kept visible inside the
correction, because parts 0 and 1 are committed and were **not** pushed when
this was written — so there is a version to correct rather than a published
record to append a superseded note to. **Rung 2's 0 and rung 3's 13 are
unchanged and were never in dispute.**

**The difference is one outage: #8, `$.since 2026-09-14T07:59:19.394Z`, `dark`,
recorded duration 76.518 s — rung 0, not rung 1.** Its end of blindness lies in
**`(101.745, 107.173]` s**, and the WHOLE interval is below
`BOUND_S = 108.604`, so **the rung is determined even though the exact stamp is
not** (the interval is published as an interval; no record carries the frame's
own `recv_ts`). The two bounds, agent-measured (outage #8 adjudicator), rows
printed in full in its record:

| reading | stamp | implied seconds from `$.since` |
|---|---|---:|
| last fresh frame BEFORE the outage | `07:59:11.150Z`, etag `6aa7858c-j73310` | — |
| #8's own close, carrying **that same identity** (so D1 FALSE) | `08:00:35.912Z` | 76.518 |
| the successor's last fault row, `last_fresh_ts` still `07:59:11.150Z` (**still blind**) | `08:01:01.139Z` | **> 101.745** |
| the successor's own close, etag **`6aa7a9c2-j181`** — **new salt, `seq` reset** | `08:01:06.567Z` | **≤ 107.173** |
| margin to the bound | — | **1.431 s** |

**THE DECIDING SENTENCE IS INTERNAL TO OUR OWN TABLE.** The census that produced
the 6 dates #8's end of blindness at **110.904 s** — and that is **3.731 s AFTER
a genuinely fresh frame the same table certifies**, because the same table
classes the successor outage (`$.since 2026-09-14T08:00:35.885Z`) a **SELF-HEAL**
whose real close at **08:01:06.567Z**, etag `6aa7a9c2-j181`, **contributes
30.682 s to the eleven durations that SET the bound.** The room cannot have been
blind at 110.904 s and healed at 107.173 s. One of the two readings has to go,
and it is not the one the bound is built from.

**Settled at the writer, which is where the dispute actually lives.** The
ladder's quantity is **`CameraHealth.fault_s` and nothing else**:
`camera_recovery.py:819` passes `health.fault_s` as `_next_rung`'s only
argument and `:868` tests it; `fault_s` is
`max(0.0, self._clock() - self._fault_since)` at
`ingest_head.py:1371`, a `time.monotonic()` difference read once per tick
(`:1350` the property, `:1929`/`:1974` the clock injection) — **re-resolved here
against blob `f8d9b8ad`**:

- `_fault_since` is **cleared only by a FRESH frame**: `ingest_head.py:1445` is
  the caller `self._recompute(now, fresh=result.kind == FRESH)`, `:1499` is the
  HOLD `if state == CAMERA_OK and self._state != CAMERA_OK and not fresh:
  return`, and `:1130` sets `result.kind = FRESH` **only** when the frame
  identity moves. `last_fresh_etag`/`last_fresh_seq` are assigned only in
  `observe`'s FRESH branch (`:1399-1403`).
- **A kind change does not re-anchor it**: `:1522` is `if was == CAMERA_OK:`,
  guarding the assignment at `:1523`, so on a `dark` → `error` transition `was`
  is `CAMERA_DARK` and the anchor stands (`tick.py:1314` keeps the same rule for
  the row's `$.since`). **So post-274 #8 and its successor are ONE episode
  anchored at 07:59:19.394Z**, and the successor's `$.since` lands **27 ms**
  before #8's recorded close — there is no gap between them.

**Therefore the salt/seq reconstruction IS the ladder's quantity**, not a rival
proxy for it: it identifies the first observation at which the frame identity
moved, which is precisely `_recompute`'s clearing condition, read off the **same
writer**. And the 110.904 s figure answers a **different question** — "by when
could a downstream consumer prove frames had returned" — which is an upper bound
on blindness and strictly later than the state machine's clearing instant. Both
readings are published here; neither is averaged; each is labelled with the
question it answers.

**A CITATION CORRECTION OF THE RECORDS' OWN, made here rather than relayed.**
The outage #8 record and the SIGSEGV control record cite the same
`ingest_head.py` blob this file cites (`f8d9b8ad`) but give four of those lines
**three lines late**: the `_recompute` caller as `:1470` (it is **`:1445`**; the
text at `:1470` is a docstring line), the HOLD as `:1502` (**`:1499`**), the
anchor guard as `:1524` (**`:1522`**, with the assignment at `:1523` and the
clear at `:1527`), and the FRESH-branch assignments as `:1398-1401`
(**`:1399-1403`**). The `RUNG_AFTER_S` dict is cited as `:214-218` and is at
**`:208`**. **Every reading those citations carry is unaffected** — the code at
the corrected lines says exactly what the records say it says, which is why this
is a citation fault and not a finding fault — and the lines above were
re-resolved here against the blob rather than copied forward.

**AND THE PROVENANCE FAULT, WHICH IS MINE AND IS NOT SOFTENED: `28/6/0/13` WAS
PUBLISHED THREE TIMES AND ALL THREE ARE ONE INSTRUMENT.** Verified
independently of anybody's assertion by the outage #8 adjudicator, which read
the scripts:

| publication | where | what it actually is |
|---|---|---|
| 1 | `275-census/12c-bound-and-rungs.txt:83-86` (and `:105`, outage #8's own row: `110.904 (first fresh-gated row - since (the recorded at is a FLOOR)) \| 1`) | the census agent's script `275-census/bound.py:16-30` |
| 2 | the comment at `camera_recovery.py:193-196`, which **names `275-census/12c`'s table as its source in as many words** | a quotation of publication 1 |
| 3 | part 1.7's bucket table, labelled **"agent-measured"** | a quotation of publication 1 |

**One reading wearing three hats.** And **part 1.8 item 7's "Reproduced" is not
corroboration of it**: the re-derivation script
`275-results/MARKER-275-results-agent-verify.py:91-127` is a line-by-line
re-implementation of `bound.py` — its `VIS` list at `:91` is **byte-identical**
to `bound.py:16` by string compare, and the `tick_summary` scan, the branch
structure, the `min()` combination and the thresholds all match. **Two
implementations of ONE method over ONE input**, which is the rule's own case:
agreement among instruments sharing an input is not corroboration. The thirteen
"re-derived here" groups in part 1.8 are real re-derivations; **item 7 is the
one that is not**, and it is corrected in place above.

**And the structural reason the answering row was invisible to that
instrument.** Its candidate set is "the first VISIBILITY event after the
RECORDED close" and "the first `tick_summary.$.last_fresh_ts` after it", and
**it contains no `camera_recovered` row at all**. The tightest available
row — the successor's own close at 08:01:06.567Z, written by the same writer,
with a moved salt — sits **between** the two candidates and the method cannot
see it. For #8 the two candidates were a `gist_call` at 08:01:10.298Z
(**110.904 s**, the `min`, and therefore the figure that produced the 6) and a
`tick_summary` at 08:01:23.527Z (124.133 s, discarded by the `min`).

**TWO CORRECTIONS INSIDE THE CENSUS'S OWN REASONING, recorded so the next reader
does not inherit either.** (a) The rung census's §7.2 states that "only the
looser `tick_summary` stamp (124.133 s) puts #8 above the bound": **that
misattributes the figure.** The 6 came from the **`gist_call` at 110.904 s**;
the `tick_summary` candidate was thrown away by the `min()`. Both exceed the
bound, so the rung conclusion is unaffected — but the instrument it names is
not the one that produced the disputed 6, and a `gist_call` is a downstream VLM
consumer of a frame that had already arrived. (b) The same section reports that
an earlier run put outage **#16** at rung 1 on "an IEEE double residue":
**measured at the three census files, it was INSTRUMENT SELECTION and not a
float.** `12-bound-and-rungs.txt` reads 27/7/0/13 with #16 at `109.785 (first
fresh-gated row - since) | 1`; `12b` reads 28/6 with #16 at `108.604 (first
fresh-gated row - since) | 0`; `12c` reads 28/6 with #16 at `108.604 (at -
since (on a REAL close at IS the truth)) | 0`. The fix was to use `at − since`
on a genuinely fresh close. **No float comparison changed.** Naming one of
observation / cause / conclusion: in both cases the **conclusion** stands and
the **cause** does not.

**The fragmentation pattern is general, and only #8 crosses the bound.**
Agent-measured (outage #8 adjudicator) over all three adjacent `dark`→`error`
pairs: in every pair the predecessor's close carries its own frozen identity
(D1 FALSE), the successor's `$.since` lands within 10–30 ms of it, the
successor's last fault row still carries that frozen identity, and the
successor's close carries a **new salt with `seq` reset to 178–181**. Merged,
the three episodes end at **205.663 s** (#6), **107.173 s** (**#8**) and
**169.929 s** (#11) — and **only #8 is below 108.604**, which is why exactly one
outage moves and the rung-3 count is untouched. The set difference is exactly
`{#8}`: the census's rung-1 set is {#1, #6, **#8**, #11, #23, #41} and the
corrected one is {#1, #6, #11, #23, #41}. The two margin rows the census names
(#30 at 108.084 s and #33 at 107.865 s under projection B) are rung 0 under
**both** readings and cannot move the count. **`28+6+0+13 = 47` and
`29+5+0+13 = 47` both close**, which is why the arithmetic never caught it.

## 5.8 TWO OPEN ITEMS, written as open, and neither is resolved by this file

**OPEN (1): THE BOUND MAY HAVE TO RISE, AND IT IS THE PLANNING SESSION'S CALL.
This file does not re-derive it.** Three of the eleven self-heal durations that
`BOUND_S` is the maximum of — **29.416, 30.682 and 46.808 s**, hard-coded at
`camera_recovery.py:111-114` — are the **SUCCESSOR halves of the three
fragmented `dark` outages above** (agent-measured, outage #8 adjudicator:
`05:26:36.353 − 05:26:06.937 = 29.416`; `08:01:06.567 − 08:00:35.885 = 30.682`;
`18:00:41.001 − 17:59:54.193 = 46.808`). Under the code in force they cannot
occur as rows at all. **Note (b) at `camera_recovery.py:126-134` names only
ONE fragmentation artefact — the 108.604 s row — and there are four in the same
list.** Merged, those three episodes end at **205.663, 107.173 and 169.929 s**,
and **two of the three exceed 108.604**, so **if merged episodes qualify as
self-heals the bound no longer protects all eleven and would have to rise.**
**Whether they qualify was not measured.** It is a definitional question — what
counts as healing on its own, when the "heal" is the tail of a longer blindness
— it belongs to step 1 and to the planning session, and no new bound is stated
here. Part 1.6's derivation is left exactly as it stands.

**OPEN (2): THE INCLUSIVE COMPARISON IS LOAD-BEARING WITH ZERO MARGIN, AND NO
ARM PINS IT.** `camera_recovery.py:868` is `if fault_s <= RUNG_AFTER_S[rung]:
return None` — **non-strict on the do-not-fire side** for the actuating rungs,
while rung 3 at `:873` is strict (`fault_s > ...`); the two are consistent as
"fires strictly above the threshold". Agent-measured (outage #8 adjudicator),
run under the live venv with `camera_recovery.__file__` asserted and printed:

```
BOUND_S        = 108.604   0x1.b26a7ef9db22dp+6
#16 duration   = 108.604   0x1.b26a7ef9db22dp+6
d16 == BOUND_S : True
d16 <= BOUND_S : True   -> rung 0     (the operator in the tree, :868)
d16 <  BOUND_S : False  -> rung 1     (strict)
```

**The two doubles are bit-identical**, because `timedelta.total_seconds()`
computes `108604000 / 10**6`, which rounds to the same double as the literal.
**And they are bit-identical because outage #16 is the row that SET the bound:
the bound IS the maximum of the set it protects, so the margin at the top is
zero by construction.** With `<` instead of `<=`, #16 fires rung 1, the
protected count becomes **10 of 11**, and both `BOUND_RULE` (`:149`) and part
1.6's own rule sentence become false.

**No arm pins the boundary.** `tests/rules/test_perception_camera_recovery.py:366-369`
(blob `4a94df4c`, read here) is `assert BOUND_S == max(self_heals)` and
`assert [d for d in self_heals if d > BOUND_S] == []` — **written with `>`**, so
it pins the SET and would pass unchanged under a strict ladder. (Read from
source only: the PYTEST CLAUSE held for parts 2 to 5 and the arm was not run.)

**AND THE DEEPER READING, WHICH IS ABOUT THE LIVE LADDER AND NOT THE CENSUS.**
At runtime `fault_s` is a `time.monotonic()` difference sampled once per tick
(`ingest_head.py:1371`), so it **cannot land on the double `108.604`** and `<`
versus `<=` is practically unreachable live. The corollary is the real risk:
**a future outage of exactly outage #16's physical length fires or does not fire
essentially at random**, a few milliseconds either side. "Protects 11 of 11" is
in part an artefact of an exact-decimal replay against a bound set AT the
maximum, and the live ladder inherits no such guarantee. If 11-of-11 protection
is meant to be a property of the live ladder, it needs a margin above the
observed maximum rather than equality with it, and the operator needs an arm at
exactly `BOUND_S`. **No code was changed and no recommendation here is applied.**

### 5.8a AMENDMENT: BOTH OPEN ITEMS WERE RULED ON ORIGIN WHILE THIS WAS BEING WRITTEN, and the ruling is recorded here rather than inherited silently

**Read here at origin after the last edit to this file**, because the live tree
moved twice mid-write (part 2.1) and one of the moved files is brief 275 itself:
**two amendments were added, at 2026-10-25 15:35Z and 15:37Z**, and between them
they rule on **both** of the items above. **Neither item is re-derived here and
no bound is stated by this file** — what changes is the items' STATUS: they stop
being open questions for the planning session and become ruled work that is
owed.

**On open item 1 (the bound), quoted from the brief at origin, AMENDMENT
2026-10-25 15:35Z clause (1):**

> `The quantity the ladder compares is health.fault_s, anchored at the first
> fault and cleared only by a fresh frame, so a dark fragment and its successor
> are ONE episode to the ladder. The bound is therefore derived over MERGED
> episodes, the same subject: the three successor halves (29.416, 30.682,
> 46.808 s) become 205.663, 107.173 and 169.929 s. Whether each merged episode
> qualifies as a self-heal is measured, not assumed: a fresh close with a new
> salt and no evidenced intervention inside the merged span (body-app restarts,
> camera_wayback rows, Ryan's restarts by his word) qualifies; any that fails is
> listed with the evidence. The bound is the maximum qualifying merged duration;
> if all three qualify it is 205.663 s and the extra blindness on a stall (about
> 97 s on the 13 that reach rung 3) is stated plainly in results and to Ryan,
> who can move it.`

So the definitional question item 1 names — what counts as healing on its own
when the "heal" is the tail of a longer blindness — **is answered by a ruling
and assigned as a measurement**, with the qualifying test written out. **What
this file measured is unchanged and still stands**: the three durations ARE the
successor halves, note (b) at `camera_recovery.py:126-134` names only one of the
four artefacts, and the merged ends are 205.663 / 107.173 / 169.929 s with two
of the three above 108.604. **Whether each qualifies is still unmeasured here**,
and the ~97 s figure in the ruling is the planning session's and is not
re-derived in this file.

**On open item 2 (the comparison), AMENDMENT 2026-10-25 15:35Z clause (2):**

> `The comparison carries a MARGIN: BOUND_S is the maximum plus one tick
> interval (the writer's cadence, read from the tick), the test is strict <, and
> an arm drives the boundary from both sides (the maximum itself is rung 0;
> maximum plus two ticks fires); a second arm asserts BOUND_S > max(self_heals)
> strictly, so a future re-derivation cannot set them equal.`

That is the two things item 2 says are missing — a margin above the observed
maximum, and an arm at the boundary — ordered as work. The 15:37Z amendment
bounds what the margin claims: *"The margin in clause (2) is for a well-defined
strict comparison only, one interval of the cadence at the writer that stamps
`fault_s`, named beside the bound; no physical safety margin is intended, since
a false rung-0/rung-1 boundary costs one way-back call on a camera about to
heal."* **The bit-identical doubles, the `>`-written arm at
`tests/rules/test_perception_camera_recovery.py:366-369` and the
cannot-land-on-that-double reading above are the measurements behind the ruling
and are unaffected by it.**

**And clause (4) of the 15:35Z amendment orders into results exactly what part
5.7 carries**: *"three publications of one instrument (`bound.py`) whose
candidate set had no `camera_recovered` row, and a 'reproduction' byte-identical
to the original expression; outage #8 is rung 0, its end of blindness in
(101.745, 107.173] s."* It is in 5.7, with the interval published as an interval.

## 5.9 The comment at `camera_recovery.py:194` is wrong in the tree, nothing executes on it, and it is not being slipped into a docs commit

**The text, read here at blob `ba489d79`, `camera_recovery.py:191-196`:**

```
#: THE THREE THRESHOLDS. Each rung waits for the one below it to have had its
#: whole budget, so a rung never fires while the previous one could still be
#: working: 108.604, 318.604, 468.604 s. These are the numbers the census
#: replayed the 47 outages against (rung 0: 28, rung 1: 6, rung 2: 0 under the
#: pessimistic assumption that nothing the ladder does changes the outcome,
#: rung 3: 13).
```

**It asserts two things and only one is wrong.** The three thresholds are
108.604 / 318.604 / 468.604 s and each rung waits out the one below — **TRUE**,
verified by reading `RUNG_AFTER_S` back through the module as
`{1: 108.604, 2: 318.604, 3: 468.604}`. The per-rung counts 28 / 6 / 0 / 13 are
**the wrong census**, by 5.7: they are **29 / 5 / 0 / 13**.

**NOTHING EXECUTES ON IT.** `:197-199` assign the three thresholds from
`BOUND_S` and the two budgets and do not reference the counts; `:208` builds
`RUNG_AFTER_S` from those three names only; `:1400` writes `"bound_s": BOUND_S`
onto the row and writes no count; and a grep over the tree finds no consumer of
28/6/0/13 anywhere but in prose and in part 1.7. **`ATTEMPTS_PER_HOUR = 4` is
unaffected and was checked rather than assumed**: moving #8 from rung 1 to rung
0 **reduces** the firings in its hour, so the worst rolling hour stays **2**,
and `MIN_ATTEMPT_GAP_S` and the fragment-pair reasoning at `:232-241` are about
outage STARTS rather than rungs and are untouched.

**AND IT IS NOT BEING CORRECTED HERE, DELIBERATELY.** `camera_recovery.py` is
under `perception/`, so the classifier makes any edit to it a **FULL** receipt
(part 3.1's five reason lines are the proof — the first of them names this exact
file). **A docs commit may not carry a `perception/` edit**, and a correction
worth making is still worth making with its receipt. **The correction is owed as
a code change with a FULL receipt behind it, and the honest interim state is
that the tree carries a comment this results file contradicts in 5.7.**

**AND THE FORM OF THAT CORRECTION WAS RULED ON ORIGIN AT 2026-10-25 15:37Z, AND
IT IS NOT THE FORM ANYBODY HERE PROPOSED.** Quoted: *"the `camera_recovery.py`
comment stops restating a measurement. It names the thresholds' SHAPE
(`BOUND_S`, `+210`, `+360`), says the bound is derived in results 275 and points
at that file's part; no figures. A comment restating a census went stale twice in
one day; the results file is where a dated figure lives."* The 15:35Z
amendment's clause (3) — correct the comment's figures to `29/5/0/13` in the
same commit as the margin change, one FULL receipt, **not** slipped into 282 —
is **replaced** by that: the comment is to carry no census at all. **So the
replacement text the outage #8 adjudicator drafted for `:191-196` is superseded
before it was ever applied**, because it restates the corrected census in prose,
which is the thing the ruling forbids; it stays in that agent's record as the
measurement's write-up and not as text to paste. Its proposed line for note (b)
at `:126-134`, about the three unnamed fragmentation artefacts, is overtaken the
same way by 5.8a's clause (1), which **merges** those episodes rather than
annotating them.

## 5.10 `personality.md` row 2.1 was NOT moved, and the reason is in the row itself

The brief's own clause is *"Serves `docs/architecture/personality.md` section 2
(row 2.1, the blind room block; **gx10-1 moves the row, the planning session
re-tenses the prose**)"*. **No row of `personality.md` moved in parts 2 to 5,
and nothing in that file was changed.** Three reasons, each read here:

**(1) There is no 275 row to move, and adding one is prose.** Read here, the
audit table carries **three** `| 2.1 |` rows — the room model's, "migration rows
carry their direction", and "the blind room block names WHICH blindness" (the
third is 275's). A grep for `275` over the whole file returns **one** hit, inside
that third row's note, and it is forward-looking: *"brief 275 owns the trigger
and the bound."* So the mechanisms available are (a) amend that note, (b) add a
fourth `| 2.1 |` row, or (c) amend the dated header paragraph's `2.1 moved by …`
enumeration. **Every one of the three is writing prose**, and the brief assigns
the prose to the planning session.

**(2) The status column cannot be flipped without saying something false.** The
column holds exactly one of four words — `LIVE`, `BUILT-OFF`, `NOT BUILT`,
`READ OWED` — enforced by `tools/record_check.py`'s
`check_audit_status_column` (read here). That row's `LIVE` is currently about
230, 272 and 274, all three of which **are** live from the 09:05Z ordered
restart. 275's ladder is in the tree behind an arm that is absent from the
running child, which is **BUILT-OFF** by the audit's own definition ("in the
tree, behind a switch that is off or without a caller"). **One row cannot hold
two statuses**, so flipping this one to BUILT-OFF would falsify 272 and 274 and
leaving it LIVE would falsify 275.

**(3) And the audit's own rule is "a landing moves its row in the same push" —
275 is not there yet.** The first live firing is OWED (part 4.5), the publish
read for the 14:55:40/42Z restart is unread (part 3.5), and part 5.8's open
item 1 holds the bound question. **A row moved now would be re-tensed twice.**

**What whoever moves it needs is already written and does not have to be
invented**, which was the point of specifying it early: **part 1.5 is the
vocabulary** (what the row may say — that a fault older than `bound_s` is acted
on, that the floor is set so no measured self-heal would have been restarted,
that the ladder restarts the app rather than diagnoses the fault; and what it
may NOT say — that the robot tells a self-heal from a stall, that the bound
separates the two cases, or that an outage past the bound is a stall), **part
0.3 is rung 2's two readings**, and **part 5.6 is the sentence the rung counts
may not be bent into**. The honest tense part 1.5 proposes stands: *past this
floor the robot stops waiting.*

**`make lint` was run in this worktree after these edits and before the commit,
and `tools/record_check.py` is the reader that would have caught a 176+ results
file ignoring the document** (part 5.12).

## 5.11 Results 130's tally entry, which was OWED and is now written

The re-run rule ends *"every event goes to results 130's tally"*, and the
step-5 replays agent correctly recorded that writing it is a production-file
write and not its own: **OWED**. It is written now, as one row appended to
`docs/results/130-phase-a-arming.md`'s REPLAY-GATE FLAKE TALLY in that table's
existing shape (`| when | event | child exit | stderr | NVRM in the child's
window | receipt | source |`), newest first:

- **when** 2026-10-25 15:01:31Z; **event** the one case, with the
  within-tree pass/fail pair of 5.2 beside it; **child exit** 139; **stderr**
  826 → 896 B, sha16 `763a40a4588f6103` → `a64bf38f43313419`, the one novel line
  `[nvimgcodec] Failed to retain CUDA primary context`; **NVRM** **16** lines in
  the child's own window with the boot total 18 and the control's six zero
  windows; **receipt** the honest answer, which is that this run was **not
  inside a receipt**; **source** this file.
- **16 and not 32, and the tally's own scaling is why that is consistent**: the
  two 2026-10-09/10 rows carry **32** for **two** fatal children, and this
  event has **one**.
- **No re-run**, with the two failing conditions named in the rule's own terms.
- **The attribution to the machine**, carrying the control's counts (0 of 3 red
  at `89272c17`, 0 of 3 at `d6f4a1cd`, against 1 of 1 red at `d6f4a1cd`) **and**
  the sentence that 6-of-6 green does not clear the diff by itself, with 130's
  own 2026-10-10 row as the reason.

**AND ONE THING ABOUT 130's OWN EVIDENCE, found by the control agent and
recorded in that file beside the tally: the gate's comment at
`tests/replay/test_perception_gate.py:214-219` citing 2026-09-28 is NOT a second
witness.** The tally's 2026-09-28 row is back-filled from `CLAUDE.md` and the
comment is the same single source, so the comment and the row are **one piece of
evidence wearing two hats**. The receipt-held events in that tally are the two
of 2026-10-09/10. **So 130's four recorded instances of this signature are four
SIGHTINGS of fewer independent witnesses than they appear**, and the rate
paragraph's own warning — that five of seven rows carry no receipt reference —
is sharper than it reads.

## 5.12 `make lint`, the one gate parts 2 to 5 ran

**The PYTEST CLAUSE held: no pytest, no `make test`, no `make test-orders`, no
`make test-clock`, no receipt, no `four_gates.sh`, no `window_receipt.sh` was
run for this file.** The code receipt is already green at `4a331592` (part 3)
and parts 2 to 5 are prose. The one exception is `make lint`, run **in this
worktree after the last edit and before the commit**, because since task 179
`personality.md` and every brief or results file numbered 176+ are inputs to it
and a docs-only commit can red the lint gate. Its three commands' outcomes and
`tools/record_check.py`'s own summary line are reported with this commit.

---

**WHAT IS STILL OWED AFTER PARTS 2 TO 5**, each named with where it is written
up: **the first live firing of the ladder** (part 4.5, with the read specified);
**the publish read for the 2026-10-25 14:55:40/42Z restart** — the step line,
the new perception child's `tick_started`, the first-minute WARNING and ERROR
counts (part 3.5, UNMEASURED and not clean); **the bound re-derived over MERGED
episodes with each merged episode's self-heal qualification measured**, ruled on
origin at 15:35Z, which may move `BOUND_S` upward to as much as 205.663 s and
costs about 97 s of extra blindness on the 13 rung-3 outages if it does (part
5.8 open item 1 and 5.8a); **the margin and the strict `<` with a
boundary-driving arm on both sides**, ruled in the same amendment (part 5.8 open
item 2 and 5.8a); **the `:194` comment rewritten to carry the thresholds' SHAPE
and no census**, ruled at 15:37Z, riding in the same FULL receipt as the margin
change and explicitly not routed to 282 (part 5.9); **the rung counts
re-derived under the new bound over the merged population with their own
denominator** (part 5.6's label); **row 2.1**,
whose prose is the planning session's (part 5.10); **`camera_wayback.sh`'s gate
2 `Store.open` under `DRY_RUN=1`**, routed to brief 282 (part 4.4); **why
15:01:33Z had no context-buffer headroom and 15:17Z did**, unmeasured and not
ruled out, and the container `.LogPath` denial behind it (part 5.5); **the 15
in-suite item skips by name** — the receipt's 16 being 15 item skips plus 1
uncollected module — which needs `-rs` on the gate (part 3.4). **The replay
run's second skip is no longer owed**: it is that same uncollected cv2 module,
stopping at collection and not an extra arm (part 5.4(a), corrected
2026-10-25).

---

# 6. The bound re-derived on MERGED episodes: `BOUND_S` = 205.734 s over 39 episodes

**THIS PART EXISTS BECAUSE THE CODE POINTS AT A DERIVATION OF A NUMBER IT NO
LONGER HOLDS.** `perception/src/perception/camera_recovery.py` now reads
`BOUND_S = 205.734` (`:187`, blob `6517987c952cca1ea46a778f7add301ee1517ca8`)
and its own comment sends the next reader to this file for the arithmetic
(`:182-183` and `:249-250`). **Part 1.6 above derives 108.604 s**, over 47
recorded outages, and part 1.7 projects the rungs over that same 47. Both are
kept exactly as they were written and both are still true of the population and
bound they name. **The derivation that produced the figure now in the code is
this part**, and every figure below carries the bound and the population it was
projected under, as the 2026-10-25 15:37Z amendment requires.

**THE PROVENANCE LABEL THIS PART USES IS A SIXTH ONE, and `measured here` is
not among them.** This writer ran no store query and no arithmetic of its own:

- **relayed from the merged-bound record (agent-measured, gx10-1, 2026-10-25
  15:41–16:0xZ)** — the measuring agent's own store reads, scripts and tables
  under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-merged-bound/`
  (`record.md`, 727 lines; `merge2.py`, `episodes.json`, `project.py`,
  `project.out`). **Every number in part 6 is relayed from that record**, and
  where the record gives two readings of one quantity both are published here
  with the question each answers, never reconciled.
- **read here (results-writing agent, gx10-1, 2026-10-25 16:4xZ)** — this
  writer's own reads of the tree: the three source files' blobs, the ruling at
  `origin/main`, the commit messages, and the build agent's pre-change and
  post-change pytest captures under
  `/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-bound-build/`.
  Every `file:line` below was re-resolved in this worktree after the last edit
  to this file and travels with its blob hash; the table of them is 6.10.

**ONE WORD, ON PURPOSE.** The word "landed" appears below only inside material
quoted verbatim from `origin/main`'s ruling, from the commit messages or from
the code's own comments, where it describes the 108.604 s bound that was in
force. **It is not this writer's word about 275**: 275's first live firing is
OWED (part 4.5), the ladder is in force unarmed (part 2.4), and nothing in this
part changes either.

## 6.1 The subject, and why the denominator changed: 47 recorded outages are 39 MERGED episodes

The quantity this ladder compares is `health.fault_s`, **anchored at the first
fault and cleared only by a fresh frame.** The three lines that make that true,
each re-resolved in this worktree (`perception/src/perception/ingest_head.py`,
blob `f8d9b8ade5a82d2407a88c261ead2879ccc8275b`):

| what | the line | file:line |
|---|---|---|
| the state is recomputed with freshness as its one caller-supplied fact | `self._recompute(now, fresh=result.kind == FRESH)` | `ingest_head.py:1445` |
| the HOLD: a return to `ok` without a fresh frame does not clear the fault | `if state == CAMERA_OK and self._state != CAMERA_OK and not fresh: return` | `ingest_head.py:1499` |
| **THE GUARD, and it is the whole of 6.1** | `if was == CAMERA_OK:` re-anchors `_fault_since`; `elif state == CAMERA_OK:` clears it | `ingest_head.py:1522`, `:1526` |
| `last_fresh_etag`/`last_fresh_seq` are assigned ONLY in the FRESH branch | `observe`'s `if result.kind == FRESH:` block | `ingest_head.py:1399-1403` |

**The guard is `was == CAMERA_OK`, not `was == CAMERA_DARK`.** A change between
fault KINDS does not re-anchor, so the rule is general over kinds: `dark` →
`error` does not re-anchor **and neither does `frozen` → `error`**. The
2026-10-25 15:35Z amendment's clause (1) names "a `dark` fragment and its
successor"; the mechanism in the file is wider than that sentence, and three of
the eight merge pairs below are `frozen` → `error`. The 16:12Z amendment is the
ruling on that reading, quoted verbatim:

> "gx10-1's derivation: the `was == CAMERA_OK` guard means `frozen`->`error`
> does not re-anchor either, so 47 recorded outages are 39 merged episodes (8
> pairs); the landed docstring's freshness rule (`ingest_head.py`,
> `_recompute`'s 26/13/0) is the discriminator, not the census's D1 alone"

**The discriminator is the freshness rule the file already states.** Over the
39 closed outages, each `camera_recovered` row joined to the last
`camera_fault` row of its own `$.since`, a frozen identity — or both ABSENT
with `$.last_fresh_ts` ABSENT too — means no FRESH observation happened:
**26 false, 13 real, 0 undetermined**, stated in the code at
`ingest_head.py:1472-1478` and reproduced by the merged-bound record's own
independent SQL (relayed from the record §A.2, which classes the 47 as 13
`REAL_MOVED`, 24 `FALSE_FROZEN`, 2 `FALSE_BOTH_ABSENT`, 8 `CENSORED`). Part
1.4's split used D1 alone — 24/13/2, which calls outages #1 and #40
UNDETERMINED — and that reading is what made the merge pair at #1+#2 invisible
to part 1. Both readings put **the same 13 rows in REAL**, so no reading moves
that column.

**THE EIGHT MERGE PAIRS** (relayed from the record §A.3; the gap column is the
successor's `$.since` minus the predecessor's recorded end):

| pred (old #) | kind, freshness class | succ | gap | the frozen identity carried across |
|---|---|---|---:|---|
| #1 `2026-09-12T18:29:47.822Z` | dark, FALSE (both ABSENT) | #2 | **−0.005 s** | ABSENT / ABSENT |
| #6 `2026-09-14T05:23:10.690Z` | dark, FALSE (frozen) | #7 | **−0.007 s** | `6aa6d20f-j365913` / `05:22:55.948Z` |
| #8 `2026-09-14T07:59:19.394Z` | dark, FALSE (frozen) | #9 | **−0.027 s** | `6aa7858c-j73310` / `07:59:11.150Z` |
| #11 `2026-09-14T17:57:51.072Z` | dark, FALSE (frozen) | #12 | **−0.010 s** | `6aa7acd3-j280448` / `17:57:49.082Z` |
| #32 `2026-10-03T23:03:20.100Z` | **frozen**, FALSE (frozen) | #33 | **−0.056 s** | `6ed4064f-j1900313` / `23:03:20.097Z` |
| #34 `2026-10-06T22:58:11.051Z` | **frozen**, FALSE (frozen) | #35 | **−0.002 s** | `16472024-j2667561` / `22:58:11.048Z` |
| #36 `2026-10-12T22:41:13.208Z` | **frozen**, FALSE (frozen) | #37 | **−0.082 s** | `43f80666-j2807290` / `22:41:13.201Z` |
| #44 `2026-10-19T09:17:01.645Z` | error, CENSORED (close row LOST) | #45 | **+10.725 s** | ABSENT / ABSENT |

The negative gaps are the fragmentation signature: the successor's `$.since` is
stamped from `now - (now - since)` while the close is stamped with `utcnow()` a
few ms later.

**#44's CLOSE ROW EXISTS AND WAS LOST, and that is measured and not assumed.**
#45's first fault row reads `"seconds": 172.509` off its own `$.since`, so
`_fault_since` was re-anchored there, which per `:1522` requires the state to
have passed through `CAMERA_OK` — so the close row existed. The record found
where it went: **`store_upgraded` has 2 rows all-time** (control: the same
count over every source is also 2), the second at
`2026-10-19T09:21:36.507Z` with `degraded_s` **170.016** and `logged_rows` 22,
`replayed` **0**, so that degradation window ran `09:18:46.491Z` →
`09:21:36.507Z` and **#44's close at `09:18:48.928Z` is inside it.** No process
boundary falls in the pair and the process never saw a fresh frame, so under
the ladder's own clock `_fault_since` never cleared. The corroboration is the
`tick_summary` at `09:21:48.566Z` reading `frames_in 0, frames_fresh 0`. This
is the only one of the eight censored outages whose close falls inside a
degradation window.

**`29 + 5 + 0 + 13 = 47` CANNOT SURVIVE MERGING, and it is kept rather than
rewritten.** Part 5.6's and 5.7's rung counts are a count over 47 `$.since`
keys; the ladder compares `fault_s` anchors, of which there are **39**. The 47
is not wrong about what it counted — it is a denominator that does not exist
under the ladder's own subject. Per the 15:37Z amendment, in its own words:

> "the results file is where a dated figure lives, labelled by the bound and
> population it was projected under (`29/5/0/13` over 47 is the projection
> under the landed 108.604 s and is published as that)."

**So: `29 / 5 / 0 / 13` over 47 is the projection under the 108.604 s bound
over the unmerged 47 recorded outages, and it is published as exactly that.**
The merged projection is 6.5 and carries its own denominator.

## 6.2 Qualification, measured and not assumed: 11 candidates, 10 qualify, 0 UNDETERMINED

Part 1.5(a)'s eleven self-heals map onto **eleven merged episodes**. The
ruling's three tests (15:35Z: "a fresh close with a new salt and no evidenced
intervention inside the merged span ... qualifies; any that fails is listed
with the evidence") were applied to each. **10 of 11 QUALIFY; 1 FAILS with its
row as the evidence; 0 of 11 are UNDETERMINED.** All figures relayed from the
record §B.5.

**THE ONE THAT FAILS IS THE OLD 169.929 s**, and the row is this
(relayed from the record §B.2):

| field | value |
|---|---|
| `ledger` id | **56781**, `writer=perception.tick` |
| `ts` | **`2026-09-14T17:59:54.085Z`** |
| event | **`app_restart_requested`**, `requested: true` |
| what it did | a POST to `http://192.168.88.2:8000/api/apps/restart-current-app` |
| `error` | **`"TimeoutError: timed out"`**, `status` null |
| `why` | `camera dark >= 120 s; no run in flight, nothing speaking`, `dark_s 123.013` |
| where it sits | **inside the merged span**, **46.808 s before the close** |

**THE OLD SELF-HEAL OF 46.808 s WAS NEVER ONE, and the only reason that was
invisible is the boundary the old census measured against: the request row
falls 0.108 s on the PREDECESSOR's side of outage #12's `$.since`.** Outside
#12 as part 1 measured it; inside the merged episode. The camera's return came
back on a new app instance after a restart had been asked for.

**It does not move the bound and that is said plainly:** 169.929 s is below
both 205.663 s and 267.947 s, so whichever way the timed-out POST is read — an
intervention, or state-unknown because the daemon's answer never came — the
maximum is unchanged. What it changes is the record.

**THE INSTRUMENTS, NAMED BEFORE READING, EACH WITH ITS CONTROL** (relayed from
the record §B.1–§B.4). ABSENT and 0 are different tokens here and which is
which is stated:

| intervention | reading | control |
|---|---|---|
| a body-app restart by perception's own retired actuator | **3 rows all-time** (`app_restart_requested`/`app_restart_suppressed`), all `writer=perception.tick`; the two others are `requested: false` (one `robot not idle`, one blocked by `PERCEPTION_ALLOW_APP_RESTART='0'`, neither a POST) | the same `IN (...)` predicate on sibling keys returns `camera_recovered` **39** and `head_fetch_recovered` **2**, so the index and shape are live |
| `camera_wayback` rows | **0** across every `source`, by the `writer` column, and on **both** `row_keys` copies' spelling (`perception/src/perception/row_keys.py` and `brain/src/brain/row_keys.py` spell the one string) — **and STRUCTURALLY ABSENT**: `tools/camera_wayback.sh` was first committed **`2026-10-24T18:26:15Z`** (commit `a929547d`), after every candidate span, the last of which ends `2026-09-17T07:38:30.378Z`. The script did not exist, so it cannot have fired | **146** distinct `$.event` values in the store, **26,593** rows match `$.event LIKE 'camera%'`, **57** distinct writers; `writer LIKE 'tools.%'` is 0, which says the instrument has never been exercised by any tool |
| Ryan's restarts by his word | **0 of his turns** (`source IN ('voice','web')`) inside **every one of the 11** candidate spans | **positive control 21** of his turns over `2026-09-12T18:00–19:00Z`, an hour that contains a span returning 0; denominators **1,073** of his turns over 2026-09-12..09-18 (per-source that week: NULL 1,093, voice 1,073, overheard 16 counted separately and excluded), and over those 1,073 a keyword sweep for `restart`/`restarted`/`reboot`/`rebooted`/`power cycle`/`unplug` returns **0 rows**; the 14 lead-in turns were read in full and are ordinary conversation |
| `body.pose` | **ABSENT as an instrument, not 0.** Its first row is `2026-09-15T00:11:42.222Z`, after seven of the eleven spans, and it is an edge-driven writer: a control hour `2026-09-15T01:00–02:00Z` returns 0 rows with a healthy robot | 1,233,003 rows all-time, `writer brain.body`, `source gateway` — a rate over an edge-driven writer measures churn, not presence |
| `boot_probe` | **ABSENT in every candidate span, not 0** | 10 rows all-time, all `"probe": "engine_boot"` (the brain's own engine, not the Pi), all 2026-10-24/25 |

**AND THE REACH OF THE SECOND TEST IS BOUNDED, which the record states rather
than leaves implied:** a body-app restart inside a span by an agency OTHER than
perception's own actuator produces no row in this store unless it also produced
a frame. Part 1.5(c) carries the same limit in as many words — the agency is
UNDETERMINED there too. The ruling's test is "no EVIDENCED intervention", and
that is what these five instruments answer.

**`RESTART_AFTER_DARK_S = 120.0` (`ingest_head.py:210`) is why the retired
restarter appears in exactly these spans and nowhere else:** only four outages
were ever `dark`, and they are the four merge predecessors #1, #6, #8 and #11.

## 6.3 The excluded episode, and the distinction that matters more than the exclusion

**Episode 1 — the 267.947 s merged episode, old outages #1+#2 — is OUT of the
population.** The ruling, 2026-10-25 16:12Z, quoted verbatim:

> "(1) episode 1 (267.947 s merged) is EXCLUDED on the cold-start ground alone:
> its span opens 8 ms after a `tick_started` that ends a seven-hour perception
> outage, a cold start finding no frames, not a camera stalling under watch;
> the population the bound protects is the latter, and the brief says so now.
> It is NOT excluded on its salt reading, which would also invalidate the row
> that set the landed bound."

The measurement behind it (relayed from the record §B.6 item 2): perception was
**DOWN from `2026-09-12T11:27:13.541Z` to `2026-09-12T18:29:47.814Z`, 7 h
02 m**, read off the 200 process-boundary rows, and #1's `$.since` is
`18:29:47.822Z` — **8 ms after the `tick_started`.** No `brain_started` row
falls in `2026-09-12T17:00–19:30Z` (control: 200 `brain_started` rows
all-time), so it is not a brain deploy either. **This is a question about who
is in the population, not about where the threshold goes**, and it is the one
thing that moves the bound: with episode 1 in, the maximum qualifying episode
is 267.947 s; without it, 205.663 s.

**THE PART THAT MATTERS MORE, AND IT IS RECORDED BECAUSE IT WOULD OTHERWISE BE
INVISIBLE: episode 1 was NOT excluded on its frame-identity reading.** Test
1's "new salt" cannot be verified by comparison on episode 1 at all — the
pre-close salt is **ABSENT**, because the process had never observed a frame
(`last_etag` and `last_fresh_ts` ABSENT on all 21 of #1's and all 4 of #2's
fault rows). It passes on the published instrument instead: part 1.5(c) states
the salt DIFFERS in 10 of 13 fresh closes, is the SAME in **0 of 13**, and in
the remaining 3 the pre-close salt is ABSENT with `seq` **111, 171 and 177** —
"a counter that has just restarted".

**171 is episode 1's. 177 is episode 12's — the 108.604 s episode, the row that
set the bound now being replaced.** So a stricter identity test would have
disqualified episode 12 by the identical reading, and the bound it set with it.
The test is applied here exactly as it was applied to produce the figure it
replaces, and the exclusion rests on the cold start alone.

## 6.4 The bound: `BOUND_S` = 205.663 + 1/14.0 = 205.734 s

> **`BOUND_S` = the maximum QUALIFYING MERGED duration plus one tick interval
> = 205.663 + 1/14.0 = 205.73442857142857… → 205.734 s at 3 dp**, the
> precision the other constants in the file use. **The rounding goes DOWN,
> which is what keeps the inequality strict**, and that was checked rather than
> assumed. **Margin = `BOUND_S` − M = 0.071 s.** (Relayed from the record §D.)

**The maximum is episode 5** — old outages #6+#7, `$.since`
`2026-09-14T05:23:10.690Z`, close `05:26:36.353Z`, **205.663 s**, a fresh close
with the salt moving `6aa6d20f` → `6aa7858c` and the one restart row in its
span `requested: false`, blocked by `PERCEPTION_ALLOW_APP_RESTART='0'`, no
POST. The nine qualifying merged durations in the population are **30.179,
36.293, 36.409, 40.835, 48.543, 48.787, 107.173, 108.604, 205.663 s** (the ten
that qualify, less episode 1, which 6.3 puts out of the population).

**THE MARGIN AS A FRACTION, BOTH READINGS, because the record gives two and
they answer different questions:** against the 205.734 s bound the margin is
**0.071 s = 0.03451 %** of the bound; against the 268.018 s bound that episode
1's inclusion would have produced, the same 0.071 s is **0.02649 %**. The first
is the figure for the constant in the tree. (Record §D, both rows.)

**THE THREE THRESHOLDS: 205.734 / 415.734 / 565.734 s, and not one of them is
a literal.** Each is built from `BOUND_S` and the hand tool's own summed
ceilings, verified at source in `camera_recovery.py` (blob `6517987c`):
`RUNG1_BUDGET_S = STOP_CEILING_S + START_CEILING_S + CAMERA_CEILING_S = 60 +
90 + 60 = 210.0`; `RUNG2_BUDGET_S = DAEMON_CEILING_S + CAMERA_CEILING_S = 90 +
60 = 150.0`; `RUNG1_AFTER_S = BOUND_S`, `RUNG2_AFTER_S = BOUND_S +
RUNG1_BUDGET_S`, `RUNG3_AFTER_S = BOUND_S + RUNG1_BUDGET_S + RUNG2_BUDGET_S`
(`:255-257`), read off one table at `:266-270`.

| threshold | under 108.604 (part 1.7) | under 205.734 (here) |
|---|---:|---:|
| rung 1 fires above | 108.604 | **205.734** |
| rung 2 fires above | 318.604 | **415.734** |
| rung 3 fires above | 468.604 | **565.734** |

**THE TICK, STATED HONESTLY, BOTH HALVES.** The interval in the arithmetic is
the **declared** one: `Config.period_s` is `1.0 / pull_hz`
(`ingest_head.py:405-406`) and `tick()` calls the ladder once per tick
(`perception/src/perception/tick.py:1388`, blob
`5f9c49a3842dd5853d1ae13fdc7740e4886c30d6`, `recovery_row =
self.recovery.consider(health, result)`), so **1/`pull_hz` is the cadence at
which the comparison SAMPLES `fault_s`** — the granularity at which a
threshold crossing can be observed at all. The live `pull_hz` is **14.0**, read
from the writer's own rows: **50,224 `tick_summary` rows carry it since
`2026-09-16T06:06:12.650Z`** (8.0 before `2026-09-16T04:26`, 15.0 for 100 rows
between), against this module's default of 15.0. **1/14.0 =
0.0714285714285714… s.**

**AND THE MEASURED ACTUAL TICK PERIOD IS 0.088 s, so the margin is SHORTER
than one real tick.** Over **1,279** healthy-camera `tick_summary` windows in
the 24 h to 2026-10-25 the loop ran at min **9.4731 Hz**, mean **11.3695 Hz**,
max **12.0933 Hz** — **never 14** — i.e. 0.0827 to 0.1056 s, mean **0.08796 s**.
The eleven stages plus the fetch cost more than the slot. **The two readings
answer different questions and are not reconciled**: 1/14.0 is the cadence the
code declares and the one a constant can be built from; 0.088 s is what the
loop actually does. A third cadence exists and is neither: `fault_s` is STAMPED
INTO A ROW every **`FAULT_REPORT_EVERY_S = 10.0`** s (`ingest_head.py:206`;
measured, 26,507 within-outage inter-row gaps run min 0.003, mean 10.397, max
20.144 s), and if the margin had been read as that cadence the bound would be
215.663 s.

**NO PHYSICAL SAFETY MARGIN IS INTENDED.** The 15:37Z amendment, verbatim:

> "The margin in clause (2) is for a well-defined strict comparison only, one
> interval of the cadence at the writer that stamps `fault_s`, named beside the
> bound; no physical safety margin is intended, since a false rung-0/rung-1
> boundary costs one way-back call on a camera about to heal."

That is the whole reason it exists, and the record's §G.1 is why it was needed:
**108.604 as an IEEE double is `0x405b26a7ef9db22d` and episode 12's duration
is the same double, bit for bit**, so "the maximum is rung 0" rested on
`_next_rung`'s `<=` and on a float equality holding. Under 205.734 the count of
merged durations bit-identical to the bound is **0 of 39**, with the old
collision re-shown in the same expression as the working control.

**THE FLOAT FACTS, MEASURED IN THE BUILD AND NOT SMOOTHED HERE** (relayed from
commit `7d3fb763`'s message and the arm's own comment at
`tests/rules/test_perception_camera_recovery.py:462-496`, blob
`13dd62c6743518078095337b1d5c444f2b5b16e9`): **`BOUND_S + RUNG1_BUDGET_S` is
`415.73400000000004`, not 415.734**, and **`RUNG2_AFTER_S - RUNG1_AFTER_S` is
`210.00000000000003`, not 210.0.** The three thresholds above are DECIMAL
figures, not the doubles the code holds. The arms are written to that: the
derivation is asserted **exactly** (`RUNG2_AFTER_S == BOUND_S +
cr.RUNG1_BUDGET_S`) and the 3-dp figure **approximately**
(`== pytest.approx(415.734)`), with `BOUND_S == 205.734` exact because it is a
3-dp literal and nothing else.

**The strictness itself is unchanged code and that is deliberate**:
`camera_recovery.py:948` is `if fault_s <= RUNG_AFTER_S[rung]: return None` and
`:953` is `fault_s > RUNG_AFTER_S[RUNG_GIVE_UP]` — complements, so firing needs
an age STRICTLY past the threshold at all three rungs and **the boundary value
itself is rung 0**. Commit `7d3fb763`'s message records that departure from a
literal reading of the ruling and its two reasons.

## 6.5 The re-projected census: 25 / 1 / 0 / 13 over 39

> **Of the 39 MERGED camera episodes in this store, 25 of 39 reach no rung at
> all, 1 of 39 reaches rung 1, 0 of 39 reach rung 2 and 13 of 39 reach rung 3;
> 25 + 1 + 0 + 13 = 39** (relayed from the merged-bound record, `BOUND_S`
> 205.734, thresholds 205.734 / 415.734 / 565.734, compared as exact decimals
> parsed from the 3-dp strings and never as doubles; the 16:12Z amendment
> states the same counts: "census over 39 of 25/1/0/13").

**Like for like, the SAME merged population under the 108.604 s bound is 21 /
5 / 0 / 13 over 39.** That is the only honest comparison with part 1.7's
numbers; `29 / 5 / 0 / 13` is over the unmerged 47 and has a different
denominator (6.1).

**WHAT THIS CENSUS DOES NOT CLAIM, and no sentence here may be read as
claiming it.** It counts **which rung the ladder's arithmetic selects** for
each episode replayed exactly as it ran, under the pessimistic assumption that
nothing the ladder does changes the outcome. **It does not count episodes the
ladder would have recovered, and no figure in this file does.** The only
evidence that will exist about whether a rung fixes anything is the first live
firing, which is OWED (part 4.5, with the read specified).

**AND 26 OF THE 39 DURATIONS ARE LOWER BOUNDS.** Only 13 of 39 episodes end on
a genuine fresh close and have an exact duration — the same 13 the freshness
rule puts in REAL; the other 26 end on a non-fresh close or a censored span,
are marked as lower bounds in the record's episode table, and **can only move
UP a rung.** So **the rung-0 count 25 is an upper bound and the rung-3 count 13
is a lower one.**

**RUNG 1 IS REACHED BY EXACTLY 1 OF 39 EPISODES**, and that is worth saying
rather than burying in a row: the gentlest actuator in the ladder — the app way
back, the one that needs no root and touches nothing but the Pi's own app — is
**almost unexercised by the whole record**. Every other episode that offers any
rung at all goes to rung 3. That is a statement about thresholds and clocks and
not about cameras, and it is part of why the first live firing carries the
weight part 4.5 gives it.

**THE GATES, RE-PROJECTED — AND THE PROJECTION'S OWN BOUND IS STATED, BECAUSE
IT IS NOT 205.734.** The record's gate table was computed at `BOUND_S`
**268.018** (episode 1 in the population, which the 16:12Z ruling then
excluded), and the record re-projects only the rung reclassification at
205.734, not this table. It is relayed with that label and **not re-derived
here**:

| gate | constant [`camera_recovery.py`, blob `6517987c`] | projected worst case over the 39 merged episodes, at `BOUND_S` 268.018 | refuses? |
|---|---|---|---|
| floor between actuations | `MIN_ATTEMPT_GAP_S` **113.002** [`:312`] | minimum gap between consecutive projected actuations **210.000 s** | **No.** 210.000 > 113.002 |
| rolling-hour ceiling | `ATTEMPTS_PER_HOUR` **4** [`:334`] | maximum actuations in any rolling hour **2**, window opening `2026-09-13T11:25:37.092Z` | **No.** 2 < 4 |
| cooldown after a give-up | `COOLDOWN_S = HOUR_S` **3600.0** [`:343`, `:287`] | **13** cooldowns armed; **0** projected actuations fall inside any of them | **No.** |
| second-actuator interlock | `INTERLOCK_LOOKBACK_S = RUNG1_BUDGET_S` **210.0** [`:351`, `:219`] | relayed by the record from the step-5 census and not re-derived there either: 14 `writer='brain.body.camera_heal'` rows all-time, all `healing=0`, 0 qualifying | **No.** |

> **TOTAL projected suppressions of an actuating rung: 0, out of 26 projected
> actuations over the 39 merged episodes, at `BOUND_S` 268.018.** The
> actuation count is **bound-dependent**: it was 0 out of 31 over the unmerged
> 47, and 26 = 13 rung-1 plus 13 rung-2 firings over the 13 episodes that
> offer any rung at that bound. **At 205.734 one further episode reaches rung
> 1 (6.5's `1 of 39`), so the 26 is not the count at the bound in the tree and
> is not published as one; the record does not give that count and this writer
> does not compute it.** What the gates refuse is zero at both bounds the
> record projects.

## 6.6 The cost, in the terms a person recognises

The 16:12Z amendment's clause (4), verbatim:

> "(4) Results state the trade in Ryan's terms: first attempt at 3 min 25.7 s
> instead of 1 min 48.6 s, give-up at 9 min 25.7 s instead of 7 min 48.6 s,
> 97.130 s longer blind on each of the 13 stalls that reach the give-up; he can
> move it."

So, stated:

> **The robot now waits 3 min 25.7 s (205.734 s) instead of 1 min 48.6 s
> (108.604 s) before it first tries to fix its own camera, and 9 min 25.7 s
> (565.734 s) instead of 7 min 48.6 s (468.604 s) before it gives up and says
> it needs a person. On the 13 of 39 merged episodes in the record that reach
> the give-up, that is 97.130 s longer blind, every time.**

**97.130 s IS A SINGLE VALUE WITH MULTIPLICITY 13, NOT A SPREAD.** The rung-3
threshold is `BOUND_S + 360` for every episode and **no episode's duration
falls between the two rung-3 thresholds** (468.604 and 565.734 s), so the same
13 episodes reach the give-up under both bounds, the two sets are identical,
and the delay grows by exactly the same amount for each: `{97.130 s: 13}`.
Measured, not assumed (relayed from the record §F). The same 97.130 s is also
the delay before the FIRST attempt, since `RUNG1_AFTER_S = BOUND_S`.

**What it buys, measured:** five merged episodes move from rung 1 to rung 0
under the larger bound the record projected in full — 267.947, 205.663,
169.929, 136.229 and 180.215 s — of which three are episodes whose camera came
back on a fresh frame with no evidenced intervention, so the 108.604 s bound
would have restarted an app that was about to serve frames again. **The
pre-change RED in 6.7 is that error happening, not an argument that it could.**

**THE RULING SAYS THIS IS RYAN'S TO MOVE, and it was put to him.** The 15:35Z
amendment: "the extra blindness on a stall (about 97 s on the 13 that reach
rung 3) is stated plainly in results and to Ryan, who can move it." It is
stated here, and it was stated to him in the same terms; **the figure is a
protection floor and he can lower it at the cost of restarting one of the
qualifying self-heals in 6.2's table**, each of which is listed there with its
duration.

## 6.7 What the old bound's prose had leaked, and the arm that was deleted

**FIVE PLACES IN `camera_recovery.py` CARRIED 108.604-ERA FIGURES AND THREE OF
THEM SHIPPED ON LIVE ROWS OR IN LIVE LOG LINES.** Read here from
`git show 7d3fb763 -- perception/src/perception/camera_recovery.py`, the removed
lines quoted as they stood:

| where | what it said | what it says now |
|---|---|---|
| `BOUND_RULE` — **the sentence every `camera_recovery` row carries**, written onto the row at `:1501` as `"bound_rule"` | `"the bound is the MAXIMUM time-to-close over the 11 outages that closed on a genuinely fresh frame with no evidenced human intervention, so that 11 of 11 self-healed outages are not restarted"` | figure-free, and it names the MERGED subject: "over the MERGED episodes … plus one tick interval, so that every qualifying self-heal in the record is strictly below it" (`:198-203`) |
| the bound's own comment block | the 11 self-heal durations, the band `[29.416, 108.604]`, and `0 of 11` | the arithmetic of the bound and **no census**, with a pointer to this file (15:37Z) |
| the thresholds comment | `108.604, 318.604, 468.604 s` and a `28/6/0/13` projection | the SHAPE only: `BOUND_S`, `BOUND_S + 210`, `BOUND_S + 360` |
| `_next_rung`'s docstring — the three thresholds as numbers | `increasing (108.604 < 318.604 < 468.604, …)` | symbolic: `` `BOUND_S` < `BOUND_S + 210` < `BOUND_S + 360` `` (`:927`) |
| `_step_stop`'s docstring — **the phase that posts the live stop** | `"the bound exists so that 11 of 11 self-healed outages are not restarted"` | "the bound exists so that no qualifying self-heal in the record is restarted" (`:1218`) |

**ONE ARM WAS DELETED, NOT FIXED**, and the reason is that every clause in it
was false under the merged subject:
`test_the_bound_is_the_census_maximum_and_the_rule_sentence_travels_with_it`
asserted `BOUND_S == max(self_heals)` over the 11-outage population and
`"11 of 11" in BOUND_RULE`. **A bound EQUAL to its maximum is the defect 6.4
removes**, so that arm pinned the thing being fixed. Its purpose is carried by
`test_the_bound_is_strictly_above_the_census_maximum_and_the_rule_sentence_travels`
(`:383`), which asserts the inequality **strictly** over the nine qualifying
merged durations with the maximum as a named constant
(`MAX_QUALIFYING_MERGED_S = 205.663`, `:366`), so a future re-derivation cannot
set them equal without reddening. **Five further arms were silent passengers of
the old constant**: three drove a literal number of seconds "to get past rung
1's threshold" and now drive off the outage's own age, and two asserted
`BOUND_S + 210.0 == 415.734`, which is false of the double (6.4).

**THE PRE-CHANGE RED IS THE FINDING, and it is quoted verbatim** from the build
agent's own capture
(`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/275-bound-build/red-before.txt`,
the two new arms run against the pre-change module, blob `ba489d79`):

```
E   AssertionError: the ladder acted at or below the bound: attempts 1, rows 0
    assert (1 == 0)
------------------------------ Captured log call -------------------------------
WARNING  perception.camera_recovery:camera_recovery.py:1158 camera recovery: rung 1,
POST http://127.0.0.1:34543/api/apps/stop-current-app -> 200 (camera error for 109 s)
```

**That line is the 108.604 s bound restarting the app on a camera that healed
on its own at 109 s** — episode 12, the row that set it. Two honest notes on
the quotation: the address is the **loopback `FakeRobot`** the arm drives, not
the Pi, and `camera_recovery.py:1158` is the log call's line in the PRE-change
blob (it is `:1238` in the blob now in the tree). The other arm red at
`assert 108.604 > 205.663`. Post-change, both pass (`green-after.txt`, 2 passed,
28 deselected) — **hand-run by the build agent, which is not a gate and is not
quoted as one.**

## 6.8 Two corrections to earlier figures of ours, stated as corrections

**(1) THE SURVIVING UNDER-FLOOR GAP IS 69.430 s AND IT IS NOT THE PAIR THE
COMMENT USED TO BLAME.** `MIN_ATTEMPT_GAP_S`'s comment used to name three gaps
under the floor — 69.43, 76.491 and 107.283 s. Over the **39 merged** episode
starts **only one** is under it: **69.430 s, episode 17 → episode 18 (old #21 →
#22)**, a pair whose predecessor DID close on a fresh frame and therefore
correctly does not merge. 76.491 s was #8 → #9 and 107.283 s was #44 → #45, and
**both are now INSIDE merged episodes and are not gaps between starts at all.**
**The #15/#16 pair is NOT the under-floor gap**: its gap is **113.002 s**, which
is the floor's own value and not under it — that pair is split by a perception
restart (`tick_started 2026-09-15T03:22:22.523Z`) and a new process's
`_fault_since` is `None`, so merging cannot join it, which is why
`MIN_ATTEMPT_GAP_S`'s VALUE survives the merge unchanged. (Relayed from the
record §E.2; the comment in the tree now says one gap, not three, at `:297-311`.)

**(2) A BLOB HASH IN A CITATION OF OURS IS STALE, and it is the ruling's
citation and not the record's.** The `tests/conftest.py` outbound-socket
guard's clause is cited with blob **`39c1a68a`** — in the brief's own 2026-10-25
11:04Z amendment at `origin/main`, which reads "`tests/conftest.py`'s
outbound-socket guard says in its own text (`:377-378`, blob 39c1a68a)". **The
live blob in this worktree is `f67a4a8ce885fd12f2442e196f92a481cf29e074`**
(`git hash-object tests/conftest.py`, read here), so the cited hash is the stale
one. The clause's TEXT is not disputed and nothing in 275's code or arms depends
on the hash; the correction is recorded because a published `file:line` travels
with its blob or is re-resolved, and this one was neither. **The merged-bound
record does not cite `tests/conftest.py` at all** — a grep of its whole
directory for `conftest` and for `39c1a68a` returns nothing — so the brief that
ordered this part has the citation in the wrong document, and that is recorded
with it.

## 6.9 The measuring agent's own two faults, recorded

Both were caught and corrected **before** any figure in this part was produced,
and both are in the record's own §I:

1. **THE `ts` STRING-COMPARE TRAP, hit.** The lead-in window was first built as
   `datetime('<iso>','-300 seconds')||'Z'`, which yields a **space**-separated
   stamp; a space sorts before `T`, so the lower bound silently became the start
   of the day and **a 6-row window returned 214 turns across the whole day.**
   Caught because `in_span = 0` and `in_span_minus_300 = 214` cannot both be
   true of the same subject. Every figure in 6.2's turns row is from the
   corrected query, which builds a `T…Z` string in Python, and a positive
   control was added to it.
2. **THE FIRST MERGE RULE RETURNED 40 EPISODES**, by treating **every** censored
   predecessor as a process boundary — right seven times and wrong once. #44's
   close row exists and was lost to the measured 170.016 s degradation window
   (6.1), so the correct count is **39**. What found it was the near-miss list:
   #44 → #45 was the only blocked pair whose ONLY block was that rule.

## 6.10 What part 6 does not close, and the citations it publishes

**STILL OWED, and none of it is closed by this part:**

- **THE CODE'S POINTER IS ONE WORD SHORT.** `camera_recovery.py`'s comments
  send the reader to "`docs/results/275-the-boxes-fix-the-camera-themselves.md`,
  part 1 (the census and the bound)" at **`:182-183`** and **`:249-250`**.
  Part 1 derives 108.604 over 47; the derivation of the constant in the tree is
  **part 6**. This part is prose and changes no code, so **the pointer still
  names part 1** and the two comment sites are recorded here by line for
  whoever amends them.
- **The gate projection at the bound in the tree** (6.5): the record projects
  the gates at 268.018 and gives only the rung reclassification at 205.734.
- **The first live firing** (part 4.5), which is the only thing that will say
  whether a rung fixes a camera, and which rung 1's `1 of 39` makes more
  important rather than less.
- **Whether `pull_hz` will still be 14.0**: it comes from the environment with
  a code default of 15.0, so the margin is built from today's config. At 15.0
  the margin is 0.067 s. **Its size changes with `pull_hz`; its sign does not.**
- **`OUTCOME_REFUSED_SECOND_ACTUATOR_BLIND`** is a property of the deployed
  wiring at firing time and is not projectable from rows — unmeasured, and
  named as unmeasured.
- **One surviving census in a comment, noted and not touched:**
  `ATTEMPTS_PER_HOUR`'s comment at `:314-333` derives its 4 from "the census's
  per-outage rung table over the 47 outages", a 108.604-era population. Its
  VALUE is unaffected — the worst hour is 2 under the merged projection too
  (6.5) — so this is a population label and not a wrong figure, recorded
  because 6.7 is a list of exactly this kind of leak.

**NO TEST SUITE WAS RUN FOR THIS PART.** No pytest, no `make test`, no
`-m replay`, no `four_gates.sh`, no `window_receipt.sh`, no receipt. The one
gate run here is **`make lint`** in this worktree after the last edit and before
the commit, for the reason part 5.12 gives: since task 179 every results file
numbered 176+ is an input to it. Its three commands' outcomes and
`tools/record_check.py`'s summary line are reported with this commit.

**EVERY `file:line` THIS PART PUBLISHES, with the blob it was resolved against
in this worktree after the last edit to any file cited:**

| path | blob | lines cited here |
|---|---|---|
| `perception/src/perception/camera_recovery.py` | `6517987c952cca1ea46a778f7add301ee1517ca8` | `:182-183`, `:187`, `:198-203`, `:219`, `:249-250`, `:255-257`, `:266-270`, `:287`, `:297-311`, `:312`, `:314-333`, `:334`, `:343`, `:351`, `:927`, `:948`, `:953`, `:1218`, `:1238`, `:1501` |
| `perception/src/perception/ingest_head.py` | `f8d9b8ade5a82d2407a88c261ead2879ccc8275b` | `:206`, `:210`, `:405-406`, `:1399-1403`, `:1445`, `:1472-1478`, `:1499`, `:1522`, `:1526` |
| `perception/src/perception/tick.py` | `5f9c49a3842dd5853d1ae13fdc7740e4886c30d6` | `:1388` |
| `tests/rules/test_perception_camera_recovery.py` | `13dd62c6743518078095337b1d5c444f2b5b16e9` | `:366`, `:383`, `:462-496` |
| `tests/conftest.py` | `f67a4a8ce885fd12f2442e196f92a481cf29e074` | the brief's `:377-378` citation, corrected in 6.8 |
| `tools/camera_wayback.sh` | `92bea8a903a675149498fb80d4db5e8075957906` | first committed `2026-10-24T18:26:15Z`, commit `a929547d` |

**THE THREE LINE NUMBERS THAT ARE WRONG IN THE BRIEF'S PARAPHRASE and are not
reproduced here:** `:1470`, `:1502` and `:1524` for the anchoring rule. The
file says **`:1445`, `:1499`, `:1522`**, re-resolved above; the TEXT at each is
what the brief said it was. One more of the same kind: `RUNG_AFTER_S` is at
**`:266-270`** of `camera_recovery.py`, not `:208` — `:208` of that file is a
BLANK line inside the rung-budget heading block, and `:208` of `ingest_head.py`
is `FAULT_REPORT_EVERY_S = 10.0`.

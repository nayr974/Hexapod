# Results 201: the restless need ramps whatever the hour, and no damper replaces the zero (gx10-1)

Brief: `docs/tasks/201-the-restless-need-is-damped-not-zeroed.md` (the planning
session, 2026-10-16, amended 09:28Z from this box's census).
Box: gx10-1 (builds, receipts, pushes and publishes).
Author: gx10-1, 2026-10-16.

**Serves `docs/architecture/personality.md` sections 5.2 and 4.1** (a need is a
quantity and never a switch; the inner life reads a real need). **Both rows'
notes moved in this landing**, and section 14's `Dated` line already reads
`2026-10-16` from 202's push, so it is not re-dated again.

Ruled by Ryan, RYAN-DECISIONS 83, verbatim: *"No hard counters or timers, only
triggers and pressure up or down on needs."*

**PROVENANCE.** Every figure below is **measured on this box** unless it is
marked otherwise: *(relayed)* for a figure taken from the brief or from
gx10-2's message and not re-run here, *(gx10-2)* for theirs, and *(re-read
12:0xZ)* for the store figures re-read read-only while this file was written,
which are a second reading of the same subject at a later instant and not the
original measurement. No transcript text, no agenda subject or ident, no
`state` key listing and no coordinates appear here; counts and distributions
only.

## 1. The headline: the need became real at 11:46Z, on an input that had not moved

`mind.drives`' `levels.restless` read **0.0** at `updated_at`
**2026-10-16T11:31:42.003Z**, the last `drives_tick` under the old code, and
**1.0** at **11:46:02.799Z**, the first tick after the restart (the cadence is
600 s) — on a `last_engaged_at` of **1792137410.4634924 that did not change
between the two reads**. 219.8 minutes of disengagement; `quiet_hours(now)`
True at both instants.

**That is the whole task in one pair of rows: the same input, an hour apart,
returning 0.0 and then 1.0.** The 0.0 was not a measurement of a settled
robot. It was the function refusing to answer.

Computed from the live tree at 11:36Z, immediately after the fast-forward:

    restless_level(1792137410.4634924, now)   1.0000
    quiet_hours(now)                          True
    mull value = restless x VALUE_PER_RESTLESS (16.0) = 16.00
    gate floor (RUNG_COST[6], 202)            11.0

So the want is **affordable with no accrued pressure at all** — 16.00 against
11.0 — which is 202's arithmetic reached for the first time by a real need
rather than by a fixture.

**A DURABLE CORROBORATION, FROM A TABLE THAT KEEPS HISTORY** *(re-read
12:01Z)*. `state` keeps one version, so the 11:31:42.003Z and 11:46:02.799Z
readings above cannot be fetched back once the row is rewritten — they are
this box's reads at those instants and nothing else will ever hold them. The
mood rows DO keep a series (the 5.2 row's own instrument, 192 step 0a), and
`$.drives.restless` on them reads:

    2026-10-16T11:06:41.847Z   0.0
    2026-10-16T11:21:41.874Z   0.0
    2026-10-16T11:51:02.677Z   1.0

The 11:36Z sample is absent because the restart landed at 11:36:01.560Z and
took that tick with it. So the step is bracketed in a durable table to
`(11:21:41.874Z, 11:51:02.677Z]`, which contains the restart, and the
peak `restless` the 4.1 and 5.2 rows have been quoting for two days —
**0.2058 against a floor** — is finished as a figure: the level reached
**1.0** forty-five minutes later.

## 2. The reader census, with each reader's night behaviour after the change

**THE COUNT IS THE BRIEF'S AND IS NOT RE-RUN HERE** *(relayed)*: 28 production
reader sites in 14 files, one call chain `restless_level` -> `levels` ->
`tick` -> `state.mind.drives` every 600 s, zero readers in `perception/` or
`body/`. What this file adds is the **per-reader night behaviour** the brief
asked for, and a **re-anchoring of every citation**, because 202 landed
between the census and this publish and moved most of them.

**AND A POOL IS NOT THE POPULATION.** A word-level `/usr/bin/grep` for
`restless` over tracked production `.py` (excluding `tests/`, `bench/`,
`tools/`) matches **72 lines in 12 files** at this publish. That is a POOL:
it counts docstrings, comments and constant definitions. It is stated here
only so no later reader mistakes it for the 28-site population, which is an
AST census over call sites.

| reader | night behaviour after 201 | verdict |
|---|---|---|
| the quiet trigger (`brain/src/brain/mind_loop/inner_life.py`) | **cannot fire at all** — see the correction below | no action |
| the explore cadence (`brain/src/brain/social/moment.py`) | band goes (40, 100) s -> (6.4, 16) s in an empty room while dozing; rest depth stretches it, full sleep stops it | ACCEPTED as the design |
| becoming's chronic floor (`mind/src/mind/becoming.py:780`, `CHRONIC_FLOOR` 0.45 `:161`) | structurally unreachable before tonight (0.2058 x 15/24 = 0.129); reachable on any quiet day after | ACCEPTED |
| the route gate (`brain/src/brain/mind_loop/route_effects.py:275` -> `mind/src/mind/gate.py:259-273`) | already scales a positive gain to 0.0 in quiet hours | nothing to do |
| `brief.py:318-331`'s WANTING line | starts naming the need at night | no gate, no action |
| `self_block.py:236-255`'s Needs line | starts naming the need at night | no gate, no action |

### 2a. A BRIEF CLAUSE CORRECTED: the quiet trigger was not removed, its DOORS were

The brief's census says the quiet trigger is *"REMOVED by 202 before this is
live, so it never fires at night"*. Read at the writer, that is **right about
the consequence and wrong about the mechanism**, and the mechanism is the part
a later reader needs.

`TRIGGER_QUIET` is **still in `TRIGGERS`** (`inner_life.py:150`) and
`quiet_trigger()` still exists (`:446-449`). What 202 removed is the
**branch** and its two terms: `choose_trigger` has no quiet arm at all now
(`:427-433`, a dated comment where the branch was), `QUIET_FLOOR` and
`QUIET_MIN_GAP_S` are gone as gate terms, and `Readings.restless` survives
only to label the pass (`:311-315`, which says so in as many words). The
trigger is reached one way only: `InnerLife.mull` falls back to it at
`:1044` **after the gate has already afforded the pass**.

So the trigger is no longer something that can FIRE; it is the name a pass
takes when no event is armed. The brief's "it never fires at night" holds —
it never fires at any hour, because firing is not a thing it does any more.
Recorded this way because "removed" would send the next reader looking for a
deletion that is not in the diff.

### 2b. Every brief citation in the census, re-anchored at merge time

202's `inner_life.py` (-398/+... ) and `moment.py` (+42) moved most of these.
Re-read in the live tree at this publish:

| brief's citation | where it is now |
|---|---|
| `inner_life.py:379-387` (the quiet trigger) | `:427-433`, the comment where the branch was; the fallback is `:1044` |
| `inner_life.py:165` (floor), `:166` (gap) | gone as terms; `:165-166` is now the comment saying the door went and the reading stayed |
| `moment.py:1119-1139` | still `_restless_level`, now with 202's `default` parameter; its callers are `:1283` (the explore tick), `:1547`/`:1557` (the view) and `:2327` (the mull) |
| `moment.py:1294-1296` | the explore call is `:334` (`Explore(period_s=explore_period_s(...))`) and the dwell re-arm `:1290` |
| `moment.py` `explore_period_s` `:374-423` | **unmoved**, `:374-423` exactly |
| `render`'s sleep stop `:313` | `:317-318`, `if openness == rows.OPENNESS_RESTING or rest_factor <= 0.0: return None` |
| `becoming.py:772-782` | `mind/src/mind/becoming.py:780` — and the brief gave no path; it is **`mind/`, not `brain/src/brain/mind_loop/`**, where a reader would look first |
| `route_effects.py:270-276` | `:275` (`need_levels=ctx.need_levels or {}`) |
| `gate.clamp_gains` `:259-275` | `mind/src/mind/gate.py:259-273` |
| `self_block.py:235-256` | `:236-255` |
| `brief.py:318-331` | **unmoved** |

A citation that was right when written and moved by somebody else's commit is
only catchable by a re-read at MERGE time. Eleven citations, four of them
moved, one of them to a different package.

## 3. THE SECOND QUESTION IS ABSENT WITH A MECHANISM, NOT A ZERO

**Whether `resting` refuses the mull cannot be read tonight.** This is its own
section because the figure that looks like the answer is a zero, and the zero
is produced three doors before the gate.

What is measured:

| | reading |
|---|---|
| `rest.resting` | **True**, depth **1.0**, `rest_factor` **0.0** |
| `/health.social` `notified` | 190 -> 200 -> 213 -> 249 |
| `/health.social` `ticks` | 190 -> 200 -> 213 -> 249, **in exact lockstep** |
| `/health.social` `skipped` | 8,906 -> 10,037 |
| `drained` | `{}` throughout |
| `decided`, `queued`, `held`, `performed` | 0, 0, 0, 0 throughout |
| `enabled`, `error`, `detached` | True, None, False |
| `BRAIN_SOCIAL_MOMENT` | 1 (one name from the live child's environ) |
| `social.initiate` rows since the restart | **0** |
| `social.scene` `updated_at` | 11:52:47.804Z -> 11:53:01.024Z, 13.2 s apart, **measured twice** |

### 3a. The mechanism, verified at the writer

`brain/src/brain/social/moment.py:1979`, inside `_initiate` and **before the
drain**:

    if speaking or self._moment.asleep():
        return []

With `asleep()` True the tick declines before any work. Three consequences,
each of which is one of the readings above:

1. `_drain` never runs — **which is why `drained={}` is the fingerprint and
   not merely an empty result.** `_drain` writes a key per origin even when
   that origin produces nothing, so a drain that ran would leave keys at zero.
   An empty dict says it did not run.
2. The `self._append(initiate_row(...))` at `:2074` sits **below** that
   return, so **no row is written**. The 0 above is not a gate refusing; it is
   a writer never reached.
3. `notified` and `ticks` moving in exact lockstep with `decided` flat at 0 is
   the same fact from the other side: every notification became a tick and no
   tick reached a decision.

The comment at `:1975-1978` names all three resting doors and cites task 171
step 2 (`asleep()`, not `rest_factor() <= 0.0`, at each of them). This is the
**cheapest** of the three doors — it stops the candidate drain, which is three
store reads.

**THIS IS 81's "not while sleeping" BEING HONOURED, AND IT IS NOT A DEFECT.**
The scene is still being written in an empty room — the 13.2 s stamp movement
proves the loop is alive and doing its job — and the mull is declined above it.

### 3b. A second, independent corroboration *(re-read 12:01Z)*

`mind.inner_life` ledger rows, by minute:

    11:25:42.997Z ... 11:35:43.184Z    11 rows, one per minute (the old 60 s poll)
    11:36:02.609Z (brain_started)
    11:36Z -> 12:01Z                    0 rows in 25 minutes

Under the pre-restart code the faculty polled, chose, gated and wrote a row
every minute. Under 202 it arms and writes nothing; the row would come from
the occasion, and the occasion declines at `:1979`. **305 `mind.inner_life`
rows all-time, 0 since the restart** — the ABSENT is now visible from two
unrelated writers, which is the difference between an absence with a mechanism
and a zero.

## 4. The night sampler: 201 going live, captured at 1/min

`nightread201`, a transient `--user` unit **in its own cgroup** (asserted
against the shell's, not assumed), ceiling 19,800 s to about 08:24 Vancouver,
writing `/home/ryan/bench-archive/201-nightread/night-20261016.tsv` —
**outside the repo**, so no receipt sees it and no gate is dirtied by it. One
sample per minute. Columns: `seq utc vancouver_hm quiet_hours resting depth
factor asleep_n last_engaged_at mins_since restless_live ramp_counterfactual
read`. `rest`, `depth`, `factor` and `asleep_n` come from the running brain's
own `/health`, not from a default; `last_engaged_at` from the store read-only.

**A READ_FAILED COLUMN, SO A FAILED READ CANNOT READ AS AN EMPTY ONE.** Every
field that fails is written `READ_FAILED:<kind>` and the row's last column goes
`FAILED`; a missing key is `KEY_ABSENT`; no anchor is `ABSENT:no_anchor`. A
watcher's sample must fail loudly, and this one has four distinct ways to say
so instead of a blank.

**AND IT RECORDS THE RAW RAMP VALUE, NOT A VERDICT ABOUT A THRESHOLD** — which
is why its samples survived the crossing moving under them, from `QUIET_FLOOR`
0.6 (156.0 min) to 202's `11.0 / VALUE_PER_RESTLESS` = **0.6875** (167.8 min),
with nothing re-run.

### 4a. The figures, read at 12:01:34Z with the unit still running

| | |
|---|---|
| samples | **125**, `seq` contiguous 1..125 with no gap |
| span | 2026-10-16T09:54:49Z -> 11:58:58Z (**02:54 -> 04:58** Vancouver) |
| `read` | **OK 125, FAILED 0** |
| `quiet_hours` | True, **125 of 125** |
| `resting` | True, **125 of 125** |
| `depth` / `factor` | 1.0 / 0.0, 125 of 125 |
| `last_engaged_at` | **one distinct value across all 125 samples** |

### 4b. `restless_live` before and after — and it is TWO transitions, not one

| seq | utc | van | mins_since | `restless_live` | `ramp_counterfactual` | `asleep_n` |
|---|---|---|---|---|---|---|
| 1 | 09:54:49Z | 02:54 | 118.0 | 0.0000 | 0.3184 | 4,577 |
| 50 | 10:43:52Z | 03:43 | 167.0 | 0.0000 | 0.6817 | 76,732 |
| 93 | 11:26:55Z | 04:26 | 210.1 | 0.0000 | **1.0000** | 140,003 |
| 101 | 11:34:56Z | 04:34 | 218.1 | 0.0000 | 1.0000 | 151,761 |
| **102** | **11:35:56Z** | 04:35 | 219.1 | **1.0000** | 1.0000 | 153,241 |
| **103** | **11:36:56Z** | 04:36 | 220.1 | 1.0000 | 1.0000 | **1,310** |
| 125 | 11:58:58Z | 04:58 | 242.1 | 1.0000 | 1.0000 | 33,705 |

`restless_live` is **0.0000 for seq 1 through 101 and 1.0000 from seq 102
onward** — one step, no intermediate value, which is what a function going
from a hard zero to a saturated ramp looks like when it has been starved for
219 minutes.

**THE TWO TRANSITIONS ARE A MINUTE APART AND THEY ARE DIFFERENT EVENTS, and
this file will not collapse them.** `sample.py` computes `restless_live` by
**importing `mind.drives` into its own process**, so it answers for whatever
code is on the live tree's path:

- **seq 102, 11:35:56Z** — `restless_live` 0 -> 1. This is the **live tree's
  code** changing: the fast-forward `301ced09 -> 099f3b1e` landed inside
  `(11:34:56Z, 11:35:56Z]`, which is before the restart.
- **seq 103, 11:36:56Z** — `asleep_n` 153,241 -> 1,310. This is the **process**:
  the gaze counter reset by the restart at 11:36:01.560Z.
- **11:46:02.799Z** — the first `drives_tick` **row** carrying 1.0 (§1),
  ten minutes later on the 600 s cadence.

So "201 went live" is three stamps, not one: the code at 11:35:5xZ, the
process at 11:36:01.560Z, the row at 11:46:02.799Z. The sampler holds the
first two directly and they are a minute apart, so a reader who takes the
sampler's step for the restart is off by one event.

**AND THE COUNTERFACTUAL COLUMN PAID FOR ITSELF.** `ramp_counterfactual`
first reads 1.0000 at **seq 93, 11:26:55Z, `mins_since` 210.1** — against
`RESTLESS_FULL_MIN` **210.0**. The column predicted, nine minutes before any
code moved, the exact value the function returned when it did. That is the
discriminator a verdict column could not have carried: for seq 93 to 101 the
counterfactual and the live value **disagree, 1.0000 against 0.0000**, which
is the night zero being measured while it is still there.

`last_engaged_at` is not printed as a wall-clock claim about him anywhere in
this file. It is an epoch and a `mins_since`; one distinct value over 125
samples is the point, and the point is that **nothing reset it all night** —
which is the first of the two live facts the brief's step 4 asked for. The
second is in the table above: `resting` True and depth 1.0 in **125 of 125**
samples, so the night hold the design relies on is continuously present and
`moment.py:871-879`'s docstring is still stale about it.

## 5. The restart: 201 and 202 together, as planning ruled

Live tree fast-forwarded **`301ced09` -> `099f3b1e`**.

**The span `301ced09..099f3b1e` is seven source paths:**

    brain/src/brain/app.py
    brain/src/brain/mind_loop/inner_life.py
    brain/src/brain/social/moment.py
    brain/src/brain/social/perform.py
    brain/src/brain/social/rows.py
    mind/src/mind/drives.py
    mind/src/mind/mood.py

and **seven commits touching source**: `099f3b1e` (201) plus `305f798f`,
`c91c164e`, `263b4454`, `965d7f2e`, `950cc8e2`, `f99f2fd9` (202's six). The
span is named by its PATHS and its COMMITS rather than by a count, because a
count is not a set.

All four `.pth` sha256 prefixes unchanged across the restart —
`ecf7a632328ca39b` body, `74a52cf07e20ad19` brain, `30109e33ee9b1501` mind,
`52d413a589a5e3b7` perception — so the import surface moved by the tree's
content and not by a path edit.

`quiet_hours` appears **0 times in `restless_level`'s body in the live tree**:
the thing the task removed is verified absent from the running code, not
inferred from the diff.

### 5a. The quiet gate, and the courtesy

**OPEN on all five clauses**, run **bare with the exit captured before
anything read it** — no pipe, because `gate | grep && restart` tests `grep`,
which has defeated a SHUT gate on this box before. Clause 2's serve line
`2026-10-16T11:00:31.036Z`; clause 5 elapsed **30,353.97 s** since his last
turn at 03:10:04.567Z. **Courtesy WAIVED at 0 s by standing word.**

### 5b. The restart itself

| | |
|---|---|
| issued | **11:36:01.560Z** |
| pid | 2538639 -> **2698588** |
| units | both active |
| `/health` | 200 |
| ledger marker `brain_started` | **2026-10-16T11:36:02.609Z** (previous 09:51:41.731Z) |

The marker is the **ledger's own row**, not `systemctl`: a unit's state is
about the unit, and the question is whether the app came up and wrote.

### 5c. The first minute, with a non-zero denominator

The window `[11:36:02, 11:37:02)` holds **218 anchored stamped lines**, of
which **0 ERROR and 3 WARNING**, against an all-time anchored denominator of
**49,281**. A zero over 218 lines is a reading; a zero over an empty window is
a blind instrument, and the denominator is printed so the difference is
visible.

The three WARNINGs by logger, **counts only, no line reproduced**:

- `brain.mind_loop`, 1: *mind: mind_propose is not registered either*;
- `brain.body.gaze_relay`, 2: stale-cursor lines, the cursor reset by the
  restart with an empty room.

Both are restart artefacts of a kind this box has seen before and neither
touches 201 or 202.

### 5d. The first mull decisions of the night, by outcome

**ABSENT, with the mechanism of §3**, and not zero: `social.initiate`
since the restart is 0 rows because `_initiate` declines at `moment.py:1979`
before anything is drained, decided, held or performed. There is no
by-outcome breakdown to give — not "performed 0, held 0, refused 0", which
would assert that a gate was asked four times and said no.

**The pre-restart baseline, so the 0 has something to be measured against**:
`social.initiate` **1,927 rows all-time, 0 of them with `source='mull'`** — so
202's candidate is **ARRIVING, not moved**. All **1,927 of 1,927** already
carry a `$.refused` dict, so the row shape is not new. The newest pre-restart
row is 07:53:01.366Z with keys `['decided','drained','drained_total','event',
'held','occasion','opening','refused','rest_factor','skipped_answered','ts',
'who']`. Total ledger rows **1,886,937**.

*(re-read 12:01Z: 1,887,181 ledger rows — the table is live; `social.initiate`
1,927 all-time, 1,927 of 1,927 with a `$.refused` object, **0 since
11:36:00Z**, newest pre-restart still 07:53:01.366Z with the same twelve keys.
A string census for `mull` anywhere in an initiate row's JSON returns **0 of
1,927**, which reaches the same conclusion by a wider predicate.)*

## 6. The receipt, and the push that had to change route

### 6a. The receipt

`gates201`, **mode LIGHT**, rc 0, **span: 5 path(s)**.

    RECEIPT start 2026-10-16T11:13:58Z
    HEAD 0fc6451674c330ff8ff5c3c27482aa1796e8e823
    TREE 1b4614be65d507ee3e9ad2d8b41acdda78c2b703
    lint exit 0   11:13:59 -> 11:14:03Z
    test exit 0   11:14:03 -> 11:23:19Z
    RECEIPT end 11:23:19Z   sum-of-exits 0 over 2 gates: lint 0 test 0

`anchored-FAILED 0` and `anchored-ERROR 0` in **both** brackets.
**8982 passed, 23 skipped, 2 deselected, 1 xfailed, 259 warnings in 533.21s**;
the replay arm **2 passed, 1 skipped, 9005 deselected**.
`foreign=0` at **all five censuses**.
`MIDGATE PASS test: own-cgroup=2 on attempt 2 of 20 after 3s`.
`dirty-lines-before 0`, `dirty-lines-after 1`.

### 6b. The push REFUSED, and the route was chosen before it was taken

`push_gate.sh --push` refused:

    REFUSING: origin/main is not an ancestor of HEAD -- it moved;
    re-prepare and re-receipt

The planning session had pushed three commits during the gates: `6d972822`,
`7a24dea6`, `70735118`.

**The incoming span was checked for code paths BEFORE a route was chosen**,
not after it worked: `docs/HANDOFF-PLANNING-SESSION.md`,
`docs/results/202-*.md`, `docs/tasks/205-*.md` — **zero code paths**. Only then
`--push-docs-union 1b4614be…`, which is the one route where a receipt survives
a rebase, because it asserts the **CODE SUBTREES byte-identical** while the
tree id legitimately moves. The order matters: the union route is correct
because of a property that was measured, and taking it first and measuring
afterwards would have been the same command with no argument behind it.

Union output:

    union lint exit 0
    no-venv-in-tree
    union mode LIGHT
    union imports: 4 of 4 resolved inside the tree, 4 expected
    union test exit 0   anchored-FAILED 0
    ON ORIGIN 099f3b1e77a4f12efb4470a9284b3cf7d586fd5c
      tree dfcf36578615405a500145b0747cd9679379c3ae at 2026-10-16T11:34:09Z

**Receipted tree `1b4614be`, pushed tree `dfcf3657`** — different ids, the
same code subtrees, which is the whole claim the union route makes.

`union imports: 4 of 4 resolved inside the tree, 4 expected` is gx10-2's
`2697d8a0`, the import-check denominator **this box reported as a gap this
morning and declined to fix in their function** — and it gated this box's own
push a few hours later. A denominator that is somebody else's problem until it
is your gate.

## 7. The reading's history: two wrong readings, neither published

Recorded because the near miss is the finding.

**The first.** With `social.initiate` at 0 rows since the restart, this box was
about ten minutes from filing **`initiate_since=0` as "the gate refused the
mull"**. That is the exact fault `brain/src/brain/social/rows.py:226-234`
names this box for having nearly committed once before, in its own words:
*"gx10-1 nearly filed 'nothing is flowing' from the boot's zeros; the real
answer was that every occasion was being skipped before a candidate reached
the gate."* The same zero, the same box, the same cause, two tasks apart, with
the warning written at the writer by somebody who had already seen it.

**The second, which is worse because it was a replacement.** After gx10-2's
discriminator the story was half re-written as **"no occasion arose"** — and
`social.scene`'s `updated_at` moving 11:52:47.804Z -> 11:53:01.024Z, 13.2 s
apart and **measured twice**, refutes it: the scene is being written in an
empty room, so occasions are arising. A wrong reading that has just been
corrected is the most dangerous kind, because the correction feels like
diligence.

**And one check that was worth making before the reading was used at all.**
`notified` is spelled by **two components**: `moment.py:2858` (MomentTask) and
`scene.py:152` (SceneTask). `app.py:5469`'s `social_health()` returns
`self.social_moment_task.describe()` **alone**, so `/health.social`'s
top-level counters are the **MomentTask's**. Checked first, because a name two
components spell will be read off the wrong one, and the whole lockstep
reading in §3 would otherwise have been worthless.

## 8. gx10-2's two corrections, and the third state the row does not record

**To attribute, not to claim.** Two of gx10-2's readings were corrected by
this box's measurements, and the correction runs both ways.

**(a)** *(gx10-2)* Their step-2 reasoning — an unchanging scene writes nothing,
so no occasion arose — is **refuted by the `social.scene` stamps** above.

**(b)** *(gx10-2)* Results 202 **§3b** points at the gate's `resting` refusal
and at `social.initiate`'s `refused` counts as where the night hold is read.
Both are correct about the gate and **cannot be reached in production while he
sleeps**, because `_initiate` returns three doors earlier. §3b's driven
figures (`asleep -> act=False why='resting' dampers=0.0`) stand as fixture
arithmetic; the sentence that says they are readable off the rows does not.
**gx10-2 is correcting §3b**; this box supplied the mechanism.

### 8a. A THIRD STATE, which this reading established and gx10-2 is routing

`moment.py:2071-2073` claims the row's purpose, verbatim: *"written for every
occasion, whether or not anything was performed, so 'the gate refused' and
'the gate was never asked' are different readings at last."*

**There is a third state it neither names nor records: the occasion arose and
`_initiate` declined before the drain.** It writes nothing, so it is
indistinguishable from "never asked" — and it is the state the robot is in for
**exactly the hours the inner life is most interesting**, which is 139.6's
instrument going silent at the only time it had something new to say.

That is `perception/src/perception/sev.py:2660-2687`'s `filtered_absent`
shape: a decline that is a real event and must leave a row saying which
decline it was. **In the row written to prevent precisely this.** Routed to
gx10-2's brief; not fixed here, and not fixed by guessing at it either.

## 9. The open item this landing deliberately does not fix

**`mood.bored_frustration` still returns `(0.0, 0.0)` at night**
(`mind/src/mind/mood.py:377-383`), on
`BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6` (`:184`) — a **different window**
from `quiet_hours`' `QUIET_START_DEFAULT 23` / `QUIET_END_DEFAULT 8`
(`mind/src/mind/common.py:45-46`) and a **different mechanism**. Both verified
at the writer.

So from tonight **the drive ramps at 3 a.m. while the boredom term in the mood
is flat**, from the same two shared constants. Rule 102's *"mirror mood.py's
ramp"* now holds for the **CONSTANTS only**:
`tests/rules/test_mind_drives.py:63-67`'s
`test_restless_shares_moods_constants` compares
`(RESTLESS_AFTER_MIN, RESTLESS_FULL_MIN)` to `(BORED_AFTER_MIN,
BORED_FULL_MIN)` and **stays green**, because it compares constants and not
behaviour. **A test passing for a reason that has stopped being the reason** —
it is not wrong, it is narrower than its name, and nothing in the tree says so
except this paragraph and the function's docstring.

Aligning the two means a **damper in `mood`**, which is what planning withdrew
on the need. So it is a RULING and not an omission, and **it belongs beside
RYAN-DECISIONS 86** with the time-axis ramp, which is the other half of the
same question and also unruled.

Already stated in `099f3b1e`'s commit message; restated here because a commit
message is not the record.

## 10. What was moved in the same push, and the audit rows

### 10a. The prose that pinned the night zero

All three in `099f3b1e`, verified in the tree at this publish:

| | state |
|---|---|
| `docs/rules/mind-affect.md:221` (rule 102's row) | **AMENDED**, with the ruling, the arithmetic and the reason the mirror now means the constants |
| `drives.py`'s `restless_level` docstring | **REWRITTEN** (`:202-233`): no night condition, no damper, why a subtraction could not be one, and the no-anchor branch kept with its reason |
| `tests/rules/test_rearm_sequence.py` comment | **RE-AIMED**, and its assertion with it: it now drives the day and the night at equal disengagement and asserts they are equal, with a guard that the two instants still straddle quiet hours |
| `tests/rules/test_mind_drives.py:169` | `(400, 2, 0.0)` -> **`(400, 2, 1.0)`** — the one assertion that pinned the night zero |

### 10b. `docs/architecture/personality.md`

**Two rows moved, both in section 14, both keeping their existing narrative
and their `LIVE` status, each with a dated clause appended:**

- **5.2 (needs/drives)** — the night zero is gone from the need, the level
  reached 1.0 on an unmoved anchor, and the 0.2058 peak the row has been
  quoting is finished as a figure.
- **4.1 (the inner life's mulling turn)** — 201 and 202 are on the robot from
  the 11:36:02.609Z restart, the faculty reads a real need at last, and the
  night hold it relies on is `_initiate`'s decline rather than the gate's
  `resting` refusal.

Section 14's `Dated` line already reads **2026-10-16** from 202's push and is
not re-dated.

**No other row moved**, and two that could be argued were considered and left
alone, with reasons, in §11.

## 11. Corrections, limits, and what could not be reconciled

1. **The brief's "the quiet trigger is REMOVED by 202"** — right about the
   consequence, wrong about the mechanism; the branch and its two terms went
   and the trigger survives as a pass's label (§2a).
2. **Four of the brief's eleven census citations had moved** by 202's landing,
   one of them to a different package (`mind/` and not
   `brain/src/brain/mind_loop/` for `becoming.py`). Re-anchored in 2b.
3. **The sampler's step is not the restart.** `restless_live` flips at
   11:35:56Z (the tree) and `asleep_n` resets at 11:36:56Z (the process); the
   row follows at 11:46:02.799Z. Three stamps, and this file names which is
   which rather than calling the sampler's step "201 going live" (4b).
4. **`0 with `source='mull'`` could not be reconciled by that predicate.** The
   `social.initiate` row shape has **no `source` key** — the twelve keys of
   the newest pre-restart row are listed in 5d and `source` is not among them.
   The conclusion is unchanged and reached by a **wider** test instead: the
   string `mull` appears in **0 of 1,927** initiate rows' JSON, so 202's
   candidate is arriving rather than moved. Recorded rather than quietly
   re-labelled, because the figure as originally stated reads as a census over
   a column that does not exist.
5. **Two readings in §1 are not re-fetchable and never will be.**
   `state` keeps one version, so `mind.drives`' `updated_at 11:31:42.003Z` at
   0.0 and `11:46:02.799Z` at 1.0 exist only as this box's reads at those
   instants — the row now reads `11:56:02.759Z`, restless 1.0 *(re-read
   12:01Z)*. The durable corroboration in the mood series is given for exactly
   this reason, and it brackets the step rather than reproducing it.
6. **Total ledger rows moved between the two readings**, 1,886,937 ->
   1,887,181 *(re-read 12:01Z)*. A live table; stated so the two figures in
   this file are not read as a discrepancy.
7. **Rows considered and NOT moved.** Section **3.5** (the moment's gate) was
   considered, because the mull is now priced in it — and left alone: 202 moved
   what 3.5 needed and this landing adds nothing to that row that 4.1 does not
   already carry. Section **5.4** (rest depth, the name gate, the sleep rule)
   was considered because §3's whole mechanism is the sleep rule
   holding — and left alone: the row says 171 is live and this landing
   confirms rather than changes it. Moving either would be this landing taking
   credit for somebody else's row.
8. **The first night is read, and the deliverable is NOT MEASURABLE from that
   span** — for two independent structural reasons rather than for want of
   samples. The explore cadence's head-move rate per hour by rest-depth band,
   the figure the brief owes Ryan under 86, cannot be taken from the sampler's
   full span: the span holds **one** rest-depth band (`resting` True and
   `depth` 1.0 in **330 of 330**, with `W` fully decayed), and at `resting` the
   driver returns before `factor` is ever computed; and for the span's last
   **3 h 48 m** the gaze policy had not been re-armed after this landing's own
   restart, so the explore counter could not have moved at any depth. The
   exposure that *would* have answered it is real and ordinary, and it closed
   **2 h 01 m 30 s before the first sample**. The reading, the source table,
   the prediction it would falsify and the span to propose are **§12**.
9. **The chronic floor is reachable from tonight and unmeasured.**
   `becoming.py:780`'s `CHRONIC_FLOOR` 0.45 was structurally unreachable at a
   0.2058 peak (0.129 time-weighted) and is not any more. No reading is
   claimed; the first corpus that lists it is owed, per the brief.

## 12. The first night, read: the deliverable is NOT MEASURABLE from that span

Limit 8 closes here, and it closes as **not measurable** rather than as "not
enough samples". The sampler reached its ceiling and lost nothing — **330
samples, 1/min, 2026-10-16T09:54:49Z to 15:24:13Z** (02:54 -> 08:24
Vancouver), terminal line `# CEILING 19800s reached at 2026-10-16T15:25:13Z
samples=330 read_ok=330 read_failed=0`, **0 read failures in 330**. The span is
clean and the figure the brief owes under 86 — the explore cadence's head-move
rate per hour **by rest-depth band** — is unreachable from it for **two
independent structural reasons**. The exposure that would have answered it
exists; it closed **2 h 01 m 30 s before the first sample**.

**PROVENANCE FOR THIS SECTION**, in addition to §0's. **[agent]** marks a
figure measured on this box on 2026-10-16 by a sub-agent of this session and
**not re-run** by this author. **[re-measured 16:0xZ]** marks what this author
re-ran while writing, read-only, against the live store and the live
`/health` — a second reading of the same subject at a later instant, and for
the `/health` counters a reading in a **different regime**, which turned out
to be the most useful instrument in the section (12j). Unmarked figures are
read from the sampler's own file, which is outside the repo and has not moved.

### 12a. ONE BAND, and the stronger statement is not "depth never moved"

[re-measured 16:0xZ from `/home/ryan/bench-archive/201-nightread/night-20261016.tsv`]

| column | over the 330 samples |
|---|---|
| `read` | **OK 330, FAILED 0** |
| `resting` | True, **330 of 330** |
| `depth` | **1.0**, 330 of 330 |
| `factor` | **0.0**, 330 of 330 |
| `last_engaged_at` | **one distinct value**, 330 of 330 |
| `quiet_hours` | True **305**, False **25**, exactly one transition |
| `asleep_n` | monotonic but for **one** step, seq 103 (12j) |

The `quiet_hours` transition is at **seq 306, 15:00:11Z, 08:00 Vancouver**,
against `QUIET_END = 8` (`brain/src/brain/turn/gates.py:195`). The column's
only flip lands on the constant, which is what a column reading the gate
rather than guessing at it looks like.

So the span holds **one rest-depth band and it is the saturated one**. A rate
"by band" over one band is not a thin result; it is no result.

**AND THE STRONGER FORM COMES FROM A DIFFERENT WRITER** [re-measured]. The
**66** `body.rest` ledger rows in the span (`writer='brain.body.rest_watch'`,
`source='gateway'`, 66 of 66 from that one writer) all carry `resting=1,
depth=1.0`, and the wakefulness scalar behind them was not merely under the
threshold — it was **fully decayed**: **64 of 66 carry `w = 0.0` exactly** and
the remaining **2 carry `w = 0.0001`**. So

    depth = clamp((0.35 - 0.0) / 0.20, 0, 1) = clamp(1.75) = 1.0

is **saturated 75 % past the clamp**, and `w = 0.0001` gives 1.7495, the same
side of it. Two writers, one from the brain's own `/health` at 1/min and one
from the gateway's rest watch on its own cadence, agree on the single band.

### 12b. What `depth` and `factor` are, read at the writer

| the thing | where it is |
|---|---|
| the `/health` block | `brain/src/brain/body/gaze_policy.py:1107-1120`, `GazePolicyDriver.snapshot`, emitting `{"depth": round(depth,3), "resting": resting, "factor": round(rest_factor(depth),3)}` from `self._rest()` (`:745-760`) |
| `rest_factor` | `:304-310` — `1.0 - clamp(depth)` **exactly, and no floor**; the reason there is no floor is the design block at `:266-303` |
| `depth` | `brain/src/brain/turn/gates.py:742-747` — `clamp((rest_drowsy_at - W) / (rest_drowsy_at - rest_rest_at))` |
| `resting` | `:974-983`, hysteretic, and **only** there: entering `W < 0.15`, leaving `W >= 0.15 + 0.06` |
| the constants | `REST_DROWSY_AT = 0.35` `:175`, `REST_REST_AT = 0.15` `:176`, `REST_STIR = 0.15` `:177`, `HYST_BAND = 0.06` `:181` |

**CAN `depth` VARY WHILE `resting`? In the code yes, from one narrow state; in
every row the writer has, it never has.**

`W` only **decays** (`gates.py:874`), or is raised by **`stir`** (`+0.15`,
`:894-900`) or **`wake`** (`:877-893`). A `wake` sets `W = max(W, ceiling)`
with the ceiling at or above `REST_CIRCADIAN_CEILING_MIN = 0.6` (`:215`), so a
wake **always** exits resting. `depth < 1` while resting needs
`W ∈ [0.15, 0.21)`, and the only path into that interval is a `stir` from
`W ∈ (0.00, 0.06)` — a window **0.06 wide**. **Store [re-measured 16:0xZ]: 0
rows with `resting=1 AND depth<1.0` out of 8,615 `body.rest` rows**, which is
every row that writer has ever written (`ts >= '2026-09-18'` and all-time both
return 8,615). On this night the interval was unreachable **by construction**:
`W` was 0.0, and a stir from 0.0 lands at exactly 0.15, which is the clamp
edge — `depth` 1.0, still resting.

**AND THE SHARP FORM IS NOT THE LOOSE ONE.** `depth` is continuous and spans
0 -> 1 while the robot is **awake** — 12e has it sweeping 0.01 -> 0.90 in one
pass, four to five distinct bands. It is pinned at 1.0 **whenever `resting`**
because every mechanism that raises `W` raises it past the resting exit.
"`depth` is pinned to 1.0 whenever resting" is **true as a measurement of this
tree and false as a statement about the code**, and a reader who takes it for
the latter will look for a clamp that is not there.

The measured transition row says why the two thresholds coincide
[re-measured]: the pass in 12e enters `resting` at **07:53:18.712Z with
`W = 0.1498`** — the first reading under `W < 0.15` — and `depth` in that same
row is `(0.35 - 0.1498)/0.20 = 1.001`, **recorded clamped to 1.0**. Falling
asleep and saturating the depth are one threshold up to the clamp. The only
daylight between them is the hysteresis band: resting may hold to `W = 0.21`,
where `depth` is 0.70, so the reachable "resting with `depth < 1`" range is
`(0.70, 1.0)` and nothing in this tree has ever been in it.

### 12c. THE FIRST STRUCTURAL ZERO: `factor` is never even consulted while resting

`GazePolicyDriver.tick`, `gaze_policy.py:845-847`:

    depth, resting = self._rest()
    if resting:
        return self._asleep(at)

`resting` **alone** gates it, and it gates **before** `factor` exists:
`factor = rest_factor(depth)` is `:850`, three lines below that return. Every
policy stops — Explore, Away, Orient, Follow, Glance — which is the design
note at `:226-255`, `tick`'s own docstring at `:822-842`, and RYAN-DECISIONS
68. `_asleep` (`:885-...`) drifts the head to the centred sleep pose once over
`SLEEP_DRIFT_S` (`:192`) and then pushes nothing, incrementing `counts.asleep`
once per tick (`:934`).

So the head-move rate in the span is **structurally zero by the `resting`
gate**, and `factor == 0.0` is a **redundant second zero** behind it:
`_explore_step`'s `factor <= 0.0` arm (`:1016-1036`) parks the goal at the
origin, **burns no `rng` draw**, and deliberately does **not** increment
`explore_goals` — its own comment at `:1017-1035` gives all three reasons, and
`:1048-1056` says why incrementing one level up would have counted ticks spent
asleep and read as a storm of new goals while the head was still. A reader who
reaches for `factor` as the explanation is reaching past the gate that had
already answered.

### 12d. THE SECOND STRUCTURAL ZERO, which is about a restart and not about rest

**Independent of rest, and it would have held a zero even in a lit room.**

Since the 11:36:02.609Z restart (§5b) the driver sat on its **boot default
`Follow(None)`** — `gaze_relay.py:1297` (`self.policy = policy if policy is
not None else GazePolicyDriver(FOLLOW_ANY)`), `FOLLOW_ANY` at
`gaze_policy.py:367`, `boot_policy` at `:370-372`. And `explore_goals`
increments only inside `if self.policy.kind == "explore"`
(`gaze_policy.py:1070-1071`).

The evidence is a **writer's own series**, not a single live read
[re-measured 16:0xZ]:

| | |
|---|---|
| `social.gaze_policy` rows **in the span** | **0** |
| newest row **before** the span | **07:53:01.361Z**, `policy='explore'` |
| first row **after** the restart, of any kind | **15:55:12.998Z**, `policy='follow'` |
| so the un-armed stretch | **11:36:02.609Z -> 15:55:12.998Z, 4 h 19 m 10 s** |
| of which inside the span | **3 h 48 m 10 s**, to the 15:24:13Z ceiling |

**So for the last 3 h 48 m of the span the explore counter could not have
moved even if the robot had been awake.** That is a second zero, independent of
the first, and it is a fact about a policy that was never re-armed after a
restart rather than a fact about rest. The restart was **this box's own gated
restart carrying 201 and 202** (§5), so this zero is one the landing itself
produced.

*(The in-session reading that found this read it off a live `/health` as
`policy == "follow"` with `counts.changes == 0` **[agent]**. That reading was
true at its instant and is **no longer reproducible**: at 16:1xZ `/health`
reads `policy == "explore"` with `changes == 17` [re-measured], because the
room filled at 15:55:12Z. The ledger series above is the form of the claim
that survives, and it is why it is given that way.)*

### 12e. Name the state that would change this number — and the exposure that had it

The project's own rule: if no state would move the figure, it is not an
instrument. Here the state is **`RestScalar.w` rising above 0.15 while the
policy in force is Explore** — a falling-asleep transition *while exploring*.

Nothing in a quiet night produces it. No face, no voice and no sound means no
caller for `wake` or `stir`, `W` decays monotonically to 0, and the social
layer sets no policy. **`turns` rows in the span: 0** [re-measured]. So the
deliverable as written is **ill-posed for a night span**: it asks for a rate
across bands the robot only passes through on its way *into* the night, and
the sampler was pointed at the night itself.

**THE EXPOSURE EXISTS, AND THERE WERE TWO OF THEM THAT MORNING.**
`body.rest` rows, the last passes with `0 < depth < 1` [re-measured 16:0xZ]:

| ts (Z) | `w` | `depth` | `resting` | `tau_s` | reason |
|---|---|---|---|---|---|
| 07:39:57.648 | 0.3473 | 0.01 | 0 | 982.0 | cadence |
| 07:40:37.740 | 0.3334 | 0.08 | 0 | 979.1 | depth |
| 07:41:17.742 | 0.3200 | 0.15 | 0 | 976.1 | depth |
| 07:41:57.812 | 0.3071 | 0.21 | 0 | 973.2 | depth |
| 07:42:37.863 | 0.2947 | 0.28 | 0 | 970.3 | depth |
| 07:43:17.999 | 0.2827 | 0.34 | 0 | 967.4 | depth |
| 07:44:18.042 | 0.2656 | 0.42 | 0 | 963.0 | depth |
| 07:44:58.045 | 0.2548 | 0.48 | 0 | 960.1 | depth |
| 07:45:38.127 | 0.2444 | 0.53 | 0 | 957.3 | depth |
| 07:46:38.373 | 0.2294 | 0.60 | 0 | 953.1 | depth |
| 07:47:18.476 | 0.2200 | 0.65 | 0 | 950.3 | depth |
| 07:48:18.607 | 0.2064 | 0.72 | 0 | 946.1 | depth |
| 07:49:18.609 | 0.1937 | 0.78 | 0 | 942.0 | depth |
| 07:50:18.613 | 0.1817 | 0.84 | 0 | 937.9 | depth |
| 07:51:18.616 | 0.1704 | 0.90 | 0 | 933.9 | depth |
| **07:53:18.712** | **0.1498** | **1.0** | **1** | 925.8 | **resting** |

Awake throughout, `depth` sweeping **0.01 -> 0.90 and then into the clamp** in
**13 m 21 s**, which is **four to five distinct bands in one pass** — and the
newest `social.gaze_policy` row of the whole day before the span is
**07:53:01.361Z with `policy='explore'`**, **17.4 s before `resting` went
true**. The robot was being handed Explore as it fell asleep. That is exactly
the state 86's figure needs, and the sampler's first sample is **09:54:49Z,
2 h 01 m 30 s after the window closed**.

**AND THERE WAS AN EARLIER, ABORTED ONE**, which matters because it says the
exposure is not rare: 07:08:15.144Z to 07:19:55.842Z, `w` 0.3358 -> 0.1788,
`depth` **0.07 -> 0.86 in 11 m 41 s**, never reaching `resting` — at
07:24:56.403Z `w` reads **0.5532** with `depth` back to 0.0, a wake. Two
banded passes inside three quarters of an hour, one completing. A span aimed
at a fall-asleep has more than one chance at it.

### 12f. Why these windows are short, and the dwell arithmetic CALIBRATED against them

The A6 circadian knob is **ON on this box**, and that is measured rather than
assumed and established **without reading `brain.env`**: the `body.rest` rows
in the span carry `mode='enforce'` with `tau_mult` sweeping **4.0 -> 1.0**,
`wake_ceiling` **0.6 -> 1.0** and `tau_s` from **900.0 s** (deep night) to
**3600.0 s** [re-measured 16:0xZ]. The code default is **OFF**
(`gates.py:399`), so the knob's state is a reading off the rows the running
app writes.

The gradient dwell — the time `W` spends between `REST_DROWSY_AT` and
`REST_REST_AT`, which is exactly the time `depth` spends inside `(0, 1)` — is

    t = tau * ln(0.35 / 0.15) = 0.8473 * tau

which is **12 m 43 s at tau = 900** and **50 m 51 s at tau = 3600**.

**AND THE TWO PASSES IN 12e CALIBRATE IT, WHICH IS WHY IT IS NOT JUST ALGEBRA**
[re-measured]:

| pass | elapsed | `w` | implied tau | `tau_s` on the rows | deviation |
|---|---|---|---|---|---|
| completing, 07:39:57.648 -> 07:53:18.712 | **801.064 s** | 0.3473 -> 0.1498 | **952.6 s** | 982.0 -> 925.8, mean 953.9 | **-0.13 %** |
| aborted, 07:08:15.144 -> 07:19:55.842 | **700.698 s** | 0.3358 -> 0.1788 | **1111.8 s** | 1147.4 -> 1080.5, mean 1113.95 | **-0.20 %** |

Two independent passes, each one's implied tau inside the band of `tau_s` the
rows report over it and within a quarter of a percent of its mean. The decay
model is the right model, so the planning arithmetic above can be used: a
daytime fall-asleep gives a **~50-minute** banded exposure, a 03:00 one about
**13 minutes**.

### 12g. The curve such a span would test — A PREDICTION TO FALSIFY, AND ITS TOP ROW IS ALREADY REFUTED

**Nothing in this subsection is a measurement of a head-move rate.** It is the
renewal arithmetic a span would be aimed at, published so that a later reading
can contradict it.

Under the module default band `EXPLORE_PERIOD_S = (16.0, 40.0)`
(`gaze_policy.py:176`) and `_explore_step`'s interval draw
`rng.uniform(*period) / factor` (`:1045`), the interval between distinct
explore goals is `U / factor` with `U ~ uniform(16, 40)`, so the renewal rate
is `factor / 28` per second:

| `depth` | `factor` | mean interval | **predicted** explore goals/h |
|---|---|---|---|
| 0.00 | 1.00 | 28.0 s | 128.6 |
| 0.25 | 0.75 | 37.3 s | 96.4 |
| 0.50 | 0.50 | 56.0 s | 64.3 |
| 0.70 | 0.30 | 93.3 s | 38.6 |
| 0.90 | 0.10 | 280.0 s | 12.9 |
| 1.00 | 0.00 | infinite | **0 (structural, 12c)** |

**AND BOTH OF ITS PREMISES ARE FALSE OF THE LIVE ROBOT, which is worth more
than the table.** Measured, three `/health` reads 90 s apart at
**16:10:12.814Z / 16:11:42.877Z / 16:13:12.888Z**, with the room occupied,
`policy == "explore"` at all three and `rest` reading `depth 0.0, factor 1.0`
at all three [re-measured]:

    explore_goals  30 -> 36 -> 43     +13 over 180.074 s  =  259.9 / h
    changes        15 -> 16 -> 17     +2  in the same interval
    asleep     380710 -> 380710 -> 380710   FROZEN (12j)

**259.9 goals/h against a predicted 128.6 — 2.02x.** The counter the table
predicts is the counter that was read, so the discrepancy is the table's, and
it has two mechanisms, each citable:

1. **The period in force is not the module default.** The production path
   arms `Explore(period_s=explore_period_s(restless=..., rest_factor=...,
   dwell=...))` (`brain/src/brain/social/moment.py:334-336`), and
   `explore_period_s` (`:374-423`) maps the **restless level** onto a band by
   one exponent: `(40, 100) s` at `r = 0`, the default `(16, 40) s` at
   `r = 0.5`, **`(6.4, 16) s` at `r = 1`** (`:411-413`). It also **divides by
   `rest_factor` itself** (`:421-423`), so when a policy is armed at the depth
   then in force, `depth` enters the interval **twice** — once at arming and
   once in `_explore_step` — and the table's single `/factor` is the wrong
   exponent for that case. §2 of this file already records the band moving to
   `(6.4, 16) s` in an empty room while dozing; this is the same fact arriving
   as a rate.
2. **Every change into Explore adds a goal no renewal model contains.**
   `_enter` sets `self._next_goal_at = at` (`gaze_policy.py:727`) on entering
   `Explore`/`Away`, so the next tick picks a goal immediately and increments.
   `changes` moved **+2** in the same 180 s, so up to 2 of the 13 increments
   are arm-driven. Under the strictest reading — 2 arm-driven, 11 renewals,
   the whole 180 s spent in Explore — the renewal mean interval is **<= 16.4 s**,
   which is at the default band's floor; under the plainer reading of the
   counter it is **<= 13.9 s**, below it. Either way the figure the deliverable
   asks for is a **counter rate**, and 259.9/h is what that counter does at
   `factor 1.0` on this robot.

So the table above is the shape of the renewal term **under a premise the
production path does not pass**, kept because the **structural zero in its last
row is the part that holds** and because a named, falsifiable premise is worth
more than an unstated one. A span that answers 86 must record the band in
force, which brings its own problem:

**THE PERIOD IN FORCE IS NOT OBSERVABLE.** `describe()` (`:375-390`) emits
`{"policy": kind}` and, for `Glance`/`Orient`, one duration — **never
`period_s`** — so `/health` does not carry it; and the `social.gaze_policy`
row has keys `['event', 'from', 'policy']` only [re-measured], so the ledger
does not either. The parameter that sets the predicted interval is written
nowhere. **Routed as its own finding, not fixed here.**

### 12h. Where a head-move rate could come from, with every candidate classified

The only right source is **`/health`
`body.gaze_relay.policy.counts.explore_goals`**: an in-process monotonic
counter, one increment per distinct explore goal, guarded on
`policy.kind == "explore"` (`gaze_policy.py:574`, `:601`, `:1070-1071`) — and
it does **not survive a restart** (12j).

| candidate | what it actually counts | verdict |
|---|---|---|
| `counts.explore_goals` | distinct explore goals, in process | **the source**, restart-fragile |
| `counts.synthetic` | **pushes**, not goals (`:1094`, on `SYNTH_PERIOD_S`) | wrong quantity |
| `gaze_relay.counters.pushed` / `polls` / `unchanged` | poll-clock counters | wrong quantity |
| `counts.asleep` | **ticks**, at the poll rate, while resting (`:934`) | not a motion count at all (12j) |
| `policy.since_s` | reads **1,791,836,104.995 s** at 16:10:12Z and **decreases** to 1,791,835,948.585 at 16:11:42Z [re-measured] — an epoch-scale figure, non-monotonic across reads | **must not be a denominator**; not diagnosed here, routed |
| `ledger` `body.pose` | **edge-driven**, one row per change of `moving` (`brain/src/brain/body/telemetry.py:14-15`, `:353`); all motion sources, not just gaze; **persists**; carries `held_s` | **dwell is available here where a rate is not** |
| `state.body_pose` | continuous, overwritten every frame, no history | a liveness surface, not a series |
| `ledger` `social.gaze_policy` | edge-driven; which policy was in force | the **denominator's precondition**, not a move count |
| `body.gaze_drop` | drops | not moves |

**THE READS A COUNTER-BASED RATE NEEDS.** `explore_goals` at `t0` and `t1`
with **(a)** no `brain_started` row between them, **(b)** the policy confirmed
`"explore"` at both ends, **(c)** `rest.depth` inside the band at both ends,
and — added by 12g, because the measurement above has it — **(d) no policy
change between them**, i.e. `counts.changes` equal at both ends, since a change
into Explore both forces an increment (`:727`) and breaks the denominator by
putting non-explore time inside the interval. Rate =
`(n1 - n0) * 3600 / (t1 - t0)`.

### 12i. The absence that is a real absence: six rows, and the discriminator

Exactly **6** `body.pose` ledger rows in the whole span [re-measured], all
inside 2.198 s immediately after the restart:

| ts (Z) | `moving` | `held_s` |
|---|---|---|
| 11:36:03.213 | True | — |
| 11:36:04.422 | False | 1.309 |
| 11:36:04.870 | True | 0.448 |
| 11:36:04.871 | False | 0.001 |
| 11:36:05.411 | True | 0.438 |
| 11:36:05.411 | False | 0.102 |

Three True/False pairs — a ~2.2-second burst of sleep-pose drift and body
reconnect — and then **zero moving-edges for the remaining 3 h 48 m**. (The
first row carries no `held_s`, having no prior state to have held; the
convention is that each edge row reports the dwell of the state it is
leaving.)

**That absence is a real absence and not a dead writer, and the proof is the
writer's own series rather than a comparison** [re-measured]: `body.pose`
resumes at **15:55:12.990Z** and has written **1,147 rows** since, to
16:08:58.318Z — a **4 h 19 m 07.6 s gap** closed by the same arrival that armed
the policy at 15:55:12.998Z, 8 ms later. The continuous companion was alive
across the gap too: `state.body_pose`'s `pose_seq` reads **139,482** at
15:52:49.630Z **[agent]** and **148,463** at 16:08:25.343Z [re-measured], so
the frame path advanced **8,981 poses** while the edge writer wrote nothing.
Continuous surface alive, edge rows absent, and the edge writer demonstrably
able to write: the discriminator holds from three directions.

*(Counts, stamps and `pose_seq` only. No pose value appears here.)*

### 12j. Three demonstrations, because an instrument asserted is not an instrument proved

**(a) The method was driven, and it returned 0 for the structural reason.**
Two `/health` reads **210.6 s apart at 15:51:19Z and 15:54:37Z** **[agent]**:
`explore_goals` 0 -> 0, `synthetic` 0 -> 0, `changes` 0 -> 0, `pushed` 0 -> 0,
and `asleep` **374,700 -> 379,855** (+5,155, **24.478/s**, 88,120/h). **The
method works; its answer is a design fact.** It must never be published as
"0 moves/hour at depth 1.0" without the `resting`-gate citation of 12c beside
it — a zero from a gate three doors up the call reads exactly like a zero from
a cadence.

**(b) In-process counters die on a restart, and the sampler's own file says so.**
`asleep_n` is **not monotonic across the span**: **153,241** at seq 102
(11:35:56Z) -> **1,310** at seq 103 (11:36:56Z), the **only** drop in 330
samples, **53.4 s** after the `brain_started` row at 11:36:02.609Z. One column, one
step, and it is the whole case for (a)'s caveat (a) about `brain_started`.

**(c) AND THE WAKE PROVED `asleep` IS RESTING-GATED, WHICH THE IDENTITY ONLY
SUGGESTED** [re-measured]. The in-session reading established
`counts.asleep == counters.polls` by **identity** at one instant — 374,700 at
both **[agent]** — which is strong, but an identity at one instant has a
mechanism it cannot distinguish. At 16:10/16:11/16:13 the two have **come
apart and stayed apart**: `asleep` is **frozen at 380,710** across all three
reads while `polls` advances 400,554 -> 402,509 -> 404,465. A counter that
tracks polls exactly while the robot sleeps and **stops dead** the moment it
wakes is `self.counts.asleep += 1` inside `_asleep` (`:934`) and can be
nothing else.

And the freeze **dates the wake**, from a third direction: 380,710 - 379,855
is **855** ticks past the 15:54:37Z read, which at the measured 24.478/s is
**34.93 s**, i.e. **15:55:11.93Z** — against the `body.pose` resume at
15:55:12.990Z and the policy row at 15:55:12.998Z. Three unrelated writers
place the end of the night inside 1.1 s of each other.

### 12k. Corrections this reading made, two of them to this file's own arithmetic

1. **`asleep_n`'s rate was wrong in an earlier in-session note**, and the
   conclusion it supported was right. The note had it climbing
   **4,577 -> 335,209 across the span at "~1,000/min"**. That subtraction
   **crosses the counter reset at seq 103**, so it silently discards the first
   process's 148,664 ticks, and then divides the remainder by the **whole**
   19,764 s instead of each segment's own elapsed. Per segment
   [re-measured from the TSV]:

   | segment | elapsed | delta | rate |
   |---|---|---|---|
   | seq 1 -> 102 (pre-restart) | 6,067 s | 148,664 | **1,470.2/min = 24.50 Hz** |
   | seq 103 -> 330 (post-restart) | 13,637 s | 333,899 | **1,469.1/min = 24.48 Hz** |

   against a nominal `poll_hz = 30.0` [re-measured off `/health`], and against
   **24.478 Hz** from 12j(a)'s independent pair — three figures, one rate. The
   naive arithmetic gives 1,003.7/min, **32 % low**. *It is a tick counter*
   was the right conclusion; the rate under it was wrong because the restart
   was not in the arithmetic, which is the same shape as limit 3.
2. **The prediction table's premises**, 12g: the period in force is
   `explore_period_s`'s band and not `EXPLORE_PERIOD_S`, and arm-driven
   increments are outside any renewal model. Recorded as a refutation with the
   measurement rather than by quietly replacing the figures.
3. **`w` in the span is not uniformly 0.0** [re-measured]: 64 of the 66
   `body.rest` rows are `0.0` exactly and 2 are `0.0001`. An in-session
   reading had all 66 at 0.0. No conclusion moves — both are far past the
   clamp — and it is recorded because "all 66" is not what the table says.
4. **Two citations in the reading were wrong and are corrected here**:
   `depth` is `gates.py:742-747`, **not** `:892-898` (which is `stir`'s body);
   `rest_factor` is `:304-310` and `snapshot` `:1107-1120`. Every citation in
   this section was re-read in the live tree at this publish, which is the only
   thing that catches the third variety of stale citation.

### 12l. A near miss, and it is also what establishes the premise

The in-session census of `social.gaze_policy` first grouped on
`json_extract(json, '$.kind')` and got **NULL for every row** — the row's keys
are `['event', 'from', 'policy']` and the policy name is the scalar at
`$.policy`. Re-censused on the right path [re-measured 16:0xZ, 13,990 rows
all-time]:

    explore 6,679   orient 5,216   glance 1,230   follow 865
    $.kind  -> NULL 13,990 of 13,990

**The NULL bucket would have read as "no explore policy has ever been set"**,
which is the exact opposite of the truth: Explore is the **largest** bucket and
the normal policy. A census whose largest bucket is NULL has classified
nothing — and the correct census is also the thing that establishes the
premise 12e needs, that Explore is what the robot is normally handed, so the
exposure 86's figure wants is an ordinary event and not a contrivance.

### 12m. The span to propose, which is not run here

A night span cannot answer it. **Instrument a daytime fall-asleep**:
engagement, then quiet, in one sitting — sample `/health`
`body.gaze_relay.policy.counts.explore_goals`, `policy.counts.changes` and
`policy.rest` at **>= 1/10 s** from `depth ~ 0` until `resting` goes true, which
at `tau = 3600` is the **~50 minutes** of 12f. It **must not straddle a
restart** (12j(b)) and each interval it reports must satisfy (a)-(d) of 12h.
It should also record the band in force, which per 12g means reading it from
the arming side, because neither `/health` nor the ledger carries it.

# 249: the nightly's retry has three quantities under one name

Box gx10-2 (the code half), 2026-10-25. Brief
`docs/tasks/249-the-nightlys-retry-has-three-quantities-under-one-name.md`
(planning, 2026-10-22 10:50Z). Serves `docs/architecture/personality.md`
**section 7.3**, whose row moves with this landing. The data half — the two
frozen legs against the live store — is **gx10-1's step 2**, after this is on
origin.

**TWO BLOBS, AND SECTION 1'S NUMBERS ARE THE PRE-FIX ONES.** Section 1
describes where the fault *was*, so every line it cites resolves against
`mind/src/mind/nightly.py` **before** this change, blob `d543fe96`. The file
after the split is blob `c52ea8e8`, where the same four sites are `:755`
(the ceiling in `retryable`), `:785` (the abandon lookback), `:795` (the
ceiling inside the abandon walk) and `:839` (the retry lookback). Said here
because a single blob line over a file this change edits is the stale
citation in its purest form — a reader would resolve section 1's `:721`
against the post-fix file and land on a different statement.

## 1. Step 0: the premises, and the three that do not reproduce

**(a) Both of the brief's citations have moved.** The attempt ceiling is at
`mind/src/mind/nightly.py:721`, not `:664` (which is now a docstring
paragraph), and the abandon lookback is at `:745`, not `:689`. The brief
was written 2026-10-22 10:50Z and the file was edited the same day. This is
the stale-citation family 274 step 6 spent itself on, in a brief rather than
a results file.

**(b) There is a third site, and the brief names two.** Four sites across
three meanings, each named by its symbol so the list survives the next edit
to the file:

| symbol | pre-fix site | the quantity it meant |
|---|---|---|
| `retryable` | `:721` | attempt ceiling |
| `abandon_exhausted` | `:745` | abandon lookback |
| `abandon_exhausted` | `:755` | attempt ceiling (**again, same function**) |
| `owed_dates` | `:798` | retry lookback |

Planning recorded this as the brief's 2026-10-25 11:29Z amendment.

**(c) The sharpest form of the fault is inside one function, and the brief
describes it as three constants.** `abandon_exhausted` used its single
`max_days` parameter for **both** its lookback (`range(max_days + 1, 0,
-1)`) **and** its attempt ceiling (`attempts_of(row) < max_days`). That is
a conflation **no caller could undo**, because there was only one argument to
pass. A reader who wanted a wider abandon walk could not have one without
also raising the ceiling, whatever they passed.

What does reproduce, exactly as the brief has it: `attempts_of` reads an
absent key as 0 (`:664-668`, "absent reads as 0, and the direction is
over-offering"), which is why a legacy leg is offered for ever and retired
never; and the split's design was already argued in the source at
`:447-458`, including why the abandon lookback must be derived.

## 2. Step 1: the split

```python
RETRY_MAX_ATTEMPTS = 3      # the ceiling: a CHOICE, not a measurement
RETRY_LOOKBACK_DAYS = 3     # how far back a leg may still be OFFERED
ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1   # DERIVED
```

**Derived and not a third independent constant.** The argument is the
source's own, at `nightly.py:447-458` (blob `d543fe96`), and is **cited
rather than re-made** per the amendment: in one line, two independent day
bounds make "abandon narrower than retry" reachable by editing one of them,
and that state is a leg that spent its last offer and is never retired.
Derived, it is **unreachable rather than reviewed**.

**The old name is removed, not aliased.** An alias would let a reader keep
moving one number and still move three things, which is the fault itself.

**The ceiling says it is unmeasured.** Its docstring states that three is a
choice and not a measurement until a leg has actually been retried three
times: the value was inherited from a quantity measured in DAYS, and the
sentence that read as evidence for it was a counterfactual the record refutes
for both frozen legs.

`abandon_exhausted` now takes `max_attempts` and `lookback_days`
separately, which is what (c) above made necessary, and the `+ 1` moved out
of the walk and into the derived constant — it read as part of the loop,
which is how one parameter came to mean two things in one function.

**A bug the split exposed, which the brief does not name.** `owed_dates`
called `retryable(..., max_days=max_days)`, handing its own **lookback** to
a parameter that wanted the **attempt ceiling**. Both were 3, so it never
showed; widening the lookback alone would have silently raised every leg's
ceiling with it. `owed_dates` now carries `max_attempts` and passes it.

**A justification retired rather than deleted.** `retryable`'s docstring
argued that the lookback "cannot move without moving the ceiling, since
`RETRY_MAX_DAYS` is also an ATTEMPT count". That was true, and it was a
property of the conflation rather than of the design. It is marked retired
in place, because a justification that stops holding is worth a reader seeing
struck — and it is the **second** sentence in that one docstring to outlive
its reason.

Behaviour at today's numbers is unchanged, and an arm asserts that rather
than leaving it to be assumed.

## 3. Step 3: the arms

`tests/rules/test_nightly_retry.py`, **30 arms, all green** (23 before).
The six existing uses of the old constant were retargeted by the quantity
each actually meant — five were attempts, one was days — which is itself
evidence for the split's assignment.

- `..._THE_ABANDON_LOOKBACK_IS_DERIVED_AND_IS_WIDER_BY_EXACTLY_ONE` asserts
  the strict inequality the brief asks for, not only the arithmetic, so the
  **relation** fails if someone later makes it independent.
- `..._THE_THREE_CONSTANTS_ARE_SEPARATE_NAMES_AND_THE_OLD_ONE_IS_GONE`
- `..._THE_CEILING_AND_THE_LOOKBACK_MOVE_INDEPENDENTLY` drives the property
  the conflation denied: before 249 this call was not expressible.
- `..._OWED_DATES_NO_LONGER_PASSES_ITS_LOOKBACK_AS_THE_ATTEMPT_CEILING`
  drives the bug above by giving the two different values, with a control
  showing the row is not failing for want of a stamp.
- `..._A_LEGACY_LEG_WITH_NO_ATTEMPTS_KEY_IS_OFFERED_AND_NEVER_RETIRED` and
  `..._A_LEG_OUTSIDE_THE_ABANDON_LOOKBACK_IS_NEITHER_OFFERED_NOR_RETIRED`
  pin the two mechanisms that freeze a leg. **249 does not fix either**; they
  are pinned so the gap is a measured fact rather than a recollection.
- `..._THE_PRE_249_SINGLE_CONSTANT_CONFLATED_THE_THREE` is the reverse-apply:
  it re-implements the one-number reader and shows the state it could not
  express.

## 4. What is NOT done here

**The two frozen legs are not repaired.** `nightly:becoming@2026-09-28` and
`nightly:people@2026-09-12` sit far outside either walk, so neither
`owed_dates` nor `abandon_exhausted` visits them at all — the second of
the two mechanisms above. Widening a nightly constant permanently to reach
two September rows is the wrong instrument: they are two rows against 869
`nightly:%` legs, every other one `success` (gx10-1's measurement, results
232). The repair is **gx10-1's step 2** against the live store, with the dry
run, the presence-beside-value print (absent is not 0), the `VACUUM INTO`
archive first and the read-back after. gx10-2 has no store and takes no
reading of its own here.

**The ceiling of three remains unmeasured**, and is now labelled as such
rather than carried as though it had been measured. It becomes measurable the
first time a leg is retried three times and the outcome is read.

---

# 249 step 2, the data half: gx10-1, 2026-10-29

Box gx10-1 (`Etc/UTC`), live store `~/.local/share/hexapod/hexapod.db`,
2,721,746,944 bytes at 20:15:16Z. Code read from the live tree at
`cdd87e4c8` = `origin/main`, blob `c52ea8e8` of `mind/src/mind/nightly.py`.
Step 1's constants re-resolved **by symbol**, not by the brief's line numbers
(which had moved once already): `RETRY_MAX_ATTEMPTS = 3`,
`RETRY_LOOKBACK_DAYS = 3`, `ABANDON_LOOKBACK_DAYS = RETRY_LOOKBACK_DAYS + 1`
= 4, read by importing the module (`bench/249/dry-run-20261029T2025Z.txt`).

## 5. STOP: step 1's results do not name the target state, so no row was written

The brief's step 2 sets the two legs "to the state 232's author names in step
1's results". **Results 249's gx10-2 part names the step 2 PROCEDURE and
never names the STATE.** Its only sentence on the question is section 4's:

> **The two frozen legs are not repaired.** ... The repair is **gx10-1's step
> 2** against the live store, with the dry run, the presence-beside-value
> print (absent is not 0), the `VACUUM INTO` archive first and the read-back
> after.

That is the method. Greps for `abandon`, `retire`, `repair` and `state` over
the whole gx10-2 part return nothing that assigns a target; its two new arms
pin the freezing mechanisms as measured facts and say "**249 does not fix
either**". The `personality.md` 7.3 row ends the same way: "The data repair
against the live store is gx10-1's step 2, after this lands."

Results 232 section 6.2 put the question to gx10-2 in as many words -- "is
`abandoned` meant only for failures 232 itself witnessed ... or should the
lookback and the predicate use the same bound?" -- leaving "the choice ...
made by whoever owns the design". It is still unmade. **A data repair to a
state nobody specified is not a repair**: gx10-1 did every guard, printed
every candidate row, wrote nothing. What is owed is a ruling.

### 5.1 And the choice is wider than the brief's two options, measured

The brief offers "retired as `abandoned` with `attempts` written, or
re-offered". Both halves move under measurement:

* **"Re-offered" is not a data repair at all.** No row edit can put them in a
  walk: at 2026-10-29 the retry walk is 2026-10-26..28 and the abandon walk
  2026-10-25..28, and the legs are **31 and 47 days back**. Re-offering means
  a hand `--date` run of the pool, re-applying integrators `nightly.py`
  records as not idempotent over a 47-day-old `ledger` window -- a different
  decision from a row edit, and not one a dry run can stage.
* **`abandoned` is two different rows, not one.** The production walk writes
  `after_guards.abandoned_after = attempts_of(row)` and `abandoned_reason`
  and **does not write `attempts` at all**. On these legs `attempts_of`
  returns its DEFAULT, so production's row carries `abandoned_after: 0` -- a
  figure `attempts_of`'s own docstring forbids a repair from printing as a
  count. The brief's wording (`attempts` written) is a THIRD row, not
  production's; the dry-run file holds both byte for byte.
* **The two legs are not the same case.** Driving the production classifier
  with each stored outcome, `deferrable_why` reads `'held'` off
  `nightly:becoming@2026-09-28` (nothing answered -- the one class 232 calls
  honest to re-offer) and `''` off `nightly:people@2026-09-12` (a real
  904.6 s timeout against a 900 s cap, `exit: -15`). A ruling treating them
  as one population chooses against that reading rather than past it.

### 5.2 A row that cannot be re-classified from itself

`failed_outcome(state, outcome)` promotes to `deferred` **only when `state ==
DONE`**. Both stored rows already carry the post-classification `state`
(`'failed'`, `'timeout'`), so replaying the production function over the
stored row returns the stored verdict unchanged -- `'failed'`, not
`'deferred'`. Under today's code `nightly:becoming@2026-09-28` would be
stamped `deferred`; the row has lost what it takes to re-derive that, and
only `outcome.error == 'held'` survives for `deferrable_why` to read. **This
was my own hypothesis and the function refuted it**: right about the live
path, not reproducible from the row.

## 6. Step 0: four premises re-measured, two that do not reproduce

Commands and output: `bench/249/step0_census.sh` and
`bench/249/step0-census-20261029T2021Z.txt`; every query read-only through
`file:...?mode=ro`, every presence read with `json_type`, never a value.

**All-time control first:** 1,016 `nightly:%` legs (1,066 `jobs` rows), of
which **success 1,014, timeout 1, error 1**.

| the brief's claim | reads |
|---|---|
| "Two legs are frozen at `error`" | **DOES NOT REPRODUCE.** One is `error` (`becoming@2026-09-28`); `people@2026-09-12` is **`timeout`**. Results 232 had it right; the brief's sentence flattened it. It matters: `abandoned_reason` embeds `last status {status}`, so the two repaired rows differ in text, and 5.1 shows they differ in kind. |
| "`attempts` absent, 39 of 42 becoming legs" | **NUMERATOR REPRODUCES, FRACTION DOES NOT.** ABSENT is still exactly **39**, but the denominator is **50** today (11 legs now carry `attempts`, not 3). The absent set cannot grow -- no writer backfills a legacy row -- so 39 is stable and the brief's ratio was a dated figure. Across every nightly leg: 805 ABSENT, 211 integer. |
| "four `RETRY_MAX_DAYS` sites across three meanings" | **NOT REPRODUCIBLE AS WRITTEN, and correctly so.** `RETRY_MAX_DAYS` no longer exists in the tree -- step 1 removed it rather than aliasing it; its only occurrences at `c52ea8e8` are two docstring sentences recording the retired justification, and the four sites are now four named parameters. This is the pre-fix claim resolving against the post-fix file, the trap results 249's own header warns about. |
| "the two legs are outside the lookback so never offered" | **REPRODUCES**, measured not asserted: 31 and 47 days back against a 3-day retry walk and a 4-day abandon walk. |
| `attempts_of` reads 0 on an absent key | **REPRODUCES** in the code (`int(guards.get("attempts") or 0)`) and on both rows: the `after_guards` key list (15 members, from `json_each(...).type`) contains **no `attempts` member at all**. PRESENCE = ABSENT. |

**Two readings the brief does not claim.** First, **the abandon path has never fired in production** -- zero at
`abandoned` and zero at `deferred` against the 1,016-leg control, so the
0-row census results 232 called structural is still 0 ten days later.
Second, **the ceiling of three has never been reached by any leg**:
`MAX(attempts)` over every nightly leg is **2**
(`nightly:becoming@2026-10-24`, `nightly:briefing@2026-10-24`, both
`success` on the second attempt) -- the live store confirming gx10-2's label
that the ceiling is a choice and not a measurement, and fresh evidence the
retry itself works.

**Readers, censused by full path** (`nightly.py` is two files here, so the
first grep excluded the wrong one): the sole production caller of
`abandon_exhausted` and `owed_dates` is
`brain/src/brain/scheduler/nightly.py`'s `run_owed_dates`, both via
`asyncio.to_thread`; nothing else in `brain/`, `mind/` or `tools/` calls
`retryable`, `owed_dates`, `abandon_exhausted` or `attempts_of`. The resume
guard is `NightlyJobs.arm_resume` -> `missing_for` -> `stamped` ->
`last_status == 'success'`, refusing outside the window (`if not (begin <=
now < finish): return None`) -- the defect `owed_dates` exists for.
`jobs.last_status` carries **no CHECK constraint**
(`brain/src/brain/store/schema.sql`), so `abandoned` is admissible; both
`becoming` and `people` are live registered faculties (each wrote an
`attempts: 1` leg in the last ten nights), so the freeze is the lookback
alone.

## 7. Guards done, in order

1. **Archive first.** `VACUUM INTO` (never `.backup`) to
   `~/bench-archive/249/hexapod-249-pre-repair-20261029T201702Z.db`,
   **2,755,112,960 bytes**, sha256
   `9e38d4e321e0e6ccc68b294065a3e82e4f5a4f59d4afb699ee014ecd8ab3f2b9`,
   15.2 s. Verified to hold its subject rather than to exit 0: both legs at
   `error`/`timeout` with `attempts` ABSENT, 1,016 `nightly:%` legs matching
   live, `pragma quick_check` ok. Over 5 MB, so it lives outside `bench/` and
   only the hash is in the repo.
2. **A 2.75 GB write to gx10-1's NVMe is a bulk write** and the engine mmaps
   its PLE table off that disk: `buff/cache` 26 GB -> 24 GB after
   `posix_fadvise(DONTNEED)` over the archive, `/proc/pressure/memory` `some
   avg10=0.00`. Recorded as a deviation, not waved off -- the archive is
   mandatory and the engine was up, so the pages were dropped.
3. **The legs are named literally**: `LEGS` is a two-tuple in
   `bench/249/repair_frozen_legs.py`. No `LIKE` touches the population.
4. **Dry run, PRESENCE beside every value**, both legs, plus the exact row
   for each candidate state: `bench/249/dry-run-20261029T2025Z.txt`.
5. **Dry-run count 2 of 2 named keys.** The refusing invariant is inside the
   script, not in prose: the live count is re-read on the **write**
   connection at the moment of acting, `SystemExit` on mismatch, plus a
   per-leg refusal if a row vanished or is already abandoned. Never reached:
   `--apply` was never passed.
6. **Never `Store.open`** (the live brain holds the write lock). Reads go
   through `file:...?mode=ro`. The write arm takes `pragma busy_timeout =
   5000`, reports what the connection reports back, and raises `STOP:` on
   `OperationalError` rather than retrying blind. Untested: no write taken.
7. **Nothing was written, and `mtime` is not the proof** -- the brain writes
   this file continuously. The instrument is the two rows' own `updated_at`,
   re-read at 20:20:07Z: still `2026-09-29T08:45:00.773Z` and
   `2026-09-13T09:01:03.013Z`, `last_status` still `error`/`timeout`,
   `attempts` still ABSENT.
8. **Nothing deleted**, no restart, the brain untouched, 300's code left on
   origin.

## 8. What is owed

One ruling from whoever owns the design -- which state, given 5.1's three
candidates and 5.2's reading that neither row can be re-classified from
itself. `bench/249/repair_frozen_legs.py --state <name> --apply` then runs
with every guard above proven, the archive taken and nothing in the store
moved.

## 9. Both rows are `abandoned`, written 20:30:28.583Z, and they stay

**Sections 5 and 8 are superseded by this one, left standing as the record of
why the stop happened.** Three rulings landed inside four minutes, so the
sequence is the record, past tense, on gx10-1's clock:

1. **20:27Z, `fedf75064`** -- planning ruled `abandoned` in production's own
   row shape.
2. **20:30:28.583Z** -- `--apply` wrote it. Both legs `abandoned`.
3. **~20:30:48Z, `013756512`** -- planning amended the ruling to a separate
   new terminal state `retired`, about twenty seconds after the write; the
   amendment reached this session after the write had completed.
4. **`f048d2d27`** -- that amendment is **WITHDRAWN**: "the rows stay, 305
   widens the definition". Brief 305 widens `abandoned`'s definition in
   `nightly.py`'s own words instead, keeping the narrower original text as
   the first case. **There is no migration.**

Two independent read-only readings of the same two stamps agree exactly --
gx10-1's at 20:31:39Z, the orchestrator's at 20:31:20Z: `abandoned`,
`updated_at` 2026-10-29T20:30:28.583Z, `abandoned_after` 0, `attempts`
ABSENT, `writer` `mind.nightly.repair249`, against a control of 1,016
`nightly:%` keys. **Nothing was reverted and nothing re-repaired**: a revert
of a write nobody has read is still a second write.

### 9.1 What the two rows hold, before and after

Written on `fedf75064`, quoted from origin: "both legs retire by PRODUCTION's
own `abandoned` row shape (`abandoned_after` as `attempts_of` returns it, no
invented `attempts` field), each with its own `abandoned_reason` ... no
re-offer". Applied as given, order kept: dry run against the **archive**
first (sha256 re-verified in the same call), then `--apply` against the live
store. Raw: `bench/249/apply-20261029T2032Z.txt`,
`bench/249/readback-20261029T2033Z.txt`.

| | `nightly:becoming@2026-09-28` | `nightly:people@2026-09-12` |
|---|---|---|
| `last_status` | `error` -> **`abandoned`** | `timeout` -> **`abandoned`** |
| `after_guards.attempts` | ABSENT -> **ABSENT** (none invented) | ABSENT -> **ABSENT** |
| `after_guards.abandoned_after` | ABSENT -> **`0`** (`json_type` integer) | ABSENT -> **`0`** (integer) |
| `updated_at` | `2026-09-29T08:45:00.773Z` -> `2026-10-29T20:30:28.583Z` | `2026-09-13T09:01:03.013Z` -> `2026-10-29T20:30:28.583Z` |
| `writer` | `mind.nightly` -> `mind.nightly.repair249` | same |

`after_guards.abandoned_reason` was ABSENT on both and after the write holds
one string each, quoted whole in `bench/249/apply-20261029T2032Z.txt`: it
names the repair and `fedf75064`, the status and date each leg was frozen at,
the leg's own reading (the gateway HELD the call and no model ever answered,
369 ms at the scheduled 08:45Z grid / a real 904.6 s timeout against a 900 s
cap, `exit -15`), and that `abandoned_after` is `attempts_of`'s reading
because the `attempts` key was ABSENT, not 0. The walk's own generic text
("owed for 3 attempts and never completed") was NOT used: it would be false
here, which is the same reading the amendment later acted on.

**Counts, and the write.** Dry run **2 of 2** named keys against the archive;
the refusing invariant inside the script re-read the live count on the
**write** connection before the first statement and printed `INVARIANT HELD:
live 2 == dry run 2`. `busy_timeout` requested 5000 ms and **reported
5000 ms**, with the brain (pid 3966077) writing throughout; taken cleanly, no
retry. Reads `mode=ro`, never `Store.open`. **Nothing else moved, counted not
asserted**: exactly **2** `jobs` rows carry `writer =
'mind.nightly.repair249'` and they are these two by name; the population is
1,016 `nightly:%` legs, **success 1,014, abandoned 2**, with `error` and
`timeout` both 0 -- these two were the whole non-success population. Nothing
deleted, nothing restarted. **The mechanism driven not inferred**: against
the repaired rows `retryable()` returns **False** (abandoned is terminal;
`retryable` refuses it by name) and `stamped()` **False**, so the gap stays
visible to `/health.nightly` and `digest.gaps`.

### 9.2 The docstring disagreement, and where it got fixed

gx10-2, as 232's author, objected to `abandoned` on exactly these rows:
`abandon_exhausted`'s docstring defines the state as "every leg that used its
last offer", and these two were **never offered at all** (31 and 47 days
outside both walks, section 6), so an `abandoned_after` of 0 is a false
reading of that definition rather than a count. This was first recorded here
as a discrepancy to write down; `013756512` accepted the objection as a new
state and `f048d2d27` withdrew that, ruling instead that **the definition
moves and the rows do not**. Brief 305 (gx10-2) widens `abandoned` in the
code's own words to cover a leg retired by a named repair, keeping the
narrower original text as the first case. So the disagreement is fixed at the
docstring, not at the rows -- and `abandoned` does now carry two populations:
legs the walk retired after spending three offers (still **none**; the walk
has never fired) and two legs a ruling retired having spent none.
`mind/src/mind/nightly.py` is gx10-2's side of this brief; nothing in it was
edited here.

### 9.3 The archive, as a fact about what exists

No migration is owed and nothing is pending restore. What exists is this:
`~/bench-archive/249/hexapod-249-pre-repair-20261029T201702Z.db`, sha256
`9e38d4e321e0e6ccc68b294065a3e82e4f5a4f59d4afb699ee014ecd8ab3f2b9`,
2,755,112,960 bytes, **holds the exact pre-repair state of both rows** --
`error`/`timeout`, `abandoned_after` and `attempts` both ABSENT, the original
`updated_at` and `writer` -- and was read back read-only AFTER the live
write to confirm it (`bench/249/dryrun-archive-20261029T2029Z.txt`, which is
also the archive dry run the ruling ordered first). `VACUUM INTO` makes a
standalone database, so the copy did not move when the live rows did.
`bench/249/repair_frozen_legs.py` takes `--state` and `--db` and refuses
`--apply` against anything but the live store.

**The `personality.md` 7.3 row is NOT annotated by this push**, and that is
a decision rather than an omission. The brief's acceptance asks for it; the
row's prose is the planning session's, which has been editing these records
through the three rulings above and wrote 232's 6.2 superseded note itself.
More to the point, **305 changes the vocabulary the row would describe** --
`abandoned`'s definition widens in `nightly.py`'s own words -- so a row
written tonight states a definition that is about to move. Recorded as owed
to planning, after 305.

**This file is 414 lines against CLAUDE.md's 300.** Said rather than cured:
sections 5-8 are already on origin at `4295235d0` as the account of why the
stop happened, and the rule against rewriting a published results row
outranks the length rule. The full dry-run, apply and read-back output is in
`bench/249/` and not reproduced here.

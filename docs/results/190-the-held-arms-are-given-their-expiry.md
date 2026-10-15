# Results 190: the held arms are given their expiry, and the basis the brief named would have freed none of them

Box: gx10-1, the live store, a one-shot repair against the running brain with
no restart. Brief: `docs/tasks/190-the-held-arms-are-given-their-expiry.md`.
**Serves `docs/architecture/personality.md` section 4.3** (the reflective
faculties); the audit row moved is **4.3 `loom, reverie`**, from "still
starved, now by held arms the code fix cannot reach" to the first fresh pass
in thirteen days.

---

## 1. The headline: the brief's repair basis would have freed ZERO arms

Brief step 2 specified `expires_at = updated_at + spec.arm_ttl_s`. That basis
is dead on arrival, and the reason is two functions away from the brief:

- `decay_curiosities` (`mind/src/mind/curiosity.py:493`, body `:505-532`)
  rewrites **every open curiosity every `DECAY_EVERY_S` = 300 s**.
- `Store.set` (`brain/src/brain/store/store.py:255-266`) stamps `updated_at`
  on **every** write.

So an arm's `updated_at` is always minutes old, however long ago it was armed.
Measured on the live store at 20:3xZ, before anything was written: all seven
open arms shared one `updated_at` to the millisecond -- two values 1 ms apart,
one decay tick writing loom and then reverie -- while `$.last_touched_ts`
across the same seven rows spanned 2.07 to 8.07 days.

| basis | loom (ttl 5 d) | reverie (ttl 2 d) |
|---|---|---|
| the brief's `updated_at` | **0 of 4** expire | **0 of 3** expire |
| `$.last_touched_ts` (used) | 1 of 4 | 3 of 3 |

Written as specified, the repair would have stamped all seven rows, printed
its plan, exited 0, and freed nothing. Step 4's read would then have shown
`live_arms` 4/4 and 3/3 -- **indistinguishable from the repair never having
run at all**. The dry run could not have caught it either, because the dry run
computes the same wrong value from the same column. A fix that is a no-op and
reports as a success.

**`$.last_touched_ts` is not an approximation of what 178 would have written;
it IS that value.** `arm_curiosity` writes `"last_touched_ts": now`
(`mind/src/mind/residents.py:488`) and
`payload["expires_at"] = iso(now + expires_in_s)` (`:494`) from the **same
`now`, into the same payload dict**. No decay path writes it: the writes of
`last_touched_ts` are `curiosity.py:299`, `:354`, `:399`, `:437` and
`residents.py:488`, and `curiosity.py:517` only reads it. A second-order
benefit falls out of the same fact -- the value is immune to the concurrency
the brief worried about, because the only field that moves under a live brain
(`updated_at`) is not an input to the computation.

Found by the build agent, driven red in the suite
(`test_updated_at_is_the_wrong_basis_and_last_touched_ts_is_the_right_one`),
and verified at the source by the orchestrator before anything ran.

## 2. A second false premise, harmless, recorded

The brief and the orchestrator's own sub-brief both said preoccupation's arms
are "deliberately unexpiring". They are not.
`mind/src/mind/preoccupation.py:69` sets `ARM_TTL_S = 172800.0` and `:523`
passes `expires_in_s=ARM_TTL_S` -- which is **why** all 34 of its rows already
carry `expires_at` and 0 lack it. The constraint was guarding a population
that does not exist.

The correct reason to exclude preoccupation is structural and does hold: it
has **no `Spec` object**, so there is no `arm_ttl_s` to read by import, and
the declared population is exactly `{loom.LOOM, reverie.REVERIE}`.

## 3. The two censuses

Direct SQL over `state` by prefix, never through `read_curiosities`, per brief
step 0. Keys are counted, never listed. Before, 20:39:07Z -- `state` 379 rows,
`curiosity.*` 279:

| bucket | `$.expires_at` | n | /N | of which open |
|---|---|---|---|---|
| `curiosity.OTHER` | ABSENT | 192 | 279 | 23 |
| `curiosity.loom-` | ABSENT | 32 | 279 | 4 |
| `curiosity.reverie-` | ABSENT | 21 | 279 | 3 |
| `curiosity.preoccupation-` | present | 34 | 279 | 2 |

After: loom 28 ABSENT (all closed) plus **4 present**; reverie 18 ABSENT (all
closed) plus **3 present**; preoccupation 34 present, untouched; OTHER 192
ABSENT, untouched. Exactly 7 rows changed, exactly the declared population.

The store is live and growing -- 377/277 at 20:07Z, 379/279 at 20:28Z -- so
the totals are a moving denominator. The seven arm counts were stable
throughout, which is the figure the repair is sized against.

**Preoccupation at 34 of 34 present is the non-zero control.** It proves the
`json_type(json,'$.expires_at')` accessor and the path spelling are not
themselves manufacturing the ABSENT readings on the other three buckets.

## 4. The dry run, the plan, the copy

```
loom      ttl=432000s (5 d) cap=4   rows to stamp: 4   already past expiry at now: 1
          resulting expires_at: 2026-10-12T19:00:00.000Z .. 2026-10-18T19:00:00.000Z
reverie   ttl=172800s (2 d) cap=3   rows to stamp: 3   already past expiry at now: 3
          resulting expires_at: 2026-10-10T19:00:00.000Z .. 2026-10-15T19:00:00.000Z
TOTAL rows to stamp: 7
```

Five plan assertions passed, with the control confirmed to degrade as
predicted: the repair predicate plans
`SEARCH state USING INDEX sqlite_autoindex_state_1 (key>? AND key<?)`, while
the control `key LIKE 'curiosity.loom-%'` plans
`SCAN state USING COVERING INDEX sqlite_autoindex_state_1`.

The copy: `~/bench-archive/190/hexapod-pre190-20261015T203907Z.db`,
**1,385,746,432 bytes**, sha256
`113aae841afffbc4b5e61d35bdab260d340b673bac5b072bb12279df31b88dd9`, 4.3 s by
`VACUUM INTO`. Never `.backup`, which restarts its copy whenever the source is
written and stalled at 266 MB of 716 for ten minutes on this box. An
independent reviewer censused that copy against the live store bucket by
bucket and confirmed exactly 7 rows differ.

## 5. The result: step 4's read, which is also 178's owed positive evidence

Applied 20:39:07Z, 7 rows in one `BEGIN IMMEDIATE` transaction. Then, on the
running brain, with no restart:

| time | what |
|---|---|
| 20:44:03.549Z | the 300 s decay tick archived **4 arms with `why='expired'`** -- 1 loom, 3 reverie. `state['mind.curiosity_decay']` reads `{"decayed": 27, "abandoned": 4, "over_cap": 0}` |
| 20:44:43.877Z | **reverie armed a fresh curiosity**, `expires_at` at +2.00 d exactly |
| 20:44:57.341Z | **loom armed a fresh curiosity**, `expires_at` at +5.00 d exactly |

These are the **first `expired` archives this box has ever recorded**. The
all-time `archived_why` census over the two arm prefixes is
`over the reflective budget (10)` 37, `None` 14, `expired` 4 -- and the 4 are
these.

Both faculties then wrote a `reflective_pass` row: the **first loom pass since
2026-10-02T22:03:20.227Z and the first reverie pass since
2026-10-02T21:01:45.494Z**, ending thirteen days of returning "nothing to work
on" on every fire.

**The two fresh arms are exactly the positive evidence 178's amended terms
named**, and they did not exist when 178's publish was read at 19:46Z.

### 5.1 `REFLECTIVE_EXPIRED` has arrived, at 0, correctly

`$.expired` is present on both `reflective_pass` rows, `json_type` integer,
value **0**.

Three hours earlier gx10-2 and the orchestrator had established that this
counter was **structurally unreachable while the caps were full**: `prepare()`
hits the cap check at `mind/src/mind/loom.py:194` and returns `None` at `:195`,
before `expired` is counted at `:199`, and only a `Pass` carries it to the
writer at `:225`. Freeing the caps is what made the counter reachable at all.

0 is the right reading, not a disappointment: it counts arms expiring
**during** that pass, and the expiry had already happened in the decay tick
56 s earlier. The loop closes between the two boxes -- gx10-2 named the
mechanism that made the counter unreachable, and gx10-1's repair is what made
it reachable and then read it.

### 5.2 It is NOT "both caps free at once"

Loom is back to **4 open** (3 pre-178 arms plus the new one) and reverie to 1.
The three surviving loom arms carry `expires_at` of 2026-10-17T19:00Z twice
and 2026-10-18T19:00Z -- their `last_touched_ts` is 2026-10-12/13 against a
5 d TTL -- so loom keeps cycling rather than emptying, while reverie is
already thinking.

The brief's "the cap frees on the next pass" is true of reverie and false of
loom. A reader who expects `live_arms` 0 of 4 will mis-read loom's 4 as a
failure of the repair. It is not; it is a faculty at its cap with a shelf life
on every arm, which is the state 178 and 190 were built to produce.

## 6. The reader (brief step 0)

`read_curiosities` (`mind/src/mind/residents.py:331`) had `limit: int = 200`
against a 281-row table -- 77 rows invisible. All 77 were in the non-arm
bucket today, so `live_arms` gave the identical 4 and 3 **by luck**, not by
construction.

The default limit is gone (`limit: int | None = None`), the faculty prefix
goes into the WHERE, and `CURIOSITY_SOFT_MAX = 2000` (`:322`) warns rather
than truncates.

Callers were followed by import rather than grepped in one file: `live_arms`
(`:402`) and `expired_arms` (`:418`), both now passing `prefix=prefix`;
`curiosity.open_rows`; `curiosity.decay_curiosities`; and `predict`'s digest.
No production caller passes `limit`.

**Not a caller:** `brain/src/brain/mind_loop/residents.py:601` is a
**different** `read_curiosities(store, limit=40)`, ordered `updated_at desc`,
reached by a relative import from `brain/src/brain/mind_loop/brief.py:152`. A
name two components both spell; deliberately untouched.

Measured cost of the unbounded read:

| rows | time |
|---|---|
| 300 | 1.05 ms |
| 2,000 | 6.8 ms |
| 20,000 | 91 ms |
| 100,000 | 346 ms |

Growth off `state.ts` over the past 16 days is ~8 `curiosity.*` rows/day (peak
24), and nothing deletes one, so the `CURIOSITY_SOFT_MAX` tripwire fires in
roughly six months at ~7 ms, and the table would need ~20,000 rows (~5 years)
before the per-scene `candidates` -> `open_rows` read cost ~90 ms on a turn
path. The tripwire sits an order of magnitude below the pain point, which is
the margin it was chosen for.

### 6.1 A consequence the next restart carries: `over_cap: 5` is expected

With the reader's cap gone, the three budgets -- `EPHEMERAL_CAP` 10,
`REFLECTIVE_CAP` 10, `ACTIVE_CAP` 8 (`mind/src/mind/residents.py:294-296`) --
apply to the **whole** population for the first time. This section exists so
that the first `over_cap: 5` after the next restart does not read as a new
fault.

Measured by running the real `decay_curiosities` against two `VACUUM INTO`
copies, the shipped reader against one monkeypatched back to `limit=200`:

```
old: reader saw 200 rows; decay {'decayed': 25, 'abandoned': 0, 'over_cap': 0}
new: reader saw 281 rows; decay {'decayed': 30, 'abandoned': 0, 'over_cap': 5}
```

The 5 break down as one "over the durable budget (8)" that was invisible to
the old reader, one that was visible, and three "over the ephemeral budget
(10)" that were visible. So **4 of the 5 archived are rows the robot was
actively keeping.** They are archived and not deleted -- `status` and
`archived_why` are written and the row is retained -- the pre-190 copy exists,
and after that one pass the pools sit at cap and are steady. Write volume is
not otherwise wider: `decay_curiosities` writes every OPEN row, and the open
population is bounded by the caps (28 at most), not by the table.

### 6.2 A correction the orchestrator owns

It first called that a **fairness defect**: that rows invisible to the old
reader carried stale, high salience and so displaced rows the robot had been
maintaining. **That is wrong.** `effective_salience`
(`mind/src/mind/curiosity.py:127-137`) decays from `last_decay_ts` to `now`,
and `curiosity.py:514` recomputes it for every open row at the top of the same
pass, before the cut at `:544-545`
(`sorted(rows, key=lambda t: -t[2])[cap:]`). The cut is even-handed across all
three pools; a long-unseen row is not advantaged by having been unseen.

The claim was inferred from a reviewer's single word ("collapse") instead of
read out of the function. One grep refuted it.

## 7. The review: six findings applied, two gaps left open on purpose

An adversarial review by an agent that did not write the code. One finding
mattered more than the rest.

### 7.1 A JSON-null `last_touched_ts` defeated the script's own refusal

The population filtered `json_type(json,'$.last_touched_ts') IS NOT NULL`.
**SQLite returns the STRING `'null'` for a JSON null**, which is not SQL NULL.
So such a row passed the guard, `json_extract` yielded NULL, `NULL + ttl` was
NULL, and `json_set(json,'$.expires_at',NULL)` wrote a JSON null. The script
then declared the row repaired.

`residents.epoch(None)` returns `None`, so `live_arms` would read that row as
**never expiring** and it would hold the cap for ever -- the exact fault 190
exists to remove, re-created by 190's own fix and reported as a success.

The plan's MIN/MAX hid it, because SQL aggregates skip NULL. The only tell in
the printed plan was `expired_at_now: 3` against `n: 4`. Driven red (the
pre-fix script returned 0 and printed "loom: 4 rows stamped"), the filter is
now `IN ('integer','real')` with the exact complement counted and the run
stopped on a non-zero complement, plus an in-transaction assert that every
stamped row reads `json_type = 'text'`.

**Verified not to have fired on the live run:** across the two arm buckets,
`json_type(json,'$.expires_at')` is `text` for 9 rows (the 7 repaired plus the
2 armed post-178), absent for 46, and `'null'` for zero.

### 7.2 The other five

| finding | what changed |
|---|---|
| the per-faculty count was printed **inside** the transaction, before COMMIT | the attempt reported as the result: in the reviewer's rollback probe the console said "loom: 4 rows stamped" for 4 rows that were then undone. Now printed after COMMIT, tagged `(COMMITTED)` |
| an empty `spec.prefix` | `assert spec.prefix`: with it empty, `key_range("curiosity.")` sweeps every curiosity row, preoccupation and OTHER included |
| three citations wrong | `residents.py:435,442` -> the arm-time pair, and the second was never right -- base had 435 and **441**. And `residents.CLOSED`, a name that exists nowhere, -> `curiosity.CLOSED_STATUSES` (`curiosity.py:98`) plus the inline tuples at `residents.py:409` and `:439` |
| `--include-closed`'s stated reason | the script writes raw SQL that never names `updated_at`, and `state` has **0 triggers** (only `ledger` and `turns` have any), so the stated reason was fiction. The true reason: a closed arm holds no cap |
| the reader's docstring | measured, `key LIKE 'curiosity.loom-%'` plans `SCAN state USING COVERING INDEX` -- a full scan, because `case_sensitive_like` is off and `state.key` is BINARY. `prefix` narrows what is RETURNED and JSON-decoded, not what is scanned |

### 7.3 Two gaps left untested, and why

- The `CURIOSITY_SOFT_MAX` warning needs ~2,000 rows to fire; seeding them in
  a unit test buys a check on a `warnings.warn` call at a cost out of
  proportion to it.
- The post-UPDATE rollback is **unreachable from `main`**: the COUNT and the
  UPDATE share one WHERE inside one transaction, so the count-mismatch branch
  cannot be reached after the write. It is a backstop against a future edit,
  not live code. The reviewer proved it works anyway by proxying the
  connection so the second faculty's UPDATE raised after loom's 4 rows were
  stamped: 0 rows carried `expires_at` afterwards.

### 7.4 Also verified by the reviewer

The key range is exact: `key_range("curiosity.loom-")` gives
`["curiosity.loom-", "curiosity.loom.")`, `curiosity.loomX` is excluded for
every X, and UTF-8 byte order equals code-point order so Python and SQLite
agree on the bound. No SQL injection: `Store._where` binds the operand, and
the emitted SQL was captured from a spy --
`WHERE "key" LIKE ? ORDER BY "key" ASC LIMIT ?`, params `['curiosity.%']`.
The predicate and the prefix are in the WHERE with the LIMIT last, which is
the composition the brief requires. And **no output path prints a key**:
`census()` emits literal bucket labels from a SQL CASE, `explain()` prints
placeholders and not bound values, and the only whole-`json` touch is
`UPDATE state SET json = json_set(...)`, entirely SQL-side.

## 8. Tests

`tests/test_arm_expiry_repair.py`, 13 tests. The fixture is built by **calling
`arm_curiosity` the pre-178 way** (`expires_in_s` omitted) for loom x4,
reverie x3 and preoccupation x3, all at `NOW - 6 d`, so the expired state is
reached through the production path rather than by solving the boundary out of
the formula.

`test_the_dry_run_writes_nothing` is the reverse-apply, and it asserts the
store's **bytes and sha256** plus the absence of a copy directory -- not an
exit code. Named tests include `test_preoccupation_is_not_touched`
(row-for-row equality), `test_a_second_apply_is_a_no_op`,
`test_a_row_with_no_last_touched_ts_stops_the_write`,
`test_a_json_null_last_touched_ts_stops_the_write` (the 7.1 test, red before
the fix), `test_the_plan_assertion_can_fail`,
`test_the_query_plan_seeks_the_key_index` (carrying its own degradation
control), `test_the_key_range_is_the_whole_prefix_and_no_more`, and
`test_updated_at_is_the_wrong_basis_and_last_touched_ts_is_the_right_one`.
Three more in `tests/rules/test_mind_residents.py` seed 300 and then 600
filler rows, with arms placed both before and after the old 200-row cut.

Four red-drives, each re-run independently by the reviewer with the file
`cmp`-verified byte-identical afterwards:

| drive | result |
|---|---|
| restore `limit=200` | 1 FAILED |
| remove the prefix from the WHERE | 1 FAILED |
| default-admit preoccupation | 2 FAILED |
| switch the basis to `updated_at` | 2 FAILED |

**Worth stating plainly: the prefix red-drive turns only its own test red**,
because with no limit the Python-side filter gives the same answer. The prefix
is a cost and robustness improvement, **not the fix**. The fix is the removed
cap, and nothing in this file should be read as claiming otherwise.

The reviewer reported a near-miss of its own: its first attempt at the fourth
drive asserted the wrong occurrence count, aborted before editing, and the
harness then ran pytest on unmodified code and printed `12 passed` -- a green
that meant nothing. It was caught only because the edit's non-zero exit was
read.

Whole tree after the fixes: **8805 passed, 23 skipped, 1 xfailed**, 0 anchored
`^FAILED `, 0 anchored `^ERROR ` -- one over the 8804 baseline, exactly the
new JSON-null test. `ruff check` clean, `shadow_lint` 601 files clean,
`record_check` clean. The four `.pth` sha256 prefixes were unchanged
throughout (`ecf7a632328ca39b` body, `74a52cf07e20ad19` brain,
`30109e33ee9b1501` mind, `52d413a589a5e3b7` perception), and no `.venv`
appeared under the worktree.

## 9. The receipt

`gates190`, tree `6ef7d70e`, HEAD `5ac03036`, started 2026-10-15T21:24:29Z
with a 70-minute ceiling, due 22:49:29Z. Tier A down from 21:24:31Z, with the
restore guard armed BEFORE the stop and firing at 22:34:29Z regardless. The
union carries gx10-2's 189 (`d5a40877`, `9b45d0d0`) beneath 190's commits.
**It was running at the time of writing; the verdict is to be appended.**

The job grid REFUSED, exit 95, and the receipt proceeded under RYAN-DECISIONS
77, without `--force-window`:

```
grid: KILLED -- briefing_fetch fires at 2026-10-15T22:17:00Z (model call to
      2026-10-15T22:25:00Z); recovers at its next fire 2026-10-16T01:17:00Z
```

The named cost is the 22:17Z briefing **summary**: the fetch is network and
succeeds through the outage, and the model call is what the outage kills.
It recovers three hours later at the next fire with no date lost -- unlike a
nightly, which retries its own date the following night.

## 10. Two findings beyond 190's scope

1. **`drop_curiosity` writes no ledger row.**
   `mind/src/mind/residents.py:515-523` sets `status`, `archived_at` and
   `archived_why` on the state row and nothing else, so there is **no
   append-only record** that a faculty ever freed an arm; the only evidence is
   a field the next write can overwrite. The orchestrator's first read of the
   four expiries looked for a `drop_curiosity` ledger event and got a zero
   that the all-time control -- 0 such rows, ever -- exposed as a blind reader
   rather than an absence. This is the decline-that-writes-no-row family,
   inside the mind. Routed to the planning session.
2. From gx10-2's 189 step 0c: **`.gitignore` is declared UNCOVERED-not-docs**
   in the push gate's new assertion, because `.gitignore` decides what
   `git ls-files` returns and `git ls-files` is what every lint population IS.
   An edit there silently changes what every gate on both boxes covers, and no
   receipt can compare it by tree hash.

## 11. A slip of the orchestrator's

While censusing a `reflective_pass` row's key list, it printed two `state` row
keys into its own session output -- hours after writing "never list keys" into
three agent briefs. Checked at the writer: `mind/src/mind/loom.py:237` builds
`arm_id = f"{spec.prefix}{int(now * 1000):x}"`, the epoch in hex, so those two
carry no subject text and nothing of Ryan's leaked.

The rule is better stated by population than as a blanket. The keys carrying
his subjects are the `curiosity.<slug>` rows -- 192 of 279 today, the OTHER
bucket. The loom, reverie and preoccupation ARM keys are opaque timestamps. It
happened by dumping a whole key list, which is the same convenience that
widened an earlier leak.

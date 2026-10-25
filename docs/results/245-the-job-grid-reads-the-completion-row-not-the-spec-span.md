# 245: the job grid reads the completion row, not the spec span

Box gx10-2, 2026-10-25. Brief
`docs/tasks/245-the-job-grid-reads-the-completion-row-not-the-spec-span.md`
(planning, 2026-10-22, on gx10-1's gates241 cost line). Serves none: an
operational tool, as 187 was, so no `personality.md` row moves and section
14's rule is read rather than applied.

**The fault, reproduced here before it was fixed.** Asked at 10:04Z on
2026-10-22, the grid names `nightly_window` as in flight to 11:55:00Z and
kills it. It had fired at 08:45:00.000Z and finished at 08:46:08.089Z —
**68.1 s of an 11,400 s cap** — so the call it was protecting had been over
for an hour and eighteen minutes. The grid read the job's declared span and
never the row one query away. Under Ryan's 2026-10-15 ruling the grid prints
and never holds (189 removed the exit-95 hold outright), so the line costs
nothing operationally and misleads every reader of a cost line.

## 1. Step 0: the premises, and the one that does not reproduce

| premise | reading |
|---|---|
| where the span's end comes from | `tools/job_grid.py:692` (blob `64a2c738`), `until = started + span_s`. Always the spec. **That line number is post-fix**: it is where the spec span is still computed, before the row is consulted. |
| does the grid read the store today | **No. It opens no store at all** — 245 adds the first store read to this tool. |
| what the completion row carries | `last_start`, `last_end`, `last_status`, `running_pid`, `wall_cap_s` |
| do the grid's names match the store's keys | Yes, and that is what makes the lookup possible at all. |
| `boundary_0400` vs the briefing | same shape, different declaration site |

**THE BRIEF'S "THE JOB'S NEWEST COMPLETION" DOES NOT REPRODUCE, AND THE
DIFFERENCE MATTERS.** `jobs` is **keyed, one row per job, and is not a run
history**: `brain/src/brain/store/schema.sql:210` (blob `4b59693b`) declares
`key TEXT NOT NULL UNIQUE`, and `brain/src/brain/scheduler/ledger.py:1-16`
says it in those words ("the Hexapod store already has the table this
replaces... keyed, one row per job, not a run history"; the history goes to
`ledger` with `source = "scheduler"`, which nothing reads back). So there is
exactly one completion and it is overwritten in place by every start, end,
skip and misfire. "Newest" is vacuous, and the rule has to be the single
row's `last_end` admitted only when it is at or after the fire — which is
what step 2's third arm asks for anyway. Nothing here can look further back
than the last run, and the code says so rather than reading as though it
could.

**The names match through one writer.** `nightly_window` is
`scheduler/nightly.py:71` (`WINDOW_JOB`); `briefing_fetch` is registered in
code at `integrations/supervisor.py:296`; `boundary_0400` and
`prefix_rewarm` are declared in `jobs.yaml:88,106`. Both routes land on one
row through `ledger.py:153`, which writes `key=name`. So the store key **is**
the grid's `job.name` for both jobs in the fault — and a mismatch would have
failed silently into the spec span, which is why it is asserted and not
assumed.

**A refinement the brief does not state, forced by the writer.**
`last_status` holds one of **seven** values — `running`, `success`, `error`,
`skipped`, `misfire`, `held`, `unavailable` (`ledger.py:50-54`, `:60`, `:79`; blob `c7fde52e`) — and
`held`/`skipped` move `last_end` without moving `last_start`
(`ledger.py:56-57`, same blob). Section 3 says what the code does with each.

## 2. Step 1: the span ends where the row says it ended

For a fire at or before `now`, `completed_end` (`tools/job_grid.py`) returns
the row's `last_end` under three conditions, and the spec span stands
otherwise:

- **`last_end` at or after the fire.** The row is overwritten in place, so an
  older `last_end` is the *previous* run's and says nothing about this fire.
  This is also what makes a `running` row safe without naming it: a job still
  running carries the previous run's `last_end`, which fails the test.
- **`last_end` not in the future.** A stamp after `now` is a clock
  disagreement or a bad row, and the one thing it must not do is lengthen a
  span.
- **`last_status` is not consulted at all.** The grid's question is whether a
  model call is still in flight, and a job that ended with `error` or
  `unavailable` is as finished as one that ended with `success`. Reading the
  status here would hold the span open over a failed job for the rest of its
  cap — **245's own false refusal in a new costume**.

**It can only ever shorten, and that is provable rather than hoped.** A fire
is listed only while `until > now`, and `completed_end` refuses a `last_end`
after `now`, so `done < until` always. A grid that could *lengthen* a span
would be a new way to refuse a clean window.

**Only an in-flight fire is closed early.** A fire still to come has no row
that could speak for it; its span stays the prediction it is.

The line names which clock closed it, because `ran ... to ... (completed)`
and `can be in flight to ... (spec)` are different claims and the whole fault
is a reader being told the second while the first was true. `KILLED` carries
the same word.

### The measurement, both ways, on gx10-2

Asked at 10:04Z with the 2026-10-22 row present:

```
grid: store .../jobs-fixture.sqlite3, 1 job row(s) read
grid: KILLED -- briefing_fetch fires at 2026-10-22T10:17:00Z ... (spec)
grid: REFUSED -- briefing_fetch ... earliest clean start 2026-10-22T11:03:00Z
```

The nightly is not a casualty and is not listed in flight at all, because its
span ended before `now`. The same command with no store reproduces the
original fault verbatim, naming `nightly_window ... to 2026-10-22T11:55:00Z`
as killed. (The window here is 70 min + 15 min margin, which is mine and not
necessarily gates241's; the nightly/briefing contrast does not depend on it.)

## 3. Step 2: the arms

`tests/test_job_grid.py`, **62 arms in the file, 13 of them 245's**, all
green. Seven are red against the pre-245 behaviour, checked by disabling only
`completed_end` and re-running: `test_THE_20261022_SHAPE_...` and all six
`test_EVERY_TERMINAL_STATUS_...` parameters fail, which is the red-first the
fix needs. The other six assert the **spec** path and pass either way —
that is what makes them controls rather than duplicates:

- `..._THE_20261022_SHAPE_READS_CLEAR_OF_THE_NIGHTLY_AND_NAMES_THE_BRIEFING`
- `..._A_FIRE_WITH_NO_COMPLETION_ROW_STILL_READS_ITS_SPEC_SPAN` (187's arm)
- `..._A_COMPLETION_OLDER_THAN_THE_FIRE_DOES_NOT_CLOSE_IT` — **the dangerous
  direction**: 245's fault costs a reader a false line, while closing a span
  on yesterday's stamp would take an outage over a live model call.
- `..._A_RUNNING_ROW_CARRIES_THE_PREVIOUS_RUNS_END_AND_SO_CANNOT_CLOSE_IT`
- `..._A_COMPLETION_IN_THE_FUTURE_IS_REFUSED_rather_than_extending_a_span`
- `..._EVERY_TERMINAL_STATUS_CLOSES_THE_SPAN_because_the_call_is_over`
  (parametrised over all six terminal statuses)
- `..._NO_STORE_IS_NOT_A_REFUSAL_AND_LEAVES_TODAYS_VERDICT`
- `..._REPORT_READS_NO_STORE_UNLESS_IT_IS_GIVEN_ONE`

The fixture builds `jobs` in the schema's own columns and is **never named
`hexapod.db`**: gx10-2 has no store and must never have one, so a fixture
borrowing the name would be the file the rule is about.

## 4. Two things found on the way, neither in the brief

**4.1 A live default in `report()` would have made the whole file
box-dependent.** The first cut defaulted `report(store=...)` to
`~/.local/share/hexapod/hexapod.db`. Every arm in `tests/test_job_grid.py`
calls `report()` without a store, so on gx10-1 all of them would have read
whatever `jobs` rows that box happened to hold, and the suite would pass or
fail by which box ran it — **269 step 7's fault exactly**, a contract test
depending on which producers a box runs. The live default now lives in
`main()` alone, because the CLI is the one caller that means "this box, now",
and `test_REPORT_READS_NO_STORE_UNLESS_IT_IS_GIVEN_ONE` pins it. The two
boxes differ precisely here, which is what made it worth catching before the
push rather than after.

**4.2 An existing arm named a reader that no longer exists.**
`test_THE_IN_FLIGHT_LINE_IS_MACHINE_READABLE_for_the_receipts_force_header`
said `four_gates.sh` lifts the line "into its `--force-window` header with
`sed -n 's/^grid: IN FLIGHT -- //p'`". There is no such sed:
`--force-window` has been **accepted and ignored** since RYAN-DECISIONS 77
(`four_gates.sh:617`, blob `4491fb0c`; task 189 removed the hold), and the only prefix the
gate lifts is `KILLED --` (`:1055`). The arm is kept and its docstring
corrected, because `:1008` echoes the **whole** grid block into the receipt,
so the prefix is still what a reader of a receipt scans for — a weaker
contract than the docstring claimed, and the real one. This is the family
274 step 6 spent its time on: a citation that was true when written and was
not re-read after the thing it cited was deleted.

**Why the added words are safe on the `KILLED` line.** `four_gates.sh:1055`
strips the prefix and passes the remainder through verbatim without parsing
it, so `(model call to ..., completed)` rides onto the verdict line as extra
information. 163 arms across `tests/test_four_gates.py` and
`tests/test_window_receipt.py` pass unchanged.

## 5. The first live reading, and what it bounds (gx10-1, 2026-10-25 11:31Z)

gx10-1 ran origin's `job_grid.py` (blob `64a2c738`) against its live store
**before arming anything**, as a copy outside the tree with
`--window-minutes 90 --repo /home/ryan/Repos/Hexapod` and the store default
applying, at **11:31:39Z**:

```
grid: store /home/ryan/.local/share/hexapod/hexapod.db, 980 job row(s) read
```

Exit 0, grid CLEAR. **980 rows, not the 1 of every fixture here** — the read
scales and `mode=ro` against the live WAL store with the brain writing to it
reads clean, which is the path no fixture could exercise on a box with no
store.

**The reading that bounds the fix, and it narrows a sentence of mine.**
**THIS IS A SIMULATED ARM AND NOT A RECEIPT HEADER** (`--at
2026-10-25T11:50:00Z`); no receipt had been taken, and presenting it as one
would be citing something that has not happened. The real header follows
gx10-1's arm after 13:25Z and is owed below. The simulation printed:

```
KILLED -- briefing_fetch fires at 2026-10-25T13:17:00Z
  (model call to 2026-10-25T13:25:00Z, spec)
```

with the `briefing_fetch` row, read read-only at **11:32:20Z**, holding
`last_start 2026-10-25T10:17:00.000Z | last_end 2026-10-25T10:20:05.150Z |
success`. `(spec)` is correct by this file's own first condition: the fire
under consideration is in the FUTURE, so `last_end` necessarily predates it,
and the previous run's 3 m 05 s says nothing about the next run.

The consequence is worth stating plainly, because it is easy to overclaim:
**for a receipt armed BEFORE a fire — the common case — 245 changes
nothing.** `last_end` is definitionally older than a fire that has not
happened, so the projected span stays the spec. The fix changes the reading
only for a fire ALREADY IN PROGRESS at the moment the grid is asked, which
is the gates241 shape it was written for. Section 2 said this already ("only
an in-flight fire is closed early"); it is repeated here against a live
reading because a cross-box message of mine put it more broadly than the
code does, and the broader version is the one a reader would have carried
away.

**A finding about this tool, from gx10-1 running it wrong first.** A copy of
`job_grid.py` placed in a scratch directory resolves `JOBS_YAML` relative to
**itself** — the root is derived from the file's own location, which is the
right rule for the tool in its tree and the wrong one for a copy of it — and
exits **95 with `REFUSED -- unreadable grid`**. Read as an exit code alone
that is indistinguishable from a store failure on a box that has a store.
`--repo` is the fix and exists for this. What told the two apart was
**printing stdout instead of trusting the exit code**, which is the same
lesson as a VOID that is not a red: the number says a run did not succeed
and never says why.

## 6. What is owed, and from where

The live confirmation of the other half — a real in-progress fire closed at
its row, with a `(completed)` line in a **real** receipt header, which
section 5's reading is explicitly not — is **gx10-1's**, after its arm
following 13:25Z:
gx10-2 has no store, so every reading here is against a fixture built from
the schema and the writer. The deployment needs nothing: `four_gates.sh`
calls `job_grid.py` without `--store`, so the CLI default applies, and on
gx10-2 the absent store leaves exactly today's verdict.

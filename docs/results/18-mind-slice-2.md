# Task 18: mind slice 2, the nightly window and the reflective faculties

Results for `docs/tasks/18-mind-slice-2-nightly-and-faculties.md`. Raw output,
scripts and derived tables under `bench/18/`; anything over 5 MB stays on the
box under `~/bench-archive/18/` with its sha256 recorded here (CLAUDE.md, the
2026-09-07 rule).

Box `gx10-1`, repo at `739d7fe` when Part A began, 2026-09-07 ~03:00Z. Five
sessions worked this slice in parallel: Part A (the window and the pool),
Part B (becoming, rituals, episodic, people, intentions), Part C (predict and
the reflective faculties), Part D (briefing and music), Part E (the deferred
fold). Part A landed first because it is the interface the others build
against; it is written up in full below and the rest fill in as they land.

No unit was restarted by Part A. `uv run python -c "import brain.app"` and
`import mind` pass after every edit, which is the check the brief asks for in
place of a restart.

---

## Part A: the nightly window as a pool

### A.1 The interface, published first

`mind/nightly.py` and `mind/faculties.py` were written in the first ten
minutes of the pass and left unchanged in shape afterwards, so Parts B, C and
D could import them while Part A finished the pool. The contract, verbatim:

```python
from mind.nightly import Digest, Faculty, register

@dataclass(frozen=True)
class Faculty:
    name: str
    run: Callable[[StoreLike, Digest | None, date], dict]
    timeout_s: float = DEFAULT_TIMEOUT_S      # 900.0
    deps: tuple[str, ...] = ()
    tier: str = "a"                           # "a" | "b"
    priority: int = 2                         # 2 nightly, 1 ambient
    order: int = 100                          # position in the rules' s1.2 table

def register(f: Faculty) -> None: ...         # appends to FACULTIES, idempotent by name

FACULTIES: list[Faculty]                      # the registry
def registry() -> list[Faculty]: ...          # it, in run order
```

`run(store, digest, target_date) -> dict`. `store` is task 14's `StoreLike`
Protocol (`mind/common.py`, the contract's four methods); `target_date` is a
`datetime.date`; the return is a **JSON-serialisable** outcome dict, because
it crosses a process boundary and lands in the `jobs` row and in
`/health.nightly` — no objects, no datetimes, no sets. `run` must be
importable by name in a fresh interpreter (a module-level function, not a
closure): the pool spawns.

Two departures from the brief's literal text, both cosmetic:

* `order` carries a default (`100`, "unplaced, after every placed one"). A
  dataclass field after defaulted fields must have one. `mind/faculties.py`
  fills in the table's number for any faculty registered without one.
* the forward reference `"Digest | None"` is written unquoted. `Digest` is
  defined above `Faculty` in the same module, so the quotes were only a lint
  finding (`UP037`); the type is identical.

`Digest` is the context object:

```python
@dataclass
class Digest:
    target_date: date                     # never date.today()
    data: dict[str, Any] = {}             # becoming's digest, s4.3's eight fields
    gateway: Any = None                   # the model handle, tier/priority forced
    tier: str = "a"
    priority: int = 2
    upstream: dict[str, dict] = {}         # outcomes of the faculties that already ran
    gaps: dict[str, str] = {}              # {dep: why it is missing}
    def get(self, key, default=None): ...
```

**`mind/faculties.py`** is the assembly. It imports each engine module inside
`try/except ImportError` — `becoming, rituals, episodic, people, intentions,
predict, loom, reverie, replay, preoccupation, belief, briefing, music` — and
calls each module's `register_faculties()` if it has one. A module that is not
written yet is skipped with a logged reason, readable at
`/health.nightly.skipped` and from `mind.faculties.skipped()`. An engine opts
in with:

```python
from mind.nightly import Faculty, register
from mind.faculties import ORDER

def register_faculties() -> None:
    register(Faculty(name="rituals", run=_nightly, timeout_s=90.0,
                     deps=("becoming",), order=ORDER["rituals"]))
```

`ORDER` is the rules' own sequence — s1.2 by clock (opinions 10, things 20,
becoming 30, correspond 70, the reflective faculties 80-90, briefing and music
94-96) refined by s4.4's `RUN_ORDER` for what used to run inside becoming's
pass (lived 40 … self_intentions 60). Gaps in the numbering are deliberate.

### A.2 The pool, and why a process per faculty

**`multiprocessing.Process` per faculty, `spawn` context, one `Pipe` each —
not `concurrent.futures.ProcessPoolExecutor`.** The reason is the timeout. The
rules' per-job hard timeout is a *kill*: "1800 s, then SIGTERM the process
group, 5 s grace, SIGKILL, 10 s wait; exit 124 recorded"
(`scheduler.py:34,255-258,262-281`), and becoming's children carry the same
shape at 900 s (`becoming.py:307-322`) for a recorded reason — "launchd won't
start a second copy while one is still running, so an infinite hang would
block EVERY future nightly run".

`ProcessPoolExecutor` cannot express that. `future.result(timeout=)` gives up
*waiting*; it does not stop the work. The worker keeps the CPU and the pool
slot; `shutdown(cancel_futures=True)` cancels only futures that have not
started; and killing the worker by hand poisons the executor — every other
pending future raises `BrokenProcessPool`. A per-faculty timeout that killed
the pool would be exactly the tree kill D1 says to stop doing.

So the mechanism is:

| step | what happens |
|---|---|
| start | `ctx.Process(target=_child, args=(pipe, store_factory, faculty, digest, gaps, upstream, target_date))`, `spawn` |
| wait | the parent polls the pipe until `now + faculty.timeout_s` |
| finish | the child sends `("done", ok, outcome, digest)`; state `done` or `failed` |
| timeout | the parent stops waiting and calls `_terminate`: `terminate()` (SIGTERM), `join(5)`, `kill()` (SIGKILL), `join(10)`; state `timeout`, exit code **124** |
| death | the child exits without sending: state `failed`, the exit code on the row |

`_terminate` signals **one** child. The pool, the brain and the other
faculties are untouched — the property the brief asked to be chosen for.

`spawn` rather than `fork` because the brain is an asyncio process with
threads (the gateway's httpx client, the store's writer): forking one of those
inherits locks held by threads that do not exist in the child. The tests use
`fork` (`NightlyPool(start_method="fork")`) so a faculty defined in the test
file needs no pickling; the kill under test is the same real signal to a real
process either way.

**The store in a worker.** The pool is given a picklable zero-argument
`store_factory`; each child calls it once and opens its **own** connection to
the same SQLite path (`brain.scheduler.nightly.StoreFactory`, a frozen
dataclass over the path). WAL and a 5 s busy timeout are already set by
`Store.open`, which is what makes several faculties writing at once safe.

**Pool size** (`BRAIN_NIGHTLY_POOL`, default 2) is how many children may be
alive at once, not an executor's worker count, so a killed faculty frees its
slot the moment it dies. Ordering is a small DAG scheduler: a faculty starts
when there is capacity **and** every name in its `deps` has reached a terminal
state. With `size=1` the window is exactly the registry's order.

**Dependencies and the gap.** A dep that failed, timed out, was skipped with
no outcome, or was never registered at all does **not** skip the night. It
puts a line in `digest.gaps`, the faculty runs with what exists, and the gap
is copied onto the faculty's outcome and its `jobs` row. That is D1's missing
"dep failed policy": today an `after:` guard that fails makes becoming write
`skipped` and not run at all, and the boot catch-up will not retry it until
the next restart.

### A.3 The target date, and the rule it comes from

> The service day that just ended. Task 11's `boundary_0400`
> (`brain/src/brain/scheduler/jobs.yaml`, `cron: "0 4 * * *"`;
> `docs/rules/brain-core.md` s9 D9) makes **04:00 local** the day boundary, so
> the service day runs [04:00, 04:00). A window that starts at 01:45 on the
> 8th is still inside the service day that opened at 04:00 on the **7th**, and
> the 7th is the day being summarised — "a 3am-the-next-morning run summarizes
> the day that just ENDED, not the empty new one" (`becoming.py:62-77`,
> 2026-06-10).

`mind.nightly.target_date_for(at)` is the one place it lives: local hour < 4 →
yesterday's calendar date; hour ≥ 4 → today's. It is computed **once at window
start** and handed to every faculty as the third argument — no faculty reads a
clock. That closes both extraction bugs:

* **D2**, the wall-clock-relative day: the date comes from the window's own
  *scheduled* fire, via `Scheduler.previous_fire`, not from the clock at
  handler time. A coalesce catch-up that boots at 09:12 asks the cron when the
  window should have started (01:45), and gets the 7th — not the 8th.
* **D3**, children ignoring the digest date: `people`, `rituals review`,
  `integrate_intents`, `lived mine` and `intentions mint-from-lived` all took
  wall-clock `now`. Here there is no `now` to take; `target_date` is a
  parameter and `Digest.target_date` carries it a second time.

The one-shot job (`BRAIN_NIGHTLY_ONCE_AT`) has no cron to look back at and
uses the rule against its own arming instant, which names the service day that
is ending — the same day 01:45 would target when armed at 22:30 or at 02:00.

### A.4 The stamping shape

One `jobs` row per **(faculty, target date)**, keyed

```
nightly:<faculty>@<YYYY-MM-DD>          nightly:becoming@2026-09-07
```

using the columns the table already has: `schedule` = the window,
`after_guards` (the row's json column) = the whole outcome record,
`last_start` / `last_end` = the faculty's own instants, `last_status` ∈
{`success`, `error`, `timeout`, `skipped`}, `wall_cap_s` = the timeout it was
killed at. `docs/contracts/store.md` records it (section "`jobs` rows the
nightly window writes (task 18)").

Rows, not columns, for three reasons: no migration is needed (0008 belongs to
Part B, and two agents editing one migration is how a slice loses a night); a
*row* is what "did this faculty finish this date" already is, asked of the
table that answers it for every other job; and a `target_date` column would
make `key` non-unique, which the schema forbids (`key TEXT NOT NULL UNIQUE`).

`last_status == "success"` is the resume guard. **Every terminal state is
stamped**, not just success: a timeout that left no row is indistinguishable
from a faculty that never started, and the gap is what the next night has to
see. `stamped()` / `missing_for()` read it; `resume=True` (the default) makes
the pool skip an already-successful faculty and record it `skipped` with
"already done for this target date".

**A restart mid-window resumes on the same target date**, and it is a
*separate mechanism* from the boot catch-up, deliberately:

| the brain was | mechanism | why |
|---|---|---|
| down at 01:45 | `misfire: coalesce` + boot catch-up (task 11 D9, s10 line 202) | the fire was missed; run it once, on the missed fire's target date |
| killed at 03:10 | `nightly_resume`, armed by `NightlyWindow.attach` | the boot catch-up **refuses** this case — killed-mid-run guard, "fan-out is non-atomic, do not wholesale re-run" (ops-6, 2026-06-09) — and the rules doc says to keep that guard because "becoming has its own resume" |

`nightly_resume` is its own job, with neither `cron` nor `every_s`, armed by
`schedule_in(RESUME_JOB, 90 s)`. It has to be: `Scheduler.start` calls `arm()`,
which recomputes the next fire of every cron job, so a `schedule_in` on the
window job placed at attach time (attach is necessarily before start) is
overwritten by the window's own 01:45. A job with no schedule of its own is
left alone by `arm` — which is what task 12 Part D built `schedule_in` for.

### A.5 Tier, priority and the yield rule

The window's calls are **Tier A at priority 2** by default (the gateway
contract's "0 interactive, 1 ambient, 2 nightly") and **Tier B at priority 1**
for the taste verdicts and predict, declared per faculty (`tier=`,
`priority=`). This is new design, not a port: D5 records that "there is no
per-call tier and no priority field anywhere" today.

A spawned faculty cannot hold the brain's `ModelGateway` — it is an async
httpx client on the brain's loop, and, more to the point, **the yield rule
lives on that object**. So the call is an RPC:

```
faculty (child)          pool (parent thread)                brain loop
  digest.gateway
    .complete_json() --> ("call", req) --> gateway_caller --> ModelGateway
                                            run_coroutine_threadsafe   .complete_json
  <-- ("reply", ok/held/error) <-------------------------------------------
```

`GatewayProxy` forces `tier` and `priority` from the `Faculty` onto every
request, so a faculty cannot promote itself out of the hold.
`ModelGateway._check_ambient_hold` keys on tier and priority rather than on a
registry (task 14 Part D.10, defect D-D1), so a window faculty is held exactly
as the appraiser and the history summariser are, with nothing to be left off.
A hold arrives in the child as `mind.nightly.GatewayHeld`; a faculty catches it
and records "held" in its outcome. **Tested**:
`test_the_ambient_hold_blocks_a_window_faculty_tier_a_call` puts a real
`SpeechHold` on a real `ModelGateway`, holds it, and asserts the faculty's
call comes back `GatewayHeld` with the reason on the row — no socket is
opened, because the refusal happens before one is.

### A.6 Health

`GET /health` gains `nightly`:

```json
{"enabled": true, "window": "01:45-04:45", "target_date": "2026-09-07",
 "faculties": [{"name": "becoming", "state": "done", "started": 1.7e9,
                "ended": 1.7e9, "ms": 812.4, "outcome": {...},
                "tier": "a", "priority": 2, "exit_code": 0, "detail": ""}],
 "next_window": "2026-09-09T01:45:00-07:00",
 "armed": null, "pool": 2, "timeouts": {}, "gateway": true,
 "skipped": {"loom": "not importable: No module named 'mind.loom'"},
 "last": {"window": ..., "target_date": ..., "started": ..., "ended": ...}}
```

It reads the live run when there is one and the **stamps** otherwise, so a
brain restarted after the window still reports the night that ran
(`test_health_reads_the_stamps_after_a_restart`).

### A.7 The tests

`tests/rules/test_nightly.py` (29) and `tests/rules/test_nightly_week.py` (11),
plus `tests/rules/test_scheduler.py` (42) unchanged and still passing: **82
passed in 16.1 s** (`bench/18/partA/pytest.txt`). Nothing sleeps for a
schedule; `FakeTime` is the scheduler's clock and the two process tests wait on
a real child.

**The week** (`test_the_week`), `FakeTime` from 2026-09-07 01:00 local,
`catch_up=False`, four registered faculties — `opinions` (order 10),
`becoming` (30, deps `opinions`), `people` (50, deps `becoming`), `predict`
(80, Tier B priority 1):

| night (window ran) | target date | opinions | becoming | people | predict |
|---|---|---|---|---|---|
| 2026-09-07 01:45 | **2026-09-06** | done | done | done | done |
| 2026-09-08 01:45 | **2026-09-07** | done | done | done | done |
| 2026-09-09 01:45 | **2026-09-08** | done | done | done | done |
| 2026-09-10 01:45 | **2026-09-09** | done | done | done | done |
| 2026-09-11 01:45 | **2026-09-10** | done | done | done | done |
| 2026-09-12 01:45 | **2026-09-11** | done | done | done | done |
| 2026-09-13 01:45 | **2026-09-12** | done | done | done | done |

Every faculty saw exactly its night's target date (`engines.seen[name] ==
targets` for all four), every faculty of every night is stamped `success` on
its own date, and the digest becoming wrote reached `people` with the right
day on it (`"the day of 2026-09-12"`).

The other nights, each its own test:

| scenario | what is asserted |
|---|---|
| brain down at 02:00, boots 09:12 | `should_catch_up` is true (`misfire: coalesce`, task 11 D9); the window runs once; **target date 2026-09-07**, not the 8th; the `nightly_window` row ends `success` |
| a faculty times out | `becoming` → `timeout`, exit 124; `opinions`, `people`, `predict` still `done`; `people`'s row carries `gaps.becoming = "timeout: …"`; `becoming` is not stamped `success` |
| the same date armed again | the three that finished are `skipped`, only `becoming` is attempted; nothing re-integrates |
| restart mid-window (03:10) | boot catch-up is **refused** (killed-mid-run guard); `nightly_resume` is armed instead; only `people` runs, on the same target date; it ends stamped |
| night already complete | no resume is armed |
| outside the window | no resume is armed |
| dependency failed | `becoming` → `failed`, `people` still `done` with `gaps.becoming` on its row and in its `Digest` |
| `BRAIN_NIGHTLY_ONCE_AT=22:30` | exactly one window, at 22:30, targeting the day that is ending; no re-arm afterwards |
| a timeout, for real | `hang()` in its own forked child, timeout 0.5 s → SIGTERM, `timeout`, exit 124, row `last_status = "timeout"`; the faculty behind it still runs |
| a child that dies (`SystemExit(3)`) | `failed` row, the window carries on |
| tier and priority | becoming's call goes out `("a", 2)`, predict's `("b", 1)` |
| the hold | a held Tier A call raises `GatewayHeld` into the faculty; the outcome carries the reason |

Ten more hold the target-date rule itself as a table (01:45, 03:15, 03:59,
04:00, 04:45, 23:30, 00:01, 14:00, and a DST spring-forward and fall-back
morning), the registry's idempotence and ordering, `assemble()` skipping a
module that is not written yet, and the knob parsers.

### A.7b The registry, live

The interface held: Parts B and C registered against it without a change to
it. `mind.faculties.assemble()` at 2026-09-07 ~04:20Z, with Parts B and C
landed and Part D not yet:

| order | faculty | tier | priority | timeout s | deps |
|---|---|---|---|---|---|
| 30 | `becoming` | a | 2 | 900 | opinions, daily_digest |
| 42 | `mood_integrate` | a | 2 | 900 | becoming |
| 50 | `people` | a | 2 | 900 | becoming |
| 52 | `rituals` | a | 2 | 900 | becoming, people |
| 54 | `intentions` | a | 2 | 900 | becoming |
| 56 | `episodic` | a | 2 | 900 | becoming, people, rituals |
| 58 | `concepts` | a | 2 | 900 | becoming, episodic |
| 60 | `self_intentions` | a | 2 | 900 | becoming, episodic |
| 80 | `predict` | b | 1 | 120 | — |
| 82 | `loom` | b | 1 | 60 | — |
| 84 | `reverie` | b | 1 | 60 | — |
| 86 | `replay` | b | 1 | 60 | — |
| 88 | `preoccupation` | b | 1 | 60 | — |
| 90 | `belief` | a | 2 | 60 | — |

Every one of the fourteen survives `pickle.dumps`/`loads`, which is the
precondition the spawn path needs (`run` must be importable by name in a fresh
interpreter). Checked directly, not inferred.

A wiring smoke test with a real `Store`, a real `Scheduler` and the real
registry registers `['nightly_window', 'nightly_resume']`, reports
`window 01:45-04:45`, `next_window 2026-09-08T01:45:00-07:00` and the fourteen
faculties, and builds `StoreFactory(path=...)` with `start_method spawn`.
(Asked at 01:44, `health().target_date` is the *previous* night's date: the
last fire of the window job was yesterday's 01:45. That is the rule answering
correctly, not an off-by-one — a minute later, after the fire, it is the 7th.)

`skipped: {"briefing": "not importable: …", "music": "not importable: …"}` —
Part D's two, absent without an error, which is the behaviour A.1 promised.
Note `becoming`'s `opinions` and `daily_digest`: neither is a registered
faculty (they are outside the window today, s1.2), so every night records them
as gaps on becoming's row rather than skipping the night. That is D1 working
as designed, and it is the first thing Part D or a later slice would close by
registering them.

`assemble()` also catches non-`ImportError` failures (a `SyntaxError` in a
module being written in another session, say) and records them as
`"import failed: …"`, for the same reason: the window is worth more than any
one faculty.

### A.8 Knobs

All in `deploy/brain.env.example` under "THE NIGHT (task 18 Part A)".

| knob | default | what it does |
|---|---|---|
| `BRAIN_NIGHTLY` | `1` | one gate: `0` registers no job, `/health.nightly` says `enabled: false` |
| `BRAIN_NIGHTLY_WINDOW` | `01:45-04:45` | local `HH:MM-HH:MM`; the start is the cron line, the span sizes the job's wall cap (span + 600 s) |
| `BRAIN_NIGHTLY_POOL` | `2` | faculties alive at once |
| `BRAIN_NIGHTLY_TIMEOUTS` | — | `name=seconds,name=seconds`, per-faculty overrides |
| `BRAIN_NIGHTLY_RESUME` | `1` | arm the mid-window resume on attach |
| `BRAIN_NIGHTLY_GATEWAY` | `1` | let faculties make model calls; `0` is the deterministic night |
| `BRAIN_NIGHTLY_ONCE_AT` | — | local `HH:MM`: one window tonight, then never again. Part F's arming, console-free |

The target date is **not** a knob.

### A.9 Files

| file | what |
|---|---|
| `mind/src/mind/nightly.py` (new, 967 lines) | `Faculty`, `Digest`, `register`/`FACULTIES`, `target_date_for`, the stamp helpers, `GatewayProxy`, `NightlyPool`, `inline_runner` |
| `mind/src/mind/faculties.py` (new, 149) | `ENGINE_MODULES`, `ORDER`, `assemble()`, `skipped()` |
| `brain/src/brain/scheduler/nightly.py` (new, 530) | `NightlyConfig`, `StoreFactory`, `gateway_caller`, `NightlyWindow` (jobs, target date, attach, resume, health), `build_nightly` |
| `brain/src/brain/scheduler/__init__.py` | additive re-exports |
| `brain/src/brain/app.py` | four additive edits: `self.nightly`, `_build_nightly()`, the lifespan attach, `/health.nightly` |
| `deploy/brain.env.example` | the night's knobs |
| `docs/contracts/store.md` | the `nightly:<faculty>@<date>` row shape |
| `tests/rules/test_nightly.py`, `tests/rules/test_nightly_week.py` (new) | 40 tests |
| `bench/18/partA/pytest.txt` | the run |

### A.10 Differences from the brief and the rules

1. **`order` has a default**, and the forward reference is unquoted. Cosmetic;
   A.1 records both.
2. **The resume is its own job** (`nightly_resume`), not a re-arming of
   `nightly_window`. `Scheduler.start`'s `arm()` would overwrite the latter.
   A.4 records why.
3. **The gateway reaches a faculty as a proxy over its pipe**, not as an
   object in the child. The brief says "expose the pool's gateway handle to
   faculties via the digest/context object"; it is exposed as
   `digest.gateway`, and the handle is a proxy because the yield rule lives on
   the parent's gateway and a child with its own client would be exactly the
   unheld second consumer defect D-D1 caught.
4. **The window is one scheduler job, not one job per faculty.** The
   per-faculty rows exist (the stamps) but they are records, not schedule
   entries: a faculty's schedule is its `order` and its `deps`, which is what
   D1 asks for.
5. **The 04:45 end is advisory.** Nothing kills the pool at 04:45; the job's
   wall cap (span + 600 s) is the backstop, and each faculty's own timeout is
   the real bound. A window that legitimately runs to 04:45 must not be
   recorded as a timeout.
6. **The `jobs` stamps are never pruned** — there is no delete in the store's
   four methods. Fourteen faculties a night is ~5,000 rows a year, which is
   small, but a console listing `jobs` should filter the `nightly:` prefix.
   Open item, recorded in `docs/contracts/store.md`.
7. **The timeout is tested twice**: once against a real forked child (the
   signal, the exit code, the survival of the others) and once with a runner
   that reports a timeout without spawning (the window's behaviour around one,
   over the fake week). Neither alone would cover both halves.
8. **`inline_runner`** exists as the tests' seam and as a no-spawn fallback.
   It has no timeout — a faculty that hangs under it hangs the window — which
   is stated in its docstring and is exactly why the shipped path spawns.
9. **Not verified on the box.** Part A ran no window against the real store
   and no faculty against a real model call: no faculty modules existed while
   it ran (`assemble()` skipped all thirteen), and the brain was not restarted.
   The live window is Part F.
10. **`make lint` is not clean repo-wide while the other parts are in
    flight.** At 04:25Z it reported 9 findings, all in Part C's files
    (`mind/loom.py`, `predict.py`, `replay.py`, `residents.py`, `reverie.py`:
    unused imports, two long lines, one import block). Every file Part A owns
    passes `ruff check`.

### Pre-night state

Read off the code and the box at **2026-09-07 04:55 UTC (2026-09-06 21:55
local)**, tree `fc2d6c4` (Parts A-E checkpointed) plus this pass's ledger-source
switch in the working tree. Nothing was restarted to produce it; every line
below is from the source, the shipped defaults, `/home/ryan/.config/hexapod/brain.env`
and a read-only open of the live store.

**What a restart at 07:20 UTC (00:20 local, Mon 7 Sep) schedules.**

| fact | value | where it comes from |
|---|---|---|
| window job | `nightly_window`, cron `45 1 * * *`, `misfire: coalesce`, wall cap 10,800 + 600 s | `NightlyWindow.window_spec`, `mind.nightly.cron_at("01:45")` |
| scheduler timezone | `America/Vancouver` | `scheduler/jobs.yaml:29` |
| **next fire** | **01:45 local Mon 7 Sep = 08:45 UTC**, 85 minutes after the restart | cron, from 00:20 local |
| **target date** | **2026-09-06** | `target_date_for(01:45 local 7 Sep)`: local hour < 4 → the previous calendar date; the service day that opened 04:00 on the 6th |
| mid-window resume | **not armed** — 00:20 local is before the window's 01:45 begin, so `arm_resume` returns `None` and the cron owns the night | `arm_resume`, `now < begin` branch |
| boot catch-up | not used: the brain comes up *before* the fire, so nothing is missed | `misfire: coalesce` |
| `BRAIN_NIGHTLY_ONCE_AT` | **not needed** | see below |
| pool | 2 in flight, gateway on, resume armed at attach | `NightlyConfig` defaults |

The brief's "set the window to run once tonight" was written for a box that
might not have a nightly cron. This one does: `BRAIN_NIGHTLY` defaults to `1`,
the window job is a nightly cron line, and `/home/ryan/.config/hexapod/
brain.env` carries **no `BRAIN_NIGHTLY*` key at all** (the whole night runs on
the code defaults). So **the default schedule suffices and no knob is
required**; `BRAIN_NIGHTLY_ONCE_AT` would add a *second* window job on top of
the cron one, not replace it (`attach` registers both), so it should stay
unset.

**The target date is the 6th, not the 7th.** The window that fires 01:45 on the
7th summarises the service day 04:00 Sun 6 Sep -> 04:00 Mon 7 Sep, which is the
6th (A.3's rule, `becoming.py:62-77`'s "the day that just ENDED"). A window
targeting 2026-09-07 is the *following* night, 01:45 on Tue 8 Sep. Stamps land
as `nightly:<faculty>@2026-09-06`.

**The registry on this box.** `uv run python -c "import mind.faculties as f;
..."` against the working tree: **18 faculties, `skipped()` empty** — every one
of the thirteen `ENGINE_MODULES` imported and registered.

| order | faculty | timeout s | tier/pri | deps |
|---|---|---|---|---|
| 5 | `daily_digest` | 900 | a/2 | — |
| 10 | `opinions` | 900 | a/2 | — |
| 30 | `becoming` | 900 | a/2 | `opinions`, `daily_digest` |
| 42 | `mood_integrate` | 900 | a/2 | `becoming` |
| 50 | `people` | 900 | a/2 | `becoming` |
| 52 | `rituals` | 900 | a/2 | `becoming`, `people` |
| 54 | `intentions` | 900 | a/2 | `becoming` |
| 56 | `episodic` | 900 | a/2 | `becoming`, `people`, `rituals` |
| 58 | `concepts` | 900 | a/2 | `becoming`, `episodic` |
| 60 | `self_intentions` | 900 | a/2 | `becoming`, `episodic` |
| 80 | `predict` | 120 | b/1 | — |
| 82 | `loom` | 60 | b/1 | — |
| 84 | `reverie` | 60 | b/1 | — |
| 86 | `replay` | 60 | b/1 | — |
| 88 | `preoccupation` | 60 | b/1 | — |
| 90 | `belief` | 60 | a/2 | — |
| 94 | `briefing` | 120 | a/2 | `daily_digest` |
| 96 | `music` | 60 | a/2 | `daily_digest` |

`ORDER` also carries `things` (20), `lived` (40), `interests` (44), `goals`
(46), `curiosity` (48) and `correspond` (70); no module registers those names
in this slice, so they are numbers waiting for an engine, not missing
faculties. With `BRAIN_NIGHTLY_TIMEOUTS` unset, every Part B faculty takes
`becoming`'s 900 s default — the rules' per-faculty numbers (episodic 90,
things 120) are *not* in force tonight.

**What runs against placeholders or stubs.**

| faculty | what it will hit | what it will write |
|---|---|---|
| `becoming`, and through it every digest reader | `prompts/SOUL.md` and `prompts/IDENTITY.md` still carry the placeholder marker: `persona_note()` returns `"persona placeholder: SOUL.md, IDENTITY.md are not Ryan's files"` | the digest's `persona` field says so, and `BECOMING.md` renders it |
| `briefing` | `/home/ryan/.config/hexapod/integrations.env` **does not exist**, so no `BRIEFING_SOURCES` | `no news today`; the digest's News row is that line; `briefing_fetch` records `skipped, no sources configured` |
| `music` | no `ROON_CORE`, and the now-playing reader is stubbed even with one (no transport slice) | `skipped, unreachable`; the digest's Music row stays empty |
| the five reflective faculties | their nightly halves are deterministic (arm expiry and a count); their model passes belong to the loop jobs, not the window | one `reflective_nightly` row each, under their own new sources |

Tier A, Tier B, STT and TTS units are `active`, so `BRAIN_NIGHTLY_GATEWAY=1`
has a gateway to call.

**The store must migrate first.** The live database is at `schema_version`
**7** (`schema_migrations`: 7, `ledger_mind_sources`, 2026-09-06T21:41Z) and
its `ledger` CHECK still holds fifteen values; migration 0008 applies on the
next brain start, before any faculty writes. This matters more after this
pass than before it: the five reflective faculties and `predict` now write
`ledger.source` values (`predict`, `loom`, `reverie`, `replay`,
`preoccupation`, `belief`) that **only exist after 0008**, so the restart that
arms the night is also the restart that makes their rows insertable. The
switch is per module (`LEDGER_SOURCE`, and `spec.name` at loom's two shared
write sites, which is what gives reverie its own value); the `family` field is
unchanged, the residents' own moment and curiosity rows stay `memory`, and
`brain/context/recall.py`'s `LEDGER_SOURCES` is untouched — it reads
`perception, integration, scheduler, memory`, so no forecast or Beta tally can
be retrieved into a prompt as if the robot had been told it.

Repo-wide `make lint` is clean and the full suite is **2585 passed, 1 xfailed**
in 59.4 s (`bench/18/00-lint-test-full.txt`, 2026-09-07 04:42–04:44 UTC).

**Not verified.** No window has run on this box, no faculty has made a real
model call, and the brain still runs the pre-restart code — the first real
window is Part F's, at 01:45 local on Mon 7 Sep for target date 2026-09-06.

### Per-faculty timeouts

Checked every registered faculty's `timeout_s` against `docs/rules/mind-faculties.md`
(2026-09-07). The doc gives exactly **two** wall caps, and no third:

- s1, `scheduler.py:34,255-258`: **1800 s** per scheduled job, then SIGTERM the
  process group, 5 s grace, SIGKILL, 10 s wait, exit 124. Its port note keeps
  the number, and Part A made it the ceiling for the window *as a whole* (the
  scheduler job's wall cap is the window span + 600 s), not one faculty's kill.
- s4.4 / s1.2, `becoming.py:307-322`: **900 s** per child of the nightly pass
  (`subprocess.run(cmd, timeout=900)`), with the port note "Replace with
  in-process calls with the same per-faculty timeout" and the reason "launchd
  won't start a second copy while one is still running, so an infinite hang
  would block EVERY future nightly run".

Every *other* number the rules doc calls a timeout is a **call deadline inside**
a faculty, not a cap on it: s4's 90 s (`becoming.py:51-52`), s5's 60 s
(`rituals.py:67-68`), s6's 90 s (`episodic.py:45-46`), s7's 60 s
(`people.py:46-47`), s21's 60 s (`briefing-summarize.py:40-41`), s9's 8 s Qwen
call (`predict.py:912-914`), s22's 30 s `roon.sh` subprocess
(`music-scrobble.py:23-45`). Those are already carried, faculty by faculty, as
each engine module's `MODEL_TIMEOUT_S`, which is what a faculty passes as
`deadline_s`. They cannot double as the pool's kill: becoming alone makes one
comprehend plus up to eight integration calls at 90 s each, so a 90 s faculty
cap would kill every night in its first integrator. The five reflective
faculties' s10 numbers (900 / 1500 / 600 / 1800 / 900 s) are **refractories** —
the gap between passes on the inner-voice daemon thread, which had no cap at
all — and not caps either.

So the registry's 900 s is not the dataclass default (`nightly.DEFAULT_TIMEOUT_S`)
falling through: it is `becoming.FACULTY_TIMEOUT_S`, the rules' per-child cap,
which the four Part B modules import. **No value changed in this pass**; what
changed is that each registration now carries the citation for its number, and a
test pins the table.

| faculty | timeout | rules' number | citation |
|---|---|---|---|
| `daily_digest` | 900 | 900 (per-child cap; its own 23:30 job ran under s1's 1800 s, this window's ceiling) | s4.4, `becoming.py:307-322`; s1.1, `jobs.yaml:88-92` |
| `opinions` | 900 | 900 (same: its own 01:45 job ran under s1's 1800 s) | s4.4, `becoming.py:307-322`; s1.1, `jobs.yaml:79-83` |
| `becoming` | 900 | 900 | s4.4, `becoming.py:307-322` |
| `mood_integrate` | 900 | 900 | s4.4, `becoming.py:307-322` |
| `people` | 900 | 900 (s7's 60 s is the curator *call*, kept as `MODEL_TIMEOUT_S`) | s4.4, `becoming.py:307-322` |
| `rituals` | 900 | 900 (s5's 60 s is the author-gate call) | s4.4, `becoming.py:307-322` |
| `intentions` | 900 | 900 (s8 records no call deadline of its own) | s4.4, `becoming.py:307-322` |
| `episodic` | 900 | 900 (s6's 90 s is the curate call) | s4.4, `becoming.py:307-322` |
| `concepts` | 900 | 900 | s4.4, `becoming.py:307-322` |
| `self_intentions` | 900 | 900 | s4.4, `becoming.py:307-322` |
| `predict` | 120 | **no rule** — its */5 job ran under s1's blanket 1800 s; s9's 8 s is the Qwen deadline of the *forecast* pass, and this nightly half (scoring, consumable) is model-free | no rule; s9, `predict.py:912-914` for the call |
| `loom` | 60 | **no rule** — IV daemon thread, no cap; s10's 900 s is a refractory | no rule; s10, `inner_voice.py:412-416` |
| `reverie` | 60 | **no rule** — s10's 1500 s is a refractory | no rule; s10, `inner_voice.py:420-425` |
| `replay` | 60 | **no rule** — s10's 600 s is a refractory | no rule; s10, `inner_voice.py:426-429` |
| `preoccupation` | 60 | **no rule** — s10's 1800 s is a refractory | no rule; s10, `inner_voice.py:430-433` |
| `belief` | 60 | **no rule** — s10's 900 s is the tally window and refractory | no rule; s10, `inner_voice.py:434-438` |
| `briefing` | 120 | **no rule** — its own job ran under s1's 1800 s; s21's 60 s is the digest call, kept as `MODEL_TIMEOUT_S`, and 120 s is that call plus the read and two writes | no rule; s21, `briefing-summarize.py:40-41` |
| `music` | 60 | **no rule** — its */10 job ran under s1's 1800 s; s22's 30 s is the `roon.sh now` subprocess, not a cap on the pass, which is model-free and makes one bounded query | no rule; s22, `music-scrobble.py:23-45` |

The six "no rule" numbers are Part C's and Part D's own, kept rather than raised
to 900: none contradicts a rule, each is above the deadline of any call its
faculty makes, and a lower cap frees the pool slot sooner when a deterministic
pass hangs. `BRAIN_NIGHTLY_TIMEOUTS=name=seconds` overrides any of them without
a code change. One correction to that knob's comment in
`deploy/brain.env.example` ("the rules doc's own numbers ... episodic and people
90, things 120, predict 8"): those are the call deadlines above, not the
registry's caps; the comment is left as the planning session wrote it, and this
table is the record.

**Test.** `tests/rules/test_nightly.py::test_every_faculty_timeout_is_the_rules_number`
holds the table above as `RULE_TIMEOUTS` (value + citation per faculty) against
`mind.faculties.assemble()`: the names must match exactly, every `timeout_s`
must equal the table's, no engine module may be skipped, and nothing may exceed
s1's 1800 s. The citation for each number now also sits at its
`register_faculties()` call site as a `#:` comment, in all thirteen engine
modules.

`tests/rules/test_nightly.py` 30 tests, `test_mind_becoming.py` 39,
`test_mind_predict.py` 55 — 124 passed. Repo `make lint` clean (2026-09-07).

---

## Part B: becoming, rituals, episodic, people, intentions

Six new modules under `mind/`, one migration, five new rendered views, 170
tests. Every faculty registers itself with Part A's pool, takes the target date
the scheduler passes, and runs its model call through the pool's gateway
handle. Nothing reached the live store, a tier or the robot: the migration was
verified on a copy, every test runs on a temp store, and no unit was restarted.

### The engines

| module | what it is | `nightly` faculty (order) | `tick` | state rows | ledger source |
|---|---|---|---|---|---|
| `mind/digest.py` | s4.3's digest schema as a type: the eight fields, their coercion, and `Digest.of(store, ctx, target_date)` -- the bridge from Part A's context object to the payload | -- | -- | reads `mind.becoming` | -- |
| `mind/becoming.py` | s4: the corpus (s4.2), the prompt (s4.3), the comprehension, the re-run guard (s4.4), the per-faculty stamps, `call_json` (every nightly model call), and the three integrators that are becoming's own code | `daily_digest` (5), `opinions` (10), `becoming` (30), `mood_integrate` (42), `concepts` (58) | -- | `mind.becoming`, `mind.daily_digest`, `mind.opinions` | `becoming` |
| `mind/rituals.py` | s5: the record, the two seeds, the five lifecycle transitions, the claim transaction, the honour, the reconcile, the nightly author and the relational mint | `rituals` (52) | `claim(store, now, present)`, `honor(...)`, `propose`, `reinforce` | `mind.rituals` | `rituals` |
| `mind/episodic.py` | s6: L1 episodes, L2 threads with the heat step, L3 week chapters and vivid days, marks from `mark_moment`'s ledger rows, deterministic recall, `story_view` | `episodic` (56) | `recall`, `forget` | `mind.episodic`, `mind.episodic_archive` | `episodic` |
| `mind/people.py` | s7: the four tiers, the enrollment gate, familiarity and warmth, the fact decay/cap/archive, cadence from arrival events, the curator, the C1→B2 seam | `people` (50) | `note`, `forget`, `show`, `arrival_events`, `cadence_days` | `mind.people`, `mind.people_archive` | `people` |
| `mind/intentions.py` | s8: the robot's own "when X, do Y" ledger, the sweep, the mint from lived plans with the E5c speaker gate, and s4.5's reconcile of the **durable** intent ledger | `intentions` (54, the reconcile), `self_intentions` (60, the mint) | `add`, `fired`, `sweep` | `mind.intentions`; reconciles the route's `mind.route_intents_durable` | `intentions`; the reconcile writes `intent` |

`mind/faculties.py` (Part A) imports each module and calls its
`register_faculties()`. Ten faculties register from Part B, in the rules' own
order:

```
daily_digest 5 ()                    opinions 10 ()
becoming 30 ('opinions','daily_digest')
mood_integrate 42 ('becoming',)      people 50 ('becoming',)
rituals 52 ('becoming','people')     intentions 54 ('becoming',)
episodic 56 ('becoming','people','rituals')
concepts 58 ('becoming','episodic')  self_intentions 60 ('becoming','episodic')
```

All ten carry `timeout_s = 900.0` (s4.4, `becoming.py:307-322` -- the per-child
cap the pool turns into the per-faculty timeout), `tier = "a"`, `priority = 2`.
Model deadlines inside them are the rules': becoming 90 s
(`becoming.py:51-52`), episodic 90 s (`episodic.py:45-46`), rituals 60 s
(`rituals.py:67-68`), people 60 s (`people.py:46-47`); `intentions` has no
recorded timeout and uses becoming's 90 s, noted in the module.

**`daily_digest` and `opinions` are registered by `becoming.py`**, by name, on
the coordinator's instruction and D1's logic: they are becoming's two `after:`
guards (s1.2), and "run with what exists and record the gap" only means
something for a dependency that exists. Neither has an engine module of its own
in this slice, and both are small and deterministic where they touch becoming:
`daily_digest` is s20's grounded block written from becoming's own corpus
readers, `opinions` is s14's nightly half (dedup, staleness, archive cap, the
taste promotion; "deterministic, no model"). If a later slice gives either its
own module, the faculty moves and the name does not change.

### The digest schema, field by field

`mind/digest.py`. s4.3 (`DIGEST_SCHEMA`, `becoming.py:236-245`, present at
import 2026-06-10): "the model returns bare JSON with exactly these keys".
`FIELDS` carries the table as data, so a test asserts it rather than a comment.

| field | type | prompted meaning | consumed by |
|---|---|---|---|
| `day_summary` | string, 1-2 plain sentences | what happened today | mood, curiosity, goals, interests, intents, people (`Day:` line), episodic `summary` |
| `events` | list of strings | "a real thing that happened" | curiosity, goals, interests, intents, people (`Events:`), episodic `beats` (first 12) |
| `people` | list of `{name, note}` | who and what was noticed or shared | people (per-person `note`), episodic `who` (grounded against presence), rituals (printed only) |
| `emotional_texture` | short phrase | the day's overall feel | mood, episodic `texture` |
| `themes` | list of strings | what was engaged with | mood, goals, interests |
| `reactions` | list of strings | like/dislike/verdict with target named | curiosity, interests, episodic `learned` (first 5), episodic salience |
| `questions` | list of strings | something unexplained | curiosity |
| `intentions` | list of strings | bearing on what is being worked toward | goals |

Plus, outside the eight and not sent to the model: `date` (the target date,
`YYYY-MM-DD` -- the whole of extraction bug 1), `generated_at`, and `persona`,
which says when the voice ran against the placeholder prompt files.

The row is `state.mind.becoming` = `{version, date, generated_at, digest,
integrated{faculty: iso}, gaps{faculty: why}, persona}`. `integrated` and the
first four keys are s4.4's `state/becoming.json`; `gaps` and `persona` are the
port's.

**Three names, one word.** `mind.nightly.Digest` (Part A) is the *context* --
target date, gateway, tier, priority, upstream, gaps, and `data`.
`mind.digest.Digest` is the *payload* -- the eight fields. `Digest.of(store,
ctx, target_date)` bridges them: the context's payload when it has one, else
the `state` row **if it is for this target date**, else empty. Keeping the read
is D14's finding ("people.py re-reads `state/becoming.json` itself, as does
episodic"), and it is what lets a faculty resumed alone on a later night work
with no context to be passed.

### The two extraction bugs, fixed

**Bug 1 -- the wall-clock target day. D2 and D3** (`becoming.py:1096-1097`;
`people.py:531,547`; `becoming.py:737,767,936,948,957`). "`--yesterday` is
`now − 86400` at run time", and the children never got the anchor at all: at
03:15 `people.py` computed `seen_today` against `iso(now)`, "so every visitor
from the digested day is 'not seen today' and their familiarity decays instead
of growing". Fixed everywhere: every function in these six modules that needs a
day takes `target_date`; nothing in `mind/{digest,becoming,rituals,episodic,
people,intentions}.py` calls `date.today()` or `time.time()`. `becoming.
ref_epoch()` is s4.1's noon anchor computed from the target date, so the
whole-day arithmetic still cannot slip across midnight or DST. Tests:
`test_every_corpus_section_is_filtered_on_the_target_date`,
`test_the_mood_offset_is_written_against_the_target_date_not_today`,
`test_familiarity_grows_on_the_day_they_were_actually_seen`,
`test_the_whole_pass_grows_the_visitor_it_saw_and_decays_the_one_it_did_not`,
`test_the_sweep_expires_on_age_and_on_expires_ts_against_the_target_date`,
`test_the_review_grounds_on_the_target_date_and_stamps_becoming`.

**Bug 2 -- the unspoken proposal as an honoured day. D9**
(`rituals.py:595-632,611-621`). RRRobot honoured on `res.fired or
res.proposed`, with `said` written "only when `fired`", so a proposal the inner
voice never voiced counted as a day the beat was lived, with `said=""` -- and
the fade-on-honour-starvation rule and the relational mint's "five honoured
days" both fed on those days. `REWRITE-PLAN.md` 6.4 as corrected calls it a bug
and the brief gives the ruling: **an honoured day needs a spoken line.**
`rituals.honor()` now takes the spoken text and branches: a non-empty line is
`honored` (the honour day, `skip_recent = 0`, the 240-character `said` row, the
affectionate 0.3 emote); `was_silent` **or a proposal with nothing spoken** is
`silent` (`skip_recent += 1`, no honour day, no `said`); anything else reverts;
a `fire_id` mismatch is a no-op. Tests:
`test_an_unspoken_proposal_is_not_an_honoured_day`,
`test_a_spoken_line_is_an_honoured_day`, `test_staying_quiet_counts_a_skip`,
and `test_the_relational_mint_needs_five_honoured_days_over_seven_with_said`,
which is where the bug did the most damage.

A third bug, s20's, is fixed on this side of it in passing: the daily digest
"filters `music_log.jsonl` rows on `ts`, but the scrobbler writes `at`", so its
music row is always empty. `becoming._corpus_music` accepts either key, and so
does the `daily_digest` faculty's music row
(`test_the_daily_digest_music_row_is_not_empty_this_time`,
`test_the_music_row_accepts_the_key_the_scrobbler_actually_writes`). Part D
owns the scrobbler itself.

### Migration 0008

`brain/src/brain/store/migrations/0008_ledger_faculty_sources.sql`, plus the
same widened CHECK in `brain/src/brain/store/schema.sql`'s head.
`ledger.source` goes from fifteen values to **twenty-five**, adding ten:

| value | who writes it |
|---|---|
| `rituals` | the beat log (claimed / honored / silent / reverted / reconciled) and every lifecycle transition (s5) |
| `episodic` | one row per night's episode and per L2/L3 transition (s6) |
| `people` | the curator's per-person outcome, the fact archive events, the seams (s7) |
| `intentions` | the robot's **own** conditional intentions -- never `intent`, which 0007 took for the *spoken* ledger's binds (s8) |
| `predict` | the forecast ring and the consume log (s9) |
| `loom`, `reverie`, `replay`, `preoccupation`, `belief` | the five reflective faculties (s10), one value each |

The last six are Part C's, added on the coordinator's instruction after Part C
reported it was writing those rows as `appraiser` with a `family` field.
**Six explicit values, not one shared `faculty`**: `source` names the writer's
kind and is the column recall and the console filter on without a join
(`ledger_source_ts`; `source UNINDEXED` in `ledger_fts`), and five engines with
five stores and five failure modes under one label is a distinction the store
could not get back without another rebuild. Part C's `mind.residents.
LEDGER_SOURCE` can be set to any of the six now that this has landed.

Method: byte for byte 0007's, which was 0006's and 0005's -- SQLite cannot
ALTER a CHECK, so `ledger` is rebuilt, `ledger_fts` and its three triggers are
dropped up front and recreated character for character, and the index is
refilled with FTS5's `'rebuild'`. Idempotent on a fresh database (the head
carries the widened CHECK, the copy changes no row, the CHECK is a strict
superset).

**Verification**, on a COPY of the live store taken with the SQLite backup API
over a read-only connection, never on the live file
(`bench/18/partB/verify-migration-0008.py`, output in
`bench/18/partB/00-migration-0008-live-snapshot.txt`):

| measurement | value |
|---|---|
| source | `~/.local/share/hexapod/hexapod.db`, snapshot 18,268,160 bytes |
| `ledger` rows before = after | 14,032, ids 1..14,032 unchanged, per-source counts unchanged |
| every unchanged fact | count, min/max id, per-source counts, json/writer/ts byte sums, FTS row count, FTS MATCH hits (six terms), recall-source hits, `turns` count, indexes, triggers, `integrity_check`: **all identical** |
| CHECK | 15 values → 25 |
| elapsed on the live-sized copy | **0.11 s** |
| probe | all ten new sources accepted, each found through `ledger_fts` (1 hit each); a bogus source still refused with `IntegrityError`; `integrity_check` ok after the inserts |
| scale | the same migration on a ledger grown to 56,128 rows / 69.8 MB: **0.47 s**, FTS hits identical before and after, `integrity_check` ok |
| fresh database | 0.001 s, `integrity_check` ok |
| verdict | **PASS** |

The 69.8 MB scale copy and the snapshot stay in the session scratchpad, not
under `bench/` (the 5 MB rule); `bench/18/partB/` holds the script and the
report only, 20 KB total.

`schema_version` is now **8**. The live store is at 7 and migrates on the next
brain start, which Ryan does; nothing here restarted anything.

### The rendered views

`brain/src/brain/context/views.py`, additive: the same `RenderedViews` hook on
`state` and `entities` now writes five more files beside `SELF.md` and
`ROOM.md`.

| file | from | contents |
|---|---|---|
| `BECOMING.md` | `mind.becoming` | the target date, the persona note, the digest field by field, the `integrated` stamps, the gaps |
| `PEOPLE.md` | `mind.people` | the L1 card per person and the L2 facts under it. **Not** the L3 archive: "never auto-surfaced" (s7) |
| `RITUALS.md` | `mind.rituals` | the beats by status with their evidence counts, then the log ring (`rituals.py:831-843`) |
| `STORY.md` | `mind.episodic` + `mind.episodic_archive` | lately, the live threads by salience, the last 14 days (⭐ at ≥0.7 or pinned), the last 8 chapters (s6, `episodic.py:48,478-508`) |
| `INTENTIONS.md` | `mind.intentions` + `mind.route_intents_durable` | the robot's ledger and the durable one under two headings, because the whole difficulty with those two is that they share a word |

The renderers take the row's payload, so `views.py` still imports nothing from
`mind`: a faculty that has not run renders as "No `state.mind.x` row has been
written yet". A renderer that raises costs its own file and is logged
(contract rule 4, applied per view); `test_nothing_reads_the_rendered_views`
still passes, and `views.py` remains the one module allowed to name the files.

### Coverage

Every rule in sections 4 to 8 of `docs/rules/mind-faculties.md` that Part B
implements has a test or a reason. 170 tests across five files.

| rules section | rule | test | or the reason |
|---|---|---|---|
| s4.1 | noon anchor, target day | `test_the_anchor_is_local_noon_of_the_target_date` | |
| s4.1 | every corpus filter uses the anchor | `test_every_corpus_section_is_filtered_on_the_target_date` | |
| s4.1 | children do not get the anchor (D3) | the six target-date tests above | **fixed**, not carried |
| s4.2 §1 | today's log whole (200,000), yesterday as context (8,000) | `test_every_corpus_section_is_filtered_on_the_target_date` | the `<!-- digest -->` fence strip has no analogue: the grounded block is a query, not a comment in a file |
| s4.2 §2 | last 8 nudges dated today with a reason, + mood line | same | |
| s4.2 §3a | who was around, union, explicit "no one detected" | same, `test_no_one_detected_is_an_explicit_line_not_silence` | |
| s4.2 §3b | roster, 6, background only | `render_corpus` prints it under "NOT today's attendance" | asserted only through the rendered corpus |
| s4.2 §4 | last 12 tracks | `test_every_corpus_section_is_filtered_on_the_target_date`, `test_the_music_row_accepts_the_key_the_scrobbler_actually_writes` | |
| s4.2 §4b | action counts, ≤8 noticed targets, last 800 rows | `test_every_corpus_section_is_filtered_on_the_target_date` | |
| s4.2 §5 | lately + ≤6 thread titles | `_corpus_story` | read from `mind.episodic`; covered indirectly |
| s4.2 §6 | active/paused goals | `test_the_faculties_this_slice_does_not_have_are_recorded_not_dropped` | no goals engine (s12 unported): the gap is recorded |
| s4.2 §7 | chronic needs ≥ 0.45 by lane | `test_the_standing_needs_row_reads_the_chronic_levels` | |
| s4.2 | thin day exits 0 with no digest | `test_a_thin_day_writes_no_digest_and_is_not_a_failure` | |
| s4.3 | exactly eight keys, types, consumers | `test_the_digest_has_exactly_the_eight_keys`, `test_each_field_records_its_type_and_its_consumers`, `test_coerce_drops_unknown_keys_and_fills_missing_ones`, `test_people_are_coerced_to_name_and_note` | |
| s4.3 | the six prompt rules | `test_the_prompt_carries_every_shaping_rule` | |
| s4.4 | `RUN_ORDER`, all eleven, in order | `test_the_run_order_is_the_eleven_verbatim` | |
| s4.4 | `LIVE_SYSTEMS`, the shadow rule | `test_a_shadow_faculty_applies_nothing` | |
| s4.4 | resilience: an erroring integrator never takes the others down | Part A's pool (`_gaps`, `FacultyRun`) | Part A owns it; every faculty here returns an outcome rather than raising |
| s4.4 | the stamp | `test_the_digest_row_is_written_before_integration_and_stamped_after` | |
| s4.4 | the re-run guard, four branches | `test_the_resume_guard_has_four_branches`, `test_resume_re_runs_the_missing_faculties_without_re_comprehending` | D4's correction: the comparison is against the scheduler's target date, and Part A stamps per (faculty, date) |
| s4.4 | comprehension failure: nothing written | `test_a_comprehension_failure_writes_no_digest_and_says_so` | |
| s4.4 | digest written before integration | `test_the_digest_row_is_written_before_integration_and_stamped_after` | |
| s4.4 | child invocation, 900 s | `test_the_faculties_register_with_the_rules_timeout_and_their_deps` | the cap is now the pool's per-faculty timeout |
| s4.5 | mood: one call, the ranges, `apply_day_offset` | `test_the_mood_offset_is_written_against_the_target_date_not_today`, `test_the_mood_integrator_is_skipped_without_a_texture_or_a_summary` | |
| s4.5 | lived, interests, goals, curiosity | `test_the_faculties_this_slice_does_not_have_are_recorded_not_dropped` | no engine in this slice; named in `RUN_ORDER`, recorded as gaps |
| s4.5 | relationships → people | the `people` faculty and its 37 tests | |
| s4.5 | rituals → the review | the `rituals` faculty and its 37 tests | |
| s4.5 | intents: the durable reconcile | five tests in `test_mind_intentions.py` | |
| s4.5 | episodic → integrate | the `episodic` faculty and its 34 tests | |
| s4.5 | concepts: decay + prune, the reflective firewall | `test_concepts_decay_on_the_target_date_and_the_minting_gap_is_recorded` | the clustering half needs the moments store (s16), which no part of task 18 owns; the firewall cannot be faked from `mark_moment` rows, which carry no `source` in that vocabulary. Gap recorded |
| s4.5 | self_intentions → the mint | `test_a_minted_intention_carries_the_rules_shape` and four more | |
| s5 | every constant | `test_the_constants` | |
| s5 | the two seeds, born confirmed | `test_the_two_seeds_are_born_confirmed` | |
| s5 | the record's fields | `test_the_record_carries_every_field` | |
| s5 | confirm: 3 occasions / 3 days, after `last_demoted_at` | `test_confirm_needs_three_occasions_over_three_days`, `test_only_occasions_after_the_last_demotion_count` | |
| s5 | candidate retire, both forms | `test_a_candidate_that_never_recurred_retires_on_the_widened_window` | |
| s5 | fade (occasion quiet), fade (honour starvation) | `test_a_confirmed_beat_fades_on_occasion_quiet_and_on_honor_starvation` | |
| s5 | revive | `test_a_faded_beat_revives_on_a_fresh_spread_and_resets_its_skips` | |
| s5 | retire faded | `test_a_faded_beat_retires_on_the_longer_window` | |
| s5 | evidence caps (90 / 40 / 20 / 12) | `test_occasions_accrue_unconditionally_and_cap_at_ninety_days`, `test_the_retired_tail_is_pruned_but_never_a_live_row`, `test_propose_dedupes_and_respects_the_active_cap` | |
| s5 | occasion accrual, unconditional | `test_occasions_accrue_unconditionally_and_cap_at_ninety_days`, `test_a_retired_beat_does_not_accrue` | |
| s5 | fire selection, confirmed only, window, daily | `test_only_confirmed_beats_fire_and_the_window_is_respected`, `test_a_beat_fires_once_a_calendar_day`, `test_a_return_needs_the_absence_gap_widened_by_cadence` | |
| s5 | social beat spacing 1800 s | `test_no_claim_within_the_social_beat_spacing` | |
| s5 | spool guard | `test_the_spool_guard_blocks_the_claim`, `test_reconcile_skips_while_the_spool_holds_a_beat` | |
| s5 | claim transaction | `test_the_claim_transaction_stamps_the_pending_row` | |
| s5 | honour / silent / revert / no-op (D9) | four tests, above | **bug 2 fixed** |
| s5 | reconcile at 360 s | `test_a_pending_older_than_the_reconcile_window_reverts` | |
| s5 | stay-quiet clause | `test_the_stay_quiet_clause_rides_every_claim`, `test_the_review_authors_only_what_the_model_names` | |
| s5 | propose (dedup, cap, candidate) | `test_propose_dedupes_and_respects_the_active_cap` | |
| s5 | reinforce, never mints | `test_reinforce_appends_an_occasion_and_never_mints` | |
| s5 | nightly author: gate, window, model | `test_the_nightly_author_gate_and_its_window`, `test_the_review_authors_only_what_the_model_names` | |
| s5 | relational mint | `test_the_relational_mint_needs_five_honoured_days_over_seven_with_said`, `test_the_review_confirms_a_relational_mint` | |
| s5 | nightly retire, then render | `test_the_review_grounds_on_the_target_date_and_stamps_becoming` | the render is the `RITUALS.md` view |
| s5 | review never confirms | `test_review_never_confirms` | |
| s5 | quiet hours skip | `test_quiet_hours_stop_the_claim_unless_forced` | |
| s6 | every constant | `test_the_constants` | |
| s6 | episode source, no `day_summary` → no write | `test_no_day_summary_writes_nothing` | |
| s6 | who grounding, and the no-presence clause | `test_a_person_perception_never_saw_is_dropped`, `test_with_no_presence_data_at_all_the_digest_is_trusted` | |
| s6 | beats: 12 + marks | `test_beats_are_the_first_twelve_events_plus_todays_marks` | |
| s6 | firsts | `test_firsts_are_people_no_earlier_episode_names` | |
| s6 | salience, term by term | `test_the_salience_formula` (8 cases), `test_the_mood_peak_is_the_target_dates_nudges` | |
| s6 | marks: ring 50, the two floors, today's only | `test_marks_come_from_the_mark_moment_ledger_rows_of_the_target_date`, `test_a_mark_raises_the_floor_and_a_high_mark_raises_it_further` | the mark is `mark_moment`'s ledger row (s6's own port note) |
| s6 | curate call | `test_the_nightly_pass_writes_the_episode_on_the_target_date` | |
| s6 | apply curation: kind once, touched-only, revise raises | `test_only_a_named_or_new_thread_is_refreshed`, `test_a_threads_kind_is_set_once_and_the_four_settings_are_pinned`, `test_revise_only_raises_an_episodes_salience`, `test_the_lately_line_is_capped_at_twenty_two_words` | |
| s6 | thread dormancy | `test_threads_go_dormant_after_twenty_one_untouched_days_pinned_exempt` | |
| s6 | thread merge | `test_the_merge_is_monthly_and_needs_four_live_threads`, `test_a_merge_folds_by_max_and_rewrites_the_episode_refs`, `test_at_most_four_merges_a_run` | |
| s6 | heat step, once per date | `test_the_heat_step_runs_once_a_date_even_when_curation_failed` | `eras` is unported (s17); the step lives in episodic because s6 runs it |
| s6 | L3 consolidation, vivid days, idempotent | `test_consolidation_takes_the_oldest_iso_week_older_than_three_weeks` | the raw daily-log archive move has no analogue: the store keeps `turns` and never prunes them (contract rule 2) |
| s6 | month rollup | `test_the_month_rollup_needs_two_chapters_older_than_seventy_five_days` | the rollup's model call is not wired; `rollup_due` is the gate and is tested |
| s6 | `STORY.md` contents | `test_the_story_view_is_the_rules_selection` + the view test | |
| s6 | moment admission and the reflective prunes | -- | **gap**: no moments store (s16) and the three reflective stores are Part C's. Recorded on the row and in the outcome |
| s6 | eras tick | -- | s17 unported; knob-gated off in RRRobot too |
| s6 | recall | `test_recall_is_deterministic_over_every_level` | |
| s6 | forget | `test_forget_removes_a_day_or_a_thread` | |
| s6 | the four setting threads pinned | `test_a_threads_kind_is_set_once_and_the_four_settings_are_pinned` | |
| s7 | every constant | `test_the_constants` | |
| s7 | tiers L0-L3 | `test_show_is_the_l1_card_and_never_the_archive` | |
| s7 | enrollment gate, tombstones | `test_only_an_enrolled_identity_gets_a_record`, `test_a_tombstone_keeps_a_person_out_until_an_explicit_act` | |
| s7 | primary, status ladder | `test_ryan_starts_primary_and_everyone_else_starts_new`, `test_the_status_ladder` (6 cases), `test_primary_is_primary_whatever_the_numbers` | |
| s7 | familiarity (D3) | `test_familiarity_grows_on_the_day_they_were_actually_seen`, `test_familiarity_decays_at_a_sixty_day_half_life_and_composes_exactly`, `test_a_note_bumps_familiarity_by_the_smaller_step` | **bug 1 fixed** |
| s7 | warmth, and the opinion blend | `test_warmth_decays_toward_its_baseline_and_clamps_the_note_delta`, `test_the_opinion_blend_is_the_loop_guarded_eighty_twenty` | the blend runs with no opinions in this slice; gap recorded |
| s7 | provenance salience | `test_a_facts_salience_starts_at_its_provenance_and_decays_by_kind` | |
| s7 | fact decay, expiry, the taste exemption | `test_expiry_beats_the_stated_exemption`, `test_a_stated_or_pinned_fact_never_decays_out`, `test_a_faded_fact_is_archived_unless_a_taste_word_overlaps`, `test_the_taste_exemption_reads_the_taste_store` | |
| s7 | facts cap 50 | `test_the_fifty_fact_cap_archives_the_weakest_droppable_one` | |
| s7 | archive cap 2000, slice 12 | `test_the_archive_caps_and_the_curator_sees_a_relevance_slice` | |
| s7 | cadence every run | `test_cadence_is_recomputed_every_run`, `test_cadence_is_the_median_inter_visit_gap_and_none_below_two_visits` | |
| s7 | model pass gate, the `--from-digest` context | `test_the_model_pass_is_gated_on_notes_recency_or_a_missing_summary`, `test_the_day_context_is_the_shared_day_plus_their_own_note` | |
| s7 | apply: dedup, drop→archive, summary 200, notes 3 | `test_curation_adds_drops_and_trims`, `test_facts_dedupe_by_text` | |
| s7 | seam C1→B2 | `test_the_c1_to_b2_seam_seeds_one_curiosity_under_the_shared_key` | |
| s7 | seam C1→A3 | -- | **gap**: no opinions store to seed into. Recorded in the outcome and on the row |
| s7 | forget, per person and purge | `test_forget_purges_the_archive_only_when_asked` | |
| s7 | health: degrades to decay-only | `test_the_nightly_pass_is_mechanical_when_the_model_fails` | |
| s3 | `person_arrival_events`, `cadence_days` | `test_an_arrival_is_a_name_in_snapshot_n_but_not_n_minus_one`, `test_cadence_is_the_median_inter_visit_gap_and_none_below_two_visits` | ported into `mind/people.py`; rituals imports them |
| s8 | every constant | `test_the_constants` | |
| s8 | the two ledgers are different things | `test_the_two_ledgers_are_kept_apart` | and migration 0008's header says it again |
| s8 | the record's fields, the id | `test_the_record_carries_every_field`, `test_the_id_is_the_slug_of_do_capped_at_forty_eight` | |
| s8 | max age 14 d, `expires_ts` | `test_the_sweep_expires_on_age_and_on_expires_ts_against_the_target_date` | |
| s8 | cap: every open row + 2×24 | `test_the_cap_keeps_every_open_row` | |
| s8 | add idempotent by id | `test_add_is_idempotent_by_id_and_keeps_the_fired_count` | |
| s8 | fired: stamp, count, once→fired | `test_firing_once_closes_the_intention_and_recurring_does_not` | |
| s8 | mint from lived: window, ≤1, the drop rules, the shape | `test_the_mint_takes_the_newest_eight_unminted_live_plans`, `test_a_mint_that_cites_nothing_listed_is_dropped`, `test_a_minted_intention_carries_the_rules_shape`, `test_at_most_one_intention_a_run`, `test_with_no_lived_engine_the_mint_records_a_gap_and_still_sweeps` | there is no lived-capture engine (s15 unported), so the mint has nothing to mint from on the box; the rules are tested against a `mind.lived` fixture |
| s8 | speaker gate E5c, fail closed | `test_the_speaker_gate_fails_closed`, `test_an_unverified_quote_does_not_ride` | |
| s8 | `seq_floor ≤ seq` | `test_the_seq_floor_half_of_the_gate_has_no_column_to_read` | **difference**: `speaker_bindings` has no `seq_floor` column; the floor exists only on the wire, in the `speaker_relabel` frame. The gate honours one if a row ever carries it; the fail-closed half is unaffected |
| s14 | opinions add, nightly, taste promotion | `test_opinions_grow_by_the_step_and_never_more_than_the_cap`, `test_opinions_archive_when_stale_and_promote_to_taste_once` | the nightly half only; `USER.md` promotion needs the prefs block, recorded as a gap |
| s20 | daily digest rows, quiet day, the music key bug | `test_the_daily_digest_writes_the_grounded_rows_for_the_target_date`, `test_the_daily_digest_says_quiet_day_when_there_is_nothing`, `test_the_daily_digest_music_row_is_not_empty_this_time` | |
| store contract | the twenty-five sources | `tests/contract/test_store.py` (three migration tests, updated) | |
| store contract | rendered views, rule 4 per view | `test_the_five_mind_views_render_from_the_state_rows`, `test_a_broken_mind_view_costs_its_own_file_and_no_other` | |

**Gaps this slice records rather than fakes** (all reach
`state.mind.becoming.gaps` and the faculty's outcome, per D1):

| gap | why |
|---|---|
| `lived`, `interests`, `goals`, `curiosity` | no engine in this slice; named in `RUN_ORDER` and `LIVE_SYSTEMS` verbatim |
| concepts: no minting | the moments store (s16) has no owner in task 18; the reflective firewall cannot be evaluated without it. The decay and prune half runs |
| episodic: `_admit_moments` and the reflective prunes | same store, plus the three reflective stores are Part C's |
| people: the A3 warmth blend and the C1→A3 seam | no opinions rows to read or seed (the `opinions` faculty here is the nightly maintenance half, which mints nothing) |
| self_intentions: nothing to mint from | no lived-capture engine (s15) |
| opinions: the strong-A2 exemption and the `USER.md` prefs block | no interests engine (s13) |

### Differences from the brief and the rules

1. **`daily_digest` runs inside the window.** D6 records that daily-digest runs
   at 23:30 "outside it by design", because the target day was implicit. With
   the target date explicit the design is unnecessary: the block for the day
   that ended can be written at 01:45 of the night that follows it, which is
   also what lets it be a stamped faculty instead of a cron job behind a
   26-hour `after:` guard. `opinions` stays where s1.2 puts it, 01:45.
2. **`daily_digest` and `opinions` live in `becoming.py`**, not in modules of
   their own, because neither is in Part B's file list and both are becoming's
   dependencies. Their faculty names are exactly `daily_digest` and `opinions`.
3. **The digest's date, `generated_at` and `persona` are not model fields.**
   The eight the model returns are exactly s4.3's; the three extra live on the
   row and on the payload object.
4. **The corpus's "daily log" is the day's `turns` rows**, not
   `memory/<date>.md`: the store replaces `sessions.db` and the daily log both.
   The `<!-- digest:start/end -->` fence strip therefore has no analogue.
5. **Thread ids keep their hyphens** (`mind/episodic.thread_key`).
   `common.slug` normalises to spaces, which is right for taste keys and person
   names and wrong for `emergent-self`.
6. **The taste re-note guard compares what was last promoted**, not the taste
   row's charge: taste steps an EMA toward the stance rather than storing it,
   so a charge-based guard would re-note every night until the EMA converged --
   the exact ratchet the rule exists to prevent.
7. **`seq_floor` has no column** (above). Recorded rather than invented.
8. **`route.nightly` still raises `NotYet`.** The durable reconcile it stubs is
   implemented as `intentions.reconcile_durable` and registered as the
   `intentions` faculty; `mind/route.py` is task 14's file and Part B did not
   edit it.
9. **`mind/__init__.py` was not touched.** Three sessions are editing `mind/`
   in parallel and the new modules are imported lazily by
   `mind/faculties.py`; adding them to the package's eager imports would make
   `import mind` fail on any one of them breaking.

### Tests and lint

```
uv run pytest tests/rules/test_mind_becoming.py tests/rules/test_mind_rituals.py \
              tests/rules/test_mind_episodic.py tests/rules/test_mind_people.py \
              tests/rules/test_mind_intentions.py tests/contract/test_store.py -q
221 passed
```

| file | tests |
|---|---|
| `tests/rules/test_mind_becoming.py` (becoming, the digest schema, the two deps, the views) | 39 |
| `tests/rules/test_mind_rituals.py` | 37 |
| `tests/rules/test_mind_episodic.py` | 34 |
| `tests/rules/test_mind_people.py` | 37 |
| `tests/rules/test_mind_intentions.py` | 23 |
| `tests/contract/test_store.py` (updated for 0008) | 51 |

`make lint` clean over the whole tree. `uv run python -c "import mind"` and
`uv run python -c "import brain.app"` pass after every edit. `make test` was
not run (the brief forbids it while five sessions share the tree). Nothing over
5 MB under `bench/`: `bench/18/partB/` is 20 KB.

Not verified here: the faculties have never run against a real gateway or a
real digest -- every model call in these tests is a stub, and Part F is the
first time one meets a tier. The migration has not been applied to the live
store; it runs at the next brain start, which Ryan does.

## Part C: predict and the reflective faculties

Nine scheduler jobs and seven new `mind/` modules. Everything runs behind
`BRAIN_MIND_LOOP` and its own knob; nothing reached a tier, the live store or
the robot in this part.

### What was built, and where

| what | module | job | state | ledger |
|---|---|---|---|---|
| predict: gate, digest, prompt, parse, ground truth, Brier, skill, consume | `mind/predict.py` | `mind_predict` | `mind.predict` | `predict_forecast`, `predict_scored`, `predict_consume`, `predict_nightly` |
| loom: the arm-and-fire mechanism both it and reverie use | `mind/loom.py` | `mind_loom` | `curiosity.loom-*`, `mind.loom` | `reflective_pass`, `reflective_nightly` |
| reverie: the second `Spec` over loom's mechanism | `mind/reverie.py` | `mind_reverie` | `curiosity.reverie-*`, `mind.reverie` | same, `family: reverie` |
| replay: cursor, signature, priors, arm, prune, mood residue | `mind/replay.py` | `mind_replay` | `mind.replay` | same, `family: replay` |
| preoccupation: the slice, the anti-echo gate, decay, cap, cool | `mind/preoccupation.py` | `mind_preoccupation` | `mind.preoccupation`, `curiosity.preoccupation-*` | same, `family: preoccupation` |
| belief: buckets, tiling tally, graduate, demote, nightly decay | `mind/belief.py` | `mind_belief` | `mind.belief` | `belief_graduated`, `belief_demoted` |
| the shared reflective machinery, the three residents, the drain | `mind/residents.py` | `mind_curiosity_decay`, `mind_rest_beats`, `mind_writeback` | `mind.reflective`, `mind.writeback`, `mind.rest_beats`, `mind.curiosity_decay`, `curiosity.*` | `mark_moment`, `note_curiosity` (`source: memory`) |
| the nine handlers, the knobs, the phases, the yield | `brain/mind_loop/reflective.py` | -- | -- | -- |

Each of the six engines registers a nightly `Faculty` through Part A's
`register_faculties()` hook, all Tier B at priority 1 except belief, which
makes no model call. `mind/faculties.py`'s `ORDER` already places them at
80-90, after the memory is written; none declares a `deps`, because none of
them reads the becoming digest -- their substrate is the moment and lived-beat
ledger, which every faculty above them has already written by the time they
run.

The one additive call site in `loop.py` is at the end of `MindLoop.attach`:
`reflective.register_jobs(scheduler, self)` inside a `try`, with the module
imported in the same block so a tree without it still attaches. Nothing in
`app.py` was needed.

### The job table

Produced from the code by `bench/18/partC/job-table.py`
(`bench/18/partC/00-job-table.md`).

| job | cadence | refractory | phase | cap | knob | default | tier/pri | quiet | ambient |
|---|---|---|---|---|---|---|---|---|---|
| `mind_predict` | 300 s | -- | -- | -- | `BRAIN_MIND_PREDICT` | on | b/1 | yes | yes (`mark_ambient`) |
| `mind_loom` | armed, self re-arming | 900 s | 0 s | 4 live arms | `BRAIN_MIND_LOOM` | on | b/1 | yes | at the tier call |
| `mind_reverie` | armed, self re-arming | 1500 s | 300 s | 3 live arms | `BRAIN_MIND_REVERIE` | on | b/1 | yes | at the tier call |
| `mind_replay` | armed, self re-arming | 600 s | 150 s | -- | `BRAIN_MIND_REPLAY` | off | b/1 | yes | at the tier call |
| `mind_preoccupation` | armed, self re-arming | 1800 s | 450 s | 2 alive concerns | `BRAIN_MIND_PREOCCUPATION` | on | b/1 | yes | at the tier call |
| `mind_belief` | armed, self re-arming | 900 s | 600 s | -- | `BRAIN_MIND_BELIEF` | off | -- | yes | n/a, no tier call |
| `mind_curiosity_decay` | 300 s | -- | -- | 8 durable / 10 reflective / 10 ephemeral | `BRAIN_MIND_CURIOSITY_DECAY` | on | -- | yes | n/a |
| `mind_rest_beats` | 10 s | -- | -- | -- | `BRAIN_MIND_REST_BEATS` | on | -- | yes | n/a |
| `mind_writeback` | 10 s | -- | 20 s wait | 24 pending | `BRAIN_MIND_WRITEBACK` | on | -- | yes | n/a |

Wall caps: predict 38 s, the four model faculties 90 s, belief and the decay
commit 30 s, rest beats 5 s, the drain 10 s. Every job is `quiet` (task 12
Part D): between them they fire about 26,000 times a day and `ledger` is never
pruned (store contract rule 2). What the *mind* records per pass is written
regardless -- one `reflective_pass` row per faculty pass, one row per forecast
and per scored window.

**The knob defaults are the values the rules record as live, which are not the
code defaults.** All five faculties are `False` in `inner_voice.py:410-437`
(2026-06-30), but the extraction is explicit that this is not the live value:
arch.md 3.9 records that Loom, Reverie and Preoccupation "have since earned
arm-and-fire voice paths", which the rules doc reads as "they were switched on
in the live knob file". So those three default on. Replay and belief default
off: arch.md does not name them, so the code default *is* the recorded live
value, and belief is additionally measured inert.

**Two of the rules' three "every spin" residents are 10 s jobs and one is a
300 s job**, because that is the cadence each rule gives: rest beats and the
writeback drain ran every spin (`IV:2512-2545`, `IV:515-525`), the curiosity
decay commit every 300 s (`IV:2551-2555`).

### Why five of the nine are *armed* jobs

The phase offsets exist so "equal cadences don't align and stampede the 35B
after a restart" (`inner_voice.py:695-697`, P0.3 2026-06-30). An `every_s` job
cannot carry one: `Scheduler.arm()` recomputes every `every_s` job's first fire
from a single instant at `start()`, which would put loom and belief -- both on
a 900 s refractory -- on the same tick for ever, offsets or not. A job with no
schedule of its own is armed by `schedule_in` and re-arms itself from inside
its own run (task 12 Part D's mechanism for the integration probes), so
`add_job(spec, handler, delay_s=offset)` gives each faculty its exact phase and
every fire after it stays that far from its neighbours. The refractory is
*also* enforced against `mind.reflective`'s persisted stamp, because the stamp
is what survives a restart (`IV:2570-2573`) and an arming does not.

The handler re-arms in a `finally`, on every path -- knob off, refractory not
up, nothing to work on, model failure, held. An armed job that returned without
re-arming would stop the faculty for the life of the process.

**That is also why those five are not `mark_ambient`.** `Scheduler.run_job`
refuses a held ambient job's fire *before* the handler runs (`scheduler.py`,
the `HELD` branch), so an armed ambient job would never re-arm and would stop
on the first reply. The yield rule is applied one layer in instead: each
handler asks `MindLoop.held()` on the line before the gateway call and records
`note_held` on the same `SpeechHold` object the scheduler owns, so
`/health.mind.hold.held_by` names the faculty (`mind.loom`, `mind.reverie`, ...)
and the numbers are the same ones `/health.scheduler.hold` reports. `mind_predict`
is an `every_s` job, which the scheduler re-arms at dispatch whatever happens,
so it is `mark_ambient` in the ordinary way. This is difference C4 below.

### Predict: the Brier gate and the null

**The null is `mind/rhythm.py`'s `null_probabilities`** -- task 14 Part A's
explicit definition of rule 162 (`docs/rules/mind-affect.md:348`,
`predict.py:40,198-219`) -- and nothing in `predict.py` re-derives a
probability of its own. `prepare()` calls `rhythm.expected_for(baseline, cell)`
and hands the result straight to `rhythm.null_probabilities`, and the prompt
prints those seven numbers as the prior with the rules' own instruction:
"START from them and move UP or DOWN ONLY when a specific fact gives a
concrete reason" (`predict.py:479-506`). `test_mind_predict.py::
test_the_prior_in_the_prompt_is_the_rhythm_null` asserts the *identity* --
`pass_.null == rhythm.null_probabilities(...)` -- rather than re-checking the
arithmetic, which is `test_mind_rhythm.py`'s job.

The null's own definition, for the record (rule 162, and the port's fix of
discrepancy 6, `mind/rhythm.py:98-108,447-487`):

    music_start   = 0.05 if music playing else music_p        (music_p    null 0.20)
    leaves_room   = max(0.05, 1 - presence_p) * (1 if present else 0.1)
    arrives       = 0.05 if present else presence_p           (presence_p null 0.50)
    exchange      = min(0.9, heard_per_hr / 2)                (heard      null 0.50)
    desk_activity = 0.85 if present else 0.05
    quiet         = 0.10 if present else 0.40
    drinks        = 0.35 if present else 0.05
    ... each clamped to [0.05, 0.95] and rounded to 2 dp.

`HEARD_PER_HR_NULL = 0.5` is the port's written-down replacement for the
omission the extraction found: in RRRobot `_expected_coarse` never returned
`heard_per_hr`, so `exchange` was the constant 0.25 *by accident*. It is 0.25
here by decision, which is what makes a Brier comparison against the null mean
anything (`REWRITE-PLAN.md` 6.4, "the port defines the null explicitly").

**The Brier** (`predict.py:240-249`): over the union of predicted and occurred
events, the mean of `(p - 1[occurred])^2`, an occurred but unpredicted event
counting as `p = 0.05` -- "you said ~nothing would happen; it did" -- rounded
to 4 dp. Scoring compares the model's Brier against the Brier of *the null
dict stored on that row*, not a null recomputed later.

**The gate and its consume rule.** Rule 164 and `mind/rhythm.py:consumes`:
`predict_consume AND n_scored >= 100 AND llm_brier < null_brier`. The knob is
authoritative (Ryan 2026-06-13, "no need for a shadow gate, turn it on") and
defaults off. Discrepancy D7 records that in RRRobot the skill test was
*advisory* -- the knob alone opened the door -- and `REWRITE-PLAN.md` 6.4
describes a real gate; the port makes it real, and keeps the advisory: when the
knob is on and the skill test has not been passed, the consumable carries
`below_skill_gate: true` (`predict.py:381-386`'s record, now a record of a
refusal rather than of a bypass). Behind the gate sit the three consumption
paths verbatim: LIKELY-NEXT (top non-`quiet`, non-`desk_activity` event at
`p >= 0.6`, only with `predict_likely_next`, off since 2026-06-17 because "the
forecaster ties the rhythm null ~78% of the time ... the null PARAPHRASED"),
SURPRISE (fresh within 360 s), and the OFFER (`music_start >= 0.7` ->
`music_pick`, only with `predict_offers` and engagement `receptive` within
120 s). The consumable and its `ledger` row are written **every run, idle or
not**.

### The two drains

`mind-inner-voice.md` s1.2 lists two, and D2 gives each an owner:

1. **The writeback drain** is built here: `residents.writeback_drain`, job
   `mind_writeback`, every 10 s. A pending entry waits at least
   `VOICED_WAIT_S` 20 s, is dropped unwritten past `VOICED_GIVEUP_S` 2,400 s
   ("must COVER that TTL + delivery lag"), and the pending ledger is capped at
   24 -- all `IV:515-519` verbatim. A resolved-voiced entry folds back as a
   moment carrying the faculty's own source ("no confab-laundering of glib
   thoughts"), and for preoccupation the same hook runs the cool
   (`preoccupation.cool_from_writeback`: the decayed strength halves and `last`
   re-baselines -- "said out loud, it weighs less").
2. **The proposer self-effect drain** is already resident and is recorded, not
   rebuilt: 4.3's port note makes the proposer's writes tool calls, so there is
   no spool to drain, and task 14 applies the grammar lines it still emits
   in-process at parse time (`loop.apply_self_effects`). The rule that survived
   the port is *apply once, never retry* ("a failure drops the intent rather
   than retry-storming", `IV:1254-1255`), and it lives where it runs.

**The writeback drain cannot fold anything back yet, and this is difference C1,
not a bug.** The voiced gate is "an EXACT match -- NOT a timing/supersede
heuristic -- and can never credit an unrelated proactive/ritual/reworded
delivery to this realization (the HIGH code-review finding, closed)"
(`IV:938-948`). The identity it matches on is `source_proposal_run` on the
delivering assistant turn (`engine.py:1453-1470`), and the `turns` table has no
such column -- which is exactly what the extraction's own port note says the
drain waits for ("the writeback drain is a query over the store's runs once
`source_proposal_run` is a column"). So `residents.voiced_by_run` returns
`None` ("the store cannot say"), the entry stays pending until its 2,400 s
give-up, and no moment is written. The resolver is injected, so the rule is
tested against a fixture the way belief graduation is. See "What the store
still owes this part" below.

### The residents

* **Curiosity decay** (`residents.decay_curiosities`, 300 s): the ten-day
  durable half-life toward zero from each row's own `last_decay_ts` ("repeated
  commits compose EXACTLY, no double-counting"), the 2,700 s ephemeral one, the
  two staleness abandons (ephemeral untouched 3 h, durable untouched 30 d), the
  arm TTL, and then the three budgets enforced independently -- durable 8,
  reflective 10, ephemeral 10, each sorted by salience with the overflow
  archived.
* **Rest beats** (`residents.rest_beats`, 10 s): a moment with `source: rest`
  on every flip of `state.rest.resting`, the row `brain/turn/gates.py` is the
  sole writer of. The first sight of the row is not a flip -- a brain that
  starts while the robot is already dozing has not just dozed off.
* **The writeback drain**, above.

### Coverage: every rule in these sections has a test or a reason

361 tests pass across the eight Part C files plus `test_mind_loop.py` and
`test_yield.py` (`bench/18/partC/01-tests.txt`): predict 55, residents 46,
belief 32, the reflective jobs 31, preoccupation 27, replay 23, loom 18,
reverie 7.

| rules doc section | rule | where it is tested, or why it is not |
|---|---|---|
| s9 | vocabulary, horizon, clamp, gate windows, rings, tiers | `test_constants_carry_verbatim` |
| s9 | the gate (present, or an identified person event in 1800 s) | `test_the_gate` (7 rows), `test_a_person_event_with_no_identity...` |
| s9 | the digest's eight fields | `test_the_prior_in_the_prompt_is_the_rhythm_null` (the prompt renders them); the "never its own prior predictions" rule is structural -- `digest()` reads no `mind.predict` field |
| s9 | the prompt's baseline-odds prior | `test_the_prior_in_the_prompt_is_the_rhythm_null` |
| s9 | the null model | `test_the_null_falls_back_to_the_stated_constants` + `test_mind_rhythm.py`'s null section (task 14) |
| s9 | parse: unknown keys dropped, clamp, 2 dp | `test_parse` (5 rows), `test_an_unanswered_event_keeps_the_nulls_own_odds` |
| s9 | ground truth, five sources | `test_a_user_turn_in_the_window_is_an_exchange`, `test_nothing_observed_is_quiet`, `test_drinking_is_desk_activity_and_a_drink`, `test_an_unobservable_source_is_left_out_of_the_vocabulary` |
| s9 | Brier over the union, unpredicted at 0.05 | `test_brier` (5 rows) |
| s9 | scoring, history window 400, disagree subset | `test_only_a_row_whose_horizon_passed_is_scored`, `test_scoring_compares_the_llm_against_the_null_row_it_stored`, `test_the_skill_file`, `test_the_history_window_is_400` |
| s9 | surprise and its four exclusions | `test_surprises` (4 rows) |
| s9 | consumption: the knob, the gate, likely-next, surprise, offer | `test_the_consume_gate` (4 rows), `test_likely_next` (4), `test_the_offer` (4), `test_a_stale_surprise_is_not_consumed`, `test_the_consumable_is_written_every_run_idle_or_not` |
| s9 | `rhythm.cell_key` per row | `test_the_cell_is_rhythms` |
| s9 | ring 4000 | recorded, not implemented: the store never prunes `ledger` (contract rule 2), the ruling `rhythm.ROTATE_KEEP_LINES` already carries. `KEEP_ROWS` is asserted as a constant |
| s10 | the five knobs, refractories, offsets, caps | `test_mind_loop_reflective.py::test_the_phases_are_the_rules_own_numbers`, `test_the_knob_defaults_are_the_recorded_live_values`, `test_every_faculty_module_agrees_with_the_job_table`, and each engine's `test_constants_carry_verbatim` |
| s10 | the phase offsets stagger the first fire | `test_mind_residents.py::test_the_phase_offsets_stagger_the_first_fire` (5 rows, one per faculty) |
| s10 | the stamps persist across restarts | `test_the_stamp_is_what_survives_a_restart`, `test_seed_leaves_an_existing_stamp_alone` |
| s10 | the model is the IV appraiser's LAN Qwen (-> Tier B) | `test_loom_calls_tier_b_at_priority_one` |
| s10.1 | substrate = recent moments + lived beats | `test_substrate_is_moments_and_lived_beats_in_time_order`, `test_substrate_windows` (4 rows) |
| s10.1 | grounding: ids resolve, >=1 watch term traces | `test_grounding_needs_both_halves` (4 rows), `test_the_grounding_gate_refuses` (3), `test_a_fabricated_anchor_never_resolves`, `test_the_kind_letter_must_match` |
| s10.1 | the arm: salience 0.5, the open-vocab trigger, `REFLECTIVE_CAP` | `test_a_grounded_realization_arms_a_durable_curiosity`, `test_the_three_budgets_are_separate` |
| s10.1 | the arm caps, 4 and 3 | `test_the_arm_cap_is_checked_before_the_model_call`, `test_an_archived_arm_does_not_count_against_the_cap`, `test_its_own_arm_cap_is_three` |
| s10.1 | writeback: only a voiced realization folds back | `test_only_a_voiced_realization_folds_back`, `test_the_writeback_drain` (5 rows), `test_the_drain_honours_the_writeback_knob`, `test_the_pending_ledger_is_capped_at_24` |
| s10.2 | the cursor, and leaving it on an unreplied user turn | `test_the_pass_takes_the_latest_reply_and_the_turn_before_it`, `test_a_batch_ending_on_an_unreplied_user_turn_is_left`, `test_the_cursor_advances_only_after_a_judgment`, `test_another_session_is_not_replayed` |
| s10.2 | signature, Jaccard 0.40, ties to the most-seen | `test_signature` (3 rows), `test_signature_is_capped_at_twelve`, `test_match_at_040` (4), `test_a_tie_goes_to_the_most_seen_prior` |
| s10.2 | record, arm at seen 2, never actuates | `test_a_new_shape_makes_a_prior_and_a_repeat_arms_it`, `test_the_arm_is_banked_and_never_becomes_a_curiosity` |
| s10.2 | prune at 30 days unless armed or seen >= 2 | `test_prune` (4 rows) |
| s10.2 | residue 0.15 x felt, floor 0.05, firewalled | `test_the_residue` (3 rows), `test_the_residue_is_firewalled_out_of_the_days_felt`, `test_no_mood_state_drops_the_residue` |
| s10.3 | the 7/4/3/2 slice, >= 3 rows | `test_the_slice_is_not_a_recent_n`, `test_fewer_than_three_rows_is_no_pass` |
| s10.3 | grounding: >= 2 distinct beats, >= 1 non-reflective | `test_the_grounding_gate` (4 rows), `test_the_same_beat_cited_twice_is_one_beat` |
| s10.3 | add or reinforce, cap by construction | `test_a_shared_beat_reinforces_instead_of_adding`, `test_the_store_is_capped_by_construction` |
| s10.3 | decay 0.5/day, alive at 0.25, top two | `test_the_decay` (4 rows), `test_alive_returns_the_top_two` |
| s10.3 | prune at 0.25 or `last` older than 7 days | `test_prune` (3 rows), `test_pruning_a_concern_deletes_its_arm`, `test_the_seven_day_arm_is_subsumed_by_the_decay` |
| s10.3 | the arm: person-locked, 21600 s, TTL 172800 s | `test_the_arm_is_person_locked_and_expires_in_two_days`, `test_a_watch_term_that_is_not_in_the_cited_beats_arms_nothing`, `test_the_arm_ttl_is_the_decay_not_a_second_policy` |
| s10.3 | cool on a verified voiced ask | `test_the_cool_halves_the_decayed_strength_and_rebaselines`, `test_a_voiced_preoccupation_cools_its_concern`, `test_cool_from_writeback_ignores_another_facultys_entry` |
| s10.3 | alive concerns ride the brief as `ON MY MIND:` | `preoccupation.alive()` is built and tested; the brief *line* is `brain/mind_loop/brief.py`'s, task 14's file and not this part's. Recorded as difference C5 |
| s10.4 | the four buckets | `test_the_four_buckets` (8 rows) |
| s10.4 | tally: one 900 s window, 450 s floor, tiling, bucket at start | `test_a_tally_updates_the_marginal_and_the_cell`, `test_a_second_pass_inside_450_s_is_refused`, `test_the_windows_tile`, `test_the_bucket_is_taken_at_the_window_start` |
| s10.4 | graduate: 48 samples, 0.25 margin, base band | `test_graduation_needs_all_three` (6 rows, against a fixture), `test_the_verdicts_wording`, `test_a_rare_cell_reads_rarely` |
| s10.4 | demote under 0.15, not gated by the band | `test_demotion` (2 rows), `test_demotion_is_not_gated_by_the_base_band` |
| s10.4 | nightly decay 0.98 once per calendar date | `test_the_decay_is_mean_preserving_and_once_a_day`, `test_the_nightly_decay_is_stamped_with_the_target_date` |
| s10.4 | consumers note-only; correspond lists today's | `test_todays_graduations_are_listed_for_correspond` |
| s10.4 | "nothing graduates on realistic behavior" | `test_the_measured_best_in_gate_edge_does_not_clear_the_bar`, `test_a_realistic_tally_run_graduates_nothing` -- the inertness is the reason graduation needed a fixture, and is itself asserted |
| s11 | three budgets, the two half-lives, the abandons | `test_durable_decay_composes_exactly`, `test_ephemeral_decays_on_its_own_half_life`, `test_staleness_abandons` (4 rows), `test_the_three_budgets_are_separate`, `test_an_expired_arm_is_dropped` |
| s11 | near-dup reinforce, resolved-frivolous refractory, resolve, progress, render | not this part's: they belong to the `curiosity` engine, which no slice has built (it is not in `faculties.ENGINE_MODULES`). Only the decay commit and the budgets were assigned here (task 14 Part C.5). Recorded as difference C6 |
| s1.2 | rest transition beats | `test_rest_beats` (4 rows), `test_no_rest_row_is_not_a_beat`, `test_the_rest_beat_job` |
| s1.2 | the curiosity decay commit every 300 s | `test_the_curiosity_decay_job`, and the job table test |
| s1.2 | the writeback drain, every spin | `test_the_writeback_drain`, `test_the_writeback_job_cools_a_voiced_preoccupation` |
| s1.2 | the proposer self-effect drain | already resident in `loop.apply_self_effects` (task 14); its apply-once rule is `test_mind_loop.py`'s. Not rebuilt -- see "The two drains" |
| s3 | `REFLECTIVE_SOURCES`, and `lived` never in it | `test_constants_carry_verbatim` |
| 6.1 | ambient consumers yield while the robot speaks | `test_a_held_faculty_yields_and_does_not_stamp`, `test_only_predict_is_marked_ambient`, and `test_yield.py`'s adopted-valve test |
| 6.4 | one job per reflective faculty | `test_the_nine_jobs_and_their_shapes`, `test_register_jobs_arms_each_faculty_at_its_offset` |
| D2/D3 | every faculty grounds on the target date | `test_the_nightly_grounds_on_the_target_date_not_today` (predict), `test_the_nightly_prunes_against_the_target_date` (preoccupation), `test_the_nightly_decay_is_stamped_with_the_target_date` (belief), `test_the_nightly_prunes_on_the_target_date` (replay), `test_an_arm_that_expired_before_the_target_date_is_not_live` (loom) |

### Differences from the rules, and the decisions taken

**C1. The writeback drain is built and inert, pending `source_proposal_run`.**
Described above. It is inert in the same sense belief graduation is: the rule
is implemented and tested against an injected resolver, and the reason it
produces nothing on live data is recorded rather than papered over with a
timing heuristic the rules explicitly forbid.

**C2. The reflective faculties' `ledger` rows go in under `source: appraiser`
with a `family`.** `ledger.source` is CHECK-constrained to fifteen values and
migration 0008 is Part B's, so this part did what task 12 Part C did for the
memory tools ("they went in as `gateway` carrying `family: memory` in the
payload"). `appraiser` was chosen over `memory` because
`brain/context/recall.py:136` reads `memory` into prompts and a Beta tally or a
forecast must never be retrieved as if it were something the robot was told;
`appraiser` is the mind's own model-output ledger and is not in recall's set.
The moment and curiosity rows these faculties write keep `source: memory`,
because they *are* that shape and recall is meant to find them. See "What the
store still owes this part".

> **Superseded 2026-09-07 04:55Z, before the night** (see "Pre-night state"
> at the end of Part A): migration 0008 landed with the six values, and each
> faculty now writes its own -- `predict`, `loom`, `reverie`, `replay`,
> `preoccupation`, `belief` -- with the `family` field kept and the moment and
> curiosity rows still `memory`. `mind.residents.LEDGER_SOURCE` is gone;
> `loom`'s two shared write sites take the source from `spec.name`, which is
> what gives reverie its own value. Recall's `LEDGER_SOURCES` is unchanged.

**C3. The curiosity decay commit defaults on, where RRRobot gated it off.** In
the daemon the commit ran "every 300 s when `INNER_VOICE_CURIOSITY_CREATE=1`
(code default off)" -- so on the default branch salience never decayed on the
awake path at all. Every reflective arm is written at salience 0.5 into budgets
that abandon their overflow "sorted by salience", so an un-decayed salience
makes the three caps arbitrary. `BRAIN_MIND_CURIOSITY_DECAY` is on by default
and the knob is the way back.

**C4. The five faculty jobs yield at the Tier call, not at the fire.** The
reasoning is in "Why five of the nine are armed jobs" above: an armed ambient
job would never re-arm. Same valve, same counters, same `/health` numbers.

**C5. `preoccupation.alive()` is built; the `ON MY MIND:` brief line is not
wired.** The line belongs to `brain/mind_loop/brief.py` (task 14's file, not
this part's) and the rule for it is that alive concerns ride below the reorder
fence and are stripped from the brief key -- `brief.py:377-378` already lists
`ON MY MIND:` among the standing prefixes and
`mind-inner-voice.md` 1.1's normalisation already strips it, so the wiring is
one call in `brief.build`. Named for whoever owns `brief.py` next.

**C6. Only the curiosity decay and the three budgets were built, not the
`curiosity` engine.** s11 has fourteen rules; task 14 Part C.5 assigned this
slice the *decay commit*, and `mind/faculties.py`'s `ENGINE_MODULES` has no
`curiosity` entry, so `add`/`spike`/`progress`/`resolve`, the near-dup
reinforce and the resolved-frivolous refractory have no home yet. The rows this
part decays are the `curiosity.<slug>` state rows
`brain.tools.memory.note_curiosity` and `route_effects.note_curiosity` write.

**C7. Predict's Brier is scored over the *observable* vocabulary.** RRRobot read
five local files for ground truth; on this box person events and presence
samples are perception (6.3, not built) and the music log is Part D's
scrobbler. Scoring an event whose source cannot be read as "did not happen"
would credit the forecaster with a truth nobody observed, so `truth()` returns
the observable set alongside the occurred set and the scorer restricts both `p`
and `null` to it. The Brier formula itself is verbatim (the union of predicted
and occurred). Today that set is `{exchange, quiet}`; it widens by itself as
perception and the scrobbler land.

**C8. Predict's nightly `Faculty` is the scoring pass, not a forecast.** A
forecast is a claim about the next fifteen minutes and there is nobody to
forecast for at 03:00. The night's pass scores every window that closed inside
the target day, recomputes the skill file and writes the ledger row; the
`*/5` job is where the model call lives. It is registered Tier B at priority 1
all the same, as Part A.3 asks.

**C9. The moment and curiosity writers are repeated in `mind/residents.py`.**
`mind` depends on nothing and a nightly faculty runs in a *spawned* process
holding only a store, so it cannot be handed
`brain.mind_loop.route_effects.mark_moment`. The two payload shapes are that
function's, field for field, so a reader of `ledger` cannot tell which process
wrote a moment. The right fix is for `route_effects` to call
`mind.residents.admit_moment` rather than the other way round; it was not made
here because `route_effects.py` is task 14's file.

**C10. The four faculty prompts are new text.** `model._LOOM_SYS`,
`_REVERIE_SYS`, `_REPLAY_SYS` and `_PREOCC_SYS` are in
`inner_voice_model.py`, which the extraction lists in its prompt table but does
not carry verbatim. The prompts here are written to the rules' described
output contract (a realization/concern, the beat ids it rests on, the watch
terms) and live as module constants rather than in `prompts/`, because a
spawned nightly process has no `prompts_root`. If the RRRobot text is wanted,
it is a straight substitution of four constants.

**C11. `replay.push_residue` recomputes the mood baselines.** `mood.nudge`
needs the valence and arousal baselines the tick computed, and the tick does
not persist its inputs. They are recomputed from the mood row's own stored
fields with `weather=0.0` and `alone=False`; a 0.15 x felt residue cannot cross
a band either way.

### What the store still owes this part

Messaged to Part B, which owns migration 0008, and to whoever next owns
`turns`:

1. **`ledger.source` values.** Six would let these rows be labelled honestly:
   `predict`, `loom`, `reverie`, `replay`, `preoccupation`, `belief` -- or one
   shared `faculty` if the CHECK is to stay short, since every row already
   carries a `family`. Until then they are `appraiser` + `family` (C2), and the
   switch is one constant, `mind.residents.LEDGER_SOURCE`.
   **Done 2026-09-07**: 0008 added all six and the switch was thrown; the
   constant is gone and each faculty module spells its own name.
2. **`source_proposal_run` on the delivering assistant turn.** Either a column
   on `turns` (with `shape`, `was_silent`, `spoken` -- the meta stamp
   `engine.py:1453-1470` writes) or a `ledger` row per delivery outcome. It is
   what the exact-identity voiced gate needs, and without it the writeback
   drain folds nothing back (C1). The producer would be one line at the end of
   `MindLoop.run_deliver`, where `outcome.state` and the spool record's
   `run_id` are both in hand.
3. **No new `state` key was needed.** `state` has a free TEXT key, so
   `mind.predict`, `mind.replay`, `mind.preoccupation`, `mind.belief`,
   `mind.reflective`, `mind.writeback`, `mind.rest_beats`,
   `mind.curiosity_decay` and the `mind.loom` / `mind.reverie` rows all landed
   without a migration.

### Tests and lint

`bench/18/partC/01-tests.txt`, 2026-09-07 04:19 UTC. 361 passed across the
eight Part C files plus `test_mind_loop.py` and `test_yield.py`:

| file | tests |
|---|---|
| `test_mind_predict.py` | 55 |
| `test_mind_residents.py` | 46 |
| `test_mind_belief.py` | 32 |
| `test_mind_loop_reflective.py` | 31 |
| `test_mind_preoccupation.py` | 27 |
| `test_mind_replay.py` | 23 |
| `test_mind_loom.py` | 18 |
| `test_mind_reverie.py` | 7 |

Every one is table-driven from the rules doc with a fake clock, a real SQLite
store in `tmp_path` and a stub gateway; nothing here reaches a model, a tier,
the live store or the robot. `uv run ruff check` is clean over every file this
part touched, and `import mind` and `uv run python -c "import brain.app"` both
pass.

Two tests owned by task 14 needed their expectation widened by this part's one
additive call site, and were updated rather than left red:
`test_mind_loop.py::test_the_jobs_register_on_a_real_scheduler` (ten jobs
became nineteen; it now asserts the first ten are `loop.JOB_SPECS` in order)
and `test_yield.py::test_attaching_adopts_the_schedulers_valve_and_declares_the_ambient_job`
(the ambient set is `[mind_appraise, mind_predict]`).

Not verified: nothing in this part has run against a tier, the live store or
the robot -- Part F is where the reflective jobs first fire for real. The four
faculty prompts have never been sent to Tier B, so their JSON contract is
tested against the schema and stub replies only.

## Part D: briefing and music

One sentence of `REWRITE-PLAN.md` 6.4 is the whole of this part:

> Music scrobbling and the briefing fetch are scheduler jobs that consult the
> integration's reachability first and record "skipped, unreachable" in the
> ledger instead of failing. The briefing summarize job runs on Tier A at
> priority 2 when there is a fresh cache and writes "no news today" otherwise.

Both halves are **new behaviour**, not a port. `docs/rules/mind-faculties.md`
s26 (*Not found*) says so outright: "Reachability checks or a 'skipped,
unreachable' ledger entry for music-scrobble or briefing-fetch" and "A 'no news
today' output in briefing-summarize" do not exist in RRRobot. D10 and D11 say
what does exist instead — a missing cache exits 1 with no write, a stale one is
used as-is, and the scrobbler "swallows every error and exits 0 silently".

### D.1 What was built, and where

| file | new? | what |
|---|---|---|
| `mind/src/mind/music.py` | new, 439 lines | s22's three rules as functions, the day's rows, the `music` faculty, and the shared digest-row merge |
| `mind/src/mind/briefing.py` | new, 453 lines | s21's summarize half: the cache reader, the freshness rule, s21's prompt, the three branches, the `briefing` faculty |
| `brain/src/brain/mind_loop/briefing_music.py` | new, 268 lines | `mind_music_scrobble`: consult `state.integration.roon`, read, record |
| `brain/src/brain/integrations/briefing.py` | additive | the cache moves to `state.briefing.cache` and now carries `items`: the headlines the summary reads |
| `brain/src/brain/integrations/roon.py` | additive | `MUSIC_ZONE`, `RoonNowPlaying` with a source seam, and `stub_now_playing` — the shipped reader, which answers nothing and says why |
| `brain/src/brain/mind_loop/loop.py` | +11 lines | one additive call site in `attach`, beside Part C's |
| `deploy/brain.env.example` | +37 lines | a "BRIEFING AND MUSIC" section |
| `docs/contracts/store.md` | additive | `state.briefing.cache`, `state.mind.briefing`, `state.mind.music`, and the scrobble's `ledger` row |

**No migration.** `ledger.source` is CHECK-constrained and 0008 is Part B's;
one migration per slice is how a slice keeps its night. Both jobs write
`source = "integration"`, which the schema already allows and which the
briefing fetch has used since task 12: the scrobble *is* the Roon
integration's reading of the world, taken by the job that consults its status
row first, and `writer` says which module took it. A `music` or `briefing`
source would be migration 0009, owned by nobody in this slice, and would buy
one `WHERE` clause.

**No change to `app.py`.** The scrobble job registers from `MindLoop.attach`,
which `app.py` already calls (`self.mind.attach(self.scheduler)`), and the
briefing fetch registers from `build_integrations`, which it already calls.
Nothing was needed and nothing is offered.

### D.2 The job table

Both jobs, as the scheduler holds them (`bench/18/partD/smoke.txt`, generated
by `bench/18/partD/smoke.py`):

| job | schedule | misfire | quiet | cap s | consults | writes | owner |
|---|---|---|---|---|---|---|---|
| `briefing_fetch` | `17 */3 * * *` | skip | no | 120 | `state.integration.briefing` | `state.briefing.cache` | `integrations` |
| `mind_music_scrobble` | `*/10 6-23 * * *` | skip | **yes** | 45 | `state.integration.roon` | `state.mind.music`, one `ledger` row per track | `mind_loop` |

and the two nightly faculties, in the window's registry beside the sixteen the
other parts registered:

| order | faculty | tier | pri | timeout s | deps | model |
|---|---|---|---|---|---|---|
| 94 | `briefing` | a | 2 | 120 | `daily_digest` | one `complete`, deadline 60 s |
| 96 | `music` | a | 2 | 60 | `daily_digest` | none |

The scrobble's cadence is s1.1 verbatim — job `music-scrobble`, `*/10 6-23`,
misfire `skip`, `model: false` (`jobs.yaml:46-50`) — hours included: nobody
scrobbles the night, and the port did not widen them the way `presence-log`
was widened in June, because a scrobble is about the household's day rather
than the room's occupancy. The fetch's `17 */3` is task 12's own re-derivation
and was not touched.

**Why the scrobble is a `mind_loop` job and the fetch an integration one.**
The fetch is a network call whose only consumer is its own cache. The scrobble
is a reading of the world *the mind keeps*, in the mind's rows, read by
becoming's corpus (s4.2 §4), the daily digest's Music row (s20), predict's
digest ("music (scrobble within 45 min)", s9) and rhythm's music-on window.
Task 14 put every such tick on the mind's loop and Part C registers its nine
the same way, from the same `attach`.

**Why the scrobble is `quiet` and the fetch is not.** `JobSpec.quiet` keeps the
`jobs` row and writes no `ledger` history (task 12 Part D). The scrobble fires
103 times a day and, on this box, refuses 103 times; `ledger` is never pruned
(`docs/contracts/store.md` rule 2). So the refusal is written to
`state.mind.music.last_check` **every** fire and to `ledger` only when the
reason changes — the per-transition shape task 12 chose for the status row
itself. D11 asks for the skip to be recorded, not for it to be recorded a
hundred times a day. Eight fetches a day is a record rather than a flood, so
`briefing_fetch` records every skip, as task 12 built it.

**Not `mark_ambient`.** Neither job makes a model call, so 6.1's yield rule has
nothing to protect and holding them would only lose readings while the robot
talks. The two *faculties* are held like every other window faculty, by tier
and priority at the gateway (Part A.5).

### D.3 The digest fields written

s20's daily digest is Part B's faculty (`mind/becoming.py`,
`nightly_daily_digest`, ORDER 5) and it writes the whole block. Part D owns two
of its five rows and writes them **after** it, by dependency:

| row | writer | from |
|---|---|---|
| `around`, `mood`, `objects` | Part B, `daily_digest` | the corpus |
| `music` | Part D, `music` faculty | the scrobbler's `at`-keyed `ledger` rows for the target date, `title — artist`, last 12 |
| `news` | Part D, `briefing` faculty | `state.mind.briefing.today`, first 3 lines of the last 800 chars |

`music.set_digest_row` merges one row into `state.mind.daily_digest` and
replaces the whole payload if its `date` is not the target date — half of
yesterday's block is worse than none of it.

And the two rows of their own:

* **`state.mind.briefing`** — `{date, today, status, why, fetched_at, age_s,
  fresh_s, items, sources}`, written in **every** branch, which is D10's
  correction. `today` is exactly one of three strings: the summary, `no news
  today`, or s21's own sentinel `digest model unavailable`. It is the field
  `mind/becoming.py`'s `_news_lines` already read (Part B wrote that reader
  against a row Part D had not built yet; the handshake is asserted in
  `test_becomings_news_reader_reads_this_faculty_s_field`).
* **`state.mind.music`** — `{last, recent, last_check, last_skip, day}`.
  `last_check` is written on every fire including a refusal; `last_skip` is
  kept separately so a skip never erases what was playing.

**s20's music-key bug, fixed on both sides.** The recorded bug is that the
daily digest "filters `music_log.jsonl` rows on `ts`, but the scrobbler writes
`at`, so the Music row is always empty", and 6.4 as corrected says it is
"fixed in the port, not carried". The fix here is a contract rather than a
patch: the scrobbler writes **`at`** (a local ISO stamp, `music-scrobble.py:68`)
into a `ledger` row tagged `{"event": "scrobble"}`, and every reader reads that
one shape. Part B's `_corpus_music` accepts `at` or `ts`; `mind/music.py`
writes and reads only `at`. The test that holds the line runs the *scrobbler*
and then Part B's *daily digest* and asserts the row is not empty and that both
paths produce the same twelve strings
(`test_the_faculty_merges_into_the_block_becoming_wrote`).

### D.4 The three branches of the summary, and the freshness window

| the cache is | `state.mind.briefing.today` | model call |
|---|---|---|
| fresh, with items | the summary: an opener, `## Highlights`, 5-7 stories | one, Tier A priority 2, deadline 60 s |
| absent, empty, unstamped or stale | `no news today` | **none** |
| fresh, but the call failed or was held | `digest model unavailable` | one, refused |

The middle row makes no call on purpose: with no fresh cache there is nothing
to summarise, and asking a model for a briefing anyway is asking it to invent
one. The bottom row is s21 verbatim — "on failure writes a sentinel 'digest
model unavailable' and records health `briefing_digest` false" — kept for its
recorded reason, "silence is exactly what hid the system-cron keychain bug"
(`briefing-summarize.py:20-21`). The `ledger` row carries `briefing_digest:
false`, which is that health key.

**`FRESH_S = 21600` (6 h) is new design and here is the derivation.** The
port's fetch runs `17 */3 * * *`, so the newest cache the window can ever see
is the 23:17 one: the window opens at 01:45, *before* that night's 02:17 fetch.
One fetch cadence (3 h) would therefore call a perfectly normal night stale.
Two cadences means at least one whole fetch produced nothing — the box was
offline, or every source refused — and that is when there is no news to speak
of. It sits far below the scheduler's own `after:` staleness bound of 26 h
(s1, `scheduler.py:35`), so a two-day-old cache can never read as news. Knob
`BRAIN_BRIEFING_FRESH_S`.

**Why a stale cache is not summarised as if it were fresh.** s21 uses one
as-is. That puts yesterday's headlines into today's memory, under today's date,
in the robot's own voice, and it reaches the daily digest's News row from
there. "no news today" is the honest line and it is the one 6.4 asks for.

### D.5 The stubs, and the tests over them

Nothing in this part opens a socket, and the brief's "the stub path is the
tested path" is literal:

* **A stub briefing source**: `httpx.MockTransport` answering RSS and Atom
  bodies, exactly as task 12 Part D tested Home Assistant. `parse_items` is two
  regexes over `<item>`/`<entry>` titles, with CDATA, entities and markup
  cleaned twice (a feed carries markup either as a real `<b>` in CDATA or as an
  escaped `&lt;b&gt;` in an Atom `type="html"` title; a headline is a
  stranger's string on its way into a `state` row and then a model call).
* **A stub Roon core**: a coroutine standing in for a transport this port does
  not have. `brain/integrations/roon.py` ships `stub_now_playing`, which
  answers `None`; the tests pass a queue of readings in its place.
* **A stub gateway**: the pool's `complete` signature, as Part B's tests use.

| file | tests | what they hold |
|---|---|---|
| `tests/rules/test_mind_briefing.py` | 32 | the three branches, the freshness table (five ages including both sides of the boundary), the sentinel and its health key, `GatewayHeld`, the prompt's 5-7 stories / opener / `## Highlights` / "do not invent" / "do not pad", the 30-item cap and dedupe, s20's News row (3 lines, last 800 chars), registration, JSON-serialisability |
| `tests/rules/test_mind_music.py` | 25 | s22's change rule as a table (8 cases), the `at` key and its locality, the tag truncation, `skipped` recorded without a log row, the target-date filter, the `title — artist` row, the merge into Part B's block, the dependency gap, registration |
| `tests/rules/test_integrations_briefing_music.py` | 22 | `parse_items` over RSS/Atom/junk/caps, the fetch's cache and its counts-only ledger row, the unreachable fetch leaving the cache alone, the scrobble's consult-before-read (the reader is *not called*), the one-row-per-transition rule, the shipped stub's "no transport", the change rule through the job, a reader that raises, the zone knob, the off knob, the job on a real `Scheduler`, and two end-to-end paths |

The two end-to-end tests are the ones worth naming:
`test_a_stub_feed_becomes_the_nights_summary` runs the real fetch handler over
a stubbed feed and then the real faculty over a stubbed gateway, and asserts
the feed's headline reached the prompt; `test_an_unreachable_night_is_no_news_
today` runs the same path with **this box's** configuration (no
`BRIEFING_SOURCES`) and asserts the honest line.

A rule with a test or a reason, for the ones that got a reason instead:

* `LOG_KEEP = 500` (s22's JSONL ring): the port's log is `ledger`, which rule 2
  never prunes, so there is nothing to evict. The number survives as the read
  window — how far back a day's music is looked for — which is what the ring
  bounded in practice. s26 records that no reason for 500 exists.
* `JACCARD_MIN 0.18`, `SINGLETON_SCORE_MIN 1.2`, `PRUNE_DAYS 7` (s21's
  clustering and its file sweep): all three operate on a **scored**
  `all_items.json` produced by `update-cache.py`, whose scoring the extraction
  did not table, and on a `briefing/` directory of per-cluster markdown files
  the port does not have (its cache is one `state` row, replaced whole). A
  threshold without the score it thresholds would be inventing the score. The
  port dedupes identical headlines, which is the part of clustering that
  survives without one. Recorded in code as `briefing.NOT_CARRIED`, with a test
  that asserts the tuple, so "every rule has a test or a reason" is checkable
  from the code.
* `exit 1 with no write if the file is missing` (s21 Input): deliberately not
  carried — it *is* D10.

### D.6 Live status on this box

Constructed, not probed: the live probe is Part F's, and this pass reached
nothing outside the process. From `bench/18/partD/smoke.txt`:

```
- credentials file: /home/ryan/.config/hexapod/integrations.env exists=False
- roon: no ROON_CORE: the address-less path, family=None
- briefing: 0 source(s) configured, family=None
- roon now-playing reader: zone='Office' stubbed=True (transport control is not built yet)
```

**Both are unreachable, and both are an absence rather than an error.** With no
credentials file there is no `BRIEFING_SOURCES` and no `ROON_CORE`, so:

* `briefing_fetch` fires at `17 */3` and records `{"status": "skipped",
  "reason": "no sources configured"}` — the wording task 12 chose, kept.
* the nightly `briefing` faculty writes `no news today` every night, and the
  daily digest's News row is that line.
* `mind_music_scrobble` fires every ten minutes from 06:00 and records
  `skipped, unreachable` with the detail "roon has not been probed" (or the
  probe's own sentence once the supervisor has run), one `ledger` row on the
  first, and `state.mind.music.last_check` on every one after.
* the daily digest's Music row is empty, correctly: nothing played that this
  brain can see.

Even with `ROON_CORE` supplied, the scrobble would record `skipped, no
transport` until the Roon transport slice lands: task 12 Part D stubbed the
family to `roon_status`, and pairing an extension is the only way to ask a core
what is playing (`roon_cli.py:36,81`). That is stated by the shipped reader
rather than implied by silence, which is the same principle as the rest of this
part.

### D.7 Differences from the brief and the rules

1. **`state.briefing.cache`, not `state.briefing`.** The brief names
   `state.briefing.cache`; task 12 wrote `state.briefing`. The key moved
   (`briefing.CACHE_KEY`), every reference is symbolic, and task 12's tests
   pass unchanged.
2. **The faculties depend on `daily_digest` rather than sorting before it.**
   The brief says "order/deps per the rules", and by the clock s1.1 puts
   briefing-summarize (21:01) and music-scrobble (every 10 min) *before* the
   daily digest (23:30) precisely so the digest's News and Music rows have that
   day's material. But Part A's `ORDER` places `briefing` at 94 and `music` at
   96 ("the outside world, last") and Part B registers `daily_digest` at 5, and
   at pool size 2 a faculty that merely sorted earlier would **race** it. So
   both keep their published order, declare `deps=("daily_digest",)`, and merge
   their row into the block afterwards. The ordering becomes a fact the pool
   enforces instead of a number two files have to agree on, and Part A's table
   did not have to change.
3. **A skip is a `state` write every time and a `ledger` row per transition**
   for the scrobble, where the brief says "records 'skipped, unreachable'".
   The reason is rule 2 (`ledger` is never pruned) against 103 fires a day; the
   record exists either way and the ledger keeps the transitions. The briefing
   fetch, at eight fires a day, records every skip.
4. **`ledger.source = "integration"` for both**, rather than a `music` or
   `briefing` source. No migration: 0008 is Part B's and one migration per
   slice is the rule this slice was run under. Recorded here so a later slice
   can widen it deliberately if the `WHERE` clause is ever worth a rebuild.
5. **The fetch parses headlines.** Task 12's cache carried per-source
   *results* (status, bytes) and no content; a summary over that is a summary
   of nothing. `items` is the smallest thing s21's prompt needs — titles, 20
   per source, 100 in the row — and the `ledger` row still carries counts only.
6. **`FRESH_S` is derived, not carried** (D.4). So is the decision to make no
   model call when the cache is not fresh; s21 had no such branch because it
   had no such outcome.
7. **The summary's register is the persona's, and the persona files are still
   placeholders.** `mind/briefing.py` asks `becoming.persona_note()` and puts
   its sentence in the prompt, so a night that ran against placeholders says so
   in the same place every other faculty does. Ryan's open item, not blocking.
8. **`MUSIC_ZONE = "any"` is accepted and not implemented.** s22 says `any`
   means "the first playing zone"; with no transport there is no zone list to
   take a first of. The constant is carried (`roon.ZONE_ANY`) and the reader
   passes whatever the knob says to its source; the resolution belongs with the
   transport.

### D.8 Not verified by this pass

* **No live fetch and no live scrobble.** No socket was opened: the live probe
  and the live window are Part F's, and this box has neither a feed nor a core
  configured. Every path above is exercised against stubs.
* **No model call.** The summary has never run against a real Tier A; the
  gateway in every test is a stub with the pool's signature. What Part A
  verified is that the pool forces tier and priority onto it.
* **The `music` faculty's merge assumes Part B's `daily_digest` shape**
  (`{date, rows: {...}}`). It is asserted against Part B's real function in
  `test_the_faculty_merges_into_the_block_becoming_wrote`, so a change there
  fails here rather than silently writing a row nobody reads.

### D.9 Tests and lint

```
tests/rules/test_mind_briefing.py                 32 passed
tests/rules/test_mind_music.py                    25 passed
tests/rules/test_integrations_briefing_music.py   22 passed
tests/rules/test_integrations.py                  71 passed   (task 12's, unchanged)
tests/rules/test_nightly.py                       29 passed   (Part A's, unchanged)
                                                 179 passed in 5.55 s
```

`uv run ruff check .` — all checks passed, repo-wide, at 2026-09-06 21:35
local. `import mind` and `import brain.app` both clean. Raw output in
`bench/18/partD/` (`pytest.txt`, `ruff.txt`, `smoke.txt` and the script that
produced it); nothing there is over 5 MB, or over 24 KB.


## Part E: the deferred fold

The ruling task 14 left for this slice, in full
(`docs/rules/brain-core.md` section 8, "Ruling, 2026-09-07 (task 14 close)"):

> The summariser under continuous speech: the fold is deferred until 20 s of
> silence on the session (a knob), since it is background work, and the region
> may run over its ceiling meanwhile at ~45 ms a block. One backstop: at
> ceiling plus four blocks the summariser runs exempt from the voice abort
> once it is past its prefill, so a long conversation cannot grow the region
> without bound. Both branches get a test when implemented.

The finding it answers is task 14 F.6.2.3: over eleven watched minutes on the
robot, with turns arriving every 15-30 s, **`history.summaries` was 0,
`summary_deferred` was 52, and `blocks` went 8 -> 10**, because the yield
rule's second half aborted the ~20 s summary call for every voice turn and its
post-abort retry was 5 s -- so the retry always landed inside the next turn.
Nothing failed and nothing stalled; the region simply only compacted when the
room went quiet. Two gates now decide *when* the fold runs. Nothing else about
the fold changed: the split, the register line, the verbatim replies, the
deadline model, the persisted row, the backoff and the one-in-flight latch are
all task 14's, untouched.

### E.1 The silence gate

| | |
|---|---|
| the knob | `BRAIN_HISTORY_FOLD_SILENCE_S`, default **20 s** (`DEFAULT_FOLD_SILENCE_S`, `brain/src/brain/context/history.py:484`) |
| the timer | `SessionHistory.last_turn_at`, armed on every **terminal** turn the region takes in -- the assistant row, which is what `append_rows` joins a run to the region on (`history.py:956`). It is taken from the row's own `ts` where that parses (`row_epoch`, `history.py:530`), not from "now", so a brain that restarts into a room that stopped talking an hour ago folds immediately instead of waiting out its own start. An unparseable or future `ts` reads as now, which is the conservative direction. |
| the gate | `fold_ready` (`history.py:1127`) = `may_summarise` **and** (`silent_for >= fold_silence_s` **or** `at_backstop`). `silent_for` (`:1098`) returns `inf` for a region with no turn of its own, so a session nobody is talking to is quiet by definition. |
| where it is asked | `Brain.summarise_history` (`brain/src/brain/app.py:1871`), before the region is claimed and before any call is made. A deferral costs one predicate. |
| what a deferral is | **not a failure, and not the yield rule's deferral either.** No call is made, no engine slot is spent, no `model_gateway` row is written, `summary_failures` and `summary_backoff_s` do not move, and it is counted on its own key, `deferred_silence` (`defer_for_silence`, `history.py:1142`). |
| what still runs | **everything else.** The per-turn seal, the block padding and the background re-warm run after every terminal turn exactly as task 14 Part E.2 left them. The region is served verbatim throughout and stays a prefix-cache hit; the only thing that waits is the condensation, and the region runs over its ceiling at the 45 ms a held block that Part E.2 measured. |
| what schedules the fold | **the existing self-retry**, `Brain._arm_summary_retry` (`app.py:2219`), not a new scheduler job. Three reasons: it already re-asks every condition when it wakes, it is one task and cannot pile up, and it works before the ASGI lifespan has built the scheduler -- which matters, because the pre-warm seal at start can want a fold. What changed is only *how long it sleeps*: `SessionHistory.next_fold_at` (`history.py:1156`) instead of the yield rule's flat `SUMMARY_HELD_RETRY_S`. Under silence there is no next terminal turn to restart the chain, so this arming is the whole schedule. |

**The one subtlety worth recording.** The silence gate does **not** ride
`summary_retry_at`, the field the failure backoff and the yield rule's
deferral share, and the first version of this did. `may_summarise` refuses
while `summary_retry_at` is in the future, so a silence deferral written there
also switched off `needs_summary` -- which put **the backstop behind the very
gate it exists to overrule**: measured on a synthetic region, `at_backstop`
went true at turn 5 and stayed true through turn 15 with zero folds. The
silence gate is therefore its own field, `fold_wait_until`, consulted by
`fold_ready` and by `next_fold_at` and by nothing else, and `next_fold_at`
ignores it entirely at the backstop.

### E.2 The backstop, and "past its prefill"

| | |
|---|---|
| the knob | `BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS`, default **4** (`DEFAULT_FOLD_BACKSTOP_BLOCKS`, `history.py:497`). 0 makes the backstop the ceiling itself, which is the pre-task-18 behaviour. |
| when it fires | `at_backstop` (`history.py:1111`) = `sealed_blocks >= max_blocks + fold_backstop_blocks`. **Sealed** blocks, because that is the count `at_ceiling` is expressed in and the count F.6.2.3 watched go 8 -> 10. At the shipped ceiling of 8 that is 12 blocks, ~6,272 tokens of slack -- 180 ms of first-token time at 45 ms a block, and 60-odd turns of unbroken speech at the ~100 tokens an exchange the robot measures. |
| the bound it gives | one seal's overshoot. The fold is asked *after* the seal that crossed the line, so the region can be one seal past the backstop and no further; `region.dropped` stays 0 throughout (nothing is ever dropped mid-session under `per_turn`). |
| the exemption | the backstop's call, and only it, sets `tags[AMBIENT_EXEMPT_TAG] = EXEMPT_PAST_PREFILL` (`brain/src/brain/gateway/gateway.py:87-88`). `abort_ambient` then skips it **once it is flagged past-prefill** (`_Ambient.exempt` `:202`, `abort` `:218`, the skip and the `ambient_exempted` counter `:536`). Before its first token it is abortable exactly as it always was, and the consumer retries. |
| the flag | set on the first delta the engine sends, inside the streaming read loop (`gateway.py:629`). |

**"Past its prefill" is implemented by streaming the summary call, and here is
why.** The brief put the choice plainly: on a non-streaming call the first
byte of the response arrives when the response does, so "past its prefill" has
no observable moment before completion, and the honest options are a streaming
call or a time proxy from the measured prefill rate.

* **The time proxy was rejected.** It would have been `102.0 ms + 0.4840 ms x
  uncached token` (`docs/results/12-brain-slice-3.md:2197`, the fit the
  deadline's own `S_PER_INPUT_TOKEN` comes from), or ~0.6 s for a 1,000-token
  region. The fit describes a request **the engine has already started**. It
  says nothing about one queued behind another, which is precisely the state a
  priority-1 call is in when a turn arrives -- so the proxy would have exempted
  calls that had done no work at all. An exemption granted to a call that has
  paid nothing is the one case the ruling must not cover.
* **Streaming gives the signal for nothing.** `ModelGateway.stream_turn`
  already wraps every ambient stream's per-line read in the abort handle (task
  14 F.6.2.2), so flagging the entry on the first delta is one line, and the
  gateway can then say "past its prefill" because the engine said so.
  `Brain._summary_completion` (`app.py:2012`) builds the same messages, the
  same `max_tokens`, the same sized deadline, thinking off, and accumulates the
  `TextDelta`s into the `Completion` the caller already handled.
* **This is not a claim that the non-streaming abort was broken.** F.6.2.1
  measured that vLLM aborts a cancelled non-streaming request (48.8 s
  uncancelled, off the engine in 2.6-5.1 s when cancelled), which is why task
  14 left `complete` alone. The move is about being able to say *when the
  prefill ended*, not about whether the abort lands.
* **What it costs.** One thing the stream does not carry is `finish_reason`,
  which `summary_body(drop_partial=...)` uses to drop a half-sentence. It is
  inferred from `completion_tokens >= max_tokens`, which is the condition that
  produces `length` on this engine. Recorded as a difference below.
* **What it buys, besides the exemption.** Every summary now writes a real
  `ttft_ms` on its `model_gateway` ledger row. The deadline model is a prefill
  term plus a decode term and has never been able to check itself against the
  split; from the next fold on, it can.

**The hold is not exempted, and that is deliberate.** `_check_ambient_hold`
and `Brain._speech_held` are unchanged for the backstop call. F.6.2.3 measured
nine summary calls **getting out** under continuous speech and every one of
them aborted: the abort was the binding constraint, the hold was not. A
conversation always leaves gaps in the hold (it is taken on the first streamed
token and released on the last audio chunk), and the backstop call only needs
one of them to start. Weakening a rule with its own knob and its own tests, to
fix something it was not causing, would have been the wrong trade.

### E.3 Where it is visible

`/health.history` gains `fold_silence_s`, `fold_backstop_blocks`,
`backstop_blocks`, `last_turn_at`, `silent_for_s`, `at_ceiling`,
`at_backstop`, `fold_ready`, `deferred_silence`, `backstop_folds`,
`fold_wait_until` and `next_fold_at` (`history.py:1672` onward).
`/health.ambient` gains `exempted`: the aborts **not** made, by consumer,
which is the only evidence from outside the process that the exemption did
anything.

### E.4 The knobs

```
BRAIN_HISTORY_FOLD_SILENCE_S=20          # 0 = fold at the ceiling, as before
BRAIN_HISTORY_FOLD_BACKSTOP_BLOCKS=4     # 0 = the backstop is the ceiling
```

Both in `deploy/brain.env.example` with their reasons, read in
`Config.from_env` (`app.py:478-485`), carried to every region through
`ContextAssembler` (`brain/src/brain/context/assembly.py:246`, `:277`, `:400`)
and clamped at 0 rather than rejected.

### E.5 The tests

`tests/rules/test_history.py`, **nine new** (70 in the file):

| test | what it pins |
|---|---|
| `..._the_two_fold_knobs_are_read_and_carried_to_the_region` | 20 and 4 are the defaults, `BRAIN_HISTORY_FOLD_*` are read, negatives clamp, and a region built by the assembler carries both; ceiling 8 + 4 is the backstop |
| `..._the_fold_is_deferred_while_the_turns_keep_coming` | F.6.2.3's own conditions -- six turns, 15 s of quiet before each next one, region at its ceiling: **not one call made**, `deferred_silence` counted, `summary_failures` and `summary_backoff_s` untouched, `summary_deferred` (the yield rule's) still 0, the region served verbatim, nothing dropped |
| `..._the_fold_fires_once_the_room_has_been_quiet_for_the_knob` | 19 s is not enough and 21 s is; the fold lands, `backstop` false, no exemption asked |
| `..._the_deferred_fold_comes_back_when_the_room_goes_quiet` | the retry is armed for the silence gate (~20 s out, not 5 s) and the fold lands from it with no terminal turn to trigger it |
| `..._the_backstop_folds_at_ceiling_plus_n_while_the_room_talks` | with the session never pausing, the fold runs at ceiling + N; `backstop_folds` 1; the request carries the exempt tag, is priority 1 on tier A, thinking off, and is a `TurnRequest` (it streams) |
| `..._a_fold_below_the_backstop_asks_for_no_exemption` | the tag is per call, not per consumer |
| `..._the_backstop_does_not_bypass_the_speech_hold` | the decision above, as a test: held, deferred, no failure; it runs when the audio ends, and reports `backstop: true` |
| `..._the_region_never_runs_more_than_one_seal_past_the_backstop` | twenty long turns with no silence at all: `max(blocks)` never exceeds the backstop by more than one seal's step, every fold is a backstop fold, nothing dropped |
| `..._a_fold_that_waited_for_silence_is_persisted_like_any_other` | the `state.history.summary.<session>` row is written the same way and adopted the same way whichever gate let the fold run |

`tests/rules/test_ambient_abort.py`, **four new** (14 in the file), section 4,
against the real `ModelGateway` over an `httpx.MockTransport` whose SSE body
is opened one chunk at a time, so "before its first token" and "after its
first token" are two states a test can stand in:

| test | what it pins |
|---|---|
| `..._an_exempt_call_is_still_abortable_before_its_first_token` | the exemption is for work already paid for: `abort_ambient` takes it, `AmbientAborted` is raised, `ambient_exempted` stays empty |
| `..._an_exempt_call_past_its_first_token_survives_a_voice_turn` | the ruling's own sentence: the abort returns `[]`, `ambient_exempted` counts it, and the call goes on to return its summary |
| `..._a_call_that_did_not_ask_is_aborted_past_its_first_token` | the control: past its prefill, but it never asked |
| `..._a_non_streaming_call_can_never_earn_the_exemption` | why the summariser moved: a `complete` with the tag is never flagged past-prefill and is aborted like anything else |

Existing tests changed, and why: the summary stubs in both files now script a
`stream_turn` instead of a `complete` (the call moved), and `_per_turn_brain`
defaults `history_fold_silence_s=0.0` so that every test written before this
part still asserts the fold that follows the seal it just made. No assertion
about the fold's *content* changed.

`uv run pytest tests/rules/test_history.py tests/rules/test_ambient_abort.py
tests/rules/test_context.py tests/test_prefix_warm.py -q` -> **156 passed**.
`ruff` clean over `brain/`, both test files, `deploy/` and `bench/18/partE/`.

### E.6 The live check

Written, not run: this pass does not restart `brain.service`, and the check
must run against the restarted brain (the running process is pre-task-18 code
and has neither knob).

```
bash bench/18/partE/live_check.sh          # after the pre-night restart
```

**The procedure**, `bench/18/partE/live_check.sh` and `live_check.py`:

1. `/health` before anything, into `00-health-before.json`, with the fold's
   knobs and every region the brain is holding printed to `00-knobs.txt`.
2. **30 harness turns at 15 s spacing** on a **probe session** (`fold-probe`,
   not `reachy`) over the `/robot` websocket, exactly as
   `bench/13/history/measure.py` connects. The Pi is registered on `reachy` and
   never sees these frames: **the robot does not speak and is not moved.**
3. `/health` polled **every 5 s** through the whole window, recording for the
   probe's region: `turns`, `blocks`, `silent_for_s`, `at_ceiling`,
   `at_backstop`, `summaries`, `deferred_silence`, `summary_deferred`,
   `backstop_folds`, `summary_failures`, the gateway's in-flight
   `history_summary` call with its age and whether it is exempt, and the
   `aborts`/`exempted` counters.
4. **90 s of silence** after the last turn, still polling.
5. The `model_gateway` ledger rows the window's summary calls wrote, read from
   a **read-only** store handle.

**The pass**, printed as a verdict table and returned as the exit code:

* **no fight**: zero summary calls attempted during the 30 turns, **or** zero
  of them aborted by a turn. The `or` is deliberate -- 30 short turns should
  not reach ceiling + 4, but if a conversation does, the ruling's claim is not
  "nothing was attempted" but "nothing was aborted"; and
* **folded in time**: a fold landed within **60 s** of the last turn.

Output: `00-live-check.txt` (three tables and the verdict), `01-live-check.json`
(every row), `02-health-after.json`, `03-window.txt`, and `04-brain-log.txt`
(the brain's own lines about the fold, from a read-only journal). It starts no
background process, so there is no PID to stop.

**Result: *(placeholder -- the live check has not been run; it is to be run
after the pre-night restart, and its tables and verdict pasted here)*.**

### E.7 Differences from the brief

1. **The summary call moved to the streaming path.** The brief allowed either
   that or a time proxy and asked for the reason; it is E.2. The visible
   consequences are that the `model_gateway` row's `method` is now
   `stream_turn` rather than `complete` (so a query on the old value will miss
   task 18's summaries), that the row carries a real `ttft_ms`, and that
   `finish_reason` is inferred from `completion_tokens >= max_tokens` rather
   than read from the engine.
2. **The silence gate needed its own field.** `defer_for_silence` writes
   `fold_wait_until`, not `summary_retry_at`, for the reason in E.1; the
   arming sites read `next_fold_at`, which is the furthest out of the three.
3. **The schedule is the existing self-retry**, not `schedule_in` on the
   scheduler. Reasons in E.1. One consequence: a region whose retry chain is
   somehow broken has no second mechanism to fall back on, so
   `_arm_summary_retry` now re-arms rather than giving up when it wakes to a
   region that is still at its ceiling with a wait outstanding (`app.py:2206`).
4. **`brain/src/brain/context/assembly.py` was touched** -- four additive lines
   -- to carry the two knobs from the config to each region. It is not in this
   part's owned-file list and no other part was editing it.
5. **The hold was not weakened for the backstop.** Reason in E.2. If the
   robot's own conversation turns out to hold the valve for long unbroken
   stretches, this is the first thing to revisit.

### E.8 Not verified by this pass

* **Nothing ran on the robot, the tiers or the running brain.** No restart, no
  live turn, no engine call, not even a `/health` GET: every number above is
  from tests on this box.
* The live check's own verdict (E.6) -- unrun by design.
* The exemption has never been exercised against **vLLM**. The gateway's side
  is tested against a real `httpx` stack over a mock transport; what an
  exempted priority-1 decode actually costs a concurrent turn's prefill under
  continuous batching is a measurement this part did not make, and is the
  thing to watch when the backstop first fires on the robot.
* **The backstop has not been reached with a real conversation.** At the
  shipped ceiling of 8 and 4 backstop blocks it takes ~60 turns of unbroken
  speech; the tests reach it with synthetic 400-word turns and a ceiling of 2.
* `row_epoch` is only exercised against the store's own `ts` format. A row
  written by something that stamps differently reads as "now", which defers
  the fold rather than firing it early -- the safe direction, but untested
  against a real oddity.

#### E.6 result (run 2026-09-07T05:05:45Z-05:14:47Z, brain MainPID 2071762 on d1a31b0)

`bash bench/18/partE/live_check.sh` -> `bench/18/partE/00-live-check.txt`, exit 0,
**PASS**. Thirty harness turns at 15 s on probe session `fold-probe` (the robot
silent), then 90 s of quiet:

| check | measured | pass |
|---|---|---|
| summary calls attempted during the turns | 0 | 0 |
| summary calls aborted by a turn | 0 | 0 |
| folds deferred for silence | 45 | > 0 once at the ceiling |
| backstop folds | 0 | 0 at 30 short turns |
| summary failures | 0 | 0 |
| folds landed after the room went quiet | 1 | >= 1 |
| seconds from the last turn to the fold | 30.1 | 0..60 |

The fold's summary reads in the robot's first person with the register line
and two verbatim replies (`summary_head`, `summary_verbatim` in the file's
final `/health.history`); the region went 8 blocks -> 2 with `dropped: 0`.

## Part F: a night on the robot

_(pending)_

## A rule recorded and withdrawn the same hour: the robot in use (2026-09-07)

**Withdrawn.** Ryan said no quiet rule is needed; tests and his sessions may
overlap as before. Kept here only so the audit's context reads correctly.
The text as it was issued:

Ryan reported frequent TTS cut-outs while talking to the robot today. Rule,
verbatim from the planning session, in force from now and to be added to
CLAUDE.md by them: "when Ryan says he is about to use the robot, no live
tests against the engines run until he is done; harness turns and smoke
tests wait. Builds and unit tests that touch no engine may continue." The
worker's practice: a "robot in use" notice from the planning session pauses
every agent step that reaches Tier A, Tier B, the TTS or STT engines or the
robot (mic_feed arms, live-marked tests, probes, `make test` which carries
live tests), until the all-clear. The audit of today's spoken sessions is
the section above this one when it lands.

## Engine contention during Ryan's spoken sessions (audit, 2026-09-07)

Ryan reported frequent TTS cut-outs while talking to the robot today and
suspected GPU scheduling or build contention. This is the audit the planning
session asked for: **whether any test or agent hit Tier A, Tier B or the TTS
engine during his 02:59-03:05Z turns and during any later spoken session
today, with the underrun rate per 100 chunks beside it.** It is an audit only.
Nothing was changed, restarted or tuned, and no conclusion below goes past what
the logs carry.

Read-only throughout: the store opened `file:...?mode=ro`; the engine and brain
logs read from `~/.local/state/hexapod/log`; `journalctl --user -u
brain.service`; and one read-only `journalctl` pull from the Pi via
`bench/10/pi_summary.py --ssh`, which masks `token=` at capture (8 masked, 0
unmasked query secrets in the file -- checked, see `bench/18/audit/00-queries.md`).
Raw and derived artefacts are under `bench/18/audit/`; the 19.9 MB Pi capture is
over the 5 MB `bench/` limit and sits at
`~/bench-archive/18/20260907-pi-journal-masked.txt`
(sha256 `a0e3c8b5...ab31b6c`, recorded in `bench/18/audit/20-pi-journal-masked.sha256`).

### How a request was attributed to the brain or to a test

Two things in the brief did not hold, and one method in it does not work.

* There is **no `turn_marks` table**. Those rows are `ledger` rows with
  `source='gateway'` and `json.event='turn_marks'`.
* `ledger` rows with `source='model_gateway'` are **double-encoded**: the `json`
  column holds a JSON *string* whose content is the object, so one `json.loads()`
  returns a `str` and `json_extract()` over the column returns nothing.
* **The client address cannot separate the brain from a test.** Every Tier A and
  Tier B request in the logs is from `127.0.0.1`, and the port is fresh per
  request for the brain and for a test alike (1,301 distinct ports for 1,419
  Tier A completions). There is no "brain's own PID/port pattern".

The vLLM access line also carries no timestamp of its own. What it does have is
vLLM's `INFO 09-07 HH:MM:SS [loggers.py:310]` heartbeat every 10 s while the
engine is not idle, so each access line is **bracketed** between the previous and
next timestamped line (10 s wide for 1,301 of 1,419 Tier A completions).

The brain side is then taken from `brain.log`, not from the ledger. The brain
logs one millisecond-stamped line per request it makes:

```
2026-09-07 03:32:27,624 INFO  httpx: HTTP Request: POST http://127.0.0.1:8004/v1/chat/completions "HTTP/1.1 200 OK"
```

An access line is brain-attributed when an unclaimed brain httpx line for the
same port and path falls inside its bracket widened by the ±2 s the brief allows.
**Validation: 0 of the brain's 1,353 Tier A and 2 of its 498 Tier B chat lines
fail to claim an access line** — the brain's whole engine traffic is present in
the engine logs, so what is left over is real external traffic and not a
matching artefact. (The ledger-based join the brief describes was tried first,
in `bench/18/audit/10-engine_access.py`; it is three times noisier — 195 false
externals against 81 real ones — because the ledger `ts` is the call's *end*
and it has no row for `/tokenize` at all. It is kept only as the discarded
alternative.)

Day totals, UTC 2026-09-07 00:00 to the audit's cut-off at **04:41Z**. Live
tests kept running after that (further `bench/08/live` runs at 04:35:30,
04:36:31, 04:37:31 and 04:43:04Z), so these totals grow; no spoken session
extends past 04:13:26Z, so the per-session numbers below are final.

| engine | path | access lines | brain httpx lines | external |
|---|---|---|---|---|
| Tier A | `POST /v1/chat/completions` | 1,434 | 1,353 | **81** |
| Tier A | `POST /tokenize` | 3,222 | 2,082 | **1,140** |
| Tier B | `POST /v1/chat/completions` | 516 | 498 | **20** |
| TTS | `POST /v1/audio/speech` | see below | 1,018 today | **not determinable** |
| STT | — | none | — | the unit's log has no per-request line at all today |

**The TTS engine cannot be audited from its log.** `tts-qwen3-vc.log` contains
**no timestamp on any line** (zero lines match `\d\d:\d\d:\d\d`), and every
request is logged from `172.17.0.1` — the docker bridge gateway — so every host
process, brain or test, presents the same address. Neither the time nor the
caller of a TTS request can be recovered. The only bound available is a count
over the container's whole uptime (started 2026-09-06 09:10:23 UTC): the engine
logged **2,405** `POST /v1/audio/speech` where the brain logged **2,267** in the
same span, an excess of **138 (5.7 %)**. That excess is *not* attributable
either way: 287 replies had their TTS cancelled today (`tts_cancel`, below), and
a synth cancelled before httpx logs its response would show exactly this shape.
So the honest answer for every session below is **n/d**, not "none".

### Ryan's spoken sessions

His turns are identified by the rule `bench/15/partD/20-ryan_turns.py`
established: they arrive on the robot's own persistent `CortexSttClient` socket,
whose mic `turn_marks` rows carry `reason=final`, `drive=false`, `driven=false`
and `run_id=null`; the harness (`?drive=1`) is removed by run id first. Sessions
are runs of his turns split on a gap > 5 min. 509 of today's 582 user turns on
session `reachy` are his; 55 are harness; 18 are not attributable (below).

| session | window (UTC) | turns | replies with a Pi row | **underruns / 100 chunks** | 1st audio p50 | behind p50 % | ext Tier A | ext Tier B | ext TTS | brain ambient straddles (by consumer) | `tts_cancel` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| S1 | 00:28:54–00:29:05 | 1 | 1 | **0.90** (3/332) | 3.45 s | 72 | 0 | 0 | n/d | recall.write 2, recall 1, warm 1 | 0 |
| S2 | 00:39:47–00:40:21 | 2 | 1 | **0.33** (2/602) | 7.67 s | 85 | 0 | 0 | n/d | recall.write 6, warm 2, recall 1 | 1 |
| S3 | 00:53:26–00:53:41 | 1 | 1 | **0.65** (3/460) | 3.28 s | 75 | 0 | 0 | n/d | recall.write 2, warm 1 | 0 |
| S4 | 01:06:17–01:07:33 | 4 | 1 | **0.30** (5/1,658) | 13.49 s | 77 | 0 | 0 | n/d | recall.write 5, mind.intent 3, warm 3, appraiser 3, recall 2, history_summary 1 | 2 |
| S5 | 01:31:40–02:04:53 | 120 | 36 | **0.66** (88/13,338) | 5.45 s | 52 | 0 | 0 | n/d | recall.write 136, warm 76, mind.intent 44, recall 35, history_summary 18, appraiser 9 | 67 |
| S6 | 02:14:31–02:53:11 | 141 | 48 | **0.49** (99/20,287) | 5.96 s | 53 | 15 | 11 | n/d | recall.write 162, warm 77, mind.intent 72, recall 42, history_summary 26 | 89 |
| **S7** | **02:59:13–03:45:08** | **161** | 75 | **0.49** (163/32,947) | 3.41 s | 58 | **0** | **0** | n/d | recall.write 222, warm 76, mind.intent 68, recall 56, history_summary 33 | 69 |
| S8 | 03:54:34–04:13:26 | 79 | 31 | **0.66** (63/9,594) | 5.50 s | 48 | 23 | 3 | n/d | recall.write 117, mind.intent 44, warm 36, recall 29, history_summary 27 | 53 |

"Replies with a Pi row" is how many of the session's replies produced a
`ws-speak summary` line on the robot; a reply whose TTS was cancelled writes
none, which is most of the gap between the two columns. The
underrun, chunk and behind columns are over the joined replies only. `behind` is
the robot's own accounting of how far the arriving audio ran behind real-time
playback, as a percentage of that reply's own wall.

### The window the planning session named: 02:59:00–03:05:00Z

* 21 of Ryan's turns; 15 reached a `ws-speak summary`; 15 FINAL, 6 ABORTED.
* **23 underruns over 3,608 chunks = 0.64 per 100 chunks.** First audio p50
  2.86 s, p90 7.64 s. Behind p50 29.2 %, max 73.9 %.
* **External Tier A chat hits: 0. External Tier B chat hits: 0. External Tier A
  `/tokenize`: 0.** The nearest external Tier A chat request on either side is
  02:54:16Z (before) and 03:55:47Z (after). No `bench/08/live` run, no `make
  test`, no `bench/14/partF6` cancel probe and no task 16 build falls in it.
* External TTS: **n/d**, for the reason above.
* Overlapping it: the Part E frame pulls `link-5fps` 03:00:31–03:01:30Z,
  `link-10fps` 03:01:36–03:02:36Z, `link-15fps` 03:02:42–03:03:42Z and
  `wifi-10fps` 03:03:56–03:04:56Z. Those hit the Pi's debug API over the head
  link; they touch no engine.
* Brain's own ambient calls straddling a reply's audio: `warm` 18 (tier a,
  priority 0, p50 3,500 ms, max 5,281 ms), `mind.intent` 7 (tier b, priority 1,
  p50 2,172 ms), `history_summary` 1 (tier a, priority 1, aborted for voice
  after 268 ms), `recall.write` 34 and `recall` 8 on the embed tier.
* The brain restarted at 02:54:45Z, 4½ minutes before the window opened, and
  not inside it.

### Every non-brain engine request during a spoken session

All 101 external Tier A/B chat requests today fall in 18 Tier A and 13 Tier B
bursts, and **every burst but one is a `bench/08/live` run within 90 s**
(`bench/18/audit/61-httpx-attribution.txt` prints the pairing). Two kinds of
live test wrote those directories:

* `tests/contract/test_model_gateway.py::test_live_smoke` — one 20-token
  streamed completion on Tier A and one on Tier B;
* `tests/rules/test_context.py::test_live_*` — Tier A `/tokenize` in bulk
  (~76 POSTs a run), and the prelude-cache case also one chat completion.

In a spoken session's window:

| session | external hits | attributed to |
|---|---|---|
| S1–S5 | none | — |
| S6 | Tier A 15, Tier B 11 | 13 `bench/08/live` runs: 02:14:34, 02:14:59, 02:15:24, 02:19:39, 02:20:12, 02:20:33, 02:23:15, 02:23:41, 02:24:19, 02:29:06, 02:49:50, 02:52:09Z (`test_live_smoke`) and 02:23:41Z (`test_context`) |
| S7 | **none** | — |
| S8 | Tier A 23, Tier B 3 | 5 `bench/08/live` runs, all `tests/rules/test_context.py::test_live_*`: 03:55:36, 03:57:13, 04:04:53, 04:12:07, 04:12:50Z; plus the `bench/18/partA` pytest run that wrote `pytest.txt` at 04:09–04:10Z |

The one external Tier A chat request that is **not** a `bench/08/live` run is a
single line bracketed **02:05:26–02:05:36Z**, inside the `bench/14/partF6`
cancel-probe window (02:02–02:06Z). It falls 33 s after S5's last audio, so it
is in no session's window.

`/tokenize` is not decode work, but for completeness the external `/tokenize`
bursts in a spoken session are S6 02:23:36–02:23:56Z (76) and 02:53:56–02:54:16Z
(76), and S8 03:55:27–03:55:57Z (76), 03:57:07–03:57:27Z (76), 04:04:47–04:05:07Z
(76) and 04:12:07 onward (228). **None in S7 and none in 02:59–03:05Z.**

Other activity in a session's window, from the same logs:

* **Brain restarts** (`journalctl --user -u brain.service`): 00:05:20, 00:09:59,
  00:18:17, 00:36:17, 01:55:49, 02:38:08, 02:54:45Z. Two fall inside a session —
  01:55:49Z in S5 and 02:38:08Z in S6. (The brief named only 02:38 and 02:54;
  there were seven.)
* **Task 16 depthai/colcon build**, 00:29:39–00:43Z, overlapping S1 and S2.
  **CPU and docker only** — it issues no request to any engine, and no external
  engine line falls in its window.
* **Part E frame pulls**, 03:00:31–03:04:56Z and 03:16:28–03:19:28Z, both inside
  S7. They hit the Pi's debug API over the head link, not an engine.
* **`bench/18/` itself**: the brief said it claims no engine traffic. Verified —
  `bench/18/partE/live_check.py` has never been run (no `00-live-check.txt`, and
  no run on its `fold-probe` session exists in the store), and `partA`/`partC`
  are pytest runs whose live-marked cases are the `bench/08/live` writers already
  counted.

### The brain's own ambient calls during speech

The brain's `yield` machinery is visible in `brain.log` and it is working. Over
the day it held ambient jobs 574 times on a turn's first token and 69 times on
`audio.start`, and aborted an in-flight ambient Tier A call for a voice turn 70
times — 70 `history_summary` and 2 `appraiser` calls ended `aborted_for_voice`,
matching the 72 `AmbientAborted` rows in the ledger exactly.

What still straddles a reply's audio window is in the session table above. The
shape is the same in every session: a `warm` call on **tier a at priority 0** —
the same priority as the turn itself, and *not* subject to the ambient abort —
straddles roughly half the replies, at p50 3.5–4.7 s and up to 12.4 s; a
`mind.intent` call on tier b at priority 1 straddles a third of them at p50
~2.2 s; and `history_summary` on tier a at priority 1 straddles 18–33 replies a
session, of which most are aborted for voice (S7: 31 of 33; S8: 25 of 27; S6: 12
of 26; S5: 0 of 18).

### What the underrun rate does and does not track

Same turns, split by what overlapped the reply's audio window
(`bench/18/audit/51-contrast.txt`):

| session | subset | replies with a Pi row | underruns / 100 chunks |
|---|---|---|---|
| S6 | audio overlapped an external Tier A/B hit | 11 | 0.48 |
| S6 | no external hit at the time | 37 | 0.49 |
| S7 | audio overlapped an external Tier A/B hit | 0 | — |
| S7 | overlapped a Part E frame pull | 11 | 0.72 |
| S7 | no Part E pull at the time | 64 | 0.46 |
| S8 | audio overlapped an external Tier A/B hit | 5 | 0.86 |
| S8 | no external hit at the time | 26 | 0.60 |

The ambient-straddle split is **not** reported here as a contrast: replies with
no ambient call at the time are overwhelmingly the short, cancelled ones that
carry no Pi row at all (2, 6, 11 and 7 rows against 34, 42, 64 and 24), so the
two subsets are not comparable populations.

### One line per session, on what the logs support

| session | judgment |
|---|---|
| S1 | Nothing found. One turn, no external engine request in the window; the task 16 build was running but is CPU/docker only. |
| S2 | Nothing found. Two turns, no external engine request; the task 16 build overlaps and touches no engine. |
| S3 | Nothing found. No external engine request in the window. |
| S4 | Nothing found. No external engine request; the only Tier A overlaps are the brain's own `warm` and one aborted `appraiser`. |
| S5 | Nothing found in the window: zero external hits, and the `partF6` cancel probe's one Tier A request lands 33 s after the last audio. A brain restart at 01:55:49Z sits inside the session. |
| S6 | External test traffic present and measurable — 13 `bench/08/live` runs put 15 Tier A and 11 Tier B completions in the window — but the replies whose audio overlapped one underran at 0.48 per 100 chunks against 0.49 for the rest, so the logs do not support it as the cause. A brain restart at 02:38:08Z sits inside the session. |
| **S7** | **Nothing found on the engines. Zero external Tier A, Tier B and `/tokenize` requests across the whole 46 min, including the 02:59–03:05Z window; the only overlaps are the brain's own ambient Tier A calls (76 `warm`, 33 `history_summary`, 31 of them aborted for voice) and the Part E frame pulls, which touch no engine. Underrun rate 0.49 per 100 chunks — the same as S6, which had external traffic.** |
| S8 | External test traffic present — 5 `bench/08/live` `test_context` runs (23 Tier A, 3 Tier B) and a pytest run at 04:09–04:10Z. The 5 replies whose audio overlapped one underran at 0.86 per 100 against 0.60 for the other 26; on 5 replies that is not separable from noise. |

Across all eight sessions the underrun rate sits between **0.30 and 0.90 per 100
chunks** with no relation to external engine traffic: the two sessions with the
most external hits (S6, S8) bracket the two with none (S5, S7). What does move
with Ryan's complaint, in the logs and without any troubleshooting attached, is
that **287 replies today had their TTS cancelled** (`yield: ambient jobs resumed
after N s (tts_cancel)`) — 67 in S5, 89 in S6, 69 in S7, 53 in S8 — that **292 of his 509
turns ended `ABORTED`** against 214 `FINAL` and 3 `SILENT`, and that the `behind` figure
sits at 48–58 % of the reply's own wall in every session, including the ones with
no external traffic at all. Whether that is barge-in, echo, the TTS engine's own
RTF or something else is not something these logs settle, and this audit does not
try to.

### What could not be attributed

* **The TTS engine, entirely.** No timestamp on any line and one client address
  for every caller. The 138-request excess over the brain's own count across the
  container's 19.5 h uptime is real but cannot be placed in time or assigned to a
  caller; cancelled synths are an equally good explanation and the logs cannot
  separate them.
* **`GET /metrics` and `GET /health` on Tier A/B.** 5,475 Tier A `/metrics`
  scrapes and 82 Tier A `/health` probes today. The brain logs only 7 `/metrics` GETs, so almost all of
  them come from something else, but they carry no identity and are not decode
  work; they are reported per session in `bench/18/audit/31-sessions.txt` as
  "not separable" rather than as external hits.
* **18 user turns** on session `reachy` that are neither a harness run id nor
  within 500 ms of one of Ryan's mic rows (00:18:49, 00:20:47, 00:41:10,
  02:03:36, 02:04:10, 02:04:37, 02:05:14, 02:05:53, 02:13:09, 02:15:42, 02:15:51,
  02:18:02, 02:18:12, 02:39:43, 02:40:37, 02:40:48, 02:42:21, 02:42:37Z). Their
  text is the harness corpus ("Seeing that I am so fine", "The proof was in three
  long slips") and they all sit inside a harness window, so they are most likely
  the robot's mic overhearing harness playback — but the mic row that would prove
  it is not there, so they are left out of every session count above.
* **Which `bench/08/live` run wrote which access line** when two runs fall in one
  10 s bracket. The bursts are attributed; individual lines inside a burst are
  not.

### Files

| file | what |
|---|---|
| `bench/18/audit/00-queries.md` | every source, every query and command, and the secret check |
| `bench/18/audit/01-turn-classification.json` | Ryan / harness / unattributed split of today's user turns |
| `bench/18/audit/10-engine_access.py` | the ledger-based attribution, tried and discarded |
| `bench/18/audit/20-pi-journal-masked.sha256` | sha256 and path of the archived Pi capture |
| `bench/18/audit/21-pi-ws-speak-summaries.txt` | the 255 `ws-speak summary` lines extracted from it |
| `bench/18/audit/30-sessions.py`, `31-sessions.txt`, `32-session-summary.json` | the extraction and the full per-session report |
| `bench/18/audit/40-window-0259-0305.py`, `41-window-and-tables.txt` | the 02:59–03:05Z window and the session table |
| `bench/18/audit/50-contrast.py`, `51-contrast.txt` | underruns split by what overlapped the reply |
| `bench/18/audit/60-httpx_attrib.py`, `61-httpx-attribution.txt`, `62-external-hits.json` | the attribution, its validation, and every external hit |
| `bench/18/audit/70-turn-table.py`, `71-turns.tsv` | the joined per-turn rows behind every number above |
| `~/bench-archive/18/20260907-pi-journal-masked.txt` | the raw masked Pi journal, 19.9 MB, out of `bench/` under the 5 MB rule |

## Ruling after the audit: the warm and the intent extractor under the hold

The planning session ruled on the audit the same day, 2026-09-07, verbatim:

> the per-turn seal's background warm runs at the held priority (1), so the
> speech hold defers it until the last audio chunk is out, and it is never
> issued while a reply's audio is streaming; it still runs before the next turn
> is likely, and if a turn arrives first the turn's own prefill does the work.
> Same for mind.intent on Tier B if it is not already under the hold's
> exemption rule. Record it as a 6.1 addition with the audit as its evidence
> and a test that no priority-0 call other than the turn's own request is
> issued between first streamed token and last audio chunk.

Built here. The evidence is the two rows of "The brain's own ambient calls
during speech" above: `warm` on tier a at **priority 0**, straddling ~half the
replies at p50 3.5-4.7 s and up to 12.4 s (76-77 a session in S5-S8), and
`mind.intent` on tier b at **priority 1**, straddling a third of them at p50
~2.2 s (44-72 a session). Neither could be reached by the yield rule as it
stood: the first because priority 0 is the turn's own priority, the second
because the hold was Tier A only.

### What changed

| # | change | where |
|---|---|---|
| 1 | The warm's priority is **1**, not 0 -- `WARM_PRIORITY`, with the audit's numbers as its reason. Nothing else about the request moves: same messages, same `tools`, same `max_tokens`, same `consumer=warm` tag, thinking off. | `brain/src/brain/app.py:181`, request at `app.py:1237` |
| 2 | A warm issued while the hold is up is **deferred**: one pending record per session (latest wins), a one-shot release waiter on the valve, and one re-issue when the last audio chunk is out. Not skipped, not aborted. | `app.py:2275` (`_defer_warm`), `app.py:2359` (`_on_warm_release`), `app.py:2391` (`_run_pending_warms`) |
| 3 | The valve gained an awaitable-free wake-up: `SpeechHold.on_release(cb)`, one-shot, fired after the valve is open so a callback that asks `held()` is told the truth. Registers nothing when the valve is already open, which resolves the check-then-register race to "warm now". | `brain/src/brain/scheduler/hold.py:190`, `:210` |
| 4 | A voice turn arriving during the deferral **drops** it: the pending warm is registered with the gateway and `abort_ambient` -- already called by `RunEngine.submit` on admission -- drops deferred work with the calls it aborts. The turn's own prefill warms the same prefix. | `brain/src/brain/gateway/gateway.py:586` (`defer_ambient`), `:609` (`drop_deferred`), called from `abort_ambient` |
| 5 | `_check_ambient_hold` now covers **priority >= 1 on tiers a and b** (`HELD_TIERS`), which is what brings `mind.intent` under the hold. | `gateway.py:86`, check at `gateway.py:500` |
| 6 | What replaces "Tier B is exempt": **the turn's own path is exempt**, by name. `HOLD_EXEMPT_TAG` / `TURN_PATH_KINDS` -- the floor classifier keeps its exemption through the `kind=floor-classify` tag `gates.py` already stamps (it is `FLOOR_CLASSIFY_PRIORITY = 1` on tier b, a gate call a person is waiting on), and a gate call written later opts out with `tags["hold_exempt"] = "turn_path"`. | `gateway.py:107`, `gateway.py:132` (`_is_turn_path`) |
| 7 | An intent call the gateway refuses mid-spin hands its utterance **back** rather than marking it seen, so a held tick loses no intention. (Without this the new hold would have silently dropped up to three utterances per held spin.) | `brain/src/brain/mind_loop/residents.py:312` |
| 8 | `/health.prefix_warm_deferrals` -- `deferred`, `dropped`, `resumed`, `pending`, `priority` -- and `hold.health().release_waiters`, so the ruling is visible from outside the process. | `app.py:2413` |

### The tests

| test | what it holds |
|---|---|
| `tests/rules/test_yield.py:884` `test_nothing_but_the_turns_own_request_is_issued_while_it_speaks` | **the test the ruling names.** A real `SpeechHold`, a real `ModelGateway` over a recording `MockTransport`, and a turn whose reply stream is held open: the hold is taken on the first streamed token, the per-turn seal's warm and an intent call both fire, and the only request on the wire is the turn's own -- asserted as "no priority-0 call other than the turn's own request". After the release the warm goes out **once** at priority 1 and the intent call goes out on its next spin. |
| `tests/rules/test_yield.py:841`, `:861` | the tier-b priority-1 call is held at the gateway; the turn path's tag (and `kind=floor-classify`) is not |
| `tests/rules/test_yield.py:954`, `:980` | ten seals under one reply owe **one** warm; a voice turn during the deferral drops the pending warm and nothing is issued on release |
| `tests/rules/test_ambient_abort.py:608` (section 5) | the deferral registry at the gateway: dropped with the aborts, the other tier untouched, one entry per key, a drop that raises never costs the admission, `undefer` is idempotent |
| `tests/test_prefix_warm.py:568` onward | the warm's own side: the request is priority 1, a warm under a reply is deferred and `/health` does not go back to `warming`, the deferred warm is issued once on release, an open valve warms now and registers nothing, a brain with no valve is unchanged, a reply that starts between the check and the call defers again rather than failing, and an aborted warm is not a failed one |

Runs (this box, `uv run pytest -q -p no:randomly`, 2026-09-07): `tests/rules/test_yield.py`
43 passed; `tests/test_prefix_warm.py` 28 passed; `tests/rules/test_ambient_abort.py`
19 passed; and the adjacent files that touch the changed code --
`tests/rules/test_history.py`, `tests/contract/test_model_gateway.py`,
`tests/golden/test_gates_floor.py`, `tests/rules/test_mind_loop.py`,
`tests/rules/test_context.py`, `tests/rules/test_mind_loop_reflective.py`,
`tests/rules/test_nightly.py`, `tests/rules/test_scheduler.py`,
`tests/rules/test_mind_residents.py`, `tests/rules/test_mind_loop_deliver.py` --
all pass. `uv run ruff check` clean on every file touched.

### Not measured

Nothing here was measured on the robot. Every number above is the audit's, from
**before** the change, and the brain was not restarted by this pass. **Ryan's
next spoken session is the measurement**: the same per-session table recomputed
should show `warm` and `mind.intent` gone from the "brain ambient straddles"
column (`history_summary` stays, aborted as it already is), with
`/health.prefix_warm_deferrals` showing the deferrals and drops that replaced
them. The underrun rate is the thing to watch beside it, and honestly: the
audit found **no** relation between ambient straddles and underruns, so this
change is made because the contention is real and unnecessary, not because the
logs proved it caused the cut-outs.

## Acceptance

| criterion | state |
|---|---|
| Part A's window tests over a fake week, target dates correct on every faculty | **met** — A.7, 40 tests, `bench/18/partA/pytest.txt` |
| Parts B to D with their rules tests | pending |
| Part E's two branches tested and the live check recorded | pending |
| Part F's table and digest | pending |
| `make test` and `make lint` clean | pending (Part A's own files lint clean; `make test` is not Part A's to run) |
| nothing over 5 MB under `bench/` | met — `bench/18/` is one 300-byte log |

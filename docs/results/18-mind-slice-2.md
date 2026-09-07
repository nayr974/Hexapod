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

---

## Part B: becoming, rituals, episodic, people, intentions

_(pending)_

## Part C: predict and the reflective faculties

_(pending)_

## Part D: briefing and music

_(pending)_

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

## Part F: a night on the robot

_(pending)_

## Acceptance

| criterion | state |
|---|---|
| Part A's window tests over a fake week, target dates correct on every faculty | **met** — A.7, 40 tests, `bench/18/partA/pytest.txt` |
| Parts B to D with their rules tests | pending |
| Part E's two branches tested and the live check recorded | pending |
| Part F's table and digest | pending |
| `make test` and `make lint` clean | pending (Part A's own files lint clean; `make test` is not Part A's to run) |
| nothing over 5 MB under `bench/` | met — `bench/18/` is one 300-byte log |

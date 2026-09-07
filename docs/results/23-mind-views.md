# Task 23 results: the mind's console history views, the drain gate, and
# task 21's leftovers

Box: `gx10-2` (`10.0.0.46`). Code and tests only. Nothing in this task
touched this box's three speech engines, its GPU or the robot's speech
path; `tier-b-vllm`, `tts-qwen3-vc` and `stt-nemo-speech` ran throughout
with `NRestarts=0`, and the only commands run were `uv run pytest`, `uv run
ruff check` and `git`.

Repo at start: `0100980`. `uv` 0.9.7, Python 3.12 in `.venv`, pytest with
`addopts = "-q -p no:cacheprovider --import-mode=importlib"`.

---

## Part A: the four views

`REWRITE-PLAN.md` section 7 makes these half of the Phase 3 gate -- "mood
and route behaviour is judged by Ryan from the console's history views".
Task 13 built the console and listed these four on its "Not yet" card.
They exist now.

### What was added

| File | What |
| --- | --- |
| `brain/src/brain/console/mind_views.py` | new. Four read-only readers: `affect`, `route`, `night`, `speech` |
| `brain/src/brain/console/api.py` | `_int_param()` and four routes |
| `console/index.html` | four `VIEWS` entries (`affect`, `route`, `nights`, `speech`), a `spark()` inline-SVG sparkline, `missingNote()`; the "Mood and soma history" line dropped from the Not-yet card |
| `docs/contracts/console-api.md` | four rows in the route table, and a section for the four |
| `tests/contract/conftest.py` | new. The console fixture chain, re-exported once |
| `tests/contract/test_console_mind_views.py` | new. 19 tests |
| `tests/contract/test_console_api.py` | `CONTRACT_ROUTES` gained the four |
| `tests/contract/test_console_spa.py` | `VIEW_IDS` gained the four, in order |

No migration. Every number on these pages comes from `state`, `ledger`,
`turns` or `jobs` as tasks 18 and 20 already shaped them.

### The four routes

| Route | Reads | Shows |
| --- | --- | --- |
| `GET /api/mind/affect?days=` | `ledger` sources `mood`, `soma`, `appraiser`; `state` `mind.mood`, `mind.soma`, `mind.drives`, `mind.taste` | two resolutions -- the last 24 h at tick resolution and `days` (default 30, max 365) at one point per service day -- plus the events that moved it (`day_offset` and friends) as marks on the line, plus where it stands now |
| `GET /api/mind/route?since=&limit=` | `ledger` sources `route`, `intent`; `state` `mind.route`, `mind.route_intents_durable` | every routing decision with `floor`, `pressure`, `gates` and `run_id` under the names `docs/rules/mind-inner-voice.md` uses, and the durable intents split open / resolved / expired |
| `GET /api/mind/night?date=` | `jobs` keys `nightly:*` and `weekly:*`; `state` `mind.becoming`, `mind.daily_digest` | one date's window: the faculty table (start, end, ms, calls, tokens, outcome, gaps), any weekly stamp whose week contains that date, the digest's eight fields verbatim, and the daily digest's speech line per session |
| `GET /api/mind/speech?date=` | `turns` (migration 0009's three columns) | a day's turns by session, each assistant turn with its outcome, `spoken_ms`, `chunks` and becoming's own corpus mark, with per-session and whole-day totals |

Sample payloads for all four, from the fixture day, are in
`bench/23/partA-payloads.json`, produced by `bench/23/dump_mind_views.py`
(a temporary store, no HTTP, no engine).

### Three decisions worth naming

**The aggregation is on the box, not in the browser.** The affect page's
second half is thirty days at one point per day. Drawing that client-side
means shipping thirty days of mood ledger to plot thirty points. Same for
the night page, which reads a whole window's stamps to render one table.

**Every read is fail-soft and says so.** A view that cannot read one of its
sections renders the others and returns the names of the ones it could not
in `missing`; the SPA prints that under the page. A console page is not
worth a 500, and the gate it serves is Ryan looking at a screen -- a blank
section must never be mistaken for a quiet day. Two of the four tests that
run against an empty store exist only to hold this: the first thing anyone
does with these pages is open them on a box that has never run a window.

**An out-of-range `days` is a 422, not a silent clamp.** `_int_param()`
returns the contract's error envelope with the bounds in `detail`
(`{"error": {"code": 422, "message": ..., "detail": {"min": 1, "max":
365}}}`). A caller asking for 900 days is told 365 rather than being handed
365 days labelled 900.

### A defect found by writing the test

The speech page's totals used one key, `spoken`, for two different things:
the count of the `spoken` outcome, and the derived "heard at all" figure
(`spoken` + `cut`). Every spoken reply therefore incremented it twice, and
the fixture day of 10 attempted / 3 spoken / 1 cut / 6 cancelled reported
**7 heard out of 10 attempted** instead of 4.

Caught by the test asserting 4, not by reading the code. The fix splits the
two: `heard` is derived, `spoken` is an outcome, and each outcome is counted
once under its own name.

```
totals: {"attempted": 10, "heard": 4, "spoken": 3, "cut": 1,
         "cancelled": 6, "silent": 0}
```

`attempted` counts every outcome but `silent` -- a reply the mind chose not
to voice was not an attempt that failed. The contract now says all of this
in words, so the next reader of the page cannot make the same conflation;
`console/index.html` already labelled the tile "heard", which is how the
mismatch stayed invisible until a number was asserted.

This is the same shape of error as the five task 21 found in my task 20
recorder: a name that means two things, and a test that never made the two
disagree.

### Tests

`tests/contract/test_console_mind_views.py`, 19 tests:

- every route 401s without the token (4)
- every route 200s on a store with none of the mind's rows, and says what is
  missing (4)
- every route 200s on the seeded store (4)
- affect carries both resolutions, the marks and `now`
- affect refuses `days=900` with the bounds in the envelope
- route carries `floor`, `pressure`, `gates` and `run_id`, and splits the intents
- night shows the window, the digest and the speech line
- night does not show another date's stamps
- speech counts heard against attempted and marks the rest
- the week membership is Monday-to-Sunday

The fixture chain moved to `tests/contract/conftest.py`. Importing the
fixture functions into the new module made every test that took one a ruff
`F811`: a parameter named `client` redefines an imported `client`. A
conftest is where pytest expects fixtures shared by two modules, so they are
re-exported there once and neither module imports them.

Output in `bench/23/partA-tests.txt`.

```
uv run pytest tests/contract/test_console_mind_views.py   19 passed
uv run pytest tests/contract/test_console_{api,spa}.py    94 passed
uv run pytest                    2833 passed, 5 skipped, 1 xfailed in 86.0 s
uv run ruff check                All checks passed!
```

Engines through the whole of Part A, `systemctl --user show`, read-only:
`tier-b-vllm` 735161, `tts-qwen3-vc` 736972, `stt-nemo-speech` 737520, all
`active`, all `NRestarts=0`.

**Part A is done. Parts B and C follow below as they land.**

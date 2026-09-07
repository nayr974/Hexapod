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

**Part A is done.**

---

## Part B: the drain gate

Results 21 B.3: the writeback drain's voiced gate "is in practice 'was it
delivered', not 'was it heard'". It is "was it heard" now.

### What was wrong

`voiced_by_run` asked the delivering turn's `speech_outcome` and read a
NULL as **voiced**. Task 20 B.5 had a reason for that -- a delivering turn
the voice gateway never saw means a text-only path, and "the drain must not
wait forever for audio that is not coming" -- and the reason is sound for
the case it was written for. What it missed is the timing.

The drain fires at `VOICED_WAIT_S` = 20 s. At 20 s the outcome of any reply
longer than twenty seconds is still NULL, because the robot is still
speaking it. Task 21 B.3 caught exactly this live: run `r6347ac486954`, the
drain fired 21 s after the entry, the outcome was NULL, and the moment was
folded on a reply still in the air. So for precisely the long, considered
replies a realization rides on, the gate was crediting delivery as hearing
-- which is the confab-laundering `IV:980-1038` forbids, arriving by the
back door.

### What it does now

| `speech_outcome` on the delivering turn | gate | drain |
| --- | --- | --- |
| `spoken` | voiced | folds the moment |
| `cut` | voiced | folds the moment -- some of it was heard |
| `cancelled` | not voiced | drops it |
| `silent` | not voiced | drops it |
| NULL, delivery younger than the horizon | cannot say | holds the entry |
| NULL, delivery older than the horizon | not voiced | drops it and **counts it** |
| no delivering turn at all | cannot say | holds to `VOICED_GIVEUP_S`, unchanged |

The last two rows are the new ones, and keeping them apart is the point. A
proposal with no delivering turn was never spoken and may still be sitting
behind other speech, so it keeps the 2,400 s give-up it always had. A
proposal *with* a delivering turn and no mark went out; only the record of
it is missing, and that is a much shorter question.

### The horizon: 180 s, and its margin

`OUTCOME_HORIZON_S = 180.0`, knob `BRAIN_DRAIN_OUTCOME_HORIZON_S`, measured
**from the delivering turn**, not from the pending entry -- the entry is
stamped when the carrier fired and the delivery can sit behind other speech
for minutes before it starts.

The value is the planning session's, with the reason it gave: the outcome
is written at `audio.end` or at the cancel, a reply is well under three
minutes of audio, and a NULL past that is a mark that never landed -- a
defect to count, not a reply to credit.

**One correction to the margin, from the record.** The longest reply
measured on either box is `bench/21/partB/12-turn-rows.txt` turn 2898:
`spoken_ms` 90,511, `pcm_s` 109.32, and **137.31 s of wall clock** from the
turn row to `audio.end`. Against a 180 s horizon that reply had about 43 s
to spare. It fits, but "well under three minutes" is truer of the audio
(109 s) than of the wall clock the horizon actually races. That is why the
value is a knob rather than a literal, and the comment in the code carries
the number and the file it came from. If a longer reply ever appears the
failure is a moment dropped that should have been kept, which is the safer
direction of the two but is still a loss.

(The first figure I reached for was 90.5 s as the maximum "reply length".
That is `spoken_ms`, which task 21 A.2 established is PCM sent, not wall
clock; the wall clock for the same turn is 137 s. The horizon races the
wall clock.)

### Recorded as such

An unheard entry is counted as `unheard`, never folded into `dropped`: a
dropped realization is one the robot decided against saying, and an unheard
one is a mark that never arrived. If the two shared a counter, a broken
recorder would look like a quiet robot -- which is the same defect Part A
found on the console's speech page, in the drain's shape.

It lands in three places:

- `writeback_drain`'s returned counts, as `unheard`
- `state.mind.writeback`: `unheard_total` (cumulative, survives a restart)
  and `unheard_last` (this pass's entries with run id, faculty, delivery
  time and age). Visible at `/api/state/mind.writeback`
- `/health.mind.reflective.unheard`, read from that state rather than from a
  pass counter, so a restart does not reset it to a reassuring zero
- a `log.warning` naming the run, the faculty, the age and the horizon

Not the ledger. `residents` writes `memory` rows and nothing else by rule
(the module's own note above `MEMORY_SOURCE`), and a missing mark is an
operational defect, not something the robot was told and could recall.

### Changed

| File | What |
| --- | --- |
| `mind/src/mind/residents.py` | `OUTCOME_HORIZON_S` + `_outcome_horizon()`; `delivery_of()` and `delivered_at_of()` split out; `voiced_by_run` returns `None` on NULL; `writeback_drain` gained `delivered_at=` and the `unheard` branch |
| `brain/src/brain/mind_loop/reflective.py` | `health()` reports `unheard` |
| `tests/rules/test_mind_residents.py` | the NULL case of the resolver rewritten with its reason; 7 new tests |
| `tests/rules/test_mind_loop_reflective.py` | the health assertion |

`delivered_at` is injectable for the same reason `voiced` is: the store
stamps `ts` with the real clock and these tests run on a fixed one.
`test_the_delivered_at_reader_reads_a_real_turn` covers the default reader
against a row the store stamped itself, so the injection cannot hide a
broken reader.

One test earned its own note. `test_the_drain_over_a_fixture_day_of_replies`
runs a whole day in one pass -- six carriers, delivered and answered by the
six things the column can be -- and asserts the entire tally as a dict
rather than one counter at a time. Its first version injected a flat
"delivered five minutes ago" for every run, including the one that was
never delivered, and it passed the drain a lie: two `unheard` where the
truth is one `unheard` and one still pending. The stub now asks the real
reader whether a delivering turn exists and overrides only the clock. A
stub that answers the question under test is not a fixture.

```
uv run pytest tests/rules/test_mind_residents.py \
              tests/rules/test_mind_loop_reflective.py    94 passed
uv run pytest        2 failed, 2839 passed, 5 skipped, 1 xfailed in 84.5 s
uv run ruff check    All checks passed!
```

The two failures are not this task's and not this box's:
`test_mind_becoming.py::test_the_persona_placeholder_is_named_in_the_digest_and_the_outcome`
and `::test_the_five_mind_views_render_from_the_state_rows` both read the
live `prompts/` and assert the placeholder era, and `3291de4` put Ryan's
real SOUL, IDENTITY and USER in. `persona_note()` returning `""` is the
correct answer now; the defect is a test that asserts against a directory
whose contents are not the test's to control. Reported at once; gx10-1's
worker has the fix in flight as the gate for its persona restart, so this
box did not take it. Details in `bench/23/partB-tests.txt`.

---

## Part C: what results 21 leaves

Read as pushed, at `3291de4`. Results 21's own "Half done, for the next
session (or the box that owns it)" list is six items, and Part D adds four
more addressed to this box. Every one, with what was done:

| # | Item | This box? | Code/tests? | Outcome |
| --- | --- | --- | --- | --- |
| 1 | Part C's write-up — tonight's window read out of the rows | no | no | `gx10-1`'s: its cron, its store, its window |
| 2 | B.4 — Ryan's ten spoken turns at the robot | no | no | Ryan's, at the robot, which is on `gx10-1`'s head link |
| 3 | The keys restart | half | no | this box's half is task 22, done and live: all three engines keyed, `NRestarts=0`. The brain's restart onto `speech-box.env` is `gx10-1`'s |
| 4 | **The drain gate** — "`gx10-2`'s next slice, not this box's" | **yes** | **yes** | **Part B above** |
| 5 | **`docs/results/20-mind-slice-3.md:267-268`'s two stale `intentions` cells** | **yes** | no | **done** — see below |
| 6 | B.2's four outcomes not re-run on the fixed recorder | no | no | a live pass at the robot on `gx10-1` |
| D.2.1 | The overlays go on spelling their own absolute paths | yes | no | nothing to change, as results 21 says. Confirmed: the three `deploy/gx10-2/*.service` files still spell `/home/ryan/repos/Hexapod` literally, and `units-install` globs `deploy/*.service` only |
| D.2.2 | Do not run `make units-install` while the overlays are linked | yes | no | a hazard to respect, not a change. No `make units-install` was run in this task; nothing in task 23 touches `deploy/`. The safe form (`cp --remove-destination`) is a Makefile change and `deploy/` is out of this brief's scope |
| D.2.3 | `HEXAPOD_REPO` in `deploy/gx10-2/box.env` is read by no unit | yes | no | not taken: `deploy/` is not this task's |
| D.1 carry-over | `deploy/gx10-2/stt-nemo-speech.service` still has `TimeoutStopSec=60` and no `ExecStop` | yes | no | **already closed**, in task 22 (`b929c9b`). See below |

So of the ten, exactly one is code and tests for this box — the drain gate —
and it is Part B.

### Item 5, done

`docs/results/20-mind-slice-3.md`'s sized-deadline table read `60 s` as the
rules' floor for `intentions.mint` and `intentions.reconcile`, and `125.3` /
`125.4 s` sized. The floor is **90 s**: `mind/src/mind/intentions.py` has
`MODEL_TIMEOUT_S = 90.0` and `MODEL_MAX_TOKENS = 300` for both call sites.
Recomputed with the table's own formula
(`floor + input × 0.0006 + max_tokens × 0.13`): 90 + 400×0.0006 + 300×0.13 =
**129.2 s** (+39.2), and 90 + 500×0.0006 + 300×0.13 = **129.3 s** (+39.3).
These match `bench/20/sized-deadlines.md`'s correction and task 21 A.2's
live 129.1 s exactly.

A dated note stands under the table saying what was wrong and who found it.
Task 21 flagged these cells and left them on the rule that "a worker does
not rewrite the other worker's record" — which was right, and this is its
other half: the owner of the file making the correction, with the finder
credited.

### The D.1 carry-over was already closed

Results 21 records that `deploy/gx10-2/stt-nemo-speech.service` "still has
`TimeoutStopSec=60` and no `ExecStop`". That was true when Part D was
written, against HEAD `b4b4f39`. It is not true now, and I checked the file
rather than repeating the sentence: the overlay carries
`ExecStop=-/bin/kill -INT $MAINPID` and `TimeoutStopSec=10`, put there by
`b929c9b` ("Task 22: bound the STT stop in the gx10-2 overlay, per task 21's
measurement") during task 22's cutover. The installed unit on this box has
both lines and `systemctl --user show stt-nemo-speech -p TimeoutStopUSec`
reports `10s`, so it is live, not merely committed.

Task 22 Part D measured the cutover this bounded stop made possible: the
robot lost **1.41 s** of ear, against the ~12.5 s I had predicted from the
old sixty-second timeout. That prediction was wrong for a reason worth
keeping — the old engine held the brain's socket open through the whole
bounded stop — and it is recorded in `docs/results/22-speech-box-keys.md`.

So nothing in results 21 addressed to this box is outstanding. The three
D.2 items are `deploy/` and stand as results 21 describes them: D.2.1 needs
no change, D.2.2 is a hazard to respect (no `make units-install` was run in
this task, and task 23 touches no unit), and D.2.3 is a dead variable in
`box.env` worth a line in some later `deploy/` brief.

Nothing else in results 21 is addressed to this box.

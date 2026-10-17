# Results 218: a reader with no writer is blind, and a swallow with no row is silent (gx10-1)

Box: gx10-1. Worktree `/dev/shm/hx218m`, never the live tree. Receipt: **LIGHT**,
`gates218c`, `sum-of-exits 0 over 2 gates: lint 0 test 0`. Brief:
`docs/tasks/218-a-reader-with-no-writer-is-blind-and-a-swallow-with-no-row-is-silent.md`.

The task's own shape, stated once: three of its five steps repaired a place where
an **absence could not be told from a measurement**, and the fourth found that
four of the nine rows it was sent to decide had live writers all along. The
instrument faults this file records are the same shape as its subject, which is
not a coincidence and is noted where each one lands.

## 1. The premises, re-read in the hour (tree `f0e01cd9`)

Every `file:line` in the brief was opened in the worktree's own tree before
anything was edited. **All reproduced** except as noted. **Every line number in
this table is at `f0e01cd9`, the tree the premises were read in**, and two of
them moved in the published tree because this task edited around them: 2c's two
attaches are now `app.py:3236` (mind) and `:3253` (nightly), and the swallow-site
block now runs `row_keys.py:2566-2593` with the two new slugs at `:2583` and
`:2593`. A table of premises is a reading of one tree and is pinned to it.

| premise | verdict |
|---|---|
| `app.py:3942-3946` the suppress + two deferred imports + the assignment | reproduced |
| `briefing_music.py:129` `getattr(mind, "roon_now_playing", None)` | reproduced |
| `roon.py:136-146` `stub_now_playing` returns `None` | reproduced |
| `app.py:3168-3172`, `:3185-3189` 2c's two repaired attaches | reproduced |
| `row_keys.py:2560-2575` the two site constants and `SWALLOWED_SITES` | reproduced |
| `briefing.py:125` `FETCH_CRON = "17 */3 * * *"` | reproduced |
| `supervisor.py:296-299` registers `briefing_fetch` with that cron | reproduced |
| `jobs.yaml:34-38` the comment; `:41` `timezone: America/Vancouver` | reproduced, **but the paragraph is 34-39**, not 34-38: line 39 is part of the same sentence and was rewritten with it |
| `briefing.py:1255` `apply_family`, callers `:915` and `:1363`, no boot call | reproduced |
| `api.py:1261` `@router.get("/jobs")`, read-only | reproduced |
| `mind/common.py:443` `STATE_PREFIX = "mind."`, `:446-447` `state_key`, `:451-457` the fail-open docstring | reproduced |
| `perception/row_keys.py:832` `ROOM_STATE_KEY = "room_now"`; `gates.py:526-531` `read_room` | reproduced |
| `(row or {}).get("json")` | **`briefing.py:1177`, not `:1176`** |

### 1.1 THE PREMISE THAT DID NOT REPRODUCE, AND IT WAS MINE

The brief said three of the five `room_now` readers have no fallback and have
"read None on every tick since they were written". **Only one was blind.**
Verified against the blob, not a working tree:

- `f0e01cd9:mind/src/mind/predict.py:255-263` — `read_state(store, "room_now")`
  is followed immediately by `if room is None:` and a bare
  `store.get("state", "room_now")`. **Not blind.**
- `f0e01cd9:mind/src/mind/vitals.py:376-385` — `room_row` reads the **bare key
  FIRST** and falls back to `read_state` last. **Not blind, and in the right
  order.**
- `f0e01cd9:mind/src/mind/rhythm.py:608` — `read_state` alone. **The one blind reader.** In the published tree that read is `read_room(store)` at `rhythm.py:640`; 608 is pinned to its tree because the fix moved it.

I confirmed the brief's table by opening each cited LINE and did not read the
three lines after it, then relayed the result to the planning session as
measured. That is the read-the-consumer rule broken at the exact place this
file quotes it, and the step-3 red the brief asks for ("predict, rhythm and
vitals see None on the same fixture") is **impossible as written**. What the
change actually does is remove a dead per-tick read from four readers and
reduce the room to one spelling — and restore sight to one faculty.

## 2. Step 1: the scrobbler's wiring is a named site

`app.py`'s `contextlib.suppress(Exception)` around the scrobbler's source
assignment is now the shape 211 step 2c built: `try`, `log.error` naming what
is not wired, `self._record_swallow(SWALLOWED_SITE_SCROBBLER_SOURCE, exc)`.

**The slug is `mind.scrobbler_source`.** Every existing slug names the OWNER OF
THE HANDLER first, not the subsystem the call reaches — `context.warm_outer`,
`history.reseal`, `voice_admission.onset`, `turn.gate.rest`, `mind.attach`. This
handler is the mind's build, so `mind.*` keeps a census of "things the mind did
not get" complete; a `roon.*` prefix would have split it.

**Red, by reverse-apply to the `contextlib.suppress` shape** (file size differed
357848 vs 358246, so not a same-size revert serving a stale `.pyc`; caches
cleared):

```
>       assert len(rows) == 1, "one swallow, one row"
E       AssertionError: assert 0 == 1  +  where 0 = len([])
1 failed, 1 passed, 15 deselected
```

No row — the right red, not an import error and not a wrong site. Green after
restoring: `2 passed`. The `1 passed` in the red run is the control arm (a
*working* wiring sets the attribute and writes nothing), without which the
failure arm could not tell "the handler recorded it" from "this path writes a
row regardless".

**Behaviour on a failed wiring is unchanged** and asserted, not asserted in
prose: the mind is still built, the attribute is still absent, the consumer's
`getattr` default still yields the stub and still records `skipped, no
transport`. Only the silence goes. The row also asserts
`"integrations.env" not in json.dumps(row)` — the path never reaches a row.

**The live reader's kind, from the row rather than from the code:**
`state.mind.music.last_check` reads `skipped / unreachable` with the core's own
errno-113 sentence, which **the stub cannot produce** (the stub's reason is `no
transport`). So the live wiring did succeed; what was missing was any way to
know that, which is what the row now gives.

## 3. Step 2: the comment names two mechanisms

`jobs.yaml`'s paragraph joined the registration ROUTE and the INTERVAL with one
"and" and then said `briefing_fetch` "is added the same way". Only the route
travels. It now states them separately, with every citation opened at merge
time: the route (runtime `add_job`, because the integration list is read from
`integrations.env`, and because a declared `after:` on a runtime job raises
`JobsError` at boot — `jobs.py:171-175`), and the intervals (probes on
`FIRST_PROBE_S` 2.0 → `MIN_INTERVAL_S` 10.0 → `MAX_INTERVAL_S` 600.0;
`briefing_fetch` on `FETCH_CRON` against this file's own
`timezone: America/Vancouver`, giving the observed UTC fire set 01:17, 04:17,
07:17, 10:17, 13:17, 16:17 with the fill about three minutes later — **the fill
stamp is written by the WORK and is not the stamp of the fire**). Results 216
§8g is cited, not restated.

`tests/golden/test_scheduler.py` and `tests/rules/test_boundary_one_zone.py`
both read `jobs.yaml` and **both passed untouched**: the comment moved nothing
either asserts. The file was re-parsed the way the scheduler parses it, through
`brain.scheduler.jobs` rather than a bare `yaml.safe_load`, and still yields
`timezone: America/Vancouver`, `jobs: ['boundary_0400', 'prefix_rewarm']`.

**A citation defect found inside the one being fixed:** `supervisor.py:325`
cites the `after:` validation as `jobs.py:170-173`; `:170` is the duplicate-name
raise and the loop runs `171-175`. Recorded, **not edited** — out of this span,
and someone should take it deliberately. The third unresolvable citation of the
day, after this comment's and `soma.py`'s.

## 4. Step 1b: the briefing tool at boot — and the surface that would have lied

`briefing_read` left the robot at every restart and could not return for up to
one `FETCH_CRON` period: `apply_family` ("register `briefing` iff the summary is
fresh") had exactly two callers, both job edges, and no boot call. Measured
after the 16:39:07Z restart: `/health.tools` 14 tools in 8 families before, **13
in 7 after**, no `briefing` family, while `summary_state` read `fresh=True`, 7
stories, `age_s` 1611.6 against `FRESH_S` 21600.

One `apply_family` call now runs on the boot path. **Where it runs is the whole
step, and the first placement was a half-fix.**

The first build put it in `_lifespan`. That works for the registry — but the
startup seal `_align()` is `app.py:2215`, **inside `start()`**, which uvicorn
runs to completion before the lifespan. So the tool would have been
**registered and absent from the prompt the model is served**, waiting on
`_on_tools_changed`: gated by `BRAIN_TOOL_REALIGN` (default True, `:1491`),
floored at `TOOL_REALIGN_MIN_S` 300 s, costing a warm turn — and under
`BRAIN_TOOL_REALIGN=0`, never arriving at all. `/health.tools` would have shown
the family the whole time. **A tool the robot has and cannot see, behind a
surface that reads like success.**

The call is now `app.py:2265`, in `start()`, above `_render_prelude()` and
`_align()` and above the `subscribe` — the position the `rest` family already
occupies four lines up, for the reason `_on_tools_changed` states itself: *"the
startup alignment renders the specs itself, so a family registered before it is
already counted."* `self.store` (`:2015`) and `self.tools` (`:2084`) are both
built there, in a different phase of the process, so neither can be unbuilt on
any path that reaches it.

Wrapped, and therefore given its own declared site
`SWALLOWED_SITE_BRIEFING_FAMILY_BOOT = "briefing.family_boot"`: `apply_family`
guards its own registry mutation but not `summary_state`'s
`from mind.briefing import FRESH_S`, and an unimportable `mind` on the startup
path would be a brain that does not start.

### 4.1 Two things deliberately NOT done, each with its reason

**`"briefing"` was not appended to `self.tool_families`.** The first version
mirrored the `rest` family and did. That list is published as
`/health.core_families` (`:5973`) and is **never updated on a withdrawal**, so
one fresh boot would have had `/health` claim `briefing` as a core family for
the life of the process, while this family leaves again the moment the summary
goes stale — a published field that is a boot constant beside a live sibling.
The reason is a comment at the call site so the next reader does not re-add it.

**`aligned_tool_specs is None` is ambiguous and an arm nearly asserted on it.**
`warm_tool_specs()` returns `None` and never `[]` for a registry with nothing to
offer, so a seal over an empty registry logs `0 tool(s) counted` and leaves the
field `None` — **the same value as "never aligned"**. Two arms failed with
"nothing was sealed" against a brain that had sealed perfectly well. The
discriminator is `self.aligned`, set on the line above it and used for exactly
this by `_on_tools_changed:4308`. This is an absent-versus-zero collapse **in a
field we publish**, which is 217's own subject; it is owed in §8.

### 4.2 The arms

- **Fresh summary** — row built by calling `briefing_summarize`'s own writer
  (`registry=None`, so the fixture cannot answer its own question), then the
  real `apply_family` and the real `_align()` in `start()`'s order. Asserts
  **both** surfaces: `tools.names()`/`tools.families()` **and**
  `briefing_read in aligned_tool_specs`. Red, with the subject half flipped to
  seal-first/apply-after — note the registry assertions above it all PASS:

  ```
  >       assert briefing_module.TOOL_NAME in sealed_tool_names(brain)
  E       AssertionError: the tool is registered but NOT in the prefix the model
  E       is served; the seal held ()
  ```

  That same state is driven inside the passing arm as its mirror, so the
  discriminating power lives in the committed test and not only in a transcript.
- **Stale summary** — same writer, stamp seven hours back; asserts `present is
  True and stories` first so an absent row cannot pass it for the wrong reason,
  then that neither surface carries the tool. **This arm passes on the pre-fix
  tree and is NOT a reverse-apply discriminator**, which is stated rather than
  claimed: it was falsified instead against the plausible wrong fix, an
  unconditional `register_family` at boot, which it reds.
- **Placement** — AST over `Brain.start`'s body: the apply before `_align()`,
  `_align()` before `subscribe`, all three found (the denominator: an `a < b`
  over two `None`s cannot be what passes), and no `apply_family` in `_lifespan`.
  Red both ways — moved below the seal (`assert 2269 < 2265`) and removed
  entirely.

**The honest cost of the move:** `Brain.start()` is driven by no test in this
tree, a ruling four other files record. The behavioural arms drive the real
`apply_family` and the real `_align()` in `start()`'s order, and the placement
arm asserts that `start()` is the thing with that order — but arm 1 would pass
with the call sitting in a function nobody calls. The `_lifespan` placement could
drive its own production call site; this one cannot. Stated in the arm's
docstring, not papered over.

## 5. Step 3: the room reaches the mind through one seam

`read_state(store, "room_now")` asks for `state.mind.room_now` — a row nothing
writes — because `state_key` prefixes every name with the mind's own prefix.
Perception writes the bare `state.room_now`. Five readers asked for the
prefixed row.

**The seam is `mind/common.py`'s `read_room(store)`**, and it **takes no key
argument** — that is the load-bearing part: `read_state(store, name)` can be
called with the wrong name, and that call *is* this defect; a signature with
nowhere to put a name cannot be. A test pins the signature at `["store"]`. The
name matches `brain/turn/gates.py:526`'s existing `read_room` (same contract,
same name) and `brain/social/moment.py:1198-1210`, which is the previous repair
of this same defect. The constant `ROOM_STATE_KEY = "room_now"` is **repeated,
not imported** — `mind` declares `dependencies = []` — with a test asserting all
three packages hold one identical string, because a fourth spelling is what this
whole defect was.

**Bare-only, not a fallback**, argued at the seam: nothing writes the prefixed
row; `STATE_PREFIX` *means* "a row the mind owns" and the room is perception's,
so routing it through `state_key` asserts a false ownership; a fallback would be
this defect's own shape again, since `read_state` fails open and a future
mind-owned room row would silently replace perception's for all five faculties
with no error anywhere. A test records every key the seam asks the store for and
asserts `asked == ["state.room_now"]`, so the decision is pinned and not just
its result.

**Six call sites, not five** — `predict.py:150` in `gate()` was a bare inline
`store.get("state","room_now")` absent from the brief's table; leaving it would
have kept a second spelling in the same module. `mood._room_row` and
`vitals.room_row` are gone (the latter's only caller was `soma`, so one row no
longer keeps two reader names), and with them two docstrings calling perception's
live row "the gates' fixture" — which it never was. An AST census closes it with
a denominator: across all of `mind/src`, exactly **one** `*.get("state", k)`
mentions a room (the seam's own) and **zero** `read_state(..., <literal with
"room">)` calls remain, with a `>= 4` guard so an empty census cannot pass.

### 5.1 What a room changes, per faculty, from each one's own code

1. **brief** — `brief.py:240-241`: with no room the NOW line **states an empty
   room as fact**.
2. **mood** — `mood.py:1240`: `if inputs.present is not None:` guards the block,
   so with no room mood **never computes a departure nudge (rules 28-29) and
   never resets `last_engaged_at`** on arrival or departure (rule 39).
3. **predict** — `predict.py:631`: `if not opened.open:` then `return None`, so
   with no room **no forecast pass is built at all**.
4. **rhythm** — `rhythm.py:504` states it and `:507` enforces it
   (`if expected is None or observed.present is None:`): *"`present is None`
   yields nothing at all"*, so with no room **not one deviation of any of the
   four kinds can be raised**.
5. **vitals** — `vitals.py:213-214` (`if observed is None: return
   Reading("unknown", "no room row")`): the room-sense vital is permanently
   `unknown`, so **soma can never report "the room daemon is dead"**.

### 5.2 THE SECOND DEFECT: the seam alone would have made rhythm WRONG

`tick_rhythm` (`loop.py:577-581`) calls `tick()` with no `inputs`, and the
default `RhythmInputs.identities_present` is `0`. While the room read `None`,
`compare` short-circuited and the zero was invisible. Fix the seam alone and
`present` becomes `False` in an occupied room, and `compare` emits
**`absence_unexpected` — "usually here by now" — with somebody standing there.**
Measured on the same live row:

```
  blind (pre-fix: no room)        -> present=None   deviations=[]
  seam only, identities_present=0 -> present=False  deviations=['absence_unexpected']   <-- FALSE
  seam + the derivation           -> present=True   deviations=[]
```

So `rhythm.identities_in` is now the one copy of that derivation — rule 163's
"re-derive to one `observe`" applied to `observe`'s own argument — used by
`tick`'s default and by `predict._observed`, which held the only copy. The
expression is predict's unchanged, including that it double-counts a named
person (`room.py:665` sets `people = len(names)`); only `> 0` is ever asked of
it, so behaviour is identical and it was left rather than silently re-derived.

### 5.3 The blind faculty's complete live footprint, all-time

The sub-agent's store reads were refused by this session's classifier, so it
published a falsifiable prediction instead and the orchestrator tested it:

- `state.mind.rhythm_now` — updated **2026-10-17T17:22:09.823Z**, seconds before
  the query, `observed.present = None`, **0 deviations**.
- `ledger source='rhythm'` — **0 rows, all time**; `$.event like 'rhythm%'` — 0.
- Control: `state.mind.mood` 17:09:08.325Z and `state.mind.soma` 17:19:08.634Z,
  both live that minute.

**The rhythm faculty has run every tick and published a row every tick for the
life of this box, and has never once produced a deviation or a ledger row** —
because `present` was `None` on all of them, and `read_state` fails open by the
mind's own rule. The control is what makes that a finding rather than a stale
number: a dead writer, a dead store and a dead box would all read the same
without it.

## 6. Step 5: receipt and publish

### 6.0 The BEFORE reading, and the expectations written before the restart

Taken from the pre-218 child (started 16:39:07Z, live tree `56ac9fb3`) at
**2026-10-17T18:12:46.925Z**:

```
tools.count              13
tools.families           7    [camera, deep_think, enrolment, home_assistant, memory, rest, web]
briefing_family_present  False
briefing_read_offered    False
prefix_tools             13        <- the SEAL the model is served
core_families            6    [camera, deep_think, enrolment, memory, rest, web]
summary fresh=True  age_s=6760.2  stories=7   (FRESH_S 21600)
mind.rhythm_now  updated_at=2026-10-17T18:12:10.718Z  observed.present=None  deviations=0
ledger source='rhythm'   n=0   (all time)
```

**The first two lines of that block are the defect in one reading**: the shipped
predicate says the summary is FRESH, and the tool is absent from both the
registry and the seal. The robot is entitled to `briefing_read` and does not
have it.

**Expected after the restart, written now so it cannot be fitted afterwards:**

1. `tools.families` **8**, gaining `briefing`; `tools.count` **14**, gaining
   `briefing_read`.
2. `prefix_tools` **14** — the one that matters, because it is the seal the model
   is served rather than the registry. 13 here with 14 families would be §4's
   half-fix reproducing.
3. `core_families` **UNCHANGED at 6** — §4.1's deliberate omission. A 7 here
   means someone re-added `briefing` to `tool_families` and `/health` will claim
   it for the life of the process.
4. `swallowed_exception` rows at the two new sites: **0**, beside
   `mind.jobs.registered 21` as the control that the wiring ran at all.
5. `mind.rhythm_now.observed.present` **non-null** — the first time this box has
   published a readable value there. A `rhythm` ledger row would be the first in
   the store's history; its absence is NOT a failure, because a deviation needs
   a baseline and an actual departure from it, and §5.1 line 4 is only the claim
   that the faculty can now raise one.

### 6.1 Three receipts, and only the third certifies anything

| run | tree | environment | verdict |
|---|---|---|---|
| `gates218` | `4654917b` | a venv `uv` created **inside the worktree** | green, 9199 passed / 15 skipped |
| `gates218b` | `9186e98d` | live venv, **no `PYTHONPATH`** | **11 failed, 3 errors**, `sum-of-exits 2` |
| `gates218c` | `9186e98d` | live venv **+ `PYTHONPATH`** over the worktree | **`sum-of-exits 0 over 2 gates: lint 0 test 0`**, 9198 passed / 16 skipped / 13 deselected / 1 xfailed in 545.29 s |

`gates218c` is the receipt: midgate matcher SEEN (own-cgroup=2 on attempt 2,
both pids named, interpreter `/home/ryan/Repos/Hexapod/.venv/bin/python`),
`foreign=0` at every census, `anchored-FAILED 0  anchored-ERROR 0`, nvrm 0
in-window against 1,953 kernel lines since boot by the same `--since` form, no
stray venv. Archived with sha256 at `~/bench-archive/218/`.

**Run 1 was taken in the wrong environment** — `four_gates.sh` was launched
without `UV_PROJECT_ENVIRONMENT`/`UV_NO_SYNC` exported, so `uv` built a 262 MB
venv inside the worktree and the whole receipt ran in it. A real measurement of
the tree's tests in a freshly resolved environment, and **not** a measurement of
the environment the robot runs in, which is what a receipt is for. It named the
interpreter twice in its own output and those lines were read as proof the
midgate matcher worked, without asking *which* interpreter it had found.
`push_gate.sh:229-231` caught it.

**Run 2 went red for a SUBJECT SPLIT, not a defect, and that is this file's
sharpest instrument finding.** `make test` is `$(UV) run pytest` and sets no
`PYTHONPATH`, so with the live venv the editable `.pth` *absolute* paths win:
from the worktree, `mind.common` resolved to
`/home/ryan/Repos/Hexapod/mind/src/mind/common.py` with `has read_room: False`.
**It collected the worktree's TESTS and ran them against the LIVE TREE's CODE.**
All 14 failures were inside the new test files, which is the signature.
**"My change is broken" and "my tests never met my change" are the same red**;
only the interpreter path plus which tree `PYTHONPATH` points at tells them
apart. What turned it into a measurement was running the one-line import check
(`assert mind.common.__file__.startswith(<worktree>)`, `hasattr(m,'read_room')`)
**before** re-running, rather than concluding from the red.

**The count reconciliation.** Run 1 was 9199+15 and run 3 is 9198+16 — **both
9214 on passed+skipped**: the same test set, one test moving between buckets with
the configuration. A ±1 was also queried against gx10-2's 9,180, which is not
comparable at all (different tree, different skip set, a tokenizer glob that
skips by name per box). **Compare `passed + skipped` with the skip set named,
never bare `passed`, and never across boxes.**

### 6.2 The replay arm for gx10-2's 210, run on this box

The recordings live here and gx10-2 skips those cases, so brief 210 asks for this
by name. On this tree: the replay-marked set is exactly
`tests/replay/test_perception_gate.py`, **2 tests, 2 passed** in 19.02 s; the cv2
overlay set is `tests/rules/test_perception_sev.py`, **34 passed** in 27.01 s.
A prediction was also derived here and later confirmed on gx10-2's own tree:
nothing in `tests/`, `brain/src` or `perception/src` names `POSE_WHO`,
`POSE_POLICY` or `POSE_WHO_AT`, the replay file carries no row_keys exact-set
pin, and `test_perception_sev.py`'s exact-set assertions are all SEV-scoped — so
210's three constants could not red either set, and the file that would notice a
pose-shape change (`test_row_shapes.py`) is in gx10-2's own gate.

## 7. Step 4: the nine rows and the uncalled function, decided

**Four of the nine had live writers, and the discriminator was one SQL query
against the `state` table's own `writer` column** — not an AST census:

| row | the store says | decision |
|---|---|---|
| `body_pose` | writer `brain.body`, **16:52:39.847Z** | CENSUS ERROR — `telemetry.py:365` `self._set("state", BODY_POSE_STATE_KEY, row)`, every frame |
| `room_now` (bare) | writer `perception.room`, **16:52:38.991Z** | CENSUS ERROR — step 3's subject, not a step 4 row |
| `day_boundary` | writer `brain.scheduler`, **11:00:00.000Z** | CENSUS ERROR — `Store.day_boundary` (`store.py:421`, docstring `:432`), from `handlers.py:66` and `api.py:1809` |
| `mind.becoming` | writer `mind.becoming`, **08:46:45.604Z** | CENSUS ERROR |
| `mind.engagement` | ABSENT | NO WRITER, **already recorded**: `overview_views.py:46` "was here and is gone: nothing writes it", `moment.py:2506-2507` "the invented key CLAUDE.md records by name". Readers `predict.py:236` and `:593` (post-fix lines; `:239`/`:605` at `f0e01cd9`). **Owed**, not built |
| `mind.goals` | ABSENT | NO WRITER ever (history: only reader-adding commits). **Declared-pending by its own reader**, which returns `{"goals": [], "gap": "no goals engine in this slice (rules s12)"}` |
| `mind.interests` | ABSENT | NO WRITER ever. Declared-pending: *"s13's strong interests ... **when there is an engine for them**"* |
| `mind.lived` | ABSENT | NO WRITER ever. Declared-pending: *"read as `state.mind.lived` **when something writes it**"* |
| `mind.robot_intent` | ABSENT | NO WRITER anywhere. **Reader correct by design** — `effective_intent` is built for the absence (rule 84, "an absent console is not a power-down"). The defect was the PROSE; see below |
| `route_effects.last_appraisal` | — | **REMOVED.** Zero references: not called, not imported, not in `__all__`. Its row's only writer has both call sites inside the deregistered `tick_appraise`, and 217 retired the `/health` field it was written for |

**Why the census missed four.** It was an AST census over write-CALL sites, so it
could not see a write through a dedicated store METHOD (`Store.day_boundary`), a
write through a generic helper (`self._set("state", KEY, row)`), or a writer
whose module name equals its writer string. **The `writer` column is the
dataflow answer and the AST was the name answer.** The two are complementary and
not redundant: `writer` answers for every row that has ever been written and is
silent for ABSENT rows, which is exactly where the AST census is the right tool.
A census of writerless rows should be JOINED against the store.

**Three of the five genuinely writerless rows are the pattern the rest of the
tree should copy**, which is worth saying because this task is otherwise a list
of absences that lied: `mind.goals`' reader surfaces the absence as a declared
**gap with its reason** rather than as a zero — the three-zeros rule done right,
by a reader whose row has never existed.

`soma.py`'s module docstring claimed `state.mind.robot_intent` is "written by the
console (`docs/contracts/console-api.md`'s writer)". **That contract does not
mention the key** and nothing in this tree writes it; the writer is the OLD
robot's console start/stop route (`docs/rules/mind-affect.md:480`,
`docs/results/14-mind-slice-1.md:81`, which records the owner as "the console ...
read by soma, never written by it") and was never ported. The reader needed no
change. One sentence corrected.

## 8. Audit rows

No audit row moved. Step 1's and 1b's sites are new `SWALLOWED_SITES` members,
which `tests/rules/test_swallowed_exception.py`'s exact-set pin declares — **the
one pin edited, as a declaration: the `==` stays an `==` and both new slugs are
listed by name, so a site arriving is still visible there and a site vanishing
just as much.** `personality.md` section 4's rows are the planning session's to
move now that three of the five room readers' dead reads are gone and rhythm can
see; §3.5 and the 5.x rows are untouched by this task.

## 9. Owed, by name

1. **`app.py:3225`** — `with contextlib.suppress(Exception): self.integrations.attach(self.scheduler)`.
   A **fourth** member of 2c's family, four lines from 1b's new block. A failed
   integrations attach registers no probes and no `briefing_fetch` and says
   nothing, and unlike the two attaches there is no positive control nearby, so
   the only detector is "no briefing rows for three hours". Four sites now want
   one brief, not four.
2. **`aligned_tool_specs is None` means both "never aligned" and "sealed with an
   empty registry"** (§4.1) — an absent-versus-zero collapse in a published
   `/health` field, which is 217's subject. The honest reading needs
   `self.aligned` beside it.
3. **`mind.engagement`'s two readers** (`predict.py:236`, `:593`) read an
   invented key that CLAUDE.md already records by name. Behaviour-neutral to
   remove, since the read is always `{}`; not removed here because it is beyond
   step 4's decision deliverable and wants its own arm.
4. **`supervisor.py:325`** cites `jobs.py:170-173` for a loop that runs 171-175.
5. **`residents.py:126`** reads `store.get("state", "room_now")` with a bare
   literal where brain's own `ROOM_STATE_KEY` exists — behaviourally correct,
   the same shape that caused step 3.
6. **`vitals.py:210`**'s docstring still says "Both are absent until Phase 4" —
   a dated premise; perception is live.

### 6.3 The publish, and all five expectations MET

**Published.** Live tree `56ac9fb3` → `7a36eacf` through `push_gate.sh --prepare`
(the pull that is the publish, results 211 §8.6); `brain.service` and
`perception.service` restarted **19:26:41 UTC**, perception again at
**19:39:12 UTC** for the reason in §6.4. The quiet gate read OPEN before each
restart with its exit captured in a variable and branched on beside a 0-line
`git status --porcelain`, never piped. The four `.pth` sha256 prefixes unchanged.

The span carries **218 and 210 together**: `brain/app.py`, `row_keys.py`,
`scheduler/jobs.yaml`, `mind_loop/brief.py`, `mind_loop/route_effects.py`,
`mind/common.py`, `mood.py`, `predict.py`, `rhythm.py`, `soma.py`, `vitals.py`
(218) and `body/gaze_policy.py`, `body/gaze_relay.py`, `body/telemetry.py`,
`perception/row_keys.py` (210 steps 3 and 5, gx10-2's, passengers here).
`perception/src` in the span is why perception restarted at all.

| expectation, written at 18:12Z before the restart | reading | verdict |
|---|---|---|
| `tools.count` 13 → **14**, `tools.families` 7 → **8** gaining `briefing` | 14, 8, `briefing` present, `briefing_read` offered | **MET** |
| `prefix_tools` 13 → **14** — the SEAL, not the registry | **14** | **MET** |
| `core_families` **unchanged at 6** | 6, no `briefing` | **MET** |
| **0** rows at the two new swallow sites, with `mind.jobs.registered 21` as the control | 0 and 0 since boot and all-time; registered **21** | **MET** |
| `mind.rhythm_now.observed.present` **non-null** | `True` | **MET** |

**The second expectation is the one that mattered**, and it is the difference
between this publish and §4's half-fix: 8 families with `prefix_tools` 13 would
have been a tool the robot has and cannot see. 14 and 14 is the tool in the seal
the model is served. And the third is the negative control: `core_families` 6
means nobody re-added `briefing` to `tool_families`, so `/health` is not claiming
a core family that leaves when the summary goes stale.

**§5.2's repair, demonstrated on the live path and not only in the fixture.**
The honest reading needed a paired sample, because the first one was not
attributable: at 19:39:43 rhythm read `present=False` while the room row I then
read said `n_present=1` — but that room row was 16 s LATER than the rhythm fire,
so it said nothing about what rhythm saw. Sampling both rows until the next fire:

```
rhythm fired at 2026-10-17T19:40:43.045Z   present=True  deviations=0
last room row at or before it: 19:40:42.247Z  n_present=1
of the last 6 room rows before the fire, 6 had n_present>0
```

**`present=True` in an occupied room, and no deviation** — so `identities_in`
reaches the live comparator and the false `absence_unexpected` §5.2 predicted
did not occur. `ledger source='rhythm'` is still 0, which is correct and not a
failure: a deviation needs a baseline AND a departure from it, and this is the
agreement case.

### 6.4 A PUBLISH HAZARD FOUND BY CAUSING IT: `restart brain perception` races the store socket

`systemctl --user restart brain.service perception.service` restarted both in one
command, and **perception then ran for twelve minutes writing nothing to the
store.** Its own first line said so:

```
2026-10-17 19:26:41,681 WARNING perception.tick: perception: no store socket at
                                /run/user/1000/hexapod/store.sock ([Errno ...
2026-10-17 19:26:46,546 WARNING perception.room: perception.room: wake
                                'arrival:anon:...' recorded to the ledger only
```

`deploy/brain.service:234` owns that directory with `RuntimeDirectory=hexapod`.
**There is no explicit `RuntimeDirectoryPreserve` line in either unit** — it is
systemd's default `no`, confirmed on the live unit (`systemctl --user show
brain.service` reports `RuntimeDirectoryPreserve=no`), so the brain's STOP
deletes `/run/user/1000/hexapod`. Perception started inside that window and
found no socket.

**AND THE TREE ALREADY RECORDS THIS MECHANISM, for a different file in the same
directory.** `deploy/perception.service:64-66` says it outright:
"`RuntimeDirectoryPreserve` defaults to `no`, so every brain STOP deleted them
-- and `PauseReader` reads an absent file as RUNNING, so SEV silently resumed on
every brain restart and left no row". That is the SEV pause file; 2026-10-09's
`gaze.json` was the second instance; **this is the third, and the first where
the casualty is the SOCKET every store write needs rather than a file.** The
note is eleven lines from the top of the very unit I restarted, and a reader
following it would have predicted the outage I then caused. It never retried: 1,619 `perception.tick` INFO lines in those twelve
minutes, 0 ledger rows, 0 state writes, `frame.jpg` and `faces.json` still being
written because those are file paths and not the socket. **A faculty that looks
perfectly healthy by every surface except the one that matters** — the same
shape as this task's own subject, caused by its own publish.

Restarting `perception.service` alone against a live socket fixed it in **8
seconds** (room row at 19:39:20.186Z, 1,022 ledger rows in the next minute, zero
socket warnings), which also proves the twelve minutes were not model warm-up:
the TensorRT load was already done.

**So the publish order is brain first, then perception once the socket exists,
and never both in one `systemctl restart`.** This is `RuntimeDirectoryPreserve=no`
biting one level up from the 2026-10-09 `gaze.json` instance — there a FILE the
owner's restart deleted, here the SOCKET every store write needs.

Three of my own instruments were blind while diagnosing it, each caught by one
check: a grep of `~/.local/state/hexapod/perception.log`, **a path that does not
exist** (the log is under `log/`), reporting 0 matches; an `awk` bound of
`"2026-10-17T19:26:41"` against a log whose lines read `2026-10-17 19:26:41,681`
with a SPACE, matching nothing; and an `ls | head -6` that cut `store.sock` out
of its own listing while I asked whether the socket was there. Every one printed
a confident nothing.

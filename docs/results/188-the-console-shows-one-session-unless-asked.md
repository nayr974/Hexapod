# Results 188: the console shows one session unless asked

Box: gx10-1. Brief: `docs/tasks/188-the-console-shows-one-session-unless-asked.md`.
**Serves `docs/architecture/personality.md` section 11**, the console's
per-faculty views. Worker: gx10-1, 2026-10-15.

**Audit rows moved in this push: row 11** (`the console's per-faculty views`,
section 11) gains 188's paragraph, and **row 4.3** (`loom, reverie`) is
corrected for 178's publish, which went live on the same restart. Both stay
LIVE. Row 4.3's note is rewritten rather than appended to, because its old
text named a cause (`loom.py:202` omits `expires_in_s`) that 178 removed; the
starvation is unchanged and its mechanism is not.

## 1. What landed, and when it reached the robot

188 landed at `3f718173`, pushed 19:37:46Z by the docs-only union route
(`push_gate.sh --push-docs-union 32e8f137`), live on the brain restart of
19:38:59.7Z.

Receipt gates188: tree `32e8f137`, HEAD `ce36567d`, 18:25:26Z to 19:25:55Z
(4,140 s), `sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
test-orders 0 test-clock 0`. 8,784 passed, 26 skipped, 2 deselected, 1
xfailed. dirty-lines 0 before and after; the box census read `foreign=0
matched=0` at every gate boundary; `nvrm-in-window 0` against 1,618 kernel
lines since boot by the same `--since` mechanism, which is the non-zero
control that tells a clean window from a blind one.

188's seven files, from `git show --stat 3f718173` (read 19:47Z):

| file | + |
|---|---|
| `brain/src/brain/console/api.py` | 94 |
| `brain/src/brain/console/mind_views.py` | 31 |
| `console/index.html` | 115 |
| `docs/contracts/console-api.md` | 10 |
| `tests/contract/test_console_api.py` | 349 |
| `tests/contract/test_console_mind_views.py` | 12 |
| `tests/contract/test_console_spa.py` | 102 |

659 insertions, 54 deletions.

## 2. The change, read in the source

`brain/src/brain/console/api.py`, re-read at 19:44Z:

* `:876` `SESSION_ALL = "all"`, `:877` `SESSION_CONVERSATION = "conversation"`.
* `:880` `_session_scope(params, default)`, whose `:887` is
  `if "session" not in params: return default` -- it branches on key
  **PRESENCE**. The pre-188 line was an optional filter
  (`if params.get("session"): where["session_id"] = params["session"]`), whose
  ABSENT key meant EVERY session. That is the whole fault: the default was
  "show everything" and the caller had to ask for less.
* `:889` `raw = str(params["session"] or "").strip()`; `:890-891` empty or
  `conversation` resolve to the default.
* `:895` `_session_where(scope)`, whose `:897-898` returns `{}` **only** for
  the exact literal `all`, else `{"session_id": scope}`.

The match is case-sensitive, so `ALL` falls through to `{"session_id": "ALL"}`
and matches nothing. That is fail-closed, which is the right direction for
this surface: a caller who mis-spells the escape hatch sees no rows rather
than every session's.

Call sites resolving against `api.session_id`: `:1167` `/runs`, `:1190`
`/turns`, `:1291` `/prompt`, `:1323` `/prompt/latest`, `:1336` the ring
health. `:1609` is the pre-existing `body.get("session") or api.session_id`
in `/speakers/{id}/relabel` and is not 188's.

### 2a. `api.session_id` resolves to a real session, never a literal

Set at `api.py:444` from the constructor's `session_id` (`:417`, code default
`"reachy"`), passed by `app.py:2683` (`session_id=cfg.session_id`) inside
`_mount_console` (`:2656`); `cfg.session_id` comes from `app.py:1427`
`get("BRAIN_SESSION_ID", "reachy")`. The live value was read from the running
child's environ, one name only: `BRAIN_SESSION_ID=reachy`.

`session_id='reachy'` holds 7,525 rows in `turns` and 11,418 in `runs`, so the
default scope is the conversation and not an empty set.

## 3. The session population the fix is cutting against

`turns` holds 9,119 rows, **36 distinct `session_id`**, **0 NULL
`session_id`**; `runs` also 36. The largest ten:

| session_id | rows in `turns` |
|---|---|
| `reachy` | 7,525 |
| `reachy-iv` | 330 |
| `bench19-speak` | 202 |
| `ceiling-8` | 164 |
| `ceiling-6` | 132 |
| `history-probe` | 120 |
| `ceiling-4` | 110 |
| `ceiling-2` | 108 |
| `fold-probe` | 60 |
| `busy-probe` | 36 |

Per-source census of the 4,692 `role='user'` rows, NULL bucket first:

```sql
SELECT source, COUNT(*) AS n, SUM(session_id='reachy') AS in_reachy,
       SUM(session_id IS NOT NULL AND session_id<>'reachy') AS other_session,
       SUM(session_id IS NULL) AS null_session, MIN(ts), MAX(ts)
FROM turns WHERE role='user' GROUP BY source ORDER BY source IS NOT NULL, n DESC;
```

| source | n | in `reachy` | other session | NULL session | ts span |
|---|---|---|---|---|---|
| NULL (unlabelled internal, brief 163) | 486 | 321 | 165 | 0 | 2026-09-06T23:34:29.669Z .. 2026-10-15T19:23:48.875Z |
| voice | 4039 | 3407 | 632 | 0 | 2026-09-06T07:14:33.227Z .. 2026-10-15T18:04:28.589Z |
| social | 140 | 140 | 0 | 0 | 2026-10-05T22:51:48.375Z .. 2026-10-15T18:34:45.740Z |
| overheard | 16 | 16 | 0 | 0 | 2026-09-13T02:34:39.255Z .. 2026-09-15T16:37:30.030Z |
| presence | 10 | 10 | 0 | 0 | 2026-10-14T15:52:36.972Z .. 2026-10-15T18:02:21.210Z |
| web | 1 | 1 | 0 | 0 | 2026-10-13T00:51:15.925Z |

`role='user'` rows in the current session: **3,895 of 4,692 = 83.01%**.

### 3a. A CORRECTION: the brief's "about one line in four not Ryan's" needed its predicate named

The brief carried the figure without a predicate, and three populations give
three answers:

| predicate | k of n | rate | one in |
|---|---|---|---|
| outside `reachy`, all rows | 1,594 of 9,119 | 17.48% | 5.7 |
| outside `reachy`, `role='user'` | 797 of 4,692 | 16.99% | 5.9 |
| `role='user'` not his by brief 163 (`source NOT IN ('voice','web')`) | 166 of 4,692 | 3.54% | 28 |
| combined: outside `reachy` **OR** not voice/web | 963 of 4,692 | 20.52% | 4.9 |

The last row is the one the brief's figure reproduces on. **The session axis
alone is nearer one in six**, and 188 cuts on the session axis only. The
figure was not wrong; it was a union read as one of its terms, and the
difference matters because it is the number anyone will quote for what this
fix removed from the view.

## 4. THE LIVE HALF CROSSES THE WIRE AND IS DROPPED IN THE BROWSER

**This is a limitation of 188, not a failure of it, and it is the finding that
matters most in this file.** 188 scoped the QUERY path in the brain and the
LIVE path **in the browser only**.

* `brain/src/brain/console/events.py:408` `store_tap`, re-read 19:48Z: on a
  `turns` write it runs `rows = store.query("turns", order="id desc",
  limit=1)` (`:420`) and `bus.publish("turn", rows[0])` (`:422`) -- **no
  `where`, no session filter, and the object published is the whole `turns`
  row**, which carries `session_id` and `text`.
* `events.py:401` `frame_tap` publishes `{"session": session_id, **frame}`.
  The field was already present and unused.
* **`git show --name-only 3f718173 | grep -c events.py` is 0.** 188 does not
  touch that file.
* `/events` (`api.py:2256`) takes no session parameter and hands the whole bus
  to `sse_stream` for any authorized client.
* The live-half fix lives at `console/index.html:1359-1392`: a
  transcript-level `scope` starting `null`, resolved one round trip in from
  `/api/turns`'s echoed `session`, HOLDING live events until it resolves, then
  `keeps(d)` testing `d.session_id || d.session`. Its own comment names
  `events.py:401`.

**Net: Ryan's symptom is fixed in both halves; the data still crosses the wire
on the live half.** Every connected console still receives, over SSE, the
newest `turns` row of every session, text included, and relies on client
JavaScript to drop it. A page that never calls `history()` never resolves a
scope, which the index.html comment handles by holding rather than drawing --
but the bytes were already delivered to that client before the hold.

This is a finding for a follow-up brief. **The orchestrator is routing it to
the planning session; no number is claimed for it here.**

### 4a. One unenforced edge: nothing validates `BRAIN_SESSION_ID`

`SESSION_ALL` and `SESSION_CONVERSATION` appear only inside `api.py` (7 hits,
zero elsewhere under `brain/src/brain/`), and no test in
`tests/contract/test_console_api.py` pins `cfg.session_id != "all"`.

If `BRAIN_SESSION_ID` were ever set to `all`, `_session_scope` returns `"all"`
by default and `_session_where` returns `{}`: every console read silently back
to all 36 sessions, with no error anywhere. **Fail-open, in the one place 188
made fail-closed everywhere else.** Latent today -- the live value is `reachy`
-- and recorded rather than fixed because the fix is a line in the
constructor and belongs with whoever owns the follow-up.

### 4b. A gap in the push gate, found by this push

`tools/push_gate.sh:63`'s `CODE_SUBTREES` is
`(brain mind perception body tests tools deploy prompts Makefile pyproject.toml uv.lock)`
-- **`console/` is not in it**. The `--push-docs-union` route asserts every
code subtree byte-identical to the receipted tree, and on this push it
compared eleven subtrees while not comparing the directory holding 115 lines
of 188's own change.

It is defence-in-depth missing rather than an open hole. `union_check.py:65`'s
`DOCS_PREFIXES = ("bench/", "docs/")` plus `DOCS_FILES = ("CLAUDE.md",)` plus
a top-level `.md` means a `console/` path on the INCOMING side is classified
as code and exits 3. So the route would have refused a `console/` arrival; it
simply would not have noticed a `console/` DIVERGENCE between the live tree
and the receipted one. Both halves are needed, and one of them did not cover
the path this task lives in.

## 5. The restart's step line

Span **`1582c84c..3f718173`** -- the PREVIOUS RESTART's tree to this one, not
this push's -- 16 commits, 15 code paths. The previous brain child ran from
15:39:42Z on `1582c84c`.

Live from this restart:

* **188**: `console/api.py`, `console/mind_views.py`, `console/index.html`.
* **178**: `mind/loom.py`, `mind/residents.py`, `mind/reverie.py`,
  `brain/src/brain/row_keys.py`.

### 5a. A correction against my own first step line

The first step line named `brain/src/brain/row_keys.py` as one of 188's paths.
`git log --oneline 1582c84c..HEAD -- brain/src/brain/row_keys.py` returns
`80275045 task 178`, and the file is absent from 188's stat. It is 178's
`REFLECTIVE_EXPIRED` declaration.

**The span was read correctly and ATTRIBUTED wrongly.** A path in the span is
not a path in the commit you are naming, and the publish-step rule that
produced the span says nothing about which commit inside it owns a file; that
is a second `git log` per path, not an inference.

### 5b. Not live

`perception/src/perception/row_keys.py` is 178's mirror declaration, two
constants; perception has no reflective writer and its unit still runs from
2026-10-14T16:56:16Z, so that half is in the tree and not in a process. Also
in the span and not imported by the brain: `tools/four_gates.sh`,
`tools/job_grid.py` (187), six test files.

`.pth` sha256 prefixes unchanged across the pull: `ecf7a632328ca39b` body,
`74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7`
perception.

### 5c. The gate, the grid and the boot

Quiet gate: all five clauses OPEN at 19:38:59.044Z. Clause 5 courtesy WAIVED
(0 s, the default), his quiet **5,670.46 s**, HIS last turn
2026-10-15T18:04:28.589Z. Clause 2 serve line 19:34:54.889Z, 0 engine-side
ERROR runs since. Clause 3 Tier A `http://127.0.0.1:18300/v1/models` -> 200.
Clause 4 STT and TTS -> 401, which is up and authenticating.

Job grid: **CLEAR**, exit 0, window 19:38:59Z to 19:56:59Z. Next model fire
`briefing_fetch` 22:17:00Z, in flight to 22:25:00Z, outside the window. This
is a true CLEAR under 187's fix (`prev_fire` yields an in-flight span), not
the pre-187 blind one.

Boot: `brain_started` 19:39:03.279Z (`source='gateway'`, ledger id 1794174),
`history_reseed` 19:39:03.628Z, **lag 0.349 s**, inside the 5 s clause; the
prior three boots were 0.327 / 0.504 / 0.259 s. No swallow rows in this boot;
the previous boot carried 80 `swallowed_exception` rows across its whole
four-hour life and **0 in its first 90 s**, so a zero here is the normal shape
of a first minute and not evidence by itself.

First minute of the new child (19:39:02 to 19:40:02Z): 251 lines, **0 ERROR, 3
WARNING**, against all-time controls of 8 ERROR and 103 WARNING in a
102,192-line file. The three warnings are **the same three by logger as the
previous boot's first minute** -- 2 `brain.body.gaze_relay`, 1
`brain.mind_loop` -- so nothing new arrived with this publish.

### 5d. The first unit of real work

0 ERROR is not evidence the thing WORKS, so the step line reads the first unit
of real work: four `model_gateway` tier-a calls, zero errors.

| ts | warm pass | state | TTFT ms | total ms | prompt | cached | uncached |
|---|---|---|---|---|---|---|---|
| 19:39:06.585Z | 1/3 | growing | 2666.215 | 2946.714 | 17617 | 12800 | 4817 |
| 19:39:07.115Z | 2/3 | growing | 222.900 | 500.431 | 17617 | 17600 | 17 |
| 19:39:07.647Z | 3/3 | stable | 197.906 | 511.851 | 17617 | 17600 | 17 |
| 19:41:09.056Z | 1/2 periodic | single_pass | 204.144 | 547.433 | 17617 | 17600 | 17 |

The first call is the cold trunk and the next three are the cache at 17,600 of
17,617; the periodic pass two minutes later holds it.

## 6. Two blind instruments of my own, both caught by controls

This is the honest shape of the night's measurement and it belongs in the
record.

**1. A right-looking query plan over a source that does not exist.** The first
boot-row query used `source='brain'` and returned a clean zero with a CORRECT
plan (`SEARCH ledger USING INDEX ledger_source_event_id`). There is no
`source='brain'` in the ledger at all. The source census over 1,794,357 rows
lists `gateway, perception, model_gateway, social, scheduler, predict,
console, route, appraiser, mood, memory, preoccupation, integration, intent,
becoming, loom, reverie, belief, people, replay, rituals, episodic, soma`, and
`brain_started` lives under `gateway` (152 rows all-time). A plan that names
an index reads as a competent query; it says nothing about whether the
predicate's value is in the column.

**2. Every field `None` from double-encoding, not absence.** The first
`model_gateway` read came back with every field `None`. `json_type(json)` is
`text` on 4 of 4 rows since the restart, the known double-encoding; unwrapping
with `json_extract(json,'$')` gave the 27-key row.

Both are the convincing-zero family, and in both cases the thing that broke
them was a control -- a non-zero count by the same mechanism. Neither would
have been caught by re-reading the query.

## 7. The audit rows

**Row 11** (section 11, the console's per-faculty views) keeps its 184 text and
gains 188's paragraph: the conversation view showed every session because the
turns endpoint's session filter was optional, `_session_scope`/`_session_where`
now branch on key presence, 83.01% of `role='user'` rows are the current
session's, and **the live path is scoped in the browser only**. Status stays
LIVE.

**Row 4.3** (section 4.3, loom and reverie) is rewritten for 178's publish on
the same restart: new arms now carry a shelf life, the faculties are still
starved by held arms the code fix cannot reach, and the repair is brief 190.
Status stays LIVE. The publish read that row rests on is
`docs/results/178-the-starved-faculties-arms-that-never-expire.md` section 8,
written in this same push.

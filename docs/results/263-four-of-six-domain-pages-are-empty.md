# 263: four of six domain pages are empty on the robot; why, per domain

Box: gx10-1 (the store). Brief: `docs/tasks/263-four-of-six-domain-pages-are-empty.md`.
Serves `docs/architecture/personality.md` section 4 (also 5.3, 6.3, 4.3).
A read brief: no restart, store read-only, every query a `SELECT`, no turn to
the robot's live session. Worked 2026-10-24T00:26Z-00:40Z.

**Trees.** Built from `origin/main` `f1e23191` (tree `ff16bfd9`), branch `b263`
in `/home/ryan/b263/wt`. The brief names tree `8cf79de9` for step 1's
citations. **Every source file this file cites is BYTE-IDENTICAL at `8cf79de9`
and at `f1e23191`**, so every line number below holds at both trees:

```
for f in mind/src/mind/{belief,intentions,becoming,residents,reverie,loom}.py \
         brain/src/brain/console/domain_views.py \
         brain/src/brain/mind_loop/reflective.py; do
  [ "$(git rev-parse 8cf79de9:$f)" = "$(git rev-parse f1e23191:$f)" ] && echo "SAME $f"
done
SAME  (all 8)
```

The live tree is `e355b5a4` (tree `b6ec88f4`), clean, and all eight files are
byte-identical to `f1e23191` there too. The running brain child (pid 777947,
`comm=brain`) started **2026-10-23 23:48:16Z**, three seconds after
`domain_views.py` was written at 23:48:13.545Z, **so the process is on 262's
published code** -- the figures below are about the code that is running.

---

## 1. The four verdicts

Each verdict is one of the brief's four, with the row it would change. **The
menu is not a bijection and I did not force one**: three of the four domains
carry a second true statement, named under its verdict. The discriminator I
used between the two "the route looks in the wrong place" options is stated in
section 1.1, because without it reverie and intentions could each be filed
either way.

**BELIEF -- A FACULTY THAT NEVER FIRES.** The container is RIGHT
(`conjectures`, written at `belief.py:155` and `:229`, defaulted at `:115`,
read at `domain_views.py:90` -- both trees). It is `{}` because the only thing
that creates a cell, `tally` (`belief.py:124`), has **never executed once in
46 days of store**: `mind.belief` carries no `last_tally_at` key at all, and
`tally` sets it unconditionally at `:157` before its own `write_state` at
`:158`. Corroborated three ways -- 0 `reflective_pass` rows of 44 `belief`
ledger rows all-time; `/health.mind.reflective.outcomes.belief` =
`{"knob off": 2}`; `enabled.belief` = `false`. Row it would change:
**4.3 "counterfactual replay, the hypothesis ledger"**, which already says
"never once run ... 0 conjectures" -- **this reading CONFIRMS that row rather
than moving it** (see section 6).
*Second true statement:* the nightly half DOES fire -- 44 of 44 nights, last
2026-10-23T08:45:03.560Z, `cells: 0`, `graduated: []`.

**OPINIONS -- A FACULTY THAT FIRES AND PRODUCES NOTHING.** Container RIGHT
(`opinions`, written at `becoming.py:1471`, read at `domain_views.py:68`). The
`opinions` nightly ran in the last window (`done`, 408.6 ms) and has run **44
of 44 nights with `active: 0` every single night** -- it dedups, ages out and
promotes, and **nothing in it ever creates an opinion**. The only writer of the
container, `opinion_add` (`becoming.py:1432`), **has no caller outside
`tests/`**: the only non-test references in the tree are its own `def` and its
`__all__` entry at `becoming.py:1627`. Row it would change: **5.3**.

**INTENTIONS -- A FACULTY THAT WRITES WHERE THE ROUTE DOES NOT READ.**
Container RIGHT (`intentions`, `intentions.py:155`, `:214`, `:309`; read at
`domain_views.py:70`) but **the state key has never existed**: `mind.intentions`
is absent from `state` all-time, and **0 of 2,877,167 ledger rows carry source
`intentions`** (the source is declared in the table's own CHECK constraint, so
that zero is a real zero and not an unspellable name). The rows that exist are
**10 intention records in `mind.route_intents_durable` under container
`intents`** -- 4,227 B, **writer `mind.intentions`** (written by
`intentions.py:614`/`:655` to `DURABLE_STATE`, `intentions.py:82` ->
`route.py:55`), last 2026-10-23T08:45:56.213Z -- which **no domain route reads**:
`mind.route_intents_durable` is not a key in `MIND_DOMAINS`. Row it would
change: **6.3**.
*Second true statement:* the OTHER intent faculty, `self_intentions`
(`nightly_mint`, `intentions.py:507`), also fires every night and produces
nothing into the route's container, declaring its own reason --
`minted: null, gap: "no lived-capture engine in this slice (rules s15):
nothing to mint from"` (`intentions.py:520-524`, `lived_plans` at `:446`
returns `[]` by construction).

**REVERIE -- ROWS EXIST BUT THE ROUTE READS THE WRONG CONTAINER.** `mind.reverie`
EXISTS -- 130 B, writer `mind.reverie`, 2026-10-23T08:45:01.653Z -- and its
**only top-level key is `last_nightly`** (an object), written every nightly by
`loom.nightly_for`'s `write_state(store, f"mind.{spec.name}", ...)`
(`loom.py:388`). The route reads container **`items`** (`domain_views.py:82`).
Nothing writes `items` on that row, ever. The faculty is fully LIVE and its
rows are real: **36 `curiosity.reverie-<id>` state rows**, armed through
`residents.arm_curiosity` (`residents.py:471`, the key; `:474`, the sentence
under **`question`**) from `loom.py:238`, with **36 `reflective_pass` ledger
rows, newest 2026-10-24T00:25:13.775Z** -- eight minutes before this was
written. Row it would change: **4.3 "loom, reverie"**.
*And the third part, which no single verdict carries:* **the route's own
correct diagnosis is computed and then overwritten** -- see section 5.

### 1.1 The discriminator between the two "wrong place" verdicts

Both reverie and intentions could be read either way, so I fixed the rule
before applying it and record it here:

* **"wrong container"** is for a domain where **the ROW the route reads exists
  and was written by the faculty's own writer**, and only the container NAME is
  wrong. That is reverie exactly: `mind.reverie`, 130 B, writer `mind.reverie`,
  stamped at the 08:45Z nightly, container `last_nightly` vs the route's `items`.
* **"writes where the route does not read"** is for a domain where **the row the
  route reads does not exist at all** and the rows live under a **different
  KEY**. That is intentions exactly: `mind.intentions` absent, rows at
  `mind.route_intents_durable`.

Under any other split the four verdicts would still be the same four facts; the
labels would move. The facts are in sections 3 and 4 and do not depend on the
labels.

### 1.2 gx10-2's advice was checked per domain, not accepted

The coordinator relayed gx10-2's advice that **the container is right for all
four empty domains**, so an empty page could only mean "no rows". I verified it
per domain at tree `8cf79de9` rather than taking the relay: **it is true for
three and FALSE for reverie.** Had it been accepted, the "wrong container"
branch would have been ruled out and reverie's verdict would have been wrong.
The three it was right about are verified by name in section 3.

---

## 2. The writer / table / key / container table

Line numbers hold at tree `8cf79de9` AND `f1e23191` (proved above). Citations
are given as "the assignment in `<function>`" with the number beside it, because
a span that moves them is pending (section 8).

| domain | sentence field, at its writer | writes table.key | writes container | route reads key | route reads container | match? |
|---|---|---|---|---|---|---|
| belief | `verdict` -- the assignment in `review`, `belief.py:225` (`verdict_text(bucket, event, s)`) | `state.mind.belief` (`STATE`, `belief.py:46`) | `conjectures` -- the assignments in `tally` `:155` and `review` `:229`, defaulted in `load` `:115` | `mind.belief` (`domain_views.py:90`) | `conjectures` (`:90`) | **YES** -- container right, container empty |
| opinions | `summary` -- the `row.update(...)` in `opinion_add`, `becoming.py:1463` | `state.mind.opinions` (`OPINIONS_STATE`, `becoming.py:1311`) | `opinions` -- the assignment in `opinion_add` `:1471`, re-written by `nightly_opinions` `:1534` | `mind.opinions` (`domain_views.py:68`) | `opinions` (`:68`) | **YES** -- container right, container empty |
| intentions | `do` -- the dict literal in `new_intention`, `intentions.py:186` (`truncate(do, DO_CHARS)`) | `state.mind.intentions` (`STATE`, `intentions.py:80`) via `save` `:165` | `intentions` -- the assignments in `add` `:214` and `sweep` `:309`, declared in `empty_state` `:155` | `mind.intentions` (`domain_views.py:70`) | `intentions` (`:70`) | container right, **KEY NEVER WRITTEN** |
| intentions (what actually holds rows) | `text` (and `intent`) on the row | `state.mind.route_intents_durable` (`DURABLE_STATE`, `intentions.py:82` -> `route.py:55`) via `:614`/`:655` | `intents` | -- not in `MIND_DOMAINS` -- | -- | **NO ROUTE READS IT** |
| reverie (the row) | -- none; the row is a summary -- | `state.mind.reverie` via `loom.nightly_for` `loom.py:388` | `last_nightly` only | `mind.reverie` (`domain_views.py:82`) | `items` (`:82`) | **NO -- container mismatch** |
| reverie (the rows) | `question` -- the payload literal in `arm_curiosity`, `residents.py:474` | `state.curiosity.reverie-<arm_id>` (`residents.py:471`, `CURIOSITY_PREFIX` `:313`), from `loom.py:238` | the row itself | -- not scanned by the domain route -- | -- | **NO ROUTE READS IT** |

**A clarification on the brief's step-1 citation list.** The brief names four
writers -- `belief.py:225`, `becoming.py:1463`, `intentions.py:186`,
`residents.py:474` -- for four domains. Read in order against the domain list
(belief, opinions, intentions, reverie) that pairs `becoming.py:1463` with
opinions and `residents.py:474` with reverie, and **both pairings are correct**,
which I confirmed at `8cf79de9` rather than assuming: `becoming.py:1463` is
inside `opinion_add` (the opinions writer, not reverie's), and `residents.py:474`
is inside `arm_curiosity` -- **reverie's row writer, reached from `loom.py:238`,
not a writer of `mind.reverie` itself**. That last distinction is precisely
reverie's verdict, so the citation is right and it is right about the arms
rather than about the domain's own state row.

---

## 3. The containers verified by name at tree `8cf79de9`

Three of the four were relayed to me as already confirmed by gx10-2. I
re-derived them from source at the brief's tree anyway (a peer's correction is
not evidence):

```
git show 8cf79de9:mind/src/mind/belief.py | grep -n 'state\["conjectures"\]'
155:    state["conjectures"] = conjectures          # in tally
229:    state["conjectures"] = conjectures          # in review
  (plus 115: state.setdefault("conjectures", {}) in load)

git show 8cf79de9:mind/src/mind/intentions.py | grep -n 'state\["intentions"\]\|"intentions": \[\]'
155:    return {"intentions": []}                   # in empty_state
214:    state["intentions"] = cap(rows)             # in add
309:        state["intentions"] = cap(...)          # in sweep

git show 8cf79de9:mind/src/mind/becoming.py | grep -n 'state\["opinions"\]\|OPINIONS_STATE ='
1311:OPINIONS_STATE = "mind.opinions"
1471:    state["opinions"] = rows                    # in opinion_add
```

All three spell the container exactly as `MIND_DOMAINS` reads it
(`domain_views.py:90`, `:70`, `:68`). **For those three an empty page does mean
the container was empty.** Reverie is the exception, measured in section 4.

---

## 4. The queries, each beside its result

Read-only throughout: `sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' "..."`.
One consolidated census at **2026-10-24T00:33:25Z**, so the figures are
mutually consistent; where an earlier reading differs it is because the store
is LIVE and reverie armed during the work (36 arms at 00:33Z, 35 at 00:18Z --
the faculty is firing as this is written).

### 4.1 The state rows (all-time; `state` keeps one version, so these are today)

```
SELECT key, writer, updated_at, length(json) FROM state WHERE key IN
 ('mind.belief','mind.opinions','mind.intentions','mind.reverie','mind.route_intents_durable')
 ORDER BY key;

key                        |writer        |updated_at              |length(json)
mind.belief                |mind.belief   |2026-10-23T08:45:03.560Z|163
mind.opinions              |mind.becoming |2026-10-23T08:45:00.360Z|32
mind.reverie               |mind.reverie  |2026-10-23T08:45:01.653Z|130
mind.route_intents_durable |mind.intentions|2026-10-23T08:45:56.213Z|4227
```

**`mind.intentions` IS ABSENT** -- four keys asked for, four returned, and the
missing one is the route's. That is an absence, not a zero.

### 4.2 The key list with each member's TYPE (the first move on the surface)

`json_type(j.value)` errors on string members, so the type comes from
`json_each(...).type`:

```
SELECT j.key, j.type, length(j.value) FROM state s, json_each(s.json) j WHERE s.key='mind.belief';
conjectures|object|2          <- "{}"
marginals|object|2            <- "{}"
last_decay_date|text|10
last_nightly|object|69
      -- AND NO `last_tally_at`. `tally` sets it at belief.py:157 unconditionally.

SELECT j.key, j.type, length(j.value) FROM state s, json_each(s.json) j WHERE s.key='mind.opinions';
opinions|object|2             <- "{}"
archived|array|2              <- "[]"

SELECT j.key, j.type, length(j.value) FROM state s, json_each(s.json) j WHERE s.key='mind.reverie';
last_nightly|object|101       <- THE ONLY KEY. The route reads `items`.

SELECT j.key, j.type, length(j.value) FROM state s, json_each(s.json) j WHERE s.key='mind.route_intents_durable';
intents|array|4015            <- the rows nothing routes to
```

The `last_nightly` bodies, which are the faculties' own self-reports:

```
SELECT j1.value FROM state s, json_each(s.json) j1
 WHERE s.key='mind.belief' AND j1.key='last_nightly';
{"date":"2026-10-22","decayed":"2026-10-22","cells":0,"graduated":[]}

SELECT j1.value FROM state s, json_each(s.json) j1
 WHERE s.key='mind.reverie' AND j1.key='last_nightly';
{"date":"2026-10-22","faculty":"reverie","live_arms":3,"expired_arms":0,"cap":3,"arm_ttl_s":172800.0}
```

### 4.3 The ledger: pass, nightly and their newest stamps, with the all-time control

```
SELECT source, json_extract(json,'$.event') AS ev, COUNT(*) AS n, MAX(ts) AS newest
  FROM ledger WHERE source IN ('belief','reverie','intentions')
    OR (source='becoming' AND json_extract(json,'$.event')='opinions')
  GROUP BY source, ev ORDER BY source, n DESC;

source  |ev                |n |newest
becoming|opinions          |44|2026-10-23T08:45:00.360Z
belief  |reflective_nightly|44|2026-10-23T08:45:03.560Z
reverie |reflective_nightly|44|2026-10-23T08:45:01.653Z
reverie |reflective_pass   |36|2026-10-24T00:25:13.775Z
```

**`belief` has 0 `reflective_pass` rows of 44, and `intentions` returns no row
at all.** Its all-time control, in the same call, because an absent group is
not a zero:

```
SELECT COUNT(*) AS intentions_rows_alltime, (SELECT COUNT(*) FROM ledger) AS ledger_total
  FROM ledger WHERE source='intentions';
intentions_rows_alltime|ledger_total
0                      |2877167
```

`intentions` is one of the 26 names the `ledger.source` CHECK constraint
permits (`sqlite_master`), so **0 is a measurement and not a mis-spelled
source**. Note `intentions.py` has TWO ledger sources and this is the right one
to have censused: `reconcile_durable` writes its rows under source `intent`, by
its own docstring (`intentions.py:590`: "its ledger rows carry
`source = \"intent\"`, not this module's own source"), and `nightly_mint`
appends to `LEDGER_SOURCE` = `intentions` (`:559`) **only on a successful
mint**, which is why 44 nights of firing left no row.

The opinions nightly's own reason buckets, all 44 nights, with the type control
beside the value because a 0 from a JSON accessor needs one:

```
SELECT json_extract(json,'$.active') AS active, COUNT(*) AS nights, MIN(ts), MAX(ts)
  FROM ledger WHERE source='becoming' AND json_extract(json,'$.event')='opinions'
  GROUP BY active;
active|nights|MIN(ts)                 |MAX(ts)
0     |44    |2026-09-07T05:05:36.088Z|2026-10-23T08:45:00.360Z

SELECT typeof(json_extract(json,'$.active')) AS t, COUNT(*) FROM ledger
  WHERE source='becoming' AND json_extract(json,'$.event')='opinions' GROUP BY t;
t      |COUNT(*)
integer|44
```

**44 of 44 nights, `active: 0`, every one a real integer zero.** No NULL bucket.

Reverie's pass rows, censused by payload KEY (not by `$.event` alone), which is
how the "every pass armed one" claim is made:

```
SELECT j.key, j.type, COUNT(*) FROM ledger l, json_each(l.json) j
  WHERE l.source='reverie' AND json_extract(l.json,'$.event')='reflective_pass'
  GROUP BY j.key, j.type ORDER BY 3 DESC;
arm_id|text|36        armed|text|36      beat_ids|array|36    realization|text|36
watch_terms|array|36  why|text|36        faculty|text|36      family|text|36
at|text|36            event|text|36      ts|real|36           expired|integer|15
```

`arm_id` and `armed` are on **36 of 36** rows and there is **no `skipped` key on
any of them**. Read that as a CAVEAT and not a clean bill: `loom._tick` returns
`{"skipped": ...}` at `loom.py:355`/`:357` **before** the `append_ledger` at
`:268-271`, so a reverie pass that declines writes NO ledger row. 36 is
therefore the count of passes that ARMED, not the count of fires, and the fire
denominator lives only in `/health` (section 7).

### 4.4 Reverie's rows, which exist

```
SELECT COUNT(*) AS reverie_arms FROM state WHERE key LIKE 'curiosity.reverie-%';
36
SELECT COUNT(*) AS curiosity_rows FROM state WHERE key LIKE 'curiosity.%';
352
SELECT key, writer FROM state WHERE key LIKE 'curiosity.reverie-%' ORDER BY updated_at DESC LIMIT 1;
curiosity.reverie-1a16aabe1ba|mind.residents
```

**36 arms, written by `mind.residents`, 36 `reflective_pass` rows: the faculty
writes and the page shows none of it.** I deliberately do NOT quote these rows'
`updated_at` as "when the arm was written": `decay_curiosities` rewrites
`updated_at` on every arm every 300 s (the lesson of 190), so that column is the
decay tick's stamp. The arming stamp is the pass ledger's `newest` above.

### 4.5 The 10 intention rows nothing routes to

```
SELECT COUNT(*) AS n_intents FROM state s, json_each(s.json,'$.intents') j
  WHERE s.key='mind.route_intents_durable';
10

SELECT j2.key, j2.type, COUNT(*) FROM state s, json_each(s.json,'$.intents') j,
  json_each(j.value) j2 WHERE s.key='mind.route_intents_durable'
  GROUP BY j2.key, j2.type ORDER BY j2.key;
date|text|10   due|true|10   id|text|10   intent|text|10   resolved_on|text|10
speaker|text|10  status|text|10  text|text|10  ts|real|10  when_hint|text|10

SELECT json_extract(j.value,'$.status') AS status, json_extract(j.value,'$.due') AS due,
  COUNT(*) AS n, MIN(json_extract(j.value,'$.date')) AS oldest,
  MAX(json_extract(j.value,'$.date')) AS newest
  FROM state s, json_each(s.json,'$.intents') j
  WHERE s.key='mind.route_intents_durable' GROUP BY status, due;
status |due|n |oldest    |newest
expired|1  |10|2026-09-15|2026-09-15

SELECT typeof(json_extract(j.value,'$.text')) AS text_type, COUNT(*),
  MIN(length(json_extract(j.value,'$.text'))) AS min_chars,
  MAX(length(json_extract(j.value,'$.text'))) AS max_chars
  FROM state s, json_each(s.json,'$.intents') j
  WHERE s.key='mind.route_intents_durable' GROUP BY text_type;
text_type|COUNT(*)|min_chars|max_chars
text     |10      |125      |200
```

**All 10 are `expired`, all dated 2026-09-15, all text-bearing (125-200
chars).** They are the last-10 non-open HISTORY block that `reconcile_durable`
keeps (`DURABLE_HISTORY_KEEP = 10`, `intentions.py:109`; the `not open_rows`
branch at `:611-617` returns `why: "nothing open"`). So pointing a route at
them would show ten expired intentions from five weeks ago, not live ones --
which matters for step 5 and is why section 6's 6.3 row says so.

### 4.6 The scheduler-job half of step 2, answered against the DECLARED table

The brief asks whether each faculty's scheduler job or trigger has ever fired,
"`jobs.yaml`'s name against the ledger". **The answer is that none of the four
is in `jobs.yaml` at all**, and the grid comes from the declared table rather
than from enumerating the store:

```
grep -n "name:" brain/src/brain/scheduler/jobs.yaml
88:  - name: boundary_0400
106:  - name: prefix_rewarm
```

**Two declared jobs, neither of them a mind faculty.** The four are declared in
two other tables, both in source:

* the nightly window's registry -- `mind/src/mind/faculties.py`:
  `ENGINE_MODULES` (`:49-71`) and `ORDER` (`:76-`), which gives
  **opinions 10, intentions 54, self_intentions 60, reverie 84, belief 90**;
  each engine's own `register_faculties()` builds the `Faculty` row
  (`intentions.py:675-678`, `belief.py:332-336`, `reverie.py:116`).
* the reflective loop's phase table -- `reflective.py:370` (`PHASES`), which is
  where `belief`'s pass lives (refractory 900 s, offset 600 s) and reverie's
  (1500 s / 300 s).

Firing is then read off the live window table in section 7, not off the
`jobs` store keys (713 of 746 of which are dated one-shots).

---

## 5. The route's own correct diagnosis is computed, then overwritten

`mind_domain` already knows reverie's shape and says so -- and the sentence is
destroyed one branch later. Two writes to the SAME `absent` key, both at tree
`8cf79de9` and `f1e23191`:

* `domain_views.py:227-228`, the SPECIFIC line, guarded by `if spec.get("needs"):` --
  `absent[f"{name}.items"] = f"not served yet: needs {spec['needs']}"`. For
  reverie that `needs` text (`:83-86`) states that `mind.reverie` carries
  `last_nightly` rather than an items list and **names `curiosity.reverie-%` as
  the scan that would serve it**. That is this brief's answer, sitting in the code.
* `domain_views.py:244-246`, the GENERIC line --
  `absent[f"{name}.{spec['items']}"] = f"state {spec['key']} carries no \`{spec['items']}\` list or dict"`.
  Later in source, so **it wins**.

Only two domains declare a `needs` -- `curiosity` (`:61`) and `reverie` (`:83`)
-- and **both spell their container `items`** (`:59`, `:82`), so
`f"{name}.items"` and `f"{name}.{spec['items']}"` are the same key for exactly
the two domains the feature was written for. The specific sentence has never
reached a response since task 112 C.6 added it, whose stated purpose
(`:225-226`) was "a domain that needs a capability this route does not have
says so, instead of reporting an empty list as a measurement".

**Measured, not argued.** I drove the REAL `mind_domain` -- imported from the
worktree, no DB handle -- against a stub store returning the rows read
read-only above (`/tmp/claude-1000/.../scratchpad/b263/drive.py`, marker
`AGENT=b263`):

```
belief:        n=0 absent={}
curiosity:     n=0 absent={"curiosity.items": "state mind.curiosity carries no `items` list or dict"}
intentions:    n=0 absent={"intentions": "state mind.intentions has no row yet"}
opinions:      n=0 absent={}
preoccupation: n=1 absent={}
   item chars: [0]  fields[0]={"beat_ids":"list","born":"float","concern":"str",
                               "last":"float","strength":"float"}
reverie:       n=0 absent={"reverie.items": "state mind.reverie carries no `items` list or dict"}
```

The generic sentence is what comes out for reverie: **the clobber is confirmed
empirically and not only by reading the source.** This also reproduces the
coordinator's console reading exactly -- preoccupation `n=1` with `chars: 0` --
and shows the page is already **naming the unread field to the reader**:
`fields` carries `concern: str`.

**AND NOTE THE TWO SILENT ONES.** `belief` and `opinions` return `n=0` with
`absent={}` -- **no note at all**. `absent[name]` is only set when the whole row
is missing (`:220-221`), and an empty `{}` container passes the
`isinstance(raw, dict)` branch at `:237-238`, becomes `[]`, satisfies
`isinstance(raw, list)` at `:239`, and so never reaches the `elif body:`
explanation at `:244`. **The route cannot distinguish "the container is empty"
from "there is nothing to say", and for two of the four domains it says
nothing.** That is a third shape beside the clobber, and it is the reason the
console looks identically blank for a faculty that never fired (belief) and one
that fires nightly (opinions).

**A latent fault, relayed from the coordinator and verified here.** `:228`
HARDCODES `.items` while `:246` DERIVES the key from `spec['items']`. The
collision is therefore guaranteed only while a needs-declaring domain spells its
container `items`. If one ever declared `needs` with a different container name,
`:228` would write an `absent` key matching no container and the specific line
would SURVIVE as an orphan nobody joins to anything -- the mirror fault, a
narrowing whose complement goes unwritten. Both branches should derive the key
from one expression. **Reported, not fixed** (this is a read brief, and gx10-2
is changing the ordering in its own span).

---

## 6. The rows, moved

**Rows moved in this push: `personality.md` 4.3 (loom, reverie), 5.3, 6.3** --
annotated in place, each with the date and the box, per the audit's own rule.
Section 14's `Dated` line is re-dated 2026-10-24 in the same push, because
`tools/record_check.py:254-300` reds a results file that says a row moved and
carries a landing date later than the audit's own date.

* **4.3 "loom, reverie"** -- kept LIVE (it is: 36 passes, 36 arms, newest pass
  2026-10-24T00:25:13.775Z). What is added is that **none of it reaches the
  console**: the route reads `items` on `mind.reverie`, whose only key is
  `last_nightly`, and the route's own `needs` sentence naming the fix is
  clobbered.
* **5.3 "taste store; opinions nightly"** -- kept LIVE (the nightly runs). What
  is added is the figure that makes LIVE readable: **44 of 44 nights `active:
  0`**, because `opinion_add` has no caller outside `tests/`. The faculty is
  live and the store has never held an opinion.
* **6.3 "intentions"** -- kept BUILT-OFF, and the row's existing clause ("the
  scanner and firing have no caller") is CONFIRMED and sharpened:
  `mind.intentions` has never existed, 0 of 2,877,167 ledger rows, and the 10
  rows that do exist are expired durable intents under another key.

**BELIEF'S ROW: THE BRIEF SAYS "Belief has no row of its own" AND THAT IS NOT
WHAT I FOUND.** Belief has a row -- **4.3 "counterfactual replay, the hypothesis
ledger"** (`personality.md:813`) -- which already reads "**never once run**: 0
`reflective_pass` rows all-time, 0 priors, 0 conjectures. The knobs are ABSENT
from the brain's environ, not set off". **Every clause of that is still true
tonight**, re-measured independently (section 4.2, 4.3, 7). So I did not move it
and I did not invent a second belief row.

**PROPOSED for the planning session to add, NOT added here** (the brief reserves
this to planning), a belief-specific row that separates the two halves the joint
row merges:

```
| 4.3 | belief (the hypothesis ledger), split from counterfactual replay | BUILT-OFF |
263, gx10-1, 2026-10-24: the two halves fire differently and the joint row cannot
say so. The NIGHTLY half is LIVE and has run 44 of 44 nights (last
2026-10-23T08:45:03.560Z, `cells: 0`, `graduated: []`) -- it is the 0.98 decay and
creates nothing. The PASS half has never executed once in 46 days: `mind.belief`
carries no `last_tally_at` although `tally` sets it unconditionally
(`belief.py:157`), 0 of 44 `belief` ledger rows are `reflective_pass`, and the
live reason bucket is `/health.mind.reflective.outcomes.belief = {"knob off": 2}`.
`BRAIN_MIND_BELIEF` is UNSET in the running child (pid 777947), so the value is
the code default `ENABLED_DEFAULT = False` (`belief.py:59`); the decision behind
that default is the inherited RRRobot `iv_hypothesis_ledger` (False), recorded at
`belief.py:52-56` and `docs/rules/mind-faculties.md:394`. SWITCHING IT ON WOULD
STILL SHOW AN EMPTY PAGE for a long time and possibly for ever:
`mind-faculties.md:450` records "under these constants nothing graduates on
realistic behavior (best in-gate edge ~0.068 vs the 0.25 bar)", and `:682` calls
graduation "measured inert". Nothing was switched. |
```

---

## 7. Knob and caller state, from the RUNNING child

The child holding the store is pid **777947**, `comm=brain`, the single child of
`brain.service`'s MainPID 777940 (`pgrep -P`; the `uv run` wrapper is the
parent, not it). Each name read ONE at a time from `/proc/777947/environ`,
**name and set/unset only, never a value**:

| knob | in the running child | polarity of the parser | effective value | gates |
|---|---|---|---|---|
| `BRAIN_MIND_BELIEF` | **UNSET** | ALLOWLIST: unset or `""` returns the default; otherwise true only for `1/true/yes/on` (`reflective.py:172-176`) | **False** (`belief.py:59`) | `ReflectiveConfig.belief` `reflective.py:143`, read at `:783` |
| `BRAIN_MIND_REVERIE` | **UNSET** | same | **True** (`reverie.py:57`) | `ReflectiveConfig.reverie` `:134` |
| `BRAIN_MIND_REVERIE_WRITEBACK` | **UNSET** | same | **True** (`reverie.py:58`) | `:135` |
| `BRAIN_MIND_LOOM` | **UNSET** | same | True | `:132` |
| `BRAIN_MIND_PREOCCUPATION` | **UNSET** | same | True | `:137` |
| `BRAIN_MIND_CURIOSITY_DECAY` | **UNSET** | same | True | `:159` |

**All six names are UNSET, so every one of these faculties runs on its code
default** -- the dataclass, not the environment. There is no knob for opinions
or intentions at all: both are nightly-window faculties with no `BRAIN_MIND_*`
name (`KNOB_OF`, `reflective.py:104-112`, lists seven names and neither is
there), so "the knob is off" is not available as an explanation for either.
Their gate is a CALLER, and that is section 1's finding.

**The constructor, named by line.** `ReflectiveConfig` is **not built in
`app.py`**: the constructor `app.py` runs is **`MindConfig.from_env(env)` at
`app.py:1404`** (inside `Config.from_env`, `:1388`), and `ReflectiveConfig`'s
only construction is **`ReflectiveJobs.__init__` at `reflective.py:389**`,
reached from `attach` at `:964`. The file says so itself at `:256-261` ("It
prints the config that is about to be used, never a fresh `from_env`").

**Where it publishes.** `/health.mind.reflective` (port 18792), from
`ReflectiveJobs.health` (`reflective.py:833`), via
`MindLoop._reflective_health`. Measured live, 2026-10-24T00:30Z:

```
curl -s http://127.0.0.1:18792/health   ->  HTTP 200, 24,880 bytes
mind.reflective.enabled   = {"predict":true,"loom":true,"reverie":true,
                             "replay":false,"preoccupation":true,"belief":false}
mind.reflective.outcomes  = {"loom":{"refractory":1,"nothing to work on":3},
                             "replay":{"knob off":4},
                             "reverie":{"refractory":1,"ran":2},
                             "predict":{"gate closed":7},
                             "preoccupation":{"refractory":1,"ran":2},
                             "belief":{"knob off":2}}
mind.reflective.error     = {...,"belief":null,"reverie":null}
```

**`outcomes.belief = {"knob off": 2}` is the live reason bucket**: belief's phase
is reached and declined, twice in this process, and `ran` never appears. Reverie
reads `{"refractory":1,"ran":2}`. These are in-memory and reset on restart, which
is why the durable claim rests on the ledger and on the missing `last_tally_at`.

**AN INSTRUMENT THAT READS LIKE A FIRE AND IS NOT ONE -- worth a sentence,
because it nearly cost me the belief verdict.** `/health.mind.reflective.last`
carries `belief: 1788757235.762466`, i.e. **2026-09-07T05:00:35.762Z** -- a
stamp, on a faculty I am calling never-fired. It is a SEED, not a pass:
`residents.seed` (`residents.py:1117-1128`) writes
`now - refractory_s + offset_s` for every unseen faculty, and belief's phase is
(900, 600), so the seed is `boot - 300 s`. `state.mind.reflective` was first
written at **2026-09-07T05:05:35.762Z** -- exactly 300.000 s later, matching to
the millisecond. The key has not moved in 46 days while
`last_reverie_at` reads 2026-10-24T00:25:11.782Z. **A reader who took
`last.belief` as a fire time would report belief as having run on the store's
first day.** The discriminator that cannot lie is `mind.belief`'s own missing
`last_tally_at`.

**The nightly window's live run table** (`/health.nightly.faculties`, 23
faculties, `target_date` 2026-10-22, the 2026-10-23T08:45Z window), which is the
firing evidence section 4.6 defers to:

```
opinions:        state=done ms=408.6  {"ok":true,"archived":[],"promoted":[],"active":0,
                                      "gap":"no interests engine in this slice (rules s13)..."}
intentions:      state=done ms=434.6  {"ok":true,"expired":[],"done":[],"due":[],
                                      "open":0,"why":"nothing open"}
self_intentions: state=done ms=304.7  {"ok":true,"expired":[],"minted":null,
                                      "gap":"no lived-capture engine in this slice (rules s15):
                                             nothing to mint from"}
reverie:         state=done ms=292.7  {"faculty":"reverie","live_arms":3,"expired_arms":0,"cap":3}
belief:          state=done ms=405.7  {"date":"2026-10-22","decayed":"2026-10-22",
                                      "cells":0,"graduated":[]}
nightly.skipped = {}
```

**All five ran, all five `done`, none skipped.** Three of them declare in their
own outcome that they produced nothing, and two of those name the missing engine
as the reason.

**Nothing was switched on or off.** Belief's OFF is reported with its decision
in the proposed row in section 6: the inherited RRRobot default
`iv_hypothesis_ledger` (False), recorded at `belief.py:52-56` and
`docs/rules/mind-faculties.md:394`. For the five other knobs read above, no
decision was needed -- they are at their defaults and their defaults are ON.

---

## 8. Step 5: what the console will show once 262's field fix lands

262's field fix is the pending span described to me as adding a
`SENTENCE_FIELD` constant per module and `MIND_DOMAINS[<domain>]["says"]`. **It
is NOT on origin as of `f1e23191` and I built no citation on it.** What follows
is derived from the code path in section 5 plus the store contents in section 4,
and it assumes only that the span makes `_text_shape` read each domain's own
sentence field:

| domain | after the field fix | why |
|---|---|---|
| **preoccupation** | **an item list** -- 1 item, its sentence instead of `chars: 0` | the row's `fields` already shows `concern: str`; only the reader's field list (`domain_views.py:167`, `("text","question")`) misses it |
| **curiosity** | unchanged by the field fix -- already served, by `GET /api/mind/curiosities` and not by this route | the arms carry `question`, which `:167` ALREADY reads; the domain route's `n=0` is the container/needs problem, not the field |
| **belief** | **an empty row, and a DISHONEST one** -- `n: 0, absent: {}` | the container is right and `{}`; a field fix changes nothing, and the empty-dict path writes no explanation (section 5) |
| **opinions** | **an empty row, and a DISHONEST one** -- `n: 0, absent: {}` | same; 44 nights of `active: 0` behind it |
| **intentions** | **an honest empty row** -- `n: 0, absent: {"intentions": "state mind.intentions has no row yet"}` | the row has never existed, so the `not body` branch at `:220` fires and says so. A field fix cannot help; **pointing the route at `mind.route_intents_durable.intents` would show 10 items, all `expired`, all dated 2026-09-15** |
| **reverie** | **an empty row, and only HALF honest** -- `n: 0, absent: {"reverie.items": "state mind.reverie carries no \`items\` list or dict"}` | the container mismatch is upstream of any field fix. Its 36 arms already carry `question`, which `:167` already reads, so **reverie is the one domain of the four that would render text TODAY with no field fix at all, if the route scanned `curiosity.reverie-%`** |

**So the field fix alone moves exactly one page (preoccupation) of the six**,
and none of the four this brief is about. Two of the four would go on showing a
blank with no explanation at all, which is the finding in section 5 that is
worth more than the field names.

### 8.1 Falsifiable predictions, with their owners

Recorded as predictions, not findings. Neither is mine and neither is verified
here:

1. **gx10-2** predicts that once its span lands, **preoccupation's single item
   renders its sentence instead of `chars: 0`, and the other four pages look
   exactly as they do now**. If any of the four starts showing items, their
   census missed a writer. (My section 8 agrees and adds the mechanism per
   domain, which is the part that makes it falsifiable per page.)
2. **gx10-2** predicts that once its span lands, **reverie's page looks the same
   but its `absent` finally names the scan** -- i.e. the `setdefault` ordering
   fix makes `:228`'s sentence survive. The check is one line:
   `absent["reverie.items"]` should start with `not served yet: needs`.

A third, mine, in the same shape: **once the ordering is fixed,
`absent["curiosity.items"]` changes too**, because curiosity is the other
needs-declaring domain and spells its container `items` as well. A fix verified
on reverie alone will have moved two pages, and a reader who checks only reverie
will not know that.

---

## 9. Corrections and differences from the brief and the prompt

The brief is the authority; where my reading differs I say so rather than
quietly conforming.

1. **"Belief has no row of its own" (brief, Why) -- NOT WHAT I FOUND.** Belief
   is covered by `personality.md:813`, the joint 4.3 row "counterfactual replay,
   the hypothesis ledger", whose every clause is still true. I propose a split
   row in section 6 rather than a new finding.
2. **The brief's four-way menu is not a bijection, and I did not force one.**
   Three domains carry a second true statement from the same menu; section 1.1
   gives the discriminator I used and section 1 names each secondary.
   `intentions` in particular satisfies two of the four at once.
3. **"its scheduler job or trigger" (step 2) -- none of the four is a scheduler
   job.** `jobs.yaml` declares exactly two jobs and neither is a mind faculty
   (section 4.6). The question is answered against `faculties.py`'s `ORDER` and
   `reflective.py`'s `PHASES` instead.
4. **The prompt's "`belief.py:262` is `str(cell.get("verdict") or key)`" is
   right at `8cf79de9`/`f1e23191`, and the open design question it names stands
   untouched.** `mind_domain` iterates `raw.values()` at `:238` and throws the
   dict key away, so the cell's own fallback to its key is unavailable to the
   route. **I invented no fallback.** It is moot today -- `conjectures` is `{}`
   -- and becomes live the day the belief pass is switched on. Relayed and
   unverified: gx10-2's pending span moves that expression to `:284` and makes it
   a call to `cell_sentence(cell, key)`, after which **grepping
   `cell.get("verdict") or key` finds it twice**, the second being its own
   docstring quoting the retired inline form. I did not build on that tree.
5. **The prompt's live-tree hash `e355b5a4` is confirmed**, and its reading that
   `domain_views.py:167` is `for field in ("text","question")` is confirmed at
   all three trees.
6. **The prompt says five of six routes answered `n=0` and preoccupation `n=1`
   with `chars: 0`.** Reproduced exactly by driving the real function
   (section 5), including the `concern: str` in `fields`. Not a correction -- a
   confirmation taken independently, since five of those six were blind
   controls.
7. **A caveat I am attaching to my own figure, not to anyone else's:** reverie's
   "36" appears as 35 in an earlier reading in my own scratch output. The store
   is LIVE and reverie armed between 00:18Z and 00:33Z. All figures published
   here are from the single 00:33:25Z census, except the `/health` block
   (00:30Z) and the pass-row key census, which is labelled with its own count.

---

## 10. pytest NOT RUN, and the mode the classifier gave

**The classifier's own reason line, quoted as the brief requires** (`python3
tools/receipt_mode.py`, run on this span at tree `748f2746`):

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test infrastructure, and nothing collected only by test-overlay
span: 2 path(s) (origin/main..HEAD)
```

**RECORDED DEVIATION on the publish route.** Every path in this commit is
under `docs/` (`docs/architecture/personality.md` and this file), so by
CLAUDE.md's docs-only route the commit publishes no code and its requirement
is `make lint` on the union plus `tools/union_check.py` exiting zero, with the
push chaining on that exit -- decided by the COMMIT's paths. That route, and
not a LIGHT receipt, is what this landing took. The classifier's LIGHT verdict
is recorded above because the brief asked for it; it is quoted, not acted on,
and a reader should not infer from it that `make test` ran. `make lint` DID
run in the worktree and exited 0 (ruff clean; shadow-lint 662 files;
record-check clean, 87 briefs and 77 results numbered 176+, 48 audit rows),
and `personality.md` is a lint input since 179, so the moved rows 4.3, 5.3 and
6.3 were checked by `tools/record_check.py` rather than by eye.


**pytest was NOT run, and neither was `make test`, `make test-orders`,
`make test-clock`, nor `tools/four_gates.sh`.** The reason: **this is a READ
brief and no code path changed.** The only files this push touches are
`docs/results/263-four-of-six-domain-pages-are-empty.md` and
`docs/architecture/personality.md`. **A reader must not infer from this file
that anything was tested.** No test asserted any figure above; every figure
comes from the live store, the live `/health`, or source at a named tree.

`make lint` WAS run, because 179 makes `personality.md` and every 176+ doc an
input to it and this push moves three of its rows; its exit is in section 12.
Any test command written anywhere in this file would carry `-m "not live"`;
none is.

---

## 11. What this does not verify

* **It does not verify the console as Ryan sees it.** No page was loaded and no
  HTTP call to `/api/mind/domain/<name>` was made from here: the route needs his
  `CONSOLE_TOKEN` and I may not read `~/.config/hexapod/*.env`. Section 5's
  figures come from the REAL `mind_domain` driven in-process against a stub
  store, which exercises the function and **not** the route's auth, serialiser,
  or the page's rendering of the payload. The matching `n` values relayed from
  the coordinator's own console drive are the only evidence those agree.
* **It does not verify the pending 262 span.** Section 8 is derived from the code
  on `f1e23191` plus the store; gx10-2's span is not on origin, I did not fetch
  it, and I built no line citation on it.
* **It does not establish that reverie's 36 arms are each a distinct live arm.**
  The cap is 3 (`live_arms: 3, cap: 3`) and 36 is the count of
  `curiosity.reverie-%` rows all-time, including archived/abandoned/resolved
  ones, which `read_curiosities`' consumers filter at `residents.py:439`. The
  verdict needs only that the rows exist where the route does not read, and that
  is what 36 is cited for.
* **It does not measure how many fires reverie or belief DECLINED.** A declined
  reverie pass writes no ledger row (`loom.py:355-357` returns before the append
  at `:268`), and belief's `tick` writes none on a skipped tally
  (`belief.py:269-270`). The decline counts exist only in `/health`'s in-memory
  `outcomes`, which resets on restart; the process in question is 42 minutes old.
* **It does not verify that nothing else writes `mind.intentions`.** The claim is
  built from the writer's source by following calls -- `save` (`:165`) is reached
  only from `add` (`:215`), whose non-test callers are none -- plus the store's
  own absence of the key and 0 of 2,877,167 ledger rows. A caller reached only
  through `asyncio.to_thread` would be missed by the grep; the store's absence is
  what makes the conclusion safe regardless, since any such caller would have
  left a row.
* **It does not price the fix.** Which of the three repairs (point reverie at the
  curiosity scan, point intentions at the durable key, give the empty-container
  case an honest `absent` line) is worth doing, and whether showing ten expired
  intentions from 2026-09-15 is wanted at all, is a planning question and not a
  measurement.
* **It does not test anything.** See section 10.

---

## 12. The record

`docs/architecture/personality.md`: rows **4.3 (loom, reverie), 5.3 and 6.3**
moved -- annotated with 263, gx10-1, 2026-10-24 -- and section 14's `Dated` line
re-dated to 2026-10-24 in the same push. A belief row is PROPOSED in section 6
for the planning session to add and was not added here, per the brief. Row 4.3
"counterfactual replay, the hypothesis ledger" was re-measured and **confirmed
unchanged**, not moved.

`make lint` in the worktree, `UV_PROJECT_ENVIRONMENT=/home/ryan/Repos/Hexapod/.venv
UV_NO_SYNC=1`: **exit 0** -- ruff clean, `shadow_lint` 662 files clean from
`git ls-files`, `record_check` clean over 87 briefs and **77** results files
numbered 176+, 48 audit rows, 37 knobs, 45 sections. No "Creating virtual
environment" line.

**A GREEN THAT WOULD HAVE MEANT NOTHING, CAUGHT BY ITS DENOMINATOR.** The
first `make lint` I ran was clean while THIS file was still untracked, and
`record_check`'s population is `git ls-files` (its own header: "THE POPULATION
IS `git ls-files`, NEVER A DISK WALK"), so that green said nothing about the
file the gate exists to check. The tell was the denominator: **76** results
files numbered 176+ before the commit, **77** after. The exit code was 0 both
times. Lint was therefore re-run AFTER the commit, and the 77 above is the run
that actually covered this file.

**The live venv was not written to by that worktree `uv run`**, which is the
instrument the rule asks for. I had no pre-gate baseline to compare shas
against, so the evidence is mtime: all four `.pth` files are days old and none
was touched in the run (read 2026-10-24T00:38:33Z) --
`_editable_impl_brain.pth` 2026-10-17 14:09:55Z `74a52cf07e20ad19`,
`_editable_impl_body.pth` 2026-10-13 03:07:23Z `ecf7a632328ca39b`,
`_editable_impl_perception.pth` 2026-09-12 03:01:10Z `52d413a589a5e3b7`,
`_editable_impl_mind.pth` 2026-09-06 03:09:23Z `30109e33ee9b1501`. Recorded as
a deviation: the shas are an AFTER reading with no BEFORE, so they establish
"not written in this window" and not "byte-identical to before".

Not pushed and not receipted from here, by the brief's instruction: the
coordinator does both.

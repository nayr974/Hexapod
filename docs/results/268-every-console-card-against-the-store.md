# 268: every console card against the store, the morning after 262

**Yes — you can see your lists now: your 353 curiosities, the 36 idle thoughts,
the one thing on its mind and the robot's day all list their own words on the
page, and nothing is a bare count any more. Three places still show you only
part of what is there and do not say so: the curiosity page under Think shows
the newest 200 of 353 with no way to reach the rest, the idle-thoughts card
says "showing 6 of 353" when it means 6 of 36 and you must press "more" six
times to see them all, and the "expired intents" list reads empty although the
robot is holding ten — that last one is a real fault in the brain, not in the
page.**

Box: gx10-1. Console driven live behind its token, **GET only**; store read
through `file:...hexapod.db?mode=ro`, every statement a `SELECT`. Read brief:
no restart, no knob, no turn to the robot's live session. Measured
2026-10-24 ~02:45–03:10Z unless a figure says otherwise.

Worktree `b268` at `origin/main` `e8e65c4d`, tree `9642ab9a`.

## 0. The card census, and the tree the brief named

The brief names "tree 79e74949". `79e74949` is a **commit**, not a tree
(`git cat-file -t 79e74949` → `commit`), and it is the **live tree's HEAD** —
four commits behind `origin/main` (`e8e65c4d`, `f7768ba6`, `d4837b91`,
`49b28c09` are on main and not in it). `git show 79e74949:console/index.html`
resolves regardless. **The four copies do not differ:**

```
79e74949:console/index.html      294217 bytes  sha256 3866b34cdbc6a17b...
e8e65c4d:console/index.html      294217 bytes  sha256 3866b34cdbc6a17b...
/home/ryan/Repos/Hexapod/console/index.html  (live tree, working copy)  identical
/home/ryan/b268/wt/console/index.html        (this worktree)            identical
```

so every citation below is equally true of the brief's tree and of `origin/main`.

The card list was produced by a program, not by reading. Sections are bounded
at the **next** section marker and views by brace matching — the first version
of this census used a fixed forward window and attributed the *next* section's
`route:` to eleven helper-built sections (Objects read as `/api/perception/room`,
and so on). The scripts are
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b268/census2.py`
and `.../classify.py`; both print what they matched.

```
# the six domain pages and their sections
python3 -I census2.py        # -> 35 sections across world/perceive/feel/think/act/remember
# per section: helper form, own body?, view delegate?, what it renders
python3 -I classify.py
```

**21 `VIEWS.push` blocks** (`grep -c '^\s*VIEWS\.push({'` → 21, one of which is
the per-domain factory at `console/index.html:3778`), **35 domain sections**
(`console/index.html:2802`–`3324`), and **83 cards** in all.

Registration was told apart from emptiness by the brief's pair — no token and a
bogus sibling — on every route whose count is zero:

```
/api/mind/curiosities/items  -> (401, 404)   registered and keyed
/api/mind/domain/intentions  -> (401, 404)   registered and keyed
/api/mind/domain/belief      -> (401, 404)   registered and keyed
/api/mind/route              -> (401, 404)   registered and keyed
/api/mind/curiosities        -> (401, 404)   registered and keyed
```

So every zero below is a zero, not a missing route.

## 1. The one table

`route n` is the number the route puts in `n` (or `count`) — **read section 3
first: that field does not mean the same thing on every route.** `store count`
is the population behind the card. "lists or counts" is what the card renders.
"paged or whole" is whether the card can reach the whole set from the page.

| tab | card | route | route `n` | store count | lists or counts | paged or whole |
|---|---|---|---|---|---|---|
| Home › World | Room | `/api/perception/room` | people 199, objects 200, events 50 | `state` `room_now` 1 row; `entities` person 1,046 / object 130,484 | delegates to the Room page: camera kv, room-now kv, objects table, events table | capped by the route, not pageable |
| Home › World | Objects | `/api/perception/objects` | 50 | 130,484 (`entities` `kind='object'`) | table of rows | **50 only; neither the cap nor the population is on the card** |
| Home › World | People | `/api/state/entities` `where={"kind":"person"}` | 50 | 1,046 (`entities` `kind='person'`) | table of rows | 50 only, no offset control |
| Home › Perceive | Camera | `/api/perception/room` | camera block, 11 fields | `ledger` `source='perception'` 966,352 | the camera block as a kv list + live strip + radar | whole (it is one reading, not a set) |
| Home › Perceive | Describes | `/api/ledger?source=perception` | 120 | 966,352 | table of rows | 120 only, no offset control |
| Home › Perceive | Hearing | `/api/series/second_pass.ms` | 400 pts, `truncated="limit"` | scan covers the series' whole span | sparkline + the scan note | newest 400, and the card says so |
| Home › Perceive | Faults | `/api/perception/faults?hours=24` | rows 200, `rows_read` 4,000, `capped` **true** | 41,502 perception rows in the 24 h (966,352 all-time) | delegates to the Faults page: tiles, 25 buckets, rows table | capped, **and the route says `capped: true`** |
| Home › Feel | Mood now | `/api/state/state/mind.mood` | 1 row | 1 row | the row's fields as a kv list | whole |
| Home › Feel | Valence | `/api/series/mood.valence` | 400 pts, `truncated="limit"`, `scanned_rows` 3,786 | 3,786 (`ledger` `source='mood'`) | sparkline | newest 400 of 3,786, and the card says so |
| Home › Feel | Arousal | `/api/series/mood.arousal` | 400 pts, `truncated="limit"` | 3,786 | sparkline | newest 400, said |
| Home › Feel | Drives | `/api/state/state/mind.drives` | 1 row | 1 row | kv list | whole |
| Home › Feel | Rest | `/api/state/state/mind.rest_beats` | 1 row | 1 row | kv list | whole |
| Home › Feel | Opinions | `/api/mind/domain/opinions` | **0** | `mind.opinions.$.opinions` — object, **0 members** | child page: tiles + items table, **empty with its reason** (`state mind.opinions carries 'opinions' and it is EMPTY`) | whole (nothing to page) |
| Home › Think | Decisions | `/api/mind/route?limit=200` | decisions 200; intents open 0 / resolved 0 / **expired 0** | `ledger` `source='route'` 3,699; `mind.route_intents_durable.$.intents` **10, all `status='expired'`** | delegates to the Route page: decisions table + three intents tables | **DISAGREES — see section 2** |
| Home › Think | Soul | `/api/soul` | 3,484 bytes | not in the store (a file) | delegates to the Soul page: the text + an edit box | whole |
| Home › Think | What it was told | `/api/prompt?limit=1` | 0 | in-process ring, not the store | delegates to the Prompt page | whole; empty because the brain is 907 s old |
| Home › Think | Domains | `/api/mind/domains` | 6 | 6 declared (`domain_views.py:71` `MIND_DOMAINS`) | table of the six domains with each `n` | whole (a directory, not items) |
| Home › Think | Rhythm | `/api/mind/rhythm` | 48 cells | `mind.rhythm_baseline` 1 row | tiles + a 2×24 heat grid | whole |
| Home › Think | **Curiosities** | `/api/mind/curiosities` + `/api/mind/curiosities/items` | census `total.n` **353**; items `n` **353**, 50 returned, `more` true | **353** (`state` `key LIKE 'curiosity.%'`) | tiles + 6-bucket table + **`itemsList`: text wrapped, slug, age, length** | **PAGED by `offset`, 50/page — walked live: 8 pages, 353 items, `more` false on the last** |
| Home › Think | **Reverie** | `/api/mind/curiosities` + `/api/mind/curiosities/items` filtered | bucket `n` **36**; the list's own footer reads **"showing 6 of 353"** | **36** (`key LIKE 'curiosity.reverie-%'`) | tiles + `itemsList` filtered client-side to `bucket==='reverie'` | **paged, but wrongly denominated and 6 clicks deep — see section 2** |
| Home › Think | Rhythm row | `/api/state/state/mind.rhythm_now` | 1 row | 1 row | kv list | whole |
| Home › Think | Preoccupation | `/api/state/state/mind.preoccupation` | 1 row | `mind.preoccupation.$.concerns` — array, **1 member** | the row as stored (the concern's words are in it) + a link to the domain page, which lists 1 item, `says_field='concern'`, `chars=90` | whole |
| Home › Think | Intentions | `/api/mind/domain/intentions` | **0** (`absent`: `state mind.intentions has no row yet`) | `mind.intentions` — **0 rows**; but `mind.route_intents_durable.$.intents` **10** | child page: tiles + items table, empty with its reason | whole for the key it reads — **see section 2** |
| Home › Act | Conversation | `/api/turns?limit=20&session=conversation` | 20 | 9,025 (`turns` `session_id='reachy'`) | delegates to the Transcript view | 20 only, no offset control |
| Home › Act | Speech today | `/api/mind/speech?session=conversation` | sessions 0, totals all 0 | **0** (`turns` `session_id='reachy' AND ts >= '2026-10-24'`) | delegates to the Speech page | whole — the day is 2 h old |
| Home › Act | Runs | `/api/runs?limit=25` | 25 | 13,630 (`runs` `session_id='reachy'`) | table of rows | 25 only, no offset control |
| Home › Act | First sound | `/api/series/first_sound.speech_end` | 400 pts, `truncated="limit"` | series scan | sparkline | newest 400, said |
| Home › Act | Mute | `/api/state/state/mute` | 1 row | 1 row | kv list | whole |
| Home › Act | Body pose | `/api/state/state/body_pose` | 1 row | 1 row | kv list | whole |
| Home › Act | Time to first token | `/api/series/run.ttft_ms` | 400 pts, `truncated="limit"` | series scan | sparkline | newest 400, said |
| Home › Act | Total run time | `/api/series/run.total_ms` | 400 pts, `truncated="limit"` | series scan | sparkline | newest 400, said |
| Home › Act | Where the time went | `/api/runs?limit=60` | 60 | 13,630 | a time ribbon over the finished runs, with the no-duration rows counted beside it | newest 60, and the card counts what it dropped |
| Home › Remember | Becoming | `/api/state/state/mind.becoming` | 1 row | 1 row; `digest` 8 / `integrated` 7 / `gaps` 8 members | kv list + delegates to the Nights page | whole, **but see section 2's last note** |
| Home › Remember | Episodes | `/api/state/state/mind.episodic` | 1 row | 1 row; `$.episodes` array, **36 members** | kv list — the 36 episodes render as **one `JSON.stringify` string in one cell** | whole, **unreadably — see section 2** |
| Home › Remember | People | `/api/state/state/mind.people` | 1 row | 1 row; `$.people` object, **12 members** | kv list — the 12 people render as **one `JSON.stringify` string in one cell** | whole, unreadably |
| Home (child) | Affect history | `/api/mind/affect?days=30` | daily 30, recent 86 | 3,786 mood rows | two tables + charts | 30 days, asked for |
| Home (child) | Route and intentions | `/api/mind/route?limit=200` | 200 + the three intents tables | 3,699; intents 10 | decisions table + open/resolved/expired tables | **the intents tables are empty — section 2** |
| Home (child) | Nights | `/api/mind/night?date=` | per the date typed | `mind.becoming` | tables | whole for one date |
| Home (child) | A day's speech | `/api/mind/speech` | totals + sessions | 0 turns today | table | whole |
| Home (child) | Room (4 cards) | `/api/perception/room` | objects 200, people 199, events 50 | 130,484 / 1,046 | 3 tables + the camera | capped by the route |
| Home (child) | The perception fault line | `/api/perception/faults` | rows 200 of 4,000 read, `capped` true | 41,502 in 24 h | tiles, buckets, rows | capped and said |
| Home (child) | SOUL.md + Edit | `/api/soul`, `/api/soul?source=tree` | 3,484 bytes | a file | the whole text | whole |
| Live › Overview | Brain / Units / Integrations / Session / Last run | `/api/health`, `/api/runs?limit=12` | 4 engines, 2 units, 12 runs | 13,630 runs | tiles + 2 tables | newest 12 runs |
| Live › Transcript | Stream / Transcript / Runs / Gate trace / Events | `/api/ledger?source=gateway&limit=40`, `/api/runs?limit=15` | 40 / 15 | 1,694,406 gateway rows; 13,630 runs | stream + tables | newest 40 / 15, no offset control |
| Live › Prompt | Turns / This prompt / Scene / System message / The turn | `/api/prompt` | 0 | in-process ring | the prompt's blocks | whole; empty on a 907 s-old brain |
| Live › Ledgers | Runs / Ledger | `/api/runs`, `/api/ledger` | by the form's own filters | 16,473 runs; 2,878,919 ledger rows | 2 tables | the form's `limit`/`since`, typed by you |
| Settings › Robot | Units / Mute and volume / Not built here | `/api/health` | 2 units | — | tiles + controls | whole |
| Settings › People | Known by name | `/api/perception/gallery` | 1 | 1,046 person rows, 154 face prototypes | table | whole for the named |
| Settings › People | Seen, not named | `/api/perception/gallery` | 60 shown, `unnamed_total` **198** | 198 | picture grid | **60 of 198, the card SAYS "newest 60 shown", not pageable** |
| Settings › Speakers | Voices heard / Names given | `/api/turns?limit=60`, `/api/state/speaker_bindings?limit=50` | 60 / 50 | 9,025 turns; **1,210** bindings | 2 tables | 50 of 1,210, no offset control |
| Settings › Voice | How the robot speaks | `/api/knobs` | 16 | 16 (`knobs`) | table | whole |
| Settings › Voice | A new voice | `/api/health` (then POST) | — | — | a form | **BLOCKED — section 4** |
| Settings › Hearing | Built-in fixes / Your fixes | `/api/stt/substitutions` | builtin 8, console 0, `stored` null | — | 2 tables | whole |
| Settings › Danger | Start a new conversation | `POST /api/session/reset` only | — | — | a button | **BLOCKED — section 4** |
| Settings › Danger | Restart the robot app | `POST /api/robot/app_restart` only | — | — | a button | **BLOCKED — section 4** |
| Settings › Danger | Wipe the robot's memory | `GET /api/danger/wipe` (verdict) + `POST` for the plan and the wipe | `state: "none"`, 0 log lines | the wipe log, empty | the last verdict; the plan is a POST | verdict read; **the plan is BLOCKED** |
| Settings › Jobs | Jobs | `/api/jobs?stamps=1` | **938** | **938** (`jobs`) | table | **whole** |
| Settings › Knobs | Knobs | `/api/knobs` | **16** | **16** (`knobs`) | table | **whole** |
| Settings › Health | Health / Units and engines / Brain / Raw | `/api/health`, `/api/state/knobs/robot.volume` | 4 engines, 2 units | — | tiles + raw | whole |

Store commands behind the figures, each read in the same call as the sentence
quoting it, every statement a `SELECT`:

```
sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' \
 "SELECT CASE WHEN instr(key,'.')>0 THEN substr(key,1,instr(key,'.')-1) ELSE key END AS prefix,
         COUNT(*) FROM state GROUP BY 1 ORDER BY 2 DESC;"
   -> curiosity 353, mind 44, fact 37, history 7, social 3, integration 3, briefing 2, ... (461 rows in all)

 "SELECT 'loom-', COUNT(*) FROM state WHERE key LIKE 'curiosity.loom-%'
  UNION ALL SELECT 'reverie-', COUNT(*) FROM state WHERE key LIKE 'curiosity.reverie-%'
  UNION ALL SELECT 'preoccupation-', COUNT(*) FROM state WHERE key LIKE 'curiosity.preoccupation-%'
  UNION ALL SELECT 'belief-', COUNT(*) FROM state WHERE key LIKE 'curiosity.belief-%'
  UNION ALL SELECT 'replay-', COUNT(*) FROM state WHERE key LIKE 'curiosity.replay-%'
  UNION ALL SELECT 'plain', COUNT(*) FROM state WHERE key LIKE 'curiosity.%'
     AND key NOT LIKE 'curiosity.loom-%' AND key NOT LIKE 'curiosity.reverie-%'
     AND key NOT LIKE 'curiosity.preoccupation-%' AND key NOT LIKE 'curiosity.belief-%'
     AND key NOT LIKE 'curiosity.replay-%';"
   -> loom 41, reverie 36, preoccupation 42, belief 0, replay 0, plain 234   (sum 353)

 -- the brief's FIRST MOVE on each unfamiliar row: the key list with each member's type
 "SELECT je.key, je.type, CASE WHEN je.type IN ('array','object')
         THEN (SELECT COUNT(*) FROM json_each(je.value)) END
  FROM state s, json_each(s.json) je WHERE s.key='<key>';"
   mind.preoccupation -> concerns array 1 | last_nightly object 4
   mind.opinions      -> opinions object 0 | archived array 0
   mind.belief        -> conjectures object 0 | marginals object 0 | last_decay_date text | last_nightly object 4
   mind.reverie       -> last_nightly object 6                 (NO items list on the row)
   mind.curiosity     -> top_question text | top_salience real | ts real | resolved_refractory object 40
   mind.episodic      -> version int | episodes array 36 | threads object 7 | marks array 0 | lately text | ...
   mind.people        -> version int | people object 12 | forgotten array 0
   mind.route_intents_durable -> intents array 10

 -- windowed counts, each with its all-time control (ts is TEXT: ISO-string cuts only)
 "SELECT 'turns reachy all-time', COUNT(*) FROM turns WHERE session_id='reachy'
  UNION ALL SELECT 'turns reachy ts>=2026-10-24', COUNT(*) FROM turns WHERE session_id='reachy' AND ts >= '2026-10-24'
  UNION ALL SELECT 'runs reachy all-time', COUNT(*) FROM runs WHERE session_id='reachy'
  UNION ALL SELECT 'ledger mood all-time', COUNT(*) FROM ledger WHERE source='mood'
  UNION ALL SELECT 'ledger route all-time', COUNT(*) FROM ledger WHERE source='route'
  UNION ALL SELECT 'ledger perception all-time', COUNT(*) FROM ledger WHERE source='perception'
  UNION ALL SELECT 'ledger perception ts>=2026-10-23T02:53', COUNT(*) FROM ledger
      WHERE source='perception' AND ts >= '2026-10-23T02:53:08.758Z'
  UNION ALL SELECT 'entities object', COUNT(*) FROM entities WHERE kind='object'
  UNION ALL SELECT 'entities person', COUNT(*) FROM entities WHERE kind='person';"
   -> 9025 | 0 | 13630 | 3786 | 3699 | 966352 | 41502 | 130484 | 1046
```

`session=conversation` resolves to the gateway's own `session_id`, read at the
writer and not guessed: `api.py:900` `_resolve_session` — empty and the word
`conversation` both return the default, `all` is the only widening value. Live
that default is `reachy`, which every `?session=conversation` answer echoes
back in its `session` field.

## 2. Where a route count and a store count disagree

### 2.1 THE DEFECT: ten intents held, zero listed — the console API reads the wrong JSON key

Both queries, side by side:

```
route:  GET /api/mind/route?limit=200
        -> intents {"open": 0, "resolved": 0, "expired": 0}
           now["mind.route_intents_durable"] keys == ["intents"]

store:  SELECT COALESCE(json_extract(je.value,'$.status'),'<NULL>'), COUNT(*)
        FROM state s, json_each(s.json,'$.intents') je
        WHERE s.key='mind.route_intents_durable' GROUP BY 1;
        -> expired  10
```

**Ten intents in the store, zero in the route's buckets.** This is not a
legitimate re-scoping — no cap, prefix, page or bucket filter is involved. It
is a wrong JSON path:

```python
# brain/src/brain/console/mind_views.py:296
durable = (state.get("mind.route_intents_durable") or {}).get("rows") or []
```

The row's only member is `intents`, not `rows`. `json_each` over the row
returns exactly one member — `intents`, an array of 10 — so `.get("rows")` is
`None`, `durable` is `[]`, and all three buckets are empty by construction.

The writer's own shape is documented twice and read correctly elsewhere:

* `brain/src/brain/context/self_block.py:25` — the table row names
  `mind.route_intents_durable.intents`
* `self_block.py:357` — "The row is `mind.route_intents_durable` (rule 147,
  cap 30): `{intents: [{ts, date, speaker, text, intent, when_hint, status}]}`"
* `self_block.py:366` — `intents = row.get("intents") if row is not None else None`

So the §6 self-block reads the intents correctly and the console does not. The
page is innocent: `console/index.html:3891` already draws a table per bucket
with columns `id, speaker, intent, when, status`, so the Route page is built to
list them and is being handed an empty array. It renders
"expired intents (0)" with a placeholder row.

**It is latent today in only one direction:** all ten rows carry
`status='expired'`, so the `open` bucket — the one the Decisions glance prints
as "open intents" — would read 0 even with the key fixed. The `expired` table
is the one that is wrong on the screen right now: 0 shown, 10 held.

The member names were read off the row before any value was extracted, which
is how the guess was caught: my first pass asked for `$.what`, `$.resolved`,
`$.expires_at` and `$.opened_at` and got NULL on all ten rows. The real members
are `ts, date, speaker, text, intent, when_hint, status, id, due, resolved_on`.

### 2.2 The Reverie card's denominator is the wrong population

```
route:  GET /api/mind/curiosities           -> bucket "reverie" n = 36
        GET /api/mind/curiosities/items?limit=50&offset=0 -> n = 353, 50 returned
store:  SELECT COUNT(*) FROM state WHERE key LIKE 'curiosity.reverie-%';   -> 36
        SELECT COUNT(*) FROM state WHERE key LIKE 'curiosity.%';           -> 353
```

The census half agrees with the store exactly: 36 and 36. The **list** half
does not. `console/index.html:3195` passes a client-side filter:

```javascript
itemsList("/api/mind/curiosities/items",
          { limit: 50, filter: it => it.bucket === "reverie" }),
```

and `itemsList` (`console/index.html:565`) sets its footer from the route's `n`
(`console/index.html:587`):

> THE COUNT IS THE ROUTE'S `n`, NOT `rows.length`: with a filter on, the two
> differ and the honest number is how many he has, not how many this card drew.

That reasoning is right about `rows.length` and wrong about which denominator.
With a filter on, the route's `n` is the population of the **unfiltered** set.
Walked live, page by page, exactly as the "more" button does:

```
page 1: offset=0   returned=50  more=True   reverie in page=6   (cumulative 6)
page 2: offset=50  returned=50  more=True   reverie in page=9   (cumulative 15)
page 3: offset=100 returned=50  more=True   reverie in page=3   (cumulative 18)
page 4: offset=150 returned=50  more=True   reverie in page=7   (cumulative 25)
page 5: offset=200 returned=50  more=True   reverie in page=8   (cumulative 33)
page 6: offset=250 returned=50  more=True   reverie in page=0   (cumulative 33)
page 7: offset=300 returned=50  more=True   reverie in page=3   (cumulative 36)
page 8: offset=350 returned=3   more=False  reverie in page=0   (cumulative 36)
```

On first paint the Reverie card draws **6 rows** and its footer reads
**"showing 6 of 353"**. The honest sentence is "6 of 36". To see all 36 arms
Ryan must press "more" six times and pull 353 rows. And `/api/mind/domain/reverie`
already serves **all 36 items with their text in a single read** (`n=36`,
36 items, no `truncated`), so the whole set was one route away.

The paging mechanism itself is sound and was read from the page's own fetch,
not assumed: `itemsList`'s `page()` sends `qs({ limit, offset })`, advances
`offset` by `items.length`, and shows the button only while `d.more` — and the
live walk ends with `more: false` at exactly 353.

### 2.3 The curiosity domain page shows 200 of 353 and cannot reach the rest

```
route:  GET /api/mind/domain/curiosity
        -> n = 353, items = 200, truncated = "limit", scan {prefix:"curiosity.", scanned:353, capped:false}
store:  SELECT COUNT(*) FROM state WHERE key LIKE 'curiosity.%';   -> 353
```

`n` and the store agree at 353. The page does not show 353 of them.
`mindDomainPage` (`console/index.html:3720`) reads
`api("/api/mind/domain/" + name)` with **no `limit`** and has **no offset
control** — it renders `d.items` once. The route's default is
`domain_views.py:169` `ITEM_LIMIT = 200`. So `#/think/curiosity` lists the
newest **200 of 353** and the last 153 are unreachable from that page. The page
does print a `truncated` tile (reading `limit`), so it is not silent — but it
is not pageable either, and the Curiosities card on the Think page *is* (via
`itemsList`), so the same 353 items are whole on one card and cut on another.

### 2.4 Objects: 50 shown of 130,484, and neither number is on the card

```
route:  GET /api/perception/objects?limit=50 -> n = 50, 50 objects, truncated = "limit"
store:  SELECT COUNT(*) FROM entities WHERE kind='object';   -> 130,484
```

This is a legitimate re-scoping **twice over** and the card discloses neither
bound. `domain_views.py:490` `objects()` queries
`entities where kind='object' limit=OBJECT_SCAN` with
`domain_views.py:172` `OBJECT_SCAN = 5000`, then returns `rows[:want]`. The
console asks for 50. So the card shows 50 of up to 5,000 scanned of 130,484
stored, and the response carries no `scan` block to say so — unlike
`/api/mind/curiosities`, which publishes `scan {cap, scanned, capped}`, and
unlike `/api/perception/faults`, which publishes `rows_read: 4000, capped: true`.
`truncated: "limit"` is true and is about the 50, not about the 5,000.

### 2.5 Episodes and People: everything is there, none of it is a list

```
store:  mind.episodic -> $.episodes  array,  36 members
        mind.people   -> $.people    object, 12 members
```

Both cards are `stateRow(...)`, whose `body` renders each top-level field as one
`<dd>`, objects via `j0` = `JSON.stringify`
(`console/index.html:2594`, the `j0` cell at `:2614`). So the 36 episodes arrive as **one JSON
string in one cell**, and the 12 people likewise. Nothing is hidden and nothing
is merely counted — but neither is a list in 262's sense (text wrapped, a slug,
an age, a length), and the six mind domains that *do* get that treatment do not
include `episodic` or `people`: `/api/mind/domains` serves exactly
**belief, curiosity, intentions, opinions, preoccupation, reverie**. Flagged for
Ryan's ruling rather than fixed here; this is a read brief.

## 3. `n` does not mean the same thing on every route

A reader comparing two cards' `n` is comparing two different quantities:

| route | what `n` counts | the page size is in |
|---|---|---|
| `/api/mind/curiosities/items` | the **population** (353) | `returned` (50), with `more` |
| `/api/mind/domain/{name}` | the **population** (353 / 36 / 1 / 0) | `len(items)` + `truncated` |
| `/api/perception/objects` | the **page** (50) — `domain_views.py` `"n": len(out)` | `n` itself |
| `/api/turns`, `/api/runs`, `/api/ledger`, `/api/state/entities` | the **page** (`count == limit` on every capped read) | `count` itself |

Only the two mind routes let a card say "showing 50 of 353". On the others the
honest denominator is not in the answer at all, which is why 2.4's card cannot
print it even if it wanted to.

## 4. The blocked cards, and why

| card | why it is blocked |
|---|---|
| Settings › Danger › **Start a new conversation** | its only call is `POST /api/session/reset`. Not issued. |
| Settings › Danger › **Restart the robot app** | its only call is `POST /api/robot/app_restart`. Not issued. |
| Settings › Danger › **Wipe the robot's memory** — the plan | "show what would be erased" is `postJson("/api/danger/wipe", {dry_run: true})`. A dry run is still a POST to the wipe route and was **not issued**. The card's other read, `GET /api/danger/wipe` (`api.py:1939`, "the last memory wipe's verdict, from its own log" — `authorize`, then read the log file), is a pure read and was issued: `state: "none"`, 0 log lines. |
| Settings › Voice › **A new voice** | the form is `POST /api/voice/clone` (multipart). The card's own GET, `/api/health`'s `voice_clone` block, was read: `forwards_to` and `keyed` both present, so the form is offered on this brain. The upload itself: not issued. |
| Settings › Hearing › **Your fixes** (save) | the table is a GET and was read (console 0 rules, builtin 8). Saving is `POST /api/stt/substitutions`: not issued. |
| Settings › Health › the mute, volume and **message** controls | `POST /api/robot/mute`, `POST /api/robot/volume`, `POST /api/message`. Not issued. The message route injects into Ryan's live conversation and was never touched. |
| Settings › People › the naming control on a stranger card | `POST /api/speakers/{id}/relabel`. Not issued; the gallery GET behind the card was read. |
| **The camera frames** | `GET /api/perception/frame` and `GET /api/perception/mint-crop` return image bodies. **Status and headers only; the body was left unread on the wire** (0 bytes delivered to this agent). Live: frame **503**, mint-crop **422** (it needs a pid), both `content-type: application/json`, so no image was served in either case regardless. The Camera, Room and People picture cards therefore have their routes confirmed registered and reachable, and their pictures unexamined. |

## 5. Does any card still only count? — NO, and row 11 therefore does not move

The brief moves row 11 "if any card still only counts". **No card does, so
nothing was moved in `docs/architecture/personality.md`, and this is stated
here rather than passed over in silence.**

Every faculty whose items are the robot's own words now renders those words:

| faculty | route `n` | store | the card |
|---|---|---|---|
| curiosity | 353 | 353 | lists, **paged to all 353** via `itemsList` |
| reverie | 36 | 36 | lists; denominator wrong and 6 clicks deep (2.2) |
| preoccupation | 1 | 1 concern | lists, `says_field='concern'`, `chars=90` |
| opinions | 0 | 0 members | lists, empty, with its `absent` reason |
| belief | 0 | 0 conjectures | lists, empty, with its `absent` reason |
| intentions | 0 | 0 rows at `mind.intentions` | lists, empty, with its `absent` reason |

The sentence field reaches the page on every item measured. The field each
renderer actually reads was checked, not the field that happens to exist:

```
/api/mind/curiosities/items?limit=50   (itemsList reads it.row_age_s)
    items=50   row_age_s non-null=50/50   text non-empty=50/50   chars=50/50
/api/mind/domain/curiosity             (mindDomainPage reads it.age_s)
    items=200  age_s non-null=200/200    text non-empty=200/200  chars=200/200
/api/mind/domain/reverie
    items=36   age_s non-null=36/36      text non-empty=36/36    chars=36/36
/api/mind/domain/preoccupation
    items=1    age_s non-null=0/1        text non-empty=1/1      chars=1/1
```

`says_field` is per item and names the writer's own field:
`question` on curiosity and reverie, `concern` on preoccupation — so the
imported-field work of 262 is live and visible. One row-level note: the single
preoccupation item's `age_s` is **null**, so the age column on that page reads
an em dash for it; the concern's words and length are both present.

The Route page is the one card that lists and shows nothing. It is **not** a
card that only counts — `console/index.html:3891` draws a real table per
bucket — so it does not meet row 11's condition either. It is the §2.1 defect
and belongs to `mind_views.py`, not to the console page.

All 35 domain sections were checked for a dead page: every one has a `body`, a
`page` or a `view` delegate (`sectionPage` honours `sec.page` first, then
`sec.body`, then renders `sec.view`'s whole view inline —
`console/index.html:3668`–`3712`). No section's page is empty.

## 6. What this cannot establish

* **No card was rendered.** There is no JavaScript engine on this box. Every
  "lists or counts" and "paged or whole" judgement is read from
  `console/index.html`'s source and from the live route answers that source
  consumes — not from a browser. The "showing 6 of 353" string in 2.2 is
  derived by applying `itemsList`'s own two lines to the route's own answer; it
  has not been seen on a screen. Row 11 has carried a standing "the first look
  is still owed" note since 191 for this same reason, and 268 does not discharge it.
* **The intents defect is diagnosed, not fixed, and not proven on the screen.**
  That `.get("rows")` yields `[]` follows from the row having exactly one member
  named `intents`; what a fixed reader would show has not been run. No test was
  written and no code was changed — this is a read brief.
* **Nothing here establishes that a card's list is complete over time.** Every
  figure is one moment. The ledger moved under the census while it ran
  (`source='perception'` read 966,299 then 966,352; `source='mood'` 3,785 then
  3,786), so any count against a live writer is a reading, not a constant.
* **The camera cards are unexamined as pictures.** Their routes are registered
  and were reached; no frame body was fetched, so nothing is established about
  what the camera strip, the radar or a mint crop draws.
* **The POST-only cards are unexercised**, including the wipe's own dry run. A
  card whose data arrives only by a non-GET call is reported from its source
  and its sibling GETs, and from nothing else.
* **The store counts are populations, not what a card *should* show.** Whether
  Objects *ought* to reach 130,484 rows, or Speakers 1,210, is a product
  question this read does not answer; it answers only what the card reaches today.
* **`/api/series/first_sound.speech_end` shed a 503 on its first read** and
  answered 200 on a retry, which is the documented `Semaphore(1)` shedding the
  console's own pages are written around. Its figures are from the retry.
* **`mind.episodic`/`mind.people` are judged against the six-domain list only.**
  Whether they *should* be mind domains with item pages is Ryan's call; §2.5
  reports the shape and stops.

## 7. pytest

**pytest NOT RUN, and it must not be.** 268 is a read brief: the console was
driven read-only over GET, the store read through a `mode=ro` URI with every
statement a `SELECT`, and **no code path was changed** — the only file this task
writes is this results file. There is nothing for a test to pin and no
regression surface to guard, so running a suite here would report on code
nobody touched. Had a test command been needed it would have carried
`-m "not live"`. `make test`, `test-orders`, `test-clock` and `four_gates.sh`
were not run.

`make lint` **was** run, bare, in this worktree: this file is numbered 268 and
every results file numbered 176+ has been a lint input since 179, so docs-only
does not mean gate-safe.

**`make lint` exit 0**, with this file TRACKED so it was actually a subject:
`ruff check .` "All checks passed!"; `shadow_lint.py` 664 files clean (it reads
`git ls-files`, so it never sees an untracked file); `record_check.py` clean at
**92 briefs and 83 results files numbered 176+**, 49 audit rows, 37 mind/social
knobs, 45 sections in `personality.md`. The first run of `make lint` was made
before this file was staged and `record_check` counted **82** results files
then — the same exit 0 over a census that did not include this file. The run
reported here is the one whose denominator moved to 83.

## 8. Marker

Scratch, every file beginning `AGENT=b268`:
`/tmp/claude-1000/-home-ryan/0587eb79-1f2f-4bc5-b4df-45970c33dd57/scratchpad/b268`
(`census2.py`, `classify.py`, `drive.py`, `paths.txt`, `paths2.txt`, `r1.json`,
`r2.json`). The token was read as one name from the running brain child's
`/proc/<pid>/environ` by a non-executing parser, held in a file mode 600 in that
private directory, and sent only as an `Authorization: Bearer` header. Its
length is 43. It was never printed, never logged, never in argv and never in a
URL. `drive.py` constructs every request as
`urllib.request.Request(url, method="GET")` — the literal string, so no other
method is reachable from it.

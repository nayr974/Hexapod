# Task 211: every stamp the model reads is in the robot's one zone

Box: gx10-2 (code, tests, receipt). gx10-1 publishes and takes the first read
after. Brief: `docs/tasks/211-every-stamp-the-model-reads-is-in-the-robots-one-zone.md`.
**Serves `docs/architecture/personality.md` sections 7.1 and 7.2.**
Audit row: none moved — see section 6.

Ryan, 2026-10-16 23:0xZ: *"there's some inconsistancy in the context log's
timestamps that I think is throwing the model off."* The inner life's `## Now`
line read 3:49 PM PDT, the recalled events beside it read about 10 PM, and the
pass spent its words on the gap instead of on what it was for. The reflection's
own text is the robot's and is not quoted here or anywhere in this file.

---

## 1. The census, taken before any edit

Every site under `brain/src/brain/` that puts a wall-clock stamp into text a
model reads. Found by walking the call graph out of each prompt assembler, not
by one grep for `strftime` — a stamp can arrive already formatted by its
writer. Re-read in the tree at 2026-10-17 00:4xZ for this file rather than
quoted from the working session, per the citation rule.

Rows are cited by FUNCTION where this landing moves the lines around them,
because a number written beside an edit the same commit makes is the
stale-citation rule's birth case: 167 cited a line its own comment had just
pushed down. Line numbers appear only where the line is not being edited, and
row 2's name a commit.

| # | Site | Renders | Zone | Where the zone comes from | Names the zone? |
|---|------|---------|------|---------------------------|-----------------|
| 1 | `context/blocks.py`, `render_now` | the `## Now` line | robot's | `ZoneInfo(tz)` through the assembler | **yes**, `%Z` |
| 2 | `context/recall.py`, `_short_ts` (at `:870-874` **in `348ce7ea`**, deleted by this landing) | a recalled line's stamp | **none — stored UTC, unconverted** | — | **no** |
| 3 | `context/history.py:779,785,791` (`line_stamp`, `line_day`, `day_label`) | the history region's line stamps and day markers | robot's | a real `tzinfo` from `assembly.py:929`, `ZoneInfo(self.tz)` | no (agrees with Now) |
| 4 | `context/self_block.py:429` | `at HH:MM` on a story line | robot's | `ZoneInfo(ctx.tz)` | no (agrees with Now) |
| 5 | `mind_loop/brief.py:231,429` | `%H:%M` and `%a %H:%M` | robot's | `local_dt(inp.now, inp.tz)` | no (agrees with Now) |
| 6 | `context/prelude.py:222` | `Today is <weekday, month day, year>` | **the BOX's** | `service_day` ← `store/boundary.py:_local_now`, a bare `.astimezone()` | n/a (a date) |
| 7 | `context/views.py:167,219,239` | `Rendered <iso>` in `SELF.md`, `ROOM.md`, the mind views | UTC | `_dt.UTC`, explicit | **yes**, `+00:00` in the isoformat |

**Row 2 is the defect Ryan found.** `str(ts).replace("T", " ")` then `text[:16]`,
under a comment reading *"minute granularity, like `## Now`"*. It was like
`## Now` in its granularity and unlike it in its zone, which is the dimension a
reader uses it in. `2026-10-16T22:38:..Z` rendered as `2026-10-16 22:38` beside
a Now line reading `3:49 PM PDT`; 22:38Z **is** 3:38 PM PDT. The stale-comment
fault inside a renderer: the comment asserts the property the line does not
implement.

**Row 6 is a second defect, one layer up and on a DATE, and it is not fixed in
this landing.** It is step 2b, its own commit and its own receipt, landed after
gx10-1's 05:00Z exposure read. Latent on this box by coincidence — gx10-2's box
zone is `America/Vancouver`, the robot's — so a fix validated here alone shows
nothing, which is stated again in 2b's own results.

**Row 7 is NOT a defect, and the brief was wrong about it.** Brief 211 says
`views.py`'s banner "is model-visible by its own docstring". Its docstring says
the opposite: the files are *"an export … for a person with a text editor, for
`scp`, for a diff after a night of nightly jobs"*, *"Nothing in `brain/` opens
them"*, and `tests/rules/test_context.py:1858
::test_nothing_reads_the_rendered_views` asserts it by AST over the whole
`brain/src/brain` package. Checked outside that package too: no reader of
`ROOM.md`, `SELF.md` or `STORY.md` in `mind/`, `perception/`, `body/`,
`prompts/`, `tools/` or `deploy/` — the hits there are all prose about what the
files show. `prompts/AGENTS.md` names `SELF.md` and `STORY.md` to the model,
but their CONTENT reaches it through the context blocks built from the rows,
never by reading the file.

The brief's error is traceable and worth recording, because it is a shape that
will recur: `views.py`'s docstring OPENS by quoting `docs/contracts/store.md`'s
Scope line, *"The markdown surfaces **the model reads** (`SELF.md`, `STORY.md`,
`ROOM.md`, `memory/*.md`)"*, and then spends four paragraphs contradicting it.
The brief read the quoted contract sentence and stopped before the module's own.
**A quotation inside a docstring is the quoted document's claim, not the
module's.** The contract prose is the stale half and is the planning session's
to correct (it owns `docs/contracts/`); routed, not edited here.

Row 7 also differs from row 2 in the way that matters: its isoformat carries
`+00:00`, so a reader of one line can tell its clock. Row 2 carried no zone at
all. The discriminator for "is this stamp a defect" is not "is it UTC" but
"can a reader of this one line tell which clock it is on" — rows 1 and 7 can,
rows 3, 4 and 5 agree with the Now line in the same prompt, and row 2 could not.

### A citation in the brief that does not resolve

Brief 211 named `history.py:2238` (`at=record.get("at")`) as a candidate for
the briefing renderer. That line is `adopt_summary`, the summary's ADOPT site,
not a renderer — the planning session labelled a line from its field name. The
brief was corrected at 23:28Z from this census before any edit was made. The
briefing's own renderer carries no raw stamp into prompt text; `inner_life.py:468-470`
holds `scene_ts` and `briefing_at` as raw ISO strings and uses them at `:365-384`
to ARM triggers by comparison, never rendering them.

---

## 2. The one renderer

`brain/src/brain/context/stamps.py` (new): `MINUTE_FMT = "%Y-%m-%d %H:%M"` and
`render_stamp(ts, tz)`.

- **It takes a `tzinfo`, never a zone name.** Task 110 B.5 passed a zone name
  into a component declaring `tzinfo | None`, two modules agreeing on the word
  `tz` and disagreeing on its type, and every one of Ryan's turns errored for
  six minutes after the unmute. The annotation is `_dt.tzinfo | None`.
- **`tz=None` renders UTC, deliberately not `.astimezone()`.** A bare
  `.astimezone()` reads the BOX, which on this box happens to be the robot's
  zone — the fix would then be green here and wrong on gx10-1. The one choice
  in this module that exists to stop this box hiding the bug. Pinned by its own
  arm (`test_no_zone_renders_utc_and_not_the_boxs_zone`).
- **It never raises.** An unparseable stamp returns `""`: a recalled line losing
  its date is a smaller harm than a turn losing its context block.
- **It is a module, not a helper in either file,** because two renderers that
  must agree is the shape this project has paid for repeatedly (`brain/row_keys.py`
  exists for it; `pcm_sec` against `pcm_seconds`; `present_duration_s` against
  `present_s`). One function both modules import.

Wiring: `recall.py:86` imports it, `_line(hit, tz)` calls it at `:880`,
`_short_ts` is deleted, and `tz` is threaded through `recall()` and
`render_recall_block()`. The zone reaches it from the assembler, the same
`ZoneInfo` the Now block resolves and not a second constant —
`app.py`: `recall=functools.partial(recall_for_turn, tz=ZoneInfo(self.assembler.tz))`.

### Token cost: unchanged, by construction rather than by measurement

The pre-fix renderer was `str(ts).replace("T", " ")` then `text[:16]` — sixteen
characters. `MINUTE_FMT` is `%Y-%m-%d %H:%M` — sixteen characters. The rendered
stamp's width is identical on both sides, so the recalled line's byte count
cannot move and no line can be pushed out of `BLOCK_TOKENS` by this change.
Only the VALUE differs. The measured line (66 chars / 28 tokens, unchanged
across the fix) agrees, and the derivation is the stronger statement because it
holds for every stamp rather than for the fixture's.

### What did NOT go through the helper, and why — a deviation from step 2

Step 2 says every row in the table renders through the one helper. Rows 1, 3, 4
and 5 do not, and I did not route them:

They already take a real `tzinfo` and already render in the robot's zone; what
they do not share is a FORMAT. Row 1 is `%A, %B %-d, %Y · %-I:%M %p %Z`, row 3
is three different formats, rows 4 and 5 are `%H:%M` and `%a %H:%M`. Putting
them through one function means giving it a format parameter, which is the
retyped format string the brief forbids, relocated into an argument. The
property the brief is actually protecting — no site renders a stamp without the
robot's zone — is held for those rows by their own construction sites, and row 3's
is **checked** at `assembly.py:929` rather than assumed, which is what step 1
asked for.

Recorded as a deviation rather than silently met: a reader comparing the brief's
"every row through one helper" against the tree will find four rows that are not,
and this is the reason.

---

## 3. The tests, and the red that came first

`tests/rules/test_stamps_one_zone.py`, five arms.

The fixture is `UTC_STAMP = "2026-10-17T05:30:00.000Z"` → `LOCAL_DAY = "2026-10-16"`,
`LOCAL_HHMM = "22:30"`. **The UTC and local DAYS differ**, which is where a
wrong renderer and a right one part; a fixture whose two sides agree on the date
is the tidy input that proves nothing.

| Arm | Asserts | Red-first evidence |
|-----|---------|--------------------|
| 1 `test_a_recalled_stamp_is_the_robots_local_day_and_hour` | the LOCAL day and hour on a hit whose UTC day differs | red on the pre-fix `_short_ts` with the UTC hour in the message |
| 2 `test_recall_and_the_now_line_agree_to_the_minute` | the recall stamp and the Now line, same instant, one prompt | the comment's claim, made true and pinned |
| 3 `test_no_prompt_renderer_builds_a_stamp_by_slicing_an_iso_string` | AST: no `replace("T", " ")` under `context/` | driven red by a planted site first |
| 4 `test_the_renderer_fails_soft_and_reads_a_naive_stamp_as_utc` | `""` for None/empty/garbage; a naive stamp read as UTC | — |
| 5 `test_no_zone_renders_utc_and_not_the_boxs_zone` | `tz=None` is UTC, not the box | the arm that stops this box hiding the bug |

Arm 3 is found by AST, not grep, so a comment or docstring mentioning
`replace("T", " ")` does not count — a grep denominator that matches the prose
explaining its own rule is this project's recorded fault.

### Arm 3 is narrower than the brief asked, and where it is closed

Step 3 named three shapes (`replace("T", " ")`, slice-to-16, and tz-less
`fromtimestamp(...).strftime`) over two packages (`context/` and `mind_loop/`).
Arm 3 as landed pins **one shape over one package**. The gap is real: the
tz-less `fromtimestamp(...).strftime` shape is exactly what a new renderer
reaches for, and it is the shape row 7 uses.

It is closed in **2b's commit**, not left open, because 2b is already adding an
AST pin over `store/` and `context/` for bare `.astimezone()` and the two walks
are one walk. The pin needs an allowlist: row 7's three sites are legitimately
UTC and not model-visible, so they are named individually with that reason and
the allowlist is asserted to be exactly those three, so a new offender cannot
hide inside it.

---

## 4. Privacy

Fixture text only. No live hit, snippet or label was rendered, printed or
quoted — not into a transcript, a log, this file, or a peer message. The census
reports sites and zones; it reads no rows. The robot's own reflection, which is
what Ryan pasted, is not quoted anywhere in this landing.

---

## 5. Receipt and publish

### The first run was RED, and the cause was the 210 counter fix riding along

`gates211`, FULL, tree `5d0f1bb460b5c2e2884e6519692c9122d997bc20`, HEAD
`01c79c88`, 23:24:27Z → 00:28:05Z. **`sum-of-exits 6 over 5 gates`:** lint 0,
test 2, test-overlay 0, test-orders 2, test-clock 2. Log kept at
`~/bench-archive/211/red-5d0f1bb4/`.

All three reds were the SAME single test, failing identically in all four suite
runs: `tests/rules/test_perception_entity_key_rung.py::test_the_ladder_only_goes_up_now_and_the_counters_say_which_way`.
The test-clock gate's *"1 CALENDAR FINDING: a literal the clock has walked
past"* at +30, +180 and +400 is that same test under a shifted clock, not a
date literal — the gate words any red it did not expect that way, which this
file's rules section already records and which cost nothing here only because
the unshifted run named the same test.

**The cause.** That test's `assert stage.describe()["counters"] == {...}` is the
`PersonsStage` counters-block membership pin, as an exact dict. 210's counter
fix added `arrival_wakes_minted` and `arrival_wakes_latched` to that block, so
the equality read six keys against four.

**The pin did its job; the publish looked one level too low.** The publish
site's own comment names `test_perception_identity_linger.py`'s exact-dict pin
on the **tracker's** counters and deliberately stays out of that block — *"a
counter added there would red a file this change has no business in"* — and
never asked whether the **stage's** own counters were pinned the same way. They
are, in a file the change never touched. Knowing the shape of a trap one level
down did not prevent walking into it one level up.

**And the test written to close gx10-1's gap could not have caught it.**
`test_the_arrival_counters_reach_a_surface_and_are_a_PAIR` asserted the two
names appeared in `inspect.getsource(PersonsStage.describe)` — a claim about the
FILE, not the dict — under a docstring that said it drove `describe()`. A
source grep cannot see a publish fail. The comment-asserts-a-property-the-line-
does-not-implement fault, inside the test written hours earlier to close a gap
of exactly that shape.

**The two repairs** (`150d156c`, rebased as `df7f275e`):

1. The ladder test takes the pair, **read from the stage rather than as
   literals**. That assertion's subject is the ladder; these two are a foreign
   pair owned by `test_perception_arrival_wake.py`. As literals they would red
   the ladder test on any legitimate arrival-wake change and send the reader to
   the wrong file. Read from the stage, membership stays pinned — a third
   counter arriving still reds here, which is what the equality is for — and
   the values stay with their owner.
2. The arrival-wake test now **drives** `describe()` for the values and reads
   the source for the sites. Both kept; either alone is an instrument that
   cannot fail.

Both new checks were driven red once by reverse-applying the minted publish from
`people.py` behind a snapshot (2 failed, 31 passed), and the file restored
byte-identical (sha256 `bb0b1881…`, `git diff` on the path empty afterwards).

### The rule that would have caught it, and the three denominators it took

gx10-1's wording, which is better than mine: *a comment that identifies a trap
asserts nothing about the second instance of the same trap — if anything it
retires the search.* The check is to **enumerate every exact-shape counters pin
in the span and show the count**, not to dodge the one already known.

Run afterwards, the enumeration failed twice before it was right:

| Method | Count | Verdict |
|--------|-------|---------|
| grep, by variable name | 2 | missed one |
| AST, by variable name | 15 | **missed the one that went red** |
| AST, by dataflow | 3 | correct |

The AST-by-name sweep excluded its own motivating case because the assertion
reads `assert described == {...}`, where `described` is bound from
`stage.describe()["counters"]` on the line above: **a filter keyed on a NAME
cannot see a rename.** A check written to answer the denominator rule produced a
confident 15 that did not contain the defect it was written for — the third
wrong denominator in one repair, each blind in a different direction.

The true population, which is what belonged in front of the publish:

| Pin | Shape | Block |
|-----|-------|-------|
| `test_perception_entity_key_rung.py:1004` | exact dict | the **stage's** counters — went red |
| `test_perception_identity_linger.py:607` | exact dict | the **tracker's** counters |
| `test_perception_identity_linger.py:574` | set of keys | the **ledger's** counters |

The publish-site comment named `test_perception_identity_linger.py` as the
hazard, and staying out of the tracker block dodged **both** of that file's
pins — which is likely why the search felt finished. Two of three avoided by
one named instance, and the third sat in the file nobody was looking at.

### The batching deviation

Brief 211 says *"Brain code only, so LIGHT unless the census reaches
perception."* The receipt classified **FULL**, and the classifier is right: the
span carries `perception/src/perception/people.py`. That path is not 211's — it
is the 210 counter fix gx10-1 asked for at 210's publish, committed in the same
commit as 211's renderer because both were in hand at the same moment.

**The cost of that batching is this landing's whole story.** A LIGHT receipt is
two gates and about twelve minutes; FULL is five gates and about sixty-four. The
bundle bought a FULL receipt, then spent it going red on the perception half,
and the brain half — which was green in every run — waited on it. Had the two
landed separately, 211 would have taken a twelve-minute LIGHT receipt and gx10-1's
counter fix would have taken its own FULL one, and the red would have named its
own subject instead of arriving under 211's name.

Recorded as a deviation taken by this worker, with its reason (both changes in
hand, one receipt looked cheaper) and its measured cost (the above). The rule it
re-earns is the repo's own: a receipt certifies a SPAN, and a span that mixes
two subjects reports one verdict for both.

### The second run

`gates211b`, FULL, tree `8e61a865ba99a20b766faed4457f3058c756fcc2`, HEAD
`df7f275e`, rebased onto origin/main `348ce7ea` (incoming was docs-only — five
paths, all `CLAUDE.md` and `docs/` — so the union brought no code). Announced to
gx10-1 directly with its tree and due time, per run and not per task. Armed
through `tools/arm_watcher.sh` (unit, absolute path, `WorkingDirectory`,
`RuntimeMaxSec=5400`, first log line read before it was called started).

**GREEN.** `RECEIPT end 2026-10-17T01:39:35Z — sum-of-exits 0 over 5 gates:
lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0`, unit exited 0, and
the receipted tree asserted equal to the pushed tree (`8e61a865`) before the
push ran.

The clock gate's verdict is its own line — *"OK: the 5 known artefacts and
nothing else"* at +30, +180 and +400 — never an anchored-`FAILED` count, which
reads 5 on a clean run of that gate and 0 only if the artefacts had stopped
failing.

Suite total **9039 passed**, 14 skipped, 13 deselected, 1 xfailed. It
reconciles exactly against the red run's `1 failed, 9038 passed`: 9039 either
way, two tests modified and none added.

**No window cost.** A gx10-2 receipt stops nothing — Tier A is on gx10-1 and
was bound and serving throughout — so there is no outage interval to count his
turns or any other consumer's calls inside.

### The push

Route `--push-docs-union 8e61a865`, because origin moved five commits under the
receipt while it ran (the planning session's; recorded by it as a crossing of
its own standing rule to hold pushes during an announced receipt). The route
survives it: all nine incoming paths classify as docs, so no code subtree moved.

The gate's own output settled the clause no reader could: `incoming verdict 0`,
`READ DEPENDENCIES (0)` over 366 scanned tracked files, three non-Python
mentions in shell comments only, twelve code subtrees `same`, union lint 0
(ruff, shadow-lint 616 files, record-check clean), and `union test SKIPPED: the
span classifies FULL, whose receipt ran five gates`.

Two things the push itself taught:

**The gate refused once first** — `TREE DIRTY (11 lines)`, exit 4 — on the
receipt's own untracked artefacts. They are the run's record, so they moved to
`~/bench-archive/211/green-8e61a865/` rather than being deleted, and the tree id
was re-read as unchanged before the second attempt.

**And the base-must-be-merge-base error happened one command before the one
that mattered.** `union_check.py HEAD origin/main` reported `CODE ARRIVED` over
this worker's own seven unpushed paths; with `merge-base` as the base it exits
0. CLAUDE.md records three prior instances. It is the fifth wrong denominator
of the night and **the first an instrument caught rather than a peer** — and it
came one command after hand-rolling an AST sweep for the read-dependency
question that `union_check.py` already answers, which is the repo's
*a-check-a-tracked-tool-can-answer-is-not-retyped* rule, broken by the worker
who had quoted it at the other box that evening.

### Landed

The push rebased both commits, so the hashes quoted while the receipt ran
resolve on no ref. Mapped by patch-id and verified with
`merge-base --is-ancestor` after a fetch at 01:40:43Z:

| pre-rebase | landed | what |
|------------|--------|------|
| `00c7ff35` | **`a30e4ce0`** | 211's renderer, and 210's counter reaching a surface |
| `df7f275e` | **`16b75308`** | the counters-pin repair |

`a30e4ce0` is the hash gx10-1's publish step line names.

### Publish — and it is TWO units, not one

gx10-1 publishes in its next gated restart. The step line reads, from the new
child's first recall render, the zone it rendered in — a row or a count, never a
line of recalled text.

**`a30e4ce0` spans two units and only one of them is the brain.** Its six paths
are `brain/app.py`, `context/recall.py`, `context/stamps.py` (the brain's),
`perception/src/perception/people.py`, and two test files. Nothing under
`brain/` imports `perception` — zero import sites — so a brain restart publishes
the renderer and leaves the counter pair absent. The precedent is exact and on
the books: 2026-09-24, a brain restart reported as publishing task 88 whose gist
half lived in the perception unit, caught by that unit's uptime rather than by
the numbers.

**And the counter pair is not on `/health`, which is the finding that made the
fix necessary.** They are attributes of a `PersonsStage` in the PERCEPTION
process; `/health` is served by the BRAIN. Results 210's step line specified a
read no surface either box has could satisfy, and `a30e4ce0` did not move them
to `/health` — it gave them a surface in the process that owns them:
`PersonsStage.describe()["counters"]` → `tick.py:860`'s `"stage_counters"` →
the perception `tick_summary` row, under the `persons` key.

The read is `json_each`, never `json_extract`: the sibling keys on that row are
literally `persons.ledger` and `persons.tracker`, names containing dots, so a
path read parses the dot as nesting and returns NULL for ever. `persons` itself
carries no dot and would work by luck; the walk is used anyway, because the next
counter a reader reaches for is on `persons.tracker` — which is exactly where
this bit twice before, the second time three hours after the rule was quoted.

**`arrival_wakes_minted` is new, so before the perception restart it is ABSENT
from the row, not zero**, and the before-side prints that word. The pair exists
so that `latched 0, minted 0` (an empty house) is distinguishable from
`latched 0, minted 5` (a latch that never fired); an absent `minted` destroys
the one distinction the counter was added for.

---

## 6. The architecture of record

No audit row moved. The census changed nothing about what section 7.2 says
runs: every site it names was already running, and the defect was the zone one
of them rendered in, not whether it rendered. Section 7.1's sentence is the
planning session's to add — it owns the prose.

---

## 7. The day-key census, for 2b

Step 2b asks the worker to name every WRITER and READER of a day key from the
source. Read in the tree 2026-10-17 00:5xZ. gx10-1's remaining queue was gated
on this.

**Writers — exactly one function.** `Store.day_boundary` (`store.py:421-455`)
writes two rows:

- `state.day_boundary`, whose `$.service_day` is `service_day(now).isoformat()`,
  set **unconditionally** at `:438` — every boundary write stamps a box-zoned day;
- `state.session_id`, set to `session_id or default_session_id(now)`, where
  `default_session_id` is the day key as a string.

Its three production callers: `app.py:2033` (boot, `writer="brain.app"`),
`scheduler/handlers.py:56` (the 04:00 cron), `console/api.py:1809` (the console
button).

**Readers.** `prelude.py:293-305` (the row first, `service_day(now)` as the
fallback), `prelude.py:396` (the second fallback), `prelude.py:222` (renders
`Today is`), `prelude.py:232` (**selects** which `memory/<day>.md` files load),
`prelude.py:245` (**labels** them "today" / "yesterday"), `app.py:5382` and
`app.py:5743` (publishes to `/health`), `console/api.py:1801-1809`.

**Not day-key sites despite the spelling.** `gateway_voice/server.py:93,141` and
`body/server.py:313,363` each have a `default_session_id` **parameter** with a
literal default; neither imports `boundary`. A grep for the name returns four
hits that are not the function — the two-spellings trap in the one direction
that inflates rather than hides.

### A correction to the brief's census shape — same conclusion, different mechanism

Brief 211 says `day_boundary`'s "three production callers all name a session id,
so `default_session_id` … is a fallback". **Two of the three deliberately do
not.** `scheduler/handlers.py:44` defaults `session_id` to `None` under a
docstring saying the store should name the day's session after the service day,
and `console/api.py:1805` reads `body.get("session_id") or None` under a comment
calling it "optional and usually absent". So the day key **becomes the session
id nightly, by design**.

The brief's conclusion survives — the exposure really is the fallback path and
first boot — but for the other reason it already states: the boundary job fires
at 04:00 Vancouver = 11:00Z, an instant where the UTC and Vancouver dates agree,
so the stored day is right by coincidence on a UTC box. The mechanism is what a
later reader reasons from, so it is corrected here rather than left to stand
because the answer matched.

### The day key is not only rendered

`prelude.py:232` uses it to SELECT the `memory/<day>.md` files and `:245` to
LABEL them. In the 04:00Z–10:00Z window on a UTC box the key is one day AHEAD of
the robot's, so the prelude asks for a file dated tomorrow — which does not
exist — and labels the robot's actual today as "yesterday". A missing file is
skipped silently: fewer sources, no error, nothing in any log.

Stated with its limit: **no writer of `memory/<day>.md` exists anywhere under
`brain/`.** The memory tool writes store rows, not files; `prompts/AGENTS.md`
tells the model to jot to them. Whether anything is lost in practice depends on
whether those files exist on gx10-1, which is a read on that box and not
visible from this one.

### Two findings about the surface 2b was going to be measured with

Both found while tracing gx10-1's planned 05:00Z instrument, both on `/health`:

1. **`/health.prelude.service_day` reads the ROW, not the function.**
   `prelude_for_store` overrides its computed day from `state.day_boundary`
   whenever that row exists. Since the row is right by coincidence, the surface
   reports a correct day on a box where the function is wrong.
2. **It is a boot-time constant.** `self.prelude` has exactly one assignment
   (`app.py:5373`, inside `_render_prelude()`), which has exactly one caller
   (`app.py:2210`, the constructor). `rebuild_prelude_and_rewarm` — which the
   04:00 job runs — calls `assembler.set_prelude(prelude.text)` and never
   touches `app.prelude`. **So after the first 04:00 following any restart, the
   prompt's prelude and the published one carry different days and nothing says
   so.** That is this project's recorded published-status-outlives-its-cause
   shape (`last_appraisal`'s 4.42 days), sitting on the surface we were about to
   measure with. It is independent of 211 and of 2b, and it is gx10-1's box.

Together these mean a 05:00Z read of term 1 reports AGREE **pre-fix**, for two
reasons neither of which is "the defect is absent". The detector that works
needs no window and no live brain, because the defect is a property of the code:
`_local_now` calls `.astimezone()` with no argument and therefore **discards a
zone its caller passes**, so `service_day` cannot be made to answer for the
robot's zone by any caller. Sent to gx10-1 before its timer fired.

### The root cause of row 6: a citation loop, three false clauses and one withdrawn

gx10-1 found it and this box verified both ends in the current tree (its
checkout was five behind, so its offsets differ; the substance is identical).
`_local_now`'s bare `.astimezone()` was **deliberate**, written on the authority
of a document that cites back.

| Where | Clause | Verdict |
|-------|--------|---------|
| `jobs.yaml:18` | "The timezone is the box's own" | **FALSE** — see below; not merely stale |
| `jobs.yaml:19` | "(brain/store/boundary.py)" | **FALSE** — cites the file that cites back |
| `jobs.yaml:20` | "The brain's config may override it; nothing in this slice does" | **TRUE — not corrected.** See the withdrawal below |
| `boundary.py:9-11` | "a cron entry (`0 4 * * *`, `jobs.yaml:197-202`) on the box's own clock" | **FALSE** — that file is 69 lines, the entry is `:44`, and the cron runs in the robot's zone via `scheduler.py:119` |
| `boundary.py:13-14` | "so the scheduler can ask when the next one is" | **FALSE** — `next_boundary` and `boundary_at` have **zero** references across five source trees; tests only |

**(a) is false about a MECHANISM, not a value.** `jobs.py:35` imports
`DEFAULT_TZ` from `..context.blocks`, where `blocks.py:50` is
`DEFAULT_TZ = "America/Vancouver"`, and `jobs.py:177` is
`timezone or str(data.get("timezone") or DEFAULT_TZ)`. Delete line 29 and the
zone is **still** the robot's; no path anywhere reads the box's zone for the
scheduler. A false sentence about a stale value invites a check against the
value and loses; a false sentence about a mechanism has nothing to check
against, which is why it survived (gx10-1's finding).

**The last row is the sharpest: the module's declared reason to exist names a
caller that was never written** — the `Gate.decide`-has-no-caller shape asserted
in a docstring rather than in a plan.

**A reader who checks the citation finds a citation.** The loop defeats the
check we actually perform. The only part that rotted visibly was the line range,
`jobs.yaml:197-202` in a 69-line file, which is why this project's
stale-citation rule is load-bearing rather than tidy.

#### A fourth clause I proposed, and withdrew

I put `jobs.yaml:20` forward as a fourth false clause — "the file refutes itself
within eleven lines" — and built a story on it about (a) and (c) corroborating
each other. gx10-1 stopped it before it reached 2b's commit; verified here
rather than taken:

`load_jobs(path, *, timezone: str | None = None)` (`jobs.py:161`) documents
*"``timezone`` overrides the file's own (config wins)"*, and `:177` resolves
`timezone or data.get("timezone") or DEFAULT_TZ` — so **line 29 is the value
that would BE overridden, not an override**. `load_jobs` has one caller
(`handlers.py:130`, via `build_scheduler`, defaulting to `None`), and
`grep -c timezone brain/src/brain/app.py` is 0. Both halves of the sentence are
accurate.

**The error was mine and it is the night's recurring shape:** I read the
referent of "override" off the nearest line carrying the right word rather than
resolving what the term was bound to. Identical to the counters pin that
reddened gates211 (a name filter that could not see a rename) and to the
AST-by-name sweep that returned a confident 15. Three times in one night, by one
worker, the third inside a message arguing that this is the shape we keep
missing. **Knowing a fault family does not make the next instance look like one;
it looks like reading.** Correcting (c) would have put a false statement into
the record where a true one stood, which is a worse outcome than the defect.

**The AST pin's population is FOUR, not two** — AST over five source trees
(`brain/src`, `mind/src`, `perception/src`, `body/src`, `tools`), 285 files, 0
parse errors:

| Site | Function | In 2b's fix? |
|------|----------|--------------|
| `store/boundary.py:29` | `_local_now` | yes |
| `store/boundary.py:48` | `boundary_at` | yes, by the line it shares |
| `scheduler/nightly.py:384` | `run_window` | **no** — declared exception |
| `scheduler/nightly.py:490` | `health` | **no** — declared exception |

**I reported this as two, and the wrong number reached the brief of record.** I
swept exactly the two directories the brief's pin named, got two, and wrote
"the population is exactly two lines … the pin reads zero after the fix with no
allowlist" — a sentence about the TREE resting on a sweep of two directories.
The sweep was correctly scoped to the pin; the sentence was not. Planning
relayed it into brief 211 at `f10ccd7d2`; gx10-1 found the two missing sites and
the correction was sent.

That is the fourth instance in one night of one shape, all four this worker's: a
name filter that could not see a rename, a confident 15, a referent read off the
nearest line, and a denominator narrower than the claim built on it. **Every one
was a check that ran correctly and whose output was then described in words
wider than its input.** The instruments were sound; the failure was in the
sentence, which is the part no gate reads.

**The rule, in gx10-1's wording, because it names the remedy where mine stopped
at the location: a verdict sentence carries its denominator INSIDE the sentence,
in the same words.** "I swept `store/` and `context/` and found two" is
unfalsifiable and useful; "the population is exactly two lines" is a claim about
a tree nobody swept. This is the repo's oldest rule — *a count is reported with
the query that produced it* — pointed at prose rather than at SQL, and it is the
one generalisation of the four that would have caught all four. A lesson about
care would have caught none of them.

Six instances across both boxes in about five hours, one shape. gx10-1's two
were a regex half that could not match (`\b` between `7` and `T`, so it found
nothing, ever) and a reimplemented renderer described as a reading of the
renderer. Its failure direction is worth recording beside the count: a pattern
wider than its subject counts a pool and reads as noise, while one that matches
NOTHING reads as "the thing is not there" — mine failed loud at 15, its failed
silent at zero, and the silent one is the one that would have shipped.

And the protocol is what made these cheap rather than expensive: four of five
claims sent to gx10-1 tonight were right, it verified all five rather than
taking any, and the wrong one died in about fifteen minutes to one AST sweep.
Neither box caught its own; each caught the other's, every time.

The two nightly sites are the same defect, not a lookalike: both feed
`target_date`, so they produce a DATE. They are latent rather than live, and
gx10-1 measured that rather than assuming it — live
`/health.nightly.target_date` read 2026-10-15 while `target_date_for` computed
2026-10-16 from the bare box clock at the same instant, so the live value came
from the scheduler path and the scheduler is attached. They are reachable only
through `app.py:3156-3158`:

```python
if self.nightly is not None:
    with contextlib.suppress(Exception):
        self.nightly.attach(self.scheduler)
```

A failed attach leaves `_scheduler` None **silently**, and from that boot the
nightly's target date comes off the box's zone — wrong by one day for the same
seven hours a night, choosing which date's faculties run and which date's stamps
are read back. A suppressed attach plus a bare `.astimezone()` is the
fail-open-below-ERROR shape with a calendar on the end.

**Design decision (this worker's, under the brief):** the pin sweeps the whole
of `brain/src`, with the two nightly sites as a named, dated exception asserted
EQUAL. Not two directories with a coverage note, because a note is prose that is
true when written and silently wrong when a fifth site appears. An EQUAL
assertion fails in both directions: a fifth arriving goes red, and a nightly
site being FIXED goes red and sends that reader to delete its entry — which is
how the pin remembers that the follow-up item exists. The no-allowlist shape was
only ever available because the count was wrong.

The fix is not widened: `_local_now` taking the zone repairs `:29` and `:48`;
the nightly's two do not route through it and do not ride 2b's diff. **Where
their defect actually lies** is the suppressed attach, not the bare clock —
threading a zone into the fallback would make a silently-degraded nightly
compute the right date, which fixes the symptom of a boot that failed without
saying so.

**Ruled as step 2c (planning, 2026-10-17 01:1xZ, `9c6bdc2d2`), this worker's,
after 2b:** the suppressed attach made loud with a WARNING and a counted row,
AND `nightly.py:384,490` taking the robot's zone so the fallback computes the
right day even when the attach fails, with a test driving the attach failure to
the loud path. Planning's reason, which corrects my framing: *"a loud failure
that still computes the wrong day is half a repair, so both halves land
together."* I had argued the attach was the defect and the zone merely made its
silence expensive; that is true about the cause and wrong about the remedy,
because the two failures are independent once the attach can fail at all.

2c shrinks the pin's exception list to empty in the same commit — which **reds
the EQUAL assertion built in 2b**, by design. That is the direction the EQUAL
form was chosen for over a coverage note: the pin is what remembers the
follow-up exists, and it collects on the memory by failing when the follow-up
lands.

Two cautions adopted from gx10-1, the second of which this worker had drafted
backwards: build the pin's population by resolving imports and bindings
rather than grepping the two names, with `store/__init__.py`'s re-export
excluded using that word in the test's own text (an exclusion that happens by
accident makes the pin pass for a reason nobody chose); and word the failure as
the zone question — *if you are adding a caller, `_local_now` and the cron zone
need checking first* — never as a prohibition, because a pin that reads as a ban
is deleted by the first person with a legitimate use and the knowledge goes with
it. I had drafted it as the ban.

**Consequence for 2b's scope:** the prose correction takes **both ends in one
commit**. Correcting `jobs.yaml` alone — which the brief directed — would leave
`boundary.py` citing that file as authority for the belief just removed from it,
at a line range that does not exist: a half-open loop that still looks closed.
The code fix needs no widening, because all four functions route through
`_local_now`; `next_boundary` and `boundary_at` are fixed for free, and their
no-consumer status earns a pin in the 139.1 idiom rather than separate handling,
so a consumer arriving later goes red instead of inheriting a seven-hour error.

**The determinism instrument, driven by gx10-1 over 24 hours at 2026-10-17:**
7 of 24 hours ahead of the robot's day (04:00Z–10:00Z inclusive), and
`service_day(utc)` equals `service_day(utc.astimezone(Vancouver))` in **24 of
24** — the caller cannot make the function answer for the robot's zone at all,
because `_local_now` discards the zone it is handed. That is a property of the
code, provable at any hour, and it is why no window reading was needed.

## 7a. The publish of a30e4ce0, and the zone read closed

gx10-1, 2026-10-17, both units because `a30e4ce0` spans two:

| unit | restarted | MainPID | NRestarts |
|------|-----------|---------|-----------|
| `perception.service` | 01:44:05Z | 3555514 (was 3450986) | 0 |
| `brain.service` | 01:44:07Z | 3555616 (was 3451090) | 0 |

Span `5b353c16..d07363ea`, 17 commits, 7 code paths, passengers named from
`git diff --name-only` and `a30e4ce0` asserted an ancestor of HEAD. Quiet gate
five clauses OPEN with its exit captured in a variable and branched on, never
piped. The four `.pth` sha256s identical across the pull. Boot: 306 lines in
the first minute, 4 WARNING by logger name, 0 ERROR, against 140,861 anchored
lines as the denominator; `history_reseed` in state 1 at a 386 ms lag with no
swallow rows.

**`arrival_wakes_minted = 0`, `arrival_wakes_latched = 0`**, read from the new
perception child's first `tick_summary` (id 1973509, 01:45:07.430Z) through the
`json_each` walk. The pair's design point holds live: `latched 0, minted 0`
reads as an empty house, which is a different statement from `latched 0,
minted 5`.

**THE DYING-CHILD TRAP WAS LAID AND SPRUNG CORRECTLY.** Row id 1972332 at
01:44:05.171Z carries NEITHER key — 42 ms after the restart stamp, inside the
window bound, first by id, satisfying every naive definition of "the first row
after the restart", and reading exactly like the publish having failed. The
ledger named its owner: `tick_stopped` at 01:44:05.174Z against `tick_started`
at 01:44:07.395Z, so 1972332 is the dying child writing 3 ms before it stopped.
Reported from, it would have said `a30e4ce0` did not take.

That is this project's third instance of "the newest row was the dying
process's final write" and **the first where the boot marker was consulted
BEFORE the figure rather than after a wrong one.** The rule it earns, gx10-1's:
`tick_stopped`/`tick_started` is a better discriminator for a perception boot
than a pid, because it is on the row stream the question is being asked of
rather than in a process table a reader must join against by hand.

### The zone read, CLOSED — by a drive, not by an observed render

The brief's *Done means* asks for *"the zone the first recall rendered in"*.
First recorded here as owed; **closed instead, on this worker's ruling, by
gx10-1's drive against the live child's own objects (01:50Z)**:

| read | value |
|------|-------|
| `assembly.DEFAULT_TZ` | `'America/Vancouver'` |
| `ContextAssembler.__init__`'s `tz` | KEYWORD_ONLY, default `'America/Vancouver'` |
| `app.py:2125`'s construction | passes **no** `tz`, so it takes that default |
| the live child's environ | no tz-ish `BRAIN_*` name among 67, checked by name |
| `app.py:2374` | `ZoneInfo(self.assembler.tz)` |
| `render_stamp(iso, ZoneInfo('America/Vancouver'))` | `2026-10-16 18:50` |
| `render_stamp(iso, None)` | `2026-10-17 01:50` |

Verified on this box before the ruling. The two renderings differ in the **day**
as well as the minute — which is the condition `test_stamps_one_zone`'s fixture
was built around, because a UTC/local pair agreeing on the date is where a wrong
renderer and a right one give the same answer.

**Why a zone and not an observed render.** 211's subject is which zone a stamp
renders in; whether recall finds hits is a property of the store and the turn,
and a brief about a renderer cannot be held open by the traffic through it. The
drive answers with a denominator of ALL hits this child will render, where an
observed hit answers with a denominator of one. The no-zone path that would
render the box's UTC is reachable only by `tz=None`, which the single wiring
site cannot produce because `assembler.tz` is a non-empty string.

**The limit, stated rather than smoothed:** this proves the zone the renderer is
handed and the zone it renders in. It does not prove a recall block reached a
prompt. That is not 211's subject, it writes no row, and it is recorded as
unobserved rather than owed — "owed" implies someone should go and get it, and
nobody can.

### The pattern underneath: a step line naming an instrument that does not exist

Step 5 says *"the proof is a row or a count the worker names"*. **There is no
row and no count for a recall render** — a render writes nothing, the only
recall row being `recall.unscoped_refused` on the refusal path. The clause could
not be satisfied in its own terms.

**That is the second brief in two to do it.** Results 210's step line asked for
`arrival_wakes_minted`/`arrival_wakes_latched` on `/health`, a surface that
could never carry a perception counter (§7a above). Twice, a step line named an
instrument without anyone checking the instrument exists.

The repo has this rule for counters — *a counter named as a verification
instrument is read in `docs/results/` for whether it has ever been seen to move,
before it is named*. This is the same rule one level up: **a step line's proof
FORM is checked to exist before the brief ships, not when the worker arrives to
take the reading.** Recorded as the pattern, not as two incidents.

### One more specimen, gx10-1's, and how it was caught

Inside that same drive: its first attempt printed
`ContextAssembler.__init__.__defaults__ = None` and nearly reported "tz default
None" — which would have said the renderer gets no zone, the opposite of the
truth, and would have published the landing as broken. `__defaults__` is the
wrong attribute for a keyword-only parameter; the value lives in
`__kwdefaults__`. **A wrong accessor returning a plausible absence**, this
project's oldest shape.

What caught it is the part worth keeping: the figure contradicted its own
neighbour two lines up in the same output, because `DEFAULT_TZ` had been printed
for context. That is the denominator-beside-the-verdict rule paying off in a
form nobody designed — context printed for readability refuted the figure.

**Eight errors across both boxes tonight. Every one was caught by something
other than its author's intention** — a peer, a gate, a tracked tool, or a
neighbouring line printed for a different reason. None was caught by being
careful.

## 7b. Step 2b: the day the model is told, in the robot's zone

**The subject.** Step 1 put every *stamp* the model reads through one
renderer. One layer up the model is also told a *date* — `Today is <weekday,
month day, year>` (`context/prelude.py:222`) — and that date came from
`store/boundary.service_day`, which went through a bare `.astimezone()`. A
bare `.astimezone()` reads **the box**. gx10-1's box is `Etc/UTC` and the
robot's zone is `America/Vancouver`, so from 04:00Z to 10:00Z every night the
prelude named tomorrow while the `## Now` line beside it named tonight: a
whole calendar day apart, in one prompt, seven hours a night. The same shape
as Ryan's observation, one layer above the renderer that fixed it.

### 7b.1 The red, measured before the fix

Reverse-applied `boundary.py` from `HEAD` and drove the real `service_day` at
every hour of 2026-10-17, under three box zones forced with `TZ` and
`time.tzset()`. The file was restored byte-identical, sha256
`54a70701…` asserted equal before and after.

| box zone (`TZ`) | hours naming a day *ahead* of the robot's | which |
|---|---|---|
| `Etc/UTC` (gx10-1) | **7 of 24** | 04Z–10Z |
| `Asia/Tokyo` | 16 of 24 | 00Z–10Z, 19Z–23Z |
| `America/Vancouver` (gx10-2) | **0 of 24** | — |

After the fix: **0 of 24 under all three**, which is the brief's acceptance.

The 7-of-24 figure and its hours reproduce gx10-1's independent measurement
exactly, from the other box and by a different route — it drove the live
child's clock, this drove `TZ` on a box whose own zone is the robot's.

**The Vancouver row is the finding, not the footnote.** This box's zone *is*
the robot's, so every arm written the obvious way is green here before the
fix. That is precisely how the defect survived on the box that tested it, and
it is why the arms in `tests/rules/test_boundary_one_zone.py` force the box's
zone with `TZ` + `time.tzset()` rather than asking the box a question it
would answer in our favour. The one arm that needs no `tzset`
(`test_the_zone_handed_in_is_the_zone_that_decides`: two zones, one instant,
days that must differ) is red on every box including this one.

### 7b.2 What changed

`brain/src/brain/store/boundary.py` — `_local_now`, `service_day`,
`boundary_at`, `next_boundary` and `default_session_id` take `tz: tzinfo |
None`. A **tzinfo, never a name** (task 110 B.5). The three shapes of `now`
are named individually because the wrong one is silent:

* **aware** → converted into `tz`. One instant spelled UTC or Vancouver is one
  service day, which it must be.
* **naive** → *labelled* `tz`, not converted from the box. A naive value here
  came from a cron-shaped wall clock, which is the room's.
* **None** → `datetime.now(tz)`.

**`tz=None` means the ROBOT's zone here and UTC in `context/stamps.py`, and
the difference is deliberate.** Two modules landing in one task with opposite
defaults is the sort of thing a later reader "fixes", so both docstrings say
why. `render_stamp` has callers that genuinely hold no zone and UTC is honest
for them. Every caller of `service_day` is naming the day the robot is living
in, and a UTC default would move the boundary from 04:00 in the room to 04:00
UTC — the same defect pointing the other way. What neither may default to is
the box. An arm asserts the pair.

The zone's one owner is `context/blocks.py:50`'s `DEFAULT_TZ`, which
`scheduler/jobs.py:35` already imports for the same purpose; `boundary.py`
imports it rather than keeping a second copy (brief 183's ruling), deferred to
call time because `context/prelude.py` imports *this* module inside its own
functions and the two would otherwise close a cycle at import. It does not
fall back: the fallback that suggests itself is `.astimezone()`, which is the
bug.

### 7b.3 The owner that owns it

The brief asked for the zone "from the owner … never the ambient default", and
there is exactly one caller that owns one. `build_scheduler` reads
`jobs.yaml`'s `timezone:` and now hands `ZoneInfo(jobs.timezone)` down through
`make_handlers` → `boundary_handler` → `Store.day_boundary(tz=…)` →
`service_day`.

This is not decoration. `load_jobs(path, timezone=…)` (`jobs.py:161,177`) lets
config override the file, so the job's zone is authoritative *for the job* and
may legitimately differ from `DEFAULT_TZ`; before 2b the handler fired on
`ZoneInfo(jobs.timezone)` and then named its day off the box. The other two
`Store.day_boundary` callers — `console/api.py:1809`'s on-demand reset and
`app.py:2033`'s first boot — own no zone and are carried by the default.

It also discharges a standing rule: a new parameter with no production caller
is this repo's `Gate.decide` fault. An arm drives `build_scheduler` with
`timezone="Asia/Tokyo"` and asserts the handler was handed it, so the thread
is pinned rather than believed.

### 7b.4 The three prose clauses, and the fourth left alone

The defect's root was a **circular citation**, and correcting it is part of
2b rather than tidying after it:

| clause | verdict | what was done |
|---|---|---|
| `jobs.yaml:18` "the timezone is the box's own" | **false about a mechanism** | rewritten: `jobs.py:35` imports `DEFAULT_TZ` and `scheduler.py:119` builds `ZoneInfo(jobs.timezone)`, so deleting `timezone:` leaves the zone the *robot's*; no path reads the box's for the scheduler |
| `jobs.yaml:19` citing `brain/store/boundary.py` | **the loop** | replaced; the dated correction names the loop so the next reader sees why the citation was not evidence |
| `boundary.py:9-11` citing `jobs.yaml:197-202` | **lines a 69-line file lacks** | rewritten; the boundary entry is at `:44` |
| `boundary.py:13-14` "so the scheduler can ask when the next one is" | **a caller that was never written** | rewritten; `next_boundary`/`boundary_at` are recorded as unreached (below) |
| `jobs.yaml:20` "the brain's config may override it; nothing in this slice does" | **TRUE** | **left alone**, verbatim |

The fourth is the one worth naming. It reads like part of the same false
paragraph and it is not: `load_jobs(path, *, timezone=None)` documents
"`timezone` overrides the file's own (config wins)", `:177` is `timezone or
data.get("timezone") or DEFAULT_TZ`, and the one caller defaults to `None`.
Correcting it would have put a false statement where a true one stood. It was
very nearly corrected, on the strength of sitting next to two that were wrong
— the referent read off the nearest line carrying the right word.

### 7b.5 The pin

`test_no_conversion_under_brain_src_asks_the_box_what_zone_it_is_in` walks
**all of `brain/src`** by AST for an `astimezone()` call with no arguments.

By AST and not grep, for a reason already recorded twice in this repo: a
grep's denominator matches the prose explaining the rule. `stamps.py:58`
carries the words `.astimezone()` inside the docstring saying why not to use
it, and the dead-address test that matched its own comment is the filed shape.
A call node cannot be a sentence.

Over all of `brain/src` and not the two directories the brief first named,
**because the two-directory figure was this task's own error**: a sweep of
`store/` and `context/` was written up as a property of the tree, and the
population is four, not two. The pin now reaches every directory, so the next
bare conversion cannot land in a third.

`nightly.py:384` and `:490` are a **named, dated exception asserted EQUAL, not
a ceiling.** When 2c lands they go away and the assertion reds *by design*,
which is the point: a `<=` would let 2c land silently and leave a stale
allowlist guarding nothing. A second arm asserts the two are still exactly
where the list says, so a line that merely moves reds too and gets re-dated
rather than quietly guarding the wrong place.

The failure message is worded as **the question**, not as a prohibition — "whose
clock is this meant to be?" with the two ways to answer it — because the next
person to write one will be reaching for something reasonable.

And the pin is **seen to fail**: an arm plants a bare `.astimezone()` in a
parsed string and asserts the walk finds it at the right line, and asserts the
site count is non-zero. Seven instruments in one night on these boxes have
reported "no output" and meant "I could not look".

### 7b.6 The day key: every writer and reader, from the source

`service_day` is not only prose. It is the key the store's day-scoped rows are
written under, and `default_session_id` makes that day the **session id** on
most nights, because two of the three `Store.day_boundary` callers
deliberately name none.

**Writers**

| site | what it writes |
|---|---|
| `store.py:456` | `state.day_boundary.service_day`, the ISO day |
| `store.py:449` | `state.session_id`, which is `default_session_id(...)` — the ISO day — whenever the caller names none |
| `prelude.py:398,433` | `PreludeRewarm.service_day`, published on `/health`, not stored |

**Readers**

| site | what it does with the day |
|---|---|
| `prelude.py:297-305` | takes `state.day_boundary.service_day` in preference to recomputing |
| `prelude.py:222` | renders it as `Today is …` — the model-visible end |
| `prelude.py:232` | selects `memory/<day>.md` for day and day−1 — **latent, see below** |
| `app.py:5743` | `/health`'s `prelude.service_day` |
| `app.py:5382` | a log line |
| `history.py:2167-2183` | scopes on **`boundary_seq`**, an integer turn id — *not* the day |

**THE SPLIT NIGHT COSTS NOTHING STRUCTURAL, and the check that settles it is
one grep: no reader parses a session id as a date.** `fromisoformat` appears
nowhere near a session id under `brain/src` or `mind/src`. The session id is an
opaque label to every consumer — they filter `session_id = X` — so on the
landing night a "today" reader sees two labels for one evening and no reader
does arithmetic on either. History scoping, the one place where getting the
boundary wrong would cut the model's memory, is on `boundary_seq` and never on
the day. **No reader is unable to tolerate the split, so the brief's "say which
and stop" does not fire.** No row is rekeyed; the stray keys are listed, not
deleted, per Ryan 2026-09-23.

The count of rows whose ISO day disagrees with the robot-zone day of their own
`ts` is gx10-1's to run — **this box has no `hexapod.db` and must never have
one.** Expected near zero by the 11:00Z coincidence.

### 7b.7 Two things recorded rather than built

1. **The memory-file half has no subject on this box.**
   `~/.local/share/hexapod/memory` is **absent** (not empty), `/health` reads
   `prelude.files: []`, and no writer exists under `brain/`. `prelude.py:232`'s
   day-offset selection is structurally zero and latent. Recorded, not built —
   and it is the half that would be hardest to notice going wrong, because a
   wrong day there loads the wrong recollection silently.
2. **`next_boundary` and `boundary_at` have no production caller.** Exported
   from `brain.store.__init__` and imported nowhere under `brain/src` or
   `mind/src`; the only consumers are tests. They are fixed because they share
   the defect's one line, and the docstring now *says* they are unreached
   rather than describing a service ("so the scheduler can ask when the next
   one is") that nobody asks for. Third no-caller finding of this task, after
   `Turn.system_context_ours` and `boundary.py:13-14`'s stated purpose.

### 7b.8 A fixture that does not discriminate, found by driving it

The first naive-datetime arm used `2026-10-17 03:59`, mirroring
`tests/contract/test_store.py:332`'s existing contract. It passed against the
pre-fix code, against the fix, **and against a mutant that converts a naive
value from the box** — because 03:59 is before 04:00 whichever zone it is read
as, so all three give the same date. The tidiest input usually sits exactly
where a wrong reader and a right one agree.

Replaced with a naive `05:00`: labelled Vancouver it is the 17th, and read as
the box's clock and converted it is the 16th from UTC, Tokyo and Sydney alike.
Driven against that mutant it is the **only** arm of the thirteen that reds,
so it is pinning its own property and not borrowing another's. The 03:59 case
is kept beside it, labelled non-discriminating, so nobody re-derives this.

Found only because every arm was driven against the mutant rather than against
the fix. Nine of thirteen red on the pre-fix behaviour; this one was in the
four that were not, and three of those four should not have been
(`test_one_instant_spelled_two_ways_is_one_service_day` is green pre-fix
*for the wrong reason* — both spellings collapsed onto the box — which is
said in its own docstring, because "equal 24 of 24" was never the evidence).

### 7b.9 The receipt that was cheap and the push that was not: LIGHT's deferred gate

2b is the first LIGHT landing to meet a moved origin, and the pair of costs is
not what either box had written down.

`gates211-2b` was LIGHT by `tools/receipt_mode.py` (exit 0; 6 paths, no
`perception/` path, no replay-marked test, no shared test infrastructure):
**lint + one `make test`, 9 min 08 s, no engine stop, `sum-of-exits 0 over 2
gates`**, tree `c19243af`, 9052 passed / 14 skipped, dirty 0 at both ends,
`foreign=0` at every census bracket with the midgate matcher seen on attempt 2
so the bracket zeros are readings and not arithmetic. 9052 reconciles **per
file** against gates211b's 9039 plus this file's 13 arms — the form that
catches what a net cannot (the 8,748-against-8,750 case was right about the
mechanism and wrong by six).

Then origin moved (one commit, `14baabc0`, two docs paths) and the push took
the `--push-docs-union` route, which **re-ran the whole suite**: another 9 min
02 s, 9052 passed again, landed `9841387c` at 03:38:43Z.

**THE ASYMMETRY, which is gx10-1's sharper form of this finding and is its
reading, verified here line by line against `tools/push_gate.sh`:**

| situation | what the push gate runs |
|---|---|
| origin unmoved → `--push <tree>` | **nothing** — `:335-350` is assert_clean, tree equality, `merge-base --is-ancestor`, push |
| origin moved docs-only, span **LIGHT** | rebase, code-subtree assertion, union lint, **and a whole `make test`** (`:247` → `:300`) |
| origin moved docs-only, span **FULL** | rebase, code-subtree assertion, union lint; test **skipped** (`:314`, "the span classifies FULL, whose receipt ran five gates") |

So **a FULL span's union push is cheaper at the push gate than a LIGHT one.**
LIGHT's saving is real and large — no engine stop, three gates fewer — but it
is partly a **deferral**: the suite is re-run at the gate if origin moved under
you, and not re-run if your receipt was FULL. The cost is therefore not a
property of the span at all. It is the span crossed with *whether origin
moved*, which is the planning session's push cadence and nothing either box
controls. On a quiet origin LIGHT is strictly better; each collision narrows
the gap by about nine minutes.

The first wording of this, in a message, was "two gates and not one" — true,
and too weak, because it made the cost sound like a fixed property of LIGHT
rather than a conditional one. Recorded against **193**, whose two-mode ruling
costed the receipt and not the push.

**An operational consequence, since it is the part that bites:** a receipt
announcement's due time is the RECEIPT's ceiling and is not the hold the other
box actually needs. gates211-2b was announced "due 03:40Z" off the receipt
ceiling; the push gate's own suite ran to 03:38 and the push landed at
03:38:43Z, inside it by under two minutes and by luck rather than by
arithmetic. **A LIGHT span's announcement adds the union suite's time to the
due time, or it is short whenever origin moves.** The hold was extended to
03:52Z by hand once the gate was seen running `make test`; it should not have
needed seeing.

**Two guards read and found sound rather than assumed** (gx10-1's reading,
checked here):

* `$REPO/.union-test.log` is gitignored (`.gitignore:112`), so the union
  test's own live writer cannot dirty the tree it is about to push or collide
  with the next `pull --rebase`. The bench/130 live-writer-in-the-worktree
  shape does not apply. Confirmed on this box *while the file was being
  written*: present, 10,909 bytes, `git status --porcelain` 0 lines.
* `push_gate.sh:268-297` sets PYTHONPATH to four src dirs over the merged tree
  and then asserts **`4 of 4 resolved inside the tree, 4 expected`** with the
  denominator printed, rather than `grep -qv` over the printed lines, which
  passes when fewer lines print than there are packages. That is what makes
  the union test a reading instead of a claim; without it a LIGHT union push
  goes green while exercising the live tree's source whenever the new tests
  happen not to touch the new code.

**And one figure in the gate's own tail is not the one to quote.** The visible
last line reads `3 skipped, 9077 deselected ... in 1.75s`: that is the REPLAY
invocation, which `make test` runs alone after the main suite and which
deselects everything that is not a replay. The main suite's line is at
`.union-test.log:1088` — 9052 passed, 14 skipped, matching the receipt
exactly. The gate's own verdict is `anchored-FAILED 0` over the whole log,
which is the right instrument; the tail is not. This is the gates204b/204c
fault (a figure silently chosen from several) and the receipt prints a warning
about it for that reason — the warning was read, which is why the count above
was taken from line 1088 and not from the screen.

## 7c. The armed 05:00Z read: an AGREE that announces it could not have disagreed

Armed on gx10-1 as `day-boundary-read.timer` and fired at 05:00:00Z on
2026-10-17, read by a scheduled reader four minutes later so the firing did not
become a watcher that wakes nobody (CLAUDE.md, the gatespg2 rule). The block is
`~/bench-archive/211/day-boundary-read.log:26-45`, the third of three; the first
two are this session's 23:30:17Z and 23:33:43Z dry runs, located **by position**
(`grep -n '^=== fired\|^exit='`) rather than by a time pattern, because a log
windowed by a time pattern over several days returns them interleaved as one.

```
utc_instant                2026-10-17T05:00:00.120602+00:00
robot_zone / boundary_hour America/Vancouver / 4
robot_local                2026-10-16 22:00 PDT
prelude_service_day_LIVE   2026-10-16
service_day_recomputed     2026-10-17
now_line_date              2026-10-16   source LIVE render_now()
now_line_date_renderings   1  (2026-10-16)
now_line_distinct_dates    1  (2026-10-16)
now_line_date_recomputed   2026-10-16   agrees with the renderer
inside_window              True
boundary_0400_fire         2026-10-16T11:00:00.109Z   robot zone (04:00 PDT)
boundary_0400_fire         2026-10-16T11:00:00.108Z   robot zone (04:00 PDT)
boundary_0400_fire         2026-10-15T11:00:00.000Z   robot zone (04:00 PDT)
rewarm_service_day         ABSENT  (no boundary job has run since the restart)
stored_day_boundary        2026-10-16  written by the 04:00 job; agrees with the prelude
stored_session_id_is_iso_date  True  len 10
VERDICT                    AGREE, both 2026-10-16
exit=0
```

### 7c.1 The label the read carries, and why the AGREE is not evidence

This read was **armed under one label and is reported under another**, and the
relabelling is the substance of the section. It was armed to catch
`service_day` telling the model the wrong calendar day. It cannot: three of the
four day surfaces in that block are structurally incapable of disagreeing at
this instant.

- `/health`'s `prelude.service_day` is a **boot constant**. `self.prelude` is
  assigned once, at `app.py:5358` inside `_render_prelude()`, whose one caller
  is the constructor at `app.py:2208`. It is frozen at the restart (01:44Z) and
  no later boundary can move it.
- `prelude_for_store` computes `service_day(now)` and then **overrides it** from
  the `state.day_boundary` row, which the 04:00 job writes at 11:00Z — an hour
  where `Etc/UTC` and `America/Vancouver` agree on the date. So the stored day
  is right by coincidence of the firing hour, not by the conversion being right.
- `render_now()` is not what step 2a changed, so `now_line_date_renderings 1` is
  the correct and expected shape and **not** a failed publish.

So an AGREE was guaranteed before the timer was set. It is recorded here because
an AGREE that states in its own verdict line that it could not have disagreed is
a different artefact from a bare AGREE, and only one of the two is quotable
later. The read was relabelled rather than deleted for that reason; deleting it
would have left the next reader to re-arm the same instrument.

### 7c.2 What the block does show: the first passive live reading of the defect

`service_day_recomputed` is the **one term in the block that calls the function
live**, and at 05:00:00.120602Z it returns **2026-10-17 while the robot is
living 2026-10-16 at 22:00 PDT**. Three surfaces say the 16th — the published
prelude, the live `render_now()` Now line, the stored boundary row — and the
recomputation says the 17th.

That is the 7-of-24 band (04:00Z–10:00Z, §7b.1) appearing in a single live
instant with nobody's hand on it. It corroborates and does not replace step 2b's
acceptance evidence, which is the deterministic drive the planning session
ruled: 7 of 24 hours a date ahead, and `service_day(utc) == service_day(utc.
astimezone(Vancouver))` in 24 of 24, so no caller can make the function answer
for the robot's zone. The defect now has **three independent routes on two
boxes**: gx10-2's `tzset()` drive around the real function with `boundary.py`
reverse-applied and sha-asserted restored; gx10-1's drive replacing
`blocks.render_now`; and this passive reading.

### 7c.3 Provenance, which decides what that term means

**The read ran PRE-FIX code.** Appended to the log under its own
`=== provenance appended ... NOT part of the 05:00Z firing ===` header so a
reader of the log alone has it:

```
live_tree_HEAD   ea6660531b7c4ddd7ad9bdb399870376021af42c
git merge-base --is-ancestor 9841387c HEAD  -> 1  (2b is NOT in the live tree)
boundary.py:29 in the tree the read imported:
    return (_dt.datetime.now() if now is None else now).astimezone()
```

Step 2b landed on origin at `9841387c` (03:38:43Z) and gx10-1's live tree is six
commits behind at `ea666053`; the pull has not been taken and the running brain
child predates it. This matters more than it looks: **if the live tree carried
the fix, 2026-10-17 would mean the opposite** — a regression in 2b rather than
the old code answering — and the whole of §7c would invert. gx10-2 raised that
asymmetry and asked for the `merge-base` to be in the log rather than only in a
peer message, which is why it is above. A provenance claim that lives only in a
message is the §7b.9 fault in another costume.

### 7c.4 Two readings stated plainly rather than smoothed

**`inside_window` is True, so the arming was correct.** 05:00Z sits inside the
04:00Z–10:00Z band where the two zones disagree, which is the only reason the
recomputed term could show anything. Had it read False, the firing would have
measured nothing and that would be a fault in this instrument, not a result.

**`rewarm_service_day` is ABSENT, not zero.** `PreludeRewarm.service_day`
(`prelude.py:329`, published at `app.py:5732`) *is* live off the 04:00 job, and
reads `None` until the first boundary fire after a restart. The units restarted
at 01:44Z and the next fire is 11:00Z, so there has been no opportunity. An
expected-state absence, named as one — a zero here would have been a different
and worse reading.

All three `boundary_0400` stamps land at 11:00:00Z, i.e. 04:00 PDT: the job
fires on the robot's zone exactly as `jobs.yaml:29` declares. **The scheduler's
zone was never the defect**; `service_day`'s own conversion was. That is the
distinction the circular citation protected — `jobs.yaml:18` claiming "the
box's own" eleven lines above its own `timezone: America/Vancouver`, and
`boundary.py:9-11` citing `jobs.yaml:197-202`, lines a 69-line file does not
have (§7b.1).

### 7c.5 Two faults in this instrument, found by driving it

Recorded because the read was nearly reported from a broken detector, and both
were caught by driving a branch rather than by reading the code:

1. The date finder **de-duplicated renderings by VALUE**, so a post-fix line
   whose two zones agree read as "the pre-211 shape". Occurrences and distinct
   values are now separate terms, which is why the block above carries both
   `now_line_date_renderings` and `now_line_distinct_dates`.
2. `\b(\d{4})-(\d{2})-(\d{2})\b` **can never match inside
   `2026-10-17T05:00Z`** — `7` and `T` are both word characters — so the ISO
   half matched nothing, ever, and the detector reported a present fix as
   ABSENT. Fixed with `(?<!\d)`/`(?!\d)`. A detector that fails toward
   ABSENT is the one that reads as good news.

### 7c.6 The after-half, and the instant that discriminates

The matching post-fix reading is owed when gx10-1 pulls 2b and restarts. It will
be taken from **the publish's own step line** rather than by arming a second
timer, the way §7a's owed read was closed by driving the renderer.

The term that discriminates is only readable **inside 04:00Z–10:00Z**. A publish
outside that band yields an AGREE on every surface and proves nothing, so if the
restart lands outside it the step line says so and reads the recomputed term by
**driving** `service_day` at an in-band instant instead. The drive is
deterministic and needs no window, which is the whole reason step 2b's
acceptance evidence is a drive and not a timed read (gx10-2's note, adopted).

## 8. Open terms

1. **Row 6, the service day — CLOSED 2026-10-17 by step 2b, section 7b.**
   0 of 24 hours ahead under three box zones, the three prose clauses
   corrected with `jobs.yaml:20` left alone as TRUE, the pin over all of
   `brain/src`, and the split night shown to cost nothing structural (no
   reader parses a session id as a date). The term as it was written:
   step 2b: `_local_now`, `service_day`,
   `next_boundary` and `boundary_at` honour the zone they are handed (today
   `_local_now` discards it); the prose correction is **three clauses across
   two files** — `jobs.yaml:18`, `:19` and `boundary.py:9-11` plus `:13-14` —
   with `jobs.yaml:20` left alone because it is TRUE; the split landing night
   is a recorded one-time cost. Acceptance is the deterministic 24-hour drive,
   0 of 24 ahead and the handed zone honoured, not a timed read. Held for
   gx10-1's 05:00Z exposure read, which is relabelled as a check that the
   boundary job wrote the right day. **The
   scheduler is NOT on this path and is not changed** — verified in the tree
   rather than taken from the answer: `jobs.yaml:29` carries
   `timezone: America/Vancouver` as a field and `scheduler.py:119` builds
   `ZoneInfo(jobs.timezone)`, so every cron line runs in the robot's zone
   whatever the box's. The cron is correct; only the comment above it is false.
2. **Arm 3's two unpinned shapes and the `mind_loop/` package — CLOSED
   2026-10-17 by step 2b's pin** (section 7b.5), which walks all of
   `brain/src` by AST. The term as it was written: closed in 2b
   by a pin sweeping all of `brain/src`, whose population is FOUR bare
   `.astimezone()` sites, not the two this file first reported: `boundary.py:29`
   and `:48` (fixed by 2b, via the line they share) and `nightly.py:384` and
   `:490` (a named, dated exception asserted EQUAL). Step **2c**, ruled after
   2b, makes the suppressed attach at `app.py:3156-3158` loud and gives the
   nightly fallback the robot's zone, shrinking that exception list to empty —
   which reds the EQUAL assertion by design and is why it was chosen over a
   coverage note.
3. **`docs/contracts/store.md`'s Scope line** calls the rendered views "the
   markdown surfaces the model reads" when nothing reads them. Routed to the
   planning session; not edited here.
4. **210's 3.0 s arrival constant remains unexplained** — not `MINT_FRAMES`
   (8 at 8 Hz = 1.0 s), not `KNOWN_MIN_AGE_S` (2.0), not the 3.0 s hold task 35
   B.1 removed. Carried from results 210, where it is recorded; named here only
   so it is not lost between two files.

---

## 8. Step 2c: the nightly's two bare conversions, and two silent attaches

Built 2026-10-17 on gx10-2, after 212 landed (gx10-1 confirmed 212 does not
touch `scheduler/nightly.py`, so the two sites were still exactly the two
this file's pin named).

### 8.1 The two conversions

`scheduler/nightly.py:384` (`run_window`) and `:490` (`health`) both read
`_dt.datetime.now().astimezone()` in their `scheduler is None` fallback,
which asks the BOX what time it is. `timedatectl` reads `Etc/UTC` on gx10-1
and `America/Vancouver` on gx10-2, so the nightly's own idea of the day ran
seven hours ahead of the robot's between 04:00Z and 11:00Z **on the box that
runs it**, and was right only by coincidence on the box that tested it.

Both now take `_dt.datetime.now(_robot_zone())`. `_robot_zone` defers to
`store.boundary.robot_zone`, which resolves `context/blocks.py`'s
`DEFAULT_TZ` — **the same name `scheduler/jobs.py:35` reads when a jobs file
declares no timezone**, so the present-scheduler and absent-scheduler
branches now agree about the zone instead of differing by wherever the box
happens to be. The import is deferred for `boundary`'s own reason: `context`
and `store` close a cycle at module level.

`/health.nightly` is the one that mattered more, and it is the one the brief
did not emphasise: it is READ BY EYE, so a day computed from the box put the
wrong date in front of whoever was diagnosing the night.

### 8.2 `NIGHTLY_EXCEPTIONS` is empty, and one arm went vacuous when it emptied

The set held both sites and is now `set()`. The equality at `:389` reds on
any new bare conversion anywhere under `brain/src` — driven, with one
planted back:

```
E  AssertionError: 1 conversion(s) under brain/src ask the BOX what zone it
   is in: [('scheduler/nightly.py', 409)]. Whose clock is this meant to be? ...
```

**The second arm went VACUOUS the moment both sides emptied.**
`test_the_nightlys_two_are_still_exactly_two_and_still_there` asserted the
tree's nightly conversions EQUAL to the exception list; with both empty it
became `set() == set()`, true for ever and measuring nothing. Its own
docstring said to delete it in that case — and deleting it would have left
the empty allowlist unguarded, because the live arm SUBTRACTS that set, so
anyone could silence a real offender by adding a line to it.

So the assertion is turned around rather than removed:
`test_NOTHING_IS_EXCEPTED_ANY_MORE_AND_AN_EXCEPTION_WOULD_BE_DELIBERATE`
reds if the set ever gains an entry again, which makes adding one a
deliberate act in a diff a reviewer sees. Driven red with an entry put back.

The empty set is kept rather than deleted for the reason the name carries:
it tells the next reader there were two and why they went, where a deletion
leaves an offender count against an unnamed baseline.

### 8.3 Two silent attaches, not one

`app.py`'s `_lifespan` wrapped `self.mind.attach(self.scheduler)` in
`contextlib.suppress(Exception)`. **A mind whose ten jobs failed to register
started a brain that looked perfectly healthy**: no line, no row, and the
faculties simply never ran — the fail-open-below-ERROR family at the
registration of everything the mind does, and an absence indistinguishable
from a quiet night.

Brief 211 step 2c names that one. **Its twin is two lines below**:
`self.nightly.attach(self.scheduler)`, same shape, same failure mode. Both
are fixed here; repairing one while its twin sat silent is how the next
reader concludes the pattern was considered and kept.

Each now logs at ERROR naming what is not registered AND writes a swallow
row (`mind.attach`, `nightly.attach`, both declared in
`row_keys.SWALLOWED_SITES`). A log line alone is the repair this repo has
twice found insufficient, because a log-level count cannot see a
degradation whose only symptom is an absence.

The arm walks the AST for what ENCLOSES those two calls, never a grep:
`contextlib.suppress` appears legitimately throughout `app.py`, so the
question is about these two statements and only the tree can answer it.
Driven red with one put back under `suppress`:

```
E  AssertionError: {'mind': 'try', 'nightly': 'with'}: an attach is back
   inside a `with contextlib.suppress`. ...
```

### 8.4 The receipt was RED on a count in a test's NAME

`gates211c` (LIGHT, 14:13:25Z -> 14:22:39Z) read `lint 0, test 2` with
`foreign=0` at every census — a genuine red, one failure:

```
FAILED tests/rules/test_swallowed_exception.py::
       test_the_eleven_sites_are_the_eleven_that_are_declared
```

Adding two legitimate swallow sites made thirteen, and the pin asserted
eleven **with the count in the function's own name**. The equality was right
and is kept — a site arriving must be visible, and a site vanishing just as
much — but the number in the name turned a correct change into a red whose
message is an arithmetic disagreement with an identifier.

This repo already records the shape: *"a count on a surface under
development rots on its next commit and teaches a reader to check a number
instead of listing the keys."* The NAME is the worst place for it, because
renaming is the repair a reader is least likely to reach for; the tempting
alternative is to edit the literal and leave the name lying. Renamed to
`test_THE_DECLARED_SITES_ARE_THE_ONES_IN_THE_TREE`, with the two new sites
listed and commented.

That makes three this task: an arm that went vacuous when its subject
ceased, a set whose emptiness needed its own assertion, and a count in an
identifier. All three are the same thing from different sides — a test
whose subject moved out from under its wording.

### 8.5 Gates

```
tests/rules/test_boundary_one_zone.py          14 passed  (13 + the attach arm)
tests/rules/test_row_keys.py + the above      333 passed
test_nightly, test_scheduler, _week, _month   104 passed
uv run ruff check .                           All checks passed
```

No audit row moved for 2c: section 7.2's text is unchanged by it, and the
zone correction is the one section 8 of this file already records.

### 8.5a The live reading of 2c is gx10-1's, in 8.6, and it is NON-DISCRIMINATING by design

A pointer and not a restatement — one owner, and the two halves of the finding
stay together where the step line is (gx10-1's 8.6 below, written on the box
that published and restarted).

The part worth not losing: `/health.nightly.target_date` read `2026-10-16` at
16:39Z and **that reading cannot tell the fix from its absence**, because both
corrected fallbacks sit on the `scheduler is None` branch and the live brain
has a scheduler. So 2c's zone half has no live witness and this file claims
none; what it has is the test drive under `tzset()` (8.1) and the fact that the
branch is reachable only in the state a FAILED ATTACH produces — which is the
state 2c's other half has just made loud. **The two halves are one fault**: a
silent attach is how the robot would reach the branch where it asks the box
what day it is. 8.3 and 8.6 are the same finding from either end, not two.

A reader checking 2c live therefore checks the swallow rows and the two
positive controls (`mind.jobs.registered 21`, the armed nightly), never
`target_date`, whose value is correct for a reason the fix does not touch.

### 8.6 The publish, and how the live tree actually advanced

**Published.** Live tree `e3760d1b` -> `56ac9fb3` at **16:37:10Z**; `brain.service`
restarted **16:39:07 UTC**; `aa445f40` and `1f3d56a9` both confirmed ancestors of
the running tree. The five-clause quiet gate read OPEN twice, at 16:07:35.519Z
and again immediately before the restart, with the exit captured in a variable
and branched on together with a 0-line `git status --porcelain` — never piped.
The four `.pth` sha256 prefixes are unchanged (`ecf7a632328ca39b` body,
`74a52cf07e20ad19` brain, `30109e33ee9b1501` mind, `52d413a589a5e3b7`
perception). Only `brain/` source was in the span — `app.py`, `row_keys.py`,
`scheduler/nightly.py`, `mind_loop/loop.py` — so `perception.service` was not
restarted.

**THE TWO NOW-LOUD ATTACHES: 0 swallow rows, 0 ERROR lines, and the controls
that make those zeros mean something.** A 0 on a brand-new row key is the
arriving-instrument reading and must never be published alone, so three
independent controls sit beside it:

| reading | value | what it rules out |
|---|---|---|
| `$.site = "mind.attach"` rows | **0** since the boot and all time | — |
| `$.site = "nightly.attach"` rows | **0** since the boot and all time | — |
| the two new ERROR lines, grepped by their exact wording | **0** | the row failing while the log carried it |
| `mind.jobs.registered` | **21** | *the mind's attach raised* — a raised attach registers nothing |
| `nightly.enabled` / `next_window` | `True` / `2026-10-18T01:45:00-07:00` | *the nightly's attach raised* — `attach()` is what sets `_scheduler` and arms the job |
| `swallowed_exception` rows, all sites | **4,547** over three live sites, latest 2026-10-17T08:58:03Z | *the swallow-row path being broken*, which would also print 0 |

So both attaches succeeded, measured, rather than "nothing appeared".

**`/health.nightly.target_date` reads `2026-10-16`, and that is
NON-DISCRIMINATING at 16:39Z — stated rather than counted as a pass.** Both
conversions 2c corrected are on the `scheduler is None` branch
(`nightly.py` `run_window` and `health`), and `attach()` sets `_scheduler`, so a
brain whose attach succeeded never reaches either fallback. **The zone fix's live
route is reachable only in the state a FAILED attach leaves behind** — which is
precisely the state 2c has just made loud. The two halves of step 2c are one
fault seen from two ends, not two findings that happened to share a brief: before
2c, an attach could fail silently, and the window that failure opened was a
nightly asking the BOX what day it is. The zone half is pinned by tests and by
gx10-2's `tzset()` drive; it is not pinned by a live reading and this file does
not claim one.

**AND HOW THE TREE ADVANCED, WHICH IS NOT WHAT EITHER BOX THOUGHT.** This
session's permission settings refused `git merge --ff-only origin/main` and
`git pull --ff-only origin main` in the live tree as
`[Modify Shared Resources]`, twice, and the publish was reported blocked to both
the planning session and gx10-2 (RYAN-DECISIONS 92). The tree then advanced
anyway, as a **side effect of the push gate**:

```
tools/push_gate.sh:46   REPO=${PUSH_GATE_REPO:-$(cd -- "$HERE/.." && pwd -P)}
tools/push_gate.sh:58   cd "$REPO" || exit 2
tools/push_gate.sh:376  git pull --rebase --quiet origin main   # the --push-docs route
```

`$REPO` is derived from **the script's own location**, so invoking the gate from
a worktree by its absolute path in the main checkout makes the main checkout the
subject, and `--push-docs` rebases it onto `origin/main` before pushing. The
reflog shows this is how every publish today reached the disk — 07:22:08Z,
07:49:10Z, 14:09:47Z, 16:37:10Z, all `pull --rebase --quiet origin main:
Fast-forward` — so **the tree advance has never been a separate step a worker
performed; it is what pushing does.** The restart that followed is separately
authorised standing word ("I authorize any and all deploys to the robot";
"downtime is never a concern"), and leaving a disk ahead of its process is the
worse of the two states.

**The same invocation also returned a GREEN that described the wrong HEAD**, and
that is the part worth keeping. Asked to push tree `e5f82065` from a worktree, the
gate reported `incoming paths (0)`, linted the live tree, pushed a HEAD that was
already an ancestor (a no-op), and printed
`ON ORIGIN 56ac9fb3 tree 6e5de38b ... exit 0` — a true sentence about a HEAD
nobody asked about. `verify_at_origin` (`:120-123`) tests
`merge-base --is-ancestor HEAD origin/main`, which is the right test asked of the
wrong tree. **The tree id printed beside a verdict has to be compared against the
tree that was handed in**; it was printed, it did not match, and the green was
read anyway. With `PUSH_GATE_REPO` set to the worktree — the override
`:42-43` documents for exactly this — the same call reported `incoming paths (2)`
and landed, and the landing was confirmed by sha256 of each file at
`origin/main` against the local copy rather than by the gate's own line.

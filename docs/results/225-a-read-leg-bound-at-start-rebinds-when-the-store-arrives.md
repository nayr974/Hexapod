# 225: a read leg bound at start rebinds when the store arrives

Box: gx10-1. Brief: `docs/tasks/225-a-read-leg-bound-at-start-rebinds-when-the-store-arrives.md`.
Serves `docs/architecture/personality.md` section 2.1 (the room model: one
perception process whose outputs the brain reads) and section 3.1 (the gaze
policy follows a person; it cannot without a frame), under section 14's rule.
The two sections are the brief's own header, re-read here: brief 225 names
**2.1**, **3.1** and section 14's rule.

**AMENDED 2026-10-19, the commit after this file's**: the same row now also
carries **227 act one's and 229's** annotations, landed there at gx10-1's ask
after this file found that their deferral to "230's 2.1 move" had pointed at
nothing (section 9, item 3, which carries what landed and keeps the gap
readable). Everything below describes 225's own clause and is unchanged by it;
rows 719 and 720 were untouched by both commits.

**Audit row moved by this push: 2.1, one row** — the FIRST of the three
`| 2.1 |` rows in section 14, the one whose system cell is the section's own
headline claim (`room model: faces, anonymous banks, identity rungs, objects,
room_now`) and whose note was already about pose. **Its status word is LIVE**,
from the closed set section 14 declares (LIVE, BUILT-OFF, NOT BUILT, READ
OWED). The other two `| 2.1 |` rows are untouched, gx10-2's 230 row among them
(section 11 states how that was checked). **The 3.1 row is not touched at all**:
227 moved it this morning and nothing in 225 changes what it says.

On origin at `8d8be5d3` (receipted tree `1b76336b`, no rebase, pushed
2026-10-19 09:16:20Z), and **live**: the live checkout's HEAD is `8d8be5d3` with
`git status --porcelain` empty (*measured here*, 10:55:37Z, read-only, from the
records worktree).

**PROVENANCE IS MARKED ON EVERY FIGURE**, in one of three words, because this
file carries readings from three places and only some of them are this
session's hands:

* *measured here* — gx10-1's own read of the live store, the live surfaces, the
  live units or the tree, in this session. Where the reader is this records
  agent rather than the operator session, the line says so and carries the
  clock time it ran at.
* *agent-measured* — gx10-1's 225 build agent, read back here from the tree and
  from `8d8be5d3`'s commit message, which is the agent's own record.
* *relayed* — gx10-2 or the planning session, not re-measured here.

**This records session ran no store query.** Every store figure below is
gx10-1's own, taken in its session at the times stated; where a query is given
it is the **query FORM the figure stands on**, written against the writers named
beside it, and is not a transcript of what gx10-1 typed. **Every `file:line` in
this file was re-read in the hour it was written**, in the records worktree at
`16cdb043` (= `origin/main`), and the live checkout was read only for its HEAD
and its units. Four line numbers of gx10-1's went stale inside hours tonight
(section 2.1), so a citation here names the SITE as well as the number wherever
the number is the fragile half.

**PRIVACY.** Counts, durations, exception class names and line numbers only. No
transcript text, no `state`-key listing, no bearings, no bounding boxes, no
landmarks, no poses and no yaw angles — the brief's narrative carries two yaw
ranges and they are deliberately left out of this file; results 227 carries the
head's own figures. One identity appears as a ROSTER RUNG, once (`id:Ryan`),
because it is ours and already in the record; Ryan is named in the prose as the
person the robot failed in front of, which every file here does. No other
identity appears, named or hinted, and no `person.enter` key, pid or bank
handle is printed — the rung figures in section 1 are counts.

**THE HEADLINE.** A process that came up with no store socket now rebinds its
read legs when the socket arrives, inside one retry cadence, with no second
restart — measured on the live robot by a deliberate wrong-order start, in ONE
perception process (section 7). The reading that makes it a measurement rather
than a story is the **counter pair**: `reads_refused` frozen at 1,933 while
`reads_served` climbed from 145 to 63,175 in the same process (section 7.2). The
reading that makes the fault findable next time is `tick_summary.read_legs`,
because the surface that would have reported the original fault was the surface
the fault removed (section 7.3).

**A DEVIATION FROM THE BRIEF'S ACCEPTANCE, STATED RATHER THAN HIDDEN.**
Acceptance asks for "the 2.1 audit row annotated (the boot race and its repair)
**in the same push as the code**". It is not in that push. The code pushed at
09:16:20Z with **no docs path in the span** (4 paths: `perception/tick.py`,
`perception/row_keys.py`, `brain/row_keys.py`, the test file — *measured here*,
`git show --stat 8d8be5d3`), because the receipt that certified it was taken on
a code tree and the record did not exist yet; the step 3 arm it records had not
been taken when the code landed. This file and the row land in a later
**docs-only** push. The cost of that is one window in which the code is live and
the record does not say so; the cost of the alternative was either a row written
before its own arm was read, or a code push held behind a record of a
measurement not yet taken. The repo's rule that a result does not exist until
its file does is the reason this file is the first thing after the arm, and
nothing between the two pushes claimed 225 as recorded.

---

## 1. Step 0: the population is SEVEN read legs, not four

**THE FAULT THIS POPULATION IS THE REPAIR OF, measured before the build**
(*measured here*, gx10-1, 2026-10-18 21:5xZ, read off the dying process's own
rows and surfaces; the chain is brief 225's "What happened" and is restated here
because the brief is not the record). After the cold boot of 21:14Z perception
started 0 s after the brain, before `store.sock` existed (the socket created
21:19:30.881Z, `open_ledger` run before it), and every link of the chain is a
counter: `pose.absent 24,602 of 24,602` reads with `poses_seen 0`;
`gaze.targets_no_pose 9,890` with `targets_built 0`; `gaze.json` 41 bytes at
`seq 0` with an empty `frames`; the relay's `frames_new 0` and
`last_face_delivered_age_s None`; `on_frame` never called, so the arrival glance
was never evaluated (`glances 0`, `glances_refused 0`); and
`persons.tracker.camera_motion.skipped_no_pose 24,602 of 24,602`, so
camera-motion compensation never ran, the tracker could not hold a bearing
across frames, every key churned `anon:` to `anon:` (**7** `person.enter` rows,
**0** on the `id:` rung) and nothing earned a gallery comparison. One bug, three
symptoms — no face targets, no recognition, and a head sweeping its explore
pattern for 34 minutes with a man in front of it — and nothing above ERROR
anywhere. The perception-only restart of 21:53:01Z (the socket confirmed
answering first) fixed all three in one step: `poses_seen 468`,
`targets_built 479`, `frames_new 467`, `passed 459 / dropped 8`,
`person.enter id: 2, anon: 0`.

**The brief implies four** (`tick.py:1515-1518`'s pose leg plus 219 step 4(a)'s
three-name list). It is seven, and the difference is not a quibble: two of the
seven cannot be repaired by rebinding at all, and one of them is never
constructed under the sink it would be degraded by, so a census that walked the
live objects could not have reported it.

**The population is a DECLARED TABLE** — `tick.READ_LEGS` (`tick.py:964-980`,
*measured here* in the records worktree) — for the reason CLAUDE.md gives about
building a grid from a declaration: a walk of whatever this process happened to
construct cannot report a leg that exists and was not built, and
`StoreIdleProbe` under a log-only sink is exactly that leg. The price of a
declaration is drift, and the census in section 1.2 is what bounds it.

### 1.1 The seven legs, each with its site, its stub and where its refusal is counted

Line numbers are the tree at `16cdb043` (= `origin/main`, which contains
`8d8be5d3`); the pre-change column is `8d8be5d3^`, the tree 225 was written
against, and it is given because every citation in the brief, in the handoff and
in 219's record is in that column. All *measured here*.

| leg (`READ_LEGS` name) | method | reader | the site now | the site pre-225 | what it fell to when the sink was log-only | where its own refusal is counted |
|---|---|---|---|---|---|---|
| `pose` | `get` | `body_pose.PoseReader` | `tick.py:1942-1946` | `:1621-1625` | `_no_pose_get` (`tick.py:897`), which returns `None` and never raises | `pose.absent` / `pose.errors`, on EVERY `tick_summary` (`body_pose.py:407-415`) |
| `gallery` | `query` | `faces_stage.FaceStage` | `tick.py:1904-1905` | `:1596-1597` | `None` passed to `load_gallery`, so `provenance["queried"] = False` (`gallery.py:374-377`) | `gallery.provenance.queried` / `.error`, on the `tick_started` row only |
| `gist_speech` | `query` | `gist.SpeechProbe` | `gist.py:1273-1279` | `gist.py:1273-1279` | `self.speech = None` and `_yield_off_why = "the ledger sink has no \`query\` leg (no store socket)"` | `gist.yield.read_errors` (`gist.py:896`), on the `tick_started` row only |
| `sev_speech` | `query` | `gist.SpeechProbe`, built by SEV | `sev.py:2441-2447` | `sev.py:2441-2447` | the same, with SEV's own `_yield_off_why` | `sev.yield.read_errors`, on the `tick_started` row only |
| `idle_probe` | `query` | `ingest_head.StoreIdleProbe` | `tick.py:2318-2319` | `:1976-1977` | **not built at all**: the old gate was `isinstance(sink, StoreSocketLedger)`, so a retrying sink got `NeverIdle()` (`ingest_head.py:1532-1541`) for the life of the process | the `AppRestarter`'s own idle reason; it reaches no row |
| `anon_ledger` | `query` | `persons_store.LedgerStore` | `tick.py:2151` (holds the sink), `:2154` (the ONE read) | `:1830` / the same shape | `available` False with the reason on `why` (`persons_store.py:392-400`) | `persons_store.load.error` and `.failures`, on the `tick_started` row only (`tick.py:2168`) |
| `objects_rehydrate` | `query` | `objects.ObjectsStage` | `tick.py:2014` (holds the sink), probe at `objects.py:972` inside `_rehydrate_once` (`:947`, called once from `:1063`) | `:1693` / the same shape | `rehydrate_error = "the store has no query: …"` (`objects.py:974-976`) | `objects.rehydrate.error` on `tick_started` (`objects.py:1385`) **and** its own `objects.rehydrated` ledger row (`objects.py:1043-1047`) |

**FIVE of the seven captured a bound method at start** (`pose`, `gallery`,
`gist_speech`, `sev_speech`, `idle_probe`), and those five are what 225 repairs:
four were built and held a method that could not upgrade, and the fifth was
gated out of existence by an `isinstance`. **TWO hold the SINK and read ONCE**
(`anon_ledger` at build time, `objects_rehydrate` on the first tick). Those two
would already have followed the sink — they resolve `query` at call time, which
is the docstring correction in section 4 — and what defeats them is that the one
read has already happened by the time the socket appears. **No rebinding repairs
a one-shot read**, so they are declared with `follows=False`, published on the
row as `once_at_start`, and left out of scope. That is also why the row's
`bound` must not be read as "every leg holds the store's answer": it is "every
leg's method reaches the store now" (`tick.py:1021-1023`, the key's own note).

**Two objects that look like read legs and are not**, because a reader of the
table will reach for them (*measured here*): `RoomStage` takes the sink
(`tick.py:2109`) and has only `set`/`append`; and `people`/`persons_store`'s many
`ledger.` reads are the `AnonLedger`, a different object that shares the word —
six of the eight "attribute captured and not called" hits in section 1.2 are
that object.

### 1.2 The three denominators that bound the count — and a correction to how gx10-1 stated them

The count is closed by three censuses. **All three reproduce, and the sentence
that carried them does not**: gx10-1's own wording ("the sink leaves
`build_stages` in exactly 7 places, `getattr` over sink-like names is 12 of
which 4 take `query`/`get`, and attributes captured-but-not-called is exactly
1") pairs numbers taken under DIFFERENT predicates and under the PRE-change
tree. Re-run here under one stated predicate at a time, over
`perception/src/**/*.py` (*measured here*, this records agent, 2026-10-19
10:4xZ, `ast` over the two trees; the script is the form below):

```python
# (a) every Load use of the local name `sink` in the two functions that hold it
fns = {n.name: n for n in ast.walk(ast.parse(TICK_PY.read_text()))
       if isinstance(n, ast.FunctionDef)}
[n.lineno for n in ast.walk(fns["build_stages"])
 if isinstance(n, ast.Name) and n.id == "sink" and isinstance(n.ctx, ast.Load)]
```

| census | predicate | `8d8be5d3^` | `16cdb043` |
|---|---|---|---|
| (a) Load uses of the local `sink` in `build_stages` | the name `sink`, dataflow, not a spelling | **7** (`:1596, 1621, 1693, 1713, 1754, 1788, 1830`) | **8** (`:1904, 1942, 2014, 2034, 2075, 2109, 2151, 2189`) |
| (a) the same in `main` | " | **6** (`:1975-1977, 1980, 1995, 2006`) | **6** (`:2303, 2318, 2319, 2322, 2337, 2348`) |
| (b) `getattr(<x>, …)` where `<x>` is a bare `sink`/`store`/`ledger` | bare names only | **4**, all four `query`/`get` | **9**, of which **5** `query`/`get` |
| (b) the same plus `self.store`/`self.ledger`/`self.sink` | the wider predicate | **12**, of which **5** `query`/`get` | **17**, of which **6** |
| (c) an attribute of a bare `sink`/`store`/`ledger` captured and never called | bare names | **7** (6 of them `ledger.*` on the `AnonLedger`; 1 is `sink.query` at `tick.py:1976`) | **8** (the same 6, plus `sink.store_bound` at `:1007` and `sink.query` at `:2318`) |
| (c) restricted to the local name `sink` | the narrow predicate | **1** (`sink.query`, `tick.py:1976`) | **2** (`sink.store_bound` `:1007`, `sink.query` `:2318`) |

So, plainly: **"12 of which 4" is a 12 from the wider predicate beside a 4 from
the narrower one.** Under one predicate the pre-change figures are 12 of which 5
(`gist.py:1273`, `objects.py:972`, `sev.py:2441`, `tick.py:1596`, `:1621`) or 4
of which 4 (the same list without `objects.py:972`, which is a `self.store`
probe). The fifth is the very site gx10-1 names in section 4 as a call-time
probe, so the sentence drops it in one half and relies on it in the other.
**"Exactly 1" needs its predicate too** — over the local `sink` it is 1 before
and 2 after; over `sink`/`store`/`ledger` it is 7 and 8.

**And two of the three numbers moved under 225's own code**, which is the
instrument counting itself: `read_leg_binding` reads `sink.store_bound`
(`tick.py:1007`), so census (c) gains a hit; and `TICK_READ_LEGS:
read_leg_binding(sink)` at `tick.py:2189` is the eighth Load use of `sink` in
`build_stages`. A census quoted for this task is quoted with its tree.
`tests/rules/test_perception_store_sink_recovery.py:643-644` asserts `>= 7` and
`>= 5` rather than equality for exactly that reason (*agent-measured*, read back
here).

**What the censuses do establish, and it is the thing that matters:** every
place the sink can leave `build_stages` or `main` is enumerated, the read
methods reached there are exactly `{get, query}`
(`test_…:646-665` asserts that set equal, printing what it matched), and the
seven declared legs are the readers at those sites. A leg wired and not
declared, or declared and not wired, reds that arm.

---

## 2. Three corrections to the brief and to earlier readings of gx10-1's, dated in place

### 2.1 The line numbers, and why the site is now named beside the number

*Measured here*, in four trees:

| the pose leg | tree | stamp |
|---|---|---|
| `tick.py:1515` (`get = getattr(sink, "get", None)`), `:1516` the `PoseReader(` call | `fed7e580` — the tree brief 225 was written against | 2026-10-18T02:25Z |
| `tick.py:1621-1625` | `45ca4ab8` and `8d8be5d3^` — after 227 and 229 moved the file | 2026-10-19T05:00Z |
| `tick.py:1942-1946` | `8d8be5d3`, `16cdb043` — after 225's own commit | 2026-10-19T08:06Z |

**So brief 225's `tick.py:1515-1518` was RIGHT WHEN WRITTEN** and is now wrong
twice over: 227 and 229 moved the file about **106 lines** (1621 − 1515), and
225's own commit moved it a further **321**. The gallery leg travelled the same
way: `:1490` in `fed7e580`, `:1596` in `8d8be5d3^`, `:1904` now.

**And one of gx10-1's own numbers was wrong before any of that.** 225 step 0
cited the gallery leg's swallowed reload as `tick.py:1490`, carried into three
handoff entries; `:1490` in `fed7e580` is `query = getattr(sink, "query", None)`
and in both trees the swallowed reload is **`:1492`**, with its docstring at
`:1484-1486` — the off-by-two that results 231 section 2.1 already corrects
(*relayed*, re-read here against `fed7e580`). **Four line numbers of gx10-1's
went stale inside hours tonight** (the two legs, the `:1490` slip, and
`tick.py:1595`'s comment, section 2.3), which is this file's own argument for
the rule it follows: **in anything read later, name the SITE — the one
`getattr(sink, "get", …)` in `build_stages`, unique by an AST test — and let the
number be the convenience.** A number re-emitted from memory is a guess
(CLAUDE.md), and a number right when written is a guess an hour later if its
file is under anyone's hand.

### 2.2 The announce/silent asymmetry gx10-1 briefed is BACKWARDS, and the per-reader count is load-bearing because of it

gx10-1's brief to its build agent said the pose and gallery legs fall silent
while the gist's and SEV's probes announce themselves. **By SURFACE it is the
other way round** (*measured here*, read at the writers):

* on **`tick_summary`**, the row a reader has every minute for the life of the
  unit, **only `pose` speaks**. `PoseReader.describe()` puts its counts in a
  dict named `counters` (`body_pose.py:407`), which is the one word
  `PerceptionTick.stage_counters` requires (`tick.py:1368-1392`: the walk
  collects dicts called `counters`, scalars only). `FaceStage.counters()`
  (`faces_stage.py:427-435`) holds six counters and no provenance;
  `SpeechProbe.describe()` publishes `reads`/`read_errors` at `gist.py:896`
  under the `yield` key and not under a `counters` dict; `LedgerStore` and
  `ObjectsStage` are not on the summary at all. So the walk cannot see any of
  them, and is right not to — a counter this walk cannot see does not exist to
  anyone outside the process.
* on **`tick_started`**, written once per process, **six of the seven speak**:
  `pose` (its counters and `last_error`), `gallery` (`provenance.queried` and
  `.error`), `gist_speech` and `sev_speech` (`yield.read_errors` and
  `_yield_off_why`), `anon_ledger` (`persons_store.load` and `why`,
  `tick.py:2168`) and `objects_rehydrate` (`rehydrate.error`,
  `objects.py:1385`, plus its own `objects.rehydrated` row). The **`idle_probe`
  speaks on neither row**: its refusal reaches the restarter's idle reason and
  nothing else.

**Which is why step 1's "counted per reader" is load-bearing for exactly the
three legs gx10-1 expected to be fine.** A leg that says its piece once, at
start, on a row nobody re-reads, is indistinguishable at minute 34 from a leg
that is working; that is the shape of the original fault, and the reason step 2
exists is that no per-reader count on the minute-by-minute row covers the other
six legs. The repair did not add six new counters: it put the SINK's side of the
question on the row (`read_legs`, section 6) and left each reader's own count
where it already was, cited in the table in section 1.1.

### 2.3 "No provenance field exists" was half right, and the code comment gx10-1 called wrong is TRUE

Brief 225 and gx10-1's reading of it said the log fallback's reason "lands on
the gallery's provenance" was a claim about a surface that does not exist.
*Measured here*, at the writer:

* **`Gallery.provenance` exists.** `load_gallery` builds it at
  `gallery.py:356-357`, sets `queried: False` with no query at `:374-377` and
  `queried: False` plus `error: "<class>: <text>"` when the query raises at
  `:381-386`, and `queried: True` with `person_rows` at `:388-389`. The
  attribute is assigned at `gallery.py:146` and splatted into
  `Gallery.describe()` at `:268`, so it reaches `FaceStage.describe()["gallery"]`
  and the `tick_started` row.
* **The handoff's citation `gallery.py:359` does not resolve to it.** `:359` is
  `labels: dict[str, str] = {}`, in both `45ca4ab8` and `16cdb043` (*measured
  here*). The provenance dict is `:356-357`. A correct finding with a citation
  three lines off, which is the stale-citation family again and is corrected
  here rather than repeated.
* **So the comment is true.** `tick.py:1879-1880` (`:1594-1595` pre-225) reads
  "A sink with no `query` — the log fallback — passes None and the reason lands
  on the gallery's provenance." It does, on a row that is written once, at
  start. **What is true and narrower is that `tick_summary` carries none of
  it**, because `FaceStage.counters()` holds no provenance — section 2.2's
  mechanism. gx10-1 called a true comment wrong; the comment stands and has been
  extended rather than corrected (`tick.py:1895-1903`).

---

## 3. A citation in brief 225 that resolves to nothing — and what it DOES resolve to

Brief 225 (`:42-45`) attributes to "219 step 4(a)'s own commit message" the
sentence *"the sink's retry cannot help a perception that needs the socket AT
START for a read leg"* and a three-name list (`StoreIdleProbe`, the gist's
speech probe, the anonymous ledger's load). **Verified here, and the attribution
is wrong in its noun while the substance is right:**

* **Neither 4(a) commit's MESSAGE contains either.** Step 4(a) exists twice,
  pre- and post-rebase: `6713370d` (2026-10-17T23:19:39Z) and `7c2b7256`
  (2026-10-18T02:25:41Z). Both messages are 60 lines; neither matches `retry`
  in that sense, `read leg`, `StoreIdleProbe`, `speech probe`, `anonymous
  ledger` or `AT START` (*measured here*, `git log -1 --format=%B <c> | grep
  -i`). `git log --all --grep="retry cannot help" -i` returns **no commit**.
* **But the sentence and the exact three-name list ARE in that commit** — in
  its diff, not its message: `tools/restart_ordered.py:28-33`, a file
  `7c2b7256` ADDED (`git log --diff-filter=A -- tools/restart_ordered.py`
  returns that one commit). So a reader sent to "step 4(a)'s commit" finds the
  limitation recorded, and the honest correction is **"the commit's own file,
  not its message"**, not "it was never recorded".
* **AND THAT IS A CORRECTION OF GX10-1'S OWN FINDING, not only of the brief's
  attribution.** gx10-1 reported "neither commit contains either" and "a reader
  sent to the commit finds nothing and may conclude the limitation was never
  recorded" — in two messages, into the handoff at 08:08Z, and again in the
  brief for this record, which asked for that sentence to be published here. It
  is wrong: `7c2b7256` recorded the limitation in the file it added, which is
  the stronger place for it than a message would have been. gx10-1 also
  reported the phrase as being on origin "only in brief 225"; `git grep -i
  "retry cannot help" origin/main` returns **six files** (*measured here*),
  including the two that matter most — the one that recorded the limitation
  (`tools/restart_ordered.py:31`) and the one that is right about where it
  lives (`tick.py:2308`, 225's own new comment, which cites results 219). Both
  errors are the same shape as the fault they were about: a claim about where a
  sentence lives, made without running the search that finds it.
* **The sentence's home in the record is results 219** `:283-289` (the body) and
  `:871-876` (its owed list), and `:871` says "stated in the commit itself" —
  which is where the brief's wording came from, and is TRUE of the commit's
  content. The chain is: the tool's docstring → results 219's paraphrase → brief
  225's "commit message".
* **`git grep` on `origin/main` finds the phrase in SIX files**, not one:
  `CLAUDE.md:4487` (which records this fault), `docs/results/219-…:284` and
  `:872`, `docs/tasks/225-…:42`, `perception/src/perception/tick.py:2308`
  (225's own new comment, which attributes it correctly to results 219) and
  `tools/restart_ordered.py:31`. gx10-1's report that the phrase is on origin
  "only in brief 225" does not reproduce (*measured here*, `git grep -i "retry
  cannot help" origin/main`), and the two files it misses are the two that
  matter: the one that recorded the limitation and the one that is right about
  where.

**And the list itself was incomplete in a way that cost 34 minutes.**
`PoseReader` is not on it, and is the leg whose failure produced every symptom
Ryan reported. The three legs it names are real: `idle_probe` was the
`isinstance` gate, `gist_speech` is one of the two speech probes, and
`anon_ledger` is one of the two one-shot reads. Seven, not three.

---

## 4. A docstring wrong about two of its own five names

`RetryingLogLedger`'s "THE READ LEGS DO NOT UPGRADE" paragraph (219 step 4(a),
`tick.py:558-566` in `8d8be5d3^`) named five readers as probing for `query`/`get`
"with `getattr` **AT CONSTRUCTION**, once, before any upgrade can have
happened": `GistStage`, `ObjectsStage`, `SevStage`,
`persons_store.LedgerStore`, `StoreIdleProbe`. **Two of the five probe at CALL
time** (*agent-measured*, re-read here at the lines):

* **`ObjectsStage`** — `objects.py:972`, `query = getattr(self.store, "query",
  None)` INSIDE `_rehydrate_once` (`:947`), which runs from the first tick
  (`:1063`), not from `__init__`.
* **`persons_store.LedgerStore`** — `persons_store.py:396-397`, inside the `why`
  property, a `[m for m in ("set", "query", "get") if not callable(getattr(…))]`
  evaluated every time `why` or `available` is read. The constructor stores the
  sink and probes nothing (`:364`).

Both already **held the sink**, so both would have followed it. Their real
limitation is a different one and the docstring never stated it: **they read
ONCE** — `LedgerStore.load` at `tick.py:2154`, `_rehydrate_once` on the first
tick — so there is nothing left for an upgrade to help. The paragraph has been
rewritten with the correction in place and the old text quoted inside it
(`tick.py:620-658`), which is this repo's form: the wrong sentence stays
readable beside the right one.

This is the comment-against-the-line family (CLAUDE.md's third face, a docstring
asserting a scope the line does not implement) **inside a list of names**, which
is the variety worth naming: the list was right about three names, and a reader
checking one of the three would have confirmed the whole sentence. The two legs
that mattered most, `PoseReader` and `FaceStage`, were on neither this list nor
219's.

---

## 5. Step 1: a read leg follows the sink — and the deliberate departure from the brief's wording

**The fix is at the SINK, so no call site moved.** `RetryingLogLedger` gained
`query` (`tick.py:815-822`) and `get` (`:824-837`), under the block comment at
`:802-813` that says why, each resolving `self.sock` **at every call**.
`getattr(sink, "get", None)` returns a bound method of that object, so the
method a reader captured at start is the one that upgrades: the pose reader, the
gallery's query, both speech probes and the idle probe all follow the sink into
the store with **no restart and no change at any call site**. `store_bound` is
declared on all three sinks (`LogLedger.store_bound` False at `tick.py:325`,
`StoreSocketLedger` True at `:571`, `RetryingLogLedger` `self.sock is not None`
at `:840` — "the one of the three that moves") rather than sniffed by
`isinstance`, and the `StoreIdleProbe` gate became a capability check
(`tick.py:2318-2319`).

**THE DEPARTURE: a degraded read RAISES, where the brief said it should return
"the honest 'no store yet'".** Brief 225 step 1 asks for "a read on the log-only
sink returns the honest 'no store yet' (the stub's behaviour)". The landed code
raises `StoreNotYet` (`tick.py:285-309`), an `OSError`, with one shared sentence
on it (`STORE_NOT_YET`, `:311-314`). The reason is a false ZERO, and it is the
worse failure of the two: `[]` from `query` and `None` from `get` are
**legitimate answers** — no named people, no pose row — so a degraded sink that
returned them turns "I could not ask" into "I asked and the answer is nothing".
The sharpest case is the gallery: a callable `query` returning `[]` makes
`load_gallery` publish `provenance["queried"] = True, person_rows: 0`
(`gallery.py:388-389`) — the claim that the store holds no named faces, from a
process that never reached the store. That is strictly worse than the stub this
task removes, because the stub at least could not be mistaken for a
measurement. `_no_pose_get` is kept, narrowed to the DISABLED cause (a plain
`LogLedger`: `PERCEPTION_STORE_SOCKET` empty, every `--record`/`--replay` cell,
a box with no brain), where "a run that never had one" is literally true and
`absent` is the honest count (`tick.py:897-912`). **The two causes are two
classes and now they are two answers.**

### 5.1 Every consumer's handler was READ, not assumed

An `OSError` is only the right refusal if every consumer already handles a
raising read. All six were read at the line (*measured here*):

| consumer | handler | what it records |
|---|---|---|
| `body_pose.PoseReader.poll` | `tick.py`-bound `get`, `except Exception` at `body_pose.py:327` | `errors += 1`, `last_error = "<class>: <text>"`, returns the last held pose — NOT `absent`, which is the distinction the stub's docstring draws |
| `gallery.load_gallery` | `except Exception` at `gallery.py:381` | `queried: False` + `error`, and a `log.warning` |
| `gist.SpeechProbe._busy` / `.reads` | `except Exception` at `gist.py:854` and `:877` | `read_errors += 1`; and a read that RAISES is treated as BUSY, which is the safe direction |
| `ingest_head.StoreIdleProbe.idle` | `except Exception` at `:1628` | returns `(False, "runs query failed (<class>); not assumed idle")` at `:1633` — `NeverIdle`'s own answer, so the camera self-heal cannot fire on a store it could not read |
| `persons_store.LedgerStore.load` | `except Exception` at `:466` and `:477` | `failures += 1` and the reason on `last_load` |
| `objects.ObjectsStage._rehydrate_once` | `except Exception` at `:982` | `rehydrate_error`, a warning, and its `objects.rehydrated` row |

`StoreSocketLedger.query` has always raised ("a read must raise so
`StoreIdleProbe` never guesses"), which is why all six were already written that
way. The refusal rides a contract that was already there rather than inventing
one.

**A read does NOT drive the retry cadence** (asserted: 0 connects for 2 reads,
*agent-measured*). `_live()` spends the connect and writes the `store_upgraded`
row through the candidate; putting that write inside `PoseReader.poll`, eight
times a second, would break the one contract that path has ("a lost read costs a
pose, never a tick"). The writes carry the cadence, the reads ride what the
writes have achieved, and the tick writes `tick_summary` once a minute and
`state.room_now` every 5 s, so the upgrade is at most one
`STORE_RETRY_EVERY_S` (5.0 s) behind the socket.

### 5.2 The arms, and the reverse-apply red

**Ten new arms**, in
`tests/rules/test_perception_store_sink_recovery.py` (25 in the file now, 219's
fifteen beside them), **every one run against the unmodified tree first**
(*agent-measured*; the arms' stated reds are the block comment at `:561-607` and
the arms themselves run from `:617` to the file's end at 1,120 lines):

* `test_the_declared_read_legs_are_the_sites_in_the_tree` — step 0's population,
  held to the call sites by the dataflow census (section 1.2).
* `test_a_degraded_read_refuses_rather_than_answering_empty` — reds on the
  pre-fix tree (AttributeError) **and** on any future sink that returns `[]` or
  `None` while degraded, which is the false ZERO this task must not introduce.
* four `…_leg_follows_the_sink_…` arms — pose, gallery, the two speech probes,
  the idle probe. Each asserts the read **LANDING** from a real `Store` behind a
  real unix socket in a tmp directory, never that a method was called.
* `test_the_pre_fix_pose_leg_keeps_the_stub_after_the_upgrade` — the live defect
  **reproduced** rather than described: it builds the pre-fix binding and asserts
  the reader is still `_no_pose_get` with the socket up, the row in the store and
  the sink upgraded.
* `test_the_first_tick_summary_says_whether_every_read_leg_is_on_the_store`.
* `test_the_read_legs_reading_declares_an_undeclared_sink_as_None` — reds if
  anyone writes `getattr(sink, "store_bound", False)`, which is this task's own
  subject inside its instrument.
* `test_the_read_legs_reading_is_not_a_stage_counter`.

**THE REVERSE-APPLY: 7 of the 25 arms red, 18 green** (*agent-measured*,
recorded at `:596` and in `8d8be5d3`'s message). The surgical form — the two read
legs taken off `RetryingLogLedger` and the idle gate put back to `isinstance` —
reds the degraded-read arm (`AttributeError: 'RetryingLogLedger' object has no
attribute 'get'`), the four follows arms, the `tick_summary` arm, and the
pre-fix reproduction **at its last three lines only** (`read_leg_binding(sink)
[store_bound]` reads `None` there, because step 2's property is part of the
fix). The full reverse-apply to `origin/main`'s `tick.py` is an ImportError at
collection, so the surgical one is the instrument. **Three arms pass on the
pre-fix tree and should**: the census is a fact about call sites the fix does not
move, and the two instrument arms are testable without a sink that upgrades —
stated in the file so that "green on the pre-fix tree" is a measurement and not
a hope.

**A deviation from step 1's wording, stated:** the brief asks for "the same arm
for each read leg step 0 lists". There are four follows arms for five
bound-method legs (the two speech probes are the SAME class, `gist.SpeechProbe`,
which SEV imports, so one arm drives both legs), and **none** for the two
one-shot legs, because there is nothing to rebind — their limitation is a
re-read, not a bind, and it is recorded on the row as `once_at_start` instead of
being tested as if 225 had fixed it.

---

## 6. Step 2: the first `tick_summary` says whether every read leg is on the store

`read_leg_binding(sink)` (`tick.py:982-1030`) publishes nine sub-keys, held
EQUAL to `row_keys.TICK_READ_LEGS_WRITES` (`row_keys.py:1504-1508`):
`store_bound`, `sink`, `legs`, `bound`, `unbound`, `once_at_start`,
`reads_refused`, `reads_served`, `why`.

**It is on two rows, at two depths, and a reader of one path on the other row
gets ABSENT** (*measured here*): `tick_summary.read_legs` is **top level**
beside `store` and `head_fetch` (`tick.py:1524`), while on `tick_started` it is
nested under `stages` — `tick_started.stages.read_legs` (`tick.py:2189`, reached
through `:1639-1640`). The two are deliberate and say different things: the
`tick_started` reading is the binding AT BUILD TIME, the fact the boot race
turned on, and the summary's is LIVE, so the pair says whether the legs started
degraded and whether they recovered. Both come from the same function, so they
cannot disagree about what a leg is. **gx10-1 read the wrong depth once and
reported the reading ABSENT from `tick_started`** — section 7.3, fault three.

Three design decisions worth the record, each read at the line:

* **top-level, and not by copying `store` or `head_fetch`.** `stage_counters`
  collects SCALARS ONLY out of dicts named `counters` (`tick.py:1384-1391`) and
  would drop this object's two name lists — asserted with the drop set DERIVED
  from the reading rather than counted by hand (7 of 9 keys dropped,
  *agent-measured*) — and the legs are not a stage, so there is no `describe()`
  for the walk to reach.
* **`store_bound` has THREE states.** `None` means the sink does not declare the
  property at all (a replay's injected ledger, a test fake), which reads
  differently from a sink that says no. `getattr(sink, "store_bound", False)`
  could not tell those apart, and would be this task's own subject — a getattr
  default that cannot report ABSENT — inside its own instrument.
* **no instant and no age is published.** The sink already stamps `degraded_s`
  once, by its writer, on `store_upgraded`, and `tick_summary.store.last_ok_ts`
  is the client's own. A third derivation is what invites a reader to assert
  "this published instant plus this published age is now" — the shape that cost
  229 a whole receipt the same night. Asserted: no float value and no `_ts`/`_s`
  key on the reading (*agent-measured*).

**The healthy reading, live** (*measured here*, gx10-1, 09:2xZ, off the first
`tick_summary` of the new child):

```
tick_summary.read_legs = {store_bound: true, sink: "StoreSocketLedger",
                          legs: 7, bound: 7, unbound: [],
                          once_at_start: ["anon_ledger", "objects_rehydrate"],
                          reads_refused: null, reads_served: null, why: null}
```

`reads_refused`/`reads_served` are `null` here because `StoreSocketLedger` keeps
no such counters: they are `RetryingLogLedger`'s own, which is the sink whose
state they describe.

---

## 7. Step 3: the deliberate wrong-order start — the arm this task exists for

Everything in this section is *measured here* by gx10-1 in its session, at the
stamps given, except the four unit and process readings marked as this records
agent's at 10:55Z.

**THE SEQUENCE.** The ordered restart (219 step 4c) was taken first and is the
publish; then, deliberately, the wrong order: **the brain STOPPED** (its
`RuntimeDirectory` teardown taking the store socket with it) → **perception
STARTED with no store** → **the brain started after it** → **the read legs
upgraded with no second perception restart.**

| reading | value |
|---|---|
| perception's activation | `ActiveEnterTimestamp` 2026-10-19 09:18:46 UTC, `NRestarts=0` (*measured here*, this records agent, 10:55:4xZ) |
| the brain's activation, after it | `ActiveEnterTimestamp` 2026-10-19 09:21:34 UTC (same read) |
| `store.sock`'s own mtime | Oct 19 **09:21** — the socket file is 2 m 48 s YOUNGER than the perception process that needs it, which is the arm, corroborated by the filesystem rather than by a log (*measured here*, this records agent, 10:55:5xZ) |
| the process | unit MainPID **1459958** (`uv`, the wrapper) and its child **1459972** (`perception-tick`), both started 09:18:46, `etimes` 5,823 s at 10:55:5xZ, `NRestarts=0` (*measured here*, this records agent) |

**A CORRECTION OF GX10-1'S OWN FIGURE, dated in place 2026-10-19 10:55Z.**
gx10-1's notes say "pid 1459958 THROUGHOUT". That pid is the **unit's MainPID,
the `uv run` wrapper** — CLAUDE.md's standing rule that the running process is
the one doing the work and never the wrapper. The process that holds the sink
and whose legs rebound is its child, **1459972**, which is also unchanged, from
09:18:46Z to at least 10:55:5xZ. The substance of the claim survives (one
activation, no restart, `NRestarts=0`, both pids alive for 1 h 37 m), and the
pid that carries it is the child's.

**gx10-1 broke that rule in the sentence where the pid WAS the proof**, which is
the only place it costs anything: "the same process rebound its legs" is the
whole arm, and the identity offered for "the same process" was the supervisor's
wrapper. **And the two readings that replace it are better evidence than the pid
ever was**, because neither is a number this session chose: `store.sock`'s own
mtime (09:21) is 2 m 48 s younger than the process that needs it, and the sink's
`degraded_s 170.016` lands within ~2 s of the brain's `ActiveEnterTimestamp`
09:21:34 — the filesystem, systemd and the sink's own writer, three witnesses
with no shared input, where a pid is one reading of one table. The pid is kept in
the row above as the child's, with the wrapper's beside it so nobody re-derives
the error from this file.

### 7.1 Degraded, then upgraded, in one process

**DEGRADED** — read from `perception.log`, **because the store cannot carry its
own evidence** (section 7.3, fault one):

```
read_legs = {store_bound: false, sink: "RetryingLogLedger", legs: 7, bound: 0,
             reads_served: 0, reads_refused: 541 -> 1300 -> 1933,
             why: "/run/user/1000/hexapod/store.sock: FileNotFoundError: [Errno 2] ..."}
```

**AFTER THE BRAIN STARTED, THE SAME PROCESS**: `store_bound` **true**, `bound`
**7/7**, `reads_served` 145, `why` null. The sink's own upgrade row,
`store_upgraded`: **`degraded_s 170.016`, `attempts 28`, `retry_every_s 5.0`**.
170.016 s after 09:18:46.4 is 09:21:36.4, which is 2 s after the brain's
activation at 09:21:34 and agrees with the socket file's 09:21 mtime — three
writers, one instant, none of them derived from the others.

**Pre-fix, that process would have held `_no_pose_get` for its life** — which is
exactly what happened for 34 minutes the night before with Ryan in front of the
robot. It rebound inside one `STORE_RETRY_EVERY_S`.

### 7.2 The counter pair IS the reading

At **10:47:10Z**, still the same process (1 h 28 m after the start, 1 h 25 m
after the upgrade):

* **`reads_refused` FROZEN at 1,933** — no refusal since the upgrade;
* **`reads_served` 145 → 63,175** — the legs have been reading ever since.

Neither number alone is the reading. A sink that upgraded and then served
nothing has a reader that gave up, which reads differently from one that never
asked; a sink that goes on refusing has legs that never followed. **The pair
distinguishes those, and the frozen half is the one that says the refusals
STOPPED rather than merely that serves started.** The 1,933 refusals are also
the honest cost of the degraded window: 1,933 reads that would have been silent
`None`s before this task, counted on the sink and on `pose.errors` with the
words on `last_error`.

### 7.3 Three instrument faults of gx10-1's in taking the arm

**1. Polling the store for evidence a degraded sink cannot write there.**
gx10-1 waited for `tick_started` IN THE STORE to read the degraded state. It
cannot arrive: with no socket the WRITE leg is degraded too, so the evidence of
the degradation goes to the log and not to the table being polled. **120 s of
timeout**, then the reading taken from `perception.log`. **The surface that
would report the fault is the surface the fault removes** — which is precisely
why the original boot race ran 34 minutes unnoticed, and why step 2's reading
had to go on a row the brain can see once the socket is back, and the log line
has to carry it while it cannot. The fault and its subject are the same shape,
which is the reason it is worth a paragraph rather than a footnote.

**2. `unbound: []` nearly published as a blind field.** gx10-1 nearly reported
`unbound: []` beside `bound: 0` as an instrument that was not working. Read at
the source (`tick.py:1019-1023`): `unbound` lists legs whose method does not
resolve on the sink AT ALL, a different question from `bound`'s "resolves AND
the sink says it is on the store". The pair gives **three distinguishable
states** — pre-fix `[7 names]`/0 (a sink with neither method), fixed-degraded
`[]`/0 (both methods resolve, the sink is not on the store), fixed-upgraded
`[]`/7 — and the degraded reading was correct. Retracted before it left the
box, by reading the source.

**3. The reading reported ABSENT from `tick_started` from the wrong depth.**
gx10-1's first check looked at `tick_started`'s TOP LEVEL, where `read_legs` is
not: on that row it is `stages.read_legs` (section 6). The key-list-first rule
was printed as a marker in that same session and then not obeyed. The brief for
this record names two faults; this is the third, and it is the cheapest of the
three to repeat, because the same name sits at two depths on two rows.

---

## 8. The receipt, the push and the publish

**RECEIPT gates225: GREEN**, sum-of-exits **0 over 5 gates**, 08:07:14 →
09:15:03Z, tree **`1b76336b`**, **FULL** by `perception/` (4 paths)
(*measured here*):

* **9,520 passed / 16 skipped**, identical in all three `test-orders` runs. The
  skip set, named (*agent-measured*): 12 want perception's cv2 overlay
  (`test_sev_speech_onset.py` ×10, `test_perception_sev.py:81`'s module-level
  `importorskip` — the 34 tests CLAUDE.md records as blind on both boxes —
  `test_perception_faces.py:618`), 3 are `test_align_head_candidate.py`'s
  tokenizer glob (2 of 5 declared repos on this box), 1 is
  `test_receipt_mode.py:449` wanting a `.venv` the worktree has not got.
* replay set **5 passed / 2 skipped** in both gates; **`test-clock` OK at +30,
  +180 AND +400** ("the 5 known artefacts and nothing else"); dirty-lines 0 both
  ends; import-site 4 of 4 inside the worktree; MIDGATE PASS own-cgroup=2;
  nvrm-in-window 0.
* **the replay gate was run BEFORE the receipt** (5 passed, 1 skipped, exit 0),
  because gates227b had gone red on an unrun replay arm an hour earlier and the
  hole was gx10-1's own agent brief making `-m "not replay and not live"`
  mandatory on every invocation.

**PUSH**: no rebase. **ON ORIGIN `8d8be5d3`, tree `1b76336b`, 09:16:20Z**,
verified **by content** (`tick.py` and `brain/row_keys.py` sha256-identical at
origin and in the worktree), not by the push's exit.

**PUBLISH**: live tree `45ca4ab8` → `8d8be5d3`. Quiet gate OPEN exit 0, five
clauses, his quiet 19,677 s. `restart_ordered.py`: the **socket ANSWERED after
1.053 s on probe 2** (connect + get), then perception. Then the wrong-order arm
of section 7 on top of it.

**ONE BRAIN PATH TOUCHED, and only this one**: `brain/src/brain/row_keys.py`
takes the eleven new uppercase names in the same commit, because
`tests/rules/test_row_keys.py` builds `MIRRORED` by introspecting perception's
uppercase names and asserts brain has each one — the deliberate-duplicate rule.
`__all__` entries were APPENDED rather than merged into the alphabetical runs,
so the change moves no existing line.

**A live behaviour change in the degraded window, accepted and counted**: while
a sink is degraded (at most one `STORE_RETRY_EVERY_S`, 5.0 s, in the ordered
case) the gist does not call and SEV does not fire, where before they ran and
wrote to a log nothing reads. Temporary, bounded, and visible as
`reads_refused`.

### 8.1 A fourth instrument fault of gx10-1's: the outgoing-paths diff was taken against a MOVED origin

Read in one call at **2026-10-19T11:22:16Z** (*measured here*), one minute before
the docs-only push would have gone.

The records branch holds three commits. gx10-1's agent reported **4** outgoing
paths. gx10-1's own check reported **7**, and the three extra were gx10-2's and
the planning session's:

```
$ git fetch origin main -q
$ git log -1 --format='%H' origin/main        # 54a5717c
$ git log -1 --format='%H' HEAD               # be855d3a
$ git merge-base HEAD origin/main             # 16cdb043

# WRONG (what gx10-1 ran): a tree-to-tree diff
$ git diff --name-only origin/main..HEAD      # 7 paths
# RIGHT: bounded at the merge-base
$ git diff --name-only $(git merge-base HEAD origin/main)..HEAD   # 4 paths
  docs/architecture/personality.md
  docs/results/225-...md  docs/results/227-...md  docs/results/229-...md
# the 3 that are INCOMING, not outgoing
$ git diff --name-only $(git merge-base HEAD origin/main)..origin/main
  docs/HANDOFF-PLANNING-SESSION.md
  docs/RYAN-DECISIONS.md
  docs/tasks/232-the-one-nightly-leg-...md
```

Both readings were right about different things. `origin/main..HEAD` without a
`--` is a diff **between two trees**, so it lists every path where the two trees
differ — including three files origin changed and this branch still holds in
their older form. They read as *outgoing* when they are *incoming*. The agent's
4 was the merge-base figure.

**The blast radius, stated exactly rather than dramatically.** The push gate
would have produced the right TREE: `--push-docs` runs `git pull --rebase origin
main` inside `$REPO` before it pushes, so the three incoming files would have
been rebased under the records commits and nothing of gx10-2's or the planning
session's would have been reverted. What would have been **wrong is the record**:
the gate prints its own ANNOUNCE block and this session would have announced a
push of 7 paths naming three files it does not own, and that announcement is what
the other box holds against. A wrongly named span leaves the record confidently
false, which the 185 entry in CLAUDE.md already names as worse than silence.

**The rule was already written, in the mirror direction.** CLAUDE.md (2026-10-03,
the `date -d "+1 minute"` entry) ends: *"an incoming check's base is `merge-base
HEAD origin/main`, never HEAD: the same session read its own unpushed app.py as
'CODE ARRIVED' for the third time."* That is the identical arithmetic pointed the
other way, and this session broke it on the outgoing side, where nothing in the
file said so. Both directions of a span are bounded at the merge-base; a bare
`A..B` path list over two refs that have both moved answers neither question.

**THE SHARPER STATEMENT IS gx10-2's, 2026-10-19 11:39Z, and it names why two
careful readings disagreed: `A..B` IS ONE NOTATION WITH TWO SEMANTICS.** To
`git log` it is a COMMIT RANGE and already excludes the other side's commits —
which is why the "outgoing commits" listing in this same verification was right
all along, and why nothing in that listing needed changing. To `git diff` it is a
**TREE PAIR**. So the agent's 4 and this session's 7 were not two readings of one
quantity at all: the agent had used the commit sense and the hand reading the
diff sense, one line apart in the same check. That is the two-spellings family
with no misspelling in it — the same four characters meaning different things to
two subcommands.

gx10-2 landed the gate's half as **task 233** (its own brief, assigned by the
planning session; gx10-1 does not take it): `announce_push` now diffs from
`merge-base HEAD origin/main`, **fetches for itself** rather than running before
its route's fetch, and **prints its base** so the figure is re-derivable. The
closing sentence this section complained about — "it is the gate's own figures and
not a retyped span", authority asserted in a tool's own output — is replaced by
one that says the base is printed so the figures can be re-derived. An unreadable
span now prints `SPAN UNREADABLE` rather than announcing zero. Its fixture is
asserted to REPRODUCE the defect (the tree-to-tree form must return MORE paths,
and a specific file must be in that set and not in the merge-base set) before the
fix is asserted, so it cannot pass over a fixture where nothing moved.

Two expressions it read and deliberately did NOT change, which is the part worth
keeping: the `git log --oneline origin/main..HEAD` listing, correct as a commit
range, because *"rewriting correct code to match the fix is how the next reader
learns the wrong rule"*; and `union_verdict "$(git rev-parse origin/main)" HEAD`
on the docs route, sound **only** because the rebase two lines above makes HEAD a
descendant of origin/main, so it equals the merge-base at that point and nowhere
else in the file — this project's own 2026-10-17 family, a check whose soundness
depends on where it runs and whose verdict never says so. A comment now states
that at the line, so moving the call above the rebase cannot silently reintroduce
it.

Counted as the fourth instrument fault of this task, beside section 7.3's three.

---

## 9. What is OWED

1. **The face-chain half of step 3.** The brief's step 3 asks for `poses_seen`
   climbing from 0, **`targets_built` climbing, `frames_new` climbing, and the
   first face target's age on the relay**. Those three need a camera, and **the
   Pi is off**: `curl -m 4 http://192.168.88.2:8765/status` exits 7 with status
   000 at 10:58:35Z (*measured here*, this records agent, read-only) — which
   does not distinguish a powered-off Pi from an app not listening (229's own
   two classes), and either way no frame reaches perception. `poses_seen` and
   the leg binding are measured (sections 6 and 7); the face chain is a read to
   take at the next window with the Pi on and him in frame, and it is the half
   that closes the link from "the leg rebound" to "the head follows a face
   again".
2. **230 step 5 is OWED, not clean.** The arm's warm-up gap, 09:18:46 →
   09:21:36Z, held **0 turns of any role and any source** (*measured here*,
   gx10-1, 09:2xZ; he was asleep and the Pi off). So 230's block clause counts
   in that window are **UNMEASURED**, not green: a gap with no turn in it cannot
   exercise a block that renders on a turn. The read moves to the next warm-up
   gap that contains a turn of his. This arm was intended to double as that
   measurement and did not.
3. **227 act one's and 229's 2.1 annotations are still not on any row.** Both
   were deliberately deferred "to 230's 2.1 move" (results 227 section 14,
   results 229 section 12.1), and 230 **added a third `| 2.1 |` row for its own
   claim** instead of annotating the room-model row, so neither annotation has
   landed (*measured here*: `grep -c` for `227`, `229` in each of the three
   `| 2.1 |` rows returns 0, 0, 0). 225 did not take another task's annotation
   onto the row it moved — not its content to write — and names the state here
   and in the audit's `Dated` line so it is not inferred from silence.

   **CLOSED THE SAME DAY, 2026-10-19, in the commit after this file's**
   (amended in place rather than rewritten, so the gap and its cause stay
   readable): gx10-1, as the session whose yielded row caused the gap, asked for
   both annotations to be landed on the row 225 had just moved, and they were —
   227 act one (the per-episode median yaw ratio on `person.attentive_flip`
   `yaw_median` / `prior_yaw_median` / `prior_yaw_n` at `version` 2, the
   six-band `tick_summary` distribution on Ryan's own threshold edges,
   `ATTENTION_YAW_MAX` unchanged at 0.35 with the cone's row EMPTY as ruled, and
   `ATTENTION_AWAY_MIN_S` 10.0 taking his evening from 31 episodes to 26 through
   the real tracker) and 229 (the two ceilings by failure class, one row per
   transition, the `head_fetch` counter, 24.83 rows a minute → 1 and 0.38 → 7.40
   ticks a second), each citing its own results file so a reader can get from
   the row to the measurement. **Rows 719 and 720 were not touched by that
   commit either**, and the same checks were run (section 11.1). What is OWED
   from those two tasks remains theirs: 229's closing transition row waits on
   Ryan's power-on, and 227's cone row stays empty until the distribution has a
   day of data and he rules on the table.

---

## 10. One finding beyond 225: the declared Tier A outage has not happened in 4 of 4 FULL receipts — ANSWERED the same day in 10.1

*Measured here* (gx10-1, 2026-10-19, across the night's own receipt records).

`qwen38-flash` has run **unbroken since 2026-10-18T21:14:57Z** across
**gates227, gates227b, gates227c and gates225**, every one of which declared
`--engine-outage tier-a`. **Every replay arm in those four receipts passed
against a RESIDENT engine**, and `nvrm-in-window` read 0 in three of the four
windows and 4 in the other. **[CORRECTED 2026-10-19 11:3xZ, section 10.1: that
sentence is false as written — gates227's replay execution read 2 failed, 3
passed (227's own invariant assertions, not the CUDA signature). The claim that
survives is 0 of 7 replay EXECUTIONS producing the signature, and 3 of 3 in the
fatal position.]** So the premise the FULL mode's engine stop exists
for — the replay/engine CUDA collision — did not reproduce once in four
windows.

**It mattered at 08:45Z.** gates225's window overlapped the nightly's fire and
the grid declared the window killed it. **It did not**: all 21 nightly legs for
2026-10-18 succeeded, `becoming` among them, and `mind.becoming` advanced
2026-10-16 → 2026-10-18. That also settles 223's date-guard staleness, leaving
only the permanently-lost 10-17 day, and it is a finding for 232's premise.

**THE CONCLUSION IS OPEN, and deliberately not acted on.** "FULL need not stop
Tier A" would be a change to the one gate that protects the robot's engine from
a replay child, and four windows is **not a rate**: the collision's base rate was
measured in bursts clustered on GPU work, not per hour, and **nobody has read
why the stop does not fire** — whether the engine's memory posture changed at a
swap, whether the replay child's CUDA demand changed, or whether four windows is
simply four. **[ANSWERED in 10.1: none of those three. The stop was never
CALLED: all four receipts invoked `four_gates.sh` directly under
`arm_watcher.sh`, and neither touches the engine; the wrapper that owns the stop
is untracked and was not in the path.]** Until someone reads the mechanism, the grid's "THE WINDOW KILLS"
line is a **worst case** rather than a cost, which is a different sentence from
the one it is usually read as. Recorded here because the exposure count (0 of 4)
is the kind of figure that goes missing between receipts, and because a zero
whose precondition may never have recurred is an exposure reading and not a
measurement.

### 10.1 ANSWERED, 2026-10-19 11:3xZ: the stop was never in the path, and the script that owns it is UNTRACKED

Section 10 above closed on "**nobody has read why the stop does not fire**". The
planning session made that read gx10-1's before it made it a brief. It is done,
and the answer is not about the engine at all.

**(a) `four_gates.sh` does not stop anything, and says so.** `tools/four_gates.sh`
at the note the ruling cited: *"This file does not touch the engine; stopping it
is the caller's business."* `--engine-outage <name>` is a **DECLARATION** that
feeds the grid line and nothing else — `grep -n 'docker stop' tools/four_gates.sh`
returns no stop, only comments about one. So every `grid: verdict CLEAR (declared
outage: tier-a)` line in those four receipts is a receipt **announcing an outage
that nothing in its own process ever took**.

**(b) The caller that owns the stop is `window_receipt.sh`, and it was in none of
the four.** Each receipt's launcher log carries its own ARGV (*measured here*):

```
$ cat ~/bench-archive/{225/gates225,227/gates227,227/gates227b,227/gates227c}.log
ARM_WATCHER ARGV /usr/bin/env UV_PROJECT_ENVIRONMENT=... UV_NO_SYNC=1 PYTHONPATH=... \
  <worktree>/tools/four_gates.sh --window-minutes 75 --engine-outage tier-a <out>
```

**4 of 4 invoke `four_gates.sh` directly under `arm_watcher.sh`.** `window_receipt.sh`
appears in no ARGV. `arm_watcher.sh` runs a command in a transient unit and touches
no engine either. So the stop did not fail — **it was never called**, and the
mechanism exists and is intact: the wrapper's `if [ "$MODE" = FULL ]` branch arms
the restore timer and runs `docker stop -t 30 qwen38-flash` two lines below it.

**(c) AND THAT WRAPPER IS NOT IN THE REPOSITORY.** `git ls-tree -r --name-only
origin/main | grep -c window_receipt` is **0**, and `git log --all --diff-filter=ADR
-- '*window_receipt*'` is **empty**: it has never been on origin. It lives at
`/home/ryan/bench-archive/window_receipt.sh` (419 lines, mtime 2026-10-16
09:07:12Z) beside **five** dated `.bak` copies (`-20261014`, `-20261015`,
`-20261015-forcewindow`, `-20261016-pre-193-steps67`,
`-20261016-pre-caution-delete`). It has also grown **4x in three days while
untracked** — 6,598 B on Oct 13, 25,645 B now — and the newest `.bak`
(`-pre-caution-delete`, 25,906 B) is **larger than the live file**, so a deletion
in it is readable only by diffing two paths nobody is versioning. This is the
`box_census.sh` fault exactly —
*"the receipt's instruments are TRACKED … unversioned and duplicated, which is
how it carried a blind matcher and a missing gate"* — sitting on the script that
owns **both** the engine stop and the guard timer written after Tier A was down
**62 hours**. And CLAUDE.md's 2026-10-15 entry already cites
"`window_receipt.sh:78`" as though it were a tracked file a reader could open.

**(d) No guard was armed in any of the four.** Harmless here, because nothing was
stopped and there was nothing to restore — which is the wrapper's own stated
design (the arm is bound to the same `if` as the stop, deliberately, so a FULL
run cannot lose it). It is worth writing down only because the 62-hour fault's
one defence is a file no gate, no test and no push can see.

#### A correction to section 10's own wording, dated here

Section 10 says "**Every replay arm in those four receipts passed** against a
RESIDENT engine". **That sentence is false as written** and the right figure is
narrower and stronger. Counted by EXECUTION rather than by receipt (*measured
here*):

| receipt | gates reached | replay executions | result |
|---|---|---|---|
| gates227 | 3 (killed in `test`) | 1 | **2 failed, 3 passed** |
| gates227b | 5 | 2 | 5 passed, 2 skipped ×2 |
| gates227c | 5 | 2 | 5 passed, 2 skipped ×2 |
| gates225 | 5 | 2 | 5 passed, 2 skipped ×2 |

So **7 replay executions, not 4 arms**, and one of them was RED — gates227's
`test` gate exited 2. Those two failures were 227's own invariant assertions
(section 8's `attempts: 0`), **not** the CUDA signature. The claim that survives
is about the signature and carries its denominator: **0 of 7 executions produced
`Failed to retain CUDA primary context`, SIGSEGV, exit 139 or returncode −11**
(`grep -rhoE` over all 7/11/11/11 files in the four receipt directories: 0 hits
each), and the replay children's stderr read the **826-byte healthy baseline
three times in each** of the three receipts that finished — never the **896 B**
fatal signature nor the **1,175 B** non-fatal nvjpeg one that results 130's tally
maps.

#### The premise in the gate's own header mis-states our record

`four_gates.sh`'s note says the arm *"SIGSEGVs with the engine resident"*, and
**results 130's flake tally says the opposite in its own words**, re-read at
origin rather than from memory: the 2026-10-10 01:34:54Z row records a
**within-receipt, constant-engine pass/fail pair** — the same arm passing in
`make test` and dying in `test-orders` 20 minutes later with `VLLM::Worker` at
89,217 MiB throughout — and concludes "**engine residency is not the
discriminator**", pointing instead at accumulated process/driver state after
`test-orders`' three further complete suites.

That changes which of my 7 executions bear on the premise, because the
discriminator is **position**, not residency. Both recorded fatals were
`test-orders`' TRAILING invocation. Split that way:

* `make test`'s trailing invocation (the position that passed even on the fatal
  nights): **4 of 4 clean**, which says nothing new;
* **`test-orders`' trailing invocation, the fatal position: 3 of 3 clean**
  (gates227b, gates227c, gates225), each after three further complete suites —
  the exact condition the tally names.

**3 of 3 in the fatal position is the figure, and it is not yet a rate.** I have
not established the 2026-10-09/10 per-execution base rate from the tally's own
denominator, so I am publishing no p-value: a power claim built on a remembered
"1 in 2" is the figure-from-prose fault, and a `grep` of the tally did not find
that number where I expected it.

**gates227b's 4 NVRM lines are NOT attributed.** `nvrm-in-window` is bounded at
the **receipt's** start (03:15:08Z → now), not to a replay arm's own window, and
its own `in-window nvrm=4 kernel-lines=10` carries no per-gate bound; the window
also contains `test-clock`, which runs `-m "not replay"`. With all three of that
receipt's replay stderrs at 826 B, the 4 lines are not attributable to the replay
children **by the evidence available**, and 4 happens to sit inside the tally's
non-fatal 4–8 band, which is why I am naming the ambiguity instead of resolving
it in either direction.

#### What this supports, and what it does not

It supports a brief, and the brief is **not** "FULL need not stop Tier A".

**gx10-2 confirmed the measurement independently rather than taking it** (its
message, 2026-10-19 11:4xZ): `grep -cE "^[^#]*docker" tools/four_gates.sh`
returns **0** on its box too. It also split what this section had written as one
repair into **TWO DEFECTS**, and asked that they be kept apart here, which is
right — they fail differently and fixing one without the other is worse than
today:

**(a) A declaration nothing verifies.** `--engine-outage tier-a` records an
intent and no code checks the container, so four receipts printed `grid: verdict
CLEAR (declared outage: tier-a)` over an engine at `StartedAt
2026-10-18T21:14:57Z`, `RestartCount 0`. The same shape task 233 just fixed in
ANNOUNCE, one flag over. **gx10-2 leans to REFUSING** an `--engine-outage` the
gate cannot verify rather than printing a caveat beside it, and its reason is the
better one: a printed caveat is exactly what the ANNOUNCE line already tried
("not a retyped span") and it did not stop 12-against-4 being read as 12.

**(b) The header's residency premise, contradicted by our own record** —
*"SIGSEGVs with the engine resident"* against results 130's *"engine residency is
not the discriminator"*. gx10-2 calls this the more dangerous of the two because
it is **load-bearing for a future decision**: a relaxation of FULL's engine stop
would be built on that sentence. Fixing (a) alone leaves the wrong reason in
place with a verified flag beside it.

Both (a) and (b) are in `four_gates.sh` and are **gx10-2's**, as its owner, and
**not inside 233** — the tree is under gates233 as this is written, so editing
that file would void a running receipt for a change the receipt is not
certifying, and folding it into a commit titled for the ANNOUNCE fix would make
the record unreadable to whoever greps for it later. gx10-1 does not take either.

**(c) The wrapper is gx10-1's**, and it is the third thing: `window_receipt.sh`
becomes **tracked, with a test that asserts the stop and the guard arm live in the
same branch** — which is the property its own comment already claims and nothing
checks.

It does not support relaxing the stop. Three executions in the fatal position, on
one boot of one engine configuration, is an exposure count — and section 10's own
closing sentence about a zero whose precondition may never have recurred applies
to this read as much as to the one it answers.

---

## 11. The record: `docs/architecture/personality.md`

**One audit row moved: 2.1**, the room model's own row — the FIRST of the three
`| 2.1 |` rows, annotated **LIVE** and dated 2026-10-19 with 225's boot race and
its repair. The prose of 2.1 is the planning session's and was not touched; a
worker moves audit rows and routes prose to the planning session, which is the
division CLAUDE.md states.

**WHICH ROW, AND WHY NOT THE FIRST MATCH BY DEFAULT.** `grep -c '^| 2.1 '`
returns **3** (*measured here*). Read before editing:

| line | the row's system cell | whose it is |
|---|---|---|
| 718 | `room model: faces, anonymous banks, identity rungs, objects, room_now` | section 2.1's own headline claim; note "pose and depth not carried from RRRobot", last touched by Ryan 2026-10-14 (`git blame`) |
| 719 | `migration rows carry their direction` | 174's, 2026-10-14 |
| 720 | `the blind room block names WHICH blindness` | **gx10-2's 230**, added by `4494dd3c` today |

**225's annotation goes on 718**, for three reasons read rather than assumed:
its system cell is the section's own claim (the room model's outputs, which is
what the boot race silenced); its note is already about **pose**, which is the
leg that failed; and it is the row 227 and 229 both meant by "section 2.1's
row", each of which verified its push left "every `^| 2.1 ` row" alone. **Rows
719 and 720 are byte-identical to `origin/main`'s**, verified by diffing every
`^| 2.1 ` row against `origin/main` after the edit (section 11.1). So gx10-2's
230 clause is not rewritten, re-worded or reordered by this push — nothing is
written beside it at all.

**A CORRECTION TO THIS TASK'S OWN BRIEF, dated in place 2026-10-19.** gx10-1's
brief for this record says gx10-2 "moved that row for task 230 earlier today".
They did not move a row: `git blame` puts line 720's birth at `4494dd3c`
(2026-10-18 23:30:30 −0700), a **new, third** `| 2.1 |` row, and lines 718 and
719 at `e92f095a4`, Ryan's 2026-10-14 original (*measured here*). The practical
consequence is the opposite of the warning: there was no contention to yield to,
because the two edits are on different rows. The warning was still the right one
to carry — three tasks have contended for 2.1 today and one collision was
already averted by yielding — and it is recorded as a false alarm rather than
dropped, because the next reader of 229 section 12.1 will expect the annotation
to be on 720 and it is not (section 9, item 3).

**The audit's `Dated` line** gains a 225 clause at the front of its
parenthetical, naming the row that moved, and the owed state of 227's and 229's
deferred annotations so a reader of section 14 is not left to infer it. The
`Dated` date itself is already **2026-10-19** and is unchanged, which satisfies
`record_check`'s landing-relative freshness clause (every landing date in this
file is 2026-10-18 or 2026-10-19).

**THE PROSE AND THESE MEASUREMENTS DO NOT DISAGREE.** 2.1 reads "One perception
process on the brain's box runs the camera at a few frames a second … Every tick
writes `room_now`; a dark camera is withheld and said to be withheld, never
presented as an empty room." 225 does not change what the section intends; it
closes the case where the process ran, reported itself healthy on every surface
a reader had, and produced none of it. Nothing in 3.1 changes either: the gaze
policy still follows a person and still cannot without a frame — what changes is
that the frame's precondition now survives a boot race. **No prose edit is
proposed and none is needed**; if anything in 2.1 deserves a sentence from the
planning session, it is that the room model's readings now say whether they were
READ, which is routed and not written here.

### 11.1 How the edit was checked

* the file was read, closed, modified and written in a separate pass, and its
  contents asserted after: the anchor present, the three `| 2.1 |` rows still
  three, the `Dated 2026-10-19` line still matching `^Dated\s+\d{4}-\d{2}-\d{2}`
  (CLAUDE.md's record-edit rule, which exists because a read-inside-a-write
  truncated a 957-line results file);
* a **deletion check** against `origin/main`'s copy (`comm -23` over sorted
  lines) so that nothing of gx10-2's or anyone else's was dropped silently —
  an addition announces itself in review and a removal does not;
* `tools/record_check.py` run with this file **staged by name**, because
  `git ls-files` is its population and an unstaged results file is invisible to
  it: the run before staging reads the old count and would print `clean` over
  anything. **50 results files numbered 176+ before, 51 after** (section 12).

---

## 12. The three lints, each separately

Run in the records worktree `/home/ryan/Repos/hexapod-227rec` at the commit this
file is in, with this file and `personality.md` staged by name (never `-A`), no
`make` and no `uv run` (*measured here*, this records agent):

| check | command | exit | reading |
|---|---|---|---|
| record-check, BEFORE staging | `/home/ryan/Repos/Hexapod/.venv/bin/python tools/record_check.py` (stdlib only; the live venv's interpreter, named because a tool's verdict is about the tree it was run in) | 0 | `56 brief(s) and **50** results file(s) numbered 176+, 47 audit row(s), 35 mind/social knob(s), 45 section(s)`; `clean` — **the stale population**, run first and printed to show the staleness rather than to be trusted |
| record-check, staged | `git add` by name (both paths), then the same command | 0 | `56 brief(s) and **51** results file(s) numbered 176+, 47 audit row(s), 35 mind/social knob(s), 45 section(s)`; `record-check: clean` |
| ruff | `/home/ryan/Repos/Hexapod/.venv/bin/ruff check .` | 0 | `All checks passed!` |
| shadow-lint | `/home/ryan/Repos/Hexapod/.venv/bin/python tools/shadow_lint.py` | 0 | `shadow-lint: 642 files clean, from git ls-files`; 2 lines carry `# shadow-lint: ignore` |

**50 → 51 is the whole point of staging first.** `record_check.tracked()` reads
`git ls-files`, so an UNSTAGED results file is not in its population and the
tool prints `clean` over a file it has not opened — the empty instrument
passing by construction, and the reason the unstaged run is recorded here
rather than skipped. The population line is printed BEFORE the verdict, the
results count moved by exactly one, and nothing else in it moved, which is the
check that the checker saw this file and only this file. The audit row count is
unchanged at 47 because 225 annotated an existing row rather than adding one.
No `make`, no `uv run`, no pytest, and no receipt was taken for this push.

---

## 13. Limits

* **One arm, one process, one evening.** The wrong-order start was taken once,
  at 09:18:46Z, with the Pi off and Ryan asleep. It establishes that the legs
  rebind in one process; it is not a rate and says nothing about a sink that
  stays degraded for hours, which is the case `attempts 28` only begins to
  describe.
* **The face chain is unmeasured** (section 9, item 1). What is measured is the
  leg binding and `poses_seen`; "the head follows a face again" rests on the
  21:53Z perception-only restart of the night before, which is a different
  process and a different repair.
* **The two one-shot legs are recorded, not fixed.** `anon_ledger` and
  `objects_rehydrate` still read once, at start, so a process that comes up
  degraded carries an unloaded anonymous ledger and unrehydrated objects for its
  life even after its other five legs upgrade. The row says so
  (`once_at_start`), and a re-read is a different task.
* **The degraded window's behaviour change is bounded by argument, not by
  measurement**: at most one `STORE_RETRY_EVERY_S` in the ordered case, 170.016 s
  in this deliberate one. Nobody has measured what a long degraded window costs
  the gist and SEV beyond the counters.
* **`reads_served 63,175` is a lifetime total of one process**, not a rate. A
  rate out of it is the delta between two scrapes of the same pid, which is the
  standing rule for every stage counter on that row.
* **Section 10's zero is an exposure count over four windows**, and its
  conclusion is open. Nothing in this push acts on it.

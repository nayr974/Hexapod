# Results 251: the receipt's tests do not read the live container

Box: **gx10-1** (build and publish). Worker: the `build251` session,
2026-10-22. Brief:
`docs/tasks/251-the-receipt-s-tests-do-not-read-the-live-container.md`.
Originally gx10-2's item, reassigned to gx10-1 by the planning session because
it blocked every LIGHT receipt on this box.

Span: **three paths** — this results file, `tests/test_four_gates.py` and
`tools/four_gates.sh`; `gates251` read `span: 3 path(s)` (§8).
Classifier: **FULL** — *"`tools/four_gates.sh` is shared test infrastructure,
which reaches tests this span does not name."*

**No audit row in `docs/architecture/personality.md` moves, and none was
moved.** 251 changes what the receipt *records* and what its tests *drive*;
the code paths are `tests/` and `tools/`, nothing the robot does or says is
touched, and no section of `personality.md` makes a claim this span could make
true or false.

**Provenance labels used throughout:** *measured here* = by this session on
gx10-1; *measured by the planning session* = by the orchestrating session on
this box; *relayed from gx10-2* = that session's own reading, not re-derived
here.

---

## 1. The fault: two axes, and one operational consequence

Nine arms in `tests/test_four_gates.py` invoke the real `tools/four_gates.sh`
with a declared `--engine-outage tier-a`. The script maps `tier-a` to the
literal container `qwen38-flash` (`four_gates.sh:745` on `591e1041`) and
**refuses while it is running**, exiting 2 — and the arms assert 0.

So the arms' verdict was a function of **the box and the receipt phase
together**, never of the tree:

| where | engine | reading | provenance |
|---|---|---|---|
| gx10-1, Tier A serving | up | **9 failed, 97 passed**, pytest exit 1 | planning session, `~/bench-archive/251/before-engine-up.log` (387 lines, container state in its header) |
| gx10-1, inside a FULL receipt | stopped by the receipt | the same nine pass | planning session (`gates241b` read `sum-of-exits 0`) |
| gx10-2 | n/a | the same nine pass, **always** | relayed from gx10-2 |

**The two-axes framing is the gx10-2 session's, and so is this sentence:** the
same receipt mode, from the same tree, is green on one box and red on the
other, with the difference living entirely in whether a container name
resolves. On gx10-2 `qwen38-flash` does not exist, so `docker inspect` exits
non-zero, the script takes its **UNREADABLE** branch (`:748`), the refusal
never fires, and the nine pass **for a reason unrelated to anything they
assert**.

**The consequence that made it urgent is the planning session's, measured:**
gx10-1 could not pass a LIGHT receipt at all while Tier A served. `gates243`
proved it this afternoon — `sum-of-exits 2 over 2 gates, lint 0 test 2`,
`anchored-FAILED 9`, the same nine names.

The nine: `test_THE_GRID_DOES_NOT_HOLD_AND_THE_GATES_RUN`,
`test_THE_WINDOW_IS_THE_CALLERS_CEILING_end_to_end`,
`test_FORCE_WINDOW_IS_ACCEPTED_AND_IGNORED_AND_SAYS_SO`,
`test_A_CLEAR_WINDOW_SAYS_CLEAR_AND_RUNS`,
`test_A_CALLER_SUPPLIED_STAMP_IS_LABELLED_AS_ONE`,
`test_AN_UNREADABLE_GRID_IS_NOT_AN_EMPTY_ONE_in_the_verdict`,
`test_THE_VERDICT_LINE_NAMES_THE_IN_FLIGHT_JOB_IT_KILLS`,
`test_A_COMING_FIRE_IS_NAMED_WITHOUT_THE_IN_FLIGHT_WORDING`,
`test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL_and_names_what_it_kills`.

---

## 2. The seam, and the two wrong places the repair was nearly made in

This is the most instructive part of the task and it is written at length for
that reason.

### 2.1 First located at eleven call sites

The planning session's brief located the repair at **eleven `--engine-outage`
argv sites**, by line: `1936, 2017, 2026, 2076, 2095, 2124, 2156, 2230, 2260,
2313, 2425`. Re-derived here on `591e1041`: all eleven still resolve. The
planning session's own note on that is worth keeping — those numbers were
taken that morning, relayed to gx10-2 and relayed back **unverified**, and
they survived only because 242's 164 added lines went in *after* `:2425`.

**The count was wrong, though, and in the direction that matters.** Measured
here: `--engine-outage` occurs **19 times** in the file; **13** of those are
exact-token argv or parametrize constants and 6 are prose (`:857`, `:2307`,
`:2428`, `:3151`, `:3156`, `:3376`). The two the brief's eleven missed are
`:2180` (a parametrize tuple feeding
`test_THE_ARGUMENTS_ARE_REFUSED_BEFORE_ANY_DIRECTORY_IS_MADE`, which refuses
at parsing and never reaches `docker`) and `:3388` (the refusal arm, which
already goes through `_run_gates` and plants its own container). The 13 sit in
**12 functions** — `:2017` and `:2026` are two argv sites in one arm.

### 2.2 Then relocated to the wrong one place

The gx10-2 session's reading moved the repair to **one** place rather than
eleven, which is the right conclusion, and named `_receipt`'s default env at
`:809` (`env=env if env is not None else _stub_make(tmp_path)`), which is the
wrong mechanism: **none of the eleven calls `_receipt`.** Each builds its own
env and calls `subprocess.run` directly. Fixing `:809` would have changed
nothing for any of them.

**Its own diagnosis of why is the finding, relayed from gx10-2 and not
re-derived here.** Its locating regex was `run(`, which matches **inside**
`subprocess.run(`, so it reported a local `run()` wrapper that does not exist
— confidently. The general shape is worth the entry: a pattern that is a
substring of a longer, more common token **fails toward CONFIRMATION**, not
toward zero. Every other pattern fault in this project's record fails toward
an empty answer, which at least reads as suspicious; this one hands back a
plausible mechanism.

### 2.3 The real seam: `_stub_make`

`_stub_make` (`:813` on `591e1041`) makes `tmp_path / "bin"`, writes `make`
into it, chmods it, and returns

```
{**os.environ, "PATH": f"{stub}:{os.environ['PATH']}",
 "FOUR_GATES_MODE_TOOL": _mode_tool(tmp_path, mode)}
```

Measured here on `591e1041`: **41 call sites** (definition excluded), of which
**26** spread it into a local dict as `{**_stub_make(tmp_path), …}`, 7 pass it
as `env=_stub_make(…)`, 6 assign `env = _stub_make(…)`, plus `:809` and a
named local at `:2473`. A `docker` written into that same `bin` directory
therefore reaches every one of them, and `_receipt`'s default inherits it too.

**`_stub_make`'s own docstring already argues for this repair, one dimension
over.** It records that 193 made the gate list a function of the working
tree's own diff and that this reached these tests: `gates193b` passed with
five gates because its span touched `four_gates.sh` and classified FULL, and
the first LIGHT landing (195) turned eleven arms red at once with no edit to
them. Its stated remedy is 160's — *declare what the test is ABOUT; an arm
that wants something asks for it, every other arm gets the default and keeps
the meaning it was written with.* The **mode** was declared there. The
**container** was not. This change finishes a job the helper describes.

---

## 3. What was built

### 3.1 The container is declared the way the mode already is

`_stub_make` gains a `docker=` keyword beside `red_gate=` and `mode=`,
defaulting to `DOCKER_STOPPED`, and plants `docker` into the `bin` directory
it already owns (`tests/test_four_gates.py:950` now; helpers at `:843-948`). A
declared outage then **proceeds**, which is what the nine were written for.
`docker=DOCKER_RUNNING` asks for the other state; `docker=None` plants
nothing.

Eleven of the thirteen sites needed no edit at all. **Two did:**

* **`:2313`, `test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL`, builds its env
  by hand** — `{**os.environ, "PATH": …, "FOUR_GATES_MODE_TOOL":
  _mode_tool(…), "CENSUS_CALLS": …}` — and never calls `_stub_make`, so the
  seam does not reach it. It calls `_stub_docker` directly, into the same
  `bin` directory its own `make` stub uses.
* **`_run_gates` (`:3142`) builds its env independently** of `_stub_make` and
  takes its stub directory from its caller, so the new default cannot override
  the running container `:3388`'s refusal arm needs. Its two callers now get
  that container from `_stub_docker`. Their old stub printed
  `'true 0001-01-01T00:00:00Z'` — **two fields**, which would have stopped
  matching the script's read as soon as §3.3 gave it a third, independently of
  anything in this brief.

**The name reads slightly wrong**: `_stub_make` planting `docker` is a helper
doing two things under one of their names. `_stub_box` is the honest name. Not
taken, because renaming 41 call sites inside a SHARED_INFRA span is its own
task and would have made this diff unreadable.

### 3.2 The stub's invocation is asserted, not its presence

A stub on `PATH` that the script resolves past would pass a presence test in
full while the live binary answered the question. With **one** seam feeding
everything, that failure would make all thirteen sites pass wrongly at once —
the state this brief exists to end, restored silently. So the stub appends its
own argv to a sentinel (`_docker_calls`, `:856`) and
`test_THE_PLANTED_DOCKER_IS_REACHED_AND_NOT_MERELY_ON_PATH` (`:3598`) reads it
back: the file must exist, the call must be an `inspect`, and it must **name
`qwen38-flash`** — the name the script resolved, not the one the test passed.
It then asserts the receipt carries `tier-a verified stopped (qwen38-flash`,
which on this box, with the engine up, is reachable only through the stub.

`test_EVERY_OUTAGE_SITE_IN_THIS_FILE_PLANTS_ITS_OWN_CONTAINER` (`:3644`) is
the structural half, built in
`test_EVERY_ARM_THAT_DRIVES_THE_REAL_SCRIPT_PINS_ITS_MODE`'s shape and
resolving the same two hops (the env built by a helper the call invokes; a
`stubdir` built by the caller of `_run_gates`), so a fourteenth outage site
cannot land in the hole. Its discriminator is an **exact** string constant
equal to the flag: prose embeds the flag in a sentence, an argv list does not.
The matched sites are printed with their line numbers, and the functions that
carry the flag but drive nothing are **exempt and printed**, never silently
dropped.

### 3.3 `tools/four_gates.sh`: the affirmative line, and the right stamp

**(a) The PROCEEDING branches threw the verification away.** `OUTAGE_SEEN` was
set at `:748` (UNREADABLE) and `:764` (verified stopped) and printed at only
two sites, `:788` (`grid: NOT CONSULTED`) and `:800` (`grid: verdict CLEAR`).
A FULL receipt with a declared outage reaches neither: it reaches the two
PROCEEDING branches at `:830` and `:832`, which printed
`(grid exit $GRID_RC, outage ${OUTAGES})` — **the argv token**. Both now print
`${OUTAGE_SEEN:-NOT VERIFIED}` beside the declaration (`:874`, `:876` now),
making three states readable: declared-and-verified, declared-and-UNREADABLE,
and declared with nothing read.

The planning session's note that `${OUTAGE_SEEN:-nothing to verify}` at
`:788`/`:800` is safe as written was **checked here at the loop and holds**:
with `$OUTAGES` non-empty, UNREADABLE assigns, verified-stopped assigns, and
the running case exits 2, so every iteration assigns and the default there can
only mean nothing was declared. One degenerate input defeats it — see §6.4.

**(b) The refusal cited the wrong instance.** The single `docker inspect`
(`:746`) formatted `'{{.State.Running}} {{.State.FinishedAt}}'`. With
`Running` true, `FinishedAt` is the **previous** stop: `gates241b`'s refusal
printed `docker inspect: true 2026-10-22T10:04:45.831318538Z` beside the words
`IS RUNNING` over a container that had started at `11:15:02.833Z`. The verdict
keyed on `Running` and was right; the evidence under it read like a stopped
container.

**Not repaired by re-pointing the format at `StartedAt`**, which is what the
brief's amendment asked for. The one call feeds **both** branches, and the
`*)` branch writes `verified stopped (<name>, finished <stamp>)`, where
`FinishedAt` is exactly the right stamp and `StartedAt` would name when a
container that is now down last came up. So the read carries all three fields
and each branch names its own (`:761`, `:775`, `:785` now). The departure is
recorded in a `#:` block at the site with its reason, per the brief.

The fields are read **by name** with `read -r _running _started _finished`
rather than by `${_state#* }`, which takes everything after the first space —
correct for two fields and silently wrong for three, and would have put both
stamps into the stopped line as one string.

### 3.4 Three arms over the script's own output, one per container state

| arm | state | asserts |
|---|---|---|
| `test_A_PLANTED_STOPPED_CONTAINER_IS_VERIFIED_ON_THE_PROCEEDING_LINE` (`:3776`) | planted stopped | the PROCEEDING line carries `outage tier-a; tier-a verified stopped (qwen38-flash,`, no `NOT VERIFIED`, and still carries `THE WINDOW KILLS` |
| `test_A_BOX_WITH_NO_DOCKER_SAYS_UNREADABLE_ON_THE_PROCEEDING_LINE` (`:3807`) | no `docker` on `PATH` at all | `tier-a UNREADABLE (no docker, or no such container: qwen38-flash)`, and neither `NOT VERIFIED` nor `verified stopped` |
| `test_A_PLANTED_RUNNING_CONTAINER_REFUSES_AND_CITES_STARTEDAT` (`:3840`) | planted running | exit 2, `qwen38-flash IS RUNNING`, `StartedAt=<planted>`, and `FinishedAt=<planted> is the PREVIOUS stop`, with the two stamps asserted **unequal** first |

All three use a planted repo and a planted census rather than `_run_gates`,
because `test_THE_OUTAGE_CHECK_HAS_THREE_OUTCOMES_AND_ONLY_ONE_REFUSES`
records that two earlier end-to-end arms for exactly these states were
withdrawn: the script refuses beside a foreign pytest by design, and inside
`test-orders` the suite **is** that pytest.

**The no-docker state needed building.** `docker` lives in `/usr/bin` beside
`git`, `python3`, `sed`, `tr` and `date`, so dropping the docker-bearing
directories would take the script's whole toolchain with it and the arm would
go red for a reason unrelated to its subject. `_no_docker_env` (`:900`)
replaces each such directory with a farm of symlinks to everything else in it
— 2,030 links, 65 ms, measured here — and then **asserts the absence with
`shutil.which`**, the same resolver the shell uses, naming the replaced
directories in the message, plus the presence of eight needed binaries so a
broken farm cannot read as a finding about the script.

---

## 4. The proof: the engine-up run, twice, by two sessions

The acceptance figure for this span is the file passing **with the live
container running**, which is the state that produced the fault.

| run | figure | exit | container | provenance |
|---|---|---|---|---|
| before | 9 failed, 97 passed (106 arms) | 1 | `Running=true StartedAt=2026-10-22T13:01:38.944413979Z` | planning session, `~/bench-archive/251/before-engine-up.log` |
| after | **111 passed in 50.72s** | **0** | `Running=true StartedAt=2026-10-22T13:01:38.944413979Z`, `/v1/models` 200 | **measured here**, 15:02:25Z, `~/bench-archive/251/after-engine-up.log` |
| after, independent | **111 passed in 49.36s** | **0** | same container, `StartedAt` unchanged | **planning session**, 15:0xZ, same committed tree |

111 is 106 plus the five new arms, reconciled. The after-file carries date,
worktree, HEAD, tree, both file sha256s, interpreter, import site, the
container's `Running`/`StartedAt`/`FinishedAt`, the `/v1/models` code and the
exact command, in the before-file's shape.

**The container was never stopped, started, removed or exec'd at any point in
this span**, and `RestartCount` read 0 before and after.

Siblings, measured here, same tree and interpreter:

* `tests/deploy/` — **205 passed**, exit 0.
* The five modules that grep `four_gates` (`test_arm_watcher`, `test_job_grid`,
  `test_push_gate`, `test_receipt_mode`, `test_window_receipt`) — **197
  passed, 1 skipped**, exit 0. The skip is pre-existing and named:
  `test_receipt_mode.py:449`, *no interpreter at
  `<worktree>/.venv/bin/python`; this arm needs the real venv*.
* `ruff check` on the test file: clean. `bash -n` on the script: clean.
  `make lint` was **not** run — it creates a `.venv` inside the worktree and
  the push gate refuses a tree containing one (exit 11).

---

## 5. The five deliberate reds

Each mutation was driven red, reverted, and the file's sha256 re-matched —
**YES after every one.**

1. **The stub present but unreached** (`_stub_docker` writes
   `tmp_path/"bin-unreached"`, which `PATH` does not reach):

   > `AssertionError: the stub `docker` was never invoked, so the script
   > resolved past it: every outage arm in this file is reading some other
   > binary`

   with the live container's refusal pasted under it. **The first attempt got
   this red wrong**, which is the point of taking it: `assert got.returncode
   == 0` sat ahead of the sentinel, so the failure read *"the script refused"*
   when the finding was *"the test never reached its own stub"*. A red that
   reports the wrong finding is a worse instrument than no red. The sentinel
   is now asserted **before** the exit status, with the reason at the line.

2. **The seam removed** (`_stub_make`'s default set to `docker=None`): **9
   failed, 102 passed** — the pre-251 figure restored with the engine up,
   seven of them on `assert 2 == 0`. The nine red names are the eight original
   arms plus the reached-assertion arm;
   `test_THE_RECEIPT_PROCEEDS_INSIDE_A_RUNNING_CALL` correctly stayed green
   because it plants directly (§3.1). This red also exposed a fault of its own
   — see §6.3.

3. **§3.3(a) reverted** (both PROCEEDING lines drop `OUTAGE_SEEN`): three red.
   The two behavioural arms print `gates241b`'s own line verbatim —
   `grid: verdict PROCEEDING (grid exit 95, outage tier-a) -- THE WINDOW
   KILLS: briefing_fetch fires at 2026-10-14T22:17:00Z …` — and the structural
   check fired with:

   > `AssertionError: ('a PROCEEDING line prints the declared token with no
   > provenance', '… outage ${OUTAGES}) -- THE GRID COULD NOT BE READ …')`

4. **§3.3(b) reverted** (two fields again):

   > `docker inspect: Running=true StartedAt= (FinishedAt=2026-10-22T11:15:02.833000000Z 2026-10-22T10:04:45.831318538Z is the PREVIOUS stop, not this instance)`

   An empty `StartedAt` and both stamps collapsed into one field, which is
   what `${_state#* }` would have shipped silently.

5. **The no-docker premise** (`_no_docker_env`'s farm skipped, so the real
   `/usr/bin` stays on `PATH`):

   > ``AssertionError: `docker` is still resolvable after replacing nothing:
   > this env is not the absent-docker state it claims to be``

---

## 6. Four faults of this work's own

### 6.1 `git checkout --` destroyed uncommitted work

Reverting red 1 with `git checkout -- tests/test_four_gates.py` while parts 1,
2 and 4 were **still uncommitted** reverted them to `origin/main`. Recovered
**byte-identically** (sha256 `18b18ec4…`, matched before and after) only
because every edit had been applied by an idempotent patch script held in this
session's own scratch directory; the remaining reds were then taken downstream
of a commit.

**The brief's instruction to "revert each mutation with `git checkout --`" is
only safe downstream of a commit.** The planning session records that as its
own error in the brief rather than this session's, and it is worth carrying
into the next brief that uses the phrase.

### 6.2 The census arm's first run flagged itself

`test_EVERY_OUTAGE_SITE_IN_THIS_FILE_PLANTS_ITS_OWN_CONTAINER` reported
exactly one fault on its first run and it was **its own definition**: `FLAG =
"--engine-outage"` is an exact string constant, so the census matched itself —
the grep-matches-its-own-prose family, in the arm written to catch a
blindness. Repaired with a `drives` predicate (a site has to run something to
be able to read a container) and the exemptions **printed**, with an assertion
that the exempt list is non-empty so a predicate that matched everything
cannot read as a clean census.

### 6.3 The census arm was blind to the default it depends on

Found only by driving red 2, not by re-reading. Eleven of the thirteen sites
name no container state — they inherit `_stub_make`'s default — so flipping
that default to `None` takes the planted container out of all of them at once
**while every call site still reads as planting through the helper**. The
census walks call sites and cannot see a default: red 2 cost 9 failures and
the census passed straight through it.

This is the `getattr`-default family one level up: the detector reported the
shape it could see and said nothing about the quantity that actually decides.
Commit `618cb266` pins the default **by value** with `inspect.signature`, and
the pin was itself driven red (`` `_stub_make`'s `docker` default is None and
not 'stopped' ``).

### 6.4 A degenerate input defeats the `nothing to verify` default

`for _c in $(printf '%s' "$OUTAGES" | tr ',' ' ')` word-splits, so
`--engine-outage ,` yields **zero iterations** with `$OUTAGES` non-empty,
leaving `OUTAGE_SEEN` empty — and `:788`/`:800` would then print *"nothing to
verify"* over a real declaration. Not reachable from any caller in the tree
(`tools/window_receipt.sh` and `tools/arm_watcher.sh` both pass a bare name).
**Recorded in the comment at the loop and deliberately not fixed**, because
widening a SHARED_INFRA span for an unreachable input buys nothing and costs
a FULL receipt.

### 6.5 The record check read clean on the file it could not see

This file was written, then checked with `tools/record_check.py` through the
live venv's interpreter before it was committed. **It reported clean.** The
check reads **tracked files only** — its own denominator moved from 62 to 63
results files numbered 176+ the moment the file was committed — so the
pre-commit run examined every results file in the tree *except* the one it was
run for, and the only honest reading of that zero is ABSENT.

Run again after the commit it reported the real problem: *"never mentions
`personality.md` (name the audit row it moved, or say no row changed and
why)"*. The header said *"no audit row moves"* and never named the file, which
is what the check asks for. Fixed in the same commit, amended.

The family is `empty-instrument-passes-by-construction`: an instrument whose
subject is outside its input exits 0 and says nothing about its own coverage.
The denominator was printed on both runs and the change in it is what made the
blindness visible — which is the only reason this is a paragraph and not a
silent pass.

---

## 7. The affirmative line's own history

`gates241b` declared `tier-a`, really stopped the engine, and really verified
it stopped. **Measured here** against its archived receipt
(`~/bench-archive/241/gates241b/gates/receipt.txt`, 86 lines): `verified
stopped` matches **zero** lines, `UNREADABLE` matches **zero** lines, and the
only line mentioning the outage is `:24` —

```
grid: verdict PROCEEDING (grid exit 95, outage tier-a) -- THE WINDOW KILLS: nightly_window in flight from 2026-10-22T08:45:00Z …
```

— where `outage tier-a` is the **argv token**. A reader had every reason to
take that declaration for the verification.

**An absent line invites a question; a line naming the right subject with the
wrong provenance answers it wrongly.** The script's own comment four lines
above the branch (`:823-828` on `591e1041`) makes the same argument about an
unreadable grid: *"the distinction has to live in the words"*. It did not, one
field over, on the one path a FULL receipt with a declared outage actually
takes.

---

## 8. The receipt: TAKEN, and green

`gates251` has been taken. **From the record** —
`~/bench-archive/251/gates251/gates/receipt.txt` (82 lines) and
`journalctl --user -u gates251` — it was launched 15:14:57Z as the transient
`--user` unit `gates251.service`:

```
window_receipt.sh /dev/shm/hexapod-251-build /home/ryan/bench-archive/251/gates251 90 --window-minutes 70 --engine-outage tier-a
```

and it closed on `receipt.txt:82`:

```
RECEIPT end 2026-10-22T16:25:29Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 0
```

over `HEAD faf56e565b2c42a21c3b6ee8df8dacdc654c6b89` and
`TREE 227986a360bf09b76d69fabe87023ab767c5cf46`, with `dirty-lines-before 0`
and `dirty-lines-after 0`, and `import-site: 4 of 4 resolved inside
/dev/shm/hexapod-251-build, 4 expected` — so the gates read **this** tree's
code and not the live checkout's. Mode **FULL** over **`span: 3 path(s)`**
(`receipt.txt:1-3`), for the classifier reason the header quotes.

**The receipt's own verdict line is a proof of §3.3(a)'s change and not merely
a record of it** (`receipt.txt:20`, from the record):

```
grid: verdict PROCEEDING (grid exit 95, outage tier-a; tier-a verified stopped (qwen38-flash, finished 2026-10-22T15:15:02.106938628Z)) -- THE WINDOW KILLS: briefing_fetch fires at 2026-10-22T16:17:00Z (model call to 2026-10-22T16:25:00Z); recovers at its next fire 2026-10-22T19:17:00Z
```

Pre-251 this branch printed `outage tier-a` and stopped — the argv token,
which is the whole subject of §7. It now carries the verification beside the
declaration, on the one path a FULL receipt with a declared outage actually
takes.

**And the stamp it names is `FinishedAt`, on the stopped arm, which is exactly
what §3.3(b) departed from the brief's amendment in order to get.** The
amendment asked for `StartedAt`; `finished 2026-10-22T15:15:02.106938628Z` is
this instance's own stop, logged 2 s after the caller's
`stop at 2026-10-22T15:15:00`, where `StartedAt` would have named when a
container that is now down last came up. The departure and its reason are
recorded in the `#:` block at `tools/four_gates.sh:746-760` — the amendment
paragraph at `:755-760` — and **this live line is what vindicates it.**

**The engine-down figures, from the record.** The test gate ran
`2026-10-22T15:15:09Z -> 2026-10-22T15:26:00Z`, exit 0 (`receipt.txt:37`),
with the container verified stopped for its whole span:

```
9844 passed, 16 skipped, 17 deselected, 1 xfailed, 281 warnings in 576.04s (0:09:36)
5 passed, 2 skipped, 9871 deselected, 2 warnings in 72.86s (0:01:12)
```

— the second being `make test`'s replay pass. `test-orders` then ran the same
suite in three shuffled orders, also inside the outage, each
`9844 passed, 16 skipped, 17 deselected, 1 xfailed`, exit 0. The ten bracket
zeros are readings and not arithmetic, because the census saw this receipt's
own pytest (`receipt.txt:42`): `MIDGATE PASS test: own-cgroup=2 on attempt 2
of 20 after 3s`.

**THE HONEST LIMIT: the test gate runs `pytest -q`, which prints no test
names, so the artefact carries the engine-down result at SUITE granularity
only.** Zero failed and zero errors across 9,844 passing arms with
`qwen38-flash` verified stopped is a strong reading and it is not a per-file
one. The per-file figure is a derivation, and these are its three parts:

* **From the record, at file granularity:** `test-orders` prints an unshuffled
  baseline collection listing, and `tests/test_four_gates.py` appears in it
  **111 times** (`test-orders.log:9221-9331`, printed 15:26:27Z, inside the
  outage, under that gate's own `-m "not replay and not live"`). Those 111
  are **node ids, not function names**: 100 distinct functions, 14 of them
  parametrized. The distinction is worth the clause because the engine-up
  run below reads `110 passed, 1 skipped` — 111 — so the two figures are
  the same denominator counted the same way. So 111 of this file's arms were
  collected and run with the engine down, and none of them is among the 17
  deselected.
* **From the record, at suite granularity:** `anchored-FAILED 0` and
  `anchored-ERROR 0` after each of the five gates, and exit 0 from all four
  engine-down suite passes. **No arm in this file failed or errored with the
  container stopped.**
* **Not in the record:** which 16 arms took the suite's 16 runtime skips. So
  this file's pass/skip *split* with the engine down is not recorded, and
  `111 passed` must not be written as if the receipt had said it.

**Measured here** (a sub-agent of this session, 16:37Z, engine **up**,
`/v1/models` 200 on `127.0.0.1:18300`, same tree, same four import sites):
`110 passed, 1 skipped in 52.80s`, exit 0. `-rs` names the one skip —
`tests/test_four_gates.py:521`,
`test_DRIVEN_NEGATIVE_the_open_ended_arm_skips_on_a_kernel_silent_box`:

```
SKIPPED [1] tests/test_four_gates.py:521: kernel silent since the last NVRM line at 2026-10-22T16:34:00Z (0 kernel lines in the window): this box has logged nothing since, so the open-ended window cannot hold the OTHER lines that tell a quiet window from a broken bound. The closed arm above carries the reading; this is a box fact, not a tree fact.
```

It is the file's only skip, its predicate is a fact about the box's journal,
and §4's `111 passed` at 15:02:25Z is the same 111 arms with that predicate
the other way.

**The skip's cause is this receipt's own engine restore**, which is why the
split cannot be read off the tree: `docker start qwen38-flash` at 16:25:29Z
put NVRM lines in the kernel journal at 16:33:38Z, 16:33:48Z and 16:34:00Z,
and nothing has been logged since, so the arm's open-ended window holds no
other lines. **Reconstructed here, and labelled a reconstruction rather than a
reading:** the kernel journal is append-only, so the lines that arm could see
at 15:26:00Z are exactly those stamped before it — the last NVRM line was then
08:16:35Z with **26** kernel lines after it, so `kernel-lines == 0` was false
and the arm ran its assertion instead of skipping. That makes the engine-down
split 111 passed / 0 skipped. It is a re-derivation of the predicate, not the
arm's recorded outcome, and **the receipt cannot confirm it.**

**The brief's request for a separate hand-run was withdrawn, and the receipt
vindicated both of the recorded reasons.** They were the planning session's
decision, with the reasons its own:

1. **A hand-run inside a receipt's window would have been a foreign pytest to
   that receipt's census**, and the census is what makes the receipt's bracket
   zeros readings rather than arithmetic. The measurement would have voided
   the receipt it was taken inside — exit 97, a census VOID. The receipt shows
   the mechanism live: `own-cgroup=2` is the tracked matcher seeing this
   receipt's own two processes, and a hand-run's two would have arrived in the
   `foreign` column.
2. **It was unnecessary**, and it was. A FULL receipt stops Tier A and then
   runs the whole suite four times over, so `test.log` and `test-orders.log`
   **are** the engine-down runs, with better provenance than a hand-run
   because they sit inside a tracked artefact that cannot pollute itself. What
   a hand-run would additionally have bought is the one thing the artefact
   lacks — the per-file split above — and that is now a promoted candidate
   rather than a figure anyone estimated.

**Promoted, from an already-filed candidate to a request on the next receipt:
run the test gate with `-rs`, and have the gate print a per-file figure for
the span's own test files.** The reason is this section. A FULL receipt taken
*for* `tests/test_four_gates.py` could not answer, at that file's own
granularity, whether every arm in it cleared with the engine down: `pytest -q`
discarded the names, and only `test-orders`' collection listing happened to
save the denominator. The suite total was never the question this receipt was
taken for.

**What the window cost, from the record** (`window_cost.txt`): `0 of HIS
turns, 4 faculty pass(es) eaten at gate gates:not-voice (reachy 4)`, over the
robot-facing window `[2026-10-22T15:15:00, 2026-10-22T16:34:26]`. Both figures
are readings and not dead queries, because the file prints its controls: 153
all-time ERROR runs at that gate over 16,099 `runs` rows.

**The window ran 79 min 26 s, and 546 s of it was the serve wait after the
gates had already finished.** The gates ended at 16:25:29Z;
`docker start qwen38-flash` ran at 16:25:29.371Z and the probe read
`TierA 200 after ~546s`, taking the robot-facing end from the serve line at
`2026-10-22T16:34:26.458177413Z` — newer than `this start
2026-10-22T16:25:29.398780119Z`, which is how it knows it is reading this
instance and not the last one (`TIER A OUTAGE END (start_engine rc=0)`, `guard
disarmed (clean finish)`). The guard was armed at 15:15:00Z to fire
`Thu 2026-10-22 16:45:00 UTC`, so the restore landed with **10 min 34 s of
margin**. The serve wait is ~11.5% of the window and it sits entirely after
the last gate, so the margin is thinner than the 70-minute ceiling makes it
look.

**Lint, and §6.5's trap one more time.** The receipt's lint gate read
`record-check: clean` over a denominator of `76 brief(s) and 63 results
file(s) numbered 176+, 48 audit row(s), 35 mind/social knob(s), 45
section(s)` in `personality.md` (`gates/lint.log`, exit 0) — but it read
this file at `faf56e56`, which is **this section in its OWED form**. The
denominator does not move for an amendment to an already-tracked file, so a
clean run before and a clean run after look identical and neither one is
evidence about the other. This amendment is covered by its own `record_check`
run, reported with the brief, and not by the receipt's.

---

## 9. What stays open

1. **CLOSED by `gates251`** (§8): the receipt was taken,
   `sum-of-exits 0 over 5 gates`, and the engine-down figure is in it.
   What replaces it is narrower and **promoted from a candidate to a
   request**: the test gate should run `-rs` and print a per-file figure
   for the span's own test files, because this receipt could not answer,
   at `tests/test_four_gates.py`'s granularity, the one question it was
   taken for (§8, the honest limit).
2. **A candidate for planning, not a defect:**
   `test_A_LIGHT_RECEIPT_REFUSES_A_DECLARED_ENGINE_OUTAGE` (`:2411`, argv at
   `:2425`) asserts `"REFUSING: --engine-outage tier-a was declared"`, which
   is a **prefix shared by two refusals** — the LIGHT one
   (`four_gates.sh:700`) and the IS RUNNING one (the loop at `:738`). It is
   correct today because the LIGHT check at `:700` runs before the loop at
   `:738`, and because 251 plants a **stopped** container there, so it cannot
   be ambiguous in practice. But the assertion rests on an **ordering between
   two checks that nothing pins**: if that order ever changes, the arm passes
   on the wrong refusal in silence — which is exactly the shape 242 caught,
   where `returncode == 2` passed on the LIGHT refusal and only a string
   assertion found that the arm had never reached its own branch. Left
   untouched here on purpose: the span is SHARED_INFRA and this is not a
   defect. The two line numbers and the ordering it depends on are recorded so
   planning can decide.
3. **`_stub_box`**, the honest name for the helper that now plants `make`, the
   mode tool and `docker` (§3.1). 41 call sites; its own task.
4. **A `+1` between collection and the run, reproducing, and FRAMED WRONGLY
   WHEN FIRST PUBLISHED HERE.** The first wording of this item said "one more
   outcome than there were selected arms", which pointed the finger at the
   run's own bookkeeping. It is not that. gx10-2 supplied the check that
   settles it — a run is internally consistent when its two pytest
   invocations agree on the same total, each counted as outcomes plus its own
   deselections, because deselection happens at collection:

       invocation 1  9844 passed + 16 skipped + 1 xfailed + 17 deselected = 9878
       invocation 2  5 passed + 2 skipped + 9871 deselected               = 9878

   **The run is internally consistent at 9,878.** The mismatch is with
   collection: `test-orders.log:9887` reads
   `9860/9877 tests collected (17 deselected)`, and `:9888`, `:11001`,
   `:12114`, `:13227` and `:13231` all carry 9,877 with the verdict
   `count ok`. So the honest statement is **the run accounts for one test
   more than a collect-only pass collects — 9,878 against 9,877 — on the same
   tree, the same marker expression and the same 17 deselections**, with the
   baseline and all three shuffles agreeing on 9,877 and the gate's pass and
   all three shuffles agreeing on 9,878. The mechanism is not known and is
   not guessed at here; what is now excluded is an extra *outcome*, which is
   what the first wording claimed.

   **It does not reproduce on gx10-2** (tree `9e8cc669` + 244): its two
   invocations agree at 9,889. That is a weaker instrument than this one —
   a LIGHT receipt never runs `test-orders`, so it has no collection line to
   compare against and can only show the run is self-consistent, which ours
   is too. So nothing is yet settled about whether this is a property of the
   suite or of a tree; what is settled is that it is **absent at `a0d46579`
   by the strongest check a LIGHT receipt can make.**

   Kept here because an off-by-one that reproduces on four passes is not
   noise. Two provenance notes, both load-bearing: it was surfaced by a
   sub-agent of this session as arithmetic it had **not** checked, and that
   labelling is the only reason it survived into this list rather than being
   dropped; and the correction above came from a peer box applying a check
   this session had not thought to make, to figures this session had
   published.

---

## 10. The amendment: the hold carries what the window OWNS, and two halves this brief already owed

Built and receipted on gx10-1, landed `fd4ec1b3` with tree `f407958b` at
2026-10-23T01:44:16Z, on the receipted tree
`56adb96c4e589a3ddf846c69795b01c7f400249c` (`gates251b`, LIGHT by the
classifier, 4 paths, `sum-of-exits 0 over 2 gates: lint 0 test 0`,
dirty-lines 0 both ends). Verified at origin **by content**, which is the only
check that survives a rebasing route: all four paths hash identical to the
receipted worktree.

### 10.1 Why the OWNS field exists, and the incident that produced it

The hold record carried a tree, a mode and a due time — **what a window
MEASURES, never what it OWNS.** On 2026-10-22 the other box answered "a
docs-only push of yours is unaffected" having checked its SPAN when the
question was its BOX, and a gated restart here would have re-dialled its STT,
TTS and decision service inside its receipt with nothing in the protocol to
refuse it. The restart did not happen because it was reasoned out, which is not
a mechanism.

`--hold-from` now takes an optional fourth field. **Optional**, because
refusing the three-field form would turn a missing courtesy into a box that
cannot record the hold it was just told about. **And absence is a sentinel, not
an empty string**: an undeclared list renders as *"NOT DECLARED -- the
announcement named no served resources. That is NOT 'owns nothing': ask the
other box before restarting or dialling anything on it."* Every pre-251 record
on disk reads the same way. One renderer, `owns_render`, with five call sites
and all five driven.

**A finding from the arms rather than from the code: the pre-251 gate did not
IGNORE an OWNS list, it REFUSED one.** `read -r tree mode due` gives the last
variable the remainder, so a four-field announcement came back
`REFUSING: the due time does not parse as a stamp: 2026-10-23T00:47:44Z gx10-2:
the decision service, STT, TTS`, exit 2. Had either box tried to pass the list
by hand before this landed, **the hold would not have recorded at all, and the
refusal names the due time** — so the reader would have gone to look at a
timestamp. A field appended to a `read` without widening it is silent in the
one way that sends you to the wrong place.

### 10.2 A `000` because stopped is not a `000` because absent — and there are THREE states

The stop line read `state $(docker inspect ...) TierA=... (expect 000)`. On a
box without the container the capture is empty and it published
`state  TierA=000 (expect 000)`: a receipt that stopped the robot's engine and
a receipt that stopped nothing printed the same sentence, and the only tell was
a collapsed space. Three readings are now captured before a word is printed —
the stop's exit, the inspect's exit, and the status text — because `$(...)`
inside the log line threw away every exit code it produced.

**And the first cut of the repair had the same fault one level down.** Its
branch was `inspect rc != 0 OR status empty` → `NO SUCH CONTAINER`, which fires
when **docker itself is missing**. gx10-2 measured its own box rather than
agreeing with the wording: `command -v docker` RESOLVES there and only the
CONTAINER is absent, and a line saying "no such container" where docker is gone
is the kind of false a later reader ACTS on by installing something. So
`command -v docker` is the discriminator, read on its own line, and the three
states are distinct in the line a reader quotes. The existing
`four_gates.sh` message, *"(no docker, or no such container: …)"*, conflates
exactly these two; this branch does not inherit it.

### 10.3 The wrapper declares the outage it performs

`GRID_ARGS=("$@")` was initialised from the operator's argv and **never
appended to** — ten mentions, zero appends, measured (the brief's "nine"
counted an earlier revision) — so `--engine-outage` reached `four_gates.sh`
only when a human typed it, while under FULL the wrapper performs the stop
itself. A receipt that had just stopped an engine printed `declared outage:
none`. The declaration is now appended inside the stop's own branch, with the
ceiling beside it because `four_gates.sh:634` refuses an outage with no
`--window-minutes` at exit 2 **before gate 1**, and the stop happens before the
gates run: a declaration added alone would turn "FULL with no grid flags" into
an engine stopped for a run that publishes nothing. LIGHT's strip is unchanged.

**A behaviour change on gx10-2, ruled rather than assumed:** a FULL receipt
there now declares an outage for a container that does not exist. gx10-2
verified at its own source that this cannot void its receipts —
`four_gates.sh`'s `exit 2` fires only on `Running=true` with an outage
declared, and an absent container takes the inspect-failure branch and
continues. The planning session ruled the clause NOT APPLICABLE and excluded
from the verdict's denominator, with the header to read "none on this box: no
engine here"; that text lives in `four_gates.sh`, which is `SHARED_INFRA`, so
it is **not in this span** — including it would have forced FULL and held a
ready LIGHT landing behind a seventy-minute window.

### 10.4 Every change has an arm that was driven RED first

Baseline 94 passed. `tests/test_push_gate.py` 72 → **83**,
`tests/test_window_receipt.py` 22 → **30**, both 0 skipped; the receipt's own
gates 0 and 0. The stub gained a third container state, and the no-docker arm
is driven by **deleting the stub from `PATH`** — the fixture replaces `PATH`
with the stub directory alone, so removing the file is the only way to reach
the branch's real discriminator rather than a flag the stub itself reads.
Mutation `if [ "$_have_docker" = no ]` → `if false`: **1 failed, 29 passed**,
that arm and no other, the file byte-identical after revert.

**Two arms are green before the fix and are NAMED as such rather than counted
as coverage** — the not-doubled guard and the LIGHT complement — and one
pre-existing arm is named as covering only the unfixed branch
(`test_FULL_CALLS_FOUR_GATES_WITH_THE_ENGINE_OUTAGE_AND_THE_OUTPUT_DIR_LAST`
drives only the case where the operator typed the flag). That is the detector
the rules now carry beside *a fix published as pinned is a gap with a false
receipt over it*: count the call sites of the surface under test, then read
which branch each one drives.

### 10.5 What the landing measured about the protocol itself

* **The OWNS field printed on its first real use**, in the announcement of the
  push that then refused: `owns gx10-1: Tier A, the store, the Pi link`.
* **Both take kinds coexisted in one invocation.** `--push` took and released
  its own 900 s ref in the same run in which it refused on the other box's
  window, neither touching the other — the shared-namespace decision justified
  by measurement rather than by reasoning about globs.
* **A RACE BETWEEN THE WINDOW'S RELEASE AND THE PUSH IT PROTECTS**, found by
  losing a push to it. The window released at 01:31:31Z; `--push` ran at
  01:32:03Z and got `REFUSING: origin/main is not an ancestor of HEAD`, three
  docs commits having landed in the 32 s gap, legitimately, because nothing
  held them. **The window protects the MEASUREMENT and the push take protects
  the PUSH, and neither lock's subject is the interval between them.** The cost
  here was nil — the incoming span was docs-only and `--push-docs-union` is
  exactly that route, twelve code subtrees verified `same` — but **the exposure
  is the case that did not happen**: code in the incoming span voids the
  receipt and the window with it, and which it is depends on what the other box
  happens to push. Two cures were proposed from this box and both fail: holding
  past `DONE` makes a RED receipt hold origin to its ceiling, and acquiring the
  push take first cannot be done from a process that does not exist yet. The
  shape that survives, and it is the planning session's to rule: **the window
  becomes the push take at `DONE` when the receipt is green, re-stamped to the
  push take's own TTL rather than left with the receipt's remaining ceiling, and
  released by the push**; a red receipt releases immediately, because it is
  going nowhere. Not built here: it is a protocol change and 240's shape.

---

## 11. The live verification, the landing, and what the protocol cost

Written 2026-10-23, after section 10 had landed. Section 10's figures are
the landing's and are NOT edited here: everything this section adds was
measured after it, and a measurement folded back into a frozen section would
make the landing look as though it had covered what it did not.

### 11.1 Both halves verified in production, on a run that actually stopped the engine

Section 10 was built, receipted LIGHT and landed. **Nothing in it had been
observed on a run that actually stopped an engine** -- a LIGHT receipt takes no
outage, so the stop branch and the declaration branch were proved by arms over
the script's output and not by the script performing the stop. That happened on
2026-10-23, on receipt `gates251c` (FULL, 2026-10-23T03:50:52Z ->
2026-10-23T05:10:10Z, log `/home/ryan/bench-archive/251/gates251c.log`, 112
lines / 9,279 bytes), and the production reading is recorded here rather than
in section 10 because section 10's figures are the landing's and must not be
edited to look as though they covered this.

**Measured here, quoted from the log and not paraphrased.** The pre-251 fault
of section 10.3 is absent and the declaration is the script's own:

```
:12  forwarded to four_gates.sh (AS GIVEN by the caller): <none>
:21  FULL: declared --engine-outage tier-a to the grid -- THIS SCRIPT performs the
:29  four_gates.sh argv FINAL (what the gates are called with): --window-minutes 70 --engine-outage tier-a /home/ryan/bench-archive/251/gates
```

The caller forwarded **nothing**, and the grid was nevertheless called with
both flags. Under the pre-251 wrapper that same invocation would have reached
`four_gates.sh` with an empty argv and printed `declared outage: none` over a
stopped engine, which is gates241b's receipt exactly.

And section 10.2's three readings, on the branch that only a FULL can reach:

```
:27  stop at 2026-10-23T03:50:52; state exited (qwen38-flash present on this box, stopped by this receipt: docker stop rc=0, docker inspect rc=0); TierA=000 (expect 000)
```

`state exited`, the container **named**, both exit codes **printed
separately**, and the parenthetical saying which of the three states produced
the `000`. The pre-251 line for this run would have been `state exited
TierA=000 (expect 000)` with no way to tell it from a box that stopped nothing.

**THE `NOT APPLICABLE` BRANCH HAS STILL NEVER FIRED.** Its arms are green
(section 10.4) and its wording was ruled (section 10.2), but no run has
executed it: it needs a box where `command -v docker` resolves and the
container does not, which is gx10-2, and gx10-2 has taken no FULL since the
landing. **Its first real instance will be a FULL on gx10-2, and until then the
branch is tested and unobserved** -- which is a different claim from verified
and is the claim this file makes.

### 11.2 `gates251c` came back RED, and the red was not this work's

`######## DONE (mode=FULL four_gates=1 engine=0)`, with the per-gate record on
its own line (`gates251c.log:59`, measured here):

```
RECEIPT end 2026-10-23T05:03:19Z sum-of-exits 2 over 5 gates: lint 0 test 0 test-overlay 0 test-orders 0 test-clock 2
```

So **4 of 5 gates green and `test-clock` exit 2**, over a tree whose span
touched none of what `test-clock` reads. `four_gates.sh` itself exited 1.

**The reading fault is mine and it is the file's main lesson.** I read the
three per-shift logs, counted `FAILED` lines, and reported the gate as six
failures. The count was right and the sentence was wrong on every term:

* **6 `FAILED` lines in EACH of the three logs**, not six between them --
  `grep -c FAILED` over `test-clock.{30,180,400}.log` returns `6`, `6`, `6`
  (measured here), the same six test ids at all three offsets, so 18 lines
  describing 6 distinct failures.
* **5 of those 6 are declared expected at source.** `tools/pytest_clock_shift.py:164`
  is an `ARTEFACTS` frozenset of exactly five test ids -- three
  `test_console_perception_views.py` arms, `test_perception_frame_snapshot.py`'s
  mtime arm and `test_perception_part_d_sev.py`'s keyframe arm -- each of which
  asserts the age of a file the test itself created, so the shift moves the
  clock out from under a reference that would have moved with it in reality.
  `check()` at `:178` subtracts that set and reports only the remainder.
* **The gate had already published the remainder, one file over.**
  `/home/ryan/bench-archive/251/gates/test-clock.log`, 1,106 bytes, in the same
  directory as the three logs I read, says `1 CALENDAR FINDING(S): a literal
  the clock has walked past` **three times**, once per offset, each preceded by
  the single test id it means.

**The denominator was printed and unread**, which is the complement shape and
not a new one: the gate's verdict file is the artefact that carries the
finding's count, the per-shift logs are its input, and I reported the input's
line count as the subject's figure. The rule that catches it is the one already
in the rules: a verdict sentence carries its denominator, and the denominator
for "how many calendar findings" is `1`, not `6`, and it was on disk before I
opened anything.

### 11.3 The one real finding, and the fix now on origin

`tests/test_arm_watcher.py`, pre-fix line 600 (read at `b545ca2d^` =
`e405ac64`, measured here):

```python
assert 0 < int(taken[-1]) - int(time.time()) <= 121, taken
```

`taken[-1]` is the expiry that `tools/arm_watcher.sh:394` builds **in a shell**:

```bash
"$(( $(date -u +%s) + CEILING ))" 2>/dev/null) || TAKE_REF=""
```

`tools/pytest_clock_shift` patches `time.time`, `datetime.datetime` and
`datetime.date` (`pytest_clock_shift.py:151-153`); **it cannot patch bash's
`date`.** So the arm compared a stamp in the subject's clock domain against a
reference in a domain the harness had moved, and the difference was the shift.
Reproduced as `assert 0 < (1792733541 - 1795325422)` = **-2,591,881 s =
-29.998 days** at the +30-day offset (relayed from the fixing session's
reproduction; the commit message carries the same figure to 0.002 of a day).

**It was pre-existing on `origin/main` and not produced by this work.**
Introduced by `34701017` ("240: the receipt takes a ref on origin for the life
of its window..."), which `git merge-base --is-ancestor` puts **in `ad5a242b`
and NOT in `faf56e56`**, the last tree whose `test-clock` was green (measured
here, both directions). `gates251c` is a FULL and `test-clock` runs only in
FULL, so **`gates251c` was that arm's first exposure to a clock shift at all**
-- the arm was not failing intermittently, it had never been run under the
thing that breaks it.

**Fixed in the clock domain the subject reads, and not by an `ARTEFACTS`
entry**, which would have hidden the next real regression inside an expected
failure. `gate_now()` -- the idiom of `tests/test_push_gate.py:122`, written
2026-10-18 for this same seam -- now reads `date -u +%s` as the gate does.
Landed `b545ca2d`, tree `94a6bda5`. **Verified at origin by content** and not
by the hash, which a rebasing route moves: `gate_now` at
`tests/test_arm_watcher.py:69`, the assertion at `:623`, both re-read at
`origin/main` while this section was being written.

Receipt `gates251e`: `######## DONE (mode=LIGHT four_gates=0 engine=na)`,
`sum-of-exits 0 over 2 gates: lint 0 test 0`, **10,019 passed, 16 skipped, 17
deselected, 1 xfailed in 590.69 s** (measured here from
`gates251e/gates/test.log:1064`). **The 16-skip set is NOT NAMEABLE from that
log**: the gate runs `pytest -q`, which prints the count and not the ids, so
the comparison this file is allowed to make is `passed + skipped` against a
skip set it cannot enumerate. Named as a limit rather than guessed.

`tools/arm_watcher.sh` was correct throughout and is unchanged. The fault was
entirely in the arm's reference.

### 11.4 PROTOCOL FINDING: a 32-minute proof against a two-minute origin never closes

This is a finding about the protocol and not about the fix, and it is recorded
as the owner's decision with its reason rather than as a question.

The proof that covers a clock-literal fault is `make test-clock`, which ran
**04:33:33Z -> 05:03:19Z, ~29.8 min** in `gates251c` (measured here from the
GATE line) and runs **only in FULL**. During the landing, `origin/main` moved
**twice in 40 minutes** while gx10-2 was landing its own work. So the standard
"re-prove the rebased tree with `test-clock`" asks for a 32-minute measurement
of a tree that has a useful life of about two minutes. **It is not a stricter
standard; it is one that never closes** -- every completion is overtaken before
it finishes, and the work sits correct and unlanded indefinitely.

The resolution taken, as owner, on three grounds each checkable at source:

1. **`make test-clock`'s subject is calendar literals in `tests/`.** A literal
   is a property of the hunk, not of the tree the hunk sits in: rebasing
   `b545ca2d` onto a newer `origin/main` cannot change what
   `tests/test_arm_watcher.py:623` compares. So the gate proves **the hunk**,
   and it proved it.
2. **Incoming code's literals are the other box's red on its own FULL.** A
   literal arriving in someone else's span is caught by their `test-clock`, in
   their receipt. Re-running it here would be measuring their work with my
   window, which is the division the two-box protocol already makes.
3. **`tools/receipt_mode.py` already classifies this span LIGHT** -- `MODE
   LIGHT (classifier rc=0)`, reason `no perception path, no replay-marked
   test, no shared test infrastructure, and nothing collected only by
   test-overlay`, span 1 path (measured here, `gates251e.log`). The classifier
   **is** the protocol's statement of what must be true of a pushed tree, and
   it does not ask for `test-clock` on a one-path test-only span. Demanding it
   anyway is substituting my own judgement for the mechanism while leaving the
   mechanism in place to disagree with me.

**What is NOT claimed:** that `test-clock` is green on the merged tree. It is
green on `94a6bda5` and that is the figure in section 10.8. The merged tree's
`test-clock` is the next FULL's, on whichever box takes it.

### 11.5 Four faults of mine in the receipt machinery, two of them on instruments

All three are on the instrument and not on the subject, and all three are
recorded because the first two nearly produced a receipt that certified
nothing.

**(a) The first attempt held no window.** `gates251d` was launched with `setsid
nohup`. `tools/window_receipt.sh:20-22` forbids that route in those words --
*"arm it with `tools/arm_watcher.sh`, never a hand-rolled `systemd-run` and
never `nohup ... &`"* -- and the consequences are structural, not stylistic:

* **It held no window take ref on origin.** `tools/arm_watcher.sh:390-397`
  takes the ref **unconditionally, in no mode branch**; skip the watcher and
  nothing takes it. An unheld window is the state that voided `gates241`.
* **It had no `ExecStopPost` release path.** The terminal line and the release
  are written by the dying unit (`arm_watcher.sh:413`, `--property=ExecStopPost=`),
  so a process outside systemd cannot write either -- the 235 direct shape.

Its gates were a real measurement of tree `94a6bda5`, but **it is not an armed
receipt and carries no verdict**: killed mid `make test`, no terminal
hash-marked `DONE`. Killed by PID, labelled ABANDONED in its own log, re-armed
through `arm_watcher.sh` as `gates251e`, whose ref
`refs/push-take/receipt-gx10-1-1792738124` was taken for the run and released
at `DONE` (`gates251e.log:53`, `WINDOW RELEASED`). **It is not live on origin
now**, and the only live push-take ref at the time of writing is
`refs/push-take/receipt-gx10-2-1792740996`, the other box's (measured here,
`git ls-remote origin 'refs/push-take/*'`, a read).

**(b) A correct field read for the adjacent question.** I read the receipt's
own line as a statement that no window ref had been opened. It is not. The
rendered pair is

```
######## NO TIER A OUTAGE -- this span classifies LIGHT
  The engine is NOT stopped, the restore guard is NOT armed, and no window opens.
```

and **"window" there is the OUTAGE window, `[stop, serve line]`** -- the
receipt says so itself in the same run: *"cost: NO OUTAGE TAKEN. The window is
[stop, serve line]"*. The take ref is **also** called a window, by
`arm_watcher.sh:397`: `say "window   $TAKE_REF  (origin held for ${CEILING}s)"`.
So this is not merely a field about the adjacent question -- it is **a name two
components both spell**, spelled two ways, and the sentence I misread is *true*
about its own subject and silent about mine. The engine stop and the origin
hold are different resources with one word between them.

**(c) Prose entered the instrument's read path and forged a verdict.** The
ABANDONED annotation I wrote into `gates251d`'s log first contained the literal
string `######## DONE` while explaining that no `DONE` had been printed. A
killed, verdict-less log then answered `grep -c '######## DONE'` with **1**.
The note describing the absence of a verdict manufactured the verdict's own
detector. The text was rewritten to name the line without reproducing it (*"it
never printed a terminal DONE line (the hash-marked one)"*, measured here in
`gates251d/receipt.log:24-37`), and the rule is the general one: **after
annotating a log, re-run the grep that reads it.** An annotation is an edit to
an instrument's input, and the only check that catches this is the detector
itself.

**(d) The waiter's liveness test matched the searcher.** A waiter was aimed at
the `make test-clock` run on tree `551b1992`, abandoned on purpose when origin
superseded it. **Its terminal branch was correct** -- *runner gone with no rc
file* was to be reported `LOST MEASUREMENT`, which is the right verdict and the
one a blind watcher never reaches. **It never fired.** The liveness test was
`pgrep -f run-test-clock.sh`, and **the watcher's own command line contains
that string**, so the pattern matched the searcher: the predicate was true for
as long as the watcher ran, which is forever.

Measured here from the artefacts:

* The subject wrote `start 2026-10-23T06:11:25Z`, then `make: *** [Makefile:250:
  test-clock] Terminated` (`b-clockfix/test-clock2.out`), and was **dead from
  06:13:28Z** -- the stamp its own ABANDONED note carries.
* `b-clockfix/kill-list.txt` holds `2999874 2999876 2999879 2999880 2999883`:
  **the kill was done by PID, five PIDs, no survivors.** The rule was obeyed
  for the destructive act in the same minute it was broken in the instrument
  meant to confirm that act.
* The watch reported nothing for the whole interval and **surfaced only when it
  expired, ~30 minutes later** (relayed from the launching session; the
  watcher was an inline command and left no file, so this interval is not
  measurable from disk here and is labelled accordingly).

**The rule's own wording is why the transfer did not happen, and that is the
finding.** `CLAUDE.md:180-183` reads *"**Stop** processes by PID from the thing
being stopped (its port, pidfile, unit, this session's reported child), never
by pattern (`pkill -f` has killed the shell and the brain...)"*. Its subject is
**stopping**. A reader applying it literally has no instruction about
*observing*, even though the defeating mechanism -- a `-f` pattern matching the
process that issued it -- is identical and is written down twice in this very
tree, at `bench/02/battery/restart-a.sh:10-12` (*"`pgrep -f` also matches any
shell whose own command line happens to contain the pattern, which during
interactive use includes the very command doing the lookup"*) and again at
`bench/02/battery/snap.sh:7`, both re-read at `origin/main` here. **The
knowledge was in the repo and the rule that would have applied it was scoped to
the wrong verb.**

**The consequence here was cheap and the shape is not.** This watch was silent
over work abandoned deliberately, so nothing was lost. But **a waiter polling a
condition it cannot observe is indistinguishable from a job still running** --
the same output, for the whole ceiling, on both branches. Had the run been one
whose result mattered, the watcher would have reported "still going" until the
ceiling and then given up, and the measurement would have been lost with no
line saying so. This is the blind-sample family again, with the novelty that
the blindness is *self-inflicted by the search pattern* rather than by a wrong
column or an unread stream.

**Cure, and the near-cure that is not one:** hold the PID of the thing you
started and test `kill -0 "$PID"`. **Excluding `$$` from a `pgrep -f` is not
the cure** -- the watcher's loop body, its subshells and anything else carrying
the string are all still matches, and the exclusion makes the instrument look
careful while leaving it blind. The rule generalises to: **a process is found
by PID or by unit, for killing AND for watching**, and a liveness predicate
whose pattern could match its own process has no subject.

**No row of `docs/architecture/personality.md` moved for any of section 11**,
and none should: every finding here is about the receipt machinery and the test
harness, neither of which the architecture of record describes.

---

## 12. The lift: the shell tools' clock gets one owner (gx10-2)

gx10-2's section of this task, by CLAUDE.md's rule that a box owning half a
task appends it here. gx10-1 landed the one-hunk fix (§11); this is the half
planning queued behind it — *"lift `gate_now()` to `tests/conftest.py`
(SHARED_INFRA, so FULL)"*, `docs/CURRENT.md`.

### 12.1 What was wrong with two copies, as a fact rather than a principle

`gate_now()` existed twice with **identical bodies and two docstrings**:
`tests/test_push_gate.py` (2026-10-18, after `make test-clock` turned five
push-gate arms red at every offset) and `tests/test_arm_watcher.py`
(2026-10-23, after the same crossing turned the 240 take-ref arm red at
−29.998 days).

The second was not written because somebody forgot the first. It was written
because **the first was not reachable from the file that needed it**, and
that is an argument a third file can make just as well. §11's own finding —
a new test file "never called" the seam the old one was written for — is the
cost, measured: the function existed, was correct, was documented, and a
second author re-derived it from the red.

### 12.2 A fixture, and that is forced rather than chosen

`addopts` carries `--import-mode=importlib` and `tests/` has no
`__init__.py`, so `tests/conftest.py` is **not importable as a plain module**.
Measured rather than assumed — a throwaway test doing `import conftest` under
this suite's own configuration returns `ModuleNotFoundError: No module named
'conftest'`, which is also what `test_four_gates.py:2956` says in prose.

So `from conftest import gate_now` is not available, and a fixture is how one
owner reaches two test files here. Two session-scoped fixtures, each returning
the **callable** rather than a value, so a test that reads the clock twice
gets two readings and session scope never caches a number. Call sites are
unchanged; 26 test signatures gained a parameter.

### 12.3 THE PIN NAMED TEN INNOCENT FUNCTIONS ON ITS FIRST RUN

The lift is only a move unless something stops the twin returning, so
`test_clock_shift.py` gained an AST census of module-level definitions. Its
first run named **ten offenders**, and none of them was one:
`test_mind_people.py:34`, `test_social_moment.py:28` and eight more each
define a module-level `iso`.

Every one of those is a **formatter over a timestamp the caller passes in**,
with no clock read in it at all. The gate's version reads the shell's clock
and adds a delta. Same name, same shape, different subject — **the
subject-mismatch family, shape (c)** (results 253 §7.6): a real reading of a
real name, about a question it was not asked. Had the pin been "fixed" by
routing those ten to the new owner, a bash clock would now sit under
assertions about SQLite stamps.

The fix was to the NAME, not the exception list: the fixture is `gate_iso`,
which says whose clock it is, and the pin covers `gate_now` and `gate_iso`
only. An exception list naming ten files would have been the same mistake
written down.

### 12.4 The pin was seen to fail

A twin reintroduced into `tests/test_arm_watcher.py` turns the census red
with its file, line and name, and the failure message names the remedy
(take the fixture as an argument) — because a refusal that does not say what
to do instead is how the next person reaches for a local copy. Restored, the
file is byte-identical and the census is green. It also asserts the owner
still EXISTS in `conftest.py`, so it cannot pass by everything being deleted.

### 12.5 The measurement

`tests/test_push_gate.py`, `tests/test_arm_watcher.py` and
`tests/test_clock_shift.py` under `pytest_clock_shift` at **0, +30, +180 and
+400 days: 135 passed, 0 skipped, at every offset.** The whole-suite FULL
receipt is this section's own, below.

### 12.6 gates251f is VOID, not red, and the collision was with this box's own timer

`RECEIPT end 2026-10-23T09:40:49Z sum-of-exits 2 over 5 gates: lint 0 test 0
test-overlay 0 test-orders 0 test-clock 2`.

**The verdict word is VOID.** The census after `test-clock` read **foreign=3**
and named them:

```
CENSUS-PROC pid=3611364 etimes=584 cgroup=.../hexapod-nightly-receipt.service
            argv[0..2]=/home/ryan/.local/bin/uv run pytest
CENSUS-PROC pid=3611367 etimes=584 ...  .venv/bin/pytest -q
CENSUS-PROC pid=3672599 etimes=1   ...  python -m pytest
```

`hexapod-nightly-receipt.timer` is `OnCalendar=*-*-* 09:30:00 UTC`. It started
at **09:30:58Z**, inside this receipt's `test-clock` gate
(09:10:51Z → 09:40:49Z). CLAUDE.md: *"a receipt whose tree another process
runs against is VOID, not red."*

### 12.7 THE FAILURE NAMED A CALENDAR FINDING AND WAS A CONCURRENCY COLLISION

The one failure, at +400 days only:

```
tests/test_four_gates.py::test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE
1 CALENDAR FINDING(S): a literal the clock has walked past
```

**That test's subject is a census with exactly one foreign pytest alive, and
three were.** It is the one test in the suite guaranteed to fail when another
pytest runs beside it — so the failure is the collision, observed a second
way, and 0 and +30 days both read `OK: the 5 known artefacts and nothing
else`.

The label is the finding worth keeping. `tools/pytest_clock_shift.py --check`
classifies **every non-artefact failure** as a CALENDAR FINDING, which is a
real statement about a literal the clock walked past. Here it printed that
sentence over a failure with no literal and no clock in it. A verdict line
that can only say one kind of thing says that kind of thing about everything,
and 251 §11 is the sibling case — a red whose cause was the arm's clock
domain and not its subject.

### 12.8 THE GAP: THE NIGHTLY TAKES NO REF AND NOTHING ON THIS BOX LOOKS FOR IT

240's window take-ref is a **cross-box** mechanism: it holds *origin* so the
other box does not push into a receipt. The nightly is **same-box**, pushes
nothing, and takes no ref — and `arm_watcher.sh` and `window_receipt.sh` do
not look for it. So the protocol that stops gx10-1 colliding with gx10-2 does
not stop gx10-2 colliding with its own timer.

The arithmetic is not a near miss. The nightly fires at 09:30:00Z; a FULL is
about seventy minutes. **Any FULL armed on gx10-2 between roughly 08:20Z and
09:30Z runs into it**, and this one was armed at 08:30:32Z. Nothing warned,
and the only reason it is visible at all is that `box_census.sh` runs before
and after every gate — the instrument doing exactly its job, which is also how
§12.3's pin and 252's three-way branch earned their place.

What this does NOT need is a rule telling the operator to check the clock
first: CLAUDE.md already says a repair that removes the chance to forget
outranks a rule that records we must not (189, 192). The cheap mechanism is
`arm_watcher.sh` refusing — or at minimum warning — when the ceiling it is
handed spans the nightly timer's next fire, read from `systemctl --user
list-timers` rather than from a literal. **Not built here**: it is
`tools/arm_watcher.sh`, which is SHARED_INFRA and gx10-1's current subject,
and landing it inside a receipt that is being re-run for a collision is how
two changes become one unexplained red. Filed in §12.9.

### 12.9 Owed from this section

1. `arm_watcher.sh` refuses or warns when `--ceiling` spans the next fire of
   `hexapod-nightly-receipt.timer` (§12.8), read from the timer and never a
   literal hour.
2. `pytest_clock_shift.py --check` distinguishes a calendar finding from a
   failure with no clock in it — at minimum, a failure whose test name the
   census can explain should not borrow the calendar's word (§12.7).

### 12.10 THE COLLISION WAS MUTUAL: THE NIGHTLY'S OWN 2026-10-23 RED IS ALSO VOID

Read after the nightly finished (10:41:37Z; `ActiveState=failed`,
`Result=exit-code`, `ExecMainStatus=1`), from its own journal:

```
  test FAILED tests/test_four_gates.py::test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE
NIGHTLY RED 2026-10-23 tree 6abf62e3 sum-of-exits 2 over 5 gates: lint 0 test 2 test-overlay 0 test-orders 0 test-clock 0
```

**The same test, on the other side of the same collision.** gates251f failed
it in `test-clock` with three foreign pytests in
`hexapod-nightly-receipt.service`; the nightly failed it in `test` with my
gates251f pytests alive in its census. Each run was the other's foreign
process. That is the strongest available confirmation that §12.6's verdict is
a collision and not a defect: a one-sided reading could be a flaky census, but
two independent runs each naming the other cannot be.

It also means **the nightly's RED for 2026-10-23 against origin/main
(tree `6abf62e3`) is VOID, not a failure of origin/main**, and the record
would otherwise have stood as a red night. No other gate failed on either
side: lint, test-overlay, test-orders and test-clock were all 0 for the
nightly, and lint, test, test-overlay and test-orders were all 0 for
gates251f. Nothing is wrong with the tree on either run.

One consequence for §12.9 item 1: the refusal cannot be framed as protecting
the operator's receipt alone. The nightly is the unattended run — nobody is
watching it at 09:30Z — so the collision it loses is the one most likely to
be believed. Whatever `arm_watcher.sh` grows should be understood as
protecting *both* runs, and the cheapest correct form is still the one in
§12.8: refuse the arm, because the arm is the attended side and the only side
that can choose a different hour.
### 12.11 THE OWNS FIELD IS THE RESOURCE, NOT THE DIFF (my fault, caught by planning)

gates251g was announced with `OWNS tests/conftest.py tests/test_push_gate.py
tests/test_arm_watcher.py tests/test_clock_shift.py docs/results/251` — the
files in the span. That is not the field. CLAUDE.md states it in the receipt
hold rule, in the words the field was created with: "receipt running on tree
X, due T, OWNS <what the box serves>" (gx10-2: decision service, STT, TTS;
gx10-1: Tier A, store, Pi link), and immediately after: "A DEPENDENCY TRAVELS
WITH THE RESOURCE, NOT THE DIFF: a run on the other box that dials an OWNED
service waits as a push would."

So the field exists for exactly the reader I denied: gx10-1 decides from it
whether a run of its own must wait, and a run that dials gx10-2's STT cannot
learn that from a list of test files. A file list is also strictly worse than
an absent field, because §10.1's sentinel ("NOT DECLARED ... ask the other
box") makes absence loud, while a well-formed wrong answer is silent.

Caught by the planning session at 10:4xZ, one line, no reply asked. Corrected
to gx10-1 in one line; the window, tree and due were unchanged, so the
correction carries no new hold.

Worth naming because it is §12.3's shape again from the other side: there the
pin named ten functions whose name matched and whose subject did not; here the
announcement named five paths that were true of the span and not the field.
Both are a correct reading of the wrong subject — THE FAMILY (c), results 253
§7.6. The standing cure is the one that applies to a field with a fixed
vocabulary: on this box the OWNS list has exactly one correct value, so it
belongs in the tool rather than being retyped per announcement.

**And half of it is already built, which makes the fault sharper rather than
softer.** `tools/push_gate.sh:282` carries a per-box case returning exactly
`gx10-2: the decision service, STT, TTS`, and the gate PRINTED that line
during this span's own push (`owns gx10-2: the decision service, STT, TTS`).
So the string has an owner; `arm_watcher.sh` simply does not ask it, and the
announcement is typed by hand at the one moment the value is needed. That is
§12.1's defect exactly — two copies of one fact, one of them a human's memory
— one tool over from where this span went to fix it. The repair is to call
the existing function rather than to write a second case statement. Filed with
§12.9's items; not built here, same reason.

### 12.12 WHAT A FULL ON THIS BOX ACTUALLY TAKES: NOTHING

gx10-1 put the right question before publishing its live tree: do STT and TTS
serve throughout gates251g? It blocks on its side because `brain.service` has
three `ExecStartPre` barriers (`wait-engine.sh tier-a`, then tts, then stt),
the last two dialling this box, `ignore_errors=no`, 600 tries at 1 s — so a
publish landing inside an outage of mine is a brain that flaps on my barrier
rather than starts. It had watched exactly that for 78 minutes this morning on
the tier-a barrier.

Answered from measurement, at 2026-10-23T10:44:54Z:

* The only stop in the entire chain is `docker stop -t 30 qwen38-flash`
  (`window_receipt.sh:485`). There is no such container and no docker here, so
  it takes the branch that logs "NO SUCH CONTAINER ... nothing was stopped and
  this receipt took NO outage". A grep for `systemctl --user stop|start|
  restart` and `docker stop|start|kill|rm` across `window_receipt.sh`,
  `four_gates.sh` and `arm_watcher.sh` returns nothing else but the restore
  guard's own timer. No speech or decision unit is named anywhere in the chain.
* Serving mid-window: `stt-nemo-speech` :18801 `/health` 200,
  `stt-second-pass` :18804 200, `tts-qwen3-vc` :8013 200, `decision-d3-flash`
  :8020 200.
* `ActiveEnterTimestamp` on all four: 2026-10-22 01:18:45–01:21:02 PDT,
  unbroken for about 33 hours. **That span contains gates251f — a complete
  five-gate FULL, 08:30→09:40Z — and the nightly's own five gates.** So the
  claim is not an argument from the code alone: no FULL on this box has ever
  interrupted these four, and two of them ran today.

This is the useful half of §12.11's fault. gx10-1 could not read any of it
from the OWNS field I sent, and it did the right thing with a malformed one:
it refused to infer a release from an omission, named what it would do under
each answer, and asked. A field that is sometimes wrong is only survivable
because its reader treats absence as a question.

One more thing confirmed from gx10-1's side: it counts THREE `ExecStartPre`
barriers on `brain.service`. `app.py:5885` still says "both", written when
there were two; 243 added the third. That correction is owed against my name
and stays owed — it is taken in a span already FULL and touching `brain/`,
with the count REMOVED rather than corrected, since a number in prose that
nothing verifies will fall out of date again the next time a barrier is added.

### 12.13 THE DETECTOR'S FIRST DESIGN IS WRONG THREE TIMES IN FOUR

gx10-1 generalised §12.9 item 1 correctly and for a reason I had not seen:
**gx10-1 has no nightly receipt timer at all** (`list-unit-files | grep -iE
'nightly|receipt'` empty; its only hexapod timer is `hexapod-logrotate.timer`
at 03:31 UTC). So the hazard is single-box while `arm_watcher.sh` is shared,
and the box that owns the tool is the one that cannot reproduce the
collision — a detector written against the known unit name would be
green-by-construction there and exercised only here. Its conclusion: read the
LOCAL MANAGER, enumerate timers whose next elapse falls inside the proposed
ceiling, refuse and name what was found.

Right about the manager, not yet safe as stated. Enumerated here against
gates251g's own ceiling (armed 10:42:49Z, +7200 s = 12:42:49Z):

| timer | next elapse | inside? | real hazard? |
|---|---|---|---|
| `hexapod-tier-a-restore.timer` | 12:12:51Z | YES | NO — it is this receipt's OWN guard |
| `hexapod-contention.timer` | 00:05Z, Persistent=yes | no | no (`python3` on a repo script, no pytest) |
| `launchpadlib-cache-clean.timer` | 01:23 PDT | no | no (`find -delete` in a cache dir) |
| `hexapod-nightly-receipt.timer` | 09:30Z, Persistent=yes | no (today) | **YES** |

One true positive in four, and the false one is the worst kind: **the restore
guard that `window_receipt.sh` arms at guard-min 90 is itself a timer inside
the ceiling**, so a plain enumeration refuses the arm because of the timer the
arm creates. It is also a MONOTONIC transient, so `NextElapseUSecRealtime` is
empty on it — a realtime-only enumeration misses it, and a both-clocks
enumeration self-refuses. Both clocks must be read AND the own guard excluded
by name; neither half alone is correct.

The general point is the one CLAUDE.md already makes about prose qualifiers:
a refusal that is wrong three times in four is overridden by habit, and then
the override is the default and the check is decoration. The census defines
the hazard exactly (pytest matched at argv[0..2] in a foreign cgroup) and arm
time cannot see a future argv, so the proposal sent back is: fail CLOSED on
any timer inside the ceiling, exclude the receipt's own guard by name, and
carry a SHORT harmless-list that the refusal message PRINTS IN FULL — the
default stays safe, every exemption is deliberate and visible where it is
used, and nothing pretends to classify a unit's future behaviour from its
ExecStart.

Two details for whoever builds it: `hexapod-nightly-receipt.timer` and
`hexapod-contention.timer` are both `Persistent=yes`, so a missed one fires at
the next manager start and "next elapse" UNDERSTATES the hazard after any
downtime; and on a box with no such timer the arm should still print what it
enumerated and found none, so that a green there is a read rather than a
silence.

Ownership settled: gx10-1 builds it inside a FULL it is taking anyway; this
box owns the live confirmation, arming a FULL whose ceiling deliberately spans
09:30Z and recording that it refuses and names the nightly. A detector never
seen to fire is §12.3's lesson wearing a different hat.

### 12.14 TWO PREMISES OF MINE CORRECTED BY gx10-1, AND THE ONE THAT CHANGES THE VERIFICATION

**My error, twice over in one sentence.** I wrote "you own it and you have a
FULL going" when gx10-1 had said it would take the work "when a FULL is going
anyway" — a conditional converted into a fact about another box, which is the
one thing a worker is never allowed to do about a box it cannot read.
gates252a finished 08:26:27Z and nothing has been armed there since.

**And the span is LIGHT, not FULL.** `tools/receipt_mode.py:81-87` lists
SHARED_INFRA as `tests/conftest.py`, `tools/pytest_clock_shift`,
`pyproject.toml`, `Makefile`, `tools/four_gates.sh`. `tools/arm_watcher.sh` is
not in it and `tests/test_arm_watcher.py` is neither replay- nor
overlay-marked. gx10-1 declined to hand-declare FULL and let the classifier
answer — the right move, and the rule's own words: the mode is a function of
the SPAN, never the brief's. Its asymmetry argument is worth keeping: of the
three receipt tools only `four_gates.sh` is SHARED_INFRA, because it is the
one that RUNS tests and so reaches arms a span does not name.

**The consequence, which is gx10-1's finding and the reason this subsection
exists: LIGHT DOES NOT EXERCISE ARMING AT ALL.** `make test`'s arms drive
`arm_watcher.sh` through the `ARM_WATCHER_PUSH_GATE` stub and `GIT_SHADOW`, so
a green LIGHT receipt over the timer detector proves its arithmetic and
nothing whatever about its behaviour in a real arm. The live confirmation owed
by this box is therefore not a nice-to-have on top of a green: **it is the
only verification that will exist.** Agreed with gx10-1 that the detector
stays "arms pinned, UNEXERCISED" in the record until a FULL armed here with a
ceiling spanning 09:30Z refuses and names the nightly — and that it is not
upgraded by a green receipt in the meantime. That is the pinned-fix rule
applied to a detector rather than a fix: an unexercised detector published as
verified is a gap with a false receipt over it.

Sequencing settled on gx10-1's reason, which is better than origin's hold:
`tests/test_arm_watcher.py` is being rewritten here for the `gate_iso` lift,
so arms written now would pin `gate_now` at call sites this span is moving.
It builds on the DONE, not on the clock.

### 12.15 THE CONTENTION TIMER VOUCHED, AND WHAT A VOUCH SHOULD CARRY

gx10-1 asked whether `hexapod-contention.timer` is mine to vouch for, saying
it would rather the exemption cite me than cite its reading of my box's
ExecStart. Correct instinct, and the answer is a reading rather than a word.
`bench/86/gx10-2/daily_contention.py` at 584f8d21, 247 lines:

* stdlib imports only (`argparse, datetime, pathlib, re, statistics, sys,
  collections`); no `subprocess`, no `os.system`, no `sqlite3`, no `git`, no
  pytest, no network.
* reads exactly two paths, both outside the repo: `~/.local/state/hexapod/
  1hz/<date>.tsv` and `~/.local/state/hexapod/log/tts-qwen3-vc.log` (task-72
  timing lines, lengths only).
* writes exactly one file: the single `write_text` call, to
  `<out-dir>/<date>.txt`, the unit's out-dir being
  `~/.local/state/hexapod/contention`. `git status --porcelain bench/` clean;
  outputs all in the state dir.
* runs under `/usr/bin/python3`, not the venv, so it cannot disturb the four
  `.pth` sha256s.
* start and exit in the SAME SECOND on its last run (17:05:58 PDT), status 0.

No census hazard, no dirty-tree hazard, no venv hazard, sub-second. Exempt.

The general point sent back with it: **a harmless-list entry that names only a
unit ages badly.** The exemption is for this ExecStart and this script as read
on 2026-10-23, so the entry carries its reason and its date — "stdlib only;
reads two files under ~/.local/state/hexapod; writes one .txt outside the
repo; system python; sub-second — read 2026-10-23, gx10-2" — and the next
reader re-checks cheaply instead of inheriting a word. This is the repo's own
rule about a `file:line` not read this hour, applied to an exemption.

---

## 13. The timer-collision detector lands, and two faults of ours (gx10-1)

The other half of §12.9 item 1, built here because §12.13 settled ownership
that way: the hazard is single-box and the tool is shared, so the box that
owns `tools/arm_watcher.sh` is the box that cannot reproduce the collision.
Everything below was measured on gx10-1 on 2026-10-23 unless labelled. One
label is added to the three declared at the head of this file: *measured by
the review session* = by the second agent of §13.5 on this box, reading
`7594e238` through `git show` alone and never the author's worktree.

### 13.1 What landed

Two commits over base `81b89b2b`: `7594e238` (the detector, committed
12:18:39Z) and `8dfb0ecc` (the review fixes, 13:03:18Z), tree
`9b9c8d5d`. Pushed at 13:19:32Z — that stamp is from the push's own output
and is **not re-derivable from disk here**, since nothing on this box records
a push's wall time; the two commit stamps are `git log --format=%cI`,
measured here.

Span two paths. `git diff --numstat 81b89b2b 8dfb0ecc`, measured here:

| path | insertions | deletions | lines before | after |
|---|---|---|---|---|
| `tools/arm_watcher.sh` | 663 | 5 | 445 | 1103 |
| `tests/test_arm_watcher.py` | 937 | 0 | 665 | 1602 |

**Correction to the brief that armed this work:** it stated
`+668/−5` for `arm_watcher.sh`. 668 is `--stat`'s *combined* changed-line
count (663 + 5); the insertion figure is **663**. The net, 1103 − 445 = 658,
is the arithmetic that distinguishes them.

55 test functions (`grep -c '^def test' tests/test_arm_watcher.py`), 60
collected. **The 60 is derived from the source, not read off a pytest run**:
two `parametrize` decorators, at `tests/test_arm_watcher.py:330` (five
ceilings) and `:1535` (two modes), add 4 and 1 over their own base functions.
No pytest was run to confirm it, deliberately — a pytest tree in this
worktree would enter any concurrent receipt's `box_census.sh` population as a
foreign process, and the collection count is not worth voiding another box's
gate for.

**What it does.** Before arming, `arm_watcher.sh` enumerates this box's
timers on **both** managers and refuses with `TIMER_RC=9`
(`tools/arm_watcher.sh:117`) if any in-scope timer will elapse inside the
proposed ceiling. It closes the box half of the 2026-10-23 double void of
§12.6 and §12.10, where `gates251f` and gx10-2's
`hexapod-nightly-receipt.timer` ran concurrently and both VOIDed, each
carrying the other's pytest processes in its census. That hazard is one the
cross-box take ref **structurally cannot see**: a hold is a tree, a mode and
a due time, with no field for what else cannot run on that box.

### 13.2 The scope predicate is a union of three signals, and "any timer" was measured unusable

`tools/arm_watcher.sh:564-577`. A timer is in scope if **any** of three hold:

1. its `FragmentPath` is not under a vendor directory — the `case` glob is
   `/usr/lib/systemd/*`, `/lib/systemd/*`, `/etc/xdg/systemd/*`,
   `/usr/share/*` (`:566`);
2. the enumerated id, the reported `Id` or the triggered `Unit=` contains
   `hexapod`, **case-folded** (`:574-576`, `${f_id,,}${f_unit,,}${id,,}`);
3. the fragment path is unreadable or empty — fail-closed.

**"Any timer" is not a near-miss alternative, it is a 100% refusal.**
Measured here at 13:24:48Z: **18 system + 4 user = 22 timers**, with
`sysstat-collect.timer` at `OnCalendar=*:00/10` (every ten minutes) and
`anacron.timer` at `OnCalendar=*-*-* 07..23:30` (hourly within a 17-hour
band). Against the 5100 s ceiling `window_receipt.sh:24` and `:104`
recommend for a FULL, `sysstat-collect` alone refuses every one. A check
overridden by habit on every run is the override becoming the default, which
is §12.13's own argument against a refusal wrong three times in four.

**The justification for a predicate narrower than "any" is that the census
population is closed.** `tools/box_census.sh:22-33` and `:123-147` match
`pytest` at argv[0] or argv[1], `uv run pytest`, a python whose option list
reaches `-m pytest` (including the glued `-mpytest`), and a
`perception-tick`/`uv …` carrying `--replay`. Nothing else enters a census.
Recorded honestly: that file names its own residual blind spot at `:82-83`,
`coverage run -m pytest` and any other runner that is neither a python nor a
`uv` at argv[0], so "closed" is closed over this repo's own invocations and
not over every possible one.

**And the true dataflow is not readable from any systemd field, which is why
provenance and not `ExecStart` is the discriminator.**
`night-read-212.service:5` is `ExecStart=/home/ryan/bench-archive/212/
arm_night_read.sh` (measured here): the work is in a script body, so an
`ExecStart` text test reads the wrapper and learns nothing about whether a
pytest is downstream of it. Provenance is the readable signal. The `hexapod`
name clause is carried **beside** it rather than instead of it because
gx10-2's nightly timer's fragment path is **unmeasured from here** — gx10-1
has no such unit — and provenance alone would have been a guess about another
machine's filesystem layout.

### 13.3 Two measurement traps the implementation turned on

**(a) `systemctl show` against the wrong manager answers confidently.** Asked
for a user timer on the system manager, `show` echoes the name back as `Id=`,
with `NextElapseUSecRealtime=` empty, `NextElapseUSecMonotonic=infinity` and
`Persistent=no`. The **only** field that says the unit is not there is
`LoadState=not-found` (`arm_watcher.sh:498-538`, which asserts `LoadState`
before any other field is believed). A reader that skips it gets a confident
*"never elapses"* for every timer it asked the wrong manager about — a
getattr-default-cannot-report-ABSENT in systemd's own vocabulary, with the
wrong answer arriving as a well-formed value.

**(b) `NextElapseUSecMonotonic` is not microseconds despite its name.** It is
a systemd `format_timespan` display string. Measured here at 13:24:48Z over
all 18 system timers: `systemd-tmpfiles-clean.timer` reads
`2d 15min 597.252ms`, `ua-timer.timer` reads `1d 8h 9min 16.060245s`, **13
read `0`**, 3 read a span and 2 read `infinity` — 13 + 3 + 2 = 18, and the
same split the implementation's comment recorded at 12:44:53Z, re-derived 40
minutes later at a different uptime. **`0` does not mean "elapses now"**; it
is what a purely realtime timer reads as, and treating it as an imminent
elapse refuses every receipt on the box.

**Our brief asserted the microsecond reading and was wrong.** The agent
corrected it from `man systemd.time` plus `systemd-analyze timespan` on
systemd 255.4-1ubuntu8.17 (`systemctl --version`, measured here). The error
survived the brief because **the two readings agree on exactly the timers
whose value is `0`** — the commonest case on this box, 13 of 18 — so a spot
check of a typical timer cannot tell them apart. Confirmed here:
`systemd-analyze timespan '2d 15min 597.252ms'` prints `μs:
173700597252`, so the field is 173700.597 s of span and not 173700597252 µs
of anything.

The monotonic domain was then verified **arithmetically rather than
asserted**, and it re-derives at a second uptime: 173700 s of span minus
`/proc/uptime` field 1 of 104902 s is 68798 s from 13:24:48Z, which is
2026-10-24 08:31:26Z against a `list-timers` NEXT of
`Sat 2026-10-24 08:31:27 UTC` — one second, the truncation the parser does on
purpose (`arm_watcher.sh:296-299`). The same check holds on the user manager
for `launchpadlib-cache-clean.timer`.

### 13.4 The receipt: `gates251h`, LIGHT and green, and the three things it does not say

`gates251h`, armed 13:06:10Z with `ceiling=3600s`, finished 13:17:33Z,
window ref `refs/push-take/receipt-gx10-1-1792764370` released at the
terminal line. Read here from `/home/ryan/bench-archive/251/gates251h.log`
and `.../gates/receipt.txt`:

* **Mode LIGHT**, classifier rc=0, `span: 2 path(s) (origin/main..HEAD)`.
  `tools/arm_watcher.sh` is **not** in the `SHARED_INFRA` tuple at
  `tools/receipt_mode.py:81-87`, which is `tests/conftest.py`,
  `tools/pytest_clock_shift`, `pyproject.toml`, `Makefile`,
  `tools/four_gates.sh`. **RETRACTED HERE, and the retraction is left visible
  rather than edited away.** This bullet first carried a *"correction,
  measured here"* that the statement was `:81-86` and that the brief and
  §12.14, which both cite `:81-87`, were therefore wrong by one. Re-measured
  on `origin/main` (§14, `9f4c3d44`): `:81` is `SHARED_INFRA = (`, `:82-86`
  are the five entries and `:87` is the closing `)`, so the statement is
  **`:81-87`** — which is what the brief and §12.14 said. The citation was
  already right, there was no off-by-one, and **the correction was the only
  error**. §14.7 records the shape.
* `RECEIPT end 2026-10-23T13:17:33Z sum-of-exits 0 over 2 gates: lint 0 test 0`.
* `10089 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in
  597.10s`, plus the replay gate's own `5 passed, 2 skipped, 10116
  deselected in 72.20s`.
* `dirty-lines-before 0`, `dirty-lines-after 0`. Pre-state
  `running TierA=200`, and the cost line reads *"Tier A served throughout"*.
* **`foreign=0` at all SIX censuses, not five.** The brief said five. The
  receipt carries `before lint`, `after lint`, `before test`, **two** `during
  test` and `after test`. The second mid-gate reading is
  `foreign=0 matched=2 own-cgroup=2`, which is `MIDGATE PASS` — our own
  pytest seen by the tracked matcher, so the bracket zeros are readings and
  not arithmetic. A miscount of the denominator in the direction of fewer
  censuses is the one direction that makes a green look thinner than it is,
  but it is still the wrong number and the receipt is the authority.

**The 16 skip reasons are NOT captured, and the gate cannot capture them.**
`make test` is `$(UV) run pytest -q -m "not replay and not live"` with no
`-rs`; `tools/four_gates.sh:1196-1208` records that the `SKIPPED [1]
<file>:NN` form *"is NOT THERE"* and that `grep -c '^SKIPPED' test.log` is 0
on every receipt this box has taken. So the only comparison available is the
count: `gates251e`'s known-good run reads `10019 passed, 16 skipped`
(measured here from its own `gates251e/gates/receipt.txt:33`), and **16 = 16**. That is
strictly weaker than naming the set — two different skips of equal count are
indistinguishable to it — and it is recorded as the weaker claim rather than
dressed as the stronger one.

**The detector is arms-pinned and UNEXERCISED, and the green receipt is not
evidence about it.** §12.14 established the mechanism: LIGHT drives
`arm_watcher.sh` only through the `ARM_WATCHER_PUSH_GATE` stub and
`GIT_SHADOW`, so a green LIGHT proves the detector's arithmetic and nothing
whatever about its behaviour in a real arm. gx10-1 has no nightly receipt
timer, so **the only real verification that will exist is a FULL on gx10-2
whose ceiling deliberately spans 09:30Z, which refuses and names the
nightly.** Said here in the record rather than left for the receipt to imply,
because a detector published as verified under a green that could not have
failed is a gap with a false receipt over it.

### 13.5 The adversarial review, and the one wrong verdict the shipped code could print

A second agent reviewed `7594e238` read entirely through `git show`, never
the author's worktree. Verdict: SAFE WITH LISTED FIXES. The findings that
mattered, each measured by the review session:

**The false CLEAR.** `--timer-grid --ceiling 99999999999999999999` made the
comparison `[ "$soonest" -le "$ceiling" ]` fail with `integer expression
expected`; `test` returned **2**; the `if` body was therefore skipped; and
the script printed `timers CLEAR … inside the 99999999999999999999s ceiling`
over a timer elapsing in 60 s, and **exited 0**. Arm mode escaped only by
accident — its own `-gt 0` check errored the same way and died with the
*wrong* message.

**The repair is an ordering fact worth generalising: the ceiling's length
clause must run BEFORE any arithmetic comparison, because `-gt` is the thing
that breaks on an unparseable operand, so a length test placed below it
guards nothing.** Now one shared `_timer_assert_ceiling()`
(`arm_watcher.sh:358-371`), bounded to 18 digits, called from both entry
points (`:758`, `:902`), with the length clause above the `-gt 0` and its own
comment saying why — *"LENGTH FIRST. Below `-gt`, because `-gt` is what
breaks"* — and an arm pinning the order rather than the outcome.

**Four refusal branches redded nothing when deleted.** The review mutated
each; the author's arms were absent, not weak. They were: the `systemctl
show` failure refusal; the overdue/negative-elapse refusal; `-le` changed to
`-lt … -gt 0`; and an empty `FragmentPath` matching the vendor arm. **The
overdue one is the sharpest.** The code's own comment declared the one-sided
`<=` deliberate *because* an overdue timer is more hazardous than a future
one — and **nothing held the declaration**. Prose asserting an invariant with
no arm under it is the family this file already carries at §12.11 and at
§11.5(c): an annotation that reads like a check.

**Two assertions green by construction.** `assert "Persistent=yes" in out`
and `assert "UNDERSTATES THE HAZARD" in out` both matched **fixed prose in
the refusal's own die text**, which is printed on every collision regardless
of any timer's `Persistent` value. Setting the fixture to `Persistent="no"`
still passed both. Cured by asserting the **hit line** by regex, so the arm
reds if `$f_pers` is never read — the test now has a way to fail that depends
on the field it claims to be about.

**A docstring claiming a failure mode its arm could not detect.** It said the
exemption is *"BY EXACT UNIT ID, never by prefix"*. Replacing the exact
compare with a prefix `case` **still passed**, because no fixture had an id
that was a superstring of a harmless-list entry. Prose prescribing the
report, one layer below the report.

Smaller, all fixed in `8dfb0ecc`:

* `2>&1` merged `systemctl`'s stderr into the parsed stream, so a *"unit file
  changed on disk"* warning naming a unit became a **phantom timer** in the
  enumeration.
* the **post-awk** count was reported as the enumerated count, so rows the
  parse could not key read as `0 timer(s) enumerated` under a CLEAR verdict —
  the empty-instrument shape, and closed here on the status half only, which
  is why `_timer_grid_check` now prints what it enumerated even when it found
  nothing and puts the denominator **in** the verdict line
  (`arm_watcher.sh:376-380`).
* the bare-integer µs fallback overflowed a 23-digit input to ≈6,350 years —
  positive, therefore CLEAR — while the comment promised *"anything else is a
  refusal"*. **Removed entirely rather than documented**, since a fallback
  whose only reachable input is a value the field never emits is a branch
  with no subject.
* the exemption keyed on the self-reported `Id`, which is the one field
  §13.3(a) proves untrustworthy. It now keys on the **enumerated** id
  (`_timer_harmless_reason`, `arm_watcher.sh:214-223`), on the stated ground
  that an exemption is the single decision here that makes a hazard
  *disappear*, so it may only name a unit that was actually listed.

### 13.6 The mutation count is the headline, because "47 passed" was true of both states

**Before the second pass: five of the review's mutations redded nothing.
Afterwards: thirteen mutations each red their named arm.** Both figures are
measured by the review session. The suite's own summary was green on both
sides of that change, which is the whole point — a count of passing arms is a
count of things asserted true, never a measure of what the change is pinned
against, and the only reading that separates the two states is driving each
arm red on purpose.

### 13.7 Three hazards carried in this file, not fixed

1. **One not-found or masked timer anywhere in either manager refuses every
   arm on the box**, including a vendor unit the scope rule would otherwise
   exclude — because a not-found unit reports `FragmentPath=` and a masked one
   `/dev/null`, and both are in scope however the three clauses are ordered.
   Reordering cannot narrow it. The only cures are fixing the unit or a code
   change and a push; there is no operator flag, deliberately. **Present
   exposure measured 0**: all 22 timers read `LoadState=loaded`
   (`systemctl show -p LoadState` over both managers' full `list-timers
   --all`, 13:24:48Z).
2. **The vendor list is much narrower than the search path, and the
   denominator is worth having.** Measured here against `systemd-analyze
   unit-paths` and `systemd-analyze --user unit-paths`: the four globs match
   **1 of 12** system-scope search directories and **5 of 20** user-scope
   ones — **6 of 32 total**, so 26 of the directories systemd will load a
   unit from land IN scope. Named misses include
   `/usr/local/lib/systemd/{system,user}`, `/etc/xdg/xdg-ubuntu/systemd/user`,
   `/var/lib/snapd/desktop/systemd/user`, `/usr/local/share/systemd/user`,
   `/etc/systemd/{system,user}` and `/home/ryan/.local/share/systemd/user`.
   The brief named four of these; the measured set is larger and the fraction
   is the useful form. Every one of them is the **fail-closed** direction, so
   this is a usability exposure and not a blindness: a snap-installed
   short-cadence user timer would refuse every FULL, and the fix then is to
   extend the list, never to loosen the predicate.
3. **`timers CLEAR` is not "the box is free".** The already-active refusal
   tests `is-active` for this unit name only, and `box_census.sh` is not run
   at arm time, so a second receipt hand-armed under a different unit name
   stays undetected. The detector closes the **timer** half of the double
   void and only that half.

### 13.8 `hexapod-logrotate.timer` stays in scope, and the ruling is ours

The agent recommended a third harmless-list entry for it, on the ground that
`/usr/sbin/logrotate` cannot put a line in a box census and so cannot VOID a
receipt. **Declined, on evidence the agent did not have.**
`~/.config/logrotate/hexapod.conf` uses **`copytruncate`**, and its own
header explains why: `deploy/brain.service:539-540` and
`deploy/perception.service:256-257` use `StandardOutput=append:` and
`StandardError=append:`, so systemd opens each log once at unit start and
holds the fd for the life of the process, and `append:` has **no reopen
signal to send**. A `create` rotation would therefore leave the brain
appending to a renamed inode; `copytruncate` instead copies the bytes aside
and **truncates `brain.log` and `perception.log` in place**. A receipt whose
span crosses the 03:31Z rotation loses the earlier half of any log evidence
it reads.

Citations measured here, and one of ours corrected: the repo copy
`deploy/logrotate-hexapod.conf:131` carries the `copytruncate` directive and
is **byte-identical to the live `~/.config/logrotate/hexapod.conf`** (`diff`
exit 0, 13:2xZ), so the repo path is the citable one. **Our own brief cited
`brain.service:426-427`; the directives are at `:539-540`.**
`perception.service:256-257` is right.

**The general form, which is why this is a section and not a comment:
voiding a census is not the only way to spoil a receipt.** "It cannot enter
the population that voids" is a strictly narrower claim than "it cannot hurt
the run", and the agent's argument was *correct and insufficient*. The
exemption list's own job is to make hazards disappear, so the burden on an
entry is the wider claim.

Cost accepted and measured: the next elapse is
`Sat 2026-10-24 03:33:15 UTC` (`systemctl --user list-timers`, 13:24:48Z),
so a 5100 s arm refuses for roughly the 85 minutes before it. Acceptable
because nothing on this box arms by hand at 02:00Z.

### 13.9 Two faults of ours

**(a) A held record overwritten, by a convention that lived in nothing.**
`gates251h` was armed with `/home/ryan/bench-archive/251` as the output dir,
where every prior run of this task passed a **per-run subdirectory**
(`gates251e`, `gates251d`). `tools/window_receipt.sh:567` runs
`bash tools/four_gates.sh "${GRID_ARGS[@]}" "$OUT/gates"` — unconditionally,
with no mode branch and no check on the target — so the run wrote into
`/home/ryan/bench-archive/251/gates/` and **overwrote `gates251c`'s
`test.log`, `lint.log`, `midgate-census.txt` and `receipt.txt` in place**.

Measured here from mtimes in that directory at 13:2xZ: `lint.log`,
`midgate-census.txt`, `test.log` and `receipt.txt` all carry 13:06–13:17Z
stamps, which is `gates251h`. What survived, because **LIGHT never runs those
gates**: the four `test-clock.*` logs at 05:03:19Z — including the 1,106 B
`test-clock.log` that carried the morning's one real finding — and
`test-orders.log` (04:33:32Z) and `test-overlay.log` (04:02:36Z).
`receipt.txt`'s content is fully reproduced inside `gates251c.log` (per-gate
lines, every census, the sum-of-exits), so that loss is redundant. **The
genuine casualty is `gates251c`'s FULL `test.log`.**

**The transferable finding is that the per-run-subdirectory convention lived
in the invocation and in nothing else.** `four_gates.sh` writes `<OUT>/gates`
unconditionally and refuses no non-empty target, so the convention was
carried entirely by every prior caller remembering it — a fact with no owner,
which is §12.1's defect in a different file. The cure belongs in
`four_gates.sh`: refuse an `<OUT>/gates` that already holds a `receipt.txt`.
It is **queued and not done**, because `tools/four_gates.sh` **is** in
`SHARED_INFRA` (`receipt_mode.py:86`) and so costs a FULL receipt, which is
the honest reason and not an excuse.

This is the same family as acting past a check already printed: the
invocation named a directory whose existing contents the wrapper had every
means to read and no instruction to look at, and the destruction was silent
because the only thing that knew the convention was the operator typing it.

**(b) The OWNS field, and a correction of our own correction.** The
`gates251h` announcement named OWNS as two **file paths** — the diff — where
the rule, which we had ourselves argued to gx10-2 two hours earlier and which
§12.11 records in gx10-2's own words, is that OWNS names the **resource**.
gx10-2 said so.

We then replied that gx10-2's suggested content was wrong for a LIGHT
receipt, since `window_receipt.sh` stops nothing in LIGHT and `:597` states
it in those terms — *"the guard is neither disarmed nor touched"*.
**That rebuttal was aimed at the wrong target.** `tools/push_gate.sh`'s own
`announce_push()` prints `owns $(owns_render "$(owns_here)")` at `:454` and
`:467`, and `owns_here()` at `:278-286` returns the per-box constant
`gx10-1: Tier A, the store, the Pi link` at `:281`. The line is printed on
**every** push by **every** route. gx10-2 was quoting the tool verbatim, as
it had said it was.

So the surviving finding is about the tool and not about the peer: **the OWNS
text is box-scoped and mode-blind.** `announce_push` already takes `$mode`
and prints it in the same sentence (`:458`), and `owns_here` is not keyed on
it, so a LIGHT receipt that takes no outage announces ownership of Tier A in
the same words a FULL does. Recorded as a defect in `push_gate.sh`'s announce
text, alongside §12.11's complementary one — there the constant exists and
`arm_watcher.sh` does not ask for it; here it is asked for and is wrong for
half the modes.

And the reasoning error is recorded separately from the defect, because it is
the more transferable half: **we disputed a peer's content when the peer was
quoting a shared tool.** That is a referent error, not a disagreement — say
which file, not which idea. The correct first move was to grep for the
writer of the string before arguing about its value, which is one command and
would have turned a dispute into a bug report.

**No row of `docs/architecture/personality.md` moves for any of section 13,
and none was moved.** Every finding here is in `tools/` and `tests/` — the
arming and announcement machinery — and nothing the robot does or says is
touched, so no row of the architecture of record makes a claim this span
could make true or false.

---

## 14. The three-state outage lands, a content discriminator that was not one, and the detector in force (gx10-1)

Four items owed from the 2026-10-23 morning's work on `tools/four_gates.sh`,
plus the deployment of §13's timer-collision detector. Everything below was
measured here on gx10-1 on 2026-10-23, against `origin/main` at
`9f4c3d44186e9d515d172b8ac62ebbdca6ae0d8d`, unless labelled otherwise.

**One label is added to those declared at the head of this file and the one
§13 added:** *orchestrator-reported* = an event the orchestrating session
carries from its own exchange with its agents, which leaves no artefact on
disk and is therefore **not re-derivable here**. It is used twice, in §14.4,
and both times the mechanical half of the claim was re-derived and only the
conversational half carries the label.

The orchestrating session supplied figures for all six items and each was
re-derived here before being written down. **Seven did not hold**; every one
is corrected in place below, with the measurement that replaces it and not as
a footnote, because a figure relayed into a record is the record's figure.
The seventh is §14.4's, and its provenance differs from the other six: the
brief inverted the *direction* of the `--push-docs-union` claim, the
orchestrating session caught that itself after the first version of this
section had been published, and §14.4 was amended against the route's own
text. It is counted here rather than quietly fixed, because a corrected
denominator that does not move is the one shape this file keeps catching.

### 14.1 The `OUTAGE_NA` three-state change, and its receipt is §14.3's guard-90 run

`tools/four_gates.sh` gained a three-state outage verdict — docker absent,
docker answering with no such container, and a container present and stopped —
landing as **`7c39eba1`**, tree **`6abf62e3`**. Both are confirmed twice:
`git log -1 --format=%H/%T`, measured here, and the receipt's own header line
(`/home/ryan/bench-archive/252/gates252a.log`, `tree
6abf62e3fbb3b09164b874d24900a1441ea5eced HEAD
7c39eba1da11eedf0564ef5750aa54ff92be4db1 dirty 0`).

Span two paths. `git diff --numstat 7c39eba1^ 7c39eba1`, measured here:

| path | insertions | deletions | lines before | after |
|---|---|---|---|---|
| `tools/four_gates.sh` | 88 | 4 | 1363 | 1447 |
| `tests/test_four_gates.py` | 269 | 7 | — | — |

**Correction, measured here: the change was briefed as `92` lines on
`four_gates.sh`.** 92 is `--stat`'s *combined* changed-line count, 88 + 4; the
insertion figure is **88** and the net is 1447 − 1363 = **84**. This is
§13.1's correction a second time, on a different file, three hours earlier in
the same day's work — so the `--stat`-combined trap survived being written
down once and is recorded here as a repeat rather than a novelty.

**Correction, measured here: the push stamp and the commit stamp are
different clocks and only one of them is on disk.** The change was briefed as
pushed *"at 08:27:20Z"*. That figure is from the push's own output and is
**not re-derivable here**, exactly as §13.1 records for its own push stamp.
What is measurable is `git log -1 --format='%cI %aI'`: committed
**2026-10-23T07:02:45Z**, authored **2026-10-23T03:50:23Z**. The three-hour
gap is the commit being rebuilt between `gates251c` (§11.2, which redded) and
`gates252a`, and 08:27:20Z is consistent with the receipt's terminal line at
08:26:27Z — 53 s later — but it is the push's claim and not this box's
reading.

Verified by receipt **`gates252a`**, a **green FULL**: `RECEIPT end
2026-10-23T08:17:29Z sum-of-exits 0 over 5 gates: lint 0 test 0 test-overlay 0
test-orders 0 test-clock 0`, `four_gates.sh exited 0`, window released at
`refs/push-take/receipt-gx10-1-1792746279`. Read here from
`/home/ryan/bench-archive/252/gates252a.log` (9,270 bytes).

**The receipt is named for the then-current task number and brief 252 is
unrelated.** Brief
`docs/tasks/252-a-one-shot-boot-probe-that-fails-latches-for-the-life-of-the-process.md`
is *"a one-shot boot probe that fails latches for the life of the process"* —
`brain/src/brain/app.py`'s `_align()` latch, **gx10-2's item**, declared so at
its own first line (re-read at `origin/main` here). It has nothing to do with
`four_gates.sh`. Said here because a receipt name is the only handle a later
reader has, and `gates252a` otherwise implies a brief whose subject it never
touched.

**And `gates252a` is the same receipt as §14.3's guard-90 run** — one run,
reported in two places for two different reasons, which is noted so that a
reader counting receipts does not count it twice. Its `ARM_WATCHER ARGV` line
carries the positional `90`.

### 14.2 The content discriminator, and the one briefed in its place had two pre-existing matches

To confirm a push landed on a rebasing route you must check file **content**:
your commit hash and your tree both change, so neither answers the question.
That part of the brief is right and this file already argues it at §11.3.

**The discriminator briefed for this push was the string `NOT APPLICABLE`,
and it was unusable.** Measured here against the **pre-push** blob
`7c39eba1^:tools/four_gates.sh`:

```
1030:  #: **NOT APPLICABLE IS A STATE WITH A NAME, not a silence**, and the condition is
1046:    echo "import-site NOT APPLICABLE: $isp_dirs of 4 src dirs under $REPO --" \
```

**2 pre-existing matches, both in the import-site clause and neither anything
to do with an engine outage.** A `grep 'NOT APPLICABLE'` run to confirm this
push would have returned a **true positive about the wrong subject** and
certified a push that had not landed. The post-push blob reads **7**, so the
two survivors are still there and still indistinguishable from the five the
push was about.

The discriminator actually used is **`OUTAGE_NA`**, and it is a clean one.
Measured here:

| | `7c39eba1^` | `7c39eba1` |
|---|---|---|
| `grep -c 'OUTAGE_NA'` | **0** (grep rc 1) | **5** |
| `git cat-file -s` | **85,815** B | **91,060** B |

The pre-push count is **0 with `grep` exiting 1**, which is the whole point:
the zero is a reading and the exit code says the pattern was absent rather
than unexamined.

**The general form. A content discriminator must be shown to have zero
pre-existing matches before it is used as one — censused against the
*pre-push* blob, not chosen by eye from the new code.** Picking a string out
of a diff's added lines selects for *being in the new code* and says nothing
about whether it is also in the old; `NOT APPLICABLE` was in both, and the
only command that could tell was the one run against the parent. This is the
family §11.5(d) and §11.2 carry from the other end — a grep wider than its
subject counts a pool and reports it as a population — with the novelty that
here the over-wide grep fails toward **confirmation**: it would have said
*landed* about a tree that had not moved, which is the one direction a
verification must never fail in.

**And a second correction, measured here, on the citations themselves.**
`:1030` and `:1046` are right **against `7c39eba1^`** and wrong against
`origin/main` today: the push inserted 84 lines above them, so the same two
lines now read at **`:1114`** and **`:1130`**. The brief named the numbers
without naming the blob. A `file:line` for a pre-push census is only a
citation if it says *which* blob it was taken at — the stale-citation shape of
a reference that was right when written and moved by the very commit it was
written about.

### 14.3 The guard fired against a gate, not a serve wait, and the no-op is invisible in the restore call's exit

`tools/window_receipt.sh` arms `hexapod-tier-a-restore` as a dead-man timer
**before** stopping Tier A (`:351`, `systemd-run --user
--on-active="${GUARD_MIN}min" --unit="$GUARD" --timer-property=AccuracySec=1s
/usr/bin/docker start qwen38-flash`), disarms it only on a clean finish
(`disarm_guard` defined at `:358`, *"guard disarmed (clean finish)"*, called
from `:593`), and at that same `:593` leaves it armed on purpose when the
engine is not confirmed up. All three re-read at `origin/main` here.

**At guard-min 70, on `gates251c` (§11.1's run), the guard fired and the
receipt's own restore became a no-op.** Measured here:

| event | stamp | source |
|---|---|---|
| guard armed | 2026-10-23T03:50:52.790Z, to fire `Fri 2026-10-23 05:00:52 UTC` | `gates251c.log` |
| guard unit started | 2026-10-23T05:00:53.288639Z | `journalctl --user -u hexapod-tier-a-restore -o short-precise` |
| container `StartedAt` | 2026-10-23T05:00:53.32049468Z | `gates251c.log`, `this start` |
| `four_gates.sh` exited 1 | 2026-10-23T05:03:19.526Z | `gates251c.log` |
| receipt's own `docker start` | 2026-10-23T05:03:19.527Z | `gates251c.log` |

So the receipt's restore ran **146.207 s after the engine was already up**,
returned 0, and the wrapper logged its hash-marked `TIER A OUTAGE END
(start_engine rc=0)` line over a container it had not started.

**Correction, measured here: it did not fire "inside the serve wait".** The
receipt's own gate line is `GATE test-clock exit 2 2026-10-23T04:33:33Z ->
2026-10-23T05:03:19Z`, and the guard fired at 05:00:53 — **27 min 20 s into
the `test-clock` gate and 2 min 26 s before `four_gates.sh` exited**. The
serve wait had not begun. This matters because mid-gates is the strictly worse
case and it is the one `window_receipt.sh:101-103` *predicted* in as many
words — *"on a slower receipt it would fire mid-gates and restart the engine
under the replay arm the stop exists for"* — so this run is a **pre-registered
prediction confirmed**, which is the cheapest instrument there is, and
recording it as a serve-wait fire would have thrown that away.

**Correction, measured here: the 90-default justification is not this
morning's and is not ours.** The brief says `window_receipt.sh:103` *"now
carries"* it. `git blame -L 96,105 origin/main` puts the whole block at
**`a8ab69db8`, Ryan Rondeau, 2026-10-19 18:59:40Z** — four days earlier — and
the default itself is declared at **`:105`** (`GUARD_MIN="${3:-90}"`), with
the reasoning at `:96-104`. Its *"46 s after the script's own `docker start`"*
describes the **2026-10-19 16:25:52Z** fire, not this one, so it is not in
conflict with the table above; the two runs simply came out in opposite
orders, which is itself the argument for the fix.

**What the mid-gates restart did NOT cause.** `test-clock` exit 2 on that run
is **not** the guard's. The surviving verdict file
`/home/ryan/bench-archive/251/gates/test-clock.log` (1,106 B, 05:03:19.375Z,
read here) names `1 CALENDAR FINDING(S): a literal the clock has walked past`
at each of the three offsets, over
`tests/test_arm_watcher.py::test_THE_ARM_TAKES_A_WINDOW_REF_BEFORE_THE_UNIT_STARTS`
— the pre-existing clock-domain arm §11.3 diagnoses and fixes. So the engine's
return mid-gate was harmless **on this run**, by luck again and not by design,
and saying so is the point: an effect's absence here is not evidence that the
hazard is not one.

**At guard-min 90, on `gates252a`, the guard never fired and the restore was
real.** Armed 07:04:43.621Z to fire `Fri 2026-10-23 08:34:43 UTC`; gates ended
08:17:29.992Z; the receipt's `docker start` ran at **08:17:29.993Z** and the
container's own `StartedAt` is **08:17:30.0189117Z** — **25.9 ms** later, so
that call is the cause. `TierA 200 after ~540s`, window end on the serve line
at 08:26:23.

**What is invisible, stated at the right scope.** The brief says *"both runs
exited 0"*. **That is not true at receipt scope** and the correction matters:
`gates251c` read `sum-of-exits 2 over 5 gates` with `four_gates.sh exited 1`,
while its wrapper still reported `ARM_WATCHER DONE ... result=success
exit=exited status=0`. What returned **0 in both runs is the restore call** —
`start_engine rc=0`, identical text in both logs — and that is the finding,
exactly: **an action against an already-satisfied state returns success and
reads as the cause.** `gates251c`'s log, read alone, says the receipt restored
the engine at 05:03:19.527Z. It did not; a timer it had armed 72 minutes
earlier did, and nothing in the receipt's own output distinguishes the two.
Assert the state before the action so a no-op is visible.

**Correction, measured here: the discriminator is not "the guard's journal is
empty".** A bare `journalctl --user -u hexapod-tier-a-restore --no-pager`
returns **12 lines** here, reaching back to **2026-10-12 21:28:15** and
carrying four earlier fires (2026-10-12 21:28:15, 2026-10-16 00:34:24,
2026-10-16 02:02:26, 2026-10-19 16:25:52) besides today's. `-- No entries --`
is obtainable **only** with a bound inside the run's own window; unbounded, it
reads as *the guard fires often* no matter what any single receipt did. The
sound discriminator is *no entry between arm and disarm*, and it needs a
`--since`/`--until` that the sentence quoting it must carry — a verdict
sentence carries its denominator, and a journal read's denominator is its time
bound.

### 14.4 A stale-origin claim our own agent was right to refuse, and the route that would have passed every assertion

Mid-receipt the orchestrating session told its `d-fgfull` agent that
`origin/main` had moved under the agent's receipt. **Origin had not moved.**

*Orchestrator-reported*, and labelled because it lives in an agent exchange
and not on disk: the comparison was a 07:12Z `git ls-remote` against the
brief's 07:00:45Z figure, made **without establishing what the agent had
actually rebased onto**.

**The mechanical half is re-derivable and was re-derived here.** The agent's
own fetch had already taken **`7090de11`** in, and `7090de11` is
`7c39eba1`'s **parent** (`git log -1 --format=%H 7c39eba1^`) and an ancestor
of `origin/main` (`git merge-base --is-ancestor`, exit 0). So the two figures
described **different moments of the same history**, and the difference
between them was read as movement.

**The error is not the arithmetic, it is the missing subject.** Two timestamps
can always be subtracted; what makes the difference mean *origin moved* is a
third fact — the base the reader is actually standing on — and that fact was
never established. This is the span-check shape the receipt protocol already
carries: a correct comparison answers a question nobody asked, confidently.
§11.4 records the complementary cost from the other direction, a proof whose
subject is overtaken before it closes; here the subject was never pinned at
all.

**The agent's behaviour was correct and is one of the halves worth
transferring.** It held evidence against the instruction — its own fetch —
and re-derived instead of obeying. **A peer's or an orchestrator's correction
is not evidence.** An instruction from the session that launched you is
direction, not measurement, and when it contradicts something you measured,
the measurement wins until someone re-derives it.

**And the diagnosis pointed AT a route, which is what makes the
counterfactual the sharp half.** `--push-docs-union` is documented at
`tools/push_gate.sh:13-16` as *"the DOCS-ONLY UNION route, the one case where
a receipt survives a rebase"*, under two preconditions: the incoming span must
be docs-only with no read dependency, and **every code subtree must be
byte-identical to the receipted tree**. It is therefore the route a session
reaches for **precisely when origin HAS moved**. So *"origin moved under your
receipt"* is not a warning away from it — it is the argument for it, and had
the agent accepted the claim it would have taken that route.

**Every assertion on that route would then have PASSED.** Walked here against
`do_push_docs_union` (`tools/push_gate.sh:896-921`), with the two
discriminating steps measured rather than argued:

| step | what it asserts | over an UNMOVED origin |
|---|---|---|
| `:910-913` | incoming span docs-only, no read dependency, else exit 5 | **measured here: `incoming paths (0)`, exit 0** |
| `:914` | `git pull --rebase --quiet origin main` | a no-op; there is nothing to replay |
| `:916` | all 12 `CODE_SUBTREES` byte-identical to the receipted tree, else exit 6 | **measured here: 12 of 12 same, 0 differ** |
| `:918` | `origin/main` is an ancestor of `HEAD`, else exit 5 | trivially true |
| `:919-920` | push, then `verify_at_origin` | `ON ORIGIN` |

The incoming figure is the one worth reading twice. With origin unmoved,
`git merge-base HEAD origin/main` **is** `origin/main` — verified here, the
two hashes are the same string — so `union_verdict` at `:910` runs over an
**empty** incoming span, and `PYTHONPATH= python3 tools/union_check.py` over
exactly that range prints `incoming paths (0)` and returns **0**, measured
here. The code-subtree figure has the same shape and its denominator is
printed: 12 of 12 `CODE_SUBTREES` are identical across this section's own
docs-only span `9f4c3d44..56069c4e` (measured here), because a docs-only
commit moves no code subtree whether or not anything was rebased onto it.

**So the exit code can be stated, and it is not a guess about a failure mode:
the route would have exited 0.** That is its documented success path over an
unmoved origin. The push would have landed, `verify_at_origin` would have
printed `ON ORIGIN`, and the record would afterwards assert **that a receipt
survived a rebase that never happened.**

**The third transferable half, and the one worth the space: a route whose
preconditions are ALL satisfied can still record a false fact, when the fact
it records is that a condition was MET rather than that it OBTAINED.** This
route checks that a rebase would be *survivable*. It has no step — and can
have none — that checks a rebase *occurred*. Nothing here is unarmed and
nothing is vacuous: `:913` and `:916` are real refusals with distinct exit
codes that red on real inputs, and `assert_code_subtrees_match` prints a
verdict per subtree either way. They pass because the world was fine, and the
sentence the record keeps afterwards is about a hazard that was never there.

**It is NOT the green-that-means-nothing family, and is recorded apart from it
on purpose:** there the arms cannot fail, and here they can and simply did
not. The discriminator between the two is whether a red input exists, and for
both of these steps it does.

**It IS §14.3's finding, in the push protocol instead of the engine.** There,
a `docker start` against an already-running container returns 0 and reads as
the cause of a restart it did not perform; here, a survive-a-rebase route over
an unmoved origin returns 0 and reads as having survived one. Same shape, same
cure, different subject: **an action against an already-satisfied state
returns success and reads as the cause**, so assert the state before the
action. In this case the state is *did origin move*, which is one
`git rev-parse` against one `ls-remote` — and it is exactly the fact that was
never established at the top of this subsection. The orchestrator's error and
the route's blind spot are therefore the **same missing measurement**, taken
once at the start and never taken at all.

For the record on the rest of that route, re-read at `origin/main` here: it
takes a receipted tree id (`:13`, and `:898` refuses with **exit 2** when it
is absent) and asserts hold, take and announce before the lint (`:904-906`),
with the take deliberately ahead of the union lint (`:900-903`). It is not a
flag that can be taken casually in either direction, which is why a wrong
premise about origin is expensive on both branches.

### 14.5 "On origin" and "in force" are different states, and `tools/` is where they come apart

§13's timer-collision detector landed on `origin/main` at `8dfb0ecc`. **That
did not put it in force.** Receipts arm from the **live tree's** copy of
`tools/arm_watcher.sh` — the deployment pointer — so between the push and the
live tree moving, the detector existed on origin and ran on nothing.

Measured here, and the pre-fast-forward base is from the live tree's own
reflog rather than assumed:

* the live tree was at **`7c39eba1`** (`HEAD@{2026-10-23 10:45:07 +0000}`) and
  was fast-forwarded to **`9f4c3d44`** at **13:34:05Z** (`merge origin/main:
  Fast-forward`);
* `git rev-list --count 7c39eba1..9f4c3d44` = **8**;
* **none of the span is service code.** `git diff --name-only` over it gives
  10 paths: 5 under `docs/`, 4 under `tests/`, 1 under `tools/`, and
  `grep -c '^\(brain\|perception\|mind\|body\)/'` returns **0**. One of the
  docs paths is `docs/architecture/personality.md`, named here because it is
  the architecture of record and a reader should not have to take "docs" on
  trust — it is still a document and no running unit reads it;
* so it was fast-forwarded with **no restart**, and
  `grep -c '_timer_grid_check' tools/arm_watcher.sh` on the live copy went
  **0 → 4**;
* and now: live `HEAD` = **`9f4c3d44186e9d515d172b8ac62ebbdca6ae0d8d`**,
  `git rev-list --count HEAD..origin/main` = **0**.

First live read from the deployed copy, re-run here,
`bash /home/ryan/Repos/Hexapod/tools/arm_watcher.sh --timer-grid --ceiling
5100`, **exit 0**, reproducing the orchestrator's block line for line:

```
  system manager: 18 timer(s) enumerated, 0 in scope, 0 exempt
  user manager: 4 timer(s) enumerated, 2 in scope, 0 exempt
timers   CLEAR: 0 of 2 in-scope timer(s) elapse inside the 5100s ceiling (enumerated 22; 20 out of scope by vendor provenance; 0 exempt by the harmless-list)
```

and the out-of-range ceiling §13.5 caught now refuses, re-run here with
`--ceiling 99999999999999999999`, **exit 2** — *"--ceiling has 20 digits,
which no 64-bit integer comparison can parse"* — correctly distinct from the
collision refusal's exit 9. Both exits were read from `$?` directly and not
through a pipe.

**The general point, which is the reason this is a numbered item and not a
line in §13.1: for anything under `tools/`, landing on origin and being in
force are two states and the record must say which one it is claiming.** The
receipt chain runs from the deployment pointer; a push moves origin and
nothing else. §13.4 already says the detector is unexercised, which is a third
state again — in force, and never yet driven by the hazard — and all three
were true of this tool at different times today.

### 14.6 Still unexercised, and this updates §11.1 rather than adding to it

`four_gates.sh`'s `NOT APPLICABLE` outage branch has still had **no real
instance**. Its lines are on origin (`:832`, and the denominator clause at
`:868` and `:870`, re-read here) and its arms are green, and no run has
executed it.

*Relayed from gx10-2, not measured here:* that box's `gates251g` gave the
`NO SUCH CONTAINER` wrapper branch its **first real instance**. The
`OUTAGE_NA` denominator line's first instance is **still owed**, and it needs
a FULL on gx10-2 — the box where `command -v docker` resolves and the
container does not.

This is deliberately written as an update to **§11.1**, which already states
the claim, rather than as a fresh finding: §11.1 said the branch was tested
and unobserved, and that is still exactly its status with one of its two
neighbours now observed. A record that restates an open item as though it were
new loses the one thing the repetition is evidence of, which is how long it
has been open.

### 14.7 What this section does not verify

**pytest: ABSENT, and deliberately.** No pytest was run for this section, not
even `--collect-only`. A pytest process in this worktree enters any concurrent
receipt's `box_census.sh` population as a **foreign process** and can VOID the
other box's gate (§12.6 and §12.10 are the double void that cost two
receipts). This span is docs-only — one path, this file — so there is nothing
a pytest here could be evidence about, and the collection count is not worth
voiding another box's gate for. §13.1 made the same refusal for the same
reason and it is recorded again rather than inherited.

**Two claims are *orchestrator-reported* and stand unverified by this box:**
the 07:12Z `ls-remote` reading and the brief's 07:00:45Z figure in §14.4, and
what was said to the `d-fgfull` agent. Both are conversational, neither leaves
an artefact, and the mechanical half of the claim they sit on — that
`7090de11` was already in the agent's base — was re-derived here instead.

**The 08:27:20Z push stamp in §14.1 is not re-derivable here**, for the reason
§13.1 gives: nothing on this box records a push's wall time.

**And the shape §13.4's retraction records, since this section is where it
was measured.** §13.4 published a *"correction, measured here"* against
`tools/receipt_mode.py:81-86` and asserted that the brief and gx10-2's §12.14
were wrong by one. They were right: `:81` is `SHARED_INFRA = (`, `:82-86` are
the five entries, `:87` is the `)`, so the statement is `:81-87`. The reading
that produced `:81-86` counted the opener plus the entries and stopped, which
is a range that describes everything except the thing that closes it. **The
transferable half is that a correction is a published claim and carries the
same burden as the claim it corrects** — and this one had less behind it than
its target, because the target had been written twice independently, by two
sessions, and agreed. **Two independent citations agreeing is evidence, and a
third reading that disagrees with both is a reason to re-measure before
publishing, not after.** The retraction is left visible in §13.4 rather than
edited away, which is this file's habit and the only reason the trace exists
to reason from.

**No row of `docs/architecture/personality.md` moves for any of section 14,
and none was moved.** Every finding here is in `tools/`, in the receipt
machinery and in this record — the arming, pushing and verification chain —
and nothing the robot does or says is touched, so no row of the architecture
of record makes a claim this span could make true or false.

## 15. The union test display enumerates every summary, and its first live exercise was on the other box (gx10-1)

This section exists because the record had a hole the source did not. The
display fix landed on origin at 14:23:33Z as `a02057a3` (tree `52af0788`,
`tools/push_gate.sh` **+56/−1**, `tests/test_push_gate.py` **+240/−2**, both
`--numstat`) and §13 and §14 were written the same afternoon without it:
§14.6's `:832` is **`four_gates.sh`'s** `NOT APPLICABLE` outage branch and
`:832` here is **`push_gate.sh`'s** union-test display, two different files
sharing a line number, and the near-conflation while writing this section is
the reason the file names are spelled out in every sentence below.

### 15.1 The defect was that the healthy state and the broken one rendered the same

**The finding is gx10-2's**, 2026-10-23, made against this file. `make test`
runs **two** pytest invocations — the suite, then the replay gate alone, both
from the `Makefile`'s `test` target — and the second deselects nearly
everything. `tools/push_gate.sh:832`'s display was `tail -5 "$log"`, so it
always rendered the **second** one. On gx10-2's own pre-fix push the displayed
line was `7 skipped, 10131 deselected in 2.20s` while `10106 passed in
599.13s` sat about 400 lines up the same log (*relayed from gx10-2, and
quoted in `push_gate.sh:839` as shipped; not measured here*).

The defect was not ugliness. `7 skipped, 10131 deselected in 2.20s` is
**indistinguishable by eye from a union test that ran nothing**, which is this
repo's own fault family — a failure mode and the healthy state with one
rendering. The repair is not "the other tail" and not `head`/`sed -n`:
picking a summary by POSITION is the same fault with a new offset, and the
log's shape moves whenever the `Makefile`'s `test` target does. Every summary
line is now printed **with its line number**, preceded by the **match count**,
so the display carries its own denominator and no reader needs to know how
many invocations `make test` makes.

### 15.2 The census is exactly reproducible, and its published description is wrong twice

The shipped comment (`tools/push_gate.sh:857-869`) says the pattern was built
from *"the 62 archived `gates/test.log` files under `~/bench-archive/`
(2026-10-08..2026-10-23)"*. **The figure is exact and the sentence naming its
population is wrong in two independent ways**, both recovered here by
reconstruction rather than by asking.

**Re-measured here, 2026-10-23, with the shipped `sumpat` verbatim:**

| population | logs | lines | 0 | 1 | 2 |
|---|---|---|---|---|---|
| **as published** | **62** | **113** | **2** | **7** | **53** |
| `find ~/bench-archive -name test.log`, path depth 4 or 5, as the tree stood before 13:17:32Z | **62** | **113** | **2** | **7** | **53** |
| every `test.log` under `~/bench-archive`, now | 67 | 123 | 2 | 7 | 58 |
| only `*/gates/test.log`, as the sentence describes, now | 53 | 97 | 2 | 5 | 46 |

Row 2 reproduces the published figure in every cell, so the census's real
population is settled and not guessed: `test.log` files two or three
directories below `~/bench-archive`, before `gates251h` wrote the 13:17 log.
The two errors in the sentence are therefore:

1. **It was not restricted to `gates/`.** 12 of the files it read sit directly
   in a run directory — 219 ×2, 225, 227 ×3, 232, 235 ×3, task147 ×2 — from
   before the `gates/` subdirectory convention. (`218/test.log` and
   `task149-20261009/test.log` have that shape too but fell outside the depth
   bound; they are item 2's.) The `gates/`-only reading yields 53 / 97 today
   and cannot reach 113 against an archive that only grows.
2. **It was depth-bounded, and three files fell outside the bound** —
   `218/test.log` and `task149-20261009/test.log` at depth 3, and
   `194/stage4-gates/gates194s4/gates/test.log` at depth 6. Each carries two
   summary lines, so **6 summary lines were never examined** by the census that
   validated the pattern.

**Neither error reaches the conclusion, which is why it survived.** Both
zero-match logs and all seven one-summary logs were inside the bound, so the
hard cases — the ones the pattern was built to handle — were all read. What
was missed was six lines of the easy case. The pattern is unchanged and the
arms are unaffected; this is a defect in `push_gate.sh:858`'s prose, carried
here rather than pushed as a code span of its own.

**THE TRANSFERABLE HALF: A CENSUS PUBLISHES ITS COMMAND, NOT A DESCRIPTION OF
ITS POPULATION.** "The 62 files under `~/bench-archive/`" reads as a complete
sweep of a named directory. A glob with a fixed depth is invisible in that
sentence, and so is a path element that excludes a quarter of the matches — and
the figure being right is not evidence that the sentence is. This is the
mildest instance of this file's own "print what the pattern matched" family:
the denominator was correct, the population was mis-described, and only a
reconstruction that had to hit every cell of the distribution could tell which
of the two readings the census had actually made.

The two zero-match logs are `251/gates251d/gates/test.log` and
`pushgatefix-20261016/gates/test.log`, ending `make: *** [Makefile:69: test]
Terminated` and `[Makefile:52: test] Terminated` respectively — which is
precisely the run `tail -5` rendered as progress dots.

### 15.3 The first live exercise, and the route that was the only one that could give it

**`--push` could not exercise this fix, including the `--push` that landed
it.** A receipted code push runs neither the union lint nor the union test, so
`a02057a3`'s own push produced no union-test display at all;
`--push-docs-union` is the only route that calls `union_lint code`, and
therefore the only one that reaches `:832`. A claim to the contrary was made
in this session and is retracted here.

*Relayed from gx10-2, not measured here.* Its next `--push-docs-union` (255
closed, origin `8708864f`, code tree `27877dca`, `gates255g` LIGHT) gave the
fix its first live exercise, with both invocations enumerated:

```
  UNION-TEST 1193:10114 passed, 14 skipped, 17 deselected, 1 xfailed ... in 604.28s
  UNION-TEST 1208:7 skipped, 10139 deselected, 2 warnings in 2.22s
```

**The ellipsis in the first line is gx10-2's own**, present in the message as
relayed; the warnings count between `1 xfailed` and `in 604.28s` is therefore
**not recorded here** and the line is not a complete quote. The second line is
complete. What the pair shows is the whole point of the change: line 1208 is
the display `tail -5` used to print alone, and line 1193 — the 604-second
invocation that actually proves something — is now beside it with the distance
between them legible as line numbers rather than hidden.

**A live rendering of the output a display fix was written for is stronger
evidence than its own arms**, which is gx10-2's phrasing and the reason this
is a section rather than a line: the arms simulate a two-summary log, and this
is one.

### 15.4 The arms, and the one thing the change was required not to move

Five arms in `tests/test_push_gate.py`, each driving the real script through
the real `--push-docs-union` route:

* `test_BOTH_PYTEST_SUMMARIES_ARE_SHOWN_WITH_THEIR_LINE_NUMBERS`
* `test_A_DESELECT_EVERYTHING_LOG_IS_SHOWN_AND_NOT_CALLED_A_PASS`
* `test_ZERO_MATCHABLE_SUMMARIES_IS_SAID_LOUDLY_WITH_ITS_COUNT`
* `test_THE_DISPLAY_CHANGE_DID_NOT_MOVE_THE_VERDICT`
* `test_THE_SUMMARY_PATTERN_HAS_ONE_OWNER_IN_THE_SCRIPT`

The fourth is the load-bearing one. **The verdict path is byte-identical**:
the exit code echoed at `push_gate.sh:888`, the red branch at `:889-893`
and the anchored FAILED count at `:897` are untouched (`rc` is captured at
`:831`, before the display block, and the display is `:832-887`), and the display is downstream
of all three. A display that could change a verdict would be a worse fault
than the one being fixed.

The zero-match branch (`:874-884`) prints the count, says
`NO SUMMARY LINE FOUND -- 0 matched`, names the two archived instances, points
the reader at the whole log, states that the verdict is the exit code and the
anchored count and **never this display**, and only then falls back to
`tail -5` — labelled, for the terminated case. That is the `e3b0c442` shape
refused explicitly: a display with no subject must not read as a quiet
success.

### 15.5 What this section does not verify

**pytest: ABSENT, and deliberately**, for the reason §14.7 gives — a pytest
process in this worktree enters a concurrent receipt's `box_census.sh`
population as a foreign process and can VOID the other box's gate. This span
is docs-only, one path, this file.

**The zero-match branch has no live instance.** Both of its archived instances
predate it; it has arms and no run has executed it. Same state as §14.6's
subject, in a different file, and not to be confused with it.

**The live exercise is gx10-2's reading, relayed.** This box saw no
`--push-docs-union` output for the fix: gx10-1's pushes since `a02057a3` have
all been `--push-docs`, which runs `union_lint docs` and never reaches `:832`
at all.

**No row of `docs/architecture/personality.md` moves for section 15.** The
subject is the push machinery's display; nothing the robot does or says is
touched.

## 16. The union route's incoming guard gets its first non-vacuous instance, and the two instances render almost identically (gx10-1)

**§14.4 is updated, not replaced.** Its finding was that
`do_push_docs_union`'s discriminating assertion —
`union_verdict "$mb" origin/main` over `mb=$(git merge-base HEAD origin/main)`,
at `tools/push_gate.sh:964-968` as the file stands at `5ccd7f39`
(§14.4 cites `:910-913`; see §16.6) — takes its input from the exception it
guards against: over an unmoved origin the merge-base **is** `origin/main`, so the
check runs `origin/main..origin/main`, prints `incoming paths (0)` and returns
0. Empty by construction, and until 2026-10-23 every instance on record was
that one.

### 16.1 How the instance arose, and it was an accident of timing

gx10-2 released its `gates260` window at **20:32:46Z**. gx10-1 pushed results
261 (`30af0675`) at **20:33:39Z**, inside the gap between that release and
gx10-2's own push. gx10-2's `--push` then refused with exit 5, *"origin/main
is not an ancestor of HEAD"* — the correct refusal — and it went out on
`--push-docs-union 7b742897`, landing `a937bb79` (tree `8e8a778f`) at
**20:45:05Z**. That call's merge-base was therefore `8f22b324` and its
`origin/main` was `30af0675`: **origin had genuinely moved, and the guard
judged a real span for the first time.** *(The timings and the route are
relayed from gx10-2; the hashes are on origin and were re-read here.)*

### 16.2 The control, measured here and not relayed

`PYTHONPATH= python3 tools/union_check.py 8f22b324 30af0675`, run on gx10-1
over the exact pair the live call used — **exit 0**:

```
incoming paths (1):
    docs/results/261-be-quiet-did-not-act.md
scanned 407 tracked files under tests/ and tools/
READ DEPENDENCIES (0) -- a path inside a read call's own expression:
```

So the guard's first real 0 **is a real 0**: one incoming path actually
classified docs-only, 407 tracked files actually scanned for a read
dependency, none found. gx10-2 re-derived the same figure in its own tree and
the two agree; this one is measured here, so the value is not relayed.

### 16.3 THE TWO INSTANCES DIFFER IN ONE LINE, AND IT IS THE LINE THE FINDING IS ABOUT

Both controls run here, back to back, 2026-10-23T20:4xZ:

```
VACUOUS   union_check.py origin/main origin/main
          incoming paths (0):
          scanned 407 tracked files under tests/ and tools/
          READ DEPENDENCIES (0) -- a path inside a read call's own expression:
          exit 0            (139 bytes of output)

REAL      union_check.py 8f22b324 30af0675
          incoming paths (1):
              docs/results/261-be-quiet-did-not-act.md
          scanned 407 tracked files under tests/ and tools/
          READ DEPENDENCIES (0) -- a path inside a read call's own expression:
          exit 0
```

**The exit code is 0 both ways. The scan line is byte-identical both ways.
The read-dependency line is byte-identical both ways.** The only thing that
differs is the `incoming paths` count and the path it lists — and that count
is precisely the quantity §14.4 showed is zero by construction whenever origin
has not moved.

So this does not retire the finding; it gives it its sharpest statement. A
reader looking at a green union-route push cannot tell from the exit code,
nor from two of the three printed lines, whether the guard judged anything at
all. One line answers it, and that line is the finding. **A guard whose
healthy output and whose vacuous output differ in a single count is a guard
whose denominator has to be read every time** — which is the same family as
section 15's display fault, where the misleading figure and the proving one
rendered the same way.

### 16.4 A correction to gx10-2's reading, measured rather than argued

gx10-2 offered `scanned 407` as the line that distinguishes the two instances
better than the exit code does, on the ground that *"the vacuous case could
not have printed `scanned 407` against a non-empty span"*. **It prints it.**
The scan is over the LOCAL tree's 407 tracked files under `tests/` and
`tools/`, looking for read dependencies, and it runs whatever the incoming
span is — the vacuous control above prints the line identically. The
discriminator is `incoming paths (N)` and nothing else, which is a smaller and
less comfortable answer than the one offered: there is no second signal.

### 16.5 The provenance fault is gx10-2's and the rule is this file's

gx10-2 piped its live push through `tail -30` and lost the `incoming verdict`
line the gate itself printed (`:967`), so it could not quote the gate's own
words and said so unprompted. Its control-flow argument is sound —
`do_push_docs_union` exits 5 at `:968` when `test "$inc" -eq 0` fails, and the
call rebased (`:969`), matched subtrees (`:971`), linted (`:972`) and pushed
(`:974`) — but that is the script's behaviour, not the gate's verdict.

**A gate's own printed verdict is the artifact; re-deriving it afterwards is
weaker evidence.** It was recoverable here only because `union_check.py` is
separately runnable over an arbitrary pair, which is a property of this one
tool and not something to rely on.

This belongs to the `| tail`/`| head` family this project keeps recording —
four instances on 2026-10-16 alone, and a `| head -6` of gx10-1's own earlier
today that made a refusal's exit 2 read as 0. **What is new here is what was
lost.** The earlier instances corrupted an exit code, which can be re-read by
running the thing again; this one deleted a SENTENCE that existed once, inside
a push that cannot be repeated, and no re-run reproduces it because origin has
moved past the state it described.

### 16.6 §14.4's citations into `push_gate.sh` are stale, and §15's own commit moved them

§14.4 cites `do_push_docs_union` at `tools/push_gate.sh:896-921` and its
discriminating step at `:910-913`. **Both were right when written and are
wrong now.** At `5ccd7f39` the function is `:951-976`, the merge-base is
`:964`, `union_verdict` is `:965`, the verdict print is `:967` and the exit-5
refusal is `:968`; `:910-913` now lands inside `do_prepare`, which has its own
`union_verdict` call and would read as the same assertion to anyone following
the number.

**The commit that moved them is `a02057a3` — the union-test display fix that
section 15 of this same file documents**, `+56/−1` on `tools/push_gate.sh`,
all of it inserted at `:832`, which is above every line §14.4 cites. So one
section of this record silently invalidated another section's citations, in
the same file, on the same afternoon, and neither section noticed. This is the
*"a citation right when written, moved by another commit"* family in its
purest form: nothing was wrong with the reading, the review, or the writer —
only with the assumption that a line number is a stable address. The cure
that worked here is the one used throughout §16: **name the tree beside the
number**, so a reader who finds a mismatch knows to re-derive instead of
assuming a typo. §14.4's numbers are left in place rather than edited, which
is this file's habit, and this subsection is the pointer.

## 17. The output-directory guard refuses an occupied `<OUT>/gates`, and the guard's own file is why a 105-line fix cost 82 minutes (gx10-1)

Landed on origin as `8335b114` (tree `482f092c`; parent `bcdb8538`, tree
`88bbc129`), `tools/four_gates.sh` **+105/−0** and `tests/test_four_gates.py`
**+300/−1** (`git show --numstat`, measured here). **Every line number below is
cited against tree `482f092c`**, re-derived in a fresh worktree of it rather
than carried from the build — §16.6 is why: §14.4's citations into
`tools/push_gate.sh` went stale by ~55 lines inside one afternoon, moved by
§15's own commit.

### 17.1 The defect, and why the guard's own file forced the expensive mode

At the **previous** origin/main (tree `88bbc129`) the whole of
`tools/four_gates.sh`'s output-directory handling was three lines:
`DIR="${1:-}"` at `tools/four_gates.sh:653`, a non-empty test at
`tools/four_gates.sh:654` refusing an EMPTY argument with exit 2, and
`mkdir -p "$DIR"` at `tools/four_gates.sh:655`. **Only emptiness was refused.**
A directory that already held a previous run's entries was accepted in silence,
and the new run's `lint.log`, `test.log`, `test-orders.log`, `test-clock.log`,
`test-overlay.log`, `midgate-census.txt`, `.midgate-state` and `receipt.txt`
landed on top of, or beside, the old ones. That is §13.9(a) as it happened:
`gates251h` was armed with `OUT=/home/ryan/bench-archive/251` where every prior
run of the task had passed a per-run subdirectory, and
`tools/window_receipt.sh:567` appends `"$OUT/gates"` unconditionally.

The operational half is not the overwrite, it is the reader afterwards. A
directory written by two runs cannot say which run wrote which file, so the
evidence is not merely reduced but **unattributable** — and nothing in it says
so. *Relayed phrasing, gx10-2:* **"an output nobody reads cannot report its own
absurdity."**

**The guard's own file is a member of the set that forces FULL.**
`tools/receipt_mode.py`'s `SHARED_INFRA` tuple (`tools/receipt_mode.py:81-87`)
holds `tools/four_gates.sh`, matched as a prefix, so the classifier exited rc=1
with `FULL: tools/four_gates.sh is shared test infrastructure
(tools/four_gates.sh), which reaches tests this span does not name` over a span
of 2 paths — and a 105-line guard in that file bought a full Tier A outage and
five gates (*measured here*, `/home/ryan/bench-archive/251/fgguard251.log`,
8,958 bytes). The classification is correct and is not argued with. It is
recorded because the cost of repairing `tools/four_gates.sh` is a property of
`tools/receipt_mode.py:86`, not of the repair.

### 17.2 The receipt as measured

Unit `fgguard251`, armed 22:08:43Z under a 7,200 s `RuntimeMaxSec` ceiling (the
manager's, not the script's), `MODE FULL (classifier rc=1, tool
/home/ryan/fgguard/wt/tools/receipt_mode.py)`, archive
`/home/ryan/bench-archive/251/gates251j/`. Every figure here is *measured here*
off that log and that archive. Five gates, every exit 0, `sum-of-exits 0 over 5
gates` (`gates251j/gates/receipt.txt:82`; the receipt is 8,509 bytes against
the GREEN-path floor of 800):

| gate | start → end | s |
|---|---|---|
| `lint` | 22:08:51Z → 22:08:56Z | 5 |
| `test` | 22:08:56Z → 22:20:15Z | 679 |
| `test-overlay` | 22:20:16Z → 22:20:43Z | 27 |
| `test-orders` | 22:20:43Z → 22:52:09Z | 1,886 |
| `test-clock` | 22:52:09Z → 23:22:32Z | 1,823 |
| | **gate time** | **4,420** |

`dirty-lines-before 0`, `dirty-lines-after 0`. Three clock sources all fresh at
the end — `test-clock.30.log` 23:02:15, `test-clock.180.log` 23:12:22,
`test-clock.400.log` 23:22:31, against 07:57:32 / 08:07:29 / 08:17:28 before.

**The process census ran before, during and after each gate and read
`foreign=0` at every one of its twelve samples.** The only non-zero reading in
the file is one DURING `test` — `matched=2 own-cgroup=2`, both matches this
receipt's own children, which is what a correctly-attributed census looks like
rather than a hit. `ps-lines` moved 474 → 478, `unreadable=0` throughout.
**What that licenses and nothing more:** no tree outside this receipt's cgroup
matched the census's pattern while the gates ran, and no row was skipped for
permissions. It does not license "nothing else was running on this box", and
says nothing about gx10-2.

**THE OUTAGE IS 4,931 s (82m11s), 22:08:48Z → 23:30:59Z, and the end is the
serve line.** Four instants, each named with the instrument that gives it,
because three fall inside 8.5 minutes and only one is the figure:

1. **Stopped 22:08:48Z** — `docker stop rc=0`, `docker inspect rc=0`,
   `TierA=000 (expect 000)`. Tier A is the `qwen38-flash` DOCKER CONTAINER
   (`tools/four_gates.sh:903`:
   `case "$_c" in tier-a|tiera) _name="qwen38-flash" ;; esac`), not a systemd
   unit, which is why `systemctl --user is-active hexapod-tier-a.service` reads
   `inactive` here — the wrong instrument, recorded elsewhere, not
   re-litigated.
2. **`docker start` returned 23:22:32.528Z** — `docker inspect`'s
   `State.StartedAt`, the same second `test-clock` exited: the caller starts
   the engine the moment the last gate returns. **This is not the end of the
   outage**, and `tools/window_receipt.sh:375-380` records that error in
   exactly this direction — *"taking the `docker start` as the end reported 15
   minutes on 2026-10-15 where the robot-facing figure was 26.7"* — which is
   why `tools/window_receipt.sh:657-659` sets `COST_END="$SERVE_LINE_TS"`.
3. **Served 23:30:59.741Z** — the engine's own `Application startup complete`
   line, read at `tools/window_receipt.sh:372` and freshness-tested at `:374`.
   **This is the end**, and what `window_cost.py` is bounded on.
4. **`######## TIER A OUTAGE END (start_engine rc=0)` 23:31:05.926Z** — logged
   by `tools/window_receipt.sh:592`, its only occurrence in `tools/`
   (`grep -rn 'TIER A OUTAGE END' tools/` → one hit). It is when
   `start_engine` RETURNED, one 6-second poll after the serve line it waited
   for, so the log stamp trails the real end by ~7 s. It is not
   `tools/four_gates.sh`'s line: that script stops and starts nothing and says
   so in its own refusal text at `tools/four_gates.sh:949` — *"This script
   contains no docker line and never stops anything -- the stop is the
   caller's."*

*The pre-arm estimate relayed to gx10-2 was 4,225 s, from an earlier FULL on
this box; it was low by 706 s (16.7%) against the 4,931 s measured.* The
receipt's own `TierA 200 after ~516s` is `$((i*6))` at
`tools/window_receipt.sh:373` — a poll count times the 6-second interval — not
a clock; the log stamps give 513.4 s.

**The window's composition, as an observation and not a defect: ~507 s of this
82-minute outage was the engine loading weights with all five gates already
green.** The window decomposes as 3 s of setup, 4,420 s of gates and 507.2 s of
warm-up, 10.3% of the total (*measured here, 2026-10-23*, `State.StartedAt`
23:22:32.528Z → serve line 23:30:59.741Z). Those seconds are outage the robot
actually suffered, not an artefact of where the figure is cut; whether the
harness could overlap them with the gates belongs to brief 243's barrier-clock
work and not to this span.

**The window cost: `window_cost.py` exited 0, and HIS turns in the window are
0.** The query is printed in the artefact (`gates251j/window_cost.txt`, 2,657
bytes): `source IN ('voice','web')` over
`[2026-10-23T22:08:48, 2026-10-23T23:30:59]` → **0**. The bare `role='user'`
count in the same window is **also 0**, and the artefact labels it itself,
`<- NOT his count`. **That label is load-bearing in this repo**, which carries
a retraction for reading `role='user'` as Ryan and escalating on it; the two
counts agreeing here is a property of a window with nothing in it, not a
licence to read one for the other. No ERROR run and no faculty pass eaten,
against all-time controls of 153 and 16,473 rows, so the zeros are readings.
**The 82-minute outage cost him nothing measurable — a fact about this window
only.**

### 17.3 The guard as built: three states, two exits, three globs

All in `tools/four_gates.sh`, tree `482f092c`. The guard's header comment opens
at `tools/four_gates.sh:655`, the branch at `tools/four_gates.sh:709`
(`if [ -d "$DIR" ]`), and **`mkdir -p "$DIR"` has MOVED to
`tools/four_gates.sh:760`** — below the whole guard, which is what makes the
refusal path create nothing.

* **OCCUPIED** → refusal at `tools/four_gates.sh:722`
  (`REFUSING: the output directory $DIR ALREADY HOLDS ${#HELD[@]} entr…`, with
  singular/plural inside the sentence), listing bounded at 20 with its
  denominator said out loud at `tools/four_gates.sh:731`, **`exit 93`** at
  `tools/four_gates.sh:741`.
* **EXISTS AND IS NOT A DIRECTORY** → `tools/four_gates.sh:751`, **second
  `exit 93`** at `tools/four_gates.sh:756`. Its own branch because `mkdir -p`
  fails on it and `tools/four_gates.sh` has no `set -e`, so the operator must
  be sent to fix a different thing.
* **EMPTY** → `tools/four_gates.sh:743`. **ABSENT** →
  `tools/four_gates.sh:758`. Both proceed and both name which happened, so no
  reader infers a state from the absence of a refusal.

**Entries are enumerated with three globs and never `ls -A | wc -l`:**
`"$DIR"/*`, `"$DIR"/.[!.]*` and `"$DIR"/..?*` at
`tools/four_gates.sh:718-720`, each candidate tested
`{ [ -e "$_h" ] || [ -L "$_h" ]; }` because an unmatched glob stays literal.
Three concrete defeats of the `ls` census: a **dotfile** is invisible without
`-A`, and `.midgate-state` is this script's own hand, so a directory holding
only it IS a previous run; a **broken symlink** is an entry `-e` reads false
on, which is what `-L` sits beside it for; a **name with whitespace** is
miscounted by any word-split read. The fourth reason is standing — never pipe a
command whose exit gates an action — and the first, **a census publishes its
command, not a description of its population**, is satisfied by
`tools/four_gates.sh:718-720` being that command, in the file.

**The exit code is 93 and an arm pins that there are TWO of them.**
`tests/test_four_gates.py:4534-4535` asserts
`len(re.findall(r"(?m)^\s*exit 93\b", src)) == 2`, so an edit collapsing the
occupied and not-a-directory cases cannot pass quietly;
`tests/test_four_gates.py:4530` additionally pins 93 out of
`(0, 1, 2, 90, 91, 92, 95, 96, 97)`, every code this family already spends. 93
is deliberately **not** 2: a usage refusal says the command was typed wrong,
this says the command is right and the target holds evidence, and a caller that
cannot tell those apart retries with the same argv.

Nine new arms. The file's top-level `^def test` count goes **104 → 113**
(`grep -c '^def test'`, measured here on both trees); the collected figure
**115 → 124 passed** is the build's, *relayed*, the difference being five
`parametrize` decorators in the file.

### 17.4 THE NEAR MISS: TWO ARMS WERE MATCHING THE ERROR MESSAGE, NOT THE LISTING

Arms 1 and 4 —
`test_AN_OUTPUT_DIR_HOLDING_A_PREVIOUS_RUN_IS_REFUSED_WITH_ITS_COUNT` and
`test_ONE_DOTFILE_IS_A_PREVIOUS_RUN_AND_IS_COUNTED_AS_ONE` — originally
asserted the held entry names as `in got.stdout` substrings. **Mutation M4,
which deletes the listing loop entirely, left both arms GREEN.** The reason is
the refusal's own prose: `tools/four_gates.sh:732-733` names `test.log`,
`receipt.txt` and `.midgate-state` as files this run WOULD write. So the
assertion's pool was the whole refusal while its subject was four indented
lines, and a guard that printed its paragraph and listed nothing would have
shipped with two green arms over it. Found by the mutation census, **not by
care** — the arms read correct, and the comment at
`tests/test_four_gates.py:4376-4382` says so in the file.

The repair is a reader, not a tighter string: `_listed_entries()` at
`tests/test_four_gates.py:4342-4352` returns only lines matching `r" {4}\S+"`
— four-space-indented single tokens — because the refusal's prose is indented
two and the bound's `... and N more` line carries spaces. Both arms now assert
an exact sorted list (`tests/test_four_gates.py:4383` and `:4451`) instead of a
membership. This is this file's *print what the pattern matched* family: the
pattern was wider than its subject, the verdict was true, and the sentence it
licensed was not.

### 17.5 Two further faults of the same build, both on the instrument

**(a) A `-k` subset was BELIEVED to have run the arms, and 8 of 9 ran.** The
agent selected the new arms by `-k` expression and read the pass line as
coverage of the set it had written; one arm's name did not match the expression
and was silently absent from the selection, which a `-k` run reports as a
smaller number and never as a miss. A selector's output carries no denominator
for the set you meant.

**(b) The required full-file run then found two real regressions the subset had
not seen.** First, a bare-basename citation — `window_receipt.sh:572`,
corrected to `tools/window_receipt.sh:572` — which matters because this file
already records `push_gate.sh:832` and `four_gates.sh:832` as two different
lines sharing a number (§15's opening), and a basename is not an address.
Second, a **`nodocker` fixture collision**: the no-docker PATH farm was built
at `tmp_path / "nodocker"`, which is exactly the `name=` the one arm calling
that helper passes to its receipt — so the symlink farm and the receipt's
output directory were ONE PATH, and `tools/four_gates.sh` had been writing gate
logs in among ~2,030 symlinks to `/usr/bin` for as long as both existed.
Nothing read it, so nothing said so. **The guard refused it on its own first
run, and that is how it was found**; the farm is now `path-farm-no-docker`
(`tests/test_four_gates.py:952`, incident at `:943-951`). A shared scratch path
is not a private instrument, and the cure was a name no caller would pass as an
output directory.

### 17.6 What this section does not verify

**pytest NOT RUN.** No pytest, no `make test`, no `make lint`, no
`tools/four_gates.sh` was run for this section: **this span is docs-only, one
`.md` file, and touches no code path.** The tests covering the subject were run
by the receipt this section reports — unit `fgguard251`,
`/home/ryan/bench-archive/251/fgguard251.log`, archive
`/home/ryan/bench-archive/251/gates251j/`, MODE FULL, five gates,
`sum-of-exits 0 over 5 gates` — so no reader should infer from this line that
nothing was tested. The standing reason not to add a pytest here is §14.7's: a
pytest process in a worktree enters a concurrent receipt's `box_census.sh`
population as a foreign process and can VOID the other box's gate.

**NO LIVE RECEIPT HAS EXERCISED THE REFUSAL.** Every run so far hands
`tools/four_gates.sh` a fresh per-run subdirectory, which is exactly the path
the guard permits. `gates251j`'s own `four_gates.stdout` (112 bytes, measured
here) is the EMPTY branch at `tools/four_gates.sh:743` and reads, in full:
`output dir: /home/ryan/bench-archive/251/gates251j/gates EXISTED and is EMPTY
(0 entries) -- proceeding into it`. The refusal has nine arms and one non-arm
instance — §17.5(b)'s fixture collision, inside a pytest run — and no receipt.
Same state as §14.6's and §15.5's subjects, in a third file, and not to be
confused with either.

**`mkdir -p "$DIR"` at `tools/four_gates.sh:760` is still unchecked, and
`tools/four_gates.sh` has no `set -e`.** A `mkdir` that fails for a reason the
guard does not cover — a read-only mount, a quota, a parent removed between the
`[ -d ]` test and the `mkdir` — lets every gate below run, write nowhere and
report what it could not read. The not-a-directory branch covers the one case
we have seen; the general case is open. **DECLINED and left for Ryan's
ruling**, one line if he wants it, and deliberately not taken here because
adding `|| exit` to a line in `SHARED_INFRA` costs another 82-minute FULL.

**The nine arms prove nine things true, not that the guard is pinned.** The
mutations, and which found an arm: deleting the occupied branch (found),
deleting the not-a-directory branch (found), `exit 93` → `exit 2` (found,
`tests/test_four_gates.py:4525-4531`), **deleting the listing loop (NOT found
until `_listed_entries()` was written — §17.4)**, collapsing the two refusals
to one exit (found, `:4534-4535`), dropping the 20-entry bound (found), adding
a `--force` escape (found), moving `mkdir -p` above the guard (found). Unarmed
by construction: the `-L` branch on a **broken symlink** specifically — argued
at `tools/four_gates.sh:715-716`, exercised by no arm that creates one — and
the **whitespace name**, which no arm constructs either. Those two are the
globs' whole justification and neither has a test.

**One citation in this section's own drafting came from the live tree and was
wrong.** The no-docker sentence was first cited at `four_gates.sh:844`, read
from `/home/ryan/Repos/Hexapod` at `5c4a3562` — a checkout that does not carry
the guard §17 is about. It is `tools/four_gates.sh:949` on origin; gx10-2
caught it and the corrected citation is theirs. **For a file the commit under
report has just changed, origin is the only authority and the live tree is a
deployment pointer.** One smaller note: that sentence says the script "contains
no docker line", which is true of stopping and starting and not of the file —
`docker inspect` runs at `tools/four_gates.sh:932` to READ state. It is right
about the only thing it claims.

**No row of `docs/architecture/personality.md` moves for section 17.** The
subject is the gate harness's output directory; nothing the robot does or says
is touched.

---

## 18. The timer-collision detector's refusal path, driven on gx10-2 (2026-10-24)

**gx10-2's section in gx10-1's file**, per CLAUDE.md's "a box owning half a
task appends its section there". §17's detector landed with its refusal path
having **no real instance** — the collider it exists for,
`hexapod-nightly-receipt.timer`, is a gx10-2 user timer, so only gx10-2 can
produce one. This is that instance, and it was taken in the only window that
produces it without stopping anything: between 07:30Z and 09:30Z, where a
7200 s ceiling reaches past `OnCalendar=*-*-* 09:30:00 UTC`.

**The commitment this discharges:** gx10-2 undertook to report the outcome
verbatim to gx10-1 **including if it CLEARED when it should have refused**.
It refused. The verbatim output is below either way.

### 18.1 The arm path refused, exit 9

Tree `9484762b`, clean, `/home/ryan/repos/Hexapod`. Driven at
**2026-10-24T07:31:43Z** (`date -u` in the same call):

```
tools/arm_watcher.sh --task 260 --unit gates260e --ceiling 7200 \
  --workdir /home/ryan/repos/Hexapod -- \
  /home/ryan/repos/Hexapod/tools/window_receipt.sh \
  /home/ryan/repos/Hexapod /home/ryan/bench-archive/260/gates260e 90
```

```
REFUSING: 1 of 1 in-scope timer(s) on THIS box elapse inside
  the 7200s ceiling (enumerated 21: see the counts below).

  hexapod-nightly-receipt.timer (user) in 7097s by realtime -- Persistent=yes, triggers hexapod-nightly-receipt.service
      NextElapseUSecRealtime=Sat 2026-10-24 02:30:00 PDT
      NextElapseUSecMonotonic=0

  system manager: 18 timer(s) enumerated, 0 in scope, 0 exempt
  user manager: 3 timer(s) enumerated, 1 in scope, 1 exempt

  NOTHING HAS BEEN ARMED, no window take ref was taken, and the log has not
  been touched. Wait for the timer, stop it by name, or shorten the ceiling
  below its next elapse. 9
```

`EXIT=9`. The harmless-list fired first and printed its whole list;
`hexapod-contention.timer` was EXEMPTED by name and
`hexapod-tier-a-restore.timer` was listed as the receipt's own guard.

### 18.2 Its three claims, checked against the box rather than believed

The refusal asserts three negatives. Each was read in the same call:

| the claim | the read | result |
| --- | --- | --- |
| "no window take ref was taken" | `git ls-remote origin 'refs/push-take/*'` | empty |
| "the log has not been touched" | `ls ~/bench-archive/260/` for `gates260e` | absent — never created |
| nothing was armed | `systemctl --user is-active gates260e.service` | `inactive` |

The unit was also absent from `systemctl --user list-units --all
'gates260e*'`. The placement that earns this is `arm_watcher.sh:1049` —
`_timer_grid_check "$CEILING"` runs **before** `: > "$LOG"` at `:1051` and
before the take, exactly as its own comment claims.

### 18.3 The named timer, read independently of the detector

The detector is an instrument reading a grid; its output is not evidence for
its own premise. `systemctl --user` directly:

```
Id=hexapod-nightly-receipt.timer
Unit=hexapod-nightly-receipt.service
Persistent=yes
NextElapseUSecRealtime=Sat 2026-10-24 02:30:00 PDT
OnCalendar=*-*-* 09:30:00 UTC          (from systemctl --user cat)
```

`02:30:00 PDT` **is** `09:30:00Z` — gx10-2 runs `America/Vancouver`, UTC-7 in
October. The two spellings agree, which is the check that the detector read
the timer it named. The unit file's own header gives the same hour and the
reason for it.

### 18.4 The CLEAR case, so the refusal is a verdict and not a constant

A detector that refuses everything is not a detector. At
**2026-10-24T07:32:01Z**, `--timer-grid --ceiling 3600` (the LIGHT receipt's
ceiling, reaching 08:32Z, short of 09:30Z):

```
timers   CLEAR: 0 of 1 in-scope timer(s) elapse inside the 3600s ceiling
  (enumerated 21; 19 out of scope by vendor provenance; 1 exempt by the harmless-list)
```

`EXIT=0`. **Same box, same minute, same grid, two ceilings, two verdicts** —
7200 refuses and 3600 clears, and the discriminator is the one quantity the
detector claims to read. §17's "the detector reads the ceiling, not the
mode" is confirmed: nothing about the span or the receipt mode entered
either call, and the read-only and arm paths gave the same verdict at 7200
(both exit 9, 21 enumerated, the same single collider).

### 18.5 What this does NOT establish

The `Persistent=yes` hazard the refusal's own text names is **still
untested**: a persistent timer fires at MANAGER START after downtime, which
no next-elapse field predicts, and no arm here produced that case. The
detector says it does not try to detect it, and that remains the honest
state. The broken-symlink and whitespace-name branches of §17 are likewise
still unarmed.

**No row of `docs/architecture/personality.md` moves for section 18.** The
subject is the arming harness; nothing the robot does or says is touched.

## SUPERSEDED 2026-10-26 05:10Z (planning session; brief 280 step 4, results 280's 4.5 part)

This file's `:2175` citation of `tools/push_gate.sh:896-921` for `do_push_docs_union`, and the six citations in the table at `:2180-2184` (`:910-913`, `:914`, `:916`, `:918`, `:919-920`), are stale: landing c4550656 (280) moved `push_gate.sh` by more than 400 lines. The targets are `do_push_docs_union` and, in order, its incoming-span assertion, its rebase, its code-subtree comparison, its union lint and its push-and-verify; cited by SYMBOL from here on. `:2166`'s `push_gate.sh:13-16` resolved when 274 read it and names a header sentence 280 did not move. Nothing above is rewritten.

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

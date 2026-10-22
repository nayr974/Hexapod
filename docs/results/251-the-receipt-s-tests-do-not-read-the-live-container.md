# Results 251: the receipt's tests do not read the live container

Box: **gx10-1** (build and publish). Worker: the `build251` session,
2026-10-22. Brief:
`docs/tasks/251-the-receipt-s-tests-do-not-read-the-live-container.md`.
Originally gx10-2's item, reassigned to gx10-1 by the planning session because
it blocked every LIGHT receipt on this box.

Span: **two paths**, `tests/test_four_gates.py` and `tools/four_gates.sh`.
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

## 8. The receipt: OWED

`gates251` has not been taken. Span FULL by the classifier's own reason, two
paths.

**The engine-down figure comes from gates251's own test gate**, and the
brief's request for a separate hand-run is withdrawn. The planning session's
decision, with its two reasons recorded as its own:

1. **A hand-run inside a receipt's window is a foreign pytest to that
   receipt's census**, and the census is what makes the receipt's bracket
   zeros readings rather than arithmetic. The measurement would have voided
   the receipt it was taken inside — exit 97, a census VOID.
2. **It is unnecessary.** A FULL receipt stops Tier A and then runs the whole
   suite, so the receipt's own `test.log` **is** the engine-down run, with
   better provenance than a hand-run because it sits inside a tracked artefact
   that cannot pollute itself.

The figure is **OWED** until that receipt exists and is not estimated here.

---

## 9. What stays open

1. **The engine-down figure**, from `gates251`'s test gate (§8), and the
   receipt itself.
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

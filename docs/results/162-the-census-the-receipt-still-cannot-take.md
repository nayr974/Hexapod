# Results 162 (remainder): the push gate's venv, and the census the receipt could not take

Box: gx10-1. Brief: `docs/tasks/162-the-census-the-receipt-still-cannot-take.md`,
plus the orchestrating session's own brief for item 5 and the mid-gate control.
Worktree `/dev/shm/hx162`, branch `task-162-remainder`, on `44923c08`
(= `origin/main` at the start of the build). Built 2026-10-14 ~12:05Z to ~12:40Z.
**Left dirty on purpose: the orchestrating session stages, receipts and pushes.**
No four-gate receipt was taken here and none is claimed. What is claimed below is
the targeted run of the three files the change touches, with both uv guards
exported, and **the red driving of every new arm against the pre-fix script**,
which was extracted with `git show HEAD:tools/...` into an out-of-tree repo so the
same arm bodies run against both versions.

**WHOSE DECISIONS THESE ARE.** Every decision in section 5 is this worker's
engineering call unless it names the orchestrating session's brief. Ryan has ruled
nothing in this file. Refinements 1-4 and the two retractions in section 5 came
from the orchestrating session mid-build and are attributed to it, not to Ryan.

---

## 1. Item 5: the docs push that built a venv in the tree it pushed

**The fault, from CLAUDE.md.** `tools/push_gate.sh:156` (`--push-docs-union`) and
`:173` (`--push-docs`) each ran `make lint >/dev/null 2>&1` with neither uv guard,
so a docs push taken from a worktree on gx10-1 built a venv in it on the engine's
NVMe (18:28:42Z, 8 s before the push, the engine serving since 18:23:53Z), printed
`union lint 0` over the write it had just made, and sent the one line that
announces it to `/dev/null`. Found four hours later by an agent reading the
directory's birth time.

**What the two lines are now.** Both call sites are the single function
`union_lint` (`tools/push_gate.sh:156-184`), which:

1. derives the live venv as `$(dirname $(git -C "$REPO" rev-parse
   --git-common-dir))/.venv` -- the MAIN checkout's `.venv` from inside any
   worktree -- and exports `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1` for the
   `make lint` call only;
2. captures the lint's output and PRINTS it, one `  LINT ` line each, with
   `union lint exit N  output-lines N` beneath it;
3. refuses with **exit 10** if any line of that output matches
   `[Cc]reat(e|ed|ing)[^"]*([Vv]irtual|[Vv]env|[Ee]nvironment)`;
4. refuses with **exit 11** if a `.venv` exists under `$REPO` and is not the
   derived live venv -- the detector no rewording can defeat. It prints that
   directory's birth time and size and **removes nothing**: a removal is the
   operator's, decided on facts read in the same call.

**MEASURED, and it corrects a plausible reading of the fix** (gx10-1, uv 0.12.9,
2026-10-14): `UV_NO_SYNC=1` alone does NOT prevent the venv. With `UV_NO_SYNC=1`
set and `UV_PROJECT_ENVIRONMENT` pointed at a path that did not exist, `uv run`
printed `Creating virtual environment at: .venv` and created it; the process
exited 0. The RELOCATION is the guard that prevents the write. The exact string
uv 0.12.9 emits is `Creating virtual environment at: .venv`, on **stderr**, which
is why `2>&1` is part of the capture and not decoration.

## 2. Item 5: what the arms drive, and the pre-fix red

`tests/test_push_gate.py` existed (13 arms). Seven arms were added and one
existing helper was corrected.

| arm | asserts |
| --- | --- |
| `test_THE_LINT_EXPORTS_BOTH_GUARDS_AND_ITS_OUTPUT_IS_KEPT` | the derived live-venv path and `UV_NO_SYNC=1` reach `make`, read back out of the KEPT output, with a line count as the denominator |
| `test_A_VENV_CREATION_LINE_REFUSES_THE_DOCS_PUSH` | exit 10, no `union lint 0`, and origin's tip unmoved |
| `test_A_REWORDED_CREATION_LINE_IS_STILL_CAUGHT` | `Created a new venv in this directory` also refuses |
| `test_THE_UNION_ROUTE_IS_GUARDED_TOO_and_not_only_the_docs_route` | the same refusal on `--push-docs-union`: the fault was recorded at TWO call sites |
| `test_A_SILENT_VENV_IN_THE_WORKTREE_REFUSES_WITH_NO_STRING_AT_ALL` | exit 11 with NO creation string present, and the directory is still there afterwards |
| `test_A_MAIN_CHECKOUTS_OWN_LIVE_VENV_IS_NOT_REFUSED` | the other side: a main checkout's own `.venv` is not refused |
| `test_NO_VENV_IS_LEFT_UNDER_THE_WORKTREE_AFTER_A_DOCS_PUSH` | **(d)**: after a real docs push from a real worktree, `rglob(".venv")` is empty |

**The lint target in these arms is a stand-in for uv keyed on the guard**: it
creates `.venv` and announces it exactly when `UV_PROJECT_ENVIRONMENT` is unset.
So the arms drive the state the fault produced rather than asserting that a string
appears in a script.

**Pre-fix red (7 of 7), driven against `git show HEAD:tools/push_gate.sh`.** The
(d) arm's text:

```
AssertionError: the docs push built a venv in the worktree it pushed from --
the 2026-10-13 fault: [PosixPath('.../wt-docs/.venv')]
```

and the refusal arms failed by LANDING THE PUSH: `assert 0 == 10`, with
`union lint 0` and `ON ORIGIN <sha>` in the captured receipt. Post-fix 25/25 pass.

**A NEAR MISS WORTH THE LINE, because it would have read as "the fault is not
reachable".** On the first pre-fix drive the `.venv` arms PASSED against the
pre-fix script. The cause: `gate()` built the subprocess environment from
`{**os.environ}`, and this worker's shell had `UV_PROJECT_ENVIRONMENT` exported
as CLAUDE.md instructs -- so the stand-in saw a guard the gate had never set. The
helper now strips both names from the inherited environment, and the arms assert
what the SCRIPT exports, never what the caller happened to.

## 3. The mid-gate census: why ten bracket readings were not evidence

`census before "$g"` and `census after "$g"` fire strictly BETWEEN gates, so this
receipt's own pytest is never alive at a census instant: `matched=0` and
`own-cgroup=0` are structurally forced, and `foreign = matched - own` is then
arithmetically forced to 0. A clean box and a totally broken matcher print the
same ten lines -- and this matcher HAS been broken in exactly that invisible way:
`tools/box_census.sh:35-44` records `python -m pytest`, the marker at argv[2], as
having been missed by every census on this box, found by a receipt going wrong.

**What was added** (`tools/four_gates.sh`): `midgate_start` is called inside the
gate loop before `make "$g"` and `midgate_finish "$g" || exit 97` after the
`GATE` line. The sampler is backgrounded, takes up to `MIDGATE_TRIES` readings,
stops at the FIRST reading that sees a candidate, and gives up when the parent
writes `ended` to a state file or at its ceiling. It writes to
`$DIR/midgate-census.txt`, which the parent cats after the gate, so nothing
interleaves with the receipt's own lines. `census` gained a third `when` value,
`during`, whose readings it publishes to the caller and whose verdict it does not
take.

The receipt now carries, for the `test` gate:

```
census during test: foreign=0 matched=2 own-cgroup=2 ps-lines=620 unreadable=0
  MIDGATE-OWN pid=... ppid=... etimes=... argv[0..2]=<python> -m pytest
MIDGATE PASS test: own-cgroup=2 on attempt 1 of 20 after 0s -- ...
```

and every bracket reading gained `unreadable=N`, printed at zero.

## 4. The mid-gate arms, and the pre-fix red

| arm | asserts |
| --- | --- |
| `test_THE_MID_GATE_CENSUS_VOIDS_WHEN_OUR_OWN_PYTEST_IS_NEVER_SEEN` | a census that reports no candidate at any instant exits **97**, writes the reason, reaches no verdict, and runs no gate after it |
| `test_THE_MID_GATE_CENSUS_PASSES_WITH_A_REAL_PYTEST_ALIVE_DURING_THE_GATE` | a stub `make` that spawns `python -m pytest` and blocks until the sampler has written its verdict: exit 0, `own-cgroup >= 1`, every `MIDGATE-OWN` row pytest-shaped |
| `test_THE_LIVE_ps_PATH_MATCHES_A_REAL_python_m_pytest_AND_NOT_ITS_OWN_PIPELINE` | the matcher's LIVE path (`box_census.sh:157`), which `--stdin` cannot reach: a real forged-argv process at the blind-spot shape IS matched, and no matched line is the census's own `ps`, `awk` or script |
| `test_AN_UNREADABLE_CGROUP_MID_GATE_IS_ITS_OWN_BUCKET_AND_DOES_NOT_VOID` | a pid that has already exited reads `unreadable=1`, does NOT void, and the control still passes |
| `test_A_FOREIGN_TREE_ALIVE_DURING_A_GATE_VOIDS_AT_97` | a readable non-matching cgroup, present in both readings, voids at 97 with its row and no argv past [0..2] |
| `test_A_FOREIGN_CANDIDATE_IN_ONE_READING_ONLY_IS_NOT_A_VOID` | the two-reading confirmation: recorded, named as unconfirmed, verdict reached |
| `test_THE_MID_GATE_SAMPLER_BRACKETS_THE_GATE_AND_CANNOT_BE_SWITCHED_OFF` | source pin: the sampler starts between the loop head and the gate, is collected before the `done`, the sampled gate is a LITERAL and a member of the gate list, and the assertion is on `own-cgroup` and never on `matched` |
| `test_THE_REAL_MATCHER_READS_NOTHING_FROM_ITS_ENVIRONMENT` | `box_census.sh` consults no environment variable, which is what makes the `CENSUS_WHEN` test handle safe |

**Pre-fix red (7 of 7 new/changed arms), driven against
`git show HEAD:tools/four_gates.sh` planted in an out-of-tree repo root:**

```
AssertionError: a receipt whose own pytest was never seen mid-gate exited 0, not 97
assert 0 == 97
```

with the pre-fix receipt's own face in the failure text:
`census before lint: foreign=0 matched=0 own-cgroup=0 ps-lines=487`, ten such
rows, `sum-of-exits 0`, and no `census during` line anywhere.

`test_A_CLEAN_CENSUS_LETS_THE_RECEIPT_REACH_ITS_VERDICT` was REPAIRED rather than
left: its premise -- that a census answering nothing at every call lets a receipt
reach its verdict -- is exactly what item 2 refutes. Its planted census now
answers the mid-gate reading with this receipt's own pytest and the brackets with
nothing, so its three bracket denominators are unchanged and the receipt reaches
its verdict only because the control fired.

## 5. Decisions, each with its reason

1. **The venv path is derived through `--git-common-dir`, not spelled.** The two
   boxes do not spell `~/Repos` alike and `check_live.py:25` hardcoded one of
   them and had never run on the other. `--git-common-dir` answers the main
   checkout's `.git` from inside any worktree, which is where the venv belongs
   and where every receipt here is taken from. `test_NO_BOX_PATH_IS_SPELLED...`
   would also have refused a literal.
2. **Two detectors, two exit codes (10 string, 11 filesystem).** A string
   detector is defeated by a rewording, silently; a filesystem fact is not. Two
   codes so a receipt says which fired rather than leaving a reader to guess.
3. **A PRE-EXISTING `.venv` in the tree also refuses (exit 11), not only one this
   lint created.** A push from a tree carrying that artefact is the state the
   fault produced, and the gate is the only operator-visible moment where it is
   noticed; the message distinguishes it and the gate deletes nothing.
   **Consequence the orchestrating session must know: a push from a worktree that
   already holds a `.venv` will now refuse at 11 until that directory is dealt
   with.** None of the four found in section 6 is in a tmpfs worktree.
4. **The assertion is `own-cgroup >= 1` and NOT `matched >= 1`** (the
   orchestrating session's refinement 1, which corrected its own brief). `own` is
   a subset of `matched`, so it implies it; `matched` on its own is satisfiable by
   another session's pytest while ours stays invisible -- a denominator satisfied
   by the wrong population, which is this fault one level in. `matched`,
   `foreign` and `unreadable` are printed as readings and are never second
   assertions.
5. **A readable non-matching cgroup VOIDS mid-gate; an empty cgroup read does
   not** (refinement 2, as retracted and re-ruled by the orchestrating session's
   own last message). The brackets name their residue verbatim at `:296-302` -- "a
   tree that appears AND finishes inside a gate's run is seen by neither bracket"
   -- and this is the first instrument that can see it. The empty read is a
   DIFFERENT population: a candidate that exited between the tool listing it and
   the `tr` reading `/proc/<pid>/cgroup`. It is counted into `unreadable`, printed
   on every reading at zero, and never voids.
6. **No age filter anywhere.** An `etimes` floor was briefed and then retracted,
   and the retraction is right: `etimes` is AGE, not lifetime, so a floor
   discards a competing tree during its first seconds -- the overlap that matters
   most -- and leaves a residue of "the cases we were lucky to see". There is no
   floor in the code and no dead knob where one was considered.
7. **The foreign void is confirmed in two readings, matched on pid AND the cgroup
   STRING.** pids are reused across a 48-minute receipt with pytest forking
   throughout, so one sample cannot tell a competing tree from a recycled pid.
   `MIDGATE_CONFIRM_SLEEP` defaults to 1 s. **Residue, stated: a foreign tree
   alive for under one second is missed.**
8. **The sampled gate is `test`, as a LITERAL.** It is the only gate that reliably
   runs pytest for minutes (`lint` is ruff plus an AST pass and spawns no pytest
   at all). It is not read from the environment: a receipt must not be able to run
   with the control switched off, which is the hole `box_census.sh` sat in for ten
   days. Only the sampler's patience (`MIDGATE_TRIES`, `MIDGATE_SLEEP`,
   `MIDGATE_CONFIRM_SLEEP`) is tunable, both numbers are printed on the receipt,
   and `MIDGATE_TRIES` is floored at 1 so a zero cannot mean "skip".
9. **A backgrounded sampler with a bounded number of attempts, taking the FIRST
   reading that sees a candidate.** A single shot at a fixed delay is a race
   against the gate's start; a loop with no end condition is a hang when a gate
   fails in a second, which is why the parent signals `ended` through a state
   file. The sampler's verdict is read from its own exit status after `wait`,
   never from the presence of a line in its output.
10. **A void exits 97 and not 1.** The script's own documented codes (0 green,
    1 red, 97 census void) and the reason stays: a void says the MEASUREMENT is
    worthless, not that the tree failed. A void after an earlier red gate still
    exits 97, with the red on the receipt's face as `GATE <g> exit N` -- which is
    the pre-gate census's existing behaviour, not a new one.
11. **It stays a READ.** The sampler runs the tracked census, which is `ps` plus
    `awk`; it starts no pytest, imports nothing, and writes only into `$DIR`.
12. **`CENSUS_WHEN` is exported around the tool call for the benefit of a planted
    STUB, and the tracked matcher provably ignores its environment** (asserted
    over `box_census.sh`'s source, which contains no environment read at all). It
    is what makes the churn and confirmation arms deterministic instead of races
    against the sampler. No path through `four_gates.sh` consults it.
13. **The void arm plants a census that answers nothing, and could not be built
    any other way.** In this harness the outer pytest driving `tests/
    test_four_gates.py` is itself an own-cgroup candidate -- same cgroup, really
    alive, at the matcher's own blind-spot shape -- so an arm that merely omits a
    spawn CANNOT read `own-cgroup=0` while the real matcher runs. Putting the
    receipt in a cgroup of its own would need `systemd-run` or a cgroup write,
    which is outside this worker's permissions. So the spawn-omitted arm the
    orchestrating session asked for is **not** what drives the void; the
    no-candidate census is, and the spawned process earns its place in
    `test_THE_LIVE_ps_PATH_...`, where it has no second candidate to hide behind.
    Stated here rather than papered over.
14. **The forged `python -m pytest` is a real process with a real argv and a stub
    module.** `/proc/<pid>/cmdline` is what the matcher reads, so the shape it
    sees is identical to a real run's; the module only sleeps, bounded, so it
    collects nothing, writes no cache into any tree, and dies on its own if a kill
    fails. A stamp file is the denominator: if the real pytest had resolved
    instead, the stamp would be absent and the arm fails loudly. Killed by PID,
    never by pattern.

## 6. The worktree sweep: findings only, nothing removed

28 roots examined (27 registered worktrees plus the two tmpfs checkouts).
**Four stray `.venv` directories, all in `~/Repos` worktrees, none in a tmpfs
one. No process holds any of them, or anything under their worktrees, as cwd or
exe (`readlink` over every `/proc/<pid>/{cwd,exe}`, never a pattern match).**

| path | apparent size | birth (UTC) | cwd/exe holders | branch |
| --- | --- | --- | --- | --- |
| `/home/ryan/Repos/hexapod-greet/.venv` | 250,599,377 B | 2026-10-12 21:30:00.503686950 | none | `task-greeting-bound`, merged into origin/main |
| `/home/ryan/Repos/hexapod-hold/.venv` | 250,599,346 B | 2026-10-13 05:33:26.706588082 | none | `task-speech-hold-self`, merged |
| `/home/ryan/Repos/hexapod-key/.venv` | 250,599,311 B | 2026-10-13 07:54:32.653623325 | none | `task-159-resurrection`, merged |
| `/home/ryan/Repos/hexapod-heal/.venv` | 250,599,346 B | 2026-10-13 16:03:38.479426117 | none | `task-140-camera-heal`, merged |

`/home/ryan/Repos/Hexapod/.venv` (266 M, born 2026-09-06 01:44:10Z, held as cwd
by 6 live processes) is the LIVE venv and is not a finding.

**AND THE SIZE IS NOT WHAT IT LOOKS LIKE, WHICH CHANGES WHAT REMOVING THEM
BUYS.** Counting every link, the four total **1,002,397,380 B**; counting each
inode once, they total **251,690,739 B**. A sample file
(`websockets/.../speedups...so`) has `nlink=10` and the SAME INODE in two
different worktrees, and `~/.cache/uv` is 24 G: uv HARDLINKS from its cache, so
these directories are mostly links to bytes that already exist and will still
exist after they are gone. The fault is real -- four directories, their inodes,
and a write into a worktree while the engine served -- but **freeing ~1 GB is
not what removing them does**, and anyone quoting 4 x 249 MB would be quoting
the apparent size. Filesystem: `/` 916 G, 401 G available.

**The 18:28:42Z directory from CLAUDE.md's record is NOT among these four**; the
nearest birth time is `hexapod-heal` at 2026-10-13 16:03:38Z. Either that
worktree has since been removed or the record's stamp belongs to a tree not in
the current list. Not resolved here.

**Nothing was deleted and nothing is recommended**: a removal is decided on facts
read in the same call as the remove, and that call is the orchestrating
session's.

---

## 6. THE RECEIPT'S OWN SUMMARY HAS NEVER SHOWN A CENSUS LINE (gx10-1, 2026-10-14)

Found while preparing the window that certifies section 5's change, and it is
the same fault one level out: **an instrument whose summary cannot display its
own subject.**

`~/bench-archive/window_receipt.sh:110` summarises the receipt with

```
grep -hE '^GATE |sum-of-exits|^TREE|^HEAD|dirty-lines|^VOID|^  CENSUS-PROC|^  census (before|after) ' "$R"
```

The census clause carries **two leading spaces**. `four_gates.sh`'s `census()`
emits its reading at column zero — `census before lint: foreign=0 matched=0
own-cgroup=0 ps-lines=475` — so **that clause has never matched anything.**
Driven against `~/bench-archive/168-20261014/gates/receipt.txt`: the old
pattern **0** lines, the census lines in that file **10**. Every receipt's
summary block has silently omitted every census reading since the harness was
written, and the per-process `CENSUS-PROC` clause (correctly indented, and
emitted only when `foreign > 0`) is the only census output a reader of the
summary has ever seen — which is to say, none, because `foreign` has always
been structurally zero at a boundary.

**This is why "census `foreign=0` at ten boundaries" reached a handoff.** Those
ten readings were read out of the receipt FILE by hand, not from the summary.
A reader of the summary would have seen no census line at all and could not
have told a census that ran from one that did not — so the claim's provenance
was invisible to everyone but its author, which is exactly the condition under
which a structurally-forced zero travels as evidence.

**Repaired** to `'^census (before|during|after) '`: the indent dropped, and
`during` added, without which section 5's whole point — the one reading that
can show the matcher works — would not have appeared in the summary either.
Backup at `window_receipt.sh.bak-20261014`; `bash -n` clean; the new pattern
driven against the same real receipt reads 10 census lines and 20 in total.

The harness is deliberately outside the repo (a live writer must not live in
the worktree), so only this record is in it. The lesson is the one section 5 is
about, pointed at the reporting layer rather than the sampling layer: **a
summary's pattern is driven against a real log before it is trusted, and a
clause that matches nothing is indistinguishable from a subject that produced
nothing.**

---

## 7. THE OTHER BOX MEASURED ITEM 5 AND IT DID NOT FIRE THERE (gx10-2, relayed)

A scope limit, recorded because it stops the next reader generalising a
one-box fault. Measured by gx10-2 on its own box at 2026-10-14T11:5xZ:
`tools/push_gate.sh`'s two unguarded `make lint >/dev/null 2>&1` sites are
present in the same file there, and **the ~249 MB write never happened**: no
worktrees are registered on gx10-2 and the only `.venv` is the main checkout's,
so the gate always ran where the venv already existed.

So the fault is specific to **taking a docs push from a worktree**, which is
gx10-1's shape and not gx10-2's — every receipt on this box is taken in a
worktree, and that is why the four stray directories were all here. The repair
is still the right one for both boxes (the guard costs nothing where it cannot
fire, and gx10-2 will take worktree receipts the day it has a live unit
importing one of these packages), but the EXPOSURE is one-box and the record
should not read as if both were writing venvs.

## 8. WHAT REMOVING THE FOUR STRAY `.venv` DIRECTORIES ACTUALLY FREED

Three figures were produced for one question and only the third answers it:

| figure | value |
|---|---|
| apparent size, every link counted | **1,002,397,368 B** |
| unique inodes WITHIN the four | ~251,690,739 B |
| inodes whose LAST link is inside the four | **1,446,448 B (1.4 MiB)** |

848 of 4,234 inodes lost their last link; the other 250 MB stays linked from
`~/.cache/uv` (24 G) and from the live venv, because **uv hardlinks from its
cache**. 0.14 % of the apparent figure. `df` read 401 G available before and
after, which IS the confirmation rather than a puzzle.

**The middle figure is the dangerous one**, because it deduplicates within the
set and not against the rest of the filesystem — the same error at a smaller
scale, wearing the look of rigour. The computation that is right needs
`st_nlink`: count the links to each inode that live inside the set being
removed, and free only the inodes where that count reaches `st_nlink`.

So the removal's justification changed under measurement: not disk, but
clearing the fault's artefacts and unblocking those four worktrees, since the
repaired gate refuses a push from a tree carrying one (exit 11). Taken with the
facts read in the SAME call as the `rm` — live count asserted equal to the plan
of 4 BEFORE the first one, holders by `readlink` over every
`/proc/<pid>/{cwd,exe}` rather than a pattern, `git status --porcelain` empty in
all four worktrees, each path named literally and never a glob, post-assert that
the four were gone and the worktrees' HEADs intact.

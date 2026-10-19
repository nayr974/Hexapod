# 235: the script that stops the engine is tracked

gx10-1, 2026-10-19. Serves **`docs/architecture/personality.md` section 14's
rule** (a faculty is never superseded, deregistered or dropped without its row
saying so first — read here as: the tool that takes the robot's engine away is
not allowed to be invisible to the repository). **No audit row moves**, by the
brief's own acceptance: nothing about the robot's behaviour changed, and section
14 describes behaviour. Recording the non-move so a later reader does not read
silence as an oversight.

## 1. Step 0: the wrapper was not merely untracked, it was UNCALLED

*Measured here* 13:51Z, and carried into the brief's own step-0 line. Every
`ARM_WATCHER ARGV` under `~/bench-archive` from the last three days:

| launcher | receipts |
|---|---|
| `four_gates.sh` **directly** | **5** — gates227, 227b, 227c, 225, gates232pub |
| via `window_receipt.sh` | **0** |

Four of the five forwarded `--engine-outage tier-a`, which `four_gates.sh` treats
as a bare **declaration**: it has **0 executable `docker` lines** (every match is
a comment) and its own note says *"This file does not touch the engine; stopping
it is the caller's business."* `arm_watcher.sh` had 0 as well. So four receipts
printed `grid: verdict CLEAR (declared outage: tier-a)` over an engine with
`StartedAt 2026-10-18T21:14:57Z` and `RestartCount 0`.

That is the `box_census.sh` fault — a tool ruled into a procedure with no caller
for ten days — standing on the one file between this box and the **62-hour**
outage of 2026-10-10. Untracked **and** uncalled is worse than either: there was
nothing to review and nothing exercising it.

**Two premises of the brief did not reproduce and were not built on** (both in
its step-0 line): the newest `.bak` is *larger* than the live file because a
caution was **deleted**, and that caution is **obsolete, not lost** — it warned
that the mode classifier's replay trigger "returns an EMPTY SET if
`$W/.venv/bin/python` is absent", and `receipt_mode.py` now honours
`UV_PROJECT_ENVIRONMENT`, then the worktree's `.venv`, then the main checkout's
via `--git-common-dir`, and **raises `Unmeasured` → FULL with the reason named**
when none resolves. Step 1 did not restore it. And the wrapper computes its own
`$MODE` independently of `four_gates.sh`'s, so step 2 drives **both** sides.

## 2. What changed — four paths

`tools/window_receipt.sh` (new, tracked, 563 lines, mode 755),
`tools/arm_watcher.sh`, `tests/test_window_receipt.py` (new, 19 arms),
`tests/test_arm_watcher.py` (+5 arms, 18 → 23).

**A REFUSAL, NOT A FALLBACK, is the design point.** The repo root is derived
(`BASH_SOURCE`, the form `four_gates.sh:154-155` and `arm_watcher.sh:64-65`
already use, so three tools in one tree do not hold three answers). Where that
derivation **cannot** resolve, there is no cwd fallback — there is **exit 91**,
gated on `git -C "$SELF_REPO" rev-parse --is-inside-work-tree` (run bare, `$?`
captured on its own line) **and** the existence of `tools/four_gates.sh`, firing
before anything is armed, stopped or created. The reason is specific rather than
general: outside a checkout `$HERE/..` is `$HOME`, **which is exactly where this
file lived for its whole life**, so a fallback would have done all the work and
been wrong precisely when it mattered. The limit is stated in the file and the
refusal is named as the guard, which is the 2026-10-06 rule about a derivation
stating what it cannot resolve.

The store is **not derivable from a repo root at all** and the file says so:
`~/.local/share/hexapod/hexapod.db` is an XDG path outside every checkout, so
`STORE=${HEXAPOD_STORE:-$HOME/...}`, still passed to `--db` explicitly so the
receipt records which store was read. (`share`, not `state` — the log directory
is the other one, and a query against it finds no file and returns a clean zero.)

## 3. A fault found while porting: two readers agreeing by coincidence

`UV_PROJECT_ENVIRONMENT` was exported about **180 lines below** the wrapper's
classifier call, so **the wrapper asked `receipt_mode.py` with the variable UNSET
while `four_gates.sh` asked with it EXPORTED** — two readers the file's own header
says must not diverge. They **agreed anyway**, because the classifier's first
candidate (the env var) and its third (the main checkout's venv via
`--git-common-dir`) land on the same interpreter on this box. That is the
shared-input rule in its hardest form: the inputs differed and the outputs
matched, so nothing could have shown it except reading the order.

Moved above the call and derived through a helper mirroring the classifier's own
search. An unresolved venv is **left unset and said to be unset**, because absent
makes the replay trigger raise `Unmeasured` → FULL with the reason named, where a
guess answers confidently.

**Three stale citations re-pointed.** Two `receipt_mode.py` references in the
wrapper (`:147-156`, `:158-161`) were right when written and had **moved** onto
`span_paths`' merge-base code, which answers a different question; a third was
approximately right (`:303-306` for a loop at `:302-307`). Re-read and dated in
the comment — the third stale-citation variety, caught only by a re-read.

## 4. The `.bak` retirement, and one decision taken as owner

All five moved to `~/bench-archive/235/`, **shas re-read from the new location
after the move and verified by this session independently of the agent**: `161fcbd2`,
`9a263688`, `82a27924`, `c8ce8d81`, `60a7509d`, plus a new `pre-235-live`
snapshot at `78fc66ad` (the live file's own sha).

**Content preservation** by `comm -23` over sorted uniques — chosen because it is
insensitive to reordering, which is what the export move did — loses **exactly 6
lines**, every one deliberately replaced: the hardcoded
`UV_PROJECT_ENVIRONMENT` export, a usage comment, the hardcoded `--db` path and
the three stale citations. **No comment, no guard and no log line was lost.**

**The live `~/bench-archive/window_receipt.sh` was NOT deleted**, deliberately:
deleting the only existing copy of a 25 KB engine-stopping script while the
tracked copy exists only as an **unpushed** commit referenced from a `/dev/shm`
worktree is the held-work hazard pointing the wrong way. It is now a stray that
**the new guard itself refuses to run** (exit 91, driven). It is retired at the
landing. Durability was checked rather than assumed: the branch ref lives in the
**common** git dir and `cat-file -e` resolves the commit from the main checkout,
so a tmpfs loss costs the checkout and not the commit.

## 5. The test: the PATH guarantee first, because the subject stops the engine

The subject contains `docker stop -t 30 qwen38-flash`. So `PATH` is **REPLACED,
not prepended to**: the stub directory is the only entry, carrying stubs for
`docker`, `systemd-run`, `systemctl` and `curl` and symlinks for the 27 other
programs needed by name — **a name that does not resolve fails the fixture**, so a
stub set with a hole reads as a finding rather than as a pass. `_assert_stubs_first()`
asserts `shutil.which(prog, path=PATH)` is the stub for all four **before any arm
runs**. The one absolute real-binary path in the subject,
`/usr/bin/docker start qwen38-flash`, is an **argv word handed to the stubbed
`systemd-run`** and never executed — and that argv **is** the 62-hour shape's
assertion. The real `docker` was never invoked, not even `inspect`.

Each stub appends one ordered line to one shared `calls.log`, so ordering is two
indices. **Every refusal arm asserts the EFFECT, not the raise**: `docker stop`
absent from the recorded calls, read against a printed denominator.

Arms of note: the arm and the stop **in the same `if`** (asserted as a source
property — arm first, no `fi`/`else`/`elif`/second `if` between); the stop
**refused when the guard did not arm**, driven by an *empty* `list-timers` over a
`systemd-run` that exits 0, which is the exact shape where an exit-trusting guard
stops the engine with nothing to restore it; the unconfirmed finish **leaving the
guard armed**; LIGHT stopping and arming nothing **and not disarming a guard left
by a previous FULL run**; and the mode disagreement driven on **both** sides.

**Must-fail, both directions.** Against the unfixed state: **19 of 19 failed**,
anchored. Against a behavioural variant with one stop and the arm moved *after*
it: 3 failed with `THE ENGINE WAS STOPPED WITH NO GUARD ARMED` and the recorded
calls printed. The variant's sha was checked to differ from the good tree, so the
red is not byte-identical to the good one. **An earlier variant left two stops, so
the arms failed on the closed COUNT rather than the INDEX, and it was re-run as a
single-stop variant so the index assertions themselves were seen to fail** — a
count failing is not the same check, which is the distinction that makes a
must-fail worth anything.

## 6. The `arm_watcher.sh` refusal: the brace to 234's belt

It **refuses (exit 8)** a command that both declares `--engine-outage` and names
`four_gates.sh`, unless it also names `window_receipt.sh`.

**Scanned over the whole command, not `argv[0]`** — the live callers spell it
`bash tools/four_gates.sh`, so a basename test on the program reads `bash` and
**passes the exact shape being refused**. That is the pgrep-matches-itself lesson
pointed the other way. The refusal sits **before `: > "$LOG"` truncates
anything**, so a refused launch leaves no file to misread as a run. The
`--engine-outage=tier-a` form is left to the gates' own unknown-flag refusal
rather than swallowed, because swallowing a usage error invents a clean run.

Driven both ways with two controls: the forbidden launch → rc 8, argv empty, **log
never created**; the wrapper with the same flags → rc 0, armed, program resolved
to the tracked path; the gates with *no* outage declared → allowed, so gx10-2's
documented LIGHT line keeps working; the `=` form → passed through. Against the
unpatched `arm_watcher.sh` (`grep -c '_declares_outage'` = **0**, denominator
printed) the refusal arm failed with the forbidden launch **armed** — the fault in
its own words.

**The two mechanisms are genuinely independent** (gx10-2's framing, which is worth
keeping): 234 verifies a *declared* outage against the container; 235 stops the
*undeclaring caller* existing. Not two readings of one quantity — which is the
distinction that `four_gates.sh`'s printed `sum-of-exits` and its exit status
fail, being one instrument with two spellings.

## 7. Step 3's header line: DEFERRED, then DISCHARGED by 234

`tools/four_gates.sh` was **not touched** — verified by `cmp` against
`git show origin/main:tools/four_gates.sh`, byte-identical, before and after the
rebase. The brief asked for a calling-convention line in its header; gx10-2 was
concurrently in that file for 234, and two boxes editing one file is what the
receipt-hold protocol exists to prevent.

It was recorded as deferred **with three carriers**, because a deferral pointing
at nothing is how 227's and 229's annotations landed nowhere for a day: an arm
that pins the tracked wrapper's existence, name and path; the existing
`test_FOUR_GATES_NAMES_THE_LAUNCHER_IN_ITS_OWN_HEADER` as the arm to fold into;
and the exact word to change (the header's bare `window_receipt.sh` becomes
`tools/window_receipt.sh`). **gx10-2 took it into 234** (its message, 14:1xZ) and
will name it there as 235's deferred item discharged, so a reader of either file
lands on the other.

## 8. What this session verified rather than took

The agent's load-bearing claims, re-derived here (*measured here*, 14:11Z):
`four_gates.sh` byte-identical to origin on the branch (`cmp`); the commit
present in the **common** object database with its ref file there; the live tree
`git status --porcelain` **0 lines** and still at `2156a901`; no `.venv` in the
worktree; the five `.bak` shas re-read from their new location; the commit's own
`--stat` showing **4 files, 1,375 insertions**; the four `.pth` shas unchanged
(`ecf7a632`, `74a52cf0`, `30109e33`, `52d413a5`).

## 8a. The two ANNOUNCE lines of this landing are NOT evidence for 233, and the reason is not the one gx10-1 first gave

The pushes printed (*measured here*):

```
ANNOUNCE  gx10-1  --push       4 path(s)  tree aac6b6e6...  at 14:23:40Z
  base 077f50b6  (merge-base HEAD origin/main; fetched 2026-10-19T14:23:40Z)
ANNOUNCE  gx10-1  --push-docs  1 path(s)  tree 3c037b3c...  at 14:24:07Z
  base 077f50b6  (merge-base HEAD origin/main; fetched 2026-10-19T14:24:07Z)
```

4-for-4 and 1-for-1, each with its base and fetch stamp — and **neither is a
discriminating observation of 233's fix**, because this session **rebased onto
`077f50b6` before receipting**, so HEAD was a descendant of origin/main, the
merge-base *equalled* origin/main, and the old tree-to-tree form would have
printed the same figures. The evidence for 233 remains its four arms, and
specifically the one that asserts the fixture reproduces the defect before it
asserts the fix.

**AND THE STRONGER CLAIM gx10-1 ATTACHED TO THAT IS WRONG.** It told gx10-2 that
a discriminating push is something "the gate's own fetch-and-rebase now prevents
by construction". gx10-2 corrected it and the correction holds, read at origin
rather than taken:

```
718  announce_push --push-docs
719  git fetch --quiet origin || { say "FETCH FAILED"; exit 2; }
720  git pull --rebase --quiet origin main || { say "REBASE FAILED"; exit 3; }
```

**`announce_push` runs BEFORE the route's fetch and rebase**, and 233 gave it its
**own** fetch — so it sees the new tip while HEAD is still un-rebased. Whenever
origin has moved since the pusher last pulled, `merge-base HEAD origin/main` is
*behind* that tip and the two forms disagree. That is exactly this session's
11:51Z shape (11 paths against a span of 2), and it will recur on any docs push
taken without pulling first, **which is most of them**. So the discriminating
observation is not merely reachable — it is the common case.

**Why the direction of the error matters more than the error.** "Both forms agree
today" leaves 233 confirmable later. "The gate prevents the disagreement by
construction" says no observation could ever confirm it — and a fix nobody will
look for evidence of is how a wrong one survives. Results 233 §5 already records
the first real test as OWED, and this section is written so the two files agree
rather than one quietly retiring the other's open item.

## 9. Instrument faults

**This session's, and it is the third of one family today.** The first read of the
branch's span used `git diff --name-only origin/main <branch>` and reported **5
paths including `docs/HANDOFF-PLANNING-SESSION.md`** — a file an agent must never
edit — so this was one step from recording a crossing. Bounded at the merge-base
the span is **4 paths**, and the handoff was **origin moving under the branch**
(the planning session's own push); the branch's copy is byte-identical to the
merge-base. That is the tree-to-tree form, written up by this session as results
225 §8.1 at 11:22Z, fixed in the gate by gx10-2's 233 at 11:50Z, and used by hand
again at 14:11Z.

**gx10-2's reading of that, which earns its place here**: the gate is fixed and
the hand is not, and *the hand is what both of us keep using when we are curious
rather than pushing*. There is no gate for a human reading a span, so the only
defence is the habit of bounding at the merge-base — and a habit is exactly what
this family defeats.

**The agent's five, kept because they are the useful part of its report**, four of
them one family — a pattern wider than its subject, and not one caught by care;
each was caught by an assertion failing out loud **with its matched set printed**:
`arm_guard` is a substring of `disarm_guard` (two sites found, `len(...) == 1`
failed, printing `[376, 445]`); **`docker start qwen38-flash` is a substring of the
armed unit's own argv**, so a reader returned the `systemd-run` line rather than
the real restart and two arms compared the arm against the disarm — the worst of
the five, a reader confidently measuring the wrong event, surviving only because
the indices happened to cancel; `arm_guard` legitimately clears a stale timer
*before* arming, so "the disarm" has two matches with opposite meanings and the
first was taken (fixed with a closed count and its denominator: exactly 2, first
before the arm, last after the start); and a sentence asserted as a contiguous
substring that the subject wraps across two `echo` lines, so a **true** claim
failed. The fifth is the one worth the most: `shadow_lint` was read as "643 files
clean, exit 0" **before the commit**, and its own output says *"from git ls-files
(tracked files only; untracked are never linted)"* — the two new files were
untracked, so it had not looked at either. Caught by reading the instrument's
denominator line instead of its exit code; re-run after the commit: 644 files.

## 9a. FIRST PRODUCTION RUN, and the rider it forced: `GUARD_MIN` 70 -> 90

*Measured here* 2026-10-19, during 237's FULL receipt, which was 235's owed
read. **The guard worked and its ceiling was structurally wrong**, and a stub
could not have shown either.

**It did its job, in order, from its own log**: `GUARD ARMED, fires Mon
2026-10-19 16:25:52 UTC regardless of what happens to this script` at
15:15:52.010Z, then `TIER A OUTAGE START` in the same second, then the stop. The
unit's real `ExecStart` read `argv[]=/usr/bin/docker start qwen38-flash` —
**exactly the argv the stubbed arm asserts**, so stub and production agree, which
is the only thing that makes a stubbed test of an engine-stopping script worth
anything. `docker inspect` either side is in section 9.

**AND THE GUARD FIRED, 46 s after the wrapper's own `docker start`.** Not bad
luck — arithmetic:

| | |
|---|---|
| gates (stop → `four_gates.sh` exit) | **69.2 min** |
| engine serve wait (`docker start` → `/v1/models` 200) | **9.1 min (558 s)** |
| total outage | **78.4 min** |
| `GUARD_MIN` | **70 min**, firing 16:25:52Z |

The wrapper cancels the guard **only on a confirmed-up finish**, and
confirmation polls until the engine *serves* — correct, and it means the guard
fires inside the serve wait whenever the gates exceed **60.9 min**. That run's
gates took 69.2, so at 70 **it was always going to fire**. It ran `docker start`
on an already-running container (a no-op), and the wrapper's own
`guard disarmed (clean finish)` came at 16:34:21.535Z, **8.5 minutes after the
guard had already gone off**. Harmless here — a double start is idempotent and
an engine back early is better for Ryan — but harmless **by luck**: on a slower
receipt it fires mid-gates and restarts the engine under the replay arm the stop
exists for.

**THE RIDER: default 90, and a bad ceiling now REFUSES.** 90 clears the
`arm_watcher` ceiling the header recommends (5,100 s = 85 min) plus the load.
Receipt **gates235r GREEN**, LIGHT, 2 paths, `sum-of-exits 0 over 2 gates`,
9,628 passed / 16 skipped — **+3 against gates237's 9,625, which is exactly the
three new arms**, reconciled per file.

**And the arm written to pin the default found a worse latent defect than the one
it was written for.** `GUARD_MIN="${3:-90}"` defaults only when there is no third
argument **at all**, and the documented invocation always carries grid flags
after it — so omitting the ceiling makes `$3` the first flag, and the guard armed
as:

```
systemd-run --user --on-active=--window-minutesmin --unit=hexapod-tier-a-restore ...
```

which systemd cannot parse. **The window would have run with no usable restore
timer while the log said `GUARD ARMED`** — the 62-hour fault wearing an armed
guard's clothes, and invisible from the log that was written to prevent it. A
non-numeric ceiling now refuses with **exit 92** before anything is armed,
stopped or created, the same fail-closed shape as the repo-root refusal.

**Why no existing arm could see any of this**: all 19 pass `70` **explicitly**,
so each pins the *caller's* ceiling and the default was unreachable — raising it
turned none of them red. A default no test can reach is where a wrong number
waits through a green receipt.

### 9a.1 Three faults of this session's own, in the file and here

1. **The refusal refused correctly and said nothing.** It first used `log`, which
   is defined **35 lines later**; the exit code was right and every message read
   `log: command not found`. Caught only because the arm asserted the **message**
   and not just the status. Now `echo … >&2`, with the reason at the line.
2. **The default assertion passed on the unfixed script.** It first sat as a
   second invocation inside another arm, and `box.calls()` **accumulates**, so
   `next(... startswith "systemd-run")` read the *first* call's arming and never
   the second's. Found by the reverse-apply, not by reading. Now its own arm with
   its own fixture: a test sharing a harness with another invocation is the first
   one answered twice.
3. **`ruff` was run over a `.sh` file** and its 618 parse errors briefly read as
   findings. ruff lints Python; the shell file's check is `bash -n`.

The reverse-apply is what settled 1 and 2: **2 of the 3 new arms fail on
origin's script**, and the third correctly passes because it pins the caller's
explicit ceiling, which the old script already honoured. Restored
byte-identical, 49 green on the fixed tree.

## 10. What stays OWED

1. **The first FULL receipt taken THROUGH the tracked wrapper**, with its
   `docker inspect` before and after, per the brief's acceptance. This landing's
   own receipt is LIGHT by the classifier, so it stops nothing and cannot
   exercise the stop. Until that read exists, the stop and the guard are
   **tested and still unexercised in production** — which is the 224 shape, and
   it is named rather than implied.
2. **The CLAUDE.md `window_receipt.sh:78` citation** is the planning session's to
   re-point. In the tracked file the call site that forwards grid args is
   `tools/window_receipt.sh:419`; if the intent was the read-the-exit-bare
   paragraph, that is `:209`. Both candidates are given because this session did
   not establish which the original meant.
3. 235 does not change what the robot does, so **no audit row moves** and none
   was moved.

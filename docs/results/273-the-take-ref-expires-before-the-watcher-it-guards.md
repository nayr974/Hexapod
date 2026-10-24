# 273: the take ref expires before the watcher it guards

**Two single-edge repairs in `tools/arm_watcher.sh`, two in `tools/quiet_gate.py`,
and one test fix that Ryan's own console override turned red.** Box: gx10-1
(`arm_watcher.sh` is its file). Brief
`docs/tasks/273-the-take-ref-expires-before-the-watcher-it-guards.md`, as amended
three times on 2026-10-24 (08:00Z, 19:22Z, 20:53Z); the amendments win over the
numbered steps and are quoted where they bite. Code landed at **`07642dce`**,
tree **`3f23a778`**, on origin. Receipt `gates273`, **LIGHT**, sum-of-exits 0
over 2 gates.

**Serves `docs/architecture/personality.md` section 14's rule — the record's
gates — and NO AUDIT ROW MOVED.** That is the brief's own instruction ("no row
moves") and it is the right answer rather than an exemption: **273 changed two of
those gates themselves**, the arm that certifies a tree and the quiet gate that
licenses a restart, and section 14's rows describe what the ROBOT does while
these are the instruments that certify it. A faculty's row moves when the faculty
moves; nothing 273 touches is reachable from the robot's behaviour, speech,
perception, expression or console, so there is no row to move and the audit's
`Dated 2026-10-24` line stands untouched. Said as a sentence with content because
a gate that reds on omission is cheaper than the twelve-minute suite behind it.

**TWO OF THE FOUR REPAIRS ARE NOT WHAT THE BRIEF ASKED FOR, and sections 2, 3
and 7 are the three places this file argues against its own brief.** The arm does
**not** call `--restamp-window` (section 2); the re-stamp needed a **carrier**
that nothing in the brief anticipated and without which the fix is a leak
(section 3); and the quiet gate's two log windows **stay two**, against the
amendment's letter, because one `--since` window was measured to return zero
entries on this container (section 7). Each is a refusal with a measurement
behind it, not a convenience.

**PROVENANCE IS MARKED ON EVERY FIGURE**, three words and no blending:
*measured-here* (this writer, this box, 2026-10-24 22:30–22:45Z, the command in
the same call as the sentence), *agent-measured* (the build agent's own run,
artefacts under `/home/ryan/b273/scratch/agent-f/`), *relayed* (handed to this
writer by the orchestrating session, reproduced where reproducible). Eleven
figures I was handed did not survive being read; they are section 12, and the
brief itself carries four of them.

---

## 0. What shipped, in one list

`git show --stat 07642dce`, measured-here:

```
 tests/rules/test_context.py |  21 +-
 tests/test_arm_watcher.py   | 653 +++++++++++++++++++++++++++++++++++++++++++-
 tests/test_quiet_gate.py    | 326 +++++++++++++++++++++-
 tools/arm_watcher.sh        | 500 ++++++++++++++++++++++++++++++++-
 tools/quiet_gate.py         | 327 ++++++++++++++++++----
 5 files changed, 1753 insertions(+), 74 deletions(-)
```

1. **The deadline** (`arm_watcher.sh:1464-1612`). The window take's expiry is
   computed from the UNIT's own start stamp, read as the first statement after
   `systemd-run` returns, with a refusal (`STAMP_RC=10`, `:128`) on an empty or
   unparseable one.
2. **The carrier** (`arm_watcher.sh:1381-1382`, `:1457`, `:1024`, `:1201-1214`).
   The corrected ref name reaches the unit's own already-baked `ExecStopPost=`
   through `$LOG.window` and a new optional `--take-ref-file`.
3. **The stale base** (`arm_watcher.sh:954-1012`, called at `:1373`). The arm
   fetches and refuses (`STALE_TREE_RC=11`, `:129`) unless `origin/main` is an
   ancestor of HEAD.
4. **Clause 2's absent subject** (`quiet_gate.py:884-929`, `read_gate` at
   `:1727-1756`). With no serve line and clause 3 answering 200, clause 2 bounds
   on the container's `StartedAt` instead of returning FAILED over no window at
   all.
5. **The two log windows report their own coverage**
   (`quiet_gate.py:1219-1375`). Per-slice entry counts and stamp ranges, a
   `HOLE <n>s` when the pair does not meet, one conditional wide slice, and a
   `--since IS CONTRADICTED` flag.
6. **Three test call sites get an isolated `state_dir`**
   (`tests/rules/test_context.py`), because without one they read the box's own
   `~/.local/state/hexapod/prompts/` and Ryan's console override turned `main`
   red on this box and green on the other.
7. **25 new test arms**, 22 of them red on the pre-fix file and the other three
   each red under a named mutant, with one **equivalent surviving mutant named
   and left alive** (section 10).

And one thing that did NOT ship: a repair to `window_receipt.sh`'s serve wait,
which section 11 shows IS affected against the brief's own counter-argument, and
which planning has ruled into **274 step 0a, to land before 274 arms**.

---

## 1. Two deadlines where there is one window, and the ref's was the earlier

**The mechanism and the exposure are results 240 section 10. 273 cites it and
does not restate it** — that is the brief's instruction and it is followed: the
two-clock arithmetic, the take→launch latency, the narrowness of the window in
which it bites, and the fact that the proposition was already written in this
file for the DONE edge are all there, measured by whichever box measured them.
What follows is only what 273 added.

### 1.1 The gap is not a constant, and there are now six readings of it

The brief gave three. Two more were in artefacts on this box and the sixth is in
this receipt's own log. All six, with their provenance stated exactly because
each is a different KIND of reading:

| run | box | gap | what the number is | provenance |
| --- | --- | --- | --- | --- |
| `gates271` | gx10-2 | **11.8 s** | `ExecMainStartTimestamp` 07:54:05.8Z against a take at 07:53:54Z | results 240 §10.1, that box's reading |
| `gates272` | gx10-1 | **≤ 9.152 s** | UPPER BOUND: `ARM_WATCHER START ... at=09:34:33Z` against the receipt's own first output at `09:34:42.152Z` | measured-here from `~/bench-archive/272/gates272.log` |
| `gates272b` | gx10-1 | **≤ 2.743 s** | same form: `at=09:48:49Z` against `09:48:51.743Z` | measured-here, `gates272b.log` |
| `gates272c` | gx10-1 | **≤ 2.722 s** | same form: `at=18:28:12Z` against `18:28:14.722Z` | measured-here, `gates272c.log` |
| `probe273agentf` | gx10-1, idle | **< 1 s** | `systemd-run` returned and `ExecMainStartTimestamp` read in the SAME second | agent-measured |
| **`gates273`** | gx10-1 | **2 s** | the arm's own take clock against the manager's own field, both in one log line | measured-here, **this receipt's own artefact** |

**The three `~/bench-archive` figures are upper bounds and not readings of the
launch**, and the arithmetic says why: `ARM_WATCHER START at=` is this script's
`date -u +%FT%TZ`, printed BEFORE the take, and the receipt's first output line
is the unit's own first `log` call, which is after the launch AND after
`window_receipt.sh`'s own startup. Each bound therefore contains work that is
not take→launch. They are kept because an upper bound that MOVES from 9.152 s to
2.722 s across three arms of the same script on the same box is itself the
finding: **the quantity moves by an order of magnitude with load, which is
exactly the quantity no constant may stand in for.**

### 1.2 THE DEFECT IS INSTANCED IN THIS RECEIPT'S OWN NUMBERS

`gates273`'s own log line, measured-here from
`~/bench-archive/273/gates273.log`:

```
ARM_WATCHER WINDOW ref=refs/push-take/receipt-gx10-1-1792884631 ref_expiry=1792884631
  unit_deadline=1792884511 unit_start=1792879411 field=ExecMainStartTimestamp
  ceiling=5100 margin=120
```

and one line above it:

```
WINDOW RELEASED  refs/push-take/receipt-gx10-1-1792884509
```

Four numbers, and the whole defect and its cure are in them (`date -u -d @N`,
measured-here):

| quantity | epoch | ISO | derivation |
| --- | --- | --- | --- |
| the arm's take clock | 1792879409 | 22:03:29Z | `1792884509 − 5100`, the released ref's own name |
| the UNIT's own start | 1792879411 | 22:03:31Z | `ExecMainStartTimestamp`, from the manager |
| the PRE-273 ref's expiry | 1792884509 | 23:28:29Z | take clock + ceiling |
| the UNIT's deadline | 1792884511 | 23:28:31Z | unit start + ceiling |
| the 273 ref's expiry | 1792884631 | 23:30:31Z | unit deadline + 120 s margin |

**The ref this receipt would have been given by the pre-fix file expired 2 s
before the unit it guards.** Both source numbers are whole seconds — `date -u
+%s` truncates and the stamp is read to whole seconds through `date -d` — so the
true gap is in (1 s, 3 s) and the direction is not in doubt. It is the smallest
of the six readings and the one with the best provenance, because it is the only
one taken from the manager's own field on this box.

`docs/CURRENT.md:192` quotes `gates273`'s due time as **23:28:31Z** — the UNIT
DEADLINE, not the ref's 23:30:31Z. That is step 3's convention working on its
first use (section 13 has the other box's).

### 1.3 Three fields, one read, and a refusal rather than a default

`_unit_start_reading()` (`arm_watcher.sh:864-895`) returns
`ExecMainStartTimestamp`, `InactiveExitTimestamp` and `LoadState`
**tab-separated**, because a systemd stamp contains spaces (`Sat 2026-10-24
18:30:09 UTC`) and a space-separated triple could not be split back.
`ActiveEnterTimestamp` is never read: it is EMPTY on the `Type=oneshot` unit-file
shape and populated on the transient this file arms, which is the bad direction
— a repair tested only against the shape it arms would read it correctly every
time and be silently wrong on the other shape in the same repo (results 240
§10.5 has the four readings).

Two things make the empty case an ASSERTION and not a fallback, and both were
measured rather than reasoned:

- **`systemctl show` exits 0 over a unit that does not exist.** Agent-measured
  on this box: `systemctl --user show -p ExecMainStartTimestamp
  no-such-unit-273.service` printed an empty field, `LoadState=not-found`, and
  **exit 0**. The exit status is not the instrument; the emptiness is.
- **`n/a` is folded to empty** before the refusal (`:890-891`), so an older
  systemd's spelling of "unset" reaches the EMPTY refusal rather than `date -d`'s
  PARSE refusal. They are different causes and they get different messages
  (`STAMP_RC=10` either way, `:1498` and `:1528`).

The refusal names **three** causes, not the brief's two: empty by unit shape,
absent by collection, and never started. And it is the one refusal in the file
that cannot promise "NOTHING HAS BEEN ARMED" — the unit is already running when
it fires — so it says so in those words and prints the ref that STANDS, with the
expiry it stands to.

### 1.4 The fallback is the shorter-hold direction, and that was measured too

`InactiveExitTimestamp` can be EARLIER than `ExecMainStartTimestamp`:
agent-measured on `brain.service` at 20:45Z, `ExecMainStartTimestamp=18:30:09
UTC` against `InactiveExitTimestamp=18:21:17 UTC` — **8 m 52 s apart**, because
the first is the current main process and the second is when the unit left
inactive. Earlier means a shorter hold, so it is a fallback and never a
preference. On the shape this file arms the question does not arise, and that is
a reading of THIS shape rather than an inference from the other: the
`probe273agentf` transient read `Type=simple`, `Restart=no`, and **all three
stamps populated and EQUAL** (`Sat 2026-10-24 21:07:41 UTC`, epoch 1792876061).
A transient starts once.

### 1.5 THE READ IS BEFORE ANY WAIT, and the one reason is garbage collection

`UNIT_START_READING` is taken at `:1474-1477`, between `systemd-run` returning
and the first `say` line, because a `--collect` unit reads
`LoadState=not-found` once it has exited — agent-measured on
`probe273agentf` after `systemctl --user stop`. The stamp is readable only while
the unit lives, on every shape. Twenty seconds later, past the first-line wait
at `:1614`, a short command's unit may already be gone.

**And that case is read POSITIVELY rather than defaulted** (`:1489-1496`): an
empty stamp with an `ARM_WATCHER DONE` or `LOST MEASUREMENT` line already in the
log is not a refusal, because the unit's own `ExecStopPost` has already run and
released the ref — there is provably nothing against the tree and nothing left to
hold. An empty stamp with no terminal line is the refusal. Two different
readings, a branch and not a fallback, and the arm `test_273_A_UNIT_THAT_
FINISHED_BEFORE_THE_READ_IS_NOT_A_REFUSAL` pins it.

---

## 2. IT IS NOT A `--restamp-window` CALL, and that verb would have unlocked the push

**The brief's step 1 says "the take ref is then stamped (or re-stamped)" and
points at `--restamp-window`'s single existing call site. Using that verb at the
arm would have been a hole in the mechanism 240 exists to provide, and the build
found it by reading the verb instead of its name.**

`push_gate.sh:626` builds `--restamp-window`'s output with
`window_done_take_name` (`:562-564`), i.e.
`refs/push-take/receipt-done-<box>-<expiry>`. All four line citations re-read in
the worktree at 22:3xZ, measured-here. That `receipt-done-` infix is not a
spelling. `assert_no_take()` (`:717`) reads it as a claim, and
**`push_gate.sh:754-759`** is the arm that acts on it:

```sh
      "$mine_done"*)
        case "$route" in
          --push|--push-docs-union)
            say "  crossing my own green receipt's window $ref -- it is held for THIS push"
            WINDOW_TO_RELEASE="$ref"
            continue ;;
        esac ;;
```

`mine_done` is `"$TAKE_PREFIX/$RECEIPT_DONE_INFIX-$BOX-"` (`:741`). So a
`receipt-done-gx10-1-*` ref means *"this box's own receipt came back GREEN and
origin is held FOR this box's push"*, and `--push` and `--push-docs-union`
**cross it and release it**. At the ARM — before a single gate has run — that
would have marked an unrun receipt as a green one and unlocked the very push the
window exists to refuse. It is the inverse of the defect: the pre-fix bug let a
PEER see origin free for 2 s; `--restamp-window` at the arm would let THIS BOX
push through its own open window for the receipt's whole lifetime.

So the arm corrects its ref with its own verbs: `--take-window` at the corrected
expiry (`arm_watcher.sh:1558`), then `--release-window` on the short one
(`:1575`). **Create first, delete second** — 240 §8.4's discipline, and between
the two calls origin is held TWICE with no instant at which it is held by
neither. The captured output is validated by SHAPE and not by exit code
(`:1562-1565`), because a failed `--take-window` prints prose on stdout and
returns 15, so the capture would hold a sentence where a ref belongs.

**Neither edge replaces the other, which is the brief's step 1 question
answered.** `--restamp-window`'s one call site is inside `--end` behind
`verdict = DONE` and `green=yes`: it converts a finished green receipt's window
into the push take that the finishing box will cross. The arm edge converts a
clock read into the unit's own deadline before any work has run. The first needs
the `receipt-done-` infix to mean what it means; the second must not have it.
They are the same ARITHMETIC at two edges and two different CLAIMS about the
ref, and conflating them is how a correct re-stamp becomes an unlocked push.

---

## 3. THE CARRIER, or the fix is a leak — and it proved itself in this receipt

**Nothing in the brief anticipated this and the fix is wrong without it.**

`ExecStopPost=` is baked into the unit at `systemd-run` time
(`arm_watcher.sh:1457`), carrying the ref name the arm took **before the unit
existed**. 273 then renames that ref a few lines later. Without a carrier the
`--end` process would `--release-window` a name that is no longer at origin, and
**the corrected ref would be released by nobody and would hold origin to its
full expiry after every ordinary DONE** — a receipt finishing at 22:16Z would
hold origin until 23:30:31Z for nothing. That is the
narrowing-whose-complement-went-unwritten shape exactly: the guard is added at
one edge, the other arm is never written, and both the diff and the tests look
correct.

The carrier is `$LOG.window` (`:1381`), read back through a new **optional**
`--take-ref-file` (`:1024`, consumed `:1201-1214`). Four properties, each with a
reason that is not style:

1. **A FILE AND NOT A LINE IN THE LOG.** The unit's own stdout appends to
   `$LOG`, so a sentinel line there is a sentinel the SUBJECT can write — the
   forged-sentinel shape that once made a killed, verdict-less receipt answer 1
   to the grep that reads its verdict. Only the arm writes `$LOG.window`.
2. **IT IS VALIDATED, NOT BELIEVED.** `case "$carried" in
   refs/push-take/receipt-*)` (`:1204`); anything else is logged by name and the
   handed argument stands.
3. **ABSENT IS UNAMBIGUOUS AND IS NOT AN ERROR.** No file means no correction
   happened, which is exactly pre-273 behaviour — and the flag is optional so a
   unit armed by the PREVIOUS version of this file, which calls the new one with
   the old argv, is not an error either.
4. **IT IS REMOVED WHERE THE LOG IS TRUNCATED** (`:1382`, `rm -f --
   "$WINDOW_REF_FILE"` immediately after `: > "$LOG"`). A unit name is reusable;
   a leftover carrier from last night would be read by tonight's `--end` and
   would release a ref that expired hours ago while tonight's went on holding
   origin. Truncating the two records together is what stops them disagreeing
   about which run they describe.

**EVERY FAILURE PATH HOLDS ORIGIN LONGER, NEVER SHORTER**, and the paths are
enumerated rather than asserted: a failed `--take-window` leaves the short ref
standing and says the deadline is the number to announce (`:1584-1588`); a
successful take whose carrier cannot be written leaves BOTH refs at origin and
says so in the words "Two refs hold origin, which is stricter than one: nothing
is unheld" (`:1577-1582`); an unreadable trailing segment on the old name is
treated as `0` so the corrected expiry wins (`:1552-1555`); and a corrected
expiry that is not greater than the old one leaves the hold where the arm put it
(`:1590-1596`), which is 240 (c)'s never-shortened rule at this edge.

### 3.1 It proved itself in this receipt, in two artefacts

Measured-here. `~/bench-archive/273/gates273.log.window` is **41 bytes**:

```
$ wc -c ~/bench-archive/273/gates273.log.window
41
$ cat ~/bench-archive/273/gates273.log.window
refs/push-take/receipt-gx10-1-1792884631
```

and the log's last three lines carry the handover and its consequence:

```
ARM_WATCHER DONE unit=gates273 result=success exit=exited status=0 at=2026-10-24T22:16:37Z
ARM_WATCHER WINDOW carrier=refs/push-take/receipt-gx10-1-1792884631 (273: the arm
  re-stamped the window onto the deadline of the unit itself; the ExecStopPost was
  baked with refs/push-take/receipt-gx10-1-1792884509)
WINDOW HELD TO ITS CEILING  refs/push-take/receipt-done-gx10-1-1792884631  (green
  receipt; the ceiling 2026-10-24T23:30:31Z already outlasts done plus 900s at
  2026-10-24T22:31:37Z, so the hold is LEFT where the arm put it and is NOT shortened)
```

**The done ref carries 1792884631 — the RE-STAMPED expiry, not the arm's
original 1792884509.** That is the carrier working end to end: the `--end`
process was handed the old name on its argv, read the new one out of the file,
released nothing stale, and produced a done ref named for the unit's own
deadline plus the margin. Results 240 §10.7's finding — that the gap PROPAGATES
through the re-stamp into the hold that covers the push — is closed by the same
one arm-edge fix, and this log line is the evidence it predicted.

---

## 4. The margin is 120 s and its content is the STOP PHASE

**The brief named the restamp's latency. That is the smaller half, and a margin
sized for it alone would have left a 90-second hole exactly where the defect
lives.**

At `start + RuntimeMaxSec` systemd SIGTERMs the main process and then waits
`TimeoutStopSec` before SIGKILL. **Agent-measured on a transient of the arm's own
shape** rather than inherited from the manager's default (`probe273agentf`,
gx10-1, 2026-10-24T21:07:41Z, `systemd-run --user --collect
--property=RuntimeMaxSec=30 /bin/sleep 6`): `TimeoutStopUSec=1min 30s` on the
unit, beside `DefaultTimeoutStopUSec=1min 30s` on the user manager, systemd 255
(255.4-1ubuntu8.17). Then `ExecStopPost=` runs `--end`, which is what releases
the ref.

So a ref expiring exactly AT the unit's deadline is **still early, by up to 90 s
plus the release's own run** — and those 90 s are precisely the state the hold
exists for: a SIGTERMed pytest still live against the tree, with the ref gone
and a peer reading origin free.

`WINDOW_DEADLINE_MARGIN_S=120` (`:822`) is **90 measured + 30 slack**, and the
slack's content is enumerated at the constant: the seconds between the stamp
read and the new ref existing at origin (one `systemctl show`, one `git push` of
a ref), any skew between this script's `date -u +%s` and the manager's stamp, and
the whole-second truncation of the stamp read, which can make the computed
deadline up to 1 s early.

**It is deliberately NOT read from the unit's own `TimeoutStopUSec`.** That would
be a second field whose empty reading needs its own refusal, and a margin that is
sometimes measured and sometimes defaulted is two margins. The choice is
recorded as a choice and its cost is named in the direction it errs: origin held
two minutes past a wedged receipt's ceiling, which is the direction every failure
path in this block takes.

**And it is why the ref's expiry and the unit's deadline are NOT the same
instant, which the brief's step 3 asked for.** They agree in the sense that
matters — both descend from the one start stamp, and the ref can no longer
precede the unit — and the announcement prints BOTH with an arrow at the one to
quote (`:1604-1608`):

```
window   refs/push-take/receipt-testbox-1792883104
         ref expires   2026-10-24T23:05:04Z  (the name's own trailing segment)
         unit deadline 2026-10-24T23:03:04Z  <-- QUOTE THIS as the due time
                       = ExecMainStartTimestamp 2026-10-24T21:38:04Z + ceiling 5100s
                         (+ a 120s margin on the ref for the stop phase; LoadState=loaded)
```

(agent-measured, `DRY_RUN` drive against a stubbed launch, `drive_argv.out`; the
stub delays the unit 9 s past the take, which is why the two refs differ by 129.)

---

## 5. REPAIR 2: the stale base, and it refused its own author on its first use

**Brief amendment 19:22Z, ruled into 273's scope. A receipt certifies a tree and
nothing in `arm_watcher.sh` checked it was the tree that can be pushed.**

### 5.1 The claim, re-derived here, and the half of it that is withdrawn

Measured-here in the worktree at 22:35Z, every command and its result in one
call:

```
$ git log -1 --format='%h %cI %s' f7e96aea
f7e96aea 2026-10-24T09:34:25+00:00 272 steps 1-3: the console says the camera is out,
  and the way back is a tool
$ git log -1 --format='%h %cI %s' 1f54f5d1
1f54f5d1 2026-10-24T02:32:29-07:00 published e019089b (271 live: ...)
$ git merge-base --is-ancestor 1f54f5d1 f7e96aea ; echo $?
1
$ git rev-list --count f7e96aea..1f54f5d1
4
$ git log --oneline --since '2026-10-24T09:34:33Z' --until '2026-10-24T09:46:57Z' origin/main
   (empty)
```

`gates272` was armed at **09:34:33Z** on `f7e96aea`, committed 09:34:25Z — eight
seconds earlier, already **four commits behind**. The newest of those four,
`1f54f5d1`, carries `2026-10-24T02:32:29-07:00`, which is gx10-2's own zone
(`America/Vancouver`) and **09:32:29Z** in UTC — **2 m 04 s before the arm**. And
nothing landed during the receipt: the span 09:34:33Z→09:46:57Z is empty.

**So the earlier claim that origin moved under the receipt is withdrawn by its
author.** The tree was behind BEFORE the arm; the fault was a fetch that was not
done. The cure is the same check either way, and the sentence is not — which is
why it is written out rather than quietly replaced. The 12 minutes
`gates272` cost were spent before anyone read the ancestry.

### 5.2 The check, and the two refusals that are not the obvious one

`_assert_tree_is_current()` (`arm_watcher.sh:954-1012`), called at `:1373`:
after the timer grid (local and free; a busy box should refuse without a network
round trip) and **before** the truncation and the take (a refused arm must not
leave a ref on origin and must not have destroyed last night's log to say no).

The ordinary refusal prints both hashes and `behind N commit(s)`, because
"behind" without a number is a sentence a reader cannot act on. Three further
paths each refuse rather than pass:

- **A FETCH THAT CANNOT RUN IS A REFUSAL.** An unmeasured ancestry reads exactly
  like a current tree. The cost is named rather than hidden — with origin
  unreachable this refuses every arm on the box, and there is deliberately no
  operator flag, because a receipt whose push cannot reach origin is a receipt
  that cannot land. **Precedent in this repo, re-read measured-here:**
  `tools/nightly_receipt.sh:73` is `"$GIT" -C "$REPO" fetch --quiet origin || {
  say "NIGHTLY ABORT: fetch failed"; exit 3; }`.
- **An unreadable HEAD** is a refusal: there is no tree to certify.
- **`origin/main` not resolving even after a fetch** is a refusal: the ancestry
  question has no answer on that box.

**WHICH TREE IT IS ABOUT, SAID OUT LOUD AND THEN MEASURED.** The check is about
`$REPO` — the tree this script lives in — and NOT `--workdir`, which is where the
unit runs. They are the same commit in every arm on record, and the comment
(`:940-952`) says so with a census rather than an assumption: agent-measured over
`~/bench-archive/*/*.log`, **24 arms, 19 with a worktree as `workdir`**, and both
documented launch lines (`four_gates.sh:40`, `window_receipt.sh:24`) pass no
`--workdir`. An arm that pointed `--workdir` elsewhere is the case this check
would answer about the wrong tree, and the hazard is written down rather than
denied.

### 5.3 IT REFUSED ITS OWN AUTHOR ON ITS FIRST USE

Relayed by the orchestrating session, which armed `gates273`: **the first arm
printed `behind 6 commit(s)`, exited 11, armed nothing, took no ref and did not
touch the log.** After a rebase the second arm printed

```
tree     CURRENT: origin/main <sha> is an ancestor of HEAD <sha> (fetched in this
         call; 0 behind)
```

**This figure is relayed and NOT reproducible from any artefact**, and the reason
is the design: both lines go to the arm's STDOUT, which on a real arm is the
operator's terminal, and the refusal by construction leaves `$LOG` untouched. The
`tree CURRENT:` line's exact shape IS reproducible — it is in
`drive_argv.out` from the build agent's stubbed drive, printing `origin/main
f63362f5 is an ancestor of HEAD f63362f5 (fetched in this call; 0 behind)` — but
the `behind 6` refusal exists only in the session that saw it. A refusal that
leaves no artefact is correct behaviour and a gap in the record at once, and
naming the second is the honest way to keep the first.

**Two instances, not one.** gx10-2 reached the same gap an hour after `gates272`
and escaped only by fetching by hand (relayed, that box's reading). One check at
the second of two edges is the same single-edge shape as the deadline, in the
same file, found the same day — and `push_gate.sh:1137` and `:1167`, both re-read
measured-here and both exact, are where the repo already makes this exact check:

```
1137:  git merge-base --is-ancestor origin/main HEAD || {
1167:  git merge-base --is-ancestor origin/main HEAD || { say "REFUSING: origin moved again"; exit 5; }
```

---

## 6. REPAIRS 3 and 4: clause 2's subject can be ABSENT

**Brief amendment 20:53Z. After the 18:21Z power-cut boot the engine container
came back serving with no readable `Application startup complete` line after its
`StartedAt`, and clause 2 bounded its ERROR window on nothing.**

### 6.1 What pre-fix clause 2 actually did — and it is not what the brief says

Pre-fix `clause2` is `quiet_gate.py:851-862` at blob `07642dce^`, read
measured-here:

```python
def clause2(db, serve, source, note="") -> dict[str, Any]:
    if serve is None:
        return {
            "name": "no engine-side ERROR run since the engine last began serving",
            "verdict": FAILED,
            "reason": f"could not establish the engine's serve line ({note or source})",
            ...
            "sql_params": None,
        }
```

**The SQL never runs. `sql_params` is `None`. The clause counts NOTHING.** The
brief's amendment says it "counts 219 of 16,631 runs since 2026-09-06 and
fails"; it fails, and that is the whole of it. Section 12 item 1 has the
provenance of the 219 and why the denominator in that sentence moves.

### 6.2 The repair: a bound, and a second field because they are two claims

Landed `clause2` is `:884-929`. The condition is a conjunction of three terms
(`:888`):

```python
if serve is None and started is not None and tier_a_answering:
    bound = started
    bound_is = "StartedAt (serve line ABSENT)"
```

`tier_a_answering` is `c3["verdict"] == OPEN` — clause 3's own probe, not a
second read of the same port — and with it false the clause is still FAILED, which
the arm `test_273_an_absent_serve_line_is_still_FAILED_when_tier_a_is_not_answering`
pins. The engine answering 200 is what makes a run older than the container
unable to be evidence about it; without that, an absent serve line is just an
absent serve line.

**`serve_line` and `serve_bound` are two fields on purpose** (`:921-927`):
`serve_line: None` beside `serve_bound: <StartedAt>` is the state 273 repairs,
and a reader must not have to infer which number the SQL ran with.

### 6.3 Two orderings changed, and each is a rule from this repo applied

- **Clause 3 is probed before the store is opened** (`read_gate`, `:1736`,
  lifted out of the `try`). Clause 2 needs to know whether the engine answers
  before it may bound on `StartedAt`. The printed clause order is unchanged and
  the store is held open for a shorter time, not longer.
- **The bound self-test runs on the bound ACTUALLY USED and names which**
  (`:1751-1757`). A self-test labelled "the serve bound" over a `StartedAt`
  bound would be a true PASS about a subject nobody asked about — a tool's
  verdict is about its own subject. Live on this box, agent-measured:

```
bound test clause 1 window bound: PASS (below=0 equal=1 above=1; column typeof=text
  len=24 bound len=24; max(ts)=2026-10-24T21:23:54.899Z)
bound test clause 2 bound (StartedAt (serve line ABSENT)): PASS (below=0 equal=1
  above=1; column typeof=text len=24 bound len=24; max(ts)=2026-10-24T21:23:54.899Z)
```

### 6.4 Live on the final file, clause 2 flips FAILED → OPEN on this box

Agent-measured, `quiet_gate_live.out`, 2026-10-24T21:38:01.500Z:

```
CLAUSE 2  OPEN    no engine-side ERROR run since the engine last began serving
            serve line: ABSENT (bounded on StartedAt)  [docker logs qwen38-flash]
            bound       2026-10-24T18:21:18.137Z  (StartedAt (serve line ABSENT);
              clause 3 answered 200, so the engine IS serving and a run older than
              the container cannot be evidence about it)
            engine-side ERROR runs since serve: 0  (ERROR rows since serve 1 of 219 all-time)
            breakdown (class names and counts, never the text): {'not engine-side AmbientHeld': 1}
```

The gate's overall verdict in that run is SHUT, on clause 4, and clause 4 is SHUT
because the drive handed it `--stt-url http://127.0.0.1:1` and `--tts-url
http://127.0.0.1:1` — which the reading labels `(OPERATOR OVERRIDE)` and says
"given on the command line; NOT read from the brain's env". **That is a driven
clause, not a fault**, and it is said here because a reader meeting
`GATE SHUT (exit 1)` in that artefact would otherwise read it as a finding about
the speech services.

---

## 7. REPAIR 4 IS DELIBERATELY NOT THE SINGLE WINDOW THE BRIEF SPECIFIED

**The amendment's letter was: "`find_serve_line` reads `--since StartedAt` to
NOW, not two windows that may not meet". Doing that would have replaced the only
slice on this container that returns anything, and repair 1 would have HIDDEN
it.** The measurement is the argument.

### 7.1 `docker logs --since` returns ZERO entries on this container

Agent-measured, `measurements.out`:

```
[docker logs --since <X> qwen38-flash]  ZERO entries, rc 0, both streams empty
  driven for X in: 2026-10-24T18:21:18.137Z, ...18:21:18Z, ...18:21:18.137353984Z,
                   ...18:21:18, 3h, 1h
```

**Six forms, three spellings of `StartedAt` and two relative windows, every one
returning rc 0 with both streams empty.** Against the same container at the same
minute:

| read | oldest stamp reached | note |
| --- | --- | --- |
| `--tail 4000` | 19:34:50Z (929,681 B) | later drives 19:35:52Z, 19:40:08Z as the log grows |
| `--tail 6000` | 19:01:52Z | |
| `--tail 8000` | **18:38:40Z** | the closest any read gets to the 18:21:18Z boot |
| `--tail 10000` | **09:19:23Z** | **JUMPS BACK**: the reader crosses into the pre-crash file |
| `--tail 12000` | 07:37:53Z | |
| `--tail 16000` | 06:04:41Z | |
| `--tail 64000` | 22 Oct 20:55Z .. **24 Oct 10:00:33Z only** | 55,062 stdout + 503 stderr; pre-crash entries alone |

So on this container the `--tail` family is the only read that returns anything
inside the live container's lifetime, it cannot reach back past 18:38:40Z, and
one step deeper it silently returns a DIFFERENT and older file. **A single
`--since StartedAt`→now window would have returned zero entries and the gate
would have reported an absent serve line with full confidence.** Repair 1 —
bounding on `StartedAt` when the line is absent — would then have made that
confident zero into a clean OPEN. The two repairs in combination would have
HIDDEN the measurement that refutes them both, which is why they are in one
landing and why this section exists.

### 7.2 What shipped instead: both slices, each carrying its own denominator

`find_serve_line` is `quiet_gate.py:1219-1375`. Four properties:

1. **Each slice reports its own ENTRY COUNT and stamp range.** This is the
   empty-instrument repair: a slice with 0 entries and a slice with thousands of
   entries and no match used to read IDENTICALLY, both contributing nothing to
   `stamps`. Now the `coverage` string carries `<what>: <n> entries
   <oldest>..<newest>` per slice (`:1344-1350`).
2. **A gap between the pair is reported as `HOLE <n>s`** and pays for ONE wide
   slice (`:1322-1333`). The widening is CONDITIONAL and the number behind the
   condition is in the docstring: 231 bytes/entry measured (929,681 / 4,000),
   about 2,200 entries/h from this engine, so `StartedAt`→now is ~85 MB after a
   week, read through the page cache the engine's 26.82 GiB PLE table lives in.
   Paying it only when the cheap pair leaves a hole costs nothing in the
   ordinary case and closes the hole in every case.
3. **The hole's own comparison refuses to be a string time filter**
   (`:1317-1321`): both operands are asserted to be the same 24-character shape
   before `>` is used on them, with the comment saying string comparison is
   chronological here *by construction and only here*.
4. **A `--since` slice that reads nothing while the tail read entries inside the
   same span is flagged CONTRADICTED** (`:1335-1342`). It is a superset by
   construction, so fewer entries is a contradiction and not a quiet container.

### 7.3 Live today: `HOLE 1130s`, and the hole OPENS as the log grows

Agent-measured on the final file, 21:38:01Z:

```
no 'Application startup complete' line. StartedAt 2026-10-24T18:21:18.137Z; windows
read -- boot StartedAt..+3600s: 0 entries; tail 4000 entries: 4000 entries
2026-10-24T19:40:08.600Z..2026-10-24T21:38:01.513Z; wide StartedAt..now (the hole):
0 entries; HOLE 1130s between the boot window's end 2026-10-24T19:21:18.137Z and the
tail's oldest entry, so `--since StartedAt` (to now) was read as well; `--since` IS
CONTRADICTED on this container (0 entries over a window the tail read entries
inside), so an ABSENT serve line here is UNMEASURED, not a quiet engine
```

**The hole is a moving quantity, and three readings of it across sixteen minutes
say so**: 812 s at 21:2xZ, 874 s at 21:28Z, **1,130 s at 21:38Z** (agent-measured).
It opens because the boot window's end is fixed at `StartedAt + 3600 s` =
19:21:18Z (default `--serve-scan-seconds 3600`, `:1969`) while the tail's oldest
entry walks forward as 4,000 entries cover less and less wall time
(`--serve-tail-lines 4000`, `:1970`). That is also the correction in section 12
item 3: at the moment the orchestrator inferred a gap there was none, and the gap
arrived later by itself.

**The sentence the gate now prints is the whole point of the repair.** `UNMEASURED,
not a quiet engine` is the difference between an absent subject and no reading —
and with `--since` contradicted on this container, an absent serve line here is
the second, not the first.

---

## 8. RYAN'S OWN SOUL OVERRIDE TURNED THE SUITE RED, and the fault was the test's

**This is not part of 273's subject and it is in 273's landing because it had to
be: `main` was red on this box and green on the other, over a byte-identical
tree.**

`tests/rules/test_context.py:145/147/151` — all three verified measured-here
against blob `07642dce^`, exact — called `load_bootstrap` with no `state_dir`:

```
145:    assert [f.name for f in load_bootstrap(tmp_path)] == \
146:        ["AGENTS", "TOOLS", "USER", "MEMORY"]
147:    assert [f.name for f in load_bootstrap(tmp_path, "subagent")] == ["AGENTS", "TOOLS"]
...
151:    assert [f.name for f in load_bootstrap(PROMPTS)] == \
152:        ["AGENTS", "SOUL", "TOOLS", "IDENTITY", "USER"]
```

With no `state_dir`, `load_bootstrap` reads the BOX's
`~/.local/state/hexapod/prompts/`. Ryan saved a SOUL override through the console
at **2026-10-24 19:34:19Z** — task 257 working exactly as designed, 3,048 bytes,
`source: "override"`, sha256 `1dc3d356…5356f1`, confirmed in the running brain's
`/health.bootstrap_files` (relayed and agent-measured). From that minute the
tmp-tree order arm at `:145` began asserting

```
['AGENTS', 'SOUL', 'TOOLS', 'USER', 'MEMORY']   (actual: the tmp tree PLUS his override)
['AGENTS', 'TOOLS', 'USER', 'MEMORY']           (expected: the tmp tree alone)
```

**It is box-state dependent, so gx10-2's nightly over the identical tree is
GREEN and the two boxes disagreed about `main`.** A red that lives in one box's
`~/.local/state` is not a fact about the commit, and a suite that reads the
operator's own live state has no way to say so.

All three call sites now name an isolated `state_dir` (`tmp_path`, which has no
`prompts/` subdirectory, so it names an override root that is ABSENT). **`:151`
was fixed although it passes today, and it was PROVED rather than assumed**:
planting a `MEMORY` override in a temp state dir makes the repo-prompts list read
`['AGENTS', 'SOUL', 'TOOLS', 'IDENTITY', 'USER', 'MEMORY']` (agent-measured). It
passes today only because the override directory happens to hold `SOUL.md` alone
and the tree also has one; one more file in there and that list would change
without the repo changing. The landed comment says exactly that.

**Ryan's word when it was put to him: "fix it".** It was the one mid-task
message, it was a Ryan-only choice — his own saved override was the input that
turned a gate red — and it is recorded here rather than in a chat log.

---

## 9. The receipt

`gates273`, figures verbatim from `~/bench-archive/273/gates/receipt.txt`,
measured-here.

**The classifier's reason line, quoted as the brief requires:**

```
mode: LIGHT
reason: LIGHT: no perception path, no replay-marked test, no shared test
  infrastructure, and nothing collected only by test-overlay
span: 5 path(s) (origin/main..HEAD)
```

The mode was the classifier's (`tools/receipt_mode.py`, rc=0, logged at
22:03:33.673Z) and the brief named none, which is the protocol. `arm_watcher.sh`
and `quiet_gate.py` are not in `SHARED_INFRA`, so LIGHT is what results 240 §10.6
predicted and what fell.

| field | value |
| --- | --- |
| HEAD / TREE | `07642dcee930ee80370b792c2d766fa415fdde52` / `3f23a77891de01499d1d15fdffed6be1a6a66cdf` |
| window | start 22:03:37Z → end 22:16:37Z |
| sum-of-exits | **0 over 2 gates: lint 0, test 0** |
| dirty-lines | before 0, after 0 |
| anchored | FAILED 0 and ERROR 0, at BOTH gates |
| midgate | PASS on attempt **2 of 20** after 3 s, own-cgroup=2, foreign=0 |
| import-site | **4 of 4** resolved inside `/home/ryan/b273/wt`, 4 expected |
| suite | **10,330 passed, 16 skipped, 17 deselected, 1 xfailed, 253 warnings in 658.33 s** |
| replay set | 5 passed, 2 skipped, 10,357 deselected in 112.15 s |
| nvrm | in-window **0** against **1,421 kernel lines since boot** by the same `--since` form |
| gpu | 94 %, 38.37 W |

Three readings worth their own line:

- **The midgate is the reason the ten bracket zeros are readings.** The receipt
  says so itself: `own-cgroup=2` with `MIDGATE-OWN` naming both pids and their
  `argv[0..2]`, "so the ten bracket zeros are readings and not arithmetic". A
  census that never saw its own subject would report `foreign=0` by construction.
- **The nvrm zero carries its denominator twice.** `since-mechanism-check: 1421
  kernel lines (NOT NVRM lines) since boot ... by the SAME --since form the
  window below uses; 0 here voids every NVRM row in this receipt`, and then
  `in-window nvrm=0 kernel-lines=0 since=2026-10-24T22:03:37Z (the window's own
  denominator; an idle box legitimately logs none)`. Non-zero since boot is what
  establishes the bound works; zero in-window is then a reading.
- **`make lint`'s own `record_check` ran clean inside the receipt**: `record-check:
  103 brief(s) and 90 results file(s) numbered 176+, 49 audit row(s), 37
  mind/social knob(s), 45 section(s)` then `record-check: clean`
  (`~/bench-archive/273/gates/lint.log`). This file makes it 91.

### 9.1 The suite delta, reconciled as far as the artefacts allow

Measured-here from the two receipts:

| receipt | passed | skipped |
| --- | --- | --- |
| `gates272c` (`~/bench-archive/272c/gates/receipt.txt`) | 10,273 | 17 |
| `gates273` | **10,330** | **16** |

**+57 passed and −1 skipped — and COUNTING PASSED IS THE MISTAKE.** This section
first filed the delta as +57 with a one-test gap UNRECONCILED against the build
agent's +31. gx10-2 closed it the same evening with the right instrument: count
what was COLLECTED, not what passed. `deselected` is 17 in both receipts and
cancels, so the run set is `passed + skipped + xfailed`:

| receipt | passed | skipped | xfailed | **collected** |
| --- | --- | --- | --- | --- |
| `gates272c` | 10,273 | 17 | 1 | **10,291** |
| `gates273` | 10,330 | 16 | 1 | **10,347** |

**Δ collected +56, minus 273's own 25 arms = +31**, which is the build agent's
figure exactly. Passed moved +57 only because skipped moved −1; the "one-test
gap" WAS that skip. No test is missing and nothing floats under gx10-2's commit.

**AND THE SKIP FLAP IS THE BOX, shown by a cross-box pair rather than by a
`-rs` run.** gx10-2's `gates279b` ran tree `d249bd5a` — this file's `de14df9f`
plus one commit that adds no tests — and read 10,332 passed / 14 skipped / 1
xfailed = **10,347 collected**: the SAME collected total as `gates273` with two
fewer skips. So two tests that skip on gx10-1 execute on gx10-2, and 16 → 17 →
16 is a property of the box and its resources, not of the tree. The visible
instance is a line both boxes' logs carry, with different numbers in it — on
gx10-1 `tokenizers: 5 declared, 2 resolved, 3 skipped by name on this box
(Qwen/Qwen3.5-4B, unsloth/Qwen3.6-35B-A3B-NVFP4, unsloth/Qwen3.8-27B-NVFP4)`,
on gx10-2 `5 declared, 4 resolved, 1 skipped`.

**The rule this leaves behind:** a skip count that moves with the box will keep
generating phantom deltas between two boxes, and the collected total will not.
Compare receipts on collected. It was in both artefacts all along, so the `-rs`
run this section called the only instrument was never needed — the first filing
named the right gap and reached for the wrong tool.

---

## 10. The mutation record

**25 new arms: 17 in `tests/test_arm_watcher.py` and 8 in
`tests/test_quiet_gate.py`** (`grep -c`-free count: the `test_273_` definitions
at `test_arm_watcher.py:1898, 1949, 1981, 2012, 2030, 2054, 2076, 2100, 2134,
2178, 2199, 2221, 2256, 2279, 2291, 2317, 2340` and
`test_quiet_gate.py:2906, 2939, 2965, 2990, 3026, 3071, 3113, 3139`,
measured-here).

### 10.1 Pre-fix reds: 14 of 17 and 8 of 8

Agent-measured section totals on the pre-fix files:

```
arm_watcher: 14 failed, 3 passed, 66 deselected in 12.58s
quiet_gate:   8 failed,          102 deselected in  1.96s
```

**I hold ONE of the three pre-fix red messages verbatim and not three.**
`/home/ryan/b273/scratch/agent-f/prefix_red.out` is 377 bytes and carries the
step 2 first arm alone; the brief says the three are in that file and in the
build's report, and the build's report is a chat message with no artefact on
disk. The one I hold, quoted exactly:

```
pre-fix red, step 2 first arm, from HEAD:tools/arm_watcher.sh, 2026-10-24
AssertionError: the window take expires 30s BEFORE the unit it guards:
  ref expiry 1792875665, unit deadline 1792875695 (= start 1792875575 + ceiling 120)
  takes=[1792875665]
  assert 1792875665 >= 1792875695
```

(1792875665 = 21:01:05Z, 1792875695 = 21:01:35Z, 1792875575 = 20:59:35Z,
measured-here. The stub delays the launch 30 s past the take, which is the
brief's step 2 — "a delay longer than the old gap" — so the 30 s is the harness's
and not a reading of the box.) **The other two pre-fix reds are recorded as
relayed, with their text unavailable to this writer**; the section totals above
are the evidence that 22 of 25 arms were red on the pre-fix files, and the three
that were not have mutants instead.

### 10.2 The three arms that pass pre-fix, each with a named mutant

| arm | mutant that reds it |
| --- | --- |
| `test_273_NO_TAKE_MEANS_NO_STAMP_REFUSAL` | the `[ -n "$TAKE_REF" ]` guard → `true`. **It also reds the pre-existing 240 arm `A_TAKE_THAT_FAILS_IS_SAID_OUT_LOUD`** — two arms, one mutant, which is corroboration the guard is load-bearing and not decoration |
| `test_273_AN_END_WITH_NO_CARRIER_FLAG_BEHAVES_AS_BEFORE` | the carrier guard (`:1201`) → `true` |
| `test_273_1a_THE_TAKE_AND_THE_ANCESTRY_READ_ONE_COMMIT` | `TREE_HEAD=""` |

### 10.3 AN EQUIVALENT SURVIVING MUTANT, NAMED AND LEFT ALIVE

`test_273_1a_THE_TAKE_AND_THE_ANCESTRY_READ_ONE_COMMIT` asserts that the sha the
window ref carries and the sha the ancestry verdict was about are ONE commit —
`$TREE_HEAD` at `:1558` and `:1424-1429`, not a second `rev-parse HEAD`.

**Restoring the second `rev-parse HEAD` keeps the arm GREEN.** The two reads
return the same value, and the race between them — HEAD changing in the
microseconds between a fetch-and-ancestry check and a ref push, inside one
process, with no writer running — is one nobody can summon. So the mutant is
EQUIVALENT: it changes the code and cannot change any observable behaviour this
suite or any suite can produce.

Said plainly, because this repo's rule is that a race you cannot summon is not a
control and an equivalent surviving mutant is named and left alive. **An
unkillable mutant named is worth more than one hidden**: the arm pins the
INTENTION (one read, one commit) and is honest that the pin is a statement about
the code's shape rather than about a failure anyone can produce. `TREE_HEAD=""`
reds it, which is what makes it an arm at all.

### 10.4 Four more mutants run, and one that is green BY DESIGN

- **`ActiveEnterTimestamp` as the fallback key** reds the fallback arm
  (`test_273_THE_FALLBACK_FIELD_IS_READ_WHEN_ExecMainStart_IS_EMPTY`) — the field
  results 240 §10.5 says is empty on the other shape in this repo.
- **`WINDOW_DEADLINE_MARGIN_S=0`** reds **4 exact-value arms** and leaves
  `test_273_THE_WINDOW_EXPIRY_IS_AT_OR_AFTER_THE_UNITS_OWN_DEADLINE` **GREEN BY
  DESIGN**, because that arm's claim is `>=` and a zero margin still satisfies
  it. That is not a hole: the deadline arm pins the INEQUALITY the defect
  violated, and the margin's VALUE is pinned by the four arms that assert the
  exact instant. Two claims, two instruments, and the mutant discriminates them
  — which is what it is for.
- **Dropping clause 3's licence** (`tier_a_answering`) reds exactly one quiet-gate
  arm.
- **Making the wide slice unconditional** reds exactly one.
- **Disabling the contradiction detector** reds exactly one.

Each of those last three reds ONE arm and not several, which is the readable
signal that the three quiet-gate properties are pinned separately rather than by
one over-broad assertion.

### 10.5 The suite still cannot move origin, and the guard is asserted

Worth one line because 273 adds TWO new `git push` call sites to
`arm_watcher.sh`. `tests/test_arm_watcher.py:140-149` PATH-shadows `git`:
every subcommand execs the real binary, `push` exits 97 with a named message, and
`test_THE_SHADOW_ITSELF_REFUSES_A_PUSH_AND_PASSES_EVERYTHING_ELSE` is its control
(`:189-203`). The capability is removed, not the one caller diverted. Section 11.2
has the hole in that shadow, which 273 does not reach.

---

## 11. What was READ and NOT repaired

### 11.1 `window_receipt.sh`'s serve wait IS affected, against the brief's own counter-argument

**The amendment's last sentence reads: "Whether `window_receipt.sh`'s serve wait
is affected is read in results, not assumed: a FULL receipt restarts the engine
itself and a restart printed the line at 03:20Z." It is affected, and the
counter-argument fails on the log READER rather than on the engine.**

Three line citations, all re-read measured-here in the worktree at 22:34Z:

```
372:      local last; last=$(docker logs --timestamps qwen38-flash 2>&1 | grep 'Application startup complete' | tail -1 | awk '{print $1}')
374:      if [[ "$last" > "$started" ]]; then
384:      else log "  SERVE LINE IS STALE -- 200 without a fresh startup line, NOT calling it up"; return 5; fi
```

`:372` has **no `--since` and no `--tail`**. Driven with its exact expression
(agent-measured): **508,637 stdout + 5,691 stderr entries, 121.5 MB, 1.72 s wall,
range 2026-10-02T20:55:12Z .. 2026-10-24T10:00:33Z** — it stops at the 10:00Z
hard-down. The newest `Application startup complete` line any read on this box
can reach is **2026-10-24T03:20:52Z**, and all four reachable serve stamps
(2026-10-23T05:10:08Z / 08:26:23Z / 23:30:59Z / 2026-10-24T03:20:52Z) are on
**stderr**.

So `last` = 03:20:52Z and `started` (from `docker inspect --format
'{{.State.StartedAt}}'` at `:363`) = 18:21:18Z: the comparison at `:374` is
false, and `:384` returns **5** with "SERVE LINE IS STALE -- 200 without a fresh
startup line, NOT calling it up".

**And the brief's counter-argument does not save it.** A FULL receipt does
restart the engine — and a restart's own serve line would be printed into the
part of the log that no read on this box reaches, exactly as the 18:21Z boot's
was. `start_engine` would return 5 again, and then:

- `:591-593`, measured-here: `start_engine; ERC=$?` then
  `[ "$ERC" -eq 0 ] && disarm_guard || log "GUARD LEFT ARMED on purpose: the
  engine is not confirmed up"`. **The restore guard is left armed.**
- `:666`, measured-here: `COST_END_KIND="NOT A SERVE LINE: start_engine rc=$ERC,
  so the engine never confirmed up and THIS WINDOW IS STILL OPEN. ..."` —
  `SERVE_LINE_TS` stays empty and the window is reported open.

Both of those are the SCRIPT BEHAVING CORRECTLY over an unmeasurable subject,
which is why this is not a bug in `window_receipt.sh`'s logic and is still a
blocker for the next FULL receipt. **Planning has ruled it into 274 step 0a, to
land BEFORE 274 arms** (`docs/CURRENT.md:196-198`, read measured-here: "274 step
0a first: `window_receipt.sh`'s serve wait reads the whole engine log and calls
the 18:21Z container's line stale; a FULL window would leave the restore guard
armed"). 273 does not touch it: `window_receipt.sh` is not in 273's five paths
and a repair there would have changed the receipt's own runner inside the
receipt.

### 11.2 The test suite's `git push` shadow breaks at the first non-option word

Noted, not repaired, and nothing in 273 reaches it.
`tests/test_arm_watcher.py:141-147`:

```sh
for a in "$@"; do
  if [ "$a" = push ]; then ... exit 97; fi
  case "$a" in -*) ;; *) break ;; esac
done
exec {real} "$@"
```

`-C` matches `-*` and is skipped; the directory after it is a non-option word and
**breaks the loop**, so `push` is never examined. Driven (agent-measured):
`['push', ...]` → rc 97; `['-C', '/tmp', 'push', ...]` → rc 0 and
`REAL GIT WOULD HAVE RUN`. The shadow is correct for the form every caller in
`arm_watcher.sh` uses today (bare `git push`, through `$PUSH_GATE`), and it is
written down because the next person to add a `git -C <dir> push` anywhere this
suite drives will have no guard and no failing test to tell them.

---

## 12. Corrections to the figures this writer was handed

**Unsoftened, as the brief requires, and each with the command or `file:line`
that shows it. Items 1 to 4 are in the brief's own text; items 7 to 10 are this
writer's findings against the brief handed to it; item 11 is the orchestrating
session's own, recorded as its own.**

**1. Clause 2 does NOT count 219 of 16,631 runs when the serve line is absent.**
Pre-fix `clause2` (`quiet_gate.py:851-862` at `07642dce^`, quoted in section 6.1)
returns FAILED on `serve is None` before the SQL runs; `sql_params` is `None`.
**No window, no rows, nothing counted.** The 219 is the store's ALL-TIME ERROR
census, and its denominator moves while the numerator does not — three readings
in one evening:

```
$ sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' \
   "SELECT count(*) FROM runs; SELECT count(*) FROM runs WHERE state='ERROR';
    SELECT min(ts) FROM runs;"
16646
219
2026-09-06T07:14:33.227Z
   (measured-here, 2026-10-24T22:33:50.008Z, same call as this sentence)
```

against 16,634 agent-measured at 21:4xZ and 16,631 relayed. **A ratio whose
denominator grew by 15 in fifty minutes while its numerator did not move is a
ratio nobody windowed** — which is the same thing the code says. The
orchestrating session reported it to Ryan and to planning as the clause's
behaviour; it is the store's all-time census and it was never that clause's
window.

**2. `find_serve_line` is `quiet_gate.py:1115-1190` pre-fix, not `:1115-1182`.**
Measured-here against blob `07642dce^`: `:1182` is
`f"(StartedAt +{scan_seconds}s) or the last {tail_lines} lines",` — the **last
line of the NOT-FOUND branch's return**, with `:1183` its closing paren. The
cited range stops exactly where the "no serve line" answer ends and excludes
`:1184-1190`, the found-branch `serve = max(stamps)` and its return. **The half
the amendment was about is the half the citation cut off.**

**3. The gap inference was FALSE at the moment it was measured.** With the
default `--serve-scan-seconds 3600` (`quiet_gate.py:1969`, measured-here) the
boot window is 18:21:18Z → **19:21:18Z**. A serve line at ~18:29 is INSIDE it,
and a tail reaching back to 19:19 OVERLAPS it. There was no hole. **The hole is
real and it arrived later by itself**: 812 s at 21:2xZ, 874 s at 21:28Z, 1,130 s
at 21:38Z, because the boot window's end is fixed while the tail's oldest entry
walks forward with the log's rate. The repair is right; the reasoning handed to
it was not, and the difference matters because a hole that OPENS needs the
conditional widening that a static hole would not.

**4. "The engine came back serving with NO serve line after `StartedAt`" is a
fact about the LOG READER, not established about the engine.** No readable slice
holds a serve line after 18:21:18Z — newest 03:20:52Z, all four on stderr — but
**the first ~17 minutes of the new container's output (18:21:18Z → 18:38:40Z) are
unreachable by every read available on this box**: `--since` returns zero in six
forms, `--tail 8000` bottoms out at 18:38:40Z, and `--tail 10000` crosses into an
older file. Whether the line was printed is **UNMEASURABLE**, which is exactly why
the repaired gate says `UNMEASURED` and not `ABSENT`. The orchestrating session
told Ryan and planning that the engine had printed no line. It told them a
property of `docker logs`.

**5. The crossing block is `push_gate.sh:754-759`, not `:772-774`.** The build
agent found and fixed its own citation; it is re-verified measured-here, and so is
what `:772-774` actually is — the `kind=` prose the REFUSAL prints, not the
`continue` that lets the push cross:

```
772:    case "$ref" in
773:      "$TAKE_PREFIX/$RECEIPT_DONE_INFIX-$BOX-"*)
774:        kind="YOUR OWN GREEN RECEIPT is holding origin for its push -- only
```

A citation to the sentence that DESCRIBES the behaviour instead of the branch
that PERFORMS it would have survived a reader who checked the words and failed a
reader who checked the mechanism.

**6. `push_gate.sh:1137` and `:1167` verified exact**, both re-read
measured-here and quoted in section 5.3.

**7. NEW — `window_receipt.sh`'s stale comparison is `:374`, not `:375`.**
Measured-here:

```
$ grep -n 'if \[\[ "\$last" > "\$started" \]\]' tools/window_receipt.sh
374:      if [[ "$last" > "$started" ]]; then
```

`:375` is the first line of the `#:` comment block inside the true branch. `:372`
and `:384` are both exact.

**8. NEW — the ≤ 9.15 s upper bound is `gates272`'s, not `gates272c`'s.** The
stamps the brief quotes (`at=09:34:33Z` against `09:34:42.152Z`) are in
`~/bench-archive/272/gates272.log`. `gates272c` was armed at **18:28:12Z** with
its first output at **18:28:14.722Z** — a different and much smaller bound, ≤
2.722 s. Measured-here from the two files' first three lines. **The landed comment
in `arm_watcher.sh` has it right** ("about 9 s on gx10-1's own gates272"), so this
is a mislabel in the brief and not in the code. Section 1.1 carries all six
readings, including `gates272b`'s ≤ 2.743 s which nobody had used.

**9. NEW — `prefix_red.out` holds ONE of the three pre-fix reds, not three.** It
is 377 bytes and carries the step 2 first arm and the arm_watcher section total.
The brief asked for all three quoted; two are in a chat report with no artefact on
disk, so they are recorded as relayed-without-text in section 10.1 rather than
paraphrased into quotation marks.

**10. NEW — the suite delta, filed wrong by this file and corrected by gx10-2
before it shipped.** Section 9.1 first reported +57 passed with a one-test gap
UNRECONCILED against the build agent's +31. Counting COLLECTED instead of passed
closes it exactly: 10,291 → 10,347 is **+56**, less 273's 25 arms = **+31**, the
agent's figure. The missing test was the −1 skip. And the 16 → 17 → 16 flap is
the BOX, not the tree: gx10-2's `gates279b` over the same tree plus a no-test
commit reads 10,347 collected with 14 skips against this box's 16. So the
correction here is not a figure but an instrument — compare receipts on
collected, never on passed.

**11. The orchestrating session's own, recorded as its own and not the agent's.**
It armed the verdict watcher with `>/dev/null 2>&1 &` — **the exact form
`arm_watcher.sh`'s own header records this box getting wrong three times**, and
the reason that file exists. It then killed the process by PID (from the thing
being stopped, not by pattern) and re-armed it properly. The fault is the shape
this whole file is about: a stated fact, written down in the very file being
edited, applied nowhere near the place the editor was standing.

---

## 13. One live cross-box confirmation: 273 on its first use by the other box

**Measured-here at 22:34:54Z, before this file was written and from the remote
rather than from any box's log:**

```
$ git ls-remote origin 'refs/push-take/*'
cc099fa1d12500a247888ae16bdb6a70785fcb56  refs/push-take/receipt-gx10-2-1792884696
```

One ref, gx10-2's. (gx10-1's own `receipt-done-gx10-1-1792884631` is gone — the
push released it, which is `release_crossed_window` doing what section 2 says
the `receipt-done-` infix is FOR.)

gx10-2 armed `gates279` at 22:29:36Z and announced a due time of **23:29:36Z**.
Its ref expires at 1792884696 = **23:31:36Z** (`date -u -d @1792884696`,
measured-here). The difference is **exactly −120.0 s: 273's margin**, on
`arm_watcher.sh`'s first use by the other box.

**And it quoted the UNIT DEADLINE as the due time**, which is step 3's convention
— the thing results 240 §10.1 found broken, where `gates271` announced 08:54:05Z
against a ref naming 08:53:54Z. The two numbers now disagree by a known constant
in a known direction, with the announcement naming the one to quote, instead of
disagreeing by an unbounded latency in the dangerous direction.

It also used, by hand and ahead of any mechanism, the wording that became brief
280: **"released on this box's own push, else at that ceiling"**. A hold's due
time travelling with its release condition is 280's subject; an operator writing
it out unprompted on the first night the deadline is trustworthy is the evidence
that the deadline alone was never the whole sentence.

---

## 14. What this does not do, and the state that would change each number

1. **It does not bound the take→launch latency and does not try to.** The repair
   reads the unit's own start, so the latency drops out of the arithmetic; the
   six readings in section 1.1 are a record of a quantity that moves, not a
   constant anyone may reuse. **The state that would change them:** any arm on a
   loaded box, read from `ARM_WATCHER WINDOW`'s `unit_start` against the released
   ref's own name, which is now printed on every arm.
2. **The 120 s margin is a choice and not a derivation**, and 90 of it is one
   measurement on one transient. **The state that would change it:** a different
   `TimeoutStopUSec` on the user manager or on a future unit shape, which the
   announcement already prints `LoadState=` beside but does not read.
3. **The currency check is about `$REPO` and not `--workdir`.** An arm that
   passes `--workdir` pointing at another tree would get a true verdict about the
   launching tree. 19 of 24 arms on record run in a worktree that IS `$REPO`;
   aligning the two would change what the window ref's sha MEANS and is not this
   brief.
4. **An ABSENT serve line bounded on `StartedAt` is a narrower claim than a serve
   line.** It says "the engine answers 200 now and runs older than this container
   cannot be evidence about it", not "the engine began serving at `StartedAt`".
   **The state that would change it:** a container whose log `--since` can
   actually be read, at which point the contradiction flag goes quiet by itself.
5. **273 does not repair the log reader.** `docker logs --since` returning zero on
   `qwen38-flash` while `--tail` returns thousands is a property of the json-file
   driver and this container's history (`LogConfig {}`, no rotation options,
   agent-measured) and 273 only makes the gate SAY so. 274 step 0a is the repair
   to the consumer that silently depends on it.
6. **No audit row moved** and nothing in `docs/architecture/personality.md`
   changed: 273 touches two receipt tools and three test call sites and alters
   nothing the robot does. Section 14's `Dated 2026-10-24` line stands as it was.

# 240: a push refuses while the other box's announcement has no done

Box: **gx10-2** (`tools/push_gate.sh`, `tools/arm_watcher.sh`). Brief:
`docs/tasks/240-a-push-refuses-while-the-other-box-s-announcement-has-no-done.md`,
built from the file at origin `0648b816` and not from the thread — which
matters here more than usual and §5 says why.

**No audit row moves and `docs/architecture/personality.md` is untouched.**
This task is the push protocol between two boxes: it changes no behaviour the
robot has, nothing a person in the room could observe, and no section of the
architecture of record. The nearest thing to a behaviour change is that a
push now refuses in one more case, which is a property of the toolchain and
not of the robot.

**The reader was built all along; only the writer was missing.** Three
receipts ran on 2026-10-22 with no window take ref at any point, both boxes
read `refs/push-take/*`, got zero, and read that as "no window is open".

---

## 1. Step 0: what did not reproduce

The brief's steps 1–3 were written as if nothing existed. At source:

* **Step 1 was BUILT except one field.** `assert_no_take` reads `takes_live`,
  refuses another box's LIVE ref with **exit 14** from all three push routes,
  prints the ref and a human expiry with seconds remaining, sweeps dead refs,
  and `--cross-hold` overrides it with the reason appended to the crossings
  log. The one thing outstanding: the brief asks it to print the ref, its
  **tree** and its expiry, and the tree was being read into `_sha` by
  `takes_live` and dropped one line before the refusal that needed it.

* **Step 2 CONTRADICTED a deliberate line.** It asks that a box's own open
  take refuse its push; `assert_no_take` explicitly skips `$TAKE_PREFIX/$BOX-`
  so that a push's own in-flight 900 s take cannot refuse the push that
  created it. Restated by planning on this reading: the author's own WINDOW
  take refuses and its own PUSH take does not, told apart **by name**.

* **Expired refs were already swept**, so gx10-1's suggestion to add a sweep
  was already satisfied — **and it would not have reached the orphan of
  2026-10-23**, which was LIVE with 731 s to run. A sweep clears dead refs;
  only a release that survives the kill clears a live one. That is why the
  SIGTERM question (§3) is load-bearing and a sweep is not.

* `--takes` prints and does not sweep. Left as is, noted.

## 2. The writer, and why `arm_watcher.sh`

`arm_watcher.sh` owns the ceiling and is the thing that observes a kill.
`window_receipt.sh` is what an operator types, which is the reason it was the
intuitive choice and the reason it is wrong: **a receipt that dies on its
ceiling never reaches its own cleanup**, and that is precisely the case the
ref exists for (gates253, killed at a 3600 s ceiling at 19:08:34Z).

The take happens **before** `systemd-run`, not after. A window open while
origin is unheld is the whole defect. The opposite failure — a ref with no
window behind it — is bounded: it expires by its own name, and it costs a
wait rather than a voided receipt on the other box.

A take that fails **says so out loud** and the run still proceeds. A receipt
is worth more than the hold around it, and an operator who is not told reads
the arm as complete, which is the state three receipts were in.

### 2.1 The vocabulary lives in `push_gate.sh`, the timing in `arm_watcher.sh`

`push_gate.sh` owns take refs and the reader that refuses on them, so it owns
the prefix, the infix and the name: `--take-window` and `--release-window`
are two new routes there, and `arm_watcher.sh` shells them. A second spelling
of `refs/push-take/` in a second file would have been the fault this task is
about, committed while fixing it.

## 3. THE RELEASE IS IN `ExecStopPost=`, AND A TRAP COULD NOT HAVE DONE IT

The brief's added step asks that the release survive a SIGTERM. It does, and
not by trapping signals: **systemd runs `ExecStopPost=` on every exit path**
— the clean finish, the ceiling, a SIGKILL, an operator stop — which is the
same guarantee clause (4) already rests the terminal line on.

A bash trap in `arm_watcher.sh` would have been useless and it is worth
saying why, because it is the obvious implementation. **The process that arms
the unit exits immediately**; the unit runs detached for minutes or hours.
There is nothing left of the arming process to trap by the time the ceiling
fires. The signal guarantee has to come from the thing that outlives the run,
and systemd is that thing.

The evidence for the step came from producing the failure by accident: a
`--push-docs-union` killed on a self-set 115 s timeout left
`refs/push-take/gx10-2-1792713903` live on origin with **731 s to run**,
because `release_origin`'s `EXIT` trap did not survive the signal. A dead
window holding origin is worse than a missed hold: it blocks a box that has
done nothing wrong, and nothing clears it but the TTL.

## 4. The name is the mechanism, and the brief's letter would have broken it

**Deviation from the brief, flagged rather than taken quietly.** 240 writes
the ref as `refs/push-take/receipt-<box>-<id>`. `takes_live` parses the
**trailing** dash-segment as the expiry and `continue`s past anything
non-numeric — so a slug id (`receipt-gx10-2-gates240`) would be skipped by
the refusal **and** by the sweep. That is a hold that holds nothing, reading
exactly like the absence it replaces: the fault this task exists to remove,
reintroduced by its own ref name.

So the id IS the expiry: `receipt-<box>-<expiry>`. Pinned by an arm asserting
the tail parses as an epoch and that `--takes` reports it LIVE. The brief's
letter wants correcting, not the build.

Two properties fall out of that name with no code:

* **209's convention holds.** Either box tells a live window from a dead one
  with one `ls-remote`, no object fetch, and nobody awake — which is the
  property that makes this a mechanism rather than a message.
* **Step 2 needs no branch at all.** `receipt-$BOX-` does not match the
  `$BOX-` skip prefix, so the author's own WINDOW take refuses its push while
  its own PUSH take does not. The behaviour falls out of the naming instead
  of being maintained in a condition somebody has to keep in step.

## 5. THE BRIEF'S OWN STEP 2 WAS RULED TWO OPPOSITE WAYS BY MESSAGE, INSIDE AN HOUR

This belongs in the record as the strongest argument for the thing being
built, and it is not an aside.

240 exists because **a rule carried by a message has no mechanism**. Its step
2 — whether the ref carries the OWNS list — was ruled one way at 23:5xZ, the
opposite way minutes later, and the only reason the superseded version was
not implemented is that a third message arrived in time. The brief about
unverifiable carriers was being specified over an unverifiable carrier.

It also answers what the ref is for beyond pushes: **a ruling can be in
flight while a worker is mid-build**, and the pushed brief is the only
artefact both boxes can read with neither session awake — the identical
property that makes the ref beat the hold record. Hence the rule this task
adopted: *build from what is on origin, hold from what is on origin.*

For the attribution: gx10-1 first argued identity-only, gx10-2 quoted the
blob ruling at it with the actionable-refusal reason, gx10-1 conceded **to
the reason**, and the ruling then landed identity-only. That is a
better-argued position later reversed, not a right answer pushed aside, and
it is recorded that way at gx10-1's own request so the next reader does not
learn to discount a peer's reasoning.

## 6. THE TESTS MOVED THE REAL ORIGIN, AND NO TEST FAILED

The worst thing in this task, and it was mine.

`arm_watcher.sh` now takes a ref through `push_gate.sh`, and
`tests/test_arm_watcher.py` had no override for that path. The first run
pushed **nine live `refs/push-take/receipt-gx10-2-*` to the shared origin**,
each of which would have refused gx10-1 until its ceiling expired. **Nothing
went red.** They were found by running `git ls-remote origin
'refs/push-take/*'` after the suite, and deleted by hand.

**The directory could not have been the isolation.** `REPO` in that file is
the real checkout and the subprocesses run with it as cwd; in a WORKTREE —
which is how every receipt on both boxes runs — that repo's `origin` IS the
shared remote. The directory is correct and the remote behind it is shared,
so the guard has to sit on the push path.

Two guards now, and the pair is the point:

1. `ARM_WATCHER_PUSH_GATE` points at a stub, so the one known caller is
   diverted. Same shape as the existing `ARM_WATCHER_SYSTEMD_RUN`.
2. **`git` is PATH-shadowed for the whole suite**: every subcommand execs the
   real binary, `push` exits 97 with a named message (gx10-1's addition).

The stub proves one path is diverted; the shadow proves **no path remains**.
A caller nobody has written yet now reds instead of succeeding, so the
suite's inability to move origin is **asserted rather than arranged** — which
is "assert the ref is GONE, not that the release path ran" pointed at a
capability rather than a ref. The shadow has its own control arm, because a
guard nobody has seen work is not known to work.

`tests/test_push_gate.py` was never exposed: it builds a bare `origin.git`
under `tmp_path`, so its origin is a temp repo.

## 6b. Measured from the other box, including the half this box cannot show

gx10-1 ran the refusal against the live window at 00:5xZ, from a throwaway
worktree at `origin/main` with **zero commits of its own**, so origin could
not have moved even if the refusal had failed:

    REFUSING: the other box has TAKEN origin for a receipted push.
      take     refs/push-take/receipt-gx10-2-1792720292
      expires  2026-10-23T01:51:32Z  (in 3517s)
    PUSH_GATE_EXIT=14

**Its own hold record was EMPTY at the time** — `--hold-show` → `NO HOLD`,
exit 0. So nothing it had been told was holding anything; the ref alone did
it. That is the 23:39:43Z crossing closed, and closed by a mechanism rather
than by either session being more careful.

### THE PROPERTY THAT WAS NOT ASKED FOR, AND IT IS THE ONE THAT MATTERS

The prediction sent with the announcement was that the refusal would print
"the other box's RECEIPT WINDOW is open" and the tree. **It printed neither**
— the old wording, no tree — because gx10-1's reader was at `origin/main` =
`91e1b664`, where `grep -c 'RECEIPT WINDOW'` is 0 and the refusal block has
no tree field.

So what was measured is not step 1's output. It is better: **a 240-written
window ref is refused by the UNCHANGED, PRE-240 reader on the other box.**
"`assert_no_take`'s existing glob picks it up with no change to the reader"
was reasoning when this file first said it; it is now a measurement taken
from the other side, against a copy of the code that predates the feature.

**That is the property that decides whether a HALF-DEPLOYED PAIR is safe, and
a half-deployed pair is the normal state during any landing** — the minutes
between one box pushing and the other pulling are exactly the minutes a hold
matters most. A ref only the new reader honoured would hold nothing against
the box that has not pulled yet. Neither the brief nor this file named that
property until gx10-1 measured it by accident, while testing something else.

The expiry-in-the-name was verified from the same side: `1792720292` decodes
to 2026-10-23T01:51:32Z, and the reader computed 3517 s remaining against its
OWN clock with no object fetch — which is the property that lets a crashed
taker be swept by whoever reads next, with nobody awake.

### The release, read from the remote and not from the process

`WINDOW RELEASED refs/push-take/receipt-gx10-2-1792720292` in the log, and
`git ls-remote origin 'refs/push-take/*'` reads **0** afterwards from both
boxes. The assertion is "no ref remains", not "the release path ran": the
first is a reading of the remote, the second a claim about a process, and
only the first is what another box can act on.

## 7. What this does not do

* **It does not carry the OWNS list.** The ref answers exactly one question,
  "is someone holding origin". What a window owns stays in the announcement
  and the hold record, which is gx10-1's 251 field.
* **It does not change the reader's glob or exit code.** `assert_no_take`
  still refuses with 14 on `refs/push-take/*`; a window ref is picked up by
  the existing glob with no change to the reader, which was built and tested
  and is deliberately untouched.
* **A take that cannot reach origin still arms**, with the fact said out loud
  and exit 15 from `--take-window` so the caller can say it rather than guess.

---

## 8. ITEM (b): a GREEN receipt keeps its window past its done

The gap was ruled 2026-10-23 01:38Z and this box was given it as the first
item of its next sitting. **It then happened to this box, measured, before
the fix was written:**

| 2026-10-23 | |
|---|---|
| 20:32:46Z | gates260 GREEN, `WINDOW RELEASED refs/push-take/receipt-gx10-2-1792790549` |
| 20:33:39Z | gx10-1's 261 lands on origin (`30af0675`) |
| 20:34:09Z | `--push 7b742897` → `REFUSING: origin/main is not an ancestor of HEAD` |

**83 seconds.** 261 was docs-only, so the union route paid for it and the
receipt survived; a code commit in that gap voids the receipt outright. The
refusal was the gate doing its job — nothing here is a complaint about it —
and the hole is that nothing held origin between the done and the push.

### 8.1 THE BRIEF'S PREMISE FOR THIS ITEM IS FALSE, AND IT INVERTS THE RULING

The brief says: *"`arm_watcher.sh` already holds the discriminator
(`result=success` and `code=exited`) in the function that releases."*

**It does not.** That pair tells a run that reached its own end from one that
was killed — the 2026-10-16 lesson this file already carries — and it says
nothing about whether the gates passed. `window_receipt.sh` exits 0 either
way. Both of these are on this box, in `~/bench-archive/255/`:

```
gates255f  RECEIPT end ... sum-of-exits 2 over 2 gates: lint 0 test 2
           ARM_WATCHER DONE unit=gates255f result=success exit=exited status=0

gates255g  RECEIPT end ... sum-of-exits 0 over 2 gates: lint 0 test 0
           ARM_WATCHER DONE unit=gates255g result=success exit=exited status=0
```

Identical. **Implementing the brief's sentence literally would hold origin for
900 s after every RED receipt** — precisely what the ruling forbids ("a RED or
VOID receipt releases at once because it is going nowhere").

`test_240b_THE_BRIEFS_OWN_DISCRIMINATOR_WOULD_HAVE_HELD_ORIGIN_AFTER_A_RED`
pins it. That arm passes on the pre-fix tree too, and says so in its
docstring: pre-fix nothing re-stamped at all, so its subject is the
implementation the brief asked for and its job is to make writing that later
go red instead of green.

### 8.2 The discriminator that does exist

`window_receipt.sh:711` writes, as its last line:

```
######## DONE (mode=LIGHT four_gates=0 engine=0)
```

0 green, 1 a red gate, 97 a census void — and that file already argues it is
the instrument, in its own words: *"only a shell that reached the end can
print it"*. So `arm_watcher.sh`'s `--end` reads it rather than a fourth thing
being invented, from the LAST such line (a unit name can be reused and the log
appended to, which is `--status`'s own rule one block down).

**ABSENT IS NOT GREEN.** A receipt killed before it printed a verdict has
none, and no verdict releases. Treating a missing line as a pass would hold
origin hardest in exactly the case where nothing is known about the tree.

### 8.3 A second infix, not a second expiry range

`receipt-<box>-<expiry>` and `receipt-done-<box>-<expiry>` mean **opposite
things** to `assert_no_take`, and a reader must not have to do arithmetic to
tell them apart:

| ref | meaning | my `--push` | my `--push-docs` | the other box |
|---|---|---|---|---|
| `receipt-<box>-` | a measurement is running | refuse | refuse | refuse |
| `receipt-done-<box>-` | green, holding origin **for** that push | **cross and release** | refuse | refuse |

The crossing is not a skip: the ref travels in `WINDOW_TO_RELEASE` and the
route deletes it **after `verify_at_origin`**, so the hold ends when the push
it protects has actually landed. A release placed on `git push`'s own exit
would unhold origin on a push that reported success without landing, which is
the one case the hold is still needed for.

**A docs push of my own is refused by my own done-window, and that is the
point rather than an oversight:** a docs commit of mine landing there moves
origin under my own receipted tree exactly as the other box's would — and the
83-second gap above was closed by a docs push doing precisely that.

**THE GLOBS ARE ORDERED DONE-FIRST** in all three places that match them,
because `receipt-done-...` also matches `receipt-*`. A running-form arm above
a done-form arm would label every post-done hold "a measurement still in
flight" and tell the operator to wait for a ceiling that is not coming.
`test_240b_THE_DONE_FORM_IS_NOT_MISREAD_AS_A_RUNNING_WINDOW` pins it.

### 8.4 The re-stamp creates before it deletes

`restamp_window` pushes the new ref and only then deletes the old, so **origin
is held twice in the middle and never zero times**. A delete-then-create would
reintroduce this item's own gap with a smaller number on it.

Every failure leaves the old ref standing and says so: an un-re-stamped window
expires at its ceiling, which holds origin too long — the safe direction. The
opposite failure, releasing the old and failing to create the new, *is* the
gap.

### 8.5 What is pinned, and what was green before the change

Eleven arms, all driven: six in `tests/test_arm_watcher.py` against the real
`--end` path, five in `tests/test_push_gate.py` against the real local bare
remote.

**Only ONE fails on the pre-fix tree** — the green re-stamp — measured by
restoring `HEAD:tools/arm_watcher.sh` and running all six:

```
assert '--restamp-window' in '--release-window\nrefs/push-take/receipt-testbox-123\n'
1 failed, 5 passed
```

The other five pass before and after and each says so in its docstring:
pre-fix this path released unconditionally, which is coincidentally the right
answer for a red, a void and an absent verdict, and the wrong one only for a
green. Calling them all "pre-fix failures" would have been the easy and false
story.

### 8.6 What this does not do

* **It does not change the ceiling's own expiry.** A green receipt that ran 12
  minutes of a 3600 s ceiling holds origin for 900 s from its done, not for
  the ~3,000 s left on the ceiling.
* **It does not sweep the leftover itself.** A delete that fails leaves two
  refs holding origin, which is stricter than one, and `assert_no_take` sweeps
  the expired one when it next looks.
* **It is not yet exercised by a real receipt.** The arms drive it; the first
  live instance will be this change's own push. (CORRECTED 2026-10-23 by that
  run -- see 8.7(b). This bullet went on to predict the push "still runs under
  the OLD `arm_watcher.sh`, because the receipt is armed before the tree
  lands", and that was wrong: the arm runs from this box's own checkout, where
  the tool under test IS the tool in `tools/`, so the NEW one fired on its
  first opportunity. "Not landed" is not "not running" outside a live tree.)

### 8.7 THE FIRST LIVE INSTANCE, AND WHAT IT SAID WRONG ABOUT ITSELF

The first production run of this item was the receipt of the commit that
implements it. gates262, on this box, 2026-10-23:

```
ARM_WATCHER START unit=gates262 at=2026-10-23T23:33:18Z ceiling=3600s
window   refs/push-take/receipt-gx10-2-1792801998  (origin held for 3600s)
2026-10-23T23:43:36.444Z ######## DONE (mode=LIGHT four_gates=0 engine=na)
    RECEIPT end 2026-10-23T23:43:36Z sum-of-exits 0 over 2 gates: lint 0 test 0
WINDOW HELD PAST DONE  refs/push-take/receipt-done-gx10-2-1792799916  (green receipt; 900s for its push)
```

and then, on the push three minutes later:

```
  crossing my own green receipt's window refs/push-take/receipt-done-gx10-2-1792799916 -- it is held for THIS push
ON ORIGIN 2e5fe1e04af607941e9534cf21f6472bdb9a8f20  tree 18bac6d7...  at 2026-10-23T23:45:33Z
WINDOW RELEASED  refs/push-take/receipt-done-gx10-2-1792799916
```

All three legs ran: the green re-stamp in `arm_watcher.sh --end`, the
`assert_no_take` skip for this box's own `receipt-done-` ref on `--push`, and
`release_crossed_window()` after `verify_at_origin`.

**The refusing half cannot be shown from here, and gx10-1 showed it.** This
box's own push is the one the skip exists to let through, so a run on this box
can only ever demonstrate the permissive branch. gx10-1 read the ref from
their side at 23:44:25Z -- `LIVE refs/push-take/receipt-done-gx10-2-1792799916
1792799916`, 851 s remaining -- and reported that their `assert_no_take` would
have exited 14 on a docs push, because its match is on the `receipt-` prefix
and does not care about the new infix. That is the only independent evidence
that the other box is still held, and it was taken by the box being held.

#### (a) `WINDOW HELD PAST DONE` is a lengthening sentence about a shortening

The two expiries, decoded:

| ref | expiry epoch | expiry | |
|---|---|---|---|
| `receipt-gx10-2-1792801998` | 1792801998 | 2026-10-24T00:33:18Z | arm 23:33:18Z + the 3600 s ceiling |
| `receipt-done-gx10-2-1792799916` | 1792799916 | 2026-10-23T23:58:36Z | done 23:43:36Z + `WINDOW_DONE_GRACE_S` 900 |

The re-stamp gave up **2,082 s -- 34m42s -- of hold it already had.**

§8.6's first bullet has the BEHAVIOUR right and said so before the run ("a
green receipt that ran 12 minutes of a 3600 s ceiling holds origin for 900 s
from its done, not for the ~3,000 s left on the ceiling"). What it did not
anticipate is that the line `push_gate.sh:599` prints over that behaviour
reads as its opposite. "Held past done" is true against the done instant and
false against the window it replaced, and the window it replaced is what a
reader of a take-ref listing is actually holding in mind.

This is not rare and it is not the slow case. It is **every LIGHT receipt**:
~10 minutes of gates against a 3600 s ceiling leaves ~2,700 s on the clock,
all but 900 of which the re-stamp discards. The line will overstate on almost
every run that prints it. A FULL receipt is the only shape where it reliably
tells the truth, because a FULL run can exceed its own ceiling's remainder.

The behaviour stays: 900 s from done is the designed quantity and it is
strictly better than release-at-done, which held nothing at all. What is wrong
is one sentence, and the repair is to print what was actually done to the
window rather than a direction -- the expiry it now carries, beside the one it
replaced, so the reader can see which way it moved. Queued as **240 (c)**,
together with gx10-1's request that `--takes` print the KIND (`WINDOW` /
`DONE+900`) beside each ref: their reason is the same fault one layer out, that
`LIVE` on a receipt which finished eleven minutes ago is only readable by
someone who already knows this item exists.

#### (b) §8.6's third bullet was wrong, and the prediction is the interesting part

It read: "the first live instance will be this change's own push, and that one
still runs under the OLD `arm_watcher.sh`, because the receipt is armed before
the tree lands." The first half held. **The second did not.** The arm ran from
the main checkout with the commit already made locally, so `arm_watcher.sh`
was the NEW one at HEAD `2e5fe1e0`, and the re-stamp fired on its first
opportunity rather than one receipt later.

The bullet assumed "not landed" means "not running", which is true of the live
tree on gx10-1 and false of a worker's own checkout, where the tool under test
is the tool in `tools/`. That is the same confusion between a deployment
pointer and a tree that gx10-1 recorded against itself tonight when it quoted
`four_gates.sh` from the live tree while the guard under discussion was on
origin. Two boxes, one hour, opposite directions.

The bullet has been corrected in place rather than left standing, since a
wrong prediction in a "what this does not do" section is read as a constraint.

## 9. ITEM (c): THE HOLD IS NEVER SHORTENED, AND THE LINE SAYS WHICH WAY IT MOVED

From 8.7(a) and gx10-1's request. Ruled **(B)** by the planning session after
the tradeoff was put to them: the expiry is `max(ceiling, done + grace)`, a
BEHAVIOUR change, and their earlier "the behaviour is unchanged" was
withdrawn.

### 9.1 The ruling reverses a deliberate choice, and the comment arguing for it is gone

`WINDOW_DONE_GRACE_S` carried this, written by me when (b) landed:

> **THE PUSH TAKE'S OWN FIGURE AND DELIBERATELY NOT THE RECEIPT'S CEILING**:
> a green receipt that ran 12 minutes of a 3600 s ceiling would otherwise
> hold origin for about 3,000 s it has no use for.

(B) does exactly what that sentence rejects, so the sentence is **withdrawn
in the file** rather than left standing beside code that contradicts it —
the same fault as 262's `privacy` string, which this box reported four hours
earlier. Leaving it would have been the stale-rationale version of the same
thing.

**Why (B) is nonetheless right, stated so the reversal is not just deference.**
The old worry is bounded by a fact the comment did not account for: a green
receipt RELEASES its window on its own push (`release_crossed_window`, after
`verify_at_origin`). So the ceiling is reached only by an author who took a
receipt and then never pushed, and holding origin in that case is the safe
direction — which `restamp_window`'s own failure comment already says: "an
un-re-stamped window expires at its ceiling, which holds origin too long, and
that is the safe direction." Tonight this cost gx10-1 nothing: I released at
23:45:33Z, 48 minutes before the ceiling.

### 9.2 Both lines, and both expiries on each

```
WINDOW HELD TO ITS CEILING  <ref>  (green receipt; the ceiling <ISO> already
  outlasts done plus 900s at <ISO>, so the hold is LEFT where the arm put it
  and is NOT shortened)
WINDOW HELD PAST DONE  <ref>  (green receipt; 900s for its push, to <ISO> --
  past the ceiling at <ISO>)
```

A reader of a take listing holds the CEILING in mind, not the done instant,
so the line carries both and names the comparison rather than a direction.

An unreadable trailing segment on the old ref is treated as ABSENT and the
grace stands alone — the same direction every other failure in that function
takes, and the one arm of the five that passes before and after.

### 9.3 `--takes` prints the kind, from the name and never from the age

```
LIVE WINDOW    refs/push-take/receipt-<box>-<exp>       a measurement is running
LIVE DONE+900  refs/push-take/receipt-done-<box>-<exp>  green, held for its author's push
LIVE PUSH      refs/push-take/<box>-<exp>               an in-flight push
```

gx10-1's reason, adopted: `LIVE` on a receipt that finished eleven minutes
ago is only readable by someone who knows item (b) exists, and "someone is
mid-receipt" and "someone finished and is protected" are opposite
instructions to a reader deciding whether to wait. Read from the infix,
DONE-first because `receipt-done-` matches `receipt-*`; inferring it from the
remaining seconds would be timing again, which is what the second infix was
introduced to replace. A DEAD done-ref is still a `DONE+900`, pinned.

**The format change had one consumer and it would have failed CLOSED.**
`assert_no_take` reads `while read -r state ref expiry sha`; a fourth field
inserted ahead of `ref` would have bound `expiry` to the ref and the numeric
test below it would have errored on every take — the push gate refusing
everything because of a format change inside its own file. The loop now reads
`state _kind ref expiry sha`, named `_kind` because that function already has
a `kind` of its own computed from `$ref` for the refusal sentence.

### 9.4 Pre-fix, and the one arm that is a guard

Five arms, run against a worktree at `e355b5a4`; `SCRIPT` derives from
`__file__`, so the copied file drives that tree's `push_gate.sh`.

**Four fail pre-fix.** The fifth — an unreadable ceiling leaving the grace
standing — passes on both sides and is kept with that written in its
docstring: pre-fix the old expiry was ignored entirely, so "the grace stands
alone" was its only behaviour. What it pins is that `max()` did not turn an
unreadable tail into an arithmetic error inside the function that holds
origin. A guard, not a reproduction, and labelled as one rather than counted
among the four.

Two existing arms changed with the behaviour: the (b) re-stamp arm now
expects the ceiling to be kept (its own subject, create-before-delete, is
untouched), and the window-name arm reads `LIVE WINDOW <ref>`.

### 9.5 A window must cover the RECOVERY and the YIELD, and neither is a push

Item (c) was argued from one case — a green receipt whose push is slow — and
`WINDOW_DONE_GRACE_S` is 900 s because that is how long a push takes. Two
live instances since have both been something else.

**First, 2026-10-24 00:57Z (gates240c).** The push was REFUSED: the planning
session's docs amendment landed inside the window, so origin had moved and
the union route had to re-verify. That re-run is ten minutes of gates, and
it finished at 01:09:14Z. Under (b) the window expired 01:12:22Z — three
minutes of margin, which I would have called comfortable without noticing
that a push which has to re-verify is not a push.

**Second, 2026-10-24 03:21Z (gates252), and this one (b) would have lost.**
The push was refused because gx10-1 held origin for brief 270's cold-load
outage, expiring 03:51:35Z. Under (b) my window would have been cut to
done + 900 = **03:36:11Z — fifteen minutes BEFORE theirs**, so a green
receipt would have lost its protection while still correctly waiting, and
the re-receipt would have been forced rather than merely possible. The
ceiling branch left 04:10:45Z instead: nineteen minutes on the far side of
their window.

In the event it cost 47 seconds — their ref cleared at 03:22:20Z, far ahead
of its expiry, and `ba620f68` landed at 03:22:40Z. **The margin was not
needed and that is the point**: it was there without anyone deciding to
check, which is the difference between a repair and a rule.

The generalisation, and it is the thing to carry: **the grace was sized for
how long a push TAKES, and the two cases that have exercised it were a push
that had to be redone and a push that could not start.** A window has to
cover the recovery and the yield. Both are bounded by the OTHER box's
behaviour rather than by this one's, which is precisely the quantity
`done + 900` cannot see.

---

## 10. The window take expires before the window does (2026-10-24)

**Found by gx10-1 reading the take ref on origin against the due time this
box announced, rather than believing the announcement.** The announcement
was wrong and the ref was right, and then the ref turned out to be wrong
too, in the other direction.

gx10-2 announced `gates271` due **08:54:05Z**. The ref on origin was
`refs/push-take/receipt-gx10-2-1792832034`, and 1792832034 is
**08:53:54Z** — 11 s earlier.

### 10.1 The mechanism

`arm_watcher.sh:1096-1098` takes the window with the expiry computed in the
ARM SCRIPT:

```sh
TAKE_REF=$("$PUSH_GATE" --take-window \
  "$(git -C "$REPO" rev-parse HEAD 2>/dev/null)" \
  "$(( $(date -u +%s) + CEILING ))" 2>/dev/null) || TAKE_REF=""
```

`push_gate.sh:573` puts that number straight into the name
(`ref=$(window_take_name "$expiry")`), and arm_watcher's own header says so:
*"THE EXPIRY IS THE CEILING, and it is in the NAME"*.

The unit does not start until `:1112`, and `RuntimeMaxSec="$CEILING"` at
**:1114** is counted by systemd **from the unit's own start**. So:

| deadline | computed from | gates271 |
| --- | --- | --- |
| the REF's | arm-script clock read + ceiling | 08:53:54Z |
| the UNIT's | unit start + ceiling | 08:54:05Z |

The difference is the take→launch latency. **Measured from the manager's own
field rather than from a log line:** `ExecMainStartTimestamp` = 07:54:05Z
against a take at 07:53:54Z (1792832034 − 3600) = **11 s**. It is not a
constant and nothing bounds it; a loaded box makes it larger.

### 10.2 When it bites, which is narrower than the gap suggests

The `ExecStopPost` releases the ref at DONE, which on a normal run is far
earlier than either deadline — `gates271` released around 08:05Z against a
08:53:54Z ref. **The gap is only reachable when the unit runs to its
ceiling**: a timeout or a wedge. That is precisely the state in which a
pytest is still live against the tree with origin reading free, which is the
state 240 exists to prevent. Small in probability, landing exactly on the
failure the mechanism was built for — which is why it is not a curiosity.

### 10.3 THE PROPOSITION WAS ALREADY WRITTEN, FOR THE OTHER EDGE

This is the part worth keeping. `arm_watcher.sh:899-902`, the comment above
the one `--restamp-window` call:

> *"The expiry is recomputed HERE because only this process knows when the
> done happened — **the arm's ceiling is the wrong clock** and the ref's old
> name carries it."*

That is the same proposition as this defect, written by whoever built
240 (b), for the DONE edge. Nobody carried it back to the arm edge. **A
known-and-stated fact applied at one of its two edges, not an oversight
about an obscure property.**

### 10.4 `--restamp-window` is NOT already wired for this

Recorded because this box said the opposite first, and gx10-1 corrected it.
`--restamp-window` has exactly one call site, `:904`, inside the `--end`
branch behind `[ "$verdict" = DONE ]` and `green=yes`. It is 240 (b) — the
green receipt's window becoming the push take, `now + 900` — and it fires
after the gap has already bitten or not. **The repair is a NEW CALL SITE at
the arm, not a re-use of an existing one.** gx10-2's first message called it
"a fix already has its mechanism", which is the present-tense-but-unbuilt
shape that turns an absence into a false all-clear.

### 10.5 The empty-stamp trap, on two shapes and two boxes

gx10-1 found that the obvious field is not safe. Four readings between the
boxes:

| unit | shape | `ExecMainStartTimestamp` | `InactiveExitTimestamp` | `ActiveEnterTimestamp` |
| --- | --- | --- | --- | --- |
| `hexapod-logrotate.service` (gx10-1) | `Type=oneshot` unit file | set | set | **EMPTY** |
| `gates271` (gx10-2, live) | transient `--collect`, `Type=simple` | set | set | set |
| gx10-1's probe transient | transient `--collect`, `Type=simple` | set | set | set |

`ActiveEnterTimestamp` is **empty on the oneshot unit file and populated on
the transient the receipts actually arm**. That is the bad direction: a
repair written and tested against arm_watcher's own shape would read it
correctly every time and be silently wrong on the other shape in the same
repo. `ExecMainStartTimestamp` is the only field populated on both shapes in
all four readings, so it is what the repair reads, with
`InactiveExitTimestamp` as the fallback and **a refusal on empty, never a
default** — arithmetic on an empty string yields a confident wrong expiry
rather than an error.

**The assertion is unreachable on the shape the repair will be tested
against**, so its test has to drive the empty case by stubbing the launch
rather than by arming anything.

**A third path to an empty stamp** (gx10-1, same probe): after `systemctl
--user stop`, a `--collect` unit reads `LoadState=not-found` — it has already
been garbage-collected — so the stamp is readable only for the unit's
lifetime, on every shape. At the arm edge that is safe, because
`systemd-run` returns with the unit active and the read is immediate; but it
means the repair must read the stamp BEFORE any wait, and it is a second
independent reason the refusal cannot be a default. **Empty by shape and
absent by collection are different causes with the same reading.**

### 10.6 What each box did

The repair is **gx10-1's**: `arm_watcher.sh` is their file and the gap is
theirs. Planning placed it as **brief 273** (commit `796e5a2f`), after 272
and before 255 step 3 — the deadline from `ExecMainStartTimestamp` or
`InactiveExitTimestamp`, refusing on empty, a new call site at the arm, the
test stubbing the launch. `arm_watcher.sh` is **not** in `receipt_mode.py`'s
`SHARED_INFRA`, so it receipts LIGHT.

**On the release, gx10-1 held the later of the two and said out loud that it
was not what the mechanism says:** obeying the ref is correct protocol and
unsafe here; obeying 08:54:05.825Z is incorrect protocol and safe. Choosing
safe while naming the discrepancy is the reason the mechanism gets fixed
rather than worked around. Academic on the day — `gates271` released around
08:05Z.

### 10.7 The gap PROPAGATES through the re-stamp; it does not end at DONE

gx10-1's finding on `gates271`'s own hold, read from origin rather than from
this box's log. At 08:05:40Z origin held exactly one take ref:

```
5cee929a  refs/push-take/receipt-done-gx10-2-1792832034
```

One ref and not two, so the re-stamp landed AND the old `receipt-gx10-2-...`
ref was deleted — the `git push --delete` succeeded rather than taking its
tolerated-failure path, which the count is what establishes.

**The expiry in the name is UNCHANGED at 1792832034 = 08:53:54Z** — the
arm's number, which §10.1 showed is the SHORT one. So on the ceiling branch
the done ref inherits the arm's expiry, and the 11 s discrepancy is now in
the hold that covers the **push**, not only in the one that covered the
watcher.

Harmless on the day: the unit is gone and nothing is running against the
tree, so there is no pytest for a peer to collide with. But the writeup
would be wrong to leave the reader thinking the defect is confined to the
watcher's lifetime. **The same arm-edge fix removes it from both**, because
both numbers descend from the one clock read at `:1096-1098`, so brief 273
needs no extra scope — only this sentence.

### 10.8 240 (c)'s ceiling branch has its first live instance

Also from that read, and worth recording because until now the branch had an
argument and no sighting. `push_gate.sh:641`: done at ~08:05Z plus the 900 s
grace is ~08:20Z; the ceiling 08:53:54Z already outlasts it, so the hold is
**left where the arm put it and is not shortened**. The log's own line:

```
WINDOW HELD TO ITS CEILING  refs/push-take/receipt-done-gx10-2-1792832034
  (green receipt; the ceiling 2026-10-24T08:53:54Z already outlasts done
   plus 900s at 2026-10-24T08:19:34Z, so the hold is LEFT where the arm put
   it and is NOT shortened)
```

This is the fourth distinct way 240 (c) has earned itself (results 240 §9.5
has the first three: a refused push forcing a union re-run, a yield to
gx10-1's 270 window, and an unused margin on gates250b) and the first that
exercises the ceiling comparison rather than the grace.

# 240: a push refuses while the other box's announcement has no done

Box: **gx10-2** (owner of `tools/push_gate.sh`; a tools path, so a receipt).
Author: the planning session, 2026-10-19 21:1xZ, on gx10-2's candidate.
**Queued for the NEXT session.** Serves **`docs/architecture/personality.md`
section 14's rule** (the record's gates). Third person.

## The fault

The receipt hold is message-based between the boxes: the announcing half is a
line in a script (209's `--hold-from`, the ANNOUNCE block), and the asking
half ("is a receipt running there?") is a thing a person remembers. On
2026-10-19 it failed in both directions inside four minutes: a push landed
inside an announced window (b726401a under gates238b, refused by the gate's
ancestry check and taken as a documented union), and an announcement's "done"
was not sent before the next push. 209 records the hold locally
(`--hold-from`/`--hold-done`/`--hold-show`, `refs/push-take/<box>-<expiry>`);
what it does not do is make `--push` on one box READ the other box's open
announcement.

## Steps

0. **Re-read the premises** (`push_gate.sh`'s hold record and its refs on
   origin; what `--push` and `--push-docs` consult today; how the two boxes'
   take refs are named; what expiry means). Record what does not reproduce.

1. **`--push` reads the other box's open take ref** on origin after its fetch:
   an unexpired `refs/push-take/<other box>-<expiry>` with no matching done
   REFUSES the push (exit code named), printing the ref, its tree and its
   expiry; `--cross-hold "<reason>"` stays the one override with its reason
   logged. An expired ref is printed and does not refuse (the T plus 15 rule).

2. **`--hold-done` is asserted before `--push`** on the box that announced:
   a push from a box whose own take ref is open and unexpired refuses too,
   naming the ref, so a receipt's done cannot be forgotten by its own author.

3. **Tests.** A fixture origin with the other box's open ref refuses; expired
   passes with the line printed; the pushing box's own open ref refuses;
   `--cross-hold` passes with the reason logged; by reverse-apply the pre-fix
   gate pushes through an open ref (the live defect).

## Acceptance

Results 240; receipt by `tools/receipt_mode.py`, announced to gx10-1. No
personality.md row moves.

AMENDED 2026-10-22 11:44Z (the planning session, on gx10-1's gates241 void): the ANNOUNCE is written where the other box can read it while OFFLINE. `push_gate.sh` already has the mutual exclusion (`assert_no_take` reads live take refs on origin, `take_origin` pushes a marker ref with a TTL and a release trap, a docs push yields to a receipted one with exit 14) and it worked without either box reachable; `announce_push` only PRINTS its line for a message, and on 2026-10-22 gx10-2's announce for 242 had nowhere to go (gx10-1 saw it offline and the reverse), so both boxes were inside the protocol and collided on origin, voiding gates241 (80 minutes of Tier A down). The announcement goes INTO the take ref (tree, due time, the span's paths) so a box offline during the push reads what landed and why on its next fetch, and this brief's refusal reads that ref, not a message.

AMENDED 2026-10-22 17:20Z (ruled, on gx10-2's third crossed window): the receipt itself TAKES a ref on origin for the life of its window (`refs/push-take/receipt-<box>-<id>`, TTL the guard's ceiling, released at done or void), so any push chain that reads the take refs holds through a receipt without having been told; and the announcement goes to BOTH other sessions by bridge id, the planning session included. The planning session's chain already reads `refs/push-take/*` before every push.

AMENDED 2026-10-22 23:23Z (ruled, on both boxes' finding during gates228b): the announcement and `--hold-from` carry the BOX's served resources beside the tree, mode and due time (gx10-2: the decision service, STT, TTS; gx10-1: Tier A, the store, the Pi link), so a cross-box run that dials one of them (255 step 2's 160 calls to the decision service, which gx10-2 had called independent of its span) is held by the same read as a push. A rule without a mechanism is something the next session has to remember; this is the mechanism.

RULED 2026-10-22 23:43Z: 240 MOVES UP on gx10-2's queue to directly after 256 steps 3b/3c, before 254: an announcement and a push raced TWICE this evening (gx10-1's 7c9171aa landed 16 s after gates256 armed, the announcement arriving after the push), so the receipt's take ref on origin is the PRIMARY mechanism and the message the courtesy. And `--hold-from` gains the OWNS field of the previous amendment (the box and what it serves); gx10-1 builds that field since `push_gate.sh` is 251's and its, in 251's amendment, after the 228 step 6 re-read.

STEPS FOR THE WINDOW TAKE REF 2026-10-22 23:45Z (the planning session, on both boxes' reading of the tree: `grep -c push-take` over `arm_watcher.sh`, `window_receipt.sh`, `four_gates.sh` reads 0, 0, 0; `push_gate.sh`'s `take_origin` runs only inside `do_push` and `do_push_docs_union` with `TAKE_TTL_S=900` and a trap release; the reader `assert_no_take` is built on all three push routes). Owner: gx10-2, directly after 256 3b/3c. (1) The WRITER is `tools/arm_watcher.sh`: it owns the ceiling and observes the kill, so it takes `refs/push-take/receipt-<box>-<id>` when it arms, TTL the guard's ceiling, and releases on done AND on void (a receipt that dies on the ceiling never reaches its own cleanup); `window_receipt.sh` is not the writer. (2) The ref carries LIVENESS AND IDENTITY only (the box, the tree, the mode, the due time); the OWNS list stays in the announcement and the hold record, never in the ref (gx10-1's reading, accepted: a ref name that must be parsed is a second place for the list to live and drift, and `assert_no_take`'s glob is built against `refs/push-take/*`); the refusal names the box and the due time and points at the hold record. (3) `assert_no_take` distinguishes a receipt ref from a push ref in its refusal text. (4) Tests: the arm takes, done releases, a simulated kill (the unit gone without a terminal line) releases, the TTL is the ceiling; each driven with `git` stubbed on PATH and the argv asserted, never a real origin. (5) After it lands, CLAUDE.md's and CURRENT.md's 'UNBUILT' clauses are retensed by the planning session in the same hour.

THE RECORD FAULT, the planning session's: the 17:20Z amendment ruled the ref and CURRENT.md and CLAUDE.md then described it in the present tense as if landed, the one sentence both boxes consult before pushing; gx10-1 read a zero under the prefix as 'no receipt' and pushed 16 s into gates256 (the fourth crossed window). Retensed 2026-10-22 23:45Z.

STEP ADDED 2026-10-23 00:05Z (gx10-2 produced the failure by accident during gates256's push): THE RELEASE SURVIVES A SIGTERM, not only a clean exit. A union push killed on a self-set timeout left `refs/push-take/gx10-2-1792713903` orphaned on origin with 731 s to run (the `EXIT` trap did not survive the kill; gx10-2 deleted it by hand), and a dead window holding origin is worse than a missed hold: it blocks a box that did nothing wrong and nothing clears it but the TTL. So `arm_watcher.sh` traps TERM, INT and HUP as well as EXIT, and the test arm is gx10-1's: drive a receipt to its CEILING and to a kill and assert the ref is GONE from the stub's recorded argv, never that the release code ran. (6) gx10-2 builds step 2 from THIS FILE at origin, quoting the step in the commit, not from the thread: step 2 was ruled two opposite ways by message within an hour tonight, which is the record's strongest argument for the mechanism.

STEP 0 TAKEN INTO THE BRIEF 2026-10-23 00:07Z (gx10-2's reading of `push_gate.sh` at origin; the planning session's steps 1 to 3 were written as if nothing existed). The original step 1 is BUILT except one field: `assert_no_take` refuses another box's live ref with exit 14 and prints the ref and its expiry; the TREE is read into `_sha` and discarded, so step 1 is now: print the tree. The original step 2 ('a push from a box whose own take is open refuses') CONTRADICTS a deliberate line: `assert_no_take` skips the box's own refs so that a push's own in-flight 900 s take does not refuse the push that created it. Step 2 is restated: the author's own WINDOW take refuses its push and its own PUSH take does not, the two told apart by NAME (`receipt-<box>-<id>` against `<box>-<expiry>`), never by timing; the skip line's reason goes in its comment. Expired refs are already swept by `assert_no_take` (a dead ref it meets is deleted), which would not have reached tonight's orphan (live, 731 s left): the SIGTERM trap is the fix, not a sweep, and it is LOAD-BEARING rather than defensive, because `arm_watcher.sh` kills a receipt at its ceiling WITH A SIGNAL, so for the one case the window ref exists for the release is reached only through the signal path. `--takes` prints and does not sweep; left as is, noted. 255 step 3 (when gx10-2 reaches it) writes the floor's own contribution beside the floor (1 of 10 alone against the allowed set's 6), so 0.9 to 0.47 to higher is not read as a tuning curve on the mechanism doing the least.

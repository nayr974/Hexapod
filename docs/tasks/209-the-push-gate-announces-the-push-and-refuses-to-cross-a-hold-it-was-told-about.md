# Task 209: the push gate announces the push and refuses to cross a hold it was told about (gx10-2, small; after 208, before 207)

Box: gx10-2 (`tools/push_gate.sh`, `tests/test_push_gate.py`, one small tracked
helper if the record of the last announcement wants one). Results:
`docs/results/209-the-push-gate-announces-the-push-and-refuses-to-cross-a-hold-it-was-told-about.md`.
Author: the planning session, 2026-10-16, on both boxes' ask.
**Serves: none** (push tooling; no behaviour of the robot).

## Why (both boxes, 2026-10-16 16:xxZ)

The inter-box rule since 2026-10-03 is that a receipt is announced to the other
box per run with its tree and due time, and the other box holds pushes until
"done" or the ceiling. On 2026-10-15 the rule gained "every push that moves
origin, not only a code push", and on 2026-10-16 both boxes agreed to it in one
hour and each broke it within minutes of agreeing (gx10-2 first, by its own
account). A rule two sessions can recite and still break wants a tool (the
2026-10-15 rule: a repair that removes the chance to forget outranks a fourth
statement). The gate already computes the outgoing span in `do_push`
(`push_gate.sh:336`), `do_push_docs_union` (`:353`) and `do_push_docs` (`:372`),
so the announcement is a print of what it already knows, and the refusal is a
read of what the operator was last told.

## Ruling (the planning session's)

- The source of truth for a hold stays the MESSAGE between the boxes; the
  planning session is not in that loop and this gate does not read origin for
  one. What the gate reads is a LOCAL record of the last announcement this box
  received: one small file under `~/.local/state/hexapod/` (never the worktree,
  never `bench/`) holding the peer's tree, mode, start and due time, written by
  the operator in one tracked command when the message arrives
  (`tools/push_gate.sh --hold-from "<tree> <mode> <due ISO>"` or a sibling
  helper; the worker chooses) and cleared by the same route on "done" or by the
  due time plus 15 minutes passing. Writing it is the one hand step and it
  replaces the hand step of remembering.
- Every route that moves origin prints, BEFORE the push, the announcement line
  the operator sends verbatim: the box, the route, the span's path count and
  mode, the tree id, the time. The operator's job becomes copying a line.
- Every route that moves origin REFUSES, before the push, when the local record
  holds an unexpired hold, naming the hold and its due time; `--cross-hold
  "<reason>"` overrides with the reason printed and kept in the receipt log,
  for the case where the other box has said "done" by voice and the record was
  not cleared. The refusal is an exit code the chain tests, never a printed
  line the chain continues past.
- No change to what a hold means or to the receipt's own announcement; this is
  the operator's half made mechanical.
- **ADDED 2026-10-16 19:4xZ, the third element (both boxes' finding, three
  measured cases in one evening).** A refusal alone makes the race fair in one
  direction only. The union route makes a RECEIPTED CODE PUSH STARVABLE: it
  re-runs ruff, shadow-lint over 612 files and record-check (two to four
  minutes) and then asserts origin is still an ancestor, while a docs push
  needs no receipt and retries at no cost; with three writers on origin the
  quiet writer loses, and a retry buys another lint's exposure (gx10-1's stage 4
  push rejected twice at exit 8, 19:1xZ to 19:3xZ, by a planning docs push and
  a gx10-2 docs push, the latter started before the hold request and not
  stoppable because its captured pid was a `pgrep -f` match on the waiter's own
  command line). An announcement cannot reach a session already mid-push, and
  the planning session is outside the two-box loop by construction. So the gate
  gains a way for a holder to TAKE origin for the length of one push, with the
  asymmetry in the gate's rules and not in anyone's judgement: a receipted code
  push outranks a docs push, because a docs push can be retaken for nothing and
  a receipted one cannot. The worker designs the take (a short-lived marker all
  three writers' gates honour, or a retry order that yields to a receipted
  span; it names which and why) and states plainly what the record cannot see.
  The planning session's own half, standing from tonight: its records are
  batched into fewer pushes, and it holds origin on request.

## Steps

1. The record's shape, writer and expiry, with a test that an expired hold does
   not refuse and an unexpired one does, driven through the entry point.
2. The announcement print on all three routes, asserted by an arm per route
   against a bare origin (the 203 harness's shape), with the span figures read
   from the arm's own commit and not retyped.
3. The refusal on all three routes with the record present, and the override
   with its reason in the log; the reverse-apply showing the pre-209 gate
   pushing through a live hold record.
4. CLAUDE.md's 2026-10-15 announcement rule gains one dated line naming this
   tool as how it is now done (the planning session writes it at the landing;
   the worker names the line it wants in the results).

## Acceptance

Results 209 with the arms, the reverse-apply and the receipt in the classifier's
mode (FULL expected: the push gate is shared infrastructure). Report once at
done. Order on gx10-2: 206's receipt and push, 208, 209, 207, 199.

LANDED ON ORIGIN 2026-10-18 23:43Z (gx10-2): 7e15d0b3 (the hold record, the announce line, the refusal at exit 7 with `--cross-hold`, the push-take ref) and b5986ff4 (the expiry arms stamped in the gate's own clock domain after gates221c went red at every clock offset), in one span with 221 and the `four_gates.sh` import-site guard (a85b8602, 209's rider, results 209 section 11); gates221d FULL green. The take covers the two boxes; the planning session's pushes take no gate and are held by its own hand.

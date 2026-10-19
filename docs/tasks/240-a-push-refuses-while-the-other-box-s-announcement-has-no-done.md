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

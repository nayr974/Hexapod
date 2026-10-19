# 238: the briefing uses the newest digest, whatever its age

Box: **gx10-2** (mind code; no unit on gx10-2 imports it); **gx10-1** publishes
at its next gated brain restart. Author: the planning session, 2026-10-19
17:3xZ, on RYAN-DECISIONS 96 (Ryan: "the last successful is fine, no matter how
old. I might go on vacation for a week, that doesn't mean what's there is
wrong"). Serves **`docs/architecture/personality.md` section 9** (the briefing)
and section 7.1 (the tiers of context) and section 14's rule. Third person.

## The fault

223's interest frame reads the night's digest through `Digest.of`, whose guard
(`mind/digest.py:243`, verify in the hour) returns an EMPTY digest unless the
stored `mind.becoming` row's `date` equals the day asked for. So on any morning
whose nightly failed or did not run, the frame's richest source is silently
absent and the block fills from the people record alone (results 223 section 7
measured exactly that over 2026-10-17 to 19). Ryan's ruling: the newest
successful digest is what the robot knows of him, whatever its age; a week
away does not make it wrong.

## Steps

0. **Re-read the premises** (`Digest.of` and every caller; which callers NEED
   today's digest by date, the nightly's own integration legs among them, and
   must keep the guard; which is the frame's reader). Record any line that does
   not reproduce.

1. **The frame's reader takes the newest digest regardless of date**, through
   its own entry point beside `Digest.of` (not by loosening the guard the
   nightly legs rely on), and the frame carries the digest's DATE where it
   renders anything from it, so the model and a reader know how old the day it
   is drawing on is. No age limit. An absent digest (no row ever) stays absent.

2. **Tests.** A `mind.becoming` row dated seven days before the frame's day is
   used and its date carried; today's row is used when present (the newer
   wins); no row leaves the frame as today; by reverse-apply the pre-fix frame
   on the seven-day fixture reads the empty digest (the live defect); and the
   nightly legs' date-exact reads are unchanged (an arm through `Digest.of`
   with a stale row still returns empty).

## Acceptance

Results 238; receipt by `tools/receipt_mode.py` (mind: LIGHT), announced to
gx10-1; the 9 audit row annotated in the same push as the code (the planning
session's prose line at the landing). Order on gx10-2: after 226, before 234
(a one-knob change); 96's ruling is the whole specification.

LANDED AND DONE 2026-10-19 20:06Z (gx10-2, read from origin at the 20:05Z check-in): code and results 238 with the 9 audit row at db60804b (19:55Z); live at gx10-1's next gated brain restart with 226.

DONE REPORT 2026-10-19 21:03Z (gx10-2): gates238b LIGHT green on tree b9904c19 (19:44:38Z to 19:54:13Z, 9,660 passed plus 14 skipped, reconciled against gates235u's 9,645 plus 16 as +13 arms and the two tokenizer cases); the push refused first (the planning session's b726401a landed during the gates, exit 5 on ancestry), the union taken under the documented docs-only narrowing (`make lint` on the union, both mind files sha256-identical at origin). `Digest.newest` beside `Digest.of`, the nightly legs' date-exact read kept and pinned by the arm asserting nothing moved; no age limit, pinned at 1, 7, 30 and 365 days; the digest's date travels with every line it produced; reverse-apply 8 of 13 red.

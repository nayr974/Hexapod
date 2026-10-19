# 236: one spelling for the tracker rung

**WITHDRAWN 2026-10-19 11:53Z, minutes after it was numbered, on gx10-2's retraction verified
at the writer.** Not a live defect. `frame_who` reads the frame's own `who` FIRST
and returns it unchanged, so `id:`, `anon:` and `tr:` all pass through in
perception's spelling (`gaze.py:1064` writes `who=entity.key`, placed on the frame
at `:490`); the `track:` ladder runs only for a frame carrying NO `who`, an older
perception's, a deliberate and documented legacy path pinned by
`tests/rules/test_social_gaze_policy.py:831`. And `3cf370a4` did not introduce the
spelling: `track:` was in its parent (3 hits) and dates from `0365c8fd`
(2026-09-30); the provenance sentence below is false. The guard this brief
proposed (the two spellings held equal) would have broken a working path. The
census's 12 `track:` rows against 0 `anon:` is 224's zero live exposure showing
through (no keyed frame has run yet, the body off), not a broken contract. The
planning session numbered a brief on a claim it did not open the function for; the
file stays as the record of that. Nothing below is to be built.

Box: **gx10-2** (brain code; a half-hour change). Author: the planning session,
2026-10-19 (the author line first read '12:0xZ', a typed stamp; the commit that numbered it is cfc5fb7c at 11:5xZ and the withdrawal at 11:54Z, both from the clock), on gx10-2's read confirmed by gx10-1's census. Serves
**`docs/architecture/personality.md` section 3.1** (the gaze policy: the person
the head follows is named by perception's own roster key) and section 14's
rule. Third person.

## The fault, measured

`brain/body/gaze_policy.py:441` spells the tracker rung `TRACK_WHO_PREFIX =
"track:"`; perception spells it `tr:` (`perception/people.py:414` `TRACK_RUNG =
"tr:"`, `:588` `return f"tr:{track.track_id}"`). gx10-1's all-time pose-row
census: `who` prefixes `id:` 28,760, `track:` 12, `anon:` 0 ever, against
person-row keys `id:` 16,528, `anon:` 2,177, `tr:` 1,072. An exact join on the
tracker rung is a clean zero for ever. The provenance: CLAUDE.md records
`3cf370a4` as the repair for `frame_who` returning bare `'Ryan'` where `Follow`
carried `'id:Ryan'` (the fault that froze `passed` at 22 while `dropped` climbed
to 8,429); that commit moved `frame_who` into roster-key space, got the `id:`
rung right, and INVENTED the tracker rung's spelling instead of reading
perception's. A fix for a namespace mismatch shipped a second namespace mismatch
one rung down. 224's `who` on the frame (perception's own key) now carries the
right spelling on every frame from a perception that has it, so the fault is
live only on the fallback ladder for an older frame and in every reader that
joins pose rows to person rows by the `track:` prefix.

## Steps

0. **Re-read the premises** (every spelling of the tracker rung across
   `brain/`, `perception/`, `tests/` and `docs/contracts/`, by grep for both
   forms with the counts; every reader that joins on it). Record what does not
   reproduce.

1. **One owner.** The rung spellings (`id:`, `anon:`, `tr:`) live in one place
   both packages import (the pattern `PERCEPTION_ROOM_HEARTBEAT_S` already
   uses; `row_keys`' deliberate duplicate pair held equal by
   `test_the_two_keys_modules_agree` is the fallback if a shared import is not
   available across the two packages), and `frame_who`'s fallback ladder spells
   `tr:` from it.

2. **The pose rows already written are not rewritten**; a reader that joins on
   the rung accepts both spellings for rows older than the landing, by a cut
   date written beside the join, and results 236 records the 12 `track:` rows
   as the pre-landing population.

3. **Tests.** The two packages' spellings asserted equal by import, not by
   literal; `frame_who` on an older frame with a track id and no `who` yields
   `tr:<id>`; by reverse-apply the pre-fix ladder yields `track:<id>` (the live
   defect, asserted).

## Acceptance

Results 236 with the census and the reverse-apply red; receipt by
`tools/receipt_mode.py`, announced to gx10-1; the 3.1 audit row annotated in
the same push (the planning session's prose line at the landing). Order on
gx10-2: after 226, before 234.

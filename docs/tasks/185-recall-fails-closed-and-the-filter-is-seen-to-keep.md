# Task 185: recall's exclusion fails closed, and the utterance filter is seen to keep (gx10-1)

Box: gx10-1 (`brain/` recall, `mind/residents.py`; a worktree with both `uv`
guards and the `__file__` assertion; publish by a gated brain restart, grid
consulted). Results:
`docs/results/185-recall-fails-closed-and-the-filter-is-seen-to-keep.md`.
Author: the planning session, 2026-10-15. **Serves
`docs/architecture/personality.md` sections 7.2 and 8** (the private-session
exclusion; the echo firewall); it moves no audit row unless a read changes
one, and adds the two checks' results to the 7.2 and 8 notes.

## Why (results 184, gx10-1, 2026-10-15)

1. `recall.py:316-320` scopes the merged hit set to one `session_id` once, and
   `:319` reads `if session_id is not None`: any caller passing None removes
   the exclusion wholesale, so the inner life's hidden session (`reachy-iv`)
   would surface in his conversation through one careless caller. The
   exclusion holds today by scope, not by name, with no allowlist and no
   hidden-session flag. A privacy firewall that an absent argument switches
   off is the `_flag` denylist shape in a privacy rule.
2. `residents.py:187`'s `mine_utterances` filter was measured dropping 0 of 3
   robot-source rows, and no window exists where his rows were KEPT and no
   test drives a `social`-source row through it: a check never seen to fail,
   and never seen to pass either.

## Steps

1. **Recall fails closed.** A `session_id` of None at the scoping line is
   refused (raise, or return nothing, with one WARNING and a counter row
   `recall.unscoped_refused` a census can read; state which and why), never
   an unscoped pool. Every production caller is enumerated by following the
   calls (not a grep for the name) and shown to pass a session; a caller that
   legitimately wants cross-session recall is a finding, not a default.
   Fixtures: a store holding rows from `reachy` and `reachy-iv`, the call
   with each session returning only its own rows, the call with None refused;
   reverse-apply shows the None call returning both sessions' rows.
2. **The filter is seen to keep and to drop.** A test drives
   `mine_utterances` with his `voice` row (kept), a `social` row (dropped), an
   `overheard` row (dropped or kept as the design says; name the design line)
   and a NULL-source row (the robot's unlabelled paths, 163's finding:
   dropped), asserting the kept set exactly. Then one live read over a window
   that holds his turns: kept N of M by source, with the query.
3. **Publish** with a gated brain restart (quiet gate bare, `$?` next line,
   `job_grid` consulted); the step line reads the counter's presence after.

## Constraints

The usual refusals in this brief's own text for any agent: no `SELECT json`,
keys by name; `-m "not live"`; the store at `~/.local/share/hexapod/`; environ
reads one name; nothing on the Pi.

## Acceptance

Results 185 with the caller enumeration, the two tests' reverse-apply, the
live kept-by-source read with its query, the restart's step line. Report once
at done.

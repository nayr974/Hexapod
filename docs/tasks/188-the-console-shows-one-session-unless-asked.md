# Task 188: the console shows one session unless asked (gx10-1, before 174)

Box: gx10-1 (`brain/src/brain/console/api.py`, `console/index.html`; publish
by a gated brain restart, grid consulted, the nightly and briefing fires
respected). Results:
`docs/results/188-the-console-shows-one-session-unless-asked.md`. Author:
the planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
sections 11 and 7.2** (the console watches the mind; the hidden session is
private); it updates the 11 row's note.

## Why (gx10-1, 2026-10-15 15:29Z)

Ryan saw the inner life's frame line in his conversation view three times
in a row. There is no inner-life panel (zero hits for `inner_life`,
`inner-life`, `innerLife`, `reachy-iv` in `console/index.html` and
`brain/src/brain/console/`); the chat panel is not rendering `reachy-iv` on
purpose either. `api.py:1138-1143`'s `turns` endpoint applies a session
`WHERE` only `if params.get("session")`, and all four call sites in
`index.html` (`:1436`, `:2796`, `:2797`, `:4281`) pass none, so every turns
surface renders ALL sessions and the hidden session's rows interleave with
his conversation. The store is right (24 `reachy-iv` rows today, nothing
written to `reachy`); the leak is read-side. It is the identical shape to
`recall.py:319`, fixed by 185 four hours earlier: an optional session filter
whose absence means everything. 185 enumerated recall's callers and not the
class. `api.py:1122` has the same shape on a second endpoint; `:1264` and
`:1272` pass `session` through optionally too.

## Steps

1. **Enumerate the class** by AST over `brain/src/brain/console/`: every
   handler that reads a `session` parameter and every store read it feeds;
   the table is the results file's first section, with the four known sites
   and whatever else it finds.
2. **Default to the conversation.** A missing `session` means the
   conversational session (the one the voice path writes, read from the
   gateway's config, never a literal), never unfiltered. A caller that wants
   another session names it; a caller that wants all sessions says
   `session=all` explicitly, and the page shows which it is showing. The
   hidden session is rendered only when named, never by default, on every
   surface the class table lists.
3. **The page.** The four call sites pass the session they mean; the
   conversation view shows the conversational session; if a view of the
   inner life is wanted it is a separate, named view (not built here unless
   it is one block of existing markup; say which).
4. **Tests by calling the writer**: a store with rows on `reachy` and
   `reachy-iv`; each endpoint without a session returns only `reachy` rows
   (count asserted, and asserted non-zero so the filter is seen to keep);
   with `session=reachy-iv` returns only those; with `session=all` both;
   reverse-apply shows the leak. A test over the page's `api(` calls asserts
   each names its session or `all`.
5. **Publish** by a gated brain restart (the console lives in the brain
   unit), grid consulted with 187's limit in mind (a CLEAR inside the
   nightly is known false until 187 lands); the step line's span from the
   previous restart's tree. If 186 is still unpublished, one restart carries
   both and names both from the diff.

## Constraints

Worktree with both `uv` guards and the `__file__` assertion; `-m "not
live"`; no `SELECT json`; rows carry counts; the usual refusals.

## Acceptance

Results 188 with the class table, the tests' reverse-apply, the restart's
step line and the 11 row's note. Report once at done.

# Task 191: the inner life shows in the chat, collapsed by default (gx10-1, after 190)

Box: gx10-1 (`brain/src/brain/console/`, `console/index.html`; publish by a
gated brain restart). Results:
`docs/results/191-the-inner-life-in-the-chat-collapsed.md`. Author: the
planning session, 2026-10-15. **Serves `docs/architecture/personality.md`
sections 11 and 4.1** (the console watches the mind work; the inner life is
reviewable); it updates the 11 row's note. Ruled by Ryan, RYAN-DECISIONS 75,
verbatim: "the inner voice should be visible elsewhere in the console for
review, or maybe in the chat but a minimized by default that could be
expanded."

## What

After 188 the conversation view shows his session only. The inner life's
passes (session `reachy-iv`: the frame line as the `user` row, the pass's
output as the `assistant` row, both the robot's own words, never his) come
back into the conversation view as COLLAPSED entries in time order: one line
per pass reading the trigger kind and the effect counts (for example "inner
life, conversation ended: 1 note, 1 feeling, 1 question", from the
`mind.inner_life` row's counts, never a guess), expandable to the pass's two
rows. Collapsed is the default on every load; the expanded state is a
per-viewer convenience (localStorage, wrapped), never shared state. The live
stream delivers them the same way: a pass arriving renders collapsed.

## Steps

0. **The live stream is scoped on the SERVER.** 188 scoped the SSE path in the
   browser only: `events.py:420-422`'s `store_tap` still publishes the newest
   `turns` row whole (`session_id` and `text`) to a bus that `/events`
   (`api.py:2256`) streams unfiltered to any authorised client, and
   `console/index.html:1359-1392` drops what does not match after it has
   crossed the wire (gx10-1, 188's publish read). The server tags each event
   with its session and `/events` delivers to a subscriber only the sessions
   its scope names (the conversation by default, the inner life's session by
   name for this view, `all` only when asked); the page's client-side drop
   becomes a belt, not the filter. Test: a subscriber scoped to the
   conversation receives no `reachy-iv` event when one is written, asserted
   at the socket, not in the page.
1. **Data.** The conversation view asks for `session=conversation` plus the
   inner life's session by name (from `cfg`, the proposer-session setting,
   never a literal) through 188's `_session_scope`; the page never widens to
   `all`. The two streams are merged by `ts`. The pass's row id pairs its two
   turns with its `mind.inner_life` row (by `run_id`), and the collapsed line
   is built from that row's counts.
2. **Render.** A collapsed entry is one line with a disclosure control; the
   expanded form shows the frame line and the output as they are stored,
   marked as the robot's own session. Rendered against the EMPTY store (no
   passes), a store with passes only, and a mixed one; the placeholder row
   is not counted as a row.
3. **Tests by calling the writers**: rows written through the turn path and
   the inner life's `_row`; the merged order asserted; the collapsed line's
   counts asserted equal to the row's; the default-collapsed state asserted
   on a fresh load; a mutant that renders expanded by default caught.
4. **Publish** with a gated restart (grid consulted; span from the previous
   restart's tree); first look read: the newest pass collapsed, expand works,
   nothing of his session changes.

## Out of scope

A separate inner-life page (he preferred the chat); any change to what the
inner life writes (189).

## Acceptance

Results 191 with the three renders, the tests' reverse-apply, the restart's
step line and the 11 note. Report once at done.

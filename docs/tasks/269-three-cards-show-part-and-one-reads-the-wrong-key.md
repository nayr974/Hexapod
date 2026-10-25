# 269: three cards show part of what is there, and one reads the wrong key

**Serves `docs/architecture/personality.md` section 11** (the console's
per-faculty views; row 11 moves with the landing, gx10-2 moves it). Box: gx10-2
(console and brain console API, worktree). Results:
`docs/results/269-three-cards-show-part-and-one-reads-the-wrong-key.md`.
Receipt by the classifier, mode as it falls, the reason line quoted in results.
Publish is gx10-1's at its next gated restart.

## Why

Results 268 (gx10-1, 2026-10-24 03:05Z, 83 cards censused, every item-holding
card lists): three places show Ryan part of what is there without saying so,
and one brain reader disagrees with its writer on a key name so a list reads
empty while the store holds ten rows. Line numbers are from tree 79e74949;
verify each by name before editing.

## Steps

1. `brain/src/brain/console/mind_views.py:296` reads
   `state.get("mind.route_intents_durable").get("rows")`; the writer
   (`context/self_block.py:357`, read back at `:366`) spells the member
   `intents`. Reader and writer share the key as one constant exported by the
   writer; the test builds the row by calling the writer and asserts the ten
   expired intents reach the console's `expired` table, red on the pre-fix
   code first. All three intents tables are checked, not the one that showed.
2. The Reverie card reads `/api/mind/domain/reverie` (all 36 in one read)
   instead of filtering the paged curiosity route; its footer's denominator is
   the domain's own count, asserted against a store seeded by arming reveries
   through the writer.
3. The curiosity page under Think either pages by `offset` through the items
   route or states its cap on the page; a card that shows a page says
   "newest N of M" with M the population.
4. `n` means two things across the console: the POPULATION on
   `/api/mind/curiosities/items` and `/api/mind/domain/*`, the PAGE on
   `/api/perception/objects` and `/api/turns|runs|ledger|state/entities`. Ruling:
   every list route answers with `returned` (the page) and `total` (the
   population, `null` when the route cannot know it, beside the cap that
   bounds the scan, `OBJECT_SCAN` disclosed by name and value); `n` is removed
   or kept as an alias of exactly one of them, the same one everywhere, pinned
   by a contract test over `CONTRACT_ROUTES`; the cards render the denominator
   from `total` and say "of an unknown total" when null. A count whose meaning
   changes is renamed (CLAUDE.md, the suite-count rule).
5. Tests per step as named; the empty store rendered; 401 before any read.
6. Results: each card before and after with the route's answer, the receipt
   reason line; row 11 moved.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no turn
to the robot's live session; the brain's live store is not read from gx10-2;
counts and field names by default (decision 107); receipt hold announced one
line; report once at DONE in the fixed shape.

## AMENDMENT 2026-10-25 07:01Z: STEP 7, A PIN WHOSE VERDICT DEPENDS ON THE BOX (gx10-1's finding, 2026-10-25; gx10-2's fix, AHEAD of 281's remaining steps, LIGHT as the classifier reads it)

`tests/contract/test_269_every_list_route_says_returned_and_total.py::test_every_contract_route_was_either_reached_or_named` is RED on origin/main on gx10-1 (clean worktree at b326d2da, exit 1) and green on gx10-2: `NOT_REACHED` names `/api/perception/faces.json` as a 503, and on the box where the live perception unit rewrites `/run/user/1000/hexapod/faces.json` the route answers 200, so the stale-entry check fires. The arm reads a live unit's file through the route; the fixture must not. Step 7 (gx10-2): the console fixture takes the faces index path as a `tmp_path` parameter (CLAUDE.md: every path a test factory can write is a `tmp_path` parameter) so the route's answer is the fixture's on every box, the entry then correct everywhere; the pre-fix arm is driven with a planted file and seen to fail; no edit to `NOT_REACHED` to make one box green. 274's receipt on gx10-1 waits on this landing, so it goes first.

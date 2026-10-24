# 277: an object earns a curiosity only when it is new

**Serves `docs/architecture/personality.md` section 6** (6.2 Curiosity, "a
new object, a changed activity"; rows 3.5 and 6.2 move with the landing,
gx10-2 moves them, the planning session re-tenses the prose). Box: gx10-2
(`brain/`, worktree). Results:
`docs/results/277-an-object-earns-a-curiosity-only-when-it-is-new.md`. Receipt
by the classifier, mode as it falls, the reason line quoted in results. Ahead
of 269: Ryan's ask.

## Ryan's words (RYAN-DECISIONS 111, 2026-10-24, his own session)

"what's the purpose of the object curiosities? they seem like noise" and, on
the choice between narrowing the writer to the design and dropping object
curiosities: "Narrow the writer for now."

## What the code does today (planning session's read, 2026-10-24; verify)

`social/moment.py` `interesting_view` (~635-690) returns `("object", label)`
when an object KEY is absent from the previous `room_now` payload and its
`bearing_deg` is within `VIEW_NEAR_DEG`; `_note_view` (~1513) then arms
`curiosity.view.object.<label-slug>` through `mind.residents.arm_curiosity`
with the question "What changed about <label>?", refractory
`EXPLORE_PERIOD_S[1] * EXPLORE_SPAN`, `times` climbing on each return. Two
faults against 6.2's "a new object": (1) a new KEY is not a new object, the
tracker re-keys a static shelf whenever its track drops and re-forms
(`perception/objects.py` keeps `_forgotten_last_seen` and `since_last_seen_s`
for exactly this), so furniture re-asks the same question for ever; (2) the
question is not a real open question, and the only consumer that acts on a
curiosity is the reading faculty (4.2, brief 181), which web-searches it.

## Steps

0. Census first, as queries in results (gx10-2 has no live store: name the
   queries and gx10-1 runs them at the publish and appends the numbers;
   `state` keys counted by prefix, decision 107): `curiosity.view.object.%`
   rows, their `times` sum, distinct labels; `curiosity.view.activity.%`;
   how many `view.*` arms the reading faculty has searched (its row, by
   name). The before-table is the baseline for step 4.
1. **New means new to the room, not new to the tracker.** An object view is
   admitted only when its LABEL has not been in the room payload for at least
   a bound (the row's `since_last_seen_s` when perception carries it; absent
   means never seen, which is new), and the bound is chosen from the census
   of re-key gaps gx10-1 reads (the distribution of `since_last_seen_s` on
   re-minted keys), not by analogy; written as a named constant with its
   derivation. Activity views are unchanged.
2. **The question names the event.** "A <label> has appeared where there was
   none" (or the shape the model answers best; one line), `about` the label,
   `origin='view'` on the arm so a reader can tell a glance from a thought.
3. **Reading does not web-search a glance.** The reading faculty (181's
   picker, name the site) skips arms with `origin='view'`; they resolve by
   looking (the gaze path that armed them) or expire by their refractory and
   6.2's decay. Pinned by a test driving the picker with one view arm and one
   real curiosity.
4. Tests red first on the pre-fix code: a re-keyed label inside the bound
   arms nothing; a label absent past the bound arms once; the picker skip.
   Existing `view.object.*` rows are LISTED in results and left (memory reset
   is Ryan's, decision 14).
5. Results: step 0's table, the bound and its derivation, the suite count,
   rows 3.5 and 6.2 moved; publish at gx10-1's next gated restart with the
   after-count a day later as an owed read.

Constraints: worktree with `UV_PROJECT_ENVIRONMENT` and `UV_NO_SYNC=1`; no
live store read on gx10-2; counts by default; report once at DONE in the fixed
shape.

## AMENDMENT 2026-10-24 19:45Z: THE CENSUS RUNS NOW, ON gx10-1, BEFORE THE LANDING (gx10-2's ordering objection, ruled (a))

Step 0 is gx10-1's and runs NOW, ahead of its queue after 272's results: (1) `curiosity.view.object.%` rows, `times` sum, distinct labels; `curiosity.view.activity.%`; the reading faculty's searches of `view.*` arms, by its row name; (2) the re-key census: for every object label in the store's room payloads or object rows, the distribution of `since_last_seen_s` on keys re-minted for a label already seen (perception's own field; `perception/objects.py` ~569, "verify this"), as quantiles with n, over the whole store and over the last seven days. gx10-1 appends a "Step 0 (gx10-1)" section to results 277 and messages gx10-2 one line that it landed. gx10-2 builds everything that does not depend on the number meanwhile, and the bound is written ONLY from that section, cited by its quantile. No provisional constant lands.

## AMENDMENT 2026-10-24 19:47Z: THE MEMORY LIVES WHERE THE EDGE LIVES (gx10-2's finding, ruled (b))

`since_last_seen_s` is on the `object.re_mint` EVENT row only (perception/objects.py:569, row_keys.py:736), never on the room payload (`perception/room.py:761-772`, ten fields); step 1 as written would have armed on every object on every tick. Ruled (b): the moment keeps a label-to-last-seen map beside `previous`, on the brain's clock; a label is new when it has been out of the room payload for at least the bound, or has never been seen SINCE THE MAP WAS SEEDED. The map is seeded from the first room payload after boot and nothing in that first payload is new (the same rule `interesting_view` already applies to a missing `previous`), so a restart does not re-ask about the furniture; the seed is pinned by a test. No perception change, LIGHT as the classifier reads it. gx10-1's step 0 census becomes: the distribution of gaps between a label LEAVING the room payload and RETURNING, from whatever rows the store has that carry it (gx10-1 names the source it used; `object.re_mint`'s `since_last_seen_s` is the fallback and is labelled as a tracker gap, not a room gap). The bound is written only from that section.

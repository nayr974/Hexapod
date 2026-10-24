# 268: every console card against the store, the morning after 262

**Serves `docs/architecture/personality.md` section 11** (the console's
per-faculty views); gx10-1 moves row 11 if a card still hides items. Box:
gx10-1 (the live console behind its token, the store read-only). Results:
`docs/results/268-every-console-card-against-the-store.md`. A read brief: no
restart, no knob, no turn to the robot's live session; docs-only, no receipt.

## Why

Ryan opened 262 with "why can't I see the curiosities in the UI?" and "in fact
all of these sub tabs don't show the actual lists". Four landings later (262,
its field fix, its scan, 263) the record says every page lists; nobody has
checked every card on the live console against the store in one pass. This is
the read that answers him in the morning: which cards list, which still count,
and whether each list is the store's whole set or a page of it.

## Steps

1. The census of cards: every card in `console/index.html` (tree 79e74949;
   verify) that renders items, tiles or a bucket table, by tab, with the route
   it reads; the command that produced the list, never a description.
2. For each card's route, driven against the LIVE brain with the token read as
   ONE name from the running child's environ and sent as a header, never
   printed: `n`, items returned, `more`/`capped`, `absent`, and the sentence
   field present on the first item (`says_field`, length); beside it the
   store's own count for that card's prefix or table by a `SELECT` in the same
   call. A card whose route count and store count differ is a finding with
   both queries.
3. The page: for each card, whether the list renders beneath the tiles with
   text wrapped and ages, and whether the "more" control pages (`offset`),
   read from the page's own fetch calls in `index.html`, not assumed; a card
   with an empty list says so as a row.
4. Results: one table, a row per card (tab, card, route, route `n`, store
   count, lists or counts, paged or whole), the one sentence for Ryan at the
   top, and row 11 moved if any card still only counts.

Constraints: every query `SELECT`; `-m "not live"` in any test command; the
token never printed and never in argv; counts and field names by default
(decision 107); no docker, no Pi, no other box; report once at DONE in the
fixed shape.

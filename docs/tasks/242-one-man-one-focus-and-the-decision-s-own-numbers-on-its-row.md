# 242: one man, one focus, and the decision's own numbers on its row

Box: **gx10-2** (brain, the social layer); **gx10-1** publishes. Author: the
planning session, 2026-10-20 02:1xZ, on gx10-1's read of Ryan's 2026-10-19
exchanges. **First for gx10-2 in the next session.** Serves
**`docs/architecture/personality.md` section 3.1** (the gaze policy follows the
person) and section 3.2 (openness), and section 14's rule. Third person.

## The fault, measured (gx10-1, 2026-10-20; results 241 carries the queries)

In the 01:26Z to 01:30Z exchange (15 turns of his, gaps 2.6 to 37.1 s) the
head never left Follow (policy `follow` on 347 of 355 pose rows) and was aimed
at SOMEONE ELSE for a quarter of it: `who` was `id:Ryan` for 237.4 s of 337.5
(70.3 percent), Follow on another key 86.2 s (25.5 percent; `tr:257cc2` for
41.9 s, `tr:5de475` for 25.8 s), Explore 13.9 s; the contiguous absence from
`id:Ryan` was 63.2 s with two of his turns inside it. Frames were flowing
(`targets_built` climbing every sample), built for the wrong `who`. The
mechanism at the writer: his turn raises EVERY key in `present` to 1.0 via
`focus_keys(present)`, so duplicate keys of one man (his `id:`, his `anon:`,
an unembedded `tr:` track) all sit at 1.0 and `best_focus`'s max is decided by
whichever was raised last; visible in `/health` at rest, where `anon:450ed9`
at 0.3268 outranks `id:Ryan` at 0.3086, 33 s apart in raise instant, in a
124-key focus map (`tr:` 100, `anon:` 23, `id:` 1) for a house with one man
in it. The other half of that read: the `tr:` tracks were faces detected and
not embedded (brief 241's subject), so the brain was handed two keys for one
face; the brain's half is choosing between them.

And the quantity every gaze decision reads is on none of the decisions' rows:
`f` appears on 0 of 16,582 `social.gaze_policy` rows and 0 of 1,115 openness
rows; `present` and its size are on no append-only row; `social.openness.why`
is the literal `focus` for every non-rest case, collapsing "nobody present"
and "f below the edge" into one word; the four non-`asides` aside counters have
no row and are boot-wide, so no window delta exists for a past window. The
2026-10-14 `rest_factor` shape: a local that decides is written on the
decision's row or it cannot be measured.

## Steps

0. **Re-read the premises** (`focus_keys(present)` and the raise on his turn;
   `best_focus` and its tie-break; where the focus map is pruned, if anywhere,
   and why 124 keys stand for one man; `render`'s two Follow arms; the
   `social.gaze_policy` and `social.openness` writers; the relay's periodic
   row, if any). Record what does not reproduce.

1. **One man, one focus.** When the roster shows an `id:` key present, a turn's
   raise goes to the `id:` key and to no bare `tr:`/`anon:` key the roster or
   `entities` resolves to the same person; `best_focus` prefers the highest
   rung among tied keys (`id:` over `anon:` over `tr:`) rather than the last
   raised; and the focus map prunes keys whose roster entry has gone for longer
   than the focus half-life (the worker names the bound from the map's 124).
   A `tr:` track nobody has resolved stays followable (224's case) when no
   `id:` is present.

2. **The decision's numbers on its row.** `social.gaze_policy` rows carry
   `best_who`, `best_f`, the band and the SIZE of `present`; `social.openness`
   `why` distinguishes `nobody_present` from `below_edge`; the relay's periodic
   row (or a new one, the worker's call) carries the five aside counters so a
   past window has a delta. Both `row_keys` in one commit.

3. **Tests.** A fixture with one man under three keys (`id:`, `anon:`, `tr:`)
   raised in three orders always follows `id:` (by reverse-apply the pre-fix
   `best_focus` follows the last raised, the live defect); a lone unresolved
   `tr:` is still followed; the prune leaves present keys and removes a key
   gone past the bound; the rows carry the new fields, built by calling the
   writer.

4. **The publish read** (gx10-1): over his next exchange, `who` on the pose
   rows is `id:Ryan` for the whole of his presence (the 70.3 percent against
   100), the focus map's size, and the new fields on the decision rows.

## Acceptance

Results 242; receipt by `tools/receipt_mode.py` (brain: LIGHT), announced to
gx10-1; the 3.1 and 3.2 rows annotated in the same push (the planning
session's prose at the landing). Order on gx10-2: first in the next session.

# 237: a vote that loses says by how much

Box: **gx10-1** (perception; the store). Author: the planning session,
2026-10-19 14:3xZ, on results 231 (gx10-1) and the 2026-10-19 night, when the
robot followed Ryan as an unrecognised person for 26 min 52 s with his bank
intact, the gallery loaded and the room lit, and the vote ran and did not
resolve, for a reason nobody can read. Serves **`docs/architecture/personality.md`
section 2.1** (the room model's identity rungs) and section 14's rule. Third
person.

## The fault, measured (results 231; verify the lines in the hour)

`Gallery.match` (`perception/gallery.py:227-262`) scores every bank as the mean
of its top `SCORE_TOPK` 3 cosines, keeps the best per label in `by_label` BEFORE
the threshold filter, refuses any score under `MATCH_THRESHOLD` 0.4 at `:252`,
and returns `None` when nothing clears. The only published trace of a vote is
the roster row's `match_score` and `match_gap` (`people.py:707-723`,
`track.py:997`), and `track.py:997` sets `last_match_score` to the cosine ONLY
WHEN A LABEL WAS RETURNED, so a vote that LOSES leaves no number anywhere: the
best score below the threshold, the label it belonged to, and the margin are
computed and discarded. On 2026-10-19 the question "how far below 0.4 was his
face" has no answer in the record, and results 231's mechanism is open for want
of exactly that number. The same night 12 new vectors were banked under a bank
that merges into another named person while he sat there (results 231 section
4), and which pid a new prototype goes under is decided on a path that writes no
row either (results 231 6a, the writer read owed).

## Steps

0. **Re-read the premises** (`match` and `by_label`; `track.py:997` and its
   caller; what `people.py:707-723` publishes and when it is null; the
   prototype-append path in `persons_store.save` and `persons.py` that chooses a
   bank; results 231's 6a list). Record any line that does not reproduce.

1. **A losing vote is published.** `Gallery.match` returns, beside its `Match`
   or `None`, the best score below the threshold and the margin to it (no
   label, no key: the losing label is NOT published on the row, since a near
   miss against a named person is that person's name beside a stranger's face;
   the `id:` key of the WINNER only, as today). The roster row carries
   `match_best_below` on a losing vote where `match_score` is null today, and
   `tick_summary` carries per-tick counts: votes, cleared, lost, and lost by
   band (`< 0.2`, `0.2-0.3`, `0.3-0.4`), so a night like 2026-10-19 reads as a
   distribution and not an absence. Both `row_keys` declared in one commit.

2. **One ledger row per transition per track** (named to lost, lost to named)
   with the score at the transition and the track's `pid`, never per frame;
   and one row per BANKING DECISION (a new prototype appended: the bank's key by
   rung only, `id:`/`anon:`/`tr:`, whether the bank is merged into another, the
   vote's score at the time), the row results 231 section 4 needed and did not
   have. Both counted first by a fixture night before the rate is believed.

3. **Tests.** The losing vote's number is driven with a bank the fixture builds
   by calling the writer (`persons_store.save`), never a hand dict; by
   reverse-apply the pre-fix `match` on the same fixture leaves `match_score`
   null and no number anywhere (the live absence of 2026-10-19, asserted); the
   banding is driven at each edge; the transition row fires once per transition
   and not per frame (a sequence of forty frames with one transition writes
   one row); the banking row names the rung and never a label.

4. **The publish read** (gx10-1, when the Pi is on and he is in frame): the
   distribution of his face's votes against 0.4 over ten minutes, with the
   counts; and the banking rows of that window (under which rung, merged or
   not), which is results 231's 6b question answered from the writer instead of
   inferred from a census. If he is recognised throughout, that is the reading,
   with the scores.

## Acceptance

Results 237 with the reverse-apply red and the first live distribution (or its
OWED line with the query); FULL by `tools/receipt_mode.py` (perception), taken
THROUGH `tools/window_receipt.sh`, which is also 235's owed first FULL receipt
through the tracked wrapper, its `docker inspect` before and after in results
235; announced to gx10-2 with its tree and due time. The 2.1 audit row annotated
in the same push (the planning session's prose line at the landing). Order on
gx10-1: now; the owed reads as their events arrive.

LANDED, LIVE AND DONE 2026-10-19 19:06Z (gx10-1): code c751b481 and e61395f3 (gates237 FULL green, taken THROUGH `tools/window_receipt.sh`, 235's owed read), published 16:35:36Z by the ordered restart; results 237 and the 2.1 audit row at 6f566fac. Step 4 read over 2 h 8 m of him in frame: 49,920 votes, 48,504 cleared (97.16 percent), 1,416 lost (195 under 0.20, 660 in 0.20-0.30, 561 in 0.30-0.40), 39.6 percent of refusals within 0.10 of the threshold; `person.identity_edge` 51 rows; `person.bank_append` 0 (his bank full, ARRIVING). The window's cost from `window_cost.py`: 1 of his turns, 3 faculty passes. The drain fix (RYAN-DECISIONS 97, accepted) rode this landing.

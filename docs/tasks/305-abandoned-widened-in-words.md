# 305: `abandoned` is widened in words to cover a leg retired by a named repair

**Serves `docs/architecture/personality.md` section 7 (memory and becoming; the nightly's state vocabulary is its).** Box: **gx10-2** (`mind/src/mind/nightly.py` is its code). Results: `docs/results/305-abandoned-widened-in-words.md`, under 300 lines. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 20:33Z, from results 249's 5.1 and 5.2 parts, 232's 6.2 note of today and gx10-2's own proposal in its session. Third person. Before 304 (small).

## Why

249's repair wrote `abandoned` onto two legs that predate the retry mechanism and were never offered (`nightly:becoming@2026-09-28`, `nightly:people@2026-09-12`; `updated_at` 2026-10-29T20:30:28Z; each with an `abandoned_reason` naming the repair and its reading, `abandoned_after: 0`). `abandon_exhausted`'s docstring defines the state as a leg that USED ITS LAST OFFER, which is now false for two of its rows. The rows stay (the planning session's ruling, 232's 6.2 note); the definition widens so the rows are true by it, and the narrower original text stays as the first case rather than being replaced (232's author's words).

## Steps

1. The comment block defining `deferred` and `abandoned`, and `abandon_exhausted`'s docstring: `abandoned` is terminal and not success, reached two ways: exhausted by attempts (the function's own path, `abandoned_after` a count) or retired by a one-off repair that names its reason in `abandoned_reason` and carries `abandoned_after: 0` because no offer was ever made (249, two rows, dated). The function itself is unchanged.
2. A test that names the vocabulary: `STATUS` has exactly its six words, listed; a fixture row in the repair's shape (built by the repair's own writer if one exists in `bench/249/repair_frozen_legs.py`, else by the dict the results file prints byte for byte) is read by the retry walk (never offered), the abandon walk (never touched) and the dependants' gap view (a gap), each asserted; a fold over the states of every `nightly:%` row in the fixture store asserts `unknown == 0`.
3. Results: the two sites, the test, section 7's audit row moved if the row says anything about the vocabulary; the prose is the planning session's.

Constraints: no store on this box; the nightly is not run; `-m "not live"`; one DONE under 120 words. gx10-1 publishes at its next gated restart (words and a test; nothing changes at runtime).

# Task 182: the briefing fetch leaves its per-source record (gx10-1)

Box: gx10-1 (`brain/src/brain/integrations/briefing.py`, the brain's store;
the publish is a gated brain restart). Results:
`docs/results/182-the-briefing-fetch-leaves-its-sources-in-the-record.md`.
Author: the planning session, 2026-10-14. **Serves
`docs/architecture/personality.md` section 9** (the briefing: "five items from
every source, served read-only to every turn") and convention 10's trace rule
(a system that acts leaves a row a reader can census); it moves no audit row
unless step 1 changes the 9 row's note.

## Why

Results 170 section 12.7 (gx10-1, 2026-10-14 23:00Z): the per-source detail of
a fetch is destroyed every three hours. Three fills on 2026-10-14 could be
decomposed (13:17Z 14 ok, 16:17Z 15 ok, 19:17Z 18 of 18) only because the
figures had been pasted into a peer message; `state.briefing.cache` is a
state row with no history, and a ledger dig for the 16:17Z fill was
impossible. Decision 72 and 175's pacing were tuned on figures the record
could not have supplied.

**Read the writer before the census, because the writer exists.**
`briefing.py:898-907` appends a ledger row on every successful fetch:
`source='integration'`, payload `{"job": "briefing_fetch", "status":
"fetched", "fetched_at", "ok", "sources", "items", "weather_sources",
"weather_ok", "unrecognised_sources"}` (and the skipped variants at `:714`).
The row is keyed by `$.job`, not `$.event`, so a census of
`json_extract(json,'$.event')` over `source='integration'` reads it as NULL
and reports only `briefing_summary` and `music_nightly`, which is what 170
section 12.7 reports ("no `briefing_fetch` row in the ledger at all"). That
sentence is checked at the writer in step 1 and corrected if the rows are
there; what stands either way is that the row carries AGGREGATES (ok 18,
sources 18, items 86) and no per-source list, so the question "which feed
failed at 16:17Z" has no answer in the record.

## Steps

1. **Census by the writer's key.** `SELECT json_extract(json,'$.job'),
   json_extract(json,'$.status'), COUNT(*) FROM ledger WHERE
   source='integration' GROUP BY 1, 2`, plus the `$.event` census beside it as
   the control that shows why the first read missed. If `briefing_fetch` rows
   exist, results 170 section 12.7's "no row at all" is corrected with the
   date and the key, and the finding is restated as "aggregates only"; if
   they do not, the reason is read from the writer's wiring (`store` None at
   the registration, the append's warning line counted in brain.log) and that
   is the finding. Either way the sentence in 170 is swept, not left.
2. **The row gains a per-source list.** Each entry of `results` contributes
   `{host, kind, ok, status, items, waited_s, retried, elapsed_s}`: `host` is
   the URL's hostname only (never the path or query, which can carry a feed
   key), `kind` is `rss` or `weather`, `status` is the HTTP status or the
   error CLASS (`sanitize_error`'s head, as the exception rows already do at
   `:619`/`:640`), `items` is the count kept after `ITEMS_PER_SOURCE`,
   `waited_s` is the pacing wait, `retried` the Retry-After count. Never a
   title, a link, a summary or a weather text. The row's size is bounded by
   the source count (18 today); state the bound.
3. **The reader.** A stdlib query (or a line in `tools/`, if a briefing reader
   exists; `grep` first, the retype rule) that prints a fill's per-source
   table from the ledger by `fetched_at`, driven against the next live fill
   and against a fixture built by calling the writer with two sources, one
   failing. The 16:17Z shape (three feeds failing on 429) is a fixture arm so
   the table is seen to show a failure before it is trusted on a success.
4. **Fixtures by calling the writer**, the store's row as the writer appends
   it; a test asserting the per-source list carries no key outside the
   declared set (a title planted in a source's entry does not reach the row);
   the `row_keys` modules gain the new keys in both copies in one commit.
5. **Publish** with a gated brain restart (quiet gate bare, `$?` on the next
   line; the restart does not start inside a scheduled model call's window,
   `job_grid` says so now); read the first fill after it from the ledger by
   the step-3 reader and put that table in the results. The 9 audit row's
   note gains one clause if the census changes it.

## Constraints (in the brief's own text, for every agent it launches)

No `docker exec`; nothing read from an image lands outside `/dev/shm`; the
store is `~/.local/share/hexapod/hexapod.db`; ledger readers select keys by
name and never `SELECT json`; `brain.log` carries transcripts and is read for
counts; a test command on this box carries `-m "not live"`; an environ read is
one name; work in a worktree with both `uv` guards and the `__file__`
assertion.

## Acceptance

Results 182 with the step-1 census and the swept sentence in 170; the row's
declared key set; the reader's table for one live fill and the failing
fixture; the restart's step line. Report once at done.

# 276: the robot announced news it had already told him

**Serves `docs/architecture/personality.md` section 3** (the one social
decider and what it is handed; a READ, no row moves until a fix is briefed).
Box: gx10-1 (the store). Results:
`docs/results/276-the-robot-announced-news-it-had-already-told-him.md`. Ahead
of 273: it is Ryan's question (2026-10-24 ~19:30Z) and a store read.

## Ryan's question

"why does the robot not seem to keep conversation context? Is this a product
of this particular model without thinking enabled, or does the conversation
history take some time to be recomputed and included in the context?" His
example, console stamps 2026-10-24 18:58:30Z to 19:01:48Z on session `reachy`:
at 18:59:04Z the robot searched and told him Barracuda plays the Winspear
tonight; at 18:59:20Z it confirmed it; at 19:01:21Z the speak-first path put
the directive in and at 19:01:25Z the robot said "I have some exciting news";
to his "What's that?" at 19:01:36Z it searched again and told him the same
thing as news.

## What the code says (planning session's read, 2026-10-24; verify)

`brain/context/history.py`: a turn joins the region the moment its run is
terminal and `per_turn_body` renders sealed text PLUS the unsealed lines, so
there is no recompute lag; the region holds `BRAIN_HISTORY_MAX_BLOCKS` (16,
one block per turn under `per_turn`) verbatim and, past that, folds the
oldest half into a summary after 20 s of silence, never the newest sealed
turn. So the 18:58 to 18:59 lines should have been in the 19:01 prompts
verbatim. The speak-first remark (`social/l4.py` ~725-745) carries a
`words_frame` in the system position naming a SUBJECT (a want from a store
key, or a spool/intention subject) and the fixed DIRECTIVE as the user line;
the hypothesis is that the subject was the concert fact the 18:59 turn had
already delivered, nothing retires a want once it has been said in a turn,
and the frame's "say this" outranked the history's "already said".

## Steps (reads; queries in results)

1. The `turn_request` ledger rows (`source='gateway'`) for every run on
   `reachy` between 18:58:00Z and 19:02:00Z: per run, `history_row_ids`
   count, whether the ids of the 18:59:04Z and 18:59:20Z turns are in the
   19:01:25Z and 19:01:48Z runs' lists, `fold` (sealed_blocks, summarised,
   at_ceiling, promises_cut), `thinking`. One table.
2. The L4 words row and the `social.initiate` row for the 19:01:21Z remark:
   subject, origin, why, store_key, the want's reason; and the row that
   CREATED that want (writer, ts, the turn it came from), by key name.
3. From the writers' source: what, if anything, retires or re-dates a want
   after a turn has spoken its subject; name the function or record "none".
4. The `history_fold`/`history_reseed` rows on `reachy` between the 18:2xZ
   boot and 19:02Z, and the region's state at 19:01:25Z if a row carries it.
5. Results: the table, the two rows, the retirement answer, and ONE sentence
   on which of Ryan's two readings the rows support (or a third). No fix.

Constraints: reads only, keys by name, counts by default (decision 107), his
words quoted where the finding needs them; `-m "not live"`; no restart;
report once at DONE in the fixed shape.

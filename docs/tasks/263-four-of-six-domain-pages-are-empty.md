# 263: four of six domain pages are empty on the robot; say why, per domain

**Serves `docs/architecture/personality.md` section 4** (the inner life; also
5.3 opinions, 6.3 intentions, 4.3 reverie); gx10-1 moves rows 4.3, 5.3 and 6.3
where its reading disagrees with them. Box: gx10-1 (the store). Results:
`docs/results/263-four-of-six-domain-pages-are-empty.md`. A read brief: no
restart, the store read-only, no turn to the robot's live session. Receipt by
the classifier, mode as it falls, the reason line quoted in results.

## Why

Driving 262's publish (tree 8cf79de9, 2026-10-23 23:48Z) gx10-1 found belief,
opinions, intentions and reverie EMPTY on the console after 46 days of store,
while preoccupation has one item and curiosities 351. The audit says reverie
was starved (row 4.3, repaired by 178 and 190), intentions has no caller (row
6.3, BUILT-OFF) and opinions run nightly (row 5.3, LIVE). Belief has no row of
its own. The console cannot be judged against domains that may never write;
the question is which of the four is a faculty that never fires, one that fires
and produces nothing, one that writes somewhere the route does not read, or
one whose rows exist but the route reads the wrong container.

## Steps

1. For each of the four, the WRITER by following the call that writes the row
   (gx10-2's census, results 262 section 10: `belief.py:225`,
   `becoming.py:1463`, `intentions.py:186`, `residents.py:474`; verify each in
   tree 8cf79de9), the store table and key it writes, and the container
   `mind_domain` reads for that domain (`domain_views.py`); a mismatch is the
   verdict for that domain.
2. Per domain, one query each with its result in the same call: rows all-time
   by key prefix (counts); the faculty's own pass, skip and `capped` rows with
   their reason buckets and the newest stamp; whether its scheduler job or
   trigger has ever fired (`jobs.yaml`'s name against the ledger).
3. The knob or caller state from the RUNNING child, not a default: the one
   environ name per knob (print the name and whether it is set, never a
   value), `/health` where it publishes, the constructor it gates in `app.py`
   named by line.
4. A verdict line per domain from the four possibilities above, with the row it
   would change named, and the rows moved (4.3 reverie, 5.3 opinions, 6.3
   intentions; a belief row is proposed in results for the planning session to
   add). Nothing is switched on or off: a knob found OFF is reported with the
   decision that set it or "no decision found".
5. Results: the four verdicts, the queries, the rows moved, and what the
   console will show for each domain once 262's field fix lands (an item list,
   or an honest empty row).

Constraints: `-m "not live"` in any test command; store read-only, every query
`SELECT`; `/proc/PID/environ` reads ONE name and prints only whether it is set;
no docker, no Pi, no other box, no NVMe writes beyond results; results and
messages carry counts and field names by default (decision 107); report once
at DONE in the fixed shape.

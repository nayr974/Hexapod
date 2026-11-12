# 442: the recall tool, checked and fixed (a measurement, then one fix)

Brief: `docs/tasks/442-the-recall-tool-checked-and-fixed.md`. It serves `personality.md` section 9 (the hands:
tools) and section 7 (memory, row 7.2). The store is gx10-1's `/home/ryan/.local/share/hexapod/hexapod.db`. The path
comes from the brain's environment (`BRAIN_STORE_PATH`, that name only, brain child of unit PID 1621505), and the live
tree is `600878b4`, with `brain/tools/memory.py`, `context/recall.py`, `mind/episodic.py` and `brain/store/` identical
to w442's base `21941100` (`git diff --stat 600878b4 HEAD -- ...` is empty). Every read was `mode=ro`
(`sqlite3.connect("file:...?mode=ro", uri=True)`, or `Store.open_read_only`) sent from gx10-2 as
`ssh ryan@192.168.88.1 '[cd ~/Repos/Hexapod && PYTHONPATH=<4 src> .venv/bin/python | python3] -' < script`.
Nothing was written, POSTed or restarted. The robot's session was not touched, and no copy of the store exists on
gx10-2. Reads ran from 00:18:37Z to 00:36:33Z on 2026-11-12 by gx10-1's clock (`date -u` and each script's `clock` line).
The marks were made by rule (below), and the misread candidates were read by hand.

## THE PREMISE, CHECKED

* **The calls are the inner life's, not his session's.** Of 392 `recall_memory` rows from 11-04 to 11-11 UTC, 11 ran
  on `reachy` and 381 on `reachy-iv` [C1]. `tool_calls` carries no `session_id`, so a call's session is its run's
  (`runs.run_id`). The 50-105 a day of 11-04 to 11-06 are `reachy-iv`'s (50, 72, 105). All 392 are marked, by session.
* **`_robot_day`/`_direct_span`/`_week_span` are NOT the cause of "old facts for current queries".** 45 of the 47
  wrong-span answers predate 403's landing (11-08 05:38Z). Under today's code, replayed at each call's own moment,
  wrong span is 5 [C4, C5]. The old facts came from the FACT leg, which reads no span at all beyond `since`.

## Commands (every number carries its tag; scripts `bench/442/scripts/*.py.txt`, output `bench/442/`)

| tag | script | output | what it does |
|---|---|---|---|
| C1 | `census.py.txt`, `pull.py.txt` | `census.txt`, `calls.jsonl` | calls by session/day/kind; every call's arguments, its logged result, its run's text |
| C2 | `written.py.txt` | `written.txt` | when each day note and week chapter was written (`ledger` source `episodic`) |
| C3 | `replay.py.txt` | `replay.jsonl` | every call re-run through the LIVE tree's own `recall_memory` executor on `Store.open_read_only`, behind a proxy that refuses writes before SQLite (386 refused: the tool's own row) and shows the store AS AT THE CALL (ledger up to its id, notes once written, facts once seen, turns up to its `ts`; "today" is the call's `service_day`), plus the evidence search |
| C4 | `mark.py.txt` | `marks.json`, `marks_summary.txt` | the marks, on gx10-2 over C1/C3's JSON only |
| C5 | `facts_after.py.txt`, `an_facts.py.txt` | `facts_after.jsonl`, `facts_after_summary.txt` | the old and the FIXED fact reader on every fact-leg call, read-only, as at the call |

The evidence search (C3) looks for rows that the query's content words (at least 2, or all if fewer) and the asked
span match. A span is `since`/`until`, a direct span, or a day the text names ("today", "November 6", an ISO date). It
searches facts, every `mark_moment` row (by the `(source, event, id)` index), day notes, `mind.made` and the FTS of
both robot sessions' turns. It is limited to rows that existed at the call.

## The marks (C4)

The rules, in order: **refused**, an `ok:false` schema refusal. **Empty**, found 0 while the evidence search names a
row. **Wrong span**, a span was asked and more than half the answer's dated lines fall outside it. **Wrong subject**,
more than half the lines share no content word with the query. **Misread**, a right answer the run's text calls
empty or failed: a phrase screen picked out candidates and each was then read. **Right**, everything else.

| mark | as the robot got it (logged) | reachy | reachy-iv | today's code, replayed as at the call |
|---|---|---|---|---|
| right | 159 | 7 | 152 | 180 |
| empty | 73 | 1 | 72 | 82 |
| wrong span | 47 | 1 | 46 | 5 |
| wrong subject | 107 | 2 | 105 | 119 |
| misread | 0 | 0 | 0 | n/a |
| refused (schema) | 6 | 0 | 6 | 6 |
| total | 392 | 11 | 381 | 392 |

By kind, logged [C4]: `any` 140 (59 right, 77 wrong subject, 3 wrong span, 1 empty). `day` 93 (39 right, 31 wrong
span, 21 empty, 2 wrong subject). `week` 51 (22 right, 18 empty, 11 wrong span). `fact` 32 (13 wrong subject, 12
empty, 7 right). `moment` 31 (18 right, 10 wrong subject, 1 empty, 2 refused). `conversation` 28 (16 empty, 10 right,
1 wrong span, 1 refused). `made` 4 (4 empty). Unset 11, plus `curiosity` 1 and `pref` 1 (both refused).

**Misread: 0.** The screen found 12 candidates (ids 1916, 1990, 1992, 2118, 2120, 2141, 2186, 2188, 2190, 2191, 2312,
2313). None misread a right answer. 1916's "That came back empty" is a web fetch. The others either describe the
tool's real faults correctly (2186: "it handed me facts from September — a spare key in a blue tin ... nothing at all
about bottles") or judge the method. The screen can miss a misread worded otherwise, and the count is only as good as
that screen.

## The causes, ranked by the calls they cost under today's code

1. **THE FACT LEG MATCHES ON NOTHING** (wrong subject: 75 of the 119 replayed wrong-subject answers are mostly fact
   lines; 564 of the 633 fact lines in the replay share no content word with the query [C3, C4]). Before the fix,
   `_recall_facts` kept a row when ANY query word of 3+ letters was a SUBSTRING of `key + text`. The key is
   `fact.<who>.<kind>.<slug>`, so "ryan" matched every fact about him and "the" matched "there". `slug(query)` cut at 48
   characters and added a digest, so a long query lost its tail. The rows came in store order, oldest first, until the ten lines were full,
   which made them "old facts for current queries". Under `any` the fact leg runs first and takes up to 7 of the 10
   lines. The robot's own case: call 1761, "Ryan tea mug drinking coffee tea preference" (about ryan), got ten September facts
   ("The spare key is in the blue tin on the kitchen shelf.", ...) and not `fact` "Ryan drinks coffee, not tea." (2026-10-05).
   Call 2187, "bottle on the desk at the 13:12 look", got the spare key, the "three long slips" and 5 more.
2. **A DAY NOT OVER YET ANSWERS A BARE `[]`** (29 of the 73 logged empties). The robot asked for its own today, or for
   tomorrow's UTC date in its evening (e.g. "2026-11-10" at 2026-11-10T04:41Z, robot-day 11-09). The note is written at
   about 08:46Z the night after [C2]. 26 of the 29 had that day's `mark_moment` rows in the store. This is curiosity
   #8 of 438, "If today is structurally unreadable".
3. **THE CONVERSATION LEG** (16 of the 28 conversation calls were empty). In 12 of the 16, `reachy-iv`'s OWN turns
   hold the words (e.g. call 2064, "Atlas Sound Bradford Cox said out loud spoken recommendation", against turn
   14325). `recall()` keeps the FTS top `K_FTS = 2` across ALL sessions (`context/recall.py:110`, `:543`) and applies
   the session filter afterwards (`:365`), so another session's two best rows empty the leg. In 2 of the 16 the words
   are only in his session's turns, which `reachy-iv` cannot reach by rule (call 1987, "Atlas Sound"). The same is
   true of 11 `fact` and 4 `made` empties ("Bradford Cox": his turns hold the name, and no fact row does). Those
   answers were true for their kind, but the tool said nothing more than `[]`.
4. **THE 500-ROW WINDOWS.** `_recall_moments` reads the newest 500 `source='memory'` ledger rows. The source writes
   380-460 a day (16-67 of them `mark_moment`) [C1], so all 950 moments ever are reduced to about a day's worth
   whatever the scope line says ("across all time"). `_recall_made` reads the newest 500 `social` rows (about 4 h). Both
   `mind.made` rows predate the 4 `made` calls, and all 4 were empty. The window cost only 1 logged empty outright,
   because most moment queries were about the last day.
5. **`until` is not applied to facts or moments** (3 of the 5 replayed wrong-span answers: calls 2124, 2189, 2276).

## The fix (cause 1 only; w442)

`brain/src/brain/tools/memory.py:235-321`: `_NO_SUBJECT` (`:235`), `_stem`, `_terms` (`:257`) and `_recall_facts`
(`:267`). A fact is matched on whole, stemmed words of its TEXT, never the key and never a substring. Every name the
scanned facts are filed under (`who`, and `about`) is dropped from the query when other words remain (`:308`), and a
query that is only a name still lists that person's facts. The rows are ranked by the number of query words they hold,
then newest first (`:318-319`), so the ten-line cut drops the weakest and the oldest. `_terms` splits on
`_NOT_SLUG` instead of `slug()`, so a long query keeps every word.

C5, the robot's own 182 fact-leg calls (kind `fact`, `any` or unset) re-read as at each call. Fact lines on subject
went from 77 (off 682) to 178 (off 82). Calls whose fact lines are mostly off subject went from 94 to 23. The
remaining off lines are mostly stem pairs the C4 rule does not join ("drinks"/"drinking"). Call 1761 now returns one
fact line, "Ryan drinks coffee, not tea.", and so does 1762. Call 2187 returns no fact lines, which leaves its ten
lines to the moments and the days.

Tests: `tests/rules/test_442_a_fact_is_found_by_its_own_words.py`, 6 tests, every fact a real row from
`calls.jsonl`, and the order test reads the stamps the store gave the seeded rows. **Fail first**
(`bench/442/failfirst.txt`, pre-fix `memory.py` from `git archive HEAD` first on `PYTHONPATH`): 5 failed, 1 passed.
The pass is the name-only guard (`A_QUERY_THAT_IS_ONLY_HIS_NAME`), which holds on both and protects a behaviour the
fix could have broken. The five failures: 1761 `memories[0]` was the spare key; 2187 `assert 9 == 0`; the best match
was cut by the ten lines; equal matches came oldest first; the long query got the spare key first. **After**
(`bench/442/tests-after.txt`): 362 passed, covering the new file plus `test_tools_memory`, `test_story_recall`,
`test_tool_contracts`, `test_403`, `test_406`, `test_inner_life_research`, `test_tools_families`, `test_370`,
`test_tool_loop` and `test_401_tool_inventory`.

## NOT BUILT (named for the planning session; each is a brief)

* Cause 2. The brief's clause "the tool's text for an empty result says the store holds nothing for that span, never a
  bare empty list" is NOT built, because this task was held to the top cause. The wording also needs care: for a day
  not over yet the store DOES hold rows (26 of 29), so the true text is "no note for <day> yet; it is written the
  night after; its moments are under kind=moment".
* Cause 3: the session filter has to run before the FTS `k`, or `k` has to be per session. Whether the inner life may
  read his turns is a firewall question for the planning session, not a bug.
* Causes 4 and 5: query `mark_moment` and `mind.made` by `event` (the store's `(source, event, id)` index exists), and
  pass `until` to the fact and moment legs.

## What the live brain should show after publish

The fix is brain only, so the receipt is the classifier's. After gx10-1's next restart:
`recall_memory {"query": "Ryan tea mug drinking coffee tea preference", "about": "ryan", "kind": "fact"}` answers
`found: 1`, `2026-10-05T15:58 · ryan · Ryan drinks coffee, not tea.`, and `{"query": "bottle on the desk at the 13:12
look", "kind": "fact"}` answers `found: 0`. Run them from a bench session, never `reachy`, or re-read them
read-only as C5 does. In the robot's own `tool_calls`, `any` answers should stop opening with 2026-09 facts.

## Audit rows

`docs/architecture/personality.md` section 14, row **7.2** (recall and the warm cache) MOVED. The row stays LIVE, and
its note now opens with 442: the fact leg is matched on its own words and ranked, it is in the tree and published at
gx10-1's next restart, and the four causes not built are named. No other row moved.

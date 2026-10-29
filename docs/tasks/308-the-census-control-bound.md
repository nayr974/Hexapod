# 308: the census control bound is a space-stamped `datetime()`, so every control was 16% too wide

**Serves `docs/architecture/personality.md` section 11 (watching the mind work: the census is an instrument of record).** Box: **gx10-2** (`tools/census.py`, `tools/window_cost.py` are tools; live at the pull on both boxes). Results: `docs/results/308-the-census-control-bound.md`, under 300 lines. Receipt by the classifier, mode as it falls, the reason line quoted in results. Author: the planning session, 2026-10-29 22:05Z, from results 248's 8 part (gx10-1). Third person. After 306.

## Why

Results 248's 8 part: `census.py`'s turns control bound is `datetime(?, ? || ' days')`, which returns a SPACE-separated stamp; `' '` sorts below `'T'`, so against ISO `T` stamps "the preceding equal interval" spans 7 d 21 h 41 m, not 7 d. It printed 942 where the true equal interval holds 812, an overstatement of 130 rows, 16.0%, leaning every comparison drawn from a census control one way. CLAUDE.md's ISO-cutoff rule already names the trap (`strftime('%Y-%m-%dT%H:%M:%SZ', ...)`); this is the instrument of record carrying it. Second, the same part: `tools/window_cost.py` has no `model_gateway`-errors-by-tier read and no equal-length control, so `census.py window-cost` answers two of CLAUDE.md's three window-cost clauses while the brief 248 wording "193 step 7 as landed" implied all three.

## Steps

1. The bound becomes `strftime('%Y-%m-%dT%H:%M:%SZ', ?, ? || ' days')` (or the epoch arithmetic the rule prefers), every `datetime(` in `tools/census.py` and `tools/window_cost.py` read for the same shape, each site named. A test seeds rows at both sides of a 7-day control boundary with `T` stamps and asserts the control count equals the window count for an equal seeded density, seen to fail on the pre-fix bound (942-shaped overstatement reproduced in miniature).
2. `census.py`'s self-check or `--check` prints the control window's two bounds as ISO beside its count, so a future reader sees the interval, not only the number.
3. `window_cost.py` gains the third clause: `model_gateway` errors by tier inside the window, with an equal-length control immediately before it (the shape CLAUDE.md's rule states: "his turns inside [stop, serve line] against ERROR runs by `runs.gate` and `session_id` AND `model_gateway` errors by tier, with queries and an equal-length control"); the query plan pinned as the ledger rules require (`json_type` on the double-encoded `json`, index-using predicate). A test over a fixture store with one error per tier asserts the table.
4. Results: the two sites, the before and after counts over the same live window read by gx10-1 at publish (a one-line ask to the planning session when ready; gx10-2 has no store), 248's 8 part figures corrected in passing as a dated note, section 11's audit row moved if it names the census.

Constraints: no store on this box; `-m "not live"`; one DONE under 120 words.

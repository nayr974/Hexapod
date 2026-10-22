# 248: one census tool for the reads every task repeats

Box: **gx10-2** builds (`tools/census.py`, `tests/test_census.py`); **gx10-1**
runs it against the store and records the first live readings. Author: the
planning session, 2026-10-22, on Ryan's order to cut token use ("Let's implement
the top 5"). **Serves: none** (an operational tool); section 14's rule read.
Third person. Order on gx10-2: after 247. Order on gx10-1: the first run after
it lands, inside whatever task is current.

## Why

Both boxes spawn agents for reads that are a handful of SQL queries, and each
agent re-derives the filters from the rules file: his turns by source, the gate
rows by kind, presence per hour, a window's cost, the nightly legs by status.
Each re-derivation is a chance to retype a filter a tracked tool already holds
(the 2026-10-14 rule: a check a tracked tool can already answer is not retyped),
and each agent costs a context. One tool, read-only, with the common reads as
subcommands, replaces most of them with one command whose output is a table
with its query and its denominator.

## Steps

0. **Re-read the premises** (`tools/quiet_gate.py:573-640`'s turn-source
   classifier, which this tool CALLS and never re-spells; 193 step 7's window
   cost query as landed; the key-name redaction helper if one exists in the
   tree, and the text-bearing key list CLAUDE.md names; the store's schema for
   `turns`, `runs`, `ledger`, `jobs`, `state`; which reads the last two weeks'
   results files repeat, counted). Record what does not reproduce.

1. **`tools/census.py`**, stdlib only, read-only (`?mode=ro`), the store path a
   required argument, every subcommand taking a window as two ISO bounds and
   printing its query, its denominator and a non-zero control beside its
   figure:
   - `turns`: rows per day by `source` through the quiet gate's classifier,
     his turns named by the ruled filter, the robot's by name, NULL by its path
     where the classifier knows it;
   - `gates`: `source='gateway'`, `$.kind='gate'` rows by gate, admit, reason
     and the `modes` object; the key list first;
   - `presence`: `person.enter` and `person.leave` per hour by rung, with the
     query, so a presence claim carries its evidence;
   - `window-cost`: 193 step 7 as landed (his turns and ERROR runs inside
     [stop, serve line] by gate and session, `model_gateway` errors by tier,
     each against the equal-length interval before);
   - `nightly`: `jobs` legs by `last_status` for a date range;
   - `events`: the `$.event` census over a source and window, the NULL bucket
     printed first, with a `$.kind` census beside it.
   Every read selects keys BY NAME; nothing prints a `json` column, a `state`
   key under `curiosity.`, a transcript or a partial. Counts print with their
   `json_type` where a JSON accessor is involved.

2. **Tests**: fixtures built by calling the writers (a `turns` row per declared
   `source` value including the three the ruled classification does not name;
   gate rows through the gate's own `_record`; `person.enter` through
   perception's ledger writer), each subcommand shown non-zero on them and zero
   on the empty store; a mutant that prints a `json` column is caught by a test
   that scans the output for any text-bearing key's value.

3. **The first live run** (gx10-1): each subcommand once over the last seven
   days, the outputs into results 248 as the tool's own tables, and one line
   per subcommand saying which earlier results file's hand-typed read it
   reproduces or contradicts.

## Acceptance

Results 248 (gx10-2's build part, gx10-1's live part); receipt by
`tools/receipt_mode.py` (tools and tests: the classifier's call), announced to
gx10-1. From its landing a brief that asks for one of these reads names the
subcommand, and a worker that needs one runs it rather than an agent.

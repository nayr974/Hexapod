# 306: the verdict miner reads only what the robot actually voiced

Box **gx10-2**, 2026-10-29, worktree `/home/ryan/build/wt-269` on
`wt/281-names`, rebased onto origin/main `6fdfe2b67`. Serves
`docs/architecture/personality.md` section 5.3. Brief
`docs/tasks/306-the-miner-reads-only-what-was-voiced.md`, including its
**AMENDMENT 2026-10-29 22:05Z (arm A')**. Raw material under `bench/306/`.
Third person. No store on this box; nothing was spoken, played or unmuted; the
mic was never touched; no harness turn reached Ryan's session; the knob
`BRAIN_MIND_TASTE_VERDICTS` stays **OFF** and was not set at any point.

## 1. WHAT THIS LANDING DOES NOT ESTABLISH

**Read this before the green receipt.** This brief corrects the scan's `where`
and removes `spoken_text`'s dead branches. It does **NOT** establish that the
narrowed population yields verdicts, and a green receipt here must not be read
as "the miner works".

Results 300 section 13.2: all sixty answers over the twenty spread-selected
spoken lines were `neither`, so section 3.1's two clauses passed **by
construction** and arm A did not observe its subject. An interleaved positive
control answered likes/dislikes 6 of 6 at up to 1,560 state chars (section
13.3), so neither state length nor the classifier is the cause. So the miner
has no demonstrated subject at all: it would scan too widely **and** the twenty
genuine spoken lines yielded nothing to mine. Narrowing the scan is right on
its own terms -- a scan that reads unvoiced and bench lines is wrong whatever
it would have found -- but it narrows a population that has not been shown to
contain anything.

**Arm A' is OUTSTANDING and this is its precondition.** The amendment makes a
pass on verdict-BEARING lines the condition for offering Ryan the knob.
gx10-1's export is not on origin: `git ls-tree origin/main bench/300/` lists
twelve files and `bench/300/store-lines-verdicts.json` is not among them, an
explicit `git ls-tree origin/main bench/300/store-lines-verdicts.json` returns
empty, and no path matching `verdict` anywhere in `git ls-tree -r origin/main`
is that file (section 7). Per the coordinator's instruction the rerun was
**not** waited on and **no substitute population was invented**. Arm A' needs
exactly one thing: `bench/300/store-lines-verdicts.json` on origin, after
which `bench/300/ask_verdict.py --lines <it> --repeats 3 --out <...>` reruns
against results 300 section 3.1's thresholds **unrewritten**.

## 2. The predicate, as code

`mind/src/mind/taste.py`, new symbol `voiced_where` (cited by symbol, not by
line: the file is under concurrent edit):

```python
def voiced_where(cursor: int, session_id: str) -> dict[str, Any]:
    return {
        "role": "assistant",
        "session_id": session_id,
        "speech_outcome": VOICED_OUTCOME,        # "spoken"
        "spoken_ms": {">": VOICED_MIN_SPOKEN_MS},  # 0
        "id": {">": cursor},
    }
```

Before 306 the scan was `where={"role": "assistant", "id": {">": cursor}}`
alone. No new grammar was needed: `Store.query`'s docstring declares "a
one-entry dict is an operator, one of `= != < <= > >= like match`", so
`{">": 0}` is the same form `{">": cursor}` already used. `Store._where`
raises `ColumnError` on a name the table lacks, which is why a clause can only
be spelled against a real column.

**The conjunction is the predicate, not either half.** Results 300 section
12.1 measured the two halves disagreeing on 382 live rows: one turn `spoken`
at `spoken_ms` exactly 0, and 381 that produced audio but whose outcome was
`cut` or `cancelled`. Both are dropped, because a verdict the robot did not
finish voicing is not a voiced verdict. The two constants are named
(`VOICED_OUTCOME`, `VOICED_MIN_SPOKEN_MS`) rather than written into the dict,
so the floor has one owner and a test can assert it.

Bench sessions are excluded **by the session filter and never by name**. The
predicate without the session clause caught `bench19-speak` (62 rows) and
`t21b8` (1) on the live store; a bench session invented tomorrow is excluded
for the same reason, with no list to maintain.

## 3. Three states where there are three

`speech_outcome` has four CHECK values plus NULL, read from the schema
(`bench/306/schema-probe.txt`). Against the brief's caution, the three states
are **not** two, and the schema **can** tell the third apart:

| state | rows | how the schema says it | the scan |
|---|---|---|---|
| voiced | `speech_outcome='spoken' AND spoken_ms>0` | the gateway wrote both | **mined** |
| not voiced | `cut`, `cancelled`, `silent`; or `spoken` at `spoken_ms` 0 | the gateway wrote an outcome that is not a finished utterance | excluded |
| cannot be determined | `speech_outcome IS NULL` -- migration 0009's "NULL on every turn that never reached the gateway", 2,067 all-time | the absence of a gateway record | excluded |

The scan excludes the second and third alike, and **that is a choice, not an
identity**: mining a turn whose voicing is unknown would be asserting it was
voiced. The distinction survives in the rows, so a later reader can count "not
voiced" separately from "unknown" with no new column; it is pinned by
`test_THE_UNDETERMINED_ROW_IS_A_THIRD_STATE_THE_SCHEMA_CAN_SEE`, which asserts
`None is not "cut"` over the fixture rather than asserting it in prose.

## 4. The `meta` branches: how their deadness was established, not taken

The brief and results 300 section 12.1 both assert `turns` has no `meta`
column. That is a claim about gx10-1's store read by another box, so it was
established here instead (`bench/306/schema_probe.py`, output
`bench/306/schema-probe.txt`, 2026-10-29T22:16:34Z, this box's clock):

* the tracked `brain/src/brain/store/schema.sql` plus every migration, applied
  by the production `Store.open` into a **temp** DB named `taste306-schema.db`
  (never `hexapod.db`: this box has no brain store and must never hold a file
  by that name). `PRAGMA table_info(turns)` returns **15 columns**: `id, ts,
  writer, session_id, turn_seq, role, text, speaker, speaker_epoch, source,
  run_id, speech_outcome, spoken_ms, chunks, source_proposal_run`. No `meta`.
  Migration 0021 is the last to touch the table and its own comment says
  "`schema.sql`'s `turns` is 15 columns".
* a row taken back through the real `Store.query` carries those same 15 keys
  and no `meta`, so the dict `spoken_text` is handed in production can never
  contain the key.
* and a caller cannot even ask: `store.query("turns", where={"meta": ...})`
  raises `ColumnError: turns has no column 'meta'`.

So `meta["spoken"]` and `meta["was_silent"]` were unreachable over a store
query and rule 122's "reads VOICED speech ONLY" was enforced by nothing. Both
branches are removed; `spoken_text` now reads the `text` column after the tag
and control strip, which results 300 section 12.5 measured byte-equal to the
voiced line on 20 of 20. The `was_silent` case is `speech_outcome='silent'`,
excluded by the scan.

**Callers, by AST walk and not by grep** (`bench/306/walk_callers.py`,
`bench/306/caller-walk.txt`; 1,574 tracked `.py` parsed, Call sites, bare
Name/Attribute loads and import bindings, each with its enclosing function).
`mind.taste.spoken_text` has **exactly one production caller**, `taste.tick`,
and one test caller, `tests/rules/test_mind_taste.py::test_spoken_text`. So no
non-store caller exists for which a branch dead over a store query could be
live.

**The walk earned itself on a name collision a grep would have reported as a
caller.** `bench/109/gx10-1/instrument_109.py` *defines its own*
`spoken_text`, and `bench/110/`'s two scripts call **that** one as
`I109.spoken_text` -- six further references to the name, none of them to this
function. A grep for `spoken_text` returns all six.

## 5. The dead branches were seen dead, and the defect reproduced

The permanent tests pin the fixed behaviour. Against the pre-306 code most of
them fail with `TypeError: tick() got an unexpected keyword argument
'session_id'`, which proves the signature changed and says **nothing about the
defect**. So the defect -- the scan's WIDTH -- was measured directly, by one
instrument run on both trees (`bench/306/reproduce_wide_scan.py`). It prints
which tree it is on from `inspect.signature(taste.tick)` rather than being
told.

Method: the pre-306 source restored into the worktree by `git show HEAD:<path>`
for the three files, the new tests run, then the fixed files restored from
copies and verified byte-identical by sha256 (`262d75e9…` taste.py,
`a0c26358…` common.py, `fa3b3e44…` loop.py, matching the pre-swap read). Never
`git stash`: the stack is shared across worktrees.

Five rows, same verdict-bearing line in each, all `role='assistant'`, seeded
ascending with the voiced row last; one stub classifier answering a verdict for
every line, so the mint count counts what the scan READ:

| | pre-306 (`bench/306/repro-pre-306.txt`) | post-306 (`bench/306/repro-post-306.txt`) |
|---|---|---|
| lines shown to the classifier | **5 of 5** | **1 of 5** |
| scanned / minted / dropped | 5 / 5 / 0 | 1 / 1 / 0 |
| evidence turn ids | `[1, 2, 3, 4, 5]` | `[5]` |
| shadow ledger turn ids | `[1, 2, 3, 4, 5]` | `[5]` |
| cursor | 5 | 5 |

Four of the five were never voiced in the robot's own conversation and the
pre-306 scan mined all five. `bench/306/pre-fix-failures.txt` holds the test
run against the pre-306 code: **10 failed, 1 passed** over the 306 arms. The
one pass is
`test_THE_UNDETERMINED_ROW_IS_A_THIRD_STATE_THE_SCHEMA_CAN_SEE`, and it passes
correctly -- it asserts a fact about the SCHEMA, which 306 does not change, so
it is a pin and not a reproduction. Said rather than counted as a reproduction
it is not.

## 6. The rows the fixture distinguishes, and the session id's wiring

`tests/rules/test_taste_verdicts.py`, `FIVE_ROWS` and the `five_rows` fixture.
Voicing is applied **by calling the production writer**
`Store.set_speech_outcome` -- the voice gateway's own call at `audio.end` --
never by inserting columns; the NULL row is made by **not calling it at all**,
which is how the live store gets its NULLs.

| row | what makes it not a voiced verdict |
|---|---|
| `cut` | audio produced, utterance unfinished (141 such live rows) |
| `zero_ms` | outcome `spoken`, `spoken_ms` 0 (the live store's 1 row) |
| `bench` | voiced, but not in the robot's own conversation |
| `null_outcome` | never reached the gateway: voicing undeterminable |
| `voiced` | the only voiced verdict of the five |

Arms: the predicate asserted **EQUAL** as a dict (so a dropped clause reds here
and not in production); exactly one charge minted with the voiced row's turn
id, on its evidence, its shadow row and its opinion; the cursor landing on the
voiced row and a second tick finding nothing; **one arm per excluded row,
alone in the store**, so a pass cannot be the voiced row masking it, each
showing the row IS present and IS an assistant turn so the arm is not vacuous.

**The session id's wiring, named.** It is not a literal in `mind/`:
`taste.tick` takes `session_id` as a **required keyword-only** argument with no
default -- a default of `"reachy"` would be a second owner of the value and
would silently restore the wide scan for any caller that forgot it. The one
production caller, `MindLoop._taste_tick`, passes `self.config.session_id`;
that is `MindConfig.session_id`, which `MindConfig.from_env` reads from
`BRAIN_SESSION_ID` (default `"reachy"`). So no new wiring in `app.py` was
needed -- the value was already on the object the miner's body runs on. Pinned
by `test_THE_SESSION_ID_IS_REQUIRED_AND_NOT_SPELLED_IN_MIND` (the argument's
kind and empty default, and a `TypeError` when omitted) and driven through the
production entry point by `test_THE_LOOP_PASSES_ITS_OWN_CONFIGURED_SESSION`,
which configures a loop for a **different** session and asserts it mines none
of the five -- so an arm passing because both sides happened to say `"reachy"`
would fail.

**A finding, and a correction to this file's own first attempt.** That arm at
first searched `mind/` for the text `"reachy"` and red: `"reachy"` in `mind/`
is also the opinion SUBJECT (`becoming.OPINION_SUBJECTS = ("reachy", "ryan")`,
and `taste.tick`'s own `subject="reachy"`) and part of the pre-port filename
`reachy_common.py` in a dozen citations. A text search conflates all three and
reds on prose. The arm now walks `mind/taste.py`'s **AST** for a `session_id`
parameter with a constant default, which is the thing that matters.

## 7. Findings outside this brief's scope, not fixed here

1. **`mind/src/mind/replay.py` carries the same defect shape, twice.**
   `prepare(..., *, session_id: str = "reachy")` and
   `tick(..., session_id: str = "reachy")` default the live session id inside
   `mind/` -- a second owner of a value the brain owns, exactly what step 1
   forbids for the miner. Found by the AST walk above while establishing that
   `taste.py` spells none. **Not touched**: this brief's subject is the
   verdict miner, and a silent widening of its scope is what the record keeps
   paying for. For the planning session.
2. **`tests/rules/test_mind_taste.py` created a tmp file literally named
   `hexapod.db`** on a box that must never hold one (`Store.open(tmp_path /
   "hexapod.db")`). Renamed to `mind-taste-rules.db`, the same correction
   `tests/rules/test_taste_verdicts.py` already carried. Inside a file this
   brief edits anyway, so it is recorded rather than deferred.
3. **`docs/rules/mind-affect.md` rule 111's source column still reads
   `taste.py:80-81`.** Left alone: that column names the PRE-PORT source of an
   extracted rule, alongside `reachy_common.py:414-416`, so it is history and
   not a citation into this tree. The brief's correction was to the slug
   **docstring**, which is what a reader follows, and that is done
   (`mind/common.py`'s `slug`, now citing the symbol: a symbol does not go
   stale, a line number does).

## 8. Step 4's other two items

**5.3's audit row MOVED**, `docs/architecture/personality.md`: "the miner
reads voiced turns only; knob off", in the tree and not live, carrying the
predicate, the 382-row disagreement, the removed branches, and explicitly that
the row does **not** say the miner works, with arm A' named as outstanding and
as the condition for offering the knob. The edit was diffed against `git show
HEAD:` for deletions: one line changed, the old row's entire text preserved
verbatim inside the new one, no other line in the file touched.

**Results 300 section 12.3's span sentence corrected in passing**: "52 days
over 19 distinct days" read as though 52 were a count of days carrying a line.
It is the span between the endpoints -- re-derived here, 2026-09-07 to
2026-10-29 is 52 days -- and the twenty fall on 19 days inside it. Four lines
added, one changed, nothing deleted (results 300 overran to 765 lines because
two writers appended to it; this file stays inside the 300-line limit).

## 9. The receipt

Armed detached per the brief, `tools/arm_watcher.sh --task 306 --unit gates306a
--ceiling derive`, per-run archive directory `~/bench-archive/306/gates306a`.
**The mode is the classifier's** (`tools/receipt_mode.py`), not asserted here;
its reason line and the counts are in section 10.

## 10. Verdict

Filled at the receipt's green, below.
